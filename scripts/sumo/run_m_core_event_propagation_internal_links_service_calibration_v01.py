#!/usr/bin/env python3
"""Run the fresh server-only internal-links PRIMARY service calibration."""

from __future__ import annotations

import argparse
import importlib
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Mapping, TextIO


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import (  # noqa: E402
    event_propagation_internal_links_service_calibration_v01 as design,
)
from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as prior  # noqa: E402
from cascade_pinn.sumo import event_propagation_service_mapping_v01 as mapping  # noqa: E402


class InternalLinksServiceCalibrationRunError(RuntimeError):
    """The calibration cannot produce an interpretable service account."""


def _compact_json(value: Any) -> str:
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _write_json(path: Path, value: Any) -> None:
    path.write_text(_compact_json(value) + "\n", encoding="utf-8")


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    handle.write(_compact_json({"event": event, **fields}) + "\n")
    handle.flush()


def _require_server_execution(server_execution_ack: str) -> None:
    """Run before config reads, output creation, imports, or binary calls."""

    if platform.system() != "Linux":
        raise InternalLinksServiceCalibrationRunError(
            "traffic evolution is restricted to the declared Linux server"
        )
    if server_execution_ack != design.REQUIRED_SERVER_ACKNOWLEDGEMENT:
        raise InternalLinksServiceCalibrationRunError(
            "the explicit server-execution acknowledgement is absent"
        )


