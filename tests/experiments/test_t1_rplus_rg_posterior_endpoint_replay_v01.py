"""Focused zero-traffic contracts for the consumed-RG posterior replay."""

from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/experiments/run_t1_rplus_rg_posterior_endpoint_replay_v01.py"
spec = importlib.util.spec_from_file_location("rplus_rg_posterior_replay_test", SCRIPT)
assert spec is not None and spec.loader is not None
replay = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = replay
spec.loader.exec_module(replay)


def test_preflight_uses_only_archived_rg_counts_and_no_physics(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("zero-traffic preflight constructed a physics adapter")

    monkeypatch.setattr(replay.RPLUS, "ServerPhysicsAdapter", forbidden)
    admitted = replay.preflight()
    audit = admitted["audit"]
    assert audit["status"] == "ZERO_TRAFFIC_RG_REPLAY_PREFLIGHT_PASSED"
    assert audit["reference_count"] == 10
    assert audit["method_ltm_request_cap"] == 81_920
    assert audit["common_prior_ltm_run_cap"] == 1_024
    assert audit["new_ctm_run_count"] == audit["rw_run_count"] == 0
    assert audit["traffic_evolution_performed"] is False
    first = admitted["references"][0]
    truths = admitted["truths"][first["reference_id"]]
    assert truths["old_ctm"].shape == (40, 3)
    assert truths["same_coordinate_ltm"].shape == (40, 3)
    assert truths["local_sum_ctm"].shape == (40, 3)
    assert np.max(np.abs(truths["local_sum_ctm"] - truths["old_ctm"])) < 2e-11
    with pytest.raises(RuntimeError, match="acknowledgement"):
        replay.run_replay(admitted, server_ack="")


def test_replay_score_parity_fails_on_coverage_or_crps_change() -> None:
    formal = replay._read_json(replay.FORMAL_PATH)
    scored = formal["development"]["references"][0]["common_prior_scores"]
    replay._assert_score_parity(scored, scored, "unchanged")
    changed = copy.deepcopy(scored)
    changed["2100"]["coverage"]["FUTURE_TRAFFIC_STATE"]["0.8"]["covered_count"] += 1
    with pytest.raises(ValueError, match="coverage count mismatch"):
        replay._assert_score_parity(changed, scored, "changed")
    changed = copy.deepcopy(scored)
    changed["2700"]["component_crps"]["FUTURE_TRAFFIC_STATE"] += 1e-6
    with pytest.raises(ValueError, match="score mismatch"):
        replay._assert_score_parity(changed, scored, "changed")


def test_future_endpoints_mass_and_signed_truth_distance() -> None:
    draws = np.zeros((512, 40, 3), dtype=np.float64)
    draws[:, 15, 0] = np.linspace(0.0, 1.0, 512)
    q10 = float(np.quantile(draws[:, 15, 0], (1.0 - 0.8) / 2.0, method="linear"))
    old_ctm = np.zeros((40, 3), dtype=np.float64)
    old_ctm[15, 0] = q10 - 5e-11
    same_ltm = np.zeros((40, 3), dtype=np.float64)
    same_ltm[15, 0] = q10 + 5e-11
    posterior = replay.RPLUS.PosteriorIssueResult(
        np.zeros((512, 3)), draws, {}
    )
    result = replay._future_payload(
        posterior,
        2100,
        {
            "old_ctm": old_ctm,
            "same_coordinate_ltm": same_ltm,
            "local_sum_ctm": old_ctm.copy(),
        },
    )
    assert result["future_interval_end_seconds"][0] == 2160
    assert result["q10_vehicles"][0][0] == q10
    assert result["q90_vehicles"][0][0] > q10
    formal80 = replay.RPLUS.central_interval_coverage(
        draws[:, 15:16, 0:1], np.asarray([[q10]]), 0.8
    )
    formal90 = replay.RPLUS.central_interval_coverage(
        draws[:, 15:16, 0:1], np.asarray([[q10]]), 0.9
    )
    assert result["q10_vehicles"][0][0] == formal80.lower[0, 0]
    assert result["q90_vehicles"][0][0] == formal80.upper[0, 0]
    assert result["q05_vehicles"][0][0] == formal90.lower[0, 0]
    assert result["q95_vehicles"][0][0] == formal90.upper[0, 0]
    assert result["posterior_mass"]["0.8"]["strict"][0][0] == pytest.approx(0.8, abs=0.01)
    old = result["truth_comparison"]["old_ctm"]["0.8"]
    ltm = result["truth_comparison"]["same_coordinate_ltm"]["0.8"]
    assert old["signed_distance_from_lower_vehicles"][0][0] < 0
    assert old["inside_strict"][0][0] is False
    assert old["inside_tau_1e-10_vehicles"][0][0] is True
    assert ltm["inside_strict"][0][0] is True
