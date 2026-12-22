"""Offline dual-role request planning for the F-H1 cadence v0.2 profile.

This module seals reproducible identities for caller-designated validator source
and runtime bytes, one provider-unconfigured policy, and two unvalidated request
envelopes. It performs no DER construction, external transport, CMS/PKI
validation, report issuance, or research execution. A later request encoder
must use message_imprint_sha256 (the digest of the complete canonical envelope),
never the bare subject digest.

The profile here deliberately has no timestamp-provider configuration. It does
not implement the dedicated-R45 production profile described by the internal
threat model. Adding provider authority requires a new schema and a new
prospective plan; it cannot mutate these artifacts.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from . import fh1_cadence_plan_v02 as cadence_v02
from . import fh1_discovery_poll_corpus_cut_v01 as corpus_cut_v01

RFC3161_VALIDATOR_PROFILE_V02_SCHEMA_VERSION: Final = "FH1-RFC3161-VALIDATOR-PROFILE-v0.2"
RFC3161_ANCHOR_VALIDATION_POLICY_V02_SCHEMA_VERSION: Final = (
    "FH1-RFC3161-ANCHOR-VALIDATION-POLICY-v0.2"
)
RFC3161_ANCHOR_REQUEST_ENVELOPE_V02_SCHEMA_VERSION: Final = (
    "FH1-RFC3161-ANCHOR-REQUEST-ENVELOPE-v0.2"
)
RFC3161_ANCHOR_REQUEST_ROLES: Final = (
    "PLAN_MANIFEST",
    "CORPUS_CUT_MANIFEST",
)
PLAN_MANIFEST_REQUEST_DOMAIN_SEPARATOR_V02: Final = "FH1-RFC3161-ANCHOR-REQUEST-v0.2:PLAN_MANIFEST"
CORPUS_CUT_MANIFEST_REQUEST_DOMAIN_SEPARATOR_V02: Final = (
    "FH1-RFC3161-ANCHOR-REQUEST-v0.2:CORPUS_CUT_MANIFEST"
)
MAX_VALIDATOR_CLOSURE_BYTES: Final = 16 * 1024 * 1024
MAX_CANONICAL_ARTIFACT_BYTES: Final = 512 * 1024

_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_UTC_TIMESTAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z\Z",
    re.ASCII,
)
_SOURCE_CLOSURE_PROVENANCE = object()
_RUNTIME_CLOSURE_PROVENANCE = object()
_PROFILE_PROVENANCE = object()
_POLICY_PROVENANCE = object()
_PLAN_ENVELOPE_PROVENANCE = object()
_CUT_ENVELOPE_PROVENANCE = object()
_BUNDLE_PROVENANCE = object()

_DENIAL_FIELDS: Final = (
    "provider_configured",
    "network_submission_allowed",
    "network_activity",
    "validation_performed",
    "report_issuance_allowed",
    "report_issued",
    "authorization_issued",
    "research_execution_allowed",
    "production_qualified",
)
_PROFILE_KEYS: Final = {
    "schema_version",
    "source_closure_file_sha256",
    "runtime_closure_file_sha256",
    *_DENIAL_FIELDS,
    "validator_profile_body_sha256",
}
_POLICY_KEYS: Final = {
    "schema_version",
    "validator_profile_file_sha256",
    *_DENIAL_FIELDS,
    "anchor_validation_policy_body_sha256",
}
_ENVELOPE_KEYS: Final = {
    "schema_version",
    "role",
    "request_domain_separator",
    "subject_sha256",
    "anchor_validation_policy_file_sha256",
    "parent_plan_manifest_file_sha256",
    "corpus_cut_at",
    "required_plan_anchor_at_or_before",
    "required_corpus_cut_at_or_after",
    *_DENIAL_FIELDS,
    "validation_result",
    "request_envelope_body_sha256",
}
_PLAN_CUT_IDENTITY_FIELDS: Final = (
    "ledger_id",
    "source_id",
    "city_id",
    "source_registration_sha256",
    "query_sha256",
    "poll_interval_sha256",
)
_PLAN_CUT_SCHEMA_FIELDS: Final = (
    "receipt_schema_version",
    "segment_manifest_schema_version",
    "corpus_cut_manifest_schema_version",
    "segment_manifest_index_schema_version",
    "transport_manifest_schema_version",
)

_PlanSnapshot = tuple[bytes, bytes, bytes, bytes]
_CutSnapshot = tuple[bytes, bytes]


class FH1ExternalAnchorRFC3161PlanV02Error(ValueError):
    """Raised when the offline v0.2 identity contract cannot be replayed."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical(value: object, *, name: str, maximum: int) -> bytes:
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
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} is not finite JSON") from exc
    if not raw or len(raw) > maximum:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} exceeds its byte cap")
    return raw


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FH1ExternalAnchorRFC3161PlanV02Error(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise FH1ExternalAnchorRFC3161PlanV02Error(f"non-finite JSON constant {value!r}")


def _strict_json(
    raw: object,
    *,
    name: str,
    maximum: int,
) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            f"{name} sealed bytes must have exact type bytes"
        )
    if (
        not raw
        or len(raw) > maximum
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            f"{name} must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except FH1ExternalAnchorRFC3161PlanV02Error:
        raise
    except (ValueError, OverflowError, RecursionError) as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} is invalid JSON") from exc
    if type(value) is not dict:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} is not a JSON object")
    if _canonical(value, name=name, maximum=maximum) != raw:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} is not canonical")
    return value


def _strict_jsonl(
    raw: object,
    *,
    name: str,
    maximum: int,
    record_maximum: int,
) -> tuple[dict[str, Any], ...]:
    if type(raw) is not bytes:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            f"{name} sealed bytes must have exact type bytes"
        )
    if not raw or len(raw) > maximum or b"\r" in raw or not raw.endswith(b"\n"):
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} must be bounded LF-terminated JSONL")
    lines = raw.splitlines(keepends=True)
    if not lines:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} is empty")
    records: list[dict[str, Any]] = []
    for position, line in enumerate(lines):
        records.append(
            _strict_json(
                line,
                name=f"{name} record {position}",
                maximum=record_maximum,
            )
        )
    return tuple(records)


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} is not a lowercase SHA-256")
    return value


def _timestamp(value: object, *, name: str) -> datetime:
    if type(value) is not str or _UTC_TIMESTAMP.fullmatch(value) is None:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} is not canonical UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} is invalid UTC") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != UTC.utcoffset(parsed):
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} is not UTC")
    return parsed


def _timestamp_text(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _checked_snapshot_bytes(value: object, *, name: str) -> bytes:
    if type(value) is not bytes:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} snapshot must have exact type bytes")
    return bytes(value)


def _denial_body() -> dict[str, object]:
    return {field: False for field in _DENIAL_FIELDS}


def _all_denied(payload: dict[str, Any], *, name: str) -> None:
    for field in _DENIAL_FIELDS:
        if payload.get(field) is not False:
            raise FH1ExternalAnchorRFC3161PlanV02Error(
                f"{name} grants forbidden authority through {field}"
            )


