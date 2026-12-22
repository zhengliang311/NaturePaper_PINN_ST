"""Artificial timing fixtures only; five-second minima are not scientific inputs."""

import pytest

from cascade_pinn.sumo.local_service_bridge import (
    DONOR_LINKS,
    RECIPIENT_LINKS,
    BridgeCommand,
    build_local_service_bridge,
    reference_phase_at,
)


def artificial_bridge(*, ticks_per_second=1):
    return build_local_service_bridge(
        r1_ticks=5 * ticks_per_second,
        q_green_ticks=5 * ticks_per_second,
        min_p_green_ticks=5 * ticks_per_second,
        min_q_green_ticks=5 * ticks_per_second,
        ticks_per_second=ticks_per_second,
    )


def test_complete_native_transitions_and_three_green_minima():
    bridge = artificial_bridge()
    assert bridge.r2_ticks == 9
    assert [(s.start_tick, s.end_tick, s.phase_index, s.state) for s in bridge.segments] == [
        (0, 5, 0, "GrGr"),
        (5, 11, 1, "yryr"),
        (11, 16, 2, "rGrG"),
        (16, 22, 3, "ryry"),
        (22, 31, 0, "GrGr"),
        (31, 37, 1, "yryr"),
        (37, 68, 2, "rGrG"),
        (68, 74, 3, "ryry"),
    ]
    assert all(left.end_tick == right.start_tick for left, right in zip(
        bridge.segments, bridge.segments[1:]
    ))


def test_three_commands_have_no_reset_at_reconnection():
    bridge = artificial_bridge()
    assert bridge.commands == (
        BridgeCommand(5, "setPhase", 1),
        BridgeCommand(11, "setPhaseDuration", 5),
        BridgeCommand(22, "setPhaseDuration", 9),
    )
    assert all(command.tick < bridge.reconnect_tick for command in bridge.commands)


def test_same_phase_restart_cannot_replace_remaining_duration_or_no_operation():
    bridge = artificial_bridge()
    p_return = bridge.segments[4].start_tick
    assert p_return + bridge.r2_ticks == 31
    # setPhase(0), even when already in phase 0, restarts its native 31 seconds.
    assert p_return + 31 == 53
    assert p_return + 31 != bridge.reconnect_tick
    # At beta the native switch already selects phase 1. A duplicate setPhase(1)
    # later in that phase would also restart it and break the absolute clock.
    assert 32 + 6 != 37
    assert bridge.phase_at(32) == 1
    assert not any(command.tick >= 31 for command in bridge.commands)


def test_all_direct_permission_changes_include_both_yellow_intervals():
    bridge = artificial_bridge()
    assert DONOR_LINKS == (0, 2)
    assert RECIPIENT_LINKS == (1, 3)
    assert bridge.reduced_permission_interval == (5, 22)
    assert [segment.state for segment in bridge.changed_segments] == [
        "yryr", "rGrG", "ryry"
    ]
    for segment in bridge.changed_segments:
        assert all(segment.state[link] != "G" for link in DONOR_LINKS)
    assert all(bridge.changed_segments[0].state[link] == "r" for link in RECIPIENT_LINKS)
    assert all(bridge.changed_segments[1].state[link] == "G" for link in RECIPIENT_LINKS)
    assert all(bridge.changed_segments[2].state[link] == "y" for link in RECIPIENT_LINKS)


@pytest.mark.parametrize("tick, expected", [
    (0, 0), (4, 0), (5, 1), (10, 1), (11, 2), (15, 2), (16, 3),
    (21, 3), (22, 0), (30, 0), (31, 1), (36, 1), (37, 2),
    (67, 2), (68, 3), (73, 3), (74, 0), (104, 0), (105, 1), (148, 0),
])
def test_half_open_boundaries_and_next_cycle(tick, expected):
    assert artificial_bridge().phase_at(tick) == expected


def test_reference_clock_is_restored_for_all_later_ticks():
    bridge = artificial_bridge()
    assert all(bridge.phase_at(tick) == reference_phase_at(tick) for tick in range(31, 223))


def test_explicit_subsecond_tick_units_preserve_the_same_timing():
    bridge = artificial_bridge(ticks_per_second=10)
    assert bridge.reconnect_tick == 310
    assert bridge.r2_ticks == 90
    assert bridge.commands[1] == BridgeCommand(110, "setPhaseDuration", 50)
    assert bridge.state_at(309) == "GrGr"
    assert bridge.state_at(310) == "yryr"
    assert bridge.phase_at(740) == 0


@pytest.mark.parametrize("overrides, message", [
    ({"r1_ticks": 4}, "phase-0"),
    ({"r1_ticks": 10}, "phase-0"),
    ({"q_green_ticks": 4}, "phase-2"),
    ({"min_p_green_ticks": 7}, "phase-0"),
    ({"min_q_green_ticks": 6}, "phase-2"),
    ({"q_green_ticks": 30}, "phase-0"),
    ({"r1_ticks": 0}, "positive"),
    ({"q_green_ticks": 5.5}, "integer"),
    ({"ticks_per_second": 0}, "positive"),
])
def test_insufficient_or_invalid_declared_timing_is_rejected(overrides, message):
    inputs = dict(r1_ticks=5, q_green_ticks=5, min_p_green_ticks=5, min_q_green_ticks=5)
    inputs.update(overrides)
    with pytest.raises(ValueError, match=message):
        build_local_service_bridge(**inputs)


def test_exact_minimum_boundary_is_feasible():
    bridge = build_local_service_bridge(
        r1_ticks=5, q_green_ticks=9, min_p_green_ticks=5, min_q_green_ticks=9
    )
    assert bridge.r2_ticks == 5
    assert bridge.phase_at(30) == 0
    assert bridge.phase_at(31) == 1
