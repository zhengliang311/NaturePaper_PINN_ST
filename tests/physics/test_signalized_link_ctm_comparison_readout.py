"""Artificial finite profiles only, with no real traffic run or evidence I/O."""
from fractions import Fraction as Q
import importlib.util
from pathlib import Path
import sys

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("ctm_comparison_readout", SCRIPTS / "analyze_t1_signalized_link_ctm_comparison.py")
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


def test_non_grid_aligned_jump_midpoint_has_prescribed_unique_crossing():
    kf, kj = float(Q(27, 2080)), float(Q(3, 20))
    gap, level = kj - kf, float(Q(339, 4160))
    centres = np.array([5., 15., 25.])
    density = np.array([kf, kf + gap / 4, kj])
    assert reader.midpoint_front(centres, density, level) == pytest.approx(55 / 3)
    shifted = reader.midpoint_front(centres + 4., density, level)
    assert shifted - reader.midpoint_front(centres, density, level) == pytest.approx(4)


def test_absent_multiple_or_positive_length_midpoint_do_not_get_a_front():
    centres = np.array([0., 1., 2., 3.])
    assert reader.midpoint_front(centres, np.zeros(4), .5) is None
    assert reader.midpoint_front(centres, np.array([0., 1., 0., 1.]), .5) is None
    assert reader.midpoint_front(centres, np.array([0., .5, .5, 1.]), .5) is None


def test_cell_mean_agreement_does_not_hide_full_profile_shock_error():
    assert reader.first_red_profile_l1(np.array([.5]), 10., 5., 0., 1.) == 5.
    assert abs(.5 - (0. * 5 + 1. * 5) / 10) == 0


def test_prescribed_early_shock_and_critical_contact_are_distinct():
    v, w, kj, c, d = Q(125, 9), Q(25, 6), Q(3, 20), Q(25, 52), Q(75, 416)
    assert -d / (kj - d / v) == -Q(25, 19)
    assert (c - d) / (c / v - d / v) == v
    assert v != -w
    assert [Q(500) - Q(25, 19) * (t - 36) for t in (50, 54, 58)] == [Q(9150, 19), Q(9050, 19), Q(8950, 19)]


def test_nonmonotone_or_missing_grid_error_is_retained():
    assert reader.decreasing_errors([4., 2., 1.])["observed_orders"] == [1., 1.]
    assert reader.decreasing_errors([4., 5., 1.])["strictly_decreasing"] is False
    assert reader.decreasing_errors([4., None, 1.])["strictly_decreasing"] is False


def test_initial_empty_and_single_entrance_causal_domains():
    class Curve:
        def value(self, t):
            return 2 * t
    assert reader.reference_count(Q(10), Q(1), Curve(), Curve(), Q(100), Q(5), Q(1), Q(3)) == 0
    assert reader.reference_count(Q(10), Q(3), Curve(), Curve(), Q(100), Q(5), Q(1), Q(3)) == 2
