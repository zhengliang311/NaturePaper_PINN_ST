"""Artificial observation/graph fixtures only; physical checks are stubbed."""
from argparse import Namespace
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path
import signal
import sys
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import analyze_t1_inventory_outer_evaluation as readout

CONFIG = json.loads((ROOT / "configs/physics/t1_inventory_outer_evaluation_design.json").read_text(encoding="utf-8"))
POPULATION = json.loads((ROOT / CONFIG["population_design_path"]).read_text(encoding="utf-8"))
BASE = json.loads((ROOT / CONFIG["base_design_path"]).read_text(encoding="utf-8"))


def metadata(index=0):
    return {**readout.identity(index), "source_commit": "fixed", "scope": readout.SCOPE,
            "environment": {"measurement_allocation_id": "allocation"},
            "all_requested_checks_passed": True, "error": None,
            "elapsed_seconds": .1, "peak_rss_mib": 10}


def method(name, intervals):
    return {"method_id": name, "status": "FEASIBLE" if intervals is not None else "INFEASIBLE",
            "inventory_intervals_veh": intervals, "severity_interval": ["0", "1"],
            "future_recovery_intervals": [["0", "1"]] * 3}


def artificial(monkeypatch, empty=False, density_value=0.):
    stream = [{**r, "value": 0 if r["kind"] == "COUNT_INCREMENT" else density_value}
              for r in readout.probability.schedule(POPULATION)]
    panels = [{**readout.identity(0), "issue_time_s": t, "design_id": d,
               "observation_panel": readout.probability.panel(stream, POPULATION, t, d, BASE)}
              for t in readout.ISSUES for d in readout.DESIGNS]
    results = []
    for i, issue in enumerate(readout.ISSUES):
        count_panel, combined_panel = panels[2*i]["observation_panel"], panels[2*i+1]["observation_panel"]
        chosen = [next(r for r in stream if r["channel_id"] == zone[0] and Q(str(r["observed_at_s"])) == clock)
                  for zone, clock in zip(readout.density.ZONES, readout.density.CLOCKS[i])]
        transports = [readout.density.expected_transport(r, issue, z) for r, z in zip(chosen, readout.density.ZONES)]
        counts = None if empty else [["0", "75/2"] for _ in range(3)]
        combined = None if empty else [[Q(0), Q(75, 2)] for _ in range(3)]
        if combined is not None:
            for tr in transports:
                lo, hi = map(Q, tr["inventory_interval_veh"])
                j = tr["road_index"]
                combined[j] = [max(combined[j][0], lo), min(combined[j][1], hi)]
            combined = [list(map(str, pair)) for pair in combined]
        solution = {"status": "INFEASIBLE"} if empty else {"status": "FEASIBLE", "inventory_intervals_veh": counts}
        results.append({"issue_time_s": issue, "count_panel": count_panel, "combined_panel": combined_panel,
                        "graph": {"vertices": [], "edges": []}, "graph_solution": solution,
                        "selected_density_observations": chosen, "transported_density_bounds": transports,
                        "methods": [method(readout.METHODS[0], [["0", "75/2"]] * 3),
                                    method(readout.METHODS[1], counts), method(readout.METHODS[2], combined)]})
    calls = []
    monkeypatch.setattr(readout, "check_graph", lambda *args: calls.append("graph") or {"checked": True})
    monkeypatch.setattr(readout, "check_solution", lambda graph, solution: calls.append("certificate") or {"status": solution["status"]})
    inferred = {**metadata(), "results": results, "evaluation_labels_read": False}
    return inferred, {"panels": panels}, stream, calls


def prepare(fixture):
    inferred, inputs, _, _ = fixture
    return readout.verify_inference(inferred, inputs, CONFIG, BASE, 0)


def zero_original(stream):
    curve = [{"start_s": "0", "end_s": "5400", "initial_count_veh": "0", "rate_veh_per_s": "0"}]
    return {**metadata(), "event": {"boundaries": [deepcopy(curve) for _ in range(5)]},
            "observation_stream": stream, "evaluation_observation_means": [0. for _ in stream]}


