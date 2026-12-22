"""Bounded cross-segment integrity chain for F-H1 discovery-poll receipts.

This v0.2 module connects unchanged v0.1 receipt-ledger segments through a
self-hashing manifest chain.  Every segment remains an exact v0.1 ledger with
local positions ``0..n-1`` and its own zero-linked genesis receipt.  The v0.2
manifest separately binds a global stream extent, segment index, exact segment
bytes, fixed source/city/query/cadence identity, endpoints, and the preceding
manifest and receipt tail.  An ordered corpus validator replays each v0.1
segment and every cross-segment manifest anchor.  The fixed ``ledger_id`` is
the global stream identity.  ``first_global_position`` and
``last_global_position`` count retained receipts; they are not scheduled
cadence-slot identifiers.

The module is offline, non-authorizing infrastructure.  It does not contact a
source, validate the internal transport/page-manifest schema, prove upstream
availability or clock synchronization, establish polling-window continuity,
classify traffic events, create a scientific cohort, or produce a scientific
result.  It cannot detect an intended polling attempt that was never started;
that requires a separately frozen cadence-slot/coverage ledger.  Status counts
summarize caller declarations only, and ``SUCCESS_ZERO`` means only that the
declared, retained query result had zero rows under the expected schema, not
that there were zero traffic incidents or zero supply-loss events.

The required ``expected_tail_manifest`` detects a supplied corpus that is a
rollback, reordered branch, or coherent alternative to that exact anchor only
when the anchor was retained independently before validation.  Without such
external retention, an internally coherent suffix deletion or replacement is
indistinguishable from the intended history.  SHA-256 links also do not prove
when bytes were created or by whom.  This module does not implement file
publication, concurrent-writer exclusion, crash recovery, power-loss
durability, segment rotation, or an incremental collector and is not a
production acquisition system.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any, Final

from .fh1_discovery_poll_ledger import (
    GENESIS_PREVIOUS_RECEIPT_SHA256,
    MAX_LEDGER_JSONL_BYTES,
    MAX_MANIFEST_CANONICAL_BYTES,
    MAX_POLL_RECEIPTS_PER_SEGMENT,
    DiscoveryPollLedgerError,
    DiscoveryPollReceipt,
    DiscoveryPollStatus,
    load_unanchored_discovery_poll_ledger_jsonl,
    parse_discovery_poll_utc_timestamp,
)

DISCOVERY_POLL_SEGMENT_MANIFEST_SCHEMA_VERSION: Final = (
    "FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.2"
)
GENESIS_PREVIOUS_SEGMENT_MANIFEST_SHA256: Final = "0" * 64
MAX_DISCOVERY_POLL_GLOBAL_POSITION: Final = (1 << 63) - 1
MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS: Final = 10_000
MAX_DISCOVERY_POLL_CORPUS_RECEIPTS: Final = 1_000_000
MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES: Final = 1024 * 1024 * 1024

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_SEGMENT_MANIFEST_PROVENANCE = object()

_IDENTITY_FIELDS: Final = (
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
)
_PREVIOUS_TIME_FIELDS: Final = (
    "previous_segment_last_started_at",
    "previous_segment_last_completed_at",
    "previous_segment_last_retrieved_at",
    "previous_segment_last_ledger_observed_at",
)
_SEGMENT_MANIFEST_KEYS: Final = {
    "city_id",
    "first_completed_at",
    "first_ledger_observed_at",
    "first_previous_receipt_sha256",
    "first_receipt_sha256",
    "first_global_position",
    "first_requested_window_sha256",
    "first_retrieved_at",
    "first_segment_position",
    "first_started_at",
    "first_transport_manifest_sha256",
    "last_completed_at",
    "last_ledger_observed_at",
    "last_requested_window_sha256",
    "last_global_position",
    "last_retrieved_at",
    "last_segment_position",
    "last_started_at",
    "last_transport_manifest_sha256",
    "ledger_id",
    "manifest_sha256",
    "poll_interval_sha256",
    "previous_segment_last_completed_at",
    "previous_segment_last_ledger_observed_at",
    "previous_segment_last_retrieved_at",
    "previous_segment_last_global_position",
    "previous_segment_last_started_at",
    "previous_segment_manifest_sha256",
    "previous_segment_tail_receipt_sha256",
    "query_sha256",
    "receipt_count",
    "schema_version",
    "segment_index",
    "segment_jsonl_byte_count",
    "segment_jsonl_sha256",
    "source_id",
    "source_registration_sha256",
    "status_counts",
    "tail_receipt_sha256",
}


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(
    value: object,
    *,
    name: str,
    maximum: int = MAX_MANIFEST_CANONICAL_BYTES,
) -> bytes:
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
        raise DiscoveryPollLedgerError(f"{name} is not finite JSON") from exc
    if len(raw) > maximum:
        raise DiscoveryPollLedgerError(f"{name} exceeds its canonical byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise DiscoveryPollLedgerError(f"duplicate JSON key {key!r}")
        value[key] = child
    return value


def _reject_json_constant(value: str) -> object:
    raise DiscoveryPollLedgerError(f"non-finite JSON constant {value!r} is forbidden")


def _strict_json_object(
    raw: bytes,
    *,
    name: str,
    maximum: int = MAX_MANIFEST_CANONICAL_BYTES,
) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError(f"{name} must have exact type bytes")
    if (
        not raw
        or len(raw) > maximum
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise DiscoveryPollLedgerError(
            f"{name} must be one bounded LF-terminated JSON object"
        )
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
    if _canonical_json_bytes(value, name=name, maximum=maximum) != raw:
        raise DiscoveryPollLedgerError(f"{name} is not canonical JSON")
    return value


def _exact_int(
    value: object,
    *,
    name: str,
    minimum: int = 0,
    maximum: int = MAX_DISCOVERY_POLL_GLOBAL_POSITION,
) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if value < minimum or value > maximum:
        raise DiscoveryPollLedgerError(f"{name} is outside its allowed bounds")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise DiscoveryPollLedgerError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise DiscoveryPollLedgerError(f"{name} is not a safe identifier")
    return value


def _time_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _time(value: object, *, name: str) -> datetime:
    return parse_discovery_poll_utc_timestamp(value, name=name)


def _identity_from_receipt(receipt: DiscoveryPollReceipt) -> tuple[str, ...]:
    return (
        receipt.ledger_id,
        receipt.source_id,
        receipt.city_id,
        receipt.source_registration_sha256,
        receipt.query_sha256,
        receipt.poll_interval_sha256,
    )


def _identity_from_manifest(payload: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(payload[name]) for name in _IDENTITY_FIELDS)


def _load_segment_receipts(
    raw: object,
    *,
    expected_identity: tuple[str, ...] | None,
    previous_started_at: datetime | None,
    previous_ledger_observed_at: datetime | None,
) -> tuple[DiscoveryPollReceipt, ...]:
    receipts = load_unanchored_discovery_poll_ledger_jsonl(raw)
    if not receipts:
        raise DiscoveryPollLedgerError("discovery poll segment must not be empty")
    first = receipts[0]
    if expected_identity is not None and _identity_from_receipt(first) != expected_identity:
        raise DiscoveryPollLedgerError("fixed source/city/query/cadence identity drifted")
    if previous_started_at is not None and first.started_at < previous_started_at:
        raise DiscoveryPollLedgerError("attempt start clock regressed across segments")
    if (
        previous_ledger_observed_at is not None
        and first.ledger_observed_at < previous_ledger_observed_at
    ):
        raise DiscoveryPollLedgerError("ledger observation clock regressed across segments")
    return receipts


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class DiscoveryPollSegmentManifest(_FactoryArtifact):
    """Factory-issued immutable anchor for one non-empty JSONL segment."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _segment_manifest_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def manifest_sha256(self) -> str:
        return str(_segment_manifest_payload(self)["manifest_sha256"])

    @property
    def segment_index(self) -> int:
        return int(_segment_manifest_payload(self)["segment_index"])

    @property
    def receipt_count(self) -> int:
        return int(_segment_manifest_payload(self)["receipt_count"])

    @property
    def first_global_position(self) -> int:
        return int(_segment_manifest_payload(self)["first_global_position"])

    @property
    def last_global_position(self) -> int:
        return int(_segment_manifest_payload(self)["last_global_position"])

    @property
    def tail_receipt_sha256(self) -> str:
        return str(_segment_manifest_payload(self)["tail_receipt_sha256"])

    @property
    def previous_segment_manifest_sha256(self) -> str:
        return str(_segment_manifest_payload(self)["previous_segment_manifest_sha256"])


