from __future__ import annotations

import ast
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from cascade_pinn.reference.independent_merge_diverge_ltm import (
    LINK_IDS,
    _equal_priority_merge_mass,
    _full_fifo_diverge_mass,
    run_empty_merge_diverge_ltm,
    triangular_capacity,
)


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = (
    ROOT / "configs" / "physics" / "t1_physical_merge_diverge_ltm_ctm_v0.1.json"
)
LTM_PATH = (
    ROOT / "src" / "cascade_pinn" / "reference" / "independent_merge_diverge_ltm.py"
)
RUNNER_PATH = ROOT / "scripts" / "run_t1_physical_merge_diverge_ltm_ctm_v01.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("physical_t1_runner", RUNNER_PATH)
assert RUNNER_SPEC is not None and RUNNER_SPEC.loader is not None
runner = importlib.util.module_from_spec(RUNNER_SPEC)
RUNNER_SPEC.loader.exec_module(runner)


def _config() -> dict[str, object]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_fixed_design_physics_and_budget_are_self_consistent() -> None:
    config = _config()
    fd = config["fundamental_diagram"]
    simulation = config["simulation"]
    capacity = triangular_capacity(
        fd["free_flow_speed_mps"],
        fd["congestion_wave_speed_mps"],
        fd["jam_density_vehicles_per_m"],
    )
    assert config["execution_policy"]["traffic_evolution"] == "SERVER_ONLY"
    assert config["claim_boundary"]["maximum_status"] == "DEVELOPMENT_COMPLETED"
    assert tuple(row["link_id"] for row in config["network"]["links"]) == LINK_IDS
    assert simulation["duration_seconds"] == 5400
    assert simulation["time_step_seconds"] == 1.0
    assert simulation["ctm_cell_widths_m"] == [50.0, 25.0]
    assert np.isclose(capacity, fd["derived_capacity_vehicles_per_s"], atol=1e-15)
    assert config["execution_budget"] == {
        "run_count": 6,
        "total_solver_steps": 32400,
        "ltm": {
            "run_count": 2,
            "solver_steps": 10800,
            "link_count": 5,
            "link_steps": 54000,
            "sending_and_receiving_evaluations": 108000,
            "internal_node_count": 2,
            "internal_node_steps": 21600,
            "external_boundary_count": 4,
            "external_boundary_steps": 43200,
            "total_node_and_external_boundary_steps": 64800,
        },
        "ctm": {
            "run_count": 4,
            "solver_steps": 21600,
            "link_count": 5,
            "cell_updates": 1620000,
            "grids": [
                {
                    "cell_width_m": 50.0,
                    "cells_per_link": 10,
                    "cells_per_run": 50,
                    "run_count": 2,
                    "cell_updates": 540000,
                },
                {
                    "cell_width_m": 25.0,
                    "cells_per_link": 20,
                    "cells_per_run": 100,
                    "run_count": 2,
                    "cell_updates": 1080000,
                },
            ],
        },
    }


def test_analytical_wave_times_recompute_from_physical_parameters() -> None:
    config = _config()
    analytical = runner._analytical_reference(config)
    assert np.isclose(
        analytical["primary_exit_front_reaches_diverge_seconds"], 1538.4, atol=1e-10
    )
    assert np.isclose(
        analytical["trunk_front_reaches_merge_seconds"], 1752.0, atol=1e-10
    )
    assert np.isclose(
        analytical["diverge_to_merge_propagation_seconds"], 213.6, atol=1e-10
    )


def test_server_guard_precedes_any_traffic_evolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = _config()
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
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.append(node.module)
    assert not any(name.startswith("cascade_pinn.physics") for name in imported)
    ast.parse(RUNNER_PATH.read_text(encoding="utf-8"))


