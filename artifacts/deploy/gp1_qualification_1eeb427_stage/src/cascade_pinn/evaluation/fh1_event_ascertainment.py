"""Fail-closed, non-authorizing F-H1 event-source ascertainment bridge.

The objects in this module commit metadata and cryptographic digests only.  They
do not import source bytes, establish that a source census is complete, verify
an event label or parent-event cluster, freeze a scientific policy, or
authorize research/confirmatory use.  In particular, public-registry
feasibility metadata is never interpreted as permission to access or import a
source.

The bridge accounts for every logical event in one bounded source index and
replays :class:`~cascade_pinn.evaluation.fh1_landmark_risk_set.ScreenedEventManifest`.
Later endpoint, spillback, future-queue, model, and PINN information has no
accepted *typed* evidence channel.  Opaque non-spatial extracts are not replayed
from source bytes here, so semantic blinding remains explicitly unverified.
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

from .fh1_landmark_risk_set import (
    ScreenedEvent,
    ScreenedEventManifest,
    build_screened_event_manifest,
)

SOURCE_REGISTRATION_SCHEMA_VERSION: Final = "FH1-EVENT-SOURCE-REGISTRATION-v0.1"
EVENT_CENSUS_SCHEMA_VERSION: Final = "FH1-EVENT-CENSUS-SPEC-v0.1"
EVENT_SOURCE_INDEX_SCHEMA_VERSION: Final = "FH1-EVENT-SOURCE-INDEX-v0.1"
EVENT_CLASSIFIER_POLICY_SCHEMA_VERSION: Final = "FH1-EVENT-CLASSIFIER-POLICY-v0.1"
EVENT_CLASSIFICATION_RECEIPT_SCHEMA_VERSION: Final = "FH1-EVENT-CLASSIFICATION-RECEIPT-v0.1"
PARENT_CLUSTER_ASSIGNMENT_SCHEMA_VERSION: Final = "FH1-PARENT-EVENT-CLUSTER-ASSIGNMENT-v0.1"
SOURCE_SCREENED_ROSTER_BRIDGE_SCHEMA_VERSION: Final = "FH1-SOURCE-SCREENED-ROSTER-BRIDGE-v0.1"

MAX_SOURCE_EVENT_VERSIONS: Final = 100_000
MAX_LOGICAL_EVENTS: Final = 25_000
MAX_CRITERIA: Final = 256
MAX_CANONICAL_BYTES: Final = 64 * 1024 * 1024
MAX_SOURCE_RECORD_BYTES: Final = 64 * 1024 * 1024
MAX_AGGREGATE_SOURCE_RECORD_BYTES: Final = 256 * 1024 * 1024
MAX_VERSIONS_PER_LOGICAL_EVENT: Final = 1_024

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")

_PERSISTENT_REASON_CODES: Final = (
    "ASCERTAINMENT_NOT_BOUND_TO_LANDMARK_ELIGIBILITY",
    "CLASSIFIER_POLICY_DRAFT_NOT_FROZEN",
    "EVENT_CLASSIFICATIONS_NOT_INDEPENDENTLY_VERIFIED",
    "EVIDENCE_EXTRACTION_NOT_REPLAYED_FROM_SOURCE_BYTES",
    "EVENT_SOURCE_IMPORT_NOT_AUTHORIZED",
    "ISSUE_TIME_ORIGIN_NOT_BOUND",
    "OUTCOME_BLINDING_NOT_INDEPENDENTLY_VERIFIED",
    "PARENT_EVENT_CLUSTER_ASSIGNMENTS_NOT_INDEPENDENTLY_VERIFIED",
    "PUBLIC_REGISTRY_METADATA_IS_NOT_IMPORT_AUTHORIZATION",
    "RESEARCH_AND_CONFIRMATORY_USE_NOT_AUTHORIZED",
    "SOURCE_CENSUS_COMPLETENESS_NOT_INDEPENDENTLY_VERIFIED",
    "SOURCE_LICENSE_ACCESS_AND_SENSITIVITY_NOT_CLEARED",
    "SOURCE_EVENT_IDENTIFIERS_NOT_VERIFIED_PSEUDONYMIZED",
)

_AUTHORITY_FLAGS: Final = MappingProxyType(
    {
        "classifier_policy_frozen": False,
        "confirmatory_use_authorized": False,
        "ascertainment_bound_to_landmark_eligibility": False,
        "event_classifications_verified": False,
        "evidence_extraction_replayed_from_source_bytes": False,
        "event_source_import_authorized": False,
        "issue_time_origin_bound": False,
        "outcome_blinding_verified": False,
        "parent_event_cluster_assignments_verified": False,
        "research_use_authorized": False,
        "scientific_claim_established": False,
        "source_census_completeness_verified": False,
        "source_license_access_sensitivity_cleared": False,
        "source_event_identifiers_verified_pseudonymized": False,
    }
)

_SOURCE_PROVENANCE = object()
_CENSUS_PROVENANCE = object()
_INDEX_PROVENANCE = object()
_POLICY_PROVENANCE = object()
_RECEIPT_PROVENANCE = object()
_ASSIGNMENT_PROVENANCE = object()
_BRIDGE_PROVENANCE = object()


class EventAscertainmentError(ValueError):
    """Raised when source ascertainment cannot be replayed exactly."""


class _ExplicitState(StrEnum):
    def __bool__(self) -> bool:
        raise TypeError(f"{type(self).__name__} has no implicit truth value")


class CriterionState(_ExplicitState):
    """Three-state result for one prospectively specified event criterion."""

    PRESENT = "PRESENT"
    ABSENT = "ABSENT"
    UNKNOWN = "UNKNOWN"


class EventScreeningDecision(_ExplicitState):
    """Mechanical conjunction of all criterion states."""

    ELIGIBLE = "ELIGIBLE"
    INELIGIBLE = "INELIGIBLE"
    UNKNOWN = "UNKNOWN"


class EventIntrinsicEvidenceKind(_ExplicitState):
    """Allowlisted source-event facts that predate the evidence cutoff."""

    EVENT_CLEARANCE = "EVENT_CLEARANCE"
    EVENT_LOCATION = "EVENT_LOCATION"
    EVENT_OCCURRENCE = "EVENT_OCCURRENCE"
    EVENT_ONSET_TIME = "EVENT_ONSET_TIME"
    EVENT_SEVERITY = "EVENT_SEVERITY"
    EVENT_TYPE = "EVENT_TYPE"
    LANE_OR_LINK_BLOCKAGE = "LANE_OR_LINK_BLOCKAGE"
    SUPPLY_LOSS = "SUPPLY_LOSS"


class CriterionReason(_ExplicitState):
    """State-compatible reason; parser failures never become receipt states."""

    INTRINSIC_EVIDENCE_AMBIGUOUS = "INTRINSIC_EVIDENCE_AMBIGUOUS"
    INTRINSIC_EVIDENCE_CONFLICTING = "INTRINSIC_EVIDENCE_CONFLICTING"
    INTRINSIC_EVIDENCE_INSUFFICIENT = "INTRINSIC_EVIDENCE_INSUFFICIENT"
    INTRINSIC_EVIDENCE_MISSING = "INTRINSIC_EVIDENCE_MISSING"
    INTRINSIC_EVIDENCE_REFUTES_CRITERION = "INTRINSIC_EVIDENCE_REFUTES_CRITERION"
    INTRINSIC_EVIDENCE_SATISFIES_CRITERION = "INTRINSIC_EVIDENCE_SATISFIES_CRITERION"


class ParentClusterBasisKind(_ExplicitState):
    """Allowlisted event-intrinsic basis for parent-event clustering."""

    DUPLICATE_SOURCE_REPORT = "DUPLICATE_SOURCE_REPORT"
    OVERLAPPING_EVENT_INTERVAL_AND_SHARED_DIRECTED_CORRIDOR = (
        "OVERLAPPING_EVENT_INTERVAL_AND_SHARED_DIRECTED_CORRIDOR"
    )
    SAME_OPERATIONAL_EPISODE = "SAME_OPERATIONAL_EPISODE"


class FrozenLocationUnitKind(_ExplicitState):
    """Directed location units compatible with the prospective-origin protocol."""

    DIRECTED_ROAD_LINK = "DIRECTED_ROAD_LINK"
    PRESPECIFIED_DIRECTED_CORRIDOR = "PRESPECIFIED_DIRECTED_CORRIDOR"
    SIGNAL_MOVEMENT = "SIGNAL_MOVEMENT"


FORBIDDEN_EVIDENCE_KINDS: Final = (
    "ENDPOINT",
    "FUTURE_QUEUE",
    "MODEL_OUTPUT",
    "PINN_OUTPUT",
    "POST_CUTOFF",
    "SPILLBACK",
)

TARGET_EVENT_CLASS: Final = "unplanned_abrupt_localized_supply_loss"
REQUIRED_CRITERIA: Final = (
    "ABRUPT",
    "LOCALIZED",
    "PRIMARY_EVENT_CLASS_ALLOWED",
    "ROAD_SUPPLY_LOSS",
    "SPATIALLY_IDENTIFIABLE",
    "UNIQUE_FROZEN_LOCATION",
    "UNPLANNED",
)
_CRITERION_COMPATIBLE_EVIDENCE: Final = MappingProxyType(
    {
        "ABRUPT": (EventIntrinsicEvidenceKind.EVENT_ONSET_TIME.value,),
        "LOCALIZED": (EventIntrinsicEvidenceKind.EVENT_LOCATION.value,),
        "PRIMARY_EVENT_CLASS_ALLOWED": (EventIntrinsicEvidenceKind.EVENT_TYPE.value,),
        "ROAD_SUPPLY_LOSS": (
            EventIntrinsicEvidenceKind.LANE_OR_LINK_BLOCKAGE.value,
            EventIntrinsicEvidenceKind.SUPPLY_LOSS.value,
        ),
        "SPATIALLY_IDENTIFIABLE": (EventIntrinsicEvidenceKind.EVENT_LOCATION.value,),
        "UNIQUE_FROZEN_LOCATION": (EventIntrinsicEvidenceKind.EVENT_LOCATION.value,),
        "UNPLANNED": (EventIntrinsicEvidenceKind.EVENT_TYPE.value,),
    }
)
_PRIMARY_EVENT_CLASS_SEMANTICS: Final = {
    "excluded": [
        "DEMAND_SURGE",
        "MULTI_LOCATION_EVENT",
        "NAVIGATION_REROUTING_CONCENTRATION",
        "PERMANENT_NETWORK_DESTRUCTION",
        "PURE_SIGNAL_FAILURE",
        "WEATHER_OR_DISASTER_EVENT",
    ],
    "included": [
        "ROAD_INCIDENT_LANE_BLOCKAGE",
        "UNPLANNED_TEMPORARY_LANE_CLOSURE",
        "UNPLANNED_TEMPORARY_LOCAL_FULL_CLOSURE",
    ],
    "unknown_rule": "INSUFFICIENT_OR_CONFLICTING_EVENT_INTRINSIC_EVIDENCE",
}


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise EventAscertainmentError(f"{name} is not a safe identifier")
    return value


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise EventAscertainmentError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _exact_int(value: object, *, name: str, maximum: int) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if value < 0 or value > maximum:
        raise EventAscertainmentError(f"{name} is outside its allowed bounds")
    return value


def _aware_utc(value: object, *, name: str) -> datetime:
    if type(value) is not datetime:
        raise TypeError(f"{name} must be an exact datetime")
    if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
        raise EventAscertainmentError(f"{name} must be timezone-aware UTC")
    return value.astimezone(UTC)


def _time_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object, *, name: str) -> datetime:
    if type(value) is not str or not value.endswith("Z"):
        raise EventAscertainmentError(f"{name} is not a canonical UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise EventAscertainmentError(f"{name} is not a canonical UTC timestamp") from exc
    parsed = _aware_utc(parsed, name=name)
    if _time_text(parsed) != value:
        raise EventAscertainmentError(f"{name} is not a canonical UTC timestamp")
    return parsed


def _exact_keys(value: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        raise EventAscertainmentError(f"{name} has an unexpected schema")
    return value


def _canonical_bytes(payload: object) -> bytes:
    raw = (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    if len(raw) > MAX_CANONICAL_BYTES:
        raise EventAscertainmentError("canonical artifact exceeds the byte cap")
    return raw


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _checked_authority(value: object) -> dict[str, Any]:
    payload = _exact_keys(value, set(_AUTHORITY_FLAGS), name="authority flags")
    if any(type(item) is not bool for item in payload.values()):
        raise EventAscertainmentError("authority flags must be exact booleans")
    if payload != dict(_AUTHORITY_FLAGS):
        raise EventAscertainmentError("all authority flags must remain false")
    return payload


def _checked_reasons(value: object) -> tuple[str, ...]:
    if type(value) is not list:
        raise EventAscertainmentError("reason codes must be a canonical array")
    checked = tuple(_identifier(item, name="reason code") for item in value)
    if checked != _PERSISTENT_REASON_CODES:
        raise EventAscertainmentError("persistent non-authority reasons drifted")
    return checked


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


def _strict_payload(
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
        raise EventAscertainmentError(f"{name} was not factory-issued")
    raw = getattr(artifact, "_canonical_bytes", None)
    digest = getattr(artifact, digest_slot, None)
    if type(raw) is not bytes or type(digest) is not str:
        raise EventAscertainmentError(f"{name} sealed fields are incomplete")
    if len(raw) > MAX_CANONICAL_BYTES:
        raise EventAscertainmentError(f"{name} canonical bytes exceed the byte cap")
    if _sha256(raw) != digest:
        raise EventAscertainmentError(f"{name} digest does not bind canonical bytes")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EventAscertainmentError(f"{name} canonical bytes are invalid") from exc
    if _canonical_bytes(payload) != raw:
        raise EventAscertainmentError(f"{name} bytes are not canonical JSON")
    if type(payload) is not dict:
        raise EventAscertainmentError(f"{name} payload must be an object")
    return payload


def _seal(cls: type, payload: dict[str, Any], *, digest_slot: str, provenance: object) -> Any:
    artifact = object.__new__(cls)
    raw = _canonical_bytes(payload)
    object.__setattr__(artifact, "_canonical_bytes", raw)
    object.__setattr__(artifact, digest_slot, _sha256(raw))
    object.__setattr__(artifact, "_provenance", provenance)
    return artifact


class _CommonArtifact(_FactoryArtifact):
    __slots__ = ()

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _payload_for(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_payload_for(self)["reason_codes"])

    def canonical_json_bytes(self) -> bytes:
        _payload_for(self)
        return bytes(self._canonical_bytes)


def _payload_for(artifact: _CommonArtifact) -> dict[str, Any]:
    validators = {
        EventSourceRegistration: _validated_source_payload,
        EventCensusSpec: _validated_census_payload,
        EventSourceIndex: _validated_index_payload,
        EventClassifierPolicy: _validated_policy_payload,
        EventClassificationReceipt: _validated_receipt_payload,
        ParentEventClusterAssignment: _validated_assignment_payload,
        FH1SourceScreenedRosterBridge: _validated_bridge_payload,
    }
    validator = validators.get(type(artifact))
    if validator is None:
        raise TypeError("unknown ascertainment artifact type")
    return validator(artifact)


@dataclass(frozen=True, slots=True)
class SourceEventVersion:
    """Metadata-only commitment for one immutable source-event revision."""

    source_id: str
    source_event_version_id: str
    logical_event_id: str
    revision_sequence: int
    event_record_sha256: str
    event_at: datetime
    received_at: datetime
    available_at: datetime

    def __post_init__(self) -> None:
        _identifier(self.source_id, name="source id")
        _identifier(self.source_event_version_id, name="source event version id")
        _identifier(self.logical_event_id, name="logical event id")
        _exact_int(self.revision_sequence, name="revision sequence", maximum=2**31 - 1)
        _sha256_hex(self.event_record_sha256, name="event record digest")
        event_at = _aware_utc(self.event_at, name="event_at")
        received_at = _aware_utc(self.received_at, name="received_at")
        available_at = _aware_utc(self.available_at, name="available_at")
        if not event_at <= received_at <= available_at:
            raise EventAscertainmentError(
                "source-event clocks must satisfy event_at <= received_at <= available_at"
            )

    @property
    def entry_sha256(self) -> str:
        return _sha256(_canonical_bytes(_source_event_version_payload(self)))


@dataclass(frozen=True, slots=True)
class SourceEventVersionInput:
    """Transient byte-bearing input; raw bytes are verified and never serialized."""

    version: SourceEventVersion
    raw_record_bytes: bytes

    def __post_init__(self) -> None:
        if type(self.version) is not SourceEventVersion:
            raise TypeError("version must have exact type SourceEventVersion")
        SourceEventVersion.__post_init__(self.version)
        if type(self.raw_record_bytes) is not bytes:
            raise TypeError("raw_record_bytes must be exact bytes")
        if not self.raw_record_bytes or len(self.raw_record_bytes) > MAX_SOURCE_RECORD_BYTES:
            raise EventAscertainmentError("raw source-event record is empty or exceeds byte cap")
        # Digest verification is deliberately deferred until the index builder has
        # applied tuple-length and aggregate-byte rejection preflights.


@dataclass(frozen=True, slots=True)
class CriterionAssessment:
    """One criterion state and, when present, a metadata-only evidence binding."""

    criterion_id: str
    state: CriterionState
    reason: CriterionReason
    evidence_kind: EventIntrinsicEvidenceKind | None = None
    source_event_version_sha256: str | None = None
    evidence_extract_sha256: str | None = None

    def __post_init__(self) -> None:
        _criterion_assessment_payload(self)


@dataclass(frozen=True, slots=True)
class ParentClusterBasis:
    """Typed clustering basis without outcome/model/future traffic-state fields."""

    kind: ParentClusterBasisKind
    basis_reference_id: str
    selected_source_event_version_sha256: str
    shared_directed_corridor_reference_id: str | None = None
    overlap_interval_start_at: datetime | None = None
    overlap_interval_end_at: datetime | None = None

    def __post_init__(self) -> None:
        _parent_cluster_basis_payload(self)


@dataclass(frozen=True, slots=True)
class CriterionAssessmentInput:
    """Transient evidence bytes whose digest is committed by a receipt."""

    assessment: CriterionAssessment
    raw_evidence_extract_bytes: bytes | None = None

    def __post_init__(self) -> None:
        if type(self.assessment) is not CriterionAssessment:
            raise TypeError("assessment must have exact type CriterionAssessment")
        row = _criterion_assessment_payload(self.assessment)
        raw = self.raw_evidence_extract_bytes
        if row["evidence_extract_sha256"] is None:
            if raw is not None:
                raise EventAscertainmentError(
                    "evidence bytes are forbidden without a digest binding"
                )
            return
        if type(raw) is not bytes:
            raise TypeError("raw_evidence_extract_bytes must be exact bytes")
        if not raw or len(raw) > MAX_SOURCE_RECORD_BYTES:
            raise EventAscertainmentError("criterion evidence bytes are empty or exceed byte cap")
        if _sha256(raw) != row["evidence_extract_sha256"]:
            raise EventAscertainmentError("criterion evidence digest does not match exact bytes")


def _source_event_version_payload(version: SourceEventVersion) -> dict[str, Any]:
    if type(version) is not SourceEventVersion:
        raise TypeError("source event versions must have exact type SourceEventVersion")
    SourceEventVersion.__post_init__(version)
    return {
        "available_at": _time_text(version.available_at),
        "event_at": _time_text(version.event_at),
        "event_record_sha256": version.event_record_sha256,
        "logical_event_id": version.logical_event_id,
        "received_at": _time_text(version.received_at),
        "revision_sequence": version.revision_sequence,
        "source_event_version_id": version.source_event_version_id,
        "source_id": version.source_id,
    }


def _source_event_version_from_row(row: object) -> SourceEventVersion:
    payload = _exact_keys(
        row,
        {
            "available_at",
            "event_at",
            "event_record_byte_count",
            "event_record_sha256",
            "logical_event_id",
            "received_at",
            "revision_sequence",
            "source_event_version_id",
            "source_id",
            "version_entry_sha256",
        },
        name="source-event version row",
    )
    version = SourceEventVersion(
        source_id=payload["source_id"],
        source_event_version_id=payload["source_event_version_id"],
        logical_event_id=payload["logical_event_id"],
        revision_sequence=payload["revision_sequence"],
        event_record_sha256=payload["event_record_sha256"],
        event_at=_parse_time(payload["event_at"], name="source-event event_at"),
        received_at=_parse_time(payload["received_at"], name="source-event received_at"),
        available_at=_parse_time(payload["available_at"], name="source-event available_at"),
    )
    _exact_int(
        payload["event_record_byte_count"],
        name="source-event record byte count",
        maximum=MAX_SOURCE_RECORD_BYTES,
    )
    if payload["event_record_byte_count"] == 0:
        raise EventAscertainmentError("source-event record byte count must be positive")
    if (
        _sha256_hex(payload["version_entry_sha256"], name="version entry digest")
        != version.entry_sha256
    ):
        raise EventAscertainmentError("source-event version entry digest drifted")
    return version


def _criterion_assessment_payload(assessment: CriterionAssessment) -> dict[str, Any]:
    if type(assessment) is not CriterionAssessment:
        raise TypeError("criterion assessments must have exact type CriterionAssessment")
    criterion_id = _identifier(assessment.criterion_id, name="criterion id")
    if type(assessment.state) is not CriterionState:
        raise TypeError("criterion state must have exact type CriterionState")
    if type(assessment.reason) is not CriterionReason:
        raise TypeError("criterion reason must have exact type CriterionReason")
    allowed_reasons = {
        CriterionState.PRESENT: {CriterionReason.INTRINSIC_EVIDENCE_SATISFIES_CRITERION},
        CriterionState.ABSENT: {CriterionReason.INTRINSIC_EVIDENCE_REFUTES_CRITERION},
        CriterionState.UNKNOWN: {
            CriterionReason.INTRINSIC_EVIDENCE_AMBIGUOUS,
            CriterionReason.INTRINSIC_EVIDENCE_CONFLICTING,
            CriterionReason.INTRINSIC_EVIDENCE_INSUFFICIENT,
            CriterionReason.INTRINSIC_EVIDENCE_MISSING,
        },
    }
    if assessment.reason not in allowed_reasons[assessment.state]:
        raise EventAscertainmentError("criterion reason is incompatible with criterion state")
    optional = (
        assessment.evidence_kind,
        assessment.source_event_version_sha256,
        assessment.evidence_extract_sha256,
    )
    if all(value is None for value in optional):
        if assessment.state is not CriterionState.UNKNOWN:
            raise EventAscertainmentError("PRESENT/ABSENT criterion states require evidence")
        if assessment.reason is not CriterionReason.INTRINSIC_EVIDENCE_MISSING:
            raise EventAscertainmentError(
                "evidence-free UNKNOWN must explicitly mean intrinsic evidence missing"
            )
        evidence_kind = None
        source_version_sha = None
        extract_sha = None
    elif any(value is None for value in optional):
        raise EventAscertainmentError(
            "criterion evidence bindings must be all present or all absent"
        )
    else:
        if assessment.reason is CriterionReason.INTRINSIC_EVIDENCE_MISSING:
            raise EventAscertainmentError(
                "evidence-bound UNKNOWN cannot use the missing-evidence reason"
            )
        if type(assessment.evidence_kind) is not EventIntrinsicEvidenceKind:
            supplied = str(assessment.evidence_kind).upper()
            if any(token in supplied for token in FORBIDDEN_EVIDENCE_KINDS):
                raise EventAscertainmentError("forbidden future/outcome/model evidence kind")
            raise TypeError("evidence kind must be an allowlisted EventIntrinsicEvidenceKind")
        evidence_kind = assessment.evidence_kind.value
        source_version_sha = _sha256_hex(
            assessment.source_event_version_sha256,
            name="criterion source-event version digest",
        )
        extract_sha = _sha256_hex(
            assessment.evidence_extract_sha256,
            name="criterion evidence extract digest",
        )
    return {
        "criterion_id": criterion_id,
        "evidence_extract_sha256": extract_sha,
        "evidence_kind": evidence_kind,
        "reason": assessment.reason.value,
        "source_event_version_sha256": source_version_sha,
        "state": assessment.state.value,
    }


def _parent_cluster_basis_payload(basis: ParentClusterBasis) -> dict[str, Any]:
    if type(basis) is not ParentClusterBasis:
        raise TypeError("cluster basis must have exact type ParentClusterBasis")
    if type(basis.kind) is not ParentClusterBasisKind:
        raise TypeError("cluster basis kind must have exact type ParentClusterBasisKind")
    reference_id = _identifier(basis.basis_reference_id, name="cluster basis reference id")
    selected_sha = _sha256_hex(
        basis.selected_source_event_version_sha256,
        name="cluster basis selected source-version digest",
    )
    corridor = basis.shared_directed_corridor_reference_id
    start = basis.overlap_interval_start_at
    end = basis.overlap_interval_end_at
    if basis.kind is ParentClusterBasisKind.OVERLAPPING_EVENT_INTERVAL_AND_SHARED_DIRECTED_CORRIDOR:
        if corridor is None or start is None or end is None:
            raise EventAscertainmentError(
                "overlap/corridor cluster basis requires corridor and interval"
            )
        checked_corridor: str | None = _identifier(
            corridor, name="shared directed corridor reference id"
        )
        checked_start = _aware_utc(start, name="cluster overlap start")
        checked_end = _aware_utc(end, name="cluster overlap end")
        if checked_start >= checked_end:
            raise EventAscertainmentError("cluster overlap interval must have positive duration")
        start_text: str | None = _time_text(checked_start)
        end_text: str | None = _time_text(checked_end)
    else:
        if corridor is not None or start is not None or end is not None:
            raise EventAscertainmentError(
                "duplicate/episode cluster basis forbids overlap/corridor fields"
            )
        checked_corridor = None
        start_text = None
        end_text = None
    return {
        "basis_kind": basis.kind.value,
        "basis_reference_id": reference_id,
        "overlap_interval_end_at": end_text,
        "overlap_interval_start_at": start_text,
        "selected_source_event_version_sha256": selected_sha,
        "shared_directed_corridor_reference_id": checked_corridor,
    }


def _checked_parent_cluster_basis(value: object) -> dict[str, Any]:
    row = _exact_keys(
        value,
        {
            "basis_kind",
            "basis_reference_id",
            "overlap_interval_end_at",
            "overlap_interval_start_at",
            "selected_source_event_version_sha256",
            "shared_directed_corridor_reference_id",
        },
        name="parent-cluster basis",
    )
    start_value = row["overlap_interval_start_at"]
    end_value = row["overlap_interval_end_at"]
    basis = ParentClusterBasis(
        kind=ParentClusterBasisKind(row["basis_kind"]),
        basis_reference_id=row["basis_reference_id"],
        selected_source_event_version_sha256=row["selected_source_event_version_sha256"],
        shared_directed_corridor_reference_id=row["shared_directed_corridor_reference_id"],
        overlap_interval_start_at=(
            None if start_value is None else _parse_time(start_value, name="cluster overlap start")
        ),
        overlap_interval_end_at=(
            None if end_value is None else _parse_time(end_value, name="cluster overlap end")
        ),
    )
    rebuilt = _parent_cluster_basis_payload(basis)
    if rebuilt != row:
        raise EventAscertainmentError("parent-cluster basis is not canonical")
    return dict(row)


class EventSourceRegistration(_CommonArtifact):
    """Metadata-only source registration that conveys no import permission."""

    __slots__ = ("_canonical_bytes", "_provenance", "_registration_sha256")

    @property
    def registration_sha256(self) -> str:
        _validated_source_payload(self)
        return self._registration_sha256

    @property
    def source_id(self) -> str:
        return str(_validated_source_payload(self)["source_id"])


def _validated_source_payload(source: EventSourceRegistration) -> dict[str, Any]:
    payload = _strict_payload(
        source,
        exact_type=EventSourceRegistration,
        provenance=_SOURCE_PROVENANCE,
        digest_slot="_registration_sha256",
        name="event-source registration",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "observed_at",
            "raw_sensitive_bytes_stored",
            "reason_codes",
            "registry_id",
            "registry_record_sha256",
            "schema_version",
            "source_id",
            "source_metadata_sha256",
            "source_snapshot_manifest_sha256",
        },
        name="event-source registration",
    )
    if payload["schema_version"] != SOURCE_REGISTRATION_SCHEMA_VERSION:
        raise EventAscertainmentError("unsupported source-registration schema")
    _identifier(payload["source_id"], name="source id")
    _identifier(payload["registry_id"], name="registry id")
    for field in (
        "registry_record_sha256",
        "source_metadata_sha256",
        "source_snapshot_manifest_sha256",
    ):
        _sha256_hex(payload[field], name=field)
    _parse_time(payload["observed_at"], name="source observed_at")
    if type(payload["raw_sensitive_bytes_stored"]) is not bool:
        raise TypeError("raw_sensitive_bytes_stored must be an exact boolean")
    if payload["raw_sensitive_bytes_stored"] is not False:
        raise EventAscertainmentError(
            "ascertainment artifacts must never store raw sensitive bytes"
        )
    _checked_reasons(payload["reason_codes"])
    _checked_authority(payload["authority"])
    return payload


def register_event_source(
    *,
    source_id: str,
    registry_id: str,
    registry_record_sha256: str,
    source_metadata_sha256: str,
    source_snapshot_manifest_sha256: str,
    observed_at: datetime,
) -> EventSourceRegistration:
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "observed_at": _time_text(_aware_utc(observed_at, name="source observed_at")),
        "raw_sensitive_bytes_stored": False,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "registry_id": _identifier(registry_id, name="registry id"),
        "registry_record_sha256": _sha256_hex(
            registry_record_sha256, name="registry record digest"
        ),
        "schema_version": SOURCE_REGISTRATION_SCHEMA_VERSION,
        "source_id": _identifier(source_id, name="source id"),
        "source_metadata_sha256": _sha256_hex(
            source_metadata_sha256, name="source metadata digest"
        ),
        "source_snapshot_manifest_sha256": _sha256_hex(
            source_snapshot_manifest_sha256, name="source snapshot manifest digest"
        ),
    }
    source = _seal(
        EventSourceRegistration,
        payload,
        digest_slot="_registration_sha256",
        provenance=_SOURCE_PROVENANCE,
    )
    _validated_source_payload(source)
    return source


class EventCensusSpec(_CommonArtifact):
    """Bounded candidate census and immutable evidence cutoff."""

    __slots__ = ("_canonical_bytes", "_census_sha256", "_provenance")

    @property
    def census_sha256(self) -> str:
        _validated_census_payload(self)
        return self._census_sha256

    @property
    def source_registration_sha256(self) -> str:
        return str(_validated_census_payload(self)["source_registration_sha256"])

    @property
    def evidence_cutoff_at(self) -> datetime:
        return _parse_time(
            _validated_census_payload(self)["evidence_cutoff_at"], name="evidence cutoff"
        )


def _validated_census_payload(census: EventCensusSpec) -> dict[str, Any]:
    payload = _strict_payload(
        census,
        exact_type=EventCensusSpec,
        provenance=_CENSUS_PROVENANCE,
        digest_slot="_census_sha256",
        name="event-census specification",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "census_end_at_exclusive",
            "census_id",
            "census_protocol_sha256",
            "census_start_at_inclusive",
            "evidence_cutoff_at",
            "expected_logical_event_count",
            "expected_source_page_count",
            "expected_source_version_count",
            "page_coverage_manifest_byte_count",
            "page_coverage_manifest_sha256",
            "reason_codes",
            "schema_version",
            "source_query_receipt_byte_count",
            "source_query_receipt_sha256",
            "source_registration_sha256",
        },
        name="event-census specification",
    )
    if payload["schema_version"] != EVENT_CENSUS_SCHEMA_VERSION:
        raise EventAscertainmentError("unsupported event-census schema")
    _identifier(payload["census_id"], name="census id")
    _sha256_hex(payload["source_registration_sha256"], name="source-registration digest")
    _sha256_hex(payload["census_protocol_sha256"], name="census protocol digest")
    _sha256_hex(payload["page_coverage_manifest_sha256"], name="page coverage digest")
    _sha256_hex(payload["source_query_receipt_sha256"], name="source query receipt digest")
    for field, maximum in (
        ("expected_logical_event_count", MAX_LOGICAL_EVENTS),
        ("expected_source_page_count", MAX_SOURCE_EVENT_VERSIONS),
        ("expected_source_version_count", MAX_SOURCE_EVENT_VERSIONS),
        ("page_coverage_manifest_byte_count", MAX_SOURCE_RECORD_BYTES),
        ("source_query_receipt_byte_count", MAX_SOURCE_RECORD_BYTES),
    ):
        if _exact_int(payload[field], name=field, maximum=maximum) == 0:
            raise EventAscertainmentError(f"{field} must be positive")
    if payload["expected_logical_event_count"] > payload["expected_source_version_count"]:
        raise EventAscertainmentError("logical-event count cannot exceed source-version count")
    start = _parse_time(payload["census_start_at_inclusive"], name="census start")
    end = _parse_time(payload["census_end_at_exclusive"], name="census end")
    cutoff = _parse_time(payload["evidence_cutoff_at"], name="evidence cutoff")
    if not start < end <= cutoff:
        raise EventAscertainmentError("census clocks must satisfy start < end <= evidence cutoff")
    _checked_reasons(payload["reason_codes"])
    _checked_authority(payload["authority"])
    return payload


def build_event_census_spec(
    source: EventSourceRegistration,
    *,
    census_id: str,
    census_protocol_sha256: str,
    census_start_at_inclusive: datetime,
    census_end_at_exclusive: datetime,
    evidence_cutoff_at: datetime,
    expected_logical_event_count: int,
    expected_source_version_count: int,
    expected_source_page_count: int,
    raw_source_query_receipt_bytes: bytes,
    raw_page_coverage_manifest_bytes: bytes,
) -> EventCensusSpec:
    _validated_source_payload(source)
    start = _aware_utc(census_start_at_inclusive, name="census start")
    end = _aware_utc(census_end_at_exclusive, name="census end")
    cutoff = _aware_utc(evidence_cutoff_at, name="evidence cutoff")
    if not start < end <= cutoff:
        raise EventAscertainmentError("census clocks must satisfy start < end <= evidence cutoff")
    logical_count = _exact_int(
        expected_logical_event_count,
        name="expected logical-event count",
        maximum=MAX_LOGICAL_EVENTS,
    )
    version_count = _exact_int(
        expected_source_version_count,
        name="expected source-version count",
        maximum=MAX_SOURCE_EVENT_VERSIONS,
    )
    page_count = _exact_int(
        expected_source_page_count,
        name="expected source-page count",
        maximum=MAX_SOURCE_EVENT_VERSIONS,
    )
    if logical_count == 0 or version_count == 0 or page_count == 0:
        raise EventAscertainmentError("expected source census counts must be positive")
    if logical_count > version_count:
        raise EventAscertainmentError("logical-event count cannot exceed source-version count")
    for raw, name in (
        (raw_source_query_receipt_bytes, "raw_source_query_receipt_bytes"),
        (raw_page_coverage_manifest_bytes, "raw_page_coverage_manifest_bytes"),
    ):
        if type(raw) is not bytes:
            raise TypeError(f"{name} must be exact bytes")
        if not raw or len(raw) > MAX_SOURCE_RECORD_BYTES:
            raise EventAscertainmentError(f"{name} is empty or exceeds the byte cap")
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "census_end_at_exclusive": _time_text(end),
        "census_id": _identifier(census_id, name="census id"),
        "census_protocol_sha256": _sha256_hex(
            census_protocol_sha256, name="census protocol digest"
        ),
        "census_start_at_inclusive": _time_text(start),
        "evidence_cutoff_at": _time_text(cutoff),
        "expected_logical_event_count": logical_count,
        "expected_source_page_count": page_count,
        "expected_source_version_count": version_count,
        "page_coverage_manifest_byte_count": len(raw_page_coverage_manifest_bytes),
        "page_coverage_manifest_sha256": _sha256(raw_page_coverage_manifest_bytes),
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "schema_version": EVENT_CENSUS_SCHEMA_VERSION,
        "source_query_receipt_byte_count": len(raw_source_query_receipt_bytes),
        "source_query_receipt_sha256": _sha256(raw_source_query_receipt_bytes),
        "source_registration_sha256": source._registration_sha256,
    }
    census = _seal(
        EventCensusSpec,
        payload,
        digest_slot="_census_sha256",
        provenance=_CENSUS_PROVENANCE,
    )
    _validated_census_payload(census)
    return census


class EventSourceIndex(_CommonArtifact):
    """Complete caller-declared source-event versions available by the cutoff."""

    __slots__ = ("_canonical_bytes", "_index_sha256", "_provenance")

    @property
    def index_sha256(self) -> str:
        _validated_index_payload(self)
        return self._index_sha256

    @property
    def source_registration_sha256(self) -> str:
        return str(_validated_index_payload(self)["source_registration_sha256"])

    @property
    def census_sha256(self) -> str:
        return str(_validated_index_payload(self)["census_sha256"])

    @property
    def versions(self) -> tuple[SourceEventVersion, ...]:
        return tuple(
            _source_event_version_from_row(row)
            for row in _validated_index_payload(self)["versions"]
        )

    @property
    def logical_event_ids(self) -> tuple[str, ...]:
        return tuple(
            row["logical_event_id"] for row in _validated_index_payload(self)["selected_versions"]
        )

    @property
    def logical_event_count(self) -> int:
        return int(_validated_index_payload(self)["logical_event_count"])


def _checked_index_rows(
    payload: dict[str, Any], *, census_payload: dict[str, Any] | None = None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rows = payload["versions"]
    if type(rows) is not list or not rows or len(rows) > MAX_SOURCE_EVENT_VERSIONS:
        raise EventAscertainmentError("source-event version roster must be non-empty and bounded")
    rebuilt: list[dict[str, Any]] = []
    versions: list[SourceEventVersion] = []
    for row in rows:
        version = _source_event_version_from_row(row)
        versions.append(version)
        rebuilt.append(dict(row))
    expected_order = sorted(
        rebuilt,
        key=lambda row: (
            row["logical_event_id"],
            row["revision_sequence"],
            row["source_event_version_id"],
        ),
    )
    if rebuilt != expected_order:
        raise EventAscertainmentError("source-event versions are not in canonical order")
    if len({version.source_event_version_id for version in versions}) != len(versions):
        raise EventAscertainmentError("duplicate source-event version id")
    if len({version.entry_sha256 for version in versions}) != len(versions):
        raise EventAscertainmentError("duplicate source-event version entry digest")
    if len({version.event_record_sha256 for version in versions}) != len(versions):
        raise EventAscertainmentError(
            "duplicate raw event-record digest cannot represent distinct source versions"
        )
    logical_ids = {version.logical_event_id for version in versions}
    if len(logical_ids) > MAX_LOGICAL_EVENTS:
        raise EventAscertainmentError("logical-event roster exceeds its cap")
    if any(version.source_id != payload["source_id"] for version in versions):
        raise EventAscertainmentError("source-event version source binding drifted")

    grouped: dict[str, list[SourceEventVersion]] = {}
    for version in versions:
        grouped.setdefault(version.logical_event_id, []).append(version)
    for logical_id, group in grouped.items():
        if len(group) > MAX_VERSIONS_PER_LOGICAL_EVENT:
            raise EventAscertainmentError(f"logical event {logical_id!r} exceeds the version cap")
        sequences = [version.revision_sequence for version in group]
        if sequences != list(range(len(group))):
            raise EventAscertainmentError(
                "each logical event must include contiguous revisions starting at zero"
            )
        if len({version.event_at for version in group}) != 1:
            raise EventAscertainmentError(
                "event_at must remain immutable across logical-event revisions"
            )
        received = [version.received_at for version in group]
        if any(earlier >= later for earlier, later in zip(received, received[1:], strict=False)):
            raise EventAscertainmentError(
                "successive event revisions must have strictly increasing received_at clocks"
            )
        available = [version.available_at for version in group]
        if any(earlier >= later for earlier, later in zip(available, available[1:], strict=False)):
            raise EventAscertainmentError(
                "successive event revisions must have strictly increasing available_at clocks"
            )

    selected = payload["selected_versions"]
    if type(selected) is not list or len(selected) != len(grouped):
        raise EventAscertainmentError("selected-version roster does not match logical events")
    checked_selected: list[dict[str, Any]] = []
    for row in selected:
        checked = _exact_keys(
            row,
            {
                "logical_event_id",
                "selected_revision_sequence",
                "selected_source_event_version_id",
                "selected_version_entry_sha256",
            },
            name="selected source-event version",
        )
        logical_id = _identifier(checked["logical_event_id"], name="selected logical event id")
        if logical_id not in grouped:
            raise EventAscertainmentError("selected version names an absent logical event")
        _exact_int(
            checked["selected_revision_sequence"],
            name="selected revision sequence",
            maximum=2**31 - 1,
        )
        expected = grouped[logical_id][-1]
        if checked != {
            "logical_event_id": logical_id,
            "selected_revision_sequence": expected.revision_sequence,
            "selected_source_event_version_id": expected.source_event_version_id,
            "selected_version_entry_sha256": expected.entry_sha256,
        }:
            raise EventAscertainmentError("selected version is not the latest available revision")
        checked_selected.append(dict(checked))
    if checked_selected != sorted(checked_selected, key=lambda row: row["logical_event_id"]):
        raise EventAscertainmentError("selected versions are not in canonical order")
    if len({row["logical_event_id"] for row in checked_selected}) != len(checked_selected):
        raise EventAscertainmentError("duplicate selected logical event")

    if census_payload is not None:
        start = _parse_time(census_payload["census_start_at_inclusive"], name="census start")
        end = _parse_time(census_payload["census_end_at_exclusive"], name="census end")
        cutoff = _parse_time(census_payload["evidence_cutoff_at"], name="evidence cutoff")
        for version in versions:
            if not start <= version.event_at < end:
                raise EventAscertainmentError("source event lies outside the frozen census window")
            if version.available_at > cutoff:
                raise EventAscertainmentError("post-cutoff source-event revision is forbidden")
    return rebuilt, checked_selected


def _validated_index_payload(index: EventSourceIndex) -> dict[str, Any]:
    payload = _strict_payload(
        index,
        exact_type=EventSourceIndex,
        provenance=_INDEX_PROVENANCE,
        digest_slot="_index_sha256",
        name="event-source index",
    )
    _exact_keys(
        payload,
        {
            "aggregate_source_record_byte_count",
            "authority",
            "census_end_at_exclusive",
            "census_sha256",
            "census_start_at_inclusive",
            "evidence_cutoff_at",
            "expected_logical_event_count",
            "expected_source_page_count",
            "expected_source_version_count",
            "logical_event_count",
            "reason_codes",
            "schema_version",
            "selected_versions",
            "source_id",
            "source_page_coverage_manifest_sha256",
            "source_query_receipt_sha256",
            "source_registration_sha256",
            "source_version_count",
            "versions",
        },
        name="event-source index",
    )
    if payload["schema_version"] != EVENT_SOURCE_INDEX_SCHEMA_VERSION:
        raise EventAscertainmentError("unsupported event-source-index schema")
    _identifier(payload["source_id"], name="source id")
    _sha256_hex(payload["source_registration_sha256"], name="source registration digest")
    _sha256_hex(payload["census_sha256"], name="census digest")
    _sha256_hex(payload["source_page_coverage_manifest_sha256"], name="source page coverage digest")
    _sha256_hex(payload["source_query_receipt_sha256"], name="source query receipt digest")
    embedded_census = {
        "census_start_at_inclusive": payload["census_start_at_inclusive"],
        "census_end_at_exclusive": payload["census_end_at_exclusive"],
        "evidence_cutoff_at": payload["evidence_cutoff_at"],
    }
    start = _parse_time(payload["census_start_at_inclusive"], name="census start")
    end = _parse_time(payload["census_end_at_exclusive"], name="census end")
    cutoff = _parse_time(payload["evidence_cutoff_at"], name="evidence cutoff")
    if not start < end <= cutoff:
        raise EventAscertainmentError("embedded census clocks are invalid")
    rows, selected = _checked_index_rows(payload, census_payload=embedded_census)
    if _exact_int(
        payload["source_version_count"],
        name="source version count",
        maximum=MAX_SOURCE_EVENT_VERSIONS,
    ) != len(rows):
        raise EventAscertainmentError("source-event version count drifted")
    if _exact_int(
        payload["logical_event_count"],
        name="logical-event count",
        maximum=MAX_LOGICAL_EVENTS,
    ) != len(selected):
        raise EventAscertainmentError("logical-event count drifted")
    if _exact_int(
        payload["expected_source_version_count"],
        name="expected source-version count",
        maximum=MAX_SOURCE_EVENT_VERSIONS,
    ) != len(rows):
        raise EventAscertainmentError("source index does not close the declared version census")
    if _exact_int(
        payload["expected_logical_event_count"],
        name="expected logical-event count",
        maximum=MAX_LOGICAL_EVENTS,
    ) != len(selected):
        raise EventAscertainmentError("source index does not close the declared logical census")
    if (
        _exact_int(
            payload["expected_source_page_count"],
            name="expected source-page count",
            maximum=MAX_SOURCE_EVENT_VERSIONS,
        )
        == 0
    ):
        raise EventAscertainmentError("declared source-page count must be positive")
    expected_bytes = sum(row["event_record_byte_count"] for row in rows)
    if (
        _exact_int(
            payload["aggregate_source_record_byte_count"],
            name="aggregate source record byte count",
            maximum=MAX_AGGREGATE_SOURCE_RECORD_BYTES,
        )
        != expected_bytes
    ):
        raise EventAscertainmentError("aggregate source record byte count drifted")
    _checked_reasons(payload["reason_codes"])
    _checked_authority(payload["authority"])
    return payload


def build_event_source_index(
    source: EventSourceRegistration,
    census: EventCensusSpec,
    version_inputs: tuple[SourceEventVersionInput, ...],
) -> EventSourceIndex:
    source_payload = _validated_source_payload(source)
    census_payload = _validated_census_payload(census)
    if census_payload["source_registration_sha256"] != source._registration_sha256:
        raise EventAscertainmentError("census source-registration binding drifted")
    if type(version_inputs) is not tuple:
        raise TypeError("version_inputs must be an immutable tuple")
    if not version_inputs or len(version_inputs) > MAX_SOURCE_EVENT_VERSIONS:
        raise EventAscertainmentError("source-event version roster must be non-empty and bounded")
    if any(type(item) is not SourceEventVersionInput for item in version_inputs):
        raise TypeError("version_inputs must contain exact SourceEventVersionInput values")
    # Cheap rejection preflight precedes digest checks, sets, grouping, and canonicalization.
    aggregate_bytes = sum(len(item.raw_record_bytes) for item in version_inputs)
    if aggregate_bytes > MAX_AGGREGATE_SOURCE_RECORD_BYTES:
        raise EventAscertainmentError("aggregate raw source-event bytes exceed the rejection cap")
    preliminary_ids = [item.version.logical_event_id for item in version_inputs]
    if len(set(preliminary_ids)) > MAX_LOGICAL_EVENTS:
        raise EventAscertainmentError("logical-event roster exceeds its cap")
    if len(version_inputs) != census_payload["expected_source_version_count"]:
        raise EventAscertainmentError("version inputs do not close the declared source census")
    if len(set(preliminary_ids)) != census_payload["expected_logical_event_count"]:
        raise EventAscertainmentError("logical events do not close the declared source census")
    preliminary_counts: dict[str, int] = {}
    for logical_id in preliminary_ids:
        preliminary_counts[logical_id] = preliminary_counts.get(logical_id, 0) + 1
        if preliminary_counts[logical_id] > MAX_VERSIONS_PER_LOGICAL_EVENT:
            raise EventAscertainmentError("per-logical-event version cap exceeded")

    rows: list[dict[str, Any]] = []
    for item in version_inputs:
        SourceEventVersionInput.__post_init__(item)
        if _sha256(item.raw_record_bytes) != item.version.event_record_sha256:
            raise EventAscertainmentError(
                "source-event digest does not match the supplied exact raw record bytes"
            )
        row = _source_event_version_payload(item.version)
        row["event_record_byte_count"] = len(item.raw_record_bytes)
        row["version_entry_sha256"] = item.version.entry_sha256
        rows.append(row)
    rows.sort(
        key=lambda row: (
            row["logical_event_id"],
            row["revision_sequence"],
            row["source_event_version_id"],
        )
    )
    grouped_rows: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped_rows.setdefault(row["logical_event_id"], []).append(row)
    selected = [
        {
            "logical_event_id": logical_id,
            "selected_revision_sequence": group[-1]["revision_sequence"],
            "selected_source_event_version_id": group[-1]["source_event_version_id"],
            "selected_version_entry_sha256": group[-1]["version_entry_sha256"],
        }
        for logical_id, group in sorted(grouped_rows.items())
    ]
    payload = {
        "aggregate_source_record_byte_count": aggregate_bytes,
        "authority": dict(_AUTHORITY_FLAGS),
        "census_end_at_exclusive": census_payload["census_end_at_exclusive"],
        "census_sha256": census._census_sha256,
        "census_start_at_inclusive": census_payload["census_start_at_inclusive"],
        "evidence_cutoff_at": census_payload["evidence_cutoff_at"],
        "expected_logical_event_count": census_payload["expected_logical_event_count"],
        "expected_source_page_count": census_payload["expected_source_page_count"],
        "expected_source_version_count": census_payload["expected_source_version_count"],
        "logical_event_count": len(selected),
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "schema_version": EVENT_SOURCE_INDEX_SCHEMA_VERSION,
        "selected_versions": selected,
        "source_id": source_payload["source_id"],
        "source_page_coverage_manifest_sha256": census_payload["page_coverage_manifest_sha256"],
        "source_query_receipt_sha256": census_payload["source_query_receipt_sha256"],
        "source_registration_sha256": source._registration_sha256,
        "source_version_count": len(rows),
        "versions": rows,
    }
    _checked_index_rows(payload, census_payload=census_payload)
    index = _seal(
        EventSourceIndex,
        payload,
        digest_slot="_index_sha256",
        provenance=_INDEX_PROVENANCE,
    )
    _validated_index_payload(index)
    return index


def _validated_source_census_index_chain(
    source: EventSourceRegistration,
    census: EventCensusSpec,
    index: EventSourceIndex,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Replay every copied source/census field before downstream use."""

    source_payload = _validated_source_payload(source)
    census_payload = _validated_census_payload(census)
    index_payload = _validated_index_payload(index)
    if census_payload["source_registration_sha256"] != source._registration_sha256:
        raise EventAscertainmentError("census source-registration binding drifted")
    expected_index_bindings = {
        "census_end_at_exclusive": census_payload["census_end_at_exclusive"],
        "census_sha256": census._census_sha256,
        "census_start_at_inclusive": census_payload["census_start_at_inclusive"],
        "evidence_cutoff_at": census_payload["evidence_cutoff_at"],
        "expected_logical_event_count": census_payload["expected_logical_event_count"],
        "expected_source_page_count": census_payload["expected_source_page_count"],
        "expected_source_version_count": census_payload["expected_source_version_count"],
        "source_id": source_payload["source_id"],
        "source_page_coverage_manifest_sha256": census_payload["page_coverage_manifest_sha256"],
        "source_query_receipt_sha256": census_payload["source_query_receipt_sha256"],
        "source_registration_sha256": source._registration_sha256,
    }
    if any(index_payload[field] != expected for field, expected in expected_index_bindings.items()):
        raise EventAscertainmentError("source/census/index chain binding drifted")
    return source_payload, census_payload, index_payload


