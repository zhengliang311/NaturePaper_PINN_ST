"""Frozen microscopic service-envelope design for the M-Core K1/K2 contrast.

This module is deliberately SUMO-free.  It reuses the measured 51-point
PRIMARY capacity staircase, the established one-lane C signal semantics and
the established five-second B-then-A cascade classifier.  Traffic evolution
is confined to the server runner.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Sequence

from cascade_pinn.sumo import event_propagation_service_mapping_v01 as mapping
from cascade_pinn.sumo import recirculation_transfer_pilot_v01 as legacy


DESIGN_ID = "M_CORE_EVENT_PROPAGATION_SUMO_SERVICE_ENVELOPE_V01"
STEP_SECONDS = 0.2
RUN_END_SECONDS = 1200.0
STEPS_PER_RUN = 6000
SERVICE_CYCLE_SECONDS = 10.0
EVENT_ONSET_SECONDS = 600.0
EVENT_PLATFORM_CYCLES = 8
EVENT_RECOVERY_CYCLES = 8
EVENT_CYCLES = EVENT_PLATFORM_CYCLES + EVENT_RECOVERY_CYCLES
EVENT_END_SECONDS = EVENT_ONSET_SECONDS + EVENT_CYCLES * SERVICE_CYCLE_SECONDS
SATURATION_WARMUP_SECONDS = 100.0
SATURATION_OBSERVATION_CYCLES = 110
PREFIX_INTEGER_TOLERANCE_VEHICLES = 1.0
BASELINE_WINDOW_START_SECONDS = 400.0
MINIMUM_PERSISTENT_SECONDS = legacy.MINIMUM_PERSISTENT_SECONDS
STOPPED_SPEED_MPS = legacy.STOPPED_SPEED_MPS
UPSTREAM_BOUNDARY_ZONE_METERS = legacy.UPSTREAM_BOUNDARY_ZONE_METERS
RANDOM_SEED = 20260920
TLS_ID = "C"

TARGET_DENSITY_FRACTION = 0.3
TARGET_FEEDBACK_SHARES = (0.0, 0.5)
EXPECTED_CTM_CLASS_BY_PHI = {0.0: "K2", 0.5: "K1"}

# Exact PRIMARY crossing counts from the completed 120-cycle, 0.2-second grid.
# Index i corresponds to i * 0.2 seconds of PRIMARY green per 10-second cycle.
FROZEN_CAPACITY_CROSSINGS_120_CYCLES = (
    0,
    9,
    24,
    60,
    60,
    *([120] * 16),
    180,
    *([240] * 14),
    320,
    *([360] * 11),
    396,
    400,
    400,
)
if len(FROZEN_CAPACITY_CROSSINGS_120_CYCLES) != 51:
    raise AssertionError("the frozen service staircase must contain 51 points")

BASELINE_GREEN_SECONDS_BY_PHI = {
    0.0: (4.0, 4.2, 4.0, 4.2, 4.0, 4.2, 4.0, 4.2),
    0.5: (0.8, 0.8, 0.8, 1.0, 0.8, 0.8, 0.8, 1.0),
}


class EnvelopeSide(str, Enum):
    LOWER = "LOWER"
    UPPER = "UPPER"


class NetworkArm(str, Enum):
    NO_EVENT = "NO_EVENT"
    EVENT_LOWER = "EVENT_LOWER"
    EVENT_UPPER = "EVENT_UPPER"


@dataclass(frozen=True)
class CapacityPoint:
    point_id: str
    primary_green_seconds: float
    crossings_per_120_cycles: int

    @property
    def service_vehicles_per_cycle(self) -> float:
        return self.crossings_per_120_cycles / 120.0


@dataclass(frozen=True)
class CompositeProgramme:
    planned_feedback_share: float
    side: EnvelopeSide
    target_service_vehicles_by_cycle: tuple[float, ...]
    green_seconds_by_cycle: tuple[float, ...]
    predicted_service_vehicles_by_cycle: tuple[float, ...]

    @property
    def validation_id(self) -> str:
        return (
            f"PHI{int(round(self.planned_feedback_share * 100)):03d}_"
            f"{self.side.value}"
        )


@dataclass(frozen=True)
class NetworkCase:
    planned_feedback_share: float
    arm: NetworkArm

    @property
    def case_id(self) -> str:
        return (
            f"PHI{int(round(self.planned_feedback_share * 100)):03d}_"
            f"D030_{self.arm.value}"
        )


@dataclass(frozen=True)
class VehiclePlan:
    vehicle_id: str
    depart_seconds: float
    edge_ids: tuple[str, ...]
    recirculation_count: int


PersistentInterval = legacy.PersistentInterval
CascadeClassification = legacy.CascadeClassification
persistent_intervals = legacy.persistent_intervals
classify_cascade = legacy.classify_cascade


def capacity_points() -> tuple[CapacityPoint, ...]:
    """Return the measured 51-point staircase without interpolation."""

    source_points = mapping.mapping_points()
    return tuple(
        CapacityPoint(
            point_id=point.point_id,
            primary_green_seconds=point.primary_green_seconds,
            crossings_per_120_cycles=crossings,
        )
        for point, crossings in zip(
            source_points,
            FROZEN_CAPACITY_CROSSINGS_120_CYCLES,
            strict=True,
        )
    )


def baseline_rate_vehicles_per_second(planned_feedback_share: float) -> float:
    return mapping.primary_target_rate(
        planned_feedback_share, TARGET_DENSITY_FRACTION
    )


def target_service_vehicles_by_cycle(
    planned_feedback_share: float,
) -> tuple[float, ...]:
    """Continuous CTM target integrated over each event signal cycle."""

    baseline_per_cycle = (
        baseline_rate_vehicles_per_second(planned_feedback_share)
        * SERVICE_CYCLE_SECONDS
    )
    platform = (0.5 * baseline_per_cycle,) * EVENT_PLATFORM_CYCLES
    recovery = tuple(
        baseline_per_cycle * (0.5 + 0.5 * ((index + 0.5) / 8.0))
        for index in range(EVENT_RECOVERY_CYCLES)
    )
    return platform + recovery


def _bracketing_capacity_point(
    target_service_vehicles: float, side: EnvelopeSide
) -> CapacityPoint:
    points = capacity_points()
    if side is EnvelopeSide.LOWER:
        candidates = [
            point
            for point in points
            if point.service_vehicles_per_cycle
            <= target_service_vehicles + 1e-15
        ]
        if not candidates:
            raise ValueError("no measured service point is below the target")
        best_service = max(point.service_vehicles_per_cycle for point in candidates)
        # The last point on the lower plateau and the first point on the upper
        # plateau are the measured green-time bracket around the target.
        return max(
            (
                point
                for point in candidates
                if math.isclose(
                    point.service_vehicles_per_cycle,
                    best_service,
                    abs_tol=1e-15,
                )
            ),
            key=lambda point: point.primary_green_seconds,
        )
    candidates = [
        point
        for point in points
        if point.service_vehicles_per_cycle >= target_service_vehicles - 1e-15
    ]
    if not candidates:
        raise ValueError("no measured service point is above the target")
    best_service = min(point.service_vehicles_per_cycle for point in candidates)
    return min(
        (
            point
            for point in candidates
            if math.isclose(
                point.service_vehicles_per_cycle,
                best_service,
                abs_tol=1e-15,
            )
        ),
        key=lambda point: point.primary_green_seconds,
    )


def build_composite_programme(
    planned_feedback_share: float, side: EnvelopeSide | str
) -> CompositeProgramme:
    """Build the result-blind per-cycle service bracket."""

    if planned_feedback_share not in TARGET_FEEDBACK_SHARES:
        raise ValueError("planned_feedback_share is outside the frozen pair")
    side = EnvelopeSide(side)
    targets = target_service_vehicles_by_cycle(planned_feedback_share)
    selected = tuple(
        _bracketing_capacity_point(target, side) for target in targets
    )
    programme = CompositeProgramme(
        planned_feedback_share=planned_feedback_share,
        side=side,
        target_service_vehicles_by_cycle=targets,
        green_seconds_by_cycle=tuple(
            point.primary_green_seconds for point in selected
        ),
        predicted_service_vehicles_by_cycle=tuple(
            point.service_vehicles_per_cycle for point in selected
        ),
    )
    if not programme_prefix_contract(programme)["passed"]:
        raise AssertionError("constructed programme violates its prefix envelope")
    return programme


def programme_prefix_contract(programme: CompositeProgramme) -> dict[str, Any]:
    """Check every cumulative prefix, not only the terminal service total."""

    target_cumulative = 0.0
    predicted_cumulative = 0.0
    margins: list[float] = []
    passed = True
    for target, predicted in zip(
        programme.target_service_vehicles_by_cycle,
        programme.predicted_service_vehicles_by_cycle,
        strict=True,
    ):
        target_cumulative += target
        predicted_cumulative += predicted
        if programme.side is EnvelopeSide.LOWER:
            margin = target_cumulative - predicted_cumulative
        else:
            margin = predicted_cumulative - target_cumulative
        margins.append(margin)
        passed = passed and margin >= -1e-12
    return {
        "passed": passed,
        "minimum_one_sided_prefix_margin_vehicles": min(margins),
        "terminal_one_sided_margin_vehicles": margins[-1],
        "target_cumulative_service_vehicles": target_cumulative,
        "predicted_cumulative_service_vehicles": predicted_cumulative,
    }


def saturated_validation_programmes() -> tuple[CompositeProgramme, ...]:
    return tuple(
        build_composite_programme(phi, side)
        for phi in TARGET_FEEDBACK_SHARES
        for side in EnvelopeSide
    )


def network_case_matrix() -> tuple[NetworkCase, ...]:
    """Return no-event arms first, followed by the four fixed event arms."""

    no_event = tuple(
        NetworkCase(phi, NetworkArm.NO_EVENT) for phi in TARGET_FEEDBACK_SHARES
    )
    event = tuple(
        NetworkCase(phi, arm)
        for phi in TARGET_FEEDBACK_SHARES
        for arm in (NetworkArm.EVENT_LOWER, NetworkArm.EVENT_UPPER)
    )
    return no_event + event


def green_seconds_for_network_cycle(case: NetworkCase, cycle_index: int) -> float:
    """Return the pre-frozen green duration for one global 10-second cycle."""

    if cycle_index < 0:
        raise ValueError("cycle_index must be nonnegative")
    event_start_cycle = round(EVENT_ONSET_SECONDS / SERVICE_CYCLE_SECONDS)
    event_cycle = cycle_index - event_start_cycle
    if case.arm is not NetworkArm.NO_EVENT and 0 <= event_cycle < EVENT_CYCLES:
        side = (
            EnvelopeSide.LOWER
            if case.arm is NetworkArm.EVENT_LOWER
            else EnvelopeSide.UPPER
        )
        return build_composite_programme(
            case.planned_feedback_share, side
        ).green_seconds_by_cycle[event_cycle]
    baseline = BASELINE_GREEN_SECONDS_BY_PHI[case.planned_feedback_share]
    return baseline[cycle_index % len(baseline)]


def signal_state(time_seconds: float, primary_green_seconds: float) -> str:
    """Return RETURN/PRIMARY state, with RETURN continuously available."""

    position = round(time_seconds % SERVICE_CYCLE_SECONDS, 10)
    return "GG" if position < primary_green_seconds - 1e-12 else "Gr"


def loop_counts_for_source_cohort(
    planned_feedback_share: float,
) -> tuple[int, ...]:
    """Reuse the 64-vehicle roster and a frozen exact-balance tail."""

    if planned_feedback_share == 0.0:
        return (0,) * 150
    if planned_feedback_share != 0.5:
        raise ValueError("planned_feedback_share is outside the frozen pair")
    block = legacy.loop_counts_for_block()
    tail = block[6:17]
    counts = block + tail
    if len(counts) != 75 or sum(counts) != 75:
        raise AssertionError("the phi=0.5 cohort must have one return per source")
    return counts


def build_vehicle_plans(
    planned_feedback_share: float,
) -> tuple[VehiclePlan, ...]:
    headway = 8.0 if planned_feedback_share == 0.0 else 16.0
    counts = loop_counts_for_source_cohort(planned_feedback_share)
    plans: list[VehiclePlan] = []
    for index, loops in enumerate(counts):
        edges = ["SOURCE", "UPSTREAM", "DOWNSTREAM"]
        for _ in range(loops):
            edges.extend(("RETURN_OUT", "RETURN_IN", "UPSTREAM", "DOWNSTREAM"))
        edges.append("PRIMARY_EXIT")
        plans.append(
            VehiclePlan(
                vehicle_id=f"source_{index + 1:04d}",
                depart_seconds=index * headway,
                edge_ids=tuple(edges),
                recirculation_count=loops,
            )
        )
    return tuple(plans)


def _serialize_xml(root: ET.Element) -> str:
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        root, encoding="unicode", short_empty_elements=True
    ) + "\n"


def _nodes_xml() -> str:
    root = ET.Element("nodes")
    for node_id, x, y, node_type in (
        ("SOURCE_ORIGIN", -100.0, 0.0, "dead_end"),
        ("A", 0.0, 0.0, "priority"),
        ("B", 100.0, 0.0, "priority"),
        (TLS_ID, 200.0, 0.0, "traffic_light"),
        ("PRIMARY_SINK", 300.0, 0.0, "dead_end"),
        ("RETURN_MID", 150.0, -100.0, "priority"),
    ):
        ET.SubElement(root, "node", id=node_id, x=str(x), y=str(y), type=node_type)
    return _serialize_xml(root)


def _edges_xml() -> str:
    root = ET.Element("edges")
    for edge_id, source, target, length in (
        ("SOURCE", "SOURCE_ORIGIN", "A", 100.0),
        ("UPSTREAM", "A", "B", 100.0),
        ("DOWNSTREAM", "B", TLS_ID, 100.0),
        ("RETURN_OUT", TLS_ID, "RETURN_MID", 50.0),
        ("RETURN_IN", "RETURN_MID", "A", 50.0),
        ("PRIMARY_EXIT", TLS_ID, "PRIMARY_SINK", 100.0),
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
                "speed": "5.0",
                "length": str(length),
                "allow": "passenger",
            },
        )
    return _serialize_xml(root)


def _connection(
    root: ET.Element,
    from_edge: str,
    to_edge: str,
    *,
    link_index: int | None = None,
) -> None:
    attributes = {
        "from": from_edge,
        "to": to_edge,
        "fromLane": "0",
        "toLane": "0",
    }
    if link_index is not None:
        attributes.update({"tl": TLS_ID, "linkIndex": str(link_index)})
    ET.SubElement(root, "connection", **attributes)


def _connections_xml() -> str:
    root = ET.Element("connections")
    _connection(root, "SOURCE", "UPSTREAM")
    _connection(root, "RETURN_IN", "UPSTREAM")
    _connection(root, "UPSTREAM", "DOWNSTREAM")
    _connection(root, "DOWNSTREAM", "RETURN_OUT", link_index=0)
    _connection(root, "DOWNSTREAM", "PRIMARY_EXIT", link_index=1)
    _connection(root, "RETURN_OUT", "RETURN_IN")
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


def _routes_xml(planned_feedback_share: float) -> str:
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
    plans = build_vehicle_plans(planned_feedback_share)
    for plan in plans:
        route_id = f"route_{plan.vehicle_id}"
        ET.SubElement(root, "route", id=route_id, edges=" ".join(plan.edge_ids))
        ET.SubElement(
            root,
            "vehicle",
            id=plan.vehicle_id,
            type="deterministic_passenger",
            route=route_id,
            depart=f"{plan.depart_seconds:.1f}",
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


def full_network_plain_xml_assets(
    planned_feedback_share: float,
) -> dict[str, str]:
    """Generate the canonical single-lane A-B-C feedback network."""

    if planned_feedback_share not in TARGET_FEEDBACK_SHARES:
        raise ValueError("planned_feedback_share is outside the frozen pair")
    return {
        "nodes.nod.xml": _nodes_xml(),
        "edges.edg.xml": _edges_xml(),
        "connections.con.xml": _connections_xml(),
        "tls.tll.xml": _tls_xml(),
        "routes.rou.xml": _routes_xml(planned_feedback_share),
        "experiment.sumocfg": _sumocfg_xml(),
    }


def classification_contract(
    classification: CascadeClassification,
) -> dict[str, bool]:
    """Make the inherited K semantics explicit and machine-testable."""

    has_b = bool(classification.b_intervals)
    has_a = bool(classification.a_intervals)
    strict_b_then_a = bool(
        has_b
        and has_a
        and classification.first_b_start_seconds is not None
        and classification.first_a_start_seconds is not None
        and classification.first_b_start_seconds
        < classification.first_a_start_seconds
    )
    checks = {
        "K2_requires_persistent_B_and_A": (
            classification.label != "K2" or (has_b and has_a)
        ),
        "K2_requires_strict_B_then_A": (
            classification.label != "K2" or strict_b_then_a
        ),
        "K1_requires_persistent_B": classification.label != "K1" or has_b,
        "K1_forbids_persistent_A": classification.label != "K1" or not has_a,
    }
    return {"passed": all(checks.values()), **checks}


def assess_no_event_physical_validity(result: Mapping[str, Any]) -> dict[str, Any]:
    checks = {
        "technical_valid": result.get("technical_valid") is True,
        "pre_event_class_is_K0": (
            result.get("pre_event_classification", {}).get("label") == "K0"
        ),
        "analysis_class_is_K0": (
            result.get("classification", {}).get("label") == "K0"
        ),
        "no_persistent_pre_event_source_queue": not bool(
            result.get("pre_event_source_queue_intervals")
        ),
        "no_persistent_analysis_source_queue": not bool(
            result.get("source_queue_intervals")
        ),
    }
    return {"passed": all(checks.values()), "checks": checks}


def terminal_decision(network_results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Apply the frozen divergence and cross-generator stop rules."""

    by_key = {
        (float(result["planned_feedback_share"]), str(result["arm"])): result
        for result in network_results
    }
    expected_keys = {
        (case.planned_feedback_share, case.arm.value) for case in network_case_matrix()
    }
    if set(by_key) != expected_keys:
        return {
            "status": "NETWORK_MATRIX_INCOMPLETE",
            "claim_authorized": False,
        }
    for phi in TARGET_FEEDBACK_SHARES:
        no_event = by_key[(phi, NetworkArm.NO_EVENT.value)]
        if not assess_no_event_physical_validity(no_event)["passed"]:
            return {
                "status": "NO_EVENT_PHYSICAL_VALIDITY_FAILED",
                "failed_planned_feedback_share": phi,
                "claim_authorized": False,
            }
    event_rows = [
        result
        for key, result in by_key.items()
        if key[1] != NetworkArm.NO_EVENT.value
    ]
    if any(
        result.get("technical_valid") is not True
        or result.get("pre_event_matches_no_event") is not True
        or result.get("event_exposure_passed") is not True
        or result.get("classification_contract_passed") is not True
        for result in event_rows
    ):
        return {
            "status": "EVENT_ARM_PHYSICAL_VALIDITY_FAILED",
            "claim_authorized": False,
        }
    labels: dict[str, dict[str, str]] = {}
    for phi in TARGET_FEEDBACK_SHARES:
        lower = str(
            by_key[(phi, NetworkArm.EVENT_LOWER.value)]["classification"]["label"]
        )
        upper = str(
            by_key[(phi, NetworkArm.EVENT_UPPER.value)]["classification"]["label"]
        )
        labels[f"{phi:.1f}"] = {"LOWER": lower, "UPPER": upper}
        if lower != upper:
            return {
                "status": "ACTUATION_OR_GENERATOR_SENSITIVE",
                "failed_planned_feedback_share": phi,
                "classification_by_phi_and_envelope": labels,
                "claim_authorized": False,
            }
    preserved = all(
        labels[f"{phi:.1f}"]["LOWER"] == EXPECTED_CTM_CLASS_BY_PHI[phi]
        for phi in TARGET_FEEDBACK_SHARES
    )
    return {
        "status": (
            "CONDITIONAL_CROSS_GENERATOR_CONTRAST_PRESERVED"
            if preserved
            else "CROSS_GENERATOR_CONTRAST_NOT_PRESERVED"
        ),
        "classification_by_phi_and_envelope": labels,
        "claim_authorized": preserved,
    }


