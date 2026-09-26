"""Server-only, development-only two-arm permitted-route bottleneck probe.

The original NOMINAL/B0 demand and OFFSET_0 network are retained. The event
changes only the u_c_1 maximum speed; it is not the formal hard-closure T2.
"""

from __future__ import annotations

import argparse
from bisect import bisect_left
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import traceback
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import run_t2_fixed_time_speed_reduction_probe_v01 as speed_probe  # noqa: E402

base = speed_probe.base
ProbeError = speed_probe.ProbeError
CONFIG_PATH = base.ROOT / "configs/physics/t2_severe_permitted_bottleneck_probe_v01.json"
RUN_ORDER = (("NO_EVENT", "OFFSET_0"), ("EVENT", "OFFSET_0"))
WINDOW_LANES = ("u_c_1", "u_w_1", "x1_up_0", "l_w_1")
STEP_MS = 500
MAX_STEPS = 9000
START_MS = 1_500_000
RECOVERY_MS = 2_400_000
EVENT_SPEED = 0.6945
SERVER_ACK = "RUN_T2_SEVERE_PERMITTED_BOTTLENECK_PROBE_ON_SERVER_ONLY"


def _load_design() -> dict[str, Any]:
    design = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    expected = {
        "design_id": "T2_SEVERE_PERMITTED_BOTTLENECK_PROBE_V01",
        "evidence_role": "DEVELOPMENT_ONLY",
        "network_id": base.toy_assets.ASSET_SET_ID,
        "demand_profile": "NOMINAL",
        "demand_seed": 26082701,
        "behaviour": "B0",
        "sumo_version": "1.25.0",
        "begin_seconds": 0,
        "end_seconds": 4500,
        "step_seconds": 0.5,
        "maximum_runs": 2,
        "maximum_steps_per_run": MAX_STEPS,
        "maximum_total_steps": 2 * MAX_STEPS,
        "run_order": [list(row) for row in RUN_ORDER],
        "event": {
            "lane_id": "u_c_1",
            "start_seconds": START_MS // 1000,
            "recovery_seconds": RECOVERY_MS // 1000,
            "baseline_max_speed_mps": speed_probe.BASELINE_SPEED,
            "event_max_speed_mps": EVENT_SPEED,
            "passenger_permissions": "UNCHANGED",
            "u_c_0": "UNCHANGED",
        },
        "event_window_lane_ids": list(WINDOW_LANES),
    }
    if design != expected:
        raise ProbeError("severe-bottleneck design differs from its two-arm scope")
    return design


def _execute_boundary(
    connection: Any, baseline: dict[str, dict[str, Any]], arm: str, before_ms: int,
) -> dict[str, Any]:
    if arm not in ("NO_EVENT", "EVENT") or before_ms not in (START_MS, RECOVERY_MS):
        raise ProbeError("unexpected arm or event boundary")
    before_speed = EVENT_SPEED if arm == "EVENT" and before_ms == RECOVERY_MS else speed_probe.BASELINE_SPEED
    before = speed_probe._assert_lanes(connection, baseline, before_speed)
    if arm == "EVENT":
        connection.lane.setMaxSpeed(
            "u_c_1", EVENT_SPEED if before_ms == START_MS else speed_probe.BASELINE_SPEED
        )
    after_speed = EVENT_SPEED if arm == "EVENT" and before_ms == START_MS else speed_probe.BASELINE_SPEED
    after = speed_probe._assert_lanes(connection, baseline, after_speed)
    return {
        "second": before_ms // 1000,
        "arm": arm,
        "before_lane_readback": before,
        "after_lane_readback": after,
    }


def _new_window_record() -> dict[str, Any]:
    return {
        "sampled_steps": 0,
        "lanes": {
            lane_id: {
                "maximum_occupancy_raw": 0.0,
                "occupancy_raw_step_sum": 0.0,
                "maximum_halting_vehicles": 0,
                "halted_vehicle_seconds": 0.0,
            }
            for lane_id in WINDOW_LANES
        },
        "maximum_due_not_departed_vehicles": 0,
        "due_not_departed_vehicle_seconds": 0.0,
        "due_not_departed_at_recovery_boundary": None,
    }


