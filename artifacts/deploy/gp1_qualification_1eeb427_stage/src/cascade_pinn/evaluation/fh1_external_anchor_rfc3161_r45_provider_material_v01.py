"""Offline, non-authorizing GlobalSign dedicated-R45 material observation.

This module validates exact public certificate and CRL bytes for a bounded
provider-material candidate snapshot. It performs no acquisition, RFC 3161
request or response processing, system-trust lookup, AIA retrieval, path
fallback, report issuance, or research authorization. A matching snapshot is
only an internal-consistency observation; it is not an external timestamp.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, Final

from cryptography import x509
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

R45_PROVIDER_MATERIAL_OBSERVATION_V01_SCHEMA_VERSION: Final = (
    "FH1-RFC3161-R45-PROVIDER-MATERIAL-OBSERVATION-v0.1"
)
R45_NONPROJECT_RETRIEVAL_RECORD_V01_SCHEMA_VERSION: Final = (
    "FH1-RFC3161-NONPROJECT-R45-RETRIEVAL-RECORD-v0.1"
)
R45_PROVIDER_MATERIAL_OBSERVATION_ID: Final = "GLOBALSIGN-DEDICATED-R45-NONPROJECT-MATERIAL-v0.1"

DEDICATED_TIMESTAMPING_ROOT_R45 = "DEDICATED_TIMESTAMPING_ROOT_R45"
OFFLINE_R45_TIMESTAMPING_CA_2025 = "OFFLINE_R45_TIMESTAMPING_CA_2025"
DYNAMIC_SIGNER_STATUS_CRL = "DYNAMIC_SIGNER_STATUS_CRL"
OFFLINE_CA_STATUS_CRL = "OFFLINE_CA_STATUS_CRL"
INERT_R45_BY_R6_CROSS_CERTIFICATE = "INERT_R45_BY_R6_CROSS_CERTIFICATE"
INERT_R6_ROOT_CERTIFICATE = "INERT_R6_ROOT_CERTIFICATE"

R45_PRIMARY_CERTIFICATE_ROLES: Final = (
    OFFLINE_R45_TIMESTAMPING_CA_2025,
    DEDICATED_TIMESTAMPING_ROOT_R45,
)
R45_AUXILIARY_CERTIFICATE_ROLES: Final = (
    INERT_R45_BY_R6_CROSS_CERTIFICATE,
    INERT_R6_ROOT_CERTIFICATE,
)
R45_PRIMARY_CRL_ROLES: Final = (
    DYNAMIC_SIGNER_STATUS_CRL,
    OFFLINE_CA_STATUS_CRL,
)

R45_DEDICATED_ROOT_DER_SHA256: Final = (
    "2bcbbfd66282c680491c8cd7735fdbbab7a8079b127bec60c535976834399af7"
)
R45_OFFLINE_CA_DER_SHA256: Final = (
    "52373a21b95b5e6de12a2bcf0ffb7d6a633b4caad725f64f6236fbe989dbc29e"
)
R45_BY_R6_CROSS_CERTIFICATE_DER_SHA256: Final = (
    "6afbc07c724c6f75c7743392f32bf5780bd5dd39268544d4882e7aec1add0282"
)
GLOBALSIGN_R6_ROOT_DER_SHA256: Final = (
    "2cabeafe37d06ca22aba7391c0033d25982952c453647349763a3ab5ad6ccf69"
)

R45_DYNAMIC_SIGNER_CRL_NUMBER_FLOOR: Final = 3
R45_OFFLINE_CA_CRL_NUMBER_FLOOR: Final = 28

R45_ROOT_CERTIFICATE_URI: Final = "https://secure.globalsign.com/cacert/timestamprootr45.crt"
R45_OFFLINE_CA_CERTIFICATE_URI: Final = (
    "https://secure.globalsign.com/cacert/gsoffliner45timestampca2025.crt"
)
R45_DYNAMIC_SIGNER_CRL_URI: Final = "http://crl.globalsign.com/gsoffliner45timestampca2025.crl"
R45_OFFLINE_CA_CRL_URI: Final = "http://crl.globalsign.com/timestamprootr45.crl"

MAX_R45_RETRIEVAL_RECORD_BYTES: Final = 64 * 1024
MAX_R45_CERTIFICATE_DER_BYTES: Final = 64 * 1024
MAX_R45_CRL_DER_BYTES: Final = 512 * 1024
MAX_R45_PROVIDER_MATERIAL_MANIFEST_BYTES: Final = 256 * 1024
MAX_R45_PROVIDER_MATERIAL_AGGREGATE_BYTES: Final = 1 * 1024 * 1024

_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_UTC_TIMESTAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z\Z",
    re.ASCII,
)
_SHA384_WITH_RSA_OID = "1.2.840.113549.1.1.12"
_TIMESTAMPING_EKU_OID = "1.3.6.1.5.5.7.3.8"
_ANY_POLICY_OID = "2.5.29.32.0"

_ARTIFACT_KEYS: Final = (
    "retrieval_record_json_bytes",
    "timestamping_root_r45_self_signed_der",
    "offline_r45_timestamping_ca_2025_der",
    "dynamic_signer_issuer_crl_der",
    "offline_ca_issuer_crl_der",
    "timestamping_root_r45_by_r6_der",
    "globalsign_root_r6_der",
)

_DENIAL_FIELDS: Final = (
    "provider_profile_authorized",
    "provider_configured",
    "network_submission_allowed",
    "network_activity",
    "rfc3161_transaction_observed",
    "timestamp_token_validated",
    "validation_performed",
    "report_issuance_allowed",
    "report_issued",
    "authorization_issued",
    "research_execution_allowed",
    "production_qualified",
)

_RETRIEVAL_KEYS: Final = {
    "artifacts",
    "collector_clock_authoritative",
    "network_activity",
    "project_anchor",
    "provider_identity_authorized",
    "recorded_at_utc",
    "schema_version",
}
_RETRIEVAL_ARTIFACT_KEYS: Final = {
    "content_type",
    "http_status",
    "octets",
    "redirect_count",
    "role",
    "sha256",
    "source_uri",
}
_MANIFEST_KEYS: Final = {
    "schema_version",
    "observation_id",
    "retrieval_record_file_sha256",
    "retrieval_recorded_at_utc",
    "primary_certificate_path_roles",
    "primary_crl_roles",
    "inert_auxiliary_certificate_roles",
    "certificate_artifacts",
    "crl_artifacts",
    "strict_der_roundtrip_matched",
    "fixed_certificate_identities_matched",
    "root_self_signature_verified",
    "offline_ca_signature_verified",
    "auxiliary_r6_root_self_signature_verified",
    "auxiliary_cross_signature_verified",
    "dynamic_signer_crl_signature_verified",
    "offline_ca_crl_signature_verified",
    "offline_ca_serial_absent_from_status_crl",
    "dedicated_root_and_cross_subject_equal",
    "dedicated_root_and_cross_ski_equal",
    "dedicated_root_and_cross_spki_equal",
    "dedicated_root_and_cross_complete_der_different",
    "system_trust_store_allowed",
    "aia_path_building_allowed",
    "alternate_path_building_allowed",
    "cross_path_fallback_allowed",
    "auxiliary_pair_path_building_allowed",
    "dynamic_signer_certificate_present",
    "dynamic_signer_status_evaluated",
    "crl_currentness_evaluated",
    *_DENIAL_FIELDS,
    "provider_material_body_sha256",
}

_PROVENANCE = object()


class FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(ValueError):
    """Raised when the candidate provider material cannot be replayed."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code: str, message: str) -> None:
    raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(code, message)


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(value: object, *, name: str, maximum: int) -> bytes:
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
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "CANONICAL_JSON",
            f"{name} is not finite canonical JSON",
        ) from exc
    if not raw or len(raw) > maximum:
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


