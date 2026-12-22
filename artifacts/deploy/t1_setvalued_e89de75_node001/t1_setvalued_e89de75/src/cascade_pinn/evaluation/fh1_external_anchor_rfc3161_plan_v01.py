"""Frozen RFC 3161 policy and request domain for an F-H1 v0.2 plan anchor.

This module is deliberately narrower than an external-anchor validator.  It
registers one independent public TSA profile, validates the canonical policy
artifact frozen by an exact factory-issued v0.2 cadence plan, and derives the
only message-imprint preimage that may be submitted for that plan.  It does not
send a request, parse a response, validate CMS, certificates, or revocation
evidence, and it cannot issue ``FH1-EXTERNAL-ANCHOR-VALIDATION-REPORT-v0.1``.

The registered profile is the GlobalSign public RFC 3161 code-signing service
observed under its 2025 R45 timestamping hierarchy.  The trust anchor and both
intermediate certificate fingerprints are fixed here; callers cannot select a
provider, root, algorithm, role, subject digest, or status.  A later validator
must still replay the full certificate chain, critical timestamping-only EKU,
ESSCertIDv2, nonce, one-second accuracy, offline CRLs, CMS signature, and all
temporal predicates before it may produce ``VALID``.

This is reproducibility infrastructure for prospective urban road-traffic data
ascertainment.  It establishes no source authorization, acquisition success,
traffic-event completeness, traffic-signal-control resilience, PINN skill, or
scientific result.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from typing import Any, Final

from . import fh1_cadence_plan_v02 as plan_v02

RFC3161_ANCHOR_POLICY_V01_SCHEMA_VERSION: Final = "FH1-RFC3161-ANCHOR-VALIDATION-POLICY-v0.1"
RFC3161_ANCHOR_REQUEST_ENVELOPE_V01_SCHEMA_VERSION: Final = (
    "FH1-RFC3161-ANCHOR-REQUEST-ENVELOPE-v0.1"
)
RFC3161_ANCHOR_EVIDENCE_BUNDLE_V01_SCHEMA_VERSION: Final = "FH1-RFC3161-ANCHOR-EVIDENCE-BUNDLE-v0.1"
RFC3161_VALIDATOR_PROFILE_V01_SCHEMA_VERSION: Final = "FH1-RFC3161-VALIDATOR-PROFILE-v0.1"
RFC3161_PROTOCOL_PROFILE: Final = "RFC3161-RFC5816"
RFC3161_PLAN_REQUEST_DOMAIN_SEPARATOR: Final = "FH1-RFC3161-PLAN-ANCHOR-v0.1"
RFC3161_NONCE_GENERATION_PROFILE: Final = "CSPRNG-16-OCTET-NONZERO-LEADING-MAGNITUDE"

RFC3161_VALIDATOR_IMPLEMENTATION_ID: Final = "CASCADE-PINN-FH1-RFC3161-VALIDATOR-v0.1"
RFC3161_CMS_VERIFICATION_BACKEND: Final = "OPENSSL-TS-VERIFY"
RFC3161_X509_CRL_VERIFICATION_BACKEND: Final = "CRYPTOGRAPHY-X509-CRL-STRICT-OFFLINE"
RFC3161_TRUST_MATERIAL_PROFILE: Final = "EVIDENCE-BUNDLE-PINNED-DER-ONLY"
RFC3161_MACHINE_RESULT_POLICY: Final = "PROFILE-BOUND-NO-CROSS-PROFILE-POOLING"
RFC3161_PROFILE_ASSERTION_SCOPE: Final = "DECLARED-IDENTITY-REQUIRES-RUNTIME-RECOMPUTATION"
RFC3161_SEMANTIC_PARSER_ID: Final = "CASCADE-PINN-STRICT-RFC3161-PARSER-v0.1"
RFC3161_REQUEST_ALGORITHM_PARAMETERS_PROFILE: Final = "SHA256-OID-WITH-EXPLICIT-NULL"
RFC3161_CMS_VERIFICATION_PROFILE: Final = "SIGNATURE-AND-CONTENT-STRICT-CROSSCHECK-v0.1"
RFC3161_RESPONSE_ENCODING_PROFILE: Final = "EXACT-CMS-BYTES-TSTINFO-STRICT-DER"
RFC3161_CERTIFICATE_PATH_PROFILE: Final = "FIXED-FOUR-CERTIFICATE-PATH-AT-GENTIME"
RFC3161_EMBEDDED_CERTIFICATE_PROFILE: Final = "PINNED-NONEMPTY-SUBSET-NO-EXTRAS"
RFC3161_BACKEND_EXECUTION_PROFILE: Final = "NO-SHELL-FIXED-ARGV-TIMEOUT-BOUNDED-OUTPUT"
ACCEPTED_PKI_STATUSES: Final = (0,)
MAXIMUM_GEN_TIME_FRACTIONAL_DIGITS: Final = 6

GLOBALSIGN_PROVIDER_PROFILE_ID: Final = "GLOBALSIGN-PUBLIC-RFC3161-R45-CODESIGN-2025"
GLOBALSIGN_ANCHOR_PROVIDER_ID: Final = "GLOBALSIGN_PUBLIC_RFC3161_R45_CODESIGN"
GLOBALSIGN_TIMESTAMP_SERVICE_URI: Final = "http://timestamp.globalsign.com/tsa/r6advanced1"
GLOBALSIGN_TSA_POLICY_OID: Final = "1.3.6.1.4.1.4146.2.3.2.2"

SHA256_NAME: Final = "SHA-256"
SHA256_OID: Final = "2.16.840.1.101.3.4.2.1"
SHA384_OID: Final = "2.16.840.1.101.3.4.2.2"
SHA384_WITH_RSA_OID: Final = "1.2.840.113549.1.1.12"

# Complete DER-certificate SHA-256 fingerprints, lowercase without separators.
# The two intermediates are ordered from the plan-token signer issuer toward the
# self-signed trust anchor.  Certificate rotation requires a new explicit policy
# artifact; this profile never silently widens its signer or issuer set.
GLOBALSIGN_SIGNER_CERTIFICATE_SHA256: Final = (
    "832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551"
)
GLOBALSIGN_INTERMEDIATE_CERTIFICATE_SHA256: Final = (
    "52373a21b95b5e6de12a2bcf0ffb7d6a633b4caad725f64f6236fbe989dbc29e",
    "6afbc07c724c6f75c7743392f32bf5780bd5dd39268544d4882e7aec1add0282",
)
GLOBALSIGN_TRUST_ANCHOR_CERTIFICATE_SHA256: Final = (
    "2cabeafe37d06ca22aba7391c0033d25982952c453647349763a3ab5ad6ccf69"
)
GLOBALSIGN_CRL_DISTRIBUTION_URIS: Final = (
    "http://crl.globalsign.com/gsoffliner45timestampca2025.crl",
    "http://crl.globalsign.com/timestamprootr45.crl",
    "http://crl.globalsign.com/root-r6.crl",
)

OFFLINE_FULL_CHAIN_CRL_AT_GENERATION_TIME: Final = "OFFLINE_FULL_CHAIN_CRL_AT_GENERATION_TIME"
PLAN_MANIFEST: Final = "PLAN_MANIFEST"
MINIMUM_NONCE_OCTETS: Final = 16
MAXIMUM_NONCE_OCTETS: Final = 16
MAXIMUM_ACCURACY_MICROSECONDS: Final = 1_000_000
MINIMUM_PLAN_ANCHOR_LEAD_MICROSECONDS: Final = 60_000_000

MAX_RFC3161_ANCHOR_POLICY_BYTES: Final = 16 * 1024
MAX_RFC3161_VALIDATOR_PROFILE_BYTES: Final = 16 * 1024
MAX_RFC3161_REQUEST_ENVELOPE_BYTES: Final = 4 * 1024
MAX_RFC3161_TIMESTAMP_REQUEST_DER_BYTES: Final = 16 * 1024
MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES: Final = 256 * 1024
MAX_RFC3161_CERTIFICATE_COUNT: Final = 4
MAX_RFC3161_CERTIFICATE_DER_BYTES: Final = 64 * 1024
MAX_RFC3161_CERTIFICATE_CHAIN_DER_BYTES: Final = 256 * 1024
MAX_RFC3161_CRL_COUNT: Final = 3
MAX_RFC3161_CRL_DER_BYTES: Final = 512 * 1024
MAX_RFC3161_CRL_AGGREGATE_DER_BYTES: Final = 3 * 512 * 1024
MAX_RFC3161_ANCHOR_EVIDENCE_BUNDLE_BYTES: Final = 4 * 1024 * 1024

_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_UTC_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z\Z", re.ASCII)
_POLICY_PROVENANCE = object()
_VALIDATOR_PROFILE_PROVENANCE = object()
_ENVELOPE_PROVENANCE = object()

_VALIDATOR_PROFILE_KEYS: Final = {
    "schema_version",
    "validator_implementation_id",
    "cms_verification_backend",
    "x509_crl_verification_backend",
    "trust_material_profile",
    "network_retrieval_during_validation",
    "machine_result_policy",
    "profile_assertion_scope",
    "semantic_parser_id",
    "request_algorithm_parameters_profile",
    "accepted_pki_statuses",
    "require_tst_info_accuracy",
    "maximum_gen_time_fractional_digits",
    "cms_verification_profile",
    "response_encoding_profile",
    "certificate_path_profile",
    "embedded_certificate_profile",
    "revocation_profile",
    "backend_execution_profile",
    "validator_source_file_sha256",
    "validator_release_manifest_file_sha256",
    "portable_runtime_lock_file_sha256",
    "openssl_runtime_manifest_file_sha256",
    "openssl_executable_file_sha256",
    "openssl_config_file_sha256",
    "openssl_version",
    "cryptography_version",
    "python_version",
    "validator_profile_body_sha256",
}

_POLICY_KEYS: Final = {
    "schema_version",
    "provider_profile_id",
    "anchor_provider_id",
    "protocol_profile",
    "timestamp_service_uri",
    "tsa_policy_oid",
    "message_imprint_algorithm",
    "message_imprint_algorithm_oid",
    "cms_digest_algorithm_oid",
    "cms_signature_algorithm_oid",
    "signer_certificate_sha256",
    "intermediate_certificate_sha256",
    "trust_anchor_certificate_sha256",
    "revocation_profile",
    "crl_distribution_uris",
    "require_nonce",
    "nonce_generation_profile",
    "minimum_nonce_octets",
    "maximum_nonce_octets",
    "cert_req",
    "require_ess_cert_id_v2",
    "require_exclusive_timestamping_eku",
    "maximum_accuracy_microseconds",
    "minimum_plan_anchor_lead_microseconds",
    "maximum_timestamp_request_der_bytes",
    "maximum_timestamp_response_bytes",
    "maximum_certificate_count",
    "maximum_certificate_der_bytes",
    "maximum_certificate_chain_der_bytes",
    "maximum_crl_count",
    "maximum_crl_der_bytes",
    "maximum_crl_aggregate_der_bytes",
    "maximum_anchor_evidence_bundle_bytes",
    "request_envelope_schema_version",
    "evidence_bundle_schema_version",
    "validation_report_schema_version",
    "validator_profile_schema_version",
    "validator_profile_sha256",
    "anchor_policy_body_sha256",
}
_ENVELOPE_KEYS: Final = {
    "schema_version",
    "request_domain_separator",
    "anchor_role",
    "subject_schema_version",
    "subject_file_sha256",
    "anchor_validation_policy_sha256",
    "corpus_cut_at",
    "request_envelope_body_sha256",
}


class FH1ExternalAnchorRFC3161PlanV01Error(ValueError):
    """Raised when the registered policy or plan request cannot be reproduced."""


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
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} is not finite JSON") from exc
    if len(raw) > maximum:
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} exceeds its byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise FH1ExternalAnchorRFC3161PlanV01Error(f"duplicate JSON key {key!r}")
        value[key] = child
    return value


def _reject_json_constant(value: str) -> object:
    raise FH1ExternalAnchorRFC3161PlanV01Error(f"non-finite JSON constant {value!r} is forbidden")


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
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            f"{name} must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, FH1ExternalAnchorRFC3161PlanV01Error):
            raise
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} is invalid JSON") from exc
    if type(value) is not dict:
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} root must be an exact object")
    if _canonical_json_bytes(value, maximum=maximum, name=name) != raw:
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} is not canonical JSON")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    if _SHA256.fullmatch(value) is None:
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} must be a lowercase SHA-256 digest")
    return value


def _exact_int(value: object, *, expected: int, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must have exact type int")
    if value != expected:
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} differs from the registered profile")
    return value


def _exact_text(value: object, *, expected: str, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    if value != expected:
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} differs from the registered profile")
    return value


def _exact_bool(value: object, *, expected: bool, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must have exact type bool")
    if value is not expected:
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} differs from the registered profile")
    return value


def _timestamp(value: object, *, name: str) -> datetime:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    if _UTC_TIMESTAMP.fullmatch(value) is None:
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} is not canonical UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} is not valid UTC") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != UTC.utcoffset(parsed):
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} is not UTC")
    return parsed


def _bounded_ascii_text(value: object, *, name: str, maximum_bytes: int = 256) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    try:
        raw = value.encode("ascii", errors="strict")
    except UnicodeEncodeError as exc:
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} must be ASCII") from exc
    if not raw or len(raw) > maximum_bytes or any(byte < 0x20 or byte > 0x7E for byte in raw):
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} must be bounded printable ASCII")
    return value


def _resign(payload: dict[str, Any], *, body_field: str, maximum: int, name: str) -> bytes:
    body = dict(payload)
    body.pop(body_field, None)
    body_bytes = _canonical_json_bytes(body, maximum=maximum, name=f"{name} body")
    result = dict(body)
    result[body_field] = _sha256(body_bytes)
    return _canonical_json_bytes(result, maximum=maximum, name=name)


def _validate_body_hash(
    payload: dict[str, Any], *, body_field: str, maximum: int, name: str
) -> None:
    observed = _digest(payload[body_field], name=f"{name} body digest")
    body = dict(payload)
    del body[body_field]
    expected = _sha256(_canonical_json_bytes(body, maximum=maximum, name=f"{name} body"))
    if observed != expected:
        raise FH1ExternalAnchorRFC3161PlanV01Error(f"{name} body self-hash differs")


def _validated_policy_payload(raw: object) -> dict[str, Any]:
    payload = _strict_json_object(
        raw,
        maximum=MAX_RFC3161_ANCHOR_POLICY_BYTES,
        name="RFC 3161 anchor-validation policy",
    )
    if set(payload) != _POLICY_KEYS:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "RFC 3161 anchor-validation policy has an unexpected key set"
        )

    fixed_text = {
        "schema_version": RFC3161_ANCHOR_POLICY_V01_SCHEMA_VERSION,
        "provider_profile_id": GLOBALSIGN_PROVIDER_PROFILE_ID,
        "anchor_provider_id": GLOBALSIGN_ANCHOR_PROVIDER_ID,
        "protocol_profile": RFC3161_PROTOCOL_PROFILE,
        "timestamp_service_uri": GLOBALSIGN_TIMESTAMP_SERVICE_URI,
        "tsa_policy_oid": GLOBALSIGN_TSA_POLICY_OID,
        "message_imprint_algorithm": SHA256_NAME,
        "message_imprint_algorithm_oid": SHA256_OID,
        "cms_digest_algorithm_oid": SHA384_OID,
        "cms_signature_algorithm_oid": SHA384_WITH_RSA_OID,
        "signer_certificate_sha256": GLOBALSIGN_SIGNER_CERTIFICATE_SHA256,
        "trust_anchor_certificate_sha256": GLOBALSIGN_TRUST_ANCHOR_CERTIFICATE_SHA256,
        "revocation_profile": OFFLINE_FULL_CHAIN_CRL_AT_GENERATION_TIME,
        "nonce_generation_profile": RFC3161_NONCE_GENERATION_PROFILE,
        "request_envelope_schema_version": (RFC3161_ANCHOR_REQUEST_ENVELOPE_V01_SCHEMA_VERSION),
        "evidence_bundle_schema_version": RFC3161_ANCHOR_EVIDENCE_BUNDLE_V01_SCHEMA_VERSION,
        "validation_report_schema_version": (
            plan_v02.EXTERNAL_ANCHOR_VALIDATION_REPORT_V01_SCHEMA_VERSION
        ),
        "validator_profile_schema_version": RFC3161_VALIDATOR_PROFILE_V01_SCHEMA_VERSION,
    }
    for field, expected in fixed_text.items():
        _exact_text(payload[field], expected=expected, name=field)

    intermediates = payload["intermediate_certificate_sha256"]
    if type(intermediates) is not list:
        raise TypeError("intermediate_certificate_sha256 must have exact type list")
    if tuple(intermediates) != GLOBALSIGN_INTERMEDIATE_CERTIFICATE_SHA256:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "intermediate certificate fingerprints differ from the registered profile"
        )
    for position, digest in enumerate(intermediates):
        _digest(digest, name=f"intermediate certificate digest {position}")

    crl_uris = payload["crl_distribution_uris"]
    if type(crl_uris) is not list:
        raise TypeError("crl_distribution_uris must have exact type list")
    if tuple(crl_uris) != GLOBALSIGN_CRL_DISTRIBUTION_URIS:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "CRL distribution URIs differ from the registered profile"
        )
    for position, uri in enumerate(crl_uris):
        if type(uri) is not str:
            raise TypeError(f"CRL distribution URI {position} must have exact type str")

    _exact_bool(payload["require_nonce"], expected=True, name="require_nonce")
    _exact_bool(payload["cert_req"], expected=True, name="cert_req")
    _exact_bool(
        payload["require_ess_cert_id_v2"],
        expected=True,
        name="require_ess_cert_id_v2",
    )
    _exact_bool(
        payload["require_exclusive_timestamping_eku"],
        expected=True,
        name="require_exclusive_timestamping_eku",
    )
    _exact_int(
        payload["minimum_nonce_octets"],
        expected=MINIMUM_NONCE_OCTETS,
        name="minimum_nonce_octets",
    )
    _exact_int(
        payload["maximum_nonce_octets"],
        expected=MAXIMUM_NONCE_OCTETS,
        name="maximum_nonce_octets",
    )
    _exact_int(
        payload["maximum_accuracy_microseconds"],
        expected=MAXIMUM_ACCURACY_MICROSECONDS,
        name="maximum_accuracy_microseconds",
    )
    _exact_int(
        payload["minimum_plan_anchor_lead_microseconds"],
        expected=MINIMUM_PLAN_ANCHOR_LEAD_MICROSECONDS,
        name="minimum_plan_anchor_lead_microseconds",
    )
    resource_bounds = {
        "maximum_timestamp_request_der_bytes": MAX_RFC3161_TIMESTAMP_REQUEST_DER_BYTES,
        "maximum_timestamp_response_bytes": MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES,
        "maximum_certificate_count": MAX_RFC3161_CERTIFICATE_COUNT,
        "maximum_certificate_der_bytes": MAX_RFC3161_CERTIFICATE_DER_BYTES,
        "maximum_certificate_chain_der_bytes": MAX_RFC3161_CERTIFICATE_CHAIN_DER_BYTES,
        "maximum_crl_count": MAX_RFC3161_CRL_COUNT,
        "maximum_crl_der_bytes": MAX_RFC3161_CRL_DER_BYTES,
        "maximum_crl_aggregate_der_bytes": MAX_RFC3161_CRL_AGGREGATE_DER_BYTES,
        "maximum_anchor_evidence_bundle_bytes": (MAX_RFC3161_ANCHOR_EVIDENCE_BUNDLE_BYTES),
    }
    for field, expected in resource_bounds.items():
        _exact_int(payload[field], expected=expected, name=field)
    _digest(payload["validator_profile_sha256"], name="validator profile digest")
    _validate_body_hash(
        payload,
        body_field="anchor_policy_body_sha256",
        maximum=MAX_RFC3161_ANCHOR_POLICY_BYTES,
        name="RFC 3161 anchor-validation policy",
    )
    return payload


def _validated_validator_profile_payload(raw: object) -> dict[str, Any]:
    payload = _strict_json_object(
        raw,
        maximum=MAX_RFC3161_VALIDATOR_PROFILE_BYTES,
        name="RFC 3161 validator profile",
    )
    if set(payload) != _VALIDATOR_PROFILE_KEYS:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "RFC 3161 validator profile has an unexpected key set"
        )
    fixed_text = {
        "schema_version": RFC3161_VALIDATOR_PROFILE_V01_SCHEMA_VERSION,
        "validator_implementation_id": RFC3161_VALIDATOR_IMPLEMENTATION_ID,
        "cms_verification_backend": RFC3161_CMS_VERIFICATION_BACKEND,
        "x509_crl_verification_backend": RFC3161_X509_CRL_VERIFICATION_BACKEND,
        "trust_material_profile": RFC3161_TRUST_MATERIAL_PROFILE,
        "machine_result_policy": RFC3161_MACHINE_RESULT_POLICY,
        "profile_assertion_scope": RFC3161_PROFILE_ASSERTION_SCOPE,
        "semantic_parser_id": RFC3161_SEMANTIC_PARSER_ID,
        "request_algorithm_parameters_profile": (RFC3161_REQUEST_ALGORITHM_PARAMETERS_PROFILE),
        "cms_verification_profile": RFC3161_CMS_VERIFICATION_PROFILE,
        "response_encoding_profile": RFC3161_RESPONSE_ENCODING_PROFILE,
        "certificate_path_profile": RFC3161_CERTIFICATE_PATH_PROFILE,
        "embedded_certificate_profile": RFC3161_EMBEDDED_CERTIFICATE_PROFILE,
        "revocation_profile": OFFLINE_FULL_CHAIN_CRL_AT_GENERATION_TIME,
        "backend_execution_profile": RFC3161_BACKEND_EXECUTION_PROFILE,
    }
    for field, expected in fixed_text.items():
        _exact_text(payload[field], expected=expected, name=field)
    _exact_bool(
        payload["network_retrieval_during_validation"],
        expected=False,
        name="network_retrieval_during_validation",
    )
    accepted_statuses = payload["accepted_pki_statuses"]
    if type(accepted_statuses) is not list or tuple(accepted_statuses) != ACCEPTED_PKI_STATUSES:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "accepted_pki_statuses differ from the registered profile"
        )
    for position, status in enumerate(accepted_statuses):
        _exact_int(status, expected=ACCEPTED_PKI_STATUSES[position], name=f"PKI status {position}")
    _exact_bool(
        payload["require_tst_info_accuracy"],
        expected=True,
        name="require_tst_info_accuracy",
    )
    _exact_int(
        payload["maximum_gen_time_fractional_digits"],
        expected=MAXIMUM_GEN_TIME_FRACTIONAL_DIGITS,
        name="maximum_gen_time_fractional_digits",
    )
    for field in (
        "validator_source_file_sha256",
        "validator_release_manifest_file_sha256",
        "portable_runtime_lock_file_sha256",
        "openssl_runtime_manifest_file_sha256",
        "openssl_executable_file_sha256",
        "openssl_config_file_sha256",
    ):
        _digest(payload[field], name=field)
    for field in ("openssl_version", "cryptography_version", "python_version"):
        _bounded_ascii_text(payload[field], name=field)
    _validate_body_hash(
        payload,
        body_field="validator_profile_body_sha256",
        maximum=MAX_RFC3161_VALIDATOR_PROFILE_BYTES,
        name="RFC 3161 validator profile",
    )
    return payload


def _validated_envelope_payload(raw: object) -> dict[str, Any]:
    payload = _strict_json_object(
        raw,
        maximum=MAX_RFC3161_REQUEST_ENVELOPE_BYTES,
        name="RFC 3161 plan-anchor request envelope",
    )
    if set(payload) != _ENVELOPE_KEYS:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "RFC 3161 plan-anchor request envelope has an unexpected key set"
        )
    _exact_text(
        payload["schema_version"],
        expected=RFC3161_ANCHOR_REQUEST_ENVELOPE_V01_SCHEMA_VERSION,
        name="request envelope schema_version",
    )
    _exact_text(
        payload["request_domain_separator"],
        expected=RFC3161_PLAN_REQUEST_DOMAIN_SEPARATOR,
        name="request_domain_separator",
    )
    _exact_text(payload["anchor_role"], expected=PLAN_MANIFEST, name="anchor_role")
    _exact_text(
        payload["subject_schema_version"],
        expected=plan_v02.CADENCE_PLAN_MANIFEST_V02_SCHEMA_VERSION,
        name="subject_schema_version",
    )
    _digest(payload["subject_file_sha256"], name="plan subject complete-file digest")
    _digest(payload["anchor_validation_policy_sha256"], name="anchor policy digest")
    if payload["corpus_cut_at"] is not None:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "a plan-anchor request must have null corpus_cut_at"
        )
    _validate_body_hash(
        payload,
        body_field="request_envelope_body_sha256",
        maximum=MAX_RFC3161_REQUEST_ENVELOPE_BYTES,
        name="RFC 3161 plan-anchor request envelope",
    )
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1RFC3161AnchorValidationPolicyV01(_FactoryArtifact):
    """Factory-issued registered GlobalSign RFC 3161 validation policy."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _policy_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def bindings(self) -> MappingProxyType[str, object]:
        return MappingProxyType(
            {
                key: tuple(value) if type(value) is list else value
                for key, value in _policy_payload(self).items()
            }
        )


