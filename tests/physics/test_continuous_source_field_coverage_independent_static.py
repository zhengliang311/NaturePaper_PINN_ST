"""Literal finite-domain fixtures, not traffic or existing server evidence."""

from pathlib import Path
from copy import deepcopy
import sys

import pytest

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_t1_continuous_source_field_coverage as independent  # noqa: E402
from analyze_t1_continuous_boundary_evidence import endpoint_certificate  # noqa: E402

Q, E = independent.Q, independent.Endpoint


def interval(lo, hi):
    return E.rational(lo), E.rational(hi)


def reachable(f, g, horizon):
    return independent.physical_pair_reachable(f, g, Q(10), Q(5), Q(2), Q(horizon))


def test_source_upper_ends_do_not_create_a_boundary_only_pair():
    assert reachable(interval(0, 6), interval(0, 3), 6)
    assert not reachable(interval(0, 1), interval(3, 4), 6)
    assert not reachable(interval(7, 8), interval(0, 2), 10)


def test_included_horizon_keeps_an_exact_interior_terminal_point():
    assert reachable(interval(1, 2), interval(1, 2), Q(17, 7))
    assert not reachable(interval(1, 2), interval(1, 2), Q(17, 7) - Q(1, 10**20))


def test_horizon_equality_on_strict_space_edge_is_not_reachable():
    assert not reachable(interval(5, 6), interval(0, 1), 5)
    assert reachable(interval(5, 6), interval(0, 1), 6)
    assert not reachable(interval(0, 1), interval(2, 3), 2)
    assert reachable(interval(0, 1), interval(2, 3), 3)


def test_two_quadratic_endpoints_are_compared_exactly_not_by_box_centres():
    f = E(Q(0), Q(2), 1), E.rational(3)
    g = E(Q(0), Q(3), 1), E.rational(3)
    assert reachable(f, g, 3)
    assert not reachable(f, g, 2)


def test_early_single_F_domain_is_strict_at_both_causal_and_horizon_ends():
    assert independent.early_F_reachable(interval(0, 2), Q(5), Q(6))
    assert not independent.early_F_reachable(interval(5, 6), Q(5), Q(6))
    assert not independent.early_F_reachable(interval(4, 6), Q(5), Q(4))


WIDTH = Q(1, 10**12)


def source_interval(lo, hi):
    return {"start_s": endpoint_certificate(E.rational(lo), WIDTH),
            "end_s": endpoint_certificate(E.rational(hi), WIDTH),
            "lower_inclusive": True, "upper_inclusive": False}


