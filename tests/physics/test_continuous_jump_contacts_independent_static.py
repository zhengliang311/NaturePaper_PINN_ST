"""Hand-specified finite contact certificates; no traffic evolution or real data.

The constructors operate on literal cumulative polynomials, not a traffic
solver. Artificial inverse-coordinate examples check algebra and the interface
contract only; they are not research evidence.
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
import analyze_t1_continuous_jump_contacts as independent  # noqa: E402
from analyze_t1_continuous_boundary_evidence import endpoint_certificate  # noqa: E402
from cascade_pinn.physics import continuous_signal_link as core  # noqa: E402
from cascade_pinn.physics import continuous_interface_geometry as geometry  # noqa: E402
from cascade_pinn.physics import continuous_jump_contacts as contacts  # noqa: E402


WIDTH = Q(1, 10 ** 12)


def curve_rows(pieces):
    return [{"start_s": core.time_record(lo, WIDTH), "end_s": core.time_record(hi, WIDTH),
             "global_coefficients": list(map(str, p))} for lo, hi, p in pieces]


def fixture(f_pieces, g_pieces, horizon, capacity=Q(1), demand=Q(1, 2)):
    road = core.TriangularLink(Q(10), Q(5), Q(2), capacity * Q(7, 10))
    f_rows, g_rows = curve_rows(f_pieces), curve_rows(g_pieces)
    f, g = geometry.parse_curve_records(f_rows), geometry.parse_curve_records(g_rows)
    graph = geometry.build_interface_geometry(road, demand, f, g, Q(horizon))
    assert graph["equality_graph_closed"], graph["error"]
    lineage = contacts.build_jump_contact_lineage(road, demand, f, g, graph, Q(horizon))
    evidence = {"entering_segments": f_rows, "exiting_segments": g_rows}
    base = {"link": {"length_m": "10", "free_flow_speed_m_per_s": "5",
                     "backward_wave_speed_m_per_s": "2", "jam_density_veh_per_m": str(road.jam_density_vehpm)},
            "demand_capacity_fraction": str(demand / capacity), "horizon_seconds": str(horizon)}
    config = {"representation": {"maximum_time_enclosure_width_seconds": str(WIDTH),
                                 "maximum_position_enclosure_width_m": "1/1000000000"}}
    return lineage, graph, evidence, base, config


def positive_and_zero_fixture(horizon=Q(6)):
    f = [(Q(0), horizon, (Q(0), Q(1, 2), Q(0)))]
    g = [(Q(0), Q(3), (Q(0), Q(0), Q(0))),
         (Q(3), min(Q(4), horizon), (Q(-3), Q(1), Q(0)))]
    if horizon > 4:
        g.append((Q(4), horizon, (Q(-1), Q(1, 2), Q(0))))
    return fixture(f, g, horizon)


def receiving_release_fixture():
    f = [(Q(0), Q(14), (Q(0), Q(1, 2), Q(0))),
         (Q(14), Q(18), (Q(7), Q(0), Q(0))),
         (Q(18), Q(22), (Q(-2), Q(1, 2), Q(0)))]
    g = [(Q(0), Q(13), (Q(0), Q(0), Q(0))),
         (Q(13), Q(20), (Q(-13), Q(1), Q(0))),
         (Q(20), Q(22), (Q(-3), Q(1, 2), Q(0)))]
    return fixture(f, g, Q(22))


def read_fixture(values):
    verifier = independent.JumpReadout()
    result = independent.analyse_arm(*values, verifier)
    assert all(verifier.checks.values())
    return result


def test_actual_internal_G_arc_and_zero_length_boundary_candidate():
    result = read_fixture(positive_and_zero_fixture())
    assert result["counts"]["G_positive_duration_internal_arcs"] == 1
    assert result["counts"]["G_zero_length_boundary_candidates"] == 1
    assert result["counts"]["G_interface_meeting_terminations"] == 1
    assert result["full_source_wave_lineage_independently_verified"] is False
    assert result["completed_whole_geometry_reanalysed"] is False


def test_late_source_jump_is_still_active_at_horizon():
    result = read_fixture(positive_and_zero_fixture(Q(7, 2)))
    assert result["counts"]["G_positive_duration_internal_arcs"] == 1
    assert result["counts"]["G_horizon_censored_internal_arcs"] == 1


def test_F_gamma_zero_no_free_arc_and_shared_critical_coedge():
    result = read_fixture(receiving_release_fixture())
    assert result["counts"]["F_true_jumps_with_certified_empty_free_arc"] == 2
    assert result["counts"]["F_shared_critical_coedge_patches"] > 0
    assert result["counts"]["G_upstream_boundary_terminations"] == 1
    assert result["boundary_node_transition_counts"]["boundary_absorption"] > 0
    assert result["boundary_node_transition_counts"]["boundary_generation"] > 0


def test_nonzero_F_gamma_is_not_hidden_by_a_numeric_tolerance():
    values = list(receiving_release_fixture())
    values[0] = deepcopy(values[0])
    values[0]["F_contacts"][0]["gamma_vehicles"] = endpoint_certificate(independent.Endpoint.rational(Q(1, 10 ** 20)), WIDTH)
    with pytest.raises(ValueError, match="F_contact_original_entrance_margin"):
        independent.analyse_arm(*values, independent.JumpReadout())


def test_source_catalog_cannot_omit_a_true_jump_or_duplicate_a_wave():
    values = list(positive_and_zero_fixture())
    values[0] = deepcopy(values[0])
    values[0]["source_knots"].pop()
    with pytest.raises(ValueError, match="complete_original_source_cut_catalog"):
        independent.analyse_arm(*values, independent.JumpReadout())


def test_gradient_knots_are_not_added_to_density_jump_contacts():
    # G=(t-2)^2/20 then its tangent at4: continuous rate, changed gradient.
    f = [(Q(0), Q(6), (Q(0), Q(1, 2), Q(0)))]
    g = [(Q(0), Q(2), (Q(0), Q(0), Q(0))),
         (Q(2), Q(4), (Q(1, 5), Q(-1, 5), Q(1, 20))),
         (Q(4), Q(6), (Q(-3, 5), Q(1, 5), Q(0)))]
    result = read_fixture(fixture(f, g, Q(6)))
    assert result["counts"]["source_G_gradient_only_knot"] == 2
    assert result["counts"]["source_G_density_rate_jump"] == 0
    assert result["continuous_characteristic_families_independently_verified"] is False


def test_quadratic_source_and_quartic_implicit_meeting_are_not_midpoint_ordered():
    # Artificial monotone source-polynomial interface, not an evolved arm.
    cut = core.algebraic(Q(5), Q(8), 1)
    f = [(Q(0), Q(9), (Q(0), Q(1), Q(-1, 100)))]
    g = [(Q(0), Q(3), (Q(0), Q(0), Q(0))),
         (Q(3), cut, (Q(9, 8), Q(-3, 4), Q(1, 8))),
         (cut, Q(9), (Q(-1), Q(1, 2), Q(0)))]
    values = fixture(f, g, Q(9), capacity=Q(4), demand=Q(1))
    result = read_fixture(values)
    assert result["counts"]["G_positive_duration_internal_arcs"] == 1
    contact = values[0]["G_contacts"][0]
    assert contact["source_time_s"]["minimal_polynomial_ascending"] == ["17", "-10", "1"]
    assert contact["end"]["geometry_endpoint"]["cause"] == "fixed_eta"


def test_wrong_actual_spatial_density_is_rejected():
    values = list(positive_and_zero_fixture())
    values[0] = deepcopy(values[0])
    values[0]["G_contacts"][0]["spatial_traces"]["left_density_veh_per_m"] = endpoint_certificate(independent.Endpoint.rational(0), WIDTH)
    with pytest.raises(ValueError, match="two_actual_spatial_traces"):
        independent.analyse_arm(*values, independent.JumpReadout())
