"""Artificial profile arithmetic and stubbed construction; no real traffic data."""
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import run_t1_two_signal_supply_catalogue_stress as runner
from cascade_pinn.physics.serial_signal_ctm import (
    SerialArmBudget, SerialParameters, nominal_node_services, run_grid,
)
from cascade_pinn.observations.finite_supply_measurement import candidate_targets


def documents():
    config = json.loads((ROOT / "configs/physics/t1_two_signal_supply_catalogue_stress_development_design.json").read_text())
    measurement = json.loads((ROOT / config["frozen_measurement_design"]).read_text())
    base = json.loads((ROOT / measurement["base_design_path"]).read_text())
    return config, measurement, base


def hand_record():
    rows = [{"start_s": "0", "end_s": "5400", "initial_count_veh": "0", "rate_veh_per_s": "1/10"}]
    return {"status": "SERIAL_BOUNDARIES_CLOSED", "error": None, "completed_until_s": "5400",
            "analytic_event_count": 1, "elapsed_seconds": 0., "boundaries": [rows] * 5, "intervals": []}


def hand_arrays():
    times = np.array(sorted({*range(900, 2171, 15), 1270, 1470, 2170}), dtype=float)
    return {"time_s": times, "step_time_start_s": times[:-1], "step_time_end_s": times[1:],
            "node_cumulative_veh": times[:, None] * np.full((1, 5), .1),
            "step_density_veh_per_m": np.full((len(times), 30), .02),
            "road_inventory_veh": np.full((len(times), 3), 1.5),
            "segment_cell_offsets": np.array([0, 10, 20, 25, 30]), "dx_m": np.array(25.)}


def hand_candidates(measurement):
    # The original fixed finite catalogue's prescribed capacity curves only.
    result = []
    for si, initial in enumerate(measurement["candidate_library"]["initial_capacity_fractions"]):
        for profile in measurement["candidate_library"]["recovery_profiles"]:
            stages = [{"start_s": "0", "end_s": "1200", "capacity_fraction": "1"},
                      {"start_s": "1200", "end_s": "2100", "capacity_fraction": initial}]
            stages += [{"start_s": a, "end_s": b, "capacity_fraction": initial if value == "INITIAL" else value}
                       for a, b, value in profile["stages"]]
            result.append({**hand_record(), "candidate_id": f"S{si}_{profile['id']}",
                           "initial_capacity_fraction": initial, "capacity_stages": stages})
    return result


def test_preparation_has_one_explicit_absent_history_without_traffic_solve():
    config, measurement, _base = documents()
    _measurement, _base, _parameters, design, stages = runner.prepare_study(config)
    assert design.node_caps[3].rate_at(Q(1200)) == Q(25, 416)
    assert design.node_caps[3].rate_at(Q(2100)) == Q(75, 416)
    assert design.node_caps[3].rate_at(Q(2550)) == Q(25, 52)
    assert stages not in [record["capacity_stages"] for record in hand_candidates(measurement)]
    assert _measurement == measurement


@pytest.mark.parametrize("start,end,fraction", [
    (1199.75, 1200., 1.), (1200., 1200.25, .125), (2099.75, 2100., .125),
    (2100., 2100.25, .375), (2549.75, 2550., .375), (2550., 2550.25, 1.),
    (2099.5, 2100.5, .25), (2549.5, 2550.5, .6875),
])
def test_explicit_profile_not_old_event_label_selects_actual_point_service(start, end, fraction):
    parameters = SerialParameters((1.,) * 4, 1., 1., 2., 1., .5)
    stages = ((0., 1200., 1.), (1200., 2100., .125), (2100., 2550., .375), (2550., 5400., 1.))
    service = nominal_node_services(start, end, parameters, "NEW_HISTORY", point_capacity_stages=stages)
    assert service[3] == fraction
    assert service[0] == .5 and service[4] == 1.


def test_nonaligning_new_profile_cut_is_rejected_before_any_step():
    parameters = SerialParameters((1.,) * 4, 1., 1., 2., 1., .5)
    with pytest.raises(ValueError, match="service switch"):
        run_grid(parameters, "NEW_HISTORY", 1., .25, .5, np.asarray([0., .5]),
                 SerialArmBudget(30., 512., lambda: 0.), 1e-10,
                 point_capacity_stages=((0., .1, 1.), (.1, .5, .125)))


