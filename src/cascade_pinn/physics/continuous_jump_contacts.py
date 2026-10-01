"""Finite flux-jump contacts on an existing continuous equal-value graph.

This reads supplied exact cumulative boundaries; it does not evolve traffic.
The constant-demand reflection contract makes entering-boundary jumps inactive
as independent free-flow arcs. Congested-side jumps have one upstream contact
arc, ending at the certified equal-value graph or the fixed observation horizon.
"""

from __future__ import annotations

from fractions import Fraction as Q
from time import monotonic

from .continuous_signal_link import (
    Curve, EventBudget, Polynomial, Time, TriangularLink, UnclosedReference,
    affine_time, isolate, time_record,
)
from .continuous_interface_geometry import (
    _Meeting, _Pair, _compare, _endpoint, _time_compare, _value, bisect_source,
)


def _polynomial(coefficients: list[str]) -> Polynomial:
    return Polynomial(*(Q(c) for c in coefficients))


def _inside(point: Time, start: Time, end: Time) -> bool:
    return _compare(start, point) <= 0 <= _compare(end, point)


def _at(curve: Curve, point: Time) -> Polynomial:
    return curve.segments[bisect_source(curve, point)].polynomial


def _pair(patch: dict, entering: Curve, exiting: Curve) -> _Pair:
    fi, gi = patch["entering_source_segment_index"], patch["exiting_source_segment_index"]
    return _Pair(fi, gi, entering.segments[fi], exiting.segments[gi],
                 _polynomial(patch["P_coefficients"]), _polynomial(patch["Q_coefficients"]))


def _meeting(endpoint: dict, pair: _Pair) -> _Meeting:
    anchor = endpoint["parameter_anchor"]
    return _Meeting(endpoint["cause"], _endpoint(endpoint["fixed_value"]),
                    anchor["coordinate"], _endpoint(anchor["value"]), pair)


def _node_location(endpoint: dict, pair: _Pair, link: TriangularLink) -> str:
    """Recognize exact physical-boundary equality, not box proximity."""
    if endpoint["cause"] == "fixed_space":
        position = _endpoint(endpoint["fixed_value"])
        if not _compare(position, Q(0)):
            return "upstream_boundary"
        if not _compare(position, link.length_m):
            return "downstream_boundary"
    anchor = endpoint["parameter_anchor"]
    value = _endpoint(anchor["value"])
    offset = link.capacity * link.free_time
    for location, shift in (("upstream_boundary", link.backward_time),
                            ("downstream_boundary", -link.free_time)):
        if anchor["coordinate"] == "eta":
            tau = affine_time(value, offset=shift)
            equation = pair.q - pair.p.compose(offset=shift) - Polynomial(offset)
            admissible = _inside(tau, pair.f_segment.start, pair.f_segment.end)
        else:
            eta = affine_time(value, offset=-shift)
            equation = pair.q.compose(offset=-shift) - pair.p - Polynomial(offset)
            admissible = _inside(eta, pair.g_segment.start, pair.g_segment.end)
        if admissible and not equation.sign_at(value):
            return location
    return "interior"


def _transition(location: str, left: dict | None, right: dict | None) -> str:
    if left is None:
        return "initial_arrival_join"
    if right is None:
        return "horizon_join"
    if location == "interior":
        return "interior_join"
    before, after = left["location"], right["location"]
    if before == after == "interior":
        return "isolated_boundary_touch"
    if before == location and after == "interior":
        return "boundary_generation"
    if before == "interior" and after == location:
        return "boundary_absorption"
    if before == after == location:
        return "persistent_boundary_contact"
    raise UnclosedReference("boundary node has incompatible adjacent open-patch locations")


def _nodes(result: dict, patches: list[dict], entering: Curve, exiting: Curve,
           link: TriangularLink, budget: EventBudget) -> list[_Pair]:
    pairs = []
    for index in range(len(patches) + 1):
        budget.consume()
        left = patches[index - 1] if index else None
        right = patches[index] if index < len(patches) else None
        owner = left if left is not None else right
        endpoint = left["end"] if left is not None else right["start"]
        pair = _pair(owner, entering, exiting)
        location = _node_location(endpoint, pair, link)
        result["boundary_nodes"].append({
            "node_id": index, "left_patch_id": None if left is None else left["patch_id"],
            "right_patch_id": None if right is None else right["patch_id"],
            "source_patch_id": owner["patch_id"], "endpoint": endpoint,
            "location": location, "transition_kind": _transition(location, left, right),
        })
        pairs.append(pair)
    return pairs


