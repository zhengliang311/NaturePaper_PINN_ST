"""Homogeneous single-segment ledgers for F-H1 v0.2 polling receipts.

This module replays only exact ``FH1-DISCOVERY-POLL-RECEIPT-v0.2`` records.
Within one bounded JSONL segment, receipt positions are local ``0..n-1``;
the first receipt uses the zero genesis marker and every later receipt binds
the exact preceding receipt.  Fixed stream/source/city/registration/query/
cadence identity, non-regressing attempt-start and append-observation clocks,
and exact record bytes are checked across the segment.  Attempts may overlap,
so response completion and retrieval clocks are not required to be monotone
between records.

The canonical v0.2 ledger manifest explicitly binds the v0.2 receipt schema,
including for an empty ledger, together with the exact JSONL bytes, receipt
count, local extent, endpoints, tail, fixed identity, and declarative status
counts.  Anchored validation detects deletion, replacement, reordering, or an
alternative branch only relative to an independently retained exact manifest.
Unanchored replay cannot reveal a coherently removed suffix.

This is bounded offline integrity infrastructure.  It implements no append
publication, file locking, rotation, cross-segment migration, global position,
planned polling slot, traffic-event enumeration, cohort admission, or
scientific sample.  Status counts summarize structurally valid declarations;
they are not counts of eligible urban traffic events or resilience outcomes.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from types import MappingProxyType
from typing import Any, Final

from . import fh1_discovery_poll_ledger as receipt_v01
from . import fh1_discovery_poll_receipt_v02 as receipt_v02

DISCOVERY_POLL_LEDGER_MANIFEST_V02_SCHEMA_VERSION: Final = (
    "FH1-DISCOVERY-POLL-LEDGER-MANIFEST-v0.2"
)
RECEIPT_SCHEMA_VERSION: Final = receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION
GENESIS_PREVIOUS_RECEIPT_SHA256: Final = receipt_v02.GENESIS_PREVIOUS_RECEIPT_SHA256

MAX_POLL_RECEIPTS_PER_SEGMENT: Final = receipt_v01.MAX_POLL_RECEIPTS_PER_SEGMENT
MAX_LEDGER_V02_JSONL_BYTES: Final = receipt_v01.MAX_LEDGER_JSONL_BYTES
MAX_LEDGER_MANIFEST_V02_CANONICAL_BYTES: Final = (
    receipt_v01.MAX_MANIFEST_CANONICAL_BYTES
)

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_MANIFEST_PROVENANCE = object()

_FIXED_IDENTITY_FIELDS: Final = (
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
)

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
    "last_requested_window_sha256",
    "last_retrieved_at",
    "last_sequence",
    "last_transport_manifest_sha256",
    "ledger_id",
    "ledger_jsonl_byte_count",
    "ledger_jsonl_sha256",
    "manifest_sha256",
    "poll_interval_sha256",
    "query_sha256",
    "receipt_count",
    "receipt_schema_version",
    "schema_version",
    "source_id",
    "source_registration_sha256",
    "status_counts",
    "tail_receipt_sha256",
}

_NULLABLE_MANIFEST_FIELDS: Final = (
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
    "last_requested_window_sha256",
    "last_retrieved_at",
    "last_transport_manifest_sha256",
)


class DiscoveryPollLedgerV02Error(ValueError):
    """Raised when a v0.2 receipt segment or exact manifest differs."""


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
        raise DiscoveryPollLedgerV02Error(f"{name} is not finite JSON") from exc
    if len(raw) > MAX_LEDGER_MANIFEST_V02_CANONICAL_BYTES:
        raise DiscoveryPollLedgerV02Error(f"{name} exceeds its canonical byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise DiscoveryPollLedgerV02Error("duplicate JSON key")
        value[key] = child
    return value


def _reject_constant(value: str) -> object:
    raise DiscoveryPollLedgerV02Error(
        f"non-finite JSON constant {value!r} is forbidden"
    )


def _strict_manifest_object(raw: object) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("v0.2 ledger manifest must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_LEDGER_MANIFEST_V02_CANONICAL_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise DiscoveryPollLedgerV02Error(
            "v0.2 ledger manifest must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, DiscoveryPollLedgerV02Error):
            raise
        raise DiscoveryPollLedgerV02Error("v0.2 ledger manifest is invalid JSON") from exc
    if type(value) is not dict:
        raise DiscoveryPollLedgerV02Error(
            "v0.2 ledger manifest root must be an exact object"
        )
    if _canonical_json_bytes(value, name="v0.2 ledger manifest") != raw:
        raise DiscoveryPollLedgerV02Error("v0.2 ledger manifest is not canonical JSON")
    return value


def _exact_keys(value: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        raise DiscoveryPollLedgerV02Error(f"{name} has an unexpected schema")
    return value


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
        raise DiscoveryPollLedgerV02Error(f"{name} is outside its allowed bounds")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise DiscoveryPollLedgerV02Error(f"{name} is not a safe identifier")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise DiscoveryPollLedgerV02Error(
            f"{name} must be a lowercase SHA-256 digest"
        )
    return value


def _timestamp(value: object, *, name: str) -> datetime:
    try:
        return receipt_v01.parse_discovery_poll_utc_timestamp(value, name=name)
    except (receipt_v01.DiscoveryPollLedgerError, TypeError) as exc:
        raise DiscoveryPollLedgerV02Error(f"{name} is not canonical UTC") from exc


def _receipt_payload(receipt: receipt_v02.DiscoveryPollReceiptV02) -> dict[str, Any]:
    if type(receipt) is not receipt_v02.DiscoveryPollReceiptV02:
        raise TypeError("receipt must have exact type DiscoveryPollReceiptV02")
    # canonical_json_bytes replays factory provenance and every v0.2 invariant.
    return json.loads(receipt.canonical_json_bytes())


def _fixed_identity(payload: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(payload[field]) for field in _FIXED_IDENTITY_FIELDS)


def load_unanchored_discovery_poll_ledger_v02_jsonl(
    raw: object,
) -> tuple[receipt_v02.DiscoveryPollReceiptV02, ...]:
    """Replay one homogeneous v0.2 segment without claiming suffix completeness."""

    if type(raw) is not bytes:
        raise TypeError("v0.2 ledger JSONL must have exact type bytes")
    if len(raw) > MAX_LEDGER_V02_JSONL_BYTES:
        raise DiscoveryPollLedgerV02Error("v0.2 ledger JSONL exceeds its byte cap")
    if not raw:
        return ()
    if b"\r" in raw or not raw.endswith(b"\n"):
        raise DiscoveryPollLedgerV02Error(
            "v0.2 ledger JSONL must use exact LF-terminated records"
        )
    lines = raw.splitlines(keepends=True)
    if len(lines) > MAX_POLL_RECEIPTS_PER_SEGMENT:
        raise DiscoveryPollLedgerV02Error(
            "v0.2 ledger segment receipt count exceeds its cap"
        )

    receipts: list[receipt_v02.DiscoveryPollReceiptV02] = []
    seen_hashes: set[str] = set()
    expected_identity: tuple[str, ...] | None = None
    previous: receipt_v02.DiscoveryPollReceiptV02 | None = None
    previous_started_at: datetime | None = None
    previous_observed_at: datetime | None = None
    for expected_sequence, line in enumerate(lines):
        if not line or len(line) > receipt_v02.MAX_RECEIPT_V02_CANONICAL_BYTES:
            raise DiscoveryPollLedgerV02Error(
                "v0.2 ledger contains an empty or oversized receipt"
            )
        try:
            receipt = receipt_v02.load_discovery_poll_receipt_v02(line)
        except (receipt_v02.DiscoveryPollReceiptV02Error, TypeError) as exc:
            raise DiscoveryPollLedgerV02Error(
                "v0.2 ledger contains an invalid or foreign-version receipt"
            ) from exc
        payload = _receipt_payload(receipt)
        if payload["schema_version"] != RECEIPT_SCHEMA_VERSION:
            raise DiscoveryPollLedgerV02Error("receipt schema differs within segment")
        identity = _fixed_identity(payload)
        if expected_identity is None:
            expected_identity = identity
        elif identity != expected_identity:
            raise DiscoveryPollLedgerV02Error(
                "fixed ledger/source/query/cadence identity drifted"
            )
        if receipt.poll_sequence != expected_sequence:
            raise DiscoveryPollLedgerV02Error(
                "v0.2 poll sequence is not contiguous from genesis"
            )
        expected_previous = (
            GENESIS_PREVIOUS_RECEIPT_SHA256
            if previous is None
            else previous.receipt_sha256
        )
        if receipt.previous_receipt_sha256 != expected_previous:
            raise DiscoveryPollLedgerV02Error("previous v0.2 receipt link differs")
        if receipt.receipt_sha256 in seen_hashes:
            raise DiscoveryPollLedgerV02Error("duplicate v0.2 receipt self-hash")
        started_at = _timestamp(payload["started_at"], name="started_at")
        observed_at = _timestamp(
            payload["ledger_observed_at"], name="ledger_observed_at"
        )
        if previous_started_at is not None and started_at < previous_started_at:
            raise DiscoveryPollLedgerV02Error(
                "attempt start clock regressed across the v0.2 segment"
            )
        if previous_observed_at is not None and observed_at < previous_observed_at:
            raise DiscoveryPollLedgerV02Error(
                "ledger observation clock regressed across the v0.2 segment"
            )
        receipts.append(receipt)
        seen_hashes.add(receipt.receipt_sha256)
        previous = receipt
        previous_started_at = started_at
        previous_observed_at = observed_at
    if b"".join(item.canonical_json_bytes() for item in receipts) != raw:
        raise DiscoveryPollLedgerV02Error(
            "v0.2 ledger JSONL differs from exact receipt bytes"
        )
    return tuple(receipts)


def _manifest_body_from_ledger(
    raw: bytes,
    receipts: tuple[receipt_v02.DiscoveryPollReceiptV02, ...],
) -> dict[str, Any]:
    if receipts:
        first_payload = _receipt_payload(receipts[0])
        last_payload = _receipt_payload(receipts[-1])
        body: dict[str, Any] = {
            "city_id": first_payload["city_id"],
            "first_ledger_observed_at": first_payload["ledger_observed_at"],
            "first_requested_window_sha256": first_payload[
                "requested_window_sha256"
            ],
            "first_sequence": 0,
            "first_started_at": first_payload["started_at"],
            "first_transport_manifest_sha256": first_payload[
                "transport_manifest_sha256"
            ],
            "genesis_receipt_sha256": receipts[0].receipt_sha256,
            "last_completed_at": last_payload["completed_at"],
            "last_ledger_observed_at": last_payload["ledger_observed_at"],
            "last_requested_window_sha256": last_payload[
                "requested_window_sha256"
            ],
            "last_retrieved_at": last_payload["retrieved_at"],
            "last_sequence": len(receipts) - 1,
            "last_transport_manifest_sha256": last_payload[
                "transport_manifest_sha256"
            ],
            "ledger_id": first_payload["ledger_id"],
            "poll_interval_sha256": first_payload["poll_interval_sha256"],
            "query_sha256": first_payload["query_sha256"],
            "source_id": first_payload["source_id"],
            "source_registration_sha256": first_payload[
                "source_registration_sha256"
            ],
            "tail_receipt_sha256": receipts[-1].receipt_sha256,
        }
    else:
        body = {field: None for field in _NULLABLE_MANIFEST_FIELDS}
    counts = {status.value: 0 for status in receipt_v01.DiscoveryPollStatus}
    for receipt in receipts:
        counts[receipt.status.value] += 1
    body.update(
        {
            "genesis_previous_receipt_sha256": GENESIS_PREVIOUS_RECEIPT_SHA256,
            "ledger_jsonl_byte_count": len(raw),
            "ledger_jsonl_sha256": _sha256(raw),
            "receipt_count": len(receipts),
            "receipt_schema_version": RECEIPT_SCHEMA_VERSION,
            "schema_version": DISCOVERY_POLL_LEDGER_MANIFEST_V02_SCHEMA_VERSION,
            "status_counts": counts,
        }
    )
    return body


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class DiscoveryPollLedgerManifestV02(_FactoryArtifact):
    """Factory-issued immutable anchor for one exact homogeneous v0.2 segment."""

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
    def receipt_schema_version(self) -> str:
        return str(_manifest_payload(self)["receipt_schema_version"])

    @property
    def tail_receipt_sha256(self) -> str | None:
        value = _manifest_payload(self)["tail_receipt_sha256"]
        return None if value is None else str(value)

    @property
    def status_counts(self) -> MappingProxyType[str, int]:
        counts = _manifest_payload(self)["status_counts"]
        return MappingProxyType({str(key): int(value) for key, value in counts.items()})


def _validated_manifest_payload_bytes(raw: bytes) -> dict[str, Any]:
    payload = _strict_manifest_object(raw)
    _exact_keys(payload, _MANIFEST_KEYS, name="v0.2 ledger manifest")
    if payload["schema_version"] != DISCOVERY_POLL_LEDGER_MANIFEST_V02_SCHEMA_VERSION:
        raise DiscoveryPollLedgerV02Error("v0.2 ledger manifest schema differs")
    if payload["receipt_schema_version"] != RECEIPT_SCHEMA_VERSION:
        raise DiscoveryPollLedgerV02Error(
            "v0.2 ledger manifest receipt schema differs"
        )
    count = _exact_int(
        payload["receipt_count"],
        name="manifest receipt count",
        maximum=MAX_POLL_RECEIPTS_PER_SEGMENT,
    )
    byte_count = _exact_int(
        payload["ledger_jsonl_byte_count"],
        name="manifest ledger byte count",
        maximum=MAX_LEDGER_V02_JSONL_BYTES,
    )
    ledger_digest = _digest(
        payload["ledger_jsonl_sha256"], name="manifest ledger digest"
    )
    if payload["genesis_previous_receipt_sha256"] != GENESIS_PREVIOUS_RECEIPT_SHA256:
        raise DiscoveryPollLedgerV02Error("manifest genesis marker differs")
    counts = _exact_keys(
        payload["status_counts"],
        {status.value for status in receipt_v01.DiscoveryPollStatus},
        name="manifest status counts",
    )
    checked_counts = [
        _exact_int(
            value,
            name=f"{key} status count",
            maximum=MAX_POLL_RECEIPTS_PER_SEGMENT,
        )
        for key, value in counts.items()
    ]
    if sum(checked_counts) != count:
        raise DiscoveryPollLedgerV02Error(
            "manifest status counts do not sum to receipt count"
        )

    if count == 0:
        if any(payload[field] is not None for field in _NULLABLE_MANIFEST_FIELDS):
            raise DiscoveryPollLedgerV02Error(
                "empty v0.2 manifest contains non-empty segment fields"
            )
        if byte_count != 0 or ledger_digest != _sha256(b""):
            raise DiscoveryPollLedgerV02Error(
                "empty v0.2 manifest has non-empty JSONL binding"
            )
    else:
        if byte_count == 0:
            raise DiscoveryPollLedgerV02Error(
                "non-empty v0.2 manifest has an empty JSONL binding"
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
            raise DiscoveryPollLedgerV02Error(
                "manifest local sequence extent differs from receipt count"
            )
        _digest(payload["genesis_receipt_sha256"], name="manifest genesis digest")
        _digest(payload["tail_receipt_sha256"], name="manifest tail digest")
        first_started = _timestamp(
            payload["first_started_at"], name="manifest first_started_at"
        )
        first_observed = _timestamp(
            payload["first_ledger_observed_at"],
            name="manifest first_ledger_observed_at",
        )
        _digest(
            payload["first_requested_window_sha256"],
            name="manifest first requested-window digest",
        )
        _digest(
            payload["first_transport_manifest_sha256"],
            name="manifest first transport digest",
        )
        last_completed = _timestamp(
            payload["last_completed_at"], name="manifest last_completed_at"
        )
        last_retrieved = _timestamp(
            payload["last_retrieved_at"], name="manifest last_retrieved_at"
        )
        last_observed = _timestamp(
            payload["last_ledger_observed_at"],
            name="manifest last_ledger_observed_at",
        )
        _digest(
            payload["last_requested_window_sha256"],
            name="manifest last requested-window digest",
        )
        _digest(
            payload["last_transport_manifest_sha256"],
            name="manifest last transport digest",
        )
        if not first_started <= last_completed <= last_retrieved <= last_observed:
            raise DiscoveryPollLedgerV02Error("manifest endpoint clocks are out of order")
        if first_observed > last_observed:
            raise DiscoveryPollLedgerV02Error(
                "manifest ledger-observation clock regressed"
            )
        if count == 1 and (
            payload["genesis_receipt_sha256"] != payload["tail_receipt_sha256"]
            or payload["first_requested_window_sha256"]
            != payload["last_requested_window_sha256"]
            or payload["first_transport_manifest_sha256"]
            != payload["last_transport_manifest_sha256"]
        ):
            raise DiscoveryPollLedgerV02Error(
                "single-receipt manifest endpoint bindings differ"
            )

    observed_hash = _digest(payload["manifest_sha256"], name="manifest self-hash")
    body = dict(payload)
    del body["manifest_sha256"]
    expected_hash = _sha256(
        _canonical_json_bytes(body, name="v0.2 ledger manifest body")
    )
    if observed_hash != expected_hash:
        raise DiscoveryPollLedgerV02Error("v0.2 ledger manifest self-hash differs")
    return payload


def _manifest_payload(manifest: object) -> dict[str, Any]:
    if type(manifest) is not DiscoveryPollLedgerManifestV02:
        raise TypeError("manifest must have exact type DiscoveryPollLedgerManifestV02")
    if getattr(manifest, "_provenance", None) is not _MANIFEST_PROVENANCE:
        raise DiscoveryPollLedgerV02Error("v0.2 manifest was not factory-issued")
    raw = getattr(manifest, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise DiscoveryPollLedgerV02Error("v0.2 manifest sealed bytes are absent")
    return _validated_manifest_payload_bytes(raw)


def load_discovery_poll_ledger_manifest_v02(
    raw: object,
) -> DiscoveryPollLedgerManifestV02:
    """Load one exact canonical, self-hashing v0.2 ledger manifest."""

    if type(raw) is not bytes:
        raise TypeError("v0.2 ledger manifest must have exact type bytes")
    _validated_manifest_payload_bytes(raw)
    manifest = object.__new__(DiscoveryPollLedgerManifestV02)
    object.__setattr__(manifest, "_canonical_bytes", bytes(raw))
    object.__setattr__(manifest, "_provenance", _MANIFEST_PROVENANCE)
    return manifest


def build_discovery_poll_ledger_manifest_v02(
    raw: object,
) -> DiscoveryPollLedgerManifestV02:
    """Build an exact external consistency anchor for one v0.2 JSONL segment."""

    if type(raw) is not bytes:
        raise TypeError("v0.2 ledger JSONL must have exact type bytes")
    receipts = load_unanchored_discovery_poll_ledger_v02_jsonl(raw)
    body = _manifest_body_from_ledger(raw, receipts)
    body["manifest_sha256"] = _sha256(
        _canonical_json_bytes(body, name="v0.2 ledger manifest body")
    )
    return load_discovery_poll_ledger_manifest_v02(
        _canonical_json_bytes(body, name="v0.2 ledger manifest")
    )


def validate_discovery_poll_ledger_v02_jsonl(
    raw: object,
    *,
    expected_manifest: DiscoveryPollLedgerManifestV02,
) -> tuple[receipt_v02.DiscoveryPollReceiptV02, ...]:
    """Replay one exact segment against an independently retained manifest."""

    _manifest_payload(expected_manifest)
    if type(raw) is not bytes:
        raise TypeError("v0.2 ledger JSONL must have exact type bytes")
    receipts = load_unanchored_discovery_poll_ledger_v02_jsonl(raw)
    regenerated = build_discovery_poll_ledger_manifest_v02(raw)
    if regenerated.canonical_json_bytes() != expected_manifest.canonical_json_bytes():
        raise DiscoveryPollLedgerV02Error(
            "v0.2 ledger differs from its exact external manifest anchor"
        )
    return receipts


__all__ = [
    "DISCOVERY_POLL_LEDGER_MANIFEST_V02_SCHEMA_VERSION",
    "GENESIS_PREVIOUS_RECEIPT_SHA256",
    "MAX_LEDGER_MANIFEST_V02_CANONICAL_BYTES",
    "MAX_LEDGER_V02_JSONL_BYTES",
    "MAX_POLL_RECEIPTS_PER_SEGMENT",
    "RECEIPT_SCHEMA_VERSION",
    "DiscoveryPollLedgerManifestV02",
    "DiscoveryPollLedgerV02Error",
    "build_discovery_poll_ledger_manifest_v02",
    "load_discovery_poll_ledger_manifest_v02",
    "load_unanchored_discovery_poll_ledger_v02_jsonl",
    "validate_discovery_poll_ledger_v02_jsonl",
]
