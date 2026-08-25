from __future__ import annotations

import numpy as np
import pytest

from cascade_pinn.evaluation import brier_score, ensemble_crps
from cascade_pinn.evaluation.proper_scores import _clip_roundoff_negative


def test_empirical_ensemble_crps_matches_two_member_analytic_case() -> None:
    result = ensemble_crps(np.array([1.0]), np.array([[0.0, 2.0]]))
    assert result.value == pytest.approx(0.5)
    assert result.component_scores[0] == pytest.approx(0.5)
    assert result.estimator == "empirical_cdf"


def test_fair_ensemble_crps_is_explicitly_distinct() -> None:
    result = ensemble_crps(
        np.array([1.0]),
        np.array([[0.0, 2.0]]),
        estimator="fair_finite_ensemble",
    )
    assert result.value == pytest.approx(0.0)
    with pytest.raises(ValueError, match="at least two"):
        ensemble_crps(
            np.array([1.0]),
            np.array([[1.0]]),
            estimator="fair_finite_ensemble",
        )


def test_crps_scale_is_dimensionless_and_weight_mask_audited() -> None:
    truth = np.array([10.0, 20.0, 30.0])
    draws = np.array([[8.0, 12.0], [18.0, 22.0], [0.0, 60.0]])
    result = ensemble_crps(
        truth,
        draws,
        scale=np.array([2.0, 2.0, 10.0]),
        weights=np.array([1.0, 3.0, 99.0]),
        active_mask=np.array([True, True, False]),
    )
    assert result.dimensionless is True
    assert result.value == pytest.approx(0.5)
    assert result.weight_sum == pytest.approx(4.0)
    assert result.n_total == 3
    assert result.n_active == 2
    assert result.n_excluded == 1


def test_ensemble_axis_can_be_moved_but_other_shapes_must_match() -> None:
    truth = np.array([1.0, 2.0])
    draws_member_first = np.array([[0.0, 1.0], [2.0, 3.0], [1.0, 2.0]])
    result = ensemble_crps(truth, draws_member_first, ensemble_axis=0)
    assert result.component_scores.shape == truth.shape
    with pytest.raises(ValueError, match="exactly match"):
        ensemble_crps(np.ones(2), np.ones((3, 3)), ensemble_axis=0)
    with pytest.raises(TypeError, match="integer"):
        ensemble_crps(np.ones(2), np.ones((2, 3)), ensemble_axis=1.5)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("outcomes", "probabilities", "message"),
    [
        ([0.0, 0.5], [0.1, 0.2], "binary"),
        ([0.0, 1.0], [-0.1, 0.2], r"\[0, 1\]"),
        ([0.0, 1.0], [0.1], "identical"),
    ],
)
def test_brier_rejects_invalid_inputs(
    outcomes: list[float], probabilities: list[float], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        brier_score(outcomes, probabilities)


def test_brier_weighted_mean_and_mask() -> None:
    result = brier_score(
        np.array([0.0, 1.0, 1.0]),
        np.array([0.2, 0.8, 0.0]),
        weights=np.array([1.0, 3.0, 100.0]),
        active_mask=np.array([True, True, False]),
    )
    assert result.value == pytest.approx(0.04)
    assert result.n_excluded == 1


def test_scores_fail_closed_on_missing_values_and_empty_effective_set() -> None:
    with pytest.raises(ValueError, match="finite"):
        brier_score([0.0, np.nan], [0.1, 0.2])
    with pytest.raises(ValueError, match="positive weight"):
        ensemble_crps(
            [0.0, 1.0],
            [[0.0, 0.0], [1.0, 1.0]],
            active_mask=np.array([False, False]),
        )


def test_negative_weights_and_nonboolean_mask_are_rejected() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        brier_score([0.0, 1.0], [0.1, 0.9], weights=[1.0, -1.0])
    with pytest.raises(TypeError, match="boolean"):
        brier_score([0.0, 1.0], [0.1, 0.9], active_mask=[1, 0])


def test_score_summary_arrays_are_immutable_copies() -> None:
    outcomes = np.array([0.0, 1.0])
    result = brier_score(outcomes, np.array([0.2, 0.8]))
    outcomes[:] = 1.0
    assert np.allclose(result.component_scores, np.array([0.04, 0.04]))
    with pytest.raises(ValueError, match="read-only"):
        result.component_scores[0] = 1.0


@pytest.mark.parametrize("estimator", ["empirical_cdf", "fair_finite_ensemble"])
def test_sorted_crps_formula_matches_brute_force(estimator: str) -> None:
    rng = np.random.default_rng(117)
    draws = rng.normal(size=(7, 13))
    truth = rng.normal(size=7)
    result = ensemble_crps(truth, draws, estimator=estimator)
    first = np.mean(np.abs(draws - truth[:, None]), axis=1)
    pairwise_sum = np.sum(np.abs(draws[:, :, None] - draws[:, None, :]), axis=(1, 2))
    denominator = 2 * 13 * (13 if estimator == "empirical_cdf" else 12)
    brute = first - pairwise_sum / denominator
    assert np.allclose(result.component_scores, brute, rtol=1e-14, atol=1e-14)


@pytest.mark.parametrize("estimator", ["empirical_cdf", "fair_finite_ensemble"])
def test_crps_is_numerically_stable_under_a_large_common_translation(
    estimator: str,
) -> None:
    deltas = np.array(
        [-6.0, 0.0, 4.0, 6.0, -4.0, -6.0, -6.0, 8.0, -4.0, -8.0]
    )
    truth_delta = -8.0
    origin = 1.0e16

    centered = ensemble_crps(
        np.array([truth_delta]),
        deltas[None, :],
        estimator=estimator,
    )
    translated = ensemble_crps(
        np.array([origin + truth_delta]),
        (origin + deltas)[None, :],
        estimator=estimator,
    )

    assert translated.component_scores[0] == pytest.approx(
        centered.component_scores[0],
        rel=0.0,
        abs=1e-14,
    )


def test_roundoff_guard_clips_only_numerically_negligible_negatives() -> None:
    epsilon = np.finfo(np.float64).eps
    guarded = _clip_roundoff_negative(
        "test score",
        np.array([-epsilon, 0.25]),
        np.array([1.0, 1.0]),
        np.array([1.0, 1.0]),
    )
    assert np.array_equal(guarded, np.array([0.0, 0.25]))


def test_roundoff_guard_fails_closed_on_material_nonnegativity_breach() -> None:
    with pytest.raises(FloatingPointError, match="beyond its roundoff bound"):
        _clip_roundoff_negative(
            "test score",
            np.array([-1.0e-4]),
            np.array([1.0]),
            np.array([1.0]),
        )