def _eta_comparison(point: Time, node: dict, pair: _Pair, link: TriangularLink) -> int:
    anchor = node["endpoint"]["parameter_anchor"]
    value = _endpoint(anchor["value"])
    if anchor["coordinate"] == "eta":
        return _compare(point, value)
    if _compare(point, pair.g_segment.start) < 0:
        return -1
    if _compare(point, pair.g_segment.end) > 0:
        return 1
    level = affine_time(_value(pair.p, value), offset=link.capacity * link.free_time)
    return _compare(_value(pair.q, point), level)


def _eta_node(point: Time, nodes: list[dict], pairs: list[_Pair],
              link: TriangularLink, budget: EventBudget) -> int | None:
    lo, hi = 0, len(nodes)
    while lo < hi:
        budget.consume(0)
        middle = (lo + hi) // 2
        comparison = _eta_comparison(point, nodes[middle], pairs[middle], link)
        if not comparison:
            return middle
        if comparison < 0:
            hi = middle
        else:
            lo = middle + 1
    return None


def _source_knots(result: dict, entering: Curve, exiting: Curve, width: Q,
                  budget: EventBudget) -> None:
    for name, curve in (("F", entering), ("G", exiting)):
        for index, (left, right) in enumerate(zip(curve.segments, curve.segments[1:]), 1):
            budget.consume()
            cut = right.start
            left_rate, right_rate = left.polynomial.derivative(), right.polynomial.derivative()
            jump = right_rate - left_rate
            sign = jump.sign_at(cut)
            result["source_knots"].append({
                "source": name, "cut_index": index,
                "left_source_segment_index": index - 1, "right_source_segment_index": index,
                "time_s": time_record(cut, width),
                "kind": ("density_rate_jump" if sign else
                         "unchanged_rate_cut" if jump == Polynomial() else "gradient_only_knot"),
                "left_rate_coefficients": left_rate.record(), "right_rate_coefficients": right_rate.record(),
                "jump_sign": sign, "jump_value": time_record(_value(jump, cut), width),
            })


def _counterexample(result: dict, source: str, index: int, cut: Time,
                    quantity: str, value: Time, width: Q, reason: str) -> None:
    result["counterexamples"].append({
        "source": source, "source_cut_index": index,
        "source_time_s": time_record(cut, width), quantity: time_record(value, width),
        "reason": reason,
    })
    raise UnclosedReference(reason)


