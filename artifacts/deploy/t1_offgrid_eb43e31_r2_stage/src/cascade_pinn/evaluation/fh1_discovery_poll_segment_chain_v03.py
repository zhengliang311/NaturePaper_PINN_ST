"""Pure-v0.2 cross-segment integrity chain for F-H1 discovery polls.

Each non-empty segment is an exact homogeneous
``FH1-DISCOVERY-POLL-RECEIPT-v0.2`` JSONL ledger.  Receipt sequence and receipt
links restart locally at ``0`` and the all-zero genesis marker in every
segment; the v0.3 segment manifest supplies the separate, contiguous global
position and predecessor chain.  A predecessor link is SHA-256 over the
predecessor's *complete canonical manifest file*, whereas
``segment_manifest_body_sha256`` is the current manifest's internal body hash.
Those two digest domains are intentionally distinct.

Only attempt-start and ledger-observation clocks must not regress across
segments.  Completion and retrieval clocks may regress because scheduled
attempts can overlap.  Fixed stream/source/city/registration/query/cadence
identity is replayed across the complete corpus.  An independently retained
exact tail manifest is required to detect a coherent suffix rollback or
alternative branch relative to that anchor.

This module is bounded, offline integrity infrastructure.  It does not access
an upstream source, publish or rotate files, prove request transmission,
source completeness, event eligibility, clock synchronization, or scientific
sampling validity.  Status counts summarize structurally valid receipt
declarations only.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, Final

from . import fh1_discovery_poll_ledger_v02 as ledger_v02
from . import fh1_discovery_poll_receipt_v02 as receipt_v02

DISCOVERY_POLL_SEGMENT_MANIFEST_V03_SCHEMA_VERSION: Final = (
    "FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.3"
)
RECEIPT_SCHEMA_VERSION: Final = receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION
GENESIS_PREVIOUS_SEGMENT_MANIFEST_FILE_SHA256: Final = "0" * 64
GENESIS_PREVIOUS_RECEIPT_SHA256: Final = ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256

MAX_DISCOVERY_POLL_GLOBAL_POSITION: Final = (1 << 63) - 1
MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS: Final = 10_000
MAX_DISCOVERY_POLL_CORPUS_RECEIPTS: Final = 1_000_000
MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES: Final = 1024 * 1024 * 1024
MAX_SEGMENT_MANIFEST_V03_CANONICAL_BYTES: Final = (
    ledger_v02.MAX_LEDGER_MANIFEST_V02_CANONICAL_BYTES
)

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_UTC_TIMESTAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z\Z",
    re.ASCII,
)
_MANIFEST_PROVENANCE = object()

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
_STATUS_VALUES: Final = (
    "SUCCESS_ROWS",
    "SUCCESS_ZERO",
    "OUTAGE",
    "TRUNCATED",
    "SCHEMA_CHANGE",
    "PARSE_FAILURE",
    "ACCESS_DENIED",
    "REQUEST_REJECTED",
)

# Frozen 40-field schema.  JSON serialization is lexicographically sorted, so
# this set expresses exact membership rather than wire order.
_SEGMENT_MANIFEST_KEYS: Final = {
    "schema_version",
    "receipt_schema_version",
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
    "segment_index",
    "receipt_count",
    "segment_jsonl_byte_count",
    "segment_jsonl_sha256",
    "first_segment_position",
    "last_segment_position",
    "first_global_position",
    "last_global_position",
    "status_counts",
    "first_previous_receipt_sha256",
    "first_receipt_sha256",
    "tail_receipt_sha256",
    "first_requested_window_sha256",
    "last_requested_window_sha256",
    "first_transport_manifest_sha256",
    "last_transport_manifest_sha256",
    "first_started_at",
    "first_completed_at",
    "first_retrieved_at",
    "first_ledger_observed_at",
    "last_started_at",
    "last_completed_at",
    "last_retrieved_at",
    "last_ledger_observed_at",
    "previous_segment_manifest_file_sha256",
    "previous_segment_tail_receipt_sha256",
    "previous_segment_last_global_position",
    "previous_segment_last_started_at",
    "previous_segment_last_completed_at",
    "previous_segment_last_retrieved_at",
    "previous_segment_last_ledger_observed_at",
    "segment_manifest_body_sha256",
}


class DiscoveryPollSegmentChainV03Error(ValueError):
    """Raised when a pure-v0.2 segment or v0.3 chain cannot be replayed."""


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
    except (TypeError, ValueError, RecursionError) as exc:
        raise DiscoveryPollSegmentChainV03Error(f"{name} is not finite JSON") from exc
    if len(raw) > MAX_SEGMENT_MANIFEST_V03_CANONICAL_BYTES:
        raise DiscoveryPollSegmentChainV03Error(
            f"{name} exceeds its canonical byte cap"
        )
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise DiscoveryPollSegmentChainV03Error(f"duplicate JSON key {key!r}")
        value[key] = child
    return value


def _reject_json_constant(value: str) -> object:
    raise DiscoveryPollSegmentChainV03Error(
        f"non-finite JSON constant {value!r} is forbidden"
    )


def _strict_json_object(raw: object) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("v0.3 segment manifest bytes must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_SEGMENT_MANIFEST_V03_CANONICAL_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment manifest must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, DiscoveryPollSegmentChainV03Error):
            raise
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment manifest is invalid JSON"
        ) from exc
    if type(value) is not dict:
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment manifest root must be an exact object"
        )
    if _canonical_json_bytes(value, name="v0.3 segment manifest") != raw:
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment manifest is not canonical JSON"
        )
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
        raise DiscoveryPollSegmentChainV03Error(
            f"{name} is outside its allowed bounds"
        )
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise DiscoveryPollSegmentChainV03Error(
            f"{name} must be a lowercase SHA-256 digest"
        )
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise DiscoveryPollSegmentChainV03Error(f"{name} is not a safe identifier")
    return value


def _timestamp(value: object, *, name: str) -> datetime:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _UTC_TIMESTAMP.fullmatch(value) is None:
        raise DiscoveryPollSegmentChainV03Error(f"{name} is not canonical UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise DiscoveryPollSegmentChainV03Error(f"{name} is not valid UTC") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != UTC.utcoffset(parsed):
        raise DiscoveryPollSegmentChainV03Error(f"{name} is not UTC")
    return parsed


def _receipt_payload(receipt: object) -> dict[str, Any]:
    if type(receipt) is not receipt_v02.DiscoveryPollReceiptV02:
        raise TypeError("receipt must have exact type DiscoveryPollReceiptV02")
    # The receipt factory replays provenance, canonical bytes, exact schema and
    # all frozen v0.2 status/terminal-exchange constraints on every access.
    return json.loads(receipt.canonical_json_bytes())


def _identity_from_receipt(
    receipt: receipt_v02.DiscoveryPollReceiptV02,
) -> tuple[str, ...]:
    payload = _receipt_payload(receipt)
    return tuple(str(payload[field]) for field in _IDENTITY_FIELDS)


def _identity_from_manifest(payload: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(payload[field]) for field in _IDENTITY_FIELDS)


def _load_segment_receipts(
    raw: object,
    *,
    expected_identity: tuple[str, ...] | None,
    previous_started_at: datetime | None,
    previous_ledger_observed_at: datetime | None,
) -> tuple[receipt_v02.DiscoveryPollReceiptV02, ...]:
    if type(raw) is not bytes:
        raise TypeError("v0.3 segment JSONL must have exact type bytes")
    try:
        receipts = ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(raw)
    except ledger_v02.DiscoveryPollLedgerV02Error as exc:
        raise DiscoveryPollSegmentChainV03Error(
            "segment is not an exact homogeneous v0.2 receipt ledger"
        ) from exc
    if not receipts:
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 discovery-poll segment must not be empty"
        )
    first = receipts[0]
    if expected_identity is not None and _identity_from_receipt(first) != expected_identity:
        raise DiscoveryPollSegmentChainV03Error(
            "fixed stream/source/city/query/cadence identity drifted"
        )
    first_payload = _receipt_payload(first)
    first_started = _timestamp(first_payload["started_at"], name="first started_at")
    first_observed = _timestamp(
        first_payload["ledger_observed_at"], name="first ledger_observed_at"
    )
    if previous_started_at is not None and first_started < previous_started_at:
        raise DiscoveryPollSegmentChainV03Error(
            "attempt-start clock regressed across segments"
        )
    if (
        previous_ledger_observed_at is not None
        and first_observed < previous_ledger_observed_at
    ):
        raise DiscoveryPollSegmentChainV03Error(
            "ledger-observation clock regressed across segments"
        )
    return receipts


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class DiscoveryPollSegmentManifestV03(_FactoryArtifact):
    """Factory-issued immutable anchor for one non-empty v0.2 segment."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _segment_manifest_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def segment_manifest_body_sha256(self) -> str:
        return str(_segment_manifest_payload(self)["segment_manifest_body_sha256"])

    @property
    def segment_index(self) -> int:
        return int(_segment_manifest_payload(self)["segment_index"])

    @property
    def receipt_count(self) -> int:
        return int(_segment_manifest_payload(self)["receipt_count"])

    @property
    def receipt_schema_version(self) -> str:
        return str(_segment_manifest_payload(self)["receipt_schema_version"])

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
    def previous_segment_manifest_file_sha256(self) -> str:
        return str(
            _segment_manifest_payload(self)[
                "previous_segment_manifest_file_sha256"
            ]
        )

    @property
    def status_counts(self) -> MappingProxyType[str, int]:
        counts = _segment_manifest_payload(self)["status_counts"]
        return MappingProxyType({str(key): int(value) for key, value in counts.items()})


