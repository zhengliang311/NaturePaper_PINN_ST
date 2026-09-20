from __future__ import annotations

import argparse
import ast
import contextlib
import importlib.util
import json
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as baseline
from cascade_pinn.sumo import event_propagation_witness_context_probe_v01 as design


RUNNER_PATH = (
    ROOT
    / "scripts"
    / "sumo"
    / "run_m_core_event_propagation_witness_context_probe_v01.py"
)
CONFIG_PATH = (
    ROOT
    / "configs"
    / "physics"
    / "m_core_event_propagation_sumo_witness_context_probe_v0.1.json"
)
SPEC = importlib.util.spec_from_file_location(
    "witness_context_probe_runner", RUNNER_PATH
)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_probe_reuses_exact_r3_witness_traffic_contract() -> None:
    runner._validate_config(_config())
    assert design.PLANNED_FEEDBACK_SHARE == baseline.TECHNICAL_WITNESS_PHI == 0.5
    assert (
        design.PRIMARY_GREEN_SECONDS
        == baseline.TECHNICAL_WITNESS_GREEN_SECONDS
        == 1.0
    )
    assert design.YELLOW_SECONDS == baseline.YELLOW_SECONDS == 2.0
    assert design.RUN_END_SECONDS == baseline.TECHNICAL_WITNESS_END_SECONDS == 200.0
    assert design.MAXIMUM_SUMO_STEPS == baseline.TECHNICAL_WITNESS_STEPS == 1000

    plans = baseline.build_vehicle_plans(design.PLANNED_FEEDBACK_SHARE)
    assert len(plans) == 75
    assert sum(plan.recirculation_count for plan in plans) == 75
    target = plans[5]
    assert (
        target.vehicle_id,
        target.depart_seconds,
        target.recirculation_count,
        target.edge_ids,
    ) == (
        "source_0006",
        80.0,
        1,
        (
            "SOURCE",
            "UPSTREAM",
            "DOWNSTREAM",
            "RETURN_OUT",
            "RETURN_IN",
            "UPSTREAM",
            "DOWNSTREAM",
            "PRIMARY_EXIT",
        ),
    )

    assets = baseline.network_plain_xml_assets(0.5)
    nodes = ET.fromstring(assets["nodes.nod.xml"])
    node_a = next(row for row in nodes if row.attrib.get("id") == "A")
    assert node_a.attrib["type"] == "zipper"
    connections = ET.fromstring(assets["connections.con.xml"])
    merge_rows = [
        row
        for row in connections
        if row.attrib.get("from") in {"SOURCE", "RETURN_IN"}
        and row.attrib.get("to") == "UPSTREAM"
    ]
    assert len(merge_rows) == 2
    assert {float(row.attrib["visibility"]) for row in merge_rows} == {50.0}
    phases = ET.fromstring(assets["tls.tll.xml"]).findall(".//phase")
    assert [(float(row.attrib["duration"]), row.attrib["state"]) for row in phases] == [
        (1.0, "GG"),
        (2.0, "Gy"),
        (7.0, "Gr"),
    ]


def test_window_signal_formula_and_budget_are_exact() -> None:
    times = design.expected_diagnostic_sample_times()
    assert len(times) == 51
    assert times[0] == 158.0
    assert times[-1] == 168.0
    assert design.EXPECTED_WARNING_TIME_SECONDS in times
    assert design.planned_budget() == {"run_count": 1, "sumo_steps": 1000}
    counts = {"GG": 0, "Gy": 0, "Gr": 0}
    for step in range(1000):
        counts[baseline.signal_state(step * 0.2, 1.0)] += 1
    assert counts == {"GG": 100, "Gy": 200, "Gr": 700}


