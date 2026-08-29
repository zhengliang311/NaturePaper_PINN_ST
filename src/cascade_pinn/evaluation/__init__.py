"""Evaluation primitives that require a separately frozen statistical protocol."""

from .paired_inference import (
    ClusterMeanSummary,
    EnvironmentReliability,
    EquivalenceSummary,
    InferenceIdentityRecords,
    PairedEffects,
    SuperioritySummary,
    UnitEffects,
    cluster_robust_paired_mean,
    clustered_equivalence_test,
    clustered_superiority_test,
    collapse_algorithmic_repeats,
    direction_normalized_paired_effects,
    holm_adjust,
    paired_environment_interaction,
)
from .proper_scores import ScoreSummary, brier_score, ensemble_crps

__all__ = [
    "ClusterMeanSummary",
    "EnvironmentReliability",
    "EquivalenceSummary",
    "InferenceIdentityRecords",
    "PairedEffects",
    "ScoreSummary",
    "SuperioritySummary",
    "UnitEffects",
    "brier_score",
    "cluster_robust_paired_mean",
    "clustered_equivalence_test",
    "clustered_superiority_test",
    "collapse_algorithmic_repeats",
    "direction_normalized_paired_effects",
    "ensemble_crps",
    "holm_adjust",
    "paired_environment_interaction",
]
