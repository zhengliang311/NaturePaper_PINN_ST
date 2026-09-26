"""Zero-traffic checks for the five-step T2 speed-reduction microprobe."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/sumo/run_t2_speed_reduction_route_microprobe_v01.py"
SPEC = importlib.util.spec_from_file_location("t2_speed_reduction_route_microprobe_v01", SCRIPT)
assert SPEC and SPEC.loader
probe = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = probe
SPEC.loader.exec_module(probe)


def test_fixed_design_and_handwritten_single_vehicle_route() -> None:
    design = probe._design()
    assert design["run_order"] == ["NO_EVENT", "EVENT"]
    assert design["maximum_steps_per_run"] == 5
    assert "seed" not in design
    root = ET.fromstring(probe._route_bytes())
    vehicles = root.findall("vehicle")
    assert len(vehicles) == 1
    assert vehicles[0].get("depart") == "1501.5"
    assert root.find("route").get("edges") == "u_w u_c u_e"


def test_netconvert_output_is_selected_after_compilation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_run(command: list[str], **_kwargs: object) -> SimpleNamespace:
        Path(command[command.index("--output-file") + 1]).write_bytes(b"native-network")
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    def select(raw: bytes, plan: str) -> bytes:
        assert (raw, plan) == (b"native-network", "OFFSET_0")
        return b"selected-network"

    monkeypatch.setattr(probe.subprocess, "run", fake_run)
    monkeypatch.setattr(probe, "selected_program_compiled_network_bytes", select)
    network, route = probe._inputs(tmp_path, Path("netconvert"))
    assert network.read_bytes() == b"selected-network"
    assert route.read_bytes() == probe._route_bytes()


def test_command_limits_to_five_steps_and_rejects_route_errors(tmp_path: Path) -> None:
    command = probe._command(Path("sumo"), Path("network"), Path("route"), tmp_path)
    assert command[command.index("--begin") + 1] == "1499.5"
    assert command[command.index("--end") + 1] == "1502.0"
    assert command[command.index("--step-length") + 1] == "0.5"
    assert command[command.index("--ignore-route-errors") + 1] == "false"
    assert "--seed" not in command


class FakeConnection:
    def __init__(self, depart: bool = True, route: tuple[str, ...] = probe.EDGES) -> None:
        self.time = 1499.5
        self.speed = 13.89
        self.depart = depart
        self.route = route
        self.mutations: list[tuple[float, str, float]] = []
        self.lane = SimpleNamespace(
            getAllowed=lambda _lane: ("passenger",),
            getDisallowed=lambda _lane: (),
            getMaxSpeed=lambda _lane: self.speed,
            setMaxSpeed=self.set_speed,
        )
        self.simulation = SimpleNamespace(
            getTime=lambda: self.time,
            getDepartedIDList=lambda: (probe.VEHICLE,) if self.depart and self.time == 1502.0 else (),
        )
        self.vehicle = SimpleNamespace(
            getIDList=lambda: (probe.VEHICLE,) if self.depart and self.time >= 1502.0 else (),
            getRoute=lambda _vehicle: self.route,
        )

    def set_speed(self, lane: str, speed: float) -> None:
        self.mutations.append((self.time, lane, speed))
        self.speed = speed

    def simulationStep(self) -> None:
        self.time += 0.5

    def close(self) -> None:
        pass


def test_event_only_reduces_speed_at_1500_and_keeps_route(tmp_path: Path) -> None:
    connections = {arm: FakeConnection() for arm in ("NO_EVENT", "EVENT")}
    traci = SimpleNamespace(
        start=lambda *_args, **_kwargs: None,
        getConnection=lambda arm: connections[arm],
    )
    for arm in connections:
        result = probe._run_arm(traci, Path("sumo"), Path("network"), Path("route"), tmp_path, arm)
        assert result["departure"]["route_edges"] == list(probe.EDGES)
        assert result["departure"]["observed_at_seconds"] == 1502.0
        assert result["steps"] == 5
    assert connections["NO_EVENT"].mutations == []
    assert connections["EVENT"].mutations == [(1500.0, "u_c_1", 6.945)]


def test_missing_or_rerouted_vehicle_stops(tmp_path: Path) -> None:
    for index, connection in enumerate((FakeConnection(depart=False), FakeConnection(route=("u_w", "u_e")))):
        traci = SimpleNamespace(start=lambda *_args, **_kwargs: None,
                                getConnection=lambda _arm: connection)
        case_dir = tmp_path / f"case_{index}"
        case_dir.mkdir()
        with pytest.raises(probe.MicroprobeError, match="inserted|route"):
            probe._run_arm(traci, Path("sumo"), Path("network"), Path("route"),
                           case_dir, "EVENT")


def test_lane_readback_rejects_wrong_speed_or_passenger_permission() -> None:
    connection = FakeConnection()
    with pytest.raises(probe.MicroprobeError, match="speed or passenger"):
        probe._lane_readback(connection, 6.945, ("passenger",), ())
    connection.lane.getAllowed = lambda _lane: ()
    with pytest.raises(probe.MicroprobeError, match="speed or passenger"):
        probe._lane_readback(connection, 13.89, ("passenger",), ())
