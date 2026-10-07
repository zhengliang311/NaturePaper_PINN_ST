"""Fixed linear marginal development model; no evidence access or traffic solver.

Complete mother-event deletion produces a residual empirical distribution, not
a calibrated prediction interval, additional events, or a multivariate law.
Fixed physically scaled features are provided by the outer server entry point.
Auxiliary supply heads share those inputs but have separate linear coefficients.
"""
from __future__ import annotations

import numpy as np


def _features(x):
    x = np.asarray(x, dtype=float)
    if x.ndim != 2 or not len(x) or not np.isfinite(x).all():
        raise ValueError("features must be a nonempty finite matrix")
    return x


def fit_ridge(x, y, ridge=1.0):
    """Centered, unpenalized intercept and bounded-dimensional dual ridge fit."""
    x, y = _features(x), np.asarray(y, dtype=float)
    if y.ndim == 1:
        y = y[:, None]
    if y.ndim != 2 or len(y) != len(x) or not y.shape[1] or not np.isfinite(y).all():
        raise ValueError("responses must be finite and match the feature rows")
    if not np.isfinite(ridge) or ridge <= 0:
        raise ValueError("ridge must be finite and positive")
    x_mean, y_mean = x.mean(axis=0), y.mean(axis=0)
    centered = x - x_mean
    alpha = np.linalg.solve(centered @ centered.T + ridge * np.eye(len(x)), y - y_mean)
    return {"x_mean": x_mean.tolist(), "y_mean": y_mean.tolist(),
            "coefficients": (centered.T @ alpha).tolist(), "ridge": float(ridge)}


def predict_ridge(model, x):
    """Linear arithmetic only; this is not independent scientific validation."""
    x = _features(x)
    center = np.asarray(model["x_mean"], dtype=float)
    if x.shape[1] != len(center):
        raise ValueError("prediction features differ from the fitted columns")
    coefficients = np.asarray(model["coefficients"], dtype=float)
    if not len(center):
        coefficients = np.empty((0, len(model["y_mean"])))
    return (x - center) @ coefficients + np.asarray(model["y_mean"])


def fit_direct_marginals(x, targets, event_ids, *, ridge=1.0,
                         auxiliary_targets=None, auxiliary_masks=None):
    """Fit seven bounded targets using only the training data supplied by callers.

    Auxiliary order is initial-zero indicator, a0, d1, u, d2. Only a0 for a
    zero-capacity event is unused; it must be masked, never a fabricated label.
    Every event has the same panel count, hence equal residual-pool mass.
    """
    x, targets = _features(x), np.asarray(targets, dtype=float)
    ids = np.asarray(event_ids, dtype=str)
    if targets.shape != (len(x), 7) or not np.isfinite(targets).all():
        raise ValueError("seven finite normalized targets are required per row")
    if np.any((targets < 0) | (targets > 1)) or ids.shape != (len(x),):
        raise ValueError("normalized targets or event identifiers differ")
    events, counts = np.unique(ids, return_counts=True)
    if len(events) < 2 or np.any(counts != counts[0]):
        raise ValueError("at least two mother events with balanced panel counts are required")
    residuals = np.empty_like(targets)
    for event in events:
        held = ids == event
        residuals[held] = targets[held] - predict_ridge(fit_ridge(x[~held], targets[~held], ridge), x[held])
    model = {"mean_model": fit_ridge(x, targets, ridge), "residuals": residuals.tolist(),
             "residual_event_ids": ids.tolist(), "training_event_count": len(events),
             "panels_per_event": int(counts[0]), "joint_law_claimed": False,
             "calibration_claimed": False, "auxiliary_heads": None}
    if auxiliary_targets is None:
        if auxiliary_masks is not None:
            raise ValueError("auxiliary masks require auxiliary targets")
        return model
    auxiliary = np.asarray(auxiliary_targets, dtype=float)
    if auxiliary.shape != (len(x), 5) or not np.isin(auxiliary[:, 0], [0., 1.]).all():
        raise ValueError("five auxiliary targets including a binary zero indicator are required")
    expected_mask = np.ones(auxiliary.shape, dtype=bool)
    expected_mask[:, 1] = auxiliary[:, 0] == 0
    masks = expected_mask if auxiliary_masks is None else np.asarray(auxiliary_masks, dtype=bool)
    if masks.shape != auxiliary.shape or not np.array_equal(masks, expected_mask):
        raise ValueError("only the unused zero-branch a0 label must be masked")
    observed = auxiliary[masks]
    if not np.isfinite(observed).all() or np.any((observed < 0) | (observed > 1)):
        raise ValueError("observed auxiliary targets must be finite and normalized")
    model["auxiliary_heads"] = []
    for column in range(5):
        selected = masks[:, column]
        model["auxiliary_heads"].append({"status": "FITTED" if selected.any() else "UNOBSERVED",
            "fit": fit_ridge(x[selected], auxiliary[selected, column], ridge) if selected.any() else None,
            "training_rows": int(selected.sum())})
    return model


def predict_direct_marginals(model, x):
    """Return seven separate empirical marginals; atom rows are not joint draws."""
    means = predict_ridge(model["mean_model"], x)
    residuals = np.asarray(model["residuals"], dtype=float)
    output = {"atoms": np.clip(means[:, None, :] + residuals[None, :, :], 0., 1.),
              "weights": np.full(len(residuals), 1. / len(residuals)), "means": means}
    if model["auxiliary_heads"] is not None:
        output["auxiliary_means"] = {column: np.clip(predict_ridge(head["fit"], x)[:, 0], 0., 1.)
            for column, head in enumerate(model["auxiliary_heads"]) if head["status"] == "FITTED"}
    return output
