"""Server-only, development-only fixed-time offset × speed-reduction pilot.

The previously exposed NOMINAL/B0 demand is reused. Unlike the separate
hard-closure probe, this event changes only the speed of u_c_1; it does not
remove passenger access or modify u_c_0. No formal T2 run is released here.
"""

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

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import run_t2_fixed_time_offset_probe_v01 as base  # noqa: E402

CONFIG_PATH = base.ROOT / "configs/physics/t2_fixed_time_speed_reduction_probe_v01.json"
RUN_ORDER = base.RUN_ORDER
STEP_MS = base.STEP_MS
MAX_STEPS = base.MAX_STEPS
SERVER_ACK = "RUN_T2_SPEED_REDUCTION_OFFSET_PROBE_ON_SERVER_ONLY"
EVENT_LANE = "u_c_1"
OTHER_LANE = "u_c_0"
START_MS = 1_500_000
RECOVERY_MS = 2_400_000
BASELINE_SPEED = 13.89
EVENT_SPEED = 6.945


class ProbeError(RuntimeError):
    pass


def _load_design() -> dict[str, Any]:
    design = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    expected = {
        "design_id": "T2_FIXED_TIME_SPEED_REDUCTION_PROBE_V01",
        "evidence_role": "DEVELOPMENT_ONLY",
        "network_id": base.toy_assets.ASSET_SET_ID,
        "demand_profile": "NOMINAL",
        "demand_seed": 26082701,
        "behaviour": "B0",
        "sumo_version": "1.25.0",
        "begin_seconds": 0,
        "end_seconds": 4500,
        "step_seconds": 0.5,
        "maximum_runs": 4,
        "maximum_steps_per_run": MAX_STEPS,
        "maximum_total_steps": 4 * MAX_STEPS,
        "run_order": [list(row) for row in RUN_ORDER],
        "event": {
            "lane_id": EVENT_LANE,
            "start_seconds": 1500,
            "recovery_seconds": 2400,
            "baseline_max_speed_mps": BASELINE_SPEED,
            "event_max_speed_mps": EVENT_SPEED,
            "passenger_permissions": "UNCHANGED",
            "u_c_0": "UNCHANGED",
        },
        "upstream_lanes": list(base.UPSTREAM_LANES),
    }
    if design != expected:
        raise ProbeError("speed-reduction pilot design differs from fixed four-cell scope")
    return design


def _lane_state(connection: Any, lane_id: str) -> dict[str, Any]:
    return {
        "allowed": sorted(connection.lane.getAllowed(lane_id)),
        "disallowed": sorted(connection.lane.getDisallowed(lane_id)),
        "max_speed_mps": float(connection.lane.getMaxSpeed(lane_id)),
    }


def _initial_lanes(connection: Any) -> dict[str, dict[str, Any]]:
    lanes = {lane_id: _lane_state(connection, lane_id) for lane_id in (OTHER_LANE, EVENT_LANE)}
    target = lanes[EVENT_LANE]
    if (
        "passenger" not in target["allowed"]
        or "passenger" in target["disallowed"]
        or not math.isclose(target["max_speed_mps"], BASELINE_SPEED, rel_tol=0, abs_tol=1e-9)
    ):
        raise ProbeError("u_c_1 lacks baseline passenger access or 13.89 m/s speed")
    return lanes


def _assert_lanes(
    connection: Any, baseline: dict[str, dict[str, Any]], target_speed: float,
) -> dict[str, dict[str, Any]]:
    observed = {lane_id: _lane_state(connection, lane_id) for lane_id in baseline}
    for lane_id in baseline:
        before, after = baseline[lane_id], observed[lane_id]
        expected_speed = target_speed if lane_id == EVENT_LANE else before["max_speed_mps"]
        if (
            after["allowed"] != before["allowed"]
            or after["disallowed"] != before["disallowed"]
            or not math.isclose(after["max_speed_mps"], expected_speed, rel_tol=0, abs_tol=1e-9)
        ):
            raise ProbeError(f"speed or permissions changed unexpectedly on {lane_id}")
    return observed