def literal_fixture(mixed=False):
    """Hand-declared finite sources; no geometry/contact/core constructor."""
    pieces = {
        "F": [(Q(0), Q(6), (Q(0), Q(1, 2), Q(0)))],
        "G": [(Q(0), Q(4), (Q(0), Q(0), Q(0))),
              (Q(4), Q(5), (Q(-4), Q(1), Q(0))),
              (Q(5), Q(6), (Q(-3, 2), Q(1, 2), Q(0)))],
    }
    if mixed:
        pieces["F"] = [(Q(0), Q(4), (Q(0), Q(1, 2), Q(0))),
                       (Q(4), Q(6), (Q(-2), Q(3, 2), Q(-1, 8)))]
        pieces["G"][1] = Q(4), Q(5), (Q(8), Q(-4), Q(1, 2))
        pieces["G"][2] = Q(5), Q(6), (Q(-2), Q(1, 2), Q(0))
    initial = {"t_domain": ["0", "2"], "x_of_t_coefficients": ["0", "5"],
               "t_upper_inclusive": False}
    evidence = {}
    bands = {"gradient_characteristic_bands_closed": True, "full_source_wave_lineage_closed": False,
             "families": [], "initial_arrival_line": initial}
    coverage = {"status": "SINGLE_LINK_SOURCE_FIELD_COVERAGE_CLOSED_FULL_SOURCE_LINEAGE_PARTIAL",
                "error": None, "complete_single_link_source_field_coverage_closed": True,
                "full_source_wave_lineage_closed": False, "source_catalog": [],
                "constant_families": [], "candidate_cells": [], "early_F_cells": [],
                "equality_patch_bindings": [], "jump_bindings": []}
    owners = {}
    for source in ("F", "G"):
        evidence["entering_segments" if source == "F" else "exiting_segments"] = []
        for index, (lo, hi, poly) in enumerate(pieces[source]):
            domain = source_interval(lo, hi)
            evidence["entering_segments" if source == "F" else "exiting_segments"].append(
                {"start_s": domain["start_s"], "end_s": domain["end_s"],
                 "global_coefficients": list(map(str, poly))})
            if poly[2]:
                owner = {"kind": "gradient", "family_id": len(bands["families"])}
                bands["families"].append({"family_id": owner["family_id"], "source": source,
                    "source_segment_index": index, "source_interval": domain,
                    "cumulative_coefficients": list(map(str, poly)),
                    "rate_coefficients": list(map(str, independent.derivative(poly)))})
            else:
                owner = {"kind": "constant", "family_id": len(coverage["constant_families"])}
                rate = poly[1]
                density = rate / 5 if source == "F" else Q(7, 10) - rate / 2
                coverage["constant_families"].append({"family_id": owner["family_id"],
                    "source": source, "source_segment_index": index, "flux_veh_per_s": str(rate),
                    "density_veh_per_m": str(density), "speed_m_per_s": "5" if source == "F" else "-2",
                    "branch_state": "free_flow" if source == "F" else "critical" if rate == 1 else "congested",
                    "describes_branch_state_not_domain_nonemptiness": True})
            owners[source, index] = owner
            coverage["source_catalog"].append({"source": source, "source_segment_index": index,
                "source_interval": domain, "cumulative_coefficients": list(map(str, poly)), "owner": owner})
    graph = {"equality_graph_closed": True, "physical_location_classification_closed": True,
             "initial_arrival_line": initial, "patches": []}
    equality_pairs = {}
    for gi in range(3):
        fi = 1 if mixed and gi == 2 else 0
        p = independent.minus((Q(0), Q(1), Q(0)), pieces["F"][fi][2])
        q = independent.minus((Q(0), Q(1), Q(0)), pieces["G"][gi][2])
        plateau = q[1] == q[2] == 0
        patch = {"patch_id": gi, "entering_source_segment_index": fi,
                 "exiting_source_segment_index": gi, "P_coefficients": list(map(str, p)),
                 "Q_coefficients": list(map(str, q)), "Q_plateau": plateau,
                 "location": "interior", "interface_kind": "critical_coedge" if plateau else "shock"}
        graph["patches"].append(patch)
        coverage["equality_patch_bindings"].append({"patch_id": gi, "F_source_owner": owners["F", fi],
            "G_source_owner": owners["G", gi], "Q_plateau": plateau,
            "location": "interior", "interface_kind": patch["interface_kind"]})
        equality_pairs[fi, gi] = [gi]
    lineage = {"finite_jump_contacts_closed": True, "full_source_wave_lineage_closed": False,
               "initial_arrival_line": initial, "source_knots": [], "F_contacts": [], "G_contacts": []}
    for source in ("F", "G"):
        for index in range(1, len(pieces[source])):
            kind = "gradient_only_knot" if mixed and index == 1 else "density_rate_jump"
            contact = None
            if kind == "density_rate_jump":
                collection = source + "_contacts"
                contact = {"collection": collection, "index": len(lineage[collection])}
                lineage[collection].append({"source_cut_index": index})
            lineage["source_knots"].append({"source": source, "cut_index": index,
                "left_source_segment_index": index - 1, "right_source_segment_index": index,
                "time_s": endpoint_certificate(E.rational(pieces[source][index][0]), WIDTH), "kind": kind,
                "left_rate_coefficients": list(map(str, independent.derivative(pieces[source][index - 1][2]))),
                "right_rate_coefficients": list(map(str, independent.derivative(pieces[source][index][2])))})
            coverage["jump_bindings"].append({"source": source, "cut_index": index, "kind": kind,
                "left_source_owner": owners[source, index - 1], "right_source_owner": owners[source, index],
                "existing_contact_ref": contact})
    physical = {"tau_nonnegative": True, "eta_nonnegative": True, "strict_space": True,
                "space_m": ["0", "10"], "time_s": ["0", "6"],
                "time_lower_inclusive": False, "time_upper_inclusive": True,
                "time_coefficients": ["10/7", "5/7", "2/7"],
                "space_coefficients": ["50/7", "-10/7", "10/7"]}
    pairs = [(0, 0), (0, 1), (0, 2)] if not mixed else [(0, 0), (0, 1), (0, 2), (1, 0), (1, 2)]
    for cell_id, (fi, gi) in enumerate(pairs):
        f, g = pieces["F"][fi], pieces["G"][gi]
        fo, go = owners["F", fi], owners["G", gi]
        coverage["candidate_cells"].append({"cell_id": cell_id,
            "entering_source_segment_index": fi, "exiting_source_segment_index": gi,
            "tau_domain": source_interval(f[0], f[1]), "eta_domain": source_interval(g[0], g[1]),
            "P_coefficients": list(map(str, independent.minus((Q(0), Q(1), Q(0)), f[2]))),
            "Q_coefficients": list(map(str, independent.minus((Q(0), Q(1), Q(0)), g[2]))),
            "equality_offset": "2", "physical_domain": physical,
            "new_constant_regions": {"free": {"predicate": "D<0", "source_owner": fo}
                if fo["kind"] == "constant" else None,
                "receiving_branch": {"predicate": "D>0", "source_owner": go}
                if go["kind"] == "constant" else None},
            "existing_gradient_source_refs": {"F": fo if fo["kind"] == "gradient" else None,
                                              "G": go if go["kind"] == "gradient" else None},
            "existing_equal_value_patch_ids": equality_pairs.get((fi, gi), []),
            "sign_subsets_may_be_empty": True})
    for index, (lo, hi, _) in enumerate(pieces["F"]):
        coverage["early_F_cells"].append({"source_segment_index": index, "source_owner": owners["F", index],
            "tau_domain": source_interval(lo, min(hi, Q(5))), "eta_lower_affine": ["-5", "1"],
            "eta_upper": "0", "strict_eta_bounds": True, "time_upper_s": "6",
            "time_coefficients": physical["time_coefficients"], "space_coefficients": physical["space_coefficients"],
            "sole_causal_boundary_source": "F"})
    coverage["initial_empty_domain"] = {"tau_strictly_negative": True, "cumulative_vehicles": "0",
        "physical_domain": {"strict_space": True, "space_m": ["0", "10"], "time_s": ["0", "6"],
                            "time_lower_inclusive": False, "time_upper_inclusive": True},
        "existing_initial_arrival_line": initial}
    coverage["counts"] = {"original_source_pieces": 5 if mixed else 4,
        "constant_source_pieces": 3 if mixed else 4, "referenced_gradient_source_pieces": 2 if mixed else 0,
        "candidate_source_pair_cells": len(pairs), "early_single_F_cells": 2 if mixed else 1,
        "referenced_equal_value_patches": 3, "referenced_critical_coedges": 0 if mixed else 1,
        "referenced_source_cuts": 3 if mixed else 2}
    coverage["budget"] = {"maximum_events": 20000, "maximum_seconds": 60, "new_root_events": 0,
                          "elapsed_seconds": 0.0, "analytic_events": 30 if mixed else 21}
    base = {"link": {"length_m": "10", "free_flow_speed_m_per_s": "5",
                     "backward_wave_speed_m_per_s": "2", "jam_density_veh_per_m": "7/10"},
            "demand_capacity_fraction": "1/2", "horizon_seconds": "6",
            "representation": {"maximum_time_root_enclosure_width_seconds": str(WIDTH)}}
    return coverage, bands, lineage, graph, evidence, base, {}