class FH1RFC3161ValidatorProfileV01(_FactoryArtifact):
    """Factory-issued declared identity requiring later runtime recomputation."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _validator_profile_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def bindings(self) -> MappingProxyType[str, object]:
        return MappingProxyType(
            {
                key: tuple(value) if type(value) is list else value
                for key, value in _validator_profile_payload(self).items()
            }
        )


class FH1RFC3161PlanAnchorRequestEnvelopeV01(_FactoryArtifact):
    """Factory-issued canonical message-imprint preimage for one exact plan."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _envelope_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def message_imprint_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def bindings(self) -> MappingProxyType[str, object]:
        return MappingProxyType(dict(_envelope_payload(self)))


def _policy_payload(policy: object) -> dict[str, Any]:
    if type(policy) is not FH1RFC3161AnchorValidationPolicyV01:
        raise TypeError("policy must have exact type FH1RFC3161AnchorValidationPolicyV01")
    if getattr(policy, "_provenance", None) is not _POLICY_PROVENANCE:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "RFC 3161 anchor-validation policy was not factory-issued"
        )
    raw = getattr(policy, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "RFC 3161 anchor-validation policy sealed bytes are absent"
        )
    return _validated_policy_payload(raw)


def _envelope_payload(envelope: object) -> dict[str, Any]:
    if type(envelope) is not FH1RFC3161PlanAnchorRequestEnvelopeV01:
        raise TypeError("envelope must have exact type FH1RFC3161PlanAnchorRequestEnvelopeV01")
    if getattr(envelope, "_provenance", None) is not _ENVELOPE_PROVENANCE:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "RFC 3161 plan-anchor request envelope was not factory-issued"
        )
    raw = getattr(envelope, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "RFC 3161 plan-anchor request envelope sealed bytes are absent"
        )
    return _validated_envelope_payload(raw)