def projection(monkeypatch, contains=True):
    monkeypatch.setattr(readout, "projection_readout", lambda *args: {
        "physical_edge_count": 1, "maximum_physical_excess_veh": "0",
        "mean_intervals": [], "all_mean_intervals_contain_truth": contains,
        "inventory_truth_veh": ["0", "0", "0"]})


def test_fixed_contract_and_deterministic_disjoint_event_specification():
    readout.validate_config(CONFIG)
    first = readout.specification(0, POPULATION, "5400")
    second = readout.specification(1, POPULATION, "5400")
    assert first == readout.specification(0, POPULATION, "5400")
    assert first["candidate_id"] == "OUTER_0000"
    assert first["parameters"] != second["parameters"]
    for spec in (first, second):
        assert Q(0) <= Q(spec["parameters"]["a0"]) <= Q(spec["parameters"]["a1"]) <= 1
        assert spec["role"] == "independent_inventory_evaluation"


@pytest.mark.parametrize("index", [-1, 256, True, 0.])
def test_event_index_is_a_fixed_integer(index):
    with pytest.raises(Exception, match="event index"):
        readout.identity(index)


@pytest.mark.parametrize("field,value", [("density_radius_veh_per_m", "1/40"), ("selected_density_records", 7), ("poisson_tail_exponent", 9)])
def test_no_post_result_confidence_changes(field, value):
    config = deepcopy(CONFIG)
    config["confidence"][field] = value
    with pytest.raises(Exception, match="confidence"):
        readout.validate_config(config)


def test_three_issue_certificates_and_complete_input_pairing(monkeypatch):
    fixture = artificial(monkeypatch)
    prepared = prepare(fixture)
    assert len(prepared) == 3
    assert fixture[3] == ["graph", "certificate"] * 3
    assert sum(len(r["selected"]) for r in prepared) == 6


@pytest.mark.parametrize("location", ["root", "wrapper", "panel"])
def test_truth_payload_is_rejected_before_physics(monkeypatch, location):
    fixture = artificial(monkeypatch)
    target = {"root": fixture[1], "wrapper": fixture[1]["panels"][0],
              "panel": fixture[1]["panels"][0]["observation_panel"]}[location]
    target["evaluation_truth"] = [0.]
    with pytest.raises(Exception, match="truth|fields"):
        prepare(fixture)


def test_future_delivered_observation_rejected(monkeypatch):
    fixture = artificial(monkeypatch)
    fixture[1]["panels"][0]["observation_panel"]["observations"][0]["available_at_s"] = 1271.
    with pytest.raises(Exception, match="available"):
        prepare(fixture)


def test_density_transport_corruption_is_not_a_statistical_miss(monkeypatch):
    fixture = artificial(monkeypatch)
    fixture[0]["results"][0]["transported_density_bounds"][0]["age_s"] = "11"
    with pytest.raises(Exception, match="density transport"):
        prepare(fixture)


def test_changed_supply_range_is_rejected(monkeypatch):
    fixture = artificial(monkeypatch)
    fixture[0]["results"][0]["methods"][1]["severity_interval"] = ["0", "1/2"]
    with pytest.raises(Exception, match="severity"):
        prepare(fixture)


def test_empty_count_graph_remains_legitimate_and_has_density_records(monkeypatch):
    fixture = artificial(monkeypatch, empty=True)
    prepared = prepare(fixture)
    assert all(len(p["transports"]) == 2 for p in prepared)
    assert all(p["methods"][0]["status"] == "FEASIBLE" for p in prepared)
    assert all(p["methods"][1]["inventory_intervals_veh"] is None for p in prepared)


def test_graph_certificate_is_not_reoptimized(monkeypatch):
    fixture = artificial(monkeypatch)
    from cascade_pinn.observations.cumulative_count_envelope_check import check_solution
    monkeypatch.setattr(readout, "check_solution", check_solution)
    graph = {"vertices": [[0, "0"], [1, "0"]], "target_nodes": [[0, 1]] * 3,
             "edges": [{"u": 0, "v": 1, "bound": "0"}, {"u": 1, "v": 0, "bound": "75/2"}]}
    solution = {"status": "FEASIBLE", "inventory_intervals_veh": [["0", "75/2"]] * 3,
                "sources": [{"source": 0, "distances": ["0", "0"], "parent_edges": [None, 0]},
                            {"source": 1, "distances": ["75/2", "0"], "parent_edges": [1, None]}]}
    for row in fixture[0]["results"]:
        row["graph"], row["graph_solution"] = deepcopy(graph), deepcopy(solution)
    prepare(fixture)
    fixture[0]["results"][0]["graph_solution"]["sources"][0]["distances"][1] = "1"
    with pytest.raises(Exception, match="potential|tight"):
        prepare(fixture)


