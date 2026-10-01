"""Manual algebra and supplied-curve geometry fixtures; no traffic evolution.

No fixture reads registered evidence or calls solve_signal_link. The interface
fixture constructs geometry only from two explicitly prescribed polynomials.
"""

from __future__ import annotations

from copy import deepcopy
from fractions import Fraction as Q
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import analyze_t1_continuous_geometry_graph as independent  # noqa: E402
from analyze_t1_continuous_boundary_evidence import endpoint_certificate  # noqa: E402
from cascade_pinn.physics import continuous_interface_geometry as geometry  # noqa: E402
from cascade_pinn.physics import continuous_signal_link as core  # noqa: E402


EP = independent.Endpoint.rational
WIDTHS = (Q(1, 10 ** 12), Q(1, 10 ** 9))
LINK = (Q(10), Q(5), Q(2), Q(1))
P_LINEAR = (Q(0), Q(1, 2), Q(0))
Q_LINEAR = (Q(0), Q(1), Q(0))
DOMAIN = (EP(0), EP(10))


def rational_row(eta, tau, cause="fixed_eta", p=P_LINEAR, q=Q_LINEAR):
    eta, tau = Q(eta), Q(tau)
    time = (5 * tau + 2 * eta + 10) / 7
    space = (eta - tau + 5) / Q(7, 10)
    return {"cause": cause,
        "fixed_value": endpoint_certificate(EP(time if cause == "fixed_time" else eta), WIDTHS[0]),
        "parameter_anchor": {"coordinate": "eta", "value": endpoint_certificate(EP(eta), WIDTHS[0])},
        "isolating_box": {"tau_s": [str(tau)] * 2, "eta_s": [str(eta)] * 2,
                          "time_s": [str(time)] * 2, "space_m": [str(space)] * 2},
        "P_coefficients": list(map(str, p)), "Q_coefficients": list(map(str, q)),
        "inverse_source_segment_index": 0}


def parse(row, p=P_LINEAR, q=Q_LINEAR, verifier=None):
    return independent.parse_point(row, p, q, DOMAIN, DOMAIN, 0, 0, LINK, WIDTHS,
                                   verifier or independent.GeometryReadout())


def test_manual_endpoint_and_open_patch_boundary_classification():
    verifier = independent.GeometryReadout()
    start = parse(rational_row(2, 0, "fixed_time"), verifier=verifier)
    end = parse(rational_row(3, 2), verifier=verifier)
    assert start.time_compare(2) == 0 and start.location() == "downstream_boundary"
    assert end.space_compare(Q(60, 7)) == 0 and end.location() == "interior"
    assert start.compare_point(end, "tau") < 0 and start.compare_point(end, "eta") < 0
    assert independent.whole_patch_location(start, end, P_LINEAR, Q_LINEAR,
                                            DOMAIN, DOMAIN, LINK, verifier) == "interior"
    assert all(verifier.checks.values())


def test_manual_quadratic_roots_and_tangent_are_exact():
    for polynomial in ((Q(-2), Q(0), Q(1)), (Q(-1), Q(2), Q(0)), (Q(1), Q(-2), Q(1))):
        for root in independent.roots(polynomial):
            assert independent.polynomial_sign(polynomial, root) == 0
    assert len(independent.roots((Q(1), Q(-2), Q(1)))) == 1


def test_quartic_inverse_coordinate_is_certified_without_a_float_root():
    p = (Q(0), Q(1, 2), Q(1, 100))
    q = (Q(0), Q(3, 4), Q(1, 100))
    eta = independent.Endpoint(Q(6), Q(2), 1)
    target = independent.value_at(q, eta).shifted(-2)
    lo, hi = Q(0), Q(10)
    while hi - lo > Q(1, 10 ** 15):
        mid = (lo + hi) / 2
        if target.compare(independent.value_at(p, EP(mid))) > 0:
            lo = mid
        else:
            hi = mid
    el, eh = eta.bounds(64)
    tl, th = (5 * lo + 2 * el + 10) / 7, (5 * hi + 2 * eh + 10) / 7
    xl, xh = (el - hi + 5) / Q(7, 10), (eh - lo + 5) / Q(7, 10)
    row = {"cause": "fixed_eta", "fixed_value": endpoint_certificate(eta, WIDTHS[0]),
        "parameter_anchor": {"coordinate": "eta", "value": endpoint_certificate(eta, WIDTHS[0])},
        "P_coefficients": list(map(str, p)), "Q_coefficients": list(map(str, q)),
        "inverse_source_segment_index": 0,
        "isolating_box": {"tau_s": list(map(str, (lo, hi))), "eta_s": list(map(str, (el, eh))),
                          "time_s": list(map(str, (tl, th))), "space_m": list(map(str, (xl, xh)))}}
    point = parse(row, p, q)
    assert point.compare("tau", EP(lo)) >= 0 and point.compare("tau", EP(hi)) <= 0


def test_incorrect_inverse_bracket_is_rejected():
    row = rational_row(3, 2)
    row["isolating_box"]["tau_s"] = ["0", "1"]
    with pytest.raises(ValueError, match="retarded_coordinate_bracket"):
        parse(row)


def manual_curve_records(polynomial):
    return [{"start_s": endpoint_certificate(EP(0), WIDTHS[0]),
             "end_s": endpoint_certificate(EP(10), WIDTHS[0]),
             "global_coefficients": list(map(str, polynomial))}]


def manual_graph_and_inputs():
    # Prescribed F=t/2, G=0 on 0..10, link L=10/v=5/w=2/C=1.
    # No boundary dynamics, traffic solver, or registered arm is evaluated.
    rows_f = manual_curve_records((Q(0), Q(1, 2), Q(0)))
    rows_g = manual_curve_records((Q(0), Q(0), Q(0)))
    graph = geometry.build_interface_geometry(core.TriangularLink(Q(10), Q(5), Q(2), Q(7, 10)), Q(1, 2),
        geometry.parse_curve_records(rows_f), geometry.parse_curve_records(rows_g), Q(10))
    evidence = {"entering_segments": rows_f, "exiting_segments": rows_g}
    base = {"link": {"length_m": "10", "free_flow_speed_m_per_s": "5",
                     "backward_wave_speed_m_per_s": "2", "jam_density_veh_per_m": "7/10"},
            "demand_capacity_fraction": "1/2", "horizon_seconds": "10"}
    config = {"representation": {"maximum_time_enclosure_width_seconds": str(WIDTHS[0]),
                                 "maximum_position_enclosure_width_m": str(WIDTHS[1])},
              "budget": {"maximum_segments_and_root_events_per_arm": 20000}}
    return graph, evidence, base, config


def test_supplied_curve_constructor_and_independent_reader_interface():
    graph, evidence, base, config = manual_graph_and_inputs()
    verifier = independent.GeometryReadout()
    result = independent.analyse_arm(graph, evidence, base, config, verifier)
    assert result["equality_graph_independently_verified"]
    assert result["physical_location_classification_independently_verified"]
    assert result["early_causal_domain_and_initial_arrival_join_verified"]
    assert result["full_source_contact_wave_lineage_independently_verified"] is False
    assert result["patch_count"] == 2 and all(verifier.checks.values())


def test_a_boundary_contact_is_not_relabelled_as_an_interior_interface():
    graph, evidence, base, config = manual_graph_and_inputs()
    altered = deepcopy(graph)
    altered["patches"][0]["location"] = "downstream_boundary"
    with pytest.raises(ValueError, match="physical_location_label"):
        independent.analyse_arm(altered, evidence, base, config, independent.GeometryReadout())
