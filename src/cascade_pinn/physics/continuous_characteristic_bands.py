"""Gradient characteristic bands from existing exact boundary evidence.

Only original cumulative pieces with a nonzero quadratic coefficient are read.
Their characteristics remain parallel on the two linear fundamental-diagram
branches. Existing equal-value graph patches clip their actual physical domain;
no traffic evolution, dense sampling or constant-state grid is constructed.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction as Q
from functools import cmp_to_key
from time import monotonic

from .continuous_signal_link import (
    Curve, EventBudget, Polynomial, Time, TriangularLink, UnclosedReference,
    affine_time, isolate, time_record,
)
from .continuous_interface_geometry import (
    _Meeting, _compare, _endpoint, _meeting_record, bisect_source,
)
from .continuous_jump_contacts import _eta_comparison, _pair


@dataclass(frozen=True)
class _Bound:
    source_time: Time | None = None
    node_id: int | None = None


def _at(curve: Curve, point: Time) -> tuple[int, Polynomial]:
    index = bisect_source(curve, point)
    return index, curve.segments[index].polynomial


def _record(bound: _Bound, width: Q) -> dict:
    if bound.node_id is not None:
        return {"kind": "graph_node", "node_id": bound.node_id}
    return {"kind": "source_parameter", "value": time_record(bound.source_time, width)}


class _Graph:
    def __init__(self, geometry: dict, jumps: dict, entering: Curve,
                 exiting: Curve, link: TriangularLink, budget: EventBudget):
        self.patches = geometry["patches"]
        self.nodes = jumps["boundary_nodes"]
        self.entering, self.exiting, self.link, self.budget = entering, exiting, link, budget
        self.pair_cache = {}
        self.sources = {"F": {}, "G": {}}
        for patch in self.patches:
            budget.consume(0)
            for name, key in (("F", "entering_source_segment_index"),
                              ("G", "exiting_source_segment_index")):
                self.sources[name].setdefault(patch[key], []).append(patch)

    def pair(self, node_id: int):
        if node_id not in self.pair_cache:
            self.pair_cache[node_id] = _pair(self.patches[max(0, node_id - 1)], self.entering, self.exiting)
        return self.pair_cache[node_id]

    def compare(self, first: _Bound, second: _Bound) -> int:
        self.budget.consume(0)
        if first.node_id is not None and second.node_id is not None:
            return (first.node_id > second.node_id) - (first.node_id < second.node_id)
        if first.node_id is not None:
            return -_eta_comparison(second.source_time, self.nodes[first.node_id],
                                    self.pair(first.node_id), self.link)
        if second.node_id is not None:
            return _eta_comparison(first.source_time, self.nodes[second.node_id],
                                   self.pair(second.node_id), self.link)
        return _compare(first.source_time, second.source_time)

    def point(self, bound: _Bound, patch: dict, time_width: Q, space_width: Q) -> dict:
        if bound.node_id is not None:
            return {"kind": "existing_graph_endpoint", "node_id": bound.node_id}
        pair = _pair(patch, self.entering, self.exiting)
        meeting = _Meeting("fixed_eta", bound.source_time, "eta", bound.source_time, pair)
        return {"kind": "constructed_fixed_eta",
                "endpoint": _meeting_record(meeting, self.link, time_width, space_width, self.budget)}


def _rational_between(lo: Time, hi: Time, width: Q, budget: EventBudget) -> Q:
    while True:
        budget.consume(0)
        left, right = isolate(lo, width)[1], isolate(hi, width)[0]
        if left < right:
            return (left + right) / 2
        width /= 4


def _cuts(curve: Curve, lo: Time, hi: Time, delay: Q,
          extra: tuple[Q, ...] = ()) -> list[Time]:
    candidates = [lo, hi, *extra]
    candidates.extend(affine_time(s.start, offset=delay) for s in curve.segments)
    candidates = [p for p in candidates if _compare(lo, p) <= 0 <= _compare(hi, p)]
    ordered = sorted(candidates, key=cmp_to_key(_compare))
    return [p for index, p in enumerate(ordered) if not index or _compare(ordered[index - 1], p)]


def _domain(lo: Time, hi: Time, width: Q, lower_inclusive: bool = True) -> dict:
    return {"lower": time_record(lo, width), "upper": time_record(hi, width),
            "lower_inclusive": lower_inclusive, "upper_inclusive": False}


def _counterexample(result: dict, family: dict, lo: Time, hi: Time,
                    coefficients: Polynomial, quantity: str, width: Q, reason: str) -> None:
    result["counterexamples"].append({
        "family_id": family["family_id"], "source": family["source"],
        "source_segment_index": family["source_segment_index"],
        "source_domain": _domain(lo, hi, width),
        quantity + "_coefficients": coefficients.record(), "reason": reason,
    })
    raise UnclosedReference(reason)


def _physical_domain(link: TriangularLink, horizon: Q) -> dict:
    return {"tau_minus_eta": [str(-link.free_time), str(link.backward_time)],
            "time_upper_s": str(horizon), "strict_space": True,
            "retarded_coordinates_nonnegative": True, "strict_D_positive": True}


def _intersection(graph: _Graph, lo: Time, hi: Time, lower_inclusive: bool,
                  patch: dict) -> tuple[_Bound, _Bound, bool, bool] | None:
    source_lo, source_hi = _Bound(lo), _Bound(hi)
    graph_lo, graph_hi = _Bound(node_id=patch["patch_id"]), _Bound(node_id=patch["patch_id"] + 1)
    comparison = graph.compare(source_lo, graph_lo)
    lower = graph_lo if comparison <= 0 else source_lo
    lower_closed = (lower_inclusive if comparison >= 0 else True)
    comparison = graph.compare(source_hi, graph_hi)
    upper = graph_hi if comparison >= 0 else source_hi
    upper_closed = (bool(patch["domain"]["eta_upper_inclusive"]) if comparison > 0 else False)
    order = graph.compare(lower, upper)
    if order > 0 or not order and not (lower_closed and upper_closed):
        return None
    return lower, upper, lower_closed, upper_closed


def _positive_clips(family: dict, part: dict, lo: Time, hi: Time, lower_inclusive: bool,
                    graph: _Graph, link: TriangularLink, horizon: Q,
                    time_width: Q, space_width: Q, budget: EventBudget) -> None:
    for patch in graph.sources["G"].get(family["source_segment_index"], []):
        intersection = _intersection(graph, lo, hi, lower_inclusive, patch)
        if intersection is None:
            continue
        lower, upper, lc, uc = intersection
        budget.consume()
        clip = {"kind": "interface_limited", "graph_patch_id": patch["patch_id"],
                "source_eta_domain": {"lower": _record(lower, time_width), "upper": _record(upper, time_width),
                                      "lower_inclusive": lc, "upper_inclusive": uc},
                "interface_endpoints": {"lower": graph.point(lower, patch, time_width, space_width),
                                        "upper": graph.point(upper, patch, time_width, space_width)},
                "parameter_dimension": int(graph.compare(lower, upper) < 0),
                "physical_domain": _physical_domain(link, horizon),
                "tau_upper": "strict_P_inverse_on_existing_graph_patch",
                "tau_upper_inclusive": False}
        part["clips"].append(clip)
    terminal = _Bound(node_id=len(graph.patches))
    source_lo, source_hi = _Bound(lo), _Bound(hi)
    last_patch = graph.patches[-1]
    source_index = family["source_segment_index"]
    if (last_patch["exiting_source_segment_index"] != source_index and lower_inclusive
            and not graph.compare(source_lo, terminal)
            and not graph.compare(_Bound(graph.exiting.segments[source_index].start), terminal)):
        budget.consume()
        terminal_record = _record(terminal, time_width)
        terminal_point = {"kind": "existing_graph_endpoint", "node_id": terminal.node_id}
        part["clips"].append({
            "kind": "interface_limited", "graph_patch_id": last_patch["patch_id"],
            "source_endpoint_trace": "right",
            "source_eta_domain": {"lower": terminal_record, "upper": terminal_record,
                                  "lower_inclusive": True, "upper_inclusive": True},
            "interface_endpoints": {"lower": terminal_point, "upper": terminal_point},
            "parameter_dimension": 0, "physical_domain": _physical_domain(link, horizon),
            "tau_upper": "strict_P_inverse_on_existing_graph_patch", "tau_upper_inclusive": False,
        })
    comparison = graph.compare(source_lo, terminal)
    lower = terminal if comparison <= 0 else source_lo
    lower_closed = lower_inclusive if comparison > 0 else False
    if graph.compare(lower, source_hi) < 0:
        budget.consume()
        part["clips"].append({
            "kind": "horizon_limited", "graph_patch_id": None,
            "source_eta_domain": {"lower": _record(lower, time_width), "upper": _record(source_hi, time_width),
                                  "lower_inclusive": lower_closed, "upper_inclusive": False},
            "interface_endpoints": None, "parameter_dimension": 1,
            "physical_domain": _physical_domain(link, horizon),
            "horizon_node_id": terminal.node_id,
            "tau_upper_affine_coefficients": [str(((link.free_speed_mps + link.backward_speed_mps) * horizon
                                                  - link.length_m) / link.free_speed_mps),
                                               str(-link.backward_speed_mps / link.free_speed_mps), "0"],
            "tau_upper_inclusive": True,
            "positive_D_proof": {"reference_D_zero_at_terminal_node": True,
                                 "strict_eta_above_terminal": True,
                                 "derivative_lower_bound": str(link.backward_speed_mps / link.free_speed_mps
                                                               * (link.capacity - Q(family["demand_veh_per_s"])))},
        })
    if not part["clips"]:
        raise UnclosedReference("positive gradient source interval has no physical graph/horizon coverage")


def _f_family(family: dict, result: dict, entering: Curve, exiting: Curve,
              graph: _Graph, link: TriangularLink, time_width: Q,
              budget: EventBudget) -> None:
    segment = entering.segments[family["source_segment_index"]]
    cuts = _cuts(exiting, segment.start, segment.end, link.backward_time, (link.backward_time,))
    for lo, hi in zip(cuts, cuts[1:]):
        budget.consume()
        if _compare(lo, link.backward_time) < 0:
            gi, supply = None, Polynomial(Q(0), link.jam_density_vehpm * link.backward_speed_mps)
            formula = "k_j*w*tau-F(tau)"
        else:
            gi, g = _at(exiting, affine_time(lo, offset=-link.backward_time))
            supply = g.compose(offset=-link.backward_time) + Polynomial(link.storage)
            formula = "G(tau-T_b)+K-F(tau)"
        gamma = supply - segment.polynomial
        family["parts"].append({"part_id": len(family["parts"]),
                                "source_domain": _domain(lo, hi, time_width),
                                "delayed_G_source_segment_index": gi,
                                "receiving_formula": formula, "gamma_coefficients": gamma.record(),
                                "independent_active_free_band_empty": gamma == Polynomial()})
        if gamma != Polynomial():
            _counterexample(result, family, lo, hi, gamma, "gamma", time_width,
                            "quadratic F source is not wholly on zero receiving margin")
    linked = graph.sources["F"].get(family["source_segment_index"], [])
    previous = segment.start
    for patch in linked:
        budget.consume()
        if patch["location"] != "upstream_boundary":
            raise UnclosedReference("zero-margin quadratic F source links to a non-upstream graph patch")
        endpoints = []
        for endpoint in (patch["start"], patch["end"]):
            anchor = endpoint["parameter_anchor"]
            value = _endpoint(anchor["value"])
            endpoints.append(value if anchor["coordinate"] == "tau" else
                             affine_time(value, offset=link.backward_time))
        if _compare(previous, endpoints[0]):
            raise UnclosedReference("quadratic F source has a gap in upstream graph coverage")
        previous = endpoints[1]
        family["upstream_boundary_patch_ids"].append(patch["patch_id"])
    if not linked or _compare(previous, segment.end):
        raise UnclosedReference("quadratic F source is not fully covered by upstream graph patches")
    family["actual_interior_band_exists"] = False
    family["positive_duration_critical_coedge_exists"] = False
    family["empty_free_band_proof"] = {
        "identity": "P(tau)=Q(tau-T_b)-C*T_f",
        "Q_nondecreasing": True, "origin_Q_derivative_lower_bound": str(link.capacity - Q(family["demand_veh_per_s"])),
        "D_nonnegative_after_origin": True,
    }


def _lambda_polynomial(entering: Curve, g: Polynomial, eta: Time,
                       link: TriangularLink) -> tuple[int, Polynomial]:
    fi, f = _at(entering, affine_time(eta, offset=-link.free_time))
    return fi, f.compose(offset=-link.free_time) - g


def _g_family(family: dict, result: dict, entering: Curve, exiting: Curve,
              graph: _Graph, link: TriangularLink, horizon: Q,
              time_width: Q, space_width: Q, budget: EventBudget) -> None:
    segment = exiting.segments[family["source_segment_index"]]
    if _compare(segment.start, link.free_time) < 0:
        _counterexample(result, family, segment.start, segment.end, segment.polynomial, "G", time_width,
                        "quadratic G source contains positive-duration pre-arrival time")
    initial_cuts = _cuts(entering, segment.start, segment.end, link.free_time)
    pieces = []
    zero_candidates = []
    for initial_lo, initial_hi in zip(initial_cuts, initial_cuts[1:]):
        fi, waiting = _lambda_polynomial(entering, segment.polynomial, initial_lo, link)
        roots = waiting.roots(initial_lo, initial_hi)
        budget.consume(len(roots))
        if waiting != Polynomial():
            zero_candidates.extend(root for root in roots if _compare(root, segment.end) < 0)
        cuts = sorted([initial_lo, initial_hi, *roots], key=cmp_to_key(_compare))
        cuts = [value for index, value in enumerate(cuts) if not index or _compare(cuts[index - 1], value)]
        for lo, hi in zip(cuts, cuts[1:]):
            pieces.append((lo, hi, fi, waiting))
    zero_candidates.sort(key=cmp_to_key(_compare))
    for index, eta in enumerate(zero_candidates):
        budget.consume(0)
        if not index or _compare(zero_candidates[index - 1], eta):
            budget.consume()
            family["zero_length_boundary_parameters"].append(time_record(eta, time_width))
    for lo, hi, fi, waiting in pieces:
        budget.consume()
        witness = _rational_between(lo, hi, time_width, budget)
        direction = waiting.sign_at(witness)
        if direction < 0:
            _counterexample(result, family, lo, hi, waiting, "lambda", time_width,
                            "quadratic G source has a negative waiting quantity")
        positive = direction > 0
        lower_inclusive = waiting.sign_at(lo) > 0 if positive else True
        part = {"part_id": len(family["parts"]),
                "source_domain": _domain(lo, hi, time_width, lower_inclusive),
                "delayed_F_source_segment_index": fi, "lambda_coefficients": waiting.record(),
                "activity": "positive_gradient_band" if positive else "zero_length_boundary_family",
                "clips": []}
        family["parts"].append(part)
        if positive:
            _positive_clips(family, part, lo, hi, lower_inclusive, graph, link, horizon,
                            time_width, space_width, budget)
        elif waiting != Polynomial():
            raise UnclosedReference("root-free zero waiting interval is not a polynomial identity")
    family["actual_interior_band_exists"] = any(part["clips"] for part in family["parts"])


def build_characteristic_bands(
    link: TriangularLink, demand: Q, entering: Curve, exiting: Curve,
    geometry: dict, jumps: dict, horizon: Q, *, max_events: int = 20000,
    max_seconds: float = 60, time_width: Q = Q(1, 10 ** 12),
    space_width: Q = Q(1, 10 ** 9),
) -> dict:
    """Read every original nonconstant-rate source piece, retaining failures."""
    budget = EventBudget(max_events, max_seconds)
    result = {"status": "UNRESOLVED", "error": None,
              "gradient_characteristic_bands_closed": False, "full_source_wave_lineage_closed": False,
              "initial_arrival_line": jumps["initial_arrival_line"],
              "families": [], "counterexamples": [], "counts": {}, "budget": {}}
    try:
        if not (geometry["equality_graph_closed"] and geometry["physical_location_classification_closed"]
                and jumps["finite_jump_contacts_closed"]):
            raise UnclosedReference("gradient bands require the existing complete graph and finite jump relationships")
        graph = _Graph(geometry, jumps, entering, exiting, link, budget)
        for source, curve in (("F", entering), ("G", exiting)):
            for index, segment in enumerate(curve.segments):
                budget.consume(0)
                if not segment.polynomial.c2:
                    continue
                budget.consume()
                rate = segment.polynomial.derivative()
                density = (rate.scale(1 / link.free_speed_mps) if source == "F" else
                           Polynomial(link.jam_density_vehpm) - rate.scale(1 / link.backward_speed_mps))
                family = {"family_id": len(result["families"]), "source": source,
                          "source_segment_index": index, "source_interval": {
                              "start_s": time_record(segment.start, time_width),
                              "end_s": time_record(segment.end, time_width)},
                          "cumulative_coefficients": segment.polynomial.record(), "rate_coefficients": rate.record(),
                          "density_coefficients_in_source_parameter": density.record(),
                          "speed_m_per_s": str(link.free_speed_mps if source == "F" else -link.backward_speed_mps),
                          "kind": "inactive_free_characteristic_family" if source == "F" else
                                  "parallel_congested_characteristic_family",
                          "demand_veh_per_s": str(demand), "parts": [],
                          "upstream_boundary_patch_ids": [], "zero_length_boundary_parameters": [],
                          "actual_interior_band_exists": None}
                result["families"].append(family)
                if source == "F":
                    _f_family(family, result, entering, exiting, graph, link, time_width, budget)
                else:
                    _g_family(family, result, entering, exiting, graph, link, horizon,
                              time_width, space_width, budget)
        result["gradient_characteristic_bands_closed"] = True
        result["status"] = "GRADIENT_CHARACTERISTIC_BANDS_CLOSED_FULL_SOURCE_LINEAGE_PARTIAL"
    except UnclosedReference as error:
        result["error"] = f"{type(error).__name__}: {error}"
    result["counts"] = {
        "F_quadratic_source_families": sum(f["source"] == "F" for f in result["families"]),
        "G_quadratic_source_families": sum(f["source"] == "G" for f in result["families"]),
        "source_parts": sum(len(f["parts"]) for f in result["families"]),
        "interface_limited_clips": sum(c["kind"] == "interface_limited" for f in result["families"]
                                        for p in f["parts"] for c in p.get("clips", [])),
        "horizon_limited_clips": sum(c["kind"] == "horizon_limited" for f in result["families"]
                                      for p in f["parts"] for c in p.get("clips", [])),
        "zero_length_boundary_parameters": sum(len(f["zero_length_boundary_parameters"]) for f in result["families"]),
    }
    result["budget"] = {"analytic_events": budget.events,
                        "elapsed_seconds": monotonic() - budget.started,
                        "maximum_events": max_events, "maximum_seconds": max_seconds,
                        "counted_scope": "quadratic source families, delayed subpieces, lambda roots, clipping records and inverse roots"}
    return result
