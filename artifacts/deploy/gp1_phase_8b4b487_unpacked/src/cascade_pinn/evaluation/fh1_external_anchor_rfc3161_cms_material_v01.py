"""Sealed, non-authorizing CMS verification material for one RFC 3161 response.

The sole public derivation factory accepts an exact, factory-issued F-H1
anchor-evidence bundle.  It mechanically retains the original BER-encoded CMS
``ContentInfo`` and the exact byte strings a later verifier will need.  This
module never invokes OpenSSL, verifies a signature or certificate path, checks
revocation or time, issues an anchor report, or authorizes research execution.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from . import fh1_external_anchor_rfc3161_evidence_v01 as _evidence_v01
from . import fh1_external_anchor_rfc3161_plan_v01 as _plan_v01
from . import fh1_external_anchor_rfc3161_response_v01 as _response_v01

MAX_RFC3161_CMS_CONTENT_INFO_BYTES: Final = _plan_v01.MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES
MAX_RFC3161_CMS_SIGNATURE_BYTES: Final = _response_v01.MAX_RFC3161_SIGNATURE_BYTES
MAX_RFC3161_CMS_SIGNED_ATTRIBUTES_DER_BYTES: Final = 64 * 1024
MAX_RFC3161_CMS_MATERIAL_AGGREGATE_BYTES: Final = (
    MAX_RFC3161_CMS_CONTENT_INFO_BYTES
    + MAX_RFC3161_CMS_SIGNATURE_BYTES
    + _response_v01.MAX_RFC3161_TST_INFO_DER_BYTES
    + MAX_RFC3161_CMS_SIGNED_ATTRIBUTES_DER_BYTES
    + _plan_v01.MAX_RFC3161_CERTIFICATE_DER_BYTES
)

_MATERIAL_PROVENANCE = object()
_MATERIAL_SEAL_DOMAIN = b"FH1-RFC3161-NONAUTH-CMS-VERIFICATION-MATERIAL-v0.1\x00"


class FH1ExternalAnchorRFC3161CMSMaterialV01Error(ValueError):
    """Raised when sealed CMS verification material cannot be reproduced exactly."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code: str, message: str) -> None:
    raise FH1ExternalAnchorRFC3161CMSMaterialV01Error(code, message)


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(value: object) -> bytes:
    try:
        return (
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
        raise FH1ExternalAnchorRFC3161CMSMaterialV01Error(
            "MATERIAL_SEAL", "material bindings are not finite canonical JSON"
        ) from exc


@dataclass(frozen=True, slots=True)
class _CMSMaterialParts:
    cms_content_info_ber: bytes
    cms_signature_octets: bytes
    tst_info_der: bytes
    cms_signed_attributes_der_for_signature: bytes
    timestamp_token_signer_certificate_der: bytes


def _bounded_parts(parts: _CMSMaterialParts) -> None:
    checks = (
        (
            parts.cms_content_info_ber,
            MAX_RFC3161_CMS_CONTENT_INFO_BYTES,
            "CMS_CONTENT_INFO_SIZE",
            "CMS ContentInfo BER",
        ),
        (
            parts.cms_signature_octets,
            MAX_RFC3161_CMS_SIGNATURE_BYTES,
            "CMS_SIGNATURE_SIZE",
            "CMS signature OCTET STRING content",
        ),
        (
            parts.tst_info_der,
            _response_v01.MAX_RFC3161_TST_INFO_DER_BYTES,
            "TST_INFO_SIZE",
            "TSTInfo DER",
        ),
        (
            parts.cms_signed_attributes_der_for_signature,
            MAX_RFC3161_CMS_SIGNED_ATTRIBUTES_DER_BYTES,
            "SIGNED_ATTRIBUTES_SIZE",
            "CMS signedAttrs signature-input DER",
        ),
        (
            parts.timestamp_token_signer_certificate_der,
            _plan_v01.MAX_RFC3161_CERTIFICATE_DER_BYTES,
            "SIGNER_CERTIFICATE_SIZE",
            "timestamp-token signer certificate DER",
        ),
    )
    aggregate = 0
    for raw, maximum, code, label in checks:
        if type(raw) is not bytes or not raw or len(raw) > maximum:
            _fail(code, f"{label} is empty, has a non-exact type, or exceeds its byte cap")
        aggregate += len(raw)
    if aggregate > MAX_RFC3161_CMS_MATERIAL_AGGREGATE_BYTES:
        _fail("MATERIAL_AGGREGATE_SIZE", "CMS verification material exceeds its aggregate cap")


def _extract_cms_parts(response_bytes: bytes) -> tuple[bytes, bytes]:
    """Return exact in-response ContentInfo BER and signature value octets."""

    try:
        # Parse the exact response independently before navigating its tree.  Do
        # not rely on a caller's prior snapshot or on positional guesses alone.
        _response_v01._parse_response(response_bytes)
        root = _response_v01._parse_single(response_bytes, allow_indefinite=True)
        _response_v01._expect(
            root,
            tag_class=_response_v01._UNIVERSAL,
            tag_number=_response_v01._SEQUENCE,
            constructed=True,
            code="TIMESTAMP_RESPONSE_SHAPE",
            name="TimeStampResp",
        )
        if len(root.children) != 2:
            _fail("CMS_EXTRACTION", "replayed TimeStampResp does not contain one CMS token")
        content_info = root.children[1]
        _response_v01._expect(
            content_info,
            tag_class=_response_v01._UNIVERSAL,
            tag_number=_response_v01._SEQUENCE,
            constructed=True,
            code="CMS_CONTENT_INFO_SHAPE",
            name="CMS ContentInfo",
        )
        if len(content_info.children) != 2:
            _fail("CMS_EXTRACTION", "CMS ContentInfo field count differs")
        explicit = content_info.children[1]
        _response_v01._expect(
            explicit,
            tag_class=_response_v01._CONTEXT,
            tag_number=0,
            constructed=True,
            code="CMS_CONTENT_INFO_SHAPE",
            name="CMS ContentInfo explicit content",
        )
        if len(explicit.children) != 1:
            _fail("CMS_EXTRACTION", "CMS explicit content cardinality differs")
        signed_data = explicit.children[0]
        _response_v01._expect(
            signed_data,
            tag_class=_response_v01._UNIVERSAL,
            tag_number=_response_v01._SEQUENCE,
            constructed=True,
            code="CMS_SIGNED_DATA_SHAPE",
            name="CMS SignedData",
        )
        if len(signed_data.children) != 5:
            _fail("CMS_EXTRACTION", "registered CMS SignedData must contain exactly five fields")
        certificate_set = signed_data.children[3]
        _response_v01._expect(
            certificate_set,
            tag_class=_response_v01._CONTEXT,
            tag_number=0,
            constructed=True,
            code="CMS_CERTIFICATE_SET_SHAPE",
            name="CMS CertificateSet",
        )
        if (
            not 1
            <= len(certificate_set.children)
            <= _response_v01.MAX_RFC3161_EMBEDDED_CERTIFICATES
        ):
            _fail("CMS_EXTRACTION", "CMS CertificateSet cardinality is outside its cap")
        signer_infos = signed_data.children[4]
        _response_v01._expect(
            signer_infos,
            tag_class=_response_v01._UNIVERSAL,
            tag_number=_response_v01._SET,
            constructed=True,
            code="CMS_SIGNER_INFO_COUNT",
            name="CMS signerInfos",
        )
        if len(signer_infos.children) != 1:
            _fail("CMS_EXTRACTION", "CMS must contain exactly one SignerInfo")
        signer_info = signer_infos.children[0]
        _response_v01._expect(
            signer_info,
            tag_class=_response_v01._UNIVERSAL,
            tag_number=_response_v01._SEQUENCE,
            constructed=True,
            code="CMS_SIGNER_INFO_SHAPE",
            name="CMS SignerInfo",
        )
        if len(signer_info.children) != 6:
            _fail("CMS_EXTRACTION", "CMS SignerInfo must contain exactly six fields")
        signature = signer_info.children[5]
        _response_v01._expect(
            signature,
            tag_class=_response_v01._UNIVERSAL,
            tag_number=_response_v01._OCTET_STRING,
            constructed=False,
            code="CMS_SIGNATURE_SHAPE",
            name="SignerInfo signature value",
        )
        return (
            _response_v01._encoded(response_bytes, content_info),
            _response_v01._content(response_bytes, signature),
        )
    except FH1ExternalAnchorRFC3161CMSMaterialV01Error:
        raise
    except (
        _response_v01.FH1ExternalAnchorRFC3161ResponseV01Error,
        AttributeError,
        IndexError,
        TypeError,
    ) as exc:
        raise FH1ExternalAnchorRFC3161CMSMaterialV01Error(
            "CMS_EXTRACTION", "CMS material cannot be located in the replayed response"
        ) from exc


def _certificate_issuer_and_serial(certificate_der: bytes) -> tuple[str, str]:
    """Measure issuer Name DER and serial from a strict-DER Certificate tree."""

    try:
        root = _response_v01._parse_single(certificate_der, allow_indefinite=False)
        _response_v01._require_der_tree(certificate_der, root, code="CMS_SIGNER_CERTIFICATE_DER")
        _response_v01._expect(
            root,
            tag_class=_response_v01._UNIVERSAL,
            tag_number=_response_v01._SEQUENCE,
            constructed=True,
            code="CMS_SIGNER_CERTIFICATE_DER",
            name="timestamp-token signer Certificate",
        )
        if len(root.children) != 3:
            _fail("SIGNER_CERTIFICATE_IDENTITY", "signer Certificate field count differs")
        tbs = root.children[0]
        _response_v01._expect(
            tbs,
            tag_class=_response_v01._UNIVERSAL,
            tag_number=_response_v01._SEQUENCE,
            constructed=True,
            code="CMS_SIGNER_CERTIFICATE_DER",
            name="signer TBSCertificate",
        )
        index = 0
        if tbs.children and (
            tbs.children[0].tag_class == _response_v01._CONTEXT and tbs.children[0].tag_number == 0
        ):
            index = 1
        if len(tbs.children) <= index + 2:
            _fail("SIGNER_CERTIFICATE_IDENTITY", "signer TBSCertificate identity is absent")
        serial = _response_v01._integer_magnitude(
            certificate_der,
            tbs.children[index],
            code="CMS_SIGNER_CERTIFICATE_DER",
            name="signer certificate serialNumber",
            allow_zero=False,
            maximum_octets=_response_v01.MAX_RFC3161_SERIAL_OCTETS,
        )
        issuer = tbs.children[index + 2]
        _response_v01._require_registered_globalsign_x501_name(
            certificate_der,
            issuer,
            code="CMS_SIGNER_CERTIFICATE_DER",
            name="signer certificate issuer Name",
        )
        return _sha256(_response_v01._encoded(certificate_der, issuer)), serial.hex()
    except FH1ExternalAnchorRFC3161CMSMaterialV01Error:
        raise
    except (
        _response_v01.FH1ExternalAnchorRFC3161ResponseV01Error,
        AttributeError,
        IndexError,
        TypeError,
    ) as exc:
        raise FH1ExternalAnchorRFC3161CMSMaterialV01Error(
            "SIGNER_CERTIFICATE_IDENTITY",
            "timestamp-token signer certificate identity cannot be reproduced",
        ) from exc


def _select_signer_certificate(
    payload: Mapping[str, object], certificate_chain_der: tuple[bytes, ...]
) -> bytes:
    records = payload.get("certificate_chain")
    if type(records) is not list or type(certificate_chain_der) is not tuple:
        _fail("SIGNER_CERTIFICATE_ROLE", "evidence certificate roles are not exact")
    if len(records) != len(certificate_chain_der):
        _fail("SIGNER_CERTIFICATE_ROLE", "evidence certificate role/cardinality differs")
    selected: list[bytes] = []
    for record, raw in zip(records, certificate_chain_der, strict=True):
        if type(record) is not dict or type(raw) is not bytes:
            _fail("SIGNER_CERTIFICATE_ROLE", "evidence certificate record is not exact")
        if record.get("role") == _evidence_v01.TIMESTAMP_TOKEN_SIGNER:
            if record.get("der_sha256") != _sha256(raw):
                _fail("SIGNER_CERTIFICATE_IDENTITY", "selected signer digest differs from evidence")
            selected.append(raw)
    if len(selected) != 1:
        _fail(
            "SIGNER_CERTIFICATE_ROLE",
            "evidence must identify exactly one TIMESTAMP_TOKEN_SIGNER certificate",
        )
    signer = selected[0]
    if _sha256(signer) != _plan_v01.GLOBALSIGN_SIGNER_CERTIFICATE_SHA256:
        _fail("SIGNER_CERTIFICATE_IDENTITY", "selected certificate is not the registered signer")
    return signer


def _exact_mapping_matches(observed: Mapping[str, object], expected: Mapping[str, object]) -> bool:
    return set(observed) == set(expected) and all(
        type(observed[key]) is type(value) and observed[key] == value
        for key, value in expected.items()
    )


def _public_bindings(
    *,
    source_bundle_sha256: str,
    source_profile_sha256: str,
    source_response_sha256: str,
    parts: _CMSMaterialParts,
) -> dict[str, object]:
    measured: dict[str, object] = {
        "source_evidence_bundle_sha256": source_bundle_sha256,
        "source_validator_profile_sha256": source_profile_sha256,
        "source_timestamp_response_sha256": source_response_sha256,
        "cms_content_info_ber_octets": len(parts.cms_content_info_ber),
        "cms_content_info_ber_sha256": _sha256(parts.cms_content_info_ber),
        "cms_signature_octets": len(parts.cms_signature_octets),
        "cms_signature_sha256": _sha256(parts.cms_signature_octets),
        "tst_info_der_octets": len(parts.tst_info_der),
        "tst_info_der_sha256": _sha256(parts.tst_info_der),
        "cms_signed_attributes_der_for_signature_octets": len(
            parts.cms_signed_attributes_der_for_signature
        ),
        "cms_signed_attributes_der_for_signature_sha256": _sha256(
            parts.cms_signed_attributes_der_for_signature
        ),
        "timestamp_token_signer_certificate_der_octets": len(
            parts.timestamp_token_signer_certificate_der
        ),
        "timestamp_token_signer_certificate_der_sha256": _sha256(
            parts.timestamp_token_signer_certificate_der
        ),
        "cryptographic_verification_performed": False,
        "cms_signature_authenticity_established": False,
        "certificate_path_trust_established": False,
        "revocation_status_established": False,
        "temporal_validity_established": False,
        "eligible_for_external_anchor_report": False,
        "authorizes_research_execution": False,
        "production_qualified": False,
        "authorization_issued": False,
        "research_execution_allowed": False,
        "cross_machine_pooling_allowed": False,
    }
    identity_body = _canonical_json_bytes(measured)
    measured["cms_verification_material_sha256"] = _sha256(_MATERIAL_SEAL_DOMAIN + identity_body)
    return measured


def _seal_for(bindings: Mapping[str, object], parts: _CMSMaterialParts) -> bytes:
    digest = hashlib.sha256()
    digest.update(_MATERIAL_SEAL_DOMAIN)
    encoded_bindings = _canonical_json_bytes(dict(bindings))
    digest.update(len(encoded_bindings).to_bytes(8, "big"))
    digest.update(encoded_bindings)
    for raw in (
        parts.cms_content_info_ber,
        parts.cms_signature_octets,
        parts.tst_info_der,
        parts.cms_signed_attributes_der_for_signature,
        parts.timestamp_token_signer_certificate_der,
    ):
        digest.update(len(raw).to_bytes(8, "big"))
        digest.update(raw)
    return digest.digest()


def _derive_expected(
    evidence_bundle: _evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01,
) -> tuple[_CMSMaterialParts, dict[str, object]]:
    if type(evidence_bundle) is not _evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01:
        raise TypeError(
            "evidence_bundle must have exact type FH1RFC3161UnvalidatedAnchorEvidenceBundleV01"
        )
    captured_provenance = getattr(evidence_bundle, "_provenance", None)
    source_bundle_bytes = getattr(evidence_bundle, "_canonical_bytes", None)
    if (
        captured_provenance is not _evidence_v01._BUNDLE_PROVENANCE
        or type(source_bundle_bytes) is not bytes
    ):
        _fail("EVIDENCE_REPLAY", "source anchor-evidence bundle seal is absent")
    if (
        getattr(evidence_bundle, "_provenance", None) is not captured_provenance
        or getattr(evidence_bundle, "_canonical_bytes", None) != source_bundle_bytes
    ):
        _fail("EVIDENCE_DRIFT", "source anchor-evidence bundle changed during capture")
    try:
        # Validate and decode only the one captured immutable byte string.  A
        # concurrent A/B/A swap can no longer make source identity and payload
        # originate from different bundle states.
        payload, binary = _evidence_v01._validated_snapshot(source_bundle_bytes)
    except (TypeError, _evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error) as exc:
        raise FH1ExternalAnchorRFC3161CMSMaterialV01Error(
            "EVIDENCE_REPLAY", "source anchor-evidence bundle seal cannot be replayed"
        ) from exc

    _, response_bytes, certificate_chain_der, _, profile_bytes = binary
    try:
        snapshot = _response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
            response_bytes
        )
        response_bindings, tst_info_der, signed_attributes_der = _response_v01._snapshot_parts(
            snapshot
        )
        content_info_ber, signature_octets = _extract_cms_parts(response_bytes)
    except _response_v01.FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        raise FH1ExternalAnchorRFC3161CMSMaterialV01Error(
            "RESPONSE_REPLAY", "source timestamp response semantics cannot be replayed"
        ) from exc

    signer_certificate_der = _select_signer_certificate(payload, certificate_chain_der)
    parts = _CMSMaterialParts(
        cms_content_info_ber=bytes(content_info_ber),
        cms_signature_octets=bytes(signature_octets),
        tst_info_der=bytes(tst_info_der),
        cms_signed_attributes_der_for_signature=bytes(signed_attributes_der),
        timestamp_token_signer_certificate_der=bytes(signer_certificate_der),
    )
    _bounded_parts(parts)

    response_sha256 = _sha256(response_bytes)
    signer_sha256 = _sha256(signer_certificate_der)
    if payload.get("timestamp_response_bytes_sha256") != response_sha256:
        _fail("RESPONSE_IDENTITY", "response bytes differ from their evidence digest")
    if response_bindings.get("response_sha256") != response_sha256:
        _fail("RESPONSE_IDENTITY", "response semantic snapshot identifies different bytes")
    embedded = response_bindings.get("embedded_certificate_sha256")
    if type(embedded) is not tuple or signer_sha256 not in embedded:
        _fail("SIGNER_CERTIFICATE_IDENTITY", "CMS embedded set omits the selected signer")
    if response_bindings.get("ess_cert_id_v2_sha256") != signer_sha256:
        _fail("SIGNER_CERTIFICATE_IDENTITY", "ESSCertIDv2 omits the selected signer digest")
    if response_bindings.get("cms_signature_octets") != len(signature_octets):
        _fail("CMS_SIGNATURE_IDENTITY", "extracted signature length differs from the snapshot")

    sid_issuer = response_bindings.get("signer_identifier_issuer_name_der_sha256")
    ess_issuer = response_bindings.get("ess_issuer_name_der_sha256")
    sid_serial = response_bindings.get("signer_identifier_serial_hex")
    ess_serial = response_bindings.get("ess_issuer_serial_hex")
    certificate_issuer, certificate_serial = _certificate_issuer_and_serial(signer_certificate_der)
    if (
        type(sid_issuer) is not str
        or type(ess_issuer) is not str
        or sid_issuer != ess_issuer
        or sid_issuer != certificate_issuer
    ):
        _fail(
            "SIGNER_CERTIFICATE_ISSUER",
            "SignerInfo, ESSCertIDv2, and signer-certificate issuer hashes differ",
        )
    if (
        type(sid_serial) is not str
        or type(ess_serial) is not str
        or sid_serial != ess_serial
        or sid_serial != certificate_serial
    ):
        _fail(
            "SIGNER_CERTIFICATE_SERIAL",
            "SignerInfo, ESSCertIDv2, and signer-certificate serials differ",
        )

    profile_sha256 = _sha256(profile_bytes)
    if payload.get("validator_profile_sha256") != profile_sha256:
        _fail("PROFILE_IDENTITY", "validator-profile bytes differ from their evidence digest")
    if (
        getattr(evidence_bundle, "_provenance", None) is not captured_provenance
        or getattr(evidence_bundle, "_canonical_bytes", None) != source_bundle_bytes
    ):
        _fail("EVIDENCE_DRIFT", "source anchor-evidence bundle changed during derivation")

    bindings = _public_bindings(
        source_bundle_sha256=_sha256(source_bundle_bytes),
        source_profile_sha256=profile_sha256,
        source_response_sha256=response_sha256,
        parts=parts,
    )
    return parts, bindings


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1RFC3161UnvalidatedCMSVerificationMaterialV01(_FactoryArtifact):
    """Exact CMS inputs with deliberately no cryptographic-validity meaning."""

    __slots__ = (
        "_bindings",
        "_cms_content_info_ber",
        "_cms_signature_octets",
        "_evidence_bundle",
        "_provenance",
        "_seal",
        "_signed_attributes_der",
        "_signer_certificate_der",
        "_tst_info_der",
    )

    @property
    def bindings(self) -> Mapping[str, object]:
        _, captured_bindings = _material_snapshot(self)
        return captured_bindings