def _validate_endpoint_clocks(
    payload: dict[str, Any], *, prefix: str
) -> tuple[datetime, datetime, datetime, datetime]:
    clocks = tuple(
        _timestamp(payload[f"{prefix}_{field}"], name=f"{prefix}_{field}")
        for field in ("started_at", "completed_at", "retrieved_at", "ledger_observed_at")
    )
    if not clocks[0] <= clocks[1] <= clocks[2] <= clocks[3]:
        raise DiscoveryPollSegmentChainV03Error(
            f"{prefix} endpoint clocks are out of order"
        )
    return clocks  # type: ignore[return-value]


def _validated_segment_manifest_payload_bytes(raw: object) -> dict[str, Any]:
    payload = _strict_json_object(raw)
    if set(payload) != _SEGMENT_MANIFEST_KEYS:
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment manifest has an unexpected 40-field schema"
        )
    if (
        payload["schema_version"]
        != DISCOVERY_POLL_SEGMENT_MANIFEST_V03_SCHEMA_VERSION
    ):
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment manifest schema version differs"
        )
    if payload["receipt_schema_version"] != RECEIPT_SCHEMA_VERSION:
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment manifest does not bind receipt schema v0.2"
        )

    segment_index = _exact_int(
        payload["segment_index"],
        name="segment index",
        maximum=MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS - 1,
    )
    count = _exact_int(
        payload["receipt_count"],
        name="segment receipt count",
        minimum=1,
        maximum=ledger_v02.MAX_POLL_RECEIPTS_PER_SEGMENT,
    )
    byte_count = _exact_int(
        payload["segment_jsonl_byte_count"],
        name="segment JSONL byte count",
        minimum=1,
        maximum=ledger_v02.MAX_LEDGER_V02_JSONL_BYTES,
    )
    _digest(payload["segment_jsonl_sha256"], name="segment JSONL digest")
    first_local = _exact_int(
        payload["first_segment_position"],
        name="first segment position",
        maximum=ledger_v02.MAX_POLL_RECEIPTS_PER_SEGMENT - 1,
    )
    last_local = _exact_int(
        payload["last_segment_position"],
        name="last segment position",
        maximum=ledger_v02.MAX_POLL_RECEIPTS_PER_SEGMENT - 1,
    )
    if first_local != 0 or last_local != count - 1:
        raise DiscoveryPollSegmentChainV03Error(
            "segment local extent differs from receipt count"
        )
    first_global = _exact_int(
        payload["first_global_position"], name="first global position"
    )
    last_global = _exact_int(
        payload["last_global_position"], name="last global position"
    )
    if first_global > MAX_DISCOVERY_POLL_GLOBAL_POSITION - (count - 1):
        raise DiscoveryPollSegmentChainV03Error("segment global extent exceeds its cap")
    if last_global != first_global + count - 1:
        raise DiscoveryPollSegmentChainV03Error(
            "segment global extent differs from receipt count"
        )
    if segment_index > first_global:
        raise DiscoveryPollSegmentChainV03Error(
            "segment index exceeds its first global position"
        )

    _identifier(payload["ledger_id"], name="manifest ledger ID")
    _identifier(payload["source_id"], name="manifest source ID")
    _identifier(payload["city_id"], name="manifest city ID")
    _digest(
        payload["source_registration_sha256"],
        name="manifest source registration digest",
    )
    _digest(payload["query_sha256"], name="manifest query digest")
    _digest(payload["poll_interval_sha256"], name="manifest cadence digest")

    counts = payload["status_counts"]
    if type(counts) is not dict or set(counts) != set(_STATUS_VALUES):
        raise DiscoveryPollSegmentChainV03Error(
            "segment status counts do not contain exactly the eight receipt states"
        )
    checked_counts = [
        _exact_int(
            counts[status],
            name=f"{status} status count",
            maximum=ledger_v02.MAX_POLL_RECEIPTS_PER_SEGMENT,
        )
        for status in _STATUS_VALUES
    ]
    if sum(checked_counts) != count:
        raise DiscoveryPollSegmentChainV03Error(
            "segment status counts do not sum to receipt count"
        )

    previous_file = _digest(
        payload["previous_segment_manifest_file_sha256"],
        name="previous segment manifest file digest",
    )
    previous_tail = _digest(
        payload["previous_segment_tail_receipt_sha256"],
        name="previous segment tail receipt digest",
    )
    first_previous = _digest(
        payload["first_previous_receipt_sha256"],
        name="first receipt previous digest",
    )
    for field in (
        "first_receipt_sha256",
        "tail_receipt_sha256",
        "first_requested_window_sha256",
        "last_requested_window_sha256",
        "first_transport_manifest_sha256",
        "last_transport_manifest_sha256",
    ):
        _digest(payload[field], name=field.replace("_", " "))
    if first_previous != GENESIS_PREVIOUS_RECEIPT_SHA256:
        raise DiscoveryPollSegmentChainV03Error(
            "each v0.2 segment must restart at the receipt genesis marker"
        )

    first_clocks = _validate_endpoint_clocks(payload, prefix="first")
    last_clocks = _validate_endpoint_clocks(payload, prefix="last")
    # Completion/retrieval are intentionally absent here: overlapping attempts
    # can make them regress while both individual receipts remain well ordered.
    if first_clocks[0] > last_clocks[0]:
        raise DiscoveryPollSegmentChainV03Error(
            "attempt-start clock regressed within manifest endpoints"
        )
    if first_clocks[3] > last_clocks[3]:
        raise DiscoveryPollSegmentChainV03Error(
            "ledger-observation clock regressed within manifest endpoints"
        )

    previous_global = payload["previous_segment_last_global_position"]
    previous_time_values = tuple(payload[field] for field in _PREVIOUS_TIME_FIELDS)
    if segment_index == 0:
        if (
            first_global != 0
            or previous_file
            != GENESIS_PREVIOUS_SEGMENT_MANIFEST_FILE_SHA256
            or previous_tail != GENESIS_PREVIOUS_RECEIPT_SHA256
            or previous_global is not None
            or any(value is not None for value in previous_time_values)
        ):
            raise DiscoveryPollSegmentChainV03Error(
                "genesis segment predecessor anchors are contradictory"
            )
    else:
        if (
            first_global == 0
            or previous_file
            == GENESIS_PREVIOUS_SEGMENT_MANIFEST_FILE_SHA256
            or previous_tail == GENESIS_PREVIOUS_RECEIPT_SHA256
            or previous_global is None
            or any(value is None for value in previous_time_values)
        ):
            raise DiscoveryPollSegmentChainV03Error(
                "continuation segment predecessor anchors are incomplete"
            )
        checked_previous_global = _exact_int(
            previous_global, name="previous segment last global position"
        )
        if checked_previous_global + 1 != first_global:
            raise DiscoveryPollSegmentChainV03Error(
                "cross-segment global extent is not contiguous"
            )
        previous_clocks = tuple(
            _timestamp(value, name=field)
            for field, value in zip(
                _PREVIOUS_TIME_FIELDS, previous_time_values, strict=True
            )
        )
        if not (
            previous_clocks[0]
            <= previous_clocks[1]
            <= previous_clocks[2]
            <= previous_clocks[3]
        ):
            raise DiscoveryPollSegmentChainV03Error(
                "previous segment terminal clocks are out of order"
            )
        if first_clocks[0] < previous_clocks[0]:
            raise DiscoveryPollSegmentChainV03Error(
                "attempt-start clock regressed across segments"
            )
        if first_clocks[3] < previous_clocks[3]:
            raise DiscoveryPollSegmentChainV03Error(
                "ledger-observation clock regressed across segments"
            )

    observed_body_hash = _digest(
        payload["segment_manifest_body_sha256"],
        name="segment manifest body digest",
    )
    body = dict(payload)
    del body["segment_manifest_body_sha256"]
    expected_body_hash = _sha256(
        _canonical_json_bytes(body, name="v0.3 segment manifest body")
    )
    if observed_body_hash != expected_body_hash:
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment manifest body self-hash differs"
        )
    # Preserve these checked values against accidental future removal.
    if byte_count <= 0:
        raise DiscoveryPollSegmentChainV03Error("segment JSONL must not be empty")
    return payload


