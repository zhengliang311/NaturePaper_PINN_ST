"""Server-only LuST original-demand, no-event exposure and safety probe."""

from __future__ import annotations

import argparse
from collections import Counter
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


END = 32_400
OBSERVE_START = 28_800
STEP = 1
SEED = 42
MAX_WALL_SECONDS = 7_200
SERVER_ACK = "RUN_T2_LUST_ORIGINAL_NOMINAL_BASELINE_ON_SERVER_ONLY"
CHAIN = ("--30542#1", "--30872#11", "--30872#10")
TLS_IDS = ("-19544", "-4948")
DIVERSION_EDGES = ("--30542#0", "--31272#7", "-31272#8")
TRACKED_EDGES = CHAIN + DIVERSION_EDGES
ROUTE_FILES = tuple(f"DUERoutes/local.actuated.{i}.rou.xml" for i in range(3))
SOURCE_FILES = (
    "due.actuated.sumocfg", "lust.net.xml", "buslines.rou.xml",
    *ROUTE_FILES, "transit.rou.xml", "vtypes.add.xml",
    "busstops.add.xml", "e1detectors.add.xml", "lust.poly.xml",
)
EXPECTED_ADDITIONAL = "vtypes.add.xml,busstops.add.xml,e1detectors.add.xml,lust.poly.xml"
EXPECTED_ROUTES = "buslines.rou.xml," + ",".join(ROUTE_FILES) + ",transit.rou.xml"


def _check_source(source: Path) -> dict[str, int]:
    config = ET.parse(source / SOURCE_FILES[0]).getroot()
    net = config.find("./input/net-file")
    routes = config.find("./input/route-files")
    additional = config.find("./input/additional-files")
    step = config.find("./time/step-length")
    begin = config.find("./time/begin")
    processing = config.find("./processing")
    if (
        net is None or net.get("value") != "lust.net.xml"
        or routes is None or routes.get("value") != EXPECTED_ROUTES
        or additional is None or additional.get("value") != EXPECTED_ADDITIONAL
        or step is None or step.get("value") != "1"
        or begin is None or begin.get("value") != "0"
        or config.find("./time/end") is not None
        or processing is None
        or processing.find("ignore-junction-blocker").get("value") != "20"
        or processing.find("time-to-teleport").get("value") != "600"
        or processing.find("max-depart-delay").get("value") != "600"
        or processing.find("ignore-route-errors") is not None
        or config.find("./report/no-warnings") is not None
    ):
        raise ValueError("source is not the original LuST DUE actuated configuration")
    for name in SOURCE_FILES:
        if not (source / name).is_file():
            raise ValueError(f"original LuST source input missing: {name}")

    network = ET.parse(source / "lust.net.xml").getroot()
    edges = {edge.get("id"): edge for edge in network.findall("edge")}
    for edge_id in CHAIN:
        edge = edges.get(edge_id)
        if edge is None or len(edge.findall("lane")) != 2:
            raise ValueError(f"LuST chain edge or lane count changed: {edge_id}")
    logic = {tls.get("id"): tls.get("type") for tls in network.findall("tlLogic")}
    junctions = {j.get("id"): j.get("type") for j in network.findall("junction")}
    connections = {
        (c.get("from"), c.get("to"), c.get("tl"))
        for c in network.findall("connection")
    }
    if any(logic.get(tls) != "actuated" or junctions.get(tls) != "traffic_light" for tls in TLS_IDS):
        raise ValueError("LuST chain is not controlled by two actuated signals")
    if any((CHAIN[i], CHAIN[i + 1], TLS_IDS[i]) not in connections for i in range(2)):
        raise ValueError("LuST ordered chain no longer crosses the selected signals")

    counts: Counter[str] = Counter()
    for name in ROUTE_FILES:
        for _, vehicle in ET.iterparse(source / name, events=("end",)):
            if vehicle.tag != "vehicle":
                continue
            counts["scheduled_local_vehicles"] += 1
            route = vehicle.find("route")
            if route is not None:
                path = route.get("edges", "").split()
                if any(tuple(path[i:i + 3]) == CHAIN for i in range(len(path) - 2)):
                    counts["scheduled_chain_vehicles_total"] += 1
                    depart = float(vehicle.get("depart", "-1"))
                    if OBSERVE_START <= depart < END:
                        counts["scheduled_chain_departures_28800_32400"] += 1
            vehicle.clear()
    if (
        counts["scheduled_local_vehicles"] != 215_526
        or counts["scheduled_chain_vehicles_total"] != 3_000
        or counts["scheduled_chain_departures_28800_32400"] != 668
    ):
        raise ValueError("LuST original-demand chain exposure differs from the source screen")
    return dict(counts)


def _stage_source(source: Path, output: Path) -> tuple[Path, dict[str, int]]:
    source = source.resolve(strict=True)
    output = output.resolve()
    if output == source or source in output.parents:
        raise ValueError("output must be outside the original LuST source")
    plan = _check_source(source)
    output.mkdir(parents=True, exist_ok=False)
    for name in SOURCE_FILES:
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, destination)
    return output / SOURCE_FILES[0], plan


