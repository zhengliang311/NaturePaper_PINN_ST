"""Artificial labels and proposal arithmetic, never physical evidence."""
from fractions import Fraction as Q
import math

import numpy as np
import pytest

from cascade_pinn.observations.learned_supply_proposal import (
    draw_supply_proposals, fit_supply_proposal, importance_weights,
    log_prior_mass_density, log_proposal_mass_density, proposal_context,
    proposal_parameters, training_supply_labels,
)


def labels():
    return [{"candidate_id": f"TRAIN_{i:02d}", "role": "train", "status": "SERIAL_BOUNDARIES_CLOSED",
             "parameters": {"onset_s": "1200", "t1_s": "1500", "t2_s": "1800",
                            "a0": "0" if i % 2 else "1/4", "a1": "1/2",
                            "initial_zero_atom": bool(i % 2)}} for i in range(8)]


def model():
    x = np.arange(24).reshape(8, 3) / 24
    atom = np.arange(8) % 2 == 0
    unit = np.tile([.3, .4, .5, .6], (8, 1)); unit[atom, 0] = np.nan
    return fit_supply_proposal(x, atom, unit), x


def test_training_filter_precedes_parameter_access_and_unused_label_absent():
    rows = labels() + [{"role": "tune", "parameters": "FORBIDDEN"}]
    out = training_supply_labels(rows)["labels"]
    assert len(out) == 8 and out[1]["unit_supply"][0] is None
    assert out[0]["unit_supply"][2] == pytest.approx(1/3)


def test_common_proposal_has_continuous_support_and_legal_supply_decode():
    fitted, x = model(); context = proposal_context(fitted, x[0])
    samples = draw_supply_proposals(context, np.random.default_rng(42), 32)
    assert len({tuple(r["unit_supply"]) for r in samples}) == 32
    for row in samples:
        p = proposal_parameters(row)
        assert 0 <= Q(p["a0"]) <= Q(p["a1"]) < 1
        assert Q(p["t2_s"]) > Q(p["t1_s"]) > 1200
        assert row["log_proposal"] == log_proposal_mass_density(context, row["initial_zero_atom"], row["unit_supply"])
        assert row["log_prior"] == math.log(.25 if row["initial_zero_atom"] else .75)


def test_atom_density_does_not_use_nonphysical_a0():
    fitted, x = model(); context = proposal_context(fitted, x[0])
    assert log_proposal_mass_density(context, True, [0., .2, .4, .7]) == log_proposal_mass_density(context, True, [.99, .2, .4, .7])
    assert log_prior_mass_density(True, [0., .2, .4, .7]) == math.log(.25)


def test_importance_corrects_proposal_and_preserves_zero_support():
    proposals = [{"log_prior": math.log(.25), "log_proposal": math.log(.5)},
                 {"log_prior": math.log(.75), "log_proposal": math.log(.5)}]
    out = importance_weights(proposals, [0., 0.])
    assert out["weights"] == pytest.approx([.25, .75])
    assert importance_weights(proposals, [-math.inf] * 2)["status"] == "ZERO_FINITE_SUPPORT"


def test_unused_a0_is_not_a_fitted_target():
    fitted, x = model(); context = proposal_context(fitted, x[0])
    assert np.isfinite(context["logit_mean"]).all()
    with pytest.raises(ValueError, match="nonzero"):
        fit_supply_proposal(x, np.ones(8, bool), np.tile([np.nan, .3, .4, .5], (8, 1)))


def test_mass_density_matches_hand_logit_jacobian_in_both_branches():
    context = {"atom_mass": .3, "logit_mean": np.zeros(4), "sigma": 1.5}
    unit = [.5] * 4
    density = 4 / (1.5 * math.sqrt(2 * math.pi))
    assert math.exp(log_proposal_mass_density(context, True, unit)) == pytest.approx(.9 * .3 * density ** 3 + .1 * .25)
    assert math.exp(log_proposal_mass_density(context, False, unit)) == pytest.approx(.9 * .7 * density ** 4 + .1 * .75)
