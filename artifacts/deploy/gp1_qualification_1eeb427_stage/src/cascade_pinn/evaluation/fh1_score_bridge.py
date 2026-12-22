"""Fail-closed bridge from admitted F-H1 events to diagnostic Brier scores.

The bridge is intentionally non-authorizing.  It seals an immutable algorithmic
repeat roster, binds one recomputed follow-up endpoint to every admitted
issue-time landmark, and requires one paired probability result for every
admitted-event/repeat cell.  ``UNKNOWN`` endpoints remain in every accounting
denominator and prevent Brier-score materialization; they are never dropped as
complete cases.

Only when the complete endpoint roster is binary does this module materialize a
descriptive parent-event-cluster Brier diagnostic.  Algorithmic repeats are
averaged within events, events are averaged within parent clusters, and parent
clusters are averaged within each city.  City-specific rows remain primary;
the provisional equal-city cross-city summary cannot override them.  No
confidence interval, hypothesis test, or scientific-use authorization is
created here.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

from .fh1_landmark_risk_set import (
    EligibilityAssessment,
    FH1LandmarkManifest,
    FH1LandmarkRecord,
    IssueTimeCascadeAssessment,
    IssueTimeSnapshot,
    LandmarkCandidatePolicy,
    LandmarkDisposition,
    ProspectiveRulesAssessment,
    ScreenedEvent,
    ScreenedEventManifest,
    TechnicalAssessmentFailure,
    validate_landmark_manifest,
    validate_landmark_record,
)
from .paired_inference import FH1_BRIER_METRIC_DEFINITION_RECORD
from .spillback_endpoint import (
    EndpointState,
    EvidenceFamilyRegistry,
    MovementSpillbackGraph,
    SealedEventOrigin,
    SpillbackEndpointAssessment,
    SpillbackEndpointParameters,
    SpillbackEvidence,
    validate_spillback_assessment,
)

REPEAT_ROSTER_SCHEMA_VERSION: Final = "FH1-FROZEN-ALGORITHMIC-REPEAT-ROSTER-v0.1"
SCORE_DESIGN_SCHEMA_VERSION: Final = "FH1-BRIER-SCORE-DESIGN-v0.1"
PROBABILITY_RESULT_SCHEMA_VERSION: Final = "FH1-PROBABILITY-RESULT-v0.1"
ENDPOINT_BINDING_SCHEMA_VERSION: Final = "FH1-ADMITTED-ENDPOINT-BINDING-v0.1"
PAIRED_PROBABILITY_SCHEMA_VERSION: Final = "FH1-PAIRED-PROBABILITY-RECORD-v0.1"
SCORE_BRIDGE_MANIFEST_SCHEMA_VERSION: Final = "FH1-SCORE-BRIDGE-MANIFEST-v0.1"
CLUSTER_BRIER_SCHEMA_VERSION: Final = "FH1-PARENT-CLUSTER-BRIER-DIAGNOSTIC-v0.1"

ARTIFACT_PURPOSE: Final = "VERIFIER_ONLY_NON_AUTHORIZING_DIAGNOSTIC"
FAILED_BRIER_SCORE_BINARY64_HEX: Final = "0x1.0000000000000p+0"
MAX_REPEATS: Final = 10_000
MAX_LANDMARK_MASTER_EVENTS: Final = 25_000
MAX_ADMITTED_EVENTS: Final = 25_000
MAX_PAIRED_RECORDS: Final = 25_000
MAX_SCORE_BRIDGE_MANIFEST_CANONICAL_BYTES: Final = 64 * 1024 * 1024

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_PERSISTENT_REASON_CODES: Final = (
    "CITY_MAPPING_EXTERNAL_BINDING_NOT_VERIFIED",
    "COMMON_INFORMATION_REGIME_EXTERNAL_PROVENANCE_NOT_VERIFIED",
    "CROSS_CITY_POOLING_RULE_NOT_FROZEN",
    "ENDPOINT_EVIDENCE_PROVENANCE_NOT_EXTERNALLY_VERIFIED",
    "ENDPOINT_PARAMETERS_DRAFT_CANDIDATE_NOT_FROZEN",
    "EPISODE_COLLAPSE_RULE_CONFIRMATORY_FREEZE_NOT_EXTERNALLY_VERIFIED",
    "FAILED_SCORE_CONFIRMATORY_FREEZE_NOT_EXTERNALLY_VERIFIED",
    "GOVERNANCE_UNKNOWN_RULE_NOT_HARMONIZED",
    "LANDMARK_RISK_SET_EXTERNAL_FREEZE_NOT_VERIFIED",
    "METHOD_PAIR_CONFIRMATORY_FREEZE_NOT_EXTERNALLY_VERIFIED",
    "PARENT_EVENT_CLUSTER_ASSIGNMENT_NOT_EXTERNALLY_VERIFIED",
    "PREDICTION_ISSUANCE_TIME_EXTERNAL_AUTHENTICITY_NOT_VERIFIED",
    "PREDICTION_PROVENANCE_NOT_EXTERNALLY_VERIFIED",
    "REPEAT_ESTIMAND_SEMANTICS_DRAFT_NOT_FROZEN",
    "REPEAT_ROSTER_CONFIRMATORY_FREEZE_NOT_EXTERNALLY_VERIFIED",
    "RESEARCH_AND_CONFIRMATORY_USE_NOT_AUTHORIZED",
    "SCREENED_MASTER_ROSTER_EXTERNAL_COMPLETENESS_NOT_VERIFIED",
    "UNCERTAINTY_INFERENCE_NOT_IMPLEMENTED",
    "UNKNOWN_ENDPOINT_PARTIAL_IDENTIFICATION_NOT_IMPLEMENTED",
)
_AUTHORITY_FLAGS: Final = MappingProxyType(
    {
        "confirmatory_use_authorized": False,
        "city_mapping_external_binding_verified": False,
        "endpoint_adjudication_externally_verified": False,
        "episode_collapse_rule_confirmatory_freeze_verified": False,
        "formal_score_established": False,
        "method_pair_confirmatory_freeze_verified": False,
        "parent_event_cluster_assignment_verified": False,
        "prediction_provenance_externally_verified": False,
        "prediction_time_external_authenticity_verified": False,
        "repeat_estimand_semantics_confirmatory_freeze_verified": False,
        "repeat_roster_confirmatory_freeze_verified": False,
        "research_authorized": False,
        "research_use_authorized": False,
        "screened_master_roster_external_completeness_verified": False,
        "scientific_claim_established": False,
        "uncertainty_inference_authorized": False,
    }
)

_REPEAT_ROSTER_PROVENANCE = object()
_SCORE_DESIGN_PROVENANCE = object()
_PROBABILITY_RESULT_PROVENANCE = object()
_ENDPOINT_BINDING_PROVENANCE = object()
_PAIRED_PROBABILITY_PROVENANCE = object()
_SCORE_BRIDGE_MANIFEST_PROVENANCE = object()
_CLUSTER_BRIER_PROVENANCE = object()


class FH1ScoreBridgeError(ValueError):
    """Raised whenever an F-H1 score-bridge artifact fails closed."""


class _ExplicitState(StrEnum):
    def __bool__(self) -> bool:
        raise TypeError(f"{type(self).__name__} has no implicit truth value")


class ProbabilityResultStatus(_ExplicitState):
    VALID = "VALID"
    FAILED = "FAILED"


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise FH1ScoreBridgeError(f"{name} is not a safe identifier")
    return value


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise FH1ScoreBridgeError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact Boolean")
    return value


def _exact_int(value: object, *, name: str, minimum: int, maximum: int) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if not minimum <= value <= maximum:
        raise FH1ScoreBridgeError(f"{name} must lie in [{minimum}, {maximum}]")
    return value


def _aware_utc(value: object, *, name: str) -> datetime:
    if type(value) is not datetime:
        raise TypeError(f"{name} must be an exact datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise FH1ScoreBridgeError(f"{name} must be timezone-aware")
    return value.astimezone(UTC)


def _time_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object, *, name: str) -> datetime:
    if type(value) is not str or not value.endswith("Z"):
        raise FH1ScoreBridgeError(f"{name} is not a canonical UTC timestamp")
    try:
        parsed = datetime.fromisoformat(f"{value[:-1]}+00:00")
    except ValueError as exc:
        raise FH1ScoreBridgeError(f"{name} is not a canonical UTC timestamp") from exc
    if _time_text(parsed) != value:
        raise FH1ScoreBridgeError(f"{name} is not a canonical UTC timestamp")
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
        raise FH1ScoreBridgeError(f"{name} has an unexpected schema")
    return payload


def _canonical_finite_binary64_hex(
    value: object,
    *,
    name: str,
    minimum: float | None = None,
    maximum: float | None = None,
    reject_negative_zero: bool = False,
) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    try:
        parsed = float.fromhex(value)
    except ValueError as exc:
        raise FH1ScoreBridgeError(f"{name} is not binary64 hexadecimal text") from exc
    if not math.isfinite(parsed) or parsed.hex() != value:
        raise FH1ScoreBridgeError(f"{name} must be canonical finite binary64 hexadecimal text")
    if reject_negative_zero and parsed == 0.0 and math.copysign(1.0, parsed) < 0.0:
        raise FH1ScoreBridgeError(f"{name} cannot be negative zero")
    if minimum is not None and parsed < minimum:
        raise FH1ScoreBridgeError(f"{name} is below its lower bound")
    if maximum is not None and parsed > maximum:
        raise FH1ScoreBridgeError(f"{name} exceeds its upper bound")
    return value


def canonical_probability_binary64_hex(value: float) -> str:
    """Return the only accepted wire representation of a binary64 probability."""

    if type(value) is not float:
        raise TypeError("probability must be an exact float")
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise FH1ScoreBridgeError("probability must be finite and lie in [0, 1]")
    if value == 0.0 and math.copysign(1.0, value) < 0.0:
        raise FH1ScoreBridgeError("probability cannot be negative zero")
    return value.hex()


def _checked_envelope(payload: dict[str, Any], *, name: str) -> None:
    if payload["purpose"] != ARTIFACT_PURPOSE:
        raise FH1ScoreBridgeError(f"{name} purpose drifted")
    reasons = payload["reason_codes"]
    if type(reasons) is not list:
        raise FH1ScoreBridgeError(f"{name} reason codes must be an array")
    checked = [_identifier(value, name=f"{name} reason code") for value in reasons]
    if checked != list(_PERSISTENT_REASON_CODES):
        raise FH1ScoreBridgeError(f"{name} persistent limitations drifted")
    authority = _exact_keys(payload["authority"], set(_AUTHORITY_FLAGS), name=f"{name} authority")
    if any(type(value) is not bool for value in authority.values()):
        raise FH1ScoreBridgeError(f"{name} authority flags must be exact Booleans")
    if authority != dict(_AUTHORITY_FLAGS):
        raise FH1ScoreBridgeError(f"{name} authority flags must all remain false")


def _artifact_payload(
    artifact: object,
    *,
    exact_type: type,
    provenance: object,
    digest_slot: str,
    name: str,
    maximum_canonical_bytes: int | None = None,
) -> dict[str, Any]:
    if type(artifact) is not exact_type:
        raise TypeError(f"{name} must have exact type {exact_type.__name__}")
    if getattr(artifact, "_provenance", None) is not provenance:
        raise FH1ScoreBridgeError(f"{name} was not factory-issued")
    raw = getattr(artifact, "_canonical_bytes", None)
    digest = getattr(artifact, digest_slot, None)
    if type(raw) is not bytes or type(digest) is not str:
        raise FH1ScoreBridgeError(f"{name} sealed bytes and digest disagree")
    if maximum_canonical_bytes is not None and len(raw) > maximum_canonical_bytes:
        raise FH1ScoreBridgeError(f"{name} canonical byte cap exceeded")
    if _sha256(raw) != digest:
        raise FH1ScoreBridgeError(f"{name} sealed bytes and digest disagree")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ScoreBridgeError(f"{name} canonical bytes are invalid") from exc
    if _canonical_bytes(payload) != raw or type(payload) is not dict:
        raise FH1ScoreBridgeError(f"{name} bytes are not canonical JSON")
    return payload


def _external_payload(artifact: object, *, exact_type: type, name: str) -> dict[str, Any]:
    if type(artifact) is not exact_type:
        raise TypeError(f"{name} must have exact type {exact_type.__name__}")
    raw = artifact.canonical_json_bytes()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:  # pragma: no cover
        raise FH1ScoreBridgeError(f"{name} canonical bytes are invalid") from exc
    if _canonical_bytes(payload) != raw or type(payload) is not dict:
        raise FH1ScoreBridgeError(f"{name} bytes are not canonical JSON")
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


@dataclass(frozen=True, slots=True)
class LandmarkRecordValidationInput:
    """Complete upstream inputs required to recompute one landmark record."""

    record: FH1LandmarkRecord
    screened_event: ScreenedEvent
    snapshot: IssueTimeSnapshot
    policy: LandmarkCandidatePolicy
    eligibility_assessment: EligibilityAssessment | TechnicalAssessmentFailure | None
    issue_time_cascade_assessment: (
        IssueTimeCascadeAssessment | TechnicalAssessmentFailure | None
    ) = None
    prospective_rules_assessment: ProspectiveRulesAssessment | TechnicalAssessmentFailure | None = (
        None
    )


@dataclass(frozen=True, slots=True)
class LandmarkValidationInput:
    """Complete manifest and per-record inputs; digests alone are never accepted."""

    manifest: FH1LandmarkManifest
    screened_event_manifest: ScreenedEventManifest
    policy: LandmarkCandidatePolicy
    record_inputs: tuple[LandmarkRecordValidationInput, ...]


@dataclass(frozen=True, slots=True)
class EndpointValidationInput:
    """Complete endpoint inputs used at every downstream consumer boundary."""

    binding: FH1AdmittedEndpointBinding
    landmark_validation: LandmarkValidationInput
    landmark_input: LandmarkRecordValidationInput
    assessment: SpillbackEndpointAssessment
    graph: MovementSpillbackGraph
    origin: SealedEventOrigin
    registry: EvidenceFamilyRegistry
    parameters: SpillbackEndpointParameters
    evidence: SpillbackEvidence


@dataclass(frozen=True, slots=True)
class PairedProbabilityValidationInput:
    """Complete inputs required to recompute one paired probability record."""

    record: FH1PairedProbabilityRecord
    landmark_validation: LandmarkValidationInput
    landmark_input: LandmarkRecordValidationInput
    graph: MovementSpillbackGraph
    origin: SealedEventOrigin
    registry: EvidenceFamilyRegistry
    parameters: SpillbackEndpointParameters
    score_design: FH1ScoreDesign
    repeat_roster: FrozenAlgorithmicRepeatRoster
    prediction_issued_at: datetime
    candidate_result: ProbabilityResult
    comparator_result: ProbabilityResult


def _validated_landmark_record_input(
    value: LandmarkRecordValidationInput,
) -> dict[str, Any]:
    if type(value) is not LandmarkRecordValidationInput:
        raise TypeError("landmark record input must have exact type LandmarkRecordValidationInput")
    validate_landmark_record(
        value.record,
        screened_event=value.screened_event,
        snapshot=value.snapshot,
        policy=value.policy,
        eligibility_assessment=value.eligibility_assessment,
        issue_time_cascade_assessment=value.issue_time_cascade_assessment,
        prospective_rules_assessment=value.prospective_rules_assessment,
    )
    return _external_payload(value.record, exact_type=FH1LandmarkRecord, name="landmark record")


def _validated_landmark_validation_input(
    value: LandmarkValidationInput,
) -> tuple[list[dict[str, Any]], tuple[FH1LandmarkRecord, ...]]:
    if type(value) is not LandmarkValidationInput:
        raise TypeError("landmark input must have exact type LandmarkValidationInput")
    if type(value.record_inputs) is not tuple:
        raise TypeError("landmark record_inputs must be an immutable tuple")
    if len(value.record_inputs) > MAX_LANDMARK_MASTER_EVENTS:
        raise FH1ScoreBridgeError("landmark master event cap exceeded")
    payloads = [_validated_landmark_record_input(item) for item in value.record_inputs]
    records = tuple(item.record for item in value.record_inputs)
    validate_landmark_manifest(
        value.manifest,
        screened_event_manifest=value.screened_event_manifest,
        policy=value.policy,
        records=records,
    )
    if any(
        item.policy.canonical_json_bytes() != value.policy.canonical_json_bytes()
        for item in value.record_inputs
    ):
        raise FH1ScoreBridgeError("all landmark record inputs must use the manifest policy")
    if len({payload["event_id"] for payload in payloads}) != len(payloads):
        raise FH1ScoreBridgeError("duplicate event in landmark validation inputs")
    return payloads, records


class FrozenAlgorithmicRepeatRoster(_FactoryArtifact):
    """An immutable exact repeat roster, without external confirmatory authority."""

    __slots__ = ("_canonical_bytes", "_provenance", "_roster_sha256")

    @property
    def roster_sha256(self) -> str:
        _validated_repeat_roster_payload(self)
        return self._roster_sha256

    @property
    def repeat_ids(self) -> tuple[str, ...]:
        return tuple(_validated_repeat_roster_payload(self)["repeat_ids"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_repeat_roster_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_repeat_roster_payload(self)["reason_codes"])

    def canonical_json_bytes(self) -> bytes:
        _validated_repeat_roster_payload(self)
        return bytes(self._canonical_bytes)


def _validated_repeat_roster_payload(roster: FrozenAlgorithmicRepeatRoster) -> dict[str, Any]:
    payload = _artifact_payload(
        roster,
        exact_type=FrozenAlgorithmicRepeatRoster,
        provenance=_REPEAT_ROSTER_PROVENANCE,
        digest_slot="_roster_sha256",
        name="algorithmic repeat roster",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "immutable_exact_roster",
            "purpose",
            "reason_codes",
            "repeat_ids",
            "roster_id",
            "roster_source_sha256",
            "schema_version",
        },
        name="algorithmic repeat roster",
    )
    if payload["schema_version"] != REPEAT_ROSTER_SCHEMA_VERSION:
        raise FH1ScoreBridgeError("unsupported repeat-roster schema")
    _identifier(payload["roster_id"], name="repeat roster id")
    _sha256_hex(payload["roster_source_sha256"], name="repeat roster source digest")
    if _exact_bool(payload["immutable_exact_roster"], name="immutable exact roster") is not True:
        raise FH1ScoreBridgeError("repeat roster must remain immutable and exact")
    repeats = payload["repeat_ids"]
    if type(repeats) is not list or not repeats or len(repeats) > MAX_REPEATS:
        raise FH1ScoreBridgeError("repeat roster must be non-empty and bounded")
    checked = [_identifier(value, name="repeat id") for value in repeats]
    if checked != sorted(checked) or len(set(checked)) != len(checked):
        raise FH1ScoreBridgeError("repeat ids must be unique and canonical")
    _checked_envelope(payload, name="repeat roster")
    return payload


def build_frozen_algorithmic_repeat_roster(
    *, roster_id: str, roster_source_sha256: str, repeat_ids: tuple[str, ...]
) -> FrozenAlgorithmicRepeatRoster:
    if type(repeat_ids) is not tuple:
        raise TypeError("repeat_ids must be an immutable tuple")
    if not repeat_ids or len(repeat_ids) > MAX_REPEATS:
        raise FH1ScoreBridgeError("repeat roster must be non-empty and bounded")
    checked = [_identifier(value, name="repeat id") for value in repeat_ids]
    if len(set(checked)) != len(checked):
        raise FH1ScoreBridgeError("duplicate repeat id")
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "immutable_exact_roster": True,
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "repeat_ids": sorted(checked),
        "roster_id": _identifier(roster_id, name="repeat roster id"),
        "roster_source_sha256": _sha256_hex(
            roster_source_sha256, name="repeat roster source digest"
        ),
        "schema_version": REPEAT_ROSTER_SCHEMA_VERSION,
    }
    result = object.__new__(FrozenAlgorithmicRepeatRoster)
    raw = _canonical_bytes(payload)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_provenance", _REPEAT_ROSTER_PROVENANCE)
    object.__setattr__(result, "_roster_sha256", _sha256(raw))
    _validated_repeat_roster_payload(result)
    return result


class FH1ScoreDesign(_FactoryArtifact):
    """Sealed candidate method pair and exact diagnostic failure-score rule."""

    __slots__ = ("_canonical_bytes", "_design_sha256", "_provenance")

    @property
    def design_sha256(self) -> str:
        _validated_score_design_payload(self)
        return self._design_sha256

    @property
    def candidate_method_id(self) -> str:
        return str(_validated_score_design_payload(self)["candidate_method_id"])

    @property
    def comparator_method_id(self) -> str:
        return str(_validated_score_design_payload(self)["comparator_method_id"])

    @property
    def repeat_roster_sha256(self) -> str:
        return str(_validated_score_design_payload(self)["repeat_roster_sha256"])

    @property
    def failed_brier_score(self) -> float:
        return float.fromhex(
            _validated_score_design_payload(self)["failed_brier_score_binary64_hex"]
        )

    @property
    def parent_cluster_city_mapping(self) -> tuple[tuple[str, str], ...]:
        return tuple(
            (row["parent_event_cluster_id"], row["city_id"])
            for row in _validated_score_design_payload(self)["parent_cluster_city_mapping"]
        )

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_score_design_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_score_design_payload(self)["reason_codes"])

    def canonical_json_bytes(self) -> bytes:
        _validated_score_design_payload(self)
        return bytes(self._canonical_bytes)


def _validated_score_design_payload(design: FH1ScoreDesign) -> dict[str, Any]:
    payload = _artifact_payload(
        design,
        exact_type=FH1ScoreDesign,
        provenance=_SCORE_DESIGN_PROVENANCE,
        digest_slot="_design_sha256",
        name="F-H1 score design",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "candidate_method_id",
            "comparator_method_id",
            "confirmatory_frozen",
            "design_id",
            "design_source_sha256",
            "ensemble_mean_probability_scoring_permitted",
            "episode_collapse_rule",
            "episode_collapse_rule_status",
            "failed_brier_score_binary64_hex",
            "landmark_policy_sha256",
            "method_pair_id",
            "method_pair_status",
            "metric_definition_sha256",
            "parent_cluster_city_mapping",
            "parent_cluster_city_mapping_status",
            "purpose",
            "reason_codes",
            "repeat_estimand_semantics",
            "repeat_estimand_semantics_status",
            "repeat_roster_sha256",
            "schema_version",
            "screened_event_manifest_binding_status",
            "screened_event_manifest_sha256",
        },
        name="F-H1 score design",
    )
    if payload["schema_version"] != SCORE_DESIGN_SCHEMA_VERSION:
        raise FH1ScoreBridgeError("unsupported score-design schema")
    for field in ("design_id", "method_pair_id", "candidate_method_id", "comparator_method_id"):
        _identifier(payload[field], name=field)
    if payload["candidate_method_id"] == payload["comparator_method_id"]:
        raise FH1ScoreBridgeError("candidate and comparator methods must differ")
    for field in (
        "design_source_sha256",
        "landmark_policy_sha256",
        "metric_definition_sha256",
        "repeat_roster_sha256",
        "screened_event_manifest_sha256",
    ):
        _sha256_hex(payload[field], name=field)
    if payload["metric_definition_sha256"] != _sha256(FH1_BRIER_METRIC_DEFINITION_RECORD):
        raise FH1ScoreBridgeError("F-H1 Brier metric definition drifted")
    if payload["failed_brier_score_binary64_hex"] != FAILED_BRIER_SCORE_BINARY64_HEX:
        raise FH1ScoreBridgeError("F-H1 failed prediction score must remain exactly one")
    if _exact_bool(payload["confirmatory_frozen"], name="confirmatory frozen") is not False:
        raise FH1ScoreBridgeError("score design cannot claim confirmatory freeze")
    if payload["method_pair_status"] != "DRAFT_NOT_FROZEN":
        raise FH1ScoreBridgeError("method pair must remain draft and unfrozen")
    if payload["repeat_estimand_semantics"] != "RANDOM_ALGORITHMIC_REPEATS":
        raise FH1ScoreBridgeError("repeat estimand cannot be reinterpreted as an ensemble")
    if payload["repeat_estimand_semantics_status"] != "DRAFT_NOT_FROZEN":
        raise FH1ScoreBridgeError("repeat estimand semantics must remain draft and unfrozen")
    if (
        _exact_bool(
            payload["ensemble_mean_probability_scoring_permitted"],
            name="ensemble-mean probability scoring permitted",
        )
        is not False
    ):
        raise FH1ScoreBridgeError("repeat-wise Brier cannot become ensemble-mean-probability Brier")
    if payload["episode_collapse_rule"] != "REPEAT_TO_PROSPECTIVE_EVENT_TO_PARENT_CLUSTER":
        raise FH1ScoreBridgeError("prospective episode-collapse rule drifted")
    if payload["episode_collapse_rule_status"] != "DRAFT_NOT_FROZEN":
        raise FH1ScoreBridgeError("episode-collapse rule must remain draft and unfrozen")
    if payload["parent_cluster_city_mapping_status"] != "EXTERNAL_BINDING_UNVERIFIED":
        raise FH1ScoreBridgeError("parent-cluster city mapping cannot claim verification")
    if (
        payload["screened_event_manifest_binding_status"]
        != "INTERNAL_BYTES_BOUND_EXTERNAL_COMPLETENESS_UNVERIFIED"
    ):
        raise FH1ScoreBridgeError("screened master roster binding status drifted")
    mapping = payload["parent_cluster_city_mapping"]
    if type(mapping) is not list or len(mapping) > MAX_LANDMARK_MASTER_EVENTS:
        raise FH1ScoreBridgeError("parent-cluster city mapping must be a bounded array")
    rebuilt_mapping: list[dict[str, str]] = []
    for row in mapping:
        row = _exact_keys(
            row,
            {"city_id", "parent_event_cluster_id"},
            name="parent-cluster city mapping row",
        )
        rebuilt_mapping.append(
            {
                "city_id": _identifier(row["city_id"], name="mapping city id"),
                "parent_event_cluster_id": _identifier(
                    row["parent_event_cluster_id"], name="mapping parent cluster id"
                ),
            }
        )
    if rebuilt_mapping != sorted(
        rebuilt_mapping, key=lambda row: row["parent_event_cluster_id"]
    ) or len({row["parent_event_cluster_id"] for row in rebuilt_mapping}) != len(rebuilt_mapping):
        raise FH1ScoreBridgeError("parent-cluster city mapping must be unique and canonical")
    _checked_envelope(payload, name="score design")
    return payload


def build_fh1_score_design(
    *,
    design_id: str,
    design_source_sha256: str,
    method_pair_id: str,
    candidate_method_id: str,
    comparator_method_id: str,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    screened_event_manifest: ScreenedEventManifest,
    landmark_policy: LandmarkCandidatePolicy,
    parent_cluster_city_mapping: tuple[tuple[str, str], ...],
) -> FH1ScoreDesign:
    _validated_repeat_roster_payload(repeat_roster)
    _external_payload(
        screened_event_manifest,
        exact_type=ScreenedEventManifest,
        name="screened event manifest",
    )
    _external_payload(
        landmark_policy,
        exact_type=LandmarkCandidatePolicy,
        name="landmark policy",
    )
    candidate = _identifier(candidate_method_id, name="candidate method id")
    comparator = _identifier(comparator_method_id, name="comparator method id")
    if candidate == comparator:
        raise FH1ScoreBridgeError("candidate and comparator methods must differ")
    if type(parent_cluster_city_mapping) is not tuple:
        raise TypeError("parent_cluster_city_mapping must be an immutable tuple")
    if len(parent_cluster_city_mapping) > MAX_LANDMARK_MASTER_EVENTS:
        raise FH1ScoreBridgeError("parent-cluster city mapping cap exceeded")
    mapping_rows: list[dict[str, str]] = []
    for index, row in enumerate(parent_cluster_city_mapping):
        if type(row) is not tuple or len(row) != 2:
            raise TypeError(f"parent_cluster_city_mapping[{index}] must be an exact pair tuple")
        mapping_rows.append(
            {
                "city_id": _identifier(row[1], name="mapping city id"),
                "parent_event_cluster_id": _identifier(row[0], name="mapping parent cluster id"),
            }
        )
    if len({row["parent_event_cluster_id"] for row in mapping_rows}) != len(mapping_rows):
        raise FH1ScoreBridgeError("duplicate parent cluster in city mapping")
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "candidate_method_id": candidate,
        "comparator_method_id": comparator,
        "confirmatory_frozen": False,
        "design_id": _identifier(design_id, name="design id"),
        "design_source_sha256": _sha256_hex(design_source_sha256, name="design source digest"),
        "ensemble_mean_probability_scoring_permitted": False,
        "episode_collapse_rule": "REPEAT_TO_PROSPECTIVE_EVENT_TO_PARENT_CLUSTER",
        "episode_collapse_rule_status": "DRAFT_NOT_FROZEN",
        "failed_brier_score_binary64_hex": FAILED_BRIER_SCORE_BINARY64_HEX,
        "landmark_policy_sha256": landmark_policy.policy_sha256,
        "method_pair_id": _identifier(method_pair_id, name="method pair id"),
        "method_pair_status": "DRAFT_NOT_FROZEN",
        "metric_definition_sha256": _sha256(FH1_BRIER_METRIC_DEFINITION_RECORD),
        "parent_cluster_city_mapping": sorted(
            mapping_rows, key=lambda row: row["parent_event_cluster_id"]
        ),
        "parent_cluster_city_mapping_status": "EXTERNAL_BINDING_UNVERIFIED",
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "repeat_estimand_semantics": "RANDOM_ALGORITHMIC_REPEATS",
        "repeat_estimand_semantics_status": "DRAFT_NOT_FROZEN",
        "repeat_roster_sha256": repeat_roster._roster_sha256,
        "schema_version": SCORE_DESIGN_SCHEMA_VERSION,
        "screened_event_manifest_binding_status": (
            "INTERNAL_BYTES_BOUND_EXTERNAL_COMPLETENESS_UNVERIFIED"
        ),
        "screened_event_manifest_sha256": screened_event_manifest.manifest_sha256,
    }
    result = object.__new__(FH1ScoreDesign)
    raw = _canonical_bytes(payload)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_design_sha256", _sha256(raw))
    object.__setattr__(result, "_provenance", _SCORE_DESIGN_PROVENANCE)
    _validated_score_design_payload(result)
    return result


class ProbabilityResult(_FactoryArtifact):
    """One valid probability or one explicit failed-attempt receipt."""

    __slots__ = ("_canonical_bytes", "_provenance", "_result_sha256")

    @property
    def result_sha256(self) -> str:
        _validated_probability_result_payload(self)
        return self._result_sha256

    @property
    def status(self) -> ProbabilityResultStatus:
        return ProbabilityResultStatus(_validated_probability_result_payload(self)["status"])

    @property
    def probability(self) -> float | None:
        value = _validated_probability_result_payload(self)["probability_binary64_hex"]
        return None if value is None else float.fromhex(value)

    @property
    def receipt_sha256(self) -> str:
        return str(_validated_probability_result_payload(self)["receipt_sha256"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_probability_result_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    def canonical_json_bytes(self) -> bytes:
        _validated_probability_result_payload(self)
        return bytes(self._canonical_bytes)


def _validated_probability_result_payload(result: ProbabilityResult) -> dict[str, Any]:
    payload = _artifact_payload(
        result,
        exact_type=ProbabilityResult,
        provenance=_PROBABILITY_RESULT_PROVENANCE,
        digest_slot="_result_sha256",
        name="probability result",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "probability_binary64_hex",
            "purpose",
            "reason_codes",
            "receipt_kind",
            "receipt_sha256",
            "schema_version",
            "status",
        },
        name="probability result",
    )
    if payload["schema_version"] != PROBABILITY_RESULT_SCHEMA_VERSION:
        raise FH1ScoreBridgeError("unsupported probability-result schema")
    try:
        status = ProbabilityResultStatus(payload["status"])
    except (TypeError, ValueError) as exc:
        raise FH1ScoreBridgeError("invalid probability-result status") from exc
    _sha256_hex(payload["receipt_sha256"], name="probability-result receipt digest")
    if status is ProbabilityResultStatus.VALID:
        _canonical_finite_binary64_hex(
            payload["probability_binary64_hex"],
            name="probability",
            minimum=0.0,
            maximum=1.0,
            reject_negative_zero=True,
        )
        if payload["receipt_kind"] != "PREDICTION_OUTPUT":
            raise FH1ScoreBridgeError("valid probability requires a prediction-output receipt")
    else:
        if payload["probability_binary64_hex"] is not None:
            raise FH1ScoreBridgeError("failed prediction cannot carry a probability")
        if payload["receipt_kind"] != "FAILURE":
            raise FH1ScoreBridgeError("failed prediction requires a failure receipt")
    _checked_envelope(payload, name="probability result")
    return payload


def _issue_probability_result(
    *,
    status: ProbabilityResultStatus,
    probability_binary64_hex: str | None,
    receipt_sha256: str,
) -> ProbabilityResult:
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "probability_binary64_hex": probability_binary64_hex,
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "receipt_kind": (
            "PREDICTION_OUTPUT" if status is ProbabilityResultStatus.VALID else "FAILURE"
        ),
        "receipt_sha256": _sha256_hex(receipt_sha256, name="result receipt digest"),
        "schema_version": PROBABILITY_RESULT_SCHEMA_VERSION,
        "status": status.value,
    }
    result = object.__new__(ProbabilityResult)
    raw = _canonical_bytes(payload)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_provenance", _PROBABILITY_RESULT_PROVENANCE)
    object.__setattr__(result, "_result_sha256", _sha256(raw))
    _validated_probability_result_payload(result)
    return result


def issue_valid_probability(
    *, probability_binary64_hex: str, prediction_receipt_sha256: str
) -> ProbabilityResult:
    probability = _canonical_finite_binary64_hex(
        probability_binary64_hex,
        name="probability",
        minimum=0.0,
        maximum=1.0,
        reject_negative_zero=True,
    )
    return _issue_probability_result(
        status=ProbabilityResultStatus.VALID,
        probability_binary64_hex=probability,
        receipt_sha256=prediction_receipt_sha256,
    )


def record_failed_probability(*, failure_receipt_sha256: str) -> ProbabilityResult:
    return _issue_probability_result(
        status=ProbabilityResultStatus.FAILED,
        probability_binary64_hex=None,
        receipt_sha256=failure_receipt_sha256,
    )


class FH1AdmittedEndpointBinding(_FactoryArtifact):
    """One admitted landmark bound to a fully recomputed endpoint assessment."""

    __slots__ = ("_binding_sha256", "_canonical_bytes", "_provenance")

    @property
    def binding_sha256(self) -> str:
        _validated_endpoint_binding_payload(self)
        return self._binding_sha256

    @property
    def event_id(self) -> str:
        return str(_validated_endpoint_binding_payload(self)["event_id"])

    @property
    def parent_event_cluster_id(self) -> str:
        return str(_validated_endpoint_binding_payload(self)["parent_event_cluster_id"])

    @property
    def endpoint_state(self) -> EndpointState:
        return EndpointState(_validated_endpoint_binding_payload(self)["endpoint_state"])

    @property
    def endpoint_assessment_sha256(self) -> str:
        return str(_validated_endpoint_binding_payload(self)["endpoint_assessment_sha256"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_endpoint_binding_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    def canonical_json_bytes(self) -> bytes:
        _validated_endpoint_binding_payload(self)
        return bytes(self._canonical_bytes)


def _validated_endpoint_binding_payload(binding: FH1AdmittedEndpointBinding) -> dict[str, Any]:
    payload = _artifact_payload(
        binding,
        exact_type=FH1AdmittedEndpointBinding,
        provenance=_ENDPOINT_BINDING_PROVENANCE,
        digest_slot="_binding_sha256",
        name="admitted endpoint binding",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "endpoint_assessment_sha256",
            "endpoint_state",
            "event_id",
            "evidence_sha256",
            "graph_sha256",
            "information_regime_sha256",
            "issue_at",
            "issue_time_snapshot_sha256",
            "landmark_policy_sha256",
            "landmark_record_sha256",
            "origin_sha256",
            "parameters_sha256",
            "parent_event_cluster_id",
            "purpose",
            "reason_codes",
            "registry_sha256",
            "schema_version",
        },
        name="admitted endpoint binding",
    )
    if payload["schema_version"] != ENDPOINT_BINDING_SCHEMA_VERSION:
        raise FH1ScoreBridgeError("unsupported endpoint-binding schema")
    _identifier(payload["event_id"], name="endpoint-binding event id")
    _identifier(payload["parent_event_cluster_id"], name="endpoint-binding parent cluster id")
    _parse_time(payload["issue_at"], name="endpoint-binding issue_at")
    try:
        EndpointState(payload["endpoint_state"])
    except (TypeError, ValueError) as exc:
        raise FH1ScoreBridgeError("invalid endpoint-binding state") from exc
    for field in (
        "endpoint_assessment_sha256",
        "evidence_sha256",
        "graph_sha256",
        "information_regime_sha256",
        "issue_time_snapshot_sha256",
        "landmark_policy_sha256",
        "landmark_record_sha256",
        "origin_sha256",
        "parameters_sha256",
        "registry_sha256",
    ):
        _sha256_hex(payload[field], name=f"endpoint binding {field}")
    information_regime = {
        "endpoint_parameters_sha256": payload["parameters_sha256"],
        "graph_sha256": payload["graph_sha256"],
        "issue_time_snapshot_sha256": payload["issue_time_snapshot_sha256"],
        "landmark_policy_sha256": payload["landmark_policy_sha256"],
        "origin_sha256": payload["origin_sha256"],
        "registry_sha256": payload["registry_sha256"],
    }
    if payload["information_regime_sha256"] != _sha256(_canonical_bytes(information_regime)):
        raise FH1ScoreBridgeError("endpoint information-regime digest drifted")
    _checked_envelope(payload, name="endpoint binding")
    return payload


def bind_admitted_endpoint(
    landmark_input: LandmarkRecordValidationInput,
    assessment: SpillbackEndpointAssessment,
    *,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    evidence: SpillbackEvidence,
) -> FH1AdmittedEndpointBinding:
    landmark = _validated_landmark_record_input(landmark_input)
    landmark_record = landmark_input.record
    if (
        landmark_record.disposition is not LandmarkDisposition.ADMITTED
        or not landmark_record.admitted
    ):
        raise FH1ScoreBridgeError("only ADMITTED landmark records may reach endpoint scoring")
    validate_spillback_assessment(
        assessment,
        graph=graph,
        origin=origin,
        registry=registry,
        parameters=parameters,
        evidence=evidence,
    )
    if landmark["event_id"] != origin.event_id:
        raise FH1ScoreBridgeError("landmark and endpoint-origin event ids differ")
    landmark_issue_at = _parse_time(landmark["issue_at"], name="landmark issue_at")
    if landmark_issue_at != origin.issue_at:
        raise FH1ScoreBridgeError("landmark and endpoint-origin issue times differ")
    information_regime = {
        "endpoint_parameters_sha256": parameters.parameters_sha256,
        "graph_sha256": graph.graph_sha256,
        "issue_time_snapshot_sha256": landmark_input.snapshot.snapshot_sha256,
        "landmark_policy_sha256": landmark_input.policy.policy_sha256,
        "origin_sha256": origin.origin_sha256,
        "registry_sha256": registry.registry_sha256,
    }
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "endpoint_assessment_sha256": assessment.assessment_sha256,
        "endpoint_state": assessment.state.value,
        "event_id": landmark["event_id"],
        "evidence_sha256": evidence.evidence_sha256,
        "graph_sha256": graph.graph_sha256,
        "information_regime_sha256": _sha256(_canonical_bytes(information_regime)),
        "issue_at": _time_text(landmark_issue_at),
        "issue_time_snapshot_sha256": landmark_input.snapshot.snapshot_sha256,
        "landmark_policy_sha256": landmark_input.policy.policy_sha256,
        "landmark_record_sha256": landmark_record.record_sha256,
        "origin_sha256": origin.origin_sha256,
        "parameters_sha256": parameters.parameters_sha256,
        "parent_event_cluster_id": landmark["parent_event_cluster_id"],
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "registry_sha256": registry.registry_sha256,
        "schema_version": ENDPOINT_BINDING_SCHEMA_VERSION,
    }
    result = object.__new__(FH1AdmittedEndpointBinding)
    raw = _canonical_bytes(payload)
    object.__setattr__(result, "_binding_sha256", _sha256(raw))
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_provenance", _ENDPOINT_BINDING_PROVENANCE)
    _validated_endpoint_binding_payload(result)
    return result


def validate_admitted_endpoint_binding(
    binding: FH1AdmittedEndpointBinding,
    *,
    landmark_input: LandmarkRecordValidationInput,
    assessment: SpillbackEndpointAssessment,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    evidence: SpillbackEvidence,
) -> bool:
    _validated_endpoint_binding_payload(binding)
    regenerated = bind_admitted_endpoint(
        landmark_input,
        assessment,
        graph=graph,
        origin=origin,
        registry=registry,
        parameters=parameters,
        evidence=evidence,
    )
    if binding._canonical_bytes != regenerated._canonical_bytes:
        raise FH1ScoreBridgeError("endpoint binding differs from deterministic re-evaluation")
    return True


def _require_same_landmark_master(
    observed: LandmarkValidationInput,
    expected: LandmarkValidationInput,
) -> None:
    if type(observed) is not LandmarkValidationInput:
        raise TypeError("nested landmark input must have exact type LandmarkValidationInput")
    if observed is not expected:
        raise FH1ScoreBridgeError("nested input uses a different landmark master context")


def _landmark_master_index(
    landmark_validation: LandmarkValidationInput,
    landmark_payloads: list[dict[str, Any]],
) -> dict[str, tuple[LandmarkRecordValidationInput, dict[str, Any]]]:
    if len(landmark_validation.record_inputs) != len(landmark_payloads):
        raise FH1ScoreBridgeError("validated landmark payload roster length drifted")
    index = {
        payload["event_id"]: (item, payload)
        for item, payload in zip(landmark_validation.record_inputs, landmark_payloads, strict=True)
    }
    if len(index) != len(landmark_payloads):
        raise FH1ScoreBridgeError("duplicate event in validated landmark master")
    return index


def _validated_endpoint_input_against_master(
    value: EndpointValidationInput,
    landmark_master: LandmarkValidationInput,
    landmark_index: dict[str, tuple[LandmarkRecordValidationInput, dict[str, Any]]],
) -> dict[str, Any]:
    if type(value) is not EndpointValidationInput:
        raise TypeError("endpoint input must have exact type EndpointValidationInput")
    _require_same_landmark_master(value.landmark_validation, landmark_master)
    _landmark_input_from_validated_master(value.landmark_input, landmark_index)
    validate_admitted_endpoint_binding(
        value.binding,
        landmark_input=value.landmark_input,
        assessment=value.assessment,
        graph=value.graph,
        origin=value.origin,
        registry=value.registry,
        parameters=value.parameters,
        evidence=value.evidence,
    )
    return _validated_endpoint_binding_payload(value.binding)


def _validated_endpoint_input(value: EndpointValidationInput) -> dict[str, Any]:
    if type(value) is not EndpointValidationInput:
        raise TypeError("endpoint input must have exact type EndpointValidationInput")
    landmark_payloads, _ = _validated_landmark_validation_input(value.landmark_validation)
    return _validated_endpoint_input_against_master(
        value,
        value.landmark_validation,
        _landmark_master_index(value.landmark_validation, landmark_payloads),
    )


def _probability_result_row(result: ProbabilityResult) -> dict[str, Any]:
    payload = _validated_probability_result_payload(result)
    return {
        "probability_binary64_hex": payload["probability_binary64_hex"],
        "receipt_kind": payload["receipt_kind"],
        "receipt_sha256": payload["receipt_sha256"],
        "result_sha256": result._result_sha256,
        "status": payload["status"],
    }


def _validated_probability_result_row(row: object, *, name: str) -> dict[str, Any]:
    row = _exact_keys(
        row,
        {
            "probability_binary64_hex",
            "receipt_kind",
            "receipt_sha256",
            "result_sha256",
            "status",
        },
        name=name,
    )
    _sha256_hex(row["result_sha256"], name=f"{name} result digest")
    _sha256_hex(row["receipt_sha256"], name=f"{name} receipt digest")
    try:
        status = ProbabilityResultStatus(row["status"])
    except (TypeError, ValueError) as exc:
        raise FH1ScoreBridgeError(f"invalid {name} status") from exc
    if status is ProbabilityResultStatus.VALID:
        _canonical_finite_binary64_hex(
            row["probability_binary64_hex"],
            name=f"{name} probability",
            minimum=0.0,
            maximum=1.0,
            reject_negative_zero=True,
        )
        if row["receipt_kind"] != "PREDICTION_OUTPUT":
            raise FH1ScoreBridgeError(f"{name} valid result receipt kind drifted")
    elif row["probability_binary64_hex"] is not None or row["receipt_kind"] != "FAILURE":
        raise FH1ScoreBridgeError(f"{name} failed result wire drifted")
    return row


class FH1PairedProbabilityRecord(_FactoryArtifact):
    """One issue-time paired prediction, deliberately independent of follow-up outcome."""

    __slots__ = ("_canonical_bytes", "_provenance", "_record_sha256")

    @property
    def record_sha256(self) -> str:
        _validated_paired_probability_payload(self)
        return self._record_sha256

    @property
    def event_id(self) -> str:
        return str(_validated_paired_probability_payload(self)["event_id"])

    @property
    def repeat_id(self) -> str:
        return str(_validated_paired_probability_payload(self)["repeat_id"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_paired_probability_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    def canonical_json_bytes(self) -> bytes:
        _validated_paired_probability_payload(self)
        return bytes(self._canonical_bytes)


def _validated_paired_probability_payload(record: FH1PairedProbabilityRecord) -> dict[str, Any]:
    payload = _artifact_payload(
        record,
        exact_type=FH1PairedProbabilityRecord,
        provenance=_PAIRED_PROBABILITY_PROVENANCE,
        digest_slot="_record_sha256",
        name="paired probability record",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "candidate",
            "city_id",
            "comparator",
            "endpoint_parameters_sha256",
            "event_id",
            "graph_sha256",
            "information_regime_sha256",
            "issue_at",
            "issue_time_snapshot_sha256",
            "landmark_policy_sha256",
            "landmark_record_sha256",
            "origin_sha256",
            "parent_event_cluster_id",
            "prediction_issued_at",
            "purpose",
            "reason_codes",
            "registry_sha256",
            "repeat_id",
            "repeat_roster_sha256",
            "schema_version",
            "score_design_sha256",
        },
        name="paired probability record",
    )
    if payload["schema_version"] != PAIRED_PROBABILITY_SCHEMA_VERSION:
        raise FH1ScoreBridgeError("unsupported paired-probability schema")
    for field in ("city_id", "event_id", "parent_event_cluster_id", "repeat_id"):
        _identifier(payload[field], name=f"paired record {field}")
    _parse_time(payload["issue_at"], name="paired record issue_at")
    prediction_issued_at = _parse_time(
        payload["prediction_issued_at"], name="paired record prediction_issued_at"
    )
    if prediction_issued_at != _parse_time(payload["issue_at"], name="paired record issue_at"):
        raise FH1ScoreBridgeError("prediction issued_at must equal the validated landmark issue_at")
    for field in (
        "endpoint_parameters_sha256",
        "graph_sha256",
        "information_regime_sha256",
        "issue_time_snapshot_sha256",
        "landmark_policy_sha256",
        "landmark_record_sha256",
        "origin_sha256",
        "registry_sha256",
        "repeat_roster_sha256",
        "score_design_sha256",
    ):
        _sha256_hex(payload[field], name=f"paired record {field}")
    information_regime = {
        "endpoint_parameters_sha256": payload["endpoint_parameters_sha256"],
        "graph_sha256": payload["graph_sha256"],
        "issue_time_snapshot_sha256": payload["issue_time_snapshot_sha256"],
        "landmark_policy_sha256": payload["landmark_policy_sha256"],
        "origin_sha256": payload["origin_sha256"],
        "registry_sha256": payload["registry_sha256"],
    }
    if payload["information_regime_sha256"] != _sha256(_canonical_bytes(information_regime)):
        raise FH1ScoreBridgeError("paired prediction information-regime digest drifted")
    candidate = _validated_probability_result_row(payload["candidate"], name="candidate result")
    comparator = _validated_probability_result_row(payload["comparator"], name="comparator result")
    if candidate["receipt_sha256"] == comparator["receipt_sha256"]:
        raise FH1ScoreBridgeError("candidate and comparator cannot share one result receipt")
    _checked_envelope(payload, name="paired probability record")
    return payload


def _landmark_input_from_validated_master(
    landmark_input: LandmarkRecordValidationInput,
    landmark_index: dict[str, tuple[LandmarkRecordValidationInput, dict[str, Any]]],
) -> dict[str, Any]:
    event_id = landmark_input.record.event_id
    match = landmark_index.get(event_id)
    if match is None:
        raise FH1ScoreBridgeError("prediction landmark is outside the validated master roster")
    master_input, payload = match
    if master_input is not landmark_input:
        raise FH1ScoreBridgeError("prediction landmark input differs from its validated master row")
    return payload


def _issue_paired_probability_record_core(
    landmark: dict[str, Any],
    landmark_input: LandmarkRecordValidationInput,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    score_design: FH1ScoreDesign,
    design: dict[str, Any],
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    roster: dict[str, Any],
    *,
    repeat_id: str,
    prediction_issued_at: datetime,
    candidate_result: ProbabilityResult,
    comparator_result: ProbabilityResult,
) -> FH1PairedProbabilityRecord:
    if design["repeat_roster_sha256"] != repeat_roster._roster_sha256:
        raise FH1ScoreBridgeError("score design is bound to a different repeat roster")
    if type(landmark_input) is not LandmarkRecordValidationInput:
        raise TypeError("landmark_input must have exact type LandmarkRecordValidationInput")
    if landmark["disposition"] != LandmarkDisposition.ADMITTED.value or not landmark["admitted"]:
        raise FH1ScoreBridgeError("only ADMITTED landmarks may receive paired predictions")
    graph_sha256 = graph.graph_sha256
    origin_sha256 = origin.origin_sha256
    registry_sha256 = registry.registry_sha256
    parameters_sha256 = parameters.parameters_sha256
    if origin.graph_sha256 != graph_sha256:
        raise FH1ScoreBridgeError("prediction origin is bound to a different graph")
    if landmark["event_id"] != origin.event_id:
        raise FH1ScoreBridgeError("prediction landmark and origin event ids differ")
    issue_at = _parse_time(landmark["issue_at"], name="prediction landmark issue_at")
    if issue_at != origin.issue_at:
        raise FH1ScoreBridgeError("prediction landmark and origin issue times differ")
    if (
        landmark["snapshot_sha256"] != landmark_input.snapshot.snapshot_sha256
        or landmark["policy_sha256"] != landmark_input.policy.policy_sha256
        or landmark["screened_event_sha256"] != landmark_input.screened_event.entry_sha256
    ):
        raise FH1ScoreBridgeError("prediction landmark issue-time bindings drifted")
    repeat = _identifier(repeat_id, name="repeat id")
    if repeat not in roster["repeat_ids"]:
        raise FH1ScoreBridgeError("repeat is outside the exact roster")
    issued_at = _aware_utc(prediction_issued_at, name="prediction_issued_at")
    if issued_at != issue_at:
        raise FH1ScoreBridgeError("prediction_issued_at must equal the validated landmark issue_at")
    city_by_cluster = {
        row["parent_event_cluster_id"]: row["city_id"]
        for row in design["parent_cluster_city_mapping"]
    }
    city_id = city_by_cluster.get(landmark["parent_event_cluster_id"])
    if city_id is None:
        raise FH1ScoreBridgeError("admitted parent cluster is absent from the design city mapping")
    candidate = _probability_result_row(candidate_result)
    comparator = _probability_result_row(comparator_result)
    if candidate["receipt_sha256"] == comparator["receipt_sha256"]:
        raise FH1ScoreBridgeError("candidate and comparator cannot share one result receipt")
    information_regime = {
        "endpoint_parameters_sha256": parameters_sha256,
        "graph_sha256": graph_sha256,
        "issue_time_snapshot_sha256": landmark_input.snapshot.snapshot_sha256,
        "landmark_policy_sha256": landmark_input.policy.policy_sha256,
        "origin_sha256": origin_sha256,
        "registry_sha256": registry_sha256,
    }
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "candidate": candidate,
        "city_id": city_id,
        "comparator": comparator,
        "endpoint_parameters_sha256": parameters_sha256,
        "event_id": landmark["event_id"],
        "graph_sha256": graph_sha256,
        "information_regime_sha256": _sha256(_canonical_bytes(information_regime)),
        "issue_at": _time_text(issue_at),
        "issue_time_snapshot_sha256": landmark_input.snapshot.snapshot_sha256,
        "landmark_policy_sha256": landmark_input.policy.policy_sha256,
        "landmark_record_sha256": landmark_input.record.record_sha256,
        "origin_sha256": origin_sha256,
        "parent_event_cluster_id": landmark["parent_event_cluster_id"],
        "prediction_issued_at": _time_text(issued_at),
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "registry_sha256": registry_sha256,
        "repeat_id": repeat,
        "repeat_roster_sha256": repeat_roster._roster_sha256,
        "schema_version": PAIRED_PROBABILITY_SCHEMA_VERSION,
        "score_design_sha256": score_design._design_sha256,
    }
    result = object.__new__(FH1PairedProbabilityRecord)
    raw = _canonical_bytes(payload)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_provenance", _PAIRED_PROBABILITY_PROVENANCE)
    object.__setattr__(result, "_record_sha256", _sha256(raw))
    _validated_paired_probability_payload(result)
    return result


def issue_paired_probability_record(
    landmark_validation: LandmarkValidationInput,
    landmark_input: LandmarkRecordValidationInput,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    *,
    repeat_id: str,
    prediction_issued_at: datetime,
    candidate_result: ProbabilityResult,
    comparator_result: ProbabilityResult,
) -> FH1PairedProbabilityRecord:
    landmark_payloads, _ = _validated_landmark_validation_input(landmark_validation)
    landmark = _landmark_input_from_validated_master(
        landmark_input, _landmark_master_index(landmark_validation, landmark_payloads)
    )
    design = _validated_score_design_payload(score_design)
    roster = _validated_repeat_roster_payload(repeat_roster)
    if (
        design["screened_event_manifest_sha256"]
        != landmark_validation.screened_event_manifest.manifest_sha256
        or design["landmark_policy_sha256"] != landmark_validation.policy.policy_sha256
    ):
        raise FH1ScoreBridgeError("score design is bound to a different landmark master roster")
    return _issue_paired_probability_record_core(
        landmark,
        landmark_input,
        graph,
        origin,
        registry,
        parameters,
        score_design,
        design,
        repeat_roster,
        roster,
        repeat_id=repeat_id,
        prediction_issued_at=prediction_issued_at,
        candidate_result=candidate_result,
        comparator_result=comparator_result,
    )


def validate_paired_probability_record(
    record: FH1PairedProbabilityRecord,
    *,
    landmark_validation: LandmarkValidationInput,
    landmark_input: LandmarkRecordValidationInput,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    repeat_id: str,
    prediction_issued_at: datetime,
    candidate_result: ProbabilityResult,
    comparator_result: ProbabilityResult,
) -> bool:
    _validated_paired_probability_payload(record)
    regenerated = issue_paired_probability_record(
        landmark_validation,
        landmark_input,
        graph,
        origin,
        registry,
        parameters,
        score_design,
        repeat_roster,
        repeat_id=repeat_id,
        prediction_issued_at=prediction_issued_at,
        candidate_result=candidate_result,
        comparator_result=comparator_result,
    )
    if record._canonical_bytes != regenerated._canonical_bytes:
        raise FH1ScoreBridgeError("paired record differs from deterministic re-evaluation")
    return True


def _validated_paired_probability_input_against_master(
    value: PairedProbabilityValidationInput,
    landmark_master: LandmarkValidationInput,
    landmark_index: dict[str, tuple[LandmarkRecordValidationInput, dict[str, Any]]],
    score_design: FH1ScoreDesign,
    design: dict[str, Any],
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    roster: dict[str, Any],
) -> dict[str, Any]:
    if type(value) is not PairedProbabilityValidationInput:
        raise TypeError(
            "paired probability input must have exact type PairedProbabilityValidationInput"
        )
    _require_same_landmark_master(value.landmark_validation, landmark_master)
    landmark = _landmark_input_from_validated_master(value.landmark_input, landmark_index)
    if value.score_design is not score_design or value.repeat_roster is not repeat_roster:
        raise FH1ScoreBridgeError("paired input uses a different score design or repeat roster")
    supplied = _validated_paired_probability_payload(value.record)
    regenerated = _issue_paired_probability_record_core(
        landmark,
        value.landmark_input,
        value.graph,
        value.origin,
        value.registry,
        value.parameters,
        score_design,
        design,
        repeat_roster,
        roster,
        repeat_id=value.record.repeat_id,
        prediction_issued_at=value.prediction_issued_at,
        candidate_result=value.candidate_result,
        comparator_result=value.comparator_result,
    )
    if value.record._canonical_bytes != regenerated._canonical_bytes:
        raise FH1ScoreBridgeError("paired record differs from deterministic re-evaluation")
    return supplied


def _validated_paired_probability_input(
    value: PairedProbabilityValidationInput,
) -> dict[str, Any]:
    if type(value) is not PairedProbabilityValidationInput:
        raise TypeError(
            "paired probability input must have exact type PairedProbabilityValidationInput"
        )
    landmark_payloads, _ = _validated_landmark_validation_input(value.landmark_validation)
    design = _validated_score_design_payload(value.score_design)
    roster = _validated_repeat_roster_payload(value.repeat_roster)
    return _validated_paired_probability_input_against_master(
        value,
        value.landmark_validation,
        _landmark_master_index(value.landmark_validation, landmark_payloads),
        value.score_design,
        design,
        value.repeat_roster,
        roster,
    )


def _landmark_manifest_rows(
    value: LandmarkValidationInput,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    landmark_payloads, records = _validated_landmark_validation_input(value)
    manifest = value.manifest
    manifest_payload = _external_payload(
        manifest, exact_type=FH1LandmarkManifest, name="landmark manifest"
    )
    if type(records) is not tuple:
        raise TypeError("landmark_records must be an immutable tuple")
    record_by_event: dict[str, tuple[FH1LandmarkRecord, dict[str, Any]]] = {}
    for record in records:
        payload = _external_payload(record, exact_type=FH1LandmarkRecord, name="landmark record")
        event_id = payload["event_id"]
        if event_id in record_by_event:
            raise FH1ScoreBridgeError("duplicate landmark record event")
        record_by_event[event_id] = (record, payload)
    rows = manifest_payload["rows"]
    if type(rows) is not list or set(record_by_event) != {row["event_id"] for row in rows}:
        raise FH1ScoreBridgeError("landmark records must match the manifest roster exactly")
    for row in rows:
        record, payload = record_by_event[row["event_id"]]
        if (
            row["landmark_record_sha256"] != record.record_sha256
            or row["parent_event_cluster_id"] != payload["parent_event_cluster_id"]
            or row["admitted"] != payload["admitted"]
            or row["disposition"] != payload["disposition"]
        ):
            raise FH1ScoreBridgeError("landmark manifest row and record disagree")
    return rows, landmark_payloads


def _endpoint_manifest_row(binding: FH1AdmittedEndpointBinding, *, city_id: str) -> dict[str, Any]:
    payload = _validated_endpoint_binding_payload(binding)
    return {
        "city_id": _identifier(city_id, name="endpoint row city id"),
        "endpoint_assessment_sha256": payload["endpoint_assessment_sha256"],
        "endpoint_binding_sha256": binding._binding_sha256,
        "endpoint_parameters_sha256": payload["parameters_sha256"],
        "endpoint_state": payload["endpoint_state"],
        "event_id": payload["event_id"],
        "evidence_sha256": payload["evidence_sha256"],
        "graph_sha256": payload["graph_sha256"],
        "information_regime_sha256": payload["information_regime_sha256"],
        "issue_at": payload["issue_at"],
        "issue_time_snapshot_sha256": payload["issue_time_snapshot_sha256"],
        "landmark_policy_sha256": payload["landmark_policy_sha256"],
        "landmark_record_sha256": payload["landmark_record_sha256"],
        "origin_sha256": payload["origin_sha256"],
        "parent_event_cluster_id": payload["parent_event_cluster_id"],
        "registry_sha256": payload["registry_sha256"],
    }


def _prediction_manifest_row(record: FH1PairedProbabilityRecord) -> dict[str, Any]:
    payload = _validated_paired_probability_payload(record)
    return {
        "candidate_result_sha256": payload["candidate"]["result_sha256"],
        "candidate_status": payload["candidate"]["status"],
        "city_id": payload["city_id"],
        "comparator_result_sha256": payload["comparator"]["result_sha256"],
        "comparator_status": payload["comparator"]["status"],
        "endpoint_parameters_sha256": payload["endpoint_parameters_sha256"],
        "event_id": payload["event_id"],
        "graph_sha256": payload["graph_sha256"],
        "information_regime_sha256": payload["information_regime_sha256"],
        "issue_at": payload["issue_at"],
        "issue_time_snapshot_sha256": payload["issue_time_snapshot_sha256"],
        "landmark_policy_sha256": payload["landmark_policy_sha256"],
        "landmark_record_sha256": payload["landmark_record_sha256"],
        "origin_sha256": payload["origin_sha256"],
        "paired_probability_record_sha256": record._record_sha256,
        "parent_event_cluster_id": payload["parent_event_cluster_id"],
        "prediction_issued_at": payload["prediction_issued_at"],
        "registry_sha256": payload["registry_sha256"],
        "repeat_id": payload["repeat_id"],
    }


def _validate_endpoint_manifest_row(row: object) -> dict[str, Any]:
    row = _exact_keys(
        row,
        {
            "city_id",
            "endpoint_assessment_sha256",
            "endpoint_binding_sha256",
            "endpoint_parameters_sha256",
            "endpoint_state",
            "event_id",
            "evidence_sha256",
            "graph_sha256",
            "information_regime_sha256",
            "issue_at",
            "issue_time_snapshot_sha256",
            "landmark_policy_sha256",
            "landmark_record_sha256",
            "origin_sha256",
            "parent_event_cluster_id",
            "registry_sha256",
        },
        name="score bridge endpoint row",
    )
    _identifier(row["city_id"], name="endpoint row city id")
    _identifier(row["event_id"], name="endpoint row event id")
    _identifier(row["parent_event_cluster_id"], name="endpoint row parent cluster")
    for field in (
        "endpoint_assessment_sha256",
        "endpoint_binding_sha256",
        "endpoint_parameters_sha256",
        "evidence_sha256",
        "graph_sha256",
        "information_regime_sha256",
        "issue_time_snapshot_sha256",
        "landmark_policy_sha256",
        "landmark_record_sha256",
        "origin_sha256",
        "registry_sha256",
    ):
        _sha256_hex(row[field], name=f"endpoint row {field}")
    _parse_time(row["issue_at"], name="endpoint row issue_at")
    try:
        EndpointState(row["endpoint_state"])
    except (TypeError, ValueError) as exc:
        raise FH1ScoreBridgeError("invalid endpoint row state") from exc
    return row


def _validate_prediction_manifest_row(row: object) -> dict[str, Any]:
    row = _exact_keys(
        row,
        {
            "candidate_result_sha256",
            "candidate_status",
            "city_id",
            "comparator_result_sha256",
            "comparator_status",
            "endpoint_parameters_sha256",
            "event_id",
            "graph_sha256",
            "information_regime_sha256",
            "issue_at",
            "issue_time_snapshot_sha256",
            "landmark_policy_sha256",
            "landmark_record_sha256",
            "origin_sha256",
            "paired_probability_record_sha256",
            "parent_event_cluster_id",
            "prediction_issued_at",
            "registry_sha256",
            "repeat_id",
        },
        name="score bridge prediction row",
    )
    for field in ("city_id", "event_id", "parent_event_cluster_id", "repeat_id"):
        _identifier(row[field], name=f"prediction row {field}")
    for field in (
        "candidate_result_sha256",
        "comparator_result_sha256",
        "endpoint_parameters_sha256",
        "graph_sha256",
        "information_regime_sha256",
        "issue_time_snapshot_sha256",
        "landmark_policy_sha256",
        "landmark_record_sha256",
        "origin_sha256",
        "paired_probability_record_sha256",
        "registry_sha256",
    ):
        _sha256_hex(row[field], name=f"prediction row {field}")
    _parse_time(row["prediction_issued_at"], name="prediction row issued_at")
    _parse_time(row["issue_at"], name="prediction row issue_at")
    if row["prediction_issued_at"] != row["issue_at"]:
        raise FH1ScoreBridgeError("prediction row issued_at must equal issue_at")
    for field in ("candidate_status", "comparator_status"):
        try:
            ProbabilityResultStatus(row[field])
        except (TypeError, ValueError) as exc:
            raise FH1ScoreBridgeError(f"invalid prediction row {field}") from exc
    return row


def _score_bridge_counts(
    endpoint_rows: list[dict[str, Any]],
    prediction_rows: list[dict[str, Any]],
    *,
    repeat_count: int,
) -> dict[str, Any]:
    endpoint_counts = Counter(row["endpoint_state"] for row in endpoint_rows)
    candidate_counts = Counter(row["candidate_status"] for row in prediction_rows)
    comparator_counts = Counter(row["comparator_status"] for row in prediction_rows)
    return {
        "admitted_event_count": len(endpoint_rows),
        "admitted_parent_event_cluster_count": len(
            {row["parent_event_cluster_id"] for row in endpoint_rows}
        ),
        "candidate_prediction_status_counts": {
            status.value: candidate_counts[status.value] for status in ProbabilityResultStatus
        },
        "comparator_prediction_status_counts": {
            status.value: comparator_counts[status.value] for status in ProbabilityResultStatus
        },
        "endpoint_state_counts": {
            state.value: endpoint_counts[state.value] for state in EndpointState
        },
        "paired_prediction_record_count": len(prediction_rows),
        "repeat_count": repeat_count,
    }


def _validate_score_bridge_counts(
    counts: object, expected_counts: dict[str, Any]
) -> dict[str, Any]:
    counts = _exact_keys(counts, set(expected_counts), name="score bridge counts")
    top_level_bounds = {
        "admitted_event_count": MAX_ADMITTED_EVENTS,
        "admitted_parent_event_cluster_count": MAX_ADMITTED_EVENTS,
        "paired_prediction_record_count": MAX_PAIRED_RECORDS,
        "repeat_count": MAX_REPEATS,
    }
    for field, maximum in top_level_bounds.items():
        observed = _exact_int(
            counts[field], name=f"score bridge {field}", minimum=0, maximum=maximum
        )
        if observed != expected_counts[field]:
            raise FH1ScoreBridgeError(f"score bridge counts drifted: {field}")
    nested_bounds = {
        "candidate_prediction_status_counts": MAX_PAIRED_RECORDS,
        "comparator_prediction_status_counts": MAX_PAIRED_RECORDS,
        "endpoint_state_counts": MAX_ADMITTED_EVENTS,
    }
    for field, maximum in nested_bounds.items():
        expected = expected_counts[field]
        observed = _exact_keys(counts[field], set(expected), name=f"score bridge {field}")
        for state, expected_value in expected.items():
            value = _exact_int(
                observed[state],
                name=f"score bridge {field} {state}",
                minimum=0,
                maximum=maximum,
            )
            if value != expected_value:
                raise FH1ScoreBridgeError(f"score bridge counts drifted: {field} {state}")
    return counts


def _require_strict_endpoint_row_order(rows: list[dict[str, Any]]) -> None:
    previous: str | None = None
    for row in rows:
        current = row["event_id"]
        if previous is not None and current <= previous:
            raise FH1ScoreBridgeError("endpoint rows are not unique and canonical")
        previous = current


def _require_strict_prediction_row_order(rows: list[dict[str, Any]]) -> None:
    previous: tuple[str, str] | None = None
    for row in rows:
        current = (row["event_id"], row["repeat_id"])
        if previous is not None and current <= previous:
            raise FH1ScoreBridgeError("prediction rows are not unique and canonical")
        previous = current


def _require_exact_cartesian_prediction_rows(
    endpoint_rows: list[dict[str, Any]],
    repeat_ids: list[str],
    prediction_rows: list[dict[str, Any]],
) -> None:
    expected_count = len(endpoint_rows) * len(repeat_ids)
    if expected_count > MAX_PAIRED_RECORDS:
        raise FH1ScoreBridgeError("admitted-event by repeat Cartesian roster cap exceeded")
    if len(prediction_rows) != expected_count:
        raise FH1ScoreBridgeError("prediction rows do not form the exact Cartesian roster")
    position = 0
    for endpoint in endpoint_rows:
        event_id = endpoint["event_id"]
        for repeat_id in repeat_ids:
            row = prediction_rows[position]
            if row["event_id"] != event_id or row["repeat_id"] != repeat_id:
                raise FH1ScoreBridgeError("prediction rows do not form the exact Cartesian roster")
            position += 1


class FH1ScoreBridgeManifest(_FactoryArtifact):
    """Exact admitted-event endpoint and event-by-repeat prediction accounting."""

    __slots__ = ("_canonical_bytes", "_manifest_sha256", "_provenance")

    @property
    def manifest_sha256(self) -> str:
        _validated_score_bridge_manifest_payload(self)
        return self._manifest_sha256

    @property
    def counts(self) -> dict[str, Any]:
        return json.loads(json.dumps(_validated_score_bridge_manifest_payload(self)["counts"]))

    @property
    def endpoint_roster_sha256(self) -> str:
        return str(_validated_score_bridge_manifest_payload(self)["endpoint_roster_sha256"])

    @property
    def prediction_roster_sha256(self) -> str:
        return str(_validated_score_bridge_manifest_payload(self)["prediction_roster_sha256"])

    @property
    def brier_materialization_eligible(self) -> bool:
        payload = _validated_score_bridge_manifest_payload(self)
        return payload["brier_materialization"]["full_roster_binary_requirement_satisfied"]

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_score_bridge_manifest_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    def canonical_json_bytes(self) -> bytes:
        _validated_score_bridge_manifest_payload(self)
        return bytes(self._canonical_bytes)


def _validated_score_bridge_manifest_payload(manifest: FH1ScoreBridgeManifest) -> dict[str, Any]:
    payload = _artifact_payload(
        manifest,
        exact_type=FH1ScoreBridgeManifest,
        provenance=_SCORE_BRIDGE_MANIFEST_PROVENANCE,
        digest_slot="_manifest_sha256",
        name="F-H1 score bridge manifest",
        maximum_canonical_bytes=MAX_SCORE_BRIDGE_MANIFEST_CANONICAL_BYTES,
    )
    _exact_keys(
        payload,
        {
            "authority",
            "brier_materialization",
            "counts",
            "endpoint_roster_sha256",
            "endpoint_rows",
            "common_endpoint_parameters_sha256",
            "landmark_manifest_sha256",
            "landmark_policy_sha256",
            "prediction_roster_sha256",
            "prediction_rows",
            "purpose",
            "reason_codes",
            "repeat_ids",
            "repeat_roster_sha256",
            "schema_version",
            "screened_event_manifest_sha256",
            "score_design_sha256",
        },
        name="F-H1 score bridge manifest",
    )
    if payload["schema_version"] != SCORE_BRIDGE_MANIFEST_SCHEMA_VERSION:
        raise FH1ScoreBridgeError("unsupported score-bridge-manifest schema")
    for field in (
        "endpoint_roster_sha256",
        "landmark_manifest_sha256",
        "landmark_policy_sha256",
        "prediction_roster_sha256",
        "repeat_roster_sha256",
        "score_design_sha256",
        "screened_event_manifest_sha256",
    ):
        _sha256_hex(payload[field], name=f"score bridge {field}")
    repeat_ids = payload["repeat_ids"]
    if type(repeat_ids) is not list or not repeat_ids or len(repeat_ids) > MAX_REPEATS:
        raise FH1ScoreBridgeError("manifest repeat ids must be a non-empty bounded array")
    checked_repeats = [_identifier(value, name="manifest repeat id") for value in repeat_ids]
    if checked_repeats != sorted(checked_repeats) or len(set(checked_repeats)) != len(
        checked_repeats
    ):
        raise FH1ScoreBridgeError("manifest repeat ids must be unique and canonical")
    endpoint_rows = payload["endpoint_rows"]
    prediction_rows = payload["prediction_rows"]
    if type(endpoint_rows) is not list or len(endpoint_rows) > MAX_ADMITTED_EVENTS:
        raise FH1ScoreBridgeError("endpoint rows must be a bounded array")
    if type(prediction_rows) is not list or len(prediction_rows) > MAX_PAIRED_RECORDS:
        raise FH1ScoreBridgeError("prediction rows must be a bounded array")
    endpoints = [_validate_endpoint_manifest_row(row) for row in endpoint_rows]
    predictions = [_validate_prediction_manifest_row(row) for row in prediction_rows]
    _require_strict_endpoint_row_order(endpoints)
    _require_strict_prediction_row_order(predictions)
    endpoint_parameter_digests = {row["endpoint_parameters_sha256"] for row in endpoints}
    if len(endpoint_parameter_digests) > 1:
        raise FH1ScoreBridgeError("endpoint K/D/H and candidate policy differ across events")
    expected_common_parameters = (
        None if not endpoint_parameter_digests else next(iter(endpoint_parameter_digests))
    )
    if payload["common_endpoint_parameters_sha256"] != expected_common_parameters:
        raise FH1ScoreBridgeError("common endpoint-parameters summary drifted")
    repeat_count = (
        payload["counts"].get("repeat_count") if type(payload["counts"]) is dict else None
    )
    repeat_count = _exact_int(
        repeat_count, name="manifest repeat count", minimum=1, maximum=MAX_REPEATS
    )
    if repeat_count != len(checked_repeats):
        raise FH1ScoreBridgeError("manifest repeat count and exact roster disagree")
    _require_exact_cartesian_prediction_rows(endpoints, checked_repeats, predictions)
    expected_counts = _score_bridge_counts(endpoints, predictions, repeat_count=repeat_count)
    _validate_score_bridge_counts(payload["counts"], expected_counts)
    if sum(expected_counts["endpoint_state_counts"].values()) != len(endpoints):
        raise FH1ScoreBridgeError("endpoint-state denominator identity failed")
    if any(
        sum(expected_counts[field].values()) != len(predictions)
        for field in (
            "candidate_prediction_status_counts",
            "comparator_prediction_status_counts",
        )
    ):
        raise FH1ScoreBridgeError("prediction-status denominator identity failed")
    for position, row in enumerate(predictions):
        endpoint = endpoints[position // repeat_count]
        if any(
            row[field] != endpoint[field]
            for field in (
                "city_id",
                "endpoint_parameters_sha256",
                "event_id",
                "graph_sha256",
                "information_regime_sha256",
                "issue_at",
                "issue_time_snapshot_sha256",
                "landmark_policy_sha256",
                "landmark_record_sha256",
                "origin_sha256",
                "parent_event_cluster_id",
                "registry_sha256",
            )
        ):
            raise FH1ScoreBridgeError("prediction row and endpoint summary disagree")
        if row["prediction_issued_at"] != endpoint["issue_at"]:
            raise FH1ScoreBridgeError("prediction issuance time and endpoint issue time disagree")
    if payload["endpoint_roster_sha256"] != _sha256(_canonical_bytes(endpoints)):
        raise FH1ScoreBridgeError("endpoint roster digest drifted")
    if payload["prediction_roster_sha256"] != _sha256(_canonical_bytes(predictions)):
        raise FH1ScoreBridgeError("prediction roster digest drifted")
    materialization = _exact_keys(
        payload["brier_materialization"],
        {
            "complete_case_filter_permitted",
            "full_roster_binary_requirement_satisfied",
            "materialized",
            "unknown_endpoint_action",
        },
        name="Brier materialization summary",
    )
    binary_requirement_satisfied = (
        expected_counts["admitted_event_count"] > 0
        and expected_counts["endpoint_state_counts"][EndpointState.UNKNOWN.value] == 0
    )
    expected_materialization_bools = {
        "complete_case_filter_permitted": False,
        "full_roster_binary_requirement_satisfied": binary_requirement_satisfied,
        "materialized": False,
    }
    for field, expected in expected_materialization_bools.items():
        _exact_bool(materialization[field], name=f"Brier materialization {field}")
        if materialization[field] is not expected:
            raise FH1ScoreBridgeError("manifest cannot expose a score or complete-case filter")
    if (
        type(materialization["unknown_endpoint_action"]) is not str
        or materialization["unknown_endpoint_action"] != "BLOCK_ENTIRE_MATERIALIZER"
    ):
        raise FH1ScoreBridgeError("manifest cannot expose a score or complete-case filter")
    _checked_envelope(payload, name="score bridge manifest")
    return payload


def _preflight_score_bridge_collections(
    landmark_input: LandmarkValidationInput,
    endpoint_inputs: tuple[EndpointValidationInput, ...],
    paired_probability_inputs: tuple[PairedProbabilityValidationInput, ...],
) -> None:
    if type(landmark_input) is not LandmarkValidationInput:
        raise TypeError("landmark input must have exact type LandmarkValidationInput")
    if type(landmark_input.record_inputs) is not tuple:
        raise TypeError("landmark record_inputs must be an immutable tuple")
    if len(landmark_input.record_inputs) > MAX_LANDMARK_MASTER_EVENTS:
        raise FH1ScoreBridgeError("landmark master event cap exceeded")
    if type(endpoint_inputs) is not tuple:
        raise TypeError("endpoint_inputs must be an immutable tuple")
    if len(endpoint_inputs) > MAX_ADMITTED_EVENTS:
        raise FH1ScoreBridgeError("endpoint-binding cap exceeded")
    if type(paired_probability_inputs) is not tuple:
        raise TypeError("paired_probability_inputs must be an immutable tuple")
    if len(paired_probability_inputs) > MAX_PAIRED_RECORDS:
        raise FH1ScoreBridgeError("paired-probability cap exceeded")


def _assemble_score_bridge_inputs(
    landmark_input: LandmarkValidationInput,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInput, ...],
    paired_probability_inputs: tuple[PairedProbabilityValidationInput, ...],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    _preflight_score_bridge_collections(landmark_input, endpoint_inputs, paired_probability_inputs)
    landmark_rows, landmark_payloads = _landmark_manifest_rows(landmark_input)
    landmark_index = _landmark_master_index(landmark_input, landmark_payloads)
    design = _validated_score_design_payload(score_design)
    roster = _validated_repeat_roster_payload(repeat_roster)
    if design["repeat_roster_sha256"] != repeat_roster._roster_sha256:
        raise FH1ScoreBridgeError("score design and repeat roster disagree")
    if (
        design["screened_event_manifest_sha256"]
        != landmark_input.screened_event_manifest.manifest_sha256
        or design["landmark_policy_sha256"] != landmark_input.policy.policy_sha256
    ):
        raise FH1ScoreBridgeError("score design is bound to a different landmark master roster")
    admitted = {
        row["event_id"]: row
        for row in landmark_rows
        if row["admitted"] and row["disposition"] == LandmarkDisposition.ADMITTED.value
    }
    expected_prediction_count = len(admitted) * len(roster["repeat_ids"])
    if expected_prediction_count > MAX_PAIRED_RECORDS:
        raise FH1ScoreBridgeError("admitted-event by repeat Cartesian roster cap exceeded")
    city_by_cluster = {
        row["parent_event_cluster_id"]: row["city_id"]
        for row in design["parent_cluster_city_mapping"]
    }
    admitted_clusters = {row["parent_event_cluster_id"] for row in admitted.values()}
    if set(city_by_cluster) != admitted_clusters:
        raise FH1ScoreBridgeError(
            "design city mapping must exactly cover the admitted parent-cluster roster"
        )
    endpoint_rows: list[dict[str, Any]] = []
    endpoint_payloads: dict[str, dict[str, Any]] = {}
    for endpoint_input in endpoint_inputs:
        payload = _validated_endpoint_input_against_master(
            endpoint_input, landmark_input, landmark_index
        )
        binding = endpoint_input.binding
        event_id = payload["event_id"]
        if event_id in endpoint_payloads:
            raise FH1ScoreBridgeError("duplicate endpoint binding for one event")
        endpoint_payloads[event_id] = payload
        endpoint_rows.append(
            _endpoint_manifest_row(
                binding, city_id=city_by_cluster[payload["parent_event_cluster_id"]]
            )
        )
    if set(endpoint_payloads) != set(admitted):
        raise FH1ScoreBridgeError("endpoint bindings must equal the admitted event set exactly")
    for event_id, payload in endpoint_payloads.items():
        landmark = admitted[event_id]
        if (
            payload["parent_event_cluster_id"] != landmark["parent_event_cluster_id"]
            or payload["landmark_record_sha256"] != landmark["landmark_record_sha256"]
        ):
            raise FH1ScoreBridgeError("endpoint binding and admitted landmark disagree")
    prediction_rows: list[dict[str, Any]] = []
    seen_receipts: set[str] = set()
    for paired_input in paired_probability_inputs:
        payload = _validated_paired_probability_input_against_master(
            paired_input,
            landmark_input,
            landmark_index,
            score_design,
            design,
            repeat_roster,
            roster,
        )
        record = paired_input.record
        prediction_rows.append(_prediction_manifest_row(record))
        for receipt in (
            payload["candidate"]["receipt_sha256"],
            payload["comparator"]["receipt_sha256"],
        ):
            if receipt in seen_receipts:
                raise FH1ScoreBridgeError(
                    "one result receipt cannot represent multiple prediction cells"
                )
            seen_receipts.add(receipt)
        endpoint = endpoint_payloads.get(payload["event_id"])
        if endpoint is None:
            raise FH1ScoreBridgeError("prediction supplied for a non-admitted event")
        if (
            payload["score_design_sha256"] != score_design._design_sha256
            or payload["repeat_roster_sha256"] != repeat_roster._roster_sha256
            or any(
                payload[field] != endpoint[field]
                for field in (
                    "graph_sha256",
                    "information_regime_sha256",
                    "issue_at",
                    "issue_time_snapshot_sha256",
                    "landmark_policy_sha256",
                    "landmark_record_sha256",
                    "origin_sha256",
                    "parent_event_cluster_id",
                    "registry_sha256",
                )
            )
            or payload["endpoint_parameters_sha256"] != endpoint["parameters_sha256"]
            or payload["city_id"] != city_by_cluster[payload["parent_event_cluster_id"]]
            or payload["prediction_issued_at"] != endpoint["issue_at"]
        ):
            raise FH1ScoreBridgeError("prediction and its design/endpoint binding disagree")
    endpoint_rows.sort(key=lambda row: row["event_id"])
    prediction_rows.sort(key=lambda row: (row["event_id"], row["repeat_id"]))
    _require_strict_endpoint_row_order(endpoint_rows)
    _require_strict_prediction_row_order(prediction_rows)
    try:
        _require_exact_cartesian_prediction_rows(
            endpoint_rows, roster["repeat_ids"], prediction_rows
        )
    except FH1ScoreBridgeError as exc:
        if "exact Cartesian roster" in str(exc):
            raise FH1ScoreBridgeError(
                "paired predictions must exactly cover admitted events times the repeat roster"
            ) from exc
        raise
    return endpoint_rows, prediction_rows


def build_score_bridge_manifest(
    landmark_input: LandmarkValidationInput,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInput, ...],
    paired_probability_inputs: tuple[PairedProbabilityValidationInput, ...],
) -> FH1ScoreBridgeManifest:
    endpoint_rows, prediction_rows = _assemble_score_bridge_inputs(
        landmark_input,
        score_design,
        repeat_roster,
        endpoint_inputs,
        paired_probability_inputs,
    )
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "brier_materialization": {
            "complete_case_filter_permitted": False,
            "full_roster_binary_requirement_satisfied": bool(endpoint_rows)
            and all(row["endpoint_state"] != EndpointState.UNKNOWN.value for row in endpoint_rows),
            "materialized": False,
            "unknown_endpoint_action": "BLOCK_ENTIRE_MATERIALIZER",
        },
        "counts": _score_bridge_counts(
            endpoint_rows, prediction_rows, repeat_count=len(repeat_roster.repeat_ids)
        ),
        "common_endpoint_parameters_sha256": (
            None if not endpoint_rows else endpoint_rows[0]["endpoint_parameters_sha256"]
        ),
        "endpoint_roster_sha256": _sha256(_canonical_bytes(endpoint_rows)),
        "endpoint_rows": endpoint_rows,
        "landmark_manifest_sha256": landmark_input.manifest.manifest_sha256,
        "landmark_policy_sha256": landmark_input.policy.policy_sha256,
        "prediction_roster_sha256": _sha256(_canonical_bytes(prediction_rows)),
        "prediction_rows": prediction_rows,
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "repeat_ids": list(repeat_roster.repeat_ids),
        "repeat_roster_sha256": repeat_roster.roster_sha256,
        "schema_version": SCORE_BRIDGE_MANIFEST_SCHEMA_VERSION,
        "score_design_sha256": score_design.design_sha256,
        "screened_event_manifest_sha256": (landmark_input.screened_event_manifest.manifest_sha256),
    }
    result = object.__new__(FH1ScoreBridgeManifest)
    raw = _canonical_bytes(payload)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_manifest_sha256", _sha256(raw))
    object.__setattr__(result, "_provenance", _SCORE_BRIDGE_MANIFEST_PROVENANCE)
    _validated_score_bridge_manifest_payload(result)
    return result


def validate_score_bridge_manifest(
    manifest: FH1ScoreBridgeManifest,
    *,
    landmark_input: LandmarkValidationInput,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInput, ...],
    paired_probability_inputs: tuple[PairedProbabilityValidationInput, ...],
) -> bool:
    _validated_score_bridge_manifest_payload(manifest)
    regenerated = build_score_bridge_manifest(
        landmark_input,
        score_design,
        repeat_roster,
        endpoint_inputs,
        paired_probability_inputs,
    )
    if manifest._canonical_bytes != regenerated._canonical_bytes:
        raise FH1ScoreBridgeError("score bridge manifest differs from deterministic re-evaluation")
    return True


def _mean(values: list[float]) -> float:
    if not values:
        raise FH1ScoreBridgeError("cannot average an empty diagnostic stratum")
    return math.fsum(values) / len(values)


def _score_result(row: dict[str, Any], outcome: float) -> tuple[float, bool]:
    if ProbabilityResultStatus(row["status"]) is ProbabilityResultStatus.FAILED:
        return 1.0, True
    probability = float.fromhex(row["probability_binary64_hex"])
    return (probability - outcome) ** 2, False


@dataclass(frozen=True, slots=True)
class _EventScore:
    event_id: str
    parent_event_cluster_id: str
    city_id: str
    candidate_score: float
    comparator_score: float
    candidate_failure_count: int
    comparator_failure_count: int
    candidate_only_failure_count: int
    comparator_only_failure_count: int
    joint_failure_count: int


class FH1ClusterBrierDiagnostic(_FactoryArtifact):
    """Cluster- and city-specific descriptive Brier rows, without inference."""

    __slots__ = ("_canonical_bytes", "_diagnostic_sha256", "_provenance")

    @property
    def diagnostic_sha256(self) -> str:
        _validated_cluster_brier_payload(self)
        return self._diagnostic_sha256

    @property
    def cluster_rows(self) -> tuple[dict[str, Any], ...]:
        rows = _validated_cluster_brier_payload(self)["cluster_rows"]
        return tuple(json.loads(json.dumps(row)) for row in rows)

    @property
    def city_rows(self) -> tuple[dict[str, Any], ...]:
        rows = _validated_cluster_brier_payload(self)["city_rows"]
        return tuple(json.loads(json.dumps(row)) for row in rows)

    @property
    def summary(self) -> dict[str, Any]:
        return json.loads(json.dumps(_validated_cluster_brier_payload(self)["summary"]))

    @property
    def establishes_scientific_evidence_by_itself(self) -> bool:
        _validated_cluster_brier_payload(self)
        return False

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_cluster_brier_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    def canonical_json_bytes(self) -> bytes:
        _validated_cluster_brier_payload(self)
        return bytes(self._canonical_bytes)


def _canonical_score_hex(value: float, *, name: str, difference: bool = False) -> str:
    if not math.isfinite(value):
        raise FH1ScoreBridgeError(f"{name} is non-finite")
    lower, upper = (-1.0, 1.0) if difference else (0.0, 1.0)
    if not lower <= value <= upper:
        raise FH1ScoreBridgeError(f"{name} is outside its mathematical range")
    if value == 0.0:
        value = 0.0
    return value.hex()


def _validated_cluster_row(row: object) -> dict[str, Any]:
    row = _exact_keys(
        row,
        {
            "candidate_brier_binary64_hex",
            "candidate_failure_count",
            "candidate_only_failure_count",
            "candidate_minus_comparator_binary64_hex",
            "city_id",
            "comparator_brier_binary64_hex",
            "comparator_failure_count",
            "comparator_only_failure_count",
            "event_count",
            "joint_failure_count",
            "parent_event_cluster_id",
            "paired_attempt_count",
        },
        name="cluster Brier row",
    )
    _identifier(row["parent_event_cluster_id"], name="cluster Brier parent cluster id")
    _identifier(row["city_id"], name="cluster Brier city id")
    event_count = _exact_int(
        row["event_count"], name="cluster event count", minimum=1, maximum=MAX_ADMITTED_EVENTS
    )
    attempts = _exact_int(
        row["paired_attempt_count"],
        name="cluster paired attempts",
        minimum=event_count,
        maximum=MAX_PAIRED_RECORDS,
    )
    for field in (
        "candidate_failure_count",
        "candidate_only_failure_count",
        "comparator_failure_count",
        "comparator_only_failure_count",
        "joint_failure_count",
    ):
        _exact_int(row[field], name=f"cluster {field}", minimum=0, maximum=attempts)
    if (
        row["candidate_failure_count"]
        != row["candidate_only_failure_count"] + row["joint_failure_count"]
        or row["comparator_failure_count"]
        != row["comparator_only_failure_count"] + row["joint_failure_count"]
        or row["candidate_only_failure_count"]
        + row["comparator_only_failure_count"]
        + row["joint_failure_count"]
        > attempts
    ):
        raise FH1ScoreBridgeError("cluster failure-category accounting drifted")
    candidate_hex = _canonical_finite_binary64_hex(
        row["candidate_brier_binary64_hex"],
        name="candidate cluster Brier",
        minimum=0.0,
        maximum=1.0,
        reject_negative_zero=True,
    )
    comparator_hex = _canonical_finite_binary64_hex(
        row["comparator_brier_binary64_hex"],
        name="comparator cluster Brier",
        minimum=0.0,
        maximum=1.0,
        reject_negative_zero=True,
    )
    difference_hex = _canonical_finite_binary64_hex(
        row["candidate_minus_comparator_binary64_hex"],
        name="cluster Brier difference",
        minimum=-1.0,
        maximum=1.0,
        reject_negative_zero=True,
    )
    expected_difference = (float.fromhex(candidate_hex) - float.fromhex(comparator_hex)).hex()
    if difference_hex != expected_difference:
        raise FH1ScoreBridgeError("cluster Brier difference arithmetic drifted")
    return row


def _candidate_relative_direction(candidate_minus_comparator: float) -> str:
    if candidate_minus_comparator < 0.0:
        return "BENEFIT"
    if candidate_minus_comparator > 0.0:
        return "HARM"
    return "TIE"


def _city_rows_from_cluster_rows(cluster_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows_by_city: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in cluster_rows:
        rows_by_city[row["city_id"]].append(row)
    city_rows: list[dict[str, Any]] = []
    for city_id in sorted(rows_by_city):
        rows = rows_by_city[city_id]
        candidate = _mean([float.fromhex(row["candidate_brier_binary64_hex"]) for row in rows])
        comparator = _mean([float.fromhex(row["comparator_brier_binary64_hex"]) for row in rows])
        difference = candidate - comparator
        city_rows.append(
            {
                "admitted_event_count": sum(row["event_count"] for row in rows),
                "candidate_brier_parent_cluster_equal_binary64_hex": _canonical_score_hex(
                    candidate, name="candidate city Brier"
                ),
                "candidate_failure_count": sum(row["candidate_failure_count"] for row in rows),
                "candidate_only_failure_count": sum(
                    row["candidate_only_failure_count"] for row in rows
                ),
                "candidate_minus_comparator_parent_cluster_equal_binary64_hex": (
                    _canonical_score_hex(
                        difference,
                        name="city candidate-minus-comparator Brier",
                        difference=True,
                    )
                ),
                "candidate_relative_direction": _candidate_relative_direction(difference),
                "city_id": city_id,
                "comparator_brier_parent_cluster_equal_binary64_hex": _canonical_score_hex(
                    comparator, name="comparator city Brier"
                ),
                "comparator_failure_count": sum(row["comparator_failure_count"] for row in rows),
                "comparator_only_failure_count": sum(
                    row["comparator_only_failure_count"] for row in rows
                ),
                "joint_failure_count": sum(row["joint_failure_count"] for row in rows),
                "paired_attempt_count": sum(row["paired_attempt_count"] for row in rows),
                "parent_event_cluster_count": len(rows),
            }
        )
    return city_rows


def _validated_city_row(row: object) -> dict[str, Any]:
    row = _exact_keys(
        row,
        {
            "admitted_event_count",
            "candidate_brier_parent_cluster_equal_binary64_hex",
            "candidate_failure_count",
            "candidate_only_failure_count",
            "candidate_minus_comparator_parent_cluster_equal_binary64_hex",
            "candidate_relative_direction",
            "city_id",
            "comparator_brier_parent_cluster_equal_binary64_hex",
            "comparator_failure_count",
            "comparator_only_failure_count",
            "joint_failure_count",
            "paired_attempt_count",
            "parent_event_cluster_count",
        },
        name="city Brier row",
    )
    _identifier(row["city_id"], name="city Brier city id")
    cluster_count = _exact_int(
        row["parent_event_cluster_count"],
        name="city parent cluster count",
        minimum=1,
        maximum=MAX_ADMITTED_EVENTS,
    )
    event_count = _exact_int(
        row["admitted_event_count"],
        name="city admitted event count",
        minimum=cluster_count,
        maximum=MAX_ADMITTED_EVENTS,
    )
    attempts = _exact_int(
        row["paired_attempt_count"],
        name="city paired attempts",
        minimum=event_count,
        maximum=MAX_PAIRED_RECORDS,
    )
    for field in (
        "candidate_failure_count",
        "candidate_only_failure_count",
        "comparator_failure_count",
        "comparator_only_failure_count",
        "joint_failure_count",
    ):
        _exact_int(row[field], name=f"city {field}", minimum=0, maximum=attempts)
    if (
        row["candidate_failure_count"]
        != row["candidate_only_failure_count"] + row["joint_failure_count"]
        or row["comparator_failure_count"]
        != row["comparator_only_failure_count"] + row["joint_failure_count"]
        or row["candidate_only_failure_count"]
        + row["comparator_only_failure_count"]
        + row["joint_failure_count"]
        > attempts
    ):
        raise FH1ScoreBridgeError("city failure-category accounting drifted")
    candidate_hex = _canonical_finite_binary64_hex(
        row["candidate_brier_parent_cluster_equal_binary64_hex"],
        name="candidate city Brier",
        minimum=0.0,
        maximum=1.0,
        reject_negative_zero=True,
    )
    comparator_hex = _canonical_finite_binary64_hex(
        row["comparator_brier_parent_cluster_equal_binary64_hex"],
        name="comparator city Brier",
        minimum=0.0,
        maximum=1.0,
        reject_negative_zero=True,
    )
    difference_hex = _canonical_finite_binary64_hex(
        row["candidate_minus_comparator_parent_cluster_equal_binary64_hex"],
        name="city Brier difference",
        minimum=-1.0,
        maximum=1.0,
        reject_negative_zero=True,
    )
    difference = float.fromhex(candidate_hex) - float.fromhex(comparator_hex)
    if difference_hex != difference.hex():
        raise FH1ScoreBridgeError("city Brier difference arithmetic drifted")
    expected_direction = _candidate_relative_direction(difference)
    if row["candidate_relative_direction"] != expected_direction:
        raise FH1ScoreBridgeError("city candidate-relative direction drifted")
    return row


def _validated_cluster_brier_payload(diagnostic: FH1ClusterBrierDiagnostic) -> dict[str, Any]:
    payload = _artifact_payload(
        diagnostic,
        exact_type=FH1ClusterBrierDiagnostic,
        provenance=_CLUSTER_BRIER_PROVENANCE,
        digest_slot="_diagnostic_sha256",
        name="F-H1 cluster Brier diagnostic",
    )
    _exact_keys(
        payload,
        {
            "aggregation",
            "authority",
            "city_rows",
            "cluster_rows",
            "endpoint_roster_sha256",
            "inference",
            "metric_definition_sha256",
            "prediction_roster_sha256",
            "purpose",
            "reason_codes",
            "schema_version",
            "score_bridge_manifest_sha256",
            "score_design_sha256",
            "summary",
        },
        name="F-H1 cluster Brier diagnostic",
    )
    if payload["schema_version"] != CLUSTER_BRIER_SCHEMA_VERSION:
        raise FH1ScoreBridgeError("unsupported cluster-Brier schema")
    for field in (
        "endpoint_roster_sha256",
        "metric_definition_sha256",
        "prediction_roster_sha256",
        "score_bridge_manifest_sha256",
        "score_design_sha256",
    ):
        _sha256_hex(payload[field], name=f"cluster Brier {field}")
    if payload["metric_definition_sha256"] != _sha256(FH1_BRIER_METRIC_DEFINITION_RECORD):
        raise FH1ScoreBridgeError("cluster Brier metric definition drifted")
    rows = payload["cluster_rows"]
    if type(rows) is not list or not rows:
        raise FH1ScoreBridgeError("cluster Brier rows must be non-empty")
    checked_rows = [_validated_cluster_row(row) for row in rows]
    if checked_rows != sorted(checked_rows, key=lambda row: row["parent_event_cluster_id"]):
        raise FH1ScoreBridgeError("cluster Brier rows are not canonical")
    if len({row["parent_event_cluster_id"] for row in checked_rows}) != len(checked_rows):
        raise FH1ScoreBridgeError("cluster Brier diagnostic must contain one row per cluster")
    city_rows = payload["city_rows"]
    if type(city_rows) is not list or not city_rows:
        raise FH1ScoreBridgeError("city Brier rows must be non-empty")
    checked_city_rows = [_validated_city_row(row) for row in city_rows]
    if checked_city_rows != sorted(checked_city_rows, key=lambda row: row["city_id"]):
        raise FH1ScoreBridgeError("city Brier rows are not canonical")
    if len({row["city_id"] for row in checked_city_rows}) != len(checked_city_rows):
        raise FH1ScoreBridgeError("cluster Brier diagnostic must contain one row per city")
    expected_city_rows = _city_rows_from_cluster_rows(checked_rows)
    if checked_city_rows != expected_city_rows:
        raise FH1ScoreBridgeError("city Brier rows drifted from parent-cluster rows")
    aggregation = _exact_keys(
        payload["aggregation"],
        {
            "city_specific_descriptive_rows_primary",
            "city_weighting_in_cross_city_descriptive_summary",
            "cluster_weighting",
            "cross_city_inference_authorized",
            "cross_city_pooling_rule_status",
            "event_weighting_within_parent_cluster",
            "failed_prediction_loss",
            "pooled_summary_can_override_city_specific_rows",
            "raw_repeat_input_compatible",
            "reported_loss_label",
            "repeat_weighting_within_event",
            "valid_prediction_loss",
        },
        name="cluster Brier aggregation",
    )
    expected_aggregation_text = {
        "city_weighting_in_cross_city_descriptive_summary": "EQUAL",
        "cluster_weighting": "EQUAL_IN_DESCRIPTIVE_SUMMARY",
        "cross_city_pooling_rule_status": "NOT_FROZEN",
        "event_weighting_within_parent_cluster": "EQUAL",
        "failed_prediction_loss": "PRESPECIFIED_MAXIMUM_LOSS_ONE",
        "reported_loss_label": "FAILURE_PENALIZED_BRIER_LOSS",
        "repeat_weighting_within_event": "EQUAL",
        "valid_prediction_loss": "BINARY_BRIER_LOSS",
    }
    for field, expected in expected_aggregation_text.items():
        if type(aggregation[field]) is not str or aggregation[field] != expected:
            raise FH1ScoreBridgeError(f"cluster Brier aggregation {field} drifted")
    expected_aggregation_bools = {
        "city_specific_descriptive_rows_primary": True,
        "cross_city_inference_authorized": False,
        "pooled_summary_can_override_city_specific_rows": False,
        "raw_repeat_input_compatible": False,
    }
    for field, expected in expected_aggregation_bools.items():
        _exact_bool(aggregation[field], name=f"cluster Brier aggregation {field}")
        if aggregation[field] is not expected:
            raise FH1ScoreBridgeError(f"cluster Brier aggregation {field} drifted")
    if payload["inference"] != {
        "confidence_interval": None,
        "hypothesis_test": None,
        "p_value": None,
        "status": "NOT_IMPLEMENTED_NOT_AUTHORIZED",
        "standard_error": None,
    }:
        raise FH1ScoreBridgeError("cluster Brier diagnostic cannot carry inference")
    summary = _exact_keys(
        payload["summary"],
        {
            "admitted_event_count",
            "benefit_city_count",
            "candidate_brier_cluster_equal_binary64_hex",
            "candidate_brier_cross_city_equal_binary64_hex",
            "candidate_failure_count",
            "candidate_only_failure_count",
            "candidate_minus_comparator_cluster_equal_binary64_hex",
            "candidate_minus_comparator_cross_city_equal_binary64_hex",
            "city_count",
            "comparator_brier_cluster_equal_binary64_hex",
            "comparator_brier_cross_city_equal_binary64_hex",
            "comparator_failure_count",
            "comparator_only_failure_count",
            "harm_city_count",
            "joint_failure_count",
            "opposite_nonzero_city_directions_present",
            "parent_event_cluster_count",
            "paired_attempt_count",
            "tie_city_count",
        },
        name="cluster Brier summary",
    )
    expected_ints = {
        "admitted_event_count": sum(row["event_count"] for row in checked_rows),
        "benefit_city_count": sum(
            row["candidate_relative_direction"] == "BENEFIT" for row in checked_city_rows
        ),
        "candidate_failure_count": sum(row["candidate_failure_count"] for row in checked_rows),
        "candidate_only_failure_count": sum(
            row["candidate_only_failure_count"] for row in checked_rows
        ),
        "comparator_failure_count": sum(row["comparator_failure_count"] for row in checked_rows),
        "comparator_only_failure_count": sum(
            row["comparator_only_failure_count"] for row in checked_rows
        ),
        "city_count": len(checked_city_rows),
        "harm_city_count": sum(
            row["candidate_relative_direction"] == "HARM" for row in checked_city_rows
        ),
        "joint_failure_count": sum(row["joint_failure_count"] for row in checked_rows),
        "parent_event_cluster_count": len(checked_rows),
        "paired_attempt_count": sum(row["paired_attempt_count"] for row in checked_rows),
        "tie_city_count": sum(
            row["candidate_relative_direction"] == "TIE" for row in checked_city_rows
        ),
    }
    for field, expected in expected_ints.items():
        if type(summary[field]) is not int or summary[field] != expected:
            raise FH1ScoreBridgeError(f"cluster Brier summary {field} drifted")
    candidate = _mean([float.fromhex(row["candidate_brier_binary64_hex"]) for row in checked_rows])
    comparator = _mean(
        [float.fromhex(row["comparator_brier_binary64_hex"]) for row in checked_rows]
    )
    candidate_cross_city = _mean(
        [
            float.fromhex(row["candidate_brier_parent_cluster_equal_binary64_hex"])
            for row in checked_city_rows
        ]
    )
    comparator_cross_city = _mean(
        [
            float.fromhex(row["comparator_brier_parent_cluster_equal_binary64_hex"])
            for row in checked_city_rows
        ]
    )
    expected_score_fields = {
        "candidate_brier_cluster_equal_binary64_hex": candidate.hex(),
        "candidate_brier_cross_city_equal_binary64_hex": candidate_cross_city.hex(),
        "comparator_brier_cluster_equal_binary64_hex": comparator.hex(),
        "comparator_brier_cross_city_equal_binary64_hex": comparator_cross_city.hex(),
        "candidate_minus_comparator_cluster_equal_binary64_hex": (candidate - comparator).hex(),
        "candidate_minus_comparator_cross_city_equal_binary64_hex": (
            candidate_cross_city - comparator_cross_city
        ).hex(),
    }
    for field, expected in expected_score_fields.items():
        _canonical_finite_binary64_hex(
            summary[field],
            name=f"cluster Brier summary {field}",
            minimum=-1.0 if "minus" in field else 0.0,
            maximum=1.0,
            reject_negative_zero=True,
        )
        if summary[field] != expected:
            raise FH1ScoreBridgeError(f"cluster Brier summary {field} arithmetic drifted")
    opposite_nonzero = (
        expected_ints["benefit_city_count"] > 0 and expected_ints["harm_city_count"] > 0
    )
    _exact_bool(
        summary["opposite_nonzero_city_directions_present"],
        name="opposite nonzero city directions flag",
    )
    if summary["opposite_nonzero_city_directions_present"] is not opposite_nonzero:
        raise FH1ScoreBridgeError("opposite nonzero city directions flag drifted")
    _checked_envelope(payload, name="cluster Brier diagnostic")
    return payload


def materialize_cluster_brier_diagnostic(
    score_bridge_manifest: FH1ScoreBridgeManifest,
    *,
    landmark_input: LandmarkValidationInput,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInput, ...],
    paired_probability_inputs: tuple[PairedProbabilityValidationInput, ...],
) -> FH1ClusterBrierDiagnostic:
    """Materialize a descriptive diagnostic only for a complete binary endpoint roster."""

    validate_score_bridge_manifest(
        score_bridge_manifest,
        landmark_input=landmark_input,
        score_design=score_design,
        repeat_roster=repeat_roster,
        endpoint_inputs=endpoint_inputs,
        paired_probability_inputs=paired_probability_inputs,
    )
    manifest = _validated_score_bridge_manifest_payload(score_bridge_manifest)
    admitted_count = manifest["counts"]["admitted_event_count"]
    if admitted_count == 0:
        raise FH1ScoreBridgeError("zero admitted events are auditable but cannot be scored")
    endpoint_counts = manifest["counts"]["endpoint_state_counts"]
    if endpoint_counts[EndpointState.UNKNOWN.value] != 0:
        raise FH1ScoreBridgeError(
            "UNKNOWN endpoints retain the denominator and block the entire Brier materializer"
        )
    if (
        endpoint_counts[EndpointState.YES.value] + endpoint_counts[EndpointState.NO.value]
        != admitted_count
    ):
        raise FH1ScoreBridgeError(
            "Brier materialization requires an entirely binary endpoint roster"
        )
    records_by_event: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for paired_input in paired_probability_inputs:
        row = _validated_paired_probability_payload(paired_input.record)
        records_by_event[row["event_id"]].append(row)
    endpoint_state_by_event = {
        row["event_id"]: EndpointState(row["endpoint_state"]) for row in manifest["endpoint_rows"]
    }
    events: list[_EventScore] = []
    for event_id in sorted(records_by_event):
        rows = sorted(records_by_event[event_id], key=lambda row: row["repeat_id"])
        endpoint_state = endpoint_state_by_event.get(event_id)
        if endpoint_state not in {EndpointState.YES, EndpointState.NO}:
            raise FH1ScoreBridgeError("event does not have one joined binary endpoint")
        outcome = 1.0 if endpoint_state is EndpointState.YES else 0.0
        candidate_scores: list[float] = []
        comparator_scores: list[float] = []
        candidate_failures = 0
        comparator_failures = 0
        candidate_only_failures = 0
        comparator_only_failures = 0
        joint_failures = 0
        for row in rows:
            candidate_score, candidate_failed = _score_result(row["candidate"], outcome)
            comparator_score, comparator_failed = _score_result(row["comparator"], outcome)
            candidate_scores.append(candidate_score)
            comparator_scores.append(comparator_score)
            candidate_failures += int(candidate_failed)
            comparator_failures += int(comparator_failed)
            candidate_only_failures += int(candidate_failed and not comparator_failed)
            comparator_only_failures += int(comparator_failed and not candidate_failed)
            joint_failures += int(candidate_failed and comparator_failed)
        events.append(
            _EventScore(
                event_id=event_id,
                parent_event_cluster_id=rows[0]["parent_event_cluster_id"],
                city_id=rows[0]["city_id"],
                candidate_score=_mean(candidate_scores),
                comparator_score=_mean(comparator_scores),
                candidate_failure_count=candidate_failures,
                comparator_failure_count=comparator_failures,
                candidate_only_failure_count=candidate_only_failures,
                comparator_only_failure_count=comparator_only_failures,
                joint_failure_count=joint_failures,
            )
        )
    events_by_cluster: dict[str, list[_EventScore]] = defaultdict(list)
    for event in events:
        events_by_cluster[event.parent_event_cluster_id].append(event)
    cluster_rows: list[dict[str, Any]] = []
    repeat_count = len(repeat_roster.repeat_ids)
    for cluster_id in sorted(events_by_cluster):
        cluster_events = events_by_cluster[cluster_id]
        cities = {event.city_id for event in cluster_events}
        if len(cities) != 1:
            raise FH1ScoreBridgeError("one parent event cluster cannot span multiple cities")
        candidate = _mean([event.candidate_score for event in cluster_events])
        comparator = _mean([event.comparator_score for event in cluster_events])
        cluster_rows.append(
            {
                "candidate_brier_binary64_hex": _canonical_score_hex(
                    candidate, name="candidate cluster Brier"
                ),
                "candidate_failure_count": sum(
                    event.candidate_failure_count for event in cluster_events
                ),
                "candidate_only_failure_count": sum(
                    event.candidate_only_failure_count for event in cluster_events
                ),
                "candidate_minus_comparator_binary64_hex": _canonical_score_hex(
                    candidate - comparator,
                    name="cluster candidate-minus-comparator Brier",
                    difference=True,
                ),
                "city_id": next(iter(cities)),
                "comparator_brier_binary64_hex": _canonical_score_hex(
                    comparator, name="comparator cluster Brier"
                ),
                "comparator_failure_count": sum(
                    event.comparator_failure_count for event in cluster_events
                ),
                "comparator_only_failure_count": sum(
                    event.comparator_only_failure_count for event in cluster_events
                ),
                "event_count": len(cluster_events),
                "joint_failure_count": sum(event.joint_failure_count for event in cluster_events),
                "paired_attempt_count": len(cluster_events) * repeat_count,
                "parent_event_cluster_id": cluster_id,
            }
        )
    candidate_cluster_mean = _mean(
        [float.fromhex(row["candidate_brier_binary64_hex"]) for row in cluster_rows]
    )
    comparator_cluster_mean = _mean(
        [float.fromhex(row["comparator_brier_binary64_hex"]) for row in cluster_rows]
    )
    city_rows = _city_rows_from_cluster_rows(cluster_rows)
    candidate_cross_city_mean = _mean(
        [
            float.fromhex(row["candidate_brier_parent_cluster_equal_binary64_hex"])
            for row in city_rows
        ]
    )
    comparator_cross_city_mean = _mean(
        [
            float.fromhex(row["comparator_brier_parent_cluster_equal_binary64_hex"])
            for row in city_rows
        ]
    )
    direction_counts = Counter(row["candidate_relative_direction"] for row in city_rows)
    payload = {
        "aggregation": {
            "city_specific_descriptive_rows_primary": True,
            "city_weighting_in_cross_city_descriptive_summary": "EQUAL",
            "cluster_weighting": "EQUAL_IN_DESCRIPTIVE_SUMMARY",
            "cross_city_inference_authorized": False,
            "cross_city_pooling_rule_status": "NOT_FROZEN",
            "event_weighting_within_parent_cluster": "EQUAL",
            "failed_prediction_loss": "PRESPECIFIED_MAXIMUM_LOSS_ONE",
            "pooled_summary_can_override_city_specific_rows": False,
            "raw_repeat_input_compatible": False,
            "reported_loss_label": "FAILURE_PENALIZED_BRIER_LOSS",
            "repeat_weighting_within_event": "EQUAL",
            "valid_prediction_loss": "BINARY_BRIER_LOSS",
        },
        "authority": dict(_AUTHORITY_FLAGS),
        "city_rows": city_rows,
        "cluster_rows": cluster_rows,
        "endpoint_roster_sha256": score_bridge_manifest.endpoint_roster_sha256,
        "inference": {
            "confidence_interval": None,
            "hypothesis_test": None,
            "p_value": None,
            "standard_error": None,
            "status": "NOT_IMPLEMENTED_NOT_AUTHORIZED",
        },
        "metric_definition_sha256": _sha256(FH1_BRIER_METRIC_DEFINITION_RECORD),
        "prediction_roster_sha256": score_bridge_manifest.prediction_roster_sha256,
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_PERSISTENT_REASON_CODES),
        "schema_version": CLUSTER_BRIER_SCHEMA_VERSION,
        "score_bridge_manifest_sha256": score_bridge_manifest.manifest_sha256,
        "score_design_sha256": score_design.design_sha256,
        "summary": {
            "admitted_event_count": len(events),
            "benefit_city_count": direction_counts["BENEFIT"],
            "candidate_brier_cluster_equal_binary64_hex": candidate_cluster_mean.hex(),
            "candidate_brier_cross_city_equal_binary64_hex": candidate_cross_city_mean.hex(),
            "candidate_failure_count": sum(row["candidate_failure_count"] for row in cluster_rows),
            "candidate_only_failure_count": sum(
                row["candidate_only_failure_count"] for row in cluster_rows
            ),
            "candidate_minus_comparator_cluster_equal_binary64_hex": (
                candidate_cluster_mean - comparator_cluster_mean
            ).hex(),
            "candidate_minus_comparator_cross_city_equal_binary64_hex": (
                candidate_cross_city_mean - comparator_cross_city_mean
            ).hex(),
            "city_count": len(city_rows),
            "comparator_brier_cluster_equal_binary64_hex": comparator_cluster_mean.hex(),
            "comparator_brier_cross_city_equal_binary64_hex": (comparator_cross_city_mean.hex()),
            "comparator_failure_count": sum(
                row["comparator_failure_count"] for row in cluster_rows
            ),
            "comparator_only_failure_count": sum(
                row["comparator_only_failure_count"] for row in cluster_rows
            ),
            "harm_city_count": direction_counts["HARM"],
            "joint_failure_count": sum(row["joint_failure_count"] for row in cluster_rows),
            "opposite_nonzero_city_directions_present": (
                direction_counts["BENEFIT"] > 0 and direction_counts["HARM"] > 0
            ),
            "paired_attempt_count": len(events) * repeat_count,
            "parent_event_cluster_count": len(cluster_rows),
            "tie_city_count": direction_counts["TIE"],
        },
    }
    result = object.__new__(FH1ClusterBrierDiagnostic)
    raw = _canonical_bytes(payload)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_diagnostic_sha256", _sha256(raw))
    object.__setattr__(result, "_provenance", _CLUSTER_BRIER_PROVENANCE)
    _validated_cluster_brier_payload(result)
    return result


def validate_cluster_brier_diagnostic(
    diagnostic: FH1ClusterBrierDiagnostic,
    *,
    score_bridge_manifest: FH1ScoreBridgeManifest,
    landmark_input: LandmarkValidationInput,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInput, ...],
    paired_probability_inputs: tuple[PairedProbabilityValidationInput, ...],
) -> bool:
    _validated_cluster_brier_payload(diagnostic)
    regenerated = materialize_cluster_brier_diagnostic(
        score_bridge_manifest,
        landmark_input=landmark_input,
        score_design=score_design,
        repeat_roster=repeat_roster,
        endpoint_inputs=endpoint_inputs,
        paired_probability_inputs=paired_probability_inputs,
    )
    if diagnostic._canonical_bytes != regenerated._canonical_bytes:
        raise FH1ScoreBridgeError("cluster Brier diagnostic differs from re-evaluation")
    return True


__all__ = [
    "ARTIFACT_PURPOSE",
    "CLUSTER_BRIER_SCHEMA_VERSION",
    "ENDPOINT_BINDING_SCHEMA_VERSION",
    "EndpointValidationInput",
    "FAILED_BRIER_SCORE_BINARY64_HEX",
    "FH1AdmittedEndpointBinding",
    "FH1ClusterBrierDiagnostic",
    "FH1PairedProbabilityRecord",
    "FH1ScoreBridgeError",
    "FH1ScoreBridgeManifest",
    "FH1ScoreDesign",
    "FrozenAlgorithmicRepeatRoster",
    "LandmarkRecordValidationInput",
    "LandmarkValidationInput",
    "PAIRED_PROBABILITY_SCHEMA_VERSION",
    "PairedProbabilityValidationInput",
    "PROBABILITY_RESULT_SCHEMA_VERSION",
    "ProbabilityResult",
    "ProbabilityResultStatus",
    "REPEAT_ROSTER_SCHEMA_VERSION",
    "SCORE_BRIDGE_MANIFEST_SCHEMA_VERSION",
    "SCORE_DESIGN_SCHEMA_VERSION",
    "bind_admitted_endpoint",
    "build_fh1_score_design",
    "build_frozen_algorithmic_repeat_roster",
    "build_score_bridge_manifest",
    "canonical_probability_binary64_hex",
    "issue_paired_probability_record",
    "issue_valid_probability",
    "materialize_cluster_brier_diagnostic",
    "record_failed_probability",
    "validate_admitted_endpoint_binding",
    "validate_cluster_brier_diagnostic",
    "validate_paired_probability_record",
    "validate_score_bridge_manifest",
]
