"""Finite timing for one insertion in the SUMO tutorial's fixed signal program.

This module has no simulator interface. Times are integer ticks, with one tick
equal to ``1 / ticks_per_second`` seconds. A command's duration argument is also
in ticks; a future runtime must convert it to seconds before calling TraCI.
Minimum greens are explicit model inputs, not inferred from nominal durations.
"""

from dataclasses import dataclass
from typing import Literal

STATES = ("GrGr", "yryr", "rGrG", "ryry")
REFERENCE_SECONDS = (31, 6, 31, 6)
DONOR_LINKS = (0, 2)
RECIPIENT_LINKS = (1, 3)


@dataclass(frozen=True)
class SignalSegment:
    start_tick: int
    end_tick: int
    phase_index: int

    @property
    def state(self) -> str:
        return STATES[self.phase_index]


@dataclass(frozen=True)
class BridgeCommand:
    tick: int
    method: Literal["setPhase", "setPhaseDuration"]
    argument: int


@dataclass(frozen=True)
class LocalServiceBridge:
    ticks_per_second: int
    r1_ticks: int
    q_green_ticks: int
    r2_ticks: int
    segments: tuple[SignalSegment, ...]
    commands: tuple[BridgeCommand, ...]

    @property
    def reconnect_tick(self) -> int:
        return 31 * self.ticks_per_second

    @property
    def reduced_permission_interval(self) -> tuple[int, int]:
        """Half-open interval where links 0/2 lose their reference G state.

        It includes both complete yellow transitions, not just recipient green.
        Yellow permits some passage and is not interpreted as zero service.
        """
        return self.r1_ticks, self.segments[4].start_tick

    @property
    def changed_segments(self) -> tuple[SignalSegment, ...]:
        """All three intervals whose permissions differ from reference phase 0."""
        return self.segments[1:4]

    def phase_at(self, tick: int) -> int:
        """Signal phase on the half-open tick intervals, including later cycles."""
        _require_tick("tick", tick, allow_zero=True)
        if tick >= self.reconnect_tick:
            return reference_phase_at(tick, ticks_per_second=self.ticks_per_second)
        for segment in self.segments[:5]:
            if segment.start_tick <= tick < segment.end_tick:
                return segment.phase_index
        raise AssertionError("The declared first phase must have complete coverage")

    def state_at(self, tick: int) -> str:
        return STATES[self.phase_at(tick)]


def _require_tick(name: str, value: int, *, allow_zero: bool = False) -> None:
    if type(value) is not int or value < (0 if allow_zero else 1):
        sign = "nonnegative" if allow_zero else "positive"
        raise ValueError(f"{name} must be an integer {sign} tick count")


def reference_phase_at(tick: int, *, ticks_per_second: int = 1) -> int:
    """The original 31/6/31/6 static program, anchored at phase 0 at tick 0."""
    _require_tick("tick", tick, allow_zero=True)
    _require_tick("ticks_per_second", ticks_per_second)
    within_cycle = tick % (74 * ticks_per_second)
    end_tick = 0
    for phase, seconds in enumerate(REFERENCE_SECONDS):
        end_tick += seconds * ticks_per_second
        if within_cycle < end_tick:
            return phase
    raise AssertionError("Reference cycle durations must cover one cycle")


def build_local_service_bridge(
    *,
    r1_ticks: int,
    q_green_ticks: int,
    min_p_green_ticks: int,
    min_q_green_ticks: int,
    ticks_per_second: int = 1,
) -> LocalServiceBridge:
    """Insert phase 2 once inside the first phase-0 interval and return by 31 s.

    The only modified sequence is 0 -> 1 -> 2 -> 3 -> 0. Both native six-second
    yellow phases are retained. The final phase-0 remainder ends at the original
    phase-1 boundary, so no command is needed at or after that boundary.
    """
    for name, value in (
        ("r1_ticks", r1_ticks),
        ("q_green_ticks", q_green_ticks),
        ("min_p_green_ticks", min_p_green_ticks),
        ("min_q_green_ticks", min_q_green_ticks),
        ("ticks_per_second", ticks_per_second),
    ):
        _require_tick(name, value)

    yellow = 6 * ticks_per_second
    reconnect = 31 * ticks_per_second
    r2_ticks = reconnect - 2 * yellow - r1_ticks - q_green_ticks
    if r1_ticks < min_p_green_ticks or r2_ticks < min_p_green_ticks:
        raise ValueError("Both displayed phase-0 greens must satisfy min_p_green_ticks")
    if q_green_ticks < min_q_green_ticks:
        raise ValueError("The inserted phase-2 green must satisfy min_q_green_ticks")

    q_start = r1_ticks + yellow
    return_yellow = q_start + q_green_ticks
    p_return = return_yellow + yellow
    segments = (
        SignalSegment(0, r1_ticks, 0),
        SignalSegment(r1_ticks, q_start, 1),
        SignalSegment(q_start, return_yellow, 2),
        SignalSegment(return_yellow, p_return, 3),
        SignalSegment(p_return, reconnect, 0),
        SignalSegment(reconnect, 37 * ticks_per_second, 1),
        SignalSegment(37 * ticks_per_second, 68 * ticks_per_second, 2),
        SignalSegment(68 * ticks_per_second, 74 * ticks_per_second, 3),
    )
    commands = (
        BridgeCommand(r1_ticks, "setPhase", 1),
        BridgeCommand(q_start, "setPhaseDuration", q_green_ticks),
        BridgeCommand(p_return, "setPhaseDuration", r2_ticks),
    )
    return LocalServiceBridge(
        ticks_per_second, r1_ticks, q_green_ticks, r2_ticks, segments, commands
    )
