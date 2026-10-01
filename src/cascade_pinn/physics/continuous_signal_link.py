"""Exact continuous boundary reflection for the registered empty signalised link.

All polynomial coefficients are rational. Irrational cuts are quadratic surds;
their isolation intervals are display certificates, never evolution timesteps.
This module does not import a CTM, discrete LTM, or a numerical root finder.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from fractions import Fraction as Q
from functools import total_ordering
from math import isqrt
from time import monotonic
from typing import TypeAlias


@total_ordering
@dataclass(frozen=True)
class QuadraticTime:
    """An irrational real ``centre + sign * sqrt(radicand)``."""

    centre: Q
    radicand: Q
    sign: int

    def bounds(self, bits: int = 48) -> tuple[Q, Q]:
        denominator = self.radicand.denominator * (1 << bits)
        floor = isqrt(self.radicand.numerator * self.radicand.denominator << (2 * bits))
        lower, upper = Q(floor, denominator), Q(floor + 1, denominator)
        if self.sign == 1:
            return self.centre + lower, self.centre + upper
        return self.centre - upper, self.centre - lower

    def __eq__(self, other: object) -> bool:
        if isinstance(other, QuadraticTime):
            return (self.centre, self.radicand, self.sign) == (
                other.centre, other.radicand, other.sign
            )
        return False

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, (Q, int, QuadraticTime)):
            return NotImplemented
        if self == other:
            return False
        bits = 32
        while True:
            alo, ahi = self.bounds(bits)
            blo, bhi = bounds(other, bits)
            if ahi <= blo:
                return True
            if bhi <= alo:
                return False
            bits *= 2


Time: TypeAlias = Q | QuadraticTime


def bounds(value: Time | int, bits: int = 48) -> tuple[Q, Q]:
    return value.bounds(bits) if isinstance(value, QuadraticTime) else (Q(value), Q(value))


def algebraic(centre: Q, radicand: Q, sign: int) -> Time:
    numerator, denominator = isqrt(radicand.numerator), isqrt(radicand.denominator)
    if numerator * numerator == radicand.numerator and denominator * denominator == radicand.denominator:
        return centre + sign * Q(numerator, denominator)
    return QuadraticTime(centre, radicand, sign)


def affine_time(value: Time, scale: Q = Q(1), offset: Q = Q(0)) -> Time:
    if isinstance(value, Q):
        return scale * value + offset
    return algebraic(
        scale * value.centre + offset,
        scale * scale * value.radicand,
        value.sign * (1 if scale >= 0 else -1),
    )


def isolate(value: Time, width: Q) -> tuple[Q, Q]:
    bits = 32
    while True:
        lo, hi = bounds(value, bits)
        if hi - lo <= width:
            return lo, hi
        bits *= 2


def time_record(value: Time, width: Q) -> dict[str, object]:
    lo, hi = isolate(value, width)
    if isinstance(value, Q):
        coefficients = [-value, Q(1)]
        index = 0
    else:
        coefficients = [value.centre ** 2 - value.radicand, -2 * value.centre, Q(1)]
        index = 0 if value.sign == -1 else 1
    return {
        "minimal_polynomial_ascending": [str(c) for c in coefficients],
        "root_index": index,
        "isolating_interval": [str(lo), str(hi)],
        "display_value": float((lo + hi) / 2),
    }


@dataclass(frozen=True)
class Polynomial:
    """Global-coordinate polynomial ``c0+c1*t+c2*t²``."""

    c0: Q = Q(0)
    c1: Q = Q(0)
    c2: Q = Q(0)

    def __add__(self, other: Polynomial) -> Polynomial:
        return Polynomial(self.c0 + other.c0, self.c1 + other.c1, self.c2 + other.c2)

    def __sub__(self, other: Polynomial) -> Polynomial:
        return Polynomial(self.c0 - other.c0, self.c1 - other.c1, self.c2 - other.c2)

    def scale(self, scalar: Q) -> Polynomial:
        return Polynomial(scalar * self.c0, scalar * self.c1, scalar * self.c2)

    def compose(self, scale: Q = Q(1), offset: Q = Q(0)) -> Polynomial:
        return Polynomial(
            self.c0 + self.c1 * offset + self.c2 * offset ** 2,
            scale * (self.c1 + 2 * self.c2 * offset),
            self.c2 * scale ** 2,
        )

    def derivative(self) -> Polynomial:
        return Polynomial(self.c1, 2 * self.c2)

    def value(self, point: Q) -> Q:
        return self.c0 + point * (self.c1 + point * self.c2)

    def sign_at(self, point: Time) -> int:
        if isinstance(point, Q):
            value = self.value(point)
            return (value > 0) - (value < 0)
        a = self.value(point.centre) + self.c2 * point.radicand
        b = point.sign * (self.c1 + 2 * self.c2 * point.centre)
        if not b:
            return (a > 0) - (a < 0)
        if not a or (a > 0) == (b > 0):
            return (b > 0) - (b < 0)
        difference = a * a - b * b * point.radicand
        return ((a > 0) - (a < 0)) * ((difference > 0) - (difference < 0))

    def rational_value(self, point: Time) -> Q:
        if isinstance(point, Q):
            return self.value(point)
        b = self.c1 + 2 * self.c2 * point.centre
        if b:
            raise UnclosedReference("irrational time would create an irrational held extremum")
        return self.value(point.centre) + self.c2 * point.radicand

    def roots(self, lo: Time, hi: Time) -> list[Time]:
        if not self.c2:
            candidates = [-self.c0 / self.c1] if self.c1 else []
        else:
            discriminant = self.c1 ** 2 - 4 * self.c2 * self.c0
            if discriminant < 0:
                candidates = []
            else:
                centre = -self.c1 / (2 * self.c2)
                radicand = discriminant / (4 * self.c2 ** 2)
                candidates = [algebraic(centre, radicand, -1)]
                if discriminant:
                    candidates.append(algebraic(centre, radicand, 1))
        return [root for root in candidates if lo <= root <= hi]

    def nonnegative(self, lo: Time, hi: Time) -> bool:
        points = [lo, hi]
        if self.c2:
            vertex = -self.c1 / (2 * self.c2)
            if lo < vertex < hi:
                points.append(vertex)
        return all(self.sign_at(point) >= 0 for point in points)

    def record(self) -> list[str]:
        return [str(self.c0), str(self.c1), str(self.c2)]


ZERO = Polynomial()


@dataclass(frozen=True)
class Segment:
    start: Time
    end: Time
    polynomial: Polynomial


@dataclass
class Curve:
    segments: list[Segment] = field(default_factory=list)
    starts: list[Time] = field(default_factory=list)

    @property
    def end(self) -> Time:
        return self.segments[-1].end if self.segments else Q(0)

    def append(self, segment: Segment) -> None:
        if segment.start == segment.end:
            return
        if self.segments:
            previous = self.segments[-1]
            if previous.end != segment.start or (
                previous.polynomial - segment.polynomial
            ).sign_at(segment.start):
                raise UnclosedReference("cumulative curve is not exactly continuous")
            if previous.polynomial == segment.polynomial:
                self.segments[-1] = Segment(previous.start, segment.end, previous.polynomial)
                return
        self.starts.append(segment.start)
        self.segments.append(segment)

    def at(self, point: Time) -> Polynomial:
        index = min(bisect_right(self.starts, point) - 1, len(self.segments) - 1)
        if index < 0 or point > self.end:
            raise UnclosedReference("boundary information queried outside its causal history")
        return self.segments[index].polynomial

    def cuts(self, lo: Time, hi: Time, delay: Q = Q(0)) -> list[Time]:
        return [
            shifted for cut in self.starts
            if lo < (shifted := affine_time(cut, offset=delay)) < hi
        ]


class UnclosedReference(RuntimeError):
    pass


@dataclass
class EventBudget:
    max_events: int
    max_seconds: float
    events: int = 0
    started: float = field(default_factory=monotonic)

    def consume(self, count: int = 1) -> None:
        if self.events + count > self.max_events:
            raise UnclosedReference("analytic segment/root-event budget exhausted")
        self.events += count
        if monotonic() - self.started > self.max_seconds:
            raise UnclosedReference("continuous reference wall-clock budget exhausted")


@dataclass
class RunningMaximum:
    """Reflect a PWQ input, retaining its polynomial when tracking across cuts."""

    held: Q = Q(0)
    tracking: bool = False
    active: Polynomial = ZERO

    def append(self, source: Segment, budget: EventBudget) -> list[Segment]:
        p, lo, hi = source.polynomial, source.start, source.end
        cuts = [lo, hi]
        if p.c2:
            vertex = -p.c1 / (2 * p.c2)
            if lo < vertex < hi:
                cuts.insert(1, vertex)
                budget.consume()
        output: list[Segment] = []
        for left, right in zip(cuts, cuts[1:]):
            budget.consume()
            derivative = p.derivative()
            direction = derivative.sign_at(left) or derivative.sign_at(right)
            if self.tracking and direction <= 0:
                self.held = self.active.rational_value(left)
                self.tracking = False
            if direction > 0:
                if self.tracking or (p - Polynomial(self.held)).sign_at(left) >= 0:
                    self.tracking, self.active = True, p
                    output.append(Segment(left, right, p))
                elif (p - Polynomial(self.held)).sign_at(right) <= 0:
                    output.append(Segment(left, right, Polynomial(self.held)))
                else:
                    roots = (p - Polynomial(self.held)).roots(left, right)
                    budget.consume(len(roots))
                    if len(roots) != 1:
                        raise UnclosedReference("running-extremum crossing not uniquely isolated")
                    crossing = roots[0]
                    output.extend([
                        Segment(left, crossing, Polynomial(self.held)),
                        Segment(crossing, right, p),
                    ])
                    self.tracking, self.active = True, p
            else:
                if (p - Polynomial(self.held)).sign_at(left) > 0:
                    self.held = p.rational_value(left)
                output.append(Segment(left, right, Polynomial(self.held)))
        return output


@dataclass(frozen=True)
class TriangularLink:
    length_m: Q
    free_speed_mps: Q
    backward_speed_mps: Q
    jam_density_vehpm: Q

    @property
    def capacity(self) -> Q:
        return self.jam_density_vehpm / (1 / self.free_speed_mps + 1 / self.backward_speed_mps)

    @property
    def free_time(self) -> Q:
        return self.length_m / self.free_speed_mps

    @property
    def backward_time(self) -> Q:
        return self.length_m / self.backward_speed_mps

    @property
    def storage(self) -> Q:
        return self.length_m * self.jam_density_vehpm


def service_curve(
    horizon: Q,
    capacity: Q,
    cycle: Q,
    green_end: Q,
    event_onset: Q | None = None,
    event_low_end: Q | None = None,
    event_recovery_end: Q | None = None,
    event_factor: Q | None = None,
) -> Curve:
    """Integrate the prescribed affine service exactly, including all phase cuts."""
    cuts = {Q(0), horizon}
    clock = Q(0)
    while clock < horizon:
        cuts.add(clock)
        cuts.add(min(clock + green_end, horizon))
        clock += cycle
    if event_onset is not None:
        if event_low_end is None or event_recovery_end is None or event_factor is None:
            raise ValueError("event service requires all three times and the severity")
        cuts.update(t for t in (event_onset, event_low_end, event_recovery_end) if t < horizon)
    curve, cumulative = Curve(), Q(0)
    times = sorted(cuts)
    for lo, hi in zip(times, times[1:]):
        rate = ZERO
        if lo % cycle < green_end:
            factor = Polynomial(Q(1))
            if event_onset is not None and event_onset <= lo < event_low_end:
                factor = Polynomial(event_factor)
            elif event_onset is not None and event_low_end <= lo < event_recovery_end:
                slope = (1 - event_factor) / (event_recovery_end - event_low_end)
                factor = Polynomial(event_factor - slope * event_low_end, slope)
            rate = factor.scale(capacity)
        integral = Polynomial(Q(0), rate.c0, rate.c1 / 2)
        polynomial = integral + Polynomial(cumulative - integral.value(lo))
        curve.append(Segment(lo, hi, polynomial))
        cumulative = polynomial.value(hi)
    return curve


@dataclass
class BoundarySolution:
    link: TriangularLink
    demand: Q
    service: Curve
    entering: Curve
    exiting: Curve
    status: str
    error: str | None
    event_count: int
    elapsed_seconds: float
    physical_checks: dict[str, bool]
    budget: EventBudget | None = field(default=None, repr=False)

    @property
    def completed_until(self) -> Time:
        return min(self.entering.end, self.exiting.end)


def _interval_pieces(
    lo: Time, hi: Time, curves: list[tuple[Curve, Q]], extra: list[Q] = (),
) -> list[tuple[Time, Time]]:
    cuts = {lo, hi}
    for curve, delay in curves:
        cuts.update(curve.cuts(lo, hi, delay))
    cuts.update(point for point in extra if lo < point < hi)
    ordered = sorted(cuts)
    return list(zip(ordered, ordered[1:]))


def _delayed(curve: Curve, point: Time, delay: Q) -> Polynomial:
    if point < delay:
        return ZERO
    return curve.at(affine_time(point, offset=-delay)).compose(offset=-delay)


def _check_interval(solution: BoundarySolution, lo: Q, hi: Q) -> None:
    link, fcurve, gcurve, hcurve = solution.link, solution.entering, solution.exiting, solution.service
    c, d, tf, tb = link.capacity, solution.demand, link.free_time, link.backward_time
    curves = [(fcurve, Q(0)), (gcurve, Q(0)), (hcurve, Q(0)), (fcurve, tf), (gcurve, tb)]
    for left, right in _interval_pieces(lo, hi, curves, [tf, tb]):
        fp, gp, hp = fcurve.at(left), gcurve.at(left), hcurve.at(left)
        f, g, h = fp.derivative(), gp.derivative(), hp.derivative()
        delayed_f, delayed_g = _delayed(fcurve, left, tf), _delayed(gcurve, left, tb)
        queue = delayed_f - gp
        room = (Polynomial(Q(0), link.jam_density_vehpm * link.backward_speed_mps) if left < tb
                else delayed_g + Polynomial(link.storage)) - fp
        tests = {
            "rate_and_capacity": all(p.nonnegative(left, right) for p in
                (f, g, Polynomial(d) - f, Polynomial(c) - g, h - g)),
            "causal_sending": queue.nonnegative(left, right),
            "finite_storage_receiving": room.nonnegative(left, right),
            "vehicle_inventory": all(p.nonnegative(left, right) for p in
                (fp - gp, Polynomial(link.storage) - fp + gp)),
        }
        if queue != ZERO:
            tests["boundary_complementarity"] = g == h
        else:
            tests["boundary_complementarity"] = (
                (delayed_f.derivative() - g).nonnegative(left, right)
                and (g == h or g == delayed_f.derivative())
            )
        if left >= tb:
            tests["boundary_complementarity"] &= (
                f == Polynomial(d) if room != ZERO else
                (delayed_g.derivative() - f).nonnegative(left, right)
                and (f == Polynomial(d) or f == delayed_g.derivative())
            )
        else:
            tests["boundary_complementarity"] &= f == Polynomial(d)
        for name, passed in tests.items():
            solution.physical_checks[name] &= passed
        if not all(tests.values()):
            raise UnclosedReference(f"exact within-segment physical condition failed: {tests}")


def solve_signal_link(
    link: TriangularLink, demand: Q, service: Curve,
    max_events: int = 20000, max_seconds: float = 60,
) -> BoundarySolution:
    """Solve delayed Skorokhod reflection by causal analytic intervals, server only.

    The method-of-steps window is a delay horizon, not a fixed traffic update:
    each window is solved by running polynomial extrema and exact envelope roots.
    """
    if not (Q(0) < demand < link.capacity):
        raise ValueError("this registered reference requires strictly subcapacity constant demand")
    if not isinstance(service.end, Q):
        raise ValueError("the registered horizon is rational")
    budget, fcurve, gcurve = EventBudget(max_events, max_seconds), Curve(), Curve()
    solution = BoundarySolution(link, demand, service, fcurve, gcurve, "RUNNING", None, 0, 0, {
        name: True for name in ("rate_and_capacity", "causal_sending", "finite_storage_receiving",
                               "vehicle_inventory", "boundary_complementarity")
    }, budget)
    m, v, lo, horizon = RunningMaximum(), RunningMaximum(), Q(0), service.end
    try:
        while lo < horizon:
            hi = min(lo + min(link.free_time, link.backward_time), horizon)
            for left, right in _interval_pieces(lo, hi, [(gcurve, link.backward_time)], [link.backward_time]):
                b = (Polynomial(Q(0), link.jam_density_vehpm * link.backward_speed_mps) if left < link.backward_time
                     else _delayed(gcurve, left, link.backward_time) + Polynomial(link.storage))
                excess = Polynomial(Q(0), demand) - b
                for reflected in m.append(Segment(left, right, excess), budget):
                    budget.consume()
                    fcurve.append(Segment(reflected.start, reflected.end,
                                          Polynomial(Q(0), demand) - reflected.polynomial))
            for left, right in _interval_pieces(lo, hi, [(fcurve, link.free_time), (service, Q(0))], [link.free_time]):
                hp = service.at(left)
                excess = hp - _delayed(fcurve, left, link.free_time)
                for reflected in v.append(Segment(left, right, excess), budget):
                    budget.consume()
                    gcurve.append(Segment(reflected.start, reflected.end, hp - reflected.polynomial))
            _check_interval(solution, lo, hi)
            budget.consume(0)
            lo = hi
        solution.status = "BOUNDARIES_CLOSED"
    except UnclosedReference as error:
        solution.status, solution.error = "UNRESOLVED", str(error)
    solution.event_count = budget.events
    solution.elapsed_seconds = monotonic() - budget.started
    return solution


def _polynomial_bounds(polynomial: Polynomial, point: Time, width: Q) -> tuple[Q, Q]:
    lo, hi = isolate(point, width)
    values = [polynomial.value(lo), polynomial.value(hi)]
    if polynomial.c2:
        vertex = -polynomial.c1 / (2 * polynomial.c2)
        if lo < vertex < hi:
            values.append(polynomial.value(vertex))
    return min(values), max(values)


def read_fronts_at(solution: BoundarySolution, time: Q, space_width: Q) -> list[dict[str, object]]:
    """Read every causal two-branch equality; this input has at most one per time."""
    link, fcurve, gcurve = solution.link, solution.entering, solution.exiting
    if time > solution.completed_until:
        return []
    v, w, length = link.free_speed_mps, link.backward_speed_mps, link.length_m
    lo, hi = max(Q(0), length - w * time), min(length, v * time)
    if lo > hi:
        return []
    cuts = {lo, hi}
    for cut in fcurve.starts:
        x = affine_time(cut, scale=-v, offset=v * time)
        if lo < x < hi:
            cuts.add(x)
    for cut in gcurve.starts:
        x = affine_time(cut, scale=w, offset=length - w * time)
        if lo < x < hi:
            cuts.add(x)
    root_traces: dict[Time, list[tuple[str, Polynomial, Polynomial, Polynomial]]] = {}
    ordered = sorted(cuts)
    for left, right in zip(ordered, ordered[1:]):
        # x increases while the retarded upstream time decreases: use the
        # polynomial from the interval interior, not the upstream right trace.
        llo, lhi = bounds(left, 64)
        rlo, rhi = bounds(right, 64)
        bits = 64
        while lhi >= rlo:
            bits *= 2
            llo, lhi = bounds(left, bits)
            rlo, rhi = bounds(right, bits)
        midpoint = (lhi + rlo) / 2
        fp = fcurve.at(time - midpoint / v)
        gp = gcurve.at(time - (length - midpoint) / w)
        free = fp.compose(-1 / v, time)
        congested = gp.compose(1 / w, time - length / w) + Polynomial(link.jam_density_vehpm * length, -link.jam_density_vehpm)
        difference = free - congested
        roots = difference.roots(left, right)
        if solution.budget is not None:
            solution.budget.consume(len(roots))
        for root in roots:
            side = "right_spatial_strip" if root == left else (
                "left_spatial_strip" if root == right else "smooth_spatial_strip")
            root_traces.setdefault(root, []).append((side, fp, gp, difference))
    if len(root_traces) > 1:
        raise UnclosedReference("multiple branch equalities contradict strict spatial monotonicity")
    records = []
    for root, traces in root_traces.items():
        left_trace = next((trace for trace in traces if trace[0] != "right_spatial_strip"), traces[0])
        right_trace = next((trace for trace in traces if trace[0] != "left_spatial_strip"), traces[-1])
        fp, gp = left_trace[1], right_trace[2]
        f = fp.derivative().compose(-1 / v, time)
        g = gp.derivative().compose(1 / w, time - length / w)
        kc = link.capacity / v
        free_density = f.scale(1 / v)
        congested_density = Polynomial(link.jam_density_vehpm) - g.scale(1 / w)
        is_queue = (Polynomial(link.capacity) - g).sign_at(root) > 0
        f_bounds = _polynomial_bounds(f, root, space_width)
        g_bounds = _polynomial_bounds(g, root, space_width)
        jlo, jhi = _polynomial_bounds(congested_density - free_density, root, space_width)
        numerator = (g_bounds[0] - f_bounds[1], g_bounds[1] - f_bounds[0])
        speed_bounds = (min(a / b for a in numerator for b in (jlo, jhi)),
                        max(a / b for a in numerator for b in (jlo, jhi)))
        interaction = any(trace[1:3] != traces[0][1:3] for trace in traces[1:])
        at_upstream = root == Q(0)
        at_downstream = root == length
        at_boundary = at_upstream or at_downstream
        location_class = ("upstream_boundary" if at_upstream else
                          "downstream_boundary" if at_downstream else "interior")
        kind = ("upstream_boundary_contact" if at_upstream else
                "downstream_boundary_contact" if at_downstream else
                "free_congested_queue_front" if is_queue else "free_critical_contact")
        formal_free = (Polynomial(kc) - free_density).sign_at(root) > 0
        formal_congested = (congested_density - Polynomial(kc)).sign_at(root) > 0
        records.append({
            "position_m": time_record(root, space_width),
            "location_class": location_class,
            "kind": kind,
            "upstream_branch_coefficients": fp.record(),
            "downstream_branch_coefficients": gp.record(),
            "branch_equality_polynomial_x": (fp.compose(-1 / v, time)
                - gp.compose(1 / w, time - length / w)
                - Polynomial(link.jam_density_vehpm * length, -link.jam_density_vehpm)).record(),
            "free_density_below_critical": None if at_upstream else formal_free,
            "congested_density_above_critical": None if at_downstream else formal_congested,
            "formal_free_branch_density_below_critical": formal_free,
            "formal_congested_branch_density_above_critical": formal_congested,
            "at_retarded_boundary_cut": interaction,
            "rankine_hugoniot_speed_interval_mps": None if interaction or at_boundary else [str(a) for a in speed_bounds],
            "spatial_trace_flux_jump_ratio_interval_mps": None if at_boundary else [str(a) for a in speed_bounds],
            "formal_branch_flux_jump_ratio_interval_mps": [str(a) for a in speed_bounds],
            "branch_traces": [{
                "side": side, "upstream_branch_coefficients": fpoly.record(),
                "downstream_branch_coefficients": gpoly.record(),
                "branch_equality_polynomial_x": difference.record(),
                "congested_density_above_critical": None if at_downstream else (
                    Polynomial(link.capacity) - gpoly.derivative().compose(1 / w, time - length / w)
                ).sign_at(root) > 0,
                "formal_congested_branch_density_above_critical": (
                    Polynomial(link.capacity) - gpoly.derivative().compose(1 / w, time - length / w)
                ).sign_at(root) > 0,
            } for side, fpoly, gpoly, difference in traces],
        })
    return records


def read_receiving_intervals(solution: BoundarySolution, time_width: Q) -> dict[str, object]:
    """Separate geometric entrance contact, sustained rejection and tangency."""
    link, fcurve, gcurve = solution.link, solution.entering, solution.exiting
    hi, tb = solution.completed_until, link.backward_time
    if hi <= tb:
        return {"entrance_queue_contact_intervals": [], "receiving_restriction_intervals": [],
                "isolated_zero_margin_points": [], "first_entrance_queue_contact": None}
    curves = [(fcurve, Q(0)), (gcurve, tb)]
    contacts, restrictions, candidates, zero_intervals, contact_starts = [], [], set(), [], []
    for left, right in _interval_pieces(tb, hi, curves):
        fp = fcurve.at(left)
        delayed_g = _delayed(gcurve, left, tb)
        room = delayed_g + Polynomial(link.storage) - fp
        deficit = Polynomial(solution.demand) - fp.derivative()
        critical_gap = Polynomial(link.capacity) - delayed_g.derivative()
        if room == ZERO:
            zero_intervals.append((left, right))
            # Split affine rates at exact crossings; do not infer duration from samples.
            cuts = {left, right}
            deficit_roots = deficit.roots(left, right)
            critical_roots = critical_gap.roots(left, right)
            if solution.budget is not None:
                solution.budget.consume(len(deficit_roots) + len(critical_roots))
            cuts.update(deficit_roots)
            cuts.update(critical_roots)
            ordered = sorted(cuts)
            for a, b in zip(ordered, ordered[1:]):
                positive_deficit = deficit.sign_at(a) > 0 or deficit.sign_at(b) > 0
                is_contact = critical_gap.sign_at(a) > 0 or critical_gap.sign_at(b) > 0
                record = {"start_s": time_record(a, time_width), "end_s": time_record(b, time_width)}
                if is_contact:
                    contacts.append(record)
                    contact_starts.append(a)
                if positive_deficit:
                    rejected = (Polynomial(Q(0), solution.demand) - fp)
                    alo, ahi = _polynomial_bounds(rejected, a, time_width)
                    blo, bhi = _polynomial_bounds(rejected, b, time_width)
                    restrictions.append({**record,
                        "rejected_demand_interval_vehicles": [str(blo - ahi), str(bhi - alo)],
                    })
        else:
            roots = room.roots(left, right)
            if solution.budget is not None:
                solution.budget.consume(len(roots))
            for root in roots:
                candidates.add(root)
    isolated = [root for root in sorted(candidates)
                if not any(a <= root <= b for a, b in zero_intervals)]
    isolated_contacts = []
    for root in isolated:
        delayed_g = _delayed(gcurve, root, tb)
        if (Polynomial(link.capacity) - delayed_g.derivative()).sign_at(root) > 0:
            isolated_contacts.append(root)
    first_candidates = isolated_contacts + contact_starts
    first = time_record(min(first_candidates), time_width) if first_candidates else None
    return {
        "entrance_queue_contact_intervals": contacts,
        "receiving_restriction_intervals": restrictions,
        "isolated_zero_margin_points": [time_record(t, time_width) for t in isolated],
        "isolated_entrance_queue_contacts": [time_record(t, time_width) for t in isolated_contacts],
        "first_entrance_queue_contact": first,
    }


def boundary_record(solution: BoundarySolution, time_width: Q = Q(1, 10 ** 12)) -> dict[str, object]:
    """Serialise existing coefficients only, also after a budget interruption."""
    def curve_record(curve: Curve) -> list[dict[str, object]]:
        return [{"start_s": time_record(segment.start, time_width),
                 "end_s": time_record(segment.end, time_width),
                 "global_coefficients": segment.polynomial.record()} for segment in curve.segments]
    upstream_max = Curve()
    for segment in solution.entering.segments:
        upstream_max.append(Segment(segment.start, segment.end,
                                    Polynomial(Q(0), solution.demand) - segment.polynomial))
    downstream_max = Curve()
    for left, right in _interval_pieces(Q(0), solution.exiting.end,
                                       [(solution.service, Q(0)), (solution.exiting, Q(0))]):
        downstream_max.append(Segment(left, right,
                                      solution.service.at(left) - solution.exiting.at(left)))
    if solution.budget is not None:
        solution.event_count = solution.budget.events
        solution.elapsed_seconds = monotonic() - solution.budget.started
    return {
        "status": solution.status, "error": solution.error,
        "completed_until_s": time_record(solution.completed_until, time_width),
        "analytic_event_count": solution.event_count,
        "elapsed_seconds": solution.elapsed_seconds,
        "exact_within_segment_physical_conditions": solution.physical_checks,
        "continuous_boundary_coefficients_closed": solution.status == "BOUNDARIES_CLOSED",
        "full_internal_contact_wave_lineage_closed": False,
        "entering_segments": curve_record(solution.entering),
        "exiting_segments": curve_record(solution.exiting),
        "service_segments": curve_record(solution.service),
        "upstream_running_max_segments": curve_record(upstream_max),
        "downstream_running_max_segments": curve_record(downstream_max),
    }


def solution_summary(
    solution: BoundarySolution, public_times: list[Q],
    time_width: Q = Q(1, 10 ** 12), space_width: Q = Q(1, 10 ** 9),
) -> dict[str, object]:
    """Small exact records; no density grid or timestep arrays are constructed."""
    public = []
    for time in public_times:
        if time > solution.completed_until:
            break
        f = solution.entering.at(time).value(time)
        g = solution.exiting.at(time).value(time)
        public.append({
            "time_s": str(time), "F_vehicles": str(f), "G_vehicles": str(g),
            "inventory_vehicles": str(f - g), "rejected_vehicles": str(solution.demand * time - f),
            "fronts": read_fronts_at(solution, time, space_width),
        })
    receiving = read_receiving_intervals(solution, time_width)
    return {**boundary_record(solution, time_width),
            "public_readout": public, "receiving_and_entrance_contact": receiving}
