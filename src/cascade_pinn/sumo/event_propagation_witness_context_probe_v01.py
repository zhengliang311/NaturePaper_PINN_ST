"""Result-informed, observation-only context probe for the failed SUMO witness.

This module contains no SUMO dependency.  It freezes the one-run diagnostic
window and converts stable TraCI return values into a compact schema.  The
traffic configuration itself is inherited unchanged from the physical
recalibration witness.
"""

from __future__ import annotations

import math
import re
from enum import Enum
from typing import Any, Mapping, Sequence

from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as baseline


DESIGN_ID = "M_CORE_EVENT_PROPAGATION_WITNESS_CONTEXT_PROBE_V01"
REQUIRED_SERVER_ACKNOWLEDGEMENT = (
    "RUN_M_CORE_WITNESS_CONTEXT_PROBE_ON_DECLARED_LINUX_SERVER"
)
REQUIRED_SUMO_HOME = (
    "/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo"
)

STEP_SECONDS = baseline.STEP_SECONDS
PLANNED_FEEDBACK_SHARE = baseline.TECHNICAL_WITNESS_PHI
PRIMARY_GREEN_SECONDS = baseline.TECHNICAL_WITNESS_GREEN_SECONDS
YELLOW_SECONDS = baseline.YELLOW_SECONDS
RUN_END_SECONDS = baseline.TECHNICAL_WITNESS_END_SECONDS
MAXIMUM_RUN_COUNT = 1
MAXIMUM_SUMO_STEPS = baseline.TECHNICAL_WITNESS_STEPS

DIAGNOSTIC_WINDOW_START_SECONDS = 158.0
DIAGNOSTIC_WINDOW_END_SECONDS = 168.0
DIAGNOSTIC_SAMPLE_COUNT = 51
TARGET_VEHICLE_ID = "source_0006"
EXPECTED_WARNING_LANE_ID = "RETURN_IN_0"
EXPECTED_WARNING_TIME_SECONDS = 164.2
OBSERVED_LANE_IDS = ("SOURCE_0", "RETURN_IN_0", "UPSTREAM_0")
INCOMING_LANE_IDS = frozenset(("SOURCE_0", "RETURN_IN_0"))
NEAR_A_DISTANCE_METERS = 50.0
LEADER_LOOKAHEAD_METERS = 100.0


class ImmediateContext(str, Enum):
    """Immediate context at the already observed emergency-braking time."""

    RETURN_IN_CAR_FOLLOWING_OR_QUEUE = "RETURN_IN_CAR_FOLLOWING_OR_QUEUE"
    A_ZIPPER_CONFLICT_CONTEXT = "A_ZIPPER_CONFLICT_CONTEXT"
    MIXED_FOLLOWING_AND_ZIPPER_CONTEXT = "MIXED_FOLLOWING_AND_ZIPPER_CONTEXT"
    UNRESOLVED = "UNRESOLVED"


_EMERGENCY_BRAKING_RE = re.compile(
    r"Vehicle '(?P<vehicle_id>[^']+)' performs emergency braking on lane "
    r"'(?P<lane_id>[^']+)' with decel=(?P<decel>[-+0-9.eE]+), "
    r"wished=(?P<wished>[-+0-9.eE]+), severity=(?P<severity>[-+0-9.eE]+), "
    r"time=(?P<time>[-+0-9.eE]+)\."
)


def in_diagnostic_window(time_seconds: float) -> bool:
    """Return whether a post-step sample belongs to the frozen inclusive window."""

    return (
        DIAGNOSTIC_WINDOW_START_SECONDS - 1e-9
        <= time_seconds
        <= DIAGNOSTIC_WINDOW_END_SECONDS + 1e-9
    )


def expected_diagnostic_sample_times() -> tuple[float, ...]:
    """Return the 51 post-step sample times from 158.0 through 168.0 s."""

    count = int(
        round(
            (DIAGNOSTIC_WINDOW_END_SECONDS - DIAGNOSTIC_WINDOW_START_SECONDS)
            / STEP_SECONDS
        )
    ) + 1
    values = tuple(
        round(DIAGNOSTIC_WINDOW_START_SECONDS + index * STEP_SECONDS, 10)
        for index in range(count)
    )
    if len(values) != DIAGNOSTIC_SAMPLE_COUNT:
        raise AssertionError("the frozen diagnostic window must contain 51 samples")
    return values


def signed_distance_to_a_m(
    lane_id: str, lane_position_m: float, lane_length_m: float
) -> float | None:
    """Use positive distance before A and negative distance downstream of A."""

    if lane_id in INCOMING_LANE_IDS:
        return float(lane_length_m - lane_position_m)
    if lane_id == "UPSTREAM_0":
        return float(-lane_position_m)
    return None