def _execute_boundary(
    connection: Any, baseline: dict[str, dict[str, Any]], arm: str, before_ms: int,
) -> dict[str, Any]:
    if arm not in ("NO_EVENT", "EVENT") or before_ms not in (START_MS, RECOVERY_MS):
        raise ProbeError("unexpected pilot arm or event boundary")
    before_speed = EVENT_SPEED if arm == "EVENT" and before_ms == RECOVERY_MS else BASELINE_SPEED
    before = _assert_lanes(connection, baseline, before_speed)
    if arm == "EVENT":
        connection.lane.setMaxSpeed(
            EVENT_LANE, EVENT_SPEED if before_ms == START_MS else BASELINE_SPEED
        )
    after_speed = EVENT_SPEED if arm == "EVENT" and before_ms == START_MS else BASELINE_SPEED
    after = _assert_lanes(connection, baseline, after_speed)
    return {
        "second": before_ms // 1000,
        "arm": arm,
        "before_lane_readback": before,
        "after_lane_readback": after,
    }


def _run_case(
    *, traci: Any, binary: Path, network: Path, route_file: Path,
    planned: dict[str, int], output: Path, arm: str, signal_plan: str,
) -> dict[str, Any]:
    run_id = f"{arm}__{signal_plan}"
    run_dir = output / run_id
    run_dir.mkdir()
    progress: dict[str, Any] = {"run_id": run_id, "steps": 0, "status": "RUNNING"}
    departed: set[str] = set()
    arrivals: dict[str, int] = {}
    collision_ids: set[str] = set()
    teleport_ids: set[str] = set()
    max_emergency_step = 0
    upstream = {
        lane_id: {"maximum_occupancy_percent": 0.0, "maximum_halting_vehicles": 0,
                  "halted_vehicle_seconds": 0.0}
        for lane_id in base.UPSTREAM_LANES
    }
    boundary_readbacks: list[dict[str, Any]] = []
    connection = None
    try:
        traci.start(
            base._sumo_command(binary, network, route_file, run_dir),
            label=run_id,
            stdout=subprocess.DEVNULL,
        )
        connection = traci.getConnection(run_id)
        initial_tls = base._assert_tls_initial_state(connection, signal_plan)
        baseline = _initial_lanes(connection)
        for step in range(MAX_STEPS):
            before_ms = round(connection.simulation.getTime() * 1000)
            if before_ms != step * STEP_MS:
                raise ProbeError("SUMO step clock differs from 0.5 s grid")
            if before_ms in (START_MS, RECOVERY_MS):
                boundary_readbacks.append(_execute_boundary(connection, baseline, arm, before_ms))
            connection.simulationStep()
            progress["steps"] = step + 1
            after_ms = round(connection.simulation.getTime() * 1000)
            if after_ms != (step + 1) * STEP_MS:
                raise ProbeError("SUMO step did not advance exactly 0.5 s")
            departed.update(connection.simulation.getDepartedIDList())
            for vehicle_id in connection.simulation.getArrivedIDList():
                if vehicle_id in arrivals:
                    raise ProbeError("vehicle arrival repeated")
                arrivals[vehicle_id] = after_ms
            collision_ids.update(connection.simulation.getCollidingVehiclesIDList())
            teleport_ids.update(connection.simulation.getStartingTeleportIDList())
            teleport_ids.update(connection.simulation.getEndingTeleportIDList())
            max_emergency_step = max(
                max_emergency_step,
                len(connection.simulation.getEmergencyStoppingVehiclesIDList()),
            )
            active = set(connection.vehicle.getIDList())
            if (
                not (departed | set(arrivals) | active) <= set(planned)
                or set(arrivals) - departed
                or active != departed - set(arrivals)
            ):
                raise ProbeError("planned/departed/arrived/active vehicle ledger differs")
            for lane_id, record in upstream.items():
                occupancy = float(connection.lane.getLastStepOccupancy(lane_id))
                halted = int(connection.lane.getLastStepHaltingNumber(lane_id))
                if not math.isfinite(occupancy) or not 0 <= occupancy <= 100 or halted < 0:
                    raise ProbeError("upstream lane readback is invalid")
                record["maximum_occupancy_percent"] = max(
                    record["maximum_occupancy_percent"], occupancy
                )
                record["maximum_halting_vehicles"] = max(
                    record["maximum_halting_vehicles"], halted
                )
                record["halted_vehicle_seconds"] += halted * 0.5
        terminal_readback = _assert_lanes(connection, baseline, BASELINE_SPEED)
        connection.close()
        connection = None
        native_safety = base._native_safety(run_dir / "statistic-output.xml")
        pending = set(planned) - departed
        unfinished = departed - set(arrivals)
        safety_violation = any(native_safety.values()) or bool(
            collision_ids or teleport_ids or max_emergency_step
        )
        result = {
            "run_id": run_id,
            "status": "SAFETY_OR_TELEPORT_VIOLATION_RETAINED" if safety_violation else "COMPLETED",
            "arm": arm,
            "signal_plan": signal_plan,
            "steps": MAX_STEPS,
            "planned_vehicle_count": len(planned),
            "departed_vehicle_count": len(departed),
            "arrived_vehicle_count": len(arrivals),
            "pending_vehicle_count": len(pending),
            "unfinished_active_vehicle_count": len(unfinished),
            "planned_demand_finite_horizon_system_time_lower_bound_sum_ms": (
                base.planned_demand_finite_horizon_ms(planned, arrivals)
            ),
            "upstream_lane_diagnostics": upstream,
            "traci_collision_vehicle_count": len(collision_ids),
            "traci_teleport_vehicle_count": len(teleport_ids),
            "traci_max_emergency_stop_vehicle_count_per_step": max_emergency_step,
            "native_safety": native_safety,
            "initial_tls": initial_tls,
            "initial_lane_readback": baseline,
            "boundary_readbacks": boundary_readbacks,
            "terminal_lane_readback": terminal_readback,
        }
        base._write_json(run_dir / "run-summary.json", result)
        return result
    except Exception:
        progress.update({
            "status": "FAILED_RETAINED",
            "departed_vehicle_count_so_far": len(departed),
            "arrived_vehicle_count_so_far": len(arrivals),
            "boundary_readbacks": boundary_readbacks,
            "error": traceback.format_exc(),
        })
        base._write_json(run_dir / "run-failure.json", progress)
        raise
    finally:
        if connection is not None:
            connection.close()


