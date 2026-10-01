"""Continuous interface geometry from existing exact cumulative boundaries.

The equal-value image is a monotone semialgebraic chain in retarded times. Its
source knots need not have explicit quartic minimal polynomials: a fixed source
coordinate, the original quadratic relation, and an isolating rectangle identify
each meeting uniquely. No traffic evolution or public-time sampling is used.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction as Q
from functools import cmp_to_key
from time import monotonic

from .continuous_signal_link import (
    Curve, EventBudget, Polynomial, QuadraticTime, Segment, Time, TriangularLink,
    UnclosedReference, algebraic, affine_time, bounds, isolate, time_record,
)


def _value(polynomial: Polynomial, point: Time) -> Time:
    if isinstance(point, Q):
        return polynomial.value(point)
    rational = polynomial.value(point.centre) + polynomial.c2 * point.radicand
    radical_coefficient = point.sign * (polynomial.c1 + 2 * polynomial.c2 * point.centre)
    if not radical_coefficient:
        return rational
    return algebraic(rational, radical_coefficient ** 2 * point.radicand,
                     1 if radical_coefficient > 0 else -1)


def _radical_sign(a: Q, b: Q, radicand: Q) -> int:
    sign = lambda x: (x > 0) - (x < 0)
    if not b or not radicand:
        return sign(a)
    if not a or sign(a) == sign(b):
        return sign(b)
    return sign(a) * sign(a * a - b * b * radicand)


def _compare(first: Time, second: Time) -> int:
    """Exact comparison of this project's rational/quadratic source levels."""
    ac, ar, az = ((first.centre, first.radicand, first.sign) if isinstance(first, QuadraticTime)
                  else (first, Q(0), 0))
    bc, br, bz = ((second.centre, second.radicand, second.sign) if isinstance(second, QuadraticTime)
                  else (second, Q(0), 0))
    a = ac - bc
    initial = _radical_sign(a, Q(az), ar)
    remaining = -bz if br else 0
    if not remaining:
        return initial
    if not initial or initial == remaining:
        return remaining
    squared = _radical_sign(a * a + ar - br, 2 * a * az, ar)
    return initial * squared


def _endpoint(record: dict) -> Time:
    coefficients = [Q(c) for c in record["minimal_polynomial_ascending"]]
    if len(coefficients) == 2:
        return -coefficients[0] / coefficients[1]
    centre = -coefficients[1] / (2 * coefficients[2])
    return algebraic(centre, centre ** 2 - coefficients[0] / coefficients[2],
                     -1 if record["root_index"] == 0 else 1)


def parse_curve_records(records: list[dict]) -> Curve:
    """Retain the original source segment indices, including equal neighbours."""
    result = Curve()
    for record in records:
        start, end = _endpoint(record["start_s"]), _endpoint(record["end_s"])
        polynomial = Polynomial(*(Q(c) for c in record["global_coefficients"]))
        if _compare(start, end) >= 0:
            raise UnclosedReference("source cumulative segment has no positive duration")
        if result.segments:
            previous = result.segments[-1]
            if _compare(previous.end, start) or (previous.polynomial - polynomial).sign_at(start):
                raise UnclosedReference("source cumulative segments are not continuously adjacent")
        result.starts.append(start)
        result.segments.append(Segment(start, end, polynomial))
    return result


@dataclass(frozen=True)
class _Pair:
    f_index: int
    g_index: int
    f_segment: Segment
    g_segment: Segment
    p: Polynomial
    q: Polynomial


@dataclass(frozen=True)
class _Meeting:
    cause: str
    fixed_value: Time
    coordinate: str
    anchor: Time
    pair: _Pair


def _level(meeting: _Meeting, free_offset: Q) -> Time:
    if meeting.coordinate == "tau":
        return _value(meeting.pair.p, meeting.anchor)
    return affine_time(_value(meeting.pair.q, meeting.anchor), offset=-free_offset)