class EventClassifierPolicy(_CommonArtifact):
    """Non-weakenable draft policy for the target source-event class."""

    __slots__ = ("_canonical_bytes", "_policy_sha256", "_provenance")

    @property
    def policy_sha256(self) -> str:
        _validated_policy_payload(self)
        return self._policy_sha256

    @property
    def criteria(self) -> tuple[str, ...]:
        return tuple(row["criterion_id"] for row in _validated_policy_payload(self)["criteria"])


def _validated_policy_payload(policy: EventClassifierPolicy) -> dict[str, Any]:
    payload = _strict_payload(
        policy,
        exact_type=EventClassifierPolicy,
        provenance=_POLICY_PROVENANCE,
        digest_slot="_policy_sha256",
        name="event-classifier policy",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "criteria",
            "decision_rule",
            "draft",
            "event_source_index_sha256",
            "evidence_cutoff_at",
            "policy_id",
            "policy_source_sha256",
            "primary_event_class_semantics",
            "reason_codes",
            "schema_version",
            "source_registration_sha256",
            "target_event_class",
            "census_sha256",
        },
        name="event-classifier policy",
    )
    if payload["schema_version"] != EVENT_CLASSIFIER_POLICY_SCHEMA_VERSION:
        raise EventAscertainmentError("unsupported event-classifier-policy schema")
    _identifier(payload["policy_id"], name="policy id")
    _sha256_hex(payload["policy_source_sha256"], name="policy source digest")
    _sha256_hex(payload["source_registration_sha256"], name="source registration digest")
    _sha256_hex(payload["census_sha256"], name="census digest")
    _sha256_hex(payload["event_source_index_sha256"], name="event-source index digest")
    _parse_time(payload["evidence_cutoff_at"], name="policy evidence cutoff")
    if payload["target_event_class"] != TARGET_EVENT_CLASS:
        raise EventAscertainmentError("target event class is not the non-weakenable class")
    if payload["primary_event_class_semantics"] != _PRIMARY_EVENT_CLASS_SEMANTICS:
        raise EventAscertainmentError("primary event-class inclusion/exclusion semantics drifted")
    if type(payload["draft"]) is not bool or payload["draft"] is not True:
        raise EventAscertainmentError("classifier policy must remain a draft candidate")
    criteria = payload["criteria"]
    if type(criteria) is not list or len(criteria) != len(REQUIRED_CRITERIA):
        raise EventAscertainmentError("classifier policy criterion set drifted")
    rebuilt: list[dict[str, Any]] = []
    for row in criteria:
        checked = _exact_keys(
            row,
            {"compatible_evidence_kinds", "criterion_id"},
            name="classifier criterion",
        )
        criterion_id = _identifier(checked["criterion_id"], name="criterion id")
        kinds = checked["compatible_evidence_kinds"]
        if type(kinds) is not list:
            raise EventAscertainmentError("compatible evidence kinds must be an array")
        checked_kinds = tuple(
            EventIntrinsicEvidenceKind(kind).value for kind in kinds if type(kind) is str
        )
        if len(checked_kinds) != len(kinds) or checked_kinds != tuple(sorted(set(checked_kinds))):
            raise EventAscertainmentError("compatible evidence kinds are not canonical")
        rebuilt.append(
            {"compatible_evidence_kinds": list(checked_kinds), "criterion_id": criterion_id}
        )
    expected = [
        {
            "compatible_evidence_kinds": list(_CRITERION_COMPATIBLE_EVIDENCE[criterion]),
            "criterion_id": criterion,
        }
        for criterion in REQUIRED_CRITERIA
    ]
    if rebuilt != expected:
        raise EventAscertainmentError("criterion set or evidence compatibility was weakened")
    if payload["decision_rule"] != {
        "eligible": "ALL_CRITERIA_PRESENT",
        "ineligible": "ANY_CRITERION_ABSENT",
        "unknown": "OTHERWISE",
    }:
        raise EventAscertainmentError("classifier decision rule drifted")
    _checked_reasons(payload["reason_codes"])
    _checked_authority(payload["authority"])
    return payload


