"""Synthetic, zero-traffic checks for the read-only endpoint summary."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/experiments/summarize_t1_rplus_rg_posterior_endpoint_replay_v01.py"
spec = importlib.util.spec_from_file_location("rg_endpoint_summary_test", SCRIPT)
assert spec is not None and spec.loader is not None
summary = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = summary
spec.loader.exec_module(summary)


def _synthetic_result():
    strict = {
        "old_ctm": [True, False, True, False],
        "same_coordinate_ltm": [False, True, True, False],
        "local_sum_ctm": [True, False, False, False],
    }
    tau = {
        "old_ctm": [True, True, True, False],
        "same_coordinate_ltm": [False, True, True, True],
        "local_sum_ctm": [True, True, False, False],
    }
    lower = {
        "old_ctm": [1.0, -5e-11, 0.5, -2.0],
        "same_coordinate_ltm": [-3.0, 1.0, 0.5, -5e-11],
        "local_sum_ctm": [1.0, -5e-11, -4.0, -2.0],
    }
    comparison = {
        truth: {
            level: {
                "inside_strict": [strict[truth]],
                "inside_tau_1e-10_vehicles": [tau[truth]],
                "signed_distance_from_lower_vehicles": [lower[truth]],
                "signed_distance_from_upper_vehicles": [[1.0] * 4],
            }
            for level in summary.LEVELS
        }
        for truth in summary.TRUTHS
    }
    issue = {
        "future_interval_end_seconds": [2160],
        "posterior_mass": {
            level: {"strict": [[0.75, 0.8, 0.85, 0.8]], "tau_1e-10_vehicles": [[1.0] * 4]}
            for level in summary.LEVELS
        },
        "truth_comparison": comparison,
    }
    reference = {
        "mechanism": "SUPPLY_LOSS",
        "methods": {method: {"issues": {time: issue for time in summary.ISSUES}} for method in summary.METHODS},
    }
    return {
        "status": summary.PARITY_STATUS,
        "reference_count": 1,
        "sensor_order": ["s0", "s1", "s2", "s3"],
        "numerical_sensitivity_tau_vehicles": 1e-10,
        "references": [reference],
    }


def test_summary_counts_mass_inclusion_flips_and_outside_distance(tmp_path, capsys):
    source = tmp_path / "synthetic-replay.json"
    source.write_text(json.dumps(_synthetic_result()), encoding="utf-8")
    assert summary.main([str(source)]) == 0
    line = capsys.readouterr().out.strip()
    assert ": " not in line
    output = json.loads(line)
    assert output["role"] == "RESULT_AFTER_CONSUMED_RG_DIAGNOSTIC_NOT_FORMAL_V0_1_OR_RW"
    assert len(output["groups"]) == 8
    row = output["groups"][0]
    assert (row["method"], row["issue_time_seconds"], row["mechanism"], row["nominal_level"]) == (
        "ES_MDA", 2100, "SUPPLY_LOSS", 0.8
    )
    assert row["coordinate_count"] == 4
    assert row["mean_posterior_mass"] == pytest.approx({"strict": 0.8, "tau": 1.0})
    assert row["inclusion_rate"] == {
        "old_ctm": {"strict": 0.5, "tau": 0.75},
        "same_coordinate_ltm": {"strict": 0.5, "tau": 0.75},
        "local_sum_ctm": {"strict": 0.25, "tau": 0.5},
    }
    assert row["pair_counts"]["strict"] == dict(ctm_only=1, ltm_only=1, both=1, neither=1)
    assert row["pair_counts"]["tau"] == dict(ctm_only=1, ltm_only=1, both=2, neither=0)
    assert row["strict_outside_to_tau_inside_count"] == dict(
        old_ctm=1, same_coordinate_ltm=1, local_sum_ctm=1
    )
    assert row["max_strict_outside_distance_vehicles"] == dict(
        old_ctm=2.0, same_coordinate_ltm=3.0, local_sum_ctm=4.0
    )


def test_non_parity_status_is_refused_before_reading_schema():
    with pytest.raises(ValueError, match="parity status"):
        summary.summarize({"status": "RUNNING"})
