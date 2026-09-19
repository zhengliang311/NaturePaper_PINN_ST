#!/usr/bin/env python3
"""Run the repaired-network SUMO witness, recalibration and no-event matrix."""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Mapping, TextIO


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as design  # noqa: E402
from cascade_pinn.sumo import event_propagation_service_mapping_v01 as mapping_base  # noqa: E402


class PhysicalRecalibrationRunError(RuntimeError):
    """The server run cannot produce an interpretable physical diagnostic."""


def _plain(value: Any) -> Any:
    if is_dataclass(value):
        return {key: _plain(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if hasattr(value, "value"):
        return value.value
    return value


def _compact_json(value: Any) -> str:
    return json.dumps(
        _plain(value), allow_nan=False, sort_keys=True, separators=(",", ":")
    )


def _write_json(path: Path, value: Any) -> None:
    path.write_text(_compact_json(value) + "\n", encoding="utf-8")


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    handle.write(_compact_json({"event": event, **fields}) + "\n")
    handle.flush()


def _require_server_execution(server_execution_ack: str) -> None:
    """Run before reading config, creating output, invoking binaries or traffic."""

    if platform.system() != "Linux":
        raise PhysicalRecalibrationRunError(
            "traffic evolution is restricted to the declared Linux server"
        )
    if server_execution_ack != design.REQUIRED_SERVER_ACKNOWLEDGEMENT:
        raise PhysicalRecalibrationRunError(
            "the explicit server-execution acknowledgement is absent"
        )


def _load_config(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise PhysicalRecalibrationRunError("config root must be an object")
    return value


def _validate_config(config: Mapping[str, Any]) -> None:
    witness = config["technical_witness"]
    calibration = config["post_yellow_saturation_recalibration"]
    network = config["no_event_matrix"]
    budget = config["budget"]
    signal = config["signal_correction"]
    merge = config["merge_correction"]
    checks = {
        "design_id": config.get("design_id") == design.DESIGN_ID,
        "server_only": config["execution_policy"].get("execution_location")
        == "GPU2_SUMO_1_25_SERVER_ONLY",
        "server_ack": config["execution_policy"].get(
            "required_server_acknowledgement"
        )
        == design.REQUIRED_SERVER_ACKNOWLEDGEMENT,
        "outputs": config["execution_policy"].get("allowed_output_files")
        == ["run.log", "run-summary.json", "traffic-errors.log"],
        "warning_suppression_forbidden": config["execution_policy"].get(
            "warning_suppression_forbidden"
        )
        is True,
        "tls_states": signal.get("static_program_states") == ["GG", "Gy", "Gr"],
        "yellow_seconds": signal.get("dynamic_yellow_seconds")
        == design.YELLOW_SECONDS,
        "yellow_derivation": signal.get("yellow_time_derivation")
        == design.yellow_time_derivation(),
        "junction_a_type": merge.get("junction_A_type") == "zipper",
        "equal_visibility": merge.get("incoming_connection_visibility_m")
        == {"SOURCE_to_UPSTREAM": 50.0, "RETURN_IN_to_UPSTREAM": 50.0},
        "no_internal_links": merge.get("internal_junction_lanes") is False,
        "witness_phi": witness.get("planned_feedback_share")
        == design.TECHNICAL_WITNESS_PHI,
        "witness_green": witness.get("primary_green_seconds")
        == design.TECHNICAL_WITNESS_GREEN_SECONDS,
        "witness_steps": witness.get("maximum_sumo_steps")
        == design.TECHNICAL_WITNESS_STEPS,
        "witness_end": witness.get("run_end_seconds")
        == design.TECHNICAL_WITNESS_END_SECONDS,
        "calibration_grid": calibration.get("green_seconds")
        == list(design.CALIBRATION_GREEN_SECONDS),
        "calibration_old_mapping_forbidden": calibration.get(
            "reuse_prior_51_point_observations"
        )
        is False,
        "calibration_count": calibration.get("planned_run_count")
        == design.CALIBRATION_RUN_COUNT,
        "calibration_steps": calibration.get("steps_per_run")
        == design.CALIBRATION_STEPS_PER_RUN,
        "calibration_warmup": calibration.get("warmup_seconds")
        == design.CALIBRATION_WARMUP_SECONDS,
        "calibration_cycles": calibration.get("observation_cycles")
        == design.CALIBRATION_OBSERVATION_CYCLES,
        "calibration_end": calibration.get("run_end_seconds")
        == design.CALIBRATION_END_SECONDS,
        "strict_zero": calibration.get("zero_green_rule")
        == "ANALYTIC_STRICT_ZERO_NO_SUMO_RUN",
        "targets": calibration.get("target_service_vehicles_per_cycle_by_phi")
        == {"0.0": 1.25, "0.5": 0.625},
        "network_order": network.get("fixed_order")
        == [
            "PHI000_D030_NO_EVENT_LOWER",
            "PHI000_D030_NO_EVENT_UPPER",
            "PHI050_D030_NO_EVENT_LOWER",
            "PHI050_D030_NO_EVENT_UPPER",
        ],
        "network_count": network.get("planned_run_count")
        == design.NETWORK_RUN_COUNT,
        "network_steps": network.get("steps_per_run")
        == design.NETWORK_STEPS_PER_RUN,
        "budget_runs": budget.get("maximum_run_count")
        == design.MAXIMUM_RUN_COUNT,
        "budget_steps": budget.get("maximum_sumo_steps")
        == design.MAXIMUM_SUMO_STEPS,
        "witness_budget": budget.get("technical_witness")
        == {"run_count": 1, "maximum_sumo_steps": 1000},
        "calibration_budget": budget.get("post_yellow_recalibration")
        == {"run_count": 21, "maximum_sumo_steps": 136500},
        "network_budget": budget.get("no_event_matrix")
        == {"run_count": 4, "maximum_sumo_steps": 24000},
        "no_scientific_replicates": budget.get("statistical_replicate_count") == 0,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise PhysicalRecalibrationRunError(
            f"config differs from executable design: {failed}"
        )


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
    return int(version["return_code"]) == 0 and str(version["first_line"]).strip().endswith(
        " 1.25.0"
    )


def _append_diagnostics(path: Path, label: str, text: str) -> dict[str, Any]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    with path.open("ab") as stream:
        stream.write(f"=== {label} BEGIN ===\n".encode("utf-8"))
        stream.write(normalized.encode("utf-8", errors="replace"))
        if normalized and not normalized.endswith("\n"):
            stream.write(b"\n")
        stream.write(f"=== {label} END ===\n".encode("utf-8"))
    return design.classify_diagnostic_lines(normalized.splitlines())


def _begin_traffic_diagnostics(path: Path, label: str) -> int:
    with path.open("ab") as stream:
        stream.write(f"=== {label} BEGIN ===\n".encode("utf-8"))
    return path.stat().st_size


def _finish_traffic_diagnostics(path: Path, label: str, start: int) -> dict[str, Any]:
    end = path.stat().st_size
    payload = path.read_bytes()[start:end].decode("utf-8", errors="replace")
    with path.open("ab") as stream:
        stream.write(f"=== {label} END ===\n".encode("utf-8"))
    return design.classify_diagnostic_lines(payload.splitlines())


def _all_diagnostics(path: Path) -> dict[str, Any]:
    return design.classify_diagnostic_lines(
        path.read_text(encoding="utf-8", errors="replace").splitlines()
    )


def _write_sumo_stderr_wrapper(directory: Path) -> Path:
    """Create a server-side wrapper that opens persistent stderr before SUMO."""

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
    *,
    end_seconds: float,
) -> list[str]:
    # The wrapper opens the persistent error stream before exec.  SUMO writes
    # warnings and errors to stderr by default; a second --error-log target is
    # deliberately avoided because opening the same aggregate can truncate or
    # duplicate earlier sub-run evidence.  No warning suppression is present.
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
        str(end_seconds),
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
    assets: Mapping[str, str],
    *,
    netconvert_binary: str,
    diagnostics_path: Path,
    label: str,
    require_zipper: bool,
) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=False)
    for name, content in assets.items():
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
        f"NETCONVERT {label}",
        (completed.stdout or "") + (completed.stderr or ""),
    )
    network_path = directory / "network.net.xml"
    if completed.returncode != 0 or not network_path.is_file():
        raise PhysicalRecalibrationRunError(
            f"netconvert failed for {label} with return code {completed.returncode}"
        )
    if diagnostics["error_line_count"] or diagnostics["fatal_line_count"]:
        raise PhysicalRecalibrationRunError(
            f"netconvert emitted an error or fatal diagnostic for {label}"
        )
    root = ET.parse(network_path).getroot()
    internal_edges = [
        row.attrib.get("id", "")
        for row in root.findall("edge")
        if row.attrib.get("function") == "internal"
        or row.attrib.get("id", "").startswith(":")
    ]
    if internal_edges:
        raise PhysicalRecalibrationRunError(
            f"compiled network contains internal links: {internal_edges[:3]}"
        )
    if require_zipper:
        junction_a = next(
            (row for row in root.findall("junction") if row.attrib.get("id") == "A"),
            None,
        )
        if junction_a is None or junction_a.attrib.get("type") != "zipper":
            raise PhysicalRecalibrationRunError("compiled junction A is not zipper")
        merge_rows = [
            row
            for row in root.findall("connection")
            if row.attrib.get("from") in {"SOURCE", "RETURN_IN"}
            and row.attrib.get("to") == "UPSTREAM"
        ]
        if len(merge_rows) != 2 or any(
            not math.isclose(
                float(row.attrib.get("visibility", "nan")), 50.0, abs_tol=1e-12
            )
            for row in merge_rows
        ):
            raise PhysicalRecalibrationRunError(
                "compiled A merge does not preserve equal 50 m visibility"
            )
        if any(row.attrib.get("state") != "Z" for row in merge_rows):
            raise PhysicalRecalibrationRunError(
                "compiled A merge connections do not have zipper state Z"
            )
    return diagnostics


