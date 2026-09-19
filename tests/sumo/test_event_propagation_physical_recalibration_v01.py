from __future__ import annotations

import argparse
import ast
import importlib.util
import inspect
import json
import math
import shutil
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as design
from cascade_pinn.sumo import event_propagation_service_envelope_v01 as network_base
from cascade_pinn.sumo import recirculation_transfer_pilot_v01 as legacy


CONFIG_PATH = (
    ROOT
    / "configs"
    / "physics"
    / "m_core_event_propagation_sumo_physical_recalibration_v0.1.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "sumo"
    / "run_m_core_event_propagation_physical_recalibration_v01.py"
)
SPEC = importlib.util.spec_from_file_location("physical_recalibration_runner", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _forbid_local_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("focused local tests must not execute a traffic binary")

    monkeypatch.setattr(runner, "_binary_version", forbidden)
    monkeypatch.setattr(runner, "_compile_assets", forbidden)
    monkeypatch.setattr(runner, "_execute_technical_witness", forbidden)
    monkeypatch.setattr(runner, "_execute_calibration_point", forbidden)
    monkeypatch.setattr(runner, "_execute_no_event_case", forbidden)

    class WritableScratch:
        def __init__(self, *, prefix: str, dir: Path):
            self.path = Path(dir) / f"{prefix}{uuid.uuid4().hex}"

        def __enter__(self) -> str:
            self.path.mkdir(parents=False, exist_ok=False)
            return str(self.path)

        def __exit__(self, *_: object) -> None:
            resolved = self.path.resolve()
            assert ROOT.resolve() in resolved.parents
            shutil.rmtree(resolved)

    monkeypatch.setattr(runner.tempfile, "TemporaryDirectory", WritableScratch)


def test_yellow_formula_state_boundaries_and_static_programme() -> None:
    runner._validate_config(_config())
    derivation = design.yellow_time_derivation()
    assert math.isclose(
        derivation["unrounded_yellow_seconds"], 1.0 + 5.0 / (2.0 * 3.0)
    )
    assert derivation["rounded_yellow_seconds"] == 2.0
    assert design.YELLOW_SECONDS == 2.0

    assert {design.signal_state(step * 0.2, 0.0) for step in range(50)} == {"Gr"}
    assert design.signal_state(0.0, 1.0) == "GG"
    assert design.signal_state(0.8, 1.0) == "GG"
    assert design.signal_state(1.0, 1.0) == "Gy"
    assert design.signal_state(2.8, 1.0) == "Gy"
    assert design.signal_state(3.0, 1.0) == "Gr"
    assert design.signal_state(9.8, 1.0) == "Gr"
    with pytest.raises(ValueError):
        design.signal_state(0.0, 8.2)

    tls = ET.fromstring(design.network_plain_xml_assets(0.5)["tls.tll.xml"])
    phases = [(row.attrib["duration"], row.attrib["state"]) for row in tls.iter("phase")]
    assert phases == [("1.0", "GG"), ("2.0", "Gy"), ("7.0", "Gr")]


def test_network_changes_only_A_merge_and_C_tls_while_preserving_traffic() -> None:
    base = network_base.full_network_plain_xml_assets(0.5)
    repaired = design.network_plain_xml_assets(0.5)
    for name in ("edges.edg.xml", "routes.rou.xml", "experiment.sumocfg"):
        assert repaired[name] == base[name]

    base_nodes = {row.attrib["id"]: row.attrib for row in ET.fromstring(base["nodes.nod.xml"])}
    repaired_nodes = {
        row.attrib["id"]: row.attrib for row in ET.fromstring(repaired["nodes.nod.xml"])
    }
    assert repaired_nodes["A"]["type"] == "zipper"
    repaired_nodes["A"] = {**repaired_nodes["A"], "type": base_nodes["A"]["type"]}
    assert repaired_nodes == base_nodes

    base_connections = [dict(row.attrib) for row in ET.fromstring(base["connections.con.xml"])]
    repaired_connections = [
        dict(row.attrib) for row in ET.fromstring(repaired["connections.con.xml"])
    ]
    merge = [
        row
        for row in repaired_connections
        if row["from"] in {"SOURCE", "RETURN_IN"} and row["to"] == "UPSTREAM"
    ]
    assert len(merge) == 2
    assert {row["visibility"] for row in merge} == {"50.0"}
    assert {row["toLane"] for row in merge} == {"0"}
    for row in repaired_connections:
        row.pop("visibility", None)
    assert repaired_connections == base_connections

    controlled = [
        (row["from"], row["to"], row["linkIndex"])
        for row in repaired_connections
        if "linkIndex" in row
    ]
    assert controlled == [
        ("DOWNSTREAM", "RETURN_OUT", "0"),
        ("DOWNSTREAM", "PRIMARY_EXIT", "1"),
    ]

    edges = ET.fromstring(repaired["edges.edg.xml"])
    assert {row.attrib["id"]: float(row.attrib["length"]) for row in edges} == {
        "SOURCE": 100.0,
        "UPSTREAM": 100.0,
        "DOWNSTREAM": 100.0,
        "RETURN_OUT": 50.0,
        "RETURN_IN": 50.0,
        "PRIMARY_EXIT": 100.0,
    }
    routes = ET.fromstring(repaired["routes.rou.xml"])
    vehicle_type = next(row for row in routes if row.tag == "vType")
    assert vehicle_type.attrib["length"] == "5.0"
    assert vehicle_type.attrib["minGap"] == "7.0"
    assert vehicle_type.attrib["tau"] == "0.6"
    assert vehicle_type.attrib["sigma"] == "0.0"
    assert design.classify_cascade is legacy.classify_cascade
    assert design.persistent_intervals is legacy.persistent_intervals


def _observations() -> list[dict]:
    rows: list[dict] = []
    for point in design.calibration_points():
        green = point.primary_green_seconds
        if green <= 0.6:
            service = 0.4
        elif green <= 1.0:
            service = 0.6
        elif green <= 1.4:
            service = 0.7
        elif green <= 3.2:
            service = 1.2
        elif green <= 3.6:
            service = 1.3
        else:
            service = 1.5
        rows.append(
            {
                "point_id": point.point_id,
                "primary_green_seconds": green,
                "primary_crossings": round(service * 120),
                "service_vehicles_per_cycle": service,
                "technically_valid": True,
                "road_traffic_physical_warning_count": 0,
                "executed_simulation_steps": 6500,
            }
        )
    return rows


def test_new_21_point_grid_and_strict_plateau_brackets_do_not_reuse_old_mapping() -> None:
    assert [point.primary_green_seconds for point in design.calibration_points()] == [
        round(index * 0.2, 10) for index in range(1, 22)
    ]
    assert all(point.primary_green_seconds > 0.0 for point in design.calibration_points())
    source = inspect.getsource(design.select_observed_service_brackets)
    assert "FROZEN_CAPACITY_CROSSINGS" not in source

    selected = design.select_observed_service_brackets(_observations())
    assert selected[0.5][design.EnvelopeSide.LOWER]["primary_green_seconds"] == 1.0
    assert selected[0.5][design.EnvelopeSide.UPPER]["primary_green_seconds"] == 1.2
    assert selected[0.0][design.EnvelopeSide.LOWER]["primary_green_seconds"] == 3.2
    assert selected[0.0][design.EnvelopeSide.UPPER]["primary_green_seconds"] == 3.4
    assert [case.case_id for case in design.no_event_case_matrix(selected)] == [
        "PHI000_D030_NO_EVENT_LOWER",
        "PHI000_D030_NO_EVENT_UPPER",
        "PHI050_D030_NO_EVENT_LOWER",
        "PHI050_D030_NO_EVENT_UPPER",
    ]

    incomplete = _observations()[:-1]
    with pytest.raises(ValueError, match="21-point"):
        design.select_observed_service_brackets(incomplete)


def test_all_warning_lines_are_classified_and_unknown_warning_fails_closed() -> None:
    diagnostics = design.classify_diagnostic_lines(
        [
            "Warning: SUMO_HOME is not set; schema validation is disabled.",
            "Warning: Vehicle 'x' performs emergency braking on lane 'DOWNSTREAM_0'.",
            "Warning: Missing green phase for tlLogic 'C'.",
            "Warning: completely novel diagnostic from SUMO.",
            "Warning: XML validation failed for an input document.",
            "Error: route file could not be loaded.",
            "Fatal: simulation aborted.",
        ]
    )
    assert diagnostics["warning_line_count"] == 5
    assert diagnostics["classified_warning_line_count"] == 5
    assert diagnostics["all_warnings_classified"] is True
    assert diagnostics["road_traffic_physical_warning_count"] == 4
    assert diagnostics["category_counts"] == {
        "EMERGENCY_BRAKING": 1,
        "ENVIRONMENT_OR_XML_VALIDATION": 1,
        "OTHER_ROAD_TRAFFIC_WARNING": 2,
        "SIGNAL_PROGRAM": 1,
    }
    assert diagnostics["error_line_count"] == 1
    assert diagnostics["fatal_line_count"] == 1


class _Phase:
    def __init__(self, state: str):
        self.state = state


class _Logic:
    def __init__(self, states: list[str]):
        self.phases = [_Phase(state) for state in states]


class _TrafficLight:
    def getControlledLinks(self, _tls_id: str):
        return (
            (("DOWNSTREAM_0", "RETURN_OUT_0", ""),),
            (("DOWNSTREAM_0", "PRIMARY_EXIT_0", ""),),
        )

    def getRedYellowGreenState(self, _tls_id: str) -> str:
        return "Gr"

    def getAllProgramLogics(self, _tls_id: str):
        return (_Logic(["GG", "Gy", "Gr"]),)


class _Connection:
    trafficlight = _TrafficLight()


def test_runtime_guard_requires_two_link_order_and_all_static_states() -> None:
    runner._validate_tls_program(
        _Connection(),
        (
            (("DOWNSTREAM_0", "RETURN_OUT_0"),),
            (("DOWNSTREAM_0", "PRIMARY_EXIT_0"),),
        ),
    )
    bad = _Connection()
    bad.trafficlight = _TrafficLight()
    bad.trafficlight.getRedYellowGreenState = lambda _tls_id: "GGr"
    with pytest.raises(runner.PhysicalRecalibrationRunError, match="state length"):
        runner._validate_tls_program(
            bad,
            (
                (("DOWNSTREAM_0", "RETURN_OUT_0"),),
                (("DOWNSTREAM_0", "PRIMARY_EXIT_0"),),
            ),
        )


def _network_result(
    phi: float,
    side: design.EnvelopeSide,
    *,
    label: str = "K0",
    technical_valid: bool = True,
    warning_count: int = 0,
) -> dict:
    return {
        "case_id": f"PHI{int(phi * 100):03d}_D030_NO_EVENT_{side.value}",
        "planned_feedback_share": phi,
        "side": side.value,
        "technical_valid": technical_valid,
        "road_traffic_physical_warning_count": warning_count,
        "pre_event_classification": {"label": "K0"},
        "classification": {"label": label},
        "pre_event_source_queue_intervals": [],
        "source_queue_intervals": [],
        "executed_simulation_steps": 6000,
    }


def _four_network_results() -> list[dict]:
    return [
        _network_result(phi, side)
        for phi in design.TARGET_FEEDBACK_SHARES
        for side in design.EnvelopeSide
    ]


def test_root_cause_statuses_require_four_unique_technically_valid_arms() -> None:
    passed = design.root_cause_decision(_four_network_results())
    assert passed["status"] == "CORRECTED_MICROSCOPIC_BASELINE_PHYSICALLY_ADMISSIBLE"
    assert passed["future_event_design_eligible"] is True
    assert passed["ctm_transfer_authorized"] is False

    service_sensitive = _four_network_results()
    service_sensitive[2]["classification"] = {"label": "K1"}
    decision = design.root_cause_decision(service_sensitive)
    assert decision["status"] == "POST_CORRECTION_SERVICE_MARGIN_SENSITIVITY_SUPPORTED"
    assert decision["future_event_design_eligible"] is False

    duplicated = _four_network_results()
    duplicated[-1] = dict(duplicated[-2])
    assert design.root_cause_decision(duplicated)["status"] == "NO_EVENT_MATRIX_INCOMPLETE"

    warning = _four_network_results()
    warning[0]["road_traffic_physical_warning_count"] = 1
    assert (
        design.root_cause_decision(warning)["status"]
        == "MICROSCOPIC_PHYSICAL_VALIDITY_UNRESOLVED"
    )


def _arguments(output: Path, acknowledgement: str) -> argparse.Namespace:
    return argparse.Namespace(
        config=CONFIG_PATH,
        output_dir=output,
        sumo_binary="sumo",
        netconvert_binary="netconvert",
        server_execution_ack=acknowledgement,
    )


def _fresh_output(stem: str) -> Path:
    parent = ROOT / "artifacts" / "mock_test_outputs"
    parent.mkdir(parents=True, exist_ok=True)
    return parent / f"{stem}-{uuid.uuid4().hex}"


def test_server_ack_precedes_config_output_binary_compile_and_traffic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("forbidden-output")

    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("nothing may run before acknowledgement")

    monkeypatch.setattr(runner, "_load_config", forbidden)
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    with pytest.raises(runner.PhysicalRecalibrationRunError, match="acknowledgement"):
        runner.run_study(_arguments(output, "WRONG_ACK"))
    assert not output.exists()

    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    with pytest.raises(runner.PhysicalRecalibrationRunError, match="Linux server"):
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
    assert not output.exists()


def _valid_version(binary: str) -> dict:
    return {
        "command": binary,
        "return_code": 0,
        "first_line": f"Eclipse SUMO {binary} 1.25.0",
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


def _mock_witness(*_: object, **__: object) -> dict:
    return {
        "technical_valid": True,
        "road_traffic_physical_warning_count": 0,
        "executed_simulation_steps": 1000,
    }


def _mock_calibration(point: design.CalibrationPoint, *_: object, **__: object) -> dict:
    green = point.primary_green_seconds
    if green <= 1.0:
        crossings = 72
    elif green <= 3.2:
        crossings = 150
    else:
        crossings = 156
    return {
        "point_id": point.point_id,
        "primary_green_seconds": green,
        "primary_crossings": crossings,
        "service_vehicles_per_cycle": crossings / 120.0,
        "technically_valid": True,
        "road_traffic_physical_warning_count": 0,
        "executed_simulation_steps": 6500,
    }


def _mock_no_event(case: design.NoEventCase, *_: object, **__: object) -> dict:
    return _network_result(case.planned_feedback_share, case.side)


def test_mocked_runner_executes_26_runs_and_exact_161500_step_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("complete")
    call_order: list[str] = []

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_binary_version", _valid_version)
    monkeypatch.setattr(runner, "_compile_assets", lambda *args, **kwargs: _zero_diagnostics())
    monkeypatch.setattr(
        runner,
        "_execute_technical_witness",
        lambda *args, **kwargs: (call_order.append("WITNESS") or _mock_witness()),
    )

    def calibration(point: design.CalibrationPoint, *args: object, **kwargs: object) -> dict:
        call_order.append(point.point_id)
        return _mock_calibration(point, *args, **kwargs)

    def network(case: design.NoEventCase, *args: object, **kwargs: object) -> dict:
        call_order.append(case.case_id)
        return _mock_no_event(case, *args, **kwargs)

    monkeypatch.setattr(runner, "_execute_calibration_point", calibration)
    monkeypatch.setattr(runner, "_execute_no_event_case", network)

    assert (
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
        == 0
    )
    assert len(call_order) == 26
    assert call_order[0] == "WITNESS"
    assert call_order[1:22] == [point.point_id for point in design.calibration_points()]
    assert call_order[22:] == [
        "PHI000_D030_NO_EVENT_LOWER",
        "PHI000_D030_NO_EVENT_UPPER",
        "PHI050_D030_NO_EVENT_LOWER",
        "PHI050_D030_NO_EVENT_UPPER",
    ]
    assert {path.name for path in output.iterdir()} == {
        "run.log",
        "run-summary.json",
        "traffic-errors.log",
    }
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "CORRECTED_MICROSCOPIC_BASELINE_PHYSICALLY_ADMISSIBLE"
    assert summary["claim_authorized"] is False
    assert summary["ctm_transfer_authorized"] is False
    assert summary["budget"]["executed"] == {
        "technical_witness_run_count": 1,
        "technical_witness_sumo_steps": 1000,
        "post_yellow_calibration_run_count": 21,
        "post_yellow_calibration_sumo_steps": 136500,
        "no_event_network_run_count": 4,
        "no_event_network_sumo_steps": 24000,
        "total_run_count": 26,
        "total_sumo_steps": 161500,
    }


def test_warning_or_technical_failure_stops_before_recalibration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("witness-stop")
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_binary_version", _valid_version)
    monkeypatch.setattr(runner, "_compile_assets", lambda *args, **kwargs: _zero_diagnostics())
    monkeypatch.setattr(
        runner,
        "_execute_technical_witness",
        lambda *args, **kwargs: {
            "technical_valid": False,
            "road_traffic_physical_warning_count": 1,
            "executed_simulation_steps": 1000,
        },
    )
    assert (
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
        == 2
    )
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "TECHNICAL_WITNESS_FAILED"
    assert summary["budget"]["executed"]["total_run_count"] == 1
    assert summary["budget"]["executed"]["total_sumo_steps"] == 1000


def test_calibration_warning_stops_before_second_point_and_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("calibration-stop")
    calibration_calls: list[str] = []
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_binary_version", _valid_version)
    monkeypatch.setattr(runner, "_compile_assets", lambda *args, **kwargs: _zero_diagnostics())
    monkeypatch.setattr(runner, "_execute_technical_witness", _mock_witness)

    def invalid_first(point: design.CalibrationPoint, *_: object, **__: object) -> dict:
        calibration_calls.append(point.point_id)
        row = _mock_calibration(point)
        row["technically_valid"] = False
        row["road_traffic_physical_warning_count"] = 1
        return row

    monkeypatch.setattr(runner, "_execute_calibration_point", invalid_first)
    assert (
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
        == 2
    )
    assert calibration_calls == ["g01"]
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "POST_YELLOW_CALIBRATION_PHYSICAL_VALIDITY_FAILED"
    assert summary["budget"]["executed"]["total_run_count"] == 2
    assert summary["budget"]["executed"]["total_sumo_steps"] == 7500


def test_non_k0_without_warning_completes_all_four_scientific_arms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("non-k0-complete")
    network_calls: list[str] = []
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_binary_version", _valid_version)
    monkeypatch.setattr(runner, "_compile_assets", lambda *args, **kwargs: _zero_diagnostics())
    monkeypatch.setattr(runner, "_execute_technical_witness", _mock_witness)
    monkeypatch.setattr(runner, "_execute_calibration_point", _mock_calibration)

    def scientific_result(
        case: design.NoEventCase, *_: object, **__: object
    ) -> dict:
        network_calls.append(case.case_id)
        label = (
            "K1"
            if case.planned_feedback_share == 0.0
            and case.side is design.EnvelopeSide.LOWER
            else "K0"
        )
        return _network_result(case.planned_feedback_share, case.side, label=label)

    monkeypatch.setattr(runner, "_execute_no_event_case", scientific_result)
    assert (
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
        == 2
    )
    assert network_calls == [
        "PHI000_D030_NO_EVENT_LOWER",
        "PHI000_D030_NO_EVENT_UPPER",
        "PHI050_D030_NO_EVENT_LOWER",
        "PHI050_D030_NO_EVENT_UPPER",
    ]
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "POST_CORRECTION_SERVICE_MARGIN_SENSITIVITY_SUPPORTED"
    assert summary["budget"]["executed"]["total_sumo_steps"] == 161500


def test_runner_forbids_local_traffic_large_outputs_and_warning_suppression() -> None:
    tree = ast.parse(RUNNER_PATH.read_text(encoding="utf-8"))
    imports = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert "traci" not in imports
    source = RUNNER_PATH.read_text(encoding="utf-8")
    for suffix in (".csv", ".npz", ".npy", ".ckpt", "trace.jsonl"):
        assert suffix not in source
    assert '"--no-warnings"' not in source
    assert '"--no-internal-links"' in source
    assert _config()["execution_policy"]["allowed_output_files"] == [
        "run.log",
        "run-summary.json",
        "traffic-errors.log",
    ]
    assert design.MAXIMUM_RUN_COUNT == 26
    assert design.MAXIMUM_SUMO_STEPS == 161500
