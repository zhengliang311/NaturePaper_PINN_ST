"""Fresh saturated PRIMARY-service calibration with SUMO internal links.

This module is deliberately SUMO-free.  It retains the reviewed all-PRIMARY
saturation stream and yellow-bearing signal programme, but defines the
representation-aware passage account needed after restoring SUMO's default
within-junction lanes.  No observation from the earlier no-internal-links
calibrations is consumed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, MutableMapping, Sequence

from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as prior
from cascade_pinn.sumo import event_propagation_service_mapping_v01 as mapping


DESIGN_ID = "M_CORE_EVENT_PROPAGATION_INTERNAL_LINKS_SERVICE_CALIBRATION_V01"
REQUIRED_SERVER_ACKNOWLEDGEMENT = (
    "RUN_M_CORE_INTERNAL_LINKS_SERVICE_CALIBRATION_ON_DECLARED_LINUX_SERVER"
)
REQUIRED_SUMO_HOME = (
    "/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo"
)

STEP_SECONDS = prior.STEP_SECONDS
SERVICE_CYCLE_SECONDS = prior.SERVICE_CYCLE_SECONDS
YELLOW_SECONDS = prior.YELLOW_SECONDS
WARMUP_SECONDS = prior.CALIBRATION_WARMUP_SECONDS
OBSERVATION_CYCLES = prior.CALIBRATION_OBSERVATION_CYCLES
OBSERVATION_END_SECONDS = prior.CALIBRATION_END_SECONDS
CLEARANCE_TAIL_SECONDS = 10.0
RUN_END_SECONDS = OBSERVATION_END_SECONDS + CLEARANCE_TAIL_SECONDS
STEPS_PER_RUN = round(RUN_END_SECONDS / STEP_SECONDS)

GREEN_SECONDS = prior.CALIBRATION_GREEN_SECONDS
RUN_COUNT = len(GREEN_SECONDS)
MAXIMUM_SUMO_STEPS = RUN_COUNT * STEPS_PER_RUN
MAXIMUM_SIGNAL_COMMANDS = MAXIMUM_SUMO_STEPS
MAXIMUM_SIGNAL_READBACKS = MAXIMUM_SUMO_STEPS
MAXIMUM_CYCLE_START_SAMPLES = RUN_COUNT * OBSERVATION_CYCLES
MAXIMUM_PLANNED_VEHICLE_PASSAGES = RUN_COUNT * mapping.SOURCE_VEHICLE_COUNT
MAXIMUM_ACTIVE_VEHICLE_STATE_OBSERVATIONS = (
    RUN_COUNT * STEPS_PER_RUN * mapping.SOURCE_VEHICLE_COUNT
)

TARGET_SERVICE_VEHICLES_PER_CYCLE_BY_PHI = (
    prior.TARGET_SERVICE_VEHICLES_PER_CYCLE_BY_PHI
)

APPROACH_LANE_ID = mapping.APPROACH_LANE_ID
PRIMARY_EXIT_LANE_ID = f"{mapping.PRIMARY_EDGE_ID}_0"
RETURN_EXIT_LANE_ID = f"{mapping.RETURN_EDGE_ID}_0"
TLS_ID = mapping.TLS_ID


class EnvelopeSide(str, Enum):
    LOWER = "LOWER"
    UPPER = "UPPER"


@dataclass(frozen=True)
class CalibrationPoint:
    primary_green_seconds: float

    def __post_init__(self) -> None:
        if self.primary_green_seconds not in GREEN_SECONDS:
            raise ValueError("green duration is outside the frozen 21-point grid")

    @property
    def point_id(self) -> str:
        return f"g{round(self.primary_green_seconds / STEP_SECONDS):02d}"


def calibration_points() -> tuple[CalibrationPoint, ...]:
    """Return the complete fresh execution order; zero remains analytic."""

    return tuple(CalibrationPoint(value) for value in GREEN_SECONDS)


def calibration_plain_xml_assets() -> dict[str, str]:
    """Return the unchanged yellow-bearing all-PRIMARY saturation assets."""

    return prior.calibration_plain_xml_assets()


def commanded_signal_state(
    absolute_time_seconds: float, primary_green_seconds: float
) -> str:
    """Return the warm-up, observation, or clearance-tail signal state."""

    if absolute_time_seconds < 0.0:
        raise ValueError("simulation time must be nonnegative")
    if absolute_time_seconds < WARMUP_SECONDS - 1e-12:
        return "Gr"
    if absolute_time_seconds < OBSERVATION_END_SECONDS - 1e-12:
        return prior.signal_state(
            absolute_time_seconds - WARMUP_SECONDS,
            primary_green_seconds,
        )
    # The tail cannot add a measured passage; it only lets an admitted vehicle
    # finish traversing C's explicit internal lane.
    return "Gr"


def in_observation_window(time_seconds: float) -> bool:
    """Use the same post-step, left-open/right-closed window as the old runner."""

    return WARMUP_SECONDS < time_seconds <= OBSERVATION_END_SECONDS + 1e-9


def classify_primary_transition(
    previous_lane_id: str | None,
    current_lane_id: str,
    primary_internal_lane_id: str,
) -> str | None:
    """Classify an observed stop-line entry or completed PRIMARY traversal."""

    if (
        previous_lane_id == APPROACH_LANE_ID
        and current_lane_id == primary_internal_lane_id
    ):
        return "PRIMARY_INTERNAL_ENTRY"
    if (
        previous_lane_id == primary_internal_lane_id
        and current_lane_id == PRIMARY_EXIT_LANE_ID
    ):
        return "PRIMARY_EXIT_COMPLETION"
    return None


def next_passage_key(
    vehicle_id: str, entry_count_by_vehicle: MutableMapping[str, int]
) -> tuple[str, int]:
    """Assign an ordinal so repeated passages cannot collapse by vehicle ID."""

    ordinal = int(entry_count_by_vehicle.get(vehicle_id, 0)) + 1
    entry_count_by_vehicle[vehicle_id] = ordinal
    return vehicle_id, ordinal


def _validate_fresh_observations(
    observations: Sequence[Mapping[str, Any]],
) -> None:
    expected = {point.point_id for point in calibration_points()}
    by_id = {str(row.get("point_id")): row for row in observations}
    if len(by_id) != len(observations) or set(by_id) != expected:
        raise ValueError("the complete unique fresh 21-point calibration is required")
    for point in calibration_points():
        row = by_id[point.point_id]
        if row.get("fresh_internal_links_calibration") is not True:
            raise ValueError(f"non-fresh calibration row: {point.point_id}")
        if row.get("passage_measure") != "APPROACH_TO_PRIMARY_INTERNAL_LANE":
            raise ValueError(f"wrong passage measure: {point.point_id}")
        if row.get("technically_valid") is not True:
            raise ValueError(f"technically invalid calibration row: {point.point_id}")
        if int(row.get("road_traffic_physical_warning_count", -1)) != 0:
            raise ValueError(f"traffic warning at calibration row: {point.point_id}")
        if int(row.get("primary_internal_entries", -1)) != int(
            row.get("completed_observed_primary_passages", -2)
        ):
            raise ValueError(f"incomplete internal passage account: {point.point_id}")
    ordered_passage_counts = [
        int(by_id[point.point_id]["primary_internal_entries"])
        for point in calibration_points()
    ]
    for previous, current, point in zip(
        ordered_passage_counts,
        ordered_passage_counts[1:],
        calibration_points()[1:],
    ):
        if current < previous:
            raise ValueError(
                "nonmonotone internal-links service staircase at "
                f"{point.point_id}"
            )


def select_observed_service_brackets(
    observations: Sequence[Mapping[str, Any]],
) -> dict[float, dict[EnvelopeSide, Mapping[str, Any]]]:
    """Select strict result-blind brackets from only the fresh 21 rows."""

    _validate_fresh_observations(observations)
    selected_prior = prior.select_observed_service_brackets(observations)
    selected = {
        phi: {
            EnvelopeSide.LOWER: rows[prior.EnvelopeSide.LOWER],
            EnvelopeSide.UPPER: rows[prior.EnvelopeSide.UPPER],
        }
        for phi, rows in selected_prior.items()
    }
    for phi, rows in selected.items():
        lower_green = float(rows[EnvelopeSide.LOWER]["primary_green_seconds"])
        upper_green = float(rows[EnvelopeSide.UPPER]["primary_green_seconds"])
        if not lower_green < upper_green:
            raise AssertionError(
                f"ordered service bracket invariant failed for phi={phi}"
            )
    return selected


def assess_complete_calibration(
    observations: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return the bounded calibration outcome without authorizing propagation."""

    try:
        selected = select_observed_service_brackets(observations)
    except ValueError as error:
        return {
            "status": "INTERNAL_LINKS_SERVICE_CALIBRATION_FAILED",
            "reason": str(error),
            "passed": False,
            "service_brackets_available": False,
            "event_propagation_authorized": False,
            "claim_authorized": False,
            "selected_service_brackets": {},
        }
    return {
        "status": "INTERNAL_LINKS_SERVICE_CALIBRATION_CHARACTERIZED",
        "reason": "FRESH_STRICT_SERVICE_BRACKETS_AVAILABLE",
        "passed": True,
        "service_brackets_available": True,
        "event_propagation_authorized": False,
        "claim_authorized": False,
        "selected_service_brackets": {
            f"{phi:.1f}": {
                side.value: dict(row) for side, row in rows.items()
            }
            for phi, rows in selected.items()
        },
    }