def test_primary_secondary_truth_share_supply_but_not_state_and_never_refit():
    config, measurement, base = documents()
    stages = [{"start_s": a, "end_s": b, "capacity_fraction": value}
              for a, b, value in config["new_truth"]["capacity_fraction_stages"]]
    primary, secondary, difference = runner.evaluation_truth(hand_arrays(), hand_record(), stages, measurement, base)
    assert primary["1270"]["severity"] == secondary["1270"]["severity"] == [.875]
    assert primary["2170"]["severity"] == secondary["2170"]["severity"] == [.625]
    assert primary["1270"]["recovery"] == secondary["1270"]["recovery"] == [.625, .625, 0.]
    assert primary["1270"]["state"] == [.04] * 3
    assert secondary["1270"]["state"] == [0.] * 3
    assert difference["1270"]["road_inventory_veh"] == [-1.5] * 3


def test_available_panels_use_only_old_eight_atoms_and_keep_unfavorable_scores():
    config, measurement, base = documents()
    arrays, candidates = hand_arrays(), hand_candidates(measurement)
    stages = [{"start_s": a, "end_s": b, "capacity_fraction": value}
              for a, b, value in config["new_truth"]["capacity_fraction_stages"]]
    primary, secondary, _ = runner.evaluation_truth(arrays, hand_record(), stages, measurement, base)
    rows = runner.construct_measurements(candidates, arrays, measurement, base, primary, secondary, lambda: None, [])
    assert len(rows) == 6
    for row in rows:
        assert row["posterior"]["candidate_ids"] == config["frozen_candidate_origin"]["candidate_ids"]
        assert len(row["target_atoms"]) == 8
        assert "capacity_stages" not in row["observation_panel"]
        assert all(observation["available_at_s"] <= float(row["issue_time_s"])
                   for observation in row["observation_panel"]["observations"])
        assert all(row["posterior"]["conditional_recovery_weights"][severity]["weights"] == [.25] * 4
                   for severity in ("0", "1/4"))
        assert row["primary_prior_score"]["three_component_crps"] is not None
        assert row["secondary_prior_score"]["three_component_crps"] is not None
    assert rows[0]["target_atoms"][0] == candidate_targets(candidates[0], Q(1270), measurement, base)


def test_interrupted_measurement_preserves_actual_panel_prefix():
    config, measurement, base = documents()
    stages = [{"start_s": a, "end_s": b, "capacity_fraction": value}
              for a, b, value in config["new_truth"]["capacity_fraction_stages"]]
    primary, secondary, _ = runner.evaluation_truth(hand_arrays(), hand_record(), stages, measurement, base)
    rows, calls = [], []
    def stop():
        calls.append(None)
        if len(calls) == 3:
            raise RuntimeError("artificial budget interruption")
    with pytest.raises(RuntimeError, match="artificial budget"):
        runner.construct_measurements(hand_candidates(measurement), hand_arrays(), measurement, base,
                                      primary, secondary, stop, rows)
    assert len(rows) == 2


