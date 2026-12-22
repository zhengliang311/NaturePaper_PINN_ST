#!/usr/bin/env python3
"""Run the frozen M-Core SUMO service-envelope falsification on a Linux server."""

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
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, TextIO


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import event_propagation_service_envelope_v01 as design  # noqa: E402
from cascade_pinn.sumo import event_propagation_service_mapping_v01 as mapping  # noqa: E402


class ServiceEnvelopeRunError(RuntimeError):
    """The server run cannot produce an interpretable envelope result."""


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


def _load_config(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ServiceEnvelopeRunError("config root must be an object")
    return value


def _require_server_execution(
    config: Mapping[str, Any], server_execution_ack: str
) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise ServiceEnvelopeRunError(
            "traffic evolution is restricted to the declared Linux server"
        )
    if server_execution_ack != policy["required_server_acknowledgement"]:
        raise ServiceEnvelopeRunError(
            "the explicit server-execution acknowledgement is absent"
        )


def _validate_config(config: Mapping[str, Any]) -> None:
    capacity = config["measured_capacity_staircase"]
    envelopes = config["signal_service_envelopes"]
    budget = config["budget"]
    network = config["full_network_matrix"]
    expected_sequences = {
        f"{phi:.1f}": {
            side.value: list(
                design.build_composite_programme(phi, side).green_seconds_by_cycle
            )
            for side in design.EnvelopeSide
        }
        for phi in design.TARGET_FEEDBACK_SHARES
    }
    expected_order = [case.case_id for case in design.network_case_matrix()]
    checks = {
        "design_id": config.get("design_id") == design.DESIGN_ID,
        "server_only": (
            config["execution_policy"].get("execution_location")
            == "GPU2_SUMO_1_25_SERVER_ONLY"
        ),
        "allowed_outputs": config["execution_policy"].get(
            "allowed_output_files"
        )
        == ["run.log", "run-summary.json"],
        "capacity_point_count": capacity.get("point_count") == 51,
        "capacity_staircase": tuple(
            capacity.get("primary_crossings_per_120_cycles_by_green_step", [])
        )
        == design.FROZEN_CAPACITY_CROSSINGS_120_CYCLES,
        "capacity_source": capacity.get("source_design_id") == mapping.DESIGN_ID,
        "baseline_sequences": envelopes.get(
            "baseline_green_seconds_by_eight_cycle"
        )
        == {
            f"{phi:.1f}": list(design.BASELINE_GREEN_SECONDS_BY_PHI[phi])
            for phi in design.TARGET_FEEDBACK_SHARES
        },
        "event_sequences": envelopes.get("frozen_event_green_seconds_by_cycle")
        == expected_sequences,
        "saturated_run_count": config["saturated_composite_validation"].get(
            "planned_run_count"
        )
        == 4,
        "network_run_count": network.get("planned_run_count") == 6,
        "network_order": network.get("fixed_order") == expected_order,
        "steps_per_run": budget.get("sumo_steps_per_run") == design.STEPS_PER_RUN,
        "stage_a_budget": budget.get("stage_A_saturated_composite_validation")
        == {"run_count": 4, "maximum_sumo_steps": 24000},
        "stage_b_budget": budget.get("stage_B_full_network")
        == {"run_count": 6, "maximum_sumo_steps": 36000},
        "maximum_budget": budget.get("maximum_sumo_steps") == 60000,
        "ctm_reference_unchanged": config["frozen_ctm_reference"].get(
            "modification_allowed"
        )
        is False,
        "ctm_expected_classes": config["frozen_ctm_reference"].get(
            "expected_class_by_planned_feedback_share"
        )
        == {
            f"{phi:.1f}": design.EXPECTED_CTM_CLASS_BY_PHI[phi]
            for phi in design.TARGET_FEEDBACK_SHARES
        },
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ServiceEnvelopeRunError(
            f"config differs from executable frozen design: {failed}"
        )

    ctm_path = ROOT / config["frozen_ctm_reference"]["config_path"]
    ctm = json.loads(ctm_path.read_text(encoding="utf-8"))
    fixed = {
        (
            float(row["planned_feedback_passage_share"]),
            float(row["density_fraction"]),
            str(row["event_id"]),
            float(row["remaining_service_ratio"]),
        )
        for row in ctm["fixed_conditions"]
    }
    required = {
        (phi, design.TARGET_DENSITY_FRACTION, "PARTIAL", 0.5)
        for phi in design.TARGET_FEEDBACK_SHARES
    }
    if not required <= fixed:
        raise ServiceEnvelopeRunError(
            "the frozen CTM reference no longer contains the selected pair"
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


def _compile_assets(
    directory: Path,
    assets: Mapping[str, str],
    *,
    netconvert_binary: str,
) -> None:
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
    if completed.returncode != 0 or not (directory / "network.net.xml").is_file():
        message = (completed.stderr or completed.stdout).strip().splitlines()
        detail = message[-1] if message else "no netconvert diagnostic"
        raise ServiceEnvelopeRunError(
            f"netconvert failed with return code {completed.returncode}: {detail}"
        )


def _sumo_command(sumo_binary: str, config_path: Path) -> list[str]:
    return [
        sumo_binary,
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


def _controlled_links(connection: Any) -> tuple[tuple[tuple[str, str], ...], ...]:
    return tuple(
        tuple((str(link[0]), str(link[1])) for link in group)
        for group in connection.trafficlight.getControlledLinks(design.TLS_ID)
    )


def _validate_saturation_runtime_mapping(connection: Any) -> None:
    expected = (
        ((mapping.APPROACH_LANE_ID, f"{mapping.RETURN_EDGE_ID}_0"),),
        ((mapping.APPROACH_LANE_ID, f"{mapping.PRIMARY_EDGE_ID}_0"),),
    )
    if _controlled_links(connection) != expected:
        raise ServiceEnvelopeRunError(
            "saturated validation controlled-link order differs from RETURN/PRIMARY"
        )


def _validate_network_runtime_mapping(connection: Any) -> set[str]:
    available_lanes = set(connection.lane.getIDList())
    required = {
        "SOURCE_0",
        "UPSTREAM_0",
        "DOWNSTREAM_0",
        "RETURN_OUT_0",
        "RETURN_IN_0",
        "PRIMARY_EXIT_0",
    }
    if not required <= available_lanes:
        raise ServiceEnvelopeRunError(
            f"compiled network lacks lanes: {sorted(required - available_lanes)}"
        )
    expected = (
        (("DOWNSTREAM_0", "RETURN_OUT_0"),),
        (("DOWNSTREAM_0", "PRIMARY_EXIT_0"),),
    )
    if _controlled_links(connection) != expected:
        raise ServiceEnvelopeRunError(
            "network controlled-link order differs from RETURN/PRIMARY"
        )
    return available_lanes


def _due_mapping_vehicle_count(time_seconds: float) -> int:
    if time_seconds < 0.0:
        return 0
    return min(
        mapping.SOURCE_VEHICLE_COUNT,
        int(math.floor((time_seconds + 1e-9) / mapping.SOURCE_HEADWAY_SECONDS)) + 1,
    )


def _execute_saturated_validation(
    programme: design.CompositeProgramme,
    assets_directory: Path,
    *,
    sumo_binary: str,
) -> dict[str, Any]:
    import traci  # type: ignore[import-not-found]

    label = f"service-envelope-{programme.validation_id}-{os.getpid()}"
    traci.start(
        _sumo_command(sumo_binary, assets_directory / "mapping.sumocfg"),
        label=label,
        stdout=subprocess.DEVNULL,
    )
    connection = traci.getConnection(label)
    planned_ids = {
        f"passage_{index:05d}" for index in range(1, mapping.SOURCE_VEHICLE_COUNT + 1)
    }
    departed: set[str] = set()
    arrived: set[str] = set()
    collisions: set[str] = set()
    teleports: set[str] = set()
    last_edge: dict[str, str] = {}
    crossings_by_cycle = [0] * design.SATURATION_OBSERVATION_CYCLES
    cycle_samples = 0
    saturated_cycle_samples = 0
    signal_readback_mismatches = 0
    maximum_ledger_residual = 0
    executed_steps = 0
    try:
        _validate_saturation_runtime_mapping(connection)
        while connection.simulation.getTime() < design.RUN_END_SECONDS - 1e-9:
            before = float(connection.simulation.getTime())
            if before < design.SATURATION_WARMUP_SECONDS - 1e-9:
                state = "Gr"
            else:
                elapsed = before - design.SATURATION_WARMUP_SECONDS
                cycle_index = int(math.floor((elapsed + 1e-9) / 10.0))
                green = programme.green_seconds_by_cycle[
                    cycle_index % design.EVENT_CYCLES
                ]
                state = design.signal_state(elapsed, green)
                if abs(elapsed - cycle_index * 10.0) <= 1e-9:
                    approach_ids = tuple(
                        connection.lane.getLastStepVehicleIDs(mapping.APPROACH_LANE_ID)
                    )
                    due_pending = _due_mapping_vehicle_count(before) - len(departed)
                    cycle_samples += 1
                    saturated_cycle_samples += bool(approach_ids) and due_pending > 0
            connection.trafficlight.setRedYellowGreenState(design.TLS_ID, state)
            if connection.trafficlight.getRedYellowGreenState(design.TLS_ID) != state:
                signal_readback_mismatches += 1
                raise ServiceEnvelopeRunError("traffic-light command readback mismatch")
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
                raise ServiceEnvelopeRunError(
                    f"unknown vehicle identities: {sorted(unknown)[:3]}"
                )
            residual = len(departed) - len(arrived) - len(active_ids)
            maximum_ledger_residual = max(maximum_ledger_residual, abs(residual))
            if residual != 0 or not arrived <= departed or active_ids & arrived:
                raise ServiceEnvelopeRunError("vehicle identity ledger does not close")
            for vehicle_id in active_ids:
                road_id = str(connection.vehicle.getRoadID(vehicle_id))
                if not road_id or road_id.startswith(":"):
                    continue
                previous = last_edge.get(vehicle_id)
                if previous != road_id:
                    if (
                        design.SATURATION_WARMUP_SECONDS
                        < now
                        <= design.RUN_END_SECONDS + 1e-9
                        and road_id == mapping.PRIMARY_EDGE_ID
                    ):
                        cycle_index = int(
                            math.floor(
                                (
                                    now
                                    - design.SATURATION_WARMUP_SECONDS
                                    - 1e-9
                                )
                                / 10.0
                            )
                        )
                        if 0 <= cycle_index < len(crossings_by_cycle):
                            crossings_by_cycle[cycle_index] += 1
                    last_edge[vehicle_id] = road_id
    finally:
        connection.close()

    target_cumulative = 0.0
    observed_cumulative = 0
    minimum_margin = math.inf
    violating_prefixes: list[int] = []
    for index, observed in enumerate(crossings_by_cycle):
        target_cumulative += programme.target_service_vehicles_by_cycle[
            index % design.EVENT_CYCLES
        ]
        observed_cumulative += observed
        if programme.side is design.EnvelopeSide.LOWER:
            margin = (
                target_cumulative
                + design.PREFIX_INTEGER_TOLERANCE_VEHICLES
                - observed_cumulative
            )
        else:
            margin = (
                observed_cumulative
                + design.PREFIX_INTEGER_TOLERANCE_VEHICLES
                - target_cumulative
            )
        minimum_margin = min(minimum_margin, margin)
        if margin < -1e-9:
            violating_prefixes.append(index + 1)

    technical_valid = all(
        (
            executed_steps == design.STEPS_PER_RUN,
            cycle_samples == design.SATURATION_OBSERVATION_CYCLES,
            saturated_cycle_samples == design.SATURATION_OBSERVATION_CYCLES,
            signal_readback_mismatches == 0,
            not collisions,
            not teleports,
            maximum_ledger_residual == 0,
        )
    )
    return {
        "validation_id": programme.validation_id,
        "planned_feedback_share": programme.planned_feedback_share,
        "side": programme.side.value,
        "planned_prefix_contract": design.programme_prefix_contract(programme),
        "observed_prefix_contract_passed": not violating_prefixes,
        "minimum_observed_one_sided_prefix_margin_vehicles": minimum_margin,
        "first_violating_prefix_cycle": (
            violating_prefixes[0] if violating_prefixes else None
        ),
        "observed_primary_crossings": observed_cumulative,
        "target_cumulative_service_vehicles": target_cumulative,
        "saturated_cycle_start_count": saturated_cycle_samples,
        "collision_vehicle_count": len(collisions),
        "teleport_vehicle_count": len(teleports),
        "maximum_vehicle_ledger_residual": maximum_ledger_residual,
        "signal_readback_mismatch_count": signal_readback_mismatches,
        "executed_simulation_steps": executed_steps,
        "technical_valid": technical_valid,
        "validation_passed": technical_valid and not violating_prefixes,
    }


def _near_entry_stopped(connection: Any, lane_id: str) -> bool:
    for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id):
        if (
            connection.vehicle.getSpeed(vehicle_id) <= design.STOPPED_SPEED_MPS
            and connection.vehicle.getLanePosition(vehicle_id)
            <= design.UPSTREAM_BOUNDARY_ZONE_METERS
        ):
            return True
    return False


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
        connection, "DOWNSTREAM_0", ("UPSTREAM_0",), available_lanes
    )
    a_constrained = _path_is_constrained(
        connection,
        "UPSTREAM_0",
        ("SOURCE_0", "RETURN_IN_0"),
        available_lanes,
    )
    return b_constrained, a_constrained


def _primary_vehicle_stopped_at_c(connection: Any) -> bool:
    lane_id = "DOWNSTREAM_0"
    lane_length = connection.lane.getLength(lane_id)
    for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id):
        if (
            connection.vehicle.getSpeed(vehicle_id) > design.STOPPED_SPEED_MPS
            or connection.vehicle.getLanePosition(vehicle_id)
            < lane_length - design.UPSTREAM_BOUNDARY_ZONE_METERS
        ):
            continue
        route = connection.vehicle.getRoute(vehicle_id)
        route_index = connection.vehicle.getRouteIndex(vehicle_id)
        if route_index + 1 < len(route) and route[route_index + 1] == "PRIMARY_EXIT":
            return True
    return False


def _state_snapshot(
    connection: Any,
    *,
    departed: set[str],
    arrived: set[str],
    pending_ids: set[str],
    edge_entries: Mapping[str, int],
    signal_state: str,
) -> dict[str, Any]:
    active_ids = sorted(connection.vehicle.getIDList())
    return {
        "simulation_time": float(connection.simulation.getTime()),
        "active_vehicles": [
            {
                "vehicle_id": vehicle_id,
                "road_id": str(connection.vehicle.getRoadID(vehicle_id)),
                "lane_id": str(connection.vehicle.getLaneID(vehicle_id)),
                "lane_position": float(
                    connection.vehicle.getLanePosition(vehicle_id)
                ),
                "speed": float(connection.vehicle.getSpeed(vehicle_id)),
                "acceleration": float(
                    connection.vehicle.getAcceleration(vehicle_id)
                ),
                "route_id": str(connection.vehicle.getRouteID(vehicle_id)),
                "route_index": int(connection.vehicle.getRouteIndex(vehicle_id)),
            }
            for vehicle_id in active_ids
        ],
        "departed_vehicle_ids": sorted(departed),
        "arrived_vehicle_ids": sorted(arrived),
        "due_but_not_inserted_vehicle_ids": sorted(pending_ids),
        "cumulative_external_edge_entries": dict(sorted(edge_entries.items())),
        "C_signal_state": signal_state,
    }


def _execute_network_case(
    case: design.NetworkCase,
    assets_directory: Path,
    *,
    sumo_binary: str,
    green_seconds_function: Callable[[design.NetworkCase, int], float] = (
        design.green_seconds_for_network_cycle
    ),
) -> dict[str, Any]:
    import traci  # type: ignore[import-not-found]

    plans = design.build_vehicle_plans(case.planned_feedback_share)
    planned_departures = {plan.vehicle_id: plan.depart_seconds for plan in plans}
    planned_ids = set(planned_departures)
    label = f"network-envelope-{case.case_id}-{os.getpid()}"
    traci.start(
        _sumo_command(sumo_binary, assets_directory / "experiment.sumocfg"),
        label=label,
        stdout=subprocess.DEVNULL,
    )
    connection = traci.getConnection(label)
    departed: set[str] = set()
    arrived: set[str] = set()
    collisions: set[str] = set()
    teleports: set[str] = set()
    last_edge: dict[str, str] = {}
    edge_entries = {
        edge: 0
        for edge in (
            "SOURCE",
            "UPSTREAM",
            "DOWNSTREAM",
            "RETURN_OUT",
            "RETURN_IN",
            "PRIMARY_EXIT",
        )
    }
    pre_b_flags: list[bool] = []
    pre_a_flags: list[bool] = []
    pre_pending_flags: list[bool] = []
    b_flags: list[bool] = []
    a_flags: list[bool] = []
    pending_flags: list[bool] = []
    exposure_flags: list[bool] = []
    signal_readback_mismatches = 0
    maximum_ledger_residual = 0
    executed_steps = 0
    pre_event_snapshot: dict[str, Any] | None = None
    try:
        available_lanes = _validate_network_runtime_mapping(connection)
        while connection.simulation.getTime() < design.RUN_END_SECONDS - 1e-9:
            before = float(connection.simulation.getTime())
            cycle_index = int(
                math.floor((before + 1e-9) / design.SERVICE_CYCLE_SECONDS)
            )
            green = green_seconds_function(case, cycle_index)
            state = design.signal_state(before, green)
            connection.trafficlight.setRedYellowGreenState(design.TLS_ID, state)
            if connection.trafficlight.getRedYellowGreenState(design.TLS_ID) != state:
                signal_readback_mismatches += 1
                raise ServiceEnvelopeRunError("traffic-light command readback mismatch")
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
                raise ServiceEnvelopeRunError(
                    f"unknown vehicle identities: {sorted(unknown)[:3]}"
                )
            due_ids = {
                vehicle_id
                for vehicle_id, depart_seconds in planned_departures.items()
                if depart_seconds <= now + 1e-9
            }
            pending_ids = due_ids - departed
            residual = len(departed) - len(arrived) - len(active_ids)
            maximum_ledger_residual = max(maximum_ledger_residual, abs(residual))
            if residual != 0 or not arrived <= departed or active_ids & arrived:
                raise ServiceEnvelopeRunError("vehicle identity ledger does not close")
            for vehicle_id in active_ids:
                road_id = str(connection.vehicle.getRoadID(vehicle_id))
                if not road_id or road_id.startswith(":"):
                    continue
                if last_edge.get(vehicle_id) != road_id:
                    if road_id in edge_entries:
                        edge_entries[road_id] += 1
                    last_edge[vehicle_id] = road_id

            b_constrained, a_constrained = _cascade_flags(
                connection, available_lanes
            )
            if design.BASELINE_WINDOW_START_SECONDS < now <= design.EVENT_ONSET_SECONDS:
                pre_b_flags.append(b_constrained)
                pre_a_flags.append(a_constrained)
                pre_pending_flags.append(bool(pending_ids))
            if design.EVENT_ONSET_SECONDS < now <= design.RUN_END_SECONDS + 1e-9:
                b_flags.append(b_constrained)
                a_flags.append(a_constrained)
                pending_flags.append(bool(pending_ids))
            if (
                case.arm is not design.NetworkArm.NO_EVENT
                and design.EVENT_ONSET_SECONDS < now <= design.EVENT_END_SECONDS + 1e-9
            ):
                exposure_flags.append(
                    state[1] == "r" and _primary_vehicle_stopped_at_c(connection)
                )
            if abs(now - design.EVENT_ONSET_SECONDS) <= design.STEP_SECONDS / 2.0:
                pre_event_snapshot = _state_snapshot(
                    connection,
                    departed=departed,
                    arrived=arrived,
                    pending_ids=pending_ids,
                    edge_entries=edge_entries,
                    signal_state=state,
                )
    finally:
        connection.close()

    pre_classification = design.classify_cascade(
        tuple(pre_b_flags),
        tuple(pre_a_flags),
        start_time_seconds=(
            design.BASELINE_WINDOW_START_SECONDS + design.STEP_SECONDS
        ),
    )
    classification = design.classify_cascade(
        tuple(b_flags),
        tuple(a_flags),
        start_time_seconds=design.EVENT_ONSET_SECONDS + design.STEP_SECONDS,
    )
    pre_queue = design.persistent_intervals(
        tuple(pre_pending_flags),
        start_time_seconds=(
            design.BASELINE_WINDOW_START_SECONDS + design.STEP_SECONDS
        ),
    )
    source_queue = design.persistent_intervals(
        tuple(pending_flags),
        start_time_seconds=design.EVENT_ONSET_SECONDS + design.STEP_SECONDS,
    )
    exposure = design.persistent_intervals(
        tuple(exposure_flags),
        start_time_seconds=design.EVENT_ONSET_SECONDS + design.STEP_SECONDS,
    )
    classification_checks = design.classification_contract(classification)
    technical_valid = all(
        (
            executed_steps == design.STEPS_PER_RUN,
            signal_readback_mismatches == 0,
            not collisions,
            not teleports,
            maximum_ledger_residual == 0,
            pre_event_snapshot is not None,
        )
    )
    return {
        "case_id": case.case_id,
        "planned_feedback_share": case.planned_feedback_share,
        "arm": case.arm.value,
        "pre_event_classification": _plain(pre_classification),
        "classification": _plain(classification),
        "classification_contract": classification_checks,
        "classification_contract_passed": classification_checks["passed"],
        "pre_event_source_queue_intervals": _plain(pre_queue),
        "source_queue_intervals": _plain(source_queue),
        "event_exposure_intervals": _plain(exposure),
        "event_exposure_passed": (
            None
            if case.arm is design.NetworkArm.NO_EVENT
            else bool(exposure)
        ),
        "planned_vehicle_count": len(plans),
        "planned_return_traversal_count": sum(
            plan.recirculation_count for plan in plans
        ),
        "departed_vehicle_count": len(departed),
        "arrived_vehicle_count": len(arrived),
        "terminal_active_vehicle_count": len(departed) - len(arrived),
        "edge_entries": edge_entries,
        "collision_vehicle_count": len(collisions),
        "teleport_vehicle_count": len(teleports),
        "maximum_vehicle_ledger_residual": maximum_ledger_residual,
        "signal_readback_mismatch_count": signal_readback_mismatches,
        "executed_simulation_steps": executed_steps,
        "technical_valid": technical_valid,
        "_pre_event_snapshot": pre_event_snapshot,
    }


def _public_network_result(result: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in result.items() if not key.startswith("_")}


def _run_saturated_stage(
    scratch_root: Path,
    *,
    sumo_binary: str,
    netconvert_binary: str,
    log_handle: TextIO,
) -> list[dict[str, Any]]:
    assets_directory = scratch_root / "saturated"
    _compile_assets(
        assets_directory,
        mapping.plain_xml_assets(),
        netconvert_binary=netconvert_binary,
    )
    results: list[dict[str, Any]] = []
    for programme in design.saturated_validation_programmes():
        result = _execute_saturated_validation(
            programme, assets_directory, sumo_binary=sumo_binary
        )
        results.append(result)
        _log(
            log_handle,
            "SATURATED_COMPOSITE_COMPLETED",
            validation_id=programme.validation_id,
            validation_passed=result["validation_passed"],
            executed_simulation_steps=result["executed_simulation_steps"],
        )
    return results


def _run_network_stage(
    scratch_root: Path,
    *,
    sumo_binary: str,
    netconvert_binary: str,
    log_handle: TextIO,
) -> tuple[list[dict[str, Any]], str | None]:
    assets_by_phi: dict[float, Path] = {}
    for phi in design.TARGET_FEEDBACK_SHARES:
        directory = scratch_root / f"network_phi{int(phi * 100):03d}"
        _compile_assets(
            directory,
            design.full_network_plain_xml_assets(phi),
            netconvert_binary=netconvert_binary,
        )
        assets_by_phi[phi] = directory

    internal_results: list[dict[str, Any]] = []
    no_event_by_phi: dict[float, dict[str, Any]] = {}
    for case in design.network_case_matrix()[:2]:
        result = _execute_network_case(
            case, assets_by_phi[case.planned_feedback_share], sumo_binary=sumo_binary
        )
        result["pre_event_matches_no_event"] = True
        no_event_by_phi[case.planned_feedback_share] = result
        internal_results.append(result)
        validity = design.assess_no_event_physical_validity(result)
        _log(
            log_handle,
            "NO_EVENT_NETWORK_COMPLETED",
            case_id=case.case_id,
            physical_validity_passed=validity["passed"],
            classification=result["classification"]["label"],
            executed_simulation_steps=result["executed_simulation_steps"],
        )
    if any(
        not design.assess_no_event_physical_validity(result)["passed"]
        for result in internal_results
    ):
        return (
            [_public_network_result(result) for result in internal_results],
            "NO_EVENT_PHYSICAL_VALIDITY_FAILED",
        )

    for case in design.network_case_matrix()[2:]:
        result = _execute_network_case(
            case, assets_by_phi[case.planned_feedback_share], sumo_binary=sumo_binary
        )
        reference = no_event_by_phi[case.planned_feedback_share]
        result["pre_event_matches_no_event"] = (
            result["_pre_event_snapshot"] == reference["_pre_event_snapshot"]
        )
        internal_results.append(result)
        _log(
            log_handle,
            "EVENT_NETWORK_COMPLETED",
            case_id=case.case_id,
            technical_valid=result["technical_valid"],
            pre_event_matches_no_event=result["pre_event_matches_no_event"],
            event_exposure_passed=result["event_exposure_passed"],
            classification=result["classification"]["label"],
            executed_simulation_steps=result["executed_simulation_steps"],
        )
    return [_public_network_result(result) for result in internal_results], None


def _budget_summary(
    saturated_results: list[Mapping[str, Any]],
    network_results: list[Mapping[str, Any]],
) -> dict[str, Any]:
    stage_a_steps = sum(
        int(result["executed_simulation_steps"]) for result in saturated_results
    )
    stage_b_steps = sum(
        int(result["executed_simulation_steps"]) for result in network_results
    )
    return {
        "planned": {
            "stage_A_saturated_composite_run_count": 4,
            "stage_A_maximum_sumo_steps": 24000,
            "stage_B_full_network_run_count": 6,
            "stage_B_maximum_sumo_steps": 36000,
            "maximum_sumo_steps": 60000,
        },
        "executed": {
            "stage_A_saturated_composite_run_count": len(saturated_results),
            "stage_A_sumo_steps": stage_a_steps,
            "stage_B_full_network_run_count": len(network_results),
            "stage_B_sumo_steps": stage_b_steps,
            "total_sumo_steps": stage_a_steps + stage_b_steps,
        },
    }


def run_study(arguments: argparse.Namespace) -> int:
    config = _load_config(arguments.config.resolve())
    # This check intentionally precedes binary execution, directory creation,
    # logging and every call that can advance SUMO traffic time.
    _require_server_execution(config, arguments.server_execution_ack)
    _validate_config(config)

    sumo_version = _binary_version(arguments.sumo_binary)
    netconvert_version = _binary_version(arguments.netconvert_binary)
    if not _reports_sumo_125(sumo_version) or not _reports_sumo_125(
        netconvert_version
    ):
        raise ServiceEnvelopeRunError(
            "SUMO and netconvert must both report version 1.25.0"
        )

    output = arguments.output_dir.resolve()
    if output.exists():
        raise ServiceEnvelopeRunError(f"output directory already exists: {output}")
    output.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    log_path = output / "run.log"
    summary_path = output / "run-summary.json"
    saturated_results: list[dict[str, Any]] = []
    network_results: list[dict[str, Any]] = []

    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", design_id=design.DESIGN_ID)
        with tempfile.TemporaryDirectory(prefix="mcore-service-envelope-") as temporary:
            scratch_root = Path(temporary)
            saturated_results = _run_saturated_stage(
                scratch_root,
                sumo_binary=arguments.sumo_binary,
                netconvert_binary=arguments.netconvert_binary,
                log_handle=log_handle,
            )
            if not all(
                result["validation_passed"] for result in saturated_results
            ):
                decision = {
                    "status": "SATURATED_ENVELOPE_VALIDATION_FAILED",
                    "claim_authorized": False,
                }
            else:
                network_results, early_stop = _run_network_stage(
                    scratch_root,
                    sumo_binary=arguments.sumo_binary,
                    netconvert_binary=arguments.netconvert_binary,
                    log_handle=log_handle,
                )
                decision = (
                    {
                        "status": early_stop,
                        "claim_authorized": False,
                    }
                    if early_stop is not None
                    else design.terminal_decision(network_results)
                )
            _log(
                log_handle,
                "RUN_COMPLETED",
                status=decision["status"],
                claim_authorized=decision["claim_authorized"],
            )

    budget = _budget_summary(saturated_results, network_results)
    if budget["executed"]["total_sumo_steps"] > 60000:
        raise ServiceEnvelopeRunError("the frozen 60,000-step budget was exceeded")
    summary = {
        "schema_version": config["schema_version"],
        "design_id": design.DESIGN_ID,
        "status": decision["status"],
        "claim_authorized": decision["claim_authorized"],
        "decision": decision,
        "environment": {
            "operating_system": platform.system(),
            "python_version": platform.python_version(),
            "sumo": sumo_version,
            "netconvert": netconvert_version,
        },
        "budget": budget,
        "saturated_composite_results": saturated_results,
        "network_results": network_results,
        "claim_boundary": config["claim_boundary"],
        "elapsed_wall_seconds": time.perf_counter() - started,
    }
    _write_json(summary_path, summary)
    return 0 if decision["claim_authorized"] else 2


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
            _write_json(
                output / "run-summary.json",
                {
                    "status": "FAILED",
                    "claim_authorized": False,
                    "error": f"{type(error).__name__}: {error}",
                },
            )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