def _validator_profile_payload(profile: object) -> dict[str, Any]:
    if type(profile) is not FH1RFC3161ValidatorProfileV01:
        raise TypeError("profile must have exact type FH1RFC3161ValidatorProfileV01")
    if getattr(profile, "_provenance", None) is not _VALIDATOR_PROFILE_PROVENANCE:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "RFC 3161 validator profile was not factory-issued"
        )
    raw = getattr(profile, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "RFC 3161 validator profile sealed bytes are absent"
        )
    return _validated_validator_profile_payload(raw)


def _issue_policy(raw: bytes) -> FH1RFC3161AnchorValidationPolicyV01:
    _validated_policy_payload(raw)
    policy = object.__new__(FH1RFC3161AnchorValidationPolicyV01)
    object.__setattr__(policy, "_canonical_bytes", bytes(raw))
    object.__setattr__(policy, "_provenance", _POLICY_PROVENANCE)
    _policy_payload(policy)
    return policy


def _issue_envelope(raw: bytes) -> FH1RFC3161PlanAnchorRequestEnvelopeV01:
    _validated_envelope_payload(raw)
    envelope = object.__new__(FH1RFC3161PlanAnchorRequestEnvelopeV01)
    object.__setattr__(envelope, "_canonical_bytes", bytes(raw))
    object.__setattr__(envelope, "_provenance", _ENVELOPE_PROVENANCE)
    _envelope_payload(envelope)
    return envelope