def _controlled_links(connection: Any) -> tuple[tuple[tuple[str, str], ...], ...]:
    return tuple(
        tuple((str(link[0]), str(link[1])) for link in group)
        for group in connection.trafficlight.getControlledLinks(design.TLS_ID)
    )


def _validate_tls_program(connection: Any, expected_links: Any) -> None:
    controlled = _controlled_links(connection)
    if controlled != expected_links:
        raise PhysicalRecalibrationRunError(
            f"controlled-link order differs from RETURN/PRIMARY: {controlled!r}"
        )
    current = str(connection.trafficlight.getRedYellowGreenState(design.TLS_ID))
    if len(current) != 2:
        raise PhysicalRecalibrationRunError(
            f"traffic-light state length is {len(current)}, expected 2"
        )
    logics = connection.trafficlight.getAllProgramLogics(design.TLS_ID)
    states = {
        str(phase.state)
        for logic in logics
        for phase in getattr(logic, "phases", ())
    }
    if not {"GG", "Gy", "Gr"} <= states:
        raise PhysicalRecalibrationRunError(
            f"static C programme lacks GG/Gy/Gr: {sorted(states)}"
        )


def _validate_calibration_runtime(connection: Any) -> None:
    lanes = set(connection.lane.getIDList())
    required = {
        mapping_base.APPROACH_LANE_ID,
        f"{mapping_base.RETURN_EDGE_ID}_0",
        f"{mapping_base.PRIMARY_EDGE_ID}_0",
    }
    if not required <= lanes:
        raise PhysicalRecalibrationRunError(
            f"calibration network lacks lanes: {sorted(required - lanes)}"
        )
    _validate_tls_program(
        connection,
        (
            ((mapping_base.APPROACH_LANE_ID, f"{mapping_base.RETURN_EDGE_ID}_0"),),
            ((mapping_base.APPROACH_LANE_ID, f"{mapping_base.PRIMARY_EDGE_ID}_0"),),
        ),
    )


