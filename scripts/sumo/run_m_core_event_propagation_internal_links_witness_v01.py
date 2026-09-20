#!/usr/bin/env python3
"""Run one server-only SUMO witness with default internal links enabled."""

from __future__ import annotations

import argparse
import importlib
import importlib.util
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
    event_propagation_internal_links_witness_v01 as design,
)
from cascade_pinn.sumo import (  # noqa: E402
    event_propagation_physical_recalibration_v01 as baseline,
)


_SUPPORT_PATH = (
    ROOT
    / "scripts"
    / "sumo"
    / "run_m_core_event_propagation_witness_context_probe_v01.py"
)
_SUPPORT_SPEC = importlib.util.spec_from_file_location(
    "reviewed_witness_context_support", _SUPPORT_PATH
)
if _SUPPORT_SPEC is None or _SUPPORT_SPEC.loader is None:
    raise ImportError(f"cannot load reviewed witness support: {_SUPPORT_PATH}")
support = importlib.util.module_from_spec(_SUPPORT_SPEC)
_SUPPORT_SPEC.loader.exec_module(support)


class InternalLinksWitnessRunError(RuntimeError):
    """The prospective witness cannot produce an interpretable result."""


class InternalLinksWitnessExecutionError(InternalLinksWitnessRunError):
    """A started traffic run failed with a persisted partial account."""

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
        raise InternalLinksWitnessRunError(
            "traffic evolution is restricted to the declared Linux server"
        )
    if server_execution_ack != design.REQUIRED_SERVER_ACKNOWLEDGEMENT:
        raise InternalLinksWitnessRunError(
            "the explicit server-execution acknowledgement is absent"
        )