def _issue_validator_profile(raw: bytes) -> FH1RFC3161ValidatorProfileV01:
    _validated_validator_profile_payload(raw)
    profile = object.__new__(FH1RFC3161ValidatorProfileV01)
    object.__setattr__(profile, "_canonical_bytes", bytes(raw))
    object.__setattr__(profile, "_provenance", _VALIDATOR_PROFILE_PROVENANCE)
    _validator_profile_payload(profile)
    return profile


def build_fh1_rfc3161_validator_profile_v01(
    *,
    validator_source_file_sha256: str,
    validator_release_manifest_file_sha256: str,
    portable_runtime_lock_file_sha256: str,
    openssl_runtime_manifest_file_sha256: str,
    openssl_executable_file_sha256: str,
    openssl_config_file_sha256: str,
    openssl_version: str,
    cryptography_version: str,
    python_version: str,
) -> FH1RFC3161ValidatorProfileV01:
    """Build a canonical identity for one exact offline validation runtime."""

    payload: dict[str, Any] = {
        "schema_version": RFC3161_VALIDATOR_PROFILE_V01_SCHEMA_VERSION,
        "validator_implementation_id": RFC3161_VALIDATOR_IMPLEMENTATION_ID,
        "cms_verification_backend": RFC3161_CMS_VERIFICATION_BACKEND,
        "x509_crl_verification_backend": RFC3161_X509_CRL_VERIFICATION_BACKEND,
        "trust_material_profile": RFC3161_TRUST_MATERIAL_PROFILE,
        "network_retrieval_during_validation": False,
        "machine_result_policy": RFC3161_MACHINE_RESULT_POLICY,
        "profile_assertion_scope": RFC3161_PROFILE_ASSERTION_SCOPE,
        "semantic_parser_id": RFC3161_SEMANTIC_PARSER_ID,
        "request_algorithm_parameters_profile": (RFC3161_REQUEST_ALGORITHM_PARAMETERS_PROFILE),
        "accepted_pki_statuses": list(ACCEPTED_PKI_STATUSES),
        "require_tst_info_accuracy": True,
        "maximum_gen_time_fractional_digits": MAXIMUM_GEN_TIME_FRACTIONAL_DIGITS,
        "cms_verification_profile": RFC3161_CMS_VERIFICATION_PROFILE,
        "response_encoding_profile": RFC3161_RESPONSE_ENCODING_PROFILE,
        "certificate_path_profile": RFC3161_CERTIFICATE_PATH_PROFILE,
        "embedded_certificate_profile": RFC3161_EMBEDDED_CERTIFICATE_PROFILE,
        "revocation_profile": OFFLINE_FULL_CHAIN_CRL_AT_GENERATION_TIME,
        "backend_execution_profile": RFC3161_BACKEND_EXECUTION_PROFILE,
        "validator_source_file_sha256": _digest(
            validator_source_file_sha256, name="validator_source_file_sha256"
        ),
        "validator_release_manifest_file_sha256": _digest(
            validator_release_manifest_file_sha256,
            name="validator_release_manifest_file_sha256",
        ),
        "portable_runtime_lock_file_sha256": _digest(
            portable_runtime_lock_file_sha256,
            name="portable_runtime_lock_file_sha256",
        ),
        "openssl_runtime_manifest_file_sha256": _digest(
            openssl_runtime_manifest_file_sha256,
            name="openssl_runtime_manifest_file_sha256",
        ),
        "openssl_executable_file_sha256": _digest(
            openssl_executable_file_sha256,
            name="openssl_executable_file_sha256",
        ),
        "openssl_config_file_sha256": _digest(
            openssl_config_file_sha256, name="openssl_config_file_sha256"
        ),
        "openssl_version": _bounded_ascii_text(openssl_version, name="openssl_version"),
        "cryptography_version": _bounded_ascii_text(
            cryptography_version, name="cryptography_version"
        ),
        "python_version": _bounded_ascii_text(python_version, name="python_version"),
    }
    raw = _resign(
        payload,
        body_field="validator_profile_body_sha256",
        maximum=MAX_RFC3161_VALIDATOR_PROFILE_BYTES,
        name="RFC 3161 validator profile",
    )
    return _issue_validator_profile(raw)