def _g_contact(knot: dict, result: dict, demand: Q, entering: Curve, exiting: Curve,
               nodes: list[dict], pairs: list[_Pair], link: TriangularLink,
               horizon: Q, time_width: Q, space_width: Q, budget: EventBudget) -> None:
    budget.consume()
    c, index = _endpoint(knot["time_s"]), knot["cut_index"]
    arrival = (Polynomial() if _compare(c, link.free_time) < 0 else
               _at(entering, affine_time(c, offset=-link.free_time)).compose(offset=-link.free_time))
    lambda_polynomial = arrival - exiting.segments[index].polynomial
    queue = _value(lambda_polynomial, c)
    if _compare(queue, Q(0)) < 0:
        _counterexample(result, "G", index, c, "lambda_vehicles", queue,
                        time_width, "G jump has a negative downstream waiting quantity")
    row = {
        "source_cut_index": index, "source_time_s": time_record(c, time_width),
        "lambda_vehicles": time_record(queue, time_width),
        "kind": "zero_length_boundary_candidate", "positive_duration_internal_arc": False,
        "curve": None, "spatial_traces": None,
        "start": {"time_s": time_record(c, time_width), "space_m": time_record(link.length_m, space_width)},
        "end": {"cause": "zero_length", "interface_node_id": None, "geometry_endpoint": None,
                "isolating_box": {"time_s": list(map(str, isolate(c, time_width))),
                                  "space_m": [str(link.length_m)] * 2},
                "coincides_horizon": False},
        "time_domain": {"start_inclusive": False, "end_inclusive": False},
        "active_condition": None,
    }
    if not _compare(queue, Q(0)):
        result["G_contacts"].append(row)
        return
    row["kind"], row["positive_duration_internal_arc"] = "active_internal_contact_arc", True
    w, v, capacity = link.backward_speed_mps, link.free_speed_mps, link.capacity
    row["curve"] = {"retarded_coordinate": "eta", "retarded_value": time_record(c, time_width),
                    "x_of_t": {"intercept_m": time_record(affine_time(c, w, w * link.backward_time), space_width),
                               "slope_m_per_s": str(-w)}}
    left_rate, right_rate = (_polynomial(knot[key]) for key in
                             ("left_rate_coefficients", "right_rate_coefficients"))
    row["spatial_traces"] = {
        "left_flux_veh_per_s": time_record(_value(left_rate, c), time_width),
        "right_flux_veh_per_s": time_record(_value(right_rate, c), time_width),
        "left_density_veh_per_m": time_record(_value(Polynomial(link.jam_density_vehpm) - left_rate.scale(1 / w), c), time_width),
        "right_density_veh_per_m": time_record(_value(Polynomial(link.jam_density_vehpm) - right_rate.scale(1 / w), c), time_width),
        "speed_m_per_s": str(-w),
    }
    row["active_condition"] = {"D_relation": "Q(c)-P(tau)-C*T_f>0",
                               "strict_P_monotonicity": str(capacity - demand),
                               "physical_open_space": ["0", str(link.length_m)]}
    node_index = _eta_node(c, nodes, pairs, link, budget)
    if node_index is not None:
        node, pair = nodes[node_index], pairs[node_index]
        meeting = _meeting(node["endpoint"], pair)
        coincides_horizon = not _time_compare(meeting, horizon, link)
        cause = "upstream_boundary" if node["location"] == "upstream_boundary" else "interface_meeting"
        row["end"] = {"cause": cause, "interface_node_id": node_index,
                      "geometry_endpoint": node["endpoint"],
                      "isolating_box": {key: node["endpoint"]["isolating_box"][key]
                                        for key in ("time_s", "space_m")},
                      "coincides_horizon": coincides_horizon}
    else:
        if _compare(affine_time(c, offset=link.backward_time), horizon) <= 0:
            _counterexample(result, "G", index, c, "lambda_vehicles", queue, time_width,
                            "positive G contact has no graph meeting before the upstream boundary")
        position = affine_time(c, w, w * (link.backward_time - horizon))
        tau = affine_time(c, -w / v, (1 + w / v) * horizon - w / v * link.backward_time)
        f = _at(entering, tau)
        q = Polynomial(Q(0), capacity) - exiting.segments[index].polynomial
        p = Polynomial(Q(0), capacity) - f
        d_horizon = _value(q - p.compose(-w / v, (1 + w / v) * horizon - w / v * link.backward_time)
                           - Polynomial(capacity * link.free_time), c)
        terminal_comparison = _eta_comparison(c, nodes[-1], pairs[-1], link)
        if _compare(d_horizon, Q(0)) <= 0 or terminal_comparison <= 0:
            _counterexample(result, "G", index, c, "horizon_D", d_horizon, time_width,
                            "missing G meeting is not a strictly active horizon truncation")
        row["end"] = {"cause": "horizon", "interface_node_id": None, "geometry_endpoint": None,
                      "isolating_box": {"time_s": [str(horizon)] * 2,
                                        "space_m": list(map(str, isolate(position, space_width)))},
                      "coincides_horizon": True, "horizon_D_positive": True,
                      "graph_terminal_eta_below_source": True,
                      "horizon_D": time_record(d_horizon, time_width)}
        row["time_domain"]["end_inclusive"] = True
    result["G_contacts"].append(row)


