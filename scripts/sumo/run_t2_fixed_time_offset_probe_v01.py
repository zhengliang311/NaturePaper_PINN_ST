"""Server-only, development-only four-cell fixed-time offset sensitivity probe.

This uses the frozen B0 demand/route bytes and original two-corridor assets.
It is separate from the v0.5 smoke/campaign executors and does not change their
HOLD/NOT_RUN status. It deliberately records complete planned-demand outcomes,
including vehicles pending or unfinished at the 4500 s horizon.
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
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from cascade_pinn.sumo import demand_v05, route_xml_v05, toy_assets  # noqa: E402
from cascade_pinn.sumo.event_schedule import (  # noqa: E402
    CAMPAIGN_END_MS,
    EVENT_LANES,
    TRANSITION_BOUNDARIES_MS,
    BaselineLaneState,
    BaselineSnapshot,
    MutationKind,
    PairMember,
    Severity,
    boundary_plan,
    expected_lane_states,
)
from cascade_pinn.sumo.tls_sv01 import (  # noqa: E402
    TLS_IDS,
    _expected_state,
)
from cascade_pinn.sumo.tls_sv01_server_v05 import (  # noqa: E402
    selected_program_compiled_network_bytes,
    selected_program_tls_input_bytes,
)

CONFIG_PATH = ROOT / "configs/physics/t2_fixed_time_offset_probe_v01.json"
RUN_ORDER = (
    ("NO_EVENT", "OFFSET_0"),
    ("EVENT", "OFFSET_0"),
    ("NO_EVENT", "OFFSET_STAGGERED"),
    ("EVENT", "OFFSET_STAGGERED"),
)
UPSTREAM_LANES = ("u_w_0", "u_w_1", "l_w_0", "l_w_1", "x1_up_0")
STEP_MS = 500
MAX_STEPS = 9000
SERVER_ACK = "RUN_T2_OFFSET_PROBE_ON_SERVER_ONLY"


class ProbeError(RuntimeError):
    pass


def _write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )


def _load_design() -> dict[str, Any]:
    value = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if (
        value.get("design_id") != "T2_FIXED_TIME_OFFSET_PROBE_V01"
        or value.get("evidence_role") != "DEVELOPMENT_ONLY"
        or value.get("network_id") != toy_assets.ASSET_SET_ID
        or value.get("demand_profile") != "NOMINAL"
        or value.get("demand_seed") != 26082701
        or value.get("behaviour") != "B0"
        or value.get("severity") != Severity.PARTIAL_ONE_OF_TWO_LANES.value
        or value.get("sumo_version") != "1.25.0"
        or (value.get("begin_seconds"), value.get("end_seconds"), value.get("step_seconds"))
        != (0, 4500, 0.5)
        or (value.get("maximum_runs"), value.get("maximum_steps_per_run"))
        != (4, MAX_STEPS)
        or value.get("run_order") != [list(row) for row in RUN_ORDER]
        or value.get("upstream_lanes") != list(UPSTREAM_LANES)
    ):
        raise ProbeError("offset-probe design differs from its fixed four-cell scope")
    return value


def planned_demand_finite_horizon_ms(
    planned_departure_ms: dict[str, int], arrival_ms: dict[str, int]
) -> int:
    """Lower bound on successful service time, not imputed completion."""

    if not set(arrival_ms) <= set(planned_departure_ms):
        raise ProbeError("arrival identifies an unplanned vehicle")
    total = 0
    for vehicle_id, departure_ms in planned_departure_ms.items():
        endpoint_ms = arrival_ms.get(vehicle_id, CAMPAIGN_END_MS)
        if not 0 <= departure_ms <= endpoint_ms <= CAMPAIGN_END_MS:
            raise ProbeError("planned departure/arrival lies outside the horizon")
        total += endpoint_ms - departure_ms
    return total


def _version(binary: Path, name: str) -> str:
    result = subprocess.run(
        [str(binary), "--version"], capture_output=True, text=True, timeout=30, check=False
    )
    first = (result.stdout or result.stderr).splitlines()[0] if (result.stdout or result.stderr) else ""
    if result.returncode or "1.25.0" not in first:
        raise ProbeError(f"{name} does not report SUMO 1.25.0: {first}")
    return first


def _prepare_inputs(output: Path, netconvert: Path) -> tuple[Path, dict[str, Path], dict[str, int]]:
    bundle = demand_v05.generate_demand_route_bundle(
        "NOMINAL",
        26082701,
        expected_contract_artifact_sha256=demand_v05.FROZEN_CONTRACT_ARTIFACT_SHA256,
    )
    route = route_xml_v05.render_route_xml_v05(bundle.artifact_bytes)
    planned = {
        row["vehicle_id"]: row["depart_time_ms"]
        for row in bundle.preimage["planned_vehicle_records"]
    }
    if len(planned) != 1500 or route.vehicle_count != 1500:
        raise ProbeError("NOMINAL planned vehicle count differs")
    assets = toy_assets.original_two_corridor_asset_bytes()
    inputs = output / "inputs"
    inputs.mkdir()
    for name in (
        "original_two_corridor.nod.xml",
        "original_two_corridor.edg.xml",
        "original_two_corridor.con.xml",
    ):
        (inputs / name).write_bytes(assets[name])
    (inputs / "demand_route_bundle.json").write_bytes(bundle.artifact_bytes)
    route_file = inputs / "t2_nominal_26082701.rou.xml"
    route_file.write_bytes(route.canonical_xml_bytes)
    networks: dict[str, Path] = {}
    for plan in ("OFFSET_0", "OFFSET_STAGGERED"):
        plan_dir = inputs / plan
        plan_dir.mkdir()
        selected_tls = selected_program_tls_input_bytes(
            assets["original_two_corridor.tll.xml"], plan
        )
        tls_file = plan_dir / "selected_program.tll.xml"
        tls_file.write_bytes(selected_tls)
        network = plan_dir / "original_two_corridor.net.xml"
        command = [
            str(netconvert),
            "--node-files", str(inputs / "original_two_corridor.nod.xml"),
            "--edge-files", str(inputs / "original_two_corridor.edg.xml"),
            "--connection-files", str(inputs / "original_two_corridor.con.xml"),
            "--tllogic-files", str(tls_file),
            "--output-file", str(network),
            "--no-turnarounds", "true",
            "--offset.disable-normalization", "true",
            "--xml-validation", "local",
        ]
        result = subprocess.run(
            command, cwd=plan_dir, capture_output=True, timeout=120, check=False
        )
        (plan_dir / "netconvert.stdout.log").write_bytes(result.stdout)
        (plan_dir / "netconvert.stderr.log").write_bytes(result.stderr)
        if result.returncode or not network.is_file():
            raise ProbeError(f"netconvert failed for {plan}; logs retained")
        network.write_bytes(
            selected_program_compiled_network_bytes(network.read_bytes(), plan)
        )
        networks[plan] = network
    return route_file, networks, planned


def _sumo_command(
    binary: Path, network: Path, route_file: Path, run_dir: Path
) -> list[str]:
    return [
        str(binary),
        "--net-file", str(network),
        "--route-files", str(route_file),
        "--begin", "0", "--end", "4500", "--step-length", "0.5",
        "--seed", "26082701",
        "--route-steps", "0", "--ignore-route-errors", "false",
        "--no-internal-links", "false", "--time-to-teleport", "-1",
        "--collision.action", "warn", "--collision.check-junctions", "true",
        "--collision.mingap-factor", "1.0",
        "--emergencydecel.warning-threshold", "1", "--scale", "1",
        "--tripinfo-output", str(run_dir / "tripinfo.xml"),
        "--statistic-output", str(run_dir / "statistic-output.xml"),
        "--summary-output", str(run_dir / "summary.xml"),
        "--log", str(run_dir / "sumo.log"),
        "--error-log", str(run_dir / "sumo.error.log"),
        "--no-step-log", "true", "--duration-log.disable", "true",
    ]


def _baseline(connection: Any) -> BaselineSnapshot:
    return BaselineSnapshot(
        tuple(
            BaselineLaneState(
                lane_id,
                tuple(sorted(connection.lane.getAllowed(lane_id))),
                tuple(sorted(connection.lane.getDisallowed(lane_id))),
                float(connection.lane.getMaxSpeed(lane_id)),
            )
            for lane_id in EVENT_LANES
        )
    )


def _assert_tls_initial_state(connection: Any, plan: str) -> dict[str, dict[str, Any]]:
    if abs(float(connection.simulation.getTime())) > 1e-9:
        raise ProbeError("SUMO did not start at zero")
    result: dict[str, dict[str, Any]] = {}
    if set(connection.trafficlight.getIDList()) != set(TLS_IDS):
        raise ProbeError("four-signal set differs from original network")
    for tls_id in TLS_IDS:
        expected = _expected_state(plan, tls_id)
        observed = {
            "program_id": connection.trafficlight.getProgram(tls_id),
            "phase_index": connection.trafficlight.getPhase(tls_id),
            "state": connection.trafficlight.getRedYellowGreenState(tls_id),
            "next_switch_ms": round(connection.trafficlight.getNextSwitch(tls_id) * 1000),
            "tls_id": tls_id,
        }
        if observed != expected:
            raise ProbeError(
                f"initial signal state differs for {plan}/{tls_id}: "
                f"expected={expected}, observed={observed}"
            )
        result[tls_id] = observed
    return result


def _execute_boundary(
    connection: Any, baseline: BaselineSnapshot, arm: str, second: int
) -> dict[str, Any]:
    member = PairMember[arm]
    severity = Severity.PARTIAL_ONE_OF_TWO_LANES
    plan = boundary_plan(
        baseline,
        contract_sha256=toy_assets.CONTRACT_CONTENT_SHA256,
        pair_member=member,
        severity=severity,
        time_ms=second * 1000,
    )
    for mutation in plan.mutations:
        if mutation.kind is MutationKind.SET_DISALLOWED:
            connection.lane.setDisallowed(mutation.lane_id, list(mutation.class_argument))
        elif mutation.kind is MutationKind.SET_ALLOWED:
            connection.lane.setAllowed(mutation.lane_id, list(mutation.class_argument))
        elif mutation.kind is MutationKind.SET_MAX_SPEED:
            connection.lane.setMaxSpeed(mutation.lane_id, mutation.speed_argument_mps)
        else:
            raise ProbeError("unknown event mutation")
    readback: dict[str, Any] = {}
    for expected in expected_lane_states(
        baseline, pair_member=member, severity=severity, time_ms=second * 1000
    ):
        allowed = tuple(sorted(connection.lane.getAllowed(expected.lane_id)))
        disallowed = tuple(sorted(connection.lane.getDisallowed(expected.lane_id)))
        speed = float(connection.lane.getMaxSpeed(expected.lane_id))
        if (
            (expected.expected_allowed_classes is not None and allowed != expected.expected_allowed_classes)
            or disallowed != expected.expected_disallowed_classes
            or not math.isclose(speed, expected.expected_max_speed_mps, abs_tol=1e-9, rel_tol=0)
        ):
            raise ProbeError(f"event-lane readback differs at {second} s")
        readback[expected.lane_id] = {
            "allowed": list(allowed), "disallowed": list(disallowed), "max_speed_mps": speed
        }
    if plan.requires_update_best_lanes:
        for vehicle_id in sorted(connection.vehicle.getIDList()):
            connection.vehicle.updateBestLanes(vehicle_id)
    return {"second": second, "arm": arm, "lane_readback": readback}


def _native_safety(path: Path) -> dict[str, int]:
    root = ET.parse(path).getroot()
    rows = root.findall("safety")
    if len(rows) != 1:
        raise ProbeError("native statistic-output lacks one safety row")
    result = {}
    for field in ("collisions", "emergencyStops", "emergencyBraking"):
        raw = rows[0].get(field)
        if raw is None or not raw.isdecimal():
            raise ProbeError(f"native safety {field} is not a nonnegative integer")
        result[field] = int(raw)
    return result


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
        for lane_id in UPSTREAM_LANES
    }
    boundary_readbacks: list[dict[str, Any]] = []
    connection = None
    try:
        traci.start(
            _sumo_command(binary, network, route_file, run_dir),
            label=run_id,
            stdout=subprocess.DEVNULL,
        )
        connection = traci.getConnection(run_id)
        initial_tls = _assert_tls_initial_state(connection, signal_plan)
        baseline = _baseline(connection)
        for step in range(MAX_STEPS):
            before_ms = round(connection.simulation.getTime() * 1000)
            if before_ms != step * STEP_MS:
                raise ProbeError("SUMO step clock differs from 0.5 s grid")
            if before_ms in TRANSITION_BOUNDARIES_MS:
                boundary_readbacks.append(
                    _execute_boundary(connection, baseline, arm, before_ms // 1000)
                )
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
        terminal_readback = {
            lane_id: {
                "allowed": list(connection.lane.getAllowed(lane_id)),
                "disallowed": list(connection.lane.getDisallowed(lane_id)),
                "max_speed_mps": connection.lane.getMaxSpeed(lane_id),
            }
            for lane_id in EVENT_LANES
        }
        connection.close()
        connection = None
        native_safety = _native_safety(run_dir / "statistic-output.xml")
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
                planned_demand_finite_horizon_ms(planned, arrivals)
            ),
            "upstream_lane_diagnostics": upstream,
            "traci_collision_vehicle_count": len(collision_ids),
            "traci_teleport_vehicle_count": len(teleport_ids),
            "traci_max_emergency_stop_vehicle_count_per_step": max_emergency_step,
            "native_safety": native_safety,
            "initial_tls": initial_tls,
            "boundary_readbacks": boundary_readbacks,
            "terminal_lane_readback": terminal_readback,
        }
        _write_json(run_dir / "run-summary.json", result)
        return result
    except Exception:
        progress.update({
            "status": "FAILED_RETAINED",
            "departed_vehicle_count_so_far": len(departed),
            "arrived_vehicle_count_so_far": len(arrivals),
            "boundary_readbacks": boundary_readbacks,
            "error": traceback.format_exc(),
        })
        _write_json(run_dir / "run-failure.json", progress)
        raise
    finally:
        if connection is not None:
            connection.close()


def four_cell_contrasts(results: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {row["run_id"]: row for row in results}
    if len(results) != 4 or set(by_id) != {f"{arm}__{plan}" for arm, plan in RUN_ORDER}:
        return {"status": "NOT_ESTIMABLE_INCOMPLETE_FOUR_CELL_GRID"}
    if any(row["status"] != "COMPLETED" for row in results):
        return {"status": "NOT_ESTIMABLE_SAFETY_OR_TELEPORT_VIOLATION"}
    key = "planned_demand_finite_horizon_system_time_lower_bound_sum_ms"
    offset_0_event = by_id["EVENT__OFFSET_0"][key] - by_id["NO_EVENT__OFFSET_0"][key]
    staggered_event = (
        by_id["EVENT__OFFSET_STAGGERED"][key]
        - by_id["NO_EVENT__OFFSET_STAGGERED"][key]
    )
    return {
        "status": "DEVELOPMENT_DESCRIPTIVE_ONLY",
        "event_minus_no_event_ms": {
            "OFFSET_0": offset_0_event,
            "OFFSET_STAGGERED": staggered_event,
        },
        "offset_by_event_interaction_ms": staggered_event - offset_0_event,
        "finite_horizon_censoring_visible_in_each_run": True,
    }


def run_probe(arguments: argparse.Namespace) -> int:
    if arguments.server_execution_ack != SERVER_ACK or os.name != "posix":
        raise ProbeError("traffic simulation requires explicit server-only execution")
    design = _load_design()
    output = arguments.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    results: list[dict[str, Any]] = []
    current_run: str | None = None
    runtime: dict[str, Any] | None = None
    try:
        home = arguments.sumo_home.resolve(strict=True)
        if not (home / "tools/traci").is_dir():
            raise ProbeError("SUMO_HOME does not contain the 1.25 TraCI tools tree")
        os.environ["SUMO_HOME"] = str(home)
        binary, netconvert = home / "bin/sumo", home / "bin/netconvert"
        versions = {"sumo": _version(binary, "sumo"), "netconvert": _version(netconvert, "netconvert")}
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
        route_file, networks, planned = _prepare_inputs(output, netconvert)
        for arm, signal_plan in RUN_ORDER:
            current_run = f"{arm}__{signal_plan}"
            row = _run_case(
                traci=traci, binary=binary, network=networks[signal_plan],
                route_file=route_file, planned=planned, output=output,
                arm=arm, signal_plan=signal_plan,
            )
            results.append(row)
            if current_run == "NO_EVENT__OFFSET_0" and row["status"] != "COMPLETED":
                raise ProbeError("first NO_EVENT canary failed; remaining cells not attempted")
        summary = {
            "design": design,
            "status": "FOUR_CELL_DEVELOPMENT_PROBE_FINISHED",
            "runtime": runtime,
            "runs": results,
            "contrasts": four_cell_contrasts(results),
            "formal_t2_smoke_or_campaign_status": "UNCHANGED_NOT_RUN",
        }
        _write_json(output / "probe-summary.json", summary)
        return 0
    except Exception:
        _write_json(output / "probe-failure.json", {
            "design": design,
            "status": "STOPPED_RETAINED",
            "runtime": runtime,
            "failed_or_stopped_at_run": current_run,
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