def load_fh1_rfc3161_validator_profile_v01(raw: object) -> FH1RFC3161ValidatorProfileV01:
    """Load an exact canonical validator profile without asserting runtime presence."""

    if type(raw) is not bytes:
        raise TypeError("RFC 3161 validator profile bytes must have exact type bytes")
    return _issue_validator_profile(raw)


def build_fh1_rfc3161_anchor_validation_policy_v01(
    *, validator_profile: FH1RFC3161ValidatorProfileV01
) -> FH1RFC3161AnchorValidationPolicyV01:
    """Build the registered policy around one exact canonical validator profile."""

    checked_validator = _validator_profile_payload(validator_profile)
    validator_raw = validator_profile.canonical_json_bytes()
    payload: dict[str, Any] = {
        "schema_version": RFC3161_ANCHOR_POLICY_V01_SCHEMA_VERSION,
        "provider_profile_id": GLOBALSIGN_PROVIDER_PROFILE_ID,
        "anchor_provider_id": GLOBALSIGN_ANCHOR_PROVIDER_ID,
        "protocol_profile": RFC3161_PROTOCOL_PROFILE,
        "timestamp_service_uri": GLOBALSIGN_TIMESTAMP_SERVICE_URI,
        "tsa_policy_oid": GLOBALSIGN_TSA_POLICY_OID,
        "message_imprint_algorithm": SHA256_NAME,
        "message_imprint_algorithm_oid": SHA256_OID,
        "cms_digest_algorithm_oid": SHA384_OID,
        "cms_signature_algorithm_oid": SHA384_WITH_RSA_OID,
        "signer_certificate_sha256": GLOBALSIGN_SIGNER_CERTIFICATE_SHA256,
        "intermediate_certificate_sha256": list(GLOBALSIGN_INTERMEDIATE_CERTIFICATE_SHA256),
        "trust_anchor_certificate_sha256": (GLOBALSIGN_TRUST_ANCHOR_CERTIFICATE_SHA256),
        "revocation_profile": OFFLINE_FULL_CHAIN_CRL_AT_GENERATION_TIME,
        "crl_distribution_uris": list(GLOBALSIGN_CRL_DISTRIBUTION_URIS),
        "require_nonce": True,
        "nonce_generation_profile": RFC3161_NONCE_GENERATION_PROFILE,
        "minimum_nonce_octets": MINIMUM_NONCE_OCTETS,
        "maximum_nonce_octets": MAXIMUM_NONCE_OCTETS,
        "cert_req": True,
        "require_ess_cert_id_v2": True,
        "require_exclusive_timestamping_eku": True,
        "maximum_accuracy_microseconds": MAXIMUM_ACCURACY_MICROSECONDS,
        "minimum_plan_anchor_lead_microseconds": (MINIMUM_PLAN_ANCHOR_LEAD_MICROSECONDS),
        "maximum_timestamp_request_der_bytes": MAX_RFC3161_TIMESTAMP_REQUEST_DER_BYTES,
        "maximum_timestamp_response_bytes": MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES,
        "maximum_certificate_count": MAX_RFC3161_CERTIFICATE_COUNT,
        "maximum_certificate_der_bytes": MAX_RFC3161_CERTIFICATE_DER_BYTES,
        "maximum_certificate_chain_der_bytes": MAX_RFC3161_CERTIFICATE_CHAIN_DER_BYTES,
        "maximum_crl_count": MAX_RFC3161_CRL_COUNT,
        "maximum_crl_der_bytes": MAX_RFC3161_CRL_DER_BYTES,
        "maximum_crl_aggregate_der_bytes": MAX_RFC3161_CRL_AGGREGATE_DER_BYTES,
        "maximum_anchor_evidence_bundle_bytes": (MAX_RFC3161_ANCHOR_EVIDENCE_BUNDLE_BYTES),
        "request_envelope_schema_version": (RFC3161_ANCHOR_REQUEST_ENVELOPE_V01_SCHEMA_VERSION),
        "evidence_bundle_schema_version": (RFC3161_ANCHOR_EVIDENCE_BUNDLE_V01_SCHEMA_VERSION),
        "validation_report_schema_version": (
            plan_v02.EXTERNAL_ANCHOR_VALIDATION_REPORT_V01_SCHEMA_VERSION
        ),
        "validator_profile_schema_version": checked_validator["schema_version"],
        "validator_profile_sha256": _sha256(validator_raw),
    }
    raw = _resign(
        payload,
        body_field="anchor_policy_body_sha256",
        maximum=MAX_RFC3161_ANCHOR_POLICY_BYTES,
        name="RFC 3161 anchor-validation policy",
    )
    return _issue_policy(raw)