def build_event_classifier_policy(
    source: EventSourceRegistration,
    census: EventCensusSpec,
    index: EventSourceIndex,
    *,
    policy_id: str,
    policy_source_sha256: str,
) -> EventClassifierPolicy:
    _, census_payload, _ = _validated_source_census_index_chain(source, census, index)
    criteria = [
        {
            "compatible_evidence_kinds": list(_CRITERION_COMPATIBLE_EVIDENCE[criterion]),
            "criterion_id": criterion,
        }
        for criterion in REQUIRED_CRITERIA
    ]
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "census_sha256": census._census_sha256,
        "criteria": criteria,
        "decision_rule": {
            "eligible": "ALL_CRITERIA_PRESENT",
            "ineligible": "ANY_CRITERION_ABSENT",
            "unknown": "OTHERWISE",
        },
        "draft": True,
        "event_source_index_sha256": index._index_sha256,
        "evidence_cutoff_at": census_payload["evidence_cutoff_at"],
        "policy_id": _identifier(policy_id, name="policy id"),
        "policy_source_sha256": _sha256_hex(policy_source_sha256, name="policy source digest"),
        "primary_event_class_semantics": _PRIMARY_EVENT_CLASS_SEMANTICS,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "schema_version": EVENT_CLASSIFIER_POLICY_SCHEMA_VERSION,
        "source_registration_sha256": source._registration_sha256,
        "target_event_class": TARGET_EVENT_CLASS,
    }
    policy = _seal(
        EventClassifierPolicy,
        payload,
        digest_slot="_policy_sha256",
        provenance=_POLICY_PROVENANCE,
    )
    _validated_policy_payload(policy)
    return policy


