"""Canonical corpus-cut binding for the F-H1 v0.2/v0.3 receipt corpus.

The artifact binds one declared cut time to either an exact ordered collection
of v0.3 segment manifests or to an explicitly identified empty corpus.  Every
segment-index digest is over the complete canonical segment-manifest file; a
segment manifest's internal body hash is deliberately not interchangeable with
that file digest.

This is bounded, offline integrity infrastructure.  ``corpus_cut_at`` remains a
collector declaration: this module does not establish when the cut existed,
externally anchor it, prove that no suffix or acquisition attempt is missing,
or validate the corresponding cadence-plan or transport files.  In particular,
``plan_id`` and ``plan_manifest_file_sha256`` are caller declarations here.  A
non-empty corpus cross-checks its six stream/source identity fields against the
segment chain; for an empty corpus those fields also remain caller declarations.
The cadence-plan bridge must validate all of them against exact canonical plan
bytes before a complete cadence tuple can be evidence-ready.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, Final

from . import fh1_discovery_poll_receipt_v02 as receipt_v02
from . import fh1_discovery_poll_segment_chain_v03 as segment_v03
from . import fh1_transport_page_manifest as transport_v01

DISCOVERY_POLL_CORPUS_CUT_MANIFEST_V01_SCHEMA_VERSION: Final = (
    "FH1-DISCOVERY-POLL-CORPUS-CUT-MANIFEST-v0.1"
)
CORPUS_CUT_SEGMENT_INDEX_V01_SCHEMA_VERSION: Final = (
    "FH1-CORPUS-CUT-SEGMENT-INDEX-v0.1"
)
RECEIPT_SCHEMA_VERSION: Final = receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION
SEGMENT_MANIFEST_SCHEMA_VERSION: Final = (
    segment_v03.DISCOVERY_POLL_SEGMENT_MANIFEST_V03_SCHEMA_VERSION
)
TRANSPORT_MANIFEST_SCHEMA_VERSION: Final = (
    transport_v01.TRANSPORT_PAGE_MANIFEST_SCHEMA_VERSION
)

MAX_CORPUS_CUT_SEGMENTS: Final = 10_000
MAX_CORPUS_CUT_RECEIPTS: Final = 200_000
MAX_CORPUS_CUT_INDEX_RECORD_BYTES: Final = 4 * 1024
MAX_CORPUS_CUT_INDEX_JSONL_BYTES: Final = 64 * 1024 * 1024
MAX_CORPUS_CUT_MANIFEST_BYTES: Final = 256 * 1024
MAX_EXACT_INTEGER: Final = (1 << 63) - 1

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_UTC_TIMESTAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z\Z", re.ASCII
)
_MANIFEST_PROVENANCE = object()
_BUNDLE_PROVENANCE = object()

_IDENTITY_FIELDS: Final = (
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
)
_MANIFEST_KEYS: Final = {
    "schema_version",
    "plan_id",
    "plan_manifest_file_sha256",
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
    "receipt_schema_version",
    "segment_manifest_schema_version",
    "transport_manifest_schema_version",
    "segment_manifest_index_schema_version",
    "corpus_cut_at",
    "segment_count",
    "receipt_count",
    "first_segment_manifest_file_sha256",
    "tail_segment_manifest_file_sha256",
    "first_global_receipt_position",
    "last_global_receipt_position",
    "segment_manifest_index_jsonl_byte_count",
    "segment_manifest_index_jsonl_sha256",
    "corpus_cut_manifest_body_sha256",
}
_INDEX_KEYS: Final = {
    "schema_version",
    "segment_index",
    "segment_manifest_file_sha256",
    "segment_jsonl_byte_count",
    "segment_jsonl_sha256",
    "first_global_receipt_position",
    "last_global_receipt_position",
    "receipt_count",
}


class DiscoveryPollCorpusCutV01Error(ValueError):
    """Raised when a v0.1 corpus cut cannot be reproduced exactly."""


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
        raise DiscoveryPollCorpusCutV01Error(f"{name} is not finite JSON") from exc
    if len(raw) > maximum:
        raise DiscoveryPollCorpusCutV01Error(f"{name} exceeds its byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise DiscoveryPollCorpusCutV01Error(f"duplicate JSON key {key!r}")
        value[key] = child
    return value


def _reject_json_constant(value: str) -> object:
    raise DiscoveryPollCorpusCutV01Error(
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
        raise DiscoveryPollCorpusCutV01Error(
            f"{name} must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, DiscoveryPollCorpusCutV01Error):
            raise
        raise DiscoveryPollCorpusCutV01Error(f"{name} is invalid JSON") from exc
    if type(value) is not dict:
        raise DiscoveryPollCorpusCutV01Error(f"{name} root must be an exact object")
    if _canonical_json_bytes(value, maximum=maximum, name=name) != raw:
        raise DiscoveryPollCorpusCutV01Error(f"{name} is not canonical JSON")
    return value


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
        raise DiscoveryPollCorpusCutV01Error(f"{name} is outside its allowed bounds")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise DiscoveryPollCorpusCutV01Error(f"{name} is not a safe identifier")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise DiscoveryPollCorpusCutV01Error(
            f"{name} must be a lowercase SHA-256 digest"
        )
    return value


def _timestamp(value: object, *, name: str) -> datetime:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _UTC_TIMESTAMP.fullmatch(value) is None:
        raise DiscoveryPollCorpusCutV01Error(f"{name} is not canonical UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise DiscoveryPollCorpusCutV01Error(f"{name} is not valid UTC") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != UTC.utcoffset(parsed):
        raise DiscoveryPollCorpusCutV01Error(f"{name} is not UTC")
    return parsed


def _check_exact_keys(payload: dict[str, Any], expected: set[str], *, name: str) -> None:
    if set(payload) != expected:
        raise DiscoveryPollCorpusCutV01Error(f"{name} has an unexpected key set")


def _validated_index_record(payload: dict[str, Any]) -> dict[str, Any]:
    _check_exact_keys(payload, _INDEX_KEYS, name="segment-index record")
    if payload["schema_version"] != CORPUS_CUT_SEGMENT_INDEX_V01_SCHEMA_VERSION:
        raise DiscoveryPollCorpusCutV01Error("segment-index schema version differs")
    _exact_int(
        payload["segment_index"],
        name="segment index",
        maximum=MAX_CORPUS_CUT_SEGMENTS - 1,
    )
    _digest(
        payload["segment_manifest_file_sha256"],
        name="segment manifest file digest",
    )
    _exact_int(
        payload["segment_jsonl_byte_count"],
        name="segment JSONL byte count",
        minimum=1,
    )
    _digest(payload["segment_jsonl_sha256"], name="segment JSONL digest")
    first = _exact_int(
        payload["first_global_receipt_position"],
        name="first global receipt position",
    )
    last = _exact_int(
        payload["last_global_receipt_position"],
        name="last global receipt position",
    )
    count = _exact_int(
        payload["receipt_count"],
        name="segment receipt count",
        minimum=1,
        maximum=MAX_CORPUS_CUT_RECEIPTS,
    )
    if last < first or last - first + 1 != count:
        raise DiscoveryPollCorpusCutV01Error(
            "segment-index global extent differs from its receipt count"
        )
    return payload


def load_discovery_poll_corpus_cut_segment_index_v01(
    raw: object,
) -> tuple[Mapping[str, object], ...]:
    """Load the exact canonical ordered segment-index JSONL (empty is valid)."""

    if type(raw) is not bytes:
        raise TypeError("segment-index JSONL must have exact type bytes")
    if len(raw) > MAX_CORPUS_CUT_INDEX_JSONL_BYTES:
        raise DiscoveryPollCorpusCutV01Error("segment-index JSONL exceeds its byte cap")
    if not raw:
        return ()
    if b"\r" in raw or not raw.endswith(b"\n"):
        raise DiscoveryPollCorpusCutV01Error(
            "segment-index JSONL must contain canonical LF records"
        )
    lines = raw.splitlines(keepends=True)
    if len(lines) > MAX_CORPUS_CUT_SEGMENTS:
        raise DiscoveryPollCorpusCutV01Error("segment-index exceeds its record cap")
    records: list[Mapping[str, object]] = []
    expected_first = 0
    total_receipts = 0
    manifest_digests: set[str] = set()
    for position, line in enumerate(lines):
        if not line or line == b"\n" or len(line) > MAX_CORPUS_CUT_INDEX_RECORD_BYTES:
            raise DiscoveryPollCorpusCutV01Error(
                "segment-index contains a blank or oversized record"
            )
        payload = _validated_index_record(
            _strict_json_object(
                line,
                maximum=MAX_CORPUS_CUT_INDEX_RECORD_BYTES,
                name="segment-index record",
            )
        )
        if payload["segment_index"] != position:
            raise DiscoveryPollCorpusCutV01Error(
                "segment-index records are deleted, duplicated, or reordered"
            )
        if payload["first_global_receipt_position"] != expected_first:
            raise DiscoveryPollCorpusCutV01Error(
                "segment-index global positions are not contiguous from zero"
            )
        expected_first = int(payload["last_global_receipt_position"]) + 1
        total_receipts += int(payload["receipt_count"])
        if total_receipts > MAX_CORPUS_CUT_RECEIPTS:
            raise DiscoveryPollCorpusCutV01Error(
                "segment-index exceeds the plan-corpus receipt cap"
            )
        manifest_digest = str(payload["segment_manifest_file_sha256"])
        if manifest_digest in manifest_digests:
            raise DiscoveryPollCorpusCutV01Error(
                "segment-index repeats a segment-manifest file"
            )
        manifest_digests.add(manifest_digest)
        records.append(MappingProxyType(dict(payload)))
    return tuple(records)


def _validated_manifest_payload_bytes(raw: object) -> dict[str, Any]:
    payload = _strict_json_object(
        raw, maximum=MAX_CORPUS_CUT_MANIFEST_BYTES, name="corpus-cut manifest"
    )
    _check_exact_keys(payload, _MANIFEST_KEYS, name="corpus-cut manifest")
    if payload["schema_version"] != DISCOVERY_POLL_CORPUS_CUT_MANIFEST_V01_SCHEMA_VERSION:
        raise DiscoveryPollCorpusCutV01Error("corpus-cut manifest schema differs")
    if payload["receipt_schema_version"] != RECEIPT_SCHEMA_VERSION:
        raise DiscoveryPollCorpusCutV01Error("receipt schema version differs")
    if payload["segment_manifest_schema_version"] != SEGMENT_MANIFEST_SCHEMA_VERSION:
        raise DiscoveryPollCorpusCutV01Error("segment schema version differs")
    if payload["transport_manifest_schema_version"] != TRANSPORT_MANIFEST_SCHEMA_VERSION:
        raise DiscoveryPollCorpusCutV01Error("transport schema version differs")
    if (
        payload["segment_manifest_index_schema_version"]
        != CORPUS_CUT_SEGMENT_INDEX_V01_SCHEMA_VERSION
    ):
        raise DiscoveryPollCorpusCutV01Error("segment-index schema version differs")
    _identifier(payload["plan_id"], name="plan ID")
    _digest(payload["plan_manifest_file_sha256"], name="plan manifest file digest")
    for field in _IDENTITY_FIELDS[:3]:
        _identifier(payload[field], name=field)
    for field in _IDENTITY_FIELDS[3:]:
        _digest(payload[field], name=field)
    _timestamp(payload["corpus_cut_at"], name="corpus cut time")
    segment_count = _exact_int(
        payload["segment_count"],
        name="segment count",
        maximum=MAX_CORPUS_CUT_SEGMENTS,
    )
    receipt_count = _exact_int(
        payload["receipt_count"],
        name="receipt count",
        maximum=MAX_CORPUS_CUT_RECEIPTS,
    )
    index_bytes = _exact_int(
        payload["segment_manifest_index_jsonl_byte_count"],
        name="segment-index JSONL byte count",
        maximum=MAX_CORPUS_CUT_INDEX_JSONL_BYTES,
    )
    _digest(
        payload["segment_manifest_index_jsonl_sha256"],
        name="segment-index JSONL digest",
    )
    endpoint_digest_fields = (
        "first_segment_manifest_file_sha256",
        "tail_segment_manifest_file_sha256",
    )
    endpoint_position_fields = (
        "first_global_receipt_position",
        "last_global_receipt_position",
    )
    if segment_count == 0 or receipt_count == 0:
        if segment_count != 0 or receipt_count != 0:
            raise DiscoveryPollCorpusCutV01Error(
                "zero segment and receipt counts must occur together"
            )
        endpoint_fields = (*endpoint_digest_fields, *endpoint_position_fields)
        if any(payload[field] is not None for field in endpoint_fields):
            raise DiscoveryPollCorpusCutV01Error(
                "empty corpus endpoints must all be null"
            )
        if index_bytes != 0 or payload["segment_manifest_index_jsonl_sha256"] != _sha256(b""):
            raise DiscoveryPollCorpusCutV01Error(
                "empty corpus must bind the exact empty segment index"
            )
    else:
        if segment_count > receipt_count:
            raise DiscoveryPollCorpusCutV01Error(
                "non-empty segment count exceeds receipt count"
            )
        for field in endpoint_digest_fields:
            _digest(payload[field], name=field)
        first = _exact_int(
            payload["first_global_receipt_position"],
            name="first global receipt position",
        )
        last = _exact_int(
            payload["last_global_receipt_position"],
            name="last global receipt position",
        )
        if first != 0 or last != receipt_count - 1 or index_bytes == 0:
            raise DiscoveryPollCorpusCutV01Error(
                "non-empty corpus endpoints or segment index are inconsistent"
            )
    observed_body = _digest(
        payload["corpus_cut_manifest_body_sha256"],
        name="corpus-cut manifest body digest",
    )
    body = dict(payload)
    del body["corpus_cut_manifest_body_sha256"]
    expected_body = _sha256(
        _canonical_json_bytes(
            body, maximum=MAX_CORPUS_CUT_MANIFEST_BYTES, name="corpus-cut body"
        )
    )
    if observed_body != expected_body:
        raise DiscoveryPollCorpusCutV01Error(
            "corpus-cut manifest body self-hash differs"
        )
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class DiscoveryPollCorpusCutManifestV01(_FactoryArtifact):
    """Factory-issued immutable canonical corpus-cut manifest."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _manifest_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def corpus_cut_manifest_body_sha256(self) -> str:
        return str(_manifest_payload(self)["corpus_cut_manifest_body_sha256"])

    @property
    def segment_count(self) -> int:
        return int(_manifest_payload(self)["segment_count"])

    @property
    def receipt_count(self) -> int:
        return int(_manifest_payload(self)["receipt_count"])


