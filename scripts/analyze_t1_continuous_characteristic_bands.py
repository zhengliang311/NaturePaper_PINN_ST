#!/usr/bin/env python3
"""Independently bind gradient-source bands to previously certified geometry.

Only nonzero cumulative quadratic coefficients define the new source families.
Exact one-dimensional margin partitions and existing monotone interface domains
certify their continuous bands; no traffic solver or band constructor is used.
"""

from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

from analyze_t1_continuous_boundary_evidence import (
    Curve, Endpoint, Q, ZERO, compose, derivative, minus, nonnegative,
    polynomial_sign, rational_interior,
)
from analyze_t1_continuous_geometry_graph import GeometryReadout, parse_point, roots
from analyze_t1_continuous_jump_contacts import ExistingGeometry, write_new


class BandReadout(GeometryReadout):
    def __init__(self):
        super().__init__()
        self.family_count = 0
        self.part_count = 0
        self.clip_count = 0


@dataclass(frozen=True)
class Bound:
    """A source time or an existing graph node, ordered without box midpoints."""

    value: Endpoint | None = None
    node: int | None = None

    def compare(self, other, existing):
        if self.node is not None and other.node is not None:
            return (self.node > other.node) - (self.node < other.node)
        if self.node is not None:
            return existing.node(self.node).compare("eta", other.value)
        if other.node is not None:
            return -existing.node(other.node).compare("eta", self.value)
        return self.value.compare(other.value)


def exact_row(row, expected, width, verifier, label):
    verifier.need(label, verifier.endpoint(row, width) == expected)


def source_bound(value):
    return Bound(value=value)


def read_bound(row, existing, verifier):
    if row["kind"] == "source_parameter":
        return source_bound(verifier.endpoint(row["value"], existing.widths[0]))
    verifier.need("band_existing_node_bound_kind", row["kind"] == "graph_node")
    index = row["node_id"]
    verifier.need("band_existing_node_bound_index", isinstance(index, int)
                  and 0 <= index <= len(existing.patches))
    return Bound(node=index)


def maximum_bound(a, b, existing):
    return a if a.compare(b, existing) >= 0 else b


def minimum_bound(a, b, existing):
    return a if a.compare(b, existing) <= 0 else b


def margin_parts(source, index, curves, link, kj, verifier):
    """Refine an original source interval at delayed cuts and all margin roots."""
    length, v, w, capacity = link
    delay = length / (w if source == "F" else v)
    other = "G" if source == "F" else "F"
    lo, hi, poly = curves[source].pieces[index]
    cuts = sorted({lo, hi, *(x.shifted(delay) for x in curves[other].starts
                           if lo < x.shifted(delay) < hi),
                   *([Endpoint.rational(delay)] if lo < Endpoint.rational(delay) < hi else [])})
    result, zero_parameters = [], set()
    for left, right in zip(cuts, cuts[1:]):
        verifier.time()
        interior = Endpoint.rational(rational_interior(left, right))
        if interior < Endpoint.rational(delay):
            delayed_index = None
            delayed = (Q(0), kj * w, Q(0)) if source == "F" else ZERO
        else:
            delayed_index = bisect_right(curves[other].starts, interior.shifted(-delay)) - 1
            delayed = compose(curves[other].pieces[delayed_index][2], offset=-delay)
            if source == "F":
                delayed = (delayed[0] + kj * length, delayed[1], delayed[2])
        margin = minus(delayed, poly)
        inner_cuts = [left, right]
        if source == "G" and margin != ZERO:
            inner_cuts = sorted({left, right, *(x for x in roots(margin) if left < x < right)})
            zero_parameters.update(x for x in roots(margin) if lo <= x < hi and left <= x <= right)
        for a, b in zip(inner_cuts, inner_cuts[1:]):
            if source == "F":
                verifier.need("nonconstant_F_whole_interval_gamma_identity", margin == ZERO)
                activity, lower_inclusive = "inactive_free_characteristic_family", True
            else:
                verifier.need("G_gradient_no_prearrival_source", a >= Endpoint.rational(delay))
                verifier.need("G_gradient_whole_margin_nonnegative", nonnegative(margin, a, b))
                if margin == ZERO:
                    activity, lower_inclusive = "zero_length_boundary_family", True
                else:
                    verifier.need("G_gradient_strict_positive_between_all_roots",
                                  polynomial_sign(margin, Endpoint.rational(rational_interior(a, b))) > 0)
                    activity, lower_inclusive = "positive_gradient_band", polynomial_sign(margin, a) > 0
            result.append({"lo": a, "hi": b, "poly": margin, "delayed": delayed_index,
                           "activity": activity, "lower_inclusive": lower_inclusive})
    return result, sorted(zero_parameters)


