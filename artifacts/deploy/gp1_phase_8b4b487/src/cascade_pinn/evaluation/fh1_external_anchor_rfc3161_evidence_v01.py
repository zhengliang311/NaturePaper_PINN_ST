"""Bounded canonical evidence bundle for one F-H1 RFC 3161 transaction.

The bundle retains exact request, response, certificate, CRL, envelope, policy,
and validator-profile identities as one self-hashed artifact.  This module is a
structural evidence codec only.  It deliberately does not parse the response,
verify CMS or X.509 signatures, evaluate revocation, or issue ``VALID``.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, Final

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding

from . import fh1_cadence_plan_v02 as plan_v02
from . import fh1_external_anchor_rfc3161_plan_v01 as plan_anchor_v01
from . import fh1_external_anchor_rfc3161_request_v01 as request_v01

TIMESTAMP_TOKEN_SIGNER: Final = "TIMESTAMP_TOKEN_SIGNER"
SIGNER_ISSUER: Final = "SIGNER_ISSUER"
TIMESTAMPING_ROOT: Final = "TIMESTAMPING_ROOT"
TRUST_ANCHOR: Final = "TRUST_ANCHOR"

SIGNER_ISSUER_CRL: Final = "SIGNER_ISSUER_CRL"
INTERMEDIATE_ISSUER_CRL: Final = "INTERMEDIATE_ISSUER_CRL"
TIMESTAMP_ROOT_ISSUER_CRL: Final = "TIMESTAMP_ROOT_ISSUER_CRL"

CERTIFICATE_ROLES: Final = (
    TIMESTAMP_TOKEN_SIGNER,
    SIGNER_ISSUER,
    TIMESTAMPING_ROOT,
    TRUST_ANCHOR,
)
CRL_ROLES: Final = (
    SIGNER_ISSUER_CRL,
    INTERMEDIATE_ISSUER_CRL,
    TIMESTAMP_ROOT_ISSUER_CRL,
)

_BUNDLE_KEYS: Final = {
    "schema_version",
    "request_envelope_file_sha256",
    "anchor_validation_policy_sha256",
    "validator_profile_sha256",
    "validator_profile_base64",
    "timestamp_request_der_base64",
    "timestamp_request_der_sha256",
    "timestamp_response_bytes_base64",
    "timestamp_response_bytes_sha256",
    "certificate_chain",
    "crls",
    "evidence_collected_at",
    "evidence_bundle_body_sha256",
}
_CERTIFICATE_RECORD_KEYS: Final = {"role", "der_base64", "der_sha256"}
_CRL_RECORD_KEYS: Final = {"role", "distribution_uri", "der_base64", "der_sha256"}

_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_UTC_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z\Z", re.ASCII)
_BUNDLE_PROVENANCE = object()


class FH1ExternalAnchorRFC3161EvidenceV01Error(ValueError):
    """Raised when transaction evidence is not exact, bounded, or reproducible."""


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
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"{name} is not finite JSON") from exc
    if len(raw) > maximum:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"{name} exceeds its byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"duplicate JSON key {key!r}")
        value[key] = child
    return value


def _reject_json_constant(value: str) -> object:
    raise FH1ExternalAnchorRFC3161EvidenceV01Error(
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
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            f"{name} must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, FH1ExternalAnchorRFC3161EvidenceV01Error):
            raise
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"{name} is invalid JSON") from exc
    if type(value) is not dict:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"{name} root must be an exact object")
    if _canonical_json_bytes(value, maximum=maximum, name=name) != raw:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"{name} is not canonical JSON")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    if _SHA256.fullmatch(value) is None:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"{name} must be a lowercase SHA-256 digest")
    return value


def _timestamp(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    if _UTC_TIMESTAMP.fullmatch(value) is None:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"{name} is not canonical UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"{name} is not valid UTC") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != UTC.utcoffset(parsed):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"{name} is not UTC")
    return value


def _resign(payload: dict[str, Any]) -> bytes:
    body = dict(payload)
    body.pop("evidence_bundle_body_sha256", None)
    body_raw = _canonical_json_bytes(
        body,
        maximum=plan_anchor_v01.MAX_RFC3161_ANCHOR_EVIDENCE_BUNDLE_BYTES,
        name="RFC 3161 anchor-evidence bundle body",
    )
    result = dict(body)
    result["evidence_bundle_body_sha256"] = _sha256(body_raw)
    return _canonical_json_bytes(
        result,
        maximum=plan_anchor_v01.MAX_RFC3161_ANCHOR_EVIDENCE_BUNDLE_BYTES,
        name="RFC 3161 anchor-evidence bundle",
    )


def _validate_body_hash(payload: dict[str, Any]) -> None:
    observed = _digest(payload["evidence_bundle_body_sha256"], name="evidence-bundle body digest")
    body = dict(payload)
    del body["evidence_bundle_body_sha256"]
    expected = _sha256(
        _canonical_json_bytes(
            body,
            maximum=plan_anchor_v01.MAX_RFC3161_ANCHOR_EVIDENCE_BUNDLE_BYTES,
            name="RFC 3161 anchor-evidence bundle body",
        )
    )
    if observed != expected:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "RFC 3161 anchor-evidence bundle body self-hash differs"
        )


def _base64(raw: bytes, *, maximum: int, name: str) -> str:
    if type(raw) is not bytes:
        raise TypeError(f"{name} must have exact type bytes")
    if not raw or len(raw) > maximum:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"{name} is empty or exceeds its cap")
    return base64.b64encode(raw).decode("ascii")


def _decode_base64(value: object, *, maximum: int, name: str) -> bytes:
    if type(value) is not str:
        raise TypeError(f"{name} Base64 must have exact type str")
    maximum_encoded = 4 * ((maximum + 2) // 3)
    if not value or len(value) > maximum_encoded or len(value) % 4:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            f"{name} Base64 is empty or exceeds its encoded cap"
        )
    try:
        ascii_raw = value.encode("ascii", errors="strict")
        decoded = base64.b64decode(ascii_raw, validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            f"{name} is not strict padded Base64"
        ) from exc
    if not decoded or len(decoded) > maximum:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            f"{name} decoded bytes are empty or exceed their cap"
        )
    if base64.b64encode(decoded) != ascii_raw:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(f"{name} Base64 is not canonical")
    return decoded


def _certificate_fingerprints() -> tuple[str, ...]:
    return (
        plan_anchor_v01.GLOBALSIGN_SIGNER_CERTIFICATE_SHA256,
        *plan_anchor_v01.GLOBALSIGN_INTERMEDIATE_CERTIFICATE_SHA256,
        plan_anchor_v01.GLOBALSIGN_TRUST_ANCHOR_CERTIFICATE_SHA256,
    )


def _validate_x509_evidence_structure(
    certificate_der: tuple[bytes, ...], crl_der: tuple[bytes, ...]
) -> None:
    try:
        certificates = tuple(x509.load_der_x509_certificate(raw) for raw in certificate_der)
        crls = tuple(x509.load_der_x509_crl(raw) for raw in crl_der)
    except ValueError as exc:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "certificate or CRL evidence is not parseable DER"
        ) from exc
    if any(
        certificate.public_bytes(Encoding.DER) != raw
        for certificate, raw in zip(certificates, certificate_der, strict=True)
    ) or any(crl.public_bytes(Encoding.DER) != raw for crl, raw in zip(crls, crl_der, strict=True)):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "certificate or CRL evidence is not strict reproducible DER"
        )
    for position, (target, issuer, crl) in enumerate(
        zip(certificates[:3], certificates[1:], crls, strict=True)
    ):
        if target.issuer != issuer.subject or crl.issuer != issuer.subject:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"CRL {position} does not map to the registered certificate path"
            )
        try:
            subject_key_id = issuer.extensions.get_extension_for_class(
                x509.SubjectKeyIdentifier
            ).value.digest
            authority_key_id = crl.extensions.get_extension_for_class(
                x509.AuthorityKeyIdentifier
            ).value.key_identifier
        except x509.ExtensionNotFound as exc:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"CRL {position} lacks exact issuer-key mapping evidence"
            ) from exc
        if authority_key_id is None or authority_key_id != subject_key_id:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"CRL {position} authority key differs from its registered issuer"
            )
        if crl.next_update_utc is None:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"CRL {position} has no required nextUpdate"
            )
        try:
            crl.extensions.get_extension_for_class(x509.DeltaCRLIndicator)
        except x509.ExtensionNotFound:
            pass
        else:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"CRL {position} is a forbidden delta CRL"
            )
        try:
            issuing = crl.extensions.get_extension_for_class(x509.IssuingDistributionPoint).value
        except x509.ExtensionNotFound:
            issuing = None
        if issuing is not None and issuing.indirect_crl:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"CRL {position} is a forbidden indirect CRL"
            )


def _binary_parts(
    payload: Mapping[str, object],
) -> tuple[bytes, bytes, tuple[bytes, ...], tuple[bytes, ...], bytes]:
    request_der = _decode_base64(
        payload["timestamp_request_der_base64"],
        maximum=plan_anchor_v01.MAX_RFC3161_TIMESTAMP_REQUEST_DER_BYTES,
        name="timestamp request DER",
    )
    if _sha256(request_der) != _digest(
        payload["timestamp_request_der_sha256"], name="timestamp request DER digest"
    ):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "timestamp request DER digest differs from decoded bytes"
        )
    try:
        request_v01._parse_timestamp_request_der(request_der)
    except (TypeError, request_v01.FH1ExternalAnchorRFC3161RequestV01Error) as exc:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "timestamp request does not satisfy the registered DER profile"
        ) from exc

    response_bytes = _decode_base64(
        payload["timestamp_response_bytes_base64"],
        maximum=plan_anchor_v01.MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES,
        name="timestamp response bytes",
    )
    if _sha256(response_bytes) != _digest(
        payload["timestamp_response_bytes_sha256"], name="timestamp response digest"
    ):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "timestamp response digest differs from decoded bytes"
        )

    certificate_records = payload["certificate_chain"]
    if type(certificate_records) is not list or len(certificate_records) != len(CERTIFICATE_ROLES):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "certificate chain must contain the exact registered four roles"
        )
    certificate_der: list[bytes] = []
    for position, (record, role, expected_digest) in enumerate(
        zip(
            certificate_records,
            CERTIFICATE_ROLES,
            _certificate_fingerprints(),
            strict=True,
        )
    ):
        if type(record) is not dict or set(record) != _CERTIFICATE_RECORD_KEYS:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"certificate record {position} has an unexpected shape"
            )
        if record["role"] != role:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"certificate record {position} has an unexpected role"
            )
        raw = _decode_base64(
            record["der_base64"],
            maximum=plan_anchor_v01.MAX_RFC3161_CERTIFICATE_DER_BYTES,
            name=f"certificate {position} DER",
        )
        observed_digest = _digest(record["der_sha256"], name=f"certificate {position} digest")
        if _sha256(raw) != observed_digest or observed_digest != expected_digest:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"certificate {position} differs from the registered fingerprint"
            )
        certificate_der.append(raw)
    if sum(map(len, certificate_der)) > plan_anchor_v01.MAX_RFC3161_CERTIFICATE_CHAIN_DER_BYTES:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "certificate-chain DER exceeds its aggregate cap"
        )
    if len(set(map(_sha256, certificate_der))) != len(certificate_der):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error("certificate chain contains duplicates")

    crl_records = payload["crls"]
    if type(crl_records) is not list or len(crl_records) != len(CRL_ROLES):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "CRL evidence must contain the exact registered three roles"
        )
    crl_der: list[bytes] = []
    for position, (record, role, uri) in enumerate(
        zip(crl_records, CRL_ROLES, plan_anchor_v01.GLOBALSIGN_CRL_DISTRIBUTION_URIS, strict=True)
    ):
        if type(record) is not dict or set(record) != _CRL_RECORD_KEYS:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"CRL record {position} has an unexpected shape"
            )
        if record["role"] != role or record["distribution_uri"] != uri:
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"CRL record {position} has an unexpected role or acquisition URI"
            )
        raw = _decode_base64(
            record["der_base64"],
            maximum=plan_anchor_v01.MAX_RFC3161_CRL_DER_BYTES,
            name=f"CRL {position} DER",
        )
        if _sha256(raw) != _digest(record["der_sha256"], name=f"CRL {position} digest"):
            raise FH1ExternalAnchorRFC3161EvidenceV01Error(
                f"CRL {position} digest differs from decoded bytes"
            )
        crl_der.append(raw)
    if sum(map(len, crl_der)) > plan_anchor_v01.MAX_RFC3161_CRL_AGGREGATE_DER_BYTES:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error("CRL DER exceeds its aggregate cap")
    if len(set(map(_sha256, crl_der))) != len(crl_der):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error("CRL evidence contains duplicates")

    _validate_x509_evidence_structure(tuple(certificate_der), tuple(crl_der))

    profile_raw = _decode_base64(
        payload["validator_profile_base64"],
        maximum=plan_anchor_v01.MAX_RFC3161_VALIDATOR_PROFILE_BYTES,
        name="validator profile",
    )
    profile_digest = _digest(payload["validator_profile_sha256"], name="validator profile digest")
    if _sha256(profile_raw) != profile_digest:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "validator profile digest differs from decoded bytes"
        )
    try:
        plan_anchor_v01.load_fh1_rfc3161_validator_profile_v01(profile_raw)
    except (TypeError, plan_anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error) as exc:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "validator profile is not canonical registered-profile evidence"
        ) from exc

    return request_der, response_bytes, tuple(certificate_der), tuple(crl_der), profile_raw


def _validated_snapshot(
    raw: object,
) -> tuple[dict[str, Any], tuple[bytes, bytes, tuple[bytes, ...], tuple[bytes, ...], bytes]]:
    payload = _strict_json_object(
        raw,
        maximum=plan_anchor_v01.MAX_RFC3161_ANCHOR_EVIDENCE_BUNDLE_BYTES,
        name="RFC 3161 anchor-evidence bundle",
    )
    if set(payload) != _BUNDLE_KEYS:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "RFC 3161 anchor-evidence bundle has an unexpected key set"
        )
    if (
        payload["schema_version"]
        != plan_anchor_v01.RFC3161_ANCHOR_EVIDENCE_BUNDLE_V01_SCHEMA_VERSION
    ):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "RFC 3161 anchor-evidence bundle schema differs"
        )
    _validate_body_hash(payload)
    _digest(payload["request_envelope_file_sha256"], name="request envelope digest")
    _digest(payload["anchor_validation_policy_sha256"], name="anchor policy digest")
    _timestamp(payload["evidence_collected_at"], name="evidence collected time")
    binary = _binary_parts(payload)
    return payload, binary


def _validated_payload(raw: object) -> dict[str, Any]:
    return _validated_snapshot(raw)[0]


def _deep_freeze(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({str(key): _deep_freeze(child) for key, child in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(child) for child in value)
    return value


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1RFC3161UnvalidatedAnchorEvidenceBundleV01(_FactoryArtifact):
    """Factory-issued self-contained but not yet cryptographically validated evidence."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _bundle_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def bindings(self) -> Mapping[str, object]:
        return _deep_freeze(_bundle_payload(self))  # type: ignore[return-value]

    @property
    def binary_evidence(self) -> Mapping[str, object]:
        _, binary = _bundle_snapshot(self)
        request_der, response, certificates, crls, profile = binary
        return MappingProxyType(
            {
                "timestamp_request_der": request_der,
                "timestamp_response_bytes": response,
                "certificate_chain_der": certificates,
                "crl_der": crls,
                "validator_profile_bytes": profile,
            }
        )


