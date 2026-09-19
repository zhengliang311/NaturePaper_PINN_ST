from __future__ import annotations

import ast
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from cascade_pinn.reference.independent_ltm import (
    _one_to_one_transfer_mass,
    _receiving_mass,
    _sending_mass,
    run_empty_serial_ltm,
    triangular_capacity,
)

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = (
    ROOT / "configs" / "physics" / "t0_physical_ltm_ctm_vertical_slice_v0.1.json"
)
LTM_PATH = ROOT / "src" / "cascade_pinn" / "reference" / "independent_ltm.py"
RUNNER_PATH = ROOT / "scripts" / "run_t0_physical_ltm_ctm_vertical_slice_v01.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("physical_ltm_ctm_runner", RUNNER_PATH)
assert RUNNER_SPEC is not None and RUNNER_SPEC.loader is not None
runner = importlib.util.module_from_spec(RUNNER_SPEC)
RUNNER_SPEC.loader.exec_module(runner)


def test_fixed_physical_design_is_self_consistent() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    fd = config["fundamental_diagram"]
    simulation = config["simulation"]
    capacity = triangular_capacity(
        fd["free_flow_speed_mps"],
        fd["congestion_wave_speed_mps"],
        fd["jam_density_vehicles_per_m"],
    )

    assert config["execution_policy"]["traffic_evolution"] == "SERVER_ONLY"
    assert config["claim_boundary"]["maximum_status"] == "DEVELOPMENT_COMPLETED"
    assert simulation["duration_seconds"] == 5400
    assert simulation["duration_minutes"] == 90
    assert simulation["time_step_seconds"] == 1.0
    assert simulation["common_output_interval_seconds"] == 10
    assert simulation["ctm_cell_widths_m"] == [50.0, 25.0]
    assert config["execution_budget"] == {
        "run_count": 6,
        "total_solver_steps": 32400,
        "ltm_solver_steps": 10800,
        "ltm_link_steps": 32400,
        "ltm_node_steps": 21600,
        "ctm_solver_steps": 21600,
        "ctm_cell_updates": 972000,
    }
    assert np.isclose(capacity, fd["derived_capacity_vehicles_per_s"], atol=1e-15)
    free_flow_times = [
        length / fd["free_flow_speed_mps"]
        for length in config["network"]["link_lengths_m"]
    ]
    backward_wave_times = [
        length / fd["congestion_wave_speed_mps"]
        for length in config["network"]["link_lengths_m"]
    ]
    assert np.allclose(free_flow_times, [36.0] * 3, rtol=0.0, atol=1e-12)
    assert np.allclose(backward_wave_times, [120.0] * 3, rtol=0.0, atol=1e-12)
    assert config["arms"][1]["onset_seconds"] == 1200
    assert config["arms"][1]["plateau_end_seconds"] == 2100
    assert config["arms"][1]["recovery_end_seconds"] == 2700


def test_server_execution_requires_linux_and_the_fixed_acknowledgement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    acknowledgement = config["execution_policy"]["required_server_acknowledgement"]
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="server OS"):
        runner._require_server_execution(config, acknowledgement)

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    with pytest.raises(RuntimeError, match="acknowledgement"):
        runner._require_server_execution(config, "wrong")
    runner._require_server_execution(config, acknowledgement)


