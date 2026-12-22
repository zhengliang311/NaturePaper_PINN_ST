"""Conservative classification of certified feedback-viability bounds.

This module does not solve a control problem or search a policy set.  It only
classifies externally certified lower and upper bounds under a frozen policy
set, uncertainty set, horizon, safe set, and strictly positive decision
margin.  Its output is not causal evidence or a real-world safety guarantee.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np
from numpy.typing import ArrayLike, NDArray


class ViabilityDecision(str, Enum):
    """Allowed conservative feedback-viability decisions."""

    VIABLE = "VIABLE"
    NONVIABLE = "NONVIABLE"
    UNRESOLVED = "UNRESOLVED"
    EMPTY_POLICY_SET = "EMPTY_POLICY_SET"


@dataclass(frozen=True, slots=True)
class ViabilityResult:
    """Auditable decision from certified bounds, without control optimisation."""

    decision: ViabilityDecision
    certified_lower: float
    certified_upper: float
    effective_lower: float
    effective_upper: float
    frozen_positive_margin: float
    policy_set_nonempty: bool
    solver_status: str
    numerical_gap: float
    certified_interval_width: float | None
    reason: str
    safety_interpretation: str
    causal_claim_supported: bool = False
    real_world_safety_guarantee: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.decision, ViabilityDecision):
            raise TypeError("decision must be a ViabilityDecision")
        if not isinstance(self.policy_set_nonempty, bool):
            raise TypeError("policy_set_nonempty must be bool")
        _positive_finite("frozen_positive_margin", self.frozen_positive_margin)
        _solver_status(self.solver_status)
        _numerical_gap(self.numerical_gap)
        if not self.reason.strip() or not self.safety_interpretation.strip():
            raise ValueError("reason and safety_interpretation must be non-empty")
        if self.causal_claim_supported or self.real_world_safety_guarantee:
            raise ValueError("this bound classifier cannot support causal or real-world guarantees")

        if self.policy_set_nonempty:
            _validate_nonempty_bounds(self.certified_lower, self.certified_upper)
            if self.effective_lower != self.certified_lower:
                raise ValueError("effective_lower must equal the certified lower bound")
            if self.effective_upper != self.certified_upper:
                raise ValueError("effective_upper must equal the certified upper bound")
            expected_width = _interval_width(self.certified_lower, self.certified_upper)
            if self.certified_interval_width != expected_width:
                raise ValueError("certified_interval_width is inconsistent with the bounds")
            expected_decision = _decision_for_nonempty_bounds(
                self.certified_lower,
                self.certified_upper,
                self.frozen_positive_margin,
            )
            if self.decision is not expected_decision:
                raise ValueError("decision is inconsistent with the certified bounds")
        else:
            _validate_empty_bounds(self.certified_lower, self.certified_upper)
            if self.effective_lower != -np.inf or self.effective_upper != -np.inf:
                raise ValueError("an empty policy set has effective viability margin -infinity")
            if self.certified_interval_width is not None:
                raise ValueError("an empty policy set has no finite certified interval width")
            if self.decision is not ViabilityDecision.EMPTY_POLICY_SET:
                raise ValueError("an empty policy set must use EMPTY_POLICY_SET")


def _as_float(name: str, value: float) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be a real number, not bool")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a real number") from exc


def _positive_finite(name: str, value: float) -> float:
    value = _as_float(name, value)
    if not np.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be finite and strictly positive")
    return value


def _lower_bound(value: float) -> float:
    value = _as_float("certified_lower", value)
    if np.isnan(value) or value == np.inf:
        raise ValueError("certified_lower must be finite or -infinity")
    return value


def _upper_bound(value: float, *, allow_empty_minus_infinity: bool = False) -> float:
    value = _as_float("certified_upper", value)
    if np.isnan(value) or (value == -np.inf and not allow_empty_minus_infinity):
        qualifier = "finite or +infinity"
        if allow_empty_minus_infinity:
            qualifier += ", or -infinity for an empty policy set"
        raise ValueError(f"certified_upper must be {qualifier}")
    return value


def _validate_nonempty_bounds(lower: float, upper: float) -> tuple[float, float]:
    lower = _lower_bound(lower)
    upper = _upper_bound(upper)
    if lower > upper:
        raise ValueError("certified_lower must not exceed certified_upper")
    return lower, upper


def _validate_empty_bounds(lower: float, upper: float) -> tuple[float, float]:
    lower = _lower_bound(lower)
    upper = _upper_bound(upper, allow_empty_minus_infinity=True)
    if lower != -np.inf or upper != -np.inf:
        raise ValueError(
            "policy_set_nonempty=False requires both certified bounds to be -infinity"
        )
    return lower, upper


def _solver_status(value: str) -> str:
    if not isinstance(value, str):
        raise TypeError("solver_status must be a string")
    status = value.strip()
    if not status:
        raise ValueError("solver_status must be non-empty")
    return status


def _numerical_gap(value: float) -> float:
    value = _as_float("numerical_gap", value)
    if np.isnan(value) or value < 0.0 or value == -np.inf:
        raise ValueError("numerical_gap must be non-negative and finite or +infinity")
    return value


def _interval_width(lower: float, upper: float) -> float:
    if np.isinf(lower) or np.isinf(upper):
        return np.inf
    return upper - lower


def _decision_for_nonempty_bounds(
    lower: float, upper: float, frozen_positive_margin: float
) -> ViabilityDecision:
    if lower > frozen_positive_margin:
        return ViabilityDecision.VIABLE
    if upper < 0.0:
        return ViabilityDecision.NONVIABLE
    return ViabilityDecision.UNRESOLVED


def assess_feedback_viability(
    certified_lower: float,
    certified_upper: float,
    *,
    frozen_positive_margin: float,
    policy_set_nonempty: bool,
    solver_status: str,
    numerical_gap: float,
) -> ViabilityResult:
    """Classify externally certified feedback-viability bounds conservatively.

    For a non-empty frozen policy set, ``VIABLE`` requires the strict condition
    ``certified_lower > frozen_positive_margin``.  ``NONVIABLE`` requires the
    strict condition ``certified_upper < 0``.  Equality and every interval not
    satisfying either rule remain ``UNRESOLVED``.

    An empty policy set must be encoded by both bounds equal to ``-inf`` and is
    reported separately as ``EMPTY_POLICY_SET``.  This is the convention
    ``sup(empty set) = -inf``; it does not imply that every real intervention
    is ineffective.  ``solver_status`` and`numerical_gap`` are audit fields,
    not substitutes for certified bounds.
    """

    if not isinstance(policy_set_nonempty, bool):
        raise TypeError("policy_set_nonempty must be bool")
    margin = _positive_finite("frozen_positive_margin", frozen_positive_margin)
    status = _solver_status(solver_status)
    gap = _numerical_gap(numerical_gap)

    if not policy_set_nonempty:
        lower, upper = _validate_empty_bounds(certified_lower, certified_upper)
        return ViabilityResult(
            decision=ViabilityDecision.EMPTY_POLICY_SET,
            certified_lower=lower,
            certified_upper=upper,
            effective_lower=-np.inf,
            effective_upper=-np.inf,
            frozen_positive_margin=margin,
            policy_set_nonempty=False,
            solver_status=status,
            numerical_gap=gap,
            certified_interval_width=None,
            reason=(
                "The frozen admissible policy set is empty; by convention its supremum "
                "viability margin is -infinity."
            ),
            safety_interpretation=(
                "No admissible policy exists under the frozen policy definition. This is not "
                "evidence that all real-world measures are ineffective or unsafe."
            ),
        )

    lower, upper = _validate_nonempty_bounds(certified_lower, certified_upper)
    decision = _decision_for_nonempty_bounds(lower, upper, margin)
    if decision is ViabilityDecision.VIABLE:
        reason = (
            f"The certified lower bound {lower:.12g} strictly exceeds the frozen positive "
            f"margin {margin:.12g}."
        )
        interpretation = (
            "Robust viability is certified only for the frozen policy, uncertainty, horizon, "
            "state, and safe-set definitions; this is not a causal or field-safety guarantee."
        )
    elif decision is ViabilityDecision.NONVIABLE:
        reason = f"The certified upper bound {upper:.12g} is strictly below zero."
        interpretation = (
            "Safety cannot be guaranteed by any policy in the frozen set under the frozen "
            "uncertainty set. This does not show that every real-world measure is ineffective."
        )
    else:
        reason = (
            "The certified interval satisfies neither lower > frozen margin nor upper < 0; "
            "boundary equality is intentionally unresolved."
        )
        interpretation = (
            "The available certificate is insufficient for a viable or nonviable label; no "
            "causal or operational-safety conclusion is warranted."
        )
    return ViabilityResult(
        decision=decision,
        certified_lower=lower,
        certified_upper=upper,
        effective_lower=lower,
        effective_upper=upper,
        frozen_positive_margin=margin,
        policy_set_nonempty=True,
        solver_status=status,
        numerical_gap=gap,
        certified_interval_width=_interval_width(lower, upper),
        reason=reason,
        safety_interpretation=interpretation,
    )


def signed_distance_membership(
    values: ArrayLike, tolerance: float = 0.0
) -> str | NDArray[np.str_]:
    """Classify signed distances as ``inside``, ``boundary``, or ``outside``.

    Positive distance is inside and negative distance is outside.  Values in
    the closed band ``[-tolerance, +tolerance]`` are boundary.  A scalar input
    returns one string; an array input returns a same-shaped string array.
    """

    tolerance = _as_float("tolerance", tolerance)
    if not np.isfinite(tolerance) or tolerance < 0.0:
        raise ValueError("tolerance must be finite and non-negative")
    distances = np.asarray(values, dtype=np.float64)
    if distances.size == 0:
        raise ValueError("values must not be empty")
    if not np.all(np.isfinite(distances)):
        raise ValueError("signed-distance values must be finite")
    membership = np.full(distances.shape, "boundary", dtype="<U8")
    membership[distances > tolerance] = "inside"
    membership[distances < -tolerance] = "outside"
    if distances.ndim == 0:
        return str(membership.item())
    return membership
