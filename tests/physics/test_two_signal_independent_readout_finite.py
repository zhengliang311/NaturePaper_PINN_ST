"""Artificial finite records only; never run a reference or traffic constructor."""
from __future__ import annotations

import ast
from copy import deepcopy
from fractions import Fraction as Q
import importlib.util
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/analyze_t1_two_signal_supply_loss_reference.py"
spec = importlib.util.spec_from_file_location("serial_independent_readout", SCRIPT)
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


def design(v="2", w="1", jam="1", capacity="2/3", demand="1/4", length="1", horizon="1"):
    return {"fundamental_diagram": {"free_flow_speed_m_per_s": v, "backward_wave_speed_m_per_s": w,
            "jam_density_veh_per_m": jam, "capacity_veh_per_s": capacity},
        "computational_links": [{"length_m": length} for _ in range(4)], "horizon_seconds": horizon,
        "source": {"demand_veh_per_s": demand}, "sink": {"supply_capacity_fraction": "1"},
        "signals": {"cycle_seconds": "60", "permitted_local_interval_seconds": ["0", "26"]},
        "nodes": [{"offset_seconds": "0"}, {"offset_seconds": "18"}, {}],
        "arms": [{"arm_id": "NO_EVENT", "internal_capacity_fraction": "1"}],
        "numerics": {"physical_tolerance": "1/10000000000"},
        "readout": {"fixed_comparison_windows_s": [["0", horizon]]}}


def piece(start, end, count, rate):
    return {"start_s": start, "end_s": end, "initial_count_veh": count, "rate_veh_per_s": rate}


def finite_record():
    common = {"node_capacity": ["1/4", "2/3", "0", "2/3", "2/3"],
              "receiving": ["2/3"] * 5, "queue_gap": ["0"] * 4,
              "green_receiving_limited": [False] * 5}
    first = {**deepcopy(common), "start_s": "0", "end_s": "1/2", "sending": ["1/4", "0", "0", "0", "0"],
        "nominal_permitted_sending": ["1/4", "0", "0", "0", "0"], "actual_flow": ["1/4", "0", "0", "0", "0"],
        "storage_margin": ["1"] * 4, "queue_gap_derivative": ["0"] * 4,
        "storage_margin_derivative": ["-1/4", "0", "0", "0"]}
    second = {**deepcopy(common), "start_s": "1/2", "end_s": "1", "sending": ["1/4", "1/4", "0", "0", "0"],
        "nominal_permitted_sending": ["1/4", "1/4", "0", "0", "0"], "actual_flow": ["1/4", "1/4", "0", "0", "0"],
        "storage_margin": ["7/8", "1", "1", "1"], "queue_gap_derivative": ["0"] * 4,
        "storage_margin_derivative": ["-1/4", "-1/4", "0", "0"]}
    return {"status": "SERIAL_BOUNDARIES_CLOSED", "completed_until_s": "1",
            "boundaries": [[piece("0", "1", "0", "1/4")],
                           [piece("0", "1/2", "0", "0"), piece("1/2", "1", "0", "1/4")],
                           *[[piece("0", "1", "0", "0")] for _ in range(3)]],
            "intervals": [first, second]}


def test_finite_affine_records_independently_close():
    result = reader.verify_reference_arm(finite_record(), design(), "NO_EVENT")
    assert result["summary"]["all_exact_interval_checks_passed"] is True
    assert result["summary"]["joint_interval_count"] == 2
    assert result["summary"]["nodes"]["J1"]["first_positive_loss_interval_s"] is None


def test_boundary_discontinuity_is_not_accepted():
    rows = [piece("0", "1/2", "0", "1/4"), piece("1/2", "1", "0", "1/4")]
    with pytest.raises(ValueError, match="contiguous continuous"):
        reader.AffineCurve(rows, Q(1))


