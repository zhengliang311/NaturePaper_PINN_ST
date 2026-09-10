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
from .m_core_finite_amplitude_v01 import (
    MCoreConfigurationError,
    MCoreReportError,
    MCoreV01Configuration,
    classify_topology_signed_boundary_pattern,
    load_m_core_v01_configuration,
    run_m_core_finite_amplitude_development_v01,
    validate_m_core_finite_amplitude_v01_report,
)
from .m_core_phase1_roster_v02 import (
    MCorePhase1RosterConfiguration,
    MCorePhase1RosterConfigurationError,
    MCorePhase1RosterValidationError,
    MCorePhase1RosterWriteError,
    build_m_core_phase1_roster_bundle_v02,
    construct_m_core_phase1_roster_v02,
    load_m_core_phase1_roster_v02_configuration,
    validate_m_core_phase1_roster_bundle_v02,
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
    "MCoreConfigurationError",
    "MCoreReportError",
    "MCoreV01Configuration",
    "MCorePhase1RosterConfiguration",
    "MCorePhase1RosterConfigurationError",
    "MCorePhase1RosterValidationError",
    "MCorePhase1RosterWriteError",
    "ViabilityDecision",
    "ViabilityResult",
    "differential_amplification",
    "classify_topology_signed_boundary_pattern",
    "build_m_core_phase1_roster_bundle_v02",
    "construct_m_core_phase1_roster_v02",
    "finite_amplitude_amplification",
    "load_m_core_v01_configuration",
    "load_m_core_phase1_roster_v02_configuration",
    "run_m_core_finite_amplitude_development_v01",
    "assess_feedback_viability",
    "signed_distance_membership",
    "summarize_sensitivity",
    "validate_m_core_finite_amplitude_v01_report",
    "validate_m_core_phase1_roster_bundle_v02",
]
