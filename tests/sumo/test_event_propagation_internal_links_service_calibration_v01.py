from __future__ import annotations

import argparse
import ast
import contextlib
import importlib.util
import json
import math
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import (  # noqa: E402
    event_propagation_internal_links_service_calibration_v01 as design,
)
from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as prior  # noqa: E402
from cascade_pinn.sumo import event_propagation_service_mapping_v01 as mapping  # noqa: E402


CONFIG_PATH = (
    ROOT
    / "configs"
    / "physics"
    / "m_core_event_propagation_sumo_internal_links_service_calibration_v0.1.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "sumo"
    / "run_m_core_event_propagation_internal_links_service_calibration_v01.py"
)
SPEC = importlib.util.spec_from_file_location(
    "internal_links_service_calibration_runner", RUNNER_PATH
)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_config_grid_signal_and_budget_are_exact() -> None:
    runner._validate_config(_config())
    assert runner._netconvert_command("netconvert") == [
        "netconvert",
        "--node-files",
        "nodes.nod.xml",
        "--edge-files",
        "edges.edg.xml",
        "--connection-files",
        "connections.con.xml",
        "--tllogic-files",
        "tls.tll.xml",
        "--output-file",
        "network.net.xml",
        "--no-turnarounds",
        "true",
    ]
    assert [row.primary_green_seconds for row in design.calibration_points()] == [
        round(0.2 * index, 10) for index in range(1, 22)
    ]
    assert design.calibration_plain_xml_assets() == prior.calibration_plain_xml_assets()
    assert design.commanded_signal_state(99.8, 1.0) == "Gr"
    assert design.commanded_signal_state(100.0, 1.0) == "GG"
    assert design.commanded_signal_state(101.0, 1.0) == "Gy"
    assert design.commanded_signal_state(103.0, 1.0) == "Gr"
    assert design.commanded_signal_state(1300.0, 1.0) == "Gr"
    assert design.commanded_signal_state(1309.8, 1.0) == "Gr"
    assert design.STEPS_PER_RUN == 6550
    assert design.planned_budget() == {
        "sumo_version_probe_invocations": 1,
        "netconvert_version_probe_invocations": 1,
        "network_compilation_invocations": 1,
        "traffic_run_count": 21,
        "sumo_steps": 137550,
        "signal_commands": 137550,
        "signal_readbacks": 137550,
        "cycle_start_saturation_samples": 2520,
        "planned_vehicle_passage_records": 134400,
        "active_vehicle_state_observations_upper_bound": 880320000,
    }
    rationale = design.grid_rationale()
    assert rationale["decision"] == "RETAIN_21_POINT_GRID"
    assert math.isclose(rationale["nominal_space_headway_seconds"], 2.4)
    assert rationale["post_result_extension_allowed"] is False


def test_passage_account_uses_transition_events_and_within_vehicle_ordinals() -> None:
    via = ":C_1_0"
    assert (
        design.classify_primary_transition("APPROACH_0", via, via)
        == "PRIMARY_INTERNAL_ENTRY"
    )
    assert (
        design.classify_primary_transition(via, "PRIMARY_EXIT_0", via)
        == "PRIMARY_EXIT_COMPLETION"
    )
    assert design.classify_primary_transition("APPROACH_0", ":C_0_0", via) is None
    counts: dict[str, int] = {}
    assert design.next_passage_key("vehicle_7", counts) == ("vehicle_7", 1)
    assert design.next_passage_key("vehicle_7", counts) == ("vehicle_7", 2)
    assert design.next_passage_key("vehicle_8", counts) == ("vehicle_8", 1)


def _fresh_observations() -> list[dict]:
    rows = []
    for point in design.calibration_points():
        green = point.primary_green_seconds
        if green <= 0.8:
            service = 0.5
        elif green <= 1.4:
            service = 0.75
        elif green <= 4.0:
            service = 1.0
        else:
            service = 1.5
        passages = round(service * design.OBSERVATION_CYCLES)
        rows.append(
            {
                "point_id": point.point_id,
                "primary_green_seconds": green,
                "fresh_internal_links_calibration": True,
                "passage_measure": "APPROACH_TO_PRIMARY_INTERNAL_LANE",
                "primary_internal_entries": passages,
                "completed_observed_primary_passages": passages,
                "service_vehicles_per_cycle": service,
                "technically_valid": True,
                "road_traffic_physical_warning_count": 0,
            }
        )
    return rows