def _strict_json(
    raw: object,
    *,
    name: str,
    maximum: int,
) -> dict[str, Any]:
    if type(raw) is not bytes:
        _fail("EXACT_TYPE", f"{name} must have exact type bytes")
    if (
        not raw
        or len(raw) > maximum
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        _fail(
            "CANONICAL_JSON",
            f"{name} must be one bounded LF-terminated JSON object",
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error:
        raise
    except (ValueError, OverflowError, RecursionError) as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "CANONICAL_JSON",
            f"{name} is invalid JSON",
        ) from exc
    if type(value) is not dict:
        _fail("CANONICAL_JSON", f"{name} is not a JSON object")
    if _canonical_json_bytes(value, name=name, maximum=maximum) != raw:
        _fail("CANONICAL_JSON", f"{name} is not canonical")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        _fail("DIGEST", f"{name} is not a lowercase SHA-256")
    return value


def _timestamp(value: object, *, name: str) -> datetime:
    if type(value) is not str or _UTC_TIMESTAMP.fullmatch(value) is None:
        _fail("TIME", f"{name} is not canonical UTC")
    try:
        result = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "TIME",
            f"{name} is invalid UTC",
        ) from exc
    if result.tzinfo is None or result.utcoffset() != UTC.utcoffset(result):
        _fail("TIME", f"{name} is not UTC")
    return result


def _timestamp_text(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _exact_bytes(raw: object, *, name: str, maximum: int) -> bytes:
    if type(raw) is not bytes:
        raise TypeError(f"{name} must have exact type bytes")
    if not raw or len(raw) > maximum:
        _fail("RESOURCE_LIMIT", f"{name} is empty or exceeds its byte cap")
    return bytes(raw)


def _all_denied(payload: Mapping[str, object], *, name: str) -> None:
    for field in _DENIAL_FIELDS:
        if payload.get(field) is not False:
            _fail("AUTHORITY", f"{name} grants forbidden authority through {field}")


def _denial_body() -> dict[str, bool]:
    return {field: False for field in _DENIAL_FIELDS}


def _freeze_json_value(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({key: _freeze_json_value(item) for key, item in value.items()})
    if type(value) is list:
        return tuple(_freeze_json_value(item) for item in value)
    return value


def _load_certificate(raw: bytes, *, role: str) -> x509.Certificate:
    try:
        certificate = x509.load_der_x509_certificate(raw)
        if certificate.public_bytes(serialization.Encoding.DER) != raw:
            _fail("STRICT_DER", f"{role} does not round-trip as exact DER")
        return certificate
    except FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error:
        raise
    except (
        ValueError,
        TypeError,
        RecursionError,
        UnsupportedAlgorithm,
        x509.InvalidVersion,
    ) as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "CERTIFICATE_DER",
            f"{role} cannot be parsed as supported strict DER",
        ) from exc


def _load_crl(raw: bytes, *, role: str) -> x509.CertificateRevocationList:
    try:
        crl = x509.load_der_x509_crl(raw)
        if crl.public_bytes(serialization.Encoding.DER) != raw:
            _fail("STRICT_DER", f"{role} does not round-trip as exact DER")
        return crl
    except FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error:
        raise
    except (
        ValueError,
        TypeError,
        RecursionError,
        UnsupportedAlgorithm,
        x509.InvalidVersion,
    ) as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "CRL_DER",
            f"{role} cannot be parsed as supported strict DER",
        ) from exc


def _name_der(name: x509.Name) -> bytes:
    try:
        return name.public_bytes()
    except (ValueError, TypeError, UnsupportedAlgorithm) as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "NAME_DER",
            "X.501 name cannot be reproduced as DER",
        ) from exc


def _extension(
    extensions: x509.Extensions,
    extension_type: type[Any],
    *,
    role: str,
) -> x509.Extension[Any]:
    try:
        return extensions.get_extension_for_class(extension_type)
    except x509.ExtensionNotFound as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "EXTENSION",
            f"{role} lacks {extension_type.__name__}",
        ) from exc


def _require_extension_oids(
    extensions: x509.Extensions,
    expected: set[str],
    *,
    role: str,
) -> None:
    observed = {extension.oid.dotted_string for extension in extensions}
    if observed != expected:
        _fail("EXTENSION", f"{role} extension OID set differs")


def _require_rsa_key(
    certificate: x509.Certificate,
    *,
    role: str,
    bits: int,
) -> rsa.RSAPublicKey:
    key = certificate.public_key()
    if not isinstance(key, rsa.RSAPublicKey) or key.key_size != bits:
        _fail("PUBLIC_KEY", f"{role} must use an exact {bits}-bit RSA public key")
    if key.public_numbers().e != 65537:
        _fail("PUBLIC_KEY", f"{role} RSA exponent differs")
    return key


def _require_sha384_rsa_signature_algorithm(
    signed: x509.Certificate | x509.CertificateRevocationList,
    *,
    role: str,
) -> None:
    try:
        algorithm_name = signed.signature_hash_algorithm.name
    except UnsupportedAlgorithm as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "SIGNATURE_ALGORITHM",
            f"{role} signature hash is unsupported",
        ) from exc
    if (
        signed.signature_algorithm_oid.dotted_string != _SHA384_WITH_RSA_OID
        or algorithm_name != "sha384"
    ):
        _fail("SIGNATURE_ALGORITHM", f"{role} must use SHA-384 with RSA")


def _verify_certificate_signature(
    certificate: x509.Certificate,
    issuer: x509.Certificate,
    *,
    role: str,
) -> None:
    key = _require_rsa_key(issuer, role=f"{role} issuer", bits=4096)
    _require_sha384_rsa_signature_algorithm(certificate, role=role)
    try:
        key.verify(
            certificate.signature,
            certificate.tbs_certificate_bytes,
            padding.PKCS1v15(),
            hashes.SHA384(),
        )
    except InvalidSignature as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "CERTIFICATE_SIGNATURE",
            f"{role} signature does not verify under its fixed issuer",
        ) from exc
    except (ValueError, TypeError, UnsupportedAlgorithm) as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "CERTIFICATE_SIGNATURE",
            f"{role} signature verification failed",
        ) from exc


def _verify_crl_signature(
    crl: x509.CertificateRevocationList,
    issuer: x509.Certificate,
    *,
    role: str,
) -> None:
    key = _require_rsa_key(issuer, role=f"{role} issuer", bits=4096)
    _require_sha384_rsa_signature_algorithm(crl, role=role)
    try:
        key.verify(
            crl.signature,
            crl.tbs_certlist_bytes,
            padding.PKCS1v15(),
            hashes.SHA384(),
        )
    except InvalidSignature as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "CRL_SIGNATURE",
            f"{role} signature does not verify under its fixed issuer",
        ) from exc
    except (ValueError, TypeError, UnsupportedAlgorithm) as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "CRL_SIGNATURE",
            f"{role} signature verification failed",
        ) from exc