def _inverse_bounds(
    polynomial: Polynomial, level: Time, segment: Segment, width: Q,
    budget: EventBudget,
) -> tuple[Q, Q]:
    """Certify a unique monotone inverse, possibly of algebraic degree four."""
    for endpoint in (segment.start, segment.end):
        if not _compare(_value(polynomial, endpoint), level):
            return isolate(endpoint, width)
    if not polynomial.c2:
        root = affine_time(level, 1 / polynomial.c1, -polynomial.c0 / polynomial.c1)
        return isolate(root, width)
    if isinstance(level, Q):
        roots = (polynomial - Polynomial(level)).roots(segment.start, segment.end)
        budget.consume(len(roots))
        if len(roots) != 1:
            raise UnclosedReference("monotone quadratic inverse is not uniquely isolated")
        return isolate(roots[0], width)
    bits = 32
    while True:
        budget.consume(0)
        lo, hi = bounds(segment.start, bits)[1], bounds(segment.end, bits)[0]
        if lo < hi and _compare(polynomial.value(lo), level) < 0 < _compare(polynomial.value(hi), level):
            break
        bits *= 2
    while hi - lo > width:
        budget.consume(0)
        midpoint = (lo + hi) / 2
        comparison = _compare(polynomial.value(midpoint), level)
        if not comparison:
            return midpoint, midpoint
        if comparison < 0:
            lo = midpoint
        else:
            hi = midpoint
    return lo, hi


def _coordinates(meeting: _Meeting, link: TriangularLink, width: Q,
                 budget: EventBudget) -> tuple[tuple[Q, Q], tuple[Q, Q]]:
    pair = meeting.pair
    if meeting.cause in ("fixed_time", "fixed_space"):
        eta = meeting.anchor
        if meeting.cause == "fixed_time":
            alpha = link.free_speed_mps / (link.free_speed_mps + link.backward_speed_mps)
            beta = 1 - alpha
            tau = affine_time(eta, -beta / alpha,
                              (meeting.fixed_value - beta * link.backward_time) / alpha)
        else:
            scale = 1 / (1 / link.free_speed_mps + 1 / link.backward_speed_mps)
            tau = affine_time(eta, offset=link.backward_time - meeting.fixed_value / scale)
        return isolate(tau, width), isolate(eta, width)
    if meeting.coordinate == "eta":
        eta_bounds = isolate(meeting.anchor, width)
        level = _level(meeting, link.capacity * link.free_time)
        return _inverse_bounds(pair.p, level, pair.f_segment, width, budget), eta_bounds
    tau_bounds = isolate(meeting.anchor, width)
    level = affine_time(_value(pair.p, meeting.anchor), offset=link.capacity * link.free_time)
    if not pair.q.c1 and not pair.q.c2:
        raise UnclosedReference("a Q plateau cannot be identified by a fixed tau alone")
    return tau_bounds, _inverse_bounds(pair.q, level, pair.g_segment, width, budget)


def _meeting_record(meeting: _Meeting, link: TriangularLink, time_width: Q,
                    space_width: Q, budget: EventBudget) -> dict:
    v, w = link.free_speed_mps, link.backward_speed_mps
    alpha, beta = v / (v + w), w / (v + w)
    scale = 1 / (1 / v + 1 / w)
    width = min(time_width, space_width / scale) / 8
    tau, eta = _coordinates(meeting, link, width, budget)
    time_bounds = (alpha * tau[0] + beta * eta[0] + beta * link.backward_time,
                   alpha * tau[1] + beta * eta[1] + beta * link.backward_time)
    space_bounds = (scale * (eta[0] - tau[1] + link.backward_time),
                    scale * (eta[1] - tau[0] + link.backward_time))
    if meeting.cause == "fixed_time":
        time_bounds = isolate(meeting.fixed_value, time_width)
    if meeting.cause == "fixed_space":
        space_bounds = isolate(meeting.fixed_value, space_width)
    return {
        "cause": meeting.cause,
        "fixed_value": time_record(meeting.fixed_value, time_width if meeting.cause != "fixed_space" else space_width),
        "parameter_anchor": {"coordinate": meeting.coordinate,
                             "value": time_record(meeting.anchor, time_width)},
        "isolating_box": {"tau_s": [str(a) for a in tau], "eta_s": [str(a) for a in eta],
                          "time_s": [str(a) for a in time_bounds], "space_m": [str(a) for a in space_bounds]},
        "P_coefficients": meeting.pair.p.record(),
        "Q_coefficients": meeting.pair.q.record(),
        "inverse_source_segment_index": meeting.pair.f_index if meeting.coordinate == "eta" else meeting.pair.g_index,
        "common_level": time_record(_level(meeting, link.capacity * link.free_time), time_width),
    }


def _eta_compare(point: Time, meeting: _Meeting, free_offset: Q) -> int:
    if meeting.coordinate == "eta":
        return _compare(point, meeting.anchor)
    value = affine_time(_value(meeting.pair.q, point), offset=-free_offset)
    return _compare(value, _level(meeting, free_offset))