def _load_config(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise InternalLinksWitnessRunError("config root must be an object")
    return value


def _validate_config(config: Mapping[str, Any]) -> None:
    policy = config["execution_policy"]
    factor = config["single_physical_factor"]
    witness = config["unchanged_witness_contract"]
    window = config["diagnostic_window"]
    success = config["success_criteria"]
    budget = config["budget"]
    rationale = config["prior_evidence_rationale"]
    checks = {
        "design_id": config.get("design_id") == design.DESIGN_ID,
        "server_ack": policy.get("required_server_acknowledgement")
        == design.REQUIRED_SERVER_ACKNOWLEDGEMENT,
        "sumo_home": policy.get("required_sumo_home") == design.REQUIRED_SUMO_HOME,
        "outputs": policy.get("allowed_output_files")
        == ["run.log", "run-summary.json", "traffic-errors.log"],
        "local_traffic_forbidden": policy.get("local_traffic_execution_forbidden")
        is True,
        "warning_suppression_forbidden": policy.get(
            "warning_suppression_forbidden"
        )
        is True,
        "single_factor": factor.get("factor")
        == "EXPLICIT_JUNCTION_INTERNAL_LINKS",
        "prior_compile": factor.get("prior_netconvert_setting")
        == "--no-internal-links true",
        "prospective_compile": factor.get("prospective_netconvert_setting")
        == "OMIT_OPTION_USE_DEFAULT_FALSE",
        "other_parameters_frozen": factor.get(
            "all_other_physical_parameters_frozen"
        )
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
        "vehicle_count": witness.get("source_vehicle_count") == 75,
        "return_count": witness.get("planned_return_traversal_count") == 75,
        "speed": witness.get("free_flow_speed_mps") == 5.0,
        "vehicle_length": witness.get("vehicle_length_m") == 5.0,
        "minimum_gap": witness.get("minimum_gap_m")
        == design.FROZEN_MINIMUM_GAP_M,
        "tau": witness.get("tau_seconds") == 0.6,
        "sigma": witness.get("sigma") == 0.0,
        "geometry_frozen": witness.get(
            "plain_node_edge_connection_geometry_unchanged"
        )
        is True,
        "window_start": window.get("start_seconds_inclusive")
        == design.DIAGNOSTIC_WINDOW_START_SECONDS,
        "window_end": window.get("end_seconds_inclusive")
        == design.DIAGNOSTIC_WINDOW_END_SECONDS,
        "sample_count": window.get("post_step_sample_count")
        == design.DIAGNOSTIC_SAMPLE_COUNT,
        "target": window.get("target_vehicle_id") == design.TARGET_VEHICLE_ID,
        "near_A": window.get("near_A_distance_m")
        == design.NEAR_A_DISTANCE_METERS,
        "leader_distance": window.get("leader_lookahead_m")
        == design.LEADER_LOOKAHEAD_METERS,
        "zero_warning": success.get("road_traffic_physical_warning_count") == 0,
        "zero_error": success.get("error_line_count") == 0,
        "zero_fatal": success.get("fatal_line_count") == 0,
        "zero_collision": success.get("collision_vehicle_count") == 0,
        "zero_teleport": success.get("teleport_vehicle_count") == 0,
        "ledger": success.get("maximum_vehicle_ledger_residual") == 0,
        "readback": success.get("signal_readback_mismatch_count") == 0,
        "success_states": success.get("commanded_signal_state_step_counts")
        == {"GG": 100, "Gy": 200, "Gr": 700},
        "success_steps": success.get("executed_simulation_steps") == 1000,
        "success_samples": success.get("diagnostic_sample_count") == 51,
        "run_budget": budget.get("maximum_run_count") == 1,
        "step_budget": budget.get("maximum_sumo_steps") == 1000,
        "no_replicates": budget.get("statistical_replicate_count") == 0,
        "no_sweep": budget.get("parameter_sweep_count") == 0,
        "r2_gap": math.isclose(
            float(rationale.get("target_to_cross_A_leader_traci_gap_m", math.nan)),
            design.R2_TARGET_TO_LEADER_TRACI_GAP_M,
            abs_tol=1e-12,
        ),
        "r2_net_distance": math.isclose(
            float(
                rationale.get(
                    "target_to_cross_A_leader_physical_net_distance_m", math.nan
                )
            ),
            design.R2_TARGET_TO_LEADER_PHYSICAL_NET_DISTANCE_M,
            abs_tol=1e-12,
        ),
        "r2_forward_gap": rationale.get("cross_A_leader_forward_gap_m")
        == design.R2_UPSTREAM_LEADER_FORWARD_GAP_M,
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise InternalLinksWitnessRunError(
            f"config differs from executable design: {failed}"
        )


def _netconvert_command(netconvert_binary: str) -> list[str]:
    """Return the r2 command with only no-internal-links removed."""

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
    junction_a = next(
        (row for row in root.findall("junction") if row.attrib.get("id") == "A"),
        None,
    )
    if junction_a is None or junction_a.attrib.get("type") != "zipper":
        raise InternalLinksWitnessRunError("compiled junction A is not zipper")
    a_internal_lane_to_edge = {
        lane.attrib["id"]: str(edge.attrib["id"])
        for edge in root.findall("edge")
        if edge.attrib.get("function") == "internal"
        and edge.attrib.get("id", "").startswith(":A")
        for lane in edge.findall("lane")
    }
    a_internal_lanes = set(a_internal_lane_to_edge)
    if not a_internal_lanes:
        raise InternalLinksWitnessRunError("compiled junction A has no internal lane")
    merge_rows = [
        row
        for row in root.findall("connection")
        if row.attrib.get("from") in {"SOURCE", "RETURN_IN"}
        and row.attrib.get("to") == "UPSTREAM"
    ]
    if len(merge_rows) != 2:
        raise InternalLinksWitnessRunError("compiled A merge lacks two inputs")
    if any(
        not math.isclose(
            float(row.attrib.get("visibility", "nan")), 50.0, abs_tol=1e-12
        )
        for row in merge_rows
    ):
        raise InternalLinksWitnessRunError(
            "compiled A merge does not preserve equal 50 m visibility"
        )
    if any(row.attrib.get("state") != "Z" for row in merge_rows):
        raise InternalLinksWitnessRunError("compiled A merge links are not state Z")
    via_by_input = {
        str(row.attrib["from"]): str(row.attrib.get("via", ""))
        for row in merge_rows
    }
    if any(via not in a_internal_lanes for via in via_by_input.values()):
        raise InternalLinksWitnessRunError(
            "both A external connections must name an A-internal via lane"
        )
    junction_internal_lanes = set(junction_a.attrib.get("intLanes", "").split())
    if not set(via_by_input.values()) <= junction_internal_lanes:
        raise InternalLinksWitnessRunError(
            "A junction intLanes does not contain both merge via lanes"
        )
    return {
        "A_internal_lane_ids": sorted(a_internal_lanes),
        "A_internal_edge_by_lane": dict(sorted(a_internal_lane_to_edge.items())),
        "A_merge_via_lane_by_input": dict(sorted(via_by_input.items())),
    }


def _compile_assets(
    directory: Path,
    *,
    netconvert_binary: str,
    diagnostics_path: Path,
) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=False)
    for name, content in design.network_plain_xml_assets().items():
        (directory / name).write_text(content, encoding="utf-8", newline="\n")
    completed = subprocess.run(
        _netconvert_command(netconvert_binary),
        cwd=directory,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    diagnostics = support._append_diagnostics(
        diagnostics_path,
        "NETCONVERT INTERNAL_LINKS_WITNESS",
        (completed.stdout or "") + (completed.stderr or ""),
    )
    network_path = directory / "network.net.xml"
    if completed.returncode != 0 or not network_path.is_file():
        raise InternalLinksWitnessRunError(
            f"netconvert failed with return code {completed.returncode}"
        )
    if diagnostics["error_line_count"] or diagnostics["fatal_line_count"]:
        raise InternalLinksWitnessRunError(
            "netconvert emitted an error or fatal diagnostic"
        )
    network = _inspect_compiled_network(ET.parse(network_path).getroot())
    return {"diagnostics": diagnostics, **network}


def _validate_runtime(
    connection: Any, compiled_contract: Mapping[str, Any]
) -> set[str]:
    support._validate_runtime(connection)
    a_internal_lanes = set(compiled_contract["A_internal_lane_ids"])
    runtime_lanes = set(connection.lane.getIDList())
    if not a_internal_lanes <= runtime_lanes:
        raise InternalLinksWitnessRunError(
            f"runtime lacks A internal lanes: {sorted(a_internal_lanes - runtime_lanes)}"
        )
    edge_by_lane = compiled_contract["A_internal_edge_by_lane"]
    via_by_input = compiled_contract["A_merge_via_lane_by_input"]
    maximum_step_distance = 5.0 * design.STEP_SECONDS
    for input_edge, via_lane in via_by_input.items():
        if str(connection.lane.getEdgeID(via_lane)) != str(edge_by_lane[via_lane]):
            raise InternalLinksWitnessRunError(
                f"runtime internal edge mismatch for {via_lane}"
            )
        if float(connection.lane.getLength(via_lane)) <= maximum_step_distance:
            raise InternalLinksWitnessRunError(
                f"A internal lane is too short for stepwise occupancy: {via_lane}"
            )
        links = connection.lane.getLinks(f"{input_edge}_0", extended=True)
        matching = [
            row
            for row in links
            if len(row) == 8
            and str(row[0]) == "UPSTREAM_0"
            and str(row[4]) == via_lane
            and str(row[5]) == "Z"
        ]
        if len(matching) != 1:
            raise InternalLinksWitnessRunError(
                f"runtime A link contract differs for {input_edge}"
            )
    for method in ("getLeader", "getNextLinks", "getJunctionFoes"):
        if not callable(getattr(connection.vehicle, method, None)):
            raise InternalLinksWitnessRunError(
                f"SUMO 1.25 TraCI vehicle API lacks {method}"
            )
    return a_internal_lanes


def _vehicle_is_relevant(
    vehicle_id: str,
    lane_id: str,
    lane_position_m: float,
    lane_length_m: float,
    a_internal_lanes: set[str],
) -> bool:
    if vehicle_id == design.TARGET_VEHICLE_ID or lane_id in a_internal_lanes:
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
    a_internal_lanes: set[str],
    internal_owner_by_vehicle: Mapping[str, str],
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
            vehicle_id,
            lane_id,
            lane_position,
            lane_length,
            a_internal_lanes,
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
        junction_foes = [
            row
            for row in design.normalize_junction_foes(
                connection.vehicle.getJunctionFoes(
                    vehicle_id, design.JUNCTION_FOE_LOOKAHEAD_METERS
                )
            )
            if row["ego_lane_id"] in a_internal_lanes
            or row["foe_lane_id"] in a_internal_lanes
        ]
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
                "on_A_internal_lane": lane_id in a_internal_lanes,
                "A_internal_entry_source": internal_owner_by_vehicle.get(vehicle_id),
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
                "junction_foes": junction_foes,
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


def _execute_witness(
    assets_directory: Path,
    *,
    compiled_contract: Mapping[str, Any],
    sumo_binary: str,
    wrapper: Path,
    diagnostics_path: Path,
) -> dict[str, Any]:
    traci = importlib.import_module("traci")
    plans = design.build_vehicle_plans()
    planned_ids = {plan.vehicle_id for plan in plans}
    if len(plans) != 75 or sum(plan.recirculation_count for plan in plans) != 75:
        raise InternalLinksWitnessRunError("the frozen witness roster is not intact")

    label = f"internal-links-witness-{os.getpid()}"
    diagnostic_label = "SUMO INTERNAL_LINKS_WITNESS_PHI050"
    start = support._begin_traffic_diagnostics(diagnostics_path, diagnostic_label)
    connection: Any | None = None
    departed: set[str] = set()
    arrived: set[str] = set()
    collisions: set[str] = set()
    teleports: set[str] = set()
    last_edge: dict[str, str] = {}
    previous_lane: dict[str, str] = {}
    internal_owner: dict[str, str] = {}
    internal_users = {"SOURCE": set(), "RETURN_IN": set()}
    internal_vehicle_steps = {"SOURCE": 0, "RETURN_IN": 0}
    first_internal_transition = {"SOURCE": None, "RETURN_IN": None}
    target_return_internal_entry_observed = False
    target_return_internal_exit_to_upstream_observed = False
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
    a_internal_lanes = set(compiled_contract["A_internal_lane_ids"])
    internal_edge_by_lane = compiled_contract["A_internal_edge_by_lane"]
    try:
        traci.start(
            support._sumo_command(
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
        a_internal_lanes = _validate_runtime(connection, compiled_contract)
        while connection.simulation.getTime() < design.RUN_END_SECONDS - 1e-9:
            failure_phase = "SIGNAL_COMMAND_AND_READBACK"
            before = float(connection.simulation.getTime())
            state = baseline.signal_state(before, design.PRIMARY_GREEN_SECONDS)
            commanded_state_counts[state] += 1
            connection.trafficlight.setRedYellowGreenState(baseline.TLS_ID, state)
            if connection.trafficlight.getRedYellowGreenState(baseline.TLS_ID) != state:
                readback_mismatches += 1
                raise InternalLinksWitnessRunError(
                    "internal-links witness traffic-light readback mismatch"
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
                raise InternalLinksWitnessRunError(
                    "internal-links witness encountered an unknown vehicle"
                )
            residual = len(departed) - len(arrived) - len(active)
            maximum_ledger_residual = max(maximum_ledger_residual, abs(residual))
            if residual != 0 or not arrived <= departed or active & arrived:
                raise InternalLinksWitnessRunError(
                    "internal-links witness vehicle ledger does not close"
                )

            current_lane = {
                vehicle_id: str(connection.vehicle.getLaneID(vehicle_id))
                for vehicle_id in active
            }
            for vehicle_id, lane_id in current_lane.items():
                prior_lane = previous_lane.get(vehicle_id)
                prior_owner = internal_owner.get(vehicle_id)
                if (
                    vehicle_id == design.TARGET_VEHICLE_ID
                    and prior_lane in a_internal_lanes
                    and prior_owner == "RETURN_IN"
                    and lane_id == "UPSTREAM_0"
                ):
                    target_return_internal_exit_to_upstream_observed = True
                owner = design.current_internal_passage_owner(
                    prior_lane,
                    lane_id,
                    prior_owner,
                    a_internal_lanes,
                )
                if owner is None:
                    internal_owner.pop(vehicle_id, None)
                else:
                    internal_owner[vehicle_id] = owner
                if lane_id not in a_internal_lanes:
                    continue
                if owner is not None:
                    internal_users[owner].add(vehicle_id)
                    internal_vehicle_steps[owner] += 1
                    if first_internal_transition[owner] is None:
                        first_internal_transition[owner] = {
                            "vehicle_id": vehicle_id,
                            "previous_lane_id": prior_lane,
                            "entry_time_seconds": round(now, 10),
                            "internal_lane_id": lane_id,
                            "internal_edge_id": internal_edge_by_lane[lane_id],
                            "lane_position_m": float(
                                connection.vehicle.getLanePosition(vehicle_id)
                            ),
                            "speed_mps": float(
                                connection.vehicle.getSpeed(vehicle_id)
                            ),
                            "acceleration_mps2": float(
                                connection.vehicle.getAcceleration(vehicle_id)
                            ),
                        }
                    if (
                        vehicle_id == design.TARGET_VEHICLE_ID
                        and owner == "RETURN_IN"
                    ):
                        target_return_internal_entry_observed = True
            previous_lane = current_lane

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
                        a_internal_lanes=a_internal_lanes,
                        internal_owner_by_vehicle=internal_owner,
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
            diagnostics, _ = support._finish_traffic_diagnostics(
                diagnostics_path, diagnostic_label, start
            )
        except Exception as error:
            if caught_error is None:
                caught_error = error
                failure_phase = "DIAGNOSTIC_FINALIZATION"
            if diagnostics_path.is_file():
                diagnostics = support._all_diagnostics(diagnostics_path)

    common = {
        "traffic_run_attempted": True,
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
        "A_internal_lane_count": len(a_internal_lanes),
        "A_internal_lane_ids": sorted(a_internal_lanes),
        "A_internal_edge_by_lane": dict(
            sorted(compiled_contract["A_internal_edge_by_lane"].items())
        ),
        "A_internal_lane_distinct_vehicle_counts_by_input": {
            key: len(value) for key, value in internal_users.items()
        },
        "A_internal_lane_vehicle_step_counts_by_input": internal_vehicle_steps,
        "A_internal_lane_vehicle_ids_by_input": {
            key: sorted(value) for key, value in internal_users.items()
        },
        "first_A_internal_transition_by_input": first_internal_transition,
        "target_RETURN_IN_to_A_internal_observed": (
            target_return_internal_entry_observed
        ),
        "target_A_internal_to_UPSTREAM_observed": (
            target_return_internal_exit_to_upstream_observed
        ),
        "diagnostic_sample_count": len(context_samples),
        "diagnostic_window": {
            "start_seconds_inclusive": design.DIAGNOSTIC_WINDOW_START_SECONDS,
            "end_seconds_inclusive": design.DIAGNOSTIC_WINDOW_END_SECONDS,
            "samples": context_samples,
        },
        "diagnostics": diagnostics,
    }
    if caught_error is not None:
        partial = {
            **common,
            "status": "INTERNAL_LINKS_WITNESS_FAILED",
            "failure_phase": failure_phase,
            "error": f"{type(caught_error).__name__}: {caught_error}",
            "fresh_service_calibration_design_authorized": False,
            "service_calibration_execution_authorized": False,
            "claim_authorized": False,
        }
        raise InternalLinksWitnessExecutionError(
            str(caught_error), partial
        ) from caught_error
    if diagnostics is None:
        raise InternalLinksWitnessRunError(
            "traffic diagnostics were not finalized after the witness"
        )
    assessment = design.assess_witness(common)
    return {**common, **assessment}


def run_study(arguments: argparse.Namespace) -> int:
    _require_server_execution(arguments.server_execution_ack)
    config = _load_config(arguments.config.resolve())
    _validate_config(config)
    support._validate_sumo_home(
        config,
        sumo_binary=arguments.sumo_binary,
        netconvert_binary=arguments.netconvert_binary,
    )
    sumo_version = support._binary_version(arguments.sumo_binary)
    netconvert_version = support._binary_version(arguments.netconvert_binary)
    if not support._reports_sumo_125(sumo_version) or not support._reports_sumo_125(
        netconvert_version
    ):
        raise InternalLinksWitnessRunError(
            "SUMO and netconvert must both report version 1.25.0"
        )

    output = arguments.output_dir.resolve()
    if output.exists():
        raise InternalLinksWitnessRunError(f"output directory already exists: {output}")
    output.mkdir(parents=True, exist_ok=False)
    log_path = output / "run.log"
    summary_path = output / "run-summary.json"
    diagnostics_path = output / "traffic-errors.log"
    diagnostics_path.touch(exist_ok=False)
    started = time.perf_counter()
    compilation: dict[str, Any] | None = None
    witness: dict[str, Any] | None = None
    status = "RUN_NOT_STARTED"

    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", design_id=design.DESIGN_ID)
        with tempfile.TemporaryDirectory(
            prefix=".scratch-mcore-internal-links-witness-", dir=output
        ) as temporary:
            scratch = Path(temporary)
            wrapper = support._write_sumo_stderr_wrapper(scratch)
            assets_directory = scratch / "network_phi050"
            compilation = _compile_assets(
                assets_directory,
                netconvert_binary=arguments.netconvert_binary,
                diagnostics_path=diagnostics_path,
            )
            compile_diagnostics = compilation["diagnostics"]
            if (
                compile_diagnostics["warning_line_count"]
                or compile_diagnostics["error_line_count"]
                or compile_diagnostics["fatal_line_count"]
            ):
                status = "NETWORK_COMPILE_DIAGNOSTIC_FAILED"
            else:
                try:
                    witness = _execute_witness(
                        assets_directory,
                        compiled_contract=compilation,
                        sumo_binary=arguments.sumo_binary,
                        wrapper=wrapper,
                        diagnostics_path=diagnostics_path,
                    )
                except InternalLinksWitnessExecutionError as error:
                    witness = error.partial_result
                status = str(witness["status"])
                _log(
                    log_handle,
                    "INTERNAL_LINKS_WITNESS_COMPLETED",
                    status=status,
                    executed_simulation_steps=witness["executed_simulation_steps"],
                    A_internal_lane_count=witness["A_internal_lane_count"],
                    A_internal_lane_distinct_vehicle_counts_by_input=witness[
                        "A_internal_lane_distinct_vehicle_counts_by_input"
                    ],
                    road_traffic_physical_warning_count=(
                        witness.get("diagnostics") or {}
                    ).get("road_traffic_physical_warning_count"),
                )
        _log(
            log_handle,
            "RUN_COMPLETED",
            status=status,
            service_calibration_executed=False,
            claim_authorized=False,
        )

    executed = (
        {
            "run_count": int(bool(witness.get("traffic_run_attempted"))),
            "sumo_steps": int(witness["executed_simulation_steps"]),
        }
        if witness is not None
        else {"run_count": 0, "sumo_steps": 0}
    )
    if (
        executed["run_count"] > design.MAXIMUM_RUN_COUNT
        or executed["sumo_steps"] > design.MAXIMUM_SUMO_STEPS
    ):
        raise InternalLinksWitnessRunError("the one-run witness budget was exceeded")
    summary = {
        "schema_version": config["schema_version"],
        "design_id": design.DESIGN_ID,
        "status": status,
        "claim_authorized": False,
        "fresh_service_calibration_design_authorized": bool(
            witness
            and witness.get("fresh_service_calibration_design_authorized") is True
        ),
        "service_calibration_execution_authorized": False,
        "service_calibration_executed": False,
        "single_physical_factor": config["single_physical_factor"],
        "environment": {
            "operating_system": platform.system(),
            "python_version": platform.python_version(),
            "sumo_home": os.environ.get("SUMO_HOME"),
            "sumo": sumo_version,
            "netconvert": netconvert_version,
        },
        "budget": {"planned": design.planned_budget(), "executed": executed},
        "compilation": compilation,
        "witness": witness,
        "diagnostic_summary": support._all_diagnostics(diagnostics_path),
        "claim_boundary": config["claim_boundary"],
        "elapsed_wall_seconds": time.perf_counter() - started,
    }
    _write_json(summary_path, summary)
    return (
        0
        if status == "INTERNAL_LINKS_WITNESS_TECHNICALLY_ADMISSIBLE"
        else 2
    )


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
                    "fresh_service_calibration_design_authorized": False,
                    "service_calibration_execution_authorized": False,
                    "service_calibration_executed": False,
                    "error": f"{type(error).__name__}: {error}",
                    "diagnostic_summary": (
                        support._all_diagnostics(diagnostics_path)
                        if diagnostics_path.is_file()
                        else None
                    ),
                },
            )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
