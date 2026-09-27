"""Server-only Dublin Urban original-demand no-event exposure pilot.

The source Base files are copied unchanged. Only the simulation end and random
seed are overridden for this new development-city probe.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
from typing import Any
import xml.etree.ElementTree as ET


BEGIN = 0
END = 28_800
STEP = 0.5
MAX_STEPS = 57_600
STEPS_PER_MINUTE = 120
OBSERVE_START = 25_200
OBSERVE_END = 28_800
SEED = 42
MAX_WALL_SECONDS = 7_200
SERVER_ACK = "RUN_T2_DUBLIN_URBAN_NOMINAL_BASELINE_ON_SERVER_ONLY"
CHAIN = ("-128571079#1", "-20848447#3", "-20848447#0")
# The two competing outgoing edges at the two signalized junctions.
DIVERSION_EDGES = ("129211848#0", "376465145#0")
TRACKED_EDGES = CHAIN + DIVERSION_EDGES
EDGE_LANES = {edge: (edge + "_0", edge + "_1") for edge in CHAIN}
TLS_IDS = ("1426048871", "cluster_1276069391_1426048854")
SOURCE_FILES = (
    "DCC_simulation.sumo.cfg", "DCC.net.xml", "DCC_trafficlights.add.xml",
    "vtypes.add.xml", "DCC_routes.rou.xml", "DCC_emitters.emi.xml",
    "DCC_detectors.poi.xml",
)
ADDITIONAL_FILES = (
    "DCC_trafficlights.add.xml", "vtypes.add.xml", "DCC_routes.rou.xml",
    "DCC_emitters.emi.xml", "DCC_detectors.poi.xml",
)


def _stage_original(source: Path, output: Path) -> Path:
    source = source.resolve(strict=True)
    output = output.resolve()
    if output == source or source in output.parents:
        raise ValueError("Dublin output must not be inside the original source")
    config = ET.parse(source / "DCC_simulation.sumo.cfg").getroot()
    net = config.find("./input/net-file")
    additional = config.find("./input/additional-files")
    if (
        net is None or net.get("value") != "DCC.net.xml"
        or additional is None
        or tuple(additional.get("value", "").split(",")) != ADDITIONAL_FILES
        or config.find("./time/begin").get("value") != "0"
        or config.find("./time/end").get("value") != "86400"
        or config.find("./time/step-length").get("value") != "0.5"
        or config.find("./output/device.rerouting.probability").get("value") != "1"
        or config.find("./output/device.rerouting.threads").get("value") != "8"
    ):
        raise ValueError("Dublin source is not the original nominal actuated Base configuration")
    output.mkdir(parents=True, exist_ok=False)
    for name in SOURCE_FILES:
        shutil.copy2(source / name, output / name)
    return output / "DCC_simulation.sumo.cfg"


def _count_plan(directory: Path) -> dict[str, int]:
    routes: set[str] = set()
    chain_routes: set[str] = set()
    for _, element in ET.iterparse(directory / "DCC_routes.rou.xml", events=("end",)):
        if element.tag == "route" and element.get("id"):
            route_id = element.attrib["id"]
            routes.add(route_id)
            edges = element.get("edges", "").split()
            if any(tuple(edges[index:index + 3]) == CHAIN for index in range(len(edges) - 2)):
                chain_routes.add(route_id)
        element.clear()
    total = due_by_end = planned_chain_hour = missing_route = 0
    for _, element in ET.iterparse(directory / "DCC_emitters.emi.xml", events=("end",)):
        if element.tag == "vehicle":
            total += 1
            route_id = element.get("route")
            missing_route += route_id not in routes
            departure = float(element.attrib["depart"])
            due_by_end += departure < END
            planned_chain_hour += (
                route_id in chain_routes and OBSERVE_START <= departure < OBSERVE_END
            )
        element.clear()
    result = {
        "original_route_definition_count": len(routes),
        "original_planned_vehicle_count": total,
        "planned_vehicles_before_28800": due_by_end,
        "chain_route_definition_count": len(chain_routes),
        "planned_chain_vehicles_25200_28800": planned_chain_hour,
        "vehicles_without_defined_route": missing_route,
    }
    return result


def _source_plan_counts(directory: Path) -> dict[str, int]:
    result = _count_plan(directory)
    if (
        result["original_route_definition_count"] != 38_573
        or result["original_planned_vehicle_count"] != 418_078
        or result["chain_route_definition_count"] != 1_144
        or result["planned_chain_vehicles_25200_28800"] != 658
        or result["vehicles_without_defined_route"]
    ):
        raise ValueError("Dublin source demand differs from original nominal route schedule")
    return result


def _new_minute(start: int) -> dict[str, Any]:
    return {
        "minute_start_seconds": start,
        "sampled_steps": 0,
        "vehicle_departures": 0,
        "vehicle_arrivals": 0,
        "starting_teleport_events": 0,
        "ending_teleport_events": 0,
        "collision_vehicle_observations": 0,
        "emergency_stop_vehicle_observations": 0,
        "ordered_chain_target_entries": 0,
        "edges": {
            edge: {
                "actual_edge_entries": 0,
                "halted_vehicle_seconds": 0.0,
                "maximum_halting_vehicles": 0,
                "vehicle_lane_occupancy_percent_step_sum": 0.0,
            }
            for edge in CHAIN
        },
        "signals": {tls: {"phase_seconds_by_index": {}} for tls in TLS_IDS},
    }


def _sample_step(
    connection: Any, minute: dict[str, Any], prior_edge_ids: dict[str, set[str]],
    phase_states: dict[str, dict[str, str]],
) -> tuple[list[str], list[str], dict[str, set[str]], set[str]]:
    minute["sampled_steps"] += 1
    departed = connection.simulation.getDepartedIDList()
    arrived = connection.simulation.getArrivedIDList()
    minute["vehicle_departures"] += len(departed)
    minute["vehicle_arrivals"] += len(arrived)
    teleport_starts = connection.simulation.getStartingTeleportIDList()
    teleport_ends = connection.simulation.getEndingTeleportIDList()
    minute["starting_teleport_events"] += len(teleport_starts)
    minute["ending_teleport_events"] += len(teleport_ends)
    minute["collision_vehicle_observations"] += len(
        connection.simulation.getCollidingVehiclesIDList()
    )
    minute["emergency_stop_vehicle_observations"] += len(
        connection.simulation.getEmergencyStoppingVehiclesIDList()
    )
    entered: dict[str, set[str]] = {}
    for edge in TRACKED_EDGES:
        current = set(connection.edge.getLastStepVehicleIDs(edge))
        entered[edge] = current - prior_edge_ids[edge]
        prior_edge_ids[edge] = current
        if edge not in EDGE_LANES:
            continue
        lanes = EDGE_LANES[edge]
        row = minute["edges"][edge]
        row["actual_edge_entries"] += len(entered[edge])
        halted = sum(connection.lane.getLastStepHaltingNumber(lane) for lane in lanes)
        row["halted_vehicle_seconds"] += halted * STEP
        row["maximum_halting_vehicles"] = max(row["maximum_halting_vehicles"], halted)
        row["vehicle_lane_occupancy_percent_step_sum"] += sum(
            connection.lane.getLastStepOccupancy(lane) for lane in lanes
        ) / len(lanes)
    for tls in TLS_IDS:
        phase = str(connection.trafficlight.getPhase(tls))
        phases = minute["signals"][tls]["phase_seconds_by_index"]
        phases[phase] = phases.get(phase, 0.0) + STEP
        if phase not in phase_states[tls]:
            phase_states[tls][phase] = connection.trafficlight.getRedYellowGreenState(tls)
    return departed, arrived, entered, set(teleport_starts) | set(teleport_ends)


def _advance_ordered_chain(
    entered: dict[str, set[str]], progress: dict[str, int], cleared_ids: set[str],
) -> set[str]:
    """Count directly ordered entries, clearing alternate turns and teleports."""
    for vehicle_id in cleared_ids | entered[DIVERSION_EDGES[0]] | entered[DIVERSION_EDGES[1]]:
        progress.pop(vehicle_id, None)
    completed = {vehicle_id for vehicle_id in entered[CHAIN[2]] if progress.get(vehicle_id) == 2}
    for vehicle_id in entered[CHAIN[2]]:
        progress.pop(vehicle_id, None)
    for vehicle_id in entered[CHAIN[1]]:
        if progress.get(vehicle_id) == 1:
            progress[vehicle_id] = 2
    for vehicle_id in entered[CHAIN[0]]:
        progress[vehicle_id] = 1
    return completed


def _summarize_window(minutes: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [row for row in minutes if OBSERVE_START <= row["minute_start_seconds"] < OBSERVE_END]
    summary: dict[str, Any] = {
        "window_seconds": [OBSERVE_START, OBSERVE_END],
        "sampled_minutes": len(rows),
        "vehicle_departures": sum(row["vehicle_departures"] for row in rows),
        "vehicle_arrivals": sum(row["vehicle_arrivals"] for row in rows),
        "starting_teleport_events": sum(row["starting_teleport_events"] for row in rows),
        "ending_teleport_events": sum(row["ending_teleport_events"] for row in rows),
        "collision_vehicle_observations": sum(
            row["collision_vehicle_observations"] for row in rows
        ),
        "emergency_stop_vehicle_observations": sum(
            row["emergency_stop_vehicle_observations"] for row in rows
        ),
        "ordered_chain_target_entries": sum(row["ordered_chain_target_entries"] for row in rows),
        "edges": {}, "signals": {},
    }
    for edge in CHAIN:
        edge_rows = [row["edges"][edge] for row in rows]
        summary["edges"][edge] = {
            "actual_edge_entries": sum(row["actual_edge_entries"] for row in edge_rows),
            "halted_vehicle_seconds": sum(row["halted_vehicle_seconds"] for row in edge_rows),
            "maximum_halting_vehicles": max(row["maximum_halting_vehicles"] for row in edge_rows),
            "mean_vehicle_lane_occupancy_percent": sum(
                row["mean_vehicle_lane_occupancy_percent"] for row in edge_rows
            ) / len(edge_rows),
        }
    for tls in TLS_IDS:
        phases: dict[str, float] = {}
        for row in rows:
            for phase, seconds in row["signals"][tls]["phase_seconds_by_index"].items():
                phases[phase] = phases.get(phase, 0.0) + seconds
        summary["signals"][tls] = {"phase_seconds_by_index": phases}
    return summary


def _error_log_counts(path: Path) -> dict[str, int]:
    counts = {"lines": 0, "warnings": 0, "errors": 0, "no_connection_lines": 0}
    if path.exists():
        for line in path.open(encoding="utf-8", errors="replace"):
            counts["lines"] += 1
            counts["warnings"] += line.startswith("Warning:")
            counts["errors"] += line.startswith("Error:")
            counts["no_connection_lines"] += "no connection" in line.lower()
    return counts


def _command(binary: Path, config: Path) -> list[str]:
    return [
        str(binary), "-c", str(config), "--begin", str(BEGIN), "--end", str(END),
        "--step-length", str(STEP), "--seed", str(SEED), "--no-step-log", "true",
        "--error-log", "sumo.error.log",
    ]


def run_probe(arguments: argparse.Namespace) -> int:
    if arguments.server_execution_ack != SERVER_ACK or os.name != "posix":
        raise ValueError("Dublin traffic simulation is server-only")
    output = arguments.output_dir.resolve()
    config = _stage_original(arguments.source_base_dir, output)
    minutes = [_new_minute(BEGIN + 60 * i) for i in range((END - BEGIN) // 60)]
    prior_ids = {edge: set() for edge in TRACKED_EDGES}
    chain_progress: dict[str, int] = {}
    phase_states: dict[str, dict[str, str]] = {tls: {} for tls in TLS_IDS}
    departed_ids: set[str] = set()
    arrived_ids: set[str] = set()
    target_ids: set[str] = set()
    ordered_target_ids: set[str] = set()
    completed_steps = 0
    connection = None
    original_cwd = Path.cwd()
    started = time.monotonic()
    try:
        plan = _source_plan_counts(output)
        sys.path.insert(0, str(arguments.sumo_tools.resolve(strict=True)))
        import traci  # type: ignore[import-not-found]

        binary = arguments.sumo_bin.resolve(strict=True)
        version = subprocess.run(
            [str(binary), "--version"], check=True, capture_output=True, text=True
        ).stdout.splitlines()[0]
        if not version.endswith("1.18.0"):
            raise RuntimeError("Dublin pilot requires the selected SUMO 1.18.0 binary")
        os.chdir(output)
        traci.start(_command(binary, config), label="DUBLIN_NOMINAL", stdout=subprocess.DEVNULL)
        connection = traci.getConnection("DUBLIN_NOMINAL")
        if not math.isclose(connection.simulation.getTime(), BEGIN, abs_tol=1e-6):
            raise RuntimeError("Dublin pilot did not start at 0 s")
        programs = {tls: connection.trafficlight.getProgram(tls) for tls in TLS_IDS}
        for step in range(MAX_STEPS):
            connection.simulationStep()
            completed_steps = step + 1
            departed, arrived, entered, teleported = _sample_step(
                connection, minutes[step // STEPS_PER_MINUTE], prior_ids, phase_states
            )
            departed_ids.update(departed)
            arrived_ids.update(arrived)
            ordered = _advance_ordered_chain(entered, chain_progress, set(arrived) | teleported)
            minutes[step // STEPS_PER_MINUTE]["ordered_chain_target_entries"] += len(ordered)
            if OBSERVE_START <= step * STEP < OBSERVE_END:
                target_ids.update(prior_ids[CHAIN[-1]])
                ordered_target_ids.update(ordered)
            if completed_steps % STEPS_PER_MINUTE == 0:
                if time.monotonic() - started > MAX_WALL_SECONDS:
                    raise TimeoutError("Dublin pilot exceeded the 7200 s wall-clock cap")
                print(f"completed_minute={completed_steps // STEPS_PER_MINUTE}", flush=True)
        if not math.isclose(connection.simulation.getTime(), END, abs_tol=1e-6):
            raise RuntimeError("Dublin pilot did not end at 28800 s")
        active_at_end = len(connection.vehicle.getIDList())
        connection.close()
        connection = None
        error_log = _error_log_counts(output / "sumo.error.log")
        if error_log["errors"]:
            raise RuntimeError("Dublin nominal pilot completed with SUMO Error lines")
        for minute in minutes:
            for edge in CHAIN:
                row = minute["edges"][edge]
                row["mean_vehicle_lane_occupancy_percent"] = (
                    row.pop("vehicle_lane_occupancy_percent_step_sum") / minute["sampled_steps"]
                )
        (output / "minute-aggregates.json").write_text(
            json.dumps(minutes, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        observation = _summarize_window(minutes)
        safety_count = sum(
            row["collision_vehicle_observations"] + row["emergency_stop_vehicle_observations"]
            for row in minutes
        )
        status = (
            "DEVELOPMENT_NO_EVENT_BASELINE_SAFETY_EVENTS_RETAINED"
            if safety_count else
            "DEVELOPMENT_NO_EVENT_BASELINE_NO_CONNECTION_WARNINGS_RETAINED"
            if error_log["no_connection_lines"] else
            "DEVELOPMENT_NO_EVENT_BASELINE_NO_TARGET_EXPOSURE_RETAINED"
            if not observation["edges"][CHAIN[-1]]["actual_edge_entries"] else
            "DEVELOPMENT_NO_EVENT_BASELINE_NO_ORDERED_CHAIN_EXPOSURE_RETAINED"
            if not ordered_target_ids else
            "DEVELOPMENT_NO_EVENT_BASELINE_COMPLETED"
        )
        summary = {
            "status": status,
            "evidence_role": "NEW_CITY_DEVELOPMENT_EXPOSURE_AND_SAFETY_ONLY",
            "source_config": "DCC_simulation.sumo.cfg",
            "sumo_version": version,
            "seed": SEED,
            "simulation_start_seconds": BEGIN,
            "simulation_end_seconds": END,
            "step_seconds": STEP,
            "completed_steps": completed_steps,
            "source_plan": plan,
            "traffic_light_program_ids": programs,
            "traffic_light_phase_states_by_index": phase_states,
            "total_vehicle_departures": len(departed_ids),
            "total_vehicle_arrivals": len(arrived_ids),
            "departed_but_not_arrived_at_end": len(departed_ids - arrived_ids),
            "active_vehicle_count_at_end": active_at_end,
            "total_starting_teleport_events": sum(
                row["starting_teleport_events"] for row in minutes
            ),
            "total_ending_teleport_events": sum(
                row["ending_teleport_events"] for row in minutes
            ),
            "total_collision_vehicle_observations": sum(
                row["collision_vehicle_observations"] for row in minutes
            ),
            "total_emergency_stop_vehicle_observations": sum(
                row["emergency_stop_vehicle_observations"] for row in minutes
            ),
            "distinct_target_vehicle_ids_25200_28800": len(target_ids),
            "distinct_ordered_chain_vehicle_ids_25200_28800": len(ordered_target_ids),
            "observation_hour": observation,
            "error_log": error_log,
            "formal_t2_status": "UNCHANGED_NOT_RUN",
        }
        (output / "probe-summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return 0
    except Exception:
        retained_minutes = (completed_steps + STEPS_PER_MINUTE - 1) // STEPS_PER_MINUTE
        (output / "minute-aggregates-partial.json").write_text(
            json.dumps(minutes[:retained_minutes], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (output / "probe-failure.json").write_text(
            json.dumps({
                "status": "STOPPED_RETAINED",
                "completed_steps": completed_steps,
                "error": traceback.format_exc(),
                "formal_t2_status": "UNCHANGED_NOT_RUN",
            }, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        raise
    finally:
        if connection is not None:
            connection.close()
        os.chdir(original_cwd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-base-dir", required=True, type=Path)
    parser.add_argument("--sumo-bin", required=True, type=Path)
    parser.add_argument("--sumo-tools", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--server-execution-ack", required=True)
    return run_probe(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
