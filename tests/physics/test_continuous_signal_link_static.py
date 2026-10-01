"""Algebra and hand-prescribed single-interval fixtures, not traffic evolution.

No test calls solve_signal_link or generates the registered 5400-second arms.
"""

from __future__ import annotations

import importlib.util
from fractions import Fraction as Q
from pathlib import Path
import sys

import pytest


MODULE_PATH = Path(__file__).parents[2] / "src/cascade_pinn/physics/continuous_signal_link.py"
SPEC = importlib.util.spec_from_file_location("continuous_signal_link_static", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
core = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = core
SPEC.loader.exec_module(core)
P, Segment, Curve = core.Polynomial, core.Segment, core.Curve


def budget():
    return core.EventBudget(100, 10)


def curve(*segments):
    result = Curve()
    for lo, hi, polynomial in segments:
        result.append(Segment(Q(lo), Q(hi), polynomial))
    return result


def link():
    return core.TriangularLink(Q(500), Q(125, 9), Q(25, 6), Q(3, 20))


def test_exact_registered_parameter_identities():
    geometry = link()
    assert geometry.capacity == Q(25, 52)
    assert geometry.free_time == 36
    assert geometry.backward_time == 120
    assert geometry.storage == 75


def test_quadratic_roots_have_certified_isolation_and_exact_zero():
    polynomial = P(Q(-2), Q(0), Q(1))
    roots = polynomial.roots(Q(-2), Q(2))
    assert len(roots) == 2
    assert roots[0] < Q(0) < roots[1]
    for index, root in enumerate(roots):
        assert polynomial.sign_at(root) == 0
        record = core.time_record(root, Q(1, 10 ** 12))
        lo, hi = map(Q, record["isolating_interval"])
        assert hi - lo <= Q(1, 10 ** 12)
        assert lo < root < hi
        assert record["root_index"] == index
        assert record["minimal_polynomial_ascending"] == ["-2", "0", "1"]


def test_affine_algebraic_delay_preserves_exact_relations():
    root = P(Q(-2), Q(0), Q(1)).roots(Q(0), Q(2))[0]
    shifted = core.affine_time(root, offset=Q(36))
    assert P(Q(1294), Q(-72), Q(1)).sign_at(shifted) == 0
    assert core.affine_time(shifted, offset=Q(-36)) == root
    reflected = core.affine_time(root, scale=Q(-2), offset=Q(5))
    assert P(Q(17), Q(-10), Q(1)).sign_at(reflected) == 0


def test_distinct_surd_order_is_not_float_based():
    sqrt_two = core.algebraic(Q(0), Q(2), 1)
    below = core.algebraic(Q(-1, 10 ** 30), Q(2), 1)
    above = core.algebraic(Q(1, 10 ** 30), Q(2), 1)
    assert below < sqrt_two < above


def test_two_quadratic_roots_and_tangent_remain_distinct():
    assert P(Q(2), Q(-3), Q(1)).roots(Q(0), Q(3)) == [Q(1), Q(2)]
    assert P(Q(1), Q(-2), Q(1)).roots(Q(0), Q(3)) == [Q(1)]


def test_full_interval_nonnegativity_detects_a_negative_vertex():
    polynomial = P(Q(3), Q(-4), Q(1))
    assert polynomial.value(Q(0)) > 0 and polynomial.value(Q(4)) > 0
    assert not polynomial.nonnegative(Q(0), Q(4))


def test_running_maximum_keeps_an_irrational_hit_as_a_cut():
    state = core.RunningMaximum(held=Q(2))
    pieces = state.append(Segment(Q(0), Q(2), P(Q(0), Q(0), Q(1))), budget())
    root = pieces[0].end
    assert len(pieces) == 2
    assert pieces[0].polynomial == P(Q(2))
    assert pieces[1].start == root
    assert pieces[1].polynomial == P(Q(0), Q(0), Q(1))
    assert state.tracking
    assert P(Q(-2), Q(0), Q(1)).sign_at(root) == 0


def test_tracking_is_not_frozen_at_an_irrational_input_cut():
    root = core.algebraic(Q(0), Q(2), 1)
    state = core.RunningMaximum(tracking=True, active=P(Q(0), Q(0), Q(1)))
    output = state.append(Segment(root, Q(2), P(Q(0), Q(0), Q(1))), budget())
    assert output == [Segment(root, Q(2), P(Q(0), Q(0), Q(1)))]
    assert state.tracking


def test_rational_stationary_maximum_updates_the_held_value():
    state = core.RunningMaximum()
    output = state.append(Segment(Q(0), Q(4), P(Q(0), Q(4), Q(-1))), budget())
    assert output == [Segment(Q(0), Q(2), P(Q(0), Q(4), Q(-1))),
                      Segment(Q(2), Q(4), P(Q(4)))]
    assert state.held == 4 and not state.tracking


def test_unproved_irrational_extremum_is_not_rounded_into_a_constant():
    root = core.algebraic(Q(0), Q(2), 1)
    state = core.RunningMaximum(tracking=True, active=P(Q(0), Q(1)))
    with pytest.raises(core.UnclosedReference, match="irrational held"):
        state.append(Segment(root, Q(2), P(Q(0), Q(-1))), budget())


def test_cumulative_continuity_is_exact_at_algebraic_cuts():
    root = core.algebraic(Q(0), Q(2), 1)
    result = Curve()
    result.append(Segment(Q(0), root, P(Q(2))))
    result.append(Segment(root, Q(2), P(Q(0), Q(0), Q(1))))
    assert len(result.segments) == 2
    with pytest.raises(core.UnclosedReference, match="continuous"):
        result.append(Segment(Q(2), Q(3), P(Q(3))))


def test_handwritten_red_storage_contact_root_is_1650_seconds():
    # Independent arithmetic fixture from the prescribed plateau: retarded
    # red excess E(u)=(-300+75*(u-1526))/416; actual time is t=u+120.
    retarded_excess = P(Q(-114750, 416), Q(75, 416))
    root = retarded_excess.roots(Q(1526), Q(1560))
    assert root == [Q(1530)]
    assert core.affine_time(root[0], offset=Q(120)) == 1650
    assert retarded_excess.sign_at(Q(1526)) < 0
    assert retarded_excess.sign_at(Q(1531)) > 0


def test_single_prescribed_front_formula_and_causal_early_region():
    geometry = link()
    demand = geometry.capacity * Q(3, 8)
    entering = curve((0, 300, P(Q(0), demand)))
    exiting = curve((0, 300, P()))
    solution = core.BoundarySolution(geometry, demand, exiting, entering, exiting,
                                     "MANUAL_FIXTURE", None, 0, 0, {})
    assert core.read_fronts_at(solution, Q(10), Q(1, 10 ** 9)) == []
    fronts = core.read_fronts_at(solution, Q(200), Q(1, 10 ** 9))
    assert len(fronts) == 1
    expected_x = (geometry.storage - demand * 200) / (
        geometry.jam_density_vehpm - demand / geometry.free_speed_mps)
    assert fronts[0]["position_m"]["isolating_interval"] == [str(expected_x), str(expected_x)]
    assert fronts[0]["kind"] == "free_congested_queue_front"
    assert fronts[0]["free_density_below_critical"]
    assert fronts[0]["congested_density_above_critical"]


def test_static_boundary_record_does_not_call_fronts_or_evolve(monkeypatch):
    geometry = link()
    entering = curve((0, 2, P(Q(0), Q(1, 10))))
    exiting = curve((0, 2, P()))
    solution = core.BoundarySolution(geometry, Q(1, 10), exiting, entering, exiting,
                                     "MANUAL_FIXTURE", None, 0, 0, {})
    monkeypatch.setattr(core, "read_fronts_at", lambda *args: pytest.fail("front reader called"))
    record = core.boundary_record(solution)
    assert record["status"] == "MANUAL_FIXTURE"
    assert record["full_internal_contact_wave_lineage_closed"] is False
    assert record["upstream_running_max_segments"][0]["global_coefficients"] == ["0", "0", "0"]


def test_positive_duration_margin_zero_endpoint_is_not_an_isolated_touch():
    # This is a prescribed local margin relation on [120,130], not an evolved
    # initial-boundary trajectory: room=(t-125)^2/1000 then identically zero.
    geometry = link()
    entering = curve((120, 125, P(Q(75) - Q(125 ** 2, 1000), Q(1, 4), Q(-1, 1000))),
                     (125, 130, P(Q(75))))
    exiting = curve((0, 130, P()))
    solution = core.BoundarySolution(geometry, Q(1, 10), exiting, entering, exiting,
                                     "MANUAL_MARGIN_FIXTURE", None, 0, 0, {})
    record = core.read_receiving_intervals(solution, Q(1, 10 ** 12))
    assert record["isolated_zero_margin_points"] == []
    assert len(record["receiving_restriction_intervals"]) == 1
    assert record["first_entrance_queue_contact"]["isolating_interval"] == ["125", "125"]


def test_one_front_at_a_signal_cut_retains_both_branch_traces():
    # Prescribed single-cut cumulative curves: g falls C -> 0 at 206s.
    # At the public 260s observation the equality is exactly at x=275m.
    geometry = link()
    demand = geometry.capacity * Q(3, 8)
    time, position, cutoff = Q(260), Q(275), Q(206)
    g_at_cut = demand * (time - position / geometry.free_speed_mps) - (
        geometry.jam_density_vehpm * (geometry.length_m - position))
    start = cutoff - g_at_cut / geometry.capacity
    entering = curve((0, 300, P(Q(0), demand)))
    exiting = curve((0, start, P()),
                    (start, cutoff, P(-start * geometry.capacity, geometry.capacity)),
                    (cutoff, 300, P(g_at_cut)))
    solution = core.BoundarySolution(geometry, demand, exiting, entering, exiting,
                                     "MANUAL_TRACE_FIXTURE", None, 0, 0, {})
    fronts = core.read_fronts_at(solution, time, Q(1, 10 ** 9))
    assert len(fronts) == 1
    front = fronts[0]
    assert front["position_m"]["isolating_interval"] == ["275", "275"]
    assert front["kind"] == "free_congested_queue_front"
    assert front["at_retarded_boundary_cut"]
    assert front["rankine_hugoniot_speed_interval_mps"] is None
    assert [trace["side"] for trace in front["branch_traces"]] == [
        "left_spatial_strip", "right_spatial_strip"]
    assert [trace["congested_density_above_critical"] for trace in front["branch_traces"]] == [False, True]


def test_event_budget_refuses_unadmitted_events_without_exceeding_the_cap():
    limit = core.EventBudget(2, 10)
    limit.consume(2)
    with pytest.raises(core.UnclosedReference, match="budget exhausted"):
        limit.consume()
    assert limit.events == 2


def test_unqueued_free_flow_exit_equality_is_only_a_downstream_boundary_contact():
    # Exact hand-prescribed free-flow cumulative pieces, not solver evolution.
    geometry = link()
    demand = geometry.capacity * Q(3, 8)
    entering = curve((0, 120, P(Q(0), demand)))
    exiting = curve((0, 36, P()), (36, 120, P(-36 * demand, demand)))
    solution = core.BoundarySolution(geometry, demand, exiting, entering, exiting,
                                     "MANUAL_FREE_FLOW_FIXTURE", None, 0, 0, {})
    assert entering.at(Q(80)).value(Q(44)) - exiting.at(Q(80)).value(Q(80)) == 0
    contacts = core.read_fronts_at(solution, Q(80), Q(1, 10 ** 9))
    assert len(contacts) == 1
    contact = contacts[0]
    assert contact["position_m"]["isolating_interval"] == ["500", "500"]
    assert contact["location_class"] == "downstream_boundary"
    assert contact["kind"] == "downstream_boundary_contact"
    assert contact["free_density_below_critical"] is True
    assert contact["congested_density_above_critical"] is None
    assert contact["formal_congested_branch_density_above_critical"] is True
    assert contact["rankine_hugoniot_speed_interval_mps"] is None
    assert contact["spatial_trace_flux_jump_ratio_interval_mps"] is None
    assert all(trace["congested_density_above_critical"] is None for trace in contact["branch_traces"])


def test_entrance_equality_is_only_an_upstream_boundary_contact():
    # The prescribed red-storage front reaches x=0 at K/d=416 seconds.
    geometry = link()
    demand = geometry.capacity * Q(3, 8)
    entering = curve((0, 416, P(Q(0), demand)))
    exiting = curve((0, 416, P()))
    solution = core.BoundarySolution(geometry, demand, exiting, entering, exiting,
                                     "MANUAL_ENTRANCE_CONTACT_FIXTURE", None, 0, 0, {})
    contacts = core.read_fronts_at(solution, Q(416), Q(1, 10 ** 9))
    assert len(contacts) == 1
    contact = contacts[0]
    assert contact["position_m"]["isolating_interval"] == ["0", "0"]
    assert contact["location_class"] == "upstream_boundary"
    assert contact["kind"] == "upstream_boundary_contact"
    assert contact["free_density_below_critical"] is None
    assert contact["congested_density_above_critical"] is True
    assert contact["formal_free_branch_density_below_critical"] is True
    assert contact["rankine_hugoniot_speed_interval_mps"] is None
    assert contact["spatial_trace_flux_jump_ratio_interval_mps"] is None