def _load_config(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise InternalLinksServiceCalibrationRunError("config root must be an object")
    return value


def _validate_config(config: Mapping[str, Any]) -> None:
    policy = config["execution_policy"]
    prerequisite = config["prerequisite"]
    estimand = config["calibration_estimand"]
    internal = config["internal_links_contract"]
    traffic = config["unchanged_vehicle_demand_and_signal"]
    grid = config["prospective_grid"]
    observation = config["observation"]
    validity = config["technical_validity"]
    budget = config["budget"]
    checks = {
        "design_id": config.get("design_id") == design.DESIGN_ID,
        "server_only": policy.get("execution_location")
        == "GPU2_SUMO_1_25_SERVER_ONLY",
        "server_ack": policy.get("required_server_acknowledgement")
        == design.REQUIRED_SERVER_ACKNOWLEDGEMENT,
        "sumo_home": policy.get("required_sumo_home") == design.REQUIRED_SUMO_HOME,
        "outputs": policy.get("allowed_output_files")
        == ["run.log", "run-summary.json", "traffic-errors.log"],
        "local_forbidden": policy.get("local_traffic_execution_forbidden") is True,
        "warning_suppression_forbidden": policy.get(
            "warning_suppression_forbidden"
        )
        is True,
        "machine_not_replicate": policy.get("machine_role")
        == "NUMERICAL_EXECUTION_ENVIRONMENT_NOT_STATISTICAL_REPLICATE",
        "witness_authorized": prerequisite.get(
            "fresh_service_calibration_design_authorized"
        )
        is True,
        "witness_status": prerequisite.get("required_status")
        == "INTERNAL_LINKS_WITNESS_TECHNICALLY_ADMISSIBLE",
        "old_rows_forbidden": prerequisite.get(
            "prior_21_point_observations_reusable"
        )
        is False,
        "primary_only": estimand.get("movement") == "PRIMARY_ONLY",
        "isolated_capacity_stream": estimand.get("network")
        == "UNCHANGED_ISOLATED_ALL_PRIMARY_SATURATION_NETWORK",
        "passage_measure": estimand.get("passage_measure")
        == "APPROACH_TO_PRIMARY_INTERNAL_LANE",
        "ordinal_identity": estimand.get("passage_identity")
        == "VEHICLE_ID_PLUS_WITHIN_VEHICLE_PASSAGE_ORDINAL",
        "default_internal_links": internal.get("netconvert_setting")
        == "OMIT_NO_INTERNAL_LINKS_OPTION_USE_DEFAULT_FALSE",
        "internal_scope": internal.get("scope")
        == "ALL_JUNCTIONS_IN_THE_CALIBRATION_NETWORK",
        "vehicle_count": traffic.get("source_vehicle_count")
        == mapping.SOURCE_VEHICLE_COUNT,
        "headway": traffic.get("source_headway_seconds")
        == mapping.SOURCE_HEADWAY_SECONDS,
        "departure_end": traffic.get("source_departure_end_seconds_exclusive")
        == mapping.SOURCE_DEPARTURE_END_SECONDS,
        "approach_lanes": traffic.get("approach_lanes") == 1,
        "approach_length": traffic.get("approach_length_m") == 400.0,
        "outgoing_length": traffic.get("outgoing_length_m") == 100.0,
        "speed": traffic.get("free_flow_speed_mps")
        == mapping.FREE_FLOW_SPEED_MPS,
        "vehicle_length": traffic.get("vehicle_length_m") == 5.0,
        "minimum_gap": traffic.get("minimum_gap_m") == 7.0,
        "tau": traffic.get("tau_seconds") == 0.6,
        "sigma": traffic.get("sigma") == 0.0,
        "acceleration": traffic.get("acceleration_mps2") == 2.0,
        "deceleration": traffic.get("deceleration_mps2") == 4.5,
        "emergency_deceleration": traffic.get("emergency_deceleration_mps2")
        == 9.0,
        "cycle": traffic.get("cycle_seconds") == design.SERVICE_CYCLE_SECONDS,
        "step": traffic.get("simulation_step_seconds") == design.STEP_SECONDS,
        "yellow": traffic.get("dynamic_yellow_seconds") == design.YELLOW_SECONDS,
        "states": traffic.get("static_program_states") == ["GG", "Gy", "Gr"],
        "return_green": traffic.get("return_movement_state")
        == "CONTINUOUS_GREEN",
        "seed": traffic.get("random_seed") == mapping.RANDOM_SEED,
        "grid_decision": grid.get("decision") == "RETAIN_21_POINT_GRID",
        "grid": grid.get("green_seconds") == list(design.GREEN_SECONDS),
        "strict_zero": grid.get("zero_green_rule")
        == "ANALYTIC_STRICT_ZERO_NO_SUMO_RUN",
        "no_grid_extension": grid.get("post_result_grid_extension_allowed") is False,
        "targets": grid.get("target_service_vehicles_per_cycle_by_phi")
        == {"0.0": 1.25, "0.5": 0.625},
        "warmup": observation.get("warmup_seconds") == design.WARMUP_SECONDS,
        "cycles": observation.get("observation_cycles")
        == design.OBSERVATION_CYCLES,
        "observation_end": observation.get("observation_end_seconds")
        == design.OBSERVATION_END_SECONDS,
        "clearance": observation.get("clearance_tail_seconds")
        == design.CLEARANCE_TAIL_SECONDS,
        "run_end": observation.get("run_end_seconds") == design.RUN_END_SECONDS,
        "steps_per_run": observation.get("steps_per_run") == design.STEPS_PER_RUN,
        "saturated_samples": observation.get(
            "required_saturated_cycle_starts_per_run"
        )
        == design.OBSERVATION_CYCLES,
        "validity_steps": validity.get("executed_simulation_steps")
        == design.STEPS_PER_RUN,
        "validity_warning": validity.get("road_traffic_physical_warning_count")
        == 0,
        "validity_error": validity.get("error_line_count") == 0,
        "validity_fatal": validity.get("fatal_line_count") == 0,
        "validity_collision": validity.get("collision_vehicle_count") == 0,
        "validity_teleport": validity.get("teleport_vehicle_count") == 0,
        "validity_ledger": validity.get("maximum_vehicle_ledger_residual") == 0,
        "validity_readback": validity.get("signal_readback_mismatch_count") == 0,
        "validity_return": validity.get("return_internal_entry_count") == 0,
        "validity_unpaired": validity.get("unpaired_primary_completion_count")
        == 0,
        "validity_pending": validity.get(
            "pending_observed_primary_passage_count_at_end"
        )
        == 0,
        "validity_completed": validity.get(
            "primary_internal_entries_equal_completed_observed_primary_passages"
        )
        is True,
        "validity_monotone": validity.get(
            "service_staircase_monotone_in_green"
        )
        is True,
        "budget": {
            "sumo_version_probe_invocations": budget.get(
                "sumo_version_probe_invocation_count"
            ),
            "netconvert_version_probe_invocations": budget.get(
                "netconvert_version_probe_invocation_count"
            ),
            "network_compilation_invocations": budget.get(
                "network_compilation_invocation_count"
            ),
            "traffic_run_count": budget.get("traffic_run_count"),
            "sumo_steps": budget.get("maximum_sumo_steps"),
            "signal_commands": budget.get("maximum_signal_commands"),
            "signal_readbacks": budget.get("maximum_signal_readbacks"),
            "cycle_start_saturation_samples": budget.get(
                "maximum_cycle_start_saturation_samples"
            ),
            "planned_vehicle_passage_records": budget.get(
                "maximum_planned_vehicle_passage_records"
            ),
            "active_vehicle_state_observations_upper_bound": budget.get(
                "maximum_active_vehicle_state_observations_upper_bound"
            ),
        }
        == design.planned_budget(),
        "no_replicates": budget.get("statistical_replicate_count") == 0,
        "machine_replication": budget.get("machine_replication_claimed") is False,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise InternalLinksServiceCalibrationRunError(
            f"config differs from executable design: {failed}"
        )


def _validate_sumo_home(
    config: Mapping[str, Any], *, sumo_binary: str, netconvert_binary: str
) -> Path:
    required = Path(config["execution_policy"]["required_sumo_home"])
    configured = os.environ.get("SUMO_HOME")
    if configured is None or Path(configured) != required:
        raise InternalLinksServiceCalibrationRunError(
            f"SUMO_HOME must equal the frozen server root: {required}"
        )
    expected_sumo = required / "bin" / "sumo"
    expected_netconvert = required / "bin" / "netconvert"
    expected_traci = required / "tools" / "traci" / "__init__.py"
    missing = [
        str(path)
        for path in (expected_sumo, expected_netconvert, expected_traci)
        if not path.is_file()
    ]
    if missing:
        raise InternalLinksServiceCalibrationRunError(
            f"SUMO_HOME lacks the required SUMO 1.25 structure: {missing}"
        )
    if Path(sumo_binary) != expected_sumo or Path(netconvert_binary) != expected_netconvert:
        raise InternalLinksServiceCalibrationRunError(
            "SUMO and netconvert arguments must name binaries under SUMO_HOME"
        )
    tools = str(required / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    return required


def _binary_version(binary: str) -> dict[str, Any]:
    completed = subprocess.run(
        [binary, "--version"],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    lines = (completed.stdout or completed.stderr).splitlines()
    return {
        "command": binary,
        "return_code": completed.returncode,
        "first_line": lines[0] if lines else "",
    }


def _reports_sumo_125(version: Mapping[str, Any]) -> bool:
    return int(version["return_code"]) == 0 and str(
        version["first_line"]
    ).strip().endswith(" 1.25.0")


def _append_diagnostics(path: Path, label: str, text: str) -> dict[str, Any]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    with path.open("ab") as stream:
        stream.write(f"=== {label} BEGIN ===\n".encode("utf-8"))
        stream.write(normalized.encode("utf-8", errors="replace"))
        if normalized and not normalized.endswith("\n"):
            stream.write(b"\n")
        stream.write(f"=== {label} END ===\n".encode("utf-8"))
    return prior.classify_diagnostic_lines(normalized.splitlines())


def _begin_traffic_diagnostics(path: Path, label: str) -> int:
    with path.open("ab") as stream:
        stream.write(f"=== {label} BEGIN ===\n".encode("utf-8"))
    return path.stat().st_size


def _finish_traffic_diagnostics(path: Path, label: str, start: int) -> dict[str, Any]:
    end = path.stat().st_size
    payload = path.read_bytes()[start:end].decode("utf-8", errors="replace")
    with path.open("ab") as stream:
        stream.write(f"=== {label} END ===\n".encode("utf-8"))
    return prior.classify_diagnostic_lines(payload.splitlines())


def _all_diagnostics(path: Path) -> dict[str, Any]:
    return prior.classify_diagnostic_lines(
        path.read_text(encoding="utf-8", errors="replace").splitlines()
    )


def _write_sumo_stderr_wrapper(directory: Path) -> Path:
    path = directory / "sumo_stderr_wrapper.py"
    path.write_text(
        "#!/usr/bin/env python3\n"
        "import os\n"
        "import sys\n"
        "binary, diagnostics, *arguments = sys.argv[1:]\n"
        "fd = os.open(diagnostics, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)\n"
        "os.dup2(fd, 2)\n"
        "os.close(fd)\n"
        "os.execvp(binary, [binary, *arguments])\n",
        encoding="utf-8",
        newline="\n",
    )
    return path


def _sumo_command(
    wrapper: Path,
    sumo_binary: str,
    diagnostics_path: Path,
    config_path: Path,
) -> list[str]:
    return [
        sys.executable,
        str(wrapper),
        sumo_binary,
        str(diagnostics_path),
        "-c",
        str(config_path),
        "--step-length",
        str(design.STEP_SECONDS),
        "--begin",
        "0",
        "--end",
        str(design.RUN_END_SECONDS),
        "--time-to-teleport",
        "-1",
        "--collision.action",
        "warn",
        "--no-step-log",
        "true",
        "--duration-log.disable",
        "true",
        "--quit-on-end",
        "true",
    ]


def _netconvert_command(netconvert_binary: str) -> list[str]:
    """Compile with SUMO's default internal-links setting."""

    return [
        netconvert_binary,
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


def _inspect_compiled_network(root: ET.Element) -> dict[str, Any]:
    junction_c = next(
        (row for row in root.findall("junction") if row.attrib.get("id") == design.TLS_ID),
        None,
    )
    if junction_c is None or junction_c.attrib.get("type") != "traffic_light":
        raise InternalLinksServiceCalibrationRunError(
            "compiled junction C is not a traffic light"
        )
    lane_to_edge = {
        lane.attrib["id"]: str(edge.attrib["id"])
        for edge in root.findall("edge")
        if edge.attrib.get("function") == "internal"
        and edge.attrib.get("id", "").startswith(":C")
        for lane in edge.findall("lane")
    }
    if not lane_to_edge:
        raise InternalLinksServiceCalibrationRunError(
            "compiled calibration network has no C internal lane"
        )
    expected = {mapping.RETURN_EDGE_ID: "0", mapping.PRIMARY_EDGE_ID: "1"}
    connections = [
        row
        for row in root.findall("connection")
        if row.attrib.get("from") == "APPROACH"
        and row.attrib.get("to") in expected
    ]
    if len(connections) != 2:
        raise InternalLinksServiceCalibrationRunError(
            "compiled C does not expose exactly RETURN and PRIMARY movements"
        )
    for row in connections:
        target = str(row.attrib["to"])
        if row.attrib.get("tl") != design.TLS_ID or row.attrib.get("linkIndex") != expected[target]:
            raise InternalLinksServiceCalibrationRunError(
                "compiled C controlled-link indices differ from RETURN/PRIMARY"
            )
    via_by_target = {
        str(row.attrib["to"]): str(row.attrib.get("via", "")) for row in connections
    }
    if any(via not in lane_to_edge for via in via_by_target.values()):
        raise InternalLinksServiceCalibrationRunError(
            "both C movements must name compiled internal via lanes"
        )
    junction_internal = set(junction_c.attrib.get("intLanes", "").split())
    if not set(via_by_target.values()) <= junction_internal:
        raise InternalLinksServiceCalibrationRunError(
            "junction C intLanes omits a controlled movement via lane"
        )
    return {
        "C_internal_lane_ids": sorted(lane_to_edge),
        "C_internal_edge_by_lane": dict(sorted(lane_to_edge.items())),
        "C_via_lane_by_target_edge": dict(sorted(via_by_target.items())),
    }


def _compile_assets(
    directory: Path,
    *,
    netconvert_binary: str,
    diagnostics_path: Path,
) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=False)
    for name, content in design.calibration_plain_xml_assets().items():
        (directory / name).write_text(content, encoding="utf-8", newline="\n")
    completed = subprocess.run(
        _netconvert_command(netconvert_binary),
        cwd=directory,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    diagnostics = _append_diagnostics(
        diagnostics_path,
        "NETCONVERT INTERNAL_LINKS_SERVICE_CALIBRATION",
        (completed.stdout or "") + (completed.stderr or ""),
    )
    network_path = directory / "network.net.xml"
    if completed.returncode != 0 or not network_path.is_file():
        raise InternalLinksServiceCalibrationRunError(
            f"netconvert failed with return code {completed.returncode}"
        )
    if (
        diagnostics["warning_line_count"]
        or diagnostics["error_line_count"]
        or diagnostics["fatal_line_count"]
    ):
        raise InternalLinksServiceCalibrationRunError(
            "netconvert emitted a warning, error, or fatal diagnostic"
        )
    return {
        "diagnostics": diagnostics,
        **_inspect_compiled_network(ET.parse(network_path).getroot()),
    }


def _controlled_links(connection: Any) -> tuple[tuple[tuple[str, str], ...], ...]:
    return tuple(
        tuple((str(link[0]), str(link[1])) for link in group)
        for group in connection.trafficlight.getControlledLinks(design.TLS_ID)
    )


def _command_signal_and_readback(
    connection: Any,
    state: str,
    account: dict[str, Any],
) -> None:
    """Count only signal operations that actually returned from TraCI."""

    connection.trafficlight.setRedYellowGreenState(design.TLS_ID, state)
    account["signal_commands"] += 1
    account["commanded_state_counts"][state] += 1
    observed = connection.trafficlight.getRedYellowGreenState(design.TLS_ID)
    account["signal_readbacks"] += 1
    if observed != state:
        account["readback_mismatches"] += 1
        raise InternalLinksServiceCalibrationRunError(
            "calibration traffic-light readback mismatch"
        )


def _read_vehicle_lane_id(
    connection: Any,
    vehicle_id: str,
    account: dict[str, int],
) -> str:
    """Count a vehicle-state observation only after TraCI returns it."""

    lane_id = str(connection.vehicle.getLaneID(vehicle_id))
    account["active_vehicle_state_observations"] += 1
    return lane_id


def _validate_runtime(
    connection: Any, compiled_contract: Mapping[str, Any]
) -> dict[str, str]:
    lanes = set(connection.lane.getIDList())
    required_external = {
        design.APPROACH_LANE_ID,
        design.PRIMARY_EXIT_LANE_ID,
        design.RETURN_EXIT_LANE_ID,
    }
    internal_lanes = set(compiled_contract["C_internal_lane_ids"])
    if not required_external <= lanes:
        raise InternalLinksServiceCalibrationRunError(
            f"runtime lacks external calibration lanes: {sorted(required_external - lanes)}"
        )
    if not internal_lanes <= lanes:
        raise InternalLinksServiceCalibrationRunError(
            f"runtime lacks compiled C internal lanes: {sorted(internal_lanes - lanes)}"
        )
    edge_by_lane = compiled_contract["C_internal_edge_by_lane"]
    via_by_target = compiled_contract["C_via_lane_by_target_edge"]
    for via_lane in via_by_target.values():
        if str(connection.lane.getEdgeID(via_lane)) != str(edge_by_lane[via_lane]):
            raise InternalLinksServiceCalibrationRunError(
                f"runtime internal edge mismatch for {via_lane}"
            )
        if float(connection.lane.getLength(via_lane)) <= (
            mapping.FREE_FLOW_SPEED_MPS * design.STEP_SECONDS
        ):
            raise InternalLinksServiceCalibrationRunError(
                f"C internal lane is too short for stepwise passage accounting: {via_lane}"
            )
    links = connection.lane.getLinks(design.APPROACH_LANE_ID, extended=True)
    for target_edge, target_lane in (
        (mapping.RETURN_EDGE_ID, design.RETURN_EXIT_LANE_ID),
        (mapping.PRIMARY_EDGE_ID, design.PRIMARY_EXIT_LANE_ID),
    ):
        via = via_by_target[target_edge]
        matching = [
            row
            for row in links
            if len(row) == 8 and str(row[0]) == target_lane and str(row[4]) == via
        ]
        if len(matching) != 1:
            raise InternalLinksServiceCalibrationRunError(
                f"runtime C link contract differs for {target_edge}"
            )
    expected_links = (
        ((design.APPROACH_LANE_ID, design.RETURN_EXIT_LANE_ID),),
        ((design.APPROACH_LANE_ID, design.PRIMARY_EXIT_LANE_ID),),
    )
    if _controlled_links(connection) != expected_links:
        raise InternalLinksServiceCalibrationRunError(
            "controlled-link order differs from RETURN/PRIMARY"
        )
    current = str(connection.trafficlight.getRedYellowGreenState(design.TLS_ID))
    if len(current) != 2:
        raise InternalLinksServiceCalibrationRunError(
            "traffic-light state length is not two"
        )
    states = {
        str(phase.state)
        for logic in connection.trafficlight.getAllProgramLogics(design.TLS_ID)
        for phase in getattr(logic, "phases", ())
    }
    if not {"GG", "Gy", "Gr"} <= states:
        raise InternalLinksServiceCalibrationRunError(
            "static C programme lacks GG/Gy/Gr"
        )
    return {
        "PRIMARY": via_by_target[mapping.PRIMARY_EDGE_ID],
        "RETURN": via_by_target[mapping.RETURN_EDGE_ID],
    }


def _due_vehicle_count(time_seconds: float) -> int:
    if time_seconds < 0.0:
        return 0
    return min(
        mapping.SOURCE_VEHICLE_COUNT,
        int(math.floor((time_seconds + 1e-9) / mapping.SOURCE_HEADWAY_SECONDS)) + 1,
    )


def _execute_calibration_point(
    point: design.CalibrationPoint,
    assets_directory: Path,
    *,
    compiled_contract: Mapping[str, Any],
    sumo_binary: str,
    wrapper: Path,
    diagnostics_path: Path,
) -> dict[str, Any]:
    traci = importlib.import_module("traci")
    planned_ids = {
        f"passage_{index:05d}"
        for index in range(1, mapping.SOURCE_VEHICLE_COUNT + 1)
    }
    label = f"internal-links-service-{point.point_id}-{os.getpid()}"
    diagnostic_label = f"SUMO INTERNAL_LINKS_SERVICE_{point.point_id}"
    start = _begin_traffic_diagnostics(diagnostics_path, diagnostic_label)
    connection: Any | None = None
    departed: set[str] = set()
    arrived: set[str] = set()
    collisions: set[str] = set()
    teleports: set[str] = set()
    previous_lane: dict[str, str] = {}
    passage_count_by_vehicle: dict[str, int] = {}
    active_passage_by_vehicle: dict[str, tuple[str, int]] = {}
    observed_entry_keys: set[tuple[str, int]] = set()
    completed_entry_keys: set[tuple[str, int]] = set()
    primary_internal_entries_total = 0
    return_internal_entries = 0
    unmeasured_primary_entries = 0
    unpaired_primary_completions = 0
    cycle_samples = 0
    saturated_cycle_samples = 0
    signal_account = {
        "signal_commands": 0,
        "signal_readbacks": 0,
        "readback_mismatches": 0,
        "commanded_state_counts": {"GG": 0, "Gy": 0, "Gr": 0},
    }
    maximum_ledger_residual = 0
    vehicle_state_account = {"active_vehicle_state_observations": 0}
    executed_steps = 0
    runtime_error: str | None = None
    runtime_via: dict[str, str] = {}
    try:
        traci.start(
            _sumo_command(
                wrapper,
                sumo_binary,
                diagnostics_path,
                assets_directory / "mapping.sumocfg",
            ),
            label=label,
            stdout=subprocess.DEVNULL,
        )
        connection = traci.getConnection(label)
        runtime_via = _validate_runtime(connection, compiled_contract)
        while connection.simulation.getTime() < design.RUN_END_SECONDS - 1e-9:
            before = float(connection.simulation.getTime())
            if (
                design.WARMUP_SECONDS - 1e-9
                <= before
                < design.OBSERVATION_END_SECONDS - 1e-9
            ):
                elapsed_steps = round(
                    (before - design.WARMUP_SECONDS) / design.STEP_SECONDS
                )
                cycle_steps = round(
                    design.SERVICE_CYCLE_SECONDS / design.STEP_SECONDS
                )
                if elapsed_steps % cycle_steps == 0:
                    occupied = bool(
                        connection.lane.getLastStepVehicleIDs(
                            design.APPROACH_LANE_ID
                        )
                    )
                    due_pending = _due_vehicle_count(before) - len(departed)
                    cycle_samples += 1
                    saturated_cycle_samples += int(occupied and due_pending > 0)
            state = design.commanded_signal_state(
                before, point.primary_green_seconds
            )
            _command_signal_and_readback(connection, state, signal_account)
            connection.simulationStep()
            executed_steps += 1
            now = float(connection.simulation.getTime())
            departed.update(connection.simulation.getDepartedIDList())
            arrived.update(connection.simulation.getArrivedIDList())
            collisions.update(connection.simulation.getCollidingVehiclesIDList())
            teleports.update(connection.simulation.getStartingTeleportIDList())
            teleports.update(connection.simulation.getEndingTeleportIDList())
            active = set(connection.vehicle.getIDList())
            if (departed | arrived | active) - planned_ids:
                raise InternalLinksServiceCalibrationRunError(
                    "calibration encountered an unknown vehicle"
                )
            residual = len(departed) - len(arrived) - len(active)
            maximum_ledger_residual = max(maximum_ledger_residual, abs(residual))
            if residual != 0 or not arrived <= departed or active & arrived:
                raise InternalLinksServiceCalibrationRunError(
                    "calibration vehicle ledger does not close"
                )
            for vehicle_id in active:
                lane_id = _read_vehicle_lane_id(
                    connection, vehicle_id, vehicle_state_account
                )
                previous = previous_lane.get(vehicle_id)
                transition = design.classify_primary_transition(
                    previous, lane_id, runtime_via["PRIMARY"]
                )
                if transition == "PRIMARY_INTERNAL_ENTRY":
                    primary_internal_entries_total += 1
                    passage_key = design.next_passage_key(
                        vehicle_id, passage_count_by_vehicle
                    )
                    if vehicle_id in active_passage_by_vehicle:
                        raise InternalLinksServiceCalibrationRunError(
                            "vehicle entered PRIMARY twice before completing its passage"
                        )
                    active_passage_by_vehicle[vehicle_id] = passage_key
                    if design.in_observation_window(now):
                        observed_entry_keys.add(passage_key)
                    else:
                        unmeasured_primary_entries += 1
                elif transition == "PRIMARY_EXIT_COMPLETION":
                    passage_key = active_passage_by_vehicle.pop(vehicle_id, None)
                    if passage_key in observed_entry_keys:
                        completed_entry_keys.add(passage_key)
                    else:
                        unpaired_primary_completions += 1
                if (
                    previous == design.APPROACH_LANE_ID
                    and lane_id == runtime_via["RETURN"]
                ):
                    return_internal_entries += 1
                previous_lane[vehicle_id] = lane_id
    except Exception as error:
        runtime_error = f"{type(error).__name__}: {error}"
    finally:
        if connection is not None:
            connection.close()
    diagnostics = _finish_traffic_diagnostics(
        diagnostics_path, diagnostic_label, start
    )
    pending_observed = observed_entry_keys - completed_entry_keys
    primary_entries = len(observed_entry_keys)
    completed_entries = len(completed_entry_keys)
    technical_valid = all(
        (
            runtime_error is None,
            executed_steps == design.STEPS_PER_RUN,
            cycle_samples == design.OBSERVATION_CYCLES,
            saturated_cycle_samples == design.OBSERVATION_CYCLES,
            signal_account["signal_commands"] == design.STEPS_PER_RUN,
            signal_account["signal_readbacks"] == design.STEPS_PER_RUN,
            signal_account["readback_mismatches"] == 0,
            not collisions,
            not teleports,
            maximum_ledger_residual == 0,
            diagnostics["road_traffic_physical_warning_count"] == 0,
            diagnostics["error_line_count"] == 0,
            diagnostics["fatal_line_count"] == 0,
            return_internal_entries == 0,
            unmeasured_primary_entries == 0,
            unpaired_primary_completions == 0,
            not pending_observed,
            primary_entries == completed_entries,
            primary_internal_entries_total == primary_entries,
        )
    )
    return {
        "point_id": point.point_id,
        "primary_green_seconds": point.primary_green_seconds,
        "dynamic_yellow_seconds": design.YELLOW_SECONDS,
        "fresh_internal_links_calibration": True,
        "passage_measure": "APPROACH_TO_PRIMARY_INTERNAL_LANE",
        "primary_internal_lane_id": runtime_via.get("PRIMARY"),
        "return_internal_lane_id": runtime_via.get("RETURN"),
        "primary_internal_entries": primary_entries,
        "primary_internal_entries_total": primary_internal_entries_total,
        "completed_observed_primary_passages": completed_entries,
        "return_internal_entry_count": return_internal_entries,
        "unmeasured_primary_entry_count": unmeasured_primary_entries,
        "unpaired_primary_completion_count": unpaired_primary_completions,
        "pending_observed_primary_passage_count_at_end": len(pending_observed),
        "maximum_passage_ordinal_by_vehicle": max(
            passage_count_by_vehicle.values(), default=0
        ),
        "service_vehicles_per_cycle": primary_entries / design.OBSERVATION_CYCLES,
        "cycle_start_sample_count": cycle_samples,
        "saturated_supply_cycle_start_count": saturated_cycle_samples,
        "commanded_signal_state_step_counts": signal_account[
            "commanded_state_counts"
        ],
        "signal_command_count": signal_account["signal_commands"],
        "signal_readback_count": signal_account["signal_readbacks"],
        "active_vehicle_state_observation_count": (
            vehicle_state_account["active_vehicle_state_observations"]
        ),
        "collision_vehicle_count": len(collisions),
        "teleport_vehicle_count": len(teleports),
        "maximum_vehicle_ledger_residual": maximum_ledger_residual,
        "signal_readback_mismatch_count": signal_account[
            "readback_mismatches"
        ],
        "road_traffic_physical_warning_count": diagnostics[
            "road_traffic_physical_warning_count"
        ],
        "diagnostics": diagnostics,
        "runtime_error": runtime_error,
        "executed_simulation_steps": executed_steps,
        "traffic_run_attempted": True,
        "technically_valid": technical_valid,
    }


def _executed_budget(observations: list[Mapping[str, Any]]) -> dict[str, int]:
    return {
        "sumo_version_probe_invocations": 1,
        "netconvert_version_probe_invocations": 1,
        "network_compilation_invocations": 1,
        "traffic_run_count": sum(
            int(row.get("traffic_run_attempted") is True) for row in observations
        ),
        "sumo_steps": sum(
            int(row.get("executed_simulation_steps", 0)) for row in observations
        ),
        "signal_commands": sum(
            int(row.get("signal_command_count", 0))
            for row in observations
        ),
        "signal_readbacks": sum(
            int(row.get("signal_readback_count", 0))
            for row in observations
        ),
        "cycle_start_saturation_samples": sum(
            int(row.get("cycle_start_sample_count", 0)) for row in observations
        ),
        "planned_vehicle_passage_records": (
            len(observations) * mapping.SOURCE_VEHICLE_COUNT
        ),
        "active_vehicle_state_observations": sum(
            int(row.get("active_vehicle_state_observation_count", 0))
            for row in observations
        ),
    }


def run_study(arguments: argparse.Namespace) -> int:
    _require_server_execution(arguments.server_execution_ack)
    config = _load_config(arguments.config.resolve())
    _validate_config(config)
    _validate_sumo_home(
        config,
        sumo_binary=arguments.sumo_binary,
        netconvert_binary=arguments.netconvert_binary,
    )
    sumo_version = _binary_version(arguments.sumo_binary)
    netconvert_version = _binary_version(arguments.netconvert_binary)
    if not _reports_sumo_125(sumo_version) or not _reports_sumo_125(
        netconvert_version
    ):
        raise InternalLinksServiceCalibrationRunError(
            "SUMO and netconvert must both report version 1.25.0"
        )

    output = arguments.output_dir.resolve()
    if output.exists():
        raise InternalLinksServiceCalibrationRunError(
            f"output directory already exists: {output}"
        )
    output.mkdir(parents=True, exist_ok=False)
    log_path = output / "run.log"
    summary_path = output / "run-summary.json"
    diagnostics_path = output / "traffic-errors.log"
    diagnostics_path.touch(exist_ok=False)
    started = time.perf_counter()
    observations: list[dict[str, Any]] = []
    compilation: dict[str, Any] | None = None
    assessment: dict[str, Any] = {
        "status": "RUN_NOT_STARTED",
        "passed": False,
        "service_brackets_available": False,
        "event_propagation_authorized": False,
        "claim_authorized": False,
        "selected_service_brackets": {},
    }

    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", design_id=design.DESIGN_ID)
        with tempfile.TemporaryDirectory(
            prefix=".scratch-mcore-internal-links-service-", dir=output
        ) as temporary:
            scratch = Path(temporary)
            wrapper = _write_sumo_stderr_wrapper(scratch)
            assets_directory = scratch / "calibration"
            compilation = _compile_assets(
                assets_directory,
                netconvert_binary=arguments.netconvert_binary,
                diagnostics_path=diagnostics_path,
            )
            for point in design.calibration_points():
                row = _execute_calibration_point(
                    point,
                    assets_directory,
                    compiled_contract=compilation,
                    sumo_binary=arguments.sumo_binary,
                    wrapper=wrapper,
                    diagnostics_path=diagnostics_path,
                )
                observations.append(row)
                _log(
                    log_handle,
                    "CALIBRATION_POINT_COMPLETED",
                    point_id=point.point_id,
                    technically_valid=row["technically_valid"],
                    primary_internal_entries=row["primary_internal_entries"],
                    service_vehicles_per_cycle=row["service_vehicles_per_cycle"],
                    executed_simulation_steps=row["executed_simulation_steps"],
                    road_traffic_physical_warning_count=row[
                        "road_traffic_physical_warning_count"
                    ],
                )
                if not row["technically_valid"]:
                    assessment = {
                        "status": "INTERNAL_LINKS_SERVICE_CALIBRATION_FAILED",
                        "reason": f"TECHNICAL_INVALIDITY_AT_{point.point_id}",
                        "passed": False,
                        "service_brackets_available": False,
                        "event_propagation_authorized": False,
                        "claim_authorized": False,
                        "selected_service_brackets": {},
                    }
                    break
            else:
                assessment = design.assess_complete_calibration(observations)
        _log(
            log_handle,
            "RUN_COMPLETED",
            status=assessment["status"],
            service_brackets_available=assessment[
                "service_brackets_available"
            ],
            event_propagation_authorized=False,
            claim_authorized=False,
        )

    executed = _executed_budget(observations)
    if (
        executed["traffic_run_count"] > design.RUN_COUNT
        or executed["sumo_steps"] > design.MAXIMUM_SUMO_STEPS
        or executed["signal_commands"] > design.MAXIMUM_SIGNAL_COMMANDS
        or executed["signal_readbacks"] > design.MAXIMUM_SIGNAL_READBACKS
        or executed["cycle_start_saturation_samples"]
        > design.MAXIMUM_CYCLE_START_SAMPLES
        or executed["active_vehicle_state_observations"]
        > design.MAXIMUM_ACTIVE_VEHICLE_STATE_OBSERVATIONS
    ):
        raise InternalLinksServiceCalibrationRunError(
            "the prospective calibration budget was exceeded"
        )
    summary = {
        "schema_version": config["schema_version"],
        "design_id": design.DESIGN_ID,
        "status": assessment["status"],
        "claim_authorized": False,
        "event_propagation_authorized": False,
        "service_brackets_available": assessment[
            "service_brackets_available"
        ],
        "environment": {
            "operating_system": platform.system(),
            "python_version": platform.python_version(),
            "sumo_home": os.environ.get("SUMO_HOME"),
            "sumo": sumo_version,
            "netconvert": netconvert_version,
            "machine_role": config["execution_policy"]["machine_role"],
        },
        "grid_rationale": design.grid_rationale(),
        "budget": {"planned": design.planned_budget(), "executed": executed},
        "compilation": compilation,
        "strict_zero_capacity_point": {
            "primary_green_seconds": 0.0,
            "service_vehicles_per_cycle": 0.0,
            "sumo_run_executed": False,
        },
        "fresh_internal_links_calibration_results": observations,
        "selected_service_brackets": assessment[
            "selected_service_brackets"
        ],
        "diagnostic_summary": _all_diagnostics(diagnostics_path),
        "claim_boundary": config["claim_boundary"],
        "elapsed_wall_seconds": time.perf_counter() - started,
    }
    _write_json(summary_path, summary)
    return 0 if assessment["passed"] is True else 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--sumo-binary", required=True)
    parser.add_argument("--netconvert-binary", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    return parser


def main() -> int:
    arguments = _parser().parse_args()
    output = arguments.output_dir.resolve()
    existed = output.exists()
    try:
        return run_study(arguments)
    except Exception as error:
        if not existed and output.is_dir():
            diagnostics_path = output / "traffic-errors.log"
            _write_json(
                output / "run-summary.json",
                {
                    "status": "FAILED",
                    "claim_authorized": False,
                    "event_propagation_authorized": False,
                    "service_brackets_available": False,
                    "error": f"{type(error).__name__}: {error}",
                    "diagnostic_summary": (
                        _all_diagnostics(diagnostics_path)
                        if diagnostics_path.is_file()
                        else None
                    ),
                },
            )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
