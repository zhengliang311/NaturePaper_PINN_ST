"""v13.0 Scientific Contract Regression Tests (D01–D11, regressing all Astra v12 fixtures).

Pure finite artificial checks (never invokes SUMO or touches remote nodes).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (
    ROOT / "scripts/remote/v13_closure",
    ROOT / "scripts/remote/v12_closure",
    ROOT / "scripts/remote/v11_closure",
    ROOT / "scripts/remote/v10_closure",
    ROOT / "scripts/remote/v8_audit",
    ROOT / "tests",
):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import run_v12_b3_osm40_directed_and_wcc as b3  # noqa: E402
import run_v12_c1_causal_bifurcation_worker as c12  # noqa: E402
import run_v13_c_exact_causal_worker as c13  # noqa: E402


def test_01_homogeneous_coverage_rejects_missing_and_separates_hybrid_d01() -> None:
    """Regresses Astra v12_information_finite_fixture.py: forbids mixing pi_0 and pi_{>i}."""
    events_hybrid_missing = [
        {"is_s1": True, "y_exact_pi0": 0, "y_obs_sim": 1, "in0": False, "in1": True, "acted": True, "regime": "nominal"},
        {"is_s1": False, "y_exact_pi0": None, "y_obs_sim": 1, "in0": True, "in1": False, "acted": False, "regime": "nominal"},
    ]
    with pytest.raises(ValueError, match="missing 1 labels"):
        c13.compute_strict_homogeneous_coverage(events_hybrid_missing, "y_exact_pi0", "pi0")

    events_complete = [
        {"is_s1": True, "y_exact_pi0": 0, "y_exact_pi_cont": 1, "in0": False, "in1": True, "acted": True, "regime": "nominal"},
        {"is_s1": False, "y_exact_pi0": 0, "y_exact_pi_cont": 1, "in0": True, "in1": False, "acted": False, "regime": "nominal"},
    ]
    res_pi0 = c13.compute_strict_homogeneous_coverage(events_complete, "y_exact_pi0", "pi0")
    assert res_pi0["exact_homogeneous_all_events"] is True
    assert res_pi0["n_missing"] == 0
    assert res_pi0["n_neg"] == 2
    assert res_pi0["neg_all"] == pytest.approx(0.5)

    res_cont = c13.compute_strict_homogeneous_coverage(events_complete, "y_exact_pi_cont", "pi_cont")
    assert res_cont["n_neg"] == 0 and res_cont["neg_all"] is None


def test_02_exact_shapley_and_forward4_telescoping_zero_residual_d03() -> None:
    """Checks Lean 4 theorem_6e algebraic telescoping, Shapley & interaction symmetry."""
    # Arbitrary asymmetric nonlinear shift delays with interaction
    j_c, j_h, j_hp, j_i = 600.0, 614.2, 605.5, 623.9
    sp_full = [5.1, 7.8]   # two probes: sum = 12.9, joint j_h - j_c = 14.2 -> multi = +1.3
    sp_inw = [1.4, 2.2]    # in-window sum = 3.6 -> post-window tail = 9.3
    chrono = [600.0, 606.0, 610.5, 619.2, 623.9]
    d = c13.compute_exact_shapley_and_forward_decomp(j_c, j_i, j_h, j_hp, sp_full, sp_inw, chrono)
    assert d["total_diff"] == pytest.approx(23.9)
    assert d["shapley_probe_full"] + d["shapley_adapt_full"] == pytest.approx(23.9)
    assert d["interaction_probe_x_adapt"] == pytest.approx((623.9 - 614.2) - (605.5 - 600.0))
    assert d["probe_in_window_sum"] == pytest.approx(3.6)
    assert d["probe_post_window_tail_sum"] == pytest.approx(9.3)
    assert d["probe_multi_interaction"] == pytest.approx(1.3)
    assert d["fwd_adapt_given_probe"] == pytest.approx(9.7)
    assert d["residual_abs_max"] <= 1e-12
    assert d["chrono_step_sum_residual"] <= 1e-12


def test_03_shapley_zero_adaptive_flips_reduces_to_pure_probe_d03() -> None:
    """When E_slot is empty (a^I == a^H, a^C == a^{H'}), adapt term & interaction are identically 0."""
    j_c, j_i = 500.0, 513.96
    d = c13.compute_exact_shapley_and_forward_decomp(j_c, j_i, j_i, j_c, [13.96], [2.65])
    assert d["shapley_probe_full"] == pytest.approx(13.96)
    assert d["shapley_adapt_full"] == pytest.approx(0.0)
    assert d["interaction_probe_x_adapt"] == pytest.approx(0.0)
    assert d["probe_post_window_tail_sum"] == pytest.approx(11.31)


def test_04_per_lane_chain_rejects_cross_lane_staggered_stitching_d04() -> None:
    """Regresses Astra's exact 2-lane staggered fixture (lane_a & lane_b disconnected alone)."""
    lane_a = [(0.0, 5.0), (40.0, 45.0), (80.0, 85.0)]
    lane_b = [(20.0, 25.0), (60.0, 65.0)]
    pooled_hit, _, _ = c12.compute_connected_queue_tail_from_positions(lane_a + lane_b, 100.0)
    assert pooled_hit is True
    lane_hit, lane_tail, best_k, _ = c13.compute_per_lane_connected_queue_tail({"L0": lane_a, "L1": lane_b}, 100.0)
    assert lane_hit is False
    # L0 reaches 5.0 m, L1 (anchored at 20.0 <= 25.0) reaches 25.0 m; neither reaches 75.0 m!
    assert lane_tail == pytest.approx(25.0) and best_k == "L1"

    # Single dense lane passes both
    dense = [(0.0, 5.0), (18.0, 23.0), (36.0, 41.0), (54.0, 59.0), (72.0, 77.0)]
    assert c13.compute_per_lane_connected_queue_tail({"L0": dense, "L1": []}, 100.0)[0] is True


def test_05_average_vs_total_selection_bias_normalization_d06() -> None:
    """Regresses Astra P12-01 counterexample: n1=6, n0=4, dG=2, dC=1 -> total=8, avg=0.8."""
    avg_g, tot_g = c13.average_selection_bias_gap(6, 4, g_a=12.0, c_a=6.0, g_all=10.0, c_all=5.0)
    assert tot_g == pytest.approx(8.0)
    assert avg_g == pytest.approx(0.8)
    with pytest.raises(ValueError):
        c13.average_selection_bias_gap(0, 0, 1.0, 1.0, 1.0, 1.0)


def test_06_outward_interval_rounding_never_shrinks_inward_d06() -> None:
    """Regresses Astra P12-02: boundary cycle [19.645884, 20.834604] -> [19.64, 20.84] at 2 dec."""
    lo_raw, hi_raw = 19.645884, 20.834604
    lo2, hi2 = c13.outward_round_interval(lo_raw, hi_raw, 2)
    assert lo2 <= lo_raw and hi2 >= hi_raw
    assert (lo2, hi2) == (19.64, 20.84)
    lo3, hi3 = c13.outward_round_interval(lo_raw, hi_raw, 3)
    assert lo3 <= lo_raw and hi3 >= hi_raw
    assert (lo3, hi3) == (19.645, 20.835)
    tlo, thi = c13.outward_round_interval(9.123950, 10.282190, 3)
    assert tlo <= 9.123950 and thi >= 10.282190
    assert (tlo, thi) == (9.123, 10.283)


def test_07_c1b_clock_and_admission_rule_match_code_d05() -> None:
    """Locks exact code semantics: t_issue = t_0 + 60, t_act = t_0 + 70, label window > t_issue."""
    shifts = c12.build_traj_shifts("slc_b0", 1)
    assert len(shifts) == 4
    for sh in shifts:
        for ev in sh["events"]:
            assert ev["t_issue"] == ev["t_0"] + 60
            assert ev["t_act"] == ev["t_0"] + 70
    # Verify actual production source checks train >= 5 and cal >= 1 (NOT cal >= 10!)
    src = (ROOT / "scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py").read_text(encoding="utf-8")
    assert 'de["train_pos"] >= 5 and de["train_neg"] >= 5 and de["cal_pos"] >= 1 and de["cal_neg"] >= 1' in src


def test_08_exact_pvalue_formatter_never_emits_bare_zero_d07() -> None:
    """Ensures tiny positive Wilcoxon P-values format in scientific notation, never `0.0`."""
    import run_v13_b_existing_c1_audit as b13
    assert b13._fmt_p_exact(3.21e-11) == "3.210e-11"
    assert b13._fmt_p_exact(2.0e-6) == "2.000e-06"
    assert b13._fmt_p_exact(0.0) == "<1e-300"
    assert b13._fmt_p_exact(0.003951) == "0.003951"


def test_09_osm_single_successor_bend_behavior_documented_d10() -> None:
    """Confirms B3 traverses single-successor 90-deg bend (45-deg check only at multi-successor forks)."""
    import test_v12_scientific_contracts as t12
    g, la, lo = t12._make_osm(
        {1: (0, 0), 2: (100, 0), 3: (100, 100)},
        {1, 3},
        [t12._way(10, [1, 2], oneway="yes"), t12._way(11, [2, 3], oneway="yes")],
    )
    res = b3.compute_true_directed_and_simplified(g, la, lo)
    assert res["sig_dir_n_blocks"] == 1 and abs(res["sig_dir_median_L_m"] - 200.0) < 0.5


def test_10_v13_launcher_dry_run_path_consistency() -> None:
    """Verifies launch_v13_pipeline.py --dry-run exits 0 with consistent read/write paths."""
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts/remote/v13_closure/launch_v13_pipeline.py"), "--phase", "pull_all", "--dry-run"],
        capture_output=True, text=True, check=True,
    )
    info = json.loads(r.stdout)
    assert info["write_dirs_equal_read_dirs"] is True
    assert info["expected_shards"] == {"c1_lane": 12, "c1_hom": 60, "c2_tel": 60, "total_wave": 132}
    assert "results_v13/v13_r1/c1_lane" in info["lane_dir"]
    assert "results_v13/v13_r1/c1_hom" in info["hom_dir"]
    assert "results_v13/v13_r1/c2_tel" in info["tel_dir"]
