"""Evaluation primitives that require a separately frozen statistical protocol."""

from .proper_scores import ScoreSummary, brier_score, ensemble_crps

__all__ = ["ScoreSummary", "brier_score", "ensemble_crps"]
