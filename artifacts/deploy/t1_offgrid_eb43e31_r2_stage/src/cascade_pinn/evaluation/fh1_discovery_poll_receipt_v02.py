"""Standalone v0.2 receipts for one retained F-H1 discovery-poll attempt.

The v0.2 receipt separates the terminal exchange observation from earlier
transport history.  In particular, it can retain an earlier HTTP 2xx exchange
followed by a terminal HTTP error, timeout, cancellation, or transport failure
before any logical page or schema-parsed row is complete.  Such an attempt is
``TRUNCATED``; it is never rewritten as a zero-progress outage, access denial,
or request rejection, and no page or row count is fabricated.

The only builder consumes a factory-issued canonical transport/page manifest
and both exact byte bundles.  Source, city, query, clocks, acquisition status,
page and row counts, terminal outcome, prior-2xx history, schema, parser, and
raw-response bindings are derived mechanically from those validated artifacts.
Callers provide only the local segment position/link and append-observation
clock.  Passing this structural validator does not prove source provenance,
pagination exhaustion, schema truth, traffic-event completeness, eligibility,
or scientific sample membership.

This module deliberately implements neither JSONL ledgers nor ledger manifests,
append publication, segment rotation, or cross-segment migration.  Frozen v0.1
receipts and their validators remain separate and unchanged.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

from . import fh1_discovery_poll_ledger as receipt_v01
from . import fh1_transport_page_manifest as transport

DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION: Final = (
    "FH1-DISCOVERY-POLL-RECEIPT-v0.2"
)

MAX_RECEIPT_V02_CANONICAL_BYTES: Final = receipt_v01.MAX_RECEIPT_CANONICAL_BYTES
GENESIS_PREVIOUS_RECEIPT_SHA256: Final = receipt_v01.GENESIS_PREVIOUS_RECEIPT_SHA256

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_RECEIPT_PROVENANCE = object()


class DiscoveryPollReceiptV02Error(ValueError):
    """Raised when one v0.2 receipt or its bound transport evidence differs."""


class TerminalExchangeOutcome(StrEnum):
    """Observed outcome of the last physical exchange in one polling attempt."""

    HTTP_RESPONSE = "HTTP_RESPONSE"
    TRANSPORT_FAILURE = "TRANSPORT_FAILURE"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"

    def __bool__(self) -> bool:
        raise TypeError("TerminalExchangeOutcome has no implicit truth value")


_RECEIPT_KEYS: Final = {
    "city_id",
    "clock_provenance_sha256",
    "completed_at",
    "failure_detail_sha256",
    "ledger_id",
    "ledger_observed_at",
    "page_count",
    "parser_sha256",
    "poll_interval_sha256",
    "poll_sequence",
    "previous_receipt_sha256",
    "prior_http_2xx_exchange_observed",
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
    "terminal_exchange_outcome",
    "terminal_http_status_code",
    "transport_manifest_sha256",
}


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
        raise DiscoveryPollReceiptV02Error(f"{name} is not finite JSON") from exc
    if len(raw) > MAX_RECEIPT_V02_CANONICAL_BYTES:
        raise DiscoveryPollReceiptV02Error(f"{name} exceeds its canonical byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise DiscoveryPollReceiptV02Error("duplicate JSON key")
        value[key] = child
    return value


def _reject_constant(value: str) -> object:
    raise DiscoveryPollReceiptV02Error(
        f"non-finite JSON constant {value!r} is forbidden"
    )


def _strict_json_object(raw: object) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("v0.2 receipt bytes must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_RECEIPT_V02_CANONICAL_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise DiscoveryPollReceiptV02Error(
            "v0.2 receipt must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, DiscoveryPollReceiptV02Error):
            raise
        raise DiscoveryPollReceiptV02Error("v0.2 receipt is invalid JSON") from exc
    if type(value) is not dict:
        raise DiscoveryPollReceiptV02Error("v0.2 receipt root must be an exact object")
    if _canonical_json_bytes(value, name="v0.2 receipt") != raw:
        raise DiscoveryPollReceiptV02Error("v0.2 receipt is not canonical JSON")
    return value


def _exact_keys(value: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        raise DiscoveryPollReceiptV02Error(f"{name} has an unexpected schema")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise DiscoveryPollReceiptV02Error(f"{name} is not a safe identifier")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise DiscoveryPollReceiptV02Error(
            f"{name} must be a lowercase SHA-256 digest"
        )
    return value


def _optional_digest(value: object, *, name: str) -> str | None:
    if value is None:
        return None
    return _digest(value, name=name)


def _exact_int(
    value: object,
    *,
    name: str,
    maximum: int,
    minimum: int = 0,
) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if value < minimum or value > maximum:
        raise DiscoveryPollReceiptV02Error(f"{name} is outside its allowed bounds")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact boolean")
    return value


def _aware_utc(value: object, *, name: str) -> datetime:
    if type(value) is not datetime:
        raise TypeError(f"{name} must be an exact datetime")
    if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
        raise DiscoveryPollReceiptV02Error(f"{name} must be timezone-aware UTC")
    return value.astimezone(UTC)


def _time_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace(
        "+00:00", "Z"
    )


def _timestamp(value: object, *, name: str) -> datetime:
    try:
        return receipt_v01.parse_discovery_poll_utc_timestamp(value, name=name)
    except (receipt_v01.DiscoveryPollLedgerError, TypeError) as exc:
        raise DiscoveryPollReceiptV02Error(f"{name} is not canonical UTC") from exc


def _optional_timestamp(value: object, *, name: str) -> datetime | None:
    if value is None:
        return None
    return _timestamp(value, name=name)


def _status(value: object) -> receipt_v01.DiscoveryPollStatus:
    if type(value) is not str:
        raise TypeError("poll status must be an exact string")
    try:
        return receipt_v01.DiscoveryPollStatus(value)
    except ValueError as exc:
        raise DiscoveryPollReceiptV02Error("poll status is not allowlisted") from exc


def _schema_conformance(value: object) -> receipt_v01.SchemaConformance:
    if type(value) is not str:
        raise TypeError("schema conformance must be an exact string")
    try:
        return receipt_v01.SchemaConformance(value)
    except ValueError as exc:
        raise DiscoveryPollReceiptV02Error(
            "schema conformance is not allowlisted"
        ) from exc


def _terminal_outcome(value: object) -> TerminalExchangeOutcome:
    if type(value) is not str:
        raise TypeError("terminal exchange outcome must be an exact string")
    try:
        return TerminalExchangeOutcome(value)
    except ValueError as exc:
        raise DiscoveryPollReceiptV02Error(
            "terminal exchange outcome is not allowlisted"
        ) from exc


def _terminal_http_status(
    value: object, *, outcome: TerminalExchangeOutcome
) -> int | None:
    if outcome is TerminalExchangeOutcome.HTTP_RESPONSE:
        if value is None:
            raise DiscoveryPollReceiptV02Error(
                "terminal HTTP response lacks a status code"
            )
        return _exact_int(
            value,
            name="terminal HTTP status code",
            minimum=100,
            maximum=599,
        )
    if value is not None:
        raise DiscoveryPollReceiptV02Error(
            "non-HTTP terminal exchange carries an HTTP status code"
        )
    return None


def _validate_status_constraints(payload: dict[str, Any]) -> None:
    status = _status(payload["status"])
    schema = _schema_conformance(payload["schema_conformance"])
    outcome = _terminal_outcome(payload["terminal_exchange_outcome"])
    terminal_http = _terminal_http_status(
        payload["terminal_http_status_code"], outcome=outcome
    )
    prior_2xx = _exact_bool(
        payload["prior_http_2xx_exchange_observed"],
        name="prior HTTP 2xx exchange observation",
    )
    page_count = _exact_int(
        payload["page_count"],
        name="page count",
        maximum=receipt_v01.MAX_PAGES_PER_POLL,
    )
    row_count = _exact_int(
        payload["row_count"],
        name="row count",
        maximum=receipt_v01.MAX_ROWS_PER_POLL,
    )
    pagination_complete = _exact_bool(
        payload["pagination_complete"], name="pagination_complete"
    )
    raw_byte_count = _exact_int(
        payload["raw_response_byte_count"],
        name="raw response byte count",
        maximum=receipt_v01.MAX_RAW_RESPONSE_BYTES,
    )
    failure = _optional_digest(
        payload["failure_detail_sha256"], name="failure detail digest"
    )
    terminal_2xx = (
        outcome is TerminalExchangeOutcome.HTTP_RESPONSE
        and terminal_http is not None
        and 200 <= terminal_http <= 299
    )
    if (page_count > 0 or row_count > 0) and not (prior_2xx or terminal_2xx):
        raise DiscoveryPollReceiptV02Error(
            "page or row progress lacks an observed HTTP 2xx exchange"
        )

    if status is receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS:
        valid = (
            terminal_2xx
            and terminal_http != 204
            and page_count >= 1
            and row_count >= 1
            and pagination_complete
            and raw_byte_count >= 1
            and failure is None
            and schema is receipt_v01.SchemaConformance.CONFORMS
        )
    elif status is receipt_v01.DiscoveryPollStatus.SUCCESS_ZERO:
        empty_204 = (
            terminal_http == 204 and page_count == 0 and raw_byte_count == 0
        )
        paged_zero = (
            terminal_2xx
            and terminal_http != 204
            and page_count >= 1
            and raw_byte_count >= 1
        )
        valid = (
            (empty_204 or paged_zero)
            and row_count == 0
            and pagination_complete
            and failure is None
            and schema is receipt_v01.SchemaConformance.CONFORMS
        )
    elif status is receipt_v01.DiscoveryPollStatus.OUTAGE:
        terminal_outage = outcome is not TerminalExchangeOutcome.HTTP_RESPONSE or (
            terminal_http in {408, 429}
            or (terminal_http is not None and 500 <= terminal_http <= 599)
        )
        valid = (
            terminal_outage
            and not prior_2xx
            and page_count == 0
            and row_count == 0
            and not pagination_complete
            and failure is not None
            and schema is receipt_v01.SchemaConformance.UNKNOWN
        )
    elif status is receipt_v01.DiscoveryPollStatus.TRUNCATED:
        progress = (
            prior_2xx
            or page_count >= 1
            or row_count >= 1
            or (terminal_2xx and schema is receipt_v01.SchemaConformance.UNKNOWN)
        )
        valid = (
            progress
            and not pagination_complete
            and (
                raw_byte_count >= 1
                or (page_count == row_count == 0 and (prior_2xx or terminal_2xx))
            )
            and failure is not None
            and schema
            in {
                receipt_v01.SchemaConformance.UNKNOWN,
                receipt_v01.SchemaConformance.DRIFT,
            }
        )
    elif status is receipt_v01.DiscoveryPollStatus.SCHEMA_CHANGE:
        valid = (
            terminal_2xx
            and failure is not None
            and schema is receipt_v01.SchemaConformance.DRIFT
            and (
                (pagination_complete and page_count >= 1)
                or (
                    not pagination_complete
                    and page_count == row_count == 0
                    and not prior_2xx
                )
            )
            and (row_count == 0 or page_count >= 1)
            and raw_byte_count >= 1
        )
    elif status is receipt_v01.DiscoveryPollStatus.PARSE_FAILURE:
        complete_non_204 = (
            terminal_2xx and terminal_http != 204 and page_count >= 1
        )
        unexpected_empty_204 = (
            terminal_http == 204
            and page_count == 0
            and row_count == 0
            and raw_byte_count == 0
        )
        valid = (
            (complete_non_204 or unexpected_empty_204)
            and pagination_complete
            and (raw_byte_count >= 1 or row_count == 0)
            and failure is not None
            and schema is receipt_v01.SchemaConformance.UNKNOWN
        )
    elif status is receipt_v01.DiscoveryPollStatus.ACCESS_DENIED:
        valid = (
            outcome is TerminalExchangeOutcome.HTTP_RESPONSE
            and terminal_http in {401, 403}
            and not prior_2xx
            and page_count == 0
            and row_count == 0
            and not pagination_complete
            and failure is not None
            and schema is receipt_v01.SchemaConformance.UNKNOWN
        )
    else:
        request_rejection = (
            outcome is TerminalExchangeOutcome.HTTP_RESPONSE
            and terminal_http is not None
            and (
                300 <= terminal_http <= 399
                or (
                    400 <= terminal_http <= 499
                    and terminal_http not in {401, 403, 408, 429}
                )
            )
        )
        valid = (
            request_rejection
            and not prior_2xx
            and page_count == 0
            and row_count == 0
            and not pagination_complete
            and failure is not None
            and schema is receipt_v01.SchemaConformance.UNKNOWN
        )
    if not valid:
        raise DiscoveryPollReceiptV02Error(f"{status.value} fields are contradictory")


def _validated_receipt_payload_bytes(raw: bytes) -> dict[str, Any]:
    payload = _strict_json_object(raw)
    _exact_keys(payload, _RECEIPT_KEYS, name="v0.2 receipt")
    if payload["schema_version"] != DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION:
        raise DiscoveryPollReceiptV02Error("v0.2 receipt schema version differs")
    _identifier(payload["ledger_id"], name="ledger ID")
    _identifier(payload["source_id"], name="source ID")
    _identifier(payload["city_id"], name="city ID")
    _digest(payload["source_registration_sha256"], name="source registration digest")
    sequence = _exact_int(
        payload["poll_sequence"],
        name="poll sequence",
        maximum=receipt_v01.MAX_POLL_RECEIPTS_PER_SEGMENT - 1,
    )
    previous = _digest(
        payload["previous_receipt_sha256"], name="previous receipt digest"
    )
    if (sequence == 0) != (previous == GENESIS_PREVIOUS_RECEIPT_SHA256):
        raise DiscoveryPollReceiptV02Error(
            "genesis marker and poll sequence disagree"
        )
    for key, name in (
        ("query_sha256", "query digest"),
        ("poll_interval_sha256", "poll interval digest"),
        ("requested_window_sha256", "requested window digest"),
        ("raw_response_sha256", "raw response digest"),
        ("source_schema_sha256", "source schema digest"),
        ("parser_sha256", "parser digest"),
        ("clock_provenance_sha256", "clock provenance digest"),
        ("transport_manifest_sha256", "transport manifest digest"),
    ):
        _digest(payload[key], name=name)
    started = _timestamp(payload["started_at"], name="started_at")
    completed = _timestamp(payload["completed_at"], name="completed_at")
    retrieved = _timestamp(payload["retrieved_at"], name="retrieved_at")
    observed = _timestamp(payload["ledger_observed_at"], name="ledger_observed_at")
    if not started <= completed <= retrieved <= observed:
        raise DiscoveryPollReceiptV02Error("poll clocks are out of order")
    source_updated = _optional_timestamp(
        payload["source_updated_at"], name="source_updated_at"
    )
    relation_value = payload["source_clock_relation"]
    if type(relation_value) is not str:
        raise TypeError("source clock relation must be an exact string")
    try:
        relation = receipt_v01.SourceClockRelation(relation_value)
    except ValueError as exc:
        raise DiscoveryPollReceiptV02Error(
            "source clock relation is not allowlisted"
        ) from exc
    expected_relation = (
        receipt_v01.SourceClockRelation.UNAVAILABLE
        if source_updated is None
        else (
            receipt_v01.SourceClockRelation.NOT_AFTER_RETRIEVED
            if source_updated <= retrieved
            else receipt_v01.SourceClockRelation.AFTER_RETRIEVED
        )
    )
    if relation is not expected_relation:
        raise DiscoveryPollReceiptV02Error(
            "source clock relation differs from recorded clocks"
        )
    _validate_status_constraints(payload)

    observed_hash = _digest(payload["receipt_sha256"], name="receipt self-hash")
    body = dict(payload)
    del body["receipt_sha256"]
    expected_hash = _sha256(_canonical_json_bytes(body, name="v0.2 receipt body"))
    if observed_hash != expected_hash:
        raise DiscoveryPollReceiptV02Error("v0.2 receipt self-hash differs")
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class DiscoveryPollReceiptV02(_FactoryArtifact):
    """Factory-issued immutable view of one canonical v0.2 receipt."""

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
    def status(self) -> receipt_v01.DiscoveryPollStatus:
        return receipt_v01.DiscoveryPollStatus(str(_receipt_payload(self)["status"]))

    @property
    def terminal_exchange_outcome(self) -> TerminalExchangeOutcome:
        return TerminalExchangeOutcome(
            str(_receipt_payload(self)["terminal_exchange_outcome"])
        )

    @property
    def terminal_http_status_code(self) -> int | None:
        value = _receipt_payload(self)["terminal_http_status_code"]
        return None if value is None else int(value)

    @property
    def prior_http_2xx_exchange_observed(self) -> bool:
        return bool(_receipt_payload(self)["prior_http_2xx_exchange_observed"])

    @property
    def page_count(self) -> int:
        return int(_receipt_payload(self)["page_count"])

    @property
    def row_count(self) -> int:
        return int(_receipt_payload(self)["row_count"])

    @property
    def ledger_observed_at(self) -> datetime:
        return _timestamp(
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
    if type(receipt) is not DiscoveryPollReceiptV02:
        raise TypeError("receipt must have exact type DiscoveryPollReceiptV02")
    if getattr(receipt, "_provenance", None) is not _RECEIPT_PROVENANCE:
        raise DiscoveryPollReceiptV02Error("v0.2 receipt was not factory-issued")
    raw = getattr(receipt, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise DiscoveryPollReceiptV02Error("v0.2 receipt sealed bytes are absent")
    return _validated_receipt_payload_bytes(raw)


def load_discovery_poll_receipt_v02(raw: object) -> DiscoveryPollReceiptV02:
    """Load one exact canonical, self-hashing v0.2 receipt."""

    if type(raw) is not bytes:
        raise TypeError("v0.2 receipt bytes must have exact type bytes")
    _validated_receipt_payload_bytes(raw)
    receipt = object.__new__(DiscoveryPollReceiptV02)
    object.__setattr__(receipt, "_canonical_bytes", bytes(raw))
    object.__setattr__(receipt, "_provenance", _RECEIPT_PROVENANCE)
    return receipt


def _transport_metadata_payload_and_terminal(
    manifest: transport.DiscoveryPollTransportManifest,
) -> tuple[dict[str, Any], dict[str, Any], bool, str]:
    if type(manifest) is not transport.DiscoveryPollTransportManifest:
        raise TypeError(
            "transport manifest must have exact type DiscoveryPollTransportManifest"
        )
    try:
        canonical_file_bytes = manifest.canonical_json_bytes()
    except (transport.TransportPageManifestError, TypeError) as exc:
        raise DiscoveryPollReceiptV02Error(
            "transport manifest metadata are invalid"
        ) from exc
    payload = json.loads(canonical_file_bytes)
    terminal_id = payload["terminal_exchange_id"]
    terminal_exchange = next(
        exchange
        for exchange in payload["exchanges"]
        if exchange["exchange_id"] == terminal_id
    )
    terminal_sequence = int(terminal_exchange["exchange_sequence"])
    prior_2xx = any(
        exchange["exchange_sequence"] < terminal_sequence
        and exchange["outcome"] == TerminalExchangeOutcome.HTTP_RESPONSE.value
        and type(exchange["http_status_code"]) is int
        and 200 <= exchange["http_status_code"] <= 299
        for exchange in payload["exchanges"]
    )
    return payload, terminal_exchange, prior_2xx, _sha256(canonical_file_bytes)


def _transport_payload_and_terminal(
    manifest: transport.DiscoveryPollTransportManifest,
    *,
    raw_bundle_bytes: object,
    parser_input_bytes: object,
) -> tuple[dict[str, Any], dict[str, Any], bool]:
    payload, terminal_exchange, prior_2xx, _full_file_sha256 = (
        _transport_metadata_payload_and_terminal(manifest)
    )
    try:
        transport.validate_discovery_poll_transport_manifest_bundles(
            manifest,
            raw_bundle_bytes=raw_bundle_bytes,
            parser_input_bytes=parser_input_bytes,
        )
    except (transport.TransportPageManifestError, TypeError) as exc:
        raise DiscoveryPollReceiptV02Error(
            "transport manifest or byte bundles are invalid"
        ) from exc
    return payload, terminal_exchange, prior_2xx


def _source_clock_relation(
    source_updated_at: datetime | None, retrieved_at: datetime
) -> receipt_v01.SourceClockRelation:
    if source_updated_at is None:
        return receipt_v01.SourceClockRelation.UNAVAILABLE
    if source_updated_at <= retrieved_at:
        return receipt_v01.SourceClockRelation.NOT_AFTER_RETRIEVED
    return receipt_v01.SourceClockRelation.AFTER_RETRIEVED


def build_discovery_poll_receipt_v02(
    *,
    transport_manifest: transport.DiscoveryPollTransportManifest,
    raw_bundle_bytes: bytes,
    parser_input_bytes: bytes,
    poll_sequence: int,
    previous_receipt_sha256: str,
    ledger_observed_at: datetime,
) -> DiscoveryPollReceiptV02:
    """Build a v0.2 receipt solely from validated transport evidence and chain fields."""

    payload, terminal, prior_2xx = _transport_payload_and_terminal(
        transport_manifest,
        raw_bundle_bytes=raw_bundle_bytes,
        parser_input_bytes=parser_input_bytes,
    )
    observed_at = _aware_utc(ledger_observed_at, name="ledger_observed_at")
    retrieved_at = _timestamp(payload["retrieved_at"], name="retrieved_at")
    source_updated_at = _optional_timestamp(
        payload["source_updated_at"], name="source_updated_at"
    )
    body: dict[str, Any] = {
        "city_id": payload["city_id"],
        "clock_provenance_sha256": payload["clock_provenance_sha256"],
        "completed_at": payload["completed_at"],
        "failure_detail_sha256": payload["failure_detail_sha256"],
        "ledger_id": payload["ledger_id"],
        "ledger_observed_at": _time_text(observed_at),
        "page_count": payload["completed_page_count"],
        "parser_sha256": payload["parser_sha256"],
        "poll_interval_sha256": payload["poll_interval_sha256"],
        "poll_sequence": poll_sequence,
        "previous_receipt_sha256": previous_receipt_sha256,
        "prior_http_2xx_exchange_observed": prior_2xx,
        "query_sha256": payload["query_sha256"],
        "requested_window_sha256": payload["requested_window_sha256"],
        "raw_response_byte_count": payload["raw_bundle_byte_count"],
        "raw_response_sha256": payload["raw_bundle_sha256"],
        "pagination_complete": payload["pagination_complete"],
        "retrieved_at": payload["retrieved_at"],
        "row_count": payload["schema_parsed_row_count"],
        "schema_version": DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION,
        "schema_conformance": payload["schema_conformance"],
        "source_id": payload["source_id"],
        "source_clock_relation": _source_clock_relation(
            source_updated_at, retrieved_at
        ).value,
        "source_registration_sha256": payload["source_registration_sha256"],
        "source_schema_sha256": payload["source_schema_sha256"],
        "source_updated_at": payload["source_updated_at"],
        "started_at": payload["started_at"],
        "status": payload["status"],
        "terminal_exchange_outcome": terminal["outcome"],
        "terminal_http_status_code": terminal["http_status_code"],
        "transport_manifest_sha256": transport_manifest.canonical_file_sha256,
    }
    body["receipt_sha256"] = _sha256(
        _canonical_json_bytes(body, name="v0.2 receipt body")
    )
    receipt = load_discovery_poll_receipt_v02(
        _canonical_json_bytes(body, name="v0.2 receipt")
    )
    validate_discovery_poll_receipt_v02_against_transport_manifest(
        receipt,
        transport_manifest=transport_manifest,
        raw_bundle_bytes=raw_bundle_bytes,
        parser_input_bytes=parser_input_bytes,
    )
    return receipt


def validate_discovery_poll_receipt_v02_raw_response(
    receipt: DiscoveryPollReceiptV02, raw_response_bytes: object
) -> None:
    """Verify one exact raw-response-bundle witness against a v0.2 receipt."""

    payload = _receipt_payload(receipt)
    if type(raw_response_bytes) is not bytes:
        raise TypeError("raw response witness must have exact type bytes")
    if len(raw_response_bytes) > receipt_v01.MAX_RAW_RESPONSE_BYTES:
        raise DiscoveryPollReceiptV02Error("raw response witness exceeds its byte cap")
    if (
        len(raw_response_bytes) != payload["raw_response_byte_count"]
        or _sha256(raw_response_bytes) != payload["raw_response_sha256"]
    ):
        raise DiscoveryPollReceiptV02Error(
            "raw response witness differs from the v0.2 receipt"
        )


def validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
    receipt: DiscoveryPollReceiptV02,
    *,
    transport_manifest: transport.DiscoveryPollTransportManifest,
) -> None:
    """Replay exact receipt/transport metadata without requiring byte witnesses.

    This metadata-only bridge proves neither the preimage of the raw-response or
    parser-input digest nor source authenticity, source-specific transformation
    correctness, or schema truth.  Those claims require evidence beyond this
    structural comparison; the full bridge below additionally requires both
    exact byte bundles but still grants none of that scientific authority.
    """

    receipt_payload = _receipt_payload(receipt)
    manifest_payload, terminal, prior_2xx, full_manifest_sha256 = (
        _transport_metadata_payload_and_terminal(transport_manifest)
    )
    if receipt_payload["transport_manifest_sha256"] != full_manifest_sha256:
        raise DiscoveryPollReceiptV02Error(
            "receipt full-file transport manifest digest differs"
        )
    shared_fields = {
        "city_id": "city_id",
        "clock_provenance_sha256": "clock_provenance_sha256",
        "completed_at": "completed_at",
        "failure_detail_sha256": "failure_detail_sha256",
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
        if receipt_payload[receipt_field] != manifest_payload[manifest_field]:
            raise DiscoveryPollReceiptV02Error(
                f"receipt field {receipt_field!r} differs from transport manifest"
            )
    source_updated_at = _optional_timestamp(
        manifest_payload["source_updated_at"], name="source_updated_at"
    )
    retrieved_at = _timestamp(manifest_payload["retrieved_at"], name="retrieved_at")
    if receipt_payload["source_clock_relation"] != _source_clock_relation(
        source_updated_at, retrieved_at
    ).value:
        raise DiscoveryPollReceiptV02Error(
            "receipt source clock relation differs from transport manifest clocks"
        )
    if receipt_payload["terminal_exchange_outcome"] != terminal["outcome"]:
        raise DiscoveryPollReceiptV02Error(
            "receipt terminal exchange outcome differs from transport manifest"
        )
    if receipt_payload["terminal_http_status_code"] != terminal["http_status_code"]:
        raise DiscoveryPollReceiptV02Error(
            "receipt terminal HTTP status differs from transport manifest"
        )
    if receipt_payload["prior_http_2xx_exchange_observed"] is not prior_2xx:
        raise DiscoveryPollReceiptV02Error(
            "receipt prior HTTP 2xx history differs from transport manifest"
        )


def validate_discovery_poll_receipt_v02_against_transport_manifest(
    receipt: DiscoveryPollReceiptV02,
    *,
    transport_manifest: transport.DiscoveryPollTransportManifest,
    raw_bundle_bytes: object,
    parser_input_bytes: object,
) -> None:
    """Replay exact shared metadata and both byte bundles."""

    validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
        receipt, transport_manifest=transport_manifest
    )
    try:
        transport.validate_discovery_poll_transport_manifest_bundles(
            transport_manifest,
            raw_bundle_bytes=raw_bundle_bytes,
            parser_input_bytes=parser_input_bytes,
        )
    except (transport.TransportPageManifestError, TypeError) as exc:
        raise DiscoveryPollReceiptV02Error(
            "transport manifest or byte bundles are invalid"
        ) from exc
    validate_discovery_poll_receipt_v02_raw_response(receipt, raw_bundle_bytes)


__all__ = [
    "DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION",
    "GENESIS_PREVIOUS_RECEIPT_SHA256",
    "MAX_RECEIPT_V02_CANONICAL_BYTES",
    "DiscoveryPollReceiptV02",
    "DiscoveryPollReceiptV02Error",
    "TerminalExchangeOutcome",
    "build_discovery_poll_receipt_v02",
    "load_discovery_poll_receipt_v02",
    "validate_discovery_poll_receipt_v02_against_transport_manifest",
    "validate_discovery_poll_receipt_v02_metadata_against_transport_manifest",
    "validate_discovery_poll_receipt_v02_raw_response",
]
