"""Six artificial mathematical checks; no traffic data or physical evolution."""
import json

import numpy as np
import pytest

from cascade_pinn.observations.direct_marginal_ridge import (
    fit_direct_marginals, fit_ridge, predict_direct_marginals, predict_ridge,
)


def artificial():
    x = np.array([[0., 1.], [.1, .9], [.3, .6], [.4, .5], [.7, .2], [.8, .1]])
    targets = np.tile(np.linspace(.15, .65, 7), (6, 1)) + .1 * x[:, :1]
    return x, targets, ["A", "A", "B", "B", "C", "C"]


def test_dual_ridge_matches_centered_primal_and_json_round_trip():
    rng = np.random.default_rng(4)
    x, y = rng.normal(size=(5, 17)), rng.normal(size=(5, 3))
    model = json.loads(json.dumps(fit_ridge(x, y)))
    xc, yc = x - x.mean(axis=0), y - y.mean(axis=0)
    coef = np.linalg.solve(xc.T @ xc + np.eye(17), xc.T @ yc)
    np.testing.assert_allclose(predict_ridge(model, x), xc @ coef + y.mean(axis=0), atol=1e-14)
    np.testing.assert_allclose(predict_ridge(fit_ridge(x, np.ones((5, 1))), x), 1.)


def test_complete_event_deletion_residuals():
    x, targets, ids = artificial()
    model = fit_direct_marginals(x, targets, ids)
    expected = np.empty_like(targets)
    for event in ("A", "B", "C"):
        held = np.array(ids) == event
        expected[held] = targets[held] - predict_ridge(fit_ridge(x[~held], targets[~held]), x[held])
    np.testing.assert_allclose(model["residuals"], expected)
    assert model["training_event_count"] == 3 and model["panels_per_event"] == 2
    assert model["joint_law_claimed"] is False and model["calibration_claimed"] is False


def test_bounded_atoms_and_uniform_event_balanced_mass():
    x, targets, ids = artificial()
    model = json.loads(json.dumps(fit_direct_marginals(x, targets, ids)))
    output = predict_direct_marginals(model, np.array([[100., -100.], [-100., 100.]]))
    assert output["atoms"].shape == (2, 6, 7)
    assert np.all((output["atoms"] >= 0) & (output["atoms"] <= 1))
    np.testing.assert_allclose(output["weights"], np.full(6, 1 / 6))
    np.testing.assert_allclose(output["atoms"], np.clip(
        output["means"][:, None, :] + np.array(model["residuals"])[None, :, :], 0, 1))


def test_supported_input_contracts():
    x, targets, ids = artificial()
    for invalid in (["A"] * 6, ["A", "A", "A", "B", "C", "C"]):
        with pytest.raises(ValueError):
            fit_direct_marginals(x, targets, invalid)
    with pytest.raises(ValueError):
        fit_direct_marginals(x, targets[:, :6], ids)
    with pytest.raises(ValueError):
        fit_direct_marginals(x, targets + 1, ids)
    with pytest.raises(ValueError):
        fit_ridge(x, targets, ridge=0)
    with pytest.raises(ValueError):
        predict_ridge(fit_ridge(x, targets), x[:, :1])


def test_auxiliary_zero_branch_mask_does_not_change_main_marginals():
    x, targets, ids = artificial()
    auxiliary = np.tile([0., .3, .4, .5, .6], (6, 1))
    auxiliary[:2, 0], auxiliary[:2, 1] = 1, np.nan
    model = fit_direct_marginals(x, targets, ids, auxiliary_targets=auxiliary)
    baseline = predict_direct_marginals(fit_direct_marginals(x, targets, ids), x)
    output = predict_direct_marginals(model, x)
    np.testing.assert_array_equal(output["atoms"], baseline["atoms"])
    assert model["auxiliary_heads"][1]["training_rows"] == 4
    np.testing.assert_allclose(output["auxiliary_means"][1], .3)
    json.dumps(model, allow_nan=False)
    auxiliary[:, 0] = 1
    model = fit_direct_marginals(x, targets, ids, auxiliary_targets=auxiliary)
    assert model["auxiliary_heads"][1]["status"] == "UNOBSERVED"
    assert 1 not in predict_direct_marginals(model, x)["auxiliary_means"]


def test_auxiliary_mask_cannot_fabricate_or_drop_observed_labels():
    x, targets, ids = artificial()
    auxiliary = np.tile([1., 0., .4, .5, .6], (6, 1))
    with pytest.raises(ValueError):
        fit_direct_marginals(x, targets, ids, auxiliary_targets=auxiliary,
                             auxiliary_masks=np.ones((6, 5), dtype=bool))
    masks = np.ones((6, 5), dtype=bool)
    masks[:, 1], masks[0, 2] = False, False
    with pytest.raises(ValueError):
        fit_direct_marginals(x, targets, ids, auxiliary_targets=auxiliary, auxiliary_masks=masks)
    with pytest.raises(ValueError):
        fit_direct_marginals(x, targets, ids, auxiliary_masks=masks)