__all__ = [
    "BASELINE_GREEN_SECONDS_BY_PHI",
    "BASELINE_WINDOW_START_SECONDS",
    "CascadeClassification",
    "CompositeProgramme",
    "DESIGN_ID",
    "EVENT_CYCLES",
    "EVENT_END_SECONDS",
    "EVENT_ONSET_SECONDS",
    "EXPECTED_CTM_CLASS_BY_PHI",
    "EnvelopeSide",
    "FROZEN_CAPACITY_CROSSINGS_120_CYCLES",
    "MINIMUM_PERSISTENT_SECONDS",
    "NetworkArm",
    "NetworkCase",
    "PREFIX_INTEGER_TOLERANCE_VEHICLES",
    "RUN_END_SECONDS",
    "SATURATION_OBSERVATION_CYCLES",
    "SATURATION_WARMUP_SECONDS",
    "SERVICE_CYCLE_SECONDS",
    "STEPS_PER_RUN",
    "STEP_SECONDS",
    "STOPPED_SPEED_MPS",
    "TARGET_DENSITY_FRACTION",
    "TARGET_FEEDBACK_SHARES",
    "TLS_ID",
    "UPSTREAM_BOUNDARY_ZONE_METERS",
    "assess_no_event_physical_validity",
    "baseline_rate_vehicles_per_second",
    "build_composite_programme",
    "build_vehicle_plans",
    "capacity_points",
    "classification_contract",
    "classify_cascade",
    "full_network_plain_xml_assets",
    "green_seconds_for_network_cycle",
    "loop_counts_for_source_cohort",
    "network_case_matrix",
    "persistent_intervals",
    "programme_prefix_contract",
    "saturated_validation_programmes",
    "signal_state",
    "target_service_vehicles_by_cycle",
    "terminal_decision",
]
