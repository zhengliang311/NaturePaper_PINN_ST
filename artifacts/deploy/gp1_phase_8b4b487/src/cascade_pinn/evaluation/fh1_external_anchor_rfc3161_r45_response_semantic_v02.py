"""Configured-R45 RFC 3161 response semantics without validity authority.

This module performs one bounded, offline structural replay of an RFC 3161
``TimeStampResp`` against the exact dedicated-R45 provider profile v0.3.  It
selects a rotating timestamp-token leaf by the joint CMS SID and
ESSCertIDv2 identity, checks the configured certificate *shape*, and retains
the exact bytes needed by a later signature verifier.

It deliberately does not verify a CMS or certificate signature, build an
X.509 path, inspect revocation, compare a project request, evaluate time, issue
an external-anchor report, or authorize research.  Its only result is a
factory-issued ``UNVALIDATED`` semantic snapshot.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, Final

from cryptography import x509
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from . import fh1_external_anchor_rfc3161_r45_configured_profile_v03 as profile_v03
from . import fh1_external_anchor_rfc3161_r45_provider_material_v01 as material_v01
from . import fh1_external_anchor_rfc3161_response_v01 as legacy_v01

R45_RESPONSE_SEMANTIC_V02_SCHEMA_VERSION: Final = (
    "FH1-RFC3161-R45-UNVALIDATED-RESPONSE-SEMANTIC-SNAPSHOT-v0.2"
)
R45_RESPONSE_SEMANTIC_STATE: Final = "UNVALIDATED_CONFIGURED_R45_RESPONSE_SEMANTICS"

DYNAMIC_SIGNER_ROLE: Final = "DYNAMIC_TIMESTAMP_TOKEN_SIGNER"
OFFLINE_CA_ROLE: Final = material_v01.OFFLINE_R45_TIMESTAMPING_CA_2025
CROSS_CERTIFICATE_ROLE: Final = material_v01.INERT_R45_BY_R6_CROSS_CERTIFICATE
R6_ROOT_ROLE: Final = material_v01.INERT_R6_ROOT_CERTIFICATE

_ROLE_ORDER: Final = (
    DYNAMIC_SIGNER_ROLE,
    OFFLINE_CA_ROLE,
    CROSS_CERTIFICATE_ROLE,
    R6_ROOT_ROLE,
)
_FIXED_ROLE_TO_ARTIFACT_KEY: Final = {
    OFFLINE_CA_ROLE: "offline_r45_timestamping_ca_2025_der",
    CROSS_CERTIFICATE_ROLE: "timestamping_root_r45_by_r6_der",
    R6_ROOT_ROLE: "globalsign_root_r6_der",
}

_RSA_ENCRYPTION_OID: Final = "1.2.840.113549.1.1.1"
_X501_COUNTRY_NAME_OID: Final = "2.5.4.6"
_X501_ORGANIZATION_NAME_OID: Final = "2.5.4.10"
_X501_COMMON_NAME_OID: Final = "2.5.4.3"
_UTCTIME: Final = 23
_GENERALIZED_TIME: Final = 24

_SHA256_HEX = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_UTC_TIME_RE = re.compile(
    rb"(?P<year>\d{2})(?P<month>\d{2})(?P<day>\d{2})"
    rb"(?P<hour>\d{2})(?P<minute>\d{2})(?P<second>\d{2})Z\Z",
    re.ASCII,
)
_X509_GENERALIZED_TIME_RE = re.compile(
    rb"(?P<year>\d{4})(?P<month>\d{2})(?P<day>\d{2})"
    rb"(?P<hour>\d{2})(?P<minute>\d{2})(?P<second>\d{2})Z\Z",
    re.ASCII,
)

_CRYPTOGRAPHY_DECODE_ERRORS: Final = (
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
)

_SNAPSHOT_PROVENANCE = object()
_SEAL_DOMAIN: Final = b"FH1-RFC3161-R45-UNVALIDATED-RESPONSE-SEMANTIC-v0.2\x00"

_FALSE_STATE_FIELDS: Final = (
    "network_activity",
    "request_response_match_evaluated",
    "configured_project_request_preimage_used",
    "cms_signature_validated",
    "dynamic_signer_certificate_signature_validated",
    "certificate_path_validated",
    "dynamic_signer_status_evaluated",
    "crl_currentness_evaluated",
    "revocation_validated",
    "temporal_validity_evaluated",
    "external_time_established",
    "timestamp_token_validated",
    "validation_performed",
    "report_issuance_allowed",
    "report_issued",
    "external_anchor_validated",
    "authorization_issued",
    "research_execution_allowed",
    "production_qualified",
    "dynamic_response_profile_empirically_confirmed",
    "scientific_claim_authorized",
    "machine_equivalence_established",
    "cross_machine_pooling_allowed",
)


class FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(ValueError):
    """Raised when configured-R45 unvalidated semantics cannot be replayed."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code: str, message: str) -> None:
    raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(code, message)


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
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            "CANONICAL_JSON", f"{name} is not finite canonical JSON"
        ) from exc
    if not raw or len(raw) > profile_v03.MAX_TRANSACTION_EVIDENCE_BYTES:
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


def _strict_snapshot_json(raw: object) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("exact_snapshot_file_bytes must have exact type bytes")
    if (
        not raw
        or len(raw) > profile_v03.MAX_TRANSACTION_EVIDENCE_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        _fail("SNAPSHOT_ENCODING", "snapshot must be one bounded LF-terminated JSON object")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error:
        raise
    except (UnicodeDecodeError, ValueError, OverflowError, RecursionError) as exc:
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            "SNAPSHOT_ENCODING", "snapshot is invalid JSON"
        ) from exc
    if type(value) is not dict or _canonical_json_bytes(value, name="snapshot") != raw:
        _fail("SNAPSHOT_ENCODING", "snapshot is not exact canonical JSON")
    return value


def _deep_freeze(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({str(key): _deep_freeze(child) for key, child in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(child) for child in value)
    return value


def _bounded_exact_bytes(value: object, *, name: str, maximum: int) -> bytes:
    if type(value) is not bytes:
        raise TypeError(f"{name} must have exact type bytes")
    if not value or len(value) > maximum:
        _fail("RESOURCE_LIMIT", f"{name} is empty or exceeds its byte cap")
    return bytes(value)


@dataclass(frozen=True, slots=True)
class _ProfileSnapshot:
    raw: bytes
    material_raw: bytes
    material_parts: tuple[tuple[str, bytes], ...]


@dataclass(frozen=True, slots=True)
class _SemanticParts:
    response: bytes
    cms_content_info_ber: bytes
    tst_info_der: bytes
    signed_attributes_der: bytes
    signature_octets: bytes
    role_certificates: tuple[tuple[str, bytes], ...]


def _profile_snapshot(
    configured_profile: object,
    *,
    exact_configured_profile_file_bytes: object,
) -> _ProfileSnapshot:
    if type(configured_profile) is not profile_v03.R45ConfiguredProviderProfileV03:
        raise TypeError("configured_profile must have exact type R45ConfiguredProviderProfileV03")
    declared = _bounded_exact_bytes(
        exact_configured_profile_file_bytes,
        name="exact configured provider-profile file bytes",
        maximum=profile_v03.MAX_CONFIGURED_PROVIDER_PROFILE_BYTES,
    )
    try:
        raw = configured_profile.canonical_json_bytes()
        material_raw = configured_profile.provider_material_observation_file_bytes
        material_mapping = configured_profile.provider_material_artifact_file_bytes
    except (AttributeError, TypeError, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            "PROFILE_REPLAY", "configured provider profile cannot be replayed"
        ) from exc
    if raw != declared:
        _fail("PROFILE_FILE_BINDING", "declared profile bytes differ from the factory object")
    expected_keys = tuple(profile_v03._MATERIAL_ARTIFACT_KEYS)
    if tuple(material_mapping) != expected_keys:
        _fail("PROFILE_MATERIAL_BINDING", "provider material member order or set differs")
    parts: list[tuple[str, bytes]] = []
    for key in expected_keys:
        value = material_mapping[key]
        if type(value) is not bytes or not value:
            _fail("PROFILE_MATERIAL_BINDING", f"provider material {key!r} is absent")
        parts.append((key, bytes(value)))
    return _ProfileSnapshot(bytes(raw), bytes(material_raw), tuple(parts))


def _profile_snapshot_unchanged(
    configured_profile: profile_v03.R45ConfiguredProviderProfileV03,
    before: _ProfileSnapshot,
) -> bool:
    try:
        after = _profile_snapshot(
            configured_profile,
            exact_configured_profile_file_bytes=before.raw,
        )
    except (TypeError, ValueError):
        return False
    return after == before


def _profile_payload(snapshot: _ProfileSnapshot) -> dict[str, Any]:
    try:
        payload = json.loads(snapshot.raw.decode("utf-8", errors="strict"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            "PROFILE_REPLAY", "configured profile bytes are not JSON"
        ) from exc
    if type(payload) is not dict:
        _fail("PROFILE_REPLAY", "configured profile body is not an object")
    if (
        payload.get("schema_version")
        != profile_v03.R45_CONFIGURED_PROVIDER_PROFILE_V03_SCHEMA_VERSION
        or payload.get("provider_profile_id") != profile_v03.R45_CONFIGURED_PROVIDER_PROFILE_ID
        or payload.get("provider_configured") is not True
    ):
        _fail("PROFILE_BINDING", "configured profile identity differs")
    return payload


def _material_dict(snapshot: _ProfileSnapshot) -> dict[str, bytes]:
    return dict(snapshot.material_parts)


def _normalize_legacy_error(exc: BaseException, *, prefix: str) -> None:
    code = getattr(exc, "code", type(exc).__name__.upper())
    raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(f"{prefix}_{code}", str(exc)) from exc


def _algorithm(
    raw: bytes,
    node: legacy_v01._Node,
    *,
    oid: str,
    parameters: str,
    code: str,
    name: str,
) -> None:
    try:
        legacy_v01._algorithm_identifier(
            raw,
            node,
            expected_oid=oid,
            parameters=parameters,
            code=code,
            name=name,
        )
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="ASN1")


def _expect(
    node: legacy_v01._Node,
    *,
    tag_class: int,
    tag_number: int,
    constructed: bool | None,
    code: str,
    name: str,
) -> None:
    try:
        legacy_v01._expect(
            node,
            tag_class=tag_class,
            tag_number=tag_number,
            constructed=constructed,
            code=code,
            name=name,
        )
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="ASN1")


def _parse_single(raw: bytes, *, allow_indefinite: bool) -> legacy_v01._Node:
    try:
        return legacy_v01._parse_single(raw, allow_indefinite=allow_indefinite)
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="ASN1")


