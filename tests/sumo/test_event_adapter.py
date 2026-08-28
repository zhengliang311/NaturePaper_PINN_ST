from __future__ import annotations

import inspect
import json
import math
from xml.etree import ElementTree

import pytest

from cascade_pinn.sumo.adapter_plan import (
    OBSERVATION_TIMES_MS,
    OperationRole,
    build_adapter_plan_template,
)
from cascade_pinn.sumo.event_adapter import (
    REQUESTED_TASK_BOUNDARIES_MS,
    AuditOperation,
    AuditPhase,
    AuditStatus,
    BoundaryAuditRecord,
    BoundaryExecutionError,
    BoundaryPort,
    CoordinatorIndeterminateError,
    CoordinatorPort,
    CoordinatorState,
    ExecutionTraceJournal,
    ExecutionTraceRecord,
    GrandfatherStepLedgerEvidence,
    LaneGetterCallStatus,
    OnsetLedgerEvidence,
    LaneRawField,
    TraceFlushAck,
    TraceRecordType,
    TraciTransactionExecutor,
    V04SixBoundaryCoordinator,
    capture_dual_lane_raw_snapshot,
    coordinator_compatibility_report,
    execute_boundary,
    validate_coordinator_authority,
)
from cascade_pinn.sumo.event_schedule import (
    EVENT_LANES,
    EVENT_ONSET_MS,
    IMPAIRMENT_END_MS,
    RECOVERY_END_MS,
    BaselineLaneState,
    BaselineSnapshot,
    PairMember,
    Severity,
    boundary_plan,
)
from cascade_pinn.sumo.grandfather import ViaTargetBinding, ViaTargetMapping
from cascade_pinn.sumo.mapping_bundle import (
    EventLaneBaselineRecord,
    MappingBaselineBundle,
    build_mapping_baseline_bundle,
)
from cascade_pinn.sumo.netconvert_validation import (
    validate_compiled_network_xml,
)
from cascade_pinn.sumo.runtime_options import (
    FROZEN_RUNTIME_OPTIONS,
    RuntimeOptionFlushReceipt,
    capture_runtime_option_readbacks,
    option_lock_sha256,
    validate_durable_runtime_option_evidence,
)


CONTRACT_SHA256 = "0" * 64


class InjectedPortFailure(RuntimeError):
    pass


class MemorySink:
    def __init__(self, *, fail_attempt: int | None = None) -> None:
        self.records: list[BoundaryAuditRecord] = []
        self.fail_attempt = fail_attempt
        self.attempts = 0

    def append_and_flush(self, record: BoundaryAuditRecord) -> None:
        attempt = self.attempts
        self.attempts += 1
        if attempt == self.fail_attempt:
            raise OSError("injected durable-audit failure")
        self.records.append(record)


class FakeBoundaryPort:
    def __init__(
        self,
        baseline: BaselineSnapshot,
        sink: MemorySink,
        *,
        fail_at: int | None = None,
    ) -> None:
        self.sink = sink
        self.fail_at = fail_at
        self.calls: list[tuple[object, ...]] = []
        self.states = {
            lane.lane_id: {
                "allowed": lane.allowed_classes,
                "disallowed": lane.disallowed_classes,
                "speed": lane.max_speed_mps,
            }
            for lane in baseline.lanes
        }
        self.baseline_disallowed = {
            lane.lane_id: lane.disallowed_classes for lane in baseline.lanes
        }
        self.routes = {
            "veh-a": ("west", "u", "east"),
            "veh-b": ("south", "u", "north"),
        }
        self.drift_vehicle: str | None = None
        self.bad_allowed_lane: str | None = None
        self.bad_disallowed_lane: str | None = None
        self.bad_speed_lane: str | None = None

    def _touch(self, call: tuple[object, ...]) -> None:
        call_index = len(self.calls)
        self.calls.append(call)
        if call[0] in {
            "set_disallowed",
            "set_allowed",
            "set_max_speed",
            "update_best_lanes",
        }:
            expected = {
                "set_disallowed": AuditOperation.SET_DISALLOWED,
                "set_allowed": AuditOperation.SET_ALLOWED,
                "set_max_speed": AuditOperation.SET_MAX_SPEED,
                "update_best_lanes": AuditOperation.UPDATE_BEST_LANES,
            }[call[0]]
            assert self.sink.records[-1].phase is AuditPhase.INTENT
            assert self.sink.records[-1].operation is expected
        if call_index == self.fail_at:
            raise InjectedPortFailure(f"injected port call failure {call_index}")

    def set_disallowed(self, lane_id: str, classes: tuple[str, ...]) -> None:
        self._touch(("set_disallowed", lane_id, classes))
        self.states[lane_id]["allowed"] = ()
        self.states[lane_id]["disallowed"] = classes

    def set_allowed(self, lane_id: str, classes: tuple[str, ...]) -> None:
        self._touch(("set_allowed", lane_id, classes))
        self.states[lane_id]["allowed"] = classes
        self.states[lane_id]["disallowed"] = self.baseline_disallowed[lane_id]

    def set_max_speed(self, lane_id: str, speed_mps: float) -> None:
        self._touch(("set_max_speed", lane_id, speed_mps))
        self.states[lane_id]["speed"] = speed_mps

    def get_allowed(self, lane_id: str) -> tuple[str, ...]:
        self._touch(("get_allowed", lane_id))
        if lane_id == self.bad_allowed_lane:
            return ("truck",)
        return self.states[lane_id]["allowed"]  # type: ignore[return-value]

    def get_disallowed(self, lane_id: str) -> tuple[str, ...]:
        self._touch(("get_disallowed", lane_id))
        if lane_id == self.bad_disallowed_lane:
            return ()
        return self.states[lane_id]["disallowed"]  # type: ignore[return-value]

    def get_max_speed(self, lane_id: str) -> float:
        self._touch(("get_max_speed", lane_id))
        speed = self.states[lane_id]["speed"]
        assert type(speed) is float
        if lane_id == self.bad_speed_lane:
            return math.nextafter(speed, math.inf)
        return speed

    def get_vehicle_route(self, vehicle_id: str) -> tuple[str, ...]:
        self._touch(("get_vehicle_route", vehicle_id))
        return self.routes[vehicle_id]

    def update_best_lanes(self, vehicle_id: str) -> None:
        self._touch(("update_best_lanes", vehicle_id))
        if vehicle_id == self.drift_vehicle:
            self.routes[vehicle_id] = tuple(reversed(self.routes[vehicle_id]))


def _baseline() -> BaselineSnapshot:
    return BaselineSnapshot(
        (
            BaselineLaneState("u_c_1", ("passenger",), ("bus",), 13.89),
            BaselineLaneState("u_c_0", ("passenger",), ("bus",), 12.5),
        )
    )


def _execute(
    port: FakeBoundaryPort,
    sink: MemorySink,
    *,
    member: PairMember = PairMember.EVENT,
    severity: Severity = Severity.FULL_TWO_OF_TWO_LANES,
    time_ms: int = IMPAIRMENT_END_MS,
    vehicle_ids: tuple[str, ...] = ("veh-b", "veh-a"),
):
    return execute_boundary(
        port,
        sink,
        _baseline(),
        contract_sha256=CONTRACT_SHA256,
        pair_member=member,
        severity=severity,
        time_ms=time_ms,
        active_passenger_vehicle_ids=vehicle_ids,
    )


def test_boundary_port_has_no_simulation_step_surface() -> None:
    assert "simulationStep" not in BoundaryPort.__dict__
    assert "simulation_step" not in BoundaryPort.__dict__
    assert "plan" not in inspect.signature(execute_boundary).parameters