def _ski(certificate: x509.Certificate, *, role: str) -> bytes:
    extension = _extension(
        certificate.extensions,
        x509.SubjectKeyIdentifier,
        role=role,
    )
    if extension.critical is not False:
        _fail("EXTENSION", f"{role} SKI criticality differs")
    return bytes(extension.value.digest)


def _aki(
    value: x509.Certificate | x509.CertificateRevocationList,
    *,
    role: str,
) -> bytes:
    extension = _extension(
        value.extensions,
        x509.AuthorityKeyIdentifier,
        role=role,
    )
    if extension.critical is not False:
        _fail("EXTENSION", f"{role} AKI criticality differs")
    aki = extension.value
    if (
        type(aki.key_identifier) is not bytes
        or aki.authority_cert_issuer is not None
        or aki.authority_cert_serial_number is not None
    ):
        _fail("EXTENSION", f"{role} AKI shape differs")
    return bytes(aki.key_identifier)


def _require_basic_constraints(
    certificate: x509.Certificate,
    *,
    role: str,
    path_length: int | None,
) -> None:
    extension = _extension(
        certificate.extensions,
        x509.BasicConstraints,
        role=role,
    )
    if (
        extension.critical is not True
        or extension.value.ca is not True
        or extension.value.path_length != path_length
    ):
        _fail("BASIC_CONSTRAINTS", f"{role} CA constraints differ")


def _require_ca_key_usage(
    certificate: x509.Certificate,
    *,
    role: str,
    digital_signature: bool,
) -> None:
    extension = _extension(certificate.extensions, x509.KeyUsage, role=role)
    value = extension.value
    observed = (
        value.digital_signature,
        value.content_commitment,
        value.key_encipherment,
        value.data_encipherment,
        value.key_agreement,
        value.key_cert_sign,
        value.crl_sign,
    )
    expected = (digital_signature, False, False, False, False, True, True)
    if extension.critical is not True or observed != expected:
        _fail("KEY_USAGE", f"{role} key usage differs")


def _require_timestamping_eku(
    certificate: x509.Certificate,
    *,
    role: str,
    critical: bool,
) -> None:
    extension = _extension(
        certificate.extensions,
        x509.ExtendedKeyUsage,
        role=role,
    )
    observed = tuple(oid.dotted_string for oid in extension.value)
    if extension.critical is not critical or observed != (_TIMESTAMPING_EKU_OID,):
        _fail("EXTENDED_KEY_USAGE", f"{role} timestamping EKU differs")


def _require_aia(
    certificate: x509.Certificate,
    *,
    role: str,
    ocsp_uri: str,
    ca_issuers_uri: str,
) -> None:
    extension = _extension(
        certificate.extensions,
        x509.AuthorityInformationAccess,
        role=role,
    )
    expected = (
        (x509.AuthorityInformationAccessOID.OCSP.dotted_string, ocsp_uri),
        (
            x509.AuthorityInformationAccessOID.CA_ISSUERS.dotted_string,
            ca_issuers_uri,
        ),
    )
    observed: list[tuple[str, str]] = []
    for access in extension.value:
        if type(access.access_location) is not x509.UniformResourceIdentifier:
            _fail("AIA", f"{role} AIA location type differs")
        observed.append((access.access_method.dotted_string, access.access_location.value))
    if extension.critical is not False or tuple(observed) != expected:
        _fail("AIA", f"{role} AIA entries differ")


def _require_single_crl_distribution_point(
    certificate: x509.Certificate,
    *,
    role: str,
    uri: str,
) -> None:
    extension = _extension(
        certificate.extensions,
        x509.CRLDistributionPoints,
        role=role,
    )
    points = tuple(extension.value)
    if extension.critical is not False or len(points) != 1:
        _fail("CRL_DISTRIBUTION_POINT", f"{role} CRL distribution shape differs")
    point = points[0]
    if (
        point.relative_name is not None
        or point.reasons is not None
        or point.crl_issuer is not None
        or point.full_name is None
        or len(point.full_name) != 1
        or type(point.full_name[0]) is not x509.UniformResourceIdentifier
        or point.full_name[0].value != uri
    ):
        _fail("CRL_DISTRIBUTION_POINT", f"{role} CRL distribution point differs")


def _certificate_policy_oids(certificate: x509.Certificate, *, role: str) -> tuple[str, ...]:
    extension = _extension(
        certificate.extensions,
        x509.CertificatePolicies,
        role=role,
    )
    if extension.critical is not False:
        _fail("CERTIFICATE_POLICY", f"{role} policy criticality differs")
    return tuple(policy.policy_identifier.dotted_string for policy in extension.value)


def _require_fixed_digest(raw: bytes, expected: str, *, role: str) -> None:
    if _sha256(raw) != expected:
        _fail("FIXED_CERTIFICATE_IDENTITY", f"{role} complete DER digest differs")


def _validate_dedicated_root(
    raw: bytes,
    certificate: x509.Certificate,
) -> None:
    role = DEDICATED_TIMESTAMPING_ROOT_R45
    _require_fixed_digest(raw, R45_DEDICATED_ROOT_DER_SHA256, role=role)
    _require_extension_oids(
        certificate.extensions,
        {
            x509.ExtensionOID.KEY_USAGE.dotted_string,
            x509.ExtensionOID.BASIC_CONSTRAINTS.dotted_string,
            x509.ExtensionOID.SUBJECT_KEY_IDENTIFIER.dotted_string,
        },
        role=role,
    )
    if _name_der(certificate.subject) != _name_der(certificate.issuer):
        _fail("CERTIFICATE_ROLE", f"{role} is not self-issued")
    _require_rsa_key(certificate, role=role, bits=4096)
    _require_basic_constraints(certificate, role=role, path_length=None)
    _require_ca_key_usage(certificate, role=role, digital_signature=True)
    _ski(certificate, role=role)
    _verify_certificate_signature(certificate, certificate, role=role)


