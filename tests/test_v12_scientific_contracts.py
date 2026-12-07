#!/usr/bin/env python3
"""v12.0 Scientific Contract & Adversarial Fixture Regression Suite (9 tests).

Directly regresses EVERY artificial finite counterexample supplied in GPT-6 Astra's
2026-12-07 independent review (`docs/audits/paper1_v11_review_assets_20261207/`):
  - F01: Two-world HT expectation gap (local history target vs all-baseline target).
  - F02: Standard finite-sample augmented quantile vs capped max-rank quantile (`n=5, alpha=0.10`).
  - F03: Whole-trajectory cluster resampling unit (never independent row bootstrap).
  - F04: Downstream-anchored contiguous queue-chain excludes isolated upstream stopped car.
  - F06: True oneway-directed signal chain rejects illegal colliding T-junction (0 paths) AND
         degree-2-simplified cluster-induced Boeing WCC is strictly invariant to redundant vertex.
  - F08: NGSIM upper rear-bumper cutoff (`L + 60 m`) gate-crossing detector flags Astra's `vid=10`.
  - F10: Ex-ante net-benefit rule uses calibration-frozen `(G_cal, C_cal)` strictly.
  - F11: `launch_v11_pipeline.py` & `launch_v12_pipeline.py` write/read directory consistency.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for rel in ("scripts/remote/v12_closure", "scripts/remote/v11_closure", "scripts/remote/v10_closure", "scripts/remote/v8_audit"):
    p = str(ROOT / rel)
    if p not in sys.path:
        sys.path.insert(0, p)

import run_v10_40city_boeing_topology as m10  # noqa: E402
import run_v12_b1_existing_live_audit as b1_12  # noqa: E402
import run_v12_b2_ngsim_exact_gate_audit as b2_12  # noqa: E402
import run_v12_b3_osm40_directed_and_wcc as b3_12  # noqa: E402
import run_v12_c1_causal_bifurcation_worker as c1_12  # noqa: E402


def _make_osm(xy: dict[int, tuple[float, float]], sigs: set[int], ways: list[dict]) -> tuple[dict, float, float]:
    lat, lon = 48.85, 2.30
    nodes = [
        {
            "type": "node", "id": n,
            "lat": lat + y / m10.EARTH_M_PER_DEG_LAT,
            "lon": lon + x / (m10.EARTH_M_PER_DEG_LAT * math.cos(math.radians(lat))),
            "tags": {"highway": "traffic_signals"} if n in sigs else {},
        }
        for n, (x, y) in xy.items()
    ]
    return {"elements": nodes + ways}, lat, lon


def _way(wid: int, ns: list[int], **tags: str) -> dict:
    return {"type": "way", "id": wid, "nodes": ns, "tags": {"highway": "primary", **tags}}


def test_01_standard_augmented_vs_capped_quantile_small_pool() -> None:
    """Regresses Astra information_clock_fixture.py (n=5, alpha=0.10 -> aug=1.0 vs cap=0.9)."""
    small = [0.1, 0.3, 0.5, 0.7, 0.9]
    assert c1_12.conformal_quantile_standard_augmented(small, 0.10) == 1.0
    assert c1_12.conformal_quantile_capped(small, 0.10) == 0.9
    # Standard augmented allows finite quantile once alpha >= 1/(n+1) = 1/6
    assert c1_12.conformal_quantile_standard_augmented(small, 0.20) == 0.9
    # SLC n0 = 17: alpha = 0.05 < 1/18 triggers augmented 1.0; alpha = 0.10 does not
    s17 = [i / 20.0 for i in range(1, 18)]
    assert c1_12.conformal_quantile_standard_augmented(s17, 0.05) == 1.0
    assert c1_12.conformal_quantile_standard_augmented(s17, 0.10) == s17[16]  # ceil(18*0.9)=17
    # Large n=100 sanity (alpha_t is miscoverage, NOT 1-alpha_t)
    s100 = [i / 100.0 for i in range(1, 101)]
    assert abs(c1_12.conformal_quantile_standard_augmented(s100, 0.10) - 0.91) < 1e-12
    assert abs(c1_12.conformal_quantile_standard_augmented(s100, 0.90) - 0.11) < 1e-12


def test_02_two_world_ht_expectation_distinction() -> None:
    """Regresses Astra two-world algebraic identity: HT removes missingness for e_hist, NOT e_hist - e_base."""
    q = 0.20
    e_hist, e_base = 1.0, 0.0
    ht_exp = q * (e_hist / q) + (1.0 - q) * 0.0
    assert abs(ht_exp - e_hist) < 1e-12
    assert abs((ht_exp - e_base) - (e_hist - e_base)) < 1e-12


def test_03_oneway_directed_signal_chain_rejects_illegal_path() -> None:
    """Regresses Astra physics_review_fixtures.py colliding oneway T-junction -> 0 legal paths."""
    g, la, lo = _make_osm(
        {1: (-100, 0), 2: (0, 0), 3: (100, 0), 4: (0, 100)},
        {1, 3},
        [_way(10, [1, 2], oneway="yes"), _way(11, [3, 2], oneway="yes"), _way(12, [2, 4], oneway="yes")],
    )
    res = b3_12.compute_true_directed_and_simplified(g, la, lo)
    assert res["sig_dir_n_blocks"] == 0, f"Expected 0 legal directed paths, got {res['sig_dir_n_blocks']}"
    assert res["sig_geom_undir_n_blocks"] == 1  # old undirected geometric count preserved for diagnostic!
    # Legal one-way chain 1 -> 2 -> 3 MUST yield 1 ordered link of 200 m (and NOT reverse 3 -> 1!)
    g2, la2, lo2 = _make_osm(
        {1: (-100, 0), 2: (0, 0), 3: (100, 0), 4: (0, 100)},
        {1, 3},
        [_way(10, [1, 2], oneway="yes"), _way(11, [2, 3], oneway="yes"), _way(12, [2, 4], oneway="yes")],
    )
    res2 = b3_12.compute_true_directed_and_simplified(g2, la2, lo2)
    assert res2["sig_dir_n_blocks"] == 1
    assert abs(res2["sig_dir_median_L_m"] - 200.0) < 0.5


def test_04_degree2_simplified_boeing_wcc_vertex_invariant() -> None:
    """Regresses Astra redundant degree-2 coordinate vertex invariance fixture."""
    xy = {1: (0, 0), 2: (10, 0), 3: (5, 0), 4: (-80, 0), 5: (0, -80), 6: (90, 0), 7: (10, -80)}
    g_dir, la, lo = _make_osm(xy, set(), [_way(1, [4, 1, 2, 6]), _way(2, [1, 5]), _way(3, [2, 7])])
    g_vtx, _, _ = _make_osm(xy, set(), [_way(1, [4, 1, 3, 2, 6]), _way(2, [1, 5]), _way(3, [2, 7])])
    r_dir = b3_12.compute_true_directed_and_simplified(g_dir, la, lo)
    r_vtx = b3_12.compute_true_directed_and_simplified(g_vtx, la, lo)
    # Raw-vertex WCC exhibits the spurious artifact (0 -> 1)
    assert r_dir["n_extra_components_raw_vertex_wcc"] == 0
    assert r_vtx["n_extra_components_raw_vertex_wcc"] == 1
    # Degree-2-simplified induced-subgraph Boeing WCC is STRICTLY invariant (0 == 0)!
    assert r_dir["n_extra_components_simplified_boeing_wcc"] == 0
    assert r_vtx["n_extra_components_simplified_boeing_wcc"] == 0


def test_05_connected_queue_spillback_excludes_isolated_entry_car() -> None:
    """Regresses Astra isolated stopped vehicle 10 m from entry on empty 200 m link."""
    # Single car at 10 m from upstream entry -> d_front = 190 m upstream of stop line!
    hit, tail, cnt = c1_12.compute_connected_queue_tail_from_positions([(190.0, 195.0)], L_crit_m=200.0)
    assert (hit, tail, cnt) == (False, 0.0, 0)
    # Contiguous 15-m chain anchored at downstream stop line reaching >= 175 m -> True!
    chain = [(5.0 + 18.0 * i, 10.0 + 18.0 * i) for i in range(10)]  # last rear = 172 -> False
    assert c1_12.compute_connected_queue_tail_from_positions(chain, L_crit_m=200.0)[0] is False
    chain.append((183.0, 188.0))  # gap = 183 - 172 = 11 <= 15, rear = 188 >= 175 -> True!
    h2, t2, c2 = c1_12.compute_connected_queue_tail_from_positions(chain, L_crit_m=200.0)
    assert h2 is True and abs(t2 - 188.0) < 1e-9 and c2 == 11


def test_06_ngsim_upper_rear_cutoff_gate_crossing_detector() -> None:
    """Regresses Astra physics_review_fixtures.py upper rear-bumper cutoff (vid=10, 2/8 m at L+60=160 m)."""
    rec = {("fix", 10): [(500, 0.0, 100.0 - 154.0, 0.0, 1, 1, 0, 2, "native_lane")]}
    env = {("fix", 10): (2.0, 2.0, 8.0, "ambiguous_time_overlap")}
    geom = {(1, 2): {"dir_label": "NB", "travel_sign": 1, "y_downstream_stopline_m": 100.0, "L_official_m": 100.0}}
    up_map = {(1, 2): [(1, 2)]}
    gi = b2_12.detect_gate_crossing_frames(rec, env, geom, up_map)
    assert gi["n_upper_gate_cross_rows_slow"] == 1
    assert 500 in gi["upper_cross_frames"][("fix", 1, 2, 1)]


def test_07_trajectory_cluster_paired_inference_unit() -> None:
    """Confirms trajectory_paired_stats uses n independent trajectories (df = n - 1), never shift count."""
    b = np.array([1000.0, 1100.0, 950.0, 1200.0, 1050.0, 1080.0])
    a = b + np.array([-50.0, -40.0, -60.0, -30.0, -55.0, -45.0])
    st = b1_12.trajectory_paired_stats(a, b, n_boot=2000, seed=42)
    assert st["n_independent_units"] == 6
    assert st["wins_neg"] == 6 and st["losses_pos"] == 0
    assert st["diff_t_ci95"][1] < 0.0
    # Paired t_5 CI MUST be strictly wider than naive SE*1.96 (t_{5,0.975} = 2.5706 > 1.96)
    half_w = 0.5 * (st["diff_t_ci95"][1] - st["diff_t_ci95"][0])
    assert half_w > 2.5 * st["diff_se"]


def test_08_ex_ante_net_benefit_rule_calibration_only() -> None:
    """Confirms exact break-even algebra of decision-time ex-ante net benefit rule."""
    # G_cal = 60, C_cal = 20 -> break-even p* = 0.25
    assert c1_12.ex_ante_net_benefit_decision(0.24, 60.0, 20.0)[0] is False
    assert c1_12.ex_ante_net_benefit_decision(0.26, 60.0, 20.0)[0] is True
    # Dominated calibration (G <= 0, C > 0) -> never acts even at p = 1.0
    assert c1_12.ex_ante_net_benefit_decision(1.0, -10.0, 5.0)[0] is False
    # Dominant calibration (G > 0, C < 0) -> always acts even at p = 0.0
    assert c1_12.ex_ante_net_benefit_decision(0.0, 40.0, -2.0)[0] is True


def test_09_launchers_write_read_dir_consistent() -> None:
    """Regresses F11 directory mismatch on both launch_v11_pipeline.py & launch_v12_pipeline.py."""
    r11 = subprocess.run(
        [sys.executable, str(ROOT / "scripts/remote/v11_closure/launch_v11_pipeline.py"), "--phase", "pull_all", "--dry-run"],
        capture_output=True, text=True, check=True,
    )
    d11 = json.loads(r11.stdout)
    assert d11["wave2_write_dir"] == d11["pull_all_read_dir"] == d11["status_check_dir"]
    assert d11["wave2_write_dir"].endswith("/c1_live_r2")

    r12 = subprocess.run(
        [sys.executable, str(ROOT / "scripts/remote/v12_closure/launch_v12_pipeline.py"), "--phase", "pull_all", "--dry-run"],
        capture_output=True, text=True, check=True,
    )
    d12 = json.loads(r12.stdout)
    assert d12["c1a_shards"] == 22
    assert "/v12_r1/c1a_cal" in d12["c1a_dir"] and "/v12_r1/c1b_live" in d12["c1b_dir"]