def test_full_first_recovery_executes_frozen_order_and_sorted_updates() -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink)

    result = _execute(port, sink)

    assert port.calls == [
        ("set_max_speed", "u_c_0", 12.5 * 0.25),
        ("set_max_speed", "u_c_1", 13.89 * 0.25),
        ("set_allowed", "u_c_0", ("passenger",)),
        ("set_allowed", "u_c_1", ("passenger",)),
        ("get_allowed", "u_c_0"),
        ("get_disallowed", "u_c_0"),
        ("get_max_speed", "u_c_0"),
        ("get_allowed", "u_c_1"),
        ("get_disallowed", "u_c_1"),
        ("get_max_speed", "u_c_1"),
        ("get_vehicle_route", "veh-a"),
        ("update_best_lanes", "veh-a"),
        ("get_vehicle_route", "veh-a"),
        ("get_vehicle_route", "veh-b"),
        ("update_best_lanes", "veh-b"),
        ("get_vehicle_route", "veh-b"),
    ]
    assert result.updated_vehicle_ids == ("veh-a", "veh-b")
    assert tuple(state.lane_id for state in result.observed_lane_states) == EVENT_LANES
    assert result.audit_record_count == len(sink.records) == 26
    assert [record.sequence_index for record in sink.records] == list(range(26))
    for offset in range(0, 8, 2):
        assert sink.records[offset].phase is AuditPhase.INTENT
        assert sink.records[offset + 1].status is AuditStatus.SUCCEEDED


def test_route_hashes_are_recorded_before_and_after_each_update() -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink)

    _execute(port, sink, vehicle_ids=("veh-a",))

    route_records = [
        record
        for record in sink.records
        if record.operation
        in {AuditOperation.GET_ROUTE_BEFORE, AuditOperation.GET_ROUTE_AFTER}
    ]
    assert [record.operation for record in route_records] == [
        AuditOperation.GET_ROUTE_BEFORE,
        AuditOperation.GET_ROUTE_AFTER,
    ]
    payloads = [json.loads(record.payload_json) for record in route_records]
    assert payloads[0]["route_sha256"] == payloads[1]["route_sha256"]
    assert payloads[0]["route"] == ["west", "u", "east"]


@pytest.mark.parametrize("fail_at", range(16))
def test_every_first_recovery_port_call_failure_is_fail_closed(fail_at: int) -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink, fail_at=fail_at)

    with pytest.raises(BoundaryExecutionError):
        _execute(port, sink)

    assert len(port.calls) == fail_at + 1
    assert sink.records
    assert sink.records[-1].phase is AuditPhase.RECEIPT
    assert sink.records[-1].status is AuditStatus.FAILED
    assert sink.records[-1].error_type == "InjectedPortFailure"


def test_partial_setter_failure_retains_prior_mutations_and_flushed_evidence() -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink, fail_at=2)

    with pytest.raises(BoundaryExecutionError):
        _execute(port, sink)

    assert port.states["u_c_0"]["speed"] == 12.5 * 0.25
    assert port.states["u_c_1"]["speed"] == 13.89 * 0.25
    assert port.states["u_c_0"]["allowed"] == ("passenger",)
    assert [record.status for record in sink.records[:5]] == [
        AuditStatus.INTENDED,
        AuditStatus.SUCCEEDED,
        AuditStatus.INTENDED,
        AuditStatus.SUCCEEDED,
        AuditStatus.INTENDED,
    ]
    assert sink.records[-1].status is AuditStatus.FAILED


def test_intent_flush_failure_prevents_the_first_setter() -> None:
    sink = MemorySink(fail_attempt=0)
    port = FakeBoundaryPort(_baseline(), sink)

    with pytest.raises(OSError, match="durable-audit"):
        _execute(port, sink)

    assert port.calls == []
    assert sink.records == []


def test_receipt_flush_failure_stops_after_an_evidenced_intent() -> None:
    sink = MemorySink(fail_attempt=1)
    port = FakeBoundaryPort(_baseline(), sink)

    with pytest.raises(OSError, match="durable-audit"):
        _execute(port, sink)

    assert port.calls == [("set_max_speed", "u_c_0", 12.5 * 0.25)]
    assert len(sink.records) == 1
    assert sink.records[0].phase is AuditPhase.INTENT
    assert port.states["u_c_0"]["speed"] == 12.5 * 0.25


@pytest.mark.parametrize(
    "bad_field",
    ["bad_allowed_lane", "bad_disallowed_lane", "bad_speed_lane"],
)
def test_incorrect_readback_fails_with_a_verification_receipt(bad_field: str) -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink)
    setattr(port, bad_field, "u_c_0")

    with pytest.raises(BoundaryExecutionError):
        _execute(
            port,
            sink,
            member=PairMember.NO_EVENT,
            time_ms=EVENT_ONSET_MS,
        )

    assert sink.records[-1].operation is AuditOperation.VERIFY_LANE_STATE
    assert sink.records[-1].status is AuditStatus.FAILED


def test_no_event_is_read_only_for_both_lanes_even_with_vehicle_ids() -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink)

    result = _execute(
        port,
        sink,
        member=PairMember.NO_EVENT,
        time_ms=EVENT_ONSET_MS,
    )

    assert port.calls == [
        ("get_allowed", "u_c_0"),
        ("get_disallowed", "u_c_0"),
        ("get_max_speed", "u_c_0"),
        ("get_allowed", "u_c_1"),
        ("get_disallowed", "u_c_1"),
        ("get_max_speed", "u_c_1"),
    ]
    assert result.updated_vehicle_ids == ()
    assert all(record.phase is AuditPhase.RECEIPT for record in sink.records)
    assert not any(
        record.operation is AuditOperation.UPDATE_BEST_LANES
        for record in sink.records
    )


def test_final_recovery_boundary_only_writes_speed_and_never_updates() -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink)

    result = _execute(port, sink, time_ms=RECOVERY_END_MS)

    assert port.calls[:2] == [
        ("set_max_speed", "u_c_0", 12.5),
        ("set_max_speed", "u_c_1", 13.89),
    ]
    assert len(port.calls) == 8
    assert not any(call[0] in {"set_allowed", "set_disallowed"} for call in port.calls)
    assert not any(call[0] == "update_best_lanes" for call in port.calls)
    assert result.updated_vehicle_ids == ()


def test_partial_event_reads_both_lanes_before_sorted_vehicle_updates() -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink)

    _execute(
        port,
        sink,
        severity=Severity.PARTIAL_ONE_OF_TWO_LANES,
        time_ms=EVENT_ONSET_MS,
    )

    assert port.calls[0] == (
        "set_disallowed",
        "u_c_1",
        ("bus", "passenger"),
    )
    assert port.calls[1:7] == [
        ("get_allowed", "u_c_0"),
        ("get_disallowed", "u_c_0"),
        ("get_max_speed", "u_c_0"),
        ("get_allowed", "u_c_1"),
        ("get_disallowed", "u_c_1"),
        ("get_max_speed", "u_c_1"),
    ]
    assert [call for call in port.calls if call[0] == "update_best_lanes"] == [
        ("update_best_lanes", "veh-a"),
        ("update_best_lanes", "veh-b"),
    ]