def _self_hashed(
    raw: object,
    *,
    keys: set[str],
    schema: str,
    body_key: str,
    name: str,
) -> dict[str, Any]:
    payload = _strict_json(
        raw,
        name=name,
        maximum=MAX_CANONICAL_ARTIFACT_BYTES,
    )
    if set(payload) != keys:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} has an unexpected key set")
    if payload["schema_version"] != schema:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} schema differs")
    observed = _digest(payload[body_key], name=f"{name} body digest")
    body = dict(payload)
    del body[body_key]
    expected = _sha256(
        _canonical(
            body,
            name=f"{name} body",
            maximum=MAX_CANONICAL_ARTIFACT_BYTES,
        )
    )
    if observed != expected:
        raise FH1ExternalAnchorRFC3161PlanV02Error(f"{name} body self-hash differs")
    return payload


def _seal(
    body: dict[str, object],
    *,
    body_key: str,
    name: str,
) -> bytes:
    result = dict(body)
    result[body_key] = _sha256(
        _canonical(
            body,
            name=f"{name} body",
            maximum=MAX_CANONICAL_ARTIFACT_BYTES,
        )
    )
    return _canonical(
        result,
        name=name,
        maximum=MAX_CANONICAL_ARTIFACT_BYTES,
    )


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class _CheckedFalse:
    __slots__ = ("_checker",)

    def __init__(self, checker: Any) -> None:
        self._checker = checker

    def __get__(self, instance: object, _owner: object) -> bool | _CheckedFalse:
        if instance is None:
            return self
        self._checker(instance)
        return False


class _SourceClosure(_FactoryArtifact):
    __slots__ = ("_raw", "_provenance")


class _RuntimeClosure(_FactoryArtifact):
    __slots__ = ("_raw", "_provenance")


def _closure_bytes(value: object, *, source: bool) -> bytes:
    expected_type = _SourceClosure if source else _RuntimeClosure
    expected_provenance = _SOURCE_CLOSURE_PROVENANCE if source else _RUNTIME_CLOSURE_PROVENANCE
    if type(value) is not expected_type:
        raise TypeError("closure must be an exact private factory-issued object")
    if getattr(value, "_provenance", None) is not expected_provenance:
        raise FH1ExternalAnchorRFC3161PlanV02Error("closure role provenance differs")
    raw = getattr(value, "_raw", None)
    if type(raw) is not bytes or not raw or len(raw) > MAX_VALIDATOR_CLOSURE_BYTES:
        raise FH1ExternalAnchorRFC3161PlanV02Error("closure bytes are invalid")
    return bytes(raw)


def _build_closure(raw: object, *, source: bool) -> object:
    if type(raw) is not bytes:
        raise TypeError("closure file bytes must have exact type bytes")
    if not raw or len(raw) > MAX_VALIDATOR_CLOSURE_BYTES:
        raise FH1ExternalAnchorRFC3161PlanV02Error("closure bytes are empty or oversized")
    closure_type = _SourceClosure if source else _RuntimeClosure
    result = object.__new__(closure_type)
    object.__setattr__(result, "_raw", bytes(raw))
    object.__setattr__(
        result,
        "_provenance",
        _SOURCE_CLOSURE_PROVENANCE if source else _RUNTIME_CLOSURE_PROVENANCE,
    )
    return result


def build_validator_source_closure_v02(exact_file_bytes: object) -> object:
    """Label one exact opaque byte string as caller-designated source."""

    return _build_closure(exact_file_bytes, source=True)


def build_validator_runtime_closure_v02(exact_file_bytes: object) -> object:
    """Label one exact opaque byte string as caller-designated runtime."""

    return _build_closure(exact_file_bytes, source=False)


class ValidatorProfileV02(_FactoryArtifact):
    """Factory-issued identity for provider-unconfigured validator bytes."""

    __slots__ = (
        "_raw",
        "_source",
        "_runtime",
        "_source_raw",
        "_runtime_raw",
        "_provenance",
    )

    def canonical_json_bytes(self) -> bytes:
        _profile_parts(self)
        return bytes(self._raw)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def validator_profile_body_sha256(self) -> str:
        return str(_profile_parts(self)[0]["validator_profile_body_sha256"])

    provider_configured = _CheckedFalse(lambda value: _profile_parts(value))
    network_submission_allowed = _CheckedFalse(lambda value: _profile_parts(value))
    network_activity = _CheckedFalse(lambda value: _profile_parts(value))
    validation_performed = _CheckedFalse(lambda value: _profile_parts(value))
    report_issuance_allowed = _CheckedFalse(lambda value: _profile_parts(value))
    report_issued = _CheckedFalse(lambda value: _profile_parts(value))
    authorization_issued = _CheckedFalse(lambda value: _profile_parts(value))
    research_execution_allowed = _CheckedFalse(lambda value: _profile_parts(value))
    production_qualified = _CheckedFalse(lambda value: _profile_parts(value))


def _profile_parts(value: object) -> tuple[dict[str, Any], bytes, bytes]:
    if type(value) is not ValidatorProfileV02:
        raise TypeError("profile must have exact type ValidatorProfileV02")
    if getattr(value, "_provenance", None) is not _PROFILE_PROVENANCE:
        raise FH1ExternalAnchorRFC3161PlanV02Error("profile was not factory-issued")
    payload = _self_hashed(
        getattr(value, "_raw", None),
        keys=_PROFILE_KEYS,
        schema=RFC3161_VALIDATOR_PROFILE_V02_SCHEMA_VERSION,
        body_key="validator_profile_body_sha256",
        name="validator profile",
    )
    _all_denied(payload, name="validator profile")
    source_raw = _closure_bytes(getattr(value, "_source", None), source=True)
    runtime_raw = _closure_bytes(getattr(value, "_runtime", None), source=False)
    sealed_source_raw = _checked_snapshot_bytes(
        getattr(value, "_source_raw", None),
        name="source closure",
    )
    sealed_runtime_raw = _checked_snapshot_bytes(
        getattr(value, "_runtime_raw", None),
        name="runtime closure",
    )
    if source_raw != sealed_source_raw or runtime_raw != sealed_runtime_raw:
        raise FH1ExternalAnchorRFC3161PlanV02Error("profile closure bytes changed")
    if payload["source_closure_file_sha256"] != _sha256(source_raw):
        raise FH1ExternalAnchorRFC3161PlanV02Error("source closure digest differs")
    if payload["runtime_closure_file_sha256"] != _sha256(runtime_raw):
        raise FH1ExternalAnchorRFC3161PlanV02Error("runtime closure digest differs")
    return payload, source_raw, runtime_raw


def build_validator_profile_v02(
    *,
    source_closure: object,
    runtime_closure: object,
) -> ValidatorProfileV02:
    source_raw = _closure_bytes(source_closure, source=True)
    runtime_raw = _closure_bytes(runtime_closure, source=False)
    body: dict[str, object] = {
        "schema_version": RFC3161_VALIDATOR_PROFILE_V02_SCHEMA_VERSION,
        "source_closure_file_sha256": _sha256(source_raw),
        "runtime_closure_file_sha256": _sha256(runtime_raw),
        **_denial_body(),
    }
    result = object.__new__(ValidatorProfileV02)
    object.__setattr__(
        result,
        "_raw",
        _seal(
            body,
            body_key="validator_profile_body_sha256",
            name="validator profile",
        ),
    )
    object.__setattr__(result, "_source", source_closure)
    object.__setattr__(result, "_runtime", runtime_closure)
    object.__setattr__(result, "_source_raw", bytes(source_raw))
    object.__setattr__(result, "_runtime_raw", bytes(runtime_raw))
    object.__setattr__(result, "_provenance", _PROFILE_PROVENANCE)
    _profile_parts(result)
    return result


