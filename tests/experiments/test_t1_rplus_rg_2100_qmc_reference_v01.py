"""Zero-traffic tests for the independent 2100-s RG numerical reference."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/experiments/reference_t1_rplus_rg_2100_qmc_v01.py"
spec = importlib.util.spec_from_file_location("t1_rplus_rg_qmc_reference_test", SCRIPT)
assert spec is not None and spec.loader is not None
qref = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = qref
spec.loader.exec_module(qref)


def test_preflight_is_zero_traffic_and_selects_only_two_consumed_cases(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("preflight constructed a traffic adapter")

    monkeypatch.setattr(qref.RPLUS, "ServerPhysicsAdapter", forbidden)
    admitted = qref.preflight()
    assert admitted["audit"]["total_ltm_run_cap"] == 16384
    assert admitted["audit"]["max_workers"] == 4
    assert admitted["audit"]["new_ctm_run_count"] == admitted["audit"]["rw_run_count"] == 0
    assert [
        (row["reference"]["profile"]["profile_id"], row["reference"]["truth_mechanism"])
        for row in admitted["selected"]
    ] == list(qref.VISIBLE.CASES)
    assert all(row["packet"].issue_time_seconds == 2100 for row in admitted["selected"])


def test_fixed_sobol_seeds_repeat_and_batches_are_distinct() -> None:
    first = qref.sobol_points(5, 0, exponent=3)
    assert np.array_equal(first, qref.sobol_points(5, 0, exponent=3))
    assert first.shape == (8, 3)
    assert np.all((first >= 0.0) & (first <= 1.0))
    assert not np.array_equal(first, qref.sobol_points(5, 1, exponent=3))


def test_weighted_inverse_cdf_and_log_weight_accounting() -> None:
    values = np.array([[1.0], [2.0], [3.0], [4.0], [5.0]])
    weights = np.array([0.01, 0.04, 0.05, 0.40, 0.50])
    assert qref.weighted_quantiles(values, weights)[:, 0].tolist() == [2.0, 3.0, 4.0, 5.0, 5.0]
    likelihood = np.array([-3.0, -2.0, -1.0, 0.0])
    normalized, diagnostics = qref._weights(likelihood)
    assert np.isclose(np.sum(normalized), 1.0)
    assert np.isclose(diagnostics["importance_ess"], 1.0 / np.sum(normalized**2))
    assert np.isclose(diagnostics["log_mean_likelihood_kernel"], qref.logsumexp(likelihood) - np.log(4))


def test_fake_ltm_uses_only_visible_packet_and_preserves_nesting() -> None:
    row = qref.preflight()["selected"][0]
    calls = []

    def fake_ltm(point: np.ndarray):
        calls.append(point.copy())
        counts = np.full((40, 3), 8.0 + 3.0 * point[0] + point[1] + 0.5 * point[2])
        return qref.RPLUS.TrajectoryRecord(
            counts, {}, {"solver_steps": 0, "link_steps": 0}, True
        )

    result = qref.evaluate_batch(
        row["reference"]["reference_ordinal"], 0,
        row["reference"]["profile"]["profile_id"], row["packet"], fake_ltm,
        exponent=3, prefix_sizes=(4, 8),
    )
    assert len(calls) == 8
    assert np.array_equal(np.stack(calls), result["parameters"])
    assert np.array_equal(
        result["log_likelihood"],
        qref.RPLUS._packet_log_likelihoods(result["predictions"], row["packet"]),
    )
    assert [part["point_count"] for part in result["summary"]["prefixes"]] == [4, 8]
    assert result["summary"]["prefixes"][-1]["importance_ess"] <= 8.0
    assert result["budget"]["solver_attempt_count"] == 8
    assert result["budget"]["cache_hit_count"] == 0
    assert all(
        len(window["quantiles_vehicles"]) == 5
        for part in result["summary"]["prefixes"]
        for window in part["windows"]
    )


def test_truth_is_compared_after_weights_are_fixed() -> None:
    row = qref.preflight()["selected"][0]

    def fake_ltm(point: np.ndarray):
        return qref.RPLUS.TrajectoryRecord(
            np.full((40, 3), 8.0 + point[0]), {}, {"solver_steps": 0, "link_steps": 0}, True
        )

    computed = qref.evaluate_batch(
        row["reference"]["reference_ordinal"], 0, "RG03", row["packet"], fake_ltm,
        exponent=3, prefix_sizes=(4, 8),
    )["summary"]
    batch = {"reference_id": row["reference"]["reference_id"], **computed}
    weights_before = batch["prefixes"][-1]["importance_ess"]
    quantiles_before = batch["prefixes"][-1]["windows"][0]["quantiles_vehicles"]
    qref._compare_after_weighting([batch], {"selected": [row]})
    assert batch["prefixes"][-1]["importance_ess"] == weights_before
    assert batch["prefixes"][-1]["windows"][0]["quantiles_vehicles"] == quantiles_before
    assert "ctm" in batch["prefixes"][-1]["windows"][0]["truth_comparison_after_weighting"]


def test_physically_invalid_fake_ltm_counts_attempt_before_failure() -> None:
    row = qref.preflight()["selected"][0]
    progress = {}

    def invalid_ltm(point: np.ndarray):
        return qref.RPLUS.TrajectoryRecord(
            np.zeros((40, 3)), {}, {"solver_steps": 1, "link_steps": 1}, False
        )

    with pytest.raises(qref.RPLUS.PhysicalInvalidity):
        qref.evaluate_batch(
            row["reference"]["reference_ordinal"], 0, "RG03", row["packet"], invalid_ltm,
            exponent=2, prefix_sizes=(2, 4), progress_sink=progress,
        )
    assert progress["solver_attempt_count"] == 1
    assert progress["physical_invalidity_count"] == 1


@pytest.mark.parametrize("bad_counts", [np.zeros((39, 3)), np.full((40, 3), np.nan)])
def test_malformed_fake_ltm_is_rejected_and_attempt_counted(bad_counts: np.ndarray) -> None:
    row = qref.preflight()["selected"][0]
    progress = {}

    def malformed_ltm(point: np.ndarray):
        return qref.RPLUS.TrajectoryRecord(
            bad_counts, {}, {"solver_steps": 1, "link_steps": 1}, True
        )

    with pytest.raises(qref.RPLUS.MethodFailure, match="invalid observations"):
        qref.evaluate_batch(
            row["reference"]["reference_ordinal"], 0, "RG03", row["packet"], malformed_ltm,
            exponent=2, prefix_sizes=(2, 4), progress_sink=progress,
        )
    assert progress["solver_attempt_count"] == 1


def test_main_refuses_local_traffic_before_creating_output() -> None:
    output = ROOT / "artifacts/rg-qmc-2100-ack-test-should-not-exist"
    with pytest.raises(RuntimeError, match="server acknowledgement"):
        qref.main(["--output-dir", str(output)])
    assert not output.exists()
