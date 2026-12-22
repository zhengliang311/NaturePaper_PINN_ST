"""Factory-issued F-H1 cadence-plan v0.2 wrapper over frozen v0.1 semantics.

The v0.2 plan changes only the plan-manifest, slot-outcome, and reconciliation-
manifest schema markers.  Planned slots, requested-window artifacts, the artifact
index, receipts, segments, corpus cuts, transport manifests, and anchor reports keep
their frozen v0.1-compatible wire formats.

All shared plan semantics are replayed through public v0.1 factories.  A v0.2 bundle
seals both its original v0.2 manifest lineage and a contextually projected,
factory-issued v0.1 surrogate lineage.  Their body hashes, complete-file hashes, and
predecessor hashes are distinct domains and are revalidated position by position.
The surrogate is an internal compatibility object, never canonical v0.2 evidence.

Only homogeneous lineages are supported: genesis has no predecessor, and a
successor requires an exact v0.2 predecessor bundle.  No v0.1/v0.2 migration or
cross-version lineage is inferred here.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, Final

from . import fh1_cadence_plan_v01 as plan_v01
from . import fh1_discovery_poll_corpus_cut_v01 as corpus_cut_v01

CADENCE_PLAN_MANIFEST_V02_SCHEMA_VERSION: Final = "FH1-CADENCE-PLAN-MANIFEST-v0.2"
CADENCE_SLOT_OUTCOME_V02_SCHEMA_VERSION: Final = "FH1-CADENCE-SLOT-OUTCOME-v0.2"
CADENCE_RECONCILIATION_MANIFEST_V02_SCHEMA_VERSION: Final = (
    "FH1-CADENCE-RECONCILIATION-MANIFEST-v0.2"
)

# The v0.2 delta intentionally reuses these exact lower-layer wire versions.
CADENCE_PLANNED_SLOT_V01_SCHEMA_VERSION: Final = plan_v01.CADENCE_PLANNED_SLOT_V01_SCHEMA_VERSION
REQUESTED_WINDOW_V01_SCHEMA_VERSION: Final = plan_v01.REQUESTED_WINDOW_V01_SCHEMA_VERSION
CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION: Final = (
    plan_v01.CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION
)
EXTERNAL_ANCHOR_VALIDATION_REPORT_V01_SCHEMA_VERSION: Final = (
    plan_v01.EXTERNAL_ANCHOR_VALIDATION_REPORT_V01_SCHEMA_VERSION
)
RECEIPT_SCHEMA_VERSION: Final = plan_v01.RECEIPT_SCHEMA_VERSION
SEGMENT_MANIFEST_SCHEMA_VERSION: Final = plan_v01.SEGMENT_MANIFEST_SCHEMA_VERSION
CORPUS_CUT_MANIFEST_SCHEMA_VERSION: Final = plan_v01.CORPUS_CUT_MANIFEST_SCHEMA_VERSION
SEGMENT_MANIFEST_INDEX_SCHEMA_VERSION: Final = plan_v01.SEGMENT_MANIFEST_INDEX_SCHEMA_VERSION
TRANSPORT_MANIFEST_SCHEMA_VERSION: Final = plan_v01.TRANSPORT_MANIFEST_SCHEMA_VERSION

GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256: Final = (
    plan_v01.GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256
)
GENESIS_PREVIOUS_SLOT_FILE_SHA256: Final = plan_v01.GENESIS_PREVIOUS_SLOT_FILE_SHA256
EXPECTED_MAX_RECORDED_ATTEMPTS_PER_SLOT: Final = plan_v01.EXPECTED_MAX_RECORDED_ATTEMPTS_PER_SLOT

MAX_CADENCE_PLAN_SLOTS: Final = plan_v01.MAX_CADENCE_PLAN_SLOTS
MAX_CADENCE_PLAN_SUSPENSION_INTERVALS: Final = plan_v01.MAX_CADENCE_PLAN_SUSPENSION_INTERVALS
MAX_CADENCE_PLAN_MANIFEST_BYTES: Final = plan_v01.MAX_CADENCE_PLAN_MANIFEST_BYTES
MAX_CADENCE_PLANNED_SLOT_BYTES: Final = plan_v01.MAX_CADENCE_PLANNED_SLOT_BYTES
MAX_REQUESTED_WINDOW_BYTES: Final = plan_v01.MAX_REQUESTED_WINDOW_BYTES
MAX_CADENCE_PLANNED_SLOTS_JSONL_BYTES: Final = plan_v01.MAX_CADENCE_PLANNED_SLOTS_JSONL_BYTES
MAX_SEMANTIC_ARTIFACT_BYTES: Final = plan_v01.MAX_SEMANTIC_ARTIFACT_BYTES
MAX_CADENCE_PLAN_LINEAGE_EPOCHS: Final = plan_v01.MAX_CADENCE_PLAN_LINEAGE_EPOCHS
MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES: Final = plan_v01.MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES

_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_UTC_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z\Z", re.ASCII)
_MANIFEST_PROVENANCE = object()
_BUNDLE_PROVENANCE = object()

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
_SCHEMA_PROJECTION: Final = MappingProxyType(
    {
        "schema_version": (
            CADENCE_PLAN_MANIFEST_V02_SCHEMA_VERSION,
            plan_v01.CADENCE_PLAN_MANIFEST_V01_SCHEMA_VERSION,
        ),
        "slot_outcome_schema_version": (
            CADENCE_SLOT_OUTCOME_V02_SCHEMA_VERSION,
            plan_v01.CADENCE_SLOT_OUTCOME_V01_SCHEMA_VERSION,
        ),
        "reconciliation_manifest_schema_version": (
            CADENCE_RECONCILIATION_MANIFEST_V02_SCHEMA_VERSION,
            plan_v01.CADENCE_RECONCILIATION_MANIFEST_V01_SCHEMA_VERSION,
        ),
    }
)
_IDENTITY_FIELDS: Final = (
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
)
_SCHEMA_BRIDGE_FIELDS: Final = (
    "receipt_schema_version",
    "segment_manifest_schema_version",
    "corpus_cut_manifest_schema_version",
    "segment_manifest_index_schema_version",
    "transport_manifest_schema_version",
)


class FH1CadencePlanV02Error(ValueError):
    """Raised when a v0.2 cadence plan cannot be reproduced exactly."""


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
        raise FH1CadencePlanV02Error(f"{name} is not finite JSON") from exc
    if len(raw) > maximum:
        raise FH1CadencePlanV02Error(f"{name} exceeds its byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise FH1CadencePlanV02Error(f"duplicate JSON key {key!r}")
        value[key] = child
    return value


def _reject_json_constant(value: str) -> object:
    raise FH1CadencePlanV02Error(f"non-finite JSON constant {value!r} is forbidden")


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
        raise FH1CadencePlanV02Error(f"{name} must be one bounded LF-terminated JSON object")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, FH1CadencePlanV02Error):
            raise
        raise FH1CadencePlanV02Error(f"{name} is invalid JSON") from exc
    if type(value) is not dict:
        raise FH1CadencePlanV02Error(f"{name} root must be an exact object")
    if _canonical_json_bytes(value, maximum=maximum, name=name) != raw:
        raise FH1CadencePlanV02Error(f"{name} is not canonical JSON")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise FH1CadencePlanV02Error(f"{name} must be a lowercase SHA-256 digest")
    return value


def _timestamp(value: object, *, name: str) -> datetime:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _UTC_TIMESTAMP.fullmatch(value) is None:
        raise FH1CadencePlanV02Error(f"{name} is not canonical UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise FH1CadencePlanV02Error(f"{name} is not valid UTC") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != UTC.utcoffset(parsed):
        raise FH1CadencePlanV02Error(f"{name} is not UTC")
    return parsed


def _resigned_manifest_bytes(payload: dict[str, Any], *, name: str) -> bytes:
    body = dict(payload)
    body.pop("plan_manifest_body_sha256", None)
    body["plan_manifest_body_sha256"] = _sha256(
        _canonical_json_bytes(body, maximum=MAX_CADENCE_PLAN_MANIFEST_BYTES, name=f"{name} body")
    )
    return _canonical_json_bytes(body, maximum=MAX_CADENCE_PLAN_MANIFEST_BYTES, name=name)


def _project_v02_payload_to_v01_manifest(
    payload: dict[str, Any], *, previous_v01_file_sha256: object
) -> plan_v01.FH1CadencePlanManifestV01:
    previous_digest = _digest(
        previous_v01_file_sha256, name="v0.1 surrogate predecessor file digest"
    )
    projected = dict(payload)
    for field, (expected_v02, replacement_v01) in _SCHEMA_PROJECTION.items():
        observed = projected[field]
        if type(observed) is not str:
            raise TypeError(f"{field} must be an exact string")
        if observed != expected_v02:
            raise FH1CadencePlanV02Error(f"{field} differs from the frozen v0.2 tuple")
        projected[field] = replacement_v01
    projected["previous_plan_manifest_file_sha256"] = previous_digest
    raw = _resigned_manifest_bytes(projected, name="v0.1 surrogate cadence-plan manifest")
    try:
        return plan_v01.load_fh1_cadence_plan_manifest_v01(raw)
    except plan_v01.FH1CadencePlanV01Error as exc:
        raise FH1CadencePlanV02Error(
            "v0.2 manifest does not project to the frozen v0.1 shared-plan profile"
        ) from exc


def _project_v01_manifest_to_v02_bytes(
    manifest: object, *, previous_v02_file_sha256: object
) -> bytes:
    if type(manifest) is not plan_v01.FH1CadencePlanManifestV01:
        raise TypeError("surrogate manifest must have exact v0.1 manifest type")
    previous_digest = _digest(previous_v02_file_sha256, name="v0.2 predecessor file digest")
    try:
        raw = manifest.canonical_json_bytes()
    except plan_v01.FH1CadencePlanV01Error as exc:
        raise FH1CadencePlanV02Error("v0.1 surrogate manifest is not intact") from exc
    payload = json.loads(raw)
    for field, (replacement_v02, expected_v01) in _SCHEMA_PROJECTION.items():
        if payload[field] != expected_v01:
            raise FH1CadencePlanV02Error(f"v0.1 surrogate {field} differs from its frozen tuple")
        payload[field] = replacement_v02
    payload["previous_plan_manifest_file_sha256"] = previous_digest
    return _resigned_manifest_bytes(payload, name="v0.2 cadence-plan manifest")


def _validated_manifest_payload_bytes(raw: object) -> dict[str, Any]:
    payload = _strict_json_object(
        raw, maximum=MAX_CADENCE_PLAN_MANIFEST_BYTES, name="v0.2 cadence-plan manifest"
    )
    if set(payload) != _PLAN_MANIFEST_KEYS:
        raise FH1CadencePlanV02Error("v0.2 cadence-plan manifest has an unexpected key set")
    for field, (expected_v02, _v01_value) in _SCHEMA_PROJECTION.items():
        observed = payload[field]
        if type(observed) is not str:
            raise TypeError(f"{field} must be an exact string")
        if observed != expected_v02:
            raise FH1CadencePlanV02Error(f"{field} differs from the frozen v0.2 tuple")
    observed_body = _digest(
        payload["plan_manifest_body_sha256"], name="v0.2 plan manifest body digest"
    )
    body = dict(payload)
    del body["plan_manifest_body_sha256"]
    expected_body = _sha256(
        _canonical_json_bytes(
            body,
            maximum=MAX_CADENCE_PLAN_MANIFEST_BYTES,
            name="v0.2 cadence-plan body",
        )
    )
    if observed_body != expected_body:
        raise FH1CadencePlanV02Error("v0.2 cadence-plan manifest body self-hash differs")

    # A standalone manifest does not establish lineage.  Reusing its structurally
    # valid predecessor digest here lets the public v0.1 loader validate every
    # unchanged field without treating this temporary projection as evidence.
    original_previous = payload["previous_plan_manifest_file_sha256"]
    projected = _project_v02_payload_to_v01_manifest(
        payload, previous_v01_file_sha256=original_previous
    )
    reversed_raw = _project_v01_manifest_to_v02_bytes(
        projected, previous_v02_file_sha256=original_previous
    )
    assert type(raw) is bytes
    if reversed_raw != raw:
        raise FH1CadencePlanV02Error("v0.2 manifest projection is not byte-exactly reversible")
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1CadencePlanManifestV02(_FactoryArtifact):
    """Factory-issued immutable canonical cadence-plan v0.2 manifest."""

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


def _manifest_payload(manifest: object) -> dict[str, Any]:
    if type(manifest) is not FH1CadencePlanManifestV02:
        raise TypeError("manifest must have exact type FH1CadencePlanManifestV02")
    if getattr(manifest, "_provenance", None) is not _MANIFEST_PROVENANCE:
        raise FH1CadencePlanV02Error("v0.2 cadence-plan manifest was not factory-issued")
    raw = getattr(manifest, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise FH1CadencePlanV02Error("v0.2 cadence-plan sealed bytes are absent")
    return _validated_manifest_payload_bytes(raw)


def _issue_manifest(raw: bytes) -> FH1CadencePlanManifestV02:
    _validated_manifest_payload_bytes(raw)
    manifest = object.__new__(FH1CadencePlanManifestV02)
    object.__setattr__(manifest, "_canonical_bytes", bytes(raw))
    object.__setattr__(manifest, "_provenance", _MANIFEST_PROVENANCE)
    _manifest_payload(manifest)
    return manifest


def _validated_lineage_outer_bounds(raw_lineage: object) -> tuple[bytes, ...]:
    if type(raw_lineage) is not tuple or not raw_lineage:
        raise FH1CadencePlanV02Error("sealed v0.2 plan-manifest lineage is absent")
    if len(raw_lineage) > MAX_CADENCE_PLAN_LINEAGE_EPOCHS:
        raise FH1CadencePlanV02Error("v0.2 plan-manifest lineage exceeds its epoch cap")
    total_bytes = 0
    for raw in raw_lineage:
        if type(raw) is not bytes:
            raise TypeError("v0.2 lineage plan manifest must have exact type bytes")
        total_bytes += len(raw)
        if total_bytes > MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES:
            raise FH1CadencePlanV02Error("v0.2 plan-manifest lineage exceeds its total-byte cap")
    return raw_lineage


class FH1CadencePlanBundleV02(_FactoryArtifact):
    """Factory-issued v0.2 plan plus paired original and surrogate lineages."""

    __slots__ = (
        "_manifest",
        "_lineage_plan_manifest_bytes",
        "_surrogate_v01_bundle",
        "_provenance",
    )

    @property
    def manifest(self) -> FH1CadencePlanManifestV02:
        manifest, _, _, _ = _bundle_parts(self)
        return manifest

    @property
    def planned_slots_jsonl_bytes(self) -> bytes:
        _, surrogate, _, _ = _bundle_parts(self)
        try:
            return surrogate.planned_slots_jsonl_bytes
        except plan_v01.FH1CadencePlanV01Error as exc:
            raise FH1CadencePlanV02Error("v0.1 surrogate bundle is not intact") from exc

    @property
    def expected_requested_window_file_bytes(self) -> tuple[bytes, ...]:
        _, surrogate, _, _ = _bundle_parts(self)
        try:
            return surrogate.expected_requested_window_file_bytes
        except plan_v01.FH1CadencePlanV01Error as exc:
            raise FH1CadencePlanV02Error("v0.1 surrogate bundle is not intact") from exc

    @property
    def semantic_artifact_file_bytes(self) -> MappingProxyType[str, bytes]:
        _, surrogate, _, _ = _bundle_parts(self)
        try:
            return MappingProxyType(dict(surrogate.semantic_artifact_file_bytes))
        except plan_v01.FH1CadencePlanV01Error as exc:
            raise FH1CadencePlanV02Error("v0.1 surrogate bundle is not intact") from exc

    @property
    def suspension_reason_artifact_file_bytes(self) -> tuple[tuple[str, bytes], ...]:
        _, surrogate, _, _ = _bundle_parts(self)
        try:
            return surrogate.suspension_reason_artifact_file_bytes
        except plan_v01.FH1CadencePlanV01Error as exc:
            raise FH1CadencePlanV02Error("v0.1 surrogate bundle is not intact") from exc

    @property
    def ledger_id_lineage(self) -> tuple[str, ...]:
        _, _, _, ledger_ids = _bundle_parts(self)
        return ledger_ids

    @property
    def lineage_plan_manifest_file_bytes(self) -> tuple[bytes, ...]:
        _, _, lineage, _ = _bundle_parts(self)
        return tuple(bytes(raw) for raw in lineage)

    @property
    def planned_slots(self) -> tuple[MappingProxyType[str, object], ...]:
        _, surrogate, _, _ = _bundle_parts(self)
        try:
            return tuple(MappingProxyType(dict(record)) for record in surrogate.planned_slots)
        except plan_v01.FH1CadencePlanV01Error as exc:
            raise FH1CadencePlanV02Error("v0.1 surrogate bundle is not intact") from exc


def _bundle_parts(
    bundle: object,
) -> tuple[
    FH1CadencePlanManifestV02,
    plan_v01.FH1CadencePlanBundleV01,
    tuple[bytes, ...],
    tuple[str, ...],
]:
    if type(bundle) is not FH1CadencePlanBundleV02:
        raise TypeError("plan bundle must have exact type FH1CadencePlanBundleV02")
    if getattr(bundle, "_provenance", None) is not _BUNDLE_PROVENANCE:
        raise FH1CadencePlanV02Error("v0.2 cadence-plan bundle was not factory-issued")

    # Check caller-held outer storage before any manifest or shared-plan replay.
    lineage = _validated_lineage_outer_bounds(getattr(bundle, "_lineage_plan_manifest_bytes", None))
    manifest = getattr(bundle, "_manifest", None)
    current_payload = _manifest_payload(manifest)
    if len(lineage) != current_payload["plan_index"] + 1:
        raise FH1CadencePlanV02Error("v0.2 plan-manifest lineage length differs from plan index")
    if lineage[-1] != manifest.canonical_json_bytes():
        raise FH1CadencePlanV02Error(
            "v0.2 plan-manifest lineage tail differs from current manifest"
        )

    surrogate = getattr(bundle, "_surrogate_v01_bundle", None)
    if type(surrogate) is not plan_v01.FH1CadencePlanBundleV01:
        raise FH1CadencePlanV02Error("sealed factory-issued v0.1 surrogate bundle is absent")
    try:
        surrogate_manifest = surrogate.manifest
        surrogate_lineage = surrogate.lineage_plan_manifest_file_bytes
    except (plan_v01.FH1CadencePlanV01Error, TypeError) as exc:
        raise FH1CadencePlanV02Error("v0.1 surrogate bundle is not intact") from exc
    if len(surrogate_lineage) != len(lineage):
        raise FH1CadencePlanV02Error("v0.1 surrogate and v0.2 original lineage extents differ")

    ledger_ids: list[str] = []
    previous_v02_raw: bytes | None = None
    previous_v02_payload: dict[str, Any] | None = None
    for position, (v02_raw, v01_raw) in enumerate(zip(lineage, surrogate_lineage, strict=True)):
        v02_payload = _validated_manifest_payload_bytes(v02_raw)
        if v02_payload["plan_index"] != position:
            raise FH1CadencePlanV02Error(
                "v0.2 plan-manifest lineage index is not contiguous from genesis"
            )
        if position == 0:
            previous_v02_digest = GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256
            previous_v01_digest = GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256
        else:
            assert previous_v02_raw is not None
            assert previous_v02_payload is not None
            previous_v02_digest = _sha256(previous_v02_raw)
            previous_v01_digest = _sha256(surrogate_lineage[position - 1])
            if v02_payload["plan_start_at"] != previous_v02_payload["plan_end_at"]:
                raise FH1CadencePlanV02Error("v0.2 plan-manifest lineage epoch boundary differs")
            for field in _IDENTITY_FIELDS[1:]:
                if v02_payload[field] != previous_v02_payload[field]:
                    raise FH1CadencePlanV02Error(f"v0.2 plan-manifest lineage {field} drifted")
        if v02_payload["previous_plan_manifest_file_sha256"] != previous_v02_digest:
            raise FH1CadencePlanV02Error("v0.2 lineage predecessor complete-file digest differs")
        ledger_id = str(v02_payload["ledger_id"])
        if ledger_id in ledger_ids:
            raise FH1CadencePlanV02Error("ledger ID recurs in the v0.2 plan lineage")
        ledger_ids.append(ledger_id)

        projected = _project_v02_payload_to_v01_manifest(
            v02_payload, previous_v01_file_sha256=previous_v01_digest
        )
        if projected.canonical_json_bytes() != v01_raw:
            raise FH1CadencePlanV02Error(
                "v0.1 surrogate lineage differs from contextual v0.2 projection"
            )
        reversed_raw = _project_v01_manifest_to_v02_bytes(
            projected, previous_v02_file_sha256=previous_v02_digest
        )
        if reversed_raw != v02_raw:
            raise FH1CadencePlanV02Error(
                "contextual plan-manifest projection is not byte-exactly reversible"
            )
        previous_v02_raw = v02_raw
        previous_v02_payload = v02_payload

    if surrogate_manifest.canonical_json_bytes() != surrogate_lineage[-1]:
        raise FH1CadencePlanV02Error(
            "v0.1 surrogate lineage tail differs from its current manifest"
        )
    return manifest, surrogate, lineage, tuple(ledger_ids)


def _issue_bundle(
    manifest: FH1CadencePlanManifestV02,
    surrogate: plan_v01.FH1CadencePlanBundleV01,
    lineage: tuple[bytes, ...],
) -> FH1CadencePlanBundleV02:
    checked_lineage = _validated_lineage_outer_bounds(lineage)
    bundle = object.__new__(FH1CadencePlanBundleV02)
    object.__setattr__(bundle, "_manifest", manifest)
    object.__setattr__(
        bundle,
        "_lineage_plan_manifest_bytes",
        tuple(bytes(raw) for raw in checked_lineage),
    )
    object.__setattr__(bundle, "_surrogate_v01_bundle", surrogate)
    object.__setattr__(bundle, "_provenance", _BUNDLE_PROVENANCE)
    _bundle_parts(bundle)
    return bundle


def load_fh1_cadence_plan_manifest_v02(raw: object) -> FH1CadencePlanManifestV02:
    """Load one canonical v0.2 manifest without establishing predecessor lineage."""

    if type(raw) is not bytes:
        raise TypeError("v0.2 cadence-plan manifest bytes must have exact type bytes")
    return _issue_manifest(raw)


def load_fh1_cadence_planned_slots_v02_jsonl(
    raw: object,
    *,
    plan_manifest: FH1CadencePlanManifestV02,
    suspension_reason_artifact_file_bytes: object,
) -> tuple[MappingProxyType[str, object], ...]:
    """Replay v0.1 planned-slot bytes under an exact v0.2 plan manifest."""

    payload = _manifest_payload(plan_manifest)
    validation_projection = _project_v02_payload_to_v01_manifest(
        payload,
        previous_v01_file_sha256=payload["previous_plan_manifest_file_sha256"],
    )
    try:
        records = plan_v01.load_fh1_cadence_planned_slots_v01_jsonl(
            raw,
            plan_manifest=validation_projection,
            suspension_reason_artifact_file_bytes=suspension_reason_artifact_file_bytes,
        )
    except plan_v01.FH1CadencePlanV01Error as exc:
        raise FH1CadencePlanV02Error(
            "planned-slot JSONL does not reproduce the v0.2 plan manifest"
        ) from exc
    return tuple(MappingProxyType(dict(record)) for record in records)


def _previous_context(
    payload: dict[str, Any], previous_plan: object
) -> tuple[
    plan_v01.FH1CadencePlanBundleV01 | None,
    tuple[bytes, ...],
    str,
    str,
]:
    if payload["plan_index"] == 0:
        if previous_plan is not None:
            raise FH1CadencePlanV02Error("genesis v0.2 plan must not have a predecessor bundle")
        return (
            None,
            (),
            GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256,
            GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256,
        )
    if type(previous_plan) is not FH1CadencePlanBundleV02:
        raise TypeError("successor v0.2 plan requires exact previous v0.2 bundle")
    previous_manifest, previous_surrogate, previous_lineage, previous_ledgers = _bundle_parts(
        previous_plan
    )
    previous_payload = _manifest_payload(previous_manifest)
    previous_v02_digest = previous_manifest.canonical_file_sha256
    previous_v01_digest = previous_surrogate.manifest.canonical_file_sha256
    if payload["previous_plan_manifest_file_sha256"] != previous_v02_digest:
        raise FH1CadencePlanV02Error("previous v0.2 plan complete-file digest differs")
    if payload["plan_index"] != previous_payload["plan_index"] + 1:
        raise FH1CadencePlanV02Error("v0.2 successor plan index is not contiguous")
    if payload["plan_start_at"] != previous_payload["plan_end_at"]:
        raise FH1CadencePlanV02Error("v0.2 successor does not start at previous plan end")
    for field in _IDENTITY_FIELDS[1:]:
        if payload[field] != previous_payload[field]:
            raise FH1CadencePlanV02Error(f"v0.2 successor {field} differs from its lineage")
    if payload["ledger_id"] in previous_ledgers:
        raise FH1CadencePlanV02Error("v0.2 successor must use a new lineage-unique ledger ID")
    if len(previous_lineage) >= MAX_CADENCE_PLAN_LINEAGE_EPOCHS:
        raise FH1CadencePlanV02Error("v0.2 plan-manifest lineage exceeds its epoch cap")
    if sum(len(raw) for raw in previous_lineage) >= (MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES):
        raise FH1CadencePlanV02Error("v0.2 plan-manifest lineage exceeds its total-byte cap")
    return (
        previous_surrogate,
        previous_lineage,
        previous_v02_digest,
        previous_v01_digest,
    )


def build_fh1_cadence_plan_v02(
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
    previous_plan: FH1CadencePlanBundleV02 | None = None,
) -> FH1CadencePlanBundleV02:
    """Build one homogeneous v0.2 plan using the frozen v0.1 shared-plan core."""

    if previous_plan is not None and type(previous_plan) is not FH1CadencePlanBundleV02:
        raise TypeError("previous_plan must have exact v0.2 plan-bundle type or be None")
    if previous_plan is None:
        previous_surrogate = None
        previous_lineage: tuple[bytes, ...] = ()
        previous_v02_digest = GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256
        previous_v01_digest = GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256
    else:
        previous_manifest, previous_surrogate, previous_lineage, _ = _bundle_parts(previous_plan)
        if len(previous_lineage) >= MAX_CADENCE_PLAN_LINEAGE_EPOCHS:
            raise FH1CadencePlanV02Error("v0.2 plan-manifest lineage exceeds its epoch cap")
        if sum(len(raw) for raw in previous_lineage) >= (MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES):
            raise FH1CadencePlanV02Error("v0.2 plan-manifest lineage exceeds its total-byte cap")
        previous_v02_digest = previous_manifest.canonical_file_sha256
        previous_v01_digest = previous_surrogate.manifest.canonical_file_sha256

    try:
        surrogate = plan_v01.build_fh1_cadence_plan_v01(
            slot_specs,
            plan_id=plan_id,
            ledger_id=ledger_id,
            source_id=source_id,
            city_id=city_id,
            source_registration_artifact_bytes=source_registration_artifact_bytes,
            query_artifact_bytes=query_artifact_bytes,
            poll_interval_artifact_bytes=poll_interval_artifact_bytes,
            plan_start_at=plan_start_at,
            plan_end_at=plan_end_at,
            cadence_microseconds=cadence_microseconds,
            early_start_tolerance_microseconds=early_start_tolerance_microseconds,
            late_start_tolerance_microseconds=late_start_tolerance_microseconds,
            completion_deadline_microseconds=completion_deadline_microseconds,
            retry_policy_artifact_bytes=retry_policy_artifact_bytes,
            requested_window_policy_artifact_bytes=requested_window_policy_artifact_bytes,
            anchor_validation_policy_artifact_bytes=anchor_validation_policy_artifact_bytes,
            declared_frozen_at=declared_frozen_at,
            previous_plan=previous_surrogate,
        )
    except plan_v01.FH1CadencePlanV01Error as exc:
        raise FH1CadencePlanV02Error("shared v0.1 plan build failed") from exc

    raw = _project_v01_manifest_to_v02_bytes(
        surrogate.manifest, previous_v02_file_sha256=previous_v02_digest
    )
    manifest = load_fh1_cadence_plan_manifest_v02(raw)
    payload = _manifest_payload(manifest)
    contextual_projection = _project_v02_payload_to_v01_manifest(
        payload, previous_v01_file_sha256=previous_v01_digest
    )
    if contextual_projection.canonical_json_bytes() != surrogate.manifest.canonical_json_bytes():
        raise FH1CadencePlanV02Error("built v0.2 manifest does not reverse to its v0.1 surrogate")
    return _issue_bundle(manifest, surrogate, (*previous_lineage, raw))


def validate_fh1_cadence_plan_v02(
    planned_slots_jsonl_bytes: object,
    *,
    expected_manifest: FH1CadencePlanManifestV02,
    source_registration_artifact_bytes: bytes,
    query_artifact_bytes: bytes,
    poll_interval_artifact_bytes: bytes,
    retry_policy_artifact_bytes: bytes,
    requested_window_policy_artifact_bytes: bytes,
    anchor_validation_policy_artifact_bytes: bytes,
    suspension_reason_artifact_file_bytes: object,
    previous_plan: FH1CadencePlanBundleV02 | None = None,
) -> FH1CadencePlanBundleV02:
    """Replay v0.2 native lineage and all shared v0.1 plan evidence."""

    payload = _manifest_payload(expected_manifest)
    (
        previous_surrogate,
        previous_lineage,
        previous_v02_digest,
        previous_v01_digest,
    ) = _previous_context(payload, previous_plan)
    surrogate_manifest = _project_v02_payload_to_v01_manifest(
        payload, previous_v01_file_sha256=previous_v01_digest
    )
    try:
        surrogate = plan_v01.validate_fh1_cadence_plan_v01(
            planned_slots_jsonl_bytes,
            expected_manifest=surrogate_manifest,
            source_registration_artifact_bytes=source_registration_artifact_bytes,
            query_artifact_bytes=query_artifact_bytes,
            poll_interval_artifact_bytes=poll_interval_artifact_bytes,
            retry_policy_artifact_bytes=retry_policy_artifact_bytes,
            requested_window_policy_artifact_bytes=requested_window_policy_artifact_bytes,
            anchor_validation_policy_artifact_bytes=anchor_validation_policy_artifact_bytes,
            suspension_reason_artifact_file_bytes=suspension_reason_artifact_file_bytes,
            previous_plan=previous_surrogate,
        )
    except plan_v01.FH1CadencePlanV01Error as exc:
        raise FH1CadencePlanV02Error("shared v0.1 plan replay failed") from exc
    reversed_raw = _project_v01_manifest_to_v02_bytes(
        surrogate.manifest, previous_v02_file_sha256=previous_v02_digest
    )
    expected_raw = expected_manifest.canonical_json_bytes()
    if reversed_raw != expected_raw:
        raise FH1CadencePlanV02Error(
            "validated surrogate does not reverse to the expected v0.2 manifest"
        )
    return _issue_bundle(expected_manifest, surrogate, (*previous_lineage, expected_raw))


def validate_fh1_cadence_plan_corpus_cut_bridge_v02(
    plan: FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
) -> corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
    """Bind a v0.1 corpus cut to the complete original v0.2 plan file."""

    manifest, _, _, _ = _bundle_parts(plan)
    plan_payload = _manifest_payload(manifest)
    if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact v0.1 corpus-cut bundle type")
    try:
        cut_raw = corpus_cut.manifest.canonical_json_bytes()
        _index_raw = corpus_cut.segment_manifest_index_jsonl_bytes
    except corpus_cut_v01.DiscoveryPollCorpusCutV01Error as exc:
        raise FH1CadencePlanV02Error("corpus-cut bundle is not intact") from exc
    cut_payload = json.loads(cut_raw)
    if cut_payload["plan_id"] != plan_payload["plan_id"]:
        raise FH1CadencePlanV02Error("corpus cut belongs to another plan")
    if cut_payload["plan_manifest_file_sha256"] != manifest.canonical_file_sha256:
        raise FH1CadencePlanV02Error(
            "corpus cut does not bind the complete original v0.2 plan file"
        )
    for field in _IDENTITY_FIELDS:
        if cut_payload[field] != plan_payload[field]:
            raise FH1CadencePlanV02Error(f"corpus-cut {field} differs from plan")
    for field in _SCHEMA_BRIDGE_FIELDS:
        observed = (
            cut_payload["schema_version"]
            if field == "corpus_cut_manifest_schema_version"
            else cut_payload[field]
        )
        if observed != plan_payload[field]:
            raise FH1CadencePlanV02Error(f"corpus-cut {field} differs from plan")
    return corpus_cut


def fh1_cadence_corpus_cut_reaches_final_deadline_v02(
    plan: FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
) -> bool:
    """Compare the local cut declaration with the final v0.2 plan deadline."""

    validated_cut = validate_fh1_cadence_plan_corpus_cut_bridge_v02(plan, corpus_cut)
    _, surrogate, _, _ = _bundle_parts(plan)
    try:
        slots = surrogate.planned_slots
    except plan_v01.FH1CadencePlanV01Error as exc:
        raise FH1CadencePlanV02Error("v0.1 surrogate bundle is not intact") from exc
    final_deadline = _timestamp(
        slots[-1]["completion_deadline_at"], name="final completion deadline"
    )
    cut_payload = json.loads(validated_cut.manifest.canonical_json_bytes())
    cut_at = _timestamp(cut_payload["corpus_cut_at"], name="corpus cut time")
    return cut_at >= final_deadline


__all__ = [
    "CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION",
    "CADENCE_PLAN_MANIFEST_V02_SCHEMA_VERSION",
    "CADENCE_PLANNED_SLOT_V01_SCHEMA_VERSION",
    "CADENCE_RECONCILIATION_MANIFEST_V02_SCHEMA_VERSION",
    "CADENCE_SLOT_OUTCOME_V02_SCHEMA_VERSION",
    "CORPUS_CUT_MANIFEST_SCHEMA_VERSION",
    "EXPECTED_MAX_RECORDED_ATTEMPTS_PER_SLOT",
    "EXTERNAL_ANCHOR_VALIDATION_REPORT_V01_SCHEMA_VERSION",
    "GENESIS_PREVIOUS_PLAN_MANIFEST_FILE_SHA256",
    "GENESIS_PREVIOUS_SLOT_FILE_SHA256",
    "MAX_CADENCE_PLAN_LINEAGE_EPOCHS",
    "MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES",
    "MAX_CADENCE_PLAN_MANIFEST_BYTES",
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
    "FH1CadencePlanBundleV02",
    "FH1CadencePlanManifestV02",
    "FH1CadencePlanV02Error",
    "build_fh1_cadence_plan_v02",
    "fh1_cadence_corpus_cut_reaches_final_deadline_v02",
    "load_fh1_cadence_plan_manifest_v02",
    "load_fh1_cadence_planned_slots_v02_jsonl",
    "validate_fh1_cadence_plan_corpus_cut_bridge_v02",
    "validate_fh1_cadence_plan_v02",
]
