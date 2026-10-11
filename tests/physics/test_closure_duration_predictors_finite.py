"""Hand-written scalar fixtures only; no real traffic inputs or solver calls."""
from fractions import Fraction as Q
import json
from pathlib import Path

import pytest

from cascade_pinn.physics.closure_duration_predictors import Curve, positive_intervals, reflected_departures


def test_reflection_after_closure_emptying_exactly_inside_interval():
    arrival = Curve([(0, 10, 0, 1)])
    out = reflected_departures(arrival, [(0, 2, 0), (2, 10, 3)])
    assert out.rows == [(Q(0), Q(2), Q(0), Q(0)), (Q(2), Q(3), Q(0), Q(3)), (Q(3), Q(10), Q(3), Q(1))]
    assert out.value(10) == arrival.value(10)


def test_reflection_keeps_backlog_when_service_is_insufficient():
    out = reflected_departures(Curve([(0, 10, 0, 2)]), [(0, 10, 1)])
    assert out.value(10) == 10


def test_reflection_does_not_emit_without_arrivals():
    out = reflected_departures(Curve([(0, 3, 0, 0), (3, 10, 0, 1)]), [(0, 10, 2)])
    assert out.value(2) == 0 and out.value(10) == 7


def test_positive_pressure_exact_root_and_red_exclusion():
    left, right = Curve([(0, 10, 0, 1)]), Curve([(0, 10, 0, 0)])
    intervals = positive_intervals(left, right, lag=0, storage=Q(5, 2), eligibility=left,
                                  offset=0, start=0, end=10, cycle=6, green=4)
    assert intervals == [[Q(5, 2), Q(4)], [Q(6), Q(10)]]


def test_zero_pressure_not_a_positive_length_contact():
    curve = Curve([(0, 10, 0, 1)])
    assert positive_intervals(curve, curve, lag=0, storage=0, eligibility=curve,
                              offset=0, start=0, end=10) == []


def test_no_baseline_sending_is_not_predicted_loss():
    left, empty = Curve([(0, 10, 0, 1)]), Curve([(0, 10, 0, 0)])
    assert positive_intervals(left, empty, lag=0, storage=0, eligibility=empty,
                              offset=0, start=0, end=10) == []


def test_delayed_departure_uses_zero_prehistory_and_delayed_cuts():
    left = Curve([(0, 10, 0, 1)])
    right = Curve([(0, 2, 0, 0), (2, 10, 0, 2)])
    result = positive_intervals(left, right, lag=1, storage=2, eligibility=left,
                                offset=0, start=0, end=10)
    assert result == [[Q(2), Q(4)]]


def test_invalid_service_coverage_rejected():
    with pytest.raises(ValueError, match="horizons"):
        reflected_departures(Curve([(0, 10, 0, 1)]), [(0, 9, 2)])


def test_fixed_scope_not_new_traffic():
    root = Path(__file__).resolve().parents[2]
    design = json.loads((root / "configs/physics/t1_closure_duration_development_design.json").read_text(encoding="utf-8"))
    assert design["closure_durations_s"] == ["60", "180", "300", "420"]
    assert design["execution_status"] == "NOT_RUN"
    assert design["budget"]["new_continuous_solutions"] == design["budget"]["new_ctm_solutions"] == 4
    assert not design["origin"]["resolve_again"]
    assert not design["information"]["new_event_trajectory_is_predictor_input"]