def _segment_manifest_payload(manifest: object) -> dict[str, Any]:
    if type(manifest) is not DiscoveryPollSegmentManifestV03:
        raise TypeError(
            "manifest must have exact type DiscoveryPollSegmentManifestV03"
        )
    if getattr(manifest, "_provenance", None) is not _MANIFEST_PROVENANCE:
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment manifest was not factory-issued"
        )
    raw = getattr(manifest, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment manifest sealed bytes are absent"
        )
    return _validated_segment_manifest_payload_bytes(raw)


def load_discovery_poll_segment_manifest_v03(
    raw: object,
) -> DiscoveryPollSegmentManifestV03:
    """Load one exact canonical, self-hashing v0.3 segment manifest."""

    _validated_segment_manifest_payload_bytes(raw)
    assert type(raw) is bytes
    manifest = object.__new__(DiscoveryPollSegmentManifestV03)
    object.__setattr__(manifest, "_canonical_bytes", bytes(raw))
    object.__setattr__(manifest, "_provenance", _MANIFEST_PROVENANCE)
    return manifest


def _previous_anchor_from_manifest(payload: dict[str, Any], raw: bytes) -> dict[str, Any]:
    return {
        "manifest_file_sha256": _sha256(raw),
        "tail_receipt_sha256": payload["tail_receipt_sha256"],
        "last_global_position": payload["last_global_position"],
        "last_started_at": payload["last_started_at"],
        "last_completed_at": payload["last_completed_at"],
        "last_retrieved_at": payload["last_retrieved_at"],
        "last_ledger_observed_at": payload["last_ledger_observed_at"],
    }


