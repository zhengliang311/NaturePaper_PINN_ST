"""Zero-traffic contract checks for the distinct T2 speed-reduction pilot."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/sumo/run_t2_fixed_time_speed_reduction_probe_v01.py"
SPEC = importlib.util.spec_from_file_location("t2_fixed_time_speed_reduction_probe_v01", SCRIPT)
assert SPEC and SPEC.loader
probe = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = probe
SPEC.loader.exec_module(probe)


def test_design_is_independent_four_cell_full_horizon_and_exposed_seed() -> None:
    design = probe._load_design()
    assert design["evidence_role"] == "DEVELOPMENT_ONLY"
    assert design["demand_profile"] == "NOMINAL"
    assert design["demand_seed"] == 26082701
    assert design["behaviour"] == "B0"
    assert design["run_order"] == [list(row) for row in probe.RUN_ORDER]
    assert design["maximum_steps_per_run"] == 9000
    assert design["maximum_total_steps"] == 36000
    assert design["event"]["start_seconds"] == 1500
    assert design["event"]["recovery_seconds"] == 2400
    assert probe.CONFIG_PATH != probe.base.CONFIG_PATH


class FakeLane:
    def __init__(self) -> None:
        self.speed = {"u_c_0": 13.89, "u_c_1": 13.89}
        self.allowed = {"u_c_0": ("passenger",), "u_c_1": ("passenger",)}
        self.disallowed = {"u_c_0": (), "u_c_1": ()}
        self.mutations: list[tuple[str, float]] = []

    def getAllowed(self, lane: str) -> tuple[str, ...]:
        return self.allowed[lane]

    def getDisallowed(self, lane: str) -> tuple[str, ...]:
        return self.disallowed[lane]

    def getMaxSpeed(self, lane: str) -> float:
        return self.speed[lane]

    def setMaxSpeed(self, lane: str, speed: float) -> None:
        self.mutations.append((lane, speed))
        self.speed[lane] = speed


def test_event_changes_only_u_c_1_speed_then_restores_it() -> None:
    event = SimpleNamespace(lane=FakeLane())
    baseline = probe._initial_lanes(event)
    first = probe._execute_boundary(event, baseline, "EVENT", probe.START_MS)
    assert first["after_lane_readback"]["u_c_1"]["max_speed_mps"] == 6.945
    assert first["after_lane_readback"]["u_c_1"]["allowed"] == ["passenger"]
    second = probe._execute_boundary(event, baseline, "EVENT", probe.RECOVERY_MS)
    assert second["before_lane_readback"]["u_c_1"]["max_speed_mps"] == 6.945
    assert second["after_lane_readback"]["u_c_1"]["max_speed_mps"] == 13.89
    assert event.lane.mutations == [("u_c_1", 6.945), ("u_c_1", 13.89)]
    assert event.lane.speed["u_c_0"] == 13.89
    assert event.lane.allowed["u_c_1"] == ("passenger",)


def test_no_event_keeps_both_lanes_at_both_boundaries() -> None:
    control = SimpleNamespace(lane=FakeLane())
    baseline = probe._initial_lanes(control)
    for second in (probe.START_MS, probe.RECOVERY_MS):
        row = probe._execute_boundary(control, baseline, "NO_EVENT", second)
        assert row["before_lane_readback"] == row["after_lane_readback"] == baseline
    assert control.lane.mutations == []


def test_permissions_or_other_lane_drift_stops_pilot() -> None:
    connection = SimpleNamespace(lane=FakeLane())
    baseline = probe._initial_lanes(connection)
    connection.lane.allowed["u_c_1"] = ()
    with pytest.raises(probe.ProbeError, match="permissions"):
        probe._execute_boundary(connection, baseline, "EVENT", probe.START_MS)
    connection.lane.allowed["u_c_1"] = ("passenger",)
    connection.lane.speed["u_c_0"] = 10.0
    with pytest.raises(probe.ProbeError, match="u_c_0"):
        probe._execute_boundary(connection, baseline, "EVENT", probe.START_MS)
    assert connection.lane.mutations == []


def test_canary_failure_stops_remaining_cells(monkeypatch: pytest.MonkeyPatch) -> None:
    attempted: list[str] = []

    def fake_case(**kwargs: object) -> dict[str, str]:
        run_id = f"{kwargs['arm']}__{kwargs['signal_plan']}"
        attempted.append(run_id)
        return {"run_id": run_id, "status": "SAFETY_OR_TELEPORT_VIOLATION_RETAINED"}

    monkeypatch.setattr(probe, "_run_case", fake_case)
    results: list[dict[str, str]] = []
    with pytest.raises(probe.ProbeError, match="canary failed"):
        probe._run_four_cells(
            traci=None, binary=Path("sumo"),
            networks={"OFFSET_0": Path("net0"), "OFFSET_STAGGERED": Path("net1")},
            route_file=Path("routes"), planned={}, output=Path("unused"), results=results,
        )
    assert attempted == ["NO_EVENT__OFFSET_0"]
    assert len(results) == 1


def test_descriptive_interaction_requires_four_completed_safe_cells() -> None:
    rows = [
        {"run_id": f"{arm}__{plan}", "status": "COMPLETED",
         "planned_demand_finite_horizon_system_time_lower_bound_sum_ms": metric}
        for (arm, plan), metric in zip(probe.RUN_ORDER, (100, 130, 80, 140), strict=True)
    ]
    contrast = probe.base.four_cell_contrasts(rows)
    assert contrast["status"] == "DEVELOPMENT_DESCRIPTIVE_ONLY"
    assert contrast["offset_by_event_interaction_ms"] == 30
    assert probe.base.four_cell_contrasts(rows[:-1])["status"].startswith("NOT_ESTIMABLE")
    rows[1]["status"] = "SAFETY_OR_TELEPORT_VIOLATION_RETAINED"
    assert probe.base.four_cell_contrasts(rows)["status"].startswith("NOT_ESTIMABLE")


def test_inherited_sumo_command_retains_full_horizon_and_safety_outputs() -> None:
    command = probe.base._sumo_command(Path("sumo"), Path("net"), Path("route"), Path("unused"))
    assert command[command.index("--seed") + 1] == "26082701"
    assert command[command.index("--end") + 1] == "4500"
    assert command[command.index("--step-length") + 1] == "0.5"
    assert command[command.index("--ignore-route-errors") + 1] == "false"
    assert command[command.index("--time-to-teleport") + 1] == "-1"
    assert "--statistic-output" in command