def test_complete_scientific_rows_keep_exact_values_and_event_unit(monkeypatch):
    fixture = artificial(monkeypatch)
    prepared = prepare(fixture)
    projection(monkeypatch)
    result = readout.evaluate(zero_original(fixture[2]), prepared, 0)
    assert len(result["rows"]) == 27
    assert all(m["simultaneous_all_nine_contained"] for m in result["event_metrics"].values())
    assert result["event_metrics"]["STORAGE"]["mean_normalized_width_all_nine_exact"] == "1"
    assert all(row["reference_inventory_exact"] == "0" for row in result["rows"])
    assert all(row["eligible"] for row in result["paired_width_reduction"])


def test_statistical_empty_is_noncontainment_not_zero_width(monkeypatch):
    fixture = artificial(monkeypatch, empty=True)
    projection(monkeypatch, contains=False)
    result = readout.evaluate(zero_original(fixture[2]), prepare(fixture), 0)
    for method_name in readout.METHODS[1:]:
        metric = result["event_metrics"][method_name]
        assert metric["simultaneous_all_nine_contained"] is False
        assert metric["empty_issue_count"] == 3
        assert metric["nonempty_target_count"] == 0
        assert metric["mean_normalized_width_all_nine"] is None
    empty = [r for r in result["rows"] if r["status"] == "EMPTY"]
    assert len(empty) == 18
    assert all(r["width_fraction_of_storage"] is None and r["full_storage"] is None for r in empty)
    assert not any(p["eligible"] for p in result["paired_width_reduction"])


def test_covered_observations_cannot_exclude_true_inventory(monkeypatch):
    fixture = artificial(monkeypatch, empty=True)
    projection(monkeypatch, contains=True)
    with pytest.raises(Exception, match="covered count"):
        readout.evaluate(zero_original(fixture[2]), prepare(fixture), 0)


def test_density_tail_exclusion_is_reported_without_widening(monkeypatch):
    fixture = artificial(monkeypatch, density_value=.1)
    projection(monkeypatch)
    result = readout.evaluate(zero_original(fixture[2]), prepare(fixture), 0)
    assert result["observation_family_contains_means"] is False
    assert result["event_metrics"]["CAUSAL_COUNTS_PLUS_DENSITY"]["simultaneous_all_nine_contained"] is False
    assert result["event_metrics"]["CAUSAL_COUNTS"]["simultaneous_all_nine_contained"] is True


def test_invalid_physical_transport_is_failure(monkeypatch):
    fixture = artificial(monkeypatch, density_value=.1)
    original = zero_original(fixture[2])
    original["evaluation_observation_means"] = [.1 if r["kind"] == "SPATIAL_MEAN_DENSITY" else 0 for r in fixture[2]]
    projection(monkeypatch)
    monkeypatch.setattr(readout.density, "zone_density", lambda *args: Q(1, 10))
    with pytest.raises(Exception, match="physical density transport"):
        readout.evaluate(original, prepare(fixture), 0)


def test_event_metrics_reject_duplicate_target_rows(monkeypatch):
    fixture = artificial(monkeypatch)
    projection(monkeypatch)
    rows = readout.evaluate(zero_original(fixture[2]), prepare(fixture), 0)["rows"]
    rows[0] = deepcopy(rows[1])
    with pytest.raises(Exception, match="identities"):
        readout.event_metrics(rows)


