"""Describe the completed-but-unsafe MoST event without rerunning SUMO."""

from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import ModuleType
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
EVENT_PATH = ROOT / "scripts/sumo/run_t2_most_paired_speed_degradation_probe_v01.py"
SERVER_ACK = "ACK_SERVER_ONLY_T2_MOST_FAILED_EVENT_DESCRIPTIVE_V01"


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


EVENT = _load_module("t2_most_failed_event_source_v01", EVENT_PATH)
BASE = EVENT.base


def _checked_minutes(minutes: list[dict[str, Any]], *, failed_event: bool) -> list[dict[str, Any]]:
    if len(minutes) != (BASE.END - BASE.BEGIN) // 60:
        raise ValueError("MoST minute record is not the full 14400–28800 s horizon")
    rows = deepcopy(minutes)
    for index, minute in enumerate(rows):
        if (
            minute["minute_start_seconds"] != BASE.BEGIN + 60 * index
            or minute["sampled_steps"] != BASE.STEPS_PER_MINUTE
        ):
            raise ValueError(f"MoST minute {index} has incorrect time or sample count")
        for edge in BASE.EDGE_LANES:
            record = minute["edges"][edge]
            if failed_event:
                record["mean_vehicle_lane_occupancy_percent"] = (
                    record.pop("vehicle_lane_occupancy_percent_step_sum")
                    / minute["sampled_steps"]
                )
            elif "mean_vehicle_lane_occupancy_percent" not in record:
                raise ValueError(f"baseline minute {index} lacks normalized occupancy")
    return rows


def extract_descriptive(
    baseline_minutes: list[dict[str, Any]],
    failed_event_minutes: list[dict[str, Any]],
    failure: dict[str, Any],
) -> dict[str, Any]:
    if (
        failure["status"] != "STOPPED_RETAINED"
        or failure["completed_steps"] != BASE.MAX_STEPS
        or "collision or emergency-stop observations" not in failure["error"]
        or failure["formal_t2_status"] != "UNCHANGED_NOT_RUN"
    ):
        raise ValueError("this is not the completed MoST safety-rule failure")
    baseline = _checked_minutes(baseline_minutes, failed_event=False)
    event = _checked_minutes(failed_event_minutes, failed_event=True)
    safety_minutes = []
    for no_event, impaired in zip(baseline, event, strict=True):
        start = impaired["minute_start_seconds"]
        if any(
            row[key]
            for row in (no_event, impaired)
            for key in ("collision_vehicle_observations", "emergency_stop_vehicle_observations")
        ):
            safety_minutes.append({
                "minute_start_seconds": start,
                "minute_end_seconds": start + 60,
                "baseline_collision_vehicle_observations": no_event["collision_vehicle_observations"],
                "event_collision_vehicle_observations": impaired["collision_vehicle_observations"],
                "baseline_emergency_stop_vehicle_observations": no_event["emergency_stop_vehicle_observations"],
                "event_emergency_stop_vehicle_observations": impaired["emergency_stop_vehicle_observations"],
            })
    return {
        "status": "FAILED_EVENT_DESCRIPTIVE_EXTRACTION_ONLY",
        "event_execution_status": failure["status"],
        "safety_rule_failed": True,
        "new_sumo_run_count": 0,
        "completed_steps": failure["completed_steps"],
        "simulated_end_seconds": BASE.END,
        "paired_windows": EVENT._paired_windows(event, baseline),
        "safety_minutes": safety_minutes,
        "safety_totals": {
            "baseline_collision_vehicle_observations": sum(
                row["collision_vehicle_observations"] for row in baseline
            ),
            "event_collision_vehicle_observations": sum(
                row["collision_vehicle_observations"] for row in event
            ),
            "baseline_emergency_stop_vehicle_observations": sum(
                row["emergency_stop_vehicle_observations"] for row in baseline
            ),
            "event_emergency_stop_vehicle_observations": sum(
                row["emergency_stop_vehicle_observations"] for row in event
            ),
        },
        "interpretation_scope": "DESCRIPTIVE_FAILED_EVENT_NOT_A_VALIDATED_NETWORK_RESPONSE",
        "formal_t2_status": "UNCHANGED_NOT_RUN",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-minutes", required=True, type=Path)
    parser.add_argument("--failed-event-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--server-ack", default="")
    args = parser.parse_args(argv)
    if args.server_ack != SERVER_ACK or os.name != "posix":
        raise RuntimeError("MoST post-failure extraction is server-only")
    baseline = json.loads(args.baseline_minutes.read_text(encoding="utf-8"))
    event = json.loads(
        (args.failed_event_dir / "minute-aggregates-partial.json").read_text(encoding="utf-8")
    )
    failure = json.loads(
        (args.failed_event_dir / "probe-failure.json").read_text(encoding="utf-8")
    )
    result = extract_descriptive(baseline, event, failure)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, sort_keys=True, separators=(",", ":"))
    print(json.dumps({
        "status": result["status"],
        "completed_steps": result["completed_steps"],
        "safety_rule_failed": True,
        "new_sumo_runs": 0,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
