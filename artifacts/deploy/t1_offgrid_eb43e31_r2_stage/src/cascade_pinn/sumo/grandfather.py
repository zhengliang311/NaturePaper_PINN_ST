"""Pure exact-via grandfather authorization for the T2 road-traffic event.

The module has no TraCI, simulator-step, or filesystem dependency.  It uses a
two-phase evidence protocol: a raw observation must have a matching durable
flush receipt before derivation, and the derived trace must have a matching
receipt before state can be committed or a hard gate can be evaluated.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum

from .event_schedule import (
    EVENT_ONSET_MS,
    IMPAIRMENT_END_MS,
    PASSENGER_CLASS,
    Severity,
)
from .model import _identifier, _identifier_tuple, _strict_nonnegative_int


MAPPING_SCHEMA_VERSION = "T2-EXACT-VIA-TARGET-MAPPING-v1"
OBSERVATION_SCHEMA_VERSION = "T2-GRANDFATHER-OBSERVATION-v1"
TRACE_SCHEMA_VERSION = "T2-GRANDFATHER-TRACE-v1"


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str or len(value) != 64:
        raise ValueError(f"{name} must be a lowercase SHA-256 hex string")
    if any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"{name} must be a lowercase SHA-256 hex string")
    return value


def _exact_enum(value: object, enum_type: type[Enum], *, name: str) -> Enum:
    if type(value) is not enum_type:
        raise TypeError(f"{name} must be an exact {enum_type.__name__}")
    return value


def _canonical_bytes(payload: object) -> bytes:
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


def _payload_sha256(payload: object) -> str:
    return hashlib.sha256(_canonical_bytes(payload)).hexdigest()

# SUMO 1.25 resolves a vehicle class through these two exact calls.  There is
# no `vehicle.getVehicleClass` call; a concrete read-only abstraction may
# hide the pair, but the evidence hash retains both sources.
VEHICLE_CLASS_SOURCE = (
    ("type_id_method", "vehicle.getTypeID"),
    ("class_method", "vehicletype.getVehicleClass"),
)
VEHICLE_CLASS_SOURCE_SHA256 = _payload_sha256(dict(VEHICLE_CLASS_SOURCE))


@dataclass(frozen=True, slots=True, order=True)
class ViaTargetBinding:
    """One exact compiled connection-via lane mapped to its target lane."""

    exact_via_lane_id: str
    affected_lane_id: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "exact_via_lane_id",
            _identifier(self.exact_via_lane_id, name="exact_via_lane_id"),
        )
        object.__setattr__(
            self,
            "affected_lane_id",
            _identifier(self.affected_lane_id, name="affected_lane_id"),
        )


_EXPECTED_BINDINGS = {
    Severity.PARTIAL_ONE_OF_TWO_LANES: ((":U1_2_0", "u_c_1"),),
    Severity.FULL_TWO_OF_TWO_LANES: (
        (":U1_0_0", "u_c_0"),
        (":U1_2_0", "u_c_1"),
    ),
}


@dataclass(frozen=True, slots=True)
class ViaTargetMapping:
    """Frozen event-specific exact-via mapping and its canonical hash input."""

    severity: Severity
    bindings: tuple[ViaTargetBinding, ...]
    movement_binding_sha256: str
    compiled_network_sha256: str

    def __post_init__(self) -> None:
        _exact_enum(self.severity, Severity, name="severity")
        if not isinstance(self.bindings, tuple):
            raise TypeError("bindings must be a tuple")
        if not self.bindings:
            raise ValueError("bindings must not be empty")
        if any(type(binding) is not ViaTargetBinding for binding in self.bindings):
            raise TypeError("bindings must contain exact ViaTargetBinding objects")
        rebuilt = tuple(
            ViaTargetBinding(binding.exact_via_lane_id, binding.affected_lane_id)
            for binding in self.bindings
        )
        via_ids = tuple(binding.exact_via_lane_id for binding in rebuilt)
        targets = tuple(binding.affected_lane_id for binding in rebuilt)
        if len(set(via_ids)) != len(via_ids):
            raise ValueError("one exact via lane cannot map more than once")
        if len(set(targets)) != len(targets):
            raise ValueError("each affected lane must have exactly one incoming via lane")
        normalized = tuple(sorted(rebuilt))
        actual = tuple(
            (binding.exact_via_lane_id, binding.affected_lane_id)
            for binding in normalized
        )
        if actual != _EXPECTED_BINDINGS[self.severity]:
            raise ValueError("bindings do not equal the frozen severity-specific mapping")
        object.__setattr__(self, "bindings", normalized)
        object.__setattr__(
            self,
            "movement_binding_sha256",
            _sha256_hex(
                self.movement_binding_sha256,
                name="movement_binding_sha256",
            ),
        )
        object.__setattr__(
            self,
            "compiled_network_sha256",
            _sha256_hex(
                self.compiled_network_sha256,
                name="compiled_network_sha256",
            ),
        )

    @property
    def affected_lane_ids(self) -> tuple[str, ...]:
        return tuple(sorted(binding.affected_lane_id for binding in self.bindings))

    @property
    def exact_via_lane_ids(self) -> tuple[str, ...]:
        return tuple(sorted(binding.exact_via_lane_id for binding in self.bindings))

    def target_for_exact_via(self, exact_lane_id: str) -> str:
        key = _identifier(exact_lane_id, name="exact_lane_id")
        for binding in self.bindings:
            if binding.exact_via_lane_id == key:
                return binding.affected_lane_id
        raise KeyError(f"lane is not an exact frozen incoming via lane: {key}")

    @property
    def canonical_payload(self) -> dict[str, object]:
        return {
            "bindings": [
                {
                    "affected_lane_id": binding.affected_lane_id,
                    "exact_via_lane_id": binding.exact_via_lane_id,
                }
                for binding in self.bindings
            ],
            "compiled_network_sha256": self.compiled_network_sha256,
            "movement_binding_sha256": self.movement_binding_sha256,
            "schema_version": MAPPING_SCHEMA_VERSION,
            "severity": self.severity.value,
            "vehicle_class_source": dict(VEHICLE_CLASS_SOURCE),
        }

    @property
    def canonical_bytes(self) -> bytes:
        return _canonical_bytes(self.canonical_payload)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_bytes).hexdigest()


@dataclass(frozen=True, slots=True, order=True)
class RoadPosition:
    vehicle_id: str
    vehicle_class: str
    lane_id: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "vehicle_id",
            _identifier(self.vehicle_id, name="vehicle_id"),
        )
        object.__setattr__(
            self,
            "vehicle_class",
            _identifier(self.vehicle_class, name="vehicle_class"),
        )
        object.__setattr__(self, "lane_id", _identifier(self.lane_id, name="lane_id"))


def _road_positions(values: object) -> tuple[RoadPosition, ...]:
    if not isinstance(values, tuple):
        raise TypeError("positions must be a tuple")
    if any(type(value) is not RoadPosition for value in values):
        raise TypeError("positions must contain exact RoadPosition objects")
    rebuilt = tuple(
        RoadPosition(value.vehicle_id, value.vehicle_class, value.lane_id)
        for value in values
    )
    vehicle_ids = tuple(value.vehicle_id for value in rebuilt)
    if len(set(vehicle_ids)) != len(vehicle_ids):
        raise ValueError("positions must have unique vehicle ids")
    return tuple(sorted(rebuilt, key=lambda value: value.vehicle_id))


@dataclass(frozen=True, slots=True)
class FlushReceipt:
    sequence_index: int
    payload_sha256: str
    acknowledged: bool

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "sequence_index",
            _strict_nonnegative_int(self.sequence_index, name="sequence_index"),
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
            raise ValueError("durable flush was not acknowledged")
        if self.payload_sha256 != expected:
            raise ValueError("flush receipt does not bind the expected payload")


@dataclass(frozen=True, slots=True)
class OnsetObservation:
    time_ms: int
    severity: Severity
    mapping_sha256: str
    baseline_state_sha256: str
    adapter_plan_sha256: str
    positions: tuple[RoadPosition, ...]
    ledger_active_ids: tuple[str, ...]
    ledger_teleport_buffer_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        time_ms = _strict_nonnegative_int(self.time_ms, name="time_ms")
        if time_ms != EVENT_ONSET_MS:
            raise ValueError("onset observation must occur at exactly 1500 seconds")
        _exact_enum(self.severity, Severity, name="severity")
        object.__setattr__(self, "time_ms", time_ms)
        object.__setattr__(
            self,
            "mapping_sha256",
            _sha256_hex(self.mapping_sha256, name="mapping_sha256"),
        )
        object.__setattr__(
            self,
            "baseline_state_sha256",
            _sha256_hex(
                self.baseline_state_sha256,
                name="baseline_state_sha256",
            ),
        )
        object.__setattr__(
            self,
            "adapter_plan_sha256",
            _sha256_hex(self.adapter_plan_sha256, name="adapter_plan_sha256"),
        )
        object.__setattr__(self, "positions", _road_positions(self.positions))
        object.__setattr__(
            self,
            "ledger_active_ids",
            _identifier_tuple(
                self.ledger_active_ids,
                name="ledger_active_ids",
                allow_empty=True,
            ),
        )
        object.__setattr__(
            self,
            "ledger_teleport_buffer_ids",
            _identifier_tuple(
                self.ledger_teleport_buffer_ids,
                name="ledger_teleport_buffer_ids",
                allow_empty=True,
            ),
        )

    @property
    def canonical_payload(self) -> dict[str, object]:
        return {
            "adapter_plan_sha256": self.adapter_plan_sha256,
            "baseline_state_sha256": self.baseline_state_sha256,
            "ledger_active_ids": list(self.ledger_active_ids),
            "ledger_teleport_buffer_ids": list(
                self.ledger_teleport_buffer_ids
            ),
            "mapping_sha256": self.mapping_sha256,
            "positions": [
                {
                    "lane_id": position.lane_id,
                    "vehicle_class": position.vehicle_class,
                    "vehicle_id": position.vehicle_id,
                }
                for position in self.positions
            ],
            "schema_version": OBSERVATION_SCHEMA_VERSION,
            "severity": self.severity.value,
            "time_ms": self.time_ms,
            "vehicle_class_source": dict(VEHICLE_CLASS_SOURCE),
        }

    @property
    def sha256(self) -> str:
        return _payload_sha256(self.canonical_payload)


class AuthorizationState(str, Enum):
    ON_AFFECTED_AT_ONSET = "ON_AFFECTED_AT_ONSET"
    ON_EXACT_VIA_AT_ONSET = "ON_EXACT_VIA_AT_ONSET"
    ON_AFFECTED_UNTIL_FIRST_EXIT = "ON_AFFECTED_UNTIL_FIRST_EXIT"
    AUTHORIZATION_EXPIRED = "AUTHORIZATION_EXPIRED"


class ExpiryReason(str, Enum):
    FIRST_EXIT = "FIRST_EXIT"
    WRONG_NEXT_LANE = "WRONG_NEXT_LANE"
    ARRIVED = "ARRIVED"
    REMOVED = "REMOVED"
    TELEPORT_STARTED = "TELEPORT_STARTED"
    CLASS_DRIFT = "CLASS_DRIFT"
    UNEXPLAINED_DISAPPEARANCE = "UNEXPLAINED_DISAPPEARANCE"
    RECOVERY_BOUNDARY = "RECOVERY_BOUNDARY"


@dataclass(frozen=True, slots=True, order=True)
class GrandfatherGrant:
    vehicle_id: str
    origin_state: AuthorizationState
    exact_via_lane_id: str | None
    authorized_affected_lane_id: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "vehicle_id",
            _identifier(self.vehicle_id, name="vehicle_id"),
        )
        _exact_enum(self.origin_state, AuthorizationState, name="origin_state")
        if self.origin_state not in {
            AuthorizationState.ON_AFFECTED_AT_ONSET,
            AuthorizationState.ON_EXACT_VIA_AT_ONSET,
        }:
            raise ValueError("origin_state must be one of the two onset states")
        if self.origin_state is AuthorizationState.ON_EXACT_VIA_AT_ONSET:
            object.__setattr__(
                self,
                "exact_via_lane_id",
                _identifier(self.exact_via_lane_id, name="exact_via_lane_id"),
            )
        elif self.exact_via_lane_id is not None:
            raise ValueError("affected-lane incumbent must not carry a via lane")
        object.__setattr__(
            self,
            "authorized_affected_lane_id",
            _identifier(
                self.authorized_affected_lane_id,
                name="authorized_affected_lane_id",
            ),
        )


def _rebuild_grant(value: object) -> GrandfatherGrant:
    if type(value) is not GrandfatherGrant:
        raise TypeError("grant must be an exact GrandfatherGrant")
    return GrandfatherGrant(
        value.vehicle_id,
        value.origin_state,
        value.exact_via_lane_id,
        value.authorized_affected_lane_id,
    )


@dataclass(frozen=True, slots=True, order=True)
class GrandfatherStatus:
    grant: GrandfatherGrant
    state: AuthorizationState
    affected_lane_entry_count: int
    first_affected_lane_exit_time_ms: int | None = None
    expiry_reason: ExpiryReason | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "grant", _rebuild_grant(self.grant))
        _exact_enum(self.state, AuthorizationState, name="state")
        entries = _strict_nonnegative_int(
            self.affected_lane_entry_count,
            name="affected_lane_entry_count",
        )
        if entries > 1:
            raise ValueError("affected-lane authorization is one-shot")
        exit_time = self.first_affected_lane_exit_time_ms
        if exit_time is not None:
            exit_time = _strict_nonnegative_int(
                exit_time,
                name="first_affected_lane_exit_time_ms",
            )
            object.__setattr__(self, "first_affected_lane_exit_time_ms", exit_time)
        if self.state is AuthorizationState.ON_AFFECTED_AT_ONSET:
            if (
                self.grant.origin_state is not AuthorizationState.ON_AFFECTED_AT_ONSET
                or entries != 1
            ):
                raise ValueError("affected onset state requires its onset grant and one entry")
        elif self.state is AuthorizationState.ON_EXACT_VIA_AT_ONSET:
            if (
                self.grant.origin_state is not AuthorizationState.ON_EXACT_VIA_AT_ONSET
                or entries != 0
            ):
                raise ValueError("exact-via onset state requires its onset grant and zero entries")
        elif self.state is AuthorizationState.ON_AFFECTED_UNTIL_FIRST_EXIT:
            if entries != 1 or exit_time is not None:
                raise ValueError("on-affected transient state requires one unexpired entry")
        if self.state is AuthorizationState.AUTHORIZATION_EXPIRED:
            _exact_enum(self.expiry_reason, ExpiryReason, name="expiry_reason")
        elif self.expiry_reason is not None:
            raise ValueError("only an expired authorization may have an expiry reason")
        if (
            self.state is not AuthorizationState.AUTHORIZATION_EXPIRED
            and exit_time is not None
        ):
            raise ValueError("an unexpired authorization cannot have a first-exit time")
        object.__setattr__(self, "affected_lane_entry_count", entries)


class ViolationCode(str, Enum):
    ACTIVE_LEDGER_MISMATCH = "ACTIVE_LEDGER_MISMATCH"
    CLASS_DRIFT = "CLASS_DRIFT"
    UNAUTHORIZED_PASSENGER_ENTRY = "UNAUTHORIZED_PASSENGER_ENTRY"
    GRANDFATHER_REENTRY = "GRANDFATHER_REENTRY"
    REMOVED_VEHICLE = "REMOVED_VEHICLE"
    TELEPORT_EVENT = "TELEPORT_EVENT"
    UNEXPLAINED_DISAPPEARANCE = "UNEXPLAINED_DISAPPEARANCE"
    CONTRADICTORY_TERMINAL_EVENT = "CONTRADICTORY_TERMINAL_EVENT"


@dataclass(frozen=True, slots=True, order=True)
class GrandfatherViolation:
    code: ViolationCode
    vehicle_id: str
    observed_lane_id: str | None = None

    def __post_init__(self) -> None:
        _exact_enum(self.code, ViolationCode, name="code")
        object.__setattr__(
            self,
            "vehicle_id",
            _identifier(self.vehicle_id, name="vehicle_id"),
        )
        if self.observed_lane_id is not None:
            object.__setattr__(
                self,
                "observed_lane_id",
                _identifier(self.observed_lane_id, name="observed_lane_id"),
            )


@dataclass(frozen=True, slots=True)
class GrandfatherTransition:
    time_ms: int
    vehicle_id: str
    observed_lane_id: str | None
    prior_state: AuthorizationState | None
    next_state: AuthorizationState | None
    affected_lane_entry_count: int
    first_affected_lane_exit_time_ms: int | None
    reentry_attempt: bool
    authorization_pass: bool
    expiry_reason: ExpiryReason | None

    @property
    def canonical_payload(self) -> dict[str, object]:
        return {
            "affected_lane_entry_count": self.affected_lane_entry_count,
            "authorization_pass": self.authorization_pass,
            "expiry_reason": (
                None if self.expiry_reason is None else self.expiry_reason.value
            ),
            "first_affected_lane_exit_time_ms": (
                self.first_affected_lane_exit_time_ms
            ),
            "next_state": None if self.next_state is None else self.next_state.value,
            "observed_lane_id": self.observed_lane_id,
            "prior_state": None if self.prior_state is None else self.prior_state.value,
            "reentry_attempt": self.reentry_attempt,
            "time_ms": self.time_ms,
            "vehicle_id": self.vehicle_id,
        }


def _status_payload(status: GrandfatherStatus) -> dict[str, object]:
    return {
        "affected_lane_entry_count": status.affected_lane_entry_count,
        "authorized_affected_lane_id": status.grant.authorized_affected_lane_id,
        "exact_via_lane_id": status.grant.exact_via_lane_id,
        "expiry_reason": (
            None if status.expiry_reason is None else status.expiry_reason.value
        ),
        "first_affected_lane_exit_time_ms": (
            status.first_affected_lane_exit_time_ms
        ),
        "origin_state": status.grant.origin_state.value,
        "state": status.state.value,
        "vehicle_id": status.grant.vehicle_id,
    }


@dataclass(frozen=True, slots=True)
class OnsetCaptureReceipt:
    time_ms: int
    severity: Severity
    mapping_sha256: str
    baseline_state_sha256: str
    adapter_plan_sha256: str
    raw_flush: FlushReceipt
    trace_flush: FlushReceipt
    vehicle_class_source_sha256: str = VEHICLE_CLASS_SOURCE_SHA256

    def __post_init__(self) -> None:
        time_ms = _strict_nonnegative_int(self.time_ms, name="time_ms")
        if time_ms != EVENT_ONSET_MS:
            raise ValueError("onset capture receipt must bind exactly 1500 seconds")
        _exact_enum(self.severity, Severity, name="severity")
        object.__setattr__(self, "time_ms", time_ms)
        for field_name in (
            "mapping_sha256",
            "baseline_state_sha256",
            "adapter_plan_sha256",
        ):
            object.__setattr__(
                self,
                field_name,
                _sha256_hex(getattr(self, field_name), name=field_name),
            )
        if type(self.raw_flush) is not FlushReceipt:
            raise TypeError("raw_flush must be an exact FlushReceipt")
        if type(self.trace_flush) is not FlushReceipt:
            raise TypeError("trace_flush must be an exact FlushReceipt")
        source_hash = _sha256_hex(
            self.vehicle_class_source_sha256,
            name="vehicle_class_source_sha256",
        )
        if source_hash != VEHICLE_CLASS_SOURCE_SHA256:
            raise ValueError(
                "onset receipt changed the vehicle-class source binding"
            )
        object.__setattr__(self, "vehicle_class_source_sha256", source_hash)
        self.raw_flush.require(self.raw_flush.payload_sha256)
        self.trace_flush.require(self.trace_flush.payload_sha256)


class GrandfatherDerivationError(ValueError):
    """Raised only after the raw observation has a matching flush receipt."""


class GrandfatherGateError(ValueError):
    """Raised only after the derived violation trace has been flushed."""

    def __init__(self, violations: tuple[GrandfatherViolation, ...]) -> None:
        self.violations = violations
        codes = tuple(violation.code.value for violation in violations)
        super().__init__(f"grandfather hard gate failed: {codes!r}")


@dataclass(frozen=True, slots=True)
class OnsetDerivation:
    mapping: ViaTargetMapping
    observation: OnsetObservation
    raw_flush: FlushReceipt
    statuses: tuple[GrandfatherStatus, ...]

    @property
    def trace_payload(self) -> dict[str, object]:
        return {
            "mapping_sha256": self.mapping.sha256,
            "schema_version": TRACE_SCHEMA_VERSION,
            "statuses": [_status_payload(status) for status in self.statuses],
            "time_ms": self.observation.time_ms,
        }

    @property
    def trace_sha256(self) -> str:
        return _payload_sha256(self.trace_payload)

    def commit(self, receipt: OnsetCaptureReceipt) -> GrandfatherTracker:
        if type(receipt) is not OnsetCaptureReceipt:
            raise TypeError("receipt must be an exact OnsetCaptureReceipt")
        expected = (
            self.observation.time_ms,
            self.observation.severity,
            self.mapping.sha256,
            self.observation.baseline_state_sha256,
            self.observation.adapter_plan_sha256,
        )
        observed = (
            receipt.time_ms,
            receipt.severity,
            receipt.mapping_sha256,
            receipt.baseline_state_sha256,
            receipt.adapter_plan_sha256,
        )
        if observed != expected or receipt.raw_flush != self.raw_flush:
            raise ValueError("onset receipt does not bind the derived capture")
        receipt.trace_flush.require(self.trace_sha256)
        return GrandfatherTracker(
            mapping=self.mapping,
            baseline_state_sha256=self.observation.baseline_state_sha256,
            adapter_plan_sha256=self.observation.adapter_plan_sha256,
            statuses=self.statuses,
            last_time_ms=self.observation.time_ms,
        )


def derive_onset(
    mapping: ViaTargetMapping,
    observation: OnsetObservation,
    raw_flush: FlushReceipt,
) -> OnsetDerivation:
    """Classify passenger incumbents only after raw onset evidence is flushed."""

    if type(mapping) is not ViaTargetMapping:
        raise TypeError("mapping must be an exact ViaTargetMapping")
    if type(observation) is not OnsetObservation:
        raise TypeError("observation must be an exact OnsetObservation")
    if type(raw_flush) is not FlushReceipt:
        raise TypeError("raw_flush must be an exact FlushReceipt")
    raw_flush.require(observation.sha256)
    if observation.severity is not mapping.severity:
        raise GrandfatherDerivationError("observation severity differs from mapping")
    if observation.mapping_sha256 != mapping.sha256:
        raise GrandfatherDerivationError("observation mapping hash differs from mapping")
    position_ids = tuple(position.vehicle_id for position in observation.positions)
    if position_ids != observation.ledger_active_ids:
        raise GrandfatherDerivationError(
            "onset positions must exactly equal the ledger on-network active set"
        )
    if observation.ledger_teleport_buffer_ids:
        raise GrandfatherDerivationError(
            "onset teleport buffer must be empty before grandfather capture"
        )

    affected = set(mapping.affected_lane_ids)
    statuses: list[GrandfatherStatus] = []
    for position in observation.positions:
        if position.vehicle_class != PASSENGER_CLASS:
            continue
        if position.lane_id in affected:
            grant = GrandfatherGrant(
                position.vehicle_id,
                AuthorizationState.ON_AFFECTED_AT_ONSET,
                None,
                position.lane_id,
            )
            statuses.append(
                GrandfatherStatus(
                    grant,
                    AuthorizationState.ON_AFFECTED_AT_ONSET,
                    1,
                )
            )
            continue
        try:
            target = mapping.target_for_exact_via(position.lane_id)
        except KeyError:
            continue
        grant = GrandfatherGrant(
            position.vehicle_id,
            AuthorizationState.ON_EXACT_VIA_AT_ONSET,
            position.lane_id,
            target,
        )
        statuses.append(
            GrandfatherStatus(
                grant,
                AuthorizationState.ON_EXACT_VIA_AT_ONSET,
                0,
            )
        )
    return OnsetDerivation(
        mapping,
        observation,
        raw_flush,
        tuple(sorted(statuses, key=lambda status: status.grant.vehicle_id)),
    )


@dataclass(frozen=True, slots=True)
class StepObservation:
    time_ms: int
    positions: tuple[RoadPosition, ...]
    ledger_active_ids: tuple[str, ...]
    ledger_teleport_buffer_ids: tuple[str, ...] = ()
    arrived_ids: tuple[str, ...] = ()
    removed_ids: tuple[str, ...] = ()
    teleport_started_ids: tuple[str, ...] = ()
    teleport_ended_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "time_ms",
            _strict_nonnegative_int(self.time_ms, name="time_ms"),
        )
        object.__setattr__(self, "positions", _road_positions(self.positions))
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
                _identifier_tuple(
                    getattr(self, field_name),
                    name=field_name,
                    allow_empty=True,
                ),
            )

    @property
    def canonical_payload(self) -> dict[str, object]:
        return {
            "arrived_ids": list(self.arrived_ids),
            "ledger_active_ids": list(self.ledger_active_ids),
            "ledger_teleport_buffer_ids": list(self.ledger_teleport_buffer_ids),
            "positions": [
                {
                    "lane_id": position.lane_id,
                    "vehicle_class": position.vehicle_class,
                    "vehicle_id": position.vehicle_id,
                }
                for position in self.positions
            ],
            "removed_ids": list(self.removed_ids),
            "schema_version": OBSERVATION_SCHEMA_VERSION,
            "teleport_ended_ids": list(self.teleport_ended_ids),
            "teleport_started_ids": list(self.teleport_started_ids),
            "time_ms": self.time_ms,
            "vehicle_class_source": dict(VEHICLE_CLASS_SOURCE),
        }

    @property
    def sha256(self) -> str:
        return _payload_sha256(self.canonical_payload)


def _expire(
    status: GrandfatherStatus,
    *,
    time_ms: int,
    reason: ExpiryReason,
) -> GrandfatherStatus:
    if status.state is AuthorizationState.AUTHORIZATION_EXPIRED:
        return status
    exit_time = status.first_affected_lane_exit_time_ms
    exit_reasons = {
        ExpiryReason.FIRST_EXIT,
        ExpiryReason.ARRIVED,
        ExpiryReason.REMOVED,
        ExpiryReason.TELEPORT_STARTED,
        ExpiryReason.UNEXPLAINED_DISAPPEARANCE,
    }
    if (
        reason in exit_reasons
        and status.affected_lane_entry_count == 1
        and exit_time is None
    ):
        exit_time = time_ms
    return GrandfatherStatus(
        status.grant,
        AuthorizationState.AUTHORIZATION_EXPIRED,
        status.affected_lane_entry_count,
        exit_time,
        reason,
    )


def _transition(
    time_ms: int,
    prior: GrandfatherStatus,
    after: GrandfatherStatus,
    lane_id: str | None,
    *,
    reentry: bool = False,
    passed: bool = True,
) -> GrandfatherTransition:
    return GrandfatherTransition(
        time_ms=time_ms,
        vehicle_id=prior.grant.vehicle_id,
        observed_lane_id=lane_id,
        prior_state=prior.state,
        next_state=after.state,
        affected_lane_entry_count=after.affected_lane_entry_count,
        first_affected_lane_exit_time_ms=after.first_affected_lane_exit_time_ms,
        reentry_attempt=reentry,
        authorization_pass=passed,
        expiry_reason=after.expiry_reason,
    )


def _unique_violations(
    values: list[GrandfatherViolation],
) -> tuple[GrandfatherViolation, ...]:
    return tuple(sorted(set(values)))


@dataclass(frozen=True, slots=True)
class StepDerivation:
    prior_tracker: GrandfatherTracker
    observation: StepObservation
    raw_flush: FlushReceipt
    next_statuses: tuple[GrandfatherStatus, ...]
    transitions: tuple[GrandfatherTransition, ...]
    violations: tuple[GrandfatherViolation, ...]

    @property
    def trace_payload(self) -> dict[str, object]:
        return {
            "mapping_sha256": self.prior_tracker.mapping.sha256,
            "schema_version": TRACE_SCHEMA_VERSION,
            "transitions": [
                transition.canonical_payload for transition in self.transitions
            ],
            "violations": [
                {
                    "code": violation.code.value,
                    "observed_lane_id": violation.observed_lane_id,
                    "vehicle_id": violation.vehicle_id,
                }
                for violation in self.violations
            ],
            "time_ms": self.observation.time_ms,
        }

    @property
    def trace_sha256(self) -> str:
        return _payload_sha256(self.trace_payload)

    def commit(self, trace_flush: FlushReceipt) -> GrandfatherTracker:
        if type(trace_flush) is not FlushReceipt:
            raise TypeError("trace_flush must be an exact FlushReceipt")
        trace_flush.require(self.trace_sha256)
        if self.violations:
            raise GrandfatherGateError(self.violations)
        return GrandfatherTracker(
            mapping=self.prior_tracker.mapping,
            baseline_state_sha256=self.prior_tracker.baseline_state_sha256,
            adapter_plan_sha256=self.prior_tracker.adapter_plan_sha256,
            statuses=self.next_statuses,
            last_time_ms=self.observation.time_ms,
        )


@dataclass(frozen=True, slots=True)
class GrandfatherTracker:
    mapping: ViaTargetMapping
    baseline_state_sha256: str
    adapter_plan_sha256: str
    statuses: tuple[GrandfatherStatus, ...]
    last_time_ms: int

    def __post_init__(self) -> None:
        if type(self.mapping) is not ViaTargetMapping:
            raise TypeError("mapping must be an exact ViaTargetMapping")
        object.__setattr__(
            self,
            "baseline_state_sha256",
            _sha256_hex(
                self.baseline_state_sha256,
                name="baseline_state_sha256",
            ),
        )
        object.__setattr__(
            self,
            "adapter_plan_sha256",
            _sha256_hex(self.adapter_plan_sha256, name="adapter_plan_sha256"),
        )
        if not isinstance(self.statuses, tuple):
            raise TypeError("statuses must be a tuple")
        if any(type(status) is not GrandfatherStatus for status in self.statuses):
            raise TypeError("statuses must contain exact GrandfatherStatus objects")
        rebuilt = tuple(
            GrandfatherStatus(
                status.grant,
                status.state,
                status.affected_lane_entry_count,
                status.first_affected_lane_exit_time_ms,
                status.expiry_reason,
            )
            for status in self.statuses
        )
        normalized = tuple(sorted(rebuilt, key=lambda status: status.grant.vehicle_id))
        ids = tuple(status.grant.vehicle_id for status in normalized)
        if len(set(ids)) != len(ids):
            raise ValueError("statuses must have unique vehicle ids")
        if any(
            status.grant.authorized_affected_lane_id
            not in self.mapping.affected_lane_ids
            for status in normalized
        ):
            raise ValueError("a status target is absent from the frozen mapping")
        for status in normalized:
            via_lane = status.grant.exact_via_lane_id
            if via_lane is not None:
                mapped_target = self.mapping.target_for_exact_via(via_lane)
                if mapped_target != status.grant.authorized_affected_lane_id:
                    raise ValueError(
                        "a status exact-via target differs from the frozen mapping"
                    )
        object.__setattr__(self, "statuses", normalized)
        last_time = _strict_nonnegative_int(self.last_time_ms, name="last_time_ms")
        if not EVENT_ONSET_MS <= last_time <= IMPAIRMENT_END_MS:
            raise ValueError("last_time_ms is outside the grandfather interval")
        object.__setattr__(self, "last_time_ms", last_time)

    def status_for(self, vehicle_id: str) -> GrandfatherStatus:
        key = _identifier(vehicle_id, name="vehicle_id")
        for status in self.statuses:
            if status.grant.vehicle_id == key:
                return status
        raise KeyError(f"vehicle has no grandfather status: {key}")

    def derive(
        self,
        observation: StepObservation,
        raw_flush: FlushReceipt,
    ) -> StepDerivation:
        if type(observation) is not StepObservation:
            raise TypeError("observation must be an exact StepObservation")
        if type(raw_flush) is not FlushReceipt:
            raise TypeError("raw_flush must be an exact FlushReceipt")
        raw_flush.require(observation.sha256)
        if not self.last_time_ms < observation.time_ms <= IMPAIRMENT_END_MS:
            raise GrandfatherDerivationError(
                "step observation time must advance within the closed interval"
            )

        positions = {position.vehicle_id: position for position in observation.positions}
        position_ids = tuple(sorted(positions))
        violations: list[GrandfatherViolation] = []
        transitions: list[GrandfatherTransition] = []
        if position_ids != observation.ledger_active_ids:
            differing = sorted(set(position_ids).symmetric_difference(
                observation.ledger_active_ids
            ))
            for vehicle_id in differing:
                violations.append(
                    GrandfatherViolation(
                        ViolationCode.ACTIVE_LEDGER_MISMATCH,
                        vehicle_id,
                    )
                )

        arrived = set(observation.arrived_ids)
        removed = set(observation.removed_ids)
        teleport_started = set(observation.teleport_started_ids)
        teleport_ended = set(observation.teleport_ended_ids)
        buffer_ids = set(observation.ledger_teleport_buffer_ids)
        for vehicle_id in sorted(arrived.intersection(removed)):
            violations.append(
                GrandfatherViolation(
                    ViolationCode.CONTRADICTORY_TERMINAL_EVENT,
                    vehicle_id,
                )
            )
        for vehicle_id in observation.removed_ids:
            violations.append(
                GrandfatherViolation(ViolationCode.REMOVED_VEHICLE, vehicle_id)
            )
        for vehicle_id in sorted(teleport_started.union(teleport_ended, buffer_ids)):
            violations.append(
                GrandfatherViolation(ViolationCode.TELEPORT_EVENT, vehicle_id)
            )

        next_statuses: list[GrandfatherStatus] = []
        for prior in self.statuses:
            vehicle_id = prior.grant.vehicle_id
            position = positions.get(vehicle_id)
            after = prior
            if prior.state is AuthorizationState.AUTHORIZATION_EXPIRED:
                next_statuses.append(prior)
                continue
            if vehicle_id in removed:
                after = _expire(
                    prior,
                    time_ms=observation.time_ms,
                    reason=ExpiryReason.REMOVED,
                )
            elif vehicle_id in teleport_started or vehicle_id in buffer_ids:
                after = _expire(
                    prior,
                    time_ms=observation.time_ms,
                    reason=ExpiryReason.TELEPORT_STARTED,
                )
            elif vehicle_id in arrived:
                after = _expire(
                    prior,
                    time_ms=observation.time_ms,
                    reason=ExpiryReason.ARRIVED,
                )
            elif position is None:
                after = _expire(
                    prior,
                    time_ms=observation.time_ms,
                    reason=ExpiryReason.UNEXPLAINED_DISAPPEARANCE,
                )
                violations.append(
                    GrandfatherViolation(
                        ViolationCode.UNEXPLAINED_DISAPPEARANCE,
                        vehicle_id,
                    )
                )
            elif position.vehicle_class != PASSENGER_CLASS:
                after = _expire(
                    prior,
                    time_ms=observation.time_ms,
                    reason=ExpiryReason.CLASS_DRIFT,
                )
                violations.append(
                    GrandfatherViolation(
                        ViolationCode.CLASS_DRIFT,
                        vehicle_id,
                        position.lane_id,
                    )
                )
            elif prior.state is AuthorizationState.ON_EXACT_VIA_AT_ONSET:
                if position.lane_id == prior.grant.exact_via_lane_id:
                    after = prior
                elif position.lane_id == prior.grant.authorized_affected_lane_id:
                    after = GrandfatherStatus(
                        prior.grant,
                        AuthorizationState.ON_AFFECTED_UNTIL_FIRST_EXIT,
                        1,
                    )
                else:
                    after = _expire(
                        prior,
                        time_ms=observation.time_ms,
                        reason=ExpiryReason.WRONG_NEXT_LANE,
                    )
            else:
                if position.lane_id == prior.grant.authorized_affected_lane_id:
                    after = GrandfatherStatus(
                        prior.grant,
                        AuthorizationState.ON_AFFECTED_UNTIL_FIRST_EXIT,
                        1,
                    )
                else:
                    after = _expire(
                        prior,
                        time_ms=observation.time_ms,
                        reason=ExpiryReason.FIRST_EXIT,
                    )
            if after != prior:
                transitions.append(
                    _transition(
                        observation.time_ms,
                        prior,
                        after,
                        None if position is None else position.lane_id,
                    )
                )
            next_statuses.append(after)

        status_by_id = {
            status.grant.vehicle_id: status for status in next_statuses
        }
        affected = set(self.mapping.affected_lane_ids)
        for position in observation.positions:
            if (
                position.vehicle_class != PASSENGER_CLASS
                or position.lane_id not in affected
            ):
                continue
            status = status_by_id.get(position.vehicle_id)
            authorized = (
                status is not None
                and status.state is not AuthorizationState.AUTHORIZATION_EXPIRED
                and status.affected_lane_entry_count == 1
                and status.grant.authorized_affected_lane_id == position.lane_id
            )
            if authorized:
                continue
            code = (
                ViolationCode.UNAUTHORIZED_PASSENGER_ENTRY
                if status is None
                else ViolationCode.GRANDFATHER_REENTRY
            )
            violations.append(
                GrandfatherViolation(code, position.vehicle_id, position.lane_id)
            )
            if status is not None:
                transitions.append(
                    _transition(
                        observation.time_ms,
                        status,
                        status,
                        position.lane_id,
                        reentry=True,
                        passed=False,
                    )
                )

        if observation.time_ms == IMPAIRMENT_END_MS:
            closed_statuses: list[GrandfatherStatus] = []
            for status in next_statuses:
                after = _expire(
                    status,
                    time_ms=observation.time_ms,
                    reason=ExpiryReason.RECOVERY_BOUNDARY,
                )
                if after != status:
                    position = positions.get(status.grant.vehicle_id)
                    transitions.append(
                        _transition(
                            observation.time_ms,
                            status,
                            after,
                            None if position is None else position.lane_id,
                        )
                    )
                closed_statuses.append(after)
            next_statuses = closed_statuses

        return StepDerivation(
            prior_tracker=self,
            observation=observation,
            raw_flush=raw_flush,
            next_statuses=tuple(
                sorted(next_statuses, key=lambda status: status.grant.vehicle_id)
            ),
            transitions=tuple(transitions),
            violations=_unique_violations(violations),
        )
