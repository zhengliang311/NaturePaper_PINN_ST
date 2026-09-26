"""Server-only five-step route-preserving speed-reduction microprobe."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.sumo import toy_assets  # noqa: E402
from cascade_pinn.sumo.tls_sv01_server_v05 import (  # noqa: E402
    selected_program_compiled_network_bytes,
    selected_program_tls_input_bytes,
)

CONFIG = ROOT / "configs/physics/t2_speed_reduction_route_microprobe_v01.json"
ACK = "RUN_T2_SPEED_REDUCTION_MICROPROBE_ON_SERVER_ONLY"
EDGES = ("u_w", "u_c", "u_e")
VEHICLE = "micro_UU_DIRECT_1501_5"
LANE = "u_c_1"


class MicroprobeError(RuntimeError):
    pass


def _write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _design() -> dict[str, Any]:
    design = json.loads(CONFIG.read_text(encoding="utf-8"))
    expected = {
        "design_id": "T2_SPEED_REDUCTION_ROUTE_MICROPROBE_V01",
        "evidence_role": "DEVELOPMENT_ONLY",
        "network_id": toy_assets.ASSET_SET_ID,
        "sumo_version": "1.25.0", "signal_program": "OFFSET_0",
        "route_edges": list(EDGES), "vehicle_id": VEHICLE,
        "vehicle_depart_seconds": 1501.5, "event_lane": LANE,
        "event_time_seconds": 1500,
        "baseline_max_speed_mps": 13.89, "event_max_speed_mps": 6.945,
        "begin_seconds": 1499.5, "end_seconds": 1502.0,
        "step_seconds": 0.5, "run_order": ["NO_EVENT", "EVENT"],
        "maximum_steps_per_run": 5,
    }
    if design != expected:
        raise MicroprobeError("microprobe design differs from the fixed scope")
    return design


def _version(binary: Path) -> str:
    result = subprocess.run([str(binary), "--version"], capture_output=True, text=True,
                            timeout=30, check=False)
    first = (result.stdout or result.stderr).splitlines()
    if result.returncode or not first or "1.25.0" not in first[0]:
        raise MicroprobeError(f"SUMO binary does not report 1.25.0: {first[:1]}")
    return first[0]


def _route_bytes() -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<routes>\n'
        '  <vType id="passenger_v1" vClass="passenger" length="5.00" '
        'minGap="2.50" maxSpeed="13.89" accel="2.60" decel="4.50" sigma="0.00"/>\n'
        '  <route id="UU_DIRECT" edges="u_w u_c u_e"/>\n'
        '  <vehicle id="micro_UU_DIRECT_1501_5" type="passenger_v1" route="UU_DIRECT" '
        'depart="1501.5" departLane="best" departSpeed="max"/>\n'
        '</routes>\n'
    ).encode("utf-8")


def _inputs(output: Path, netconvert: Path) -> tuple[Path, Path]:
    inputs = output / "inputs"
    inputs.mkdir()
    assets = toy_assets.original_two_corridor_asset_bytes()
    for name in ("original_two_corridor.nod.xml", "original_two_corridor.edg.xml",
                 "original_two_corridor.con.xml"):
        (inputs / name).write_bytes(assets[name])
    tls = inputs / "selected_program.tll.xml"
    tls.write_bytes(selected_program_tls_input_bytes(
        assets["original_two_corridor.tll.xml"], "OFFSET_0"))
    route = inputs / "single_UU_DIRECT.rou.xml"
    route.write_bytes(_route_bytes())
    network = inputs / "original_two_corridor.net.xml"
    command = [
        str(netconvert), "--node-files", str(inputs / "original_two_corridor.nod.xml"),
        "--edge-files", str(inputs / "original_two_corridor.edg.xml"),
        "--connection-files", str(inputs / "original_two_corridor.con.xml"),
        "--tllogic-files", str(tls), "--output-file", str(network),
        "--no-turnarounds", "true", "--offset.disable-normalization", "true",
        "--xml-validation", "local",
    ]
    result = subprocess.run(command, cwd=inputs, capture_output=True, timeout=120, check=False)
    (inputs / "netconvert.stdout.log").write_bytes(result.stdout)
    (inputs / "netconvert.stderr.log").write_bytes(result.stderr)
    if result.returncode or not network.is_file():
        raise MicroprobeError("netconvert failed; logs retained")
    network.write_bytes(selected_program_compiled_network_bytes(network.read_bytes(), "OFFSET_0"))
    return network, route


def _command(sumo: Path, network: Path, route: Path, run_dir: Path) -> list[str]:
    return [
        str(sumo), "--net-file", str(network), "--route-files", str(route),
        "--begin", "1499.5", "--end", "1502.0", "--step-length", "0.5",
        "--route-steps", "0", "--ignore-route-errors", "false",
        "--no-internal-links", "false", "--time-to-teleport", "-1",
        "--error-log", str(run_dir / "sumo.error.log"),
        "--log", str(run_dir / "sumo.log"), "--no-step-log", "true",
    ]


def _lane_readback(connection: Any, expected_speed: float, allowed: tuple[str, ...],
                   disallowed: tuple[str, ...]) -> dict[str, Any]:
    actual_allowed = tuple(sorted(connection.lane.getAllowed(LANE)))
    actual_disallowed = tuple(sorted(connection.lane.getDisallowed(LANE)))
    speed = float(connection.lane.getMaxSpeed(LANE))
    if (actual_allowed != allowed or actual_disallowed != disallowed
            or not math.isclose(speed, expected_speed, rel_tol=0, abs_tol=1e-9)):
        raise MicroprobeError("event lane speed or passenger permissions differ")
    return {"max_speed_mps": speed, "allowed": list(actual_allowed),
            "disallowed": list(actual_disallowed)}


def _departure_readback(connection: Any) -> dict[str, Any]:
    if tuple(connection.simulation.getDepartedIDList()) != (VEHICLE,):
        raise MicroprobeError("single vehicle was not inserted during the 1501.5-1502.0 s step")
    if VEHICLE not in connection.vehicle.getIDList():
        raise MicroprobeError("departed vehicle is not active")
    route = tuple(connection.vehicle.getRoute(VEHICLE))
    if route != EDGES:
        raise MicroprobeError("departed vehicle route differs from UU_DIRECT")
    return {"scheduled_departure_seconds": 1501.5, "observed_at_seconds": 1502.0,
            "vehicle_id": VEHICLE,
            "route_edges": list(route)}


def _run_arm(traci: Any, sumo: Path, network: Path, route: Path,
             output: Path, arm: str) -> dict[str, Any]:
    run_dir = output / arm
    run_dir.mkdir()
    connection = None
    try:
        traci.start(_command(sumo, network, route, run_dir), label=arm,
                    stdout=subprocess.DEVNULL)
        connection = traci.getConnection(arm)
        allowed = tuple(sorted(connection.lane.getAllowed(LANE)))
        disallowed = tuple(sorted(connection.lane.getDisallowed(LANE)))
        if "passenger" not in allowed:
            raise MicroprobeError("u_c_1 does not allow passenger before the event")
        _lane_readback(connection, 13.89, allowed, disallowed)
        readback = None
        departure = None
        for step in range(5):
            before = 1499.5 + step * 0.5
            if not math.isclose(connection.simulation.getTime(), before, abs_tol=1e-9):
                raise MicroprobeError("SUMO clock differs from five-step window")
            if before == 1500.0:
                if arm == "EVENT":
                    connection.lane.setMaxSpeed(LANE, 6.945)
                readback = _lane_readback(
                    connection, 6.945 if arm == "EVENT" else 13.89,
                    allowed, disallowed)
            connection.simulationStep()
            after = before + 0.5
            if not math.isclose(connection.simulation.getTime(), after, abs_tol=1e-9):
                raise MicroprobeError("SUMO step did not advance by 0.5 s")
            if after == 1502.0:
                departure = _departure_readback(connection)
            elif connection.simulation.getDepartedIDList():
                raise MicroprobeError("unexpected vehicle departure before the 1501.5-1502.0 s step")
        if tuple(connection.vehicle.getRoute(VEHICLE)) != EDGES:
            raise MicroprobeError("vehicle route changed before 1502.0 s")
        if readback is None or departure is None:
            raise MicroprobeError("required event/departure observation missing")
        connection.close()
        connection = None
        error_log = run_dir / "sumo.error.log"
        if error_log.exists() and error_log.read_text(encoding="utf-8").strip():
            raise MicroprobeError("SUMO reported an error; see retained log")
        result = {"arm": arm, "status": "FIVE_STEPS_COMPLETED", "steps": 5,
                  "event_lane_readback": readback, "departure": departure,
                  "route_at_1502_seconds": list(EDGES)}
        _write_json(run_dir / "run-summary.json", result)
        return result
    finally:
        if connection is not None:
            connection.close()


def run(args: argparse.Namespace) -> int:
    if os.name != "posix" or args.server_execution_ack != ACK:
        raise MicroprobeError("this development simulation is server-only")
    design = _design()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    completed: list[dict[str, Any]] = []
    try:
        home = args.sumo_home.resolve(strict=True)
        sumo, netconvert = home / "bin/sumo", home / "bin/netconvert"
        versions = {"sumo": _version(sumo), "netconvert": _version(netconvert)}
        os.environ["SUMO_HOME"] = str(home)
        sys.path.insert(0, str(home / "tools"))
        import traci
        if not Path(traci.__file__).resolve().is_relative_to(home / "tools"):
            raise MicroprobeError("TraCI did not come from selected SUMO_HOME")
        network, route = _inputs(output, netconvert)
        for arm in ("NO_EVENT", "EVENT"):
            completed.append(_run_arm(traci, sumo, network, route, output, arm))
        _write_json(output / "microprobe-summary.json", {
            "status": "DEVELOPMENT_MICROPROBE_COMPLETED", "design": design,
            "versions": versions, "runs": completed,
            "formal_t2_smoke_or_campaign_status": "UNCHANGED_NOT_RUN",
        })
        return 0
    except Exception:
        _write_json(output / "microprobe-failure.json", {
            "status": "STOPPED_RETAINED", "completed_runs": completed,
            "error": traceback.format_exc(),
            "formal_t2_smoke_or_campaign_status": "UNCHANGED_NOT_RUN",
        })
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sumo-home", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--server-execution-ack", required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
