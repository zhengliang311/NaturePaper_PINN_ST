"""Hand-written exact fragments only, never completed road-network evidence."""
from fractions import Fraction as Q

import pytest

from cascade_pinn.physics.closure_duration_predictors import Curve
from cascade_pinn.physics import propagation_memory_readout as memory


def _budget(limit=20000):
    return {"used": 0, "limit": limit}


def _rows(rows):
    keys = ("start_s", "end_s", "initial_count_veh", "rate_veh_per_s")
    return [dict(zip(keys, map(str, row))) for row in rows]


def _fixture(storage=Q(1, 2)):
    # A one-second delayed hand-written pulse leaves a moving prefix inventory.
    demand = Q(75, 416)
    upstream = [(0, 2, 0, 2 * demand), (2, 4, 4 * demand, 0),
                (4, 10, 4 * demand, demand)]
    point = [(0, 1, 0, 0), (1, 3, 0, 2 * demand),
             (3, 5, 4 * demand, 0), (5, 10, 4 * demand, demand)]
    boundaries = [_rows(upstream), _rows(upstream), _rows(upstream), _rows(point), _rows(point)]
    design = {"horizon_s": "10", "event_start_s": "2", "closure_durations_s": ["2"],
        "prefixes": [{"node_id": node, "baseline_boundary_index": index,
            "storage_veh": str(storage), "initial_inventory_veh": str(2 * demand),
            "backward_time_s": lag, "signal_offset_s": "0"}
            for node, index, lag in (("J2", 2, "1"), ("J1", 1, "2"))]}
    return boundaries, design


def test_minplus_queue_emptying_root_and_no_unearned_departures():
    out = memory.independent_minplus_departures(Curve([(0, 10, 0, 1)]),
        [(0, 2, 0), (2, 10, 3)], cut_budget=_budget())
    assert out.rows == [(Q(0), Q(2), Q(0), Q(0)),
                        (Q(2), Q(3), Q(0), Q(3)), (Q(3), Q(10), Q(3), Q(1))]
    empty = Curve([(0, 3, 0, 0), (3, 10, 0, 1)])
    out = memory.independent_minplus_departures(empty, [(0, 10, 2)], cut_budget=_budget())
    assert out.value(2) == 0 and out.value(10) == 7


def test_two_algorithms_agree_without_using_legacy_predictor(monkeypatch):
    from cascade_pinn.physics import closure_duration_predictors as legacy

    def forbidden(*args, **kwargs):
        raise AssertionError("legacy prediction or construction reused")

    monkeypatch.setattr(legacy, "predict", forbidden)
    boundaries, design = _fixture(storage=Q(1, 4))
    constructed, _ = memory.read_propagation_memory(boundaries, design, 2, cut_budget=_budget())
    monkeypatch.setattr(memory, "reflected_departures", forbidden)
    monkeypatch.setattr(memory, "positive_intervals", forbidden)
    independent, _ = memory.independent_propagation_memory_readout(
        boundaries, design, 2, cut_budget=_budget())
    assert constructed == independent
    assert constructed["nodes"]["J2"]["first_interval_s"] == ["4", "546/125"]
    assert set(constructed) == {"duration_s", "comparator", "nodes", "decomposition"}


def test_nonzero_inventory_and_propagation_memory_exact_decomposition():
    boundaries, design = _fixture()
    result, context = memory.read_propagation_memory(boundaries, design, 2, cut_budget=_budget())
    probes = memory.evaluate_decomposition(context, {"J2": [Q(9, 2), 5]})["J2"]
    assert all(row["identity_residual_veh"] == "0" for row in probes)
    assert Q(probes[0]["baseline_prefix_inventory_change_veh"]) != 0
    assert Q(probes[0]["retarded_departure_memory_veh"]) > 0
    for row in probes:
        assert Q(row["phase_causal_pressure_veh"]) - Q(row["mean_pressure_veh"]) == sum(
            Q(row[key]) for key in ("pulsed_backlog_minus_mean_backlog_veh",
                "baseline_prefix_inventory_change_veh", "retarded_departure_memory_veh"))
        assert Q(row["phase_causal_pressure_veh"]) - Q(row["phase_instant_pressure_veh"]) == Q(
            row["retarded_departure_memory_veh"])
    assert all(row["max_abs_identity_residual_veh"] == "0" for row in result["decomposition"].values())
    assert all(row["checked_union_endpoint_count"] > 3 for row in result["decomposition"].values())


@pytest.mark.parametrize("independent", [False, True])
def test_missing_prediction_remains_none_and_probes_do_not_change_it(independent):
    boundaries, design = _fixture(storage=100)
    run = memory.independent_propagation_memory_readout if independent else memory.read_propagation_memory
    result, context = run(boundaries, design, 2, cut_budget=_budget())
    assert all(row["first_interval_s"] is None for row in result["nodes"].values())
    before = repr(result)
    values = memory.evaluate_decomposition(context, {"J1": [2, Q(9, 2), 10]})
    assert values["J1"][1]["time_s"] == "9/2"
    assert repr(result) == before


@pytest.mark.parametrize("rows,storage", [([(0, 10, 0, 1)], 0),
    ([(0, 5, 0, 2), (5, 10, 10, 0)], 5)])
def test_equality_or_isolated_zero_never_forms_positive_interval(rows, storage):
    left, right = Curve(rows), Curve([(0, 10, 0, 1)])
    intervals, _ = memory.independent_instant_intervals(left, right, storage=storage,
        offset=0, start=0, end=10, cut_budget=_budget())
    assert intervals == []


def test_independent_roots_respect_signal_and_positive_sending():
    left, zero = Curve([(0, 70, 0, 1)]), Curve([(0, 70, 0, 0)])
    intervals, _ = memory.independent_instant_intervals(left, zero, storage=Q(5, 2),
        offset=0, start=0, end=70, cut_budget=_budget())
    assert intervals == [[Q(5, 2), Q(26)], [Q(60), Q(70)]]
    stopped = Curve([(0, 2, 0, 2), (2, 10, 4, 0)])
    intervals, _ = memory.independent_instant_intervals(stopped, Curve([(0, 10, 0, 0)]),
        storage=0, offset=0, start=2, end=10, cut_budget=_budget())
    assert intervals == []


def test_budget_is_shared_and_limit_is_not_extended():
    boundaries, design = _fixture()
    budget = _budget()
    memory.read_propagation_memory(boundaries, design, 2, cut_budget=budget)
    first = budget["used"]
    memory.read_propagation_memory(boundaries, design, 2, cut_budget=budget)
    assert budget["used"] == 2 * first
    with pytest.raises(RuntimeError, match="budget exhausted"):
        memory.read_propagation_memory(boundaries, design, 2, cut_budget=_budget(first - 1))


def test_original_prefix_inventory_mismatch_stops_readout():
    boundaries, design = _fixture()
    design["prefixes"][0]["initial_inventory_veh"] = "0"
    with pytest.raises(ValueError, match="fixed initial inventory"):
        memory.read_propagation_memory(boundaries, design, 2, cut_budget=_budget())
