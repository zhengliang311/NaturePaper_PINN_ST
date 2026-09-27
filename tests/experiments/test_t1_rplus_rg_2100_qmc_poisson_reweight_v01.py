"""Zero-traffic tests of the archived-QMC exact-Poisson reweight."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import numpy as np
import pytest
from scipy.special import gammaln


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/experiments/reweight_t1_rplus_rg_2100_qmc_poisson_v01.py"
spec = importlib.util.spec_from_file_location("t1_rplus_rg_poisson_reweight_test", SCRIPT)
assert spec is not None and spec.loader is not None
reweight = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = reweight
spec.loader.exec_module(reweight)


def test_original_visible_packets_invert_to_integer_poisson_observations(monkeypatch) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("Poisson preflight constructed a traffic adapter")

    monkeypatch.setattr(reweight.RPLUS, "ServerPhysicsAdapter", forbidden)
    admitted = reweight.QMC.preflight()
    counts = [reweight.visible_integer_counts(row["packet"]) for row in admitted["selected"]]
    assert [len(values) for values in counts] == [32, 36]
    assert all(np.all(values >= 0) for values in counts)


def test_exact_poisson_zero_rate_and_logsumexp_normalization() -> None:
    predictions = np.zeros((2, 40, 3))
    predictions[:, 0, 1] = 2.0
    predictions[1, 0, 0] = 1.0
    log_likelihood = reweight.exact_poisson_log_likelihood(
        predictions, np.array([0, 1]), np.array([0, 1])
    )
    assert np.allclose(log_likelihood, [np.log(2) - 2, np.log(2) - 3])
    weights, diagnostics = reweight.normalized_poisson_weights(log_likelihood)
    assert np.isclose(weights.sum(), 1.0)
    assert np.isclose(diagnostics["importance_ess"], 1 / np.sum(weights**2))
    impossible = reweight.exact_poisson_log_likelihood(
        predictions, np.array([0]), np.array([1])
    )
    assert np.isneginf(impossible[0])
    assert impossible[1] == -1 - gammaln(2)
    impossible_weights, _ = reweight.normalized_poisson_weights(impossible)
    assert np.array_equal(impossible_weights, [0.0, 1.0])


def test_fake_saved_anscombe_summary_and_poisson_windows_agree_on_same_draws() -> None:
    row = reweight.QMC.preflight()["selected"][0]
    parameters = np.linspace(0.05, 0.95, 24).reshape(8, 3)
    predictions = np.stack([np.full((40, 3), 3.0 + i) for i in range(8)])
    anscombe = reweight.RPLUS._packet_log_likelihoods(predictions, row["packet"])
    archived = {
        "profile_id": "RG03",
        "prefixes": reweight.QMC.summarize_batch(
            parameters, predictions, anscombe, "RG03", prefix_sizes=(4, 8)
        )["prefixes"],
    }
    reweight._assert_saved_anscombe_summary(
        parameters, predictions, anscombe, row["packet"], archived
    )
    y = reweight.visible_integer_counts(row["packet"])
    poisson = reweight.exact_poisson_log_likelihood(
        predictions, np.asarray(row["packet"].flat_indices), y
    )
    prefixes = reweight._prefix_summaries(
        parameters, predictions, poisson, "RG03", prefix_sizes=(4, 8)
    )
    assert [part["point_count"] for part in prefixes] == [4, 8]
    assert len(prefixes[-1]["windows"][0]["quantiles_vehicles"]) == 5
    assert prefixes[-1]["importance_ess"] <= 8
    archived["prefixes"][-1]["parameter_quantiles_normalized"][0][0] += 0.01
    with pytest.raises(ValueError, match="parameter summary"):
        reweight._assert_saved_anscombe_summary(
            parameters, predictions, anscombe, row["packet"], archived
        )


def test_fake_saved_npz_reweights_without_a_traffic_solver(tmp_path: Path, monkeypatch) -> None:
    row = reweight.QMC.preflight()["selected"][0]
    grid = np.linspace(0.0, 1.0, reweight.QMC.BATCH_SIZE, endpoint=False)
    parameters = np.column_stack((grid, 1.0 - grid, np.mod(13.0 * grid, 1.0)))
    predictions = np.broadcast_to(
        (4.0 + 3.0 * grid)[:, None, None],
        (reweight.QMC.BATCH_SIZE, 40, 3),
    ).copy()
    anscombe = reweight.RPLUS._packet_log_likelihoods(predictions, row["packet"])
    original = reweight.QMC.summarize_batch(parameters, predictions, anscombe, "RG03")
    archive_path = tmp_path / "RG03-batch-0.npz"
    np.savez_compressed(
        archive_path, parameters=parameters, interval_counts=predictions,
        visible_log_likelihood=anscombe,
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("a traffic solver was constructed")

    monkeypatch.setattr(reweight.RPLUS, "ServerPhysicsAdapter", forbidden)
    result = reweight.analyze_saved_batch(
        archive_path,
        {
            "reference_id": row["reference"]["reference_id"],
            "profile_id": "RG03",
            "batch_index": 0,
            **original,
        },
        row["packet"], reweight.visible_integer_counts(row["packet"]),
    )
    assert result["visible_observation_count"] == 32
    assert [prefix["point_count"] for prefix in result["poisson_prefixes"]] == [1024, 2048, 4096]
    assert 0.0 <= result["normalized_weight_total_variation"] <= 1.0
    assert result["poisson_prefixes"][-1]["importance_ess"] <= 4096


def test_preflight_selects_exact_four_archived_batch_names() -> None:
    qmc_dir = ROOT / "artifacts/remote_evidence/t1_rplus_rg_qmc_f56c04c_gpu2_r1"
    admitted = reweight.preflight(qmc_dir, reweight.QMC.VISIBLE.REPLAY_LOG)
    assert [row["full_server_artifact"] for row in admitted["qmc_summary"]["batches"]] == [
        "RG03-batch-0.npz", "RG03-batch-1.npz", "RG01-batch-0.npz", "RG01-batch-1.npz"
    ]
    assert admitted["qmc_summary"]["total_ltm_run_count"] == 16_384