def _require_der(raw: bytes, node: legacy_v01._Node, *, code: str) -> None:
    try:
        legacy_v01._require_der_tree(raw, node, code=code)
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="ASN1")


def _parse_embedded_strict_der(
    raw: bytes,
    *,
    code: str,
    name: str,
) -> legacy_v01._Node:
    """Parse one DER object carried inside a primitive BIT/OCTET STRING."""

    try:
        node = legacy_v01._parse_single(raw, allow_indefinite=False)
        legacy_v01._require_der_tree(raw, node, code=code)
        return node
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            code, f"{name} is not exactly one strict-DER object"
        ) from exc


def _encoded(raw: bytes, node: legacy_v01._Node) -> bytes:
    return bytes(legacy_v01._encoded(raw, node))


def _content(raw: bytes, node: legacy_v01._Node) -> bytes:
    return bytes(legacy_v01._content(raw, node))


def _integer_magnitude(
    raw: bytes,
    node: legacy_v01._Node,
    *,
    code: str,
    name: str,
    maximum_octets: int,
) -> bytes:
    try:
        return bytes(
            legacy_v01._integer_magnitude(
                raw,
                node,
                code=code,
                name=name,
                allow_zero=False,
                maximum_octets=maximum_octets,
            )
        )
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="ASN1")


def _oid(raw: bytes, node: legacy_v01._Node, *, code: str, name: str) -> str:
    try:
        return legacy_v01._oid(raw, node, code=code, name=name)
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="ASN1")


def _timestamp_text(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        _fail("DYNAMIC_SIGNER_TIME", "certificate time is not timezone-aware")
    value = value.astimezone(UTC)
    if value.microsecond:
        return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_x509_time(raw: bytes, node: legacy_v01._Node, *, name: str) -> str:
    if (
        node.tag_class != legacy_v01._UNIVERSAL
        or node.constructed
        or node.tag_number not in {_UTCTIME, _GENERALIZED_TIME}
    ):
        _fail("DYNAMIC_SIGNER_TIME", f"{name} is not an admissible X.509 Time")
    value = _content(raw, node)
    if node.tag_number == _UTCTIME:
        match = _UTC_TIME_RE.fullmatch(value)
        if match is None:
            _fail("DYNAMIC_SIGNER_TIME", f"{name} is not canonical UTCTime")
        short_year = int(match.group("year"))
        year = 1900 + short_year if short_year >= 50 else 2000 + short_year
    else:
        match = _X509_GENERALIZED_TIME_RE.fullmatch(value)
        if match is None:
            _fail("DYNAMIC_SIGNER_TIME", f"{name} is not canonical GeneralizedTime")
        year = int(match.group("year"))
    try:
        parsed = datetime(
            year,
            int(match.group("month")),
            int(match.group("day")),
            int(match.group("hour")),
            int(match.group("minute")),
            int(match.group("second")),
            tzinfo=UTC,
        )
    except ValueError as exc:
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            "DYNAMIC_SIGNER_TIME", f"{name} is not a real UTC instant"
        ) from exc
    if (1950 <= year <= 2049) is not (node.tag_number == _UTCTIME):
        _fail("DYNAMIC_SIGNER_TIME", f"{name} uses the wrong RFC 5280 time choice")
    return _timestamp_text(parsed)


@dataclass(frozen=True, slots=True)
class _CertificateNodes:
    root: legacy_v01._Node
    tbs: legacy_v01._Node
    serial: legacy_v01._Node
    inner_signature_algorithm: legacy_v01._Node
    issuer: legacy_v01._Node
    validity: legacy_v01._Node
    subject: legacy_v01._Node
    spki: legacy_v01._Node
    extensions: legacy_v01._Node
    outer_signature_algorithm: legacy_v01._Node
    signature_value: legacy_v01._Node


def _certificate_nodes(raw: bytes, *, role: str) -> _CertificateNodes:
    root = _parse_single(raw, allow_indefinite=False)
    _require_der(raw, root, code="CERTIFICATE_NOT_DER")
    _expect(
        root,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SEQUENCE,
        constructed=True,
        code="CERTIFICATE_SHAPE",
        name=f"{role} Certificate",
    )
    if len(root.children) != 3:
        _fail("CERTIFICATE_SHAPE", f"{role} Certificate field count differs")
    tbs, outer_algorithm, signature_value = root.children
    _expect(
        tbs,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SEQUENCE,
        constructed=True,
        code="CERTIFICATE_SHAPE",
        name=f"{role} TBSCertificate",
    )
    if len(tbs.children) != 8:
        _fail("CERTIFICATE_SHAPE", f"{role} TBSCertificate field count differs")
    version = tbs.children[0]
    _expect(
        version,
        tag_class=legacy_v01._CONTEXT,
        tag_number=0,
        constructed=True,
        code="CERTIFICATE_VERSION",
        name=f"{role} version",
    )
    if len(version.children) != 1:
        _fail("CERTIFICATE_VERSION", f"{role} version shape differs")
    try:
        version_value = legacy_v01._integer_value(
            raw,
            version.children[0],
            code="CERTIFICATE_VERSION",
            name=f"{role} version",
        )
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="ASN1")
    if version_value != 2:
        _fail("CERTIFICATE_VERSION", f"{role} certificate is not X.509 v3")
    extensions = tbs.children[7]
    _expect(
        extensions,
        tag_class=legacy_v01._CONTEXT,
        tag_number=3,
        constructed=True,
        code="CERTIFICATE_EXTENSIONS",
        name=f"{role} extensions",
    )
    if len(extensions.children) != 1:
        _fail("CERTIFICATE_EXTENSIONS", f"{role} extension wrapper differs")
    _expect(
        signature_value,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._BIT_STRING,
        constructed=False,
        code="CERTIFICATE_SIGNATURE_VALUE",
        name=f"{role} signatureValue",
    )
    signature_content = _content(raw, signature_value)
    if len(signature_content) < 2 or signature_content[0] != 0:
        _fail("CERTIFICATE_SIGNATURE_VALUE", f"{role} signatureValue shape differs")
    return _CertificateNodes(
        root=root,
        tbs=tbs,
        serial=tbs.children[1],
        inner_signature_algorithm=tbs.children[2],
        issuer=tbs.children[3],
        validity=tbs.children[4],
        subject=tbs.children[5],
        spki=tbs.children[6],
        extensions=extensions.children[0],
        outer_signature_algorithm=outer_algorithm,
        signature_value=signature_value,
    )


def _name_attributes(
    raw: bytes,
    node: legacy_v01._Node,
    *,
    name: str,
) -> tuple[tuple[str, int, bytes], ...]:
    _expect(
        node,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SEQUENCE,
        constructed=True,
        code="NAME_SHAPE",
        name=name,
    )
    _require_der(raw, node, code="NAME_NOT_DER")
    result: list[tuple[str, int, bytes]] = []
    for position, rdn in enumerate(node.children):
        _expect(
            rdn,
            tag_class=legacy_v01._UNIVERSAL,
            tag_number=legacy_v01._SET,
            constructed=True,
            code="NAME_SHAPE",
            name=f"{name} RDN {position}",
        )
        if len(rdn.children) != 1:
            _fail("NAME_SHAPE", f"{name} RDN {position} is not single-valued")
        attribute = rdn.children[0]
        _expect(
            attribute,
            tag_class=legacy_v01._UNIVERSAL,
            tag_number=legacy_v01._SEQUENCE,
            constructed=True,
            code="NAME_SHAPE",
            name=f"{name} attribute {position}",
        )
        if len(attribute.children) != 2:
            _fail("NAME_SHAPE", f"{name} attribute {position} field count differs")
        attribute_oid = _oid(
            raw,
            attribute.children[0],
            code="NAME_SHAPE",
            name=f"{name} attribute OID",
        )
        value = attribute.children[1]
        if value.tag_class != legacy_v01._UNIVERSAL or value.constructed:
            _fail("NAME_SHAPE", f"{name} attribute {position} value shape differs")
        result.append((attribute_oid, value.tag_number, _content(raw, value)))
    return tuple(result)


def _require_dynamic_subject(
    raw: bytes,
    node: legacy_v01._Node,
    *,
    subject_profile: object,
) -> tuple[tuple[str, str], ...]:
    if type(subject_profile) is not list:
        _fail("PROFILE_BINDING", "dynamic signer subject profile is malformed")
    observed = _name_attributes(raw, node, name="dynamic signer subject")
    if len(observed) != len(subject_profile):
        _fail("DYNAMIC_SIGNER_SUBJECT", "dynamic signer subject RDN count differs")
    public: list[tuple[str, str]] = []
    for position, (actual, expected) in enumerate(zip(observed, subject_profile, strict=True)):
        if type(expected) is not dict:
            _fail("PROFILE_BINDING", "dynamic signer subject profile entry is malformed")
        oid, tag, value = actual
        if oid != expected.get("oid") or expected.get("string_type") != "PrintableString":
            _fail("DYNAMIC_SIGNER_SUBJECT", f"dynamic signer subject RDN {position} differs")
        if tag != legacy_v01._PRINTABLE_STRING:
            _fail(
                "DYNAMIC_SIGNER_SUBJECT",
                f"dynamic signer subject RDN {position} is not PrintableString",
            )
        try:
            text = value.decode("ascii", errors="strict")
        except UnicodeDecodeError as exc:
            raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
                "DYNAMIC_SIGNER_SUBJECT", "dynamic signer subject is not ASCII"
            ) from exc
        if "exact_value" in expected:
            if text != expected["exact_value"]:
                _fail(
                    "DYNAMIC_SIGNER_SUBJECT",
                    f"dynamic signer subject RDN {position} value differs",
                )
        else:
            pattern = expected.get("ascii_fullmatch")
            if type(pattern) is not str or re.fullmatch(pattern, text, flags=re.ASCII) is None:
                _fail(
                    "DYNAMIC_SIGNER_SUBJECT",
                    f"dynamic signer subject RDN {position} does not match its profile",
                )
        public.append((oid, text))
    return tuple(public)


