"""Finite hand distributions only; no observations, traffic or sampled scores."""
from fractions import Fraction as Q
import math
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from cascade_pinn.physics import recovery_marginalization as module


@pytest.mark.parametrize("delta,expected", [
    (0, (Q(1), Q(0), Q(0))),
    (1050, (Q(5, 34), Q(883, 1768), Q(625, 1768))),
    (1250, (Q(0), Q(23, 51), Q(28, 51))),
    (1450, (Q(0), Q(325, 1224), Q(899, 1224))),
    (2100, (Q(0), Q(0), Q(1))),
])
def test_known_restoration_table_exact(delta, expected):
    assert module.restoration_weights(delta) == expected
    assert sum(expected) == 1 and all(value >= 0 for value in expected)


def test_zero_and_initial_loss_atoms_and_left_traces_are_not_smoothed():
    q = Q(3, 4)
    no, intermediate, full = module.restoration_weights(1050)
    assert module.recovery_cdf([q], [1], 1050, 0, left=True) == 0
    assert module.recovery_cdf([q], [1], 1050, 0) == full
    assert module.recovery_cdf([q], [1], 1050, q, left=True) == full + intermediate
    assert module.recovery_cdf([q], [1], 1050, q) == 1
    assert module.recovery_cdf([q], [1], 1050, Q(3, 8)) == full + intermediate / 2
    assert 1 - module.recovery_cdf([q], [1], 1050, q, left=True) == no


def test_zero_loss_collapses_all_components_without_division_by_zero():
    for delta in (0, 1050, 2100):
        assert module.recovery_cdf([0], [1], delta, 0, left=True) == 0
        assert module.recovery_cdf([0], [1], delta, 0) == 1
        assert module.recovery_quantile([0], [1], delta, Q(39, 40)) == 0
        score = module.recovery_score([0], [1], delta, Q(1, 3))
        assert score["crps"] == pytest.approx(1 / 3)
        assert score["central_95_interval"] == [0., 0.]
        assert not score["truth_in_interval"]


def test_point_mass_crps_equals_absolute_error_and_interval_keeps_atom():
    score = module.recovery_score([Q(3, 5)], [1], 0, Q(1, 5))
    assert score["crps"] == .4 and score["predictive_mean"] == .6
    assert score["central_95_interval"] == [.6, .6]
    assert module.recovery_score([Q(3, 5)], [1], 0, Q(3, 5))["truth_in_interval"]


def test_pure_uniform_component_has_exact_cdf_quantile_and_polynomial_score(monkeypatch):
    # An isolated mathematical component fixture, not a physical restoration-time claim.
    monkeypatch.setattr(module, "restoration_weights", lambda _: (Q(0), Q(1), Q(0)))
    assert module.recovery_cdf([1], [1], 0, Q(1, 3)) == Q(1, 3)
    assert module.recovery_quantile([1], [1], 0, Q(1, 40)) == Q(1, 40)
    score = module.recovery_score([1], [1], 0, Q(1, 2))
    assert score["crps"] == pytest.approx(1 / 12)
    assert score["central_95_interval"] == [.025, .975]
    assert score["predictive_mean"] == .5 and score["truth_in_interval"]


def test_repeated_losses_and_quantile_jump_preserve_exact_mass():
    q, weights = [0, Q(1, 4), Q(1, 4), Q(3, 4)], [Q(1, 5), Q(1, 10), Q(1, 5), Q(1, 2)]
    assert module.recovery_cdf(q, weights, 0, Q(1, 4), left=True) == Q(1, 5)
    assert module.recovery_cdf(q, weights, 0, Q(1, 4)) == Q(1, 2)
    assert module.recovery_quantile(q, weights, 0, Q(1, 2)) == Q(1, 4)
    assert module.recovery_quantile(q, weights, 0, Q.from_float(math.nextafter(.5, 1.))) == Q(3, 4)
    assert module.recovery_score(q, weights, 1050, Q(1, 3)) == module.recovery_score(
        [0, Q(1, 4), Q(3, 4)], [Q(1, 5), Q(3, 10), Q(1, 2)], 1050, Q(1, 3))


def test_literal_float_weights_normalized_by_exact_sum_keep_cdf_total_one():
    q, weights = [0., .25, .75], [.1, .2, .7]
    assert sum(map(Q.from_float, weights)) != 1
    assert module.recovery_cdf(q, weights, 0, 1) == 1
    expected = Q.from_float(.1) / sum(map(Q.from_float, weights))
    assert module.recovery_cdf(q, weights, 0, 0) == expected
    assert module.recovery_quantile(q, weights, 0, 1) == Q(3, 4)


def test_finite_discrete_score_matches_hand_pair_crps_without_future_sampling():
    score = module.recovery_score([0, 1], [Q(1, 2)] * 2, 0, Q(1, 2))
    assert score["crps"] == .25
    assert score["predictive_mean"] == .5
    assert score["central_95_interval"] == [0., 1.]


def test_invalid_support_is_reported_not_repaired_with_epsilon():
    with pytest.raises(ValueError, match="zero finite support"):
        module.recovery_cdf([.5], [0], 1050, .5)
    with pytest.raises(ValueError, match="nonnegative"):
        module.recovery_score([.5], [-1], 1050, .5)
    with pytest.raises(ValueError, match="finite"):
        module.recovery_cdf([math.nan], [1], 1050, .5)
