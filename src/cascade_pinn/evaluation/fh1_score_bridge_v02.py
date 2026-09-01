"""Typed F-H1 score bridge for the prospective landmark-v0.2 risk set.

This successor deliberately leaves :mod:`fh1_score_bridge` unchanged.  It
replays the complete v0.2 landmark lineage, retains a complete endpoint and
paired-prediction roster, and only then reduces binary Brier losses to exactly
one equally weighted row per parent traffic-event cluster.

All artifacts are draft, verifier-only, and non-authorizing.  In particular,
the bridge does not establish the external semantic mapping from a frozen road
location to endpoint-graph vertices, source truth, endpoint adjudication,
prediction chronology, parent-cluster independence, or confirmatory inference.
"""

from __future__ import annotations

import base64
import binascii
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

from .fh1_event_ascertainment import (
    EventCensusSpec,
    EventClassificationReceipt,
    EventClassifierPolicy,
    EventSourceIndex,
    EventSourceRegistration,
    FH1SourceScreenedRosterBridge,
)
from .fh1_landmark_risk_set import (
    ImmutableIssueTimeRecord,
    IssueTimeCascadeAssessment,
    IssueTimeSnapshot,
    LandmarkCandidatePolicy,
    ProspectiveRulesAssessment,
    ScreenedEvent,
    ScreenedEventManifest,
    TechnicalAssessmentFailure,
)
from .fh1_landmark_risk_set_v02 import (
    MAX_UNIVERSE_RECORDS as MAX_ISSUE_TIME_UNIVERSE_RECORDS,
)
from .fh1_landmark_risk_set_v02 import (
    FH1LandmarkManifestV02,
    FH1LandmarkRecordV02,
    IssueTimeSnapshotSelectionReceiptV02,
    LandmarkDispositionV02,
    ScreeningEligibilityAssessmentV02,
    validate_issue_time_snapshot_selection_receipt_v02,
    validate_landmark_manifest_v02,
    validate_landmark_record_v02,
)
from .fh1_origin_landmark_bridge import (
    MAX_LOGICAL_EVENTS as MAX_ORIGIN_LOGICAL_EVENTS,
)
from .fh1_origin_landmark_bridge import (
    MAX_SOURCE_VERSIONS as MAX_ORIGIN_SOURCE_VERSIONS,
)
from .fh1_origin_landmark_bridge import (
    CandidateTau0Spec,
    FH1OriginEligibilityBridge,
    PerVersionQualificationReceipt,
)
from .fh1_score_bridge import (
    FH1ScoreDesign,
    FrozenAlgorithmicRepeatRoster,
    ProbabilityResult,
    ProbabilityResultStatus,
)
from .spillback_endpoint import (
    EndpointState,
    EvidenceFamilyRegistry,
    MovementSpillbackGraph,
    SealedEventOrigin,
    SpillbackEndpointAssessment,
    SpillbackEndpointParameters,
    SpillbackEvidence,
    issue_event_origin,
    validate_spillback_assessment,
)

SCORE_BRIDGE_MANIFEST_V02_SCHEMA_VERSION: Final = "FH1-SCORE-BRIDGE-MANIFEST-v0.2"
PARENT_CLUSTER_BRIER_V02_SCHEMA_VERSION: Final = "FH1-PARENT-CLUSTER-BRIER-EVIDENCE-v0.2"
LOCATION_TO_GRAPH_ORIGIN_MAPPING_V02_SCHEMA_VERSION: Final = (
    "FH1-LOCATION-TO-GRAPH-ORIGIN-MAPPING-v0.2"
)
SEALED_PAIRED_PREDICTION_V02_SCHEMA_VERSION: Final = "FH1-SEALED-PAIRED-PREDICTION-v0.2"
PREDICTION_EXECUTION_POLICY_V02_SCHEMA_VERSION: Final = "FH1-PREDICTION-EXECUTION-POLICY-v0.2"
ARTIFACT_STATUS: Final = "DRAFT_VERIFIER_ONLY_NOT_FROZEN_OR_AUTHORIZED"
ARTIFACT_PURPOSE: Final = "INTERNAL_REPRODUCIBILITY_NON_AUTHORIZING_FH1_EVIDENCE"

MAX_LANDMARK_EVENTS: Final = 25_000
MAX_PREDICTION_CELLS: Final = 250_000
MAX_CANONICAL_BYTES: Final = 128 * 1024 * 1024
MAX_COMPUTE_ENVIRONMENT_RECORD_BYTES: Final = 4 * 1024 * 1024
MAX_LOCATION_MAPPING_RECORD_BYTES: Final = 1024 * 1024
MAX_BATCH_ENTRANCE_LEDGER_NODES: Final = 2_000_000
MAX_BATCH_ENTRANCE_LEDGER_EDGES: Final = 4_000_000
# The visit budget covers the explicit four-million-edge software ceiling, ten
# per-landmark descriptor visits, seven per issuance cell, and fixed roots.
# Shapes above the edge ceiling fail closed even if their individual rosters are
# otherwise valid.  Neither budget represents or increases a scientific sample
# size, and neither authorizes sharding.
MAX_BATCH_ENTRANCE_LEDGER_VISITS: Final = (
    MAX_BATCH_ENTRANCE_LEDGER_EDGES
    + 10 * MAX_LANDMARK_EVENTS
    + 7 * MAX_PREDICTION_CELLS
    + 1024
)

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")

_PERSISTENT_REASONS: Final = (
    "ALGORITHMIC_REPEAT_ESTIMAND_NOT_EXTERNALLY_FROZEN",
    "CANDIDATE_COMPARATOR_METHOD_PAIR_NOT_EXTERNALLY_FROZEN",
    "COMPUTE_ENVIRONMENT_RECORD_SEMANTICS_NOT_EXTERNALLY_VERIFIED",
    "CONFIRMATORY_AND_RESEARCH_USE_NOT_AUTHORIZED",
    "ENDPOINT_ADJUDICATION_AND_SOURCE_PROVENANCE_NOT_EXTERNALLY_VERIFIED",
    "FAILED_SCORE_RULE_NOT_EXTERNALLY_FROZEN",
    "FROZEN_LOCATION_TO_ENDPOINT_GRAPH_VERTEX_MAPPING_NOT_EXTERNALLY_VERIFIED",
    "ISSUE_TIME_PREDICTION_PROVENANCE_AND_TIMESTAMP_NOT_EXTERNALLY_VERIFIED",
    "LANDMARK_V02_RISK_SET_NOT_EXTERNALLY_FROZEN",
    "LOCATION_TO_GRAPH_ORIGIN_CROSSWALK_COMPLETENESS_NOT_EXTERNALLY_VERIFIED",
    "OBSERVATION_AND_SCREENING_ROSTER_COMPLETENESS_NOT_EXTERNALLY_VERIFIED",
    "PARENT_EVENT_CLUSTER_ASSIGNMENT_AND_INDEPENDENCE_NOT_EXTERNALLY_VERIFIED",
    "PREDICTION_EXECUTION_POLICY_NOT_EXTERNALLY_FROZEN",
    "PREDICTION_SEAL_IS_CALLER_DECLARATION_NOT_EXTERNAL_CHRONOLOGY_PROOF",
    "SAMPLING_UNCERTAINTY_AND_CONFIRMATORY_INFERENCE_NOT_IMPLEMENTED",
    "SCIENTIFIC_CLAIM_NOT_ESTABLISHED",
    "UNKNOWN_ENDPOINT_PRIMARY_STRATEGY_NOT_FROZEN",
)

_AUTHORITY: Final = MappingProxyType(
    {
        "confirmatory_use_authorized": False,
        "compute_environment_semantics_verified": False,
        "endpoint_adjudication_verified": False,
        "formal_score_inference_established": False,
        "frozen_location_to_graph_vertices_verified": False,
        "landmark_risk_set_frozen": False,
        "method_pair_frozen": False,
        "parent_event_cluster_independence_verified": False,
        "prediction_execution_policy_frozen": False,
        "prediction_provenance_verified": False,
        "repeat_roster_frozen": False,
        "research_use_authorized": False,
        "roster_completeness_verified": False,
        "scientific_claim_established": False,
    }
)

_MANIFEST_PROVENANCE = object()
_BRIER_PROVENANCE = object()
_SEALED_PREDICTION_PROVENANCE = object()
_PREDICTION_EXECUTION_POLICY_PROVENANCE = object()


class FH1ScoreBridgeV02Error(ValueError):
    """Raised when the v0.2 evidence bridge cannot be replayed exactly."""


class PredictionExecutionModeV02(StrEnum):
    PROSPECTIVE_LIVE_ISSUE_TIME = "PROSPECTIVE_LIVE_ISSUE_TIME"
    RETROSPECTIVE_AS_OF_RECONSTRUCTION = "RETROSPECTIVE_AS_OF_RECONSTRUCTION"


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class PredictionExecutionPolicyV02(_FactoryArtifact):
    """One non-authorizing execution-mode and latency contract per score artifact."""

    __slots__ = (
        "_canonical_bytes",
        "_policy_sha256",
        "_provenance",
    )

    @property
    def policy_sha256(self) -> str:
        _validated_prediction_execution_policy_v02(self)
        return self._policy_sha256

    def canonical_json_bytes(self) -> bytes:
        _validated_prediction_execution_policy_v02(self)
        return bytes(self._canonical_bytes)


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise FH1ScoreBridgeV02Error(f"{name} is not a safe identifier")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise FH1ScoreBridgeV02Error(f"{name} must be a lowercase SHA-256 digest")
    return value


def _exact_int(value: object, *, name: str, minimum: int = 0, maximum: int | None = None) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if value < minimum or (maximum is not None and value > maximum):
        raise FH1ScoreBridgeV02Error(f"{name} is outside its allowed bounds")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact boolean")
    return value


def _aware_utc(value: object, *, name: str) -> datetime:
    if type(value) is not datetime:
        raise TypeError(f"{name} must be an exact datetime")
    if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
        raise FH1ScoreBridgeV02Error(f"{name} must be timezone-aware UTC")
    return value.astimezone(UTC)