def _material_snapshot(
    material: object,
) -> tuple[_CMSMaterialParts, Mapping[str, object]]:
    if type(material) is not FH1RFC3161UnvalidatedCMSVerificationMaterialV01:
        raise TypeError(
            "material must have exact type FH1RFC3161UnvalidatedCMSVerificationMaterialV01"
        )
    if getattr(material, "_provenance", None) is not _MATERIAL_PROVENANCE:
        _fail("MATERIAL_PROVENANCE", "CMS verification material was not factory-issued")
    evidence_bundle = getattr(material, "_evidence_bundle", None)
    bindings = getattr(material, "_bindings", None)
    stored_parts = _CMSMaterialParts(
        cms_content_info_ber=getattr(material, "_cms_content_info_ber", None),
        cms_signature_octets=getattr(material, "_cms_signature_octets", None),
        tst_info_der=getattr(material, "_tst_info_der", None),
        cms_signed_attributes_der_for_signature=getattr(material, "_signed_attributes_der", None),
        timestamp_token_signer_certificate_der=getattr(material, "_signer_certificate_der", None),
    )
    seal = getattr(material, "_seal", None)
    if type(bindings) is not MappingProxyType or type(seal) is not bytes:
        _fail("MATERIAL_SEAL", "CMS verification material seal is absent")
    if type(evidence_bundle) is not _evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01:
        _fail("MATERIAL_SEAL", "sealed source evidence reference has an unexpected type")
    _bounded_parts(stored_parts)
    expected_parts, expected_bindings = _derive_expected(evidence_bundle)
    if stored_parts != expected_parts or not _exact_mapping_matches(bindings, expected_bindings):
        _fail("MATERIAL_SEAL", "CMS verification material differs from sealed evidence")
    if seal != _seal_for(bindings, stored_parts):
        _fail("MATERIAL_SEAL", "CMS verification material cryptographic seal differs")
    captured_parts = _CMSMaterialParts(
        cms_content_info_ber=bytes(stored_parts.cms_content_info_ber),
        cms_signature_octets=bytes(stored_parts.cms_signature_octets),
        tst_info_der=bytes(stored_parts.tst_info_der),
        cms_signed_attributes_der_for_signature=bytes(
            stored_parts.cms_signed_attributes_der_for_signature
        ),
        timestamp_token_signer_certificate_der=bytes(
            stored_parts.timestamp_token_signer_certificate_der
        ),
    )
    captured_bindings = MappingProxyType(dict(bindings))
    return captured_parts, captured_bindings


