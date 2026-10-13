"""Finite hand-constructed graphs and count records only; no traffic evolution."""
from copy import deepcopy
from fractions import Fraction as Q

import pytest

from cascade_pinn.observations.cumulative_count_envelope import (
    build_graph, capacity_integral, count_interval, solve_graph,
)


def artificial_base():
    return {"fundamental_diagram": {"capacity_veh_per_s": "1/2"},
        "source": {"demand_veh_per_s": "1/4"}, "sink": {"supply_capacity_fraction": "1"},
        "signals": {"cycle_seconds": "60", "phase_durations_seconds": ["26", "34"],
                    "movement_service_factors": ["1", "0"]},
        "nodes": [{"offset_seconds": "0"}, {"offset_seconds": "18"}],
        "computational_links": [{"jam_storage_veh": k, "free_flow_time_s": f,
                                  "backward_time_s": b}
            for k, f, b in (("10", "18", "60"), ("10", "18", "60"),
                            ("5", "9", "30"), ("5", "9", "30"))]}


def artificial_panel():
    return {"issue_time_s": "100", "observations": [
        {"channel_id": "C1", "kind": "COUNT_INCREMENT", "node_index": 1,
         "interval_start_s": a, "observed_at_s": b, "available_at_s": b + 5,
         "value": y, "revised_at_s": None} for a, b, y in ((0, 15, 0), (75, 90, 1))]}


@pytest.mark.parametrize("y", [0, 1, 8, 9, 12, 25, 127])
def test_count_bounds_are_exact_and_outward(y):
    lo, hi = count_interval(y, 3)
    margin = Q(3, 2**40)
    assert isinstance(lo, Q) and isinstance(hi, Q) and lo >= 0
    if y == 0:
        assert hi == 8 + margin and lo == 0
    else:
        root = hi - margin - y - 8
        assert root**2 >= 64 + 16 * y
        assert (root - Q(1, 10**6))**2 < 64 + 16 * y
    if y > 8:
        root = y - margin - lo
        assert root**2 >= 16 * y - 64
        assert (root - Q(1, 10**6))**2 < 16 * y - 64


def test_capacity_integrates_partial_greens_and_offsets():
    base = artificial_base()
    assert capacity_integral(base, 1, 20, 70) == 8
    assert capacity_integral(base, 2, 0, 30) == 6
    assert capacity_integral(base, 2, 40, 80) == 3
    assert capacity_integral(base, 0, 0, 12) == 3
    assert capacity_integral(base, 3, 0, 12) == 6
    assert capacity_integral(base, 4, 0, 12) == 6


def test_pool_gaps_not_treated_as_observed_and_counts_not_clipped():
    base, panel = artificial_base(), artificial_panel()
    panel["observations"][1]["value"] = 18
    graph = build_graph(base, panel, False)
    pool = next(r for r in graph["intervals"] if r["kind"] == "POOL")
    assert pool["members"] == [0, 1] and pool["value"] == 18
    assert Q(pool["gap_capacity_veh"]) == 13
    lo, hi = count_interval(18, 2)
    assert Q(pool["lower_veh"]) == lo and Q(pool["upper_veh"]) == hi
    upper_edge = next(e for e in graph["edges"] if e.get("interval_index") == 2)
    assert Q(upper_edge["bound"]) == hi + 13


def test_one_shift_layer_only_and_correct_delay_edge_direction():
    base = artificial_base()
    graph = build_graph(base, {"issue_time_s": "100", "observations": []}, True)
    times = {Q(t) for b, t in graph["vertices"] if b == 0}
    assert times == {Q(0), Q(100), Q(91), Q(82), Q(70), Q(40)}
    lookup = {(b, Q(t)): i for i, (b, t) in enumerate(graph["vertices"])}
    assert any(e["u"] == lookup[0, Q(82)] and e["v"] == lookup[1, Q(100)]
               and Q(e["bound"]) == 0 and e["kind"] == "DELAY" for e in graph["edges"])
    assert any(e["u"] == lookup[1, Q(40)] and e["v"] == lookup[0, Q(100)]
               and Q(e["bound"]) == 10 and e["kind"] == "DELAY" for e in graph["edges"])


