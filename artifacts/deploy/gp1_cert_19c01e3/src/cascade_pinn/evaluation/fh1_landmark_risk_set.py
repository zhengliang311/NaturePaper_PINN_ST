"""Non-authorizing F-H1 issue-time landmark risk-set records.

This module closes only the prospective accounting boundary.  It binds an
immutable issue-time record snapshot, transports independent three-state
eligibility and issue-time cascade assessments, and derives one deterministic
landmark disposition per screened road-supply-loss event.  It does not infer an
issue-time cascade state, evaluate a follow-up spillback endpoint, compute a
score, freeze a scientific policy, or authorize confirmatory use.

In particular, ``IssueTimeCascadeState`` is intentionally distinct from the
follow-up ``EndpointState`` in :mod:`spillback_endpoint`.  This module neither
imports nor accepts a follow-up endpoint assessment.  Later outcomes therefore
have no path into landmark construction.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

POLICY_SCHEMA_VERSION: Final = "FH1-LANDMARK-CANDIDATE-POLICY-v0.1"
SCREENED_MANIFEST_SCHEMA_VERSION: Final = "FH1-SCREENED-EVENT-MANIFEST-v0.1"
SNAPSHOT_SCHEMA_VERSION: Final = "FH1-ISSUE-TIME-SNAPSHOT-v0.1"
ELIGIBILITY_SCHEMA_VERSION: Final = "FH1-ELIGIBILITY-ASSESSMENT-v0.1"
ISSUE_STATE_SCHEMA_VERSION: Final = "FH1-ISSUE-TIME-CASCADE-ASSESSMENT-v0.1"
PROSPECTIVE_RULES_SCHEMA_VERSION: Final = "FH1-PROSPECTIVE-RULES-ASSESSMENT-v0.1"
TECHNICAL_FAILURE_SCHEMA_VERSION: Final = "FH1-ASSESSMENT-TECHNICAL-FAILURE-v0.1"
LANDMARK_RECORD_SCHEMA_VERSION: Final = "FH1-LANDMARK-RISK-SET-RECORD-v0.1"
LANDMARK_MANIFEST_SCHEMA_VERSION: Final = "FH1-LANDMARK-RISK-SET-MANIFEST-v0.1"

CANDIDATE_POLICY_STATUS: Final = "DRAFT_CANDIDATE_NOT_FROZEN"
MAX_SCREENED_EVENTS: Final = 1_000_000
MAX_SNAPSHOT_RECORDS: Final = 100_000
MAX_REASON_CODES: Final = 256

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_PERSISTENT_REASON_CODES: Final = (
    "CROSS_EVENT_EVIDENCE_LINEAGE_NOT_AUDITED",
    "EXTERNAL_EVIDENCE_AND_ADJUDICATION_NOT_VERIFIED",
    "ISSUE_AT_DERIVATION_RULE_NOT_IMPLEMENTED",
    "ISSUE_TIME_CLASSIFIER_NOT_IMPLEMENTED",
    "ISSUE_TIME_ORIGIN_BINDING_NOT_IMPLEMENTED",
    "LANDMARK_POLICY_DRAFT_CANDIDATE_NOT_FROZEN",
    "LATEST_AVAILABLE_VERSION_SELECTION_NOT_EXTERNALLY_VERIFIED",
    "OUTCOME_BLINDING_NOT_VERIFIED",
    "PARENT_EVENT_CLUSTER_ASSIGNMENT_NOT_EXTERNALLY_VERIFIED",
    "RESEARCH_AND_CONFIRMATORY_USE_NOT_AUTHORIZED",
    "SCREENED_EVENT_ROSTER_COMPLETENESS_NOT_EXTERNALLY_VERIFIED",
    "SNAPSHOT_ROSTER_COMPLETENESS_NOT_EXTERNALLY_VERIFIED",
)
_AUTHORITY_FLAGS: Final = MappingProxyType(
    {
        "confirmatory_use_authorized": False,
        "cross_event_evidence_lineage_audited": False,
        "external_evidence_verified": False,
        "formal_eligibility_adjudication": False,
        "formal_issue_time_adjudication": False,
        "issue_at_derivation_verified": False,
        "issue_time_classifier_frozen": False,
        "issue_time_origin_binding_verified": False,
        "latest_available_version_selection_verified": False,
        "outcome_blinding_verified": False,
        "parent_event_cluster_assignment_verified": False,
        "research_use_authorized": False,
        "risk_set_frozen": False,
        "screened_event_roster_completeness_verified": False,
        "scientific_claim_established": False,
        "snapshot_roster_completeness_verified": False,
    }
)

_POLICY_PROVENANCE = object()
_SCREENED_MANIFEST_PROVENANCE = object()
_SNAPSHOT_PROVENANCE = object()
_ELIGIBILITY_PROVENANCE = object()
_ISSUE_STATE_PROVENANCE = object()
_PROSPECTIVE_RULES_PROVENANCE = object()
_TECHNICAL_FAILURE_PROVENANCE = object()
_LANDMARK_RECORD_PROVENANCE = object()
_LANDMARK_MANIFEST_PROVENANCE = object()


class LandmarkRiskSetError(ValueError):
    """Raised when a landmark record or one of its bindings fails closed."""


class _ExplicitState(StrEnum):
    """Prevent scientific and technical states from acting as booleans."""

    def __bool__(self) -> bool:
        raise TypeError(f"{type(self).__name__} has no implicit truth value")


class EligibilityState(_ExplicitState):
    """Independent event-population eligibility; never an endpoint state."""

    ELIGIBLE = "ELIGIBLE"
    INELIGIBLE = "INELIGIBLE"
    UNKNOWN = "UNKNOWN"


class IssueTimeCascadeState(_ExplicitState):
    """Cascade prevalence at issue time; never a follow-up endpoint state."""

    PRESENT = "PRESENT"
    ABSENT = "ABSENT"
    UNKNOWN = "UNKNOWN"


class ProspectiveRulesState(_ExplicitState):
    """Other prospectively specified landmark requirements."""

    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class LandmarkDisposition(_ExplicitState):
    """Mutually exclusive event-flow disposition at the issue-time landmark."""

    ADMITTED = "ADMITTED"
    EXCLUDED_PREVALENT_CASCADE = "EXCLUDED_PREVALENT_CASCADE"
    LANDMARK_STATE_UNKNOWN_HOLD = "LANDMARK_STATE_UNKNOWN_HOLD"
    OTHER_PROSPECTIVE_RULE_FAILED = "OTHER_PROSPECTIVE_RULE_FAILED"
    OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD = "OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD"
    SCREENED_ELIGIBILITY_UNKNOWN = "SCREENED_ELIGIBILITY_UNKNOWN"
    SCREENED_INELIGIBLE = "SCREENED_INELIGIBLE"
    TECHNICAL_HOLD = "TECHNICAL_HOLD"


class AssessmentStage(_ExplicitState):
    ELIGIBILITY = "ELIGIBILITY"
    ISSUE_TIME_CASCADE = "ISSUE_TIME_CASCADE"
    OTHER_PROSPECTIVE_RULES = "OTHER_PROSPECTIVE_RULES"


class TechnicalFailureKind(_ExplicitState):
    MISSING = "MISSING"
    INVALID = "INVALID"


class AssessmentStatus(_ExplicitState):
    VALID = "VALID"
    MISSING = "MISSING"
    INVALID = "INVALID"
    NOT_REQUIRED = "NOT_REQUIRED"


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise LandmarkRiskSetError(f"{name} is not a safe identifier")
    return value


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise LandmarkRiskSetError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _exact_int(
    value: object,
    *,
    name: str,
    minimum: int = 0,
    maximum: int | None = None,
) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if value < minimum or (maximum is not None and value > maximum):
        raise LandmarkRiskSetError(f"{name} is outside its allowed bounds")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact boolean")
    return value


def _aware_utc(value: object, *, name: str) -> datetime:
    if type(value) is not datetime:
        raise TypeError(f"{name} must be an exact datetime")
    if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
        raise LandmarkRiskSetError(f"{name} must be timezone-aware UTC")
    return value.astimezone(UTC)


def _time_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object, *, name: str) -> datetime:
    if type(value) is not str or not value.endswith("Z"):
        raise LandmarkRiskSetError(f"{name} is not a canonical UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise LandmarkRiskSetError(f"{name} is not a canonical UTC timestamp") from exc
    parsed = _aware_utc(parsed, name=name)
    if _time_text(parsed) != value:
        raise LandmarkRiskSetError(f"{name} is not a canonical UTC timestamp")
    return parsed


def _canonical_bytes(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _exact_keys(payload: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(payload) is not dict or set(payload) != expected:
        raise LandmarkRiskSetError(f"{name} has an unexpected schema")
    return payload


def _strict_internal_payload(
    artifact: object,
    *,
    exact_type: type,
    provenance: object,
    digest_slot: str,
    name: str,
) -> dict[str, Any]:
    if type(artifact) is not exact_type:
        raise TypeError(f"{name} must have exact type {exact_type.__name__}")
    if getattr(artifact, "_provenance", None) is not provenance:
        raise LandmarkRiskSetError(f"{name} was not factory-issued")
    raw = getattr(artifact, "_canonical_bytes", None)
    digest = getattr(artifact, digest_slot, None)
    if type(raw) is not bytes or type(digest) is not str:
        raise LandmarkRiskSetError(f"{name} sealed fields are incomplete")
    if _sha256(raw) != digest:
        raise LandmarkRiskSetError(f"{name} digest does not bind its canonical bytes")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LandmarkRiskSetError(f"{name} canonical bytes are invalid") from exc
    if _canonical_bytes(payload) != raw:
        raise LandmarkRiskSetError(f"{name} bytes are not canonical JSON")
    if type(payload) is not dict:
        raise LandmarkRiskSetError(f"{name} payload must be an object")
    return payload


def _reason_codes(values: object, *, name: str) -> tuple[str, ...]:
    if type(values) is not tuple:
        raise TypeError(f"{name} must be an immutable tuple")
    if len(values) > MAX_REASON_CODES:
        raise LandmarkRiskSetError(f"{name} exceeds the reason-code cap")
    checked = tuple(_identifier(value, name=f"{name} item") for value in values)
    if len(set(checked)) != len(checked):
        raise LandmarkRiskSetError(f"{name} contains duplicate reason codes")
    return tuple(sorted(checked))


def _checked_wire_reasons(values: object, *, name: str) -> tuple[str, ...]:
    if type(values) is not list or len(values) > MAX_REASON_CODES + len(_PERSISTENT_REASON_CODES):
        raise LandmarkRiskSetError(f"{name} must be a bounded array")
    checked = tuple(_identifier(value, name=f"{name} item") for value in values)
    if checked != tuple(sorted(set(checked))):
        raise LandmarkRiskSetError(f"{name} must be sorted and unique")
    if not set(_PERSISTENT_REASON_CODES).issubset(checked):
        raise LandmarkRiskSetError(f"{name} omits persistent non-authority reasons")
    return checked


def _checked_persistent_only_reasons(values: object, *, name: str) -> tuple[str, ...]:
    checked = _checked_wire_reasons(values, name=name)
    if checked != _PERSISTENT_REASON_CODES:
        raise LandmarkRiskSetError(f"{name} must contain exactly the persistent limitations")
    return checked


def _checked_authority(value: object) -> dict[str, Any]:
    authority = _exact_keys(value, set(_AUTHORITY_FLAGS), name="authority flags")
    if any(type(item) is not bool for item in authority.values()):
        raise LandmarkRiskSetError("authority flags must be exact booleans")
    if authority != dict(_AUTHORITY_FLAGS):
        raise LandmarkRiskSetError("all authority flags must remain false")
    return authority


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


@dataclass(frozen=True, slots=True)
class ScreenedEvent:
    """One event in the complete screened-event roster."""

    event_id: str
    parent_event_cluster_id: str
    screening_record_sha256: str

    def __post_init__(self) -> None:
        _identifier(self.event_id, name="screened event id")
        _identifier(self.parent_event_cluster_id, name="parent event cluster id")
        _sha256_hex(self.screening_record_sha256, name="screening record digest")

    @property
    def entry_sha256(self) -> str:
        return _sha256(_canonical_bytes(_screened_event_payload(self)))


@dataclass(frozen=True, slots=True)
class ImmutableIssueTimeRecord:
    """Metadata commitment for one immutable record version available at issue time."""

    record_id: str
    logical_observation_id: str
    revision_sequence: int
    record_sha256: str
    measurement_at: datetime
    received_at: datetime
    available_at: datetime
    event_at: datetime | None = None

    def __post_init__(self) -> None:
        _identifier(self.record_id, name="record id")
        _identifier(self.logical_observation_id, name="logical observation id")
        _exact_int(self.revision_sequence, name="revision sequence", maximum=2**31 - 1)
        _sha256_hex(self.record_sha256, name="record digest")
        measurement = _aware_utc(self.measurement_at, name="measurement_at")
        received = _aware_utc(self.received_at, name="received_at")
        available = _aware_utc(self.available_at, name="available_at")
        if not measurement <= received <= available:
            raise LandmarkRiskSetError(
                "record clocks must satisfy measurement_at <= received_at <= available_at"
            )
        if self.event_at is not None:
            event = _aware_utc(self.event_at, name="event_at")
            if event > received:
                raise LandmarkRiskSetError("event_at must not follow received_at")


def _screened_event_payload(event: ScreenedEvent) -> dict[str, str]:
    if type(event) is not ScreenedEvent:
        raise TypeError("screened events must have exact type ScreenedEvent")
    ScreenedEvent.__post_init__(event)
    return {
        "event_id": event.event_id,
        "parent_event_cluster_id": event.parent_event_cluster_id,
        "screening_record_sha256": event.screening_record_sha256,
    }


def _record_payload(record: ImmutableIssueTimeRecord) -> dict[str, Any]:
    if type(record) is not ImmutableIssueTimeRecord:
        raise TypeError("snapshot records must have exact type ImmutableIssueTimeRecord")
    ImmutableIssueTimeRecord.__post_init__(record)
    return {
        "available_at": _time_text(record.available_at),
        "event_at": None if record.event_at is None else _time_text(record.event_at),
        "logical_observation_id": record.logical_observation_id,
        "measurement_at": _time_text(record.measurement_at),
        "received_at": _time_text(record.received_at),
        "record_id": record.record_id,
        "record_sha256": record.record_sha256,
        "revision_sequence": record.revision_sequence,
    }


def _record_from_payload(payload: object) -> ImmutableIssueTimeRecord:
    row = _exact_keys(
        payload,
        {
            "available_at",
            "event_at",
            "logical_observation_id",
            "measurement_at",
            "received_at",
            "record_id",
            "record_sha256",
            "revision_sequence",
        },
        name="snapshot record",
    )
    event_at = row["event_at"]
    return ImmutableIssueTimeRecord(
        record_id=row["record_id"],
        logical_observation_id=row["logical_observation_id"],
        revision_sequence=row["revision_sequence"],
        record_sha256=row["record_sha256"],
        measurement_at=_parse_time(row["measurement_at"], name="record.measurement_at"),
        received_at=_parse_time(row["received_at"], name="record.received_at"),
        available_at=_parse_time(row["available_at"], name="record.available_at"),
        event_at=(None if event_at is None else _parse_time(event_at, name="record.event_at")),
    )


class LandmarkCandidatePolicy(_FactoryArtifact):
    """Explicitly candidate and unfrozen landmark accounting policy."""

    __slots__ = ("_canonical_bytes", "_policy_sha256", "_provenance")

    @property
    def policy_sha256(self) -> str:
        _validated_policy_payload(self)
        return self._policy_sha256

    @property
    def policy_id(self) -> str:
        return str(_validated_policy_payload(self)["policy_id"])

    @property
    def frozen(self) -> bool:
        _validated_policy_payload(self)
        return False

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_policy_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_policy_payload(self)["reason_codes"])

    def canonical_json_bytes(self) -> bytes:
        _validated_policy_payload(self)
        return bytes(self._canonical_bytes)


def _validated_policy_payload(policy: LandmarkCandidatePolicy) -> dict[str, Any]:
    payload = _strict_internal_payload(
        policy,
        exact_type=LandmarkCandidatePolicy,
        provenance=_POLICY_PROVENANCE,
        digest_slot="_policy_sha256",
        name="landmark candidate policy",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "candidate",
            "frozen",
            "issue_time_unknown_action",
            "policy_id",
            "policy_source_sha256",
            "reason_codes",
            "schema_version",
            "status",
        },
        name="landmark candidate policy",
    )
    if payload["schema_version"] != POLICY_SCHEMA_VERSION:
        raise LandmarkRiskSetError("unsupported landmark-policy schema")
    _identifier(payload["policy_id"], name="policy id")
    _sha256_hex(payload["policy_source_sha256"], name="policy source digest")
    _checked_persistent_only_reasons(payload["reason_codes"], name="policy reason codes")
    if payload["status"] != CANDIDATE_POLICY_STATUS:
        raise LandmarkRiskSetError("landmark policy must remain an unfrozen candidate")
    if _exact_bool(payload["candidate"], name="policy candidate") is not True:
        raise LandmarkRiskSetError("landmark policy must remain candidate")
    if _exact_bool(payload["frozen"], name="policy frozen") is not False:
        raise LandmarkRiskSetError("landmark policy must remain unfrozen")
    if payload["issue_time_unknown_action"] != "HOLD_NOT_ADMITTED":
        raise LandmarkRiskSetError("issue-time UNKNOWN must fail closed")
    _checked_authority(payload["authority"])
    return payload


def build_landmark_candidate_policy(
    *, policy_id: str, policy_source_sha256: str
) -> LandmarkCandidatePolicy:
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "candidate": True,
        "frozen": False,
        "issue_time_unknown_action": "HOLD_NOT_ADMITTED",
        "policy_id": _identifier(policy_id, name="policy id"),
        "policy_source_sha256": _sha256_hex(policy_source_sha256, name="policy source digest"),
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "schema_version": POLICY_SCHEMA_VERSION,
        "status": CANDIDATE_POLICY_STATUS,
    }
    policy = object.__new__(LandmarkCandidatePolicy)
    raw = _canonical_bytes(payload)
    object.__setattr__(policy, "_canonical_bytes", raw)
    object.__setattr__(policy, "_policy_sha256", _sha256(raw))
    object.__setattr__(policy, "_provenance", _POLICY_PROVENANCE)
    _validated_policy_payload(policy)
    return policy


class ScreenedEventManifest(_FactoryArtifact):
    """Complete canonical roster against which omission is detected."""

    __slots__ = ("_canonical_bytes", "_manifest_sha256", "_provenance")

    @property
    def manifest_sha256(self) -> str:
        _validated_screened_manifest_payload(self)
        return self._manifest_sha256

    @property
    def events(self) -> tuple[ScreenedEvent, ...]:
        payload = _validated_screened_manifest_payload(self)
        return tuple(
            ScreenedEvent(
                event_id=row["event_id"],
                parent_event_cluster_id=row["parent_event_cluster_id"],
                screening_record_sha256=row["screening_record_sha256"],
            )
            for row in payload["events"]
        )

    @property
    def event_count(self) -> int:
        return len(_validated_screened_manifest_payload(self)["events"])

    @property
    def parent_event_cluster_count(self) -> int:
        return int(_validated_screened_manifest_payload(self)["parent_event_cluster_count"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_screened_manifest_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_screened_manifest_payload(self)["reason_codes"])

    def canonical_json_bytes(self) -> bytes:
        _validated_screened_manifest_payload(self)
        return bytes(self._canonical_bytes)


def _validated_screened_manifest_payload(manifest: ScreenedEventManifest) -> dict[str, Any]:
    payload = _strict_internal_payload(
        manifest,
        exact_type=ScreenedEventManifest,
        provenance=_SCREENED_MANIFEST_PROVENANCE,
        digest_slot="_manifest_sha256",
        name="screened-event manifest",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "event_count",
            "events",
            "parent_event_cluster_count",
            "reason_codes",
            "schema_version",
        },
        name="screened-event manifest",
    )
    if payload["schema_version"] != SCREENED_MANIFEST_SCHEMA_VERSION:
        raise LandmarkRiskSetError("unsupported screened-event manifest schema")
    rows = payload["events"]
    if type(rows) is not list or not rows or len(rows) > MAX_SCREENED_EVENTS:
        raise LandmarkRiskSetError("screened-event roster must be non-empty and bounded")
    rebuilt = []
    for row in rows:
        checked = _exact_keys(
            row,
            {"event_id", "parent_event_cluster_id", "screening_record_sha256"},
            name="screened-event row",
        )
        rebuilt.append(
            _screened_event_payload(
                ScreenedEvent(
                    event_id=checked["event_id"],
                    parent_event_cluster_id=checked["parent_event_cluster_id"],
                    screening_record_sha256=checked["screening_record_sha256"],
                )
            )
        )
    if rebuilt != sorted(rebuilt, key=lambda row: row["event_id"]):
        raise LandmarkRiskSetError("screened events are not in canonical order")
    if len({row["event_id"] for row in rebuilt}) != len(rebuilt):
        raise LandmarkRiskSetError("duplicate screened event id")
    if len({row["screening_record_sha256"] for row in rebuilt}) != len(rebuilt):
        raise LandmarkRiskSetError(
            "duplicate screening record digest cannot represent distinct screened events"
        )
    event_count = _exact_int(
        payload["event_count"], name="screened event count", maximum=MAX_SCREENED_EVENTS
    )
    cluster_count = _exact_int(
        payload["parent_event_cluster_count"],
        name="screened parent-cluster count",
        maximum=MAX_SCREENED_EVENTS,
    )
    if event_count != len(rebuilt):
        raise LandmarkRiskSetError("screened event count drifted")
    if cluster_count != len({row["parent_event_cluster_id"] for row in rebuilt}):
        raise LandmarkRiskSetError("screened parent-cluster count drifted")
    _checked_persistent_only_reasons(payload["reason_codes"], name="screened-manifest reason codes")
    _checked_authority(payload["authority"])
    return payload


def build_screened_event_manifest(events: tuple[ScreenedEvent, ...]) -> ScreenedEventManifest:
    if type(events) is not tuple:
        raise TypeError("events must be an immutable tuple")
    if not events or len(events) > MAX_SCREENED_EVENTS:
        raise LandmarkRiskSetError("screened-event roster must be non-empty and bounded")
    rows = [_screened_event_payload(event) for event in events]
    if len({row["event_id"] for row in rows}) != len(rows):
        raise LandmarkRiskSetError("duplicate screened event id")
    if len({row["screening_record_sha256"] for row in rows}) != len(rows):
        raise LandmarkRiskSetError(
            "duplicate screening record digest cannot represent distinct screened events"
        )
    rows.sort(key=lambda row: row["event_id"])
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "event_count": len(rows),
        "events": rows,
        "parent_event_cluster_count": len({row["parent_event_cluster_id"] for row in rows}),
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "schema_version": SCREENED_MANIFEST_SCHEMA_VERSION,
    }
    manifest = object.__new__(ScreenedEventManifest)
    raw = _canonical_bytes(payload)
    object.__setattr__(manifest, "_canonical_bytes", raw)
    object.__setattr__(manifest, "_manifest_sha256", _sha256(raw))
    object.__setattr__(manifest, "_provenance", _SCREENED_MANIFEST_PROVENANCE)
    _validated_screened_manifest_payload(manifest)
    return manifest


class IssueTimeSnapshot(_FactoryArtifact):
    """Sealed metadata-only roster of immutable records available by issue time."""

    __slots__ = ("_canonical_bytes", "_provenance", "_snapshot_sha256")

    @property
    def snapshot_sha256(self) -> str:
        _validated_snapshot_payload(self)
        return self._snapshot_sha256

    @property
    def event_id(self) -> str:
        return str(_validated_snapshot_payload(self)["event_id"])

    @property
    def parent_event_cluster_id(self) -> str:
        return str(_validated_snapshot_payload(self)["parent_event_cluster_id"])

    @property
    def screened_event_sha256(self) -> str:
        return str(_validated_snapshot_payload(self)["screened_event_sha256"])

    @property
    def issue_at(self) -> datetime:
        return _parse_time(_validated_snapshot_payload(self)["issue_at"], name="issue_at")

    @property
    def records(self) -> tuple[ImmutableIssueTimeRecord, ...]:
        return tuple(
            _record_from_payload(row) for row in _validated_snapshot_payload(self)["records"]
        )

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_snapshot_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_snapshot_payload(self)["reason_codes"])

    def canonical_json_bytes(self) -> bytes:
        _validated_snapshot_payload(self)
        return bytes(self._canonical_bytes)


def _validated_snapshot_payload(snapshot: IssueTimeSnapshot) -> dict[str, Any]:
    payload = _strict_internal_payload(
        snapshot,
        exact_type=IssueTimeSnapshot,
        provenance=_SNAPSHOT_PROVENANCE,
        digest_slot="_snapshot_sha256",
        name="issue-time snapshot",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "event_id",
            "issue_at",
            "parent_event_cluster_id",
            "reason_codes",
            "records",
            "schema_version",
            "screened_event_sha256",
        },
        name="issue-time snapshot",
    )
    if payload["schema_version"] != SNAPSHOT_SCHEMA_VERSION:
        raise LandmarkRiskSetError("unsupported issue-time snapshot schema")
    _identifier(payload["event_id"], name="snapshot event id")
    _identifier(payload["parent_event_cluster_id"], name="snapshot parent cluster id")
    _sha256_hex(payload["screened_event_sha256"], name="screened event digest")
    issue_at = _parse_time(payload["issue_at"], name="snapshot issue_at")
    rows = payload["records"]
    if type(rows) is not list or len(rows) > MAX_SNAPSHOT_RECORDS:
        raise LandmarkRiskSetError("snapshot record roster must be a bounded array")
    rebuilt = [_record_payload(_record_from_payload(row)) for row in rows]

    def key(row: dict[str, Any]) -> tuple[str, int, str]:
        return (
            row["logical_observation_id"],
            row["revision_sequence"],
            row["record_id"],
        )

    if rebuilt != sorted(rebuilt, key=key):
        raise LandmarkRiskSetError("snapshot records are not in canonical order")
    if len({row["record_id"] for row in rebuilt}) != len(rebuilt):
        raise LandmarkRiskSetError("duplicate snapshot record id")
    if len({row["record_sha256"] for row in rebuilt}) != len(rebuilt):
        raise LandmarkRiskSetError(
            "duplicate immutable record digest cannot represent distinct snapshot records"
        )
    if len({row["logical_observation_id"] for row in rebuilt}) != len(rebuilt):
        raise LandmarkRiskSetError(
            "snapshot must select exactly one available version per logical observation"
        )
    for row in rebuilt:
        times = (
            _parse_time(row["measurement_at"], name="record.measurement_at"),
            _parse_time(row["received_at"], name="record.received_at"),
            _parse_time(row["available_at"], name="record.available_at"),
        )
        event_at = row["event_at"]
        if any(value > issue_at for value in times):
            raise LandmarkRiskSetError("snapshot contains a post-issue record clock")
        if event_at is not None and _parse_time(event_at, name="record.event_at") > issue_at:
            raise LandmarkRiskSetError("snapshot contains a post-issue event clock")
    _checked_persistent_only_reasons(payload["reason_codes"], name="snapshot reason codes")
    _checked_authority(payload["authority"])
    return payload


def build_issue_time_snapshot(
    screened_event: ScreenedEvent,
    *,
    issue_at: datetime,
    records: tuple[ImmutableIssueTimeRecord, ...],
) -> IssueTimeSnapshot:
    event_payload = _screened_event_payload(screened_event)
    issue_at = _aware_utc(issue_at, name="issue_at")
    if type(records) is not tuple:
        raise TypeError("records must be an immutable tuple")
    if len(records) > MAX_SNAPSHOT_RECORDS:
        raise LandmarkRiskSetError("snapshot record cap exceeded")
    rows = [_record_payload(record) for record in records]
    if len({row["record_id"] for row in rows}) != len(rows):
        raise LandmarkRiskSetError("duplicate snapshot record id")
    if len({row["record_sha256"] for row in rows}) != len(rows):
        raise LandmarkRiskSetError(
            "duplicate immutable record digest cannot represent distinct snapshot records"
        )
    if len({row["logical_observation_id"] for row in rows}) != len(rows):
        raise LandmarkRiskSetError(
            "snapshot must select exactly one available version per logical observation"
        )
    for record in records:
        clocks = (record.measurement_at, record.received_at, record.available_at)
        if any(value > issue_at for value in clocks):
            raise LandmarkRiskSetError("snapshot accepts only records available by issue_at")
        if record.event_at is not None and record.event_at > issue_at:
            raise LandmarkRiskSetError("snapshot accepts only event_at values by issue_at")
    rows.sort(
        key=lambda row: (
            row["logical_observation_id"],
            row["revision_sequence"],
            row["record_id"],
        )
    )
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "event_id": event_payload["event_id"],
        "issue_at": _time_text(issue_at),
        "parent_event_cluster_id": event_payload["parent_event_cluster_id"],
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "records": rows,
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "screened_event_sha256": screened_event.entry_sha256,
    }
    snapshot = object.__new__(IssueTimeSnapshot)
    raw = _canonical_bytes(payload)
    object.__setattr__(snapshot, "_canonical_bytes", raw)
    object.__setattr__(snapshot, "_snapshot_sha256", _sha256(raw))
    object.__setattr__(snapshot, "_provenance", _SNAPSHOT_PROVENANCE)
    _validated_snapshot_payload(snapshot)
    return snapshot


class EligibilityAssessment(_FactoryArtifact):
    """Transport for an independent eligibility tri-state; no truth is inferred here."""

    __slots__ = ("_assessment_sha256", "_canonical_bytes", "_provenance")

    @property
    def assessment_sha256(self) -> str:
        _validated_eligibility_payload(self)
        return self._assessment_sha256

    @property
    def state(self) -> EligibilityState:
        return EligibilityState(_validated_eligibility_payload(self)["state"])

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_eligibility_payload(self)["reason_codes"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_eligibility_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    def canonical_json_bytes(self) -> bytes:
        _validated_eligibility_payload(self)
        return bytes(self._canonical_bytes)


class IssueTimeCascadeAssessment(_FactoryArtifact):
    """Transport for issue-time PRESENT/ABSENT/UNKNOWN, not a follow-up endpoint."""

    __slots__ = ("_assessment_sha256", "_canonical_bytes", "_provenance")

    @property
    def assessment_sha256(self) -> str:
        _validated_issue_state_payload(self)
        return self._assessment_sha256

    @property
    def state(self) -> IssueTimeCascadeState:
        return IssueTimeCascadeState(_validated_issue_state_payload(self)["state"])

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_issue_state_payload(self)["reason_codes"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_issue_state_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    def canonical_json_bytes(self) -> bytes:
        _validated_issue_state_payload(self)
        return bytes(self._canonical_bytes)


class ProspectiveRulesAssessment(_FactoryArtifact):
    """Transport for all other prospectively specified admission requirements."""

    __slots__ = ("_assessment_sha256", "_canonical_bytes", "_provenance")

    @property
    def assessment_sha256(self) -> str:
        _validated_prospective_rules_payload(self)
        return self._assessment_sha256

    @property
    def state(self) -> ProspectiveRulesState:
        return ProspectiveRulesState(_validated_prospective_rules_payload(self)["state"])

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_prospective_rules_payload(self)["reason_codes"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_prospective_rules_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    def canonical_json_bytes(self) -> bytes:
        _validated_prospective_rules_payload(self)
        return bytes(self._canonical_bytes)


def _validated_scientific_assessment_payload(
    assessment: object,
    *,
    exact_type: type,
    provenance: object,
    schema_version: str,
    state_enum: type[StrEnum],
    name: str,
) -> dict[str, Any]:
    payload = _strict_internal_payload(
        assessment,
        exact_type=exact_type,
        provenance=provenance,
        digest_slot="_assessment_sha256",
        name=name,
    )
    _exact_keys(
        payload,
        {
            "authority",
            "event_id",
            "evidence_record_ids",
            "policy_sha256",
            "reason_codes",
            "schema_version",
            "snapshot_sha256",
            "state",
        },
        name=name,
    )
    if payload["schema_version"] != schema_version:
        raise LandmarkRiskSetError(f"unsupported {name} schema")
    _identifier(payload["event_id"], name=f"{name} event id")
    _sha256_hex(payload["snapshot_sha256"], name=f"{name} snapshot digest")
    _sha256_hex(payload["policy_sha256"], name=f"{name} policy digest")
    try:
        state = state_enum(payload["state"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetError(f"invalid {name} state") from exc
    evidence_ids = payload["evidence_record_ids"]
    if type(evidence_ids) is not list or len(evidence_ids) > MAX_SNAPSHOT_RECORDS:
        raise LandmarkRiskSetError(f"{name} evidence ids must be a bounded array")
    checked_ids = tuple(_identifier(value, name=f"{name} evidence id") for value in evidence_ids)
    if checked_ids != tuple(sorted(set(checked_ids))):
        raise LandmarkRiskSetError(f"{name} evidence ids must be sorted and unique")
    if state.value != "UNKNOWN" and not checked_ids:
        raise LandmarkRiskSetError(f"a definite {name} state requires bound evidence")
    _checked_wire_reasons(payload["reason_codes"], name=f"{name} reason codes")
    _checked_authority(payload["authority"])
    return payload


def _validated_eligibility_payload(assessment: EligibilityAssessment) -> dict[str, Any]:
    return _validated_scientific_assessment_payload(
        assessment,
        exact_type=EligibilityAssessment,
        provenance=_ELIGIBILITY_PROVENANCE,
        schema_version=ELIGIBILITY_SCHEMA_VERSION,
        state_enum=EligibilityState,
        name="eligibility assessment",
    )


def _validated_issue_state_payload(
    assessment: IssueTimeCascadeAssessment,
) -> dict[str, Any]:
    return _validated_scientific_assessment_payload(
        assessment,
        exact_type=IssueTimeCascadeAssessment,
        provenance=_ISSUE_STATE_PROVENANCE,
        schema_version=ISSUE_STATE_SCHEMA_VERSION,
        state_enum=IssueTimeCascadeState,
        name="issue-time cascade assessment",
    )


def _validated_prospective_rules_payload(
    assessment: ProspectiveRulesAssessment,
) -> dict[str, Any]:
    return _validated_scientific_assessment_payload(
        assessment,
        exact_type=ProspectiveRulesAssessment,
        provenance=_PROSPECTIVE_RULES_PROVENANCE,
        schema_version=PROSPECTIVE_RULES_SCHEMA_VERSION,
        state_enum=ProspectiveRulesState,
        name="prospective-rules assessment",
    )


def _assessment_evidence_ids(
    values: object,
    *,
    snapshot: IssueTimeSnapshot,
    name: str,
) -> tuple[str, ...]:
    if type(values) is not tuple:
        raise TypeError(f"{name} must be an immutable tuple")
    if len(values) > MAX_SNAPSHOT_RECORDS:
        raise LandmarkRiskSetError(f"{name} exceeds the snapshot-record cap")
    checked = tuple(_identifier(value, name=f"{name} item") for value in values)
    if len(set(checked)) != len(checked):
        raise LandmarkRiskSetError(f"{name} contains duplicate record ids")
    known = {record.record_id for record in snapshot.records}
    if set(checked) - known:
        raise LandmarkRiskSetError(f"{name} references a record outside the issue-time snapshot")
    return tuple(sorted(checked))


def _issue_scientific_assessment(
    *,
    exact_type: type,
    provenance: object,
    schema_version: str,
    state: StrEnum,
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
    evidence_record_ids: tuple[str, ...],
    reason_codes: tuple[str, ...],
) -> object:
    snapshot_payload = _validated_snapshot_payload(snapshot)
    _validated_policy_payload(policy)
    evidence_ids = _assessment_evidence_ids(
        evidence_record_ids,
        snapshot=snapshot,
        name="assessment evidence record ids",
    )
    if state.value != "UNKNOWN" and not evidence_ids:
        raise LandmarkRiskSetError("a definite assessment state requires bound evidence")
    reasons = _reason_codes(reason_codes, name="assessment reason codes")
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "event_id": snapshot_payload["event_id"],
        "evidence_record_ids": list(evidence_ids),
        "policy_sha256": policy._policy_sha256,
        "reason_codes": sorted({*reasons, *_PERSISTENT_REASON_CODES}),
        "schema_version": schema_version,
        "snapshot_sha256": snapshot._snapshot_sha256,
        "state": state.value,
    }
    assessment = object.__new__(exact_type)
    raw = _canonical_bytes(payload)
    object.__setattr__(assessment, "_assessment_sha256", _sha256(raw))
    object.__setattr__(assessment, "_canonical_bytes", raw)
    object.__setattr__(assessment, "_provenance", provenance)
    return assessment


def issue_eligibility_assessment(
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
    *,
    state: EligibilityState,
    evidence_record_ids: tuple[str, ...],
    reason_codes: tuple[str, ...],
) -> EligibilityAssessment:
    if type(state) is not EligibilityState:
        raise TypeError("state must have exact type EligibilityState")
    assessment = _issue_scientific_assessment(
        exact_type=EligibilityAssessment,
        provenance=_ELIGIBILITY_PROVENANCE,
        schema_version=ELIGIBILITY_SCHEMA_VERSION,
        state=state,
        snapshot=snapshot,
        policy=policy,
        evidence_record_ids=evidence_record_ids,
        reason_codes=reason_codes,
    )
    assert type(assessment) is EligibilityAssessment
    _validated_eligibility_payload(assessment)
    return assessment


def issue_issue_time_cascade_assessment(
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
    *,
    state: IssueTimeCascadeState,
    evidence_record_ids: tuple[str, ...],
    reason_codes: tuple[str, ...],
) -> IssueTimeCascadeAssessment:
    """Seal a supplied issue-time tri-state without inferring it."""

    if type(state) is not IssueTimeCascadeState:
        raise TypeError("state must have exact type IssueTimeCascadeState")
    assessment = _issue_scientific_assessment(
        exact_type=IssueTimeCascadeAssessment,
        provenance=_ISSUE_STATE_PROVENANCE,
        schema_version=ISSUE_STATE_SCHEMA_VERSION,
        state=state,
        snapshot=snapshot,
        policy=policy,
        evidence_record_ids=evidence_record_ids,
        reason_codes=reason_codes,
    )
    assert type(assessment) is IssueTimeCascadeAssessment
    _validated_issue_state_payload(assessment)
    return assessment


def issue_prospective_rules_assessment(
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
    *,
    state: ProspectiveRulesState,
    evidence_record_ids: tuple[str, ...],
    reason_codes: tuple[str, ...],
) -> ProspectiveRulesAssessment:
    if type(state) is not ProspectiveRulesState:
        raise TypeError("state must have exact type ProspectiveRulesState")
    assessment = _issue_scientific_assessment(
        exact_type=ProspectiveRulesAssessment,
        provenance=_PROSPECTIVE_RULES_PROVENANCE,
        schema_version=PROSPECTIVE_RULES_SCHEMA_VERSION,
        state=state,
        snapshot=snapshot,
        policy=policy,
        evidence_record_ids=evidence_record_ids,
        reason_codes=reason_codes,
    )
    assert type(assessment) is ProspectiveRulesAssessment
    _validated_prospective_rules_payload(assessment)
    return assessment


def _validate_scientific_assessment_bindings(
    assessment: object,
    *,
    payload: dict[str, Any],
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
) -> None:
    snapshot_payload = _validated_snapshot_payload(snapshot)
    _validated_policy_payload(policy)
    if payload["event_id"] != snapshot_payload["event_id"]:
        raise LandmarkRiskSetError("assessment event binding drifted")
    if payload["snapshot_sha256"] != snapshot._snapshot_sha256:
        raise LandmarkRiskSetError("assessment snapshot binding drifted")
    if payload["policy_sha256"] != policy._policy_sha256:
        raise LandmarkRiskSetError("assessment policy binding drifted")
    known = {record.record_id for record in snapshot.records}
    if set(payload["evidence_record_ids"]) - known:
        raise LandmarkRiskSetError("assessment evidence escaped the issue-time snapshot")
    if type(assessment) not in {
        EligibilityAssessment,
        IssueTimeCascadeAssessment,
        ProspectiveRulesAssessment,
    }:
        raise TypeError("unsupported scientific assessment type")


class TechnicalAssessmentFailure(_FactoryArtifact):
    """Explicit missing/invalid-stage receipt, separate from scientific UNKNOWN."""

    __slots__ = ("_canonical_bytes", "_failure_sha256", "_provenance")

    @property
    def failure_sha256(self) -> str:
        _validated_technical_failure_payload(self)
        return self._failure_sha256

    @property
    def stage(self) -> AssessmentStage:
        return AssessmentStage(_validated_technical_failure_payload(self)["stage"])

    @property
    def kind(self) -> TechnicalFailureKind:
        return TechnicalFailureKind(_validated_technical_failure_payload(self)["failure_kind"])

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_technical_failure_payload(self)["reason_codes"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_technical_failure_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    def canonical_json_bytes(self) -> bytes:
        _validated_technical_failure_payload(self)
        return bytes(self._canonical_bytes)


def _validated_technical_failure_payload(
    failure: TechnicalAssessmentFailure,
) -> dict[str, Any]:
    payload = _strict_internal_payload(
        failure,
        exact_type=TechnicalAssessmentFailure,
        provenance=_TECHNICAL_FAILURE_PROVENANCE,
        digest_slot="_failure_sha256",
        name="technical assessment failure",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "event_id",
            "failure_kind",
            "policy_sha256",
            "reason_codes",
            "rejected_artifact_sha256",
            "schema_version",
            "snapshot_sha256",
            "stage",
        },
        name="technical assessment failure",
    )
    if payload["schema_version"] != TECHNICAL_FAILURE_SCHEMA_VERSION:
        raise LandmarkRiskSetError("unsupported technical-failure schema")
    _identifier(payload["event_id"], name="failure event id")
    _sha256_hex(payload["snapshot_sha256"], name="failure snapshot digest")
    _sha256_hex(payload["policy_sha256"], name="failure policy digest")
    try:
        AssessmentStage(payload["stage"])
        kind = TechnicalFailureKind(payload["failure_kind"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetError("invalid assessment failure state") from exc
    rejected = payload["rejected_artifact_sha256"]
    if kind is TechnicalFailureKind.INVALID:
        _sha256_hex(rejected, name="rejected artifact digest")
    elif rejected is not None:
        raise LandmarkRiskSetError("a missing assessment cannot bind a rejected artifact")
    _checked_wire_reasons(payload["reason_codes"], name="technical failure reason codes")
    _checked_authority(payload["authority"])
    return payload


def record_technical_assessment_failure(
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
    *,
    stage: AssessmentStage,
    kind: TechnicalFailureKind,
    reason_codes: tuple[str, ...],
    rejected_artifact_sha256: str | None = None,
) -> TechnicalAssessmentFailure:
    if type(stage) is not AssessmentStage:
        raise TypeError("stage must have exact type AssessmentStage")
    if type(kind) is not TechnicalFailureKind:
        raise TypeError("kind must have exact type TechnicalFailureKind")
    snapshot_payload = _validated_snapshot_payload(snapshot)
    _validated_policy_payload(policy)
    reasons = _reason_codes(reason_codes, name="technical failure reason codes")
    if kind is TechnicalFailureKind.INVALID:
        rejected = _sha256_hex(rejected_artifact_sha256, name="rejected artifact digest")
    else:
        if rejected_artifact_sha256 is not None:
            raise LandmarkRiskSetError(
                "a missing assessment cannot bind a rejected artifact digest"
            )
        rejected = None
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "event_id": snapshot_payload["event_id"],
        "failure_kind": kind.value,
        "policy_sha256": policy._policy_sha256,
        "reason_codes": sorted({*reasons, *_PERSISTENT_REASON_CODES}),
        "rejected_artifact_sha256": rejected,
        "schema_version": TECHNICAL_FAILURE_SCHEMA_VERSION,
        "snapshot_sha256": snapshot._snapshot_sha256,
        "stage": stage.value,
    }
    failure = object.__new__(TechnicalAssessmentFailure)
    raw = _canonical_bytes(payload)
    object.__setattr__(failure, "_canonical_bytes", raw)
    object.__setattr__(failure, "_failure_sha256", _sha256(raw))
    object.__setattr__(failure, "_provenance", _TECHNICAL_FAILURE_PROVENANCE)
    _validated_technical_failure_payload(failure)
    return failure


def _validate_failure_bindings(
    failure: TechnicalAssessmentFailure,
    *,
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
) -> dict[str, Any]:
    payload = _validated_technical_failure_payload(failure)
    snapshot_payload = _validated_snapshot_payload(snapshot)
    _validated_policy_payload(policy)
    if payload["event_id"] != snapshot_payload["event_id"]:
        raise LandmarkRiskSetError("technical failure event binding drifted")
    if payload["snapshot_sha256"] != snapshot._snapshot_sha256:
        raise LandmarkRiskSetError("technical failure snapshot binding drifted")
    if payload["policy_sha256"] != policy._policy_sha256:
        raise LandmarkRiskSetError("technical failure policy binding drifted")
    return payload


def _not_required_stage() -> dict[str, Any]:
    return {
        "artifact_sha256": None,
        "state": None,
        "status": AssessmentStatus.NOT_REQUIRED.value,
    }


def _missing_stage() -> dict[str, Any]:
    return {
        "artifact_sha256": None,
        "state": None,
        "status": AssessmentStatus.MISSING.value,
    }


def _valid_stage(*, artifact_sha256: str, state: StrEnum) -> dict[str, Any]:
    return {
        "artifact_sha256": artifact_sha256,
        "state": state.value,
        "status": AssessmentStatus.VALID.value,
    }


def _failed_stage(failure: TechnicalAssessmentFailure) -> dict[str, Any]:
    return {
        "artifact_sha256": failure._failure_sha256,
        "state": None,
        "status": AssessmentStatus(failure.kind.value).value,
    }


def _allowed_stage_input(
    value: object,
    *,
    assessment_type: type,
    name: str,
) -> None:
    if value is not None and type(value) not in {
        assessment_type,
        TechnicalAssessmentFailure,
    }:
        raise TypeError(
            f"{name} must be {assessment_type.__name__}, TechnicalAssessmentFailure, or None"
        )


def _resolve_eligibility_stage(
    value: EligibilityAssessment | TechnicalAssessmentFailure | None,
    *,
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
) -> tuple[dict[str, Any], tuple[str, ...]]:
    if value is None:
        return _missing_stage(), ("ELIGIBILITY_ASSESSMENT_MISSING",)
    if type(value) is EligibilityAssessment:
        payload = _validated_eligibility_payload(value)
        _validate_scientific_assessment_bindings(
            value,
            payload=payload,
            snapshot=snapshot,
            policy=policy,
        )
        return (
            _valid_stage(artifact_sha256=value._assessment_sha256, state=value.state),
            tuple(payload["reason_codes"]),
        )
    if type(value) is TechnicalAssessmentFailure:
        payload = _validate_failure_bindings(value, snapshot=snapshot, policy=policy)
        if AssessmentStage(payload["stage"]) is not AssessmentStage.ELIGIBILITY:
            raise LandmarkRiskSetError("technical failure is bound to the wrong stage")
        return _failed_stage(value), tuple(payload["reason_codes"])
    raise TypeError("unsupported eligibility-stage input")


def _resolve_issue_stage(
    value: IssueTimeCascadeAssessment | TechnicalAssessmentFailure | None,
    *,
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
) -> tuple[dict[str, Any], tuple[str, ...]]:
    if value is None:
        return _missing_stage(), ("ISSUE_TIME_CASCADE_ASSESSMENT_MISSING",)
    if type(value) is IssueTimeCascadeAssessment:
        payload = _validated_issue_state_payload(value)
        _validate_scientific_assessment_bindings(
            value,
            payload=payload,
            snapshot=snapshot,
            policy=policy,
        )
        return (
            _valid_stage(artifact_sha256=value._assessment_sha256, state=value.state),
            tuple(payload["reason_codes"]),
        )
    if type(value) is TechnicalAssessmentFailure:
        payload = _validate_failure_bindings(value, snapshot=snapshot, policy=policy)
        if AssessmentStage(payload["stage"]) is not AssessmentStage.ISSUE_TIME_CASCADE:
            raise LandmarkRiskSetError("technical failure is bound to the wrong stage")
        return _failed_stage(value), tuple(payload["reason_codes"])
    raise TypeError("unsupported issue-time-stage input")


def _resolve_prospective_stage(
    value: ProspectiveRulesAssessment | TechnicalAssessmentFailure | None,
    *,
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
) -> tuple[dict[str, Any], tuple[str, ...]]:
    if value is None:
        return _missing_stage(), ("OTHER_PROSPECTIVE_RULES_ASSESSMENT_MISSING",)
    if type(value) is ProspectiveRulesAssessment:
        payload = _validated_prospective_rules_payload(value)
        _validate_scientific_assessment_bindings(
            value,
            payload=payload,
            snapshot=snapshot,
            policy=policy,
        )
        return (
            _valid_stage(artifact_sha256=value._assessment_sha256, state=value.state),
            tuple(payload["reason_codes"]),
        )
    if type(value) is TechnicalAssessmentFailure:
        payload = _validate_failure_bindings(value, snapshot=snapshot, policy=policy)
        if AssessmentStage(payload["stage"]) is not AssessmentStage.OTHER_PROSPECTIVE_RULES:
            raise LandmarkRiskSetError("technical failure is bound to the wrong stage")
        return _failed_stage(value), tuple(payload["reason_codes"])
    raise TypeError("unsupported prospective-rules-stage input")


def _validated_stage_wire(
    value: object,
    *,
    state_enum: type[StrEnum],
    name: str,
) -> dict[str, Any]:
    stage = _exact_keys(
        value,
        {"artifact_sha256", "state", "status"},
        name=name,
    )
    try:
        status = AssessmentStatus(stage["status"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetError(f"invalid {name} status") from exc
    state = stage["state"]
    artifact_sha = stage["artifact_sha256"]
    if status is AssessmentStatus.VALID:
        _sha256_hex(artifact_sha, name=f"{name} artifact digest")
        try:
            state_enum(state)
        except (TypeError, ValueError) as exc:
            raise LandmarkRiskSetError(f"invalid {name} scientific state") from exc
    elif status is AssessmentStatus.INVALID:
        _sha256_hex(artifact_sha, name=f"{name} technical-failure digest")
        if state is not None:
            raise LandmarkRiskSetError(f"invalid {name} cannot carry a scientific state")
    elif status is AssessmentStatus.MISSING:
        if artifact_sha is not None:
            _sha256_hex(artifact_sha, name=f"{name} missing-failure digest")
        if state is not None:
            raise LandmarkRiskSetError(f"missing {name} cannot carry a scientific state")
    else:
        if artifact_sha is not None or state is not None:
            raise LandmarkRiskSetError(f"not-required {name} cannot carry an artifact or state")
    return stage


def _derive_disposition(
    eligibility: dict[str, Any],
    issue_time: dict[str, Any],
    prospective: dict[str, Any],
) -> LandmarkDisposition:
    eligibility_status = AssessmentStatus(eligibility["status"])
    if eligibility_status is AssessmentStatus.NOT_REQUIRED:
        raise LandmarkRiskSetError(
            "eligibility is required for every event in the screened-event roster"
        )
    if eligibility_status is not AssessmentStatus.VALID:
        if (
            AssessmentStatus(issue_time["status"]) is not AssessmentStatus.NOT_REQUIRED
            or AssessmentStatus(prospective["status"]) is not AssessmentStatus.NOT_REQUIRED
        ):
            raise LandmarkRiskSetError(
                "downstream landmark stages must be not-required when eligibility is unavailable"
            )
        return LandmarkDisposition.TECHNICAL_HOLD

    eligibility_state = EligibilityState(eligibility["state"])
    if eligibility_state is EligibilityState.INELIGIBLE:
        if (
            AssessmentStatus(issue_time["status"]) is not AssessmentStatus.NOT_REQUIRED
            or AssessmentStatus(prospective["status"]) is not AssessmentStatus.NOT_REQUIRED
        ):
            raise LandmarkRiskSetError(
                "issue-time and other-rule assessments are not required for an ineligible event"
            )
        return LandmarkDisposition.SCREENED_INELIGIBLE
    if eligibility_state is EligibilityState.UNKNOWN:
        if (
            AssessmentStatus(issue_time["status"]) is not AssessmentStatus.NOT_REQUIRED
            or AssessmentStatus(prospective["status"]) is not AssessmentStatus.NOT_REQUIRED
        ):
            raise LandmarkRiskSetError(
                "issue-time and other-rule assessments are not required for eligibility UNKNOWN"
            )
        return LandmarkDisposition.SCREENED_ELIGIBILITY_UNKNOWN

    issue_status = AssessmentStatus(issue_time["status"])
    prospective_status = AssessmentStatus(prospective["status"])
    if issue_status is AssessmentStatus.NOT_REQUIRED:
        raise LandmarkRiskSetError("an eligible event requires issue-time cascade assessment")
    if issue_status is not AssessmentStatus.VALID:
        if prospective_status is not AssessmentStatus.NOT_REQUIRED:
            raise LandmarkRiskSetError(
                "prospective rules must be not-required when issue-time assessment is unavailable"
            )
        return LandmarkDisposition.TECHNICAL_HOLD

    issue_state = IssueTimeCascadeState(issue_time["state"])
    if issue_state is IssueTimeCascadeState.PRESENT:
        if prospective_status is not AssessmentStatus.NOT_REQUIRED:
            raise LandmarkRiskSetError(
                "prospective rules are not required for a prevalent issue-time cascade"
            )
        return LandmarkDisposition.EXCLUDED_PREVALENT_CASCADE
    if issue_state is IssueTimeCascadeState.UNKNOWN:
        if prospective_status is not AssessmentStatus.NOT_REQUIRED:
            raise LandmarkRiskSetError(
                "prospective rules are not required while issue-time cascade is UNKNOWN"
            )
        return LandmarkDisposition.LANDMARK_STATE_UNKNOWN_HOLD

    if prospective_status is AssessmentStatus.NOT_REQUIRED:
        raise LandmarkRiskSetError(
            "an eligible issue-time-ABSENT event requires prospective-rule assessment"
        )
    if prospective_status is not AssessmentStatus.VALID:
        return LandmarkDisposition.TECHNICAL_HOLD
    prospective_state = ProspectiveRulesState(prospective["state"])
    if prospective_state is ProspectiveRulesState.FAIL:
        return LandmarkDisposition.OTHER_PROSPECTIVE_RULE_FAILED
    if prospective_state is ProspectiveRulesState.UNKNOWN:
        return LandmarkDisposition.OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD
    return LandmarkDisposition.ADMITTED


class FH1LandmarkRecord(_FactoryArtifact):
    """One immutable, non-authorizing landmark disposition for a screened event."""

    __slots__ = ("_canonical_bytes", "_provenance", "_record_sha256")

    @property
    def record_sha256(self) -> str:
        _validated_landmark_record_payload(self)
        return self._record_sha256

    @property
    def event_id(self) -> str:
        return str(_validated_landmark_record_payload(self)["event_id"])

    @property
    def parent_event_cluster_id(self) -> str:
        return str(_validated_landmark_record_payload(self)["parent_event_cluster_id"])

    @property
    def disposition(self) -> LandmarkDisposition:
        return LandmarkDisposition(_validated_landmark_record_payload(self)["disposition"])

    @property
    def admitted(self) -> bool:
        return bool(_validated_landmark_record_payload(self)["admitted"])

    @property
    def eligibility_state(self) -> EligibilityState | None:
        stage = _validated_landmark_record_payload(self)["eligibility"]
        return None if stage["state"] is None else EligibilityState(stage["state"])

    @property
    def issue_time_cascade_state(self) -> IssueTimeCascadeState | None:
        stage = _validated_landmark_record_payload(self)["issue_time_cascade"]
        return None if stage["state"] is None else IssueTimeCascadeState(stage["state"])

    @property
    def prospective_rules_state(self) -> ProspectiveRulesState | None:
        stage = _validated_landmark_record_payload(self)["other_prospective_rules"]
        return None if stage["state"] is None else ProspectiveRulesState(stage["state"])

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_landmark_record_payload(self)["reason_codes"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_landmark_record_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    def canonical_json_bytes(self) -> bytes:
        _validated_landmark_record_payload(self)
        return bytes(self._canonical_bytes)


def _validated_landmark_record_payload(record: FH1LandmarkRecord) -> dict[str, Any]:
    payload = _strict_internal_payload(
        record,
        exact_type=FH1LandmarkRecord,
        provenance=_LANDMARK_RECORD_PROVENANCE,
        digest_slot="_record_sha256",
        name="F-H1 landmark record",
    )
    _exact_keys(
        payload,
        {
            "admitted",
            "authority",
            "disposition",
            "eligibility",
            "event_id",
            "issue_at",
            "issue_time_cascade",
            "other_prospective_rules",
            "parent_event_cluster_id",
            "policy_sha256",
            "reason_codes",
            "schema_version",
            "screened_event_sha256",
            "snapshot_sha256",
        },
        name="F-H1 landmark record",
    )
    if payload["schema_version"] != LANDMARK_RECORD_SCHEMA_VERSION:
        raise LandmarkRiskSetError("unsupported F-H1 landmark-record schema")
    _identifier(payload["event_id"], name="landmark event id")
    _identifier(payload["parent_event_cluster_id"], name="landmark parent-cluster id")
    _parse_time(payload["issue_at"], name="landmark issue_at")
    _sha256_hex(payload["screened_event_sha256"], name="screened event digest")
    _sha256_hex(payload["snapshot_sha256"], name="snapshot digest")
    _sha256_hex(payload["policy_sha256"], name="policy digest")
    eligibility = _validated_stage_wire(
        payload["eligibility"],
        state_enum=EligibilityState,
        name="eligibility stage",
    )
    issue_time = _validated_stage_wire(
        payload["issue_time_cascade"],
        state_enum=IssueTimeCascadeState,
        name="issue-time cascade stage",
    )
    prospective = _validated_stage_wire(
        payload["other_prospective_rules"],
        state_enum=ProspectiveRulesState,
        name="other prospective rules stage",
    )
    expected_disposition = _derive_disposition(eligibility, issue_time, prospective)
    try:
        disposition = LandmarkDisposition(payload["disposition"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetError("invalid landmark disposition") from exc
    if disposition is not expected_disposition:
        raise LandmarkRiskSetError("landmark disposition does not match its stage states")
    admitted = _exact_bool(payload["admitted"], name="landmark admitted")
    if admitted is not (disposition is LandmarkDisposition.ADMITTED):
        raise LandmarkRiskSetError("landmark admitted flag drifted from disposition")
    _checked_wire_reasons(payload["reason_codes"], name="landmark reason codes")
    _checked_authority(payload["authority"])
    return payload


def compose_landmark_record(
    screened_event: ScreenedEvent,
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
    *,
    eligibility_assessment: EligibilityAssessment | TechnicalAssessmentFailure | None,
    issue_time_cascade_assessment: (
        IssueTimeCascadeAssessment | TechnicalAssessmentFailure | None
    ) = None,
    prospective_rules_assessment: (
        ProspectiveRulesAssessment | TechnicalAssessmentFailure | None
    ) = None,
) -> FH1LandmarkRecord:
    """Compose one event row without accepting any follow-up endpoint object."""

    event_payload = _screened_event_payload(screened_event)
    snapshot_payload = _validated_snapshot_payload(snapshot)
    _validated_policy_payload(policy)
    _allowed_stage_input(
        eligibility_assessment,
        assessment_type=EligibilityAssessment,
        name="eligibility_assessment",
    )
    _allowed_stage_input(
        issue_time_cascade_assessment,
        assessment_type=IssueTimeCascadeAssessment,
        name="issue_time_cascade_assessment",
    )
    _allowed_stage_input(
        prospective_rules_assessment,
        assessment_type=ProspectiveRulesAssessment,
        name="prospective_rules_assessment",
    )
    if snapshot_payload["event_id"] != event_payload["event_id"]:
        raise LandmarkRiskSetError("snapshot event id does not match the screened event")
    if snapshot_payload["parent_event_cluster_id"] != event_payload["parent_event_cluster_id"]:
        raise LandmarkRiskSetError("snapshot parent cluster does not match the screened event")
    if snapshot_payload["screened_event_sha256"] != screened_event.entry_sha256:
        raise LandmarkRiskSetError("snapshot screened-event binding drifted")

    eligibility_stage, eligibility_reasons = _resolve_eligibility_stage(
        eligibility_assessment,
        snapshot=snapshot,
        policy=policy,
    )
    eligibility_state = (
        None if eligibility_stage["state"] is None else EligibilityState(eligibility_stage["state"])
    )
    if eligibility_state is EligibilityState.ELIGIBLE:
        issue_stage, issue_reasons = _resolve_issue_stage(
            issue_time_cascade_assessment,
            snapshot=snapshot,
            policy=policy,
        )
        issue_status = AssessmentStatus(issue_stage["status"])
        issue_state = (
            IssueTimeCascadeState(issue_stage["state"])
            if issue_status is AssessmentStatus.VALID
            else None
        )
        if issue_state is IssueTimeCascadeState.ABSENT:
            prospective_stage, prospective_reasons = _resolve_prospective_stage(
                prospective_rules_assessment,
                snapshot=snapshot,
                policy=policy,
            )
        else:
            if prospective_rules_assessment is not None:
                raise LandmarkRiskSetError(
                    "prospective-rule assessment must be absent unless issue-time cascade is ABSENT"
                )
            prospective_stage = _not_required_stage()
            prospective_reasons = ()
    else:
        if issue_time_cascade_assessment is not None or prospective_rules_assessment is not None:
            raise LandmarkRiskSetError(
                "downstream landmark assessments must be absent unless eligibility is ELIGIBLE"
            )
        issue_stage = _not_required_stage()
        prospective_stage = _not_required_stage()
        issue_reasons = ()
        prospective_reasons = ()

    disposition = _derive_disposition(
        eligibility_stage,
        issue_stage,
        prospective_stage,
    )
    disposition_reason = {
        LandmarkDisposition.ADMITTED: "ELIGIBLE_ABSENT_AND_OTHER_PROSPECTIVE_RULES_PASS",
        LandmarkDisposition.EXCLUDED_PREVALENT_CASCADE: "ISSUE_TIME_CASCADE_PRESENT",
        LandmarkDisposition.LANDMARK_STATE_UNKNOWN_HOLD: "ISSUE_TIME_CASCADE_UNKNOWN_HOLD",
        LandmarkDisposition.OTHER_PROSPECTIVE_RULE_FAILED: "OTHER_PROSPECTIVE_RULE_FAILED",
        LandmarkDisposition.OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD: (
            "OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD"
        ),
        LandmarkDisposition.SCREENED_ELIGIBILITY_UNKNOWN: "ELIGIBILITY_UNKNOWN_SCREENING_ONLY",
        LandmarkDisposition.SCREENED_INELIGIBLE: "EVENT_INELIGIBLE_SCREENING_ONLY",
        LandmarkDisposition.TECHNICAL_HOLD: "ASSESSMENT_MISSING_OR_INVALID_TECHNICAL_HOLD",
    }[disposition]
    reasons = sorted(
        {
            *eligibility_reasons,
            *issue_reasons,
            *prospective_reasons,
            *_PERSISTENT_REASON_CODES,
            disposition_reason,
        }
    )
    if len(reasons) > MAX_REASON_CODES + len(_PERSISTENT_REASON_CODES):
        raise LandmarkRiskSetError("combined landmark reason-code cap exceeded")
    payload = {
        "admitted": disposition is LandmarkDisposition.ADMITTED,
        "authority": dict(_AUTHORITY_FLAGS),
        "disposition": disposition.value,
        "eligibility": eligibility_stage,
        "event_id": event_payload["event_id"],
        "issue_at": snapshot_payload["issue_at"],
        "issue_time_cascade": issue_stage,
        "other_prospective_rules": prospective_stage,
        "parent_event_cluster_id": event_payload["parent_event_cluster_id"],
        "policy_sha256": policy._policy_sha256,
        "reason_codes": reasons,
        "schema_version": LANDMARK_RECORD_SCHEMA_VERSION,
        "screened_event_sha256": screened_event.entry_sha256,
        "snapshot_sha256": snapshot._snapshot_sha256,
    }
    record = object.__new__(FH1LandmarkRecord)
    raw = _canonical_bytes(payload)
    object.__setattr__(record, "_canonical_bytes", raw)
    object.__setattr__(record, "_record_sha256", _sha256(raw))
    object.__setattr__(record, "_provenance", _LANDMARK_RECORD_PROVENANCE)
    _validated_landmark_record_payload(record)
    return record


def validate_landmark_record(
    record: FH1LandmarkRecord,
    *,
    screened_event: ScreenedEvent,
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
    eligibility_assessment: EligibilityAssessment | TechnicalAssessmentFailure | None,
    issue_time_cascade_assessment: (
        IssueTimeCascadeAssessment | TechnicalAssessmentFailure | None
    ) = None,
    prospective_rules_assessment: (
        ProspectiveRulesAssessment | TechnicalAssessmentFailure | None
    ) = None,
) -> bool:
    _validated_landmark_record_payload(record)
    regenerated = compose_landmark_record(
        screened_event,
        snapshot,
        policy,
        eligibility_assessment=eligibility_assessment,
        issue_time_cascade_assessment=issue_time_cascade_assessment,
        prospective_rules_assessment=prospective_rules_assessment,
    )
    if record._canonical_bytes != regenerated._canonical_bytes:
        raise LandmarkRiskSetError("landmark record differs from deterministic re-evaluation")
    if record._record_sha256 != regenerated._record_sha256:
        raise LandmarkRiskSetError("landmark record digest differs from re-evaluation")
    return True


def _manifest_row(record: FH1LandmarkRecord) -> dict[str, Any]:
    payload = _validated_landmark_record_payload(record)
    return {
        "admitted": payload["admitted"],
        "disposition": payload["disposition"],
        "eligibility_state": payload["eligibility"]["state"],
        "eligibility_status": payload["eligibility"]["status"],
        "event_id": payload["event_id"],
        "issue_time_cascade_state": payload["issue_time_cascade"]["state"],
        "issue_time_cascade_status": payload["issue_time_cascade"]["status"],
        "landmark_record_sha256": record._record_sha256,
        "parent_event_cluster_id": payload["parent_event_cluster_id"],
        "prospective_rules_state": payload["other_prospective_rules"]["state"],
        "prospective_rules_status": payload["other_prospective_rules"]["status"],
    }


def _summary_stage(
    *,
    status_value: object,
    state_value: object,
    state_enum: type[StrEnum],
    name: str,
) -> dict[str, Any]:
    try:
        status = AssessmentStatus(status_value)
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetError(f"invalid {name} status") from exc
    if status is AssessmentStatus.VALID:
        try:
            state = state_enum(state_value).value
        except (TypeError, ValueError) as exc:
            raise LandmarkRiskSetError(f"invalid {name} state") from exc
    else:
        if state_value is not None:
            raise LandmarkRiskSetError(f"non-valid {name} cannot carry a state")
        state = None
    return {"state": state, "status": status.value}


def _validated_manifest_row(value: object) -> dict[str, Any]:
    row = _exact_keys(
        value,
        {
            "admitted",
            "disposition",
            "eligibility_state",
            "eligibility_status",
            "event_id",
            "issue_time_cascade_state",
            "issue_time_cascade_status",
            "landmark_record_sha256",
            "parent_event_cluster_id",
            "prospective_rules_state",
            "prospective_rules_status",
        },
        name="landmark manifest row",
    )
    _identifier(row["event_id"], name="manifest event id")
    _identifier(row["parent_event_cluster_id"], name="manifest parent-cluster id")
    _sha256_hex(row["landmark_record_sha256"], name="landmark record digest")
    eligibility = _summary_stage(
        status_value=row["eligibility_status"],
        state_value=row["eligibility_state"],
        state_enum=EligibilityState,
        name="manifest eligibility",
    )
    issue_time = _summary_stage(
        status_value=row["issue_time_cascade_status"],
        state_value=row["issue_time_cascade_state"],
        state_enum=IssueTimeCascadeState,
        name="manifest issue-time cascade",
    )
    prospective = _summary_stage(
        status_value=row["prospective_rules_status"],
        state_value=row["prospective_rules_state"],
        state_enum=ProspectiveRulesState,
        name="manifest prospective rules",
    )
    expected = _derive_disposition(eligibility, issue_time, prospective)
    try:
        disposition = LandmarkDisposition(row["disposition"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetError("invalid manifest disposition") from exc
    if disposition is not expected:
        raise LandmarkRiskSetError("manifest row disposition does not match its states")
    admitted = _exact_bool(row["admitted"], name="manifest admitted")
    if admitted is not (disposition is LandmarkDisposition.ADMITTED):
        raise LandmarkRiskSetError("manifest admitted flag drifted")
    return row


def _manifest_counts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def empty_status_counts() -> dict[str, int]:
        return {status.value: 0 for status in AssessmentStatus}

    eligibility_counts = {state.value: 0 for state in EligibilityState}
    issue_counts = {state.value: 0 for state in IssueTimeCascadeState}
    prospective_counts = {state.value: 0 for state in ProspectiveRulesState}
    disposition_counts = {state.value: 0 for state in LandmarkDisposition}
    all_screened_status_counts = {
        "eligibility": empty_status_counts(),
        "issue_time_cascade": empty_status_counts(),
        "other_prospective_rules": empty_status_counts(),
    }
    issue_status_counts_among_eligible = empty_status_counts()
    prospective_status_counts_among_issue_absent = empty_status_counts()
    eligible_rows: list[dict[str, Any]] = []
    issue_absent_rows: list[dict[str, Any]] = []
    admitted_rows: list[dict[str, Any]] = []
    for row in rows:
        disposition_counts[row["disposition"]] += 1
        all_screened_status_counts["eligibility"][row["eligibility_status"]] += 1
        all_screened_status_counts["issue_time_cascade"][row["issue_time_cascade_status"]] += 1
        all_screened_status_counts["other_prospective_rules"][row["prospective_rules_status"]] += 1
        if row["eligibility_status"] == AssessmentStatus.VALID.value:
            eligibility_counts[row["eligibility_state"]] += 1
            if row["eligibility_state"] == EligibilityState.ELIGIBLE.value:
                eligible_rows.append(row)
                issue_status_counts_among_eligible[row["issue_time_cascade_status"]] += 1
                if row["issue_time_cascade_status"] == AssessmentStatus.VALID.value:
                    issue_counts[row["issue_time_cascade_state"]] += 1
                    if row["issue_time_cascade_state"] == IssueTimeCascadeState.ABSENT.value:
                        issue_absent_rows.append(row)
                        prospective_status_counts_among_issue_absent[
                            row["prospective_rules_status"]
                        ] += 1
                        if row["prospective_rules_status"] == AssessmentStatus.VALID.value:
                            prospective_counts[row["prospective_rules_state"]] += 1
        if row["admitted"]:
            admitted_rows.append(row)
    return {
        "assessment_status_counts_all_screened": all_screened_status_counts,
        "disposition_counts": disposition_counts,
        "eligibility_counts": eligibility_counts,
        "eligible_event_count": len(eligible_rows),
        "eligible_parent_event_cluster_count": len(
            {row["parent_event_cluster_id"] for row in eligible_rows}
        ),
        "issue_time_absent_event_count": len(issue_absent_rows),
        "issue_time_absent_parent_event_cluster_count": len(
            {row["parent_event_cluster_id"] for row in issue_absent_rows}
        ),
        "issue_time_assessment_status_counts_among_eligible": (issue_status_counts_among_eligible),
        "issue_time_cascade_counts_among_eligible": issue_counts,
        "issue_time_unknown_event_count": issue_counts[IssueTimeCascadeState.UNKNOWN.value],
        "primary_risk_set_event_count": len(admitted_rows),
        "primary_risk_set_parent_event_cluster_count": len(
            {row["parent_event_cluster_id"] for row in admitted_rows}
        ),
        "prospective_rules_assessment_status_counts_among_issue_time_absent": (
            prospective_status_counts_among_issue_absent
        ),
        "prospective_rules_counts_among_issue_time_absent": prospective_counts,
        "screened_event_count": len(rows),
        "screened_parent_event_cluster_count": len(
            {row["parent_event_cluster_id"] for row in rows}
        ),
        "technical_hold_event_count": disposition_counts[LandmarkDisposition.TECHNICAL_HOLD.value],
    }


def _validate_exact_count_tree(observed: object, expected: object, *, name: str) -> None:
    if type(expected) is dict:
        if type(observed) is not dict or set(observed) != set(expected):
            raise LandmarkRiskSetError(f"{name} has an unexpected schema")
        for key, expected_value in expected.items():
            _validate_exact_count_tree(
                observed[key],
                expected_value,
                name=f"{name}.{key}",
            )
        return
    if type(observed) is not int or observed != expected:
        raise LandmarkRiskSetError(f"{name} count drifted")


class FH1LandmarkManifest(_FactoryArtifact):
    """Exact one-row-per-screened-event accounting with event and cluster counts."""

    __slots__ = ("_canonical_bytes", "_manifest_sha256", "_provenance")

    @property
    def manifest_sha256(self) -> str:
        _validated_landmark_manifest_payload(self)
        return self._manifest_sha256

    @property
    def counts(self) -> dict[str, Any]:
        counts = _validated_landmark_manifest_payload(self)["counts"]
        return json.loads(json.dumps(counts))

    @property
    def event_ids(self) -> tuple[str, ...]:
        return tuple(row["event_id"] for row in _validated_landmark_manifest_payload(self)["rows"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_landmark_manifest_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_landmark_manifest_payload(self)["reason_codes"])

    def canonical_json_bytes(self) -> bytes:
        _validated_landmark_manifest_payload(self)
        return bytes(self._canonical_bytes)


def _validated_landmark_manifest_payload(manifest: FH1LandmarkManifest) -> dict[str, Any]:
    payload = _strict_internal_payload(
        manifest,
        exact_type=FH1LandmarkManifest,
        provenance=_LANDMARK_MANIFEST_PROVENANCE,
        digest_slot="_manifest_sha256",
        name="F-H1 landmark manifest",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "counts",
            "policy_sha256",
            "reason_codes",
            "rows",
            "schema_version",
            "screened_event_manifest_sha256",
        },
        name="F-H1 landmark manifest",
    )
    if payload["schema_version"] != LANDMARK_MANIFEST_SCHEMA_VERSION:
        raise LandmarkRiskSetError("unsupported landmark-manifest schema")
    _sha256_hex(payload["policy_sha256"], name="manifest policy digest")
    _sha256_hex(
        payload["screened_event_manifest_sha256"],
        name="screened-event manifest digest",
    )
    rows = payload["rows"]
    if type(rows) is not list or not rows or len(rows) > MAX_SCREENED_EVENTS:
        raise LandmarkRiskSetError("landmark manifest rows must be non-empty and bounded")
    rebuilt = [_validated_manifest_row(row) for row in rows]
    if rebuilt != sorted(rebuilt, key=lambda row: row["event_id"]):
        raise LandmarkRiskSetError("landmark manifest rows are not in canonical order")
    if len({row["event_id"] for row in rebuilt}) != len(rebuilt):
        raise LandmarkRiskSetError("duplicate event row in landmark manifest")
    expected_counts = _manifest_counts(rebuilt)
    _validate_exact_count_tree(payload["counts"], expected_counts, name="manifest counts")
    status_counts = expected_counts["assessment_status_counts_all_screened"]
    if any(
        sum(stage_counts.values()) != expected_counts["screened_event_count"]
        for stage_counts in status_counts.values()
    ):
        raise LandmarkRiskSetError("all-screened assessment-status accounting identity failed")
    if (
        sum(expected_counts["eligibility_counts"].values())
        != status_counts["eligibility"][AssessmentStatus.VALID.value]
    ):
        raise LandmarkRiskSetError("screened-event eligibility accounting identity failed")
    if (
        sum(expected_counts["issue_time_assessment_status_counts_among_eligible"].values())
        != expected_counts["eligible_event_count"]
        or sum(expected_counts["issue_time_cascade_counts_among_eligible"].values())
        != expected_counts["issue_time_assessment_status_counts_among_eligible"][
            AssessmentStatus.VALID.value
        ]
    ):
        raise LandmarkRiskSetError("eligible-event issue-time accounting identity failed")
    if (
        sum(
            expected_counts[
                "prospective_rules_assessment_status_counts_among_issue_time_absent"
            ].values()
        )
        != expected_counts["issue_time_absent_event_count"]
        or sum(expected_counts["prospective_rules_counts_among_issue_time_absent"].values())
        != expected_counts["prospective_rules_assessment_status_counts_among_issue_time_absent"][
            AssessmentStatus.VALID.value
        ]
    ):
        raise LandmarkRiskSetError("issue-time-ABSENT prospective-rules accounting identity failed")
    if (
        expected_counts["primary_risk_set_event_count"]
        != expected_counts["prospective_rules_counts_among_issue_time_absent"][
            ProspectiveRulesState.PASS.value
        ]
    ):
        raise LandmarkRiskSetError("primary risk-set accounting identity failed")
    if (
        sum(expected_counts["disposition_counts"].values())
        != expected_counts["screened_event_count"]
    ):
        raise LandmarkRiskSetError("landmark disposition accounting identity failed")
    _checked_persistent_only_reasons(payload["reason_codes"], name="landmark-manifest reason codes")
    _checked_authority(payload["authority"])
    return payload


def build_landmark_manifest(
    screened_event_manifest: ScreenedEventManifest,
    policy: LandmarkCandidatePolicy,
    records: tuple[FH1LandmarkRecord, ...],
) -> FH1LandmarkManifest:
    screened_payload = _validated_screened_manifest_payload(screened_event_manifest)
    _validated_policy_payload(policy)
    if type(records) is not tuple:
        raise TypeError("records must be an immutable tuple")
    if not records or len(records) > MAX_SCREENED_EVENTS:
        raise LandmarkRiskSetError("landmark record roster must be non-empty and bounded")
    if any(type(record) is not FH1LandmarkRecord for record in records):
        raise TypeError("records must contain exact FH1LandmarkRecord instances")
    record_payloads = [_validated_landmark_record_payload(record) for record in records]
    if len({payload["event_id"] for payload in record_payloads}) != len(record_payloads):
        raise LandmarkRiskSetError("duplicate event in landmark record roster")
    screened_by_id = {row["event_id"]: row for row in screened_payload["events"]}
    if {payload["event_id"] for payload in record_payloads} != set(screened_by_id):
        raise LandmarkRiskSetError(
            "landmark records must match the complete screened-event roster exactly"
        )
    for payload in record_payloads:
        screened = screened_by_id[payload["event_id"]]
        screened_event = ScreenedEvent(
            event_id=screened["event_id"],
            parent_event_cluster_id=screened["parent_event_cluster_id"],
            screening_record_sha256=screened["screening_record_sha256"],
        )
        if payload["parent_event_cluster_id"] != screened["parent_event_cluster_id"]:
            raise LandmarkRiskSetError("landmark parent-cluster binding drifted")
        if payload["screened_event_sha256"] != screened_event.entry_sha256:
            raise LandmarkRiskSetError("landmark screened-event binding drifted")
        if payload["policy_sha256"] != policy._policy_sha256:
            raise LandmarkRiskSetError("landmark policy binding drifted")
    rows = sorted(
        (_manifest_row(record) for record in records),
        key=lambda row: row["event_id"],
    )
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "counts": _manifest_counts(rows),
        "policy_sha256": policy._policy_sha256,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "rows": rows,
        "schema_version": LANDMARK_MANIFEST_SCHEMA_VERSION,
        "screened_event_manifest_sha256": screened_event_manifest._manifest_sha256,
    }
    manifest = object.__new__(FH1LandmarkManifest)
    raw = _canonical_bytes(payload)
    object.__setattr__(manifest, "_canonical_bytes", raw)
    object.__setattr__(manifest, "_manifest_sha256", _sha256(raw))
    object.__setattr__(manifest, "_provenance", _LANDMARK_MANIFEST_PROVENANCE)
    _validated_landmark_manifest_payload(manifest)
    return manifest


def validate_landmark_manifest(
    manifest: FH1LandmarkManifest,
    *,
    screened_event_manifest: ScreenedEventManifest,
    policy: LandmarkCandidatePolicy,
    records: tuple[FH1LandmarkRecord, ...],
) -> bool:
    _validated_landmark_manifest_payload(manifest)
    regenerated = build_landmark_manifest(screened_event_manifest, policy, records)
    if manifest._canonical_bytes != regenerated._canonical_bytes:
        raise LandmarkRiskSetError("landmark manifest differs from deterministic re-evaluation")
    if manifest._manifest_sha256 != regenerated._manifest_sha256:
        raise LandmarkRiskSetError("landmark manifest digest differs from re-evaluation")
    return True


__all__ = [
    "AssessmentStage",
    "AssessmentStatus",
    "CANDIDATE_POLICY_STATUS",
    "EligibilityAssessment",
    "EligibilityState",
    "FH1LandmarkManifest",
    "FH1LandmarkRecord",
    "ImmutableIssueTimeRecord",
    "IssueTimeCascadeAssessment",
    "IssueTimeCascadeState",
    "IssueTimeSnapshot",
    "LandmarkCandidatePolicy",
    "LandmarkDisposition",
    "LandmarkRiskSetError",
    "ProspectiveRulesAssessment",
    "ProspectiveRulesState",
    "ScreenedEvent",
    "ScreenedEventManifest",
    "TechnicalAssessmentFailure",
    "TechnicalFailureKind",
    "build_issue_time_snapshot",
    "build_landmark_candidate_policy",
    "build_landmark_manifest",
    "build_screened_event_manifest",
    "compose_landmark_record",
    "issue_eligibility_assessment",
    "issue_issue_time_cascade_assessment",
    "issue_prospective_rules_assessment",
    "record_technical_assessment_failure",
    "validate_landmark_manifest",
    "validate_landmark_record",
]