def generation_fixture(monkeypatch):
    event = {**readout.specification(0, POPULATION, BASE["horizon_seconds"]),
             "new_exact_solution": True, "analytic_event_count": 1, "elapsed_seconds": .01}
    monkeypatch.setattr(readout, "verify_reference_arm", lambda *a: {
        "summary": {"all_exact_interval_checks_passed": True}, "curves": "ARTIFICIAL_STUB"})
    monkeypatch.setattr(readout.finite, "predict", lambda *args: 0.)
    rng = np.random.default_rng(np.random.SeedSequence([624201, 0]))
    stream = []
    for r in readout.probability.schedule(POPULATION):
        value = int(rng.poisson(0.)) if r["kind"] == "COUNT_INCREMENT" else readout.probability.sample_density(rng, 0., .005, .15)
        stream.append({**r, "value": value})
    inputs = {"panels": [{**readout.identity(0), "issue_time_s": issue, "design_id": design,
               "observation_panel": readout.probability.panel(stream, POPULATION, issue, design, BASE)}
               for issue in readout.ISSUES for design in readout.DESIGNS]}
    original = {**metadata(), "event": event, "observation_stream": stream,
                "evaluation_observation_means": [0.] * len(stream)}
    return original, inputs


def test_independent_spec_noise_and_visible_panel_replay(monkeypatch):
    original, inputs = generation_fixture(monkeypatch)
    assert readout.verify_generation(original, inputs, POPULATION, BASE, 0)["summary"]["all_exact_interval_checks_passed"]


@pytest.mark.parametrize("which", ["parameter", "noise", "mean", "panel"])
def test_generation_changes_do_not_pass_independent_replay(monkeypatch, which):
    original, inputs = generation_fixture(monkeypatch)
    if which == "parameter":
        original["event"]["parameters"]["t1_s"] = "1400"
    elif which == "noise":
        original["observation_stream"][0]["value"] += 1
    elif which == "mean":
        original["evaluation_observation_means"][0] = 1.
    else:
        inputs["panels"][0]["observation_panel"]["report"]["severity"] = "LEAKED"
    with pytest.raises(Exception):
        readout.verify_generation(original, inputs, POPULATION, BASE, 0)


def test_actual_physics_failure_is_not_a_coverage_row(monkeypatch):
    original, inputs = generation_fixture(monkeypatch)
    monkeypatch.setattr(readout, "verify_reference_arm", lambda *args: {
        "summary": {"all_exact_interval_checks_passed": False}, "curves": "ARTIFICIAL_STUB"})
    with pytest.raises(Exception, match="independent new physics"):
        readout.verify_generation(original, inputs, POPULATION, BASE, 0)


def run_fixture(monkeypatch, infer_error=False):
    args = Namespace(config=Path("config.json"), event_index=0, generation_dir=Path("generation"),
                     inference_dir=Path("inference"), output_dir=Path("output"), source_commit="fixed", allocation_id="allocation")
    documents = {"config.json": CONFIG, str(readout.ROOT / CONFIG["population_design_path"]): POPULATION,
                 str(readout.ROOT / CONFIG["base_design_path"]): BASE,
                 str(args.generation_dir / "inference-inputs.json"): {"panels": []},
                 str(args.inference_dir / "envelope-readout.json"): metadata(),
                 str(args.inference_dir / "inference-summary.json"): metadata(),
                 str(args.generation_dir / "event-record.json"): metadata(),
                 str(args.generation_dir / "generation-summary.json"): metadata()}
    order, written = [], {}
    monkeypatch.setattr(Path, "read_text", lambda path, **kw: order.append(str(path)) or json.dumps(documents[str(path)]))
    monkeypatch.setattr(Path, "mkdir", lambda *args, **kw: None)
    monkeypatch.setattr(readout.platform, "system", lambda: "Linux")
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "allocation")
    monkeypatch.setitem(sys.modules, "resource", SimpleNamespace(RUSAGE_SELF=0,
        getrusage=lambda _: SimpleNamespace(ru_maxrss=10240)))
    monkeypatch.setattr(signal, "SIGALRM", 14, raising=False)
    monkeypatch.setattr(signal, "ITIMER_REAL", 0, raising=False)
    monkeypatch.setattr(signal, "setitimer", lambda *args: None, raising=False)
    monkeypatch.setattr(signal, "signal", lambda *args: None)
    def inference(*args):
        order.append("INFERENCE_CHECKED")
        if infer_error:
            raise ValueError("artificial invalid inference")
        return []
    monkeypatch.setattr(readout, "verify_inference", inference)
    monkeypatch.setattr(readout, "verify_generation", lambda *args: {"summary": {"verified": True}})
    monkeypatch.setattr(readout, "evaluate", lambda *args: {"rows": [{}] * 27, "event_metrics": {}, "paired_width_reduction": []})
    monkeypatch.setattr(readout.finite, "environment", lambda allocation: {"analysis_allocation_id": allocation})
    monkeypatch.setattr(readout.finite, "write_new", lambda path, value: written.update({path.name: value}))
    return args, order, written


