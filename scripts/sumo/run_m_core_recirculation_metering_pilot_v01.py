#!/usr/bin/env python3
"""Run the fixed identity-preserving entry-metering pilot in SUMO."""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import platform
import subprocess
import sys
import time
from collections import Counter
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import recirculation_metering_pilot_v01 as design  # noqa: E402


class PilotRunError(RuntimeError):
    """The runner could not produce an interpretable endpoint."""


class PrefixMismatch(PilotRunError):
    """An independently rerun arm did not reproduce the registered 600 s state."""


class CaseExecutionFailure(PilotRunError):
    """A case stopped after a known number of simulation steps."""

    def __init__(self, cause: Exception, executed_steps: int) -> None:
        super().__init__(f"{type(cause).__name__}: {cause}")
        self.executed_steps = executed_steps


def _plain(value: Any) -> Any:
    if is_dataclass(value):
        return {key: _plain(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_plain(item) for item in value]
    if hasattr(value, "value"):
        return value.value
    return value


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(_plain(value), allow_nan=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _load_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise PilotRunError("config root must be an object")
    return value


def _version(binary: str) -> dict[str, Any]:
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


RUN_END_SECONDS = design.RUN_END_SECONDS
FLOW_EDGES = {
    "A": ("UPSTREAM",),
    "B": ("DOWNSTREAM",),
    "C": ("RETURN_OUT", "PRIMARY_SHARED", "PRIMARY_DEDICATED"),
}
REQUIRED_LANES = {
    "SOURCE_HOLD_0",
    "SOURCE_RELEASE_0",
    "UPSTREAM_0",
    "UPSTREAM_1",
    "DOWNSTREAM_0",
    "DOWNSTREAM_1",
    "RETURN_OUT_0",
    "RETURN_HOLD_0",
    "RETURN_RELEASE_0",
    "PRIMARY_SHARED_0",
    "PRIMARY_DEDICATED_0",
}


def _validate_config(config: dict[str, Any]) -> None:
    """Reject a configuration that would change the registered experiment."""

    checks = {
        "design_id": config.get("design_id") == design.DESIGN_ID,
        "case_count": config.get("case_matrix", {}).get("planned_case_count") == 8,
        "step_seconds": config.get("simulation", {}).get("step_seconds")
        == design.STEP_SECONDS,
        "run_end": config.get("simulation", {}).get("end_seconds")
        == design.RUN_END_SECONDS,
        "saved_state_disabled": config.get("simulation", {}).get(
            "saved_state_branching_allowed"
        )
        is False,
        "source_count": config.get("fixed_network_and_demand", {}).get(
            "source_vehicle_count"
        )
        == 150,
        "target_red_steps": config.get("meter_program", {}).get(
            "commanded_red_steps"
        )
        == 700,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise PilotRunError(f"config differs from executable design: {failed}")


def _compile_assets(case: Any, directory: Path, netconvert: str) -> None:
    assets = directory / "assets"
    assets.mkdir(parents=True)
    for name, content in design.plain_xml_assets(case).items():
        (assets / name).write_text(content, encoding="utf-8", newline="\n")
    command = [
        netconvert,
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
    ]
    completed = subprocess.run(
        command,
        cwd=assets,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    (directory / "netconvert.stdout.log").write_text(completed.stdout, encoding="utf-8")
    (directory / "netconvert.stderr.log").write_text(completed.stderr, encoding="utf-8")
    if completed.returncode != 0 or not (assets / "network.net.xml").is_file():
        raise PilotRunError(f"netconvert failed with return code {completed.returncode}")


def _expected_controlled_links(geometry: Any) -> dict[str, tuple[tuple[tuple[str, str], ...], ...]]:
    if geometry is design.ApproachGeometry.SEPARATE_LANES:
        c_links = (
            (("DOWNSTREAM_0", "RETURN_OUT_0"),),
            (("DOWNSTREAM_1", "PRIMARY_DEDICATED_0"),),
            (("DOWNSTREAM_1", "PRIMARY_SHARED_0"),),
        )
    else:
        c_links = (
            (("DOWNSTREAM_0", "RETURN_OUT_0"),),
            (("DOWNSTREAM_0", "PRIMARY_SHARED_0"),),
            (("DOWNSTREAM_1", "PRIMARY_DEDICATED_0"),),
        )
    return {
        design.C_TLS_ID: c_links,
        design.SOURCE_METER_TLS_ID: (
            (("SOURCE_HOLD_0", "SOURCE_RELEASE_0"),),
        ),
        design.RETURN_METER_TLS_ID: (
            (("RETURN_HOLD_0", "RETURN_RELEASE_0"),),
        ),
    }


def _validate_runtime_mapping(connection: Any, geometry: Any) -> dict[str, Any]:
    available_lanes = set(connection.lane.getIDList())
    missing_lanes = sorted(REQUIRED_LANES - available_lanes)
    if missing_lanes:
        raise PilotRunError(f"compiled network lacks required lanes: {missing_lanes}")

    observed: dict[str, tuple[tuple[tuple[str, str], ...], ...]] = {}
    available_tls = set(connection.trafficlight.getIDList())
    for tls_id, expected in _expected_controlled_links(geometry).items():
        if tls_id not in available_tls:
            raise PilotRunError(f"compiled network lacks traffic light {tls_id}")
        raw_groups = connection.trafficlight.getControlledLinks(tls_id)
        groups = tuple(
            tuple((str(link[0]), str(link[1])) for link in group)
            for group in raw_groups
        )
        observed[tls_id] = groups
        if groups != expected:
            raise PilotRunError(
                f"compiled controlled links differ for {tls_id}: {groups!r}"
            )
    return {"required_lanes_present": True, "controlled_links": _plain(observed)}


def _near_entry_stopped(connection: Any, lane_id: str) -> bool:
    for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id):
        if (
            connection.vehicle.getSpeed(vehicle_id) <= design.STOPPED_SPEED_MPS
            and connection.vehicle.getLanePosition(vehicle_id)
            <= design.BOUNDARY_ZONE_METERS
        ):
            return True
    return False


def _stopped_at_stopline_ids(connection: Any, lane_id: str) -> tuple[str, ...]:
    lane_length = connection.lane.getLength(lane_id)
    return tuple(
        sorted(
            vehicle_id
            for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id)
            if connection.vehicle.getSpeed(vehicle_id) <= design.STOPPED_SPEED_MPS
            and connection.vehicle.getLanePosition(vehicle_id)
            >= lane_length - design.BOUNDARY_ZONE_METERS
        )
    )


def _front_stopped_at_stopline(connection: Any, lane_id: str) -> str | None:
    candidates = _stopped_at_stopline_ids(connection, lane_id)
    if not candidates:
        return None
    return max(candidates, key=connection.vehicle.getLanePosition)


def _leader_is_stopped_on_path(
    connection: Any, upstream_vehicle_id: str, receiving_lane_id: str
) -> bool:
    leader = connection.vehicle.getLeader(
        upstream_vehicle_id, design.MAXIMUM_LEADER_GAP_METERS
    )
    if not leader:
        return False
    leader_id, _gap = leader
    return (
        connection.vehicle.getSpeed(leader_id) <= design.STOPPED_SPEED_MPS
        and connection.vehicle.getLaneID(leader_id) == receiving_lane_id
    )


def _path_is_constrained(
    connection: Any,
    receiving_lane_id: str,
    upstream_lane_ids: tuple[str, ...],
) -> bool:
    if not _near_entry_stopped(connection, receiving_lane_id):
        return False
    for upstream_lane_id in upstream_lane_ids:
        vehicle_id = _front_stopped_at_stopline(connection, upstream_lane_id)
        if vehicle_id is not None and _leader_is_stopped_on_path(
            connection, vehicle_id, receiving_lane_id
        ):
            return True
    return False


def _cascade_flags(connection: Any, geometry: Any) -> tuple[bool, bool]:
    path = design.CASCADE_PATH_LANES_BY_GEOMETRY[geometry]
    flags = []
    for boundary in ("B", "A"):
        flags.append(
            any(
                _path_is_constrained(connection, receiving, tuple(incoming))
                for receiving, incoming in path[boundary]
            )
        )
    return flags[0], flags[1]


def _primary_vehicle_stopped_at_c(connection: Any, geometry: Any) -> bool:
    lanes = (
        ("DOWNSTREAM_1",)
        if geometry is design.ApproachGeometry.SEPARATE_LANES
        else ("DOWNSTREAM_0", "DOWNSTREAM_1")
    )
    for lane_id in lanes:
        lane_length = connection.lane.getLength(lane_id)
        for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id):
            if (
                connection.vehicle.getSpeed(vehicle_id) > design.STOPPED_SPEED_MPS
                or connection.vehicle.getLanePosition(vehicle_id)
                < lane_length - design.BOUNDARY_ZONE_METERS
            ):
                continue
            route = connection.vehicle.getRoute(vehicle_id)
            route_index = connection.vehicle.getRouteIndex(vehicle_id)
            if (
                route_index + 1 < len(route)
                and route[route_index + 1]
                in {"PRIMARY_SHARED", "PRIMARY_DEDICATED"}
            ):
                return True
    return False


def _return_vehicle_stopped_at_c(connection: Any) -> bool:
    """Whether a return-bound vehicle is stopped at C despite a green return link."""

    lane_id = "DOWNSTREAM_0"
    lane_length = connection.lane.getLength(lane_id)
    for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id):
        if (
            connection.vehicle.getSpeed(vehicle_id) > design.STOPPED_SPEED_MPS
            or connection.vehicle.getLanePosition(vehicle_id)
            < lane_length - design.BOUNDARY_ZONE_METERS
        ):
            continue
        route = connection.vehicle.getRoute(vehicle_id)
        route_index = connection.vehicle.getRouteIndex(vehicle_id)
        if (
            route_index + 1 < len(route)
            and route[route_index + 1] == "RETURN_OUT"
            and _leader_is_stopped_on_path(connection, vehicle_id, "RETURN_OUT_0")
        ):
            return True
    return False


