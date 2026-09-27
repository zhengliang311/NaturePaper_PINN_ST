"""Server-only MoST event arm paired to the archived no-event development baseline.

This tests local speed degradation with the original MoST demand, routing and
signals. It does not estimate a calibrated capacity loss or control effect.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_t2_most_no_event_baseline_probe_v01 as base  # noqa: E402


EVENT_LANE = "152330#0_1"
OTHER_LANE = "152330#0_2"
BASELINE_SPEED = 13.89
EVENT_SPEED = 0.6945
EVENT_START = 21_600
RECOVERY = 22_500
EVENT_START_STEP = int((EVENT_START - base.BEGIN) / base.STEP)
RECOVERY_STEP = int((RECOVERY - base.BEGIN) / base.STEP)
SERVER_ACK = "RUN_MOST_PAIRED_SPEED_DEGRADATION_ON_SERVER_ONLY"
WINDOWS = ((EVENT_START, RECOVERY), (RECOVERY, base.DISCOVERY_END))


def _read_baseline(directory: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    summary = json.loads((directory / "probe-summary.json").read_text(encoding="utf-8"))
    minutes = json.loads((directory / "minute-aggregates.json").read_text(encoding="utf-8"))
    if (
        summary["status"] != "DEVELOPMENT_NO_EVENT_BASELINE_COMPLETED"
        or summary["completed_steps"] != base.MAX_STEPS
        or summary["simulation_start_seconds"] != base.BEGIN
        or summary["simulation_end_seconds"] != base.END
        or summary["step_seconds"] != base.STEP
        or len(minutes) != (base.END - base.BEGIN) // 60
    ):
        raise RuntimeError("archived MoST baseline is incomplete or has different timing")
    return summary, minutes


def _assert_pre_event_parity(
    observed: list[dict[str, Any]], archived: list[dict[str, Any]],
) -> None:
    """Compare the complete pre-event telemetry, not merely aggregate totals."""
    if len(observed) < 120 or len(archived) < 120:
        raise RuntimeError("pre-event minute archive is incomplete")
    scalar_keys = (
        "minute_start_seconds", "sampled_steps", "vehicle_departures",
        "person_triggered_vehicle_departures", "person_triggered_passenger_departures",
        "vehicle_arrivals", "starting_teleport_events", "ending_teleport_events",
        "collision_vehicle_observations", "emergency_stop_vehicle_observations",
    )
    edge_keys = (
        "actual_edge_entries", "halted_vehicle_seconds", "maximum_halting_vehicles",
    )
    for index, (actual, reference) in enumerate(zip(observed[:120], archived[:120])):
        for key in scalar_keys:
            if actual[key] != reference[key]:
                raise RuntimeError(f"pre-event minute {index} differs in {key}")
        if actual["sampled_steps"] != base.STEPS_PER_MINUTE:
            raise RuntimeError(f"pre-event minute {index} has incomplete samples")
        for edge in base.EDGE_LANES:
            for key in edge_keys:
                if actual["edges"][edge][key] != reference["edges"][edge][key]:
                    raise RuntimeError(f"pre-event minute {index} differs in {edge}.{key}")
            mean_occupancy = (
                actual["edges"][edge]["vehicle_lane_occupancy_percent_step_sum"]
                / actual["sampled_steps"]
            )
            if not math.isclose(
                mean_occupancy,
                reference["edges"][edge]["mean_vehicle_lane_occupancy_percent"],
                rel_tol=0.0, abs_tol=1e-9,
            ):
                raise RuntimeError(f"pre-event minute {index} differs in {edge}.occupancy")
        if actual["signals"] != reference["signals"]:
            raise RuntimeError(f"pre-event minute {index} differs in signal phases")


def _lane_readback(connection: Any) -> dict[str, dict[str, Any]]:
    return {
        lane: {
            "max_speed_mps": float(connection.lane.getMaxSpeed(lane)),
            "allowed": list(connection.lane.getAllowed(lane)),
            "disallowed": list(connection.lane.getDisallowed(lane)),
        }
        for lane in (EVENT_LANE, OTHER_LANE)
    }


def _assert_lane_readback(
    connection: Any, original: dict[str, dict[str, Any]], expected_speed: float,
) -> dict[str, dict[str, Any]]:
    actual = _lane_readback(connection)
    for lane in (EVENT_LANE, OTHER_LANE):
        expected = expected_speed if lane == EVENT_LANE else original[lane]["max_speed_mps"]
        if not math.isclose(actual[lane]["max_speed_mps"], expected, abs_tol=1e-6):
            raise RuntimeError(f"MoST lane speed readback differs: {lane}")
        if (
            actual[lane]["allowed"] != original[lane]["allowed"]
            or actual[lane]["disallowed"] != original[lane]["disallowed"]
        ):
            raise RuntimeError(f"MoST lane permissions changed: {lane}")
    return actual


def _execute_boundary(
    connection: Any, original: dict[str, dict[str, Any]], time_seconds: int,
) -> dict[str, Any]:
    if time_seconds == EVENT_START:
        before_speed, after_speed = BASELINE_SPEED, EVENT_SPEED
    elif time_seconds == RECOVERY:
        before_speed, after_speed = EVENT_SPEED, BASELINE_SPEED
    else:
        raise ValueError("unexpected MoST event boundary")
    before = _assert_lane_readback(connection, original, before_speed)
    connection.lane.setMaxSpeed(EVENT_LANE, after_speed)
    after = _assert_lane_readback(connection, original, after_speed)
    return {"time_seconds": time_seconds, "before": before, "after": after}


def _summarize_window(
    minutes: list[dict[str, Any]], start: int, end: int,
) -> dict[str, Any]:
    rows = [row for row in minutes if start <= row["minute_start_seconds"] < end]
    if len(rows) != (end - start) // 60 or any(
        row["sampled_steps"] != base.STEPS_PER_MINUTE for row in rows
    ):
        raise RuntimeError("MoST comparison window has incomplete minutes")
    summary: dict[str, Any] = {
        "window_seconds": [start, end],
        "vehicle_departures": sum(row["vehicle_departures"] for row in rows),
        "person_triggered_vehicle_departures": sum(
            row["person_triggered_vehicle_departures"] for row in rows
        ),
        "person_triggered_passenger_departures": sum(
            row["person_triggered_passenger_departures"] for row in rows
        ),
        "vehicle_arrivals": sum(row["vehicle_arrivals"] for row in rows),
        "starting_teleport_events": sum(row["starting_teleport_events"] for row in rows),
        "ending_teleport_events": sum(row["ending_teleport_events"] for row in rows),
        "edges": {}, "signals": {},
    }
    for edge in base.EDGE_LANES:
        edge_rows = [row["edges"][edge] for row in rows]
        summary["edges"][edge] = {
            "actual_edge_entries": sum(row["actual_edge_entries"] for row in edge_rows),
            "halted_vehicle_seconds": sum(row["halted_vehicle_seconds"] for row in edge_rows),
            "maximum_halting_vehicles": max(
                row["maximum_halting_vehicles"] for row in edge_rows
            ),
            "mean_vehicle_lane_occupancy_percent": sum(
                row["mean_vehicle_lane_occupancy_percent"] for row in edge_rows
            ) / len(edge_rows),
        }
    for tls in base.TLS_IDS:
        phases: dict[str, float] = {}
        for row in rows:
            for phase, seconds in row["signals"][tls]["phase_seconds_by_index"].items():
                phases[phase] = phases.get(phase, 0.0) + seconds
        summary["signals"][tls] = {"phase_seconds_by_index": phases}
    return summary


def _paired_windows(
    event_minutes: list[dict[str, Any]], baseline_minutes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    comparisons = []
    for start, end in WINDOWS:
        event = _summarize_window(event_minutes, start, end)
        baseline = _summarize_window(baseline_minutes, start, end)
        delta = {
            "vehicle_departures": event["vehicle_departures"] - baseline["vehicle_departures"],
            "person_triggered_vehicle_departures": (
                event["person_triggered_vehicle_departures"]
                - baseline["person_triggered_vehicle_departures"]
            ),
            "person_triggered_passenger_departures": (
                event["person_triggered_passenger_departures"]
                - baseline["person_triggered_passenger_departures"]
            ),
            "vehicle_arrivals": event["vehicle_arrivals"] - baseline["vehicle_arrivals"],
            "starting_teleport_events": (
                event["starting_teleport_events"] - baseline["starting_teleport_events"]
            ),
            "ending_teleport_events": (
                event["ending_teleport_events"] - baseline["ending_teleport_events"]
            ),
            "edges": {},
            "signal_phase_seconds_by_index": {},
        }
        for edge in base.EDGE_LANES:
            delta["edges"][edge] = {
                key: event["edges"][edge][key] - baseline["edges"][edge][key]
                for key in event["edges"][edge]
            }
        for tls in base.TLS_IDS:
            event_phases = event["signals"][tls]["phase_seconds_by_index"]
            baseline_phases = baseline["signals"][tls]["phase_seconds_by_index"]
            delta["signal_phase_seconds_by_index"][tls] = {
                phase: event_phases.get(phase, 0.0) - baseline_phases.get(phase, 0.0)
                for phase in sorted(set(event_phases) | set(baseline_phases))
            }
        comparisons.append({"baseline": baseline, "event": event, "event_minus_baseline": delta})
    return comparisons


def _error_log_counts(path: Path) -> dict[str, int]:
    counts = {"lines": 0, "errors": 0, "warnings": 0}
    if path.exists():
        for line in path.open(encoding="utf-8", errors="replace"):
            counts["lines"] += 1
            counts["errors"] += line.startswith("Error:")
            counts["warnings"] += line.startswith("Warning:")
    return counts


def run_probe(arguments: argparse.Namespace) -> int:
    if arguments.server_execution_ack != SERVER_ACK or os.name != "posix":
        raise ValueError("MoST traffic simulation is server-only")
    baseline_dir = arguments.baseline_run_dir.resolve(strict=True)
    baseline_summary, baseline_minutes = _read_baseline(baseline_dir)
    baseline_log = _error_log_counts(baseline_dir / "sumo.error.log")
    if (
        baseline_log["lines"] != baseline_summary["error_log_line_count"]
        or baseline_log["errors"]
    ):
        raise RuntimeError("archived MoST baseline warning log differs from its summary")
    output = arguments.output_dir.resolve()
    if output == baseline_dir or baseline_dir in output.parents:
        raise ValueError("MoST event output must be outside the archived baseline")
    config = base._stage_scenario(arguments.scenario_dir, output)
    triggered = base._triggered_vehicle_classes(
        output / "in/route/most.pedestrian.rou.xml"
    )
    minutes = [base._new_minute(base.BEGIN + 60 * i) for i in range((base.END - base.BEGIN) // 60)]
    prior_ids = {edge: set() for edge in base.EDGE_LANES}
    phase_states: dict[str, dict[str, str]] = {tls: {} for tls in base.TLS_IDS}
    departed_ids: set[str] = set()
    arrived_ids: set[str] = set()
    exposure_ids: set[str] = set()
    exposure_vehicle_seconds = 0.0
    exposure_speed_vehicle_seconds = 0.0
    boundary_readbacks: list[dict[str, Any]] = []
    connection = None
    completed_steps = 0
    original_cwd = Path.cwd()
    started = time.monotonic()
    try:
        sys.path.insert(0, str(arguments.sumo_tools.resolve(strict=True)))
        import traci  # type: ignore[import-not-found]

        binary = arguments.sumo_bin.resolve(strict=True)
        version = subprocess.run(
            [str(binary), "--version"], check=True, capture_output=True, text=True
        ).stdout.splitlines()[0]
        if version != baseline_summary["sumo_version"] or not version.endswith("1.18.0"):
            raise RuntimeError("event and archived baseline must use the same SUMO 1.18.0")
        os.chdir(output)
        traci.start(base._command(binary, config), label="MOST_PAIRED_EVENT", stdout=subprocess.DEVNULL)
        connection = traci.getConnection("MOST_PAIRED_EVENT")
        if not math.isclose(connection.simulation.getTime(), base.BEGIN, abs_tol=1e-6):
            raise RuntimeError("MoST event arm did not start at 14400 s")
        programs = {tls: connection.trafficlight.getProgram(tls) for tls in base.TLS_IDS}
        if programs != baseline_summary["traffic_light_program_ids"]:
            raise RuntimeError("MoST traffic-light programs differ from baseline")
        original_lanes = _lane_readback(connection)
        if not math.isclose(
            original_lanes[EVENT_LANE]["max_speed_mps"], BASELINE_SPEED, abs_tol=1e-6
        ):
            raise RuntimeError("MoST target lane baseline speed is not 13.89 m/s")
        _assert_lane_readback(connection, original_lanes, BASELINE_SPEED)
        for step in range(base.MAX_STEPS):
            if step == EVENT_START_STEP:
                if not math.isclose(connection.simulation.getTime(), EVENT_START, abs_tol=1e-6):
                    raise RuntimeError("MoST event onset time differs")
                _assert_pre_event_parity(minutes, baseline_minutes)
                boundary_readbacks.append(_execute_boundary(connection, original_lanes, EVENT_START))
            elif step == RECOVERY_STEP:
                if not math.isclose(connection.simulation.getTime(), RECOVERY, abs_tol=1e-6):
                    raise RuntimeError("MoST recovery time differs")
                boundary_readbacks.append(_execute_boundary(connection, original_lanes, RECOVERY))
            connection.simulationStep()
            completed_steps = step + 1
            minute = minutes[step // base.STEPS_PER_MINUTE]
            departed, arrived = base._sample_step(
                connection, minute, prior_ids, triggered, phase_states
            )
            departed_ids.update(departed)
            arrived_ids.update(arrived)
            if EVENT_START_STEP <= step < RECOVERY_STEP:
                lane_ids = connection.lane.getLastStepVehicleIDs(EVENT_LANE)
                exposure_ids.update(lane_ids)
                lane_seconds = len(lane_ids) * base.STEP
                exposure_vehicle_seconds += lane_seconds
                exposure_speed_vehicle_seconds += (
                    lane_seconds * connection.lane.getLastStepMeanSpeed(EVENT_LANE)
                )
            if completed_steps % base.STEPS_PER_MINUTE == 0:
                if time.monotonic() - started > base.MAX_WALL_SECONDS:
                    raise TimeoutError("MoST event arm exceeded 7200 s wall-clock cap")
                print(f"completed_minute={completed_steps // base.STEPS_PER_MINUTE}", flush=True)
        if not math.isclose(connection.simulation.getTime(), base.END, abs_tol=1e-6):
            raise RuntimeError("MoST event arm did not end at 28800 s")
        _assert_lane_readback(connection, original_lanes, BASELINE_SPEED)
        active_at_end = len(connection.vehicle.getIDList())
        connection.close()
        connection = None
        error_counts = _error_log_counts(output / "sumo.error.log")
        if error_counts["errors"]:
            raise RuntimeError("SUMO error log contains critical Error lines")
        collision_count = sum(row["collision_vehicle_observations"] for row in minutes)
        emergency_stop_count = sum(
            row["emergency_stop_vehicle_observations"] for row in minutes
        )
        if collision_count or emergency_stop_count:
            raise RuntimeError("MoST event arm produced collision or emergency-stop observations")
        for minute in minutes:
            for edge in base.EDGE_LANES:
                row = minute["edges"][edge]
                row["mean_vehicle_lane_occupancy_percent"] = (
                    row.pop("vehicle_lane_occupancy_percent_step_sum") / minute["sampled_steps"]
                )
        (output / "minute-aggregates.json").write_text(
            json.dumps(minutes, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        comparisons = _paired_windows(minutes, baseline_minutes)
        summary = {
            "status": "DEVELOPMENT_PAIRED_SPEED_DEGRADATION_COMPLETED",
            "evidence_role": "EXPLORATORY_LOCAL_NETWORK_RESPONSE_ONLY",
            "sumo_version": version,
            "simulation_start_seconds": base.BEGIN,
            "simulation_end_seconds": base.END,
            "completed_steps": completed_steps,
            "step_seconds": base.STEP,
            "traffic_light_program_ids": programs,
            "traffic_light_phase_states_by_index": phase_states,
            "pre_event_120_minute_parity": "EXACT_EXCEPT_OCCUPANCY_1E-9",
            "intervention": {
                "lane_id": EVENT_LANE,
                "event_seconds": [EVENT_START, RECOVERY],
                "treated_steps": int(RECOVERY_STEP - EVENT_START_STEP),
                "baseline_max_speed_mps": BASELINE_SPEED,
                "event_max_speed_mps": EVENT_SPEED,
                "boundary_readbacks": boundary_readbacks,
                "distinct_exposed_vehicle_ids": len(exposure_ids),
                "exposed_vehicle_seconds": exposure_vehicle_seconds,
                "vehicle_weighted_mean_speed_mps": (
                    exposure_speed_vehicle_seconds / exposure_vehicle_seconds
                    if exposure_vehicle_seconds else None
                ),
            },
            "paired_windows": comparisons,
            "total_vehicle_departures": len(departed_ids),
            "total_person_triggered_vehicle_departures": sum(
                row["person_triggered_vehicle_departures"] for row in minutes
            ),
            "total_person_triggered_passenger_departures": sum(
                row["person_triggered_passenger_departures"] for row in minutes
            ),
            "total_vehicle_arrivals": len(arrived_ids),
            "departed_but_not_arrived_at_end": len(departed_ids - arrived_ids),
            "active_vehicle_count_at_end": active_at_end,
            "total_starting_teleport_events": sum(
                row["starting_teleport_events"] for row in minutes
            ),
            "total_ending_teleport_events": sum(
                row["ending_teleport_events"] for row in minutes
            ),
            "total_collision_vehicle_observations": collision_count,
            "total_emergency_stop_vehicle_observations": emergency_stop_count,
            "event_minus_baseline_terminal": {
                "vehicle_departures": (
                    len(departed_ids) - baseline_summary["total_vehicle_departures"]
                ),
                "person_triggered_vehicle_departures": (
                    sum(row["person_triggered_vehicle_departures"] for row in minutes)
                    - baseline_summary["total_person_triggered_vehicle_departures"]
                ),
                "person_triggered_passenger_departures": (
                    sum(row["person_triggered_passenger_departures"] for row in minutes)
                    - baseline_summary["total_person_triggered_passenger_departures"]
                ),
                "vehicle_arrivals": (
                    len(arrived_ids) - baseline_summary["total_vehicle_arrivals"]
                ),
                "active_vehicle_count": (
                    active_at_end - baseline_summary["active_vehicle_count_at_end"]
                ),
                "starting_teleport_events": (
                    sum(row["starting_teleport_events"] for row in minutes)
                    - baseline_summary["total_starting_teleport_events"]
                ),
                "ending_teleport_events": (
                    sum(row["ending_teleport_events"] for row in minutes)
                    - baseline_summary["total_ending_teleport_events"]
                ),
            },
            "warning_log_comparison": {
                "baseline": baseline_log,
                "event": error_counts,
                "event_minus_baseline_warning_lines": (
                    error_counts["warnings"] - baseline_log["warnings"]
                ),
            },
            "formal_t2_status": "UNCHANGED_NOT_RUN",
        }
        (output / "probe-summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return 0
    except Exception:
        retained_minutes = (completed_steps + base.STEPS_PER_MINUTE - 1) // base.STEPS_PER_MINUTE
        (output / "minute-aggregates-partial.json").write_text(
            json.dumps(minutes[:retained_minutes], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (output / "probe-failure.json").write_text(
            json.dumps({
                "status": "STOPPED_RETAINED",
                "completed_steps": completed_steps,
                "boundary_readbacks": boundary_readbacks,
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
    parser.add_argument("--baseline-run-dir", required=True, type=Path)
    parser.add_argument("--sumo-bin", required=True, type=Path)
    parser.add_argument("--sumo-tools", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--server-execution-ack", required=True)
    return run_probe(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