def test_delayed_rate_switch_cannot_be_omitted():
    record = finite_record()
    record["intervals"] = [deepcopy(record["intervals"][0])]
    record["intervals"][0]["end_s"] = "1"
    with pytest.raises(ValueError, match="omitted current delayed"):
        reader.verify_reference_arm(record, design(), "NO_EVENT")


def test_phase_switch_cannot_be_omitted():
    record = finite_record()
    record["completed_until_s"] = "27"
    record["boundaries"] = [[piece("0", "27", "0", "1/4")],
                            *[[piece("0", "27", "0", "0")] for _ in range(4)]]
    record["intervals"] = [deepcopy(record["intervals"][0])]
    record["intervals"][0]["end_s"] = "27"
    with pytest.raises(ValueError, match="omitted current delayed"):
        reader.verify_reference_arm(record, design(length="100", horizon="27"), "NO_EVENT")


@pytest.mark.parametrize("key,value", [
    ("actual_flow", ["1/4", "1/3", "0", "0", "0"]),
    ("sending", ["1/4", "2/3", "0", "0", "0"]),
    ("queue_gap_derivative", ["1", "0", "0", "0"]),
    ("green_receiving_limited", [False, False, True, False, False]),
])
def test_incorrect_recorded_state_is_rejected(key, value):
    record = finite_record()
    record["intervals"][1][key] = value
    with pytest.raises(ValueError):
        reader.verify_reference_arm(record, design(), "NO_EVENT")


def test_midpoint_positive_queue_uses_capacity_not_delayed_rate():
    curves = [reader.AffineCurve([piece("0", "1", "0", "1/4")], Q(1)),
              *[reader.AffineCurve([piece("0", "1", "0", "0")], Q(1)) for _ in range(4)]]
    state = reader.margin_state(curves, Q(3, 4), [Q(1)] * 4, Q(2), Q(1), Q(1), Q(2, 3))
    assert state[0][0] == Q(1, 16)
    assert state[2][0] == Q(2, 3)


def test_negative_delayed_storage_is_rejected():
    curves = [reader.AffineCurve([piece("0", "1", "0", "2")], Q(1)),
              *[reader.AffineCurve([piece("0", "1", "0", "0")], Q(1)) for _ in range(4)]]
    with pytest.raises(ValueError, match="nonnegative exact delayed margin"):
        reader.margin_state(curves, Q(3, 4), [Q(1)] * 4, Q(2), Q(1), Q(1), Q(2, 3))


def test_loss_merging_preserves_phase_separation_and_opportunity():
    pieces = [(Q(1), Q(2), Q(1, 2)), (Q(2), Q(3), Q(1, 4)), (Q(4), Q(5), Q(1, 2))]
    merged = reader.merged_losses(pieces)
    assert merged == [[Q(1), Q(3), Q(3, 4)], [Q(4), Q(5), Q(1, 2)]]
    window = reader.window_exact(pieces, Q(3, 2), Q(9, 2))
    assert window == {"duration_s": 2., "unserved_sending_opportunity_veh": .75}


def artificial_one_step():
    d, c = float(Q(75, 416)), float(Q(25, 52))
    old = np.zeros(4); new = np.array([d / 25, 0., 0., 0.])
    cumulative = np.array([[0.] * 5, [d, 0., 0., 0., 0.]])
    flux = np.array([[d, 0., 0., 0., 0.]])
    caps = np.array([[d, c, 0., c, c]])
    return {"time_s": np.array([0., 1.]), "step_time_start_s": np.array([0.]), "step_time_end_s": np.array([1.]),
        "node_cumulative_veh": cumulative, "unadmitted_veh": np.zeros(2),
        "step_density_veh_per_m": np.stack((old, new)), "segment_inventory_veh": np.array([[0.] * 4, [d, 0., 0., 0.]]),
        "road_inventory_veh": np.array([[0.] * 3, [d, 0., 0.]]), "snapshot_time_s": np.array([0.]),
        "density_veh_per_m": old[None, :], "segment_cell_offsets": np.arange(5),
        "segment_lengths_m": np.array([25.] * 4), "cell_center_m": np.array([12.5] * 4),
        "final_density_veh_per_m": new, "node_flux_veh_per_s": flux, "node_sending_veh_per_s": flux.copy(),
        "node_receiving_veh_per_s": np.array([[c] * 5]), "node_nominal_service_veh_per_s": caps,
        "node_nominal_permitted_sending_veh_per_s": flux.copy(), "node_receiving_reduction_veh_per_s": np.zeros((1, 5))}


