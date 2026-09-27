"""Zero-traffic contracts for the fixed MoST paired speed-degradation arm."""

from __future__ import annotations

from copy import deepcopy
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/sumo/run_t2_most_paired_speed_degradation_probe_v01.py"
SPEC = importlib.util.spec_from_file_location("t2_most_paired_speed_probe", SCRIPT)
assert SPEC and SPEC.loader
probe = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = probe
SPEC.loader.exec_module(probe)


def _pre_event_minutes() -> tuple[list[dict], list[dict]]:
    actual = [probe.base._new_minute(probe.base.BEGIN + i * 60) for i in range(120)]
    for minute in actual:
        minute["sampled_steps"] = probe.base.STEPS_PER_MINUTE
        for edge in probe.base.EDGE_LANES:
            minute["edges"][edge]["vehicle_lane_occupancy_percent_step_sum"] = 600.0
        for tls in probe.base.TLS_IDS:
            minute["signals"][tls]["phase_seconds_by_index"] = {"0": 60.0}
    archived = deepcopy(actual)
    for minute in archived:
        for edge in probe.base.EDGE_LANES:
            lane = minute["edges"][edge]
            lane["mean_vehicle_lane_occupancy_percent"] = (
                lane.pop("vehicle_lane_occupancy_percent_step_sum")
                / minute["sampled_steps"]
            )
    return actual, archived


def test_pre_event_parity_catches_changed_traffic_and_signal_state() -> None:
    actual, archived = _pre_event_minutes()
    probe._assert_pre_event_parity(actual, archived)
    actual[3]["edges"]["153641"]["actual_edge_entries"] += 1
    with pytest.raises(RuntimeError, match="153641.actual_edge_entries"):
        probe._assert_pre_event_parity(actual, archived)
    actual[3]["edges"]["153641"]["actual_edge_entries"] -= 1
    actual[3]["signals"]["146640"]["phase_seconds_by_index"]["0"] -= 0.25
    with pytest.raises(RuntimeError, match="signal phases"):
        probe._assert_pre_event_parity(actual, archived)


def test_pre_event_parity_allows_only_tiny_occupancy_roundoff() -> None:
    actual, archived = _pre_event_minutes()
    archived[2]["edges"]["152330#0"]["mean_vehicle_lane_occupancy_percent"] += 5e-10
    probe._assert_pre_event_parity(actual, archived)
    archived[2]["edges"]["152330#0"]["mean_vehicle_lane_occupancy_percent"] += 2e-9
    with pytest.raises(RuntimeError, match="occupancy"):
        probe._assert_pre_event_parity(actual, archived)


class FakeLane:
    def __init__(self) -> None:
        self.speeds = {probe.EVENT_LANE: 13.89, probe.OTHER_LANE: 13.89}
        self.allowed = {probe.EVENT_LANE: ("passenger",), probe.OTHER_LANE: ("passenger",)}
        self.disallowed = {probe.EVENT_LANE: ("pedestrian",), probe.OTHER_LANE: ("pedestrian",)}
        self.calls: list[tuple[str, float]] = []

    def getMaxSpeed(self, lane: str) -> float:
        return self.speeds[lane]

    def getAllowed(self, lane: str) -> tuple[str, ...]:
        return self.allowed[lane]

    def getDisallowed(self, lane: str) -> tuple[str, ...]:
        return self.disallowed[lane]

    def setMaxSpeed(self, lane: str, speed: float) -> None:
        self.calls.append((lane, speed))
        self.speeds[lane] = speed


def test_only_target_lane_speed_changes_and_permissions_are_read_back() -> None:
    lane = FakeLane()
    connection = SimpleNamespace(lane=lane)
    original = probe._lane_readback(connection)
    onset = probe._execute_boundary(connection, original, probe.EVENT_START)
    recovery = probe._execute_boundary(connection, original, probe.RECOVERY)
    assert lane.calls == [(probe.EVENT_LANE, 0.6945), (probe.EVENT_LANE, 13.89)]
    assert onset["after"][probe.EVENT_LANE]["max_speed_mps"] == 0.6945
    assert recovery["after"] == original
    lane.disallowed[probe.EVENT_LANE] = ("passenger",)
    with pytest.raises(RuntimeError, match="permissions changed"):
        probe._assert_lane_readback(connection, original, probe.BASELINE_SPEED)


def test_fixed_event_clock_and_paired_window_reductions() -> None:
    assert probe.EVENT_START_STEP == 28_800
    assert probe.RECOVERY_STEP == 32_400
    assert probe.RECOVERY_STEP - probe.EVENT_START_STEP == 3_600
    baseline = [probe.base._new_minute(probe.base.BEGIN + i * 60) for i in range(240)]
    for minute in baseline:
        minute["sampled_steps"] = probe.base.STEPS_PER_MINUTE
        for edge in probe.base.EDGE_LANES:
            minute["edges"][edge].pop("vehicle_lane_occupancy_percent_step_sum")
            minute["edges"][edge]["mean_vehicle_lane_occupancy_percent"] = 2.0
    event = deepcopy(baseline)
    for minute in event[120:135]:
        minute["edges"]["153641"]["halted_vehicle_seconds"] = 2.0
        minute["starting_teleport_events"] = 1
        minute["person_triggered_passenger_departures"] = 1
    comparisons = probe._paired_windows(event, baseline)
    assert comparisons[0]["event_minus_baseline"]["edges"]["153641"]["halted_vehicle_seconds"] == 30.0
    assert comparisons[0]["event_minus_baseline"]["starting_teleport_events"] == 15
    assert comparisons[0]["event_minus_baseline"]["person_triggered_passenger_departures"] == 15
    assert comparisons[1]["event_minus_baseline"]["edges"]["153641"]["halted_vehicle_seconds"] == 0


def test_error_log_counts_distinguish_warnings_from_errors(tmp_path: Path) -> None:
    log = tmp_path / "sumo.error.log"
    log.write_text("Warning: person is jammed\nError: missing route\n", encoding="utf-8")
    assert probe._error_log_counts(log) == {"lines": 2, "errors": 1, "warnings": 1}