def _queue_vehicle_ids(connection: Any, edge_ids: Sequence[str]) -> tuple[str, ...]:
    queued: set[str] = set()
    for edge_id in edge_ids:
        for vehicle_id in connection.edge.getLastStepVehicleIDs(edge_id):
            if connection.vehicle.getSpeed(vehicle_id) <= design.STOPPED_SPEED_MPS:
                queued.add(vehicle_id)
    return tuple(sorted(queued))


def _capture_prefix_state(
    connection: Any,
    *,
    departed: set[str],
    arrived: set[str],
    planned_departures: dict[str, float],
    edge_entries: dict[str, int],
) -> dict[str, Any]:
    now = float(connection.simulation.getTime())
    active_ids = tuple(sorted(connection.vehicle.getIDList()))
    due = {
        vehicle_id
        for vehicle_id, depart_seconds in planned_departures.items()
        if depart_seconds <= now + 1e-9
    }
    vehicles = []
    for vehicle_id in active_ids:
        vehicles.append(
            {
                "vehicle_id": vehicle_id,
                "road_id": connection.vehicle.getRoadID(vehicle_id),
                "lane_id": connection.vehicle.getLaneID(vehicle_id),
                "lane_position": float(connection.vehicle.getLanePosition(vehicle_id)),
                "speed": float(connection.vehicle.getSpeed(vehicle_id)),
                "acceleration": float(connection.vehicle.getAcceleration(vehicle_id)),
                "route_id": connection.vehicle.getRouteID(vehicle_id),
                "route_index": int(connection.vehicle.getRouteIndex(vehicle_id)),
            }
        )
    return {
        "simulation_time": now,
        "active_vehicle_ids": list(active_ids),
        "vehicle_states": vehicles,
        "departed_vehicle_ids": sorted(departed),
        "arrived_vehicle_ids": sorted(arrived),
        "due_but_not_inserted_source_vehicle_ids": sorted(due - departed),
        "cumulative_external_edge_entries": dict(sorted(edge_entries.items())),
        "vehicle_ledger": {
            "departed": len(departed),
            "arrived": len(arrived),
            "active": len(active_ids),
            "residual": len(departed) - len(arrived) - len(active_ids),
        },
        "traffic_light_states": {
            tls_id: connection.trafficlight.getRedYellowGreenState(tls_id)
            for tls_id in (
                design.C_TLS_ID,
                design.SOURCE_METER_TLS_ID,
                design.RETURN_METER_TLS_ID,
            )
        },
    }