def test_route_reordering_by_update_best_lanes_is_a_hard_failure() -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink)
    port.drift_vehicle = "veh-a"

    with pytest.raises(BoundaryExecutionError, match="routeUnchanged"):
        _execute(port, sink, vehicle_ids=("veh-a",))

    assert sink.records[-1].operation is AuditOperation.VERIFY_ROUTE_UNCHANGED
    assert sink.records[-1].status is AuditStatus.FAILED
    payload = json.loads(sink.records[-1].payload_json)
    assert payload["before_route_sha256"] != payload["after_route_sha256"]


def test_route_order_and_duplicate_edges_are_preserved_in_hashing() -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink)
    port.routes["veh-a"] = ("west", "loop", "west", "east")

    result = _execute(port, sink, vehicle_ids=("veh-a",))

    assert result.updated_vehicle_ids == ("veh-a",)
    before = next(
        record
        for record in sink.records
        if record.operation is AuditOperation.GET_ROUTE_BEFORE
    )
    assert json.loads(before.payload_json)["route"] == [
        "west",
        "loop",
        "west",
        "east",
    ]


def test_duplicate_passenger_ids_fail_before_any_port_or_audit_call() -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink)

    with pytest.raises(ValueError, match="duplicate"):
        _execute(port, sink, vehicle_ids=("veh-a", "veh-a"))

    assert port.calls == []
    assert sink.records == []


def test_external_plan_keyword_is_rejected_without_side_effects() -> None:
    sink = MemorySink()
    port = FakeBoundaryPort(_baseline(), sink)
    plan = boundary_plan(
        _baseline(),
        contract_sha256=CONTRACT_SHA256,
        pair_member=PairMember.EVENT,
        severity=Severity.FULL_TWO_OF_TWO_LANES,
        time_ms=IMPAIRMENT_END_MS,
    )
    kwargs = {
        "contract_sha256": CONTRACT_SHA256,
        "pair_member": PairMember.EVENT,
        "severity": Severity.FULL_TWO_OF_TWO_LANES,
        "time_ms": IMPAIRMENT_END_MS,
        "active_passenger_vehicle_ids": (),
        "plan": plan,
    }

    with pytest.raises(TypeError, match="unexpected keyword argument 'plan'"):
        execute_boundary(port, sink, _baseline(), **kwargs)  # type: ignore[arg-type]

    assert port.calls == []
    assert sink.records == []


_MOVEMENTS = (
    ("U1_ST", "U1", "u_w", 1, "u_c", 1, 0, ":U1_2_0"),
    ("U1_DIV", "U1", "u_w", 0, "x1_down", 0, 1, ":U1_1_0"),
    ("U1_MERGE", "U1", "x1_up", 0, "u_c", 0, 2, ":U1_0_0"),
    ("L1_ST", "L1", "l_w", 0, "l_c", 0, 0, ":L1_1_0"),
    ("L1_DIV", "L1", "l_w", 1, "x1_up", 0, 1, ":L1_2_0"),
    ("L1_MERGE", "L1", "x1_down", 0, "l_c", 1, 2, ":L1_0_0"),
    ("U2_ST", "U2", "u_c", 1, "u_e", 0, 0, ":U2_2_0"),
    ("U2_DIV", "U2", "u_c", 0, "x2_down", 0, 1, ":U2_1_0"),
    ("U2_MERGE", "U2", "x2_up", 0, "u_e", 0, 2, ":U2_0_0"),
    ("L2_ST", "L2", "l_c", 0, "l_e", 0, 0, ":L2_1_0"),
    ("L2_DIV", "L2", "l_c", 1, "x2_up", 0, 1, ":L2_2_0"),
    ("L2_MERGE", "L2", "x2_down", 0, "l_e", 0, 2, ":L2_0_0"),
)
_EDGE_LANES = {
    "u_w": 2,
    "u_c": 2,
    "u_e": 1,
    "l_w": 2,
    "l_c": 2,
    "l_e": 1,
    "x1_down": 1,
    "x1_up": 1,
    "x2_down": 1,
    "x2_up": 1,
}
_TLS_IDS = ("U1", "L1", "U2", "L2")
_NODE_IDS = ("U0", "U1", "U2", "U3", "L0", "L1", "L2", "L3")
_PHASES = (
    ("28", "GGr", "CORRIDOR_GREEN"),
    ("3", "yyr", "CORRIDOR_YELLOW"),
    ("2", "rrr", "ALL_RED_1"),
    ("22", "rrG", "CONNECTOR_GREEN"),
    ("3", "rry", "CONNECTOR_YELLOW"),
    ("2", "rrr", "ALL_RED_2"),
)
PRELAUNCH_HEAD_SHA256 = "1" * 64
PRELAUNCH_RECORD_COUNT = 31
_TEST_MAPPING_BUNDLE: MappingBaselineBundle | None = None


def _synthetic_compiled_network() -> bytes:
    root = ElementTree.Element("net")
    for edge_id, lane_count in _EDGE_LANES.items():
        edge = ElementTree.SubElement(root, "edge", {"id": edge_id})
        for lane_index in range(lane_count):
            ElementTree.SubElement(
                edge,
                "lane",
                {"id": f"{edge_id}_{lane_index}"},
            )
    for node_id in _NODE_IDS:
        attributes = {"id": node_id}
        if node_id in _TLS_IDS:
            attributes["intLanes"] = " ".join(
                f":{node_id}_{index}_0" for index in range(3)
            )
        junction = ElementTree.SubElement(root, "junction", attributes)
        if node_id in _TLS_IDS:
            for index in range(3):
                ElementTree.SubElement(
                    junction,
                    "request",
                    {"index": str(index), "response": "000", "foes": "000"},
                )
    for (
        _movement_id,
        tls_id,
        source,
        source_lane,
        target,
        target_lane,
        link_index,
        via_lane,
    ) in _MOVEMENTS:
        ElementTree.SubElement(
            root,
            "connection",
            {
                "from": source,
                "fromLane": str(source_lane),
                "linkIndex": str(link_index),
                "tl": tls_id,
                "to": target,
                "toLane": str(target_lane),
                "via": via_lane,
            },
        )
    offsets = {"U1": "0", "L1": "15", "U2": "30", "L2": "45"}
    for tls_id in _TLS_IDS:
        for program_id in ("OFFSET_0", "OFFSET_STAGGERED"):
            logic = ElementTree.SubElement(
                root,
                "tlLogic",
                {
                    "id": tls_id,
                    "offset": (
                        "0" if program_id == "OFFSET_0" else offsets[tls_id]
                    ),
                    "programID": program_id,
                    "type": "static",
                },
            )
            for duration, state, name in _PHASES:
                ElementTree.SubElement(
                    logic,
                    "phase",
                    {"duration": duration, "name": name, "state": state},
                )
    return ElementTree.tostring(root, encoding="utf-8")


def _mapping_bundle() -> MappingBaselineBundle:
    global _TEST_MAPPING_BUNDLE
    if _TEST_MAPPING_BUNDLE is None:
        _TEST_MAPPING_BUNDLE = build_mapping_baseline_bundle(
            compiled_network_xml=_synthetic_compiled_network(),
            netconvert_version="1.25.0",
            event_lane_baseline_records=tuple(
                EventLaneBaselineRecord(
                    lane.lane_id,
                    lane.allowed_classes,
                    lane.disallowed_classes,
                    lane.max_speed_mps,
                )
                for lane in _baseline().lanes
            ),
        )
    return _TEST_MAPPING_BUNDLE