def grid_rationale() -> dict[str, Any]:
    """Expose the pre-result reason for retaining the existing 21-point grid."""

    nominal_space_headway_seconds = (
        5.0 + 7.0
    ) / mapping.FREE_FLOW_SPEED_MPS
    return {
        "decision": "RETAIN_21_POINT_GRID",
        "green_start_seconds": GREEN_SECONDS[0],
        "green_end_seconds": GREEN_SECONDS[-1],
        "green_increment_seconds": STEP_SECONDS,
        "point_count": RUN_COUNT,
        "target_service_vehicles_per_cycle": sorted(
            TARGET_SERVICE_VEHICLES_PER_CYCLE_BY_PHI.values()
        ),
        "nominal_space_headway_seconds": nominal_space_headway_seconds,
        "post_result_extension_allowed": False,
    }


def planned_budget() -> dict[str, int]:
    return {
        "sumo_version_probe_invocations": 1,
        "netconvert_version_probe_invocations": 1,
        "network_compilation_invocations": 1,
        "traffic_run_count": RUN_COUNT,
        "sumo_steps": MAXIMUM_SUMO_STEPS,
        "signal_commands": MAXIMUM_SIGNAL_COMMANDS,
        "signal_readbacks": MAXIMUM_SIGNAL_READBACKS,
        "cycle_start_saturation_samples": MAXIMUM_CYCLE_START_SAMPLES,
        "planned_vehicle_passage_records": MAXIMUM_PLANNED_VEHICLE_PASSAGES,
        "active_vehicle_state_observations_upper_bound": (
            MAXIMUM_ACTIVE_VEHICLE_STATE_OBSERVATIONS
        ),
    }


