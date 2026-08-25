from __future__ import annotations

import numpy as np
import pytest

from cascade_pinn.mechanisms.viability import (
    ViabilityDecision,
    assess_feedback_viability,
    signed_distance_membership,
)


def assess(lower: float, upper: float, *, margin: float = 0.1):
    return assess_feedback_viability(
        lower,
        upper,
        frozen_positive_margin=margin,
        policy_set_nonempty=True,
        solver_status="CERTIFIED",
        numerical_gap=upper - lower,
    )


def test_viable_requires_lower_bound_strictly_above_margin() -> None:
    viable = assess(0.1001, 0.2)
    boundary = assess(0.1, 0.2)

    assert viable.decision is ViabilityDecision.VIABLE
    assert boundary.decision is ViabilityDecision.UNRESOLVED
    assert not viable.causal_claim_supported
    assert not viable.real_world_safety_guarantee


def test_nonviable_requires_upper_bound_strictly_below_zero() -> None:
    nonviable = assess(-0.3, -1e-6)
    boundary = assess(-0.3, 0.0)

    assert nonviable.decision is ViabilityDecision.NONVIABLE
    assert boundary.decision is ViabilityDecision.UNRESOLVED
    assert "does not show" in nonviable.safety_interpretation


def test_interval_crossing_zero_is_unresolved() -> None:
    result = assess(-0.2, 0.3)

    assert result.decision is ViabilityDecision.UNRESOLVED
    assert result.certified_interval_width == pytest.approx(0.5)


def test_empty_policy_set_uses_negative_infinity_convention() -> None:
    result = assess_feedback_viability(
        -np.inf,
        -np.inf,
        frozen_positive_margin=0.1,
        policy_set_nonempty=False,
        solver_status="EMPTY_POLICY_SET",
        numerical_gap=0.0,
    )

    assert result.decision is ViabilityDecision.EMPTY_POLICY_SET
    assert result.effective_lower == -np.inf
    assert result.effective_upper == -np.inf
    assert result.certified_interval_width is None
    assert "not evidence" in result.safety_interpretation


def test_one_sided_infinite_bounds_are_allowed_for_nonempty_policy_set() -> None:
    unresolved = assess_feedback_viability(
        -np.inf,
        1.0,
        frozen_positive_margin=0.1,
        policy_set_nonempty=True,
        solver_status="TIME_LIMIT_WITH_CERTIFICATE",
        numerical_gap=np.inf,
    )
    viable = assess_feedback_viability(
        0.2,
        np.inf,
        frozen_positive_margin=0.1,
        policy_set_nonempty=True,
        solver_status="CERTIFIED_LOWER_BOUND",
        numerical_gap=np.inf,
    )

    assert unresolved.decision is ViabilityDecision.UNRESOLVED
    assert unresolved.certified_interval_width == np.inf
    assert viable.decision is ViabilityDecision.VIABLE


@pytest.mark.parametrize(
    ("lower", "upper", "message"),
    [
        (1.0, 0.0, "must not exceed"),
        (np.nan, 1.0, "finite or -infinity"),
        (0.0, np.nan, r"finite or \+infinity"),
        (np.inf, np.inf, "finite or -infinity"),
        (-np.inf, -np.inf, r"finite or \+infinity"),
    ],
)
def test_invalid_nonempty_bounds_raise(lower: float, upper: float, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        assess_feedback_viability(
            lower,
            upper,
            frozen_positive_margin=0.1,
            policy_set_nonempty=True,
            solver_status="CERTIFIED",
            numerical_gap=0.0,
        )


@pytest.mark.parametrize("bounds", [(0.0, 1.0), (-np.inf, 1.0)])
def test_empty_policy_set_rejects_finite_or_mixed_bounds(bounds: tuple[float, float]) -> None:
    with pytest.raises(ValueError, match="both certified bounds"):
        assess_feedback_viability(
            *bounds,
            frozen_positive_margin=0.1,
            policy_set_nonempty=False,
            solver_status="EMPTY_POLICY_SET",
            numerical_gap=0.0,
        )


@pytest.mark.parametrize("margin", [0.0, -0.1, np.nan, np.inf])
def test_frozen_margin_must_be_positive_and_finite(margin: float) -> None:
    with pytest.raises(ValueError, match="strictly positive"):
        assess_feedback_viability(
            0.0,
            1.0,
            frozen_positive_margin=margin,
            policy_set_nonempty=True,
            solver_status="CERTIFIED",
            numerical_gap=1.0,
        )


@pytest.mark.parametrize("gap", [-1.0, np.nan, -np.inf])
def test_numerical_gap_validation(gap: float) -> None:
    with pytest.raises(ValueError, match="numerical_gap"):
        assess_feedback_viability(
            0.0,
            1.0,
            frozen_positive_margin=0.1,
            policy_set_nonempty=True,
            solver_status="CERTIFIED",
            numerical_gap=gap,
        )


def test_solver_status_must_be_nonempty() -> None:
    with pytest.raises(ValueError, match="solver_status"):
        assess_feedback_viability(
            0.0,
            1.0,
            frozen_positive_margin=0.1,
            policy_set_nonempty=True,
            solver_status="  ",
            numerical_gap=1.0,
        )


def test_signed_distance_membership_uses_closed_tolerance_band() -> None:
    values = np.array([-1.0, -0.1, 0.0, 0.1, 1.0])

    result = signed_distance_membership(values, tolerance=0.1)

    np.testing.assert_array_equal(
        result,
        np.array(["outside", "boundary", "boundary", "boundary", "inside"]),
    )


def test_signed_distance_scalar_follows_positive_inside_convention() -> None:
    assert signed_distance_membership(2.0, tolerance=0.0) == "inside"
    assert signed_distance_membership(-2.0, tolerance=0.0) == "outside"
    assert signed_distance_membership(0.0, tolerance=0.0) == "boundary"


@pytest.mark.parametrize("values", [[0.0, np.nan], [0.0, np.inf], []])
def test_invalid_signed_distance_values_raise(values: list[float]) -> None:
    with pytest.raises(ValueError):
        signed_distance_membership(values, tolerance=0.0)


@pytest.mark.parametrize("tolerance", [-1.0, np.nan, np.inf])
def test_invalid_signed_distance_tolerance_raises(tolerance: float) -> None:
    with pytest.raises(ValueError, match="tolerance"):
        signed_distance_membership([0.0], tolerance=tolerance)