class DiscoveryPollCorpusCutBundleV01(_FactoryArtifact):
    """Factory-issued immutable pair of manifest and exact index bytes."""

    __slots__ = ("_manifest", "_segment_index_bytes", "_provenance")

    @property
    def manifest(self) -> DiscoveryPollCorpusCutManifestV01:
        _bundle_parts(self)
        return self._manifest

    @property
    def segment_manifest_index_jsonl_bytes(self) -> bytes:
        _bundle_parts(self)
        return bytes(self._segment_index_bytes)


def _manifest_payload(manifest: object) -> dict[str, Any]:
    if type(manifest) is not DiscoveryPollCorpusCutManifestV01:
        raise TypeError(
            "manifest must have exact type DiscoveryPollCorpusCutManifestV01"
        )
    if getattr(manifest, "_provenance", None) is not _MANIFEST_PROVENANCE:
        raise DiscoveryPollCorpusCutV01Error("corpus-cut manifest was not factory-issued")
    raw = getattr(manifest, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise DiscoveryPollCorpusCutV01Error("corpus-cut sealed bytes are absent")
    return _validated_manifest_payload_bytes(raw)


def _bundle_parts(
    bundle: object,
) -> tuple[DiscoveryPollCorpusCutManifestV01, bytes]:
    if type(bundle) is not DiscoveryPollCorpusCutBundleV01:
        raise TypeError("bundle must have exact type DiscoveryPollCorpusCutBundleV01")
    if getattr(bundle, "_provenance", None) is not _BUNDLE_PROVENANCE:
        raise DiscoveryPollCorpusCutV01Error("corpus-cut bundle was not factory-issued")
    manifest = getattr(bundle, "_manifest", None)
    raw = getattr(bundle, "_segment_index_bytes", None)
    payload = _manifest_payload(manifest)
    records = load_discovery_poll_corpus_cut_segment_index_v01(raw)
    assert type(raw) is bytes
    index_size_differs = (
        len(raw) != payload["segment_manifest_index_jsonl_byte_count"]
    )
    index_digest_differs = (
        _sha256(raw) != payload["segment_manifest_index_jsonl_sha256"]
    )
    if index_size_differs or index_digest_differs:
        raise DiscoveryPollCorpusCutV01Error(
            "sealed segment index differs from the corpus-cut manifest"
        )
    indexed_receipts = sum(int(record["receipt_count"]) for record in records)
    if (
        len(records) != payload["segment_count"]
        or indexed_receipts != payload["receipt_count"]
    ):
        raise DiscoveryPollCorpusCutV01Error(
            "sealed segment-index aggregate counts differ from the manifest"
        )
    if records:
        first_record = records[0]
        tail_record = records[-1]
        aggregate_endpoints = {
            "first_segment_manifest_file_sha256": first_record[
                "segment_manifest_file_sha256"
            ],
            "tail_segment_manifest_file_sha256": tail_record[
                "segment_manifest_file_sha256"
            ],
            "first_global_receipt_position": first_record[
                "first_global_receipt_position"
            ],
            "last_global_receipt_position": tail_record[
                "last_global_receipt_position"
            ],
        }
        if any(
            payload[field] != value
            for field, value in aggregate_endpoints.items()
        ):
            raise DiscoveryPollCorpusCutV01Error(
                "sealed segment-index endpoints differ from the manifest"
            )
    return manifest, raw


def load_discovery_poll_corpus_cut_manifest_v01(
    raw: object,
) -> DiscoveryPollCorpusCutManifestV01:
    """Load one exact canonical, self-hashing v0.1 corpus-cut manifest."""

    _validated_manifest_payload_bytes(raw)
    assert type(raw) is bytes
    manifest = object.__new__(DiscoveryPollCorpusCutManifestV01)
    object.__setattr__(manifest, "_canonical_bytes", bytes(raw))
    object.__setattr__(manifest, "_provenance", _MANIFEST_PROVENANCE)
    return manifest


def _snapshot_segments(
    segments: object,
) -> tuple[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03], ...]:
    if type(segments) is not tuple:
        raise TypeError("segments must be an exact tuple of exact pairs")
    if len(segments) > MAX_CORPUS_CUT_SEGMENTS:
        raise DiscoveryPollCorpusCutV01Error("corpus cut exceeds its segment cap")
    checked: list[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03]] = []
    corpus_jsonl_byte_count = 0
    for item in segments:
        if type(item) is not tuple or len(item) != 2:
            raise TypeError("each segment must be an exact (bytes, manifest) tuple")
        raw, manifest = item
        if type(raw) is not bytes:
            raise TypeError("segment JSONL must have exact type bytes")
        if type(manifest) is not segment_v03.DiscoveryPollSegmentManifestV03:
            raise TypeError("segment manifest must have exact v0.3 manifest type")
        corpus_jsonl_byte_count += len(raw)
        if (
            corpus_jsonl_byte_count
            > segment_v03.MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES
        ):
            raise DiscoveryPollCorpusCutV01Error(
                "corpus exceeds the v0.3 segment-corpus JSONL byte cap"
            )
        checked.append((raw, manifest))
    return tuple(checked)


