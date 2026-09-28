"""Server-only, no-event TAVF-Hamburg 0–1200 s traffic and safety diagnostic."""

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


END = 1200
STEP = 1.0  # The source configuration omits step-length: SUMO's default is 1 s.
SEED = "121294"
MAX_WALL_SECONDS = 1200
ACK = "RUN_HAMBURG_NOMINAL_20MIN_ON_SERVER_ONLY"
CHAIN = ("23489827#1", "252993342#0", "252993342#1", "142677530#1")
TLS = ("86", "1745")
NET = "network.net.xml.gz"
ROUTES = (
    "bus_route.rou.xml", "vType.xml", "PKW_automatic.rou.xml.gz",
    "LKW_automatic.rou.xml",
)
ADDITIONAL = "busStops.add.xml"


def _field(root: ET.Element, path: str) -> ET.Element:
    node = root.find(path)
    if node is None or node.get("value") is None:
        raise ValueError(f"missing source configuration field: {path}")
    return node


def _prepare(source: Path, output: Path) -> Path:
    source = source.resolve(strict=True)
    root = ET.parse(source / "run_simulation.sumocfg").getroot()
    values = {
        "./input/net-file": NET,
        "./input/additional-files": ADDITIONAL,
        "./time/begin": "000",
        "./time/end": str(END),
        "./report/no-warnings": "true",
        "./seed": SEED,
    }
    for path, expected in values.items():
        if _field(root, path).get("value") != expected:
            raise ValueError(f"source configuration changed: {path}")
    declared = tuple(x.strip() for x in _field(root, "./input/route-files").get("value", "").split(","))
    if declared != ROUTES or root.find("./time/step-length") is not None:
        raise ValueError("source route set or implicit one-second step changed")
    for name in (NET, ADDITIONAL, *ROUTES):
        if not (source / name).is_file():
            raise FileNotFoundError(source / name)
    _field(root, "./input/net-file").set("value", str(source / NET))
    _field(root, "./input/additional-files").set("value", str(source / ADDITIONAL))
    _field(root, "./input/route-files").set(
        "value", ",".join(str(source / name) for name in ROUTES)
    )
    _field(root, "./report/no-warnings").set("value", "false")
    _field(root, "./report/log").set("value", str(output / "sumo.log"))
    out = ET.SubElement(root, "output")
    ET.SubElement(out, "summary-output", value=str(output / "summary.xml"))
    ET.SubElement(out, "statistic-output", value=str(output / "statistics.xml"))
    config = output / "probe.sumocfg"
    ET.ElementTree(root).write(config, encoding="utf-8", xml_declaration=True)
    return config


def _minute(index: int) -> dict:
    return {
        "minute_start_seconds": index * 60,
        "departures": 0, "arrivals": 0, "ordered_chain_completions": 0,
        "teleport_start_vehicle_observations": 0,
        "collision_vehicle_observations": 0,
        "emergency_stop_vehicle_observations": 0,
        "edges": {edge: {"last_step_vehicle_seconds": 0.0,
                         "halted_vehicle_seconds": 0.0,
                         "maximum_halting_vehicles": 0} for edge in CHAIN},
        "signals": {tls: {} for tls in TLS},
    }


def _has_controlled_turn(conn, tls: str, before: str, after: str) -> bool:
    for group in conn.trafficlight.getControlledLinks(tls):
        for link in group:
            if (link[0].rsplit("_", 1)[0], link[1].rsplit("_", 1)[0]) == (before, after):
                return True
    return False