def read_literal(values):
    verifier = independent.CoverageReadout()
    result = independent.analyse_arm(*values, verifier)
    assert all(verifier.checks.values())
    return result


def test_all_constant_catalog_covers_zero_prearrival_G_and_critical_G_without_activity_claim():
    values = literal_fixture()
    result = read_literal(values)
    assert result["counts"]["candidate_source_pair_cells"] == 3
    assert values[0]["constant_families"][2]["branch_state"] == "critical"
    assert values[0]["candidate_cells"][0]["sign_subsets_may_be_empty"] is True
    assert result["full_source_wave_lineage_independently_verified"] is False


def test_mixed_sources_and_both_gradient_pair_use_the_existing_owners_only():
    values = literal_fixture(mixed=True)
    result = read_literal(values)
    assert result["counts"]["referenced_gradient_source_pieces"] == 2
    assert result["counts"]["candidate_source_pair_cells"] == 5
    assert result["completed_gradient_bands_reanalysed"] is False
    assert not any(row["entering_source_segment_index"] == row["exiting_source_segment_index"] == 1
                   for row in values[0]["candidate_cells"])


@pytest.mark.parametrize("mutation,condition", [
    ("missing_cell", "all_physically_reachable_constant_or_mixed_source_pairs"),
    ("wrong_predicate", "candidate_strict_sign_domains_not_nonempty_wave_claim"),
    ("wrong_P", "candidate_original_P"),
    ("closed_source_upper", "candidate_rectangle_right_source_trace"),
    ("invent_activity", "candidate_strict_sign_domains_not_nonempty_wave_claim"),
    ("missing_early_F", "all_causal_single_F_cells_before_eta_zero"),
    ("wrong_equality_owner", "new_equality_binding_preserves_platform_and_location"),
])
def test_incomplete_or_changed_new_domains_fail_exactly(mutation, condition):
    values = list(literal_fixture(mixed=True))
    values[0] = deepcopy(values[0])
    row = values[0]
    if mutation == "missing_cell":
        row["candidate_cells"].pop(1)
    elif mutation == "wrong_predicate":
        row["candidate_cells"][0]["new_constant_regions"]["free"]["predicate"] = "D<=0"
    elif mutation == "wrong_P":
        row["candidate_cells"][0]["P_coefficients"][0] = "1/100000000000000000000"
    elif mutation == "closed_source_upper":
        row["candidate_cells"][0]["tau_domain"]["upper_inclusive"] = True
    elif mutation == "invent_activity":
        row["candidate_cells"][0]["sign_subsets_may_be_empty"] = False
    elif mutation == "missing_early_F":
        row["early_F_cells"].pop()
    else:
        row["equality_patch_bindings"][0]["F_source_owner"] = {"kind": "gradient", "family_id": 0}
    with pytest.raises(ValueError, match=condition):
        independent.analyse_arm(*values, independent.CoverageReadout())


