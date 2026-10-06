"""Artificial affine margins and node states; no corridor traffic evolution."""

from fractions import Fraction as Q
import json
from pathlib import Path
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.serial_signal_reference import (
    CumulativeCurve, RateProfile, RateSegment, SerialBudget, SerialDesign, SerialSolution,
    TriangularLink, UnresolvedSerialReference, constant_profile, link_state,
    make_interval, next_margin_zero, node_flows, open_interval_states, periodic_permission,
    serial_boundary_record,
)


def artificial_link():
    return TriangularLink(Q(2), Q(1), Q(1), Q(1))


def curve(*pieces):
    result = CumulativeCurve()
    count = Q(0)
    for start, end, rate in pieces:
        result.append(Q(start), Q(end), count, Q(rate))
        count += (Q(end) - Q(start)) * Q(rate)
    return result


def test_clearance_and_offset_are_exact_right_traces():
    profile = periodic_permission(Q(120), Q(1, 2), Q(60), Q(26), Q(18))
    assert profile.rate_at(Q(17)) == 0
    assert profile.rate_at(Q(18)) == Q(1, 2)
    assert profile.rate_at(Q(44)) == 0
    assert profile.rate_at(Q(77)) == 0
    assert profile.rate_at(Q(78)) == Q(1, 2)
    assert profile.rate_at(Q(104)) == 0


def test_internal_capacity_loss_is_not_a_signal_shift():
    profile = RateProfile((RateSegment(Q(0), Q(2), Q(1, 2)),
                           RateSegment(Q(2), Q(4), Q(0)),
                           RateSegment(Q(4), Q(5), Q(1, 8)),
                           RateSegment(Q(5), Q(6), Q(1, 2))))
    assert [profile.rate_at(t) for t in map(Q, (0, 2, 4, 5))] == [Q(1, 2), 0, Q(1, 8), Q(1, 2)]


def test_affine_curve_continuity_and_merging_do_not_use_tolerance():
    result = curve((0, 2, Q(1, 4)), (2, 3, Q(1, 4)), (3, 4, 0))
    assert len(result.segments) == 2
    assert result.value(Q(3)) == Q(3, 4)
    assert result.rate_at(Q(3)) == 0
    assert result.value(Q(-1)) == 0
    with pytest.raises(UnresolvedSerialReference, match="discontinuous"):
        result.append(Q(4), Q(5), Q(3, 4) + Q(1, 10**30), Q(0))


def test_empty_initial_link_has_no_instantaneous_sending():
    link = artificial_link()
    empty = CumulativeCurve()
    assert link_state(link, Q(0), empty, empty, Q(0), Q(0)) == (
        0, Q(1, 2), 0, Q(2), 0, 0)


def test_zero_sending_margin_uses_delayed_entry_rate_not_capacity():
    entering = curve((0, 3, Q(1, 4)))
    exiting = curve((0, 2, 0), (2, 3, Q(1, 4)))
    state = link_state(artificial_link(), Q(3), entering, exiting, Q(3, 4), Q(1, 4))
    assert state == (Q(1, 4), Q(1, 2), 0, Q(5, 4), Q(1, 4), 0)


def test_full_receiving_margin_uses_delayed_exit_rate():
    entering, exiting = curve((0, 4, Q(1, 2))), curve((0, 4, 0))
    state = link_state(artificial_link(), Q(4), entering, exiting, Q(2), Q(0))
    assert state == (Q(1, 2), 0, Q(1), 0, Q(1, 2), 0)


def test_negative_exact_margin_is_not_clipped():
    entering, exiting = curve((0, 4, Q(1, 2))), curve((0, 4, 0))
    with pytest.raises(UnresolvedSerialReference, match="negative exact"):
        link_state(artificial_link(), Q(4), entering, exiting, Q(2) + Q(1, 10**30), Q(0))


def test_shared_node_flux_is_the_three_way_minimum():
    assert node_flows((Q(1, 2),) * 3, (Q(1, 2), Q(1, 8), Q(1, 2)),
                      (Q(0), Q(1, 2), Q(1, 4))) == (0, Q(1, 8), Q(1, 4))


def test_margin_root_is_rational_and_positive_duration_only():
    assert next_margin_zero(Q(10), Q(3, 7), Q(-2, 5)) == Q(155, 14)
    assert next_margin_zero(Q(10), Q(0), Q(-2, 5)) is None
    assert next_margin_zero(Q(10), Q(3, 7), Q(2, 5)) is None