def _sample_window(
    connection: Any, record: dict[str, Any], *, after_ms: int,
    planned_departures_sorted: list[int], departed_count: int,
) -> None:
    if not START_MS < after_ms <= RECOVERY_MS:
        raise ProbeError("event-window sample lies outside 1500–2400 s")
    record["sampled_steps"] += 1
    for lane_id, row in record["lanes"].items():
        occupancy = float(connection.lane.getLastStepOccupancy(lane_id))
        halted = int(connection.lane.getLastStepHaltingNumber(lane_id))
        if not math.isfinite(occupancy) or not 0 <= occupancy <= 100 or halted < 0:
            raise ProbeError(f"event-window lane readback invalid for {lane_id}")
        row["maximum_occupancy_raw"] = max(row["maximum_occupancy_raw"], occupancy)
        row["occupancy_raw_step_sum"] += occupancy
        row["maximum_halting_vehicles"] = max(row["maximum_halting_vehicles"], halted)
        row["halted_vehicle_seconds"] += halted * 0.5
    due_count = bisect_left(planned_departures_sorted, after_ms)
    if departed_count > due_count:
        raise ProbeError("vehicle departed before its planned 0.5 s step")
    pending_due = due_count - departed_count
    record["maximum_due_not_departed_vehicles"] = max(
        record["maximum_due_not_departed_vehicles"], pending_due
    )
    record["due_not_departed_vehicle_seconds"] += pending_due * 0.5
    if after_ms == RECOVERY_MS:
        record["due_not_departed_at_recovery_boundary"] = pending_due


def _run_case(
    *, traci: Any, binary: Path, network: Path, route_file: Path,
    planned: dict[str, int], output: Path, arm: str,
) -> dict[str, Any]:
    run_id = f"{arm}__OFFSET_0"
    run_dir = output / run_id
    run_dir.mkdir()
    progress: dict[str, Any] = {"run_id": run_id, "steps": 0, "status": "RUNNING"}
    departed: set[str] = set()
    arrivals: dict[str, int] = {}
    collision_ids: set[str] = set()
    teleport_ids: set[str] = set()
    max_emergency_step = 0
    planned_departures_sorted = sorted(planned.values())
    window = _new_window_record()
    boundary_readbacks: list[dict[str, Any]] = []
    connection = None
    try:
        traci.start(
            base._sumo_command(binary, network, route_file, run_dir),
            label=run_id, stdout=subprocess.DEVNULL,
        )
        connection = traci.getConnection(run_id)
        initial_tls = base._assert_tls_initial_state(connection, "OFFSET_0")
        baseline = speed_probe._initial_lanes(connection)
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
            newly_departed = set(connection.simulation.getDepartedIDList())
            if newly_departed & departed or not newly_departed <= set(planned):
                raise ProbeError("departed vehicle ID is repeated or unplanned")
            if any(planned[vehicle_id] >= after_ms for vehicle_id in newly_departed):
                raise ProbeError("vehicle departed before its planned 0.5 s step")
            departed.update(newly_departed)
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
            if START_MS <= before_ms < RECOVERY_MS:
                _sample_window(
                    connection, window, after_ms=after_ms,
                    planned_departures_sorted=planned_departures_sorted,
                    departed_count=len(departed),
                )
        terminal_readback = speed_probe._assert_lanes(
            connection, baseline, speed_probe.BASELINE_SPEED
        )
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
            "signal_plan": "OFFSET_0",
            "steps": MAX_STEPS,
            "planned_vehicle_count": len(planned),
            "departed_vehicle_count": len(departed),
            "arrived_vehicle_count": len(arrivals),
            "pending_vehicle_count": len(pending),
            "unfinished_active_vehicle_count": len(unfinished),
            "planned_demand_finite_horizon_system_time_lower_bound_sum_ms": (
                base.planned_demand_finite_horizon_ms(planned, arrivals)
            ),
            "event_window_1500_2400": window,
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
            "event_window_1500_2400_so_far": window,
            "error": traceback.format_exc(),
        })
        base._write_json(run_dir / "run-failure.json", progress)
        raise
    finally:
        if connection is not None:
            connection.close()


