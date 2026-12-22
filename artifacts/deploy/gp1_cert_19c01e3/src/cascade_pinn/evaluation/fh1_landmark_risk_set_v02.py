"""Fail-closed successor for the F-H1 issue-time landmark risk set.

Version 0.1 remains unchanged and available to existing callers.  This module
adds the missing prospective lineage: screening eligibility is replayed from
the origin bridge at the candidate issue time, and an issue-time snapshot is
accepted only when a selection receipt has mechanically selected the latest
available version of every caller-declared logical observation.

The artifacts in this module are candidate, unfrozen, and non-authorizing.
They do not turn technical missingness into a scientific ``UNKNOWN`` state.
They also never use the census-cutoff latest classification as a substitute
for an as-of-issue classification.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

from .fh1_event_ascertainment import (
    EventScreeningDecision,
    EventSourceIndex,
    FrozenLocationUnitKind,
)
from .fh1_landmark_risk_set import (
    AssessmentStage,
    AssessmentStatus,
    EligibilityState,
    ImmutableIssueTimeRecord,
    IssueTimeCascadeAssessment,
    IssueTimeCascadeState,
    IssueTimeSnapshot,
    LandmarkCandidatePolicy,
    ProspectiveRulesAssessment,
    ProspectiveRulesState,
    ScreenedEvent,
    ScreenedEventManifest,
    TechnicalAssessmentFailure,
    TechnicalFailureKind,
    build_issue_time_snapshot,
)
from .fh1_origin_landmark_bridge import FH1OriginEligibilityBridge, OriginStatus

SCREENING_ELIGIBILITY_SCHEMA_VERSION: Final = "FH1-SCREENING-ELIGIBILITY-ASSESSMENT-v0.2"
SNAPSHOT_SELECTION_SCHEMA_VERSION: Final = "FH1-ISSUE-TIME-SNAPSHOT-SELECTION-v0.2"
LANDMARK_RECORD_SCHEMA_VERSION: Final = "FH1-LANDMARK-RISK-SET-RECORD-v0.2"
LANDMARK_MANIFEST_SCHEMA_VERSION: Final = "FH1-LANDMARK-RISK-SET-MANIFEST-v0.2"

CANDIDATE_STATUS: Final = "DRAFT_CANDIDATE_NOT_FROZEN_OR_AUTHORIZED"
MAX_SCREENED_EVENTS: Final = 1_000_000
MAX_UNIVERSE_RECORDS: Final = 100_000
MAX_REASON_CODES: Final = 512
MAX_CANONICAL_BYTES: Final = 128 * 1024 * 1024

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")

_PERSISTENT_REASONS: Final = (
    "AS_OF_ISSUE_ELIGIBILITY_NOT_INDEPENDENTLY_VERIFIED",
    "CANDIDATE_SUCCESSOR_NOT_FROZEN",
    "CANDIDATE_TAU0_NOT_FROZEN",
    "CONFIRMATORY_AND_RESEARCH_USE_NOT_AUTHORIZED",
    "EVENT_SOURCE_IMPORT_NOT_AUTHORIZED",
    "EXTERNAL_EVIDENCE_AND_ADJUDICATION_NOT_VERIFIED",
    "ISSUE_TIME_CLASSIFIER_NOT_FROZEN",
    "OBSERVATION_UNIVERSE_COMPLETENESS_NOT_EXTERNALLY_VERIFIED",
    "ORIGIN_BRIDGE_NOT_INDEPENDENTLY_VERIFIED",
    "OUTCOME_BLINDING_NOT_VERIFIED",
    "PER_VERSION_QUALIFICATION_NOT_INDEPENDENTLY_ADJUDICATED",
    "RISK_SET_NOT_FROZEN",
    "SCIENTIFIC_CLAIM_NOT_ESTABLISHED",
    "SNAPSHOT_SELECTION_NOT_INDEPENDENTLY_VERIFIED",
    "SOURCE_CENSUS_COMPLETENESS_NOT_INDEPENDENTLY_VERIFIED",
    "SOURCE_LICENSE_ACCESS_AND_SENSITIVITY_NOT_CLEARED",
)

_AUTHORITY: Final = MappingProxyType(
    {
        "as_of_issue_eligibility_verified": False,
        "candidate_tau0_frozen": False,
        "confirmatory_use_authorized": False,
        "event_source_import_authorized": False,
        "external_evidence_verified": False,
        "issue_time_classifier_frozen": False,
        "observation_universe_completeness_verified": False,
        "origin_bridge_verified": False,
        "outcome_blinding_verified": False,
        "per_version_qualification_verified": False,
        "research_use_authorized": False,
        "risk_set_frozen": False,
        "scientific_claim_established": False,
        "snapshot_selection_verified": False,
        "source_census_completeness_verified": False,
        "source_license_access_and_sensitivity_cleared": False,
    }
)

_ELIGIBILITY_PROVENANCE = object()
_SNAPSHOT_SELECTION_PROVENANCE = object()
_LANDMARK_RECORD_PROVENANCE = object()
_LANDMARK_MANIFEST_PROVENANCE = object()


class LandmarkRiskSetV02Error(ValueError):
    """Raised when v0.2 prospective lineage cannot be replayed exactly."""


class _ExplicitState(StrEnum):
    def __bool__(self) -> bool:
        raise TypeError(f"{type(self).__name__} has no implicit truth value")


class LandmarkDispositionV02(_ExplicitState):
    """Exact mutually exclusive event flow for the v0.2 successor."""

    ADMITTED = "ADMITTED"
    EXCLUDED_PREVALENT_CASCADE = "EXCLUDED_PREVALENT_CASCADE"
    LANDMARK_STATE_UNKNOWN_HOLD = "LANDMARK_STATE_UNKNOWN_HOLD"
    ORIGIN_UNKNOWN_HOLD = "ORIGIN_UNKNOWN_HOLD"
    OTHER_PROSPECTIVE_RULE_FAILED = "OTHER_PROSPECTIVE_RULE_FAILED"
    OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD = "OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD"
    SCREENED_ELIGIBILITY_UNKNOWN = "SCREENED_ELIGIBILITY_UNKNOWN"
    SCREENED_INELIGIBLE = "SCREENED_INELIGIBLE"
    TECHNICAL_HOLD = "TECHNICAL_HOLD"


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise LandmarkRiskSetV02Error(f"{name} is not a safe identifier")
    return value


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise LandmarkRiskSetV02Error(f"{name} must be a lowercase SHA-256 digest")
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
        raise LandmarkRiskSetV02Error(f"{name} is outside its allowed bounds")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact boolean")
    return value


def _aware_utc(value: object, *, name: str) -> datetime:
    if type(value) is not datetime:
        raise TypeError(f"{name} must be an exact datetime")
    if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
        raise LandmarkRiskSetV02Error(f"{name} must be timezone-aware UTC")
    return value.astimezone(UTC)


def _time_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object, *, name: str) -> datetime:
    if type(value) is not str or not value.endswith("Z"):
        raise LandmarkRiskSetV02Error(f"{name} is not a canonical UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise LandmarkRiskSetV02Error(f"{name} is not a canonical UTC timestamp") from exc
    parsed = _aware_utc(parsed, name=name)
    if _time_text(parsed) != value:
        raise LandmarkRiskSetV02Error(f"{name} is not a canonical UTC timestamp")
    return parsed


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
        raise LandmarkRiskSetV02Error("canonical artifact exceeds the byte cap")
    return raw


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _exact_keys(value: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        raise LandmarkRiskSetV02Error(f"{name} has an unexpected schema")
    return value


def _require_keys(value: object, required: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or not required.issubset(value):
        raise LandmarkRiskSetV02Error(f"{name} omits required fields")
    return value


def _wire(artifact: object, *, name: str) -> tuple[dict[str, Any], bytes]:
    method = getattr(artifact, "canonical_json_bytes", None)
    if not callable(method):
        raise TypeError(f"{name} does not expose canonical_json_bytes")
    raw = method()
    if type(raw) is not bytes or not raw or len(raw) > MAX_CANONICAL_BYTES:
        raise LandmarkRiskSetV02Error(f"{name} canonical bytes are invalid or oversized")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LandmarkRiskSetV02Error(f"{name} canonical bytes are invalid") from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw:
        raise LandmarkRiskSetV02Error(f"{name} bytes are not a canonical JSON object")
    return payload, raw


def _checked_authority(value: object) -> dict[str, Any]:
    authority = _exact_keys(value, set(_AUTHORITY), name="v0.2 authority flags")
    if any(type(item) is not bool for item in authority.values()):
        raise LandmarkRiskSetV02Error("authority flags must be exact booleans")
    if authority != dict(_AUTHORITY):
        raise LandmarkRiskSetV02Error("all v0.2 authority flags must remain false")
    return authority


def _reason_codes(
    values: object,
    *,
    name: str,
    persistent_only: bool = False,
) -> tuple[str, ...]:
    if type(values) is not list or len(values) > MAX_REASON_CODES + len(_PERSISTENT_REASONS):
        raise LandmarkRiskSetV02Error(f"{name} must be a bounded canonical array")
    checked = tuple(_identifier(value, name=f"{name} item") for value in values)
    if checked != tuple(sorted(set(checked))):
        raise LandmarkRiskSetV02Error(f"{name} must be sorted and unique")
    if persistent_only:
        if checked != _PERSISTENT_REASONS:
            raise LandmarkRiskSetV02Error(f"{name} persistent limitations drifted")
    elif not set(_PERSISTENT_REASONS).issubset(checked):
        raise LandmarkRiskSetV02Error(f"{name} omits persistent limitations")
    return checked


def _checked_candidate_fields(payload: dict[str, Any], *, name: str) -> None:
    if payload["status"] != CANDIDATE_STATUS:
        raise LandmarkRiskSetV02Error(f"{name} must remain a draft candidate")
    if _exact_bool(payload["candidate"], name=f"{name} candidate") is not True:
        raise LandmarkRiskSetV02Error(f"{name} must remain candidate")
    if _exact_bool(payload["frozen"], name=f"{name} frozen") is not False:
        raise LandmarkRiskSetV02Error(f"{name} must remain unfrozen")
    _checked_authority(payload["authority"])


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
        raise LandmarkRiskSetV02Error(f"{name} was not factory-issued")
    raw = getattr(artifact, "_canonical_bytes", None)
    digest = getattr(artifact, digest_slot, None)
    if type(raw) is not bytes or type(digest) is not str:
        raise LandmarkRiskSetV02Error(f"{name} sealed fields are incomplete")
    if not raw or len(raw) > MAX_CANONICAL_BYTES:
        raise LandmarkRiskSetV02Error(f"{name} canonical bytes are invalid or oversized")
    if _sha256(raw) != _sha256_hex(digest, name=f"{name} digest"):
        raise LandmarkRiskSetV02Error(f"{name} digest does not bind canonical bytes")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LandmarkRiskSetV02Error(f"{name} canonical bytes are invalid") from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw:
        raise LandmarkRiskSetV02Error(f"{name} bytes are not canonical JSON")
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


_ORIGIN_FIELDS: Final = (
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
)

_AS_OF_ISSUE_FIELDS: Final = (
    "as_of_issue_available_at",
    "as_of_issue_decision",
    "as_of_issue_eligibility_state",
    "as_of_issue_qualification_receipt_sha256",
    "as_of_issue_revision_sequence",
    "as_of_issue_source_event_version_id",
    "as_of_issue_source_event_version_sha256",
)


def _decision_to_eligibility(value: object, *, name: str) -> EligibilityState:
    try:
        decision = EventScreeningDecision(value)
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error(f"{name} is invalid") from exc
    return {
        EventScreeningDecision.ELIGIBLE: EligibilityState.ELIGIBLE,
        EventScreeningDecision.INELIGIBLE: EligibilityState.INELIGIBLE,
        EventScreeningDecision.UNKNOWN: EligibilityState.UNKNOWN,
    }[decision]


def _origin_bridge_payload(
    bridge: FH1OriginEligibilityBridge,
) -> tuple[dict[str, Any], str]:
    if type(bridge) is not FH1OriginEligibilityBridge:
        raise TypeError("origin_bridge must have exact type FH1OriginEligibilityBridge")
    payload, raw = _wire(bridge, name="F-H1 origin/eligibility bridge")
    digest = _sha256(raw)
    if bridge.bridge_sha256 != digest:
        raise LandmarkRiskSetV02Error("origin bridge digest does not bind its canonical bytes")
    _require_keys(
        payload,
        {"event_source_index_sha256", "rows", "schema_version"},
        name="origin bridge",
    )
    _sha256_hex(payload["event_source_index_sha256"], name="bridge source-index digest")
    if type(payload["rows"]) is not list or not payload["rows"]:
        raise LandmarkRiskSetV02Error("origin bridge row roster is empty or invalid")
    return payload, digest


def _bridge_row(bridge: FH1OriginEligibilityBridge, *, event_id: str) -> dict[str, Any]:
    payload, _ = _origin_bridge_payload(bridge)
    event_id = _identifier(event_id, name="bridge event id")
    matches = [row for row in payload["rows"] if row.get("event_id") == event_id]
    if len(matches) != 1:
        raise LandmarkRiskSetV02Error("origin bridge must contain exactly one requested event row")
    return _normalized_origin_row(matches[0])


def _normalized_origin_row(value: object) -> dict[str, Any]:
    required = {
        "as_of_issue_available_at",
        "as_of_issue_decision",
        "as_of_issue_eligibility_state",
        "as_of_issue_qualification_receipt_sha256",
        "as_of_issue_revision_sequence",
        "as_of_issue_source_event_version_id",
        "as_of_issue_source_event_version_sha256",
        "census_screening_decision",
        "event_id",
        "origin_status",
        "parent_event_cluster_id",
        "screened_event_entry_sha256",
        "screening_record_sha256",
    } | set(_ORIGIN_FIELDS)
    row = _require_keys(value, required, name="origin bridge event row")
    _identifier(row["event_id"], name="origin row event id")
    _identifier(row["parent_event_cluster_id"], name="origin row parent cluster id")
    _sha256_hex(row["screened_event_entry_sha256"], name="screened-event entry digest")
    _sha256_hex(row["screening_record_sha256"], name="screening-record digest")
    try:
        status = OriginStatus(row["origin_status"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error("origin row status is invalid") from exc
    census_state = _decision_to_eligibility(
        row["census_screening_decision"], name="census screening decision"
    )
    origin_values = tuple(row[field] for field in _ORIGIN_FIELDS)
    as_of_values = tuple(row[field] for field in _AS_OF_ISSUE_FIELDS)
    if status is OriginStatus.FOUND:
        if any(value is None for value in (*origin_values, *as_of_values)):
            raise LandmarkRiskSetV02Error("FOUND row omits origin or as-of-issue fields")
        for field in (
            "first_qualifying_receipt_sha256",
            "first_qualifying_source_event_version_sha256",
            "origin_network_or_map_version_sha256",
            "as_of_issue_qualification_receipt_sha256",
            "as_of_issue_source_event_version_sha256",
        ):
            _sha256_hex(row[field], name=field)
        for field in (
            "first_qualifying_source_event_version_id",
            "origin_city_id",
            "origin_frozen_location_reference_id",
            "as_of_issue_source_event_version_id",
        ):
            _identifier(row[field], name=field)
        _exact_int(
            row["first_qualifying_revision_sequence"],
            name="first qualifying revision sequence",
            maximum=2**31 - 1,
        )
        _exact_int(
            row["as_of_issue_revision_sequence"],
            name="as-of-issue revision sequence",
            maximum=2**31 - 1,
        )
        try:
            FrozenLocationUnitKind(row["origin_location_unit_kind"])
        except (TypeError, ValueError) as exc:
            raise LandmarkRiskSetV02Error("origin location unit is invalid") from exc
        t0 = _parse_time(row["t0_at"], name="origin t0")
        issue_at = _parse_time(row["issue_at"], name="origin candidate issue_at")
        as_of_available = _parse_time(
            row["as_of_issue_available_at"], name="as-of-issue available_at"
        )
        if not t0 <= as_of_available <= issue_at:
            raise LandmarkRiskSetV02Error(
                "as-of-issue version must be available between t0 and issue_at"
            )
        if row["t0_clock_semantics"] != "FIRST_QUALIFYING_VERSION_AVAILABLE_AT":
            raise LandmarkRiskSetV02Error("origin t0 clock semantics drifted")
        as_of_state = _decision_to_eligibility(
            row["as_of_issue_decision"], name="as-of-issue decision"
        )
        try:
            explicit_state = EligibilityState(row["as_of_issue_eligibility_state"])
        except (TypeError, ValueError) as exc:
            raise LandmarkRiskSetV02Error("as-of-issue eligibility state is invalid") from exc
        if explicit_state is not as_of_state:
            raise LandmarkRiskSetV02Error("as-of-issue decision and eligibility state disagree")
        state = as_of_state
        basis = "AS_OF_ISSUE_VERSION"
    else:
        if any(value is not None for value in (*origin_values, *as_of_values)):
            raise LandmarkRiskSetV02Error(
                "non-FOUND row must not carry time, location, or as-of-issue fields"
            )
        if status is OriginStatus.SCIENTIFIC_UNKNOWN_HOLD:
            # The bridge proves that at least one revision qualified, but an earlier
            # scientific UNKNOWN prevents a defensible first-qualification clock.
            # Route that event to the origin hold without allowing a later census
            # revision to retrospectively exclude or otherwise relabel it.
            state = EligibilityState.ELIGIBLE
            basis = "QUALIFYING_VERSION_WITH_ORIGIN_UNRESOLVED"
        else:
            if status is not OriginStatus.NOT_REQUIRED:
                raise LandmarkRiskSetV02Error("unsupported non-FOUND origin status")
            if census_state is EligibilityState.ELIGIBLE:
                raise LandmarkRiskSetV02Error(
                    "origin NOT_REQUIRED cannot turn census ELIGIBLE into issue-time eligibility"
                )
            state = census_state
            basis = "CENSUS_SCREENING_NO_LANDMARK_ORIGIN"
    normalized = dict(row)
    normalized["_derived_eligibility_basis"] = basis
    normalized["_derived_eligibility_state"] = state.value
    return normalized


class ScreeningEligibilityAssessmentV02(_FactoryArtifact):
    """Snapshot-independent eligibility mechanically copied from one bridge row."""

    __slots__ = (
        "_assessment_sha256",
        "_canonical_bytes",
        "_origin_bridge",
        "_provenance",
    )

    @property
    def assessment_sha256(self) -> str:
        _validated_screening_eligibility_payload(self)
        return self._assessment_sha256

    @property
    def event_id(self) -> str:
        return str(_validated_screening_eligibility_payload(self)["event_id"])

    @property
    def parent_event_cluster_id(self) -> str:
        return str(_validated_screening_eligibility_payload(self)["parent_event_cluster_id"])

    @property
    def state(self) -> EligibilityState:
        return EligibilityState(_validated_screening_eligibility_payload(self)["state"])

    @property
    def foundation_origin_status(self) -> OriginStatus:
        return OriginStatus(
            _validated_screening_eligibility_payload(self)["foundation_origin_status"]
        )

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_screening_eligibility_payload(self)["reason_codes"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_screening_eligibility_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    def canonical_json_bytes(self) -> bytes:
        _validated_screening_eligibility_payload(self)
        return bytes(self._canonical_bytes)


_ELIGIBILITY_PAYLOAD_KEYS: Final = {
    "as_of_issue_available_at",
    "as_of_issue_decision",
    "as_of_issue_eligibility_state",
    "as_of_issue_qualification_receipt_sha256",
    "as_of_issue_revision_sequence",
    "as_of_issue_source_event_version_id",
    "as_of_issue_source_event_version_sha256",
    "authority",
    "candidate",
    "census_screening_decision",
    "eligibility_basis",
    "event_id",
    "event_source_index_sha256",
    "first_qualifying_receipt_sha256",
    "first_qualifying_revision_sequence",
    "first_qualifying_source_event_version_id",
    "first_qualifying_source_event_version_sha256",
    "foundation_origin_status",
    "frozen",
    "issue_at",
    "origin_bridge_sha256",
    "origin_city_id",
    "origin_frozen_location_reference_id",
    "origin_location_unit_kind",
    "origin_network_or_map_version_sha256",
    "origin_row_sha256",
    "parent_event_cluster_id",
    "reason_codes",
    "schema_version",
    "screened_event_entry_sha256",
    "screening_record_sha256",
    "state",
    "status",
    "t0_at",
    "t0_clock_semantics",
}


def _validated_screening_eligibility_payload(
    assessment: ScreeningEligibilityAssessmentV02,
    *,
    replay_dependencies: bool = True,
) -> dict[str, Any]:
    payload = _strict_payload(
        assessment,
        exact_type=ScreeningEligibilityAssessmentV02,
        provenance=_ELIGIBILITY_PROVENANCE,
        digest_slot="_assessment_sha256",
        name="v0.2 screening eligibility assessment",
    )
    _exact_keys(payload, set(_ELIGIBILITY_PAYLOAD_KEYS), name="screening eligibility")
    if payload["schema_version"] != SCREENING_ELIGIBILITY_SCHEMA_VERSION:
        raise LandmarkRiskSetV02Error("unsupported screening-eligibility schema")
    _checked_candidate_fields(payload, name="screening eligibility")
    for field in (
        "event_id",
        "parent_event_cluster_id",
    ):
        _identifier(payload[field], name=field)
    for field in (
        "event_source_index_sha256",
        "origin_bridge_sha256",
        "origin_row_sha256",
        "screened_event_entry_sha256",
        "screening_record_sha256",
    ):
        _sha256_hex(payload[field], name=field)
    try:
        status = OriginStatus(payload["foundation_origin_status"])
        state = EligibilityState(payload["state"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error("screening eligibility state is invalid") from exc
    _decision_to_eligibility(payload["census_screening_decision"], name="census screening decision")
    origin_values = tuple(payload[field] for field in _ORIGIN_FIELDS)
    as_of_values = tuple(payload[field] for field in _AS_OF_ISSUE_FIELDS)
    if status is OriginStatus.FOUND:
        if any(value is None for value in (*origin_values, *as_of_values)):
            raise LandmarkRiskSetV02Error("FOUND eligibility omits prospective origin fields")
        for field in (
            "first_qualifying_receipt_sha256",
            "first_qualifying_source_event_version_sha256",
            "origin_network_or_map_version_sha256",
            "as_of_issue_qualification_receipt_sha256",
            "as_of_issue_source_event_version_sha256",
        ):
            _sha256_hex(payload[field], name=field)
        for field in (
            "first_qualifying_source_event_version_id",
            "origin_city_id",
            "origin_frozen_location_reference_id",
            "as_of_issue_source_event_version_id",
        ):
            _identifier(payload[field], name=field)
        _exact_int(
            payload["first_qualifying_revision_sequence"],
            name="first qualifying revision sequence",
            maximum=2**31 - 1,
        )
        _exact_int(
            payload["as_of_issue_revision_sequence"],
            name="as-of-issue revision sequence",
            maximum=2**31 - 1,
        )
        try:
            FrozenLocationUnitKind(payload["origin_location_unit_kind"])
        except (TypeError, ValueError) as exc:
            raise LandmarkRiskSetV02Error("origin location unit is invalid") from exc
        t0 = _parse_time(payload["t0_at"], name="eligibility t0")
        issue = _parse_time(payload["issue_at"], name="eligibility issue_at")
        as_of_available = _parse_time(
            payload["as_of_issue_available_at"], name="as-of-issue available_at"
        )
        if not t0 <= as_of_available <= issue:
            raise LandmarkRiskSetV02Error("eligibility prospective clocks are inconsistent")
        if payload["t0_clock_semantics"] != "FIRST_QUALIFYING_VERSION_AVAILABLE_AT":
            raise LandmarkRiskSetV02Error("eligibility t0 clock semantics drifted")
        as_of_state = _decision_to_eligibility(
            payload["as_of_issue_decision"], name="as-of-issue decision"
        )
        if EligibilityState(payload["as_of_issue_eligibility_state"]) is not as_of_state:
            raise LandmarkRiskSetV02Error("as-of-issue state and decision disagree")
        if state is not as_of_state or payload["eligibility_basis"] != "AS_OF_ISSUE_VERSION":
            raise LandmarkRiskSetV02Error("FOUND eligibility must use as-of-issue state")
    else:
        if any(value is not None for value in (*origin_values, *as_of_values)):
            raise LandmarkRiskSetV02Error("non-FOUND eligibility carries fabricated origin data")
        if status is OriginStatus.SCIENTIFIC_UNKNOWN_HOLD:
            if (
                state is not EligibilityState.ELIGIBLE
                or payload["eligibility_basis"] != "QUALIFYING_VERSION_WITH_ORIGIN_UNRESOLVED"
            ):
                raise LandmarkRiskSetV02Error(
                    "unresolved origin must remain an eligible scientific origin hold"
                )
        elif status is OriginStatus.NOT_REQUIRED:
            census_state = _decision_to_eligibility(
                payload["census_screening_decision"], name="census screening decision"
            )
            if (
                state is not census_state
                or state is EligibilityState.ELIGIBLE
                or payload["eligibility_basis"] != "CENSUS_SCREENING_NO_LANDMARK_ORIGIN"
            ):
                raise LandmarkRiskSetV02Error("NOT_REQUIRED origin eligibility mapping drifted")
        else:
            raise LandmarkRiskSetV02Error("unsupported foundation origin status")
    _reason_codes(
        payload["reason_codes"], name="screening eligibility reasons", persistent_only=True
    )
    if replay_dependencies:
        origin_bridge = getattr(assessment, "_origin_bridge", None)
        if type(origin_bridge) is not FH1OriginEligibilityBridge:
            raise LandmarkRiskSetV02Error(
                "screening eligibility lacks its factory-bound origin bridge"
            )
        regenerated = issue_screening_eligibility_assessment_v02(
            origin_bridge,
            event_id=payload["event_id"],
        )
        if assessment._canonical_bytes != regenerated._canonical_bytes:
            raise LandmarkRiskSetV02Error(
                "screening eligibility differs from its factory-bound bridge replay"
            )
        if assessment._assessment_sha256 != regenerated._assessment_sha256:
            raise LandmarkRiskSetV02Error(
                "screening eligibility digest differs from its factory-bound bridge replay"
            )
    return payload


def issue_screening_eligibility_assessment_v02(
    origin_bridge: FH1OriginEligibilityBridge,
    *,
    event_id: str,
) -> ScreeningEligibilityAssessmentV02:
    """Mechanically issue eligibility from one authenticated bridge row.

    FOUND rows use only the bridge's as-of-issue decision.  Older bridge
    schemas that expose only the census-cutoff latest decision fail closed.
    """

    bridge_payload, bridge_sha = _origin_bridge_payload(origin_bridge)
    row = _bridge_row(origin_bridge, event_id=event_id)
    row_sha = _sha256(
        _canonical_bytes(
            {key: value for key, value in row.items() if not key.startswith("_derived_")}
        )
    )
    payload = {
        "as_of_issue_available_at": row["as_of_issue_available_at"],
        "as_of_issue_decision": row["as_of_issue_decision"],
        "as_of_issue_eligibility_state": row["as_of_issue_eligibility_state"],
        "as_of_issue_qualification_receipt_sha256": row["as_of_issue_qualification_receipt_sha256"],
        "as_of_issue_revision_sequence": row["as_of_issue_revision_sequence"],
        "as_of_issue_source_event_version_id": row["as_of_issue_source_event_version_id"],
        "as_of_issue_source_event_version_sha256": row["as_of_issue_source_event_version_sha256"],
        "authority": dict(_AUTHORITY),
        "candidate": True,
        "census_screening_decision": row["census_screening_decision"],
        "eligibility_basis": row["_derived_eligibility_basis"],
        "event_id": row["event_id"],
        "event_source_index_sha256": bridge_payload["event_source_index_sha256"],
        "first_qualifying_receipt_sha256": row["first_qualifying_receipt_sha256"],
        "first_qualifying_revision_sequence": row["first_qualifying_revision_sequence"],
        "first_qualifying_source_event_version_id": row["first_qualifying_source_event_version_id"],
        "first_qualifying_source_event_version_sha256": row[
            "first_qualifying_source_event_version_sha256"
        ],
        "foundation_origin_status": row["origin_status"],
        "frozen": False,
        "issue_at": row["issue_at"],
        "origin_bridge_sha256": bridge_sha,
        "origin_city_id": row["origin_city_id"],
        "origin_frozen_location_reference_id": row["origin_frozen_location_reference_id"],
        "origin_location_unit_kind": row["origin_location_unit_kind"],
        "origin_network_or_map_version_sha256": row["origin_network_or_map_version_sha256"],
        "origin_row_sha256": row_sha,
        "parent_event_cluster_id": row["parent_event_cluster_id"],
        "reason_codes": list(_PERSISTENT_REASONS),
        "schema_version": SCREENING_ELIGIBILITY_SCHEMA_VERSION,
        "screened_event_entry_sha256": row["screened_event_entry_sha256"],
        "screening_record_sha256": row["screening_record_sha256"],
        "state": row["_derived_eligibility_state"],
        "status": CANDIDATE_STATUS,
        "t0_at": row["t0_at"],
        "t0_clock_semantics": row["t0_clock_semantics"],
    }
    assessment = _seal(
        ScreeningEligibilityAssessmentV02,
        payload,
        digest_slot="_assessment_sha256",
        provenance=_ELIGIBILITY_PROVENANCE,
        attachments={"_origin_bridge": origin_bridge},
    )
    _validated_screening_eligibility_payload(assessment, replay_dependencies=False)
    return assessment


def validate_screening_eligibility_assessment_v02(
    assessment: ScreeningEligibilityAssessmentV02,
    *,
    origin_bridge: FH1OriginEligibilityBridge,
) -> bool:
    payload = _validated_screening_eligibility_payload(assessment)
    regenerated = issue_screening_eligibility_assessment_v02(
        origin_bridge, event_id=payload["event_id"]
    )
    if assessment._canonical_bytes != regenerated._canonical_bytes:
        raise LandmarkRiskSetV02Error(
            "screening eligibility differs from deterministic bridge replay"
        )
    if assessment._assessment_sha256 != regenerated._assessment_sha256:
        raise LandmarkRiskSetV02Error("screening eligibility digest differs from replay")
    return True


def _screened_event_payload(event: ScreenedEvent) -> dict[str, str]:
    if type(event) is not ScreenedEvent:
        raise TypeError("screened_event must have exact type ScreenedEvent")
    ScreenedEvent.__post_init__(event)
    return {
        "event_id": event.event_id,
        "parent_event_cluster_id": event.parent_event_cluster_id,
        "screening_record_sha256": event.screening_record_sha256,
        "screened_event_entry_sha256": event.entry_sha256,
    }


def _immutable_record_payload(record: ImmutableIssueTimeRecord) -> dict[str, Any]:
    if type(record) is not ImmutableIssueTimeRecord:
        raise TypeError("record universe must contain exact ImmutableIssueTimeRecord instances")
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


def _immutable_record_from_payload(value: object) -> ImmutableIssueTimeRecord:
    row = _exact_keys(
        value,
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
        name="observation-universe record",
    )
    event_at = row["event_at"]
    return ImmutableIssueTimeRecord(
        record_id=row["record_id"],
        logical_observation_id=row["logical_observation_id"],
        revision_sequence=row["revision_sequence"],
        record_sha256=row["record_sha256"],
        measurement_at=_parse_time(row["measurement_at"], name="record measurement_at"),
        received_at=_parse_time(row["received_at"], name="record received_at"),
        available_at=_parse_time(row["available_at"], name="record available_at"),
        event_at=(None if event_at is None else _parse_time(event_at, name="record event_at")),
    )


def _universe_key(row: dict[str, Any]) -> tuple[str, int, str]:
    return (
        str(row["logical_observation_id"]),
        int(row["revision_sequence"]),
        str(row["record_id"]),
    )


def _checked_universe_rows(value: object) -> list[dict[str, Any]]:
    if type(value) is not list or not value or len(value) > MAX_UNIVERSE_RECORDS:
        raise LandmarkRiskSetV02Error("observation universe must be non-empty and bounded")
    rows = [_immutable_record_payload(_immutable_record_from_payload(row)) for row in value]
    if rows != sorted(rows, key=_universe_key):
        raise LandmarkRiskSetV02Error("observation universe is not in canonical order")
    if len({row["record_id"] for row in rows}) != len(rows):
        raise LandmarkRiskSetV02Error("observation universe contains duplicate record ids")
    if len({row["record_sha256"] for row in rows}) != len(rows):
        raise LandmarkRiskSetV02Error("observation universe contains duplicate record digests")
    if len({(row["logical_observation_id"], row["revision_sequence"]) for row in rows}) != len(
        rows
    ):
        raise LandmarkRiskSetV02Error(
            "observation universe contains duplicate logical revision sequences"
        )
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(row["logical_observation_id"], []).append(row)
    for group in grouped.values():
        sequences = [row["revision_sequence"] for row in group]
        if sequences != list(range(len(group))):
            raise LandmarkRiskSetV02Error(
                "each logical observation must exactly cover contiguous revisions from zero"
            )
        available = [
            _parse_time(row["available_at"], name="universe available_at") for row in group
        ]
        if any(left >= right for left, right in zip(available, available[1:], strict=False)):
            raise LandmarkRiskSetV02Error(
                "successive observation revisions must have increasing available_at clocks"
            )
    return rows


def _partition_universe(
    rows: list[dict[str, Any]], *, issue_at: datetime
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    postissue: list[dict[str, Any]] = []
    for row in rows:
        available = _parse_time(row["available_at"], name="universe available_at")
        if available > issue_at:
            postissue.append(row)
        else:
            grouped.setdefault(row["logical_observation_id"], []).append(row)
    selected: list[dict[str, Any]] = []
    superseded: list[dict[str, Any]] = []
    for group in grouped.values():
        # _checked_universe_rows already proves strict availability ordering.
        selected.append(group[-1])
        superseded.extend(group[:-1])
    selected.sort(key=_universe_key)
    postissue.sort(key=_universe_key)
    superseded.sort(key=_universe_key)
    if len(selected) + len(postissue) + len(superseded) != len(rows):
        raise LandmarkRiskSetV02Error("snapshot-selection partition identity failed")
    return selected, postissue, superseded


def _rows_sha256(rows: list[dict[str, Any]]) -> str:
    return _sha256(_canonical_bytes(rows))


def _source_index_payload(index: EventSourceIndex) -> tuple[dict[str, Any], str]:
    if type(index) is not EventSourceIndex:
        raise TypeError("event_source_index must have exact type EventSourceIndex")
    payload, raw = _wire(index, name="event-source index")
    digest = _sha256(raw)
    if index.index_sha256 != digest:
        raise LandmarkRiskSetV02Error("event-source index digest binding drifted")
    _require_keys(payload, {"versions"}, name="event-source index")
    if type(payload["versions"]) is not list:
        raise LandmarkRiskSetV02Error("event-source versions are invalid")
    return payload, digest


def _source_event_record_payload(index_row: dict[str, Any]) -> dict[str, Any]:
    required = {
        "available_at",
        "event_at",
        "event_record_sha256",
        "logical_event_id",
        "received_at",
        "revision_sequence",
        "source_event_version_id",
        "version_entry_sha256",
    }
    row = _require_keys(index_row, required, name="indexed source-event version")
    _sha256_hex(row["version_entry_sha256"], name="source-event version entry digest")
    _sha256_hex(row["event_record_sha256"], name="raw source-event record digest")
    event_at = _parse_time(row["event_at"], name="source event_at")
    received = _parse_time(row["received_at"], name="source received_at")
    available = _parse_time(row["available_at"], name="source available_at")
    if not event_at <= received <= available:
        raise LandmarkRiskSetV02Error("indexed source-event clocks are invalid")
    return {
        "available_at": row["available_at"],
        "event_at": row["event_at"],
        "logical_observation_id": row["logical_event_id"],
        "measurement_at": row["event_at"],
        "received_at": row["received_at"],
        "record_id": row["source_event_version_id"],
        "record_sha256": row["event_record_sha256"],
        "revision_sequence": row["revision_sequence"],
    }


class IssueTimeSnapshotSelectionReceiptV02(_FactoryArtifact):
    """Replayable latest-available selection over a complete record universe."""

    __slots__ = (
        "_canonical_bytes",
        "_eligibility_assessment",
        "_event_source_index",
        "_provenance",
        "_receipt_sha256",
        "_snapshot",
    )

    @property
    def receipt_sha256(self) -> str:
        _validated_snapshot_selection_payload(self)
        return self._receipt_sha256

    @property
    def snapshot(self) -> IssueTimeSnapshot:
        _validated_snapshot_selection_payload(self)
        return self._snapshot

    @property
    def snapshot_sha256(self) -> str:
        return str(_validated_snapshot_selection_payload(self)["snapshot_sha256"])

    @property
    def issue_at(self) -> datetime:
        return _parse_time(
            _validated_snapshot_selection_payload(self)["issue_at"],
            name="selection issue_at",
        )

    @property
    def counts(self) -> MappingProxyType[str, int]:
        payload = _validated_snapshot_selection_payload(self)
        return MappingProxyType(
            {
                "postissue": payload["postissue_record_count"],
                "selected": payload["selected_record_count"],
                "superseded_preissue": payload["superseded_preissue_record_count"],
                "universe": payload["universe_record_count"],
            }
        )

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_snapshot_selection_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    def canonical_json_bytes(self) -> bytes:
        _validated_snapshot_selection_payload(self)
        return bytes(self._canonical_bytes)


_SNAPSHOT_SELECTION_KEYS: Final = {
    "as_of_issue_available_at",
    "as_of_issue_source_event_version_id",
    "as_of_issue_source_event_version_sha256",
    "authority",
    "candidate",
    "eligibility_assessment_sha256",
    "event_id",
    "event_source_index_sha256",
    "first_qualifying_source_event_version_sha256",
    "frozen",
    "issue_at",
    "origin_bridge_sha256",
    "origin_row_sha256",
    "parent_event_cluster_id",
    "postissue_record_count",
    "postissue_records_sha256",
    "reason_codes",
    "schema_version",
    "screened_event_entry_sha256",
    "screening_record_sha256",
    "selected_record_count",
    "selected_records_sha256",
    "selected_source_event_record_id",
    "snapshot_sha256",
    "status",
    "superseded_preissue_record_count",
    "superseded_preissue_records_sha256",
    "universe_record_count",
    "universe_records",
    "universe_records_sha256",
}


def _validated_snapshot_selection_payload(
    receipt: IssueTimeSnapshotSelectionReceiptV02,
) -> dict[str, Any]:
    payload = _strict_payload(
        receipt,
        exact_type=IssueTimeSnapshotSelectionReceiptV02,
        provenance=_SNAPSHOT_SELECTION_PROVENANCE,
        digest_slot="_receipt_sha256",
        name="v0.2 snapshot-selection receipt",
    )
    _exact_keys(payload, set(_SNAPSHOT_SELECTION_KEYS), name="snapshot selection")
    if payload["schema_version"] != SNAPSHOT_SELECTION_SCHEMA_VERSION:
        raise LandmarkRiskSetV02Error("unsupported snapshot-selection schema")
    _checked_candidate_fields(payload, name="snapshot selection")
    for field in (
        "event_id",
        "parent_event_cluster_id",
        "as_of_issue_source_event_version_id",
        "selected_source_event_record_id",
    ):
        _identifier(payload[field], name=field)
    for field in (
        "as_of_issue_source_event_version_sha256",
        "eligibility_assessment_sha256",
        "event_source_index_sha256",
        "first_qualifying_source_event_version_sha256",
        "origin_bridge_sha256",
        "origin_row_sha256",
        "postissue_records_sha256",
        "screened_event_entry_sha256",
        "screening_record_sha256",
        "selected_records_sha256",
        "snapshot_sha256",
        "superseded_preissue_records_sha256",
        "universe_records_sha256",
    ):
        _sha256_hex(payload[field], name=field)
    issue_at = _parse_time(payload["issue_at"], name="selection issue_at")
    as_of_available = _parse_time(
        payload["as_of_issue_available_at"], name="selection as-of available_at"
    )
    if as_of_available > issue_at:
        raise LandmarkRiskSetV02Error("as-of-issue version follows selection issue_at")
    rows = _checked_universe_rows(payload["universe_records"])
    selected, postissue, superseded = _partition_universe(rows, issue_at=issue_at)
    expected = {
        "universe_record_count": len(rows),
        "universe_records_sha256": _rows_sha256(rows),
        "selected_record_count": len(selected),
        "selected_records_sha256": _rows_sha256(selected),
        "postissue_record_count": len(postissue),
        "postissue_records_sha256": _rows_sha256(postissue),
        "superseded_preissue_record_count": len(superseded),
        "superseded_preissue_records_sha256": _rows_sha256(superseded),
    }
    for field, value in expected.items():
        if field.endswith("_count"):
            _exact_int(payload[field], name=field, maximum=MAX_UNIVERSE_RECORDS)
        if payload[field] != value:
            raise LandmarkRiskSetV02Error(f"snapshot-selection {field} drifted")
    if (
        sum(
            (
                payload["selected_record_count"],
                payload["postissue_record_count"],
                payload["superseded_preissue_record_count"],
            )
        )
        != payload["universe_record_count"]
    ):
        raise LandmarkRiskSetV02Error("snapshot-selection count partition failed")

    attached_assessment = getattr(receipt, "_eligibility_assessment", None)
    if type(attached_assessment) is not ScreeningEligibilityAssessmentV02:
        raise LandmarkRiskSetV02Error(
            "selection receipt lacks its factory-bound eligibility assessment"
        )
    assessment_payload = _validated_screening_eligibility_payload(attached_assessment)
    expected_assessment_bindings = {
        "as_of_issue_available_at": assessment_payload["as_of_issue_available_at"],
        "as_of_issue_source_event_version_id": assessment_payload[
            "as_of_issue_source_event_version_id"
        ],
        "as_of_issue_source_event_version_sha256": assessment_payload[
            "as_of_issue_source_event_version_sha256"
        ],
        "eligibility_assessment_sha256": attached_assessment.assessment_sha256,
        "event_id": assessment_payload["event_id"],
        "event_source_index_sha256": assessment_payload["event_source_index_sha256"],
        "first_qualifying_source_event_version_sha256": assessment_payload[
            "first_qualifying_source_event_version_sha256"
        ],
        "issue_at": assessment_payload["issue_at"],
        "origin_bridge_sha256": assessment_payload["origin_bridge_sha256"],
        "origin_row_sha256": assessment_payload["origin_row_sha256"],
        "parent_event_cluster_id": assessment_payload["parent_event_cluster_id"],
        "screened_event_entry_sha256": assessment_payload["screened_event_entry_sha256"],
        "screening_record_sha256": assessment_payload["screening_record_sha256"],
    }
    if any(payload[field] != value for field, value in expected_assessment_bindings.items()):
        raise LandmarkRiskSetV02Error("snapshot-selection eligibility attachment binding drifted")
    attached_index = getattr(receipt, "_event_source_index", None)
    if type(attached_index) is not EventSourceIndex:
        raise LandmarkRiskSetV02Error(
            "selection receipt lacks its factory-bound event-source index"
        )
    _validate_index_and_source_lineage(
        assessment_payload=assessment_payload,
        index=attached_index,
        universe_rows=rows,
    )

    source_selected = [
        row for row in selected if row["logical_observation_id"] == payload["event_id"]
    ]
    if (
        len(source_selected) != 1
        or source_selected[0]["record_id"] != payload["selected_source_event_record_id"]
        or source_selected[0]["record_id"] != payload["as_of_issue_source_event_version_id"]
        or source_selected[0]["available_at"] != payload["as_of_issue_available_at"]
    ):
        raise LandmarkRiskSetV02Error("selected source-event record is not the as-of version")

    snapshot = getattr(receipt, "_snapshot", None)
    if type(snapshot) is not IssueTimeSnapshot:
        raise LandmarkRiskSetV02Error("selection receipt lacks its factory-issued snapshot")
    snapshot_payload, snapshot_raw = _wire(snapshot, name="v0.1 issue-time snapshot")
    if snapshot.snapshot_sha256 != _sha256(snapshot_raw):
        raise LandmarkRiskSetV02Error("snapshot digest binding drifted")
    screened_event = ScreenedEvent(
        event_id=payload["event_id"],
        parent_event_cluster_id=payload["parent_event_cluster_id"],
        screening_record_sha256=payload["screening_record_sha256"],
    )
    expected_snapshot = build_issue_time_snapshot(
        screened_event,
        issue_at=issue_at,
        records=tuple(_immutable_record_from_payload(row) for row in selected),
    )
    if snapshot.canonical_json_bytes() != expected_snapshot.canonical_json_bytes():
        raise LandmarkRiskSetV02Error("snapshot differs from latest-available universe replay")
    if snapshot.snapshot_sha256 != payload["snapshot_sha256"]:
        raise LandmarkRiskSetV02Error("selection receipt snapshot digest drifted")
    if (
        snapshot_payload["event_id"] != payload["event_id"]
        or snapshot_payload["parent_event_cluster_id"] != payload["parent_event_cluster_id"]
        or snapshot_payload["screened_event_sha256"] != payload["screened_event_entry_sha256"]
        or snapshot_payload["issue_at"] != payload["issue_at"]
    ):
        raise LandmarkRiskSetV02Error("selection snapshot prospective bindings drifted")
    _reason_codes(payload["reason_codes"], name="snapshot-selection reasons", persistent_only=True)
    return payload


def _validate_index_and_source_lineage(
    *,
    assessment_payload: dict[str, Any],
    index: EventSourceIndex,
    universe_rows: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    index_payload, index_sha = _source_index_payload(index)
    if index_sha != assessment_payload["event_source_index_sha256"]:
        raise LandmarkRiskSetV02Error("eligibility and event-source index bindings disagree")
    event_id = assessment_payload["event_id"]
    event_versions = [
        _require_keys(
            row,
            {
                "available_at",
                "event_at",
                "event_record_sha256",
                "logical_event_id",
                "received_at",
                "revision_sequence",
                "source_event_version_id",
                "version_entry_sha256",
            },
            name="indexed source-event version",
        )
        for row in index_payload["versions"]
        if row.get("logical_event_id") == event_id
    ]
    if not event_versions:
        raise LandmarkRiskSetV02Error("event-source index omits the landmark event")
    first_matches = [
        row
        for row in event_versions
        if row["version_entry_sha256"]
        == assessment_payload["first_qualifying_source_event_version_sha256"]
    ]
    as_of_matches = [
        row
        for row in event_versions
        if row["version_entry_sha256"]
        == assessment_payload["as_of_issue_source_event_version_sha256"]
    ]
    if len(first_matches) != 1 or len(as_of_matches) != 1:
        raise LandmarkRiskSetV02Error("first/as-of source versions are absent or ambiguous")
    first = first_matches[0]
    as_of = as_of_matches[0]
    exact_first = {
        "source_event_version_id": assessment_payload["first_qualifying_source_event_version_id"],
        "revision_sequence": assessment_payload["first_qualifying_revision_sequence"],
        "available_at": assessment_payload["t0_at"],
    }
    exact_as_of = {
        "source_event_version_id": assessment_payload["as_of_issue_source_event_version_id"],
        "revision_sequence": assessment_payload["as_of_issue_revision_sequence"],
        "available_at": assessment_payload["as_of_issue_available_at"],
    }
    if any(first[field] != expected for field, expected in exact_first.items()):
        raise LandmarkRiskSetV02Error("first qualifying source-version metadata drifted")
    if any(as_of[field] != expected for field, expected in exact_as_of.items()):
        raise LandmarkRiskSetV02Error("as-of-issue source-version metadata drifted")
    issue_at = _parse_time(assessment_payload["issue_at"], name="eligibility issue_at")
    index_available = [
        row
        for row in event_versions
        if _parse_time(row["available_at"], name="indexed available_at") <= issue_at
    ]
    if not index_available or index_available[-1] is not as_of:
        raise LandmarkRiskSetV02Error(
            "bridge as-of version is not the latest indexed version available by issue_at"
        )
    expected_source_rows = sorted(
        (_source_event_record_payload(row) for row in event_versions), key=_universe_key
    )
    observed_source_rows = [
        row for row in universe_rows if row["logical_observation_id"] == event_id
    ]
    if observed_source_rows != expected_source_rows:
        raise LandmarkRiskSetV02Error(
            "observation universe does not exactly cover indexed source-event revisions"
        )
    return first, as_of


def build_issue_time_snapshot_selection_receipt_v02(
    screened_event: ScreenedEvent,
    eligibility_assessment: ScreeningEligibilityAssessmentV02,
    event_source_index: EventSourceIndex,
    record_universe: tuple[ImmutableIssueTimeRecord, ...],
) -> IssueTimeSnapshotSelectionReceiptV02:
    """Select latest records at issue time and bind source-event lineage."""

    event = _screened_event_payload(screened_event)
    assessment = _validated_screening_eligibility_payload(eligibility_assessment)
    if (
        EligibilityState(assessment["state"]) is not EligibilityState.ELIGIBLE
        or OriginStatus(assessment["foundation_origin_status"]) is not OriginStatus.FOUND
    ):
        raise LandmarkRiskSetV02Error(
            "snapshot selection is allowed only for as-of-issue ELIGIBLE plus FOUND"
        )
    expected_event = {
        "event_id": assessment["event_id"],
        "parent_event_cluster_id": assessment["parent_event_cluster_id"],
        "screened_event_entry_sha256": assessment["screened_event_entry_sha256"],
        "screening_record_sha256": assessment["screening_record_sha256"],
    }
    if any(event[field] != value for field, value in expected_event.items()):
        raise LandmarkRiskSetV02Error("screened event and eligibility bindings disagree")
    if type(record_universe) is not tuple:
        raise TypeError("record_universe must be an immutable tuple")
    if not record_universe or len(record_universe) > MAX_UNIVERSE_RECORDS:
        raise LandmarkRiskSetV02Error("record universe must be non-empty and bounded")
    rows = [_immutable_record_payload(record) for record in record_universe]
    rows.sort(key=_universe_key)
    rows = _checked_universe_rows(rows)
    _, as_of = _validate_index_and_source_lineage(
        assessment_payload=assessment,
        index=event_source_index,
        universe_rows=rows,
    )
    issue_at = _parse_time(assessment["issue_at"], name="selection issue_at")
    selected, postissue, superseded = _partition_universe(rows, issue_at=issue_at)
    selected_source = [
        row for row in selected if row["logical_observation_id"] == event["event_id"]
    ]
    if (
        len(selected_source) != 1
        or selected_source[0]["record_id"] != as_of["source_event_version_id"]
    ):
        raise LandmarkRiskSetV02Error(
            "mechanical universe selection does not select the indexed as-of source version"
        )
    snapshot = build_issue_time_snapshot(
        screened_event,
        issue_at=issue_at,
        records=tuple(_immutable_record_from_payload(row) for row in selected),
    )
    payload = {
        "as_of_issue_available_at": assessment["as_of_issue_available_at"],
        "as_of_issue_source_event_version_id": assessment["as_of_issue_source_event_version_id"],
        "as_of_issue_source_event_version_sha256": assessment[
            "as_of_issue_source_event_version_sha256"
        ],
        "authority": dict(_AUTHORITY),
        "candidate": True,
        "eligibility_assessment_sha256": eligibility_assessment.assessment_sha256,
        "event_id": event["event_id"],
        "event_source_index_sha256": event_source_index.index_sha256,
        "first_qualifying_source_event_version_sha256": assessment[
            "first_qualifying_source_event_version_sha256"
        ],
        "frozen": False,
        "issue_at": assessment["issue_at"],
        "origin_bridge_sha256": assessment["origin_bridge_sha256"],
        "origin_row_sha256": assessment["origin_row_sha256"],
        "parent_event_cluster_id": event["parent_event_cluster_id"],
        "postissue_record_count": len(postissue),
        "postissue_records_sha256": _rows_sha256(postissue),
        "reason_codes": list(_PERSISTENT_REASONS),
        "schema_version": SNAPSHOT_SELECTION_SCHEMA_VERSION,
        "screened_event_entry_sha256": event["screened_event_entry_sha256"],
        "screening_record_sha256": event["screening_record_sha256"],
        "selected_record_count": len(selected),
        "selected_records_sha256": _rows_sha256(selected),
        "selected_source_event_record_id": selected_source[0]["record_id"],
        "snapshot_sha256": snapshot.snapshot_sha256,
        "status": CANDIDATE_STATUS,
        "superseded_preissue_record_count": len(superseded),
        "superseded_preissue_records_sha256": _rows_sha256(superseded),
        "universe_record_count": len(rows),
        "universe_records": rows,
        "universe_records_sha256": _rows_sha256(rows),
    }
    receipt = _seal(
        IssueTimeSnapshotSelectionReceiptV02,
        payload,
        digest_slot="_receipt_sha256",
        provenance=_SNAPSHOT_SELECTION_PROVENANCE,
        attachments={
            "_eligibility_assessment": eligibility_assessment,
            "_event_source_index": event_source_index,
            "_snapshot": snapshot,
        },
    )
    _validated_snapshot_selection_payload(receipt)
    return receipt


def validate_issue_time_snapshot_selection_receipt_v02(
    receipt: IssueTimeSnapshotSelectionReceiptV02,
    *,
    screened_event: ScreenedEvent,
    eligibility_assessment: ScreeningEligibilityAssessmentV02,
    event_source_index: EventSourceIndex,
    record_universe: tuple[ImmutableIssueTimeRecord, ...],
) -> bool:
    _validated_snapshot_selection_payload(receipt)
    regenerated = build_issue_time_snapshot_selection_receipt_v02(
        screened_event,
        eligibility_assessment,
        event_source_index,
        record_universe,
    )
    if receipt._canonical_bytes != regenerated._canonical_bytes:
        raise LandmarkRiskSetV02Error(
            "snapshot selection differs from deterministic universe replay"
        )
    if receipt._receipt_sha256 != regenerated._receipt_sha256:
        raise LandmarkRiskSetV02Error("snapshot-selection digest differs from replay")
    if receipt.snapshot.canonical_json_bytes() != regenerated.snapshot.canonical_json_bytes():
        raise LandmarkRiskSetV02Error("attached snapshot differs from deterministic replay")
    return True


def _policy_payload(policy: LandmarkCandidatePolicy) -> tuple[dict[str, Any], str]:
    if type(policy) is not LandmarkCandidatePolicy:
        raise TypeError("policy must have exact type LandmarkCandidatePolicy")
    payload, raw = _wire(policy, name="v0.1 landmark candidate policy")
    digest = _sha256(raw)
    if policy.policy_sha256 != digest:
        raise LandmarkRiskSetV02Error("landmark policy digest binding drifted")
    if (
        payload.get("candidate") is not True
        or payload.get("frozen") is not False
        or policy.frozen is not False
    ):
        raise LandmarkRiskSetV02Error("v0.2 requires the explicit unfrozen candidate policy")
    return payload, digest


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


def _validated_stage_wire(
    value: object,
    *,
    state_enum: type[StrEnum],
    name: str,
) -> dict[str, Any]:
    stage = _exact_keys(value, {"artifact_sha256", "state", "status"}, name=name)
    try:
        status = AssessmentStatus(stage["status"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error(f"{name} status is invalid") from exc
    if status is AssessmentStatus.VALID:
        _sha256_hex(stage["artifact_sha256"], name=f"{name} artifact digest")
        try:
            state_enum(stage["state"])
        except (TypeError, ValueError) as exc:
            raise LandmarkRiskSetV02Error(f"{name} state is invalid") from exc
    elif status in {AssessmentStatus.MISSING, AssessmentStatus.INVALID}:
        if stage["artifact_sha256"] is not None:
            _sha256_hex(stage["artifact_sha256"], name=f"{name} failure digest")
        if stage["state"] is not None:
            raise LandmarkRiskSetV02Error(f"non-valid {name} cannot carry state")
    else:
        if stage["artifact_sha256"] is not None or stage["state"] is not None:
            raise LandmarkRiskSetV02Error(f"not-required {name} cannot carry artifact or state")
    return stage


def _snapshot_stage(
    receipt: IssueTimeSnapshotSelectionReceiptV02 | None,
    *,
    required: bool,
) -> dict[str, Any]:
    if not required:
        if receipt is not None:
            raise LandmarkRiskSetV02Error(
                "snapshot-selection receipt is forbidden outside ELIGIBLE plus FOUND"
            )
        return {
            "artifact_sha256": None,
            "snapshot_sha256": None,
            "status": AssessmentStatus.NOT_REQUIRED.value,
        }
    if receipt is None:
        return {
            "artifact_sha256": None,
            "snapshot_sha256": None,
            "status": AssessmentStatus.MISSING.value,
        }
    if type(receipt) is not IssueTimeSnapshotSelectionReceiptV02:
        raise TypeError(
            "snapshot_selection_receipt must have exact type "
            "IssueTimeSnapshotSelectionReceiptV02 or be None"
        )
    receipt_payload = _validated_snapshot_selection_payload(receipt)
    return {
        "artifact_sha256": receipt.receipt_sha256,
        "snapshot_sha256": receipt_payload["snapshot_sha256"],
        "status": AssessmentStatus.VALID.value,
    }


def _validated_snapshot_stage(value: object) -> dict[str, Any]:
    stage = _exact_keys(
        value,
        {"artifact_sha256", "snapshot_sha256", "status"},
        name="snapshot-selection stage",
    )
    try:
        status = AssessmentStatus(stage["status"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error("snapshot-selection status is invalid") from exc
    if status is AssessmentStatus.VALID:
        _sha256_hex(stage["artifact_sha256"], name="snapshot-selection receipt digest")
        _sha256_hex(stage["snapshot_sha256"], name="snapshot digest")
    elif status in {AssessmentStatus.MISSING, AssessmentStatus.NOT_REQUIRED}:
        if stage["artifact_sha256"] is not None or stage["snapshot_sha256"] is not None:
            raise LandmarkRiskSetV02Error(
                "non-valid snapshot-selection stage must have null artifacts"
            )
    else:
        raise LandmarkRiskSetV02Error(
            "invalid snapshot-selection artifacts block construction instead of becoming a row"
        )
    return stage


def _validate_v01_assessment_binding(
    artifact: object,
    *,
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
    expected_type: type,
    expected_stage: AssessmentStage,
    state_enum: type[StrEnum],
    name: str,
) -> tuple[dict[str, Any], tuple[str, ...]]:
    snapshot_payload, snapshot_raw = _wire(snapshot, name="v0.1 issue-time snapshot")
    _, policy_sha = _policy_payload(policy)
    snapshot_sha = _sha256(snapshot_raw)
    if type(artifact) is expected_type:
        payload, raw = _wire(artifact, name=name)
        digest = _sha256(raw)
        public_digest = artifact.assessment_sha256
        if public_digest != digest:
            raise LandmarkRiskSetV02Error(f"{name} digest binding drifted")
        required = {
            "event_id",
            "evidence_record_ids",
            "policy_sha256",
            "reason_codes",
            "snapshot_sha256",
            "state",
        }
        _require_keys(payload, required, name=name)
        if (
            payload["event_id"] != snapshot_payload["event_id"]
            or payload["snapshot_sha256"] != snapshot_sha
            or payload["policy_sha256"] != policy_sha
        ):
            raise LandmarkRiskSetV02Error(f"{name} prospective binding drifted")
        try:
            state = state_enum(payload["state"])
        except (TypeError, ValueError) as exc:
            raise LandmarkRiskSetV02Error(f"{name} state is invalid") from exc
        known_ids = {row["record_id"] for row in snapshot_payload["records"]}
        if (
            type(payload["evidence_record_ids"]) is not list
            or set(payload["evidence_record_ids"]) - known_ids
        ):
            raise LandmarkRiskSetV02Error(f"{name} evidence escaped the selected snapshot")
        return _valid_stage(artifact_sha256=digest, state=state), tuple(payload["reason_codes"])
    if type(artifact) is TechnicalAssessmentFailure:
        payload, raw = _wire(artifact, name=f"{name} technical failure")
        digest = _sha256(raw)
        if artifact.failure_sha256 != digest:
            raise LandmarkRiskSetV02Error(f"{name} failure digest binding drifted")
        required = {
            "event_id",
            "failure_kind",
            "policy_sha256",
            "reason_codes",
            "snapshot_sha256",
            "stage",
        }
        _require_keys(payload, required, name=f"{name} failure")
        try:
            stage = AssessmentStage(payload["stage"])
            kind = TechnicalFailureKind(payload["failure_kind"])
        except (TypeError, ValueError) as exc:
            raise LandmarkRiskSetV02Error(f"{name} technical state is invalid") from exc
        if stage is not expected_stage:
            raise LandmarkRiskSetV02Error(f"{name} failure is bound to the wrong stage")
        if (
            payload["event_id"] != snapshot_payload["event_id"]
            or payload["snapshot_sha256"] != snapshot_sha
            or payload["policy_sha256"] != policy_sha
        ):
            raise LandmarkRiskSetV02Error(f"{name} failure prospective binding drifted")
        return (
            {
                "artifact_sha256": digest,
                "state": None,
                "status": AssessmentStatus(kind.value).value,
            },
            tuple(payload["reason_codes"]),
        )
    raise TypeError(f"{name} must be {expected_type.__name__}, TechnicalAssessmentFailure, or None")


def _resolve_v01_stage(
    artifact: object | None,
    *,
    snapshot: IssueTimeSnapshot,
    policy: LandmarkCandidatePolicy,
    expected_type: type,
    expected_stage: AssessmentStage,
    state_enum: type[StrEnum],
    name: str,
) -> tuple[dict[str, Any], tuple[str, ...]]:
    if artifact is None:
        return _missing_stage(), (f"{expected_stage.value}_ASSESSMENT_MISSING",)
    return _validate_v01_assessment_binding(
        artifact,
        snapshot=snapshot,
        policy=policy,
        expected_type=expected_type,
        expected_stage=expected_stage,
        state_enum=state_enum,
        name=name,
    )


def _record_origin(
    eligibility: dict[str, Any],
) -> dict[str, Any]:
    state = EligibilityState(eligibility["state"])
    foundation = OriginStatus(eligibility["foundation_origin_status"])
    if state is EligibilityState.ELIGIBLE and foundation is OriginStatus.FOUND:
        return {
            "as_of_issue_qualification_receipt_sha256": eligibility[
                "as_of_issue_qualification_receipt_sha256"
            ],
            "as_of_issue_source_event_version_sha256": eligibility[
                "as_of_issue_source_event_version_sha256"
            ],
            "first_qualifying_source_event_version_sha256": eligibility[
                "first_qualifying_source_event_version_sha256"
            ],
            "issue_at": eligibility["issue_at"],
            "origin_city_id": eligibility["origin_city_id"],
            "origin_frozen_location_reference_id": eligibility[
                "origin_frozen_location_reference_id"
            ],
            "origin_location_unit_kind": eligibility["origin_location_unit_kind"],
            "origin_network_or_map_version_sha256": eligibility[
                "origin_network_or_map_version_sha256"
            ],
            "status": OriginStatus.FOUND.value,
            "t0_at": eligibility["t0_at"],
        }
    status = (
        OriginStatus.SCIENTIFIC_UNKNOWN_HOLD
        if state is EligibilityState.ELIGIBLE and foundation is OriginStatus.SCIENTIFIC_UNKNOWN_HOLD
        else OriginStatus.NOT_REQUIRED
    )
    return {
        "as_of_issue_qualification_receipt_sha256": None,
        "as_of_issue_source_event_version_sha256": None,
        "first_qualifying_source_event_version_sha256": None,
        "issue_at": None,
        "origin_city_id": None,
        "origin_frozen_location_reference_id": None,
        "origin_location_unit_kind": None,
        "origin_network_or_map_version_sha256": None,
        "status": status.value,
        "t0_at": None,
    }


_RECORD_ORIGIN_KEYS: Final = {
    "as_of_issue_qualification_receipt_sha256",
    "as_of_issue_source_event_version_sha256",
    "first_qualifying_source_event_version_sha256",
    "issue_at",
    "origin_city_id",
    "origin_frozen_location_reference_id",
    "origin_location_unit_kind",
    "origin_network_or_map_version_sha256",
    "status",
    "t0_at",
}


def _validated_record_origin(
    value: object,
    *,
    eligibility_state: EligibilityState,
    foundation_status: OriginStatus,
) -> dict[str, Any]:
    origin = _exact_keys(value, set(_RECORD_ORIGIN_KEYS), name="landmark origin stage")
    try:
        status = OriginStatus(origin["status"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error("landmark origin status is invalid") from exc
    expected_status = (
        OriginStatus.FOUND
        if eligibility_state is EligibilityState.ELIGIBLE
        and foundation_status is OriginStatus.FOUND
        else (
            OriginStatus.SCIENTIFIC_UNKNOWN_HOLD
            if eligibility_state is EligibilityState.ELIGIBLE
            and foundation_status is OriginStatus.SCIENTIFIC_UNKNOWN_HOLD
            else OriginStatus.NOT_REQUIRED
        )
    )
    if status is not expected_status:
        raise LandmarkRiskSetV02Error("record origin status drifted from eligibility state")
    fields = tuple(origin[field] for field in _RECORD_ORIGIN_KEYS if field != "status")
    if status is OriginStatus.FOUND:
        if any(value is None for value in fields):
            raise LandmarkRiskSetV02Error("FOUND record origin is incomplete")
        for field in (
            "as_of_issue_qualification_receipt_sha256",
            "as_of_issue_source_event_version_sha256",
            "first_qualifying_source_event_version_sha256",
            "origin_network_or_map_version_sha256",
        ):
            _sha256_hex(origin[field], name=field)
        for field in ("origin_city_id", "origin_frozen_location_reference_id"):
            _identifier(origin[field], name=field)
        try:
            FrozenLocationUnitKind(origin["origin_location_unit_kind"])
        except (TypeError, ValueError) as exc:
            raise LandmarkRiskSetV02Error("record origin location unit is invalid") from exc
        t0 = _parse_time(origin["t0_at"], name="record t0")
        issue_at = _parse_time(origin["issue_at"], name="record issue_at")
        if t0 > issue_at:
            raise LandmarkRiskSetV02Error("record t0 follows issue_at")
    elif any(value is not None for value in fields):
        raise LandmarkRiskSetV02Error(
            "non-FOUND record origin must have null time and location fields"
        )
    return origin


def _derive_disposition_v02(
    *,
    eligibility_state: EligibilityState,
    foundation_status: OriginStatus,
    origin_status: OriginStatus,
    snapshot_stage: dict[str, Any],
    issue_stage: dict[str, Any],
    prospective_stage: dict[str, Any],
) -> LandmarkDispositionV02:
    snapshot_status = AssessmentStatus(snapshot_stage["status"])
    issue_status = AssessmentStatus(issue_stage["status"])
    prospective_status = AssessmentStatus(prospective_stage["status"])
    if eligibility_state is EligibilityState.INELIGIBLE:
        if (
            origin_status is not OriginStatus.NOT_REQUIRED
            or snapshot_status is not AssessmentStatus.NOT_REQUIRED
            or issue_status is not AssessmentStatus.NOT_REQUIRED
            or prospective_status is not AssessmentStatus.NOT_REQUIRED
        ):
            raise LandmarkRiskSetV02Error("ineligible event has forbidden landmark stages")
        return LandmarkDispositionV02.SCREENED_INELIGIBLE
    if eligibility_state is EligibilityState.UNKNOWN:
        if (
            origin_status is not OriginStatus.NOT_REQUIRED
            or snapshot_status is not AssessmentStatus.NOT_REQUIRED
            or issue_status is not AssessmentStatus.NOT_REQUIRED
            or prospective_status is not AssessmentStatus.NOT_REQUIRED
        ):
            raise LandmarkRiskSetV02Error("eligibility UNKNOWN has forbidden landmark stages")
        return LandmarkDispositionV02.SCREENED_ELIGIBILITY_UNKNOWN
    if foundation_status is OriginStatus.SCIENTIFIC_UNKNOWN_HOLD:
        if (
            origin_status is not OriginStatus.SCIENTIFIC_UNKNOWN_HOLD
            or snapshot_status is not AssessmentStatus.NOT_REQUIRED
            or issue_status is not AssessmentStatus.NOT_REQUIRED
            or prospective_status is not AssessmentStatus.NOT_REQUIRED
        ):
            raise LandmarkRiskSetV02Error("unresolved origin has forbidden downstream stages")
        return LandmarkDispositionV02.ORIGIN_UNKNOWN_HOLD
    if foundation_status is not OriginStatus.FOUND or origin_status is not OriginStatus.FOUND:
        raise LandmarkRiskSetV02Error("eligible event requires FOUND origin")
    if snapshot_status is AssessmentStatus.MISSING:
        if (
            issue_status is not AssessmentStatus.NOT_REQUIRED
            or prospective_status is not AssessmentStatus.NOT_REQUIRED
        ):
            raise LandmarkRiskSetV02Error(
                "missing snapshot must stop all downstream landmark stages"
            )
        return LandmarkDispositionV02.TECHNICAL_HOLD
    if snapshot_status is not AssessmentStatus.VALID:
        raise LandmarkRiskSetV02Error("eligible FOUND event requires snapshot selection")
    if issue_status is AssessmentStatus.NOT_REQUIRED:
        raise LandmarkRiskSetV02Error("selected snapshot requires issue-time assessment")
    if issue_status is not AssessmentStatus.VALID:
        if prospective_status is not AssessmentStatus.NOT_REQUIRED:
            raise LandmarkRiskSetV02Error(
                "unavailable issue-time assessment must stop prospective rules"
            )
        return LandmarkDispositionV02.TECHNICAL_HOLD
    issue_state = IssueTimeCascadeState(issue_stage["state"])
    if issue_state is IssueTimeCascadeState.PRESENT:
        if prospective_status is not AssessmentStatus.NOT_REQUIRED:
            raise LandmarkRiskSetV02Error("prevalent cascade forbids prospective-rule stage")
        return LandmarkDispositionV02.EXCLUDED_PREVALENT_CASCADE
    if issue_state is IssueTimeCascadeState.UNKNOWN:
        if prospective_status is not AssessmentStatus.NOT_REQUIRED:
            raise LandmarkRiskSetV02Error("issue-time UNKNOWN forbids prospective-rule stage")
        return LandmarkDispositionV02.LANDMARK_STATE_UNKNOWN_HOLD
    if prospective_status is AssessmentStatus.NOT_REQUIRED:
        raise LandmarkRiskSetV02Error(
            "issue-time ABSENT requires other prospective-rule assessment"
        )
    if prospective_status is not AssessmentStatus.VALID:
        return LandmarkDispositionV02.TECHNICAL_HOLD
    prospective_state = ProspectiveRulesState(prospective_stage["state"])
    if prospective_state is ProspectiveRulesState.FAIL:
        return LandmarkDispositionV02.OTHER_PROSPECTIVE_RULE_FAILED
    if prospective_state is ProspectiveRulesState.UNKNOWN:
        return LandmarkDispositionV02.OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD
    return LandmarkDispositionV02.ADMITTED


class FH1LandmarkRecordV02(_FactoryArtifact):
    """One exact, non-authorizing v0.2 event-flow record."""

    __slots__ = (
        "_canonical_bytes",
        "_issue_time_cascade_assessment",
        "_origin_bridge",
        "_policy",
        "_prospective_rules_assessment",
        "_provenance",
        "_record_sha256",
        "_screened_event",
        "_screening_eligibility_assessment",
        "_snapshot_selection_receipt",
    )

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
    def eligibility_state(self) -> EligibilityState:
        return EligibilityState(
            _validated_landmark_record_payload(self)["screening_eligibility"]["state"]
        )

    @property
    def origin_status(self) -> OriginStatus:
        return OriginStatus(_validated_landmark_record_payload(self)["origin"]["status"])

    @property
    def issue_at(self) -> datetime | None:
        value = _validated_landmark_record_payload(self)["origin"]["issue_at"]
        return None if value is None else _parse_time(value, name="record issue_at")

    @property
    def disposition(self) -> LandmarkDispositionV02:
        return LandmarkDispositionV02(_validated_landmark_record_payload(self)["disposition"])

    @property
    def admitted(self) -> bool:
        return bool(_validated_landmark_record_payload(self)["admitted"])

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_landmark_record_payload(self)["reason_codes"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_landmark_record_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    def canonical_json_bytes(self) -> bytes:
        _validated_landmark_record_payload(self)
        return bytes(self._canonical_bytes)


_LANDMARK_RECORD_KEYS: Final = {
    "admitted",
    "authority",
    "candidate",
    "disposition",
    "event_id",
    "foundation_origin_status",
    "frozen",
    "issue_time_cascade",
    "origin",
    "origin_bridge_sha256",
    "origin_row_sha256",
    "other_prospective_rules",
    "parent_event_cluster_id",
    "policy_sha256",
    "reason_codes",
    "schema_version",
    "screened_event_entry_sha256",
    "screening_eligibility",
    "screening_record_sha256",
    "snapshot_selection",
    "status",
}


def _validated_landmark_record_payload(
    record: FH1LandmarkRecordV02,
    *,
    replay_dependencies: bool = True,
) -> dict[str, Any]:
    payload = _strict_payload(
        record,
        exact_type=FH1LandmarkRecordV02,
        provenance=_LANDMARK_RECORD_PROVENANCE,
        digest_slot="_record_sha256",
        name="v0.2 landmark record",
    )
    _exact_keys(payload, set(_LANDMARK_RECORD_KEYS), name="v0.2 landmark record")
    if payload["schema_version"] != LANDMARK_RECORD_SCHEMA_VERSION:
        raise LandmarkRiskSetV02Error("unsupported v0.2 landmark-record schema")
    _checked_candidate_fields(payload, name="v0.2 landmark record")
    _identifier(payload["event_id"], name="landmark event id")
    _identifier(payload["parent_event_cluster_id"], name="landmark parent cluster id")
    for field in (
        "origin_bridge_sha256",
        "origin_row_sha256",
        "policy_sha256",
        "screened_event_entry_sha256",
        "screening_record_sha256",
    ):
        _sha256_hex(payload[field], name=field)
    eligibility = _validated_stage_wire(
        payload["screening_eligibility"],
        state_enum=EligibilityState,
        name="screening eligibility stage",
    )
    if AssessmentStatus(eligibility["status"]) is not AssessmentStatus.VALID:
        raise LandmarkRiskSetV02Error(
            "screening eligibility must be a valid mechanical bridge assessment"
        )
    eligibility_state = EligibilityState(eligibility["state"])
    try:
        foundation_status = OriginStatus(payload["foundation_origin_status"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error("foundation origin status is invalid") from exc
    origin = _validated_record_origin(
        payload["origin"],
        eligibility_state=eligibility_state,
        foundation_status=foundation_status,
    )
    snapshot = _validated_snapshot_stage(payload["snapshot_selection"])
    issue = _validated_stage_wire(
        payload["issue_time_cascade"],
        state_enum=IssueTimeCascadeState,
        name="issue-time cascade stage",
    )
    prospective = _validated_stage_wire(
        payload["other_prospective_rules"],
        state_enum=ProspectiveRulesState,
        name="other prospective-rules stage",
    )
    disposition = _derive_disposition_v02(
        eligibility_state=eligibility_state,
        foundation_status=foundation_status,
        origin_status=OriginStatus(origin["status"]),
        snapshot_stage=snapshot,
        issue_stage=issue,
        prospective_stage=prospective,
    )
    try:
        recorded_disposition = LandmarkDispositionV02(payload["disposition"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error("landmark disposition is invalid") from exc
    if recorded_disposition is not disposition:
        raise LandmarkRiskSetV02Error("landmark disposition drifted from exact state machine")
    admitted = _exact_bool(payload["admitted"], name="landmark admitted")
    if admitted is not (disposition is LandmarkDispositionV02.ADMITTED):
        raise LandmarkRiskSetV02Error("landmark admitted flag drifted")
    _reason_codes(payload["reason_codes"], name="landmark-record reasons")
    if replay_dependencies:
        screened_event = getattr(record, "_screened_event", None)
        origin_bridge = getattr(record, "_origin_bridge", None)
        policy = getattr(record, "_policy", None)
        eligibility_assessment = getattr(record, "_screening_eligibility_assessment", None)
        if type(screened_event) is not ScreenedEvent:
            raise LandmarkRiskSetV02Error("landmark record lacks its factory-bound screened event")
        if type(origin_bridge) is not FH1OriginEligibilityBridge:
            raise LandmarkRiskSetV02Error("landmark record lacks its factory-bound origin bridge")
        if type(policy) is not LandmarkCandidatePolicy:
            raise LandmarkRiskSetV02Error("landmark record lacks its factory-bound policy")
        if type(eligibility_assessment) is not ScreeningEligibilityAssessmentV02:
            raise LandmarkRiskSetV02Error(
                "landmark record lacks its factory-bound eligibility assessment"
            )
        regenerated = compose_landmark_record_v02(
            screened_event,
            origin_bridge,
            policy,
            screening_eligibility_assessment=eligibility_assessment,
            snapshot_selection_receipt=getattr(record, "_snapshot_selection_receipt", None),
            issue_time_cascade_assessment=getattr(record, "_issue_time_cascade_assessment", None),
            prospective_rules_assessment=getattr(record, "_prospective_rules_assessment", None),
        )
        if record._canonical_bytes != regenerated._canonical_bytes:
            raise LandmarkRiskSetV02Error(
                "landmark record differs from its factory-bound dependency replay"
            )
        if record._record_sha256 != regenerated._record_sha256:
            raise LandmarkRiskSetV02Error(
                "landmark record digest differs from its factory-bound dependency replay"
            )
    return payload


def _receipt_matches_record_dependencies(
    receipt: IssueTimeSnapshotSelectionReceiptV02,
    *,
    event: dict[str, str],
    eligibility_assessment: ScreeningEligibilityAssessmentV02,
    eligibility_payload: dict[str, Any],
) -> IssueTimeSnapshot:
    receipt_payload = _validated_snapshot_selection_payload(receipt)
    expected = {
        "as_of_issue_available_at": eligibility_payload["as_of_issue_available_at"],
        "as_of_issue_source_event_version_id": eligibility_payload[
            "as_of_issue_source_event_version_id"
        ],
        "as_of_issue_source_event_version_sha256": eligibility_payload[
            "as_of_issue_source_event_version_sha256"
        ],
        "eligibility_assessment_sha256": eligibility_assessment.assessment_sha256,
        "event_id": event["event_id"],
        "event_source_index_sha256": eligibility_payload["event_source_index_sha256"],
        "first_qualifying_source_event_version_sha256": eligibility_payload[
            "first_qualifying_source_event_version_sha256"
        ],
        "issue_at": eligibility_payload["issue_at"],
        "origin_bridge_sha256": eligibility_payload["origin_bridge_sha256"],
        "origin_row_sha256": eligibility_payload["origin_row_sha256"],
        "parent_event_cluster_id": event["parent_event_cluster_id"],
        "screened_event_entry_sha256": event["screened_event_entry_sha256"],
        "screening_record_sha256": event["screening_record_sha256"],
    }
    if any(receipt_payload[field] != value for field, value in expected.items()):
        raise LandmarkRiskSetV02Error("snapshot-selection receipt binding drifted")
    return receipt.snapshot


def compose_landmark_record_v02(
    screened_event: ScreenedEvent,
    origin_bridge: FH1OriginEligibilityBridge,
    policy: LandmarkCandidatePolicy,
    *,
    screening_eligibility_assessment: ScreeningEligibilityAssessmentV02,
    snapshot_selection_receipt: IssueTimeSnapshotSelectionReceiptV02 | None = None,
    issue_time_cascade_assessment: (
        IssueTimeCascadeAssessment | TechnicalAssessmentFailure | None
    ) = None,
    prospective_rules_assessment: (
        ProspectiveRulesAssessment | TechnicalAssessmentFailure | None
    ) = None,
) -> FH1LandmarkRecordV02:
    """Compose one exact v0.2 row without accepting a caller-built snapshot."""

    event = _screened_event_payload(screened_event)
    if type(screening_eligibility_assessment) is not ScreeningEligibilityAssessmentV02:
        raise TypeError(
            "screening_eligibility_assessment must have exact type "
            "ScreeningEligibilityAssessmentV02"
        )
    validate_screening_eligibility_assessment_v02(
        screening_eligibility_assessment, origin_bridge=origin_bridge
    )
    eligibility = _validated_screening_eligibility_payload(screening_eligibility_assessment)
    _, policy_sha = _policy_payload(policy)
    expected_event = {
        "event_id": eligibility["event_id"],
        "parent_event_cluster_id": eligibility["parent_event_cluster_id"],
        "screened_event_entry_sha256": eligibility["screened_event_entry_sha256"],
        "screening_record_sha256": eligibility["screening_record_sha256"],
    }
    if any(event[field] != value for field, value in expected_event.items()):
        raise LandmarkRiskSetV02Error("screened event and eligibility assessment disagree")
    state = EligibilityState(eligibility["state"])
    foundation = OriginStatus(eligibility["foundation_origin_status"])
    eligibility_reasons = tuple(eligibility["reason_codes"])
    requires_snapshot = state is EligibilityState.ELIGIBLE and foundation is OriginStatus.FOUND
    snapshot_stage = _snapshot_stage(snapshot_selection_receipt, required=requires_snapshot)
    origin = _record_origin(eligibility)
    snapshot_status = AssessmentStatus(snapshot_stage["status"])
    snapshot_reasons = (
        ("ISSUE_TIME_SNAPSHOT_SELECTION_RECEIPT_MISSING",)
        if requires_snapshot and snapshot_status is AssessmentStatus.MISSING
        else ()
    )
    if snapshot_status is AssessmentStatus.VALID:
        assert snapshot_selection_receipt is not None
        snapshot = _receipt_matches_record_dependencies(
            snapshot_selection_receipt,
            event=event,
            eligibility_assessment=screening_eligibility_assessment,
            eligibility_payload=eligibility,
        )
        issue_stage, issue_reasons = _resolve_v01_stage(
            issue_time_cascade_assessment,
            snapshot=snapshot,
            policy=policy,
            expected_type=IssueTimeCascadeAssessment,
            expected_stage=AssessmentStage.ISSUE_TIME_CASCADE,
            state_enum=IssueTimeCascadeState,
            name="issue-time cascade assessment",
        )
        issue_status = AssessmentStatus(issue_stage["status"])
        issue_state = (
            IssueTimeCascadeState(issue_stage["state"])
            if issue_status is AssessmentStatus.VALID
            else None
        )
        if issue_state is IssueTimeCascadeState.ABSENT:
            prospective_stage, prospective_reasons = _resolve_v01_stage(
                prospective_rules_assessment,
                snapshot=snapshot,
                policy=policy,
                expected_type=ProspectiveRulesAssessment,
                expected_stage=AssessmentStage.OTHER_PROSPECTIVE_RULES,
                state_enum=ProspectiveRulesState,
                name="other prospective-rules assessment",
            )
        else:
            if prospective_rules_assessment is not None:
                raise LandmarkRiskSetV02Error(
                    "prospective rules are accepted only after issue-time cascade ABSENT"
                )
            prospective_stage = _not_required_stage()
            prospective_reasons = ()
    else:
        if issue_time_cascade_assessment is not None or prospective_rules_assessment is not None:
            raise LandmarkRiskSetV02Error(
                "downstream assessments require a validated snapshot-selection receipt"
            )
        issue_stage = _not_required_stage()
        prospective_stage = _not_required_stage()
        issue_reasons = ()
        prospective_reasons = ()

    disposition = _derive_disposition_v02(
        eligibility_state=state,
        foundation_status=foundation,
        origin_status=OriginStatus(origin["status"]),
        snapshot_stage=snapshot_stage,
        issue_stage=issue_stage,
        prospective_stage=prospective_stage,
    )
    disposition_reason = {
        LandmarkDispositionV02.ADMITTED: (
            "ELIGIBLE_FOUND_SNAPSHOT_SELECTED_CASCADE_ABSENT_RULES_PASS"
        ),
        LandmarkDispositionV02.EXCLUDED_PREVALENT_CASCADE: ("ISSUE_TIME_CASCADE_PRESENT"),
        LandmarkDispositionV02.LANDMARK_STATE_UNKNOWN_HOLD: (
            "ISSUE_TIME_CASCADE_SCIENTIFIC_UNKNOWN_HOLD"
        ),
        LandmarkDispositionV02.ORIGIN_UNKNOWN_HOLD: "ORIGIN_SCIENTIFIC_UNKNOWN_HOLD",
        LandmarkDispositionV02.OTHER_PROSPECTIVE_RULE_FAILED: ("OTHER_PROSPECTIVE_RULE_FAILED"),
        LandmarkDispositionV02.OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD: (
            "OTHER_PROSPECTIVE_RULE_SCIENTIFIC_UNKNOWN_HOLD"
        ),
        LandmarkDispositionV02.SCREENED_ELIGIBILITY_UNKNOWN: (
            "SCREENING_ELIGIBILITY_SCIENTIFIC_UNKNOWN"
        ),
        LandmarkDispositionV02.SCREENED_INELIGIBLE: "SCREENED_INELIGIBLE",
        LandmarkDispositionV02.TECHNICAL_HOLD: "TECHNICAL_INPUT_MISSING_OR_INVALID_HOLD",
    }[disposition]
    reasons = sorted(
        {
            *eligibility_reasons,
            *snapshot_reasons,
            *issue_reasons,
            *prospective_reasons,
            *_PERSISTENT_REASONS,
            disposition_reason,
        }
    )
    if len(reasons) > MAX_REASON_CODES + len(_PERSISTENT_REASONS):
        raise LandmarkRiskSetV02Error("combined landmark reason-code cap exceeded")
    payload = {
        "admitted": disposition is LandmarkDispositionV02.ADMITTED,
        "authority": dict(_AUTHORITY),
        "candidate": True,
        "disposition": disposition.value,
        "event_id": event["event_id"],
        "foundation_origin_status": foundation.value,
        "frozen": False,
        "issue_time_cascade": issue_stage,
        "origin": origin,
        "origin_bridge_sha256": eligibility["origin_bridge_sha256"],
        "origin_row_sha256": eligibility["origin_row_sha256"],
        "other_prospective_rules": prospective_stage,
        "parent_event_cluster_id": event["parent_event_cluster_id"],
        "policy_sha256": policy_sha,
        "reason_codes": reasons,
        "schema_version": LANDMARK_RECORD_SCHEMA_VERSION,
        "screened_event_entry_sha256": event["screened_event_entry_sha256"],
        "screening_eligibility": _valid_stage(
            artifact_sha256=screening_eligibility_assessment.assessment_sha256,
            state=state,
        ),
        "screening_record_sha256": event["screening_record_sha256"],
        "snapshot_selection": snapshot_stage,
        "status": CANDIDATE_STATUS,
    }
    record = _seal(
        FH1LandmarkRecordV02,
        payload,
        digest_slot="_record_sha256",
        provenance=_LANDMARK_RECORD_PROVENANCE,
        attachments={
            "_issue_time_cascade_assessment": issue_time_cascade_assessment,
            "_origin_bridge": origin_bridge,
            "_policy": policy,
            "_prospective_rules_assessment": prospective_rules_assessment,
            "_screened_event": screened_event,
            "_screening_eligibility_assessment": screening_eligibility_assessment,
            "_snapshot_selection_receipt": snapshot_selection_receipt,
        },
    )
    _validated_landmark_record_payload(record, replay_dependencies=False)
    return record


def validate_landmark_record_v02(
    record: FH1LandmarkRecordV02,
    *,
    screened_event: ScreenedEvent,
    origin_bridge: FH1OriginEligibilityBridge,
    policy: LandmarkCandidatePolicy,
    screening_eligibility_assessment: ScreeningEligibilityAssessmentV02,
    snapshot_selection_receipt: IssueTimeSnapshotSelectionReceiptV02 | None = None,
    issue_time_cascade_assessment: (
        IssueTimeCascadeAssessment | TechnicalAssessmentFailure | None
    ) = None,
    prospective_rules_assessment: (
        ProspectiveRulesAssessment | TechnicalAssessmentFailure | None
    ) = None,
) -> bool:
    _validated_landmark_record_payload(record)
    regenerated = compose_landmark_record_v02(
        screened_event,
        origin_bridge,
        policy,
        screening_eligibility_assessment=screening_eligibility_assessment,
        snapshot_selection_receipt=snapshot_selection_receipt,
        issue_time_cascade_assessment=issue_time_cascade_assessment,
        prospective_rules_assessment=prospective_rules_assessment,
    )
    if record._canonical_bytes != regenerated._canonical_bytes:
        raise LandmarkRiskSetV02Error("landmark record differs from deterministic replay")
    if record._record_sha256 != regenerated._record_sha256:
        raise LandmarkRiskSetV02Error("landmark record digest differs from replay")
    return True


def _screened_manifest_payload(
    manifest: ScreenedEventManifest,
) -> tuple[dict[str, Any], str]:
    if type(manifest) is not ScreenedEventManifest:
        raise TypeError("screened_event_manifest must have exact type ScreenedEventManifest")
    payload, raw = _wire(manifest, name="v0.1 screened-event manifest")
    digest = _sha256(raw)
    if manifest.manifest_sha256 != digest:
        raise LandmarkRiskSetV02Error("screened-event manifest digest binding drifted")
    _require_keys(payload, {"events"}, name="screened-event manifest")
    if type(payload["events"]) is not list or not payload["events"]:
        raise LandmarkRiskSetV02Error("screened-event manifest roster is invalid")
    return payload, digest


def _landmark_manifest_row(record: FH1LandmarkRecordV02) -> dict[str, Any]:
    payload = _validated_landmark_record_payload(record)
    return {
        "admitted": payload["admitted"],
        "disposition": payload["disposition"],
        "eligibility_state": payload["screening_eligibility"]["state"],
        "eligibility_status": payload["screening_eligibility"]["status"],
        "event_id": payload["event_id"],
        "foundation_origin_status": payload["foundation_origin_status"],
        "issue_at": payload["origin"]["issue_at"],
        "issue_time_cascade_state": payload["issue_time_cascade"]["state"],
        "issue_time_cascade_status": payload["issue_time_cascade"]["status"],
        "landmark_record_sha256": record.record_sha256,
        "origin_status": payload["origin"]["status"],
        "parent_event_cluster_id": payload["parent_event_cluster_id"],
        "prospective_rules_state": payload["other_prospective_rules"]["state"],
        "prospective_rules_status": payload["other_prospective_rules"]["status"],
        "snapshot_selection_status": payload["snapshot_selection"]["status"],
    }


_MANIFEST_ROW_KEYS: Final = {
    "admitted",
    "disposition",
    "eligibility_state",
    "eligibility_status",
    "event_id",
    "foundation_origin_status",
    "issue_at",
    "issue_time_cascade_state",
    "issue_time_cascade_status",
    "landmark_record_sha256",
    "origin_status",
    "parent_event_cluster_id",
    "prospective_rules_state",
    "prospective_rules_status",
    "snapshot_selection_status",
}


def _manifest_stage(
    *, status_value: object, state_value: object, state_enum: type[StrEnum], name: str
) -> dict[str, Any]:
    try:
        status = AssessmentStatus(status_value)
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error(f"{name} status is invalid") from exc
    if status is AssessmentStatus.VALID:
        try:
            state = state_enum(state_value).value
        except (TypeError, ValueError) as exc:
            raise LandmarkRiskSetV02Error(f"{name} state is invalid") from exc
    else:
        if state_value is not None:
            raise LandmarkRiskSetV02Error(f"non-valid {name} cannot carry state")
        state = None
    return {
        "artifact_sha256": ("0" * 64 if status is AssessmentStatus.VALID else None),
        "state": state,
        "status": status.value,
    }


def _validated_manifest_row(value: object) -> dict[str, Any]:
    row = _exact_keys(value, set(_MANIFEST_ROW_KEYS), name="v0.2 manifest row")
    _identifier(row["event_id"], name="manifest event id")
    _identifier(row["parent_event_cluster_id"], name="manifest parent cluster id")
    _sha256_hex(row["landmark_record_sha256"], name="landmark-record digest")
    try:
        foundation = OriginStatus(row["foundation_origin_status"])
        origin = OriginStatus(row["origin_status"])
        eligibility_state = EligibilityState(row["eligibility_state"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error("manifest scientific state is invalid") from exc
    if AssessmentStatus(row["eligibility_status"]) is not AssessmentStatus.VALID:
        raise LandmarkRiskSetV02Error("manifest screening eligibility must be VALID")
    try:
        snapshot_status = AssessmentStatus(row["snapshot_selection_status"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error("manifest snapshot status is invalid") from exc
    if snapshot_status is AssessmentStatus.INVALID:
        raise LandmarkRiskSetV02Error("invalid snapshot artifact cannot enter manifest")
    issue = _manifest_stage(
        status_value=row["issue_time_cascade_status"],
        state_value=row["issue_time_cascade_state"],
        state_enum=IssueTimeCascadeState,
        name="manifest issue-time cascade",
    )
    prospective = _manifest_stage(
        status_value=row["prospective_rules_status"],
        state_value=row["prospective_rules_state"],
        state_enum=ProspectiveRulesState,
        name="manifest prospective rules",
    )
    snapshot = {
        "artifact_sha256": "0" * 64 if snapshot_status is AssessmentStatus.VALID else None,
        "snapshot_sha256": "0" * 64 if snapshot_status is AssessmentStatus.VALID else None,
        "status": snapshot_status.value,
    }
    expected = _derive_disposition_v02(
        eligibility_state=eligibility_state,
        foundation_status=foundation,
        origin_status=origin,
        snapshot_stage=snapshot,
        issue_stage=issue,
        prospective_stage=prospective,
    )
    try:
        disposition = LandmarkDispositionV02(row["disposition"])
    except (TypeError, ValueError) as exc:
        raise LandmarkRiskSetV02Error("manifest disposition is invalid") from exc
    if disposition is not expected:
        raise LandmarkRiskSetV02Error("manifest disposition drifted from exact state machine")
    admitted = _exact_bool(row["admitted"], name="manifest admitted")
    if admitted is not (disposition is LandmarkDispositionV02.ADMITTED):
        raise LandmarkRiskSetV02Error("manifest admitted flag drifted")
    if origin is OriginStatus.FOUND:
        _parse_time(row["issue_at"], name="manifest issue_at")
    elif row["issue_at"] is not None:
        raise LandmarkRiskSetV02Error("non-FOUND manifest row carries issue_at")
    return row


def _manifest_counts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    eligibility_counts = {state.value: 0 for state in EligibilityState}
    foundation_counts = {status.value: 0 for status in OriginStatus}
    origin_counts = {status.value: 0 for status in OriginStatus}
    snapshot_counts = {status.value: 0 for status in AssessmentStatus}
    issue_status_counts = {status.value: 0 for status in AssessmentStatus}
    prospective_status_counts = {status.value: 0 for status in AssessmentStatus}
    issue_state_counts = {state.value: 0 for state in IssueTimeCascadeState}
    prospective_state_counts = {state.value: 0 for state in ProspectiveRulesState}
    disposition_counts = {state.value: 0 for state in LandmarkDispositionV02}
    admitted_rows: list[dict[str, Any]] = []
    for row in rows:
        eligibility_counts[row["eligibility_state"]] += 1
        foundation_counts[row["foundation_origin_status"]] += 1
        origin_counts[row["origin_status"]] += 1
        snapshot_counts[row["snapshot_selection_status"]] += 1
        issue_status_counts[row["issue_time_cascade_status"]] += 1
        prospective_status_counts[row["prospective_rules_status"]] += 1
        disposition_counts[row["disposition"]] += 1
        if row["issue_time_cascade_status"] == AssessmentStatus.VALID.value:
            issue_state_counts[row["issue_time_cascade_state"]] += 1
        if row["prospective_rules_status"] == AssessmentStatus.VALID.value:
            prospective_state_counts[row["prospective_rules_state"]] += 1
        if row["admitted"]:
            admitted_rows.append(row)
    return {
        "disposition_counts": disposition_counts,
        "eligibility_state_counts": eligibility_counts,
        "foundation_origin_status_counts": foundation_counts,
        "issue_time_cascade_state_counts": issue_state_counts,
        "issue_time_cascade_status_counts": issue_status_counts,
        "origin_status_counts": origin_counts,
        "primary_risk_set_event_count": len(admitted_rows),
        "primary_risk_set_parent_event_cluster_count": len(
            {row["parent_event_cluster_id"] for row in admitted_rows}
        ),
        "prospective_rules_state_counts": prospective_state_counts,
        "prospective_rules_status_counts": prospective_status_counts,
        "screened_event_count": len(rows),
        "screened_parent_event_cluster_count": len(
            {row["parent_event_cluster_id"] for row in rows}
        ),
        "snapshot_selection_status_counts": snapshot_counts,
        "technical_hold_event_count": disposition_counts[
            LandmarkDispositionV02.TECHNICAL_HOLD.value
        ],
    }


def _validate_count_tree(observed: object, expected: object, *, name: str) -> None:
    if type(expected) is dict:
        if type(observed) is not dict or set(observed) != set(expected):
            raise LandmarkRiskSetV02Error(f"{name} has an unexpected schema")
        for key, value in expected.items():
            _validate_count_tree(observed[key], value, name=f"{name}.{key}")
        return
    if type(observed) is not int or observed != expected:
        raise LandmarkRiskSetV02Error(f"{name} count drifted")


class FH1LandmarkManifestV02(_FactoryArtifact):
    """Exact one-row-per-screened-event v0.2 accounting manifest."""

    __slots__ = (
        "_canonical_bytes",
        "_manifest_sha256",
        "_origin_bridge",
        "_policy",
        "_provenance",
        "_records",
        "_screened_event_manifest",
    )

    @property
    def manifest_sha256(self) -> str:
        _validated_landmark_manifest_payload(self)
        return self._manifest_sha256

    @property
    def event_ids(self) -> tuple[str, ...]:
        return tuple(row["event_id"] for row in _validated_landmark_manifest_payload(self)["rows"])

    @property
    def counts(self) -> dict[str, Any]:
        return json.loads(json.dumps(_validated_landmark_manifest_payload(self)["counts"]))

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_landmark_manifest_payload(self)["reason_codes"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_landmark_manifest_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    def canonical_json_bytes(self) -> bytes:
        _validated_landmark_manifest_payload(self)
        return bytes(self._canonical_bytes)


_LANDMARK_MANIFEST_KEYS: Final = {
    "authority",
    "candidate",
    "counts",
    "frozen",
    "origin_bridge_sha256",
    "policy_sha256",
    "reason_codes",
    "rows",
    "schema_version",
    "screened_event_manifest_sha256",
    "status",
}


def _validated_landmark_manifest_payload(
    manifest: FH1LandmarkManifestV02,
    *,
    replay_dependencies: bool = True,
) -> dict[str, Any]:
    payload = _strict_payload(
        manifest,
        exact_type=FH1LandmarkManifestV02,
        provenance=_LANDMARK_MANIFEST_PROVENANCE,
        digest_slot="_manifest_sha256",
        name="v0.2 landmark manifest",
    )
    _exact_keys(payload, set(_LANDMARK_MANIFEST_KEYS), name="v0.2 landmark manifest")
    if payload["schema_version"] != LANDMARK_MANIFEST_SCHEMA_VERSION:
        raise LandmarkRiskSetV02Error("unsupported v0.2 landmark-manifest schema")
    _checked_candidate_fields(payload, name="v0.2 landmark manifest")
    for field in (
        "origin_bridge_sha256",
        "policy_sha256",
        "screened_event_manifest_sha256",
    ):
        _sha256_hex(payload[field], name=field)
    values = payload["rows"]
    if type(values) is not list or not values or len(values) > MAX_SCREENED_EVENTS:
        raise LandmarkRiskSetV02Error("landmark manifest rows must be non-empty and bounded")
    rows = [_validated_manifest_row(row) for row in values]
    if rows != sorted(rows, key=lambda row: row["event_id"]):
        raise LandmarkRiskSetV02Error("landmark manifest rows are not canonical")
    if len({row["event_id"] for row in rows}) != len(rows):
        raise LandmarkRiskSetV02Error("landmark manifest contains duplicate events")
    expected_counts = _manifest_counts(rows)
    _validate_count_tree(payload["counts"], expected_counts, name="manifest counts")
    if sum(expected_counts["eligibility_state_counts"].values()) != len(rows):
        raise LandmarkRiskSetV02Error("eligibility accounting identity failed")
    if sum(expected_counts["foundation_origin_status_counts"].values()) != len(rows):
        raise LandmarkRiskSetV02Error("foundation-origin accounting identity failed")
    if sum(expected_counts["origin_status_counts"].values()) != len(rows):
        raise LandmarkRiskSetV02Error("record-origin accounting identity failed")
    if sum(expected_counts["snapshot_selection_status_counts"].values()) != len(rows):
        raise LandmarkRiskSetV02Error("snapshot-selection accounting identity failed")
    if sum(expected_counts["disposition_counts"].values()) != len(rows):
        raise LandmarkRiskSetV02Error("disposition accounting identity failed")
    if (
        expected_counts["primary_risk_set_event_count"]
        != expected_counts["disposition_counts"][LandmarkDispositionV02.ADMITTED.value]
    ):
        raise LandmarkRiskSetV02Error("primary risk-set accounting identity failed")
    _reason_codes(payload["reason_codes"], name="landmark-manifest reasons", persistent_only=True)
    if replay_dependencies:
        screened_manifest = getattr(manifest, "_screened_event_manifest", None)
        origin_bridge = getattr(manifest, "_origin_bridge", None)
        policy = getattr(manifest, "_policy", None)
        records = getattr(manifest, "_records", None)
        if type(screened_manifest) is not ScreenedEventManifest:
            raise LandmarkRiskSetV02Error(
                "landmark manifest lacks its factory-bound screened-event manifest"
            )
        if type(origin_bridge) is not FH1OriginEligibilityBridge:
            raise LandmarkRiskSetV02Error("landmark manifest lacks its factory-bound origin bridge")
        if type(policy) is not LandmarkCandidatePolicy:
            raise LandmarkRiskSetV02Error("landmark manifest lacks its factory-bound policy")
        if type(records) is not tuple:
            raise LandmarkRiskSetV02Error("landmark manifest lacks its factory-bound record roster")
        regenerated = build_landmark_manifest_v02(
            screened_manifest,
            origin_bridge,
            policy,
            records,
        )
        if manifest._canonical_bytes != regenerated._canonical_bytes:
            raise LandmarkRiskSetV02Error(
                "landmark manifest differs from its factory-bound dependency replay"
            )
        if manifest._manifest_sha256 != regenerated._manifest_sha256:
            raise LandmarkRiskSetV02Error(
                "landmark manifest digest differs from its factory-bound dependency replay"
            )
    return payload


def build_landmark_manifest_v02(
    screened_event_manifest: ScreenedEventManifest,
    origin_bridge: FH1OriginEligibilityBridge,
    policy: LandmarkCandidatePolicy,
    records: tuple[FH1LandmarkRecordV02, ...],
) -> FH1LandmarkManifestV02:
    screened, screened_sha = _screened_manifest_payload(screened_event_manifest)
    bridge, bridge_sha = _origin_bridge_payload(origin_bridge)
    _, policy_sha = _policy_payload(policy)
    if type(records) is not tuple:
        raise TypeError("records must be an immutable tuple")
    if not records or len(records) > MAX_SCREENED_EVENTS:
        raise LandmarkRiskSetV02Error("landmark record roster must be non-empty and bounded")
    if any(type(record) is not FH1LandmarkRecordV02 for record in records):
        raise TypeError("records must contain exact FH1LandmarkRecordV02 instances")
    record_payloads = [_validated_landmark_record_payload(record) for record in records]
    if len({row["event_id"] for row in record_payloads}) != len(record_payloads):
        raise LandmarkRiskSetV02Error("landmark record roster contains duplicate events")
    screened_by_id = {row["event_id"]: row for row in screened["events"]}
    bridge_by_id: dict[str, dict[str, Any]] = {}
    for row in bridge["rows"]:
        normalized = _normalized_origin_row(row)
        event_id = normalized["event_id"]
        if event_id in bridge_by_id:
            raise LandmarkRiskSetV02Error("origin bridge contains duplicate event rows")
        bridge_by_id[event_id] = normalized
    record_ids = {row["event_id"] for row in record_payloads}
    if record_ids != set(screened_by_id) or record_ids != set(bridge_by_id):
        raise LandmarkRiskSetV02Error(
            "v0.2 records must exactly cover both screened and origin-bridge rosters"
        )
    for record_payload in record_payloads:
        event_id = record_payload["event_id"]
        screened_row = screened_by_id[event_id]
        bridge_row = bridge_by_id[event_id]
        raw_bridge_row = {
            key: value for key, value in bridge_row.items() if not key.startswith("_derived_")
        }
        expected = {
            "origin_bridge_sha256": bridge_sha,
            "origin_row_sha256": _sha256(_canonical_bytes(raw_bridge_row)),
            "parent_event_cluster_id": screened_row["parent_event_cluster_id"],
            "policy_sha256": policy_sha,
            "screened_event_entry_sha256": ScreenedEvent(
                event_id=screened_row["event_id"],
                parent_event_cluster_id=screened_row["parent_event_cluster_id"],
                screening_record_sha256=screened_row["screening_record_sha256"],
            ).entry_sha256,
            "screening_record_sha256": screened_row["screening_record_sha256"],
        }
        if any(record_payload[field] != value for field, value in expected.items()):
            raise LandmarkRiskSetV02Error("landmark record dependency binding drifted")
        if bridge_row["parent_event_cluster_id"] != screened_row["parent_event_cluster_id"]:
            raise LandmarkRiskSetV02Error("origin and screened parent clusters disagree")
        if bridge_row["screening_record_sha256"] != screened_row["screening_record_sha256"]:
            raise LandmarkRiskSetV02Error("origin and screened record digests disagree")
    rows = sorted(
        (_landmark_manifest_row(record) for record in records),
        key=lambda row: row["event_id"],
    )
    payload = {
        "authority": dict(_AUTHORITY),
        "candidate": True,
        "counts": _manifest_counts(rows),
        "frozen": False,
        "origin_bridge_sha256": bridge_sha,
        "policy_sha256": policy_sha,
        "reason_codes": list(_PERSISTENT_REASONS),
        "rows": rows,
        "schema_version": LANDMARK_MANIFEST_SCHEMA_VERSION,
        "screened_event_manifest_sha256": screened_sha,
        "status": CANDIDATE_STATUS,
    }
    manifest = _seal(
        FH1LandmarkManifestV02,
        payload,
        digest_slot="_manifest_sha256",
        provenance=_LANDMARK_MANIFEST_PROVENANCE,
        attachments={
            "_origin_bridge": origin_bridge,
            "_policy": policy,
            "_records": records,
            "_screened_event_manifest": screened_event_manifest,
        },
    )
    _validated_landmark_manifest_payload(manifest, replay_dependencies=False)
    return manifest


def validate_landmark_manifest_v02(
    manifest: FH1LandmarkManifestV02,
    *,
    screened_event_manifest: ScreenedEventManifest,
    origin_bridge: FH1OriginEligibilityBridge,
    policy: LandmarkCandidatePolicy,
    records: tuple[FH1LandmarkRecordV02, ...],
) -> bool:
    _validated_landmark_manifest_payload(manifest)
    regenerated = build_landmark_manifest_v02(
        screened_event_manifest, origin_bridge, policy, records
    )
    if manifest._canonical_bytes != regenerated._canonical_bytes:
        raise LandmarkRiskSetV02Error("landmark manifest differs from deterministic replay")
    if manifest._manifest_sha256 != regenerated._manifest_sha256:
        raise LandmarkRiskSetV02Error("landmark manifest digest differs from replay")
    return True


__all__ = [
    "CANDIDATE_STATUS",
    "FH1LandmarkManifestV02",
    "FH1LandmarkRecordV02",
    "IssueTimeSnapshotSelectionReceiptV02",
    "LANDMARK_MANIFEST_SCHEMA_VERSION",
    "LANDMARK_RECORD_SCHEMA_VERSION",
    "LandmarkDispositionV02",
    "LandmarkRiskSetV02Error",
    "SCREENING_ELIGIBILITY_SCHEMA_VERSION",
    "SNAPSHOT_SELECTION_SCHEMA_VERSION",
    "ScreeningEligibilityAssessmentV02",
    "build_issue_time_snapshot_selection_receipt_v02",
    "build_landmark_manifest_v02",
    "compose_landmark_record_v02",
    "issue_screening_eligibility_assessment_v02",
    "validate_issue_time_snapshot_selection_receipt_v02",
    "validate_landmark_manifest_v02",
    "validate_landmark_record_v02",
    "validate_screening_eligibility_assessment_v02",
]
