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

from cascade_pinn.sumo import event_propagation_internal_links_witness_v01 as design
from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as baseline


RUNNER_PATH = (
    ROOT
    / "scripts"
    / "sumo"
    / "run_m_core_event_propagation_internal_links_witness_v01.py"
)
CONFIG_PATH = (
    ROOT
    / "configs"
    / "physics"
    / "m_core_event_propagation_sumo_internal_links_witness_v0.1.json"
)
SPEC = importlib.util.spec_from_file_location("internal_links_witness_runner", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_only_netconvert_internal_link_representation_changes() -> None:
    runner._validate_config(_config())
    assert design.network_plain_xml_assets() == baseline.network_plain_xml_assets(0.5)
    assert design.build_vehicle_plans() == baseline.build_vehicle_plans(0.5)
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
    assert "--no-internal-links" not in runner._netconvert_command("netconvert")

    plans = design.build_vehicle_plans()
    assert len(plans) == 75
    assert sum(plan.recirculation_count for plan in plans) == 75
    counts = {"GG": 0, "Gy": 0, "Gr": 0}
    for step in range(1000):
        counts[baseline.signal_state(step * 0.2, 1.0)] += 1
    assert counts == {"GG": 100, "Gy": 200, "Gr": 700}
    assert design.expected_diagnostic_sample_times()[0] == 158.0
    assert design.expected_diagnostic_sample_times()[-1] == 168.0
    assert len(design.expected_diagnostic_sample_times()) == 51
    assert design.planned_budget() == {"run_count": 1, "sumo_steps": 1000}


def test_r2_spacing_formula_and_official_basis_are_frozen() -> None:
    assert math.isclose(
        design.R2_TARGET_TO_LEADER_TRACI_GAP_M + design.FROZEN_MINIMUM_GAP_M,
        design.R2_TARGET_TO_LEADER_PHYSICAL_NET_DISTANCE_M,
        abs_tol=1e-15,
    )
    assert math.isclose(
        design.R2_TARGET_TO_LEADER_PHYSICAL_NET_DISTANCE_M,
        0.930104840068871,
        abs_tol=1e-15,
    )
    assert design.R2_UPSTREAM_LEADER_FORWARD_GAP_M == 68.0
    assert design.OFFICIAL_INTERNAL_LINKS_DOCUMENTATION.startswith(
        "https://eclipse.dev/sumo/docs/Simulation/Intersections.html"
    )


def _compiled_network_xml() -> ET.Element:
    return ET.fromstring(
        """
        <net>
          <edge id=":A_0" function="internal"><lane id=":A_0_0" /></edge>
          <edge id=":A_1" function="internal"><lane id=":A_1_0" /></edge>
          <junction id="A" type="zipper" intLanes=":A_0_0 :A_1_0" />
          <connection from="SOURCE" to="UPSTREAM" via=":A_0_0"
                      visibility="50.0" state="Z" />
          <connection from="RETURN_IN" to="UPSTREAM" via=":A_1_0"
                      visibility="50.0" state="Z" />
        </net>
        """
    )


def test_compiled_network_requires_A_internal_via_lanes_for_both_inputs() -> None:
    inspected = runner._inspect_compiled_network(_compiled_network_xml())
    assert inspected == {
        "A_internal_lane_ids": [":A_0_0", ":A_1_0"],
        "A_internal_edge_by_lane": {
            ":A_0_0": ":A_0",
            ":A_1_0": ":A_1",
        },
        "A_merge_via_lane_by_input": {
            "RETURN_IN": ":A_1_0",
            "SOURCE": ":A_0_0",
        },
    }
    missing = _compiled_network_xml()
    next(
        row
        for row in missing.findall("connection")
        if row.attrib["from"] == "RETURN_IN"
    ).set("via", "")
    with pytest.raises(runner.InternalLinksWitnessRunError, match="via lane"):
        runner._inspect_compiled_network(missing)


class _FakeRuntimeLaneDomain:
    def __init__(self, *, short_internal_lane: bool = False) -> None:
        self.short_internal_lane = short_internal_lane

    def getIDList(self) -> list[str]:
        return [
            "SOURCE_0",
            "RETURN_IN_0",
            "UPSTREAM_0",
            ":A_0_0",
            ":A_1_0",
        ]

    def getEdgeID(self, lane_id: str) -> str:
        return {":A_0_0": ":A_0", ":A_1_0": ":A_1"}[lane_id]

    def getLength(self, lane_id: str) -> float:
        if self.short_internal_lane and lane_id == ":A_1_0":
            return 1.0
        return 5.381

    def getLinks(self, lane_id: str, *, extended: bool) -> tuple[tuple, ...]:
        assert extended is True
        via = {"SOURCE_0": ":A_0_0", "RETURN_IN_0": ":A_1_0"}[lane_id]
        return (("UPSTREAM_0", False, True, False, via, "Z", "r", 5.381),)


class _FakeRuntimeVehicleDomain:
    def getLeader(self) -> None:
        return None

    def getNextLinks(self) -> None:
        return None

    def getJunctionFoes(self) -> None:
        return None


def test_runtime_contract_requires_resolvable_A_internal_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner.support, "_validate_runtime", lambda _: None)
    compiled = runner._inspect_compiled_network(_compiled_network_xml())
    connection = SimpleNamespace(
        lane=_FakeRuntimeLaneDomain(),
        vehicle=_FakeRuntimeVehicleDomain(),
    )
    assert runner._validate_runtime(connection, compiled) == {":A_0_0", ":A_1_0"}