class TraceMemorySink:
    def __init__(self, *, fail_predicate=None, tamper_ack: bool = False) -> None:
        self.records: list[ExecutionTraceRecord] = []
        self.fail_predicate = fail_predicate
        self.tamper_ack = tamper_ack
        self.attempts = 0

    def append_and_flush(self, record: ExecutionTraceRecord) -> TraceFlushAck:
        self.attempts += 1
        if self.fail_predicate is not None and self.fail_predicate(record):
            raise OSError("injected trace flush failure")
        self.records.append(record)
        record_sha = "f" * 64 if self.tamper_ack else record.record_sha256
        return TraceFlushAck(record.trace_sequence, record_sha, True)


class FakeRuntimeOptionPort:
    def get_option(self, option_name: str) -> str:
        return next(
            spec.raw_argument
            for spec in FROZEN_RUNTIME_OPTIONS
            if spec.option_name == option_name
        )


class FakeCoordinatorPort:
    def __init__(self, baseline: BaselineSnapshot) -> None:
        self.time_seconds = 0.0
        self.calls: list[tuple[object, ...]] = []
        self.fail_once: str | None = None
        self.failed = False
        self.invalid_allowed_lane: str | None = None
        self.route_drift_vehicle: str | None = None
        self.states = {
            lane.lane_id: {
                "allowed": lane.allowed_classes,
                "disallowed": lane.disallowed_classes,
                "speed": lane.max_speed_mps,
            }
            for lane in baseline.lanes
        }
        self.baseline_disallowed = {
            lane.lane_id: lane.disallowed_classes for lane in baseline.lanes
        }
        self.vehicle_ids: tuple[str, ...] = ()
        self.vehicle_types: dict[str, str] = {}
        self.type_classes: dict[str, str] = {}
        self.vehicle_lanes: dict[str, str] = {}
        self.routes: dict[str, tuple[str, ...]] = {}
        self.terminal_partition = {
            "planned": [],
            "pending": [],
            "arrived": [],
            "removed": [],
            "on_network_active": [],
            "teleport_buffer": [],
            "registered": [],
        }

    def _touch(self, name: str, *arguments: object) -> None:
        self.calls.append((name, self.time_seconds, *arguments))
        if name == self.fail_once and not self.failed:
            self.failed = True
            raise InjectedPortFailure(f"injected coordinator failure: {name}")

    def get_time(self) -> float:
        self._touch("simulation.getTime")
        return self.time_seconds

    def get_vehicle_ids(self) -> tuple[str, ...]:
        self._touch("vehicle.getIDList")
        return self.vehicle_ids

    def get_vehicle_type_id(self, vehicle_id: str) -> str:
        self._touch("vehicle.getTypeID", vehicle_id)
        return self.vehicle_types[vehicle_id]

    def get_vehicle_class_for_type(self, type_id: str) -> str:
        self._touch("vehicletype.getVehicleClass", type_id)
        return self.type_classes[type_id]

    def get_vehicle_lane_id(self, vehicle_id: str) -> str:
        self._touch("vehicle.getLaneID", vehicle_id)
        return self.vehicle_lanes[vehicle_id]

    def set_disallowed(self, lane_id: str, classes: tuple[str, ...]) -> None:
        self._touch("lane.setDisallowed", lane_id, classes)
        self.states[lane_id]["allowed"] = ()
        self.states[lane_id]["disallowed"] = classes

    def set_allowed(self, lane_id: str, classes: tuple[str, ...]) -> None:
        self._touch("lane.setAllowed", lane_id, classes)
        self.states[lane_id]["allowed"] = classes
        self.states[lane_id]["disallowed"] = self.baseline_disallowed[lane_id]

    def set_max_speed(self, lane_id: str, speed_mps: float) -> None:
        self._touch("lane.setMaxSpeed", lane_id, speed_mps)
        self.states[lane_id]["speed"] = speed_mps

    def get_allowed(self, lane_id: str) -> tuple[str, ...]:
        self._touch("lane.getAllowed", lane_id)
        value = self.states[lane_id]["allowed"]
        if lane_id == self.invalid_allowed_lane:
            return list(value)  # type: ignore[return-value]
        return value  # type: ignore[return-value]

    def get_disallowed(self, lane_id: str) -> tuple[str, ...]:
        self._touch("lane.getDisallowed", lane_id)
        return self.states[lane_id]["disallowed"]  # type: ignore[return-value]

    def get_max_speed(self, lane_id: str) -> float:
        self._touch("lane.getMaxSpeed", lane_id)
        value = self.states[lane_id]["speed"]
        assert type(value) is float
        return value

    def get_vehicle_route(self, vehicle_id: str) -> tuple[str, ...]:
        self._touch("vehicle.getRoute", vehicle_id)
        return self.routes[vehicle_id]

    def update_best_lanes(self, vehicle_id: str) -> None:
        self._touch("vehicle.updateBestLanes", vehicle_id)
        if vehicle_id == self.route_drift_vehicle:
            self.routes[vehicle_id] = tuple(reversed(self.routes[vehicle_id]))

    def get_terminal_partition_snapshot(self) -> dict[str, object]:
        self._touch("ledger.getTerminalPartitionSnapshot")
        return self.terminal_partition

    def simulation_step(self) -> None:
        self._touch("simulationStep")
        self.time_seconds += 0.5


def _validated_runtime_options():
    evidence = capture_runtime_option_readbacks(FakeRuntimeOptionPort())
    receipt = RuntimeOptionFlushReceipt(
        "runtime_option_readback.json",
        len(evidence.records),
        option_lock_sha256(),
        evidence.readback_sha256,
        1,
        True,
        True,
    )
    return validate_durable_runtime_option_evidence(evidence, receipt)


def _via_mapping(severity: Severity) -> ViaTargetMapping:
    bundle = _mapping_bundle()
    rows = tuple(
        row
        for row in bundle.derived_via_to_affected_lane_pairs
        if row.severity_id == severity.value
    )
    report = validate_compiled_network_xml(
        bundle._compiled_network_xml,
        netconvert_version=bundle._netconvert_version,
    )
    movement_hash = report["movement_binding_sha256"]
    assert type(movement_hash) is str
    return ViaTargetMapping(
        severity,
        tuple(
            ViaTargetBinding(row.exact_via_lane_id, row.affected_lane_id)
            for row in rows
        ),
        movement_hash,
        bundle.compiled_network_sha256,
    )


def _coordinator_parts(
    *,
    member: PairMember = PairMember.EVENT,
    severity: Severity = Severity.PARTIAL_ONE_OF_TWO_LANES,
    sink: TraceMemorySink | None = None,
):
    bundle = _mapping_bundle()
    options = _validated_runtime_options()
    plan = build_adapter_plan_template(
        _baseline(),
        mapping_bundle=bundle,
        runtime_option_evidence=options,
        contract_sha256=CONTRACT_SHA256,
        prelaunch_traci_trace_record_count=PRELAUNCH_RECORD_COUNT,
        prelaunch_traci_trace_head_sha256=PRELAUNCH_HEAD_SHA256,
        pair_member=member,
        severity=severity,
    )
    authority = validate_coordinator_authority(
        bundle,
        options,
        plan,
        contract_sha256=CONTRACT_SHA256,
        prelaunch_traci_trace_record_count=PRELAUNCH_RECORD_COUNT,
        prelaunch_traci_trace_head_sha256=PRELAUNCH_HEAD_SHA256,
        declared_plan_template_sha256=plan.adapter_plan_template_sha256,
    )
    mapping = _via_mapping(severity) if member is PairMember.EVENT else None
    trace_sink = TraceMemorySink() if sink is None else sink
    port = FakeCoordinatorPort(_baseline())
    coordinator = V04SixBoundaryCoordinator(
        authority,
        port,
        trace_sink,
        grandfather_mapping=mapping,
    )
    return coordinator, port, trace_sink, authority, mapping


