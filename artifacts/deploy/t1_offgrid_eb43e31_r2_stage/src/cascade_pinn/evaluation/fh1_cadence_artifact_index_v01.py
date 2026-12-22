"""Bounded in-memory codec for the F-H1 cadence artifact index v0.1.

The index maps every planned slot to its expected requested-window file and every
receipt in one exact corpus cut to its actual requested-window and transport-manifest
files.  Receipt ordering is derived from the validated segment corpus, never from
the enumeration order of the caller-supplied artifact map.

This module is deliberately metadata-only.  It replays canonical artifacts, receipt
metadata, transport metadata, plan identity, and complete plan/cut/segment structure.
It does not receive raw-response or parser-input preimages and therefore does not
establish source authenticity, response-body integrity, transformation correctness,
schema truth, external retention, or prospective timing.  Production-scale indexes
that exceed the explicit in-memory budget require a separate streaming writer.
The budget is a deterministic serialized-residency budget over the canonical index
and the expected-window, actual-window, and transport-manifest preimages held by this
codec.  It is not a platform-independent process-RSS bound: Python object overhead,
the already caller-resident plan/cut/segment corpus, and lower-layer replay objects
are outside that reproducible byte accounting.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, Final

from . import fh1_cadence_plan_v01 as cadence_plan
from . import fh1_discovery_poll_corpus_cut_v01 as corpus_cut_v01
from . import fh1_discovery_poll_receipt_v02 as receipt_v02
from . import fh1_discovery_poll_segment_chain_v03 as segment_v03
from . import fh1_transport_page_manifest as transport_v01

CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION: Final = (
    "FH1-CADENCE-ARTIFACT-INDEX-v0.1"
)

EXPECTED_REQUESTED_WINDOW: Final = "EXPECTED_REQUESTED_WINDOW"
ACTUAL_REQUESTED_WINDOW: Final = "ACTUAL_REQUESTED_WINDOW"
TRANSPORT_MANIFEST: Final = "TRANSPORT_MANIFEST"

MAX_CADENCE_ARTIFACT_INDEX_RECORD_BYTES: Final = 2 * 1024
MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES: Final = 2 * 1024 * 1024 * 1024
MAX_CADENCE_ARTIFACT_INDEX_RECORDS: Final = 500_000
MAX_RETAINED_RECEIPTS_PER_SLOT: Final = 1_000
DEFAULT_IN_MEMORY_BUDGET_BYTES: Final = 64 * 1024 * 1024
MAX_EXACT_INTEGER: Final = (1 << 63) - 1

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_PROVENANCE = object()
_ROLES: Final = {
    EXPECTED_REQUESTED_WINDOW,
    ACTUAL_REQUESTED_WINDOW,
    TRANSPORT_MANIFEST,
}
_ROLE_ORDER: Final = {
    EXPECTED_REQUESTED_WINDOW: 0,
    ACTUAL_REQUESTED_WINDOW: 1,
    TRANSPORT_MANIFEST: 2,
}
_RECORD_KEYS: Final = {
    "schema_version",
    "artifact_role",
    "plan_id",
    "slot_id",
    "slot_index",
    "attempt_sequence_within_slot",
    "receipt_body_sha256",
    "artifact_file_sha256",
    "artifact_byte_count",
}
_PLAN_RECEIPT_IDENTITY_FIELDS: Final = (
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
)


class FH1CadenceArtifactIndexV01Error(ValueError):
    """Raised when an artifact index or its evidence mapping is structurally invalid."""


class FH1CadenceArtifactIndexResourceError(RuntimeError):
    """Base class for local codec resource conditions with no validity judgment."""


class FH1CadenceArtifactIndexStreamingRequired(FH1CadenceArtifactIndexResourceError):
    """Raised when contract-size input needs the production streaming path.

    This condition is a resource-mode switch, not proof of structural validity.
    Streaming replay can still reject malformed or mismatched evidence.  The reported
    byte value is the observed lower bound at the point the bounded codec stops; it is
    exact only when the complete serialized working set has already been measured.
    """

    def __init__(self, *, required_bytes: int, budget_bytes: int) -> None:
        self.minimum_required_bytes = required_bytes
        # Backward-compatible spelling for callers of the first local pilot.  Its
        # semantics are explicitly a lower bound, not a promised final allocation.
        self.required_bytes = required_bytes
        self.budget_bytes = budget_bytes
        super().__init__(
            "cadence artifact index requires streaming mode "
            f"(observed serialized-residency lower bound {required_bytes} bytes "
            f"exceeds {budget_bytes}-byte in-memory budget)"
        )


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
        raise FH1CadenceArtifactIndexV01Error(f"{name} is not finite JSON") from exc
    if len(raw) > MAX_CADENCE_ARTIFACT_INDEX_RECORD_BYTES:
        raise FH1CadenceArtifactIndexV01Error(f"{name} exceeds its record byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FH1CadenceArtifactIndexV01Error(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise FH1CadenceArtifactIndexV01Error(
        f"non-finite JSON constant {value!r} is forbidden"
    )


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _SAFE_ID.fullmatch(value) is None:
        raise FH1CadenceArtifactIndexV01Error(f"{name} is not a safe identifier")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        raise FH1CadenceArtifactIndexV01Error(
            f"{name} is not a lowercase SHA-256 digest"
        )
    return value


def _exact_int(
    value: object,
    *,
    name: str,
    minimum: int = 0,
    maximum: int = MAX_EXACT_INTEGER,
) -> int:
    if type(value) is not int:
        raise FH1CadenceArtifactIndexV01Error(f"{name} must be an exact integer")
    if value < minimum or value > maximum:
        raise FH1CadenceArtifactIndexV01Error(f"{name} is outside its allowed bounds")
    return value


def _in_memory_budget(value: object) -> int:
    if type(value) is not int:
        raise TypeError("in_memory_budget_bytes must have exact type int")
    if value < 1 or value > MAX_EXACT_INTEGER:
        raise ValueError("in_memory_budget_bytes is outside its allowed bounds")
    return value


def _validated_record(value: object) -> dict[str, Any]:
    if type(value) is not dict or set(value) != _RECORD_KEYS:
        raise FH1CadenceArtifactIndexV01Error(
            "artifact-index record must be an exact nine-field object"
        )
    if value["schema_version"] != CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION:
        raise FH1CadenceArtifactIndexV01Error(
            "artifact-index record schema version differs"
        )
    role = value["artifact_role"]
    if type(role) is not str or role not in _ROLES:
        raise FH1CadenceArtifactIndexV01Error("artifact-index role is unsupported")
    _identifier(value["plan_id"], name="plan ID")
    _identifier(value["slot_id"], name="slot ID")
    _exact_int(
        value["slot_index"],
        name="slot index",
        maximum=cadence_plan.MAX_CADENCE_PLAN_SLOTS - 1,
    )
    _digest(value["artifact_file_sha256"], name="artifact file digest")
    maximum_artifact_bytes = (
        transport_v01.MAX_TRANSPORT_MANIFEST_CANONICAL_BYTES
        if role == TRANSPORT_MANIFEST
        else cadence_plan.MAX_REQUESTED_WINDOW_BYTES
    )
    _exact_int(
        value["artifact_byte_count"],
        name="artifact byte count",
        minimum=1,
        maximum=maximum_artifact_bytes,
    )
    attempt = value["attempt_sequence_within_slot"]
    receipt_digest = value["receipt_body_sha256"]
    if role == EXPECTED_REQUESTED_WINDOW:
        if attempt is not None or receipt_digest is not None:
            raise FH1CadenceArtifactIndexV01Error(
                "expected-window record carries receipt-level fields"
            )
    else:
        _exact_int(
            attempt,
            name="attempt sequence within slot",
            maximum=MAX_RETAINED_RECEIPTS_PER_SLOT - 1,
        )
        _digest(receipt_digest, name="receipt body digest")
    return value


def _record_sort_key(payload: Mapping[str, Any]) -> tuple[int, int, int, str]:
    attempt = payload["attempt_sequence_within_slot"]
    receipt_digest = payload["receipt_body_sha256"]
    return (
        int(payload["slot_index"]),
        _ROLE_ORDER[str(payload["artifact_role"])],
        -1 if attempt is None else int(attempt),
        "" if receipt_digest is None else str(receipt_digest),
    )


def _validate_record_set(records: tuple[dict[str, Any], ...]) -> None:
    plan_ids = {str(record["plan_id"]) for record in records}
    if len(plan_ids) != 1:
        raise FH1CadenceArtifactIndexV01Error(
            "artifact-index records do not belong to one plan"
        )
    expected_by_slot: dict[int, dict[str, Any]] = {}
    receipt_pair_roles: dict[tuple[int, str, int, str], set[str]] = {}
    receipt_location: dict[str, tuple[int, str, int, str]] = {}
    attempts_by_slot: dict[int, dict[int, str]] = {}
    slot_ids: dict[int, str] = {}
    slot_indexes_by_id: dict[str, int] = {}
    for record in records:
        slot_index = int(record["slot_index"])
        slot_id = str(record["slot_id"])
        previous_slot_id = slot_ids.setdefault(slot_index, slot_id)
        if previous_slot_id != slot_id:
            raise FH1CadenceArtifactIndexV01Error(
                "one artifact-index slot index carries multiple slot IDs"
            )
        previous_slot_index = slot_indexes_by_id.setdefault(slot_id, slot_index)
        if previous_slot_index != slot_index:
            raise FH1CadenceArtifactIndexV01Error(
                "one artifact-index slot ID maps to multiple slot indexes"
            )
        role = str(record["artifact_role"])
        if role == EXPECTED_REQUESTED_WINDOW:
            if slot_index in expected_by_slot:
                raise FH1CadenceArtifactIndexV01Error(
                    "artifact-index slot has multiple expected-window records"
                )
            expected_by_slot[slot_index] = record
            continue
        attempt = int(record["attempt_sequence_within_slot"])
        receipt_digest = str(record["receipt_body_sha256"])
        pair_key = (slot_index, slot_id, attempt, receipt_digest)
        roles = receipt_pair_roles.setdefault(pair_key, set())
        if role in roles:
            raise FH1CadenceArtifactIndexV01Error(
                "receipt artifact role is duplicated"
            )
        roles.add(role)
        prior_location = receipt_location.setdefault(receipt_digest, pair_key)
        if prior_location != pair_key:
            raise FH1CadenceArtifactIndexV01Error(
                "receipt body digest maps to multiple slots or attempt ranks"
            )
        slot_attempts = attempts_by_slot.setdefault(slot_index, {})
        prior_receipt = slot_attempts.setdefault(attempt, receipt_digest)
        if prior_receipt != receipt_digest:
            raise FH1CadenceArtifactIndexV01Error(
                "one slot attempt rank maps to multiple receipt body digests"
            )
    if set(expected_by_slot) != set(slot_ids):
        raise FH1CadenceArtifactIndexV01Error(
            "artifact-index receipt records have a missing expected-window slot"
        )
    if set(expected_by_slot) != set(range(len(expected_by_slot))):
        raise FH1CadenceArtifactIndexV01Error(
            "artifact-index slot indexes are not contiguous from zero"
        )
    required_pair_roles = {ACTUAL_REQUESTED_WINDOW, TRANSPORT_MANIFEST}
    if any(roles != required_pair_roles for roles in receipt_pair_roles.values()):
        raise FH1CadenceArtifactIndexV01Error(
            "receipt mapping lacks an exact actual-window/transport pair"
        )
    for attempts in attempts_by_slot.values():
        if set(attempts) != set(range(len(attempts))):
            raise FH1CadenceArtifactIndexV01Error(
                "within-slot attempt ranks are not contiguous from zero"
            )
    if len(records) != len(expected_by_slot) + 2 * len(receipt_pair_roles):
        raise FH1CadenceArtifactIndexV01Error(
            "artifact-index aggregate record count is incoherent"
        )


def _parse_index_jsonl(
    raw: object,
    *,
    in_memory_budget_bytes: int | None,
) -> tuple[dict[str, Any], ...]:
    if type(raw) is not bytes:
        raise TypeError("artifact-index JSONL must have exact type bytes")
    if not raw:
        raise FH1CadenceArtifactIndexV01Error("artifact-index JSONL is empty")
    if len(raw) > MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES:
        raise FH1CadenceArtifactIndexV01Error(
            "artifact-index JSONL exceeds its contract byte cap"
        )
    record_count = raw.count(b"\n")
    if record_count > MAX_CADENCE_ARTIFACT_INDEX_RECORDS:
        raise FH1CadenceArtifactIndexV01Error(
            "artifact-index JSONL exceeds its contract record cap"
        )
    if not raw.endswith(b"\n") or record_count == 0:
        raise FH1CadenceArtifactIndexV01Error(
            "artifact-index JSONL must contain canonical LF-terminated records"
        )
    if in_memory_budget_bytes is not None and len(raw) > in_memory_budget_bytes:
        raise FH1CadenceArtifactIndexStreamingRequired(
            required_bytes=len(raw), budget_bytes=in_memory_budget_bytes
        )
    lines = raw.split(b"\n")[:-1]
    if len(lines) != record_count:
        raise FH1CadenceArtifactIndexV01Error("artifact-index JSONL framing differs")
    records: list[dict[str, Any]] = []
    previous_key: tuple[int, int, int, str] | None = None
    for line in lines:
        if not line or len(line) + 1 > MAX_CADENCE_ARTIFACT_INDEX_RECORD_BYTES:
            raise FH1CadenceArtifactIndexV01Error(
                "artifact-index JSONL has a blank or oversized record"
            )
        record_raw = line + b"\n"
        try:
            payload = json.loads(
                record_raw,
                object_pairs_hook=_unique_object,
                parse_constant=_reject_constant,
            )
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise FH1CadenceArtifactIndexV01Error(
                "artifact-index record is invalid UTF-8 JSON"
            ) from exc
        payload = _validated_record(payload)
        if _canonical_json_bytes(payload, name="artifact-index record") != record_raw:
            raise FH1CadenceArtifactIndexV01Error(
                "artifact-index record is not canonical JSON-plus-LF"
            )
        key = _record_sort_key(payload)
        if previous_key is not None and key <= previous_key:
            raise FH1CadenceArtifactIndexV01Error(
                "artifact-index records are duplicated or not in canonical order"
            )
        previous_key = key
        records.append(payload)
    checked_records = tuple(records)
    _validate_record_set(checked_records)
    return checked_records


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1CadenceArtifactIndexV01(_FactoryArtifact):
    """Factory-issued immutable canonical artifact-index JSONL."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_jsonl_bytes(self) -> bytes:
        _artifact_parts(self)
        return bytes(self._canonical_bytes)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_jsonl_bytes())

    @property
    def record_count(self) -> int:
        return len(_artifact_parts(self))

    @property
    def records(self) -> tuple[Mapping[str, object], ...]:
        return tuple(MappingProxyType(dict(record)) for record in _artifact_parts(self))