def _load_certificate(raw: bytes, *, role: str) -> x509.Certificate:
    try:
        certificate = x509.load_der_x509_certificate(raw)
        if certificate.public_bytes(serialization.Encoding.DER) != raw:
            _fail("CERTIFICATE_NOT_DER", f"{role} does not round-trip as exact DER")
        return certificate
    except FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error:
        raise
    except _CRYPTOGRAPHY_DECODE_ERRORS as exc:
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            "CERTIFICATE_DER", f"{role} cannot be decoded as supported DER"
        ) from exc


def _decoded_name_der(name: x509.Name) -> bytes:
    """Return decoder-produced Name DER without swallowing caller checks."""

    try:
        return name.public_bytes()
    except _CRYPTOGRAPHY_DECODE_ERRORS as exc:
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            "DYNAMIC_SIGNER_NAME", "certificate Name DER cannot be reproduced"
        ) from exc


def _raw_extension_values(
    certificate_der: bytes,
    extensions_node: legacy_v01._Node,
) -> dict[str, bytes]:
    _expect(
        extensions_node,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SEQUENCE,
        constructed=True,
        code="DYNAMIC_SIGNER_EXTENSION",
        name="dynamic signer Extensions",
    )
    result: dict[str, bytes] = {}
    for extension in extensions_node.children:
        _expect(
            extension,
            tag_class=legacy_v01._UNIVERSAL,
            tag_number=legacy_v01._SEQUENCE,
            constructed=True,
            code="DYNAMIC_SIGNER_EXTENSION",
            name="dynamic signer Extension",
        )
        if len(extension.children) not in {2, 3}:
            _fail("DYNAMIC_SIGNER_EXTENSION", "dynamic signer Extension shape differs")
        oid = _oid(
            certificate_der,
            extension.children[0],
            code="DYNAMIC_SIGNER_EXTENSION",
            name="dynamic signer Extension OID",
        )
        if oid in result:
            _fail("DYNAMIC_SIGNER_EXTENSION", "dynamic signer Extension OID is duplicated")
        if len(extension.children) == 3:
            critical = extension.children[1]
            _expect(
                critical,
                tag_class=legacy_v01._UNIVERSAL,
                tag_number=legacy_v01._BOOLEAN,
                constructed=False,
                code="DYNAMIC_SIGNER_EXTENSION",
                name="dynamic signer Extension critical",
            )
            if _content(certificate_der, critical) != b"\xff":
                _fail(
                    "DYNAMIC_SIGNER_EXTENSION",
                    "dynamic signer explicit critical value is not TRUE",
                )
        value = extension.children[-1]
        _expect(
            value,
            tag_class=legacy_v01._UNIVERSAL,
            tag_number=legacy_v01._OCTET_STRING,
            constructed=False,
            code="DYNAMIC_SIGNER_EXTENSION",
            name="dynamic signer Extension extnValue",
        )
        result[oid] = _content(certificate_der, value)
    return result


def _extension(
    certificate: x509.Certificate,
    extension_type: type[Any],
    *,
    role: str,
) -> x509.Extension[Any]:
    try:
        return certificate.extensions.get_extension_for_class(extension_type)
    except x509.ExtensionNotFound as exc:
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            "DYNAMIC_SIGNER_EXTENSION", f"{role} lacks {extension_type.__name__}"
        ) from exc
    except _CRYPTOGRAPHY_DECODE_ERRORS as exc:
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            "DYNAMIC_SIGNER_EXTENSION", f"{role} extensions cannot be decoded"
        ) from exc