def two_arm_contrast(results: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {row["run_id"]: row for row in results}
    if len(results) != 2 or set(by_id) != {f"{arm}__OFFSET_0" for arm, _ in RUN_ORDER}:
        return {"status": "NOT_ESTIMABLE_INCOMPLETE_TWO_ARM_PAIR"}
    if any(row["status"] != "COMPLETED" for row in results):
        return {"status": "NOT_ESTIMABLE_SAFETY_OR_TELEPORT_VIOLATION"}
    event, control = by_id["EVENT__OFFSET_0"], by_id["NO_EVENT__OFFSET_0"]
    event_window = event["event_window_1500_2400"]
    control_window = control["event_window_1500_2400"]
    censored = {
        arm: bool(by_id[f"{arm}__OFFSET_0"]["pending_vehicle_count"]
                  or by_id[f"{arm}__OFFSET_0"]["unfinished_active_vehicle_count"])
        for arm, _ in RUN_ORDER
    }
    if event_window["sampled_steps"] != 1800 or control_window["sampled_steps"] != 1800:
        raise ProbeError("event-window step count differs from 1800")
    lane_differences = {
        lane_id: {
            "halted_vehicle_seconds": (
                event_window["lanes"][lane_id]["halted_vehicle_seconds"]
                - control_window["lanes"][lane_id]["halted_vehicle_seconds"]
            ),
            "occupancy_raw_step_sum": (
                event_window["lanes"][lane_id]["occupancy_raw_step_sum"]
                - control_window["lanes"][lane_id]["occupancy_raw_step_sum"]
            ),
        }
        for lane_id in WINDOW_LANES
    }
    return {
        "status": "DEVELOPMENT_DESCRIPTIVE_ONLY",
        "event_minus_no_event_planned_demand_system_time_ms": (
            event["planned_demand_finite_horizon_system_time_lower_bound_sum_ms"]
            - control["planned_demand_finite_horizon_system_time_lower_bound_sum_ms"]
        ) if not any(censored.values()) else None,
        "finite_horizon_system_time_lower_bound_sum_ms_by_arm": {
            arm: by_id[f"{arm}__OFFSET_0"]["planned_demand_finite_horizon_system_time_lower_bound_sum_ms"]
            for arm, _ in RUN_ORDER
        },
        "event_minus_no_event_event_window_lane_metrics": lane_differences,
        "event_minus_no_event_due_not_departed_vehicle_seconds": (
            event_window["due_not_departed_vehicle_seconds"]
            - control_window["due_not_departed_vehicle_seconds"]
        ),
        "finite_horizon_censoring_by_arm": censored,
    }


def _run_two_arms(
    *, traci: Any, binary: Path, network: Path, route_file: Path,
    planned: dict[str, int], output: Path, results: list[dict[str, Any]],
) -> None:
    for arm, _ in RUN_ORDER:
        row = _run_case(
            traci=traci, binary=binary, network=network,
            route_file=route_file, planned=planned, output=output, arm=arm,
        )
        results.append(row)
        if arm == "NO_EVENT" and row["status"] != "COMPLETED":
            raise ProbeError("first NO_EVENT canary failed; EVENT not attempted")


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
        _run_two_arms(
            traci=traci, binary=binary, network=networks["OFFSET_0"],
            route_file=route_file, planned=planned, output=output, results=results,
        )
        contrast = two_arm_contrast(results)
        base._write_json(output / "probe-summary.json", {
            "design": design,
            "status": (
                "TWO_ARM_DEVELOPMENT_BOTTLENECK_PROBE_FINISHED"
                if contrast["status"] == "DEVELOPMENT_DESCRIPTIVE_ONLY"
                else "TWO_ARM_DEVELOPMENT_BOTTLENECK_PROBE_UNSAFE_RETAINED"
            ),
            "runtime": runtime,
            "runs": results,
            "contrast": contrast,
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
