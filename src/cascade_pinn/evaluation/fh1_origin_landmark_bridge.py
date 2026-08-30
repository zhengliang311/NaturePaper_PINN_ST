"""Non-authorizing bridge from source revisions to the F-H1 landmark origin.

This module never treats a physical/source ``event_at`` clock as the landmark
origin.  When an event has a first qualifying revision with no earlier
scientific UNKNOWN, ``t0`` is that immutable revision's ``available_at`` clock.
A candidate ``tau0`` then gives ``issue_at``.  The latest census decision is an
audit fact only: later revisions do not rewrite a defensible earlier origin.

The bridge retains every screened logical event in its accounting rows.  It
does not issue the existing landmark-v0.1 ``IssueTimeSnapshot`` or
``EligibilityAssessment`` because those artifacts cannot honestly represent a
missing origin.  Instead it emits a fixed origin bundle and the mechanically
replayed as-of-issue eligibility state when an origin is found; that state may
be ELIGIBLE, INELIGIBLE, or UNKNOWN.  A successor landmark contract is required.
Missing, duplicate, stale, or malformed technical inputs abort construction
instead of becoming scientific UNKNOWN.  All artifacts remain non-authorizing.
In particular, ``OriginStatus.FOUND`` records only a candidate history scan and
does not assert external verification of the origin.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

from .fh1_event_ascertainment import (
    REQUIRED_CRITERIA,
    CriterionReason,
    CriterionState,
    EventCensusSpec,
    EventClassificationReceipt,
    EventClassifierPolicy,
    EventIntrinsicEvidenceKind,
    EventScreeningDecision,
    EventSourceIndex,
    EventSourceRegistration,
    FH1SourceScreenedRosterBridge,
    FrozenLocationUnitKind,
)
from .fh1_landmark_risk_set import (
    EligibilityState,
)

TAU0_SCHEMA_VERSION: Final = "FH1-CANDIDATE-TAU0-SPEC-v0.1"
VERSION_QUALIFICATION_SCHEMA_VERSION: Final = "FH1-PER-VERSION-QUALIFICATION-v0.1"
ORIGIN_LANDMARK_BRIDGE_SCHEMA_VERSION: Final = "FH1-ORIGIN-LANDMARK-BRIDGE-v0.1"

MAX_SOURCE_VERSIONS: Final = 100_000
MAX_LOGICAL_EVENTS: Final = 25_000
MAX_EVIDENCE_BYTES: Final = 64 * 1024 * 1024
MAX_AGGREGATE_EVIDENCE_BYTES: Final = 256 * 1024 * 1024
MAX_CANONICAL_BYTES: Final = 64 * 1024 * 1024
MAX_TAU0_SECONDS: Final = 7 * 24 * 60 * 60

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")

_PERSISTENT_REASONS: Final = (
    "CANDIDATE_TAU0_NOT_FROZEN",
    "CLASSIFIER_POLICY_DRAFT_NOT_FROZEN",
    "CONFIRMATORY_AND_RESEARCH_USE_NOT_AUTHORIZED",
    "ELIGIBILITY_TRANSFER_NOT_INDEPENDENTLY_VERIFIED",
    "EVENT_SOURCE_IMPORT_NOT_AUTHORIZED",
    "FIRST_QUALIFYING_VERSION_NOT_EXTERNALLY_VERIFIED",
    "ISSUE_TIME_SNAPSHOT_NOT_ISSUED_BY_FOUNDATION_BRIDGE",
    "LANDMARK_V0_1_NOT_CONNECTED_SUCCESSOR_REQUIRED",
    "NONELIGIBLE_EVENTS_HAVE_NO_INVENTED_ISSUE_TIME_SNAPSHOT",
    "OUTCOME_BLINDING_NOT_INDEPENDENTLY_VERIFIED",
    "PER_VERSION_QUALIFICATION_NOT_INDEPENDENTLY_ADJUDICATED",
    "SCIENTIFIC_CLAIM_NOT_ESTABLISHED",
    "SOURCE_CENSUS_COMPLETENESS_NOT_INDEPENDENTLY_VERIFIED",
    "SOURCE_LICENSE_ACCESS_AND_SENSITIVITY_NOT_CLEARED",
    "SOURCE_SPECIFIC_EVIDENCE_EXTRACTION_NOT_REPLAYED",
    "TECHNICAL_MISSINGNESS_BLOCKS_ARTIFACT_CONSTRUCTION",
)

_AUTHORITY: Final = MappingProxyType(
    {
        "candidate_tau0_frozen": False,
        "classifier_policy_frozen": False,
        "confirmatory_use_authorized": False,
        "eligibility_transfer_verified": False,
        "event_source_import_authorized": False,
        "first_qualifying_version_verified": False,
        "issue_time_snapshot_roster_complete": False,
        "outcome_blinding_independently_verified": False,
        "per_version_qualification_verified": False,
        "research_use_authorized": False,
        "scientific_claim_established": False,
        "source_census_completeness_independently_verified": False,
        "source_license_access_and_sensitivity_cleared": False,
        "source_specific_extraction_replayed": False,
    }
)

_TAU0_PROVENANCE = object()
_VERSION_RECEIPT_PROVENANCE = object()
_BRIDGE_PROVENANCE = object()

_COMPATIBLE_EVIDENCE: Final = MappingProxyType(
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
_SPATIAL_CRITERIA: Final = (
    "LOCALIZED",
    "SPATIALLY_IDENTIFIABLE",
    "UNIQUE_FROZEN_LOCATION",
)


class OriginLandmarkBridgeError(ValueError):
    """Raised when an issue-time origin cannot be replayed exactly."""


class OriginStatus(StrEnum):
    """Candidate history-scan result; never an externally verified origin claim."""

    FOUND = "FOUND"
    NOT_REQUIRED = "NOT_REQUIRED"
    SCIENTIFIC_UNKNOWN_HOLD = "SCIENTIFIC_UNKNOWN_HOLD"

    def __bool__(self) -> bool:
        raise TypeError("OriginStatus has no implicit truth value")


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise OriginLandmarkBridgeError(f"{name} is not a safe identifier")
    return value


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise OriginLandmarkBridgeError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _exact_int(value: object, *, name: str, minimum: int = 0, maximum: int) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if value < minimum or value > maximum:
        raise OriginLandmarkBridgeError(f"{name} is outside its allowed bounds")
    return value


def _aware_utc(value: object, *, name: str) -> datetime:
    if type(value) is not datetime:
        raise TypeError(f"{name} must be an exact datetime")
    if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
        raise OriginLandmarkBridgeError(f"{name} must be timezone-aware UTC")
    return value.astimezone(UTC)


def _time_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object, *, name: str) -> datetime:
    if type(value) is not str or not value.endswith("Z"):
        raise OriginLandmarkBridgeError(f"{name} is not a canonical UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise OriginLandmarkBridgeError(f"{name} is not a canonical UTC timestamp") from exc
    parsed = _aware_utc(parsed, name=name)
    if _time_text(parsed) != value:
        raise OriginLandmarkBridgeError(f"{name} is not a canonical UTC timestamp")
    return parsed


def _candidate_issue_at(t0: datetime, tau0_seconds: int) -> datetime:
    try:
        return t0 + timedelta(seconds=tau0_seconds)
    except OverflowError as exc:
        raise OriginLandmarkBridgeError(
            "candidate t0 plus tau0 exceeds the supported datetime range"
        ) from exc


def _exact_keys(value: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        raise OriginLandmarkBridgeError(f"{name} has an unexpected schema")
    return value


def _canonical_bytes(value: object) -> bytes:
    raw = (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    if len(raw) > MAX_CANONICAL_BYTES:
        raise OriginLandmarkBridgeError("canonical artifact exceeds the byte cap")
    return raw


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _wire(artifact: object, *, name: str) -> dict[str, Any]:
    method = getattr(artifact, "canonical_json_bytes", None)
    if not callable(method):
        raise TypeError(f"{name} does not expose canonical_json_bytes")
    raw = method()
    if type(raw) is not bytes or len(raw) > MAX_CANONICAL_BYTES:
        raise OriginLandmarkBridgeError(f"{name} canonical bytes are invalid or oversized")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OriginLandmarkBridgeError(f"{name} canonical bytes are invalid") from exc
    if _canonical_bytes(payload) != raw or type(payload) is not dict:
        raise OriginLandmarkBridgeError(f"{name} bytes are not a canonical object")
    return payload


def _checked_authority(value: object) -> dict[str, Any]:
    payload = _exact_keys(value, set(_AUTHORITY), name="origin authority")
    if any(type(item) is not bool for item in payload.values()):
        raise OriginLandmarkBridgeError("authority flags must be exact booleans")
    if payload != dict(_AUTHORITY):
        raise OriginLandmarkBridgeError("all origin authority flags must remain false")
    return payload


def _checked_reasons(value: object) -> tuple[str, ...]:
    if type(value) is not list:
        raise OriginLandmarkBridgeError("reason codes must be a canonical array")
    checked = tuple(_identifier(item, name="origin reason code") for item in value)
    if checked != _PERSISTENT_REASONS:
        raise OriginLandmarkBridgeError("persistent origin limitations drifted")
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
        raise OriginLandmarkBridgeError(f"{name} was not factory-issued")
    raw = getattr(artifact, "_canonical_bytes", None)
    digest = getattr(artifact, digest_slot, None)
    if type(raw) is not bytes or type(digest) is not str:
        raise OriginLandmarkBridgeError(f"{name} sealed fields are incomplete")
    if len(raw) > MAX_CANONICAL_BYTES:
        raise OriginLandmarkBridgeError(f"{name} canonical bytes exceed cap")
    if _sha256(raw) != digest:
        raise OriginLandmarkBridgeError(f"{name} digest does not bind canonical bytes")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OriginLandmarkBridgeError(f"{name} canonical bytes are invalid") from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw:
        raise OriginLandmarkBridgeError(f"{name} bytes are not canonical JSON")
    return payload


def _seal(
    cls: type,
    payload: dict[str, Any],
    *,
    digest_slot: str,
    provenance: object,
    attachments: dict[str, object] | None = None,
) -> Any:
    artifact = object.__new__(cls)
    raw = _canonical_bytes(payload)
    object.__setattr__(artifact, "_canonical_bytes", raw)
    object.__setattr__(artifact, digest_slot, _sha256(raw))
    object.__setattr__(artifact, "_provenance", provenance)
    for field, value in (attachments or {}).items():
        object.__setattr__(artifact, field, value)
    return artifact


@dataclass(frozen=True, slots=True)
class VersionCriterionAssessment:
    """Scientific criterion state for exactly one immutable source revision."""

    criterion_id: str
    state: CriterionState
    reason: CriterionReason
    evidence_kind: EventIntrinsicEvidenceKind | None = None
    evidence_extract_sha256: str | None = None

    def __post_init__(self) -> None:
        _version_criterion_payload(self)


@dataclass(frozen=True, slots=True)
class VersionCriterionInput:
    """Transient exact evidence bytes; receipt artifacts retain only digest/count."""

    assessment: VersionCriterionAssessment
    raw_evidence_extract_bytes: bytes | None = None

    def __post_init__(self) -> None:
        if type(self.assessment) is not VersionCriterionAssessment:
            raise TypeError("assessment must have exact type VersionCriterionAssessment")
        row = _version_criterion_payload(self.assessment)
        raw = self.raw_evidence_extract_bytes
        if row["evidence_extract_sha256"] is None:
            if raw is not None:
                raise OriginLandmarkBridgeError("unbound criterion cannot carry evidence bytes")
            return
        if type(raw) is not bytes:
            raise TypeError("raw_evidence_extract_bytes must be exact bytes")
        if not raw or len(raw) > MAX_EVIDENCE_BYTES:
            raise OriginLandmarkBridgeError("criterion evidence bytes are empty or oversized")
        if _sha256(raw) != row["evidence_extract_sha256"]:
            raise OriginLandmarkBridgeError("criterion digest does not match exact evidence bytes")


def _version_criterion_payload(assessment: VersionCriterionAssessment) -> dict[str, Any]:
    if type(assessment) is not VersionCriterionAssessment:
        raise TypeError("criterion assessment must have exact type VersionCriterionAssessment")
    criterion_id = _identifier(assessment.criterion_id, name="criterion id")
    if criterion_id not in REQUIRED_CRITERIA:
        raise OriginLandmarkBridgeError("criterion is outside the non-weakenable set")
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
        raise OriginLandmarkBridgeError("criterion state/reason combination is invalid")
    optional = (assessment.evidence_kind, assessment.evidence_extract_sha256)
    if all(value is None for value in optional):
        if (
            assessment.state is not CriterionState.UNKNOWN
            or assessment.reason is not CriterionReason.INTRINSIC_EVIDENCE_MISSING
        ):
            raise OriginLandmarkBridgeError(
                "only missing-evidence scientific UNKNOWN may omit evidence"
            )
        kind = None
        digest = None
    elif any(value is None for value in optional):
        raise OriginLandmarkBridgeError("criterion evidence binding is incomplete")
    else:
        if assessment.reason is CriterionReason.INTRINSIC_EVIDENCE_MISSING:
            raise OriginLandmarkBridgeError("evidence-bound UNKNOWN cannot mean missing")
        if type(assessment.evidence_kind) is not EventIntrinsicEvidenceKind:
            raise TypeError("evidence kind must be an EventIntrinsicEvidenceKind")
        kind = assessment.evidence_kind.value
        if kind not in _COMPATIBLE_EVIDENCE[criterion_id]:
            raise OriginLandmarkBridgeError("evidence kind is incompatible with criterion")
        digest = _sha256_hex(assessment.evidence_extract_sha256, name="criterion evidence digest")
    return {
        "criterion_id": criterion_id,
        "evidence_extract_sha256": digest,
        "evidence_kind": kind,
        "reason": assessment.reason.value,
        "state": assessment.state.value,
    }


def _decision(states: tuple[CriterionState, ...]) -> EventScreeningDecision:
    if all(state is CriterionState.PRESENT for state in states):
        return EventScreeningDecision.ELIGIBLE
    if any(state is CriterionState.ABSENT for state in states):
        return EventScreeningDecision.INELIGIBLE
    return EventScreeningDecision.UNKNOWN


class CandidateTau0Spec(_FactoryArtifact):
    """Explicit, candidate-only offset from t0 to the prediction issue time."""

    __slots__ = ("_canonical_bytes", "_provenance", "_tau0_sha256")

    @property
    def tau0_sha256(self) -> str:
        _validated_tau0_payload(self)
        return self._tau0_sha256

    @property
    def tau0_seconds(self) -> int:
        return int(_validated_tau0_payload(self)["tau0_seconds"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_tau0_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    def canonical_json_bytes(self) -> bytes:
        _validated_tau0_payload(self)
        return bytes(self._canonical_bytes)


def _validated_tau0_payload(spec: CandidateTau0Spec) -> dict[str, Any]:
    payload = _strict_payload(
        spec,
        exact_type=CandidateTau0Spec,
        provenance=_TAU0_PROVENANCE,
        digest_slot="_tau0_sha256",
        name="candidate tau0 specification",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "candidate",
            "reason_codes",
            "schema_version",
            "tau0_id",
            "tau0_seconds",
            "tau0_source_sha256",
        },
        name="candidate tau0 specification",
    )
    if payload["schema_version"] != TAU0_SCHEMA_VERSION:
        raise OriginLandmarkBridgeError("unsupported tau0 schema")
    _identifier(payload["tau0_id"], name="tau0 id")
    _sha256_hex(payload["tau0_source_sha256"], name="tau0 source digest")
    _exact_int(
        payload["tau0_seconds"],
        name="tau0 seconds",
        minimum=1,
        maximum=MAX_TAU0_SECONDS,
    )
    if type(payload["candidate"]) is not bool or payload["candidate"] is not True:
        raise OriginLandmarkBridgeError("tau0 must remain an explicit candidate")
    _checked_reasons(payload["reason_codes"])
    _checked_authority(payload["authority"])
    return payload


def build_candidate_tau0_spec(
    *, tau0_id: str, tau0_seconds: int, tau0_source_sha256: str
) -> CandidateTau0Spec:
    payload = {
        "authority": dict(_AUTHORITY),
        "candidate": True,
        "reason_codes": list(_PERSISTENT_REASONS),
        "schema_version": TAU0_SCHEMA_VERSION,
        "tau0_id": _identifier(tau0_id, name="tau0 id"),
        "tau0_seconds": _exact_int(
            tau0_seconds,
            name="tau0 seconds",
            minimum=1,
            maximum=MAX_TAU0_SECONDS,
        ),
        "tau0_source_sha256": _sha256_hex(tau0_source_sha256, name="tau0 source digest"),
    }
    spec = _seal(
        CandidateTau0Spec,
        payload,
        digest_slot="_tau0_sha256",
        provenance=_TAU0_PROVENANCE,
    )
    _validated_tau0_payload(spec)
    return spec


class PerVersionQualificationReceipt(_FactoryArtifact):
    """Exact scientific qualification state for one immutable source revision."""

    __slots__ = ("_canonical_bytes", "_provenance", "_receipt_sha256")

    @property
    def receipt_sha256(self) -> str:
        _validated_version_receipt_payload(self)
        return self._receipt_sha256

    @property
    def logical_event_id(self) -> str:
        return str(_validated_version_receipt_payload(self)["logical_event_id"])

    @property
    def source_event_version_sha256(self) -> str:
        return str(_validated_version_receipt_payload(self)["source_event_version_sha256"])

    @property
    def decision(self) -> EventScreeningDecision:
        return EventScreeningDecision(_validated_version_receipt_payload(self)["decision"])

    @property
    def available_at(self) -> datetime:
        return _parse_time(
            _validated_version_receipt_payload(self)["available_at"],
            name="version available_at",
        )

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_version_receipt_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    def canonical_json_bytes(self) -> bytes:
        _validated_version_receipt_payload(self)
        return bytes(self._canonical_bytes)


def _checked_criterion_rows(value: object) -> tuple[dict[str, Any], ...]:
    if type(value) is not list or len(value) != len(REQUIRED_CRITERIA):
        raise OriginLandmarkBridgeError("version receipt must contain the exact criteria")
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
                "state",
            },
            name="version criterion row",
        )
        criterion_id = _identifier(row["criterion_id"], name="criterion id")
        if criterion_id not in REQUIRED_CRITERIA:
            raise OriginLandmarkBridgeError("receipt criterion is outside the exact set")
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
            raise OriginLandmarkBridgeError("receipt criterion state/reason drifted")
        optional = (
            row["evidence_kind"],
            row["evidence_extract_sha256"],
            row["evidence_extract_byte_count"],
        )
        if all(item is None for item in optional):
            if (
                state is not CriterionState.UNKNOWN
                or reason is not CriterionReason.INTRINSIC_EVIDENCE_MISSING
            ):
                raise OriginLandmarkBridgeError(
                    "only missing-evidence UNKNOWN may omit criterion evidence"
                )
        elif any(item is None for item in optional):
            raise OriginLandmarkBridgeError("version criterion evidence is partially bound")
        else:
            if reason is CriterionReason.INTRINSIC_EVIDENCE_MISSING:
                raise OriginLandmarkBridgeError("evidence-bound UNKNOWN cannot mean missing")
            kind = EventIntrinsicEvidenceKind(row["evidence_kind"])
            if kind.value not in _COMPATIBLE_EVIDENCE[criterion_id]:
                raise OriginLandmarkBridgeError("receipt evidence kind is incompatible")
            _sha256_hex(row["evidence_extract_sha256"], name="evidence extract digest")
            if (
                _exact_int(
                    row["evidence_extract_byte_count"],
                    name="evidence extract byte count",
                    minimum=1,
                    maximum=MAX_EVIDENCE_BYTES,
                )
                == 0
            ):
                raise OriginLandmarkBridgeError("evidence extract must be non-empty")
        rows.append(dict(row))
    aggregate_evidence_bytes = sum(
        0 if row["evidence_extract_byte_count"] is None else row["evidence_extract_byte_count"]
        for row in rows
    )
    if aggregate_evidence_bytes > MAX_AGGREGATE_EVIDENCE_BYTES:
        raise OriginLandmarkBridgeError(
            "version receipt aggregate evidence bytes exceed the static validation cap"
        )
    if tuple(row["criterion_id"] for row in rows) != REQUIRED_CRITERIA:
        raise OriginLandmarkBridgeError("version criteria are not canonical and exact")
    return tuple(rows)


def _directed_location_envelope(
    *,
    available_at: str,
    city_id: str,
    frozen_location_reference_id: str,
    location_unit_kind: str,
    network_or_map_version_sha256: str,
    source_event_version_sha256: str,
) -> dict[str, str]:
    _parse_time(available_at, name="directed-location available_at")
    _identifier(city_id, name="city id")
    _identifier(frozen_location_reference_id, name="frozen directed location reference id")
    FrozenLocationUnitKind(location_unit_kind)
    _sha256_hex(network_or_map_version_sha256, name="network/map version digest")
    _sha256_hex(source_event_version_sha256, name="source-event version digest")
    return {
        "available_at": available_at,
        "city_id": city_id,
        "evidence_kind": EventIntrinsicEvidenceKind.EVENT_LOCATION.value,
        "frozen_location_reference_id": frozen_location_reference_id,
        "location_unit_kind": location_unit_kind,
        "network_or_map_version_sha256": network_or_map_version_sha256,
        "selected_source_event_version_sha256": source_event_version_sha256,
    }


def _validated_version_receipt_payload(
    receipt: PerVersionQualificationReceipt,
) -> dict[str, Any]:
    payload = _strict_payload(
        receipt,
        exact_type=PerVersionQualificationReceipt,
        provenance=_VERSION_RECEIPT_PROVENANCE,
        digest_slot="_receipt_sha256",
        name="per-version qualification receipt",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "available_at",
            "census_sha256",
            "city_id",
            "criteria",
            "decision",
            "frozen_location_reference_id",
            "evidence_cutoff_at",
            "event_source_index_sha256",
            "location_unit_kind",
            "logical_event_id",
            "network_or_map_version_sha256",
            "policy_sha256",
            "reason_codes",
            "revision_sequence",
            "schema_version",
            "source_event_version_id",
            "source_event_version_sha256",
            "source_registration_sha256",
        },
        name="per-version qualification receipt",
    )
    if payload["schema_version"] != VERSION_QUALIFICATION_SCHEMA_VERSION:
        raise OriginLandmarkBridgeError("unsupported per-version receipt schema")
    for field in ("city_id", "logical_event_id", "source_event_version_id"):
        _identifier(payload[field], name=field)
    for field in (
        "census_sha256",
        "event_source_index_sha256",
        "network_or_map_version_sha256",
        "policy_sha256",
        "source_event_version_sha256",
        "source_registration_sha256",
    ):
        _sha256_hex(payload[field], name=field)
    available_at = _parse_time(payload["available_at"], name="version available_at")
    cutoff = _parse_time(payload["evidence_cutoff_at"], name="evidence cutoff")
    if available_at > cutoff:
        raise OriginLandmarkBridgeError("post-cutoff version cannot receive qualification")
    _exact_int(
        payload["revision_sequence"],
        name="revision sequence",
        maximum=2**31 - 1,
    )
    rows = _checked_criterion_rows(payload["criteria"])
    expected_decision = _decision(tuple(CriterionState(row["state"]) for row in rows))
    if payload["decision"] != expected_decision.value:
        raise OriginLandmarkBridgeError("per-version decision does not follow exact conjunction")
    location_values = (
        payload["frozen_location_reference_id"],
        payload["location_unit_kind"],
    )
    if any(value is None for value in location_values) and not all(
        value is None for value in location_values
    ):
        raise OriginLandmarkBridgeError("directed-location binding is incomplete")
    spatial_rows = [row for row in rows if row["criterion_id"] in _SPATIAL_CRITERIA]
    if all(value is not None for value in location_values):
        envelope = _directed_location_envelope(
            available_at=payload["available_at"],
            city_id=payload["city_id"],
            frozen_location_reference_id=payload["frozen_location_reference_id"],
            location_unit_kind=payload["location_unit_kind"],
            network_or_map_version_sha256=payload["network_or_map_version_sha256"],
            source_event_version_sha256=payload["source_event_version_sha256"],
        )
        raw = _canonical_bytes(envelope)
        if any(
            row["state"] != CriterionState.PRESENT.value
            or row["evidence_kind"] != EventIntrinsicEvidenceKind.EVENT_LOCATION.value
            or row["evidence_extract_sha256"] != _sha256(raw)
            or row["evidence_extract_byte_count"] != len(raw)
            for row in spatial_rows
        ):
            raise OriginLandmarkBridgeError(
                "directed location is not bound by all canonical spatial criteria"
            )
    elif any(row["state"] == CriterionState.PRESENT.value for row in spatial_rows):
        raise OriginLandmarkBridgeError(
            "PRESENT spatial criteria require a frozen directed location"
        )
    if expected_decision is EventScreeningDecision.ELIGIBLE and any(
        value is None for value in location_values
    ):
        raise OriginLandmarkBridgeError("eligible version requires directed location")
    _checked_reasons(payload["reason_codes"])
    _checked_authority(payload["authority"])
    return payload


def canonical_directed_location_evidence_bytes(
    index: EventSourceIndex,
    *,
    logical_event_id: str,
    source_event_version_sha256: str,
    city_id: str,
    frozen_location_reference_id: str,
    location_unit_kind: FrozenLocationUnitKind,
    network_or_map_version_sha256: str,
) -> bytes:
    """Return the exact per-version spatial evidence envelope."""

    if type(index) is not EventSourceIndex:
        raise TypeError("index must have exact type EventSourceIndex")
    index_payload = _wire(index, name="event-source index")
    logical_event_id = _identifier(logical_event_id, name="logical event id")
    version_sha = _sha256_hex(source_event_version_sha256, name="source-event version digest")
    matches = [
        row
        for row in index_payload["versions"]
        if row["logical_event_id"] == logical_event_id
        and row["version_entry_sha256"] == version_sha
    ]
    if len(matches) != 1:
        raise OriginLandmarkBridgeError("directed-location version is absent or ambiguous")
    if type(location_unit_kind) is not FrozenLocationUnitKind:
        raise TypeError("location_unit_kind must be a FrozenLocationUnitKind")
    return _canonical_bytes(
        _directed_location_envelope(
            available_at=matches[0]["available_at"],
            city_id=_identifier(city_id, name="city id"),
            frozen_location_reference_id=_identifier(
                frozen_location_reference_id,
                name="frozen directed location reference id",
            ),
            location_unit_kind=location_unit_kind.value,
            network_or_map_version_sha256=_sha256_hex(
                network_or_map_version_sha256, name="network/map version digest"
            ),
            source_event_version_sha256=version_sha,
        )
    )


def _validated_ascertainment_chain(
    source: EventSourceRegistration,
    census: EventCensusSpec,
    index: EventSourceIndex,
    policy: EventClassifierPolicy,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    if type(source) is not EventSourceRegistration:
        raise TypeError("source must have exact type EventSourceRegistration")
    if type(census) is not EventCensusSpec:
        raise TypeError("census must have exact type EventCensusSpec")
    if type(index) is not EventSourceIndex:
        raise TypeError("index must have exact type EventSourceIndex")
    if type(policy) is not EventClassifierPolicy:
        raise TypeError("policy must have exact type EventClassifierPolicy")
    source_payload = _wire(source, name="event-source registration")
    census_payload = _wire(census, name="event-census specification")
    index_payload = _wire(index, name="event-source index")
    policy_payload = _wire(policy, name="event-classifier policy")
    if census_payload["source_registration_sha256"] != source.registration_sha256:
        raise OriginLandmarkBridgeError("census source-registration binding drifted")
    if index_payload["source_registration_sha256"] != source.registration_sha256:
        raise OriginLandmarkBridgeError("index source-registration binding drifted")
    if index_payload["census_sha256"] != census.census_sha256:
        raise OriginLandmarkBridgeError("index census binding drifted")
    expected_policy = {
        "source_registration_sha256": source.registration_sha256,
        "census_sha256": census.census_sha256,
        "event_source_index_sha256": index.index_sha256,
        "evidence_cutoff_at": census_payload["evidence_cutoff_at"],
    }
    if any(policy_payload[field] != expected for field, expected in expected_policy.items()):
        raise OriginLandmarkBridgeError("classifier policy binding drifted")
    if tuple(row["criterion_id"] for row in policy_payload["criteria"]) != REQUIRED_CRITERIA:
        raise OriginLandmarkBridgeError("classifier policy criterion set drifted")
    return source_payload, census_payload, index_payload, policy_payload


def issue_per_version_qualification_receipt(
    source: EventSourceRegistration,
    census: EventCensusSpec,
    index: EventSourceIndex,
    policy: EventClassifierPolicy,
    *,
    logical_event_id: str,
    source_event_version_sha256: str,
    city_id: str,
    network_or_map_version_sha256: str,
    criterion_inputs: tuple[VersionCriterionInput, ...],
    frozen_location_reference_id: str | None = None,
    location_unit_kind: FrozenLocationUnitKind | None = None,
) -> PerVersionQualificationReceipt:
    """Issue one receipt without inferring any state from the latest receipt."""

    _, census_payload, index_payload, _ = _validated_ascertainment_chain(
        source, census, index, policy
    )
    logical_event_id = _identifier(logical_event_id, name="logical event id")
    version_sha = _sha256_hex(source_event_version_sha256, name="source-event version digest")
    matches = [
        row
        for row in index_payload["versions"]
        if row["logical_event_id"] == logical_event_id
        and row["version_entry_sha256"] == version_sha
    ]
    if len(matches) != 1:
        raise OriginLandmarkBridgeError("source-event version is absent or ambiguous")
    version = matches[0]
    if type(criterion_inputs) is not tuple:
        raise TypeError("criterion_inputs must be an immutable tuple")
    if len(criterion_inputs) != len(REQUIRED_CRITERIA):
        raise OriginLandmarkBridgeError("criterion inputs must exactly cover the policy")
    if any(type(item) is not VersionCriterionInput for item in criterion_inputs):
        raise TypeError("criterion_inputs contain a non-VersionCriterionInput value")
    aggregate_bytes = sum(
        0 if item.raw_evidence_extract_bytes is None else len(item.raw_evidence_extract_bytes)
        for item in criterion_inputs
    )
    if aggregate_bytes > MAX_AGGREGATE_EVIDENCE_BYTES:
        raise OriginLandmarkBridgeError("aggregate criterion evidence bytes exceed cap")
    rows: list[dict[str, Any]] = []
    raw_by_criterion: dict[str, bytes | None] = {}
    for item in criterion_inputs:
        VersionCriterionInput.__post_init__(item)
        row = _version_criterion_payload(item.assessment)
        row["evidence_extract_byte_count"] = (
            None
            if item.raw_evidence_extract_bytes is None
            else len(item.raw_evidence_extract_bytes)
        )
        rows.append(row)
        raw_by_criterion[row["criterion_id"]] = item.raw_evidence_extract_bytes
    rows.sort(key=lambda row: row["criterion_id"])
    if tuple(row["criterion_id"] for row in rows) != REQUIRED_CRITERIA:
        raise OriginLandmarkBridgeError("criterion inputs contain a duplicate or omission")
    decision = _decision(tuple(CriterionState(row["state"]) for row in rows))
    city_id = _identifier(city_id, name="city id")
    map_sha = _sha256_hex(network_or_map_version_sha256, name="network/map version digest")
    if (frozen_location_reference_id is None) != (location_unit_kind is None):
        raise OriginLandmarkBridgeError("frozen location id and unit must be supplied together")
    if frozen_location_reference_id is None:
        location_id: str | None = None
        unit: str | None = None
    else:
        location_id = _identifier(
            frozen_location_reference_id, name="frozen directed location reference id"
        )
        if type(location_unit_kind) is not FrozenLocationUnitKind:
            raise TypeError("location_unit_kind must be a FrozenLocationUnitKind")
        unit = location_unit_kind.value
    spatial_rows = [row for row in rows if row["criterion_id"] in _SPATIAL_CRITERIA]
    if location_id is not None:
        expected_raw = _canonical_bytes(
            _directed_location_envelope(
                available_at=version["available_at"],
                city_id=city_id,
                frozen_location_reference_id=location_id,
                location_unit_kind=unit,
                network_or_map_version_sha256=map_sha,
                source_event_version_sha256=version_sha,
            )
        )
        if any(
            row["state"] != CriterionState.PRESENT.value
            or row["evidence_kind"] != EventIntrinsicEvidenceKind.EVENT_LOCATION.value
            or raw_by_criterion[row["criterion_id"]] != expected_raw
            for row in spatial_rows
        ):
            raise OriginLandmarkBridgeError(
                "frozen location requires three canonical PRESENT spatial extracts"
            )
    elif any(row["state"] == CriterionState.PRESENT.value for row in spatial_rows):
        raise OriginLandmarkBridgeError(
            "PRESENT spatial criterion requires a frozen directed location"
        )
    if decision is EventScreeningDecision.ELIGIBLE and location_id is None:
        raise OriginLandmarkBridgeError("eligible source version requires frozen location")
    payload = {
        "authority": dict(_AUTHORITY),
        "available_at": version["available_at"],
        "census_sha256": census.census_sha256,
        "city_id": city_id,
        "criteria": rows,
        "decision": decision.value,
        "evidence_cutoff_at": census_payload["evidence_cutoff_at"],
        "event_source_index_sha256": index.index_sha256,
        "frozen_location_reference_id": location_id,
        "location_unit_kind": unit,
        "logical_event_id": logical_event_id,
        "network_or_map_version_sha256": map_sha,
        "policy_sha256": policy.policy_sha256,
        "reason_codes": list(_PERSISTENT_REASONS),
        "revision_sequence": version["revision_sequence"],
        "schema_version": VERSION_QUALIFICATION_SCHEMA_VERSION,
        "source_event_version_id": version["source_event_version_id"],
        "source_event_version_sha256": version_sha,
        "source_registration_sha256": source.registration_sha256,
    }
    receipt = _seal(
        PerVersionQualificationReceipt,
        payload,
        digest_slot="_receipt_sha256",
        provenance=_VERSION_RECEIPT_PROVENANCE,
    )
    _validated_version_receipt_payload(receipt)
    return receipt


def _eligibility_state(decision: EventScreeningDecision) -> EligibilityState:
    mapping = {
        EventScreeningDecision.ELIGIBLE: EligibilityState.ELIGIBLE,
        EventScreeningDecision.INELIGIBLE: EligibilityState.INELIGIBLE,
        EventScreeningDecision.UNKNOWN: EligibilityState.UNKNOWN,
    }
    return mapping[decision]


_ORIGIN_FIELDS: Final = {
    "first_qualifying_receipt_sha256",
    "first_qualifying_revision_sequence",
    "first_qualifying_source_event_version_id",
    "first_qualifying_source_event_version_sha256",
    "issue_at",
    "origin_city_id",
    "origin_frozen_location_reference_id",
    "origin_location_unit_kind",
    "origin_network_or_map_version_sha256",
    "t0_at",
    "t0_clock_semantics",
}
_AS_OF_ISSUE_FIELDS: Final = {
    "as_of_issue_available_at",
    "as_of_issue_decision",
    "as_of_issue_eligibility_state",
    "as_of_issue_qualification_receipt_sha256",
    "as_of_issue_revision_sequence",
    "as_of_issue_source_event_version_id",
    "as_of_issue_source_event_version_sha256",
}


def _checked_origin_row(value: object) -> dict[str, Any]:
    row = _exact_keys(
        value,
        {
            "census_screening_decision",
            "event_id",
            "latest_classification_receipt_sha256",
            "latest_version_qualification_receipt_sha256",
            "parent_event_cluster_id",
            "per_version_decision_counts",
            "per_version_receipt_count",
            "screened_event_entry_sha256",
            "screening_city_id",
            "screening_frozen_location_reference_id",
            "screening_location_unit_kind",
            "screening_network_or_map_version_sha256",
            "screening_record_sha256",
            "origin_status",
            "tau0_seconds",
            "tau0_sha256",
        }
        | _ORIGIN_FIELDS
        | _AS_OF_ISSUE_FIELDS,
        name="origin bridge event row",
    )
    for field in (
        "event_id",
        "parent_event_cluster_id",
        "screening_city_id",
    ):
        _identifier(row[field], name=field)
    for field in (
        "latest_classification_receipt_sha256",
        "latest_version_qualification_receipt_sha256",
        "screened_event_entry_sha256",
        "screening_network_or_map_version_sha256",
        "screening_record_sha256",
        "tau0_sha256",
    ):
        _sha256_hex(row[field], name=field)
    screening_location = row["screening_frozen_location_reference_id"]
    screening_unit = row["screening_location_unit_kind"]
    if (screening_location is None) != (screening_unit is None):
        raise OriginLandmarkBridgeError("screening location binding is incomplete")
    if screening_location is not None:
        _identifier(screening_location, name="screening frozen location id")
        FrozenLocationUnitKind(screening_unit)
    tau0_seconds = _exact_int(
        row["tau0_seconds"],
        name="row tau0 seconds",
        minimum=1,
        maximum=MAX_TAU0_SECONDS,
    )
    census_decision = EventScreeningDecision(row["census_screening_decision"])
    status = OriginStatus(row["origin_status"])
    # Census decision is retained only for denominator/replay audit and may be
    # based on revisions that became available after the candidate issue time.
    counts = _exact_keys(
        row["per_version_decision_counts"],
        {decision_value.value for decision_value in EventScreeningDecision},
        name="per-version decision counts",
    )
    if any(type(count) is not int or count < 0 for count in counts.values()):
        raise OriginLandmarkBridgeError("per-version decision counts must be nonnegative integers")
    receipt_count = _exact_int(
        row["per_version_receipt_count"],
        name="per-version receipt count",
        minimum=1,
        maximum=MAX_SOURCE_VERSIONS,
    )
    if sum(counts.values()) != receipt_count:
        raise OriginLandmarkBridgeError("per-version decision accounting identity failed")
    if counts[census_decision.value] < 1:
        raise OriginLandmarkBridgeError(
            "census decision is absent from the complete per-version decision accounting"
        )
    origin_values = tuple(row[field] for field in _ORIGIN_FIELDS)
    as_of_values = tuple(row[field] for field in _AS_OF_ISSUE_FIELDS)
    if any(value is None for value in as_of_values) and not all(
        value is None for value in as_of_values
    ):
        raise OriginLandmarkBridgeError("as-of-issue eligibility bundle is incomplete")
    if all(value is not None for value in as_of_values):
        as_of_decision = EventScreeningDecision(row["as_of_issue_decision"])
        as_of_eligibility = EligibilityState(row["as_of_issue_eligibility_state"])
        if as_of_eligibility is not _eligibility_state(as_of_decision):
            raise OriginLandmarkBridgeError("as-of-issue eligibility mapping drifted")
        if counts[as_of_decision.value] < 1:
            raise OriginLandmarkBridgeError(
                "as-of-issue decision is absent from per-version decision accounting"
            )
        _sha256_hex(
            row["as_of_issue_qualification_receipt_sha256"],
            name="as-of-issue receipt digest",
        )
        _sha256_hex(
            row["as_of_issue_source_event_version_sha256"],
            name="as-of-issue source-version digest",
        )
        _identifier(
            row["as_of_issue_source_event_version_id"],
            name="as-of-issue source-version id",
        )
        _exact_int(
            row["as_of_issue_revision_sequence"],
            name="as-of-issue revision sequence",
            maximum=2**31 - 1,
        )
        _parse_time(row["as_of_issue_available_at"], name="as-of-issue available_at")
    if status is OriginStatus.FOUND:
        if counts[EventScreeningDecision.ELIGIBLE.value] < 1:
            raise OriginLandmarkBridgeError("FOUND origin requires a qualifying version")
        if any(value is None for value in origin_values):
            raise OriginLandmarkBridgeError("FOUND origin bundle must be complete")
        if any(value is None for value in as_of_values):
            raise OriginLandmarkBridgeError(
                "FOUND origin requires a complete as-of-issue eligibility bundle"
            )
        first_receipt_sha256 = _sha256_hex(
            row["first_qualifying_receipt_sha256"],
            name="first_qualifying_receipt_sha256",
        )
        first_source_event_version_sha256 = _sha256_hex(
            row["first_qualifying_source_event_version_sha256"],
            name="first_qualifying_source_event_version_sha256",
        )
        _sha256_hex(
            row["origin_network_or_map_version_sha256"],
            name="origin_network_or_map_version_sha256",
        )
        first_source_event_version_id = _identifier(
            row["first_qualifying_source_event_version_id"],
            name="first_qualifying_source_event_version_id",
        )
        origin_city_id = _identifier(row["origin_city_id"], name="origin_city_id")
        _identifier(
            row["origin_frozen_location_reference_id"],
            name="origin_frozen_location_reference_id",
        )
        first_revision_sequence = _exact_int(
            row["first_qualifying_revision_sequence"],
            name="first qualifying revision sequence",
            maximum=2**31 - 1,
        )
        as_of_decision = EventScreeningDecision(row["as_of_issue_decision"])
        as_of_receipt_sha256 = _sha256_hex(
            row["as_of_issue_qualification_receipt_sha256"],
            name="as-of-issue receipt digest",
        )
        as_of_source_event_version_sha256 = _sha256_hex(
            row["as_of_issue_source_event_version_sha256"],
            name="as-of-issue source-version digest",
        )
        as_of_source_event_version_id = _identifier(
            row["as_of_issue_source_event_version_id"],
            name="as-of-issue source-version id",
        )
        as_of_revision_sequence = _exact_int(
            row["as_of_issue_revision_sequence"],
            name="as-of-issue revision sequence",
            maximum=2**31 - 1,
        )
        as_of_available_at = _parse_time(
            row["as_of_issue_available_at"], name="as-of-issue available_at"
        )
        if first_revision_sequence >= receipt_count:
            raise OriginLandmarkBridgeError(
                "first qualifying revision lies outside the complete revision history"
            )
        if first_revision_sequence > counts[EventScreeningDecision.INELIGIBLE.value]:
            raise OriginLandmarkBridgeError(
                "versions before the first qualifying revision are not all ineligible"
            )
        if not first_revision_sequence <= as_of_revision_sequence < receipt_count:
            raise OriginLandmarkBridgeError(
                "as-of-issue revision does not follow the first qualifying revision"
            )
        FrozenLocationUnitKind(row["origin_location_unit_kind"])
        t0 = _parse_time(row["t0_at"], name="t0")
        issue = _parse_time(row["issue_at"], name="issue_at")
        if issue != _candidate_issue_at(t0, tau0_seconds):
            raise OriginLandmarkBridgeError("issue_at is not t0 plus candidate tau0")
        if row["t0_clock_semantics"] != "FIRST_QUALIFYING_VERSION_AVAILABLE_AT":
            raise OriginLandmarkBridgeError(
                "t0 clock semantics drifted toward a non-availability clock"
            )
        if not t0 <= as_of_available_at <= issue:
            raise OriginLandmarkBridgeError(
                "as-of-issue availability is outside the t0-to-issue interval"
            )
        if origin_city_id != row["screening_city_id"]:
            raise OriginLandmarkBridgeError("origin and screening city bindings drifted")
        if as_of_revision_sequence == first_revision_sequence:
            if as_of_decision is not EventScreeningDecision.ELIGIBLE:
                raise OriginLandmarkBridgeError(
                    "first qualifying revision must be ELIGIBLE as of issue"
                )
            if (
                as_of_receipt_sha256 != first_receipt_sha256
                or as_of_source_event_version_id != first_source_event_version_id
                or as_of_source_event_version_sha256 != first_source_event_version_sha256
                or as_of_available_at != t0
            ):
                raise OriginLandmarkBridgeError(
                    "same first/as-of revision has inconsistent receipt, version, or clock"
                )
        elif as_of_available_at <= t0:
            raise OriginLandmarkBridgeError(
                "a later as-of-issue revision must have a later availability clock"
            )
        if as_of_revision_sequence == receipt_count - 1 and (
            as_of_receipt_sha256 != row["latest_version_qualification_receipt_sha256"]
            or as_of_decision is not census_decision
        ):
            raise OriginLandmarkBridgeError(
                "latest as-of-issue revision is inconsistent with the census audit receipt"
            )
    elif any(value is not None for value in origin_values):
        raise OriginLandmarkBridgeError(
            "non-FOUND event must not receive a fabricated origin bundle"
        )
    if status is not OriginStatus.FOUND and any(value is not None for value in as_of_values):
        raise OriginLandmarkBridgeError(
            "origin without a defensible first qualifying version cannot claim as-of-issue state"
        )
    if status is OriginStatus.NOT_REQUIRED and counts[EventScreeningDecision.ELIGIBLE.value] != 0:
        raise OriginLandmarkBridgeError("NOT_REQUIRED origin cannot hide a qualifying version")
    if status is OriginStatus.SCIENTIFIC_UNKNOWN_HOLD and (
        counts[EventScreeningDecision.ELIGIBLE.value] < 1
        or counts[EventScreeningDecision.UNKNOWN.value] < 1
    ):
        raise OriginLandmarkBridgeError(
            "scientific origin hold requires both UNKNOWN and qualifying versions"
        )
    return dict(row)


class FH1OriginEligibilityBridge(_FactoryArtifact):
    """Complete-denominator origin foundation; not a landmark-v0.1 adapter."""

    __slots__ = (
        "_bridge_sha256",
        "_canonical_bytes",
        "_census",
        "_classifier_policy",
        "_index",
        "_latest_classification_receipts",
        "_per_version_receipts",
        "_provenance",
        "_source",
        "_source_screened_roster_bridge",
        "_tau0_spec",
    )

    @property
    def bridge_sha256(self) -> str:
        _validated_origin_bridge_payload(self)
        return self._bridge_sha256

    @property
    def rows(self) -> tuple[MappingProxyType[str, Any], ...]:
        payload = _validated_origin_bridge_payload(self)
        return tuple(MappingProxyType(dict(row)) for row in payload["rows"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_origin_bridge_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    def canonical_json_bytes(self) -> bytes:
        _validated_origin_bridge_payload(self)
        return bytes(self._canonical_bytes)


def _validated_origin_bridge_payload(
    bridge: FH1OriginEligibilityBridge,
    *,
    replay_dependencies: bool = True,
) -> dict[str, Any]:
    payload = _strict_payload(
        bridge,
        exact_type=FH1OriginEligibilityBridge,
        provenance=_BRIDGE_PROVENANCE,
        digest_slot="_bridge_sha256",
        name="origin/eligibility bridge",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "census_sha256",
            "classifier_policy_sha256",
            "counts",
            "event_source_index_sha256",
            "landmark_v0_1_connected",
            "latest_classification_receipt_count",
            "logical_event_count",
            "per_version_receipt_count",
            "per_version_receipt_roster_sha256",
            "reason_codes",
            "rows",
            "schema_version",
            "source_registration_sha256",
            "source_screened_roster_bridge_sha256",
            "tau0_sha256",
        },
        name="origin/eligibility bridge",
    )
    if payload["schema_version"] != ORIGIN_LANDMARK_BRIDGE_SCHEMA_VERSION:
        raise OriginLandmarkBridgeError("unsupported origin bridge schema")
    for field in (
        "census_sha256",
        "classifier_policy_sha256",
        "event_source_index_sha256",
        "per_version_receipt_roster_sha256",
        "source_registration_sha256",
        "source_screened_roster_bridge_sha256",
        "tau0_sha256",
    ):
        _sha256_hex(payload[field], name=field)
    if (
        type(payload["landmark_v0_1_connected"]) is not bool
        or payload["landmark_v0_1_connected"] is not False
    ):
        raise OriginLandmarkBridgeError("foundation bridge must not claim landmark-v0.1 closure")
    values = payload["rows"]
    if type(values) is not list or not values or len(values) > MAX_LOGICAL_EVENTS:
        raise OriginLandmarkBridgeError("origin bridge rows must be non-empty and bounded")
    rows = [_checked_origin_row(row) for row in values]
    if rows != sorted(rows, key=lambda row: row["event_id"]):
        raise OriginLandmarkBridgeError("origin bridge rows are not canonical")
    if len({row["event_id"] for row in rows}) != len(rows):
        raise OriginLandmarkBridgeError("duplicate logical event in origin bridge")
    for field, label in (
        ("screened_event_entry_sha256", "screened-event entry"),
        ("screening_record_sha256", "screening record"),
        ("latest_classification_receipt_sha256", "latest classification receipt"),
    ):
        if len({row[field] for row in rows}) != len(rows):
            raise OriginLandmarkBridgeError(f"duplicate {label} in origin bridge")
    if any(row["tau0_sha256"] != payload["tau0_sha256"] for row in rows):
        raise OriginLandmarkBridgeError("event row tau0 binding drifted")
    if len({row["tau0_seconds"] for row in rows}) != 1:
        raise OriginLandmarkBridgeError("event rows do not share one candidate tau0")
    logical_count = _exact_int(
        payload["logical_event_count"],
        name="logical event count",
        minimum=1,
        maximum=MAX_LOGICAL_EVENTS,
    )
    if logical_count != len(rows):
        raise OriginLandmarkBridgeError("origin bridge logical-event count drifted")
    if (
        _exact_int(
            payload["latest_classification_receipt_count"],
            name="latest classification receipt count",
            minimum=1,
            maximum=MAX_LOGICAL_EVENTS,
        )
        != logical_count
    ):
        raise OriginLandmarkBridgeError("latest classification receipts do not cover denominator")
    per_version_count = _exact_int(
        payload["per_version_receipt_count"],
        name="per-version receipt count",
        minimum=1,
        maximum=MAX_SOURCE_VERSIONS,
    )
    if per_version_count != sum(row["per_version_receipt_count"] for row in rows):
        raise OriginLandmarkBridgeError("per-version receipt accounting identity failed")
    counts = _exact_keys(
        payload["counts"],
        {
            "as_of_issue_eligibility_state_counts",
            "census_screening_decision_counts",
            "origin_status_counts",
        },
        name="origin bridge counts",
    )
    expected_counts = {
        "as_of_issue_eligibility_state_counts": {
            **{
                state.value: sum(
                    row["as_of_issue_eligibility_state"] == state.value for row in rows
                )
                for state in EligibilityState
            },
            "NOT_EVALUATED": sum(row["as_of_issue_eligibility_state"] is None for row in rows),
        },
        "census_screening_decision_counts": {
            decision.value: sum(row["census_screening_decision"] == decision.value for row in rows)
            for decision in EventScreeningDecision
        },
        "origin_status_counts": {
            status.value: sum(row["origin_status"] == status.value for row in rows)
            for status in OriginStatus
        },
    }
    if counts != expected_counts:
        raise OriginLandmarkBridgeError("origin bridge counts drifted")
    _checked_reasons(payload["reason_codes"])
    _checked_authority(payload["authority"])
    if replay_dependencies:
        source = getattr(bridge, "_source", None)
        census = getattr(bridge, "_census", None)
        index = getattr(bridge, "_index", None)
        classifier_policy = getattr(bridge, "_classifier_policy", None)
        source_roster_bridge = getattr(bridge, "_source_screened_roster_bridge", None)
        latest_receipts = getattr(bridge, "_latest_classification_receipts", None)
        per_version_receipts = getattr(bridge, "_per_version_receipts", None)
        tau0_spec = getattr(bridge, "_tau0_spec", None)
        if type(source) is not EventSourceRegistration:
            raise OriginLandmarkBridgeError("origin bridge lacks its factory-bound source")
        if type(census) is not EventCensusSpec:
            raise OriginLandmarkBridgeError("origin bridge lacks its factory-bound census")
        if type(index) is not EventSourceIndex:
            raise OriginLandmarkBridgeError("origin bridge lacks its factory-bound source index")
        if type(classifier_policy) is not EventClassifierPolicy:
            raise OriginLandmarkBridgeError("origin bridge lacks its factory-bound classifier")
        if type(source_roster_bridge) is not FH1SourceScreenedRosterBridge:
            raise OriginLandmarkBridgeError("origin bridge lacks its factory-bound screened roster")
        if type(latest_receipts) is not tuple or type(per_version_receipts) is not tuple:
            raise OriginLandmarkBridgeError("origin bridge lacks its factory-bound receipt rosters")
        if type(tau0_spec) is not CandidateTau0Spec:
            raise OriginLandmarkBridgeError("origin bridge lacks its factory-bound tau0")
        regenerated = build_fh1_origin_eligibility_bridge(
            source,
            census,
            index,
            classifier_policy,
            source_roster_bridge,
            latest_receipts,
            per_version_receipts,
            tau0_spec,
        )
        if bridge._canonical_bytes != regenerated._canonical_bytes:
            raise OriginLandmarkBridgeError(
                "origin bridge differs from its factory-bound dependency replay"
            )
        if bridge._bridge_sha256 != regenerated._bridge_sha256:
            raise OriginLandmarkBridgeError(
                "origin bridge digest differs from its factory-bound dependency replay"
            )
    return payload


def _require_latest_receipt_replay(
    *,
    upstream: dict[str, Any],
    version_receipt: dict[str, Any],
) -> None:
    version_sha = version_receipt["source_event_version_sha256"]
    exact_top = {
        "source_registration_sha256": version_receipt["source_registration_sha256"],
        "census_sha256": version_receipt["census_sha256"],
        "event_source_index_sha256": version_receipt["event_source_index_sha256"],
        "policy_sha256": version_receipt["policy_sha256"],
        "logical_event_id": version_receipt["logical_event_id"],
        "city_id": version_receipt["city_id"],
        "network_or_map_version_sha256": version_receipt["network_or_map_version_sha256"],
        "selected_source_event_version_sha256": version_sha,
        "evidence_cutoff_at": version_receipt["evidence_cutoff_at"],
        "decision": version_receipt["decision"],
        "frozen_location_reference_id": version_receipt["frozen_location_reference_id"],
        "location_unit_kind": version_receipt["location_unit_kind"],
    }
    if any(upstream[field] != expected for field, expected in exact_top.items()):
        raise OriginLandmarkBridgeError(
            "latest per-version receipt does not replay latest classification fields"
        )
    location = version_receipt["frozen_location_reference_id"]
    expected_location_version = None if location is None else version_sha
    expected_location_available = None if location is None else version_receipt["available_at"]
    if (
        upstream["location_evidence_source_event_version_sha256"] != expected_location_version
        or upstream["location_evidence_available_at"] != expected_location_available
    ):
        raise OriginLandmarkBridgeError("latest location-evidence replay drifted")
    upstream_rows = upstream["criteria"]
    version_rows = version_receipt["criteria"]
    if len(upstream_rows) != len(version_rows):
        raise OriginLandmarkBridgeError("latest criterion row count drifted")
    exact_fields = (
        "criterion_id",
        "evidence_extract_byte_count",
        "evidence_extract_sha256",
        "evidence_kind",
        "reason",
        "state",
    )
    for upstream_row, version_row in zip(upstream_rows, version_rows, strict=True):
        if any(upstream_row[field] != version_row[field] for field in exact_fields):
            raise OriginLandmarkBridgeError(
                "latest per-version criterion does not replay classification receipt"
            )
        expected_evidence_version = (
            None if version_row["evidence_extract_sha256"] is None else version_sha
        )
        if upstream_row["source_event_version_sha256"] != expected_evidence_version:
            raise OriginLandmarkBridgeError("latest criterion source-version binding drifted")


def _per_version_receipt_roster_sha256(
    receipts: tuple[PerVersionQualificationReceipt, ...],
    payloads: list[dict[str, Any]],
) -> str:
    if len(receipts) != len(payloads):
        raise OriginLandmarkBridgeError("per-version receipt roster inputs disagree")
    rows = sorted(
        (
            {
                "logical_event_id": payload["logical_event_id"],
                "receipt_sha256": _sha256_hex(
                    receipt._receipt_sha256,
                    name="per-version receipt roster digest",
                ),
                "revision_sequence": payload["revision_sequence"],
                "source_event_version_sha256": payload["source_event_version_sha256"],
            }
            for receipt, payload in zip(receipts, payloads, strict=True)
        ),
        key=lambda row: (
            row["logical_event_id"],
            row["revision_sequence"],
            row["source_event_version_sha256"],
        ),
    )
    digest = hashlib.sha256()
    digest.update(b"FH1-PER-VERSION-QUALIFICATION-RECEIPT-ROSTER-v0.1\0")
    for row in rows:
        raw = _canonical_bytes(row)
        digest.update(len(raw).to_bytes(8, byteorder="big", signed=False))
        digest.update(raw)
    return digest.hexdigest()


def build_fh1_origin_eligibility_bridge(
    source: EventSourceRegistration,
    census: EventCensusSpec,
    index: EventSourceIndex,
    classifier_policy: EventClassifierPolicy,
    source_screened_roster_bridge: FH1SourceScreenedRosterBridge,
    latest_classification_receipts: tuple[EventClassificationReceipt, ...],
    per_version_receipts: tuple[PerVersionQualificationReceipt, ...],
    tau0_spec: CandidateTau0Spec,
) -> FH1OriginEligibilityBridge:
    """Build a complete-denominator foundation without issuing landmark-v0.1 artifacts."""

    _, census_payload, index_payload, _ = _validated_ascertainment_chain(
        source, census, index, classifier_policy
    )
    if type(source_screened_roster_bridge) is not FH1SourceScreenedRosterBridge:
        raise TypeError("source_screened_roster_bridge must be an FH1SourceScreenedRosterBridge")
    if type(tau0_spec) is not CandidateTau0Spec:
        raise TypeError("tau0_spec must have exact type CandidateTau0Spec")
    tau0_payload = _validated_tau0_payload(tau0_spec)
    source_bridge_payload = _wire(
        source_screened_roster_bridge, name="source-screened-roster bridge"
    )
    expected_bridge_bindings = {
        "source_registration_sha256": source.registration_sha256,
        "census_sha256": census.census_sha256,
        "event_source_index_sha256": index.index_sha256,
        "policy_sha256": classifier_policy.policy_sha256,
        "evidence_cutoff_at": census_payload["evidence_cutoff_at"],
    }
    if any(
        source_bridge_payload[field] != expected
        for field, expected in expected_bridge_bindings.items()
    ):
        raise OriginLandmarkBridgeError("source-screened-roster bridge binding drifted")
    logical_count = index_payload["logical_event_count"]
    version_count = index_payload["source_version_count"]
    if type(latest_classification_receipts) is not tuple:
        raise TypeError("latest_classification_receipts must be an immutable tuple")
    if type(per_version_receipts) is not tuple:
        raise TypeError("per_version_receipts must be an immutable tuple")
    # Length/type rejection precedes dictionaries, sets, grouping, and canonicalization.
    if len(latest_classification_receipts) != logical_count:
        raise OriginLandmarkBridgeError(
            "latest classification receipts must exactly cover logical events"
        )
    if len(per_version_receipts) != version_count:
        raise OriginLandmarkBridgeError(
            "per-version receipts must exactly cover the complete revision history"
        )
    if logical_count > MAX_LOGICAL_EVENTS or version_count > MAX_SOURCE_VERSIONS:
        raise OriginLandmarkBridgeError("source denominator exceeds bridge caps")
    if any(
        type(receipt) is not EventClassificationReceipt
        for receipt in latest_classification_receipts
    ):
        raise TypeError("latest receipt tuple contains an invalid artifact type")
    if any(type(receipt) is not PerVersionQualificationReceipt for receipt in per_version_receipts):
        raise TypeError("per-version receipt tuple contains an invalid artifact type")

    latest_payloads = [
        _wire(receipt, name="latest classification receipt")
        for receipt in latest_classification_receipts
    ]
    version_payloads = [
        _validated_version_receipt_payload(receipt) for receipt in per_version_receipts
    ]
    if len({row["logical_event_id"] for row in latest_payloads}) != logical_count:
        raise OriginLandmarkBridgeError("duplicate latest receipt for logical event")
    if len({row["source_event_version_sha256"] for row in version_payloads}) != version_count:
        raise OriginLandmarkBridgeError("duplicate per-version qualification receipt")
    indexed_ids = {row["logical_event_id"] for row in index_payload["selected_versions"]}
    if {row["logical_event_id"] for row in latest_payloads} != indexed_ids:
        raise OriginLandmarkBridgeError("latest receipts do not exactly cover source index")
    indexed_versions = {row["version_entry_sha256"]: row for row in index_payload["versions"]}
    if {row["source_event_version_sha256"] for row in version_payloads} != set(indexed_versions):
        raise OriginLandmarkBridgeError("per-version receipts do not exactly cover source index")

    latest_artifact_by_id = {
        receipt.logical_event_id: receipt for receipt in latest_classification_receipts
    }
    latest_by_id = {row["logical_event_id"]: row for row in latest_payloads}
    selected_by_id = {row["logical_event_id"]: row for row in index_payload["selected_versions"]}
    source_bridge_rows = {row["logical_event_id"]: row for row in source_bridge_payload["rows"]}
    if set(source_bridge_rows) != indexed_ids:
        raise OriginLandmarkBridgeError("source screening bridge denominator drifted")
    screened_events = {
        event.event_id: event
        for event in source_screened_roster_bridge.screened_event_manifest.events
    }
    if set(screened_events) != indexed_ids:
        raise OriginLandmarkBridgeError("screened-event manifest denominator drifted")
    versions_by_event: dict[str, list[dict[str, Any]]] = {}
    receipt_artifact_by_version_sha = {
        receipt.source_event_version_sha256: receipt for receipt in per_version_receipts
    }
    for receipt_payload in version_payloads:
        versions_by_event.setdefault(receipt_payload["logical_event_id"], []).append(
            receipt_payload
        )
    for rows in versions_by_event.values():
        rows.sort(key=lambda row: (row["revision_sequence"], row["available_at"]))

    event_rows: list[dict[str, Any]] = []
    cutoff = _parse_time(census_payload["evidence_cutoff_at"], name="evidence cutoff")
    for event_id in sorted(indexed_ids):
        latest = latest_by_id[event_id]
        latest_artifact = latest_artifact_by_id[event_id]
        selected = selected_by_id[event_id]
        selected_sha = selected["selected_version_entry_sha256"]
        source_row = source_bridge_rows[event_id]
        if (
            latest_artifact.receipt_sha256 != source_row["classification_receipt_sha256"]
            or latest["decision"] != source_row["classification_decision"]
        ):
            raise OriginLandmarkBridgeError("latest receipt does not replay source bridge")
        chain = versions_by_event.get(event_id)
        if chain is None:
            raise OriginLandmarkBridgeError("logical event lacks per-version receipts")
        indexed_chain = [
            row for row in index_payload["versions"] if row["logical_event_id"] == event_id
        ]
        if len(chain) != len(indexed_chain):
            raise OriginLandmarkBridgeError("logical-event revision denominator drifted")
        for receipt_row, index_row in zip(chain, indexed_chain, strict=True):
            expected = {
                "source_registration_sha256": source.registration_sha256,
                "census_sha256": census.census_sha256,
                "event_source_index_sha256": index.index_sha256,
                "policy_sha256": classifier_policy.policy_sha256,
                "logical_event_id": event_id,
                "source_event_version_sha256": index_row["version_entry_sha256"],
                "source_event_version_id": index_row["source_event_version_id"],
                "revision_sequence": index_row["revision_sequence"],
                "available_at": index_row["available_at"],
                "evidence_cutoff_at": census_payload["evidence_cutoff_at"],
            }
            if any(receipt_row[field] != value for field, value in expected.items()):
                raise OriginLandmarkBridgeError("per-version source binding drifted")
        latest_version = next(
            row for row in chain if row["source_event_version_sha256"] == selected_sha
        )
        _require_latest_receipt_replay(upstream=latest, version_receipt=latest_version)
        if latest_version is not chain[-1]:
            raise OriginLandmarkBridgeError("selected latest receipt is not final revision")

        if any(row["city_id"] != latest["city_id"] for row in chain):
            raise OriginLandmarkBridgeError("frozen city changes across event revisions")
        census_decision = EventScreeningDecision(latest["decision"])
        qualifying = [
            row for row in chain if row["decision"] == EventScreeningDecision.ELIGIBLE.value
        ]
        as_of_bundle = {field: None for field in _AS_OF_ISSUE_FIELDS}
        if qualifying:
            first = qualifying[0]
            first_index = chain.index(first)
            if any(
                row["decision"] == EventScreeningDecision.UNKNOWN.value
                for row in chain[:first_index]
            ):
                event_origin_status = OriginStatus.SCIENTIFIC_UNKNOWN_HOLD
                origin_bundle = {field: None for field in _ORIGIN_FIELDS}
            else:
                t0 = _parse_time(first["available_at"], name="first qualifying available_at")
                issue_at = _candidate_issue_at(t0, tau0_payload["tau0_seconds"])
                if issue_at > cutoff:
                    raise OriginLandmarkBridgeError(
                        "candidate issue_at follows the frozen evidence cutoff"
                    )
                first_artifact = receipt_artifact_by_version_sha.get(
                    first["source_event_version_sha256"]
                )
                if first_artifact is None:
                    raise OriginLandmarkBridgeError("first qualifying receipt artifact is absent")
                as_of_issue = [
                    row
                    for row in chain
                    if _parse_time(row["available_at"], name="version available_at") <= issue_at
                ][-1]
                as_of_artifact = receipt_artifact_by_version_sha.get(
                    as_of_issue["source_event_version_sha256"]
                )
                if as_of_artifact is None:
                    raise OriginLandmarkBridgeError("as-of-issue receipt artifact is absent")
                as_of_decision = EventScreeningDecision(as_of_issue["decision"])
                event_origin_status = OriginStatus.FOUND
                as_of_bundle = {
                    "as_of_issue_available_at": as_of_issue["available_at"],
                    "as_of_issue_decision": as_of_decision.value,
                    "as_of_issue_eligibility_state": _eligibility_state(as_of_decision).value,
                    "as_of_issue_qualification_receipt_sha256": as_of_artifact.receipt_sha256,
                    "as_of_issue_revision_sequence": as_of_issue["revision_sequence"],
                    "as_of_issue_source_event_version_id": as_of_issue["source_event_version_id"],
                    "as_of_issue_source_event_version_sha256": as_of_issue[
                        "source_event_version_sha256"
                    ],
                }
                origin_bundle = {
                    "first_qualifying_receipt_sha256": first_artifact.receipt_sha256,
                    "first_qualifying_revision_sequence": first["revision_sequence"],
                    "first_qualifying_source_event_version_id": first["source_event_version_id"],
                    "first_qualifying_source_event_version_sha256": first[
                        "source_event_version_sha256"
                    ],
                    "issue_at": _time_text(issue_at),
                    "origin_city_id": first["city_id"],
                    "origin_frozen_location_reference_id": first["frozen_location_reference_id"],
                    "origin_location_unit_kind": first["location_unit_kind"],
                    "origin_network_or_map_version_sha256": first["network_or_map_version_sha256"],
                    "t0_at": first["available_at"],
                    "t0_clock_semantics": "FIRST_QUALIFYING_VERSION_AVAILABLE_AT",
                }
        else:
            event_origin_status = OriginStatus.NOT_REQUIRED
            origin_bundle = {field: None for field in _ORIGIN_FIELDS}
        per_decision_counts = {
            value.value: sum(row["decision"] == value.value for row in chain)
            for value in EventScreeningDecision
        }
        screened = screened_events[event_id]
        row = {
            "census_screening_decision": census_decision.value,
            "event_id": event_id,
            "latest_classification_receipt_sha256": latest_artifact.receipt_sha256,
            "latest_version_qualification_receipt_sha256": (
                receipt_artifact_by_version_sha[selected_sha].receipt_sha256
            ),
            "origin_status": event_origin_status.value,
            "parent_event_cluster_id": screened.parent_event_cluster_id,
            "per_version_decision_counts": per_decision_counts,
            "per_version_receipt_count": len(chain),
            "screened_event_entry_sha256": screened.entry_sha256,
            "screening_city_id": latest["city_id"],
            "screening_frozen_location_reference_id": latest["frozen_location_reference_id"],
            "screening_location_unit_kind": latest["location_unit_kind"],
            "screening_network_or_map_version_sha256": latest["network_or_map_version_sha256"],
            "screening_record_sha256": source_row["screening_record_sha256"],
            "tau0_seconds": tau0_payload["tau0_seconds"],
            "tau0_sha256": tau0_spec.tau0_sha256,
            **as_of_bundle,
            **origin_bundle,
        }
        _checked_origin_row(row)
        event_rows.append(row)

    counts = {
        "as_of_issue_eligibility_state_counts": {
            **{
                state.value: sum(
                    row["as_of_issue_eligibility_state"] == state.value for row in event_rows
                )
                for state in EligibilityState
            },
            "NOT_EVALUATED": sum(
                row["as_of_issue_eligibility_state"] is None for row in event_rows
            ),
        },
        "census_screening_decision_counts": {
            decision.value: sum(
                row["census_screening_decision"] == decision.value for row in event_rows
            )
            for decision in EventScreeningDecision
        },
        "origin_status_counts": {
            status.value: sum(row["origin_status"] == status.value for row in event_rows)
            for status in OriginStatus
        },
    }
    payload = {
        "authority": dict(_AUTHORITY),
        "census_sha256": census.census_sha256,
        "classifier_policy_sha256": classifier_policy.policy_sha256,
        "counts": counts,
        "event_source_index_sha256": index.index_sha256,
        "landmark_v0_1_connected": False,
        "latest_classification_receipt_count": len(latest_classification_receipts),
        "logical_event_count": len(event_rows),
        "per_version_receipt_count": len(per_version_receipts),
        "per_version_receipt_roster_sha256": _per_version_receipt_roster_sha256(
            per_version_receipts,
            version_payloads,
        ),
        "reason_codes": list(_PERSISTENT_REASONS),
        "rows": event_rows,
        "schema_version": ORIGIN_LANDMARK_BRIDGE_SCHEMA_VERSION,
        "source_registration_sha256": source.registration_sha256,
        "source_screened_roster_bridge_sha256": source_screened_roster_bridge.bridge_sha256,
        "tau0_sha256": tau0_spec.tau0_sha256,
    }
    bridge = _seal(
        FH1OriginEligibilityBridge,
        payload,
        digest_slot="_bridge_sha256",
        provenance=_BRIDGE_PROVENANCE,
        attachments={
            "_census": census,
            "_classifier_policy": classifier_policy,
            "_index": index,
            "_latest_classification_receipts": latest_classification_receipts,
            "_per_version_receipts": per_version_receipts,
            "_source": source,
            "_source_screened_roster_bridge": source_screened_roster_bridge,
            "_tau0_spec": tau0_spec,
        },
    )
    _validated_origin_bridge_payload(bridge, replay_dependencies=False)
    return bridge


def validate_fh1_origin_eligibility_bridge(
    bridge: FH1OriginEligibilityBridge,
    *,
    source: EventSourceRegistration,
    census: EventCensusSpec,
    index: EventSourceIndex,
    classifier_policy: EventClassifierPolicy,
    source_screened_roster_bridge: FH1SourceScreenedRosterBridge,
    latest_classification_receipts: tuple[EventClassificationReceipt, ...],
    per_version_receipts: tuple[PerVersionQualificationReceipt, ...],
    tau0_spec: CandidateTau0Spec,
) -> bool:
    _validated_origin_bridge_payload(bridge)
    regenerated = build_fh1_origin_eligibility_bridge(
        source,
        census,
        index,
        classifier_policy,
        source_screened_roster_bridge,
        latest_classification_receipts,
        per_version_receipts,
        tau0_spec,
    )
    if bridge._canonical_bytes != regenerated._canonical_bytes:
        raise OriginLandmarkBridgeError("origin bridge differs from deterministic replay")
    if bridge._bridge_sha256 != regenerated._bridge_sha256:
        raise OriginLandmarkBridgeError("origin bridge digest differs from deterministic replay")
    return True


__all__ = [
    "CandidateTau0Spec",
    "FH1OriginEligibilityBridge",
    "OriginLandmarkBridgeError",
    "OriginStatus",
    "PerVersionQualificationReceipt",
    "VersionCriterionAssessment",
    "VersionCriterionInput",
    "build_candidate_tau0_spec",
    "build_fh1_origin_eligibility_bridge",
    "canonical_directed_location_evidence_bytes",
    "issue_per_version_qualification_receipt",
    "validate_fh1_origin_eligibility_bridge",
]
