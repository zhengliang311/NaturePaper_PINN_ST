"""Canonical structural evidence for one F-H1 discovery-poll transport attempt.

This bounded v0.1 format separates five evidence layers: physical exchanges,
logical pages, retry decisions, completed pages, and parser-accepted pages.
The raw-response bundle is defined exactly as the direct concatenation, in
``exchange_sequence`` order, of every exchange's
``TRANSFER_DECODED_ENTITY_BEFORE_CONTENT_DECODING`` bytes.  Failed, retried,
redirect, partial, empty, and absent bodies therefore remain visible.  Exchange
offsets must cover that bundle without gaps or overlaps.

The parser-input bundle is a different witness: content-decoded parser bytes
for completed logical pages, concatenated in completed-page/page order.  Its
offsets, lengths, and hashes are verified independently.  This generic module
does not prove the source-specific transformation from captured exchange bytes
to parser input, pagination closure, schema conformance, or row counts.

Request evidence has an exact secret-safe schema: no URL, raw header, cookie,
credential, token, or secret digest field is accepted.  Header evidence is
limited to allowlisted names and digests of externally retained, frozen,
redacted artifacts.  The validator cannot inspect a digest's preimage and thus
cannot itself prove that an external artifact was correctly redacted.
``locator_sha256`` fields must bind public or frozen-redacted locator artifacts;
sensitive opaque cursors require an externally managed keyed commitment rather
than a raw digest.  ``credential_epoch_id`` is an opaque research epoch label,
not a provider credential or account identifier.  Repeated allowlisted header
field-lines are retained as separate, same-name, zero-based occurrences.

All status, completion, acceptance, and pagination-closure statements remain
caller declarations bound for replay.  Passing this validator does not contact
or authorize a source, create a cohort, establish census completeness, verify
an event, authorize a production success, or contribute a scientific sample.
Every non-success status has ``sample_contribution=NONE``.  ``SUCCESS_ZERO``
means only a declared structurally conforming query returned zero accepted
rows; it does not mean zero incidents or zero supply-loss events.

Logical-page order is an evidence order, not a universal serialization rule:
cross-page exchange overlap remains permitted for declared parallel transports.
Within one page, retry and redirect edges are causally clock-ordered.  Whether
cross-page overlap is valid for a source is left to its future policy validator.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta
from typing import Any, Final

from . import fh1_discovery_poll_ledger as poll_ledger

TRANSPORT_PAGE_MANIFEST_SCHEMA_VERSION: Final = "FH1-TRANSPORT-PAGE-MANIFEST-v0.1"
RAW_BUNDLE_CAPTURE_LAYER: Final = (
    "TRANSFER_DECODED_ENTITY_BEFORE_CONTENT_DECODING"
)
PARSER_INPUT_LAYER: Final = (
    "CONTENT_DECODED_COMPLETED_LOGICAL_PAGE_BYTES_IN_PAGE_SEQUENCE"
)

MAX_TRANSPORT_MANIFEST_CANONICAL_BYTES: Final = 16 * 1024 * 1024
MAX_EXCHANGES_PER_ATTEMPT: Final = 1_000
MAX_LOGICAL_PAGES_PER_ATTEMPT: Final = 1_000
MAX_HEADER_EVIDENCE_PER_EXCHANGE: Final = 64
MAX_RETRIES_PER_ATTEMPT: Final = 1_000
MAX_COMPLETED_PAGES_PER_ATTEMPT: Final = 1_000
MAX_ACCEPTED_PAGES_PER_ATTEMPT: Final = 1_000
MAX_TIMEOUT_MILLISECONDS: Final = 3_600_000

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_MANIFEST_PROVENANCE = object()

_PAGINATION_MODES: Final = {
    "SINGLE_PAGE",
    "OFFSET",
    "PAGE_NUMBER",
    "CURSOR",
    "LINK_HEADER",
    "SOURCE_SPECIFIC",
}
_SAMPLE_CONTRIBUTIONS: Final = {
    "NONE",
    "STRUCTURAL_ROWS_ONLY",
    "STRUCTURAL_ZERO_ROWS_ONLY",
}
_HTTP_METHODS: Final = {"GET", "POST"}
_AUTHENTICATION_CLASSES: Final = {
    "NONE",
    "API_KEY",
    "OAUTH2",
    "MUTUAL_TLS",
    "SIGNED_REQUEST",
    "OTHER_DECLARED",
}
_EXCHANGE_OUTCOMES: Final = {
    "HTTP_RESPONSE",
    "TRANSPORT_FAILURE",
    "TIMEOUT",
    "CANCELLED",
}
_BODY_STATES: Final = {
    "TRANSFER_COMPLETE_NONEMPTY",
    "TRANSFER_COMPLETE_EMPTY",
    "TRANSFER_PARTIAL",
    "TRANSFER_ABSENT",
}
_RETRY_REASONS: Final = {
    "HTTP_STATUS",
    "TRANSPORT_FAILURE",
    "TIMEOUT",
    "PARTIAL_TRANSFER",
    "CANCELLED",
}
_CLOSURE_STATES: Final = {
    "DECLARED_COMPLETE",
    "DECLARED_INCOMPLETE",
    "DECLARED_NOT_EVALUABLE",
}
_CLOSURE_EVIDENCE_CLASSES: Final = {
    "SINGLE_PAGE_TERMINUS",
    "NO_NEXT_LOCATOR",
    "SOURCE_SPECIFIC_TERMINUS",
    "INCOMPLETE_WITH_NEXT_LOCATOR",
    "INCOMPLETE_WITHOUT_NEXT_LOCATOR",
    "NOT_EVALUABLE_WITH_NEXT_LOCATOR",
    "NOT_EVALUABLE_WITHOUT_NEXT_LOCATOR",
}
_ALLOWED_HEADER_NAMES: Final = {
    "age",
    "cache-control",
    "content-encoding",
    "content-length",
    "content-type",
    "date",
    "etag",
    "last-modified",
    "link",
    "location",
    "retry-after",
    "transfer-encoding",
    "x-ratelimit-limit",
    "x-ratelimit-remaining",
    "x-ratelimit-reset",
    "x-request-id",
}

_REQUEST_WITNESS_KEYS: Final = {
    "authentication_class",
    "body_semantics_sha256",
    "content_negotiation_sha256",
    "credential_epoch_id",
    "endpoint_id",
    "locator_sha256",
    "method",
    "path_template_sha256",
    "public_query_sha256",
    "requested_window_sha256",
    "timeout_milliseconds",
}
_HEADER_EVIDENCE_KEYS: Final = {
    "name",
    "occurrence_index",
    "redacted_artifact_sha256",
}
_EXCHANGE_KEYS: Final = {
    "body_state",
    "ended_at",
    "exchange_id",
    "exchange_sequence",
    "header_evidence",
    "http_status_code",
    "logical_page_id",
    "outcome",
    "raw_body_byte_count",
    "raw_body_offset",
    "raw_body_sha256",
    "redirect_decision_sha256",
    "redirected_from_exchange_id",
    "request_witness",
    "started_at",
    "transport_failure_sha256",
}
_LOGICAL_PAGE_KEYS: Final = {
    "exchange_ids",
    "logical_page_id",
    "logical_page_sequence",
    "predecessor_logical_page_id",
    "predecessor_transition_sha256",
    "request_locator_sha256",
    "schema_parsed_row_count",
    "terminal_exchange_id",
}
_RETRY_EDGE_KEYS: Final = {
    "decision_artifact_sha256",
    "from_exchange_id",
    "reason",
    "retry_id",
    "retry_sequence",
    "scheduled_delay_milliseconds",
    "to_exchange_id",
}
_COMPLETED_PAGE_KEYS: Final = {
    "completed_page_id",
    "completion_sequence",
    "completion_witness_sha256",
    "logical_page_id",
    "parser_input_byte_count",
    "parser_input_offset",
    "parser_input_sha256",
    "schema_parsed_row_count",
    "terminal_exchange_id",
}
_ACCEPTED_PAGE_KEYS: Final = {
    "acceptance_sequence",
    "acceptance_witness_sha256",
    "accepted_page_id",
    "accepted_row_count",
    "completed_page_id",
}
_PAGINATION_CLOSURE_KEYS: Final = {
    "closure_evidence_class",
    "closure_evidence_sha256",
    "closure_state",
    "next_locator_sha256",
    "terminal_logical_page_id",
}

_MANIFEST_KEYS: Final = {
    "accepted_page_count",
    "accepted_pages",
    "accepted_row_count",
    "city_id",
    "clock_provenance_sha256",
    "collector_sha256",
    "completed_at",
    "completed_page_count",
    "completed_pages",
    "exchange_count",
    "exchanges",
    "failure_detail_sha256",
    "header_redaction_spec_sha256",
    "http_status_code",
    "ledger_id",
    "instantiated_logical_page_count",
    "logical_pages",
    "manifest_sha256",
    "pagination_closure",
    "pagination_complete",
    "pagination_mode",
    "pagination_spec_sha256",
    "parser_input_byte_count",
    "parser_input_derivation_sha256",
    "parser_input_layer",
    "parser_input_sha256",
    "parser_sha256",
    "poll_interval_sha256",
    "query_sha256",
    "raw_bundle_byte_count",
    "raw_bundle_capture_layer",
    "raw_bundle_sha256",
    "requested_window_sha256",
    "retrieved_at",
    "retry_edge_count",
    "retry_edges",
    "retry_policy_sha256",
    "sample_contribution",
    "schema_conformance",
    "schema_parsed_row_count",
    "schema_version",
    "source_id",
    "source_registration_sha256",
    "source_schema_sha256",
    "source_updated_at",
    "started_at",
    "status",
    "terminal_exchange_id",
    "transport_manifest_id",
}
_DERIVED_BUILD_KEYS: Final = {
    "accepted_page_count",
    "accepted_row_count",
    "completed_page_count",
    "exchange_count",
    "instantiated_logical_page_count",
    "manifest_sha256",
    "parser_input_byte_count",
    "parser_input_sha256",
    "raw_bundle_byte_count",
    "raw_bundle_sha256",
    "retry_edge_count",
    "schema_parsed_row_count",
    "schema_version",
}
_BUILD_FIELD_KEYS: Final = _MANIFEST_KEYS - _DERIVED_BUILD_KEYS


class TransportPageManifestError(ValueError):
    """Raised when canonical transport/page evidence is structurally inconsistent."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(value: object, *, name: str) -> bytes:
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
    except (TypeError, ValueError) as exc:
        raise TransportPageManifestError(f"{name} is not finite JSON") from exc
    if len(raw) > MAX_TRANSPORT_MANIFEST_CANONICAL_BYTES:
        raise TransportPageManifestError(f"{name} exceeds its canonical byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise TransportPageManifestError("duplicate JSON key is forbidden")
        value[key] = child
    return value


def _reject_constant(value: str) -> object:
    raise TransportPageManifestError(f"non-finite JSON constant {value!r} is forbidden")


def _strict_json_object(raw: object, *, name: str) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError(f"{name} must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_TRANSPORT_MANIFEST_CANONICAL_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise TransportPageManifestError(
            f"{name} must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, TransportPageManifestError):
            raise
        raise TransportPageManifestError(f"{name} is invalid JSON") from exc
    if type(value) is not dict:
        raise TransportPageManifestError(f"{name} root must be an exact object")
    if _canonical_json_bytes(value, name=name) != raw:
        raise TransportPageManifestError(f"{name} is not canonical JSON")
    return value


def _exact_keys(value: object, keys: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise TransportPageManifestError(f"{name} has an unexpected schema")
    return value


def _exact_list(value: object, *, name: str, maximum: int) -> list[Any]:
    if type(value) is not list:
        raise TypeError(f"{name} must be an exact list")
    if len(value) > maximum:
        raise TransportPageManifestError(f"{name} exceeds its item cap")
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
        raise TransportPageManifestError(f"{name} is outside its allowed bounds")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact boolean")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise TransportPageManifestError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _optional_digest(value: object, *, name: str) -> str | None:
    if value is None:
        return None
    return _digest(value, name=name)


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise TransportPageManifestError(f"{name} is not a safe identifier")
    return value


def _optional_identifier(value: object, *, name: str) -> str | None:
    if value is None:
        return None
    return _identifier(value, name=name)


def _enum(value: object, choices: set[str], *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if value not in choices:
        raise TransportPageManifestError(f"{name} is not allowlisted")
    return value


def _timestamp(value: object, *, name: str) -> datetime:
    try:
        return poll_ledger.parse_discovery_poll_utc_timestamp(value, name=name)
    except poll_ledger.DiscoveryPollLedgerError as exc:
        raise TransportPageManifestError(str(exc)) from exc


def _optional_timestamp(value: object, *, name: str) -> datetime | None:
    if value is None:
        return None
    return _timestamp(value, name=name)


def _validate_request_witness(value: object, *, exchange_id: str) -> dict[str, Any]:
    witness = _exact_keys(
        value,
        _REQUEST_WITNESS_KEYS,
        name=f"exchange {exchange_id} request witness",
    )
    _identifier(witness["endpoint_id"], name="request endpoint ID")
    _enum(witness["method"], _HTTP_METHODS, name="request method")
    _digest(witness["path_template_sha256"], name="path-template digest")
    _digest(witness["public_query_sha256"], name="public-query digest")
    _digest(witness["requested_window_sha256"], name="requested-window digest")
    _digest(witness["body_semantics_sha256"], name="body-semantics digest")
    _digest(witness["locator_sha256"], name="locator digest")
    _exact_int(
        witness["timeout_milliseconds"],
        name="request timeout",
        minimum=1,
        maximum=MAX_TIMEOUT_MILLISECONDS,
    )
    _digest(
        witness["content_negotiation_sha256"],
        name="content-negotiation digest",
    )
    authentication = _enum(
        witness["authentication_class"],
        _AUTHENTICATION_CLASSES,
        name="authentication class",
    )
    epoch = _optional_identifier(
        witness["credential_epoch_id"], name="credential epoch ID"
    )
    if (authentication == "NONE") != (epoch is None):
        raise TransportPageManifestError(
            "authentication class and credential epoch ID are contradictory"
        )
    return witness


def _validate_header_evidence(value: object, *, exchange_id: str) -> None:
    evidence = _exact_list(
        value,
        name=f"exchange {exchange_id} header evidence",
        maximum=MAX_HEADER_EVIDENCE_PER_EXCHANGE,
    )
    ordered_occurrences: list[tuple[str, int]] = []
    next_occurrence: dict[str, int] = {}
    for item in evidence:
        header = _exact_keys(
            item,
            _HEADER_EVIDENCE_KEYS,
            name=f"exchange {exchange_id} header evidence item",
        )
        name = header["name"]
        if type(name) is not str:
            raise TypeError("header evidence name must be an exact string")
        if name not in _ALLOWED_HEADER_NAMES:
            raise TransportPageManifestError("header evidence name is not allowlisted")
        occurrence = _exact_int(
            header["occurrence_index"],
            name="header occurrence index",
            maximum=MAX_HEADER_EVIDENCE_PER_EXCHANGE - 1,
        )
        if occurrence != next_occurrence.get(name, 0):
            raise TransportPageManifestError(
                "header occurrence indices must be contiguous from zero"
            )
        _digest(
            header["redacted_artifact_sha256"],
            name="redacted header artifact digest",
        )
        next_occurrence[name] = occurrence + 1
        ordered_occurrences.append((name, occurrence))
    if ordered_occurrences != sorted(ordered_occurrences):
        raise TransportPageManifestError(
            "header evidence must be ordered by name and occurrence index"
        )


def _validate_exchanges(
    payload: dict[str, Any],
    *,
    attempt_started: datetime,
    attempt_completed: datetime,
) -> tuple[dict[str, dict[str, Any]], int]:
    exchanges = _exact_list(
        payload["exchanges"],
        name="exchanges",
        maximum=MAX_EXCHANGES_PER_ATTEMPT,
    )
    if not exchanges:
        raise TransportPageManifestError("transport manifest must contain an exchange")
    if payload["exchange_count"] != len(exchanges):
        raise TransportPageManifestError("exchange count differs from exchanges")
    exchange_by_id: dict[str, dict[str, Any]] = {}
    expected_offset = 0
    previous_exchange_started: datetime | None = None
    for expected_sequence, item in enumerate(exchanges):
        exchange = _exact_keys(item, _EXCHANGE_KEYS, name="exchange")
        exchange_id = _identifier(exchange["exchange_id"], name="exchange ID")
        if exchange_id in exchange_by_id:
            raise TransportPageManifestError("duplicate exchange ID")
        if _exact_int(
            exchange["exchange_sequence"],
            name="exchange sequence",
            maximum=MAX_EXCHANGES_PER_ATTEMPT - 1,
        ) != expected_sequence:
            raise TransportPageManifestError("exchange sequence is not contiguous")
        _identifier(exchange["logical_page_id"], name="exchange logical-page ID")
        witness = _validate_request_witness(exchange["request_witness"], exchange_id=exchange_id)
        if witness["public_query_sha256"] != payload["query_sha256"]:
            raise TransportPageManifestError(
                "exchange public-query semantics differ from attempt query"
            )
        if witness["requested_window_sha256"] != payload["requested_window_sha256"]:
            raise TransportPageManifestError(
                "exchange requested window differs from attempt window"
            )
        _validate_header_evidence(exchange["header_evidence"], exchange_id=exchange_id)
        started = _timestamp(exchange["started_at"], name="exchange started_at")
        ended = _timestamp(exchange["ended_at"], name="exchange ended_at")
        if not attempt_started <= started <= ended <= attempt_completed:
            raise TransportPageManifestError("exchange clocks fall outside attempt clocks")
        if previous_exchange_started is not None and started < previous_exchange_started:
            raise TransportPageManifestError("exchange start clock regressed by sequence")
        previous_exchange_started = started
        outcome = _enum(exchange["outcome"], _EXCHANGE_OUTCOMES, name="exchange outcome")
        body_state = _enum(exchange["body_state"], _BODY_STATES, name="body state")
        status = exchange["http_status_code"]
        if status is not None:
            status = _exact_int(
                status,
                name="exchange HTTP status",
                minimum=100,
                maximum=599,
            )
        failure = _optional_digest(
            exchange["transport_failure_sha256"],
            name="exchange transport-failure digest",
        )
        byte_count = _exact_int(
            exchange["raw_body_byte_count"],
            name="exchange raw-body byte count",
            maximum=poll_ledger.MAX_RAW_RESPONSE_BYTES,
        )
        offset = _exact_int(
            exchange["raw_body_offset"],
            name="exchange raw-body offset",
            maximum=poll_ledger.MAX_RAW_RESPONSE_BYTES,
        )
        _digest(exchange["raw_body_sha256"], name="exchange raw-body digest")
        if offset != expected_offset:
            raise TransportPageManifestError(
                "exchange raw-body offsets do not cover the bundle contiguously"
            )
        if expected_offset > poll_ledger.MAX_RAW_RESPONSE_BYTES - byte_count:
            raise TransportPageManifestError("exchange raw-body extent exceeds its cap")
        expected_offset += byte_count
        if body_state in {"TRANSFER_COMPLETE_NONEMPTY", "TRANSFER_PARTIAL"}:
            if byte_count == 0:
                raise TransportPageManifestError("nonempty or partial body has zero bytes")
        elif byte_count != 0:
            raise TransportPageManifestError("empty or absent body has retained bytes")
        if outcome == "HTTP_RESPONSE":
            if status is None:
                raise TransportPageManifestError("HTTP response lacks a status code")
            if body_state == "TRANSFER_ABSENT":
                raise TransportPageManifestError("HTTP response body cannot be absent")
            if (body_state == "TRANSFER_PARTIAL") != (failure is not None):
                raise TransportPageManifestError(
                    "partial HTTP response and transport-failure evidence disagree"
                )
        else:
            if status is not None or failure is None:
                raise TransportPageManifestError(
                    "non-HTTP exchange status/failure evidence is contradictory"
                )
            if body_state not in {"TRANSFER_PARTIAL", "TRANSFER_ABSENT"}:
                raise TransportPageManifestError(
                    "failed exchange body must be partial or absent"
                )
            if exchange["header_evidence"]:
                raise TransportPageManifestError(
                    "non-HTTP exchange cannot retain response-header evidence"
                )
        redirect_predecessor = _optional_identifier(
            exchange["redirected_from_exchange_id"],
            name="redirect predecessor exchange ID",
        )
        redirect_decision = _optional_digest(
            exchange["redirect_decision_sha256"],
            name="redirect decision digest",
        )
        if (redirect_predecessor is None) != (redirect_decision is None):
            raise TransportPageManifestError(
                "redirect predecessor and decision evidence disagree"
            )
        # Touch the locator here so callers cannot replace the witness after validation.
        _digest(witness["locator_sha256"], name="request locator digest")
        exchange_by_id[exchange_id] = exchange
    if expected_offset != payload["raw_bundle_byte_count"]:
        raise TransportPageManifestError("exchange body coverage differs from raw bundle size")
    return exchange_by_id, expected_offset


def _validate_logical_pages(
    payload: dict[str, Any], exchange_by_id: dict[str, dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    pages = _exact_list(
        payload["logical_pages"],
        name="logical pages",
        maximum=MAX_LOGICAL_PAGES_PER_ATTEMPT,
    )
    if not pages:
        raise TransportPageManifestError("transport manifest must contain a logical page")
    if payload["instantiated_logical_page_count"] != len(pages):
        raise TransportPageManifestError(
            "instantiated logical-page count differs from logical pages"
        )
    page_by_id: dict[str, dict[str, Any]] = {}
    exchange_owner: dict[str, str] = {}
    previous_page_id: str | None = None
    previous_page_last_exchange_sequence = -1
    parsed_row_total = 0
    for expected_sequence, item in enumerate(pages):
        page = _exact_keys(item, _LOGICAL_PAGE_KEYS, name="logical page")
        page_id = _identifier(page["logical_page_id"], name="logical-page ID")
        if page_id in page_by_id:
            raise TransportPageManifestError("duplicate logical-page ID")
        if _exact_int(
            page["logical_page_sequence"],
            name="logical-page sequence",
            maximum=MAX_LOGICAL_PAGES_PER_ATTEMPT - 1,
        ) != expected_sequence:
            raise TransportPageManifestError("logical-page sequence is not contiguous")
        predecessor = _optional_identifier(
            page["predecessor_logical_page_id"],
            name="predecessor logical-page ID",
        )
        if predecessor != previous_page_id:
            raise TransportPageManifestError("logical-page predecessor chain differs")
        transition = _optional_digest(
            page["predecessor_transition_sha256"],
            name="logical-page predecessor transition digest",
        )
        if (expected_sequence == 0) != (transition is None):
            raise TransportPageManifestError(
                "logical-page predecessor transition evidence is contradictory"
            )
        locator = _digest(page["request_locator_sha256"], name="logical-page locator digest")
        parsed_rows = _exact_int(
            page["schema_parsed_row_count"],
            name="logical-page schema-parsed row count",
            maximum=poll_ledger.MAX_ROWS_PER_POLL,
        )
        if parsed_row_total > poll_ledger.MAX_ROWS_PER_POLL - parsed_rows:
            raise TransportPageManifestError("schema-parsed row total exceeds its cap")
        parsed_row_total += parsed_rows
        exchange_ids = _exact_list(
            page["exchange_ids"],
            name="logical-page exchange IDs",
            maximum=MAX_EXCHANGES_PER_ATTEMPT,
        )
        if not exchange_ids:
            raise TransportPageManifestError("logical page has no exchange")
        checked_ids: list[str] = []
        sequences: list[int] = []
        for value in exchange_ids:
            exchange_id = _identifier(value, name="logical-page exchange reference")
            if exchange_id not in exchange_by_id:
                raise TransportPageManifestError("logical page references an absent exchange")
            if exchange_id in exchange_owner:
                raise TransportPageManifestError("exchange belongs to multiple logical pages")
            exchange = exchange_by_id[exchange_id]
            if exchange["logical_page_id"] != page_id:
                raise TransportPageManifestError("exchange logical-page reference differs")
            checked_ids.append(exchange_id)
            sequences.append(int(exchange["exchange_sequence"]))
            exchange_owner[exchange_id] = page_id
        if sequences != sorted(sequences) or len(set(checked_ids)) != len(checked_ids):
            raise TransportPageManifestError(
                "logical-page exchanges must be unique and exchange-ordered"
            )
        if sequences[0] <= previous_page_last_exchange_sequence:
            raise TransportPageManifestError(
                "logical-page exchange partitions are not page-ordered"
            )
        terminal = _identifier(
            page["terminal_exchange_id"], name="logical-page terminal exchange ID"
        )
        if terminal != checked_ids[-1]:
            raise TransportPageManifestError("logical-page terminal exchange differs")
        first_witness = exchange_by_id[checked_ids[0]]["request_witness"]
        if first_witness["locator_sha256"] != locator:
            raise TransportPageManifestError("logical-page and first-request locators differ")
        page_by_id[page_id] = page
        previous_page_id = page_id
        previous_page_last_exchange_sequence = sequences[-1]
    if set(exchange_owner) != set(exchange_by_id):
        raise TransportPageManifestError("not every exchange belongs to one logical page")
    if parsed_row_total != payload["schema_parsed_row_count"]:
        raise TransportPageManifestError(
            "logical-page schema-parsed rows differ from manifest summary"
        )
    return page_by_id, exchange_owner


def _validate_retry_and_redirect_graph(
    payload: dict[str, Any],
    exchange_by_id: dict[str, dict[str, Any]],
) -> None:
    retry_edges = _exact_list(
        payload["retry_edges"],
        name="retry edges",
        maximum=MAX_RETRIES_PER_ATTEMPT,
    )
    if payload["retry_edge_count"] != len(retry_edges):
        raise TransportPageManifestError("retry-edge count differs from retry edges")
    retry_ids: set[str] = set()
    incoming: dict[str, str] = {}
    outgoing: dict[str, str] = {}
    previous_retry_source_sequence = -1
    for expected_sequence, item in enumerate(retry_edges):
        edge = _exact_keys(item, _RETRY_EDGE_KEYS, name="retry edge")
        retry_id = _identifier(edge["retry_id"], name="retry ID")
        if retry_id in retry_ids:
            raise TransportPageManifestError("duplicate retry ID")
        if _exact_int(
            edge["retry_sequence"],
            name="retry sequence",
            maximum=MAX_RETRIES_PER_ATTEMPT - 1,
        ) != expected_sequence:
            raise TransportPageManifestError("retry sequence is not contiguous")
        source_id = _identifier(edge["from_exchange_id"], name="retry source exchange ID")
        target_id = _identifier(edge["to_exchange_id"], name="retry target exchange ID")
        if source_id not in exchange_by_id or target_id not in exchange_by_id:
            raise TransportPageManifestError("retry edge references an absent exchange")
        source = exchange_by_id[source_id]
        target = exchange_by_id[target_id]
        if (
            int(source["exchange_sequence"]) >= int(target["exchange_sequence"])
            or source["logical_page_id"] != target["logical_page_id"]
        ):
            raise TransportPageManifestError("retry edge order or logical page differs")
        source_sequence = int(source["exchange_sequence"])
        if source_sequence <= previous_retry_source_sequence:
            raise TransportPageManifestError(
                "retry sequence does not follow causal exchange order"
            )
        if source_id in outgoing or target_id in incoming:
            raise TransportPageManifestError("retry graph branches or merges")
        reason = _enum(edge["reason"], _RETRY_REASONS, name="retry reason")
        scheduled_delay = _exact_int(
            edge["scheduled_delay_milliseconds"],
            name="retry scheduled delay",
            maximum=MAX_TIMEOUT_MILLISECONDS,
        )
        _digest(edge["decision_artifact_sha256"], name="retry decision digest")
        source_outcome = source["outcome"]
        source_body = source["body_state"]
        consistent = (
            (reason == "HTTP_STATUS" and source_outcome == "HTTP_RESPONSE")
            or (reason == "TRANSPORT_FAILURE" and source_outcome == "TRANSPORT_FAILURE")
            or (reason == "TIMEOUT" and source_outcome == "TIMEOUT")
            or (reason == "CANCELLED" and source_outcome == "CANCELLED")
            or (reason == "PARTIAL_TRANSFER" and source_body == "TRANSFER_PARTIAL")
        )
        if not consistent:
            raise TransportPageManifestError("retry reason contradicts source exchange")
        if target["request_witness"] != source["request_witness"]:
            raise TransportPageManifestError("retry target request semantics differ")
        source_ended = _timestamp(source["ended_at"], name="retry source ended_at")
        target_started = _timestamp(target["started_at"], name="retry target started_at")
        if target_started < source_ended + timedelta(milliseconds=scheduled_delay):
            raise TransportPageManifestError("retry target starts before its scheduled time")
        retry_ids.add(retry_id)
        incoming[target_id] = source_id
        outgoing[source_id] = target_id
        previous_retry_source_sequence = source_sequence

    redirect_incoming: dict[str, str] = {}
    redirect_outgoing: dict[str, str] = {}
    for target_id, target in exchange_by_id.items():
        source_id = target["redirected_from_exchange_id"]
        if source_id is None:
            continue
        if source_id not in exchange_by_id:
            raise TransportPageManifestError("redirect references an absent exchange")
        source = exchange_by_id[source_id]
        status = source["http_status_code"]
        if (
            source["outcome"] != "HTTP_RESPONSE"
            or type(status) is not int
            or not 300 <= status <= 399
            or int(source["exchange_sequence"]) >= int(target["exchange_sequence"])
            or source["logical_page_id"] != target["logical_page_id"]
        ):
            raise TransportPageManifestError("redirect predecessor is contradictory")
        if not any(
            evidence["name"] == "location"
            for evidence in source["header_evidence"]
        ):
            raise TransportPageManifestError(
                "redirect predecessor lacks redacted Location-header evidence"
            )
        if _timestamp(target["started_at"], name="redirect target started_at") < _timestamp(
            source["ended_at"], name="redirect source ended_at"
        ):
            raise TransportPageManifestError("redirect target starts before its predecessor ends")
        if source_id in redirect_outgoing or target_id in redirect_incoming:
            raise TransportPageManifestError("redirect graph branches or merges")
        redirect_incoming[target_id] = source_id
        redirect_outgoing[source_id] = target_id

    if set(incoming) & set(redirect_incoming):
        raise TransportPageManifestError("exchange has retry and redirect predecessors")
    if set(outgoing) & set(redirect_outgoing):
        raise TransportPageManifestError("exchange has retry and redirect successors")
    all_incoming = set(incoming) | set(redirect_incoming)
    for page_id in {str(value["logical_page_id"]) for value in exchange_by_id.values()}:
        page_exchanges = sorted(
            (
                value
                for value in exchange_by_id.values()
                if value["logical_page_id"] == page_id
            ),
            key=lambda value: int(value["exchange_sequence"]),
        )
        if page_exchanges[0]["exchange_id"] in all_incoming:
            raise TransportPageManifestError("first page exchange has a predecessor")
        if any(value["exchange_id"] not in all_incoming for value in page_exchanges[1:]):
            raise TransportPageManifestError("later page exchange lacks retry or redirect evidence")


def _validate_completed_pages(
    payload: dict[str, Any],
    *,
    page_by_id: dict[str, dict[str, Any]],
    exchange_by_id: dict[str, dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], int]:
    completed_pages = _exact_list(
        payload["completed_pages"],
        name="completed pages",
        maximum=MAX_COMPLETED_PAGES_PER_ATTEMPT,
    )
    if payload["completed_page_count"] != len(completed_pages):
        raise TransportPageManifestError("completed-page count differs from completed pages")
    completed_by_id: dict[str, dict[str, Any]] = {}
    completed_logical_pages: set[str] = set()
    expected_offset = 0
    previous_page_sequence = -1
    for expected_sequence, item in enumerate(completed_pages):
        completed = _exact_keys(item, _COMPLETED_PAGE_KEYS, name="completed page")
        completed_id = _identifier(completed["completed_page_id"], name="completed-page ID")
        if completed_id in completed_by_id:
            raise TransportPageManifestError("duplicate completed-page ID")
        if _exact_int(
            completed["completion_sequence"],
            name="completion sequence",
            maximum=MAX_COMPLETED_PAGES_PER_ATTEMPT - 1,
        ) != expected_sequence:
            raise TransportPageManifestError("completion sequence is not contiguous")
        page_id = _identifier(completed["logical_page_id"], name="completed logical-page ID")
        if page_id not in page_by_id or page_id in completed_logical_pages:
            raise TransportPageManifestError("completed page is absent or duplicated")
        page_sequence = int(page_by_id[page_id]["logical_page_sequence"])
        if page_sequence != expected_sequence or page_sequence <= previous_page_sequence:
            raise TransportPageManifestError(
                "completed pages are not a logical-page prefix"
            )
        terminal_id = _identifier(
            completed["terminal_exchange_id"], name="completed terminal exchange ID"
        )
        if terminal_id != page_by_id[page_id]["terminal_exchange_id"]:
            raise TransportPageManifestError("completed-page terminal exchange differs")
        terminal = exchange_by_id[terminal_id]
        status = terminal["http_status_code"]
        if (
            terminal["outcome"] != "HTTP_RESPONSE"
            or type(status) is not int
            or not 200 <= status <= 299
            or status == 204
            or terminal["body_state"]
            not in {"TRANSFER_COMPLETE_NONEMPTY", "TRANSFER_COMPLETE_EMPTY"}
        ):
            raise TransportPageManifestError(
                "completed page lacks a complete non-204 2xx terminal exchange"
            )
        offset = _exact_int(
            completed["parser_input_offset"],
            name="parser-input offset",
            maximum=poll_ledger.MAX_RAW_RESPONSE_BYTES,
        )
        byte_count = _exact_int(
            completed["parser_input_byte_count"],
            name="parser-input byte count",
            maximum=poll_ledger.MAX_RAW_RESPONSE_BYTES,
        )
        _digest(completed["parser_input_sha256"], name="parser-input slice digest")
        _digest(completed["completion_witness_sha256"], name="completion witness digest")
        completed_parsed_rows = _exact_int(
            completed["schema_parsed_row_count"],
            name="completed-page schema-parsed row count",
            maximum=poll_ledger.MAX_ROWS_PER_POLL,
        )
        if completed_parsed_rows != page_by_id[page_id]["schema_parsed_row_count"]:
            raise TransportPageManifestError(
                "completed and logical-page schema-parsed rows differ"
            )
        if offset != expected_offset:
            raise TransportPageManifestError(
                "completed-page parser-input offsets are not contiguous"
            )
        if expected_offset > poll_ledger.MAX_RAW_RESPONSE_BYTES - byte_count:
            raise TransportPageManifestError("parser-input extent exceeds its cap")
        expected_offset += byte_count
        completed_by_id[completed_id] = completed
        completed_logical_pages.add(page_id)
        previous_page_sequence = page_sequence
    if expected_offset != payload["parser_input_byte_count"]:
        raise TransportPageManifestError(
            "completed-page coverage differs from parser-input bundle size"
        )
    return completed_by_id, expected_offset


def _validate_accepted_pages(
    payload: dict[str, Any], completed_by_id: dict[str, dict[str, Any]]
) -> None:
    accepted_pages = _exact_list(
        payload["accepted_pages"],
        name="accepted pages",
        maximum=MAX_ACCEPTED_PAGES_PER_ATTEMPT,
    )
    if payload["accepted_page_count"] != len(accepted_pages):
        raise TransportPageManifestError("accepted-page count differs from accepted pages")
    accepted_ids: set[str] = set()
    accepted_completed: set[str] = set()
    accepted_completed_order: list[str] = []
    row_total = 0
    previous_completion_sequence = -1
    for expected_sequence, item in enumerate(accepted_pages):
        accepted = _exact_keys(item, _ACCEPTED_PAGE_KEYS, name="accepted page")
        accepted_id = _identifier(accepted["accepted_page_id"], name="accepted-page ID")
        if accepted_id in accepted_ids:
            raise TransportPageManifestError("duplicate accepted-page ID")
        if _exact_int(
            accepted["acceptance_sequence"],
            name="acceptance sequence",
            maximum=MAX_ACCEPTED_PAGES_PER_ATTEMPT - 1,
        ) != expected_sequence:
            raise TransportPageManifestError("acceptance sequence is not contiguous")
        completed_id = _identifier(
            accepted["completed_page_id"], name="accepted completed-page ID"
        )
        if completed_id not in completed_by_id or completed_id in accepted_completed:
            raise TransportPageManifestError("accepted page is absent or duplicated")
        completion_sequence = int(completed_by_id[completed_id]["completion_sequence"])
        if completion_sequence <= previous_completion_sequence:
            raise TransportPageManifestError("accepted pages are not in completion order")
        rows = _exact_int(
            accepted["accepted_row_count"],
            name="accepted row count",
            maximum=poll_ledger.MAX_ROWS_PER_POLL,
        )
        if rows != completed_by_id[completed_id]["schema_parsed_row_count"]:
            raise TransportPageManifestError(
                "accepted and completed-page diagnostic rows differ"
            )
        if row_total > poll_ledger.MAX_ROWS_PER_POLL - rows:
            raise TransportPageManifestError("accepted row total exceeds its cap")
        row_total += rows
        _digest(accepted["acceptance_witness_sha256"], name="acceptance witness digest")
        accepted_ids.add(accepted_id)
        accepted_completed.add(completed_id)
        accepted_completed_order.append(completed_id)
        previous_completion_sequence = completion_sequence
    if row_total != payload["accepted_row_count"]:
        raise TransportPageManifestError("accepted row total differs from manifest summary")
    completed_order = list(completed_by_id)
    if accepted_completed_order != completed_order[: len(accepted_completed_order)]:
        raise TransportPageManifestError("accepted pages are not a completed-page prefix")


def _validate_pagination_closure(
    payload: dict[str, Any], page_by_id: dict[str, dict[str, Any]]
) -> None:
    closure = _exact_keys(
        payload["pagination_closure"],
        _PAGINATION_CLOSURE_KEYS,
        name="pagination closure",
    )
    state = _enum(closure["closure_state"], _CLOSURE_STATES, name="closure state")
    evidence_class = _enum(
        closure["closure_evidence_class"],
        _CLOSURE_EVIDENCE_CLASSES,
        name="closure evidence class",
    )
    _digest(closure["closure_evidence_sha256"], name="closure evidence digest")
    terminal_page = _identifier(
        closure["terminal_logical_page_id"], name="closure terminal logical-page ID"
    )
    if terminal_page not in page_by_id:
        raise TransportPageManifestError("closure references an absent logical page")
    last_page = max(
        page_by_id.values(), key=lambda item: int(item["logical_page_sequence"])
    )
    if terminal_page != last_page["logical_page_id"]:
        raise TransportPageManifestError("closure does not reference the last logical page")
    next_locator = _optional_digest(
        closure["next_locator_sha256"], name="closure next-locator digest"
    )
    pagination_complete = _exact_bool(
        payload["pagination_complete"], name="pagination_complete"
    )
    mode = _enum(payload["pagination_mode"], _PAGINATION_MODES, name="pagination mode")
    if mode == "SINGLE_PAGE" and len(page_by_id) != 1:
        raise TransportPageManifestError(
            "SINGLE_PAGE mode must instantiate exactly one logical page"
        )
    if mode == "SINGLE_PAGE" and next_locator is not None:
        raise TransportPageManifestError(
            "SINGLE_PAGE mode cannot retain a next-page locator"
        )
    if state == "DECLARED_COMPLETE":
        if not pagination_complete or next_locator is not None:
            raise TransportPageManifestError("complete closure fields are contradictory")
        expected_class = {
            "SINGLE_PAGE": "SINGLE_PAGE_TERMINUS",
            "SOURCE_SPECIFIC": "SOURCE_SPECIFIC_TERMINUS",
        }.get(mode, "NO_NEXT_LOCATOR")
        if evidence_class != expected_class:
            raise TransportPageManifestError("complete closure evidence class differs")
    elif state == "DECLARED_INCOMPLETE":
        if pagination_complete:
            raise TransportPageManifestError("incomplete closure claims complete pagination")
        if (evidence_class == "INCOMPLETE_WITH_NEXT_LOCATOR") != (
            next_locator is not None
        ):
            raise TransportPageManifestError("incomplete closure locator evidence differs")
        if evidence_class not in {
            "INCOMPLETE_WITH_NEXT_LOCATOR",
            "INCOMPLETE_WITHOUT_NEXT_LOCATOR",
        }:
            raise TransportPageManifestError("incomplete closure evidence class differs")
    else:
        if pagination_complete:
            raise TransportPageManifestError(
                "not-evaluable closure claims complete pagination"
            )
        if (evidence_class == "NOT_EVALUABLE_WITH_NEXT_LOCATOR") != (
            next_locator is not None
        ):
            raise TransportPageManifestError(
                "not-evaluable closure locator evidence differs"
            )
        if evidence_class not in {
            "NOT_EVALUABLE_WITH_NEXT_LOCATOR",
            "NOT_EVALUABLE_WITHOUT_NEXT_LOCATOR",
        }:
            raise TransportPageManifestError(
                "not-evaluable closure evidence class differs"
            )


def _is_unrepresentable_by_receipt_v01(payload: dict[str, Any]) -> bool:
    """Identify a retained partial-success history frozen receipt v0.1 cannot encode."""

    terminal_status = payload["http_status_code"]
    terminal_is_success = (
        type(terminal_status) is int and 200 <= terminal_status <= 299
    )
    has_success_response = any(
        exchange["outcome"] == "HTTP_RESPONSE"
        and type(exchange["http_status_code"]) is int
        and 200 <= exchange["http_status_code"] <= 299
        for exchange in payload["exchanges"]
    )
    return (
        payload["status"] == poll_ledger.DiscoveryPollStatus.TRUNCATED.value
        and payload["completed_page_count"] == 0
        and payload["schema_parsed_row_count"] == 0
        and has_success_response
        and not terminal_is_success
    )


def _validate_status_structure(
    payload: dict[str, Any],
    *,
    completed_by_id: dict[str, dict[str, Any]],
    exchange_by_id: dict[str, dict[str, Any]],
    page_by_id: dict[str, dict[str, Any]],
) -> None:
    status = _enum(
        payload["status"],
        {item.value for item in poll_ledger.DiscoveryPollStatus},
        name="poll status",
    )
    schema = _enum(
        payload["schema_conformance"],
        {item.value for item in poll_ledger.SchemaConformance},
        name="schema conformance",
    )
    contribution = _enum(
        payload["sample_contribution"],
        _SAMPLE_CONTRIBUTIONS,
        name="sample contribution",
    )
    schema_parsed_rows = int(payload["schema_parsed_row_count"])
    accepted_rows = int(payload["accepted_row_count"])
    if accepted_rows > schema_parsed_rows:
        raise TransportPageManifestError(
            "accepted diagnostic rows exceed schema-parsed rows"
        )
    history_has_progress = any(
        (
            exchange["outcome"] == "HTTP_RESPONSE"
            and type(exchange["http_status_code"]) is int
            and 200 <= exchange["http_status_code"] <= 299
        )
        for exchange in exchange_by_id.values()
    )
    zero_progress_statuses = {
        poll_ledger.DiscoveryPollStatus.OUTAGE.value,
        poll_ledger.DiscoveryPollStatus.ACCESS_DENIED.value,
        poll_ledger.DiscoveryPollStatus.REQUEST_REJECTED.value,
    }
    if status in zero_progress_statuses and (
        history_has_progress
        or completed_by_id
        or schema_parsed_rows
        or payload["accepted_pages"]
    ):
        raise TransportPageManifestError(
            "zero-progress status contradicts retained exchange history"
        )
    unrepresentable_v01 = _is_unrepresentable_by_receipt_v01(payload)
    if unrepresentable_v01:
        valid_unrepresentable = (
            not payload["pagination_complete"]
            and payload["failure_detail_sha256"] is not None
            and schema in {
                poll_ledger.SchemaConformance.UNKNOWN.value,
                poll_ledger.SchemaConformance.DRIFT.value,
            }
        )
        if not valid_unrepresentable:
            raise TransportPageManifestError(
                "unrepresentable v0.1 truncation fields are contradictory"
            )
    else:
        try:
            poll_ledger._validate_status_constraints(  # noqa: SLF001
                {
                    "failure_detail_sha256": payload["failure_detail_sha256"],
                    "http_status_code": payload["http_status_code"],
                    "page_count": payload["completed_page_count"],
                    "pagination_complete": payload["pagination_complete"],
                    "raw_response_byte_count": payload["raw_bundle_byte_count"],
                    "row_count": schema_parsed_rows,
                    "schema_conformance": schema,
                    "status": status,
                }
            )
        except (poll_ledger.DiscoveryPollLedgerError, TypeError) as exc:
            raise TransportPageManifestError(
                "transport status summary is contradictory"
            ) from exc
    expected_contribution = {
        poll_ledger.DiscoveryPollStatus.SUCCESS_ROWS.value: "STRUCTURAL_ROWS_ONLY",
        poll_ledger.DiscoveryPollStatus.SUCCESS_ZERO.value: "STRUCTURAL_ZERO_ROWS_ONLY",
    }.get(status, "NONE")
    if contribution != expected_contribution:
        raise TransportPageManifestError("status and sample contribution are contradictory")
    closure_state = payload["pagination_closure"]["closure_state"]
    if closure_state == "DECLARED_NOT_EVALUABLE" and status not in {
        poll_ledger.DiscoveryPollStatus.OUTAGE.value,
        poll_ledger.DiscoveryPollStatus.TRUNCATED.value,
        poll_ledger.DiscoveryPollStatus.SCHEMA_CHANGE.value,
        poll_ledger.DiscoveryPollStatus.ACCESS_DENIED.value,
        poll_ledger.DiscoveryPollStatus.REQUEST_REJECTED.value,
    }:
        raise TransportPageManifestError(
            "not-evaluable closure is incompatible with the poll status"
        )
    if (
        payload["pagination_complete"]
        and payload["http_status_code"] != 204
        and len(completed_by_id) != len(page_by_id)
    ):
        raise TransportPageManifestError(
            "complete pagination does not complete every instantiated logical page"
        )
    if payload["http_status_code"] == 204 and (
        len(page_by_id) != 1
        or completed_by_id
        or payload["accepted_pages"]
        or schema_parsed_rows
        or accepted_rows
        or payload["raw_bundle_byte_count"]
        or payload["parser_input_byte_count"]
    ):
        raise TransportPageManifestError(
            "terminal 204 result must be one logical page with no retained body, "
            "completed-page, accepted-page, or row artifacts"
        )
    if status in {
        poll_ledger.DiscoveryPollStatus.SUCCESS_ROWS.value,
        poll_ledger.DiscoveryPollStatus.SUCCESS_ZERO.value,
    }:
        accepted_pages = payload["accepted_pages"]
        if payload["http_status_code"] == 204:
            if (
                len(page_by_id) != 1
                or completed_by_id
                or accepted_pages
                or schema_parsed_rows
            ):
                raise TransportPageManifestError("204 zero result contains page acceptance")
        elif len(accepted_pages) != len(completed_by_id):
            raise TransportPageManifestError("success does not accept every completed page")
        if accepted_rows != schema_parsed_rows:
            raise TransportPageManifestError(
                "success accepted rows differ from schema-parsed rows"
            )


def _validated_manifest_payload_bytes(raw: bytes) -> dict[str, Any]:
    payload = _strict_json_object(raw, name="transport/page manifest")
    _exact_keys(payload, _MANIFEST_KEYS, name="transport/page manifest")
    if payload["schema_version"] != TRANSPORT_PAGE_MANIFEST_SCHEMA_VERSION:
        raise TransportPageManifestError("transport/page manifest schema version differs")

    _identifier(payload["transport_manifest_id"], name="transport manifest ID")
    _identifier(payload["ledger_id"], name="ledger ID")
    _identifier(payload["source_id"], name="source ID")
    _identifier(payload["city_id"], name="city ID")
    for key, name in (
        ("source_registration_sha256", "source registration digest"),
        ("query_sha256", "query digest"),
        ("requested_window_sha256", "requested-window digest"),
        ("poll_interval_sha256", "poll-interval digest"),
        ("collector_sha256", "collector digest"),
        ("pagination_spec_sha256", "pagination-spec digest"),
        ("retry_policy_sha256", "retry-policy digest"),
        ("parser_sha256", "parser digest"),
        ("source_schema_sha256", "source-schema digest"),
        ("clock_provenance_sha256", "clock-provenance digest"),
        ("parser_input_derivation_sha256", "parser-input derivation digest"),
        ("header_redaction_spec_sha256", "header-redaction digest"),
        ("raw_bundle_sha256", "raw-bundle digest"),
        ("parser_input_sha256", "parser-input digest"),
    ):
        _digest(payload[key], name=name)
    if payload["raw_bundle_capture_layer"] != RAW_BUNDLE_CAPTURE_LAYER:
        raise TransportPageManifestError("raw-bundle capture layer differs")
    if payload["parser_input_layer"] != PARSER_INPUT_LAYER:
        raise TransportPageManifestError("parser-input layer differs")
    raw_count = _exact_int(
        payload["raw_bundle_byte_count"],
        name="raw-bundle byte count",
        maximum=poll_ledger.MAX_RAW_RESPONSE_BYTES,
    )
    parser_count = _exact_int(
        payload["parser_input_byte_count"],
        name="parser-input byte count",
        maximum=poll_ledger.MAX_RAW_RESPONSE_BYTES,
    )
    _exact_int(
        payload["exchange_count"],
        name="exchange count",
        minimum=1,
        maximum=MAX_EXCHANGES_PER_ATTEMPT,
    )
    _exact_int(
        payload["instantiated_logical_page_count"],
        name="instantiated logical-page count",
        minimum=1,
        maximum=MAX_LOGICAL_PAGES_PER_ATTEMPT,
    )
    _exact_int(
        payload["retry_edge_count"],
        name="retry-edge count",
        maximum=MAX_RETRIES_PER_ATTEMPT,
    )
    _exact_int(
        payload["completed_page_count"],
        name="completed-page count",
        maximum=MAX_COMPLETED_PAGES_PER_ATTEMPT,
    )
    _exact_int(
        payload["accepted_page_count"],
        name="accepted-page count",
        maximum=MAX_ACCEPTED_PAGES_PER_ATTEMPT,
    )
    _exact_int(
        payload["accepted_row_count"],
        name="accepted row count",
        maximum=poll_ledger.MAX_ROWS_PER_POLL,
    )
    _exact_int(
        payload["schema_parsed_row_count"],
        name="schema-parsed row count",
        maximum=poll_ledger.MAX_ROWS_PER_POLL,
    )
    _optional_digest(payload["failure_detail_sha256"], name="failure-detail digest")
    started = _timestamp(payload["started_at"], name="started_at")
    completed = _timestamp(payload["completed_at"], name="completed_at")
    retrieved = _timestamp(payload["retrieved_at"], name="retrieved_at")
    _optional_timestamp(payload["source_updated_at"], name="source_updated_at")
    if not started <= completed <= retrieved:
        raise TransportPageManifestError("transport attempt clocks are out of order")
    terminal_exchange_id = _identifier(
        payload["terminal_exchange_id"], name="terminal exchange ID"
    )

    observed_self_hash = _digest(payload["manifest_sha256"], name="manifest self-hash")
    body = dict(payload)
    del body["manifest_sha256"]
    if observed_self_hash != _sha256(_canonical_json_bytes(body, name="manifest body")):
        raise TransportPageManifestError("transport/page manifest self-hash differs")

    exchange_by_id, observed_raw_count = _validate_exchanges(
        payload,
        attempt_started=started,
        attempt_completed=completed,
    )
    if observed_raw_count != raw_count:
        raise TransportPageManifestError("raw-bundle coverage differs")
    exchanges = payload["exchanges"]
    if exchanges[0]["started_at"] != payload["started_at"]:
        raise TransportPageManifestError(
            "attempt start differs from the first exchange start"
        )
    if exchanges[-1]["ended_at"] != payload["completed_at"]:
        raise TransportPageManifestError(
            "attempt completion differs from the last exchange end"
        )
    if terminal_exchange_id not in exchange_by_id:
        raise TransportPageManifestError("terminal exchange is absent")
    last_exchange = max(
        exchange_by_id.values(), key=lambda item: int(item["exchange_sequence"])
    )
    if terminal_exchange_id != last_exchange["exchange_id"]:
        raise TransportPageManifestError("terminal exchange is not the last exchange")
    terminal_status = last_exchange["http_status_code"]
    if payload["http_status_code"] != terminal_status:
        raise TransportPageManifestError("terminal HTTP status differs from summary")

    page_by_id, _exchange_owner = _validate_logical_pages(payload, exchange_by_id)
    _validate_retry_and_redirect_graph(payload, exchange_by_id)
    completed_by_id, observed_parser_count = _validate_completed_pages(
        payload,
        page_by_id=page_by_id,
        exchange_by_id=exchange_by_id,
    )
    if observed_parser_count != parser_count:
        raise TransportPageManifestError("parser-input coverage differs")
    _validate_accepted_pages(payload, completed_by_id)
    _validate_pagination_closure(payload, page_by_id)
    terminal_page_id = exchange_by_id[terminal_exchange_id]["logical_page_id"]
    if payload["pagination_closure"]["terminal_logical_page_id"] != terminal_page_id:
        raise TransportPageManifestError(
            "attempt terminal exchange and closure terminal page differ"
        )
    _validate_status_structure(
        payload,
        completed_by_id=completed_by_id,
        exchange_by_id=exchange_by_id,
        page_by_id=page_by_id,
    )
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class DiscoveryPollTransportManifest(_FactoryArtifact):
    """Immutable view of one canonical structural transport/page manifest."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _manifest_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def manifest_sha256(self) -> str:
        """Return the internal body self-hash, not the full canonical-file digest."""

        return str(_manifest_payload(self)["manifest_sha256"])

    @property
    def canonical_file_sha256(self) -> str:
        """Return the digest frozen into receipt ``transport_manifest_sha256``."""

        return _sha256(self.canonical_json_bytes())


def _manifest_payload(manifest: object) -> dict[str, Any]:
    if type(manifest) is not DiscoveryPollTransportManifest:
        raise TypeError("manifest must have exact type DiscoveryPollTransportManifest")
    if getattr(manifest, "_provenance", None) is not _MANIFEST_PROVENANCE:
        raise TransportPageManifestError("transport/page manifest was not factory-issued")
    raw = getattr(manifest, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise TransportPageManifestError("transport/page manifest sealed bytes are absent")
    return _validated_manifest_payload_bytes(raw)


def load_discovery_poll_transport_manifest(raw: object) -> DiscoveryPollTransportManifest:
    """Load one exact canonical, self-hashing structural manifest."""

    if type(raw) is not bytes:
        raise TypeError("transport/page manifest bytes must have exact type bytes")
    _validated_manifest_payload_bytes(raw)
    manifest = object.__new__(DiscoveryPollTransportManifest)
    object.__setattr__(manifest, "_canonical_bytes", bytes(raw))
    object.__setattr__(manifest, "_provenance", _MANIFEST_PROVENANCE)
    return manifest


def validate_discovery_poll_transport_manifest_bundles(
    manifest: DiscoveryPollTransportManifest,
    *,
    raw_bundle_bytes: object,
    parser_input_bytes: object,
) -> None:
    """Verify both exact bundles without claiming their source-specific transform."""

    payload = _manifest_payload(manifest)
    if type(raw_bundle_bytes) is not bytes:
        raise TypeError("raw bundle witness must have exact type bytes")
    if type(parser_input_bytes) is not bytes:
        raise TypeError("parser-input witness must have exact type bytes")
    if len(raw_bundle_bytes) > poll_ledger.MAX_RAW_RESPONSE_BYTES:
        raise TransportPageManifestError("raw bundle exceeds its byte cap")
    if len(parser_input_bytes) > poll_ledger.MAX_RAW_RESPONSE_BYTES:
        raise TransportPageManifestError("parser-input bundle exceeds its byte cap")
    if (
        len(raw_bundle_bytes) != payload["raw_bundle_byte_count"]
        or _sha256(raw_bundle_bytes) != payload["raw_bundle_sha256"]
    ):
        raise TransportPageManifestError("raw bundle differs from manifest binding")
    if (
        len(parser_input_bytes) != payload["parser_input_byte_count"]
        or _sha256(parser_input_bytes) != payload["parser_input_sha256"]
    ):
        raise TransportPageManifestError("parser-input bundle differs from manifest binding")
    for exchange in payload["exchanges"]:
        offset = int(exchange["raw_body_offset"])
        count = int(exchange["raw_body_byte_count"])
        if _sha256(raw_bundle_bytes[offset : offset + count]) != exchange["raw_body_sha256"]:
            raise TransportPageManifestError("exchange raw-body slice digest differs")
    for completed in payload["completed_pages"]:
        offset = int(completed["parser_input_offset"])
        count = int(completed["parser_input_byte_count"])
        if (
            _sha256(parser_input_bytes[offset : offset + count])
            != completed["parser_input_sha256"]
        ):
            raise TransportPageManifestError("completed-page parser-input slice differs")


def build_discovery_poll_transport_manifest(
    fields: object,
    *,
    raw_bundle_bytes: object,
    parser_input_bytes: object,
) -> DiscoveryPollTransportManifest:
    """Build and replay a manifest from explicit structural declarations and witnesses."""

    if type(fields) is not dict or set(fields) != _BUILD_FIELD_KEYS:
        raise TransportPageManifestError("transport manifest build fields differ")
    if type(raw_bundle_bytes) is not bytes:
        raise TypeError("raw bundle bytes must have exact type bytes")
    if type(parser_input_bytes) is not bytes:
        raise TypeError("parser-input bytes must have exact type bytes")
    if len(raw_bundle_bytes) > poll_ledger.MAX_RAW_RESPONSE_BYTES:
        raise TransportPageManifestError("raw bundle exceeds its byte cap")
    if len(parser_input_bytes) > poll_ledger.MAX_RAW_RESPONSE_BYTES:
        raise TransportPageManifestError("parser-input bundle exceeds its byte cap")
    exchanges = _exact_list(
        fields["exchanges"],
        name="build exchanges",
        maximum=MAX_EXCHANGES_PER_ATTEMPT,
    )
    logical_pages = _exact_list(
        fields["logical_pages"],
        name="build logical pages",
        maximum=MAX_LOGICAL_PAGES_PER_ATTEMPT,
    )
    retry_edges = _exact_list(
        fields["retry_edges"],
        name="build retry edges",
        maximum=MAX_RETRIES_PER_ATTEMPT,
    )
    completed_pages = _exact_list(
        fields["completed_pages"],
        name="build completed pages",
        maximum=MAX_COMPLETED_PAGES_PER_ATTEMPT,
    )
    accepted_pages = _exact_list(
        fields["accepted_pages"],
        name="build accepted pages",
        maximum=MAX_ACCEPTED_PAGES_PER_ATTEMPT,
    )
    schema_parsed_row_count = 0
    for item in logical_pages:
        page = _exact_keys(item, _LOGICAL_PAGE_KEYS, name="build logical page")
        rows = _exact_int(
            page["schema_parsed_row_count"],
            name="build logical-page schema-parsed row count",
            maximum=poll_ledger.MAX_ROWS_PER_POLL,
        )
        if schema_parsed_row_count > poll_ledger.MAX_ROWS_PER_POLL - rows:
            raise TransportPageManifestError("schema-parsed row total exceeds its cap")
        schema_parsed_row_count += rows
    accepted_row_count = 0
    for item in accepted_pages:
        accepted = _exact_keys(item, _ACCEPTED_PAGE_KEYS, name="build accepted page")
        rows = _exact_int(
            accepted["accepted_row_count"],
            name="build accepted row count",
            maximum=poll_ledger.MAX_ROWS_PER_POLL,
        )
        if accepted_row_count > poll_ledger.MAX_ROWS_PER_POLL - rows:
            raise TransportPageManifestError("accepted row total exceeds its cap")
        accepted_row_count += rows
    payload = dict(fields)
    payload.update(
        {
            "accepted_page_count": len(accepted_pages),
            "accepted_row_count": accepted_row_count,
            "completed_page_count": len(completed_pages),
            "exchange_count": len(exchanges),
            "instantiated_logical_page_count": len(logical_pages),
            "parser_input_byte_count": len(parser_input_bytes),
            "parser_input_sha256": _sha256(parser_input_bytes),
            "raw_bundle_byte_count": len(raw_bundle_bytes),
            "raw_bundle_sha256": _sha256(raw_bundle_bytes),
            "retry_edge_count": len(retry_edges),
            "schema_parsed_row_count": schema_parsed_row_count,
            "schema_version": TRANSPORT_PAGE_MANIFEST_SCHEMA_VERSION,
        }
    )
    payload["manifest_sha256"] = _sha256(
        _canonical_json_bytes(payload, name="transport/page manifest body")
    )
    manifest = load_discovery_poll_transport_manifest(
        _canonical_json_bytes(payload, name="transport/page manifest")
    )
    validate_discovery_poll_transport_manifest_bundles(
        manifest,
        raw_bundle_bytes=raw_bundle_bytes,
        parser_input_bytes=parser_input_bytes,
    )
    return manifest


def validate_discovery_poll_transport_manifest_against_poll_receipt(
    manifest: DiscoveryPollTransportManifest,
    *,
    receipt: poll_ledger.DiscoveryPollReceipt,
    raw_bundle_bytes: object,
    parser_input_bytes: object,
) -> None:
    """Verify exact shared fields and bytes without authorizing scientific use.

    ``receipt.transport_manifest_sha256`` binds the SHA-256 of the complete
    canonical manifest file, including ``manifest_sha256``.  That full-file
    digest is intentionally distinct from the manifest's internal self-hash,
    which hashes the canonical body with the self-hash field absent.
    """

    payload = _manifest_payload(manifest)
    if type(receipt) is not poll_ledger.DiscoveryPollReceipt:
        raise TypeError("receipt must have exact type DiscoveryPollReceipt")
    receipt_payload = json.loads(receipt.canonical_json_bytes())
    validate_discovery_poll_transport_manifest_bundles(
        manifest,
        raw_bundle_bytes=raw_bundle_bytes,
        parser_input_bytes=parser_input_bytes,
    )
    if _is_unrepresentable_by_receipt_v01(payload):
        raise TransportPageManifestError(
            "UNREPRESENTABLE_BY_RECEIPT_V0.1: retained partial successful-body "
            "history followed by a non-success terminal exchange has no honest "
            "frozen receipt-v0.1 projection"
        )
    try:
        poll_ledger.validate_discovery_poll_raw_response(receipt, raw_bundle_bytes)
    except (poll_ledger.DiscoveryPollLedgerError, TypeError) as exc:
        raise TransportPageManifestError(
            "receipt raw-response binding differs from the transport bundle"
        ) from exc
    full_manifest_sha256 = manifest.canonical_file_sha256
    if receipt_payload["transport_manifest_sha256"] != full_manifest_sha256:
        raise TransportPageManifestError("receipt full-file transport digest differs")
    shared_fields = {
        "city_id": "city_id",
        "clock_provenance_sha256": "clock_provenance_sha256",
        "completed_at": "completed_at",
        "failure_detail_sha256": "failure_detail_sha256",
        "http_status_code": "http_status_code",
        "ledger_id": "ledger_id",
        "page_count": "completed_page_count",
        "pagination_complete": "pagination_complete",
        "parser_sha256": "parser_sha256",
        "poll_interval_sha256": "poll_interval_sha256",
        "query_sha256": "query_sha256",
        "raw_response_byte_count": "raw_bundle_byte_count",
        "raw_response_sha256": "raw_bundle_sha256",
        "requested_window_sha256": "requested_window_sha256",
        "retrieved_at": "retrieved_at",
        "row_count": "schema_parsed_row_count",
        "schema_conformance": "schema_conformance",
        "source_id": "source_id",
        "source_registration_sha256": "source_registration_sha256",
        "source_schema_sha256": "source_schema_sha256",
        "source_updated_at": "source_updated_at",
        "started_at": "started_at",
        "status": "status",
    }
    for receipt_field, manifest_field in shared_fields.items():
        if receipt_payload[receipt_field] != payload[manifest_field]:
            raise TransportPageManifestError(
                f"receipt field {receipt_field!r} differs from transport manifest"
            )


__all__ = [
    "MAX_TRANSPORT_MANIFEST_CANONICAL_BYTES",
    "PARSER_INPUT_LAYER",
    "RAW_BUNDLE_CAPTURE_LAYER",
    "TRANSPORT_PAGE_MANIFEST_SCHEMA_VERSION",
    "DiscoveryPollTransportManifest",
    "TransportPageManifestError",
    "build_discovery_poll_transport_manifest",
    "load_discovery_poll_transport_manifest",
    "validate_discovery_poll_transport_manifest_against_poll_receipt",
    "validate_discovery_poll_transport_manifest_bundles",
]
