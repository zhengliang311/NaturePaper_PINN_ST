#!/usr/bin/env python3
"""Independently certify an existing implicit interface graph, without a solver.

Source polynomials, monotone inverse brackets and complete patch adjacency are
checked algebraically. An interior point only selects a sign after all possible
boundary roots have been excluded; it does not establish graph coverage.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

from analyze_t1_continuous_boundary_evidence import (
    Curve, Endpoint, Q, Readout, ZERO, compose, derivative, minus, nonnegative,
    polynomial_sign, sign,
)


def polynomial(rows):
    value = tuple(Q(x) for x in rows)
    if len(value) != 3:
        raise ValueError("expected three global rational polynomial coefficients")
    return value


def value_at(p, x):
    """Evaluate a rational quadratic as a single exact quadratic algebraic value."""
    a = p[0] + p[1] * x.centre + p[2] * (x.centre ** 2 + x.radicand)
    b = x.side * (p[1] + 2 * p[2] * x.centre)
    return Endpoint(a, b * b * x.radicand, sign(b)) if b and x.radicand else Endpoint.rational(a)


def roots(p):
    if not p[2]:
        return [Endpoint.rational(-p[0] / p[1])] if p[1] else []
    centre = -p[1] / (2 * p[2])
    radicand = centre * centre - p[0] / p[2]
    if radicand < 0:
        return []
    if not radicand:
        return [Endpoint.rational(centre)]
    return [Endpoint(centre, radicand, -1), Endpoint(centre, radicand, 1)]


class GeometryReadout(Readout):
    def __init__(self, seconds=60):
        super().__init__()
        self.seconds = seconds
        self.patch_count = 0
        self.endpoint_count = 0

    def time(self):
        if monotonic() - self.started > self.seconds:
            raise RuntimeError("independent geometry readout exceeded its registered wall budget")

    def require(self, name, condition, detail=""):
        super().require(name, condition, detail)
        if not condition:
            raise ValueError(f"{name}: {detail}")

    need = require


@dataclass
class Point:
    """One exact anchor and a certified, monotone inverse on an original piece."""

    anchor_coordinate: str
    anchor: Endpoint
    known: dict
    inverse_coordinate: str | None
    inverse_polynomial: tuple | None
    inverse_target: Endpoint | None
    inverse_domain: tuple | None
    boxes: dict
    p: tuple
    q: tuple
    length: Q
    v: Q
    w: Q
    verifier: GeometryReadout

    def compare(self, coordinate, other):
        if coordinate in self.known:
            return self.known[coordinate].compare(other)
        lo, hi = self.inverse_domain
        if other < lo:
            return 1
        if other > hi:
            return -1
        return self.inverse_target.compare(value_at(self.inverse_polynomial, other))

    def compare_point(self, other, coordinate):
        if coordinate in other.known:
            return self.compare(coordinate, other.known[coordinate])
        if coordinate in self.known:
            return -other.compare(coordinate, self.known[coordinate])
        if self.inverse_polynomial == other.inverse_polynomial:
            return self.inverse_target.compare(other.inverse_target)
        raise ValueError("adjacent inverse coordinates lack a shared exact anchor")

    def time_compare(self, time):
        time = Q(time)
        if "eta" in self.known:
            target = self.known["eta"].scaled(-self.w / self.v,
                ((self.v + self.w) * time - self.length) / self.v)
            return self.compare("tau", target)
        target = self.known["tau"].scaled(-self.v / self.w,
            ((self.v + self.w) * time - self.length) / self.w)
        return self.compare("eta", target)

    def space_compare(self, space):
        offset = Q(space) * (1 / self.v + 1 / self.w) - self.length / self.w
        if "eta" in self.known:
            return -self.compare("tau", self.known["eta"].shifted(-offset))
        return self.compare("eta", self.known["tau"].shifted(offset))

    def location(self):
        if self.space_compare(0) == 0:
            return "upstream_boundary"
        if self.space_compare(self.length) == 0:
            return "downstream_boundary"
        if self.space_compare(0) > 0 and self.space_compare(self.length) < 0:
            return "interior"
        return "outside_physical_road"

    def bounds(self, coordinate, width):
        if coordinate in self.known:
            bits = 32
            while True:
                self.verifier.time()
                lo, hi = self.known[coordinate].bounds(bits)
                if hi - lo <= width:
                    return lo, hi
                bits *= 2
        lo, hi = self.boxes[coordinate]
        while hi - lo > width:
            self.verifier.time()
            mid = (lo + hi) / 2
            comparison = self.compare(coordinate, Endpoint.rational(mid))
            if comparison == 0:
                return mid, mid
            if comparison > 0:
                lo = mid
            else:
                hi = mid
        return lo, hi


def parse_point(row, p, q, f_domain, g_domain, fi, gi, link, widths, verifier):
    length, v, w, capacity = link
    time_width, position_width = widths
    verifier.endpoint_count += 1
    anchor_row = row["parameter_anchor"]
    coordinate = anchor_row["coordinate"]
    verifier.need("endpoint_anchor_coordinate", coordinate in ("tau", "eta"))
    anchor = verifier.endpoint(anchor_row["value"], time_width)
    fixed = verifier.endpoint(row["fixed_value"], time_width)
    cause = row["cause"]
    known = {coordinate: anchor}
    if cause in ("fixed_tau", "fixed_eta"):
        verifier.need("endpoint_source_anchor", coordinate == cause.removeprefix("fixed_") and fixed == anchor)
    elif cause == "fixed_time":
        verifier.need("endpoint_time_anchor", coordinate == "eta" and not fixed.radicand)
        known["tau"] = anchor.scaled(-w / v, ((v + w) * fixed.centre - length) / v)
    elif cause == "fixed_space":
        verifier.need("endpoint_space_anchor", coordinate == "eta" and not fixed.radicand)
        known["tau"] = anchor.shifted(length / w - fixed.centre * (1 / v + 1 / w))
    else:
        raise ValueError("endpoint cause does not determine an exact point")
    verifier.need("endpoint_polynomial_source_binding", polynomial(row["P_coefficients"]) == p
                  and polynomial(row["Q_coefficients"]) == q)
    inverse_coordinate = None
    inverse_polynomial = inverse_target = inverse_domain = None
    if "tau" not in known:
        inverse_coordinate, inverse_polynomial, inverse_domain = "tau", p, f_domain
        inverse_target = value_at(q, anchor).shifted(-capacity * length / v)
        expected_inverse_source = fi
    elif "eta" not in known:
        verifier.need("plateau_endpoint_has_eta_anchor", derivative(q) != ZERO)
        inverse_coordinate, inverse_polynomial, inverse_domain = "eta", q, g_domain
        inverse_target = value_at(p, anchor).shifted(capacity * length / v)
        expected_inverse_source = gi
    else:
        expected_inverse_source = fi
        verifier.need("endpoint_exact_equal_branch_equation",
            value_at(q, known["eta"]) == value_at(p, known["tau"]).shifted(capacity * length / v))
    verifier.need("endpoint_inverse_source_binding", row["inverse_source_segment_index"] == expected_inverse_source)
    boxes = {key: tuple(Q(x) for x in row["isolating_box"][field]) for key, field in
             {"tau": "tau_s", "eta": "eta_s", "time": "time_s", "space": "space_m"}.items()}
    verifier.need("endpoint_box_order", all(len(b) == 2 and b[0] <= b[1] for b in boxes.values()))
    point = Point(coordinate, anchor, known, inverse_coordinate, inverse_polynomial,
                  inverse_target, inverse_domain, boxes, p, q, length, v, w, verifier)
    for key, domain in (("tau", f_domain), ("eta", g_domain)):
        verifier.need("endpoint_original_source_domain", point.compare(key, domain[0]) >= 0
                      and point.compare(key, domain[1]) <= 0)
        lo, hi = boxes[key]
        verifier.need("endpoint_retarded_coordinate_bracket",
                      point.compare(key, Endpoint.rational(lo)) >= 0
                      and point.compare(key, Endpoint.rational(hi)) <= 0)
    for key, compare, width in (("time", point.time_compare, time_width),
                                ("space", point.space_compare, position_width)):
        lo, hi = boxes[key]
        verifier.need("endpoint_space_time_enclosure", hi - lo <= width
                      and compare(lo) >= 0 and compare(hi) <= 0)
    return point


def same_point(a, b, verifier):
    verifier.need("patch_shared_exact_anchor", a.anchor_coordinate == b.anchor_coordinate and a.anchor == b.anchor)
    coordinate = "eta" if a.anchor_coordinate == "tau" else "tau"
    if coordinate in a.known and coordinate in b.known:
        verifier.need("patch_exact_endpoint_adjacency", a.known[coordinate] == b.known[coordinate])
        return
    if a.anchor_coordinate == "eta":
        # Global P is strictly increasing; the same eta and continuous sources
        # select the same tau even when its algebraic degree exceeds two.
        return
    if a.inverse_domain == b.inverse_domain and a.inverse_polynomial == b.inverse_polynomial:
        verifier.need("patch_exact_endpoint_adjacency", a.inverse_target == b.inverse_target)
        return
    # A shared tau cannot identify two different ends of a Q plateau. At a
    # genuine common source cut the eta coordinate must be that exact cut.
    joint = a.inverse_domain[1]
    verifier.need("patch_exact_endpoint_adjacency", joint == b.inverse_domain[0]
                  and a.compare("eta", joint) == 0 and b.compare("eta", joint) == 0)


def rational_eta_between(a, b, verifier):
    width = Q(1)
    while True:
        verifier.time()
        left, right = a.bounds("eta", width)[1], b.bounds("eta", width)[0]
        if left < right:
            return (left + right) / 2
        width /= 4


def exact_interior_tau(p, q, eta, f_domain, capacity, tf):
    target = value_at(q, Endpoint.rational(eta)).centre - capacity * tf
    candidates = [x for x in roots(minus(p, (target, Q(0), Q(0)))) if f_domain[0] <= x <= f_domain[1]]
    if len(candidates) != 1:
        raise ValueError("strict P inverse does not have exactly one original-domain root")
    return candidates[0]


def whole_patch_location(start, end, p, q, f_domain, g_domain, link, verifier):
    length, v, w, capacity = link
    boundary_identities = []
    for space in (Q(0), length):
        offset = space * (1 / v + 1 / w) - length / w
        equation = minus(minus(compose(q, offset=offset), p), (capacity * length / v, Q(0), Q(0)))
        if equation == ZERO:
            boundary_identities.append(space)
            continue
        for tau in roots(equation):
            eta = tau.shifted(offset)
            if not (f_domain[0] <= tau <= f_domain[1] and g_domain[0] <= eta <= g_domain[1]):
                continue
            verifier.need("physical_boundary_root_split", not
                (start.compare("eta", eta) < 0 and end.compare("eta", eta) > 0),
                "a patch open interval contains an unpartitioned x=0 or x=L point")
    if boundary_identities:
        verifier.need("unique_boundary_coedge", len(boundary_identities) == 1)
        space = boundary_identities[0]
        verifier.need("boundary_coedge_endpoint_binding", start.space_compare(space) == 0 and end.space_compare(space) == 0)
        return "upstream_boundary" if not space else "downstream_boundary"
    eta = rational_eta_between(start, end, verifier)
    tau = exact_interior_tau(p, q, eta, f_domain, capacity, length / v)
    delta = Endpoint.rational(eta).shifted(length / w)
    if tau == delta:
        return "upstream_boundary"
    if tau == delta.shifted(-length * (1 / v + 1 / w)):
        return "downstream_boundary"
    inside = tau < delta and tau > delta.shifted(-length * (1 / v + 1 / w))
    verifier.need("whole_patch_physical_space_domain", inside)
    return "interior"


def source_cut_counts(curve):
    counts = {"source_flux_jump_candidates": 0, "flux_continuous_gradient_cuts": 0,
              "unchanged_rate_cuts": 0}
    for left, right in zip(curve.pieces, curve.pieces[1:]):
        difference = minus(derivative(right[2]), derivative(left[2]))
        if polynomial_sign(difference, right[0]):
            counts["source_flux_jump_candidates"] += 1
        elif difference != ZERO:
            counts["flux_continuous_gradient_cuts"] += 1
        else:
            counts["unchanged_rate_cuts"] += 1
    return counts


def analyse_arm(graph, evidence, base, config, verifier):
    qtime = Endpoint.rational
    lengths = base["link"]
    length, v, w, kj = (Q(lengths[k]) for k in
        ("length_m", "free_flow_speed_m_per_s", "backward_wave_speed_m_per_s", "jam_density_veh_per_m"))
    capacity = kj / (1 / v + 1 / w)
    demand, tf, horizon = capacity * Q(base["demand_capacity_fraction"]), length / v, Q(base["horizon_seconds"])
    widths = (Q(config["representation"]["maximum_time_enclosure_width_seconds"]),
              Q(config["representation"]["maximum_position_enclosure_width_m"]))
    link = length, v, w, capacity
    f = Curve(evidence["entering_segments"], verifier, widths[0], qtime(horizon))
    g = Curve(evidence["exiting_segments"], verifier, widths[0], qtime(horizon))
    verifier.need("zero_initial_source_curves", polynomial_sign(f.at(qtime(0)), qtime(0)) == 0
                  and polynomial_sign(g.at(qtime(0)), qtime(0)) == 0)
    for curve, maximum in ((f, demand), (g, capacity)):
        for lo, hi, poly in curve.pieces:
            verifier.time()
            rate = derivative(poly)
            verifier.need("global_source_monotonicity_for_graph",
                          nonnegative(rate, lo, hi) and nonnegative(minus((maximum, Q(0), Q(0)), rate), lo, hi))
    verifier.need("strict_spatial_uniqueness_bound", 0 < demand < capacity and
                  kj - demand / v - capacity / w == (capacity - demand) / v > 0)
    for lo, hi, poly in g.pieces:
        if lo < qtime(tf):
            verifier.need("early_exit_initial_empty_causality", poly == ZERO)
    arrival = graph["initial_arrival_line"]
    verifier.need("initial_free_flow_arrival_line", list(map(Q, arrival["t_domain"])) == [Q(0), tf]
                  and list(map(Q, arrival["x_of_t_coefficients"])) == [Q(0), v])
    verifier.need("initial_arrival_nonzero_free_trace", polynomial_sign(derivative(f.at(qtime(0))), qtime(0)) > 0)
    verifier.need("recorded_equality_graph_completed", graph["equality_graph_closed"] is True)
    patches = graph["patches"]
    verifier.need("nonempty_complete_patch_chain", bool(patches))
    verifier.need("registered_patch_budget", len(patches) <= config["budget"]["maximum_segments_and_root_events_per_arm"])
    previous, locations, kinds, endpoint_locations = None, {}, {}, {}
    first, last = None, None
    previous_indices = None
    for index, row in enumerate(patches):
        verifier.time()
        verifier.patch_count += 1
        fi, gi = row["entering_source_segment_index"], row["exiting_source_segment_index"]
        flo, fhi, fp = f.pieces[fi]
        glo, ghi, gp = g.pieces[gi]
        p, q = minus((Q(0), capacity, Q(0)), fp), minus((Q(0), capacity, Q(0)), gp)
        verifier.need("patch_source_polynomial_binding", polynomial(row["P_coefficients"]) == p
                      and polynomial(row["Q_coefficients"]) == q)
        for original, lo, hi in ((row["entering_source_interval"], flo, fhi),
                                 (row["exiting_source_interval"], glo, ghi)):
            verifier.need("patch_original_retarded_domain_binding",
                verifier.endpoint(original["start_s"], widths[0]) == lo
                and verifier.endpoint(original["end_s"], widths[0]) == hi)
        verifier.need("patch_equal_branch_constant", Q(row["equality"]["Q_eta_minus_P_tau_equals"]) == capacity * tf)
        domain = row["domain"]
        verifier.need("patch_registered_physical_domain", list(map(Q, domain["time_window"])) == [tf, horizon]
                      and list(map(Q, domain["space_window"])) == [Q(0), length]
                      and domain["causal_tau_eta_nonnegative"] is True
                      and domain["source_intervals_half_open_with_endpoint_traces"] is True
                      and domain["eta_lower_inclusive"] is True
                      and domain["eta_upper_inclusive"] is (index == len(patches) - 1))
        start, end = (parse_point(row[key], p, q, (flo, fhi), (glo, ghi), fi, gi,
                                 link, widths, verifier) for key in ("start", "end"))
        verifier.need("patch_monotone_nonempty_parameter_interval",
                      start.compare_point(end, "eta") < 0 and start.compare_point(end, "tau") <= 0)
        for point in (start, end):
            verifier.need("patch_endpoint_causal_domain", point.compare("tau", qtime(0)) >= 0
                          and point.compare("eta", qtime(0)) >= 0)
            verifier.need("patch_endpoint_time_domain", point.time_compare(tf) >= 0 and point.time_compare(horizon) <= 0)
            verifier.need("patch_endpoint_road_domain", point.space_compare(0) >= 0 and point.space_compare(length) <= 0)
        if previous is not None:
            same_point(previous, start, verifier)
            verifier.need("monotone_original_source_segment_chain", fi >= previous_indices[0] and gi >= previous_indices[1])
        else:
            first = start
            verifier.need("initial_arrival_interface_exact_join", start.time_compare(tf) == 0
                          and start.space_compare(length) == 0 and start.compare("tau", qtime(0)) == 0
                          and start.compare("eta", qtime(tf)) == 0)
        location = whole_patch_location(start, end, p, q, (flo, fhi), (glo, ghi), link, verifier)
        # A constant tau lying on an F cut needs the right temporal derivative.
        eta = rational_eta_between(start, end, verifier)
        tau = exact_interior_tau(p, q, eta, (flo, fhi), capacity, tf)
        verifier.need("canonical_right_source_trace", f.at(tau) == fp and g.at(qtime(eta)) == gp)
        kind = (location + "_contact" if location != "interior" else
                "free_critical_contact" if derivative(q) == ZERO else "free_congested_queue_front")
        verifier.need("whole_patch_physical_location_label", row["location"] == location)
        verifier.need("whole_patch_physical_interface_kind", row["interface_kind"] == kind)
        locations[location] = locations.get(location, 0) + 1
        kinds[kind] = kinds.get(kind, 0) + 1
        end_location = start.location()
        endpoint_locations[end_location] = endpoint_locations.get(end_location, 0) + 1
        previous, last, previous_indices = end, end, (fi, gi)
    verifier.need("full_registered_time_graph_coverage", last.time_compare(horizon) == 0)
    endpoint_locations[last.location()] = endpoint_locations.get(last.location(), 0) + 1
    verifier.need("physical_classification_completion_claim", graph["physical_location_classification_closed"] is True)
    return {"equality_graph_independently_verified": True,
            "physical_location_classification_independently_verified": True,
            "early_causal_domain_and_initial_arrival_join_verified": True,
            "patch_count": len(patches), "patch_open_interval_location_counts": locations,
            "patch_open_interval_kind_counts": kinds, "unique_patch_endpoint_location_counts": endpoint_locations,
            "spatial_derivative_lower_bound_veh_per_m": str((capacity - demand) / v),
            "source_cut_types": {"F": source_cut_counts(f), "G": source_cut_counts(g)},
            "source_flux_jump_candidates_are_active_physical_waves": False,
            "full_source_contact_wave_lineage_independently_verified": False,
            "recorded_source_wave_lineage_closed": graph["full_source_wave_lineage_closed"],
            "geometry_status": "COMPLETE_EQUALITY_GRAPH_AND_PHYSICAL_CLASSES_SOURCE_WAVE_LINEAGE_PARTIAL"}


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"))
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("graph", "evidence", "config", "output", "summary"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("real traffic geometry readout is server-only")
    if args.output.exists() or args.summary.exists():
        raise FileExistsError("preserve the existing independent geometry readout")
    import resource
    import signal
    verifier, arms, error = GeometryReadout(), {}, None
    def timed_out(_signal, _frame):
        if monotonic() - verifier.started > 60:
            raise RuntimeError("independent geometry readout exceeded 60 seconds")
        if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 512 * 1024:
            raise RuntimeError("independent geometry readout exceeded 512 MiB peak RSS")
    signal.signal(signal.SIGALRM, timed_out)
    signal.setitimer(signal.ITIMER_REAL, 0.25, 0.25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        base = json.loads(Path(config["base_design_path"]).read_text(encoding="utf-8"))
        graph = json.loads(args.graph.read_text(encoding="utf-8"))
        evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
        verifier.need("registered_geometry_scope", graph["scope"] == config["scope"] ==
                      "T1_EXISTING_BOUNDARY_CONTINUOUS_GEOMETRY_DEVELOPMENT_ONLY")
        verifier.need("registered_two_arm_sources", list(graph["arms"]) == list(evidence["arms"]) ==
                      config["arms"] == ["NO_EVENT", "EVENT_RECOVERY"]
                      and evidence["scope"] == base["scope"])
        verifier.need("registered_readout_budget", config["budget"]["maximum_independent_readout_wall_seconds"] == 60
                      and config["budget"]["maximum_peak_rss_mib"] == 512 and config["budget"]["threads"] == 1)
        for arm_id in config["arms"]:
            arms[arm_id] = analyse_arm(graph["arms"][arm_id], evidence["arms"][arm_id], base, config, verifier)
    except (ValueError, KeyError, IndexError, RuntimeError, MemoryError, OSError) as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    passed = error is None and all(verifier.checks.values()) and set(arms) == {"NO_EVENT", "EVENT_RECOVERY"}
    result = {"scope": "INDEPENDENT_EXISTING_BOUNDARY_CONTINUOUS_GEOMETRY_READOUT_NOT_TRAFFIC_EVOLUTION",
        "all_equality_graph_and_physical_class_checks_passed": passed,
        "full_source_contact_wave_lineage_independently_verified": False,
        "geometry_status": "COMPLETE_EQUALITY_GRAPH_SOURCE_WAVE_LINEAGE_PARTIAL" if passed else "FAILED_OR_PARTIAL_EQUALITY_GRAPH",
        "input_source": {"graph_path": str(args.graph), "boundary_evidence_path": str(args.evidence),
                         "fixed_readout_design_path": str(args.config), "original_boundary_evidence_modified": False},
        "whole_graph_checks": verifier.checks, "patch_count": verifier.patch_count,
        "endpoint_certificate_count": verifier.endpoint_count, "arms": arms,
        "elapsed_seconds": monotonic() - verifier.started, "failures": verifier.failures, "error": error,
        "environment": {"hostname": platform.node(), "python_executable": sys.executable,
            "python": sys.version, "cpu_affinity": sorted(os.sched_getaffinity(0)),
            "pid": os.getpid(), "ppid": os.getppid(),
            "analysis_allocation_id": os.environ.get("T1_REFERENCE_ALLOCATION_ID"), "numpy_used": False,
            "maximum_peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
            "thread_environment": {k: os.environ.get(k) for k in
                                    ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                                     "PYTHONNOUSERSITE", "PYTHONHASHSEED")}}}
    write_new(args.output, result)
    summary = {key: result[key] for key in ("scope", "all_equality_graph_and_physical_class_checks_passed",
        "full_source_contact_wave_lineage_independently_verified", "geometry_status", "patch_count",
        "endpoint_certificate_count", "arms", "elapsed_seconds", "failures", "error", "environment")}
    write_new(args.summary, summary)
    print(json.dumps({key: summary[key] for key in ("all_equality_graph_and_physical_class_checks_passed",
                         "geometry_status", "patch_count", "elapsed_seconds", "error")}))
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
