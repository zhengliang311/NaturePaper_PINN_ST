"""Hand-prescribed finite pieces only: no traffic evolution or real evidence."""

import importlib.util
from fractions import Fraction as Q
from pathlib import Path
import sys
from types import ModuleType


DIRECTORY = Path(__file__).parents[2] / "src" / "cascade_pinn" / "physics"
PACKAGE = "continuous_jump_contacts_static_package"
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
geometry_module = load("continuous_interface_geometry")
contacts = load("continuous_jump_contacts")
P = core.Polynomial
LINK = core.TriangularLink(Q(500), Q(125, 9), Q(25, 6), Q(3, 20))
C, D = LINK.capacity, LINK.capacity * Q(3, 8)


def curve(pieces, retain_cuts=False):
    result = core.Curve()
    for start, end, polynomial in pieces:
        segment = core.Segment(Q(start), Q(end), polynomial)
        if retain_cuts:
            result.starts.append(segment.start)
            result.segments.append(segment)
        else:
            result.append(segment)
    return result


def build(f, g, horizon, **kwargs):
    graph = geometry_module.build_interface_geometry(LINK, D, f, g, Q(horizon))
    assert graph["equality_graph_closed"], graph["error"]
    result = contacts.build_jump_contact_lineage(LINK, D, f, g, graph, Q(horizon), **kwargs)
    return result, graph


def downstream_release(horizon=100):
    f = curve([(0, horizon, P(Q(0), D))])
    pieces = [(0, 60, P()), (60, min(Q(horizon), Q(372, 5)), P(-60 * C, C))]
    if horizon > Q(372, 5):
        pieces.append((Q(372, 5), horizon, P(-36 * D, D)))
    return f, curve(pieces)


def source_restriction_and_release():
    f = curve([(0, 416, P(Q(0), D)), (416, 420, P(75)),
               (420, 460, P(75 - 420 * D, D))])
    g = curve([(0, 300, P()), (300, 456, P(-300 * C, C)),
               (456, 460, P(75 - 456 * D, D))])
    return f, g


def rational(record):
    value = geometry_module._endpoint(record)
    assert isinstance(value, Q)
    return value


def test_congested_jump_has_exact_internal_contact_and_zero_length_clearance():
    result, graph = build(*downstream_release(), 100)
    assert result["finite_jump_contacts_closed"], result["error"]
    assert not result["full_source_wave_lineage_closed"]
    first, clearance = result["G_contacts"]
    assert rational(first["lambda_vehicles"]) == 24 * D
    assert first["kind"] == "active_internal_contact_arc"
    node = result["boundary_nodes"][first["end"]["interface_node_id"]]
    assert node["location"] == "interior"
    assert first["end"]["cause"] == "interface_meeting"
    time_box = first["end"]["isolating_box"]["time_s"]
    assert list(map(Q, time_box)) == [Q(924, 13)] * 2
    assert rational(first["spatial_traces"]["left_flux_veh_per_s"]) == 0
    assert rational(first["spatial_traces"]["right_flux_veh_per_s"]) == C
    assert first["spatial_traces"]["speed_m_per_s"] == str(-LINK.backward_speed_mps)
    assert clearance["kind"] == "zero_length_boundary_candidate"
    assert clearance["spatial_traces"] is None
    assert result["initial_arrival_line"] == graph["initial_arrival_line"]


def test_horizon_truncation_is_still_strictly_active():
    result, _ = build(*downstream_release(65), 65)
    assert result["finite_jump_contacts_closed"], result["error"]
    arc = result["G_contacts"][0]
    assert arc["end"]["cause"] == "horizon"
    assert arc["time_domain"] == {"start_inclusive": False, "end_inclusive": True}
    assert arc["end"]["horizon_D_positive"]
    assert arc["end"]["graph_terminal_eta_below_source"]
    assert rational(arc["end"]["horizon_D"]) > 0
    assert list(map(Q, arc["end"]["isolating_box"]["space_m"])) == [Q(2875, 6)] * 2


