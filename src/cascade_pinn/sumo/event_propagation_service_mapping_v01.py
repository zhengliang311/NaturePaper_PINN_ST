"""Result-blind SUMO service characterization for the shared C approach.

The module generates plain XML but never imports SUMO or TraCI.  A server
runner measures PRIMARY stop-line crossings for the complete 0.2 s green-time
grid and passes only compact observations to :func:`select_service_programs`.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

DESIGN_ID = "M_CORE_EVENT_PROPAGATION_SUMO_SERVICE_MAPPING_V01"
STEP_SECONDS = 0.2
SERVICE_CYCLE_SECONDS = 10.0
WARMUP_SECONDS = 100.0
OBSERVATION_CYCLES = 120
OBSERVATION_SECONDS = SERVICE_CYCLE_SECONDS * OBSERVATION_CYCLES
RUN_END_SECONDS = WARMUP_SECONDS + OBSERVATION_SECONDS
SOURCE_DEPARTURE_END_SECONDS = 1280.0
SOURCE_HEADWAY_SECONDS = 0.2
SOURCE_VEHICLE_COUNT = 6400
RANDOM_SEED = 20260913

FREE_FLOW_SPEED_MPS = 5.0
JAM_DENSITY_VEHICLES_PER_M = 1.0 / 12.0
STOPPED_SPEED_MPS = 0.1
APPROACH_LANE_ID = "APPROACH_0"
PRIMARY_EDGE_ID = "PRIMARY_EXIT"
RETURN_EDGE_ID = "RETURN_EXIT"
TLS_ID = "C"

TARGET_FEEDBACK_SHARES = (0.0, 0.5)
PRE_EVENT_DENSITY_FRACTIONS = (0.3, 0.4)
EVENT_MINIMUM_SERVICE_RATIOS = (0.5, 0.0)
EVENT_PLATFORM_CYCLES = 8
EVENT_RECOVERY_CYCLES = 8
GREEN_DURATIONS_SECONDS = tuple(
    round(step * STEP_SECONDS, 10)
    for step in range(int(SERVICE_CYCLE_SECONDS / STEP_SECONDS) + 1)
)


@dataclass(frozen=True)
class MappingPoint:
    """One all-PRIMARY saturated signal programme."""

    primary_green_seconds: float

    def __post_init__(self) -> None:
        if self.primary_green_seconds not in GREEN_DURATIONS_SECONDS:
            raise ValueError("primary_green_seconds is outside the fixed 0.2 s grid")

    @property
    def point_id(self) -> str:
        green_steps = round(self.primary_green_seconds / STEP_SECONDS)
        return f"g{green_steps:02d}"


def mapping_points() -> tuple[MappingPoint, ...]:
    """Return the complete result-blind execution order."""

    return tuple(MappingPoint(green) for green in GREEN_DURATIONS_SECONDS)


def primary_target_rate(planned_feedback_share: float, density_fraction: float) -> float:
    """Scale the CTM stationary PRIMARY flow to vehicles per second."""

    if planned_feedback_share not in TARGET_FEEDBACK_SHARES:
        raise ValueError("unknown planned feedback share")
    if density_fraction not in PRE_EVENT_DENSITY_FRACTIONS:
        raise ValueError("unknown pre-event density fraction")
    return (
        (1.0 - planned_feedback_share)
        * density_fraction
        * FREE_FLOW_SPEED_MPS
        * JAM_DENSITY_VEHICLES_PER_M
    )


def planned_movements() -> tuple[str, ...]:
    """Return the all-PRIMARY demand used to measure movement capacity once."""

    return ("PRIMARY",) * SOURCE_VEHICLE_COUNT


def signal_state(time_seconds: float, primary_green_seconds: float) -> str:
    """Return RETURN/PRIMARY states for the interval starting at ``time_seconds``."""

    MappingPoint(primary_green_seconds)
    if time_seconds < WARMUP_SECONDS:
        return "Gr"
    position = round((time_seconds - WARMUP_SECONDS) % SERVICE_CYCLE_SECONDS, 10)
    return "GG" if position < primary_green_seconds - 1e-12 else "Gr"


def _serialize_xml(root: ET.Element) -> str:
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        root, encoding="unicode", short_empty_elements=True
    ) + "\n"


def _nodes_xml() -> str:
    root = ET.Element("nodes")
    for node_id, x, y, node_type in (
        ("SOURCE", -400.0, 0.0, "dead_end"),
        (TLS_ID, 0.0, 0.0, "traffic_light"),
        ("PRIMARY_SINK", 100.0, 20.0, "dead_end"),
        ("RETURN_SINK", 100.0, -20.0, "dead_end"),
    ):
        ET.SubElement(root, "node", id=node_id, x=str(x), y=str(y), type=node_type)
    return _serialize_xml(root)


def _edges_xml() -> str:
    root = ET.Element("edges")
    for edge_id, source, target, length in (
        ("APPROACH", "SOURCE", TLS_ID, 400.0),
        (PRIMARY_EDGE_ID, TLS_ID, "PRIMARY_SINK", 100.0),
        (RETURN_EDGE_ID, TLS_ID, "RETURN_SINK", 100.0),
    ):
        ET.SubElement(
            root,
            "edge",
            id=edge_id,
            **{
                "from": source,
                "to": target,
                "priority": "3",
                "numLanes": "1",
                "speed": str(FREE_FLOW_SPEED_MPS),
                "length": str(length),
                "allow": "passenger",
            },
        )
    return _serialize_xml(root)


def _connections_xml() -> str:
    root = ET.Element("connections")
    ET.SubElement(
        root,
        "connection",
        **{
            "from": "APPROACH",
            "to": RETURN_EDGE_ID,
            "fromLane": "0",
            "toLane": "0",
            "tl": TLS_ID,
            "linkIndex": "0",
        },
    )
    ET.SubElement(
        root,
        "connection",
        **{
            "from": "APPROACH",
            "to": PRIMARY_EDGE_ID,
            "fromLane": "0",
            "toLane": "0",
            "tl": TLS_ID,
            "linkIndex": "1",
        },
    )
    return _serialize_xml(root)


def _tls_xml() -> str:
    root = ET.Element("additional")
    logic = ET.SubElement(
        root,
        "tlLogic",
        id=TLS_ID,
        type="static",
        programID="baseline",
        offset="0",
    )
    ET.SubElement(logic, "phase", duration="100000", state="Gr")
    return _serialize_xml(root)


def _routes_xml() -> str:
    root = ET.Element("routes")
    ET.SubElement(
        root,
        "vType",
        id="deterministic_passenger",
        vClass="passenger",
        carFollowModel="Krauss",
        length="5.0",
        minGap="7.0",
        tau="0.6",
        sigma="0.0",
        accel="2.0",
        decel="4.5",
        emergencyDecel="9.0",
        maxSpeed="5.0",
        speedFactor="1.0",
        speedDev="0.0",
        laneChangeModel="LC2013",
        lcStrategic="1.0",
        lcCooperative="1.0",
        lcSpeedGain="0.0",
        lcKeepRight="0.0",
    )
    ET.SubElement(root, "route", id="primary_route", edges="APPROACH PRIMARY_EXIT")
    for index, _movement in enumerate(planned_movements()):
        ET.SubElement(
            root,
            "vehicle",
            id=f"passage_{index + 1:05d}",
            type="deterministic_passenger",
            route="primary_route",
            depart=f"{index * SOURCE_HEADWAY_SECONDS:.1f}",
            departLane="best",
            departSpeed="max",
        )
    return _serialize_xml(root)


def _sumocfg_xml() -> str:
    root = ET.Element("configuration")
    inputs = ET.SubElement(root, "input")
    ET.SubElement(inputs, "net-file", value="network.net.xml")
    ET.SubElement(inputs, "route-files", value="routes.rou.xml")
    times = ET.SubElement(root, "time")
    ET.SubElement(times, "begin", value="0")
    ET.SubElement(times, "end", value=str(RUN_END_SECONDS))
    ET.SubElement(times, "step-length", value=str(STEP_SECONDS))
    random_numbers = ET.SubElement(root, "random_number")
    ET.SubElement(random_numbers, "seed", value=str(RANDOM_SEED))
    return _serialize_xml(root)


def plain_xml_assets() -> dict[str, str]:
    """Generate the six plain XML inputs for all-PRIMARY characterization."""

    return {
        "nodes.nod.xml": _nodes_xml(),
        "edges.edg.xml": _edges_xml(),
        "connections.con.xml": _connections_xml(),
        "tls.tll.xml": _tls_xml(),
        "routes.rou.xml": _routes_xml(),
        "mapping.sumocfg": _sumocfg_xml(),
    }


def _mapping_hold(reason: str, **details: Any) -> dict[str, Any]:
    return {
        "status": "HOLD",
        "reason": reason,
        "service_programs": [],
        **details,
    }


def _nearest_rate_point(
    candidates: Sequence[Mapping[str, Any]], target_rate: float
) -> Mapping[str, Any]:
    return min(
        candidates,
        key=lambda row: (
            abs(float(row["primary_rate_veh_per_s"]) - target_rate),
            float(row["primary_green_seconds"]),
        ),
    )


def _uniform_eight_cycle_sequence(
    low_green: float, high_green: float, high_cycle_count: int
) -> tuple[float, ...]:
    """Distribute high-green cycles deterministically over an eight-cycle block."""

    if not 0 <= high_cycle_count <= 8:
        raise ValueError("high_cycle_count must lie between zero and eight")
    return tuple(
        high_green
        if ((index + 1) * high_cycle_count) // 8
        > (index * high_cycle_count) // 8
        else low_green
        for index in range(8)
    )


def _target_schedule(
    candidates: Sequence[Mapping[str, Any]],
    *,
    target_rate: float,
    tolerance: float,
    require_at_or_above: bool,
) -> dict[str, Any] | None:
    """Prefer one measured green, then an adjacent-green eight-cycle mixture."""

    if require_at_or_above:
        single_pool = [
            row
            for row in candidates
            if float(row["primary_rate_veh_per_s"]) >= target_rate - 1e-15
        ]
        single = (
            min(
                single_pool,
                key=lambda row: (
                    float(row["primary_rate_veh_per_s"]) - target_rate,
                    float(row["primary_green_seconds"]),
                ),
            )
            if single_pool
            else None
        )
    else:
        single = _nearest_rate_point(candidates, target_rate) if candidates else None
    if single is not None:
        single_rate = float(single["primary_rate_veh_per_s"])
        error = single_rate - target_rate
        if (not require_at_or_above or error >= -1e-15) and abs(error) <= tolerance:
            green = float(single["primary_green_seconds"])
            return {
                "selection": "CONSTANT_MEASURED_GREEN",
                "source_point_ids": [single["point_id"]],
                "green_seconds_by_cycle": [green] * 8,
                "predicted_rate_veh_per_s": single_rate,
                "target_rate_veh_per_s": target_rate,
                "predicted_rate_error_veh_per_s": error,
                "requires_additional_direct_rate_validation": False,
            }

    mixtures: list[
        tuple[float, float, float, int, Mapping[str, Any], Mapping[str, Any]]
    ] = []
    ordered = sorted(candidates, key=lambda row: float(row["primary_green_seconds"]))
    for low, high in zip(ordered, ordered[1:], strict=False):
        low_green = float(low["primary_green_seconds"])
        high_green = float(high["primary_green_seconds"])
        if not math.isclose(high_green - low_green, STEP_SECONDS, abs_tol=1e-12):
            continue
        low_rate = float(low["primary_rate_veh_per_s"])
        high_rate = float(high["primary_rate_veh_per_s"])
        if not min(low_rate, high_rate) <= target_rate <= max(low_rate, high_rate):
            continue
        for high_count in range(1, 8):
            predicted = ((8 - high_count) * low_rate + high_count * high_rate) / 8
            error = predicted - target_rate
            if require_at_or_above and error < -1e-15:
                continue
            mixtures.append(
                (abs(error), high_green, low_green, high_count, low, high)
            )
    if not mixtures:
        return None
    _absolute_error, _high_green, _low_green, high_count, low, high = min(mixtures)
    low_rate = float(low["primary_rate_veh_per_s"])
    high_rate = float(high["primary_rate_veh_per_s"])
    predicted = ((8 - high_count) * low_rate + high_count * high_rate) / 8
    error = predicted - target_rate
    if abs(error) > tolerance + 1e-15:
        return None
    low_green = float(low["primary_green_seconds"])
    high_green = float(high["primary_green_seconds"])
    return {
        "selection": "EIGHT_CYCLE_ADJACENT_GREEN_INTERLEAVE",
        "source_point_ids": [low["point_id"], high["point_id"]],
        "green_seconds_by_cycle": list(
            _uniform_eight_cycle_sequence(low_green, high_green, high_count)
        ),
        "predicted_rate_veh_per_s": predicted,
        "target_rate_veh_per_s": target_rate,
        "predicted_rate_error_veh_per_s": error,
        "requires_additional_direct_rate_validation": True,
    }


def _nondecreasing_recovery_schedule(
    candidates: Sequence[Mapping[str, Any]], target_rates: Sequence[float]
) -> tuple[Mapping[str, Any], ...] | None:
    """Minimize total midpoint-rate error over nondecreasing green durations."""

    if not candidates:
        return None
    ordered = tuple(
        sorted(candidates, key=lambda row: float(row["primary_green_seconds"]))
    )
    states = [
        (abs(float(row["primary_rate_veh_per_s"]) - target_rates[0]), (index,))
        for index, row in enumerate(ordered)
    ]
    for target in target_rates[1:]:
        next_states: list[tuple[float, tuple[int, ...]]] = []
        for index, row in enumerate(ordered):
            prior_cost, prior_path = min(states[: index + 1])
            next_states.append(
                (
                    prior_cost
                    + abs(float(row["primary_rate_veh_per_s"]) - target),
                    prior_path + (index,),
                )
            )
        states = next_states
    _cost, indices = min(states)
    return tuple(ordered[index] for index in indices)


def select_service_programs(
    observations: Sequence[Mapping[str, Any]],
    *,
    absolute_rate_tolerance_veh_per_s: float,
    relative_rate_tolerance: float,
    cumulative_deficit_absolute_tolerance_vehicles: float,
    cumulative_deficit_relative_tolerance: float,
) -> dict[str, Any]:
    """Freeze candidate programmes; direct composite validation remains separate."""

    expected_ids = {point.point_id for point in mapping_points()}
    by_id: dict[str, Mapping[str, Any]] = {}
    for row in observations:
        point_id = str(row.get("point_id", ""))
        if point_id in by_id:
            return _mapping_hold("DUPLICATE_OBSERVATION", point_id=point_id)
        by_id[point_id] = row
    if set(by_id) != expected_ids:
        return _mapping_hold(
            "INCOMPLETE_OBSERVATION_GRID",
            missing_point_ids=sorted(expected_ids - set(by_id)),
            unexpected_point_ids=sorted(set(by_id) - expected_ids),
        )
    valid_candidates = sorted(
        (row for row in by_id.values() if row.get("technically_valid") is True),
        key=lambda row: float(row["primary_green_seconds"]),
    )
    zero_rows = [
        row
        for row in valid_candidates
        if math.isclose(float(row["primary_green_seconds"]), 0.0, abs_tol=1e-12)
    ]
    if not zero_rows:
        return _mapping_hold("ZERO_GREEN_POINT_UNAVAILABLE")
    if int(zero_rows[0]["primary_crossings"]) != 0:
        return _mapping_hold("ZERO_GREEN_PRIMARY_PASSAGE")

    programmes: list[dict[str, Any]] = []
    direct_validations: list[dict[str, Any]] = []
    for phi in TARGET_FEEDBACK_SHARES:
        for delta in PRE_EVENT_DENSITY_FRACTIONS:
            nominal_baseline = primary_target_rate(phi, delta)
            baseline_tolerance = max(
                absolute_rate_tolerance_veh_per_s,
                relative_rate_tolerance * nominal_baseline,
            )
            baseline = _target_schedule(
                valid_candidates,
                target_rate=nominal_baseline,
                tolerance=baseline_tolerance,
                require_at_or_above=True,
            )
            if baseline is None:
                return _mapping_hold(
                    "BASELINE_CAPACITY_TARGET_UNAVAILABLE",
                    planned_feedback_share=phi,
                    density_fraction=delta,
                    target_rate_veh_per_s=nominal_baseline,
                    tolerance_veh_per_s=baseline_tolerance,
                )

            half_target = 0.5 * nominal_baseline
            half_tolerance = max(
                absolute_rate_tolerance_veh_per_s,
                relative_rate_tolerance * half_target,
            )
            half = _target_schedule(
                valid_candidates,
                target_rate=half_target,
                tolerance=half_tolerance,
                require_at_or_above=False,
            )
            if half is None:
                return _mapping_hold(
                    "HALF_SERVICE_TARGET_UNAVAILABLE",
                    planned_feedback_share=phi,
                    density_fraction=delta,
                    target_rate_veh_per_s=half_target,
                    tolerance_veh_per_s=half_tolerance,
                )

            for role, schedule, tolerance, at_or_above in (
                ("baseline", baseline, baseline_tolerance, True),
                ("half", half, half_tolerance, False),
            ):
                if schedule["requires_additional_direct_rate_validation"]:
                    direct_validations.append(
                        {
                            "validation_id": (
                                f"phi{int(phi * 100):03d}_"
                                f"delta{int(delta * 100):02d}_{role}"
                            ),
                            "kind": (
                                "DIRECT_SATURATED_120_CYCLE_REPEATED_"
                                "EIGHT_CYCLE_PROGRAMME"
                            ),
                            "green_seconds_by_cycle": schedule[
                                "green_seconds_by_cycle"
                            ],
                            "target_rate_veh_per_s": schedule[
                                "target_rate_veh_per_s"
                            ],
                            "rate_tolerance_veh_per_s": tolerance,
                            "realized_rate_must_be_at_or_above_target": at_or_above,
                        }
                    )

            baseline_green_max = max(baseline["green_seconds_by_cycle"])
            platform_green_max = max(half["green_seconds_by_cycle"])
            event_programmes: dict[str, Any] = {}
            for minimum_ratio in EVENT_MINIMUM_SERVICE_RATIOS:
                event_id = "PARTIAL" if minimum_ratio == 0.5 else "FULL"
                if minimum_ratio == 0.5:
                    platform = half
                else:
                    platform = {
                        "selection": "CONSTANT_MEASURED_GREEN",
                        "source_point_ids": [zero_rows[0]["point_id"]],
                        "green_seconds_by_cycle": [0.0] * 8,
                        "predicted_rate_veh_per_s": 0.0,
                        "target_rate_veh_per_s": 0.0,
                        "predicted_rate_error_veh_per_s": 0.0,
                        "requires_additional_direct_rate_validation": False,
                    }
                target_rates = [
                    nominal_baseline
                    * (
                        minimum_ratio
                        + (1.0 - minimum_ratio)
                        * ((cycle_index + 0.5) / EVENT_RECOVERY_CYCLES)
                    )
                    for cycle_index in range(EVENT_RECOVERY_CYCLES)
                ]
                lower_green = platform_green_max if minimum_ratio == 0.5 else 0.0
                recovery_candidates = [
                    row
                    for row in valid_candidates
                    if lower_green - 1e-12
                    <= float(row["primary_green_seconds"])
                    <= baseline_green_max + 1e-12
                ]
                recovery = _nondecreasing_recovery_schedule(
                    recovery_candidates, target_rates
                )
                if recovery is None:
                    return _mapping_hold(
                        "RECOVERY_SERVICE_SEARCH_EMPTY",
                        planned_feedback_share=phi,
                        density_fraction=delta,
                        event_id=event_id,
                    )
                recovery_rows = []
                for cycle_index, (target_rate, selected) in enumerate(
                    zip(target_rates, recovery, strict=True)
                ):
                    midpoint_ratio = minimum_ratio + (1.0 - minimum_ratio) * (
                        (cycle_index + 0.5) / EVENT_RECOVERY_CYCLES
                    )
                    selected_rate = float(selected["primary_rate_veh_per_s"])
                    recovery_rows.append(
                        {
                            "cycle_index": cycle_index,
                            "midpoint_service_ratio": midpoint_ratio,
                            "target_rate_veh_per_s": target_rate,
                            "point_id": selected["point_id"],
                            "green_seconds": float(
                                selected["primary_green_seconds"]
                            ),
                            "realized_rate_veh_per_s": selected_rate,
                        }
                    )

                nominal_deficit = nominal_baseline * SERVICE_CYCLE_SECONDS * (
                    EVENT_PLATFORM_CYCLES * (1.0 - minimum_ratio)
                    + EVENT_RECOVERY_CYCLES * (1.0 - minimum_ratio) / 2.0
                )
                predicted_deficit = (
                    (
                        nominal_baseline
                        - float(platform["predicted_rate_veh_per_s"])
                    )
                    * SERVICE_CYCLE_SECONDS
                    * EVENT_PLATFORM_CYCLES
                    + sum(
                        (nominal_baseline - row["realized_rate_veh_per_s"])
                        * SERVICE_CYCLE_SECONDS
                        for row in recovery_rows
                    )
                )
                deficit_tolerance = max(
                    cumulative_deficit_absolute_tolerance_vehicles,
                    cumulative_deficit_relative_tolerance * nominal_deficit,
                )
                if abs(predicted_deficit - nominal_deficit) > deficit_tolerance + 1e-15:
                    return _mapping_hold(
                        "CUMULATIVE_SERVICE_DEFICIT_UNAVAILABLE",
                        planned_feedback_share=phi,
                        density_fraction=delta,
                        event_id=event_id,
                        nominal_deficit_vehicles=nominal_deficit,
                        predicted_deficit_vehicles=predicted_deficit,
                        tolerance_vehicles=deficit_tolerance,
                    )
                event_programmes[event_id] = {
                    "minimum_service_ratio": minimum_ratio,
                    "platform_cycles": EVENT_PLATFORM_CYCLES,
                    "platform_schedule": platform,
                    "recovery_cycles": recovery_rows,
                    "nominal_cumulative_deficit_vehicles": nominal_deficit,
                    "predicted_cumulative_deficit_vehicles": predicted_deficit,
                    "predicted_cumulative_deficit_error_vehicles": predicted_deficit
                    - nominal_deficit,
                    "direct_sequence_validation_required": True,
                }
                direct_validations.append(
                    {
                        "validation_id": (
                            f"phi{int(phi * 100):03d}_delta{int(delta * 100):02d}_"
                            f"{event_id.lower()}"
                        ),
                        "kind": "DIRECT_SATURATED_16_CYCLE_EVENT_PROGRAMME",
                        "platform_green_seconds_by_cycle": platform[
                            "green_seconds_by_cycle"
                        ],
                        "recovery_green_seconds_by_cycle": [
                            row["green_seconds"] for row in recovery_rows
                        ],
                        "nominal_cumulative_deficit_vehicles": nominal_deficit,
                        "deficit_tolerance_vehicles": deficit_tolerance,
                    }
                )

            programmes.append(
                {
                    "planned_feedback_share": phi,
                    "density_fraction": delta,
                    "nominal_baseline_rate_veh_per_s": nominal_baseline,
                    "baseline_schedule": baseline,
                    "half_service_target_rate_veh_per_s": half_target,
                    "half_service_schedule": half,
                    "event_programmes": event_programmes,
                }
            )

    return {
        "status": "CHARACTERIZED",
        "reason": "CANDIDATE_PROGRAMMES_REQUIRE_DIRECT_SERVER_SEQUENCE_VALIDATION",
        "unused_technically_invalid_point_ids": sorted(
            point_id
            for point_id, row in by_id.items()
            if row.get("technically_valid") is not True
        ),
        "service_programs": programmes,
        "required_direct_sequence_validations": direct_validations,
        "authorizes_event_propagation_matrix": False,
    }


__all__ = [
    "APPROACH_LANE_ID",
    "DESIGN_ID",
    "EVENT_MINIMUM_SERVICE_RATIOS",
    "EVENT_PLATFORM_CYCLES",
    "EVENT_RECOVERY_CYCLES",
    "GREEN_DURATIONS_SECONDS",
    "MappingPoint",
    "OBSERVATION_CYCLES",
    "OBSERVATION_SECONDS",
    "TARGET_FEEDBACK_SHARES",
    "PRE_EVENT_DENSITY_FRACTIONS",
    "PRIMARY_EDGE_ID",
    "RETURN_EDGE_ID",
    "RUN_END_SECONDS",
    "SERVICE_CYCLE_SECONDS",
    "SOURCE_VEHICLE_COUNT",
    "STEP_SECONDS",
    "STOPPED_SPEED_MPS",
    "TLS_ID",
    "WARMUP_SECONDS",
    "mapping_points",
    "plain_xml_assets",
    "planned_movements",
    "primary_target_rate",
    "select_service_programs",
    "signal_state",
]
