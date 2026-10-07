"""Artificial cube and likelihood fixtures only: no traffic or real records."""
from fractions import Fraction as Q
import math
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from cascade_pinn.physics import tempered_supply_smc as module


def cube(gates):
    return np.array([[gate, .5, .5, .5, .5] for gate in gates])


def test_mapping_keeps_atom_and_ordered_recovery_parameters():
    parameters = module.supply_from_unit_latents([.125, .75, .5, .5, .25])
    assert parameters["initial_zero_atom"] and Q(parameters["a0"]) == 0
    assert Q(parameters["t1_s"]) == 1890
    assert Q(parameters["t2_s"]) == 2205
    assert Q(parameters["a1"]) == Q(1, 2)
    boundary = module.supply_from_unit_latents([.25, .75, 0, .5, 1])
    assert not boundary["initial_zero_atom"]
    assert Q(boundary["a0"]) == Q(3, 4) and Q(boundary["a1"]) == Q(7, 8)
    assert Q(boundary["t1_s"]) == 1380 and Q(boundary["t2_s"]) == 2280


def test_reflection_handles_actual_joint_proposal_crossings():
    result = module.reflect_unit_cube([-.2, 1.2, 2.3, -2.3, 1.])
    assert result == pytest.approx([.2, .8, .3, .3, 1.])


def test_log_weight_normalization_preserves_zero_support_and_shift():
    assert module.normalized_log_weights([-math.inf, -math.inf]) is None
    assert module.normalized_log_weights([1000., 1000. + math.log(3), -math.inf]) == pytest.approx(
        [.25, .75, 0.])
    with pytest.raises(ValueError, match="negative infinity"):
        module.normalized_log_weights([math.nan, 0])


def test_conditional_ess_is_not_weighted_posterior_ess():
    weights, likelihood = np.array([.9, .1]), np.array([0., math.log(.25)])
    expected = 2 * (.9 + .1 * .25) ** 2 / (.9 + .1 * .25 ** 2)
    assert module.conditional_ess(weights, likelihood, 1) == pytest.approx(expected)
    updated = module.normalized_log_weights(np.log(weights) + likelihood)
    assert module.conditional_ess(weights, likelihood, 1) != pytest.approx(
        module.effective_sample_size(updated))
    assert module.conditional_ess(weights, [-math.inf, 0], 0) == 2


def test_bisection_closes_cess_and_flat_likelihood_reaches_one():
    weights = np.full(4, .25)
    values = np.array([0., -5., -10., -15.])
    beta = module.next_tempering_beta(0., weights, values)
    assert 0 < beta < 1
    assert module.conditional_ess(weights, values, beta) == pytest.approx(3.2, abs=1e-10)
    assert module.next_tempering_beta(.25, weights, [3.] * 4) == 1.


def test_constant_likelihood_keeps_uniform_weights_and_accepts_symmetric_kernel():
    result = module.run_tempered_supply_smc(
        lambda _: 7., n_particles=4, rng=np.random.default_rng(23),
        evaluation_limit=8, initial_latents=cube([.1, .2, .5, .8]),
    )
    assert result["status"] == "COMPLETE" and result["beta"] == 1.
    assert result["weights"] == [.25] * 4
    assert result["evaluation_count"] == 8
    assert result["moves_attempted"] == result["moves_accepted"] == 4
    assert len(result["bridges"]) == 1 and not result["bridges"][0]["resampled"]
    assert np.all((np.array(result["latents"]) >= 0) & (np.array(result["latents"]) <= 1))


class ScriptedRng:
    def __init__(self, proposals=(), uniforms=()):
        self.proposals = iter(proposals)
        self.uniforms = iter(uniforms)

    def random(self, size=None):
        return np.array(next(self.proposals)) if size is not None else next(self.uniforms)

    def normal(self, _mean, _sigma, size):
        return np.zeros(size)


def test_uniform_mixture_crosses_atom_gate_under_flat_likelihood():
    rng = ScriptedRng(proposals=cube([.1, .1]), uniforms=[.05, .5, .05, .5])
    result = module.run_tempered_supply_smc(
        lambda _: 0., n_particles=2, rng=rng, evaluation_limit=4,
        initial_latents=cube([.8, .8]),
    )
    assert result["status"] == "COMPLETE" and result["moves_accepted"] == 2
    assert result["atom_occupancy"] == 2 and result["atom_probability"] == 1.


