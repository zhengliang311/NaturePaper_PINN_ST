#!/usr/bin/env python3
"""Independently read single-link source-field coverage, without a constructor.

Original F/G polynomial indices and exact linear physical domains are checked.
Completed geometry, finite contacts and gradient bands are only bound by their
original indices; this reader does not repeat their completed analyses.
"""

from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

from analyze_t1_continuous_boundary_evidence import Curve, Endpoint, Q, derivative, minus
from analyze_t1_continuous_geometry_graph import GeometryReadout
from analyze_t1_continuous_jump_contacts import write_new


class CoverageReadout(GeometryReadout):
    def __init__(self):
        super().__init__(60)
        self.source_count = 0
        self.constant_count = 0
        self.pair_count = 0
        self.pair_examinations = 0


def check_registered_sources(inputs, config, boundary_summary, evidence_path, verifier):
    """The original boundary commit belongs to its summary, not its curves."""
    verifier.need("registered_boundary_summary_commit_and_completion",
                  boundary_summary["source_commit"] == config["origin_source_commit"]
                  and boundary_summary["scientific_status"] == "BOUNDARIES_CLOSED_FRONT_LINEAGE_PARTIAL"
                  and boundary_summary["scope"] == inputs["evidence"]["scope"])
    verifier.need("boundary_summary_matches_original_arms",
                  list(boundary_summary["arms"]) == list(inputs["evidence"]["arms"]) == config["arms"])
    for arm_id in config["arms"]:
        summary, raw = boundary_summary["arms"][arm_id], inputs["evidence"]["arms"][arm_id]
        verifier.need("boundary_summary_matches_original_segments",
                      summary["boundary_segment_counts"] == {
                          "entering": len(raw["entering_segments"]),
                          "exiting": len(raw["exiting_segments"])}
                      and summary["boundary_status"] == "BOUNDARIES_CLOSED")
    verifier.need("registered_original_sources", all(
        inputs[key]["source_commit"] == config[field]
        for key, field in (("graph", "origin_geometry_source_commit"),
                           ("lineage", "origin_jump_source_commit"),
                           ("bands", "origin_bands_source_commit"))))
    verifier.need("registered_boundary_filename", Path(evidence_path).name == config["origin_evidence_filename"])
    verifier.need("existing_sources_reference_same_boundary", all(
        Path(inputs[key]["source_evidence"]).resolve() == Path(evidence_path).resolve()
        for key in ("coverage", "graph", "lineage", "bands")))


def physical_pair_reachable(f_interval, g_interval, length, v, w, horizon):
    """Exact nonemptiness of the source rectangle before any D-sign restriction.

Source upper ends are excluded. Space is strictly interior and the observation
end is included. The minimum can lie on an excluded space edge: equality with
the horizon then cannot manufacture a reachable terminal point.
"""
    flo, fhi = f_interval
    glo, ghi = g_interval
    tf, tb = length / v, length / w
    tau = max(flo, glo.shifted(-tf))
    eta = max(glo, flo.shifted(-tb))
    if tau >= fhi or eta >= ghi:
        return False
    horizon_comparison = tau.compare(eta.scaled(-w / v, ((v + w) * horizon - length) / v))
    if horizon_comparison > 0:
        return False
    if horizon_comparison < 0:
        return True
    return tau.compare(eta.shifted(-tf)) > 0 and tau.compare(eta.shifted(tb)) < 0


def early_F_reachable(interval, tb, horizon):
    """Single-sided F has eta<0, strict space, and hence tau<min(Tb,H)."""
    lo, hi = interval
    return lo < min(hi, Endpoint.rational(tb), Endpoint.rational(horizon))


def check_interval(record, expected, width, verifier, label):
    verifier.need(label, verifier.endpoint(record["start_s"], width) == expected[0]
                  and verifier.endpoint(record["end_s"], width) == expected[1])


def coefficients(record, expected, verifier, label):
    verifier.need(label, tuple(map(Q, record)) == expected)


