#!/usr/bin/env python3
"""Run the matched ON/CUT no-event baseline recalibration in SUMO."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import platform
import subprocess
import sys
import time
from collections import defaultdict
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import recirculation_transfer_pilot_v01 as design  # noqa: E402

BASELINE_START_SECONDS = 400.0
BASELINE_END_SECONDS = 600.0
BASELINE_BIN_SECONDS = 40.0
BASELINE_BIN_COUNT = int(
    (BASELINE_END_SECONDS - BASELINE_START_SECONDS) / BASELINE_BIN_SECONDS
)
RUN_END_SECONDS = max(design.ANALYSIS_END_TIMES_SECONDS)
COMMON_EDGES = ("UPSTREAM", "DOWNSTREAM")
FLOW_EDGES = {
    "A": ("UPSTREAM",),
    "B": ("DOWNSTREAM",),
    "C": ("RETURN_OUT", "PRIMARY_SHARED", "PRIMARY_DEDICATED"),
    "primary": ("PRIMARY_SHARED", "PRIMARY_DEDICATED"),
    "return": ("RETURN_OUT",),
}
class PilotRunError(RuntimeError):
    """One SUMO case could not produce an interpretable result."""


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


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(_plain(value), allow_nan=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _version(binary: str) -> dict[str, Any]:
    completed = subprocess.run(
        [binary, "--version"],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    first = (completed.stdout or completed.stderr).splitlines()
    return {
        "command": binary,
        "return_code": completed.returncode,
        "first_line": first[0] if first else "",
    }


def _compile_assets(case: Any, directory: Path, netconvert: str) -> None:
    assets = directory / "assets"
    assets.mkdir(parents=True)
    for name, content in design.plain_xml_assets(
        case, departure_end_seconds=RUN_END_SECONDS
    ).items():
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


def _near_entry_stopped(connection: Any, lane_id: str) -> bool:
    zone = design.UPSTREAM_BOUNDARY_ZONE_METERS
    speed_limit = design.STOPPED_SPEED_MPS
    for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id):
        if (
            connection.vehicle.getSpeed(vehicle_id) <= speed_limit
            and connection.vehicle.getLanePosition(vehicle_id) <= zone
        ):
            return True
    return False


def _front_stopped_at_stop_line(connection: Any, lane_id: str) -> str | None:
    zone = design.UPSTREAM_BOUNDARY_ZONE_METERS
    speed_limit = design.STOPPED_SPEED_MPS
    lane_length = connection.lane.getLength(lane_id)
    candidates = [
        vehicle_id
        for vehicle_id in connection.lane.getLastStepVehicleIDs(lane_id)
        if connection.vehicle.getSpeed(vehicle_id) <= speed_limit
        and connection.vehicle.getLanePosition(vehicle_id) >= lane_length - zone
    ]
    if not candidates:
        return None
    return max(candidates, key=connection.vehicle.getLanePosition)


def _leader_is_stopped_on_path(
    connection: Any, upstream_vehicle_id: str, receiving_lane_id: str
) -> bool:
    leader = connection.vehicle.getLeader(
        upstream_vehicle_id, 2.0 * design.UPSTREAM_BOUNDARY_ZONE_METERS
    )
    if not leader:
        return False
    leader_id, _gap = leader
    if connection.vehicle.getSpeed(leader_id) > design.STOPPED_SPEED_MPS:
        return False
    leader_lane = connection.vehicle.getLaneID(leader_id)
    return leader_lane == receiving_lane_id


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
        if vehicle_id is not None and _leader_is_stopped_on_path(
            connection, vehicle_id, receiving_lane_id
        ):
            return True
    return False


def _cascade_flags(
    connection: Any, available_lanes: set[str], approach_geometry: Any
) -> tuple[bool, bool]:
    path_lanes = design.CASCADE_PATH_LANES_BY_GEOMETRY[approach_geometry]
    flags = []
    for boundary in ("B", "A"):
        flags.append(
            any(
                _path_is_constrained(
                    connection,
                    receiving_lane_id,
                    tuple(upstream_lane_ids),
                    available_lanes,
                )
                for receiving_lane_id, upstream_lane_ids in path_lanes[boundary]
            )
        )
    return flags[0], flags[1]


def _bin_index(time_seconds: float) -> int | None:
    if time_seconds <= BASELINE_START_SECONDS or time_seconds > BASELINE_END_SECONDS:
        return None
    return min(
        int((time_seconds - BASELINE_START_SECONDS - 1e-9) // BASELINE_BIN_SECONDS),
        int((BASELINE_END_SECONDS - BASELINE_START_SECONDS) / BASELINE_BIN_SECONDS) - 1,
    )


def _make_metrics(
    end_seconds: float,
    network_time: float,
    pending_time: float,
    terminal_count: int,
) -> Any:
    return design.EndpointMetrics(
        end_time_seconds=end_seconds,
        network_time_spent_vehicle_seconds=network_time,
        external_queue_time_spent_vehicle_seconds=pending_time,
        terminal_system_vehicle_count=terminal_count,
    )


def _run_case(
    case: Any,
    directory: Path,
    *,
    sumo: str,
    netconvert: str,
) -> tuple[Any, dict[str, Any]]:
    directory.mkdir(parents=True)
    _compile_assets(case, directory, netconvert)

    import traci  # type: ignore[import-not-found]

    plans = tuple(
        design.build_vehicle_plans(
            case.topology, departure_end_seconds=RUN_END_SECONDS
        )
    )
    source_plans = tuple(plan for plan in plans if plan.source_edge_id == "SOURCE")
    if (
        not source_plans
        or min(plan.depart_seconds for plan in source_plans) < 0.0
        or max(plan.depart_seconds for plan in source_plans)
        < RUN_END_SECONDS - design.SOURCE_HEADWAY_SECONDS - 1e-9
        or any(plan.depart_seconds >= RUN_END_SECONDS for plan in source_plans)
    ):
        raise PilotRunError("source vehicle plans do not cover the fixed departure horizon")
    planned_departures = {plan.vehicle_id: plan.depart_seconds for plan in plans}
    if len(planned_departures) != len(plans):
        raise PilotRunError("vehicle plan ids are not unique")

    label = f"recirculation-{case.case_id}-{os.getpid()}"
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
    last_external_edge: dict[str, str] = {}
    edge_entries = {edge: 0 for edge in design.EDGE_IDS}
    baseline_entries = [defaultdict(int) for _ in range(BASELINE_BIN_COUNT)]
    baseline_occupancy_sums = [
        defaultdict(float) for _ in range(BASELINE_BIN_COUNT)
    ]
    baseline_active_sums = [0.0] * BASELINE_BIN_COUNT
    baseline_pending_sums = [0.0] * BASELINE_BIN_COUNT
    baseline_samples = [0] * BASELINE_BIN_COUNT
    b_flags: list[bool] = []
    a_flags: list[bool] = []
    network_time = {end: 0.0 for end in design.ANALYSIS_END_TIMES_SECONDS}
    pending_time = {end: 0.0 for end in design.ANALYSIS_END_TIMES_SECONDS}
    terminal_count = {end: 0 for end in design.ANALYSIS_END_TIMES_SECONDS}
    terminal_network = {end: 0 for end in design.ANALYSIS_END_TIMES_SECONDS}
    terminal_pending = {end: 0 for end in design.ANALYSIS_END_TIMES_SECONDS}
    collision_ids: set[str] = set()
    teleport_ids: set[str] = set()
    maximum_ledger_residual = 0
    maximum_stopped = 0
    available_lanes = set(connection.lane.getIDList())
    external_lane_storage_m = sum(
        connection.lane.getLength(lane_id)
        for lane_id in available_lanes
        if not lane_id.startswith(":")
    )
    trace_path = directory / "trace.jsonl.gz"

    try:
        with gzip.open(trace_path, "wt", encoding="utf-8", newline="\n") as trace:
            while connection.simulation.getTime() < RUN_END_SECONDS - 1e-9:
                before = connection.simulation.getTime()
                service = design.primary_exit_service_state(before, case.event_arm)
                connection.trafficlight.setRedYellowGreenState(
                    design.TLS_ID, service.red_yellow_green_state
                )
                connection.simulationStep()
                now = connection.simulation.getTime()
                departed.update(connection.simulation.getDepartedIDList())
                arrived.update(connection.simulation.getArrivedIDList())
                collision_ids.update(connection.simulation.getCollidingVehiclesIDList())
                teleport_ids.update(connection.simulation.getStartingTeleportIDList())
                teleport_ids.update(connection.simulation.getEndingTeleportIDList())
                active_ids = set(connection.vehicle.getIDList())

                unknown = departed.difference(planned_departures)
                if unknown:
                    raise PilotRunError(f"SUMO departed unknown planned ids: {sorted(unknown)[:3]}")
                due = {
                    vehicle_id
                    for vehicle_id, depart_time in planned_departures.items()
                    if depart_time <= now + 1e-9
                }
                pending_ids = due.difference(departed)
                ledger_residual = len(departed) - len(arrived) - len(active_ids)
                maximum_ledger_residual = max(maximum_ledger_residual, abs(ledger_residual))

                step_entries = defaultdict(int)
                stopped = 0
                for vehicle_id in active_ids:
                    if connection.vehicle.getSpeed(vehicle_id) <= design.STOPPED_SPEED_MPS:
                        stopped += 1
                    road_id = connection.vehicle.getRoadID(vehicle_id)
                    if road_id and not road_id.startswith(":"):
                        if last_external_edge.get(vehicle_id) != road_id:
                            if road_id in edge_entries:
                                edge_entries[road_id] += 1
                                step_entries[road_id] += 1
                            last_external_edge[vehicle_id] = road_id
                maximum_stopped = max(maximum_stopped, stopped)

                b_constrained, a_constrained = _cascade_flags(
                    connection, available_lanes, case.approach_geometry
                )
                if design.EVENT_ONSET_SECONDS < now <= 960.0 + 1e-9:
                    b_flags.append(b_constrained)
                    a_flags.append(a_constrained)

                for end in design.ANALYSIS_END_TIMES_SECONDS:
                    if design.EVENT_ONSET_SECONDS < now <= end + 1e-9:
                        network_time[end] += len(active_ids) * design.STEP_SECONDS
                        pending_time[end] += len(pending_ids) * design.STEP_SECONDS
                    if abs(now - end) <= design.STEP_SECONDS / 2:
                        terminal_network[end] = len(active_ids)
                        terminal_pending[end] = len(pending_ids)
                        terminal_count[end] = len(active_ids) + len(pending_ids)

                bin_index = _bin_index(now)
                if bin_index is not None:
                    baseline_samples[bin_index] += 1
                    baseline_active_sums[bin_index] += len(active_ids)
                    baseline_pending_sums[bin_index] += len(pending_ids)
                    for edge in COMMON_EDGES:
                        baseline_occupancy_sums[bin_index][edge] += (
                            connection.edge.getLastStepOccupancy(edge)
                        )
                    for name, edges in FLOW_EDGES.items():
                        baseline_entries[bin_index][name] += sum(
                            step_entries[edge] for edge in edges
                        )

                trace.write(
                    json.dumps(
                        {
                            "time_seconds": now,
                            "active": len(active_ids),
                            "scheduled_due_pending": len(pending_ids),
                            "stopped": stopped,
                            "cumulative_edge_entries": edge_entries,
                            "b_receiving_constraint": b_constrained,
                            "a_receiving_constraint": a_constrained,
                            "primary_exit_open": service.primary_exit_open,
                            "target_service_fraction": service.target_fraction,
                            "ledger_residual": ledger_residual,
                        },
                        allow_nan=False,
                        separators=(",", ":"),
                        sort_keys=True,
                    )
                    + "\n"
                )
    finally:
        connection.close()

    classification = design.classify_cascade(
        tuple(b_flags),
        tuple(a_flags),
        start_time_seconds=design.EVENT_ONSET_SECONDS + design.STEP_SECONDS,
    )
    metrics = tuple(
        _make_metrics(end, network_time[end], pending_time[end], terminal_count[end])
        for end in design.ANALYSIS_END_TIMES_SECONDS
    )
    outcome = design.PilotOutcome(
        case=case,
        classification=classification,
        endpoint_metrics=metrics,
    )
    baseline_bins = []
    for index in range(BASELINE_BIN_COUNT):
        samples = baseline_samples[index]
        baseline_bins.append(
            {
                "start_seconds": BASELINE_START_SECONDS + index * BASELINE_BIN_SECONDS,
                "end_seconds": BASELINE_START_SECONDS + (index + 1) * BASELINE_BIN_SECONDS,
                "mean_active": baseline_active_sums[index] / samples if samples else None,
                "mean_scheduled_due_pending": (
                    baseline_pending_sums[index] / samples if samples else None
                ),
                "mean_occupancy": {
                    edge: baseline_occupancy_sums[index][edge] / samples
                    if samples
                    else None
                    for edge in COMMON_EDGES
                },
                "entry_flows": dict(baseline_entries[index]),
            }
        )

    summary = {
        "status": "SUCCESS",
        "case": _plain(case),
        "classification": _plain(classification),
        "endpoint_metrics": _plain(metrics),
        "baseline_bins": baseline_bins,
        "edge_entries": edge_entries,
        "maximum_stopped_vehicle_count": maximum_stopped,
        "terminal_network_vehicle_count": terminal_network,
        "terminal_scheduled_due_pending_count": terminal_pending,
        "planned_vehicle_count": len(plans),
        "departed_vehicle_count": len(departed),
        "arrived_vehicle_count": len(arrived),
        "active_vehicle_count_final": len(departed) - len(arrived),
        "maximum_absolute_ledger_residual": maximum_ledger_residual,
        "collision_vehicle_ids_count": len(collision_ids),
        "teleport_vehicle_ids_count": len(teleport_ids),
        "external_lane_storage_m": external_lane_storage_m,
        "integrity_passed": (
            maximum_ledger_residual == 0
            and not collision_ids
            and not teleport_ids
        ),
    }
    _write_json(directory / "summary.json", summary)
    return outcome, summary


def _baseline_assessment(summaries: list[dict[str, Any]]) -> dict[str, Any]:
    def relative_difference(left: float, right: float) -> float:
        denominator = max(abs(left), abs(right))
        return 0.0 if denominator == 0.0 else abs(left - right) / denominator

    def normalized_absolute_deviation(left: list[float], right: list[float]) -> float:
        numerator = sum(abs(a - b) for a, b in zip(left, right, strict=True))
        denominator = sum((abs(a) + abs(b)) / 2.0 for a, b in zip(left, right, strict=True))
        return 0.0 if denominator == 0.0 else numerator / denominator

    by_key = {
        (row["case"]["topology"], row["case"]["approach_geometry"]): row
        for row in summaries
    }
    comparisons = []
    passed = True
    for geometry in (member.value for member in design.ApproachGeometry):
        on = by_key[(design.Topology.ON.value, geometry)]
        cut = by_key[(design.Topology.CUT.value, geometry)]
        bin_differences = []
        for on_bin, cut_bin in zip(on["baseline_bins"], cut["baseline_bins"], strict=True):
            flow_differences = {
                name: cut_bin["entry_flows"].get(name, 0)
                - on_bin["entry_flows"].get(name, 0)
                for name in FLOW_EDGES
            }
            occupancy_differences = {
                edge: cut_bin["mean_occupancy"][edge]
                - on_bin["mean_occupancy"][edge]
                for edge in COMMON_EDGES
            }
            bin_differences.append(
                {
                    "start_seconds": on_bin["start_seconds"],
                    "flow_cut_minus_on": flow_differences,
                    "occupancy_cut_minus_on": occupancy_differences,
                    "mean_active_cut_minus_on": (
                        cut_bin["mean_active"] - on_bin["mean_active"]
                    ),
                }
            )
        flow_relative_differences = {}
        flow_time_series_nad = {}
        for name in FLOW_EDGES:
            on_values = [float(row["entry_flows"].get(name, 0)) for row in on["baseline_bins"]]
            cut_values = [float(row["entry_flows"].get(name, 0)) for row in cut["baseline_bins"]]
            flow_relative_differences[name] = relative_difference(
                sum(on_values), sum(cut_values)
            )
            flow_time_series_nad[name] = normalized_absolute_deviation(
                on_values, cut_values
            )
        occupancy_relative_differences = {}
        occupancy_time_series_nad = {}
        for edge in COMMON_EDGES:
            on_values = [float(row["mean_occupancy"][edge]) for row in on["baseline_bins"]]
            cut_values = [float(row["mean_occupancy"][edge]) for row in cut["baseline_bins"]]
            occupancy_relative_differences[edge] = relative_difference(
                sum(on_values) / len(on_values), sum(cut_values) / len(cut_values)
            )
            occupancy_time_series_nad[edge] = normalized_absolute_deviation(
                on_values, cut_values
            )
        on_active = [float(row["mean_active"]) for row in on["baseline_bins"]]
        cut_active = [float(row["mean_active"]) for row in cut["baseline_bins"]]
        on_pending = [
            float(row["mean_scheduled_due_pending"]) for row in on["baseline_bins"]
        ]
        cut_pending = [
            float(row["mean_scheduled_due_pending"]) for row in cut["baseline_bins"]
        ]
        component_checks = {
            "aggregate_entry_flow_relative_difference_le_0.025": all(
                value <= 0.025 for value in flow_relative_differences.values()
            ),
            "aggregate_occupancy_relative_difference_le_0.05": all(
                value <= 0.05 for value in occupancy_relative_differences.values()
            ),
            "mean_active_relative_difference_le_0.05": relative_difference(
                sum(on_active) / len(on_active), sum(cut_active) / len(cut_active)
            )
            <= 0.05,
            "on_mean_due_pending_le_0.25": (
                sum(on_pending) / len(on_pending) <= 0.25
            ),
            "cut_mean_due_pending_le_0.25": (
                sum(cut_pending) / len(cut_pending) <= 0.25
            ),
            "mean_due_pending_absolute_difference_le_0.25": abs(
                sum(on_pending) / len(on_pending)
                - sum(cut_pending) / len(cut_pending)
            )
            <= 0.25,
            "forty_second_time_series_nad_le_0.10": max(
                [normalized_absolute_deviation(on_active, cut_active)]
                + list(flow_time_series_nad.values())
                + list(occupancy_time_series_nad.values())
            )
            <= 0.10,
            "external_lane_storage_equal": abs(
                cut["external_lane_storage_m"] - on["external_lane_storage_m"]
            )
            <= 1e-9,
        }
        structural_pass = (
            on["classification"].get("cascade_depth") == 0
            and cut["classification"].get("cascade_depth") == 0
            and on["integrity_passed"]
            and cut["integrity_passed"]
        )
        comparison_passed = structural_pass and all(component_checks.values())
        passed = passed and comparison_passed
        comparisons.append(
            {
                "approach_geometry": geometry,
                "structural_pass": structural_pass,
                "component_checks": component_checks,
                "aggregate_flow_relative_differences": flow_relative_differences,
                "aggregate_occupancy_relative_differences": (
                    occupancy_relative_differences
                ),
                "mean_active_relative_difference": relative_difference(
                    sum(on_active) / len(on_active), sum(cut_active) / len(cut_active)
                ),
                "mean_due_pending": {
                    "on": sum(on_pending) / len(on_pending),
                    "cut": sum(cut_pending) / len(cut_pending),
                    "absolute_difference": abs(
                        sum(on_pending) / len(on_pending)
                        - sum(cut_pending) / len(cut_pending)
                    ),
                },
                "time_series_nad": {
                    "active": normalized_absolute_deviation(on_active, cut_active),
                    "entry_flows": flow_time_series_nad,
                    "occupancy": occupancy_time_series_nad,
                },
                "passed": comparison_passed,
                "bins": bin_differences,
            }
        )
    return {
        "status": "PASS" if passed else "FAIL",
        "baseline_bin_seconds": BASELINE_BIN_SECONDS,
        "comparisons": comparisons,
    }


def _run_case_recorded(
    case: Any,
    directory: Path,
    *,
    sumo: str,
    netconvert: str,
) -> tuple[Any, dict[str, Any]]:
    try:
        return _run_case(
            case,
            directory,
            sumo=sumo,
            netconvert=netconvert,
        )
    except Exception as error:
        directory.mkdir(parents=True, exist_ok=True)
        _write_json(
            directory / "summary.json",
            {
                "status": "FAILED",
                "case": _plain(case),
                "error": f"{type(error).__name__}: {error}",
            },
        )
        raise


def _baseline_cases() -> tuple[Any, ...]:
    matrix = tuple(design.case_matrix())
    no_event = tuple(
        case for case in matrix if case.event_arm is design.EventArm.NO_EVENT
    )
    event = tuple(case for case in matrix if case.event_arm is design.EventArm.EVENT)
    if len(no_event) != 4 or len(event) != 4:
        raise PilotRunError("case_matrix must contain four NO_EVENT and four EVENT cases")
    return no_event


def run_study(arguments: argparse.Namespace) -> int:
    output = arguments.output_root.resolve()
    output.mkdir(parents=True, exist_ok=False)
    _write_json(
        output / "environment.json",
        {
            "created_unix_seconds": time.time(),
            "design_id": design.DESIGN_ID,
            "execution_phase": design.EXECUTION_PHASE,
            "platform": platform.platform(),
            "python": sys.version,
            "sumo": _version(arguments.sumo),
            "netconvert": _version(arguments.netconvert),
            "step_seconds": design.STEP_SECONDS,
            "source_headway_seconds": design.SOURCE_HEADWAY_SECONDS,
            "baseline_bin_seconds": BASELINE_BIN_SECONDS,
            "departure_end_seconds": RUN_END_SECONDS,
            "analysis_end_times_seconds": design.ANALYSIS_END_TIMES_SECONDS,
        },
    )
    outcomes = []
    summaries = []
    for case in _baseline_cases():
        outcome, summary = _run_case_recorded(
            case,
            output / "cases" / case.case_id,
            sumo=arguments.sumo,
            netconvert=arguments.netconvert,
        )
        outcomes.append(outcome)
        summaries.append(summary)
    baseline = _baseline_assessment(summaries)
    _write_json(output / "baseline-assessment.json", baseline)
    if baseline["status"] != "PASS":
        _write_json(
            output / "study-summary.json",
            {
                "status": "STOPPED_BASELINE_MISMATCH",
                "outcomes": outcomes,
                "baseline_assessment": baseline,
            },
        )
        _write_json(
            output / "run_summary.json",
            {
                "status": "STOPPED_BASELINE_MISMATCH",
                "completed_cases": 4,
                "baseline_status": "FAIL",
                "event_cases_completed": 0,
            },
        )
        return 2

    study_summary = {
        "status": "BASELINE_RECALIBRATION_COMPLETE",
        "outcomes": outcomes,
        "baseline_assessment": baseline,
    }
    _write_json(output / "study-summary.json", study_summary)
    _write_json(
        output / "run_summary.json",
        {
            "status": "BASELINE_RECALIBRATION_COMPLETE",
            "completed_cases": 4,
            "baseline_status": baseline["status"],
            "departure_end_seconds": RUN_END_SECONDS,
            "event_cases_completed": 0,
        },
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--sumo", default="sumo")
    parser.add_argument("--netconvert", default="netconvert")
    arguments = parser.parse_args()
    try:
        return run_study(arguments)
    except Exception as error:
        if arguments.output_root.exists():
            _write_json(
                arguments.output_root / "run_summary.json",
                {
                    "status": "FAILED",
                    "error": f"{type(error).__name__}: {error}",
                },
            )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