def _bundle_snapshot(
    bundle: object,
) -> tuple[dict[str, Any], tuple[bytes, bytes, tuple[bytes, ...], tuple[bytes, ...], bytes]]:
    if type(bundle) is not FH1RFC3161UnvalidatedAnchorEvidenceBundleV01:
        raise TypeError("bundle must have exact type FH1RFC3161UnvalidatedAnchorEvidenceBundleV01")
    if getattr(bundle, "_provenance", None) is not _BUNDLE_PROVENANCE:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "RFC 3161 anchor-evidence bundle was not factory-issued"
        )
    raw = getattr(bundle, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "RFC 3161 anchor-evidence bundle sealed bytes are absent"
        )
    return _validated_snapshot(raw)


def _bundle_payload(bundle: object) -> dict[str, Any]:
    return _bundle_snapshot(bundle)[0]


def _issue_bundle(
    raw: bytes, *, already_validated: bool = False
) -> FH1RFC3161UnvalidatedAnchorEvidenceBundleV01:
    if not already_validated:
        _validated_snapshot(raw)
    bundle = object.__new__(FH1RFC3161UnvalidatedAnchorEvidenceBundleV01)
    object.__setattr__(bundle, "_canonical_bytes", bytes(raw))
    object.__setattr__(bundle, "_provenance", _BUNDLE_PROVENANCE)
    return bundle


