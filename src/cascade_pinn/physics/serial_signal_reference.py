"""Event-exact LTM boundaries for an initially empty serial signal corridor.

The prescribed input rates are piecewise constant. Shared node cumulative
curves are piecewise affine with rational cuts. Event times are phase/capacity
cuts, delayed historical cuts, and exact zeroes of positive affine margins.
No integration timestep, CTM, density clipping, or numerical root is used.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from fractions import Fraction as Q
from heapq import heapify, heappop, heappush
from time import monotonic
from typing import Callable

from .continuous_signal_link import TriangularLink


class UnresolvedSerialReference(RuntimeError):
    pass


@dataclass(frozen=True)
class RateSegment:
    start: Q
    end: Q
    rate: Q


@dataclass(frozen=True)
class RateProfile:
    segments: tuple[RateSegment, ...]

    def __post_init__(self) -> None:
        previous = Q(0)
        for segment in self.segments:
            if segment.start != previous or segment.end <= segment.start or segment.rate < 0:
                raise ValueError("rates must cover a contiguous positive-duration horizon")
            previous = segment.end
        if not self.segments:
            raise ValueError("a prescribed rate profile cannot be empty")

    @property
    def end(self) -> Q:
        return self.segments[-1].end

    def rate_at(self, time: Q) -> Q:
        starts = [segment.start for segment in self.segments]
        index = bisect_right(starts, time) - 1
        if index < 0 or time >= self.end:
            raise ValueError("prescribed rate queried outside its right-open horizon")
        return self.segments[index].rate


def constant_profile(horizon: Q, rate: Q) -> RateProfile:
    return RateProfile((RateSegment(Q(0), horizon, rate),))


def periodic_permission(horizon: Q, capacity: Q, cycle: Q, green: Q,
                        offset: Q = Q(0)) -> RateProfile:
    """Permit only the prescribed movement's green interval; clearance is zero."""
    if not Q(0) < green < cycle:
        raise ValueError("green must have positive duration shorter than the cycle")
    cuts = {Q(0), horizon}
    clock = offset % cycle - cycle
    while clock < horizon:
        cuts.update(t for t in (clock, clock + green) if 0 < t < horizon)
        clock += cycle
    ordered = sorted(cuts)
    return RateProfile(tuple(RateSegment(a, b, capacity if (a - offset) % cycle < green else Q(0))
                             for a, b in zip(ordered, ordered[1:])))


@dataclass(frozen=True)
class AffineSegment:
    start: Q
    end: Q
    initial_count: Q
    rate: Q

    def value(self, time: Q) -> Q:
        return self.initial_count + (time - self.start) * self.rate


@dataclass
class CumulativeCurve:
    segments: list[AffineSegment] = field(default_factory=list)
    starts: list[Q] = field(default_factory=list)

    @property
    def end(self) -> Q:
        return self.segments[-1].end if self.segments else Q(0)

    def segment_at(self, time: Q) -> AffineSegment:
        index = bisect_right(self.starts, time) - 1
        if index < 0 or time > self.end:
            raise UnresolvedSerialReference("delayed boundary queried outside causal history")
        return self.segments[index]

    def value(self, time: Q) -> Q:
        return Q(0) if time < 0 else self.segment_at(time).value(time)

    def rate_at(self, time: Q) -> Q:
        return Q(0) if time < 0 else self.segment_at(time).rate

    def append(self, start: Q, end: Q, count: Q, rate: Q) -> bool:
        """Append an exact continuous segment; return whether its rate is new."""
        if end <= start or rate < 0:
            raise UnresolvedSerialReference("nonpositive interval or negative node flow")
        if self.segments:
            previous = self.segments[-1]
            if previous.end != start or previous.value(start) != count:
                raise UnresolvedSerialReference("shared cumulative boundary is discontinuous")
            if previous.rate == rate:
                self.segments[-1] = AffineSegment(previous.start, end,
                                                 previous.initial_count, rate)
                return False
        elif start != 0 or count != 0:
            raise UnresolvedSerialReference("initially empty boundary must start at zero")
        self.starts.append(start)
        self.segments.append(AffineSegment(start, end, count, rate))
        return True


@dataclass(frozen=True)
class SerialDesign:
    links: tuple[TriangularLink, ...]
    node_caps: tuple[RateProfile, ...]
    horizon: Q
    signal_nodes: tuple[int, ...] = (1, 2)

    def __post_init__(self) -> None:
        if len(self.node_caps) != len(self.links) + 1 or not self.links:
            raise ValueError("one shared boundary profile is required per serial node")
        if any(link.length_m <= 0 or link.free_speed_mps <= 0
               or link.backward_speed_mps <= 0 or link.jam_density_vehpm <= 0
               for link in self.links):
            raise ValueError("finite links require positive geometry and triangular parameters")
        if any(profile.end != self.horizon for profile in self.node_caps):
            raise ValueError("all prescribed boundary profiles must share the horizon")
        if any(not 0 < node < len(self.links) for node in self.signal_nodes):
            raise ValueError("signal identities must be internal serial boundaries")