def _decision(states: tuple[CriterionState, ...]) -> EventScreeningDecision:
    if all(state is CriterionState.PRESENT for state in states):
        return EventScreeningDecision.ELIGIBLE
    if any(state is CriterionState.ABSENT for state in states):
        return EventScreeningDecision.INELIGIBLE
    return EventScreeningDecision.UNKNOWN


class EventClassificationReceipt(_CommonArtifact):
    """Deterministic three-state classification for one indexed logical event."""

    __slots__ = ("_canonical_bytes", "_provenance", "_receipt_sha256")

    @property
    def receipt_sha256(self) -> str:
        _validated_receipt_payload(self)
        return self._receipt_sha256

    @property
    def logical_event_id(self) -> str:
        return str(_validated_receipt_payload(self)["logical_event_id"])

    @property
    def decision(self) -> EventScreeningDecision:
        return EventScreeningDecision(_validated_receipt_payload(self)["decision"])

    @property
    def frozen_location_reference_id(self) -> str | None:
        value = _validated_receipt_payload(self)["frozen_location_reference_id"]
        return None if value is None else str(value)


def _checked_receipt_criteria(value: object) -> tuple[dict[str, Any], ...]:
    if type(value) is not list or len(value) != len(REQUIRED_CRITERIA):
        raise EventAscertainmentError("classification receipt must contain the exact criteria")
    rows: list[dict[str, Any]] = []
    for value_row in value:
        row = _exact_keys(
            value_row,
            {
                "criterion_id",
                "evidence_extract_byte_count",
                "evidence_extract_sha256",
                "evidence_kind",
                "reason",
                "source_event_version_sha256",
                "state",
            },
            name="classification criterion row",
        )
        criterion_id = _identifier(row["criterion_id"], name="criterion id")
        state = CriterionState(row["state"])
        reason = CriterionReason(row["reason"])
        allowed_reasons = {
            CriterionState.PRESENT: {CriterionReason.INTRINSIC_EVIDENCE_SATISFIES_CRITERION},
            CriterionState.ABSENT: {CriterionReason.INTRINSIC_EVIDENCE_REFUTES_CRITERION},
            CriterionState.UNKNOWN: {
                CriterionReason.INTRINSIC_EVIDENCE_AMBIGUOUS,
                CriterionReason.INTRINSIC_EVIDENCE_CONFLICTING,
                CriterionReason.INTRINSIC_EVIDENCE_INSUFFICIENT,
                CriterionReason.INTRINSIC_EVIDENCE_MISSING,
            },
        }
        if reason not in allowed_reasons[state]:
            raise EventAscertainmentError("criterion reason is incompatible with state")
        optional = (
            row["evidence_kind"],
            row["source_event_version_sha256"],
            row["evidence_extract_sha256"],
            row["evidence_extract_byte_count"],
        )
        if all(item is None for item in optional):
            if state is not CriterionState.UNKNOWN:
                raise EventAscertainmentError("PRESENT/ABSENT criterion must bind evidence")
            if reason is not CriterionReason.INTRINSIC_EVIDENCE_MISSING:
                raise EventAscertainmentError(
                    "evidence-free UNKNOWN must mean intrinsic evidence missing"
                )
        elif any(item is None for item in optional):
            raise EventAscertainmentError("criterion evidence row is only partially bound")
        else:
            if reason is CriterionReason.INTRINSIC_EVIDENCE_MISSING:
                raise EventAscertainmentError(
                    "evidence-bound UNKNOWN cannot use the missing-evidence reason"
                )
            try:
                kind = EventIntrinsicEvidenceKind(row["evidence_kind"])
            except (TypeError, ValueError) as exc:
                raise EventAscertainmentError("criterion evidence kind is forbidden") from exc
            _sha256_hex(row["source_event_version_sha256"], name="source version digest")
            _sha256_hex(row["evidence_extract_sha256"], name="evidence extract digest")
            count = _exact_int(
                row["evidence_extract_byte_count"],
                name="evidence extract byte count",
                maximum=MAX_SOURCE_RECORD_BYTES,
            )
            if count == 0:
                raise EventAscertainmentError("evidence extract byte count must be positive")
            if kind.value not in _CRITERION_COMPATIBLE_EVIDENCE.get(criterion_id, ()):
                raise EventAscertainmentError("evidence kind is incompatible with criterion")
        rows.append(dict(row))
    if tuple(row["criterion_id"] for row in rows) != REQUIRED_CRITERIA:
        raise EventAscertainmentError("classification criteria are not canonical and exact")
    return tuple(rows)