def _run_four_cells(
    *, traci: Any, binary: Path, networks: dict[str, Path], route_file: Path,
    planned: dict[str, int], output: Path, results: list[dict[str, Any]],
) -> None:
    for arm, signal_plan in RUN_ORDER:
        row = _run_case(
            traci=traci, binary=binary, network=networks[signal_plan],
            route_file=route_file, planned=planned, output=output,
            arm=arm, signal_plan=signal_plan,
        )
        results.append(row)
        if (arm, signal_plan) == RUN_ORDER[0] and row["status"] != "COMPLETED":
            raise ProbeError("first NO_EVENT/OFFSET_0 canary failed; remaining cells not attempted")


def run_probe(arguments: argparse.Namespace) -> int:
    if arguments.server_execution_ack != SERVER_ACK or os.name != "posix":
        raise ProbeError("traffic simulation requires explicit server-only execution")
    design = _load_design()
    output = arguments.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    results: list[dict[str, Any]] = []
    runtime: dict[str, Any] | None = None
    try:
        home = arguments.sumo_home.resolve(strict=True)
        if not (home / "tools/traci").is_dir():
            raise ProbeError("SUMO_HOME does not contain the 1.25 TraCI tools tree")
        os.environ["SUMO_HOME"] = str(home)
        binary, netconvert = home / "bin/sumo", home / "bin/netconvert"
        versions = {
            "sumo": base._version(binary, "sumo"),
            "netconvert": base._version(netconvert, "netconvert"),
        }
        sys.path.insert(0, str(home / "tools"))
        import traci
        if not Path(traci.__file__).resolve().is_relative_to(home / "tools"):
            raise ProbeError("TraCI was not imported from selected SUMO_HOME")
        runtime = {
            "hostname": os.uname().nodename,
            "python_version": sys.version.split()[0],
            "sumo_home": str(home),
            "traci_module": str(Path(traci.__file__).resolve()),
            "versions": versions,
        }
        route_file, networks, planned = base._prepare_inputs(output, netconvert)
        _run_four_cells(
            traci=traci, binary=binary, networks=networks,
            route_file=route_file, planned=planned, output=output, results=results,
        )
        base._write_json(output / "probe-summary.json", {
            "design": design,
            "status": "FOUR_CELL_DEVELOPMENT_SPEED_REDUCTION_PILOT_FINISHED",
            "runtime": runtime,
            "runs": results,
            "contrasts": base.four_cell_contrasts(results),
            "formal_t2_smoke_or_campaign_status": "UNCHANGED_NOT_RUN",
        })
        return 0
    except Exception:
        base._write_json(output / "probe-failure.json", {
            "design": design,
            "status": "STOPPED_RETAINED",
            "runtime": runtime,
            "completed_run_summaries": results,
            "error": traceback.format_exc(),
            "formal_t2_smoke_or_campaign_status": "UNCHANGED_NOT_RUN",
        })
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sumo-home", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--server-execution-ack", required=True)
    return run_probe(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