def _validate_endpoint_clocks(payload: dict[str, Any], *, prefix: str) -> tuple[datetime, ...]:
    clocks = tuple(
        _time(payload[f"{prefix}_{name}"], name=f"manifest {prefix}_{name}")
        for name in ("started_at", "completed_at", "retrieved_at", "ledger_observed_at")
    )
    if not clocks[0] <= clocks[1] <= clocks[2] <= clocks[3]:
        raise DiscoveryPollLedgerError(f"manifest {prefix} endpoint clocks are out of order")
    return clocks


def _validated_segment_manifest_payload_bytes(raw: bytes) -> dict[str, Any]:
    payload = _strict_json_object(raw, name="discovery poll segment manifest")
    if set(payload) != _SEGMENT_MANIFEST_KEYS:
        raise DiscoveryPollLedgerError("discovery poll segment manifest has an unexpected schema")
    if payload["schema_version"] != DISCOVERY_POLL_SEGMENT_MANIFEST_SCHEMA_VERSION:
        raise DiscoveryPollLedgerError("segment manifest schema version differs")

    segment_index = _exact_int(payload["segment_index"], name="segment index")
    count = _exact_int(
        payload["receipt_count"],
        name="segment receipt count",
        minimum=1,
        maximum=MAX_POLL_RECEIPTS_PER_SEGMENT,
    )
    first_global_position = _exact_int(
        payload["first_global_position"], name="first global position"
    )
    last_global_position = _exact_int(
        payload["last_global_position"], name="last global position"
    )
    first_position = _exact_int(
        payload["first_segment_position"],
        name="first segment position",
        maximum=MAX_POLL_RECEIPTS_PER_SEGMENT - 1,
    )
    last_position = _exact_int(
        payload["last_segment_position"],
        name="last segment position",
        maximum=MAX_POLL_RECEIPTS_PER_SEGMENT - 1,
    )
    if first_global_position > MAX_DISCOVERY_POLL_GLOBAL_POSITION - (count - 1):
        raise DiscoveryPollLedgerError("segment global extent exceeds its cap")
    if last_global_position != first_global_position + count - 1:
        raise DiscoveryPollLedgerError("segment global extent differs from receipt count")
    if first_position != 0 or last_position != count - 1:
        raise DiscoveryPollLedgerError("segment line-position extent differs from receipt count")
    if segment_index > first_global_position:
        raise DiscoveryPollLedgerError("segment index exceeds its first global position")

    _identifier(payload["ledger_id"], name="manifest ledger ID")
    _identifier(payload["source_id"], name="manifest source ID")
    _identifier(payload["city_id"], name="manifest city ID")
    _digest(payload["source_registration_sha256"], name="source registration digest")
    _digest(payload["query_sha256"], name="query digest")
    _digest(payload["poll_interval_sha256"], name="poll interval digest")
    previous_manifest = _digest(
        payload["previous_segment_manifest_sha256"],
        name="previous segment manifest digest",
    )
    previous_tail = _digest(
        payload["previous_segment_tail_receipt_sha256"],
        name="previous segment tail digest",
    )
    first_previous = _digest(
        payload["first_previous_receipt_sha256"],
        name="first previous receipt digest",
    )
    _digest(payload["first_receipt_sha256"], name="first receipt digest")
    _digest(payload["tail_receipt_sha256"], name="tail receipt digest")
    _digest(payload["first_requested_window_sha256"], name="first window digest")
    _digest(payload["last_requested_window_sha256"], name="last window digest")
    _digest(payload["first_transport_manifest_sha256"], name="first transport digest")
    _digest(payload["last_transport_manifest_sha256"], name="last transport digest")
    _digest(payload["segment_jsonl_sha256"], name="segment JSONL digest")
    _exact_int(
        payload["segment_jsonl_byte_count"],
        name="segment JSONL byte count",
        minimum=1,
        maximum=MAX_LEDGER_JSONL_BYTES,
    )

    counts = payload["status_counts"]
    expected_statuses = {status.value for status in DiscoveryPollStatus}
    if type(counts) is not dict or set(counts) != expected_statuses:
        raise DiscoveryPollLedgerError("segment status counts have an unexpected schema")
    checked_counts = [
        _exact_int(
            value,
            name=f"{status} count",
            maximum=MAX_POLL_RECEIPTS_PER_SEGMENT,
        )
        for status, value in counts.items()
    ]
    if sum(checked_counts) != count:
        raise DiscoveryPollLedgerError("segment status counts do not sum to receipt count")

    first_clocks = _validate_endpoint_clocks(payload, prefix="first")
    last_clocks = _validate_endpoint_clocks(payload, prefix="last")
    if first_clocks[0] > last_clocks[0] or first_clocks[3] > last_clocks[3]:
        raise DiscoveryPollLedgerError("segment monotone endpoint clocks regressed")

    previous_global_position = payload["previous_segment_last_global_position"]
    previous_time_values = tuple(payload[name] for name in _PREVIOUS_TIME_FIELDS)
    if first_previous != GENESIS_PREVIOUS_RECEIPT_SHA256:
        raise DiscoveryPollLedgerError("segment genesis receipt marker differs")
    if segment_index == 0:
        if (
            first_global_position != 0
            or previous_manifest != GENESIS_PREVIOUS_SEGMENT_MANIFEST_SHA256
            or previous_tail != GENESIS_PREVIOUS_RECEIPT_SHA256
            or previous_global_position is not None
            or any(value is not None for value in previous_time_values)
        ):
            raise DiscoveryPollLedgerError("genesis segment anchors are contradictory")
    else:
        if (
            first_global_position == 0
            or previous_manifest == GENESIS_PREVIOUS_SEGMENT_MANIFEST_SHA256
            or previous_tail == GENESIS_PREVIOUS_RECEIPT_SHA256
            or previous_global_position is None
            or any(value is None for value in previous_time_values)
        ):
            raise DiscoveryPollLedgerError("continuation segment anchors are incomplete")
        checked_previous_global_position = _exact_int(
            previous_global_position,
            name="previous segment last global position",
        )
        if checked_previous_global_position + 1 != first_global_position:
            raise DiscoveryPollLedgerError("cross-segment global extent is not contiguous")
        previous_clocks = tuple(
            _time(value, name=f"manifest {name}")
            for name, value in zip(_PREVIOUS_TIME_FIELDS, previous_time_values, strict=True)
        )
        if not previous_clocks[0] <= previous_clocks[1] <= previous_clocks[2] <= previous_clocks[3]:
            raise DiscoveryPollLedgerError("previous segment terminal clocks are out of order")
        if first_clocks[0] < previous_clocks[0]:
            raise DiscoveryPollLedgerError("attempt start clock regressed across segments")
        if first_clocks[3] < previous_clocks[3]:
            raise DiscoveryPollLedgerError("ledger observation clock regressed across segments")

    observed = _digest(payload["manifest_sha256"], name="segment manifest self-hash")
    body = dict(payload)
    del body["manifest_sha256"]
    if observed != _sha256(_canonical_json_bytes(body, name="segment manifest body")):
        raise DiscoveryPollLedgerError("segment manifest self-hash differs")
    return payload