def _previous_anchor_from_segment_fields(
    payload: dict[str, Any],
) -> dict[str, Any] | None:
    if payload["segment_index"] == 0:
        return None
    return {
        "manifest_file_sha256": payload[
            "previous_segment_manifest_file_sha256"
        ],
        "tail_receipt_sha256": payload[
            "previous_segment_tail_receipt_sha256"
        ],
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
    receipts: tuple[receipt_v02.DiscoveryPollReceiptV02, ...],
    *,
    segment_index: int,
    previous_anchor: dict[str, Any] | None,
) -> dict[str, Any]:
    first_payload = _receipt_payload(receipts[0])
    last_payload = _receipt_payload(receipts[-1])
    counts = {status: 0 for status in _STATUS_VALUES}
    for receipt in receipts:
        counts[str(_receipt_payload(receipt)["status"])] += 1

    if previous_anchor is None:
        previous_file = GENESIS_PREVIOUS_SEGMENT_MANIFEST_FILE_SHA256
        previous_tail = GENESIS_PREVIOUS_RECEIPT_SHA256
        previous_global: int | None = None
        first_global = 0
        previous_started: str | None = None
        previous_completed: str | None = None
        previous_retrieved: str | None = None
        previous_observed: str | None = None
    else:
        previous_file = str(previous_anchor["manifest_file_sha256"])
        previous_tail = str(previous_anchor["tail_receipt_sha256"])
        previous_global = int(previous_anchor["last_global_position"])
        if previous_global == MAX_DISCOVERY_POLL_GLOBAL_POSITION:
            raise DiscoveryPollSegmentChainV03Error(
                "global poll position is exhausted"
            )
        first_global = previous_global + 1
        previous_started = str(previous_anchor["last_started_at"])
        previous_completed = str(previous_anchor["last_completed_at"])
        previous_retrieved = str(previous_anchor["last_retrieved_at"])
        previous_observed = str(previous_anchor["last_ledger_observed_at"])
    if first_global > MAX_DISCOVERY_POLL_GLOBAL_POSITION - (len(receipts) - 1):
        raise DiscoveryPollSegmentChainV03Error(
            "segment global extent exceeds its cap"
        )
    last_global = first_global + len(receipts) - 1
    return {
        "schema_version": DISCOVERY_POLL_SEGMENT_MANIFEST_V03_SCHEMA_VERSION,
        "receipt_schema_version": RECEIPT_SCHEMA_VERSION,
        "ledger_id": first_payload["ledger_id"],
        "source_id": first_payload["source_id"],
        "city_id": first_payload["city_id"],
        "source_registration_sha256": first_payload[
            "source_registration_sha256"
        ],
        "query_sha256": first_payload["query_sha256"],
        "poll_interval_sha256": first_payload["poll_interval_sha256"],
        "segment_index": segment_index,
        "receipt_count": len(receipts),
        "segment_jsonl_byte_count": len(raw),
        "segment_jsonl_sha256": _sha256(raw),
        "first_segment_position": 0,
        "last_segment_position": len(receipts) - 1,
        "first_global_position": first_global,
        "last_global_position": last_global,
        "status_counts": counts,
        "first_previous_receipt_sha256": first_payload[
            "previous_receipt_sha256"
        ],
        "first_receipt_sha256": receipts[0].receipt_sha256,
        "tail_receipt_sha256": receipts[-1].receipt_sha256,
        "first_requested_window_sha256": first_payload[
            "requested_window_sha256"
        ],
        "last_requested_window_sha256": last_payload[
            "requested_window_sha256"
        ],
        "first_transport_manifest_sha256": first_payload[
            "transport_manifest_sha256"
        ],
        "last_transport_manifest_sha256": last_payload[
            "transport_manifest_sha256"
        ],
        "first_started_at": first_payload["started_at"],
        "first_completed_at": first_payload["completed_at"],
        "first_retrieved_at": first_payload["retrieved_at"],
        "first_ledger_observed_at": first_payload["ledger_observed_at"],
        "last_started_at": last_payload["started_at"],
        "last_completed_at": last_payload["completed_at"],
        "last_retrieved_at": last_payload["retrieved_at"],
        "last_ledger_observed_at": last_payload["ledger_observed_at"],
        "previous_segment_manifest_file_sha256": previous_file,
        "previous_segment_tail_receipt_sha256": previous_tail,
        "previous_segment_last_global_position": previous_global,
        "previous_segment_last_started_at": previous_started,
        "previous_segment_last_completed_at": previous_completed,
        "previous_segment_last_retrieved_at": previous_retrieved,
        "previous_segment_last_ledger_observed_at": previous_observed,
    }


