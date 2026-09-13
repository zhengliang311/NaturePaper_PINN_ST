#!/usr/bin/env python3
"""Measure the frozen shared-approach PRIMARY service grid on a SUMO server."""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import event_propagation_service_mapping_v01 as design  # noqa: E402


class ServiceMappingRunError(RuntimeError):
    """The server could not produce an interpretable service mapping."""


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n",
        encoding="utf-8",
    )


def _load_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ServiceMappingRunError("config root must be an object")
    return value


def _validate_config(config: dict[str, Any]) -> None:
    signal = config.get("signal_grid", {})
    observation = config.get("observation", {})
    validity = config.get("technical_validity", {})
    mapping = config.get("target_mapping", {})
    checks = {
        "design_id": config.get("design_id") == design.DESIGN_ID,
        "server_only": config.get("execution_location")
        == "GPU2_SUMO_1_25_SERVER_ONLY",
        "planned_points": signal.get("planned_point_count")
        == len(design.mapping_points()),
        "step_seconds": signal.get("step_seconds") == design.STEP_SECONDS,
        "cycle_seconds": signal.get("cycle_seconds")
        == design.SERVICE_CYCLE_SECONDS,
        "warmup_seconds": observation.get("warmup_seconds")
        == design.WARMUP_SECONDS,
        "observation_cycles": observation.get("observation_cycles")
        == design.OBSERVATION_CYCLES,
        "run_end_seconds": observation.get("run_end_seconds")
        == design.RUN_END_SECONDS,
        "saturated_cycles": validity.get("required_saturated_cycle_count")
        == design.OBSERVATION_CYCLES,
        "recovery_cycles": mapping.get("recovery_cycle_count")
        == design.EVENT_RECOVERY_CYCLES,
        "platform_cycles": mapping.get("platform_cycle_count")
        == design.EVENT_PLATFORM_CYCLES,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ServiceMappingRunError(f"config differs from executable design: {failed}")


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


def _reports_sumo_125(version: dict[str, Any]) -> bool:
    """Accept the SUMO 1.25 banner emitted by the server package."""

    return version["return_code"] == 0 and version["first_line"].strip().endswith(
        " 1.25.0"
    )


def _compile_assets(directory: Path, netconvert_binary: str) -> None:
    directory.mkdir(parents=True)
    for name, content in design.plain_xml_assets().items():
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
    (directory / "netconvert.stdout.log").write_text(
        completed.stdout, encoding="utf-8"
    )
    (directory / "netconvert.stderr.log").write_text(
        completed.stderr, encoding="utf-8"
    )
    if completed.returncode != 0 or not (directory / "network.net.xml").is_file():
        raise ServiceMappingRunError(
            f"netconvert failed with return code {completed.returncode}"
        )


def _validate_runtime_mapping(connection: Any) -> dict[str, Any]:
    lanes = set(connection.lane.getIDList())
    required_lanes = {
        design.APPROACH_LANE_ID,
        f"{design.PRIMARY_EDGE_ID}_0",
        f"{design.RETURN_EDGE_ID}_0",
    }
    missing = sorted(required_lanes - lanes)
    if missing:
        raise ServiceMappingRunError(f"compiled network lacks lanes: {missing}")
    controlled = connection.trafficlight.getControlledLinks(design.TLS_ID)
    normalized = tuple(
        tuple((str(link[0]), str(link[1])) for link in group)
        for group in controlled
    )
    expected = (
        ((design.APPROACH_LANE_ID, f"{design.PRIMARY_EDGE_ID}_0"),),
        ((design.APPROACH_LANE_ID, f"{design.RETURN_EDGE_ID}_0"),),
    )
    if normalized != expected:
        raise ServiceMappingRunError(
            f"controlled-link order differs from PRIMARY/RETURN design: {normalized!r}"
        )
    return {
        "required_lanes_present": True,
        "controlled_links": [[list(link) for link in group] for group in normalized],
    }


def _due_vehicle_count(time_seconds: float) -> int:
    if time_seconds < 0.0:
        return 0
    return min(
        design.SOURCE_VEHICLE_COUNT,
        int(math.floor((time_seconds + 1e-9) / design.SOURCE_HEADWAY_SECONDS)) + 1,
    )


def _execute_point(
    point: design.MappingPoint,
    assets_directory: Path,
    *,
    sumo_binary: str,
) -> dict[str, Any]:
    import traci  # type: ignore[import-not-found]

    label = f"service-map-{point.point_id}-{os.getpid()}"
    command = [
        sumo_binary,
        "-c",
        str(assets_directory / "mapping.sumocfg"),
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
    traci.start(command, label=label, stdout=subprocess.DEVNULL)
    connection = traci.getConnection(label)
    planned_ids = {
        f"passage_{index:05d}" for index in range(1, design.SOURCE_VEHICLE_COUNT + 1)
    }
    departed: set[str] = set()
    arrived: set[str] = set()
    collisions: set[str] = set()
    teleports: set[str] = set()
    last_edge: dict[str, str] = {}
    primary_crossings = 0
    return_crossings = 0
    signal_readback_mismatches = 0
    maximum_ledger_residual = 0
    cycle_samples = 0
    saturated_supply_cycle_samples = 0
    queued_cycle_samples = 0
    minimum_cycle_start_occupied = design.SOURCE_VEHICLE_COUNT
    minimum_cycle_start_queued = design.SOURCE_VEHICLE_COUNT
    minimum_cycle_start_due_pending = design.SOURCE_VEHICLE_COUNT
    executed_steps = 0
    mapping: dict[str, Any] = {}
    try:
        mapping = _validate_runtime_mapping(connection)
        while connection.simulation.getTime() < design.RUN_END_SECONDS - 1e-9:
            before = float(connection.simulation.getTime())
            if before >= design.WARMUP_SECONDS - 1e-9:
                elapsed_steps = round(
                    (before - design.WARMUP_SECONDS) / design.STEP_SECONDS
                )
                cycle_steps = round(
                    design.SERVICE_CYCLE_SECONDS / design.STEP_SECONDS
                )
                if elapsed_steps % cycle_steps == 0:
                    approach_ids = tuple(
                        connection.lane.getLastStepVehicleIDs(
                            design.APPROACH_LANE_ID
                        )
                    )
                    queued = sum(
                        connection.vehicle.getSpeed(vehicle_id)
                        <= design.STOPPED_SPEED_MPS
                        for vehicle_id in approach_ids
                    )
                    due_pending = _due_vehicle_count(before) - len(departed)
                    cycle_samples += 1
                    minimum_cycle_start_occupied = min(
                        minimum_cycle_start_occupied, len(approach_ids)
                    )
                    minimum_cycle_start_queued = min(
                        minimum_cycle_start_queued, queued
                    )
                    minimum_cycle_start_due_pending = min(
                        minimum_cycle_start_due_pending, due_pending
                    )
                    saturated_supply_cycle_samples += (
                        len(approach_ids) > 0 and due_pending > 0
                    )
                    queued_cycle_samples += queued > 0

            state = design.signal_state(before, point.primary_green_seconds)
            connection.trafficlight.setRedYellowGreenState(design.TLS_ID, state)
            if connection.trafficlight.getRedYellowGreenState(design.TLS_ID) != state:
                signal_readback_mismatches += 1
                raise ServiceMappingRunError("traffic-light command readback mismatch")

            connection.simulationStep()
            executed_steps += 1
            now = float(connection.simulation.getTime())
            departed.update(connection.simulation.getDepartedIDList())
            arrived.update(connection.simulation.getArrivedIDList())
            collisions.update(connection.simulation.getCollidingVehiclesIDList())
            teleports.update(connection.simulation.getStartingTeleportIDList())
            teleports.update(connection.simulation.getEndingTeleportIDList())
            active_ids = set(connection.vehicle.getIDList())
            unknown = (departed | arrived | active_ids) - planned_ids
            if unknown:
                raise ServiceMappingRunError(
                    f"unknown vehicle identities: {sorted(unknown)[:3]}"
                )
            ledger_residual = len(departed) - len(arrived) - len(active_ids)
            maximum_ledger_residual = max(
                maximum_ledger_residual, abs(ledger_residual)
            )
            if ledger_residual != 0 or not arrived <= departed or active_ids & arrived:
                raise ServiceMappingRunError("vehicle identity ledger does not close")

            for vehicle_id in active_ids:
                road_id = str(connection.vehicle.getRoadID(vehicle_id))
                if not road_id or road_id.startswith(":"):
                    continue
                previous = last_edge.get(vehicle_id)
                if previous != road_id:
                    if design.WARMUP_SECONDS < now <= design.RUN_END_SECONDS + 1e-9:
                        if road_id == design.PRIMARY_EDGE_ID:
                            primary_crossings += 1
                        elif road_id == design.RETURN_EDGE_ID:
                            return_crossings += 1
                    last_edge[vehicle_id] = road_id
    finally:
        connection.close()

    expected_steps = round(design.RUN_END_SECONDS / design.STEP_SECONDS)
    technically_valid = all(
        (
            executed_steps == expected_steps,
            cycle_samples == design.OBSERVATION_CYCLES,
            saturated_supply_cycle_samples == design.OBSERVATION_CYCLES,
            minimum_cycle_start_occupied > 0,
            minimum_cycle_start_due_pending > 0,
            signal_readback_mismatches == 0,
            not collisions,
            not teleports,
            maximum_ledger_residual == 0,
        )
    )
    return {
        "point_id": point.point_id,
        "primary_green_seconds": point.primary_green_seconds,
        "observation_seconds": design.OBSERVATION_SECONDS,
        "primary_crossings": primary_crossings,
        "return_crossings": return_crossings,
        "primary_rate_veh_per_s": primary_crossings / design.OBSERVATION_SECONDS,
        "cycle_start_sample_count": cycle_samples,
        "saturated_supply_cycle_start_count": saturated_supply_cycle_samples,
        "queued_cycle_start_count": queued_cycle_samples,
        "minimum_cycle_start_approach_occupied": minimum_cycle_start_occupied,
        "minimum_cycle_start_approach_queued": minimum_cycle_start_queued,
        "minimum_cycle_start_due_not_inserted": minimum_cycle_start_due_pending,
        "departed_vehicle_count": len(departed),
        "arrived_vehicle_count": len(arrived),
        "collision_vehicle_count": len(collisions),
        "teleport_vehicle_count": len(teleports),
        "signal_readback_mismatch_count": signal_readback_mismatches,
        "maximum_vehicle_ledger_residual": maximum_ledger_residual,
        "executed_simulation_steps": executed_steps,
        "runtime_mapping": mapping,
        "technically_valid": technically_valid,
    }


def run_study(arguments: argparse.Namespace) -> int:
    output = arguments.output_dir.resolve()
    if output.exists():
        raise ServiceMappingRunError(f"output directory already exists: {output}")
    output.mkdir(parents=True)
    started = time.time()
    config = _load_config(arguments.config.resolve())
    _validate_config(config)

    sumo_version = _binary_version(arguments.sumo_binary)
    netconvert_version = _binary_version(arguments.netconvert_binary)
    environment = {
        "design_id": design.DESIGN_ID,
        "hostname": platform.node(),
        "platform": platform.platform(),
        "python": sys.version,
        "sumo": sumo_version,
        "netconvert": netconvert_version,
    }
    _write_json(output / "environment.json", environment)
    if not _reports_sumo_125(sumo_version) or not _reports_sumo_125(
        netconvert_version
    ):
        raise ServiceMappingRunError("SUMO and netconvert must both report version 1.25.0")

    assets = output / "inputs" / "all_primary"
    _compile_assets(assets, arguments.netconvert_binary)

    observations: list[dict[str, Any]] = []
    for point in design.mapping_points():
        row = _execute_point(
            point,
            assets,
            sumo_binary=arguments.sumo_binary,
        )
        observations.append(row)
        with (output / "run.log").open("a", encoding="utf-8", newline="\n") as log:
            log.write(
                f"{point.point_id} valid={row['technically_valid']} "
                f"primary={row['primary_crossings']} "
                "saturated_supply_cycles="
                f"{row['saturated_supply_cycle_start_count']} "
                f"queued_cycles={row['queued_cycle_start_count']}\n"
            )
        _write_json(output / "observations.json", observations)

    mapping_config = config["target_mapping"]
    decision = design.select_service_programs(
        observations,
        absolute_rate_tolerance_veh_per_s=float(
            mapping_config["absolute_rate_tolerance_veh_per_s"]
        ),
        relative_rate_tolerance=float(mapping_config["relative_rate_tolerance"]),
        cumulative_deficit_absolute_tolerance_vehicles=float(
            mapping_config["cumulative_deficit_absolute_tolerance_vehicles"]
        ),
        cumulative_deficit_relative_tolerance=float(
            mapping_config["cumulative_deficit_relative_tolerance"]
        ),
    )
    _write_json(output / "mapping-decision.json", decision)
    exit_code = 0 if decision["status"] == "CHARACTERIZED" else 2
    run_summary = {
        "status": (
            "COMPLETED_CHARACTERIZED" if exit_code == 0 else "COMPLETED_HOLD"
        ),
        "exit_code": exit_code,
        "planned_point_count": len(design.mapping_points()),
        "executed_point_count": len(observations),
        "technically_valid_point_count": sum(
            row["technically_valid"] for row in observations
        ),
        "executed_simulation_steps": sum(
            row["executed_simulation_steps"] for row in observations
        ),
        "mapping_decision": decision["status"],
        "mapping_reason": decision["reason"],
        "elapsed_wall_seconds": time.time() - started,
    }
    _write_json(output / "run-summary.json", run_summary)
    return exit_code


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--sumo-binary", required=True)
    parser.add_argument("--netconvert-binary", required=True)
    parser.add_argument("--config", required=True, type=Path)
    return parser


def main() -> int:
    arguments = _parser().parse_args()
    output = arguments.output_dir.resolve()
    existed = output.exists()
    try:
        return run_study(arguments)
    except Exception as error:
        if not existed and output.is_dir():
            _write_json(
                output / "run-summary.json",
                {"status": "FAILED", "error": f"{type(error).__name__}: {error}"},
            )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