def test_only_fresh_complete_rows_can_select_strict_plateau_brackets() -> None:
    selected = design.select_observed_service_brackets(_fresh_observations())
    assert selected[0.5][design.EnvelopeSide.LOWER][
        "primary_green_seconds"
    ] == 0.8
    assert selected[0.5][design.EnvelopeSide.UPPER][
        "primary_green_seconds"
    ] == 1.0
    assert selected[0.0][design.EnvelopeSide.LOWER][
        "primary_green_seconds"
    ] == 4.0
    assert selected[0.0][design.EnvelopeSide.UPPER][
        "primary_green_seconds"
    ] == 4.2
    for rows in selected.values():
        assert (
            rows[design.EnvelopeSide.LOWER]["primary_green_seconds"]
            < rows[design.EnvelopeSide.UPPER]["primary_green_seconds"]
        )

    stale = _fresh_observations()
    stale[0]["fresh_internal_links_calibration"] = False
    with pytest.raises(ValueError, match="non-fresh"):
        design.select_observed_service_brackets(stale)

    incomplete = _fresh_observations()[:-1]
    with pytest.raises(ValueError, match="21-point"):
        design.select_observed_service_brackets(incomplete)


def test_nonmonotone_service_staircase_stops_before_downstream_cases() -> None:
    observations = _fresh_observations()
    observations[1]["primary_internal_entries"] = 90
    observations[1]["completed_observed_primary_passages"] = 90
    observations[1]["service_vehicles_per_cycle"] = 0.75
    observations[2]["primary_internal_entries"] = 60
    observations[2]["completed_observed_primary_passages"] = 60
    observations[2]["service_vehicles_per_cycle"] = 0.5
    assessment = design.assess_complete_calibration(observations)
    assert assessment["status"] == "INTERNAL_LINKS_SERVICE_CALIBRATION_FAILED"
    assert "nonmonotone" in assessment["reason"]
    assert assessment["service_brackets_available"] is False
    assert assessment["event_propagation_authorized"] is False
    assert assessment["claim_authorized"] is False


def test_incomplete_internal_passage_account_fails_calibration() -> None:
    observations = _fresh_observations()
    observations[3]["completed_observed_primary_passages"] -= 1
    assessment = design.assess_complete_calibration(observations)
    assert assessment["status"] == "INTERNAL_LINKS_SERVICE_CALIBRATION_FAILED"
    assert assessment["service_brackets_available"] is False
    assert assessment["event_propagation_authorized"] is False
    assert assessment["claim_authorized"] is False


def _compiled_network_xml() -> ET.Element:
    return ET.fromstring(
        """
        <net>
          <edge id=":C_0" function="internal"><lane id=":C_0_0" /></edge>
          <edge id=":C_1" function="internal"><lane id=":C_1_0" /></edge>
          <junction id="C" type="traffic_light" intLanes=":C_0_0 :C_1_0" />
          <connection from="APPROACH" to="RETURN_EXIT" via=":C_0_0"
                      tl="C" linkIndex="0" />
          <connection from="APPROACH" to="PRIMARY_EXIT" via=":C_1_0"
                      tl="C" linkIndex="1" />
        </net>
        """
    )


def test_compiled_contract_requires_both_C_internal_via_lanes() -> None:
    inspected = runner._inspect_compiled_network(_compiled_network_xml())
    assert inspected == {
        "C_internal_lane_ids": [":C_0_0", ":C_1_0"],
        "C_internal_edge_by_lane": {":C_0_0": ":C_0", ":C_1_0": ":C_1"},
        "C_via_lane_by_target_edge": {
            "PRIMARY_EXIT": ":C_1_0",
            "RETURN_EXIT": ":C_0_0",
        },
    }
    bad = _compiled_network_xml()
    next(
        row
        for row in bad.findall("connection")
        if row.attrib["to"] == "PRIMARY_EXIT"
    ).set("via", "")
    with pytest.raises(
        runner.InternalLinksServiceCalibrationRunError, match="via lanes"
    ):
        runner._inspect_compiled_network(bad)