def test_zero_queue_at_red_onset_uses_capacity_on_the_open_interval():
    link = artificial_link()
    caps = (Q(1, 4), Q(0))
    design = SerialDesign((link,), tuple(constant_profile(Q(10), c) for c in caps), Q(10), ())
    initial = [(Q(1, 4), Q(1, 2), Q(0), Q(1), Q(1, 4), Q(0))]
    interior = open_interval_states(design, initial, caps)
    assert interior[0][0] == Q(1, 2)
    assert node_flows((caps[0], interior[0][0]), (interior[0][1], caps[1]), caps) == (Q(1, 4), 0)


def test_zero_storage_at_recovery_uses_capacity_if_room_starts_increasing():
    link = artificial_link()
    caps = (Q(1, 8), Q(1, 2))
    design = SerialDesign((link,), tuple(constant_profile(Q(10), c) for c in caps), Q(10), ())
    initial = [(Q(1, 2), Q(1, 4), Q(1), Q(0), Q(0), Q(1, 4))]
    assert open_interval_states(design, initial, caps)[0][1] == Q(1, 2)


def test_red_and_green_receiving_limit_are_separate_node_states():
    links = (artificial_link(),) * 4
    caps = (Q(1, 4), Q(0), Q(1, 2), Q(0), Q(1, 2))
    design = SerialDesign(links, tuple(constant_profile(Q(10), c) for c in caps), Q(10))
    # Hand-prescribed one-fractional-second local margins, not an evolved arm.
    states = [(Q(1, 2), Q(1, 2), Q(1), Q(1), Q(1, 4), Q(0)),
              (Q(1, 2), Q(1, 2), Q(1), Q(1), Q(0), Q(0)),
              (Q(1, 2), Q(0), Q(1), Q(0), Q(0), Q(0)),
              (Q(0), Q(1, 2), Q(0), Q(2), Q(0), Q(0))]
    interval = make_interval(design, Q(5), Q(21, 4),
                             (Q(3), Q(2), Q(1), Q(0), Q(0)), states, caps)
    assert interval.actual_flow == (Q(1, 4), 0, 0, 0, 0)
    assert interval.nominal_permitted_sending[1] == 0
    assert interval.nominal_permitted_sending[2] == Q(1, 2)
    assert interval.green_receiving_limited == (False, False, True, False, False)


def test_unscheduled_margin_crossing_stops_instead_of_clipping():
    link = artificial_link()
    design = SerialDesign((link,), (constant_profile(Q(10), Q(1, 2)),
                                    constant_profile(Q(10), Q(0))), Q(10), ())
    state = [(Q(1, 2), Q(1, 2), Q(1), Q(1, 10), Q(0), Q(0))]
    with pytest.raises(UnresolvedSerialReference, match="unscheduled"):
        make_interval(design, Q(5), Q(6), (Q(1), Q(0)), state, (Q(1, 2), Q(0)))


def test_event_budget_preserves_count_on_rejection():
    budget = SerialBudget(2, 10, 512, lambda: 1.0)
    budget.consume(2)
    with pytest.raises(UnresolvedSerialReference, match="event budget"):
        budget.consume(1)
    assert budget.events == 2


def test_wall_and_memory_limits_are_actual_limits():
    memory = SerialBudget(100, 10, 1, lambda: 1025)
    with pytest.raises(UnresolvedSerialReference, match="peak-RSS"):
        memory.consume()
    wall = SerialBudget(100, 1, 512, lambda: 1)
    wall.started = time.monotonic() - 2
    with pytest.raises(UnresolvedSerialReference, match="wall-clock"):
        wall.consume()


def test_rate_profile_requires_contiguous_horizon():
    with pytest.raises(ValueError, match="contiguous"):
        RateProfile((RateSegment(Q(0), Q(2), Q(1)), RateSegment(Q(3), Q(4), Q(1))))


def test_exact_partial_coefficients_are_json_serializable_without_rounding():
    link = artificial_link()
    design = SerialDesign((link,), (constant_profile(Q(2), Q(1, 4)),
                                    constant_profile(Q(2), Q(0))), Q(2), ())
    result = SerialSolution(design, (curve((0, 1, Q(1, 4))), curve((0, 1, 0))), [],
                            status="UNRESOLVED", error="fixture", completed_until=Q(1))
    record = json.loads(json.dumps(serial_boundary_record(result)))
    assert record["completed_until_s"] == "1"
    assert record["boundaries"][0][0]["rate_veh_per_s"] == "1/4"
    assert record["status"] == "UNRESOLVED"