def test_sumo_125_link_shape_and_context_branches_are_frozen() -> None:
    link = design.normalize_next_a_link(
        (
            ("UPSTREAM_0", False, False, True, "", "Z", "s", 0.0),
            ("RETURN_OUT_0", True, True, False, "", "G", "l", 0.0),
        ),
        current_lane_id="RETURN_IN_0",
    )
    assert link == {
        "approached_lane_id": "UPSTREAM_0",
        "has_priority": False,
        "is_open": False,
        "has_approaching_foe": True,
        "via_lane_id": "",
        "state": "Z",
        "direction": "s",
        "length_m": 0.0,
    }
    assert (
        design.normalize_next_a_link(
            (("UPSTREAM_0", False, False, True, "", "Z", "s", 0.0),),
            current_lane_id="UPSTREAM_0",
        )
        is None
    )
    with pytest.raises(ValueError, match="SUMO-1.25"):
        design.normalize_next_a_link(
            (("UPSTREAM_0", False),), current_lane_id="SOURCE_0"
        )

    open_link = {**link, "is_open": True, "has_approaching_foe": False}

    def sample(leader: dict | None, next_a_link: dict | None) -> dict:
        return {
            "time_seconds": 164.2,
            "vehicles": [
                {
                    "vehicle_id": "source_0006",
                    "lane_id": "RETURN_IN_0",
                    "leader": leader,
                    "next_A_link": next_a_link,
                }
            ],
        }

    same_lane_leader = {
        "vehicle_id": "source_0007",
        "gap_m": 1.5,
        "lane_id": "RETURN_IN_0",
        "speed_mps": 0.0,
    }
    same = design.classify_immediate_context(
        sample(same_lane_leader, open_link), expected_warning_observed=True
    )
    assert same["immediate_context"] == "RETURN_IN_CAR_FOLLOWING_OR_QUEUE"
    assert same["next_investigation"] == "RETURN_IN_STORAGE_AND_ENTRY_GEOMETRY"

    negative_gap_leader = {**same_lane_leader, "gap_m": -0.25}
    negative_gap = design.classify_immediate_context(
        sample(negative_gap_leader, open_link), expected_warning_observed=True
    )
    assert negative_gap["immediate_context"] == "RETURN_IN_CAR_FOLLOWING_OR_QUEUE"
    assert negative_gap["reported_leader_gap_negative"] is True

    zipper = design.classify_immediate_context(
        sample(None, link), expected_warning_observed=True
    )
    assert zipper["immediate_context"] == "A_ZIPPER_CONFLICT_CONTEXT"
    assert zipper["next_investigation"] == "A_MERGE_SEMANTICS"

    mixed = design.classify_immediate_context(
        sample(same_lane_leader, link), expected_warning_observed=True
    )
    assert mixed["immediate_context"] == "MIXED_FOLLOWING_AND_ZIPPER_CONTEXT"
    assert mixed["next_investigation"] == (
        "DISCRIMINATE_QUEUE_PROPAGATION_FROM_ZIPPER_RESPONSE"
    )

    cross_a_leader = {**same_lane_leader, "lane_id": "UPSTREAM_0"}
    cross_a = design.classify_immediate_context(
        sample(cross_a_leader, link), expected_warning_observed=True
    )
    assert cross_a["immediate_context"] == "UNRESOLVED"
    assert cross_a["cross_A_leader_present"] is True
    assert cross_a["next_investigation"] == (
        "DISCRIMINATE_DOWNSTREAM_QUEUE_FROM_ZIPPER_CONTEXT"
    )

    unresolved = design.classify_immediate_context(
        sample(None, open_link), expected_warning_observed=True
    )
    assert unresolved["immediate_context"] == "UNRESOLVED"
    assert unresolved["next_investigation"] == "NO_PHYSICAL_CHANGE_AUTHORIZED"


def test_known_warning_parser_and_exact_event_sample_do_not_tune_time() -> None:
    line = (
        "Warning: Vehicle 'source_0006' performs emergency braking on lane "
        "'RETURN_IN_0' with decel=9.00, wished=4.50, severity=1.00, time=164.20."
    )
    events = design.parse_emergency_braking_events([line])
    assert len(events) == 1
    assert design.is_expected_emergency_braking_event(events[0])
    exact = {"time_seconds": 164.2, "vehicles": []}
    assert design.event_sample([exact]) is exact
    assert design.event_sample([{"time_seconds": 164.0, "vehicles": []}]) is None


def test_failed_diagnostic_never_authorizes_observed_investigation() -> None:
    gated = runner._gate_next_investigation(
        {
            "immediate_context": "A_ZIPPER_CONFLICT_CONTEXT",
            "next_investigation": "A_MERGE_SEMANTICS",
        },
        "TECHNICAL_DIAGNOSTIC_FAILED",
    )
    assert gated["observed_next_investigation"] == "A_MERGE_SEMANTICS"
    assert gated["next_investigation_authorized"] is False
    assert gated["next_investigation"] == "NO_PHYSICAL_CHANGE_AUTHORIZED"