def stubbed_runtime(monkeypatch, tmp_path, *, exact_status="SERIAL_BOUNDARIES_CLOSED", fine_complete=True):
    config, measurement, base = documents()
    path = tmp_path / "design.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setenv("T1_MEASUREMENT_ALLOCATION_ID", "ARTIFICIAL_ONLY")
    monkeypatch.setattr(runner, "environment", lambda allocation: {"measurement_allocation_id": allocation})
    monkeypatch.setitem(sys.modules, "resource", SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _: SimpleNamespace(ru_maxrss=1)))
    monkeypatch.setitem(sys.modules, "signal", SimpleNamespace(SIGALRM=0, ITIMER_REAL=0, signal=lambda *a: None, setitimer=lambda *a: None))
    _m, _b, parameters, design, stages = runner.prepare_study(config)
    monkeypatch.setattr(runner, "prepare_study", lambda _: (measurement, base, parameters, design, stages))
    monkeypatch.setattr(runner, "read_candidates", lambda *a: hand_candidates(measurement))
    calls = []
    monkeypatch.setattr(runner, "solve_serial_reference", lambda *a: calls.append("new_exact_stub") or None)
    record = hand_record()
    record["status"] = exact_status
    record["error"] = None if exact_status == "SERIAL_BOUNDARIES_CLOSED" else "artificial exact stop"
    monkeypatch.setattr(runner, "serial_boundary_record", lambda _: record)
    def fine(*a, **kwargs):
        calls.append(("new_ctm_stub", a[1], kwargs["point_capacity_stages"]))
        return SimpleNamespace(arrays=hand_arrays(), complete=fine_complete, status="ARTIFICIAL_ONLY",
                               error=None if fine_complete else "artificial CTM stop",
                               physical_checks={"artificial_only": True}, diagnostics={})
    monkeypatch.setattr(runner, "run_grid", fine)
    args = SimpleNamespace(config=path, input_run_dir=tmp_path / "not-real-input", output_dir=tmp_path / "artificial-output",
                           source_commit="ARTIFICIAL_ONLY", allocation_id="ARTIFICIAL_ONLY", server_execution_ack=runner.ACK)
    return args, calls


def test_fully_stubbed_one_truth_one_ctm_zero_new_candidates_and_output_contract(monkeypatch, tmp_path):
    args, calls = stubbed_runtime(monkeypatch, tmp_path)
    assert runner.run(args) == 0
    summary = json.loads((args.output_dir / "study-summary.json").read_text())
    readout = json.loads((args.output_dir / "study-readout.json").read_text())
    boundary = json.loads((args.output_dir / "truth-boundaries.json").read_text())
    assert summary["all_requested_study_completed"]
    assert summary["new_exact_truth_solution_count"] == summary["new_ctm_solution_count"] == 1
    assert summary["new_candidate_solution_count"] == 0
    assert len(calls) == 2 and calls[1][1] == boundary["case_id"]
    assert calls[1][2][1:] == ((1200., 2100., .125), (2100., 2550., .375), (2550., 5400., 1.))
    assert readout["grid_record"]["npz_filename"] == "truth-fine.npz"
    assert len(readout["measurements"]) == 6
    assert "candidates" not in readout


@pytest.mark.parametrize("exact_status,fine_complete,expected_ctm", [
    ("UNRESOLVED", True, 0), ("SERIAL_BOUNDARIES_CLOSED", False, 1),
])
def test_stopped_stub_preserves_original_prefix_no_automatic_retry(monkeypatch, tmp_path, exact_status, fine_complete, expected_ctm):
    args, calls = stubbed_runtime(monkeypatch, tmp_path, exact_status=exact_status, fine_complete=fine_complete)
    assert runner.run(args) == 2
    summary = json.loads((args.output_dir / "study-summary.json").read_text())
    assert summary["new_ctm_solution_count"] == expected_ctm
    assert len(calls) == expected_ctm + 1
    assert summary["new_exact_truth_solution_count"] == 1 and summary["new_candidate_solution_count"] == 0
    assert summary["error"] is not None and not summary["all_requested_study_completed"]
    assert (args.output_dir / "truth-boundaries.json").exists()
    assert (args.output_dir / "truth-fine.npz").exists() == bool(expected_ctm)


def test_server_guard_precedes_source_read_or_physical_call(monkeypatch, tmp_path):
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    args = SimpleNamespace(server_execution_ack=runner.ACK, allocation_id="NONE")
    with pytest.raises(RuntimeError, match="admitted server allocation"):
        runner.run(args)


def test_changed_new_history_or_budget_is_not_silently_used():
    config, _measurement, _base = documents()
    changed = deepcopy(config)
    changed["new_truth"]["capacity_fraction_stages"][1][2] = "1/4"
    with pytest.raises(ValueError, match="scope, physical inputs or budget"):
        runner.prepare_study(changed)
    changed = deepcopy(config)
    changed["budget"]["maximum_exact_truth_wall_seconds"] = 16
    with pytest.raises(ValueError, match="scope, physical inputs or budget"):
        runner.prepare_study(changed)