class _Phase:
    def __init__(self, state: str) -> None:
        self.state = state


class _Logic:
    def __init__(self) -> None:
        self.phases = [_Phase("GG"), _Phase("Gy"), _Phase("Gr")]


class _LaneDomain:
    def __init__(self, *, short_primary: bool = False) -> None:
        self.short_primary = short_primary

    def getIDList(self) -> list[str]:
        return [
            "APPROACH_0",
            "RETURN_EXIT_0",
            "PRIMARY_EXIT_0",
            ":C_0_0",
            ":C_1_0",
        ]

    def getEdgeID(self, lane_id: str) -> str:
        return {":C_0_0": ":C_0", ":C_1_0": ":C_1"}[lane_id]

    def getLength(self, lane_id: str) -> float:
        if self.short_primary and lane_id == ":C_1_0":
            return 1.0
        return 8.0

    def getLinks(self, lane_id: str, *, extended: bool) -> tuple[tuple, ...]:
        assert lane_id == "APPROACH_0"
        assert extended is True
        return (
            ("RETURN_EXIT_0", True, True, False, ":C_0_0", "G", "r", 8.0),
            ("PRIMARY_EXIT_0", False, False, False, ":C_1_0", "r", "l", 8.0),
        )


class _TrafficLightDomain:
    def getControlledLinks(self, _tls_id: str) -> tuple[tuple, ...]:
        return (
            (("APPROACH_0", "RETURN_EXIT_0", ":C_0_0"),),
            (("APPROACH_0", "PRIMARY_EXIT_0", ":C_1_0"),),
        )

    def getRedYellowGreenState(self, _tls_id: str) -> str:
        return "Gr"

    def getAllProgramLogics(self, _tls_id: str) -> tuple[_Logic, ...]:
        return (_Logic(),)


class _AccountingTrafficLightDomain:
    def __init__(
        self,
        *,
        set_error: Exception | None = None,
        get_error: Exception | None = None,
        observed_state: str = "Gr",
    ) -> None:
        self.set_error = set_error
        self.get_error = get_error
        self.observed_state = observed_state

    def setRedYellowGreenState(self, _tls_id: str, _state: str) -> None:
        if self.set_error is not None:
            raise self.set_error

    def getRedYellowGreenState(self, _tls_id: str) -> str:
        if self.get_error is not None:
            raise self.get_error
        return self.observed_state


def _empty_signal_account() -> dict:
    return {
        "signal_commands": 0,
        "signal_readbacks": 0,
        "readback_mismatches": 0,
        "commanded_state_counts": {"GG": 0, "Gy": 0, "Gr": 0},
    }


def test_signal_account_counts_only_operations_that_returned() -> None:
    account = _empty_signal_account()
    connection = SimpleNamespace(
        trafficlight=_AccountingTrafficLightDomain(set_error=RuntimeError("set"))
    )
    with pytest.raises(RuntimeError, match="set"):
        runner._command_signal_and_readback(connection, "Gr", account)
    assert account == _empty_signal_account()

    account = _empty_signal_account()
    connection = SimpleNamespace(
        trafficlight=_AccountingTrafficLightDomain(get_error=RuntimeError("get"))
    )
    with pytest.raises(RuntimeError, match="get"):
        runner._command_signal_and_readback(connection, "Gr", account)
    assert account["signal_commands"] == 1
    assert account["signal_readbacks"] == 0
    assert account["commanded_state_counts"] == {"GG": 0, "Gy": 0, "Gr": 1}

    account = _empty_signal_account()
    connection = SimpleNamespace(
        trafficlight=_AccountingTrafficLightDomain(observed_state="GG")
    )
    with pytest.raises(
        runner.InternalLinksServiceCalibrationRunError, match="readback mismatch"
    ):
        runner._command_signal_and_readback(connection, "Gr", account)
    assert account["signal_commands"] == 1
    assert account["signal_readbacks"] == 1
    assert account["readback_mismatches"] == 1

    account = _empty_signal_account()
    connection = SimpleNamespace(trafficlight=_AccountingTrafficLightDomain())
    runner._command_signal_and_readback(connection, "Gr", account)
    assert account["signal_commands"] == 1
    assert account["signal_readbacks"] == 1
    assert account["readback_mismatches"] == 0
    assert account["commanded_state_counts"] == {"GG": 0, "Gy": 0, "Gr": 1}


