"""No-SUMO contract tests for the independent T2 offset probe."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/sumo/run_t2_fixed_time_offset_probe_v01.py"
SPEC = importlib.util.spec_from_file_location("t2_fixed_time_offset_probe_v01", SCRIPT)
assert SPEC and SPEC.loader
probe = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = probe
SPEC.loader.exec_module(probe)


def test_fixed_four_cell_design_does_not_read_campaign_outputs() -> None:
    design = probe._load_design()
    assert design["run_order"] == [list(row) for row in probe.RUN_ORDER]
    assert design["maximum_runs"] == 4
    assert design["maximum_steps_per_run"] == 9000
    assert design["evidence_role"] == "DEVELOPMENT_ONLY"


def test_frozen_nominal_route_and_both_tls_inputs_are_available_without_sumo() -> None:
    bundle = probe.demand_v05.generate_demand_route_bundle(
        "NOMINAL", 26082701,
        expected_contract_artifact_sha256=(
            probe.demand_v05.FROZEN_CONTRACT_ARTIFACT_SHA256
        ),
    )
    route = probe.route_xml_v05.render_route_xml_v05(bundle.artifact_bytes)
    assert route.vehicle_count == 1500
    assets = probe.toy_assets.original_two_corridor_asset_bytes()
    tls = assets["original_two_corridor.tll.xml"]
    for plan in ("OFFSET_0", "OFFSET_STAGGERED"):
        selected = probe.selected_program_tls_input_bytes(tls, plan)
        other = "OFFSET_STAGGERED" if plan == "OFFSET_0" else "OFFSET_0"
        assert selected.count(b"<tlLogic ") == 8
        assert selected.rfind(f'programID="{plan}"'.encode()) > selected.rfind(
            f'programID="{other}"'.encode()
        )


def test_compiled_network_selects_each_plan_after_netconvert(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The compiler may reorder TLS blocks, so its output must be selected again."""
    selected: list[str] = []

    def fake_netconvert(command: list[str], **_kwargs: object) -> SimpleNamespace:
        Path(command[command.index("--output-file") + 1]).write_bytes(b"native-network")
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    def select_compiled(raw: bytes, plan: str) -> bytes:
        assert raw == b"native-network"
        selected.append(plan)
        return f"selected-{plan}".encode()

    monkeypatch.setattr(probe.subprocess, "run", fake_netconvert)
    monkeypatch.setattr(probe, "selected_program_compiled_network_bytes", select_compiled)
    _, networks, _ = probe._prepare_inputs(tmp_path, Path("netconvert"))
    assert selected == ["OFFSET_0", "OFFSET_STAGGERED"]
    for plan, network in networks.items():
        assert network.read_bytes() == f"selected-{plan}".encode()


def test_finite_horizon_outcome_includes_pending_and_unfinished() -> None:
    planned = {"arrived": 300_000, "pending": 600_000, "active": 700_000}
    arrivals = {"arrived": 310_000}
    assert probe.planned_demand_finite_horizon_ms(planned, arrivals) == (
        10_000 + (4_500_000 - 600_000) + (4_500_000 - 700_000)
    )
    with pytest.raises(probe.ProbeError, match="unplanned"):
        probe.planned_demand_finite_horizon_ms(planned, {"unknown": 310_000})


class _Lane:
    def __init__(self) -> None:
        self.allowed = {name: ("passenger",) for name in probe.EVENT_LANES}
        self.disallowed = {name: () for name in probe.EVENT_LANES}
        self.speed = {name: 13.89 for name in probe.EVENT_LANES}
        self.calls: list[tuple[str, str]] = []

    def getAllowed(self, name: str) -> tuple[str, ...]:
        return self.allowed[name]

    def getDisallowed(self, name: str) -> tuple[str, ...]:
        return self.disallowed[name]

    def getMaxSpeed(self, name: str) -> float:
        return self.speed[name]

    def setDisallowed(self, name: str, classes: list[str]) -> None:
        self.calls.append(("setDisallowed", name))
        self.allowed[name] = ()
        self.disallowed[name] = tuple(classes)

    def setAllowed(self, name: str, classes: list[str]) -> None:
        self.calls.append(("setAllowed", name))
        self.allowed[name] = tuple(classes)
        self.disallowed[name] = ()

    def setMaxSpeed(self, name: str, speed: float) -> None:
        self.calls.append(("setMaxSpeed", name))
        self.speed[name] = speed