def build_discovery_poll_segment_manifest_v03(
    raw: object,
    *,
    segment_index: int,
    previous_manifest: DiscoveryPollSegmentManifestV03 | None,
) -> DiscoveryPollSegmentManifestV03:
    """Build one v0.3 manifest while replaying its exact predecessor anchor."""

    checked_index = _exact_int(
        segment_index,
        name="segment index",
        maximum=MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS - 1,
    )
    if previous_manifest is None:
        if checked_index != 0:
            raise DiscoveryPollSegmentChainV03Error(
                "only segment zero may omit a predecessor manifest"
            )
        expected_identity = None
        previous_started = None
        previous_observed = None
        previous_anchor = None
    else:
        previous_payload = _segment_manifest_payload(previous_manifest)
        if checked_index != int(previous_payload["segment_index"]) + 1:
            raise DiscoveryPollSegmentChainV03Error(
                "segment index is not contiguous"
            )
        expected_identity = _identity_from_manifest(previous_payload)
        previous_started = _timestamp(
            previous_payload["last_started_at"], name="previous last_started_at"
        )
        previous_observed = _timestamp(
            previous_payload["last_ledger_observed_at"],
            name="previous last_ledger_observed_at",
        )
        previous_raw = previous_manifest.canonical_json_bytes()
        previous_anchor = _previous_anchor_from_manifest(
            previous_payload, previous_raw
        )
    receipts = _load_segment_receipts(
        raw,
        expected_identity=expected_identity,
        previous_started_at=previous_started,
        previous_ledger_observed_at=previous_observed,
    )
    assert type(raw) is bytes
    body = _manifest_body_from_segment(
        raw,
        receipts,
        segment_index=checked_index,
        previous_anchor=previous_anchor,
    )
    body["segment_manifest_body_sha256"] = _sha256(
        _canonical_json_bytes(body, name="v0.3 segment manifest body")
    )
    return load_discovery_poll_segment_manifest_v03(
        _canonical_json_bytes(body, name="v0.3 segment manifest")
    )