class _AccountingVehicleDomain:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error

    def getLaneID(self, _vehicle_id: str) -> str:
        if self.error is not None:
            raise self.error
        return "APPROACH_0"


def test_vehicle_state_account_counts_only_lane_reads_that_returned() -> None:
    account = {"active_vehicle_state_observations": 0}
    connection = SimpleNamespace(
        vehicle=_AccountingVehicleDomain(error=RuntimeError("lane read"))
    )
    with pytest.raises(RuntimeError, match="lane read"):
        runner._read_vehicle_lane_id(connection, "passage_00001", account)
    assert account["active_vehicle_state_observations"] == 0

    connection = SimpleNamespace(vehicle=_AccountingVehicleDomain())
    assert (
        runner._read_vehicle_lane_id(connection, "passage_00001", account)
        == "APPROACH_0"
    )
    assert account["active_vehicle_state_observations"] == 1


def test_runtime_contract_resolves_internal_lanes_and_rejects_skipped_passage() -> None:
    compiled = runner._inspect_compiled_network(_compiled_network_xml())
    connection = SimpleNamespace(
        lane=_LaneDomain(), trafficlight=_TrafficLightDomain()
    )
    assert runner._validate_runtime(connection, compiled) == {
        "PRIMARY": ":C_1_0",
        "RETURN": ":C_0_0",
    }
    short = SimpleNamespace(
        lane=_LaneDomain(short_primary=True), trafficlight=_TrafficLightDomain()
    )
    with pytest.raises(
        runner.InternalLinksServiceCalibrationRunError,
        match="too short for stepwise passage accounting",
    ):
        runner._validate_runtime(short, compiled)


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


def _remove_compact_output(output: Path) -> None:
    for name in ("run.log", "run-summary.json", "traffic-errors.log"):
        path = output / name
        if path.is_file():
            path.unlink()
    if output.is_dir():
        output.rmdir()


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


def _mock_row(point: design.CalibrationPoint, *, valid: bool = True) -> dict:
    source = next(
        row for row in _fresh_observations() if row["point_id"] == point.point_id
    )
    steps = design.STEPS_PER_RUN if valid else 10
    passages = source["primary_internal_entries"]
    return {
        **source,
        "dynamic_yellow_seconds": design.YELLOW_SECONDS,
        "primary_internal_lane_id": ":C_1_0",
        "return_internal_lane_id": ":C_0_0",
        "primary_internal_entries_total": passages,
        "return_internal_entry_count": 0,
        "unmeasured_primary_entry_count": 0,
        "unpaired_primary_completion_count": 0,
        "pending_observed_primary_passage_count_at_end": 0,
        "maximum_passage_ordinal_by_vehicle": 1,
        "cycle_start_sample_count": design.OBSERVATION_CYCLES if valid else 0,
        "saturated_supply_cycle_start_count": design.OBSERVATION_CYCLES if valid else 0,
        "commanded_signal_state_step_counts": {"GG": 0, "Gy": 0, "Gr": steps},
        "signal_command_count": steps,
        "signal_readback_count": steps,
        "active_vehicle_state_observation_count": steps * 10,
        "collision_vehicle_count": 0,
        "teleport_vehicle_count": 0,
        "maximum_vehicle_ledger_residual": 0,
        "signal_readback_mismatch_count": 0,
        "diagnostics": _zero_diagnostics(),
        "runtime_error": None if valid else "mock failure",
        "executed_simulation_steps": steps,
        "traffic_run_attempted": True,
        "technically_valid": valid,
    }