def test_independent_ltm_does_not_import_project_physics() -> None:
    tree = ast.parse(LTM_PATH.read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.append(node.module)
    assert not any(name.startswith("cascade_pinn.physics") for name in imported)
    ast.parse(RUNNER_PATH.read_text(encoding="utf-8"))


def test_free_flow_and_backward_wave_indices_use_the_fixed_left_closed_clock() -> None:
    entries = np.zeros(122, dtype=np.float64)
    exits = np.zeros(122, dtype=np.float64)
    entries[1:] = 0.25
    assert _sending_mass(
        entries,
        exits,
        step=35,
        free_flow_lag_steps=36,
        step_capacity_vehicles=0.5,
    ) == 0.0
    assert _sending_mass(
        entries,
        exits,
        step=36,
        free_flow_lag_steps=36,
        step_capacity_vehicles=0.5,
    ) == 0.25

    full_entries = np.ones(122, dtype=np.float64)
    delayed_exits = np.zeros(122, dtype=np.float64)
    delayed_exits[1:] = 0.25
    assert _receiving_mass(
        full_entries,
        delayed_exits,
        step=119,
        backward_wave_lag_steps=120,
        step_capacity_vehicles=0.5,
        link_storage_vehicles=1.0,
    ) == 0.0
    assert _receiving_mass(
        full_entries,
        delayed_exits,
        step=120,
        backward_wave_lag_steps=120,
        step_capacity_vehicles=0.5,
        link_storage_vehicles=1.0,
    ) == 0.25


def test_event_capacity_is_applied_once_in_the_one_to_one_transfer() -> None:
    assert _one_to_one_transfer_mass(
        0.45,
        0.40,
        capacity_factor=0.5,
        step_capacity_vehicles=0.5,
    ) == 0.25


def test_fine_not_worse_is_checked_for_each_arm_metric_and_defined_time() -> None:
    def row(
        source: float,
        sink: float,
        storage: float,
        onset: float | None,
        clearance: float | None,
    ) -> dict[str, object]:
        curves = {
            "cumulative_source_admission_vehicles": source,
            "cumulative_sink_discharge_vehicles": sink,
            "corridor_vehicle_storage": storage,
        }
        timing = {
            "source_restriction_onset_seconds": onset,
            "source_restriction_clearance_seconds": clearance,
        }
        return {
            "curve_max_absolute_differences_vehicles": curves,
            "timing_absolute_differences_seconds": timing,
        }

    coarse = {
        "NO_EVENT": row(2.0, 2.0, 2.0, None, None),
        "EVENT_RECOVERY": row(4.0, 4.0, 4.0, 4.0, 4.0),
    }
    fine = {
        "NO_EVENT": row(1.0, 3.0, 1.0, None, None),
        "EVENT_RECOVERY": row(3.0, 3.0, 3.0, 5.0, 3.0),
    }
    details = runner._fine_not_worse_details(fine, coarse, tolerance=0.0)
    assert details["NO_EVENT:curve:cumulative_source_admission_vehicles"] is True
    assert details["NO_EVENT:curve:cumulative_sink_discharge_vehicles"] is False
    assert details["EVENT_RECOVERY:timing:source_restriction_onset_seconds"] is False
    assert details["EVENT_RECOVERY:timing:source_restriction_clearance_seconds"] is True


def test_budget_aggregation_and_full_tail_excess_use_every_declared_output() -> None:
    ltm_budget = {
        "solver_steps": 5400,
        "ltm_link_steps": 16200,
        "ltm_node_steps": 10800,
        "ctm_cell_updates": 0,
    }
    coarse_budget = {
        "solver_steps": 5400,
        "ltm_link_steps": 0,
        "ltm_node_steps": 0,
        "ctm_cell_updates": 162000,
    }
    fine_budget = coarse_budget | {"ctm_cell_updates": 324000}
    methods = {
        "LTM": {"NO_EVENT": {"budget": ltm_budget}, "EVENT_RECOVERY": {"budget": ltm_budget}},
        "CTM_50m": {
            "NO_EVENT": {"budget": coarse_budget},
            "EVENT_RECOVERY": {"budget": coarse_budget},
        },
        "CTM_25m": {
            "NO_EVENT": {"budget": fine_budget},
            "EVENT_RECOVERY": {"budget": fine_budget},
        },
    }
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    assert runner._realized_budget(methods) == config["execution_budget"]

    no_event = {
        "time_seconds": np.array([4790.0, 4800.0, 4810.0, 5400.0]),
        "corridor_vehicle_storage": np.array([0.0, 10.0, 10.0, 10.0]),
    }
    event = {
        "time_seconds": no_event["time_seconds"],
        "corridor_vehicle_storage": np.array([100.0, 10.1, 10.4, 10.2]),
    }
    tail = runner._tail_recovery_metrics(
        no_event,
        event,
        tail_start_seconds=4800.0,
        tail_end_seconds=5400.0,
    )
    assert tail["common_output_count"] == 3
    assert np.isclose(tail["event_minus_no_event_maximum_absolute_vehicles"], 0.4)


def test_one_step_empty_link_updates_only_the_entry_curve() -> None:
    result = run_empty_serial_ltm(
        link_lengths_m=[1.0],
        free_flow_speed_mps=1.0,
        congestion_wave_speed_mps=1.0,
        jam_density_vehicles_per_m=1.0,
        dt_seconds=1.0,
        steps=1,
        source_demand_vehicles_per_second=0.25,
        sink_supply_vehicles_per_second=0.5,
        internal_capacity_factors=np.empty((1, 0), dtype=np.float64),
    )
    assert result.cumulative_entries[:, 0].tolist() == [0.0, 0.25]
    assert result.cumulative_exits[:, 0].tolist() == [0.0, 0.0]
    assert result.total_vehicle_storage.tolist() == [0.0, 0.25]
    assert result.ledger_residual.tolist() == [0.0, 0.0]
