from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "physics" / "t0_physical_ctm_refinement_v0.1.json"
BASE_RUNNER_PATH = (
    ROOT / "scripts" / "run_t0_physical_ltm_ctm_vertical_slice_v01.py"
)
RUNNER_SPEC = importlib.util.spec_from_file_location("physical_base_runner", BASE_RUNNER_PATH)
assert RUNNER_SPEC is not None and RUNNER_SPEC.loader is not None
base_runner = importlib.util.module_from_spec(RUNNER_SPEC)
RUNNER_SPEC.loader.exec_module(base_runner)


def test_refinement_design_fixes_physics_reference_and_real_budget() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    fd = config["fundamental_diagram"]
    network = config["network"]
    simulation = config["simulation"]
    reference = config["reference"]

    capacity = float(fd["derived_capacity_vehicles_per_s"])
    upstream_flow = float(network["source_demand_fraction_of_capacity"]) * capacity
    restricted_flow = float(config["arm"]["reduced_capacity_factor"]) * capacity
    upstream_density = upstream_flow / float(fd["free_flow_speed_mps"])
    congested_density = float(fd["jam_density_vehicles_per_m"]) - (
        restricted_flow / float(fd["congestion_wave_speed_mps"])
    )
    shock_speed = (restricted_flow - upstream_flow) / (
        congested_density - upstream_density
    )
    arrival = float(config["arm"]["onset_seconds"]) + (
        float(reference["propagation_distance_m"]) / abs(shock_speed)
    )

    assert config["execution_policy"]["traffic_evolution"] == "SERVER_ONLY"
    assert config["claim_boundary"]["maximum_status"] == "DEVELOPMENT_COMPLETED"
    assert simulation["duration_seconds"] == 5400
    assert simulation["time_step_seconds"] == 0.5
    assert simulation["ctm_cell_width_m"] == 12.5
    assert config["arm"]["arm_id"] == "EVENT_RECOVERY"
    assert config["execution_budget"] == {
        "run_count": 1,
        "total_solver_steps": 10800,
        "ctm_cell_updates": 1296000,
    }
    assert np.isclose(arrival, reference["arrival_time_seconds"], atol=1e-9)
    assert reference["frozen_25m_absolute_error_seconds"] == 8.714285714


def test_common_output_interval_is_converted_to_a_time_step_stride() -> None:
    times = np.arange(0.0, 20.0 + 0.5, 0.5)
    step_count = times.size - 1
    summary, sampled = base_runner._common_summary(
        times=times,
        source_mass=np.full(step_count, 0.1),
        sink_mass=np.full(step_count, 0.1),
        total_storage=np.zeros(times.size),
        ledger_residual=np.zeros(times.size),
        hard_violation_count=0,
        source_request_mass_per_step=0.1,
        output_interval_seconds=10.0,
        tail_start_seconds=10,
        tail_end_seconds=20,
    )
    assert sampled["time_seconds"].tolist() == [0.0, 10.0, 20.0]
    assert summary["sampled_trajectory"]["time_seconds"] == [0.0, 10.0, 20.0]


def test_common_output_interval_must_be_an_integer_number_of_steps() -> None:
    times = np.arange(0.0, 3.0 + 0.3, 0.3)
    step_count = times.size - 1
    with pytest.raises(ValueError, match="integer multiple"):
        base_runner._common_summary(
            times=times,
            source_mass=np.full(step_count, 0.1),
            sink_mass=np.full(step_count, 0.1),
            total_storage=np.zeros(times.size),
            ledger_residual=np.zeros(times.size),
            hard_violation_count=0,
            source_request_mass_per_step=0.1,
            output_interval_seconds=1.0,
            tail_start_seconds=0,
            tail_end_seconds=3,
        )