class AnchorValidationPolicyV02(_FactoryArtifact):
    """Factory-issued non-authorizing policy bound to a complete profile file."""

    __slots__ = ("_raw", "_profile", "_profile_raw", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _policy_parts(self)
        return bytes(self._raw)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def validator_profile_file_sha256(self) -> str:
        return str(_policy_parts(self)[0]["validator_profile_file_sha256"])

    provider_configured = _CheckedFalse(lambda value: _policy_parts(value))
    network_submission_allowed = _CheckedFalse(lambda value: _policy_parts(value))
    network_activity = _CheckedFalse(lambda value: _policy_parts(value))
    validation_performed = _CheckedFalse(lambda value: _policy_parts(value))
    report_issuance_allowed = _CheckedFalse(lambda value: _policy_parts(value))
    report_issued = _CheckedFalse(lambda value: _policy_parts(value))
    authorization_issued = _CheckedFalse(lambda value: _policy_parts(value))
    research_execution_allowed = _CheckedFalse(lambda value: _policy_parts(value))
    production_qualified = _CheckedFalse(lambda value: _policy_parts(value))


def _policy_parts(
    value: object,
) -> tuple[dict[str, Any], ValidatorProfileV02]:
    if type(value) is not AnchorValidationPolicyV02:
        raise TypeError("policy must have exact type AnchorValidationPolicyV02")
    if getattr(value, "_provenance", None) is not _POLICY_PROVENANCE:
        raise FH1ExternalAnchorRFC3161PlanV02Error("policy was not factory-issued")
    payload = _self_hashed(
        getattr(value, "_raw", None),
        keys=_POLICY_KEYS,
        schema=RFC3161_ANCHOR_VALIDATION_POLICY_V02_SCHEMA_VERSION,
        body_key="anchor_validation_policy_body_sha256",
        name="anchor validation policy",
    )
    _all_denied(payload, name="anchor validation policy")
    profile = getattr(value, "_profile", None)
    if type(profile) is not ValidatorProfileV02:
        raise FH1ExternalAnchorRFC3161PlanV02Error("sealed policy profile is invalid")
    current_profile_raw = profile.canonical_json_bytes()
    sealed_profile_raw = _checked_snapshot_bytes(
        getattr(value, "_profile_raw", None),
        name="policy profile",
    )
    if current_profile_raw != sealed_profile_raw:
        raise FH1ExternalAnchorRFC3161PlanV02Error("profile bytes changed after policy sealing")
    if payload["validator_profile_file_sha256"] != _sha256(current_profile_raw):
        raise FH1ExternalAnchorRFC3161PlanV02Error("policy profile-file binding differs")
    return payload, profile


def build_anchor_validation_policy_v02(
    profile: ValidatorProfileV02,
) -> AnchorValidationPolicyV02:
    if type(profile) is not ValidatorProfileV02:
        raise TypeError("profile must have exact type ValidatorProfileV02")
    profile_raw = profile.canonical_json_bytes()
    body: dict[str, object] = {
        "schema_version": (RFC3161_ANCHOR_VALIDATION_POLICY_V02_SCHEMA_VERSION),
        "validator_profile_file_sha256": _sha256(profile_raw),
        **_denial_body(),
    }
    result = object.__new__(AnchorValidationPolicyV02)
    object.__setattr__(
        result,
        "_raw",
        _seal(
            body,
            body_key="anchor_validation_policy_body_sha256",
            name="anchor validation policy",
        ),
    )
    object.__setattr__(result, "_profile", profile)
    object.__setattr__(result, "_profile_raw", bytes(profile_raw))
    object.__setattr__(result, "_provenance", _POLICY_PROVENANCE)
    _policy_parts(result)
    return result


def _checked_plan_snapshot(value: object) -> _PlanSnapshot:
    if type(value) is not tuple or len(value) != 4:
        raise FH1ExternalAnchorRFC3161PlanV02Error("plan snapshot is absent")
    parts = tuple(
        _checked_snapshot_bytes(part, name=f"plan snapshot part {position}")
        for position, part in enumerate(value)
    )
    return parts[0], parts[1], parts[2], parts[3]


def _checked_cut_snapshot(value: object) -> _CutSnapshot:
    if type(value) is not tuple or len(value) != 2:
        raise FH1ExternalAnchorRFC3161PlanV02Error("corpus-cut snapshot is absent")
    parts = tuple(
        _checked_snapshot_bytes(part, name=f"cut snapshot part {position}")
        for position, part in enumerate(value)
    )
    return parts[0], parts[1]


def _plan_snapshot_payloads(
    snapshot: object,
) -> tuple[dict[str, Any], tuple[dict[str, Any], ...], str]:
    plan_raw, slots_raw, policy_raw, bound_policy_raw = _checked_plan_snapshot(snapshot)
    plan_payload = _strict_json(
        plan_raw,
        name="v0.2 cadence-plan manifest",
        maximum=cadence_v02.MAX_CADENCE_PLAN_MANIFEST_BYTES,
    )
    slot_records = _strict_jsonl(
        slots_raw,
        name="v0.2 planned slots",
        maximum=cadence_v02.MAX_CADENCE_PLANNED_SLOTS_JSONL_BYTES,
        record_maximum=cadence_v02.MAX_CADENCE_PLANNED_SLOT_BYTES,
    )
    try:
        declared_slot_bytes = plan_payload["slots_jsonl_byte_count"]
        declared_slot_digest = plan_payload["slots_jsonl_sha256"]
        declared_slot_count = plan_payload["slot_count"]
        declared_policy_digest = plan_payload["anchor_validation_policy_sha256"]
        final_deadline = slot_records[-1]["completion_deadline_at"]
    except (KeyError, IndexError) as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error("plan snapshot lacks required fields") from exc
    if (
        type(declared_slot_bytes) is not int
        or type(declared_slot_count) is not int
        or declared_slot_bytes != len(slots_raw)
        or declared_slot_count != len(slot_records)
    ):
        raise FH1ExternalAnchorRFC3161PlanV02Error("plan slot size or count binding differs")
    if _digest(
        declared_slot_digest,
        name="plan slots digest",
    ) != _sha256(slots_raw):
        raise FH1ExternalAnchorRFC3161PlanV02Error("plan slots complete-file digest differs")
    if policy_raw != bound_policy_raw:
        raise FH1ExternalAnchorRFC3161PlanV02Error("plan does not bind exact policy bytes")
    if _digest(
        declared_policy_digest,
        name="plan policy digest",
    ) != _sha256(policy_raw):
        raise FH1ExternalAnchorRFC3161PlanV02Error("plan policy complete-file digest differs")
    _timestamp(final_deadline, name="final completion deadline")
    if type(final_deadline) is not str:
        raise FH1ExternalAnchorRFC3161PlanV02Error("final completion deadline has invalid type")
    return plan_payload, slot_records, final_deadline


def _cut_snapshot_payload(snapshot: object) -> dict[str, Any]:
    cut_raw, index_raw = _checked_cut_snapshot(snapshot)
    payload = _strict_json(
        cut_raw,
        name="corpus-cut manifest",
        maximum=corpus_cut_v01.MAX_CORPUS_CUT_MANIFEST_BYTES,
    )
    try:
        declared_index_bytes = payload["segment_manifest_index_jsonl_byte_count"]
        declared_index_digest = payload["segment_manifest_index_jsonl_sha256"]
    except KeyError as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "corpus-cut snapshot lacks its index binding"
        ) from exc
    if type(declared_index_bytes) is not int or declared_index_bytes != len(index_raw):
        raise FH1ExternalAnchorRFC3161PlanV02Error("corpus-cut index byte-count binding differs")
    if _digest(
        declared_index_digest,
        name="corpus-cut index digest",
    ) != _sha256(index_raw):
        raise FH1ExternalAnchorRFC3161PlanV02Error("corpus-cut index complete-file digest differs")
    return payload