def _time_compare(meeting: _Meeting, time: Q, link: TriangularLink) -> int:
    """Compare the implicit meeting's time to a rational clipping time exactly."""
    alpha = link.free_speed_mps / (link.free_speed_mps + link.backward_speed_mps)
    beta = 1 - alpha
    pair = meeting.pair
    if meeting.coordinate == "eta":
        target = affine_time(meeting.anchor, -beta / alpha,
                             (time - beta * link.backward_time) / alpha)
        if _compare(target, pair.f_segment.start) < 0:
            return 1
        if _compare(target, pair.f_segment.end) > 0:
            return -1
        return -_compare(_value(pair.p, target), _level(meeting, link.capacity * link.free_time))
    target = affine_time(meeting.anchor, -alpha / beta,
                         (time - beta * link.backward_time) / beta)
    if _compare(target, pair.g_segment.start) < 0:
        return 1
    if _compare(target, pair.g_segment.end) > 0:
        return -1
    return -_compare(_value(pair.q, target),
                     affine_time(_value(pair.p, meeting.anchor), offset=link.capacity * link.free_time))


def _time_cut(pair: _Pair, time: Q, link: TriangularLink, budget: EventBudget) -> _Meeting:
    alpha = link.free_speed_mps / (link.free_speed_mps + link.backward_speed_mps)
    beta = 1 - alpha
    tau_offset = (time - beta * link.backward_time) / alpha
    equation = pair.q - pair.p.compose(-beta / alpha, tau_offset) - Polynomial(link.capacity * link.free_time)
    roots = equation.roots(pair.g_segment.start, pair.g_segment.end)
    budget.consume(len(roots))
    selected = [eta for eta in roots if
                _compare(pair.f_segment.start, affine_time(eta, -beta / alpha, tau_offset)) <= 0
                and _compare(affine_time(eta, -beta / alpha, tau_offset), pair.f_segment.end) <= 0]
    if len(selected) != 1:
        raise UnclosedReference("fixed-time equality not uniquely located in its source pair")
    return _Meeting("fixed_time", time, "eta", selected[0], pair)


def _interior_eta(start: _Meeting, end: _Meeting, link: TriangularLink,
                  time_width: Q, budget: EventBudget) -> Q:
    width = time_width
    while True:
        left = _coordinates(start, link, width, budget)[1][1]
        right = _coordinates(end, link, width, budget)[1][0]
        if left < right:
            return (left + right) / 2
        width /= 2


def _classify(
    pair: _Pair, start: _Meeting, end: _Meeting, link: TriangularLink,
    time_width: Q, budget: EventBudget,
) -> tuple[str, str, dict]:
    eta = _interior_eta(start, end, link, time_width, budget)
    level = pair.q.value(eta) - link.capacity * link.free_time
    tau_roots = (pair.p - Polynomial(level)).roots(pair.f_segment.start, pair.f_segment.end)
    budget.consume(len(tau_roots))
    if len(tau_roots) != 1:
        raise UnclosedReference("strictly monotone P did not give one exact classification witness")
    tau = tau_roots[0]
    scale = 1 / (1 / link.free_speed_mps + 1 / link.backward_speed_mps)
    position = affine_time(tau, -scale, scale * (eta + link.backward_time))
    if _compare(position, Q(0)) < 0 or _compare(position, link.length_m) > 0:
        raise UnclosedReference("equal-value chain left the physical road link")
    location = ("upstream_boundary" if not _compare(position, Q(0)) else
                "downstream_boundary" if not _compare(position, link.length_m) else "interior")
    congested = pair.q.derivative().value(eta) > 0
    kind = (location + "_contact" if location != "interior" else
            "free_congested_queue_front" if congested else "free_critical_contact")
    return location, kind, {"eta_s": str(eta), "tau_s": time_record(tau, time_width)}


def _source_interval(segment: Segment, width: Q) -> dict:
    return {"start_s": time_record(segment.start, width), "end_s": time_record(segment.end, width)}


def _patch_record(
    patch_id: int, pair: _Pair, start: _Meeting, end: _Meeting,
    link: TriangularLink, horizon: Q, time_width: Q, space_width: Q,
    budget: EventBudget, final: bool,
) -> dict:
    location, kind, witness = _classify(pair, start, end, link, time_width, budget)
    budget.consume()
    return {
        "patch_id": patch_id,
        "entering_source_segment_index": pair.f_index,
        "exiting_source_segment_index": pair.g_index,
        "entering_source_interval": _source_interval(pair.f_segment, time_width),
        "exiting_source_interval": _source_interval(pair.g_segment, time_width),
        "P_coefficients": pair.p.record(), "Q_coefficients": pair.q.record(),
        "equality": {"Q_eta_minus_P_tau_equals": str(link.capacity * link.free_time)},
        "start": _meeting_record(start, link, time_width, space_width, budget),
        "end": _meeting_record(end, link, time_width, space_width, budget),
        "domain": {"eta_lower_inclusive": True, "eta_upper_inclusive": final,
                   "source_intervals_half_open_with_endpoint_traces": True,
                   "time_window": [str(link.free_time), str(horizon)],
                   "space_window": ["0", str(link.length_m)],
                   "causal_tau_eta_nonnegative": True},
        "location": location, "interface_kind": kind,
        "Q_plateau": not pair.q.c1 and not pair.q.c2,
        "classification_witness": witness,
        "classification_certificate": "ALL_SOURCE_PAIR_PHYSICAL_BOUNDARY_ROOTS_SPLIT",
    }


