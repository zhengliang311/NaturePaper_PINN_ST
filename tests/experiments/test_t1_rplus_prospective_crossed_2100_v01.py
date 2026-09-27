"""Zero-traffic tests for the prospective crossed 2100-s diagnostic."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import poisson


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/experiments/run_t1_rplus_prospective_crossed_2100_v01.py"
spec = importlib.util.spec_from_file_location("t1_rplus_crossed_2100_test", SCRIPT)
assert spec is not None and spec.loader is not None
crossed = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = crossed
spec.loader.exec_module(crossed)


def fake_record(point: np.ndarray) -> object:
    counts = np.full((40, 3), 4.0 + 2.0 * point[0] + point[1])
    return crossed.RPLUS.TrajectoryRecord(
        counts, {}, {"solver_steps": 0, "link_steps": 0}, True
    )


def test_preflight_does_not_construct_traffic_adapter(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("preflight constructed a traffic adapter")

    monkeypatch.setattr(crossed.RPLUS, "ServerPhysicsAdapter", forbidden)
    admitted = crossed.preflight()
    assert admitted["validated"]["prior_bank"].shape == (512, 3)
    assert crossed.main(["--preflight"]) == 0


def test_common_uniform_inverse_poisson_matches_cdf_and_hides_missing() -> None:
    means = np.full((40, 3), 1.0)
    means[:, 1] = 4.0
    uniforms = np.full((40, 3), 0.5)
    uniforms[0, 0] = 0.0
    retained = np.ones((40, 3), dtype=bool)
    retained[0, 2] = False
    observed = crossed.inverse_poisson_counts(means, uniforms, retained)
    assert observed[0, 0] == 0.0
    assert np.isnan(observed[0, 2])
    assert np.all(observed[retained] >= 0.0)
    assert np.all(poisson.cdf(observed[retained].astype(int), means[retained]) >= uniforms[retained])
    positive = observed[retained] > 0
    assert np.all(poisson.cdf(observed[retained][positive].astype(int) - 1, means[retained][positive]) < uniforms[retained][positive])
    raised = crossed.inverse_poisson_counts(means + 3.0, uniforms, retained)
    assert np.all(raised[retained] >= observed[retained])


def test_shared_packets_reuse_mask_uniforms_and_only_2100_information() -> None:
    config = crossed.preflight()["config"]
    truths = {
        (mechanism, generator): np.full((40, 3), 2.0 + mechanism + (generator == "LTM"))
        for mechanism in (0, 1) for generator in ("CTM", "LTM")
    }
    packets = crossed.shared_observation_packets(config, truths)
    assert len(packets) == 8
    assert all(packet.issue_time_seconds == 2100 for packet in packets.values())
    indices = {packet.flat_indices for packet in packets.values()}
    assert len(indices) == 1
    ends = crossed.RPLUS.interval_end_seconds(1200, 3600, 60)
    delays = np.asarray(config["observation_process"]["sensor_delay_seconds"])
    assert all(ends[index // 3] + delays[index % 3] <= 2100 for index in next(iter(indices)))
    assert packets[(0, "CTM", 0)].transformed_counts != packets[(0, "CTM", 1)].transformed_counts


def test_qmc_reuses_one_trajectory_bank_for_both_likelihoods() -> None:
    first = crossed.sobol_points(0, 0, exponent=3)
    assert np.array_equal(first, crossed.sobol_points(0, 0, exponent=3))
    assert not np.array_equal(first, crossed.sobol_points(0, 1, exponent=3))
    calls = []

    def evaluator(point):
        calls.append(point.copy())
        return fake_record(point)

    bank = crossed.qmc_trajectory_batch(0, 0, evaluator, exponent=3)
    assert len(calls) == 8
    packet = crossed.RPLUS.assimilation_packet(
        crossed.RPLUS.MECHANISMS[0], 2100,
        np.full((40, 3), 5.0), np.ones((40, 3), dtype=bool),
    )
    anscombe = crossed.weighted_qmc(packet, bank, likelihood="ANSCOMBE")
    exact = crossed.weighted_qmc(packet, bank, likelihood="POISSON")
    assert len(calls) == 8
    assert np.isclose(np.sum(anscombe["weights"]), 1.0)
    assert np.isclose(np.sum(exact["weights"]), 1.0)
    assert not np.array_equal(anscombe["weights"], exact["weights"])


def test_2100_es_mda_never_calls_original_two_issue_driver(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("the original 2700-s-capable driver was called")

    monkeypatch.setattr(crossed.RPLUS, "run_es_mda_method", forbidden)
    config = crossed.preflight()["config"]
    prior = crossed.preflight()["validated"]["prior_bank"]
    records = [fake_record(point) for point in prior]
    packet = crossed.RPLUS.assimilation_packet(
        crossed.RPLUS.MECHANISMS[0], 2100,
        np.full((40, 3), 5.0), np.eye(40, 3, dtype=bool),
    )
    first = crossed.es_mda_2100(config, packet, prior, records, fake_record)
    second = crossed.es_mda_2100(config, packet, prior, records, fake_record)
    assert first["budget"]["request_count"] == 2048
    assert set(first["budget"]["phase_request_count"]) == {
        "ISSUE_2100_INFERENCE", "ISSUE_2100_PREDICTION"
    }
    assert np.array_equal(first["parameters"], second["parameters"])
    assert np.array_equal(first["predictions"], second["predictions"])


def test_weighted_crps_and_left_continuous_future_intervals() -> None:
    draws = np.asarray([1.0, 4.0, 7.0])
    weights = np.asarray([0.2, 0.3, 0.5])
    truth = np.asarray(3.0)
    brute = np.sum(weights * np.abs(draws - truth)) - 0.5 * np.sum(
        weights[:, None] * weights[None, :] * np.abs(draws[:, None] - draws[None, :])
    )
    assert np.isclose(crossed.weighted_crps(draws, weights, truth), brute)
    config = crossed.preflight()["config"]
    points = np.tile(crossed.COORDINATE, (3, 1))
    predictions = np.stack([np.full((40, 3), value) for value in draws])
    result = crossed.score_posterior(
        config, crossed.RPLUS.MECHANISMS[0], points, predictions,
        weights, np.full((40, 3), 3.0),
    )
    assert result["windows"]["ALL_FUTURE"]["target_count"] == 75
    assert result["windows"]["EARLY"]["target_count"] == 15
    assert result["windows"]["RECOVERY"]["target_count"] == 30
    assert result["windows"]["LATE"]["target_count"] == 9
    assert result["windows"]["ALL_FUTURE"]["quantiles_vehicles"][1][0] == 1.0


def test_main_refuses_local_traffic_before_output_creation() -> None:
    output = ROOT / "artifacts/t1-crossed-ack-test-should-not-exist"
    with pytest.raises(RuntimeError, match="server acknowledgement"):
        crossed.main(["--output-dir", str(output)])
    assert not output.exists()
