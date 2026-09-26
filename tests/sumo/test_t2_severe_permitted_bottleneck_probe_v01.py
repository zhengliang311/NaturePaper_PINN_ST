"""Pure checks for the two-arm T2 severe permitted-route development probe."""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/sumo/run_t2_severe_permitted_bottleneck_probe_v01.py"
SPEC = importlib.util.spec_from_file_location("t2_severe_permitted_bottleneck_probe_v01", SCRIPT)
assert SPEC and SPEC.loader
probe = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = probe
SPEC.loader.exec_module(probe)


class FakeLane:
    def __init__(self) -> None:
        self.speed = {"u_c_0": 13.89, "u_c_1": 13.89}
        self.allowed = {"u_c_0": ("passenger",), "u_c_1": ("passenger",)}
        self.disallowed = {"u_c_0": (), "u_c_1": ()}
        self.mutations: list[tuple[str, float]] = []
        self.occupancy = {lane_id: 0.2 for lane_id in probe.WINDOW_LANES}
        self.halting = {lane_id: 2 for lane_id in probe.WINDOW_LANES}

    def getAllowed(self, lane_id: str) -> tuple[str, ...]:
        return self.allowed[lane_id]

    def getDisallowed(self, lane_id: str) -> tuple[str, ...]:
        return self.disallowed[lane_id]

    def getMaxSpeed(self, lane_id: str) -> float:
        return self.speed[lane_id]

    def setMaxSpeed(self, lane_id: str, speed: float) -> None:
        self.mutations.append((lane_id, speed))
        self.speed[lane_id] = speed

    def getLastStepOccupancy(self, lane_id: str) -> float:
        return self.occupancy[lane_id]

    def getLastStepHaltingNumber(self, lane_id: str) -> int:
        return self.halting[lane_id]


def test_fixed_two_arm_design_and_server_only_command() -> None:
    design = probe._load_design()
    assert design["run_order"] == [["NO_EVENT", "OFFSET_0"], ["EVENT", "OFFSET_0"]]
    assert design["maximum_total_steps"] == 18000
    assert design["demand_seed"] == 26082701
    assert design["event"]["event_max_speed_mps"] == 0.6945
    assert design["event_window_lane_ids"] == list(probe.WINDOW_LANES)
    command = probe.base._sumo_command(Path("sumo"), Path("net"), Path("routes"), Path("run"))
    assert command[command.index("--end") + 1] == "4500"
    assert command[command.index("--step-length") + 1] == "0.5"
    assert command[command.index("--ignore-route-errors") + 1] == "false"
    assert command[command.index("--time-to-teleport") + 1] == "-1"
    with pytest.raises(probe.ProbeError, match="server-only"):
        probe.run_probe(argparse.Namespace(
            server_execution_ack="WRONG", sumo_home=Path("unused"), output_dir=Path("unused")
        ))


def test_event_only_changes_target_speed_and_restores_permissions() -> None:
    connection = SimpleNamespace(lane=FakeLane())
    baseline = probe.speed_probe._initial_lanes(connection)
    first = probe._execute_boundary(connection, baseline, "EVENT", probe.START_MS)
    assert first["after_lane_readback"]["u_c_1"]["max_speed_mps"] == 0.6945
    assert first["after_lane_readback"]["u_c_1"]["allowed"] == ["passenger"]
    second = probe._execute_boundary(connection, baseline, "EVENT", probe.RECOVERY_MS)
    assert second["after_lane_readback"] == baseline
    assert connection.lane.mutations == [("u_c_1", 0.6945), ("u_c_1", 13.89)]

    control = SimpleNamespace(lane=FakeLane())
    control_baseline = probe.speed_probe._initial_lanes(control)
    for boundary in (probe.START_MS, probe.RECOVERY_MS):
        row = probe._execute_boundary(control, control_baseline, "NO_EVENT", boundary)
        assert row["before_lane_readback"] == row["after_lane_readback"] == control_baseline
    assert control.lane.mutations == []


def test_permission_drift_stops_before_event_mutation() -> None:
    connection = SimpleNamespace(lane=FakeLane())
    baseline = probe.speed_probe._initial_lanes(connection)
    connection.lane.allowed["u_c_1"] = ()
    with pytest.raises(probe.ProbeError, match="u_c_1"):
        probe._execute_boundary(connection, baseline, "EVENT", probe.START_MS)
    assert connection.lane.mutations == []


