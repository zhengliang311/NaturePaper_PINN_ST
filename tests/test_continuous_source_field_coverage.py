"""Hand-prescribed finite pieces and source bindings; no traffic evolution."""

import importlib.util
from copy import deepcopy
from fractions import Fraction as Q
from pathlib import Path
import sys
from types import ModuleType


DIRECTORY = Path(__file__).parents[1] / "src" / "cascade_pinn" / "physics"
PACKAGE = "continuous_source_field_coverage_static_package"
package = ModuleType(PACKAGE)
package.__path__ = [str(DIRECTORY)]
sys.modules[PACKAGE] = package


def load(stem):
    name = f"{PACKAGE}.{stem}"
    spec = importlib.util.spec_from_file_location(name, DIRECTORY / f"{stem}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


core = load("continuous_signal_link")
geom = load("continuous_interface_geometry")
coverage = load("continuous_source_field_coverage")
P = core.Polynomial
LINK = core.TriangularLink(Q(500), Q(125, 9), Q(25, 6), Q(3, 20))
C, D = LINK.capacity, LINK.capacity * Q(3, 8)
WIDTH = Q(1, 10 ** 12)


def curve(pieces):
    result = core.Curve()
    for lo, hi, polynomial in pieces:
        result.append(core.Segment(Q(lo), Q(hi), polynomial))
    return result


def metadata(f, g, patch_sources):
    """Only the minimal pre-certified source references consumed by the API."""
    graph = {"equality_graph_closed": True, "physical_location_classification_closed": True,
             "patches": []}
    for index, (fi, gi, location) in enumerate(patch_sources):
        plateau = g.segments[gi].polynomial.derivative() == P(C)
        graph["patches"].append({
            "patch_id": index, "entering_source_segment_index": fi,
            "exiting_source_segment_index": gi, "Q_plateau": plateau,
            "location": location,
            "interface_kind": "free_critical_contact" if plateau else "free_congested_queue_front",
        })
    jumps = {"finite_jump_contacts_closed": True,
             "source_knots": [], "F_contacts": [], "G_contacts": [],
             "initial_arrival_line": {"t_domain": ["0", "36"], "x_of_t_coefficients": ["0", "125/9"]}}
    gradient = {"gradient_characteristic_bands_closed": True, "families": []}
    for source, boundary in (("F", f), ("G", g)):
        for index, segment in enumerate(boundary.segments):
            if segment.polynomial.c2:
                gradient["families"].append({
                    "family_id": len(gradient["families"]), "source": source,
                    "source_segment_index": index, "source_interval": {
                        "start_s": core.time_record(segment.start, WIDTH),
                        "end_s": core.time_record(segment.end, WIDTH)},
                    "cumulative_coefficients": segment.polynomial.record(),
                })
            if not index:
                continue
            delta = segment.polynomial.derivative() - boundary.segments[index - 1].polynomial.derivative()
            kind = ("density_rate_jump" if delta.sign_at(segment.start) else
                    "unchanged_rate_cut" if delta == P() else "gradient_only_knot")
            jumps["source_knots"].append({
                "source": source, "cut_index": index,
                "left_source_segment_index": index - 1, "right_source_segment_index": index,
                "kind": kind,
            })
            if kind == "density_rate_jump":
                jumps[source + "_contacts"].append({"source_cut_index": index})
    return graph, jumps, gradient


def constant_pieces():
    f = curve([(0, 100, P(Q(0), D))])
    clear = Q(372, 5)
    g = curve([(0, 60, P()), (60, clear, P(-60 * C, C)),
               (clear, 100, P(-36 * D, D))])
    return f, g


def mixed_pieces():
    kappa = D / 40
    f = curve([(0, 416, P(Q(0), D)), (416, 420, P(75)),
               (420, 440, P(75 + 420 ** 2 * kappa, -840 * kappa, kappa)),
               (440, 460, P(75 - 430 * D, D))])
    g = curve([(0, 300, P()), (300, 320, P(300 ** 2 * kappa, -600 * kappa, kappa)),
               (320, 460, P(-310 * D, D))])
    return f, g


def build(f, g, horizon, patch_sources=(), **kwargs):
    graph, jumps, gradient = metadata(f, g, patch_sources)
    return coverage.build_constant_source_coverage(LINK, D, f, g, graph, jumps, gradient,
                                                   Q(horizon), **kwargs), graph, jumps, gradient


def test_constant_source_directory_and_critical_branch_not_queue_count():
    result, _, _, _ = build(*constant_pieces(), 100,
                           [(0, 0, "interior"), (0, 1, "interior"), (0, 2, "downstream_boundary")])
    assert result["complete_single_link_source_field_coverage_closed"], result["error"]
    assert result["counts"]["constant_source_pieces"] == result["counts"]["original_source_pieces"] == 4
    critical = result["constant_families"][2]
    assert critical["source"] == "G" and critical["branch_state"] == "critical"
    assert Q(critical["density_veh_per_m"]) == C / LINK.free_speed_mps
    assert result["counts"]["referenced_critical_coedges"] == 1
    assert not result["full_source_wave_lineage_closed"]


def test_constant_gradient_pairs_and_original_index_partition_are_complete():
    result, _, _, gradient = build(*mixed_pieces(), 460, [(2, 1, "upstream_boundary")])
    assert result["complete_single_link_source_field_coverage_closed"], result["error"]
    assert len(result["source_catalog"]) == 7
    assert result["counts"]["constant_source_pieces"] == 5
    assert result["counts"]["referenced_gradient_source_pieces"] == len(gradient["families"]) == 2
    cells = {(r["entering_source_segment_index"], r["exiting_source_segment_index"]): r
             for r in result["candidate_cells"]}
    assert (0, 1) in cells and cells[(0, 1)]["existing_gradient_source_refs"]["G"]
    assert (2, 2) in cells and cells[(2, 2)]["existing_gradient_source_refs"]["F"]
    assert (2, 1) not in cells
    binding = result["equality_patch_bindings"][0]
    assert binding["F_source_owner"]["kind"] == binding["G_source_owner"]["kind"] == "gradient"


def test_early_common_causal_domain_is_not_discarded_before_free_travel_time():
    f = curve([(0, 30, P(Q(0), D))])
    g = curve([(0, 30, P())])
    result, _, _, _ = build(f, g, 30)
    assert result["complete_single_link_source_field_coverage_closed"]
    cell = result["candidate_cells"][0]
    # tau=eta=0 gives t=360/13<T_f and 0<x<L; G=0 does not make F-controlled road empty.
    assert Q(cell["physical_domain"]["time_coefficients"][0]) == Q(360, 13) < LINK.free_time
    assert cell["new_constant_regions"]["free"]["predicate"] == "D<0"
    assert cell["new_constant_regions"]["receiving_branch"]["predicate"] == "D>0"
    assert cell["sign_subsets_may_be_empty"] is True


def test_early_single_F_region_and_initial_empty_region_are_distinct():
    result, _, jumps, _ = build(*constant_pieces(), 100)
    empty = result["initial_empty_domain"]
    assert empty["tau_strictly_negative"] is True
    assert empty["existing_initial_arrival_line"] == jumps["initial_arrival_line"]
    early = result["early_F_cells"][0]
    assert early["eta_lower_affine"] == ["-120", "1"]
    assert early["eta_upper"] == "0" and early["strict_eta_bounds"]
    assert early["sole_causal_boundary_source"] == "F"
    assert geom._endpoint(early["tau_domain"]["end_s"]) == Q(100)


def test_sign_empty_candidate_is_retained_without_asserted_active_wave():
    f = curve([(0, 100, P(Q(0), D))])
    g = curve([(0, 36, P()), (36, 100, P(-36 * D, D))])
    result, _, _, _ = build(f, g, 100, [(0, 1, "downstream_boundary")])
    cell = next(r for r in result["candidate_cells"] if r["exiting_source_segment_index"] == 1)
    # D=(C-d)*(eta-tau-36)<0 throughout strict interior. D>0 candidate is empty.
    assert cell["sign_subsets_may_be_empty"]
    assert "actual_interior_band_exists" not in cell
    assert result["counts"]["candidate_source_pair_cells"] == 2


def test_existing_jump_directory_is_bound_without_reclassification():
    result, _, jumps, _ = build(*constant_pieces(), 100)
    assert len(result["jump_bindings"]) == len(jumps["source_knots"]) == 2
    for index, binding in enumerate(result["jump_bindings"]):
        assert binding["kind"] == "density_rate_jump"
        assert binding["existing_contact_ref"] == {"collection": "G_contacts", "index": index}


def test_exact_physical_rectangle_rejects_boundary_only_and_late_pairs():
    segment = lambda lo, hi: core.Segment(Q(lo), Q(hi), P())
    possible = coverage._physical_pair_possible
    assert not possible(segment(120, 130), segment(0, 1), LINK, Q(120))
    assert possible(segment(119, 130), segment(0, 1), LINK, Q(120))
    assert not possible(segment(200, 210), segment(100, 110), LINK, Q(150))
    assert not possible(segment(130, 140), segment(0, 10), LINK, Q(200))
    # At the minimum time an interior lower-lower point is admitted at t=H.
    assert possible(segment(0, 1), segment(0, 1), LINK, Q(360, 13))


def test_unrelated_exact_quadratic_endpoints_do_not_require_float_ordering():
    root2 = core.algebraic(Q(0), Q(2), 1)
    root3 = core.algebraic(Q(0), Q(3), 1)
    f = core.Segment(root2, core.affine_time(root2, offset=1), P())
    g = core.Segment(root3, core.affine_time(root3, offset=1), P())
    assert coverage._physical_pair_possible(f, g, LINK, Q(30))
    assert not coverage._physical_pair_possible(f, g, LINK, Q(28))


def test_missing_existing_gradient_owner_keeps_partial_and_returns_unresolved():
    f, g = mixed_pieces()
    graph, jumps, gradient = metadata(f, g, [])
    gradient = deepcopy(gradient)
    gradient["families"] = gradient["families"][1:]
    result = coverage.build_constant_source_coverage(LINK, D, f, g, graph, jumps, gradient, Q(460))
    assert result["status"] == "UNRESOLVED"
    assert "absent" in result["error"]
    assert len(result["source_catalog"]) == 2
    assert not result["complete_single_link_source_field_coverage_closed"]


def test_budget_stop_preserves_source_records_without_retry():
    result, _, _, _ = build(*constant_pieces(), 100, max_events=2)
    assert result["status"] == "UNRESOLVED"
    assert "budget exhausted" in result["error"]
    assert len(result["source_catalog"]) == len(result["constant_families"]) == 1
    assert result["budget"]["analytic_events"] == 2
    assert result["budget"]["new_root_events"] == 0