def one_step_context():
    cfg = design("125/9", "25/6", "3/20", "25/52", "75/416", "25", "1")
    ref = {"curves": [reader.AffineCurve([piece("0", "1", "0", "75/416")], Q(1)),
                      *[reader.AffineCurve([piece("0", "1", "0", "0")], Q(1)) for _ in range(4)]],
           "summary": {"nodes": {node: {"window_metrics": [{"duration_s": 0., "unserved_sending_opportunity_veh": 0.}]}
                                    for node in ("J1", "J2")}}}
    common = np.array([[0.] * 5, [float(Q(75, 416)), 0., 0., 0., 0.]])
    grid = {"grid_id": "ARTIFICIAL_ONE_STEP", "dx_m": "25", "dt_s": "1"}
    return cfg, ref, common, grid


def test_saved_artificial_one_step_is_recomputed_without_constructor():
    cfg, ref, common, grid = one_step_context()
    result = reader.analyze_ctm(artificial_one_step(), grid, cfg, "NO_EVENT", ref, common)
    assert result["every_requested_physical_check_passed"] is True
    assert result["maximum_independent_physical_residuals"]["every_cell_conservative_update"] <= float(Q(cfg["numerics"]["physical_tolerance"]))
    assert result["finite_front_cross_node_target_status"] == "PARTIAL_NOT_CERTIFIED_FROM_MICRO_GAP"


@pytest.mark.parametrize("field", ["step_density_veh_per_m", "node_flux_veh_per_s", "node_nominal_service_veh_per_s", "unadmitted_veh"])
def test_inconsistent_saved_one_step_is_rejected(field):
    cfg, ref, common, grid = one_step_context()
    data = artificial_one_step()
    if field == "step_density_veh_per_m":
        data[field][-1, 0] += .001
    elif field == "unadmitted_veh":
        data[field][-1] += .001
    else:
        data[field][0, 1] += .001
    with pytest.raises(ValueError):
        reader.analyze_ctm(data, grid, cfg, "NO_EVENT", ref, common)


def test_early_causal_domain_does_not_fill_initial_empty_region():
    curve = reader.AffineCurve([piece("0", "1", "0", "1/4")], Q(1))
    zero = reader.AffineCurve([piece("0", "1", "0", "0")], Q(1))
    assert reader.reference_count(Q(1), Q(1, 4), curve, zero, Q(2), Q(2), Q(1), Q(1)) == 0
    assert reader.reference_count(Q(1, 4), Q(1, 4), curve, zero, Q(2), Q(2), Q(1), Q(1)) == Q(1, 32)


def test_entry_rejects_nonserver_before_reading_paths(monkeypatch):
    monkeypatch.setattr(reader.platform, "system", lambda: "Windows")
    monkeypatch.setattr(reader.sys, "argv", [str(SCRIPT), "--run-dir", "missing", "--config", "missing",
        "--output-dir", "missing", "--source-commit", "fixture", "--allocation-id", "fixture"])
    with pytest.raises(RuntimeError, match="requires a server"):
        reader.main()


def test_no_traffic_constructor_import_or_call():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    imports = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    imports += [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
    assert not any("serial_signal_reference" in name or "serial_signal_ctm" in name for name in imports)
    calls = [node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)]
    assert "solve_serial_reference" not in calls and "run_grid" not in calls
