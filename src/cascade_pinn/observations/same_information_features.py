"""Lossless finite-slot encoding of issue-time visible synthetic measurements.

Fixed geometry, report categories and timing-plan assumptions live in the schema;
record values, missingness and all record clocks live in the numeric vector.
There is no file access, trajectory solver, event identifier or target input.
"""
from __future__ import annotations

from fractions import Fraction as Q
import math

import numpy as np

from .finite_supply_measurement import _phase_history


def _number(value):
    return float(Q(str(value)))


def build_feature_schema(population, base):
    """Build only from declared observation schedules and known fixed context."""
    schedule = population["observations"]
    issues = tuple(map(_number, population["issue_times_s"]))
    start, interval = map(_number, (schedule["start_s"], schedule["interval_s"]))
    horizon = max(issues)
    time_scale = max(1., horizon)
    fd, signal = base["fundamental_diagram"], base["signals"]
    slots = []
    channels = [(c, "COUNT_INCREMENT") for c in schedule["counts"]]
    channels += [(c, "SPATIAL_MEAN_DENSITY") for c in schedule["densities"]]
    for index in range(int((horizon - start) // interval)):
        observed = start + (index + 1) * interval
        for channel, kind in channels:
            available = observed + _number(channel["available_delay_s"])
            if (index % schedule["temporal_retention_every_n"] != channel["retain_remainder"]
                    or available > horizon):
                continue
            row = {"channel_id": channel["id"], "kind": kind,
                   "observed_at_s": observed, "available_at_s": available,
                   "sampling_model": ("POISSON_INTERVAL_EXPECTED_PASSAGE" if kind == "COUNT_INCREMENT"
                                      else "TRUNCATED_NORMAL")}
            if kind == "COUNT_INCREMENT":
                row.update(node_index=channel["node_index"], interval_start_s=observed - interval)
                scale = _number(fd["capacity_veh_per_s"]) * interval
            else:
                row.update(segment_index=channel["segment_index"],
                           left_m=_number(channel["left_m"]), right_m=_number(channel["right_m"]))
                scale = _number(fd["jam_density_veh_per_m"])
            slots.append({**row, "value_scale": scale})
    phases = {}
    for issue in issues:
        for row in _phase_history(base, start, max(start, issue - 5.)):
            phases[(row["node_id"], row["start_s"], row["end_s"])] = {
                key: row[key] for key in ("node_id", "start_s", "end_s")}
    phases = [phases[key] for key in sorted(phases)]
    plan = {"cycle_seconds": signal["cycle_seconds"],
            "phase_durations_seconds": list(signal["phase_durations_seconds"]),
            "movement_service_factors": list(signal["movement_service_factors"]),
            "offset_seconds": [n["offset_seconds"] for n in base["nodes"][:2]],
            "assumption": "ISSUE_TIME_KNOWN_FIXED_PLAN_ASSUMED_UNCHANGED"}
    plan_names = ["cycle_seconds"] + [f"duration:{i}" for i in range(len(plan["phase_durations_seconds"]))]
    plan_names += [f"service_factor:{i}" for i in range(len(plan["movement_service_factors"]))]
    plan_names += [f"offset:{i}" for i in range(len(plan["offset_seconds"]))]
    plan_values = [_number(plan["cycle_seconds"]) / time_scale]
    plan_values += [_number(v) / time_scale for v in plan["phase_durations_seconds"]]
    plan_values += list(map(_number, plan["movement_service_factors"]))
    plan_values += [_number(v) / time_scale for v in plan["offset_seconds"]]
    names = ["issue_time", "density_design", "report:mask", "report:observed", "report:available",
             "report:revised", "report:revision_mask"] + [f"plan:{v}" for v in plan_names]
    for row in slots:
        prefix = f"observation:{row['channel_id']}:{row['observed_at_s']}"
        names += [f"{prefix}:{v}" for v in ("value", "mask", "observed", "available", "revised", "revision_mask")]
    for row in phases:
        prefix = f"phase:{row['node_id']}:{row['start_s']}:{row['end_s']}"
        names += [f"{prefix}:{v}" for v in ("index", "permission", "mask", "observed", "available", "revised", "revision_mask")]
    return {"issues": issues, "designs": tuple(schedule["designs"]), "time_scale": time_scale,
            "observation_slots": slots, "phase_slots": phases,
            "phase_count": len(plan["phase_durations_seconds"]),
            "report": dict(population["synthetic_report"]), "known_fixed_timing_plan": plan,
            "plan_values": plan_values, "feature_names": tuple(names)}


def _clocks(row, issue, scale):
    observed, available = map(_number, (row["observed_at_s"], row["available_at_s"]))
    revised = row.get("revised_at_s")
    revised = None if revised is None else _number(revised)
    if observed > issue or available > issue or (revised is not None and revised > issue):
        raise ValueError("future observed, available or revised record cannot be encoded")
    return [observed / scale, available / scale,
            0. if revised is None else revised / scale, float(revised is not None)]


def encode_visible_panel(panel, schema):
    """Encode the inner observation panel; do not inspect outer labels or roles."""
    issue, design, scale = _number(panel["issue_time_s"]), panel["design_id"], schema["time_scale"]
    if issue not in schema["issues"] or design not in schema["designs"]:
        raise ValueError("panel issue or observation design was not declared")
    report = panel["report"]
    if {k: v for k, v in report.items() if k != "revised_at_s"} != schema["report"]:
        raise ValueError("synthetic report differs from the fixed visible context")
    if panel["known_fixed_timing_plan"] != schema["known_fixed_timing_plan"]:
        raise ValueError("known fixed timing context differs from the declared plan")
    values = [issue / scale, float(design != "BOUNDARY_COUNTS"), 1.]
    values += _clocks(report, issue, scale) + schema["plan_values"]
    observations = {}
    slots = {(r["channel_id"], r["observed_at_s"]): r for r in schema["observation_slots"]}
    for row in panel["observations"]:
        clocks = _clocks(row, issue, scale)
        key = row["channel_id"], _number(row["observed_at_s"])
        if key not in slots or key in observations:
            raise ValueError("observation does not map to a unique declared slot")
        slot = slots[key]
        if any(row.get(k) != v for k, v in slot.items() if k != "value_scale"):
            raise ValueError("observation clocks or geometry differ from the declared slot")
        if design == "BOUNDARY_COUNTS" and row["kind"] != "COUNT_INCREMENT":
            raise ValueError("density is not visible in the count-only design")
        value = float(row["value"])
        if not math.isfinite(value):
            raise ValueError("observation value is not finite")
        observations[key] = [value / slot["value_scale"], 1.] + clocks
    for row in schema["observation_slots"]:
        values += observations.get((row["channel_id"], row["observed_at_s"]), [0.] * 6)
    phase_slots = {(r["node_id"], r["start_s"], r["end_s"]): r for r in schema["phase_slots"]}
    phases = {}
    for row in panel["phase_history"]:
        clocks = _clocks(row, issue, scale)
        key = row["node_id"], _number(row["start_s"]), _number(row["end_s"])
        if key not in phase_slots or key in phases:
            raise ValueError("executed phase does not map to a unique declared slot")
        if _number(row["observed_at_s"]) != key[2] or _number(row["available_at_s"]) != key[2] + 5.:
            raise ValueError("executed phase clocks differ from its declared interval")
        phase = row["phase_index"]
        if phase != int(phase) or not 0 <= phase < schema["phase_count"]:
            raise ValueError("executed phase index is outside the declared phases")
        phases[key] = [phase / max(1, schema["phase_count"] - 1), float(row["movement_permitted"]), 1.] + clocks
    for row in schema["phase_slots"]:
        values += phases.get((row["node_id"], row["start_s"], row["end_s"]), [0.] * 7)
    return np.asarray(values, dtype=np.float64)