def test_runtime_contract_rejects_unobservable_one_step_internal_lane(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner.support, "_validate_runtime", lambda _: None)
    compiled = runner._inspect_compiled_network(_compiled_network_xml())
    connection = SimpleNamespace(
        lane=_FakeRuntimeLaneDomain(short_internal_lane=True),
        vehicle=_FakeRuntimeVehicleDomain(),
    )
    with pytest.raises(
        runner.InternalLinksWitnessRunError,
        match="too short for stepwise occupancy",
    ):
        runner._validate_runtime(connection, compiled)


def test_internal_lane_use_and_junction_foe_shapes_are_explicit() -> None:
    assert design.internal_entry_source("SOURCE_0") == "SOURCE"
    assert design.internal_entry_source("RETURN_IN_0") == "RETURN_IN"
    assert design.internal_entry_source("UPSTREAM_0") is None
    foes = design.normalize_junction_foes(
        (
            (
                "source_0010",
                0.5,
                0.7,
                4.0,
                4.2,
                ":A_1_0",
                ":A_0_0",
                True,
                False,
            ),
        )
    )
    assert foes[0] == {
        "foe_vehicle_id": "source_0010",
        "ego_distance_m": 0.5,
        "foe_distance_m": 0.7,
        "ego_exit_distance_m": 4.0,
        "foe_exit_distance_m": 4.2,
        "ego_lane_id": ":A_1_0",
        "foe_lane_id": ":A_0_0",
        "ego_response": True,
        "foe_response": False,
    }
    with pytest.raises(ValueError, match="nine-field"):
        design.normalize_junction_foes((("source_0010", 1.0),))


def test_internal_passage_owner_is_reassigned_on_return_traversal() -> None:
    internal_lanes = {":A_0_0", ":A_1_0"}
    owner = design.current_internal_passage_owner(
        "SOURCE_0", ":A_0_0", None, internal_lanes
    )
    assert owner == "SOURCE"
    owner = design.current_internal_passage_owner(
        ":A_0_0", "UPSTREAM_0", owner, internal_lanes
    )
    assert owner is None
    owner = design.current_internal_passage_owner(
        "RETURN_IN_0", ":A_1_0", "SOURCE", internal_lanes
    )
    assert owner == "RETURN_IN"


def _valid_result() -> dict:
    return {
        "executed_simulation_steps": 1000,
        "diagnostic_sample_count": 51,
        "diagnostic_window": {
            "samples": [
                {"time_seconds": value}
                for value in design.expected_diagnostic_sample_times()
            ]
        },
        "A_internal_lane_count": 2,
        "A_internal_lane_distinct_vehicle_counts_by_input": {
            "SOURCE": 13,
            "RETURN_IN": 5,
        },
        "diagnostics": {
            "road_traffic_physical_warning_count": 0,
            "error_line_count": 0,
            "fatal_line_count": 0,
        },
        "collision_vehicle_count": 0,
        "teleport_vehicle_count": 0,
        "maximum_vehicle_ledger_residual": 0,
        "signal_readback_mismatch_count": 0,
        "commanded_signal_state_step_counts": {"GG": 100, "Gy": 200, "Gr": 700},
    }


def test_success_only_authorizes_design_of_a_fresh_calibration() -> None:
    assessment = design.assess_witness(_valid_result())
    assert assessment["status"] == "INTERNAL_LINKS_WITNESS_TECHNICALLY_ADMISSIBLE"
    assert assessment["passed"] is True
    assert assessment["fresh_service_calibration_design_authorized"] is True
    assert assessment["service_calibration_execution_authorized"] is False
    assert assessment["claim_authorized"] is False


