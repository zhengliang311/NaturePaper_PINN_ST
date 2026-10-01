"""Artificial finite polynomial geometry fixtures; no traffic evolution.

These tests do not load project result files or invoke a traffic solver. Short
hand-prescribed cumulative pieces test the semialgebraic readout directly.
"""

from __future__ import annotations

from fractions import Fraction as Q
import importlib.util
from pathlib import Path
import sys
from types import ModuleType


DIRECTORY = Path(__file__).parents[2] / "src/cascade_pinn/physics"
PACKAGE_NAME = "continuous_geometry_static_package"
package = ModuleType(PACKAGE_NAME)
package.__path__ = [str(DIRECTORY)]
sys.modules[PACKAGE_NAME] = package


def load_module(stem):
    name = PACKAGE_NAME + "." + stem
    spec = importlib.util.spec_from_file_location(name, DIRECTORY / (stem + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


core = load_module("continuous_signal_link")
geometry = load_module("continuous_interface_geometry")
P = core.Polynomial


def link():
    return core.TriangularLink(Q(500), Q(125, 9), Q(25, 6), Q(3, 20))


def curve(*pieces):
    result = core.Curve()
    for lo, hi, polynomial in pieces:
        result.append(core.Segment(Q(lo), Q(hi), polynomial))
    return result


def analyse(entering, exiting, horizon, **kwargs):
    road = link()
    return geometry.build_interface_geometry(road, road.capacity * Q(3, 8),
                                              entering, exiting, Q(horizon), **kwargs)


def test_exact_algebraic_level_comparison_handles_equal_expressions():
    sqrt_two = core.algebraic(Q(0), Q(2), 1)
    first = geometry._value(P(Q(1), Q(2)), sqrt_two)
    second = core.algebraic(Q(1), Q(8), 1)
    assert geometry._compare(first, second) == 0
    assert geometry._compare(core.QuadraticTime(Q(0), Q(4), 1), Q(2)) == 0
    assert geometry._compare(first, Q(3)) > 0
    assert geometry._compare(first, Q(4)) < 0


def test_parse_preserves_original_equal_neighbour_source_indices():
    rows = [{"start_s": core.time_record(Q(a), Q(1, 10**12)),
             "end_s": core.time_record(Q(b), Q(1, 10**12)),
             "global_coefficients": ["0", "1/10", "0"]} for a, b in [(0, 1), (1, 2)]]
    parsed = geometry.parse_curve_records(rows)
    assert len(parsed.segments) == 2
    assert geometry.bisect_source(parsed, Q(1)) == 1


def test_complete_exit_contact_chain_is_not_an_internal_queue_front():
    demand = link().capacity * Q(3, 8)
    f = curve((0, 80, P(Q(0), demand)))
    g = curve((0, 36, P()), (36, 80, P(-36 * demand, demand)))
    result = analyse(f, g, 80)
    assert result["equality_graph_closed"]
    assert result["physical_location_classification_closed"]
    assert result["initial_arrival_line"]["t_domain"] == ["0", "36"]
    assert result["initial_arrival_line"]["x_of_t_coefficients"] == ["0", "125/9"]
    assert len(result["patches"]) == 1
    patch = result["patches"][0]
    assert patch["location"] == "downstream_boundary"
    assert patch["interface_kind"] == "downstream_boundary_contact"
    assert patch["start"]["isolating_box"]["time_s"] == ["36", "36"]
    assert patch["end"]["isolating_box"]["time_s"] == ["80", "80"]
    assert patch["domain"]["eta_upper_inclusive"]


def test_early_causal_domain_and_120_second_join_are_continuous():
    demand = link().capacity * Q(3, 8)
    f = curve((0, 300, P(Q(0), demand)))
    g = curve((0, 300, P()))
    result = analyse(f, g, 200)
    assert result["equality_graph_closed"]
    assert len(result["patches"]) == 2
    first, second = result["patches"]
    assert first["end"]["fixed_value"]["isolating_interval"] == ["120", "120"]
    assert first["end"]["parameter_anchor"] == second["start"]["parameter_anchor"]
    assert first["location"] == second["location"] == "interior"
    assert first["domain"]["eta_upper_inclusive"] is False
    assert first["start"]["isolating_box"]["tau_s"] == ["0", "0"]
    assert first["start"]["isolating_box"]["space_m"] == ["500", "500"]
    assert result["full_source_wave_lineage_closed"] is False


def test_Q_plateau_is_a_positive_duration_critical_interface():
    road = link()
    demand = road.capacity * Q(3, 8)
    clearing = Q(372, 5)
    f = curve((0, 100, P(Q(0), demand)))
    g = curve((0, 60, P()),
              (60, clearing, P(-60 * road.capacity, road.capacity)),
              (clearing, 100, P(-36 * demand, demand)))
    result = analyse(f, g, 100)
    assert result["equality_graph_closed"]
    plateaux = [patch for patch in result["patches"] if patch["Q_plateau"]]
    assert len(plateaux) == 1
    plateau = plateaux[0]
    assert plateau["location"] == "interior"
    assert plateau["interface_kind"] == "free_critical_contact"
    assert plateau["start"]["common_level"] == plateau["end"]["common_level"]
    assert plateau["start"]["parameter_anchor"]["coordinate"] == "eta"
    assert plateau["end"]["parameter_anchor"]["coordinate"] == "eta"
    assert Q(plateau["start"]["isolating_box"]["time_s"][1]) < Q(plateau["end"]["isolating_box"]["time_s"][0])
    for first, second in zip(result["patches"], result["patches"][1:]):
        assert first["end"]["parameter_anchor"] == second["start"]["parameter_anchor"]


def test_persistent_entrance_contact_is_separate_from_the_interior():
    demand = link().capacity * Q(3, 8)
    f = curve((0, 416, P(Q(0), demand)), (416, 450, P(Q(75))))
    g = curve((0, 450, P()))
    result = analyse(f, g, 450)
    assert result["equality_graph_closed"]
    contacts = [p for p in result["patches"] if p["location"] == "upstream_boundary"]
    assert len(contacts) == 1
    assert contacts[0]["interface_kind"] == "upstream_boundary_contact"
    assert contacts[0]["start"]["isolating_box"]["time_s"] == ["416", "416"]
    assert contacts[0]["end"]["isolating_box"]["time_s"] == ["450", "450"]


def test_fixed_source_inverse_retains_a_quartic_meeting_as_a_box():
    # Pure monotone-polynomial fixture: inverse of a quadratic at a quadratic
    # algebraic level. No road-state trajectory is produced.
    sqrt_two = core.algebraic(Q(0), Q(2), 1)
    source_f = core.Segment(Q(0), sqrt_two, P())
    source_g = core.Segment(Q(0), Q(10), P())
    pair = geometry._Pair(0, 0, source_f, source_g, P(Q(0), Q(1), Q(1)), P(Q(0), Q(1), Q(1)))
    meeting = geometry._Meeting("fixed_tau", sqrt_two, "tau", sqrt_two, pair)
    record = geometry._meeting_record(meeting, link(), Q(1, 10**12), Q(1, 10**9), core.EventBudget(100, 10))
    lo, hi = map(Q, record["isolating_box"]["eta_s"])
    level = core.affine_time(geometry._value(pair.p, sqrt_two), offset=link().capacity * 36)
    assert geometry._compare(pair.q.value(lo), level) <= 0
    assert geometry._compare(pair.q.value(hi), level) >= 0
    assert hi - lo <= Q(1, 10**12)
    assert record["parameter_anchor"]["coordinate"] == "tau"


def test_source_gradient_knots_are_not_density_jump_contact_waves():
    demand = link().capacity * Q(3, 8)
    ramp = P(Q(36**2, 1000), Q(-72, 1000), Q(1, 1000))
    terminal_rate = Q(68, 1000)
    terminal = P(ramp.value(Q(70)) - terminal_rate * 70, terminal_rate)
    f = curve((0, 100, P(Q(0), demand)))
    g = curve((0, 36, P()), (36, 70, ramp), (70, 100, terminal))
    result = analyse(f, g, 100)
    assert result["equality_graph_closed"]
    assert [event["kind"] for event in result["source_events"]] == ["gradient_only_knot", "gradient_only_knot"]
    assert all(event["actual_active_characteristic_arc_closed"] is False for event in result["source_events"])


def test_budget_stop_retains_completed_patch_and_reports_unresolved():
    demand = link().capacity * Q(3, 8)
    f = curve((0, 300, P(Q(0), demand)))
    g = curve((0, 300, P()))
    # This artificial readout has deterministic event accounting; the first
    # early-causal patch is admitted before the cap refuses further geometry.
    result = analyse(f, g, 200, max_events=10)
    assert result["status"] == "UNRESOLVED"
    assert "budget exhausted" in result["error"]
    assert result["patches"]
    assert result["budget"]["analytic_events"] <= 10