def _material_parts(material: object) -> _CMSMaterialParts:
    """Replay the source and return private byte parts for a sibling verifier."""

    return _material_snapshot(material)[0]


def derive_fh1_rfc3161_unvalidated_cms_verification_material_v01(
    *,
    evidence_bundle: _evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01,
) -> FH1RFC3161UnvalidatedCMSVerificationMaterialV01:
    """Derive sealed verifier inputs from exact evidence without verifying them."""

    parts, bindings = _derive_expected(evidence_bundle)
    sealed_bindings = MappingProxyType(dict(bindings))
    seal = _seal_for(sealed_bindings, parts)
    material = object.__new__(FH1RFC3161UnvalidatedCMSVerificationMaterialV01)
    object.__setattr__(material, "_bindings", sealed_bindings)
    object.__setattr__(material, "_cms_content_info_ber", bytes(parts.cms_content_info_ber))
    object.__setattr__(material, "_cms_signature_octets", bytes(parts.cms_signature_octets))
    object.__setattr__(material, "_tst_info_der", bytes(parts.tst_info_der))
    object.__setattr__(
        material,
        "_signed_attributes_der",
        bytes(parts.cms_signed_attributes_der_for_signature),
    )
    object.__setattr__(
        material,
        "_signer_certificate_der",
        bytes(parts.timestamp_token_signer_certificate_der),
    )
    object.__setattr__(material, "_evidence_bundle", evidence_bundle)
    object.__setattr__(material, "_seal", seal)
    object.__setattr__(material, "_provenance", _MATERIAL_PROVENANCE)
    _material_parts(material)
    return material


__all__ = [
    "FH1ExternalAnchorRFC3161CMSMaterialV01Error",
    "FH1RFC3161UnvalidatedCMSVerificationMaterialV01",
    "MAX_RFC3161_CMS_CONTENT_INFO_BYTES",
    "MAX_RFC3161_CMS_MATERIAL_AGGREGATE_BYTES",
    "MAX_RFC3161_CMS_SIGNATURE_BYTES",
    "MAX_RFC3161_CMS_SIGNED_ATTRIBUTES_DER_BYTES",
    "derive_fh1_rfc3161_unvalidated_cms_verification_material_v01",
]