LEDGER_HEAD_SHA256 = "2" * 64


def _onset_ledger_evidence(
    active_ids: tuple[str, ...],
    *,
    teleport_buffer_ids: tuple[str, ...] = (),
) -> OnsetLedgerEvidence:
    return OnsetLedgerEvidence.from_durable_snapshot(
        active_ids,
        teleport_buffer_ids,
        record_count=1,
        head_sha256=LEDGER_HEAD_SHA256,
    )


def _step_ledger_evidence(
    time_ms: int,
    active_ids: tuple[str, ...],
    *,
    teleport_buffer_ids: tuple[str, ...] = (),
    arrived_ids: tuple[str, ...] = (),
    removed_ids: tuple[str, ...] = (),
    teleport_started_ids: tuple[str, ...] = (),
    teleport_ended_ids: tuple[str, ...] = (),
) -> GrandfatherStepLedgerEvidence:
    return GrandfatherStepLedgerEvidence.from_durable_snapshot(
        time_ms,
        active_ids,
        ledger_teleport_buffer_ids=teleport_buffer_ids,
        arrived_ids=arrived_ids,
        removed_ids=removed_ids,
        teleport_started_ids=teleport_started_ids,
        teleport_ended_ids=teleport_ended_ids,
        record_count=time_ms // 500,
        head_sha256=LEDGER_HEAD_SHA256,
    )


def _execute_coordinator_boundary(
    coordinator: V04SixBoundaryCoordinator,
    port: FakeCoordinatorPort,
):
    if (
        coordinator.next_boundary_time_ms == EVENT_ONSET_MS
        and coordinator.authority.plan.pair_member is PairMember.EVENT
    ):
        return coordinator.execute_next_boundary(
            onset_ledger_evidence=_onset_ledger_evidence(port.vehicle_ids)
        )
    return coordinator.execute_next_boundary()


def _advance_grandfather_to_2400(
    coordinator: V04SixBoundaryCoordinator,
    port: FakeCoordinatorPort,
) -> None:
    while port.time_seconds < 2400.0:
        time_ms = int((port.time_seconds + 0.5) * 1000)
        coordinator.simulation_step(
            grandfather_ledger_evidence=_step_ledger_evidence(
                time_ms,
                port.vehicle_ids,
            )
        )


def test_trace_record_type_set_matches_contract_exactly() -> None:
    assert {value.value for value in TraceRecordType} == {
        "CALL_INTENT",
        "CALL_RECEIPT",
        "SELECTOR_SNAPSHOT",
        "GRANDFATHER_ONSET_SNAPSHOT",
        "ONSET_RECEIPT",
        "BOUNDARY_RECEIPT",
        "DUAL_LANE_RAW_SNAPSHOT",
        "FAILURE_TRIGGER",
        "FAILURE_LANE_SNAPSHOT",
    }


def test_compatibility_report_keeps_only_real_schedule_gaps() -> None:
    report = coordinator_compatibility_report()

    assert report.requested_boundary_times_ms == REQUESTED_TASK_BOUNDARIES_MS
    assert report.frozen_v04_boundary_times_ms == OBSERVATION_TIMES_MS
    assert not report.fully_aligned
    assert {gap.code for gap in report.gaps} == {
        "BOUNDARY_SCHEDULE_CONFLICT",
        "CAMPAIGN_END_CONFLICT",
    }


def test_trace_journal_is_canonical_lf_chained_and_ack_bound() -> None:
    sink = TraceMemorySink()
    journal = ExecutionTraceJournal(sink, genesis_sha256="a" * 64)

    first = journal.append(
        record_type=TraceRecordType.SELECTOR_SNAPSHOT,
        normalized_time_ms=0,
        template_operation_id="test-first",
        payload={"value": 1},
    )
    second = journal.append(
        record_type=TraceRecordType.BOUNDARY_RECEIPT,
        normalized_time_ms=1,
        template_operation_id="test-second",
        payload={"value": 2},
    )

    assert first.previous_record_sha256 == "a" * 64
    assert second.previous_record_sha256 == first.record_sha256
    assert journal.head_sha256 == second.record_sha256
    assert journal.record_count == 2
    assert all(record.canonical_line_bytes.endswith(b"\n") for record in sink.records)
    assert all(b"\r" not in record.canonical_line_bytes for record in sink.records)


def test_trace_journal_rejects_forged_ack_without_retry() -> None:
    sink = TraceMemorySink(tamper_ack=True)
    journal = ExecutionTraceJournal(sink, genesis_sha256="a" * 64)

    with pytest.raises(RuntimeError, match="acknowledgement"):
        journal.append(
            record_type=TraceRecordType.SELECTOR_SNAPSHOT,
            normalized_time_ms=0,
            template_operation_id="test-forged-ack",
            payload={},
        )

    assert journal.indeterminate
    assert sink.attempts == 1


def test_authority_rebuilds_from_full_external_prelaunch_evidence() -> None:
    coordinator, _, _, authority, _ = _coordinator_parts()
    plan = authority.plan

    assert coordinator.authority.mapping_bundle.canonical_json_bytes() == (
        _mapping_bundle().canonical_json_bytes()
    )
    assert authority.contract_sha256 == CONTRACT_SHA256
    assert authority.prelaunch_traci_trace_record_count == PRELAUNCH_RECORD_COUNT
    assert authority.prelaunch_traci_trace_head_sha256 == PRELAUNCH_HEAD_SHA256
    with pytest.raises(ValueError, match="declared plan template SHA"):
        validate_coordinator_authority(
            _mapping_bundle(),
            authority.runtime_options,
            plan,
            contract_sha256=CONTRACT_SHA256,
            prelaunch_traci_trace_record_count=PRELAUNCH_RECORD_COUNT,
            prelaunch_traci_trace_head_sha256=PRELAUNCH_HEAD_SHA256,
            declared_plan_template_sha256="f" * 64,
        )
    with pytest.raises(ValueError, match="prelaunch"):
        validate_coordinator_authority(
            _mapping_bundle(),
            authority.runtime_options,
            plan,
            contract_sha256=CONTRACT_SHA256,
            prelaunch_traci_trace_record_count=PRELAUNCH_RECORD_COUNT + 1,
            prelaunch_traci_trace_head_sha256=PRELAUNCH_HEAD_SHA256,
            declared_plan_template_sha256=plan.adapter_plan_template_sha256,
        )


def test_coordinator_rejects_mapping_not_derived_from_bundle() -> None:
    _, port, sink, authority, mapping = _coordinator_parts()
    assert mapping is not None
    bad_network = ViaTargetMapping(
        mapping.severity,
        mapping.bindings,
        mapping.movement_binding_sha256,
        "f" * 64,
    )
    bad_movement = ViaTargetMapping(
        mapping.severity,
        mapping.bindings,
        "e" * 64,
        mapping.compiled_network_sha256,
    )

    with pytest.raises(ValueError, match="compiled network"):
        V04SixBoundaryCoordinator(
            authority,
            port,
            sink,
            grandfather_mapping=bad_network,
        )
    with pytest.raises(ValueError, match="movement binding"):
        V04SixBoundaryCoordinator(
            authority,
            port,
            sink,
            grandfather_mapping=bad_movement,
        )

