from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from cascade_pinn.mechanisms import (
    SensitivityObservation,
    differential_amplification,
    finite_amplitude_amplification,
    summarize_sensitivity,
)


def test_linear_trajectory_has_known_finite_gain() -> None:
    baseline = np.zeros((3, 2))
    perturbed = np.array([[1.0, 0.0], [3.0, 0.0], [3.0, 0.0]])

    result = finite_amplitude_amplification(
        baseline,
        perturbed,
        times=[0.0, 1.0, 2.0],
        time_window=(1.0, 2.0),
        spatial_weights=[1.0, 0.0],
        epsilon=1.0,
    )

    assert result.value == pytest.approx(3.0)
    assert result.numerator == pytest.approx(3.0)
    assert result.normalized_epsilon == pytest.approx(1.0)
    assert result.epsilon_source == "explicit_scalar"
    assert not result.degenerate
    assert not result.diagnostic_only


def test_nonlinear_response_depends_on_finite_epsilon() -> None:
    baseline = np.zeros((2, 1))

    def measure(epsilon: float) -> float:
        perturbed = np.array([[epsilon], [2.0 * epsilon + epsilon**2]])
        return finite_amplitude_amplification(
            baseline,
            perturbed,
            times=[0.0, 1.0],
            time_window=(1.0, 1.0),
            epsilon=epsilon,
        ).value

    assert measure(0.5) == pytest.approx(2.5)
    assert measure(1.0) == pytest.approx(3.0)


def test_zero_input_perturbation_is_reported_as_degenerate() -> None:
    trajectory = np.zeros((2, 2))

    result = finite_amplitude_amplification(
        trajectory,
        trajectory.copy(),
        denominator_floor=1e-6,
    )

    assert result.value == 0.0
    assert result.numerator == 0.0
    assert result.normalized_epsilon == 0.0
    assert result.effective_denominator == pytest.approx(1e-6)
    assert result.denominator_was_floored
    assert result.degenerate


def test_state_and_coordinate_rescaling_leave_normalized_ratio_invariant() -> None:
    baseline = np.zeros((2, 2))
    perturbed = np.array([[2.0, 4.0], [6.0, 12.0]])
    common = {
        "times": [0.0, 1.0],
        "time_window": (1.0, 1.0),
        "spatial_weights": [1.0, 3.0],
        "input_scale": [2.0, 4.0],
        "output_scale": [2.0, 4.0],
    }
    original = finite_amplitude_amplification(baseline, perturbed, **common)
    rescaled = finite_amplitude_amplification(
        baseline * 10.0,
        perturbed * 10.0,
        times=common["times"],
        time_window=common["time_window"],
        spatial_weights=np.asarray(common["spatial_weights"]) * 1_000.0,
        input_scale=np.asarray(common["input_scale"]) * 10.0,
        output_scale=np.asarray(common["output_scale"]) * 10.0,
    )

    assert original.value == pytest.approx(3.0)
    assert rescaled.value == pytest.approx(original.value)
    assert rescaled.normalized_epsilon == pytest.approx(original.normalized_epsilon)


def test_closed_time_window_and_explicit_weights_are_used() -> None:
    baseline = np.zeros((3, 2))
    perturbed = np.array([[100.0, 100.0], [1.0, 3.0], [5.0, 1.0]])

    result = finite_amplitude_amplification(
        baseline,
        perturbed,
        times=[0.0, 1.0, 2.0],
        time_window=(1.0, 2.0),
        time_weights=[99.0, 1.0, 3.0],
        spatial_weights=[1.0, 3.0],
        norm_order=1.0,
        epsilon=1.0,
    )

    # Space means are 2.5 and 2.0; their time-weighted mean is 2.125.
    assert result.value == pytest.approx(2.125)
    assert result.selected_time_indices == (1, 2)
    assert result.spatial_weight_sum == pytest.approx(4.0)
    assert result.time_weight_sum == pytest.approx(4.0)