class _Vehicle:
    def __init__(self) -> None:
        self.updated: list[str] = []

    def getIDList(self) -> tuple[str, ...]:
        return ("veh_U_0000",)

    def updateBestLanes(self, vehicle_id: str) -> None:
        self.updated.append(vehicle_id)


def test_event_mutations_follow_frozen_partial_schedule_without_touching_second_lane() -> None:
    connection = SimpleNamespace(lane=_Lane(), vehicle=_Vehicle())
    baseline = probe._baseline(connection)
    no_event = probe._execute_boundary(connection, baseline, "NO_EVENT", 1500)
    assert no_event["lane_readback"]["u_c_1"]["max_speed_mps"] == 13.89
    assert connection.lane.calls == []

    for second in (1500, 2400, 2550, 2700, 3000):
        probe._execute_boundary(connection, baseline, "EVENT", second)
    assert connection.lane.calls == [
        ("setDisallowed", "u_c_1"),
        ("setMaxSpeed", "u_c_1"),
        ("setAllowed", "u_c_1"),
        ("setMaxSpeed", "u_c_1"),
        ("setMaxSpeed", "u_c_1"),
        ("setMaxSpeed", "u_c_1"),
    ]
    assert connection.vehicle.updated == ["veh_U_0000", "veh_U_0000"]
    assert connection.lane.speed["u_c_1"] == 13.89
    assert connection.lane.allowed["u_c_1"] == ("passenger",)
    assert connection.lane.allowed["u_c_0"] == ("passenger",)


def test_offset_readback_rejects_an_unselected_tls_program() -> None:
    expected = {name: probe._expected_state("OFFSET_STAGGERED", name) for name in probe.TLS_IDS}
    trafficlight = SimpleNamespace(
        getIDList=lambda: probe.TLS_IDS,
        getProgram=lambda name: expected[name]["program_id"],
        getPhase=lambda name: expected[name]["phase_index"],
        getRedYellowGreenState=lambda name: expected[name]["state"],
        getNextSwitch=lambda name: expected[name]["next_switch_ms"] / 1000,
    )
    connection = SimpleNamespace(
        simulation=SimpleNamespace(getTime=lambda: 0.0), trafficlight=trafficlight
    )
    assert probe._assert_tls_initial_state(connection, "OFFSET_STAGGERED") == expected
    with pytest.raises(probe.ProbeError, match="initial signal state differs"):
        probe._assert_tls_initial_state(connection, "OFFSET_0")


def test_four_cell_contrast_requires_complete_safe_grid() -> None:
    rows = [
        {"run_id": f"{arm}__{plan}", "status": "COMPLETED",
         "planned_demand_finite_horizon_system_time_lower_bound_sum_ms": metric}
        for (arm, plan), metric in zip(probe.RUN_ORDER, (100, 130, 80, 140), strict=True)
    ]
    assert probe.four_cell_contrasts(rows)["offset_by_event_interaction_ms"] == 30
    assert probe.four_cell_contrasts(rows[:-1])["status"] == (
        "NOT_ESTIMABLE_INCOMPLETE_FOUR_CELL_GRID"
    )
    rows[1]["status"] = "SAFETY_OR_TELEPORT_VIOLATION_RETAINED"
    assert probe.four_cell_contrasts(rows)["status"] == (
        "NOT_ESTIMABLE_SAFETY_OR_TELEPORT_VIOLATION"
    )


def test_native_safety_requires_all_three_integer_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    xml = (
        '<statistics><safety collisions="0" emergencyStops="1" '
        'emergencyBraking="0"/></statistics>'
    )
    monkeypatch.setattr(probe.ET, "parse", lambda _path: ET.ElementTree(ET.fromstring(xml)))
    assert probe._native_safety(Path("unused")) == {
        "collisions": 0, "emergencyStops": 1, "emergencyBraking": 0
    }
    xml = '<statistics><safety collisions="0"/></statistics>'
    with pytest.raises(probe.ProbeError, match="emergencyStops"):
        probe._native_safety(Path("unused"))


def test_sumo_command_keeps_4500_second_bound_and_native_outputs() -> None:
    command = probe._sumo_command(
        Path("/sumo/bin/sumo"), Path("/study/net.xml"), Path("/study/route.xml"),
        Path("/study/NO_EVENT__OFFSET_0"),
    )
    assert command[command.index("--step-length") + 1] == "0.5"
    assert command[command.index("--end") + 1] == "4500"
    assert command[command.index("--time-to-teleport") + 1] == "-1"
    assert "--tripinfo-output" in command
    assert "--statistic-output" in command
    assert "--summary-output" in command