def _validate_network_runtime(connection: Any) -> set[str]:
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
        raise PhysicalRecalibrationRunError(
            f"network lacks lanes: {sorted(required - lanes)}"
        )
    _validate_tls_program(
        connection,
        (
            (("DOWNSTREAM_0", "RETURN_OUT_0"),),
            (("DOWNSTREAM_0", "PRIMARY_EXIT_0"),),
        ),
    )
    return lanes


def _due_calibration_vehicle_count(time_seconds: float) -> int:
    if time_seconds < 0.0:
        return 0
    return min(
        mapping_base.SOURCE_VEHICLE_COUNT,
        int(
            math.floor(
                (time_seconds + 1e-9) / mapping_base.SOURCE_HEADWAY_SECONDS
            )
        )
        + 1,
    )


def _execute_technical_witness(
    assets_directory: Path,
    *,
    sumo_binary: str,
    wrapper: Path,
    diagnostics_path: Path,
) -> dict[str, Any]:
    import traci  # type: ignore[import-not-found]

    plans = design.build_vehicle_plans(design.TECHNICAL_WITNESS_PHI)
    planned_ids = {plan.vehicle_id for plan in plans}
    label = f"physical-witness-{os.getpid()}"
    diagnostic_label = "SUMO TECHNICAL_WITNESS_PHI050"
    start = _begin_traffic_diagnostics(diagnostics_path, diagnostic_label)
    traci.start(
        _sumo_command(
            wrapper,
            sumo_binary,
            diagnostics_path,
            assets_directory / "experiment.sumocfg",
            end_seconds=design.TECHNICAL_WITNESS_END_SECONDS,
        ),
        label=label,
        stdout=subprocess.DEVNULL,
    )
    connection = traci.getConnection(label)
    departed: set[str] = set()
    arrived: set[str] = set()
    collisions: set[str] = set()
    teleports: set[str] = set()
    maximum_ledger_residual = 0
    readback_mismatches = 0
    executed_steps = 0
    edge_entry_counts = {"SOURCE": 0, "RETURN_IN": 0}
    last_edge: dict[str, str] = {}
    simultaneous_a_approach_steps = 0
    commanded_state_counts = {"GG": 0, "Gy": 0, "Gr": 0}
    try:
        _validate_network_runtime(connection)
        while (
            connection.simulation.getTime()
            < design.TECHNICAL_WITNESS_END_SECONDS - 1e-9
        ):
            before = float(connection.simulation.getTime())
            state = design.signal_state(
                before, design.TECHNICAL_WITNESS_GREEN_SECONDS
            )
            commanded_state_counts[state] += 1
            connection.trafficlight.setRedYellowGreenState(design.TLS_ID, state)
            if connection.trafficlight.getRedYellowGreenState(design.TLS_ID) != state:
                readback_mismatches += 1
                raise PhysicalRecalibrationRunError(
                    "technical-witness traffic-light readback mismatch"
                )
            connection.simulationStep()
            executed_steps += 1
            departed.update(connection.simulation.getDepartedIDList())
            arrived.update(connection.simulation.getArrivedIDList())
            collisions.update(connection.simulation.getCollidingVehiclesIDList())
            teleports.update(connection.simulation.getStartingTeleportIDList())
            teleports.update(connection.simulation.getEndingTeleportIDList())
            active = set(connection.vehicle.getIDList())
            if (departed | arrived | active) - planned_ids:
                raise PhysicalRecalibrationRunError(
                    "technical witness encountered an unknown vehicle"
                )
            residual = len(departed) - len(arrived) - len(active)
            maximum_ledger_residual = max(maximum_ledger_residual, abs(residual))
            if residual != 0 or not arrived <= departed or active & arrived:
                raise PhysicalRecalibrationRunError(
                    "technical-witness vehicle ledger does not close"
                )
            source_near_a = any(
                connection.vehicle.getLanePosition(vehicle_id)
                >= connection.lane.getLength("SOURCE_0") - 50.0 - 1e-9
                for vehicle_id in connection.lane.getLastStepVehicleIDs("SOURCE_0")
            )
            return_near_a = any(
                connection.vehicle.getLanePosition(vehicle_id)
                >= connection.lane.getLength("RETURN_IN_0") - 50.0 - 1e-9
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
    finally:
        connection.close()
    diagnostics = _finish_traffic_diagnostics(
        diagnostics_path, diagnostic_label, start
    )
    technical_valid = all(
        (
            executed_steps == design.TECHNICAL_WITNESS_STEPS,
            readback_mismatches == 0,
            not collisions,
            not teleports,
            maximum_ledger_residual == 0,
            diagnostics["road_traffic_physical_warning_count"] == 0,
            diagnostics["error_line_count"] == 0,
            diagnostics["fatal_line_count"] == 0,
            edge_entry_counts["SOURCE"] > 0,
            edge_entry_counts["RETURN_IN"] > 0,
            simultaneous_a_approach_steps > 0,
            all(count > 0 for count in commanded_state_counts.values()),
        )
    )
    return {
        "planned_feedback_share": design.TECHNICAL_WITNESS_PHI,
        "primary_green_seconds": design.TECHNICAL_WITNESS_GREEN_SECONDS,
        "dynamic_yellow_seconds": design.YELLOW_SECONDS,
        "planned_vehicle_count": len(plans),
        "planned_return_traversal_count": sum(
            plan.recirculation_count for plan in plans
        ),
        "departed_vehicle_count": len(departed),
        "arrived_vehicle_count": len(arrived),
        "collision_vehicle_count": len(collisions),
        "teleport_vehicle_count": len(teleports),
        "maximum_vehicle_ledger_residual": maximum_ledger_residual,
        "signal_readback_mismatch_count": readback_mismatches,
        "executed_simulation_steps": executed_steps,
        "A_incoming_edge_entry_counts": edge_entry_counts,
        "simultaneous_A_approach_step_count": simultaneous_a_approach_steps,
        "commanded_signal_state_step_counts": commanded_state_counts,
        "diagnostics": diagnostics,
        "road_traffic_physical_warning_count": diagnostics[
            "road_traffic_physical_warning_count"
        ],
        "technical_valid": technical_valid,
    }


def _execute_calibration_point(
    point: design.CalibrationPoint,
    assets_directory: Path,
    *,
    sumo_binary: str,
    wrapper: Path,
    diagnostics_path: Path,
) -> dict[str, Any]:
    import traci  # type: ignore[import-not-found]

    planned_ids = {
        f"passage_{index:05d}"
        for index in range(1, mapping_base.SOURCE_VEHICLE_COUNT + 1)
    }
    label = f"post-yellow-map-{point.point_id}-{os.getpid()}"
    diagnostic_label = f"SUMO CALIBRATION_{point.point_id}"
    start = _begin_traffic_diagnostics(diagnostics_path, diagnostic_label)
    traci.start(
        _sumo_command(
            wrapper,
            sumo_binary,
            diagnostics_path,
            assets_directory / "mapping.sumocfg",
            end_seconds=design.CALIBRATION_END_SECONDS,
        ),
        label=label,
        stdout=subprocess.DEVNULL,
    )
    connection = traci.getConnection(label)
    departed: set[str] = set()
    arrived: set[str] = set()
    collisions: set[str] = set()
    teleports: set[str] = set()
    last_edge: dict[str, str] = {}
    primary_crossings = 0
    return_crossings = 0
    cycle_samples = 0
    saturated_cycle_samples = 0
    readback_mismatches = 0
    maximum_ledger_residual = 0
    executed_steps = 0
    try:
        _validate_calibration_runtime(connection)
        while connection.simulation.getTime() < design.CALIBRATION_END_SECONDS - 1e-9:
            before = float(connection.simulation.getTime())
            if before >= design.CALIBRATION_WARMUP_SECONDS - 1e-9:
                elapsed_steps = round(
                    (before - design.CALIBRATION_WARMUP_SECONDS)
                    / design.STEP_SECONDS
                )
                cycle_steps = round(
                    design.SERVICE_CYCLE_SECONDS / design.STEP_SECONDS
                )
                if elapsed_steps % cycle_steps == 0:
                    occupied = bool(
                        connection.lane.getLastStepVehicleIDs(
                            mapping_base.APPROACH_LANE_ID
                        )
                    )
                    due_pending = _due_calibration_vehicle_count(before) - len(
                        departed
                    )
                    cycle_samples += 1
                    saturated_cycle_samples += occupied and due_pending > 0
                state = design.signal_state(
                    before - design.CALIBRATION_WARMUP_SECONDS,
                    point.primary_green_seconds,
                )
            else:
                state = "Gr"
            connection.trafficlight.setRedYellowGreenState(design.TLS_ID, state)
            if connection.trafficlight.getRedYellowGreenState(design.TLS_ID) != state:
                readback_mismatches += 1
                raise PhysicalRecalibrationRunError(
                    "calibration traffic-light readback mismatch"
                )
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
                raise PhysicalRecalibrationRunError(
                    "calibration encountered an unknown vehicle"
                )
            residual = len(departed) - len(arrived) - len(active)
            maximum_ledger_residual = max(maximum_ledger_residual, abs(residual))
            if residual != 0 or not arrived <= departed or active & arrived:
                raise PhysicalRecalibrationRunError(
                    "calibration vehicle ledger does not close"
                )
            for vehicle_id in active:
                road_id = str(connection.vehicle.getRoadID(vehicle_id))
                if not road_id or road_id.startswith(":"):
                    continue
                if last_edge.get(vehicle_id) != road_id:
                    if (
                        design.CALIBRATION_WARMUP_SECONDS
                        < now
                        <= design.CALIBRATION_END_SECONDS + 1e-9
                    ):
                        if road_id == mapping_base.PRIMARY_EDGE_ID:
                            primary_crossings += 1
                        elif road_id == mapping_base.RETURN_EDGE_ID:
                            return_crossings += 1
                    last_edge[vehicle_id] = road_id
    finally:
        connection.close()
    diagnostics = _finish_traffic_diagnostics(
        diagnostics_path, diagnostic_label, start
    )
    technical_valid = all(
        (
            executed_steps == design.CALIBRATION_STEPS_PER_RUN,
            cycle_samples == design.CALIBRATION_OBSERVATION_CYCLES,
            saturated_cycle_samples == design.CALIBRATION_OBSERVATION_CYCLES,
            readback_mismatches == 0,
            not collisions,
            not teleports,
            maximum_ledger_residual == 0,
            diagnostics["road_traffic_physical_warning_count"] == 0,
            diagnostics["error_line_count"] == 0,
            diagnostics["fatal_line_count"] == 0,
            return_crossings == 0,
        )
    )
    return {
        "point_id": point.point_id,
        "primary_green_seconds": point.primary_green_seconds,
        "dynamic_yellow_seconds": design.YELLOW_SECONDS,
        "primary_crossings": primary_crossings,
        "return_crossings": return_crossings,
        "service_vehicles_per_cycle": (
            primary_crossings / design.CALIBRATION_OBSERVATION_CYCLES
        ),
        "cycle_start_sample_count": cycle_samples,
        "saturated_supply_cycle_start_count": saturated_cycle_samples,
        "collision_vehicle_count": len(collisions),
        "teleport_vehicle_count": len(teleports),
        "maximum_vehicle_ledger_residual": maximum_ledger_residual,
        "signal_readback_mismatch_count": readback_mismatches,
        "road_traffic_physical_warning_count": diagnostics[
            "road_traffic_physical_warning_count"
        ],
        "diagnostics": diagnostics,
        "executed_simulation_steps": executed_steps,
        "technically_valid": technical_valid,
    }


def _near_entry_stopped(connection: Any, lane_id: str) -> bool:
    return any(
        connection.vehicle.getSpeed(vehicle_id) <= design.STOPPED_SPEED_MPS
        and connection.vehicle.getLanePosition(vehicle_id)
        <= design.UPSTREAM_BOUNDARY_ZONE_METERS
        for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id)
    )