def _validate_offline_ca(
    raw: bytes,
    certificate: x509.Certificate,
    root: x509.Certificate,
) -> None:
    role = OFFLINE_R45_TIMESTAMPING_CA_2025
    _require_fixed_digest(raw, R45_OFFLINE_CA_DER_SHA256, role=role)
    _require_extension_oids(
        certificate.extensions,
        {
            x509.ExtensionOID.KEY_USAGE.dotted_string,
            x509.ExtensionOID.EXTENDED_KEY_USAGE.dotted_string,
            x509.ExtensionOID.BASIC_CONSTRAINTS.dotted_string,
            x509.ExtensionOID.SUBJECT_KEY_IDENTIFIER.dotted_string,
            x509.ExtensionOID.AUTHORITY_KEY_IDENTIFIER.dotted_string,
            x509.ExtensionOID.AUTHORITY_INFORMATION_ACCESS.dotted_string,
            x509.ExtensionOID.CRL_DISTRIBUTION_POINTS.dotted_string,
            x509.ExtensionOID.CERTIFICATE_POLICIES.dotted_string,
        },
        role=role,
    )
    if _name_der(certificate.issuer) != _name_der(root.subject):
        _fail("CERTIFICATE_ROLE", f"{role} issuer differs from the dedicated root")
    if _aki(certificate, role=role) != _ski(root, role=DEDICATED_TIMESTAMPING_ROOT_R45):
        _fail("CERTIFICATE_ROLE", f"{role} AKI does not equal the root SKI")
    _require_rsa_key(certificate, role=role, bits=4096)
    _require_basic_constraints(certificate, role=role, path_length=0)
    _require_ca_key_usage(certificate, role=role, digital_signature=True)
    _require_timestamping_eku(certificate, role=role, critical=False)
    _require_aia(
        certificate,
        role=role,
        ocsp_uri="http://ocsp.globalsign.com/timestamprootr45",
        ca_issuers_uri=R45_ROOT_CERTIFICATE_URI.replace("https://", "http://"),
    )
    _require_single_crl_distribution_point(
        certificate,
        role=role,
        uri=R45_OFFLINE_CA_CRL_URI,
    )
    if _certificate_policy_oids(certificate, role=role) != (_ANY_POLICY_OID,):
        _fail("CERTIFICATE_POLICY", f"{role} policy set differs")
    _verify_certificate_signature(certificate, root, role=role)


def _validate_r6_root(
    raw: bytes,
    certificate: x509.Certificate,
) -> None:
    role = INERT_R6_ROOT_CERTIFICATE
    _require_fixed_digest(raw, GLOBALSIGN_R6_ROOT_DER_SHA256, role=role)
    _require_extension_oids(
        certificate.extensions,
        {
            x509.ExtensionOID.KEY_USAGE.dotted_string,
            x509.ExtensionOID.BASIC_CONSTRAINTS.dotted_string,
            x509.ExtensionOID.SUBJECT_KEY_IDENTIFIER.dotted_string,
            x509.ExtensionOID.AUTHORITY_KEY_IDENTIFIER.dotted_string,
        },
        role=role,
    )
    if _name_der(certificate.subject) != _name_der(certificate.issuer):
        _fail("CERTIFICATE_ROLE", f"{role} is not self-issued")
    if _aki(certificate, role=role) != _ski(certificate, role=role):
        _fail("CERTIFICATE_ROLE", f"{role} AKI does not equal its SKI")
    _require_rsa_key(certificate, role=role, bits=4096)
    _require_basic_constraints(certificate, role=role, path_length=None)
    _require_ca_key_usage(certificate, role=role, digital_signature=False)
    _verify_certificate_signature(certificate, certificate, role=role)


def _validate_r45_cross(
    raw: bytes,
    certificate: x509.Certificate,
    r6_root: x509.Certificate,
) -> None:
    role = INERT_R45_BY_R6_CROSS_CERTIFICATE
    _require_fixed_digest(
        raw,
        R45_BY_R6_CROSS_CERTIFICATE_DER_SHA256,
        role=role,
    )
    _require_extension_oids(
        certificate.extensions,
        {
            x509.ExtensionOID.KEY_USAGE.dotted_string,
            x509.ExtensionOID.EXTENDED_KEY_USAGE.dotted_string,
            x509.ExtensionOID.BASIC_CONSTRAINTS.dotted_string,
            x509.ExtensionOID.SUBJECT_KEY_IDENTIFIER.dotted_string,
            x509.ExtensionOID.AUTHORITY_KEY_IDENTIFIER.dotted_string,
            x509.ExtensionOID.AUTHORITY_INFORMATION_ACCESS.dotted_string,
            x509.ExtensionOID.CRL_DISTRIBUTION_POINTS.dotted_string,
            x509.ExtensionOID.CERTIFICATE_POLICIES.dotted_string,
        },
        role=role,
    )
    if _name_der(certificate.issuer) != _name_der(r6_root.subject):
        _fail("AUXILIARY_ROLE", f"{role} issuer differs from the inert R6 root")
    if _aki(certificate, role=role) != _ski(r6_root, role=INERT_R6_ROOT_CERTIFICATE):
        _fail("AUXILIARY_ROLE", f"{role} AKI does not equal the inert R6 SKI")
    _require_rsa_key(certificate, role=role, bits=4096)
    _require_basic_constraints(certificate, role=role, path_length=None)
    _require_ca_key_usage(certificate, role=role, digital_signature=True)
    _require_timestamping_eku(certificate, role=role, critical=False)
    _require_aia(
        certificate,
        role=role,
        ocsp_uri="http://ocsp2.globalsign.com/rootr6",
        ca_issuers_uri="http://secure.globalsign.com/cacert/root-r6.crt",
    )
    _require_single_crl_distribution_point(
        certificate,
        role=role,
        uri="http://crl.globalsign.com/root-r6.crl",
    )
    if _certificate_policy_oids(certificate, role=role) != (_ANY_POLICY_OID,):
        _fail("CERTIFICATE_POLICY", f"{role} policy set differs")
    _verify_certificate_signature(certificate, r6_root, role=role)


def _spki(certificate: x509.Certificate) -> bytes:
    try:
        return certificate.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    except (ValueError, TypeError, UnsupportedAlgorithm) as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "PUBLIC_KEY",
            "subject public-key information cannot be reproduced",
        ) from exc


def _validate_root_cross_relationship(
    dedicated_root: x509.Certificate,
    dedicated_root_raw: bytes,
    cross: x509.Certificate,
    cross_raw: bytes,
) -> None:
    if _name_der(dedicated_root.subject) != _name_der(cross.subject):
        _fail("AUXILIARY_ROLE", "dedicated root and cross-certificate subjects differ")
    if _ski(dedicated_root, role=DEDICATED_TIMESTAMPING_ROOT_R45) != _ski(
        cross,
        role=INERT_R45_BY_R6_CROSS_CERTIFICATE,
    ):
        _fail("AUXILIARY_ROLE", "dedicated root and cross-certificate SKIs differ")
    if _spki(dedicated_root) != _spki(cross):
        _fail("AUXILIARY_ROLE", "dedicated root and cross-certificate SPKIs differ")
    if dedicated_root_raw == cross_raw:
        _fail(
            "AUXILIARY_ROLE",
            "dedicated root and cross-certificate must remain different DER objects",
        )


def _crl_number(crl: x509.CertificateRevocationList, *, role: str) -> int:
    extension = _extension(crl.extensions, x509.CRLNumber, role=role)
    if extension.critical is not False or type(extension.value.crl_number) is not int:
        _fail("CRL_NUMBER", f"{role} CRLNumber shape differs")
    return extension.value.crl_number