if RUN_COUNT != 21 or STEPS_PER_RUN != 6550:
    raise AssertionError("the fresh calibration budget is not the reviewed 21x6550")
if not math.isclose(GREEN_SECONDS[-1], 4.2, abs_tol=1e-12):
    raise AssertionError("the prospective green grid must end at 4.2 seconds")


__all__ = [
    "APPROACH_LANE_ID",
    "CalibrationPoint",
    "CLEARANCE_TAIL_SECONDS",
    "DESIGN_ID",
    "EnvelopeSide",
    "GREEN_SECONDS",
    "MAXIMUM_ACTIVE_VEHICLE_STATE_OBSERVATIONS",
    "MAXIMUM_SIGNAL_COMMANDS",
    "MAXIMUM_SIGNAL_READBACKS",
    "MAXIMUM_SUMO_STEPS",
    "OBSERVATION_CYCLES",
    "OBSERVATION_END_SECONDS",
    "PRIMARY_EXIT_LANE_ID",
    "REQUIRED_SERVER_ACKNOWLEDGEMENT",
    "REQUIRED_SUMO_HOME",
    "RETURN_EXIT_LANE_ID",
    "RUN_COUNT",
    "RUN_END_SECONDS",
    "STEPS_PER_RUN",
    "STEP_SECONDS",
    "TLS_ID",
    "WARMUP_SECONDS",
    "YELLOW_SECONDS",
    "assess_complete_calibration",
    "calibration_plain_xml_assets",
    "calibration_points",
    "classify_primary_transition",
    "commanded_signal_state",
    "grid_rationale",
    "in_observation_window",
    "next_passage_key",
    "planned_budget",
    "select_observed_service_brackets",
]