def _compare_prefix_states(
    reference: dict[str, Any], candidate: dict[str, Any]
) -> dict[str, Any]:
    fields = sorted(set(reference) | set(candidate))
    mismatched = [field for field in fields if reference.get(field) != candidate.get(field)]
    return {
        "equal": not mismatched,
        "comparison_method": "DIRECT_STRUCTURED_EQUALITY",
        "mismatched_top_level_fields": mismatched,
    }


def _endpoint_by_time(summary: dict[str, Any], end_seconds: float) -> dict[str, Any]:
    for endpoint in summary["endpoint_metrics"]:
        if math.isclose(float(endpoint["end_time_seconds"]), end_seconds, abs_tol=1e-9):
            return endpoint
    raise PilotRunError(f"case summary lacks endpoint {end_seconds}")


def _run_case(
    case: Any,
    directory: Path,
    *,
    sumo: str,
    netconvert: str,
    reference_prefix: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    directory.mkdir(parents=True)
    _compile_assets(case, directory, netconvert)

    import traci  # type: ignore[import-not-found]

    plans = design.build_vehicle_plans()
    planned_departures = {plan.vehicle_id: plan.depart_seconds for plan in plans}
    planned_ids = set(planned_departures)
    if len(planned_departures) != 150:
        raise PilotRunError("vehicle identities are not the fixed 150-source population")

    label = f"metering-{case.case_id}-{os.getpid()}"
    command = [
        sumo,
        "-c",
        str(directory / "assets" / "pilot.sumocfg"),
        "--step-length",
        str(design.STEP_SECONDS),
        "--begin",
        "0",
        "--end",
        str(RUN_END_SECONDS),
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
    traci.start(command, label=label)
    connection = traci.getConnection(label)

    departed: set[str] = set()
    arrived: set[str] = set()
    last_edge: dict[str, str] = {}
    edge_entries = {edge_id: 0 for edge_id in design.EDGE_IDS}
    collision_ids: set[str] = set()
    teleport_ids: set[str] = set()
    emergency_braking_ids: set[str] = set()
    b_flags: list[bool] = []
    a_flags: list[bool] = []
    c_exposure_flags: list[bool] = []
    target_red_queue_flags: list[bool] = []
    network_time = {end: 0.0 for end in design.ANALYSIS_END_TIMES_SECONDS}
    pending_time = {end: 0.0 for end in design.ANALYSIS_END_TIMES_SECONDS}
    terminal: dict[float, dict[str, int]] = {}
    command_counts: Counter[str] = Counter()
    command_readback_mismatches = 0
    maximum_stopped = 0
    maximum_source_queue = 0
    maximum_return_queue = 0
    target_red_held_vehicle_time = 0.0
    target_release_entries = 0
    source_storage_overflow = False
    return_storage_overflow = False
    return_queue_reached_c = False
    source_entry_delay = False
    prefix_state: dict[str, Any] | None = None
    prefix_comparison: dict[str, Any] | None = None
    active_ids: set[str] = set()
    maximum_ledger_residual = 0
    trace_path = directory / "trace.jsonl.gz"

    mapping: dict[str, Any] = {}
    executed_steps = 0
    try:
        mapping = _validate_runtime_mapping(connection, case.approach_geometry)
        with gzip.open(trace_path, "wt", encoding="utf-8", newline="\n") as trace:
            while connection.simulation.getTime() < RUN_END_SECONDS - 1e-9:
                before = float(connection.simulation.getTime())
                if math.isclose(before, design.EVENT_ONSET_SECONDS, abs_tol=1e-9):
                    prefix_state = _capture_prefix_state(
                        connection,
                        departed=departed,
                        arrived=arrived,
                        planned_departures=planned_departures,
                        edge_entries=edge_entries,
                    )
                    _write_json(directory / "prefix-state-600.json", prefix_state)
                    if reference_prefix is None:
                        prefix_comparison = {
                            "equal": True,
                            "comparison_method": "REFERENCE_ARM",
                            "mismatched_top_level_fields": [],
                        }
                    else:
                        prefix_comparison = _compare_prefix_states(
                            reference_prefix, prefix_state
                        )
                        _write_json(
                            directory / "prefix-comparison-600.json", prefix_comparison
                        )
                        if not prefix_comparison["equal"]:
                            raise PrefixMismatch(
                                "600 s direct state mismatch in fields "
                                f"{prefix_comparison['mismatched_top_level_fields']}"
                            )

                c_service = design.primary_exit_service_state(before, case.arm)
                meters = design.meter_signal_states(before, case.arm)
                commands = {
                    design.C_TLS_ID: c_service.red_yellow_green_state,
                    design.SOURCE_METER_TLS_ID: meters.source_state,
                    design.RETURN_METER_TLS_ID: meters.return_state,
                }
                for tls_id, state in commands.items():
                    connection.trafficlight.setRedYellowGreenState(tls_id, state)
                    command_counts[f"{tls_id}:{state}"] += 1
                    if connection.trafficlight.getRedYellowGreenState(tls_id) != state:
                        command_readback_mismatches += 1
                if command_readback_mismatches:
                    raise PilotRunError("traffic-light command readback mismatch")

                connection.simulationStep()
                executed_steps += 1
                now = float(connection.simulation.getTime())
                departed.update(connection.simulation.getDepartedIDList())
                arrived.update(connection.simulation.getArrivedIDList())
                collision_ids.update(connection.simulation.getCollidingVehiclesIDList())
                teleport_ids.update(connection.simulation.getStartingTeleportIDList())
                teleport_ids.update(connection.simulation.getEndingTeleportIDList())
                active_ids = set(connection.vehicle.getIDList())
                unknown = (departed | arrived | active_ids) - planned_ids
                if unknown:
                    raise PilotRunError(f"unknown vehicle identities: {sorted(unknown)[:3]}")
                if not arrived <= departed or active_ids & arrived:
                    raise PilotRunError("vehicle identity partition is inconsistent")

                due = {
                    vehicle_id
                    for vehicle_id, depart_seconds in planned_departures.items()
                    if depart_seconds <= now + 1e-9
                }
                pending_ids = due - departed
                ledger_residual = len(departed) - len(arrived) - len(active_ids)
                maximum_ledger_residual = max(
                    maximum_ledger_residual, abs(ledger_residual)
                )
                if ledger_residual != 0:
                    raise PilotRunError("vehicle ledger does not close")

                step_entries: Counter[str] = Counter()
                stopped = 0
                for vehicle_id in sorted(active_ids):
                    speed = connection.vehicle.getSpeed(vehicle_id)
                    acceleration = connection.vehicle.getAcceleration(vehicle_id)
                    if speed <= design.STOPPED_SPEED_MPS:
                        stopped += 1
                    if (
                        acceleration
                        <= -design.EMERGENCY_DECELERATION_MPS2 + 1e-9
                    ):
                        emergency_braking_ids.add(vehicle_id)
                    road_id = connection.vehicle.getRoadID(vehicle_id)
                    if road_id and not road_id.startswith(":"):
                        previous = last_edge.get(vehicle_id)
                        if previous != road_id:
                            if road_id in edge_entries:
                                edge_entries[road_id] += 1
                                step_entries[road_id] += 1
                            last_edge[vehicle_id] = road_id
                maximum_stopped = max(maximum_stopped, stopped)

                b_constrained, a_constrained = _cascade_flags(
                    connection, case.approach_geometry
                )
                if design.EVENT_ONSET_SECONDS < now <= 960.0 + 1e-9:
                    b_flags.append(b_constrained)
                    a_flags.append(a_constrained)

                if (
                    case.arm is not design.StudyArm.NO_EVENT_NO_METER
                    and design.EVENT_ONSET_SECONDS < now
                    <= design.EVENT_RECOVERY_END_SECONDS + 1e-9
                ):
                    c_exposure_flags.append(
                        not c_service.primary_exit_open
                        and _primary_vehicle_stopped_at_c(
                            connection, case.approach_geometry
                        )
                    )

                source_queue = _queue_vehicle_ids(connection, ("SOURCE_HOLD",))
                return_queue = _queue_vehicle_ids(
                    connection, ("RETURN_OUT", "RETURN_HOLD")
                )
                maximum_source_queue = max(maximum_source_queue, len(source_queue))
                maximum_return_queue = max(maximum_return_queue, len(return_queue))

                target_red_queue = False
                if case.arm is design.StudyArm.EVENT_SOURCE_METER:
                    held = _stopped_at_stopline_ids(connection, "SOURCE_HOLD_0")
                    target_red_queue = meters.source_state == "r" and bool(held)
                    if target_red_queue:
                        target_red_held_vehicle_time += len(held) * design.STEP_SECONDS
                    target_release_entries += step_entries["SOURCE_RELEASE"]
                elif case.arm is design.StudyArm.EVENT_RETURN_METER:
                    held = _stopped_at_stopline_ids(connection, "RETURN_HOLD_0")
                    target_red_queue = meters.return_state == "r" and bool(held)
                    if target_red_queue:
                        target_red_held_vehicle_time += len(held) * design.STEP_SECONDS
                    target_release_entries += step_entries["RETURN_RELEASE"]
                if design.EVENT_ONSET_SECONDS < now <= RUN_END_SECONDS + 1e-9:
                    target_red_queue_flags.append(target_red_queue)
                    source_entry_delay = source_entry_delay or bool(pending_ids)
                    source_storage_overflow = source_storage_overflow or (
                        case.arm is design.StudyArm.EVENT_SOURCE_METER
                        and bool(pending_ids)
                    )
                    return_blocked_at_c = _return_vehicle_stopped_at_c(connection)
                    return_storage_overflow = return_storage_overflow or (
                        case.arm is design.StudyArm.EVENT_RETURN_METER
                        and return_blocked_at_c
                    )
                    return_queue_reached_c = (
                        return_queue_reached_c or return_blocked_at_c
                    )

                for end_seconds in design.ANALYSIS_END_TIMES_SECONDS:
                    if design.EVENT_ONSET_SECONDS < now <= end_seconds + 1e-9:
                        network_time[end_seconds] += len(active_ids) * design.STEP_SECONDS
                        pending_time[end_seconds] += len(pending_ids) * design.STEP_SECONDS
                    if math.isclose(now, end_seconds, abs_tol=design.STEP_SECONDS / 2):
                        terminal[end_seconds] = {
                            "network": len(active_ids),
                            "pending": len(pending_ids),
                            "stopped": stopped,
                            "system": len(active_ids) + len(pending_ids),
                        }

                trace.write(
                    json.dumps(
                        {
                            "time_seconds": now,
                            "active": len(active_ids),
                            "due_not_inserted": len(pending_ids),
                            "stopped": stopped,
                            "b_receiving_constraint": b_constrained,
                            "a_receiving_constraint": a_constrained,
                            "c_state": commands[design.C_TLS_ID],
                            "source_meter_state": commands[design.SOURCE_METER_TLS_ID],
                            "return_meter_state": commands[design.RETURN_METER_TLS_ID],
                            "source_queue": len(source_queue),
                            "return_queue": len(return_queue),
                            "ledger_residual": ledger_residual,
                        },
                        allow_nan=False,
                        separators=(",", ":"),
                        sort_keys=True,
                    )
                    + "\n"
                )
    except Exception as error:
        raise CaseExecutionFailure(error, executed_steps) from error
    finally:
        connection.close()

    if prefix_state is None or prefix_comparison is None:
        raise PilotRunError("600 s prefix state was not captured")
    if set(departed) - planned_ids or len(departed) != len(arrived) + len(active_ids):
        raise PilotRunError("final vehicle identity ledger does not close")

    expected_target_red = 700 if case.arm in {
        design.StudyArm.EVENT_RETURN_METER,
        design.StudyArm.EVENT_SOURCE_METER,
    } else 0
    source_red = command_counts[f"{design.SOURCE_METER_TLS_ID}:r"]
    return_red = command_counts[f"{design.RETURN_METER_TLS_ID}:r"]
    expected_source_red = (
        expected_target_red
        if case.arm is design.StudyArm.EVENT_SOURCE_METER
        else 0
    )
    expected_return_red = (
        expected_target_red
        if case.arm is design.StudyArm.EVENT_RETURN_METER
        else 0
    )
    command_schedule_passed = (
        source_red == expected_source_red
        and return_red == expected_return_red
        and sum(command_counts.values()) == 3 * int(RUN_END_SECONDS / design.STEP_SECONDS)
    )
    if not command_schedule_passed:
        raise PilotRunError(
            "executed meter command counts differ from the fixed programme"
        )

    classification = design.classify_cascade(
        b_flags,
        a_flags,
        start_time_seconds=design.EVENT_ONSET_SECONDS + design.STEP_SECONDS,
    )
    c_intervals = design.persistent_intervals(
        c_exposure_flags,
        start_time_seconds=design.EVENT_ONSET_SECONDS + design.STEP_SECONDS,
    )
    target_queue_intervals = design.persistent_intervals(
        target_red_queue_flags,
        start_time_seconds=design.EVENT_ONSET_SECONDS + design.STEP_SECONDS,
    )
    endpoints = []
    for end_seconds in design.ANALYSIS_END_TIMES_SECONDS:
        if end_seconds not in terminal:
            raise PilotRunError(f"terminal endpoint {end_seconds} was not observed")
        endpoint = design.EndpointMetrics(
            end_seconds,
            network_time[end_seconds],
            pending_time[end_seconds],
            terminal[end_seconds]["system"],
        )
        endpoints.append(_plain(endpoint) | {
            "total_system_vehicle_time_seconds": (
                endpoint.total_system_vehicle_time_seconds
            )
        })

    all_stopped_960 = (
        terminal[960.0]["network"] > 0
        and terminal[960.0]["stopped"] == terminal[960.0]["network"]
    )
    harms = []
    if source_storage_overflow or return_storage_overflow:
        harms.append("meter_queue_exceeds_80_m_holding_section")
    if (
        case.arm is design.StudyArm.EVENT_RETURN_METER
        and return_queue_reached_c
    ):
        harms.append("return_meter_queue_propagates_to_C")
    if source_entry_delay:
        harms.append("source_congestion_prevents_scheduled_network_entry")
    if all_stopped_960:
        harms.append("all_network_vehicles_stopped_at_960_seconds")
    if collision_ids:
        harms.append("collision")
    if teleport_ids:
        harms.append("teleport")
    if emergency_braking_ids:
        harms.append("emergency_braking")

    summary = {
        "status": "SUCCESS",
        "technically_valid": True,
        "executed_simulation_steps": executed_steps,
        "case": _plain(case),
        "runtime_mapping": mapping,
        "prefix_state_file": "prefix-state-600.json",
        "prefix_comparison": prefix_comparison,
        "command_schedule": {
            "passed": command_schedule_passed,
            "source_red_steps": source_red,
            "return_red_steps": return_red,
            "target_red_steps_expected": expected_target_red,
            "readback_mismatches": command_readback_mismatches,
        },
        "classification": _plain(classification),
        "C_stopped_exposure_intervals": _plain(c_intervals),
        "C_stopped_exposure_passed": bool(c_intervals),
        "target_red_queue_intervals": _plain(target_queue_intervals),
        "target_red_queue_persistent": bool(target_queue_intervals),
        "target_red_held_vehicle_time_seconds": target_red_held_vehicle_time,
        "target_release_entry_count": target_release_entries,
        "endpoint_metrics": endpoints,
        "terminal_counts": {str(int(key)): value for key, value in terminal.items()},
        "edge_entries": edge_entries,
        "maximum_stopped_vehicle_count": maximum_stopped,
        "maximum_SOURCE_meter_queue": maximum_source_queue,
        "maximum_RETURN_meter_queue": maximum_return_queue,
        "meter_queue_storage_overflow": (
            source_storage_overflow or return_storage_overflow
        ),
        "C_return_movement_blockage": return_queue_reached_c,
        "due_but_not_inserted_source_vehicle_time_seconds": pending_time[1200.0],
        "planned_vehicle_count": len(plans),
        "departed_vehicle_count": len(departed),
        "arrived_vehicle_count": len(arrived),
        "active_vehicle_count_final": len(active_ids),
        "maximum_absolute_ledger_residual": maximum_ledger_residual,
        "collision_vehicle_ids_count": len(collision_ids),
        "teleport_vehicle_ids_count": len(teleport_ids),
        "emergency_braking_vehicle_ids_count": len(emergency_braking_ids),
        "policy_harms": harms,
    }
    _write_json(directory / "case-summary.json", summary)
    return summary, prefix_state


def _run_case_recorded(
    case: Any,
    directory: Path,
    *,
    sumo: str,
    netconvert: str,
    reference_prefix: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    try:
        return _run_case(
            case,
            directory,
            sumo=sumo,
            netconvert=netconvert,
            reference_prefix=reference_prefix,
        )
    except Exception as error:
        executed_steps = getattr(error, "executed_steps", None)
        if executed_steps is None:
            trace_path = directory / "trace.jsonl.gz"
            if trace_path.is_file():
                with gzip.open(trace_path, "rt", encoding="utf-8") as trace:
                    executed_steps = sum(1 for _ in trace)
            else:
                executed_steps = 0
        summary = {
            "status": "TECHNICAL_INVALID",
            "technically_valid": False,
            "case": _plain(case),
            "error": f"{type(error).__name__}: {error}",
            "executed_simulation_steps": int(executed_steps),
        }
        directory.mkdir(parents=True, exist_ok=True)
        _write_json(directory / "case-summary.json", summary)
        return summary, None


def _phase_one_assessment(
    no_event: dict[str, Any], event_open: dict[str, Any]
) -> dict[str, Any]:
    checks = {
        "both_cases_technically_valid": bool(no_event.get("technically_valid"))
        and bool(event_open.get("technically_valid")),
        "direct_pre_event_state_equality": bool(
            event_open.get("prefix_comparison", {}).get("equal")
        ),
        "no_event_is_K0": no_event.get("classification", {}).get("label") == "K0",
        "event_has_C_stopped_exposure": event_open.get(
            "C_stopped_exposure_passed"
        )
        is True,
        "event_is_K2": event_open.get("classification", {}).get("label") == "K2",
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "metered_arms_authorized": all(checks.values()),
    }


def _traffic_time(summary: dict[str, Any], end_seconds: float) -> float:
    return float(
        _endpoint_by_time(summary, end_seconds)[
            "total_system_vehicle_time_seconds"
        ]
    )


def _terminal_system_count(summary: dict[str, Any], end_seconds: float) -> int:
    return int(summary["terminal_counts"][str(int(end_seconds))]["system"])


def _strict_return_support(
    event_open: dict[str, Any],
    return_meter: dict[str, Any],
    source_meter: dict[str, Any],
) -> dict[str, Any]:
    all_valid = all(
        bool(row.get("technically_valid"))
        for row in (event_open, return_meter, source_meter)
    )
    if not all_valid:
        return {
            "status": "NOT_COMPUTED_TECHNICAL_INVALIDITY",
            "supported": False,
            "checks": {"all_three_event_arms_technically_valid": False},
        }
    return_depth = return_meter["classification"].get("cascade_depth")
    source_depth = source_meter["classification"].get("cascade_depth")
    checks = {
        "all_three_event_arms_technically_valid": True,
        "return_time_lower_than_open_at_960": _traffic_time(return_meter, 960.0)
        < _traffic_time(event_open, 960.0),
        "return_time_lower_than_open_at_1200": _traffic_time(return_meter, 1200.0)
        < _traffic_time(event_open, 1200.0),
        "return_time_lower_than_source_at_960": _traffic_time(return_meter, 960.0)
        < _traffic_time(source_meter, 960.0),
        "return_time_lower_than_source_at_1200": _traffic_time(return_meter, 1200.0)
        < _traffic_time(source_meter, 1200.0),
        "return_changes_K2_to_K1_or_K0": return_depth in {0, 1},
        "return_depth_no_greater_than_source": (
            return_depth is not None
            and source_depth is not None
            and int(return_depth) <= int(source_depth)
        ),
        "return_has_persistent_red_held_target_queue": return_meter.get(
            "target_red_queue_persistent"
        )
        is True,
        "return_terminal_1200_no_greater_than_open": _terminal_system_count(
            return_meter, 1200.0
        )
        <= _terminal_system_count(event_open, 1200.0),
        "return_terminal_1200_no_greater_than_source": _terminal_system_count(
            return_meter, 1200.0
        )
        <= _terminal_system_count(source_meter, 1200.0),
        "return_has_no_registered_policy_harms": not return_meter.get("policy_harms"),
    }
    supported = all(checks.values())
    return {
        "status": "SUPPORTED" if supported else "NOT_SUPPORTED",
        "supported": supported,
        "checks": checks,
    }


def _within_geometry_effects(
    no_event: dict[str, Any],
    event_open: dict[str, Any],
    return_meter: dict[str, Any],
    source_meter: dict[str, Any],
) -> dict[str, Any]:
    effects: dict[str, Any] = {}
    for end_seconds in design.ANALYSIS_END_TIMES_SECONDS:
        no_event_value = _traffic_time(no_event, end_seconds)
        open_value = _traffic_time(event_open, end_seconds)
        return_value = _traffic_time(return_meter, end_seconds)
        source_value = _traffic_time(source_meter, end_seconds)
        effects[str(int(end_seconds))] = {
            "event_harm": open_value - no_event_value,
            "return_meter_benefit": open_value - return_value,
            "source_meter_benefit": open_value - source_value,
            "return_targeting_advantage": source_value - return_value,
        }
    return effects


def run_study(arguments: argparse.Namespace) -> int:
    output = arguments.output_dir.resolve()
    if output.exists():
        raise PilotRunError(f"output directory already exists: {output}")
    output.mkdir(parents=True)
    started = time.time()
    config = _load_config(arguments.config.resolve())
    _validate_config(config)

    environment = {
        "design_id": design.DESIGN_ID,
        "hostname": platform.node(),
        "platform": platform.platform(),
        "python": sys.version,
        "sumo": _version(arguments.sumo_binary),
        "netconvert": _version(arguments.netconvert_binary),
    }
    _write_json(output / "environment.json", environment)

    geometry_results: dict[str, Any] = {}
    all_case_summaries: list[dict[str, Any]] = []
    technical_invalidity = False
    strict_support_by_geometry: dict[str, bool] = {}

    for geometry in design.ApproachGeometry:
        cases = {
            arm: design.PilotCase(geometry, arm)
            for arm in design.StudyArm
        }
        assets = [design.plain_xml_assets(case) for case in cases.values()]
        if any(candidate != assets[0] for candidate in assets[1:]):
            raise PilotRunError(f"arm assets differ within {geometry.value}")

        geometry_directory = output / geometry.value
        no_event, reference_prefix = _run_case_recorded(
            cases[design.StudyArm.NO_EVENT_NO_METER],
            geometry_directory / design.StudyArm.NO_EVENT_NO_METER.value,
            sumo=arguments.sumo_binary,
            netconvert=arguments.netconvert_binary,
            reference_prefix=None,
        )
        all_case_summaries.append(no_event)
        if not no_event.get("technically_valid") or reference_prefix is None:
            technical_invalidity = True
            phase = {
                "status": "FAIL",
                "reason": "NO_EVENT_TECHNICAL_INVALIDITY",
                "metered_arms_authorized": False,
            }
            _write_json(geometry_directory / "phase-1-assessment.json", phase)
            geometry_results[geometry.value] = {"phase_1": phase}
            strict_support_by_geometry[geometry.value] = False
            continue

        event_open, _ = _run_case_recorded(
            cases[design.StudyArm.EVENT_NO_METER],
            geometry_directory / design.StudyArm.EVENT_NO_METER.value,
            sumo=arguments.sumo_binary,
            netconvert=arguments.netconvert_binary,
            reference_prefix=reference_prefix,
        )
        all_case_summaries.append(event_open)
        phase = _phase_one_assessment(no_event, event_open)
        _write_json(geometry_directory / "phase-1-assessment.json", phase)
        if not event_open.get("technically_valid"):
            technical_invalidity = True
        if phase["status"] != "PASS":
            geometry_results[geometry.value] = {
                "phase_1": phase,
                "metered_arms": "SKIPPED_BY_FIXED_PHASE_1_RULE",
                "targeting_comparison_completed": False,
            }
            strict_support_by_geometry[geometry.value] = False
            continue

        return_meter, _ = _run_case_recorded(
            cases[design.StudyArm.EVENT_RETURN_METER],
            geometry_directory / design.StudyArm.EVENT_RETURN_METER.value,
            sumo=arguments.sumo_binary,
            netconvert=arguments.netconvert_binary,
            reference_prefix=reference_prefix,
        )
        source_meter, _ = _run_case_recorded(
            cases[design.StudyArm.EVENT_SOURCE_METER],
            geometry_directory / design.StudyArm.EVENT_SOURCE_METER.value,
            sumo=arguments.sumo_binary,
            netconvert=arguments.netconvert_binary,
            reference_prefix=reference_prefix,
        )
        all_case_summaries.extend((return_meter, source_meter))
        if not return_meter.get("technically_valid") or not source_meter.get(
            "technically_valid"
        ):
            technical_invalidity = True
        support = _strict_return_support(event_open, return_meter, source_meter)
        effects = (
            _within_geometry_effects(
                no_event, event_open, return_meter, source_meter
            )
            if support["status"] != "NOT_COMPUTED_TECHNICAL_INVALIDITY"
            else {"status": "NOT_COMPUTED_TECHNICAL_INVALIDITY"}
        )
        geometry_result = {
            "phase_1": phase,
            "targeting_comparison_completed": support["status"]
            != "NOT_COMPUTED_TECHNICAL_INVALIDITY",
            "effects": effects,
            "strict_return_targeted_support": support,
        }
        _write_json(geometry_directory / "geometry-summary.json", geometry_result)
        geometry_results[geometry.value] = geometry_result
        strict_support_by_geometry[geometry.value] = bool(support["supported"])

    if technical_invalidity:
        status = "TECHNICAL_INVALIDITY_STOP"
        cross_geometry = "NOT_INTERPRETED"
        exit_code = 2
    else:
        support_count = sum(strict_support_by_geometry.values())
        completed_targeting_count = sum(
            result.get("targeting_comparison_completed") is True
            for result in geometry_results.values()
        )
        if support_count == 2 and completed_targeting_count == 2:
            status = "COMPLETED"
            cross_geometry = "CROSS_GEOMETRY_DEVELOPMENT_CORRESPONDENCE"
        elif support_count == 1:
            status = "COMPLETED"
            cross_geometry = "GEOMETRY_SPECIFIC_DEVELOPMENT_RESULT_ONLY"
        elif completed_targeting_count == 2:
            status = "COMPLETED"
            cross_geometry = "NEGATIVE_TARGETING_RESULT"
        elif completed_targeting_count == 1:
            status = "COMPLETED"
            cross_geometry = "NEGATIVE_TARGETING_RESULT_IN_ONE_ELIGIBLE_GEOMETRY"
        else:
            status = "COMPLETED"
            cross_geometry = "PHASE_1_NOT_ESTABLISHED_TARGETING_NOT_RUN"
        exit_code = 0

    study_summary = {
        "status": status,
        "design_id": design.DESIGN_ID,
        "scientific_role": "DETERMINISTIC_MICROSCOPIC_MECHANISM_AND_CONTROL_LOCATION_PILOT",
        "cross_geometry_disposition": cross_geometry,
        "planned_case_count": 8,
        "executed_case_count": len(all_case_summaries),
        "successful_case_count": sum(
            row.get("status") == "SUCCESS" for row in all_case_summaries
        ),
        "planned_simulation_steps_if_all_cases_execute": 48000,
        "executed_simulation_steps": sum(
            int(row.get("executed_simulation_steps", 0))
            for row in all_case_summaries
        ),
        "geometry_results": geometry_results,
        "formal_T2_evidence": False,
        "traffic_control_resilience_evidence": False,
        "PINN_evidence": False,
    }
    _write_json(output / "study-summary.json", study_summary)
    run_summary = {
        "status": status,
        "exit_code": exit_code,
        "executed_case_count": study_summary["executed_case_count"],
        "successful_case_count": study_summary["successful_case_count"],
        "executed_simulation_steps": study_summary["executed_simulation_steps"],
        "cross_geometry_disposition": cross_geometry,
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
    output_existed_before = output.exists()
    try:
        return run_study(arguments)
    except Exception as error:
        if not output_existed_before and output.is_dir():
            _write_json(
                output / "run-summary.json",
                {
                    "status": "FAILED",
                    "error": f"{type(error).__name__}: {error}",
                },
            )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
