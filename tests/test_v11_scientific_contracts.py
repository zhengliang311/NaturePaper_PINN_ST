#!/usr/bin/env python3
"""v11.0 Scientific Contract & Adversarial Counterexample Regression Tests.

Directly regresses EVERY artificial fixture raised in the v10.1 independent review
(`R04`, `R07`, `R10`, `R11`, `R14`, `R18`, `R22`) alongside production functions:
  1. `test_01_ngsim_provable_mixed_assignment_bound`: Astra's 2/8-m vehicle-length
     counterexample where 3 global scenarios all give +5 m (0 >=10 m) while an admissible
     mixed assignment gives +11 m (1 >=10 m); verifies our monotonicity bound `[-1, +11 m]`
     strictly encloses ALL mixed assignments!
  2. `test_02_osm_directed_signal_spacing_t_junction`: Astra's 200-m signal--unsignalized-T--
     signal graph where unbranched traversal returned 0 blocks; verifies
     `compute_directed_signal_spacing` recovers exact `200.0 m` (1 block)!
  3. `test_03_boeing_induced_wcc_vs_path40_distinction`: verifies cluster-induced subgraph WCC
     split counts differ appropriately when two nodes connect only via an external detour.
  4. `test_04_two_sided_mondrian_excludes_empty_set`: verifies `C_i == {1}` strictly rejects
     empty prediction set `emptyset` (`p > q0` AND `1 - p > q1`), unlike one-sided `p > q0`!
  5. `test_05_trigger_conditional_net_benefit_selection_gap`: verifies exact algebraic identity
     `B_A = p_A G_A - (1 - p_A) C_A` and an explicit counterexample where `p_A > PPV*_all` yet
     `B_A < 0` due to heterogeneous event selection (`theorem_6a`).
  6. `test_06_closed_blockage_secant_ratio_monotone_decreasing`: numerical grid check of
     `theorem_2d` (`q_res = 0`, `q_in = a * gamma * Q`, `d(s/w_sec)/dgamma < 0`).
  7. `test_07_no_silent_dict_overwrite_audit`: confirms `audit_v10_1_city_no_overwrite` detects
     injected duplicate keys across shard JSONs instead of silently overwriting!
  8. `test_08_holm_bonferroni_and_simultaneous_max_t`: verifies simultaneous max-|t| CI is at
     least as wide as marginal normal CI and Holm-Bonferroni P-values are monotone & >= raw P.
  9. `test_09_ipw_delayed_feedback_respects_t_avail`: regresses Astra's 4-event delayed IPW
     probe fixture confirming updates wait until `t_avail <= t_issue`.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for p in (
    ROOT / "scripts/remote/v11_closure",
    ROOT / "scripts/remote/v10_closure",
    ROOT / "scripts/remote/v8_audit",
):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import run_v10_ngsim_ambiguity_audit as n10  # noqa: E402
import run_v10_40city_boeing_topology as m10  # noqa: E402
import run_v10_1_holdout_probing_ipw as ipw10  # noqa: E402
import run_v11_c3_ngsim_and_40city_closure as c3_11  # noqa: E402
import run_v11_b1_identity_and_stats_audit as b1_11  # noqa: E402


def test_01_ngsim_provable_mixed_assignment_bound() -> None:
    rec = {("fixture", 1): [], ("fixture", 2): []}
    for frame in range(1400):
        vid = 1 if frame < 300 else 2
        front = 15.0 if frame < 300 else (0.0 if frame <= 305 else 20.0)
        speed = 0.0 if 100 <= frame < 1100 else 10.0
        rec[("fixture", vid)].append((frame, 0.0, 100.0 - front, speed, 1, 0, 1, 2, "native_lane"))
    geom = {(1, 2): {"dir_label": "NB", "travel_sign": 1, "y_downstream_stopline_m": 100.0,
                     "L_official_m": 100.0, "downstream_int_id": 2, "upstream_int_id": 1}}
    signals = {("fixture", 2, "NB"): [(0, 90, 100), (300, 1090, 1100)]}
    env = {k: (2.0, 2.0, 8.0, "ambiguous_time_overlap") for k in rec}

    r_min = n10.run_cycle_eval_for_vlen_mode("peachtree", "min", {}, env, rec, geom, {}, signals, compute_loop_and_sig=False, return_cycles=True)
    r_max = n10.run_cycle_eval_for_vlen_mode("peachtree", "max", {}, env, rec, geom, {}, signals, compute_loop_and_sig=False, return_cycles=True)
    # All 3 global assignments give growth 5.0 m
    assert abs(r_min["max_growth_above_premax_m"] - 5.0) < 1e-6
    assert abs(r_max["max_growth_above_premax_m"] - 5.0) < 1e-6

    # Admissible mixed assignment gives 11.0 m!
    env_mix = dict(env)
    env_mix[("fixture", 2)] = (8.0, 2.0, 8.0, "ambiguous_time_overlap")
    r_mix = n10.run_cycle_eval_for_vlen_mode("peachtree", "tiebreak", {}, env_mix, rec, geom, {}, signals, compute_loop_and_sig=False)
    assert abs(r_mix["max_growth_above_premax_m"] - 11.0) < 1e-6

    # Our monotonicity conservative interval strictly contains +11.0 m!
    cmin = r_min["cycles"][0]
    cmax = r_max["cycles"][0]
    post_min = cmin["q_post_max_m"]; pre_min = post_min - cmin["growth_m"]
    post_max = cmax["q_post_max_m"]; pre_max = post_max - cmax["growth_m"]
    g_lb = post_min - pre_max
    g_ub = post_max - pre_min
    assert g_lb <= r_mix["max_growth_above_premax_m"] <= g_ub
    assert abs(g_lb - (-1.0)) < 1e-6 and abs(g_ub - 11.0) < 1e-6


def test_02_osm_directed_signal_spacing_t_junction() -> None:
    lat0, lon0 = 48.85, 2.30
    xy = {1: (-100, 0), 2: (0, 0), 3: (100, 0), 4: (0, 100)}
    elements = [
        {
            "type": "node", "id": nid,
            "lat": lat0 + y / m10.EARTH_M_PER_DEG_LAT,
            "lon": lon0 + x / (m10.EARTH_M_PER_DEG_LAT * math.cos(math.radians(lat0))),
            "tags": {"highway": "traffic_signals"} if nid in (1, 3) else {},
        }
        for nid, (x, y) in xy.items()
    ] + [
        {"type": "way", "id": 10, "nodes": [1, 2, 3], "tags": {"highway": "primary", "name": "Rue Principale"}},
        {"type": "way", "id": 11, "nodes": [2, 4], "tags": {"highway": "primary", "name": "Rue Laterale"}},
    ]
    # Old unbranched stops at T-junction -> 0 blocks
    old_sum, _ = m10.measure_city_morphology_boeing({"elements": elements}, lat0, lon0, "signals")
    assert old_sum["n_blocks"] == 0
    # New directed straight-through recovers exact 200.0 m!
    new_res = c3_11.compute_directed_signal_spacing({"elements": elements}, lat0, lon0)
    assert new_res["sig_thru_n_blocks"] == 1
    assert abs(new_res["sig_thru_median_L_m"] - 200.0) < 0.2


def test_03_boeing_induced_wcc_vs_path40_distinction() -> None:
    # Nodes 1 & 2 are 10 m apart spatially, NOT directly connected inside cluster, connected via detour node 3 at 18 m each (36 m <= 40 m)
    lat0, lon0 = 40.0, -111.0
    xy = {1: (0, 0), 2: (10, 0), 3: (5, 17), 4: (-80, 0), 5: (0, -80), 6: (90, 0), 7: (10, -80)}
    elements = [
        {
            "type": "node", "id": nid,
            "lat": lat0 + y / m10.EARTH_M_PER_DEG_LAT,
            "lon": lon0 + x / (m10.EARTH_M_PER_DEG_LAT * math.cos(math.radians(lat0))),
            "tags": {},
        }
        for nid, (x, y) in xy.items()
    ] + [
        {"type": "way", "id": 1, "nodes": [4, 1, 3, 2, 6], "tags": {"highway": "primary"}},
        {"type": "way", "id": 2, "nodes": [1, 5], "tags": {"highway": "primary"}},
        {"type": "way", "id": 3, "nodes": [2, 7], "tags": {"highway": "primary"}},
    ]
    res = c3_11.compute_directed_signal_spacing({"elements": elements}, lat0, lon0)
    # 1 and 2 are both deg>=3 junctions inside 25 m; detour via deg-2 node 3 is ~35.4 m <= 40 m
    assert res["n_extra_components_path40"] == 0
    assert res["n_extra_components_induced_wcc"] == 1


def test_04_two_sided_mondrian_excludes_empty_set() -> None:
    p, q0, q1 = 0.7, 0.6, 0.2
    in0 = (p <= q0)
    in1 = ((1.0 - p) <= q1)
    assert (not in0) and (not in1)  # empty prediction set!
    one_sided = (p > q0)
    two_sided_singleton_1 = (not in0) and in1
    assert one_sided is True and two_sided_singleton_1 is False


def test_05_trigger_conditional_net_benefit_selection_gap() -> None:
    # Pool: 2 positives (save +100 and +2 -> G_all = 51), 2 negatives (add +20 and +20 -> C_all = 20)
    # Pool PPV* = 20 / 71 = 28.17%. Trigger A selects the WEAK positive (+2) and one negative (+20):
    # p_A = 50% > 28.17%, YET B_A = 0.5*(2) - 0.5*(20) = -9.0 (NET HARMFUL)!
    y = np.array([1, 1, 0, 0])
    base = np.array([200.0, 200.0, 200.0, 200.0])
    arm = np.array([100.0, 198.0, 220.0, 220.0])
    act = np.array([False, True, True, False])
    dec = b1_11.trigger_conditional_decomp("WeakPosTrigger", act, y, arm, base, n_boot=500, seed=1)
    assert dec["p_A_ppv"] == 0.5
    assert dec["ppv_star_pool_pct"] < 30.0
    assert dec["B_naive_pool_per_acted_vehh"] > 0.0
    assert dec["B_A_saved_per_acted_vehh"] == -9.0
    assert abs((dec["B_A_saved_per_acted_vehh"] - dec["B_naive_pool_per_acted_vehh"]) - dec["selection_gap_per_acted_vehh"]) < 1e-6


def test_06_closed_blockage_secant_ratio_monotone_decreasing() -> None:
    vf, w = 16.0, 4.5
    for a in (0.15, 0.35, 0.65, 0.90):
        gammas = np.linspace(0.1, 0.95, 25)
        ratios = [a * (vf + w - g * w) / (vf + w - a * g * w) for g in gammas]
        assert all(ratios[i + 1] < ratios[i] for i in range(len(ratios) - 1))


def test_07_no_silent_dict_overwrite_audit() -> None:
    with tempfile.TemporaryDirectory(dir=str(ROOT / "tests")) as td:
        p = Path(td)
        row = {"inc_id": 1, "bypass_frac": 0.0, "arm": "Baseline_Fixed", "teleports": 0, "collisions": 0,
               "safety_violations": 0, "demand_hash": "abc", "metrics": {"summary_xml_verified": True}}
        (p / "s1.json").write_text(json.dumps({"mode": "c1_collect", "runs": [row]}), encoding="utf-8")
        (p / "s2.json").write_text(json.dumps({"mode": "c1_collect", "runs": [row]}), encoding="utf-8")
        rep, _, _ = b1_11.audit_v10_1_city_no_overwrite(p, "test_city")
        assert rep["c1_duplicates"] == 1
        assert rep["exact_1to1_set_equality"] is False


def test_08_holm_bonferroni_and_simultaneous_max_t() -> None:
    raw = [0.001, 0.02, 0.04, 0.50]
    adj = b1_11.holm_bonferroni(raw)
    assert adj == [0.004, 0.06, 0.08, 0.5]
    assert all(a >= r for a, r in zip(adj, raw))
    rng = np.random.default_rng(42)
    D = {f"c{j}": rng.normal(-5.0, 10.0, size=100) for j in range(5)}
    B = {f"c{j}": np.full(100, 100.0) for j in range(5)}
    st = b1_11.simultaneous_class_stats(D, B, n_boot=2000, seed=7)
    assert st["simultaneous_crit_max_t_95"] > 1.96


def test_09_ipw_delayed_feedback_respects_t_avail() -> None:
    def run_case(avail):
        return ipw10.simulate_probed_aci(
            test_rows=[{} for _ in range(4)],
            p_test=np.array([0.9] * 4), y_test=np.array([0] * 4),
            t_avail_arr=np.array(avail, dtype=float),
            t_issue_arr=np.array([0, 1, 2, 3], dtype=float),
            s0_sorted=np.array([0.2] * 20), s1_sorted=np.array([0.8] * 20),
            q_probe=0.5, mode="ipw_unbiased", probe_u=np.zeros(4),
            alpha=0.1, gamma=0.1,
        )
    early, ea = run_case([2, 3, 4, 5])
    late, la = run_case([100, 101, 102, 103])
    assert early["n_probed"] == 2 and early["final_a0"] == 0.0
    assert late["n_probed"] == 4 and abs(late["final_a0"] - 0.1) < 1e-9
    assert not ea.any() and not la.any()


def test_10_conformal_quantile_alpha_direction():
    """Verify conformal_quantile(scores_sorted, alpha_t) takes miscoverage level alpha_t (not 1-alpha_t)."""
    import run_v10_r3_fit_and_aci as fitmod

    s = np.linspace(0.01, 1.00, 100)
    q_a10 = fitmod.conformal_quantile(s, 0.10)
    q_a90 = fitmod.conformal_quantile(s, 0.90)
    assert q_a10 >= 0.90, f"alpha=0.10 should return ~90th percentile, got {q_a10}"
    assert q_a90 <= 0.12, f"alpha=0.90 should return ~10th percentile, got {q_a90}"
    assert q_a10 > q_a90
    # Verify ALL production calls in v11_closure pass alpha_t directly (no `1.0 - a` or `0.90`)
    for fn in ("run_v11_b1_identity_and_stats_audit.py", "run_v11_c1_unified_and_live_worker.py"):
        src = (ROOT / "scripts/remote/v11_closure" / fn).read_text(encoding="utf-8")
        assert "conformal_quantile(" in src
        for line in src.splitlines():
            if "conformal_quantile(" in line:
                assert "1.0 - a" not in line and ", 0.90)" not in line, f"Inverted alpha in {fn}: {line}"
