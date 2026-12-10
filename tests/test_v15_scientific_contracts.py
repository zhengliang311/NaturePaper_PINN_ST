#!/usr/bin/env python3
"""v15.0 Surgical Scientific Contract Regression Tests (closing every Astra v14 fixture G01-G12!)."""

from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for _p in (
    ROOT / "scripts/remote/v15_closure",
    ROOT / "scripts/remote/v14_closure",
    ROOT / "scripts/remote/v13_closure",
    ROOT / "scripts/remote/v12_closure",
    ROOT / "scripts/remote/v11_closure",
    ROOT / "scripts/remote/v10_closure",
    ROOT / "scripts/remote/v8_audit",
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import run_v13_c_exact_causal_worker as c13  # noqa: E402
import run_v14_c_same_ledger_and_lane_worker as c14  # noqa: E402
import run_v15_b_zero_sumo_audit as b15  # noqa: E402
import run_v15_c2_through_and_internal_lane_worker as c15  # noqa: E402


def test_01_paris_dead_end_11_vehicles_cannot_trigger_strict_through_lane_g01() -> None:
    """Reproduces Astra v14 §3.1 EXACT 11-vehicle counterexample on the real Paris OSM network:
    (1,6), (19,24), ..., (181,186) m on dead-end lane `204056329#4_0` (13 m gaps).
    Legacy v14 iterating all keys including `DEAD_*` returns True; fixed v15 strictly iterating
    `through_tracks` MUST return False!"""
    paris_net = ROOT / "artifacts/local_data/real_osm_v4/paris_bsg_real.net.xml"
    crit_es = ["204056329#4", "668237354"]
    pts_11 = [(1.0 + 18.0 * k, 6.0 + 18.0 * k) for k in range(11)]
    assert pts_11[0] == (1.0, 6.0) and pts_11[1] == (19.0, 24.0) and pts_11[-1] == (181.0, 186.0)

    # Confirm legacy v14 bug reproduces Astra's counterexample
    old_info = c14.build_strict_xml_lane_tracks(paris_net, crit_es)
    old_keys = old_info["lid_to_tracks"]["204056329#4_0"]
    assert old_keys == ["DEAD_204056329#4_0"]
    r_old, tail_old, k_old, cnt_old = c13.compute_per_lane_connected_queue_tail(
        {old_keys[0]: pts_11}, L_crit_m=201.86
    )
    assert r_old is True and math.isclose(tail_old, 186.0) and k_old == "DEAD_204056329#4_0" and cnt_old == 11

    # Confirm fixed v15 rejects dead-end lanes completely!
    new_info = c15.build_strict_through_and_internal_tracks(paris_net, crit_es)
    assert new_info["through_tracks"] == ["T0_1>0", "T1_2>1"]
    assert new_info["dead_end_lanes"] == ["204056329#4_0"]
    assert "204056329#4_0" not in new_info["lid_to_through_tracks"]
    r_new, tail_new, k_new, cnt_new = c15.compute_strict_through_lane_tail(
        {"DEAD_204056329#4_0": pts_11}, new_info["through_tracks"], L_m=new_info["L_ext_m"]
    )
    assert r_new is False and tail_new == 0.0 and k_new is None and cnt_new == 0


def test_02_internal_junction_link_lengths_all_three_real_nets_g01() -> None:
    """Verify exact junction internal link lengths parsed from all 3 real `.net.xml` files."""
    slc = c15.build_strict_through_and_internal_tracks(
        ROOT / "artifacts/local_data/real_osm_v4/slc_700e_central_real.net.xml",
        ["382414704#0", "382414704#2", "382414704#3", "1344384426", "1344384425#0"],
    )
    bcn = c15.build_strict_through_and_internal_tracks(
        ROOT / "artifacts/local_data/real_osm_v4/barcelona_eixample_real.net.xml",
        ["238324880#0", "908375878"],
    )
    par = c15.build_strict_through_and_internal_tracks(
        ROOT / "artifacts/local_data/real_osm_v4/paris_bsg_real.net.xml",
        ["204056329#4", "668237354"],
    )
    assert [round(x, 2) for x in slc["step_int_len_m"]] == [21.05, 12.52, 8.21, 8.21]
    assert [round(x, 2) for x in bcn["step_int_len_m"]] == [3.00]
    assert [round(x, 2) for x in par["step_int_len_m"]] == [6.32]
    assert math.isclose(slc["L_phys_m"] - slc["L_ext_m"], 49.99, abs_tol=0.02)
    assert math.isclose(bcn["L_phys_m"] - bcn["L_ext_m"], 3.00, abs_tol=0.02)
    assert math.isclose(par["L_phys_m"] - par["L_ext_m"], 6.32, abs_tol=0.02)


def test_03_single_seed_tail_unclamped_matches_alg_s1_g01() -> None:
    """Production `compute_connected_queue_tail_from_positions` does not clamp `dr` to `L_crit`."""
    import run_v12_c1_causal_bifurcation_worker as c12
    reached, tail_m, cnt = c12.compute_connected_queue_tail_from_positions(
        [(5.0, 10.0), (20.0, 62.0)], L_crit_m=60.0
    )
    assert reached is True and math.isclose(tail_m, 62.0) and cnt == 2


def test_04_paris_three_sensing_endpoints_not_all_240_g02() -> None:
    """Astra v14 §3.2 guard: Paris sensing endpoints are 240/240, 239/240, and 4/240 (NOT all 240/240!)."""
    c1 = json.loads((ROOT / "artifacts/remote_evidence/v11_closure_20261206/v11_c1_unified_endpoint_and_live_mondrian.json").read_text(encoding="utf-8"))
    par = c1["part1_phys_collect_summary"]["cities"]["paris_bsg_osm"]["prevalence_physical_endpoints"]
    counts = {}
    for ek in ("y_phys_25m", "y_phys_25m_sust5s", "y_recv_50"):
        tr = int(round(par[ek]["train"] * 100))
        ca = int(round(par[ek]["cal"] * 60))
        te = int(round(par[ek]["test_all"] * 80))
        counts[ek] = (tr, ca, te, tr + ca + te)
    assert counts["y_phys_25m"] == (100, 60, 80, 240)
    assert counts["y_phys_25m_sust5s"] == (100, 59, 80, 239)
    assert counts["y_recv_50"] == (2, 0, 2, 4)


def test_05_slc_three_world_coverage_range_and_augmentation_direction_g03() -> None:
    """Astra v14 §3.3 guard: SLC 3-world range is 67.0%-73.0% (fixed pi_0 67.1%-71.4%)
    and standard augmentation slightly IMPROVES coverage (66.0%->67.1%, 69.3%->71.4%)."""
    hm = json.loads((ROOT / "artifacts/remote_evidence/v13_closure_20261208/v13_c1_homogeneous_all_event_targets.json").read_text(encoding="utf-8"))
    s0_aug = hm["strata"]["slc_b0"]["arms"]["Mondrian_Aug_IPW20"]
    s0_cap = hm["strata"]["slc_b0"]["arms"]["Mondrian_Cap_IPW20"]
    s2_aug = hm["strata"]["slc_b20"]["arms"]["Mondrian_Aug_IPW20"]
    s2_cap = hm["strata"]["slc_b20"]["arms"]["Mondrian_Cap_IPW20"]
    six_vals = [
        round(100.0 * s0_aug[w]["neg_all"], 1) for w in ("world_external_all_baseline", "world_homogeneous_pi0", "world_homogeneous_pi_cont")
    ] + [
        round(100.0 * s2_aug[w]["neg_all"], 1) for w in ("world_external_all_baseline", "world_homogeneous_pi0", "world_homogeneous_pi_cont")
    ]
    assert min(six_vals) == 67.0 and max(six_vals) == 73.0
    assert s0_aug["world_homogeneous_pi0"]["neg_all"] > s0_cap["world_homogeneous_pi0"]["neg_all"]
    assert s2_aug["world_homogeneous_pi0"]["neg_all"] > s2_cap["world_homogeneous_pi0"]["neg_all"]


def test_06_paired_post_minus_in_variance_identity_bcn_slc_g04() -> None:
    """Verify Lean theorem_6g parallelogram variance recovery reproduces BCN +8.35 [+2.87, +13.83]."""
    c1 = json.loads((ROOT / "artifacts/remote_evidence/v14_closure_20261208/v14_c1_same_ledger_time_and_spatial_decomp.json").read_text(encoding="utf-8"))
    cm = c1["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]
    mi, sdi = cm["sp_jpos_in"]["mean"], cm["sp_jpos_in"]["sd"]
    mp, sdp = cm["sp_jpos_post"]["mean"], cm["sp_jpos_post"]["sd"]
    mf, sdf = cm["sp_jpos_full"]["mean"], cm["sp_jpos_full"]["sd"]
    assert math.isclose(mi + mp, mf, abs_tol=1e-5)
    sd_diff = math.sqrt(2.0 * (sdp ** 2 + sdi ** 2) - sdf ** 2)
    from scipy.stats import t as student_t
    half = float(student_t.ppf(0.975, df=19)) * sd_diff / math.sqrt(20.0)
    assert abs((mp - mi) - 8.3486) < 0.01
    assert abs(((mp - mi) - half) - 2.87) < 0.02
    assert abs(((mp - mi) + half) - 13.83) < 0.02


def test_07_three_denominators_for_post_t2_cohort_7_00_g04() -> None:
    """Verify exact three denominators for BCN post-t_2 departure cohort +7.00 veh-h."""
    c1 = json.loads((ROOT / "artifacts/remote_evidence/v14_closure_20261208/v14_c1_same_ledger_time_and_spatial_decomp.json").read_text(encoding="utf-8"))
    cm = c1["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]
    coh = cm["sp_cohort_post"]["mean"]
    assert abs(100.0 * coh / cm["sp_jpos_full"]["mean"] - 61.6) < 0.1
    assert abs(100.0 * coh / cm["sp_jpos_post"]["mean"] - 71.0) < 0.1
    assert abs(100.0 * coh / cm["total_diff"]["mean"] - 50.2) < 0.1


def test_08_small_sample_tied_wilcoxon_exact_sign_enum_g06() -> None:
    """Astra v14 §3.3 guard: 5 all-positive tied non-zero diffs give exact sign-flip P = 2/2^5 = 0.0625
    (NOT < 0.05 even though asymptotic normal gives 0.0422!)."""
    hm = json.loads((ROOT / "artifacts/remote_evidence/v13_closure_20261208/v13_c1_homogeneous_all_event_targets.json").read_text(encoding="utf-8"))
    ud = np.asarray(
        hm["strata"]["slc_b20"]["same_world_neg_cov_contrasts"]["external_baseline"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["traj_paired_stats"]["unit_diffs"],
        dtype=np.float64,
    ) * 100.0
    det = b15.exact_sign_flip_wilcoxon(ud)
    assert det["n_nonzero"] == 5 and det["n_pos"] == 5 and det["n_neg"] == 0 and det["has_ties"] is True
    assert math.isclose(det["exact_sign_flip_p"], 0.0625, abs_tol=1e-12)
    assert det["wilcoxon_p"] < 0.05 < det["exact_sign_flip_p"]


def test_09_outward_upward_residual_rounding_g07() -> None:
    """Residual upper bounds must round UPWARD (`4.55e-13 -> <= 4.6e-13`), never downward (`4.5e-13`)."""
    def ceil_sci_1dec(val: float) -> float:
        if val <= 0.0:
            return 0.0
        exp = math.floor(math.log10(val))
        mant = math.ceil((val / (10.0 ** exp)) * 10.0 - 1e-12) / 10.0
        return mant * (10.0 ** exp)
    c1 = json.loads((ROOT / "artifacts/remote_evidence/v14_closure_20261208/v14_c1_same_ledger_time_and_spatial_decomp.json").read_text(encoding="utf-8"))
    tr = float(c1["max_telescoping_residual"])
    cr = float(c1["max_class_sum_err"])
    assert ceil_sci_1dec(tr) >= tr and math.isclose(ceil_sci_1dec(tr), 4.6e-13, rel_tol=1e-9)
    assert ceil_sci_1dec(cr) >= cr and math.isclose(ceil_sci_1dec(cr), 9.1e-13, rel_tol=1e-9)


def test_10_v15_launcher_dry_run_symmetry() -> None:
    out = subprocess.check_output(
        [sys.executable, str(ROOT / "scripts/remote/v15_closure/launch_v15_pipeline.py"), "--phase", "pull_all", "--dry-run"],
        text=True,
    )
    d = json.loads(out)
    assert d["dry_run"] is True and d["n_shards_total"] == 25
    assert "OPENBLAS_NUM_THREADS=1" in d["env_1t"]
    assert d["dirs"]["c2_dir"].endswith("/results_v15/v15_r1/c2_through_int")