def test_active_mask_changes_the_declared_measurement_domain() -> None:
    baseline = np.zeros((2, 2))
    perturbed = np.array([[1.0, 1.0], [2.0, 8.0]])

    first = finite_amplitude_amplification(
        baseline,
        perturbed,
        time_window=(1.0, 1.0),
        active_mask=[True, False],
        epsilon=1.0,
    )
    second = finite_amplitude_amplification(
        baseline,
        perturbed,
        time_window=(1.0, 1.0),
        active_mask=[False, True],
        epsilon=1.0,
    )

    assert first.value == pytest.approx(2.0)
    assert second.value == pytest.approx(8.0)
    assert first.n_active_space == second.n_active_space == 1


def test_central_differential_diagnostic_has_known_gain() -> None:
    epsilon = 1e-3
    baseline = np.zeros((2, 1))
    positive = np.array([[epsilon], [3.0 * epsilon]])
    negative = -positive

    result = differential_amplification(
        baseline,
        positive,
        negative_perturbed=negative,
        epsilon=epsilon,
        times=[0.0, 1.0],
        time_window=(1.0, 1.0),
    )

    assert result.value == pytest.approx(3.0)
    assert result.scheme == "central"
    assert result.diagnostic_only
    assert "diagnostic" in result.interpretation.lower()


def test_sensitivity_summary_groups_all_four_axes_and_retains_degeneracy() -> None:
    baseline = np.zeros((2, 1))
    r1 = finite_amplitude_amplification(
        baseline,
        np.array([[1.0], [2.0]]),
        time_window=(1.0, 1.0),
        epsilon=1.0,
    )
    r2 = finite_amplitude_amplification(
        baseline,
        np.array([[0.5], [1.5]]),
        time_window=(1.0, 1.0),
        epsilon=0.5,
    )
    degenerate = finite_amplitude_amplification(baseline, baseline.copy())
    observations = [
        SensitivityObservation("a", r1, "all", 1.0, "coarse", 1.0),
        SensitivityObservation("b", r2, "core", 0.5, "fine", 1_000.0),
        SensitivityObservation("c", degenerate, "all", 0.0, "coarse", 1.0),
    ]

    summary = summarize_sensitivity(observations)

    assert summary.overall.n_total == 3
    assert summary.overall.n_non_degenerate == 2
    assert summary.overall.n_degenerate == 1
    assert len(summary.by_active_set) == 2
    assert len(summary.by_epsilon) == 3
    assert len(summary.by_grid) == 2
    assert len(summary.by_coordinate_scale) == 2
    assert summary.overall.minimum == pytest.approx(2.0)
    assert summary.overall.maximum == pytest.approx(3.0)


@pytest.mark.parametrize(
    ("baseline", "perturbed", "message"),
    [
        (np.array([[np.nan]]), np.zeros((1, 1)), "finite"),
        (np.zeros((2, 1)), np.zeros((2, 2)), "does not match"),
        (np.zeros(2), np.zeros(2), "shape"),
    ],
)
def test_invalid_trajectory_values_and_shapes_raise(
    baseline: np.ndarray, perturbed: np.ndarray, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        finite_amplitude_amplification(baseline, perturbed)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"spatial_weights": [0.0, 0.0]}, "positive"),
        ({"times": [0.0, 0.0]}, "strictly increasing"),
        ({"time_window": (3.0, 4.0)}, "no trajectory samples"),
        ({"active_mask": [1, 0]}, "boolean"),
        ({"output_scale": [1.0, 0.0]}, "strictly positive"),
    ],
)
def test_invalid_measurement_definition_raises(kwargs: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        finite_amplitude_amplification(np.zeros((2, 2)), np.ones((2, 2)), **kwargs)


def test_explicit_scalar_epsilon_rejects_spatial_input_scale() -> None:
    with pytest.raises(ValueError, match="scalar input_scale"):
        finite_amplitude_amplification(
            np.zeros((2, 2)),
            np.ones((2, 2)),
            epsilon=1.0,
            input_scale=[1.0, 2.0],
        )


def test_result_dataclass_rejects_inconsistent_derived_fields() -> None:
    result = finite_amplitude_amplification(
        np.zeros((2, 1)), np.ones((2, 1)), epsilon=1.0
    )

    with pytest.raises(ValueError, match="inconsistent"):
        replace(result, value=result.value + 1.0)
