"""Zero-traffic checks of the LuST original-demand baseline probe."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/sumo/run_t2_lust_nominal_baseline_probe_v01.py"
spec = importlib.util.spec_from_file_location("lust_nominal_probe_test", SCRIPT)
assert spec and spec.loader
probe = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = probe
spec.loader.exec_module(probe)


def _source(directory: Path) -> None:
    directory.mkdir()
    (directory / "due.actuated.sumocfg").write_text(
        "<configuration><input>"
        '<net-file value="lust.net.xml"/>'
        f'<route-files value="{probe.EXPECTED_ROUTES}"/>'
        f'<additional-files value="{probe.EXPECTED_ADDITIONAL}"/>'
        '</input><time><begin value="0"/><step-length value="1"/></time>'
        '<processing><ignore-junction-blocker value="20"/><time-to-teleport value="600"/>'
        '<max-depart-delay value="600"/></processing></configuration>',
        encoding="utf-8",
    )
    edges = "".join(
        f'<edge id="{edge}"><lane id="{edge}_0"/><lane id="{edge}_1"/></edge>'
        for edge in probe.CHAIN
    )
    signals = "".join(
        f'<junction id="{tls}" type="traffic_light"/><tlLogic id="{tls}" type="actuated"/>'
        for tls in probe.TLS_IDS
    )
    connections = "".join(
        f'<connection from="{probe.CHAIN[i]}" to="{probe.CHAIN[i + 1]}" tl="{probe.TLS_IDS[i]}"/>'
        for i in range(2)
    )
    (directory / "lust.net.xml").write_text(
        f"<net>{edges}{signals}{connections}</net>", encoding="utf-8"
    )
    for name in probe.SOURCE_FILES:
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if name in probe.ROUTE_FILES:
            path.write_text(
                '<routes><vehicle id="x" depart="28800"><route edges="'
                + " ".join(probe.CHAIN) + '"/></vehicle></routes>', encoding="utf-8"
            )
        elif not path.exists():
            path.write_text("<additional/>", encoding="utf-8")


def test_original_source_configuration_and_chain_are_checked_before_run(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _source(source)
    with pytest.raises(ValueError, match="source screen"):
        probe._check_source(source)  # Valid topology, but fixture is not the full original demand.
    net = source / "lust.net.xml"
    net.write_text(net.read_text(encoding="utf-8").replace('type="actuated"',
                                                               'type="static"', 1), encoding="utf-8")
    with pytest.raises(ValueError, match="two actuated signals"):
        probe._check_source(source)


def test_stage_preserves_all_relative_inputs_and_the_original(tmp_path: Path,
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source"
    _source(source)
    monkeypatch.setattr(probe, "_check_source", lambda _: {"scheduled_local_vehicles": 3})
    original = (source / "due.actuated.sumocfg").read_bytes()
    output = tmp_path / "run"
    config, plan = probe._stage_source(source, output)
    assert config == output / "due.actuated.sumocfg"
    assert plan == {"scheduled_local_vehicles": 3}
    assert {str(p.relative_to(output)).replace("\\", "/") for p in output.rglob("*") if p.is_file()} == set(probe.SOURCE_FILES)
    assert config.read_bytes() == original == (source / "due.actuated.sumocfg").read_bytes()
    with pytest.raises(ValueError, match="outside the original"):
        probe._stage_source(source, source / "run")


class FakeConnection:
    def __init__(self) -> None:
        self.ids = {edge: set() for edge in probe.TRACKED_EDGES}
        self.teleports: list[str] = []
        self.simulation = SimpleNamespace(
            getDepartedIDList=lambda: [], getArrivedIDList=lambda: [],
            getStartingTeleportIDList=lambda: self.teleports,
            getEndingTeleportIDList=lambda: [],
            getCollidingVehiclesIDList=lambda: [],
            getEmergencyStoppingVehiclesIDList=lambda: [],
        )
        self.edge = SimpleNamespace(getLastStepVehicleIDs=lambda edge: self.ids[edge])
        self.lane = SimpleNamespace(getLastStepHaltingNumber=lambda lane: 1)
        self.trafficlight = SimpleNamespace(getPhase=lambda tls: 2)


def test_ordered_chain_excludes_diversion_teleport_and_target_only() -> None:
    connection = FakeConnection()
    minute = probe._minute(probe.OBSERVE_START)
    prior = {edge: set() for edge in probe.TRACKED_EDGES}
    progress: dict[str, int] = {}
    connection.ids[probe.CHAIN[0]] = {"direct", "diverted", "teleported"}
    probe._sample(connection, minute, prior, progress)
    connection.ids[probe.CHAIN[0]] = set()
    connection.ids[probe.CHAIN[1]] = {"direct", "diverted", "teleported"}
    connection.ids[probe.DIVERSION_EDGES[0]] = {"diverted"}
    connection.teleports = ["teleported"]
    probe._sample(connection, minute, prior, progress)
    connection.ids[probe.CHAIN[1]] = set()
    connection.ids[probe.DIVERSION_EDGES[0]] = set()
    connection.ids[probe.CHAIN[2]] = {"direct", "diverted", "teleported", "target_only"}
    connection.teleports = []
    target, ordered = probe._sample(connection, minute, prior, progress)
    assert target == {"direct", "diverted", "teleported", "target_only"}
    assert ordered == {"direct"}
    assert minute["ordered_chain_target_entries"] == 1
    assert minute["edges"][probe.CHAIN[2]]["entries"] == 4
    assert minute["signals"][probe.TLS_IDS[0]] == {"2": 3}


def test_hourly_metrics_and_bounded_command() -> None:
    minutes = [probe._minute(i * 60) for i in range(probe.END // 60)]
    row = minutes[probe.OBSERVE_START // 60]
    row["departures"] = 7
    row["edges"][probe.CHAIN[-1]]["entries"] = 4
    row["edges"][probe.CHAIN[-1]]["halted_vehicle_seconds"] = 3
    row["signals"][probe.TLS_IDS[0]]["2"] = 60
    window = probe._window(minutes)
    assert window["departures"] == 7
    assert window["edges"][probe.CHAIN[-1]]["entries"] == 4
    assert window["signals"][probe.TLS_IDS[0]] == {"2": 60}
    command = probe._command(Path("/usr/bin/sumo"), Path("/run/due.actuated.sumocfg"))
    assert command[command.index("--end") + 1] == "32400"
    assert command[command.index("--seed") + 1] == "42"
    assert "--ignore-route-errors" not in command
    assert "--additional-files" not in command


def test_safety_log_must_exist_and_local_run_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="was not produced"):
        probe._log_counts(tmp_path / "missing.log")
    log = tmp_path / "sumo.error.log"
    log.write_text(
        "Warning: No connection to next edge.\n"
        "Warning: Vehicle 'v' performs emergency braking.\n"
        "Error: bad route.\n", encoding="utf-8"
    )
    counts = probe._log_counts(log)
    assert counts == {"warnings": 2, "errors": 1, "no_connection_lines": 1,
                      "emergency_braking_lines": 1}
    assert probe._baseline_status(0, counts, 1) == "DEVELOPMENT_BASELINE_NO_CONNECTION_RETAINED"
    counts["no_connection_lines"] = 0
    assert probe._baseline_status(0, counts, 1) == "DEVELOPMENT_BASELINE_EMERGENCY_BRAKING_WARNING_RETAINED"
    assert probe._baseline_status(1, counts, 1) == "DEVELOPMENT_BASELINE_SAFETY_EVENT_RETAINED"
    with pytest.raises(ValueError, match="server-only"):
        probe.run_probe(SimpleNamespace(server_execution_ack=probe.SERVER_ACK))
