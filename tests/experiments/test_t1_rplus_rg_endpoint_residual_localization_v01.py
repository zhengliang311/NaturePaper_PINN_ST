"""Static synthetic checks; no traffic model is constructed or run."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/experiments/localize_t1_rplus_rg_endpoint_residual_v01.py"
spec = importlib.util.spec_from_file_location("rg_endpoint_residual_localization_test", SCRIPT)
assert spec is not None and spec.loader is not None
localizer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = localizer
spec.loader.exec_module(localizer)


def _comparison(lower, upper):
    return {
        "inside_tau_1e-10_vehicles": [[lo >= -1e-10 and hi >= -1e-10 for lo, hi in zip(lower[:2], upper[:2])],
                                       [lo >= -1e-10 and hi >= -1e-10 for lo, hi in zip(lower[2:], upper[2:])]],
        "signed_distance_from_lower_vehicles": [lower[:2], lower[2:]],
        "signed_distance_from_upper_vehicles": [upper[:2], upper[2:]],
    }


def _result():
    inside = _comparison([1.0] * 4, [1.0] * 4)
    old = _comparison([-1.0, 1.0, 5.0, 1.0], [2.0, 1.0, -4.0, 1.0])
    ltm = _comparison([-0.5, 5.0, 0.5, 1.0], [1.5, -3.0, 0.5, 1.0])
    references = []
    for profile_id, mechanism in localizer.TARGETS:
        methods = {}
        for method in localizer.METHODS:
            comparisons = {
                truth: {
                    "0.8": old if profile_id == "RG03" and method == "ES_MDA" and truth == "old_ctm"
                    else ltm if profile_id == "RG03" and method == "ES_MDA" else inside,
                    "0.9": inside,
                }
                for truth in localizer.TRUTHS
            }
            methods[method] = {"issues": {"2100": {
                "future_interval_end_seconds": [2160, 2220],
                "truth_comparison": comparisons,
            }}}
        references.append({
            "reference_id": f"TEST_{profile_id}_{mechanism}",
            "profile_id": profile_id,
            "mechanism": mechanism,
            "methods": methods,
        })
    return {
        "status": localizer.PARITY_STATUS,
        "numerical_sensitivity_tau_vehicles": 1e-10,
        "reference_count": 2,
        "sensor_order": ["S0", "S1"],
        "references": references,
    }


def test_localizes_misses_by_sensor_and_future_minute_without_traffic(monkeypatch, capsys):
    monkeypatch.setattr(Path, "read_text", lambda self, encoding: json.dumps(_result()))
    assert localizer.main(["synthetic-run-summary.json"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert len(output["rows"]) == 8
    row = output["rows"][0]
    assert (row["profile_id"], row["method"], row["nominal_level"]) == ("RG03", "ES_MDA", 0.8)
    assert row["all_coordinates"] == {
        "coordinate_count": 4,
        "miss_count": {"old_ctm": 2, "same_coordinate_ltm": 2},
        "overlap_counts": {"both_miss": 1, "ctm_only_miss": 1, "ltm_only_miss": 1, "neither_miss": 1},
        "largest_signed_outside_distance_vehicles": {"old_ctm": 4.0, "same_coordinate_ltm": 3.0},
    }
    assert [(r["sensor"], r["miss_count"], r["largest_signed_outside_distance_vehicles"])
            for r in row["by_sensor"]] == [
        ("S0", {"old_ctm": 2, "same_coordinate_ltm": 1},
         {"old_ctm": 4.0, "same_coordinate_ltm": -0.5}),
        ("S1", {"old_ctm": 0, "same_coordinate_ltm": 1},
         {"old_ctm": 0.0, "same_coordinate_ltm": 3.0}),
    ]
    assert [(r["minute_after_issue"], r["interval_end_seconds"], r["overlap_counts"])
            for r in row["by_future_minute"]] == [
        (1, 2160, {"both_miss": 1, "ctm_only_miss": 0, "ltm_only_miss": 1, "neither_miss": 0}),
        (2, 2220, {"both_miss": 0, "ctm_only_miss": 1, "ltm_only_miss": 0, "neither_miss": 1}),
    ]
    assert row["by_future_minute"][0]["largest_signed_outside_distance_vehicles"] == {
        "old_ctm": -1.0, "same_coordinate_ltm": 3.0,
    }
    assert all(r["all_coordinates"]["miss_count"] == {"old_ctm": 0, "same_coordinate_ltm": 0}
               for r in output["rows"][1:])


def test_rejects_non_parity_result_before_reading_comparisons():
    with pytest.raises(ValueError, match="parity status"):
        localizer.localize({"status": "RUNNING"})