def _minute(start: int) -> dict[str, Any]:
    return {
        "minute_start_seconds": start, "steps": 0, "departures": 0, "arrivals": 0,
        "teleport_starts": 0, "teleport_ends": 0, "collision_observations": 0,
        "emergency_stop_observations": 0, "ordered_chain_target_entries": 0,
        "edges": {edge: {"entries": 0, "halted_vehicle_seconds": 0,
                         "maximum_halting_vehicles": 0} for edge in CHAIN},
        "signals": {tls: {} for tls in TLS_IDS},
    }


def _sample(connection: Any, minute: dict[str, Any], prior: dict[str, set[str]],
            progress: dict[str, int]) -> tuple[set[str], set[str]]:
    minute["steps"] += 1
    sim = connection.simulation
    departed, arrived = set(sim.getDepartedIDList()), set(sim.getArrivedIDList())
    teleport_starts = set(sim.getStartingTeleportIDList())
    teleport_ends = set(sim.getEndingTeleportIDList())
    minute["departures"] += len(departed)
    minute["arrivals"] += len(arrived)
    minute["teleport_starts"] += len(teleport_starts)
    minute["teleport_ends"] += len(teleport_ends)
    minute["collision_observations"] += len(sim.getCollidingVehiclesIDList())
    minute["emergency_stop_observations"] += len(sim.getEmergencyStoppingVehiclesIDList())
    entered: dict[str, set[str]] = {}
    for edge in TRACKED_EDGES:
        current = set(connection.edge.getLastStepVehicleIDs(edge))
        entered[edge] = current - prior[edge]
        prior[edge] = current
        if edge in CHAIN:
            row = minute["edges"][edge]
            row["entries"] += len(entered[edge])
            halted = sum(
                connection.lane.getLastStepHaltingNumber(f"{edge}_{lane}")
                for lane in (0, 1)
            )
            row["halted_vehicle_seconds"] += halted * STEP
            row["maximum_halting_vehicles"] = max(row["maximum_halting_vehicles"], halted)
    for tls in TLS_IDS:
        phase = str(connection.trafficlight.getPhase(tls))
        phases = minute["signals"][tls]
        phases[phase] = phases.get(phase, 0) + STEP
    for vehicle_id in arrived | teleport_starts | teleport_ends | set().union(
        *(entered[edge] for edge in DIVERSION_EDGES)
    ):
        progress.pop(vehicle_id, None)
    ordered = {v for v in entered[CHAIN[2]] if progress.get(v) == 2}
    for vehicle_id in entered[CHAIN[2]]:
        progress.pop(vehicle_id, None)
    for vehicle_id in entered[CHAIN[1]]:
        if progress.get(vehicle_id) == 1:
            progress[vehicle_id] = 2
    for vehicle_id in entered[CHAIN[0]]:
        progress[vehicle_id] = 1
    minute["ordered_chain_target_entries"] += len(ordered)
    return entered[CHAIN[2]], ordered


