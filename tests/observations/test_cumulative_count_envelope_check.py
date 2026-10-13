"""Artificial inputs and graph certificates only, with no traffic computation."""
from copy import deepcopy
from fractions import Fraction as Q

import pytest

from cascade_pinn.observations.cumulative_count_envelope import build_graph, solve_graph
from cascade_pinn.observations.cumulative_count_envelope_check import check_graph, check_solution


def inputs():
    signal = {"cycle_seconds": "60", "phase_durations_seconds": ["26", "34"],
              "movement_service_factors": ["1", "0"]}
    base = {"fundamental_diagram": {"capacity_veh_per_s": "1/2"},
            "source": {"demand_veh_per_s": "1/4"}, "sink": {"supply_capacity_fraction": "1"},
            "signals": signal, "nodes": [{"offset_seconds": "0"}, {"offset_seconds": "18"}],
            "computational_links": [{"jam_storage_veh": storage, "free_flow_time_s": forward,
                                      "backward_time_s": backward} for storage, forward, backward in
                                     (("10", "18", "60"), ("10", "18", "60"),
                                      ("5", "9", "30"), ("5", "9", "30"))]}
    observations = []
    for node, channel, start, value in ((1, "COUNT_J1", 0, 0), (2, "COUNT_J2", 15, 1),
                                       (4, "COUNT_SINK", 30, 2), (1, "COUNT_J1", 75, 1)):
        observations.append({"node_index": node, "channel_id": channel, "kind": "COUNT_INCREMENT",
                             "interval_start_s": start, "observed_at_s": start + 15,
                             "available_at_s": start + 20, "revised_at_s": None, "value": value})
    panel = {"issue_time_s": "100", "design_id": "BOUNDARY_COUNTS", "observations": observations,
             "known_fixed_timing_plan": {**signal, "offset_seconds": ["0", "18"],
                "assumption": "ISSUE_TIME_KNOWN_FIXED_PLAN_ASSUMED_UNCHANGED"}}
    return base, panel


@pytest.mark.parametrize("with_delays", [False, True])
def test_independently_checks_graph_and_tight_path_certificates(with_delays):
    base, panel = inputs()
    graph = build_graph(base, panel, with_delays)
    result = check_graph(base, panel, graph, with_delays)
    assert result["all_requested_checks_passed"] and result["interval_count"] == 7
    solution = solve_graph(graph)
    assert check_solution(graph, solution)["all_requested_checks_passed"]


@pytest.mark.parametrize("mutation", ["omit", "tighten", "loosen", "extra", "interval", "target", "time"])
def test_missing_constraints_and_unsupported_restrictions_are_rejected(mutation):
    base, panel = inputs()
    graph = build_graph(base, panel, True)
    if mutation == "omit":
        graph["edges"].pop()
    elif mutation in ("tighten", "loosen"):
        edge = graph["edges"][-1]
        edge["bound"] = str(Q(edge["bound"]) + (-1 if mutation == "tighten" else 1))
    elif mutation == "extra":
        graph["edges"].append(deepcopy(graph["edges"][0]))
    elif mutation == "interval":
        graph["intervals"][-1]["gap_capacity_veh"] = "0"
        graph["intervals"][-1]["lower_veh"] = "1"
    elif mutation == "target":
        graph["target_nodes"][0][0] = 0
    else:
        graph["vertices"][-1][1] = "101"
    with pytest.raises(ValueError):
        check_graph(base, panel, graph, True)


def test_delays_must_match_requested_comparison():
    base, panel = inputs()
    with pytest.raises(ValueError, match="constraint"):
        check_graph(base, panel, build_graph(base, panel, False), True)


def test_visible_timing_plan_and_count_availability_cannot_be_replaced():
    base, panel = inputs()
    graph = build_graph(base, panel, True)
    panel["known_fixed_timing_plan"]["offset_seconds"] = ["1", "18"]
    with pytest.raises(ValueError, match="offset"):
        check_graph(base, panel, graph, True)
    panel["known_fixed_timing_plan"]["offset_seconds"] = ["0", "18"]
    panel["observations"][0]["available_at_s"] = 101
    with pytest.raises(ValueError, match="unavailable"):
        check_graph(base, panel, graph, True)


@pytest.mark.parametrize("mutation", ["potential", "parent", "inventory", "missing_source"])
def test_solver_output_needs_feasible_potentials_and_tight_paths(mutation):
    graph = {"vertices": [[0, "0"], [1, "0"]], "target_nodes": [[0, 1]],
             "edges": [{"u": 0, "v": 1, "bound": "3"}, {"u": 1, "v": 0, "bound": "0"}]}
    solution = {"status": "FEASIBLE", "inventory_intervals_veh": [["-3", "0"]], "sources": [
        {"source": 0, "distances": ["0", "3"], "parent_edges": [None, 0]},
        {"source": 1, "distances": ["0", "0"], "parent_edges": [1, None]}]}
    assert check_solution(graph, solution)["all_requested_checks_passed"]
    if mutation == "potential":
        solution["sources"][0]["distances"][1] = "4"
    elif mutation == "parent":
        solution["sources"][0]["parent_edges"][1] = 1
    elif mutation == "inventory":
        solution["inventory_intervals_veh"] = [["-2", "0"]]
    else:
        solution["sources"].pop()
    with pytest.raises(ValueError):
        check_solution(graph, solution)


def test_tight_parent_cycle_without_source_is_not_shortest_path_certificate():
    graph = {"vertices": [[0, "0"], [1, "0"], [2, "0"]], "target_nodes": [[0, 0]],
             "edges": [{"u": 0, "v": 1, "bound": "0"}, {"u": 1, "v": 2, "bound": "0"},
                       {"u": 2, "v": 1, "bound": "0"}]}
    solution = {"status": "FEASIBLE", "inventory_intervals_veh": [["0", "0"]],
                "sources": [{"source": 0, "distances": ["0", "0", "0"],
                             "parent_edges": [None, 2, 1]}]}
    with pytest.raises(ValueError, match="cycles"):
        check_solution(graph, solution)


def test_negative_cycle_must_be_directed_closed_and_strictly_negative():
    graph = {"vertices": [[0, "0"], [1, "0"]],
             "edges": [{"u": 0, "v": 1, "bound": "-1"}, {"u": 1, "v": 0, "bound": "0"}]}
    solution = {"status": "INFEASIBLE", "negative_cycle_edges": [0, 1]}
    assert check_solution(graph, solution)["all_requested_checks_passed"]
    with pytest.raises(ValueError, match="closed"):
        check_solution(graph, {"status": "INFEASIBLE", "negative_cycle_edges": [0]})
    graph["edges"][0]["bound"] = "0"
    with pytest.raises(ValueError, match="negative"):
        check_solution(graph, solution)