def test_shortest_path_bound_signs_and_negative_cycle_certificate():
    graph = {"vertices": [[0, "0"], [1, "0"]], "target_nodes": [[0, 1]],
        "edges": [{"u": 0, "v": 1, "bound": "5"}, {"u": 1, "v": 0, "bound": "-2"}]}
    result = solve_graph(graph)
    assert result["status"] == "FEASIBLE"
    assert result["inventory_intervals_veh"] == [["-5", "-2"]]
    graph["edges"][1]["bound"] = "-6"
    result = solve_graph(graph)
    assert result["status"] == "INFEASIBLE"
    cycle = [graph["edges"][k] for k in result["negative_cycle_edges"]]
    assert sum(Q(e["bound"]) for e in cycle) < 0
    assert all(a["v"] == b["u"] for a, b in zip(cycle, cycle[1:] + cycle[:1]))


def test_same_observations_and_delay_nesting_with_feasible_certificates():
    base, panel = artificial_base(), artificial_panel()
    graphs = [build_graph(base, panel, flag) for flag in (False, True)]
    assert graphs[0]["intervals"] == graphs[1]["intervals"]
    assert graphs[0]["vertices"] == graphs[1]["vertices"]
    assert [e for e in graphs[1]["edges"] if e["kind"] != "DELAY"] == graphs[0]["edges"]
    solutions = [solve_graph(g) for g in graphs]
    assert all(s["status"] == "FEASIBLE" for s in solutions)
    for broad, narrow in zip(solutions[0]["inventory_intervals_veh"], solutions[1]["inventory_intervals_veh"]):
        assert Q(broad[0]) <= Q(narrow[0]) <= Q(narrow[1]) <= Q(broad[1])
    for graph, solution in zip(graphs, solutions):
        for source in solution["sources"]:
            ds = list(map(Q, source["distances"]))
            assert ds[source["source"]] == 0
            for edge in graph["edges"]:
                assert ds[edge["v"]] - ds[edge["u"]] <= Q(edge["bound"])
            for v, index in enumerate(source["parent_edges"]):
                if index is not None:
                    edge = graph["edges"][index]
                    assert edge["v"] == v and ds[v] == ds[edge["u"]] + Q(edge["bound"])


@pytest.mark.parametrize("alter", ["future", "overlap", "noninteger", "duplicate"])
def test_rejects_unusable_count_records(alter):
    panel = artificial_panel()
    if alter == "future":
        panel["observations"][0]["available_at_s"] = 101
    elif alter == "overlap":
        panel["observations"][1].update(interval_start_s=10, observed_at_s=25)
    elif alter == "noninteger":
        panel["observations"][0]["value"] = .5
    else:
        panel["observations"].append(deepcopy(panel["observations"][0]))
    with pytest.raises(ValueError):
        build_graph(artificial_base(), panel, False)


def test_guard_stops_solver_without_retry():
    def stop():
        raise TimeoutError("fixed artificial budget")
    with pytest.raises(TimeoutError, match="fixed artificial budget"):
        solve_graph(build_graph(artificial_base(), artificial_panel(), False), stop)


def test_fixed_three_issue_schedule_fits_graph_budget_with_artificial_zero_counts():
    for issue, count in ((1270, 15), (1470, 23), (2170, 51)):
        observations = [{"channel_id": f"C{node}", "kind": "COUNT_INCREMENT", "node_index": node,
            "interval_start_s": 900 + 15 * k, "observed_at_s": 915 + 15 * k,
            "available_at_s": 920 + 15 * k, "value": 0}
            for k in range(84) for remainder, node in enumerate((1, 2, 4))
            if k % 5 == remainder and 920 + 15 * k <= issue]
        assert len(observations) == count
        for with_delays in (False, True):
            graph = build_graph(artificial_base(), {"issue_time_s": issue, "observations": observations}, with_delays)
            assert len(graph["vertices"]) <= 3000 and len(graph["edges"]) <= 30000
            assert solve_graph(graph)["status"] == "FEASIBLE"