def _segment_manifest_payload(manifest: object) -> dict[str, Any]:
    if type(manifest) is not DiscoveryPollSegmentManifest:
        raise TypeError("manifest must have exact type DiscoveryPollSegmentManifest")
    if getattr(manifest, "_provenance", None) is not _SEGMENT_MANIFEST_PROVENANCE:
        raise DiscoveryPollLedgerError("segment manifest was not factory-issued")
    raw = getattr(manifest, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise DiscoveryPollLedgerError("segment manifest sealed bytes are absent")
    return _validated_segment_manifest_payload_bytes(raw)


def load_discovery_poll_segment_manifest(raw: object) -> DiscoveryPollSegmentManifest:
    """Load one exact canonical, self-hashing v0.2 segment manifest."""

    if type(raw) is not bytes:
        raise TypeError("segment manifest bytes must have exact type bytes")
    _validated_segment_manifest_payload_bytes(raw)
    manifest = object.__new__(DiscoveryPollSegmentManifest)
    object.__setattr__(manifest, "_canonical_bytes", bytes(raw))
    object.__setattr__(manifest, "_provenance", _SEGMENT_MANIFEST_PROVENANCE)
    return manifest


def _previous_anchor_from_manifest(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "manifest_sha256": payload["manifest_sha256"],
        "tail_receipt_sha256": payload["tail_receipt_sha256"],
        "last_global_position": payload["last_global_position"],
        "last_started_at": payload["last_started_at"],
        "last_completed_at": payload["last_completed_at"],
        "last_retrieved_at": payload["last_retrieved_at"],
        "last_ledger_observed_at": payload["last_ledger_observed_at"],
    }


def _previous_anchor_from_segment_fields(payload: dict[str, Any]) -> dict[str, Any] | None:
    if payload["segment_index"] == 0:
        return None
    return {
        "manifest_sha256": payload["previous_segment_manifest_sha256"],
        "tail_receipt_sha256": payload["previous_segment_tail_receipt_sha256"],
        "last_global_position": payload[
            "previous_segment_last_global_position"
        ],
        "last_started_at": payload["previous_segment_last_started_at"],
        "last_completed_at": payload["previous_segment_last_completed_at"],
        "last_retrieved_at": payload["previous_segment_last_retrieved_at"],
        "last_ledger_observed_at": payload[
            "previous_segment_last_ledger_observed_at"
        ],
    }


def _manifest_body_from_segment(
    raw: bytes,
    receipts: tuple[DiscoveryPollReceipt, ...],
    *,
    segment_index: int,
    previous_anchor: dict[str, Any] | None,
) -> dict[str, Any]:
    first = receipts[0]
    last = receipts[-1]
    counts = {status.value: 0 for status in DiscoveryPollStatus}
    for receipt in receipts:
        counts[receipt.status.value] += 1
    if previous_anchor is None:
        previous_manifest_sha256 = GENESIS_PREVIOUS_SEGMENT_MANIFEST_SHA256
        previous_tail_sha256 = GENESIS_PREVIOUS_RECEIPT_SHA256
        previous_global_position: int | None = None
        first_global_position = 0
        previous_started: str | None = None
        previous_completed: str | None = None
        previous_retrieved: str | None = None
        previous_observed: str | None = None
    else:
        previous_manifest_sha256 = str(previous_anchor["manifest_sha256"])
        previous_tail_sha256 = str(previous_anchor["tail_receipt_sha256"])
        previous_global_position = int(previous_anchor["last_global_position"])
        if previous_global_position == MAX_DISCOVERY_POLL_GLOBAL_POSITION:
            raise DiscoveryPollLedgerError("global poll position is exhausted")
        first_global_position = previous_global_position + 1
        previous_started = str(previous_anchor["last_started_at"])
        previous_completed = str(previous_anchor["last_completed_at"])
        previous_retrieved = str(previous_anchor["last_retrieved_at"])
        previous_observed = str(previous_anchor["last_ledger_observed_at"])
    if first_global_position > MAX_DISCOVERY_POLL_GLOBAL_POSITION - (len(receipts) - 1):
        raise DiscoveryPollLedgerError("segment global extent exceeds its cap")
    last_global_position = first_global_position + len(receipts) - 1
    return {
        "city_id": first.city_id,
        "first_completed_at": _time_text(first.completed_at),
        "first_ledger_observed_at": _time_text(first.ledger_observed_at),
        "first_previous_receipt_sha256": first.previous_receipt_sha256,
        "first_receipt_sha256": first.receipt_sha256,
        "first_global_position": first_global_position,
        "first_requested_window_sha256": first.requested_window_sha256,
        "first_retrieved_at": _time_text(first.retrieved_at),
        "first_segment_position": 0,
        "first_started_at": _time_text(first.started_at),
        "first_transport_manifest_sha256": first.transport_manifest_sha256,
        "last_completed_at": _time_text(last.completed_at),
        "last_ledger_observed_at": _time_text(last.ledger_observed_at),
        "last_global_position": last_global_position,
        "last_requested_window_sha256": last.requested_window_sha256,
        "last_retrieved_at": _time_text(last.retrieved_at),
        "last_segment_position": len(receipts) - 1,
        "last_started_at": _time_text(last.started_at),
        "last_transport_manifest_sha256": last.transport_manifest_sha256,
        "ledger_id": first.ledger_id,
        "poll_interval_sha256": first.poll_interval_sha256,
        "previous_segment_last_completed_at": previous_completed,
        "previous_segment_last_ledger_observed_at": previous_observed,
        "previous_segment_last_retrieved_at": previous_retrieved,
        "previous_segment_last_global_position": previous_global_position,
        "previous_segment_last_started_at": previous_started,
        "previous_segment_manifest_sha256": previous_manifest_sha256,
        "previous_segment_tail_receipt_sha256": previous_tail_sha256,
        "query_sha256": first.query_sha256,
        "receipt_count": len(receipts),
        "schema_version": DISCOVERY_POLL_SEGMENT_MANIFEST_SCHEMA_VERSION,
        "segment_index": segment_index,
        "segment_jsonl_byte_count": len(raw),
        "segment_jsonl_sha256": _sha256(raw),
        "source_id": first.source_id,
        "source_registration_sha256": first.source_registration_sha256,
        "status_counts": counts,
        "tail_receipt_sha256": last.receipt_sha256,
    }


def build_discovery_poll_segment_manifest(
    raw: object,
    *,
    segment_index: int,
    previous_manifest: DiscoveryPollSegmentManifest | None,
) -> DiscoveryPollSegmentManifest:
    """Build an immutable manifest while replaying its predecessor anchors."""

    checked_index = _exact_int(segment_index, name="segment index")
    if previous_manifest is None:
        if checked_index != 0:
            raise DiscoveryPollLedgerError("only segment zero may omit a predecessor")
        expected_identity = None
        previous_start = None
        previous_observed = None
        previous_anchor = None
    else:
        previous_payload = _segment_manifest_payload(previous_manifest)
        if checked_index != int(previous_payload["segment_index"]) + 1:
            raise DiscoveryPollLedgerError("segment index is not contiguous")
        expected_identity = _identity_from_manifest(previous_payload)
        previous_start = _time(
            previous_payload["last_started_at"], name="previous last_started_at"
        )
        previous_observed = _time(
            previous_payload["last_ledger_observed_at"],
            name="previous last_ledger_observed_at",
        )
        previous_anchor = _previous_anchor_from_manifest(previous_payload)
    receipts = _load_segment_receipts(
        raw,
        expected_identity=expected_identity,
        previous_started_at=previous_start,
        previous_ledger_observed_at=previous_observed,
    )
    body = _manifest_body_from_segment(
        raw,
        receipts,
        segment_index=checked_index,
        previous_anchor=previous_anchor,
    )
    body["manifest_sha256"] = _sha256(
        _canonical_json_bytes(body, name="segment manifest body")
    )
    return load_discovery_poll_segment_manifest(
        _canonical_json_bytes(body, name="discovery poll segment manifest")
    )


def validate_discovery_poll_segment_jsonl(
    raw: object,
    *,
    expected_manifest: DiscoveryPollSegmentManifest,
) -> tuple[DiscoveryPollReceipt, ...]:
    """Replay one exact segment against its manifest, but not its predecessor file."""

    payload = _segment_manifest_payload(expected_manifest)
    previous_anchor = _previous_anchor_from_segment_fields(payload)
    receipts = _load_segment_receipts(
        raw,
        expected_identity=_identity_from_manifest(payload),
        previous_started_at=(
            None
            if previous_anchor is None
            else _time(previous_anchor["last_started_at"], name="previous last_started_at")
        ),
        previous_ledger_observed_at=(
            None
            if previous_anchor is None
            else _time(
                previous_anchor["last_ledger_observed_at"],
                name="previous last_ledger_observed_at",
            )
        ),
    )
    body = _manifest_body_from_segment(
        raw,
        receipts,
        segment_index=int(payload["segment_index"]),
        previous_anchor=previous_anchor,
    )
    body["manifest_sha256"] = _sha256(
        _canonical_json_bytes(body, name="segment manifest body")
    )
    regenerated = _canonical_json_bytes(body, name="discovery poll segment manifest")
    if regenerated != expected_manifest.canonical_json_bytes():
        raise DiscoveryPollLedgerError("segment JSONL differs from its exact manifest anchor")
    return receipts


def _snapshot_segments(
    segments: object,
) -> tuple[tuple[bytes, DiscoveryPollSegmentManifest], ...]:
    if type(segments) is not tuple:
        raise TypeError("segments must be an exact tuple of exact pairs")
    if not segments:
        raise DiscoveryPollLedgerError("segment corpus must not be empty")
    if len(segments) > MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS:
        raise DiscoveryPollLedgerError("segment corpus exceeds its segment cap")
    checked: list[tuple[bytes, DiscoveryPollSegmentManifest]] = []
    for item in segments:
        if type(item) is not tuple or len(item) != 2:
            raise TypeError("each corpus item must be an exact (bytes, manifest) tuple")
        raw, manifest = item
        if type(raw) is not bytes:
            raise TypeError("segment corpus JSONL entries must have exact type bytes")
        _segment_manifest_payload(manifest)
        checked.append((raw, manifest))
    return tuple(checked)


def _validate_predecessor_anchor(
    current: dict[str, Any], previous: dict[str, Any]
) -> None:
    expected = {
        "previous_segment_manifest_sha256": previous["manifest_sha256"],
        "previous_segment_tail_receipt_sha256": previous["tail_receipt_sha256"],
        "previous_segment_last_global_position": previous[
            "last_global_position"
        ],
        "previous_segment_last_started_at": previous["last_started_at"],
        "previous_segment_last_completed_at": previous["last_completed_at"],
        "previous_segment_last_retrieved_at": previous["last_retrieved_at"],
        "previous_segment_last_ledger_observed_at": previous[
            "last_ledger_observed_at"
        ],
    }
    if any(current[name] != value for name, value in expected.items()):
        raise DiscoveryPollLedgerError("cross-segment predecessor anchor differs")


def _replay_segment_corpus(
    segments: object,
) -> tuple[tuple[DiscoveryPollReceipt, ...], ...]:
    snapshot = _snapshot_segments(segments)
    replayed: list[tuple[DiscoveryPollReceipt, ...]] = []
    previous_payload: dict[str, Any] | None = None
    fixed_identity: tuple[str, ...] | None = None
    manifest_hashes: set[str] = set()
    receipt_hashes: set[str] = set()
    total_receipts = 0
    total_bytes = 0
    for position, (raw, manifest) in enumerate(snapshot):
        payload = _segment_manifest_payload(manifest)
        if int(payload["segment_index"]) != position:
            raise DiscoveryPollLedgerError("segment corpus has a gap or reorder")
        identity = _identity_from_manifest(payload)
        if fixed_identity is None:
            fixed_identity = identity
        elif identity != fixed_identity:
            raise DiscoveryPollLedgerError(
                "fixed corpus source/city/query/cadence identity drifted"
            )
        if previous_payload is not None:
            _validate_predecessor_anchor(payload, previous_payload)
        manifest_sha256 = str(payload["manifest_sha256"])
        if manifest_sha256 in manifest_hashes:
            raise DiscoveryPollLedgerError("segment manifest replay or fork is present")
        receipts = validate_discovery_poll_segment_jsonl(raw, expected_manifest=manifest)
        for receipt in receipts:
            if receipt.receipt_sha256 in receipt_hashes:
                raise DiscoveryPollLedgerError("receipt replay or fork is present")
            receipt_hashes.add(receipt.receipt_sha256)
        total_receipts += len(receipts)
        total_bytes += len(raw)
        if total_receipts > MAX_DISCOVERY_POLL_CORPUS_RECEIPTS:
            raise DiscoveryPollLedgerError("segment corpus exceeds its receipt cap")
        if total_bytes > MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES:
            raise DiscoveryPollLedgerError("segment corpus exceeds its JSONL byte cap")
        replayed.append(receipts)
        manifest_hashes.add(manifest_sha256)
        previous_payload = payload
    return tuple(replayed)


def load_unanchored_discovery_poll_segment_corpus(
    segments: object,
) -> tuple[tuple[DiscoveryPollReceipt, ...], ...]:
    """Replay an ordered corpus without claiming suffix completeness.

    A coherent rollback or replacement cannot be detected by this unanchored
    function.  Use :func:`validate_discovery_poll_segment_corpus` with a
    separately retained tail manifest whenever completeness matters.
    """

    return _replay_segment_corpus(segments)


def validate_discovery_poll_segment_corpus(
    segments: object,
    *,
    expected_tail_manifest: DiscoveryPollSegmentManifest,
) -> tuple[tuple[DiscoveryPollReceipt, ...], ...]:
    """Replay a complete ordered corpus against an externally retained tail."""

    expected_tail_payload = _segment_manifest_payload(expected_tail_manifest)
    snapshot = _snapshot_segments(segments)
    replayed = _replay_segment_corpus(snapshot)
    actual_tail = snapshot[-1][1]
    if actual_tail.canonical_json_bytes() != expected_tail_manifest.canonical_json_bytes():
        raise DiscoveryPollLedgerError("segment corpus differs from its external tail anchor")
    if int(expected_tail_payload["segment_index"]) + 1 != len(snapshot):
        raise DiscoveryPollLedgerError("external tail segment extent differs from corpus")
    return replayed


__all__ = [
    "DISCOVERY_POLL_SEGMENT_MANIFEST_SCHEMA_VERSION",
    "GENESIS_PREVIOUS_SEGMENT_MANIFEST_SHA256",
    "MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES",
    "MAX_DISCOVERY_POLL_CORPUS_RECEIPTS",
    "MAX_DISCOVERY_POLL_GLOBAL_POSITION",
    "MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS",
    "DiscoveryPollSegmentManifest",
    "build_discovery_poll_segment_manifest",
    "load_discovery_poll_segment_manifest",
    "load_unanchored_discovery_poll_segment_corpus",
    "validate_discovery_poll_segment_corpus",
    "validate_discovery_poll_segment_jsonl",
]
