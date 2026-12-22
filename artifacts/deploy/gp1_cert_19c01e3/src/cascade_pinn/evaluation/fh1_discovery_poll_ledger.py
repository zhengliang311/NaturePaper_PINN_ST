"""Bounded, non-authorizing receipts for prospective F-H1 discovery polls.

This module records exact response-body-bundle-byte digests and acquisition
metadata; the body binding does not include HTTP headers, whose status code is
recorded separately.  Page boundaries and header evidence belong in the bound
transport/page manifest.  This module
does not access a source, establish census completeness, classify an event,
authorize source use, or create a scientific cohort.  External digests bind
bytes that must be retained and verified elsewhere; they do not prove those
bytes' meaning, provenance, licence, or correctness.  ``started_at`` is when the
collector begins an attempt, ``completed_at`` is when source interaction and
the response byte stream have ended, and ``retrieved_at`` is a caller-declared
time when that closed byte snapshot and its metadata became locally available.
``ledger_observed_at`` is sampled by the append utility after it reads the
response and before publication.  It records that utility's local system clock;
neither it nor ``clock_provenance_sha256`` proves clock synchronization or an
upstream availability time.

A hash chain detects internal deletion, insertion, and reordering.  The
``poll_interval_sha256`` field only binds an external schedule specification,
while ``requested_window_sha256`` independently binds a caller-retained window
artifact for each attempt.  Neither proves that the source honored the request,
that windows cover without gaps, or that cadence was fixed.  Genesis identity
fields are self-declared unless the expected identity and empty-ledger anchor
were retained externally before first append; this module cannot prove when
those artifacts were frozen.  Detecting removal or replacement of a complete
suffix additionally requires a separately
retained manifest from ``build_discovery_poll_ledger_manifest``.  The validator
cannot distinguish a coherent rollback or replacement of both files;
authoritative manifest retention remains external.

Receipts are sequenced by nondecreasing caller-declared attempt start time.
Attempts may overlap; the chain does not require one response to finish before
the next scheduled attempt starts.  Append-observation time, rather than
response completion or retrieval time, is required not to regress across the
published sequence.

The append utility does not parse response bodies.  Status, HTTP code, complete
page count, schema-parsed row count, pagination completeness, schema relation,
and upstream clock metadata are caller declarations committed for later replay.
``transport_manifest_sha256`` binds a caller-retained canonical artifact that
should enumerate page order, per-page status/body digests, cursors, and selected
headers; this module neither defines that artifact's internal schema nor proves
the declarations from it.
Manifest status counts only summarize those declarations; ``SUCCESS_ROWS`` is
not an eligible-event count, an event classification, or a verified discovery.

The implementation is a bounded single-segment pilot foundation, not a
production continuous collector.  Each append intentionally performs work
linear in the current segment's receipts/bytes by replaying and replacing the
complete JSONL generation; repeated append therefore has cumulative quadratic
work and write amplification.  The 100,000-receipt cap applies to one segment,
not to a study.  Production acquisition
requires separately specified epoch rotation, cross-epoch anchors, incremental
validation, and cadence-specific long-duration testing before any prospective
sampling claim.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

DISCOVERY_POLL_RECEIPT_SCHEMA_VERSION: Final = "FH1-DISCOVERY-POLL-RECEIPT-v0.1"
DISCOVERY_POLL_LEDGER_MANIFEST_SCHEMA_VERSION: Final = (
    "FH1-DISCOVERY-POLL-LEDGER-MANIFEST-v0.1"
)
GENESIS_PREVIOUS_RECEIPT_SHA256: Final = "0" * 64

MAX_POLL_RECEIPTS_PER_SEGMENT: Final = 100_000
# Compatibility alias.  Internal bounds use the explicit per-segment name.
MAX_POLL_RECEIPTS: Final = MAX_POLL_RECEIPTS_PER_SEGMENT
MAX_RECEIPT_CANONICAL_BYTES: Final = 64 * 1024
MAX_MANIFEST_CANONICAL_BYTES: Final = 64 * 1024
MAX_LEDGER_JSONL_BYTES: Final = 256 * 1024 * 1024
MAX_RAW_RESPONSE_BYTES: Final = 256 * 1024 * 1024
MAX_PAGES_PER_POLL: Final = 1_000_000
MAX_ROWS_PER_POLL: Final = 100_000_000

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_RECEIPT_PROVENANCE = object()
_MANIFEST_PROVENANCE = object()


class DiscoveryPollLedgerError(ValueError):
    """Raised when a poll receipt or anchored ledger cannot be replayed exactly."""


class DiscoveryPollStatus(StrEnum):
    """Mutually exclusive result of one polling attempt.

    ``page_count`` counts completely acquired pages.  ``row_count`` counts rows
    parsed under the expected schema, including rows parsed before a later
    schema-drift diagnosis; rows on every non-success receipt remain excluded
    from scientific sampling regardless of this count.
    ``pagination_complete`` means byte acquisition for every intended page or
    cursor completed; it is independent of schema interpretation and is not
    merely completion of one HTTP exchange.  Every non-success state is
    non-sample evidence and contributes neither an event nor a zero-event
    conclusion.

    Priority is mechanical: complete conforming enumeration is a success; any
    partial progress followed by incompleteness is ``TRUNCATED`` regardless of
    the terminal HTTP code (and may carry schema ``DRIFT``); schema drift with
    no progress, or after complete page enumeration, is ``SCHEMA_CHANGE``; a
    completely acquired 2xx enumeration whose parser cannot establish schema
    conformance is ``PARSE_FAILURE``; only zero-progress transport attempts
    fall to access, request-rejection, or outage.
    """

    SUCCESS_ROWS = "SUCCESS_ROWS"
    SUCCESS_ZERO = "SUCCESS_ZERO"
    OUTAGE = "OUTAGE"
    TRUNCATED = "TRUNCATED"
    SCHEMA_CHANGE = "SCHEMA_CHANGE"
    PARSE_FAILURE = "PARSE_FAILURE"
    ACCESS_DENIED = "ACCESS_DENIED"
    REQUEST_REJECTED = "REQUEST_REJECTED"

    def __bool__(self) -> bool:
        raise TypeError("DiscoveryPollStatus has no implicit truth value")


class SourceClockRelation(StrEnum):
    """Recorded relation of the source-reported update and caller retrieval clocks."""

    UNAVAILABLE = "UNAVAILABLE"
    NOT_AFTER_RETRIEVED = "NOT_AFTER_RETRIEVED"
    AFTER_RETRIEVED = "AFTER_RETRIEVED"

    def __bool__(self) -> bool:
        raise TypeError("SourceClockRelation has no implicit truth value")


class SchemaConformance(StrEnum):
    """Caller-declared relation of a complete body to the expected source schema."""

    CONFORMS = "CONFORMS"
    DRIFT = "DRIFT"
    UNKNOWN = "UNKNOWN"

    def __bool__(self) -> bool:
        raise TypeError("SchemaConformance has no implicit truth value")


_RECEIPT_KEYS: Final = {
    "city_id",
    "clock_provenance_sha256",
    "completed_at",
    "failure_detail_sha256",
    "http_status_code",
    "ledger_id",
    "ledger_observed_at",
    "page_count",
    "parser_sha256",
    "poll_interval_sha256",
    "poll_sequence",
    "previous_receipt_sha256",
    "query_sha256",
    "requested_window_sha256",
    "raw_response_byte_count",
    "raw_response_sha256",
    "receipt_sha256",
    "pagination_complete",
    "retrieved_at",
    "row_count",
    "schema_version",
    "schema_conformance",
    "source_id",
    "source_clock_relation",
    "source_registration_sha256",
    "source_schema_sha256",
    "source_updated_at",
    "started_at",
    "status",
    "transport_manifest_sha256",
}

_MANIFEST_KEYS: Final = {
    "city_id",
    "first_ledger_observed_at",
    "first_requested_window_sha256",
    "first_sequence",
    "first_started_at",
    "first_transport_manifest_sha256",
    "genesis_previous_receipt_sha256",
    "genesis_receipt_sha256",
    "last_completed_at",
    "last_ledger_observed_at",
    "last_retrieved_at",
    "last_requested_window_sha256",
    "last_sequence",
    "last_transport_manifest_sha256",
    "ledger_id",
    "ledger_jsonl_byte_count",
    "ledger_jsonl_sha256",
    "manifest_sha256",
    "poll_interval_sha256",
    "query_sha256",
    "receipt_count",
    "schema_version",
    "source_id",
    "source_registration_sha256",
    "status_counts",
    "tail_receipt_sha256",
}


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(payload: object, *, maximum: int, name: str) -> bytes:
    try:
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
    except (TypeError, ValueError) as exc:
        raise DiscoveryPollLedgerError(f"{name} is not finite JSON") from exc
    if len(raw) > maximum:
        raise DiscoveryPollLedgerError(f"{name} exceeds its canonical byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for key, value in pairs:
        if key in payload:
            raise DiscoveryPollLedgerError(f"duplicate JSON key {key!r}")
        payload[key] = value
    return payload


def _reject_json_constant(value: str) -> object:
    raise DiscoveryPollLedgerError(f"non-finite JSON constant {value!r} is forbidden")


def _strict_json_object(raw: object, *, maximum: int, name: str) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError(f"{name} must be exact bytes")
    if not raw or len(raw) > maximum:
        raise DiscoveryPollLedgerError(f"{name} is empty or exceeds its byte cap")
    if b"\r" in raw or not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise DiscoveryPollLedgerError(f"{name} must be one LF-terminated JSON object")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, DiscoveryPollLedgerError):
            raise
        raise DiscoveryPollLedgerError(f"{name} is invalid JSON") from exc
    if type(value) is not dict:
        raise DiscoveryPollLedgerError(f"{name} root must be an exact object")
    if _canonical_json_bytes(value, maximum=maximum, name=name) != raw:
        raise DiscoveryPollLedgerError(f"{name} is not canonical JSON")
    return value


def _exact_keys(value: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        raise DiscoveryPollLedgerError(f"{name} has an unexpected schema")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise DiscoveryPollLedgerError(f"{name} is not a safe identifier")
    return value


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise DiscoveryPollLedgerError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _exact_int(
    value: object,
    *,
    name: str,
    minimum: int = 0,
    maximum: int,
) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if value < minimum or value > maximum:
        raise DiscoveryPollLedgerError(f"{name} is outside its allowed bounds")
    return value


def _aware_utc(value: object, *, name: str) -> datetime:
    if type(value) is not datetime:
        raise TypeError(f"{name} must be an exact datetime")
    if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
        raise DiscoveryPollLedgerError(f"{name} must be timezone-aware UTC")
    return value.astimezone(UTC)


def _time_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def parse_discovery_poll_utc_timestamp(value: object, *, name: str) -> datetime:
    """Parse the one accepted microsecond-resolution UTC representation."""

    if type(value) is not str or not value.endswith("Z"):
        raise DiscoveryPollLedgerError(f"{name} is not a canonical UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise DiscoveryPollLedgerError(f"{name} is not a canonical UTC timestamp") from exc
    parsed = _aware_utc(parsed, name=name)
    if _time_text(parsed) != value:
        raise DiscoveryPollLedgerError(f"{name} is not a canonical UTC timestamp")
    return parsed


def _optional_digest(value: object, *, name: str) -> str | None:
    if value is None:
        return None
    return _sha256_hex(value, name=name)


def _optional_time(value: object, *, name: str) -> datetime | None:
    if value is None:
        return None
    return parse_discovery_poll_utc_timestamp(value, name=name)


def _checked_status(value: object) -> DiscoveryPollStatus:
    if type(value) is not str:
        raise TypeError("poll status must be an exact string")
    try:
        return DiscoveryPollStatus(value)
    except ValueError as exc:
        raise DiscoveryPollLedgerError("poll status is not allowlisted") from exc


def _checked_http_status(value: object) -> int | None:
    if value is None:
        return None
    return _exact_int(value, name="HTTP status code", minimum=100, maximum=599)


def _validate_status_constraints(payload: dict[str, Any]) -> None:
    status = _checked_status(payload["status"])
    http_status = _checked_http_status(payload["http_status_code"])
    page_count = _exact_int(
        payload["page_count"],
        name="page count",
        maximum=MAX_PAGES_PER_POLL,
    )
    row_count = _exact_int(
        payload["row_count"],
        name="row count",
        maximum=MAX_ROWS_PER_POLL,
    )
    pagination_complete = payload["pagination_complete"]
    if type(pagination_complete) is not bool:
        raise TypeError("pagination_complete must be an exact boolean")
    raw_byte_count = _exact_int(
        payload["raw_response_byte_count"],
        name="raw response byte count",
        maximum=MAX_RAW_RESPONSE_BYTES,
    )
    failure = _optional_digest(payload["failure_detail_sha256"], name="failure detail digest")
    schema_value = payload["schema_conformance"]
    if type(schema_value) is not str:
        raise TypeError("schema conformance must be an exact string")
    try:
        schema_conformance = SchemaConformance(schema_value)
    except ValueError as exc:
        raise DiscoveryPollLedgerError("schema conformance is not allowlisted") from exc

    if status is DiscoveryPollStatus.SUCCESS_ROWS:
        valid = (
            http_status is not None
            and 200 <= http_status <= 299
            and http_status != 204
            and page_count >= 1
            and row_count >= 1
            and pagination_complete
            and raw_byte_count >= 1
            and failure is None
            and schema_conformance is SchemaConformance.CONFORMS
        )
    elif status is DiscoveryPollStatus.SUCCESS_ZERO:
        empty_204 = http_status == 204 and page_count == 0 and raw_byte_count == 0
        paged_zero = (
            http_status is not None
            and 200 <= http_status <= 299
            and http_status != 204
            and page_count >= 1
            and raw_byte_count >= 1
        )
        valid = (
            (empty_204 or paged_zero)
            and row_count == 0
            and pagination_complete
            and failure is None
            and schema_conformance is SchemaConformance.CONFORMS
        )
    elif status is DiscoveryPollStatus.OUTAGE:
        valid_http = (
            http_status is None
            or http_status in {408, 429}
            or (500 <= http_status <= 599)
        )
        valid = (
            valid_http
            and page_count == 0
            and row_count == 0
            and not pagination_complete
            and failure is not None
            and schema_conformance is SchemaConformance.UNKNOWN
        )
    elif status is DiscoveryPollStatus.TRUNCATED:
        successful_http = http_status is not None and 200 <= http_status <= 299
        completed_progress = page_count >= 1 or row_count >= 1
        partial_success_evidence = completed_progress or (
            successful_http and schema_conformance is SchemaConformance.UNKNOWN
        )
        valid = (
            partial_success_evidence
            and not pagination_complete
            and (raw_byte_count >= 1 or (successful_http and page_count == row_count == 0))
            and failure is not None
            and schema_conformance in {SchemaConformance.UNKNOWN, SchemaConformance.DRIFT}
        )
    elif status is DiscoveryPollStatus.SCHEMA_CHANGE:
        valid = (
            http_status is not None
            and 200 <= http_status <= 299
            and failure is not None
            and schema_conformance is SchemaConformance.DRIFT
            and (
                (pagination_complete and page_count >= 1)
                or (not pagination_complete and page_count == row_count == 0)
            )
            and (row_count == 0 or page_count >= 1)
            and raw_byte_count >= 1
        )
    elif status is DiscoveryPollStatus.PARSE_FAILURE:
        complete_non_204 = (
            http_status is not None
            and 200 <= http_status <= 299
            and http_status != 204
            and page_count >= 1
        )
        unexpected_empty_204 = (
            http_status == 204
            and page_count == 0
            and row_count == 0
            and raw_byte_count == 0
        )
        valid = (
            (complete_non_204 or unexpected_empty_204)
            and pagination_complete
            and (raw_byte_count >= 1 or row_count == 0)
            and failure is not None
            and schema_conformance is SchemaConformance.UNKNOWN
        )
    elif status is DiscoveryPollStatus.ACCESS_DENIED:
        valid = (
            http_status in {401, 403}
            and page_count == 0
            and row_count == 0
            and not pagination_complete
            and failure is not None
            and schema_conformance is SchemaConformance.UNKNOWN
        )
    else:
        valid_http = (
            http_status is not None
            and (
                300 <= http_status <= 399
                or (
                    400 <= http_status <= 499
                    and http_status not in {401, 403, 408, 429}
                )
            )
        )
        valid = (
            valid_http
            and page_count == 0
            and row_count == 0
            and not pagination_complete
            and failure is not None
            and schema_conformance is SchemaConformance.UNKNOWN
        )
    if not valid:
        raise DiscoveryPollLedgerError(f"{status.value} fields are contradictory")


def _validated_receipt_payload_bytes(raw: bytes) -> dict[str, Any]:
    payload = _strict_json_object(
        raw,
        maximum=MAX_RECEIPT_CANONICAL_BYTES,
        name="discovery poll receipt",
    )
    _exact_keys(payload, _RECEIPT_KEYS, name="discovery poll receipt")
    if payload["schema_version"] != DISCOVERY_POLL_RECEIPT_SCHEMA_VERSION:
        raise DiscoveryPollLedgerError("discovery poll receipt schema version differs")
    _identifier(payload["ledger_id"], name="ledger ID")
    _identifier(payload["source_id"], name="source ID")
    _identifier(payload["city_id"], name="city ID")
    _sha256_hex(
        payload["source_registration_sha256"],
        name="source registration digest",
    )
    sequence = _exact_int(
        payload["poll_sequence"],
        name="poll sequence",
        maximum=MAX_POLL_RECEIPTS_PER_SEGMENT - 1,
    )
    previous = _sha256_hex(
        payload["previous_receipt_sha256"],
        name="previous receipt digest",
    )
    if (sequence == 0) != (previous == GENESIS_PREVIOUS_RECEIPT_SHA256):
        raise DiscoveryPollLedgerError("genesis marker and poll sequence disagree")
    _sha256_hex(payload["query_sha256"], name="query digest")
    _sha256_hex(payload["poll_interval_sha256"], name="poll interval digest")
    _sha256_hex(payload["requested_window_sha256"], name="requested window digest")
    started = parse_discovery_poll_utc_timestamp(payload["started_at"], name="started_at")
    completed = parse_discovery_poll_utc_timestamp(payload["completed_at"], name="completed_at")
    retrieved = parse_discovery_poll_utc_timestamp(payload["retrieved_at"], name="retrieved_at")
    observed_at = parse_discovery_poll_utc_timestamp(
        payload["ledger_observed_at"], name="ledger_observed_at"
    )
    if not started <= completed <= retrieved <= observed_at:
        raise DiscoveryPollLedgerError("poll clocks are out of order")
    source_updated = _optional_time(payload["source_updated_at"], name="source_updated_at")
    relation_value = payload["source_clock_relation"]
    if type(relation_value) is not str:
        raise TypeError("source clock relation must be an exact string")
    try:
        relation = SourceClockRelation(relation_value)
    except ValueError as exc:
        raise DiscoveryPollLedgerError("source clock relation is not allowlisted") from exc
    expected_relation = (
        SourceClockRelation.UNAVAILABLE
        if source_updated is None
        else (
            SourceClockRelation.NOT_AFTER_RETRIEVED
            if source_updated <= retrieved
            else SourceClockRelation.AFTER_RETRIEVED
        )
    )
    if relation is not expected_relation:
        raise DiscoveryPollLedgerError("source clock relation differs from recorded clocks")
    _sha256_hex(payload["raw_response_sha256"], name="raw response digest")
    _sha256_hex(payload["source_schema_sha256"], name="source schema digest")
    _sha256_hex(payload["parser_sha256"], name="parser digest")
    _sha256_hex(payload["clock_provenance_sha256"], name="clock provenance digest")
    _sha256_hex(payload["transport_manifest_sha256"], name="transport manifest digest")
    _validate_status_constraints(payload)

    observed = _sha256_hex(payload["receipt_sha256"], name="receipt self-hash")
    body = dict(payload)
    del body["receipt_sha256"]
    expected = _sha256(
        _canonical_json_bytes(
            body,
            maximum=MAX_RECEIPT_CANONICAL_BYTES,
            name="discovery poll receipt body",
        )
    )
    if observed != expected:
        raise DiscoveryPollLedgerError("discovery poll receipt self-hash differs")
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class DiscoveryPollReceipt(_FactoryArtifact):
    """Factory-issued immutable view of one canonical receipt line."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _receipt_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def receipt_sha256(self) -> str:
        return str(_receipt_payload(self)["receipt_sha256"])

    @property
    def poll_sequence(self) -> int:
        return int(_receipt_payload(self)["poll_sequence"])

    @property
    def previous_receipt_sha256(self) -> str:
        return str(_receipt_payload(self)["previous_receipt_sha256"])

    @property
    def ledger_id(self) -> str:
        return str(_receipt_payload(self)["ledger_id"])

    @property
    def source_id(self) -> str:
        return str(_receipt_payload(self)["source_id"])

    @property
    def city_id(self) -> str:
        return str(_receipt_payload(self)["city_id"])

    @property
    def source_registration_sha256(self) -> str:
        return str(_receipt_payload(self)["source_registration_sha256"])

    @property
    def source_clock_relation(self) -> SourceClockRelation:
        return SourceClockRelation(str(_receipt_payload(self)["source_clock_relation"]))

    @property
    def query_sha256(self) -> str:
        return str(_receipt_payload(self)["query_sha256"])

    @property
    def poll_interval_sha256(self) -> str:
        return str(_receipt_payload(self)["poll_interval_sha256"])

    @property
    def requested_window_sha256(self) -> str:
        return str(_receipt_payload(self)["requested_window_sha256"])

    @property
    def transport_manifest_sha256(self) -> str:
        return str(_receipt_payload(self)["transport_manifest_sha256"])

    @property
    def status(self) -> DiscoveryPollStatus:
        return DiscoveryPollStatus(str(_receipt_payload(self)["status"]))

    @property
    def schema_conformance(self) -> SchemaConformance:
        return SchemaConformance(str(_receipt_payload(self)["schema_conformance"]))

    @property
    def started_at(self) -> datetime:
        return parse_discovery_poll_utc_timestamp(
            _receipt_payload(self)["started_at"], name="started_at"
        )

    @property
    def completed_at(self) -> datetime:
        return parse_discovery_poll_utc_timestamp(
            _receipt_payload(self)["completed_at"], name="completed_at"
        )

    @property
    def retrieved_at(self) -> datetime:
        return parse_discovery_poll_utc_timestamp(
            _receipt_payload(self)["retrieved_at"], name="retrieved_at"
        )

    @property
    def ledger_observed_at(self) -> datetime:
        return parse_discovery_poll_utc_timestamp(
            _receipt_payload(self)["ledger_observed_at"], name="ledger_observed_at"
        )

    @property
    def raw_response_binding(self) -> MappingProxyType[str, int | str]:
        payload = _receipt_payload(self)
        return MappingProxyType(
            {
                "byte_count": int(payload["raw_response_byte_count"]),
                "sha256": str(payload["raw_response_sha256"]),
            }
        )


