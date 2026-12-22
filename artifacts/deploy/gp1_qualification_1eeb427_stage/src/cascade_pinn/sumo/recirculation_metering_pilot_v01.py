"""Pure design and asset generation for the closed-network metering pilot.

This module contains no SUMO or TraCI import.  It fixes the common road
network, deterministic vehicle population, signal programmes and analysis
objects before the server produces any trajectory.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Mapping, Sequence


DESIGN_ID = "M_CORE_RECIRCULATION_SUMO_IDENTITY_METERING_V01"
EXECUTION_PHASE = "PHASED_IDENTITY_PRESERVING_METERING"
STEP_SECONDS = 0.2
RUN_END_SECONDS = 1200.0
SOURCE_HEADWAY_SECONDS = 8.0
RANDOM_SEED = 20260913

EVENT_ONSET_SECONDS = 600.0
EVENT_MINIMUM_END_SECONDS = 760.0
EVENT_RECOVERY_END_SECONDS = 840.0
SERVICE_CYCLE_SECONDS = 10.0
EVENT_MINIMUM_SERVICE_FRACTION = 0.2
METER_MINIMUM_GREEN_SECONDS = 3.0
METER_RECOVERY_GREEN_SECONDS = (3.4, 4.4, 5.2, 6.0, 7.0, 7.8, 8.6, 9.6)

ANALYSIS_END_TIMES_SECONDS = (960.0, 1200.0)
STOPPED_SPEED_MPS = 0.1
BOUNDARY_ZONE_METERS = 15.0
MAXIMUM_LEADER_GAP_METERS = 30.0
MINIMUM_PERSISTENT_SECONDS = 5.0
METER_STORAGE_METERS = 80.0
EMERGENCY_DECELERATION_MPS2 = 9.0

C_TLS_ID = "C"
SOURCE_METER_TLS_ID = "SOURCE_METER"
RETURN_METER_TLS_ID = "RETURN_METER"

EDGE_IDS = (
    "SOURCE_HOLD",
    "SOURCE_RELEASE",
    "UPSTREAM",
    "DOWNSTREAM",
    "RETURN_OUT",
    "RETURN_HOLD",
    "RETURN_RELEASE",
    "PRIMARY_SHARED",
    "PRIMARY_DEDICATED",
)


class ApproachGeometry(str, Enum):
    """Lane use at the disturbed C approach."""

    SEPARATE_LANES = "SEPARATE_LANES"
    SHARED_APPROACH = "SHARED_APPROACH"


class StudyArm(str, Enum):
    """Fixed intervention arm within one approach geometry."""

    NO_EVENT_NO_METER = "NO_EVENT_NO_METER"
    EVENT_NO_METER = "EVENT_NO_METER"
    EVENT_RETURN_METER = "EVENT_RETURN_METER"
    EVENT_SOURCE_METER = "EVENT_SOURCE_METER"


@dataclass(frozen=True)
class PilotCase:
    approach_geometry: ApproachGeometry
    arm: StudyArm

    @property
    def case_id(self) -> str:
        return f"{self.approach_geometry.value}__{self.arm.value}"


@dataclass(frozen=True)
class VehiclePlan:
    vehicle_id: str
    route_id: str
    depart_seconds: float
    edge_ids: tuple[str, ...]
    recirculation_count: int
    final_exit: str


@dataclass(frozen=True)
class ServiceState:
    time_seconds: float
    stage: str
    target_fraction: float
    primary_exit_open: bool
    red_yellow_green_state: str


@dataclass(frozen=True)
class MeterSignalStates:
    time_seconds: float
    stage: str
    source_state: str
    return_state: str


@dataclass(frozen=True)
class PersistentInterval:
    start_seconds: float
    end_seconds: float
    duration_seconds: float


@dataclass(frozen=True)
class CascadeClassification:
    label: str
    cascade_depth: int | None
    activation_order: tuple[str, ...]
    b_intervals: tuple[PersistentInterval, ...]
    a_intervals: tuple[PersistentInterval, ...]
    first_b_start_seconds: float | None
    first_a_start_seconds: float | None


@dataclass(frozen=True)
class EndpointMetrics:
    end_time_seconds: float
    network_vehicle_time_seconds: float
    due_not_inserted_vehicle_time_seconds: float
    terminal_system_vehicle_count: int

    @property
    def total_system_vehicle_time_seconds(self) -> float:
        return (
            self.network_vehicle_time_seconds
            + self.due_not_inserted_vehicle_time_seconds
        )


@dataclass(frozen=True)
class PilotOutcome:
    case: PilotCase
    classification: CascadeClassification
    endpoint_metrics: tuple[EndpointMetrics, ...]
    technically_valid: bool
    policy_harms: tuple[str, ...] = ()
    target_red_queue_persistent: bool = False


CASCADE_PATH_LANES_BY_GEOMETRY: Mapping[
    ApproachGeometry, Mapping[str, tuple[tuple[str, tuple[str, ...]], ...]]
] = {
    ApproachGeometry.SEPARATE_LANES: {
        "A": (("UPSTREAM_1", ("SOURCE_RELEASE_0", "RETURN_RELEASE_0")),),
        "B": (("DOWNSTREAM_1", ("UPSTREAM_1",)),),
    },
    ApproachGeometry.SHARED_APPROACH: {
        "A": (("UPSTREAM_0", ("SOURCE_RELEASE_0", "RETURN_RELEASE_0")),),
        "B": (("DOWNSTREAM_0", ("UPSTREAM_0",)),),
    },
}


def case_matrix() -> tuple[PilotCase, ...]:
    """Return the fixed two-geometry, four-arm matrix in execution order."""

    return tuple(
        PilotCase(geometry, arm)
        for geometry in ApproachGeometry
        for arm in StudyArm
    )


def _two_adic_valuation(value: int) -> int:
    if value <= 0:
        raise ValueError("two-adic valuation requires a positive integer")
    exponent = 0
    while value % 2 == 0:
        exponent += 1
        value //= 2
    return exponent


def loop_counts_for_block() -> tuple[int, ...]:
    """Return the fixed 64-departure recirculation-count block."""

    counts = tuple(
        7 if ordinal == 64 else _two_adic_valuation(ordinal)
        for ordinal in range(1, 65)
    )
    if len(counts) != 64 or sum(counts) != 64:
        raise AssertionError("registered loop-count block is inconsistent")
    return counts


def _primary_exit_for_source(source_index: int) -> str:
    return "PRIMARY_SHARED" if source_index % 3 == 0 else "PRIMARY_DEDICATED"


def _source_departures(
    departure_end_seconds: float,
) -> Iterable[tuple[int, float]]:
    if not math.isclose(departure_end_seconds, RUN_END_SECONDS, abs_tol=1e-9):
        raise ValueError("the source-departure horizon is fixed at 1200 seconds")
    source_index = 0
    while True:
        depart_seconds = source_index * SOURCE_HEADWAY_SECONDS
        if depart_seconds >= departure_end_seconds - 1e-9:
            return
        yield source_index, depart_seconds
        source_index += 1


def build_vehicle_plans(
    *, departure_end_seconds: float = RUN_END_SECONDS
) -> tuple[VehiclePlan, ...]:
    """Build 150 continuous-route vehicles with invariant source identities."""

    block = loop_counts_for_block()
    plans: list[VehiclePlan] = []
    for source_index, depart_seconds in _source_departures(departure_end_seconds):
        ordinal = source_index + 1
        vehicle_id = f"source_{ordinal:04d}"
        loops = block[source_index % len(block)]
        final_exit = _primary_exit_for_source(source_index)
        edges = ["SOURCE_HOLD", "SOURCE_RELEASE", "UPSTREAM", "DOWNSTREAM"]
        for _ in range(loops):
            edges.extend(
                (
                    "RETURN_OUT",
                    "RETURN_HOLD",
                    "RETURN_RELEASE",
                    "UPSTREAM",
                    "DOWNSTREAM",
                )
            )
        edges.append(final_exit)
        plans.append(
            VehiclePlan(
                vehicle_id=vehicle_id,
                route_id=f"route_{vehicle_id}",
                depart_seconds=depart_seconds,
                edge_ids=tuple(edges),
                recirculation_count=loops,
                final_exit=final_exit,
            )
        )
    if len(plans) != 150:
        raise AssertionError("the fixed source plan must contain 150 vehicles")
    return tuple(plans)


def is_pending_vehicle(
    scheduled_depart_time_seconds: float,
    current_time_seconds: float,
    inserted: bool,
) -> bool:
    """Whether a source vehicle is due but has not entered the road network."""

    return not inserted and scheduled_depart_time_seconds <= current_time_seconds + 1e-9


def primary_exit_service_state(
    time_seconds: float, arm: StudyArm | str
) -> ServiceState:
    """Return the deterministic pulse-width service state at C."""

    arm = StudyArm(arm)
    if arm is StudyArm.NO_EVENT_NO_METER:
        return ServiceState(time_seconds, "NO_EVENT", 1.0, True, "GGG")
    if time_seconds < EVENT_ONSET_SECONDS:
        return ServiceState(time_seconds, "PRE_EVENT", 1.0, True, "GGG")
    if time_seconds < EVENT_MINIMUM_END_SECONDS:
        stage = "MINIMUM_SERVICE"
        target_fraction = EVENT_MINIMUM_SERVICE_FRACTION
    elif time_seconds < EVENT_RECOVERY_END_SECONDS:
        stage = "LINEAR_RECOVERY"
        progress = (time_seconds - EVENT_MINIMUM_END_SECONDS) / (
            EVENT_RECOVERY_END_SECONDS - EVENT_MINIMUM_END_SECONDS
        )
        target_fraction = EVENT_MINIMUM_SERVICE_FRACTION + progress * (
            1.0 - EVENT_MINIMUM_SERVICE_FRACTION
        )
    else:
        return ServiceState(time_seconds, "RECOVERED", 1.0, True, "GGG")

    cycle_position = round(time_seconds % SERVICE_CYCLE_SECONDS, 10)
    primary_open = cycle_position < target_fraction * SERVICE_CYCLE_SECONDS - 1e-12
    return ServiceState(
        time_seconds,
        stage,
        target_fraction,
        primary_open,
        "GGG" if primary_open else "Grr",
    )


event_service_state = primary_exit_service_state


def _target_meter_state(time_seconds: float) -> tuple[str, str]:
    if time_seconds < EVENT_ONSET_SECONDS:
        return "PRE_EVENT", "G"
    if time_seconds < EVENT_MINIMUM_END_SECONDS:
        position = round((time_seconds - EVENT_ONSET_SECONDS) % SERVICE_CYCLE_SECONDS, 10)
        return "MINIMUM_SERVICE", (
            "G" if position < METER_MINIMUM_GREEN_SECONDS - 1e-12 else "r"
        )
    if time_seconds < EVENT_RECOVERY_END_SECONDS:
        elapsed = time_seconds - EVENT_MINIMUM_END_SECONDS
        cycle_index = min(int(math.floor((elapsed + 1e-9) / SERVICE_CYCLE_SECONDS)), 7)
        cycle_start = EVENT_MINIMUM_END_SECONDS + cycle_index * SERVICE_CYCLE_SECONDS
        position = round(time_seconds - cycle_start, 10)
        green_seconds = METER_RECOVERY_GREEN_SECONDS[cycle_index]
        return "RECOVERY", "G" if position < green_seconds - 1e-12 else "r"
    return "RECOVERED", "G"


def meter_signal_states(
    time_seconds: float, arm: StudyArm | str
) -> MeterSignalStates:
    """Return source and return meter states for the interval starting at time."""

    arm = StudyArm(arm)
    if arm not in {StudyArm.EVENT_RETURN_METER, StudyArm.EVENT_SOURCE_METER}:
        return MeterSignalStates(time_seconds, "INACTIVE", "G", "G")
    stage, target_state = _target_meter_state(time_seconds)
    if arm is StudyArm.EVENT_RETURN_METER:
        return MeterSignalStates(time_seconds, stage, "G", target_state)
    return MeterSignalStates(time_seconds, stage, target_state, "G")


def persistent_intervals(
    flags: Sequence[bool],
    *,
    start_time_seconds: float,
    step_seconds: float = STEP_SECONDS,
    minimum_duration_seconds: float = MINIMUM_PERSISTENT_SECONDS,
) -> tuple[PersistentInterval, ...]:
    """Return all true intervals meeting the fixed duration."""

    if step_seconds <= 0.0 or minimum_duration_seconds <= 0.0:
        raise ValueError("step and minimum duration must be positive")
    minimum_steps = math.ceil(minimum_duration_seconds / step_seconds - 1e-12)
    intervals: list[PersistentInterval] = []
    run_start: int | None = None
    for index, flag in enumerate((*flags, False)):
        if flag and run_start is None:
            run_start = index
        if not flag and run_start is not None:
            if index - run_start >= minimum_steps:
                start = start_time_seconds + run_start * step_seconds
                end = start_time_seconds + index * step_seconds
                intervals.append(PersistentInterval(start, end, end - start))
            run_start = None
    return tuple(intervals)


def classify_cascade(
    b_flags: Sequence[bool],
    a_flags: Sequence[bool],
    *,
    start_time_seconds: float = EVENT_ONSET_SECONDS,
) -> CascadeClassification:
    """Classify only the registered B-then-A propagation path."""

    if len(b_flags) != len(a_flags):
        raise ValueError("B and A flag sequences must have equal length")
    b_intervals = persistent_intervals(b_flags, start_time_seconds=start_time_seconds)
    a_intervals = persistent_intervals(a_flags, start_time_seconds=start_time_seconds)
    first_b = b_intervals[0].start_seconds if b_intervals else None
    first_a = a_intervals[0].start_seconds if a_intervals else None
    if first_b is None and first_a is None:
        label, depth, order = "K0", 0, ()
    elif first_b is not None and first_a is None:
        label, depth, order = "K1", 1, ("B",)
    elif first_b is not None and first_a is not None and first_b < first_a:
        label, depth, order = "K2", 2, ("B", "A")
    elif first_b is None:
        label, depth, order = "UNORDERED_A_ONLY", None, ("A",)
    elif math.isclose(first_b, first_a, abs_tol=STEP_SECONDS / 2.0):
        label, depth, order = "UNORDERED_SIMULTANEOUS", None, ("A", "B")
    else:
        label, depth, order = "UNORDERED_A_BEFORE_B", None, ("A", "B")
    return CascadeClassification(
        label,
        depth,
        order,
        b_intervals,
        a_intervals,
        first_b,
        first_a,
    )


def _serialize_xml(root: ET.Element) -> str:
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        root, encoding="unicode", short_empty_elements=True
    ) + "\n"


def _nodes_xml() -> str:
    root = ET.Element("nodes")
    nodes = (
        ("SOURCE_ORIGIN", -100.0, 0.0, "dead_end"),
        (SOURCE_METER_TLS_ID, -20.0, 0.0, "traffic_light"),
        ("A", 0.0, 0.0, "priority"),
        ("B", 100.0, 0.0, "priority"),
        (C_TLS_ID, 200.0, 0.0, "traffic_light"),
        ("PRIMARY_SHARED_SINK", 300.0, 20.0, "dead_end"),
        ("PRIMARY_DEDICATED_SINK", 300.0, -20.0, "dead_end"),
        ("RETURN_BEND", 150.0, -100.0, "priority"),
        (RETURN_METER_TLS_ID, 20.0, -80.0, "traffic_light"),
    )
    for node_id, x, y, node_type in nodes:
        ET.SubElement(
            root, "node", id=node_id, x=str(x), y=str(y), type=node_type
        )
    return _serialize_xml(root)


def _edges_xml() -> str:
    root = ET.Element("edges")
    edges = (
        ("SOURCE_HOLD", "SOURCE_ORIGIN", SOURCE_METER_TLS_ID, 80.0, 1),
        ("SOURCE_RELEASE", SOURCE_METER_TLS_ID, "A", 20.0, 1),
        ("UPSTREAM", "A", "B", 100.0, 2),
        ("DOWNSTREAM", "B", C_TLS_ID, 100.0, 2),
        ("RETURN_OUT", C_TLS_ID, "RETURN_BEND", 50.0, 1),
        ("RETURN_HOLD", "RETURN_BEND", RETURN_METER_TLS_ID, 30.0, 1),
        ("RETURN_RELEASE", RETURN_METER_TLS_ID, "A", 20.0, 1),
        ("PRIMARY_SHARED", C_TLS_ID, "PRIMARY_SHARED_SINK", 100.0, 1),
        ("PRIMARY_DEDICATED", C_TLS_ID, "PRIMARY_DEDICATED_SINK", 100.0, 1),
    )
    for edge_id, source, target, length, lanes in edges:
        ET.SubElement(
            root,
            "edge",
            id=edge_id,
            **{
                "from": source,
                "to": target,
                "priority": "3",
                "numLanes": str(lanes),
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
    from_lane: int,
    to_lane: int,
    *,
    tls_id: str | None = None,
    link_index: int | None = None,
) -> None:
    attributes = {
        "from": from_edge,
        "to": to_edge,
        "fromLane": str(from_lane),
        "toLane": str(to_lane),
    }
    if tls_id is not None:
        attributes["tl"] = tls_id
        attributes["linkIndex"] = str(link_index)
    ET.SubElement(root, "connection", **attributes)


def _connections_xml(geometry: ApproachGeometry) -> str:
    root = ET.Element("connections")
    _connection(
        root,
        "SOURCE_HOLD",
        "SOURCE_RELEASE",
        0,
        0,
        tls_id=SOURCE_METER_TLS_ID,
        link_index=0,
    )
    _connection(root, "RETURN_OUT", "RETURN_HOLD", 0, 0)
    _connection(
        root,
        "RETURN_HOLD",
        "RETURN_RELEASE",
        0,
        0,
        tls_id=RETURN_METER_TLS_ID,
        link_index=0,
    )
    for upstream_lane in (0, 1):
        _connection(root, "SOURCE_RELEASE", "UPSTREAM", 0, upstream_lane)
        _connection(root, "RETURN_RELEASE", "UPSTREAM", 0, upstream_lane)
        _connection(root, "UPSTREAM", "DOWNSTREAM", upstream_lane, upstream_lane)
    if geometry is ApproachGeometry.SEPARATE_LANES:
        return_lane, shared_lane, dedicated_lane = 0, 1, 1
    else:
        return_lane, shared_lane, dedicated_lane = 0, 0, 1
    _connection(
        root, "DOWNSTREAM", "RETURN_OUT", return_lane, 0,
        tls_id=C_TLS_ID, link_index=0,
    )
    _connection(
        root, "DOWNSTREAM", "PRIMARY_SHARED", shared_lane, 0,
        tls_id=C_TLS_ID, link_index=1,
    )
    _connection(
        root, "DOWNSTREAM", "PRIMARY_DEDICATED", dedicated_lane, 0,
        tls_id=C_TLS_ID, link_index=2,
    )
    return _serialize_xml(root)


def _tls_xml() -> str:
    root = ET.Element("additional")
    for tls_id, state in (
        (SOURCE_METER_TLS_ID, "G"),
        (RETURN_METER_TLS_ID, "G"),
        (C_TLS_ID, "GGG"),
    ):
        logic = ET.SubElement(
            root, "tlLogic", id=tls_id, type="static", programID="baseline", offset="0"
        )
        ET.SubElement(logic, "phase", duration="100000", state=state)
    return _serialize_xml(root)


def _routes_xml(departure_end_seconds: float) -> str:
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
        emergencyDecel=str(EMERGENCY_DECELERATION_MPS2),
        maxSpeed="5.0",
        speedFactor="1.0",
        speedDev="0.0",
        laneChangeModel="LC2013",
        lcStrategic="1.0",
        lcCooperative="1.0",
        lcSpeedGain="0.0",
        lcKeepRight="0.0",
    )
    plans = build_vehicle_plans(departure_end_seconds=departure_end_seconds)
    for plan in plans:
        ET.SubElement(root, "route", id=plan.route_id, edges=" ".join(plan.edge_ids))
    for plan in plans:
        ET.SubElement(
            root,
            "vehicle",
            id=plan.vehicle_id,
            type="deterministic_passenger",
            route=plan.route_id,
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


def plain_xml_assets(
    case: PilotCase, *, departure_end_seconds: float = RUN_END_SECONDS
) -> dict[str, str]:
    """Generate arm-invariant XML inputs for one approach geometry."""

    if not isinstance(case, PilotCase):
        raise TypeError("case must be a PilotCase")
    return {
        "nodes.nod.xml": _nodes_xml(),
        "edges.edg.xml": _edges_xml(),
        "connections.con.xml": _connections_xml(case.approach_geometry),
        "tls.tll.xml": _tls_xml(),
        "routes.rou.xml": _routes_xml(departure_end_seconds),
        "pilot.sumocfg": _sumocfg_xml(),
    }


def _outcome_index(
    outcomes: Sequence[PilotOutcome],
) -> dict[tuple[ApproachGeometry, StudyArm], PilotOutcome]:
    index: dict[tuple[ApproachGeometry, StudyArm], PilotOutcome] = {}
    for outcome in outcomes:
        key = (outcome.case.approach_geometry, outcome.case.arm)
        if key in index:
            raise ValueError(f"duplicate outcome for {key}")
        index[key] = outcome
    expected = {(geometry, arm) for geometry in ApproachGeometry for arm in StudyArm}
    if set(index) != expected:
        missing = sorted(f"{g.value}/{a.value}" for g, a in expected - set(index))
        raise ValueError(f"outcome matrix is incomplete: {missing}")
    return index


def summarize_within_geometry_effects(
    outcomes: Sequence[PilotOutcome],
) -> dict[str, object]:
    """Compute the four fixed traffic-time contrasts without cross-geometry pooling."""

    index = _outcome_index(outcomes)
    result: dict[str, object] = {"design_id": DESIGN_ID, "geometries": {}}
    geometries: dict[str, object] = {}
    for geometry in ApproachGeometry:
        rows = {arm: index[(geometry, arm)] for arm in StudyArm}
        if not all(row.technically_valid for row in rows.values()):
            geometries[geometry.value] = {"status": "TECHNICALLY_INVALID"}
            continue
        endpoints: dict[str, object] = {}
        for end_seconds in ANALYSIS_END_TIMES_SECONDS:
            values = {
                arm: next(
                    metric.total_system_vehicle_time_seconds
                    for metric in outcome.endpoint_metrics
                    if math.isclose(metric.end_time_seconds, end_seconds, abs_tol=1e-9)
                )
                for arm, outcome in rows.items()
            }
            endpoints[str(int(end_seconds))] = {
                "event_harm": values[StudyArm.EVENT_NO_METER]
                - values[StudyArm.NO_EVENT_NO_METER],
                "return_meter_benefit": values[StudyArm.EVENT_NO_METER]
                - values[StudyArm.EVENT_RETURN_METER],
                "source_meter_benefit": values[StudyArm.EVENT_NO_METER]
                - values[StudyArm.EVENT_SOURCE_METER],
                "return_targeting_advantage": values[StudyArm.EVENT_SOURCE_METER]
                - values[StudyArm.EVENT_RETURN_METER],
            }
        geometries[geometry.value] = {"status": "COMPUTED", "endpoints": endpoints}
    result["geometries"] = geometries
    return result


summarize_metering_effects = summarize_within_geometry_effects
