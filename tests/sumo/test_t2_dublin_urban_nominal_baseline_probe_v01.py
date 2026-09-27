"""Zero-traffic tests for the original-demand Dublin Urban baseline pilot."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/sumo/run_t2_dublin_urban_nominal_baseline_probe_v01.py"
spec = importlib.util.spec_from_file_location("t2_dublin_urban_nominal_probe_test", SCRIPT)
assert spec and spec.loader
probe = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = probe
spec.loader.exec_module(probe)


def _fake_source(directory: Path) -> None:
    directory.mkdir()
    (directory / "DCC_simulation.sumo.cfg").write_text(
        "<configuration>"
        '<input><net-file value="DCC.net.xml"/>'
        '<additional-files value="DCC_trafficlights.add.xml,vtypes.add.xml,DCC_routes.rou.xml,DCC_emitters.emi.xml,DCC_detectors.poi.xml"/></input>'
        '<time><begin value="0"/><end value="86400"/><step-length value="0.5"/></time>'
        '<output><device.rerouting.probability value="1"/>'
        '<device.rerouting.threads value="8"/></output>'
        "</configuration>", encoding="utf-8",
    )
    (directory / "DCC_routes.rou.xml").write_text(
        '<routes><route id="chain" edges="-128571079#1 -20848447#3 -20848447#0"/>'
        '<route id="other" edges="unrelated"/></routes>', encoding="utf-8",
    )
    (directory / "DCC_emitters.emi.xml").write_text(
        '<additional><vehicle id="a" route="chain" depart="25200"/>'
        '<vehicle id="b" route="other" depart="29000"/>'
        '<vehicle id="c" route="missing" depart="100"/>'
        '<vehicle id="d" route="other" depart="28800"/></additional>', encoding="utf-8",
    )
    for name in probe.SOURCE_FILES:
        path = directory / name
        if not path.exists():
            path.write_text("<additional/>", encoding="utf-8")


def test_stage_copies_only_original_nominal_inputs_and_keeps_source(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _fake_source(source)
    original = (source / "DCC_simulation.sumo.cfg").read_text(encoding="utf-8")
    output = tmp_path / "run"
    config = probe._stage_original(source, output)
    assert config == output / "DCC_simulation.sumo.cfg"
    assert {item.name for item in output.iterdir()} == set(probe.SOURCE_FILES)
    assert config.read_text(encoding="utf-8") == original
    assert (source / "DCC_simulation.sumo.cfg").read_text(encoding="utf-8") == original
    with pytest.raises(ValueError, match="inside the original source"):
        probe._stage_original(source, source / "run")


def test_source_plan_counts_distinguish_hourly_chain_from_total_demand(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _fake_source(source)
    counts = probe._count_plan(source)
    assert counts == {
        "original_route_definition_count": 2,
        "original_planned_vehicle_count": 4,
        "planned_vehicles_before_28800": 2,
        "chain_route_definition_count": 1,
        "planned_chain_vehicles_25200_28800": 1,
        "vehicles_without_defined_route": 1,
    }
    with pytest.raises(ValueError, match="original nominal route schedule"):
        probe._source_plan_counts(source)


class FakeConnection:
    def __init__(self) -> None:
        self.ids = {edge: set() for edge in probe.TRACKED_EDGES}
        self.departed: list[str] = []
        self.simulation = SimpleNamespace(
            getDepartedIDList=lambda: self.departed,
            getArrivedIDList=lambda: [],
            getStartingTeleportIDList=lambda: [],
            getEndingTeleportIDList=lambda: [],
            getCollidingVehiclesIDList=lambda: [],
            getEmergencyStoppingVehiclesIDList=lambda: [],
        )
        self.edge = SimpleNamespace(getLastStepVehicleIDs=lambda edge: self.ids[edge])
        self.lane = SimpleNamespace(
            getLastStepHaltingNumber=lambda lane: 1,
            getLastStepOccupancy=lambda lane: 20.0,
        )
        self.trafficlight = SimpleNamespace(
            getPhase=lambda tls: 0,
            getRedYellowGreenState=lambda tls: "GG",
        )


def test_actual_chain_entries_and_signal_minutes_are_sampled_without_sumo() -> None:
    connection = FakeConnection()
    minute = probe._new_minute(25_200)
    prior = {edge: set() for edge in probe.TRACKED_EDGES}
    phases = {tls: {} for tls in probe.TLS_IDS}
    connection.ids[probe.CHAIN[-1]] = {"a"}
    connection.departed = ["a"]
    probe._sample_step(connection, minute, prior, phases)
    connection.ids[probe.CHAIN[-1]] = set()
    connection.departed = []
    probe._sample_step(connection, minute, prior, phases)
    connection.ids[probe.CHAIN[-1]] = {"a"}
    probe._sample_step(connection, minute, prior, phases)
    assert minute["edges"][probe.CHAIN[-1]]["actual_edge_entries"] == 2
    assert minute["edges"][probe.CHAIN[-1]]["halted_vehicle_seconds"] == 3.0
    assert minute["edges"][probe.CHAIN[-1]]["vehicle_lane_occupancy_percent_step_sum"] == 60.0
    assert minute["signals"][probe.TLS_IDS[0]]["phase_seconds_by_index"] == {"0": 1.5}
    assert phases[probe.TLS_IDS[0]] == {"0": "GG"}
    for edge in probe.CHAIN:
        edge_row = minute["edges"][edge]
        edge_row["mean_vehicle_lane_occupancy_percent"] = (
            edge_row.pop("vehicle_lane_occupancy_percent_step_sum") / minute["sampled_steps"]
        )
    observation = probe._summarize_window([minute])
    assert observation["sampled_minutes"] == 1
    assert observation["edges"][probe.CHAIN[-1]]["actual_edge_entries"] == 2
    assert observation["edges"][probe.CHAIN[-1]]["mean_vehicle_lane_occupancy_percent"] == 20.0


def test_ordered_chain_requires_both_direct_signal_turns() -> None:
    progress: dict[str, int] = {}
    empty = {edge: set() for edge in probe.TRACKED_EDGES}
    first = {edge: set(ids) for edge, ids in empty.items()}
    first[probe.CHAIN[0]] = {"direct", "diverted", "teleported"}
    assert not probe._advance_ordered_chain(first, progress, set())
    second = {edge: set(ids) for edge, ids in empty.items()}
    second[probe.CHAIN[1]] = {"direct", "diverted", "teleported"}
    second[probe.DIVERSION_EDGES[0]] = {"diverted"}
    assert not probe._advance_ordered_chain(second, progress, {"teleported"})
    target = {edge: set(ids) for edge, ids in empty.items()}
    target[probe.CHAIN[2]] = {"direct", "diverted", "teleported", "target_only"}
    assert probe._advance_ordered_chain(target, progress, set()) == {"direct"}
    assert not progress


def test_command_is_bounded_seeded_and_does_not_change_routes_or_tls() -> None:
    command = probe._command(Path("/usr/bin/sumo"), Path("/run/DCC_simulation.sumo.cfg"))
    assert command[command.index("--begin") + 1] == "0"
    assert command[command.index("--end") + 1] == "28800"
    assert command[command.index("--step-length") + 1] == "0.5"
    assert command[command.index("--seed") + 1] == "42"
    assert probe.MAX_STEPS == 57_600
    assert "--ignore-route-errors" not in command
    assert "--device.rerouting.probability" not in command
    assert "--additional-files" not in command
