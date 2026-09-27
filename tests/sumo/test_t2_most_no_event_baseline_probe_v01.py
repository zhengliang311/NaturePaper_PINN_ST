"""Zero-traffic contract tests for the MoST baseline telemetry probe."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import xml.etree.ElementTree as ET

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/sumo/run_t2_most_no_event_baseline_probe_v01.py"
SPEC = importlib.util.spec_from_file_location("t2_most_baseline_probe", SCRIPT)
assert SPEC and SPEC.loader
probe = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = probe
SPEC.loader.exec_module(probe)


def test_source_copy_changes_output_only_and_keeps_original(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "in/route").mkdir(parents=True)
    (source / "in/route/most.pedestrian.rou.xml").write_text(
        "<routes/>", encoding="utf-8"
    )
    original = (
        "<configuration>"
        '<input><net-file value="in/most.net.xml"/></input>'
        '<output><output-prefix value="most."/></output>'
        '<time><begin value="14400"/><step-length value=".25"/>'
        '<end value="50400"/></time>'
        '<processing><time-to-teleport value="120"/></processing>'
        '<routing><device.rerouting.probability value="1"/></routing>'
        '<random_number><seed value="42"/></random_number>'
        "</configuration>"
    )
    (source / "most.sumocfg").write_text(original, encoding="utf-8")
    output = tmp_path / "run"
    derived = probe._stage_scenario(source, output)
    source_tree = ET.parse(source / "most.sumocfg").getroot()
    derived_tree = ET.parse(derived).getroot()
    for section in ("input", "time", "processing", "routing", "random_number"):
        assert ET.tostring(derived_tree.find(section)) == ET.tostring(source_tree.find(section))
    assert derived_tree.find("./output/output-prefix") is None
    assert (source / "most.sumocfg").read_text(encoding="utf-8") == original
    assert (output / "in/route/most.pedestrian.rou.xml").exists()
    with pytest.raises(ValueError, match="inside the scenario source"):
        probe._stage_scenario(source, source / "accidental-output")


def test_fixed_short_command_preserves_routing_and_tls_configuration() -> None:
    command = probe._command(Path("/sumo/bin/sumo"), Path("/run/probe.sumocfg"))
    assert command[command.index("--begin") + 1] == "14400"
    assert command[command.index("--end") + 1] == "28800"
    assert command[command.index("--step-length") + 1] == "0.25"
    assert probe.MAX_STEPS == 57_600
    assert probe.MAX_STEPS * probe.STEP == probe.END - probe.BEGIN
    assert "--device.rerouting.probability" not in command
    assert "--time-to-teleport" not in command
    assert "--collision.action" not in command


def test_triggered_vehicle_classification_uses_route_declaration(tmp_path: Path) -> None:
    route_file = tmp_path / "pedestrian.xml"
    route_file.write_text(
        "<routes>"
        '<vehicle id="a_tr" type="passenger" depart="triggered"><route edges="x"/></vehicle>'
        '<person id="a" depart="21600"><ride lines="a_tr"/></person>'
        '<vehicle id="b_tr" type="bicycle" depart="triggered"><route edges="y"/></vehicle>'
        '<vehicle id="c" type="passenger" depart="21600"><route edges="z"/></vehicle>'
        "</routes>",
        encoding="utf-8",
    )
    assert probe._triggered_vehicle_classes(route_file) == {
        "a_tr": "passenger", "b_tr": "bicycle"
    }


class FakeConnection:
    def __init__(self) -> None:
        self.ids = {edge: set() for edge in probe.EDGE_LANES}
        self.departed: list[str] = []
        self.arrived: list[str] = []
        self.phase = {"146640": 0, "137525": 1}
        self.simulation = SimpleNamespace(
            getDepartedIDList=lambda: self.departed,
            getArrivedIDList=lambda: self.arrived,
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
            getPhase=lambda tls: self.phase[tls],
            getRedYellowGreenState=lambda tls: "GG",
        )


def test_minute_telemetry_counts_actual_entries_without_junction_claim() -> None:
    connection = FakeConnection()
    minute = probe._new_minute(21_600)
    prior = {edge: set() for edge in probe.EDGE_LANES}
    states = {tls: {} for tls in probe.TLS_IDS}
    connection.ids["152330#0"] = {"a_tr"}
    connection.departed = ["a_tr"]
    probe._sample_step(connection, minute, prior, {"a_tr": "passenger"}, states)
    connection.ids["152330#0"] = set()
    connection.departed = []
    probe._sample_step(connection, minute, prior, {"a_tr": "passenger"}, states)
    connection.ids["152330#0"] = {"a_tr"}
    probe._sample_step(connection, minute, prior, {"a_tr": "passenger"}, states)
    assert minute["edges"]["152330#0"]["actual_edge_entries"] == 2
    assert minute["edges"]["153641"]["actual_edge_entries"] == 0
    assert minute["edges"]["152330#0"]["halted_vehicle_seconds"] == 1.5
    assert minute["person_triggered_passenger_departures"] == 1
    assert minute["signals"]["146640"]["phase_seconds_by_index"] == {"0": 0.75}
    assert states["146640"] == {"0": "GG"}
    summary = probe._summarize([minute])
    assert summary["edges"]["152330#0"]["actual_edge_entries"] == 2
    assert summary["edges"]["152330#0"]["mean_vehicle_lane_occupancy_percent"] == 20.0