def test_event_happy_path_executes_six_with_strict_grandfather_bridge() -> None:
    coordinator, port, sink, authority, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    first = _execute_coordinator_boundary(coordinator, port)
    assert first.onset_authority is not None
    _advance_grandfather_to_2400(coordinator, port)
    _execute_coordinator_boundary(coordinator, port)
    for time_ms in OBSERVATION_TIMES_MS[2:]:
        port.time_seconds = time_ms / 1000.0
        _execute_coordinator_boundary(coordinator, port)

    assert coordinator.state is CoordinatorState.COMPLETE
    assert coordinator.executed_boundary_times_ms == OBSERVATION_TIMES_MS
    assert sink.records[0].previous_record_sha256 == (
        authority.declared_plan_template_sha256
    )
    at_3000 = [call for call in port.calls if call[1] == 3000.0]
    assert [call[0] for call in at_3000 if str(call[0]).startswith("lane.set")] == [
        "lane.setMaxSpeed"
    ]
    at_4500 = [call for call in port.calls if call[1] == 4500.0]
    assert not any(str(call[0]).startswith("lane.set") for call in at_4500)
    assert not any(call[0] == "vehicle.updateBestLanes" for call in at_4500)


def test_no_event_six_boundaries_are_getter_only_without_bridge() -> None:
    coordinator, port, _, _, _ = _coordinator_parts(member=PairMember.NO_EVENT)

    for time_ms in OBSERVATION_TIMES_MS:
        port.time_seconds = time_ms / 1000.0
        _execute_coordinator_boundary(coordinator, port)

    assert coordinator.state is CoordinatorState.COMPLETE
    assert not any(str(call[0]).startswith("lane.set") for call in port.calls)
    assert not any(call[0] == "vehicle.updateBestLanes" for call in port.calls)
    assert not any(call[0] == "vehicle.getIDList" for call in port.calls)


@pytest.mark.parametrize(
    ("seconds", "relation"),
    ((1499.5, "early"), (1500.5, "late"), (2400.0, "late")),
)
def test_boundary_time_is_port_read_and_exact(
    seconds: float,
    relation: str,
) -> None:
    coordinator, port, _, _, _ = _coordinator_parts()
    port.time_seconds = seconds

    with pytest.raises(CoordinatorIndeterminateError) as raised:
        _execute_coordinator_boundary(coordinator, port)

    assert relation in str(raised.value.__cause__)
    assert coordinator.state is CoordinatorState.INDETERMINATE
    assert coordinator.executed_boundary_times_ms == ()
    parameters = inspect.signature(
        coordinator.execute_next_boundary
    ).parameters
    assert tuple(parameters) == ("onset_ledger_evidence",)
    assert parameters["onset_ledger_evidence"].kind is (
        inspect.Parameter.KEYWORD_ONLY
    )
    assert port.calls[0][0] == "simulation.getTime"
    assert not any(str(call[0]).startswith("lane.set") for call in port.calls)


def test_complete_duplicate_is_zero_side_effect_and_stays_complete() -> None:
    coordinator, port, sink, _, _ = _coordinator_parts(member=PairMember.NO_EVENT)
    for time_ms in OBSERVATION_TIMES_MS:
        port.time_seconds = time_ms / 1000.0
        _execute_coordinator_boundary(coordinator, port)
    calls_before = tuple(port.calls)
    head_before = coordinator.journal.head_sha256
    count_before = coordinator.journal.record_count

    with pytest.raises(RuntimeError, match="complete"):
        _execute_coordinator_boundary(coordinator, port)

    assert coordinator.state is CoordinatorState.COMPLETE
    assert tuple(port.calls) == calls_before
    assert coordinator.journal.head_sha256 == head_before
    assert coordinator.journal.record_count == count_before
    assert sink.records[-1].record_sha256 == head_before


def test_onset_payload_binds_bundle_severity_full_baseline_and_one_selector() -> None:
    coordinator, port, sink, authority, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    port.vehicle_ids = ("veh-b", "veh-a")
    port.vehicle_types = {
        "veh-a": "passengerType",
        "veh-b": "passengerType",
    }
    port.type_classes = {"passengerType": "passenger"}
    port.vehicle_lanes = {
        "veh-a": "u_c_1",
        "veh-b": ":U1_2_0",
    }
    port.routes = {
        "veh-a": ("west", "u", "east"),
        "veh-b": ("south", "u", "north"),
    }

    result = _execute_coordinator_boundary(coordinator, port)

    assert result.active_passenger_vehicle_ids == ("veh-a", "veh-b")
    assert [call[0] for call in port.calls].count("vehicle.getIDList") == 1
    assert [
        call[2] for call in port.calls if call[0] == "vehicle.getLaneID"
    ] == ["veh-a", "veh-b"]
    receipt = next(
        json.loads(record.canonical_payload_json)
        for record in sink.records
        if record.record_type is TraceRecordType.ONSET_RECEIPT
    )
    expected_baseline = [
        row.payload()
        for row in authority.mapping_bundle.event_lane_baseline_records
    ]
    assert receipt["mapping_bundle_sha256"] == (
        authority.mapping_bundle.mapping_bundle_sha256
    )
    assert receipt["severity_id"] == authority.plan.severity_id
    assert receipt["event_lane_baseline_records"] == expected_baseline


def test_event_onset_requires_explicit_durable_ledger_before_traci() -> None:
    coordinator, port, _, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0

    with pytest.raises(TypeError, match="OnsetLedgerEvidence"):
        coordinator.execute_next_boundary()

    assert port.calls == []
    assert coordinator.journal.record_count == 0
    assert coordinator.state is CoordinatorState.READY


def test_onset_ledger_active_mismatch_fails_before_every_setter() -> None:
    coordinator, port, sink, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    port.vehicle_ids = ("veh-a",)
    port.vehicle_types = {"veh-a": "passengerType"}
    port.type_classes = {"passengerType": "passenger"}
    port.vehicle_lanes = {"veh-a": "u_c_1"}
    port.routes = {"veh-a": ("west", "u", "east")}

    with pytest.raises(CoordinatorIndeterminateError) as raised:
        coordinator.execute_next_boundary(
            onset_ledger_evidence=_onset_ledger_evidence(())
        )

    assert "independent integer ledger" in str(raised.value.__cause__)
    assert not any(str(call[0]).startswith("lane.set") for call in port.calls)
    assert any(
        record.record_type is TraceRecordType.FAILURE_TRIGGER
        for record in sink.records
    )


def test_onset_teleport_buffer_fails_before_every_setter() -> None:
    coordinator, port, _, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0

    with pytest.raises(CoordinatorIndeterminateError) as raised:
        coordinator.execute_next_boundary(
            onset_ledger_evidence=_onset_ledger_evidence(
                (),
                teleport_buffer_ids=("veh-teleport",),
            )
        )

    assert "teleport buffer" in str(raised.value.__cause__)
    assert not any(str(call[0]).startswith("lane.set") for call in port.calls)


def test_onset_nonpassenger_class_drift_fails_before_lane_and_setters() -> None:
    coordinator, port, _, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    port.vehicle_ids = ("veh-a",)
    port.vehicle_types = {"veh-a": "driftType"}
    port.type_classes = {"driftType": "truck"}

    with pytest.raises(CoordinatorIndeterminateError) as raised:
        coordinator.execute_next_boundary(
            onset_ledger_evidence=_onset_ledger_evidence(("veh-a",))
        )

    assert "class drift" in str(raised.value.__cause__)
    assert not any(call[0] == "vehicle.getLaneID" for call in port.calls)
    assert not any(str(call[0]).startswith("lane.set") for call in port.calls)