def test_capacity_G_is_not_relabelled_strictly_congested():
    values = list(literal_fixture())
    values[0] = deepcopy(values[0])
    values[0]["constant_families"][2]["branch_state"] = "congested"
    with pytest.raises(ValueError, match="constant_source_identity_and_branch_not_activity"):
        independent.analyse_arm(*values, independent.CoverageReadout())


def test_missing_gradient_owner_is_not_rescued_by_the_constant_catalog():
    values = list(literal_fixture(mixed=True))
    values[1] = deepcopy(values[1])
    values[1]["families"].pop()
    with pytest.raises(ValueError, match="original_constant_gradient_partition_exhaustive_and_disjoint"):
        independent.analyse_arm(*values, independent.CoverageReadout())


@pytest.mark.parametrize("mutation,condition", [
    ("catalog_owner", "new_catalog_original_source_identity"),
    ("density", "constant_original_flux_density_speed"),
])
def test_wrong_source_directory_or_density_is_not_a_coverage_certificate(mutation, condition):
    values = list(literal_fixture())
    values[0] = deepcopy(values[0])
    if mutation == "catalog_owner":
        values[0]["source_catalog"][0]["owner"] = {"kind": "constant", "family_id": 1}
    else:
        values[0]["constant_families"][0]["density_veh_per_m"] = "0"
    with pytest.raises(ValueError, match=condition):
        independent.analyse_arm(*values, independent.CoverageReadout())