def _validated_receipt_payload(receipt: EventClassificationReceipt) -> dict[str, Any]:
    payload = _strict_payload(
        receipt,
        exact_type=EventClassificationReceipt,
        provenance=_RECEIPT_PROVENANCE,
        digest_slot="_receipt_sha256",
        name="event-classification receipt",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "census_sha256",
            "city_id",
            "criteria",
            "decision",
            "source_event_at_for_census_only",
            "event_source_index_sha256",
            "evidence_cutoff_at",
            "frozen_location_reference_id",
            "location_evidence_available_at",
            "location_evidence_source_event_version_sha256",
            "location_unit_kind",
            "logical_event_id",
            "network_or_map_version_sha256",
            "policy_sha256",
            "reason_codes",
            "schema_version",
            "selected_source_event_version_sha256",
            "source_registration_sha256",
        },
        name="event-classification receipt",
    )
    if payload["schema_version"] != EVENT_CLASSIFICATION_RECEIPT_SCHEMA_VERSION:
        raise EventAscertainmentError("unsupported classification-receipt schema")
    _identifier(payload["logical_event_id"], name="logical event id")
    _identifier(payload["city_id"], name="city id")
    _sha256_hex(payload["network_or_map_version_sha256"], name="network/map version digest")
    for field in (
        "source_registration_sha256",
        "census_sha256",
        "event_source_index_sha256",
        "policy_sha256",
        "selected_source_event_version_sha256",
    ):
        _sha256_hex(payload[field], name=field)
    _parse_time(payload["evidence_cutoff_at"], name="receipt evidence cutoff")
    census_event_at = _parse_time(
        payload["source_event_at_for_census_only"], name="source event_at for census only"
    )
    if census_event_at > _parse_time(payload["evidence_cutoff_at"], name="receipt evidence cutoff"):
        raise EventAscertainmentError("source census event_at follows evidence cutoff")
    rows = _checked_receipt_criteria(payload["criteria"])
    aggregate_evidence_bytes = sum(
        0 if row["evidence_extract_byte_count"] is None else row["evidence_extract_byte_count"]
        for row in rows
    )
    if aggregate_evidence_bytes > MAX_AGGREGATE_SOURCE_RECORD_BYTES:
        raise EventAscertainmentError("aggregate classification evidence bytes exceed cap")
    selected_sha = payload["selected_source_event_version_sha256"]
    if any(
        row["source_event_version_sha256"] is not None
        and row["source_event_version_sha256"] != selected_sha
        for row in rows
    ):
        raise EventAscertainmentError(
            "classification evidence must cite the selected latest revision"
        )
    expected_decision = _decision(tuple(CriterionState(row["state"]) for row in rows))
    if payload["decision"] != expected_decision.value:
        raise EventAscertainmentError("classification decision does not follow the exact rule")
    location = payload["frozen_location_reference_id"]
    unit = payload["location_unit_kind"]
    if (location is None) != (unit is None):
        raise EventAscertainmentError("frozen location id and unit kind must be bound together")
    if location is not None:
        _identifier(location, name="frozen location reference id")
        FrozenLocationUnitKind(unit)
        _sha256_hex(
            payload["location_evidence_source_event_version_sha256"],
            name="location evidence source-version digest",
        )
        if payload["location_evidence_source_event_version_sha256"] != selected_sha:
            raise EventAscertainmentError("location evidence must cite the selected revision")
        location_available = _parse_time(
            payload["location_evidence_available_at"], name="location evidence available_at"
        )
        if location_available > _parse_time(
            payload["evidence_cutoff_at"], name="receipt evidence cutoff"
        ):
            raise EventAscertainmentError("location evidence follows the cutoff")
        spatial_criteria = {
            "LOCALIZED",
            "SPATIALLY_IDENTIFIABLE",
            "UNIQUE_FROZEN_LOCATION",
        }
        spatial_rows = [row for row in rows if row["criterion_id"] in spatial_criteria]
        if any(
            row["state"] != CriterionState.PRESENT.value
            or row["evidence_kind"] != EventIntrinsicEvidenceKind.EVENT_LOCATION.value
            or row["source_event_version_sha256"] != selected_sha
            for row in spatial_rows
        ):
            raise EventAscertainmentError(
                "frozen location requires three PRESENT selected-version spatial criteria"
            )
        expected_location_raw = _canonical_bytes(
            {
                "available_at": payload["location_evidence_available_at"],
                "city_id": payload["city_id"],
                "evidence_kind": EventIntrinsicEvidenceKind.EVENT_LOCATION.value,
                "frozen_location_reference_id": location,
                "location_unit_kind": unit,
                "network_or_map_version_sha256": payload["network_or_map_version_sha256"],
                "selected_source_event_version_sha256": selected_sha,
            }
        )
        if any(
            row["evidence_extract_sha256"] != _sha256(expected_location_raw)
            or row["evidence_extract_byte_count"] != len(expected_location_raw)
            for row in spatial_rows
        ):
            raise EventAscertainmentError(
                "spatial criteria do not bind the canonical frozen-location envelope"
            )
    elif (
        payload["location_evidence_source_event_version_sha256"] is not None
        or payload["location_evidence_available_at"] is not None
    ):
        raise EventAscertainmentError("location evidence metadata requires a frozen location")
    else:
        spatial_criteria = {
            "LOCALIZED",
            "SPATIALLY_IDENTIFIABLE",
            "UNIQUE_FROZEN_LOCATION",
        }
        if any(
            row["criterion_id"] in spatial_criteria and row["state"] == CriterionState.PRESENT.value
            for row in rows
        ):
            raise EventAscertainmentError(
                "PRESENT spatial criterion requires a frozen-location binding"
            )
    if expected_decision is EventScreeningDecision.ELIGIBLE and location is None:
        raise EventAscertainmentError("ELIGIBLE event requires a frozen spatial reference")
    _checked_reasons(payload["reason_codes"])
    _checked_authority(payload["authority"])
    return payload


def canonical_frozen_location_evidence_bytes(
    index: EventSourceIndex,
    *,
    logical_event_id: str,
    city_id: str,
    frozen_location_reference_id: str,
    location_unit_kind: FrozenLocationUnitKind,
    network_or_map_version_sha256: str,
) -> bytes:
    """Return the only accepted canonical spatial-extract envelope for an event."""

    index_payload = _validated_index_payload(index)
    logical_event_id = _identifier(logical_event_id, name="logical event id")
    selected_by_id = {row["logical_event_id"]: row for row in index_payload["selected_versions"]}
    if logical_event_id not in selected_by_id:
        raise EventAscertainmentError("location event is absent from source index")
    selected_sha = selected_by_id[logical_event_id]["selected_version_entry_sha256"]
    selected_row = next(
        row for row in index_payload["versions"] if row["version_entry_sha256"] == selected_sha
    )
    if type(location_unit_kind) is not FrozenLocationUnitKind:
        raise TypeError("location_unit_kind must have exact type FrozenLocationUnitKind")
    return _canonical_bytes(
        {
            "available_at": selected_row["available_at"],
            "city_id": _identifier(city_id, name="city id"),
            "evidence_kind": EventIntrinsicEvidenceKind.EVENT_LOCATION.value,
            "frozen_location_reference_id": _identifier(
                frozen_location_reference_id, name="frozen location reference id"
            ),
            "location_unit_kind": location_unit_kind.value,
            "network_or_map_version_sha256": _sha256_hex(
                network_or_map_version_sha256, name="network/map version digest"
            ),
            "selected_source_event_version_sha256": selected_sha,
        }
    )


