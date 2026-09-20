#!/usr/bin/env python3
"""Run the four prospective no-event arms with SUMO internal links enabled."""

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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import event_propagation_internal_links_no_event_v01 as design  # noqa: E402
from scripts.sumo import run_m_core_event_propagation_physical_recalibration_v01 as support  # noqa: E402


class InternalLinksNoEventRunError(RuntimeError):
    """The run cannot produce an interpretable internal-links diagnostic."""


def _compact_json(value: Any) -> str:
    return support._compact_json(value)


def _write_json(path: Path, value: Any) -> None:
    support._write_json(path, value)


def _log(handle: TextIO, event: str, **fields: Any) -> None:
    support._log(handle, event, **fields)


def _require_server_execution(server_execution_ack: str) -> None:
    if platform.system() != "Linux":
        raise InternalLinksNoEventRunError(
            "traffic evolution is restricted to the declared Linux server"
        )
    if server_execution_ack != design.REQUIRED_SERVER_ACKNOWLEDGEMENT:
        raise InternalLinksNoEventRunError(
            "the explicit server-execution acknowledgement is absent"
        )


def _load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise InternalLinksNoEventRunError(f"JSON root must be an object: {path}")
    return value


def _validate_config(config: Mapping[str, Any]) -> None:
    execution = config["execution_policy"]
    prerequisite = config["prerequisite"]
    representation = config["internal_links_contract"]
    matrix = config["no_event_matrix"]
    passage = config["passage_accounting"]
    budget = config["budget"]
    boundaries = config["service_boundaries"]
    expected_boundaries = {
        "phi_0.5": {
            "target_service_vehicles_per_cycle": 0.625,
            "LOWER": {
                "point_id": "g04",
                "primary_green_seconds": 0.8,
                "observed_service_vehicles_per_cycle": 0.5,
            },
            "UPPER": {
                "point_id": "g05",
                "primary_green_seconds": 1.0,
                "observed_service_vehicles_per_cycle": 1.0,
            },
        },
        "phi_0.0": {
            "target_service_vehicles_per_cycle": 1.25,
            "LOWER": {
                "point_id": "g18",
                "primary_green_seconds": 3.6,
                "observed_service_vehicles_per_cycle": 1.0,
            },
            "UPPER": {
                "point_id": "g19",
                "primary_green_seconds": 3.8,
                "observed_service_vehicles_per_cycle": 1.5,
            },
        },
    }
    checks = {
        "design_id": config.get("design_id") == design.DESIGN_ID,
        "server_only": execution.get("execution_location")
        == "GPU2_SUMO_1_25_SERVER_ONLY",
        "server_ack": execution.get("required_server_acknowledgement")
        == design.REQUIRED_SERVER_ACKNOWLEDGEMENT,
        "sumo_home": execution.get("required_sumo_home")
        == design.REQUIRED_SUMO_HOME,
        "outputs": execution.get("allowed_output_files")
        == ["run.log", "run-summary.json", "traffic-errors.log"],
        "warning_suppression_forbidden": execution.get(
            "warning_suppression_forbidden"
        )
        is True,
        "machine_role": execution.get("machine_role")
        == "NUMERICAL_EXECUTION_ENVIRONMENT_NOT_STATISTICAL_REPLICATE",
        "service_design": prerequisite.get("required_design_id")
        == design.REQUIRED_SERVICE_CALIBRATION_DESIGN_ID,
        "service_status": prerequisite.get("required_status")
        == design.REQUIRED_SERVICE_CALIBRATION_STATUS,
        "service_available": prerequisite.get(
            "required_service_brackets_available"
        )
        is True,
        "old_result_forbidden": prerequisite.get(
            "prior_no_internal_links_results_reusable"
        )
        is False,
        "exact_service_boundaries": {
            key: boundaries.get(key) for key in expected_boundaries
        }
        == expected_boundaries,
        "boundary_explanation": boundaries.get("interpretation")
        == (
            "These are observed lower and upper green-time boundaries from an "
            "isolated saturated PRIMARY stream. They define four continuous-route "
            "conditions; they are not linearly interpolated and do not identify a "
            "unique continuous-route capacity."
        ),
        "default_internal_links": representation.get("netconvert_setting")
        == "OMIT_NO_INTERNAL_LINKS_OPTION_USE_DEFAULT_FALSE",
        "all_junction_scope": representation.get("scope")
        == "ALL_JUNCTIONS_IN_EACH_NO_EVENT_NETWORK",
        "fixed_order": matrix.get("fixed_order")
        == [
            "PHI000_D030_INTERNAL_LINKS_NO_EVENT_LOWER",
            "PHI000_D030_INTERNAL_LINKS_NO_EVENT_UPPER",
            "PHI050_D030_INTERNAL_LINKS_NO_EVENT_LOWER",
            "PHI050_D030_INTERNAL_LINKS_NO_EVENT_UPPER",
        ],
        "run_count": matrix.get("planned_run_count") == design.RUN_COUNT,
        "analysis_end": matrix.get("analysis_end_seconds")
        == design.ANALYSIS_END_SECONDS,
        "analysis_steps": matrix.get("analysis_steps_per_run")
        == design.ANALYSIS_STEPS_PER_RUN,
        "maximum_steps": matrix.get("maximum_steps_per_run")
        == design.MAXIMUM_STEPS_PER_RUN,
        "tail": matrix.get("maximum_passage_closure_tail_seconds")
        == design.MAXIMUM_PASSAGE_CLOSURE_TAIL_SECONDS,
        "boundary_semantics": matrix.get("service_boundary_interpretation")
        == "OBSERVED_LOWER_AND_UPPER_GREEN_TIME_BOUNDARIES_NO_INTERPOLATION",
        "passage_identity": passage.get("identity")
        == "VEHICLE_ID_PLUS_WITHIN_VEHICLE_PASSAGE_ORDINAL",
        "passage_scope": passage.get("scope")
        == "EVERY_COMPILED_EXTERNAL_TO_INTERNAL_TO_EXTERNAL_CONNECTION",
        "passage_owner": passage.get("junction_A_owner_rule")
        == "PASSAGE_SCOPED_SOURCE_OR_RETURN_IN_RESET_AFTER_INTERNAL_EXIT",
        "closure_target": passage.get("closure_target")
        == "ANALYSIS_BOUNDARY_ACTIVE_PASSAGES_ONLY",
        "post_analysis_new_entries": passage.get("post_analysis_new_entry_rule")
        == "COUNT_BUT_DO_NOT_ENROLL_IN_THE_FROZEN_CLOSURE_TARGET",
        "short_via_observation": passage.get("observation_rule")
        == (
            "STEPWISE_INTERNAL_WHEN_SAMPLED_OR_ATOMIC_UNIQUE_EXTERNAL_PAIR_"
            "WHEN_VIA_NOT_LONGER_THAN_ONE_MAXIMUM_SPEED_STEP"
        ),
        "budget": budget == design.planned_budget(),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise InternalLinksNoEventRunError(
            f"config differs from executable design: {failed}"
        )


def _validate_sumo_home(
    config: Mapping[str, Any], *, sumo_binary: str, netconvert_binary: str
) -> None:
    required = Path(config["execution_policy"]["required_sumo_home"])
    configured = os.environ.get("SUMO_HOME")
    if configured is None or Path(configured) != required:
        raise InternalLinksNoEventRunError(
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
        raise InternalLinksNoEventRunError(
            f"SUMO_HOME lacks the required SUMO 1.25 structure: {missing}"
        )
    if Path(sumo_binary) != expected_sumo or Path(netconvert_binary) != expected_netconvert:
        raise InternalLinksNoEventRunError(
            "SUMO and netconvert arguments must name binaries under SUMO_HOME"
        )
    tools = str(required / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)


def _binary_version(binary: str) -> dict[str, Any]:
    return support._binary_version(binary)


def _reports_sumo_125(version: Mapping[str, Any]) -> bool:
    return support._reports_sumo_125(version)


def _append_diagnostics(path: Path, label: str, text: str) -> dict[str, Any]:
    return support._append_diagnostics(path, label, text)


def _begin_traffic_diagnostics(path: Path, label: str) -> int:
    return support._begin_traffic_diagnostics(path, label)


def _finish_traffic_diagnostics(
    path: Path, label: str, start: int
) -> dict[str, Any]:
    return support._finish_traffic_diagnostics(path, label, start)


def _all_diagnostics(path: Path) -> dict[str, Any]:
    return support._all_diagnostics(path)


def _write_sumo_stderr_wrapper(directory: Path) -> Path:
    return support._write_sumo_stderr_wrapper(directory)


def _sumo_command(
    wrapper: Path,
    sumo_binary: str,
    diagnostics_path: Path,
    config_path: Path,
) -> list[str]:
    return support._sumo_command(
        wrapper,
        sumo_binary,
        diagnostics_path,
        config_path,
        end_seconds=design.MAXIMUM_RUN_END_SECONDS,
    )


def _netconvert_command(netconvert_binary: str) -> list[str]:
    # Omitting --no-internal-links restores SUMO's default internal lanes.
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


_EXPECTED_EXTERNAL_CONNECTIONS = {
    ("SOURCE", "0", "UPSTREAM", "0"),
    ("RETURN_IN", "0", "UPSTREAM", "0"),
    ("UPSTREAM", "0", "DOWNSTREAM", "0"),
    ("DOWNSTREAM", "0", "RETURN_OUT", "0"),
    ("DOWNSTREAM", "0", "PRIMARY_EXIT", "0"),
    ("RETURN_OUT", "0", "RETURN_IN", "0"),
}


def _lane_id(edge_id: str, lane_index: str) -> str:
    return f"{edge_id}_{lane_index}"


def _inspect_compiled_network(root: ET.Element) -> dict[str, Any]:
    lane_to_edge = {
        str(lane.attrib["id"]): str(edge.attrib["id"])
        for edge in root.findall("edge")
        if edge.attrib.get("function") == "internal"
        for lane in edge.findall("lane")
    }
    if not lane_to_edge:
        raise InternalLinksNoEventRunError(
            "compiled network has no internal lanes"
        )
    rows_by_key: dict[tuple[str, str, str, str], ET.Element] = {}
    for row in root.findall("connection"):
        key = (
            str(row.attrib.get("from", "")),
            str(row.attrib.get("fromLane", "")),
            str(row.attrib.get("to", "")),
            str(row.attrib.get("toLane", "")),
        )
        if key in _EXPECTED_EXTERNAL_CONNECTIONS:
            if key in rows_by_key:
                raise InternalLinksNoEventRunError(
                    f"duplicate compiled external connection: {key}"
                )
            rows_by_key[key] = row
    if set(rows_by_key) != _EXPECTED_EXTERNAL_CONNECTIONS:
        raise InternalLinksNoEventRunError(
            "compiled network does not preserve the six route connections"
        )

    via_contract: dict[str, dict[str, str]] = {}
    via_by_pair: dict[str, str] = {}
    for (from_edge, from_lane, to_edge, to_lane), row in rows_by_key.items():
        via = str(row.attrib.get("via", ""))
        if via not in lane_to_edge:
            raise InternalLinksNoEventRunError(
                f"connection {from_edge}->{to_edge} lacks an internal via lane"
            )
        from_lane_id = _lane_id(from_edge, from_lane)
        to_lane_id = _lane_id(to_edge, to_lane)
        if via in via_contract:
            raise InternalLinksNoEventRunError(
                f"internal via lane is shared ambiguously: {via}"
            )
        via_contract[via] = {
            "from_lane_id": from_lane_id,
            "to_lane_id": to_lane_id,
        }
        via_by_pair[f"{from_lane_id}->{to_lane_id}"] = via

    junction_a = next(
        (row for row in root.findall("junction") if row.attrib.get("id") == "A"),
        None,
    )
    if junction_a is None or junction_a.attrib.get("type") != "zipper":
        raise InternalLinksNoEventRunError("compiled junction A is not zipper")
    a_rows = [
        rows_by_key[(source, "0", "UPSTREAM", "0")]
        for source in ("SOURCE", "RETURN_IN")
    ]
    if any(row.attrib.get("state") != "Z" for row in a_rows):
        raise InternalLinksNoEventRunError("compiled A merge links are not state Z")
    if any(
        not math.isclose(
            float(row.attrib.get("visibility", "nan")), 50.0, abs_tol=1e-12
        )
        for row in a_rows
    ):
        raise InternalLinksNoEventRunError(
            "compiled A merge does not preserve equal 50 m visibility"
        )
    a_internal = {
        str(row.attrib["via"])
        for row in a_rows
    }
    if not a_internal <= set(junction_a.attrib.get("intLanes", "").split()):
        raise InternalLinksNoEventRunError(
            "junction A intLanes omits a merge via lane"
        )

    c_rows = [
        rows_by_key[("DOWNSTREAM", "0", target, "0")]
        for target in ("RETURN_OUT", "PRIMARY_EXIT")
    ]
    if [row.attrib.get("linkIndex") for row in c_rows] != ["0", "1"] or any(
        row.attrib.get("tl") != design.TLS_ID for row in c_rows
    ):
        raise InternalLinksNoEventRunError(
            "compiled C controlled-link indices differ from RETURN/PRIMARY"
        )
    return {
        "internal_lane_to_edge": dict(sorted(lane_to_edge.items())),
        "via_contract": dict(sorted(via_contract.items())),
        "via_lane_by_external_pair": dict(sorted(via_by_pair.items())),
        "A_internal_lane_ids": sorted(a_internal),
    }


def _compile_assets(
    directory: Path,
    planned_feedback_share: float,
    *,
    netconvert_binary: str,
    diagnostics_path: Path,
) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=False)
    for name, content in design.network_plain_xml_assets(
        planned_feedback_share
    ).items():
        (directory / name).write_text(content, encoding="utf-8", newline="\n")
    completed = subprocess.run(
        _netconvert_command(netconvert_binary),
        cwd=directory,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    label = f"NETCONVERT INTERNAL_LINKS_NO_EVENT_PHI{int(100 * planned_feedback_share):03d}"
    diagnostics = _append_diagnostics(
        diagnostics_path,
        label,
        (completed.stdout or "") + (completed.stderr or ""),
    )
    network_path = directory / "network.net.xml"
    if completed.returncode != 0 or not network_path.is_file():
        raise InternalLinksNoEventRunError(
            f"netconvert failed for phi={planned_feedback_share}"
        )
    if (
        diagnostics["warning_line_count"]
        or diagnostics["error_line_count"]
        or diagnostics["fatal_line_count"]
    ):
        raise InternalLinksNoEventRunError(
            f"netconvert emitted a diagnostic for phi={planned_feedback_share}"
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


def _validate_runtime(
    connection: Any, compiled: Mapping[str, Any]
) -> dict[str, Any]:
    lanes = set(connection.lane.getIDList())
    required_external = {
        "SOURCE_0",
        "UPSTREAM_0",
        "DOWNSTREAM_0",
        "RETURN_OUT_0",
        "RETURN_IN_0",
        "PRIMARY_EXIT_0",
    }
    via_contract = compiled["via_contract"]
    internal_lanes = set(via_contract)
    if not required_external <= lanes:
        raise InternalLinksNoEventRunError(
            f"runtime lacks external lanes: {sorted(required_external - lanes)}"
        )
    if not internal_lanes <= lanes:
        raise InternalLinksNoEventRunError(
            f"runtime lacks internal lanes: {sorted(internal_lanes - lanes)}"
        )
    edge_by_lane = compiled["internal_lane_to_edge"]
    maximum_step_distance = 5.0 * design.STEP_SECONDS
    passage_observation_mode_by_via: dict[str, str] = {}
    atomic_external_pair_vias: set[str] = set()
    for via, row in via_contract.items():
        if str(connection.lane.getEdgeID(via)) != str(edge_by_lane[via]):
            raise InternalLinksNoEventRunError(
                f"runtime internal edge mismatch for {via}"
            )
        length = float(connection.lane.getLength(via))
        if length <= maximum_step_distance + 1e-12:
            atomic_external_pair_vias.add(via)
            passage_observation_mode_by_via[via] = (
                "STEPWISE_INTERNAL_OR_ATOMIC_UNIQUE_EXTERNAL_PAIR"
            )
        else:
            passage_observation_mode_by_via[via] = (
                "STEPWISE_INTERNAL_REQUIRED"
            )
        links = connection.lane.getLinks(row["from_lane_id"], extended=True)
        matching = [
            link
            for link in links
            if len(link) == 8
            and str(link[0]) == row["to_lane_id"]
            and str(link[4]) == via
        ]
        if len(matching) != 1:
            raise InternalLinksNoEventRunError(
                f"runtime link contract differs for internal lane {via}"
            )
    expected_controlled = (
        (("DOWNSTREAM_0", "RETURN_OUT_0"),),
        (("DOWNSTREAM_0", "PRIMARY_EXIT_0"),),
    )
    if _controlled_links(connection) != expected_controlled:
        raise InternalLinksNoEventRunError(
            "controlled-link order differs from RETURN/PRIMARY"
        )
    states = {
        str(phase.state)
        for logic in connection.trafficlight.getAllProgramLogics(design.TLS_ID)
        for phase in getattr(logic, "phases", ())
    }
    if not {"GG", "Gy", "Gr"} <= states:
        raise InternalLinksNoEventRunError(
            "static C programme lacks GG/Gy/Gr"
        )
    return {
        "available_lanes": lanes,
        "via_contract": via_contract,
        "via_lane_by_external_pair": compiled["via_lane_by_external_pair"],
        "A_internal_lane_ids": compiled["A_internal_lane_ids"],
        "atomic_external_pair_via_lane_ids": sorted(
            atomic_external_pair_vias
        ),
        "passage_observation_mode_by_via": dict(
            sorted(passage_observation_mode_by_via.items())
        ),
    }


def _command_signal_and_readback(
    connection: Any, state: str, account: dict[str, Any]
) -> None:
    connection.trafficlight.setRedYellowGreenState(design.TLS_ID, state)
    account["commands"] += 1
    account["state_counts"][state] += 1
    observed = connection.trafficlight.getRedYellowGreenState(design.TLS_ID)
    account["readbacks"] += 1
    if observed != state:
        account["mismatches"] += 1
        raise InternalLinksNoEventRunError(
            "no-event traffic-light readback mismatch"
        )


def _near_entry_stopped(connection: Any, lane_id: str) -> bool:
    return any(
        connection.vehicle.getSpeed(vehicle_id) <= design.STOPPED_SPEED_MPS
        and connection.vehicle.getLanePosition(vehicle_id)
        <= design.UPSTREAM_BOUNDARY_ZONE_METERS
        for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id)
    )


def _front_stopped_at_stop_line(connection: Any, lane_id: str) -> str | None:
    length = float(connection.lane.getLength(lane_id))
    candidates = [
        vehicle_id
        for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id)
        if connection.vehicle.getSpeed(vehicle_id) <= design.STOPPED_SPEED_MPS
        and connection.vehicle.getLanePosition(vehicle_id)
        >= length - design.UPSTREAM_BOUNDARY_ZONE_METERS
    ]
    if not candidates:
        return None
    return max(candidates, key=connection.vehicle.getLanePosition)


def _leader_is_stopped_on_receiving_path(
    connection: Any,
    upstream_vehicle_id: str,
    accepted_lane_ids: set[str],
) -> bool:
    leader = connection.vehicle.getLeader(
        upstream_vehicle_id, 2.0 * design.UPSTREAM_BOUNDARY_ZONE_METERS
    )
    if not leader:
        return False
    leader_id, _gap = leader
    return bool(
        connection.vehicle.getSpeed(leader_id) <= design.STOPPED_SPEED_MPS
        and connection.vehicle.getLaneID(leader_id) in accepted_lane_ids
    )


def _path_is_constrained(
    connection: Any,
    receiving_lane_id: str,
    upstream_lane_ids: tuple[str, ...],
    available_lanes: set[str],
    via_lane_by_pair: Mapping[str, str],
) -> bool:
    if receiving_lane_id not in available_lanes or not _near_entry_stopped(
        connection, receiving_lane_id
    ):
        return False
    receiving_vias = {
        via
        for pair, via in via_lane_by_pair.items()
        if pair.split("->", 1)[-1] == receiving_lane_id
    }
    if not receiving_vias:
        raise InternalLinksNoEventRunError(
            f"no compiled internal path enters {receiving_lane_id}"
        )
    for upstream_lane_id in upstream_lane_ids:
        if upstream_lane_id not in available_lanes:
            continue
        vehicle_id = _front_stopped_at_stop_line(connection, upstream_lane_id)
        if vehicle_id is None:
            continue
        if f"{upstream_lane_id}->{receiving_lane_id}" not in via_lane_by_pair:
            raise InternalLinksNoEventRunError(
                f"compiled path is absent for {upstream_lane_id}->{receiving_lane_id}"
            )
        if _leader_is_stopped_on_receiving_path(
            connection, vehicle_id, {receiving_lane_id, *receiving_vias}
        ):
            return True
    return False


def _cascade_flags(
    connection: Any,
    available_lanes: set[str],
    via_lane_by_pair: Mapping[str, str],
) -> tuple[bool, bool]:
    b_constrained = _path_is_constrained(
        connection,
        "DOWNSTREAM_0",
        ("UPSTREAM_0",),
        available_lanes,
        via_lane_by_pair,
    )
    a_constrained = _path_is_constrained(
        connection,
        "UPSTREAM_0",
        ("SOURCE_0", "RETURN_IN_0"),
        available_lanes,
        via_lane_by_pair,
    )
    return b_constrained, a_constrained


def _execute_no_event_case(
    case: design.NoEventCase,
    assets_directory: Path,
    *,
    compiled_contract: Mapping[str, Any],
    sumo_binary: str,
    wrapper: Path,
    diagnostics_path: Path,
) -> dict[str, Any]:
    traci = importlib.import_module("traci")
    plans = design.build_vehicle_plans(case.planned_feedback_share)
    planned_departures = {plan.vehicle_id: plan.depart_seconds for plan in plans}
    planned_ids = set(planned_departures)
    label = f"internal-links-no-event-{case.case_id}-{os.getpid()}"
    diagnostic_label = f"SUMO {case.case_id}"
    start = _begin_traffic_diagnostics(diagnostics_path, diagnostic_label)
    connection: Any | None = None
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
    executed_steps = 0
    vehicle_state_observations = 0
    runtime_error: str | None = None
    runtime: dict[str, Any] = {}
    tracker: design.InternalPassageTracker | None = None
    signal_account = {
        "commands": 0,
        "readbacks": 0,
        "mismatches": 0,
        "state_counts": {"GG": 0, "Gy": 0, "Gr": 0},
    }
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
        connection = traci.getConnection(label)
        runtime = _validate_runtime(connection, compiled_contract)
        tracker = design.InternalPassageTracker(
            runtime["via_contract"],
            runtime["A_internal_lane_ids"],
            runtime["atomic_external_pair_via_lane_ids"],
        )
        while True:
            before = float(connection.simulation.getTime())
            if before >= design.ANALYSIS_END_SECONDS - 1e-9:
                if tracker.analysis_boundary_pending_count is None:
                    tracker.begin_close_existing_only()
                if tracker.pending_count == 0:
                    break
                if executed_steps >= design.MAXIMUM_STEPS_PER_RUN:
                    raise InternalLinksNoEventRunError(
                        "analysis-boundary internal passage did not close "
                        "within the frozen tail"
                    )
            state = design.commanded_signal_state(
                before, case.boundary.primary_green_seconds
            )
            _command_signal_and_readback(connection, state, signal_account)
            connection.simulationStep()
            executed_steps += 1
            now = float(connection.simulation.getTime())

            departed.update(connection.simulation.getDepartedIDList())
            arrived.update(connection.simulation.getArrivedIDList())
            step_collisions = set(
                connection.simulation.getCollidingVehiclesIDList()
            )
            step_teleports = set(
                connection.simulation.getStartingTeleportIDList()
            ) | set(connection.simulation.getEndingTeleportIDList())
            collisions.update(step_collisions)
            teleports.update(step_teleports)
            if step_collisions:
                raise InternalLinksNoEventRunError(
                    "collision observed in no-event condition"
                )
            if step_teleports:
                raise InternalLinksNoEventRunError(
                    "teleport observed in no-event condition"
                )
            active = set(connection.vehicle.getIDList())
            if (departed | arrived | active) - planned_ids:
                raise InternalLinksNoEventRunError(
                    "no-event condition encountered an unknown vehicle"
                )
            residual = len(departed) - len(arrived) - len(active)
            maximum_ledger_residual = max(maximum_ledger_residual, abs(residual))
            if residual != 0 or not arrived <= departed or active & arrived:
                raise InternalLinksNoEventRunError(
                    "no-event vehicle ledger does not close"
                )
            current_lane: dict[str, str] = {}
            for vehicle_id in active:
                current_lane[vehicle_id] = str(
                    connection.vehicle.getLaneID(vehicle_id)
                )
                vehicle_state_observations += 1
            tracker.observe(current_lane)

            if now <= design.ANALYSIS_END_SECONDS + 1e-9:
                due_ids = {
                    vehicle_id
                    for vehicle_id, depart_seconds in planned_departures.items()
                    if depart_seconds <= now + 1e-9
                }
                pending_ids = due_ids - departed
                b_constrained, a_constrained = _cascade_flags(
                    connection,
                    runtime["available_lanes"],
                    runtime["via_lane_by_external_pair"],
                )
                if (
                    design.BASELINE_WINDOW_START_SECONDS
                    < now
                    <= design.ANALYSIS_WINDOW_START_SECONDS + 1e-9
                ):
                    pre_b_flags.append(b_constrained)
                    pre_a_flags.append(a_constrained)
                    pre_pending_flags.append(bool(pending_ids))
                if (
                    design.ANALYSIS_WINDOW_START_SECONDS
                    < now
                    <= design.ANALYSIS_END_SECONDS + 1e-9
                ):
                    b_flags.append(b_constrained)
                    a_flags.append(a_constrained)
                    pending_flags.append(bool(pending_ids))
    except Exception as error:
        runtime_error = f"{type(error).__name__}: {error}"
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception as error:
                if runtime_error is None:
                    runtime_error = f"{type(error).__name__}: {error}"
    diagnostics = _finish_traffic_diagnostics(
        diagnostics_path, diagnostic_label, start
    )
    passage_summary = (
        tracker.summary()
        if tracker is not None
        else {
            "analysis_scoped_internal_passages_started": 0,
            "analysis_scoped_internal_passages_completed": 0,
            "passage_closure_mode": "CLOSE_ANALYSIS_BOUNDARY_ACTIVE_ONLY",
            "analysis_boundary_active_internal_passage_count": None,
            "analysis_boundary_passages_completed_in_tail": 0,
            "pending_analysis_boundary_passage_count": None,
            "post_analysis_new_internal_entry_count_ignored": 0,
            "all_analysis_scoped_passages_closed": False,
        }
    )
    pre_classification = design.classify_cascade(
        tuple(pre_b_flags),
        tuple(pre_a_flags),
        start_time_seconds=design.BASELINE_WINDOW_START_SECONDS + design.STEP_SECONDS,
    )
    classification = design.classify_cascade(
        tuple(b_flags),
        tuple(a_flags),
        start_time_seconds=design.ANALYSIS_WINDOW_START_SECONDS + design.STEP_SECONDS,
    )
    pre_queue = design.persistent_intervals(
        tuple(pre_pending_flags),
        start_time_seconds=design.BASELINE_WINDOW_START_SECONDS + design.STEP_SECONDS,
    )
    source_queue = design.persistent_intervals(
        tuple(pending_flags),
        start_time_seconds=design.ANALYSIS_WINDOW_START_SECONDS + design.STEP_SECONDS,
    )
    classification_checks = design.classification_contract(classification)
    technical_valid = all(
        (
            runtime_error is None,
            design.ANALYSIS_STEPS_PER_RUN
            <= executed_steps
            <= design.MAXIMUM_STEPS_PER_RUN,
            len(pre_b_flags) == 1000,
            len(b_flags) == 3000,
            signal_account["commands"] == executed_steps,
            signal_account["readbacks"] == executed_steps,
            signal_account["mismatches"] == 0,
            not collisions,
            not teleports,
            maximum_ledger_residual == 0,
            passage_summary["all_analysis_scoped_passages_closed"] is True,
            passage_summary["pending_analysis_boundary_passage_count"] == 0,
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
        "service_boundary_point_id": case.boundary.point_id,
        "primary_green_seconds": case.boundary.primary_green_seconds,
        "observed_isolated_service_vehicles_per_cycle": (
            case.boundary.observed_service_vehicles_per_cycle
        ),
        "target_service_vehicles_per_cycle": (
            design.TARGET_SERVICE_VEHICLES_PER_CYCLE_BY_PHI[
                case.planned_feedback_share
            ]
        ),
        "service_boundary_interpretation": (
            "OBSERVED_GREEN_TIME_BOUNDARY_NO_INTERPOLATION"
        ),
        "pre_event_classification": support._plain(pre_classification),
        "classification": support._plain(classification),
        "classification_contract": classification_checks,
        "pre_event_source_queue_intervals": support._plain(pre_queue),
        "source_queue_intervals": support._plain(source_queue),
        "pre_event_sample_count": len(pre_b_flags),
        "analysis_sample_count": len(b_flags),
        "planned_vehicle_count": len(plans),
        "planned_return_traversal_count": sum(
            plan.recirculation_count for plan in plans
        ),
        "departed_vehicle_count": len(departed),
        "arrived_vehicle_count": len(arrived),
        "collision_vehicle_count": len(collisions),
        "teleport_vehicle_count": len(teleports),
        "maximum_vehicle_ledger_residual": maximum_ledger_residual,
        "internal_passage_accounting": passage_summary,
        "internal_passage_observation_mode_by_via": runtime.get(
            "passage_observation_mode_by_via", {}
        ),
        "signal_command_count": signal_account["commands"],
        "signal_readback_count": signal_account["readbacks"],
        "signal_readback_mismatch_count": signal_account["mismatches"],
        "commanded_signal_state_step_counts": signal_account["state_counts"],
        "active_vehicle_state_observation_count": vehicle_state_observations,
        "road_traffic_physical_warning_count": diagnostics[
            "road_traffic_physical_warning_count"
        ],
        "diagnostics": diagnostics,
        "analysis_simulation_steps": min(
            executed_steps, design.ANALYSIS_STEPS_PER_RUN
        ),
        "passage_closure_tail_steps": max(
            0, executed_steps - design.ANALYSIS_STEPS_PER_RUN
        ),
        "executed_simulation_steps": executed_steps,
        "traffic_run_attempted": True,
        "runtime_error": runtime_error,
        "technical_valid": technical_valid,
    }


def _executed_budget(
    results: list[Mapping[str, Any]], *, compilation_count: int
) -> dict[str, int]:
    return {
        "sumo_version_probe_invocations": 1,
        "netconvert_version_probe_invocations": 1,
        "network_compilation_invocations": compilation_count,
        "traffic_run_count": sum(
            int(row.get("traffic_run_attempted") is True) for row in results
        ),
        "analysis_sumo_steps": sum(
            int(row.get("analysis_simulation_steps", 0)) for row in results
        ),
        "passage_closure_tail_steps": sum(
            int(row.get("passage_closure_tail_steps", 0)) for row in results
        ),
        "sumo_steps": sum(
            int(row.get("executed_simulation_steps", 0)) for row in results
        ),
        "signal_commands": sum(
            int(row.get("signal_command_count", 0)) for row in results
        ),
        "signal_readbacks": sum(
            int(row.get("signal_readback_count", 0)) for row in results
        ),
        "active_vehicle_state_observations": sum(
            int(row.get("active_vehicle_state_observation_count", 0))
            for row in results
        ),
        "analysis_scoped_internal_passages_started": sum(
            int(
                row.get("internal_passage_accounting", {}).get(
                    "analysis_scoped_internal_passages_started", 0
                )
            )
            for row in results
        ),
        "analysis_scoped_internal_passages_completed": sum(
            int(
                row.get("internal_passage_accounting", {}).get(
                    "analysis_scoped_internal_passages_completed", 0
                )
            )
            for row in results
        ),
        "analysis_boundary_active_internal_passages": sum(
            int(
                row.get("internal_passage_accounting", {}).get(
                    "analysis_boundary_active_internal_passage_count", 0
                )
                or 0
            )
            for row in results
        ),
        "analysis_boundary_passages_completed_in_tail": sum(
            int(
                row.get("internal_passage_accounting", {}).get(
                    "analysis_boundary_passages_completed_in_tail", 0
                )
            )
            for row in results
        ),
        "post_analysis_new_internal_entries_ignored": sum(
            int(
                row.get("internal_passage_accounting", {}).get(
                    "post_analysis_new_internal_entry_count_ignored", 0
                )
            )
            for row in results
        ),
    }


def _failed_decision(status: str) -> dict[str, Any]:
    return {
        "status": status,
        "future_event_design_eligible": False,
        "claim_authorized": False,
    }


def run_study(arguments: argparse.Namespace) -> int:
    # This check precedes config/evidence reads, output creation and binaries.
    _require_server_execution(arguments.server_execution_ack)
    config = _load_json(arguments.config.resolve())
    _validate_config(config)
    service_summary = _load_json(arguments.service_summary.resolve())
    cases = design.no_event_case_matrix(service_summary)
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
        raise InternalLinksNoEventRunError(
            "SUMO and netconvert must both report version 1.25.0"
        )

    output = arguments.output_dir.resolve()
    if output.exists():
        raise InternalLinksNoEventRunError(
            f"output directory already exists: {output}"
        )
    output.mkdir(parents=True, exist_ok=False)
    log_path = output / "run.log"
    summary_path = output / "run-summary.json"
    diagnostics_path = output / "traffic-errors.log"
    diagnostics_path.touch(exist_ok=False)
    started = time.perf_counter()
    results: list[dict[str, Any]] = []
    compilation_count = 0
    decision = _failed_decision("RUN_NOT_STARTED")

    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        _log(log_handle, "RUN_STARTED", design_id=design.DESIGN_ID)
        with tempfile.TemporaryDirectory(
            prefix=".scratch-mcore-internal-links-no-event-", dir=output
        ) as temporary:
            scratch = Path(temporary)
            wrapper = _write_sumo_stderr_wrapper(scratch)
            assets_by_phi: dict[float, Path] = {}
            compiled_by_phi: dict[float, Mapping[str, Any]] = {}
            for phi in design.TARGET_FEEDBACK_SHARES:
                directory = scratch / f"network_phi{int(100 * phi):03d}"
                compiled_by_phi[phi] = _compile_assets(
                    directory,
                    phi,
                    netconvert_binary=arguments.netconvert_binary,
                    diagnostics_path=diagnostics_path,
                )
                compilation_count += 1
                assets_by_phi[phi] = directory

            for case in cases:
                row = _execute_no_event_case(
                    case,
                    assets_by_phi[case.planned_feedback_share],
                    compiled_contract=compiled_by_phi[
                        case.planned_feedback_share
                    ],
                    sumo_binary=arguments.sumo_binary,
                    wrapper=wrapper,
                    diagnostics_path=diagnostics_path,
                )
                results.append(row)
                assessment = design.assess_no_event_condition(row)
                _log(
                    log_handle,
                    "NO_EVENT_CONDITION_COMPLETED",
                    case_id=case.case_id,
                    technical_valid=row["technical_valid"],
                    physical_condition_passed=assessment["passed"],
                    classification=row["classification"]["label"],
                    executed_simulation_steps=row["executed_simulation_steps"],
                    passage_closure_tail_steps=row[
                        "passage_closure_tail_steps"
                    ],
                )
                if not row["technical_valid"]:
                    decision = _failed_decision(
                        "INTERNAL_LINKS_NO_EVENT_TECHNICAL_VALIDITY_FAILED"
                    )
                    break
            else:
                decision = design.terminal_decision(results)
            _log(
                log_handle,
                "RUN_COMPLETED",
                status=decision["status"],
                future_event_design_eligible=decision[
                    "future_event_design_eligible"
                ],
            )

    executed = _executed_budget(results, compilation_count=compilation_count)
    if (
        executed["traffic_run_count"] > design.RUN_COUNT
        or executed["sumo_steps"] > design.MAXIMUM_SUMO_STEPS
        or executed["signal_commands"] > design.MAXIMUM_SIGNAL_COMMANDS
        or executed["signal_readbacks"] > design.MAXIMUM_SIGNAL_READBACKS
    ):
        raise InternalLinksNoEventRunError("the frozen no-event budget was exceeded")
    summary = {
        "schema_version": config["schema_version"],
        "design_id": design.DESIGN_ID,
        "status": decision["status"],
        "decision": decision,
        "future_event_design_eligible": decision[
            "future_event_design_eligible"
        ],
        "claim_authorized": False,
        "service_evidence": {
            "path": str(arguments.service_summary),
            "design_id": service_summary["design_id"],
            "status": service_summary["status"],
            "boundary_semantics": (
                "OBSERVED_LOWER_AND_UPPER_GREEN_TIME_BOUNDARIES_NO_INTERPOLATION"
            ),
        },
        "environment": {
            "operating_system": platform.system(),
            "python_version": platform.python_version(),
            "sumo": sumo_version,
            "netconvert": netconvert_version,
            "machine_role": (
                "NUMERICAL_EXECUTION_ENVIRONMENT_NOT_STATISTICAL_REPLICATE"
            ),
        },
        "budget": {"planned": design.planned_budget(), "executed": executed},
        "no_event_results": results,
        "diagnostic_summary": _all_diagnostics(diagnostics_path),
        "claim_boundary": config["claim_boundary"],
        "elapsed_wall_seconds": time.perf_counter() - started,
    }
    _write_json(summary_path, summary)
    return 0 if decision["future_event_design_eligible"] is True else 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--service-summary", required=True, type=Path)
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
            diagnostics = output / "traffic-errors.log"
            _write_json(
                output / "run-summary.json",
                {
                    "status": "FAILED",
                    "future_event_design_eligible": False,
                    "claim_authorized": False,
                    "error": f"{type(error).__name__}: {error}",
                    "diagnostic_summary": (
                        _all_diagnostics(diagnostics)
                        if diagnostics.is_file()
                        else None
                    ),
                },
            )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
