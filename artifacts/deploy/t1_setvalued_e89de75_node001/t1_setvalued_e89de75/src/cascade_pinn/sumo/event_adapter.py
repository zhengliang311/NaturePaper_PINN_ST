"""Dependency-free, fail-closed execution primitives for T2 SUMO boundaries.

The legacy boundary executor owns plan construction and never advances time.
The v0.4 coordinator exposes a traced no-argument step primitive while leaving
the outer step loop to its caller.  This module does not import TraCI or SUMO.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
from dataclasses import dataclass
from enum import Enum
from typing import Callable, NoReturn, Protocol

from .adapter_plan import (
    OBSERVATION_TIMES_MS,
    AdapterPlanTemplate,
    BoundaryTemplate,
    OperationRole,
    OperationTemplate,
    build_adapter_plan_template,
)
from .event_schedule import (
    CAMPAIGN_END_MS,
    EVENT_LANES,
    EVENT_ONSET_MS,
    IMPAIRMENT_END_MS,
    PASSENGER_CLASS,
    RECOVERY_END_MS,
    BaselineSnapshot,
    BoundaryPlan,
    LaneMutation,
    MutationKind,
    ObservedLaneState,
    PairMember,
    Severity,
    _exact_enum,
    _sha256_hex,
    assert_lane_state_matches,
    boundary_plan,
    expected_lane_states,
    ieee754_binary64_hex,
)
from .grandfather import (
    FlushReceipt as GrandfatherFlushReceipt,
    GrandfatherTracker,
    OnsetCaptureReceipt,
    OnsetObservation,
    RoadPosition,
    StepObservation,
    ViaTargetMapping,
    derive_onset,
)
from .mapping_bundle import MappingBaselineBundle
from .model import _identifier, _identifier_tuple, _strict_nonnegative_int
from .netconvert_validation import validate_compiled_network_xml
from .runtime_options import ValidatedRuntimeOptionEvidence


class BoundaryPort(Protocol):
    """Small boundary-only port; deliberately excludes any step operation."""

    def set_disallowed(self, lane_id: str, classes: tuple[str, ...]) -> None: ...

    def set_allowed(self, lane_id: str, classes: tuple[str, ...]) -> None: ...

    def set_max_speed(self, lane_id: str, speed_mps: float) -> None: ...

    def get_allowed(self, lane_id: str) -> tuple[str, ...]: ...

    def get_disallowed(self, lane_id: str) -> tuple[str, ...]: ...

    def get_max_speed(self, lane_id: str) -> float: ...

    def get_vehicle_route(self, vehicle_id: str) -> tuple[str, ...]: ...

    def update_best_lanes(self, vehicle_id: str) -> None: ...


class AuditSink(Protocol):
    """Durable append interface; return only after the record is flushed."""

    def append_and_flush(self, record: BoundaryAuditRecord) -> None: ...


class AuditPhase(str, Enum):
    INTENT = "intent"
    RECEIPT = "receipt"


class AuditStatus(str, Enum):
    INTENDED = "intended"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class AuditOperation(str, Enum):
    SET_DISALLOWED = "lane.setDisallowed"
    SET_ALLOWED = "lane.setAllowed"
    SET_MAX_SPEED = "lane.setMaxSpeed"
    GET_ALLOWED = "lane.getAllowed"
    GET_DISALLOWED = "lane.getDisallowed"
    GET_MAX_SPEED = "lane.getMaxSpeed"
    VERIFY_LANE_STATE = "verify.laneState"
    GET_ROUTE_BEFORE = "vehicle.getRoute.beforeUpdateBestLanes"
    UPDATE_BEST_LANES = "vehicle.updateBestLanes"
    GET_ROUTE_AFTER = "vehicle.getRoute.afterUpdateBestLanes"
    VERIFY_ROUTE_UNCHANGED = "verify.routeUnchanged"


def _canonical_payload(payload: dict[str, object]) -> str:
    return json.dumps(
        payload,
        allow_nan=False,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )


@dataclass(frozen=True, slots=True)
class BoundaryAuditRecord:
    """One deterministic, already-flushed intent or receipt record."""

    sequence_index: int
    time_ms: int
    plan_sha256: str
    phase: AuditPhase
    operation: AuditOperation
    target_id: str
    status: AuditStatus
    payload_json: str
    error_type: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "sequence_index",
            _strict_nonnegative_int(self.sequence_index, name="sequence_index"),
        )
        object.__setattr__(
            self,
            "time_ms",
            _strict_nonnegative_int(self.time_ms, name="time_ms"),
        )
        object.__setattr__(
            self,
            "plan_sha256",
            _sha256_hex(self.plan_sha256, name="plan_sha256"),
        )
        _exact_enum(self.phase, AuditPhase, name="phase")
        _exact_enum(self.operation, AuditOperation, name="operation")
        _exact_enum(self.status, AuditStatus, name="status")
        object.__setattr__(self, "target_id", _identifier(self.target_id, name="target_id"))
        if type(self.payload_json) is not str:
            raise TypeError("payload_json must be an exact str")
        try:
            decoded = json.loads(self.payload_json)
        except json.JSONDecodeError as exc:
            raise ValueError("payload_json must be canonical JSON") from exc
        if not isinstance(decoded, dict) or _canonical_payload(decoded) != self.payload_json:
            raise ValueError("payload_json must be a canonical JSON object")
        if self.phase is AuditPhase.INTENT:
            if self.status is not AuditStatus.INTENDED or self.error_type is not None:
                raise ValueError("intent records must be intended and error-free")
        elif self.status is AuditStatus.INTENDED:
            raise ValueError("receipt records cannot have intended status")
        if self.status is AuditStatus.FAILED:
            object.__setattr__(
                self,
                "error_type",
                _identifier(self.error_type, name="error_type"),
            )
        elif self.error_type is not None:
            raise ValueError("only failed receipts may carry error_type")


@dataclass(frozen=True, slots=True)
class BoundaryExecutionResult:
    time_ms: int
    plan_sha256: str
    observed_lane_states: tuple[ObservedLaneState, ...]
    updated_vehicle_ids: tuple[str, ...]
    audit_record_count: int

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "time_ms",
            _strict_nonnegative_int(self.time_ms, name="time_ms"),
        )
        object.__setattr__(
            self,
            "plan_sha256",
            _sha256_hex(self.plan_sha256, name="plan_sha256"),
        )
        if not isinstance(self.observed_lane_states, tuple):
            raise TypeError("observed_lane_states must be a tuple")
        if any(type(state) is not ObservedLaneState for state in self.observed_lane_states):
            raise TypeError("observed_lane_states must contain exact ObservedLaneState values")
        if tuple(state.lane_id for state in self.observed_lane_states) != EVENT_LANES:
            raise ValueError("observed_lane_states must contain both event lanes in order")
        object.__setattr__(
            self,
            "updated_vehicle_ids",
            _identifier_tuple(
                self.updated_vehicle_ids,
                name="updated_vehicle_ids",
                allow_empty=True,
            ),
        )
        object.__setattr__(
            self,
            "audit_record_count",
            _strict_nonnegative_int(self.audit_record_count, name="audit_record_count"),
        )


class BoundaryExecutionError(RuntimeError):
    """Raised after a failure receipt has been durably appended."""


class _Journal:
    def __init__(self, sink: AuditSink, plan: BoundaryPlan) -> None:
        self._sink = sink
        self._plan = plan
        self.next_sequence = 0

    def append(
        self,
        *,
        phase: AuditPhase,
        operation: AuditOperation,
        target_id: str,
        status: AuditStatus,
        payload: dict[str, object],
        error_type: str | None = None,
    ) -> None:
        record = BoundaryAuditRecord(
            sequence_index=self.next_sequence,
            time_ms=self._plan.time_ms,
            plan_sha256=self._plan.plan_sha256,
            phase=phase,
            operation=operation,
            target_id=target_id,
            status=status,
            payload_json=_canonical_payload(payload),
            error_type=error_type,
        )
        self._sink.append_and_flush(record)
        self.next_sequence += 1


def _require_port(port: BoundaryPort) -> None:
    methods = (
        "set_disallowed",
        "set_allowed",
        "set_max_speed",
        "get_allowed",
        "get_disallowed",
        "get_max_speed",
        "get_vehicle_route",
        "update_best_lanes",
    )
    missing = tuple(name for name in methods if not callable(getattr(port, name, None)))
    if missing:
        raise TypeError(f"boundary port is missing required callables: {missing!r}")


def _require_sink(sink: AuditSink) -> None:
    if not callable(getattr(sink, "append_and_flush", None)):
        raise TypeError("audit sink must provide append_and_flush")


def _fail(
    journal: _Journal,
    *,
    operation: AuditOperation,
    target_id: str,
    payload: dict[str, object],
    error: Exception,
) -> NoReturn:
    journal.append(
        phase=AuditPhase.RECEIPT,
        operation=operation,
        target_id=target_id,
        status=AuditStatus.FAILED,
        payload=payload,
        error_type=type(error).__name__,
    )
    raise BoundaryExecutionError(
        f"boundary operation failed: {operation.value} target={target_id}"
    ) from error


def _mutation_payload(mutation: LaneMutation) -> dict[str, object]:
    if mutation.kind is MutationKind.SET_MAX_SPEED:
        return {
            "speed_ieee754_binary64_hex": ieee754_binary64_hex(
                mutation.speed_argument_mps
            )
        }
    return {"classes": list(mutation.class_argument)}


def _apply_mutation(
    port: BoundaryPort,
    journal: _Journal,
    mutation: LaneMutation,
) -> None:
    operations = {
        MutationKind.SET_DISALLOWED: AuditOperation.SET_DISALLOWED,
        MutationKind.SET_ALLOWED: AuditOperation.SET_ALLOWED,
        MutationKind.SET_MAX_SPEED: AuditOperation.SET_MAX_SPEED,
    }
    operation = operations[mutation.kind]
    payload = _mutation_payload(mutation)
    journal.append(
        phase=AuditPhase.INTENT,
        operation=operation,
        target_id=mutation.lane_id,
        status=AuditStatus.INTENDED,
        payload=payload,
    )
    try:
        if mutation.kind is MutationKind.SET_DISALLOWED:
            port.set_disallowed(mutation.lane_id, mutation.class_argument)
        elif mutation.kind is MutationKind.SET_ALLOWED:
            port.set_allowed(mutation.lane_id, mutation.class_argument)
        else:
            port.set_max_speed(mutation.lane_id, mutation.speed_argument_mps)
    except Exception as exc:
        _fail(
            journal,
            operation=operation,
            target_id=mutation.lane_id,
            payload=payload,
            error=exc,
        )
    journal.append(
        phase=AuditPhase.RECEIPT,
        operation=operation,
        target_id=mutation.lane_id,
        status=AuditStatus.SUCCEEDED,
        payload=payload,
    )


def _read_classes(
    port: BoundaryPort,
    journal: _Journal,
    *,
    lane_id: str,
    operation: AuditOperation,
) -> tuple[str, ...]:
    getter = port.get_allowed if operation is AuditOperation.GET_ALLOWED else port.get_disallowed
    try:
        classes = _identifier_tuple(
            getter(lane_id),
            name=f"{operation.value} result",
            allow_empty=True,
        )
    except Exception as exc:
        _fail(
            journal,
            operation=operation,
            target_id=lane_id,
            payload={},
            error=exc,
        )
    payload = {"classes": list(classes)}
    journal.append(
        phase=AuditPhase.RECEIPT,
        operation=operation,
        target_id=lane_id,
        status=AuditStatus.SUCCEEDED,
        payload=payload,
    )
    return classes


def _read_speed(port: BoundaryPort, journal: _Journal, lane_id: str) -> float:
    operation = AuditOperation.GET_MAX_SPEED
    try:
        speed = port.get_max_speed(lane_id)
        speed_hex = ieee754_binary64_hex(speed)
    except Exception as exc:
        _fail(
            journal,
            operation=operation,
            target_id=lane_id,
            payload={},
            error=exc,
        )
    journal.append(
        phase=AuditPhase.RECEIPT,
        operation=operation,
        target_id=lane_id,
        status=AuditStatus.SUCCEEDED,
        payload={"speed_ieee754_binary64_hex": speed_hex},
    )
    return speed


def _observed_payload(state: ObservedLaneState) -> dict[str, object]:
    return {
        "allowed_classes": list(state.allowed_classes),
        "disallowed_classes": list(state.disallowed_classes),
        "max_speed_ieee754_binary64_hex": state.max_speed_ieee754_hex,
    }


def _read_and_verify_lanes(
    port: BoundaryPort,
    journal: _Journal,
    plan: BoundaryPlan,
) -> tuple[ObservedLaneState, ...]:
    observed_states = []
    expected_by_lane = {state.lane_id: state for state in plan.expected_post_states}
    for lane_id in EVENT_LANES:
        allowed = _read_classes(
            port,
            journal,
            lane_id=lane_id,
            operation=AuditOperation.GET_ALLOWED,
        )
        disallowed = _read_classes(
            port,
            journal,
            lane_id=lane_id,
            operation=AuditOperation.GET_DISALLOWED,
        )
        speed = _read_speed(port, journal, lane_id)
        try:
            observed = ObservedLaneState(lane_id, allowed, disallowed, speed)
            assert_lane_state_matches(expected_by_lane[lane_id], observed)
        except Exception as exc:
            payload = {
                "allowed_classes": list(allowed),
                "disallowed_classes": list(disallowed),
                "max_speed_repr": repr(speed),
            }
            _fail(
                journal,
                operation=AuditOperation.VERIFY_LANE_STATE,
                target_id=lane_id,
                payload=payload,
                error=exc,
            )
        journal.append(
            phase=AuditPhase.RECEIPT,
            operation=AuditOperation.VERIFY_LANE_STATE,
            target_id=lane_id,
            status=AuditStatus.SUCCEEDED,
            payload=_observed_payload(observed),
        )
        observed_states.append(observed)
    return tuple(observed_states)


def _route_payload(route: tuple[str, ...]) -> dict[str, object]:
    canonical = _canonical_payload({"route": list(route)}).encode("ascii")
    return {
        "route": list(route),
        "route_sha256": hashlib.sha256(canonical).hexdigest(),
    }


def _route_tuple(values: object) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise TypeError("vehicle route must be a tuple")
    route = tuple(
        _identifier(edge_id, name="vehicle route edge") for edge_id in values
    )
    if not route:
        raise ValueError("vehicle route must not be empty")
    return route


def _read_route(
    port: BoundaryPort,
    journal: _Journal,
    *,
    vehicle_id: str,
    operation: AuditOperation,
) -> tuple[str, ...]:
    try:
        route = _route_tuple(port.get_vehicle_route(vehicle_id))
    except Exception as exc:
        _fail(
            journal,
            operation=operation,
            target_id=vehicle_id,
            payload={},
            error=exc,
        )
    journal.append(
        phase=AuditPhase.RECEIPT,
        operation=operation,
        target_id=vehicle_id,
        status=AuditStatus.SUCCEEDED,
        payload=_route_payload(route),
    )
    return route


def _update_vehicle(
    port: BoundaryPort,
    journal: _Journal,
    vehicle_id: str,
) -> None:
    before = _read_route(
        port,
        journal,
        vehicle_id=vehicle_id,
        operation=AuditOperation.GET_ROUTE_BEFORE,
    )
    payload = _route_payload(before)
    journal.append(
        phase=AuditPhase.INTENT,
        operation=AuditOperation.UPDATE_BEST_LANES,
        target_id=vehicle_id,
        status=AuditStatus.INTENDED,
        payload=payload,
    )
    try:
        port.update_best_lanes(vehicle_id)
    except Exception as exc:
        _fail(
            journal,
            operation=AuditOperation.UPDATE_BEST_LANES,
            target_id=vehicle_id,
            payload=payload,
            error=exc,
        )
    journal.append(
        phase=AuditPhase.RECEIPT,
        operation=AuditOperation.UPDATE_BEST_LANES,
        target_id=vehicle_id,
        status=AuditStatus.SUCCEEDED,
        payload=payload,
    )
    after = _read_route(
        port,
        journal,
        vehicle_id=vehicle_id,
        operation=AuditOperation.GET_ROUTE_AFTER,
    )
    comparison = {
        "after_route_sha256": _route_payload(after)["route_sha256"],
        "before_route_sha256": payload["route_sha256"],
    }
    if after != before:
        error = ValueError("updateBestLanes changed the vehicle route")
        _fail(
            journal,
            operation=AuditOperation.VERIFY_ROUTE_UNCHANGED,
            target_id=vehicle_id,
            payload=comparison,
            error=error,
        )
    journal.append(
        phase=AuditPhase.RECEIPT,
        operation=AuditOperation.VERIFY_ROUTE_UNCHANGED,
        target_id=vehicle_id,
        status=AuditStatus.SUCCEEDED,
        payload=comparison,
    )


def execute_boundary(
    port: BoundaryPort,
    audit_sink: AuditSink,
    baseline: BaselineSnapshot,
    *,
    contract_sha256: str,
    pair_member: PairMember,
    severity: Severity,
    time_ms: int,
    active_passenger_vehicle_ids: tuple[str, ...],
) -> BoundaryExecutionResult:
    """Build and execute the frozen plan without accepting an external plan."""

    plan = boundary_plan(
        baseline,
        contract_sha256=contract_sha256,
        pair_member=pair_member,
        severity=severity,
        time_ms=time_ms,
    )
    vehicle_ids = _identifier_tuple(
        active_passenger_vehicle_ids,
        name="active_passenger_vehicle_ids",
        allow_empty=True,
    )
    _require_port(port)
    _require_sink(audit_sink)
    journal = _Journal(audit_sink, plan)

    for mutation in plan.mutations:
        _apply_mutation(port, journal, mutation)
    observed = _read_and_verify_lanes(port, journal, plan)

    updated_ids: tuple[str, ...] = ()
    if plan.requires_update_best_lanes:
        for vehicle_id in vehicle_ids:
            _update_vehicle(port, journal, vehicle_id)
        updated_ids = vehicle_ids

    return BoundaryExecutionResult(
        time_ms=plan.time_ms,
        plan_sha256=plan.plan_sha256,
        observed_lane_states=observed,
        updated_vehicle_ids=updated_ids,
        audit_record_count=journal.next_sequence,
    )


REQUESTED_TASK_BOUNDARIES_MS = (
    0,
    1_500_000,
    2_400_000,
    3_000_000,
    4_500_000,
    6_000_000,
)
EXECUTION_TRACE_SCHEMA_VERSION = "1.0.0"


@dataclass(frozen=True, slots=True, order=True)
class CoordinatorCompatibilityGap:
    code: str
    detail: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "code", _identifier(self.code, name="code"))
        if type(self.detail) is not str or not self.detail:
            raise ValueError("detail must be a non-empty exact str")


@dataclass(frozen=True, slots=True)
class CoordinatorCompatibilityReport:
    requested_boundary_times_ms: tuple[int, ...]
    frozen_v04_boundary_times_ms: tuple[int, ...]
    gaps: tuple[CoordinatorCompatibilityGap, ...]

    @property
    def fully_aligned(self) -> bool:
        return not self.gaps


def coordinator_compatibility_report() -> CoordinatorCompatibilityReport:
    gaps = (
        CoordinatorCompatibilityGap(
            "BOUNDARY_SCHEDULE_CONFLICT",
            "the requested 0/1500/2400/3000/4500/6000-second schedule differs "
            "from frozen v0.4 times 1500/2400/2550/2700/3000/4500 seconds",
        ),
        CoordinatorCompatibilityGap(
            "CAMPAIGN_END_CONFLICT",
            "v0.4 terminates at 4500 seconds and forbids advancement after its "
            "terminal audit, so a 6000-second boundary has no plan authority",
        ),

    )
    return CoordinatorCompatibilityReport(
        REQUESTED_TASK_BOUNDARIES_MS,
        OBSERVATION_TIMES_MS,
        gaps,
    )


class TraceRecordType(str, Enum):
    CALL_INTENT = "CALL_INTENT"
    CALL_RECEIPT = "CALL_RECEIPT"
    SELECTOR_SNAPSHOT = "SELECTOR_SNAPSHOT"
    GRANDFATHER_ONSET_SNAPSHOT = "GRANDFATHER_ONSET_SNAPSHOT"
    ONSET_RECEIPT = "ONSET_RECEIPT"
    BOUNDARY_RECEIPT = "BOUNDARY_RECEIPT"
    DUAL_LANE_RAW_SNAPSHOT = "DUAL_LANE_RAW_SNAPSHOT"
    FAILURE_TRIGGER = "FAILURE_TRIGGER"
    FAILURE_LANE_SNAPSHOT = "FAILURE_LANE_SNAPSHOT"


class TraciCallKind(str, Enum):
    GETTER = "GETTER"
    SETTER = "SETTER"
    UPDATE = "UPDATE"
    SIMULATION_STEP = "SIMULATION_STEP"


class TraciCallStatus(str, Enum):
    SUCCEEDED = "SUCCEEDED"
    RAISED = "RAISED"


def _trace_payload_text(payload: dict[str, object]) -> str:
    return json.dumps(
        payload,
        allow_nan=False,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )


def _trace_line_bytes(payload: dict[str, object]) -> bytes:
    return (_trace_payload_text(payload) + "\n").encode("ascii")


def _json_ready(value: object) -> object:
    if value is None or type(value) in {bool, int, str}:
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("TraCI raw float must be finite")
        return value
    if type(value) in {tuple, list}:
        return [_json_ready(item) for item in value]
    if type(value) is dict:
        if any(type(key) is not str for key in value):
            raise TypeError("TraCI raw mapping keys must be exact strings")
        return {key: _json_ready(value[key]) for key in sorted(value)}
    raise TypeError(
        f"TraCI raw return is not canonical JSON data: {type(value).__name__}"
    )


@dataclass(frozen=True, slots=True)
class ExecutionTraceRecord:
    trace_sequence: int
    previous_record_sha256: str
    record_type: TraceRecordType
    normalized_time_ms: int
    template_operation_id: str
    canonical_payload_json: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "trace_sequence",
            _strict_nonnegative_int(self.trace_sequence, name="trace_sequence"),
        )
        object.__setattr__(
            self,
            "previous_record_sha256",
            _sha256_hex(
                self.previous_record_sha256,
                name="previous_record_sha256",
            ),
        )
        _exact_enum(self.record_type, TraceRecordType, name="record_type")
        object.__setattr__(
            self,
            "normalized_time_ms",
            _strict_nonnegative_int(
                self.normalized_time_ms,
                name="normalized_time_ms",
            ),
        )
        object.__setattr__(
            self,
            "template_operation_id",
            _identifier(self.template_operation_id, name="template_operation_id"),
        )
        if type(self.canonical_payload_json) is not str:
            raise TypeError("canonical_payload_json must be an exact str")
        try:
            decoded = json.loads(self.canonical_payload_json)
        except json.JSONDecodeError as exc:
            raise ValueError("canonical_payload_json must be JSON") from exc
        if type(decoded) is not dict:
            raise ValueError("canonical_payload_json must encode an object")
        if _trace_payload_text(decoded) != self.canonical_payload_json:
            raise ValueError("canonical_payload_json must use canonical serialization")

    @property
    def hash_payload(self) -> dict[str, object]:
        return {
            "canonical_payload_json": self.canonical_payload_json,
            "execution_trace_schema": EXECUTION_TRACE_SCHEMA_VERSION,
            "normalized_time_ms": self.normalized_time_ms,
            "previous_record_sha256": self.previous_record_sha256,
            "record_type": self.record_type.value,
            "template_operation_id": self.template_operation_id,
            "trace_sequence": self.trace_sequence,
        }

    @property
    def record_sha256(self) -> str:
        return hashlib.sha256(_trace_line_bytes(self.hash_payload)).hexdigest()

    @property
    def canonical_line_bytes(self) -> bytes:
        return _trace_line_bytes(
            {**self.hash_payload, "record_sha256": self.record_sha256}
        )


@dataclass(frozen=True, slots=True)
class TraceFlushAck:
    trace_sequence: int
    record_sha256: str
    acknowledged: bool

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "trace_sequence",
            _strict_nonnegative_int(self.trace_sequence, name="trace_sequence"),
        )
        object.__setattr__(
            self,
            "record_sha256",
            _sha256_hex(self.record_sha256, name="record_sha256"),
        )
        if type(self.acknowledged) is not bool:
            raise TypeError("acknowledged must be an exact bool")


class DurableTraceSink(Protocol):
    def append_and_flush(self, record: ExecutionTraceRecord) -> TraceFlushAck: ...


class TraceDurabilityError(RuntimeError):
    pass


class ExecutionTraceJournal:
    """Canonical LF hash chain whose state advances only after an exact ack."""

    def __init__(self, sink: DurableTraceSink, *, genesis_sha256: str) -> None:
        if not callable(getattr(sink, "append_and_flush", None)):
            raise TypeError("trace sink must provide append_and_flush")
        self._sink = sink
        self._head_sha256 = _sha256_hex(
            genesis_sha256,
            name="genesis_sha256",
        )
        self._record_count = 0
        self._indeterminate = False

    @property
    def head_sha256(self) -> str:
        return self._head_sha256

    @property
    def record_count(self) -> int:
        return self._record_count

    @property
    def indeterminate(self) -> bool:
        return self._indeterminate

    def append(
        self,
        *,
        record_type: TraceRecordType,
        normalized_time_ms: int,
        template_operation_id: str,
        payload: dict[str, object],
    ) -> ExecutionTraceRecord:
        if self._indeterminate:
            raise TraceDurabilityError("trace chain is indeterminate and cannot append")
        record = ExecutionTraceRecord(
            trace_sequence=self._record_count,
            previous_record_sha256=self._head_sha256,
            record_type=record_type,
            normalized_time_ms=normalized_time_ms,
            template_operation_id=template_operation_id,
            canonical_payload_json=_trace_payload_text(payload),
        )
        try:
            ack = self._sink.append_and_flush(record)
        except Exception as exc:
            self._indeterminate = True
            raise TraceDurabilityError("trace append/flush raised") from exc
        if type(ack) is not TraceFlushAck:
            self._indeterminate = True
            raise TraceDurabilityError(
                "trace sink returned a non-exact acknowledgement"
            )
        if (
            not ack.acknowledged
            or ack.trace_sequence != record.trace_sequence
            or ack.record_sha256 != record.record_sha256
        ):
            self._indeterminate = True
            raise TraceDurabilityError(
                "trace acknowledgement does not bind the record"
            )
        self._head_sha256 = record.record_sha256
        self._record_count += 1
        return record


@dataclass(frozen=True, slots=True)
class TraciCallReceipt:
    raw_return: object
    intent_record_sha256: str
    receipt_record_sha256: str


class TraciTransactionError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        call_was_invoked: bool,
        receipt_was_durable: bool,
    ) -> None:
        super().__init__(message)
        self.call_was_invoked = call_was_invoked
        self.receipt_was_durable = receipt_was_durable


class TraciTransactionExecutor:
    """Intent, exactly one call, and receipt transaction with no call retry."""

    def __init__(self, journal: ExecutionTraceJournal) -> None:
        if type(journal) is not ExecutionTraceJournal:
            raise TypeError("journal must be an exact ExecutionTraceJournal")
        self.journal = journal
        self._indeterminate = False

    @property
    def indeterminate(self) -> bool:
        return self._indeterminate or self.journal.indeterminate

    def mark_indeterminate(self) -> None:
        self._indeterminate = True

    def invoke(
        self,
        *,
        kind: TraciCallKind,
        normalized_time_ms: int,
        template_operation_id: str,
        fully_resolved_method: str,
        resolved_arguments: dict[str, object],
        call: Callable[[], object],
        allow_after_failure: bool = False,
    ) -> TraciCallReceipt:
        _exact_enum(kind, TraciCallKind, name="kind")
        if not callable(call):
            raise TypeError("call must be callable")
        if self.indeterminate and not allow_after_failure:
            raise TraciTransactionError(
                "transaction executor is indeterminate",
                call_was_invoked=False,
                receipt_was_durable=False,
            )
        if self.indeterminate and kind is not TraciCallKind.GETTER:
            raise TraciTransactionError(
                "only best-effort getters are allowed after failure",
                call_was_invoked=False,
                receipt_was_durable=False,
            )
        method = _identifier(fully_resolved_method, name="fully_resolved_method")
        intent_payload = {
            "canonical_resolved_arguments": _json_ready(resolved_arguments),
            "fully_resolved_method": method,
            "kind": kind.value,
        }
        try:
            intent = self.journal.append(
                record_type=TraceRecordType.CALL_INTENT,
                normalized_time_ms=normalized_time_ms,
                template_operation_id=template_operation_id,
                payload=intent_payload,
            )
        except TraceDurabilityError:
            self._indeterminate = True
            raise
        try:
            raw_return = call()
        except Exception as exc:
            receipt_durable = False
            source_error: Exception = exc
            try:
                self.journal.append(
                    record_type=TraceRecordType.CALL_RECEIPT,
                    normalized_time_ms=normalized_time_ms,
                    template_operation_id=template_operation_id,
                    payload={
                        "call_status": TraciCallStatus.RAISED.value,
                        "exception_message": str(exc),
                        "exception_type": type(exc).__name__,
                        "linked_intent_record_sha256": intent.record_sha256,
                        "raw_return": None,
                    },
                )
                receipt_durable = True
            except TraceDurabilityError as durability_exc:
                source_error = durability_exc
            finally:
                self._indeterminate = True
            raise TraciTransactionError(
                f"TraCI call raised: {method}",
                call_was_invoked=True,
                receipt_was_durable=receipt_durable,
            ) from source_error
        try:
            normalized_return = _json_ready(raw_return)
        except Exception as exc:
            receipt_durable = False
            source_error = exc
            try:
                self.journal.append(
                    record_type=TraceRecordType.CALL_RECEIPT,
                    normalized_time_ms=normalized_time_ms,
                    template_operation_id=template_operation_id,
                    payload={
                        "adapter_return_validation_error": type(exc).__name__,
                        "call_status": TraciCallStatus.SUCCEEDED.value,
                        "exception_message": None,
                        "exception_type": None,
                        "linked_intent_record_sha256": intent.record_sha256,
                        "raw_return": None,
                    },
                )
                receipt_durable = True
            except TraceDurabilityError as durability_exc:
                source_error = durability_exc
            finally:
                self._indeterminate = True
            raise TraciTransactionError(
                f"TraCI return is not canonical: {method}",
                call_was_invoked=True,
                receipt_was_durable=receipt_durable,
            ) from source_error
        try:
            receipt = self.journal.append(
                record_type=TraceRecordType.CALL_RECEIPT,
                normalized_time_ms=normalized_time_ms,
                template_operation_id=template_operation_id,
                payload={
                    "call_status": TraciCallStatus.SUCCEEDED.value,
                    "exception_message": None,
                    "exception_type": None,
                    "linked_intent_record_sha256": intent.record_sha256,
                    "raw_return": normalized_return,
                },
            )
        except TraceDurabilityError as exc:
            self._indeterminate = True
            raise TraciTransactionError(
                f"TraCI call succeeded but receipt is not durable: {method}",
                call_was_invoked=True,
                receipt_was_durable=False,
            ) from exc
        return TraciCallReceipt(
            raw_return,
            intent.record_sha256,
            receipt.record_sha256,
        )


def exact_milliseconds_from_seconds(value: object) -> int:
    if type(value) is not float:
        raise TypeError("simulation.getTime must return an exact float")
    if not math.isfinite(value) or value < 0.0:
        raise ValueError("simulation.getTime must be finite and nonnegative")
    numerator, denominator = value.as_integer_ratio()
    scaled = numerator * 1000
    if scaled % denominator:
        raise ValueError(
            "simulation.getTime is not on an exact millisecond boundary"
        )
    return _strict_nonnegative_int(
        scaled // denominator,
        name="observed_time_ms",
    )


class CoordinatorPort(Protocol):
    """Dependency-free TraCI surface; class resolution is type-based only."""

    def get_time(self) -> float: ...

    def get_vehicle_ids(self) -> tuple[str, ...]: ...

    def get_vehicle_type_id(self, vehicle_id: str) -> str: ...

    def get_vehicle_class_for_type(self, type_id: str) -> str: ...

    def get_vehicle_lane_id(self, vehicle_id: str) -> str: ...

    def set_disallowed(self, lane_id: str, classes: tuple[str, ...]) -> None: ...

    def set_allowed(self, lane_id: str, classes: tuple[str, ...]) -> None: ...

    def set_max_speed(self, lane_id: str, speed_mps: float) -> None: ...

    def get_allowed(self, lane_id: str) -> tuple[str, ...]: ...

    def get_disallowed(self, lane_id: str) -> tuple[str, ...]: ...

    def get_max_speed(self, lane_id: str) -> float: ...

    def get_vehicle_route(self, vehicle_id: str) -> tuple[str, ...]: ...

    def update_best_lanes(self, vehicle_id: str) -> None: ...

    def get_terminal_partition_snapshot(self) -> dict[str, object]: ...

    def simulation_step(self) -> None: ...


@dataclass(frozen=True, slots=True)
class CoordinatorAuthority:
    """Closed coordinator authority rebuilt from complete external evidence."""

    mapping_bundle: MappingBaselineBundle
    runtime_options: ValidatedRuntimeOptionEvidence
    contract_sha256: str
    prelaunch_traci_trace_record_count: int
    prelaunch_traci_trace_head_sha256: str
    plan: AdapterPlanTemplate
    declared_plan_template_sha256: str

    def __post_init__(self) -> None:
        if type(self.mapping_bundle) is not MappingBaselineBundle:
            raise TypeError("mapping_bundle must be exact MappingBaselineBundle")
        bundle = MappingBaselineBundle(
            self.mapping_bundle._compiled_network_xml,
            self.mapping_bundle._netconvert_version,
            self.mapping_bundle.event_lane_baseline_records,
        )
        if bundle.canonical_json_bytes() != self.mapping_bundle.canonical_json_bytes():
            raise ValueError("mapping bundle differs from its concrete rebuild")
        if type(self.runtime_options) is not ValidatedRuntimeOptionEvidence:
            raise TypeError(
                "runtime_options must be exact ValidatedRuntimeOptionEvidence"
            )
        options = ValidatedRuntimeOptionEvidence(
            self.runtime_options.evidence,
            self.runtime_options.durable_receipt,
        )
        if type(self.plan) is not AdapterPlanTemplate:
            raise TypeError("plan must be an exact AdapterPlanTemplate")
        contract_hash = _sha256_hex(self.contract_sha256, name="contract_sha256")
        prelaunch_count = _strict_nonnegative_int(
            self.prelaunch_traci_trace_record_count,
            name="prelaunch_traci_trace_record_count",
        )
        if prelaunch_count == 0:
            raise ValueError("prelaunch trace record count must be positive")
        prelaunch_head = _sha256_hex(
            self.prelaunch_traci_trace_head_sha256,
            name="prelaunch_traci_trace_head_sha256",
        )
        declared = _sha256_hex(
            self.declared_plan_template_sha256,
            name="declared_plan_template_sha256",
        )
        if (
            self.plan.mapping_bundle.canonical_json_bytes()
            != bundle.canonical_json_bytes()
        ):
            raise ValueError("plan mapping bundle differs from coordinator authority")
        if self.plan.runtime_option_lock_sha256 != options.option_lock_sha256:
            raise ValueError("plan option-lock hash differs from validated evidence")
        if self.plan.runtime_option_readback_sha256 != options.readback_sha256:
            raise ValueError("plan readback hash differs from validated evidence")
        if self.plan.contract_sha256 != contract_hash:
            raise ValueError("plan contract SHA differs from coordinator authority")
        if self.plan.prelaunch_traci_trace_record_count != prelaunch_count:
            raise ValueError("plan prelaunch trace record count differs from authority")
        if self.plan.prelaunch_traci_trace_head_sha256 != prelaunch_head:
            raise ValueError("plan prelaunch trace head differs from authority")
        rebuilt = build_adapter_plan_template(
            self.plan.baseline,
            mapping_bundle=bundle,
            runtime_option_evidence=options,
            contract_sha256=contract_hash,
            prelaunch_traci_trace_record_count=prelaunch_count,
            prelaunch_traci_trace_head_sha256=prelaunch_head,
            pair_member=self.plan.pair_member,
            severity=self.plan.severity,
        )
        if rebuilt.canonical_json_bytes() != self.plan.canonical_json_bytes():
            raise ValueError("plan template does not equal its canonical rebuild")
        if declared != rebuilt.adapter_plan_template_sha256:
            raise ValueError(
                "declared plan template SHA differs from canonical rebuild"
            )
        object.__setattr__(self, "mapping_bundle", bundle)
        object.__setattr__(self, "runtime_options", options)
        object.__setattr__(self, "contract_sha256", contract_hash)
        object.__setattr__(
            self,
            "prelaunch_traci_trace_record_count",
            prelaunch_count,
        )
        object.__setattr__(
            self,
            "prelaunch_traci_trace_head_sha256",
            prelaunch_head,
        )
        object.__setattr__(self, "plan", rebuilt)
        object.__setattr__(self, "declared_plan_template_sha256", declared)


def validate_coordinator_authority(
    mapping_bundle: MappingBaselineBundle,
    runtime_options: ValidatedRuntimeOptionEvidence,
    plan: AdapterPlanTemplate,
    *,
    contract_sha256: str,
    prelaunch_traci_trace_record_count: int,
    prelaunch_traci_trace_head_sha256: str,
    declared_plan_template_sha256: str,
) -> CoordinatorAuthority:
    return CoordinatorAuthority(
        mapping_bundle,
        runtime_options,
        contract_sha256,
        prelaunch_traci_trace_record_count,
        prelaunch_traci_trace_head_sha256,
        plan,
        declared_plan_template_sha256,
    )
def _coordinator_port_methods() -> tuple[str, ...]:
    return (
        "get_time",
        "get_vehicle_ids",
        "get_vehicle_type_id",
        "get_vehicle_class_for_type",
        "get_vehicle_lane_id",
        "set_disallowed",
        "set_allowed",
        "set_max_speed",
        "get_allowed",
        "get_disallowed",
        "get_max_speed",
        "get_vehicle_route",
        "update_best_lanes",
        "get_terminal_partition_snapshot",
        "simulation_step",
    )


def _require_coordinator_port(port: CoordinatorPort) -> None:
    missing = tuple(
        name
        for name in _coordinator_port_methods()
        if not callable(getattr(port, name, None))
    )
    if missing:
        raise TypeError(f"coordinator port is missing callables: {missing!r}")


class LaneRawField(str, Enum):
    ALLOWED = "allowed_classes"
    DISALLOWED = "disallowed_classes"
    MAX_SPEED = "max_speed_mps"


class LaneGetterCallStatus(str, Enum):
    NOT_INVOKED = "NOT_INVOKED"
    SUCCEEDED = "SUCCEEDED"
    RAISED = "RAISED"
    INDETERMINATE = "INDETERMINATE"


_LANE_GETTER_METHOD = {
    LaneRawField.ALLOWED: "traci.lane.getAllowed",
    LaneRawField.DISALLOWED: "traci.lane.getDisallowed",
    LaneRawField.MAX_SPEED: "traci.lane.getMaxSpeed",
}


@dataclass(frozen=True, slots=True, order=True)
class LaneFieldEvidence:
    lane_id: str
    field: LaneRawField
    getter_method: str
    attempted: bool
    call_status: LaneGetterCallStatus
    succeeded: bool
    canonical_raw_json: str | None
    missing_reason: str | None

    def __post_init__(self) -> None:
        lane_id = _identifier(self.lane_id, name="lane_id")
        if lane_id not in EVENT_LANES:
            raise ValueError("lane_id must be an event lane")
        _exact_enum(self.field, LaneRawField, name="field")
        method = _identifier(self.getter_method, name="getter_method")
        if method != _LANE_GETTER_METHOD[self.field]:
            raise ValueError("getter_method does not match lane field")
        if type(self.attempted) is not bool or type(self.succeeded) is not bool:
            raise TypeError("attempted and succeeded must be exact bool values")
        _exact_enum(self.call_status, LaneGetterCallStatus, name="call_status")
        if self.call_status is LaneGetterCallStatus.NOT_INVOKED:
            if self.attempted:
                raise ValueError("NOT_INVOKED evidence cannot be attempted")
        elif not self.attempted:
            raise ValueError("an invoked call status requires attempted=True")
        raw_text = self.canonical_raw_json
        if raw_text is not None:
            if type(raw_text) is not str:
                raise TypeError("canonical_raw_json must be an exact str or None")
            try:
                decoded = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                raise ValueError("canonical_raw_json must be JSON") from exc
            if _canonical_raw_text(decoded) != raw_text:
                raise ValueError("canonical_raw_json must be canonical")
        if self.succeeded:
            if (
                not self.attempted
                or self.call_status is not LaneGetterCallStatus.SUCCEEDED
                or raw_text is None
                or self.missing_reason is not None
            ):
                raise ValueError("successful evidence requires a valid raw return")
        else:
            if type(self.missing_reason) is not str or not self.missing_reason:
                raise ValueError("missing evidence requires an explicit reason")
            if (
                self.call_status is not LaneGetterCallStatus.SUCCEEDED
                and raw_text is not None
            ):
                raise ValueError("only a successful getter may preserve raw data")
        object.__setattr__(self, "lane_id", lane_id)
        object.__setattr__(self, "getter_method", method)

    def payload(self) -> dict[str, object]:
        return {
            "attempted": self.attempted,
            "call_status": self.call_status.value,
            "field": self.field.value,
            "getter_method": self.getter_method,
            "lane_id": self.lane_id,
            "missing": not self.succeeded,
            "missing_reason": self.missing_reason,
            "raw_value": (
                None
                if self.canonical_raw_json is None
                else json.loads(self.canonical_raw_json)
            ),
            "succeeded": self.succeeded,
        }


@dataclass(frozen=True, slots=True)
class DualLaneRawSnapshot:
    time_ms: int
    fields: tuple[LaneFieldEvidence, ...]
    trace_record_sha256: str | None
    failure_trigger_record_sha256: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "time_ms",
            _strict_nonnegative_int(self.time_ms, name="time_ms"),
        )
        if type(self.fields) is not tuple:
            raise TypeError("fields must be an exact tuple")
        if any(type(item) is not LaneFieldEvidence for item in self.fields):
            raise TypeError("fields must contain exact LaneFieldEvidence values")
        expected = tuple(
            (lane_id, field)
            for lane_id in EVENT_LANES
            for field in LaneRawField
        )
        actual = tuple((item.lane_id, item.field) for item in self.fields)
        if actual != expected:
            raise ValueError("snapshot must cover both event lanes and all fields")
        for field_name in (
            "trace_record_sha256",
            "failure_trigger_record_sha256",
        ):
            value = getattr(self, field_name)
            if value is not None:
                object.__setattr__(
                    self,
                    field_name,
                    _sha256_hex(value, name=field_name),
                )

    @property
    def complete(self) -> bool:
        return all(item.succeeded for item in self.fields)

    @property
    def payload(self) -> dict[str, object]:
        return {
            "failure_trigger_record_sha256": self.failure_trigger_record_sha256,
            "fields": [item.payload() for item in self.fields],
            "raw_snapshot_complete": self.complete,
            "time_ms": self.time_ms,
        }

    @property
    def snapshot_sha256(self) -> str:
        return hashlib.sha256(_trace_line_bytes(self.payload)).hexdigest()


def _canonical_raw_text(value: object) -> str:
    return json.dumps(
        _json_ready(value),
        allow_nan=False,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )


def _validate_lane_raw(field: LaneRawField, raw: object) -> object:
    if field in {LaneRawField.ALLOWED, LaneRawField.DISALLOWED}:
        if type(raw) is not tuple:
            raise TypeError("lane class getter must return an exact tuple")
        return [
            _identifier(value, name=f"{field.value} raw return item")
            for value in raw
        ]
    if type(raw) is not float:
        raise TypeError("lane max-speed getter must return an exact float")
    ieee754_binary64_hex(raw)
    return raw


def _persist_lane_snapshot(
    transactions: TraciTransactionExecutor,
    snapshot: DualLaneRawSnapshot,
    *,
    record_type: TraceRecordType,
    template_operation_id: str,
) -> DualLaneRawSnapshot:
    if transactions.journal.indeterminate:
        return snapshot
    try:
        record = transactions.journal.append(
            record_type=record_type,
            normalized_time_ms=snapshot.time_ms,
            template_operation_id=template_operation_id,
            payload={
                **snapshot.payload,
                "snapshot_sha256": snapshot.snapshot_sha256,
            },
        )
    except TraceDurabilityError:
        transactions.mark_indeterminate()
        return snapshot
    return DualLaneRawSnapshot(
        snapshot.time_ms,
        snapshot.fields,
        record.record_sha256,
        snapshot.failure_trigger_record_sha256,
    )


def capture_dual_lane_raw_snapshot(
    port: CoordinatorPort,
    transactions: TraciTransactionExecutor,
    *,
    time_ms: int,
    operation_ids: tuple[str, ...],
    failure_mode: bool,
    failure_trigger_record_sha256: str | None = None,
) -> DualLaneRawSnapshot:
    if type(operation_ids) is not tuple or len(operation_ids) != 6:
        raise ValueError("operation_ids must contain exactly six identifiers")
    operation_ids = tuple(
        _identifier(value, name="operation_id") for value in operation_ids
    )
    trigger_sha = failure_trigger_record_sha256
    if trigger_sha is not None:
        trigger_sha = _sha256_hex(
            trigger_sha,
            name="failure_trigger_record_sha256",
        )
    if failure_mode and trigger_sha is None and not transactions.journal.indeterminate:
        raise ValueError("failure snapshot requires a durable failure trigger")
    fields: list[LaneFieldEvidence] = []
    call_index = 0
    for lane_id in EVENT_LANES:
        for field in LaneRawField:
            operation_id = operation_ids[call_index]
            call_index += 1
            method = _LANE_GETTER_METHOD[field]
            if field is LaneRawField.ALLOWED:
                call = lambda lane_id=lane_id: port.get_allowed(lane_id)
            elif field is LaneRawField.DISALLOWED:
                call = lambda lane_id=lane_id: port.get_disallowed(lane_id)
            else:
                call = lambda lane_id=lane_id: port.get_max_speed(lane_id)
            try:
                receipt = transactions.invoke(
                    kind=TraciCallKind.GETTER,
                    normalized_time_ms=time_ms,
                    template_operation_id=operation_id,
                    fully_resolved_method=method,
                    resolved_arguments={"lane_id": lane_id},
                    call=call,
                    allow_after_failure=(failure_mode or transactions.indeterminate),
                )
                try:
                    normalized = _validate_lane_raw(field, receipt.raw_return)
                except Exception as exc:
                    transactions.mark_indeterminate()
                    fields.append(
                        LaneFieldEvidence(
                            lane_id,
                            field,
                            method,
                            True,
                            LaneGetterCallStatus.SUCCEEDED,
                            False,
                            _canonical_raw_text(receipt.raw_return),
                            f"RAW_VALIDATION_{type(exc).__name__}",
                        )
                    )
                else:
                    fields.append(
                        LaneFieldEvidence(
                            lane_id,
                            field,
                            method,
                            True,
                            LaneGetterCallStatus.SUCCEEDED,
                            True,
                            _canonical_raw_text(normalized),
                            None,
                        )
                    )
            except (TraceDurabilityError, TraciTransactionError) as exc:
                attempted = (
                    exc.call_was_invoked
                    if type(exc) is TraciTransactionError
                    else False
                )
                fields.append(
                    LaneFieldEvidence(
                        lane_id,
                        field,
                        method,
                        attempted,
                        (
                            LaneGetterCallStatus.INDETERMINATE
                            if attempted
                            else LaneGetterCallStatus.NOT_INVOKED
                        ),
                        False,
                        None,
                        type(exc).__name__,
                    )
                )
    snapshot = DualLaneRawSnapshot(
        time_ms,
        tuple(fields),
        None,
        trigger_sha,
    )
    if failure_mode:
        return _persist_lane_snapshot(
            transactions,
            snapshot,
            record_type=TraceRecordType.FAILURE_LANE_SNAPSHOT,
            template_operation_id=operation_ids[0],
        )
    if snapshot.complete:
        return _persist_lane_snapshot(
            transactions,
            snapshot,
            record_type=TraceRecordType.DUAL_LANE_RAW_SNAPSHOT,
            template_operation_id=operation_ids[0],
        )
    return snapshot
@dataclass(frozen=True, slots=True)
class ActivePassengerSnapshot:
    time_ms: int
    ordered_vehicle_ids: tuple[str, ...]
    vehicle_id_to_type_id: tuple[tuple[str, str], ...]
    type_id_to_vehicle_class: tuple[tuple[str, str], ...]
    passenger_vehicle_ids: tuple[str, ...]
    trace_record_sha256: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "time_ms",
            _strict_nonnegative_int(self.time_ms, name="time_ms"),
        )
        for field_name in (
            "ordered_vehicle_ids",
            "passenger_vehicle_ids",
        ):
            values = getattr(self, field_name)
            if type(values) is not tuple:
                raise TypeError(f"{field_name} must be an exact tuple")
            normalized = _identifier_tuple(
                values,
                name=field_name,
                allow_empty=True,
            )
            if normalized != values:
                raise ValueError(f"{field_name} must be sorted and unique")
        for field_name in (
            "vehicle_id_to_type_id",
            "type_id_to_vehicle_class",
        ):
            rows = getattr(self, field_name)
            if type(rows) is not tuple or any(
                type(row) is not tuple or len(row) != 2 for row in rows
            ):
                raise TypeError(f"{field_name} must contain exact pairs")
            rebuilt = tuple(
                (
                    _identifier(row[0], name=f"{field_name} key"),
                    _identifier(row[1], name=f"{field_name} value"),
                )
                for row in rows
            )
            if rebuilt != tuple(sorted(rebuilt)):
                raise ValueError(f"{field_name} must use sorted order")
            object.__setattr__(self, field_name, rebuilt)
        object.__setattr__(
            self,
            "trace_record_sha256",
            _sha256_hex(self.trace_record_sha256, name="trace_record_sha256"),
        )
        if tuple(row[0] for row in self.vehicle_id_to_type_id) != (
            self.ordered_vehicle_ids
        ):
            raise ValueError("every active vehicle must resolve to exactly one type")
        classes = dict(self.type_id_to_vehicle_class)
        if set(classes) != {row[1] for row in self.vehicle_id_to_type_id}:
            raise ValueError("every unique type must resolve to exactly one class")
        expected_passengers = tuple(
            vehicle_id
            for vehicle_id, type_id in self.vehicle_id_to_type_id
            if classes[type_id] == PASSENGER_CLASS
        )
        if self.passenger_vehicle_ids != expected_passengers:
            raise ValueError("passenger ids differ from exact type-class resolution")

    @property
    def payload(self) -> dict[str, object]:
        return {
            "exact_passenger_vehicle_ids": list(self.passenger_vehicle_ids),
            "normalized_time_ms": self.time_ms,
            "ordered_type_id_to_vehicle_class": [
                {"type_id": type_id, "vehicle_class": vehicle_class}
                for type_id, vehicle_class in self.type_id_to_vehicle_class
            ],
            "ordered_vehicle_id_to_type_id": [
                {"type_id": type_id, "vehicle_id": vehicle_id}
                for vehicle_id, type_id in self.vehicle_id_to_type_id
            ],
            "ordered_vehicle_ids": list(self.ordered_vehicle_ids),
            "selector_id": "FOREACH_ACTIVE_PASSENGER_SORTED",
        }

    @property
    def selector_snapshot_sha256(self) -> str:
        return hashlib.sha256(_trace_line_bytes(self.payload)).hexdigest()


def _strict_active_ids(raw: object) -> tuple[str, ...]:
    if type(raw) is not tuple:
        raise TypeError("vehicle.getIDList must return an exact tuple")
    normalized = _identifier_tuple(
        raw,
        name="active_vehicle_ids",
        allow_empty=True,
    )
    return normalized


def capture_active_passenger_snapshot(
    port: CoordinatorPort,
    transactions: TraciTransactionExecutor,
    *,
    time_ms: int,
    template_operation_id: str,
) -> ActivePassengerSnapshot:
    operation_id = _identifier(
        template_operation_id,
        name="template_operation_id",
    )
    id_receipt = transactions.invoke(
        kind=TraciCallKind.GETTER,
        normalized_time_ms=time_ms,
        template_operation_id=operation_id,
        fully_resolved_method="traci.vehicle.getIDList",
        resolved_arguments={},
        call=port.get_vehicle_ids,
    )
    vehicle_ids = _strict_active_ids(id_receipt.raw_return)
    vehicle_types = []
    for vehicle_id in vehicle_ids:
        receipt = transactions.invoke(
            kind=TraciCallKind.GETTER,
            normalized_time_ms=time_ms,
            template_operation_id=operation_id,
            fully_resolved_method="traci.vehicle.getTypeID",
            resolved_arguments={"vehicle_id": vehicle_id},
            call=lambda vehicle_id=vehicle_id: port.get_vehicle_type_id(vehicle_id),
        )
        type_id = _identifier(receipt.raw_return, name="vehicle type id")
        vehicle_types.append((vehicle_id, type_id))
    type_classes = []
    for type_id in sorted({row[1] for row in vehicle_types}):
        receipt = transactions.invoke(
            kind=TraciCallKind.GETTER,
            normalized_time_ms=time_ms,
            template_operation_id=operation_id,
            fully_resolved_method="traci.vehicletype.getVehicleClass",
            resolved_arguments={"type_id": type_id},
            call=lambda type_id=type_id: port.get_vehicle_class_for_type(type_id),
        )
        vehicle_class = _identifier(
            receipt.raw_return,
            name="vehicle type class",
        )
        type_classes.append((type_id, vehicle_class))
    class_by_type = dict(type_classes)
    passenger_ids = tuple(
        vehicle_id
        for vehicle_id, type_id in vehicle_types
        if class_by_type[type_id] == PASSENGER_CLASS
    )
    payload = {
        "exact_passenger_vehicle_ids": list(passenger_ids),
        "normalized_time_ms": time_ms,
        "ordered_type_id_to_vehicle_class": [
            {"type_id": key, "vehicle_class": value}
            for key, value in type_classes
        ],
        "ordered_vehicle_id_to_type_id": [
            {"type_id": value, "vehicle_id": key}
            for key, value in vehicle_types
        ],
        "ordered_vehicle_ids": list(vehicle_ids),
        "selector_id": "FOREACH_ACTIVE_PASSENGER_SORTED",
    }
    snapshot_sha256 = hashlib.sha256(_trace_line_bytes(payload)).hexdigest()
    record = transactions.journal.append(
        record_type=TraceRecordType.SELECTOR_SNAPSHOT,
        normalized_time_ms=time_ms,
        template_operation_id=operation_id,
        payload={**payload, "selector_snapshot_sha256": snapshot_sha256},
    )
    return ActivePassengerSnapshot(
        time_ms,
        vehicle_ids,
        tuple(vehicle_types),
        tuple(type_classes),
        passenger_ids,
        record.record_sha256,
    )
@dataclass(frozen=True, slots=True)
class DurableOnsetAuthority:
    time_ms: int
    severity: Severity
    mapping_bundle_sha256: str
    baseline_state_sha256: str
    adapter_plan_template_sha256: str
    active_passenger_snapshot_sha256: str
    grandfather_snapshot_sha256: str
    grandfather_vehicle_ids: tuple[str, ...]
    event_lane_baseline_records_json: str
    onset_receipt_record_sha256: str

    def __post_init__(self) -> None:
        time_ms = _strict_nonnegative_int(self.time_ms, name="time_ms")
        if time_ms != EVENT_ONSET_MS:
            raise ValueError("onset authority must bind exactly 1500 seconds")
        object.__setattr__(self, "time_ms", time_ms)
        _exact_enum(self.severity, Severity, name="severity")
        for field_name in (
            "mapping_bundle_sha256",
            "baseline_state_sha256",
            "adapter_plan_template_sha256",
            "active_passenger_snapshot_sha256",
            "grandfather_snapshot_sha256",
            "onset_receipt_record_sha256",
        ):
            object.__setattr__(
                self,
                field_name,
                _sha256_hex(getattr(self, field_name), name=field_name),
            )
        object.__setattr__(
            self,
            "grandfather_vehicle_ids",
            _identifier_tuple(
                self.grandfather_vehicle_ids,
                name="grandfather_vehicle_ids",
                allow_empty=True,
            ),
        )
        if type(self.event_lane_baseline_records_json) is not str:
            raise TypeError("event_lane_baseline_records_json must be exact str")
        baseline_rows = json.loads(self.event_lane_baseline_records_json)
        if type(baseline_rows) is not list:
            raise ValueError("event lane baseline evidence must encode a list")
        if _canonical_raw_text(baseline_rows) != self.event_lane_baseline_records_json:
            raise ValueError("event lane baseline evidence must be canonical JSON")

    @property
    def severity_id(self) -> str:
        return self.severity.value

    @property
    def event_lane_baseline_records(self) -> list[object]:
        value = json.loads(self.event_lane_baseline_records_json)
        assert type(value) is list
        return value

    @property
    def mapping_sha256(self) -> str:
        """Compatibility alias bound to the complete bundle, never a subset."""

        return self.mapping_bundle_sha256


def capture_durable_onset_authority(
    port: CoordinatorPort,
    transactions: TraciTransactionExecutor,
    authority: CoordinatorAuthority,
    mapping: ViaTargetMapping,
    onset_ledger_evidence: OnsetLedgerEvidence,
    *,
    time_ms: int,
    template_operation_id: str,
) -> tuple[
    DurableOnsetAuthority,
    ActivePassengerSnapshot,
    GrandfatherTracker,
]:
    if type(authority) is not CoordinatorAuthority:
        raise TypeError("authority must be an exact CoordinatorAuthority")
    if type(mapping) is not ViaTargetMapping:
        raise TypeError("mapping must be an exact ViaTargetMapping")
    if type(onset_ledger_evidence) is not OnsetLedgerEvidence:
        raise TypeError("onset_ledger_evidence must be exact OnsetLedgerEvidence")
    ledger_evidence = OnsetLedgerEvidence(
        onset_ledger_evidence.ledger_active_ids,
        onset_ledger_evidence.ledger_teleport_buffer_ids,
        onset_ledger_evidence.durable_receipt,
    )
    plan = authority.plan
    if plan.pair_member is not PairMember.EVENT:
        raise ValueError("grandfather capture is forbidden for NO_EVENT")
    if mapping.severity is not plan.severity:
        raise ValueError("grandfather mapping severity differs from the plan")
    if (
        mapping.compiled_network_sha256
        != authority.mapping_bundle.compiled_network_sha256
    ):
        raise ValueError("grandfather compiled network differs from bundle")
    if time_ms != EVENT_ONSET_MS:
        raise ValueError("grandfather capture is only authorized at onset")
    operation_id = _identifier(
        template_operation_id,
        name="template_operation_id",
    )
    active = capture_active_passenger_snapshot(
        port,
        transactions,
        time_ms=time_ms,
        template_operation_id=operation_id,
    )
    active_ids_match = (
        active.ordered_vehicle_ids == ledger_evidence.ledger_active_ids
    )
    all_active_are_passenger = (
        active.passenger_vehicle_ids == active.ordered_vehicle_ids
    )
    teleport_buffer_empty = not ledger_evidence.ledger_teleport_buffer_ids
    transactions.journal.append(
        record_type=TraceRecordType.SELECTOR_SNAPSHOT,
        normalized_time_ms=time_ms,
        template_operation_id=operation_id,
        payload={
            "active_ids_exactly_match_independent_ledger": active_ids_match,
            "active_passenger_selector_snapshot_sha256": (
                active.selector_snapshot_sha256
            ),
            "all_active_vehicle_classes_are_passenger": (
                all_active_are_passenger
            ),
            "independent_ledger_evidence": ledger_evidence.payload,
            "independent_ledger_receipt": (
                ledger_evidence.durable_receipt.payload
            ),
            "onset_ledger_gate": True,
            "teleport_buffer_empty": teleport_buffer_empty,
        },
    )
    if not active_ids_match:
        raise ValueError(
            "onset TraCI active IDs differ from independent integer ledger"
        )
    if not all_active_are_passenger:
        raise ValueError("onset vehicle class drift violates the frozen T2 fleet")
    if not teleport_buffer_empty:
        raise ValueError("onset independent teleport buffer must be empty")

    lane_rows = []
    positions = []
    on_affected = []
    on_exact_via = []
    affected = set(mapping.affected_lane_ids)
    exact_via = set(mapping.exact_via_lane_ids)
    type_by_vehicle = dict(active.vehicle_id_to_type_id)
    class_by_type = dict(active.type_id_to_vehicle_class)
    for vehicle_id in active.passenger_vehicle_ids:
        receipt = transactions.invoke(
            kind=TraciCallKind.GETTER,
            normalized_time_ms=time_ms,
            template_operation_id=operation_id,
            fully_resolved_method="traci.vehicle.getLaneID",
            resolved_arguments={"vehicle_id": vehicle_id},
            call=lambda vehicle_id=vehicle_id: port.get_vehicle_lane_id(vehicle_id),
        )
        lane_id = _identifier(receipt.raw_return, name="vehicle lane id")
        vehicle_class = class_by_type[type_by_vehicle[vehicle_id]]
        positions.append(RoadPosition(vehicle_id, vehicle_class, lane_id))
        mapped_target = None
        if lane_id in affected:
            on_affected.append(vehicle_id)
            mapped_target = lane_id
        elif lane_id in exact_via:
            on_exact_via.append(vehicle_id)
            mapped_target = mapping.target_for_exact_via(lane_id)
        lane_rows.append(
            {
                "exact_mapped_affected_lane_id": mapped_target,
                "lane_id": lane_id,
                "vehicle_class": vehicle_class,
                "vehicle_id": vehicle_id,
            }
        )
    observation = OnsetObservation(
        time_ms,
        plan.severity,
        mapping.sha256,
        plan.baseline_state_sha256,
        authority.declared_plan_template_sha256,
        tuple(positions),
        ledger_evidence.ledger_active_ids,
        ledger_evidence.ledger_teleport_buffer_ids,
    )
    baseline_rows = [
        row.payload()
        for row in authority.mapping_bundle.event_lane_baseline_records
    ]
    common_payload = {
        "active_passenger_selector_snapshot_sha256": (
            active.selector_snapshot_sha256
        ),
        "adapter_plan_template_sha256": (
            authority.declared_plan_template_sha256
        ),
        "baseline_state_sha256": plan.baseline_state_sha256,
        "event_lane_baseline_records": baseline_rows,
        "independent_ledger_evidence": ledger_evidence.payload,
        "independent_ledger_receipt": ledger_evidence.durable_receipt.payload,
        "mapping_bundle_sha256": authority.mapping_bundle.mapping_bundle_sha256,
        "severity_id": plan.severity_id,
    }
    snapshot_payload = {
        **common_payload,
        "grandfather_onset_observation": observation.canonical_payload,
        "grandfather_onset_observation_sha256": observation.sha256,
        "on_affected_lane_vehicle_ids": sorted(on_affected),
        "on_exact_via_lane_vehicle_ids": sorted(on_exact_via),
        "passenger_lane_rows": lane_rows,
        "time_ms": time_ms,
        "via_target_mapping_sha256": mapping.sha256,
    }
    grandfather_sha = hashlib.sha256(
        _trace_line_bytes(snapshot_payload)
    ).hexdigest()
    snapshot_record = transactions.journal.append(
        record_type=TraceRecordType.GRANDFATHER_ONSET_SNAPSHOT,
        normalized_time_ms=time_ms,
        template_operation_id=operation_id,
        payload={
            **snapshot_payload,
            "grandfather_snapshot_sha256": grandfather_sha,
        },
    )
    raw_flush = GrandfatherFlushReceipt(
        snapshot_record.trace_sequence,
        observation.sha256,
        True,
    )
    derivation = derive_onset(mapping, observation, raw_flush)
    grandfather_ids = tuple(
        status.grant.vehicle_id for status in derivation.statuses
    )
    receipt_payload = {
        **common_payload,
        "grandfather_snapshot_sha256": grandfather_sha,
        "grandfather_trace": derivation.trace_payload,
        "grandfather_trace_sha256": derivation.trace_sha256,
        "grandfather_vehicle_ids": list(grandfather_ids),
        "normalized_time_ms": time_ms,
        "via_target_mapping_sha256": mapping.sha256,
    }
    onset_receipt = transactions.journal.append(
        record_type=TraceRecordType.ONSET_RECEIPT,
        normalized_time_ms=time_ms,
        template_operation_id=operation_id,
        payload=receipt_payload,
    )
    trace_flush = GrandfatherFlushReceipt(
        onset_receipt.trace_sequence,
        derivation.trace_sha256,
        True,
    )
    tracker = derivation.commit(
        OnsetCaptureReceipt(
            time_ms,
            plan.severity,
            mapping.sha256,
            plan.baseline_state_sha256,
            authority.declared_plan_template_sha256,
            raw_flush,
            trace_flush,
        )
    )
    return (
        DurableOnsetAuthority(
            time_ms,
            plan.severity,
            authority.mapping_bundle.mapping_bundle_sha256,
            plan.baseline_state_sha256,
            authority.declared_plan_template_sha256,
            active.selector_snapshot_sha256,
            grandfather_sha,
            grandfather_ids,
            _canonical_raw_text(baseline_rows),
            onset_receipt.record_sha256,
        ),
        active,
        tracker,
    )

class CoordinatorState(str, Enum):
    READY = "READY"
    INDETERMINATE = "INDETERMINATE"
    COMPLETE = "COMPLETE"


class LaneSnapshotFailure(RuntimeError):
    def __init__(self, snapshot: DualLaneRawSnapshot, message: str) -> None:
        super().__init__(message)
        self.snapshot = snapshot


class CoordinatorIndeterminateError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        failure_snapshot: DualLaneRawSnapshot,
    ) -> None:
        super().__init__(message)
        self.failure_snapshot = failure_snapshot


@dataclass(frozen=True, slots=True)
class CoordinatedBoundaryResult:
    boundary_time_ms: int
    lane_snapshot: DualLaneRawSnapshot
    active_passenger_vehicle_ids: tuple[str, ...]
    onset_authority: DurableOnsetAuthority | None
    terminal_partition: dict[str, object] | None
    trace_head_sha256: str
    trace_record_count: int


def _plan_operation_id(
    plan: AdapterPlanTemplate,
    operation: OperationTemplate,
) -> str:
    return plan.static_template_operation_id(operation)


def _decode_speed_argument(operation: OperationTemplate) -> float:
    payload = json.loads(operation.canonical_argument_json)
    if set(payload) != {"speed_ieee754_binary64_hex"}:
        raise ValueError("speed operation argument changed shape")
    encoded = payload["speed_ieee754_binary64_hex"]
    if type(encoded) is not str or len(encoded) != 16:
        raise ValueError("speed operation requires one binary64 hex value")
    try:
        speed = struct.unpack(">d", bytes.fromhex(encoded))[0]
    except (ValueError, struct.error) as exc:
        raise ValueError("speed operation contains invalid binary64 hex") from exc
    ieee754_binary64_hex(speed)
    return speed


def _decode_class_argument(operation: OperationTemplate) -> tuple[str, ...]:
    payload = json.loads(operation.canonical_argument_json)
    if set(payload) != {"classes"} or type(payload["classes"]) is not list:
        raise ValueError("permission operation argument changed shape")
    return _identifier_tuple(
        tuple(payload["classes"]),
        name="permission classes",
        allow_empty=True,
    )


def _snapshot_observed_states(
    snapshot: DualLaneRawSnapshot,
) -> tuple[ObservedLaneState, ...]:
    if not snapshot.complete:
        raise LaneSnapshotFailure(snapshot, "dual-lane snapshot is incomplete")
    values = {
        (item.lane_id, item.field): json.loads(item.canonical_raw_json)
        for item in snapshot.fields
    }
    return tuple(
        ObservedLaneState(
            lane_id,
            tuple(values[(lane_id, LaneRawField.ALLOWED)]),
            tuple(values[(lane_id, LaneRawField.DISALLOWED)]),
            values[(lane_id, LaneRawField.MAX_SPEED)],
        )
        for lane_id in EVENT_LANES
    )


def _verify_snapshot_against_plan(
    authority: CoordinatorAuthority,
    snapshot: DualLaneRawSnapshot,
) -> None:
    observed = _snapshot_observed_states(snapshot)
    expected = expected_lane_states(
        authority.plan.baseline,
        pair_member=authority.plan.pair_member,
        severity=authority.plan.severity,
        time_ms=snapshot.time_ms,
    )
    for expected_state, observed_state in zip(expected, observed, strict=True):
        assert_lane_state_matches(expected_state, observed_state)


def _lane_readback_operation_ids(
    plan: AdapterPlanTemplate,
    operations: tuple[OperationTemplate, ...],
) -> tuple[str, ...]:
    expected = tuple(
        (lane_id, method)
        for lane_id in EVENT_LANES
        for method in (
            "traci.lane.getAllowed",
            "traci.lane.getDisallowed",
            "traci.lane.getMaxSpeed",
        )
    )
    actual = tuple((item.lane_id, item.method) for item in operations)
    if actual != expected or any(
        item.operation_role is not OperationRole.LANE_READBACK
        for item in operations
    ):
        raise ValueError(
            "lane readback rows differ from the frozen six-call expansion"
        )
    return tuple(_plan_operation_id(plan, item) for item in operations)


def _apply_static_lane_mutation(
    port: CoordinatorPort,
    transactions: TraciTransactionExecutor,
    plan: AdapterPlanTemplate,
    operation: OperationTemplate,
) -> None:
    if operation.operation_role is not OperationRole.LANE_MUTATION:
        raise ValueError("operation is not a lane mutation")
    lane_id = _identifier(operation.lane_id, name="lane_id")
    operation_id = _plan_operation_id(plan, operation)
    if operation.method == "traci.lane.setDisallowed":
        classes = _decode_class_argument(operation)
        call = lambda: port.set_disallowed(lane_id, classes)
        arguments = {"classes": list(classes), "lane_id": lane_id}
    elif operation.method == "traci.lane.setAllowed":
        classes = _decode_class_argument(operation)
        call = lambda: port.set_allowed(lane_id, classes)
        arguments = {"classes": list(classes), "lane_id": lane_id}
    elif operation.method == "traci.lane.setMaxSpeed":
        speed = _decode_speed_argument(operation)
        call = lambda: port.set_max_speed(lane_id, speed)
        arguments = {
            "lane_id": lane_id,
            "speed_ieee754_binary64_hex": ieee754_binary64_hex(speed),
        }
    else:
        raise ValueError("plan contains an unauthorized lane mutation method")
    transactions.invoke(
        kind=TraciCallKind.SETTER,
        normalized_time_ms=operation.boundary_time_ms,
        template_operation_id=operation_id,
        fully_resolved_method=operation.method,
        resolved_arguments=arguments,
        call=call,
    )


def _execute_foreach_vehicle_block(
    port: CoordinatorPort,
    transactions: TraciTransactionExecutor,
    plan: AdapterPlanTemplate,
    operations: tuple[OperationTemplate, ...],
    snapshot: ActivePassengerSnapshot,
) -> tuple[dict[str, object], ...]:
    if tuple(item.operation_role for item in operations) != (
        OperationRole.ROUTE_BEFORE,
        OperationRole.UPDATE_BEST_LANES,
        OperationRole.ROUTE_AFTER,
    ):
        raise ValueError("FOREACH vehicle operation block changed order")
    before_row, update_row, after_row = operations
    verifications = []
    for vehicle_id in snapshot.passenger_vehicle_ids:
        before = transactions.invoke(
            kind=TraciCallKind.GETTER,
            normalized_time_ms=snapshot.time_ms,
            template_operation_id=_plan_operation_id(plan, before_row),
            fully_resolved_method="traci.vehicle.getRoute",
            resolved_arguments={"vehicle_id": vehicle_id},
            call=lambda vehicle_id=vehicle_id: port.get_vehicle_route(vehicle_id),
        )
        before_route = _route_tuple(before.raw_return)
        transactions.invoke(
            kind=TraciCallKind.UPDATE,
            normalized_time_ms=snapshot.time_ms,
            template_operation_id=_plan_operation_id(plan, update_row),
            fully_resolved_method="traci.vehicle.updateBestLanes",
            resolved_arguments={"vehicle_id": vehicle_id},
            call=lambda vehicle_id=vehicle_id: port.update_best_lanes(vehicle_id),
        )
        after = transactions.invoke(
            kind=TraciCallKind.GETTER,
            normalized_time_ms=snapshot.time_ms,
            template_operation_id=_plan_operation_id(plan, after_row),
            fully_resolved_method="traci.vehicle.getRoute",
            resolved_arguments={"vehicle_id": vehicle_id},
            call=lambda vehicle_id=vehicle_id: port.get_vehicle_route(vehicle_id),
        )
        after_route = _route_tuple(after.raw_return)
        before_sha = _route_payload(before_route)["route_sha256"]
        after_sha = _route_payload(after_route)["route_sha256"]
        passed = before_route == after_route
        verifications.append(
            {
                "after_route_sha256": after_sha,
                "before_route_sha256": before_sha,
                "route_unchanged": passed,
                "vehicle_id": vehicle_id,
            }
        )
        if not passed:
            transactions.mark_indeterminate()
            raise ValueError("updateBestLanes changed a vehicle route")
    return tuple(verifications)
LEDGER_EVIDENCE_SCHEMA_VERSION = "T2-INDEPENDENT-LEDGER-EVIDENCE-v1"


def _exact_ledger_ids(values: object, *, name: str) -> tuple[str, ...]:
    if type(values) is not tuple:
        raise TypeError(f"{name} must be an exact tuple")
    return _identifier_tuple(values, name=name, allow_empty=True)


def _ledger_evidence_payload_sha256(payload: dict[str, object]) -> str:
    return hashlib.sha256(_trace_line_bytes(payload)).hexdigest()


@dataclass(frozen=True, slots=True)
class DurableLedgerEvidenceReceipt:
    """Independent ledger-chain receipt, distinct from all TraCI evidence."""

    record_count: int
    head_sha256: str
    payload_sha256: str
    acknowledged: bool

    def __post_init__(self) -> None:
        count = _strict_nonnegative_int(self.record_count, name="record_count")
        if count == 0:
            raise ValueError("durable ledger record_count must be positive")
        object.__setattr__(self, "record_count", count)
        object.__setattr__(
            self,
            "head_sha256",
            _sha256_hex(self.head_sha256, name="head_sha256"),
        )
        object.__setattr__(
            self,
            "payload_sha256",
            _sha256_hex(self.payload_sha256, name="payload_sha256"),
        )
        if type(self.acknowledged) is not bool:
            raise TypeError("acknowledged must be an exact bool")

    def require(self, expected_payload_sha256: str) -> None:
        expected = _sha256_hex(
            expected_payload_sha256,
            name="expected_payload_sha256",
        )
        if not self.acknowledged:
            raise ValueError("independent ledger evidence is not durable")
        if self.payload_sha256 != expected:
            raise ValueError("ledger receipt does not bind its evidence payload")

    @property
    def payload(self) -> dict[str, object]:
        return {
            "acknowledged": self.acknowledged,
            "head_sha256": self.head_sha256,
            "payload_sha256": self.payload_sha256,
            "record_count": self.record_count,
        }


@dataclass(frozen=True, slots=True)
class OnsetLedgerEvidence:
    """Independent integer-ledger authority for the exact onset instant."""

    ledger_active_ids: tuple[str, ...]
    ledger_teleport_buffer_ids: tuple[str, ...]
    durable_receipt: DurableLedgerEvidenceReceipt

    def __post_init__(self) -> None:
        active = _exact_ledger_ids(
            self.ledger_active_ids,
            name="ledger_active_ids",
        )
        teleport = _exact_ledger_ids(
            self.ledger_teleport_buffer_ids,
            name="ledger_teleport_buffer_ids",
        )
        if type(self.durable_receipt) is not DurableLedgerEvidenceReceipt:
            raise TypeError(
                "durable_receipt must be exact DurableLedgerEvidenceReceipt"
            )
        receipt = DurableLedgerEvidenceReceipt(
            self.durable_receipt.record_count,
            self.durable_receipt.head_sha256,
            self.durable_receipt.payload_sha256,
            self.durable_receipt.acknowledged,
        )
        object.__setattr__(self, "ledger_active_ids", active)
        object.__setattr__(self, "ledger_teleport_buffer_ids", teleport)
        object.__setattr__(self, "durable_receipt", receipt)
        receipt.require(self.payload_sha256)

    @property
    def payload(self) -> dict[str, object]:
        return {
            "evidence_role": "EVENT_ONSET",
            "ledger_active_ids": list(self.ledger_active_ids),
            "ledger_teleport_buffer_ids": list(
                self.ledger_teleport_buffer_ids
            ),
            "normalized_time_ms": EVENT_ONSET_MS,
            "schema_version": LEDGER_EVIDENCE_SCHEMA_VERSION,
        }

    @property
    def payload_sha256(self) -> str:
        return _ledger_evidence_payload_sha256(self.payload)

    @classmethod
    def from_durable_snapshot(
        cls,
        ledger_active_ids: tuple[str, ...],
        ledger_teleport_buffer_ids: tuple[str, ...] = (),
        *,
        record_count: int,
        head_sha256: str,
    ) -> OnsetLedgerEvidence:
        active = _exact_ledger_ids(
            ledger_active_ids,
            name="ledger_active_ids",
        )
        teleport = _exact_ledger_ids(
            ledger_teleport_buffer_ids,
            name="ledger_teleport_buffer_ids",
        )
        payload = {
            "evidence_role": "EVENT_ONSET",
            "ledger_active_ids": list(active),
            "ledger_teleport_buffer_ids": list(teleport),
            "normalized_time_ms": EVENT_ONSET_MS,
            "schema_version": LEDGER_EVIDENCE_SCHEMA_VERSION,
        }
        receipt = DurableLedgerEvidenceReceipt(
            record_count,
            head_sha256,
            _ledger_evidence_payload_sha256(payload),
            True,
        )
        return cls(active, teleport, receipt)


@dataclass(frozen=True, slots=True)
class GrandfatherStepLedgerEvidence:
    """Independent durable ledger facts for one exact 0.5-second step."""

    time_ms: int
    ledger_active_ids: tuple[str, ...]
    ledger_teleport_buffer_ids: tuple[str, ...]
    arrived_ids: tuple[str, ...]
    removed_ids: tuple[str, ...]
    teleport_started_ids: tuple[str, ...]
    teleport_ended_ids: tuple[str, ...]
    durable_receipt: DurableLedgerEvidenceReceipt

    def __post_init__(self) -> None:
        time_ms = _strict_nonnegative_int(self.time_ms, name="time_ms")
        if not EVENT_ONSET_MS < time_ms <= IMPAIRMENT_END_MS:
            raise ValueError("step ledger time must be within grandfather tracking")
        object.__setattr__(self, "time_ms", time_ms)
        for field_name in (
            "ledger_active_ids",
            "ledger_teleport_buffer_ids",
            "arrived_ids",
            "removed_ids",
            "teleport_started_ids",
            "teleport_ended_ids",
        ):
            object.__setattr__(
                self,
                field_name,
                _exact_ledger_ids(getattr(self, field_name), name=field_name),
            )
        if type(self.durable_receipt) is not DurableLedgerEvidenceReceipt:
            raise TypeError(
                "durable_receipt must be exact DurableLedgerEvidenceReceipt"
            )
        receipt = DurableLedgerEvidenceReceipt(
            self.durable_receipt.record_count,
            self.durable_receipt.head_sha256,
            self.durable_receipt.payload_sha256,
            self.durable_receipt.acknowledged,
        )
        object.__setattr__(self, "durable_receipt", receipt)
        receipt.require(self.payload_sha256)

    @property
    def payload(self) -> dict[str, object]:
        return {
            "arrived_ids": list(self.arrived_ids),
            "evidence_role": "GRANDFATHER_STEP",
            "ledger_active_ids": list(self.ledger_active_ids),
            "ledger_teleport_buffer_ids": list(
                self.ledger_teleport_buffer_ids
            ),
            "normalized_time_ms": self.time_ms,
            "removed_ids": list(self.removed_ids),
            "schema_version": LEDGER_EVIDENCE_SCHEMA_VERSION,
            "teleport_ended_ids": list(self.teleport_ended_ids),
            "teleport_started_ids": list(self.teleport_started_ids),
        }

    @property
    def payload_sha256(self) -> str:
        return _ledger_evidence_payload_sha256(self.payload)

    @classmethod
    def from_durable_snapshot(
        cls,
        time_ms: int,
        ledger_active_ids: tuple[str, ...],
        *,
        ledger_teleport_buffer_ids: tuple[str, ...] = (),
        arrived_ids: tuple[str, ...] = (),
        removed_ids: tuple[str, ...] = (),
        teleport_started_ids: tuple[str, ...] = (),
        teleport_ended_ids: tuple[str, ...] = (),
        record_count: int,
        head_sha256: str,
    ) -> GrandfatherStepLedgerEvidence:
        normalized_time = _strict_nonnegative_int(time_ms, name="time_ms")
        values = {
            "ledger_active_ids": _exact_ledger_ids(
                ledger_active_ids,
                name="ledger_active_ids",
            ),
            "ledger_teleport_buffer_ids": _exact_ledger_ids(
                ledger_teleport_buffer_ids,
                name="ledger_teleport_buffer_ids",
            ),
            "arrived_ids": _exact_ledger_ids(arrived_ids, name="arrived_ids"),
            "removed_ids": _exact_ledger_ids(removed_ids, name="removed_ids"),
            "teleport_started_ids": _exact_ledger_ids(
                teleport_started_ids,
                name="teleport_started_ids",
            ),
            "teleport_ended_ids": _exact_ledger_ids(
                teleport_ended_ids,
                name="teleport_ended_ids",
            ),
        }
        payload = {
            "arrived_ids": list(values["arrived_ids"]),
            "evidence_role": "GRANDFATHER_STEP",
            "ledger_active_ids": list(values["ledger_active_ids"]),
            "ledger_teleport_buffer_ids": list(
                values["ledger_teleport_buffer_ids"]
            ),
            "normalized_time_ms": normalized_time,
            "removed_ids": list(values["removed_ids"]),
            "schema_version": LEDGER_EVIDENCE_SCHEMA_VERSION,
            "teleport_ended_ids": list(values["teleport_ended_ids"]),
            "teleport_started_ids": list(values["teleport_started_ids"]),
        }
        receipt = DurableLedgerEvidenceReceipt(
            record_count,
            head_sha256,
            _ledger_evidence_payload_sha256(payload),
            True,
        )
        return cls(
            normalized_time,
            values["ledger_active_ids"],
            values["ledger_teleport_buffer_ids"],
            values["arrived_ids"],
            values["removed_ids"],
            values["teleport_started_ids"],
            values["teleport_ended_ids"],
            receipt,
        )
def _validate_via_target_mapping(
    authority: CoordinatorAuthority,
    mapping: ViaTargetMapping,
) -> ViaTargetMapping:
    if mapping.severity is not authority.plan.severity:
        raise ValueError("grandfather mapping severity differs from plan")
    bundle = authority.mapping_bundle
    if mapping.compiled_network_sha256 != bundle.compiled_network_sha256:
        raise ValueError("grandfather compiled network differs from mapping bundle")
    expected_pairs = tuple(
        sorted(
            (
                row.exact_via_lane_id,
                row.affected_lane_id,
            )
            for row in bundle.derived_via_to_affected_lane_pairs
            if row.severity_id == authority.plan.severity_id
        )
    )
    actual_pairs = tuple(
        (binding.exact_via_lane_id, binding.affected_lane_id)
        for binding in mapping.bindings
    )
    if actual_pairs != expected_pairs:
        raise ValueError("grandfather mapping pairs are not derived from the bundle")
    report = validate_compiled_network_xml(
        bundle._compiled_network_xml,
        netconvert_version=bundle._netconvert_version,
    )
    expected_movement_sha = report.get("movement_binding_sha256")
    if type(expected_movement_sha) is not str:
        raise ValueError("compiled-network report lacks movement binding SHA")
    expected_movement_sha = _sha256_hex(
        expected_movement_sha,
        name="movement_binding_sha256",
    )
    if mapping.movement_binding_sha256 != expected_movement_sha:
        raise ValueError("grandfather movement binding differs from mapping bundle")
    return ViaTargetMapping(
        mapping.severity,
        mapping.bindings,
        mapping.movement_binding_sha256,
        mapping.compiled_network_sha256,
    )


class V04SixBoundaryCoordinator:
    """Exact-once v0.4 coordinator with a strict 0.5-second tracker bridge."""

    def __init__(
        self,
        authority: CoordinatorAuthority,
        port: CoordinatorPort,
        sink: DurableTraceSink,
        *,
        grandfather_mapping: ViaTargetMapping | None = None,
    ) -> None:
        if type(authority) is not CoordinatorAuthority:
            raise TypeError("authority must be an exact CoordinatorAuthority")
        authority = CoordinatorAuthority(
            authority.mapping_bundle,
            authority.runtime_options,
            authority.contract_sha256,
            authority.prelaunch_traci_trace_record_count,
            authority.prelaunch_traci_trace_head_sha256,
            authority.plan,
            authority.declared_plan_template_sha256,
        )
        _require_coordinator_port(port)
        if authority.plan.pair_member is PairMember.EVENT:
            if type(grandfather_mapping) is not ViaTargetMapping:
                raise TypeError("EVENT coordinator requires exact ViaTargetMapping")
            mapping = _validate_via_target_mapping(authority, grandfather_mapping)
        else:
            if grandfather_mapping is not None:
                raise ValueError(
                    "NO_EVENT coordinator must not receive grandfather mapping"
                )
            mapping = None
        self.authority = authority
        self.port = port
        self.grandfather_mapping = mapping
        self.journal = ExecutionTraceJournal(
            sink,
            genesis_sha256=authority.declared_plan_template_sha256,
        )
        self.transactions = TraciTransactionExecutor(self.journal)
        self._next_boundary_index = 0
        self._executed_boundary_times_ms: tuple[int, ...] = ()
        self._state = CoordinatorState.READY
        self._last_observed_time_ms = 0
        self._step_index = 0
        self._grandfather_tracker: GrandfatherTracker | None = None

    @property
    def state(self) -> CoordinatorState:
        return self._state

    @property
    def expected_boundary_times_ms(self) -> tuple[int, ...]:
        return tuple(
            template.time_ms for template in self.authority.plan.boundary_templates
        )

    @property
    def executed_boundary_times_ms(self) -> tuple[int, ...]:
        return self._executed_boundary_times_ms

    @property
    def next_boundary_time_ms(self) -> int | None:
        if self._next_boundary_index == len(self.expected_boundary_times_ms):
            return None
        return self.expected_boundary_times_ms[self._next_boundary_index]

    @property
    def compatibility(self) -> CoordinatorCompatibilityReport:
        return coordinator_compatibility_report()

    @property
    def grandfather_tracker(self) -> GrandfatherTracker | None:
        return self._grandfather_tracker

    def _boundary_template(self, time_ms: int) -> BoundaryTemplate:
        for template in self.authority.plan.boundary_templates:
            if template.time_ms == time_ms:
                return template
        raise ValueError("time is not a frozen boundary")

    def _failure_operation_ids(self, time_ms: int) -> tuple[str, ...]:
        template = self._boundary_template(time_ms)
        rows = tuple(
            operation
            for operation in template.operations
            if operation.operation_role is OperationRole.LANE_READBACK
        )
        return _lane_readback_operation_ids(self.authority.plan, rows)

    def _failure_authority_time_ms(self, normalized_time_ms: int) -> int:
        normalized = _strict_nonnegative_int(
            normalized_time_ms,
            name="normalized_time_ms",
        )
        target = self.next_boundary_time_ms
        if target is not None:
            return target
        if normalized in self.expected_boundary_times_ms:
            return normalized
        return CAMPAIGN_END_MS

    def _record_failure_trigger(
        self,
        normalized_time_ms: int,
        authority_time_ms: int,
        error: Exception,
    ) -> ExecutionTraceRecord | None:
        if self.journal.indeterminate:
            return None
        try:
            return self.journal.append(
                record_type=TraceRecordType.FAILURE_TRIGGER,
                normalized_time_ms=normalized_time_ms,
                template_operation_id=(
                    self.authority.plan.time_readback_template_operation_id(
                        authority_time_ms
                    )
                ),
                payload={
                    "error_message": str(error),
                    "error_type": type(error).__name__,
                    "further_mutations_allowed": False,
                    "operation_authority_boundary_time_ms": authority_time_ms,
                },
            )
        except TraceDurabilityError:
            self.transactions.mark_indeterminate()
            return None

    def _bind_existing_failure_snapshot(
        self,
        snapshot: DualLaneRawSnapshot,
        trigger: ExecutionTraceRecord | None,
        *,
        authority_time_ms: int,
    ) -> DualLaneRawSnapshot:
        if trigger is None:
            return snapshot
        bound = DualLaneRawSnapshot(
            snapshot.time_ms,
            snapshot.fields,
            None,
            trigger.record_sha256,
        )
        return _persist_lane_snapshot(
            self.transactions,
            bound,
            record_type=TraceRecordType.FAILURE_LANE_SNAPSHOT,
            template_operation_id=self._failure_operation_ids(
                authority_time_ms
            )[0],
        )

    def _fail(
        self,
        time_ms: int,
        error: Exception,
        *,
        existing_snapshot: DualLaneRawSnapshot | None = None,
    ) -> NoReturn:
        normalized_time_ms = _strict_nonnegative_int(
            time_ms,
            name="failure_time_ms",
        )
        authority_time_ms = self._failure_authority_time_ms(
            normalized_time_ms
        )
        trigger = self._record_failure_trigger(
            normalized_time_ms,
            authority_time_ms,
            error,
        )
        self.transactions.mark_indeterminate()
        if existing_snapshot is None:
            snapshot = capture_dual_lane_raw_snapshot(
                self.port,
                self.transactions,
                time_ms=normalized_time_ms,
                operation_ids=self._failure_operation_ids(authority_time_ms),
                failure_mode=True,
                failure_trigger_record_sha256=(
                    None if trigger is None else trigger.record_sha256
                ),
            )
        else:
            snapshot = self._bind_existing_failure_snapshot(
                existing_snapshot,
                trigger,
                authority_time_ms=authority_time_ms,
            )
        self._state = CoordinatorState.INDETERMINATE
        raise CoordinatorIndeterminateError(
            f"coordinator became indeterminate: {type(error).__name__}",
            failure_snapshot=snapshot,
        ) from error

    def _read_exact_boundary_time(self, target_time_ms: int) -> int:
        operation_id = self.authority.plan.time_readback_template_operation_id(
            target_time_ms
        )
        receipt = self.transactions.invoke(
            kind=TraciCallKind.GETTER,
            normalized_time_ms=target_time_ms,
            template_operation_id=operation_id,
            fully_resolved_method="traci.simulation.getTime",
            resolved_arguments={},
            call=self.port.get_time,
        )
        observed_time_ms = exact_milliseconds_from_seconds(receipt.raw_return)
        self._last_observed_time_ms = observed_time_ms
        if observed_time_ms != target_time_ms:
            relation = "early" if observed_time_ms < target_time_ms else "late"
            raise ValueError(f"boundary time readback is {relation}")
        return observed_time_ms

    def _execute_template(
        self,
        template: BoundaryTemplate,
        *,
        observed_time_ms: int,
        onset_ledger_evidence: OnsetLedgerEvidence | None,
    ) -> CoordinatedBoundaryResult:
        plan = self.authority.plan
        plan_sha = self.authority.declared_plan_template_sha256
        if template.time_ms == RECOVERY_END_MS:
            forbidden = tuple(
                operation.method
                for operation in template.operations
                if operation.operation_role is OperationRole.LANE_MUTATION
                and operation.method != "traci.lane.setMaxSpeed"
            )
            if forbidden or any(
                operation.operation_role is OperationRole.UPDATE_BEST_LANES
                for operation in template.operations
            ):
                raise ValueError("3000-second boundary is not speed-only")
        if template.time_ms == CAMPAIGN_END_MS and any(
            operation.operation_role
            in {OperationRole.LANE_MUTATION, OperationRole.UPDATE_BEST_LANES}
            for operation in template.operations
        ):
            raise ValueError("4500-second terminal boundary is not getter-only")
        if plan.pair_member is PairMember.NO_EVENT and any(
            operation.operation_role
            not in {
                OperationRole.LANE_READBACK,
                OperationRole.TERMINAL_LEDGER_SNAPSHOT,
            }
            for operation in template.operations
        ):
            raise ValueError("NO_EVENT template contains a non-getter operation")

        lane_snapshot: DualLaneRawSnapshot | None = None
        active_snapshot: ActivePassengerSnapshot | None = None
        onset_authority: DurableOnsetAuthority | None = None
        terminal_partition: dict[str, object] | None = None
        route_verifications: list[dict[str, object]] = []
        index = 0
        while index < len(template.operations):
            operation = template.operations[index]
            if operation.operation_role is OperationRole.GRANDFATHER_CAPTURE:
                if self.grandfather_mapping is None:
                    raise ValueError("onset has no exact-via mapping authority")
                (
                    onset_authority,
                    active_snapshot,
                    self._grandfather_tracker,
                ) = capture_durable_onset_authority(
                    self.port,
                    self.transactions,
                    self.authority,
                    self.grandfather_mapping,
                    onset_ledger_evidence,
                    time_ms=template.time_ms,
                    template_operation_id=_plan_operation_id(plan, operation),
                )
                index += 1
                continue
            if operation.operation_role is OperationRole.LANE_MUTATION:
                if template.time_ms == EVENT_ONSET_MS and onset_authority is None:
                    raise ValueError(
                        "onset setter lacks a durable grandfather receipt"
                    )
                _apply_static_lane_mutation(
                    self.port,
                    self.transactions,
                    plan,
                    operation,
                )
                index += 1
                continue
            if operation.operation_role is OperationRole.LANE_READBACK:
                readback_rows = template.operations[index : index + 6]
                operation_ids = _lane_readback_operation_ids(
                    plan,
                    readback_rows,
                )
                lane_snapshot = capture_dual_lane_raw_snapshot(
                    self.port,
                    self.transactions,
                    time_ms=template.time_ms,
                    operation_ids=operation_ids,
                    failure_mode=False,
                )
                if not lane_snapshot.complete:
                    raise LaneSnapshotFailure(
                        lane_snapshot,
                        "one or more lane getters failed",
                    )
                try:
                    _verify_snapshot_against_plan(self.authority, lane_snapshot)
                except Exception as exc:
                    self.transactions.mark_indeterminate()
                    raise LaneSnapshotFailure(
                        lane_snapshot,
                        "lane snapshot differs from the plan oracle",
                    ) from exc
                index += 6
                continue
            if operation.operation_role is OperationRole.ACTIVE_PASSENGER_CAPTURE:
                active_snapshot = capture_active_passenger_snapshot(
                    self.port,
                    self.transactions,
                    time_ms=template.time_ms,
                    template_operation_id=_plan_operation_id(plan, operation),
                )
                index += 1
                continue
            if operation.operation_role is OperationRole.ROUTE_BEFORE:
                if active_snapshot is None:
                    raise ValueError(
                        "FOREACH block lacks a durable selector snapshot"
                    )
                block = template.operations[index : index + 3]
                route_verifications.extend(
                    _execute_foreach_vehicle_block(
                        self.port,
                        self.transactions,
                        plan,
                        block,
                        active_snapshot,
                    )
                )
                index += 3
                continue
            if operation.operation_role is OperationRole.TERMINAL_LEDGER_SNAPSHOT:
                receipt = self.transactions.invoke(
                    kind=TraciCallKind.GETTER,
                    normalized_time_ms=template.time_ms,
                    template_operation_id=_plan_operation_id(plan, operation),
                    fully_resolved_method=operation.method,
                    resolved_arguments={},
                    call=self.port.get_terminal_partition_snapshot,
                )
                if type(receipt.raw_return) is not dict:
                    raise TypeError("terminal partition getter must return a dict")
                terminal_partition = receipt.raw_return
                index += 1
                continue
            raise ValueError(
                "unsupported operation role at boundary: "
                f"{operation.operation_role.value}"
            )
        if lane_snapshot is None:
            raise ValueError("boundary did not produce a dual-lane snapshot")
        boundary_receipt = self.journal.append(
            record_type=TraceRecordType.BOUNDARY_RECEIPT,
            normalized_time_ms=template.time_ms,
            template_operation_id=(
                plan.time_readback_template_operation_id(template.time_ms)
            ),
            payload={
                "boundary_time_exact_match": observed_time_ms == template.time_ms,
                "boundary_time_ms": template.time_ms,
                "lane_snapshot_sha256": lane_snapshot.snapshot_sha256,
                "observed_time_ms": observed_time_ms,
                "pair_member": plan.pair_member.value,
                "plan_template_sha256": plan_sha,
                "route_verifications": route_verifications,
                "trace_head_before_receipt": self.journal.head_sha256,
            },
        )
        passenger_ids = (
            () if active_snapshot is None else active_snapshot.passenger_vehicle_ids
        )
        return CoordinatedBoundaryResult(
            template.time_ms,
            lane_snapshot,
            passenger_ids,
            onset_authority,
            terminal_partition,
            boundary_receipt.record_sha256,
            self.journal.record_count,
        )

    def execute_next_boundary(
        self,
        *,
        onset_ledger_evidence: OnsetLedgerEvidence | None = None,
    ) -> CoordinatedBoundaryResult:
        if self._state is CoordinatorState.INDETERMINATE:
            raise RuntimeError("coordinator is indeterminate")
        if self._state is CoordinatorState.COMPLETE:
            raise RuntimeError("coordinator is complete")
        target = self.next_boundary_time_ms
        if target is None:
            raise AssertionError("READY coordinator must have a next boundary")
        onset_requires_ledger = (
            self.authority.plan.pair_member is PairMember.EVENT
            and target == EVENT_ONSET_MS
        )
        if onset_requires_ledger and type(onset_ledger_evidence) is not (
            OnsetLedgerEvidence
        ):
            raise TypeError(
                "EVENT onset requires exact OnsetLedgerEvidence before TraCI"
            )
        if not onset_requires_ledger and onset_ledger_evidence is not None:
            raise TypeError(
                "OnsetLedgerEvidence is accepted only at the EVENT onset"
            )

        template = self.authority.plan.boundary_templates[
            self._next_boundary_index
        ]
        try:
            observed_time_ms = self._read_exact_boundary_time(target)
            if (
                self.authority.plan.pair_member is PairMember.EVENT
                and target == IMPAIRMENT_END_MS
                and (
                    self._grandfather_tracker is None
                    or self._grandfather_tracker.last_time_ms
                    != IMPAIRMENT_END_MS
                )
            ):
                raise ValueError(
                    "grandfather tracker must be updated every 0.5 seconds "
                    "through the recovery boundary"
                )
            result = self._execute_template(
                template,
                observed_time_ms=observed_time_ms,
                onset_ledger_evidence=onset_ledger_evidence,
            )
        except CoordinatorIndeterminateError:
            raise
        except LaneSnapshotFailure as exc:
            self._fail(
                self._last_observed_time_ms,
                exc,
                existing_snapshot=exc.snapshot,
            )
        except Exception as exc:
            self._fail(self._last_observed_time_ms, exc)
        self._executed_boundary_times_ms += (target,)
        self._next_boundary_index += 1
        if self._next_boundary_index == len(self.expected_boundary_times_ms):
            self._state = CoordinatorState.COMPLETE
        return result

    def _runtime_step_operation_id(self, phase: str) -> str:
        phase_id = _identifier(phase, name="runtime_step_phase")
        return _identifier(
            (
                f"T2_{self.authority.plan.arm_id}_"
                f"{self.authority.plan.severity_id}_"
                f"RUNTIME_STEP{self._step_index:09d}_{phase_id}"
            ),
            name="template_operation_id",
        )

    def _advance_grandfather_bridge(
        self,
        time_ms: int,
        evidence: GrandfatherStepLedgerEvidence,
    ) -> None:
        tracker = self._grandfather_tracker
        if tracker is None:
            raise ValueError("grandfather bridge has no onset tracker")
        active = capture_active_passenger_snapshot(
            self.port,
            self.transactions,
            time_ms=time_ms,
            template_operation_id=self._runtime_step_operation_id("GF_SELECTOR"),
        )
        type_by_vehicle = dict(active.vehicle_id_to_type_id)
        class_by_type = dict(active.type_id_to_vehicle_class)
        positions = []
        for vehicle_id in active.ordered_vehicle_ids:
            receipt = self.transactions.invoke(
                kind=TraciCallKind.GETTER,
                normalized_time_ms=time_ms,
                template_operation_id=self._runtime_step_operation_id("GF_LANE"),
                fully_resolved_method="traci.vehicle.getLaneID",
                resolved_arguments={"vehicle_id": vehicle_id},
                call=lambda vehicle_id=vehicle_id: (
                    self.port.get_vehicle_lane_id(vehicle_id)
                ),
            )
            lane_id = _identifier(receipt.raw_return, name="vehicle lane id")
            positions.append(
                RoadPosition(
                    vehicle_id,
                    class_by_type[type_by_vehicle[vehicle_id]],
                    lane_id,
                )
            )
        observation = StepObservation(
            time_ms,
            tuple(positions),
            evidence.ledger_active_ids,
            evidence.ledger_teleport_buffer_ids,
            evidence.arrived_ids,
            evidence.removed_ids,
            evidence.teleport_started_ids,
            evidence.teleport_ended_ids,
        )
        observation_record = self.journal.append(
            record_type=TraceRecordType.SELECTOR_SNAPSHOT,
            normalized_time_ms=time_ms,
            template_operation_id=self._runtime_step_operation_id(
                "GF_OBSERVATION"
            ),
            payload={
                "grandfather_step_observation": observation.canonical_payload,
                "grandfather_step_observation_sha256": observation.sha256,
                "independent_ledger_evidence": evidence.payload,
                "independent_ledger_receipt": evidence.durable_receipt.payload,
            },
        )
        derivation = tracker.derive(
            observation,
            GrandfatherFlushReceipt(
                observation_record.trace_sequence,
                observation.sha256,
                True,
            ),
        )
        transition_record = self.journal.append(
            record_type=TraceRecordType.SELECTOR_SNAPSHOT,
            normalized_time_ms=time_ms,
            template_operation_id=self._runtime_step_operation_id(
                "GF_TRANSITION"
            ),
            payload={
                "grandfather_step_transition": derivation.trace_payload,
                "grandfather_step_transition_sha256": derivation.trace_sha256,
            },
        )
        self._grandfather_tracker = derivation.commit(
            GrandfatherFlushReceipt(
                transition_record.trace_sequence,
                derivation.trace_sha256,
                True,
            )
        )

    def simulation_step(
        self,
        *,
        grandfather_ledger_evidence: GrandfatherStepLedgerEvidence | None = None,
    ) -> None:
        if self._state is not CoordinatorState.READY:
            raise RuntimeError("simulationStep is forbidden in the current state")
        target = self.next_boundary_time_ms
        if target is None:
            raise RuntimeError("simulationStep is forbidden after terminal audit")
        tracker_active = (
            self._grandfather_tracker is not None
            and self._grandfather_tracker.last_time_ms < IMPAIRMENT_END_MS
        )
        if tracker_active and type(grandfather_ledger_evidence) is not (
            GrandfatherStepLedgerEvidence
        ):
            raise TypeError(
                "active grandfather bridge requires exact "
                "GrandfatherStepLedgerEvidence"
            )
        if not tracker_active and grandfather_ledger_evidence is not None:
            raise TypeError(
                "GrandfatherStepLedgerEvidence is accepted only while active"
            )
        if (
            tracker_active
            and grandfather_ledger_evidence.time_ms
            != self._last_observed_time_ms + 500
        ):
            raise ValueError(
                "grandfather ledger evidence does not bind the next 0.5-second step"
            )
        try:
            current_time_ms = self._last_observed_time_ms
            pre_receipt = self.transactions.invoke(
                kind=TraciCallKind.GETTER,
                normalized_time_ms=current_time_ms,
                template_operation_id=self._runtime_step_operation_id("PRE_TIME"),
                fully_resolved_method="traci.simulation.getTime",
                resolved_arguments={},
                call=self.port.get_time,
            )
            observed_pre_ms = exact_milliseconds_from_seconds(
                pre_receipt.raw_return
            )
            self._last_observed_time_ms = observed_pre_ms
            if observed_pre_ms != current_time_ms:
                raise ValueError("pre-step time differs from the current boundary")
            if observed_pre_ms >= target:
                raise ValueError(
                    "boundary must execute before simulationStep at or past its time"
                )
            self.transactions.invoke(
                kind=TraciCallKind.SIMULATION_STEP,
                normalized_time_ms=observed_pre_ms,
                template_operation_id=self._runtime_step_operation_id(
                    "SIMULATION_STEP"
                ),
                fully_resolved_method="traci.simulationStep",
                resolved_arguments={},
                call=self.port.simulation_step,
            )
            expected_post_ms = observed_pre_ms + 500
            post_receipt = self.transactions.invoke(
                kind=TraciCallKind.GETTER,
                normalized_time_ms=expected_post_ms,
                template_operation_id=self._runtime_step_operation_id("POST_TIME"),
                fully_resolved_method="traci.simulation.getTime",
                resolved_arguments={},
                call=self.port.get_time,
            )
            observed_post_ms = exact_milliseconds_from_seconds(
                post_receipt.raw_return
            )
            self._last_observed_time_ms = observed_post_ms
            if observed_post_ms != expected_post_ms:
                raise ValueError("simulationStep did not advance exactly 500 ms")
            if observed_post_ms > target:
                raise ValueError("simulationStep crossed the next frozen boundary")
            if tracker_active:
                assert type(grandfather_ledger_evidence) is (
                    GrandfatherStepLedgerEvidence
                )
                self._advance_grandfather_bridge(
                    observed_post_ms,
                    grandfather_ledger_evidence,
                )
            self._step_index += 1
        except CoordinatorIndeterminateError:
            raise
        except Exception as exc:
            self._fail(self._last_observed_time_ms, exc)