def _context_snapshot(
    *,
    plan: plan_v02.FH1CadencePlanBundleV02,
    envelope: plan_anchor_v01.FH1RFC3161PlanAnchorRequestEnvelopeV01,
    policy: plan_anchor_v01.FH1RFC3161AnchorValidationPolicyV01,
    validator_profile: plan_anchor_v01.FH1RFC3161ValidatorProfileV01,
) -> tuple[bytes, bytes, bytes, bytes]:
    if type(plan) is not plan_v02.FH1CadencePlanBundleV02:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV02")
    if type(envelope) is not plan_anchor_v01.FH1RFC3161PlanAnchorRequestEnvelopeV01:
        raise TypeError("envelope must have exact type FH1RFC3161PlanAnchorRequestEnvelopeV01")
    if type(policy) is not plan_anchor_v01.FH1RFC3161AnchorValidationPolicyV01:
        raise TypeError("policy must have exact type FH1RFC3161AnchorValidationPolicyV01")
    if type(validator_profile) is not plan_anchor_v01.FH1RFC3161ValidatorProfileV01:
        raise TypeError("validator_profile must have exact type FH1RFC3161ValidatorProfileV01")
    try:
        envelope_raw = envelope.canonical_json_bytes()
        expected = plan_anchor_v01.validate_fh1_rfc3161_plan_anchor_request_envelope_v01(
            envelope_raw,
            plan=plan,
        )
        plan_raw = plan.manifest.canonical_json_bytes()
        policy_raw = policy.canonical_json_bytes()
        profile_raw = validator_profile.canonical_json_bytes()
        envelope_bindings = dict(expected.bindings)
        policy_bindings = dict(policy.bindings)
    except (
        plan_anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error,
        plan_v02.FH1CadencePlanV02Error,
    ) as exc:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "plan, request envelope, policy, or validator profile is not intact"
        ) from exc
    if envelope_bindings["anchor_validation_policy_sha256"] != _sha256(policy_raw):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "request envelope and supplied anchor policy differ"
        )
    if policy_bindings["validator_profile_sha256"] != _sha256(profile_raw):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "anchor policy and supplied validator profile differ"
        )
    return plan_raw, envelope_raw, policy_raw, profile_raw


