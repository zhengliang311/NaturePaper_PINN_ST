"""Bounded canonical cadence-plan infrastructure for the F-H1 pilot.

This module implements only the prospective plan layer frozen by
``fh1_cadence_slot_reconciliation_v0.1.md``: one canonical plan manifest,
its complete planned-slot JSONL, mechanically reconstructed expected-window
files, epoch/predecessor replay, and the structural bridge to a factory-issued
v0.1 receipt-corpus cut.

The plan manifest's ``plan_manifest_body_sha256`` is an internal body hash.
Every predecessor and corpus-cut reference is instead SHA-256 over the complete
canonical plan-manifest file.  Those digest domains are never interchangeable.

The bundle also carries a mechanically derived, locally supplied predecessor
lineage so a successor cannot reuse an earlier ledger identifier.  This local
replay is not an independently anchored proof that no alternate or omitted
plan epoch exists.

This is bounded, offline integrity infrastructure.  It does not contact a
traffic source, prove that a request was transmitted, establish when a plan or
corpus cut existed, validate an external anchor, or establish source/event
completeness.  ``declared_frozen_at`` and ``corpus_cut_at`` remain local
declarations here.  A separate anchor-report validator is required before any
external-retention or prospective-timing claim can be made.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from typing import Any, Final

from . import fh1_discovery_poll_corpus_cut_v01 as corpus_cut_v01
from . import fh1_discovery_poll_receipt_v02 as receipt_v02
from . import fh1_discovery_poll_segment_chain_v03 as segment_v03
from . import fh1_transport_page_manifest as transport_v01

CADENCE_PLAN_MANIFEST_V01_SCHEMA_VERSION: Final = (
    "FH1-CADENCE-PLAN-MANIFEST-v0.1"
)
CADENCE_PLANNED_SLOT_V01_SCHEMA_VERSION: Final = (
    "FH1-CADENCE-PLANNED-SLOT-v0.1"
)
REQUESTED_WINDOW_V01_SCHEMA_VERSION: Final = "FH1-REQUESTED-WINDOW-v0.1"
CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION: Final = (
    "FH1-CADENCE-ARTIFACT-INDEX-v0.1"
)
CADENCE_SLOT_OUTCOME_V01_SCHEMA_VERSION: Final = (
    "FH1-CADENCE-SLOT-OUTCOME-v0.1"
)
CADENCE_RECONCILIATION_MANIFEST_V01_SCHEMA_VERSION: Final = (
    "FH1-CADENCE-RECONCILIATION-MANIFEST-v0.1"
)
EXTERNAL_ANCHOR_VALIDATION_REPORT_V01_SCHEMA_VERSION: Final = (
    "FH1-EXTERNAL-ANCHOR-VALIDATION-REPORT-v0.1"
)

RECEIPT_SCHEMA_VERSION: Final = receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION
SEGMENT_MANIFEST_SCHEMA_VERSION: Final = (
    segment_v03.DISCOVERY_POLL_SEGMENT_MANIFEST_V03_SCHEMA_VERSION
)
CORPUS_CUT_MANIFEST_SCHEMA_VERSION: Final = (
    corpus_cut_v01.DISCOVERY_POLL_CORPUS_CUT_MANIFEST_V01_SCHEMA_VERSION
)
SEGMENT_MANIFEST_INDEX_SCHEMA_VERSION: Final = (
    corpus_cut_v01.CORPUS_CUT_SEGMENT_INDEX_V01_SCHEMA_VERSION
)
TRANSPORT_MANIFEST_SCHEMA_VERSION: Final = (
    transport_v01.TRANSPORT_PAGE_MANIFEST_SCHEMA_VERSION
)

GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256: Final = "0" * 64
GENESIS_PREVIOUS_SLOT_FILE_SHA256: Final = "0" * 64
EXPECTED_MAX_RECORDED_ATTEMPTS_PER_SLOT: Final = 1

MAX_CADENCE_PLAN_SLOTS: Final = 100_000
MAX_CADENCE_PLAN_SUSPENSION_INTERVALS: Final = 1_000
MAX_CADENCE_PLAN_MANIFEST_BYTES: Final = 64 * 1024
MAX_CADENCE_PLANNED_SLOT_BYTES: Final = 16 * 1024
MAX_REQUESTED_WINDOW_BYTES: Final = 16 * 1024
MAX_CADENCE_PLANNED_SLOTS_JSONL_BYTES: Final = 1024 * 1024 * 1024
MAX_SEMANTIC_ARTIFACT_BYTES: Final = 1024 * 1024
MAX_CADENCE_PLAN_LINEAGE_EPOCHS: Final = 1_000
MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES: Final = 64 * 1024 * 1024
MAX_EXACT_INTEGER: Final = (1 << 63) - 1

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_UTC_TIMESTAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z\Z", re.ASCII
)
_MANIFEST_PROVENANCE = object()
_BUNDLE_PROVENANCE = object()
_REQUESTED_WINDOW_PROVENANCE = object()

_IDENTITY_FIELDS: Final = (
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
)
_SEMANTIC_DIGEST_FIELDS: Final = (
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
    "retry_policy_sha256",
    "requested_window_policy_sha256",
    "anchor_validation_policy_sha256",
)
_SCHEMA_BRIDGE_FIELDS: Final = (
    "receipt_schema_version",
    "segment_manifest_schema_version",
    "corpus_cut_manifest_schema_version",
    "segment_manifest_index_schema_version",
    "transport_manifest_schema_version",
)
_PLAN_MANIFEST_KEYS: Final = {
    "schema_version",
    "receipt_schema_version",
    "segment_manifest_schema_version",
    "corpus_cut_manifest_schema_version",
    "segment_manifest_index_schema_version",
    "planned_slot_schema_version",
    "requested_window_artifact_schema_version",
    "transport_manifest_schema_version",
    "artifact_index_schema_version",
    "slot_outcome_schema_version",
    "reconciliation_manifest_schema_version",
    "anchor_validation_report_schema_version",
    "anchor_validation_policy_sha256",
    "plan_id",
    "plan_index",
    "previous_plan_manifest_file_sha256",
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
    "plan_start_at",
    "plan_end_at",
    "cadence_microseconds",
    "early_start_tolerance_microseconds",
    "late_start_tolerance_microseconds",
    "completion_deadline_microseconds",
    "expected_max_recorded_attempts_per_slot",
    "retry_policy_sha256",
    "requested_window_policy_sha256",
    "slot_count",
    "slots_jsonl_byte_count",
    "slots_jsonl_sha256",
    "genesis_slot_file_sha256",
    "tail_slot_file_sha256",
    "declared_frozen_at",
    "plan_manifest_body_sha256",
}
_PLANNED_SLOT_KEYS: Final = {
    "schema_version",
    "plan_id",
    "slot_id",
    "slot_index",
    "previous_slot_file_sha256",
    "due_at",
    "earliest_start_at",
    "latest_on_time_start_at",
    "completion_deadline_at",
    "slot_disposition",
    "suspension_id",
    "suspension_reason_sha256",
    "expected_requested_window_file_sha256",
    "expected_window_start_at",
    "expected_window_end_at",
    "expected_previous_window_relation",
    "expected_overlap_microseconds",
    "slot_body_sha256",
}
_SLOT_SPEC_KEYS: Final = {
    "slot_id",
    "slot_disposition",
    "suspension_id",
    "suspension_reason_artifact_bytes",
    "expected_window_start_at",
    "expected_window_end_at",
}
_REQUESTED_WINDOW_KEYS: Final = {
    "schema_version",
    "plan_id",
    "slot_id",
    "slot_index",
    "source_id",
    "city_id",
    "query_sha256",
    "interval_start_at",
    "interval_end_at",
    "boundary_semantics",
}
_SLOT_DISPOSITIONS: Final = {"DUE", "PREDECLARED_SUSPENSION"}
_EXPECTED_WINDOW_RELATIONS: Final = {
    "GENESIS",
    "CONTIGUOUS",
    "EXPECTED_OVERLAP",
}


class FH1CadencePlanV01Error(ValueError):
    """Raised when a v0.1 cadence plan cannot be reproduced exactly."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(value: object, *, maximum: int, name: str) -> bytes:
    try:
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
    except (TypeError, ValueError, RecursionError) as exc:
        raise FH1CadencePlanV01Error(f"{name} is not finite JSON") from exc
    if len(raw) > maximum:
        raise FH1CadencePlanV01Error(f"{name} exceeds its byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise FH1CadencePlanV01Error(f"duplicate JSON key {key!r}")
        value[key] = child
    return value


def _reject_json_constant(value: str) -> object:
    raise FH1CadencePlanV01Error(
        f"non-finite JSON constant {value!r} is forbidden"
    )


def _strict_json_object(raw: object, *, maximum: int, name: str) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError(f"{name} bytes must have exact type bytes")
    if (
        not raw
        or len(raw) > maximum
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise FH1CadencePlanV01Error(
            f"{name} must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, FH1CadencePlanV01Error):
            raise
        raise FH1CadencePlanV01Error(f"{name} is invalid JSON") from exc
    if type(value) is not dict:
        raise FH1CadencePlanV01Error(f"{name} root must be an exact object")
    if _canonical_json_bytes(value, maximum=maximum, name=name) != raw:
        raise FH1CadencePlanV01Error(f"{name} is not canonical JSON")
    return value


def _semantic_artifact_bytes(raw: object, *, name: str) -> bytes:
    """Validate exact finite canonical JSON-plus-LF semantic artifact bytes.

    The cadence contract does not define the separately registered semantic
    schemas.  This function therefore proves only exact canonical encoding and
    the 1 MiB bound; source-specific schema validation remains a separate
    prerequisite and is never inferred from the digest.
    """

    if type(raw) is not bytes:
        raise TypeError(f"{name} must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_SEMANTIC_ARTIFACT_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise FH1CadencePlanV01Error(
            f"{name} must be one bounded canonical JSON-plus-LF artifact"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, FH1CadencePlanV01Error):
            raise
        raise FH1CadencePlanV01Error(f"{name} is invalid JSON") from exc
    if (
        _canonical_json_bytes(
            value, maximum=MAX_SEMANTIC_ARTIFACT_BYTES, name=name
        )
        != raw
    ):
        raise FH1CadencePlanV01Error(f"{name} is not canonical JSON-plus-LF")
    return bytes(raw)


def _check_exact_keys(payload: dict[str, Any], expected: set[str], *, name: str) -> None:
    if set(payload) != expected:
        raise FH1CadencePlanV01Error(f"{name} has an unexpected key set")


def _exact_int(
    value: object,
    *,
    name: str,
    minimum: int = 0,
    maximum: int = MAX_EXACT_INTEGER,
) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if value < minimum or value > maximum:
        raise FH1CadencePlanV01Error(f"{name} is outside its allowed bounds")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise FH1CadencePlanV01Error(f"{name} is not a safe identifier")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise FH1CadencePlanV01Error(
            f"{name} must be a lowercase SHA-256 digest"
        )
    return value


def _timestamp(value: object, *, name: str) -> datetime:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _UTC_TIMESTAMP.fullmatch(value) is None:
        raise FH1CadencePlanV01Error(f"{name} is not canonical UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise FH1CadencePlanV01Error(f"{name} is not valid UTC") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != UTC.utcoffset(parsed):
        raise FH1CadencePlanV01Error(f"{name} is not UTC")
    return parsed


def _timestamp_text(value: datetime, *, name: str) -> str:
    if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
        raise FH1CadencePlanV01Error(f"{name} is not UTC")
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _add_microseconds(value: datetime, amount: int, *, name: str) -> datetime:
    try:
        return value + timedelta(microseconds=amount)
    except OverflowError as exc:
        raise FH1CadencePlanV01Error(f"{name} is outside datetime bounds") from exc


def _delta_microseconds(later: datetime, earlier: datetime, *, name: str) -> int:
    delta = later - earlier
    value = (
        delta.days * 86_400_000_000
        + delta.seconds * 1_000_000
        + delta.microseconds
    )
    if value < -MAX_EXACT_INTEGER or value > MAX_EXACT_INTEGER:
        raise FH1CadencePlanV01Error(f"{name} exceeds signed exact bounds")
    return value


def _derived_expected_window_relation(
    previous_start: datetime,
    previous_end: datetime,
    current_start: datetime,
    current_end: datetime,
    *,
    name: str,
) -> tuple[str, int]:
    """Derive one directed adjacent half-open-window relation.

    For an overlap, ``previous_end - current_start`` is the true intersection
    length only when neither endpoint regresses.  Equality, exact repeated
    windows, and strict suffixes remain representable because the frozen
    contract does not require strict coverage growth.
    """

    if current_start < previous_start or current_end < previous_end:
        raise FH1CadencePlanV01Error(f"{name} expected window regresses")
    if current_start == previous_end:
        return "CONTIGUOUS", 0
    if current_start > previous_end:
        raise FH1CadencePlanV01Error(f"{name} expected windows contain a gap")
    # Here previous_start <= current_start < previous_end <= current_end, so
    # this exact difference equals the half-open intersection duration.
    return (
        "EXPECTED_OVERLAP",
        _delta_microseconds(
            previous_end, current_start, name=f"{name} expected overlap"
        ),
    )


def _required_slot_count(
    plan_start: datetime, plan_end: datetime, cadence_microseconds: int
) -> int:
    duration = _delta_microseconds(plan_end, plan_start, name="plan duration")
    if duration <= 0:
        raise FH1CadencePlanV01Error("plan_start_at must precede plan_end_at")
    count = (duration + cadence_microseconds - 1) // cadence_microseconds
    if count < 1 or count > MAX_CADENCE_PLAN_SLOTS:
        raise FH1CadencePlanV01Error("materialized slot count exceeds its cap")
    return count


def _validated_requested_window_payload_bytes(raw: object) -> dict[str, Any]:
    payload = _strict_json_object(
        raw, maximum=MAX_REQUESTED_WINDOW_BYTES, name="requested-window artifact"
    )
    _check_exact_keys(payload, _REQUESTED_WINDOW_KEYS, name="requested-window artifact")
    if payload["schema_version"] != REQUESTED_WINDOW_V01_SCHEMA_VERSION:
        raise FH1CadencePlanV01Error("requested-window schema version differs")
    _identifier(payload["plan_id"], name="requested-window plan ID")
    _identifier(payload["slot_id"], name="requested-window slot ID")
    _exact_int(
        payload["slot_index"],
        name="requested-window slot index",
        maximum=MAX_CADENCE_PLAN_SLOTS - 1,
    )
    _identifier(payload["source_id"], name="requested-window source ID")
    _identifier(payload["city_id"], name="requested-window city ID")
    _digest(payload["query_sha256"], name="requested-window query digest")
    start = _timestamp(payload["interval_start_at"], name="window start")
    end = _timestamp(payload["interval_end_at"], name="window end")
    if start >= end:
        raise FH1CadencePlanV01Error("requested window must be non-empty")
    if payload["boundary_semantics"] != "HALF_OPEN":
        raise FH1CadencePlanV01Error("requested window must be half-open")
    return payload


def _requested_window_bytes(
    plan_payload: Mapping[str, object], slot_payload: Mapping[str, object]
) -> bytes:
    payload = {
        "schema_version": plan_payload["requested_window_artifact_schema_version"],
        "plan_id": plan_payload["plan_id"],
        "slot_id": slot_payload["slot_id"],
        "slot_index": slot_payload["slot_index"],
        "source_id": plan_payload["source_id"],
        "city_id": plan_payload["city_id"],
        "query_sha256": plan_payload["query_sha256"],
        "interval_start_at": slot_payload["expected_window_start_at"],
        "interval_end_at": slot_payload["expected_window_end_at"],
        "boundary_semantics": "HALF_OPEN",
    }
    raw = _canonical_json_bytes(
        payload, maximum=MAX_REQUESTED_WINDOW_BYTES, name="requested-window artifact"
    )
    _validated_requested_window_payload_bytes(raw)
    return raw


def _validated_slot_payload_bytes(raw: object) -> dict[str, Any]:
    payload = _strict_json_object(
        raw, maximum=MAX_CADENCE_PLANNED_SLOT_BYTES, name="planned-slot record"
    )
    _check_exact_keys(payload, _PLANNED_SLOT_KEYS, name="planned-slot record")
    if payload["schema_version"] != CADENCE_PLANNED_SLOT_V01_SCHEMA_VERSION:
        raise FH1CadencePlanV01Error("planned-slot schema version differs")
    _identifier(payload["plan_id"], name="slot plan ID")
    _identifier(payload["slot_id"], name="slot ID")
    _exact_int(
        payload["slot_index"],
        name="slot index",
        maximum=MAX_CADENCE_PLAN_SLOTS - 1,
    )
    _digest(payload["previous_slot_file_sha256"], name="previous slot file digest")
    _timestamp(payload["due_at"], name="slot due time")
    _timestamp(payload["earliest_start_at"], name="slot earliest start")
    _timestamp(payload["latest_on_time_start_at"], name="slot latest start")
    _timestamp(payload["completion_deadline_at"], name="slot completion deadline")
    disposition = payload["slot_disposition"]
    if type(disposition) is not str or disposition not in _SLOT_DISPOSITIONS:
        raise FH1CadencePlanV01Error("slot disposition is unsupported")
    if disposition == "DUE":
        if payload["suspension_id"] is not None or payload["suspension_reason_sha256"] is not None:
            raise FH1CadencePlanV01Error("due slot carries suspension fields")
    else:
        _identifier(payload["suspension_id"], name="suspension ID")
        _digest(payload["suspension_reason_sha256"], name="suspension reason digest")
    _digest(
        payload["expected_requested_window_file_sha256"],
        name="expected requested-window file digest",
    )
    start = _timestamp(payload["expected_window_start_at"], name="expected window start")
    end = _timestamp(payload["expected_window_end_at"], name="expected window end")
    if start >= end:
        raise FH1CadencePlanV01Error("expected window must be non-empty")
    relation = payload["expected_previous_window_relation"]
    if type(relation) is not str or relation not in _EXPECTED_WINDOW_RELATIONS:
        raise FH1CadencePlanV01Error("expected window relation is unsupported")
    overlap = _exact_int(
        payload["expected_overlap_microseconds"], name="expected overlap"
    )
    if relation == "EXPECTED_OVERLAP":
        if overlap <= 0:
            raise FH1CadencePlanV01Error("expected overlap must be positive")
    elif overlap != 0:
        raise FH1CadencePlanV01Error("non-overlap relation carries overlap duration")
    observed_body = _digest(payload["slot_body_sha256"], name="slot body digest")
    body = dict(payload)
    del body["slot_body_sha256"]
    expected_body = _sha256(
        _canonical_json_bytes(
            body, maximum=MAX_CADENCE_PLANNED_SLOT_BYTES, name="planned-slot body"
        )
    )
    if observed_body != expected_body:
        raise FH1CadencePlanV01Error("planned-slot body self-hash differs")
    return payload


def _validated_manifest_payload_bytes(raw: object) -> dict[str, Any]:
    payload = _strict_json_object(
        raw, maximum=MAX_CADENCE_PLAN_MANIFEST_BYTES, name="cadence-plan manifest"
    )
    _check_exact_keys(payload, _PLAN_MANIFEST_KEYS, name="cadence-plan manifest")
    exact_schema_values = {
        "schema_version": CADENCE_PLAN_MANIFEST_V01_SCHEMA_VERSION,
        "receipt_schema_version": RECEIPT_SCHEMA_VERSION,
        "segment_manifest_schema_version": SEGMENT_MANIFEST_SCHEMA_VERSION,
        "corpus_cut_manifest_schema_version": CORPUS_CUT_MANIFEST_SCHEMA_VERSION,
        "segment_manifest_index_schema_version": SEGMENT_MANIFEST_INDEX_SCHEMA_VERSION,
        "planned_slot_schema_version": CADENCE_PLANNED_SLOT_V01_SCHEMA_VERSION,
        "requested_window_artifact_schema_version": REQUESTED_WINDOW_V01_SCHEMA_VERSION,
        "transport_manifest_schema_version": TRANSPORT_MANIFEST_SCHEMA_VERSION,
        "artifact_index_schema_version": CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION,
        "slot_outcome_schema_version": CADENCE_SLOT_OUTCOME_V01_SCHEMA_VERSION,
        "reconciliation_manifest_schema_version": (
            CADENCE_RECONCILIATION_MANIFEST_V01_SCHEMA_VERSION
        ),
        "anchor_validation_report_schema_version": (
            EXTERNAL_ANCHOR_VALIDATION_REPORT_V01_SCHEMA_VERSION
        ),
    }
    for field, expected in exact_schema_values.items():
        if payload[field] != expected:
            raise FH1CadencePlanV01Error(f"{field} differs from the frozen tuple")
    _digest(payload["anchor_validation_policy_sha256"], name="anchor policy digest")
    _identifier(payload["plan_id"], name="plan ID")
    plan_index = _exact_int(payload["plan_index"], name="plan index")
    previous_digest = _digest(
        payload["previous_plan_manifest_file_sha256"],
        name="previous plan manifest file digest",
    )
    if (plan_index == 0) != (
        previous_digest == GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256
    ):
        raise FH1CadencePlanV01Error(
            "genesis plan index and predecessor marker are inconsistent"
        )
    for field in _IDENTITY_FIELDS[:3]:
        _identifier(payload[field], name=field)
    for field in _IDENTITY_FIELDS[3:]:
        _digest(payload[field], name=field)
    plan_start = _timestamp(payload["plan_start_at"], name="plan start")
    plan_end = _timestamp(payload["plan_end_at"], name="plan end")
    cadence = _exact_int(
        payload["cadence_microseconds"], name="cadence", minimum=1
    )
    _exact_int(
        payload["early_start_tolerance_microseconds"], name="early tolerance"
    )
    late_tolerance = _exact_int(
        payload["late_start_tolerance_microseconds"], name="late tolerance"
    )
    deadline = _exact_int(
        payload["completion_deadline_microseconds"],
        name="completion deadline",
        minimum=1,
    )
    if late_tolerance > deadline:
        raise FH1CadencePlanV01Error(
            "late-start tolerance exceeds completion deadline"
        )
    _exact_int(
        payload["expected_max_recorded_attempts_per_slot"],
        name="expected attempts per slot",
        minimum=EXPECTED_MAX_RECORDED_ATTEMPTS_PER_SLOT,
        maximum=EXPECTED_MAX_RECORDED_ATTEMPTS_PER_SLOT,
    )
    _digest(payload["retry_policy_sha256"], name="retry policy digest")
    _digest(
        payload["requested_window_policy_sha256"], name="requested-window policy digest"
    )
    slot_count = _exact_int(
        payload["slot_count"],
        name="slot count",
        minimum=1,
        maximum=MAX_CADENCE_PLAN_SLOTS,
    )
    if slot_count != _required_slot_count(plan_start, plan_end, cadence):
        raise FH1CadencePlanV01Error(
            "slot count does not exactly materialize the half-open plan interval"
        )
    _exact_int(
        payload["slots_jsonl_byte_count"],
        name="slots JSONL byte count",
        minimum=1,
        maximum=MAX_CADENCE_PLANNED_SLOTS_JSONL_BYTES,
    )
    _digest(payload["slots_jsonl_sha256"], name="slots JSONL digest")
    _digest(payload["genesis_slot_file_sha256"], name="genesis slot file digest")
    _digest(payload["tail_slot_file_sha256"], name="tail slot file digest")
    _timestamp(payload["declared_frozen_at"], name="declared freeze time")
    observed_body = _digest(
        payload["plan_manifest_body_sha256"], name="plan manifest body digest"
    )
    body = dict(payload)
    del body["plan_manifest_body_sha256"]
    expected_body = _sha256(
        _canonical_json_bytes(
            body, maximum=MAX_CADENCE_PLAN_MANIFEST_BYTES, name="cadence-plan body"
        )
    )
    if observed_body != expected_body:
        raise FH1CadencePlanV01Error("cadence-plan manifest body self-hash differs")
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1CadencePlanManifestV01(_FactoryArtifact):
    """Factory-issued immutable canonical cadence-plan manifest."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _manifest_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def plan_manifest_body_sha256(self) -> str:
        return str(_manifest_payload(self)["plan_manifest_body_sha256"])

    @property
    def plan_id(self) -> str:
        return str(_manifest_payload(self)["plan_id"])

    @property
    def plan_index(self) -> int:
        return int(_manifest_payload(self)["plan_index"])

    @property
    def slot_count(self) -> int:
        return int(_manifest_payload(self)["slot_count"])


class FH1RequestedWindowV01(_FactoryArtifact):
    """Factory-issued immutable view of one canonical requested-window file.

    This is an encoding and integrity view only.  It does not establish that a
    source accepted, understood, or executed the represented request, or that
    the file belongs to any supplied cadence plan or planned slot.
    """

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _requested_window_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def schema_version(self) -> str:
        return str(_requested_window_payload(self)["schema_version"])

    @property
    def plan_id(self) -> str:
        return str(_requested_window_payload(self)["plan_id"])

    @property
    def slot_id(self) -> str:
        return str(_requested_window_payload(self)["slot_id"])

    @property
    def slot_index(self) -> int:
        return int(_requested_window_payload(self)["slot_index"])

    @property
    def source_id(self) -> str:
        return str(_requested_window_payload(self)["source_id"])

    @property
    def city_id(self) -> str:
        return str(_requested_window_payload(self)["city_id"])

    @property
    def query_sha256(self) -> str:
        return str(_requested_window_payload(self)["query_sha256"])

    @property
    def interval_start_at(self) -> str:
        return str(_requested_window_payload(self)["interval_start_at"])

    @property
    def interval_end_at(self) -> str:
        return str(_requested_window_payload(self)["interval_end_at"])

    @property
    def boundary_semantics(self) -> str:
        return str(_requested_window_payload(self)["boundary_semantics"])


def _requested_window_payload(window: object) -> dict[str, Any]:
    if type(window) is not FH1RequestedWindowV01:
        raise TypeError("window must have exact type FH1RequestedWindowV01")
    if getattr(window, "_provenance", None) is not _REQUESTED_WINDOW_PROVENANCE:
        raise FH1CadencePlanV01Error("requested window was not factory-issued")
    raw = getattr(window, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise FH1CadencePlanV01Error("requested-window sealed bytes are absent")
    return _validated_requested_window_payload_bytes(raw)


def _issue_requested_window(raw: bytes) -> FH1RequestedWindowV01:
    _validated_requested_window_payload_bytes(raw)
    window = object.__new__(FH1RequestedWindowV01)
    object.__setattr__(window, "_canonical_bytes", bytes(raw))
    object.__setattr__(window, "_provenance", _REQUESTED_WINDOW_PROVENANCE)
    _requested_window_payload(window)
    return window


class FH1CadencePlanBundleV01(_FactoryArtifact):
    """Factory-issued immutable plan, planned slots, and derived windows."""

    __slots__ = (
        "_manifest",
        "_slots_jsonl_bytes",
        "_expected_window_bytes",
        "_semantic_artifact_bytes",
        "_suspension_reason_artifact_bytes",
        "_lineage_plan_manifest_bytes",
        "_provenance",
    )

    @property
    def manifest(self) -> FH1CadencePlanManifestV01:
        _bundle_parts(self)
        return self._manifest

    @property
    def planned_slots_jsonl_bytes(self) -> bytes:
        _bundle_parts(self)
        return bytes(self._slots_jsonl_bytes)

    @property
    def expected_requested_window_file_bytes(self) -> tuple[bytes, ...]:
        _bundle_parts(self)
        return tuple(bytes(raw) for raw in self._expected_window_bytes)

    @property
    def semantic_artifact_file_bytes(self) -> Mapping[str, bytes]:
        _bundle_parts(self)
        return MappingProxyType(
            {
                field: bytes(raw)
                for field, raw in zip(
                    _SEMANTIC_DIGEST_FIELDS,
                    self._semantic_artifact_bytes,
                    strict=True,
                )
            }
        )

    @property
    def suspension_reason_artifact_file_bytes(self) -> tuple[tuple[str, bytes], ...]:
        _bundle_parts(self)
        return tuple(
            (identifier, bytes(raw))
            for identifier, raw in self._suspension_reason_artifact_bytes
        )

    @property
    def ledger_id_lineage(self) -> tuple[str, ...]:
        _, _, _, _, _, lineage_ledger_ids, _ = _bundle_parts(self)
        return lineage_ledger_ids

    @property
    def lineage_plan_manifest_file_bytes(self) -> tuple[bytes, ...]:
        _, _, _, _, _, _, lineage_manifests = _bundle_parts(self)
        return tuple(bytes(raw) for raw in lineage_manifests)

    @property
    def planned_slots(self) -> tuple[Mapping[str, object], ...]:
        _, raw, _, _, suspension_artifacts, _, _ = _bundle_parts(self)
        return load_fh1_cadence_planned_slots_v01_jsonl(
            raw,
            plan_manifest=self._manifest,
            suspension_reason_artifact_file_bytes=suspension_artifacts,
        )


def _manifest_payload(manifest: object) -> dict[str, Any]:
    if type(manifest) is not FH1CadencePlanManifestV01:
        raise TypeError("manifest must have exact type FH1CadencePlanManifestV01")
    if getattr(manifest, "_provenance", None) is not _MANIFEST_PROVENANCE:
        raise FH1CadencePlanV01Error("cadence-plan manifest was not factory-issued")
    raw = getattr(manifest, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise FH1CadencePlanV01Error("cadence-plan sealed bytes are absent")
    return _validated_manifest_payload_bytes(raw)


def _parse_slots_jsonl(raw: object) -> tuple[tuple[bytes, dict[str, Any]], ...]:
    if type(raw) is not bytes:
        raise TypeError("planned-slot JSONL must have exact type bytes")
    if not raw or len(raw) > MAX_CADENCE_PLANNED_SLOTS_JSONL_BYTES:
        raise FH1CadencePlanV01Error("planned-slot JSONL is empty or exceeds its cap")
    if b"\r" in raw or not raw.endswith(b"\n"):
        raise FH1CadencePlanV01Error("planned-slot JSONL must contain canonical LF records")
    record_count = raw.count(b"\n")
    if record_count < 1 or record_count > MAX_CADENCE_PLAN_SLOTS:
        raise FH1CadencePlanV01Error("planned-slot JSONL exceeds its record cap")
    lines = raw.splitlines(keepends=True)
    if len(lines) != record_count:
        raise FH1CadencePlanV01Error("planned-slot JSONL framing differs")
    parsed: list[tuple[bytes, dict[str, Any]]] = []
    for line in lines:
        if line == b"\n" or len(line) > MAX_CADENCE_PLANNED_SLOT_BYTES:
            raise FH1CadencePlanV01Error("planned-slot JSONL has a blank or oversized record")
        parsed.append((line, _validated_slot_payload_bytes(line)))
    return tuple(parsed)


def _validated_plan_semantic_artifacts(
    manifest_payload: Mapping[str, object], raw_artifacts: object
) -> tuple[bytes, ...]:
    if type(raw_artifacts) is not tuple or len(raw_artifacts) != len(
        _SEMANTIC_DIGEST_FIELDS
    ):
        raise TypeError("plan semantic artifacts must be one exact six-item tuple")
    checked: list[bytes] = []
    for field, raw in zip(_SEMANTIC_DIGEST_FIELDS, raw_artifacts, strict=True):
        artifact = _semantic_artifact_bytes(raw, name=f"{field} artifact")
        if _sha256(artifact) != manifest_payload[field]:
            raise FH1CadencePlanV01Error(
                f"{field} differs from its exact semantic artifact bytes"
            )
        checked.append(artifact)
    return tuple(checked)


def _validated_suspension_reason_artifacts(
    raw_artifacts: object,
) -> tuple[tuple[str, bytes], ...]:
    if type(raw_artifacts) is not tuple:
        raise TypeError("suspension reason artifacts must be an exact tuple")
    if len(raw_artifacts) > MAX_CADENCE_PLAN_SUSPENSION_INTERVALS:
        raise FH1CadencePlanV01Error("suspension reason artifact cap exceeded")
    checked: list[tuple[str, bytes]] = []
    previous_id: str | None = None
    for item in raw_artifacts:
        if type(item) is not tuple or len(item) != 2:
            raise TypeError("each suspension artifact must be an exact (ID, bytes) pair")
        identifier = _identifier(item[0], name="suspension ID")
        artifact = _semantic_artifact_bytes(
            item[1], name=f"suspension reason {identifier!r}"
        )
        if previous_id is not None and identifier <= previous_id:
            raise FH1CadencePlanV01Error(
                "suspension reason artifact IDs must be unique and sorted"
            )
        checked.append((identifier, artifact))
        previous_id = identifier
    return tuple(checked)


def _validate_slots_against_manifest(
    raw: object,
    manifest_payload: dict[str, Any],
    suspension_reason_artifacts: object,
) -> tuple[tuple[Mapping[str, object], ...], tuple[bytes, ...]]:
    checked_suspension_artifacts = _validated_suspension_reason_artifacts(
        suspension_reason_artifacts
    )
    suspension_artifact_by_id = dict(checked_suspension_artifacts)
    parsed = _parse_slots_jsonl(raw)
    assert type(raw) is bytes
    if len(parsed) != manifest_payload["slot_count"]:
        raise FH1CadencePlanV01Error("planned-slot count differs from plan manifest")
    if (
        len(raw) != manifest_payload["slots_jsonl_byte_count"]
        or _sha256(raw) != manifest_payload["slots_jsonl_sha256"]
    ):
        raise FH1CadencePlanV01Error("planned-slot JSONL bytes differ from plan manifest")
    if (
        _sha256(parsed[0][0]) != manifest_payload["genesis_slot_file_sha256"]
        or _sha256(parsed[-1][0]) != manifest_payload["tail_slot_file_sha256"]
    ):
        raise FH1CadencePlanV01Error("planned-slot endpoint file digest differs")

    plan_start = _timestamp(manifest_payload["plan_start_at"], name="plan start")
    cadence = int(manifest_payload["cadence_microseconds"])
    early = int(manifest_payload["early_start_tolerance_microseconds"])
    late = int(manifest_payload["late_start_tolerance_microseconds"])
    deadline = int(manifest_payload["completion_deadline_microseconds"])
    previous_file_digest = GENESIS_PREVIOUS_SLOT_FILE_SHA256
    previous_window_start: datetime | None = None
    previous_window_end: datetime | None = None
    slot_ids: set[str] = set()
    seen_suspension_ids: set[str] = set()
    current_suspension_id: str | None = None
    current_suspension_reason: str | None = None
    suspension_interval_count = 0
    records: list[Mapping[str, object]] = []
    expected_windows: list[bytes] = []

    for position, (line, payload) in enumerate(parsed):
        if payload["slot_index"] != position:
            raise FH1CadencePlanV01Error("planned slots are deleted, duplicated, or reordered")
        if payload["plan_id"] != manifest_payload["plan_id"]:
            raise FH1CadencePlanV01Error("planned slot belongs to another plan")
        slot_id = str(payload["slot_id"])
        if slot_id in slot_ids:
            raise FH1CadencePlanV01Error("planned slot ID is duplicated")
        slot_ids.add(slot_id)
        if payload["previous_slot_file_sha256"] != previous_file_digest:
            raise FH1CadencePlanV01Error("planned-slot predecessor file digest differs")

        due = _add_microseconds(plan_start, position * cadence, name="slot due time")
        expected_times = {
            "due_at": _timestamp_text(due, name="slot due time"),
            "earliest_start_at": _timestamp_text(
                _add_microseconds(due, -early, name="slot earliest start"),
                name="slot earliest start",
            ),
            "latest_on_time_start_at": _timestamp_text(
                _add_microseconds(due, late, name="slot latest start"),
                name="slot latest start",
            ),
            "completion_deadline_at": _timestamp_text(
                _add_microseconds(due, deadline, name="slot completion deadline"),
                name="slot completion deadline",
            ),
        }
        if any(payload[field] != value for field, value in expected_times.items()):
            raise FH1CadencePlanV01Error("planned-slot timing is not mechanically derived")

        window_start = _timestamp(payload["expected_window_start_at"], name="expected window start")
        window_end = _timestamp(payload["expected_window_end_at"], name="expected window end")
        if position == 0:
            relation = "GENESIS"
            overlap = 0
        else:
            assert previous_window_start is not None
            assert previous_window_end is not None
            relation, overlap = _derived_expected_window_relation(
                previous_window_start,
                previous_window_end,
                window_start,
                window_end,
                name="frozen adjacent",
            )
        if (
            payload["expected_previous_window_relation"] != relation
            or payload["expected_overlap_microseconds"] != overlap
        ):
            raise FH1CadencePlanV01Error("expected window relation is not mechanically derived")

        window_raw = _requested_window_bytes(manifest_payload, payload)
        if _sha256(window_raw) != payload["expected_requested_window_file_sha256"]:
            raise FH1CadencePlanV01Error("expected-window full-file digest differs")
        expected_windows.append(window_raw)

        if payload["slot_disposition"] == "PREDECLARED_SUSPENSION":
            suspension_id = str(payload["suspension_id"])
            suspension_reason = str(payload["suspension_reason_sha256"])
            reason_artifact = suspension_artifact_by_id.get(suspension_id)
            if reason_artifact is None:
                raise FH1CadencePlanV01Error(
                    "suspension reason artifact bytes are missing"
                )
            if _sha256(reason_artifact) != suspension_reason:
                raise FH1CadencePlanV01Error(
                    "suspension reason digest differs from its exact artifact bytes"
                )
            if current_suspension_id is None:
                if suspension_id in seen_suspension_ids:
                    raise FH1CadencePlanV01Error("suspension ID recurs in another run")
                seen_suspension_ids.add(suspension_id)
                current_suspension_id = suspension_id
                current_suspension_reason = suspension_reason
                suspension_interval_count += 1
                if suspension_interval_count > MAX_CADENCE_PLAN_SUSPENSION_INTERVALS:
                    raise FH1CadencePlanV01Error("suspension-interval cap exceeded")
            elif (
                suspension_id != current_suspension_id
                or suspension_reason != current_suspension_reason
            ):
                raise FH1CadencePlanV01Error("one maximal suspension run mixes ID or reason")
        else:
            current_suspension_id = None
            current_suspension_reason = None

        records.append(MappingProxyType(dict(payload)))
        previous_file_digest = _sha256(line)
        previous_window_start = window_start
        previous_window_end = window_end
    if set(suspension_artifact_by_id) != seen_suspension_ids:
        raise FH1CadencePlanV01Error(
            "suspension reason artifacts are missing or orphaned"
        )
    return tuple(records), tuple(expected_windows)


def _bundle_parts(
    bundle: object,
) -> tuple[
    FH1CadencePlanManifestV01,
    bytes,
    tuple[bytes, ...],
    tuple[bytes, ...],
    tuple[tuple[str, bytes], ...],
    tuple[str, ...],
    tuple[bytes, ...],
]:
    if type(bundle) is not FH1CadencePlanBundleV01:
        raise TypeError("plan bundle must have exact type FH1CadencePlanBundleV01")
    if getattr(bundle, "_provenance", None) is not _BUNDLE_PROVENANCE:
        raise FH1CadencePlanV01Error("cadence-plan bundle was not factory-issued")
    manifest = getattr(bundle, "_manifest", None)
    slots_raw = getattr(bundle, "_slots_jsonl_bytes", None)
    windows = getattr(bundle, "_expected_window_bytes", None)
    semantic_artifacts = getattr(bundle, "_semantic_artifact_bytes", None)
    suspension_artifacts = getattr(
        bundle, "_suspension_reason_artifact_bytes", None
    )
    lineage_manifest_bytes = getattr(
        bundle, "_lineage_plan_manifest_bytes", None
    )
    # The lineage is caller-held outer storage on replay.  Reject its exact
    # type/count/aggregate byte extent before parsing even the current plan,
    # semantic artifacts, or slot JSONL.
    lineage_manifest_bytes = _validated_lineage_outer_bounds(
        lineage_manifest_bytes
    )
    payload = _manifest_payload(manifest)
    checked_semantic_artifacts = _validated_plan_semantic_artifacts(
        payload, semantic_artifacts
    )
    checked_suspension_artifacts = _validated_suspension_reason_artifacts(
        suspension_artifacts
    )
    records, regenerated_windows = _validate_slots_against_manifest(
        slots_raw, payload, checked_suspension_artifacts
    )
    if type(windows) is not tuple or any(type(raw) is not bytes for raw in windows):
        raise FH1CadencePlanV01Error("sealed expected-window files are absent")
    if windows != regenerated_windows or len(records) != len(windows):
        raise FH1CadencePlanV01Error("sealed expected-window files differ from planned slots")
    if len(lineage_manifest_bytes) != payload["plan_index"] + 1:
        raise FH1CadencePlanV01Error(
            "plan-manifest lineage length differs from plan index"
        )
    checked_lineage_manifests: list[bytes] = []
    checked_lineage_ledgers: list[str] = []
    previous_lineage_raw: bytes | None = None
    previous_lineage_payload: dict[str, Any] | None = None
    for position, lineage_raw in enumerate(lineage_manifest_bytes):
        if type(lineage_raw) is not bytes:
            raise TypeError("lineage plan manifest must have exact type bytes")
        lineage_payload = _validated_manifest_payload_bytes(lineage_raw)
        if lineage_payload["plan_index"] != position:
            raise FH1CadencePlanV01Error(
                "plan-manifest lineage index is not contiguous from genesis"
            )
        if position == 0:
            if (
                lineage_payload["previous_plan_manifest_file_sha256"]
                != GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256
            ):
                raise FH1CadencePlanV01Error(
                    "plan-manifest lineage genesis marker differs"
                )
        else:
            assert previous_lineage_raw is not None
            assert previous_lineage_payload is not None
            if (
                lineage_payload["previous_plan_manifest_file_sha256"]
                != _sha256(previous_lineage_raw)
            ):
                raise FH1CadencePlanV01Error(
                    "plan-manifest lineage predecessor full-file digest differs"
                )
            if (
                lineage_payload["plan_start_at"]
                != previous_lineage_payload["plan_end_at"]
            ):
                raise FH1CadencePlanV01Error(
                    "plan-manifest lineage epoch boundary differs"
                )
            for field in _IDENTITY_FIELDS[1:]:
                if lineage_payload[field] != previous_lineage_payload[field]:
                    raise FH1CadencePlanV01Error(
                        f"plan-manifest lineage {field} drifted"
                    )
        ledger_identifier = str(lineage_payload["ledger_id"])
        if ledger_identifier in checked_lineage_ledgers:
            raise FH1CadencePlanV01Error("ledger ID recurs in the plan lineage")
        checked_lineage_ledgers.append(ledger_identifier)
        checked_lineage_manifests.append(bytes(lineage_raw))
        previous_lineage_raw = lineage_raw
        previous_lineage_payload = lineage_payload
    if checked_lineage_manifests[-1] != manifest.canonical_json_bytes():
        raise FH1CadencePlanV01Error(
            "plan-manifest lineage tail differs from current manifest"
        )
    assert type(slots_raw) is bytes
    return (
        manifest,
        slots_raw,
        windows,
        checked_semantic_artifacts,
        checked_suspension_artifacts,
        tuple(checked_lineage_ledgers),
        tuple(checked_lineage_manifests),
    )


def _issue_manifest(raw: bytes) -> FH1CadencePlanManifestV01:
    _validated_manifest_payload_bytes(raw)
    manifest = object.__new__(FH1CadencePlanManifestV01)
    object.__setattr__(manifest, "_canonical_bytes", bytes(raw))
    object.__setattr__(manifest, "_provenance", _MANIFEST_PROVENANCE)
    return manifest


def _validated_lineage_outer_bounds(raw_lineage: object) -> tuple[bytes, ...]:
    if type(raw_lineage) is not tuple or not raw_lineage:
        raise FH1CadencePlanV01Error("sealed plan-manifest lineage is absent")
    if len(raw_lineage) > MAX_CADENCE_PLAN_LINEAGE_EPOCHS:
        raise FH1CadencePlanV01Error("plan-manifest lineage exceeds its epoch cap")
    total_bytes = 0
    for raw in raw_lineage:
        if type(raw) is not bytes:
            raise TypeError("lineage plan manifest must have exact type bytes")
        total_bytes += len(raw)
        if total_bytes > MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES:
            raise FH1CadencePlanV01Error(
                "plan-manifest lineage exceeds its total-byte cap"
            )
    return raw_lineage


def _issue_bundle(
    manifest: FH1CadencePlanManifestV01,
    slots_raw: bytes,
    expected_windows: tuple[bytes, ...],
    semantic_artifacts: tuple[bytes, ...],
    suspension_reason_artifacts: tuple[tuple[str, bytes], ...],
    lineage_plan_manifest_bytes: tuple[bytes, ...],
) -> FH1CadencePlanBundleV01:
    checked_lineage = _validated_lineage_outer_bounds(
        lineage_plan_manifest_bytes
    )
    bundle = object.__new__(FH1CadencePlanBundleV01)
    object.__setattr__(bundle, "_manifest", manifest)
    object.__setattr__(bundle, "_slots_jsonl_bytes", bytes(slots_raw))
    object.__setattr__(
        bundle, "_expected_window_bytes", tuple(bytes(raw) for raw in expected_windows)
    )
    object.__setattr__(
        bundle,
        "_semantic_artifact_bytes",
        tuple(bytes(raw) for raw in semantic_artifacts),
    )
    object.__setattr__(
        bundle,
        "_suspension_reason_artifact_bytes",
        tuple((identifier, bytes(raw)) for identifier, raw in suspension_reason_artifacts),
    )
    object.__setattr__(
        bundle,
        "_lineage_plan_manifest_bytes",
        tuple(bytes(raw) for raw in checked_lineage),
    )
    object.__setattr__(bundle, "_provenance", _BUNDLE_PROVENANCE)
    _bundle_parts(bundle)
    return bundle


def load_fh1_cadence_plan_manifest_v01(raw: object) -> FH1CadencePlanManifestV01:
    """Load one manifest file; this alone is not a complete plan bundle.

    Semantic artifact preimages, planned slots, derived requested-window files,
    and predecessor lineage are mandatory in ``validate_fh1_cadence_plan_v01``.
    """

    if type(raw) is not bytes:
        raise TypeError("cadence-plan manifest bytes must have exact type bytes")
    return _issue_manifest(raw)


def load_fh1_requested_window_v01(raw: object) -> FH1RequestedWindowV01:
    """Load one complete canonical requested-window v0.1 file.

    The returned view preserves and revalidates the exact file bytes.  Loading
    proves neither plan membership, source-specific request semantics, nor
    request execution.
    """

    if type(raw) is not bytes:
        raise TypeError("requested-window file bytes must have exact type bytes")
    return _issue_requested_window(raw)


def load_fh1_cadence_planned_slots_v01_jsonl(
    raw: object,
    *,
    plan_manifest: FH1CadencePlanManifestV01,
    suspension_reason_artifact_file_bytes: object,
) -> tuple[Mapping[str, object], ...]:
    """Replay exact slots and every suspension-reason artifact preimage."""

    payload = _manifest_payload(plan_manifest)
    records, _ = _validate_slots_against_manifest(
        raw, payload, suspension_reason_artifact_file_bytes
    )
    return records


def _validated_slot_specs(
    slot_specs: object, *, expected_count: int
) -> tuple[dict[str, object], ...]:
    if type(slot_specs) is not tuple:
        raise TypeError("slot_specs must be an exact tuple of exact dictionaries")
    if len(slot_specs) != expected_count:
        raise FH1CadencePlanV01Error("slot_specs do not exactly materialize plan interval")
    checked: list[dict[str, object]] = []
    reason_artifact_by_id: dict[str, bytes] = {}
    for spec in slot_specs:
        if type(spec) is not dict:
            raise TypeError("each slot spec must have exact type dict")
        _check_exact_keys(spec, _SLOT_SPEC_KEYS, name="slot spec")
        checked_spec = dict(spec)
        _identifier(checked_spec["slot_id"], name="slot ID")
        disposition = checked_spec["slot_disposition"]
        if type(disposition) is not str or disposition not in _SLOT_DISPOSITIONS:
            raise FH1CadencePlanV01Error("slot disposition is unsupported")
        if disposition == "DUE":
            if (
                checked_spec["suspension_id"] is not None
                or checked_spec["suspension_reason_artifact_bytes"] is not None
            ):
                raise FH1CadencePlanV01Error("due slot spec carries suspension fields")
        else:
            identifier = _identifier(
                checked_spec["suspension_id"], name="suspension ID"
            )
            candidate = checked_spec["suspension_reason_artifact_bytes"]
            previous = reason_artifact_by_id.get(identifier)
            if previous is None:
                if len(reason_artifact_by_id) >= MAX_CADENCE_PLAN_SUSPENSION_INTERVALS:
                    raise FH1CadencePlanV01Error(
                        "suspension reason artifact cap exceeded"
                    )
                checked_reason = _semantic_artifact_bytes(
                    candidate, name="suspension reason artifact"
                )
                reason_artifact_by_id[identifier] = checked_reason
            else:
                if type(candidate) is not bytes:
                    raise TypeError(
                        "suspension reason artifact must have exact type bytes"
                    )
                if candidate != previous:
                    raise FH1CadencePlanV01Error(
                        "one suspension ID binds multiple reason artifacts"
                    )
                checked_reason = previous
            checked_spec["suspension_reason_artifact_bytes"] = checked_reason
        start = _timestamp(
            checked_spec["expected_window_start_at"], name="expected window start"
        )
        end = _timestamp(
            checked_spec["expected_window_end_at"], name="expected window end"
        )
        if start >= end:
            raise FH1CadencePlanV01Error("expected window must be non-empty")
        checked.append(checked_spec)
    return tuple(checked)


def _validate_epoch_predecessor(
    payload: dict[str, Any],
    previous_plan: object,
    current_slots_jsonl_bytes: object,
    current_manifest: FH1CadencePlanManifestV01,
) -> tuple[bytes, ...]:
    current_manifest_raw = current_manifest.canonical_json_bytes()
    if payload["plan_index"] == 0:
        if previous_plan is not None:
            raise FH1CadencePlanV01Error("genesis plan must not have a predecessor bundle")
        return _validated_lineage_outer_bounds((current_manifest_raw,))
    if type(previous_plan) is not FH1CadencePlanBundleV01:
        raise TypeError("successor plan requires exact previous plan bundle")
    (
        previous_manifest,
        previous_slots_raw,
        _,
        _,
        _,
        previous_lineage,
        previous_lineage_manifests,
    ) = _bundle_parts(previous_plan)
    # Once the preceding bundle is intact, the successor lineage extent is
    # known without decoding the successor's potentially large slot JSONL.
    if len(previous_lineage_manifests) >= MAX_CADENCE_PLAN_LINEAGE_EPOCHS:
        raise FH1CadencePlanV01Error("plan-manifest lineage exceeds its epoch cap")
    if (
        sum(len(raw) for raw in previous_lineage_manifests)
        + len(current_manifest_raw)
        > MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES
    ):
        raise FH1CadencePlanV01Error(
            "plan-manifest lineage exceeds its total-byte cap"
        )
    previous_payload = _manifest_payload(previous_manifest)
    expected_file_digest = _sha256(previous_manifest.canonical_json_bytes())
    if payload["previous_plan_manifest_file_sha256"] != expected_file_digest:
        raise FH1CadencePlanV01Error("previous plan full-file digest differs")
    if payload["plan_index"] != previous_payload["plan_index"] + 1:
        raise FH1CadencePlanV01Error("successor plan index is not contiguous")
    if payload["plan_start_at"] != previous_payload["plan_end_at"]:
        raise FH1CadencePlanV01Error("successor plan does not start at previous plan end")
    for field in _IDENTITY_FIELDS[1:]:
        if payload[field] != previous_payload[field]:
            raise FH1CadencePlanV01Error(
                f"successor {field} differs from its discovery-stream lineage"
            )
    if payload["ledger_id"] in previous_lineage:
        raise FH1CadencePlanV01Error(
            "successor plan must use a new lineage-unique ledger ID"
        )
    previous_slots = _parse_slots_jsonl(previous_slots_raw)
    current_slots = _parse_slots_jsonl(current_slots_jsonl_bytes)
    previous_window_start = _timestamp(
        previous_slots[-1][1]["expected_window_start_at"],
        name="previous epoch tail expected-window start",
    )
    previous_window_end = _timestamp(
        previous_slots[-1][1]["expected_window_end_at"],
        name="previous epoch tail expected-window end",
    )
    current_window_start = _timestamp(
        current_slots[0][1]["expected_window_start_at"],
        name="successor genesis expected-window start",
    )
    current_window_end = _timestamp(
        current_slots[0][1]["expected_window_end_at"],
        name="successor genesis expected-window end",
    )
    _derived_expected_window_relation(
        previous_window_start,
        previous_window_end,
        current_window_start,
        current_window_end,
        name="successor cross-epoch",
    )
    return (*previous_lineage_manifests, current_manifest_raw)


def build_fh1_cadence_plan_v01(
    slot_specs: object,
    *,
    plan_id: str,
    ledger_id: str,
    source_id: str,
    city_id: str,
    source_registration_artifact_bytes: bytes,
    query_artifact_bytes: bytes,
    poll_interval_artifact_bytes: bytes,
    plan_start_at: str,
    plan_end_at: str,
    cadence_microseconds: int,
    early_start_tolerance_microseconds: int,
    late_start_tolerance_microseconds: int,
    completion_deadline_microseconds: int,
    retry_policy_artifact_bytes: bytes,
    requested_window_policy_artifact_bytes: bytes,
    anchor_validation_policy_artifact_bytes: bytes,
    declared_frozen_at: str,
    previous_plan: FH1CadencePlanBundleV01 | None = None,
) -> FH1CadencePlanBundleV01:
    """Mechanically build and seal one bounded plan epoch.

    ``slot_id`` and expected-window boundaries are explicit prespecified inputs.
    All scheduled timestamps, window relations, overlap durations, expected-window
    complete files/digests, predecessor links, endpoint digests, and plan counts are
    derived here.  External anchoring remains outside this function.
    """

    checked_plan_id = _identifier(plan_id, name="plan ID")
    previous_snapshot: tuple[object, ...] | None = None
    if previous_plan is not None:
        if type(previous_plan) is not FH1CadencePlanBundleV01:
            raise TypeError("previous_plan must have exact plan-bundle type or be None")
        previous_snapshot = _bundle_parts(previous_plan)
        previous_lineage_manifests = previous_snapshot[6]
        assert type(previous_lineage_manifests) is tuple
        if len(previous_lineage_manifests) >= MAX_CADENCE_PLAN_LINEAGE_EPOCHS:
            raise FH1CadencePlanV01Error(
                "plan-manifest lineage exceeds its epoch cap"
            )
        if (
            sum(len(raw) for raw in previous_lineage_manifests)
            >= MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES
        ):
            raise FH1CadencePlanV01Error(
                "plan-manifest lineage exceeds its total-byte cap"
            )
    semantic_artifacts = (
        _semantic_artifact_bytes(
            source_registration_artifact_bytes,
            name="source registration artifact",
        ),
        _semantic_artifact_bytes(query_artifact_bytes, name="query artifact"),
        _semantic_artifact_bytes(
            poll_interval_artifact_bytes, name="poll-interval artifact"
        ),
        _semantic_artifact_bytes(
            retry_policy_artifact_bytes, name="retry-policy artifact"
        ),
        _semantic_artifact_bytes(
            requested_window_policy_artifact_bytes,
            name="requested-window-policy artifact",
        ),
        _semantic_artifact_bytes(
            anchor_validation_policy_artifact_bytes,
            name="anchor-validation-policy artifact",
        ),
    )
    checked_identity = (
        _identifier(ledger_id, name="ledger ID"),
        _identifier(source_id, name="source ID"),
        _identifier(city_id, name="city ID"),
        _sha256(semantic_artifacts[0]),
        _sha256(semantic_artifacts[1]),
        _sha256(semantic_artifacts[2]),
    )
    start = _timestamp(plan_start_at, name="plan start")
    end = _timestamp(plan_end_at, name="plan end")
    cadence = _exact_int(cadence_microseconds, name="cadence", minimum=1)
    early = _exact_int(
        early_start_tolerance_microseconds, name="early tolerance"
    )
    late = _exact_int(late_start_tolerance_microseconds, name="late tolerance")
    deadline = _exact_int(
        completion_deadline_microseconds, name="completion deadline", minimum=1
    )
    if late > deadline:
        raise FH1CadencePlanV01Error("late-start tolerance exceeds completion deadline")
    slot_count = _required_slot_count(start, end, cadence)
    if previous_plan is None:
        plan_index = 0
        previous_plan_digest = GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256
    else:
        assert previous_snapshot is not None
        (
            previous_manifest,
            _,
            _,
            _,
            _,
            previous_lineage_ledgers,
            previous_lineage_manifests,
        ) = previous_snapshot
        previous_payload = _manifest_payload(previous_manifest)
        if plan_start_at != previous_payload["plan_end_at"]:
            raise FH1CadencePlanV01Error(
                "successor plan must start at previous plan end"
            )
        for field, value in zip(
            _IDENTITY_FIELDS[1:], checked_identity[1:], strict=True
        ):
            if value != previous_payload[field]:
                raise FH1CadencePlanV01Error(
                    f"successor {field} differs from its discovery-stream lineage"
                )
        if ledger_id in previous_lineage_ledgers:
            raise FH1CadencePlanV01Error(
                "successor plan must use a new lineage-unique ledger ID"
            )
        plan_index = int(previous_payload["plan_index"]) + 1
        if plan_index > MAX_EXACT_INTEGER:
            raise FH1CadencePlanV01Error("plan index exceeds exact bounds")
        previous_plan_digest = _sha256(previous_manifest.canonical_json_bytes())

    specs = _validated_slot_specs(slot_specs, expected_count=slot_count)
    checked_retry = _sha256(semantic_artifacts[3])
    checked_window_policy = _sha256(semantic_artifacts[4])
    checked_anchor_policy = _sha256(semantic_artifacts[5])
    _timestamp(declared_frozen_at, name="declared freeze time")

    suspension_artifact_by_id: dict[str, bytes] = {}
    for spec in specs:
        if spec["slot_disposition"] == "PREDECLARED_SUSPENSION":
            identifier = str(spec["suspension_id"])
            raw_reason = spec["suspension_reason_artifact_bytes"]
            assert type(raw_reason) is bytes
            existing = suspension_artifact_by_id.get(identifier)
            if existing is not None and existing != raw_reason:
                raise FH1CadencePlanV01Error(
                    "one suspension ID binds multiple reason artifacts"
                )
            suspension_artifact_by_id[identifier] = raw_reason
    suspension_artifacts = tuple(sorted(suspension_artifact_by_id.items()))

    plan_base: dict[str, object] = {
        "requested_window_artifact_schema_version": REQUESTED_WINDOW_V01_SCHEMA_VERSION,
        "plan_id": checked_plan_id,
        "source_id": checked_identity[1],
        "city_id": checked_identity[2],
        "query_sha256": checked_identity[4],
    }
    slot_lines: list[bytes] = []
    expected_windows: list[bytes] = []
    previous_slot_digest = GENESIS_PREVIOUS_SLOT_FILE_SHA256
    previous_window_start: datetime | None = None
    previous_window_end: datetime | None = None
    for position, spec in enumerate(specs):
        due = _add_microseconds(start, position * cadence, name="slot due time")
        window_start = _timestamp(spec["expected_window_start_at"], name="expected window start")
        window_end = _timestamp(spec["expected_window_end_at"], name="expected window end")
        if position == 0:
            relation = "GENESIS"
            overlap = 0
        else:
            assert previous_window_start is not None
            assert previous_window_end is not None
            relation, overlap = _derived_expected_window_relation(
                previous_window_start,
                previous_window_end,
                window_start,
                window_end,
                name="frozen adjacent",
            )
        slot_body: dict[str, object] = {
            "schema_version": CADENCE_PLANNED_SLOT_V01_SCHEMA_VERSION,
            "plan_id": checked_plan_id,
            "slot_id": spec["slot_id"],
            "slot_index": position,
            "previous_slot_file_sha256": previous_slot_digest,
            "due_at": _timestamp_text(due, name="slot due time"),
            "earliest_start_at": _timestamp_text(
                _add_microseconds(due, -early, name="slot earliest start"),
                name="slot earliest start",
            ),
            "latest_on_time_start_at": _timestamp_text(
                _add_microseconds(due, late, name="slot latest start"),
                name="slot latest start",
            ),
            "completion_deadline_at": _timestamp_text(
                _add_microseconds(due, deadline, name="slot completion deadline"),
                name="slot completion deadline",
            ),
            "slot_disposition": spec["slot_disposition"],
            "suspension_id": spec["suspension_id"],
            "suspension_reason_sha256": (
                None
                if spec["suspension_reason_artifact_bytes"] is None
                else _sha256(spec["suspension_reason_artifact_bytes"])
            ),
            "expected_window_start_at": spec["expected_window_start_at"],
            "expected_window_end_at": spec["expected_window_end_at"],
            "expected_previous_window_relation": relation,
            "expected_overlap_microseconds": overlap,
        }
        window_raw = _requested_window_bytes(plan_base, slot_body)
        slot_body["expected_requested_window_file_sha256"] = _sha256(window_raw)
        slot_body["slot_body_sha256"] = _sha256(
            _canonical_json_bytes(
                slot_body,
                maximum=MAX_CADENCE_PLANNED_SLOT_BYTES,
                name="planned-slot body",
            )
        )
        slot_raw = _canonical_json_bytes(
            slot_body,
            maximum=MAX_CADENCE_PLANNED_SLOT_BYTES,
            name="planned-slot record",
        )
        _validated_slot_payload_bytes(slot_raw)
        slot_lines.append(slot_raw)
        expected_windows.append(window_raw)
        previous_slot_digest = _sha256(slot_raw)
        previous_window_start = window_start
        previous_window_end = window_end

    slots_raw = b"".join(slot_lines)
    if len(slots_raw) > MAX_CADENCE_PLANNED_SLOTS_JSONL_BYTES:
        raise FH1CadencePlanV01Error("planned-slot JSONL exceeds its byte cap")
    manifest_body: dict[str, object] = {
        "schema_version": CADENCE_PLAN_MANIFEST_V01_SCHEMA_VERSION,
        "receipt_schema_version": RECEIPT_SCHEMA_VERSION,
        "segment_manifest_schema_version": SEGMENT_MANIFEST_SCHEMA_VERSION,
        "corpus_cut_manifest_schema_version": CORPUS_CUT_MANIFEST_SCHEMA_VERSION,
        "segment_manifest_index_schema_version": SEGMENT_MANIFEST_INDEX_SCHEMA_VERSION,
        "planned_slot_schema_version": CADENCE_PLANNED_SLOT_V01_SCHEMA_VERSION,
        "requested_window_artifact_schema_version": REQUESTED_WINDOW_V01_SCHEMA_VERSION,
        "transport_manifest_schema_version": TRANSPORT_MANIFEST_SCHEMA_VERSION,
        "artifact_index_schema_version": CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION,
        "slot_outcome_schema_version": CADENCE_SLOT_OUTCOME_V01_SCHEMA_VERSION,
        "reconciliation_manifest_schema_version": (
            CADENCE_RECONCILIATION_MANIFEST_V01_SCHEMA_VERSION
        ),
        "anchor_validation_report_schema_version": (
            EXTERNAL_ANCHOR_VALIDATION_REPORT_V01_SCHEMA_VERSION
        ),
        "anchor_validation_policy_sha256": checked_anchor_policy,
        "plan_id": checked_plan_id,
        "plan_index": plan_index,
        "previous_plan_manifest_file_sha256": previous_plan_digest,
        "ledger_id": checked_identity[0],
        "source_id": checked_identity[1],
        "city_id": checked_identity[2],
        "source_registration_sha256": checked_identity[3],
        "query_sha256": checked_identity[4],
        "poll_interval_sha256": checked_identity[5],
        "plan_start_at": plan_start_at,
        "plan_end_at": plan_end_at,
        "cadence_microseconds": cadence,
        "early_start_tolerance_microseconds": early,
        "late_start_tolerance_microseconds": late,
        "completion_deadline_microseconds": deadline,
        "expected_max_recorded_attempts_per_slot": EXPECTED_MAX_RECORDED_ATTEMPTS_PER_SLOT,
        "retry_policy_sha256": checked_retry,
        "requested_window_policy_sha256": checked_window_policy,
        "slot_count": len(slot_lines),
        "slots_jsonl_byte_count": len(slots_raw),
        "slots_jsonl_sha256": _sha256(slots_raw),
        "genesis_slot_file_sha256": _sha256(slot_lines[0]),
        "tail_slot_file_sha256": _sha256(slot_lines[-1]),
        "declared_frozen_at": declared_frozen_at,
    }
    manifest_body["plan_manifest_body_sha256"] = _sha256(
        _canonical_json_bytes(
            manifest_body,
            maximum=MAX_CADENCE_PLAN_MANIFEST_BYTES,
            name="cadence-plan body",
        )
    )
    manifest = _issue_manifest(
        _canonical_json_bytes(
            manifest_body,
            maximum=MAX_CADENCE_PLAN_MANIFEST_BYTES,
            name="cadence-plan manifest",
        )
    )
    lineage = _validate_epoch_predecessor(
        _manifest_payload(manifest), previous_plan, slots_raw, manifest
    )
    bundle = _issue_bundle(
        manifest,
        slots_raw,
        tuple(expected_windows),
        semantic_artifacts,
        suspension_artifacts,
        lineage,
    )
    return bundle


def validate_fh1_cadence_plan_v01(
    planned_slots_jsonl_bytes: object,
    *,
    expected_manifest: FH1CadencePlanManifestV01,
    source_registration_artifact_bytes: bytes,
    query_artifact_bytes: bytes,
    poll_interval_artifact_bytes: bytes,
    retry_policy_artifact_bytes: bytes,
    requested_window_policy_artifact_bytes: bytes,
    anchor_validation_policy_artifact_bytes: bytes,
    suspension_reason_artifact_file_bytes: object,
    previous_plan: FH1CadencePlanBundleV01 | None = None,
) -> FH1CadencePlanBundleV01:
    """Replay semantic preimages, slots, windows, and epoch predecessor."""

    payload = _manifest_payload(expected_manifest)
    # A successor cap is knowable from its intact previous bundle and current
    # bounded manifest.  Check it before semantic preimages or a potentially
    # 1 GiB current planned-slot JSONL are replayed.
    lineage = _validate_epoch_predecessor(
        payload,
        previous_plan,
        planned_slots_jsonl_bytes,
        expected_manifest,
    )
    semantic_artifacts = _validated_plan_semantic_artifacts(
        payload,
        (
            source_registration_artifact_bytes,
            query_artifact_bytes,
            poll_interval_artifact_bytes,
            retry_policy_artifact_bytes,
            requested_window_policy_artifact_bytes,
            anchor_validation_policy_artifact_bytes,
        ),
    )
    suspension_artifacts = _validated_suspension_reason_artifacts(
        suspension_reason_artifact_file_bytes
    )
    records, expected_windows = _validate_slots_against_manifest(
        planned_slots_jsonl_bytes, payload, suspension_artifacts
    )
    assert type(planned_slots_jsonl_bytes) is bytes
    if len(records) != len(expected_windows):
        raise FH1CadencePlanV01Error("planned-slot/window replay count differs")
    return _issue_bundle(
        expected_manifest,
        planned_slots_jsonl_bytes,
        expected_windows,
        semantic_artifacts,
        suspension_artifacts,
        lineage,
    )


def validate_fh1_cadence_plan_corpus_cut_bridge_v01(
    plan: FH1CadencePlanBundleV01,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
) -> corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
    """Validate the structural plan-to-corpus-cut bridge only.

    Success establishes equality of exact local bytes, full-file plan digest,
    six identity fields, and the registered v0.2/v0.3/v0.1 compatibility tuple.
    It makes no external-anchor, acquisition-completeness, or prospective-timing
    claim.  Empty and non-empty corpus cuts follow the same comparison path.
    """

    manifest, _, _, _, _, _, _ = _bundle_parts(plan)
    plan_payload = _manifest_payload(manifest)
    if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact v0.1 corpus-cut bundle type")
    try:
        cut_manifest = corpus_cut.manifest
        # Accessing both properties replays factory provenance, exact manifest,
        # canonical index bytes, endpoints, and zero/nonzero aggregate rules.
        cut_raw = cut_manifest.canonical_json_bytes()
        _index_raw = corpus_cut.segment_manifest_index_jsonl_bytes
    except corpus_cut_v01.DiscoveryPollCorpusCutV01Error as exc:
        raise FH1CadencePlanV01Error("corpus-cut bundle is not intact") from exc
    cut_payload = json.loads(cut_raw)
    expected_plan_file_digest = _sha256(manifest.canonical_json_bytes())
    if cut_payload["plan_id"] != plan_payload["plan_id"]:
        raise FH1CadencePlanV01Error("corpus cut belongs to another plan")
    if cut_payload["plan_manifest_file_sha256"] != expected_plan_file_digest:
        raise FH1CadencePlanV01Error("corpus cut does not bind the complete plan file")
    for field in _IDENTITY_FIELDS:
        if cut_payload[field] != plan_payload[field]:
            raise FH1CadencePlanV01Error(f"corpus-cut {field} differs from plan")
    for field in _SCHEMA_BRIDGE_FIELDS:
        cut_field = field
        if field == "corpus_cut_manifest_schema_version":
            observed = cut_payload["schema_version"]
        else:
            observed = cut_payload[cut_field]
        if observed != plan_payload[field]:
            raise FH1CadencePlanV01Error(f"corpus-cut {field} differs from plan")
    return corpus_cut


def fh1_cadence_corpus_cut_reaches_final_deadline_v01(
    plan: FH1CadencePlanBundleV01,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
) -> bool:
    """Return only the local declared-cut versus final-deadline relation.

    ``True`` is necessary for a qualifying corpus-cut anchor report but is not
    evidence that the cut was retained, externally anchored, or complete.
    """

    validated_cut = validate_fh1_cadence_plan_corpus_cut_bridge_v01(plan, corpus_cut)
    _, slots_raw, _, _, _, _, _ = _bundle_parts(plan)
    slots = _parse_slots_jsonl(slots_raw)
    final_deadline = _timestamp(
        slots[-1][1]["completion_deadline_at"], name="final completion deadline"
    )
    cut_payload = json.loads(validated_cut.manifest.canonical_json_bytes())
    cut_at = _timestamp(cut_payload["corpus_cut_at"], name="corpus cut time")
    return cut_at >= final_deadline


__all__ = [
    "CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION",
    "CADENCE_PLAN_MANIFEST_V01_SCHEMA_VERSION",
    "CADENCE_PLANNED_SLOT_V01_SCHEMA_VERSION",
    "CADENCE_RECONCILIATION_MANIFEST_V01_SCHEMA_VERSION",
    "CADENCE_SLOT_OUTCOME_V01_SCHEMA_VERSION",
    "CORPUS_CUT_MANIFEST_SCHEMA_VERSION",
    "EXPECTED_MAX_RECORDED_ATTEMPTS_PER_SLOT",
    "EXTERNAL_ANCHOR_VALIDATION_REPORT_V01_SCHEMA_VERSION",
    "GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256",
    "GENESIS_PREVIOUS_SLOT_FILE_SHA256",
    "MAX_CADENCE_PLAN_MANIFEST_BYTES",
    "MAX_CADENCE_PLAN_LINEAGE_EPOCHS",
    "MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES",
    "MAX_CADENCE_PLAN_SLOTS",
    "MAX_CADENCE_PLAN_SUSPENSION_INTERVALS",
    "MAX_CADENCE_PLANNED_SLOT_BYTES",
    "MAX_CADENCE_PLANNED_SLOTS_JSONL_BYTES",
    "MAX_REQUESTED_WINDOW_BYTES",
    "MAX_SEMANTIC_ARTIFACT_BYTES",
    "RECEIPT_SCHEMA_VERSION",
    "REQUESTED_WINDOW_V01_SCHEMA_VERSION",
    "SEGMENT_MANIFEST_INDEX_SCHEMA_VERSION",
    "SEGMENT_MANIFEST_SCHEMA_VERSION",
    "TRANSPORT_MANIFEST_SCHEMA_VERSION",
    "FH1CadencePlanBundleV01",
    "FH1CadencePlanManifestV01",
    "FH1RequestedWindowV01",
    "FH1CadencePlanV01Error",
    "build_fh1_cadence_plan_v01",
    "fh1_cadence_corpus_cut_reaches_final_deadline_v01",
    "load_fh1_cadence_plan_manifest_v01",
    "load_fh1_cadence_planned_slots_v01_jsonl",
    "load_fh1_requested_window_v01",
    "validate_fh1_cadence_plan_corpus_cut_bridge_v01",
    "validate_fh1_cadence_plan_v01",
]
