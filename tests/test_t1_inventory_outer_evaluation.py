"""Artificial observation/solver stubs only; never generate traffic evidence locally."""
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_t1_inventory_outer_evaluation as entry


def config():
    return json.loads((ROOT / "configs/physics/t1_inventory_outer_evaluation_design.json").read_text())


def domain():
    population = json.loads((ROOT / entry.POPULATION_PATH).read_text())
    base, _unused, references = entry.load_design(ROOT / entry.BASE_PATH)
    return population, base, references["NO_EVENT"]


def artificial_inputs(index=0):
    population, base, _ref = domain()
    stream = [{**row, "value": 1 if row["kind"] == "COUNT_INCREMENT" else .11}
              for row in entry.schedule_rows(population)]
    identity = entry.event_identity(index)
    return {"panels": [{**identity, "issue_time_s": issue, "design_id": scheme,
            "observation_panel": entry.observation_panel(stream, population, issue, scheme, base)}
            for issue in entry.ISSUES for scheme in entry.SCHEMES]}


def stub_graphs(monkeypatch, statuses=None):
    calls = []
    statuses = statuses or ["FEASIBLE"] * 3
    def build(_base, panel, with_delays):
        assert with_delays is True
        calls.append(panel["issue_time_s"])
        return {"stub_index": len(calls)-1}
    def solve(graph, guard):
        guard()
        status = statuses[graph["stub_index"]]
        return ({"status": "FEASIBLE", "inventory_intervals_veh": [["0", "75/2"] for _ in range(3)]}
                if status == "FEASIBLE" else {"status": status, "negative_cycle_edges": [0, 1]})
    monkeypatch.setattr(entry, "build_graph", build)
    monkeypatch.setattr(entry, "solve_graph", solve)
    return calls


def stub_forward(monkeypatch, status="SERIAL_BOUNDARIES_CLOSED"):
    calls = []
    def solve(design, budget):
        calls.append((design, budget))
        return "ARTIFICIAL_SOLVER_RETURN"
    monkeypatch.setattr(entry, "solve_serial_reference", solve)
    monkeypatch.setattr(entry, "serial_boundary_record", lambda _solution: {
        "status": status, "boundaries": "ARTIFICIAL_NO_PHYSICAL_TRAJECTORY", "error": None})
    monkeypatch.setattr(entry, "candidate_prediction", lambda _record, row, _base:
                        2.0 if row["kind"] == "COUNT_INCREMENT" else .1)
    return calls


def test_fixed_configuration_and_event_identity():
    entry.validate_config(config())
    assert entry.event_identity(0) == {"event_id": "OUTER_0000", "event_index": 0, "role": entry.ROLE}
    assert entry.event_identity(255)["event_id"] == "OUTER_0255"


@pytest.mark.parametrize("index", [-1, 256, True, 1.5])
def test_invalid_indices_do_not_create_replacement_events(index):
    with pytest.raises(ValueError):
        entry.event_identity(index)


@pytest.mark.parametrize("section,key,value", [
    ("sampling", "event_count", 257), ("sampling", "event_seed", 624102),
    ("sampling", "observation_seed", 624202), ("sampling", "role", "tune"),
    ("sampling", "q3_reuse_allowed", True),
    ("budget", "maximum_inference_wall_seconds_per_event", 61),
    ("budget", "maximum_generation_wall_seconds_per_event", 31),
    ("budget", "maximum_graphs_per_event", 6),
    ("confidence", "density_radius_veh_per_m", "1/10"),
    ("evaluation", "fit_or_calibration", True),
])
def test_configuration_cannot_change_sampling_bounds_or_budget(section, key, value):
    changed = config(); changed[section][key] = value
    with pytest.raises(ValueError):
        entry.validate_config(changed)


def test_event_stream_is_independent_of_shard_order_and_distinct_from_observation_stream():
    first = {i: entry.event_rng(i).random(8).tolist() for i in (0, 9, 255)}
    second = {i: entry.event_rng(i).random(8).tolist() for i in (255, 0, 9)}
    assert first == second
    assert first[9] == np.random.default_rng(np.random.SeedSequence([624101, 9])).random(8).tolist()
    assert first[9] != entry.event_rng(9, observation=True).random(8).tolist()


def test_generation_has_one_stubbed_forward_and_separates_hidden_fields(monkeypatch):
    calls = stub_forward(monkeypatch)
    population, base, reference = domain()
    full, inputs = entry.generate_event(7, population, base, reference)
    assert len(calls) == 1 and calls[0][1].maximum_wall_seconds == 15
    assert full["event"]["candidate_id"] == "OUTER_0007"
    assert full["event"]["role"] == entry.ROLE
    assert len(full["observation_stream"]) == len(full["evaluation_observation_means"])
    assert len(inputs["panels"]) == 6
    json.dumps(full, allow_nan=False)
    text = json.dumps(inputs)
    assert all(key not in text for key in ("evaluation_truth", "parameters", "capacity_stages", "evaluation_observation_means"))
    assert len(entry.validate_inputs(inputs, 7)) == 6


def test_unresolved_new_forward_is_preserved_not_replaced(monkeypatch):
    calls = stub_forward(monkeypatch, "PARTIAL")
    population, base, reference = domain()
    full, inputs = entry.generate_event(0, population, base, reference)
    assert len(calls) == 1 and full["event"]["status"] == "PARTIAL"
    assert inputs == {"panels": []}