@dataclass
class SerialBudget:
    maximum_events: int
    maximum_wall_seconds: float
    maximum_peak_rss_mib: float
    peak_rss_kib: Callable[[], float]
    events: int = 0
    started: float = field(default_factory=monotonic)

    def consume(self, count: int = 0) -> None:
        if self.events + count > self.maximum_events:
            raise UnresolvedSerialReference("analytic segment/root-event budget exhausted")
        if monotonic() - self.started > self.maximum_wall_seconds:
            raise UnresolvedSerialReference("serial reference wall-clock budget exhausted")
        if self.peak_rss_kib() > 1024 * self.maximum_peak_rss_mib:
            raise UnresolvedSerialReference("serial reference peak-RSS budget exhausted")
        self.events += count


@dataclass(frozen=True)
class NodeInterval:
    start: Q
    end: Q
    node_capacity: tuple[Q, ...]
    sending: tuple[Q, ...]
    receiving: tuple[Q, ...]
    nominal_permitted_sending: tuple[Q, ...]
    actual_flow: tuple[Q, ...]
    queue_gap: tuple[Q, ...]
    storage_margin: tuple[Q, ...]
    queue_gap_derivative: tuple[Q, ...]
    storage_margin_derivative: tuple[Q, ...]
    green_receiving_limited: tuple[bool, ...]


@dataclass
class SerialSolution:
    design: SerialDesign
    boundaries: tuple[CumulativeCurve, ...]
    intervals: list[NodeInterval]
    status: str = "RUNNING"
    error: str | None = None
    completed_until: Q = Q(0)
    event_count: int = 0
    elapsed_seconds: float = 0.0


def link_state(link: TriangularLink, time: Q, entering: CumulativeCurve,
               exiting: CumulativeCurve, current_entered: Q,
               current_exited: Q) -> tuple[Q, Q, Q, Q, Q, Q]:
    """Return S, R, queue gap, storage margin, delayed entry/exit rates."""
    delayed_entry = entering.value(time - link.free_time) if time >= link.free_time else Q(0)
    entry_rate = entering.rate_at(time - link.free_time) if time >= link.free_time else Q(0)
    delayed_exit = exiting.value(time - link.backward_time) if time >= link.backward_time else Q(0)
    exit_rate = exiting.rate_at(time - link.backward_time) if time >= link.backward_time else Q(0)
    queue = delayed_entry - current_exited
    room = delayed_exit + link.storage - current_entered
    if queue < 0 or room < 0:
        raise UnresolvedSerialReference("negative exact delayed sending/receiving margin")
    sending = link.capacity if queue > 0 else min(link.capacity, entry_rate)
    receiving = link.capacity if time < link.backward_time or room > 0 else min(link.capacity, exit_rate)
    return sending, receiving, queue, room, entry_rate, exit_rate


def node_flows(sending: tuple[Q, ...], receiving: tuple[Q, ...],
               caps: tuple[Q, ...]) -> tuple[Q, ...]:
    return tuple(min(s, r, cap) for s, r, cap in zip(sending, receiving, caps))


def next_margin_zero(time: Q, margin: Q, derivative: Q) -> Q | None:
    """Only a positive margin with negative slope creates a future root event."""
    return time - margin / derivative if margin > 0 and derivative < 0 else None


def open_interval_states(design: SerialDesign,
                         states: list[tuple[Q, Q, Q, Q, Q, Q]],
                         caps: tuple[Q, ...]) -> list[tuple[Q, Q, Q, Q, Q, Q]]:
    """Select positive-duration branches after a zero margin with positive slope.

    Increasing a nonbinding boundary offer does not change the shared node
    flow, but its open-interval offer must not be recorded as its point trace.
    """
    sending = (caps[0],) + tuple(state[0] for state in states)
    receiving = tuple(state[1] for state in states) + (caps[-1],)
    flows = node_flows(sending, receiving, caps)
    result = []
    for i, (s, r, queue, room, entry_rate, exit_rate) in enumerate(states):
        if queue == 0 and entry_rate > flows[i + 1]:
            s = design.links[i].capacity
        if room == 0 and exit_rate > flows[i]:
            r = design.links[i].capacity
        result.append((s, r, queue, room, entry_rate, exit_rate))
    new_sending = (caps[0],) + tuple(state[0] for state in result)
    new_receiving = tuple(state[1] for state in result) + (caps[-1],)
    if node_flows(new_sending, new_receiving, caps) != flows:
        raise UnresolvedSerialReference("open-interval offer changed its binding shared flow")
    return result