def expected_clips(part, gi, existing):
    """Intersect only the existing graph parameter chain, then its horizon tail."""
    domain_lo, domain_hi = source_bound(part["lo"]), source_bound(part["hi"])
    result = []
    for index, patch in enumerate(existing.patches):
        existing.verifier.time()
        if patch["exiting_source_segment_index"] != gi:
            continue
        graph_lo, graph_hi = Bound(node=index), Bound(node=index + 1)
        lo = maximum_bound(domain_lo, graph_lo, existing)
        hi = minimum_bound(domain_hi, graph_hi, existing)
        lower_inclusive = (part["lower_inclusive"] if lo.compare(domain_lo, existing) == 0 else True)
        upper_inclusive = False if hi.compare(domain_hi, existing) == 0 else index == len(existing.patches) - 1
        comparison = lo.compare(hi, existing)
        if comparison < 0 or comparison == 0 and lower_inclusive and upper_inclusive:
            result.append({"kind": "interface_limited", "index": index, "lo": lo, "hi": hi,
                           "lower_inclusive": lower_inclusive, "upper_inclusive": upper_inclusive,
                           "dimension": 0 if not comparison else 1})
    terminal = Bound(node=len(existing.patches))
    # At a source cut exactly at H, the stored terminal graph may carry the
    # left source polynomial. The new right source still has the same D=0
    # endpoint by cumulative continuity, and its terminal fibre must be kept.
    if domain_lo.compare(terminal, existing) == 0 and part["lower_inclusive"] and not any(
            clip["hi"].compare(terminal, existing) == 0 and clip["upper_inclusive"] for clip in result):
        if existing.patches[-1]["exiting_source_segment_index"] != gi:
            result.append({"kind": "interface_limited", "index": len(existing.patches) - 1,
                           "lo": terminal, "hi": terminal, "lower_inclusive": True,
                           "upper_inclusive": True, "dimension": 0, "right_terminal_trace": True})
    lo = maximum_bound(domain_lo, terminal, existing)
    if lo.compare(domain_hi, existing) < 0:
        result.append({"kind": "horizon_limited", "index": None, "lo": lo, "hi": domain_hi,
                       "lower_inclusive": part["lower_inclusive"] if lo.compare(terminal, existing) > 0 else False,
                       "upper_inclusive": False, "dimension": 1})
    return result


def verify_interface_reference(row, bound, patch_index, existing, verifier):
    patch = existing.patches[patch_index]
    if row["kind"] == "existing_graph_endpoint":
        node = row["node_id"]
        verifier.need("band_interface_reference_is_original_patch_endpoint", node in (patch_index, patch_index + 1))
        point = existing.node(node)
        actual = Bound(node=node)
    else:
        verifier.need("band_interface_reference_kind", row["kind"] == "constructed_fixed_eta")
        fi, gi = patch["entering_source_segment_index"], patch["exiting_source_segment_index"]
        flo, fhi, fp = existing.curves["F"].pieces[fi]
        glo, ghi, gp = existing.curves["G"].pieces[gi]
        capacity = existing.link[-1]
        p = minus((Q(0), capacity, Q(0)), fp)
        q = minus((Q(0), capacity, Q(0)), gp)
        record = row["endpoint"]
        verifier.need("band_new_interface_endpoint_fixed_eta", record["cause"] == "fixed_eta")
        point = parse_point(record, p, q, (flo, fhi), (glo, ghi), fi, gi,
                            existing.link, existing.widths, verifier)
        actual = source_bound(point.known["eta"])
    verifier.need("band_interface_endpoint_exact_parameter", actual.compare(bound, existing) == 0)
    verifier.need("band_interface_endpoint_physical_domain", point.space_compare(0) >= 0
                  and point.space_compare(existing.link[0]) <= 0)


