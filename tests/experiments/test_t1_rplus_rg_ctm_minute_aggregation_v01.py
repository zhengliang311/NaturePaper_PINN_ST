"""Zero-traffic checks for the RG CTM minute-aggregation replay."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/experiments/run_t1_rplus_rg_ctm_minute_aggregation_v01.py"
spec = importlib.util.spec_from_file_location("rg_ctm_minute_aggregation_test", SCRIPT)
assert spec is not None and spec.loader is not None
study = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = study
spec.loader.exec_module(study)


def test_preflight_consumes_no_traffic(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("a zero-traffic preflight called a CTM solver")

    monkeypatch.setattr(study, "_ctm_histories", forbidden)
    result = study.contract_preflight()
    assert result["status"] == "ZERO_TRAFFIC_RG_CTM_AGGREGATION_PREFLIGHT_PASSED"
    assert result["rg_reference_count"] == 10
    assert result["rw_run_count"] == 0
    assert result["traffic_evolution_performed"] is False


def test_local_sum_uses_only_steps_inside_each_interval() -> None:
    sink = np.array(
        [[1.0, 2.0], [2.0, 3.0], [3.0, 4.0], [4.0, 5.0],
         [0.5, 1.5], [1.0, 2.0], [1.5, 2.5], [2.0, 3.0]],
        dtype=np.float64,
    )
    diverge = np.column_stack((np.arange(8.0), np.zeros(8)))
    old, local = study.aggregate_minute_counts(
        sink, diverge, start_step=4, end_step=8, steps_per_minute=2
    )
    expected = np.array([[1.5, 3.5, 9.0], [3.5, 5.5, 13.0]])
    np.testing.assert_allclose(local, expected, rtol=0, atol=0)
    np.testing.assert_allclose(old, expected, rtol=0, atol=0)


def test_local_sum_exposes_global_cumulative_roundoff() -> None:
    sink = np.array(
        [[1e12, 0.0], [0.0, 0.0], [0.1, 0.0], [0.1, 0.0]],
        dtype=np.float64,
    )
    diverge = np.zeros_like(sink)
    old, local = study.aggregate_minute_counts(
        sink, diverge, start_step=2, end_step=4, steps_per_minute=2
    )
    assert local[0, 0] == 0.2
    assert old[0, 0] != local[0, 0]


def test_archived_rg_mapping_and_strict_coverage() -> None:
    _, validated, diagnostic = study._evidence()
    reference = validated["references"][0]
    mechanism = reference["truth_mechanism"]
    profile = reference["profile"]["profile_id"]
    sensors = validated["base_config"]["observation_process"]["sensor_order"]
    values, quantiles = study._archived_arrays(
        diagnostic, mechanism, profile, sensors
    )
    assert values.shape == (40, 3)
    assert all(array.shape == (40, 3) for array in quantiles.values())
    assert values[0, 0] >= 0
    counts = study._coverage_counts(values, values, quantiles, 2100, 0.8)
    assert counts["target_count"] == 75
    assert counts["old_covered_count"] == counts["local_covered_count"]
    assert counts["old_missed_local_covered_count"] == 0
    assert counts["maximum_old_excess_if_local_covered_vehicles"] == 0.0

    for mechanism in study.RPLUS.MECHANISMS:
        for issue in (2100, 2700):
            for level in (0.8, 0.9):
                covered = 0
                targets = 0
                for profile_id in ("RG01", "RG02", "RG03", "RG04", "RG05"):
                    archived, bands = study._archived_arrays(
                        diagnostic, mechanism, profile_id, sensors
                    )
                    result = study._coverage_counts(
                        archived, archived, bands, issue, level
                    )
                    covered += result["old_covered_count"]
                    targets += result["target_count"]
                expected = diagnostic["mechanisms"][mechanism]["issues"][str(issue)][
                    "prior_predictive_ctm_truth"
                ][str(level)]["empirical_coverage"]
                assert abs(covered / targets - expected) < 1e-15


def test_coverage_transition_counts_changes_without_tolerance() -> None:
    old = np.zeros((40, 3), dtype=np.float64)
    local = old.copy()
    local[15, 0] = 1.0
    quantiles = {
        "q05": np.zeros((40, 3)), "q10": np.zeros((40, 3)),
        "q90": np.zeros((40, 3)), "q95": np.zeros((40, 3)),
    }
    counts = study._coverage_counts(old, local, quantiles, 2100, 0.8)
    assert counts == {
        "target_count": 75,
        "old_covered_count": 75,
        "local_covered_count": 74,
        "old_missed_local_covered_count": 0,
        "old_covered_local_missed_count": 1,
        "maximum_old_excess_if_local_covered_vehicles": 0.0,
        "maximum_local_excess_if_old_covered_vehicles": 1.0,
    }