def _window(minutes: list[dict[str, Any]]) -> dict[str, Any]:
    rows = minutes[OBSERVE_START // 60:END // 60]
    return {
        "window_seconds": [OBSERVE_START, END],
        "departures": sum(row["departures"] for row in rows),
        "arrivals": sum(row["arrivals"] for row in rows),
        "teleport_starts": sum(row["teleport_starts"] for row in rows),
        "collision_observations": sum(row["collision_observations"] for row in rows),
        "emergency_stop_observations": sum(row["emergency_stop_observations"] for row in rows),
        "ordered_chain_target_entries": sum(row["ordered_chain_target_entries"] for row in rows),
        "edges": {
            edge: {
                "entries": sum(row["edges"][edge]["entries"] for row in rows),
                "halted_vehicle_seconds": sum(row["edges"][edge]["halted_vehicle_seconds"] for row in rows),
                "maximum_halting_vehicles": max(row["edges"][edge]["maximum_halting_vehicles"] for row in rows),
            } for edge in CHAIN
        },
        "signals": {
            tls: dict(Counter({
                phase: sum(row["signals"][tls].get(phase, 0) for row in rows)
                for phase in {phase for row in rows for phase in row["signals"][tls]}
            })) for tls in TLS_IDS
        },
    }


def _log_counts(path: Path) -> dict[str, int]:
    result = {"warnings": 0, "errors": 0, "no_connection_lines": 0,
              "emergency_braking_lines": 0}
    if not path.is_file():
        raise RuntimeError("SUMO safety/error log was not produced")
    for line in path.open(encoding="utf-8", errors="replace"):
        result["warnings"] += line.startswith("Warning:")
        result["errors"] += line.startswith("Error:")
        result["no_connection_lines"] += "no connection" in line.lower()
        result["emergency_braking_lines"] += "performs emergency braking" in line.lower()
    return result


def _baseline_status(safety: int, error_log: dict[str, int], ordered_entries: int) -> str:
    if safety:
        return "DEVELOPMENT_BASELINE_SAFETY_EVENT_RETAINED"
    if error_log["no_connection_lines"]:
        return "DEVELOPMENT_BASELINE_NO_CONNECTION_RETAINED"
    if error_log["emergency_braking_lines"]:
        return "DEVELOPMENT_BASELINE_EMERGENCY_BRAKING_WARNING_RETAINED"
    if not ordered_entries:
        return "DEVELOPMENT_BASELINE_NO_ORDERED_EXPOSURE_RETAINED"
    return "DEVELOPMENT_BASELINE_COMPLETED"


def _command(binary: Path, config: Path) -> list[str]:
    return [str(binary), "-c", str(config), "--begin", "0", "--end", str(END),
            "--step-length", str(STEP), "--seed", str(SEED), "--no-step-log", "true",
            "--error-log", "sumo.error.log"]


def run_probe(args: argparse.Namespace) -> int:
    if os.name != "posix" or args.server_execution_ack != SERVER_ACK:
        raise ValueError("LuST traffic simulation is server-only")
    output = args.output_dir.resolve()
    config, planned = _stage_source(args.source_dir, output)
    minutes = [_minute(i * 60) for i in range(END // 60)]
    prior = {edge: set() for edge in TRACKED_EDGES}
    progress: dict[str, int] = {}
    target_ids: set[str] = set()
    ordered_ids: set[str] = set()
    completed = 0
    connection = None
    original_cwd = Path.cwd()
    started = time.monotonic()
    try:
        binary = args.sumo_bin.resolve(strict=True)
        version = subprocess.run([str(binary), "--version"], check=True,
                                 capture_output=True, text=True).stdout.splitlines()[0]
        if not version.endswith("1.18.0"):
            raise RuntimeError("LuST pilot requires the selected SUMO 1.18.0 binary")
        sys.path.insert(0, str(args.sumo_tools.resolve(strict=True)))
        import traci  # type: ignore[import-not-found]

        os.chdir(output)
        traci.start(_command(binary, config), label="LUST_NOMINAL", stdout=subprocess.DEVNULL)
        connection = traci.getConnection("LUST_NOMINAL")
        if abs(connection.simulation.getTime()) > 1e-6:
            raise RuntimeError("LuST pilot did not start at 0 s")
        programs = {tls: connection.trafficlight.getProgram(tls) for tls in TLS_IDS}
        for step in range(END // STEP):
            connection.simulationStep()
            completed = step + 1
            target, ordered = _sample(connection, minutes[step // 60], prior, progress)
            if OBSERVE_START <= step * STEP < END:
                target_ids.update(target)
                ordered_ids.update(ordered)
            if completed % 60 == 0:
                if time.monotonic() - started > MAX_WALL_SECONDS:
                    raise TimeoutError("LuST pilot exceeded its 7200 s wall-clock cap")
                print(f"completed_minute={completed // 60}", flush=True)
        if abs(connection.simulation.getTime() - END) > 1e-6:
            raise RuntimeError("LuST pilot did not finish at 32400 s")
        active_at_end = len(connection.vehicle.getIDList())
        connection.close()
        connection = None
        error_log = _log_counts(output / "sumo.error.log")
        if error_log["errors"]:
            raise RuntimeError("LuST nominal pilot completed with SUMO Error lines")
        observation = _window(minutes)
        safety = sum(row["collision_observations"] + row["emergency_stop_observations"]
                     for row in minutes)
        status = _baseline_status(safety, error_log, len(ordered_ids))
        summary = {
            "status": status, "evidence_role": "DEVELOPMENT_NO_EVENT_ONLY",
            "source_config": SOURCE_FILES[0], "sumo_version": version, "seed": SEED,
            "simulation_seconds": [0, END], "step_seconds": STEP,
            "completed_steps": completed, "source_plan": planned,
            "signal_program_ids": programs, "active_vehicles_at_end": active_at_end,
            "target_distinct_vehicle_ids_28800_32400": len(target_ids),
            "ordered_chain_distinct_vehicle_ids_28800_32400": len(ordered_ids),
            "total_teleport_starts": sum(row["teleport_starts"] for row in minutes),
            "total_collision_observations": sum(row["collision_observations"] for row in minutes),
            "total_emergency_stop_observations": sum(row["emergency_stop_observations"] for row in minutes),
            "observation_hour": observation, "error_log": error_log,
            "formal_t2_status": "UNCHANGED_NOT_RUN",
        }
        (output / "minute-aggregates.json").write_text(json.dumps(minutes, indent=2), encoding="utf-8")
        (output / "probe-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return 0
    except Exception:
        (output / "minute-aggregates-partial.json").write_text(
            json.dumps(minutes[:(completed + 59) // 60], indent=2), encoding="utf-8"
        )
        (output / "probe-failure.json").write_text(json.dumps({
            "status": "STOPPED_RETAINED", "completed_steps": completed,
            "error": traceback.format_exc(), "formal_t2_status": "UNCHANGED_NOT_RUN",
        }, indent=2), encoding="utf-8")
        raise
    finally:
        if connection is not None:
            connection.close()
        os.chdir(original_cwd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--sumo-bin", required=True, type=Path)
    parser.add_argument("--sumo-tools", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--server-execution-ack", required=True)
    return run_probe(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