def test_all_boundary_call_ids_are_static_and_never_embed_vehicle_ids() -> None:
    coordinator, port, sink, authority, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    port.vehicle_ids = ("veh-a",)
    port.vehicle_types = {"veh-a": "passengerType"}
    port.type_classes = {"passengerType": "passenger"}
    port.vehicle_lanes = {"veh-a": "u_c_1"}
    port.routes = {"veh-a": ("west", "u", "east")}

    _execute_coordinator_boundary(coordinator, port)

    static_ids = {
        row["template_operation_id"]
        for row in authority.plan.ordered_static_operation_rows
    }
    intents = [
        record
        for record in sink.records
        if record.record_type is TraceRecordType.CALL_INTENT
    ]
    assert intents
    assert {record.template_operation_id for record in intents} <= static_ids
    assert all("veh-a" not in record.template_operation_id for record in intents)
    assert "get_vehicle_class" not in CoordinatorPort.__dict__
    assert not any(call[0] == "vehicle.getVehicleClass" for call in port.calls)


def test_onset_receipt_is_durable_before_one_failing_setter_call() -> None:
    coordinator, port, sink, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    port.fail_once = "lane.setDisallowed"

    with pytest.raises(CoordinatorIndeterminateError) as raised:
        _execute_coordinator_boundary(coordinator, port)

    onset_index = next(
        index
        for index, record in enumerate(sink.records)
        if record.record_type is TraceRecordType.ONSET_RECEIPT
    )
    setter_index = next(
        index
        for index, record in enumerate(sink.records)
        if record.record_type is TraceRecordType.CALL_INTENT
        and json.loads(record.canonical_payload_json)["fully_resolved_method"]
        == "traci.lane.setDisallowed"
    )
    assert onset_index < setter_index
    assert [call[0] for call in port.calls].count("lane.setDisallowed") == 1
    assert raised.value.failure_snapshot.complete


def test_failure_trigger_precedes_bound_failure_snapshot_with_method_status() -> None:
    coordinator, port, sink, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    port.fail_once = "lane.getAllowed"

    with pytest.raises(CoordinatorIndeterminateError) as raised:
        _execute_coordinator_boundary(coordinator, port)

    trigger_index = next(
        index
        for index, record in enumerate(sink.records)
        if record.record_type is TraceRecordType.FAILURE_TRIGGER
    )
    snapshot_index = next(
        index
        for index, record in enumerate(sink.records)
        if record.record_type is TraceRecordType.FAILURE_LANE_SNAPSHOT
    )
    trigger = sink.records[trigger_index]
    payload = json.loads(sink.records[snapshot_index].canonical_payload_json)
    assert trigger_index < snapshot_index
    assert payload["failure_trigger_record_sha256"] == trigger.record_sha256
    assert len(payload["fields"]) == 6
    assert all(
        field["getter_method"].startswith("traci.lane.get")
        for field in payload["fields"]
    )
    assert all("call_status" in field for field in payload["fields"])
    assert raised.value.failure_snapshot.failure_trigger_record_sha256 == (
        trigger.record_sha256
    )


def test_invalid_lane_raw_return_is_preserved_in_failure_evidence() -> None:
    coordinator, port, sink, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    port.invalid_allowed_lane = EVENT_LANES[0]

    with pytest.raises(CoordinatorIndeterminateError) as raised:
        _execute_coordinator_boundary(coordinator, port)

    field = next(
        item
        for item in raised.value.failure_snapshot.fields
        if item.lane_id == EVENT_LANES[0]
        and item.field is LaneRawField.ALLOWED
    )
    assert field.call_status is LaneGetterCallStatus.SUCCEEDED
    assert field.succeeded is False
    assert json.loads(field.canonical_raw_json) == ["passenger"]
    assert field.missing_reason == "RAW_VALIDATION_TypeError"
    record = next(
        record
        for record in sink.records
        if record.record_type is TraceRecordType.FAILURE_LANE_SNAPSHOT
    )
    assert "passenger" in record.canonical_payload_json

def test_intent_flush_failure_prevents_the_call_and_marks_missing() -> None:
    sink = TraceMemorySink(
        fail_predicate=lambda record: record.trace_sequence == 0
    )
    coordinator, port, _, _, _ = _coordinator_parts(sink=sink)
    port.time_seconds = 1500.0

    with pytest.raises(CoordinatorIndeterminateError) as raised:
        _execute_coordinator_boundary(coordinator, port)

    assert port.calls == []
    assert sink.attempts == 1
    assert all(
        not field.attempted for field in raised.value.failure_snapshot.fields
    )


def test_onset_receipt_flush_failure_prevents_every_setter() -> None:
    sink = TraceMemorySink(
        fail_predicate=lambda record: (
            record.record_type is TraceRecordType.ONSET_RECEIPT
        )
    )
    coordinator, port, _, _, _ = _coordinator_parts(sink=sink)
    port.time_seconds = 1500.0

    with pytest.raises(CoordinatorIndeterminateError):
        _execute_coordinator_boundary(coordinator, port)

    assert not any(str(call[0]).startswith("lane.set") for call in port.calls)
    assert not any(
        record.record_type is TraceRecordType.FAILURE_LANE_SNAPSHOT
        for record in sink.records
    )


def test_setter_receipt_flush_failure_never_retries_mutation() -> None:
    setter_operation_ids: set[str] = set()

    def fail_setter_receipt(record: ExecutionTraceRecord) -> bool:
        if record.record_type is TraceRecordType.CALL_INTENT:
            payload = json.loads(record.canonical_payload_json)
            if payload["kind"] == "SETTER":
                setter_operation_ids.add(record.template_operation_id)
                return False
        return (
            record.record_type is TraceRecordType.CALL_RECEIPT
            and record.template_operation_id in setter_operation_ids
        )

    sink = TraceMemorySink(fail_predicate=fail_setter_receipt)
    coordinator, port, _, _, _ = _coordinator_parts(sink=sink)
    port.time_seconds = 1500.0

    with pytest.raises(CoordinatorIndeterminateError) as raised:
        _execute_coordinator_boundary(coordinator, port)

    assert [call[0] for call in port.calls].count("lane.setDisallowed") == 1
    assert not any(str(call[0]).startswith("lane.get") for call in port.calls)
    assert all(
        not field.attempted for field in raised.value.failure_snapshot.fields
    )


def test_route_drift_uses_call_receipts_and_no_extra_record_type() -> None:
    coordinator, port, sink, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    port.vehicle_ids = ("veh-a",)
    port.vehicle_types = {"veh-a": "passengerType"}
    port.type_classes = {"passengerType": "passenger"}
    port.vehicle_lanes = {"veh-a": "u_c_1"}
    port.routes = {"veh-a": ("west", "u", "east")}
    port.route_drift_vehicle = "veh-a"

    with pytest.raises(CoordinatorIndeterminateError):
        _execute_coordinator_boundary(coordinator, port)

    assert [call[0] for call in port.calls].count("vehicle.updateBestLanes") == 1
    receipts = [
        json.loads(record.canonical_payload_json)
        for record in sink.records
        if record.record_type is TraceRecordType.CALL_RECEIPT
    ]
    route_returns = [
        payload["raw_return"]
        for payload in receipts
        if payload["raw_return"] in (
            ["west", "u", "east"],
            ["east", "u", "west"],
        )
    ]
    assert route_returns == [
        ["west", "u", "east"],
        ["east", "u", "west"],
    ]
    assert {record.record_type for record in sink.records} <= set(TraceRecordType)