def _capture_plan(
    plan: cadence_v02.FH1CadencePlanBundleV02,
    policy: AnchorValidationPolicyV02,
) -> _PlanSnapshot:
    if type(plan) is not cadence_v02.FH1CadencePlanBundleV02:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV02")
    if type(policy) is not AnchorValidationPolicyV02:
        raise TypeError("policy must have exact type AnchorValidationPolicyV02")
    try:
        plan_raw = plan.manifest.canonical_json_bytes()
        slots_raw = plan.planned_slots_jsonl_bytes
        semantic = plan.semantic_artifact_file_bytes
        bound_policy_raw = semantic["anchor_validation_policy_sha256"]
        policy_raw = policy.canonical_json_bytes()
    except MemoryError:
        raise
    except Exception as exc:
        if isinstance(exc, FH1ExternalAnchorRFC3161PlanV02Error):
            raise
        raise FH1ExternalAnchorRFC3161PlanV02Error("plan or policy source snapshot failed") from exc
    for name, raw in (
        ("plan manifest", plan_raw),
        ("planned slots", slots_raw),
        ("policy", policy_raw),
        ("plan-bound policy", bound_policy_raw),
    ):
        if type(raw) is not bytes:
            raise FH1ExternalAnchorRFC3161PlanV02Error(
                f"{name} snapshot must have exact type bytes"
            )
    snapshot: _PlanSnapshot = (
        bytes(plan_raw),
        bytes(slots_raw),
        bytes(policy_raw),
        bytes(bound_policy_raw),
    )
    _plan_snapshot_payloads(snapshot)
    return snapshot


def _capture_cut(
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
) -> _CutSnapshot:
    if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact type DiscoveryPollCorpusCutBundleV01")
    try:
        cut_raw = corpus_cut.manifest.canonical_json_bytes()
        index_raw = corpus_cut.segment_manifest_index_jsonl_bytes
    except MemoryError:
        raise
    except Exception as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error("corpus-cut source snapshot failed") from exc
    if type(cut_raw) is not bytes or type(index_raw) is not bytes:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "corpus-cut snapshot members must have exact type bytes"
        )
    snapshot: _CutSnapshot = (bytes(cut_raw), bytes(index_raw))
    _cut_snapshot_payload(snapshot)
    return snapshot


def _plan_boundary(snapshot: object) -> str:
    plan_payload, _, _ = _plan_snapshot_payloads(snapshot)
    try:
        start_text = plan_payload["plan_start_at"]
        early = plan_payload["early_start_tolerance_microseconds"]
    except KeyError as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "plan snapshot lacks its anchor boundary fields"
        ) from exc
    start = _timestamp(start_text, name="plan start time")
    if type(early) is not int or early < 0:
        raise FH1ExternalAnchorRFC3161PlanV02Error("plan early-start tolerance is invalid")
    try:
        boundary = start - timedelta(microseconds=early)
    except (OverflowError, TypeError) as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "plan anchor boundary cannot be represented"
        ) from exc
    return _timestamp_text(boundary)


def _validate_plan_cut_snapshots(
    plan_snapshot: object,
    cut_snapshot: object,
) -> tuple[str, str]:
    plan_raw, _, _, _ = _checked_plan_snapshot(plan_snapshot)
    plan_payload, _, final_deadline = _plan_snapshot_payloads(plan_snapshot)
    cut_payload = _cut_snapshot_payload(cut_snapshot)
    try:
        if cut_payload["plan_id"] != plan_payload["plan_id"]:
            raise FH1ExternalAnchorRFC3161PlanV02Error("plan/cut bridge failed: plan ID differs")
        if cut_payload["plan_manifest_file_sha256"] != _sha256(plan_raw):
            raise FH1ExternalAnchorRFC3161PlanV02Error(
                "plan/cut bridge failed: original plan file digest differs"
            )
        for field in _PLAN_CUT_IDENTITY_FIELDS:
            if cut_payload[field] != plan_payload[field]:
                raise FH1ExternalAnchorRFC3161PlanV02Error(
                    f"plan/cut bridge failed: {field} differs"
                )
        for field in _PLAN_CUT_SCHEMA_FIELDS:
            observed = (
                cut_payload["schema_version"]
                if field == "corpus_cut_manifest_schema_version"
                else cut_payload[field]
            )
            if observed != plan_payload[field]:
                raise FH1ExternalAnchorRFC3161PlanV02Error(
                    f"plan/cut bridge failed: {field} differs"
                )
        cut_at_text = cut_payload["corpus_cut_at"]
    except KeyError as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "plan/cut bridge failed: required field is absent"
        ) from exc
    cut_at = _timestamp(cut_at_text, name="corpus cut time")
    deadline = _timestamp(final_deadline, name="final completion deadline")
    if cut_at < deadline:
        raise FH1ExternalAnchorRFC3161PlanV02Error("corpus cut precedes final deadline")
    if type(cut_at_text) is not str:
        raise FH1ExternalAnchorRFC3161PlanV02Error("corpus cut time has invalid type")
    return cut_at_text, final_deadline


def _require_sources_unchanged(
    plan: cadence_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01 | None,
    policy: AnchorValidationPolicyV02,
    *,
    plan_snapshot: object,
    cut_snapshot: object | None,
) -> None:
    expected_plan = _checked_plan_snapshot(plan_snapshot)
    try:
        observed_plan = _capture_plan(plan, policy)
    except MemoryError:
        raise
    except Exception as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "plan or policy source snapshot changed"
        ) from exc
    if observed_plan != expected_plan:
        raise FH1ExternalAnchorRFC3161PlanV02Error("plan or policy source snapshot changed")
    if corpus_cut is None:
        if cut_snapshot is not None:
            raise FH1ExternalAnchorRFC3161PlanV02Error(
                "plan role unexpectedly retained a cut snapshot"
            )
        return
    if cut_snapshot is None:
        raise FH1ExternalAnchorRFC3161PlanV02Error("cut role lacks its source snapshot")
    try:
        observed_cut = _capture_cut(corpus_cut)
    except MemoryError:
        raise
    except Exception as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error("corpus-cut source snapshot changed") from exc
    if observed_cut != _checked_cut_snapshot(cut_snapshot):
        raise FH1ExternalAnchorRFC3161PlanV02Error("corpus-cut source snapshot changed")