def _validate_crl(
    crl: x509.CertificateRevocationList,
    issuer: x509.Certificate,
    *,
    role: str,
    minimum_number: int,
) -> int:
    _require_extension_oids(
        crl.extensions,
        {
            x509.ExtensionOID.CRL_NUMBER.dotted_string,
            x509.ExtensionOID.AUTHORITY_KEY_IDENTIFIER.dotted_string,
        },
        role=role,
    )
    if _name_der(crl.issuer) != _name_der(issuer.subject):
        _fail("CRL_ROLE", f"{role} issuer differs")
    if _aki(crl, role=role) != _ski(issuer, role=f"{role} issuer"):
        _fail("CRL_ROLE", f"{role} AKI does not equal issuer SKI")
    number = _crl_number(crl, role=role)
    if number < minimum_number:
        _fail("CRL_NUMBER", f"{role} CRLNumber is below its frozen floor")
    next_update = crl.next_update_utc
    if next_update is None or crl.last_update_utc >= next_update:
        _fail("CRL_TIME", f"{role} update interval is absent or non-increasing")
    _verify_crl_signature(crl, issuer, role=role)
    return number


def _certificate_record(
    raw: bytes,
    certificate: x509.Certificate,
    *,
    role: str,
) -> dict[str, object]:
    aki_hex = (
        None if role == DEDICATED_TIMESTAMPING_ROOT_R45 else _aki(certificate, role=role).hex()
    )
    return {
        "role": role,
        "der_sha256": _sha256(raw),
        "octets": len(raw),
        "subject_name_der_sha256": _sha256(_name_der(certificate.subject)),
        "issuer_name_der_sha256": _sha256(_name_der(certificate.issuer)),
        "serial_hex": format(certificate.serial_number, "x"),
        "subject_key_identifier_hex": _ski(certificate, role=role).hex(),
        "authority_key_identifier_hex": aki_hex,
        "not_valid_before_utc": _timestamp_text(certificate.not_valid_before_utc),
        "not_valid_after_utc": _timestamp_text(certificate.not_valid_after_utc),
        "signature_algorithm_oid": certificate.signature_algorithm_oid.dotted_string,
        "public_key_bits": certificate.public_key().key_size,
    }


def _crl_record(
    raw: bytes,
    crl: x509.CertificateRevocationList,
    *,
    role: str,
    number: int,
    floor: int,
    target: x509.Certificate | None,
) -> dict[str, object]:
    target_serial = None if target is None else format(target.serial_number, "x")
    target_absent = (
        None
        if target is None
        else target.serial_number not in {revoked.serial_number for revoked in crl}
    )
    return {
        "role": role,
        "der_sha256": _sha256(raw),
        "octets": len(raw),
        "issuer_name_der_sha256": _sha256(_name_der(crl.issuer)),
        "authority_key_identifier_hex": _aki(crl, role=role).hex(),
        "crl_number": number,
        "crl_number_floor": floor,
        "this_update_utc": _timestamp_text(crl.last_update_utc),
        "next_update_utc": _timestamp_text(crl.next_update_utc),
        "revoked_entry_count": len(crl),
        "target_certificate_serial_hex": target_serial,
        "target_serial_absent": target_absent,
    }


def _validate_retrieval_record(
    raw: bytes,
    *,
    dedicated_root_raw: bytes,
    offline_ca_raw: bytes,
    signer_crl_raw: bytes,
    offline_ca_crl_raw: bytes,
) -> tuple[dict[str, Any], str]:
    payload = _strict_json(
        raw,
        name="non-project R45 retrieval record",
        maximum=MAX_R45_RETRIEVAL_RECORD_BYTES,
    )
    if set(payload) != _RETRIEVAL_KEYS:
        _fail("RETRIEVAL_RECORD", "retrieval-record key set differs")
    if payload["schema_version"] != R45_NONPROJECT_RETRIEVAL_RECORD_V01_SCHEMA_VERSION:
        _fail("RETRIEVAL_RECORD", "retrieval-record schema differs")
    if (
        payload["collector_clock_authoritative"] is not False
        or payload["network_activity"] is not True
        or payload["project_anchor"] is not False
        or payload["provider_identity_authorized"] is not False
    ):
        _fail("RETRIEVAL_RECORD", "retrieval-record authority boundary differs")
    recorded_at = payload["recorded_at_utc"]
    _timestamp(recorded_at, name="retrieval recorded_at_utc")
    records = payload["artifacts"]
    if type(records) is not list or len(records) != 4:
        _fail("RETRIEVAL_RECORD", "retrieval record must contain exactly four artifacts")
    expected = (
        (
            DEDICATED_TIMESTAMPING_ROOT_R45,
            R45_ROOT_CERTIFICATE_URI,
            "application/x-x509-ca-cert",
            dedicated_root_raw,
        ),
        (
            OFFLINE_R45_TIMESTAMPING_CA_2025,
            R45_OFFLINE_CA_CERTIFICATE_URI,
            "application/x-x509-ca-cert",
            offline_ca_raw,
        ),
        (
            DYNAMIC_SIGNER_STATUS_CRL,
            R45_DYNAMIC_SIGNER_CRL_URI,
            "application/pkix-crl",
            signer_crl_raw,
        ),
        (
            OFFLINE_CA_STATUS_CRL,
            R45_OFFLINE_CA_CRL_URI,
            "application/pkix-crl",
            offline_ca_crl_raw,
        ),
    )
    for position, (record, expected_record) in enumerate(zip(records, expected, strict=True)):
        if type(record) is not dict or set(record) != _RETRIEVAL_ARTIFACT_KEYS:
            _fail(
                "RETRIEVAL_RECORD",
                f"retrieval artifact {position} key set or type differs",
            )
        role, uri, content_type, artifact_raw = expected_record
        if (
            record["role"] != role
            or record["source_uri"] != uri
            or record["content_type"] != content_type
            or type(record["http_status"]) is not int
            or record["http_status"] != 200
            or type(record["redirect_count"]) is not int
            or record["redirect_count"] != 0
            or type(record["octets"]) is not int
            or record["octets"] != len(artifact_raw)
            or _digest(record["sha256"], name=f"retrieval artifact {position} digest")
            != _sha256(artifact_raw)
        ):
            _fail(
                "RETRIEVAL_RECORD",
                f"retrieval artifact {position} binding differs",
            )
    return payload, str(recorded_at)


def _seal_manifest(body: dict[str, object]) -> bytes:
    body_raw = _canonical_json_bytes(
        body,
        name="R45 provider-material observation body",
        maximum=MAX_R45_PROVIDER_MATERIAL_MANIFEST_BYTES,
    )
    result = dict(body)
    result["provider_material_body_sha256"] = _sha256(body_raw)
    return _canonical_json_bytes(
        result,
        name="R45 provider-material observation",
        maximum=MAX_R45_PROVIDER_MATERIAL_MANIFEST_BYTES,
    )