def test_event_window_separates_in_network_halts_from_source_pending() -> None:
    connection = SimpleNamespace(lane=FakeLane())
    window = probe._new_window_record()
    departures = [probe.START_MS, probe.START_MS + 500, probe.START_MS + 1000]
    probe._sample_window(
        connection, window, after_ms=probe.START_MS + 500,
        planned_departures_sorted=departures, departed_count=1,
    )
    probe._sample_window(
        connection, window, after_ms=probe.START_MS + 1000,
        planned_departures_sorted=departures, departed_count=1,
    )
    assert window["sampled_steps"] == 2
    assert window["maximum_due_not_departed_vehicles"] == 1
    assert window["due_not_departed_vehicle_seconds"] == 0.5
    assert window["lanes"]["u_w_1"]["halted_vehicle_seconds"] == 2.0
    assert window["lanes"]["u_w_1"]["maximum_occupancy_raw"] == 0.2
    assert window["lanes"]["u_w_1"]["occupancy_raw_step_sum"] == 0.4


def test_first_arm_failure_stops_event_run(monkeypatch: pytest.MonkeyPatch) -> None:
    attempted: list[str] = []

    def fake_case(**kwargs: object) -> dict[str, str]:
        attempted.append(str(kwargs["arm"]))
        return {"run_id": "NO_EVENT__OFFSET_0", "status": "SAFETY_OR_TELEPORT_VIOLATION_RETAINED"}

    monkeypatch.setattr(probe, "_run_case", fake_case)
    rows: list[dict[str, str]] = []
    with pytest.raises(probe.ProbeError, match="canary failed"):
        probe._run_two_arms(
            traci=None, binary=Path("sumo"), network=Path("net"), route_file=Path("routes"),
            planned={}, output=Path("unused"), results=rows,
        )
    assert attempted == ["NO_EVENT"]
    assert len(rows) == 1


def test_contrast_needs_two_completed_safe_arms() -> None:
    rows = []
    for arm, system_ms, halted_seconds in (("NO_EVENT", 100, 2.0), ("EVENT", 130, 7.0)):
        window = probe._new_window_record()
        window["sampled_steps"] = 1800
        window["due_not_departed_vehicle_seconds"] = halted_seconds
        for lane in probe.WINDOW_LANES:
            window["lanes"][lane]["halted_vehicle_seconds"] = halted_seconds
            window["lanes"][lane]["occupancy_raw_step_sum"] = halted_seconds * 2
        rows.append({
            "run_id": f"{arm}__OFFSET_0", "status": "COMPLETED",
            "planned_demand_finite_horizon_system_time_lower_bound_sum_ms": system_ms,
            "pending_vehicle_count": 0, "unfinished_active_vehicle_count": 0,
            "event_window_1500_2400": window,
        })
    contrast = probe.two_arm_contrast(rows)
    assert contrast["event_minus_no_event_planned_demand_system_time_ms"] == 30
    assert contrast["event_minus_no_event_event_window_lane_metrics"]["u_w_1"]["halted_vehicle_seconds"] == 5.0
    assert contrast["event_minus_no_event_due_not_departed_vehicle_seconds"] == 5.0
    assert contrast["finite_horizon_censoring_by_arm"] == {"NO_EVENT": False, "EVENT": False}
    rows[1]["unfinished_active_vehicle_count"] = 1
    censored = probe.two_arm_contrast(rows)
    assert censored["event_minus_no_event_planned_demand_system_time_ms"] is None
    assert censored["finite_horizon_system_time_lower_bound_sum_ms_by_arm"] == {
        "NO_EVENT": 100, "EVENT": 130,
    }
    rows[1]["unfinished_active_vehicle_count"] = 0
    assert probe.two_arm_contrast(rows[:-1])["status"].startswith("NOT_ESTIMABLE")
    rows[1]["status"] = "SAFETY_OR_TELEPORT_VIOLATION_RETAINED"
    assert probe.two_arm_contrast(rows)["status"].startswith("NOT_ESTIMABLE")
