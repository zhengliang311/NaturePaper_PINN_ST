#!/usr/bin/env python3
"""Independently read finite jump contacts from existing boundary and geometry.

This reader does not import a traffic solver or the contact constructor. It
binds each new relation to source polynomials and existing geometry endpoints;
it does not repeat the completed whole-graph geometric analysis.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

from analyze_t1_continuous_boundary_evidence import (
    Curve, Endpoint, Q, ZERO, compose, derivative, minus, nonnegative, polynomial_sign,
)
from analyze_t1_continuous_geometry_graph import GeometryReadout, parse_point, value_at


class JumpReadout(GeometryReadout):
    def __init__(self):
        super().__init__()
        self.source_knot_count = 0
        self.contact_count = 0
        self.boundary_node_count = 0


def exact_record(row, expected, width, verifier, name):
    verifier.need(name, verifier.endpoint(row, width) == expected)


def knot_kind(left_rate, right_rate, time):
    difference = minus(right_rate, left_rate)
    return ("density_rate_jump" if polynomial_sign(difference, time) else
            "unchanged_rate_cut" if difference == ZERO else "gradient_only_knot")


def enumerate_knots(curves):
    result = []
    for source in ("F", "G"):
        for index, (left, right) in enumerate(zip(curves[source].pieces, curves[source].pieces[1:]), 1):
            time = right[0]
            lr, rr = derivative(left[2]), derivative(right[2])
            result.append({"source": source, "index": index, "time": time,
                           "left": lr, "right": rr, "kind": knot_kind(lr, rr, time)})
    return result


def verify_source_knots(rows, expected, width, verifier):
    verifier.need("complete_original_source_cut_catalog", len(rows) == len(expected))
    for row, knot in zip(rows, expected):
        verifier.time()
        verifier.source_knot_count += 1
        verifier.need("original_source_cut_identity", row["source"] == knot["source"]
                      and row["cut_index"] == knot["index"]
                      and row["left_source_segment_index"] == knot["index"] - 1
                      and row["right_source_segment_index"] == knot["index"])
        exact_record(row["time_s"], knot["time"], width, verifier, "source_cut_time")
        verifier.need("source_cut_two_sided_rate_coefficients",
                      tuple(map(Q, row["left_rate_coefficients"])) == knot["left"]
                      and tuple(map(Q, row["right_rate_coefficients"])) == knot["right"])
        verifier.need("source_density_jump_vs_gradient_class", row["kind"] == knot["kind"])
        difference = minus(knot["right"], knot["left"])
        verifier.need("source_flux_jump_exact_sign", row["jump_sign"] == polynomial_sign(difference, knot["time"]))
        exact_record(row["jump_value"], value_at(difference, knot["time"]), width, verifier, "source_flux_jump_exact_value")


class ExistingGeometry:
    """Lazy endpoint bindings used only by new wave/contact relationships."""

    def __init__(self, graph, curves, link, widths, verifier):
        self.graph, self.curves = graph, curves
        self.link, self.widths, self.verifier = link, widths, verifier
        self.patches, self.cache = graph["patches"], {}
        verifier.need("prior_complete_geometry_prerequisite", graph["equality_graph_closed"] is True
                      and graph["physical_location_classification_closed"] is True and bool(self.patches))

    def node(self, index):
        self.verifier.need("existing_graph_node_reference", 0 <= index <= len(self.patches))
        if index not in self.cache:
            patch = self.patches[max(0, index - 1)]
            row = patch["start"] if not index else patch["end"]
            fi, gi = patch["entering_source_segment_index"], patch["exiting_source_segment_index"]
            flo, fhi, fpoly = self.curves["F"].pieces[fi]
            glo, ghi, gpoly = self.curves["G"].pieces[gi]
            capacity = self.link[-1]
            p = minus((Q(0), capacity, Q(0)), fpoly)
            q = minus((Q(0), capacity, Q(0)), gpoly)
            self.cache[index] = parse_point(row, p, q, (flo, fhi), (glo, ghi), fi, gi,
                                            self.link, self.widths, self.verifier)
        return self.cache[index]

    def eta_node(self, time):
        """Find a source meeting among the previously certified ordered nodes."""
        left, right = 0, len(self.patches)
        while left <= right:
            self.verifier.time()
            mid = (left + right) // 2
            comparison = self.node(mid).compare("eta", time)
            if not comparison:
                return mid
            if comparison < 0:
                left = mid + 1
            else:
                right = mid - 1
        return None

    def patch_start_end(self, index):
        return self.node(index), self.node(index + 1)


def trace_value(curve, time):
    return value_at(curve.at(time), time)


def queue_margin(curves, time, tf):
    # Both evaluations use one quadratic source time, so their difference is
    # represented exactly by evaluating the difference polynomial at that time.
    fp = ZERO if time < Endpoint.rational(tf) else curves["F"].at(time.shifted(-tf))
    shifted_f = (fp[0] - fp[1] * tf + fp[2] * tf * tf,
                 fp[1] - 2 * fp[2] * tf, fp[2])
    return value_at(minus(shifted_f, curves["G"].at(time)), time)


def entrance_margin(curves, time, tb, length, kj, w):
    f = curves["F"].at(time)
    if time < Endpoint.rational(tb):
        b = (Q(0), kj * w, Q(0))
    else:
        g = curves["G"].at(time.shifted(-tb))
        b = (length * kj + g[0] - tb * g[1] + tb * tb * g[2],
             g[1] - 2 * tb * g[2], g[2])
    return value_at(minus(b, f), time)


def expected_boundary_kind(location, left_location, right_location):
    if location == "interior":
        return "interior_join"
    if left_location == "interior" and right_location == "interior":
        return "isolated_boundary_touch"
    if left_location == location and right_location == "interior":
        return "boundary_generation"
    if left_location == "interior" and right_location == location:
        return "boundary_absorption"
    if left_location == right_location == location:
        return "persistent_boundary_contact"
    raise ValueError("boundary node has inconsistent physical patch adjacency")


def verify_initial_arrival(lineage, graph, link, verifier):
    length, v, w, capacity = link
    tf = length / v
    verifier.need("preserved_existing_initial_arrival", lineage["initial_arrival_line"] == graph["initial_arrival_line"])
    row = lineage["initial_arrival_line"]
    verifier.need("finite_initial_arrival_geometry", list(map(Q, row["t_domain"])) == [Q(0), tf]
                  and list(map(Q, row["x_of_t_coefficients"])) == [Q(0), v]
                  and row["t_upper_inclusive"] is False)


def original_node_record(graph, index):
    patches = graph["patches"]
    return patches[0]["start"] if not index else patches[index - 1]["end"]


def verify_boundary_nodes(rows, existing, verifier):
    patches = existing.patches
    verifier.need("complete_geometry_node_adjacency_catalog", len(rows) == len(patches) + 1)
    counts = Counter()
    for index, row in enumerate(rows):
        verifier.time()
        verifier.boundary_node_count += 1
        left = patches[index - 1] if index else None
        right = patches[index] if index < len(patches) else None
        source = left or right
        verifier.need("geometry_node_original_adjacency", row["node_id"] == index
                      and row["left_patch_id"] == (left["patch_id"] if left else None)
                      and row["right_patch_id"] == (right["patch_id"] if right else None)
                      and row["source_patch_id"] == source["patch_id"])
        verifier.need("geometry_node_original_endpoint", row["endpoint"] == original_node_record(existing.graph, index))
        location = existing.node(index).location()
        verifier.need("geometry_node_physical_location", row["location"] == location
                      and location in ("interior", "upstream_boundary", "downstream_boundary"))
        transition = ("initial_arrival_join" if not index else
                      "horizon_join" if index == len(patches) else
                      expected_boundary_kind(location, left["location"], right["location"]))
        verifier.need("geometry_boundary_generation_absorption_or_touch", row["transition_kind"] == transition)
        counts[transition] += 1
    return dict(counts)


def verify_point_box(box, point, widths, verifier):
    for key, compare, width in (("time_s", point.time_compare, widths[0]),
                                ("space_m", point.space_compare, widths[1])):
        lo, hi = map(Q, box[key])
        verifier.need("contact_endpoint_existing_graph_enclosure", 0 <= hi - lo <= width
                      and compare(lo) >= 0 and compare(hi) <= 0)


def verify_scalar_box(box, time, position, widths, verifier):
    for key, expected, width in (("time_s", time, widths[0]), ("space_m", position, widths[1])):
        lo, hi = map(Q, box[key])
        verifier.need("contact_endpoint_direct_enclosure", 0 <= hi - lo <= width
                      and Endpoint.rational(lo) <= expected <= Endpoint.rational(hi))


def G_horizon_state(curves, time, horizon, link):
    length, v, w, capacity = link
    tb, tf = length / w, length / v
    position = time.scaled(w, w * (tb - horizon))
    tau = time.scaled(-w / v, (1 + w / v) * horizon - (w / v) * tb)
    p = minus((Q(0), capacity, Q(0)), curves["F"].at(tau))
    q = minus((Q(0), capacity, Q(0)), curves["G"].at(time))
    difference = minus(minus(q, compose(p, -w / v, (1 + w / v) * horizon - (w / v) * tb)),
                       (capacity * tf, Q(0), Q(0)))
    return position, value_at(difference, time)


def verify_G_contacts(rows, jumps, curves, existing, link, kj, demand, horizon, verifier):
    length, v, w, capacity = link
    tf, tb = length / v, length / w
    widths = existing.widths
    verifier.need("complete_G_true_flux_jump_catalog", len(rows) == len(jumps))
    counts = Counter()
    for row, knot in zip(rows, jumps):
        verifier.time()
        verifier.contact_count += 1
        time = knot["time"]
        verifier.need("G_contact_source_identity", row["source_cut_index"] == knot["index"]
                      and Endpoint.rational(tf) <= time < Endpoint.rational(horizon))
        exact_record(row["source_time_s"], time, widths[0], verifier, "G_contact_source_time")
        margin = queue_margin(curves, time, tf)
        exact_record(row["lambda_vehicles"], margin, widths[0], verifier, "G_contact_original_queue_margin")
        verifier.need("G_contact_nonnegative_queue_margin", margin >= Endpoint.rational(0))
        exact_record(row["start"]["time_s"], time, widths[0], verifier, "G_contact_origin_time")
        exact_record(row["start"]["space_m"], Endpoint.rational(length), widths[1], verifier, "G_contact_origin_outlet")
        node_id = existing.eta_node(time)
        domain = row["time_domain"]
        verifier.need("G_contact_source_boundary_not_internal", domain["start_inclusive"] is False)
        if margin == Endpoint.rational(0):
            verifier.need("zero_length_not_internal_contact", row["kind"] == "zero_length_boundary_candidate"
                          and row["positive_duration_internal_arc"] is False and row["curve"] is None
                          and row["spatial_traces"] is None and row["end"]["cause"] == "zero_length"
                          and domain["end_inclusive"] is False)
            verifier.need("zero_length_existing_boundary_join", node_id is not None
                          and existing.node(node_id).space_compare(length) == 0
                          and existing.node(node_id).compare("tau", time.shifted(-tf)) == 0)
            counts["G_zero_length_boundary_candidates"] += 1
            continue
        verifier.need("positive_duration_G_internal_contact", row["kind"] == "active_internal_contact_arc"
                      and row["positive_duration_internal_arc"] is True)
        curve = row["curve"]
        verifier.need("G_contact_constant_retarded_source", curve["retarded_coordinate"] == "eta")
        exact_record(curve["retarded_value"], time, widths[0], verifier, "G_contact_retarded_source_time")
        exact_record(curve["x_of_t"]["intercept_m"], time.scaled(w, w * tb), widths[1], verifier, "G_contact_line_intercept")
        verifier.need("G_contact_line_speed", Q(curve["x_of_t"]["slope_m_per_s"]) == -w)
        left_flux, right_flux = value_at(knot["left"], time), value_at(knot["right"], time)
        left_density, right_density = left_flux.scaled(-1 / w, kj), right_flux.scaled(-1 / w, kj)
        critical = Endpoint.rational(capacity / v)
        verifier.need("G_contact_actual_congested_density_jump", critical <= left_density <= Endpoint.rational(kj)
                      and critical <= right_density <= Endpoint.rational(kj) and left_density != right_density)
        states = row["spatial_traces"]
        for key, expected in (("left_flux_veh_per_s", left_flux), ("right_flux_veh_per_s", right_flux),
                              ("left_density_veh_per_m", left_density), ("right_density_veh_per_m", right_density)):
            exact_record(states[key], expected, widths[1], verifier, "G_contact_two_actual_spatial_traces")
        verifier.need("G_contact_rankine_hugoniot_linear_congested_branch", Q(states["speed_m_per_s"]) == -w)
        end = row["end"]
        if node_id is None:
            verifier.need("strict_horizon_censoring_not_missing_meeting",
                          existing.node(len(existing.patches)).compare("eta", time) < 0)
            position, end_D = G_horizon_state(curves, time, horizon, link)
            verifier.need("horizon_censored_contact_still_internal_and_active",
                          Endpoint.rational(0) < position < Endpoint.rational(length) and end_D > Endpoint.rational(0))
            verifier.need("G_contact_strict_horizon_terminal", end["cause"] == "horizon"
                          and end["interface_node_id"] is None and end["geometry_endpoint"] is None
                          and end["coincides_horizon"] is True and domain["end_inclusive"] is True
                          and end["horizon_D_positive"] is True and end["graph_terminal_eta_below_source"] is True)
            verify_scalar_box(end["isolating_box"], Endpoint.rational(horizon), position, widths, verifier)
            exact_record(end["horizon_D"], end_D, widths[0], verifier, "horizon_contact_exact_positive_D")
            counts["G_horizon_censored_internal_arcs"] += 1
        else:
            point = existing.node(node_id)
            cause = "upstream_boundary" if point.space_compare(0) == 0 else "interface_meeting"
            verifier.need("G_contact_first_unique_interface_terminal", end["cause"] == cause
                          and end["interface_node_id"] == node_id
                          and end["geometry_endpoint"] == original_node_record(existing.graph, node_id))
            verifier.need("G_contact_positive_duration_physical_interval", point.compare("eta", time) == 0
                          and point.compare("tau", time.shifted(-tf)) > 0
                          and point.space_compare(0) >= 0 and point.space_compare(length) < 0)
            if cause == "upstream_boundary":
                verifier.need("G_upstream_terminal_is_also_interface_meeting",
                              point.compare("tau", time.shifted(tb)) == 0)
            verifier.need("G_contact_terminal_horizon_flag", end["coincides_horizon"] is (point.time_compare(horizon) == 0)
                          and domain["end_inclusive"] is False)
            verify_point_box(end["isolating_box"], point, widths, verifier)
            counts["G_" + cause + "_terminations"] += 1
        verifier.need("G_contact_whole_open_arc_activity_claim",
                      Q(row["active_condition"]["strict_P_monotonicity"]) == capacity - demand > 0
                      and row["active_condition"]["D_relation"] == "Q(c)-P(tau)-C*T_f>0"
                      and list(map(Q, row["active_condition"]["physical_open_space"])) == [Q(0), length])
        counts["G_positive_duration_internal_arcs"] += 1
    return dict(counts)


def verify_F_contacts(rows, jumps, curves, existing, link, kj, horizon, verifier):
    length, v, w, capacity = link
    tb = length / w
    verifier.need("complete_F_true_flux_jump_catalog", len(rows) == len(jumps))
    counts = Counter()
    for row, knot in zip(rows, jumps):
        verifier.time()
        verifier.contact_count += 1
        time = knot["time"]
        verifier.need("F_contact_source_identity", row["source_cut_index"] == knot["index"])
        exact_record(row["source_time_s"], time, existing.widths[0], verifier, "F_contact_source_time")
        margin = entrance_margin(curves, time, tb, length, kj, w)
        exact_record(row["gamma_vehicles"], margin, existing.widths[0], verifier, "F_contact_original_entrance_margin")
        verifier.need("each_F_true_jump_exact_gamma_zero", margin == Endpoint.rational(0)
                      and Endpoint.rational(tb) <= time < Endpoint.rational(horizon))
        exact_record(row["origin_eta_s"], time.shifted(-tb), existing.widths[0], verifier, "F_jump_origin_retarded_eta")
        coedges = []
        for index, patch in enumerate(existing.patches):
            verifier.time()
            q = tuple(map(Q, patch["Q_coefficients"]))
            if derivative(q) != ZERO:
                continue
            start, end = existing.patch_start_end(index)
            if start.compare("tau", time) == end.compare("tau", time) == 0:
                verifier.need("F_jump_shared_critical_interface_not_a_second_wave", patch["location"] == "interior"
                              and patch["interface_kind"] == "free_critical_contact")
                coedges.append(patch["patch_id"])
        verifier.need("F_jump_complete_critical_coedge_catalog", row["critical_coedge_patch_ids"] == coedges)
        verifier.need("F_jump_no_independent_active_free_arc", row["independent_active_free_arc_empty"] is True
                      and row["proof"]["Q_nondecreasing"] is True)
        counts["F_true_jumps_with_certified_empty_free_arc"] += 1
        counts["F_shared_critical_coedge_patches"] += len(coedges)
    return dict(counts)


def analyse_arm(lineage, graph, evidence, base, config, verifier):
    params = base["link"]
    length, v, w, kj = (Q(params[k]) for k in
        ("length_m", "free_flow_speed_m_per_s", "backward_wave_speed_m_per_s", "jam_density_veh_per_m"))
    capacity = kj / (1 / v + 1 / w)
    demand = capacity * Q(base["demand_capacity_fraction"])
    horizon = Q(base["horizon_seconds"])
    widths = (Q(config["representation"]["maximum_time_enclosure_width_seconds"]),
              Q(config["representation"]["maximum_position_enclosure_width_m"]))
    curves = {key: Curve(evidence[name], verifier, widths[0], Endpoint.rational(horizon))
              for key, name in (("F", "entering_segments"), ("G", "exiting_segments"))}
    verifier.need("prescribed_strict_P_bound", 0 < demand < capacity)
    # These two source lemmas prove whole arc activity and F non-activation;
    # there is no repeat of phase, reflection, graph coverage or old readouts.
    for lo, hi, poly in curves["F"].pieces:
        verifier.time()
        verifier.need("source_P_strict_for_new_G_arc_activity",
                      nonnegative(minus((demand, Q(0), Q(0)), derivative(poly)), lo, hi))
    for lo, hi, poly in curves["G"].pieces:
        verifier.time()
        verifier.need("source_Q_monotone_for_new_F_empty_arc_proof",
                      nonnegative(minus((capacity, Q(0), Q(0)), derivative(poly)), lo, hi))
    verifier.need("finite_contact_completion_recorded", lineage["finite_jump_contacts_closed"] is True
                  and lineage["status"] == "FINITE_JUMP_CONTACTS_CLOSED_FULL_SOURCE_LINEAGE_PARTIAL"
                  and lineage["error"] is None
                  and lineage["full_source_wave_lineage_closed"] is False and not lineage["counterexamples"])
    verifier.need("constant_demand_binding", Q(lineage["constant_demand_veh_per_s"]) == demand)
    link = length, v, w, capacity
    existing = ExistingGeometry(graph, curves, link, widths, verifier)
    verify_initial_arrival(lineage, graph, link, verifier)
    knots = enumerate_knots(curves)
    verify_source_knots(lineage["source_knots"], knots, widths[0], verifier)
    counts = {"source_" + source + "_" + kind: sum(k["source"] == source and k["kind"] == kind for k in knots)
              for source in ("F", "G") for kind in ("density_rate_jump", "gradient_only_knot", "unchanged_rate_cut")}
    jumps = {source: [k for k in knots if k["source"] == source and k["kind"] == "density_rate_jump"]
             for source in ("F", "G")}
    counts.update(verify_G_contacts(lineage["G_contacts"], jumps["G"], curves, existing, link, kj, demand, horizon, verifier))
    counts.update(verify_F_contacts(lineage["F_contacts"], jumps["F"], curves, existing, link, kj, horizon, verifier))
    boundary_counts = verify_boundary_nodes(lineage["boundary_nodes"], existing, verifier)
    return {"finite_jump_contacts_independently_verified": True,
            "full_source_wave_lineage_independently_verified": False,
            "counts": counts, "boundary_node_transition_counts": boundary_counts,
            "initial_arrival_line_count": 1, "source_knot_count_is_active_wave_count": False,
            "continuous_characteristic_families_independently_verified": False,
            "completed_whole_geometry_reanalysed": False}


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"))
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("lineage", "graph", "evidence", "config", "output", "summary"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("real finite contact readout is server-only")
    if args.output.exists() or args.summary.exists():
        raise FileExistsError("preserve the existing independent contact readout")
    import resource
    import signal
    verifier, arms, error = JumpReadout(), {}, None
    def alarm(_signum, _frame):
        if monotonic() - verifier.started > 60:
            raise RuntimeError("independent finite contact readout exceeded 60 seconds")
        if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 512 * 1024:
            raise RuntimeError("independent finite contact readout exceeded 512 MiB peak RSS")
    signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, 0.25, 0.25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        base = json.loads(Path(config["base_design_path"]).read_text(encoding="utf-8"))
        geometry_design = json.loads(Path(config["geometry_design_path"]).read_text(encoding="utf-8"))
        lineage = json.loads(args.lineage.read_text(encoding="utf-8"))
        graph = json.loads(args.graph.read_text(encoding="utf-8"))
        evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
        verifier.need("registered_finite_contact_scope", lineage["scope"] == config["scope"] ==
                      "T1_EXISTING_BOUNDARY_FINITE_JUMP_CONTACT_DEVELOPMENT_ONLY"
                      and graph["scope"] == geometry_design["scope"] and evidence["scope"] == base["scope"])
        verifier.need("registered_two_arm_sources", list(lineage["arms"]) == list(graph["arms"]) ==
                      list(evidence["arms"]) == config["arms"] == ["NO_EVENT", "EVENT_RECOVERY"])
        verifier.need("registered_readout_budget", config["budget"]["maximum_independent_readout_wall_seconds"] == 60
                      and config["budget"]["maximum_peak_rss_mib"] == 512 and config["budget"]["threads"] == 1)
        verifier.need("finite_not_full_wave_lineage", config["representation"]["full_source_wave_lineage_closed"] is False
                      and config["representation"]["continuous_characteristic_families_closed"] is False)
        for arm_id in config["arms"]:
            arms[arm_id] = analyse_arm(lineage["arms"][arm_id], graph["arms"][arm_id], evidence["arms"][arm_id], base, config, verifier)
    except (ValueError, KeyError, IndexError, RuntimeError, MemoryError, OSError) as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    passed = error is None and all(verifier.checks.values()) and set(arms) == {"NO_EVENT", "EVENT_RECOVERY"}
    result = {"scope": "INDEPENDENT_EXISTING_BOUNDARY_FINITE_JUMP_CONTACT_READOUT_NOT_TRAFFIC_EVOLUTION",
        "all_finite_jump_contact_checks_passed": passed,
        "finite_jump_contacts_independently_verified": passed,
        "full_source_wave_lineage_independently_verified": False,
        "scientific_status": "FINITE_JUMP_CONTACTS_CLOSED_CONTINUOUS_SOURCE_RELATIONS_PARTIAL" if passed else "FINITE_JUMP_CONTACTS_UNRESOLVED",
        "input_source": {"lineage_path": str(args.lineage), "graph_path": str(args.graph),
                         "boundary_evidence_path": str(args.evidence), "fixed_readout_design_path": str(args.config)},
        "checks": verifier.checks, "source_knot_count": verifier.source_knot_count,
        "contact_record_count": verifier.contact_count, "geometry_node_count": verifier.boundary_node_count,
        "arms": arms, "elapsed_seconds": monotonic() - verifier.started,
        "failures": verifier.failures, "error": error,
        "environment": {"hostname": platform.node(), "python_executable": sys.executable,
            "python": sys.version, "pid": os.getpid(), "ppid": os.getppid(),
            "cpu_affinity": sorted(os.sched_getaffinity(0)), "numpy_used": False,
            "analysis_allocation_id": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
            "maximum_peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
            "thread_environment": {k: os.environ.get(k) for k in
                                    ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                                     "PYTHONNOUSERSITE", "PYTHONHASHSEED")}}}
    write_new(args.output, result)
    summary = {key: result[key] for key in ("scope", "all_finite_jump_contact_checks_passed",
        "finite_jump_contacts_independently_verified", "full_source_wave_lineage_independently_verified",
        "scientific_status", "source_knot_count", "contact_record_count", "geometry_node_count",
        "arms", "elapsed_seconds", "failures", "error", "environment")}
    write_new(args.summary, summary)
    print(json.dumps({key: summary[key] for key in ("all_finite_jump_contact_checks_passed",
                        "source_knot_count", "contact_record_count", "geometry_node_count", "elapsed_seconds", "error")}))
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