def _certificate_records(certificate_chain_der: object) -> list[dict[str, str]]:
    if type(certificate_chain_der) is not tuple or len(certificate_chain_der) != len(
        CERTIFICATE_ROLES
    ):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "certificate_chain_der must be the exact four-item tuple"
        )
    records: list[dict[str, str]] = []
    for position, (raw, role) in enumerate(
        zip(certificate_chain_der, CERTIFICATE_ROLES, strict=True)
    ):
        encoded = _base64(
            raw,
            maximum=plan_anchor_v01.MAX_RFC3161_CERTIFICATE_DER_BYTES,
            name=f"certificate {position} DER",
        )
        records.append({"role": role, "der_base64": encoded, "der_sha256": _sha256(raw)})
    return records


def _crl_records(crl_der: object) -> list[dict[str, str]]:
    if type(crl_der) is not tuple or len(crl_der) != len(CRL_ROLES):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error("crl_der must be the exact three-item tuple")
    records: list[dict[str, str]] = []
    for position, (raw, role, uri) in enumerate(
        zip(crl_der, CRL_ROLES, plan_anchor_v01.GLOBALSIGN_CRL_DISTRIBUTION_URIS, strict=True)
    ):
        encoded = _base64(
            raw,
            maximum=plan_anchor_v01.MAX_RFC3161_CRL_DER_BYTES,
            name=f"CRL {position} DER",
        )
        records.append(
            {
                "role": role,
                "distribution_uri": uri,
                "der_base64": encoded,
                "der_sha256": _sha256(raw),
            }
        )
    return records