def analyse_arm(coverage, bands, lineage, graph, evidence, base, config, verifier):
    link = base["link"]
    length, v, w, kj = (Q(link[key]) for key in (
        "length_m", "free_flow_speed_m_per_s", "backward_wave_speed_m_per_s", "jam_density_veh_per_m"))
    capacity = kj / (1 / v + 1 / w)
    demand, horizon = capacity * Q(base["demand_capacity_fraction"]), Q(base["horizon_seconds"])
    tf, tb = length / v, length / w
    width = Q(base["representation"]["maximum_time_root_enclosure_width_seconds"])
    curves = {source: Curve(evidence[name], verifier, width, Endpoint.rational(horizon))
              for source, name in (("F", "entering_segments"), ("G", "exiting_segments"))}
    verifier.need("new_source_field_constructed_not_full_wave_lineage",
                  coverage["complete_single_link_source_field_coverage_closed"] is True
                  and coverage["full_source_wave_lineage_closed"] is False
                  and coverage["status"] == "SINGLE_LINK_SOURCE_FIELD_COVERAGE_CLOSED_FULL_SOURCE_LINEAGE_PARTIAL"
                  and coverage["error"] is None)
    verifier.need("previous_graph_contacts_and_bands_closed", graph["equality_graph_closed"] is True
                  and graph["physical_location_classification_closed"] is True
                  and lineage["finite_jump_contacts_closed"] is True
                  and bands["gradient_characteristic_bands_closed"] is True
                  and lineage["full_source_wave_lineage_closed"] is False
                  and bands["full_source_wave_lineage_closed"] is False)
    verifier.need("fixed_subcapacity_source_contract", 0 < demand < capacity)

    all_keys = [(source, index) for source in ("F", "G")
                for index in range(len(curves[source].pieces))]
    constant_keys = [key for key in all_keys if curves[key[0]].pieces[key[1]][2][2] == 0]
    gradient_keys = [key for key in all_keys if curves[key[0]].pieces[key[1]][2][2] != 0]
    old_gradient_keys = [(row["source"], row["source_segment_index"]) for row in bands["families"]]
    verifier.need("original_constant_gradient_partition_exhaustive_and_disjoint",
                  old_gradient_keys == gradient_keys
                  and len(coverage["constant_families"]) == len(constant_keys)
                  and len(coverage["source_catalog"]) == len(all_keys))
    owners = {key: {"kind": "constant", "family_id": index}
              for index, key in enumerate(constant_keys)}
    owners.update({key: {"kind": "gradient", "family_id": row["family_id"]}
                   for key, row in zip(gradient_keys, bands["families"])})
    for row, key in zip(coverage["source_catalog"], all_keys):
        verifier.time()
        source, index = key
        lo, hi, poly = curves[source].pieces[index]
        verifier.need("new_catalog_original_source_identity", (row["source"], row["source_segment_index"]) == key
                      and row["owner"] == owners[key])
        check_interval(row["source_interval"], (lo, hi), width, verifier, "source_catalog_original_interval")
        verifier.need("source_catalog_half_open_right_trace", row["source_interval"]["lower_inclusive"] is True
                      and row["source_interval"]["upper_inclusive"] is False)
        coefficients(row["cumulative_coefficients"], poly, verifier, "source_catalog_original_polynomial")
        verifier.source_count += 1
    for family, key in zip(coverage["constant_families"], constant_keys):
        verifier.time()
        source, index = key
        rate = curves[source].pieces[index][2][1]
        density = rate / v if source == "F" else kj - rate / w
        branch = "free_flow" if source == "F" else "critical" if rate == capacity else "congested"
        verifier.need("constant_source_identity_and_branch_not_activity", family["family_id"] == owners[key]["family_id"]
                      and (family["source"], family["source_segment_index"]) == key
                      and family["branch_state"] == branch
                      and family["describes_branch_state_not_domain_nonemptiness"] is True)
        verifier.need("constant_original_flux_density_speed", Q(family["flux_veh_per_s"]) == rate
                      and Q(family["density_veh_per_m"]) == density
                      and Q(family["speed_m_per_s"]) == (v if source == "F" else -w)
                      and 0 <= rate <= (demand if source == "F" else capacity))
        verifier.constant_count += 1
    for family, key in zip(bands["families"], gradient_keys):
        lo, hi, poly = curves[key[0]].pieces[key[1]]
        check_interval(family["source_interval"], (lo, hi), width, verifier, "old_gradient_source_interval_binding")
        coefficients(family["cumulative_coefficients"], poly, verifier, "old_gradient_source_polynomial_binding")
        coefficients(family["rate_coefficients"], derivative(poly), verifier, "old_gradient_rate_polynomial_binding")

    equality_pairs = {}
    verifier.need("all_existing_equality_patch_bindings_present",
                  len(coverage["equality_patch_bindings"]) == len(graph["patches"]))
    for row, patch in zip(coverage["equality_patch_bindings"], graph["patches"]):
        verifier.time()
        fi, gi = patch["entering_source_segment_index"], patch["exiting_source_segment_index"]
        fpoly, gpoly = curves["F"].pieces[fi][2], curves["G"].pieces[gi][2]
        p, q = minus((Q(0), capacity, Q(0)), fpoly), minus((Q(0), capacity, Q(0)), gpoly)
        coefficients(patch["P_coefficients"], p, verifier, "old_equality_F_polynomial_binding")
        coefficients(patch["Q_coefficients"], q, verifier, "old_equality_G_polynomial_binding")
        verifier.need("new_equality_binding_preserves_platform_and_location", row == {
            "patch_id": patch["patch_id"], "F_source_owner": owners[("F", fi)],
            "G_source_owner": owners[("G", gi)], "Q_plateau": patch["Q_plateau"],
            "location": patch["location"], "interface_kind": patch["interface_kind"]}
            and patch["Q_plateau"] is (q[1] == 0 and q[2] == 0))
        equality_pairs.setdefault((fi, gi), []).append(patch["patch_id"])

    expected_knots = [(source, index) for source in ("F", "G")
                      for index in range(1, len(curves[source].pieces))]
    verifier.need("original_cut_catalog_for_new_owner_bindings", len(lineage["source_knots"]) == len(expected_knots)
                  and len(coverage["jump_bindings"]) == len(expected_knots))
    contacts = {(source, row["source_cut_index"]): {"collection": source + "_contacts", "index": index}
                for source in ("F", "G") for index, row in enumerate(lineage[source + "_contacts"])}
    for binding, knot, key in zip(coverage["jump_bindings"], lineage["source_knots"], expected_knots):
        verifier.time()
        source, index = key
        verifier.need("old_cut_original_source_index_binding", (knot["source"], knot["cut_index"]) == key
                      and knot["left_source_segment_index"] == index - 1
                      and knot["right_source_segment_index"] == index)
        verifier.need("old_cut_exact_source_time_binding", verifier.endpoint(knot["time_s"], width)
                      == curves[source].pieces[index][0])
        coefficients(knot["left_rate_coefficients"], derivative(curves[source].pieces[index - 1][2]),
                     verifier, "old_cut_left_rate_binding")
        coefficients(knot["right_rate_coefficients"], derivative(curves[source].pieces[index][2]),
                     verifier, "old_cut_right_rate_binding")
        contact = contacts.get(key) if knot["kind"] == "density_rate_jump" else None
        verifier.need("new_jump_and_gradient_knot_owner_bindings", binding == {
            "source": source, "cut_index": index, "kind": knot["kind"],
            "left_source_owner": owners[(source, index - 1)],
            "right_source_owner": owners[(source, index)], "existing_contact_ref": contact}
            and (knot["kind"] != "density_rate_jump" or contact is not None))

    alpha, beta, scale = v / (v + w), w / (v + w), v * w / (v + w)
    time_coefficients = (beta * tb, alpha, beta)
    space_coefficients = (scale * tb, -scale, scale)
    physical = {"tau_nonnegative": True, "eta_nonnegative": True, "strict_space": True,
                "space_m": ["0", str(length)], "time_s": ["0", str(horizon)],
                "time_lower_inclusive": False, "time_upper_inclusive": True,
                "time_coefficients": list(map(str, time_coefficients)),
                "space_coefficients": list(map(str, space_coefficients))}
    g_starts = [row[0] for row in curves["G"].pieces]
    g_ends = [row[1] for row in curves["G"].pieces]
    reachable_pairs, examinations = [], 0
    for fi, (flo, fhi, fpoly) in enumerate(curves["F"].pieces):
        verifier.time()
        begin = bisect_right(g_ends, flo.shifted(-tb))
        end = bisect_left(g_starts, fhi.shifted(tf))
        for gi in range(begin, end):
            verifier.time()
            examinations += 1
            if owners[("F", fi)]["kind"] == owners[("G", gi)]["kind"] == "gradient":
                continue
            glo, ghi, _ = curves["G"].pieces[gi]
            if physical_pair_reachable((flo, fhi), (glo, ghi), length, v, w, horizon):
                reachable_pairs.append((fi, gi))
    verifier.pair_examinations += examinations
    verifier.need("all_physically_reachable_constant_or_mixed_source_pairs", len(coverage["candidate_cells"]) == len(reachable_pairs))
    for index, (cell, (fi, gi)) in enumerate(zip(coverage["candidate_cells"], reachable_pairs)):
        verifier.time()
        flo, fhi, fpoly = curves["F"].pieces[fi]
        glo, ghi, gpoly = curves["G"].pieces[gi]
        fo, go = owners[("F", fi)], owners[("G", gi)]
        verifier.need("candidate_cell_original_pair_and_order", cell["cell_id"] == index
                      and cell["entering_source_segment_index"] == fi and cell["exiting_source_segment_index"] == gi)
        for name, expected in (("tau_domain", (flo, fhi)), ("eta_domain", (glo, ghi))):
            check_interval(cell[name], expected, width, verifier, "candidate_original_half_open_rectangle")
            verifier.need("candidate_rectangle_right_source_trace", cell[name]["lower_inclusive"] is True
                          and cell[name]["upper_inclusive"] is False)
        coefficients(cell["P_coefficients"], minus((Q(0), capacity, Q(0)), fpoly), verifier, "candidate_original_P")
        coefficients(cell["Q_coefficients"], minus((Q(0), capacity, Q(0)), gpoly), verifier, "candidate_original_Q")
        verifier.need("candidate_exact_physical_causal_and_horizon_domain", cell["physical_domain"] == physical
                      and Q(cell["equality_offset"]) == capacity * tf)
        verifier.need("candidate_strict_sign_domains_not_nonempty_wave_claim", cell["sign_subsets_may_be_empty"] is True
                      and cell["new_constant_regions"] == {
                          "free": {"predicate": "D<0", "source_owner": fo} if fo["kind"] == "constant" else None,
                          "receiving_branch": {"predicate": "D>0", "source_owner": go}
                          if go["kind"] == "constant" else None}
                      and cell["existing_gradient_source_refs"] == {
                          "F": fo if fo["kind"] == "gradient" else None,
                          "G": go if go["kind"] == "gradient" else None})
        verifier.need("candidate_D_zero_preserves_every_original_same_pair_patch",
                      cell["existing_equal_value_patch_ids"] == equality_pairs.get((fi, gi), []))
        verifier.pair_count += 1

    early_indices = [index for index, (lo, hi, _) in enumerate(curves["F"].pieces)
                     if early_F_reachable((lo, hi), tb, horizon)]
    verifier.need("all_causal_single_F_cells_before_eta_zero", len(coverage["early_F_cells"]) == len(early_indices))
    for row, index in zip(coverage["early_F_cells"], early_indices):
        lo, hi, _ = curves["F"].pieces[index]
        expected = max(lo, Endpoint.rational(0)), min(hi, Endpoint.rational(min(tb, horizon)))
        check_interval(row["tau_domain"], expected, width, verifier, "early_F_exact_clipped_original_source_interval")
        verifier.need("early_F_half_open_and_single_causal_source", row["source_segment_index"] == index
                      and row["source_owner"] == owners[("F", index)]
                      and row["tau_domain"]["lower_inclusive"] is True
                      and row["tau_domain"]["upper_inclusive"] is False
                      and tuple(map(Q, row["eta_lower_affine"])) == (-tb, Q(1))
                      and Q(row["eta_upper"]) == 0 and row["strict_eta_bounds"] is True
                      and Q(row["time_upper_s"]) == horizon
                      and tuple(map(Q, row["time_coefficients"])) == time_coefficients
                      and tuple(map(Q, row["space_coefficients"])) == space_coefficients
                      and row["sole_causal_boundary_source"] == "F")
    initial = coverage["initial_empty_domain"]
    verifier.need("initial_empty_only_negative_tau_and_original_arrival_reference", initial == {
        "tau_strictly_negative": True, "cumulative_vehicles": "0",
        "physical_domain": {"strict_space": True, "space_m": ["0", str(length)],
                            "time_s": ["0", str(horizon)], "time_lower_inclusive": False,
                            "time_upper_inclusive": True},
        "existing_initial_arrival_line": graph["initial_arrival_line"]}
        and lineage["initial_arrival_line"] == bands["initial_arrival_line"] == graph["initial_arrival_line"])
    counts = {"original_source_pieces": len(all_keys), "constant_source_pieces": len(constant_keys),
              "referenced_gradient_source_pieces": len(gradient_keys),
              "candidate_source_pair_cells": len(reachable_pairs), "early_single_F_cells": len(early_indices),
              "referenced_equal_value_patches": len(graph["patches"]),
              "referenced_critical_coedges": sum(row["Q_plateau"] for row in graph["patches"]),
              "referenced_source_cuts": len(expected_knots)}
    verifier.need("new_coverage_counts_match_independent_catalogs", coverage["counts"] == counts)
    budget = coverage["budget"]
    new_events = (len(gradient_keys) + len(all_keys) + len(constant_keys) + len(graph["patches"])
                  + len(expected_knots) + 1 + examinations + len(reachable_pairs) + len(early_indices))
    verifier.need("new_source_field_budget_no_new_roots", budget["maximum_events"] == 20000
                  and budget["maximum_seconds"] == 60 and budget["new_root_events"] == 0
                  and budget["analytic_events"] == new_events <= 20000
                  and 0 <= budget["elapsed_seconds"] <= 60)
    return {"source_field_coverage_independently_verified": True,
            "full_source_wave_lineage_independently_verified": False,
            "counts": counts, "pair_examinations": examinations,
            "sign_subsets_may_be_empty": True, "catalog_counts_are_wave_counts": False,
            "completed_whole_geometry_reanalysed": False,
            "completed_finite_contacts_reanalysed": False,
            "completed_gradient_bands_reanalysed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("coverage", "bands", "lineage", "graph", "evidence", "config", "output", "summary"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("real source-field coverage readout is server-only")
    if args.output.exists() or args.summary.exists():
        raise FileExistsError("preserve the existing independent source-field readout")
    import resource
    import signal
    verifier, arms, error = CoverageReadout(), {}, None

    def alarm(_signum, _frame):
        verifier.time()
        if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 512 * 1024:
            raise RuntimeError("independent source-field readout exceeded 512 MiB peak RSS")

    signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, 0.25, 0.25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        root = Path(__file__).resolve().parents[1]
        base = json.loads((root / config["base_design_path"]).read_text(encoding="utf-8"))
        prior_designs = {
            key: json.loads((root / config[key + "_design_path"]).read_text(encoding="utf-8"))
            for key in ("geometry", "jump", "bands")
        }
        inputs = {key: json.loads(getattr(args, key).read_text(encoding="utf-8"))
                  for key in ("coverage", "bands", "lineage", "graph", "evidence")}
        verifier.need("registered_new_source_field_scope", config["scope"] == inputs["coverage"]["scope"]
                      == "T1_EXISTING_BOUNDARY_SINGLE_LINK_SOURCE_FIELD_COVERAGE_DEVELOPMENT_ONLY")
        verifier.need("registered_existing_input_scopes", inputs["evidence"]["scope"] == base["scope"]
                      and inputs["graph"]["scope"] == prior_designs["geometry"]["scope"]
                      and inputs["lineage"]["scope"] == prior_designs["jump"]["scope"]
                      and inputs["bands"]["scope"] == prior_designs["bands"]["scope"])
        boundary_summary_path = args.evidence.parent / "run-summary.json"
        boundary_summary = json.loads(boundary_summary_path.read_text(encoding="utf-8"))
        check_registered_sources(inputs, config, boundary_summary, args.evidence, verifier)
        verifier.need("registered_two_existing_arms", config["arms"] == ["NO_EVENT", "EVENT_RECOVERY"]
                      and all(list(record["arms"]) == config["arms"] for record in inputs.values()))
        verifier.need("no_traffic_evolution_or_wave_lineage_claim", inputs["coverage"][
            "traffic_evolution_executed"] is False)
        budget = config["budget"]
        verifier.need("registered_independent_total_budget", budget["maximum_independent_readout_wall_seconds"] == 60
                      and budget["maximum_peak_rss_mib"] == 512 and budget["threads"] == 1
                      and budget["maximum_segments_and_root_events_per_arm"] == 20000)
        representation = config["representation"]
        verifier.need("registered_exact_candidate_semantics", representation["source_selection"] ==
                      "ORIGINAL_CUMULATIVE_POLYNOMIAL_HAS_ZERO_QUADRATIC_COEFFICIENT"
                      and representation["source_interval_convention"] ==
                      "HALF_OPEN_RIGHT_TRACE_WITH_TERMINAL_LEFT_TRACE"
                      and representation["candidate_domain_is_asserted_nonempty"] is False
                      and representation["candidate_domain_count_is_wave_count"] is False
                      and representation["full_source_wave_lineage_closed"] is False)
        for arm_id in config["arms"]:
            arms[arm_id] = analyse_arm(
                *(inputs[key]["arms"][arm_id] for key in ("coverage", "bands", "lineage", "graph", "evidence")),
                base, config, verifier,
            )
        alarm(None, None)
    except (ValueError, KeyError, IndexError, TypeError, RuntimeError, MemoryError, OSError) as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    passed = error is None and all(verifier.checks.values()) and set(arms) == {"NO_EVENT", "EVENT_RECOVERY"}
    result = {
        "scope": "INDEPENDENT_SINGLE_LINK_SOURCE_FIELD_COVERAGE_NOT_TRAFFIC_EVOLUTION",
        "all_source_field_coverage_checks_passed": passed,
        "source_field_coverage_independently_verified": passed,
        "full_source_wave_lineage_independently_verified": False,
        "full_source_wave_lineage_closed": False,
        "scientific_status": "SOURCE_FIELD_COVERAGE_COMPLETED_WAVE_LINEAGE_PARTIAL"
        if passed else "SOURCE_FIELD_COVERAGE_UNRESOLVED",
        "input_source": {key + "_path": str(getattr(args, key))
                         for key in ("coverage", "bands", "lineage", "graph", "evidence", "config")},
        "checks": verifier.checks,
        "source_catalog_count": verifier.source_count,
        "constant_source_family_count": verifier.constant_count,
        "candidate_cell_count": verifier.pair_count,
        "pair_examinations": verifier.pair_examinations,
        "arms": arms,
        "elapsed_seconds": monotonic() - verifier.started,
        "failures": verifier.failures,
        "error": error,
        "environment": {
            "hostname": platform.node(), "python_executable": sys.executable,
            "python": sys.version, "pid": os.getpid(), "ppid": os.getppid(),
            "cpu_affinity": sorted(os.sched_getaffinity(0)), "numpy_used": False,
            "analysis_allocation_id": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
            "maximum_peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
            "thread_environment": {key: os.environ.get(key) for key in (
                "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                "PYTHONNOUSERSITE", "PYTHONHASHSEED")},
        },
    }
    result["input_source"]["boundary_summary_path"] = str(args.evidence.parent / "run-summary.json")
    write_new(args.output, result)
    summary = {key: result[key] for key in (
        "scope", "all_source_field_coverage_checks_passed", "source_field_coverage_independently_verified",
        "full_source_wave_lineage_independently_verified", "full_source_wave_lineage_closed",
        "scientific_status", "source_catalog_count", "constant_source_family_count", "candidate_cell_count",
        "pair_examinations", "arms", "elapsed_seconds", "failures", "error", "environment")}
    write_new(args.summary, summary)
    print(json.dumps({key: summary[key] for key in (
        "all_source_field_coverage_checks_passed", "constant_source_family_count",
        "candidate_cell_count", "elapsed_seconds", "error")}))
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