def test_server_boundary_precedes_config_output_import_and_binary_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("internal-links-service-forbidden")

    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("nothing may run before the server boundary")

    monkeypatch.setattr(runner, "_load_config", forbidden)
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    with pytest.raises(
        runner.InternalLinksServiceCalibrationRunError, match="acknowledgement"
    ):
        runner.run_study(_arguments(output, "WRONG_ACK"))
    assert not output.exists()
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    with pytest.raises(
        runner.InternalLinksServiceCalibrationRunError, match="Linux server"
    ):
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
    assert not output.exists()


def _patch_mock_environment(
    monkeypatch: pytest.MonkeyPatch, output: Path, *, first_valid: bool = True
) -> list[str]:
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
        lambda *args, **kwargs: (
            calls.append("compile")
            or {
                "diagnostics": _zero_diagnostics(),
                "C_internal_lane_ids": [":C_0_0", ":C_1_0"],
                "C_internal_edge_by_lane": {
                    ":C_0_0": ":C_0",
                    ":C_1_0": ":C_1",
                },
                "C_via_lane_by_target_edge": {
                    "RETURN_EXIT": ":C_0_0",
                    "PRIMARY_EXIT": ":C_1_0",
                },
            }
        ),
    )

    def execute(point: design.CalibrationPoint, *args: object, **kwargs: object) -> dict:
        calls.append(point.point_id)
        return _mock_row(point, valid=(first_valid or point.point_id != "g01"))

    monkeypatch.setattr(runner, "_execute_calibration_point", execute)
    return calls


def test_mocked_runner_executes_exact_grid_and_writes_only_compact_outputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("internal-links-service-complete")
    calls = _patch_mock_environment(monkeypatch, output)
    assert (
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
        == 0
    )
    assert calls == ["compile", *[row.point_id for row in design.calibration_points()]]
    assert {path.name for path in output.iterdir()} == {
        "run.log",
        "run-summary.json",
        "traffic-errors.log",
    }
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "INTERNAL_LINKS_SERVICE_CALIBRATION_CHARACTERIZED"
    assert summary["service_brackets_available"] is True
    assert summary["event_propagation_authorized"] is False
    assert summary["claim_authorized"] is False
    assert summary["budget"]["executed"]["traffic_run_count"] == 21
    assert summary["budget"]["executed"]["sumo_steps"] == 137550
    assert summary["budget"]["executed"]["sumo_version_probe_invocations"] == 1
    assert summary["budget"]["executed"]["netconvert_version_probe_invocations"] == 1
    assert summary["budget"]["executed"]["network_compilation_invocations"] == 1
    assert summary["budget"]["executed"]["signal_commands"] == 137550
    assert summary["budget"]["executed"]["signal_readbacks"] == 137550
    assert summary["budget"]["executed"]["active_vehicle_state_observations"] == 1375500
    _remove_compact_output(output)


def test_mocked_runner_stops_before_second_point_after_reachable_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("internal-links-service-failed")
    calls = _patch_mock_environment(monkeypatch, output, first_valid=False)
    assert (
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
        == 2
    )
    assert calls == ["compile", "g01"]
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["service_brackets_available"] is False
    assert summary["budget"]["executed"]["traffic_run_count"] == 1
    assert summary["budget"]["executed"]["sumo_steps"] == 10
    assert summary["budget"]["executed"]["signal_commands"] == 10
    assert summary["budget"]["executed"]["signal_readbacks"] == 10
    assert summary["budget"]["executed"]["active_vehicle_state_observations"] == 100
    _remove_compact_output(output)


def test_runner_source_has_no_local_traffic_or_large_output_path() -> None:
    source = RUNNER_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    top_level_imports = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert "traci" not in top_level_imports
    assert "--no-internal-links" not in runner._netconvert_command("netconvert")
    assert "--no-warnings" not in source
    for suffix in (".csv", ".npz", ".npy", ".ckpt", "trace.jsonl"):
        assert suffix not in source
    assert _config()["execution_policy"]["allowed_output_files"] == [
        "run.log",
        "run-summary.json",
        "traffic-errors.log",
    ]