def _f_contact(knot: dict, result: dict, entering: Curve, exiting: Curve,
               patches: list[dict], link: TriangularLink, time_width: Q,
               budget: EventBudget) -> None:
    budget.consume()
    a, index = _endpoint(knot["time_s"]), knot["cut_index"]
    early = _compare(a, link.backward_time) < 0
    supply = (Polynomial(Q(0), link.jam_density_vehpm * link.backward_speed_mps) if early else
              _at(exiting, affine_time(a, offset=-link.backward_time)).compose(offset=-link.backward_time)
              + Polynomial(link.storage))
    gamma = _value(supply - entering.segments[index].polynomial, a)
    if _compare(gamma, Q(0)):
        _counterexample(result, "F", index, a, "gamma_vehicles", gamma, time_width,
                        "F flux jump does not occur on zero receiving margin under the constant-demand reflection contract")
    if early:
        _counterexample(result, "F", index, a, "gamma_vehicles", gamma, time_width,
                        "early F flux jump is outside the supported delayed receiving-contact relation")
    coedges = []
    for patch in patches:
        budget.consume(0)
        if not patch["Q_plateau"]:
            continue
        interval = patch["entering_source_interval"]
        if not _inside(a, _endpoint(interval["start_s"]), _endpoint(interval["end_s"])):
            continue
        p, q = _polynomial(patch["P_coefficients"]), _polynomial(patch["Q_coefficients"])
        if not (p - Polynomial(q.c0 - link.capacity * link.free_time)).sign_at(a):
            budget.consume()
            coedges.append(patch["patch_id"])
    result["F_contacts"].append({
        "source_cut_index": index, "source_time_s": time_record(a, time_width),
        "gamma_vehicles": time_record(gamma, time_width),
        "receiving_formula": "G(a-T_b)+K-F(a)",
        "independent_active_free_arc_empty": True,
        "origin_eta_s": time_record(affine_time(a, offset=-link.backward_time), time_width),
        "critical_coedge_patch_ids": coedges,
        "proof": {"identity": "P(a)=Q(a-T_b)-C*T_f",
                  "Q_nondecreasing": True, "domain": "eta>=a-T_b; D>=0"},
    })


def build_jump_contact_lineage(
    link: TriangularLink, demand: Q, entering: Curve, exiting: Curve,
    geometry: dict, horizon: Q, *, max_events: int = 20000, max_seconds: float = 60,
    time_width: Q = Q(1, 10 ** 12), space_width: Q = Q(1, 10 ** 9),
) -> dict:
    """Read finite rate-jump arcs and all graph-node boundary transitions."""
    budget = EventBudget(max_events, max_seconds)
    result = {"status": "UNRESOLVED", "error": None,
              "finite_jump_contacts_closed": False, "full_source_wave_lineage_closed": False,
              "initial_arrival_line": geometry["initial_arrival_line"],
              "constant_demand_veh_per_s": str(demand),
              "source_knots": [], "G_contacts": [], "F_contacts": [],
              "boundary_nodes": [], "counterexamples": [], "budget": {}}
    try:
        if not geometry["equality_graph_closed"] or not geometry["physical_location_classification_closed"]:
            raise UnclosedReference("finite contacts require the previously certified complete equality graph")
        if not Q(0) < demand < link.capacity:
            raise UnclosedReference("constant demand must be strictly between zero and road-link capacity")
        patches = geometry["patches"]
        _source_knots(result, entering, exiting, time_width, budget)
        pairs = _nodes(result, patches, entering, exiting, link, budget)
        for knot in result["source_knots"]:
            budget.consume(0)
            if knot["kind"] != "density_rate_jump":
                continue
            if knot["source"] == "F":
                _f_contact(knot, result, entering, exiting, patches, link, time_width, budget)
            else:
                _g_contact(knot, result, demand, entering, exiting, result["boundary_nodes"], pairs,
                           link, horizon, time_width, space_width, budget)
        result["finite_jump_contacts_closed"] = True
        result["status"] = "FINITE_JUMP_CONTACTS_CLOSED_FULL_SOURCE_LINEAGE_PARTIAL"
    except UnclosedReference as error:
        result["error"] = f"{type(error).__name__}: {error}"
    result["budget"] = {"analytic_events": budget.events,
                        "elapsed_seconds": monotonic() - budget.started,
                        "maximum_events": max_events, "maximum_seconds": max_seconds,
                        "counted_scope": "source cuts, graph nodes, genuine contacts and critical coedge references"}
    return result