def _front_stopped_at_stop_line(connection: Any, lane_id: str) -> str | None:
    lane_length = connection.lane.getLength(lane_id)
    candidates = [
        vehicle_id
        for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id)
        if connection.vehicle.getSpeed(vehicle_id) <= design.STOPPED_SPEED_MPS
        and connection.vehicle.getLanePosition(vehicle_id)
        >= lane_length - design.UPSTREAM_BOUNDARY_ZONE_METERS
    ]
    if not candidates:
        return None
    return max(candidates, key=connection.vehicle.getLanePosition)


def _leader_is_stopped_on_receiving_lane(
    connection: Any, upstream_vehicle_id: str, receiving_lane_id: str
) -> bool:
    leader = connection.vehicle.getLeader(
        upstream_vehicle_id, 2.0 * design.UPSTREAM_BOUNDARY_ZONE_METERS
    )
    if not leader:
        return False
    leader_id, _gap = leader
    return bool(
        connection.vehicle.getSpeed(leader_id) <= design.STOPPED_SPEED_MPS
        and connection.vehicle.getLaneID(leader_id) == receiving_lane_id
    )


def _path_is_constrained(
    connection: Any,
    receiving_lane_id: str,
    upstream_lane_ids: tuple[str, ...],
    available_lanes: set[str],
) -> bool:
    if receiving_lane_id not in available_lanes or not _near_entry_stopped(
        connection, receiving_lane_id
    ):
        return False
    for upstream_lane_id in upstream_lane_ids:
        if upstream_lane_id not in available_lanes:
            continue
        vehicle_id = _front_stopped_at_stop_line(connection, upstream_lane_id)
        if vehicle_id is not None and _leader_is_stopped_on_receiving_lane(
            connection, vehicle_id, receiving_lane_id
        ):
            return True
    return False


