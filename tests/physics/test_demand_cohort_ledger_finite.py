"""Exact hand-written cumulative curves; no traffic evolution or real data."""
from fractions import Fraction as Q

import pytest

from cascade_pinn.physics.closure_duration_predictors import Curve
from cascade_pinn.physics.demand_cohort_ledger import cohort_ledger


def delayed_unit_flow(delay, horizon=10):
    if delay == 0:
        return Curve([(0, horizon, 0, 1)])
    return Curve([(0, delay, 0, 0), (delay, horizon, 0, 1)])


def test_free_flow_unfinished_recent_arrivals_have_no_excess_yet():
    a = delayed_unit_flow(0)
    result = cohort_ledger(a, a, delayed_unit_flow(2), 2)
    assert result["unfinished_vehicles"] == 2
    assert result["total_cohort_vehicle_time_veh_s"] == 18
    assert result["finite_horizon_delay_lower_bound_veh_s"] == 0


def test_external_wait_is_not_erased_and_fixed_attempt_denominator():
    result = cohort_ledger(delayed_unit_flow(0), delayed_unit_flow(2), delayed_unit_flow(4), 2)
    # Independent trip-index integral: six completed travellers each lose 2 s;
    # attempts in (6,8) contribute integral(8-a) da = 2, later attempts zero.
    assert result["finite_horizon_delay_lower_bound_veh_s"] == 6 * 2 + 2
    assert result["unentered_cohort_exposure_veh_s"] == 18
    assert result["in_network_vehicle_time_veh_s"] == 14
    assert result["delay_lower_bound_s_per_attempt"] == Q(7, 5)
    assert result["attempted_vehicles"] == 10
    assert result["completed_vehicles"] == 6
    assert result["not_entered_vehicles"] == 2


def test_same_exits_same_total_delay_even_when_wait_moves_outside():
    a, e = delayed_unit_flow(0), delayed_unit_flow(4)
    inside = cohort_ledger(a, a, e, 2)
    outside = cohort_ledger(a, delayed_unit_flow(2), e, 2)
    assert outside["in_network_vehicle_time_veh_s"] < inside["in_network_vehicle_time_veh_s"]
    assert outside["finite_horizon_delay_lower_bound_veh_s"] == inside["finite_horizon_delay_lower_bound_veh_s"]


def test_no_completions_are_censored_not_given_zero_delay():
    a, zero = delayed_unit_flow(0), Curve([(0, 10, 0, 0)])
    result = cohort_ledger(a, zero, zero, 2)
    assert result["unfinished_vehicles"] == result["not_entered_vehicles"] == 10
    assert result["finite_horizon_delay_lower_bound_veh_s"] == 32


def test_shifted_demand_breakpoints_and_zero_prehistory():
    a = Curve([(0, 1, 0, 2), (1, 4, 2, 0)])
    zero = Curve([(0, 4, 0, 0)])
    result = cohort_ledger(a, zero, zero, Q(3, 2))
    # Independent cohort integral 2 * integral_0^1(4-a-1.5) da = 4.
    assert result["finite_horizon_delay_lower_bound_veh_s"] == 4
    assert result["delay_lower_bound_s_per_attempt"] == 2


@pytest.mark.parametrize("which", ["early_exit", "entry_before_attempt", "exit_before_entry"])
def test_invalid_cohort_order_or_free_flow_is_not_scored(which):
    a = delayed_unit_flow(0)
    f, e = a, delayed_unit_flow(2)
    if which == "early_exit":
        e = delayed_unit_flow(1)
    elif which == "entry_before_attempt":
        f = Curve([(0, 10, 0, 2)])
    else:
        f = delayed_unit_flow(4)
    with pytest.raises(ValueError):
        cohort_ledger(a, f, e, 2)


def test_zero_demand_and_mismatched_horizon_are_not_normalized():
    zero = Curve([(0, 10, 0, 0)])
    with pytest.raises(ValueError, match="positive attempted"):
        cohort_ledger(zero, zero, zero, 2)
    with pytest.raises(ValueError, match="common horizon"):
        cohort_ledger(delayed_unit_flow(0), delayed_unit_flow(0, 9), zero, 2)