def load_fh1_rfc3161_anchor_validation_policy_v01(
    raw: object,
) -> FH1RFC3161AnchorValidationPolicyV01:
    """Load an exact registered policy without validating a plan or token."""

    if type(raw) is not bytes:
        raise TypeError("RFC 3161 anchor-validation policy bytes must have exact type bytes")
    return _issue_policy(raw)


def load_fh1_rfc3161_plan_anchor_request_envelope_v01(
    raw: object,
) -> FH1RFC3161PlanAnchorRequestEnvelopeV01:
    """Load an envelope structurally without validating its referenced plan."""

    if type(raw) is not bytes:
        raise TypeError("RFC 3161 plan-anchor request envelope bytes must have exact type bytes")
    return _issue_envelope(raw)


def derive_fh1_rfc3161_plan_anchor_request_envelope_v01(
    plan: plan_v02.FH1CadencePlanBundleV02,
) -> FH1RFC3161PlanAnchorRequestEnvelopeV01:
    """Derive the sole request preimage from a complete factory-issued v0.2 plan."""

    if type(plan) is not plan_v02.FH1CadencePlanBundleV02:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV02")
    try:
        plan_raw_before = plan.manifest.canonical_json_bytes()
        semantic_before = dict(plan.semantic_artifact_file_bytes)
    except plan_v02.FH1CadencePlanV02Error as exc:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "v0.2 cadence plan is not intact before request derivation"
        ) from exc

    try:
        plan_payload = json.loads(plan_raw_before)
        policy_raw_before = semantic_before["anchor_validation_policy_sha256"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "v0.2 cadence plan does not expose its frozen anchor policy"
        ) from exc
    if type(policy_raw_before) is not bytes:
        raise TypeError("plan-frozen anchor policy bytes must have exact type bytes")
    if _sha256(policy_raw_before) != plan_payload["anchor_validation_policy_sha256"]:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "plan-frozen anchor policy differs from the plan manifest digest"
        )
    policy = load_fh1_rfc3161_anchor_validation_policy_v01(policy_raw_before)
    policy_payload = _policy_payload(policy)
    if (
        plan_payload["anchor_validation_report_schema_version"]
        != policy_payload["validation_report_schema_version"]
    ):
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "plan and registered policy freeze different anchor-report schemas"
        )

    declared_frozen_at = _timestamp(
        plan_payload["declared_frozen_at"], name="plan declared_frozen_at"
    )
    plan_start_at = _timestamp(plan_payload["plan_start_at"], name="plan start_at")
    try:
        first_earliest_start = plan_start_at - timedelta(
            microseconds=plan_payload["early_start_tolerance_microseconds"]
        )
    except (OverflowError, TypeError) as exc:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "first slot earliest start cannot be derived from the plan manifest"
        ) from exc
    available = first_earliest_start - declared_frozen_at
    available_microseconds = (
        available.days * 86_400_000_000 + available.seconds * 1_000_000 + available.microseconds
    )
    required_microseconds = MAXIMUM_ACCURACY_MICROSECONDS + MINIMUM_PLAN_ANCHOR_LEAD_MICROSECONDS
    if available_microseconds < required_microseconds:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "declared plan freeze leaves insufficient time for the registered anchor profile"
        )

    payload: dict[str, Any] = {
        "schema_version": RFC3161_ANCHOR_REQUEST_ENVELOPE_V01_SCHEMA_VERSION,
        "request_domain_separator": RFC3161_PLAN_REQUEST_DOMAIN_SEPARATOR,
        "anchor_role": PLAN_MANIFEST,
        "subject_schema_version": plan_v02.CADENCE_PLAN_MANIFEST_V02_SCHEMA_VERSION,
        "subject_file_sha256": _sha256(plan_raw_before),
        "anchor_validation_policy_sha256": _sha256(policy_raw_before),
        "corpus_cut_at": None,
    }
    envelope_raw = _resign(
        payload,
        body_field="request_envelope_body_sha256",
        maximum=MAX_RFC3161_REQUEST_ENVELOPE_BYTES,
        name="RFC 3161 plan-anchor request envelope",
    )

    try:
        plan_raw_after = plan.manifest.canonical_json_bytes()
        semantic_after = dict(plan.semantic_artifact_file_bytes)
    except plan_v02.FH1CadencePlanV02Error as exc:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "v0.2 cadence plan is not intact after request derivation"
        ) from exc
    policy_raw_after = semantic_after.get("anchor_validation_policy_sha256")
    if plan_raw_after != plan_raw_before or policy_raw_after != policy_raw_before:
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "plan or anchor policy changed during request derivation"
        )
    return _issue_envelope(envelope_raw)