def _crosscheck_live_plan_cut(
    plan: cadence_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    policy: AnchorValidationPolicyV02,
    *,
    plan_snapshot: object,
    cut_snapshot: object,
) -> None:
    expected_plan = _checked_plan_snapshot(plan_snapshot)
    expected_cut = _checked_cut_snapshot(cut_snapshot)
    _validate_plan_cut_snapshots(expected_plan, expected_cut)
    try:
        bridged = cadence_v02.validate_fh1_cadence_plan_corpus_cut_bridge_v02(
            plan,
            corpus_cut,
        )
    except MemoryError:
        raise
    except Exception as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "plan/cut bridge failed because a source snapshot changed"
        ) from exc
    if bridged is not corpus_cut:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "plan/cut bridge returned a different source object"
        )
    _require_sources_unchanged(
        plan,
        corpus_cut,
        policy,
        plan_snapshot=expected_plan,
        cut_snapshot=expected_cut,
    )
    try:
        reaches = cadence_v02.fh1_cadence_corpus_cut_reaches_final_deadline_v02(
            plan,
            corpus_cut,
        )
    except MemoryError:
        raise
    except Exception as exc:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "deadline predicate failed because a source snapshot changed"
        ) from exc
    if reaches is not True:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "deadline predicate must return exact boolean true"
        )
    _require_sources_unchanged(
        plan,
        corpus_cut,
        policy,
        plan_snapshot=expected_plan,
        cut_snapshot=expected_cut,
    )


def _base_envelope_body(
    *,
    role: str,
    domain: str,
    subject_raw: bytes,
    policy_raw: bytes,
) -> dict[str, object]:
    return {
        "schema_version": (RFC3161_ANCHOR_REQUEST_ENVELOPE_V02_SCHEMA_VERSION),
        "role": role,
        "request_domain_separator": domain,
        "subject_sha256": _sha256(subject_raw),
        "anchor_validation_policy_file_sha256": _sha256(policy_raw),
        **_denial_body(),
        "validation_result": "UNVALIDATED",
    }


def _expected_plan_envelope_raw(plan_snapshot: object) -> bytes:
    plan_raw, _, policy_raw, _ = _checked_plan_snapshot(plan_snapshot)
    body = _base_envelope_body(
        role="PLAN_MANIFEST",
        domain=PLAN_MANIFEST_REQUEST_DOMAIN_SEPARATOR_V02,
        subject_raw=plan_raw,
        policy_raw=policy_raw,
    )
    body.update(
        parent_plan_manifest_file_sha256=None,
        corpus_cut_at=None,
        required_plan_anchor_at_or_before=_plan_boundary(plan_snapshot),
        required_corpus_cut_at_or_after=None,
    )
    return _seal(
        body,
        body_key="request_envelope_body_sha256",
        name="unvalidated plan request envelope",
    )


def _expected_cut_envelope_raw(
    plan_snapshot: object,
    cut_snapshot: object,
) -> bytes:
    plan_raw, _, policy_raw, _ = _checked_plan_snapshot(plan_snapshot)
    cut_raw, _ = _checked_cut_snapshot(cut_snapshot)
    cut_at, final_deadline = _validate_plan_cut_snapshots(
        plan_snapshot,
        cut_snapshot,
    )
    body = _base_envelope_body(
        role="CORPUS_CUT_MANIFEST",
        domain=CORPUS_CUT_MANIFEST_REQUEST_DOMAIN_SEPARATOR_V02,
        subject_raw=cut_raw,
        policy_raw=policy_raw,
    )
    body.update(
        parent_plan_manifest_file_sha256=_sha256(plan_raw),
        corpus_cut_at=cut_at,
        required_plan_anchor_at_or_before=None,
        required_corpus_cut_at_or_after=final_deadline,
    )
    return _seal(
        body,
        body_key="request_envelope_body_sha256",
        name="unvalidated corpus-cut request envelope",
    )


class UnvalidatedRequestEnvelopeV02(_FactoryArtifact):
    """Factory-issued full request transcript without validation authority."""

    __slots__ = (
        "_raw",
        "_plan",
        "_corpus_cut",
        "_policy",
        "_plan_snapshot",
        "_cut_snapshot",
        "_provenance",
    )

    def canonical_json_bytes(self) -> bytes:
        _, raw = _envelope_parts(self)
        return bytes(raw)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def message_imprint_sha256(self) -> str:
        """Digest the complete domain-separated canonical envelope file."""

        return _sha256(self.canonical_json_bytes())

    @property
    def role(self) -> str:
        return str(_envelope_parts(self)[0]["role"])

    @property
    def subject_sha256(self) -> str:
        return str(_envelope_parts(self)[0]["subject_sha256"])

    @property
    def validation_result(self) -> str:
        return str(_envelope_parts(self)[0]["validation_result"])

    provider_configured = _CheckedFalse(lambda value: _envelope_parts(value))
    network_submission_allowed = _CheckedFalse(lambda value: _envelope_parts(value))
    network_activity = _CheckedFalse(lambda value: _envelope_parts(value))
    validation_performed = _CheckedFalse(lambda value: _envelope_parts(value))
    report_issuance_allowed = _CheckedFalse(lambda value: _envelope_parts(value))
    report_issued = _CheckedFalse(lambda value: _envelope_parts(value))
    authorization_issued = _CheckedFalse(lambda value: _envelope_parts(value))
    research_execution_allowed = _CheckedFalse(lambda value: _envelope_parts(value))
    production_qualified = _CheckedFalse(lambda value: _envelope_parts(value))


