"""Server-only, no-event InTAS 0–1800 s traffic and safety diagnostic."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import xml.etree.ElementTree as ET


END = 1800
STEP = 0.1
STEPS = 18_000
SEED = 42
MAX_WALL_SECONDS = 1800
ACK = "RUN_INTAS_NOMINAL_30MIN_ON_SERVER_ONLY"
CHAIN = ("201956821#1.68", "201963537#1", "-164051413")
TLS = ("gneJ143", "gneJ207")
ROUTES = ("routes/ped.rou.xml", "routes/BusRoutes.flow.xml", "routes/InTAS_001.rou.xml")
ADDITIONAL = ("BusStations.add.xml", "InTAS_E1.add.xml", "buildings.poly.xml")


def _value(root: ET.Element, path: str) -> ET.Element:
    node = root.find(path)
    if node is None or node.get("value") is None:
        raise ValueError(f"missing source configuration field: {path}")
    return node


def _prepare(source: Path, output: Path) -> Path:
    source = source.resolve(strict=True)
    if output.exists():
        raise FileExistsError(f"output directory already exists: {output}")
    original = source / "InTAS_buildings.sumocfg"
    root = ET.parse(original).getroot()
    if (
        _value(root, "./input/net-file").get("value") != "ingolstadt.net.xml"
        or _value(root, "./time/begin").get("value") != "0"
        or _value(root, "./time/step-length").get("value") != "0.1"
        or _value(root, "./report/no-warnings").get("value") != "true"
    ):
        raise ValueError("source is not the screened InTAS configuration")
    declared_routes = _value(root, "./input/route-files").get("value", "").split(",")
    if declared_routes[:3] != list(ROUTES):
        raise ValueError("early InTAS route-file order changed")
    for name in ("ingolstadt.net.xml", *ROUTES, *ADDITIONAL):
        if not (source / name).is_file():
            raise FileNotFoundError(source / name)
    output.mkdir(parents=True)
    _value(root, "./input/net-file").set("value", str(source / "ingolstadt.net.xml"))
    _value(root, "./input/route-files").set(
        "value", ",".join(str(source / name) for name in ROUTES)
    )
    _value(root, "./input/additional-files").set(
        "value", ",".join(str(source / name) for name in ADDITIONAL)
    )
    _value(root, "./time/end").set("value", str(END))
    _value(root, "./report/no-warnings").set("value", "false")
    _value(root, "./report/log").set("value", str(output / "sumo.log"))
    for tag, name in (("summary-output", "summary.xml"), ("statistic-output", "statistics.xml")):
        _value(root, f"./output/{tag}").set("value", str(output / name))
    tripinfo = root.find("./output/tripinfo-output")
    if tripinfo is not None:
        root.find("./output").remove(tripinfo)
    derived = output / "probe.sumocfg"
    ET.ElementTree(root).write(derived, encoding="utf-8", xml_declaration=True)
    return derived


def _minute(index: int) -> dict:
    return {
        "minute_start_seconds": index * 60,
        "departures": 0, "arrivals": 0,
        "teleport_starts": 0, "collision_vehicle_observations": 0,
        "emergency_stop_vehicle_observations": 0,
        "ordered_chain_completions": 0,
        "edges": {edge: {"entries": 0, "halted_vehicle_seconds": 0.0,
                         "maximum_halting_vehicles": 0} for edge in CHAIN},
        "signals": {tls: {} for tls in TLS},
    }


def _sample(conn, row: dict, prior: dict, progress: dict, ordered: set,
            phase_states: dict) -> tuple[set, set]:
    sim = conn.simulation
    departed, arrived = set(sim.getDepartedIDList()), set(sim.getArrivedIDList())
    teleported = set(sim.getStartingTeleportIDList())
    row["departures"] += len(departed)
    row["arrivals"] += len(arrived)
    row["teleport_starts"] += len(teleported)
    colliding = set(sim.getCollidingVehiclesIDList())
    row["collision_vehicle_observations"] += len(colliding)
    row["emergency_stop_vehicle_observations"] += len(
        sim.getEmergencyStoppingVehiclesIDList()
    )
    entered = {}
    for edge in CHAIN:
        current = set(conn.edge.getLastStepVehicleIDs(edge))
        entered[edge] = current - prior[edge]
        prior[edge] = current
        measure = row["edges"][edge]
        measure["entries"] += len(entered[edge])
        halted = conn.edge.getLastStepHaltingNumber(edge)
        measure["halted_vehicle_seconds"] += halted * STEP
        measure["maximum_halting_vehicles"] = max(
            measure["maximum_halting_vehicles"], halted
        )
    for tls in TLS:
        phase = str(conn.trafficlight.getPhase(tls))
        phases = row["signals"][tls]
        phases[phase] = phases.get(phase, 0.0) + STEP
        phase_states[tls][phase] = conn.trafficlight.getRedYellowGreenState(tls)
    for vehicle in arrived | teleported | colliding:
        progress.pop(vehicle, None)
    for vehicle in entered[CHAIN[0]]:
        progress[vehicle] = 1
    for vehicle in entered[CHAIN[1]]:
        if progress.get(vehicle) == 1:
            progress[vehicle] = 2
    for vehicle in entered[CHAIN[2]]:
        if progress.get(vehicle) == 2:
            ordered.add(vehicle)
            row["ordered_chain_completions"] += 1
        progress.pop(vehicle, None)
    for vehicle, stage in list(progress.items()):
        road = conn.vehicle.getRoadID(vehicle)
        allowed = CHAIN[:stage]
        if road and not road.startswith(":") and road not in allowed:
            progress.pop(vehicle, None)
    return departed, arrived


def _log_counts(path: Path) -> dict:
    if not path.is_file():
        raise RuntimeError("SUMO warning/error log is missing")
    counts = Counter()
    for line in path.open(encoding="utf-8", errors="replace"):
        counts["warnings"] += line.startswith("Warning:")
        counts["errors"] += line.startswith("Error:")
        counts["no_connection"] += "no connection" in line.lower()
        counts["emergency_braking"] += "emergency braking" in line.lower()
    return {name: counts[name] for name in
            ("warnings", "errors", "no_connection", "emergency_braking")}


def _statistics(path: Path) -> dict:
    root = ET.parse(path).getroot()
    result = {
        tag: dict(root.find(tag).attrib) if root.find(tag) is not None else None
        for tag in ("vehicles", "teleports", "safety", "persons")
    }
    if any(result[tag] is None for tag in ("vehicles", "teleports", "safety")):
        raise RuntimeError("SUMO vehicle, teleport, or safety statistics are missing")
    return result


def run(args: argparse.Namespace) -> int:
    if os.name != "posix" or args.server_execution_ack != ACK:
        raise ValueError("InTAS traffic diagnostic is server-only")
    output = args.output_dir.resolve()
    config = _prepare(args.source_dir, output)
    minutes = [_minute(index) for index in range(END // 60)]
    prior = {edge: set() for edge in CHAIN}
    progress, ordered = {}, set()
    phase_states = {tls: {} for tls in TLS}
    departed_ids, arrived_ids = set(), set()
    completed = 0
    conn = None
    old_cwd = Path.cwd()
    started = time.monotonic()
    try:
        binary = args.sumo_bin.resolve(strict=True)
        version = subprocess.run([str(binary), "--version"], check=True,
                                 capture_output=True, text=True).stdout.splitlines()[0]
        if not version.endswith("1.18.0"):
            raise RuntimeError("pilot requires the selected SUMO 1.18.0 executable")
        sys.path.insert(0, str(args.sumo_tools.resolve(strict=True)))
        import traci  # type: ignore[import-not-found]

        os.chdir(output)
        traci.start([str(binary), "-c", str(config), "--seed", str(SEED),
                     "--no-step-log", "true", "--error-log", str(output / "sumo.error.log")],
                    label="INTAS_NOMINAL_30MIN", stdout=subprocess.DEVNULL)
        conn = traci.getConnection("INTAS_NOMINAL_30MIN")
        programs = {tls: conn.trafficlight.getProgram(tls) for tls in TLS}
        for step in range(STEPS):
            conn.simulationStep()
            completed = step + 1
            departed, arrived = _sample(conn, minutes[step // 600], prior,
                                        progress, ordered, phase_states)
            departed_ids.update(departed)
            arrived_ids.update(arrived)
            if completed % 600 == 0:
                if time.monotonic() - started > MAX_WALL_SECONDS:
                    raise TimeoutError("InTAS 30-minute probe exceeded wall-clock cap")
                print(f"completed_minute={completed // 600}", flush=True)
        terminal = float(conn.simulation.getTime())
        active = len(conn.vehicle.getIDList())
        conn.close()
        conn = None
        if abs(terminal - END) > 1e-6:
            raise RuntimeError(f"unexpected terminal time: {terminal}")
        log = _log_counts(output / "sumo.error.log")
        statistics = _statistics(output / "statistics.xml")
        summary = {
            "status": "DEVELOPMENT_SHORT_WINDOW_COMPLETED_REVIEW_REQUIRED",
            "source_config": "InTAS_buildings.sumocfg", "sumo_version": version,
            "seed": SEED, "simulation_seconds": [0, terminal],
            "step_seconds": STEP, "completed_steps": completed,
            "selected_route_files": ROUTES, "signal_programs": programs,
            "phase_states_by_index": phase_states,
            "departures": len(departed_ids), "arrivals": len(arrived_ids),
            "departed_not_arrived_at_end": len(departed_ids - arrived_ids),
            "active_vehicles_at_end": active,
            "actual_ordered_chain_vehicle_count": len(ordered),
            "teleport_start_observations": sum(x["teleport_starts"] for x in minutes),
            "collision_vehicle_observations": sum(
                x["collision_vehicle_observations"] for x in minutes
            ),
            "emergency_stop_vehicle_observations": sum(
                x["emergency_stop_vehicle_observations"] for x in minutes
            ),
            "sumo_statistics": statistics, "warning_error_log": log,
            "chain": CHAIN, "tls": TLS,
            "formal_t2_status": "UNCHANGED_NOT_RUN",
        }
        (output / "probe-summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        (output / "minute-aggregates.json").write_text(
            json.dumps(minutes, indent=2), encoding="utf-8"
        )
        return 0
    except Exception:
        (output / "probe-failure.json").write_text(json.dumps({
            "status": "STOPPED_RETAINED", "completed_steps": completed,
            "error": traceback.format_exc(), "formal_t2_status": "UNCHANGED_NOT_RUN",
        }, indent=2), encoding="utf-8")
        raise
    finally:
        if conn is not None:
            conn.close()
        os.chdir(old_cwd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--sumo-bin", required=True, type=Path)
    parser.add_argument("--sumo-tools", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--server-execution-ack", required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