def _validate_dynamic_signer(
    certificate_der: bytes,
    *,
    offline_ca_der: bytes,
    dynamic_profile: object,
) -> dict[str, object]:
    if type(dynamic_profile) is not dict:
        _fail("PROFILE_BINDING", "dynamic signer profile is malformed")
    nodes = _certificate_nodes(certificate_der, role=DYNAMIC_SIGNER_ROLE)
    offline_nodes = _certificate_nodes(offline_ca_der, role=OFFLINE_CA_ROLE)
    certificate = _load_certificate(certificate_der, role=DYNAMIC_SIGNER_ROLE)
    offline_ca = _load_certificate(offline_ca_der, role=OFFLINE_CA_ROLE)

    _algorithm(
        certificate_der,
        nodes.inner_signature_algorithm,
        oid=profile_v03.SHA384_WITH_RSA_OID,
        parameters="NULL",
        code="DYNAMIC_SIGNER_SIGNATURE_ALGORITHM",
        name="dynamic signer tbs signature",
    )
    _algorithm(
        certificate_der,
        nodes.outer_signature_algorithm,
        oid=profile_v03.SHA384_WITH_RSA_OID,
        parameters="NULL",
        code="DYNAMIC_SIGNER_SIGNATURE_ALGORITHM",
        name="dynamic signer outer signature",
    )
    if _encoded(certificate_der, nodes.inner_signature_algorithm) != _encoded(
        certificate_der, nodes.outer_signature_algorithm
    ):
        _fail(
            "DYNAMIC_SIGNER_SIGNATURE_ALGORITHM",
            "dynamic signer inner and outer signature algorithms differ",
        )

    serial = _integer_magnitude(
        certificate_der,
        nodes.serial,
        code="DYNAMIC_SIGNER_SERIAL",
        name="dynamic signer certificate serial",
        maximum_octets=int(dynamic_profile.get("maximum_serial_number_octets", -1)),
    )
    if certificate.serial_number != int.from_bytes(serial, "big"):
        _fail("DYNAMIC_SIGNER_SERIAL", "dynamic signer serial decoder disagreement")

    issuer_der = _encoded(certificate_der, nodes.issuer)
    subject_der = _encoded(certificate_der, nodes.subject)
    offline_subject_der = _encoded(offline_ca_der, offline_nodes.subject)
    if issuer_der != offline_subject_der:
        _fail(
            "DYNAMIC_SIGNER_ISSUER",
            "dynamic signer issuer Name differs from the exact Offline R45 CA subject",
        )
    decoded_issuer_der = _decoded_name_der(certificate.issuer)
    decoded_subject_der = _decoded_name_der(certificate.subject)
    decoded_offline_subject_der = _decoded_name_der(offline_ca.subject)
    if decoded_issuer_der != issuer_der:
        _fail("DYNAMIC_SIGNER_ISSUER", "dynamic signer issuer decoder disagreement")
    if decoded_subject_der != subject_der:
        _fail("DYNAMIC_SIGNER_SUBJECT", "dynamic signer subject decoder disagreement")
    if decoded_offline_subject_der != offline_subject_der:
        _fail("DYNAMIC_SIGNER_ISSUER", "Offline R45 CA subject decoder disagreement")
    subject_attributes = _require_dynamic_subject(
        certificate_der,
        nodes.subject,
        subject_profile=dynamic_profile.get("subject_rdn_profile"),
    )

    _expect(
        nodes.validity,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SEQUENCE,
        constructed=True,
        code="DYNAMIC_SIGNER_TIME",
        name="dynamic signer validity",
    )
    if len(nodes.validity.children) != 2:
        _fail("DYNAMIC_SIGNER_TIME", "dynamic signer validity field count differs")
    not_before = _parse_x509_time(
        certificate_der, nodes.validity.children[0], name="dynamic signer notBefore"
    )
    not_after = _parse_x509_time(
        certificate_der, nodes.validity.children[1], name="dynamic signer notAfter"
    )
    if not_before != _timestamp_text(certificate.not_valid_before_utc) or not_after != (
        _timestamp_text(certificate.not_valid_after_utc)
    ):
        _fail("DYNAMIC_SIGNER_TIME", "dynamic signer validity decoder disagreement")
    if certificate.not_valid_before_utc >= certificate.not_valid_after_utc:
        _fail("DYNAMIC_SIGNER_TIME", "dynamic signer validity interval is non-increasing")

    _expect(
        nodes.spki,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SEQUENCE,
        constructed=True,
        code="DYNAMIC_SIGNER_PUBLIC_KEY",
        name="dynamic signer SubjectPublicKeyInfo",
    )
    if len(nodes.spki.children) != 2:
        _fail("DYNAMIC_SIGNER_PUBLIC_KEY", "dynamic signer SPKI field count differs")
    _algorithm(
        certificate_der,
        nodes.spki.children[0],
        oid=_RSA_ENCRYPTION_OID,
        parameters="NULL",
        code="DYNAMIC_SIGNER_PUBLIC_KEY",
        name="dynamic signer public-key algorithm",
    )
    spki_bits = nodes.spki.children[1]
    _expect(
        spki_bits,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._BIT_STRING,
        constructed=False,
        code="DYNAMIC_SIGNER_PUBLIC_KEY",
        name="dynamic signer subjectPublicKey",
    )
    encoded_public_key = _content(certificate_der, spki_bits)
    if len(encoded_public_key) < 2 or encoded_public_key[0] != 0:
        _fail("DYNAMIC_SIGNER_PUBLIC_KEY", "dynamic signer subjectPublicKey shape differs")
    minimum_bits = dynamic_profile.get("minimum_rsa_modulus_bits")
    maximum_bits = dynamic_profile.get("maximum_rsa_modulus_bits")
    if (
        type(minimum_bits) is not int
        or type(maximum_bits) is not int
        or minimum_bits <= 0
        or maximum_bits < minimum_bits
    ):
        _fail("PROFILE_BINDING", "dynamic signer RSA bounds are malformed")
    encoded_rsa_public_key = encoded_public_key[1:]
    rsa_public_key_node = _parse_embedded_strict_der(
        encoded_rsa_public_key,
        code="DYNAMIC_SIGNER_PUBLIC_KEY",
        name="dynamic signer RSAPublicKey",
    )
    _expect(
        rsa_public_key_node,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SEQUENCE,
        constructed=True,
        code="DYNAMIC_SIGNER_PUBLIC_KEY",
        name="dynamic signer RSAPublicKey",
    )
    if len(rsa_public_key_node.children) != 2:
        _fail("DYNAMIC_SIGNER_PUBLIC_KEY", "dynamic signer RSAPublicKey field count differs")
    encoded_modulus = _integer_magnitude(
        encoded_rsa_public_key,
        rsa_public_key_node.children[0],
        code="DYNAMIC_SIGNER_PUBLIC_KEY",
        name="dynamic signer RSA modulus",
        maximum_octets=(maximum_bits + 7) // 8,
    )
    encoded_exponent = _integer_magnitude(
        encoded_rsa_public_key,
        rsa_public_key_node.children[1],
        code="DYNAMIC_SIGNER_PUBLIC_KEY",
        name="dynamic signer RSA public exponent",
        maximum_octets=8,
    )
    try:
        public_key = certificate.public_key()
    except _CRYPTOGRAPHY_DECODE_ERRORS as exc:
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            "DYNAMIC_SIGNER_PUBLIC_KEY", "dynamic signer public key cannot be decoded"
        ) from exc
    if not isinstance(public_key, rsa.RSAPublicKey):
        _fail("DYNAMIC_SIGNER_PUBLIC_KEY", "dynamic signer public key is not RSA")
    public_numbers = public_key.public_numbers()
    if (
        not minimum_bits <= public_key.key_size <= maximum_bits
        or public_numbers.e != dynamic_profile.get("rsa_public_exponent")
        or int.from_bytes(encoded_modulus, "big") != public_numbers.n
        or int.from_bytes(encoded_exponent, "big") != public_numbers.e
    ):
        _fail("DYNAMIC_SIGNER_PUBLIC_KEY", "dynamic signer RSA parameters differ")

    raw_extension_values = _raw_extension_values(certificate_der, nodes.extensions)
    for extension_oid, extension_der in raw_extension_values.items():
        _parse_embedded_strict_der(
            extension_der,
            code="DYNAMIC_SIGNER_EXTENSION",
            name=f"dynamic signer extension {extension_oid} value",
        )
    try:
        extensions = certificate.extensions
        extension_oids = [extension.oid.dotted_string for extension in extensions]
    except _CRYPTOGRAPHY_DECODE_ERRORS as exc:
        raise FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error(
            "DYNAMIC_SIGNER_EXTENSION", "dynamic signer extensions cannot be decoded"
        ) from exc
    if set(raw_extension_values) != set(extension_oids):
        _fail("DYNAMIC_SIGNER_EXTENSION", "raw and decoded extension OID sets differ")
    expected_oids = dynamic_profile.get("exact_extension_oid_set")
    expected_critical = dynamic_profile.get("critical_extension_oid_set")
    if (
        type(expected_oids) is not list
        or type(expected_critical) is not list
        or len(extension_oids) != len(set(extension_oids))
        or set(extension_oids) != set(expected_oids)
    ):
        _fail("DYNAMIC_SIGNER_EXTENSION", "dynamic signer extension OID set differs")
    critical_oids = sorted(
        extension.oid.dotted_string for extension in extensions if extension.critical
    )
    if set(critical_oids) != set(expected_critical):
        _fail("DYNAMIC_SIGNER_EXTENSION", "dynamic signer critical extension set differs")

    basic = _extension(certificate, x509.BasicConstraints, role=DYNAMIC_SIGNER_ROLE)
    basic_profile = dynamic_profile.get("basic_constraints")
    if (
        type(basic_profile) is not dict
        or basic.critical is not basic_profile.get("critical")
        or basic.value.ca is not basic_profile.get("ca")
        or basic.value.path_length is not None
        or raw_extension_values.get(x509.ExtensionOID.BASIC_CONSTRAINTS.dotted_string)
        != b"\x30\x00"
    ):
        _fail("DYNAMIC_SIGNER_BASIC_CONSTRAINTS", "dynamic signer BasicConstraints differ")

    key_usage = _extension(certificate, x509.KeyUsage, role=DYNAMIC_SIGNER_ROLE)
    key_usage_profile = dynamic_profile.get("key_usage")
    key_usage_values = {
        "digital_signature": key_usage.value.digital_signature,
        "content_commitment": key_usage.value.content_commitment,
        "key_encipherment": key_usage.value.key_encipherment,
        "data_encipherment": key_usage.value.data_encipherment,
        "key_agreement": key_usage.value.key_agreement,
        "key_cert_sign": key_usage.value.key_cert_sign,
        "crl_sign": key_usage.value.crl_sign,
    }
    true_key_usages = sorted(name for name, enabled in key_usage_values.items() if enabled)
    if (
        type(key_usage_profile) is not dict
        or key_usage.critical is not key_usage_profile.get("critical")
        or true_key_usages != sorted(key_usage_profile.get("exact_true_bits", []))
        or raw_extension_values.get(x509.ExtensionOID.KEY_USAGE.dotted_string)
        != b"\x03\x02\x07\x80"
    ):
        _fail("DYNAMIC_SIGNER_KEY_USAGE", "dynamic signer KeyUsage differs")

    eku = _extension(certificate, x509.ExtendedKeyUsage, role=DYNAMIC_SIGNER_ROLE)
    eku_profile = dynamic_profile.get("extended_key_usage")
    eku_oids = [oid.dotted_string for oid in eku.value]
    if (
        type(eku_profile) is not dict
        or eku.critical is not eku_profile.get("critical")
        or len(eku_oids) != len(set(eku_oids))
        or set(eku_oids) != set(eku_profile.get("exact_oid_set", []))
        or raw_extension_values.get(x509.ExtensionOID.EXTENDED_KEY_USAGE.dotted_string)
        != b"\x30\x0a\x06\x08\x2b\x06\x01\x05\x05\x07\x03\x08"
    ):
        _fail("DYNAMIC_SIGNER_EXTENDED_KEY_USAGE", "dynamic signer EKU differs")

    ski = _extension(certificate, x509.SubjectKeyIdentifier, role=DYNAMIC_SIGNER_ROLE)
    ski_profile = dynamic_profile.get("subject_key_identifier_profile")
    if (
        type(ski_profile) is not dict
        or ski.critical is not ski_profile.get("critical")
        or len(ski.value.digest) != ski_profile.get("octets")
    ):
        _fail("DYNAMIC_SIGNER_SKI", "dynamic signer SKI differs")

    aki = _extension(certificate, x509.AuthorityKeyIdentifier, role=DYNAMIC_SIGNER_ROLE)
    aki_profile = dynamic_profile.get("authority_key_identifier_profile")
    if (
        type(aki_profile) is not dict
        or aki.critical is not aki_profile.get("critical")
        or type(aki.value.key_identifier) is not bytes
        or aki.value.authority_cert_issuer is not None
        or aki.value.authority_cert_serial_number is not None
    ):
        _fail("DYNAMIC_SIGNER_AKI", "dynamic signer AKI differs")
    offline_ski = _extension(offline_ca, x509.SubjectKeyIdentifier, role=OFFLINE_CA_ROLE)
    if aki.value.key_identifier != offline_ski.value.digest:
        _fail("DYNAMIC_SIGNER_AKI", "dynamic signer AKI does not equal Offline R45 CA SKI")

    policies = _extension(certificate, x509.CertificatePolicies, role=DYNAMIC_SIGNER_ROLE)
    policy_oids = [policy.policy_identifier.dotted_string for policy in policies.value]
    if (
        policies.critical is not False
        or len(policy_oids) != len(set(policy_oids))
        or set(policy_oids) != set(dynamic_profile.get("certificate_policy_oid_set", []))
    ):
        _fail("DYNAMIC_SIGNER_POLICY", "dynamic signer certificate-policy set differs")

    aia = _extension(certificate, x509.AuthorityInformationAccess, role=DYNAMIC_SIGNER_ROLE)
    aia_profile = dynamic_profile.get("aia_profile")
    aia_values: dict[str, str] = {}
    if type(aia_profile) is not dict or aia.critical is not aia_profile.get("critical"):
        _fail("DYNAMIC_SIGNER_AIA", "dynamic signer AIA criticality differs")
    for access in aia.value:
        if type(access.access_location) is not x509.UniformResourceIdentifier:
            _fail("DYNAMIC_SIGNER_AIA", "dynamic signer AIA name type differs")
        method = access.access_method.dotted_string
        if method in aia_values:
            _fail("DYNAMIC_SIGNER_AIA", "dynamic signer AIA contains a duplicate method")
        aia_values[method] = access.access_location.value
    expected_aia = {
        x509.AuthorityInformationAccessOID.OCSP.dotted_string: aia_profile.get("ocsp_uri"),
        x509.AuthorityInformationAccessOID.CA_ISSUERS.dotted_string: aia_profile.get(
            "ca_issuers_uri"
        ),
    }
    if len(aia_values) != aia_profile.get("access_description_count") or aia_values != expected_aia:
        _fail("DYNAMIC_SIGNER_AIA", "dynamic signer AIA entries differ")

    crl_dp = _extension(certificate, x509.CRLDistributionPoints, role=DYNAMIC_SIGNER_ROLE)
    crl_profile = dynamic_profile.get("crl_distribution_point_profile")
    points = tuple(crl_dp.value)
    if (
        type(crl_profile) is not dict
        or crl_dp.critical is not crl_profile.get("critical")
        or len(points) != crl_profile.get("distribution_point_count")
    ):
        _fail("DYNAMIC_SIGNER_CRL_DP", "dynamic signer CRL distribution shape differs")
    point = points[0]
    if (
        point.relative_name is not None
        or point.reasons is not None
        or point.crl_issuer is not None
        or point.full_name is None
        or len(point.full_name) != crl_profile.get("full_name_uri_count")
        or type(point.full_name[0]) is not x509.UniformResourceIdentifier
        or point.full_name[0].value != crl_profile.get("uri")
    ):
        _fail("DYNAMIC_SIGNER_CRL_DP", "dynamic signer CRL distribution point differs")

    return {
        "certificate_der_sha256": _sha256(certificate_der),
        "certificate_der_octets": len(certificate_der),
        "serial_number_hex": serial.hex(),
        "subject_name_der_sha256": _sha256(subject_der),
        "issuer_name_der_sha256": _sha256(issuer_der),
        "subject_rdn_values": [{"oid": oid, "value": value} for oid, value in subject_attributes],
        "not_before_utc": not_before,
        "not_after_utc": not_after,
        "public_key_algorithm_oid": _RSA_ENCRYPTION_OID,
        "rsa_modulus_bits": public_key.key_size,
        "rsa_public_exponent": public_key.public_numbers().e,
        "certificate_signature_algorithm_oid": profile_v03.SHA384_WITH_RSA_OID,
        "subject_key_identifier_hex": bytes(ski.value.digest).hex(),
        "authority_key_identifier_hex": bytes(aki.value.key_identifier).hex(),
        "extension_oid_set": sorted(extension_oids),
        "critical_extension_oid_set": critical_oids,
        "key_usage_true_bits": true_key_usages,
        "extended_key_usage_oid_set": sorted(eku_oids),
        "certificate_policy_oid_set": sorted(policy_oids),
        "aia_by_method_oid": dict(sorted(aia_values.items())),
        "crl_distribution_point_uri": point.full_name[0].value,
        "basic_constraints_ca": basic.value.ca,
        "basic_constraints_path_length": basic.value.path_length,
        "certificate_signature_verified": False,
    }