def _validated_envelope_payload(
    raw: object,
    *,
    plan_role: bool,
) -> dict[str, Any]:
    name = (
        "unvalidated plan request envelope"
        if plan_role
        else "unvalidated corpus-cut request envelope"
    )
    payload = _self_hashed(
        raw,
        keys=_ENVELOPE_KEYS,
        schema=RFC3161_ANCHOR_REQUEST_ENVELOPE_V02_SCHEMA_VERSION,
        body_key="request_envelope_body_sha256",
        name=name,
    )
    _all_denied(payload, name=name)
    _digest(payload["subject_sha256"], name="request subject digest")
    _digest(
        payload["anchor_validation_policy_file_sha256"],
        name="request policy digest",
    )
    if payload["validation_result"] != "UNVALIDATED":
        raise FH1ExternalAnchorRFC3161PlanV02Error("request envelope must remain UNVALIDATED")
    if plan_role:
        if payload["role"] != "PLAN_MANIFEST":
            raise FH1ExternalAnchorRFC3161PlanV02Error("plan envelope role differs")
        if payload["request_domain_separator"] != PLAN_MANIFEST_REQUEST_DOMAIN_SEPARATOR_V02:
            raise FH1ExternalAnchorRFC3161PlanV02Error("plan request domain separator differs")
        _timestamp(
            payload["required_plan_anchor_at_or_before"],
            name="plan anchor boundary",
        )
        if (
            payload["parent_plan_manifest_file_sha256"] is not None
            or payload["corpus_cut_at"] is not None
            or payload["required_corpus_cut_at_or_after"] is not None
        ):
            raise FH1ExternalAnchorRFC3161PlanV02Error("plan envelope has cut-only fields")
    else:
        if payload["role"] != "CORPUS_CUT_MANIFEST":
            raise FH1ExternalAnchorRFC3161PlanV02Error("corpus-cut envelope role differs")
        if payload["request_domain_separator"] != CORPUS_CUT_MANIFEST_REQUEST_DOMAIN_SEPARATOR_V02:
            raise FH1ExternalAnchorRFC3161PlanV02Error(
                "corpus-cut request domain separator differs"
            )
        _digest(
            payload["parent_plan_manifest_file_sha256"],
            name="parent plan file digest",
        )
        cut_at = _timestamp(
            payload["corpus_cut_at"],
            name="corpus cut time",
        )
        deadline = _timestamp(
            payload["required_corpus_cut_at_or_after"],
            name="final completion deadline",
        )
        if cut_at < deadline:
            raise FH1ExternalAnchorRFC3161PlanV02Error("corpus cut precedes final deadline")
        if payload["required_plan_anchor_at_or_before"] is not None:
            raise FH1ExternalAnchorRFC3161PlanV02Error("corpus-cut envelope has plan-only fields")
    return payload


def _envelope_parts(
    value: object,
) -> tuple[dict[str, Any], bytes]:
    if type(value) is not UnvalidatedRequestEnvelopeV02:
        raise TypeError("envelope must have exact type UnvalidatedRequestEnvelopeV02")
    provenance = getattr(value, "_provenance", None)
    if provenance not in (
        _PLAN_ENVELOPE_PROVENANCE,
        _CUT_ENVELOPE_PROVENANCE,
    ):
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "envelope was not role-specifically factory-issued"
        )
    plan_role = provenance is _PLAN_ENVELOPE_PROVENANCE
    plan = getattr(value, "_plan", None)
    corpus_cut = getattr(value, "_corpus_cut", None)
    policy = getattr(value, "_policy", None)
    if type(plan) is not cadence_v02.FH1CadencePlanBundleV02:
        raise FH1ExternalAnchorRFC3161PlanV02Error("envelope plan source is absent")
    if type(policy) is not AnchorValidationPolicyV02:
        raise FH1ExternalAnchorRFC3161PlanV02Error("envelope policy source is absent")
    plan_snapshot = _checked_plan_snapshot(getattr(value, "_plan_snapshot", None))
    cut_snapshot_value = getattr(value, "_cut_snapshot", None)
    if plan_role:
        if corpus_cut is not None or cut_snapshot_value is not None:
            raise FH1ExternalAnchorRFC3161PlanV02Error("plan envelope retained cut-only sources")
        _require_sources_unchanged(
            plan,
            None,
            policy,
            plan_snapshot=plan_snapshot,
            cut_snapshot=None,
        )
        expected_raw = _expected_plan_envelope_raw(plan_snapshot)
    else:
        if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
            raise FH1ExternalAnchorRFC3161PlanV02Error("corpus-cut envelope source is absent")
        cut_snapshot = _checked_cut_snapshot(cut_snapshot_value)
        _validate_plan_cut_snapshots(plan_snapshot, cut_snapshot)
        _crosscheck_live_plan_cut(
            plan,
            corpus_cut,
            policy,
            plan_snapshot=plan_snapshot,
            cut_snapshot=cut_snapshot,
        )
        expected_raw = _expected_cut_envelope_raw(
            plan_snapshot,
            cut_snapshot,
        )
    raw = getattr(value, "_raw", None)
    if type(raw) is not bytes:
        raise FH1ExternalAnchorRFC3161PlanV02Error("envelope sealed bytes are absent")
    payload = _validated_envelope_payload(raw, plan_role=plan_role)
    if raw != expected_raw:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "envelope bytes differ from their source snapshots"
        )
    _require_sources_unchanged(
        plan,
        corpus_cut if not plan_role else None,
        policy,
        plan_snapshot=plan_snapshot,
        cut_snapshot=(_checked_cut_snapshot(cut_snapshot_value) if not plan_role else None),
    )
    return payload, bytes(raw)


def _issue_plan_envelope(
    plan: cadence_v02.FH1CadencePlanBundleV02,
    policy: AnchorValidationPolicyV02,
    *,
    plan_snapshot: object,
) -> UnvalidatedRequestEnvelopeV02:
    checked_plan = _checked_plan_snapshot(plan_snapshot)
    result = object.__new__(UnvalidatedRequestEnvelopeV02)
    object.__setattr__(
        result,
        "_raw",
        _expected_plan_envelope_raw(checked_plan),
    )
    object.__setattr__(result, "_plan", plan)
    object.__setattr__(result, "_corpus_cut", None)
    object.__setattr__(result, "_policy", policy)
    object.__setattr__(result, "_plan_snapshot", checked_plan)
    object.__setattr__(result, "_cut_snapshot", None)
    object.__setattr__(
        result,
        "_provenance",
        _PLAN_ENVELOPE_PROVENANCE,
    )
    _envelope_parts(result)
    return result


def _issue_cut_envelope(
    plan: cadence_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    policy: AnchorValidationPolicyV02,
    *,
    plan_snapshot: object,
    cut_snapshot: object,
) -> UnvalidatedRequestEnvelopeV02:
    checked_plan = _checked_plan_snapshot(plan_snapshot)
    checked_cut = _checked_cut_snapshot(cut_snapshot)
    _validate_plan_cut_snapshots(checked_plan, checked_cut)
    result = object.__new__(UnvalidatedRequestEnvelopeV02)
    object.__setattr__(
        result,
        "_raw",
        _expected_cut_envelope_raw(checked_plan, checked_cut),
    )
    object.__setattr__(result, "_plan", plan)
    object.__setattr__(result, "_corpus_cut", corpus_cut)
    object.__setattr__(result, "_policy", policy)
    object.__setattr__(result, "_plan_snapshot", checked_plan)
    object.__setattr__(result, "_cut_snapshot", checked_cut)
    object.__setattr__(
        result,
        "_provenance",
        _CUT_ENVELOPE_PROVENANCE,
    )
    _envelope_parts(result)
    return result


def derive_plan_manifest_request_envelope_v02(
    plan: cadence_v02.FH1CadencePlanBundleV02,
    policy: AnchorValidationPolicyV02,
) -> UnvalidatedRequestEnvelopeV02:
    plan_snapshot = _capture_plan(plan, policy)
    result = _issue_plan_envelope(
        plan,
        policy,
        plan_snapshot=plan_snapshot,
    )
    _require_sources_unchanged(
        plan,
        None,
        policy,
        plan_snapshot=plan_snapshot,
        cut_snapshot=None,
    )
    return result


