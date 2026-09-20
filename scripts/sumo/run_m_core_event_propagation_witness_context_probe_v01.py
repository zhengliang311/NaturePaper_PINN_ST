#!/usr/bin/env python3
"""Run one server-only, observation-only SUMO witness context probe."""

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
    event_propagation_physical_recalibration_v01 as baseline,
)
from cascade_pinn.sumo import (  # noqa: E402
    event_propagation_witness_context_probe_v01 as design,
)


class WitnessContextProbeRunError(RuntimeError):
    """The bounded diagnostic cannot produce an interpretable result."""


class WitnessContextProbeExecutionError(WitnessContextProbeRunError):
    """A started traffic diagnostic failed with a persisted partial account."""

    def __init__(self, message: str, partial_result: Mapping[str, Any]) -> None:
        super().__init__(message)
        self.partial_result = dict(partial_result)


def _compact_json(value: Any) -> str:
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _write_json(path: Path, value: Any) -> None:
    path.write_text(_compact_json(value) + "\n", encoding="utf-8")


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    handle.write(_compact_json({"event": event, **fields}) + "\n")
    handle.flush()


def _require_server_execution(server_execution_ack: str) -> None:
    """Run before config reads, output creation, binary calls, or traffic."""

    if platform.system() != "Linux":
        raise WitnessContextProbeRunError(
            "traffic evolution is restricted to the declared Linux server"
        )
    if server_execution_ack != design.REQUIRED_SERVER_ACKNOWLEDGEMENT:
        raise WitnessContextProbeRunError(
            "the explicit server-execution acknowledgement is absent"
        )