def _receipt_payload(receipt: object) -> dict[str, Any]:
    if type(receipt) is not DiscoveryPollReceipt:
        raise TypeError("receipt must have exact type DiscoveryPollReceipt")
    if getattr(receipt, "_provenance", None) is not _RECEIPT_PROVENANCE:
        raise DiscoveryPollLedgerError("receipt was not factory-issued")
    raw = getattr(receipt, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise DiscoveryPollLedgerError("receipt sealed bytes are absent")
    return _validated_receipt_payload_bytes(raw)


def load_discovery_poll_receipt(raw: object) -> DiscoveryPollReceipt:
    """Load one exact canonical, self-hashing receipt line."""

    if type(raw) is not bytes:
        raise TypeError("receipt bytes must have exact type bytes")
    _validated_receipt_payload_bytes(raw)
    receipt = object.__new__(DiscoveryPollReceipt)
    object.__setattr__(receipt, "_canonical_bytes", bytes(raw))
    object.__setattr__(receipt, "_provenance", _RECEIPT_PROVENANCE)
    return receipt


def build_discovery_poll_receipt(
    *,
    ledger_id: str,
    source_id: str,
    city_id: str,
    source_registration_sha256: str,
    poll_sequence: int,
    previous_receipt_sha256: str,
    query_sha256: str,
    poll_interval_sha256: str,
    requested_window_sha256: str,
    started_at: datetime,
    completed_at: datetime,
    retrieved_at: datetime,
    ledger_observed_at: datetime,
    source_updated_at: datetime | None,
    status: DiscoveryPollStatus,
    http_status_code: int | None,
    page_count: int,
    row_count: int,
    pagination_complete: bool,
    raw_response_bytes: bytes,
    source_schema_sha256: str,
    schema_conformance: SchemaConformance,
    parser_sha256: str,
    clock_provenance_sha256: str,
    transport_manifest_sha256: str,
    failure_detail_sha256: str | None,
) -> DiscoveryPollReceipt:
    """Issue one receipt that commits exact local response bytes and metadata."""

    if type(raw_response_bytes) is not bytes:
        raise TypeError("raw_response_bytes must have exact type bytes")
    if len(raw_response_bytes) > MAX_RAW_RESPONSE_BYTES:
        raise DiscoveryPollLedgerError("raw response exceeds its byte cap")
    if type(status) is not DiscoveryPollStatus:
        raise TypeError("status must have exact type DiscoveryPollStatus")
    if type(schema_conformance) is not SchemaConformance:
        raise TypeError("schema_conformance must have exact type SchemaConformance")
    started = _aware_utc(started_at, name="started_at")
    completed = _aware_utc(completed_at, name="completed_at")
    retrieved = _aware_utc(retrieved_at, name="retrieved_at")
    observed_at = _aware_utc(ledger_observed_at, name="ledger_observed_at")
    source_updated = (
        None
        if source_updated_at is None
        else _aware_utc(source_updated_at, name="source_updated_at")
    )
    source_clock_relation = (
        SourceClockRelation.UNAVAILABLE
        if source_updated is None
        else (
            SourceClockRelation.NOT_AFTER_RETRIEVED
            if source_updated <= retrieved
            else SourceClockRelation.AFTER_RETRIEVED
        )
    )
    body: dict[str, Any] = {
        "city_id": _identifier(city_id, name="city ID"),
        "clock_provenance_sha256": _sha256_hex(
            clock_provenance_sha256, name="clock provenance digest"
        ),
        "completed_at": _time_text(completed),
        "failure_detail_sha256": _optional_digest(
            failure_detail_sha256, name="failure detail digest"
        ),
        "http_status_code": http_status_code,
        "ledger_id": _identifier(ledger_id, name="ledger ID"),
        "ledger_observed_at": _time_text(observed_at),
        "page_count": page_count,
        "parser_sha256": _sha256_hex(parser_sha256, name="parser digest"),
        "poll_interval_sha256": _sha256_hex(
            poll_interval_sha256, name="poll interval digest"
        ),
        "poll_sequence": poll_sequence,
        "previous_receipt_sha256": _sha256_hex(
            previous_receipt_sha256, name="previous receipt digest"
        ),
        "query_sha256": _sha256_hex(query_sha256, name="query digest"),
        "requested_window_sha256": _sha256_hex(
            requested_window_sha256, name="requested window digest"
        ),
        "raw_response_byte_count": len(raw_response_bytes),
        "raw_response_sha256": _sha256(raw_response_bytes),
        "pagination_complete": pagination_complete,
        "retrieved_at": _time_text(retrieved),
        "row_count": row_count,
        "schema_version": DISCOVERY_POLL_RECEIPT_SCHEMA_VERSION,
        "schema_conformance": schema_conformance.value,
        "source_id": _identifier(source_id, name="source ID"),
        "source_clock_relation": source_clock_relation.value,
        "source_registration_sha256": _sha256_hex(
            source_registration_sha256, name="source registration digest"
        ),
        "source_schema_sha256": _sha256_hex(
            source_schema_sha256, name="source schema digest"
        ),
        "source_updated_at": None if source_updated is None else _time_text(source_updated),
        "started_at": _time_text(started),
        "status": status.value,
        "transport_manifest_sha256": _sha256_hex(
            transport_manifest_sha256, name="transport manifest digest"
        ),
    }
    body["receipt_sha256"] = _sha256(
        _canonical_json_bytes(
            body,
            maximum=MAX_RECEIPT_CANONICAL_BYTES,
            name="discovery poll receipt body",
        )
    )
    raw = _canonical_json_bytes(
        body,
        maximum=MAX_RECEIPT_CANONICAL_BYTES,
        name="discovery poll receipt",
    )
    return load_discovery_poll_receipt(raw)


def validate_discovery_poll_raw_response(
    receipt: DiscoveryPollReceipt, raw_response_bytes: object
) -> None:
    """Verify an exact local response-byte witness against a receipt binding."""

    payload = _receipt_payload(receipt)
    if type(raw_response_bytes) is not bytes:
        raise TypeError("raw response witness must have exact type bytes")
    if len(raw_response_bytes) > MAX_RAW_RESPONSE_BYTES:
        raise DiscoveryPollLedgerError("raw response witness exceeds its byte cap")
    if (
        len(raw_response_bytes) != payload["raw_response_byte_count"]
        or _sha256(raw_response_bytes) != payload["raw_response_sha256"]
    ):
        raise DiscoveryPollLedgerError("raw response witness differs from its receipt")


def load_unanchored_discovery_poll_ledger_jsonl(raw: object) -> tuple[DiscoveryPollReceipt, ...]:
    """Replay internal chain consistency without claiming suffix completeness.

    Call :func:`validate_discovery_poll_ledger_jsonl` with a separately retained
    manifest whenever tail completeness or branch identity matters.
    """

    if type(raw) is not bytes:
        raise TypeError("ledger JSONL must have exact type bytes")
    if len(raw) > MAX_LEDGER_JSONL_BYTES:
        raise DiscoveryPollLedgerError("ledger JSONL exceeds its byte cap")
    if not raw:
        return ()
    if b"\r" in raw or not raw.endswith(b"\n"):
        raise DiscoveryPollLedgerError("ledger JSONL must use exact LF-terminated records")
    lines = raw.splitlines(keepends=True)
    if len(lines) > MAX_POLL_RECEIPTS_PER_SEGMENT:
        raise DiscoveryPollLedgerError("ledger segment receipt count exceeds its cap")

    receipts: list[DiscoveryPollReceipt] = []
    seen_hashes: set[str] = set()
    fixed_identity: tuple[str, str, str, str, str, str] | None = None
    previous: DiscoveryPollReceipt | None = None
    for expected_sequence, line in enumerate(lines):
        if not line or len(line) > MAX_RECEIPT_CANONICAL_BYTES:
            raise DiscoveryPollLedgerError("ledger contains an empty or oversized receipt")
        receipt = load_discovery_poll_receipt(line)
        identity = (
            receipt.ledger_id,
            receipt.source_id,
            receipt.city_id,
            receipt.source_registration_sha256,
            receipt.query_sha256,
            receipt.poll_interval_sha256,
        )
        if fixed_identity is None:
            fixed_identity = identity
        elif identity != fixed_identity:
            raise DiscoveryPollLedgerError("fixed ledger/query/interval identity drifted")
        if receipt.poll_sequence != expected_sequence:
            raise DiscoveryPollLedgerError("poll sequence is not contiguous from genesis")
        expected_previous = (
            GENESIS_PREVIOUS_RECEIPT_SHA256
            if previous is None
            else previous.receipt_sha256
        )
        if receipt.previous_receipt_sha256 != expected_previous:
            raise DiscoveryPollLedgerError("previous receipt link differs")
        if receipt.receipt_sha256 in seen_hashes:
            raise DiscoveryPollLedgerError("duplicate receipt self-hash")
        if previous is not None:
            if receipt.started_at < previous.started_at:
                raise DiscoveryPollLedgerError("attempt start clock regressed across the chain")
            if receipt.ledger_observed_at < previous.ledger_observed_at:
                raise DiscoveryPollLedgerError(
                    "ledger observation clock regressed across the chain"
                )
        seen_hashes.add(receipt.receipt_sha256)
        receipts.append(receipt)
        previous = receipt
    if b"".join(item.canonical_json_bytes() for item in receipts) != raw:
        raise DiscoveryPollLedgerError("ledger JSONL differs from exact receipt bytes")
    return tuple(receipts)


def _manifest_body_from_ledger(
    raw: bytes, receipts: tuple[DiscoveryPollReceipt, ...]
) -> dict[str, Any]:
    if receipts:
        first = receipts[0]
        last = receipts[-1]
        ledger_id: str | None = first.ledger_id
        source_id: str | None = first.source_id
        city_id: str | None = first.city_id
        source_registration_sha256: str | None = first.source_registration_sha256
        query_sha256: str | None = first.query_sha256
        interval_sha256: str | None = first.poll_interval_sha256
        first_sequence: int | None = 0
        last_sequence: int | None = last.poll_sequence
        genesis_sha256: str | None = first.receipt_sha256
        tail_sha256: str | None = last.receipt_sha256
        first_started: str | None = _time_text(first.started_at)
        first_observed: str | None = _time_text(first.ledger_observed_at)
        first_window_sha256: str | None = first.requested_window_sha256
        first_transport_sha256: str | None = first.transport_manifest_sha256
        last_completed: str | None = _time_text(last.completed_at)
        last_observed: str | None = _time_text(last.ledger_observed_at)
        last_retrieved: str | None = _time_text(last.retrieved_at)
        last_window_sha256: str | None = last.requested_window_sha256
        last_transport_sha256: str | None = last.transport_manifest_sha256
    else:
        ledger_id = None
        source_id = None
        city_id = None
        source_registration_sha256 = None
        query_sha256 = None
        interval_sha256 = None
        first_sequence = None
        last_sequence = None
        genesis_sha256 = None
        tail_sha256 = None
        first_started = None
        first_observed = None
        first_window_sha256 = None
        first_transport_sha256 = None
        last_completed = None
        last_observed = None
        last_retrieved = None
        last_window_sha256 = None
        last_transport_sha256 = None
    counts = {status.value: 0 for status in DiscoveryPollStatus}
    for receipt in receipts:
        counts[receipt.status.value] += 1
    return {
        "city_id": city_id,
        "first_ledger_observed_at": first_observed,
        "first_requested_window_sha256": first_window_sha256,
        "first_sequence": first_sequence,
        "first_started_at": first_started,
        "first_transport_manifest_sha256": first_transport_sha256,
        "genesis_previous_receipt_sha256": GENESIS_PREVIOUS_RECEIPT_SHA256,
        "genesis_receipt_sha256": genesis_sha256,
        "last_completed_at": last_completed,
        "last_ledger_observed_at": last_observed,
        "last_retrieved_at": last_retrieved,
        "last_requested_window_sha256": last_window_sha256,
        "last_sequence": last_sequence,
        "last_transport_manifest_sha256": last_transport_sha256,
        "ledger_id": ledger_id,
        "ledger_jsonl_byte_count": len(raw),
        "ledger_jsonl_sha256": _sha256(raw),
        "poll_interval_sha256": interval_sha256,
        "query_sha256": query_sha256,
        "receipt_count": len(receipts),
        "schema_version": DISCOVERY_POLL_LEDGER_MANIFEST_SCHEMA_VERSION,
        "source_id": source_id,
        "source_registration_sha256": source_registration_sha256,
        "status_counts": counts,
        "tail_receipt_sha256": tail_sha256,
    }


class DiscoveryPollLedgerManifest(_FactoryArtifact):
    """External byte-consistency anchor for one exact pilot-segment generation.

    Status counts summarize caller declarations only; they are not verified
    source-page, event, or eligible-cohort counts.  ``last_*`` clock and digest
    fields describe the tail-sequence receipt; when attempts overlap, they are
    not temporal maxima over the segment.
    """

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _manifest_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def manifest_sha256(self) -> str:
        return str(_manifest_payload(self)["manifest_sha256"])

    @property
    def receipt_count(self) -> int:
        return int(_manifest_payload(self)["receipt_count"])

    @property
    def tail_receipt_sha256(self) -> str | None:
        value = _manifest_payload(self)["tail_receipt_sha256"]
        return None if value is None else str(value)


def _validated_manifest_payload_bytes(raw: bytes) -> dict[str, Any]:
    payload = _strict_json_object(
        raw,
        maximum=MAX_MANIFEST_CANONICAL_BYTES,
        name="discovery poll ledger manifest",
    )
    _exact_keys(payload, _MANIFEST_KEYS, name="discovery poll ledger manifest")
    if payload["schema_version"] != DISCOVERY_POLL_LEDGER_MANIFEST_SCHEMA_VERSION:
        raise DiscoveryPollLedgerError("ledger manifest schema version differs")
    count = _exact_int(
        payload["receipt_count"],
        name="manifest receipt count",
        maximum=MAX_POLL_RECEIPTS_PER_SEGMENT,
    )
    _exact_int(
        payload["ledger_jsonl_byte_count"],
        name="manifest ledger byte count",
        maximum=MAX_LEDGER_JSONL_BYTES,
    )
    _sha256_hex(payload["ledger_jsonl_sha256"], name="manifest ledger digest")
    if payload["genesis_previous_receipt_sha256"] != GENESIS_PREVIOUS_RECEIPT_SHA256:
        raise DiscoveryPollLedgerError("manifest genesis marker differs")

    counts = _exact_keys(
        payload["status_counts"],
        {status.value for status in DiscoveryPollStatus},
        name="manifest status counts",
    )
    checked_counts = [
        _exact_int(value, name=f"{key} count", maximum=MAX_POLL_RECEIPTS_PER_SEGMENT)
        for key, value in counts.items()
    ]
    if sum(checked_counts) != count:
        raise DiscoveryPollLedgerError("manifest status counts do not sum to receipt count")

    nullable_identity = (
        "ledger_id",
        "source_id",
        "city_id",
        "source_registration_sha256",
        "query_sha256",
        "poll_interval_sha256",
        "first_sequence",
        "last_sequence",
        "genesis_receipt_sha256",
        "tail_receipt_sha256",
        "first_ledger_observed_at",
        "first_requested_window_sha256",
        "first_started_at",
        "first_transport_manifest_sha256",
        "last_completed_at",
        "last_ledger_observed_at",
        "last_retrieved_at",
        "last_requested_window_sha256",
        "last_transport_manifest_sha256",
    )
    if count == 0:
        if any(payload[name] is not None for name in nullable_identity):
            raise DiscoveryPollLedgerError("empty manifest contains non-empty chain fields")
    else:
        _identifier(payload["ledger_id"], name="manifest ledger ID")
        _identifier(payload["source_id"], name="manifest source ID")
        _identifier(payload["city_id"], name="manifest city ID")
        _sha256_hex(
            payload["source_registration_sha256"],
            name="manifest source registration digest",
        )
        _sha256_hex(payload["query_sha256"], name="manifest query digest")
        _sha256_hex(payload["poll_interval_sha256"], name="manifest interval digest")
        first_sequence = _exact_int(
            payload["first_sequence"],
            name="manifest first sequence",
            maximum=MAX_POLL_RECEIPTS_PER_SEGMENT - 1,
        )
        last_sequence = _exact_int(
            payload["last_sequence"],
            name="manifest last sequence",
            maximum=MAX_POLL_RECEIPTS_PER_SEGMENT - 1,
        )
        if first_sequence != 0 or last_sequence != count - 1:
            raise DiscoveryPollLedgerError("manifest sequence extent differs from count")
        _sha256_hex(payload["genesis_receipt_sha256"], name="manifest genesis digest")
        _sha256_hex(payload["tail_receipt_sha256"], name="manifest tail digest")
        first_started = parse_discovery_poll_utc_timestamp(
            payload["first_started_at"], name="manifest first_started_at"
        )
        first_observed = parse_discovery_poll_utc_timestamp(
            payload["first_ledger_observed_at"], name="manifest first_ledger_observed_at"
        )
        _sha256_hex(
            payload["first_requested_window_sha256"],
            name="manifest first requested window digest",
        )
        _sha256_hex(
            payload["first_transport_manifest_sha256"],
            name="manifest first transport manifest digest",
        )
        last_completed = parse_discovery_poll_utc_timestamp(
            payload["last_completed_at"], name="manifest last_completed_at"
        )
        last_retrieved = parse_discovery_poll_utc_timestamp(
            payload["last_retrieved_at"], name="manifest last_retrieved_at"
        )
        last_observed = parse_discovery_poll_utc_timestamp(
            payload["last_ledger_observed_at"], name="manifest last_ledger_observed_at"
        )
        _sha256_hex(
            payload["last_requested_window_sha256"],
            name="manifest last requested window digest",
        )
        _sha256_hex(
            payload["last_transport_manifest_sha256"],
            name="manifest last transport manifest digest",
        )
        if not first_started <= last_completed <= last_retrieved <= last_observed:
            raise DiscoveryPollLedgerError("manifest clocks are out of order")
        if first_observed > last_observed:
            raise DiscoveryPollLedgerError("manifest observation clock regressed")

    observed = _sha256_hex(payload["manifest_sha256"], name="manifest self-hash")
    body = dict(payload)
    del body["manifest_sha256"]
    expected = _sha256(
        _canonical_json_bytes(
            body,
            maximum=MAX_MANIFEST_CANONICAL_BYTES,
            name="discovery poll ledger manifest body",
        )
    )
    if observed != expected:
        raise DiscoveryPollLedgerError("ledger manifest self-hash differs")
    return payload


def _manifest_payload(manifest: object) -> dict[str, Any]:
    if type(manifest) is not DiscoveryPollLedgerManifest:
        raise TypeError("manifest must have exact type DiscoveryPollLedgerManifest")
    if getattr(manifest, "_provenance", None) is not _MANIFEST_PROVENANCE:
        raise DiscoveryPollLedgerError("manifest was not factory-issued")
    raw = getattr(manifest, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise DiscoveryPollLedgerError("manifest sealed bytes are absent")
    return _validated_manifest_payload_bytes(raw)


def load_discovery_poll_ledger_manifest(raw: object) -> DiscoveryPollLedgerManifest:
    """Load one exact canonical, self-hashing ledger manifest."""

    if type(raw) is not bytes:
        raise TypeError("manifest bytes must have exact type bytes")
    _validated_manifest_payload_bytes(raw)
    manifest = object.__new__(DiscoveryPollLedgerManifest)
    object.__setattr__(manifest, "_canonical_bytes", bytes(raw))
    object.__setattr__(manifest, "_provenance", _MANIFEST_PROVENANCE)
    return manifest


def build_discovery_poll_ledger_manifest(raw: object) -> DiscoveryPollLedgerManifest:
    """Build an exact external consistency anchor for one JSONL generation."""

    if type(raw) is not bytes:
        raise TypeError("ledger JSONL must have exact type bytes")
    receipts = load_unanchored_discovery_poll_ledger_jsonl(raw)
    body = _manifest_body_from_ledger(raw, receipts)
    body["manifest_sha256"] = _sha256(
        _canonical_json_bytes(
            body,
            maximum=MAX_MANIFEST_CANONICAL_BYTES,
            name="discovery poll ledger manifest body",
        )
    )
    canonical = _canonical_json_bytes(
        body,
        maximum=MAX_MANIFEST_CANONICAL_BYTES,
        name="discovery poll ledger manifest",
    )
    return load_discovery_poll_ledger_manifest(canonical)


def validate_discovery_poll_ledger_jsonl(
    raw: object,
    *,
    expected_manifest: DiscoveryPollLedgerManifest,
) -> tuple[DiscoveryPollReceipt, ...]:
    """Replay a ledger against a separately retained exact manifest anchor."""

    _manifest_payload(expected_manifest)
    if type(raw) is not bytes:
        raise TypeError("ledger JSONL must have exact type bytes")
    receipts = load_unanchored_discovery_poll_ledger_jsonl(raw)
    regenerated = build_discovery_poll_ledger_manifest(raw)
    if regenerated.canonical_json_bytes() != expected_manifest.canonical_json_bytes():
        raise DiscoveryPollLedgerError("ledger differs from its external manifest anchor")
    return receipts


__all__ = [
    "DISCOVERY_POLL_LEDGER_MANIFEST_SCHEMA_VERSION",
    "DISCOVERY_POLL_RECEIPT_SCHEMA_VERSION",
    "GENESIS_PREVIOUS_RECEIPT_SHA256",
    "MAX_LEDGER_JSONL_BYTES",
    "MAX_MANIFEST_CANONICAL_BYTES",
    "MAX_PAGES_PER_POLL",
    "MAX_POLL_RECEIPTS",
    "MAX_POLL_RECEIPTS_PER_SEGMENT",
    "MAX_RAW_RESPONSE_BYTES",
    "MAX_RECEIPT_CANONICAL_BYTES",
    "MAX_ROWS_PER_POLL",
    "DiscoveryPollLedgerError",
    "DiscoveryPollLedgerManifest",
    "DiscoveryPollReceipt",
    "DiscoveryPollStatus",
    "SourceClockRelation",
    "SchemaConformance",
    "build_discovery_poll_ledger_manifest",
    "build_discovery_poll_receipt",
    "load_discovery_poll_ledger_manifest",
    "load_discovery_poll_receipt",
    "load_unanchored_discovery_poll_ledger_jsonl",
    "parse_discovery_poll_utc_timestamp",
    "validate_discovery_poll_ledger_jsonl",
    "validate_discovery_poll_raw_response",
]