def derive_receipt_corpus_cut_request_envelope_v02(
    plan: cadence_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    policy: AnchorValidationPolicyV02,
) -> UnvalidatedRequestEnvelopeV02:
    if type(plan) is not cadence_v02.FH1CadencePlanBundleV02:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV02")
    if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact type DiscoveryPollCorpusCutBundleV01")
    if type(policy) is not AnchorValidationPolicyV02:
        raise TypeError("policy must have exact type AnchorValidationPolicyV02")
    plan_snapshot = _capture_plan(plan, policy)
    cut_snapshot = _capture_cut(corpus_cut)
    _validate_plan_cut_snapshots(plan_snapshot, cut_snapshot)
    _crosscheck_live_plan_cut(
        plan,
        corpus_cut,
        policy,
        plan_snapshot=plan_snapshot,
        cut_snapshot=cut_snapshot,
    )
    result = _issue_cut_envelope(
        plan,
        corpus_cut,
        policy,
        plan_snapshot=plan_snapshot,
        cut_snapshot=cut_snapshot,
    )
    _require_sources_unchanged(
        plan,
        corpus_cut,
        policy,
        plan_snapshot=plan_snapshot,
        cut_snapshot=cut_snapshot,
    )
    return result


def load_and_replay_plan_manifest_request_envelope_v02(
    exact_envelope_file_bytes: object,
    plan: cadence_v02.FH1CadencePlanBundleV02,
    policy: AnchorValidationPolicyV02,
) -> UnvalidatedRequestEnvelopeV02:
    """Replay one retained PLAN envelope against its complete live sources."""

    if type(exact_envelope_file_bytes) is not bytes:
        raise TypeError("exact_envelope_file_bytes must have exact type bytes")
    _strict_json(
        exact_envelope_file_bytes,
        name="retained plan request envelope",
        maximum=MAX_CANONICAL_ARTIFACT_BYTES,
    )
    result = derive_plan_manifest_request_envelope_v02(plan, policy)
    if result.canonical_json_bytes() != exact_envelope_file_bytes:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "retained plan request envelope differs from replayed sources"
        )
    return result


def load_and_replay_receipt_corpus_cut_request_envelope_v02(
    exact_envelope_file_bytes: object,
    plan: cadence_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    policy: AnchorValidationPolicyV02,
) -> UnvalidatedRequestEnvelopeV02:
    """Replay one retained CORPUS_CUT envelope against complete sources."""

    if type(exact_envelope_file_bytes) is not bytes:
        raise TypeError("exact_envelope_file_bytes must have exact type bytes")
    _strict_json(
        exact_envelope_file_bytes,
        name="retained corpus-cut request envelope",
        maximum=MAX_CANONICAL_ARTIFACT_BYTES,
    )
    result = derive_receipt_corpus_cut_request_envelope_v02(
        plan,
        corpus_cut,
        policy,
    )
    if result.canonical_json_bytes() != exact_envelope_file_bytes:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "retained corpus-cut request envelope differs from replayed sources"
        )
    return result


class UnvalidatedRequestBundleV02(_FactoryArtifact):
    """Factory-issued pair of exact plan and corpus-cut request transcripts."""

    __slots__ = (
        "_plan",
        "_cut",
        "_source_plan",
        "_source_cut",
        "_source_policy",
        "_plan_snapshot",
        "_cut_snapshot",
        "_plan_envelope_raw",
        "_cut_envelope_raw",
        "_provenance",
    )

    def canonical_jsonl_bytes(self) -> bytes:
        """Return the exact PLAN-then-CORPUS_CUT envelope file pair."""

        _bundle_parts(self)
        plan_raw = _checked_snapshot_bytes(
            getattr(self, "_plan_envelope_raw", None),
            name="bundle plan envelope",
        )
        cut_raw = _checked_snapshot_bytes(
            getattr(self, "_cut_envelope_raw", None),
            name="bundle corpus-cut envelope",
        )
        return plan_raw + cut_raw

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_jsonl_bytes())

    @property
    def plan_manifest_request_envelope(
        self,
    ) -> UnvalidatedRequestEnvelopeV02:
        return _bundle_parts(self)[0]

    @property
    def receipt_corpus_cut_request_envelope(
        self,
    ) -> UnvalidatedRequestEnvelopeV02:
        return _bundle_parts(self)[1]

    @property
    def request_envelopes(
        self,
    ) -> tuple[UnvalidatedRequestEnvelopeV02, ...]:
        return _bundle_parts(self)

    @property
    def request_envelope_file_sha256(self) -> tuple[str, str]:
        _bundle_parts(self)
        plan_raw = _checked_snapshot_bytes(
            getattr(self, "_plan_envelope_raw", None),
            name="bundle plan envelope",
        )
        cut_raw = _checked_snapshot_bytes(
            getattr(self, "_cut_envelope_raw", None),
            name="bundle corpus-cut envelope",
        )
        return (
            _sha256(plan_raw),
            _sha256(cut_raw),
        )

    provider_configured = _CheckedFalse(lambda value: _bundle_parts(value))
    network_submission_allowed = _CheckedFalse(lambda value: _bundle_parts(value))
    network_activity = _CheckedFalse(lambda value: _bundle_parts(value))
    validation_performed = _CheckedFalse(lambda value: _bundle_parts(value))
    report_issuance_allowed = _CheckedFalse(lambda value: _bundle_parts(value))
    report_issued = _CheckedFalse(lambda value: _bundle_parts(value))
    authorization_issued = _CheckedFalse(lambda value: _bundle_parts(value))
    research_execution_allowed = _CheckedFalse(lambda value: _bundle_parts(value))
    production_qualified = _CheckedFalse(lambda value: _bundle_parts(value))