def _validate_manifest(raw: object) -> dict[str, Any]:
    payload = _strict_json(
        raw,
        name="R45 provider-material observation",
        maximum=MAX_R45_PROVIDER_MATERIAL_MANIFEST_BYTES,
    )
    if set(payload) != _MANIFEST_KEYS:
        _fail("MANIFEST", "provider-material manifest key set differs")
    if payload["schema_version"] != R45_PROVIDER_MATERIAL_OBSERVATION_V01_SCHEMA_VERSION:
        _fail("MANIFEST", "provider-material manifest schema differs")
    if payload["observation_id"] != R45_PROVIDER_MATERIAL_OBSERVATION_ID:
        _fail("MANIFEST", "provider-material observation identity differs")
    _all_denied(payload, name="provider-material observation")
    observed_hash = _digest(
        payload["provider_material_body_sha256"],
        name="provider-material body digest",
    )
    body = dict(payload)
    del body["provider_material_body_sha256"]
    expected_hash = _sha256(
        _canonical_json_bytes(
            body,
            name="R45 provider-material observation body",
            maximum=MAX_R45_PROVIDER_MATERIAL_MANIFEST_BYTES,
        )
    )
    if observed_hash != expected_hash:
        _fail("MANIFEST", "provider-material body self-hash differs")
    required_true = (
        "strict_der_roundtrip_matched",
        "fixed_certificate_identities_matched",
        "root_self_signature_verified",
        "offline_ca_signature_verified",
        "auxiliary_r6_root_self_signature_verified",
        "auxiliary_cross_signature_verified",
        "dynamic_signer_crl_signature_verified",
        "offline_ca_crl_signature_verified",
        "offline_ca_serial_absent_from_status_crl",
        "dedicated_root_and_cross_subject_equal",
        "dedicated_root_and_cross_ski_equal",
        "dedicated_root_and_cross_spki_equal",
        "dedicated_root_and_cross_complete_der_different",
    )
    required_false = (
        "system_trust_store_allowed",
        "aia_path_building_allowed",
        "alternate_path_building_allowed",
        "cross_path_fallback_allowed",
        "auxiliary_pair_path_building_allowed",
        "dynamic_signer_certificate_present",
        "dynamic_signer_status_evaluated",
        "crl_currentness_evaluated",
    )
    if any(payload[field] is not True for field in required_true):
        _fail("MANIFEST", "a required structural observation is not exact true")
    if any(payload[field] is not False for field in required_false):
        _fail("MANIFEST", "a prohibited or unevaluated state is not exact false")
    primary_certificate_path_roles = payload["primary_certificate_path_roles"]
    primary_crl_roles = payload["primary_crl_roles"]
    inert_auxiliary_certificate_roles = payload["inert_auxiliary_certificate_roles"]
    if type(primary_certificate_path_roles) is not list:
        _fail("MANIFEST", "primary certificate path roles must be a JSON array")
    if type(primary_crl_roles) is not list:
        _fail("MANIFEST", "primary CRL roles must be a JSON array")
    if type(inert_auxiliary_certificate_roles) is not list:
        _fail("MANIFEST", "inert auxiliary roles must be a JSON array")
    if tuple(primary_certificate_path_roles) != R45_PRIMARY_CERTIFICATE_ROLES:
        _fail("MANIFEST", "primary certificate path role order differs")
    if tuple(primary_crl_roles) != R45_PRIMARY_CRL_ROLES:
        _fail("MANIFEST", "primary CRL role order differs")
    if tuple(inert_auxiliary_certificate_roles) != R45_AUXILIARY_CERTIFICATE_ROLES:
        _fail("MANIFEST", "inert auxiliary role order differs")
    _digest(
        payload["retrieval_record_file_sha256"],
        name="retrieval-record complete-file digest",
    )
    _timestamp(
        payload["retrieval_recorded_at_utc"],
        name="retrieval recorded_at_utc",
    )
    if (
        type(payload["certificate_artifacts"]) is not list
        or len(payload["certificate_artifacts"]) != 4
    ):
        _fail("MANIFEST", "certificate artifact cardinality differs")
    if type(payload["crl_artifacts"]) is not list or len(payload["crl_artifacts"]) != 2:
        _fail("MANIFEST", "CRL artifact cardinality differs")
    return payload


def _derive_expected_unwrapped(
    parts: tuple[bytes, bytes, bytes, bytes, bytes, bytes, bytes],
) -> tuple[dict[str, object], bytes]:
    (
        retrieval_raw,
        dedicated_root_raw,
        offline_ca_raw,
        signer_crl_raw,
        offline_ca_crl_raw,
        cross_raw,
        r6_raw,
    ) = parts

    aggregate = sum(len(raw) for raw in parts)
    if aggregate > MAX_R45_PROVIDER_MATERIAL_AGGREGATE_BYTES:
        _fail("RESOURCE_LIMIT", "provider-material aggregate exceeds its byte cap")

    _, recorded_at = _validate_retrieval_record(
        retrieval_raw,
        dedicated_root_raw=dedicated_root_raw,
        offline_ca_raw=offline_ca_raw,
        signer_crl_raw=signer_crl_raw,
        offline_ca_crl_raw=offline_ca_crl_raw,
    )

    dedicated_root = _load_certificate(
        dedicated_root_raw,
        role=DEDICATED_TIMESTAMPING_ROOT_R45,
    )
    offline_ca = _load_certificate(
        offline_ca_raw,
        role=OFFLINE_R45_TIMESTAMPING_CA_2025,
    )
    cross = _load_certificate(
        cross_raw,
        role=INERT_R45_BY_R6_CROSS_CERTIFICATE,
    )
    r6_root = _load_certificate(r6_raw, role=INERT_R6_ROOT_CERTIFICATE)
    signer_crl = _load_crl(signer_crl_raw, role=DYNAMIC_SIGNER_STATUS_CRL)
    offline_ca_crl = _load_crl(offline_ca_crl_raw, role=OFFLINE_CA_STATUS_CRL)

    _validate_dedicated_root(dedicated_root_raw, dedicated_root)
    _validate_offline_ca(offline_ca_raw, offline_ca, dedicated_root)
    _validate_r6_root(r6_raw, r6_root)
    _validate_r45_cross(cross_raw, cross, r6_root)
    _validate_root_cross_relationship(
        dedicated_root,
        dedicated_root_raw,
        cross,
        cross_raw,
    )
    signer_crl_number = _validate_crl(
        signer_crl,
        offline_ca,
        role=DYNAMIC_SIGNER_STATUS_CRL,
        minimum_number=R45_DYNAMIC_SIGNER_CRL_NUMBER_FLOOR,
    )
    offline_ca_crl_number = _validate_crl(
        offline_ca_crl,
        dedicated_root,
        role=OFFLINE_CA_STATUS_CRL,
        minimum_number=R45_OFFLINE_CA_CRL_NUMBER_FLOOR,
    )
    if offline_ca.serial_number in {revoked.serial_number for revoked in offline_ca_crl}:
        _fail("REVOCATION", "fixed Offline R45 CA appears in its retained status CRL")

    certificate_artifacts = [
        _certificate_record(
            offline_ca_raw,
            offline_ca,
            role=OFFLINE_R45_TIMESTAMPING_CA_2025,
        ),
        _certificate_record(
            dedicated_root_raw,
            dedicated_root,
            role=DEDICATED_TIMESTAMPING_ROOT_R45,
        ),
        _certificate_record(
            cross_raw,
            cross,
            role=INERT_R45_BY_R6_CROSS_CERTIFICATE,
        ),
        _certificate_record(
            r6_raw,
            r6_root,
            role=INERT_R6_ROOT_CERTIFICATE,
        ),
    ]
    crl_artifacts = [
        _crl_record(
            signer_crl_raw,
            signer_crl,
            role=DYNAMIC_SIGNER_STATUS_CRL,
            number=signer_crl_number,
            floor=R45_DYNAMIC_SIGNER_CRL_NUMBER_FLOOR,
            target=None,
        ),
        _crl_record(
            offline_ca_crl_raw,
            offline_ca_crl,
            role=OFFLINE_CA_STATUS_CRL,
            number=offline_ca_crl_number,
            floor=R45_OFFLINE_CA_CRL_NUMBER_FLOOR,
            target=offline_ca,
        ),
    ]
    body: dict[str, object] = {
        "schema_version": R45_PROVIDER_MATERIAL_OBSERVATION_V01_SCHEMA_VERSION,
        "observation_id": R45_PROVIDER_MATERIAL_OBSERVATION_ID,
        "retrieval_record_file_sha256": _sha256(retrieval_raw),
        "retrieval_recorded_at_utc": recorded_at,
        "primary_certificate_path_roles": list(R45_PRIMARY_CERTIFICATE_ROLES),
        "primary_crl_roles": list(R45_PRIMARY_CRL_ROLES),
        "inert_auxiliary_certificate_roles": list(R45_AUXILIARY_CERTIFICATE_ROLES),
        "certificate_artifacts": certificate_artifacts,
        "crl_artifacts": crl_artifacts,
        "strict_der_roundtrip_matched": True,
        "fixed_certificate_identities_matched": True,
        "root_self_signature_verified": True,
        "offline_ca_signature_verified": True,
        "auxiliary_r6_root_self_signature_verified": True,
        "auxiliary_cross_signature_verified": True,
        "dynamic_signer_crl_signature_verified": True,
        "offline_ca_crl_signature_verified": True,
        "offline_ca_serial_absent_from_status_crl": True,
        "dedicated_root_and_cross_subject_equal": True,
        "dedicated_root_and_cross_ski_equal": True,
        "dedicated_root_and_cross_spki_equal": True,
        "dedicated_root_and_cross_complete_der_different": True,
        "system_trust_store_allowed": False,
        "aia_path_building_allowed": False,
        "alternate_path_building_allowed": False,
        "cross_path_fallback_allowed": False,
        "auxiliary_pair_path_building_allowed": False,
        "dynamic_signer_certificate_present": False,
        "dynamic_signer_status_evaluated": False,
        "crl_currentness_evaluated": False,
        **_denial_body(),
    }
    raw = _seal_manifest(body)
    _validate_manifest(raw)
    return body, raw