def _artifact_parts(artifact: object) -> tuple[dict[str, Any], ...]:
    if type(artifact) is not FH1CadenceArtifactIndexV01:
        raise TypeError("artifact must have exact type FH1CadenceArtifactIndexV01")
    if getattr(artifact, "_provenance", None) is not _PROVENANCE:
        raise FH1CadenceArtifactIndexV01Error(
            "cadence artifact index was not factory-issued"
        )
    raw = getattr(artifact, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise FH1CadenceArtifactIndexV01Error(
            "cadence artifact-index sealed bytes are absent"
        )
    return _parse_index_jsonl(raw, in_memory_budget_bytes=None)


def _issue_artifact(raw: bytes) -> FH1CadenceArtifactIndexV01:
    _parse_index_jsonl(raw, in_memory_budget_bytes=None)
    artifact = object.__new__(FH1CadenceArtifactIndexV01)
    object.__setattr__(artifact, "_canonical_bytes", bytes(raw))
    object.__setattr__(artifact, "_provenance", _PROVENANCE)
    _artifact_parts(artifact)
    return artifact


def load_fh1_cadence_artifact_index_v01(
    raw: object,
    *,
    in_memory_budget_bytes: int = DEFAULT_IN_MEMORY_BUDGET_BYTES,
) -> FH1CadenceArtifactIndexV01:
    """Load canonical JSONL within its serialized-residency byte budget.

    The budget covers the supplied canonical byte payload, not interpreter-specific
    parsing overhead.  Loading makes no correspondence claim about an evidence corpus.
    """

    budget = _in_memory_budget(in_memory_budget_bytes)
    _parse_index_jsonl(raw, in_memory_budget_bytes=budget)
    assert type(raw) is bytes
    return _issue_artifact(raw)


def _snapshot_receipt_artifacts(
    value: object,
    *,
    expected_count: int,
    initial_resident_bytes: int,
    budget_bytes: int,
) -> tuple[
    dict[
        str,
        tuple[
            bytes,
            transport_v01.DiscoveryPollTransportManifest,
            bytes,
        ],
    ],
    int,
]:
    if type(value) is not tuple:
        raise TypeError("receipt_artifacts must be an exact tuple of exact triples")
    if len(value) != expected_count:
        raise FH1CadenceArtifactIndexV01Error(
            "receipt artifact mapping count differs from the corpus receipt count"
        )
    result: dict[
        str,
        tuple[bytes, transport_v01.DiscoveryPollTransportManifest, bytes],
    ] = {}
    for item in value:
        if type(item) is not tuple or len(item) != 3:
            raise TypeError(
                "each receipt artifact mapping must be an exact "
                "(receipt_body_sha256, actual_window_bytes, transport_manifest) triple"
            )
        receipt_digest, actual_window_bytes, transport_manifest = item
        checked_digest = _digest(receipt_digest, name="receipt mapping key")
        if type(actual_window_bytes) is not bytes:
            raise TypeError("actual requested-window file must have exact type bytes")
        if len(actual_window_bytes) > cadence_plan.MAX_REQUESTED_WINDOW_BYTES:
            raise FH1CadenceArtifactIndexV01Error(
                "actual requested-window file exceeds its byte cap"
            )
        try:
            cadence_plan.load_fh1_requested_window_v01(actual_window_bytes)
        except cadence_plan.FH1CadencePlanV01Error as exc:
            raise FH1CadenceArtifactIndexV01Error(
                "actual requested-window mapping is not intact"
            ) from exc
        if type(transport_manifest) is not transport_v01.DiscoveryPollTransportManifest:
            raise TypeError(
                "transport manifest must have exact type DiscoveryPollTransportManifest"
            )
        if checked_digest in result:
            raise FH1CadenceArtifactIndexV01Error(
                "receipt artifact mapping key is duplicated"
            )
        try:
            transport_bytes = transport_manifest.canonical_json_bytes()
        except transport_v01.TransportPageManifestError as exc:
            raise FH1CadenceArtifactIndexV01Error(
                "transport manifest mapping is not intact"
            ) from exc
        result[checked_digest] = (
            bytes(actual_window_bytes),
            transport_manifest,
            bytes(transport_bytes),
        )
    resident_bytes = initial_resident_bytes + sum(
        len(actual_window_bytes) + len(transport_bytes)
        for actual_window_bytes, _manifest, transport_bytes in result.values()
    )
    if resident_bytes > budget_bytes:
        raise FH1CadenceArtifactIndexStreamingRequired(
            required_bytes=resident_bytes, budget_bytes=budget_bytes
        )
    return result, resident_bytes


def _validated_expected_windows(
    *,
    plan_payload: Mapping[str, Any],
    slots: tuple[Mapping[str, object], ...],
    expected_windows: tuple[bytes, ...],
    budget_bytes: int,
) -> int:
    resident_bytes = 0
    for slot, raw in zip(slots, expected_windows, strict=True):
        try:
            window = cadence_plan.load_fh1_requested_window_v01(raw)
        except cadence_plan.FH1CadencePlanV01Error as exc:
            raise FH1CadenceArtifactIndexV01Error(
                "expected requested-window file is not intact"
            ) from exc
        payload = json.loads(window.canonical_json_bytes())
        expected = {
            "schema_version": plan_payload["requested_window_artifact_schema_version"],
            "plan_id": plan_payload["plan_id"],
            "slot_id": slot["slot_id"],
            "slot_index": slot["slot_index"],
            "source_id": plan_payload["source_id"],
            "city_id": plan_payload["city_id"],
            "query_sha256": plan_payload["query_sha256"],
            "interval_start_at": slot["expected_window_start_at"],
            "interval_end_at": slot["expected_window_end_at"],
            "boundary_semantics": "HALF_OPEN",
        }
        if any(payload[field] != expected_value for field, expected_value in expected.items()):
            raise FH1CadenceArtifactIndexV01Error(
                "expected requested window differs from its plan and slot"
            )
        if _sha256(raw) != slot["expected_requested_window_file_sha256"]:
            raise FH1CadenceArtifactIndexV01Error(
                "expected requested-window full-file digest differs from its slot"
            )
        resident_bytes += len(raw)
        if resident_bytes > budget_bytes:
            raise FH1CadenceArtifactIndexStreamingRequired(
                required_bytes=resident_bytes, budget_bytes=budget_bytes
            )
    return resident_bytes


def _replayed_receipts_with_global_positions(
    segments: object,
) -> tuple[tuple[int, receipt_v02.DiscoveryPollReceiptV02], ...]:
    # The segment-chain codec is intentionally non-empty, whereas the corpus-cut
    # contract has an exact empty form.  Its empty index/manifest was replayed by
    # the caller before this helper is reached.
    if segments == ():
        return ()
    try:
        replayed = segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
            segments
        )
    except segment_v03.DiscoveryPollSegmentChainV03Error as exc:
        raise FH1CadenceArtifactIndexV01Error(
            "segment corpus is not an exact complete v0.3 chain"
        ) from exc
    assert type(segments) is tuple
    positioned: list[tuple[int, receipt_v02.DiscoveryPollReceiptV02]] = []
    for (segment_raw, manifest), receipts in zip(segments, replayed, strict=True):
        del segment_raw
        payload = json.loads(manifest.canonical_json_bytes())
        first = int(payload["first_global_position"])
        if len(receipts) != int(payload["receipt_count"]):
            raise FH1CadenceArtifactIndexV01Error(
                "segment receipt count differs after corpus replay"
            )
        positioned.extend((first + offset, receipt) for offset, receipt in enumerate(receipts))
    if any(position != expected for expected, (position, _) in enumerate(positioned)):
        raise FH1CadenceArtifactIndexV01Error(
            "global corpus receipt positions are not contiguous from zero"
        )
    return tuple(positioned)