def normalize_leader(
    raw_leader: Sequence[Any] | None,
    *,
    lane_id: str | None,
    speed_mps: float | None,
) -> dict[str, Any] | None:
    """Normalize ``vehicle.getLeader`` without changing its gap semantics."""

    if raw_leader is None:
        return None
    if len(raw_leader) != 2:
        raise ValueError("getLeader must return a two-field tuple or None")
    leader_id = str(raw_leader[0])
    if not leader_id:
        return None
    return {
        "vehicle_id": leader_id,
        "gap_m": float(raw_leader[1]),
        "lane_id": lane_id,
        "speed_mps": None if speed_mps is None else float(speed_mps),
    }


def normalize_next_a_link(
    rows: Sequence[Sequence[Any]], *, current_lane_id: str
) -> dict[str, Any] | None:
    """Normalize the immediate A link from SUMO 1.25 ``getNextLinks``.

    SUMO 1.25 returns ``(approachedLane, hasPrio, isOpen, hasFoe,
    approachedInternal, state, direction, length)``.  ``--no-internal-links``
    leaves ``approachedInternal`` empty, but it is retained for verification.
    """

    if current_lane_id not in INCOMING_LANE_IDS:
        return None
    for row in rows:
        if len(row) != 8:
            raise ValueError("getNextLinks returned a non-SUMO-1.25 tuple")
        if str(row[0]) != "UPSTREAM_0":
            continue
        return {
            "approached_lane_id": str(row[0]),
            "has_priority": bool(row[1]),
            "is_open": bool(row[2]),
            "has_approaching_foe": bool(row[3]),
            "via_lane_id": str(row[4]),
            "state": str(row[5]),
            "direction": str(row[6]),
            "length_m": float(row[7]),
        }
    return None


def parse_emergency_braking_events(lines: Sequence[str]) -> list[dict[str, Any]]:
    """Extract only structured emergency-braking events from SUMO diagnostics."""

    events: list[dict[str, Any]] = []
    for raw in lines:
        match = _EMERGENCY_BRAKING_RE.search(str(raw))
        if match is None:
            continue
        events.append(
            {
                "vehicle_id": match.group("vehicle_id"),
                "lane_id": match.group("lane_id"),
                "deceleration_mps2": float(match.group("decel")),
                "wished_deceleration_mps2": float(match.group("wished")),
                "severity": float(match.group("severity")),
                "time_seconds": float(match.group("time")),
            }
        )
    return events


def is_expected_emergency_braking_event(event: Mapping[str, Any]) -> bool:
    return (
        event.get("vehicle_id") == TARGET_VEHICLE_ID
        and event.get("lane_id") == EXPECTED_WARNING_LANE_ID
        and math.isclose(
            float(event.get("time_seconds", math.nan)),
            EXPECTED_WARNING_TIME_SECONDS,
            abs_tol=1e-9,
        )
    )


def event_sample(
    samples: Sequence[Mapping[str, Any]],
) -> Mapping[str, Any] | None:
    """Select the exact 164.2 s post-step sample, never a tuned nearby sample."""

    matches = [
        sample
        for sample in samples
        if math.isclose(
            float(sample.get("time_seconds", math.nan)),
            EXPECTED_WARNING_TIME_SECONDS,
            abs_tol=1e-9,
        )
    ]
    return matches[0] if len(matches) == 1 else None