def test_entering_jumps_have_no_independent_free_arc_and_keep_critical_coedge():
    result, graph = build(*source_restriction_and_release(), 460)
    assert result["finite_jump_contacts_closed"], result["error"]
    assert len(result["F_contacts"]) == 2
    assert all(rational(row["gamma_vehicles"]) == 0 for row in result["F_contacts"])
    assert all(row["independent_active_free_arc_empty"] for row in result["F_contacts"])
    release = result["F_contacts"][1]
    assert release["critical_coedge_patch_ids"]
    for index in release["critical_coedge_patch_ids"]:
        assert graph["patches"][index]["Q_plateau"]
        assert graph["patches"][index]["interface_kind"] == "free_critical_contact"
    arc = result["G_contacts"][0]
    assert arc["end"]["cause"] == "upstream_boundary"
    node = result["boundary_nodes"][arc["end"]["interface_node_id"]]
    assert node["location"] == "upstream_boundary"
    assert list(map(Q, node["endpoint"]["isolating_box"]["time_s"])) == [Q(420)] * 2


def test_all_shared_nodes_include_source_cuts_and_boundary_transitions():
    result, graph = build(*source_restriction_and_release(), 460)
    nodes = result["boundary_nodes"]
    assert len(nodes) == len(graph["patches"]) + 1
    assert nodes[0]["transition_kind"] == "initial_arrival_join"
    assert nodes[-1]["transition_kind"] == "horizon_join"
    kinds = {row["transition_kind"] for row in nodes}
    assert "boundary_absorption" in kinds
    assert "boundary_generation" in kinds
    assert "interior_join" in kinds
    for index, node in enumerate(nodes[1:-1], 1):
        assert node["left_patch_id"] == index - 1
        assert node["right_patch_id"] == index


def test_gradient_only_and_unchanged_cuts_are_not_contact_waves():
    ramp = P(Q(1296, 1000), Q(-72, 1000), Q(1, 1000))
    after = P(ramp.value(Q(70)) - Q(68, 1000) * 70, Q(68, 1000))
    f = curve([(0, 20, P(Q(0), D)), (20, 100, P(Q(0), D))], retain_cuts=True)
    g = curve([(0, 36, P()), (36, 70, ramp), (70, 100, after)])
    result, _ = build(f, g, 100)
    assert result["finite_jump_contacts_closed"], result["error"]
    assert result["G_contacts"] == result["F_contacts"] == []
    assert [row["kind"] for row in result["source_knots"]] == [
        "unchanged_rate_cut", "gradient_only_knot", "gradient_only_knot"]


def test_nonzero_receiving_margin_preserves_counterexample_and_stops():
    f = curve([(0, 100, P(Q(0), D)), (100, 140, P(100 * D))])
    g = curve([(0, 140, P())])
    result, _ = build(f, g, 140)
    assert result["status"] == "UNRESOLVED"
    assert not result["finite_jump_contacts_closed"]
    assert not result["full_source_wave_lineage_closed"]
    assert len(result["counterexamples"]) == 1
    assert rational(result["counterexamples"][0]["gamma_vehicles"]) == Q(100) * (Q(5, 8) - D)
    assert result["F_contacts"] == []


def test_budget_stop_keeps_already_constructed_records():
    result, _ = build(*downstream_release(), 100, max_events=3)
    assert result["status"] == "UNRESOLVED"
    assert "budget exhausted" in result["error"]
    assert len(result["source_knots"]) == 2
    assert len(result["boundary_nodes"]) == 1
    assert result["budget"]["analytic_events"] == 3


def test_boundary_touch_and_persistent_boundary_contact_classification():
    assert contacts._transition("upstream_boundary", {"location": "interior"},
                                {"location": "interior"}) == "isolated_boundary_touch"
    assert contacts._transition("downstream_boundary", {"location": "downstream_boundary"},
                                {"location": "downstream_boundary"}) == "persistent_boundary_contact"