def _record(
    *,
    role: str,
    plan_id: str,
    slot_id: str,
    slot_index: int,
    attempt_sequence: int | None,
    receipt_digest: str | None,
    artifact_bytes: bytes,
) -> dict[str, object]:
    return {
        "schema_version": CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION,
        "artifact_role": role,
        "plan_id": plan_id,
        "slot_id": slot_id,
        "slot_index": slot_index,
        "attempt_sequence_within_slot": attempt_sequence,
        "receipt_body_sha256": receipt_digest,
        "artifact_file_sha256": _sha256(artifact_bytes),
        "artifact_byte_count": len(artifact_bytes),
    }


def _append_record_bytes(
    parts: list[bytes],
    record: dict[str, object],
    *,
    current_byte_count: int,
    resident_preimage_bytes: int,
    budget_bytes: int,
) -> int:
    raw = _canonical_json_bytes(record, name="artifact-index record")
    new_count = current_byte_count + len(raw)
    if new_count > MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES:
        raise FH1CadenceArtifactIndexV01Error(
            "artifact-index JSONL exceeds its contract byte cap"
        )
    required_resident_bytes = resident_preimage_bytes + new_count
    if required_resident_bytes > budget_bytes:
        raise FH1CadenceArtifactIndexStreamingRequired(
            required_bytes=required_resident_bytes, budget_bytes=budget_bytes
        )
    parts.append(raw)
    return new_count


