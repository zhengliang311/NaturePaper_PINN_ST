"""Hand-set new-truth readout fixtures, never trajectory construction."""
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_t1_two_signal_supply_catalogue_stress as reader


def documents():
    config = json.loads((ROOT / "configs/physics/t1_two_signal_supply_catalogue_stress_development_design.json").read_text())
    measurement = json.loads((ROOT / config["frozen_measurement_design"]).read_text())
    base = json.loads((ROOT / measurement["base_design_path"]).read_text())
    return config, measurement, base


def one_hand_step():
    """One finite Godunov update written algebraically, not a time evolution loop."""
    _config, _measurement, base = documents()
    base["horizon_seconds"] = "1/4"
    for link in base["computational_links"]:
        link["length_m"] = "25/4"
    base["arms"][1]["capacity_stages"] = [{"start_s": "0", "end_s": "1/4", "capacity_fraction": "1"}]
    _v, _w, _jam, capacity, demand, _lengths = reader.physics(base)
    dt, dx = .25, 6.25
    c, d = float(capacity), float(demand)
    states = np.array([[0., 0., 0., 0.], [d * dt / dx, 0., 0., 0.]])
    cumulative = np.zeros((2, 5)); cumulative[1, 0] = d * dt
    sending = np.array([[d, 0., 0., 0., 0.]])
    cap = np.array([[d, c, 0., c, c]])
    inventory = np.array([[0., 0., 0., 0.], [d * dt, 0., 0., 0.]])
    arrays = {"time_s": np.array([0., dt]), "step_time_start_s": np.array([0.]), "step_time_end_s": np.array([dt]),
              "step_density_veh_per_m": states, "node_cumulative_veh": cumulative, "unadmitted_veh": np.zeros(2),
              "segment_inventory_veh": inventory, "road_inventory_veh": inventory[:, :3],
              "segment_cell_offsets": np.arange(5), "segment_lengths_m": np.full(4, dx),
              "dx_m": np.array(dx), "dt_s": np.array(dt), "cell_center_m": np.full(4, dx / 2),
              "snapshot_time_s": np.array([0.]), "density_veh_per_m": states[:1], "final_density_veh_per_m": states[-1],
              "node_sending_veh_per_s": sending, "node_receiving_veh_per_s": np.full((1, 5), c),
              "node_nominal_service_veh_per_s": cap, "node_nominal_permitted_sending_veh_per_s": sending,
              "node_flux_veh_per_s": sending, "node_receiving_reduction_veh_per_s": np.zeros((1, 5))}
    return arrays, {"dx_m": dx, "dt_s": dt}, base


def test_one_saved_hand_step_and_mutation():
    arrays, grid, base = one_hand_step()
    verified = reader.verify_new_ctm(arrays, grid, base)
    assert verified["all_new_ctm_physical_checks_passed"] and verified["step_count"] == 1
    altered = deepcopy(arrays)
    altered["step_density_veh_per_m"][1, 0] += .001
    with pytest.raises(ValueError, match="every_cell_conservative_update"):
        reader.verify_new_ctm(altered, grid, base)


def test_fixed_supply_history_not_observation_or_atom():
    config, measurement, base = documents()
    altered, stages = reader.truth_design(config, base)
    assert stages not in [item["capacity_stages"] for item in reader.finite.specifications(measurement)]
    assert base["arms"][1]["capacity_stages"] != altered["arms"][1]["capacity_stages"]
    assert measurement["synthetic_report"]["severity"] == "UNKNOWN"
    assert measurement["synthetic_report"]["clearance_or_recovery"] == "UNKNOWN"
    assert [reader.finite.capacity({"capacity_stages": stages}, time) for time in (1270, 1470, 2170)] == [Q(1, 8), Q(1, 8), Q(3, 8)]
    assert [1 - reader.finite.capacity({"capacity_stages": stages}, time) for time in (2250, 2450, 2650)] == [Q(5, 8), Q(5, 8), Q(0)]