def build_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
    *,
    plan: plan_v02.FH1CadencePlanBundleV02,
    envelope: plan_anchor_v01.FH1RFC3161PlanAnchorRequestEnvelopeV01,
    policy: plan_anchor_v01.FH1RFC3161AnchorValidationPolicyV01,
    validator_profile: plan_anchor_v01.FH1RFC3161ValidatorProfileV01,
    timestamp_request: request_v01.FH1RFC3161UnvalidatedTimestampRequestV01,
    timestamp_response_bytes: bytes,
    certificate_chain_der: tuple[bytes, ...],
    crl_der: tuple[bytes, ...],
    evidence_collected_at: str,
) -> FH1RFC3161UnvalidatedAnchorEvidenceBundleV01:
    """Retain one exact transaction and offline trust-evidence set without validation."""

    plan_raw_before, envelope_raw_before, policy_raw_before, profile_raw_before = _context_snapshot(
        plan=plan,
        envelope=envelope,
        policy=policy,
        validator_profile=validator_profile,
    )
    if type(timestamp_request) is not request_v01.FH1RFC3161UnvalidatedTimestampRequestV01:
        raise TypeError(
            "timestamp_request must have exact type FH1RFC3161UnvalidatedTimestampRequestV01"
        )
    request_raw = timestamp_request.der_bytes
    try:
        request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
            request_raw,
            plan=plan,
            envelope=envelope,
            policy=policy,
        )
    except request_v01.FH1ExternalAnchorRFC3161RequestV01Error as exc:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "timestamp request does not reproduce the plan-envelope transaction"
        ) from exc
    response_b64 = _base64(
        timestamp_response_bytes,
        maximum=plan_anchor_v01.MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES,
        name="timestamp response bytes",
    )
    certificates = _certificate_records(certificate_chain_der)
    crls = _crl_records(crl_der)
    _timestamp(evidence_collected_at, name="evidence collected time")
    payload: dict[str, Any] = {
        "schema_version": plan_anchor_v01.RFC3161_ANCHOR_EVIDENCE_BUNDLE_V01_SCHEMA_VERSION,
        "request_envelope_file_sha256": _sha256(envelope_raw_before),
        "anchor_validation_policy_sha256": _sha256(policy_raw_before),
        "validator_profile_sha256": _sha256(profile_raw_before),
        "validator_profile_base64": _base64(
            profile_raw_before,
            maximum=plan_anchor_v01.MAX_RFC3161_VALIDATOR_PROFILE_BYTES,
            name="validator profile",
        ),
        "timestamp_request_der_base64": _base64(
            request_raw,
            maximum=plan_anchor_v01.MAX_RFC3161_TIMESTAMP_REQUEST_DER_BYTES,
            name="timestamp request DER",
        ),
        "timestamp_request_der_sha256": _sha256(request_raw),
        "timestamp_response_bytes_base64": response_b64,
        "timestamp_response_bytes_sha256": _sha256(timestamp_response_bytes),
        "certificate_chain": certificates,
        "crls": crls,
        "evidence_collected_at": evidence_collected_at,
    }
    raw = _resign(payload)
    _validated_snapshot(raw)
    bundle = _issue_bundle(raw, already_validated=True)
    plan_raw_after, envelope_raw_after, policy_raw_after, profile_raw_after = _context_snapshot(
        plan=plan,
        envelope=envelope,
        policy=policy,
        validator_profile=validator_profile,
    )
    if (
        plan_raw_after != plan_raw_before
        or envelope_raw_after != envelope_raw_before
        or policy_raw_after != policy_raw_before
        or profile_raw_after != profile_raw_before
        or timestamp_request.der_bytes != request_raw
    ):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "anchor evidence context changed during bundle construction"
        )
    return bundle


