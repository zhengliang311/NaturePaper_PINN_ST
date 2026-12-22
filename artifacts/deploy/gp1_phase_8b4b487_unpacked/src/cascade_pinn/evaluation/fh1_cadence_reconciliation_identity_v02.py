"""Canonical reconciliation identity binding for F-H1 cadence v0.2.

The identity is SHA-256 over one exact seven-key canonical JSON-plus-LF
preimage.  Derivation replays the complete bounded v0.2-plan artifact-index
bridge first, then obtains every digest from factory-issued canonical bytes.
No caller-supplied digest, identity, classification, aggregate, or anchor status
is authoritative.

This first implementation supports only absent plan and corpus-cut anchor
reports.  Non-null report inputs fail closed until a policy-specific external-
anchor validator exists.  Loading a canonical preimage proves only its local
encoding and digest syntax; it does not validate the referenced evidence.

The identity does not construct slot outcomes or a reconciliation manifest and
does not establish external retention, prospective timing, source authenticity,
requested-window execution, traffic-event completeness, traffic-signal-control
resilience, physics-informed model performance, or scientific authority.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, Final

from . import fh1_cadence_artifact_index_v01 as artifact_index_v01
from . import fh1_cadence_artifact_index_v02_bridge as artifact_index_bridge_v02
from . import fh1_cadence_plan_v02 as plan_v02
from . import fh1_discovery_poll_corpus_cut_v01 as corpus_cut_v01

CADENCE_RECONCILIATION_ID_V02_SCHEMA_VERSION: Final = "FH1-CADENCE-RECONCILIATION-ID-v0.2"
MAX_CADENCE_RECONCILIATION_ID_PREIMAGE_BYTES: Final = 4 * 1024

_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_PROVENANCE = object()
_PREIMAGE_KEYS: Final = {
    "schema_version",
    "plan_manifest_file_sha256",
    "receipt_corpus_cut_manifest_file_sha256",
    "artifact_index_jsonl_sha256",
    "anchor_validation_policy_sha256",
    "plan_anchor_validation_report_file_sha256",
    "corpus_cut_anchor_validation_report_file_sha256",
}
_REQUIRED_DIGEST_FIELDS: Final = (
    "plan_manifest_file_sha256",
    "receipt_corpus_cut_manifest_file_sha256",
    "artifact_index_jsonl_sha256",
    "anchor_validation_policy_sha256",
)
_OPTIONAL_DIGEST_FIELDS: Final = (
    "plan_anchor_validation_report_file_sha256",
    "corpus_cut_anchor_validation_report_file_sha256",
)


class FH1CadenceReconciliationIdentityV02Error(ValueError):
    """Raised when a v0.2 identity preimage or evidence binding is invalid."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(value: object) -> bytes:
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
        raise FH1CadenceReconciliationIdentityV02Error(
            "reconciliation identity preimage is not finite JSON"
        ) from exc
    if len(raw) > MAX_CADENCE_RECONCILIATION_ID_PREIMAGE_BYTES:
        raise FH1CadenceReconciliationIdentityV02Error(
            "reconciliation identity preimage exceeds its byte cap"
        )
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FH1CadenceReconciliationIdentityV02Error(
                f"duplicate reconciliation identity key {key!r}"
            )
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise FH1CadenceReconciliationIdentityV02Error(
        f"non-finite reconciliation identity constant {value!r} is forbidden"
    )


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    if _SHA256.fullmatch(value) is None:
        raise FH1CadenceReconciliationIdentityV02Error(f"{name} is not a lowercase SHA-256 digest")
    return value


def _optional_digest(value: object, *, name: str) -> str | None:
    if value is None:
        return None
    return _digest(value, name=name)