def _cascade_flags(connection: Any, available_lanes: set[str]) -> tuple[bool, bool]:
    b_constrained = _path_is_constrained(
        connection,
        "DOWNSTREAM_0",
        ("UPSTREAM_0",),
        available_lanes,
    )
    a_constrained = _path_is_constrained(
        connection,
        "UPSTREAM_0",
        ("SOURCE_0", "RETURN_IN_0"),
        available_lanes,
    )
    return b_constrained, a_constrained


def _execute_no_event_case(
    case: design.NoEventCase,
    assets_directory: Path,
    *,
    sumo_binary: str,
    wrapper: Path,
    diagnostics_path: Path,
) -> dict[str, Any]:
    import traci  # type: ignore[import-not-found]

    plans = design.build_vehicle_plans(case.planned_feedback_share)
    planned_departures = {plan.vehicle_id: plan.depart_seconds for plan in plans}
    planned_ids = set(planned_departures)
    label = f"physical-no-event-{case.case_id}-{os.getpid()}"
    diagnostic_label = f"SUMO {case.case_id}"
    start = _begin_traffic_diagnostics(diagnostics_path, diagnostic_label)
    traci.start(
        _sumo_command(
            wrapper,
            sumo_binary,
            diagnostics_path,
            assets_directory / "experiment.sumocfg",
            end_seconds=design.NETWORK_END_SECONDS,
        ),
        label=label,
        stdout=subprocess.DEVNULL,
    )
    connection = traci.getConnection(label)
    departed: set[str] = set()
    arrived: set[str] = set()
    collisions: set[str] = set()
    teleports: set[str] = set()
    pre_b_flags: list[bool] = []
    pre_a_flags: list[bool] = []
    pre_pending_flags: list[bool] = []
    b_flags: list[bool] = []
    a_flags: list[bool] = []
    pending_flags: list[bool] = []
    maximum_ledger_residual = 0
    readback_mismatches = 0
    executed_steps = 0
    try:
        available_lanes = _validate_network_runtime(connection)
        while connection.simulation.getTime() < design.NETWORK_END_SECONDS - 1e-9:
            before = float(connection.simulation.getTime())
            state = design.signal_state(before, case.primary_green_seconds)
            connection.trafficlight.setRedYellowGreenState(design.TLS_ID, state)
            if connection.trafficlight.getRedYellowGreenState(design.TLS_ID) != state:
                readback_mismatches += 1
                raise PhysicalRecalibrationRunError(
                    "no-event traffic-light readback mismatch"
                )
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
                raise PhysicalRecalibrationRunError(
                    "no-event condition encountered an unknown vehicle"
                )
            due_ids = {
                vehicle_id
                for vehicle_id, depart_seconds in planned_departures.items()
                if depart_seconds <= now + 1e-9
            }
            pending_ids = due_ids - departed
            residual = len(departed) - len(arrived) - len(active)
            maximum_ledger_residual = max(maximum_ledger_residual, abs(residual))
            if residual != 0 or not arrived <= departed or active & arrived:
                raise PhysicalRecalibrationRunError(
                    "no-event vehicle ledger does not close"
                )
            b_constrained, a_constrained = _cascade_flags(
                connection, available_lanes
            )
            if design.BASELINE_WINDOW_START_SECONDS < now <= design.EVENT_ONSET_SECONDS:
                pre_b_flags.append(b_constrained)
                pre_a_flags.append(a_constrained)
                pre_pending_flags.append(bool(pending_ids))
            if design.EVENT_ONSET_SECONDS < now <= design.NETWORK_END_SECONDS + 1e-9:
                b_flags.append(b_constrained)
                a_flags.append(a_constrained)
                pending_flags.append(bool(pending_ids))
    finally:
        connection.close()
    diagnostics = _finish_traffic_diagnostics(
        diagnostics_path, diagnostic_label, start
    )
    pre_classification = design.classify_cascade(
        tuple(pre_b_flags),
        tuple(pre_a_flags),
        start_time_seconds=design.BASELINE_WINDOW_START_SECONDS + design.STEP_SECONDS,
    )
    classification = design.classify_cascade(
        tuple(b_flags),
        tuple(a_flags),
        start_time_seconds=design.EVENT_ONSET_SECONDS + design.STEP_SECONDS,
    )
    pre_queue = design.persistent_intervals(
        tuple(pre_pending_flags),
        start_time_seconds=design.BASELINE_WINDOW_START_SECONDS + design.STEP_SECONDS,
    )
    source_queue = design.persistent_intervals(
        tuple(pending_flags),
        start_time_seconds=design.EVENT_ONSET_SECONDS + design.STEP_SECONDS,
    )
    classification_checks = design.classification_contract(classification)
    technical_valid = all(
        (
            executed_steps == design.NETWORK_STEPS_PER_RUN,
            readback_mismatches == 0,
            not collisions,
            not teleports,
            maximum_ledger_residual == 0,
            diagnostics["road_traffic_physical_warning_count"] == 0,
            diagnostics["error_line_count"] == 0,
            diagnostics["fatal_line_count"] == 0,
            classification_checks["passed"],
        )
    )
    return {
        "case_id": case.case_id,
        "planned_feedback_share": case.planned_feedback_share,
        "side": case.side.value,
        "primary_green_seconds": case.primary_green_seconds,
        "dynamic_yellow_seconds": design.YELLOW_SECONDS,
        "observed_calibration_service_vehicles_per_cycle": (
            case.observed_service_vehicles_per_cycle
        ),
        "target_service_vehicles_per_cycle": (
            design.TARGET_SERVICE_VEHICLES_PER_CYCLE_BY_PHI[
                case.planned_feedback_share
            ]
        ),
        "pre_event_classification": _plain(pre_classification),
        "classification": _plain(classification),
        "classification_contract": classification_checks,
        "pre_event_source_queue_intervals": _plain(pre_queue),
        "source_queue_intervals": _plain(source_queue),
        "planned_vehicle_count": len(plans),
        "planned_return_traversal_count": sum(
            plan.recirculation_count for plan in plans
        ),
        "departed_vehicle_count": len(departed),
        "arrived_vehicle_count": len(arrived),
        "collision_vehicle_count": len(collisions),
        "teleport_vehicle_count": len(teleports),
        "maximum_vehicle_ledger_residual": maximum_ledger_residual,
        "signal_readback_mismatch_count": readback_mismatches,
        "road_traffic_physical_warning_count": diagnostics[
            "road_traffic_physical_warning_count"
        ],
        "diagnostics": diagnostics,
        "executed_simulation_steps": executed_steps,
        "technical_valid": technical_valid,
    }


