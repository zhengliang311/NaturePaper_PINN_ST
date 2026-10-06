"""Artificial finite curves and four-step ledgers only; no recorded traffic I/O."""
from fractions import Fraction as Q
import importlib.util
from pathlib import Path
import sys

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("event_bridge", SCRIPTS / "analyze_t1_signalized_link_event_bridge.py")
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


def segment(start, coefficients):
    return {"start_s": {"minimal_polynomial_ascending": [str(-Q(start)), "1"], "root_index": 0},
            "global_coefficients": list(map(str, coefficients))}


def test_separate_finite_polynomial_evaluation_uses_right_segment_at_contact():
    curve = reader.FiniteSegmentCurve([segment(0, (0, 1, 0)), segment(2, (-2, 1, 1))])
    assert curve.value(Q(1)) == 1
    assert curve.value(Q(2)) == 4
    assert curve.value(Q(3)) == 10


def test_two_cell_formula_preserves_initial_and_entrance_causal_domains():
    f = reader.FiniteSegmentCurve([segment(0, (0, 1, 0))])
    g = reader.FiniteSegmentCurve([segment(0, (0, 0, 0))])
    assert reader.independent_cell_means(Q(1), Q(5), 2, f, g, Q(10), Q(5), Q(1), Q(3)).tolist() == [pytest.approx(.2), 0.]


def test_projected_cell_formula_includes_downstream_storage_candidate():
    f = reader.FiniteSegmentCurve([segment(0, (0, 1, 0))])
    g = reader.FiniteSegmentCurve([segment(0, (0, 0, 0))])
    means = reader.independent_cell_means(Q(30), Q(5), 2, f, g, Q(10), Q(5), Q(1), Q(3))
    assert means.tolist() == [3., 3.]


def test_rate_and_two_ledger_window_integrals_are_independent_arrays():
    time = np.array([0., .5, 1., 1.5, 2.])
    rates = np.array([2., 1., 2., 0.])
    entered = np.array([0., 1., 1.5, 2.5, 2.5])
    unadmitted = 2 * time - entered
    row = reader.window_readout(time, rates, entered, unadmitted, 2., 2., 1., 1e-10)
    assert row["rate_deficit_veh"] == row["entered_ledger_deficit_veh"] == row["unadmitted_ledger_deficit_veh"] == 1.
    assert row["receiving_limited_duration_s"] == row["ledger_receiving_limited_duration_s"] == .5
    assert row["duration_classification_agrees"] is True
    assert row["maximum_step_deficit_ledger_difference_veh"] == 0.


def test_inconsistent_ledger_is_reported_without_threshold_adjustment():
    row = reader.window_readout(np.array([0., 1., 2.]), np.array([1., 1.]),
                                np.array([0., 1., 2.]), np.array([0., 0., .1]), 1., 2., 1., 1e-10)
    assert row["duration_classification_agrees"] is False
    assert row["integral_ledger_difference_veh"] == pytest.approx(.1)


def test_window_uses_no_future_steps_and_requires_exact_stored_time():
    with pytest.raises(ValueError, match="window is absent"):
        reader.window_readout(np.array([0., 1., 2.]), np.array([0., 0.]),
                              np.zeros(3), np.array([0., 1., 2.]), 1., 1.5, 1., 1e-10)


@pytest.mark.parametrize("time,permitted,factor", [(1190, False, 1), (1200, True, .25),
    (1210, True, .25), (1650, False, .25), (2100, True, .25), (2110, True, .2625), (2700, True, 1)])
def test_instantaneous_permission_and_factor_do_not_replace_window_mean(time, permitted, factor):
    result = reader.permission_and_factor("EVENT_RECOVERY", Q(time))
    assert result[0] is permitted
    assert result[1] == pytest.approx(factor)