class _FakeVehicle:
    def __init__(self) -> None:
        self.rows = {
            "source_0006": ("RETURN_IN_0", 40.0, "RETURN_IN", 2.0, -3.0),
            "source_0007": ("RETURN_IN_0", 48.0, "RETURN_IN", 0.5, 0.0),
            "source_0008": ("SOURCE_0", 20.0, "SOURCE", 5.0, 0.0),
            "source_0009": ("UPSTREAM_0", 10.0, "UPSTREAM", 4.0, 0.0),
        }

    def getIDList(self) -> tuple[str, ...]:
        return tuple(self.rows)

    def getLaneID(self, vehicle_id: str) -> str:
        return self.rows[vehicle_id][0]

    def getLanePosition(self, vehicle_id: str) -> float:
        return self.rows[vehicle_id][1]

    def getRoadID(self, vehicle_id: str) -> str:
        return self.rows[vehicle_id][2]

    def getSpeed(self, vehicle_id: str) -> float:
        return self.rows[vehicle_id][3]

    def getAcceleration(self, vehicle_id: str) -> float:
        return self.rows[vehicle_id][4]

    def getLeader(self, vehicle_id: str, _: float) -> tuple[str, float] | None:
        return ("source_0007", 3.0) if vehicle_id == "source_0006" else None

    def getNextLinks(self, _: str) -> tuple[tuple[object, ...], ...]:
        return (("UPSTREAM_0", False, False, True, "", "Z", "s", 0.0),)


class _FakeLane:
    def getLength(self, lane_id: str) -> float:
        return {"SOURCE_0": 100.0, "RETURN_IN_0": 50.0, "UPSTREAM_0": 100.0}[
            lane_id
        ]


class _FakeTrafficLight:
    def getRedYellowGreenState(self, _: str) -> str:
        return "Gr"


class _FakeConnection:
    vehicle = _FakeVehicle()
    lane = _FakeLane()
    trafficlight = _FakeTrafficLight()


def test_compact_capture_keeps_only_target_and_A_nearby_vehicles() -> None:
    snapshot = runner._capture_context_sample(
        _FakeConnection(), time_seconds=164.2, commanded_tls_state="Gr"
    )
    by_id = {row["vehicle_id"]: row for row in snapshot["vehicles"]}
    assert set(by_id) == {"source_0006", "source_0007", "source_0009"}
    target = by_id["source_0006"]
    assert target["acceleration_mps2"] == -3.0
    assert target["leader"] == {
        "vehicle_id": "source_0007",
        "gap_m": 3.0,
        "lane_id": "RETURN_IN_0",
        "speed_mps": 0.5,
    }
    assert target["next_A_link"]["has_approaching_foe"] is True
    assert by_id["source_0009"]["next_A_link"] is None
    assert "junction_foes" not in target


class _FailingSimulation:
    def __init__(self) -> None:
        self.time_seconds = 0.0

    def getTime(self) -> float:
        return self.time_seconds

    def getDepartedIDList(self) -> tuple[str, ...]:
        return ("source_0006",)

    def getArrivedIDList(self) -> tuple[()]:
        return ()

    def getCollidingVehiclesIDList(self) -> tuple[()]:
        return ()

    def getStartingTeleportIDList(self) -> tuple[()]:
        return ()

    def getEndingTeleportIDList(self) -> tuple[()]:
        return ()


class _FailingTrafficLight:
    state = "Gr"

    def setRedYellowGreenState(self, _: str, state: str) -> None:
        self.state = state

    def getRedYellowGreenState(self, _: str) -> str:
        return self.state


class _FailingVehicle:
    def getIDList(self) -> tuple[str, ...]:
        return ("source_0006",)

    def getRoadID(self, _: str) -> str:
        return "SOURCE"


class _FailingLane:
    def getLastStepVehicleIDs(self, _: str) -> tuple[()]:
        return ()

    def getLength(self, lane_id: str) -> float:
        return 50.0 if lane_id == "RETURN_IN_0" else 100.0