def validate_discovery_poll_segment_v03_jsonl(
    raw: object,
    *,
    expected_manifest: DiscoveryPollSegmentManifestV03,
) -> tuple[receipt_v02.DiscoveryPollReceiptV02, ...]:
    """Replay one exact v0.2 segment against its v0.3 manifest."""

    payload = _segment_manifest_payload(expected_manifest)
    previous_anchor = _previous_anchor_from_segment_fields(payload)
    receipts = _load_segment_receipts(
        raw,
        expected_identity=_identity_from_manifest(payload),
        previous_started_at=(
            None
            if previous_anchor is None
            else _timestamp(
                previous_anchor["last_started_at"],
                name="previous last_started_at",
            )
        ),
        previous_ledger_observed_at=(
            None
            if previous_anchor is None
            else _timestamp(
                previous_anchor["last_ledger_observed_at"],
                name="previous last_ledger_observed_at",
            )
        ),
    )
    assert type(raw) is bytes
    body = _manifest_body_from_segment(
        raw,
        receipts,
        segment_index=int(payload["segment_index"]),
        previous_anchor=previous_anchor,
    )
    body["segment_manifest_body_sha256"] = _sha256(
        _canonical_json_bytes(body, name="v0.3 segment manifest body")
    )
    regenerated = _canonical_json_bytes(body, name="v0.3 segment manifest")
    if regenerated != expected_manifest.canonical_json_bytes():
        raise DiscoveryPollSegmentChainV03Error(
            "segment JSONL differs from its exact v0.3 manifest anchor"
        )
    return receipts