def load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
    raw: object,
    *,
    plan: plan_v02.FH1CadencePlanBundleV02,
    envelope: plan_anchor_v01.FH1RFC3161PlanAnchorRequestEnvelopeV01,
    policy: plan_anchor_v01.FH1RFC3161AnchorValidationPolicyV01,
) -> FH1RFC3161UnvalidatedAnchorEvidenceBundleV01:
    """Replay a bundle against exact plan evidence without validating its response."""

    if type(raw) is not bytes:
        raise TypeError("RFC 3161 anchor-evidence bundle bytes must have exact type bytes")
    payload, binary = _validated_snapshot(raw)
    request_der, _, _, _, profile_raw = binary
    try:
        profile = plan_anchor_v01.load_fh1_rfc3161_validator_profile_v01(profile_raw)
    except plan_anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error as exc:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "embedded validator profile cannot be replayed"
        ) from exc
    plan_raw_before, envelope_raw, policy_raw, checked_profile_raw = _context_snapshot(
        plan=plan,
        envelope=envelope,
        policy=policy,
        validator_profile=profile,
    )
    if payload["request_envelope_file_sha256"] != _sha256(envelope_raw):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "bundle request-envelope digest differs from the exact plan envelope"
        )
    if payload["anchor_validation_policy_sha256"] != _sha256(policy_raw):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "bundle policy digest differs from the exact plan policy"
        )
    if payload["validator_profile_sha256"] != _sha256(checked_profile_raw):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "bundle validator-profile digest differs from the plan-frozen profile"
        )
    try:
        request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
            request_der,
            plan=plan,
            envelope=envelope,
            policy=policy,
        )
    except request_v01.FH1ExternalAnchorRFC3161RequestV01Error as exc:
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "embedded timestamp request differs from the exact plan envelope"
        ) from exc
    bundle = _issue_bundle(raw, already_validated=True)
    plan_raw_after, envelope_raw_after, policy_raw_after, profile_raw_after = _context_snapshot(
        plan=plan,
        envelope=envelope,
        policy=policy,
        validator_profile=profile,
    )
    if (
        plan_raw_after != plan_raw_before
        or envelope_raw_after != envelope_raw
        or policy_raw_after != policy_raw
        or profile_raw_after != checked_profile_raw
    ):
        raise FH1ExternalAnchorRFC3161EvidenceV01Error(
            "anchor evidence context changed during bundle replay"
        )
    return bundle


__all__ = [
    "CERTIFICATE_ROLES",
    "CRL_ROLES",
    "FH1ExternalAnchorRFC3161EvidenceV01Error",
    "FH1RFC3161UnvalidatedAnchorEvidenceBundleV01",
    "INTERMEDIATE_ISSUER_CRL",
    "SIGNER_ISSUER",
    "SIGNER_ISSUER_CRL",
    "TIMESTAMPING_ROOT",
    "TIMESTAMP_ROOT_ISSUER_CRL",
    "TIMESTAMP_TOKEN_SIGNER",
    "TRUST_ANCHOR",
    "build_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01",
    "load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01",
]
