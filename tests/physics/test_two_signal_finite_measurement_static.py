"""Artificial arithmetic and schema fixtures; no traffic solve or real evidence."""
from fractions import Fraction as Q
import json
from pathlib import Path
from types import SimpleNamespace
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import analyze_t1_two_signal_finite_measurement as reader
import run_t1_two_signal_finite_measurement as runner
from cascade_pinn.observations import finite_supply_measurement as core


def documents():
    config = json.loads((ROOT / "configs/physics/t1_two_signal_finite_measurement_development_design.json").read_text())
    base = json.loads((ROOT / config["base_design_path"]).read_text())
    return config, base


def hand_record():
    rows = [{"start_s": "0", "end_s": "5400", "initial_count_veh": "0", "rate_veh_per_s": "1/10"}]
    return {"status": "SERIAL_BOUNDARIES_CLOSED", "error": None, "completed_until_s": "5400",
            "analytic_event_count": 1, "elapsed_seconds": 0., "boundaries": [rows] * 5, "intervals": []}


def hand_arrays():
    times = np.array(sorted({*range(900, 2171, 15), 1270, 1470, 2170}), dtype=float)
    return {"time_s": times, "node_cumulative_veh": times[:, None] * np.full((1, 5), .1),
            "step_density_veh_per_m": np.full((len(times), 30), .02),
            "road_inventory_veh": np.full((len(times), 3), 1.5),
            "segment_cell_offsets": np.array([0, 10, 20, 25, 30]), "dx_m": np.array(25.)}


def test_distinct_library_and_actual_schema():
    config, _base = documents()
    assert list(runner.candidate_specs(config)) == reader.specifications(config)
    assert len(reader.specifications(config)) == 8
    specs = reader.specifications(config)
    for issue in (1270, 1470):
        for initial in ("0", "1/4"):
            assert len({reader.capacity(item, issue) for item in specs if item["initial_capacity_fraction"] == initial}) == 1
    assert all(len({reader.capacity(item, time) for item in specs}) > 1 for time in (2250, 2450, 2650))


def test_independent_cdf_and_missing_component():
    assert reader.cdf_score([0., 2.], [.25, .75], 1.) == pytest.approx(.625)
    assert reader.cdf_score([0., 2.], [.25, .75], 3.) == pytest.approx(1.125)
    atoms = [{"state": [0.], "severity": [0.], "recovery": [0.]},
             {"state": [2.], "severity": [2.], "recovery": [2.]}]
    truth = {"state": [1.], "severity": [1.], "recovery": None}
    scored = reader.scores(atoms, [.25, .75], truth)
    assert scored["three_component_crps"] is None
    assert scored["component_scores"]["state"]["mean_crps"] == pytest.approx(.625)
    reader.equal("independent integral versus core pair arithmetic", core.score_predictions(atoms, [.25, .75], truth), scored)


def test_available_panel_and_density_footprint():
    config, base = documents()
    arrays = hand_arrays()
    for design in config["observations"]["designs"]:
        panel = reader.observation_panel(arrays, config, "1270", design, base)
        reader.equal("actual core panel interface", core.extract_observation_panel(arrays, config, Q(1270), design, base), panel)
        assert all(row["available_at_s"] <= 1270 for row in panel["observations"] + panel["phase_history"])
        densities = [row for row in panel["observations"] if row["kind"] == "SPATIAL_MEAN_DENSITY"]
        assert all(row["value"] == pytest.approx(.02) for row in densities)
        assert panel["report"]["severity"] == "UNKNOWN"
        assert "candidate_id" not in panel and "evaluation_truth" not in panel


def test_artificial_posterior_prefix_and_unit_specific_discrepancy():
    config, base = documents()
    records = [{**hand_record(), **spec} for spec in reader.specifications(config)]
    curves = [[reader.AffineCurve(rows, Q(5400)) for rows in record["boundaries"]] for record in records]
    panel = reader.observation_panel(hand_arrays(), config, "1270", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES", base)
    result = reader.posterior(records, curves, panel, config, base)
    reader.equal("actual core posterior interface", core.condition_candidates(records, panel, config, base), result)
    assert result["posterior_weights"] == [.125] * 8
    assert result["conditional_recovery_weights"]["0"]["weights"] == [.25] * 4
    assert set(result["maximum_raw_discrepancy_by_channel"]) == {row["channel_id"] for row in panel["observations"]}
    for row in panel["observations"]:
        reader.equal("independent curve observation", core.candidate_prediction(records[0], row, base), reader.predict(curves[0], row, base))


def test_runner_stubbed_construction_integration(monkeypatch, tmp_path):
    """Catch namespace/weight/completion schema without executing a traffic step."""
    config, base = documents()
    config_path = tmp_path / "design.json"
    config_path.write_text(json.dumps(config))
    reference = SimpleNamespace(links=(SimpleNamespace(capacity=Q("25/52")),) * 4,
                                node_caps=(None,) * 5, horizon=Q(5400), signal_nodes=(1, 2))
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setenv("T1_MEASUREMENT_ALLOCATION_ID", "ARTIFICIAL_ONLY")
    monkeypatch.setattr(runner, "environment", lambda allocation: {"measurement_allocation_id": allocation})
    monkeypatch.setitem(sys.modules, "resource", SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _: SimpleNamespace(ru_maxrss=1)))
    monkeypatch.setitem(sys.modules, "signal", SimpleNamespace(SIGALRM=0, ITIMER_REAL=0, signal=lambda *a: None, setitimer=lambda *a: None))
    monkeypatch.setattr(runner, "load_design", lambda _: (base, None, {"EVENT_INTERNAL_CLOSURE": reference}))
    monkeypatch.setattr(runner, "read_origin", lambda *a: (hand_record(), hand_arrays()))
    monkeypatch.setattr(runner, "RateProfile", lambda rows: rows)
    monkeypatch.setattr(runner, "RateSegment", lambda *a: a)
    monkeypatch.setattr(runner, "SerialDesign", lambda *a: a)
    monkeypatch.setattr(runner, "SerialBudget", lambda *a: a)
    calls = []
    monkeypatch.setattr(runner, "solve_serial_reference", lambda *a: calls.append("artificial_stub") or None)
    monkeypatch.setattr(runner, "serial_boundary_record", lambda _: hand_record())
    args = SimpleNamespace(config=config_path, input_run_dir=tmp_path / "not-real-input", output_dir=tmp_path / "artificial-output",
                           source_commit="ARTIFICIAL_ONLY", allocation_id="ARTIFICIAL_ONLY", server_execution_ack=runner.ACK)
    assert runner.run(args) == 0
    summary = json.loads((args.output_dir / "measurement-summary.json").read_text())
    full = json.loads((args.output_dir / "measurement-readout.json").read_text())
    assert len(calls) == 7 and summary["new_exact_solution_count"] == 7 and summary["new_ctm_solution_count"] == 0
    assert summary["all_requested_candidates_completed"] and summary["input_source_commit"] == config["origin"]["source_commit"]
    assert len(full["results"]) == 6 and "posterior_weights" in full["results"][0]["posterior"]
    assert "weights" not in full["results"][0]["posterior"]