def _assert_parser_profile_contract(payload: Mapping[str, object]) -> None:
    request = payload.get("timestamp_request_profile")
    response = payload.get("timestamp_response_profile")
    cms = payload.get("cms_profile")
    resources = payload.get("resource_limits")
    embedded = payload.get("embedded_certificate_set_profile")
    if not all(type(value) is dict for value in (request, response, cms, resources, embedded)):
        _fail("PROFILE_BINDING", "configured parser profiles are malformed")
    assert isinstance(request, dict)
    assert isinstance(response, dict)
    assert isinstance(cms, dict)
    assert isinstance(resources, dict)
    assert isinstance(embedded, dict)
    required = {
        "request": (
            request.get("nonce_required") is True
            and request.get("nonce_unsigned_magnitude_octets") == 16
            and request.get("nonce_first_magnitude_octet_nonzero") is True
            and request.get("nonce_positive") is True
        ),
        "response": (
            response.get("accepted_pki_statuses") == [0]
            and response.get("pki_status_string_present") is False
            and response.get("pki_fail_info_present") is False
            and response.get("timestamp_token_count") == 1
            and response.get("outer_response_encoding") == "BOUNDED-BER"
            and response.get("tst_info_encoding") == "STRICT-DER"
            and response.get("tst_info_version") == 1
            and response.get("ordering_value") is False
            and response.get("ordering_field_present") is False
            and response.get("tsa_directory_name_required") is True
            and response.get("tsa_name_must_match_selected_signer_subject") is True
            and response.get("extensions_present") is False
        ),
        "cms": (
            cms.get("content_type_oid") == profile_v03.PKCS7_SIGNED_DATA_OID
            and cms.get("encapsulated_content_type_oid") == profile_v03.TST_INFO_CONTENT_TYPE_OID
            and cms.get("digest_algorithm_oid") == profile_v03.SHA384_OID
            and cms.get("signature_algorithm_oid") == profile_v03.SHA384_WITH_RSA_OID
            and cms.get("signer_info_count") == 1
            and cms.get("unsigned_attributes_present") is False
            and cms.get("embedded_crls_present") is False
        ),
        "resources": (
            resources.get("maximum_timestamp_response_bytes")
            == profile_v03.MAX_TIMESTAMP_RESPONSE_BYTES
            and resources.get("maximum_tst_info_der_bytes") == profile_v03.MAX_TST_INFO_DER_BYTES
            and resources.get("outer_ber_maximum_depth")
            == legacy_v01.MAX_RFC3161_RESPONSE_BER_DEPTH
            and resources.get("outer_ber_maximum_nodes")
            == legacy_v01.MAX_RFC3161_RESPONSE_BER_NODES
            and resources.get("maximum_certificate_count") == profile_v03.MAX_CERTIFICATE_COUNT
            and resources.get("maximum_certificate_der_bytes_each")
            == profile_v03.MAX_CERTIFICATE_DER_BYTES
            and resources.get("maximum_certificate_der_bytes_aggregate")
            == profile_v03.MAX_CERTIFICATE_AGGREGATE_DER_BYTES
            and resources.get("maximum_signature_octets") == profile_v03.MAX_SIGNATURE_OCTETS
            and resources.get("maximum_serial_number_octets")
            == profile_v03.MAX_SERIAL_NUMBER_OCTETS
        ),
        "embedded": (
            embedded.get("encoding_semantics") == "UNORDERED-CERTIFICATE-SET"
            and embedded.get("duplicate_certificates_allowed") is False
            and embedded.get("unknown_extra_certificates_allowed") is False
            and embedded.get("auxiliary_pair_all_or_none") is True
            and embedded.get("auxiliary_pair_inert") is True
            and embedded.get("auxiliary_pair_may_change_primary_result") is False
        ),
    }
    failed = sorted(name for name, passed in required.items() if not passed)
    if failed:
        _fail("PROFILE_BINDING", f"configured parser contract differs: {','.join(failed)}")
    if (
        legacy_v01.plan_v01.GLOBALSIGN_TSA_POLICY_OID != profile_v03.R45_TSA_POLICY_OID
        or legacy_v01.plan_v01.SHA256_OID != profile_v03.SHA256_OID
        or legacy_v01.plan_v01.SHA384_OID != profile_v03.SHA384_OID
        or legacy_v01.plan_v01.SHA384_WITH_RSA_OID != profile_v03.SHA384_WITH_RSA_OID
        or legacy_v01.plan_v01.MAXIMUM_ACCURACY_MICROSECONDS
        != response.get("maximum_accuracy_microseconds")
    ):
        _fail("PROFILE_BINDING", "legacy low-level parser constants differ from v0.3")


def _parse_tst_info(
    tst_info_der: bytes,
    *,
    profile_payload: Mapping[str, object],
) -> tuple[dict[str, object], bytes]:
    try:
        observed = legacy_v01._parse_tst_info(tst_info_der)
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="TSTINFO")
    response_profile = profile_payload["timestamp_response_profile"]
    request_profile = profile_payload["timestamp_request_profile"]
    assert isinstance(response_profile, dict)
    assert isinstance(request_profile, dict)
    if (
        observed.get("tst_info_version") != response_profile.get("tst_info_version")
        or observed.get("tsa_policy_oid") != request_profile.get("tsa_policy_oid")
        or observed.get("message_imprint_algorithm_oid")
        != request_profile.get("message_imprint_algorithm_oid")
        or observed.get("nonce_magnitude_octets")
        != request_profile.get("nonce_unsigned_magnitude_octets")
        or observed.get("ordering") is not response_profile.get("ordering_value")
        or observed.get("extensions_present") is not response_profile.get("extensions_present")
        or observed.get("tsa_name_present") is not True
    ):
        _fail("TSTINFO_PROFILE", "TSTInfo semantics differ from configured profile")
    accuracy = observed.get("accuracy_microseconds")
    if type(accuracy) is not int or not int(
        response_profile.get("minimum_accuracy_microseconds", -1)
    ) <= accuracy <= int(response_profile.get("maximum_accuracy_microseconds", -1)):
        _fail("TSTINFO_PROFILE", "TSTInfo accuracy differs from configured profile")

    root = _parse_single(tst_info_der, allow_indefinite=False)
    tsa_fields = [
        child
        for child in root.children
        if child.tag_class == legacy_v01._CONTEXT and child.tag_number == 0
    ]
    if len(tsa_fields) != 1:
        _fail("TSTINFO_TSA_NAME", "TSTInfo does not contain exactly one TSA field")
    tsa = tsa_fields[0]
    if (
        not tsa.constructed
        or len(tsa.children) != 1
        or tsa.children[0].tag_class != legacy_v01._CONTEXT
        or tsa.children[0].tag_number != 4
        or not tsa.children[0].constructed
        or len(tsa.children[0].children) != 1
    ):
        _fail("TSTINFO_TSA_NAME", "TSTInfo TSA directoryName shape differs")
    tsa_name = tsa.children[0].children[0]
    _name_attributes(tst_info_der, tsa_name, name="TSTInfo TSA Name")
    return observed, _encoded(tst_info_der, tsa_name)


@dataclass(frozen=True, slots=True)
class _ParsedResponse:
    bindings: dict[str, object]
    cms_content_info_ber: bytes
    tst_info_der: bytes
    signed_attributes_der: bytes
    signature_octets: bytes
    certificates: tuple[bytes, ...]
    tsa_name_der: bytes


