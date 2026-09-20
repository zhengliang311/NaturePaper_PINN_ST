"""Single-factor SUMO witness with junction internal links enabled.

The module is SUMO-free.  It reuses the frozen phi=0.5 physical-witness
traffic contract and changes only the netconvert representation of junctions:
the former ``--no-internal-links true`` option is omitted, restoring SUMO's
default internal lanes.
"""

from __future__ import annotations

from typing import Any, Collection, Mapping, Sequence

from cascade_pinn.sumo import event_propagation_physical_recalibration_v01 as baseline
from cascade_pinn.sumo import event_propagation_witness_context_probe_v01 as context


DESIGN_ID = "M_CORE_EVENT_PROPAGATION_INTERNAL_LINKS_WITNESS_V01"
REQUIRED_SERVER_ACKNOWLEDGEMENT = (
    "RUN_M_CORE_INTERNAL_LINKS_WITNESS_ON_DECLARED_LINUX_SERVER"
)
REQUIRED_SUMO_HOME = context.REQUIRED_SUMO_HOME

STEP_SECONDS = context.STEP_SECONDS
PLANNED_FEEDBACK_SHARE = context.PLANNED_FEEDBACK_SHARE
PRIMARY_GREEN_SECONDS = context.PRIMARY_GREEN_SECONDS
YELLOW_SECONDS = context.YELLOW_SECONDS
RUN_END_SECONDS = context.RUN_END_SECONDS
MAXIMUM_RUN_COUNT = 1
MAXIMUM_SUMO_STEPS = context.MAXIMUM_SUMO_STEPS

DIAGNOSTIC_WINDOW_START_SECONDS = context.DIAGNOSTIC_WINDOW_START_SECONDS
DIAGNOSTIC_WINDOW_END_SECONDS = context.DIAGNOSTIC_WINDOW_END_SECONDS
DIAGNOSTIC_SAMPLE_COUNT = context.DIAGNOSTIC_SAMPLE_COUNT
TARGET_VEHICLE_ID = context.TARGET_VEHICLE_ID
NEAR_A_DISTANCE_METERS = context.NEAR_A_DISTANCE_METERS
LEADER_LOOKAHEAD_METERS = context.LEADER_LOOKAHEAD_METERS
JUNCTION_FOE_LOOKAHEAD_METERS = 100.0

OFFICIAL_INTERNAL_LINKS_DOCUMENTATION = (
    "https://eclipse.dev/sumo/docs/Simulation/Intersections.html#internal-links"
)
R2_TARGET_TO_LEADER_TRACI_GAP_M = -6.069895159931129
FROZEN_MINIMUM_GAP_M = 7.0
R2_TARGET_TO_LEADER_PHYSICAL_NET_DISTANCE_M = (
    R2_TARGET_TO_LEADER_TRACI_GAP_M + FROZEN_MINIMUM_GAP_M
)
R2_UPSTREAM_LEADER_FORWARD_GAP_M = 68.0


def network_plain_xml_assets() -> dict[str, str]:
    """Return the exact r2 witness assets; compilation is the sole change."""

    return baseline.network_plain_xml_assets(PLANNED_FEEDBACK_SHARE)


def build_vehicle_plans():
    """Return the exact 75-source/75-return r2 roster."""

    return baseline.build_vehicle_plans(PLANNED_FEEDBACK_SHARE)


def expected_diagnostic_sample_times() -> tuple[float, ...]:
    return context.expected_diagnostic_sample_times()


def in_diagnostic_window(time_seconds: float) -> bool:
    return context.in_diagnostic_window(time_seconds)


def signed_distance_to_a_m(
    lane_id: str, lane_position_m: float, lane_length_m: float
) -> float | None:
    return context.signed_distance_to_a_m(
        lane_id, lane_position_m, lane_length_m
    )


normalize_leader = context.normalize_leader
normalize_next_a_link = context.normalize_next_a_link


def normalize_junction_foes(
    rows: Sequence[Sequence[Any]],
) -> list[dict[str, Any]]:
    """Normalize SUMO 1.25 ``vehicle.getJunctionFoes`` nine-field rows."""

    normalized: list[dict[str, Any]] = []
    for row in rows:
        if len(row) != 9:
            raise ValueError(
                "getJunctionFoes returned a non-SUMO-1.25 nine-field tuple"
            )
        normalized.append(
            {
                "foe_vehicle_id": str(row[0]),
                "ego_distance_m": float(row[1]),
                "foe_distance_m": float(row[2]),
                "ego_exit_distance_m": float(row[3]),
                "foe_exit_distance_m": float(row[4]),
                "ego_lane_id": str(row[5]),
                "foe_lane_id": str(row[6]),
                "ego_response": bool(row[7]),
                "foe_response": bool(row[8]),
            }
        )
    return normalized