def _snapshot_segments(
    segments: object,
) -> tuple[tuple[bytes, DiscoveryPollSegmentManifestV03], ...]:
    if type(segments) is not tuple:
        raise TypeError("segments must be an exact tuple of exact pairs")
    if not segments:
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment corpus must not be empty"
        )
    if len(segments) > MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS:
        raise DiscoveryPollSegmentChainV03Error(
            "v0.3 segment corpus exceeds its segment cap"
        )
    checked: list[tuple[bytes, DiscoveryPollSegmentManifestV03]] = []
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
    current: dict[str, Any],
    previous: dict[str, Any],
    previous_manifest_file_bytes: bytes,
) -> None:
    expected = {
        "previous_segment_manifest_file_sha256": _sha256(
            previous_manifest_file_bytes
        ),
        "previous_segment_tail_receipt_sha256": previous[
            "tail_receipt_sha256"
        ],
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
    if any(current[field] != value for field, value in expected.items()):
        raise DiscoveryPollSegmentChainV03Error(
            "cross-segment predecessor file/tail/extent/clock anchor differs"
        )


def _replay_segment_corpus_v03(
    segments: object,
) -> tuple[tuple[receipt_v02.DiscoveryPollReceiptV02, ...], ...]:
    snapshot = _snapshot_segments(segments)
    replayed: list[tuple[receipt_v02.DiscoveryPollReceiptV02, ...]] = []
    previous_payload: dict[str, Any] | None = None
    previous_manifest_bytes: bytes | None = None
    fixed_identity: tuple[str, ...] | None = None
    manifest_file_hashes: set[str] = set()
    receipt_hashes: set[str] = set()
    total_receipts = 0
    total_bytes = 0
    for position, (raw, manifest) in enumerate(snapshot):
        payload = _segment_manifest_payload(manifest)
        manifest_bytes = manifest.canonical_json_bytes()
        if int(payload["segment_index"]) != position:
            raise DiscoveryPollSegmentChainV03Error(
                "segment corpus has an index gap or reorder"
            )
        identity = _identity_from_manifest(payload)
        if fixed_identity is None:
            fixed_identity = identity
        elif identity != fixed_identity:
            raise DiscoveryPollSegmentChainV03Error(
                "fixed corpus source/city/query/cadence identity drifted"
            )
        if previous_payload is not None:
            assert previous_manifest_bytes is not None
            _validate_predecessor_anchor(
                payload, previous_payload, previous_manifest_bytes
            )
        manifest_file_hash = _sha256(manifest_bytes)
        if manifest_file_hash in manifest_file_hashes:
            raise DiscoveryPollSegmentChainV03Error(
                "segment manifest replay or fork is present"
            )
        receipts = validate_discovery_poll_segment_v03_jsonl(
            raw, expected_manifest=manifest
        )
        for receipt in receipts:
            if receipt.receipt_sha256 in receipt_hashes:
                raise DiscoveryPollSegmentChainV03Error(
                    "receipt replay or fork is present across segments"
                )
            receipt_hashes.add(receipt.receipt_sha256)
        total_receipts += len(receipts)
        total_bytes += len(raw)
        if total_receipts > MAX_DISCOVERY_POLL_CORPUS_RECEIPTS:
            raise DiscoveryPollSegmentChainV03Error(
                "segment corpus exceeds its receipt cap"
            )
        if total_bytes > MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES:
            raise DiscoveryPollSegmentChainV03Error(
                "segment corpus exceeds its JSONL byte cap"
            )
        replayed.append(receipts)
        manifest_file_hashes.add(manifest_file_hash)
        previous_payload = payload
        previous_manifest_bytes = manifest_bytes
    return tuple(replayed)


def load_unanchored_discovery_poll_segment_corpus_v03(
    segments: object,
) -> tuple[tuple[receipt_v02.DiscoveryPollReceiptV02, ...], ...]:
    """Replay a complete ordered corpus without claiming suffix completeness."""

    return _replay_segment_corpus_v03(segments)


def validate_discovery_poll_segment_corpus_v03(
    segments: object,
    *,
    expected_tail_manifest: DiscoveryPollSegmentManifestV03,
) -> tuple[tuple[receipt_v02.DiscoveryPollReceiptV02, ...], ...]:
    """Replay a corpus against an independently retained exact tail manifest."""

    expected_tail_payload = _segment_manifest_payload(expected_tail_manifest)
    snapshot = _snapshot_segments(segments)
    replayed = _replay_segment_corpus_v03(snapshot)
    actual_tail = snapshot[-1][1]
    if (
        actual_tail.canonical_json_bytes()
        != expected_tail_manifest.canonical_json_bytes()
    ):
        raise DiscoveryPollSegmentChainV03Error(
            "segment corpus differs from its external exact tail anchor"
        )
    if int(expected_tail_payload["segment_index"]) + 1 != len(snapshot):
        raise DiscoveryPollSegmentChainV03Error(
            "external tail segment extent differs from corpus"
        )
    return replayed


__all__ = [
    "DISCOVERY_POLL_SEGMENT_MANIFEST_V03_SCHEMA_VERSION",
    "GENESIS_PREVIOUS_RECEIPT_SHA256",
    "GENESIS_PREVIOUS_SEGMENT_MANIFEST_FILE_SHA256",
    "MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES",
    "MAX_DISCOVERY_POLL_CORPUS_RECEIPTS",
    "MAX_DISCOVERY_POLL_GLOBAL_POSITION",
    "MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS",
    "MAX_SEGMENT_MANIFEST_V03_CANONICAL_BYTES",
    "RECEIPT_SCHEMA_VERSION",
    "DiscoveryPollSegmentChainV03Error",
    "DiscoveryPollSegmentManifestV03",
    "build_discovery_poll_segment_manifest_v03",
    "load_discovery_poll_segment_manifest_v03",
    "load_unanchored_discovery_poll_segment_corpus_v03",
    "validate_discovery_poll_segment_corpus_v03",
    "validate_discovery_poll_segment_v03_jsonl",
]