def _parse_response(
    response_bytes: bytes,
    *,
    profile_payload: Mapping[str, object],
) -> _ParsedResponse:
    if not response_bytes or len(response_bytes) > profile_v03.MAX_TIMESTAMP_RESPONSE_BYTES:
        _fail("RESOURCE_LIMIT", "timestamp response is empty or exceeds its byte cap")
    root = _parse_single(response_bytes, allow_indefinite=True)
    _expect(
        root,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SEQUENCE,
        constructed=True,
        code="TIMESTAMP_RESPONSE_SHAPE",
        name="TimeStampResp",
    )
    if len(root.children) != 2:
        _fail("TIMESTAMP_RESPONSE_SHAPE", "TimeStampResp must contain status and one token")
    try:
        pki_status = legacy_v01._parse_pki_status(response_bytes, root.children[0])
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="TIMESTAMP_RESPONSE")

    content_info = root.children[1]
    _expect(
        content_info,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SEQUENCE,
        constructed=True,
        code="CMS_CONTENT_INFO_SHAPE",
        name="CMS ContentInfo",
    )
    if len(content_info.children) != 2:
        _fail("CMS_CONTENT_INFO_SHAPE", "CMS ContentInfo field count differs")
    content_type_oid = _oid(
        response_bytes,
        content_info.children[0],
        code="CMS_CONTENT_INFO_SHAPE",
        name="CMS ContentInfo contentType",
    )
    if content_type_oid != profile_v03.PKCS7_SIGNED_DATA_OID:
        _fail("CMS_CONTENT_TYPE", "CMS ContentInfo is not signedData")
    explicit = content_info.children[1]
    _expect(
        explicit,
        tag_class=legacy_v01._CONTEXT,
        tag_number=0,
        constructed=True,
        code="CMS_CONTENT_INFO_SHAPE",
        name="CMS explicit content",
    )
    if len(explicit.children) != 1:
        _fail("CMS_CONTENT_INFO_SHAPE", "CMS explicit content cardinality differs")
    signed_data = explicit.children[0]
    _expect(
        signed_data,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SEQUENCE,
        constructed=True,
        code="CMS_SIGNED_DATA_SHAPE",
        name="CMS SignedData",
    )
    if len(signed_data.children) != 5:
        _fail("CMS_SIGNED_DATA_SHAPE", "CMS SignedData field count differs")
    try:
        signed_data_version = legacy_v01._integer_value(
            response_bytes,
            signed_data.children[0],
            code="CMS_SIGNED_DATA_VERSION",
            name="CMS SignedData version",
        )
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="CMS")
    if signed_data_version != 3:
        _fail("CMS_SIGNED_DATA_VERSION", "CMS SignedData version is not 3")

    digest_algorithms = signed_data.children[1]
    _expect(
        digest_algorithms,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SET,
        constructed=True,
        code="CMS_DIGEST_ALGORITHMS",
        name="CMS digestAlgorithms",
    )
    if len(digest_algorithms.children) != 1:
        _fail("CMS_DIGEST_ALGORITHMS", "CMS digestAlgorithms cardinality differs")
    _algorithm(
        response_bytes,
        digest_algorithms.children[0],
        oid=profile_v03.SHA384_OID,
        parameters="ABSENT",
        code="CMS_DIGEST_ALGORITHMS",
        name="CMS SignedData digest",
    )

    encap = signed_data.children[2]
    _expect(
        encap,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SEQUENCE,
        constructed=True,
        code="CMS_ENCAP_CONTENT_SHAPE",
        name="CMS EncapsulatedContentInfo",
    )
    if len(encap.children) != 2:
        _fail("CMS_ENCAP_CONTENT_SHAPE", "CMS EncapsulatedContentInfo field count differs")
    econtent_type = _oid(
        response_bytes,
        encap.children[0],
        code="CMS_ENCAP_CONTENT_SHAPE",
        name="CMS eContentType",
    )
    if econtent_type != profile_v03.TST_INFO_CONTENT_TYPE_OID:
        _fail("CMS_ECONTENT_TYPE", "CMS eContentType is not TSTInfo")
    econtent = encap.children[1]
    _expect(
        econtent,
        tag_class=legacy_v01._CONTEXT,
        tag_number=0,
        constructed=True,
        code="CMS_ECONTENT_SHAPE",
        name="CMS eContent",
    )
    if len(econtent.children) != 1:
        _fail("CMS_ECONTENT_SHAPE", "CMS eContent cardinality differs")
    try:
        tst_info_der = bytes(legacy_v01._flatten_octet_string(response_bytes, econtent.children[0]))
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="CMS")
    tst_info, tsa_name_der = _parse_tst_info(tst_info_der, profile_payload=profile_payload)

    certificate_set = signed_data.children[3]
    _expect(
        certificate_set,
        tag_class=legacy_v01._CONTEXT,
        tag_number=0,
        constructed=True,
        code="CMS_CERTIFICATE_SET_SHAPE",
        name="CMS CertificateSet",
    )
    certificate_count = len(certificate_set.children)
    if not 1 <= certificate_count <= profile_v03.MAX_CERTIFICATE_COUNT:
        _fail("CMS_CERTIFICATE_COUNT", "CMS certificate count is outside its cap")
    certificates: list[bytes] = []
    total_certificate_octets = 0
    seen: set[str] = set()
    for node in certificate_set.children:
        _expect(
            node,
            tag_class=legacy_v01._UNIVERSAL,
            tag_number=legacy_v01._SEQUENCE,
            constructed=True,
            code="CMS_CERTIFICATE_SET_SHAPE",
            name="CMS certificate choice",
        )
        certificate = _encoded(response_bytes, node)
        if len(certificate) > profile_v03.MAX_CERTIFICATE_DER_BYTES:
            _fail("CMS_CERTIFICATE_SIZE", "CMS certificate exceeds its byte cap")
        total_certificate_octets += len(certificate)
        if total_certificate_octets > profile_v03.MAX_CERTIFICATE_AGGREGATE_DER_BYTES:
            _fail("CMS_CERTIFICATE_SIZE", "CMS certificate set exceeds its byte cap")
        _require_der(
            certificate,
            _parse_single(certificate, allow_indefinite=False),
            code="CMS_CERTIFICATE_DER",
        )
        digest = _sha256(certificate)
        if digest in seen:
            _fail("CMS_CERTIFICATE_DUPLICATE", "CMS CertificateSet contains duplicate DER")
        seen.add(digest)
        certificates.append(certificate)

    signer_infos = signed_data.children[4]
    _expect(
        signer_infos,
        tag_class=legacy_v01._UNIVERSAL,
        tag_number=legacy_v01._SET,
        constructed=True,
        code="CMS_SIGNER_INFO_COUNT",
        name="CMS signerInfos",
    )
    if len(signer_infos.children) != 1:
        _fail("CMS_SIGNER_INFO_COUNT", "CMS signerInfos cardinality differs")
    signer_info = signer_infos.children[0]
    try:
        signer = legacy_v01._parse_signer_info(response_bytes, signer_info)
    except legacy_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        _normalize_legacy_error(exc, prefix="CMS")
    if signer.get("cms_message_digest_sha384") != hashlib.sha384(tst_info_der).hexdigest():
        _fail("CMS_MESSAGE_DIGEST", "CMS messageDigest differs from exact TSTInfo")
    signed_attributes_der = signer.pop("cms_signed_attributes_der_for_signature", None)
    if type(signed_attributes_der) is not bytes:
        _fail("CMS_SIGNED_ATTRIBUTES", "CMS signedAttrs signature input is absent")
    if len(signer_info.children) != 6:
        _fail("CMS_SIGNER_INFO_SHAPE", "CMS SignerInfo field count differs")
    signature_node = signer_info.children[5]
    signature_octets = _content(response_bytes, signature_node)
    if not signature_octets or len(signature_octets) > profile_v03.MAX_SIGNATURE_OCTETS:
        _fail("CMS_SIGNATURE_SIZE", "CMS signature is empty or exceeds its byte cap")

    return _ParsedResponse(
        bindings={
            "pki_status": pki_status,
            "cms_content_type_oid": content_type_oid,
            "signed_data_version": signed_data_version,
            "cms_digest_algorithm_oid": profile_v03.SHA384_OID,
            "encapsulated_content_type_oid": econtent_type,
            "embedded_certificate_count": certificate_count,
            "embedded_crl_count": 0,
            "signer_info_count": 1,
            **signer,
            **tst_info,
        },
        cms_content_info_ber=_encoded(response_bytes, content_info),
        tst_info_der=tst_info_der,
        signed_attributes_der=bytes(signed_attributes_der),
        signature_octets=signature_octets,
        certificates=tuple(certificates),
        tsa_name_der=tsa_name_der,
    )


def _certificate_identity(certificate_der: bytes, *, role: str) -> dict[str, object]:
    nodes = _certificate_nodes(certificate_der, role=role)
    serial = _integer_magnitude(
        certificate_der,
        nodes.serial,
        code="CERTIFICATE_SERIAL",
        name=f"{role} serial",
        maximum_octets=profile_v03.MAX_SERIAL_NUMBER_OCTETS,
    )
    return {
        "serial_hex": serial.hex(),
        "issuer_name_der": _encoded(certificate_der, nodes.issuer),
        "subject_name_der": _encoded(certificate_der, nodes.subject),
    }


def _validate_material_profile_binding(
    profile_payload: Mapping[str, object],
    profile_snapshot: _ProfileSnapshot,
) -> None:
    records = profile_payload.get("provider_material_artifacts")
    if type(records) is not list:
        _fail("PROFILE_MATERIAL_BINDING", "profile material records are malformed")
    by_key: dict[str, Mapping[str, object]] = {}
    for record in records:
        if type(record) is not dict or type(record.get("artifact_key")) is not str:
            _fail("PROFILE_MATERIAL_BINDING", "profile material record shape differs")
        key = str(record["artifact_key"])
        if key in by_key:
            _fail("PROFILE_MATERIAL_BINDING", "profile material record is duplicated")
        by_key[key] = record
    material = _material_dict(profile_snapshot)
    if set(by_key) != set(material):
        _fail("PROFILE_MATERIAL_BINDING", "profile material record set differs")
    for key, raw in material.items():
        record = by_key[key]
        if record.get("sha256") != _sha256(raw) or record.get("octets") != len(raw):
            _fail("PROFILE_MATERIAL_BINDING", f"profile material {key!r} identity differs")


def _assign_certificate_roles(
    parsed: _ParsedResponse,
    *,
    profile_payload: Mapping[str, object],
    profile_snapshot: _ProfileSnapshot,
) -> tuple[tuple[tuple[str, bytes], ...], dict[str, object]]:
    material = _material_dict(profile_snapshot)
    fixed = {role: material[key] for role, key in _FIXED_ROLE_TO_ARTIFACT_KEY.items()}
    fixed_hashes = {role: _sha256(raw) for role, raw in fixed.items()}
    embedded_profile = profile_payload.get("embedded_certificate_set_profile")
    dynamic_profile = profile_payload.get("dynamic_signer_profile")
    if type(embedded_profile) is not dict or type(dynamic_profile) is not dict:
        _fail("PROFILE_BINDING", "certificate role profile is malformed")
    if dynamic_profile.get("issuer_certificate_der_sha256") != fixed_hashes[OFFLINE_CA_ROLE]:
        _fail("PROFILE_BINDING", "dynamic signer issuer pin differs from material bytes")
    if embedded_profile.get("auxiliary_cross_der_sha256") != fixed_hashes[CROSS_CERTIFICATE_ROLE]:
        _fail("PROFILE_BINDING", "auxiliary cross-certificate pin differs")
    if embedded_profile.get("auxiliary_r6_root_der_sha256") != fixed_hashes[R6_ROOT_ROLE]:
        _fail("PROFILE_BINDING", "auxiliary R6-root pin differs")

    assigned: dict[str, bytes] = {}
    unassigned: list[bytes] = []
    for certificate in parsed.certificates:
        matching_roles = [role for role, exact in fixed.items() if certificate == exact]
        if len(matching_roles) > 1:
            _fail("CERT_ROLE_SET", "one fixed certificate matches multiple roles")
        if matching_roles:
            role = matching_roles[0]
            if role in assigned:
                _fail("CERT_ROLE_SET", f"CMS contains duplicate role {role}")
            assigned[role] = certificate
        else:
            unassigned.append(certificate)

    selected: list[bytes] = []
    ess_hash = parsed.bindings.get("ess_cert_id_v2_sha256")
    sid_issuer_hash = parsed.bindings.get("signer_identifier_issuer_name_der_sha256")
    sid_serial = parsed.bindings.get("signer_identifier_serial_hex")
    if (
        type(ess_hash) is not str
        or _SHA256_HEX.fullmatch(ess_hash) is None
        or type(sid_issuer_hash) is not str
        or _SHA256_HEX.fullmatch(sid_issuer_hash) is None
        or type(sid_serial) is not str
    ):
        _fail("DYNAMIC_SIGNER_SELECTION", "CMS signer identity fields are malformed")
    for candidate in unassigned:
        identity = _certificate_identity(candidate, role="UNASSIGNED_CERTIFICATE")
        if (
            _sha256(candidate) == ess_hash
            and _sha256(identity["issuer_name_der"]) == sid_issuer_hash
            and identity["serial_hex"] == sid_serial
        ):
            selected.append(candidate)
    if len(selected) != 1:
        _fail(
            "DYNAMIC_SIGNER_SELECTION",
            "SID and ESSCertIDv2 do not select exactly one dynamic leaf",
        )
    if len(unassigned) != 1:
        _fail("CERT_ROLE_SET", "CMS contains an unknown extra certificate")
    dynamic_leaf = selected[0]
    assigned[DYNAMIC_SIGNER_ROLE] = dynamic_leaf

    present_roles = [role for role in _ROLE_ORDER if role in assigned]
    accepted_role_sets = embedded_profile.get("accepted_role_sets")
    if type(accepted_role_sets) is not list or not all(
        type(item) is list and all(type(role) is str for role in item)
        for item in accepted_role_sets
    ):
        _fail("PROFILE_BINDING", "accepted certificate role sets are malformed")
    if present_roles not in accepted_role_sets:
        _fail("CERT_ROLE_SET", "CMS embedded certificate role set is not configured")
    auxiliary_present = {
        CROSS_CERTIFICATE_ROLE in assigned,
        R6_ROOT_ROLE in assigned,
    }
    if len(auxiliary_present) != 1:
        _fail("CERT_ROLE_SET", "auxiliary cross-certificate and R6 root are not all-or-none")

    dynamic = _validate_dynamic_signer(
        dynamic_leaf,
        offline_ca_der=fixed[OFFLINE_CA_ROLE],
        dynamic_profile=dynamic_profile,
    )
    dynamic_identity = _certificate_identity(dynamic_leaf, role=DYNAMIC_SIGNER_ROLE)
    if parsed.tsa_name_der != dynamic_identity["subject_name_der"]:
        _fail("TSTINFO_TSA_SIGNER_MISMATCH", "TSTInfo TSA Name differs from leaf subject Name")
    if (
        _sha256(dynamic_leaf) != parsed.bindings.get("ess_cert_id_v2_sha256")
        or _sha256(dynamic_identity["issuer_name_der"])
        != parsed.bindings.get("ess_issuer_name_der_sha256")
        or dynamic_identity["serial_hex"] != parsed.bindings.get("ess_issuer_serial_hex")
    ):
        _fail("DYNAMIC_SIGNER_SELECTION", "ESSCertIDv2 does not identify the selected leaf")

    ordered = tuple((role, assigned[role]) for role in present_roles)
    return ordered, dynamic