def _log_counts(path: Path) -> dict:
    if not path.is_file():
        raise RuntimeError("SUMO log is missing")
    counts = Counter()
    route_examples = []
    for line in path.open(encoding="utf-8", errors="replace"):
        warning = line.startswith("Warning:")
        error = line.startswith("Error:")
        if not (warning or error):
            continue
        lower = line.lower()
        counts["warnings"] += warning
        counts["errors"] += error
        counts["emergency_braking"] += "emergency braking" in lower
        counts["no_connection"] += "no connection" in lower
        if any(term in lower for term in ("route", "no connection", "depart")):
            counts["route_or_departure_issues"] += 1
            if len(route_examples) < 10:
                route_examples.append(line.strip())
    return {**{key: counts[key] for key in (
        "warnings", "errors", "emergency_braking", "no_connection",
        "route_or_departure_issues",
    )}, "route_or_departure_examples": route_examples}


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
        raise ValueError("Hamburg traffic diagnostic is server-only")
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    minutes = [_minute(i) for i in range(END // 60)]
    phase_events, previous_phases = [], {}
    candidates, ordered, first_edge_ids = {}, set(), set()
    departures, arrivals = set(), set()
    dropped_on_route_change = 0
    completed = 0
    conn = None
    old_cwd = Path.cwd()
    started = time.monotonic()
    try:
        config = _prepare(args.source_dir, output)
        binary = args.sumo_bin.resolve(strict=True)
        version = subprocess.run(
            [str(binary), "--version"], check=True, capture_output=True, text=True
        ).stdout.splitlines()[0]
        sys.path.insert(0, str(args.sumo_tools.resolve(strict=True)))
        import traci  # type: ignore[import-not-found]

        os.chdir(output)
        traci.start(
            [str(binary), "-c", str(config), "--error-log", str(output / "sumo.error.log")],
            label="HAMBURG_NOMINAL_20MIN", stdout=subprocess.DEVNULL,
        )
        conn = traci.getConnection("HAMBURG_NOMINAL_20MIN")
        if abs(conn.simulation.getDeltaT() - STEP) > 1e-9:
            raise RuntimeError("SUMO step length differs from the source default")
        for tls, before, after in (
            (TLS[0], CHAIN[0], CHAIN[1]), (TLS[1], CHAIN[2], CHAIN[3])
        ):
            if not _has_controlled_turn(conn, tls, before, after):
                raise RuntimeError(f"directed turn is not controlled by TLS {tls}")
        programs = {tls: conn.trafficlight.getProgram(tls) for tls in TLS}

        for step in range(END):
            conn.simulationStep()
            completed = step + 1
            row = minutes[step // 60]
            sim = conn.simulation
            departed = set(sim.getDepartedIDList())
            arrived = set(sim.getArrivedIDList())
            teleported = set(sim.getStartingTeleportIDList())
            colliding = set(sim.getCollidingVehiclesIDList())
            emergency = set(sim.getEmergencyStoppingVehiclesIDList())
            departures.update(departed)
            arrivals.update(arrived)
            row["departures"] += len(departed)
            row["arrivals"] += len(arrived)
            row["teleport_start_vehicle_observations"] += len(teleported)
            row["collision_vehicle_observations"] += len(colliding)
            row["emergency_stop_vehicle_observations"] += len(emergency)
            for edge in CHAIN:
                measure = row["edges"][edge]
                measure["last_step_vehicle_seconds"] += conn.edge.getLastStepVehicleNumber(edge) * STEP
                halted = conn.edge.getLastStepHaltingNumber(edge)
                measure["halted_vehicle_seconds"] += halted * STEP
                measure["maximum_halting_vehicles"] = max(
                    measure["maximum_halting_vehicles"], halted
                )
            for tls in TLS:
                phase = (conn.trafficlight.getProgram(tls), conn.trafficlight.getPhase(tls),
                         conn.trafficlight.getRedYellowGreenState(tls))
                key = f"{phase[0]}:{phase[1]}:{phase[2]}"
                row["signals"][tls][key] = row["signals"][tls].get(key, 0) + STEP
                if previous_phases.get(tls) != phase:
                    phase_events.append({"time_seconds": sim.getTime(), "tls": tls,
                                         "program": phase[0], "phase_index": phase[1],
                                         "state": phase[2]})
                    previous_phases[tls] = phase

            active = set(conn.vehicle.getIDList())
            for vehicle in set(conn.edge.getLastStepVehicleIDs(CHAIN[0])) - first_edge_ids:
                first_edge_ids.add(vehicle)
                route = tuple(conn.vehicle.getRoute(vehicle))
                index = conn.vehicle.getRouteIndex(vehicle)
                if tuple(route[index:index + len(CHAIN)]) == CHAIN:
                    candidates[vehicle] = (route, index, index)
            for vehicle in teleported | colliding:
                candidates.pop(vehicle, None)
            for vehicle in arrived:
                state = candidates.pop(vehicle, None)
                if state is not None:
                    route, start_index, last_index = state
                    if last_index >= start_index + 2 and len(route) == start_index + 4:
                        ordered.add(vehicle)
                        row["ordered_chain_completions"] += 1
            for vehicle, (route, start_index, last_index) in list(candidates.items()):
                if vehicle not in active:
                    candidates.pop(vehicle)
                    continue
                current_route = tuple(conn.vehicle.getRoute(vehicle))
                index = conn.vehicle.getRouteIndex(vehicle)
                if current_route != route or index < last_index:
                    candidates.pop(vehicle)
                    dropped_on_route_change += 1
                elif index >= start_index + 3:
                    candidates.pop(vehicle)
                    ordered.add(vehicle)
                    row["ordered_chain_completions"] += 1
                else:
                    candidates[vehicle] = (route, start_index, index)
            if completed % 60 == 0:
                if time.monotonic() - started > MAX_WALL_SECONDS:
                    raise TimeoutError("Hamburg 20-minute probe exceeded wall-clock cap")
                print(f"completed_minute={completed // 60}", flush=True)

        terminal = float(conn.simulation.getTime())
        active_at_end = len(conn.vehicle.getIDList())
        min_expected_at_end = conn.simulation.getMinExpectedNumber()
        conn.close()
        conn = None
        if abs(terminal - END) > 1e-6:
            raise RuntimeError(f"unexpected terminal time: {terminal}")
        statistics = _statistics(output / "statistics.xml")
        summary = {
            "status": "DEVELOPMENT_SHORT_WINDOW_COMPLETED_REVIEW_REQUIRED",
            "source_config": "run_simulation.sumocfg", "sumo_version": version,
            "seed_from_source_config": int(SEED), "simulation_seconds": [0, terminal],
            "step_seconds": STEP, "completed_steps": completed,
            "full_source_route_files": ROUTES, "additional_file": ADDITIONAL,
            "chain": CHAIN, "tls": TLS, "signal_programs": programs,
            "departures": len(departures), "arrivals": len(arrivals),
            "departed_not_arrived_at_end": len(departures - arrivals),
            "active_vehicles_at_end": active_at_end,
            "minimum_expected_number_at_end": min_expected_at_end,
            "first_edge_vehicle_count": len(first_edge_ids),
            "actual_ordered_chain_vehicle_count": len(ordered),
            "chain_candidates_dropped_on_route_change": dropped_on_route_change,
            "teleport_start_vehicle_observations": sum(
                x["teleport_start_vehicle_observations"] for x in minutes
            ),
            "collision_vehicle_observations": sum(
                x["collision_vehicle_observations"] for x in minutes
            ),
            "emergency_stop_vehicle_observations": sum(
                x["emergency_stop_vehicle_observations"] for x in minutes
            ),
            "sumo_statistics": statistics,
            "warning_error_log": _log_counts(output / "sumo.log"),
            "formal_t2_status": "UNCHANGED_NOT_RUN",
        }
        (output / "probe-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        (output / "minute-aggregates.json").write_text(json.dumps(minutes, indent=2), encoding="utf-8")
        (output / "signal-phase-events.json").write_text(
            json.dumps(phase_events, indent=2), encoding="utf-8"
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
