"""Pure design and asset generation for the matched SUMO recirculation pilot.

The module deliberately contains no SUMO or TraCI import.  It fixes the case
matrix, deterministic demand, microscopic network assets, event clock and
analysis contrasts before any trajectory is generated on the server.  The
current design revision uses a frozen ON--NO_EVENT return-boundary replay for
the CUT control; disturbed cases remain defined for later execution.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Mapping, Sequence


STEP_SECONDS = 0.2
RUN_END_SECONDS = 1200.0
DESIGN_ID = "M_CORE_RECIRCULATION_SUMO_CONTROL_REPLAY_V03"
EXECUTION_PHASE = "CONTROL_REPLAY_BASELINE_THEN_EVENT"
SOURCE_HEADWAY_SECONDS = 8.0
EVENT_ONSET_SECONDS = 600.0
EVENT_MINIMUM_END_SECONDS = 760.0
EVENT_RECOVERY_END_SECONDS = 840.0
SERVICE_CYCLE_SECONDS = 10.0
MINIMUM_SERVICE_FRACTION = 0.2
ANALYSIS_END_TIMES_SECONDS = (960.0, 1200.0)
STOPPED_SPEED_MPS = 0.1
UPSTREAM_BOUNDARY_ZONE_METERS = 15.0
MINIMUM_PERSISTENT_SECONDS = 5.0
TLS_ID = "C"
RANDOM_SEED = 20260913

EDGE_IDS = (
    "SOURCE",
    "UPSTREAM",
    "DOWNSTREAM",
    "RETURN_OUT",
    "RETURN_IN",
    "PRIMARY_SHARED",
    "PRIMARY_DEDICATED",
)


class Topology(str, Enum):
    """Whether the two return-road halves form a physical feedback path."""

    ON = "MATCHED_RETURN_ON"
    CUT = "MATCHED_RETURN_CUT_CONTROL_REPLAY"


class ApproachGeometry(str, Enum):
    """Lane use at the disturbed C approach."""

    SEPARATE_LANES = "SEPARATE_LANES"
    SHARED_APPROACH = "SHARED_APPROACH"


class EventArm(str, Enum):
    """Local primary-movement service state."""

    NO_EVENT = "NO_EVENT"
    EVENT = "EVENT"


@dataclass(frozen=True)
class PilotCase:
    topology: Topology
    approach_geometry: ApproachGeometry
    event_arm: EventArm

    @property
    def case_id(self) -> str:
        return "__".join(
            (self.topology.value, self.approach_geometry.value, self.event_arm.value)
        )


@dataclass(frozen=True)
class VehiclePlan:
    vehicle_id: str
    route_id: str
    depart_seconds: float
    depart_speed_mps: float | None
    edge_ids: tuple[str, ...]
    source_edge_id: str
    parent_vehicle_id: str | None
    recirculation_count: int
    segment_index: int
    final_exit: str


@dataclass(frozen=True)
class ReturnBoundaryCrossing:
    """One frozen ON--NO_EVENT entry into RETURN_IN for CUT replay."""

    parent_vehicle_id: str
    segment_index: int
    depart_seconds: float
    depart_speed_mps: float
    final_exit: str


@dataclass(frozen=True)
class ServiceState:
    time_seconds: float
    stage: str
    target_fraction: float
    primary_exit_open: bool
    red_yellow_green_state: str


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
    network_time_spent_vehicle_seconds: float
    external_queue_time_spent_vehicle_seconds: float
    terminal_system_vehicle_count: int

    @property
    def total_vehicle_time_seconds(self) -> float:
        return (
            self.network_time_spent_vehicle_seconds
            + self.external_queue_time_spent_vehicle_seconds
        )


@dataclass(frozen=True)
class PilotOutcome:
    case: PilotCase
    classification: CascadeClassification
    endpoint_metrics: tuple[EndpointMetrics, ...]


# Each geometry follows exactly one preselected spillback path.  A boundary is
# evaluated per (receiving lane, corresponding incoming lanes) pair; lanes from
# different paths must never be combined to manufacture a cascade endpoint.
CASCADE_PATH_LANES_BY_GEOMETRY: Mapping[
    ApproachGeometry, Mapping[str, tuple[tuple[str, tuple[str, ...]], ...]]
] = {
    ApproachGeometry.SEPARATE_LANES: {
        "A": (("UPSTREAM_1", ("SOURCE_0", "RETURN_IN_0")),),
        "B": (("DOWNSTREAM_1", ("UPSTREAM_1",)),),
    },
    ApproachGeometry.SHARED_APPROACH: {
        "A": (("UPSTREAM_0", ("SOURCE_0", "RETURN_IN_0")),),
        "B": (("DOWNSTREAM_0", ("UPSTREAM_0",)),),
    },
}


def case_matrix() -> tuple[PilotCase, ...]:
    """Return the fixed two-by-two-by-two development matrix."""

    return tuple(
        PilotCase(topology, geometry, event)
        for topology in Topology
        for geometry in ApproachGeometry
        for event in EventArm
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
    """Return the registered 64-source recirculation-count sequence."""

    counts = tuple(
        7 if ordinal == 64 else _two_adic_valuation(ordinal)
        for ordinal in range(1, 65)
    )
    if len(counts) != 64 or sum(counts) != 64:
        raise AssertionError("registered loop-count block is inconsistent")
    return counts


def _primary_exit_for_source(source_index: int) -> str:
    # Exactly one third of the 150 fixed source departures uses the movement
    # sharing lane 0 in SHARED_APPROACH; both movements use lane 1 in the
    # SEPARATE_LANES network.
    return "PRIMARY_SHARED" if source_index % 3 == 0 else "PRIMARY_DEDICATED"


def _source_departures(departure_end_seconds: float) -> Iterable[tuple[int, float]]:
    if not math.isclose(departure_end_seconds, RUN_END_SECONDS, abs_tol=1e-9):
        raise ValueError("the pilot source-departure horizon is fixed at 1200 seconds")
    source_index = 0
    while True:
        depart_seconds = source_index * SOURCE_HEADWAY_SECONDS
        if depart_seconds >= departure_end_seconds - 1e-9:
            return
        yield source_index, depart_seconds
        source_index += 1


def build_vehicle_plans(
    topology: Topology | str,
    *,
    departure_end_seconds: float = RUN_END_SECONDS,
    return_boundary_crossings: Sequence[ReturnBoundaryCrossing] | None = None,
) -> tuple[VehiclePlan, ...]:
    """Build fixed source demand and topology-specific return movements.

    ON vehicles retain their continuous route and therefore reject a replay
    schedule.  CUT vehicles require the frozen RETURN_IN crossings observed in
    the matching ON--NO_EVENT reference run; no nominal travel-time clock is
    available as a fallback.
    """

    topology = Topology(topology)
    if topology is Topology.ON and return_boundary_crossings is not None:
        raise ValueError("ON vehicle plans do not accept return-boundary replay")
    if topology is Topology.CUT and return_boundary_crossings is None:
        raise ValueError("CUT vehicle plans require ON--NO_EVENT replay crossings")

    replay_crossings = tuple(return_boundary_crossings or ())
    if topology is Topology.CUT and not replay_crossings:
        raise ValueError("CUT replay crossings must not be empty")

    block = loop_counts_for_block()
    plans: list[VehiclePlan] = []
    source_specs: dict[str, tuple[int, float, int, str]] = {}
    for source_index, depart_seconds in _source_departures(departure_end_seconds):
        ordinal = source_index + 1
        source_id = f"source_{ordinal:04d}"
        loops = block[source_index % len(block)]
        final_exit = _primary_exit_for_source(source_index)
        source_specs[source_id] = (ordinal, depart_seconds, loops, final_exit)

        if topology is Topology.ON:
            edges = ["SOURCE", "UPSTREAM", "DOWNSTREAM"]
            for _ in range(loops):
                edges.extend(("RETURN_OUT", "RETURN_IN", "UPSTREAM", "DOWNSTREAM"))
            edges.append(final_exit)
            plans.append(
                VehiclePlan(
                    vehicle_id=source_id,
                    route_id=f"route_{source_id}",
                    depart_seconds=depart_seconds,
                    depart_speed_mps=None,
                    edge_ids=tuple(edges),
                    source_edge_id="SOURCE",
                    parent_vehicle_id=None,
                    recirculation_count=loops,
                    segment_index=0,
                    final_exit=final_exit,
                )
            )
            continue

        source_edges = (
            ("SOURCE", "UPSTREAM", "DOWNSTREAM", final_exit)
            if loops == 0
            else ("SOURCE", "UPSTREAM", "DOWNSTREAM", "RETURN_OUT")
        )
        plans.append(
            VehiclePlan(
                vehicle_id=source_id,
                route_id=f"route_{source_id}",
                depart_seconds=depart_seconds,
                depart_speed_mps=None,
                edge_ids=tuple(source_edges),
                source_edge_id="SOURCE",
                parent_vehicle_id=None,
                recirculation_count=loops,
                segment_index=0,
                final_exit=final_exit,
            )
        )

    if topology is Topology.CUT:
        by_parent: dict[str, list[ReturnBoundaryCrossing]] = {}
        seen: set[tuple[str, int]] = set()
        for crossing in replay_crossings:
            if not isinstance(crossing, ReturnBoundaryCrossing):
                raise TypeError("return-boundary replay entries must be ReturnBoundaryCrossing")
            key = (crossing.parent_vehicle_id, crossing.segment_index)
            if key in seen:
                raise ValueError(f"duplicate return-boundary crossing for {key}")
            seen.add(key)
            if crossing.parent_vehicle_id not in source_specs:
                raise ValueError(
                    f"return-boundary crossing has unknown parent {crossing.parent_vehicle_id}"
                )
            _, source_depart_seconds, loops, final_exit = source_specs[
                crossing.parent_vehicle_id
            ]
            if crossing.segment_index < 1 or crossing.segment_index > loops:
                raise ValueError(
                    f"return-boundary segment is outside the parent route for {key}"
                )
            if crossing.final_exit != final_exit:
                raise ValueError(f"return-boundary final exit does not match {key}")
            if (
                not math.isfinite(crossing.depart_seconds)
                or crossing.depart_seconds <= source_depart_seconds
                or not math.isclose(
                    crossing.depart_seconds / STEP_SECONDS,
                    round(crossing.depart_seconds / STEP_SECONDS),
                    abs_tol=1e-9,
                )
            ):
                raise ValueError(f"return-boundary departure time is invalid for {key}")
            if (
                not math.isfinite(crossing.depart_speed_mps)
                or crossing.depart_speed_mps < 0.0
                or crossing.depart_speed_mps > 5.0 + 1e-9
            ):
                raise ValueError(f"return-boundary departure speed is invalid for {key}")
            by_parent.setdefault(crossing.parent_vehicle_id, []).append(crossing)

        for parent_vehicle_id, parent_crossings in by_parent.items():
            ordered = sorted(parent_crossings, key=lambda row: row.segment_index)
            observed_segments = [row.segment_index for row in ordered]
            if observed_segments != list(range(1, observed_segments[-1] + 1)):
                raise ValueError(
                    f"return-boundary segments are not a contiguous prefix for {parent_vehicle_id}"
                )
            if any(
                later.depart_seconds <= earlier.depart_seconds
                for earlier, later in zip(ordered, ordered[1:])
            ):
                raise ValueError(
                    f"return-boundary times are not increasing for {parent_vehicle_id}"
                )

        for crossing in replay_crossings:
            ordinal, _, loops, final_exit = source_specs[crossing.parent_vehicle_id]
            feed_id = f"feed_{ordinal:04d}_{crossing.segment_index:02d}"
            feed_exit = (
                "RETURN_OUT" if crossing.segment_index < loops else final_exit
            )
            plans.append(
                VehiclePlan(
                    vehicle_id=feed_id,
                    route_id=f"route_{feed_id}",
                    depart_seconds=crossing.depart_seconds,
                    depart_speed_mps=crossing.depart_speed_mps,
                    edge_ids=("RETURN_IN", "UPSTREAM", "DOWNSTREAM", feed_exit),
                    source_edge_id="RETURN_IN",
                    parent_vehicle_id=crossing.parent_vehicle_id,
                    recirculation_count=loops,
                    segment_index=crossing.segment_index,
                    final_exit=final_exit,
                )
            )

    return tuple(sorted(plans, key=lambda plan: (plan.depart_seconds, plan.vehicle_id)))


def is_pending_vehicle(
    scheduled_depart_time_seconds: float,
    current_time_seconds: float,
    inserted: bool,
) -> bool:
    """Whether a scheduled vehicle is due but has not entered the network."""

    return (
        not inserted
        and scheduled_depart_time_seconds <= current_time_seconds + 1e-9
    )


def primary_exit_service_state(
    time_seconds: float, event_arm: EventArm | str
) -> ServiceState:
    """Return the deterministic 10-second pulse-width service state at C."""

    event_arm = EventArm(event_arm)
    if event_arm is EventArm.NO_EVENT:
        return ServiceState(time_seconds, "NO_EVENT", 1.0, True, "GGG")
    if time_seconds < EVENT_ONSET_SECONDS:
        return ServiceState(time_seconds, "PRE_EVENT", 1.0, True, "GGG")
    if time_seconds < EVENT_MINIMUM_END_SECONDS:
        stage = "MINIMUM_SERVICE"
        target_fraction = MINIMUM_SERVICE_FRACTION
    elif time_seconds < EVENT_RECOVERY_END_SECONDS:
        stage = "LINEAR_RECOVERY"
        progress = (time_seconds - EVENT_MINIMUM_END_SECONDS) / (
            EVENT_RECOVERY_END_SECONDS - EVENT_MINIMUM_END_SECONDS
        )
        target_fraction = MINIMUM_SERVICE_FRACTION + progress * (
            1.0 - MINIMUM_SERVICE_FRACTION
        )
    else:
        return ServiceState(time_seconds, "RECOVERED", 1.0, True, "GGG")

    cycle_position = time_seconds % SERVICE_CYCLE_SECONDS
    primary_open = cycle_position < target_fraction * SERVICE_CYCLE_SECONDS - 1e-12
    return ServiceState(
        time_seconds=time_seconds,
        stage=stage,
        target_fraction=target_fraction,
        primary_exit_open=primary_open,
        red_yellow_green_state="GGG" if primary_open else "Grr",
    )


def persistent_intervals(
    flags: Sequence[bool],
    *,
    start_time_seconds: float,
    step_seconds: float = STEP_SECONDS,
    minimum_duration_seconds: float = MINIMUM_PERSISTENT_SECONDS,
) -> tuple[PersistentInterval, ...]:
    """Return all true intervals meeting the registered duration."""

    if step_seconds <= 0.0 or minimum_duration_seconds <= 0.0:
        raise ValueError("step and minimum duration must be positive")
    minimum_steps = math.ceil(minimum_duration_seconds / step_seconds - 1e-12)
    intervals: list[PersistentInterval] = []
    run_start: int | None = None
    for index, flag in enumerate((*flags, False)):
        if flag and run_start is None:
            run_start = index
        if not flag and run_start is not None:
            count = index - run_start
            if count >= minimum_steps:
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
    """Classify only the registered B-then-A upstream propagation path."""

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
        label=label,
        cascade_depth=depth,
        activation_order=order,
        b_intervals=b_intervals,
        a_intervals=a_intervals,
        first_b_start_seconds=first_b,
        first_a_start_seconds=first_a,
    )


def _serialize_xml(root: ET.Element) -> str:
    ET.indent(root, space="  ")
    return "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n" + ET.tostring(
        root, encoding="unicode", short_empty_elements=True
    ) + "\n"


def _nodes_xml(topology: Topology) -> str:
    root = ET.Element("nodes")
    nodes = (
        ("SOURCE_ORIGIN", -100.0, 0.0, "dead_end"),
        ("A", 0.0, 0.0, "priority"),
        ("B", 100.0, 0.0, "priority"),
        ("C", 200.0, 0.0, "traffic_light"),
        ("PRIMARY_SHARED_SINK", 300.0, 20.0, "dead_end"),
        ("PRIMARY_DEDICATED_SINK", 300.0, -20.0, "dead_end"),
    )
    for node_id, x, y, node_type in nodes:
        ET.SubElement(
            root,
            "node",
            id=node_id,
            x=str(x),
            y=str(y),
            type=node_type,
        )
    if topology is Topology.ON:
        ET.SubElement(root, "node", id="RETURN_MID", x="150", y="-100", type="priority")
    else:
        ET.SubElement(
            root, "node", id="RETURN_OUT_SINK", x="250", y="-100", type="dead_end"
        )
        ET.SubElement(
            root, "node", id="RETURN_IN_ORIGIN", x="-50", y="-100", type="dead_end"
        )
    return _serialize_xml(root)


def _edges_xml(topology: Topology) -> str:
    root = ET.Element("edges")
    return_out_to = "RETURN_MID" if topology is Topology.ON else "RETURN_OUT_SINK"
    return_in_from = "RETURN_MID" if topology is Topology.ON else "RETURN_IN_ORIGIN"
    edges = (
        ("SOURCE", "SOURCE_ORIGIN", "A", 100.0, 1),
        ("UPSTREAM", "A", "B", 100.0, 2),
        ("DOWNSTREAM", "B", "C", 100.0, 2),
        ("RETURN_OUT", "C", return_out_to, 50.0, 1),
        ("RETURN_IN", return_in_from, "A", 50.0, 1),
        ("PRIMARY_SHARED", "C", "PRIMARY_SHARED_SINK", 100.0, 1),
        ("PRIMARY_DEDICATED", "C", "PRIMARY_DEDICATED_SINK", 100.0, 1),
    )
    for edge_id, source, target, length, lane_count in edges:
        ET.SubElement(
            root,
            "edge",
            id=edge_id,
            **{
                "from": source,
                "to": target,
                "priority": "3",
                "numLanes": str(lane_count),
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
    link_index: int | None = None,
) -> None:
    attributes = {
        "from": from_edge,
        "to": to_edge,
        "fromLane": str(from_lane),
        "toLane": str(to_lane),
    }
    if link_index is not None:
        attributes.update({"tl": TLS_ID, "linkIndex": str(link_index)})
    ET.SubElement(root, "connection", **attributes)


def _connections_xml(case: PilotCase) -> str:
    root = ET.Element("connections")
    for upstream_lane in (0, 1):
        _connection(root, "SOURCE", "UPSTREAM", 0, upstream_lane)
        _connection(root, "RETURN_IN", "UPSTREAM", 0, upstream_lane)
        _connection(root, "UPSTREAM", "DOWNSTREAM", upstream_lane, upstream_lane)

    if case.approach_geometry is ApproachGeometry.SEPARATE_LANES:
        return_lane, shared_lane, dedicated_lane = 0, 1, 1
    else:
        return_lane, shared_lane, dedicated_lane = 0, 0, 1
    _connection(root, "DOWNSTREAM", "RETURN_OUT", return_lane, 0, link_index=0)
    _connection(root, "DOWNSTREAM", "PRIMARY_SHARED", shared_lane, 0, link_index=1)
    _connection(
        root,
        "DOWNSTREAM",
        "PRIMARY_DEDICATED",
        dedicated_lane,
        0,
        link_index=2,
    )
    if case.topology is Topology.ON:
        _connection(root, "RETURN_OUT", "RETURN_IN", 0, 0)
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
    ET.SubElement(logic, "phase", duration="100000", state="GGG")
    return _serialize_xml(root)


def _routes_xml(
    topology: Topology,
    departure_end_seconds: float,
    return_boundary_crossings: Sequence[ReturnBoundaryCrossing] | None = None,
) -> str:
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
    plans = build_vehicle_plans(
        topology,
        departure_end_seconds=departure_end_seconds,
        return_boundary_crossings=return_boundary_crossings,
    )
    for plan in plans:
        ET.SubElement(root, "route", id=plan.route_id, edges=" ".join(plan.edge_ids))
    for plan in plans:
        depart_speed = (
            "max"
            if plan.depart_speed_mps is None
            else format(plan.depart_speed_mps, ".12g")
        )
        attributes = {
            "id": plan.vehicle_id,
            "type": "deterministic_passenger",
            "route": plan.route_id,
            "depart": f"{plan.depart_seconds:.1f}",
            "departLane": "best",
            "departSpeed": depart_speed,
        }
        if plan.source_edge_id == "RETURN_IN":
            attributes["departPos"] = "0"
        ET.SubElement(root, "vehicle", **attributes)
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
    case: PilotCase,
    *,
    departure_end_seconds: float = RUN_END_SECONDS,
    return_boundary_crossings: Sequence[ReturnBoundaryCrossing] | None = None,
) -> dict[str, str]:
    """Generate the six plain XML inputs consumed by netconvert and SUMO."""

    if not isinstance(case, PilotCase):
        raise TypeError("case must be a PilotCase")
    return {
        "nodes.nod.xml": _nodes_xml(case.topology),
        "edges.edg.xml": _edges_xml(case.topology),
        "connections.con.xml": _connections_xml(case),
        "tls.tll.xml": _tls_xml(),
        "routes.rou.xml": _routes_xml(
            case.topology,
            departure_end_seconds,
            return_boundary_crossings=return_boundary_crossings,
        ),
        "pilot.sumocfg": _sumocfg_xml(),
    }


def _outcome_index(
    outcomes: Sequence[PilotOutcome],
) -> dict[tuple[Topology, ApproachGeometry, EventArm], PilotOutcome]:
    index: dict[tuple[Topology, ApproachGeometry, EventArm], PilotOutcome] = {}
    for outcome in outcomes:
        key = (
            outcome.case.topology,
            outcome.case.approach_geometry,
            outcome.case.event_arm,
        )
        if key in index:
            raise ValueError(f"duplicate outcome for {key}")
        index[key] = outcome
    expected = {
        (topology, geometry, event)
        for topology in Topology
        for geometry in ApproachGeometry
        for event in EventArm
    }
    if set(index) != expected:
        missing = sorted("/".join(member.value for member in key) for key in expected - set(index))
        raise ValueError(f"outcome matrix is incomplete: {missing}")
    return index


def _metrics_by_end(outcome: PilotOutcome) -> dict[float, EndpointMetrics]:
    metrics = {row.end_time_seconds: row for row in outcome.endpoint_metrics}
    if set(metrics) != set(ANALYSIS_END_TIMES_SECONDS):
        raise ValueError("outcome endpoint times do not match the fixed analysis windows")
    return metrics


def summarize_event_effects(
    outcomes: Sequence[PilotOutcome],
) -> tuple[dict[str, object], ...]:
    """Compute EVENT minus NO_EVENT within each topology and lane geometry."""

    index = _outcome_index(outcomes)
    rows: list[dict[str, object]] = []
    for topology in Topology:
        for geometry in ApproachGeometry:
            no_event = index[(topology, geometry, EventArm.NO_EVENT)]
            event = index[(topology, geometry, EventArm.EVENT)]
            no_metrics = _metrics_by_end(no_event)
            event_metrics = _metrics_by_end(event)
            endpoint_effects = []
            for end in ANALYSIS_END_TIMES_SECONDS:
                baseline = no_metrics[end]
                disturbed = event_metrics[end]
                endpoint_effects.append(
                    {
                        "end_time_seconds": end,
                        "network_vehicle_time_effect_seconds": (
                            disturbed.network_time_spent_vehicle_seconds
                            - baseline.network_time_spent_vehicle_seconds
                        ),
                        "external_queue_vehicle_time_effect_seconds": (
                            disturbed.external_queue_time_spent_vehicle_seconds
                            - baseline.external_queue_time_spent_vehicle_seconds
                        ),
                        "total_vehicle_time_effect_seconds": (
                            disturbed.total_vehicle_time_seconds
                            - baseline.total_vehicle_time_seconds
                        ),
                        "terminal_system_vehicle_count_effect": (
                            disturbed.terminal_system_vehicle_count
                            - baseline.terminal_system_vehicle_count
                        ),
                    }
                )
            rows.append(
                {
                    "topology": topology.value,
                    "approach_geometry": geometry.value,
                    "no_event_classification": no_event.classification,
                    "event_classification": event.classification,
                    "endpoint_effects": tuple(endpoint_effects),
                }
            )
    return tuple(rows)


def _sign_matches(value: float, expected: str) -> bool:
    if expected == "NEGATIVE":
        return value < 0.0
    if expected == "POSITIVE":
        return value > 0.0
    raise ValueError(f"unsupported sign {expected}")


def summarize_cut_minus_on(
    event_effects: Sequence[Mapping[str, object]],
) -> dict[str, object]:
    """Compute fixed CUT-minus-ON differences in event effects and disposition."""

    index = {
        (str(row["topology"]), str(row["approach_geometry"])): row
        for row in event_effects
    }
    geometry_rows: list[dict[str, object]] = []
    all_conditions = True
    expected_depths = {
        ApproachGeometry.SEPARATE_LANES: {Topology.ON: 2, Topology.CUT: 1},
        ApproachGeometry.SHARED_APPROACH: {Topology.ON: 2, Topology.CUT: 2},
    }
    expected_total_sign = {
        ApproachGeometry.SEPARATE_LANES: "NEGATIVE",
        ApproachGeometry.SHARED_APPROACH: "POSITIVE",
    }

    for geometry in ApproachGeometry:
        on = index[(Topology.ON.value, geometry.value)]
        cut = index[(Topology.CUT.value, geometry.value)]
        on_classification = on["event_classification"]
        cut_classification = cut["event_classification"]
        if not isinstance(on_classification, CascadeClassification) or not isinstance(
            cut_classification, CascadeClassification
        ):
            raise TypeError("event classifications must be CascadeClassification values")
        depth_check = (
            on_classification.cascade_depth == expected_depths[geometry][Topology.ON]
            and cut_classification.cascade_depth == expected_depths[geometry][Topology.CUT]
        )

        on_endpoints = {
            float(row["end_time_seconds"]): row
            for row in on["endpoint_effects"]  # type: ignore[union-attr]
        }
        cut_endpoints = {
            float(row["end_time_seconds"]): row
            for row in cut["endpoint_effects"]  # type: ignore[union-attr]
        }
        endpoint_rows = []
        total_sign_checks = []
        for end in ANALYSIS_END_TIMES_SECONDS:
            on_endpoint = on_endpoints[end]
            cut_endpoint = cut_endpoints[end]
            total_did = float(cut_endpoint["total_vehicle_time_effect_seconds"]) - float(
                on_endpoint["total_vehicle_time_effect_seconds"]
            )
            terminal_did = float(
                cut_endpoint["terminal_system_vehicle_count_effect"]
            ) - float(on_endpoint["terminal_system_vehicle_count_effect"])
            total_sign_ok = _sign_matches(total_did, expected_total_sign[geometry])
            total_sign_checks.append(total_sign_ok)
            endpoint_rows.append(
                {
                    "end_time_seconds": end,
                    "network_vehicle_time_difference_in_differences_seconds": float(
                        cut_endpoint["network_vehicle_time_effect_seconds"]
                    )
                    - float(on_endpoint["network_vehicle_time_effect_seconds"]),
                    "external_queue_vehicle_time_difference_in_differences_seconds": float(
                        cut_endpoint["external_queue_vehicle_time_effect_seconds"]
                    )
                    - float(on_endpoint["external_queue_vehicle_time_effect_seconds"]),
                    "total_vehicle_time_difference_in_differences_seconds": total_did,
                    "terminal_system_vehicle_count_difference_in_differences": terminal_did,
                    "total_vehicle_time_sign_match": total_sign_ok,
                }
            )
        tail_terminal_check = (
            endpoint_rows[-1]["terminal_system_vehicle_count_difference_in_differences"] < 0
        )
        geometry_passed = depth_check and all(total_sign_checks) and tail_terminal_check
        all_conditions = all_conditions and geometry_passed
        geometry_rows.append(
            {
                "approach_geometry": geometry.value,
                "on_event_classification": on_classification,
                "cut_event_classification": cut_classification,
                "classification_match": depth_check,
                "endpoint_differences_in_differences": tuple(endpoint_rows),
                "tail_terminal_sign_match": tail_terminal_check,
                "all_conditions_met": geometry_passed,
            }
        )

    return {
        "status": "CORRESPONDENCE_MET" if all_conditions else "CORRESPONDENCE_NOT_MET",
        "all_conditions_met": all_conditions,
        "geometries": tuple(geometry_rows),
        "action": (
            "CONTINUE_TO_REAL_ENDPOINT_MAPPING_AS_DEVELOPMENT"
            if all_conditions
            else "LIMIT_CTM_FINDING_AND_PIVOT_MECHANISM"
        ),
    }
