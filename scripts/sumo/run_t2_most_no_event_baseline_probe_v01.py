"""Server-only MoST no-event exposure probe; no cascade endpoint is adjudicated."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
from typing import Any
import xml.etree.ElementTree as ET


BEGIN = 14_400
END = 28_800
STEP = 0.25
STEPS_PER_MINUTE = 240
MAX_STEPS = 57_600
DISCOVERY_START = 21_600
DISCOVERY_END = 25_200
MAX_WALL_SECONDS = 7_200
SERVER_ACK = "RUN_MOST_NO_EVENT_BASELINE_ON_SERVER_ONLY"
EDGE_LANES = {
    "153338": ("153338_0", "153338_1"),
    "153641": ("153641_1", "153641_2"),
    "152330#0": ("152330#0_1", "152330#0_2"),
}
TLS_IDS = ("146640", "137525")


def _stage_scenario(source: Path, output: Path) -> Path:
    """Copy source inputs and change output placement only, never source behavior."""
    source = source.resolve(strict=True)
    output = output.resolve()
    if output == source or source in output.parents:
        raise ValueError("output must not be inside the scenario source")
    config = source / "most.sumocfg"
    tree = ET.parse(config)
    output_node = tree.getroot().find("output")
    if output_node is not None:
        prefix = output_node.find("output-prefix")
        if prefix is not None:
            output_node.remove(prefix)
    output.mkdir(parents=True, exist_ok=False)
    shutil.copy2(config, output / "most.original.sumocfg")
    shutil.copytree(source / "in", output / "in")
    derived = output / "probe.sumocfg"
    tree.write(derived, encoding="utf-8", xml_declaration=True)
    return derived


def _triggered_vehicle_classes(route_file: Path) -> dict[str, str]:
    """Identify actual triggered-vehicle starts without equating person plans to starts."""
    classes: dict[str, str] = {}
    for _, element in ET.iterparse(route_file, events=("end",)):
        if element.tag == "vehicle":
            if element.get("depart") == "triggered":
                classes[element.attrib["id"]] = element.get("type", "UNKNOWN")
            element.clear()
        elif element.tag == "person":
            element.clear()
    return classes


def _new_minute(start: int) -> dict[str, Any]:
    return {
        "minute_start_seconds": start,
        "sampled_steps": 0,
        "vehicle_departures": 0,
        "person_triggered_vehicle_departures": 0,
        "person_triggered_passenger_departures": 0,
        "vehicle_arrivals": 0,
        "starting_teleport_events": 0,
        "ending_teleport_events": 0,
        "collision_vehicle_observations": 0,
        "emergency_stop_vehicle_observations": 0,
        "edges": {
            edge: {
                "actual_edge_entries": 0,
                "halted_vehicle_seconds": 0.0,
                "maximum_halting_vehicles": 0,
                "vehicle_lane_occupancy_percent_step_sum": 0.0,
            }
            for edge in EDGE_LANES
        },
        "signals": {tls: {"phase_seconds_by_index": {}} for tls in TLS_IDS},
    }


def _sample_step(
    connection: Any,
    minute: dict[str, Any],
    prior_edge_ids: dict[str, set[str]],
    triggered_classes: dict[str, str],
    phase_states: dict[str, dict[str, str]],
) -> tuple[list[str], list[str]]:
    minute["sampled_steps"] += 1
    departed = connection.simulation.getDepartedIDList()
    minute["vehicle_departures"] += len(departed)
    for vehicle_id in departed:
        if vehicle_id in triggered_classes:
            minute["person_triggered_vehicle_departures"] += 1
            if triggered_classes[vehicle_id] == "passenger":
                minute["person_triggered_passenger_departures"] += 1
    arrived = connection.simulation.getArrivedIDList()
    minute["vehicle_arrivals"] += len(arrived)
    minute["starting_teleport_events"] += len(connection.simulation.getStartingTeleportIDList())
    minute["ending_teleport_events"] += len(connection.simulation.getEndingTeleportIDList())
    minute["collision_vehicle_observations"] += len(
        connection.simulation.getCollidingVehiclesIDList()
    )
    minute["emergency_stop_vehicle_observations"] += len(
        connection.simulation.getEmergencyStoppingVehiclesIDList()
    )
    for edge, lanes in EDGE_LANES.items():
        current = set(connection.edge.getLastStepVehicleIDs(edge))
        row = minute["edges"][edge]
        row["actual_edge_entries"] += len(current - prior_edge_ids[edge])
        prior_edge_ids[edge] = current
        halting = sum(connection.lane.getLastStepHaltingNumber(lane) for lane in lanes)
        occupancy = sum(connection.lane.getLastStepOccupancy(lane) for lane in lanes) / len(lanes)
        row["halted_vehicle_seconds"] += halting * STEP
        row["maximum_halting_vehicles"] = max(row["maximum_halting_vehicles"], halting)
        row["vehicle_lane_occupancy_percent_step_sum"] += occupancy
    for tls in TLS_IDS:
        index = str(connection.trafficlight.getPhase(tls))
        phases = minute["signals"][tls]["phase_seconds_by_index"]
        phases[index] = phases.get(index, 0.0) + STEP
        if index not in phase_states[tls]:
            phase_states[tls][index] = connection.trafficlight.getRedYellowGreenState(tls)
    return departed, arrived


def _summarize(minutes: list[dict[str, Any]]) -> dict[str, Any]:
    exposed = [
        row for row in minutes
        if DISCOVERY_START <= row["minute_start_seconds"] < DISCOVERY_END
    ]
    summary: dict[str, Any] = {
        "window_seconds": [DISCOVERY_START, DISCOVERY_END],
        "sampled_minutes": len(exposed),
        "vehicle_departures": sum(row["vehicle_departures"] for row in exposed),
        "person_triggered_vehicle_departures": sum(
            row["person_triggered_vehicle_departures"] for row in exposed
        ),
        "person_triggered_passenger_departures": sum(
            row["person_triggered_passenger_departures"] for row in exposed
        ),
        "vehicle_arrivals": sum(row["vehicle_arrivals"] for row in exposed),
        "starting_teleport_events": sum(
            row["starting_teleport_events"] for row in exposed
        ),
        "ending_teleport_events": sum(row["ending_teleport_events"] for row in exposed),
        "edges": {},
        "signals": {},
    }
    for edge in EDGE_LANES:
        rows = [minute["edges"][edge] for minute in exposed]
        summary["edges"][edge] = {
            "actual_edge_entries": sum(row["actual_edge_entries"] for row in rows),
            "halted_vehicle_seconds": sum(row["halted_vehicle_seconds"] for row in rows),
            "maximum_halting_vehicles": max(
                (row["maximum_halting_vehicles"] for row in rows), default=0
            ),
            "mean_vehicle_lane_occupancy_percent": (
                sum(row["vehicle_lane_occupancy_percent_step_sum"] for row in rows)
                / sum(minute["sampled_steps"] for minute in exposed)
                if exposed else None
            ),
        }
    for tls in TLS_IDS:
        phases: dict[str, float] = {}
        for minute in exposed:
            for index, seconds in minute["signals"][tls]["phase_seconds_by_index"].items():
                phases[index] = phases.get(index, 0.0) + seconds
        summary["signals"][tls] = {"phase_seconds_by_index": phases}
    return summary


def _command(binary: Path, config: Path) -> list[str]:
    return [
        str(binary), "-c", str(config),
        "--begin", str(BEGIN), "--end", str(END),
        "--step-length", str(STEP),
        "--no-step-log", "true", "--error-log", "sumo.error.log",
    ]


def run_probe(arguments: argparse.Namespace) -> int:
    if arguments.server_execution_ack != SERVER_ACK or os.name != "posix":
        raise ValueError("MoST traffic simulation is server-only")
    output = arguments.output_dir.resolve()
    config = _stage_scenario(arguments.scenario_dir, output)
    triggered_classes = _triggered_vehicle_classes(
        output / "in/route/most.pedestrian.rou.xml"
    )
    minutes = [_new_minute(BEGIN + 60 * index) for index in range((END - BEGIN) // 60)]
    prior_edge_ids = {edge: set() for edge in EDGE_LANES}
    phase_states: dict[str, dict[str, str]] = {tls: {} for tls in TLS_IDS}
    departed_ids: set[str] = set()
    arrived_ids: set[str] = set()
    started = time.monotonic()
    original_cwd = Path.cwd()
    connection = None
    completed_steps = 0
    try:
        sumo_tools = arguments.sumo_tools.resolve(strict=True)
        sys.path.insert(0, str(sumo_tools))
        import traci  # type: ignore[import-not-found]

        binary = arguments.sumo_bin.resolve(strict=True)
        version = subprocess.run(
            [str(binary), "--version"], check=True, capture_output=True, text=True
        ).stdout.splitlines()[0]
        os.chdir(output)
        traci.start(_command(binary, config), label="MOST_NO_EVENT", stdout=subprocess.DEVNULL)
        connection = traci.getConnection("MOST_NO_EVENT")
        if abs(float(connection.simulation.getTime()) - BEGIN) > 1e-6:
            raise RuntimeError("MoST baseline did not start at 14400 s")
        program_ids = {tls: connection.trafficlight.getProgram(tls) for tls in TLS_IDS}
        for step in range(MAX_STEPS):
            connection.simulationStep()
            completed_steps = step + 1
            minute = minutes[step // STEPS_PER_MINUTE]
            departed, arrived = _sample_step(
                connection, minute, prior_edge_ids, triggered_classes, phase_states
            )
            departed_ids.update(departed)
            arrived_ids.update(arrived)
            if completed_steps % STEPS_PER_MINUTE == 0:
                if time.monotonic() - started > MAX_WALL_SECONDS:
                    raise TimeoutError("MoST baseline exceeded the 7200 s wall-clock cap")
                print(f"completed_minute={completed_steps // STEPS_PER_MINUTE}", flush=True)
        terminal_time = float(connection.simulation.getTime())
        if abs(terminal_time - END) > 1e-6:
            raise RuntimeError("MoST baseline did not end at 28800 s")
        active_at_end = len(connection.vehicle.getIDList())
        connection.close()
        connection = None
        error_log = output / "sumo.error.log"
        error_lines = (
            sum(1 for _ in error_log.open(encoding="utf-8", errors="replace"))
            if error_log.exists() else None
        )
        discovery_summary = _summarize(minutes)
        total_teleport_starts = sum(row["starting_teleport_events"] for row in minutes)
        total_teleport_ends = sum(row["ending_teleport_events"] for row in minutes)
        for minute in minutes:
            for edge in EDGE_LANES:
                row = minute["edges"][edge]
                row["mean_vehicle_lane_occupancy_percent"] = (
                    row.pop("vehicle_lane_occupancy_percent_step_sum")
                    / minute["sampled_steps"]
                )
        (output / "minute-aggregates.json").write_text(
            json.dumps(minutes, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        summary = {
            "status": "DEVELOPMENT_NO_EVENT_BASELINE_COMPLETED",
            "evidence_role": "EXPLORATORY_EXPOSURE_AND_QUEUE_TELEMETRY_ONLY",
            "sumo_version": version,
            "original_config": "most.original.sumocfg",
            "derived_config": "probe.sumocfg",
            "simulation_start_seconds": BEGIN,
            "simulation_end_seconds": terminal_time,
            "completed_steps": completed_steps,
            "step_seconds": STEP,
            "traffic_light_program_ids": program_ids,
            "traffic_light_phase_states_by_index": phase_states,
            "total_vehicle_departures": len(departed_ids),
            "total_vehicle_arrivals": len(arrived_ids),
            "total_person_triggered_vehicle_departures": sum(
                row["person_triggered_vehicle_departures"] for row in minutes
            ),
            "total_person_triggered_passenger_departures": sum(
                row["person_triggered_passenger_departures"] for row in minutes
            ),
            "departed_but_not_arrived_at_end": len(departed_ids - arrived_ids),
            "active_vehicle_count_at_end": active_at_end,
            "total_starting_teleport_events": total_teleport_starts,
            "total_ending_teleport_events": total_teleport_ends,
            "total_collision_vehicle_observations": sum(
                row["collision_vehicle_observations"] for row in minutes
            ),
            "total_emergency_stop_vehicle_observations": sum(
                row["emergency_stop_vehicle_observations"] for row in minutes
            ),
            "error_log_line_count": error_lines,
            "discovery_hour": discovery_summary,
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
    parser.add_argument("--scenario-dir", required=True, type=Path)
    parser.add_argument("--sumo-bin", required=True, type=Path)
    parser.add_argument("--sumo-tools", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--server-execution-ack", required=True)
    return run_probe(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