def issue_event_classification_receipt(
    source: EventSourceRegistration,
    census: EventCensusSpec,
    index: EventSourceIndex,
    policy: EventClassifierPolicy,
    *,
    logical_event_id: str,
    city_id: str,
    network_or_map_version_sha256: str,
    criterion_inputs: tuple[CriterionAssessmentInput, ...],
    frozen_location_reference_id: str | None = None,
    location_unit_kind: FrozenLocationUnitKind | None = None,
) -> EventClassificationReceipt:
    _, census_payload, index_payload = _validated_source_census_index_chain(source, census, index)
    policy_payload = _validated_policy_payload(policy)
    expected_bindings = {
        "source_registration_sha256": source._registration_sha256,
        "census_sha256": census._census_sha256,
        "event_source_index_sha256": index._index_sha256,
    }
    for field, expected in expected_bindings.items():
        if policy_payload[field] != expected:
            raise EventAscertainmentError(f"policy {field} binding drifted")
    if policy_payload["evidence_cutoff_at"] != census_payload["evidence_cutoff_at"]:
        raise EventAscertainmentError("policy evidence cutoff drifted")

    logical_event_id = _identifier(logical_event_id, name="logical event id")
    city_id = _identifier(city_id, name="city id")
    network_or_map_version_sha256 = _sha256_hex(
        network_or_map_version_sha256, name="network/map version digest"
    )
    selected_by_id = {row["logical_event_id"]: row for row in index_payload["selected_versions"]}
    if logical_event_id not in selected_by_id:
        raise EventAscertainmentError("classification event is absent from source index")
    if type(criterion_inputs) is not tuple:
        raise TypeError("criterion_inputs must be an immutable tuple")
    if len(criterion_inputs) != len(REQUIRED_CRITERIA):
        raise EventAscertainmentError("criterion input roster must contain the exact criteria")
    if any(type(item) is not CriterionAssessmentInput for item in criterion_inputs):
        raise TypeError("criterion_inputs must contain exact CriterionAssessmentInput values")
    aggregate_evidence_bytes = sum(
        0 if item.raw_evidence_extract_bytes is None else len(item.raw_evidence_extract_bytes)
        for item in criterion_inputs
    )
    if aggregate_evidence_bytes > MAX_AGGREGATE_SOURCE_RECORD_BYTES:
        raise EventAscertainmentError("aggregate classification evidence bytes exceed cap")

    version_rows = {
        row["version_entry_sha256"]: row
        for row in index_payload["versions"]
        if row["logical_event_id"] == logical_event_id
    }
    selected = selected_by_id[logical_event_id]
    selected_sha = selected["selected_version_entry_sha256"]
    selected_version_row = version_rows[selected_sha]
    rows: list[dict[str, Any]] = []
    for item in criterion_inputs:
        CriterionAssessmentInput.__post_init__(item)
        row = _criterion_assessment_payload(item.assessment)
        source_version_sha = row["source_event_version_sha256"]
        if source_version_sha is not None and source_version_sha not in version_rows:
            raise EventAscertainmentError(
                "criterion evidence must bind a source version of the same logical event"
            )
        if source_version_sha is not None:
            if source_version_sha != selected_sha:
                raise EventAscertainmentError(
                    "criterion evidence must use the selected latest-available revision"
                )
            available_at = _parse_time(
                version_rows[source_version_sha]["available_at"],
                name="criterion source-version available_at",
            )
            cutoff = _parse_time(census_payload["evidence_cutoff_at"], name="evidence cutoff")
            if available_at > cutoff:
                raise EventAscertainmentError("post-cutoff criterion evidence is forbidden")
        compatible = _CRITERION_COMPATIBLE_EVIDENCE.get(row["criterion_id"])
        if compatible is None:
            raise EventAscertainmentError("criterion is outside the non-weakenable set")
        if row["evidence_kind"] is not None and row["evidence_kind"] not in compatible:
            raise EventAscertainmentError("evidence kind is incompatible with criterion")
        row["evidence_extract_byte_count"] = (
            None
            if item.raw_evidence_extract_bytes is None
            else len(item.raw_evidence_extract_bytes)
        )
        rows.append(row)
    rows.sort(key=lambda row: row["criterion_id"])
    if tuple(row["criterion_id"] for row in rows) != REQUIRED_CRITERIA:
        raise EventAscertainmentError("criterion input roster is incomplete or contains duplicates")
    states = tuple(CriterionState(row["state"]) for row in rows)
    decision = _decision(states)

    if (frozen_location_reference_id is None) != (location_unit_kind is None):
        raise EventAscertainmentError("frozen location id and unit kind must be supplied together")
    if frozen_location_reference_id is not None:
        location_id: str | None = _identifier(
            frozen_location_reference_id, name="frozen location reference id"
        )
        if type(location_unit_kind) is not FrozenLocationUnitKind:
            raise TypeError("location_unit_kind must have exact type FrozenLocationUnitKind")
        unit: str | None = location_unit_kind.value
    else:
        location_id = None
        unit = None
    if decision is EventScreeningDecision.ELIGIBLE:
        if location_id is None:
            raise EventAscertainmentError("ELIGIBLE event requires a frozen spatial reference")
    spatial_criteria = {
        "LOCALIZED",
        "SPATIALLY_IDENTIFIABLE",
        "UNIQUE_FROZEN_LOCATION",
    }
    location_rows = [row for row in rows if row["criterion_id"] in spatial_criteria]
    raw_by_criterion = {
        item.assessment.criterion_id: item.raw_evidence_extract_bytes for item in criterion_inputs
    }
    if location_id is not None:
        if any(
            row["state"] != CriterionState.PRESENT.value
            or row["evidence_kind"] != EventIntrinsicEvidenceKind.EVENT_LOCATION.value
            or row["source_event_version_sha256"] != selected_sha
            for row in location_rows
        ):
            raise EventAscertainmentError(
                "a frozen location requires all three PRESENT selected-version location criteria"
            )
        expected_location_extract = _canonical_bytes(
            {
                "available_at": selected_version_row["available_at"],
                "city_id": city_id,
                "evidence_kind": EventIntrinsicEvidenceKind.EVENT_LOCATION.value,
                "frozen_location_reference_id": location_id,
                "location_unit_kind": unit,
                "network_or_map_version_sha256": network_or_map_version_sha256,
                "selected_source_event_version_sha256": selected_sha,
            }
        )
        if any(
            raw_by_criterion[row["criterion_id"]] != expected_location_extract
            for row in location_rows
        ):
            raise EventAscertainmentError(
                "spatial evidence must equal the exact canonical frozen-location envelope"
            )
    elif any(row["state"] == CriterionState.PRESENT.value for row in location_rows):
        raise EventAscertainmentError(
            "PRESENT spatial criterion requires a canonical frozen-location binding"
        )

    if location_id is None:
        location_evidence_sha = None
        location_evidence_available_at = None
    else:
        location_evidence_sha = selected_sha
        location_evidence_available_at = selected_version_row["available_at"]
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "census_sha256": census._census_sha256,
        "city_id": city_id,
        "criteria": rows,
        "decision": decision.value,
        "source_event_at_for_census_only": selected_version_row["event_at"],
        "event_source_index_sha256": index._index_sha256,
        "evidence_cutoff_at": census_payload["evidence_cutoff_at"],
        "frozen_location_reference_id": location_id,
        "location_evidence_available_at": location_evidence_available_at,
        "location_evidence_source_event_version_sha256": location_evidence_sha,
        "location_unit_kind": unit,
        "logical_event_id": logical_event_id,
        "network_or_map_version_sha256": network_or_map_version_sha256,
        "policy_sha256": policy._policy_sha256,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "schema_version": EVENT_CLASSIFICATION_RECEIPT_SCHEMA_VERSION,
        "selected_source_event_version_sha256": selected["selected_version_entry_sha256"],
        "source_registration_sha256": source._registration_sha256,
    }
    receipt = _seal(
        EventClassificationReceipt,
        payload,
        digest_slot="_receipt_sha256",
        provenance=_RECEIPT_PROVENANCE,
    )
    _validated_receipt_payload(receipt)
    return receipt


class ParentEventClusterAssignment(_CommonArtifact):
    """Non-authorizing parent-cluster assignment bound to frozen event identity."""

    __slots__ = ("_assignment_sha256", "_canonical_bytes", "_provenance")

    @property
    def assignment_sha256(self) -> str:
        _validated_assignment_payload(self)
        return self._assignment_sha256

    @property
    def logical_event_id(self) -> str:
        return str(_validated_assignment_payload(self)["logical_event_id"])

    @property
    def parent_event_cluster_id(self) -> str:
        return str(_validated_assignment_payload(self)["parent_event_cluster_id"])

    @property
    def city_id(self) -> str:
        return str(_validated_assignment_payload(self)["city_id"])


def _validated_assignment_payload(assignment: ParentEventClusterAssignment) -> dict[str, Any]:
    payload = _strict_payload(
        assignment,
        exact_type=ParentEventClusterAssignment,
        provenance=_ASSIGNMENT_PROVENANCE,
        digest_slot="_assignment_sha256",
        name="parent-event cluster assignment",
    )
    _exact_keys(
        payload,
        {
            "assignment_policy_sha256",
            "authority",
            "census_sha256",
            "city_id",
            "cluster_basis",
            "cluster_basis_sha256",
            "evidence_cutoff_at",
            "event_source_index_sha256",
            "source_event_at_for_census_only",
            "frozen_location_reference_id",
            "location_unit_kind",
            "logical_event_id",
            "network_or_map_version_sha256",
            "parent_event_cluster_id",
            "reason_codes",
            "schema_version",
            "selected_source_event_version_sha256",
            "source_registration_sha256",
        },
        name="parent-event cluster assignment",
    )
    if payload["schema_version"] != PARENT_CLUSTER_ASSIGNMENT_SCHEMA_VERSION:
        raise EventAscertainmentError("unsupported parent-cluster-assignment schema")
    for field in (
        "logical_event_id",
        "parent_event_cluster_id",
        "city_id",
    ):
        _identifier(payload[field], name=field)
    for field in (
        "assignment_policy_sha256",
        "cluster_basis_sha256",
        "census_sha256",
        "event_source_index_sha256",
        "network_or_map_version_sha256",
        "selected_source_event_version_sha256",
        "source_registration_sha256",
    ):
        _sha256_hex(payload[field], name=field)
    cluster_basis = _checked_parent_cluster_basis(payload["cluster_basis"])
    if _sha256(_canonical_bytes(cluster_basis)) != payload["cluster_basis_sha256"]:
        raise EventAscertainmentError("cluster-basis digest drifted")
    if (
        cluster_basis["selected_source_event_version_sha256"]
        != payload["selected_source_event_version_sha256"]
    ):
        raise EventAscertainmentError("cluster basis selected-version binding drifted")
    cutoff = _parse_time(payload["evidence_cutoff_at"], name="assignment evidence cutoff")
    overlap_end = cluster_basis["overlap_interval_end_at"]
    if (
        overlap_end is not None
        and _parse_time(overlap_end, name="assignment cluster overlap end") > cutoff
    ):
        raise EventAscertainmentError("post-cutoff clustering basis is forbidden")
    source_event_at = _parse_time(
        payload["source_event_at_for_census_only"],
        name="assignment source event_at for census only",
    )
    if source_event_at > cutoff:
        raise EventAscertainmentError("assignment source event_at follows evidence cutoff")
    location = payload["frozen_location_reference_id"]
    unit = payload["location_unit_kind"]
    if (location is None) != (unit is None):
        raise EventAscertainmentError("assignment location id and unit must be bound together")
    if location is not None:
        _identifier(location, name="assignment frozen location reference id")
        FrozenLocationUnitKind(unit)
    _checked_reasons(payload["reason_codes"])
    _checked_authority(payload["authority"])
    return payload


def assign_parent_event_cluster(
    source: EventSourceRegistration,
    census: EventCensusSpec,
    index: EventSourceIndex,
    *,
    logical_event_id: str,
    city_id: str,
    network_or_map_version_sha256: str,
    frozen_location_reference_id: str | None = None,
    location_unit_kind: FrozenLocationUnitKind | None = None,
    parent_event_cluster_id: str,
    assignment_policy_sha256: str,
    cluster_basis: ParentClusterBasis,
) -> ParentEventClusterAssignment:
    _, _, index_payload = _validated_source_census_index_chain(source, census, index)
    logical_event_id = _identifier(logical_event_id, name="logical event id")
    selected_by_id = {row["logical_event_id"]: row for row in index_payload["selected_versions"]}
    if logical_event_id not in selected_by_id:
        raise EventAscertainmentError("cluster assignment event is absent from source index")
    selected = selected_by_id[logical_event_id]
    selected_row = next(
        row
        for row in index_payload["versions"]
        if row["version_entry_sha256"] == selected["selected_version_entry_sha256"]
    )
    city_id = _identifier(city_id, name="city id")
    network_or_map_version_sha256 = _sha256_hex(
        network_or_map_version_sha256, name="network/map version digest"
    )
    if (frozen_location_reference_id is None) != (location_unit_kind is None):
        raise EventAscertainmentError("assignment location id and unit must be supplied together")
    if frozen_location_reference_id is None:
        location_id: str | None = None
        unit: str | None = None
    else:
        location_id = _identifier(
            frozen_location_reference_id, name="assignment frozen location reference id"
        )
        if type(location_unit_kind) is not FrozenLocationUnitKind:
            raise TypeError("location_unit_kind must have exact type FrozenLocationUnitKind")
        unit = location_unit_kind.value
    basis_payload = _parent_cluster_basis_payload(cluster_basis)
    if (
        basis_payload["selected_source_event_version_sha256"]
        != selected["selected_version_entry_sha256"]
    ):
        raise EventAscertainmentError("cluster basis must bind the selected latest revision")
    if basis_payload["overlap_interval_end_at"] is not None:
        if _parse_time(
            basis_payload["overlap_interval_end_at"], name="cluster overlap end"
        ) > _parse_time(index_payload["evidence_cutoff_at"], name="evidence cutoff"):
            raise EventAscertainmentError("post-cutoff clustering basis is forbidden")
    payload = {
        "assignment_policy_sha256": _sha256_hex(
            assignment_policy_sha256, name="assignment policy digest"
        ),
        "authority": dict(_AUTHORITY_FLAGS),
        "census_sha256": census._census_sha256,
        "city_id": city_id,
        "cluster_basis": basis_payload,
        "cluster_basis_sha256": _sha256(_canonical_bytes(basis_payload)),
        "evidence_cutoff_at": index_payload["evidence_cutoff_at"],
        "event_source_index_sha256": index._index_sha256,
        "source_event_at_for_census_only": selected_row["event_at"],
        "frozen_location_reference_id": location_id,
        "location_unit_kind": unit,
        "logical_event_id": logical_event_id,
        "network_or_map_version_sha256": network_or_map_version_sha256,
        "parent_event_cluster_id": _identifier(
            parent_event_cluster_id, name="parent event cluster id"
        ),
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "schema_version": PARENT_CLUSTER_ASSIGNMENT_SCHEMA_VERSION,
        "selected_source_event_version_sha256": selected["selected_version_entry_sha256"],
        "source_registration_sha256": source._registration_sha256,
    }
    assignment = _seal(
        ParentEventClusterAssignment,
        payload,
        digest_slot="_assignment_sha256",
        provenance=_ASSIGNMENT_PROVENANCE,
    )
    _validated_assignment_payload(assignment)
    return assignment