def _issue_bundle(
    manifest: DiscoveryPollCorpusCutManifestV01, index_raw: bytes
) -> DiscoveryPollCorpusCutBundleV01:
    bundle = object.__new__(DiscoveryPollCorpusCutBundleV01)
    object.__setattr__(bundle, "_manifest", manifest)
    object.__setattr__(bundle, "_segment_index_bytes", bytes(index_raw))
    object.__setattr__(bundle, "_provenance", _BUNDLE_PROVENANCE)
    _bundle_parts(bundle)
    return bundle


def build_discovery_poll_corpus_cut_v01(
    segments: object,
    *,
    plan_id: str,
    plan_manifest_file_sha256: str,
    ledger_id: str,
    source_id: str,
    city_id: str,
    source_registration_sha256: str,
    query_sha256: str,
    poll_interval_sha256: str,
    corpus_cut_at: str,
) -> DiscoveryPollCorpusCutBundleV01:
    """Replay and seal a local corpus codec; cadence-plan bridging is separate."""

    checked_identity = (
        _identifier(ledger_id, name="ledger ID"),
        _identifier(source_id, name="source ID"),
        _identifier(city_id, name="city ID"),
        _digest(source_registration_sha256, name="source registration digest"),
        _digest(query_sha256, name="query digest"),
        _digest(poll_interval_sha256, name="poll-interval digest"),
    )
    checked_plan_id = _identifier(plan_id, name="plan ID")
    checked_plan_digest = _digest(
        plan_manifest_file_sha256, name="plan manifest file digest"
    )
    cut_time = _timestamp(corpus_cut_at, name="corpus cut time")
    snapshot = _snapshot_segments(segments)

    records: list[dict[str, object]] = []
    receipt_count = 0
    if snapshot:
        # Manifest counts and identity are available without decoding the much
        # larger receipt JSONL.  Enforce the stricter plan-corpus cap before
        # asking the segment layer to allocate and replay up to its own cap.
        manifest_payloads: list[dict[str, Any]] = []
        manifest_file_bytes: list[bytes] = []
        declared_receipt_count = 0
        try:
            for _, manifest in snapshot:
                manifest_raw = manifest.canonical_json_bytes()
                payload = json.loads(manifest_raw)
                observed_identity = tuple(
                    str(payload[field]) for field in _IDENTITY_FIELDS
                )
                if observed_identity != checked_identity:
                    raise DiscoveryPollCorpusCutV01Error(
                        "segment identity differs from the explicit corpus identity"
                    )
                wrong_segment_schema = (
                    payload["schema_version"] != SEGMENT_MANIFEST_SCHEMA_VERSION
                )
                wrong_receipt_schema = (
                    payload["receipt_schema_version"] != RECEIPT_SCHEMA_VERSION
                )
                if wrong_segment_schema or wrong_receipt_schema:
                    raise DiscoveryPollCorpusCutV01Error(
                        "segment/receipt schema pair is not the frozen v0.3/v0.2 pair"
                    )
                declared_receipt_count += int(payload["receipt_count"])
                if declared_receipt_count > MAX_CORPUS_CUT_RECEIPTS:
                    raise DiscoveryPollCorpusCutV01Error(
                        "corpus exceeds the plan-corpus receipt cap"
                    )
                manifest_payloads.append(payload)
                manifest_file_bytes.append(manifest_raw)
        except segment_v03.DiscoveryPollSegmentChainV03Error as exc:
            raise DiscoveryPollCorpusCutV01Error(
                "segment manifest is not an intact factory-issued v0.3 artifact"
            ) from exc
        tail_payload = manifest_payloads[-1]
        if cut_time < _timestamp(
            tail_payload["last_ledger_observed_at"],
            name="tail ledger-observation time",
        ):
            raise DiscoveryPollCorpusCutV01Error(
                "corpus cut precedes the tail ledger-observation time"
            )
        try:
            replayed = segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
                snapshot
            )
        except segment_v03.DiscoveryPollSegmentChainV03Error as exc:
            raise DiscoveryPollCorpusCutV01Error(
                "corpus is not an exact complete v0.3 segment chain"
            ) from exc
        for position, ((raw, _), receipts) in enumerate(
            zip(snapshot, replayed, strict=True)
        ):
            manifest_raw = manifest_file_bytes[position]
            payload = manifest_payloads[position]
            receipt_count += len(receipts)
            if receipt_count > MAX_CORPUS_CUT_RECEIPTS:
                raise DiscoveryPollCorpusCutV01Error(
                    "corpus exceeds the plan-corpus receipt cap"
                )
            records.append(
                {
                    "schema_version": CORPUS_CUT_SEGMENT_INDEX_V01_SCHEMA_VERSION,
                    "segment_index": position,
                    "segment_manifest_file_sha256": _sha256(manifest_raw),
                    "segment_jsonl_byte_count": len(raw),
                    "segment_jsonl_sha256": _sha256(raw),
                    "first_global_receipt_position": payload["first_global_position"],
                    "last_global_receipt_position": payload["last_global_position"],
                    "receipt_count": len(receipts),
                }
            )
        if receipt_count != declared_receipt_count:
            raise DiscoveryPollCorpusCutV01Error(
                "segment manifest counts differ from replayed receipt counts"
            )

    index_parts = tuple(
        _canonical_json_bytes(
            record,
            maximum=MAX_CORPUS_CUT_INDEX_RECORD_BYTES,
            name="segment-index record",
        )
        for record in records
    )
    index_raw = b"".join(index_parts)
    if len(index_raw) > MAX_CORPUS_CUT_INDEX_JSONL_BYTES:
        raise DiscoveryPollCorpusCutV01Error("segment-index JSONL exceeds its byte cap")
    load_discovery_poll_corpus_cut_segment_index_v01(index_raw)

    if snapshot:
        first_manifest_raw = snapshot[0][1].canonical_json_bytes()
        tail_manifest_raw = snapshot[-1][1].canonical_json_bytes()
        first_manifest_digest: str | None = _sha256(first_manifest_raw)
        tail_manifest_digest: str | None = _sha256(tail_manifest_raw)
        first_global: int | None = 0
        last_global: int | None = receipt_count - 1
    else:
        first_manifest_digest = None
        tail_manifest_digest = None
        first_global = None
        last_global = None
    body: dict[str, object] = {
        "schema_version": DISCOVERY_POLL_CORPUS_CUT_MANIFEST_V01_SCHEMA_VERSION,
        "plan_id": checked_plan_id,
        "plan_manifest_file_sha256": checked_plan_digest,
        "ledger_id": checked_identity[0],
        "source_id": checked_identity[1],
        "city_id": checked_identity[2],
        "source_registration_sha256": checked_identity[3],
        "query_sha256": checked_identity[4],
        "poll_interval_sha256": checked_identity[5],
        "receipt_schema_version": RECEIPT_SCHEMA_VERSION,
        "segment_manifest_schema_version": SEGMENT_MANIFEST_SCHEMA_VERSION,
        "transport_manifest_schema_version": TRANSPORT_MANIFEST_SCHEMA_VERSION,
        "segment_manifest_index_schema_version": CORPUS_CUT_SEGMENT_INDEX_V01_SCHEMA_VERSION,
        "corpus_cut_at": corpus_cut_at,
        "segment_count": len(snapshot),
        "receipt_count": receipt_count,
        "first_segment_manifest_file_sha256": first_manifest_digest,
        "tail_segment_manifest_file_sha256": tail_manifest_digest,
        "first_global_receipt_position": first_global,
        "last_global_receipt_position": last_global,
        "segment_manifest_index_jsonl_byte_count": len(index_raw),
        "segment_manifest_index_jsonl_sha256": _sha256(index_raw),
    }
    body["corpus_cut_manifest_body_sha256"] = _sha256(
        _canonical_json_bytes(
            body, maximum=MAX_CORPUS_CUT_MANIFEST_BYTES, name="corpus-cut body"
        )
    )
    manifest = load_discovery_poll_corpus_cut_manifest_v01(
        _canonical_json_bytes(
            body, maximum=MAX_CORPUS_CUT_MANIFEST_BYTES, name="corpus-cut manifest"
        )
    )
    return _issue_bundle(manifest, index_raw)


