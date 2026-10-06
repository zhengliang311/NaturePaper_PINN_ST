"""Artificial probability arithmetic only; no real records or traffic solver."""
from fractions import Fraction as Q
import math
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from cascade_pinn.physics.supply_probability import (
    draw_supply, sample_count, sample_density, log_observation_likelihood,
    weighted_atom_crps, weighted_cdf_interval, score_predictions,
)


@pytest.mark.parametrize("seed,zero_atom,draw_count", [(3, True, 4), (0, False, 5)])
def test_seeded_numpy_generator_draw_order_exact_fractions_and_physical_order(seed, zero_atom, draw_count):
    rng, expected_rng = np.random.default_rng(seed), np.random.default_rng(seed)
    values = [Q.from_float(float(value)) for value in expected_rng.random(draw_count)]
    result = draw_supply(rng)
    assert result["initial_zero_atom"] is zero_atom
    assert (values[0] < Q(1, 4)) is zero_atom
    a0 = Q(0) if zero_atom else values[1]
    d1, restoration, d2 = values[-3:]
    t1 = Q(1200) + Q(180) + Q(1020) * d1
    assert Q(result["a0"]) == a0
    assert Q(result["a1"]) == a0 + (1 - a0) * restoration
    assert Q(result["t1_s"]) == t1
    assert Q(result["t2_s"]) == t1 + 120 + 780 * d2
    assert 1380 <= t1 < 2400 and 120 <= Q(result["t2_s"]) - t1 < 900
    assert 0 <= a0 <= Q(result["a1"]) < 1
    assert rng.random() == expected_rng.random()
    assert result["sampling_rule"] == "U53_UNIT_UNIFORMS_EXACT_AFFINE_FRACTIONS"


class HandUniforms:
    """Finite stand-in for a Generator's unit draws, not a new sampling API."""
    def __init__(self, values):
        self.values = iter(values)
        self.calls = 0

    def random(self):
        self.calls += 1
        return next(self.values)


def test_uniform_upper_lattice_point_keeps_exact_delays_strictly_below_upper_bound():
    last = math.nextafter(1., 0.)
    rng = HandUniforms([.25, 0., last, last, last])
    result = draw_supply(rng)
    assert not result["initial_zero_atom"] and result["a0"] == "0"
    assert Q(result["t1_s"]) < 2400
    assert Q(result["t2_s"]) - Q(result["t1_s"]) < 900
    assert Q(result["a1"]) == Q.from_float(last) and rng.calls == 5


def test_poisson_zero_mean_support_and_positive_mean_likelihood():
    assert sample_count(np.random.default_rng(1), 0) == 0
    count = lambda y: [{"kind": "COUNT_INCREMENT", "value": y}]
    assert log_observation_likelihood(count(0), [0]) == 0.
    assert log_observation_likelihood(count(1), [0]) == -math.inf
    assert log_observation_likelihood(count(.5), [2]) == -math.inf
    assert log_observation_likelihood(count(3), [2]) == pytest.approx(3 * math.log(2) - 2 - math.log(6))
    assert log_observation_likelihood([], []) == 0.


def test_truncated_density_boundary_normalizer_is_retained():
    left = [{"kind": "SPATIAL_MEAN_DENSITY", "value": 0.}]
    right = [{"kind": "SPATIAL_MEAN_DENSITY", "value": .15}]
    expected = -math.log(.005) - .5 * math.log(2 * math.pi) + math.log(2)
    assert log_observation_likelihood(left, [0.]) == pytest.approx(expected)
    assert log_observation_likelihood(right, [.15]) == pytest.approx(expected)
    assert log_observation_likelihood([{"kind": "SPATIAL_MEAN_DENSITY", "value": -.001}], [0.]) == -math.inf
    assert log_observation_likelihood([{"kind": "SPATIAL_MEAN_DENSITY", "value": .151}], [.15]) == -math.inf


@pytest.mark.parametrize("mu", [0., .075, .15])
def test_density_inverse_tail_is_finite_and_within_support_at_zero_and_top_unit_draw(mu):
    for u in (0., math.nextafter(1., 0.), .5):
        value = sample_density(HandUniforms([u, .5]), mu)
        assert math.isfinite(value) and 0 <= value <= .15
    rng = np.random.default_rng(2)
    assert all(0 <= sample_density(rng, mu) <= .15 for _ in range(8))


def test_density_central_quantile_and_joint_record_log_likelihood():
    assert sample_density(HandUniforms([.5]), .075) == .075
    records = [{"kind": "COUNT_INCREMENT", "value": 0}, {"kind": "SPATIAL_MEAN_DENSITY", "value": 0.}]
    assert log_observation_likelihood(records, [0., 0.]) == log_observation_likelihood(records[1:], [0.])
    with pytest.raises(ValueError, match="one predicted mean"):
        log_observation_likelihood(records, [0.])


def test_existing_finite_score_interfaces_keep_proper_score_and_semantic_components():
    assert weighted_atom_crps([0., 2.], [.5, .5], 1.) == .5
    assert weighted_atom_crps([1.], [1.], 1.) == 0.
    assert weighted_cdf_interval([0., 2.], [.5, .5]) == [0., 2.]
    atoms = [{"state": [0.] * 3, "severity": [0.], "recovery": [0.] * 3},
             {"state": [2.] * 3, "severity": [2.], "recovery": [2.] * 3}]
    truth = {"state": [1.] * 3, "severity": [1.], "recovery": [1.] * 3}
    assert score_predictions(atoms, [.5, .5], truth)["three_component_crps"] == .5