def _space_cuts(pair: _Pair, start: _Meeting, end: _Meeting,
                link: TriangularLink, budget: EventBudget) -> list[_Meeting]:
    offset = link.capacity * link.free_time
    cuts = []
    for position, tau_shift in ((Q(0), link.backward_time), (link.length_m, -link.free_time)):
        equation = pair.q - pair.p.compose(offset=tau_shift) - Polynomial(offset)
        roots = equation.roots(pair.g_segment.start, pair.g_segment.end)
        budget.consume(len(roots))
        for eta in roots:
            tau = affine_time(eta, offset=tau_shift)
            if (_compare(pair.f_segment.start, tau) <= 0 <= _compare(pair.f_segment.end, tau)
                    and _eta_compare(eta, start, offset) > 0 and _eta_compare(eta, end, offset) < 0):
                cuts.append(_Meeting("fixed_space", position, "eta", eta, pair))
    return sorted(cuts, key=cmp_to_key(lambda a, b: _compare(a.anchor, b.anchor)))


def _source_events(entering: Curve, exiting: Curve, patches: list[dict],
                   time_width: Q, budget: EventBudget, result: list[dict]) -> None:
    """Classify actual density-rate jumps separately from gradient-only knots."""
    for name, curve in (("F", entering), ("G", exiting)):
        for index, (left, right) in enumerate(zip(curve.segments, curve.segments[1:]), 1):
            cut = right.start
            jump = right.polynomial.derivative() - left.polynomial.derivative()
            density_jump = jump.sign_at(cut) != 0
            budget.consume()
            adjacent = [patch["patch_id"] for patch in patches
                        if patch["entering_source_segment_index" if name == "F" else "exiting_source_segment_index"]
                        in (index - 1, index)]
            result.append({
                "source": name, "source_cut_index": index,
                "source_time_s": time_record(cut, time_width),
                "left_rate_coefficients": left.polynomial.derivative().record(),
                "right_rate_coefficients": right.polynomial.derivative().record(),
                "kind": ("density_rate_jump" if density_jump else
                         "unchanged_rate_cut" if jump == Polynomial() else "gradient_only_knot"),
                "adjacent_equal_value_patch_ids": adjacent,
                "actual_active_characteristic_arc_closed": False,
            })


