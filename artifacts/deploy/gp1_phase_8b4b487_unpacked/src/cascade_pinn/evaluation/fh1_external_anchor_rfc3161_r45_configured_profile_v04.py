"""Non-authorizing v0.4 successor to the configured dedicated-R45 profile.

This module seals the complete v0.3 configured-provider profile as its sole
configuration predecessor and adds only prospective time-source, future-time,
revocation-precedence, and project-preimage rules.  It performs no acquisition,
response processing, signature or path validation, clock capture, report
issuance, or research authorization.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from . import fh1_external_anchor_rfc3161_r45_configured_profile_v03 as v03

R45_CONFIGURED_PROVIDER_PROFILE_V04_SCHEMA_VERSION: Final = (
    "FH1-RFC3161-R45-CONFIGURED-PROVIDER-PROFILE-v0.4"
)
R45_CONFIGURED_PROVIDER_PROFILE_ID: Final = "GLOBALSIGN-DEDICATED-R45-CODESIGN-STRICT-OFFLINE-v0.4"
R45_CONFIGURATION_STATE: Final = "PROVIDER_CONFIGURED_V04_TRANSACTION_UNEXECUTED"

R45_TIMESTAMP_SERVICE_URI: Final = v03.R45_TIMESTAMP_SERVICE_URI
R45_TSA_POLICY_OID: Final = v03.R45_TSA_POLICY_OID
SHA256_OID: Final = v03.SHA256_OID
SHA384_OID: Final = v03.SHA384_OID
SHA384_WITH_RSA_OID: Final = v03.SHA384_WITH_RSA_OID
PKCS7_SIGNED_DATA_OID: Final = v03.PKCS7_SIGNED_DATA_OID
TST_INFO_CONTENT_TYPE_OID: Final = v03.TST_INFO_CONTENT_TYPE_OID
TIMESTAMPING_EKU_OID: Final = v03.TIMESTAMPING_EKU_OID

MAX_CONFIGURED_PROVIDER_PROFILE_BYTES: Final = v03.MAX_CONFIGURED_PROVIDER_PROFILE_BYTES
MAX_TIMESTAMP_REQUEST_DER_BYTES: Final = v03.MAX_TIMESTAMP_REQUEST_DER_BYTES
MAX_TIMESTAMP_RESPONSE_BYTES: Final = v03.MAX_TIMESTAMP_RESPONSE_BYTES
MAX_TST_INFO_DER_BYTES: Final = v03.MAX_TST_INFO_DER_BYTES
MAX_CERTIFICATE_COUNT: Final = v03.MAX_CERTIFICATE_COUNT
MAX_CERTIFICATE_DER_BYTES: Final = v03.MAX_CERTIFICATE_DER_BYTES
MAX_CERTIFICATE_AGGREGATE_DER_BYTES: Final = v03.MAX_CERTIFICATE_AGGREGATE_DER_BYTES
MAX_CRL_DER_BYTES: Final = v03.MAX_CRL_DER_BYTES
MAX_CRL_AGGREGATE_DER_BYTES: Final = v03.MAX_CRL_AGGREGATE_DER_BYTES
MAX_TRANSACTION_EVIDENCE_BYTES: Final = v03.MAX_TRANSACTION_EVIDENCE_BYTES
MAX_SIGNATURE_OCTETS: Final = v03.MAX_SIGNATURE_OCTETS
MAX_SERIAL_NUMBER_OCTETS: Final = v03.MAX_SERIAL_NUMBER_OCTETS
MIN_DYNAMIC_SIGNER_RSA_BITS: Final = v03.MIN_DYNAMIC_SIGNER_RSA_BITS
MAX_DYNAMIC_SIGNER_RSA_BITS: Final = v03.MAX_DYNAMIC_SIGNER_RSA_BITS
REQUIRED_CRL_COUNT: Final = v03.REQUIRED_CRL_COUNT

_PROVENANCE = object()
_SEAL_DOMAIN: Final = b"FH1-RFC3161-R45-CONFIGURED-PROVIDER-PROFILE-v0.4\x00"
_PREDECESSOR_KEYS: Final = (
    "predecessor_configured_provider_profile_schema_version",
    "predecessor_configured_provider_profile_id",
    "predecessor_configured_provider_profile_file_sha256",
)
_NEW_FALSE_STATE_FIELDS: Final = (
    "initial_validation_at_captured",
    "runtime_identity_bracket_closed",
    "configured_project_request_preimage_used",
    "project_request_preimage_bound",
    "project_artifact_eligible",
    "present_crl_freshness_established",
    "base_validator_source_closure_completeness_established",
    "base_validator_runtime_closure_completeness_established",
    "base_validator_source_matches_executing_source_established",
    "base_validator_runtime_matches_executing_runtime_established",
    "executing_source_and_runtime_identity_established",
)
_FALSE_STATE_FIELDS: Final = tuple(v03._FALSE_STATE_FIELDS) + _NEW_FALSE_STATE_FIELDS
_PROFILE_KEYS: Final = (
    set(v03._PROFILE_KEYS) | set(_PREDECESSOR_KEYS) | set(_NEW_FALSE_STATE_FIELDS)
)


class FH1ExternalAnchorRFC3161R45ConfiguredProfileV04Error(ValueError):
    """Raised when the exact v0.4 successor profile cannot be reproduced."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code: str, message: str) -> None:
    raise FH1ExternalAnchorRFC3161R45ConfiguredProfileV04Error(code, message)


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
    except (RecursionError, TypeError, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161R45ConfiguredProfileV04Error(
            "CANONICAL_JSON", f"{name} is not finite canonical JSON"
        ) from exc
    if not raw or len(raw) > MAX_CONFIGURED_PROVIDER_PROFILE_BYTES:
        _fail("RESOURCE_LIMIT", f"{name} exceeds its byte cap")
    return raw


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail("CANONICAL_JSON", f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    _fail("CANONICAL_JSON", f"non-finite JSON constant {value!r}")


def _strict_json(raw: object, *, name: str) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError(f"{name} must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_CONFIGURED_PROVIDER_PROFILE_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        _fail("CANONICAL_JSON", f"{name} must be one bounded LF-terminated JSON object")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except FH1ExternalAnchorRFC3161R45ConfiguredProfileV04Error:
        raise
    except (UnicodeDecodeError, ValueError, OverflowError, RecursionError) as exc:
        raise FH1ExternalAnchorRFC3161R45ConfiguredProfileV04Error(
            "CANONICAL_JSON", f"{name} is invalid JSON"
        ) from exc
    if type(value) is not dict or _canonical_json_bytes(value, name=name) != raw:
        _fail("CANONICAL_JSON", f"{name} is not canonical")
    return value


def _bounded_bytes(value: object, *, name: str) -> bytes:
    if type(value) is not bytes:
        raise TypeError(f"{name} must have exact type bytes")
    if not value or len(value) > MAX_CONFIGURED_PROVIDER_PROFILE_BYTES:
        _fail("RESOURCE_LIMIT", f"{name} is empty or oversized")
    return bytes(value)


def _deep_freeze(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({str(key): _deep_freeze(child) for key, child in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(child) for child in value)
    return value


@dataclass(frozen=True, slots=True)
class _PredecessorSnapshot:
    raw: bytes
    material_raw: bytes
    material_parts: tuple[tuple[str, bytes], ...]


def _predecessor_snapshot(
    predecessor: object,
    *,
    exact_predecessor_profile_file_bytes: object,
) -> _PredecessorSnapshot:
    if type(predecessor) is not v03.R45ConfiguredProviderProfileV03:
        raise TypeError("predecessor_profile must have exact type R45ConfiguredProviderProfileV03")
    declared = _bounded_bytes(
        exact_predecessor_profile_file_bytes,
        name="exact predecessor configured-profile file bytes",
    )
    try:
        raw = predecessor.canonical_json_bytes()
        material_raw = predecessor.provider_material_observation_file_bytes
        material = predecessor.provider_material_artifact_file_bytes
    except (AttributeError, TypeError, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161R45ConfiguredProfileV04Error(
            "PREDECESSOR_REPLAY", "v0.3 predecessor profile cannot be replayed"
        ) from exc
    if raw != declared:
        _fail("PREDECESSOR_FILE_BINDING", "declared predecessor bytes differ")
    expected_keys = tuple(v03._MATERIAL_ARTIFACT_KEYS)
    if tuple(material) != expected_keys:
        _fail("PREDECESSOR_MATERIAL", "predecessor material order or key set differs")
    parts: list[tuple[str, bytes]] = []
    for key in expected_keys:
        part = material[key]
        if type(part) is not bytes or not part:
            _fail("PREDECESSOR_MATERIAL", f"predecessor material {key!r} is absent")
        parts.append((key, bytes(part)))
    return _PredecessorSnapshot(bytes(raw), bytes(material_raw), tuple(parts))


def _temporal_profile(predecessor: Mapping[str, object]) -> dict[str, object]:
    result = dict(predecessor)
    result.update(
        {
            "initial_validation_at_source": (
                "INTERNAL-RUNTIME-IDENTITY-BRACKET-PRE-UTC-WALL-CLOCK"
            ),
            "caller_supplied_initial_validation_at_allowed": False,
            "initial_validation_at_capture_phase": (
                "AFTER-ALL-REQUIRED-EVIDENCE-IS-SEALED-BEFORE-FIRST-VALIDITY-PREDICATE"
            ),
            "initial_validation_at_retention_required": True,
            "initial_validation_at_runtime_identity_binding_required": True,
            "initial_validation_at_is_external_time_authority": False,
            "future_gen_time_predicate": "G.upper<=initial_validation_at",
            "maximum_additional_future_skew_microseconds": 0,
            "historical_replay_may_claim_present_crl_freshness": False,
        }
    )
    return result


def _revocation_profile(predecessor: Mapping[str, object]) -> dict[str, object]:
    result = dict(predecessor)
    result.update(
        {
            "authenticated_applicable_negative_fact_requires": [
                "TARGET_IDENTITY_AUTHENTICATED",
                "STRICT_DER",
                "REGISTERED_ROLE",
                "EXACT_FIXED_ISSUER",
                "ISSUER_NAME_DER_MATCH",
                "AKI_EQUALS_ISSUER_SKI",
                "ISSUER_SIGNATURE_VALID",
                "COMPLETE_DIRECT_BASE_SCOPE",
                "NO_UNSUPPORTED_CRITICAL_SEMANTICS",
                "TARGET_SERIAL_PRESENT",
            ],
            "authenticated_applicable_negative_fact_requirement_combiner": "ALL",
            "negative_fact_requires_crl_number_floor": False,
            "negative_fact_requires_crl_time_currentness": False,
            "negative_fact_ignores_revocation_date": True,
            "negative_fact_ignores_reason_code": True,
            "authenticated_negative_fact_with_stale_crl_maps_to": "REJECTED",
            "authenticated_negative_fact_with_below_floor_crl_maps_to": "REJECTED",
            "unauthenticated_or_scope_ambiguous_serial_entry_maps_to": ("INDETERMINATE"),
        }
    )
    return result


def _outcome_profile(predecessor: Mapping[str, object]) -> dict[str, object]:
    result = dict(predecessor)
    result.update(
        {
            "outcome_scope": "CONFIGURED-PROJECT-ARTIFACT-ONLY",
            "rejected_precedence": ("ANY-AUTHENTICATED-APPLICABLE-TARGET-SERIAL-FACT"),
            "rejected_precedence_scope": (
                "AFTER-CONFIGURED-PROJECT-TARGET-IDENTITY-AUTHENTICATION"
            ),
            "rejected_dominates_missing_or_stale_other_crl_role": True,
            "profile_or_target_identity_drift_prevents_rejected": True,
            "configured_project_request_preimage_binding_required_before_rejected": True,
            "valid_requires_configured_project_request_preimage_binding": True,
            "nonproject_request_preimage_maps_to": "INDETERMINATE",
            "nonproject_technical_pki_findings_are_diagnostic_only": True,
            "technical_pki_success_does_not_establish_project_anchor": True,
        }
    )
    return result


def _execution_profile(predecessor: Mapping[str, object]) -> dict[str, object]:
    result = dict(predecessor)
    result.update(
        {
            "base_validator_source_and_runtime_complete_files_bound": False,
            "base_validator_source_and_runtime_closures_are_caller_designated_opaque_bytes": True,
            "base_validator_source_closure_completeness_established": False,
            "base_validator_runtime_closure_completeness_established": False,
            "base_validator_source_matches_executing_source_established": False,
            "base_validator_runtime_matches_executing_runtime_established": False,
            "complete_source_and_runtime_binding_required_before_validation": True,
            "opaque_closure_bytes_confer_execution_identity": False,
            "validation_may_rely_on_opaque_base_closure_labels": False,
            "initial_validation_time_caller_override_allowed": False,
            "historical_assessment_replay_is_fresh_validation": False,
        }
    )
    return result


def _expected_body(snapshot: _PredecessorSnapshot) -> dict[str, object]:
    predecessor = _strict_json(snapshot.raw, name="v0.3 predecessor configured profile")
    if (
        predecessor.get("schema_version") != v03.R45_CONFIGURED_PROVIDER_PROFILE_V03_SCHEMA_VERSION
        or predecessor.get("provider_profile_id") != v03.R45_CONFIGURED_PROVIDER_PROFILE_ID
        or predecessor.get("provider_configured") is not True
    ):
        _fail("PREDECESSOR_IDENTITY", "v0.3 predecessor identity differs")
    for field in v03._FALSE_STATE_FIELDS:
        if predecessor.get(field) is not False:
            _fail("PREDECESSOR_AUTHORITY", f"v0.3 predecessor grants {field}")

    body = dict(predecessor)
    body.pop("configured_provider_profile_body_sha256", None)
    body.update(
        {
            "schema_version": R45_CONFIGURED_PROVIDER_PROFILE_V04_SCHEMA_VERSION,
            "provider_profile_id": R45_CONFIGURED_PROVIDER_PROFILE_ID,
            "configuration_state": R45_CONFIGURATION_STATE,
            "predecessor_configured_provider_profile_schema_version": (
                v03.R45_CONFIGURED_PROVIDER_PROFILE_V03_SCHEMA_VERSION
            ),
            "predecessor_configured_provider_profile_id": (v03.R45_CONFIGURED_PROVIDER_PROFILE_ID),
            "predecessor_configured_provider_profile_file_sha256": _sha256(snapshot.raw),
            "temporal_profile": _temporal_profile(predecessor["temporal_profile"]),
            "revocation_profile": _revocation_profile(predecessor["revocation_profile"]),
            "future_validation_outcome_profile": _outcome_profile(
                predecessor["future_validation_outcome_profile"]
            ),
            "execution_profile": _execution_profile(predecessor["execution_profile"]),
            **{field: False for field in _NEW_FALSE_STATE_FIELDS},
        }
    )
    return body


def _seal_body(body: Mapping[str, object]) -> bytes:
    payload = dict(body)
    payload["configured_provider_profile_body_sha256"] = _sha256(
        _canonical_json_bytes(body, name="v0.4 configured-profile body")
    )
    return _canonical_json_bytes(payload, name="v0.4 configured provider profile")


def _validate_raw(raw: object) -> dict[str, Any]:
    payload = _strict_json(raw, name="v0.4 configured provider profile")
    if set(payload) != _PROFILE_KEYS:
        _fail("PROFILE_KEYS", "v0.4 configured-profile key set differs")
    if (
        payload.get("schema_version") != R45_CONFIGURED_PROVIDER_PROFILE_V04_SCHEMA_VERSION
        or payload.get("provider_profile_id") != R45_CONFIGURED_PROVIDER_PROFILE_ID
        or payload.get("configuration_state") != R45_CONFIGURATION_STATE
        or payload.get("provider_configured") is not True
    ):
        _fail("PROFILE_IDENTITY", "v0.4 configured-profile identity differs")
    for field in _FALSE_STATE_FIELDS:
        if payload.get(field) is not False:
            _fail("PROFILE_AUTHORITY", f"v0.4 configured profile grants {field}")
    observed = payload.get("configured_provider_profile_body_sha256")
    if type(observed) is not str:
        _fail("PROFILE_BODY_HASH", "v0.4 configured-profile body digest is absent")
    body = dict(payload)
    del body["configured_provider_profile_body_sha256"]
    if observed != _sha256(_canonical_json_bytes(body, name="v0.4 configured-profile body")):
        _fail("PROFILE_BODY_HASH", "v0.4 configured-profile body digest differs")
    return payload


def _artifact_seal(raw: bytes, snapshot: _PredecessorSnapshot) -> bytes:
    digest = hashlib.sha256()
    digest.update(_SEAL_DOMAIN)
    for item in (
        raw,
        snapshot.raw,
        snapshot.material_raw,
        *(part for _, part in snapshot.material_parts),
    ):
        digest.update(len(item).to_bytes(8, "big"))
        digest.update(item)
    for key, _ in snapshot.material_parts:
        encoded = key.encode("ascii", errors="strict")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
    return digest.digest()


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class _CheckedState:
    __slots__ = ("_field", "_expected")

    def __init__(self, field: str, expected: bool) -> None:
        self._field = field
        self._expected = expected

    def __get__(self, instance: object, _owner: object) -> bool | _CheckedState:
        if instance is None:
            return self
        _, payload, _ = _profile_parts(instance)
        if payload.get(self._field) is not self._expected:
            _fail("PROFILE_AUTHORITY", f"v0.4 state {self._field} differs")
        return self._expected


class R45ConfiguredProviderProfileV04(_FactoryArtifact):
    """Factory-issued static successor configuration with no action authority."""

    __slots__ = (
        "_canonical_bytes",
        "_predecessor",
        "_predecessor_snapshot",
        "_provenance",
        "_seal",
    )

    def canonical_json_bytes(self) -> bytes:
        raw, _, _ = _profile_parts(self)
        return bytes(raw)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def bindings(self) -> Mapping[str, object]:
        _, payload, _ = _profile_parts(self)
        frozen = _deep_freeze(payload)
        assert isinstance(frozen, Mapping)
        return frozen

    @property
    def predecessor_configured_provider_profile_file_bytes(self) -> bytes:
        _, _, snapshot = _profile_parts(self)
        return bytes(snapshot.raw)

    @property
    def base_validator_profile_file_bytes(self) -> bytes:
        _profile_parts(self)
        predecessor = self._predecessor
        return bytes(predecessor.base_validator_profile_file_bytes)

    @property
    def provider_material_observation_file_bytes(self) -> bytes:
        _, _, snapshot = _profile_parts(self)
        return bytes(snapshot.material_raw)

    @property
    def provider_material_artifact_file_bytes(self) -> Mapping[str, bytes]:
        _, _, snapshot = _profile_parts(self)
        return MappingProxyType({key: bytes(raw) for key, raw in snapshot.material_parts})

    provider_configured = _CheckedState("provider_configured", True)
    provider_profile_authorized = _CheckedState("provider_profile_authorized", False)
    prospective_plan_bound = _CheckedState("prospective_plan_bound", False)
    transaction_artifact_schemas_bound = _CheckedState("transaction_artifact_schemas_bound", False)
    network_submission_allowed = _CheckedState("network_submission_allowed", False)
    network_acquisition_allowed = _CheckedState("network_acquisition_allowed", False)
    crl_acquisition_allowed = _CheckedState("crl_acquisition_allowed", False)
    network_activity = _CheckedState("network_activity", False)
    timestamp_request_generated = _CheckedState("timestamp_request_generated", False)
    timestamp_response_observed = _CheckedState("timestamp_response_observed", False)
    rfc3161_transaction_observed = _CheckedState("rfc3161_transaction_observed", False)
    dynamic_signer_status_evaluated = _CheckedState("dynamic_signer_status_evaluated", False)
    crl_currentness_evaluated = _CheckedState("crl_currentness_evaluated", False)
    timestamp_token_validated = _CheckedState("timestamp_token_validated", False)
    validation_performed = _CheckedState("validation_performed", False)
    report_issuance_allowed = _CheckedState("report_issuance_allowed", False)
    report_issued = _CheckedState("report_issued", False)
    external_anchor_validated = _CheckedState("external_anchor_validated", False)
    authorization_issued = _CheckedState("authorization_issued", False)
    research_execution_allowed = _CheckedState("research_execution_allowed", False)
    production_qualified = _CheckedState("production_qualified", False)
    dynamic_response_profile_empirically_confirmed = _CheckedState(
        "dynamic_response_profile_empirically_confirmed", False
    )
    scientific_claim_authorized = _CheckedState("scientific_claim_authorized", False)
    cross_machine_pooling_allowed = _CheckedState("cross_machine_pooling_allowed", False)
    initial_validation_at_captured = _CheckedState("initial_validation_at_captured", False)
    runtime_identity_bracket_closed = _CheckedState("runtime_identity_bracket_closed", False)
    configured_project_request_preimage_used = _CheckedState(
        "configured_project_request_preimage_used", False
    )
    project_request_preimage_bound = _CheckedState("project_request_preimage_bound", False)
    project_artifact_eligible = _CheckedState("project_artifact_eligible", False)
    present_crl_freshness_established = _CheckedState("present_crl_freshness_established", False)
    base_validator_source_closure_completeness_established = _CheckedState(
        "base_validator_source_closure_completeness_established", False
    )
    base_validator_runtime_closure_completeness_established = _CheckedState(
        "base_validator_runtime_closure_completeness_established", False
    )
    base_validator_source_matches_executing_source_established = _CheckedState(
        "base_validator_source_matches_executing_source_established", False
    )
    base_validator_runtime_matches_executing_runtime_established = _CheckedState(
        "base_validator_runtime_matches_executing_runtime_established", False
    )
    executing_source_and_runtime_identity_established = _CheckedState(
        "executing_source_and_runtime_identity_established", False
    )


def _profile_parts(
    value: object,
) -> tuple[bytes, dict[str, Any], _PredecessorSnapshot]:
    if type(value) is not R45ConfiguredProviderProfileV04:
        raise TypeError("profile must have exact type R45ConfiguredProviderProfileV04")
    if getattr(value, "_provenance", None) is not _PROVENANCE:
        _fail("PROFILE_PROVENANCE", "v0.4 configured profile was not factory-issued")
    raw = getattr(value, "_canonical_bytes", None)
    predecessor = getattr(value, "_predecessor", None)
    stored = getattr(value, "_predecessor_snapshot", None)
    seal = getattr(value, "_seal", None)
    if (
        type(raw) is not bytes
        or type(predecessor) is not v03.R45ConfiguredProviderProfileV03
        or type(stored) is not _PredecessorSnapshot
        or type(seal) is not bytes
    ):
        _fail("PROFILE_SEAL", "v0.4 configured-profile seal is incomplete")
    current = _predecessor_snapshot(
        predecessor,
        exact_predecessor_profile_file_bytes=stored.raw,
    )
    if current != stored:
        _fail("PREDECESSOR_DRIFT", "v0.3 predecessor or provider material changed")
    expected = _seal_body(_expected_body(current))
    if raw != expected:
        _fail("PROFILE_REPLAY", "v0.4 profile differs from exact predecessor replay")
    if seal != _artifact_seal(raw, current):
        _fail("PROFILE_SEAL", "v0.4 configured-profile seal differs")
    return bytes(raw), _validate_raw(raw), current


def derive_fh1_rfc3161_r45_configured_provider_profile_v04(
    *,
    predecessor_profile: v03.R45ConfiguredProviderProfileV03,
    exact_predecessor_profile_file_bytes: object,
) -> R45ConfiguredProviderProfileV04:
    """Freeze the exact v0.4 successor without enabling validation or action."""

    before = _predecessor_snapshot(
        predecessor_profile,
        exact_predecessor_profile_file_bytes=exact_predecessor_profile_file_bytes,
    )
    raw = _seal_body(_expected_body(before))
    after = _predecessor_snapshot(
        predecessor_profile,
        exact_predecessor_profile_file_bytes=before.raw,
    )
    if after != before:
        _fail("PREDECESSOR_TOCTOU", "v0.3 predecessor changed during v0.4 derivation")
    result = object.__new__(R45ConfiguredProviderProfileV04)
    object.__setattr__(result, "_canonical_bytes", bytes(raw))
    object.__setattr__(result, "_predecessor", predecessor_profile)
    object.__setattr__(result, "_predecessor_snapshot", before)
    object.__setattr__(result, "_seal", _artifact_seal(raw, before))
    object.__setattr__(result, "_provenance", _PROVENANCE)
    _profile_parts(result)
    return result


def load_and_replay_fh1_rfc3161_r45_configured_provider_profile_v04(
    exact_profile_file_bytes: object,
    *,
    predecessor_profile: v03.R45ConfiguredProviderProfileV03,
    exact_predecessor_profile_file_bytes: object,
) -> R45ConfiguredProviderProfileV04:
    """Rebuild retained v0.4 bytes from the complete v0.3 predecessor domain."""

    retained = _bounded_bytes(
        exact_profile_file_bytes,
        name="exact v0.4 configured-profile file bytes",
    )
    _validate_raw(retained)
    result = derive_fh1_rfc3161_r45_configured_provider_profile_v04(
        predecessor_profile=predecessor_profile,
        exact_predecessor_profile_file_bytes=exact_predecessor_profile_file_bytes,
    )
    if result.canonical_json_bytes() != retained:
        _fail("PROFILE_REPLAY", "retained v0.4 bytes differ from predecessor replay")
    return result


__all__ = [
    "FH1ExternalAnchorRFC3161R45ConfiguredProfileV04Error",
    "MAX_CERTIFICATE_AGGREGATE_DER_BYTES",
    "MAX_CERTIFICATE_COUNT",
    "MAX_CERTIFICATE_DER_BYTES",
    "MAX_CONFIGURED_PROVIDER_PROFILE_BYTES",
    "MAX_CRL_AGGREGATE_DER_BYTES",
    "MAX_CRL_DER_BYTES",
    "MAX_DYNAMIC_SIGNER_RSA_BITS",
    "MAX_SERIAL_NUMBER_OCTETS",
    "MAX_SIGNATURE_OCTETS",
    "MAX_TIMESTAMP_REQUEST_DER_BYTES",
    "MAX_TIMESTAMP_RESPONSE_BYTES",
    "MAX_TRANSACTION_EVIDENCE_BYTES",
    "MAX_TST_INFO_DER_BYTES",
    "MIN_DYNAMIC_SIGNER_RSA_BITS",
    "PKCS7_SIGNED_DATA_OID",
    "R45_CONFIGURATION_STATE",
    "R45_CONFIGURED_PROVIDER_PROFILE_ID",
    "R45_CONFIGURED_PROVIDER_PROFILE_V04_SCHEMA_VERSION",
    "R45_TIMESTAMP_SERVICE_URI",
    "R45_TSA_POLICY_OID",
    "REQUIRED_CRL_COUNT",
    "R45ConfiguredProviderProfileV04",
    "SHA256_OID",
    "SHA384_OID",
    "SHA384_WITH_RSA_OID",
    "TIMESTAMPING_EKU_OID",
    "TST_INFO_CONTENT_TYPE_OID",
    "derive_fh1_rfc3161_r45_configured_provider_profile_v04",
    "load_and_replay_fh1_rfc3161_r45_configured_provider_profile_v04",
]