def _false_states() -> dict[str, bool]:
    return {field: False for field in _FALSE_STATE_FIELDS}


def _snapshot_body(
    *,
    profile_snapshot: _ProfileSnapshot,
    profile_payload: Mapping[str, object],
    parsed: _ParsedResponse,
    parts: _SemanticParts,
    dynamic_signer: Mapping[str, object],
) -> dict[str, object]:
    material_body_hash = profile_payload.get("provider_material_observation_body_sha256")
    if type(material_body_hash) is not str or _SHA256_HEX.fullmatch(material_body_hash) is None:
        _fail("PROFILE_MATERIAL_BINDING", "provider material body identity is absent")
    certificate_records = [
        {"role": role, "octets": len(raw), "der_sha256": _sha256(raw)}
        for role, raw in parts.role_certificates
    ]
    semantics = dict(parsed.bindings)
    semantics["embedded_certificate_sha256"] = [
        record["der_sha256"] for record in certificate_records
    ]
    semantics["embedded_certificate_roles"] = [record["role"] for record in certificate_records]
    return {
        "schema_version": R45_RESPONSE_SEMANTIC_V02_SCHEMA_VERSION,
        "semantic_state": R45_RESPONSE_SEMANTIC_STATE,
        "configured_provider_profile_id": profile_payload["provider_profile_id"],
        "configured_provider_profile_file_sha256": _sha256(profile_snapshot.raw),
        "provider_material_observation_file_sha256": _sha256(profile_snapshot.material_raw),
        "provider_material_observation_body_sha256": material_body_hash,
        "timestamp_response": {
            "octets": len(parts.response),
            "sha256": _sha256(parts.response),
        },
        "cms_verification_material": {
            "cms_content_info_ber_octets": len(parts.cms_content_info_ber),
            "cms_content_info_ber_sha256": _sha256(parts.cms_content_info_ber),
            "tst_info_der_octets": len(parts.tst_info_der),
            "tst_info_der_sha256": _sha256(parts.tst_info_der),
            "signed_attributes_der_for_signature_octets": len(parts.signed_attributes_der),
            "signed_attributes_der_for_signature_sha256": _sha256(parts.signed_attributes_der),
            "signature_octets": len(parts.signature_octets),
            "signature_sha256": _sha256(parts.signature_octets),
            "selected_dynamic_signer_der_sha256": _sha256(
                dict(parts.role_certificates)[DYNAMIC_SIGNER_ROLE]
            ),
        },
        "embedded_certificates": certificate_records,
        "semantics": semantics,
        "dynamic_signer": dict(dynamic_signer),
        "limitations": [
            "UNTRUSTED_RESPONSE_BYTES",
            "CMS_SIGNATURE_NOT_VERIFIED",
            "DYNAMIC_SIGNER_CERTIFICATE_SIGNATURE_NOT_VERIFIED",
            "CERTIFICATE_PATH_NOT_VALIDATED",
            "REVOCATION_NOT_VALIDATED",
            "TEMPORAL_VALIDITY_NOT_EVALUATED",
            "PROJECT_REQUEST_RESPONSE_MATCH_NOT_EVALUATED",
            "SAME_PRIVILEGE_MODIFY_RESTORE_NOT_EXCLUDED",
        ],
        **_false_states(),
    }


def _seal_snapshot_body(body: Mapping[str, object]) -> bytes:
    payload = dict(body)
    payload["response_semantic_snapshot_body_sha256"] = _sha256(
        _canonical_json_bytes(body, name="response semantic snapshot body")
    )
    return _canonical_json_bytes(payload, name="response semantic snapshot")


def _validate_snapshot_raw(raw: object) -> dict[str, Any]:
    payload = _strict_snapshot_json(raw)
    expected_keys = {
        "schema_version",
        "semantic_state",
        "configured_provider_profile_id",
        "configured_provider_profile_file_sha256",
        "provider_material_observation_file_sha256",
        "provider_material_observation_body_sha256",
        "timestamp_response",
        "cms_verification_material",
        "embedded_certificates",
        "semantics",
        "dynamic_signer",
        "limitations",
        *_FALSE_STATE_FIELDS,
        "response_semantic_snapshot_body_sha256",
    }
    if set(payload) != expected_keys:
        _fail("SNAPSHOT_KEYS", "response semantic snapshot key set differs")
    if (
        payload.get("schema_version") != R45_RESPONSE_SEMANTIC_V02_SCHEMA_VERSION
        or payload.get("semantic_state") != R45_RESPONSE_SEMANTIC_STATE
        or payload.get("configured_provider_profile_id")
        != profile_v03.R45_CONFIGURED_PROVIDER_PROFILE_ID
    ):
        _fail("SNAPSHOT_IDENTITY", "response semantic snapshot identity differs")
    for field in _FALSE_STATE_FIELDS:
        if payload.get(field) is not False:
            _fail("SNAPSHOT_AUTHORITY", f"forbidden state {field} is not false")
    limitations = payload.get("limitations")
    if (
        type(limitations) is not list
        or not limitations
        or any(type(code) is not str or not code for code in limitations)
        or len(limitations) != len(set(limitations))
    ):
        _fail("SNAPSHOT_LIMITATIONS", "snapshot limitations are malformed")
    body_hash = payload.get("response_semantic_snapshot_body_sha256")
    if type(body_hash) is not str or _SHA256_HEX.fullmatch(body_hash) is None:
        _fail("SNAPSHOT_BODY_HASH", "snapshot body digest is absent")
    body = dict(payload)
    del body["response_semantic_snapshot_body_sha256"]
    if body_hash != _sha256(_canonical_json_bytes(body, name="response semantic snapshot body")):
        _fail("SNAPSHOT_BODY_HASH", "snapshot body digest differs")
    return payload


def _derive_expected(
    response_bytes: bytes,
    *,
    profile_snapshot: _ProfileSnapshot,
) -> tuple[_SemanticParts, dict[str, object], bytes]:
    profile_payload = _profile_payload(profile_snapshot)
    _assert_parser_profile_contract(profile_payload)
    _validate_material_profile_binding(profile_payload, profile_snapshot)
    parsed = _parse_response(response_bytes, profile_payload=profile_payload)
    role_certificates, dynamic_signer = _assign_certificate_roles(
        parsed,
        profile_payload=profile_payload,
        profile_snapshot=profile_snapshot,
    )
    parts = _SemanticParts(
        response=bytes(response_bytes),
        cms_content_info_ber=bytes(parsed.cms_content_info_ber),
        tst_info_der=bytes(parsed.tst_info_der),
        signed_attributes_der=bytes(parsed.signed_attributes_der),
        signature_octets=bytes(parsed.signature_octets),
        role_certificates=tuple((role, bytes(raw)) for role, raw in role_certificates),
    )
    aggregate = sum(
        len(raw)
        for raw in (
            parts.response,
            parts.cms_content_info_ber,
            parts.tst_info_der,
            parts.signed_attributes_der,
            parts.signature_octets,
            *(raw for _, raw in parts.role_certificates),
        )
    )
    if aggregate > profile_v03.MAX_TRANSACTION_EVIDENCE_BYTES:
        _fail("RESOURCE_LIMIT", "sealed response semantic material exceeds its aggregate cap")
    body = _snapshot_body(
        profile_snapshot=profile_snapshot,
        profile_payload=profile_payload,
        parsed=parsed,
        parts=parts,
        dynamic_signer=dynamic_signer,
    )
    raw = _seal_snapshot_body(body)
    _validate_snapshot_raw(raw)
    return parts, body, raw