def verify_clips(rows, expected, gi, existing, horizon, verifier):
    length, v, w, capacity = existing.link
    tf, tb = length / v, length / w
    verifier.need("complete_gradient_band_graph_and_horizon_clipping", len(rows) == len(expected))
    counts = Counter()
    for row, clip in zip(rows, expected):
        verifier.time()
        verifier.clip_count += 1
        domain = row["source_eta_domain"]
        lo, hi = (read_bound(domain[key], existing, verifier) for key in ("lower", "upper"))
        verifier.need("gradient_band_exact_parameter_projection", lo.compare(clip["lo"], existing) == 0
                      and hi.compare(clip["hi"], existing) == 0
                      and domain["lower_inclusive"] is clip["lower_inclusive"]
                      and domain["upper_inclusive"] is clip["upper_inclusive"])
        verifier.need("gradient_band_dimension_and_terminal_kind", row["kind"] == clip["kind"]
                      and row["parameter_dimension"] == clip["dimension"]
                      and row["graph_patch_id"] == (existing.patches[clip["index"]]["patch_id"]
                          if clip["index"] is not None else None))
        physical = row["physical_domain"]
        verifier.need("gradient_band_strict_physical_and_active_branch",
                      list(map(Q, physical["tau_minus_eta"])) == [-tf, tb]
                      and Q(physical["time_upper_s"]) == horizon
                      and physical["strict_space"] is True and physical["strict_D_positive"] is True
                      and physical["retarded_coordinates_nonnegative"] is True)
        if clip["kind"] == "interface_limited":
            verifier.need("interface_clip_strict_tau_end_not_active_interface",
                          row["tau_upper"] == "strict_P_inverse_on_existing_graph_patch"
                          and row["tau_upper_inclusive"] is False)
            for key, bound in (("lower", lo), ("upper", hi)):
                verify_interface_reference(row["interface_endpoints"][key], bound, clip["index"], existing, verifier)
            if clip.get("right_terminal_trace"):
                source_lo = existing.curves["G"].pieces[gi][0]
                verifier.need("unique_right_source_trace_at_terminal_node", row["source_endpoint_trace"] == "right"
                              and existing.node(len(existing.patches)).compare("eta", source_lo) == 0
                              and row["parameter_dimension"] == 0)
            else:
                verifier.need("interface_clip_preserves_original_G_source", existing.patches[clip["index"]]["exiting_source_segment_index"] == gi)
        else:
            terminal = Bound(node=len(existing.patches))
            verifier.need("strict_horizon_parameter_not_interface_endpoint",
                          row["horizon_node_id"] == terminal.node
                          and lo.compare(terminal, existing) >= 0
                          and (lo.compare(terminal, existing) > 0 or domain["lower_inclusive"] is False)
                          and row["interface_endpoints"] is None
                          and tuple(map(Q, row["tau_upper_affine_coefficients"])) ==
                          (((v + w) * horizon - length) / v, -w / v, Q(0))
                          and row["tau_upper_inclusive"] is True)
            proof = row["positive_D_proof"]
            verifier.need("horizon_gradient_band_whole_positive_D_proof",
                          proof["reference_D_zero_at_terminal_node"] is True
                          and proof["strict_eta_above_terminal"] is True
                          and Q(proof["derivative_lower_bound"]) == w / v * (capacity - existing.demand))
        counts[clip["kind"] + "_clips"] += 1
        if not clip["dimension"]:
            counts["singleton_source_characteristic_clips"] += 1
    return counts


def verify_F_patches(ids, index, existing, verifier):
    indices = [i for i, p in enumerate(existing.patches) if p["entering_source_segment_index"] == index]
    expected = [existing.patches[i]["patch_id"] for i in indices]
    verifier.need("complete_F_gradient_upstream_interface_references", ids == expected and bool(ids))
    lo, hi, _ = existing.curves["F"].pieces[index]
    verifier.need("F_gradient_whole_source_projection_covered", existing.node(indices[0]).compare("tau", lo) == 0
                  and existing.node(indices[-1] + 1).compare("tau", hi) == 0
                  and indices == list(range(indices[0], indices[-1] + 1)))
    for p in existing.patches:
        if p["entering_source_segment_index"] == index:
            verifier.need("F_gradient_interface_not_internal_critical_coedge", p["location"] == "upstream_boundary"
                          and derivative(tuple(map(Q, p["Q_coefficients"]))) != ZERO)