def test_simulation_step_uses_current_and_post_time_with_unique_ids() -> None:
    coordinator, port, sink, _, _ = _coordinator_parts()

    coordinator.simulation_step()
    coordinator.simulation_step()

    assert port.calls == [
        ("simulation.getTime", 0.0),
        ("simulationStep", 0.0),
        ("simulation.getTime", 0.5),
        ("simulation.getTime", 0.5),
        ("simulationStep", 0.5),
        ("simulation.getTime", 1.0),
    ]
    intents = [
        record
        for record in sink.records
        if record.record_type is TraceRecordType.CALL_INTENT
    ]
    assert [record.normalized_time_ms for record in intents] == [
        0,
        0,
        500,
        500,
        500,
        1000,
    ]
    assert len({record.template_operation_id for record in intents}) == 6
    assert all(record.normalized_time_ms < EVENT_ONSET_MS for record in intents)


def test_simulation_step_at_boundary_fails_before_step_call() -> None:
    coordinator, port, _, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0

    with pytest.raises(CoordinatorIndeterminateError):
        coordinator.simulation_step()

    assert not any(call[0] == "simulationStep" for call in port.calls)
    assert coordinator.state is CoordinatorState.INDETERMINATE


def test_simulation_step_receipt_flush_failure_never_retries_step() -> None:
    step_operation_ids: set[str] = set()

    def fail_step_receipt(record: ExecutionTraceRecord) -> bool:
        if record.record_type is TraceRecordType.CALL_INTENT:
            payload = json.loads(record.canonical_payload_json)
            if payload["kind"] == "SIMULATION_STEP":
                step_operation_ids.add(record.template_operation_id)
                return False
        return (
            record.record_type is TraceRecordType.CALL_RECEIPT
            and record.template_operation_id in step_operation_ids
        )

    sink = TraceMemorySink(fail_predicate=fail_step_receipt)
    coordinator, port, _, _, _ = _coordinator_parts(sink=sink)

    with pytest.raises(CoordinatorIndeterminateError):
        coordinator.simulation_step()

    assert [call for call in port.calls if call[0] == "simulationStep"] == [
        ("simulationStep", 0.0)
    ]
    assert coordinator.state is CoordinatorState.INDETERMINATE


def _grandfather_step_violation_codes(
    sink: TraceMemorySink,
) -> tuple[str, ...]:
    codes = []
    for record in sink.records:
        if record.record_type is not TraceRecordType.SELECTOR_SNAPSHOT:
            continue
        payload = json.loads(record.canonical_payload_json)
        transition = payload.get("grandfather_step_transition")
        if type(transition) is not dict:
            continue
        codes.extend(
            violation["code"] for violation in transition["violations"]
        )
    return tuple(codes)


def test_step_independent_ledger_mismatch_is_a_hard_gate() -> None:
    coordinator, port, sink, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    port.vehicle_ids = ("veh-a",)
    port.vehicle_types = {"veh-a": "passengerType"}
    port.type_classes = {"passengerType": "passenger"}
    port.vehicle_lanes = {"veh-a": "u_c_1"}
    port.routes = {"veh-a": ("west", "u", "east")}
    _execute_coordinator_boundary(coordinator, port)

    with pytest.raises(CoordinatorIndeterminateError):
        coordinator.simulation_step(
            grandfather_ledger_evidence=_step_ledger_evidence(
                1_500_500,
                (),
            )
        )

    assert "ACTIVE_LEDGER_MISMATCH" in _grandfather_step_violation_codes(sink)
    trigger = next(
        record
        for record in sink.records
        if record.record_type is TraceRecordType.FAILURE_TRIGGER
    )
    failure_snapshot = next(
        record
        for record in sink.records
        if record.record_type is TraceRecordType.FAILURE_LANE_SNAPSHOT
    )
    assert trigger.normalized_time_ms == 1_500_500
    assert failure_snapshot.normalized_time_ms == 1_500_500
    assert trigger.normalized_time_ms != IMPAIRMENT_END_MS
    assert coordinator.state is CoordinatorState.INDETERMINATE


def test_step_grandfathered_class_drift_is_not_disappearance() -> None:
    coordinator, port, sink, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    port.vehicle_ids = ("veh-a",)
    port.vehicle_types = {"veh-a": "passengerType"}
    port.type_classes = {"passengerType": "passenger"}
    port.vehicle_lanes = {"veh-a": "u_c_1"}
    port.routes = {"veh-a": ("west", "u", "east")}
    _execute_coordinator_boundary(coordinator, port)
    port.type_classes["passengerType"] = "truck"

    with pytest.raises(CoordinatorIndeterminateError):
        coordinator.simulation_step(
            grandfather_ledger_evidence=_step_ledger_evidence(
                1_500_500,
                ("veh-a",),
            )
        )

    codes = _grandfather_step_violation_codes(sink)
    assert "CLASS_DRIFT" in codes
    assert "UNEXPLAINED_DISAPPEARANCE" not in codes
    lane_calls = [
        call for call in port.calls if call[0] == "vehicle.getLaneID"
    ]
    assert lane_calls[-1][2] == "veh-a"

def test_grandfather_bridge_reads_post_step_state_before_boundary() -> None:
    coordinator, port, sink, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    port.vehicle_ids = ("veh-a",)
    port.vehicle_types = {"veh-a": "passengerType"}
    port.type_classes = {"passengerType": "passenger"}
    port.vehicle_lanes = {"veh-a": "u_c_1"}
    port.routes = {"veh-a": ("west", "u", "east")}
    _execute_coordinator_boundary(coordinator, port)
    calls_before = len(port.calls)

    coordinator.simulation_step(
        grandfather_ledger_evidence=_step_ledger_evidence(
            1_500_500,
            ("veh-a",),
        )
    )

    step_calls = port.calls[calls_before:]
    assert [call[0] for call in step_calls] == [
        "simulation.getTime",
        "simulationStep",
        "simulation.getTime",
        "vehicle.getIDList",
        "vehicle.getTypeID",
        "vehicletype.getVehicleClass",
        "vehicle.getLaneID",
    ]
    assert coordinator.grandfather_tracker is not None
    assert coordinator.grandfather_tracker.last_time_ms == 1_500_500
    bridge_records = [
        json.loads(record.canonical_payload_json)
        for record in sink.records
        if record.record_type is TraceRecordType.SELECTOR_SNAPSHOT
        and "grandfather_step" in record.canonical_payload_json
    ]
    assert len(bridge_records) >= 2


def test_recovery_boundary_rejects_a_skipped_grandfather_step_bridge() -> None:
    coordinator, port, sink, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    _execute_coordinator_boundary(coordinator, port)
    port.time_seconds = 2400.0

    with pytest.raises(CoordinatorIndeterminateError) as raised:
        _execute_coordinator_boundary(coordinator, port)

    assert "updated every 0.5 seconds" in str(raised.value.__cause__)
    assert coordinator.state is CoordinatorState.INDETERMINATE
    assert not any(
        str(call[0]).startswith("lane.set") and call[1] == 2400.0
        for call in port.calls
    )
    assert any(
        record.record_type is TraceRecordType.FAILURE_TRIGGER
        for record in sink.records
    )

def test_active_grandfather_bridge_requires_exact_ledger_evidence() -> None:
    coordinator, port, _, _, _ = _coordinator_parts()
    port.time_seconds = 1500.0
    _execute_coordinator_boundary(coordinator, port)
    calls_before = tuple(port.calls)

    with pytest.raises(TypeError, match="GrandfatherStepLedgerEvidence"):
        coordinator.simulation_step()

    assert tuple(port.calls) == calls_before
    assert coordinator.state is CoordinatorState.READY