def _derive_expected(
    parts: tuple[bytes, bytes, bytes, bytes, bytes, bytes, bytes],
) -> tuple[dict[str, object], bytes]:
    """Normalize failures from cryptography's lazy certificate/CRL decoding."""

    try:
        return _derive_expected_unwrapped(parts)
    except FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error:
        raise
    except MemoryError:
        raise
    except (
        ValueError,
        TypeError,
        OverflowError,
        RecursionError,
        AttributeError,
        IndexError,
        UnsupportedAlgorithm,
        x509.InvalidVersion,
        x509.DuplicateExtension,
        x509.UnsupportedGeneralNameType,
    ) as exc:
        raise FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error(
            "CRYPTOGRAPHY_MATERIAL",
            "certificate or CRL lazy decoding failed",
        ) from exc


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


class FH1RFC3161R45ProviderMaterialObservationV01(_FactoryArtifact):
    """Factory-issued, non-authorizing exact provider-material observation."""

    __slots__ = ("_manifest_raw", "_parts", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _, raw, _ = _observation_parts(self)
        return raw

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def bindings(self) -> Mapping[str, object]:
        payload, _, _ = _observation_parts(self)
        return MappingProxyType({key: _freeze_json_value(value) for key, value in payload.items()})

    @property
    def artifact_file_bytes(self) -> Mapping[str, bytes]:
        _, _, parts = _observation_parts(self)
        return MappingProxyType(dict(zip(_ARTIFACT_KEYS, parts, strict=True)))

    provider_profile_authorized = _CheckedFalse(lambda value: _observation_parts(value))
    provider_configured = _CheckedFalse(lambda value: _observation_parts(value))
    network_submission_allowed = _CheckedFalse(lambda value: _observation_parts(value))
    network_activity = _CheckedFalse(lambda value: _observation_parts(value))
    rfc3161_transaction_observed = _CheckedFalse(lambda value: _observation_parts(value))
    timestamp_token_validated = _CheckedFalse(lambda value: _observation_parts(value))
    validation_performed = _CheckedFalse(lambda value: _observation_parts(value))
    report_issuance_allowed = _CheckedFalse(lambda value: _observation_parts(value))
    report_issued = _CheckedFalse(lambda value: _observation_parts(value))
    authorization_issued = _CheckedFalse(lambda value: _observation_parts(value))
    research_execution_allowed = _CheckedFalse(lambda value: _observation_parts(value))
    production_qualified = _CheckedFalse(lambda value: _observation_parts(value))


def _checked_parts(
    value: object,
) -> tuple[bytes, bytes, bytes, bytes, bytes, bytes, bytes]:
    if type(value) is not tuple or len(value) != len(_ARTIFACT_KEYS):
        _fail("SNAPSHOT", "provider-material byte snapshot is absent")
    maxima = (
        MAX_R45_RETRIEVAL_RECORD_BYTES,
        MAX_R45_CERTIFICATE_DER_BYTES,
        MAX_R45_CERTIFICATE_DER_BYTES,
        MAX_R45_CRL_DER_BYTES,
        MAX_R45_CRL_DER_BYTES,
        MAX_R45_CERTIFICATE_DER_BYTES,
        MAX_R45_CERTIFICATE_DER_BYTES,
    )
    checked: list[bytes] = []
    for key, raw, maximum in zip(_ARTIFACT_KEYS, value, maxima, strict=True):
        if type(raw) is not bytes or not raw or len(raw) > maximum:
            _fail(
                "SNAPSHOT",
                f"{key} snapshot is absent, mutable, empty, or oversized",
            )
        checked.append(bytes(raw))
    return (
        checked[0],
        checked[1],
        checked[2],
        checked[3],
        checked[4],
        checked[5],
        checked[6],
    )


def _observation_parts(
    value: object,
) -> tuple[
    dict[str, Any],
    bytes,
    tuple[bytes, bytes, bytes, bytes, bytes, bytes, bytes],
]:
    if type(value) is not FH1RFC3161R45ProviderMaterialObservationV01:
        raise TypeError(
            "observation must have exact type FH1RFC3161R45ProviderMaterialObservationV01"
        )
    if getattr(value, "_provenance", None) is not _PROVENANCE:
        _fail("PROVENANCE", "provider-material observation was not factory-issued")
    manifest_raw = getattr(value, "_manifest_raw", None)
    if type(manifest_raw) is not bytes:
        _fail("SNAPSHOT", "provider-material manifest snapshot is absent")
    parts = _checked_parts(getattr(value, "_parts", None))
    payload = _validate_manifest(manifest_raw)
    _, expected_raw = _derive_expected(parts)
    if manifest_raw != expected_raw:
        _fail(
            "SNAPSHOT",
            "provider-material manifest differs from its exact binary sources",
        )
    return payload, bytes(manifest_raw), parts


def _capture_inputs(
    *,
    retrieval_record_json_bytes: object,
    timestamping_root_r45_self_signed_der: object,
    offline_r45_timestamping_ca_2025_der: object,
    dynamic_signer_issuer_crl_der: object,
    offline_ca_issuer_crl_der: object,
    timestamping_root_r45_by_r6_der: object,
    globalsign_root_r6_der: object,
) -> tuple[bytes, bytes, bytes, bytes, bytes, bytes, bytes]:
    return (
        _exact_bytes(
            retrieval_record_json_bytes,
            name="retrieval_record_json_bytes",
            maximum=MAX_R45_RETRIEVAL_RECORD_BYTES,
        ),
        _exact_bytes(
            timestamping_root_r45_self_signed_der,
            name="timestamping_root_r45_self_signed_der",
            maximum=MAX_R45_CERTIFICATE_DER_BYTES,
        ),
        _exact_bytes(
            offline_r45_timestamping_ca_2025_der,
            name="offline_r45_timestamping_ca_2025_der",
            maximum=MAX_R45_CERTIFICATE_DER_BYTES,
        ),
        _exact_bytes(
            dynamic_signer_issuer_crl_der,
            name="dynamic_signer_issuer_crl_der",
            maximum=MAX_R45_CRL_DER_BYTES,
        ),
        _exact_bytes(
            offline_ca_issuer_crl_der,
            name="offline_ca_issuer_crl_der",
            maximum=MAX_R45_CRL_DER_BYTES,
        ),
        _exact_bytes(
            timestamping_root_r45_by_r6_der,
            name="timestamping_root_r45_by_r6_der",
            maximum=MAX_R45_CERTIFICATE_DER_BYTES,
        ),
        _exact_bytes(
            globalsign_root_r6_der,
            name="globalsign_root_r6_der",
            maximum=MAX_R45_CERTIFICATE_DER_BYTES,
        ),
    )


def derive_fh1_rfc3161_r45_provider_material_observation_v01(
    *,
    retrieval_record_json_bytes: object,
    timestamping_root_r45_self_signed_der: object,
    offline_r45_timestamping_ca_2025_der: object,
    dynamic_signer_issuer_crl_der: object,
    offline_ca_issuer_crl_der: object,
    timestamping_root_r45_by_r6_der: object,
    globalsign_root_r6_der: object,
) -> FH1RFC3161R45ProviderMaterialObservationV01:
    """Validate and seal exact public bytes without granting provider authority."""

    parts = _capture_inputs(
        retrieval_record_json_bytes=retrieval_record_json_bytes,
        timestamping_root_r45_self_signed_der=timestamping_root_r45_self_signed_der,
        offline_r45_timestamping_ca_2025_der=offline_r45_timestamping_ca_2025_der,
        dynamic_signer_issuer_crl_der=dynamic_signer_issuer_crl_der,
        offline_ca_issuer_crl_der=offline_ca_issuer_crl_der,
        timestamping_root_r45_by_r6_der=timestamping_root_r45_by_r6_der,
        globalsign_root_r6_der=globalsign_root_r6_der,
    )
    _, manifest_raw = _derive_expected(parts)
    result = object.__new__(FH1RFC3161R45ProviderMaterialObservationV01)
    object.__setattr__(result, "_manifest_raw", bytes(manifest_raw))
    object.__setattr__(result, "_parts", parts)
    object.__setattr__(result, "_provenance", _PROVENANCE)
    _observation_parts(result)
    return result


def load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01(
    exact_manifest_file_bytes: object,
    *,
    retrieval_record_json_bytes: object,
    timestamping_root_r45_self_signed_der: object,
    offline_r45_timestamping_ca_2025_der: object,
    dynamic_signer_issuer_crl_der: object,
    offline_ca_issuer_crl_der: object,
    timestamping_root_r45_by_r6_der: object,
    globalsign_root_r6_der: object,
) -> FH1RFC3161R45ProviderMaterialObservationV01:
    """Replay a retained manifest against every exact certificate and CRL file."""

    retained = _exact_bytes(
        exact_manifest_file_bytes,
        name="exact_manifest_file_bytes",
        maximum=MAX_R45_PROVIDER_MATERIAL_MANIFEST_BYTES,
    )
    _validate_manifest(retained)
    result = derive_fh1_rfc3161_r45_provider_material_observation_v01(
        retrieval_record_json_bytes=retrieval_record_json_bytes,
        timestamping_root_r45_self_signed_der=timestamping_root_r45_self_signed_der,
        offline_r45_timestamping_ca_2025_der=offline_r45_timestamping_ca_2025_der,
        dynamic_signer_issuer_crl_der=dynamic_signer_issuer_crl_der,
        offline_ca_issuer_crl_der=offline_ca_issuer_crl_der,
        timestamping_root_r45_by_r6_der=timestamping_root_r45_by_r6_der,
        globalsign_root_r6_der=globalsign_root_r6_der,
    )
    if result.canonical_json_bytes() != retained:
        _fail(
            "REPLAY",
            "retained provider-material manifest differs from exact source replay",
        )
    return result


__all__ = [
    "DEDICATED_TIMESTAMPING_ROOT_R45",
    "DYNAMIC_SIGNER_STATUS_CRL",
    "FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error",
    "FH1RFC3161R45ProviderMaterialObservationV01",
    "GLOBALSIGN_R6_ROOT_DER_SHA256",
    "INERT_R45_BY_R6_CROSS_CERTIFICATE",
    "INERT_R6_ROOT_CERTIFICATE",
    "MAX_R45_CERTIFICATE_DER_BYTES",
    "MAX_R45_CRL_DER_BYTES",
    "MAX_R45_PROVIDER_MATERIAL_AGGREGATE_BYTES",
    "MAX_R45_PROVIDER_MATERIAL_MANIFEST_BYTES",
    "MAX_R45_RETRIEVAL_RECORD_BYTES",
    "OFFLINE_CA_STATUS_CRL",
    "OFFLINE_R45_TIMESTAMPING_CA_2025",
    "R45_AUXILIARY_CERTIFICATE_ROLES",
    "R45_BY_R6_CROSS_CERTIFICATE_DER_SHA256",
    "R45_DEDICATED_ROOT_DER_SHA256",
    "R45_DYNAMIC_SIGNER_CRL_NUMBER_FLOOR",
    "R45_DYNAMIC_SIGNER_CRL_URI",
    "R45_NONPROJECT_RETRIEVAL_RECORD_V01_SCHEMA_VERSION",
    "R45_OFFLINE_CA_CERTIFICATE_URI",
    "R45_OFFLINE_CA_CRL_NUMBER_FLOOR",
    "R45_OFFLINE_CA_CRL_URI",
    "R45_OFFLINE_CA_DER_SHA256",
    "R45_PRIMARY_CERTIFICATE_ROLES",
    "R45_PRIMARY_CRL_ROLES",
    "R45_PROVIDER_MATERIAL_OBSERVATION_ID",
    "R45_PROVIDER_MATERIAL_OBSERVATION_V01_SCHEMA_VERSION",
    "R45_ROOT_CERTIFICATE_URI",
    "derive_fh1_rfc3161_r45_provider_material_observation_v01",
    "load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01",
]