def analyse_arm(bands, lineage, graph, evidence, base, config, verifier):
    part_count_before, clip_count_before = verifier.part_count, verifier.clip_count
    row = base["link"]
    length, v, w, kj = (Q(row[k]) for k in ("length_m", "free_flow_speed_m_per_s",
        "backward_wave_speed_m_per_s", "jam_density_veh_per_m"))
    capacity = kj / (1 / v + 1 / w)
    demand, horizon = capacity * Q(base["demand_capacity_fraction"]), Q(base["horizon_seconds"])
    widths = (Q(config["representation"]["maximum_time_enclosure_width_seconds"]),
              Q(config["representation"]["maximum_position_enclosure_width_m"]))
    curves = {source: Curve(evidence[name], verifier, widths[0], Endpoint.rational(horizon))
              for source, name in (("F", "entering_segments"), ("G", "exiting_segments"))}
    verifier.need("preserved_completed_finite_contacts_prerequisite", lineage["finite_jump_contacts_closed"] is True
                  and lineage["full_source_wave_lineage_closed"] is False)
    verifier.need("gradient_readout_not_full_source_lineage", bands["gradient_characteristic_bands_closed"] is True
                  and bands["full_source_wave_lineage_closed"] is False and bands["error"] is None
                  and bands["status"] == "GRADIENT_CHARACTERISTIC_BANDS_CLOSED_FULL_SOURCE_LINEAGE_PARTIAL"
                  and not bands["counterexamples"])
    verifier.need("gradient_development_strict_subcapacity_demand", 0 < demand < capacity)
    existing = ExistingGeometry(graph, curves, (length, v, w, capacity), widths, verifier)
    existing.demand = demand
    verifier.need("preserved_initial_arrival_reference_only", bands["initial_arrival_line"] ==
                  lineage["initial_arrival_line"] == graph["initial_arrival_line"])
    catalog = [(source, index) for source in ("F", "G") for index, piece in enumerate(curves[source].pieces) if piece[2][2]]
    verifier.need("complete_all_and_only_original_gradient_source_catalog", len(bands["families"]) == len(catalog))
    counts = Counter()
    for family_id, (family, (source, index)) in enumerate(zip(bands["families"], catalog)):
        verifier.time()
        verifier.family_count += 1
        lo, hi, poly = curves[source].pieces[index]
        rate = derivative(poly)
        verifier.need("gradient_source_catalog_identity", family["family_id"] == family_id
                      and family["source"] == source and family["source_segment_index"] == index)
        for key, expected in (("start_s", lo), ("end_s", hi)):
            exact_row(family["source_interval"][key], expected, widths[0], verifier, "gradient_original_source_interval")
        verifier.need("gradient_original_cumulative_and_flux_coefficients",
                      tuple(map(Q, family["cumulative_coefficients"])) == poly
                      and tuple(map(Q, family["rate_coefficients"])) == rate and rate[1] != 0
                      and Q(family["demand_veh_per_s"]) == demand)
        density = (rate[0] / v, rate[1] / v, Q(0)) if source == "F" else (kj - rate[0] / w, -rate[1] / w, Q(0))
        verifier.need("gradient_affine_density_and_fixed_characteristic_speed",
                      tuple(map(Q, family["density_coefficients_in_source_parameter"])) == density
                      and Q(family["speed_m_per_s"]) == (v if source == "F" else -w))
        verifier.need("gradient_source_rate_physical_range", nonnegative(rate, lo, hi)
                      and nonnegative(minus((demand if source == "F" else capacity, Q(0), Q(0)), rate), lo, hi))
        expected_parts, zeros = margin_parts(source, index, curves, existing.link, kj, verifier)
        verifier.need("complete_delayed_cut_and_margin_root_partition", len(family["parts"]) == len(expected_parts))
        if source == "F":
            verifier.need("F_gradient_inactive_free_family", family["kind"] == "inactive_free_characteristic_family"
                          and family["actual_interior_band_exists"] is False)
            verifier.need("F_gradient_no_positive_critical_coedge", family["positive_duration_critical_coedge_exists"] is False)
            proof = family["empty_free_band_proof"]
            verifier.need("F_gradient_zero_margin_monotone_origin_proof", proof["identity"] == "P(tau)=Q(tau-T_b)-C*T_f"
                          and proof["Q_nondecreasing"] is True and proof["D_nonnegative_after_origin"] is True
                          and Q(proof["origin_Q_derivative_lower_bound"]) == capacity - demand)
            verify_F_patches(family["upstream_boundary_patch_ids"], index, existing, verifier)
            verifier.need("F_gradient_no_zero_length_G_parameters", not family["zero_length_boundary_parameters"])
        else:
            verifier.need("G_gradient_parallel_congested_family", family["kind"] == "parallel_congested_characteristic_family"
                          and not family["upstream_boundary_patch_ids"]
                          and family["actual_interior_band_exists"] is
                          any(p["activity"] == "positive_gradient_band" for p in expected_parts))
            verifier.need("complete_G_gradient_zero_root_parameters", len(family["zero_length_boundary_parameters"]) == len(zeros))
            for record, zero in zip(family["zero_length_boundary_parameters"], zeros):
                exact_row(record, zero, widths[0], verifier, "G_gradient_exact_zero_root_parameter")
        for part_id, (part, expected) in enumerate(zip(family["parts"], expected_parts)):
            verifier.time()
            verifier.part_count += 1
            domain = part["source_domain"]
            verifier.need("gradient_partition_local_identity", part["part_id"] == part_id)
            for key, value in (("lower", expected["lo"]), ("upper", expected["hi"])):
                exact_row(domain[key], value, widths[0], verifier, "gradient_partition_exact_endpoint")
            verifier.need("gradient_source_parameter_halfopen_and_zero_roots", domain["lower_inclusive"] is expected["lower_inclusive"]
                          and domain["upper_inclusive"] is False)
            delayed_key = "delayed_G_source_segment_index" if source == "F" else "delayed_F_source_segment_index"
            margin_key = "gamma_coefficients" if source == "F" else "lambda_coefficients"
            verifier.need("gradient_delayed_source_and_margin_polynomial", part[delayed_key] == expected["delayed"]
                          and tuple(map(Q, part[margin_key])) == expected["poly"])
            if source == "F":
                verifier.need("F_gradient_whole_free_band_empty", part["independent_active_free_band_empty"] is True)
                formula = "k_j*w*tau-F(tau)" if expected["delayed"] is None else "G(tau-T_b)+K-F(tau)"
                verifier.need("F_gradient_receiving_formula", part["receiving_formula"] == formula)
                counts["F_gamma_zero_gradient_parts"] += 1
            else:
                verifier.need("G_gradient_zero_margin_not_internal_band", part["activity"] == expected["activity"])
                if expected["activity"] == "zero_length_boundary_family":
                    verifier.need("G_zero_margin_family_has_no_internal_clips", not part["clips"])
                    counts["G_zero_margin_gradient_parts"] += 1
                else:
                    clips = expected_clips(expected, index, existing)
                    verifier.need("positive_G_gradient_family_has_clipped_domain", bool(clips))
                    counts.update(verify_clips(part["clips"], clips, index, existing, horizon, verifier))
                    counts["G_positive_gradient_parts"] += 1
        counts[source + "_gradient_source_families"] += 1
    verifier.need("registered_new_gradient_object_budget", len(catalog) + verifier.part_count - part_count_before
                  + verifier.clip_count - clip_count_before <= 20000
                  and bands["budget"]["maximum_events"] == 20000
                  and bands["budget"]["maximum_seconds"] == 60
                  and 0 <= bands["budget"]["analytic_events"] <= 20000
                  and 0 <= bands["budget"]["elapsed_seconds"] <= 60)
    return {"gradient_characteristic_bands_independently_verified": True,
            "full_source_wave_lineage_independently_verified": False, "counts": dict(counts),
            "gradient_knots_are_density_jumps": False, "variable_speed_rarefaction_fan": False,
            "completed_whole_geometry_reanalysed": False, "completed_finite_contacts_reanalysed": False,
            "constant_rate_source_families_enumerated": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("bands", "lineage", "graph", "evidence", "config", "output", "summary"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("real gradient characteristic band readout is server-only")
    if args.output.exists() or args.summary.exists():
        raise FileExistsError("preserve the existing independent gradient band readout")
    import resource
    import signal
    verifier, arms, error = BandReadout(), {}, None

    def alarm(_signum, _frame):
        if monotonic() - verifier.started > 60:
            raise RuntimeError("independent gradient band readout exceeded 60 seconds")
        if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 512 * 1024:
            raise RuntimeError("independent gradient band readout exceeded 512 MiB peak RSS")

    signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, 0.25, 0.25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        base = json.loads(Path(config["base_design_path"]).read_text(encoding="utf-8"))
        geometry_design = json.loads(Path(config["geometry_design_path"]).read_text(encoding="utf-8"))
        jump_design = json.loads(Path(config["jump_design_path"]).read_text(encoding="utf-8"))
        bands, lineage, graph, evidence = (json.loads(getattr(args, key).read_text(encoding="utf-8"))
            for key in ("bands", "lineage", "graph", "evidence"))
        verifier.need("registered_gradient_analysis_scope", bands["scope"] == config["scope"] ==
                      "T1_EXISTING_BOUNDARY_GRADIENT_CHARACTERISTIC_BAND_DEVELOPMENT_ONLY"
                      and graph["scope"] == geometry_design["scope"] and lineage["scope"] == jump_design["scope"]
                      and evidence["scope"] == base["scope"])
        verifier.need("registered_two_existing_arm_sources", list(bands["arms"]) == list(lineage["arms"]) ==
                      list(graph["arms"]) == list(evidence["arms"]) == config["arms"] == ["NO_EVENT", "EVENT_RECOVERY"])
        verifier.need("registered_no_traffic_or_source_mutation", bands["traffic_evolution_executed"] is False
                      and all(bands[key] is False for key in ("original_evidence_modified", "original_geometry_modified",
                          "original_jump_lineage_modified", "full_spacetime_front_lineage_closed")))
        budget = config["budget"]
        verifier.need("registered_gradient_readout_budget", budget["maximum_independent_readout_wall_seconds"] == 60
                      and budget["maximum_peak_rss_mib"] == 512 and budget["threads"] == 1
                      and budget["maximum_segments_and_root_events_per_arm"] == 20000)
        verifier.need("registered_gradient_family_scope", config["representation"]["source_selection"] ==
                      "ORIGINAL_CUMULATIVE_POLYNOMIAL_HAS_NONZERO_QUADRATIC_COEFFICIENT"
                      and config["representation"]["full_source_wave_lineage_closed"] is False
                      and config["representation"]["gradient_knot_is_density_jump"] is False
                      and config["representation"]["variable_characteristic_speed"] is False)
        for arm_id in config["arms"]:
            arms[arm_id] = analyse_arm(bands["arms"][arm_id], lineage["arms"][arm_id], graph["arms"][arm_id],
                                      evidence["arms"][arm_id], base, config, verifier)
    except (ValueError, KeyError, IndexError, TypeError, RuntimeError, MemoryError, OSError) as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    passed = error is None and all(verifier.checks.values()) and set(arms) == {"NO_EVENT", "EVENT_RECOVERY"}
    result = {"scope": "INDEPENDENT_EXISTING_BOUNDARY_GRADIENT_BAND_READOUT_NOT_TRAFFIC_EVOLUTION",
        "all_gradient_band_checks_passed": passed, "gradient_characteristic_bands_independently_verified": passed,
        "full_source_wave_lineage_independently_verified": False,
        "scientific_status": "GRADIENT_BANDS_CLOSED_FULL_SOURCE_LINEAGE_PARTIAL" if passed else "GRADIENT_BANDS_UNRESOLVED",
        "input_source": {key + "_path": str(getattr(args, key)) for key in ("bands", "lineage", "graph", "evidence", "config")},
        "checks": verifier.checks, "gradient_source_family_count": verifier.family_count,
        "margin_partition_count": verifier.part_count, "band_clip_count": verifier.clip_count,
        "arms": arms, "elapsed_seconds": monotonic() - verifier.started,
        "failures": verifier.failures, "error": error,
        "environment": {"hostname": platform.node(), "python_executable": sys.executable,
            "python": sys.version, "pid": os.getpid(), "ppid": os.getppid(),
            "cpu_affinity": sorted(os.sched_getaffinity(0)), "numpy_used": False,
            "analysis_allocation_id": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
            "maximum_peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
            "thread_environment": {key: os.environ.get(key) for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                "MKL_NUM_THREADS", "PYTHONNOUSERSITE", "PYTHONHASHSEED")}}}
    write_new(args.output, result)
    summary = {key: result[key] for key in ("scope", "all_gradient_band_checks_passed",
        "gradient_characteristic_bands_independently_verified", "full_source_wave_lineage_independently_verified",
        "scientific_status", "gradient_source_family_count", "margin_partition_count", "band_clip_count",
        "arms", "elapsed_seconds", "failures", "error", "environment")}
    write_new(args.summary, summary)
    print(json.dumps({key: summary[key] for key in ("all_gradient_band_checks_passed", "gradient_source_family_count",
        "margin_partition_count", "band_clip_count", "elapsed_seconds", "error")}))
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
