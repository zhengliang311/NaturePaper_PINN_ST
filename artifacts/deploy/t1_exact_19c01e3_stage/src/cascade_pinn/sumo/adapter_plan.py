"""Immutable pre-step template for the T2 SUMO lane-event adapter.

The template contains no TraCI observations and no concrete vehicle IDs.  It
expands every fixed lane call and represents runtime-dependent vehicle work by
frozen selector and foreach templates only.  This module does not import TraCI
and cannot advance simulation time.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum

from .event_schedule import (
    ADAPTER_ID,
    CAMPAIGN_END_MS,
    EVENT_LANES,
    EVENT_ONSET_MS,
    IMPAIRMENT_END_MS,
    RECOVERY_E50_MS,
    RECOVERY_E75_MS,
    RECOVERY_END_MS,
    TRANSITION_BOUNDARIES_MS,
    BaselineLaneState,
    BaselineSnapshot,
    ExpectedLaneState,
    MutationKind,
    PairMember,
    Severity,
    _exact_enum,
    _sha256_hex,
    affected_lanes,
    boundary_plan,
    expected_lane_states,
    ieee754_binary64_hex,
)
from .mapping_bundle import MappingBaselineBundle
from .model import _identifier, _strict_nonnegative_int
from .runtime_options import ValidatedRuntimeOptionEvidence


PLAN_TEMPLATE_SCHEMA_VERSION = "2.0.0"
EXECUTION_TRACE_SCHEMA_VERSION = "1.0.0"
SELECTOR_RULE_SCHEMA_VERSION = "2.0.0"
EXPECTED_STATE_SCHEMA_VERSION = "1.0.0"
ADAPTER_NAME = "TRACI_PERMISSION_SPEED_EXPOSURE"
ADAPTER_VERSION = "1.0.0"
GRANDFATHER_SELECTOR_ID = "GRANDFATHER_ONSET_RUNTIME_SNAPSHOT"
ACTIVE_PASSENGER_SELECTOR_ID = "FOREACH_ACTIVE_PASSENGER_SORTED"
OBSERVATION_TIMES_MS = (*TRANSITION_BOUNDARIES_MS, CAMPAIGN_END_MS)


class BoundaryRole(str, Enum):
    TRANSITION = "TRANSITION"
    TERMINAL_AUDIT = "TERMINAL_AUDIT"


class TargetKind(str, Enum):
    EXACT_LANE = "EXACT_LANE"
    SELECTOR_CAPTURE = "SELECTOR_CAPTURE"
    FOREACH_SELECTOR_RESULT = "FOREACH_SELECTOR_RESULT"
    READ_ONLY_LEDGER_SNAPSHOT = "READ_ONLY_LEDGER_SNAPSHOT"


class OperationRole(str, Enum):
    GRANDFATHER_CAPTURE = "GRANDFATHER_CAPTURE"
    LANE_MUTATION = "LANE_MUTATION"
    LANE_READBACK = "LANE_READBACK"
    ACTIVE_PASSENGER_CAPTURE = "ACTIVE_PASSENGER_CAPTURE"
    ROUTE_BEFORE = "ROUTE_BEFORE"
    UPDATE_BEST_LANES = "UPDATE_BEST_LANES"
    ROUTE_AFTER = "ROUTE_AFTER"
    TERMINAL_LEDGER_SNAPSHOT = "TERMINAL_LEDGER_SNAPSHOT"


_FORBIDDEN_STATIC_KEYS = {
    "call_status",
    "concrete_vehicle_id",
    "error",
    "error_type",
    "exception",
    "observed_value",
    "outcome",
    "outcome_value",
    "selected_vehicle_ids",
    "status",
    "vehicle_id",
}


def _canonical_json_bytes(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("ascii")


def _canonical_json_text(payload: dict[str, object]) -> str:
    return json.dumps(
        payload,
        allow_nan=False,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )


def _assert_no_dynamic_keys(value: object) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if type(key) is not str:
                raise TypeError("canonical JSON object keys must be exact strings")
            dynamic_prefix = key.startswith(("error_", "observed_", "outcome_"))
            concrete_vehicle_key = key.endswith("_vehicle_id")
            if key in _FORBIDDEN_STATIC_KEYS or dynamic_prefix or concrete_vehicle_key:
                raise ValueError(f"dynamic field is forbidden from static plan: {key}")
            _assert_no_dynamic_keys(child)
    elif isinstance(value, list):
        for child in value:
            _assert_no_dynamic_keys(child)


def _canonical_object_text(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact str")
    try:
        decoded = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError(f"{name} must be canonical JSON") from error
    if type(decoded) is not dict or _canonical_json_text(decoded) != value:
        raise ValueError(f"{name} must be a canonical JSON object")
    _assert_no_dynamic_keys(decoded)
    return value


def _identifier_sequence(
    values: object,
    *,
    name: str,
    allow_empty: bool,
    sorted_required: bool = False,
) -> tuple[str, ...]:
    if type(values) is not tuple:
        raise TypeError(f"{name} must be an exact tuple")
    result = tuple(_identifier(value, name=f"{name} item") for value in values)
    if not allow_empty and not result:
        raise ValueError(f"{name} must not be empty")
    if len(set(result)) != len(result):
        raise ValueError(f"{name} must not contain duplicates")
    if sorted_required and result != tuple(sorted(result)):
        raise ValueError(f"{name} must use canonical sorted order")
    return result


def _digest(payload: object) -> str:
    return hashlib.sha256(_canonical_json_bytes(payload)).hexdigest()


@dataclass(frozen=True, slots=True, order=True)
class VehicleSelectorRule:
    selector_id: str
    boundary_times_ms: tuple[int, ...]
    evaluation_timing: str
    source_methods: tuple[str, ...]
    predicate: str
    result_order: str
    affected_lane_ids: tuple[str, ...]
    mapping_sha256: str | None
    foreach_execution: str

    def __post_init__(self) -> None:
        selector_id = _identifier(self.selector_id, name="selector_id")
        times = self.boundary_times_ms
        if type(times) is not tuple:
            raise TypeError("boundary_times_ms must be an exact tuple")
        normalized_times = tuple(
            _strict_nonnegative_int(value, name="boundary time") for value in times
        )
        if not normalized_times or normalized_times != tuple(sorted(normalized_times)):
            raise ValueError("boundary_times_ms must be nonempty and sorted")
        if len(set(normalized_times)) != len(normalized_times):
            raise ValueError("boundary_times_ms must not contain duplicates")
        if any(value not in TRANSITION_BOUNDARIES_MS for value in normalized_times):
            raise ValueError("selector boundary is not a frozen transition boundary")
        evaluation = _identifier(self.evaluation_timing, name="evaluation_timing")
        sources = _identifier_sequence(
            self.source_methods,
            name="source_methods",
            allow_empty=False,
        )
        predicate = _identifier(self.predicate, name="predicate")
        result_order = _identifier(self.result_order, name="result_order")
        lanes = _identifier_sequence(
            self.affected_lane_ids,
            name="affected_lane_ids",
            allow_empty=True,
            sorted_required=True,
        )
        if any(lane_id not in EVENT_LANES for lane_id in lanes):
            raise ValueError("affected_lane_ids must be event lanes")
        mapping_hash = self.mapping_sha256
        if mapping_hash is not None:
            mapping_hash = _sha256_hex(mapping_hash, name="mapping_sha256")
        foreach = _identifier(self.foreach_execution, name="foreach_execution")
        object.__setattr__(self, "selector_id", selector_id)
        object.__setattr__(self, "boundary_times_ms", normalized_times)
        object.__setattr__(self, "evaluation_timing", evaluation)
        object.__setattr__(self, "source_methods", sources)
        object.__setattr__(self, "predicate", predicate)
        object.__setattr__(self, "result_order", result_order)
        object.__setattr__(self, "affected_lane_ids", lanes)
        object.__setattr__(self, "mapping_sha256", mapping_hash)
        object.__setattr__(self, "foreach_execution", foreach)

    def payload(self) -> dict[str, object]:
        runtime_instances = (
            [
                _active_selector_instance_id(time_ms)
                for time_ms in self.boundary_times_ms
            ]
            if self.selector_id == ACTIVE_PASSENGER_SELECTOR_ID
            else [self.selector_id]
        )
        return {
            "affected_lane_ids": list(self.affected_lane_ids),
            "boundary_times_seconds": [
                time_ms // 1000 for time_ms in self.boundary_times_ms
            ],
            "evaluation_timing": self.evaluation_timing,
            "foreach_execution": self.foreach_execution,
            "mapping_bundle_sha256": self.mapping_sha256,
            "membership_materialization": "execution_trace_only",
            "ordered_source_call_templates": list(self.source_methods),
            "predicate": self.predicate,
            "result_order": self.result_order,
            "runtime_instance_ids": runtime_instances,
            "selector_id": self.selector_id,
        }


@dataclass(frozen=True, slots=True, order=True)
class OperationTemplate:
    boundary_time_ms: int
    operation_index: int
    operation_role: OperationRole
    method: str
    target_kind: TargetKind
    lane_id: str | None
    vehicle_selector_id: str | None
    canonical_argument_json: str
    expected_value_json: str

    def __post_init__(self) -> None:
        time_ms = _strict_nonnegative_int(
            self.boundary_time_ms,
            name="boundary_time_ms",
        )
        if time_ms not in OBSERVATION_TIMES_MS:
            raise ValueError("boundary_time_ms is not one of the six frozen times")
        index = _strict_nonnegative_int(self.operation_index, name="operation_index")
        _exact_enum(self.operation_role, OperationRole, name="operation_role")
        method = _identifier(self.method, name="method")
        _exact_enum(self.target_kind, TargetKind, name="target_kind")
        lane_id = self.lane_id
        selector_id = self.vehicle_selector_id
        if self.target_kind is TargetKind.EXACT_LANE:
            lane_id = _identifier(lane_id, name="lane_id")
            if lane_id not in EVENT_LANES or selector_id is not None:
                raise ValueError("exact-lane target requires one event lane only")
        elif self.target_kind in {
            TargetKind.SELECTOR_CAPTURE,
            TargetKind.FOREACH_SELECTOR_RESULT,
        }:
            if lane_id is not None:
                raise ValueError("selector target must not carry lane_id")
            selector_id = _identifier(selector_id, name="vehicle_selector_id")
        elif lane_id is not None or selector_id is not None:
            raise ValueError("ledger target must not carry lane or selector ids")
        arguments = _canonical_object_text(
            self.canonical_argument_json,
            name="canonical_argument_json",
        )
        expected = _canonical_object_text(
            self.expected_value_json,
            name="expected_value_json",
        )
        object.__setattr__(self, "boundary_time_ms", time_ms)
        object.__setattr__(self, "operation_index", index)
        object.__setattr__(self, "method", method)
        object.__setattr__(self, "lane_id", lane_id)
        object.__setattr__(self, "vehicle_selector_id", selector_id)
        object.__setattr__(self, "canonical_argument_json", arguments)
        object.__setattr__(self, "expected_value_json", expected)

    def payload(self) -> dict[str, object]:
        return {
            "boundary_time_ms": self.boundary_time_ms,
            "canonical_argument": json.loads(self.canonical_argument_json),
            "expected_value": json.loads(self.expected_value_json),
            "lane_id": self.lane_id,
            "method": self.method,
            "operation_index": self.operation_index,
            "operation_role": self.operation_role.value,
            "target_kind": self.target_kind.value,
            "vehicle_selector_id": self.vehicle_selector_id,
        }


@dataclass(frozen=True, slots=True, order=True)
class BoundaryTemplate:
    time_ms: int
    boundary_role: BoundaryRole
    operations: tuple[OperationTemplate, ...]

    def __post_init__(self) -> None:
        time_ms = _strict_nonnegative_int(self.time_ms, name="time_ms")
        _exact_enum(self.boundary_role, BoundaryRole, name="boundary_role")
        expected_role = (
            BoundaryRole.TERMINAL_AUDIT
            if time_ms == CAMPAIGN_END_MS
            else BoundaryRole.TRANSITION
        )
        if time_ms not in OBSERVATION_TIMES_MS or self.boundary_role is not expected_role:
            raise ValueError("boundary role or time is outside the frozen schedule")
        if type(self.operations) is not tuple:
            raise TypeError("operations must be an exact tuple")
        if any(type(item) is not OperationTemplate for item in self.operations):
            raise TypeError("operations must contain exact OperationTemplate values")
        operations = tuple(
            OperationTemplate(
                item.boundary_time_ms,
                item.operation_index,
                item.operation_role,
                item.method,
                item.target_kind,
                item.lane_id,
                item.vehicle_selector_id,
                item.canonical_argument_json,
                item.expected_value_json,
            )
            for item in self.operations
        )
        if not operations:
            raise ValueError("boundary template must not be empty")
        if any(item.boundary_time_ms != time_ms for item in operations):
            raise ValueError("operation boundary time does not match its template")
        if tuple(item.operation_index for item in operations) != tuple(
            range(len(operations))
        ):
            raise ValueError("operation indexes must be consecutive from zero")
        identities = tuple(
            (
                item.operation_role,
                item.method,
                item.target_kind,
                item.lane_id,
                item.vehicle_selector_id,
            )
            for item in operations
        )
        if len(set(identities)) != len(identities):
            raise ValueError("boundary template contains duplicate operations")
        object.__setattr__(self, "time_ms", time_ms)
        object.__setattr__(self, "operations", operations)

    def payload(self) -> dict[str, object]:
        return {
            "boundary_role": self.boundary_role.value,
            "operations": [operation.payload() for operation in self.operations],
            "time_ms": self.time_ms,
        }


def _lane_state_payload(state: ExpectedLaneState) -> dict[str, object]:
    return {
        "allowed_classes": (
            None
            if state.expected_allowed_classes is None
            else list(state.expected_allowed_classes)
        ),
        "disallowed_classes": list(state.expected_disallowed_classes),
        "lane_id": state.lane_id,
        "max_speed_ieee754_binary64_hex": state.expected_max_speed_ieee754_hex,
        "permission_role": state.permission_role.value,
        "speed_multiplier": [
            state.speed_multiplier_numerator,
            state.speed_multiplier_denominator,
        ],
    }


def _expected_states_payload(
    baseline: BaselineSnapshot,
    pair_member: PairMember,
    severity: Severity,
) -> dict[str, object]:
    rows = []
    for time_ms in OBSERVATION_TIMES_MS:
        states = expected_lane_states(
            baseline,
            pair_member=pair_member,
            severity=severity,
            time_ms=time_ms,
        )
        rows.append(
            {
                "lane_states": [_lane_state_payload(state) for state in states],
                "time_ms": time_ms,
            }
        )
    return {
        "observations": rows,
        "pair_member": pair_member.value,
        "schema_version": EXPECTED_STATE_SCHEMA_VERSION,
        "severity": severity.value,
    }


def _active_selector_instance_id(time_ms: int) -> str:
    if time_ms not in (EVENT_ONSET_MS, IMPAIRMENT_END_MS):
        raise ValueError("active selector has no frozen boundary instance")
    return f"{ACTIVE_PASSENGER_SELECTOR_ID}_AT_{time_ms // 1000}"


def _derive_selector_rules(
    mapping_sha256: str,
    pair_member: PairMember,
    severity: Severity,
) -> tuple[VehicleSelectorRule, ...]:
    if pair_member is PairMember.NO_EVENT:
        return ()
    lanes = affected_lanes(severity)
    return (
        VehicleSelectorRule(
            GRANDFATHER_SELECTOR_ID,
            (EVENT_ONSET_MS,),
            "before_lane_mutations",
            (
                "traci.vehicle.getIDList",
                "FOREACH_active_vehicle:traci.vehicle.getTypeID",
                "FOREACH_sorted_unique_typeID:traci.vehicletype.getVehicleClass",
                "FOREACH_active_vehicle:traci.vehicle.getLaneID",
            ),
            "exact_passenger_type_on_affected_or_exact_mapped_via_lane",
            "sorted_unique_vehicle_id",
            lanes,
            mapping_sha256,
            "capture_once_no_foreach_mutation",
        ),
        VehicleSelectorRule(
            ACTIVE_PASSENGER_SELECTOR_ID,
            (EVENT_ONSET_MS, IMPAIRMENT_END_MS),
            "after_lane_readback_before_vehicle_updates",
            (
                "traci.vehicle.getIDList",
                "FOREACH_active_vehicle:traci.vehicle.getTypeID",
                "FOREACH_sorted_unique_typeID:traci.vehicletype.getVehicleClass",
            ),
            "resolved_vehicle_type_class_exactly_equals_passenger",
            "sorted_unique_vehicle_id",
            (),
            None,
            "for_each_id_apply_contiguous_templates_in_order",
        ),
    )


def _operation(
    operations: list[OperationTemplate],
    time_ms: int,
    role: OperationRole,
    method: str,
    target: TargetKind,
    *,
    lane_id: str | None = None,
    selector_id: str | None = None,
    argument: dict[str, object] | None = None,
    expected: dict[str, object] | None = None,
) -> None:
    operations.append(
        OperationTemplate(
            time_ms,
            len(operations),
            role,
            method,
            target,
            lane_id,
            selector_id,
            _canonical_json_text({} if argument is None else argument),
            _canonical_json_text({} if expected is None else expected),
        )
    )


def _append_mutations(
    operations: list[OperationTemplate],
    time_ms: int,
    mutations: tuple[object, ...],
) -> None:
    method_by_kind = {
        MutationKind.SET_DISALLOWED: "traci.lane.setDisallowed",
        MutationKind.SET_ALLOWED: "traci.lane.setAllowed",
        MutationKind.SET_MAX_SPEED: "traci.lane.setMaxSpeed",
    }
    for mutation in mutations:
        if mutation.kind is MutationKind.SET_MAX_SPEED:
            argument = {
                "speed_ieee754_binary64_hex": ieee754_binary64_hex(
                    mutation.speed_argument_mps
                )
            }
        else:
            argument = {"classes": list(mutation.class_argument)}
        _operation(
            operations,
            time_ms,
            OperationRole.LANE_MUTATION,
            method_by_kind[mutation.kind],
            TargetKind.EXACT_LANE,
            lane_id=mutation.lane_id,
            argument=argument,
        )


def _append_lane_getters(
    operations: list[OperationTemplate],
    baseline: BaselineSnapshot,
    pair_member: PairMember,
    severity: Severity,
    time_ms: int,
) -> None:
    states = {
        state.lane_id: state
        for state in expected_lane_states(
            baseline,
            pair_member=pair_member,
            severity=severity,
            time_ms=time_ms,
        )
    }
    for lane_id in EVENT_LANES:
        state = states[lane_id]
        allowed = state.expected_allowed_classes
        _operation(
            operations,
            time_ms,
            OperationRole.LANE_READBACK,
            "traci.lane.getAllowed",
            TargetKind.EXACT_LANE,
            lane_id=lane_id,
            expected={
                "classes": None if allowed is None else list(allowed),
                "match": "effective_permission" if allowed is None else "exact",
            },
        )
        _operation(
            operations,
            time_ms,
            OperationRole.LANE_READBACK,
            "traci.lane.getDisallowed",
            TargetKind.EXACT_LANE,
            lane_id=lane_id,
            expected={"classes": list(state.expected_disallowed_classes)},
        )
        _operation(
            operations,
            time_ms,
            OperationRole.LANE_READBACK,
            "traci.lane.getMaxSpeed",
            TargetKind.EXACT_LANE,
            lane_id=lane_id,
            expected={
                "speed_ieee754_binary64_hex": (
                    state.expected_max_speed_ieee754_hex
                )
            },
        )


def _append_selector(
    operations: list[OperationTemplate],
    time_ms: int,
    role: OperationRole,
    selector_id: str,
) -> None:
    _operation(
        operations,
        time_ms,
        role,
        "adapter.selector.capture",
        TargetKind.SELECTOR_CAPTURE,
        selector_id=selector_id,
        argument={"selector_id": selector_id},
    )


def _append_vehicle_foreach(
    operations: list[OperationTemplate],
    time_ms: int,
) -> None:
    selector_id = _active_selector_instance_id(time_ms)
    common = {
        "selector_id": selector_id,
        "iteration": "sorted_selector_member",
    }
    _operation(
        operations,
        time_ms,
        OperationRole.ROUTE_BEFORE,
        "traci.vehicle.getRoute",
        TargetKind.FOREACH_SELECTOR_RESULT,
        selector_id=selector_id,
        argument=common,
        expected={"capture_role": "route_before"},
    )
    _operation(
        operations,
        time_ms,
        OperationRole.UPDATE_BEST_LANES,
        "traci.vehicle.updateBestLanes",
        TargetKind.FOREACH_SELECTOR_RESULT,
        selector_id=selector_id,
        argument=common,
    )
    _operation(
        operations,
        time_ms,
        OperationRole.ROUTE_AFTER,
        "traci.vehicle.getRoute",
        TargetKind.FOREACH_SELECTOR_RESULT,
        selector_id=selector_id,
        argument=common,
        expected={"relation": "exactly_equal_to_route_before"},
    )


def _derive_boundary_templates(
    baseline: BaselineSnapshot,
    contract_sha256: str,
    pair_member: PairMember,
    severity: Severity,
) -> tuple[BoundaryTemplate, ...]:
    result = []
    for time_ms in TRANSITION_BOUNDARIES_MS:
        operations: list[OperationTemplate] = []
        plan = boundary_plan(
            baseline,
            contract_sha256=contract_sha256,
            pair_member=pair_member,
            severity=severity,
            time_ms=time_ms,
        )
        if pair_member is PairMember.EVENT and time_ms == EVENT_ONSET_MS:
            _append_selector(
                operations,
                time_ms,
                OperationRole.GRANDFATHER_CAPTURE,
                GRANDFATHER_SELECTOR_ID,
            )
        _append_mutations(operations, time_ms, plan.mutations)
        _append_lane_getters(operations, baseline, pair_member, severity, time_ms)
        if pair_member is PairMember.EVENT and plan.requires_update_best_lanes:
            if time_ms != EVENT_ONSET_MS:
                _append_selector(
                    operations,
                    time_ms,
                    OperationRole.ACTIVE_PASSENGER_CAPTURE,
                    _active_selector_instance_id(time_ms),
                )
            _append_vehicle_foreach(operations, time_ms)
        result.append(
            BoundaryTemplate(time_ms, BoundaryRole.TRANSITION, tuple(operations))
        )

    terminal_operations: list[OperationTemplate] = []
    _append_lane_getters(
        terminal_operations,
        baseline,
        pair_member,
        severity,
        CAMPAIGN_END_MS,
    )
    _operation(
        terminal_operations,
        CAMPAIGN_END_MS,
        OperationRole.TERMINAL_LEDGER_SNAPSHOT,
        "adapter.ledger.getTerminalPartitionSnapshot",
        TargetKind.READ_ONLY_LEDGER_SNAPSHOT,
        expected={
            "disjoint_partition_required": True,
            "required_zero_counts": [
                "pending",
                "removed",
                "on_network_active",
                "teleport_buffer",
                "registered",
            ],
        },
    )
    result.append(
        BoundaryTemplate(
            CAMPAIGN_END_MS,
            BoundaryRole.TERMINAL_AUDIT,
            tuple(terminal_operations),
        )
    )
    return tuple(result)


def _strict_positive_int(value: object, *, name: str) -> int:
    result = _strict_nonnegative_int(value, name=name)
    if result == 0:
        raise ValueError(f"{name} must be strictly positive")
    return result


def _arm_id(pair_member: PairMember) -> str:
    return "EVENT" if pair_member is PairMember.EVENT else "NO_EVENT"


def _baseline_from_bundle(bundle: MappingBaselineBundle) -> BaselineSnapshot:
    return BaselineSnapshot(
        tuple(
            BaselineLaneState(
                row.lane_id,
                row.allowed_classes,
                row.disallowed_classes,
                row.max_speed_mps,
            )
            for row in bundle.event_lane_baseline_records
        )
    )


def _clone_bundle(value: MappingBaselineBundle) -> MappingBaselineBundle:
    if type(value) is not MappingBaselineBundle:
        raise TypeError("mapping_bundle must be an exact MappingBaselineBundle")
    return MappingBaselineBundle(
        value._compiled_network_xml,
        value._netconvert_version,
        value.event_lane_baseline_records,
    )


def _clone_runtime_options(
    value: ValidatedRuntimeOptionEvidence,
) -> ValidatedRuntimeOptionEvidence:
    if type(value) is not ValidatedRuntimeOptionEvidence:
        raise TypeError(
            "runtime_option_evidence must be exact "
            "ValidatedRuntimeOptionEvidence"
        )
    return ValidatedRuntimeOptionEvidence(
        value.evidence,
        value.durable_receipt,
    )


def _assert_baseline_matches_bundle(
    baseline: BaselineSnapshot,
    bundle: MappingBaselineBundle,
) -> None:
    expected = _baseline_from_bundle(bundle)
    for observed, authority in zip(
        baseline.lanes,
        expected.lanes,
        strict=True,
    ):
        if (
            observed.lane_id != authority.lane_id
            or observed.allowed_classes != authority.allowed_classes
            or observed.disallowed_classes != authority.disallowed_classes
            or observed.max_speed_ieee754_hex
            != authority.max_speed_ieee754_hex
        ):
            raise ValueError(
                "BaselineSnapshot does not exactly match mapping bundle"
            )


def _static_operation_id(
    arm_id: str,
    severity_id: str,
    time_ms: int,
    operation_index: int,
) -> str:
    return _identifier(
        (
            f"T2_{arm_id}_{severity_id}_T{time_ms // 1000}_"
            f"OP{operation_index:03d}"
        ),
        name="template_operation_id",
    )


def _operation_kind(operation: OperationTemplate) -> str:
    if operation.operation_role is OperationRole.LANE_MUTATION:
        return "LANE_SETTER"
    if operation.operation_role is OperationRole.LANE_READBACK:
        return "LANE_GETTER"
    if operation.target_kind is TargetKind.SELECTOR_CAPTURE:
        return "FOREACH_RUNTIME_SELECTOR_CAPTURE_TEMPLATE"
    if operation.operation_role is OperationRole.UPDATE_BEST_LANES:
        return "FOREACH_VEHICLE_UPDATE_TEMPLATE"
    if operation.target_kind is TargetKind.FOREACH_SELECTOR_RESULT:
        return "FOREACH_VEHICLE_GETTER_TEMPLATE"
    return "TERMINAL_READ_ONLY_GETTER"


def _argument_source(operation: OperationTemplate) -> str:
    if operation.operation_role is OperationRole.LANE_MUTATION:
        if operation.method == "traci.lane.setDisallowed":
            return "baseline_disallowed_union_passenger"
        if operation.method == "traci.lane.setAllowed":
            return "exact_baseline_allowed_classes"
        return "frozen_severity_baseline_speed_multiplier"
    if operation.operation_role is OperationRole.LANE_READBACK:
        return "fixed_lane_id"
    if operation.target_kind in {
        TargetKind.SELECTOR_CAPTURE,
        TargetKind.FOREACH_SELECTOR_RESULT,
    }:
        return "runtime_selector_declaration"
    return "none"


def _expected_source(operation: OperationTemplate) -> str:
    if operation.operation_role is OperationRole.LANE_READBACK:
        return "expected_lane_states_sha256"
    if operation.operation_role is OperationRole.ROUTE_AFTER:
        return "route_before_exact_equality"
    if operation.operation_role is OperationRole.TERMINAL_LEDGER_SNAPSHOT:
        return "terminal_integer_partition_contract"
    if operation.target_kind is TargetKind.SELECTOR_CAPTURE:
        return "execution_trace_selector_snapshot"
    return "none"


def _static_rows(
    templates: tuple[BoundaryTemplate, ...],
    arm_id: str,
    severity_id: str,
) -> tuple[dict[str, object], ...]:
    rows = []
    for boundary in templates:
        rows.append(
            {
                "argument_source": "none",
                "arm_scope": arm_id,
                "boundary_time_seconds": boundary.time_ms // 1000,
                "expected_readback_source": "frozen_boundary_time_seconds",
                "operation_index": 0,
                "operation_kind": "EXACT_TIME_GETTER",
                "template_operation_id": _static_operation_id(
                    arm_id,
                    severity_id,
                    boundary.time_ms,
                    0,
                ),
                "traci_method": "traci.simulation.getTime",
            }
        )
        for operation in boundary.operations:
            row = {
                "argument_source": _argument_source(operation),
                "arm_scope": arm_id,
                "boundary_time_seconds": boundary.time_ms // 1000,
                "expected_readback_source": _expected_source(operation),
                "operation_index": operation.operation_index + 1,
                "operation_kind": _operation_kind(operation),
                "template_operation_id": _static_operation_id(
                    arm_id,
                    severity_id,
                    boundary.time_ms,
                    operation.operation_index + 1,
                ),
                "traci_method": operation.method,
            }
            if operation.target_kind is TargetKind.EXACT_LANE:
                row["lane_id"] = operation.lane_id
            elif operation.target_kind in {
                TargetKind.SELECTOR_CAPTURE,
                TargetKind.FOREACH_SELECTOR_RESULT,
            }:
                row["selector_id"] = operation.vehicle_selector_id
            rows.append(row)
    result = tuple(rows)
    expected_order = tuple(
        sorted(
            result,
            key=lambda row: (
                row["boundary_time_seconds"],
                row["operation_index"],
                row.get("lane_id", ""),
                row["traci_method"],
            ),
        )
    )
    if result != expected_order:
        raise AssertionError("static operation row order drifted")
    ids = tuple(row["template_operation_id"] for row in result)
    if len(ids) != len(set(ids)):
        raise AssertionError("static operation IDs must be unique")
    return result


_PLAN_KEYS = frozenset(
    {
        "adapter_name",
        "adapter_version",
        "arm_id",
        "baseline_state_sha256",
        "contract_sha256",
        "execution_trace_schema",
        "expected_lane_states_sha256",
        "fixed_event_lane_ids",
        "fixed_impaired_lane_ids",
        "mapping_bundle_sha256",
        "ordered_static_operation_rows",
        "plan_template_schema",
        "prelaunch_traci_trace_head_sha256",
        "prelaunch_traci_trace_record_count",
        "runtime_option_lock_sha256",
        "runtime_option_readback_sha256",
        "runtime_selector_declarations",
        "severity_id",
    }
)
_ARTIFACT_KEYS = frozenset(
    {*_PLAN_KEYS, "adapter_plan_template_sha256"}
)


@dataclass(frozen=True, slots=True)
class AdapterPlanTemplate:
    baseline: BaselineSnapshot
    mapping_bundle: MappingBaselineBundle
    runtime_option_evidence: ValidatedRuntimeOptionEvidence
    contract_sha256: str
    prelaunch_traci_trace_record_count: int
    prelaunch_traci_trace_head_sha256: str
    pair_member: PairMember
    severity: Severity
    vehicle_selector_rules: tuple[VehicleSelectorRule, ...]
    boundary_templates: tuple[BoundaryTemplate, ...]

    def __post_init__(self) -> None:
        if type(self.baseline) is not BaselineSnapshot:
            raise TypeError("baseline must be an exact BaselineSnapshot")
        baseline = BaselineSnapshot(self.baseline.lanes)
        bundle = _clone_bundle(self.mapping_bundle)
        runtime_options = _clone_runtime_options(
            self.runtime_option_evidence
        )
        _assert_baseline_matches_bundle(baseline, bundle)
        contract_hash = _sha256_hex(
            self.contract_sha256,
            name="contract_sha256",
        )
        count = _strict_positive_int(
            self.prelaunch_traci_trace_record_count,
            name="prelaunch_traci_trace_record_count",
        )
        head = _sha256_hex(
            self.prelaunch_traci_trace_head_sha256,
            name="prelaunch_traci_trace_head_sha256",
        )
        member = _exact_enum(
            self.pair_member,
            PairMember,
            name="pair_member",
        )
        level = _exact_enum(self.severity, Severity, name="severity")
        if type(self.vehicle_selector_rules) is not tuple or any(
            type(item) is not VehicleSelectorRule
            for item in self.vehicle_selector_rules
        ):
            raise TypeError("selector rules must be exact values in a tuple")
        rules = tuple(
            VehicleSelectorRule(
                item.selector_id,
                item.boundary_times_ms,
                item.evaluation_timing,
                item.source_methods,
                item.predicate,
                item.result_order,
                item.affected_lane_ids,
                item.mapping_sha256,
                item.foreach_execution,
            )
            for item in self.vehicle_selector_rules
        )
        if rules != _derive_selector_rules(
            bundle.mapping_bundle_sha256,
            member,
            level,
        ):
            raise ValueError("vehicle selector declarations drifted")
        if type(self.boundary_templates) is not tuple or any(
            type(item) is not BoundaryTemplate
            for item in self.boundary_templates
        ):
            raise TypeError("boundary templates must be exact values in a tuple")
        templates = tuple(
            BoundaryTemplate(item.time_ms, item.boundary_role, item.operations)
            for item in self.boundary_templates
        )
        if tuple(item.time_ms for item in templates) != OBSERVATION_TIMES_MS:
            raise ValueError("boundary templates must contain all six times")
        if templates != _derive_boundary_templates(
            baseline,
            contract_hash,
            member,
            level,
        ):
            raise ValueError("boundary templates drifted")
        object.__setattr__(self, "baseline", baseline)
        object.__setattr__(self, "mapping_bundle", bundle)
        object.__setattr__(
            self,
            "runtime_option_evidence",
            runtime_options,
        )
        object.__setattr__(self, "contract_sha256", contract_hash)
        object.__setattr__(
            self,
            "prelaunch_traci_trace_record_count",
            count,
        )
        object.__setattr__(
            self,
            "prelaunch_traci_trace_head_sha256",
            head,
        )
        object.__setattr__(self, "pair_member", member)
        object.__setattr__(self, "severity", level)
        object.__setattr__(self, "vehicle_selector_rules", rules)
        object.__setattr__(self, "boundary_templates", templates)

    @property
    def arm_id(self) -> str:
        return _arm_id(self.pair_member)

    @property
    def severity_id(self) -> str:
        return self.severity.value

    @property
    def fixed_impaired_lane_ids(self) -> tuple[str, ...]:
        return affected_lanes(self.severity)

    @property
    def mapping_bundle_sha256(self) -> str:
        return self.mapping_bundle.mapping_bundle_sha256

    @property
    def mapping_sha256(self) -> str:
        """Compatibility alias for the complete mapping-bundle digest only."""

        return self.mapping_bundle_sha256

    @property
    def baseline_state_sha256(self) -> str:
        return self.mapping_bundle.baseline_state_sha256

    @property
    def runtime_option_lock_sha256(self) -> str:
        return self.runtime_option_evidence.option_lock_sha256

    @property
    def runtime_option_readback_sha256(self) -> str:
        return self.runtime_option_evidence.readback_sha256

    @property
    def expected_lane_states_sha256(self) -> str:
        return _digest(
            _expected_states_payload(
                self.baseline,
                self.pair_member,
                self.severity,
            )
        )

    @property
    def vehicle_selector_rules_sha256(self) -> str:
        return _digest(
            {
                "rules": [
                    rule.payload() for rule in self.vehicle_selector_rules
                ],
                "schema_version": SELECTOR_RULE_SCHEMA_VERSION,
            }
        )

    @property
    def ordered_static_operation_rows(
        self,
    ) -> tuple[dict[str, object], ...]:
        return _static_rows(
            self.boundary_templates,
            self.arm_id,
            self.severity_id,
        )

    def time_readback_template_operation_id(self, time_ms: int) -> str:
        time_value = _strict_nonnegative_int(time_ms, name="time_ms")
        if time_value not in OBSERVATION_TIMES_MS:
            raise ValueError("time_ms is not a frozen boundary")
        return _static_operation_id(
            self.arm_id,
            self.severity_id,
            time_value,
            0,
        )

    def static_template_operation_id(
        self,
        operation: OperationTemplate,
    ) -> str:
        if type(operation) is not OperationTemplate:
            raise TypeError("operation must be an exact OperationTemplate")
        boundary = next(
            (
                item
                for item in self.boundary_templates
                if item.time_ms == operation.boundary_time_ms
            ),
            None,
        )
        if boundary is None or operation not in boundary.operations:
            raise ValueError("operation is not in this plan")
        return _static_operation_id(
            self.arm_id,
            self.severity_id,
            operation.boundary_time_ms,
            operation.operation_index + 1,
        )

    def payload(self) -> dict[str, object]:
        payload = {
            "adapter_name": ADAPTER_NAME,
            "adapter_version": ADAPTER_VERSION,
            "arm_id": self.arm_id,
            "baseline_state_sha256": self.baseline_state_sha256,
            "contract_sha256": self.contract_sha256,
            "execution_trace_schema": EXECUTION_TRACE_SCHEMA_VERSION,
            "expected_lane_states_sha256": (
                self.expected_lane_states_sha256
            ),
            "fixed_event_lane_ids": list(EVENT_LANES),
            "fixed_impaired_lane_ids": list(
                self.fixed_impaired_lane_ids
            ),
            "mapping_bundle_sha256": self.mapping_bundle_sha256,
            "ordered_static_operation_rows": [
                dict(row) for row in self.ordered_static_operation_rows
            ],
            "plan_template_schema": PLAN_TEMPLATE_SCHEMA_VERSION,
            "prelaunch_traci_trace_head_sha256": (
                self.prelaunch_traci_trace_head_sha256
            ),
            "prelaunch_traci_trace_record_count": (
                self.prelaunch_traci_trace_record_count
            ),
            "runtime_option_lock_sha256": (
                self.runtime_option_lock_sha256
            ),
            "runtime_option_readback_sha256": (
                self.runtime_option_readback_sha256
            ),
            "runtime_selector_declarations": [
                rule.payload() for rule in self.vehicle_selector_rules
            ],
            "severity_id": self.severity_id,
        }
        if set(payload) != _PLAN_KEYS:
            raise AssertionError("plan top-level key construction drifted")
        _assert_no_dynamic_keys(payload)
        return payload

    @property
    def adapter_plan_template_sha256(self) -> str:
        return _digest(self.payload())

    def artifact_payload(self) -> dict[str, object]:
        payload = {
            **self.payload(),
            "adapter_plan_template_sha256": (
                self.adapter_plan_template_sha256
            ),
        }
        if set(payload) != _ARTIFACT_KEYS:
            raise AssertionError("artifact top-level key construction drifted")
        return payload

    def canonical_json_bytes(self) -> bytes:
        return _canonical_json_bytes(self.artifact_payload())


def build_adapter_plan_template(
    baseline: BaselineSnapshot,
    *,
    mapping_bundle: MappingBaselineBundle,
    runtime_option_evidence: ValidatedRuntimeOptionEvidence,
    contract_sha256: str,
    prelaunch_traci_trace_record_count: int,
    prelaunch_traci_trace_head_sha256: str,
    pair_member: PairMember,
    severity: Severity,
) -> AdapterPlanTemplate:
    """Build only from complete, durable, independently verified evidence."""

    if type(baseline) is not BaselineSnapshot:
        raise TypeError("baseline must be an exact BaselineSnapshot")
    bundle = _clone_bundle(mapping_bundle)
    options = _clone_runtime_options(runtime_option_evidence)
    contract_hash = _sha256_hex(contract_sha256, name="contract_sha256")
    count = _strict_positive_int(
        prelaunch_traci_trace_record_count,
        name="prelaunch_traci_trace_record_count",
    )
    head = _sha256_hex(
        prelaunch_traci_trace_head_sha256,
        name="prelaunch_traci_trace_head_sha256",
    )
    member = _exact_enum(pair_member, PairMember, name="pair_member")
    level = _exact_enum(severity, Severity, name="severity")
    return AdapterPlanTemplate(
        baseline,
        bundle,
        options,
        contract_hash,
        count,
        head,
        member,
        level,
        _derive_selector_rules(
            bundle.mapping_bundle_sha256,
            member,
            level,
        ),
        _derive_boundary_templates(
            baseline,
            contract_hash,
            member,
            level,
        ),
    )


def validate_adapter_plan_template(
    value: AdapterPlanTemplate,
) -> AdapterPlanTemplate:
    if type(value) is not AdapterPlanTemplate:
        raise TypeError("value must be an exact AdapterPlanTemplate")
    rebuilt = build_adapter_plan_template(
        value.baseline,
        mapping_bundle=value.mapping_bundle,
        runtime_option_evidence=value.runtime_option_evidence,
        contract_sha256=value.contract_sha256,
        prelaunch_traci_trace_record_count=(
            value.prelaunch_traci_trace_record_count
        ),
        prelaunch_traci_trace_head_sha256=(
            value.prelaunch_traci_trace_head_sha256
        ),
        pair_member=value.pair_member,
        severity=value.severity,
    )
    if rebuilt.canonical_json_bytes() != value.canonical_json_bytes():
        raise ValueError("adapter plan differs from canonical rebuild")
    return rebuilt


def _reject_duplicate_pairs(
    pairs: list[tuple[str, object]],
) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key is forbidden: {key}")
        result[key] = value
    return result


def load_and_validate_adapter_plan_template(
    artifact: bytes,
    baseline: BaselineSnapshot,
    *,
    mapping_bundle: MappingBaselineBundle,
    runtime_option_evidence: ValidatedRuntimeOptionEvidence,
    contract_sha256: str,
    prelaunch_traci_trace_record_count: int,
    prelaunch_traci_trace_head_sha256: str,
    pair_member: PairMember,
    severity: Severity,
) -> AdapterPlanTemplate:
    if type(artifact) is not bytes:
        raise TypeError("artifact must be exact bytes")
    if artifact.startswith(b"\xef\xbb\xbf") or b"\r" in artifact:
        raise ValueError("artifact must be UTF-8/LF without BOM or CR")
    if not artifact.endswith(b"\n") or artifact.endswith(b"\n\n"):
        raise ValueError("artifact must contain exactly one terminal LF")
    try:
        payload = json.loads(
            artifact.decode("utf-8"),
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=lambda value: (_ for _ in ()).throw(
                ValueError(f"nonfinite JSON token is forbidden: {value}")
            ),
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("artifact is not strict UTF-8 JSON") from error
    if type(payload) is not dict or set(payload) != _ARTIFACT_KEYS:
        raise ValueError("artifact has missing or extra top-level keys")
    expected = build_adapter_plan_template(
        baseline,
        mapping_bundle=mapping_bundle,
        runtime_option_evidence=runtime_option_evidence,
        contract_sha256=contract_sha256,
        prelaunch_traci_trace_record_count=(
            prelaunch_traci_trace_record_count
        ),
        prelaunch_traci_trace_head_sha256=(
            prelaunch_traci_trace_head_sha256
        ),
        pair_member=pair_member,
        severity=severity,
    )
    if artifact != expected.canonical_json_bytes():
        raise ValueError(
            "artifact is noncanonical, forged, or authority-mismatched"
        )
    return expected