def _load_config(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise WitnessContextProbeRunError("config root must be an object")
    return value


def _validate_config(config: Mapping[str, Any]) -> None:
    policy = config["execution_policy"]
    witness = config["unchanged_r3_witness_contract"]
    window = config["diagnostic_window"]
    event = config["known_event"]
    interpretation = config["interpretation"]
    diagnostic_policy = config["diagnostic_policy"]
    budget = config["budget"]
    checks = {
        "design_id": config.get("design_id") == design.DESIGN_ID,
        "server_location": policy.get("execution_location")
        == "GPU2_SUMO_1_25_SERVER_ONLY",
        "server_ack": policy.get("required_server_acknowledgement")
        == design.REQUIRED_SERVER_ACKNOWLEDGEMENT,
        "sumo_home": policy.get("required_sumo_home") == design.REQUIRED_SUMO_HOME,
        "outputs": policy.get("allowed_output_files")
        == ["run.log", "run-summary.json", "traffic-errors.log"],
        "warning_suppression": policy.get("warning_suppression_forbidden") is True,
        "local_traffic_forbidden": policy.get("local_traffic_execution_forbidden")
        is True,
        "phi": witness.get("planned_feedback_share")
        == design.PLANNED_FEEDBACK_SHARE,
        "green": witness.get("primary_green_seconds")
        == design.PRIMARY_GREEN_SECONDS,
        "yellow": witness.get("dynamic_yellow_seconds") == design.YELLOW_SECONDS,
        "red": witness.get("red_seconds") == 7.0,
        "end": witness.get("run_end_seconds") == design.RUN_END_SECONDS,
        "steps": witness.get("maximum_sumo_steps") == design.MAXIMUM_SUMO_STEPS,
        "step_seconds": witness.get("time_step_seconds") == design.STEP_SECONDS,
        "states": witness.get("static_program_states") == ["GG", "Gy", "Gr"],
        "state_counts": witness.get("expected_commanded_state_step_counts")
        == {"GG": 100, "Gy": 200, "Gr": 700},
        "zipper": witness.get("junction_A_type") == "zipper",
        "visibility": witness.get("incoming_connection_visibility_m")
        == {"SOURCE_to_UPSTREAM": 50.0, "RETURN_IN_to_UPSTREAM": 50.0},
        "no_internal_links": witness.get("internal_junction_lanes") is False,
        "vehicle_count": witness.get("source_vehicle_count") == 75,
        "return_count": witness.get("planned_return_traversal_count") == 75,
        "window_start": window.get("start_seconds_inclusive")
        == design.DIAGNOSTIC_WINDOW_START_SECONDS,
        "window_end": window.get("end_seconds_inclusive")
        == design.DIAGNOSTIC_WINDOW_END_SECONDS,
        "sample_count": window.get("post_step_sample_count")
        == design.DIAGNOSTIC_SAMPLE_COUNT,
        "target": window.get("target_vehicle_id") == design.TARGET_VEHICLE_ID,
        "lanes": window.get("observed_lane_ids") == list(design.OBSERVED_LANE_IDS),
        "near_a": window.get("near_A_distance_m")
        == design.NEAR_A_DISTANCE_METERS,
        "leader_distance": window.get("leader_lookahead_m")
        == design.LEADER_LOOKAHEAD_METERS,
        "next_link_count": window.get("maximum_next_links_per_vehicle") == 1,
        "event_vehicle": event.get("vehicle_id") == design.TARGET_VEHICLE_ID,
        "event_lane": event.get("lane_id") == design.EXPECTED_WARNING_LANE_ID,
        "event_time": event.get("time_seconds")
        == design.EXPECTED_WARNING_TIME_SECONDS,
        "event_category": event.get("expected_diagnostic_category")
        == "EMERGENCY_BRAKING",
        "no_event_tuning": event.get("event_time_or_threshold_tuning_allowed")
        is False,
        "foes_not_interpreted": interpretation.get("junction_foes_interpretable")
        is False,
        "expected_warning_is_physical": diagnostic_policy.get(
            "expected_warning_remains_a_road_traffic_physical_warning"
        )
        is True,
        "no_warning_relaxation": diagnostic_policy.get(
            "warning_or_threshold_relaxation_allowed"
        )
        is False,
        "run_budget": budget.get("maximum_run_count") == design.MAXIMUM_RUN_COUNT,
        "step_budget": budget.get("maximum_sumo_steps")
        == design.MAXIMUM_SUMO_STEPS,
        "no_replicates": budget.get("statistical_replicate_count") == 0,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise WitnessContextProbeRunError(
            f"config differs from executable design: {failed}"
        )


def _validate_sumo_home(
    config: Mapping[str, Any], *, sumo_binary: str, netconvert_binary: str
) -> Path:
    required = Path(config["execution_policy"]["required_sumo_home"])
    configured = os.environ.get("SUMO_HOME")
    if configured is None or Path(configured) != required:
        raise WitnessContextProbeRunError(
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
        raise WitnessContextProbeRunError(
            f"SUMO_HOME lacks the required SUMO 1.25 structure: {missing}"
        )
    if (
        Path(sumo_binary) != expected_sumo
        or Path(netconvert_binary) != expected_netconvert
    ):
        raise WitnessContextProbeRunError(
            "SUMO and netconvert arguments must name the binaries under SUMO_HOME"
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
    return baseline.classify_diagnostic_lines(normalized.splitlines())


def _begin_traffic_diagnostics(path: Path, label: str) -> int:
    with path.open("ab") as stream:
        stream.write(f"=== {label} BEGIN ===\n".encode("utf-8"))
    return path.stat().st_size


def _finish_traffic_diagnostics(
    path: Path, label: str, start: int
) -> tuple[dict[str, Any], list[str]]:
    end = path.stat().st_size
    payload = path.read_bytes()[start:end].decode("utf-8", errors="replace")
    with path.open("ab") as stream:
        stream.write(f"=== {label} END ===\n".encode("utf-8"))
    lines = payload.splitlines()
    return baseline.classify_diagnostic_lines(lines), lines


def _all_diagnostics(path: Path) -> dict[str, Any]:
    return baseline.classify_diagnostic_lines(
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


def _compile_assets(
    directory: Path,
    *,
    netconvert_binary: str,
    diagnostics_path: Path,
) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=False)
    for name, content in baseline.network_plain_xml_assets(
        design.PLANNED_FEEDBACK_SHARE
    ).items():
        (directory / name).write_text(content, encoding="utf-8", newline="\n")
    completed = subprocess.run(
        [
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
            "--no-internal-links",
            "true",
        ],
        cwd=directory,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    diagnostics = _append_diagnostics(
        diagnostics_path,
        "NETCONVERT WITNESS_CONTEXT_PROBE",
        (completed.stdout or "") + (completed.stderr or ""),
    )
    network_path = directory / "network.net.xml"
    if completed.returncode != 0 or not network_path.is_file():
        raise WitnessContextProbeRunError(
            f"netconvert failed with return code {completed.returncode}"
        )
    if diagnostics["error_line_count"] or diagnostics["fatal_line_count"]:
        raise WitnessContextProbeRunError(
            "netconvert emitted an error or fatal diagnostic"
        )

    root = ET.parse(network_path).getroot()
    internal_edges = [
        row.attrib.get("id", "")
        for row in root.findall("edge")
        if row.attrib.get("function") == "internal"
        or row.attrib.get("id", "").startswith(":")
    ]
    junction_a = next(
        (row for row in root.findall("junction") if row.attrib.get("id") == "A"),
        None,
    )
    merge_rows = [
        row
        for row in root.findall("connection")
        if row.attrib.get("from") in {"SOURCE", "RETURN_IN"}
        and row.attrib.get("to") == "UPSTREAM"
    ]
    if internal_edges:
        raise WitnessContextProbeRunError("compiled network contains internal links")
    if junction_a is None or junction_a.attrib.get("type") != "zipper":
        raise WitnessContextProbeRunError("compiled junction A is not zipper")
    if len(merge_rows) != 2 or any(
        not math.isclose(
            float(row.attrib.get("visibility", "nan")), 50.0, abs_tol=1e-12
        )
        for row in merge_rows
    ):
        raise WitnessContextProbeRunError(
            "compiled A merge does not preserve equal 50 m visibility"
        )
    if any(row.attrib.get("state") != "Z" for row in merge_rows):
        raise WitnessContextProbeRunError("compiled A merge links are not state Z")
    return diagnostics


def _controlled_links(connection: Any) -> tuple[tuple[tuple[str, str], ...], ...]:
    return tuple(
        tuple((str(link[0]), str(link[1])) for link in group)
        for group in connection.trafficlight.getControlledLinks(baseline.TLS_ID)
    )


def _validate_runtime(connection: Any) -> set[str]:
    lanes = set(connection.lane.getIDList())
    required = {
        "SOURCE_0",
        "UPSTREAM_0",
        "DOWNSTREAM_0",
        "RETURN_OUT_0",
        "RETURN_IN_0",
        "PRIMARY_EXIT_0",
    }
    if not required <= lanes:
        raise WitnessContextProbeRunError(
            f"network lacks lanes: {sorted(required - lanes)}"
        )
    controlled = _controlled_links(connection)
    expected = (
        (("DOWNSTREAM_0", "RETURN_OUT_0"),),
        (("DOWNSTREAM_0", "PRIMARY_EXIT_0"),),
    )
    if controlled != expected:
        raise WitnessContextProbeRunError(
            f"controlled-link order differs from RETURN/PRIMARY: {controlled!r}"
        )
    current = str(connection.trafficlight.getRedYellowGreenState(baseline.TLS_ID))
    if len(current) != 2:
        raise WitnessContextProbeRunError("traffic-light state length is not two")
    states = {
        str(phase.state)
        for logic in connection.trafficlight.getAllProgramLogics(baseline.TLS_ID)
        for phase in getattr(logic, "phases", ())
    }
    if not {"GG", "Gy", "Gr"} <= states:
        raise WitnessContextProbeRunError("static C programme lacks GG/Gy/Gr")
    for method in ("getLeader", "getNextLinks"):
        if not callable(getattr(connection.vehicle, method, None)):
            raise WitnessContextProbeRunError(
                f"SUMO 1.25 TraCI vehicle API lacks {method}"
            )
    return lanes


def _vehicle_is_relevant(
    vehicle_id: str,
    lane_id: str,
    lane_position_m: float,
    lane_length_m: float,
) -> bool:
    if vehicle_id == design.TARGET_VEHICLE_ID:
        return True
    if lane_id in {"SOURCE_0", "RETURN_IN_0"}:
        return lane_position_m >= lane_length_m - design.NEAR_A_DISTANCE_METERS - 1e-9
    if lane_id == "UPSTREAM_0":
        return lane_position_m <= design.NEAR_A_DISTANCE_METERS + 1e-9
    return False


def _capture_context_sample(
    connection: Any,
    *,
    time_seconds: float,
    commanded_tls_state: str,
) -> dict[str, Any]:
    active = set(connection.vehicle.getIDList())
    candidates: list[tuple[str, str, float, float]] = []
    for vehicle_id in active:
        lane_id = str(connection.vehicle.getLaneID(vehicle_id))
        if not lane_id:
            continue
        lane_position = float(connection.vehicle.getLanePosition(vehicle_id))
        lane_length = float(connection.lane.getLength(lane_id))
        if _vehicle_is_relevant(
            vehicle_id, lane_id, lane_position, lane_length
        ):
            candidates.append((vehicle_id, lane_id, lane_position, lane_length))

    vehicles: list[dict[str, Any]] = []
    for vehicle_id, lane_id, lane_position, lane_length in sorted(candidates):
        raw_leader = connection.vehicle.getLeader(
            vehicle_id, design.LEADER_LOOKAHEAD_METERS
        )
        leader_lane: str | None = None
        leader_speed: float | None = None
        if raw_leader is not None and len(raw_leader) == 2:
            leader_id = str(raw_leader[0])
            if leader_id and leader_id in active:
                leader_lane = str(connection.vehicle.getLaneID(leader_id))
                leader_speed = float(connection.vehicle.getSpeed(leader_id))
        vehicles.append(
            {
                "vehicle_id": vehicle_id,
                "road_id": str(connection.vehicle.getRoadID(vehicle_id)),
                "lane_id": lane_id,
                "lane_position_m": lane_position,
                "lane_length_m": lane_length,
                "signed_distance_to_A_m": design.signed_distance_to_a_m(
                    lane_id, lane_position, lane_length
                ),
                "speed_mps": float(connection.vehicle.getSpeed(vehicle_id)),
                "acceleration_mps2": float(
                    connection.vehicle.getAcceleration(vehicle_id)
                ),
                "leader": design.normalize_leader(
                    raw_leader, lane_id=leader_lane, speed_mps=leader_speed
                ),
                "next_A_link": design.normalize_next_a_link(
                    connection.vehicle.getNextLinks(vehicle_id),
                    current_lane_id=lane_id,
                ),
            }
        )
    return {
        "time_seconds": round(time_seconds, 10),
        "commanded_tls_state": commanded_tls_state,
        "tls_state_readback": str(
            connection.trafficlight.getRedYellowGreenState(baseline.TLS_ID)
        ),
        "vehicles": vehicles,
    }


def _gate_next_investigation(
    immediate_context: Mapping[str, Any], status: str
) -> dict[str, Any]:
    result = dict(immediate_context)
    observed = str(result["next_investigation"])
    result["observed_next_investigation"] = observed
    result["next_investigation_authorized"] = (
        status == "EXPECTED_EVENT_CONTEXT_CAPTURED"
    )
    if not result["next_investigation_authorized"]:
        result["next_investigation"] = "NO_PHYSICAL_CHANGE_AUTHORIZED"
    return result


def _execute_probe(
    assets_directory: Path,
    *,
    sumo_binary: str,
    wrapper: Path,
    diagnostics_path: Path,
) -> dict[str, Any]:
    traci = importlib.import_module("traci")
    plans = baseline.build_vehicle_plans(design.PLANNED_FEEDBACK_SHARE)
    planned_ids = {plan.vehicle_id for plan in plans}
    if len(plans) != 75 or sum(plan.recirculation_count for plan in plans) != 75:
        raise WitnessContextProbeRunError("the r3 witness roster is not intact")

    label = f"witness-context-probe-{os.getpid()}"
    diagnostic_label = "SUMO WITNESS_CONTEXT_PROBE_PHI050"
    start = _begin_traffic_diagnostics(diagnostics_path, diagnostic_label)
    connection: Any | None = None
    departed: set[str] = set()
    arrived: set[str] = set()
    collisions: set[str] = set()
    teleports: set[str] = set()
    last_edge: dict[str, str] = {}
    edge_entry_counts = {"SOURCE": 0, "RETURN_IN": 0}
    simultaneous_a_approach_steps = 0
    commanded_state_counts = {"GG": 0, "Gy": 0, "Gr": 0}
    maximum_ledger_residual = 0
    readback_mismatches = 0
    executed_steps = 0
    context_samples: list[dict[str, Any]] = []
    caught_error: Exception | None = None
    failure_phase = "TRACI_START"
    diagnostics: dict[str, Any] | None = None
    diagnostic_lines: list[str] = []
    traffic_run_attempted = True
    try:
        traci.start(
            _sumo_command(
                wrapper,
                sumo_binary,
                diagnostics_path,
                assets_directory / "experiment.sumocfg",
            ),
            label=label,
            stdout=subprocess.DEVNULL,
        )
        failure_phase = "TRACI_CONNECTION"
        connection = traci.getConnection(label)
        failure_phase = "RUNTIME_VALIDATION"
        _validate_runtime(connection)
        while connection.simulation.getTime() < design.RUN_END_SECONDS - 1e-9:
            failure_phase = "SIGNAL_COMMAND_AND_READBACK"
            before = float(connection.simulation.getTime())
            state = baseline.signal_state(before, design.PRIMARY_GREEN_SECONDS)
            commanded_state_counts[state] += 1
            connection.trafficlight.setRedYellowGreenState(baseline.TLS_ID, state)
            if connection.trafficlight.getRedYellowGreenState(baseline.TLS_ID) != state:
                readback_mismatches += 1
                raise WitnessContextProbeRunError(
                    "witness-context traffic-light readback mismatch"
                )
            failure_phase = "SIMULATION_STEP"
            connection.simulationStep()
            executed_steps += 1
            now = float(connection.simulation.getTime())

            failure_phase = "POST_STEP_ACCOUNTING"
            departed.update(connection.simulation.getDepartedIDList())
            arrived.update(connection.simulation.getArrivedIDList())
            collisions.update(connection.simulation.getCollidingVehiclesIDList())
            teleports.update(connection.simulation.getStartingTeleportIDList())
            teleports.update(connection.simulation.getEndingTeleportIDList())
            active = set(connection.vehicle.getIDList())
            if (departed | arrived | active) - planned_ids:
                raise WitnessContextProbeRunError(
                    "witness context probe encountered an unknown vehicle"
                )
            residual = len(departed) - len(arrived) - len(active)
            maximum_ledger_residual = max(maximum_ledger_residual, abs(residual))
            if residual != 0 or not arrived <= departed or active & arrived:
                raise WitnessContextProbeRunError(
                    "witness-context vehicle ledger does not close"
                )

            source_near_a = any(
                connection.vehicle.getLanePosition(vehicle_id)
                >= connection.lane.getLength("SOURCE_0")
                - design.NEAR_A_DISTANCE_METERS
                - 1e-9
                for vehicle_id in connection.lane.getLastStepVehicleIDs("SOURCE_0")
            )
            return_near_a = any(
                connection.vehicle.getLanePosition(vehicle_id)
                >= connection.lane.getLength("RETURN_IN_0")
                - design.NEAR_A_DISTANCE_METERS
                - 1e-9
                for vehicle_id in connection.lane.getLastStepVehicleIDs("RETURN_IN_0")
            )
            if source_near_a and return_near_a:
                simultaneous_a_approach_steps += 1

            for vehicle_id in active:
                road_id = str(connection.vehicle.getRoadID(vehicle_id))
                if not road_id or road_id.startswith(":"):
                    continue
                if last_edge.get(vehicle_id) != road_id:
                    if road_id in edge_entry_counts:
                        edge_entry_counts[road_id] += 1
                    last_edge[vehicle_id] = road_id

            if design.in_diagnostic_window(now):
                failure_phase = "CONTEXT_CAPTURE"
                context_samples.append(
                    _capture_context_sample(
                        connection,
                        time_seconds=now,
                        commanded_tls_state=state,
                    )
                )
        failure_phase = "TRACI_CLOSE"
    except Exception as error:
        caught_error = error
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception as error:
                if caught_error is None:
                    caught_error = error
                    failure_phase = "TRACI_CLOSE"
        try:
            diagnostics, diagnostic_lines = _finish_traffic_diagnostics(
                diagnostics_path, diagnostic_label, start
            )
        except Exception as error:
            if caught_error is None:
                caught_error = error
                failure_phase = "DIAGNOSTIC_FINALIZATION"
            if diagnostics_path.is_file():
                diagnostics = _all_diagnostics(diagnostics_path)

    if caught_error is not None:
        partial_result = {
            "status": "TECHNICAL_DIAGNOSTIC_FAILED",
            "traffic_run_attempted": traffic_run_attempted,
            "failure_phase": failure_phase,
            "error": f"{type(caught_error).__name__}: {caught_error}",
            "planned_feedback_share": design.PLANNED_FEEDBACK_SHARE,
            "primary_green_seconds": design.PRIMARY_GREEN_SECONDS,
            "dynamic_yellow_seconds": design.YELLOW_SECONDS,
            "planned_vehicle_count": len(plans),
            "planned_return_traversal_count": sum(
                plan.recirculation_count for plan in plans
            ),
            "executed_simulation_steps": executed_steps,
            "departed_vehicle_count": len(departed),
            "arrived_vehicle_count": len(arrived),
            "collision_vehicle_count": len(collisions),
            "teleport_vehicle_count": len(teleports),
            "maximum_vehicle_ledger_residual": maximum_ledger_residual,
            "signal_readback_mismatch_count": readback_mismatches,
            "commanded_signal_state_step_counts": commanded_state_counts,
            "A_incoming_edge_entry_counts": edge_entry_counts,
            "simultaneous_A_approach_step_count": simultaneous_a_approach_steps,
            "diagnostic_window": {
                "start_seconds_inclusive": design.DIAGNOSTIC_WINDOW_START_SECONDS,
                "end_seconds_inclusive": design.DIAGNOSTIC_WINDOW_END_SECONDS,
                "sample_count": len(context_samples),
                "samples": context_samples,
            },
            "immediate_context": {
                "immediate_context": design.ImmediateContext.UNRESOLVED.value,
                "next_investigation": "NO_PHYSICAL_CHANGE_AUTHORIZED",
                "next_investigation_authorized": False,
            },
            "physical_valid": False,
            "diagnostics": diagnostics,
        }
        raise WitnessContextProbeExecutionError(
            str(caught_error), partial_result
        ) from caught_error

    if diagnostics is None:
        raise WitnessContextProbeRunError(
            "traffic diagnostics were not finalized after the probe"
        )
    emergency_events = design.parse_emergency_braking_events(diagnostic_lines)
    expected_events = [
        event
        for event in emergency_events
        if design.is_expected_emergency_braking_event(event)
    ]
    sample = design.event_sample(context_samples)
    immediate_context = design.classify_immediate_context(
        sample, expected_warning_observed=len(expected_events) == 1
    )
    exact_sample_times = tuple(
        round(float(row["time_seconds"]), 10) for row in context_samples
    )
    base_checks = {
        "one_run_1000_steps": executed_steps == design.MAXIMUM_SUMO_STEPS,
        "exact_diagnostic_window": exact_sample_times
        == design.expected_diagnostic_sample_times(),
        "known_vehicle_roster": not ((departed | arrived) - planned_ids),
        "vehicle_ledger_closed": maximum_ledger_residual == 0,
        "no_collisions": not collisions,
        "no_teleports": not teleports,
        "signal_readback_exact": readback_mismatches == 0,
        "signal_state_counts_exact": commanded_state_counts
        == {"GG": 100, "Gy": 200, "Gr": 700},
        "both_A_inputs_observed": all(
            edge_entry_counts[edge_id] > 0 for edge_id in ("SOURCE", "RETURN_IN")
        ),
        "simultaneous_A_approach_observed": simultaneous_a_approach_steps > 0,
        "no_error_or_fatal": diagnostics["error_line_count"] == 0
        and diagnostics["fatal_line_count"] == 0,
    }
    expected_warning_only = (
        len(expected_events) == 1
        and diagnostics["warning_line_count"] == 1
        and diagnostics["road_traffic_physical_warning_count"] == 1
    )
    if not all(base_checks.values()):
        status = "TECHNICAL_DIAGNOSTIC_FAILED"
    elif len(expected_events) == 0 and diagnostics["warning_line_count"] == 0:
        status = "EXPECTED_EVENT_NOT_REPRODUCED"
    elif not expected_warning_only:
        status = "TECHNICAL_DIAGNOSTIC_FAILED"
    elif (
        immediate_context["immediate_context"]
        == design.ImmediateContext.UNRESOLVED.value
    ):
        status = "CONTEXT_UNRESOLVED"
    else:
        status = "EXPECTED_EVENT_CONTEXT_CAPTURED"

    immediate_context = _gate_next_investigation(immediate_context, status)

    return {
        "status": status,
        "traffic_run_attempted": traffic_run_attempted,
        "planned_feedback_share": design.PLANNED_FEEDBACK_SHARE,
        "primary_green_seconds": design.PRIMARY_GREEN_SECONDS,
        "dynamic_yellow_seconds": design.YELLOW_SECONDS,
        "planned_vehicle_count": len(plans),
        "planned_return_traversal_count": sum(
            plan.recirculation_count for plan in plans
        ),
        "executed_simulation_steps": executed_steps,
        "departed_vehicle_count": len(departed),
        "arrived_vehicle_count": len(arrived),
        "collision_vehicle_count": len(collisions),
        "teleport_vehicle_count": len(teleports),
        "maximum_vehicle_ledger_residual": maximum_ledger_residual,
        "signal_readback_mismatch_count": readback_mismatches,
        "commanded_signal_state_step_counts": commanded_state_counts,
        "A_incoming_edge_entry_counts": edge_entry_counts,
        "simultaneous_A_approach_step_count": simultaneous_a_approach_steps,
        "diagnostic_window": {
            "start_seconds_inclusive": design.DIAGNOSTIC_WINDOW_START_SECONDS,
            "end_seconds_inclusive": design.DIAGNOSTIC_WINDOW_END_SECONDS,
            "sample_count": len(context_samples),
            "samples": context_samples,
        },
        "emergency_braking_events": emergency_events,
        "expected_event_count": len(expected_events),
        "immediate_context": immediate_context,
        "checks": base_checks,
        "expected_warning_only": expected_warning_only,
        "physical_valid": False,
        "diagnostics": diagnostics,
    }


def _empty_executed_budget() -> dict[str, int]:
    return {"run_count": 0, "sumo_steps": 0}


def run_study(arguments: argparse.Namespace) -> int:
    # Must remain the first operation.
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
        raise WitnessContextProbeRunError(
            "SUMO and netconvert must both report version 1.25.0"
        )

    output = arguments.output_dir.resolve()
    if output.exists():
        raise WitnessContextProbeRunError(f"output directory already exists: {output}")
    output.mkdir(parents=True, exist_ok=False)
    log_path = output / "run.log"
    summary_path = output / "run-summary.json"
    diagnostics_path = output / "traffic-errors.log"
    diagnostics_path.touch(exist_ok=False)
    started = time.perf_counter()
    probe: dict[str, Any] | None = None
    compilation: dict[str, Any] | None = None
    status = "RUN_NOT_STARTED"

    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", design_id=design.DESIGN_ID)
        with tempfile.TemporaryDirectory(
            prefix=".scratch-mcore-witness-context-", dir=output
        ) as temporary:
            scratch = Path(temporary)
            wrapper = _write_sumo_stderr_wrapper(scratch)
            assets_directory = scratch / "network_phi050"
            compilation = _compile_assets(
                assets_directory,
                netconvert_binary=arguments.netconvert_binary,
                diagnostics_path=diagnostics_path,
            )
            if (
                compilation["warning_line_count"]
                or compilation["error_line_count"]
                or compilation["fatal_line_count"]
            ):
                status = "NETWORK_COMPILE_DIAGNOSTIC_FAILED"
            else:
                try:
                    probe = _execute_probe(
                        assets_directory,
                        sumo_binary=arguments.sumo_binary,
                        wrapper=wrapper,
                        diagnostics_path=diagnostics_path,
                    )
                except WitnessContextProbeExecutionError as error:
                    probe = error.partial_result
                status = str(probe["status"])
                _log(
                    log_handle,
                    "CONTEXT_PROBE_COMPLETED",
                    status=status,
                    immediate_context=probe["immediate_context"][
                        "immediate_context"
                    ],
                    expected_event_count=probe.get("expected_event_count"),
                    failure_phase=probe.get("failure_phase"),
                    executed_simulation_steps=probe["executed_simulation_steps"],
                )
        _log(log_handle, "RUN_COMPLETED", status=status, claim_authorized=False)

    executed = (
        {
            "run_count": int(bool(probe.get("traffic_run_attempted"))),
            "sumo_steps": int(probe["executed_simulation_steps"]),
        }
        if probe is not None
        else _empty_executed_budget()
    )
    if (
        executed["run_count"] > design.MAXIMUM_RUN_COUNT
        or executed["sumo_steps"] > design.MAXIMUM_SUMO_STEPS
    ):
        raise WitnessContextProbeRunError("the one-run diagnostic budget was exceeded")
    summary = {
        "schema_version": config["schema_version"],
        "design_id": design.DESIGN_ID,
        "status": status,
        "claim_authorized": False,
        "physical_validity_authorized": False,
        "traffic_configuration_changed_from_r3": False,
        "environment": {
            "operating_system": platform.system(),
            "python_version": platform.python_version(),
            "sumo_home": os.environ.get("SUMO_HOME"),
            "sumo": sumo_version,
            "netconvert": netconvert_version,
        },
        "budget": {"planned": design.planned_budget(), "executed": executed},
        "compilation_diagnostics": compilation,
        "context_probe": probe,
        "diagnostic_summary": _all_diagnostics(diagnostics_path),
        "claim_boundary": config["claim_boundary"],
        "elapsed_wall_seconds": time.perf_counter() - started,
    }
    _write_json(summary_path, summary)
    return 0 if status == "EXPECTED_EVENT_CONTEXT_CAPTURED" else 2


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
                    "physical_validity_authorized": False,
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