def test_diagnostic_sample_grid_drift_stops_the_witness() -> None:
    result = _valid_result()
    result["diagnostic_window"]["samples"][0]["time_seconds"] = 158.1
    assessment = design.assess_witness(result)
    assert assessment["status"] == "INTERNAL_LINKS_WITNESS_FAILED"
    assert assessment["fresh_service_calibration_design_authorized"] is False


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("diagnostics", "road_traffic_physical_warning_count"), 1),
        (("collision_vehicle_count",), 1),
        (("teleport_vehicle_count",), 1),
        (("maximum_vehicle_ledger_residual",), 1),
        (("signal_readback_mismatch_count",), 1),
        (("A_internal_lane_distinct_vehicle_counts_by_input", "SOURCE"), 0),
        (("A_internal_lane_distinct_vehicle_counts_by_input", "RETURN_IN"), 0),
    ],
)
def test_each_reachable_failure_stops_without_calibration(
    path: tuple[str, ...], value: object
) -> None:
    result = _valid_result()
    target = result
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    assessment = design.assess_witness(result)
    assert assessment["status"] == "INTERNAL_LINKS_WITNESS_FAILED"
    assert assessment["fresh_service_calibration_design_authorized"] is False
    assert assessment["service_calibration_execution_authorized"] is False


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


def _mock_witness() -> dict:
    return {
        **_valid_result(),
        "status": "INTERNAL_LINKS_WITNESS_TECHNICALLY_ADMISSIBLE",
        "traffic_run_attempted": True,
        "fresh_service_calibration_design_authorized": True,
        "service_calibration_execution_authorized": False,
        "claim_authorized": False,
    }


def test_server_boundary_precedes_config_output_binary_compile_and_traffic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("internal-links-forbidden")

    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("nothing may run before the server boundary")

    monkeypatch.setattr(runner, "_load_config", forbidden)
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    with pytest.raises(runner.InternalLinksWitnessRunError, match="acknowledgement"):
        runner.run_study(_arguments(output, "WRONG_ACK"))
    assert not output.exists()
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    with pytest.raises(runner.InternalLinksWitnessRunError, match="Linux server"):
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
    assert not output.exists()


def test_mocked_runner_uses_one_run_and_writes_only_three_outputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("internal-links-complete")
    calls: list[str] = []
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        runner.support,
        "_validate_sumo_home",
        lambda *args, **kwargs: Path("/sumo"),
    )
    monkeypatch.setattr(runner.support, "_binary_version", _valid_version)
    monkeypatch.setattr(
        runner.tempfile,
        "TemporaryDirectory",
        lambda *args, **kwargs: contextlib.nullcontext(str(output)),
    )
    monkeypatch.setattr(
        runner.support,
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
                "A_internal_lane_ids": [":A_0_0", ":A_1_0"],
                "A_internal_edge_by_lane": {
                    ":A_0_0": ":A_0",
                    ":A_1_0": ":A_1",
                },
                "A_merge_via_lane_by_input": {
                    "SOURCE": ":A_0_0",
                    "RETURN_IN": ":A_1_0",
                },
            }
        ),
    )
    monkeypatch.setattr(
        runner,
        "_execute_witness",
        lambda *args, **kwargs: (calls.append("traffic") or _mock_witness()),
    )
    assert (
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
        == 0
    )
    assert calls == ["compile", "traffic"]
    assert {path.name for path in output.iterdir()} == {
        "run.log",
        "run-summary.json",
        "traffic-errors.log",
    }
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["budget"] == {
        "planned": {"run_count": 1, "sumo_steps": 1000},
        "executed": {"run_count": 1, "sumo_steps": 1000},
    }
    assert summary["fresh_service_calibration_design_authorized"] is True
    assert summary["service_calibration_execution_authorized"] is False
    assert summary["service_calibration_executed"] is False
    for name in ("run.log", "run-summary.json", "traffic-errors.log"):
        (output / name).unlink()
    output.rmdir()


def test_runner_source_forbids_local_traffic_large_outputs_and_warning_suppression() -> None:
    source = RUNNER_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert "traci" not in imported
    assert "--no-warnings" not in source
    assert "--no-internal-links" not in runner._netconvert_command("netconvert")
    for suffix in (".csv", ".npz", ".npy", ".ckpt", "trace.jsonl"):
        assert suffix not in source
    assert _config()["execution_policy"]["allowed_output_files"] == [
        "run.log",
        "run-summary.json",
        "traffic-errors.log",
    ]