class _MidRunFailingConnection:
    def __init__(self) -> None:
        self.simulation = _FailingSimulation()
        self.trafficlight = _FailingTrafficLight()
        self.vehicle = _FailingVehicle()
        self.lane = _FailingLane()
        self.step_calls = 0
        self.closed = False

    def simulationStep(self) -> None:
        self.step_calls += 1
        if self.step_calls == 2:
            raise RuntimeError("mock mid-run TraCI failure")
        self.simulation.time_seconds += 0.2

    def close(self) -> None:
        self.closed = True


class _FakeTraci:
    def __init__(self, connection: _MidRunFailingConnection) -> None:
        self.connection = connection

    def start(self, *args: object, **kwargs: object) -> None:
        return None

    def getConnection(self, _: str) -> _MidRunFailingConnection:
        return self.connection


def test_mid_run_failure_closes_diagnostics_and_accounts_consumed_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("witness-context-midrun")
    output.mkdir(parents=True, exist_ok=False)
    diagnostics = output / "traffic-errors.log"
    diagnostics.touch(exist_ok=False)
    connection = _MidRunFailingConnection()
    monkeypatch.setattr(
        runner.importlib,
        "import_module",
        lambda name: _FakeTraci(connection),
    )
    monkeypatch.setattr(runner, "_validate_runtime", lambda _: set())
    with pytest.raises(runner.WitnessContextProbeExecutionError) as caught:
        runner._execute_probe(
            output,
            sumo_binary="sumo",
            wrapper=output / "wrapper.py",
            diagnostics_path=diagnostics,
        )
    partial = caught.value.partial_result
    assert connection.closed is True
    assert partial["status"] == "TECHNICAL_DIAGNOSTIC_FAILED"
    assert partial["traffic_run_attempted"] is True
    assert partial["failure_phase"] == "SIMULATION_STEP"
    assert partial["executed_simulation_steps"] == 1
    text = diagnostics.read_text(encoding="utf-8")
    assert "=== SUMO WITNESS_CONTEXT_PROBE_PHI050 BEGIN ===" in text
    assert "=== SUMO WITNESS_CONTEXT_PROBE_PHI050 END ===" in text
    diagnostics.unlink()
    output.rmdir()


def _arguments(output: Path, acknowledgement: str) -> argparse.Namespace:
    sumo_home = Path(_config()["execution_policy"]["required_sumo_home"])
    return argparse.Namespace(
        config=CONFIG_PATH,
        output_dir=output,
        sumo_binary=str(sumo_home / "bin" / "sumo"),
        netconvert_binary=str(sumo_home / "bin" / "netconvert"),
        server_execution_ack=acknowledgement,
    )


def _fresh_output(stem: str) -> Path:
    parent = ROOT / "artifacts" / "mock_test_outputs"
    parent.mkdir(parents=True, exist_ok=True)
    return parent / f"{stem}-{uuid.uuid4().hex}"


def test_server_boundary_precedes_config_output_binary_compile_and_traffic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("witness-context-forbidden")

    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("nothing may run before the server boundary")

    monkeypatch.setattr(runner, "_load_config", forbidden)
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    with pytest.raises(WitnessContextProbeRunError, match="acknowledgement"):
        runner.run_study(_arguments(output, "WRONG_ACK"))
    assert not output.exists()

    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    with pytest.raises(WitnessContextProbeRunError, match="Linux server"):
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
    assert not output.exists()


WitnessContextProbeRunError = runner.WitnessContextProbeRunError


def _valid_version(binary: str) -> dict:
    return {
        "command": binary,
        "return_code": 0,
        "first_line": f"Eclipse SUMO {Path(binary).name} 1.25.0",
    }


def _zero_diagnostics() -> dict:
    return {
        "warning_line_count": 0,
        "classified_warning_line_count": 0,
        "road_traffic_physical_warning_count": 0,
        "error_line_count": 0,
        "fatal_line_count": 0,
        "category_counts": {},
        "examples": {},
        "all_warnings_classified": True,
    }


def _mock_probe() -> dict:
    return {
        "status": "EXPECTED_EVENT_CONTEXT_CAPTURED",
        "traffic_run_attempted": True,
        "executed_simulation_steps": 1000,
        "expected_event_count": 1,
        "immediate_context": {
            "immediate_context": "RETURN_IN_CAR_FOLLOWING_OR_QUEUE",
            "next_investigation": "RETURN_IN_STORAGE_AND_ENTRY_GEOMETRY",
        },
    }