def _event_identity_payload(
    *,
    source_id: str,
    logical_event_id: str,
    selected_source_event_version_sha256: str,
    city_id: str,
    source_event_at_for_census_only: str,
    frozen_location_reference_id: str | None,
    location_unit_kind: str | None,
    network_or_map_version_sha256: str,
) -> dict[str, Any]:
    return {
        "city_id": city_id,
        "source_event_at_for_census_only": source_event_at_for_census_only,
        "frozen_location_reference_id": frozen_location_reference_id,
        "location_unit_kind": location_unit_kind,
        "logical_event_id": logical_event_id,
        "network_or_map_version_sha256": network_or_map_version_sha256,
        "selected_source_event_version_sha256": selected_source_event_version_sha256,
        "source_id": source_id,
    }


def _screening_envelope_from_components(
    *,
    source: EventSourceRegistration,
    census: EventCensusSpec,
    index: EventSourceIndex,
    policy: EventClassifierPolicy,
    receipt: EventClassificationReceipt,
    assignment: ParentEventClusterAssignment,
) -> dict[str, Any]:
    source_payload = _validated_source_payload(source)
    receipt_payload = _validated_receipt_payload(receipt)
    assignment_payload = _validated_assignment_payload(assignment)
    identity = _event_identity_payload(
        source_id=source_payload["source_id"],
        logical_event_id=receipt_payload["logical_event_id"],
        selected_source_event_version_sha256=receipt_payload[
            "selected_source_event_version_sha256"
        ],
        city_id=receipt_payload["city_id"],
        source_event_at_for_census_only=receipt_payload["source_event_at_for_census_only"],
        frozen_location_reference_id=receipt_payload["frozen_location_reference_id"],
        location_unit_kind=receipt_payload["location_unit_kind"],
        network_or_map_version_sha256=receipt_payload["network_or_map_version_sha256"],
    )
    return {
        "assignment_policy_sha256": assignment_payload["assignment_policy_sha256"],
        "census_sha256": census._census_sha256,
        "city_id": receipt_payload["city_id"],
        "classification_decision": receipt_payload["decision"],
        "classification_receipt_sha256": receipt._receipt_sha256,
        "cluster_basis": assignment_payload["cluster_basis"],
        "cluster_basis_sha256": assignment_payload["cluster_basis_sha256"],
        "evidence_cutoff_at": receipt_payload["evidence_cutoff_at"],
        "event_identity_sha256": _sha256(_canonical_bytes(identity)),
        "event_source_index_sha256": index._index_sha256,
        "source_event_at_for_census_only": receipt_payload["source_event_at_for_census_only"],
        "frozen_location_reference_id": receipt_payload["frozen_location_reference_id"],
        "location_evidence_available_at": receipt_payload["location_evidence_available_at"],
        "location_evidence_source_event_version_sha256": receipt_payload[
            "location_evidence_source_event_version_sha256"
        ],
        "location_unit_kind": receipt_payload["location_unit_kind"],
        "logical_event_id": receipt_payload["logical_event_id"],
        "network_or_map_version_sha256": receipt_payload["network_or_map_version_sha256"],
        "parent_event_cluster_assignment_sha256": assignment._assignment_sha256,
        "parent_event_cluster_id": assignment_payload["parent_event_cluster_id"],
        "policy_sha256": policy._policy_sha256,
        "selected_source_event_version_sha256": receipt_payload[
            "selected_source_event_version_sha256"
        ],
        "source_id": source_payload["source_id"],
        "source_registration_sha256": source._registration_sha256,
    }


_ENVELOPE_KEYS: Final = {
    "assignment_policy_sha256",
    "census_sha256",
    "city_id",
    "classification_decision",
    "classification_receipt_sha256",
    "cluster_basis",
    "cluster_basis_sha256",
    "evidence_cutoff_at",
    "event_identity_sha256",
    "event_source_index_sha256",
    "source_event_at_for_census_only",
    "frozen_location_reference_id",
    "location_evidence_available_at",
    "location_evidence_source_event_version_sha256",
    "location_unit_kind",
    "logical_event_id",
    "network_or_map_version_sha256",
    "parent_event_cluster_assignment_sha256",
    "parent_event_cluster_id",
    "policy_sha256",
    "selected_source_event_version_sha256",
    "source_id",
    "source_registration_sha256",
}


def _checked_screening_row(value: object) -> dict[str, Any]:
    row = _exact_keys(
        value,
        _ENVELOPE_KEYS | {"screening_record_sha256"},
        name="screening-envelope row",
    )
    for field in (
        "city_id",
        "logical_event_id",
        "parent_event_cluster_id",
        "source_id",
    ):
        _identifier(row[field], name=field)
    for field in (
        "census_sha256",
        "assignment_policy_sha256",
        "classification_receipt_sha256",
        "cluster_basis_sha256",
        "event_identity_sha256",
        "event_source_index_sha256",
        "network_or_map_version_sha256",
        "parent_event_cluster_assignment_sha256",
        "policy_sha256",
        "screening_record_sha256",
        "selected_source_event_version_sha256",
        "source_registration_sha256",
    ):
        _sha256_hex(row[field], name=field)
    EventScreeningDecision(row["classification_decision"])
    cutoff = _parse_time(row["evidence_cutoff_at"], name="screening evidence cutoff")
    cluster_basis = _checked_parent_cluster_basis(row["cluster_basis"])
    if _sha256(_canonical_bytes(cluster_basis)) != row["cluster_basis_sha256"]:
        raise EventAscertainmentError("screening row cluster-basis digest drifted")
    if (
        cluster_basis["selected_source_event_version_sha256"]
        != row["selected_source_event_version_sha256"]
    ):
        raise EventAscertainmentError("screening row cluster basis cites a stale revision")
    overlap_end = cluster_basis["overlap_interval_end_at"]
    if (
        overlap_end is not None
        and _parse_time(overlap_end, name="screening cluster overlap end") > cutoff
    ):
        raise EventAscertainmentError("post-cutoff clustering basis is forbidden")
    census_event_at = _parse_time(
        row["source_event_at_for_census_only"],
        name="screening source event_at for census only",
    )
    if census_event_at > cutoff:
        raise EventAscertainmentError("screening source event_at follows evidence cutoff")
    location = row["frozen_location_reference_id"]
    unit = row["location_unit_kind"]
    location_version = row["location_evidence_source_event_version_sha256"]
    location_available = row["location_evidence_available_at"]
    if (location is None) != (unit is None):
        raise EventAscertainmentError("screening row location binding is incomplete")
    if location is None:
        if location_version is not None or location_available is not None:
            raise EventAscertainmentError("screening row has orphaned location evidence")
    else:
        _identifier(location, name="frozen location reference id")
        FrozenLocationUnitKind(unit)
        _sha256_hex(location_version, name="location evidence version digest")
        if location_version != row["selected_source_event_version_sha256"]:
            raise EventAscertainmentError("screening location cites a stale source revision")
        parsed_location_available = _parse_time(
            location_available, name="location evidence available_at"
        )
        if parsed_location_available < census_event_at:
            raise EventAscertainmentError(
                "location evidence available_at precedes the source census event timestamp"
            )
        if parsed_location_available > cutoff:
            raise EventAscertainmentError("screening location evidence follows the cutoff")
    if row["classification_decision"] == EventScreeningDecision.ELIGIBLE.value and location is None:
        raise EventAscertainmentError("ELIGIBLE screening row requires a frozen location")
    identity = _event_identity_payload(
        source_id=row["source_id"],
        logical_event_id=row["logical_event_id"],
        selected_source_event_version_sha256=row["selected_source_event_version_sha256"],
        city_id=row["city_id"],
        source_event_at_for_census_only=row["source_event_at_for_census_only"],
        frozen_location_reference_id=location,
        location_unit_kind=unit,
        network_or_map_version_sha256=row["network_or_map_version_sha256"],
    )
    if _sha256(_canonical_bytes(identity)) != row["event_identity_sha256"]:
        raise EventAscertainmentError("event-identity digest drifted")
    envelope = {key: row[key] for key in _ENVELOPE_KEYS}
    if _sha256(_canonical_bytes(envelope)) != row["screening_record_sha256"]:
        raise EventAscertainmentError("screening-record digest does not bind the complete envelope")
    return dict(row)


def _validate_cluster_replay_invariants(rows: list[dict[str, Any]]) -> None:
    clusters: dict[str, list[dict[str, Any]]] = {}
    reference_to_cluster: dict[str, str] = {}
    for row in rows:
        cluster_id = row["parent_event_cluster_id"]
        clusters.setdefault(cluster_id, []).append(row)
        reference_id = row["cluster_basis"]["basis_reference_id"]
        previous = reference_to_cluster.setdefault(reference_id, cluster_id)
        if previous != cluster_id:
            raise EventAscertainmentError(
                "one cluster basis reference cannot be split across parent clusters"
            )
    for members in clusters.values():
        if len({row["city_id"] for row in members}) != 1:
            raise EventAscertainmentError("a parent event cluster cannot span frozen cities")
        if len({row["network_or_map_version_sha256"] for row in members}) != 1:
            raise EventAscertainmentError("a parent event cluster cannot span network/map versions")
        basis_pairs = {
            (
                row["cluster_basis"]["basis_kind"],
                row["cluster_basis"]["basis_reference_id"],
            )
            for row in members
        }
        if len(basis_pairs) != 1:
            raise EventAscertainmentError(
                "members of one parent cluster must share one replayable basis kind/reference"
            )
        kind = members[0]["cluster_basis"]["basis_kind"]
        if (
            kind
            == ParentClusterBasisKind.OVERLAPPING_EVENT_INTERVAL_AND_SHARED_DIRECTED_CORRIDOR.value
        ):
            corridors = {
                row["cluster_basis"]["shared_directed_corridor_reference_id"] for row in members
            }
            if len(corridors) != 1:
                raise EventAscertainmentError(
                    "overlap/corridor cluster members must share one directed corridor"
                )
            starts = [
                _parse_time(
                    row["cluster_basis"]["overlap_interval_start_at"],
                    name="cluster overlap start",
                )
                for row in members
            ]
            ends = [
                _parse_time(
                    row["cluster_basis"]["overlap_interval_end_at"],
                    name="cluster overlap end",
                )
                for row in members
            ]
            if max(starts) >= min(ends):
                raise EventAscertainmentError(
                    "overlap/corridor cluster has no non-empty common interval"
                )


class FH1SourceScreenedRosterBridge(_CommonArtifact):
    """Exact-cover bridge from source census to the landmark screened roster."""

    __slots__ = ("_bridge_sha256", "_canonical_bytes", "_provenance")

    @property
    def bridge_sha256(self) -> str:
        _validated_bridge_payload(self)
        return self._bridge_sha256

    @property
    def screened_event_manifest(self) -> ScreenedEventManifest:
        payload = _validated_bridge_payload(self)
        manifest = build_screened_event_manifest(
            tuple(
                ScreenedEvent(
                    event_id=row["logical_event_id"],
                    parent_event_cluster_id=row["parent_event_cluster_id"],
                    screening_record_sha256=row["screening_record_sha256"],
                )
                for row in payload["rows"]
            )
        )
        if manifest.manifest_sha256 != payload["screened_event_manifest_sha256"]:
            raise EventAscertainmentError("screened-event manifest digest drifted")
        return manifest

    @property
    def screened_event_manifest_sha256(self) -> str:
        _validated_bridge_payload(self)
        return str(_validated_bridge_payload(self)["screened_event_manifest_sha256"])