def classify_immediate_context(
    sample: Mapping[str, Any] | None,
    *,
    expected_warning_observed: bool,
) -> dict[str, Any]:
    """Classify same-lane and junction-conflict context at 164.2 s."""

    if not expected_warning_observed or sample is None:
        return {
            "immediate_context": ImmediateContext.UNRESOLVED.value,
            "same_lane_leader_present": False,
            "zipper_conflict_context_present": False,
            "junction_foes_interpretable": False,
            "reported_leader_gap_negative": False,
            "cross_A_leader_present": False,
            "target_snapshot_present": False,
            "next_investigation": "NO_PHYSICAL_CHANGE_AUTHORIZED",
        }
    target = next(
        (
            row
            for row in sample.get("vehicles", ())
            if row.get("vehicle_id") == TARGET_VEHICLE_ID
        ),
        None,
    )
    if target is None:
        return {
            "immediate_context": ImmediateContext.UNRESOLVED.value,
            "same_lane_leader_present": False,
            "zipper_conflict_context_present": False,
            "junction_foes_interpretable": False,
            "reported_leader_gap_negative": False,
            "cross_A_leader_present": False,
            "target_snapshot_present": False,
            "next_investigation": "NO_PHYSICAL_CHANGE_AUTHORIZED",
        }

    leader = target.get("leader")
    same_lane = bool(
        target.get("lane_id") == EXPECTED_WARNING_LANE_ID
        and isinstance(leader, Mapping)
        and leader.get("lane_id") == EXPECTED_WARNING_LANE_ID
    )
    gap = leader.get("gap_m") if isinstance(leader, Mapping) else None
    same_lane = (
        same_lane
        and isinstance(gap, (int, float))
        and math.isfinite(float(gap))
    )
    negative_gap = bool(same_lane and float(gap) < 0.0)
    cross_a_leader = bool(
        target.get("lane_id") in INCOMING_LANE_IDS
        and isinstance(leader, Mapping)
        and leader.get("lane_id") == "UPSTREAM_0"
        and isinstance(gap, (int, float))
        and math.isfinite(float(gap))
    )
    # SUMO 1.25 computes these fields on the ordinary incoming MSLink even
    # when internal links are disabled.  They show contemporaneous conflict
    # context, not a direct record of the vehicle's internal zipper response.
    next_a_link = target.get("next_A_link")
    closed_zipper_link = bool(
        isinstance(next_a_link, Mapping)
        and next_a_link.get("approached_lane_id") == "UPSTREAM_0"
        and next_a_link.get("state") == "Z"
        and next_a_link.get("has_approaching_foe") is True
        and next_a_link.get("is_open") is False
    )
    zipper_conflict = closed_zipper_link

    if cross_a_leader:
        context = ImmediateContext.UNRESOLVED
        next_investigation = "DISCRIMINATE_DOWNSTREAM_QUEUE_FROM_ZIPPER_CONTEXT"
    elif same_lane and zipper_conflict:
        context = ImmediateContext.MIXED_FOLLOWING_AND_ZIPPER_CONTEXT
        next_investigation = "DISCRIMINATE_QUEUE_PROPAGATION_FROM_ZIPPER_RESPONSE"
    elif same_lane:
        context = ImmediateContext.RETURN_IN_CAR_FOLLOWING_OR_QUEUE
        next_investigation = "RETURN_IN_STORAGE_AND_ENTRY_GEOMETRY"
    elif zipper_conflict:
        context = ImmediateContext.A_ZIPPER_CONFLICT_CONTEXT
        next_investigation = "A_MERGE_SEMANTICS"
    else:
        context = ImmediateContext.UNRESOLVED
        next_investigation = "NO_PHYSICAL_CHANGE_AUTHORIZED"
    return {
        "immediate_context": context.value,
        "same_lane_leader_present": same_lane,
        "zipper_conflict_context_present": zipper_conflict,
        "junction_foes_interpretable": False,
        "reported_leader_gap_negative": negative_gap,
        "cross_A_leader_present": cross_a_leader,
        "closed_zipper_next_link_present": closed_zipper_link,
        "target_snapshot_present": True,
        "next_investigation": next_investigation,
    }


def planned_budget() -> dict[str, int]:
    return {"run_count": MAXIMUM_RUN_COUNT, "sumo_steps": MAXIMUM_SUMO_STEPS}


__all__ = [
    "DESIGN_ID",
    "DIAGNOSTIC_SAMPLE_COUNT",
    "DIAGNOSTIC_WINDOW_END_SECONDS",
    "DIAGNOSTIC_WINDOW_START_SECONDS",
    "EXPECTED_WARNING_LANE_ID",
    "EXPECTED_WARNING_TIME_SECONDS",
    "ImmediateContext",
    "LEADER_LOOKAHEAD_METERS",
    "MAXIMUM_RUN_COUNT",
    "MAXIMUM_SUMO_STEPS",
    "NEAR_A_DISTANCE_METERS",
    "OBSERVED_LANE_IDS",
    "PLANNED_FEEDBACK_SHARE",
    "PRIMARY_GREEN_SECONDS",
    "REQUIRED_SERVER_ACKNOWLEDGEMENT",
    "REQUIRED_SUMO_HOME",
    "RUN_END_SECONDS",
    "STEP_SECONDS",
    "TARGET_VEHICLE_ID",
    "YELLOW_SECONDS",
    "classify_immediate_context",
    "event_sample",
    "expected_diagnostic_sample_times",
    "in_diagnostic_window",
    "is_expected_emergency_braking_event",
    "normalize_leader",
    "normalize_next_a_link",
    "parse_emergency_braking_events",
    "planned_budget",
    "signed_distance_to_a_m",
]