def build_fh1_cadence_artifact_index_v01(
    plan: cadence_plan.FH1CadencePlanBundleV01,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    segments: object,
    receipt_artifacts: object,
    *,
    in_memory_budget_bytes: int = DEFAULT_IN_MEMORY_BUDGET_BYTES,
) -> FH1CadenceArtifactIndexV01:
    """Build the exact metadata-only slot/receipt artifact mapping.

    Actual requested-window endpoints are intentionally not compared with earlier
    actual endpoints here.  A valid endpoint regression remains retained evidence
    for the later, versioned temporal-reconciliation layer.  The explicit budget
    deterministically counts expected, actual, and transport canonical preimages plus
    the generated index bytes; it is not a process-RSS measurement.
    """

    budget = _in_memory_budget(in_memory_budget_bytes)
    if type(plan) is not cadence_plan.FH1CadencePlanBundleV01:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV01")
    if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact type DiscoveryPollCorpusCutBundleV01")
    if type(segments) is not tuple:
        raise TypeError("segments must be an exact tuple")

    try:
        cadence_plan.validate_fh1_cadence_plan_corpus_cut_bridge_v01(plan, corpus_cut)
        plan_payload = json.loads(plan.manifest.canonical_json_bytes())
        cut_payload = json.loads(corpus_cut.manifest.canonical_json_bytes())
        slots = plan.planned_slots
        expected_windows = plan.expected_requested_window_file_bytes
    except (
        cadence_plan.FH1CadencePlanV01Error,
        corpus_cut_v01.DiscoveryPollCorpusCutV01Error,
    ) as exc:
        raise FH1CadenceArtifactIndexV01Error(
            "plan-to-corpus-cut bridge is not intact"
        ) from exc

    if (
        plan_payload["artifact_index_schema_version"]
        != CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION
    ):
        raise FH1CadenceArtifactIndexV01Error(
            "cadence plan freezes another artifact-index schema version"
        )

    slot_count = int(plan_payload["slot_count"])
    receipt_count = int(cut_payload["receipt_count"])
    expected_record_count = slot_count + 2 * receipt_count
    if expected_record_count > MAX_CADENCE_ARTIFACT_INDEX_RECORDS:
        raise FH1CadenceArtifactIndexV01Error(
            "artifact-index record count exceeds its contract cap"
        )
    if len(slots) != slot_count or len(expected_windows) != slot_count:
        raise FH1CadenceArtifactIndexV01Error(
            "plan slot/window extent differs from its manifest"
        )
    expected_preimage_bytes = _validated_expected_windows(
        plan_payload=plan_payload,
        slots=slots,
        expected_windows=expected_windows,
        budget_bytes=MAX_EXACT_INTEGER,
    )
    artifact_by_receipt, receipt_preimage_bytes = _snapshot_receipt_artifacts(
        receipt_artifacts,
        expected_count=receipt_count,
        initial_resident_bytes=0,
        budget_bytes=MAX_EXACT_INTEGER,
    )
    resident_preimage_bytes = expected_preimage_bytes + receipt_preimage_bytes
    if resident_preimage_bytes > budget:
        raise FH1CadenceArtifactIndexStreamingRequired(
            required_bytes=resident_preimage_bytes, budget_bytes=budget
        )

    try:
        corpus_cut_v01.validate_discovery_poll_corpus_cut_v01(
            segments,
            corpus_cut.segment_manifest_index_jsonl_bytes,
            expected_manifest=corpus_cut.manifest,
        )
    except corpus_cut_v01.DiscoveryPollCorpusCutV01Error as exc:
        raise FH1CadenceArtifactIndexV01Error(
            "supplied segments do not reproduce the complete corpus cut"
        ) from exc
    positioned_receipts = _replayed_receipts_with_global_positions(segments)
    if len(positioned_receipts) != receipt_count:
        raise FH1CadenceArtifactIndexV01Error(
            "replayed receipt count differs from the corpus cut"
        )

    slot_by_index = {int(slot["slot_index"]): slot for slot in slots}
    if set(slot_by_index) != set(range(slot_count)):
        raise FH1CadenceArtifactIndexV01Error(
            "planned slot indexes are not contiguous from zero"
        )

    corpus_receipt_digests = {receipt.receipt_sha256 for _, receipt in positioned_receipts}
    if set(artifact_by_receipt) != corpus_receipt_digests:
        raise FH1CadenceArtifactIndexV01Error(
            "receipt artifact mappings are missing or orphaned"
        )

    receipts_by_slot: dict[
        int,
        list[
            tuple[
                int,
                str,
                bytes,
                transport_v01.DiscoveryPollTransportManifest,
                bytes,
            ]
        ],
    ] = {slot_index: [] for slot_index in range(slot_count)}
    for global_position, receipt in positioned_receipts:
        receipt_digest = receipt.receipt_sha256
        receipt_payload = json.loads(receipt.canonical_json_bytes())
        if receipt_payload["schema_version"] != plan_payload["receipt_schema_version"]:
            raise FH1CadenceArtifactIndexV01Error(
                "receipt schema version differs from the cadence plan"
            )
        for field in _PLAN_RECEIPT_IDENTITY_FIELDS:
            if receipt_payload[field] != plan_payload[field]:
                raise FH1CadenceArtifactIndexV01Error(
                    f"receipt field {field!r} differs from the cadence plan"
                )
        actual_window_bytes, transport_manifest, transport_bytes = artifact_by_receipt[
            receipt_digest
        ]
        try:
            actual_window = cadence_plan.load_fh1_requested_window_v01(
                actual_window_bytes
            )
            receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
                receipt, transport_manifest=transport_manifest
            )
        except (
            cadence_plan.FH1CadencePlanV01Error,
            receipt_v02.DiscoveryPollReceiptV02Error,
            transport_v01.TransportPageManifestError,
        ) as exc:
            raise FH1CadenceArtifactIndexV01Error(
                "receipt artifact metadata bridge is invalid"
            ) from exc
        transport_payload = json.loads(transport_manifest.canonical_json_bytes())
        if (
            transport_payload["schema_version"]
            != plan_payload["transport_manifest_schema_version"]
        ):
            raise FH1CadenceArtifactIndexV01Error(
                "transport schema version differs from the cadence plan"
            )
        if transport_payload["retry_policy_sha256"] != plan_payload["retry_policy_sha256"]:
            raise FH1CadenceArtifactIndexV01Error(
                "transport retry policy differs from the cadence plan"
            )
        actual_payload = json.loads(actual_window.canonical_json_bytes())
        slot_index = int(actual_payload["slot_index"])
        if slot_index not in slot_by_index:
            raise FH1CadenceArtifactIndexV01Error(
                "actual requested window maps outside the cadence plan"
            )
        slot = slot_by_index[slot_index]
        expected_actual_identity = {
            "schema_version": plan_payload["requested_window_artifact_schema_version"],
            "plan_id": plan_payload["plan_id"],
            "slot_id": slot["slot_id"],
            "slot_index": slot_index,
            "source_id": plan_payload["source_id"],
            "city_id": plan_payload["city_id"],
            "query_sha256": plan_payload["query_sha256"],
            "boundary_semantics": "HALF_OPEN",
        }
        if any(
            actual_payload[field] != expected
            for field, expected in expected_actual_identity.items()
        ):
            raise FH1CadenceArtifactIndexV01Error(
                "actual requested window belongs to another plan or slot"
            )
        if receipt_payload["requested_window_sha256"] != _sha256(actual_window_bytes):
            raise FH1CadenceArtifactIndexV01Error(
                "actual requested-window full-file digest differs from receipt"
            )
        receipts_by_slot[slot_index].append(
            (
                global_position,
                receipt_digest,
                actual_window_bytes,
                transport_manifest,
                transport_bytes,
            )
        )

    for slot_index, attempts in receipts_by_slot.items():
        attempts.sort(key=lambda item: item[0])
        if len(attempts) > MAX_RETAINED_RECEIPTS_PER_SLOT:
            raise FH1CadenceArtifactIndexV01Error(
                f"slot {slot_index} exceeds its retained-receipt cap"
            )

    records: list[dict[str, object]] = []
    for slot_index, (slot, expected_window_bytes) in enumerate(
        zip(slots, expected_windows, strict=True)
    ):
        records.append(
            _record(
                role=EXPECTED_REQUESTED_WINDOW,
                plan_id=str(plan_payload["plan_id"]),
                slot_id=str(slot["slot_id"]),
                slot_index=slot_index,
                attempt_sequence=None,
                receipt_digest=None,
                artifact_bytes=expected_window_bytes,
            )
        )
        for attempt_sequence, (
            _global_position,
            receipt_digest,
            actual_window_bytes,
            _transport_manifest,
            _transport_bytes,
        ) in enumerate(receipts_by_slot[slot_index]):
            records.append(
                _record(
                    role=ACTUAL_REQUESTED_WINDOW,
                    plan_id=str(plan_payload["plan_id"]),
                    slot_id=str(slot["slot_id"]),
                    slot_index=slot_index,
                    attempt_sequence=attempt_sequence,
                    receipt_digest=receipt_digest,
                    artifact_bytes=actual_window_bytes,
                )
            )
        for attempt_sequence, (
            _global_position,
            receipt_digest,
            _actual_window_bytes,
            _transport_manifest,
            transport_bytes,
        ) in enumerate(receipts_by_slot[slot_index]):
            records.append(
                _record(
                    role=TRANSPORT_MANIFEST,
                    plan_id=str(plan_payload["plan_id"]),
                    slot_id=str(slot["slot_id"]),
                    slot_index=slot_index,
                    attempt_sequence=attempt_sequence,
                    receipt_digest=receipt_digest,
                    artifact_bytes=transport_bytes,
                )
            )
    records.sort(key=_record_sort_key)
    if len(records) != expected_record_count:
        raise FH1CadenceArtifactIndexV01Error(
            "mechanical artifact-index record count differs"
        )
    parts: list[bytes] = []
    byte_count = 0
    for record in records:
        byte_count = _append_record_bytes(
            parts,
            record,
            current_byte_count=byte_count,
            resident_preimage_bytes=resident_preimage_bytes,
            budget_bytes=budget,
        )
    raw = b"".join(parts)
    artifact = load_fh1_cadence_artifact_index_v01(
        raw, in_memory_budget_bytes=budget
    )
    if artifact.record_count != expected_record_count:
        raise FH1CadenceArtifactIndexV01Error(
            "loaded artifact-index record count differs"
        )
    return artifact