def validate_fh1_rfc3161_plan_anchor_request_envelope_v01(
    envelope_bytes: object,
    *,
    plan: plan_v02.FH1CadencePlanBundleV02,
) -> FH1RFC3161PlanAnchorRequestEnvelopeV01:
    """Rebuild the envelope from complete plan evidence and require byte equality."""

    supplied = load_fh1_rfc3161_plan_anchor_request_envelope_v01(envelope_bytes)
    expected = derive_fh1_rfc3161_plan_anchor_request_envelope_v01(plan)
    if supplied.canonical_json_bytes() != expected.canonical_json_bytes():
        raise FH1ExternalAnchorRFC3161PlanV01Error(
            "supplied plan-anchor request envelope differs from complete derivation"
        )
    return expected


__all__ = [
    "ACCEPTED_PKI_STATUSES",
    "FH1ExternalAnchorRFC3161PlanV01Error",
    "FH1RFC3161AnchorValidationPolicyV01",
    "FH1RFC3161PlanAnchorRequestEnvelopeV01",
    "FH1RFC3161ValidatorProfileV01",
    "GLOBALSIGN_ANCHOR_PROVIDER_ID",
    "GLOBALSIGN_CRL_DISTRIBUTION_URIS",
    "GLOBALSIGN_INTERMEDIATE_CERTIFICATE_SHA256",
    "GLOBALSIGN_PROVIDER_PROFILE_ID",
    "GLOBALSIGN_SIGNER_CERTIFICATE_SHA256",
    "GLOBALSIGN_TIMESTAMP_SERVICE_URI",
    "GLOBALSIGN_TRUST_ANCHOR_CERTIFICATE_SHA256",
    "GLOBALSIGN_TSA_POLICY_OID",
    "MAXIMUM_ACCURACY_MICROSECONDS",
    "MAXIMUM_GEN_TIME_FRACTIONAL_DIGITS",
    "MAXIMUM_NONCE_OCTETS",
    "MAX_RFC3161_ANCHOR_EVIDENCE_BUNDLE_BYTES",
    "MAX_RFC3161_ANCHOR_POLICY_BYTES",
    "MAX_RFC3161_CERTIFICATE_CHAIN_DER_BYTES",
    "MAX_RFC3161_CERTIFICATE_COUNT",
    "MAX_RFC3161_CERTIFICATE_DER_BYTES",
    "MAX_RFC3161_CRL_AGGREGATE_DER_BYTES",
    "MAX_RFC3161_CRL_COUNT",
    "MAX_RFC3161_CRL_DER_BYTES",
    "MAX_RFC3161_REQUEST_ENVELOPE_BYTES",
    "MAX_RFC3161_TIMESTAMP_REQUEST_DER_BYTES",
    "MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES",
    "MAX_RFC3161_VALIDATOR_PROFILE_BYTES",
    "MINIMUM_NONCE_OCTETS",
    "MINIMUM_PLAN_ANCHOR_LEAD_MICROSECONDS",
    "OFFLINE_FULL_CHAIN_CRL_AT_GENERATION_TIME",
    "PLAN_MANIFEST",
    "RFC3161_ANCHOR_EVIDENCE_BUNDLE_V01_SCHEMA_VERSION",
    "RFC3161_ANCHOR_POLICY_V01_SCHEMA_VERSION",
    "RFC3161_ANCHOR_REQUEST_ENVELOPE_V01_SCHEMA_VERSION",
    "RFC3161_BACKEND_EXECUTION_PROFILE",
    "RFC3161_CERTIFICATE_PATH_PROFILE",
    "RFC3161_CMS_VERIFICATION_BACKEND",
    "RFC3161_CMS_VERIFICATION_PROFILE",
    "RFC3161_EMBEDDED_CERTIFICATE_PROFILE",
    "RFC3161_MACHINE_RESULT_POLICY",
    "RFC3161_NONCE_GENERATION_PROFILE",
    "RFC3161_PLAN_REQUEST_DOMAIN_SEPARATOR",
    "RFC3161_PROFILE_ASSERTION_SCOPE",
    "RFC3161_PROTOCOL_PROFILE",
    "RFC3161_REQUEST_ALGORITHM_PARAMETERS_PROFILE",
    "RFC3161_RESPONSE_ENCODING_PROFILE",
    "RFC3161_SEMANTIC_PARSER_ID",
    "RFC3161_TRUST_MATERIAL_PROFILE",
    "RFC3161_VALIDATOR_IMPLEMENTATION_ID",
    "RFC3161_VALIDATOR_PROFILE_V01_SCHEMA_VERSION",
    "RFC3161_X509_CRL_VERIFICATION_BACKEND",
    "SHA256_NAME",
    "SHA256_OID",
    "SHA384_OID",
    "SHA384_WITH_RSA_OID",
    "build_fh1_rfc3161_anchor_validation_policy_v01",
    "build_fh1_rfc3161_validator_profile_v01",
    "derive_fh1_rfc3161_plan_anchor_request_envelope_v01",
    "load_fh1_rfc3161_anchor_validation_policy_v01",
    "load_fh1_rfc3161_plan_anchor_request_envelope_v01",
    "load_fh1_rfc3161_validator_profile_v01",
    "validate_fh1_rfc3161_plan_anchor_request_envelope_v01",
]