def _budget_summary(
    witness: Mapping[str, Any] | None,
    calibration: list[Mapping[str, Any]],
    network: list[Mapping[str, Any]],
) -> dict[str, Any]:
    witness_steps = int(witness["executed_simulation_steps"]) if witness else 0
    calibration_steps = sum(
        int(row["executed_simulation_steps"]) for row in calibration
    )
    network_steps = sum(int(row["executed_simulation_steps"]) for row in network)
    return {
        "planned": {
            "technical_witness_run_count": 1,
            "technical_witness_sumo_steps": 1000,
            "post_yellow_calibration_run_count": 21,
            "post_yellow_calibration_sumo_steps": 136500,
            "no_event_network_run_count": 4,
            "no_event_network_sumo_steps": 24000,
            "maximum_run_count": design.MAXIMUM_RUN_COUNT,
            "maximum_sumo_steps": design.MAXIMUM_SUMO_STEPS,
        },
        "executed": {
            "technical_witness_run_count": int(witness is not None),
            "technical_witness_sumo_steps": witness_steps,
            "post_yellow_calibration_run_count": len(calibration),
            "post_yellow_calibration_sumo_steps": calibration_steps,
            "no_event_network_run_count": len(network),
            "no_event_network_sumo_steps": network_steps,
            "total_run_count": int(witness is not None)
            + len(calibration)
            + len(network),
            "total_sumo_steps": witness_steps + calibration_steps + network_steps,
        },
    }