def _validated_bridge_payload(bridge: FH1SourceScreenedRosterBridge) -> dict[str, Any]:
    payload = _strict_payload(
        bridge,
        exact_type=FH1SourceScreenedRosterBridge,
        provenance=_BRIDGE_PROVENANCE,
        digest_slot="_bridge_sha256",
        name="source-screened-roster bridge",
    )
    _exact_keys(
        payload,
        {
            "assignment_policy_sha256",
            "authority",
            "census_sha256",
            "city_count",
            "decision_counts",
            "evidence_cutoff_at",
            "event_source_index_sha256",
            "logical_event_count",
            "parent_event_cluster_count",
            "policy_sha256",
            "reason_codes",
            "rows",
            "schema_version",
            "screened_event_manifest_sha256",
            "source_id",
            "source_registration_sha256",
        },
        name="source-screened-roster bridge",
    )
    if payload["schema_version"] != SOURCE_SCREENED_ROSTER_BRIDGE_SCHEMA_VERSION:
        raise EventAscertainmentError("unsupported source-screened-roster bridge schema")
    for field in (
        "assignment_policy_sha256",
        "census_sha256",
        "event_source_index_sha256",
        "policy_sha256",
        "screened_event_manifest_sha256",
        "source_registration_sha256",
    ):
        _sha256_hex(payload[field], name=field)
    _identifier(payload["source_id"], name="bridge source id")
    cutoff_text = payload["evidence_cutoff_at"]
    _parse_time(cutoff_text, name="bridge evidence cutoff")
    values = payload["rows"]
    if type(values) is not list or not values or len(values) > MAX_LOGICAL_EVENTS:
        raise EventAscertainmentError("screening-envelope roster must be non-empty and bounded")
    rows = [_checked_screening_row(row) for row in values]
    if any(row["evidence_cutoff_at"] != cutoff_text for row in rows):
        raise EventAscertainmentError("screening rows do not share the bridge evidence cutoff")
    if rows != sorted(rows, key=lambda row: row["logical_event_id"]):
        raise EventAscertainmentError("screening-envelope rows are not canonical")
    if len({row["logical_event_id"] for row in rows}) != len(rows):
        raise EventAscertainmentError("duplicate logical event in screening bridge")
    if len({row["screening_record_sha256"] for row in rows}) != len(rows):
        raise EventAscertainmentError("duplicate complete screening-envelope digest")
    expected_row_bindings = {
        "assignment_policy_sha256": payload["assignment_policy_sha256"],
        "census_sha256": payload["census_sha256"],
        "event_source_index_sha256": payload["event_source_index_sha256"],
        "policy_sha256": payload["policy_sha256"],
        "source_id": payload["source_id"],
        "source_registration_sha256": payload["source_registration_sha256"],
    }
    if any(
        row[field] != expected for row in rows for field, expected in expected_row_bindings.items()
    ):
        raise EventAscertainmentError("screening-row bridge binding drifted")
    cluster_cities: dict[str, set[str]] = {}
    for row in rows:
        cluster_cities.setdefault(row["parent_event_cluster_id"], set()).add(row["city_id"])
    _validate_cluster_replay_invariants(rows)
    if _exact_int(
        payload["logical_event_count"],
        name="bridge logical-event count",
        maximum=MAX_LOGICAL_EVENTS,
    ) != len(rows):
        raise EventAscertainmentError("bridge logical-event count drifted")
    if _exact_int(
        payload["parent_event_cluster_count"],
        name="bridge parent-cluster count",
        maximum=MAX_LOGICAL_EVENTS,
    ) != len(cluster_cities):
        raise EventAscertainmentError("bridge parent-cluster count drifted")
    if _exact_int(
        payload["city_count"], name="bridge city count", maximum=MAX_LOGICAL_EVENTS
    ) != len({row["city_id"] for row in rows}):
        raise EventAscertainmentError("bridge city count drifted")
    decision_counts = _exact_keys(
        payload["decision_counts"],
        {decision.value for decision in EventScreeningDecision},
        name="bridge decision counts",
    )
    expected_counts = {
        decision.value: sum(row["classification_decision"] == decision.value for row in rows)
        for decision in EventScreeningDecision
    }
    if decision_counts != expected_counts or any(
        type(value) is not int for value in decision_counts.values()
    ):
        raise EventAscertainmentError("bridge decision counts drifted")
    manifest = build_screened_event_manifest(
        tuple(
            ScreenedEvent(
                event_id=row["logical_event_id"],
                parent_event_cluster_id=row["parent_event_cluster_id"],
                screening_record_sha256=row["screening_record_sha256"],
            )
            for row in rows
        )
    )
    if manifest.manifest_sha256 != payload["screened_event_manifest_sha256"]:
        raise EventAscertainmentError("embedded screened-event manifest digest drifted")
    _checked_reasons(payload["reason_codes"])
    _checked_authority(payload["authority"])
    return payload


def build_fh1_source_screened_roster_bridge(
    source: EventSourceRegistration,
    census: EventCensusSpec,
    index: EventSourceIndex,
    policy: EventClassifierPolicy,
    receipts: tuple[EventClassificationReceipt, ...],
    assignments: tuple[ParentEventClusterAssignment, ...],
) -> FH1SourceScreenedRosterBridge:
    source_payload, census_payload, index_payload = _validated_source_census_index_chain(
        source, census, index
    )
    policy_payload = _validated_policy_payload(policy)
    expected_policy_bindings = {
        "source_registration_sha256": source._registration_sha256,
        "census_sha256": census._census_sha256,
        "event_source_index_sha256": index._index_sha256,
        "evidence_cutoff_at": census_payload["evidence_cutoff_at"],
    }
    if any(policy_payload[field] != value for field, value in expected_policy_bindings.items()):
        raise EventAscertainmentError("classifier policy source/census/index binding drifted")
    if type(receipts) is not tuple or type(assignments) is not tuple:
        raise TypeError("receipts and assignments must be immutable tuples")
    expected_count = index_payload["logical_event_count"]
    # Exact length/type rejection precedes dictionaries, sets, and canonicalization.
    if len(receipts) != expected_count or len(assignments) != expected_count:
        raise EventAscertainmentError(
            "receipts and assignments must exactly cover every indexed logical event"
        )
    if expected_count > MAX_LOGICAL_EVENTS:
        raise EventAscertainmentError("bridge roster exceeds the logical-event cap")
    if any(type(receipt) is not EventClassificationReceipt for receipt in receipts):
        raise TypeError("receipts must contain exact EventClassificationReceipt artifacts")
    if any(type(item) is not ParentEventClusterAssignment for item in assignments):
        raise TypeError("assignments must contain exact ParentEventClusterAssignment artifacts")

    receipt_payloads = [_validated_receipt_payload(receipt) for receipt in receipts]
    assignment_payloads = [_validated_assignment_payload(item) for item in assignments]
    if len({row["logical_event_id"] for row in receipt_payloads}) != len(receipt_payloads):
        raise EventAscertainmentError("duplicate classification receipt for logical event")
    if len({row["logical_event_id"] for row in assignment_payloads}) != len(assignment_payloads):
        raise EventAscertainmentError("duplicate parent-cluster assignment for logical event")
    indexed_ids = {row["logical_event_id"] for row in index_payload["selected_versions"]}
    if {row["logical_event_id"] for row in receipt_payloads} != indexed_ids:
        raise EventAscertainmentError("classification receipts do not exactly cover source index")
    if {row["logical_event_id"] for row in assignment_payloads} != indexed_ids:
        raise EventAscertainmentError("cluster assignments do not exactly cover source index")
    receipt_artifacts = {receipt.logical_event_id: receipt for receipt in receipts}
    assignment_artifacts = {item.logical_event_id: item for item in assignments}
    receipt_by_id = {row["logical_event_id"]: row for row in receipt_payloads}
    assignment_by_id = {row["logical_event_id"]: row for row in assignment_payloads}
    selected_by_id = {row["logical_event_id"]: row for row in index_payload["selected_versions"]}
    version_by_sha = {row["version_entry_sha256"]: row for row in index_payload["versions"]}

    envelopes: list[dict[str, Any]] = []
    assignment_policy_digests: set[str] = set()
    for logical_event_id in sorted(indexed_ids):
        receipt = receipt_artifacts[logical_event_id]
        assignment = assignment_artifacts[logical_event_id]
        receipt_payload = receipt_by_id[logical_event_id]
        assignment_payload = assignment_by_id[logical_event_id]
        selected = selected_by_id[logical_event_id]
        selected_sha = selected["selected_version_entry_sha256"]
        selected_version = version_by_sha[selected_sha]
        expected_receipt_bindings = {
            "source_registration_sha256": source._registration_sha256,
            "census_sha256": census._census_sha256,
            "event_source_index_sha256": index._index_sha256,
            "policy_sha256": policy._policy_sha256,
            "selected_source_event_version_sha256": selected_sha,
            "source_event_at_for_census_only": selected_version["event_at"],
        }
        if any(
            receipt_payload[field] != value for field, value in expected_receipt_bindings.items()
        ):
            raise EventAscertainmentError("classification receipt binding drifted")
        for criterion in receipt_payload["criteria"]:
            evidence_version = criterion["source_event_version_sha256"]
            if evidence_version is not None and evidence_version != selected_sha:
                raise EventAscertainmentError(
                    "classification evidence cites a stale or foreign source revision"
                )
        if receipt_payload["frozen_location_reference_id"] is not None:
            if (
                receipt_payload["location_evidence_source_event_version_sha256"] != selected_sha
                or receipt_payload["location_evidence_available_at"]
                != selected_version["available_at"]
            ):
                raise EventAscertainmentError("receipt frozen-location revision binding drifted")
        expected_assignment_bindings = {
            "source_registration_sha256": source._registration_sha256,
            "census_sha256": census._census_sha256,
            "event_source_index_sha256": index._index_sha256,
            "evidence_cutoff_at": index_payload["evidence_cutoff_at"],
            "selected_source_event_version_sha256": selected_sha,
            "source_event_at_for_census_only": selected_version["event_at"],
        }
        if any(
            assignment_payload[field] != value
            for field, value in expected_assignment_bindings.items()
        ):
            raise EventAscertainmentError("parent-cluster assignment binding drifted")
        for field in (
            "city_id",
            "frozen_location_reference_id",
            "location_unit_kind",
            "network_or_map_version_sha256",
        ):
            if assignment_payload[field] != receipt_payload[field]:
                raise EventAscertainmentError(
                    "independent classification and clustering identity bindings disagree"
                )
        assignment_policy_digests.add(assignment_payload["assignment_policy_sha256"])
        envelope = _screening_envelope_from_components(
            source=source,
            census=census,
            index=index,
            policy=policy,
            receipt=receipt,
            assignment=assignment,
        )
        row = dict(envelope)
        row["screening_record_sha256"] = _sha256(_canonical_bytes(envelope))
        _checked_screening_row(row)
        envelopes.append(row)
    if len(assignment_policy_digests) != 1:
        raise EventAscertainmentError("all parent clusters must use one assignment policy digest")

    cluster_cities: dict[str, set[str]] = {}
    for row in envelopes:
        cluster_cities.setdefault(row["parent_event_cluster_id"], set()).add(row["city_id"])
    if any(len(cities) != 1 for cities in cluster_cities.values()):
        raise EventAscertainmentError("a parent event cluster cannot span frozen cities")
    screened_manifest = build_screened_event_manifest(
        tuple(
            ScreenedEvent(
                event_id=row["logical_event_id"],
                parent_event_cluster_id=row["parent_event_cluster_id"],
                screening_record_sha256=row["screening_record_sha256"],
            )
            for row in envelopes
        )
    )
    decision_counts = {
        decision.value: sum(row["classification_decision"] == decision.value for row in envelopes)
        for decision in EventScreeningDecision
    }
    payload = {
        "assignment_policy_sha256": next(iter(assignment_policy_digests)),
        "authority": dict(_AUTHORITY_FLAGS),
        "census_sha256": census._census_sha256,
        "city_count": len({row["city_id"] for row in envelopes}),
        "decision_counts": decision_counts,
        "evidence_cutoff_at": census_payload["evidence_cutoff_at"],
        "event_source_index_sha256": index._index_sha256,
        "logical_event_count": len(envelopes),
        "parent_event_cluster_count": len(cluster_cities),
        "policy_sha256": policy._policy_sha256,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "rows": envelopes,
        "schema_version": SOURCE_SCREENED_ROSTER_BRIDGE_SCHEMA_VERSION,
        "screened_event_manifest_sha256": screened_manifest.manifest_sha256,
        "source_id": source_payload["source_id"],
        "source_registration_sha256": source._registration_sha256,
    }
    bridge = _seal(
        FH1SourceScreenedRosterBridge,
        payload,
        digest_slot="_bridge_sha256",
        provenance=_BRIDGE_PROVENANCE,
    )
    _validated_bridge_payload(bridge)
    return bridge


def validate_fh1_source_screened_roster_bridge(
    bridge: FH1SourceScreenedRosterBridge,
    *,
    source: EventSourceRegistration,
    census: EventCensusSpec,
    index: EventSourceIndex,
    policy: EventClassifierPolicy,
    receipts: tuple[EventClassificationReceipt, ...],
    assignments: tuple[ParentEventClusterAssignment, ...],
) -> bool:
    _validated_bridge_payload(bridge)
    regenerated = build_fh1_source_screened_roster_bridge(
        source, census, index, policy, receipts, assignments
    )
    if bridge._canonical_bytes != regenerated._canonical_bytes:
        raise EventAscertainmentError("bridge differs from deterministic full replay")
    if bridge._bridge_sha256 != regenerated._bridge_sha256:
        raise EventAscertainmentError("bridge digest differs from deterministic full replay")
    return True


__all__ = [
    "CriterionAssessment",
    "CriterionAssessmentInput",
    "CriterionReason",
    "CriterionState",
    "EventAscertainmentError",
    "EventCensusSpec",
    "EventClassificationReceipt",
    "EventClassifierPolicy",
    "EventIntrinsicEvidenceKind",
    "EventScreeningDecision",
    "EventSourceIndex",
    "EventSourceRegistration",
    "FH1SourceScreenedRosterBridge",
    "FORBIDDEN_EVIDENCE_KINDS",
    "FrozenLocationUnitKind",
    "ParentClusterBasis",
    "ParentClusterBasisKind",
    "ParentEventClusterAssignment",
    "REQUIRED_CRITERIA",
    "SourceEventVersion",
    "SourceEventVersionInput",
    "TARGET_EVENT_CLASS",
    "assign_parent_event_cluster",
    "build_event_census_spec",
    "build_event_classifier_policy",
    "build_event_source_index",
    "build_fh1_source_screened_roster_bridge",
    "canonical_frozen_location_evidence_bytes",
    "issue_event_classification_receipt",
    "register_event_source",
    "validate_fh1_source_screened_roster_bridge",
]