def validate_discovery_poll_corpus_cut_v01(
    segments: object,
    segment_manifest_index_jsonl_bytes: object,
    *,
    expected_manifest: DiscoveryPollCorpusCutManifestV01,
) -> DiscoveryPollCorpusCutBundleV01:
    """Mechanically rebuild segments plus index against an expected manifest."""

    payload = _manifest_payload(expected_manifest)
    if type(segment_manifest_index_jsonl_bytes) is not bytes:
        raise TypeError("segment-index JSONL must have exact type bytes")
    load_discovery_poll_corpus_cut_segment_index_v01(
        segment_manifest_index_jsonl_bytes
    )
    regenerated = build_discovery_poll_corpus_cut_v01(
        segments,
        plan_id=payload["plan_id"],
        plan_manifest_file_sha256=payload["plan_manifest_file_sha256"],
        ledger_id=payload["ledger_id"],
        source_id=payload["source_id"],
        city_id=payload["city_id"],
        source_registration_sha256=payload["source_registration_sha256"],
        query_sha256=payload["query_sha256"],
        poll_interval_sha256=payload["poll_interval_sha256"],
        corpus_cut_at=payload["corpus_cut_at"],
    )
    if (
        regenerated.segment_manifest_index_jsonl_bytes
        != segment_manifest_index_jsonl_bytes
    ):
        raise DiscoveryPollCorpusCutV01Error(
            "supplied segment index differs from mechanical corpus replay"
        )
    if regenerated.manifest.canonical_json_bytes() != expected_manifest.canonical_json_bytes():
        raise DiscoveryPollCorpusCutV01Error(
            "supplied corpus-cut manifest differs from mechanical corpus replay"
        )
    return regenerated