def test_partial_generation_retains_record_and_observations(monkeypatch):
    stub_forward(monkeypatch)
    population, base, reference = domain()
    saved, calls = {}, 0
    def guard():
        nonlocal calls
        calls += 1
        if calls == 4:
            raise RuntimeError("fixed artificial deadline")
    with pytest.raises(RuntimeError, match="deadline"):
        entry.generate_event(0, population, base, reference, guard=guard, progress=saved)
    assert saved["event"]["candidate_id"] == "OUTER_0000"
    assert len(saved["observation_stream"]) == len(saved["evaluation_observation_means"]) == 2


@pytest.mark.parametrize("change", ["wrong_event", "role", "reorder", "truth", "future", "different_counts", "duplicate", "phase", "report"])
def test_inference_boundary_rejects_mismatched_or_leaking_panels(change):
    inputs = artificial_inputs()
    panels = inputs["panels"]
    if change == "wrong_event": panels[0]["event_id"] = "OUTER_0001"
    elif change == "role": panels[0]["role"] = "tune"
    elif change == "reorder": panels[0], panels[1] = panels[1], panels[0]
    elif change == "truth": panels[0]["evaluation_truth"] = [0, 0, 0]
    elif change == "future": panels[0]["observation_panel"]["observations"][0]["available_at_s"] = 3000
    elif change == "different_counts":
        panels[1]["observation_panel"]["observations"] = deepcopy(panels[1]["observation_panel"]["observations"])
        panels[1]["observation_panel"]["observations"][0]["value"] = 13
    elif change == "duplicate":
        observations = panels[0]["observation_panel"]["observations"]
        observations[1] = deepcopy(observations[0])
    elif change == "phase": panels[0]["observation_panel"]["phase_history"][0]["available_at_s"] = 3000
    elif change == "report": panels[0]["observation_panel"]["report"]["available_at_s"] = 3000
    with pytest.raises(ValueError):
        entry.validate_inputs(inputs, 0)


def test_all_three_inferences_keep_all_methods_and_unidentified_supply(monkeypatch):
    calls = stub_graphs(monkeypatch)
    _population, base, _ref = domain()
    results = entry.infer_event(artificial_inputs(), 0, base)
    assert calls == [1270., 1470., 2170.]
    assert [r["issue_time_s"] for r in results] == list(entry.ISSUES)
    assert all([m["method_id"] for m in r["methods"]] == list(entry.METHODS) for r in results)
    assert all(m["severity_interval"] == ["0", "1"] and m["future_recovery_intervals"] == [["0", "1"]]*3
               for row in results for m in row["methods"])
    assert Q(results[0]["methods"][2]["inventory_intervals_veh"][1][0]) > 0


def test_count_infeasibility_is_completed_refusal_not_a_crash_or_empty_zero_width(monkeypatch):
    stub_graphs(monkeypatch, ["INFEASIBLE", "FEASIBLE", "INFEASIBLE"])
    _population, base, _ref = domain()
    results = entry.infer_event(artificial_inputs(), 0, base)
    assert len(results) == 3
    for i in (0, 2):
        assert results[i]["methods"][0]["status"] == "FEASIBLE"
        assert len(results[i]["transported_density_bounds"]) == 2
        assert all(m["status"] == "INFEASIBLE" and m["inventory_intervals_veh"] is None
                   for m in results[i]["methods"][1:])


def test_density_disjoint_intersection_is_retained_as_infeasible():
    counts = [["0", "75/2"], ["0", "1"], ["0", "75/2"]]
    transported = [{"road_index": 1, "inventory_interval_veh": ["2", "10"]},
                   {"road_index": 2, "inventory_interval_veh": ["0", "75/2"]}]
    assert entry.intersect_density(counts, transported) is None
    assert entry.method_record("CAUSAL_COUNTS_PLUS_DENSITY", None)["status"] == "INFEASIBLE"


def test_partial_inference_keeps_completed_issues(monkeypatch):
    stub_graphs(monkeypatch)
    _population, base, _ref = domain()
    progress, calls = [], 0
    def guard():
        nonlocal calls
        calls += 1
        if calls == 4:
            raise RuntimeError("artificial stop")
    with pytest.raises(RuntimeError, match="stop"):
        entry.infer_event(artificial_inputs(), 0, base, guard, progress)
    assert len(progress) == 1 and progress[0]["issue_time_s"] == "1270"


def test_incomplete_graph_is_retained_without_claiming_a_completed_method(monkeypatch):
    stub_graphs(monkeypatch)
    _population, base, _ref = domain()
    def stop(_graph, _guard):
        raise RuntimeError("artificial graph deadline")
    monkeypatch.setattr(entry, "solve_graph", stop)
    progress = []
    with pytest.raises(RuntimeError, match="deadline"):
        entry.infer_event(artificial_inputs(), 0, base, progress=progress)
    assert len(progress) == 1
    assert progress[0]["graph"] == {"stub_index": 0}
    assert progress[0]["graph_solution"] == {"status": "PARTIAL"}
    assert progress[0]["methods"] == []


def test_inference_loader_opens_only_observation_file():
    opened = []
    class Directory:
        def __truediv__(self, name):
            opened.append(name)
            return SimpleNamespace(read_text=lambda **_kwargs: '{"panels": []}')
    assert entry.read_inference_inputs(Directory()) == {"panels": []}
    assert opened == ["inference-inputs.json"]


def test_server_boundary_blocks_local_execution_before_data_access(monkeypatch):
    monkeypatch.setattr(entry.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="server allocation"):
        entry.run(SimpleNamespace(server_execution_ack=entry.ACK, allocation_id="artificial"))