def test_mixture_mh_uses_likelihood_ratio_for_discrete_artificial_law():
    rng = ScriptedRng(proposals=cube([.8, .1]), uniforms=[.05, .9, .05, .9])
    result = module.run_tempered_supply_smc(
        lambda z: math.log(2) if z[0] < .25 else 0., n_particles=2,
        rng=rng, evaluation_limit=4, initial_latents=cube([.1, .8]),
    )
    assert result["status"] == "COMPLETE"
    assert result["weights"] == pytest.approx([2 / 3, 1 / 3])
    assert result["moves_attempted"] == 2 and result["moves_accepted"] == 1
    assert result["latents"][0][0] == .1 and result["latents"][1][0] == .1


def test_all_zero_likelihood_is_retained_without_extra_callbacks():
    result = module.run_tempered_supply_smc(
        lambda _: -math.inf, n_particles=2, rng=np.random.default_rng(1),
        evaluation_limit=10, initial_latents=cube([.1, .8]),
    )
    assert result["status"] == "NO_SUPPORT" and result["evaluation_count"] == 2
    assert result["beta"] == 0. and result["bridges"] == []
    assert result["zero_likelihood_flags"] == [True, True]


def test_hard_support_update_reports_duplicate_ancestors_despite_resampled_ess():
    rng = ScriptedRng(uniforms=[.5] + [.9, .5] * 4)
    result = module.run_tempered_supply_smc(
        lambda z: 0. if z[0] < .25 else -math.inf, n_particles=4, rng=rng,
        evaluation_limit=8, initial_latents=cube([.1, .5, .6, .7]),
    )
    assert result["status"] == "COMPLETE"
    support = result["support_conditioning"]
    assert support["zero_count"] == 3 and support["resampled"]
    assert support["post_weight_ess"] == 1 and support["post_resample_ess"] == 4
    assert result["ess"] == 4 and result["unique_ancestors"] == result["unique_latents"] == 1


def test_budget_stops_mid_sweep_and_retains_partial_attempt():
    calls = []
    def likelihood(z):
        calls.append(z.copy())
        return 0.
    result = module.run_tempered_supply_smc(
        likelihood, n_particles=2, rng=np.random.default_rng(1),
        evaluation_limit=3, initial_latents=cube([.1, .8]),
    )
    assert result["status"] == "BUDGET_STOPPED"
    assert result["evaluation_count"] == len(calls) == 3
    assert result["moves_attempted"] == result["bridges"][0]["moves_attempted"] == 1


def test_initial_callback_budget_stop_marks_unread_particle():
    result = module.run_tempered_supply_smc(
        lambda _: 0., n_particles=2, rng=np.random.default_rng(1),
        evaluation_limit=1, initial_latents=cube([.1, .8]),
    )
    assert result["status"] == "BUDGET_STOPPED" and result["evaluation_count"] == 1
    assert result["evaluated_flags"] == [True, False] and result["beta"] == 0.


def test_bridge_cap_does_not_turn_incomplete_tempering_into_success():
    rng = ScriptedRng(uniforms=[.9, .5] * 2)
    result = module.run_tempered_supply_smc(
        lambda z: 0. if z[0] < .25 else -20., n_particles=2, rng=rng,
        evaluation_limit=20, initial_latents=cube([.1, .8]), bridge_limit=1,
    )
    assert result["status"] == "UNRESOLVED_BRIDGE_LIMIT" and 0 < result["beta"] < 1
    assert result["evaluation_count"] == 4 and len(result["bridges"]) == 1


def test_invalid_callback_is_not_clipped_or_substituted():
    result = module.run_tempered_supply_smc(
        lambda _: math.nan, n_particles=2, rng=np.random.default_rng(1),
        evaluation_limit=4, initial_latents=cube([.1, .8]),
    )
    assert result["status"] == "UNRESOLVED_LIKELIHOOD" and result["evaluation_count"] == 1
    assert "NaN" in result["error"]