def project_discovery_poll_corpus_cut_plan_binding_v01(
    corpus_cut: DiscoveryPollCorpusCutBundleV01,
    *,
    expected_current_plan_manifest_file_sha256: str,
    replacement_plan_manifest_file_sha256: str,
) -> DiscoveryPollCorpusCutBundleV01:
    """Project only the complete plan-file binding of one intact corpus cut.

    This helper exists for a version bridge whose original and projected plans
    share the frozen receipt/segment/cut wire formats.  It fully revalidates the
    factory-issued bundle, requires the caller to name its exact current plan-file
    digest, replaces only that field, and recomputes the cut body and complete-file
    digests.  The exact segment-index bytes and every other manifest field remain
    unchanged.

    The returned bundle is a local structural projection.  It does not supersede
    the original evidence binding, validate an external anchor, establish when
    either plan existed, or confer source, traffic-event, or scientific authority.
    """

    if type(corpus_cut) is not DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact type DiscoveryPollCorpusCutBundleV01")
    # Replay the complete sealed bundle before considering either requested digest
    # projection, so every invocation checks canonical manifest bytes, the complete
    # segment index, aggregate counts, endpoints, and factory provenance.
    manifest, index_raw = _bundle_parts(corpus_cut)
    original_raw = manifest.canonical_json_bytes()
    original_payload = _manifest_payload(manifest)
    expected_digest = _digest(
        expected_current_plan_manifest_file_sha256,
        name="expected current plan manifest file digest",
    )
    replacement_digest = _digest(
        replacement_plan_manifest_file_sha256,
        name="replacement plan manifest file digest",
    )
    if replacement_digest == expected_digest:
        raise DiscoveryPollCorpusCutV01Error(
            "replacement plan manifest file digest must differ from the current binding"
        )
    if original_payload["plan_manifest_file_sha256"] != expected_digest:
        raise DiscoveryPollCorpusCutV01Error(
            "corpus cut does not bind the expected current plan manifest file"
        )

    projected_body = dict(original_payload)
    del projected_body["corpus_cut_manifest_body_sha256"]
    projected_body["plan_manifest_file_sha256"] = replacement_digest
    projected_body["corpus_cut_manifest_body_sha256"] = _sha256(
        _canonical_json_bytes(
            projected_body,
            maximum=MAX_CORPUS_CUT_MANIFEST_BYTES,
            name="projected corpus-cut body",
        )
    )
    projected_manifest = load_discovery_poll_corpus_cut_manifest_v01(
        _canonical_json_bytes(
            projected_body,
            maximum=MAX_CORPUS_CUT_MANIFEST_BYTES,
            name="projected corpus-cut manifest",
        )
    )
    projected = _issue_bundle(projected_manifest, index_raw)

    projected_payload = _manifest_payload(projected.manifest)
    if projected.segment_manifest_index_jsonl_bytes != index_raw:
        raise DiscoveryPollCorpusCutV01Error(
            "projected corpus cut changed the exact segment-index bytes"
        )
    for field, original_value in original_payload.items():
        if field not in {
            "plan_manifest_file_sha256",
            "corpus_cut_manifest_body_sha256",
        } and projected_payload[field] != original_value:
            raise DiscoveryPollCorpusCutV01Error(
                f"projected corpus-cut field {field!r} drifted"
            )
    if projected_payload["plan_manifest_file_sha256"] != replacement_digest:
        raise DiscoveryPollCorpusCutV01Error(
            "projected corpus cut does not bind the replacement plan file"
        )
    if projected_payload["corpus_cut_manifest_body_sha256"] == original_payload[
        "corpus_cut_manifest_body_sha256"
    ]:
        raise DiscoveryPollCorpusCutV01Error(
            "original and projected corpus-cut body-hash domains collapsed"
        )
    if projected.manifest.canonical_file_sha256 == _sha256(original_raw):
        raise DiscoveryPollCorpusCutV01Error(
            "original and projected corpus-cut complete-file digest domains collapsed"
        )
    return projected


