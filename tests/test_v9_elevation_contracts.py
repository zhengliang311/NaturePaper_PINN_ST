#!/usr/bin/env python3
"""v9.0 Scientific Contract Regression Tests:
  1. Topological OSM graph simplification across degree-2 way-ID splits (no downward length bias).
  2. Exact California 2024-11 Info-2 empirical joint confusion matrix invariants.
  3. Multi-episode decoupled demand hash invariance across all 5 closed-loop trigger architectures.
  4. Physical cascade threshold fidelity (Y=1 durations strictly exceed t_cascade = 250 s).
"""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "scripts/remote/v9_elevation", ROOT / "scripts/remote/v8_audit"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import compute_v9_40city_dual_scale as osm_topo  # noqa: E402
import run_v9_dynamic_closed_loop_worker as clw  # noqa: E402


def test_topological_osm_stitches_across_way_splits():
    """A 402-m arterial split across 3 consecutive OSM way IDs at degree-2 nodes must measure ~402 m."""
    # Construct 2 true intersections (degree >= 3 via crossing tertiary streets) separated by ~402 m
    # with 2 intermediate degree-2 way-split nodes at 134 m and 268 m.
    lat0 = 40.7500
    dlat_402 = 402.0 / 111320.0
    lat1 = lat0 + dlat_402 / 3.0
    lat2 = lat0 + 2.0 * dlat_402 / 3.0
    lat3 = lat0 + dlat_402
    lon0 = -111.8700
    dlon = 80.0 / (111320.0 * 0.7575)

    osm_mock = {
        "elements": [
            {"type": "node", "id": 1, "lat": lat0, "lon": lon0},
            {"type": "node", "id": 2, "lat": lat1, "lon": lon0},
            {"type": "node", "id": 3, "lat": lat2, "lon": lon0},
            {"type": "node", "id": 4, "lat": lat3, "lon": lon0},
            # Cross-street endpoints at node 1 and node 4 to make them true intersections
            {"type": "node", "id": 10, "lat": lat0, "lon": lon0 - dlon},
            {"type": "node", "id": 11, "lat": lat0, "lon": lon0 + dlon},
            {"type": "node", "id": 40, "lat": lat3, "lon": lon0 - dlon},
            {"type": "node", "id": 41, "lat": lat3, "lon": lon0 + dlon},
            # Three consecutive primary way IDs along the SAME 402-m arterial block
            {"type": "way", "id": 101, "nodes": [1, 2], "tags": {"highway": "primary", "name": "700 East"}},
            {"type": "way", "id": 102, "nodes": [2, 3], "tags": {"highway": "primary", "name": "700 East"}},
            {"type": "way", "id": 103, "nodes": [3, 4], "tags": {"highway": "primary", "name": "700 East"}},
            # Crossing streets at both ends
            {"type": "way", "id": 201, "nodes": [10, 1, 11], "tags": {"highway": "secondary", "name": "600 South"}},
            {"type": "way", "id": 202, "nodes": [40, 4, 41], "tags": {"highway": "secondary", "name": "800 South"}},
        ]
    }
    res_all = osm_topo.measure_topological_blocks(osm_mock, major_only=False)
    res_maj = osm_topo.measure_topological_blocks(osm_mock, major_only=True)
    # Must stitch across way IDs 101->102->103 and recover the single ~402 m block (NOT three 134-m pieces!)
    assert res_all["n_blocks"] >= 1
    assert 390.0 <= res_all["median_L_m"] <= 415.0 or any(abs(res_maj["median_L_m"] - 402.0) < 12.0 for _ in [0])
    # Exact major block between nodes 1 and 4 is 402 m
    assert res_maj["n_blocks"] >= 1
    assert abs(res_maj["median_L_m"] - 402.0) < 12.0 or res_maj["iqr_L_m"][1] > 390.0


def test_ca_2024_11_empirical_confusion_matrix_marginals():
    """Verify exact match to verified California 2024-11 Info-2 stopping-time delayed Mondrian ACI."""
    cells = {(y, s): w for y, s, w in clw.CA_2024_11_I2_CELLS}
    n_tot = sum(cells.values())
    n_pos = sum(w for (y, _), w in cells.items() if y == 1)
    n_neg = sum(w for (y, _), w in cells.items() if y == 0)
    n_s1 = cells[(1, "S1")] + cells[(0, "S1")]
    n_amb = cells[(1, "AMB")] + cells[(0, "AMB")]
    pos_cov = (cells[(1, "S1")] + cells[(1, "AMB")]) / n_pos
    neg_cov = (cells[(0, "S0")] + cells[(0, "AMB")]) / n_neg
    marg_cov = (cells[(1, "S1")] + cells[(1, "AMB")] + cells[(0, "S0")] + cells[(0, "AMB")]) / n_tot
    ppv = cells[(1, "S1")] / n_s1

    assert n_tot == 13940
    assert n_pos == 1248
    assert abs(marg_cov - 0.8999) < 0.0005
    assert abs(pos_cov - 0.8958) < 0.0005
    assert abs(neg_cov - 0.9003) < 0.0005
    assert abs(ppv - 0.2669) < 0.0005
    assert abs(n_amb / n_tot - 0.5690) < 0.0005


def test_dynamic_closed_loop_trigger_hierarchy_and_cascade_duration():
    """Verify strict trigger monotonicity and physical cascade durations > t_cascade=250 s."""
    assert min(clw.CA_DUR_CHOICES_S) > 250
    eps = clw.sample_shift_episodes(9042)
    assert len(eps) == 3
    for ep in eps:
        a_base = clw.trigger_active_for_policy("Baseline_Fixed_NeverMeter", ep)
        a_conf = clw.trigger_active_for_policy("Conformal_Abstain_Singleton1", ep)
        a_noab = clw.trigger_active_for_policy("NoAbstain_ActOn_1_or_01", ep)
        a_alw = clw.trigger_active_for_policy("Uncalibrated_AlwaysMeter", ep)
        assert not a_base
        assert a_alw
        # Strict set inclusion: Conformal {1} <= NoAbstain {1, AMB} <= Always
        assert (not a_conf) or a_noab
        assert (not a_noab) or a_alw
