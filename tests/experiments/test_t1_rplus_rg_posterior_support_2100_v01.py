"""Zero-traffic contracts for the two-reference 2100-s support replay."""

from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/experiments/replay_t1_rplus_rg_posterior_support_2100_v01.py"
spec = importlib.util.spec_from_file_location("rplus_rg_support_2100_test", SCRIPT)
assert spec is not None and spec.loader is not None
support = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = support
spec.loader.exec_module(support)


def test_preflight_admits_two_archived_references_without_physics(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("zero-traffic preflight constructed a physics adapter")

    monkeypatch.setattr(support.RPLUS, "ServerPhysicsAdapter", forbidden)
    admitted = support.preflight()
    assert admitted["audit"]["total_ltm_run_cap"] == 9216
    assert admitted["audit"]["issue_2700_method_request_count"] == 0
    assert admitted["audit"]["new_ctm_run_count"] == admitted["audit"]["rw_run_count"] == 0
    assert [(row["reference"]["profile"]["profile_id"], row["reference"]["truth_mechanism"]) for row in admitted["selected"]] == list(support.VISIBLE.CASES)
    for row in admitted["selected"]:
        assert row["observations"].full_packets[2100] == row["packet"]


def test_2100_method_segments_equal_original_full_runners_with_fake_ltm() -> None:
    admitted = support.preflight()
    row = admitted["selected"][1]
    config = admitted["config"]
    reference = row["reference"]
    observations = row["observations"]
    prior = np.asarray(admitted["validated"]["prior_bank"], dtype=np.float64)

    def fake_ltm(point):
        theta = np.asarray(point, dtype=np.float64)
        values = np.maximum(
            0.0,
            row["ctm"] + 0.1 * (theta[0] - 0.5) + 0.05 * (theta[1] - 0.5) + 0.02 * (theta[2] - 0.5),
        )
        return support.RPLUS.TrajectoryRecord(values, {}, {"solver_steps": 0, "link_steps": 0}, True)

    records = [fake_ltm(point) for point in prior]
    for local_runner, full_runner in (
        (support._run_es_2100, support.RPLUS.run_es_mda_method),
        (support._run_smc_2100, support.RPLUS.run_smc_method),
    ):
        local, budget = local_runner(config, reference, observations, prior, records, fake_ltm)
        full = full_runner(config, reference, observations, prior, records, fake_ltm)
        original_2100 = full["issues"]["2100"]
        assert budget["request_count"] == 2048
        assert np.array_equal(local.parameters, original_2100.parameters)
        assert np.array_equal(local.predictions, original_2100.predictions)
        assert local.diagnostics == original_2100.diagnostics


def test_original_2100_score_comparator_rejects_a_coverage_change() -> None:
    admitted = support.preflight()
    row = admitted["selected"][0]
    formal = admitted["formal"]["development"]["references"][row["reference"]["reference_ordinal"]]
    method = next(item for item in formal["methods"] if item["method_id"] == "ES_MDA")
    expected = method["scores"]
    support._assert_2100_score_parity(expected["2100"], expected, "unchanged")
    changed = copy.deepcopy(expected["2100"])
    changed["coverage"]["FUTURE_TRAFFIC_STATE"]["0.8"]["covered_count"] += 1
    with pytest.raises(ValueError, match="coverage count mismatch"):
        support._assert_2100_score_parity(changed, expected, "changed")


def test_future_windows_keep_all_three_sensors_and_frozen_end_labels() -> None:
    draws = np.zeros((512, 40, 3), dtype=np.float64)
    truth = np.zeros((40, 3), dtype=np.float64)
    demand = support._future_support("RG03", draws, truth, truth)
    supply = support._future_support("RG01", draws, truth, truth)
    assert [(row["first_interval_end_seconds"], row["last_interval_end_seconds"], row["ctm_truth"]["target_count"]) for row in demand] == [(2400, 2760, 21)]
    assert [(row["first_interval_end_seconds"], row["last_interval_end_seconds"], row["ctm_truth"]["target_count"]) for row in supply] == [(2160, 2400, 15), (3180, 3300, 9)]


def test_server_execution_needs_explicit_ack_before_output() -> None:
    output = ROOT / "artifacts/rg-support-2100-ack-test-should-not-exist.json"
    with pytest.raises(RuntimeError, match="server acknowledgement"):
        support.main(["--output", str(output)])
    assert not output.exists()


def test_preflight_uses_existing_server_parity_log(monkeypatch, capsys) -> None:
    seen = []

    def fake_preflight(path):
        seen.append(path)
        return {"audit": {"status": "ZERO_TRAFFIC_RG_POSTERIOR_SUPPORT_PREFLIGHT_PASSED"}}

    monkeypatch.setattr(support, "preflight", fake_preflight)
    assert support.main(["--preflight", "--replay-log", "/existing-stage/run.log"]) == 0
    assert seen == [Path("/existing-stage/run.log")]
    assert "ZERO_TRAFFIC_RG_POSTERIOR_SUPPORT_PREFLIGHT_PASSED" in capsys.readouterr().out