def validate_fh1_cadence_artifact_index_v01(
    artifact_index_jsonl_bytes: object,
    *,
    plan: cadence_plan.FH1CadencePlanBundleV01,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    segments: object,
    receipt_artifacts: object,
    in_memory_budget_bytes: int = DEFAULT_IN_MEMORY_BUDGET_BYTES,
) -> FH1CadenceArtifactIndexV01:
    """Replay metadata and require byte-identical regeneration within one budget.

    Validation accounts for both the supplied and regenerated index byte strings in
    addition to the build-side canonical preimages.
    """

    budget = _in_memory_budget(in_memory_budget_bytes)
    supplied = load_fh1_cadence_artifact_index_v01(
        artifact_index_jsonl_bytes, in_memory_budget_bytes=budget
    )
    assert type(artifact_index_jsonl_bytes) is bytes
    remaining_budget = budget - len(artifact_index_jsonl_bytes)
    if remaining_budget < 1:
        raise FH1CadenceArtifactIndexStreamingRequired(
            required_bytes=len(artifact_index_jsonl_bytes) + 1,
            budget_bytes=budget,
        )
    try:
        regenerated = build_fh1_cadence_artifact_index_v01(
            plan,
            corpus_cut,
            segments,
            receipt_artifacts,
            in_memory_budget_bytes=remaining_budget,
        )
    except FH1CadenceArtifactIndexStreamingRequired as exc:
        raise FH1CadenceArtifactIndexStreamingRequired(
            required_bytes=len(artifact_index_jsonl_bytes) + exc.required_bytes,
            budget_bytes=budget,
        ) from exc
    if supplied.canonical_jsonl_bytes() != regenerated.canonical_jsonl_bytes():
        raise FH1CadenceArtifactIndexV01Error(
            "supplied artifact index differs from complete mechanical replay"
        )
    return regenerated


__all__ = [
    "ACTUAL_REQUESTED_WINDOW",
    "CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION",
    "DEFAULT_IN_MEMORY_BUDGET_BYTES",
    "EXPECTED_REQUESTED_WINDOW",
    "MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES",
    "MAX_CADENCE_ARTIFACT_INDEX_RECORDS",
    "MAX_CADENCE_ARTIFACT_INDEX_RECORD_BYTES",
    "MAX_RETAINED_RECEIPTS_PER_SLOT",
    "TRANSPORT_MANIFEST",
    "FH1CadenceArtifactIndexResourceError",
    "FH1CadenceArtifactIndexStreamingRequired",
    "FH1CadenceArtifactIndexV01",
    "FH1CadenceArtifactIndexV01Error",
    "build_fh1_cadence_artifact_index_v01",
    "load_fh1_cadence_artifact_index_v01",
    "validate_fh1_cadence_artifact_index_v01",
]