def test_mocked_runner_executes_one_run_and_writes_only_three_small_outputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("witness-context-complete")
    calls: list[str] = []
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        runner, "_validate_sumo_home", lambda *args, **kwargs: Path("/sumo")
    )
    monkeypatch.setattr(runner, "_binary_version", _valid_version)
    monkeypatch.setattr(
        runner.tempfile,
        "TemporaryDirectory",
        lambda *args, **kwargs: contextlib.nullcontext(str(output)),
    )
    monkeypatch.setattr(
        runner,
        "_write_sumo_stderr_wrapper",
        lambda directory: Path(directory) / "mock-wrapper.py",
    )
    monkeypatch.setattr(
        runner,
        "_compile_assets",
        lambda *args, **kwargs: (calls.append("compile") or _zero_diagnostics()),
    )
    monkeypatch.setattr(
        runner,
        "_execute_probe",
        lambda *args, **kwargs: (calls.append("traffic") or _mock_probe()),
    )
    result = runner.run_study(
        _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
    )
    assert result == 0
    assert calls == ["compile", "traffic"]
    assert {path.name for path in output.iterdir()} == {
        "run.log",
        "run-summary.json",
        "traffic-errors.log",
    }
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "EXPECTED_EVENT_CONTEXT_CAPTURED"
    assert summary["claim_authorized"] is False
    assert summary["physical_validity_authorized"] is False
    assert summary["traffic_configuration_changed_from_r3"] is False
    assert summary["budget"] == {
        "planned": {"run_count": 1, "sumo_steps": 1000},
        "executed": {"run_count": 1, "sumo_steps": 1000},
    }
    for name in ("run.log", "run-summary.json", "traffic-errors.log"):
        (output / name).unlink()
    output.rmdir()


def test_runner_persists_partial_budget_after_started_probe_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("witness-context-partial")
    partial = {
        "status": "TECHNICAL_DIAGNOSTIC_FAILED",
        "traffic_run_attempted": True,
        "failure_phase": "CONTEXT_CAPTURE",
        "executed_simulation_steps": 823,
        "immediate_context": {
            "immediate_context": "UNRESOLVED",
            "next_investigation": "NO_PHYSICAL_CHANGE_AUTHORIZED",
        },
    }
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        runner, "_validate_sumo_home", lambda *args, **kwargs: Path("/sumo")
    )
    monkeypatch.setattr(runner, "_binary_version", _valid_version)
    monkeypatch.setattr(
        runner.tempfile,
        "TemporaryDirectory",
        lambda *args, **kwargs: contextlib.nullcontext(str(output)),
    )
    monkeypatch.setattr(
        runner,
        "_write_sumo_stderr_wrapper",
        lambda directory: Path(directory) / "mock-wrapper.py",
    )
    monkeypatch.setattr(
        runner, "_compile_assets", lambda *args, **kwargs: _zero_diagnostics()
    )

    def fail(*args: object, **kwargs: object) -> dict:
        raise runner.WitnessContextProbeExecutionError("mock failure", partial)

    monkeypatch.setattr(runner, "_execute_probe", fail)
    assert (
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
        == 2
    )
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "TECHNICAL_DIAGNOSTIC_FAILED"
    assert summary["budget"]["executed"] == {"run_count": 1, "sumo_steps": 823}
    assert summary["context_probe"]["failure_phase"] == "CONTEXT_CAPTURE"
    for name in ("run.log", "run-summary.json", "traffic-errors.log"):
        (output / name).unlink()
    output.rmdir()


def test_runner_source_forbids_local_imports_large_outputs_and_warning_suppression(
) -> None:
    source = RUNNER_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert "traci" not in imported
    assert "getJunctionFoes" not in source
    assert '"--no-internal-links"' in source
    assert '"--no-warnings"' not in source
    for suffix in (".csv", ".npz", ".npy", ".ckpt", "trace.jsonl"):
        assert suffix not in source
    assert _config()["execution_policy"]["allowed_output_files"] == [
        "run.log",
        "run-summary.json",
        "traffic-errors.log",
    ]