def _validated_preimage_payload(raw: object) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("reconciliation identity preimage bytes must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_CADENCE_RECONCILIATION_ID_PREIMAGE_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise FH1CadenceReconciliationIdentityV02Error(
            "reconciliation identity preimage must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, FH1CadenceReconciliationIdentityV02Error):
            raise
        raise FH1CadenceReconciliationIdentityV02Error(
            "reconciliation identity preimage is invalid JSON"
        ) from exc
    if type(value) is not dict or set(value) != _PREIMAGE_KEYS:
        raise FH1CadenceReconciliationIdentityV02Error(
            "reconciliation identity preimage has an unexpected schema"
        )
    if value["schema_version"] != CADENCE_RECONCILIATION_ID_V02_SCHEMA_VERSION:
        raise FH1CadenceReconciliationIdentityV02Error(
            "reconciliation identity schema version differs"
        )
    for field in _REQUIRED_DIGEST_FIELDS:
        _digest(value[field], name=field)
    for field in _OPTIONAL_DIGEST_FIELDS:
        _optional_digest(value[field], name=field)
    if _canonical_json_bytes(value) != raw:
        raise FH1CadenceReconciliationIdentityV02Error(
            "reconciliation identity preimage is not canonical JSON"
        )
    return value


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1CadenceReconciliationIdentityV02(_FactoryArtifact):
    """Factory-issued immutable canonical v0.2 identity preimage and digest."""

    __slots__ = ("_canonical_bytes", "_reconciliation_id", "_provenance")

    def canonical_preimage_bytes(self) -> bytes:
        _identity_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def reconciliation_id(self) -> str:
        _identity_payload(self)
        return str(self._reconciliation_id)

    @property
    def bindings(self) -> Mapping[str, str | None]:
        payload = _identity_payload(self)
        return MappingProxyType(dict(payload))


def _identity_payload(identity: object) -> dict[str, Any]:
    if type(identity) is not FH1CadenceReconciliationIdentityV02:
        raise TypeError("identity must have exact type FH1CadenceReconciliationIdentityV02")
    if getattr(identity, "_provenance", None) is not _PROVENANCE:
        raise FH1CadenceReconciliationIdentityV02Error(
            "reconciliation identity was not factory-issued"
        )
    raw = getattr(identity, "_canonical_bytes", None)
    observed_id = getattr(identity, "_reconciliation_id", None)
    if type(raw) is not bytes:
        raise FH1CadenceReconciliationIdentityV02Error(
            "reconciliation identity sealed preimage bytes are absent"
        )
    payload = _validated_preimage_payload(raw)
    expected_id = _sha256(raw)
    if type(observed_id) is not str or observed_id != expected_id:
        raise FH1CadenceReconciliationIdentityV02Error(
            "reconciliation identity digest differs from its complete canonical preimage"
        )
    return payload


def _issue_identity(raw: bytes) -> FH1CadenceReconciliationIdentityV02:
    _validated_preimage_payload(raw)
    identity = object.__new__(FH1CadenceReconciliationIdentityV02)
    object.__setattr__(identity, "_canonical_bytes", bytes(raw))
    object.__setattr__(identity, "_reconciliation_id", _sha256(raw))
    object.__setattr__(identity, "_provenance", _PROVENANCE)
    _identity_payload(identity)
    return identity


def load_fh1_cadence_reconciliation_identity_v02(
    raw: object,
) -> FH1CadenceReconciliationIdentityV02:
    """Load one exact preimage without validating any referenced evidence."""

    if type(raw) is not bytes:
        raise TypeError("reconciliation identity preimage bytes must have exact type bytes")
    return _issue_identity(raw)


def derive_fh1_cadence_reconciliation_identity_v02(
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    artifact_index_jsonl_bytes: object,
    segments: object,
    receipt_artifacts: object,
    *,
    plan_anchor_validation_report: object | None = None,
    corpus_cut_anchor_validation_report: object | None = None,
    in_memory_budget_bytes: int = artifact_index_v01.DEFAULT_IN_MEMORY_BUDGET_BYTES,
) -> FH1CadenceReconciliationIdentityV02:
    """Derive the identity after complete bounded v0.2 artifact-index replay."""

    if type(plan) is not plan_v02.FH1CadencePlanBundleV02:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV02")
    if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact type DiscoveryPollCorpusCutBundleV01")
    if plan_anchor_validation_report is not None:
        raise FH1CadenceReconciliationIdentityV02Error(
            "plan anchor validation reports are unsupported until a registered validator exists"
        )
    if corpus_cut_anchor_validation_report is not None:
        raise FH1CadenceReconciliationIdentityV02Error(
            "corpus-cut anchor validation reports are unsupported until a "
            "registered validator exists"
        )

    try:
        # Capture complete, fully replayed caller-held bundle bytes before the
        # evidence bridge.  Both ``manifest`` properties revalidate their sealed
        # bundle storage, lineage/index extent, canonical bytes, and provenance.
        plan_raw_before = plan.manifest.canonical_json_bytes()
        cut_raw_before = corpus_cut.manifest.canonical_json_bytes()
        artifact_index = artifact_index_bridge_v02.validate_fh1_cadence_artifact_index_v02_bridge(
            artifact_index_jsonl_bytes,
            plan=plan,
            corpus_cut=corpus_cut,
            segments=segments,
            receipt_artifacts=receipt_artifacts,
            in_memory_budget_bytes=in_memory_budget_bytes,
        )
        # Revalidate and snapshot again after the bridge.  A one-time replacement
        # with another internally valid plan/cut must not mix old index replay with
        # new identity bindings, even when both versions emit identical index wire.
        plan_raw_after = plan.manifest.canonical_json_bytes()
        cut_raw_after = corpus_cut.manifest.canonical_json_bytes()
        if plan_raw_after != plan_raw_before or cut_raw_after != cut_raw_before:
            raise FH1CadenceReconciliationIdentityV02Error(
                "plan or corpus-cut evidence changed during identity derivation"
            )
        index_raw = artifact_index.canonical_jsonl_bytes()
    except (
        artifact_index_bridge_v02.FH1CadenceArtifactIndexV02BridgeError,
        artifact_index_v01.FH1CadenceArtifactIndexV01Error,
        plan_v02.FH1CadencePlanV02Error,
        corpus_cut_v01.DiscoveryPollCorpusCutV01Error,
    ) as exc:
        raise FH1CadenceReconciliationIdentityV02Error(
            "v0.2 plan, original cut, and artifact index do not reproduce one evidence binding"
        ) from exc

    plan_payload = json.loads(plan_raw_before)
    preimage = {
        "schema_version": CADENCE_RECONCILIATION_ID_V02_SCHEMA_VERSION,
        "plan_manifest_file_sha256": _sha256(plan_raw_before),
        "receipt_corpus_cut_manifest_file_sha256": _sha256(cut_raw_before),
        "artifact_index_jsonl_sha256": _sha256(index_raw),
        "anchor_validation_policy_sha256": plan_payload["anchor_validation_policy_sha256"],
        "plan_anchor_validation_report_file_sha256": None,
        "corpus_cut_anchor_validation_report_file_sha256": None,
    }
    return _issue_identity(_canonical_json_bytes(preimage))


def validate_fh1_cadence_reconciliation_identity_v02(
    identity_preimage_bytes: object,
    *,
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    artifact_index_jsonl_bytes: object,
    segments: object,
    receipt_artifacts: object,
    plan_anchor_validation_report: object | None = None,
    corpus_cut_anchor_validation_report: object | None = None,
    in_memory_budget_bytes: int = artifact_index_v01.DEFAULT_IN_MEMORY_BUDGET_BYTES,
) -> FH1CadenceReconciliationIdentityV02:
    """Recompute all evidence bindings and require byte-identical identity bytes."""

    supplied = load_fh1_cadence_reconciliation_identity_v02(identity_preimage_bytes)
    derived = derive_fh1_cadence_reconciliation_identity_v02(
        plan,
        corpus_cut,
        artifact_index_jsonl_bytes,
        segments,
        receipt_artifacts,
        plan_anchor_validation_report=plan_anchor_validation_report,
        corpus_cut_anchor_validation_report=corpus_cut_anchor_validation_report,
        in_memory_budget_bytes=in_memory_budget_bytes,
    )
    if supplied.canonical_preimage_bytes() != derived.canonical_preimage_bytes():
        raise FH1CadenceReconciliationIdentityV02Error(
            "supplied reconciliation identity differs from complete mechanical derivation"
        )
    return derived


__all__ = [
    "CADENCE_RECONCILIATION_ID_V02_SCHEMA_VERSION",
    "MAX_CADENCE_RECONCILIATION_ID_PREIMAGE_BYTES",
    "FH1CadenceReconciliationIdentityV02",
    "FH1CadenceReconciliationIdentityV02Error",
    "derive_fh1_cadence_reconciliation_identity_v02",
    "load_fh1_cadence_reconciliation_identity_v02",
    "validate_fh1_cadence_reconciliation_identity_v02",
]