def _time_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object, *, name: str) -> datetime:
    if type(value) is not str or not value.endswith("Z"):
        raise FH1ScoreBridgeV02Error(f"{name} is not a canonical UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise FH1ScoreBridgeV02Error(f"{name} is not a canonical UTC timestamp") from exc
    parsed = _aware_utc(parsed, name=name)
    if _time_text(parsed) != value:
        raise FH1ScoreBridgeV02Error(f"{name} is not a canonical UTC timestamp")
    return parsed


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _raw_bytes(value: object, *, name: str, maximum: int) -> bytes:
    if type(value) is not bytes:
        raise TypeError(f"{name} must be immutable exact bytes")
    if not value or len(value) > maximum:
        raise FH1ScoreBridgeV02Error(f"{name} is empty or oversized")
    return value


_COMPUTE_ENVIRONMENT_KEYS: Final = {
    "record_base64",
    "record_sha256",
    "semantic_validation_status",
}


def _compute_environment_binding(raw: bytes) -> dict[str, Any]:
    checked = _raw_bytes(
        raw,
        name="compute-environment record",
        maximum=MAX_COMPUTE_ENVIRONMENT_RECORD_BYTES,
    )
    return {
        "record_base64": base64.b64encode(checked).decode("ascii"),
        "record_sha256": _sha256(checked),
        "semantic_validation_status": "RAW_BYTES_IDENTITY_ONLY_UPSTREAM_SEMANTICS_NOT_VERIFIED",
    }


@dataclass(frozen=True, slots=True)
class _ValidatedComputeEnvironmentContext:
    """One-call-stack binding; never exposed or reused across public calls."""

    raw: bytes
    binding: dict[str, Any]


def _validated_compute_environment_context(
    raw: bytes,
) -> _ValidatedComputeEnvironmentContext:
    return _ValidatedComputeEnvironmentContext(
        raw=raw,
        binding=_compute_environment_binding(raw),
    )


def _compute_environment_binding_from_context(
    raw: bytes,
    context: _ValidatedComputeEnvironmentContext,
) -> dict[str, Any]:
    _raw_bytes(
        raw,
        name="compute-environment record",
        maximum=MAX_COMPUTE_ENVIRONMENT_RECORD_BYTES,
    )
    if (
        type(context) is not _ValidatedComputeEnvironmentContext
        or type(context.raw) is not bytes
        or context.raw != raw
    ):
        raise FH1ScoreBridgeV02Error("compute-environment validated context drifted")
    return context.binding


def _checked_compute_environment_binding(value: object) -> tuple[dict[str, Any], bytes]:
    payload = _exact_keys(
        value,
        set(_COMPUTE_ENVIRONMENT_KEYS),
        name="compute-environment binding",
    )
    if (
        payload["semantic_validation_status"]
        != "RAW_BYTES_IDENTITY_ONLY_UPSTREAM_SEMANTICS_NOT_VERIFIED"
    ):
        raise FH1ScoreBridgeV02Error("compute-environment semantic status drifted")
    encoded = payload["record_base64"]
    if type(encoded) is not str or not encoded:
        raise TypeError("compute-environment record_base64 must be a non-empty string")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise FH1ScoreBridgeV02Error("compute-environment record_base64 is invalid") from exc
    _raw_bytes(
        raw,
        name="compute-environment record",
        maximum=MAX_COMPUTE_ENVIRONMENT_RECORD_BYTES,
    )
    if base64.b64encode(raw).decode("ascii") != encoded:
        raise FH1ScoreBridgeV02Error("compute-environment base64 is not canonical")
    if _digest(payload["record_sha256"], name="compute-environment record digest") != _sha256(raw):
        raise FH1ScoreBridgeV02Error("compute-environment record digest drifted")
    return payload, raw


_LOCATION_MAPPING_BUNDLE_KEYS: Final = {
    "mapping_receipts",
    "registry_rows",
    "registry_sha256",
    "schema_version",
}
_LOCATION_MAPPING_ROW_BASE_KEYS: Final = {
    "frozen_location_reference_id",
    "graph_sha256",
    "location_id",
    "location_unit_kind",
    "mapping_available_at",
    "mapping_observed_at",
    "mapping_received_at",
    "mapping_source_sha256",
    "network_or_map_version_sha256",
    "origin_city_id",
    "origin_vertex_ids",
}
_LOCATION_MAPPING_ROW_KEYS: Final = _LOCATION_MAPPING_ROW_BASE_KEYS | {"registry_row_sha256"}
_FIRST_ORIGIN_KEYS: Final = {
    "first_qualifying_receipt_sha256",
    "first_qualifying_revision_sequence",
    "first_qualifying_source_event_version_id",
    "first_qualifying_source_event_version_sha256",
}
_MAPPING_RECEIPT_BASE_KEYS: Final = {
    "event_id",
    "first_qualifying_origin",
    "issue_at",
    "landmark_record_sha256",
    "origin_bridge_sha256",
    "origin_row_sha256",
    "registry_row",
    "screening_eligibility_assessment_sha256",
    "sealed_event_origin",
    "sealed_event_origin_sha256",
    "t0_at",
}
_MAPPING_RECEIPT_KEYS: Final = _MAPPING_RECEIPT_BASE_KEYS | {"mapping_receipt_sha256"}


def _validated_location_mapping_bundle(raw: bytes) -> tuple[dict[str, Any], str]:
    """Validate canonical self-hashes without asserting external map truth."""

    checked_raw = _raw_bytes(
        raw,
        name="location-to-graph-origin mapping bundle",
        maximum=MAX_LOCATION_MAPPING_RECORD_BYTES,
    )
    try:
        payload = json.loads(checked_raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ScoreBridgeV02Error("location mapping bundle is invalid JSON") from exc
    payload = _exact_keys(
        payload,
        set(_LOCATION_MAPPING_BUNDLE_KEYS),
        name="location-to-graph-origin mapping bundle",
    )
    if _canonical_bytes(payload) != checked_raw:
        raise FH1ScoreBridgeV02Error("location mapping bundle is not canonical JSON")
    if payload["schema_version"] != LOCATION_TO_GRAPH_ORIGIN_MAPPING_V02_SCHEMA_VERSION:
        raise FH1ScoreBridgeV02Error("location mapping bundle schema drifted")
    rows = payload["registry_rows"]
    if type(rows) is not list or len(rows) > MAX_LANDMARK_EVENTS:
        raise FH1ScoreBridgeV02Error("mapping registry rows must be a bounded array")
    checked_rows: list[dict[str, Any]] = []
    registry_keys: list[tuple[str, str, str, str, str]] = []
    for index, row_value in enumerate(rows):
        row = _exact_keys(
            row_value,
            set(_LOCATION_MAPPING_ROW_KEYS),
            name=f"mapping registry row {index}",
        )
        base = {field: row[field] for field in _LOCATION_MAPPING_ROW_BASE_KEYS}
        if _digest(row["registry_row_sha256"], name="mapping registry-row digest") != _sha256(
            _canonical_bytes(base)
        ):
            raise FH1ScoreBridgeV02Error("mapping registry-row digest drifted")
        for field in (
            "frozen_location_reference_id",
            "location_id",
            "location_unit_kind",
            "origin_city_id",
        ):
            _identifier(row[field], name=f"mapping registry {field}")
        for field in (
            "graph_sha256",
            "mapping_source_sha256",
            "network_or_map_version_sha256",
        ):
            _digest(row[field], name=f"mapping registry {field}")
        vertices = row["origin_vertex_ids"]
        if type(vertices) is not list or not vertices:
            raise FH1ScoreBridgeV02Error("mapping origin vertices must be non-empty")
        checked_vertices = [
            _identifier(value, name="mapping origin vertex id") for value in vertices
        ]
        if checked_vertices != sorted(set(checked_vertices)):
            raise FH1ScoreBridgeV02Error("mapping origin vertices are not canonical")
        clocks = [
            _parse_time(row[field], name=f"mapping registry {field}")
            for field in (
                "mapping_observed_at",
                "mapping_received_at",
                "mapping_available_at",
            )
        ]
        if clocks != sorted(clocks):
            raise FH1ScoreBridgeV02Error(
                "mapping clocks must satisfy observed <= received <= available"
            )
        checked_rows.append(row)
        registry_keys.append(
            (
                row["origin_city_id"],
                row["frozen_location_reference_id"],
                row["location_unit_kind"],
                row["network_or_map_version_sha256"],
                row["graph_sha256"],
            )
        )

    def row_sort_key(row: dict[str, Any]) -> tuple[str, str, str, str, str]:
        return (
            row["origin_city_id"],
            row["frozen_location_reference_id"],
            row["location_unit_kind"],
            row["network_or_map_version_sha256"],
            row["graph_sha256"],
        )

    if checked_rows != sorted(checked_rows, key=row_sort_key):
        raise FH1ScoreBridgeV02Error("mapping registry rows are not canonical")
    if len(registry_keys) != len(set(registry_keys)):
        raise FH1ScoreBridgeV02Error("mapping registry joint key is not unique")
    if len({row["registry_row_sha256"] for row in checked_rows}) != len(checked_rows):
        raise FH1ScoreBridgeV02Error("mapping registry row digest is reused")
    if _digest(payload["registry_sha256"], name="mapping registry digest") != _sha256(
        _canonical_bytes(checked_rows)
    ):
        raise FH1ScoreBridgeV02Error("mapping registry digest drifted")
    rows_by_digest = {row["registry_row_sha256"]: row for row in checked_rows}
    receipts = payload["mapping_receipts"]
    if type(receipts) is not list or len(receipts) > MAX_LANDMARK_EVENTS:
        raise FH1ScoreBridgeV02Error("mapping receipts must be a bounded array")
    event_ids: list[str] = []
    used_registry_row_sha256s: set[str] = set()
    for index, receipt_value in enumerate(receipts):
        receipt = _exact_keys(
            receipt_value,
            set(_MAPPING_RECEIPT_KEYS),
            name=f"mapping receipt {index}",
        )
        base = {field: receipt[field] for field in _MAPPING_RECEIPT_BASE_KEYS}
        if _digest(receipt["mapping_receipt_sha256"], name="mapping receipt digest") != _sha256(
            _canonical_bytes(base)
        ):
            raise FH1ScoreBridgeV02Error("mapping receipt digest drifted")
        event_id = _identifier(receipt["event_id"], name="mapping receipt event id")
        event_ids.append(event_id)
        issue_at = _parse_time(receipt["issue_at"], name="mapping receipt issue_at")
        t0_at = _parse_time(receipt["t0_at"], name="mapping receipt t0_at")
        if t0_at > issue_at:
            raise FH1ScoreBridgeV02Error("mapping receipt t0 occurs after issue")
        first = _exact_keys(
            receipt["first_qualifying_origin"],
            set(_FIRST_ORIGIN_KEYS),
            name="mapping receipt first origin",
        )
        _digest(first["first_qualifying_receipt_sha256"], name="first-origin receipt")
        _exact_int(
            first["first_qualifying_revision_sequence"],
            name="first-origin revision",
            minimum=0,
        )
        _identifier(
            first["first_qualifying_source_event_version_id"],
            name="first-origin version id",
        )
        _digest(
            first["first_qualifying_source_event_version_sha256"],
            name="first-origin version digest",
        )
        for field in (
            "landmark_record_sha256",
            "origin_bridge_sha256",
            "origin_row_sha256",
            "screening_eligibility_assessment_sha256",
            "sealed_event_origin_sha256",
        ):
            _digest(receipt[field], name=f"mapping receipt {field}")
        registry_row = _exact_keys(
            receipt["registry_row"],
            set(_LOCATION_MAPPING_ROW_KEYS),
            name="mapping receipt registry row",
        )
        referenced = rows_by_digest.get(registry_row["registry_row_sha256"])
        if referenced is None or registry_row != referenced:
            raise FH1ScoreBridgeV02Error(
                "mapping receipt does not exactly reproduce one registry row"
            )
        used_registry_row_sha256s.add(registry_row["registry_row_sha256"])
        origin_payload = _exact_keys(
            receipt["sealed_event_origin"],
            {
                "available_at",
                "event_id",
                "evidence_cutoff_at",
                "graph_sha256",
                "issue_at",
                "location_id",
                "origin_vertex_ids",
                "received_at",
                "schema_version",
            },
            name="mapping receipt sealed origin",
        )
        if _sha256(_canonical_bytes(origin_payload)) != receipt["sealed_event_origin_sha256"]:
            raise FH1ScoreBridgeV02Error("mapping receipt sealed-origin digest drifted")
        if (
            origin_payload["event_id"] != event_id
            or origin_payload["issue_at"] != receipt["issue_at"]
            or origin_payload["graph_sha256"] != registry_row["graph_sha256"]
            or origin_payload["location_id"] != registry_row["location_id"]
            or origin_payload["origin_vertex_ids"] != registry_row["origin_vertex_ids"]
        ):
            raise FH1ScoreBridgeV02Error("mapping receipt origin and registry row drifted")
        mapping_clocks = [
            _parse_time(registry_row[field], name=f"mapping receipt {field}")
            for field in (
                "mapping_observed_at",
                "mapping_received_at",
                "mapping_available_at",
            )
        ]
        if mapping_clocks[-1] > issue_at:
            raise FH1ScoreBridgeV02Error("mapping was not available by issue time")
        expected_available = max(t0_at, mapping_clocks[-1])
        origin_clocks = [
            _parse_time(origin_payload[field], name=f"mapping origin {field}")
            for field in (
                "evidence_cutoff_at",
                "received_at",
                "available_at",
                "issue_at",
            )
        ]
        if origin_clocks != sorted(origin_clocks):
            raise FH1ScoreBridgeV02Error("mapping receipt origin clocks are invalid")
        if (
            origin_clocks[0] != mapping_clocks[0]
            or origin_clocks[1] != mapping_clocks[1]
            or origin_clocks[2] != expected_available
        ):
            raise FH1ScoreBridgeV02Error(
                "sealed origin clocks do not implement max(t0, mapping_available)"
            )
    if event_ids != sorted(set(event_ids)):
        raise FH1ScoreBridgeV02Error("mapping receipts are not canonical and unique")
    if used_registry_row_sha256s != set(rows_by_digest):
        raise FH1ScoreBridgeV02Error(
            "mapping registry must exactly equal the receipt-referenced research use set"
        )
    return payload, _sha256(checked_raw)


@dataclass(frozen=True, slots=True)
class _ValidatedLocationMappingContext:
    raw: bytes
    payload: dict[str, Any] | None
    bundle_sha256: str
    receipts_by_event: dict[str, dict[str, Any]]


def _validated_location_mapping_context(
    raw: bytes,
) -> _ValidatedLocationMappingContext:
    payload, bundle_sha256 = _validated_location_mapping_bundle(raw)
    return _ValidatedLocationMappingContext(
        raw=raw,
        payload=payload,
        bundle_sha256=bundle_sha256,
        receipts_by_event={receipt["event_id"]: receipt for receipt in payload["mapping_receipts"]},
    )


def _validated_location_mapping_record(
    raw: bytes,
    *,
    validated_landmark: _ValidatedLandmarkRecord,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    mapping_context: _ValidatedLocationMappingContext | None = None,
    payload_memo: _PublicPayloadMemo | None = None,
    dependency_memo: _CallLocalDependencyMemo | None = None,
    binding_cache: dict[tuple[int, int, int], tuple[object, ...]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    _raw_bytes(
        raw,
        name="location-to-graph-origin mapping bundle",
        maximum=MAX_LOCATION_MAPPING_RECORD_BYTES,
    )
    cache_key = (id(validated_landmark), id(graph), id(origin))
    if binding_cache is not None:
        cached = binding_cache.get(cache_key)
        if cached is not None:
            if (
                cached[0] is not validated_landmark
                or cached[1] is not graph
                or cached[2] is not origin
            ):
                raise FH1ScoreBridgeV02Error("mapping-binding identity cache collision")
            return cached[3], cached[4], cached[5]  # type: ignore[return-value]
    record = validated_landmark.record
    eligibility = validated_landmark.eligibility
    memo = _PublicPayloadMemo() if payload_memo is None else payload_memo
    context = (
        _validated_location_mapping_context(raw) if mapping_context is None else mapping_context
    )
    if (
        type(context) is not _ValidatedLocationMappingContext
        or type(context.raw) is not bytes
        or context.raw != raw
    ):
        raise FH1ScoreBridgeV02Error("location-mapping validated context drifted")
    receipt = context.receipts_by_event.get(record["event_id"])
    if receipt is None:
        raise FH1ScoreBridgeV02Error("mapping bundle lacks exactly one receipt for event")
    registry_row = receipt["registry_row"]
    if dependency_memo is None:
        _, graph_raw = memo.get(
            graph,
            exact_type=MovementSpillbackGraph,
            name="endpoint graph",
        )
        origin_payload, origin_raw = memo.get(
            origin,
            exact_type=SealedEventOrigin,
            name="sealed event origin",
        )
    else:
        _, graph_raw = dependency_memo.get(
            graph,
            exact_type=MovementSpillbackGraph,
            name="endpoint graph",
        )
        origin_payload, origin_raw = dependency_memo.get(
            origin,
            exact_type=SealedEventOrigin,
            name="sealed event origin",
        )
    expected_row = {
        "frozen_location_reference_id": eligibility["origin_frozen_location_reference_id"],
        "graph_sha256": _sha256(graph_raw),
        "location_id": origin_payload["location_id"],
        "location_unit_kind": eligibility["origin_location_unit_kind"],
        "network_or_map_version_sha256": eligibility["origin_network_or_map_version_sha256"],
        "origin_city_id": eligibility["origin_city_id"],
        "origin_vertex_ids": origin_payload["origin_vertex_ids"],
    }
    for field, expected_value in expected_row.items():
        if registry_row[field] != expected_value:
            raise FH1ScoreBridgeV02Error(
                f"mapping registry {field} differs from validated v0.2/endpoint lineage"
            )
    first_expected = {field: eligibility[field] for field in _FIRST_ORIGIN_KEYS}
    receipt_expected = {
        "event_id": record["event_id"],
        "first_qualifying_origin": first_expected,
        "issue_at": record["origin"]["issue_at"],
        "landmark_record_sha256": validated_landmark.record_sha256,
        "origin_bridge_sha256": record["origin_bridge_sha256"],
        "origin_row_sha256": record["origin_row_sha256"],
        "screening_eligibility_assessment_sha256": (validated_landmark.eligibility_sha256),
        "t0_at": eligibility["t0_at"],
    }
    for field, expected_value in receipt_expected.items():
        if receipt[field] != expected_value:
            raise FH1ScoreBridgeV02Error(
                f"mapping receipt {field} differs from validated v0.2 lineage"
            )
    if receipt["sealed_event_origin"] != origin_payload or receipt[
        "sealed_event_origin_sha256"
    ] != _sha256(origin_raw):
        raise FH1ScoreBridgeV02Error("mapping receipt does not reproduce sealed event origin")
    reissued = issue_event_origin(
        graph,
        event_id=record["event_id"],
        location_id=registry_row["location_id"],
        origin_vertex_ids=tuple(registry_row["origin_vertex_ids"]),
        evidence_cutoff_at=_parse_time(
            registry_row["mapping_observed_at"],
            name="mapping observed_at",
        ),
        received_at=_parse_time(
            registry_row["mapping_received_at"],
            name="mapping received_at",
        ),
        available_at=max(
            _parse_time(eligibility["t0_at"], name="v0.2 landmark t0"),
            _parse_time(
                registry_row["mapping_available_at"],
                name="mapping available_at",
            ),
        ),
        issue_at=_parse_time(record["origin"]["issue_at"], name="v0.2 landmark issue_at"),
    )
    _, reissued_raw = memo.get(
        reissued,
        exact_type=SealedEventOrigin,
        name="reissued sealed event origin",
    )
    if _sha256(reissued_raw) != _sha256(origin_raw):
        raise FH1ScoreBridgeV02Error("sealed event origin is not reproducible from mapping receipt")
    result = (registry_row, receipt, context.bundle_sha256)
    if binding_cache is not None:
        binding_cache[cache_key] = (
            validated_landmark,
            graph,
            origin,
            *result,
        )
    return result


_LOCATION_MAPPING_BINDING_KEYS: Final = {
    "record",
    "record_sha256",
    "registry_sha256",
    "semantic_validation_status",
}


def _location_mapping_binding(
    raw: bytes,
    *,
    mapping_context: _ValidatedLocationMappingContext | None = None,
) -> dict[str, Any]:
    _raw_bytes(
        raw,
        name="location-to-graph-origin mapping bundle",
        maximum=MAX_LOCATION_MAPPING_RECORD_BYTES,
    )
    context = (
        _validated_location_mapping_context(raw) if mapping_context is None else mapping_context
    )
    if (
        type(context) is not _ValidatedLocationMappingContext
        or type(context.raw) is not bytes
        or context.raw != raw
    ):
        raise FH1ScoreBridgeV02Error("location-mapping validated context drifted")
    return {
        "record": context.payload,
        "record_sha256": context.bundle_sha256,
        "registry_sha256": context.payload["registry_sha256"],
        "semantic_validation_status": (
            "STRUCTURAL_AND_INTERNAL_REPLAY_ONLY_EXTERNAL_CROSSWALK_TRUTH_NOT_VERIFIED"
        ),
    }


def _checked_location_mapping_binding(
    value: object,
    *,
    mapping_context: _ValidatedLocationMappingContext | None = None,
) -> tuple[dict[str, Any], bytes]:
    binding = _exact_keys(
        value,
        set(_LOCATION_MAPPING_BINDING_KEYS),
        name="location-mapping binding",
    )
    if (
        binding["semantic_validation_status"]
        != "STRUCTURAL_AND_INTERNAL_REPLAY_ONLY_EXTERNAL_CROSSWALK_TRUTH_NOT_VERIFIED"
    ):
        raise FH1ScoreBridgeV02Error("location-mapping semantic status drifted")
    if type(binding["record"]) is not dict:
        raise TypeError("location-mapping record must be an object")
    raw = _canonical_bytes(binding["record"])
    if mapping_context is None:
        payload, digest = _validated_location_mapping_bundle(raw)
    else:
        if (
            type(mapping_context) is not _ValidatedLocationMappingContext
            or type(mapping_context.raw) is not bytes
            or mapping_context.raw != raw
        ):
            raise FH1ScoreBridgeV02Error("location-mapping validated context drifted")
        payload = mapping_context.payload
        digest = mapping_context.bundle_sha256
    if binding["record_sha256"] != digest:
        raise FH1ScoreBridgeV02Error("location-mapping record digest drifted")
    if binding["registry_sha256"] != payload["registry_sha256"]:
        raise FH1ScoreBridgeV02Error("location-mapping registry digest drifted")
    return binding, raw


def _exact_keys(value: object, keys: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise FH1ScoreBridgeV02Error(f"{name} has an unexpected schema")
    return value


def _public_payload(
    artifact: object, *, exact_type: type, name: str
) -> tuple[dict[str, Any], bytes]:
    if type(artifact) is not exact_type:
        raise TypeError(f"{name} must have exact type {exact_type.__name__}")
    method = getattr(artifact, "canonical_json_bytes", None)
    if not callable(method):
        raise TypeError(f"{name} has no public canonical representation")
    raw = method()
    if type(raw) is not bytes or not raw or len(raw) > MAX_CANONICAL_BYTES:
        raise FH1ScoreBridgeV02Error(f"{name} canonical bytes are invalid or oversized")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ScoreBridgeV02Error(f"{name} canonical bytes are invalid") from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw:
        raise FH1ScoreBridgeV02Error(f"{name} bytes are not canonical JSON")
    return payload, raw


class _PublicPayloadMemo:
    """Per-factory-call exact-identity memo; never persisted across calls."""

    __slots__ = ("_rows",)

    def __init__(self) -> None:
        self._rows: dict[int, tuple[object, dict[str, Any], bytes, object]] = {}

    @staticmethod
    def _state_without_callback(
        artifact: object,
        *,
        digest_slot: str | None,
        name: str,
    ) -> tuple[object, object, object | None]:
        try:
            raw = object.__getattribute__(artifact, "_canonical_bytes")
            provenance = object.__getattribute__(artifact, "_provenance")
            digest = None if digest_slot is None else object.__getattribute__(artifact, digest_slot)
        except AttributeError as exc:
            raise FH1ScoreBridgeV02Error(
                f"{name} state disappeared after official validation"
            ) from exc
        return raw, provenance, digest

    def _unchanged_without_callback(
        self,
        artifact: object,
        *,
        exact_type: type,
        digest_slot: str,
        name: str,
    ) -> tuple[dict[str, Any], bytes]:
        cached = self._rows.get(id(artifact))
        if cached is None or cached[0] is not artifact:
            raise FH1ScoreBridgeV02Error(f"{name} lacks its call-local validated snapshot")
        raw, provenance, digest = self._state_without_callback(
            artifact,
            digest_slot=digest_slot,
            name=name,
        )
        if (
            type(artifact) is not exact_type
            or type(raw) is not bytes
            or type(digest) is not str
            or raw != cached[2]
            or provenance is not cached[3]
            or digest != _sha256(raw)
        ):
            raise FH1ScoreBridgeV02Error(f"{name} drifted after official validation")
        return cached[1], raw

    def get(
        self,
        artifact: object,
        *,
        exact_type: type,
        name: str,
    ) -> tuple[dict[str, Any], bytes]:
        if type(artifact) is not exact_type:
            raise TypeError(f"{name} must have exact type {exact_type.__name__}")
        cached = self._rows.get(id(artifact))
        if cached is not None:
            if cached[0] is not artifact:
                raise FH1ScoreBridgeV02Error("public-payload identity memo collision")
            payload, raw = _public_payload(
                artifact,
                exact_type=exact_type,
                name=name,
            )
            current_raw, current_provenance, current_digest = self._state_without_callback(
                artifact,
                digest_slot=("_result_sha256" if exact_type is ProbabilityResult else None),
                name=name,
            )
            if (
                payload != cached[1]
                or raw != cached[2]
                or current_raw != cached[2]
                or current_provenance is not cached[3]
                or (
                    exact_type is ProbabilityResult
                    and (type(current_digest) is not str or current_digest != _sha256(cached[2]))
                )
            ):
                raise FH1ScoreBridgeV02Error("public-payload attachment drifted within call")
            return payload, raw
        raw_before = getattr(artifact, "_canonical_bytes", None)
        provenance_before = getattr(artifact, "_provenance", None)
        payload, raw = _public_payload(
            artifact,
            exact_type=exact_type,
            name=name,
        )
        current_raw, current_provenance, current_digest = self._state_without_callback(
            artifact,
            digest_slot=("_result_sha256" if exact_type is ProbabilityResult else None),
            name=name,
        )
        if (
            type(raw_before) is not bytes
            or raw != raw_before
            or current_raw != raw_before
            or current_provenance is not provenance_before
            or (
                exact_type is ProbabilityResult
                and (type(current_digest) is not str or current_digest != _sha256(raw_before))
            )
        ):
            raise FH1ScoreBridgeV02Error("public-payload attachment drifted during validation")
        self._rows[id(artifact)] = (artifact, payload, raw, provenance_before)
        return payload, raw

    def get_or_reuse_validated_probability(
        self,
        artifact: object,
        *,
        name: str,
    ) -> tuple[dict[str, Any], bytes]:
        """Officially validate one result once, then reuse it only in this call."""

        cached = self._rows.get(id(artifact))
        if cached is None:
            return self.get(
                artifact,
                exact_type=ProbabilityResult,
                name=name,
            )
        return self._unchanged_without_callback(
            artifact,
            exact_type=ProbabilityResult,
            digest_slot="_result_sha256",
            name=name,
        )

    def validated_probability_without_callback(
        self,
        artifact: object,
        *,
        name: str,
    ) -> tuple[dict[str, Any], bytes]:
        return self._unchanged_without_callback(
            artifact,
            exact_type=ProbabilityResult,
            digest_slot="_result_sha256",
            name=name,
        )


@dataclass(frozen=True, slots=True)
class _CallLocalDependencySnapshot:
    """One officially validated dependency state, reusable only in this call."""

    artifact: object
    exact_type: type
    digest_slot: str
    raw: bytes
    digest: str
    provenance: object
    payload: dict[str, Any] | None
    attachments: tuple[tuple[str, object], ...]
    name: str


class _CallLocalDependencyMemo:
    """Reuse endpoint dependency bytes after one official validation.

    This memo is constructed inside one public factory call and is never attached
    to a returned artifact.  It therefore cannot suppress validation in a later
    public call.
    """

    __slots__ = ("_rows",)

    def __init__(self) -> None:
        self._rows: dict[int, _CallLocalDependencySnapshot] = {}

    @staticmethod
    def capture_before_official_validation(
        artifact: object,
        *,
        exact_type: type,
        digest_slot: str,
        attachment_slots: tuple[str, ...] = (),
        name: str,
    ) -> _CallLocalDependencySnapshot:
        if type(artifact) is not exact_type:
            raise TypeError(f"{name} must have exact type {exact_type.__name__}")
        try:
            raw = object.__getattribute__(artifact, "_canonical_bytes")
            digest = object.__getattribute__(artifact, digest_slot)
            provenance = object.__getattribute__(artifact, "_provenance")
            attachments = tuple(
                (slot, object.__getattribute__(artifact, slot)) for slot in attachment_slots
            )
        except AttributeError as exc:
            raise FH1ScoreBridgeV02Error(
                f"{name} state disappeared before official validation"
            ) from exc
        if type(raw) is not bytes or type(digest) is not str:
            raise FH1ScoreBridgeV02Error(
                f"{name} sealed bytes or digest has an invalid type before official validation"
            )
        return _CallLocalDependencySnapshot(
            artifact=artifact,
            exact_type=exact_type,
            digest_slot=digest_slot,
            raw=raw,
            digest=digest,
            provenance=provenance,
            payload=None,
            attachments=attachments,
            name=name,
        )

    @staticmethod
    def _sweep(snapshot: _CallLocalDependencySnapshot) -> None:
        artifact = snapshot.artifact
        if type(artifact) is not snapshot.exact_type:
            raise FH1ScoreBridgeV02Error(f"{snapshot.name} type drifted after official validation")
        try:
            raw = object.__getattribute__(artifact, "_canonical_bytes")
            digest = object.__getattribute__(artifact, snapshot.digest_slot)
            provenance = object.__getattribute__(artifact, "_provenance")
            attachments = tuple(
                (slot, object.__getattribute__(artifact, slot)) for slot, _ in snapshot.attachments
            )
        except AttributeError as exc:
            raise FH1ScoreBridgeV02Error(
                f"{snapshot.name} state disappeared after official validation"
            ) from exc
        if (
            type(raw) is not bytes
            or type(digest) is not str
            or raw != snapshot.raw
            or digest != snapshot.digest
            or digest != _sha256(raw)
            or provenance is not snapshot.provenance
            or any(
                observed is not expected
                for (_, observed), (_, expected) in zip(
                    attachments, snapshot.attachments, strict=True
                )
            )
        ):
            raise FH1ScoreBridgeV02Error(f"{snapshot.name} drifted after official validation")

    def remember_after_official_validation(
        self,
        snapshot: _CallLocalDependencySnapshot,
    ) -> tuple[dict[str, Any], bytes]:
        self._sweep(snapshot)
        cached = self._rows.get(id(snapshot.artifact))
        if cached is not None:
            if cached.artifact is not snapshot.artifact:
                raise FH1ScoreBridgeV02Error("dependency snapshot identity collision")
            self._sweep(cached)
            if cached.raw != snapshot.raw or cached.provenance is not snapshot.provenance:
                raise FH1ScoreBridgeV02Error(
                    f"{snapshot.name} differs from its earlier call-local snapshot"
                )
            if cached.payload is None:  # pragma: no cover - stored snapshots are validated
                raise FH1ScoreBridgeV02Error("dependency snapshot lacks its validated payload")
            return cached.payload, cached.raw
        try:
            payload = json.loads(snapshot.raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise FH1ScoreBridgeV02Error(
                f"{snapshot.name} canonical bytes are invalid after official validation"
            ) from exc
        if type(payload) is not dict or _canonical_bytes(payload) != snapshot.raw:
            raise FH1ScoreBridgeV02Error(
                f"{snapshot.name} bytes are not canonical JSON after official validation"
            )
        validated = _CallLocalDependencySnapshot(
            artifact=snapshot.artifact,
            exact_type=snapshot.exact_type,
            digest_slot=snapshot.digest_slot,
            raw=snapshot.raw,
            digest=snapshot.digest,
            provenance=snapshot.provenance,
            payload=payload,
            attachments=snapshot.attachments,
            name=snapshot.name,
        )
        self._rows[id(snapshot.artifact)] = validated
        return payload, snapshot.raw

    def get(
        self,
        artifact: object,
        *,
        exact_type: type,
        name: str,
    ) -> tuple[dict[str, Any], bytes]:
        cached = self._rows.get(id(artifact))
        if cached is None or cached.artifact is not artifact:
            raise FH1ScoreBridgeV02Error(f"{name} lacks an official call-local validation snapshot")
        if cached.exact_type is not exact_type:
            raise TypeError(f"{name} must have exact type {exact_type.__name__}")
        self._sweep(cached)
        if cached.payload is None:  # pragma: no cover - stored snapshots are validated
            raise FH1ScoreBridgeV02Error(f"{name} lacks its validated payload")
        return cached.payload, cached.raw

    def get_or_validate_public(
        self,
        artifact: object,
        *,
        exact_type: type,
        digest_slot: str,
        name: str,
    ) -> tuple[dict[str, Any], bytes]:
        cached = self._rows.get(id(artifact))
        if cached is not None:
            return self.get(artifact, exact_type=exact_type, name=name)
        before = self.capture_before_official_validation(
            artifact,
            exact_type=exact_type,
            digest_slot=digest_slot,
            name=name,
        )
        payload, raw = _public_payload(artifact, exact_type=exact_type, name=name)
        validated_payload, validated_raw = self.remember_after_official_validation(before)
        if payload != validated_payload or raw != validated_raw:
            raise FH1ScoreBridgeV02Error(
                f"{name} changed during its first official public validation"
            )
        return validated_payload, validated_raw

    def validate_public_and_remember(
        self,
        snapshot: _CallLocalDependencySnapshot,
    ) -> tuple[dict[str, Any], bytes]:
        """Run the first official canonical callback against an entrance snapshot."""

        if self._rows.get(id(snapshot.artifact)) is not None:
            return self.get(
                snapshot.artifact,
                exact_type=snapshot.exact_type,
                name=snapshot.name,
            )
        payload, raw = _public_payload(
            snapshot.artifact,
            exact_type=snapshot.exact_type,
            name=snapshot.name,
        )
        validated_payload, validated_raw = self.remember_after_official_validation(snapshot)
        if payload != validated_payload or raw != validated_raw:
            raise FH1ScoreBridgeV02Error(
                f"{snapshot.name} changed during its first official public validation"
            )
        return validated_payload, validated_raw

    def sweep_all(self) -> None:
        for snapshot in self._rows.values():
            self._sweep(snapshot)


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
        raise FH1ScoreBridgeV02Error(f"{name} was not factory-issued")
    raw = getattr(artifact, "_canonical_bytes", None)
    digest = getattr(artifact, digest_slot, None)
    if type(raw) is not bytes or type(digest) is not str or _sha256(raw) != digest:
        raise FH1ScoreBridgeV02Error(f"{name} sealed bytes or digest drifted")
    if not raw or len(raw) > MAX_CANONICAL_BYTES:
        raise FH1ScoreBridgeV02Error(f"{name} canonical bytes are invalid or oversized")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ScoreBridgeV02Error(f"{name} canonical bytes are invalid") from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw:
        raise FH1ScoreBridgeV02Error(f"{name} bytes are not canonical JSON")
    return payload


def _payload_after_official_validation(
    artifact: object,
    *,
    digest_slot: str,
    name: str,
) -> tuple[dict[str, Any], bytes]:
    """Read sealed bytes once an official public validator succeeded in this stack."""

    raw = getattr(artifact, "_canonical_bytes", None)
    digest = getattr(artifact, digest_slot, None)
    if type(raw) is not bytes or type(digest) is not str or _sha256(raw) != digest:
        raise FH1ScoreBridgeV02Error(f"{name} sealed bytes or digest drifted")
    if not raw or len(raw) > MAX_CANONICAL_BYTES:
        raise FH1ScoreBridgeV02Error(f"{name} canonical bytes are invalid or oversized")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ScoreBridgeV02Error(f"{name} canonical bytes are invalid") from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw:
        raise FH1ScoreBridgeV02Error(f"{name} bytes are not canonical JSON")
    return payload, raw


def _checked_authority(value: object) -> dict[str, Any]:
    authority = _exact_keys(value, set(_AUTHORITY), name="authority")
    if any(type(item) is not bool for item in authority.values()):
        raise TypeError("authority flags must be exact booleans")
    if authority != dict(_AUTHORITY):
        raise FH1ScoreBridgeV02Error("all v0.2 bridge authority flags must remain false")
    return authority


def _checked_reasons(value: object) -> tuple[str, ...]:
    if type(value) is not list:
        raise TypeError("reason codes must be an array")
    checked = tuple(_identifier(item, name="reason code") for item in value)
    if checked != _PERSISTENT_REASONS:
        raise FH1ScoreBridgeV02Error("persistent reason-code roster drifted")
    return checked


_PREDICTION_EXECUTION_POLICY_KEYS: Final = {
    "authority",
    "execution_mode",
    "external_no_hindsight_verification_status",
    "latency_threshold_status",
    "max_execution_latency_us",
    "max_seal_latency_us",
    "policy_id",
    "policy_source_sha256",
    "purpose",
    "reason_codes",
    "schema_version",
    "status",
}
_PREDICTION_EXECUTION_POLICY_BINDING_KEYS: Final = {
    "policy",
    "policy_sha256",
}


def _checked_prediction_execution_policy_payload(
    value: object,
    *,
    name: str,
) -> dict[str, Any]:
    payload = _exact_keys(value, set(_PREDICTION_EXECUTION_POLICY_KEYS), name=name)
    if payload["schema_version"] != PREDICTION_EXECUTION_POLICY_V02_SCHEMA_VERSION:
        raise FH1ScoreBridgeV02Error("unsupported prediction-execution policy schema")
    if payload["status"] != ARTIFACT_STATUS or payload["purpose"] != ARTIFACT_PURPOSE:
        raise FH1ScoreBridgeV02Error("prediction-execution policy envelope drifted")
    _checked_authority(payload["authority"])
    _checked_reasons(payload["reason_codes"])
    _identifier(payload["policy_id"], name="prediction-execution policy id")
    _digest(payload["policy_source_sha256"], name="prediction-execution policy source")
    if payload["external_no_hindsight_verification_status"] != "NOT_EXTERNALLY_VERIFIED":
        raise FH1ScoreBridgeV02Error(
            "prediction-execution policy cannot assert external no-hindsight verification"
        )
    try:
        mode = PredictionExecutionModeV02(payload["execution_mode"])
    except (TypeError, ValueError) as exc:
        raise FH1ScoreBridgeV02Error("prediction-execution policy mode is invalid") from exc
    if mode is PredictionExecutionModeV02.PROSPECTIVE_LIVE_ISSUE_TIME:
        if payload["latency_threshold_status"] != "APPLICABLE":
            raise FH1ScoreBridgeV02Error("live execution policy requires applicable thresholds")
        max_execution = _exact_int(
            payload["max_execution_latency_us"],
            name="maximum live prediction-execution latency",
        )
        max_seal = _exact_int(
            payload["max_seal_latency_us"],
            name="maximum live prediction-seal latency",
        )
        if max_seal < max_execution:
            raise FH1ScoreBridgeV02Error(
                "maximum live seal latency cannot precede maximum execution latency"
            )
    else:
        if payload["latency_threshold_status"] != "NOT_APPLICABLE":
            raise FH1ScoreBridgeV02Error(
                "retrospective execution policy thresholds must be NOT_APPLICABLE"
            )
        if (
            payload["max_execution_latency_us"] is not None
            or payload["max_seal_latency_us"] is not None
        ):
            raise FH1ScoreBridgeV02Error(
                "retrospective execution policy latency thresholds must be null"
            )
    return payload


def _validated_prediction_execution_policy_v02(
    policy: PredictionExecutionPolicyV02,
) -> dict[str, Any]:
    payload = _strict_payload(
        policy,
        exact_type=PredictionExecutionPolicyV02,
        provenance=_PREDICTION_EXECUTION_POLICY_PROVENANCE,
        digest_slot="_policy_sha256",
        name="prediction-execution policy v0.2",
    )
    return _checked_prediction_execution_policy_payload(
        payload,
        name="prediction-execution policy v0.2",
    )


def build_prediction_execution_policy_v02(
    *,
    policy_id: str,
    policy_source_sha256: str,
    execution_mode: PredictionExecutionModeV02,
    max_execution_latency_us: int | None,
    max_seal_latency_us: int | None,
) -> PredictionExecutionPolicyV02:
    """Issue one immutable mode/latency contract without claiming external freeze."""

    if type(execution_mode) is not PredictionExecutionModeV02:
        raise TypeError("execution_mode must have exact PredictionExecutionModeV02 type")
    payload = {
        "authority": dict(_AUTHORITY),
        "execution_mode": execution_mode.value,
        "external_no_hindsight_verification_status": "NOT_EXTERNALLY_VERIFIED",
        "latency_threshold_status": (
            "APPLICABLE"
            if execution_mode is PredictionExecutionModeV02.PROSPECTIVE_LIVE_ISSUE_TIME
            else "NOT_APPLICABLE"
        ),
        "max_execution_latency_us": max_execution_latency_us,
        "max_seal_latency_us": max_seal_latency_us,
        "policy_id": _identifier(policy_id, name="prediction-execution policy id"),
        "policy_source_sha256": _digest(
            policy_source_sha256,
            name="prediction-execution policy source",
        ),
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_PERSISTENT_REASONS),
        "schema_version": PREDICTION_EXECUTION_POLICY_V02_SCHEMA_VERSION,
        "status": ARTIFACT_STATUS,
    }
    _checked_prediction_execution_policy_payload(
        payload,
        name="prediction-execution policy v0.2",
    )
    raw = _canonical_bytes(payload)
    policy = object.__new__(PredictionExecutionPolicyV02)
    object.__setattr__(policy, "_canonical_bytes", raw)
    object.__setattr__(policy, "_policy_sha256", _sha256(raw))
    object.__setattr__(policy, "_provenance", _PREDICTION_EXECUTION_POLICY_PROVENANCE)
    _validated_prediction_execution_policy_v02(policy)
    return policy


def validate_prediction_execution_policy_v02(
    policy: PredictionExecutionPolicyV02,
) -> bool:
    _validated_prediction_execution_policy_v02(policy)
    return True


def _prediction_execution_policy_binding(
    policy: PredictionExecutionPolicyV02,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    payload = _validated_prediction_execution_policy_v02(policy)
    digest = policy._policy_sha256
    return {"policy": payload, "policy_sha256": digest}, payload, digest


def _checked_prediction_execution_policy_binding(
    value: object,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    binding = _exact_keys(
        value,
        set(_PREDICTION_EXECUTION_POLICY_BINDING_KEYS),
        name="prediction-execution policy binding",
    )
    policy_payload = _checked_prediction_execution_policy_payload(
        binding["policy"],
        name="embedded prediction-execution policy",
    )
    policy_sha256 = _digest(
        binding["policy_sha256"],
        name="prediction-execution policy digest",
    )
    if policy_sha256 != _sha256(_canonical_bytes(policy_payload)):
        raise FH1ScoreBridgeV02Error("prediction-execution policy digest drifted")
    return binding, policy_payload, policy_sha256


def _elapsed_microseconds(later: datetime, earlier: datetime) -> int:
    delta = later - earlier
    return delta.days * 86_400_000_000 + delta.seconds * 1_000_000 + delta.microseconds


def _validated_prediction_clocks(
    *,
    information_cutoff_at: datetime,
    prediction_executed_at: datetime,
    caller_declared_sealed_at: datetime,
    execution_mode: PredictionExecutionModeV02,
    execution_policy_payload: dict[str, Any],
) -> tuple[datetime, datetime, datetime]:
    cutoff = _aware_utc(information_cutoff_at, name="prediction information cutoff")
    executed = _aware_utc(prediction_executed_at, name="prediction_executed_at")
    sealed = _aware_utc(caller_declared_sealed_at, name="caller_declared_sealed_at")
    if type(execution_mode) is not PredictionExecutionModeV02:
        raise TypeError("execution_mode must have exact PredictionExecutionModeV02 type")
    if execution_mode.value != execution_policy_payload["execution_mode"]:
        raise FH1ScoreBridgeV02Error(
            "prediction execution mode differs from the artifact's single execution policy"
        )
    if not cutoff <= executed <= sealed:
        raise FH1ScoreBridgeV02Error(
            "prediction clocks must satisfy issue <= executed <= caller-declared seal"
        )
    if execution_mode is PredictionExecutionModeV02.PROSPECTIVE_LIVE_ISSUE_TIME:
        execution_latency = _elapsed_microseconds(executed, cutoff)
        seal_latency = _elapsed_microseconds(sealed, cutoff)
        if execution_latency > execution_policy_payload["max_execution_latency_us"]:
            raise FH1ScoreBridgeV02Error(
                "live prediction execution exceeds the frozen maximum latency"
            )
        if seal_latency > execution_policy_payload["max_seal_latency_us"]:
            raise FH1ScoreBridgeV02Error("live prediction seal exceeds the frozen maximum latency")
    return cutoff, executed, sealed


def _hex(value: float, *, name: str, difference: bool = False) -> str:
    if not math.isfinite(value):
        raise FloatingPointError(f"{name} is non-finite")
    lower, upper = (-1.0, 1.0) if difference else (0.0, 1.0)
    if not lower <= value <= upper:
        raise FH1ScoreBridgeV02Error(f"{name} is outside [{lower}, {upper}]")
    if value == 0.0:
        value = 0.0
    return value.hex()


def _checked_hex(value: object, *, name: str, difference: bool = False) -> float:
    if type(value) is not str or value != value.lower():
        raise TypeError(f"{name} must be canonical binary64 hexadecimal text")
    try:
        parsed = float.fromhex(value)
    except ValueError as exc:
        raise FH1ScoreBridgeV02Error(f"{name} is invalid binary64 text") from exc
    if value != _hex(parsed, name=name, difference=difference):
        raise FH1ScoreBridgeV02Error(f"{name} is not canonical binary64 text")
    return parsed


def _mean(values: list[float], *, name: str) -> float:
    if not values:
        raise FH1ScoreBridgeV02Error(f"{name} cannot average an empty roster")
    try:
        result = math.fsum(values) / len(values)
    except OverflowError as exc:
        raise FloatingPointError(f"{name} overflowed") from exc
    if not math.isfinite(result):
        raise FloatingPointError(f"{name} is non-finite")
    return result


@dataclass(frozen=True, slots=True)
class LandmarkRecordValidationInputV02:
    """Every dependency needed for official deterministic replay of one v0.2 row."""

    record: FH1LandmarkRecordV02
    screened_event: ScreenedEvent
    screening_eligibility_assessment: ScreeningEligibilityAssessmentV02
    snapshot_selection_receipt: IssueTimeSnapshotSelectionReceiptV02 | None = None
    event_source_index: EventSourceIndex | None = None
    record_universe: tuple[ImmutableIssueTimeRecord, ...] = ()
    issue_time_cascade_assessment: (
        IssueTimeCascadeAssessment | TechnicalAssessmentFailure | None
    ) = None
    prospective_rules_assessment: ProspectiveRulesAssessment | TechnicalAssessmentFailure | None = (
        None
    )


@dataclass(frozen=True, slots=True)
class LandmarkValidationInputV02:
    """One shared complete v0.2 master roster used by every bridge consumer."""

    manifest: FH1LandmarkManifestV02
    screened_event_manifest: ScreenedEventManifest
    origin_bridge: FH1OriginEligibilityBridge
    policy: LandmarkCandidatePolicy
    record_inputs: tuple[LandmarkRecordValidationInputV02, ...]


@dataclass(frozen=True, slots=True)
class LocationToGraphOriginMappingInputV02:
    """One event's claimed crosswalk row and availability clocks."""

    landmark_input: LandmarkRecordValidationInputV02
    graph: MovementSpillbackGraph
    origin: SealedEventOrigin
    mapping_source_sha256: str
    mapping_observed_at: datetime
    mapping_received_at: datetime
    mapping_available_at: datetime


class SealedPairedPredictionRecordV02(_FactoryArtifact):
    """Caller-declared execution/seal clocks; never proof of external chronology."""

    __slots__ = (
        "_candidate_result",
        "_canonical_bytes",
        "_comparator_result",
        "_prediction_execution_policy",
        "_provenance",
        "_record_sha256",
    )

    @property
    def record_sha256(self) -> str:
        _validated_sealed_paired_prediction_record_v02(self)
        return self._record_sha256

    def canonical_json_bytes(self) -> bytes:
        _validated_sealed_paired_prediction_record_v02(self)
        return bytes(self._canonical_bytes)


_SEALED_PREDICTION_KEYS: Final = {
    "authority",
    "caller_declared_sealed_at",
    "candidate",
    "chronology_status",
    "comparator",
    "event_id",
    "execution_mode",
    "forecast_origin_at",
    "information_regime",
    "information_regime_sha256",
    "issue_at",
    "method_pair_id",
    "parent_event_cluster_id",
    "prediction_execution_policy",
    "prediction_executed_at",
    "purpose",
    "reason_codes",
    "repeat_id",
    "repeat_roster_sha256",
    "schema_version",
    "score_design_sha256",
    "status",
}
_SEALED_METHOD_RESULT_KEYS: Final = {
    "method_id",
    "probability_result",
    "probability_result_sha256",
}
_EMBEDDED_PROBABILITY_RESULT_KEYS: Final = {
    "authority",
    "probability_binary64_hex",
    "purpose",
    "reason_codes",
    "receipt_kind",
    "receipt_sha256",
    "schema_version",
    "status",
}
_PREDICTION_INFORMATION_REGIME_KEYS: Final = {
    "compute_environment_record_sha256",
    "graph_sha256",
    "landmark_record_sha256",
    "location_mapping_bundle_sha256",
    "location_mapping_receipt_sha256",
    "location_mapping_registry_row_sha256",
    "location_mapping_registry_sha256",
    "origin_bridge_sha256",
    "origin_row_sha256",
    "origin_sha256",
    "parameters_sha256",
    "policy_sha256",
    "registry_sha256",
    "screening_eligibility_assessment_sha256",
    "snapshot_selection_receipt_sha256",
    "snapshot_sha256",
}


def _checked_embedded_probability_result(
    value: object,
    *,
    name: str,
) -> dict[str, Any]:
    payload = _exact_keys(
        value,
        set(_EMBEDDED_PROBABILITY_RESULT_KEYS),
        name=f"{name} embedded probability result",
    )
    if type(payload["authority"]) is not dict or any(
        item is not False for item in payload["authority"].values()
    ):
        raise FH1ScoreBridgeV02Error("embedded probability authority must remain false")
    _digest(payload["receipt_sha256"], name=f"{name} probability receipt")
    try:
        status = ProbabilityResultStatus(payload["status"])
    except (TypeError, ValueError) as exc:
        raise FH1ScoreBridgeV02Error("embedded probability status is invalid") from exc
    if status is ProbabilityResultStatus.VALID:
        _checked_hex(
            payload["probability_binary64_hex"],
            name=f"{name} embedded probability",
        )
        if payload["receipt_kind"] != "PREDICTION_OUTPUT":
            raise FH1ScoreBridgeV02Error("valid embedded probability has wrong receipt kind")
    elif payload["probability_binary64_hex"] is not None or payload["receipt_kind"] != "FAILURE":
        raise FH1ScoreBridgeV02Error("failed embedded probability payload drifted")
    return payload


def _validated_sealed_paired_prediction_record_v02(
    record: SealedPairedPredictionRecordV02,
    *,
    payload_memo: _PublicPayloadMemo | None = None,
    validated_probability_memo: _PublicPayloadMemo | None = None,
    validated_prediction_execution_policy: PredictionExecutionPolicyV02 | None = None,
    validated_prediction_execution_policy_binding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = _strict_payload(
        record,
        exact_type=SealedPairedPredictionRecordV02,
        provenance=_SEALED_PREDICTION_PROVENANCE,
        digest_slot="_record_sha256",
        name="sealed paired prediction v0.2",
    )
    _exact_keys(payload, set(_SEALED_PREDICTION_KEYS), name="sealed paired prediction v0.2")
    if payload["schema_version"] != SEALED_PAIRED_PREDICTION_V02_SCHEMA_VERSION:
        raise FH1ScoreBridgeV02Error("sealed paired-prediction schema drifted")
    if payload["status"] != ARTIFACT_STATUS or payload["purpose"] != ARTIFACT_PURPOSE:
        raise FH1ScoreBridgeV02Error("sealed paired-prediction envelope drifted")
    _checked_authority(payload["authority"])
    _checked_reasons(payload["reason_codes"])
    if (
        payload["chronology_status"]
        != "CALLER_DECLARED_EXECUTION_AND_SEAL_CLOCKS_EXTERNAL_CHRONOLOGY_AND_NO_HINDSIGHT_UNPROVEN"
    ):
        raise FH1ScoreBridgeV02Error("sealed paired-prediction chronology status drifted")
    for field in (
        "event_id",
        "method_pair_id",
        "parent_event_cluster_id",
        "repeat_id",
    ):
        _identifier(payload[field], name=f"sealed prediction {field}")
    for field in ("repeat_roster_sha256", "score_design_sha256"):
        _digest(payload[field], name=f"sealed prediction {field}")
    issue_at = _parse_time(payload["issue_at"], name="sealed prediction issue_at")
    forecast_origin = _parse_time(
        payload["forecast_origin_at"],
        name="sealed prediction forecast_origin_at",
    )
    executed_at = _parse_time(
        payload["prediction_executed_at"],
        name="sealed prediction prediction_executed_at",
    )
    sealed_at = _parse_time(
        payload["caller_declared_sealed_at"],
        name="sealed prediction caller_declared_sealed_at",
    )
    if forecast_origin != issue_at:
        raise FH1ScoreBridgeV02Error(
            "forecast origin must equal the v0.2 issue-time information cutoff"
        )
    if not issue_at <= executed_at <= sealed_at:
        raise FH1ScoreBridgeV02Error(
            "prediction clocks must satisfy issue <= executed <= caller-declared seal"
        )
    try:
        execution_mode = PredictionExecutionModeV02(payload["execution_mode"])
    except (TypeError, ValueError) as exc:
        raise FH1ScoreBridgeV02Error("prediction execution mode is invalid") from exc
    policy_binding, policy_payload, _ = _checked_prediction_execution_policy_binding(
        payload["prediction_execution_policy"]
    )
    _validated_prediction_clocks(
        information_cutoff_at=issue_at,
        prediction_executed_at=executed_at,
        caller_declared_sealed_at=sealed_at,
        execution_mode=execution_mode,
        execution_policy_payload=policy_payload,
    )
    attached_policy = getattr(record, "_prediction_execution_policy", None)
    if validated_prediction_execution_policy is None:
        attached_binding, _, _ = _prediction_execution_policy_binding(attached_policy)
    else:
        if (
            attached_policy is not validated_prediction_execution_policy
            or validated_prediction_execution_policy_binding is None
        ):
            raise FH1ScoreBridgeV02Error(
                "sealed prediction policy differs from its call-local validated attachment"
            )
        attached_binding = validated_prediction_execution_policy_binding
    if policy_binding != attached_binding:
        raise FH1ScoreBridgeV02Error(
            "sealed prediction-execution policy differs from its factory attachment"
        )
    information_regime = _exact_keys(
        payload["information_regime"],
        set(_PREDICTION_INFORMATION_REGIME_KEYS),
        name="sealed prediction information regime",
    )
    for field, digest in information_regime.items():
        _digest(digest, name=f"sealed prediction information regime {field}")
    if _digest(
        payload["information_regime_sha256"],
        name="sealed prediction information-regime digest",
    ) != _sha256(_canonical_bytes(information_regime)):
        raise FH1ScoreBridgeV02Error("sealed prediction information-regime digest drifted")
    method_ids: list[str] = []
    receipts: list[str] = []
    for arm_name in ("candidate", "comparator"):
        arm = _exact_keys(
            payload[arm_name],
            set(_SEALED_METHOD_RESULT_KEYS),
            name=f"sealed prediction {arm_name}",
        )
        method_ids.append(_identifier(arm["method_id"], name=f"{arm_name} method id"))
        result = _checked_embedded_probability_result(
            arm["probability_result"],
            name=arm_name,
        )
        if _digest(
            arm["probability_result_sha256"],
            name=f"{arm_name} probability-result digest",
        ) != _sha256(_canonical_bytes(result)):
            raise FH1ScoreBridgeV02Error("embedded probability-result digest drifted")
        receipts.append(result["receipt_sha256"])
    if method_ids[0] == method_ids[1]:
        raise FH1ScoreBridgeV02Error("sealed candidate and comparator methods must differ")
    if receipts[0] == receipts[1]:
        raise FH1ScoreBridgeV02Error("sealed prediction arms cannot share one receipt")
    for arm_name, attachment_name in (
        ("candidate", "_candidate_result"),
        ("comparator", "_comparator_result"),
    ):
        attached = getattr(record, attachment_name, None)
        if validated_probability_memo is None:
            memo = _PublicPayloadMemo() if payload_memo is None else payload_memo
            attached_payload, attached_raw = memo.get(
                attached,
                exact_type=ProbabilityResult,
                name=f"sealed {arm_name} probability attachment",
            )
        else:
            attached_payload, attached_raw = (
                validated_probability_memo.validated_probability_without_callback(
                    attached,
                    name=f"sealed {arm_name} probability attachment",
                )
            )
        arm = payload[arm_name]
        if arm["probability_result"] != attached_payload or arm[
            "probability_result_sha256"
        ] != _sha256(attached_raw):
            raise FH1ScoreBridgeV02Error(
                "sealed embedded probability differs from its factory attachment"
            )
    return payload


@dataclass(frozen=True, slots=True)
class EndpointValidationInputV02:
    """One admitted event and its fully replayable follow-up endpoint evidence."""

    landmark_input: LandmarkRecordValidationInputV02
    assessment: SpillbackEndpointAssessment
    graph: MovementSpillbackGraph
    origin: SealedEventOrigin
    registry: EvidenceFamilyRegistry
    parameters: SpillbackEndpointParameters
    evidence: SpillbackEvidence
    location_to_graph_origin_mapping_record_raw: bytes
    compute_environment_record_raw: bytes


@dataclass(frozen=True, slots=True)
class PairedPredictionValidationInputV02:
    """One issue-time candidate/comparator result cell without follow-up truth."""

    landmark_input: LandmarkRecordValidationInputV02
    repeat_id: str
    forecast_origin_at: datetime
    prediction_executed_at: datetime
    caller_declared_sealed_at: datetime
    execution_mode: PredictionExecutionModeV02
    graph: MovementSpillbackGraph
    origin: SealedEventOrigin
    registry: EvidenceFamilyRegistry
    parameters: SpillbackEndpointParameters
    candidate_result: ProbabilityResult
    comparator_result: ProbabilityResult
    compute_environment_record_raw: bytes
    sealed_record: SealedPairedPredictionRecordV02


@dataclass(frozen=True, slots=True)
class PairedPredictionIssuanceInputV02:
    """One immutable cell declaration for the batch sealed-record factory."""

    landmark_input: LandmarkRecordValidationInputV02
    repeat_id: str
    forecast_origin_at: datetime
    prediction_executed_at: datetime
    caller_declared_sealed_at: datetime
    execution_mode: PredictionExecutionModeV02
    graph: MovementSpillbackGraph
    origin: SealedEventOrigin
    registry: EvidenceFamilyRegistry
    parameters: SpillbackEndpointParameters
    candidate_result: ProbabilityResult
    comparator_result: ProbabilityResult


@dataclass(frozen=True, slots=True)
class _ExactInputIdentitySnapshot:
    value: object
    exact_type: type
    fields: tuple[tuple[str, object], ...]


def _capture_exact_input_identity(
    value: object,
    *,
    exact_type: type,
    field_names: tuple[str, ...],
) -> _ExactInputIdentitySnapshot:
    if type(value) is not exact_type:
        raise TypeError(f"input must have exact {exact_type.__name__} type")
    return _ExactInputIdentitySnapshot(
        value=value,
        exact_type=exact_type,
        fields=tuple((name, object.__getattribute__(value, name)) for name in field_names),
    )


def _sweep_exact_input_identity(snapshot: _ExactInputIdentitySnapshot) -> None:
    if type(snapshot.value) is not snapshot.exact_type:
        raise FH1ScoreBridgeV02Error("input type drifted within factory call")
    for name, expected in snapshot.fields:
        try:
            observed = object.__getattribute__(snapshot.value, name)
        except AttributeError as exc:
            raise FH1ScoreBridgeV02Error(f"input field disappeared within call: {name}") from exc
        if observed is not expected:
            raise FH1ScoreBridgeV02Error(f"input field identity drifted within call: {name}")


_ISSUANCE_INPUT_FIELDS: Final = (
    "landmark_input",
    "repeat_id",
    "forecast_origin_at",
    "prediction_executed_at",
    "caller_declared_sealed_at",
    "execution_mode",
    "graph",
    "origin",
    "registry",
    "parameters",
    "candidate_result",
    "comparator_result",
)
_PREDICTION_VALIDATION_INPUT_FIELDS: Final = (
    *_ISSUANCE_INPUT_FIELDS,
    "compute_environment_record_raw",
    "sealed_record",
)
_ENDPOINT_VALIDATION_INPUT_FIELDS: Final = (
    "landmark_input",
    "assessment",
    "graph",
    "origin",
    "registry",
    "parameters",
    "evidence",
    "location_to_graph_origin_mapping_record_raw",
    "compute_environment_record_raw",
)


@dataclass(frozen=True, slots=True)
class _BatchEntranceNode:
    value: object
    exact_type: type
    fields: tuple[tuple[str, object], ...]
    name: str


class _BatchEntranceLedger:
    """Bounded explicit caller-state ledger; never traverses arbitrary payload data."""

    __slots__ = ("_containers", "_edges", "_nodes", "_visits")

    def __init__(self) -> None:
        self._nodes: dict[int, _BatchEntranceNode] = {}
        self._containers: dict[int, tuple[object, int]] = {}
        self._edges = 0
        self._visits = 0

    def _consume_visit(self) -> None:
        if self._visits >= MAX_BATCH_ENTRANCE_LEDGER_VISITS:
            raise FH1ScoreBridgeV02Error(
                "batch entrance software visit budget exceeded; this does not authorize sharding"
            )
        self._visits += 1

    def claim_tuple(self, value: object, *, maximum: int, name: str) -> bool:
        """Budget one explicit tuple traversal; repeated containers are not rescanned."""

        self._consume_visit()
        if type(value) is not tuple:
            raise TypeError(f"{name} must be an immutable tuple")
        if len(value) > maximum:
            raise FH1ScoreBridgeV02Error(f"{name} exceeds its software roster cap")
        existing = self._containers.get(id(value))
        if existing is not None:
            if existing[0] is not value or existing[1] != len(value):
                raise FH1ScoreBridgeV02Error("batch entrance container identity collision")
            return False
        if len(value) > MAX_BATCH_ENTRANCE_LEDGER_EDGES - self._edges:
            raise FH1ScoreBridgeV02Error(
                "batch entrance software edge budget exceeded; this does not authorize sharding"
            )
        self._edges += len(value)
        self._containers[id(value)] = (value, len(value))
        return True

    def capture(
        self,
        value: object,
        *,
        exact_type: type,
        field_names: tuple[str, ...],
        name: str,
    ) -> bool:
        self._consume_visit()
        if type(value) is not exact_type:
            raise TypeError(f"{name} must have exact type {exact_type.__name__}")
        existing = self._nodes.get(id(value))
        if existing is not None:
            if existing.value is not value or existing.exact_type is not exact_type:
                raise FH1ScoreBridgeV02Error("batch entrance ledger identity collision")
            return False
        if len(self._nodes) >= MAX_BATCH_ENTRANCE_LEDGER_NODES:
            raise FH1ScoreBridgeV02Error(
                "batch entrance stateful-node cap exceeded; this does not authorize sharding"
            )
        try:
            fields = tuple((field, object.__getattribute__(value, field)) for field in field_names)
        except AttributeError as exc:
            raise FH1ScoreBridgeV02Error(f"{name} lacks an entrance-ledger field") from exc
        self._nodes[id(value)] = _BatchEntranceNode(value, exact_type, fields, name)
        return True

    def capture_artifact(
        self,
        value: object,
        *,
        exact_type: type,
        digest_slot: str,
        attachment_slots: tuple[str, ...] = (),
        name: str,
    ) -> bool:
        return self.capture(
            value,
            exact_type=exact_type,
            field_names=("_canonical_bytes", digest_slot, "_provenance", *attachment_slots),
            name=name,
        )

    def sweep(self, value: object) -> None:
        node = self._nodes.get(id(value))
        if node is None or node.value is not value:
            raise FH1ScoreBridgeV02Error("caller object lacks its batch entrance snapshot")
        if type(value) is not node.exact_type:
            raise FH1ScoreBridgeV02Error(f"{node.name} type drifted after batch entrance")
        for field, expected in node.fields:
            try:
                observed = object.__getattribute__(value, field)
            except AttributeError as exc:
                raise FH1ScoreBridgeV02Error(
                    f"{node.name} field disappeared after batch entrance"
                ) from exc
            if observed is not expected:
                raise FH1ScoreBridgeV02Error(
                    f"{node.name} field identity drifted after batch entrance: {field}"
                )

    def sweep_all(self) -> None:
        for node in self._nodes.values():
            self.sweep(node.value)


def _capture_batch_master_entrance(
    ledger: _BatchEntranceLedger,
    landmark_validation: LandmarkValidationInputV02,
) -> None:
    ledger.capture(
        landmark_validation,
        exact_type=LandmarkValidationInputV02,
        field_names=(
            "manifest",
            "screened_event_manifest",
            "origin_bridge",
            "policy",
            "record_inputs",
        ),
        name="landmark validation",
    )
    claimed_record_inputs = ledger.claim_tuple(
        landmark_validation.record_inputs,
        maximum=MAX_LANDMARK_EVENTS,
        name="landmark record_inputs",
    )
    if not claimed_record_inputs:
        raise FH1ScoreBridgeV02Error("landmark record_inputs were already traversed")
    if not landmark_validation.record_inputs:
        raise FH1ScoreBridgeV02Error("v0.2 landmark master roster is empty")
    ledger.capture_artifact(
        landmark_validation.manifest,
        exact_type=FH1LandmarkManifestV02,
        digest_slot="_manifest_sha256",
        attachment_slots=("_origin_bridge", "_policy", "_records", "_screened_event_manifest"),
        name="v0.2 landmark manifest",
    )
    manifest_records = landmark_validation.manifest._records
    if ledger.claim_tuple(
        manifest_records,
        maximum=MAX_LANDMARK_EVENTS,
        name="v0.2 landmark manifest records",
    ):
        for record in manifest_records:
            ledger.capture_artifact(
                record,
                exact_type=FH1LandmarkRecordV02,
                digest_slot="_record_sha256",
                attachment_slots=(
                    "_issue_time_cascade_assessment",
                    "_origin_bridge",
                    "_policy",
                    "_prospective_rules_assessment",
                    "_screened_event",
                    "_screening_eligibility_assessment",
                    "_snapshot_selection_receipt",
                ),
                name="v0.2 landmark manifest record",
            )
    ledger.capture_artifact(
        landmark_validation.screened_event_manifest,
        exact_type=ScreenedEventManifest,
        digest_slot="_manifest_sha256",
        name="screened event manifest",
    )
    ledger.capture_artifact(
        landmark_validation.policy,
        exact_type=LandmarkCandidatePolicy,
        digest_slot="_policy_sha256",
        name="landmark candidate policy",
    )
    bridge = landmark_validation.origin_bridge
    ledger.capture_artifact(
        bridge,
        exact_type=FH1OriginEligibilityBridge,
        digest_slot="_bridge_sha256",
        attachment_slots=(
            "_census",
            "_classifier_policy",
            "_index",
            "_latest_classification_receipts",
            "_per_version_receipts",
            "_source",
            "_source_screened_roster_bridge",
            "_tau0_spec",
        ),
        name="origin eligibility bridge",
    )
    for value, exact_type, digest_slot, name in (
        (bridge._source, EventSourceRegistration, "_registration_sha256", "event source"),
        (bridge._census, EventCensusSpec, "_census_sha256", "event census"),
        (bridge._index, EventSourceIndex, "_index_sha256", "event source index"),
        (bridge._classifier_policy, EventClassifierPolicy, "_policy_sha256", "classifier policy"),
        (bridge._tau0_spec, CandidateTau0Spec, "_tau0_sha256", "tau0 specification"),
        (
            bridge._source_screened_roster_bridge,
            FH1SourceScreenedRosterBridge,
            "_bridge_sha256",
            "source screened roster bridge",
        ),
    ):
        ledger.capture_artifact(value, exact_type=exact_type, digest_slot=digest_slot, name=name)
    for roster, exact_type, name in (
        (
            bridge._latest_classification_receipts,
            EventClassificationReceipt,
            "classification receipt",
        ),
        (bridge._per_version_receipts, PerVersionQualificationReceipt, "qualification receipt"),
    ):
        roster_maximum = (
            MAX_ORIGIN_LOGICAL_EVENTS
            if exact_type is EventClassificationReceipt
            else MAX_ORIGIN_SOURCE_VERSIONS
        )
        if ledger.claim_tuple(roster, maximum=roster_maximum, name=f"{name} roster"):
            for value in roster:
                ledger.capture_artifact(
                    value,
                    exact_type=exact_type,
                    digest_slot="_receipt_sha256",
                    name=name,
                )
    for record_input in landmark_validation.record_inputs:
        new_record_input = ledger.capture(
            record_input,
            exact_type=LandmarkRecordValidationInputV02,
            field_names=(
                "record",
                "screened_event",
                "screening_eligibility_assessment",
                "snapshot_selection_receipt",
                "event_source_index",
                "record_universe",
                "issue_time_cascade_assessment",
                "prospective_rules_assessment",
            ),
            name="landmark record validation input",
        )
        if not new_record_input:
            continue
        ledger.capture(
            record_input.screened_event,
            exact_type=ScreenedEvent,
            field_names=("event_id", "parent_event_cluster_id", "screening_record_sha256"),
            name="screened event",
        )
        ledger.capture_artifact(
            record_input.record,
            exact_type=FH1LandmarkRecordV02,
            digest_slot="_record_sha256",
            attachment_slots=(
                "_issue_time_cascade_assessment",
                "_origin_bridge",
                "_policy",
                "_prospective_rules_assessment",
                "_screened_event",
                "_screening_eligibility_assessment",
                "_snapshot_selection_receipt",
            ),
            name="v0.2 landmark record",
        )
        ledger.capture_artifact(
            record_input.screening_eligibility_assessment,
            exact_type=ScreeningEligibilityAssessmentV02,
            digest_slot="_assessment_sha256",
            attachment_slots=("_origin_bridge",),
            name="screening eligibility assessment",
        )
        receipt = record_input.snapshot_selection_receipt
        if receipt is not None:
            ledger.capture_artifact(
                receipt,
                exact_type=IssueTimeSnapshotSelectionReceiptV02,
                digest_slot="_receipt_sha256",
                attachment_slots=("_eligibility_assessment", "_event_source_index", "_snapshot"),
                name="snapshot selection receipt",
            )
            ledger.capture_artifact(
                receipt._snapshot,
                exact_type=IssueTimeSnapshot,
                digest_slot="_snapshot_sha256",
                name="issue-time snapshot",
            )
        if record_input.event_source_index is not None:
            ledger.capture_artifact(
                record_input.event_source_index,
                exact_type=EventSourceIndex,
                digest_slot="_index_sha256",
                name="record event-source index",
            )
        if ledger.claim_tuple(
            record_input.record_universe,
            maximum=MAX_ISSUE_TIME_UNIVERSE_RECORDS,
            name="record_universe",
        ):
            for record in record_input.record_universe:
                ledger.capture(
                    record,
                    exact_type=ImmutableIssueTimeRecord,
                    field_names=(
                        "record_id",
                        "logical_observation_id",
                        "revision_sequence",
                        "record_sha256",
                        "measurement_at",
                        "received_at",
                        "available_at",
                        "event_at",
                    ),
                    name="immutable issue-time record",
                )
        for assessment, expected_type, name in (
            (
                record_input.issue_time_cascade_assessment,
                IssueTimeCascadeAssessment,
                "issue-time cascade assessment",
            ),
            (
                record_input.prospective_rules_assessment,
                ProspectiveRulesAssessment,
                "prospective rules assessment",
            ),
        ):
            if assessment is None:
                continue
            exact_type = (
                TechnicalAssessmentFailure
                if type(assessment) is TechnicalAssessmentFailure
                else expected_type
            )
            digest_slot = (
                "_failure_sha256"
                if exact_type is TechnicalAssessmentFailure
                else "_assessment_sha256"
            )
            ledger.capture_artifact(
                assessment, exact_type=exact_type, digest_slot=digest_slot, name=name
            )


@dataclass(frozen=True, slots=True)
class _ValidatedLandmarkRecord:
    validation_input: LandmarkRecordValidationInputV02
    record: dict[str, Any]
    eligibility: dict[str, Any]
    selection: dict[str, Any] | None
    record_sha256: str
    eligibility_sha256: str
    selection_receipt_sha256: str | None


def build_location_to_graph_origin_mapping_record_raw_v02(
    mapping_inputs: tuple[LocationToGraphOriginMappingInputV02, ...],
) -> bytes:
    """Issue a canonical registry plus event receipts; it remains non-authoritative."""

    if type(mapping_inputs) is not tuple:
        raise TypeError("mapping_inputs must be an immutable tuple")
    if len(mapping_inputs) > MAX_LANDMARK_EVENTS:
        raise FH1ScoreBridgeV02Error("mapping input roster exceeds the cap")
    registry_rows_by_sha: dict[str, dict[str, Any]] = {}
    receipts: list[dict[str, Any]] = []
    for item in mapping_inputs:
        if type(item) is not LocationToGraphOriginMappingInputV02:
            raise TypeError("mapping_inputs must contain exact mapping inputs")
        if type(item.landmark_input) is not LandmarkRecordValidationInputV02:
            raise TypeError("mapping input landmark dependency has the wrong type")
        record, _ = _public_payload(
            item.landmark_input.record,
            exact_type=FH1LandmarkRecordV02,
            name="v0.2 landmark record",
        )
        eligibility, _ = _public_payload(
            item.landmark_input.screening_eligibility_assessment,
            exact_type=ScreeningEligibilityAssessmentV02,
            name="v0.2 screening eligibility",
        )
        graph_payload, _ = _public_payload(
            item.graph,
            exact_type=MovementSpillbackGraph,
            name="endpoint graph",
        )
        origin_payload, origin_raw = _public_payload(
            item.origin,
            exact_type=SealedEventOrigin,
            name="sealed event origin",
        )
        mapping_source = _digest(
            item.mapping_source_sha256,
            name="mapping source digest",
        )
        clocks = tuple(
            _aware_utc(value, name=name)
            for value, name in (
                (item.mapping_observed_at, "mapping_observed_at"),
                (item.mapping_received_at, "mapping_received_at"),
                (item.mapping_available_at, "mapping_available_at"),
            )
        )
        if clocks != tuple(sorted(clocks)):
            raise FH1ScoreBridgeV02Error(
                "mapping clocks must satisfy observed <= received <= available"
            )
        issue_at = _parse_time(record["origin"]["issue_at"], name="v0.2 issue_at")
        t0_at = _parse_time(eligibility["t0_at"], name="v0.2 t0_at")
        if clocks[-1] > issue_at:
            raise FH1ScoreBridgeV02Error("mapping must be available no later than issue")
        reissued = issue_event_origin(
            item.graph,
            event_id=record["event_id"],
            location_id=eligibility["origin_frozen_location_reference_id"],
            origin_vertex_ids=item.origin.origin_vertex_ids,
            evidence_cutoff_at=clocks[0],
            received_at=clocks[1],
            available_at=max(t0_at, clocks[2]),
            issue_at=issue_at,
        )
        if reissued.origin_sha256 != item.origin.origin_sha256:
            raise FH1ScoreBridgeV02Error(
                "supplied origin is not issued from v0.2 location and mapping clocks"
            )
        row_base = {
            "frozen_location_reference_id": eligibility["origin_frozen_location_reference_id"],
            "graph_sha256": graph_payload["graph_sha256"]
            if "graph_sha256" in graph_payload
            else item.graph.graph_sha256,
            "location_id": item.origin.location_id,
            "location_unit_kind": eligibility["origin_location_unit_kind"],
            "mapping_available_at": _time_text(clocks[2]),
            "mapping_observed_at": _time_text(clocks[0]),
            "mapping_received_at": _time_text(clocks[1]),
            "mapping_source_sha256": mapping_source,
            "network_or_map_version_sha256": eligibility["origin_network_or_map_version_sha256"],
            "origin_city_id": eligibility["origin_city_id"],
            "origin_vertex_ids": list(item.origin.origin_vertex_ids),
        }
        row_sha256 = _sha256(_canonical_bytes(row_base))
        row = {**row_base, "registry_row_sha256": row_sha256}
        previous = registry_rows_by_sha.setdefault(row_sha256, row)
        if previous != row:
            raise FH1ScoreBridgeV02Error("mapping registry-row digest collision")
        receipt_base = {
            "event_id": record["event_id"],
            "first_qualifying_origin": {field: eligibility[field] for field in _FIRST_ORIGIN_KEYS},
            "issue_at": record["origin"]["issue_at"],
            "landmark_record_sha256": item.landmark_input.record.record_sha256,
            "origin_bridge_sha256": record["origin_bridge_sha256"],
            "origin_row_sha256": record["origin_row_sha256"],
            "registry_row": row,
            "screening_eligibility_assessment_sha256": (
                item.landmark_input.screening_eligibility_assessment.assessment_sha256
            ),
            "sealed_event_origin": origin_payload,
            "sealed_event_origin_sha256": _sha256(origin_raw),
            "t0_at": eligibility["t0_at"],
        }
        receipts.append(
            {
                **receipt_base,
                "mapping_receipt_sha256": _sha256(_canonical_bytes(receipt_base)),
            }
        )
    registry_rows = sorted(
        registry_rows_by_sha.values(),
        key=lambda row: (
            row["origin_city_id"],
            row["frozen_location_reference_id"],
            row["location_unit_kind"],
            row["network_or_map_version_sha256"],
            row["graph_sha256"],
        ),
    )
    receipts.sort(key=lambda row: row["event_id"])
    payload = {
        "mapping_receipts": receipts,
        "registry_rows": registry_rows,
        "registry_sha256": _sha256(_canonical_bytes(registry_rows)),
        "schema_version": LOCATION_TO_GRAPH_ORIGIN_MAPPING_V02_SCHEMA_VERSION,
    }
    raw = _canonical_bytes(payload)
    if len(raw) > MAX_LOCATION_MAPPING_RECORD_BYTES:
        raise FH1ScoreBridgeV02Error("location mapping bundle exceeds the byte cap")
    _validated_location_mapping_bundle(raw)
    return raw


def _validate_landmark_record_input(
    value: LandmarkRecordValidationInputV02,
    *,
    origin_bridge: FH1OriginEligibilityBridge,
    policy: LandmarkCandidatePolicy,
) -> _ValidatedLandmarkRecord:
    if type(value) is not LandmarkRecordValidationInputV02:
        raise TypeError("landmark record input must have exact v0.2 validation-input type")
    if type(value.record_universe) is not tuple:
        raise TypeError("record_universe must be an immutable tuple")
    selection_payload: dict[str, Any] | None
    if value.snapshot_selection_receipt is None:
        if value.event_source_index is not None or value.record_universe:
            raise FH1ScoreBridgeV02Error(
                "snapshot-free landmark cannot carry selection-only source dependencies"
            )
        selection_payload = None
    else:
        if type(value.event_source_index) is not EventSourceIndex:
            raise TypeError("selected snapshot requires an exact EventSourceIndex")
        validate_issue_time_snapshot_selection_receipt_v02(
            value.snapshot_selection_receipt,
            screened_event=value.screened_event,
            eligibility_assessment=value.screening_eligibility_assessment,
            event_source_index=value.event_source_index,
            record_universe=value.record_universe,
        )
        selection_payload, selection_raw = _payload_after_official_validation(
            value.snapshot_selection_receipt,
            digest_slot="_receipt_sha256",
            name="v0.2 snapshot-selection receipt",
        )
    validate_landmark_record_v02(
        value.record,
        screened_event=value.screened_event,
        origin_bridge=origin_bridge,
        policy=policy,
        screening_eligibility_assessment=value.screening_eligibility_assessment,
        snapshot_selection_receipt=value.snapshot_selection_receipt,
        issue_time_cascade_assessment=value.issue_time_cascade_assessment,
        prospective_rules_assessment=value.prospective_rules_assessment,
    )
    record_payload, record_raw = _payload_after_official_validation(
        value.record,
        digest_slot="_record_sha256",
        name="v0.2 landmark record",
    )
    eligibility_payload, eligibility_raw = _payload_after_official_validation(
        value.screening_eligibility_assessment,
        digest_slot="_assessment_sha256",
        name="v0.2 screening eligibility",
    )
    return _ValidatedLandmarkRecord(
        validation_input=value,
        record=record_payload,
        eligibility=eligibility_payload,
        selection=selection_payload,
        record_sha256=_sha256(record_raw),
        eligibility_sha256=_sha256(eligibility_raw),
        selection_receipt_sha256=(
            None if value.snapshot_selection_receipt is None else _sha256(selection_raw)
        ),
    )


@dataclass(frozen=True, slots=True)
class _ValidatedMaster:
    manifest_payload: dict[str, Any]
    manifest_sha256: str
    records: dict[str, _ValidatedLandmarkRecord]


def _validated_master(value: LandmarkValidationInputV02) -> _ValidatedMaster:
    if type(value) is not LandmarkValidationInputV02:
        raise TypeError("landmark_validation must have exact LandmarkValidationInputV02 type")
    if type(value.record_inputs) is not tuple:
        raise TypeError("landmark record_inputs must be an immutable tuple")
    if not value.record_inputs or len(value.record_inputs) > MAX_LANDMARK_EVENTS:
        raise FH1ScoreBridgeV02Error("v0.2 landmark master roster is empty or oversized")
    checked: dict[str, _ValidatedLandmarkRecord] = {}
    records: list[FH1LandmarkRecordV02] = []
    for item in value.record_inputs:
        validated = _validate_landmark_record_input(
            item,
            origin_bridge=value.origin_bridge,
            policy=value.policy,
        )
        event_id = validated.record["event_id"]
        if event_id in checked:
            raise FH1ScoreBridgeV02Error("duplicate event in v0.2 landmark master")
        checked[event_id] = validated
        records.append(item.record)
    validate_landmark_manifest_v02(
        value.manifest,
        screened_event_manifest=value.screened_event_manifest,
        origin_bridge=value.origin_bridge,
        policy=value.policy,
        records=tuple(records),
    )
    manifest_payload, manifest_raw = _payload_after_official_validation(
        value.manifest,
        digest_slot="_manifest_sha256",
        name="v0.2 landmark manifest",
    )
    manifest_event_ids = {row["event_id"] for row in manifest_payload["rows"]}
    if set(checked) != manifest_event_ids:
        raise FH1ScoreBridgeV02Error("landmark validation inputs do not exactly cover manifest")
    return _ValidatedMaster(
        manifest_payload=manifest_payload,
        manifest_sha256=_sha256(manifest_raw),
        records=checked,
    )


def _validate_reused_design(
    *,
    landmark_validation: LandmarkValidationInputV02,
    master: _ValidatedMaster,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, str], str, str]:
    design, design_raw = _public_payload(
        score_design,
        exact_type=FH1ScoreDesign,
        name="v0.1 reusable F-H1 score design",
    )
    roster, roster_raw = _public_payload(
        repeat_roster,
        exact_type=FrozenAlgorithmicRepeatRoster,
        name="v0.1 reusable algorithmic-repeat roster",
    )
    design_sha256 = _sha256(design_raw)
    roster_sha256 = _sha256(roster_raw)
    expected = {
        "landmark_policy_sha256": master.manifest_payload["policy_sha256"],
        "repeat_roster_sha256": roster_sha256,
        "screened_event_manifest_sha256": master.manifest_payload[
            "screened_event_manifest_sha256"
        ],
    }
    if any(design[field] != digest for field, digest in expected.items()):
        raise FH1ScoreBridgeV02Error("score design is bound to a different v0.2 master input")
    admitted = {
        event_id: row
        for event_id, row in master.records.items()
        if row.record["disposition"] == LandmarkDispositionV02.ADMITTED.value
        and row.record["admitted"] is True
    }
    city_by_cluster: dict[str, str] = {}
    for validated in admitted.values():
        cluster_id = validated.record["parent_event_cluster_id"]
        city_id = validated.eligibility["origin_city_id"]
        if type(city_id) is not str:
            raise FH1ScoreBridgeV02Error("admitted event lacks its prospective origin city")
        previous = city_by_cluster.setdefault(cluster_id, city_id)
        if previous != city_id:
            raise FH1ScoreBridgeV02Error("one parent event cluster cannot span cities")
    observed_mapping = {
        row["parent_event_cluster_id"]: row["city_id"]
        for row in design["parent_cluster_city_mapping"]
    }
    if observed_mapping != city_by_cluster:
        raise FH1ScoreBridgeV02Error(
            "score-design parent-cluster city mapping must exactly cover admitted v0.2 clusters"
        )
    if type(roster.get("repeat_ids")) is not list or not roster["repeat_ids"]:
        raise FH1ScoreBridgeV02Error("repeat roster is empty")
    return design, roster, city_by_cluster, design_sha256, roster_sha256


def _landmark_row(
    validated: _ValidatedLandmarkRecord,
) -> dict[str, Any]:
    record = validated.record
    eligibility = validated.eligibility
    selection = validated.selection
    return {
        "admitted": record["admitted"],
        "city_id": eligibility["origin_city_id"],
        "disposition": record["disposition"],
        "event_id": record["event_id"],
        "frozen_location_reference_id": eligibility["origin_frozen_location_reference_id"],
        "issue_at": record["origin"]["issue_at"],
        "landmark_record_sha256": validated.record_sha256,
        "origin_bridge_sha256": record["origin_bridge_sha256"],
        "origin_row_sha256": record["origin_row_sha256"],
        "parent_event_cluster_id": record["parent_event_cluster_id"],
        "screening_eligibility_assessment_sha256": (validated.eligibility_sha256),
        "snapshot_selection_receipt_sha256": validated.selection_receipt_sha256,
        "snapshot_sha256": None if selection is None else selection["snapshot_sha256"],
    }


def _validate_origin_binding(
    *,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    record: dict[str, Any],
    eligibility: dict[str, Any],
    payload_memo: _PublicPayloadMemo | None = None,
    dependency_memo: _CallLocalDependencyMemo | None = None,
) -> tuple[dict[str, Any], str, dict[str, Any], str]:
    if dependency_memo is None:
        memo = _PublicPayloadMemo() if payload_memo is None else payload_memo
        graph_payload, graph_raw = memo.get(
            graph,
            exact_type=MovementSpillbackGraph,
            name="endpoint graph",
        )
        origin_payload, origin_raw = memo.get(
            origin,
            exact_type=SealedEventOrigin,
            name="sealed event origin",
        )
    else:
        graph_payload, graph_raw = dependency_memo.get_or_validate_public(
            graph,
            exact_type=MovementSpillbackGraph,
            digest_slot="_graph_sha256",
            name="endpoint graph",
        )
        origin_payload, origin_raw = dependency_memo.get_or_validate_public(
            origin,
            exact_type=SealedEventOrigin,
            digest_slot="_origin_sha256",
            name="sealed event origin",
        )
    graph_sha256 = _sha256(graph_raw)
    origin_sha256 = _sha256(origin_raw)
    if origin_payload["graph_sha256"] != graph_sha256:
        raise FH1ScoreBridgeV02Error("event origin is bound to a different endpoint graph")
    if origin_payload["event_id"] != record["event_id"]:
        raise FH1ScoreBridgeV02Error("event origin and v0.2 landmark event ids differ")
    if origin_payload["location_id"] != eligibility["origin_frozen_location_reference_id"]:
        raise FH1ScoreBridgeV02Error(
            "event origin location differs from the v0.2 first-qualifying frozen location"
        )
    issue_at = _parse_time(record["origin"]["issue_at"], name="v0.2 landmark issue_at")
    if _parse_time(origin_payload["issue_at"], name="sealed origin issue_at") != issue_at:
        raise FH1ScoreBridgeV02Error("event origin issue time differs from v0.2 landmark")
    return graph_payload, graph_sha256, origin_payload, origin_sha256


def _endpoint_row(
    value: EndpointValidationInputV02,
    *,
    input_fields: dict[str, object],
    master_item: _ValidatedLandmarkRecord,
    city_id: str,
    compute_environment_record_raw: bytes,
    compute_environment_context: _ValidatedComputeEnvironmentContext,
    mapping_context: _ValidatedLocationMappingContext,
    payload_memo: _PublicPayloadMemo,
    dependency_memo: _CallLocalDependencyMemo,
    mapping_binding_cache: dict[tuple[int, int, int], tuple[object, ...]],
) -> dict[str, Any]:
    if type(value) is not EndpointValidationInputV02:
        raise TypeError("endpoint input must have exact EndpointValidationInputV02 type")
    landmark_input = master_item.validation_input
    record = master_item.record
    eligibility = master_item.eligibility
    selection = master_item.selection
    if input_fields["landmark_input"] is not landmark_input:
        raise FH1ScoreBridgeV02Error("endpoint uses a bespoke landmark input outside the master")
    if record["disposition"] != LandmarkDispositionV02.ADMITTED.value or not record["admitted"]:
        raise FH1ScoreBridgeV02Error("only ADMITTED v0.2 landmarks may receive endpoints")
    if selection is None or landmark_input.snapshot_selection_receipt is None:
        raise FH1ScoreBridgeV02Error("admitted endpoint lacks snapshot-selection lineage")
    if input_fields["compute_environment_record_raw"] != compute_environment_record_raw:
        raise FH1ScoreBridgeV02Error(
            "all endpoints must bind the artifact's single compute environment"
        )
    assessment = input_fields["assessment"]
    graph = input_fields["graph"]
    origin = input_fields["origin"]
    registry = input_fields["registry"]
    parameters = input_fields["parameters"]
    evidence = input_fields["evidence"]
    before = (
        dependency_memo.capture_before_official_validation(
            graph,
            exact_type=MovementSpillbackGraph,
            digest_slot="_graph_sha256",
            name="endpoint graph",
        ),
        dependency_memo.capture_before_official_validation(
            origin,
            exact_type=SealedEventOrigin,
            digest_slot="_origin_sha256",
            name="sealed event origin",
        ),
        dependency_memo.capture_before_official_validation(
            registry,
            exact_type=EvidenceFamilyRegistry,
            digest_slot="_registry_sha256",
            name="evidence registry",
        ),
        dependency_memo.capture_before_official_validation(
            parameters,
            exact_type=SpillbackEndpointParameters,
            digest_slot="_parameters_sha256",
            name="endpoint parameters",
        ),
        dependency_memo.capture_before_official_validation(
            evidence,
            exact_type=SpillbackEvidence,
            digest_slot="_evidence_sha256",
            name="spillback evidence",
        ),
        dependency_memo.capture_before_official_validation(
            assessment,
            exact_type=SpillbackEndpointAssessment,
            digest_slot="_assessment_sha256",
            attachment_slots=("_path",),
            name="spillback assessment",
        ),
    )
    # This is the one official endpoint/dependency replay for these snapshots.
    compute_binding = _compute_environment_binding_from_context(
        input_fields["compute_environment_record_raw"],
        compute_environment_context,
    )
    validate_spillback_assessment(
        assessment,
        graph=graph,
        origin=origin,
        registry=registry,
        parameters=parameters,
        evidence=evidence,
    )
    validated = tuple(
        dependency_memo.remember_after_official_validation(snapshot) for snapshot in before
    )
    _, registry_raw = validated[2]
    _, parameters_raw = validated[3]
    _, evidence_raw = validated[4]
    assessment_payload, assessment_raw = validated[5]
    _, graph_sha256, _, origin_sha256 = _validate_origin_binding(
        graph=graph,
        origin=origin,
        record=record,
        eligibility=eligibility,
        payload_memo=payload_memo,
        dependency_memo=dependency_memo,
    )
    registry_row, mapping_receipt, mapping_bundle_sha256 = _validated_location_mapping_record(
        input_fields["location_to_graph_origin_mapping_record_raw"],
        validated_landmark=master_item,
        graph=graph,
        origin=origin,
        mapping_context=mapping_context,
        payload_memo=payload_memo,
        dependency_memo=dependency_memo,
        binding_cache=mapping_binding_cache,
    )
    mapping_bundle = mapping_context.payload
    information_regime = {
        "compute_environment_record_sha256": compute_binding["record_sha256"],
        "graph_sha256": graph_sha256,
        "landmark_record_sha256": master_item.record_sha256,
        "location_mapping_bundle_sha256": mapping_bundle_sha256,
        "location_mapping_receipt_sha256": mapping_receipt["mapping_receipt_sha256"],
        "location_mapping_registry_row_sha256": registry_row["registry_row_sha256"],
        "location_mapping_registry_sha256": mapping_bundle["registry_sha256"],
        "origin_bridge_sha256": record["origin_bridge_sha256"],
        "origin_row_sha256": record["origin_row_sha256"],
        "origin_sha256": origin_sha256,
        "parameters_sha256": _sha256(parameters_raw),
        "policy_sha256": record["policy_sha256"],
        "registry_sha256": _sha256(registry_raw),
        "screening_eligibility_assessment_sha256": master_item.eligibility_sha256,
        "snapshot_selection_receipt_sha256": master_item.selection_receipt_sha256,
        "snapshot_sha256": selection["snapshot_sha256"],
    }
    base = {
        "assessment_sha256": _sha256(assessment_raw),
        "city_id": city_id,
        "endpoint_state": assessment_payload["endpoint_state"],
        "event_id": record["event_id"],
        "evidence_sha256": _sha256(evidence_raw),
        "frozen_location_reference_id": eligibility["origin_frozen_location_reference_id"],
        "information_regime_sha256": _sha256(_canonical_bytes(information_regime)),
        "issue_at": record["origin"]["issue_at"],
        "location_mapping_receipt": mapping_receipt,
        "parent_event_cluster_id": record["parent_event_cluster_id"],
        **information_regime,
    }
    return {**base, "endpoint_binding_sha256": _sha256(_canonical_bytes(base))}


def _probability_parts(
    result: ProbabilityResult,
    *,
    name: str,
    payload_memo: _PublicPayloadMemo | None = None,
    validated_probability_memo: _PublicPayloadMemo | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if type(result) is not ProbabilityResult:
        raise TypeError(f"{name} must have exact ProbabilityResult type")
    if validated_probability_memo is None:
        memo = _PublicPayloadMemo() if payload_memo is None else payload_memo
        payload, raw = memo.get(result, exact_type=ProbabilityResult, name=name)
    else:
        payload, raw = validated_probability_memo.validated_probability_without_callback(
            result,
            name=name,
        )
    probability_hex = payload["probability_binary64_hex"]
    if probability_hex is not None:
        _checked_hex(probability_hex, name=name)
    return (
        {
            "probability_binary64_hex": probability_hex,
            "receipt_sha256": payload["receipt_sha256"],
            "result_sha256": _sha256(raw),
            "status": payload["status"],
        },
        payload,
    )


def _probability_row(result: ProbabilityResult, *, name: str) -> dict[str, Any]:
    row, _ = _probability_parts(result, name=name)
    return row


def _expected_sealed_prediction_payload(
    *,
    master_item: _ValidatedLandmarkRecord,
    repeat_id: str,
    forecast_origin_at: datetime,
    prediction_executed_at: datetime,
    caller_declared_sealed_at: datetime,
    execution_mode: PredictionExecutionModeV02,
    execution_policy_binding: dict[str, Any],
    execution_policy_payload: dict[str, Any],
    execution_policy_sha256: str,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    candidate_result: ProbabilityResult,
    comparator_result: ProbabilityResult,
    compute_environment_record_raw: bytes,
    compute_environment_context: _ValidatedComputeEnvironmentContext,
    location_mapping_record_raw: bytes,
    mapping_context: _ValidatedLocationMappingContext,
    payload_memo: _PublicPayloadMemo,
    mapping_binding_cache: dict[tuple[int, int, int], tuple[object, ...]],
    design: dict[str, Any],
    design_sha256: str,
    roster_sha256: str,
    repeat_ids: tuple[str, ...],
    dependency_memo: _CallLocalDependencyMemo | None = None,
    validated_probability_memo: _PublicPayloadMemo | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    record = master_item.record
    eligibility = master_item.eligibility
    selection = master_item.selection
    if record["disposition"] != LandmarkDispositionV02.ADMITTED.value or not record["admitted"]:
        raise FH1ScoreBridgeV02Error("only ADMITTED v0.2 landmarks may receive predictions")
    if selection is None or master_item.selection_receipt_sha256 is None:
        raise FH1ScoreBridgeV02Error("admitted prediction lacks snapshot-selection lineage")
    _, graph_sha256, _, origin_sha256 = _validate_origin_binding(
        graph=graph,
        origin=origin,
        record=record,
        eligibility=eligibility,
        payload_memo=payload_memo,
        dependency_memo=dependency_memo,
    )
    if dependency_memo is None:
        _, registry_raw = payload_memo.get(
            registry,
            exact_type=EvidenceFamilyRegistry,
            name="evidence registry",
        )
        _, parameters_raw = payload_memo.get(
            parameters,
            exact_type=SpillbackEndpointParameters,
            name="endpoint parameters",
        )
    else:
        _, registry_raw = dependency_memo.get_or_validate_public(
            registry,
            exact_type=EvidenceFamilyRegistry,
            digest_slot="_registry_sha256",
            name="evidence registry",
        )
        _, parameters_raw = dependency_memo.get_or_validate_public(
            parameters,
            exact_type=SpillbackEndpointParameters,
            digest_slot="_parameters_sha256",
            name="endpoint parameters",
        )
    compute_binding = _compute_environment_binding_from_context(
        compute_environment_record_raw,
        compute_environment_context,
    )
    registry_row, mapping_receipt, mapping_bundle_sha256 = _validated_location_mapping_record(
        location_mapping_record_raw,
        validated_landmark=master_item,
        graph=graph,
        origin=origin,
        mapping_context=mapping_context,
        payload_memo=payload_memo,
        dependency_memo=dependency_memo,
        binding_cache=mapping_binding_cache,
    )
    mapping_bundle = mapping_context.payload
    issue_at = _parse_time(record["origin"]["issue_at"], name="v0.2 landmark issue_at")
    forecast_origin = _aware_utc(forecast_origin_at, name="forecast_origin_at")
    if forecast_origin != issue_at:
        raise FH1ScoreBridgeV02Error(
            "forecast origin must equal the v0.2 issue-time information cutoff"
        )
    _, executed_at, declared_seal = _validated_prediction_clocks(
        information_cutoff_at=issue_at,
        prediction_executed_at=prediction_executed_at,
        caller_declared_sealed_at=caller_declared_sealed_at,
        execution_mode=execution_mode,
        execution_policy_payload=execution_policy_payload,
    )
    checked_repeat_id = _identifier(repeat_id, name="repeat id")
    if checked_repeat_id not in repeat_ids:
        raise FH1ScoreBridgeV02Error("prediction repeat is outside the exact roster")
    candidate, candidate_payload = _probability_parts(
        candidate_result,
        name="candidate probability result",
        payload_memo=payload_memo,
        validated_probability_memo=validated_probability_memo,
    )
    comparator, comparator_payload = _probability_parts(
        comparator_result,
        name="comparator probability result",
        payload_memo=payload_memo,
        validated_probability_memo=validated_probability_memo,
    )
    if candidate["receipt_sha256"] == comparator["receipt_sha256"]:
        raise FH1ScoreBridgeV02Error("candidate and comparator cannot share a result receipt")
    information_regime = {
        "compute_environment_record_sha256": compute_binding["record_sha256"],
        "graph_sha256": graph_sha256,
        "landmark_record_sha256": master_item.record_sha256,
        "location_mapping_bundle_sha256": mapping_bundle_sha256,
        "location_mapping_receipt_sha256": mapping_receipt["mapping_receipt_sha256"],
        "location_mapping_registry_row_sha256": registry_row["registry_row_sha256"],
        "location_mapping_registry_sha256": mapping_bundle["registry_sha256"],
        "origin_bridge_sha256": record["origin_bridge_sha256"],
        "origin_row_sha256": record["origin_row_sha256"],
        "origin_sha256": origin_sha256,
        "parameters_sha256": _sha256(parameters_raw),
        "policy_sha256": design["landmark_policy_sha256"],
        "registry_sha256": _sha256(registry_raw),
        "screening_eligibility_assessment_sha256": master_item.eligibility_sha256,
        "snapshot_selection_receipt_sha256": master_item.selection_receipt_sha256,
        "snapshot_sha256": selection["snapshot_sha256"],
    }
    sealed_payload = {
        "authority": dict(_AUTHORITY),
        "caller_declared_sealed_at": _time_text(declared_seal),
        "candidate": {
            "method_id": design["candidate_method_id"],
            "probability_result": candidate_payload,
            "probability_result_sha256": candidate["result_sha256"],
        },
        "chronology_status": (
            "CALLER_DECLARED_EXECUTION_AND_SEAL_CLOCKS_EXTERNAL_CHRONOLOGY_AND_NO_HINDSIGHT_UNPROVEN"
        ),
        "comparator": {
            "method_id": design["comparator_method_id"],
            "probability_result": comparator_payload,
            "probability_result_sha256": comparator["result_sha256"],
        },
        "event_id": record["event_id"],
        "execution_mode": execution_mode.value,
        "forecast_origin_at": _time_text(forecast_origin),
        "information_regime": information_regime,
        "information_regime_sha256": _sha256(_canonical_bytes(information_regime)),
        "issue_at": record["origin"]["issue_at"],
        "method_pair_id": design["method_pair_id"],
        "parent_event_cluster_id": record["parent_event_cluster_id"],
        "prediction_execution_policy": execution_policy_binding,
        "prediction_executed_at": _time_text(executed_at),
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_PERSISTENT_REASONS),
        "repeat_id": checked_repeat_id,
        "repeat_roster_sha256": roster_sha256,
        "schema_version": SEALED_PAIRED_PREDICTION_V02_SCHEMA_VERSION,
        "score_design_sha256": design_sha256,
        "status": ARTIFACT_STATUS,
    }
    row = {
        "caller_declared_sealed_at": _time_text(declared_seal),
        "candidate": {**candidate, "method_id": design["candidate_method_id"]},
        "comparator": {**comparator, "method_id": design["comparator_method_id"]},
        "event_id": record["event_id"],
        "execution_mode": execution_mode.value,
        "forecast_origin_at": _time_text(forecast_origin),
        "information_regime_sha256": sealed_payload["information_regime_sha256"],
        "issue_at": record["origin"]["issue_at"],
        "method_pair_id": design["method_pair_id"],
        "parent_event_cluster_id": record["parent_event_cluster_id"],
        "prediction_execution_policy_sha256": execution_policy_sha256,
        "prediction_executed_at": _time_text(executed_at),
        "repeat_id": checked_repeat_id,
        **information_regime,
    }
    return sealed_payload, row


def _prediction_row(
    value: PairedPredictionValidationInputV02,
    *,
    input_fields: dict[str, object],
    master_item: _ValidatedLandmarkRecord,
    city_id: str,
    repeat_ids: tuple[str, ...],
    location_mapping_record_raw: bytes,
    compute_environment_record_raw: bytes,
    compute_environment_context: _ValidatedComputeEnvironmentContext,
    execution_policy_binding: dict[str, Any],
    execution_policy_payload: dict[str, Any],
    execution_policy_sha256: str,
    design: dict[str, Any],
    design_sha256: str,
    roster_sha256: str,
    mapping_context: _ValidatedLocationMappingContext,
    payload_memo: _PublicPayloadMemo,
    dependency_memo: _CallLocalDependencyMemo,
    mapping_binding_cache: dict[tuple[int, int, int], tuple[object, ...]],
) -> tuple[
    dict[str, Any],
    dict[str, Any],
    ProbabilityResult,
    ProbabilityResult,
    PredictionExecutionPolicyV02,
]:
    if type(value) is not PairedPredictionValidationInputV02:
        raise TypeError("prediction input must have exact PairedPredictionValidationInputV02 type")
    landmark_input = master_item.validation_input
    eligibility = master_item.eligibility
    if input_fields["landmark_input"] is not landmark_input:
        raise FH1ScoreBridgeV02Error("prediction uses a bespoke landmark input outside the master")
    if input_fields["compute_environment_record_raw"] != compute_environment_record_raw:
        raise FH1ScoreBridgeV02Error(
            "all prediction cells must bind the artifact's single compute environment"
        )
    sealed_record = input_fields["sealed_record"]
    if type(sealed_record) is not SealedPairedPredictionRecordV02:
        raise TypeError(
            "sealed paired prediction v0.2 must have exact type SealedPairedPredictionRecordV02"
        )
    attached_candidate = getattr(sealed_record, "_candidate_result", None)
    attached_comparator = getattr(sealed_record, "_comparator_result", None)
    attached_policy = getattr(sealed_record, "_prediction_execution_policy", None)
    observed = _validated_sealed_paired_prediction_record_v02(
        sealed_record,
        payload_memo=payload_memo,
    )
    if (
        getattr(sealed_record, "_candidate_result", None) is not attached_candidate
        or getattr(sealed_record, "_comparator_result", None) is not attached_comparator
        or getattr(sealed_record, "_prediction_execution_policy", None) is not attached_policy
    ):
        raise FH1ScoreBridgeV02Error("sealed prediction attachment changed during validation")
    expected, base = _expected_sealed_prediction_payload(
        master_item=master_item,
        repeat_id=input_fields["repeat_id"],
        forecast_origin_at=input_fields["forecast_origin_at"],
        prediction_executed_at=input_fields["prediction_executed_at"],
        caller_declared_sealed_at=input_fields["caller_declared_sealed_at"],
        execution_mode=input_fields["execution_mode"],
        execution_policy_binding=execution_policy_binding,
        execution_policy_payload=execution_policy_payload,
        execution_policy_sha256=execution_policy_sha256,
        graph=input_fields["graph"],
        origin=input_fields["origin"],
        registry=input_fields["registry"],
        parameters=input_fields["parameters"],
        candidate_result=input_fields["candidate_result"],
        comparator_result=input_fields["comparator_result"],
        compute_environment_record_raw=input_fields["compute_environment_record_raw"],
        compute_environment_context=compute_environment_context,
        location_mapping_record_raw=location_mapping_record_raw,
        mapping_context=mapping_context,
        payload_memo=payload_memo,
        mapping_binding_cache=mapping_binding_cache,
        design=design,
        design_sha256=design_sha256,
        roster_sha256=roster_sha256,
        repeat_ids=repeat_ids,
        dependency_memo=dependency_memo,
    )
    if observed != expected:
        raise FH1ScoreBridgeV02Error(
            "sealed paired prediction differs from validated dependency replay"
        )
    base = {
        **base,
        "city_id": city_id,
        "frozen_location_reference_id": eligibility["origin_frozen_location_reference_id"],
        "sealed_prediction_record_sha256": _sha256(_canonical_bytes(observed)),
    }
    return (
        {**base, "prediction_cell_sha256": _sha256(_canonical_bytes(base))},
        expected,
        attached_candidate,
        attached_comparator,
        attached_policy,
    )


def _seal_paired_prediction_payload(
    payload: dict[str, Any],
    *,
    candidate_result: ProbabilityResult,
    comparator_result: ProbabilityResult,
    prediction_execution_policy: PredictionExecutionPolicyV02,
    prediction_execution_policy_binding: dict[str, Any] | None = None,
    payload_memo: _PublicPayloadMemo | None = None,
    validated_probability_memo: _PublicPayloadMemo | None = None,
) -> SealedPairedPredictionRecordV02:
    raw = _canonical_bytes(payload)
    record = object.__new__(SealedPairedPredictionRecordV02)
    object.__setattr__(record, "_candidate_result", candidate_result)
    object.__setattr__(record, "_canonical_bytes", raw)
    object.__setattr__(record, "_comparator_result", comparator_result)
    object.__setattr__(record, "_prediction_execution_policy", prediction_execution_policy)
    object.__setattr__(record, "_provenance", _SEALED_PREDICTION_PROVENANCE)
    object.__setattr__(record, "_record_sha256", _sha256(raw))
    _validated_sealed_paired_prediction_record_v02(
        record,
        payload_memo=payload_memo,
        validated_probability_memo=validated_probability_memo,
        validated_prediction_execution_policy=(
            prediction_execution_policy
            if prediction_execution_policy_binding is not None
            else None
        ),
        validated_prediction_execution_policy_binding=prediction_execution_policy_binding,
    )
    return record


def _sealed_prediction_state_sweep_without_callbacks(
    record: SealedPairedPredictionRecordV02,
    *,
    expected_payload: dict[str, Any],
    candidate_result: ProbabilityResult,
    comparator_result: ProbabilityResult,
    prediction_execution_policy: PredictionExecutionPolicyV02,
    prediction_execution_policy_binding: dict[str, Any],
    payload_memo: _PublicPayloadMemo,
) -> dict[str, Any]:
    """Close prediction attachments without callbacks after their public validation.

    This is deliberately not an atomic snapshot of the landmark/endpoint dependency DAG.
    """

    if type(record) is not SealedPairedPredictionRecordV02:
        raise TypeError("sealed prediction sweep requires the exact record type")
    try:
        raw = object.__getattribute__(record, "_canonical_bytes")
        digest = object.__getattribute__(record, "_record_sha256")
        provenance = object.__getattribute__(record, "_provenance")
        attached_candidate = object.__getattribute__(record, "_candidate_result")
        attached_comparator = object.__getattribute__(record, "_comparator_result")
        attached_policy = object.__getattribute__(record, "_prediction_execution_policy")
    except AttributeError as exc:
        raise FH1ScoreBridgeV02Error(
            "sealed prediction state disappeared after official validation"
        ) from exc
    if (
        type(raw) is not bytes
        or type(digest) is not str
        or provenance is not _SEALED_PREDICTION_PROVENANCE
        or digest != _sha256(raw)
    ):
        raise FH1ScoreBridgeV02Error("sealed prediction drifted after official validation")
    if (
        attached_candidate is not candidate_result
        or attached_comparator is not comparator_result
        or attached_policy is not prediction_execution_policy
    ):
        raise FH1ScoreBridgeV02Error("sealed prediction attachment identity drifted")
    candidate_payload, candidate_raw = payload_memo._unchanged_without_callback(
        candidate_result,
        exact_type=ProbabilityResult,
        digest_slot="_result_sha256",
        name="candidate probability result",
    )
    comparator_payload, comparator_raw = payload_memo._unchanged_without_callback(
        comparator_result,
        exact_type=ProbabilityResult,
        digest_slot="_result_sha256",
        name="comparator probability result",
    )
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ScoreBridgeV02Error("sealed prediction bytes drifted after validation") from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw or payload != expected_payload:
        raise FH1ScoreBridgeV02Error("sealed prediction payload drifted after validation")
    if payload["prediction_execution_policy"] != prediction_execution_policy_binding:
        raise FH1ScoreBridgeV02Error("sealed prediction policy drifted after validation")
    for arm, attached_payload, attached_raw in (
        ("candidate", candidate_payload, candidate_raw),
        ("comparator", comparator_payload, comparator_raw),
    ):
        if payload[arm]["probability_result"] != attached_payload or payload[arm][
            "probability_result_sha256"
        ] != _sha256(attached_raw):
            raise FH1ScoreBridgeV02Error("sealed prediction arm drifted after validation")
    return payload


def issue_sealed_paired_prediction_record_v02(
    landmark_validation: LandmarkValidationInputV02,
    landmark_input: LandmarkRecordValidationInputV02,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    *,
    prediction_execution_policy: PredictionExecutionPolicyV02,
    repeat_id: str,
    forecast_origin_at: datetime,
    prediction_executed_at: datetime,
    caller_declared_sealed_at: datetime,
    execution_mode: PredictionExecutionModeV02,
    candidate_result: ProbabilityResult,
    comparator_result: ProbabilityResult,
    compute_environment_record_raw: bytes,
    location_to_graph_origin_mapping_record_raw: bytes,
) -> SealedPairedPredictionRecordV02:
    """Seal a caller declaration; this cannot prove chronology or no hindsight."""

    policy_binding, policy_payload, policy_sha256 = _prediction_execution_policy_binding(
        prediction_execution_policy
    )
    _validated_prediction_clocks(
        information_cutoff_at=forecast_origin_at,
        prediction_executed_at=prediction_executed_at,
        caller_declared_sealed_at=caller_declared_sealed_at,
        execution_mode=execution_mode,
        execution_policy_payload=policy_payload,
    )
    mapping_context = _validated_location_mapping_context(
        location_to_graph_origin_mapping_record_raw
    )
    compute_environment_context = _validated_compute_environment_context(
        compute_environment_record_raw
    )
    payload_memo = _PublicPayloadMemo()
    mapping_binding_cache: dict[tuple[int, int, int], tuple[object, ...]] = {}
    master = _validated_master(landmark_validation)
    matches = [item for item in master.records.values() if item.validation_input is landmark_input]
    if len(matches) != 1:
        raise FH1ScoreBridgeV02Error("prediction seal landmark is outside the exact master")
    design, roster, _, design_sha256, roster_sha256 = _validate_reused_design(
        landmark_validation=landmark_validation,
        master=master,
        score_design=score_design,
        repeat_roster=repeat_roster,
    )
    payload, _ = _expected_sealed_prediction_payload(
        master_item=matches[0],
        repeat_id=repeat_id,
        forecast_origin_at=forecast_origin_at,
        prediction_executed_at=prediction_executed_at,
        caller_declared_sealed_at=caller_declared_sealed_at,
        execution_mode=execution_mode,
        execution_policy_binding=policy_binding,
        execution_policy_payload=policy_payload,
        execution_policy_sha256=policy_sha256,
        graph=graph,
        origin=origin,
        registry=registry,
        parameters=parameters,
        candidate_result=candidate_result,
        comparator_result=comparator_result,
        compute_environment_record_raw=compute_environment_record_raw,
        compute_environment_context=compute_environment_context,
        location_mapping_record_raw=location_to_graph_origin_mapping_record_raw,
        mapping_context=mapping_context,
        payload_memo=payload_memo,
        mapping_binding_cache=mapping_binding_cache,
        design=design,
        design_sha256=design_sha256,
        roster_sha256=roster_sha256,
        repeat_ids=tuple(roster["repeat_ids"]),
    )
    record = _seal_paired_prediction_payload(
        payload,
        candidate_result=candidate_result,
        comparator_result=comparator_result,
        prediction_execution_policy=prediction_execution_policy,
        prediction_execution_policy_binding=policy_binding,
        payload_memo=payload_memo,
    )
    _sealed_prediction_state_sweep_without_callbacks(
        record,
        expected_payload=payload,
        candidate_result=candidate_result,
        comparator_result=comparator_result,
        prediction_execution_policy=prediction_execution_policy,
        prediction_execution_policy_binding=policy_binding,
        payload_memo=payload_memo,
    )
    return record


def issue_sealed_paired_prediction_records_v02(
    landmark_validation: LandmarkValidationInputV02,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    issuance_inputs: tuple[PairedPredictionIssuanceInputV02, ...],
    *,
    prediction_execution_policy: PredictionExecutionPolicyV02,
    compute_environment_record_raw: bytes,
    location_to_graph_origin_mapping_record_raw: bytes,
) -> tuple[SealedPairedPredictionRecordV02, ...]:
    """Batch-seal cells after one complete master/design replay in this call stack."""

    if type(issuance_inputs) is not tuple:
        raise TypeError("issuance_inputs must be an immutable tuple")
    if not issuance_inputs or len(issuance_inputs) > MAX_PREDICTION_CELLS:
        raise FH1ScoreBridgeV02Error("sealed-prediction issuance roster is empty or oversized")
    entrance_ledger = _BatchEntranceLedger()
    entrance_ledger.claim_tuple(
        issuance_inputs,
        maximum=MAX_PREDICTION_CELLS,
        name="sealed-prediction issuance roster",
    )
    input_snapshots = tuple(
        _capture_exact_input_identity(
            item,
            exact_type=PairedPredictionIssuanceInputV02,
            field_names=_ISSUANCE_INPUT_FIELDS,
        )
        for item in issuance_inputs
    )
    _capture_batch_master_entrance(entrance_ledger, landmark_validation)
    entrance_ledger.capture_artifact(
        score_design,
        exact_type=FH1ScoreDesign,
        digest_slot="_design_sha256",
        name="score design",
    )
    entrance_ledger.capture_artifact(
        repeat_roster,
        exact_type=FrozenAlgorithmicRepeatRoster,
        digest_slot="_roster_sha256",
        name="algorithmic repeat roster",
    )
    entrance_ledger.capture_artifact(
        prediction_execution_policy,
        exact_type=PredictionExecutionPolicyV02,
        digest_slot="_policy_sha256",
        name="prediction execution policy",
    )
    dependency_memo = _CallLocalDependencyMemo()
    dependency_snapshots_by_identity: dict[int, _CallLocalDependencySnapshot] = {}
    dependency_specs = (
        ("graph", MovementSpillbackGraph, "_graph_sha256", "issuance graph"),
        ("origin", SealedEventOrigin, "_origin_sha256", "issuance origin"),
        ("registry", EvidenceFamilyRegistry, "_registry_sha256", "issuance registry"),
        (
            "parameters",
            SpillbackEndpointParameters,
            "_parameters_sha256",
            "issuance parameters",
        ),
    )
    for input_snapshot in input_snapshots:
        fields = dict(input_snapshot.fields)
        entrance_ledger.capture(
            input_snapshot.value,
            exact_type=PairedPredictionIssuanceInputV02,
            field_names=_ISSUANCE_INPUT_FIELDS,
            name="paired prediction issuance input",
        )
        for field_name, exact_type, digest_slot, name in dependency_specs:
            artifact = fields[field_name]
            entrance_ledger.capture_artifact(
                artifact,
                exact_type=exact_type,
                digest_slot=digest_slot,
                name=name,
            )
            existing = dependency_snapshots_by_identity.get(id(artifact))
            if existing is not None:
                if existing.artifact is not artifact:
                    raise FH1ScoreBridgeV02Error("dependency snapshot identity collision")
                continue
            dependency_snapshots_by_identity[id(artifact)] = (
                dependency_memo.capture_before_official_validation(
                    artifact,
                    exact_type=exact_type,
                    digest_slot=digest_slot,
                    name=name,
                )
            )
        for arm_name in ("candidate_result", "comparator_result"):
            entrance_ledger.capture_artifact(
                fields[arm_name],
                exact_type=ProbabilityResult,
                digest_slot="_result_sha256",
                name=f"batch {arm_name} probability result",
            )
    entrance_ledger.sweep_all()
    compute_environment_context = _validated_compute_environment_context(
        compute_environment_record_raw
    )
    mapping_context = _validated_location_mapping_context(
        location_to_graph_origin_mapping_record_raw
    )
    entrance_ledger.sweep_all()
    master = _validated_master(landmark_validation)
    entrance_ledger.sweep_all()
    master_by_identity = {id(item.validation_input): item for item in master.records.values()}
    preflight_keys: list[tuple[str, str]] = []
    for input_snapshot in input_snapshots:
        _sweep_exact_input_identity(input_snapshot)
        fields = dict(input_snapshot.fields)
        validated = master_by_identity.get(id(fields["landmark_input"]))
        if validated is None or validated.validation_input is not fields["landmark_input"]:
            raise FH1ScoreBridgeV02Error("issuance landmark is outside the exact master")
        preflight_keys.append(
            (
                _identifier(validated.record["event_id"], name="master event id"),
                _identifier(fields["repeat_id"], name="repeat id"),
            )
        )
    if len(preflight_keys) != len(set(preflight_keys)):
        raise FH1ScoreBridgeV02Error("duplicate event-repeat key in sealed batch")
    entrance_ledger.sweep(score_design)
    entrance_ledger.sweep(repeat_roster)
    design, roster, _, design_sha256, roster_sha256 = _validate_reused_design(
        landmark_validation=landmark_validation,
        master=master,
        score_design=score_design,
        repeat_roster=repeat_roster,
    )
    entrance_ledger.sweep_all()
    repeat_ids = tuple(roster["repeat_ids"])
    entrance_ledger.sweep(prediction_execution_policy)
    policy_binding, policy_payload, policy_sha256 = _prediction_execution_policy_binding(
        prediction_execution_policy
    )
    entrance_ledger.sweep_all()
    payload_memo = _PublicPayloadMemo()
    for snapshot in dependency_snapshots_by_identity.values():
        dependency_memo.validate_public_and_remember(snapshot)
    entrance_ledger.sweep_all()
    preflight_receipts: list[str] = []
    for input_snapshot in input_snapshots:
        _sweep_exact_input_identity(input_snapshot)
        fields = dict(input_snapshot.fields)
        _validated_prediction_clocks(
            information_cutoff_at=fields["forecast_origin_at"],
            prediction_executed_at=fields["prediction_executed_at"],
            caller_declared_sealed_at=fields["caller_declared_sealed_at"],
            execution_mode=fields["execution_mode"],
            execution_policy_payload=policy_payload,
        )
        for arm_name, result in (
            ("candidate", fields["candidate_result"]),
            ("comparator", fields["comparator_result"]),
        ):
            entrance_ledger.sweep(result)
            result_payload, _ = payload_memo.get_or_reuse_validated_probability(
                result,
                name=f"batch {arm_name} probability result",
            )
            entrance_ledger.sweep(result)
            preflight_receipts.append(result_payload["receipt_sha256"])
    entrance_ledger.sweep_all()
    if len(preflight_receipts) != len(set(preflight_receipts)):
        raise FH1ScoreBridgeV02Error("result receipt is reused within sealed batch")
    mapping_binding_cache: dict[tuple[int, int, int], tuple[object, ...]] = {}
    sealed: list[SealedPairedPredictionRecordV02] = []
    sealed_payloads: list[dict[str, Any]] = []
    keys: list[tuple[str, str]] = []
    for input_snapshot in input_snapshots:
        _sweep_exact_input_identity(input_snapshot)
        fields = dict(input_snapshot.fields)
        validated = master_by_identity.get(id(fields["landmark_input"]))
        if validated is None or validated.validation_input is not fields["landmark_input"]:
            raise FH1ScoreBridgeV02Error("issuance landmark is outside the exact master")
        payload, _ = _expected_sealed_prediction_payload(
            master_item=validated,
            repeat_id=fields["repeat_id"],
            forecast_origin_at=fields["forecast_origin_at"],
            prediction_executed_at=fields["prediction_executed_at"],
            caller_declared_sealed_at=fields["caller_declared_sealed_at"],
            execution_mode=fields["execution_mode"],
            execution_policy_binding=policy_binding,
            execution_policy_payload=policy_payload,
            execution_policy_sha256=policy_sha256,
            graph=fields["graph"],
            origin=fields["origin"],
            registry=fields["registry"],
            parameters=fields["parameters"],
            candidate_result=fields["candidate_result"],
            comparator_result=fields["comparator_result"],
            compute_environment_record_raw=compute_environment_record_raw,
            compute_environment_context=compute_environment_context,
            location_mapping_record_raw=(location_to_graph_origin_mapping_record_raw),
            mapping_context=mapping_context,
            payload_memo=payload_memo,
            dependency_memo=dependency_memo,
            validated_probability_memo=payload_memo,
            mapping_binding_cache=mapping_binding_cache,
            design=design,
            design_sha256=design_sha256,
            roster_sha256=roster_sha256,
            repeat_ids=repeat_ids,
        )
        keys.append((payload["event_id"], payload["repeat_id"]))
        sealed_payloads.append(payload)
        sealed.append(
            _seal_paired_prediction_payload(
                payload,
                candidate_result=fields["candidate_result"],
                comparator_result=fields["comparator_result"],
                prediction_execution_policy=prediction_execution_policy,
                prediction_execution_policy_binding=policy_binding,
                payload_memo=payload_memo,
                validated_probability_memo=payload_memo,
            )
        )
    if len(keys) != len(set(keys)):
        raise FH1ScoreBridgeV02Error("duplicate event-repeat key after sealed replay")
    final_payloads: list[dict[str, Any]] = []
    for record, payload, input_snapshot in zip(
        sealed,
        sealed_payloads,
        input_snapshots,
        strict=True,
    ):
        _sweep_exact_input_identity(input_snapshot)
        fields = dict(input_snapshot.fields)
        final_payloads.append(
            _sealed_prediction_state_sweep_without_callbacks(
                record,
                expected_payload=payload,
                candidate_result=fields["candidate_result"],
                comparator_result=fields["comparator_result"],
                prediction_execution_policy=prediction_execution_policy,
                prediction_execution_policy_binding=policy_binding,
                payload_memo=payload_memo,
            )
        )
    final_keys = [(payload["event_id"], payload["repeat_id"]) for payload in final_payloads]
    final_receipts = [
        payload[arm]["probability_result"]["receipt_sha256"]
        for payload in final_payloads
        for arm in ("candidate", "comparator")
    ]
    if final_keys != keys or len(final_keys) != len(set(final_keys)):
        raise FH1ScoreBridgeV02Error("final sealed event-repeat roster drifted")
    if len(final_receipts) != len(set(final_receipts)):
        raise FH1ScoreBridgeV02Error("final sealed result receipt is reused")
    dependency_memo.sweep_all()
    entrance_ledger.sweep_all()
    return tuple(sealed)


def validate_sealed_paired_prediction_record_v02(
    record: SealedPairedPredictionRecordV02,
    *,
    landmark_validation: LandmarkValidationInputV02,
    landmark_input: LandmarkRecordValidationInputV02,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    prediction_execution_policy: PredictionExecutionPolicyV02,
    repeat_id: str,
    forecast_origin_at: datetime,
    prediction_executed_at: datetime,
    caller_declared_sealed_at: datetime,
    execution_mode: PredictionExecutionModeV02,
    candidate_result: ProbabilityResult,
    comparator_result: ProbabilityResult,
    compute_environment_record_raw: bytes,
    location_to_graph_origin_mapping_record_raw: bytes,
) -> bool:
    observed = _validated_sealed_paired_prediction_record_v02(record)
    regenerated = issue_sealed_paired_prediction_record_v02(
        landmark_validation,
        landmark_input,
        graph,
        origin,
        registry,
        parameters,
        score_design,
        repeat_roster,
        prediction_execution_policy=prediction_execution_policy,
        repeat_id=repeat_id,
        forecast_origin_at=forecast_origin_at,
        prediction_executed_at=prediction_executed_at,
        caller_declared_sealed_at=caller_declared_sealed_at,
        execution_mode=execution_mode,
        candidate_result=candidate_result,
        comparator_result=comparator_result,
        compute_environment_record_raw=compute_environment_record_raw,
        location_to_graph_origin_mapping_record_raw=(location_to_graph_origin_mapping_record_raw),
    )
    if observed != _validated_sealed_paired_prediction_record_v02(regenerated):
        raise FH1ScoreBridgeV02Error("sealed paired prediction differs from replay")
    return True


def _manifest_counts(
    landmark_rows: list[dict[str, Any]],
    endpoint_rows: list[dict[str, Any]],
    prediction_rows: list[dict[str, Any]],
    *,
    repeat_count: int,
) -> dict[str, Any]:
    endpoint_states = Counter(row["endpoint_state"] for row in endpoint_rows)
    candidate_states = Counter(row["candidate"]["status"] for row in prediction_rows)
    comparator_states = Counter(row["comparator"]["status"] for row in prediction_rows)
    dispositions = Counter(row["disposition"] for row in landmark_rows)
    return {
        "admitted_event_count": sum(row["admitted"] is True for row in landmark_rows),
        "admitted_parent_event_cluster_count": len(
            {row["parent_event_cluster_id"] for row in landmark_rows if row["admitted"]}
        ),
        "candidate_result_status_counts": {
            state.value: candidate_states[state.value] for state in ProbabilityResultStatus
        },
        "comparator_result_status_counts": {
            state.value: comparator_states[state.value] for state in ProbabilityResultStatus
        },
        "endpoint_record_count": len(endpoint_rows),
        "endpoint_state_counts": {
            state.value: endpoint_states[state.value] for state in EndpointState
        },
        "landmark_disposition_counts": {
            state.value: dispositions[state.value] for state in LandmarkDispositionV02
        },
        "prediction_cell_count": len(prediction_rows),
        "repeat_count": repeat_count,
        "screened_event_count": len(landmark_rows),
    }


class FH1ScoreBridgeManifestV02(_FactoryArtifact):
    """Complete auditable v0.2 risk-set, endpoint, and prediction roster."""

    __slots__ = (
        "_canonical_bytes",
        "_compute_environment_record_raw",
        "_endpoint_inputs",
        "_landmark_validation",
        "_location_mapping_record_raw",
        "_manifest_sha256",
        "_prediction_execution_policy",
        "_prediction_inputs",
        "_provenance",
        "_repeat_roster",
        "_score_design",
    )

    @property
    def manifest_sha256(self) -> str:
        _validated_score_bridge_manifest_v02(self)
        return self._manifest_sha256

    @property
    def counts(self) -> dict[str, Any]:
        payload = _validated_score_bridge_manifest_v02(self)
        return json.loads(json.dumps(payload["counts"]))

    @property
    def endpoint_rows(self) -> tuple[dict[str, Any], ...]:
        payload = _validated_score_bridge_manifest_v02(self)
        return tuple(json.loads(json.dumps(row)) for row in payload["endpoint_rows"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_score_bridge_manifest_v02(self)
        return MappingProxyType(dict(_AUTHORITY))

    def canonical_json_bytes(self) -> bytes:
        _validated_score_bridge_manifest_v02(self)
        return bytes(self._canonical_bytes)


_MANIFEST_KEYS: Final = {
    "authority",
    "compute_environment",
    "counts",
    "endpoint_rows",
    "inference",
    "landmark_rows",
    "lineage",
    "location_mapping",
    "prediction_execution_policy",
    "prediction_rows",
    "purpose",
    "reason_codes",
    "schema_version",
    "status",
}


def _validated_score_bridge_manifest_v02(
    manifest: FH1ScoreBridgeManifestV02,
    *,
    replay_dependencies: bool = True,
    mapping_context: _ValidatedLocationMappingContext | None = None,
) -> dict[str, Any]:
    payload = _strict_payload(
        manifest,
        exact_type=FH1ScoreBridgeManifestV02,
        provenance=_MANIFEST_PROVENANCE,
        digest_slot="_manifest_sha256",
        name="F-H1 v0.2 score-bridge manifest",
    )
    _exact_keys(payload, set(_MANIFEST_KEYS), name="F-H1 v0.2 score-bridge manifest")
    if payload["schema_version"] != SCORE_BRIDGE_MANIFEST_V02_SCHEMA_VERSION:
        raise FH1ScoreBridgeV02Error("unsupported v0.2 score-bridge manifest schema")
    if payload["status"] != ARTIFACT_STATUS or payload["purpose"] != ARTIFACT_PURPOSE:
        raise FH1ScoreBridgeV02Error("v0.2 score-bridge status or purpose drifted")
    _checked_authority(payload["authority"])
    _checked_reasons(payload["reason_codes"])
    compute_binding, compute_raw = _checked_compute_environment_binding(
        payload["compute_environment"]
    )
    mapping_binding, mapping_raw = _checked_location_mapping_binding(
        payload["location_mapping"],
        mapping_context=mapping_context,
    )
    execution_policy_binding, execution_policy_payload, execution_policy_sha256 = (
        _checked_prediction_execution_policy_binding(payload["prediction_execution_policy"])
    )
    lineage = _exact_keys(
        payload["lineage"],
        {
            "compute_environment_record_sha256",
            "landmark_manifest_v02_sha256",
            "location_mapping_bundle_sha256",
            "location_mapping_registry_sha256",
            "origin_bridge_sha256",
            "policy_sha256",
            "prediction_execution_policy_sha256",
            "repeat_roster_sha256",
            "score_design_sha256",
            "screened_event_manifest_sha256",
        },
        name="score-bridge lineage",
    )
    for field, digest in lineage.items():
        _digest(digest, name=field)
    if (
        lineage["compute_environment_record_sha256"] != compute_binding["record_sha256"]
        or lineage["location_mapping_bundle_sha256"] != mapping_binding["record_sha256"]
        or lineage["location_mapping_registry_sha256"] != mapping_binding["registry_sha256"]
        or lineage["prediction_execution_policy_sha256"] != execution_policy_sha256
    ):
        raise FH1ScoreBridgeV02Error("environment or location-mapping lineage drifted")
    landmark_rows = payload["landmark_rows"]
    endpoint_rows = payload["endpoint_rows"]
    prediction_rows = payload["prediction_rows"]
    if (
        type(landmark_rows) is not list
        or not landmark_rows
        or len(landmark_rows) > MAX_LANDMARK_EVENTS
    ):
        raise FH1ScoreBridgeV02Error("landmark rows must be non-empty and bounded")
    if type(endpoint_rows) is not list or len(endpoint_rows) > MAX_LANDMARK_EVENTS:
        raise FH1ScoreBridgeV02Error("endpoint rows must be a bounded array")
    if type(prediction_rows) is not list or len(prediction_rows) > MAX_PREDICTION_CELLS:
        raise FH1ScoreBridgeV02Error("prediction rows must be a bounded array")
    if landmark_rows != sorted(landmark_rows, key=lambda row: row["event_id"]):
        raise FH1ScoreBridgeV02Error("landmark rows are not canonical")
    if endpoint_rows != sorted(endpoint_rows, key=lambda row: row["event_id"]):
        raise FH1ScoreBridgeV02Error("endpoint rows are not canonical")
    if prediction_rows != sorted(
        prediction_rows, key=lambda row: (row["event_id"], row["repeat_id"])
    ):
        raise FH1ScoreBridgeV02Error("prediction rows are not canonical")
    admitted_ids = {row["event_id"] for row in landmark_rows if row["admitted"] is True}
    if len({row["event_id"] for row in landmark_rows}) != len(landmark_rows):
        raise FH1ScoreBridgeV02Error("duplicate landmark event")
    endpoint_ids = [row["event_id"] for row in endpoint_rows]
    if set(endpoint_ids) != admitted_ids or len(endpoint_ids) != len(set(endpoint_ids)):
        raise FH1ScoreBridgeV02Error("endpoint rows do not exactly cover admitted events")
    mapping_receipt_ids = [row["event_id"] for row in mapping_binding["record"]["mapping_receipts"]]
    if mapping_receipt_ids != sorted(admitted_ids):
        raise FH1ScoreBridgeV02Error("location-mapping receipts must exactly cover admitted events")
    for row in endpoint_rows:
        if (
            row["compute_environment_record_sha256"] != compute_binding["record_sha256"]
            or row["location_mapping_bundle_sha256"] != mapping_binding["record_sha256"]
            or row["location_mapping_registry_sha256"] != mapping_binding["registry_sha256"]
        ):
            raise FH1ScoreBridgeV02Error("endpoint location-mapping lineage drifted")
    repeat_ids = sorted({row["repeat_id"] for row in prediction_rows})
    prediction_keys = [(row["event_id"], row["repeat_id"]) for row in prediction_rows]
    expected_prediction_keys = sorted(
        (event_id, repeat_id) for event_id in admitted_ids for repeat_id in repeat_ids
    )
    if prediction_keys != expected_prediction_keys:
        raise FH1ScoreBridgeV02Error(
            "prediction rows do not exactly cover admitted-event by repeat roster"
        )
    recorded_repeat_count = _exact_int(
        payload["counts"].get("repeat_count") if type(payload["counts"]) is dict else None,
        name="repeat count",
        minimum=1,
    )
    if admitted_ids and len(repeat_ids) != recorded_repeat_count:
        raise FH1ScoreBridgeV02Error("prediction repeat roster count drifted")
    for row in prediction_rows:
        if (
            row["compute_environment_record_sha256"] != compute_binding["record_sha256"]
            or row["location_mapping_bundle_sha256"] != mapping_binding["record_sha256"]
            or row["location_mapping_registry_sha256"] != mapping_binding["registry_sha256"]
            or row["prediction_execution_policy_sha256"] != execution_policy_sha256
            or row["execution_mode"] != execution_policy_payload["execution_mode"]
        ):
            raise FH1ScoreBridgeV02Error(
                "prediction environment or location-mapping lineage drifted"
            )
    expected_counts = _manifest_counts(
        landmark_rows,
        endpoint_rows,
        prediction_rows,
        repeat_count=recorded_repeat_count,
    )
    if payload["counts"] != expected_counts:
        raise FH1ScoreBridgeV02Error("v0.2 score-bridge counts drifted")
    if payload["inference"] != {
        "confidence_interval": None,
        "hypothesis_test": None,
        "standard_error": None,
        "status": "NOT_IMPLEMENTED_NOT_AUTHORIZED",
    }:
        raise FH1ScoreBridgeV02Error("audit manifest cannot carry statistical inference")
    if replay_dependencies:
        landmark_validation = getattr(manifest, "_landmark_validation", None)
        score_design = getattr(manifest, "_score_design", None)
        repeat_roster = getattr(manifest, "_repeat_roster", None)
        endpoint_inputs = getattr(manifest, "_endpoint_inputs", None)
        prediction_inputs = getattr(manifest, "_prediction_inputs", None)
        attached_execution_policy = getattr(manifest, "_prediction_execution_policy", None)
        attached_compute_raw = getattr(manifest, "_compute_environment_record_raw", None)
        attached_mapping_raw = getattr(manifest, "_location_mapping_record_raw", None)
        if type(landmark_validation) is not LandmarkValidationInputV02:
            raise FH1ScoreBridgeV02Error("manifest lacks its factory-bound landmark master")
        if type(endpoint_inputs) is not tuple or type(prediction_inputs) is not tuple:
            raise FH1ScoreBridgeV02Error("manifest lacks its factory-bound evidence rosters")
        if attached_compute_raw != compute_raw or attached_mapping_raw != mapping_raw:
            raise FH1ScoreBridgeV02Error(
                "manifest raw environment or location-mapping attachment drifted"
            )
        attached_policy_binding, _, _ = _prediction_execution_policy_binding(
            attached_execution_policy
        )
        if attached_policy_binding != execution_policy_binding:
            raise FH1ScoreBridgeV02Error("manifest prediction-execution policy attachment drifted")
        regenerated = build_score_bridge_manifest_v02(
            landmark_validation,
            score_design,
            repeat_roster,
            endpoint_inputs,
            prediction_inputs,
            prediction_execution_policy=attached_execution_policy,
            compute_environment_record_raw=attached_compute_raw,
            location_to_graph_origin_mapping_record_raw=attached_mapping_raw,
        )
        if manifest._canonical_bytes != regenerated._canonical_bytes:
            raise FH1ScoreBridgeV02Error(
                "score-bridge manifest differs from factory-bound dependency replay"
            )
        if manifest._manifest_sha256 != regenerated._manifest_sha256:
            raise FH1ScoreBridgeV02Error("score-bridge manifest digest differs from replay")
    return payload


def build_score_bridge_manifest_v02(
    landmark_validation: LandmarkValidationInputV02,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInputV02, ...],
    prediction_inputs: tuple[PairedPredictionValidationInputV02, ...],
    *,
    prediction_execution_policy: PredictionExecutionPolicyV02,
    compute_environment_record_raw: bytes,
    location_to_graph_origin_mapping_record_raw: bytes,
) -> FH1ScoreBridgeManifestV02:
    """Build complete v0.2 accounting without coercing or deleting ``UNKNOWN``."""

    if type(endpoint_inputs) is not tuple or type(prediction_inputs) is not tuple:
        raise TypeError("endpoint and prediction inputs must be immutable tuples")
    if len(endpoint_inputs) > MAX_LANDMARK_EVENTS or len(prediction_inputs) > MAX_PREDICTION_CELLS:
        raise FH1ScoreBridgeV02Error("endpoint or prediction roster exceeds the cap")
    if any(type(value) is not EndpointValidationInputV02 for value in endpoint_inputs):
        raise TypeError("endpoint inputs must contain exact v0.2 endpoint inputs")
    if any(type(value) is not PairedPredictionValidationInputV02 for value in prediction_inputs):
        raise TypeError("prediction inputs must contain exact paired prediction inputs")
    prediction_input_snapshots = tuple(
        _capture_exact_input_identity(
            value,
            exact_type=PairedPredictionValidationInputV02,
            field_names=_PREDICTION_VALIDATION_INPUT_FIELDS,
        )
        for value in prediction_inputs
    )
    endpoint_input_snapshots = tuple(
        _capture_exact_input_identity(
            value,
            exact_type=EndpointValidationInputV02,
            field_names=_ENDPOINT_VALIDATION_INPUT_FIELDS,
        )
        for value in endpoint_inputs
    )
    execution_policy_binding, execution_policy_payload, execution_policy_sha256 = (
        _prediction_execution_policy_binding(prediction_execution_policy)
    )
    master = _validated_master(landmark_validation)
    compute_environment_context = _validated_compute_environment_context(
        compute_environment_record_raw
    )
    compute_binding = compute_environment_context.binding
    mapping_context = _validated_location_mapping_context(
        location_to_graph_origin_mapping_record_raw
    )
    mapping_binding = _location_mapping_binding(
        location_to_graph_origin_mapping_record_raw,
        mapping_context=mapping_context,
    )
    payload_memo = _PublicPayloadMemo()
    dependency_memo = _CallLocalDependencyMemo()
    mapping_binding_cache: dict[tuple[int, int, int], tuple[object, ...]] = {}
    design, roster, city_by_cluster, design_sha256, roster_sha256 = _validate_reused_design(
        landmark_validation=landmark_validation,
        master=master,
        score_design=score_design,
        repeat_roster=repeat_roster,
    )
    landmark_rows = sorted(
        (_landmark_row(validated) for validated in master.records.values()),
        key=lambda row: row["event_id"],
    )
    master_by_input_identity = {id(item.validation_input): item for item in master.records.values()}
    endpoint_rows: list[dict[str, Any]] = []
    for value, input_snapshot in zip(endpoint_inputs, endpoint_input_snapshots, strict=True):
        _sweep_exact_input_identity(input_snapshot)
        input_fields = dict(input_snapshot.fields)
        if (
            input_fields["location_to_graph_origin_mapping_record_raw"]
            != location_to_graph_origin_mapping_record_raw
        ):
            raise FH1ScoreBridgeV02Error(
                "all endpoints must bind the artifact's single location-mapping bundle"
            )
        master_item = master_by_input_identity.get(id(input_fields["landmark_input"]))
        if (
            master_item is None
            or master_item.validation_input is not input_fields["landmark_input"]
        ):
            raise FH1ScoreBridgeV02Error("endpoint event is outside the landmark master")
        cluster_id = master_item.record["parent_event_cluster_id"]
        city_id = city_by_cluster.get(cluster_id)
        if city_id is None:
            raise FH1ScoreBridgeV02Error("endpoint parent cluster has no exact city mapping")
        endpoint_rows.append(
            _endpoint_row(
                value,
                input_fields=input_fields,
                master_item=master_item,
                city_id=city_id,
                compute_environment_record_raw=compute_environment_record_raw,
                compute_environment_context=compute_environment_context,
                mapping_context=mapping_context,
                payload_memo=payload_memo,
                dependency_memo=dependency_memo,
                mapping_binding_cache=mapping_binding_cache,
            )
        )
    endpoint_rows.sort(key=lambda row: row["event_id"])
    prediction_rows: list[dict[str, Any]] = []
    prediction_sealed_payloads: list[dict[str, Any]] = []
    prediction_sealed_attachments: list[
        tuple[ProbabilityResult, ProbabilityResult, PredictionExecutionPolicyV02]
    ] = []
    repeat_ids = tuple(roster["repeat_ids"])
    for value, input_snapshot in zip(
        prediction_inputs,
        prediction_input_snapshots,
        strict=True,
    ):
        _sweep_exact_input_identity(input_snapshot)
        input_fields = dict(input_snapshot.fields)
        master_item = master_by_input_identity.get(id(input_fields["landmark_input"]))
        if (
            master_item is None
            or master_item.validation_input is not input_fields["landmark_input"]
        ):
            raise FH1ScoreBridgeV02Error("prediction event is outside the landmark master")
        cluster_id = master_item.record["parent_event_cluster_id"]
        city_id = city_by_cluster.get(cluster_id)
        if city_id is None:
            raise FH1ScoreBridgeV02Error("prediction parent cluster has no exact city mapping")
        (
            prediction_row,
            sealed_payload,
            attached_candidate,
            attached_comparator,
            attached_policy,
        ) = _prediction_row(
            value,
            input_fields=input_fields,
            master_item=master_item,
            city_id=city_id,
            repeat_ids=repeat_ids,
            location_mapping_record_raw=(location_to_graph_origin_mapping_record_raw),
            compute_environment_record_raw=compute_environment_record_raw,
            compute_environment_context=compute_environment_context,
            execution_policy_binding=execution_policy_binding,
            execution_policy_payload=execution_policy_payload,
            execution_policy_sha256=execution_policy_sha256,
            design=design,
            design_sha256=design_sha256,
            roster_sha256=roster_sha256,
            mapping_context=mapping_context,
            payload_memo=payload_memo,
            dependency_memo=dependency_memo,
            mapping_binding_cache=mapping_binding_cache,
        )
        prediction_rows.append(prediction_row)
        prediction_sealed_payloads.append(sealed_payload)
        prediction_sealed_attachments.append(
            (attached_candidate, attached_comparator, attached_policy)
        )
    prediction_rows.sort(key=lambda row: (row["event_id"], row["repeat_id"]))

    admitted_ids = {row["event_id"] for row in landmark_rows if row["admitted"] is True}
    mapping_receipt_ids = [row["event_id"] for row in mapping_binding["record"]["mapping_receipts"]]
    if mapping_receipt_ids != sorted(admitted_ids):
        raise FH1ScoreBridgeV02Error(
            "location-mapping receipt roster must exactly cover admitted events"
        )
    endpoint_ids = [row["event_id"] for row in endpoint_rows]
    if set(endpoint_ids) != admitted_ids or len(endpoint_ids) != len(set(endpoint_ids)):
        raise FH1ScoreBridgeV02Error("endpoint inputs must exactly cover admitted events")
    prediction_keys = [(row["event_id"], row["repeat_id"]) for row in prediction_rows]
    expected_keys = sorted(
        (event_id, repeat_id) for event_id in admitted_ids for repeat_id in repeat_ids
    )
    if prediction_keys != expected_keys:
        raise FH1ScoreBridgeV02Error(
            "prediction inputs must exactly cover admitted-event by repeat roster"
        )
    receipts = [
        result["receipt_sha256"]
        for row in prediction_rows
        for result in (row["candidate"], row["comparator"])
    ]
    if len(receipts) != len(set(receipts)):
        raise FH1ScoreBridgeV02Error("one result receipt cannot be reused across prediction cells")
    endpoint_by_event = {row["event_id"]: row for row in endpoint_rows}
    for row in prediction_rows:
        endpoint = endpoint_by_event[row["event_id"]]
        for field in (
            "city_id",
            "compute_environment_record_sha256",
            "frozen_location_reference_id",
            "graph_sha256",
            "information_regime_sha256",
            "issue_at",
            "landmark_record_sha256",
            "location_mapping_bundle_sha256",
            "location_mapping_receipt_sha256",
            "location_mapping_registry_row_sha256",
            "location_mapping_registry_sha256",
            "origin_bridge_sha256",
            "origin_row_sha256",
            "origin_sha256",
            "parameters_sha256",
            "parent_event_cluster_id",
            "policy_sha256",
            "registry_sha256",
            "screening_eligibility_assessment_sha256",
            "snapshot_selection_receipt_sha256",
            "snapshot_sha256",
        ):
            if row[field] != endpoint[field]:
                raise FH1ScoreBridgeV02Error(
                    "prediction and endpoint information-regime lineage differ"
                )
    lineage = {
        "compute_environment_record_sha256": compute_binding["record_sha256"],
        "landmark_manifest_v02_sha256": master.manifest_sha256,
        "location_mapping_bundle_sha256": mapping_binding["record_sha256"],
        "location_mapping_registry_sha256": mapping_binding["registry_sha256"],
        "origin_bridge_sha256": next(iter(master.records.values())).record["origin_bridge_sha256"],
        "policy_sha256": design["landmark_policy_sha256"],
        "prediction_execution_policy_sha256": execution_policy_sha256,
        "repeat_roster_sha256": roster_sha256,
        "score_design_sha256": design_sha256,
        "screened_event_manifest_sha256": design["screened_event_manifest_sha256"],
    }
    payload = {
        "authority": dict(_AUTHORITY),
        "compute_environment": compute_binding,
        "counts": _manifest_counts(
            landmark_rows,
            endpoint_rows,
            prediction_rows,
            repeat_count=len(repeat_ids),
        ),
        "endpoint_rows": endpoint_rows,
        "inference": {
            "confidence_interval": None,
            "hypothesis_test": None,
            "standard_error": None,
            "status": "NOT_IMPLEMENTED_NOT_AUTHORIZED",
        },
        "landmark_rows": landmark_rows,
        "lineage": lineage,
        "location_mapping": mapping_binding,
        "prediction_execution_policy": execution_policy_binding,
        "prediction_rows": prediction_rows,
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_PERSISTENT_REASONS),
        "schema_version": SCORE_BRIDGE_MANIFEST_V02_SCHEMA_VERSION,
        "status": ARTIFACT_STATUS,
    }
    raw = _canonical_bytes(payload)
    if len(raw) > MAX_CANONICAL_BYTES:
        raise FH1ScoreBridgeV02Error("score-bridge manifest exceeds canonical-byte cap")
    manifest = object.__new__(FH1ScoreBridgeManifestV02)
    object.__setattr__(manifest, "_canonical_bytes", raw)
    object.__setattr__(
        manifest,
        "_compute_environment_record_raw",
        compute_environment_record_raw,
    )
    object.__setattr__(manifest, "_endpoint_inputs", endpoint_inputs)
    object.__setattr__(manifest, "_landmark_validation", landmark_validation)
    object.__setattr__(
        manifest,
        "_location_mapping_record_raw",
        location_to_graph_origin_mapping_record_raw,
    )
    object.__setattr__(manifest, "_manifest_sha256", _sha256(raw))
    object.__setattr__(manifest, "_prediction_execution_policy", prediction_execution_policy)
    object.__setattr__(manifest, "_prediction_inputs", prediction_inputs)
    object.__setattr__(manifest, "_provenance", _MANIFEST_PROVENANCE)
    object.__setattr__(manifest, "_repeat_roster", repeat_roster)
    object.__setattr__(manifest, "_score_design", score_design)
    _validated_score_bridge_manifest_v02(
        manifest,
        replay_dependencies=False,
        mapping_context=mapping_context,
    )
    for input_snapshot in endpoint_input_snapshots:
        _sweep_exact_input_identity(input_snapshot)
    dependency_memo.sweep_all()
    for expected_payload, attachments, input_snapshot in zip(
        prediction_sealed_payloads,
        prediction_sealed_attachments,
        prediction_input_snapshots,
        strict=True,
    ):
        _sweep_exact_input_identity(input_snapshot)
        input_fields = dict(input_snapshot.fields)
        input_candidate = input_fields["candidate_result"]
        input_comparator = input_fields["comparator_result"]
        payload_memo._unchanged_without_callback(
            input_candidate,
            exact_type=ProbabilityResult,
            digest_slot="_result_sha256",
            name="prediction-input candidate probability result",
        )
        payload_memo._unchanged_without_callback(
            input_comparator,
            exact_type=ProbabilityResult,
            digest_slot="_result_sha256",
            name="prediction-input comparator probability result",
        )
        _sealed_prediction_state_sweep_without_callbacks(
            input_fields["sealed_record"],
            expected_payload=expected_payload,
            candidate_result=attachments[0],
                comparator_result=attachments[1],
                prediction_execution_policy=attachments[2],
                prediction_execution_policy_binding=execution_policy_binding,
                payload_memo=payload_memo,
        )
    final_policy_binding, _, final_policy_sha256 = _prediction_execution_policy_binding(
        prediction_execution_policy
    )
    if (
        final_policy_binding != execution_policy_binding
        or final_policy_sha256 != execution_policy_sha256
    ):
        raise FH1ScoreBridgeV02Error(
            "manifest prediction-execution policy drifted within factory call"
        )
    dependency_memo.sweep_all()
    return manifest


def validate_score_bridge_manifest_v02(
    manifest: FH1ScoreBridgeManifestV02,
    *,
    landmark_validation: LandmarkValidationInputV02,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInputV02, ...],
    prediction_inputs: tuple[PairedPredictionValidationInputV02, ...],
    prediction_execution_policy: PredictionExecutionPolicyV02,
    compute_environment_record_raw: bytes,
    location_to_graph_origin_mapping_record_raw: bytes,
) -> bool:
    _validated_score_bridge_manifest_v02(manifest, replay_dependencies=False)
    regenerated = build_score_bridge_manifest_v02(
        landmark_validation,
        score_design,
        repeat_roster,
        endpoint_inputs,
        prediction_inputs,
        prediction_execution_policy=prediction_execution_policy,
        compute_environment_record_raw=compute_environment_record_raw,
        location_to_graph_origin_mapping_record_raw=(location_to_graph_origin_mapping_record_raw),
    )
    if manifest._canonical_bytes != regenerated._canonical_bytes:
        raise FH1ScoreBridgeV02Error("score-bridge manifest differs from deterministic replay")
    if manifest._manifest_sha256 != regenerated._manifest_sha256:
        raise FH1ScoreBridgeV02Error("score-bridge manifest digest differs from replay")
    return True


def _loss(result: dict[str, Any], outcome: float) -> tuple[float, bool]:
    status = ProbabilityResultStatus(result["status"])
    if status is ProbabilityResultStatus.FAILED:
        return 1.0, True
    probability = _checked_hex(
        result["probability_binary64_hex"], name="retained probability result"
    )
    return (probability - outcome) ** 2, False


class FH1ParentClusterBrierEvidenceV02(_FactoryArtifact):
    """Exactly one failure-penalized binary Brier row per parent event cluster."""

    __slots__ = (
        "_brier_sha256",
        "_canonical_bytes",
        "_compute_environment_record_raw",
        "_endpoint_inputs",
        "_landmark_validation",
        "_location_mapping_record_raw",
        "_manifest",
        "_prediction_execution_policy",
        "_prediction_inputs",
        "_provenance",
        "_repeat_roster",
        "_score_design",
    )

    @property
    def evidence_sha256(self) -> str:
        _, digest = _validated_parent_cluster_brier_snapshot_v02(self)
        return digest

    @property
    def cluster_rows(self) -> tuple[dict[str, Any], ...]:
        payload = _validated_parent_cluster_brier_v02(self)
        return tuple(json.loads(json.dumps(row)) for row in payload["cluster_rows"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_parent_cluster_brier_v02(self)
        return MappingProxyType(dict(_AUTHORITY))

    def validated_canonical_snapshot(self) -> tuple[bytes, str]:
        """Return canonical bytes and digest after one complete dependency replay."""

        return _validated_parent_cluster_brier_snapshot_v02(self)

    def canonical_json_bytes(self) -> bytes:
        raw, _ = _validated_parent_cluster_brier_snapshot_v02(self)
        return raw


_BRIER_KEYS: Final = {
    "aggregation",
    "authority",
    "cluster_rows",
    "compute_environment",
    "counts",
    "inference",
    "lineage",
    "location_mapping",
    "prediction_execution_policy",
    "purpose",
    "reason_codes",
    "schema_version",
    "status",
}


def _validated_parent_cluster_brier_v02(
    artifact: FH1ParentClusterBrierEvidenceV02, *, replay_dependencies: bool = True
) -> dict[str, Any]:
    payload = _strict_payload(
        artifact,
        exact_type=FH1ParentClusterBrierEvidenceV02,
        provenance=_BRIER_PROVENANCE,
        digest_slot="_brier_sha256",
        name="F-H1 v0.2 parent-cluster Brier evidence",
    )
    _exact_keys(payload, set(_BRIER_KEYS), name="parent-cluster Brier evidence")
    if payload["schema_version"] != PARENT_CLUSTER_BRIER_V02_SCHEMA_VERSION:
        raise FH1ScoreBridgeV02Error("unsupported parent-cluster Brier schema")
    if payload["status"] != ARTIFACT_STATUS or payload["purpose"] != ARTIFACT_PURPOSE:
        raise FH1ScoreBridgeV02Error("parent-cluster Brier status or purpose drifted")
    _checked_authority(payload["authority"])
    _checked_reasons(payload["reason_codes"])
    compute_binding, compute_raw = _checked_compute_environment_binding(
        payload["compute_environment"]
    )
    mapping_binding, mapping_raw = _checked_location_mapping_binding(payload["location_mapping"])
    execution_policy_binding, _, execution_policy_sha256 = (
        _checked_prediction_execution_policy_binding(payload["prediction_execution_policy"])
    )
    if payload["aggregation"] != {
        "candidate_minus_comparator_direction_of_benefit": "NEGATIVE",
        "event_weighting_within_parent_cluster": "EQUAL",
        "failed_prediction_brier_loss": "ONE",
        "parent_event_cluster_is_scientific_unit": True,
        "repeat_count_source": "FROZEN_ALGORITHMIC_REPEAT_ROSTER",
        "repeats_are_scientific_sample_size": False,
        "repeat_weighting_within_event": "EQUAL",
    }:
        raise FH1ScoreBridgeV02Error("parent-cluster aggregation contract drifted")
    lineage = _exact_keys(
        payload["lineage"],
        {
            "compute_environment_record_sha256",
            "landmark_manifest_v02_sha256",
            "location_mapping_bundle_sha256",
            "location_mapping_registry_sha256",
            "origin_bridge_sha256",
            "prediction_execution_policy_sha256",
            "repeat_roster_sha256",
            "score_bridge_manifest_v02_sha256",
            "score_design_sha256",
            "screened_event_manifest_sha256",
        },
        name="parent-cluster Brier lineage",
    )
    for field, digest in lineage.items():
        _digest(digest, name=field)
    if (
        lineage["compute_environment_record_sha256"] != compute_binding["record_sha256"]
        or lineage["location_mapping_bundle_sha256"] != mapping_binding["record_sha256"]
        or lineage["location_mapping_registry_sha256"] != mapping_binding["registry_sha256"]
        or lineage["prediction_execution_policy_sha256"] != execution_policy_sha256
    ):
        raise FH1ScoreBridgeV02Error("Brier environment or mapping lineage drifted")
    rows = payload["cluster_rows"]
    if type(rows) is not list or not rows or len(rows) > MAX_LANDMARK_EVENTS:
        raise FH1ScoreBridgeV02Error("cluster Brier rows must be non-empty and bounded")
    if rows != sorted(rows, key=lambda row: row["parent_event_cluster_id"]):
        raise FH1ScoreBridgeV02Error("cluster Brier rows are not canonical")
    if len({row["parent_event_cluster_id"] for row in rows}) != len(rows):
        raise FH1ScoreBridgeV02Error("cluster Brier output must have exactly one row per cluster")
    repeat_count = _exact_int(
        payload["counts"].get("repeat_count") if type(payload["counts"]) is dict else None,
        name="Brier repeat count",
        minimum=1,
    )
    for row in rows:
        _identifier(row["parent_event_cluster_id"], name="parent cluster id")
        _identifier(row["city_id"], name="cluster city id")
        event_count = _exact_int(
            row["event_count"], name="cluster event count", minimum=1, maximum=MAX_LANDMARK_EVENTS
        )
        if type(row["event_ids"]) is not list or len(row["event_ids"]) != event_count:
            raise FH1ScoreBridgeV02Error("cluster event-id roster does not match event count")
        event_ids = [_identifier(value, name="cluster event id") for value in row["event_ids"]]
        if event_ids != sorted(set(event_ids)):
            raise FH1ScoreBridgeV02Error("cluster event ids must be canonical and unique")
        candidate = _checked_hex(row["candidate_brier_binary64_hex"], name="candidate Brier")
        comparator = _checked_hex(row["comparator_brier_binary64_hex"], name="comparator Brier")
        difference = _checked_hex(
            row["candidate_minus_comparator_brier_binary64_hex"],
            name="Brier difference",
            difference=True,
        )
        if row["candidate_minus_comparator_brier_binary64_hex"] != _hex(
            candidate - comparator, name="Brier difference", difference=True
        ):
            raise FH1ScoreBridgeV02Error("cluster Brier difference arithmetic drifted")
        if difference != candidate - comparator:
            raise FH1ScoreBridgeV02Error("cluster Brier difference value drifted")
        for field in (
            "endpoint_lineage_sha256",
            "landmark_lineage_sha256",
            "prediction_lineage_sha256",
        ):
            _digest(row[field], name=field)
        paired_attempts = _exact_int(
            row["paired_attempt_count"], name="paired attempt count", minimum=1
        )
        if paired_attempts != event_count * repeat_count:
            raise FH1ScoreBridgeV02Error(
                "cluster paired attempts must equal events times algorithmic repeats"
            )
        for field in (
            "candidate_failure_count",
            "candidate_only_failure_count",
            "comparator_failure_count",
            "comparator_only_failure_count",
            "joint_failure_count",
        ):
            _exact_int(row[field], name=field, maximum=paired_attempts)
        if row["candidate_failure_count"] != (
            row["candidate_only_failure_count"] + row["joint_failure_count"]
        ) or row["comparator_failure_count"] != (
            row["comparator_only_failure_count"] + row["joint_failure_count"]
        ):
            raise FH1ScoreBridgeV02Error("cluster failure decomposition drifted")
        if (
            row["candidate_only_failure_count"]
            + row["comparator_only_failure_count"]
            + row["joint_failure_count"]
            > paired_attempts
        ):
            raise FH1ScoreBridgeV02Error(
                "mutually exclusive cluster failure categories exceed paired attempts"
            )
    expected_counts = {
        "admitted_event_count": sum(row["event_count"] for row in rows),
        "candidate_failure_count": sum(row["candidate_failure_count"] for row in rows),
        "candidate_only_failure_count": sum(row["candidate_only_failure_count"] for row in rows),
        "comparator_failure_count": sum(row["comparator_failure_count"] for row in rows),
        "comparator_only_failure_count": sum(row["comparator_only_failure_count"] for row in rows),
        "joint_failure_count": sum(row["joint_failure_count"] for row in rows),
        "paired_attempt_count": sum(row["paired_attempt_count"] for row in rows),
        "parent_event_cluster_count": len(rows),
        "repeat_count": repeat_count,
    }
    if payload["counts"] != expected_counts:
        raise FH1ScoreBridgeV02Error("parent-cluster Brier counts drifted")
    if payload["inference"] != {
        "confidence_interval": None,
        "hypothesis_test": None,
        "standard_error": None,
        "status": "NOT_IMPLEMENTED_NOT_AUTHORIZED",
    }:
        raise FH1ScoreBridgeV02Error("parent-cluster Brier artifact cannot carry inference")
    if replay_dependencies:
        manifest = getattr(artifact, "_manifest", None)
        landmark_validation = getattr(artifact, "_landmark_validation", None)
        endpoint_inputs = getattr(artifact, "_endpoint_inputs", None)
        prediction_inputs = getattr(artifact, "_prediction_inputs", None)
        attached_execution_policy = getattr(artifact, "_prediction_execution_policy", None)
        attached_compute_raw = getattr(artifact, "_compute_environment_record_raw", None)
        attached_mapping_raw = getattr(artifact, "_location_mapping_record_raw", None)
        if type(manifest) is not FH1ScoreBridgeManifestV02:
            raise FH1ScoreBridgeV02Error("Brier artifact lacks its factory-bound audit manifest")
        if type(endpoint_inputs) is not tuple or type(prediction_inputs) is not tuple:
            raise FH1ScoreBridgeV02Error("Brier artifact lacks its factory-bound evidence roster")
        if attached_compute_raw != compute_raw or attached_mapping_raw != mapping_raw:
            raise FH1ScoreBridgeV02Error(
                "Brier raw environment or location-mapping attachment drifted"
            )
        attached_policy_binding, _, _ = _prediction_execution_policy_binding(
            attached_execution_policy
        )
        if attached_policy_binding != execution_policy_binding:
            raise FH1ScoreBridgeV02Error("Brier prediction-execution policy attachment drifted")
        regenerated = materialize_parent_cluster_brier_v02(
            manifest,
            landmark_validation=landmark_validation,
            score_design=getattr(artifact, "_score_design", None),
            repeat_roster=getattr(artifact, "_repeat_roster", None),
            endpoint_inputs=endpoint_inputs,
            prediction_inputs=prediction_inputs,
            prediction_execution_policy=attached_execution_policy,
            compute_environment_record_raw=attached_compute_raw,
            location_to_graph_origin_mapping_record_raw=attached_mapping_raw,
        )
        if artifact._canonical_bytes != regenerated._canonical_bytes:
            raise FH1ScoreBridgeV02Error(
                "parent-cluster Brier evidence differs from dependency replay"
            )
        if artifact._brier_sha256 != regenerated._brier_sha256:
            raise FH1ScoreBridgeV02Error("parent-cluster Brier digest differs from replay")
    return payload


def _validated_parent_cluster_brier_snapshot_v02(
    artifact: FH1ParentClusterBrierEvidenceV02,
) -> tuple[bytes, str]:
    """Bind one full dependency replay to one immutable canonical identity snapshot."""

    if type(artifact) is not FH1ParentClusterBrierEvidenceV02:
        raise TypeError(
            "parent-cluster Brier snapshot requires exact type FH1ParentClusterBrierEvidenceV02"
        )
    attachment_slots = (
        "_compute_environment_record_raw",
        "_endpoint_inputs",
        "_landmark_validation",
        "_location_mapping_record_raw",
        "_manifest",
        "_prediction_execution_policy",
        "_prediction_inputs",
        "_repeat_roster",
        "_score_design",
    )
    try:
        attached_before = tuple(
            object.__getattribute__(artifact, slot) for slot in attachment_slots
        )
    except AttributeError as exc:
        raise FH1ScoreBridgeV02Error(
            "parent-cluster Brier snapshot lacks a direct factory-bound attachment"
        ) from exc
    payload = _validated_parent_cluster_brier_v02(artifact)
    validated_raw = _canonical_bytes(payload)
    validated_digest = _sha256(validated_raw)
    try:
        observed_provenance = object.__getattribute__(artifact, "_provenance")
        observed_raw = object.__getattribute__(artifact, "_canonical_bytes")
        observed_digest = object.__getattribute__(artifact, "_brier_sha256")
        attached_after = tuple(object.__getattribute__(artifact, slot) for slot in attachment_slots)
    except AttributeError as exc:
        raise FH1ScoreBridgeV02Error(
            "parent-cluster Brier snapshot lost its factory-bound identity"
        ) from exc
    if observed_provenance is not _BRIER_PROVENANCE:
        raise FH1ScoreBridgeV02Error(
            "parent-cluster Brier snapshot factory provenance drifted after dependency replay"
        )
    if type(observed_raw) is not bytes or observed_raw != validated_raw:
        raise FH1ScoreBridgeV02Error(
            "parent-cluster Brier canonical bytes drifted after dependency replay"
        )
    if type(observed_digest) is not str or observed_digest != validated_digest:
        raise FH1ScoreBridgeV02Error("parent-cluster Brier digest drifted after dependency replay")
    # This closes replacement of the artifact's direct replay roots during the
    # call. Transitive object-graph mutation remains the responsibility of the
    # official validator; this helper does not claim whole-DAG atomicity.
    if any(
        after is not before for before, after in zip(attached_before, attached_after, strict=True)
    ):
        raise FH1ScoreBridgeV02Error(
            "parent-cluster Brier direct attachment drifted after dependency replay"
        )
    return validated_raw, validated_digest


def materialize_parent_cluster_brier_v02(
    manifest: FH1ScoreBridgeManifestV02,
    *,
    landmark_validation: LandmarkValidationInputV02,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInputV02, ...],
    prediction_inputs: tuple[PairedPredictionValidationInputV02, ...],
    prediction_execution_policy: PredictionExecutionPolicyV02,
    compute_environment_record_raw: bytes,
    location_to_graph_origin_mapping_record_raw: bytes,
) -> FH1ParentClusterBrierEvidenceV02:
    """Reduce binary endpoints to equal-event, equal-parent-cluster evidence rows."""

    validate_score_bridge_manifest_v02(
        manifest,
        landmark_validation=landmark_validation,
        score_design=score_design,
        repeat_roster=repeat_roster,
        endpoint_inputs=endpoint_inputs,
        prediction_inputs=prediction_inputs,
        prediction_execution_policy=prediction_execution_policy,
        compute_environment_record_raw=compute_environment_record_raw,
        location_to_graph_origin_mapping_record_raw=(location_to_graph_origin_mapping_record_raw),
    )
    audit = _validated_score_bridge_manifest_v02(manifest, replay_dependencies=False)
    if audit["counts"]["admitted_event_count"] == 0:
        raise FH1ScoreBridgeV02Error("zero admitted events are auditable but cannot be scored")
    if audit["counts"]["endpoint_state_counts"][EndpointState.UNKNOWN.value] != 0:
        raise FH1ScoreBridgeV02Error(
            "UNKNOWN endpoints remain in the roster and block Brier materialization"
        )
    endpoint_by_event = {row["event_id"]: row for row in audit["endpoint_rows"]}
    predictions_by_event: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in audit["prediction_rows"]:
        predictions_by_event[row["event_id"]].append(row)
    event_rows: list[dict[str, Any]] = []
    for event_id in sorted(endpoint_by_event):
        endpoint = endpoint_by_event[event_id]
        state = EndpointState(endpoint["endpoint_state"])
        if state not in {EndpointState.YES, EndpointState.NO}:
            raise FH1ScoreBridgeV02Error("Brier scoring requires a complete binary endpoint roster")
        outcome = 1.0 if state is EndpointState.YES else 0.0
        predictions = sorted(predictions_by_event[event_id], key=lambda row: row["repeat_id"])
        candidate_losses: list[float] = []
        comparator_losses: list[float] = []
        candidate_failures = 0
        candidate_only_failures = 0
        comparator_failures = 0
        comparator_only_failures = 0
        joint_failures = 0
        for prediction in predictions:
            candidate_loss, candidate_failed = _loss(prediction["candidate"], outcome)
            comparator_loss, comparator_failed = _loss(prediction["comparator"], outcome)
            candidate_losses.append(candidate_loss)
            comparator_losses.append(comparator_loss)
            candidate_failures += candidate_failed
            comparator_failures += comparator_failed
            joint_failures += candidate_failed and comparator_failed
            candidate_only_failures += candidate_failed and not comparator_failed
            comparator_only_failures += comparator_failed and not candidate_failed
        event_rows.append(
            {
                "candidate_brier": _mean(candidate_losses, name="event candidate Brier"),
                "candidate_failure_count": candidate_failures,
                "candidate_only_failure_count": candidate_only_failures,
                "city_id": endpoint["city_id"],
                "comparator_brier": _mean(comparator_losses, name="event comparator Brier"),
                "comparator_failure_count": comparator_failures,
                "comparator_only_failure_count": comparator_only_failures,
                "endpoint_binding_sha256": endpoint["endpoint_binding_sha256"],
                "event_id": event_id,
                "joint_failure_count": joint_failures,
                "landmark_record_sha256": endpoint["landmark_record_sha256"],
                "paired_attempt_count": len(predictions),
                "parent_event_cluster_id": endpoint["parent_event_cluster_id"],
                "prediction_cell_sha256s": [row["prediction_cell_sha256"] for row in predictions],
            }
        )
    by_cluster: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in event_rows:
        by_cluster[row["parent_event_cluster_id"]].append(row)
    cluster_rows: list[dict[str, Any]] = []
    for cluster_id in sorted(by_cluster):
        events = sorted(by_cluster[cluster_id], key=lambda row: row["event_id"])
        cities = {row["city_id"] for row in events}
        if len(cities) != 1:
            raise FH1ScoreBridgeV02Error("one parent event cluster cannot span cities")
        candidate = _mean(
            [row["candidate_brier"] for row in events], name="cluster candidate Brier"
        )
        comparator = _mean(
            [row["comparator_brier"] for row in events], name="cluster comparator Brier"
        )
        cluster_rows.append(
            {
                "candidate_brier_binary64_hex": _hex(candidate, name="cluster candidate Brier"),
                "candidate_failure_count": sum(row["candidate_failure_count"] for row in events),
                "candidate_only_failure_count": sum(
                    row["candidate_only_failure_count"] for row in events
                ),
                "candidate_minus_comparator_brier_binary64_hex": _hex(
                    candidate - comparator,
                    name="cluster Brier difference",
                    difference=True,
                ),
                "city_id": next(iter(cities)),
                "comparator_brier_binary64_hex": _hex(comparator, name="cluster comparator Brier"),
                "comparator_failure_count": sum(row["comparator_failure_count"] for row in events),
                "comparator_only_failure_count": sum(
                    row["comparator_only_failure_count"] for row in events
                ),
                "endpoint_lineage_sha256": _sha256(
                    _canonical_bytes([row["endpoint_binding_sha256"] for row in events])
                ),
                "event_count": len(events),
                "event_ids": [row["event_id"] for row in events],
                "joint_failure_count": sum(row["joint_failure_count"] for row in events),
                "landmark_lineage_sha256": _sha256(
                    _canonical_bytes([row["landmark_record_sha256"] for row in events])
                ),
                "paired_attempt_count": sum(row["paired_attempt_count"] for row in events),
                "parent_event_cluster_id": cluster_id,
                "prediction_lineage_sha256": _sha256(
                    _canonical_bytes(
                        [digest for row in events for digest in row["prediction_cell_sha256s"]]
                    )
                ),
            }
        )
    counts = {
        "admitted_event_count": len(event_rows),
        "candidate_failure_count": sum(row["candidate_failure_count"] for row in cluster_rows),
        "candidate_only_failure_count": sum(
            row["candidate_only_failure_count"] for row in cluster_rows
        ),
        "comparator_failure_count": sum(row["comparator_failure_count"] for row in cluster_rows),
        "comparator_only_failure_count": sum(
            row["comparator_only_failure_count"] for row in cluster_rows
        ),
        "joint_failure_count": sum(row["joint_failure_count"] for row in cluster_rows),
        "paired_attempt_count": sum(row["paired_attempt_count"] for row in cluster_rows),
        "parent_event_cluster_count": len(cluster_rows),
        "repeat_count": audit["counts"]["repeat_count"],
    }
    lineage = {
        "compute_environment_record_sha256": audit["lineage"]["compute_environment_record_sha256"],
        "landmark_manifest_v02_sha256": audit["lineage"]["landmark_manifest_v02_sha256"],
        "location_mapping_bundle_sha256": audit["lineage"]["location_mapping_bundle_sha256"],
        "location_mapping_registry_sha256": audit["lineage"]["location_mapping_registry_sha256"],
        "origin_bridge_sha256": audit["lineage"]["origin_bridge_sha256"],
        "prediction_execution_policy_sha256": audit["lineage"][
            "prediction_execution_policy_sha256"
        ],
        "repeat_roster_sha256": audit["lineage"]["repeat_roster_sha256"],
        "score_bridge_manifest_v02_sha256": manifest._manifest_sha256,
        "score_design_sha256": audit["lineage"]["score_design_sha256"],
        "screened_event_manifest_sha256": audit["lineage"]["screened_event_manifest_sha256"],
    }
    payload = {
        "aggregation": {
            "candidate_minus_comparator_direction_of_benefit": "NEGATIVE",
            "event_weighting_within_parent_cluster": "EQUAL",
            "failed_prediction_brier_loss": "ONE",
            "parent_event_cluster_is_scientific_unit": True,
            "repeat_count_source": "FROZEN_ALGORITHMIC_REPEAT_ROSTER",
            "repeats_are_scientific_sample_size": False,
            "repeat_weighting_within_event": "EQUAL",
        },
        "authority": dict(_AUTHORITY),
        "cluster_rows": cluster_rows,
        "compute_environment": audit["compute_environment"],
        "counts": counts,
        "inference": {
            "confidence_interval": None,
            "hypothesis_test": None,
            "standard_error": None,
            "status": "NOT_IMPLEMENTED_NOT_AUTHORIZED",
        },
        "lineage": lineage,
        "location_mapping": audit["location_mapping"],
        "prediction_execution_policy": audit["prediction_execution_policy"],
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_PERSISTENT_REASONS),
        "schema_version": PARENT_CLUSTER_BRIER_V02_SCHEMA_VERSION,
        "status": ARTIFACT_STATUS,
    }
    raw = _canonical_bytes(payload)
    if len(raw) > MAX_CANONICAL_BYTES:
        raise FH1ScoreBridgeV02Error("parent-cluster Brier artifact exceeds byte cap")
    artifact = object.__new__(FH1ParentClusterBrierEvidenceV02)
    object.__setattr__(artifact, "_brier_sha256", _sha256(raw))
    object.__setattr__(artifact, "_canonical_bytes", raw)
    object.__setattr__(
        artifact,
        "_compute_environment_record_raw",
        compute_environment_record_raw,
    )
    object.__setattr__(artifact, "_endpoint_inputs", endpoint_inputs)
    object.__setattr__(artifact, "_landmark_validation", landmark_validation)
    object.__setattr__(
        artifact,
        "_location_mapping_record_raw",
        location_to_graph_origin_mapping_record_raw,
    )
    object.__setattr__(artifact, "_manifest", manifest)
    object.__setattr__(artifact, "_prediction_execution_policy", prediction_execution_policy)
    object.__setattr__(artifact, "_prediction_inputs", prediction_inputs)
    object.__setattr__(artifact, "_provenance", _BRIER_PROVENANCE)
    object.__setattr__(artifact, "_repeat_roster", repeat_roster)
    object.__setattr__(artifact, "_score_design", score_design)
    _validated_parent_cluster_brier_v02(artifact, replay_dependencies=False)
    return artifact


def validate_parent_cluster_brier_v02(
    artifact: FH1ParentClusterBrierEvidenceV02,
    *,
    manifest: FH1ScoreBridgeManifestV02,
    landmark_validation: LandmarkValidationInputV02,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInputV02, ...],
    prediction_inputs: tuple[PairedPredictionValidationInputV02, ...],
    prediction_execution_policy: PredictionExecutionPolicyV02,
    compute_environment_record_raw: bytes,
    location_to_graph_origin_mapping_record_raw: bytes,
) -> bool:
    _validated_parent_cluster_brier_v02(artifact, replay_dependencies=False)
    regenerated = materialize_parent_cluster_brier_v02(
        manifest,
        landmark_validation=landmark_validation,
        score_design=score_design,
        repeat_roster=repeat_roster,
        endpoint_inputs=endpoint_inputs,
        prediction_inputs=prediction_inputs,
        prediction_execution_policy=prediction_execution_policy,
        compute_environment_record_raw=compute_environment_record_raw,
        location_to_graph_origin_mapping_record_raw=(location_to_graph_origin_mapping_record_raw),
    )
    if artifact._canonical_bytes != regenerated._canonical_bytes:
        raise FH1ScoreBridgeV02Error("parent-cluster Brier differs from deterministic replay")
    if artifact._brier_sha256 != regenerated._brier_sha256:
        raise FH1ScoreBridgeV02Error("parent-cluster Brier digest differs from replay")
    return True


__all__ = [
    "ARTIFACT_PURPOSE",
    "ARTIFACT_STATUS",
    "EndpointValidationInputV02",
    "FH1ParentClusterBrierEvidenceV02",
    "FH1ScoreBridgeManifestV02",
    "FH1ScoreBridgeV02Error",
    "LandmarkRecordValidationInputV02",
    "LandmarkValidationInputV02",
    "LOCATION_TO_GRAPH_ORIGIN_MAPPING_V02_SCHEMA_VERSION",
    "LocationToGraphOriginMappingInputV02",
    "PARENT_CLUSTER_BRIER_V02_SCHEMA_VERSION",
    "PairedPredictionIssuanceInputV02",
    "PairedPredictionValidationInputV02",
    "PredictionExecutionModeV02",
    "PredictionExecutionPolicyV02",
    "PREDICTION_EXECUTION_POLICY_V02_SCHEMA_VERSION",
    "SCORE_BRIDGE_MANIFEST_V02_SCHEMA_VERSION",
    "SEALED_PAIRED_PREDICTION_V02_SCHEMA_VERSION",
    "SealedPairedPredictionRecordV02",
    "build_prediction_execution_policy_v02",
    "build_score_bridge_manifest_v02",
    "issue_sealed_paired_prediction_record_v02",
    "issue_sealed_paired_prediction_records_v02",
    "build_location_to_graph_origin_mapping_record_raw_v02",
    "materialize_parent_cluster_brier_v02",
    "validate_parent_cluster_brier_v02",
    "validate_prediction_execution_policy_v02",
    "validate_score_bridge_manifest_v02",
    "validate_sealed_paired_prediction_record_v02",
]