def _artifact_seal(
    raw: bytes,
    profile_snapshot: _ProfileSnapshot,
    parts: _SemanticParts,
) -> bytes:
    digest = hashlib.sha256()
    digest.update(_SEAL_DOMAIN)
    for item in (
        raw,
        profile_snapshot.raw,
        profile_snapshot.material_raw,
        *(value for _, value in profile_snapshot.material_parts),
        parts.response,
        parts.cms_content_info_ber,
        parts.tst_info_der,
        parts.signed_attributes_der,
        parts.signature_octets,
        *(value for _, value in parts.role_certificates),
    ):
        digest.update(len(item).to_bytes(8, "big"))
        digest.update(item)
    for role, _ in parts.role_certificates:
        encoded_role = role.encode("ascii", errors="strict")
        digest.update(len(encoded_role).to_bytes(8, "big"))
        digest.update(encoded_role)
    return digest.digest()


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class _CheckedFalse:
    __slots__ = ("_field",)

    def __init__(self, field: str) -> None:
        self._field = field

    def __get__(self, instance: object, _owner: object) -> bool | _CheckedFalse:
        if instance is None:
            return self
        _, payload, _, _ = _snapshot_parts(instance)
        if payload.get(self._field) is not False:
            _fail("SNAPSHOT_AUTHORITY", f"forbidden state {self._field} differs")
        return False


class FH1RFC3161R45UnvalidatedResponseSemanticSnapshotV02(_FactoryArtifact):
    """Immutable exact-byte snapshot; never an RFC 3161 validity result."""

    __slots__ = (
        "_canonical_bytes",
        "_configured_profile",
        "_parts",
        "_profile_snapshot",
        "_provenance",
        "_seal",
    )

    def canonical_json_bytes(self) -> bytes:
        raw, _, _, _ = _snapshot_parts(self)
        return bytes(raw)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def bindings(self) -> Mapping[str, object]:
        _, payload, _, _ = _snapshot_parts(self)
        frozen = _deep_freeze(payload)
        assert isinstance(frozen, Mapping)
        return frozen

    @property
    def exact_response_bytes(self) -> bytes:
        _, _, parts, _ = _snapshot_parts(self)
        return bytes(parts.response)

    @property
    def cms_content_info_ber(self) -> bytes:
        _, _, parts, _ = _snapshot_parts(self)
        return bytes(parts.cms_content_info_ber)

    @property
    def tst_info_der(self) -> bytes:
        _, _, parts, _ = _snapshot_parts(self)
        return bytes(parts.tst_info_der)

    @property
    def cms_signed_attributes_der_for_signature(self) -> bytes:
        _, _, parts, _ = _snapshot_parts(self)
        return bytes(parts.signed_attributes_der)

    @property
    def cms_signature_octets(self) -> bytes:
        _, _, parts, _ = _snapshot_parts(self)
        return bytes(parts.signature_octets)

    @property
    def embedded_certificate_der_by_role(self) -> Mapping[str, bytes]:
        _, _, parts, _ = _snapshot_parts(self)
        return MappingProxyType({role: bytes(raw) for role, raw in parts.role_certificates})

    @property
    def selected_dynamic_signer_certificate_der(self) -> bytes:
        return bytes(self.embedded_certificate_der_by_role[DYNAMIC_SIGNER_ROLE])

    @property
    def configured_provider_profile_file_bytes(self) -> bytes:
        _, _, _, profile_snapshot = _snapshot_parts(self)
        return bytes(profile_snapshot.raw)

    network_activity = _CheckedFalse("network_activity")
    request_response_match_evaluated = _CheckedFalse("request_response_match_evaluated")
    configured_project_request_preimage_used = _CheckedFalse(
        "configured_project_request_preimage_used"
    )
    cms_signature_validated = _CheckedFalse("cms_signature_validated")
    dynamic_signer_certificate_signature_validated = _CheckedFalse(
        "dynamic_signer_certificate_signature_validated"
    )
    certificate_path_validated = _CheckedFalse("certificate_path_validated")
    dynamic_signer_status_evaluated = _CheckedFalse("dynamic_signer_status_evaluated")
    crl_currentness_evaluated = _CheckedFalse("crl_currentness_evaluated")
    revocation_validated = _CheckedFalse("revocation_validated")
    temporal_validity_evaluated = _CheckedFalse("temporal_validity_evaluated")
    external_time_established = _CheckedFalse("external_time_established")
    timestamp_token_validated = _CheckedFalse("timestamp_token_validated")
    validation_performed = _CheckedFalse("validation_performed")
    report_issuance_allowed = _CheckedFalse("report_issuance_allowed")
    report_issued = _CheckedFalse("report_issued")
    external_anchor_validated = _CheckedFalse("external_anchor_validated")
    authorization_issued = _CheckedFalse("authorization_issued")
    research_execution_allowed = _CheckedFalse("research_execution_allowed")
    production_qualified = _CheckedFalse("production_qualified")
    dynamic_response_profile_empirically_confirmed = _CheckedFalse(
        "dynamic_response_profile_empirically_confirmed"
    )
    scientific_claim_authorized = _CheckedFalse("scientific_claim_authorized")
    machine_equivalence_established = _CheckedFalse("machine_equivalence_established")
    cross_machine_pooling_allowed = _CheckedFalse("cross_machine_pooling_allowed")


def _snapshot_parts(
    snapshot: object,
) -> tuple[bytes, dict[str, Any], _SemanticParts, _ProfileSnapshot]:
    if type(snapshot) is not FH1RFC3161R45UnvalidatedResponseSemanticSnapshotV02:
        raise TypeError(
            "snapshot must have exact type FH1RFC3161R45UnvalidatedResponseSemanticSnapshotV02"
        )
    if getattr(snapshot, "_provenance", None) is not _SNAPSHOT_PROVENANCE:
        _fail("SNAPSHOT_PROVENANCE", "response semantic snapshot was not factory-issued")
    raw = getattr(snapshot, "_canonical_bytes", None)
    configured_profile = getattr(snapshot, "_configured_profile", None)
    stored_profile_snapshot = getattr(snapshot, "_profile_snapshot", None)
    stored_parts = getattr(snapshot, "_parts", None)
    seal = getattr(snapshot, "_seal", None)
    if (
        type(raw) is not bytes
        or type(configured_profile) is not profile_v03.R45ConfiguredProviderProfileV03
        or type(stored_profile_snapshot) is not _ProfileSnapshot
        or type(stored_parts) is not _SemanticParts
        or type(seal) is not bytes
    ):
        _fail("SNAPSHOT_SEAL", "response semantic snapshot seal is incomplete")
    current_profile_snapshot = _profile_snapshot(
        configured_profile,
        exact_configured_profile_file_bytes=stored_profile_snapshot.raw,
    )
    if current_profile_snapshot != stored_profile_snapshot:
        _fail("PROFILE_DRIFT", "configured profile or provider material changed")
    expected_parts, _, expected_raw = _derive_expected(
        stored_parts.response,
        profile_snapshot=current_profile_snapshot,
    )
    if expected_parts != stored_parts or expected_raw != raw:
        _fail("SNAPSHOT_REPLAY", "response semantic snapshot differs from exact replay")
    if seal != _artifact_seal(raw, current_profile_snapshot, stored_parts):
        _fail("SNAPSHOT_SEAL", "response semantic snapshot seal differs")
    payload = _validate_snapshot_raw(raw)
    return bytes(raw), payload, stored_parts, current_profile_snapshot


def _issue_snapshot(
    *,
    configured_profile: profile_v03.R45ConfiguredProviderProfileV03,
    profile_snapshot: _ProfileSnapshot,
    parts: _SemanticParts,
    raw: bytes,
) -> FH1RFC3161R45UnvalidatedResponseSemanticSnapshotV02:
    seal = _artifact_seal(raw, profile_snapshot, parts)
    result = object.__new__(FH1RFC3161R45UnvalidatedResponseSemanticSnapshotV02)
    object.__setattr__(result, "_canonical_bytes", bytes(raw))
    object.__setattr__(result, "_configured_profile", configured_profile)
    object.__setattr__(result, "_profile_snapshot", profile_snapshot)
    object.__setattr__(result, "_parts", parts)
    object.__setattr__(result, "_seal", seal)
    object.__setattr__(result, "_provenance", _SNAPSHOT_PROVENANCE)
    _snapshot_parts(result)
    return result


def parse_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v02(
    response_bytes: object,
    *,
    configured_profile: profile_v03.R45ConfiguredProviderProfileV03,
    exact_configured_profile_file_bytes: object,
) -> FH1RFC3161R45UnvalidatedResponseSemanticSnapshotV02:
    """Parse exact response bytes into a sealed, permanently unvalidated snapshot."""

    response = _bounded_exact_bytes(
        response_bytes,
        name="timestamp response bytes",
        maximum=profile_v03.MAX_TIMESTAMP_RESPONSE_BYTES,
    )
    before = _profile_snapshot(
        configured_profile,
        exact_configured_profile_file_bytes=exact_configured_profile_file_bytes,
    )
    parts, _, raw = _derive_expected(response, profile_snapshot=before)
    if not _profile_snapshot_unchanged(configured_profile, before):
        _fail("PROFILE_TOCTOU", "configured profile changed during response parsing")
    return _issue_snapshot(
        configured_profile=configured_profile,
        profile_snapshot=before,
        parts=parts,
        raw=raw,
    )


def load_and_replay_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v02(
    exact_snapshot_file_bytes: object,
    *,
    exact_response_bytes: object,
    configured_profile: profile_v03.R45ConfiguredProviderProfileV03,
    exact_configured_profile_file_bytes: object,
) -> FH1RFC3161R45UnvalidatedResponseSemanticSnapshotV02:
    """Rebuild a retained snapshot from the complete exact response/profile domain."""

    retained = _bounded_exact_bytes(
        exact_snapshot_file_bytes,
        name="exact response semantic snapshot file bytes",
        maximum=profile_v03.MAX_TRANSACTION_EVIDENCE_BYTES,
    )
    _validate_snapshot_raw(retained)
    result = parse_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v02(
        exact_response_bytes,
        configured_profile=configured_profile,
        exact_configured_profile_file_bytes=exact_configured_profile_file_bytes,
    )
    if result.canonical_json_bytes() != retained:
        _fail("SNAPSHOT_REPLAY", "retained response semantic snapshot differs from replay")
    return result


__all__ = [
    "CROSS_CERTIFICATE_ROLE",
    "DYNAMIC_SIGNER_ROLE",
    "FH1ExternalAnchorRFC3161R45ResponseSemanticV02Error",
    "FH1RFC3161R45UnvalidatedResponseSemanticSnapshotV02",
    "OFFLINE_CA_ROLE",
    "R45_RESPONSE_SEMANTIC_STATE",
    "R45_RESPONSE_SEMANTIC_V02_SCHEMA_VERSION",
    "R6_ROOT_ROLE",
    "load_and_replay_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v02",
    "parse_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v02",
]