def make_interval(design: SerialDesign, time: Q, end: Q,
                  counts: tuple[Q, ...], states: list[tuple[Q, Q, Q, Q, Q, Q]],
                  caps: tuple[Q, ...]) -> NodeInterval:
    states = open_interval_states(design, states, caps)
    sending = (caps[0],) + tuple(state[0] for state in states)
    receiving = tuple(state[1] for state in states) + (caps[-1],)
    flows = node_flows(sending, receiving, caps)
    queue = tuple(state[2] for state in states)
    room = tuple(state[3] for state in states)
    dq = tuple(state[4] - flows[i + 1] for i, state in enumerate(states))
    dr = tuple(state[5] - flows[i] for i, state in enumerate(states))
    width = end - time
    for i, link in enumerate(design.links):
        inventory = counts[i] - counts[i + 1]
        final_inventory = inventory + width * (flows[i] - flows[i + 1])
        if not (0 <= inventory <= link.storage and 0 <= final_inventory <= link.storage):
            raise UnresolvedSerialReference("serial inventory exceeds finite storage")
        if queue[i] + width * dq[i] < 0 or room[i] + width * dr[i] < 0:
            raise UnresolvedSerialReference("interval crossed an unscheduled physical margin zero")
    nominal = tuple(min(s, cap) for s, cap in zip(sending, caps))
    limited = tuple(node in design.signal_nodes and caps[node] > 0
                    and flows[node] < nominal[node] and room[node] == 0
                    for node in range(len(caps)))
    return NodeInterval(time, end, caps, sending, receiving, nominal, flows,
                        queue, room, dq, dr, limited)


def solve_serial_reference(design: SerialDesign, budget: SerialBudget) -> SerialSolution:
    """Solve on a server using event leaps, retaining partial evidence on failure."""
    boundaries = tuple(CumulativeCurve() for _ in design.node_caps)
    solution = SerialSolution(design, boundaries, [])
    scheduled: set[Q] = {design.horizon}
    scheduled.update(segment.start for profile in design.node_caps for segment in profile.segments)
    scheduled.update(delay for link in design.links for delay in (link.free_time, link.backward_time)
                     if delay < design.horizon)
    queue = list(scheduled)
    heapify(queue)
    counts = tuple(Q(0) for _ in boundaries)
    time = Q(0)
    try:
        while time < design.horizon:
            budget.consume()
            while queue and queue[0] <= time:
                scheduled.discard(heappop(queue))
            caps = tuple(profile.rate_at(time) for profile in design.node_caps)
            states = [link_state(link, time, boundaries[i], boundaries[i + 1],
                                 counts[i], counts[i + 1]) for i, link in enumerate(design.links)]
            states = open_interval_states(design, states, caps)
            sending = (caps[0],) + tuple(state[0] for state in states)
            receiving = tuple(state[1] for state in states) + (caps[-1],)
            flows = node_flows(sending, receiving, caps)
            # A newly selected rate is itself a future delayed-boundary cut.
            # Schedule it before selecting the interval's right endpoint.
            for node, (curve, rate) in enumerate(zip(boundaries, flows)):
                if curve.segments and curve.segments[-1].rate == rate:
                    continue
                delays = []
                if node < len(design.links):
                    delays.append(design.links[node].free_time)
                if node > 0:
                    delays.append(design.links[node - 1].backward_time)
                for delay in delays:
                    event = time + delay
                    if event < design.horizon and event not in scheduled:
                        scheduled.add(event)
                        heappush(queue, event)
            next_time = queue[0]
            for i, state in enumerate(states):
                for margin, derivative in ((state[2], state[4] - flows[i + 1]),
                                           (state[3], state[5] - flows[i])):
                    root = next_margin_zero(time, margin, derivative)
                    if root is not None and root < next_time:
                        next_time = root
            interval = make_interval(design, time, next_time, counts, states, caps)
            new_pieces = sum(not curve.segments or curve.segments[-1].rate != rate
                             for curve, rate in zip(boundaries, flows))
            budget.consume(new_pieces + 1)
            for curve, rate, count in zip(boundaries, flows, counts):
                curve.append(time, next_time, count, rate)
            solution.intervals.append(interval)
            counts = tuple(count + (next_time - time) * rate for count, rate in zip(counts, flows))
            solution.completed_until = next_time
            time = next_time
        solution.status = "SERIAL_BOUNDARIES_CLOSED"
    except UnresolvedSerialReference as error:
        solution.status, solution.error = "UNRESOLVED", str(error)
    solution.event_count = budget.events
    solution.elapsed_seconds = monotonic() - budget.started
    return solution


def serial_boundary_record(solution: SerialSolution) -> dict[str, object]:
    """Serialize recorded exact coefficients, including incomplete boundaries."""
    return {
        "status": solution.status,
        "error": solution.error,
        "completed_until_s": str(solution.completed_until),
        "analytic_event_count": solution.event_count,
        "elapsed_seconds": solution.elapsed_seconds,
        "boundaries": [[{
            "start_s": str(segment.start), "end_s": str(segment.end),
            "initial_count_veh": str(segment.initial_count),
            "rate_veh_per_s": str(segment.rate),
        } for segment in curve.segments] for curve in solution.boundaries],
        "intervals": [{
            "start_s": str(interval.start), "end_s": str(interval.end),
            **{name: [str(value) for value in getattr(interval, name)] for name in (
                "node_capacity", "sending", "receiving", "nominal_permitted_sending",
                "actual_flow", "queue_gap", "storage_margin", "queue_gap_derivative",
                "storage_margin_derivative")},
            "green_receiving_limited": list(interval.green_receiving_limited),
        } for interval in solution.intervals],
    }