def _failed_decision(status: str) -> dict[str, Any]:
    return {
        "status": status,
        "root_cause_final": "UNRESOLVED",
        "future_event_design_eligible": False,
        "ctm_transfer_authorized": False,
    }


def run_study(arguments: argparse.Namespace) -> int:
    # This is intentionally the first operation.  It precedes config reads,
    # output creation, binary invocations and traffic evolution.
    _require_server_execution(arguments.server_execution_ack)
    config = _load_config(arguments.config.resolve())
    _validate_config(config)

    sumo_version = _binary_version(arguments.sumo_binary)
    netconvert_version = _binary_version(arguments.netconvert_binary)
    if not _reports_sumo_125(sumo_version) or not _reports_sumo_125(
        netconvert_version
    ):
        raise PhysicalRecalibrationRunError(
            "SUMO and netconvert must both report version 1.25.0"
        )

    output = arguments.output_dir.resolve()
    if output.exists():
        raise PhysicalRecalibrationRunError(f"output directory already exists: {output}")
    output.mkdir(parents=True, exist_ok=False)
    log_path = output / "run.log"
    summary_path = output / "run-summary.json"
    diagnostics_path = output / "traffic-errors.log"
    diagnostics_path.touch(exist_ok=False)
    started = time.perf_counter()

    witness_result: dict[str, Any] | None = None
    calibration_results: list[dict[str, Any]] = []
    network_results: list[dict[str, Any]] = []
    selected_brackets: dict[float, dict[design.EnvelopeSide, Mapping[str, Any]]] = {}
    decision = _failed_decision("RUN_NOT_STARTED")

    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", design_id=design.DESIGN_ID)
        with tempfile.TemporaryDirectory(
            prefix=".scratch-mcore-physical-recalibration-", dir=output
        ) as temporary:
            scratch = Path(temporary)
            wrapper = _write_sumo_stderr_wrapper(scratch)

            phi_half_directory = scratch / "network_phi050"
            compilation = _compile_assets(
                phi_half_directory,
                design.network_plain_xml_assets(0.5),
                netconvert_binary=arguments.netconvert_binary,
                diagnostics_path=diagnostics_path,
                label="NETWORK_PHI050",
                require_zipper=True,
            )
            if compilation["road_traffic_physical_warning_count"]:
                decision = _failed_decision("NETWORK_COMPILE_PHYSICAL_WARNING")
            else:
                witness_result = _execute_technical_witness(
                    phi_half_directory,
                    sumo_binary=arguments.sumo_binary,
                    wrapper=wrapper,
                    diagnostics_path=diagnostics_path,
                )
                _log(
                    log_handle,
                    "TECHNICAL_WITNESS_COMPLETED",
                    technical_valid=witness_result["technical_valid"],
                    road_traffic_physical_warning_count=witness_result[
                        "road_traffic_physical_warning_count"
                    ],
                    executed_simulation_steps=witness_result[
                        "executed_simulation_steps"
                    ],
                )
                if not witness_result["technical_valid"]:
                    decision = _failed_decision("TECHNICAL_WITNESS_FAILED")
                else:
                    calibration_directory = scratch / "post_yellow_calibration"
                    calibration_compile = _compile_assets(
                        calibration_directory,
                        design.calibration_plain_xml_assets(),
                        netconvert_binary=arguments.netconvert_binary,
                        diagnostics_path=diagnostics_path,
                        label="POST_YELLOW_CALIBRATION",
                        require_zipper=False,
                    )
                    if calibration_compile["road_traffic_physical_warning_count"]:
                        decision = _failed_decision(
                            "CALIBRATION_COMPILE_PHYSICAL_WARNING"
                        )
                    else:
                        for point in design.calibration_points():
                            row = _execute_calibration_point(
                                point,
                                calibration_directory,
                                sumo_binary=arguments.sumo_binary,
                                wrapper=wrapper,
                                diagnostics_path=diagnostics_path,
                            )
                            calibration_results.append(row)
                            _log(
                                log_handle,
                                "CALIBRATION_POINT_COMPLETED",
                                point_id=point.point_id,
                                technically_valid=row["technically_valid"],
                                road_traffic_physical_warning_count=row[
                                    "road_traffic_physical_warning_count"
                                ],
                                primary_crossings=row["primary_crossings"],
                                executed_simulation_steps=row[
                                    "executed_simulation_steps"
                                ],
                            )
                            if not row["technically_valid"]:
                                decision = _failed_decision(
                                    "POST_YELLOW_CALIBRATION_PHYSICAL_VALIDITY_FAILED"
                                )
                                break

                        if len(calibration_results) == design.CALIBRATION_RUN_COUNT and all(
                            row["technically_valid"] for row in calibration_results
                        ):
                            try:
                                selected_brackets = (
                                    design.select_observed_service_brackets(
                                        calibration_results
                                    )
                                )
                            except ValueError as error:
                                decision = {
                                    **_failed_decision(
                                        "POST_YELLOW_SERVICE_BRACKET_UNAVAILABLE"
                                    ),
                                    "selection_error": str(error),
                                }
                            else:
                                phi_zero_directory = scratch / "network_phi000"
                                phi_zero_compile = _compile_assets(
                                    phi_zero_directory,
                                    design.network_plain_xml_assets(0.0),
                                    netconvert_binary=arguments.netconvert_binary,
                                    diagnostics_path=diagnostics_path,
                                    label="NETWORK_PHI000",
                                    require_zipper=True,
                                )
                                if phi_zero_compile[
                                    "road_traffic_physical_warning_count"
                                ]:
                                    decision = _failed_decision(
                                        "NETWORK_COMPILE_PHYSICAL_WARNING"
                                    )
                                else:
                                    assets_by_phi = {
                                        0.0: phi_zero_directory,
                                        0.5: phi_half_directory,
                                    }
                                    for case in design.no_event_case_matrix(
                                        selected_brackets
                                    ):
                                        row = _execute_no_event_case(
                                            case,
                                            assets_by_phi[
                                                case.planned_feedback_share
                                            ],
                                            sumo_binary=arguments.sumo_binary,
                                            wrapper=wrapper,
                                            diagnostics_path=diagnostics_path,
                                        )
                                        network_results.append(row)
                                        assessment = design.assess_no_event_condition(
                                            row
                                        )
                                        _log(
                                            log_handle,
                                            "NO_EVENT_CONDITION_COMPLETED",
                                            case_id=case.case_id,
                                            technical_valid=row["technical_valid"],
                                            physical_condition_passed=assessment[
                                                "passed"
                                            ],
                                            classification=row["classification"][
                                                "label"
                                            ],
                                            road_traffic_physical_warning_count=row[
                                                "road_traffic_physical_warning_count"
                                            ],
                                            executed_simulation_steps=row[
                                                "executed_simulation_steps"
                                            ],
                                        )
                                        if not row["technical_valid"]:
                                            decision = _failed_decision(
                                                "MICROSCOPIC_PHYSICAL_VALIDITY_UNRESOLVED"
                                            )
                                            break
                                    else:
                                        decision = design.root_cause_decision(
                                            network_results
                                        )

            _log(
                log_handle,
                "RUN_COMPLETED",
                status=decision["status"],
                root_cause_final=decision["root_cause_final"],
                ctm_transfer_authorized=False,
            )

    budget = _budget_summary(
        witness_result, calibration_results, network_results
    )
    if budget["executed"]["total_run_count"] > design.MAXIMUM_RUN_COUNT or budget[
        "executed"
    ]["total_sumo_steps"] > design.MAXIMUM_SUMO_STEPS:
        raise PhysicalRecalibrationRunError("the frozen traffic budget was exceeded")
    summary = {
        "schema_version": config["schema_version"],
        "design_id": design.DESIGN_ID,
        "status": decision["status"],
        "root_cause_final": decision["root_cause_final"],
        "claim_authorized": False,
        "ctm_transfer_authorized": False,
        "decision": decision,
        "environment": {
            "operating_system": platform.system(),
            "python_version": platform.python_version(),
            "sumo": sumo_version,
            "netconvert": netconvert_version,
        },
        "yellow_time_derivation": design.yellow_time_derivation(),
        "budget": budget,
        "technical_witness": witness_result,
        "strict_zero_capacity_point": {
            "primary_green_seconds": 0.0,
            "service_vehicles_per_cycle": 0.0,
            "sumo_run_executed": False,
        },
        "post_yellow_calibration_results": calibration_results,
        "selected_service_brackets": {
            f"{phi:.1f}": {
                side.value: _plain(row) for side, row in by_side.items()
            }
            for phi, by_side in selected_brackets.items()
        },
        "no_event_results": network_results,
        "diagnostic_summary": _all_diagnostics(diagnostics_path),
        "claim_boundary": config["claim_boundary"],
        "elapsed_wall_seconds": time.perf_counter() - started,
    }
    _write_json(summary_path, summary)
    return 0 if decision.get("future_event_design_eligible") is True else 2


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
                    "root_cause_final": "UNRESOLVED",
                    "claim_authorized": False,
                    "ctm_transfer_authorized": False,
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