def test_six_row_dual_truth_schema_without_real_physics(monkeypatch):
    """Bind hand curves and stub only the new physical check; keep real arithmetic."""
    config, measurement, base = documents()
    rows = [{"start_s": "0", "end_s": "5400", "initial_count_veh": "0", "rate_veh_per_s": "1/10"}]
    exact_record = {"boundaries": [rows] * 5, "elapsed_seconds": 0., "analytic_event_count": 1}
    curves = [reader.AffineCurve(row, Q(5400)) for row in exact_record["boundaries"]]
    records = [{**spec, **exact_record} for spec in reader.finite.specifications(measurement)]
    times = np.array(sorted({*range(900, 2171, 15), 1270, 1470, 2170}), dtype=float)
    arrays = {"time_s": times, "node_cumulative_veh": times[:, None] * np.full((1, 5), .1),
              "step_density_veh_per_m": np.full((len(times), 30), .02), "road_inventory_veh": np.full((len(times), 3), 1.5),
              "segment_cell_offsets": np.array([0, 10, 20, 25, 30]), "dx_m": np.array(25.)}
    altered, stages = reader.truth_design(config, base)
    primary = reader.finite.evaluation_truth(arrays, measurement, altered)
    secondary = {issue: reader.finite.targets({"capacity_stages": stages}, curves, issue, measurement, altered)
                 for issue in measurement["issue_times_s"]}
    study = {"candidate_ids": config["frozen_candidate_origin"]["candidate_ids"], "primary_truth": primary,
             "secondary_truth": secondary, "grid_record": {"complete": True, "error": None, "npz_filename": "truth-fine.npz",
                 "dx_m": 6.25, "dt_s": .25, "elapsed_seconds": 0., "step_count": 1, "cell_count": 4}, "measurements": []}
    for issue in measurement["issue_times_s"]:
        for design in measurement["observations"]["designs"]:
            panel = reader.finite.observation_panel(arrays, measurement, issue, design, base)
            post = reader.finite.posterior(records, [curves] * 8, panel, measurement, base)
            atoms = post["targets_by_candidate"]
            row = {"issue_time_s": issue, "design_id": design, "observation_panel": panel, "posterior": post, "target_atoms": atoms}
            for truth_name, truth in (("primary", primary[issue]), ("secondary", secondary[issue])):
                for predictive, weights in (("prior", [.125] * 8), ("posterior", post["posterior_weights"])):
                    row[f"{truth_name}_{predictive}_score"] = reader.finite.scores(atoms, weights, truth)
            study["measurements"].append(row)
    monkeypatch.setattr(reader, "verify_reference_arm", lambda *a: {"curves": curves, "summary": {"all_exact_interval_checks_passed": True}})
    monkeypatch.setattr(reader, "verify_new_ctm", lambda *a: {"all_new_ctm_physical_checks_passed": True, "step_count": 1, "cell_count": 4})
    output = reader.analyse_study(study, exact_record, records, arrays, config, measurement, base)
    assert output["all_requested_checks_passed"] and not output["old_candidate_physics_repeated"]
    assert len(output["measurements"]) == 6 and len(output["early_equal_prefix_readout"]) == 8
    row = output["measurements"][0]
    assert row["posterior_weights"] == [.125] * 8
    assert row["continuous_minus_ctm_inventory_veh"] == pytest.approx([-1.5] * 3)
    assert row["secondary_posterior_score"]["component_scores"]["state"]["mean_crps"] == 0.
    assert row["primary_posterior_score"]["component_scores"]["state"]["mean_crps"] > 0.
    altered_study = deepcopy(study)
    altered_study["measurements"][0]["observation_panel"]["report"]["severity"] = "7/8"
    with pytest.raises(ValueError, match="available input excludes"):
        reader.analyse_study(altered_study, exact_record, records, arrays, config, measurement, base)