__all__ = [
    "CORPUS_CUT_SEGMENT_INDEX_V01_SCHEMA_VERSION",
    "DISCOVERY_POLL_CORPUS_CUT_MANIFEST_V01_SCHEMA_VERSION",
    "MAX_CORPUS_CUT_INDEX_JSONL_BYTES",
    "MAX_CORPUS_CUT_INDEX_RECORD_BYTES",
    "MAX_CORPUS_CUT_MANIFEST_BYTES",
    "MAX_CORPUS_CUT_RECEIPTS",
    "MAX_CORPUS_CUT_SEGMENTS",
    "RECEIPT_SCHEMA_VERSION",
    "SEGMENT_MANIFEST_SCHEMA_VERSION",
    "TRANSPORT_MANIFEST_SCHEMA_VERSION",
    "DiscoveryPollCorpusCutBundleV01",
    "DiscoveryPollCorpusCutManifestV01",
    "DiscoveryPollCorpusCutV01Error",
    "build_discovery_poll_corpus_cut_v01",
    "load_discovery_poll_corpus_cut_manifest_v01",
    "load_discovery_poll_corpus_cut_segment_index_v01",
    "project_discovery_poll_corpus_cut_plan_binding_v01",
    "validate_discovery_poll_corpus_cut_v01",
]