def test_independent_node_formulas_include_redistribution_and_full_fifo() -> None:
    assert np.allclose(
        _equal_priority_merge_mass(np.array([0.1, 0.5]), 0.4),
        [0.1, 0.3],
    )
    assert np.allclose(
        _equal_priority_merge_mass(np.array([0.3, 0.3]), 0.4),
        [0.2, 0.2],
    )
    assert np.allclose(
        _full_fifo_diverge_mass(0.5, np.array([0.15, 0.5])),
        [0.15, 0.05],
    )
    assert np.allclose(
        _full_fifo_diverge_mass(0.1, np.array([0.5, 0.5])),
        [0.075, 0.025],
    )


def test_one_step_open_boundary_rejects_without_external_queue_state() -> None:
    result = run_empty_merge_diverge_ltm(
        link_lengths_m=[1.0] * 5,
        free_flow_speed_mps=1.0,
        congestion_wave_speed_mps=1.0,
        jam_density_vehicles_per_m=1.0,
        dt_seconds=1.0,
        steps=1,
        source_demand_rates_vehicles_per_second=[[1.0, 0.0]],
        sink_supply_rates_vehicles_per_second=[[0.5, 0.5]],
    )
    assert np.allclose(result.source_request_mass[0], [1.0, 0.0])
    assert np.allclose(result.source_admission_mass[0], [0.5, 0.0])
    assert np.allclose(result.source_rejected_mass[0], [0.5, 0.0])
    assert not hasattr(result, "source_queue_vehicles")
    assert np.max(np.abs(result.ledger_residual)) == 0.0


def test_linear_recovery_uses_exact_interval_average() -> None:
    arm = _config()["arms"][1]
    assert runner._primary_sink_factor(arm, 1199.0, 1.0) == 1.0
    assert runner._primary_sink_factor(arm, 1200.0, 1.0) == 0.25
    assert runner._primary_sink_factor(arm, 2099.0, 1.0) == 0.25
    assert np.isclose(runner._primary_sink_factor(arm, 2100.0, 1.0), 0.250625)
    assert np.isclose(runner._primary_sink_factor(arm, 2699.0, 1.0), 0.999375)
    assert runner._primary_sink_factor(arm, 2700.0, 1.0) == 1.0


def test_ctm_event_is_bound_to_primary_external_sink_not_diverge_capacity() -> None:
    config = _config()
    event = config["arms"][1]
    model, _ = runner._build_ctm_model(config, event, 25.0)
    capacity = config["fundamental_diagram"]["derived_capacity_vehicles_per_s"]
    assert np.isclose(model.sink_supplies["PRIMARY_EXIT"](1200.0), 0.25 * capacity)
    diverge = next(node for node in model.junctions if node.node_id == runner.DIVERGE_ID)
    assert diverge.movement_capacity_factors == (1.0, 1.0)


def test_restriction_summary_uses_active_constraint_and_interval_clock() -> None:
    row = runner._restriction_summary(
        np.array([0.0, 0.4, 0.4, 0.4, 0.4]),
        np.array([0.0, 0.4, 0.2, 0.2, 0.4]),
        dt_seconds=1.0,
        tolerance=1e-10,
        pre_recovery_end_seconds=4.0,
    )
    assert row["onset_seconds"] == 2.0
    assert row["clearance_seconds"] == 4.0
    assert row["continuous_until_pre_recovery_end"] is True
    assert row["duration_before_pre_recovery_end_seconds"] == 2.0


def test_compact_summary_writer_serializes_numpy_scalar_results() -> None:
    output = ROOT / "artifacts" / "runs" / "_t1_numpy_scalar_writer_test.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        runner._write_json(
            output,
            {
                "check": np.bool_(True),
                "count": np.int64(3),
                "value": np.float64(0.5),
            },
        )
        assert json.loads(output.read_text(encoding="utf-8")) == {
            "check": True,
            "count": 3,
            "value": 0.5,
        }
        assert json.loads(runner._compact_json({"check": np.bool_(True)})) == {
            "check": True
        }
    finally:
        output.unlink(missing_ok=True)