def test_truth_opened_only_after_inference_check_and_three_outputs_written(monkeypatch):
    args, order, written = run_fixture(monkeypatch)
    assert readout.run(args) == 0
    assert order.index("INFERENCE_CHECKED") < order.index(str(args.generation_dir / "event-record.json"))
    assert set(written) == {"scientific-event.json", "independent-readout.json", "independent-summary.json"}
    assert written["independent-summary.json"]["status"] == "COMPLETE"


def test_invalid_inference_stops_before_truth_and_retains_not_evaluable(monkeypatch):
    args, order, written = run_fixture(monkeypatch, infer_error=True)
    assert readout.run(args) == 2
    assert str(args.generation_dir / "event-record.json") not in order
    assert written["independent-summary.json"]["status"] == "NOT_EVALUABLE"
    assert written["independent-summary.json"]["all_requested_checks_passed"] is False


@pytest.mark.parametrize("empty", [False, True])
def test_constructor_to_independent_interface_with_artificial_forward(monkeypatch, empty):
    """Use the real new schemas and fixed clocks; no traffic or graph solve."""
    import run_t1_inventory_outer_evaluation as constructor
    base, _parameters, references = constructor.load_design(ROOT / CONFIG["base_design_path"])
    curve = [{"start_s": "0", "end_s": "5400", "initial_count_veh": "0", "rate_veh_per_s": "0"}]
    monkeypatch.setattr(constructor, "solve_serial_reference", lambda *_: "ARTIFICIAL_ONLY")
    monkeypatch.setattr(constructor, "serial_boundary_record", lambda _: {
        "status": "SERIAL_BOUNDARIES_CLOSED", "analytic_event_count": 1, "elapsed_seconds": .01,
        "boundaries": [deepcopy(curve) for _ in range(5)], "error": None})
    monkeypatch.setattr(constructor, "candidate_prediction", lambda *_: 0.)
    payload, inputs = constructor.generate_event(0, POPULATION, base, references["NO_EVENT"])
    original = {**metadata(), **payload}
    solution = {"status": "INFEASIBLE"} if empty else {
        "status": "FEASIBLE", "inventory_intervals_veh": [["0", "75/2"]] * 3}
    monkeypatch.setattr(constructor, "solve_graph", lambda *_: deepcopy(solution))
    monkeypatch.setattr(readout, "check_solution", lambda _, solution: {"status": solution["status"]})
    results = constructor.infer_event(inputs, 0, base)
    inferred = {**metadata(), "results": results, "evaluation_labels_read": False}
    for document, limit in ((original, 30), (inferred, 60)):
        readout.check_metadata(document, "fixed", "allocation", limit)
    prepared = readout.verify_inference(inferred, inputs, CONFIG, base, 0)
    # These are actual fixed-panel graphs, built only from artificial records.
    pooled = [interval for row in results for interval in row["graph"]["intervals"]
              if interval["kind"] == "POOL"]
    unique_counts = {(row["channel_id"], row["interval_start_s"], row["observed_at_s"])
                     for item in results for row in item["count_panel"]["observations"]}
    selected = {(row["channel_id"], row["observed_at_s"])
                for item in prepared for row in item["selected"]}
    assert (len(unique_counts), len(pooled), len(selected)) == (51, 9, 6)
    monkeypatch.setattr(readout, "verify_reference_arm", lambda *_: {
        "summary": {"all_exact_interval_checks_passed": True}, "curves": "ARTIFICIAL_ONLY"})
    monkeypatch.setattr(readout.finite, "predict", lambda *_: 0.)
    assert readout.verify_generation(original, inputs, POPULATION, base, 0)["summary"]["all_exact_interval_checks_passed"]
    assert all(row["methods"][1]["status"] == solution["status"] for row in prepared)