def internal_entry_source(previous_lane_id: str | None) -> str | None:
    """Map an observed external-to-internal A transition to its entry."""

    if previous_lane_id == "SOURCE_0":
        return "SOURCE"
    if previous_lane_id == "RETURN_IN_0":
        return "RETURN_IN"
    return None


def current_internal_passage_owner(
    previous_lane_id: str | None,
    current_lane_id: str,
    previous_owner: str | None,
    a_internal_lane_ids: Collection[str],
) -> str | None:
    """Return the input that owns the vehicle's current passage through A."""

    if current_lane_id not in a_internal_lane_ids:
        return None
    entry = internal_entry_source(previous_lane_id)
    return entry if entry is not None else previous_owner


def assess_witness(result: Mapping[str, Any]) -> dict[str, Any]:
    """Apply the frozen technical success criteria without authorizing calibration."""

    diagnostics = result.get("diagnostics", {})
    state_counts = result.get("commanded_signal_state_step_counts")
    usage = result.get("A_internal_lane_distinct_vehicle_counts_by_input", {})
    samples = result.get("diagnostic_window", {}).get("samples", ())
    sample_times = tuple(
        round(float(sample.get("time_seconds", -1.0)), 10) for sample in samples
    )
    checks = {
        "one_run_1000_steps": int(result.get("executed_simulation_steps", -1))
        == MAXIMUM_SUMO_STEPS,
        "exact_diagnostic_window": int(result.get("diagnostic_sample_count", -1))
        == DIAGNOSTIC_SAMPLE_COUNT
        and sample_times == expected_diagnostic_sample_times(),
        "A_internal_lanes_exist": int(result.get("A_internal_lane_count", 0)) > 0,
        "SOURCE_uses_A_internal_lane": int(usage.get("SOURCE", 0)) > 0,
        "RETURN_IN_uses_A_internal_lane": int(usage.get("RETURN_IN", 0)) > 0,
        "zero_road_traffic_warning": int(
            diagnostics.get("road_traffic_physical_warning_count", -1)
        )
        == 0,
        "zero_error": int(diagnostics.get("error_line_count", -1)) == 0,
        "zero_fatal": int(diagnostics.get("fatal_line_count", -1)) == 0,
        "zero_collision": int(result.get("collision_vehicle_count", -1)) == 0,
        "zero_teleport": int(result.get("teleport_vehicle_count", -1)) == 0,
        "ledger_closed": int(result.get("maximum_vehicle_ledger_residual", -1))
        == 0,
        "signal_readback_exact": int(
            result.get("signal_readback_mismatch_count", -1)
        )
        == 0,
        "signal_state_counts_exact": state_counts
        == {"GG": 100, "Gy": 200, "Gr": 700},
    }
    passed = all(checks.values())
    return {
        "status": (
            "INTERNAL_LINKS_WITNESS_TECHNICALLY_ADMISSIBLE"
            if passed
            else "INTERNAL_LINKS_WITNESS_FAILED"
        ),
        "passed": passed,
        "checks": checks,
        "fresh_service_calibration_design_authorized": passed,
        "service_calibration_execution_authorized": False,
        "claim_authorized": False,
    }


def planned_budget() -> dict[str, int]:
    return {"run_count": MAXIMUM_RUN_COUNT, "sumo_steps": MAXIMUM_SUMO_STEPS}


__all__ = [
    "DESIGN_ID",
    "DIAGNOSTIC_SAMPLE_COUNT",
    "DIAGNOSTIC_WINDOW_END_SECONDS",
    "DIAGNOSTIC_WINDOW_START_SECONDS",
    "FROZEN_MINIMUM_GAP_M",
    "LEADER_LOOKAHEAD_METERS",
    "JUNCTION_FOE_LOOKAHEAD_METERS",
    "MAXIMUM_RUN_COUNT",
    "MAXIMUM_SUMO_STEPS",
    "NEAR_A_DISTANCE_METERS",
    "OFFICIAL_INTERNAL_LINKS_DOCUMENTATION",
    "PLANNED_FEEDBACK_SHARE",
    "PRIMARY_GREEN_SECONDS",
    "R2_TARGET_TO_LEADER_PHYSICAL_NET_DISTANCE_M",
    "R2_TARGET_TO_LEADER_TRACI_GAP_M",
    "R2_UPSTREAM_LEADER_FORWARD_GAP_M",
    "REQUIRED_SERVER_ACKNOWLEDGEMENT",
    "REQUIRED_SUMO_HOME",
    "RUN_END_SECONDS",
    "STEP_SECONDS",
    "TARGET_VEHICLE_ID",
    "YELLOW_SECONDS",
    "assess_witness",
    "build_vehicle_plans",
    "expected_diagnostic_sample_times",
    "in_diagnostic_window",
    "current_internal_passage_owner",
    "internal_entry_source",
    "network_plain_xml_assets",
    "normalize_junction_foes",
    "normalize_leader",
    "normalize_next_a_link",
    "planned_budget",
    "signed_distance_to_a_m",
]