def _bundle_parts(
    value: object,
) -> tuple[
    UnvalidatedRequestEnvelopeV02,
    UnvalidatedRequestEnvelopeV02,
]:
    if type(value) is not UnvalidatedRequestBundleV02:
        raise TypeError("bundle must have exact type UnvalidatedRequestBundleV02")
    if getattr(value, "_provenance", None) is not _BUNDLE_PROVENANCE:
        raise FH1ExternalAnchorRFC3161PlanV02Error("bundle was not factory-issued")
    plan_envelope = getattr(value, "_plan", None)
    cut_envelope = getattr(value, "_cut", None)
    if (
        type(plan_envelope) is not UnvalidatedRequestEnvelopeV02
        or type(cut_envelope) is not UnvalidatedRequestEnvelopeV02
    ):
        raise FH1ExternalAnchorRFC3161PlanV02Error("sealed bundle envelopes are absent")
    plan_payload, plan_raw = _envelope_parts(plan_envelope)
    cut_payload, cut_raw = _envelope_parts(cut_envelope)
    if (
        plan_payload["role"],
        cut_payload["role"],
    ) != RFC3161_ANCHOR_REQUEST_ROLES:
        raise FH1ExternalAnchorRFC3161PlanV02Error("bundle role order differs")
    source_plan = getattr(value, "_source_plan", None)
    source_cut = getattr(value, "_source_cut", None)
    source_policy = getattr(value, "_source_policy", None)
    if type(source_plan) is not cadence_v02.FH1CadencePlanBundleV02:
        raise FH1ExternalAnchorRFC3161PlanV02Error("bundle plan source is absent")
    if type(source_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise FH1ExternalAnchorRFC3161PlanV02Error("bundle corpus-cut source is absent")
    if type(source_policy) is not AnchorValidationPolicyV02:
        raise FH1ExternalAnchorRFC3161PlanV02Error("bundle policy source is absent")
    plan_snapshot = _checked_plan_snapshot(getattr(value, "_plan_snapshot", None))
    cut_snapshot = _checked_cut_snapshot(getattr(value, "_cut_snapshot", None))
    _validate_plan_cut_snapshots(plan_snapshot, cut_snapshot)
    _crosscheck_live_plan_cut(
        source_plan,
        source_cut,
        source_policy,
        plan_snapshot=plan_snapshot,
        cut_snapshot=cut_snapshot,
    )
    expected_plan_raw = _expected_plan_envelope_raw(plan_snapshot)
    expected_cut_raw = _expected_cut_envelope_raw(
        plan_snapshot,
        cut_snapshot,
    )
    sealed_plan_raw = _checked_snapshot_bytes(
        getattr(value, "_plan_envelope_raw", None),
        name="bundle plan envelope",
    )
    sealed_cut_raw = _checked_snapshot_bytes(
        getattr(value, "_cut_envelope_raw", None),
        name="bundle corpus-cut envelope",
    )
    if (
        plan_raw != expected_plan_raw
        or cut_raw != expected_cut_raw
        or sealed_plan_raw != expected_plan_raw
        or sealed_cut_raw != expected_cut_raw
    ):
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "bundle envelope source snapshot or binding differs"
        )
    if plan_payload["subject_sha256"] != cut_payload["parent_plan_manifest_file_sha256"]:
        raise FH1ExternalAnchorRFC3161PlanV02Error("bundle cut parent binding differs")
    if (
        plan_payload["anchor_validation_policy_file_sha256"]
        != cut_payload["anchor_validation_policy_file_sha256"]
    ):
        raise FH1ExternalAnchorRFC3161PlanV02Error("bundle policy binding differs")
    _require_sources_unchanged(
        source_plan,
        source_cut,
        source_policy,
        plan_snapshot=plan_snapshot,
        cut_snapshot=cut_snapshot,
    )
    return plan_envelope, cut_envelope


def build_dual_role_unvalidated_request_bundle_v02(
    plan: cadence_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    policy: AnchorValidationPolicyV02,
) -> UnvalidatedRequestBundleV02:
    if type(plan) is not cadence_v02.FH1CadencePlanBundleV02:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV02")
    if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact type DiscoveryPollCorpusCutBundleV01")
    if type(policy) is not AnchorValidationPolicyV02:
        raise TypeError("policy must have exact type AnchorValidationPolicyV02")
    plan_snapshot = _capture_plan(plan, policy)
    cut_snapshot = _capture_cut(corpus_cut)
    _validate_plan_cut_snapshots(plan_snapshot, cut_snapshot)
    _crosscheck_live_plan_cut(
        plan,
        corpus_cut,
        policy,
        plan_snapshot=plan_snapshot,
        cut_snapshot=cut_snapshot,
    )
    plan_envelope = _issue_plan_envelope(
        plan,
        policy,
        plan_snapshot=plan_snapshot,
    )
    cut_envelope = _issue_cut_envelope(
        plan,
        corpus_cut,
        policy,
        plan_snapshot=plan_snapshot,
        cut_snapshot=cut_snapshot,
    )
    plan_raw = plan_envelope.canonical_json_bytes()
    cut_raw = cut_envelope.canonical_json_bytes()
    if plan_raw != _expected_plan_envelope_raw(plan_snapshot):
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "plan envelope differs from outer bundle snapshot"
        )
    if cut_raw != _expected_cut_envelope_raw(
        plan_snapshot,
        cut_snapshot,
    ):
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "corpus-cut envelope differs from outer bundle snapshot"
        )
    _require_sources_unchanged(
        plan,
        corpus_cut,
        policy,
        plan_snapshot=plan_snapshot,
        cut_snapshot=cut_snapshot,
    )
    result = object.__new__(UnvalidatedRequestBundleV02)
    object.__setattr__(result, "_plan", plan_envelope)
    object.__setattr__(result, "_cut", cut_envelope)
    object.__setattr__(result, "_source_plan", plan)
    object.__setattr__(result, "_source_cut", corpus_cut)
    object.__setattr__(result, "_source_policy", policy)
    object.__setattr__(result, "_plan_snapshot", plan_snapshot)
    object.__setattr__(result, "_cut_snapshot", cut_snapshot)
    object.__setattr__(result, "_plan_envelope_raw", bytes(plan_raw))
    object.__setattr__(result, "_cut_envelope_raw", bytes(cut_raw))
    object.__setattr__(result, "_provenance", _BUNDLE_PROVENANCE)
    _bundle_parts(result)
    return result


def load_and_replay_dual_role_unvalidated_request_bundle_v02(
    exact_bundle_file_bytes: object,
    plan: cadence_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    policy: AnchorValidationPolicyV02,
) -> UnvalidatedRequestBundleV02:
    """Replay an exact two-line retained bundle without granting authority."""

    if type(exact_bundle_file_bytes) is not bytes:
        raise TypeError("exact_bundle_file_bytes must have exact type bytes")
    records = _strict_jsonl(
        exact_bundle_file_bytes,
        name="retained dual-role request bundle",
        maximum=2 * MAX_CANONICAL_ARTIFACT_BYTES,
        record_maximum=MAX_CANONICAL_ARTIFACT_BYTES,
    )
    if len(records) != 2:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "retained dual-role request bundle must contain exactly two records"
        )
    result = build_dual_role_unvalidated_request_bundle_v02(
        plan,
        corpus_cut,
        policy,
    )
    if result.canonical_jsonl_bytes() != exact_bundle_file_bytes:
        raise FH1ExternalAnchorRFC3161PlanV02Error(
            "retained dual-role request bundle differs from replayed sources"
        )
    return result


__all__ = [
    "AnchorValidationPolicyV02",
    "CORPUS_CUT_MANIFEST_REQUEST_DOMAIN_SEPARATOR_V02",
    "FH1ExternalAnchorRFC3161PlanV02Error",
    "PLAN_MANIFEST_REQUEST_DOMAIN_SEPARATOR_V02",
    "RFC3161_ANCHOR_REQUEST_ENVELOPE_V02_SCHEMA_VERSION",
    "RFC3161_ANCHOR_REQUEST_ROLES",
    "RFC3161_ANCHOR_VALIDATION_POLICY_V02_SCHEMA_VERSION",
    "RFC3161_VALIDATOR_PROFILE_V02_SCHEMA_VERSION",
    "UnvalidatedRequestBundleV02",
    "UnvalidatedRequestEnvelopeV02",
    "ValidatorProfileV02",
    "build_anchor_validation_policy_v02",
    "build_dual_role_unvalidated_request_bundle_v02",
    "build_validator_profile_v02",
    "build_validator_runtime_closure_v02",
    "build_validator_source_closure_v02",
    "derive_plan_manifest_request_envelope_v02",
    "derive_receipt_corpus_cut_request_envelope_v02",
    "load_and_replay_dual_role_unvalidated_request_bundle_v02",
    "load_and_replay_plan_manifest_request_envelope_v02",
    "load_and_replay_receipt_corpus_cut_request_envelope_v02",
]
