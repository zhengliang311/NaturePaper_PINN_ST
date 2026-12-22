"""Pure, fail-closed schedule for the T2 SUMO lane-event adapter.

This module describes requested TraCI mutations without importing or calling
TraCI.  It is a software contract only: speed-exposure labels are never road
capacity, saturation-flow, or lane-count estimates.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
from dataclasses import dataclass
from enum import Enum

from .model import _identifier, _identifier_tuple, _strict_nonnegative_int


ADAPTER_ID = "TRACI_PERMISSION_SPEED_EXPOSURE-v1.0.0"
REFERENCE_SUMO_SEMANTICS = "1.25.0"
PASSENGER_CLASS = "passenger"
EVENT_LANES = ("u_c_0", "u_c_1")
CAMPAIGN_BEGIN_MS = 0
EVENT_ONSET_MS = 1_500_000
IMPAIRMENT_END_MS = 2_400_000
RECOVERY_E50_MS = 2_550_000
RECOVERY_E75_MS = 2_700_000
RECOVERY_END_MS = 3_000_000
CAMPAIGN_END_MS = 4_500_000
TRANSITION_BOUNDARIES_MS = (
    EVENT_ONSET_MS,
    IMPAIRMENT_END_MS,
    RECOVERY_E50_MS,
    RECOVERY_E75_MS,
    RECOVERY_END_MS,
)


class PairMember(str, Enum):
    EVENT = "event"
    NO_EVENT = "no_event"


class Severity(str, Enum):
    PARTIAL_ONE_OF_TWO_LANES = "PARTIAL_ONE_OF_TWO_LANES"
    FULL_TWO_OF_TWO_LANES = "FULL_TWO_OF_TWO_LANES"


class EventStage(str, Enum):
    PRE_EVENT_BASELINE = "PRE_EVENT_BASELINE"
    INCIDENT_CLOSED = "INCIDENT_CLOSED"
    RECOVERY_E25 = "RECOVERY_E25"
    RECOVERY_E50 = "RECOVERY_E50"
    RECOVERY_E75 = "RECOVERY_E75"
    RESTORED_E100 = "RESTORED_E100"


class PermissionRole(str, Enum):
    EXACT_BASELINE = "exact_baseline"
    PASSENGER_DISALLOWED = "passenger_disallowed"


class MutationKind(str, Enum):
    SET_DISALLOWED = "setDisallowed"
    SET_ALLOWED = "setAllowed"
    SET_MAX_SPEED = "setMaxSpeed"


def _exact_enum(value: object, enum_type: type[Enum], *, name: str) -> Enum:
    if type(value) is not enum_type:
        raise TypeError(f"{name} must be an exact {enum_type.__name__}")
    return value


def _strict_positive_float(value: object, *, name: str) -> float:
    if type(value) is not float:
        raise TypeError(f"{name} must be an exact float")
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be finite and strictly positive")
    return value


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str or len(value) != 64:
        raise ValueError(f"{name} must be a lowercase SHA-256 hex string")
    if any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"{name} must be a lowercase SHA-256 hex string")
    return value


def ieee754_binary64_hex(value: float) -> str:
    """Return the canonical big-endian IEEE-754 binary64 byte string."""

    number = _strict_positive_float(value, name="value")
    return struct.pack(">d", number).hex()


@dataclass(frozen=True, slots=True, order=True)
class BaselineLaneState:
    lane_id: str
    allowed_classes: tuple[str, ...]
    disallowed_classes: tuple[str, ...]
    max_speed_mps: float

    def __post_init__(self) -> None:
        lane_id = _identifier(self.lane_id, name="lane_id")
        allowed = _identifier_tuple(
            self.allowed_classes,
            name="allowed_classes",
            allow_empty=True,
        )
        disallowed = _identifier_tuple(
            self.disallowed_classes,
            name="disallowed_classes",
            allow_empty=True,
        )
        speed = _strict_positive_float(self.max_speed_mps, name="max_speed_mps")
        overlap = set(allowed).intersection(disallowed)
        if overlap:
            raise ValueError(f"allowed and disallowed classes overlap: {sorted(overlap)!r}")
        passenger_allowed = (
            PASSENGER_CLASS not in disallowed
            and (not allowed or PASSENGER_CLASS in allowed)
        )
        if not passenger_allowed:
            raise ValueError("baseline must effectively allow passenger vehicles")
        object.__setattr__(self, "lane_id", lane_id)
        object.__setattr__(self, "allowed_classes", allowed)
        object.__setattr__(self, "disallowed_classes", disallowed)
        object.__setattr__(self, "max_speed_mps", speed)

    @property
    def max_speed_ieee754_hex(self) -> str:
        return ieee754_binary64_hex(self.max_speed_mps)

    @property
    def closure_disallowed_classes(self) -> tuple[str, ...]:
        return tuple(sorted({*self.disallowed_classes, PASSENGER_CLASS}))


@dataclass(frozen=True, slots=True)
class BaselineSnapshot:
    lanes: tuple[BaselineLaneState, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.lanes, tuple):
            raise TypeError("lanes must be a tuple")
        if any(type(lane) is not BaselineLaneState for lane in self.lanes):
            raise TypeError("lanes must contain exact BaselineLaneState objects")
        rebuilt = tuple(
            BaselineLaneState(
                lane.lane_id,
                lane.allowed_classes,
                lane.disallowed_classes,
                lane.max_speed_mps,
            )
            for lane in self.lanes
        )
        normalized = tuple(sorted(rebuilt, key=lambda lane: lane.lane_id))
        if tuple(lane.lane_id for lane in normalized) != EVENT_LANES:
            raise ValueError(f"baseline must contain exactly event lanes {EVENT_LANES!r}")
        object.__setattr__(self, "lanes", normalized)

    def for_lane(self, lane_id: str) -> BaselineLaneState:
        key = _identifier(lane_id, name="lane_id")
        for lane in self.lanes:
            if lane.lane_id == key:
                return lane
        raise KeyError(f"lane is absent from the event baseline: {key}")

    @property
    def state_sha256(self) -> str:
        payload = [
            {
                "allowed_classes": list(lane.allowed_classes),
                "disallowed_classes": list(lane.disallowed_classes),
                "lane_id": lane.lane_id,
                "max_speed_ieee754_binary64_hex": lane.max_speed_ieee754_hex,
            }
            for lane in self.lanes
        ]
        canonical = json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("ascii")
        return hashlib.sha256(canonical).hexdigest()


@dataclass(frozen=True, slots=True, order=True)
class ExpectedLaneState:
    lane_id: str
    permission_role: PermissionRole
    speed_multiplier_numerator: int
    speed_multiplier_denominator: int
    expected_allowed_classes: tuple[str, ...] | None
    expected_disallowed_classes: tuple[str, ...]
    expected_max_speed_mps: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "lane_id", _identifier(self.lane_id, name="lane_id"))
        _exact_enum(self.permission_role, PermissionRole, name="permission_role")
        numerator = _strict_nonnegative_int(
            self.speed_multiplier_numerator,
            name="speed_multiplier_numerator",
        )
        denominator = _strict_nonnegative_int(
            self.speed_multiplier_denominator,
            name="speed_multiplier_denominator",
        )
        if (
            denominator == 0
            or numerator == 0
            or numerator > denominator
            or math.gcd(numerator, denominator) != 1
        ):
            raise ValueError("speed multiplier must be canonical and in (0, 1]")
        allowed = self.expected_allowed_classes
        if allowed is not None:
            allowed = _identifier_tuple(
                allowed,
                name="expected_allowed_classes",
                allow_empty=True,
            )
        disallowed = _identifier_tuple(
            self.expected_disallowed_classes,
            name="expected_disallowed_classes",
            allow_empty=True,
        )
        speed = _strict_positive_float(
            self.expected_max_speed_mps,
            name="expected_max_speed_mps",
        )
        if allowed is not None:
            overlap = set(allowed).intersection(disallowed)
            if overlap:
                raise ValueError(
                    "expected allowed and disallowed classes must not overlap"
                )
        if self.permission_role is PermissionRole.PASSENGER_DISALLOWED:
            if allowed is not None or PASSENGER_CLASS not in disallowed:
                raise ValueError(
                    "passenger-disallowed expectation needs a wildcard allowed "
                    "oracle and passenger in expected_disallowed_classes"
                )
        elif allowed is None or PASSENGER_CLASS in disallowed or (
            allowed and PASSENGER_CLASS not in allowed
        ):
            raise ValueError("exact-baseline expectation must allow passenger")
        object.__setattr__(self, "speed_multiplier_numerator", numerator)
        object.__setattr__(self, "speed_multiplier_denominator", denominator)
        object.__setattr__(self, "expected_allowed_classes", allowed)
        object.__setattr__(self, "expected_disallowed_classes", disallowed)
        object.__setattr__(self, "expected_max_speed_mps", speed)

    @property
    def expected_max_speed_ieee754_hex(self) -> str:
        return ieee754_binary64_hex(self.expected_max_speed_mps)


@dataclass(frozen=True, slots=True, order=True)
class ObservedLaneState:
    """Canonical immediate TraCI readback for one event lane."""

    lane_id: str
    allowed_classes: tuple[str, ...]
    disallowed_classes: tuple[str, ...]
    max_speed_mps: float

    def __post_init__(self) -> None:
        lane_id = _identifier(self.lane_id, name="lane_id")
        if lane_id not in EVENT_LANES:
            raise ValueError(f"lane_id must be one of {EVENT_LANES!r}")
        allowed = _identifier_tuple(
            self.allowed_classes,
            name="allowed_classes",
            allow_empty=True,
        )
        disallowed = _identifier_tuple(
            self.disallowed_classes,
            name="disallowed_classes",
            allow_empty=True,
        )
        if set(allowed).intersection(disallowed):
            raise ValueError("observed allowed and disallowed classes overlap")
        speed = _strict_positive_float(self.max_speed_mps, name="max_speed_mps")
        object.__setattr__(self, "lane_id", lane_id)
        object.__setattr__(self, "allowed_classes", allowed)
        object.__setattr__(self, "disallowed_classes", disallowed)
        object.__setattr__(self, "max_speed_mps", speed)

    @property
    def passenger_effectively_allowed(self) -> bool:
        return (
            PASSENGER_CLASS not in self.disallowed_classes
            and (
                not self.allowed_classes
                or PASSENGER_CLASS in self.allowed_classes
            )
        )

    @property
    def max_speed_ieee754_hex(self) -> str:
        return ieee754_binary64_hex(self.max_speed_mps)


def assert_lane_state_matches(
    expected: ExpectedLaneState,
    observed: ObservedLaneState,
) -> None:
    """Fail unless immediate readback matches the frozen lane-state oracle."""

    if type(expected) is not ExpectedLaneState:
        raise TypeError("expected must be an exact ExpectedLaneState")
    if type(observed) is not ObservedLaneState:
        raise TypeError("observed must be an exact ObservedLaneState")
    rebuilt_expected = ExpectedLaneState(
        expected.lane_id,
        expected.permission_role,
        expected.speed_multiplier_numerator,
        expected.speed_multiplier_denominator,
        expected.expected_allowed_classes,
        expected.expected_disallowed_classes,
        expected.expected_max_speed_mps,
    )
    rebuilt_observed = ObservedLaneState(
        observed.lane_id,
        observed.allowed_classes,
        observed.disallowed_classes,
        observed.max_speed_mps,
    )
    if rebuilt_observed.lane_id != rebuilt_expected.lane_id:
        raise ValueError("observed lane id does not match expected lane id")
    if (
        rebuilt_expected.expected_allowed_classes is not None
        and rebuilt_observed.allowed_classes
        != rebuilt_expected.expected_allowed_classes
    ):
        raise ValueError("observed allowed classes do not match expectation")
    if (
        rebuilt_observed.disallowed_classes
        != rebuilt_expected.expected_disallowed_classes
    ):
        raise ValueError("observed disallowed classes do not match expectation")
    if (
        rebuilt_observed.max_speed_ieee754_hex
        != rebuilt_expected.expected_max_speed_ieee754_hex
    ):
        raise ValueError("observed max speed does not match bit-exact expectation")
    should_allow = (
        rebuilt_expected.permission_role is PermissionRole.EXACT_BASELINE
    )
    if rebuilt_observed.passenger_effectively_allowed is not should_allow:
        raise ValueError("observed effective passenger permission does not match")


@dataclass(frozen=True, slots=True)
class LaneMutation:
    lane_id: str
    kind: MutationKind
    class_argument: tuple[str, ...] | None = None
    speed_argument_mps: float | None = None

    def __post_init__(self) -> None:
        lane_id = _identifier(self.lane_id, name="lane_id")
        if lane_id not in EVENT_LANES:
            raise ValueError(f"lane_id must be one of {EVENT_LANES!r}")
        object.__setattr__(self, "lane_id", lane_id)
        _exact_enum(self.kind, MutationKind, name="kind")
        if self.kind is MutationKind.SET_MAX_SPEED:
            if self.class_argument is not None:
                raise ValueError("speed mutation must not carry a class argument")
            speed = _strict_positive_float(
                self.speed_argument_mps,
                name="speed_argument_mps",
            )
            object.__setattr__(self, "speed_argument_mps", speed)
            return
        if self.speed_argument_mps is not None:
            raise ValueError("permission mutation must not carry a speed argument")
        classes = _identifier_tuple(
            self.class_argument,
            name="class_argument",
            allow_empty=True,
        )
        object.__setattr__(self, "class_argument", classes)


@dataclass(frozen=True, slots=True)
class BoundaryPlan:
    time_ms: int
    pair_member: PairMember
    severity: Severity
    stage: EventStage
    baseline: BaselineSnapshot
    contract_sha256: str
    mutations: tuple[LaneMutation, ...]
    requires_update_best_lanes: bool

    def __post_init__(self) -> None:
        time_ms = _strict_nonnegative_int(self.time_ms, name="time_ms")
        if time_ms not in TRANSITION_BOUNDARIES_MS:
            raise ValueError("time_ms must be an exact frozen transition boundary")
        _exact_enum(self.pair_member, PairMember, name="pair_member")
        _exact_enum(self.severity, Severity, name="severity")
        _exact_enum(self.stage, EventStage, name="stage")
        if type(self.baseline) is not BaselineSnapshot:
            raise TypeError("baseline must be an exact BaselineSnapshot")
        baseline = BaselineSnapshot(self.baseline.lanes)
        contract_sha256 = _sha256_hex(
            self.contract_sha256,
            name="contract_sha256",
        )
        if type(self.requires_update_best_lanes) is not bool:
            raise TypeError("requires_update_best_lanes must be an exact bool")
        if not isinstance(self.mutations, tuple):
            raise TypeError("mutations must be a tuple")
        if any(type(item) is not LaneMutation for item in self.mutations):
            raise TypeError("mutations must contain exact LaneMutation objects")
        rebuilt = tuple(
            LaneMutation(
                item.lane_id,
                item.kind,
                item.class_argument,
                item.speed_argument_mps,
            )
            for item in self.mutations
        )
        if self.stage is not stage_at(time_ms):
            raise ValueError("stage does not match the frozen transition boundary")
        expected_mutations, expected_update = _derive_mutations(
            baseline,
            pair_member=self.pair_member,
            severity=self.severity,
            time_ms=time_ms,
        )
        if rebuilt != expected_mutations:
            raise ValueError("event boundary mutation arguments or order changed")
        if self.requires_update_best_lanes is not expected_update:
            raise ValueError("updateBestLanes flag changed from frozen schedule")
        object.__setattr__(self, "time_ms", time_ms)
        object.__setattr__(self, "baseline", baseline)
        object.__setattr__(self, "contract_sha256", contract_sha256)
        object.__setattr__(self, "mutations", rebuilt)

    @property
    def adapter_id(self) -> str:
        return ADAPTER_ID

    @property
    def baseline_state_sha256(self) -> str:
        return self.baseline.state_sha256

    @property
    def expected_post_states(self) -> tuple[ExpectedLaneState, ...]:
        return expected_lane_states(
            self.baseline,
            pair_member=self.pair_member,
            severity=self.severity,
            time_ms=self.time_ms,
        )

    @property
    def plan_sha256(self) -> str:
        payload = {
            "adapter_id": self.adapter_id,
            "baseline_state_sha256": self.baseline_state_sha256,
            "contract_sha256": self.contract_sha256,
            "expected_post_states": [
                {
                    "allowed_classes": (
                        None
                        if state.expected_allowed_classes is None
                        else list(state.expected_allowed_classes)
                    ),
                    "disallowed_classes": list(
                        state.expected_disallowed_classes
                    ),
                    "lane_id": state.lane_id,
                    "max_speed_ieee754_binary64_hex": (
                        state.expected_max_speed_ieee754_hex
                    ),
                    "permission_role": state.permission_role.value,
                }
                for state in self.expected_post_states
            ],
            "mutations": [
                {
                    "class_argument": (
                        None
                        if mutation.class_argument is None
                        else list(mutation.class_argument)
                    ),
                    "kind": mutation.kind.value,
                    "lane_id": mutation.lane_id,
                    "speed_argument_ieee754_binary64_hex": (
                        None
                        if mutation.speed_argument_mps is None
                        else ieee754_binary64_hex(mutation.speed_argument_mps)
                    ),
                }
                for mutation in self.mutations
            ],
            "pair_member": self.pair_member.value,
            "requires_update_best_lanes": self.requires_update_best_lanes,
            "severity": self.severity.value,
            "stage": self.stage.value,
            "time_ms": self.time_ms,
        }
        canonical = json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("ascii")
        return hashlib.sha256(canonical).hexdigest()

def affected_lanes(severity: Severity) -> tuple[str, ...]:
    _exact_enum(severity, Severity, name="severity")
    if severity is Severity.PARTIAL_ONE_OF_TWO_LANES:
        return ("u_c_1",)
    return EVENT_LANES


def stage_at(time_ms: int) -> EventStage:
    time_value = _strict_nonnegative_int(time_ms, name="time_ms")
    if time_value >= CAMPAIGN_END_MS:
        raise ValueError("time_ms is outside the left-closed campaign interval")
    if time_value < EVENT_ONSET_MS:
        return EventStage.PRE_EVENT_BASELINE
    if time_value < IMPAIRMENT_END_MS:
        return EventStage.INCIDENT_CLOSED
    if time_value < RECOVERY_E50_MS:
        return EventStage.RECOVERY_E25
    if time_value < RECOVERY_E75_MS:
        return EventStage.RECOVERY_E50
    if time_value < RECOVERY_END_MS:
        return EventStage.RECOVERY_E75
    return EventStage.RESTORED_E100


def state_stage_at(time_ms: int) -> EventStage:
    """Return the state at a campaign observation time, including 4500 s."""

    time_value = _strict_nonnegative_int(time_ms, name="time_ms")
    if time_value > CAMPAIGN_END_MS:
        raise ValueError("time_ms is after the campaign terminal observation")
    if time_value == CAMPAIGN_END_MS:
        return EventStage.RESTORED_E100
    return stage_at(time_value)


def _multiplier(stage: EventStage) -> tuple[int, int]:
    values = {
        EventStage.PRE_EVENT_BASELINE: (1, 1),
        EventStage.INCIDENT_CLOSED: (1, 1),
        EventStage.RECOVERY_E25: (1, 4),
        EventStage.RECOVERY_E50: (1, 2),
        EventStage.RECOVERY_E75: (3, 4),
        EventStage.RESTORED_E100: (1, 1),
    }
    return values[stage]


def _derive_mutations(
    baseline: BaselineSnapshot,
    *,
    pair_member: PairMember,
    severity: Severity,
    time_ms: int,
) -> tuple[tuple[LaneMutation, ...], bool]:
    if pair_member is PairMember.NO_EVENT:
        return (), False
    lanes = tuple(
        baseline.for_lane(lane_id)
        for lane_id in affected_lanes(severity)
    )
    if time_ms == EVENT_ONSET_MS:
        return (
            tuple(
                LaneMutation(
                    lane.lane_id,
                    MutationKind.SET_DISALLOWED,
                    class_argument=lane.closure_disallowed_classes,
                )
                for lane in lanes
            ),
            True,
        )

    stage = stage_at(time_ms)
    numerator, denominator = _multiplier(stage)
    mutations = tuple(
        LaneMutation(
            lane.lane_id,
            MutationKind.SET_MAX_SPEED,
            speed_argument_mps=(
                lane.max_speed_mps * numerator / denominator
            ),
        )
        for lane in lanes
    )
    if time_ms == IMPAIRMENT_END_MS:
        mutations += tuple(
            LaneMutation(
                lane.lane_id,
                MutationKind.SET_ALLOWED,
                class_argument=lane.allowed_classes,
            )
            for lane in lanes
        )
        return mutations, True
    return mutations, False


def expected_lane_states(
    baseline: BaselineSnapshot,
    *,
    pair_member: PairMember,
    severity: Severity,
    time_ms: int,
) -> tuple[ExpectedLaneState, ...]:
    if type(baseline) is not BaselineSnapshot:
        raise TypeError("baseline must be an exact BaselineSnapshot")
    member = _exact_enum(pair_member, PairMember, name="pair_member")
    level = _exact_enum(severity, Severity, name="severity")
    stage = state_stage_at(time_ms)
    impaired = set(affected_lanes(level)) if member is PairMember.EVENT else set()
    numerator, denominator = _multiplier(stage)
    result = []
    for lane in baseline.lanes:
        is_closed = lane.lane_id in impaired and stage is EventStage.INCIDENT_CLOSED
        is_recovery = lane.lane_id in impaired and stage in {
            EventStage.RECOVERY_E25,
            EventStage.RECOVERY_E50,
            EventStage.RECOVERY_E75,
        }
        lane_numerator, lane_denominator = (
            (numerator, denominator) if is_recovery else (1, 1)
        )
        role = (
            PermissionRole.PASSENGER_DISALLOWED
            if is_closed
            else PermissionRole.EXACT_BASELINE
        )
        result.append(
            ExpectedLaneState(
                lane_id=lane.lane_id,
                permission_role=role,
                speed_multiplier_numerator=lane_numerator,
                speed_multiplier_denominator=lane_denominator,
                expected_allowed_classes=(
                    None if is_closed else lane.allowed_classes
                ),
                expected_disallowed_classes=(
                    lane.closure_disallowed_classes
                    if is_closed
                    else lane.disallowed_classes
                ),
                expected_max_speed_mps=(
                    lane.max_speed_mps * lane_numerator / lane_denominator
                ),
            )
        )
    return tuple(result)


def boundary_plan(
    baseline: BaselineSnapshot,
    *,
    contract_sha256: str,
    pair_member: PairMember,
    severity: Severity,
    time_ms: int,
) -> BoundaryPlan:
    if type(baseline) is not BaselineSnapshot:
        raise TypeError("baseline must be an exact BaselineSnapshot")
    member = _exact_enum(pair_member, PairMember, name="pair_member")
    level = _exact_enum(severity, Severity, name="severity")
    boundary = _strict_nonnegative_int(time_ms, name="time_ms")
    if boundary not in TRANSITION_BOUNDARIES_MS:
        raise ValueError("time_ms must be an exact frozen transition boundary")
    contract_hash = _sha256_hex(contract_sha256, name="contract_sha256")
    stage = stage_at(boundary)
    mutations, update_best_lanes = _derive_mutations(
        baseline,
        pair_member=member,
        severity=level,
        time_ms=boundary,
    )
    return BoundaryPlan(
        time_ms=boundary,
        pair_member=member,
        severity=level,
        stage=stage,
        baseline=baseline,
        contract_sha256=contract_hash,
        mutations=mutations,
        requires_update_best_lanes=update_best_lanes,
    )
