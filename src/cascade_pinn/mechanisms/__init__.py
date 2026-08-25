"""Descriptive mechanism measurements for finite perturbations.

The quantities exposed here are diagnostic summaries.  They do not, by
themselves, identify a causal effect or establish a phase transition.
"""

from .amplification import (
    AmplificationResult,
    DifferentialAmplificationResult,
    FactorLevelSummary,
    SensitivityObservation,
    SensitivitySummary,
    differential_amplification,
    finite_amplitude_amplification,
    summarize_sensitivity,
)
from .viability import (
    ViabilityDecision,
    ViabilityResult,
    assess_feedback_viability,
    signed_distance_membership,
)

__all__ = [
    "AmplificationResult",
    "DifferentialAmplificationResult",
    "FactorLevelSummary",
    "SensitivityObservation",
    "SensitivitySummary",
    "ViabilityDecision",
    "ViabilityResult",
    "differential_amplification",
    "finite_amplitude_amplification",
    "assess_feedback_viability",
    "signed_distance_membership",
    "summarize_sensitivity",
]