def build_interface_geometry(
    link: TriangularLink, demand: Q, entering: Curve, exiting: Curve, horizon: Q,
    *, max_events: int = 20000, max_seconds: float = 60,
    time_width: Q = Q(1, 10 ** 12), space_width: Q = Q(1, 10 ** 9),
) -> dict:
    """Build the full equal-value chain from supplied boundary coefficients.

    Only algebraic-root isolation and whole-cell classification are performed.
    The rational witness determines the label after every possible boundary root
    has been excluded or split; it is not a sampled approximation to the image.
    """
    budget = EventBudget(max_events, max_seconds)
    result = {
        "status": "UNRESOLVED", "error": None, "equality_graph_closed": False,
        "physical_location_classification_closed": False,
        "full_source_wave_lineage_closed": False,
        "initial_arrival_line": {
            "t_domain": ["0", str(link.free_time)],
            "t_upper_inclusive": False,
            "x_of_t_coefficients": ["0", str(link.free_speed_mps)],
            "kind": "initial_free_flow_arrival_contact",
            "source_tau_s": "0", "initial_empty_region": "x > v*t before free_time",
            "initial_join": {"time_s": str(link.free_time), "space_m": str(link.length_m)},
            "no_two_branch_equality_before_free_time": {
                "causal_right_endpoint_D_coefficients": [str(-link.storage),
                                                          str(link.jam_density_vehpm * link.free_speed_mps)],
                "strict_negative_before_free_time": True,
            },
        },
        "patches": [], "events": [], "source_events": [],
        "budget": {},
    }
    patches = result["patches"]
    try:
        capacity = link.capacity
        ps = [Polynomial(Q(0), capacity) - segment.polynomial for segment in entering.segments]
        qs = [Polynomial(Q(0), capacity) - segment.polynomial for segment in exiting.segments]
        for p, segment in zip(ps, entering.segments):
            budget.consume()
            if not (p.derivative() - Polynomial(capacity - demand)).nonnegative(segment.start, segment.end):
                raise UnclosedReference("P strict monotonicity bound is not satisfied")
        for q, segment in zip(qs, exiting.segments):
            budget.consume()
            if not q.derivative().nonnegative(segment.start, segment.end):
                raise UnclosedReference("Q monotonicity is not satisfied")
        f_index = 0
        g_index = bisect_source(exiting, link.free_time)
        pair = _Pair(f_index, g_index, entering.segments[f_index], exiting.segments[g_index], ps[f_index], qs[g_index])
        offset = capacity * link.free_time
        current = _Meeting("fixed_time", link.free_time, "eta", link.free_time, pair)
        if _compare(_value(pair.p, Q(0)), Q(0)) or _compare(_value(pair.q, link.free_time), offset):
            raise UnclosedReference("initial arrival and equal-value image do not join at the exit")
        finished = False
        while not finished:
            budget.consume(0)
            pair = _Pair(f_index, g_index, entering.segments[f_index], exiting.segments[g_index], ps[f_index], qs[g_index])
            current = replace(current, pair=pair)
            f_level = _value(pair.p, pair.f_segment.end)
            g_level = affine_time(_value(pair.q, pair.g_segment.end), offset=-offset)
            if not pair.q.c1 and not pair.q.c2 or _compare(g_level, f_level) <= 0:
                candidate = _Meeting("fixed_eta", pair.g_segment.end, "eta", pair.g_segment.end, pair)
            else:
                candidate = _Meeting("fixed_tau", pair.f_segment.end, "tau", pair.f_segment.end, pair)
            end_comparison = _time_compare(candidate, horizon, link)
            if end_comparison >= 0:
                candidate = _time_cut(pair, horizon, link, budget)
                finished = True
            local_cuts = _space_cuts(pair, current, candidate, link, budget)
            if (_time_compare(current, link.backward_time, link) < 0
                    and _time_compare(candidate, link.backward_time, link) > 0):
                local_cuts.append(_time_cut(pair, link.backward_time, link, budget))
            local_cuts.sort(key=cmp_to_key(lambda a, b: _eta_compare(a.anchor, b, offset)))
            endpoints = [current, *local_cuts, candidate]
            for index, (start, end) in enumerate(zip(endpoints, endpoints[1:])):
                patch = _patch_record(len(patches), pair, start, end, link, horizon,
                                      time_width, space_width, budget,
                                      finished and index == len(endpoints) - 2)
                patches.append(patch)
                if start.cause in ("fixed_time", "fixed_space"):
                    budget.consume()
                    result["events"].append({"cause": start.cause, "fixed_value": patch["start"]["fixed_value"],
                                             "endpoint": patch["start"], "right_patch_id": patch["patch_id"]})
            current = candidate
            if not finished:
                end_level = _level(candidate, offset)
                if not _compare(end_level, f_level):
                    f_index += 1
                if candidate.coordinate == "eta" and not _compare(candidate.anchor, pair.g_segment.end):
                    g_index += 1
        result["equality_graph_closed"] = True
        result["physical_location_classification_closed"] = True
        budget.consume()
        result["events"].append({"cause": "fixed_time", "fixed_value": patches[-1]["end"]["fixed_value"],
                                 "endpoint": patches[-1]["end"], "left_patch_id": patches[-1]["patch_id"]})
        _source_events(entering, exiting, patches, time_width, budget, result["source_events"])
        result["status"] = "EQUALITY_GRAPH_CLOSED_SOURCE_WAVE_LINEAGE_PARTIAL"
    except (UnclosedReference, IndexError) as error:
        result["error"] = f"{type(error).__name__}: {error}"
    result["budget"] = {"analytic_events": budget.events, "elapsed_seconds": monotonic() - budget.started,
                        "maximum_events": max_events, "maximum_seconds": max_seconds}
    return result


def bisect_source(curve: Curve, point: Time) -> int:
    """Right source trace for a retarded coordinate at a stored knot."""
    lo, hi = 0, len(curve.segments)
    while lo < hi:
        mid = (lo + hi) // 2
        if _compare(curve.segments[mid].start, point) <= 0:
            lo = mid + 1
        else:
            hi = mid
    if not lo or _compare(point, curve.end) > 0:
        raise UnclosedReference("retarded coordinate is outside the recorded boundary")
    return lo - 1
