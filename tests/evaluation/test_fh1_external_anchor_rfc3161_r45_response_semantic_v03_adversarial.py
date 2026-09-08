"""Independent adversarial checks for the unvalidated R45 semantic layer.

These tests deliberately include cryptographically invalid variants.  Their
acceptance by this structural layer is not a validity result; it proves that
signature verification remains deferred to a later, separately sealed stage.
"""

from __future__ import annotations

import copy
import hashlib
import itertools
import json
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v02 as plan_v02
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_configured_profile_v03 as configured_v03,
)
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_configured_profile_v04 as configured_v04,
)
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_provider_material_v01 as material_v01,
)
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_response_semantic_v03 as semantic_v03,
)
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_response_v01 as old

Error = semantic_v03.FH1ExternalAnchorRFC3161R45ResponseSemanticV03Error
load_snapshot = (
    semantic_v03.load_and_replay_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v03
)

OBSERVATION_FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "fh1_rfc3161_globalsign_r45_nonproject_observation_v01"
)
MATERIAL_FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "fh1_rfc3161_globalsign_r45_dedicated_provider_v01"
)

LEAF_SHA256 = "832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551"
OFFLINE_CA_SHA256 = "52373a21b95b5e6de12a2bcf0ffb7d6a633b4caad725f64f6236fbe989dbc29e"
CROSS_SHA256 = "6afbc07c724c6f75c7743392f32bf5780bd5dd39268544d4882e7aec1add0282"
R6_SHA256 = "2cabeafe37d06ca22aba7391c0033d25982952c453647349763a3ab5ad6ccf69"

_MATERIAL_FILES = {
    "retrieval_record_json_bytes": "retrieval_record.json",
    "timestamping_root_r45_self_signed_der": "timestamping_root_r45_self_signed.der",
    "offline_r45_timestamping_ca_2025_der": "offline_r45_timestamping_ca_2025.der",
    "dynamic_signer_issuer_crl_der": "dynamic_signer_issuer.crl",
    "offline_ca_issuer_crl_der": "offline_ca_issuer.crl",
    "timestamping_root_r45_by_r6_der": "timestamping_root_r45_by_r6.der",
    "globalsign_root_r6_der": "globalsign_root_r6.der",
}

_EXPECTED_FALSE_STATE_FIELDS = frozenset(
    {
        "authorization_issued",
        "base_validator_runtime_closure_completeness_established",
        "base_validator_runtime_matches_executing_runtime_established",
        "base_validator_source_closure_completeness_established",
        "base_validator_source_matches_executing_source_established",
        "certificate_path_validated",
        "cms_signature_validated",
        "configured_project_request_preimage_used",
        "crl_acquisition_allowed",
        "crl_currentness_evaluated",
        "cross_machine_pooling_allowed",
        "dynamic_response_profile_empirically_confirmed",
        "dynamic_signer_certificate_signature_validated",
        "dynamic_signer_status_evaluated",
        "executing_source_and_runtime_identity_established",
        "external_anchor_validated",
        "external_time_established",
        "initial_validation_at_captured",
        "machine_equivalence_established",
        "network_acquisition_allowed",
        "network_activity",
        "network_submission_allowed",
        "present_crl_freshness_established",
        "production_qualified",
        "project_artifact_eligible",
        "project_request_preimage_bound",
        "prospective_plan_bound",
        "provider_profile_authorized",
        "report_issuance_allowed",
        "report_issued",
        "request_response_match_evaluated",
        "research_execution_allowed",
        "revocation_validated",
        "rfc3161_transaction_observed",
        "runtime_identity_bracket_closed",
        "scientific_claim_authorized",
        "temporal_validity_evaluated",
        "timestamp_request_generated",
        "timestamp_response_observed",
        "timestamp_token_validated",
        "transaction_artifact_schemas_bound",
        "validation_performed",
    }
)


@pytest.fixture(scope="module")
def response() -> bytes:
    return (OBSERVATION_FIXTURE / "timestamp_response.tsr").read_bytes()


@pytest.fixture(scope="module")
def configured_profile():
    material_inputs = {
        key: (MATERIAL_FIXTURE / filename).read_bytes() for key, filename in _MATERIAL_FILES.items()
    }
    material = material_v01.derive_fh1_rfc3161_r45_provider_material_observation_v01(
        **material_inputs
    )
    source = plan_v02.build_validator_source_closure_v02(
        b"r45-response-semantic-v03-adversarial:source\n"
    )
    runtime = plan_v02.build_validator_runtime_closure_v02(
        b"r45-response-semantic-v03-adversarial:runtime\n"
    )
    base = plan_v02.build_validator_profile_v02(
        source_closure=source,
        runtime_closure=runtime,
    )
    predecessor = configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
        base_validator_profile=base,
        exact_base_validator_profile_file_bytes=base.canonical_json_bytes(),
        provider_material_observation=material,
        exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
    )
    return configured_v04.derive_fh1_rfc3161_r45_configured_provider_profile_v04(
        predecessor_profile=predecessor,
        exact_predecessor_profile_file_bytes=predecessor.canonical_json_bytes(),
    )


def _parse(raw: bytes, profile):
    return semantic_v03.parse_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v03(
        raw,
        configured_profile=profile,
        exact_configured_profile_file_bytes=profile.canonical_json_bytes(),
    )


def _encoded(raw: bytes, node: object) -> bytes:
    return raw[node.start : node.end]


def _content(raw: bytes, node: object) -> bytes:
    return raw[node.header_end : node.content_end]


def _tag_octets(node: object) -> bytes:
    first = (node.tag_class << 6) | (0x20 if node.constructed else 0)
    if node.tag_number < 31:
        return bytes((first | node.tag_number,))
    groups = [node.tag_number & 0x7F]
    value = node.tag_number >> 7
    while value:
        groups.append(value & 0x7F)
        value >>= 7
    groups.reverse()
    for index in range(len(groups) - 1):
        groups[index] |= 0x80
    return bytes((first | 0x1F, *groups))


def _der_length(length: int) -> bytes:
    assert length >= 0
    if length < 128:
        return bytes((length,))
    magnitude = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes((0x80 | len(magnitude),)) + magnitude


def _tlv_like(node: object, content: bytes) -> bytes:
    return _tag_octets(node) + _der_length(len(content)) + content


def _rebuild_node(raw: bytes, node: object, replacements: dict[int, bytes]) -> bytes:
    """Replace selected nodes and deterministically rebuild only their ancestors."""

    if node.start in replacements:
        return replacements[node.start]
    original = _encoded(raw, node)
    if not node.constructed:
        return original
    children = [_rebuild_node(raw, child, replacements) for child in node.children]
    if all(
        rebuilt == _encoded(raw, child)
        for rebuilt, child in zip(children, node.children, strict=True)
    ):
        return original
    assert not node.indefinite
    return _tlv_like(node, b"".join(children))


def _rewrite(raw: bytes, replacements: dict[int, bytes]) -> bytes:
    root = old._parse_single(raw, allow_indefinite=True)
    rewritten = _rebuild_node(raw, root, replacements)
    old._parse_single(rewritten, allow_indefinite=True)
    return rewritten


def _locate_response_parts(raw: bytes) -> tuple[object, object, object, object, object]:
    root = old._parse_single(raw, allow_indefinite=True)
    signed_data = root.children[1].children[1].children[0]
    certificate_set = signed_data.children[3]
    signer_info = signed_data.children[-1].children[0]
    signed_attributes = signer_info.children[3]
    attributes_by_oid = {
        old._oid(
            raw,
            attribute.children[0],
            code="TEST_LOCATOR",
            name="attribute OID",
        ): attribute
        for attribute in signed_attributes.children
    }
    message_digest = attributes_by_oid[old.CMS_MESSAGE_DIGEST_ATTRIBUTE_OID].children[1].children[0]
    ess_value = (
        attributes_by_oid[old.ESS_SIGNING_CERTIFICATE_V2_ATTRIBUTE_OID].children[1].children[0]
    )
    ess_cert_hash = ess_value.children[0].children[0].children[0]
    econtent_octet_string = signed_data.children[2].children[1].children[0]
    signature = signer_info.children[5]
    return (
        certificate_set,
        ess_cert_hash,
        message_digest,
        econtent_octet_string,
        signature,
    )


def _certificate_ders(raw: bytes) -> tuple[bytes, bytes, bytes, bytes]:
    certificate_set, _, _, _, _ = _locate_response_parts(raw)
    result = tuple(_encoded(raw, certificate) for certificate in certificate_set.children)
    assert tuple(hashlib.sha256(certificate).hexdigest() for certificate in result) == (
        LEAF_SHA256,
        OFFLINE_CA_SHA256,
        CROSS_SHA256,
        R6_SHA256,
    )
    assert len(result) == 4
    return result


def _rewrite_certificates(raw: bytes, certificate_ders: Iterable[bytes]) -> bytes:
    certificate_set, _, _, _, _ = _locate_response_parts(raw)
    replacement = _tlv_like(certificate_set, b"".join(certificate_ders))
    return _rewrite(raw, {certificate_set.start: replacement})


def _patch_ess_hash(raw: bytes, certificate_sha256: bytes) -> bytes:
    assert len(certificate_sha256) == 32
    _, ess_cert_hash, _, _, _ = _locate_response_parts(raw)
    return _rewrite(
        raw,
        {ess_cert_hash.start: _tlv_like(ess_cert_hash, certificate_sha256)},
    )


def _mutate_leaf_signature_value(raw: bytes) -> bytes:
    certificate_set, _, _, _, _ = _locate_response_parts(raw)
    leaf = certificate_set.children[0]
    assert hashlib.sha256(_encoded(raw, leaf)).hexdigest() == LEAF_SHA256
    signature_value = leaf.children[2]
    bit_string = bytearray(_content(raw, signature_value))
    assert bit_string[0] == 0 and len(bit_string) > 1
    bit_string[-1] ^= 1
    mutated = _rebuild_node(
        raw,
        leaf,
        {signature_value.start: _tlv_like(signature_value, bytes(bit_string))},
    )
    old._parse_single(mutated, allow_indefinite=False)
    return mutated


def _mutate_cms_signature_value(raw: bytes) -> bytes:
    _, _, _, _, signature = _locate_response_parts(raw)
    octets = bytearray(_content(raw, signature))
    assert octets
    octets[-1] ^= 1
    return _rewrite(raw, {signature.start: _tlv_like(signature, bytes(octets))})


def _replace_dynamic_leaf_and_sync_ess(raw: bytes, mutated_leaf: bytes) -> bytes:
    _, offline, cross, r6 = _certificate_ders(raw)
    changed = _rewrite_certificates(raw, (mutated_leaf, offline, cross, r6))
    return _patch_ess_hash(changed, hashlib.sha256(mutated_leaf).digest())


def _mutate_leaf_with_duplicate_basic_constraints(raw: bytes) -> bytes:
    certificate_set, _, _, _, _ = _locate_response_parts(raw)
    leaf = _encoded(raw, certificate_set.children[0])
    certificate = old._parse_single(leaf, allow_indefinite=False)
    extensions = certificate.children[0].children[7].children[0]
    basic_constraints = next(
        extension
        for extension in extensions.children
        if old._oid(
            leaf,
            extension.children[0],
            code="TEST_LOCATOR",
            name="extension OID",
        )
        == x509.ExtensionOID.BASIC_CONSTRAINTS.dotted_string
    )
    replacement = _tlv_like(
        extensions,
        _content(leaf, extensions) + _encoded(leaf, basic_constraints),
    )
    mutated = _rebuild_node(
        leaf,
        certificate,
        {extensions.start: replacement},
    )
    old._parse_single(mutated, allow_indefinite=False)
    return mutated


def _replace_leaf_extension_value(raw: bytes, oid: str, replacement_der: bytes) -> bytes:
    certificate_set, _, _, _, _ = _locate_response_parts(raw)
    leaf = _encoded(raw, certificate_set.children[0])
    certificate = old._parse_single(leaf, allow_indefinite=False)
    extensions = certificate.children[0].children[7].children[0]
    extension = next(
        candidate
        for candidate in extensions.children
        if old._oid(
            leaf,
            candidate.children[0],
            code="TEST_LOCATOR",
            name="extension OID",
        )
        == oid
    )
    old._parse_single(replacement_der, allow_indefinite=False)
    extn_value = extension.children[-1]
    mutated = _rebuild_node(
        leaf,
        certificate,
        {extn_value.start: _tlv_like(extn_value, replacement_der)},
    )
    old._parse_single(mutated, allow_indefinite=False)
    return mutated


def _der_tlv(tag: int, content: bytes) -> bytes:
    return bytes((tag,)) + _der_length(len(content)) + content


def _der_sequence(content: bytes) -> bytes:
    return _der_tlv(0x30, content)


def _replace_tst_info_and_message_digest(raw: bytes, tst_info_der: bytes) -> bytes:
    _, _, message_digest, econtent, _ = _locate_response_parts(raw)
    old._parse_single(tst_info_der, allow_indefinite=False)
    return _rewrite(
        raw,
        {
            econtent.start: _tlv_like(econtent, tst_info_der),
            message_digest.start: _tlv_like(
                message_digest,
                hashlib.sha384(tst_info_der).digest(),
            ),
        },
    )


def _mutate_tst_info_nonce_content(raw: bytes, nonce_content: bytes) -> bytes:
    assert nonce_content
    _, _, _, econtent, _ = _locate_response_parts(raw)
    tst_info_der = _content(raw, econtent)
    tst_info = old._parse_single(tst_info_der, allow_indefinite=False)
    nonce = tst_info.children[6]
    assert nonce.tag_class == old._UNIVERSAL
    assert nonce.tag_number == old._INTEGER
    assert not nonce.constructed
    assert (
        len(
            old._integer_magnitude(
                tst_info_der,
                nonce,
                code="TEST_LOCATOR",
                name="TSTInfo nonce",
                allow_zero=False,
                maximum_octets=32,
            )
        )
        == 16
    )
    changed_tst_info = _rebuild_node(
        tst_info_der,
        tst_info,
        {nonce.start: _tlv_like(nonce, nonce_content)},
    )
    return _replace_tst_info_and_message_digest(raw, changed_tst_info)


def _assert_tst_info_message_digest_is_synchronized(raw: bytes) -> None:
    _, _, message_digest, econtent, _ = _locate_response_parts(raw)
    tst_info_der = _content(raw, econtent)
    assert _content(raw, message_digest) == hashlib.sha384(tst_info_der).digest()


def _locate_signer_identity_nodes(
    raw: bytes,
) -> tuple[object, object, object, object, object, object, object]:
    certificate_set, ess_cert_hash, _, _, _ = _locate_response_parts(raw)
    leaf = next(
        candidate
        for candidate in certificate_set.children
        if hashlib.sha256(_encoded(raw, candidate)).hexdigest() == LEAF_SHA256
    )
    leaf_tbs = leaf.children[0]
    leaf_serial = leaf_tbs.children[1]
    leaf_issuer = leaf_tbs.children[3]

    root = old._parse_single(raw, allow_indefinite=True)
    signed_data = root.children[1].children[1].children[0]
    signer_info = signed_data.children[-1].children[0]
    sid = signer_info.children[1]
    sid_issuer, sid_serial = sid.children
    signed_attributes = signer_info.children[3]
    attributes_by_oid = {
        old._oid(
            raw,
            attribute.children[0],
            code="TEST_LOCATOR",
            name="attribute OID",
        ): attribute
        for attribute in signed_attributes.children
    }
    ess_value = (
        attributes_by_oid[old.ESS_SIGNING_CERTIFICATE_V2_ATTRIBUTE_OID].children[1].children[0]
    )
    ess = ess_value.children[0].children[0]
    ess_issuer_serial = ess.children[1]
    ess_issuer = ess_issuer_serial.children[0].children[0].children[0]
    ess_serial = ess_issuer_serial.children[1]

    assert _encoded(raw, leaf_issuer) == _encoded(raw, sid_issuer)
    assert _encoded(raw, leaf_issuer) == _encoded(raw, ess_issuer)
    assert _content(raw, leaf_serial) == _content(raw, sid_serial)
    assert _content(raw, leaf_serial) == _content(raw, ess_serial)
    assert _content(raw, ess_cert_hash) == hashlib.sha256(_encoded(raw, leaf)).digest()
    return (
        leaf,
        leaf_issuer,
        leaf_serial,
        sid_issuer,
        sid_serial,
        ess_issuer,
        ess_serial,
    )


def _parse_signer_identity_without_registered_certificate_pins(raw: bytes) -> dict[str, object]:
    root = old._parse_single(raw, allow_indefinite=True)
    signer_info = root.children[1].children[1].children[0].children[-1].children[0]
    return old._parse_signer_info(raw, signer_info)


def _mutate_name_common_name(name_der: bytes) -> bytes:
    name = old._parse_single(name_der, allow_indefinite=False)
    common_name = None
    for rdn in name.children:
        attribute = rdn.children[0]
        if (
            old._oid(
                name_der,
                attribute.children[0],
                code="TEST_LOCATOR",
                name="Name OID",
            )
            == "2.5.4.3"
        ):
            common_name = attribute.children[1]
            break
    assert common_name is not None
    original = _content(name_der, common_name)
    assert original
    replacement_last_octet = b"X" if original[-1:] != b"X" else b"Y"
    changed = _rebuild_node(
        name_der,
        name,
        {common_name.start: _tlv_like(common_name, original[:-1] + replacement_last_octet)},
    )
    old._parse_single(changed, allow_indefinite=False)
    assert changed != name_der
    assert len(changed) == len(name_der)
    return changed


def _different_positive_integer_content(content: bytes) -> bytes:
    assert content and content != b"\x00"
    changed = bytearray(content)
    changed[-1] ^= 1
    if all(octet == 0 for octet in changed):
        changed[-1] = 1
    result = bytes(changed)
    assert result != content
    return result


def _mutate_sid_and_ess_identity(
    raw: bytes,
    *,
    dimension: str,
    mutate_leaf: bool,
) -> tuple[bytes, bytes | None]:
    (
        leaf,
        leaf_issuer,
        leaf_serial,
        sid_issuer,
        sid_serial,
        ess_issuer,
        ess_serial,
    ) = _locate_signer_identity_nodes(raw)
    certificate_set, ess_cert_hash, _, _, _ = _locate_response_parts(raw)
    assert leaf in certificate_set.children

    replacements: dict[int, bytes] = {}
    mutated_leaf: bytes | None = None
    if dimension == "issuer":
        changed_value = _mutate_name_common_name(_encoded(raw, leaf_issuer))
        replacements[sid_issuer.start] = changed_value
        replacements[ess_issuer.start] = changed_value
        if mutate_leaf:
            mutated_leaf = _rebuild_node(
                raw,
                leaf,
                {leaf_issuer.start: changed_value},
            )
    elif dimension == "serial":
        changed_content = _different_positive_integer_content(_content(raw, leaf_serial))
        replacements[sid_serial.start] = _tlv_like(sid_serial, changed_content)
        replacements[ess_serial.start] = _tlv_like(ess_serial, changed_content)
        if mutate_leaf:
            mutated_leaf = _rebuild_node(
                raw,
                leaf,
                {leaf_serial.start: _tlv_like(leaf_serial, changed_content)},
            )
    else:  # pragma: no cover - test helper contract
        raise AssertionError(f"unknown identity dimension {dimension!r}")

    if mutated_leaf is not None:
        old._parse_single(mutated_leaf, allow_indefinite=False)
        replacements[leaf.start] = mutated_leaf
        replacements[ess_cert_hash.start] = _tlv_like(
            ess_cert_hash,
            hashlib.sha256(mutated_leaf).digest(),
        )
    changed = _rewrite(raw, replacements)
    return changed, mutated_leaf


def _mutate_leaf_spki_with_redundant_modulus_zero(raw: bytes) -> bytes:
    certificate_set, _, _, _, _ = _locate_response_parts(raw)
    leaf = _encoded(raw, certificate_set.children[0])
    certificate = old._parse_single(leaf, allow_indefinite=False)
    spki = certificate.children[0].children[6]
    subject_public_key = spki.children[1]
    bit_string = _content(leaf, subject_public_key)
    assert bit_string[0] == 0
    rsa_public_key_der = bit_string[1:]
    rsa_public_key = old._parse_single(rsa_public_key_der, allow_indefinite=False)
    modulus = rsa_public_key.children[0]
    modulus_content = _content(rsa_public_key_der, modulus)
    assert modulus_content[:2] != b"\x00\x00"
    changed_rsa_public_key = _rebuild_node(
        rsa_public_key_der,
        rsa_public_key,
        {modulus.start: _tlv_like(modulus, b"\x00" + modulus_content)},
    )
    changed_leaf = _rebuild_node(
        leaf,
        certificate,
        {
            subject_public_key.start: _tlv_like(
                subject_public_key,
                b"\x00" + changed_rsa_public_key,
            )
        },
    )
    old._parse_single(changed_leaf, allow_indefinite=False)
    return changed_leaf


def _mutate_leaf_basic_constraints_with_trailing_inner_der(raw: bytes) -> bytes:
    certificate_set, _, _, _, _ = _locate_response_parts(raw)
    leaf = _encoded(raw, certificate_set.children[0])
    certificate = old._parse_single(leaf, allow_indefinite=False)
    extensions = certificate.children[0].children[7].children[0]
    basic_constraints = next(
        extension
        for extension in extensions.children
        if old._oid(
            leaf,
            extension.children[0],
            code="TEST_LOCATOR",
            name="extension OID",
        )
        == x509.ExtensionOID.BASIC_CONSTRAINTS.dotted_string
    )
    extn_value = basic_constraints.children[-1]
    assert _content(leaf, extn_value) == b"\x30\x00"
    changed_leaf = _rebuild_node(
        leaf,
        certificate,
        {
            extn_value.start: _tlv_like(
                extn_value,
                b"\x30\x00\x05\x00",
            )
        },
    )
    old._parse_single(changed_leaf, allow_indefinite=False)
    return changed_leaf


def _mutate_leaf_policy_with_surrogate_bmp_user_notice(raw: bytes) -> bytes:
    certificate_set, _, _, _, _ = _locate_response_parts(raw)
    leaf = _encoded(raw, certificate_set.children[0])
    certificate = old._parse_single(leaf, allow_indefinite=False)
    extensions = certificate.children[0].children[7].children[0]
    policies_extension = next(
        extension
        for extension in extensions.children
        if old._oid(
            leaf,
            extension.children[0],
            code="TEST_LOCATOR",
            name="extension OID",
        )
        == "2.5.29.32"
    )
    policies_der = _content(leaf, policies_extension.children[-1])
    policies = old._parse_single(policies_der, allow_indefinite=False)
    assert len(policies.children) == 2
    first_policy, second_policy = policies.children
    second_policy_oid = _encoded(policies_der, second_policy.children[0])
    user_notice_oid = b"\x06\x08\x2b\x06\x01\x05\x05\x07\x02\x02"
    surrogate_pair_bmp = _der_tlv(0x1E, b"\xd8\x3d\xde\x00")
    user_notice = _der_sequence(surrogate_pair_bmp)
    qualifier = _der_sequence(user_notice_oid + user_notice)
    changed_second_policy = _der_sequence(second_policy_oid + _der_sequence(qualifier))
    replacement = _der_sequence(_encoded(policies_der, first_policy) + changed_second_policy)
    return _replace_leaf_extension_value(raw, "2.5.29.32", replacement)


def _patch_tsa_name_and_message_digest(raw: bytes) -> bytes:
    _, _, message_digest, econtent, _ = _locate_response_parts(raw)
    tst_info_der = _content(raw, econtent)
    tst_info = old._parse_single(tst_info_der, allow_indefinite=False)
    tsa = next(
        child
        for child in tst_info.children
        if child.tag_class == old._CONTEXT and child.tag_number == 0
    )
    tsa_name = tsa.children[0].children[0]
    common_name = None
    for rdn in tsa_name.children:
        attribute = rdn.children[0]
        oid = old._oid(
            tst_info_der,
            attribute.children[0],
            code="TEST_LOCATOR",
            name="TSA Name OID",
        )
        if oid == "2.5.4.3":
            common_name = attribute.children[1]
            break
    assert common_name is not None
    original = _content(tst_info_der, common_name)
    assert original == b"Globalsign R45 TSA for CodeSign 202510"
    changed_tst_info = _rebuild_node(
        tst_info_der,
        tst_info,
        {common_name.start: _tlv_like(common_name, original[:-1] + b"1")},
    )
    old._parse_single(changed_tst_info, allow_indefinite=False)
    return _rewrite(
        raw,
        {
            econtent.start: _tlv_like(econtent, changed_tst_info),
            message_digest.start: _tlv_like(
                message_digest,
                hashlib.sha384(changed_tst_info).digest(),
            ),
        },
    )


def _independent_cms_parts(raw: bytes) -> tuple[bytes, bytes, bytes, bytes]:
    root = old._parse_single(raw, allow_indefinite=True)
    content_info = root.children[1]
    signed_data = content_info.children[1].children[0]
    econtent = signed_data.children[2].children[1].children[0]
    signer_info = signed_data.children[-1].children[0]
    signed_attributes = _encoded(raw, signer_info.children[3])
    assert signed_attributes[0] == 0xA0
    return (
        _encoded(raw, content_info),
        _content(raw, econtent),
        b"\x31" + signed_attributes[1:],
        _content(raw, signer_info.children[5]),
    )


def _canonical(value: object) -> bytes:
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


def _reself_hash_snapshot(payload: dict[str, object]) -> bytes:
    body = copy.deepcopy(payload)
    body.pop("response_semantic_snapshot_body_sha256", None)
    result = dict(body)
    result["response_semantic_snapshot_body_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def test_real_four_certificate_fixture_retains_every_exact_verification_byte(
    response: bytes,
    configured_profile,
) -> None:
    snapshot = _parse(response, configured_profile)
    content_info, tst_info, signed_attributes, signature = _independent_cms_parts(response)
    leaf, offline, cross, r6 = _certificate_ders(response)

    assert snapshot.exact_response_bytes == response
    assert snapshot.cms_content_info_ber == content_info
    assert snapshot.tst_info_der == tst_info
    assert snapshot.cms_signed_attributes_der_for_signature == signed_attributes
    assert snapshot.cms_signature_octets == signature
    assert snapshot.selected_dynamic_signer_certificate_der == leaf
    assert dict(snapshot.embedded_certificate_der_by_role) == {
        semantic_v03.DYNAMIC_SIGNER_ROLE: leaf,
        semantic_v03.OFFLINE_CA_ROLE: offline,
        semantic_v03.CROSS_CERTIFICATE_ROLE: cross,
        semantic_v03.R6_ROOT_ROLE: r6,
    }
    assert snapshot.configured_provider_profile_file_bytes == (
        configured_profile.canonical_json_bytes()
    )

    payload = json.loads(snapshot.canonical_json_bytes())
    assert payload["semantic_state"] == semantic_v03.R45_RESPONSE_SEMANTIC_STATE
    assert payload["timestamp_response"] == {
        "octets": 7668,
        "sha256": "2eee1c60f21f3b40b6195b23807375d38f1b6ec1232a32d399c8fb534e2c8371",
    }
    assert payload["cms_verification_material"] == {
        "cms_content_info_ber_octets": 7659,
        "cms_content_info_ber_sha256": (
            "435c8ea154edadfd577961564fd152450bdf9e11582923b509d13c9d6a1d307b"
        ),
        "selected_dynamic_signer_der_sha256": LEAF_SHA256,
        "signature_octets": 384,
        "signature_sha256": ("befea7c5eac647d792337275335fa83200447b04203919db4324d380e42bacda"),
        "signed_attributes_der_for_signature_octets": 325,
        "signed_attributes_der_for_signature_sha256": (
            "4246bfbc67c6637c721eb3887f74300a1de3f48b2ddd42312beec7b54c327659"
        ),
        "tst_info_der_octets": 227,
        "tst_info_der_sha256": ("d5b44d5fad0253ef8eb3f0ba7db062f5e2809d6191018d24c54f74af9cee6c06"),
    }
    assert payload["dynamic_signer"]["certificate_der_sha256"] == LEAF_SHA256
    assert payload["dynamic_signer"]["certificate_signature_verified"] is False
    assert payload["dynamic_signer"]["subject_name_der_sha256"] == (
        "b3b0627445668d2198d7734f16378cbf0e278e86bdd238d7024336f02dd2fe30"
    )
    assert payload["dynamic_signer"]["issuer_name_der_sha256"] == (
        "d21c0c76422cb780302d0719ade25e2a82f0da4827dcc00332e18bf83485bff6"
    )
    assert (
        payload["semantics"]["tsa_directory_name_der_sha256"]
        == (payload["dynamic_signer"]["subject_name_der_sha256"])
    )


def test_minimum_two_certificate_role_set_is_accepted(
    response: bytes,
    configured_profile,
) -> None:
    leaf, offline, _, _ = _certificate_ders(response)
    changed = _rewrite_certificates(response, (offline, leaf))
    snapshot = _parse(changed, configured_profile)
    payload = json.loads(snapshot.canonical_json_bytes())
    assert tuple(snapshot.embedded_certificate_der_by_role) == (
        semantic_v03.DYNAMIC_SIGNER_ROLE,
        semantic_v03.OFFLINE_CA_ROLE,
    )
    assert dict(snapshot.embedded_certificate_der_by_role) == {
        semantic_v03.DYNAMIC_SIGNER_ROLE: leaf,
        semantic_v03.OFFLINE_CA_ROLE: offline,
    }
    assert payload["semantics"]["embedded_certificate_count"] == 2
    assert payload["semantics"]["embedded_certificate_roles"] == [
        semantic_v03.DYNAMIC_SIGNER_ROLE,
        semantic_v03.OFFLINE_CA_ROLE,
    ]


def test_all_twenty_four_certificate_orders_have_identical_role_semantics(
    response: bytes,
    configured_profile,
) -> None:
    leaf, offline, cross, r6 = _certificate_ders(response)
    expected_mapping = {
        semantic_v03.DYNAMIC_SIGNER_ROLE: leaf,
        semantic_v03.OFFLINE_CA_ROLE: offline,
        semantic_v03.CROSS_CERTIFICATE_ROLE: cross,
        semantic_v03.R6_ROOT_ROLE: r6,
    }
    expected_roles = list(expected_mapping)
    for order in itertools.permutations((leaf, offline, cross, r6)):
        snapshot = _parse(_rewrite_certificates(response, order), configured_profile)
        payload = json.loads(snapshot.canonical_json_bytes())
        assert dict(snapshot.embedded_certificate_der_by_role) == expected_mapping
        assert payload["semantics"]["embedded_certificate_roles"] == expected_roles
        assert payload["semantics"]["embedded_certificate_sha256"] == [
            hashlib.sha256(expected_mapping[role]).hexdigest() for role in expected_roles
        ]


@pytest.mark.parametrize("auxiliary_index", [2, 3])
def test_each_structurally_sound_half_auxiliary_pair_is_rejected(
    response: bytes,
    configured_profile,
    auxiliary_index: int,
) -> None:
    certificates = _certificate_ders(response)
    changed = _rewrite_certificates(
        response,
        (certificates[0], certificates[1], certificates[auxiliary_index]),
    )
    old._parse_response(changed)
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == "CERT_ROLE_SET"


@pytest.mark.parametrize(
    ("certificate_indices", "expected_code"),
    [
        ((0, 2, 3), "CERT_ROLE_SET"),
        ((1, 2, 3), "DYNAMIC_SIGNER_SELECTION"),
        ((0, 1, 0), "CMS_CERTIFICATE_DUPLICATE"),
    ],
)
def test_no_other_embedded_certificate_role_set_is_admitted(
    response: bytes,
    configured_profile,
    certificate_indices: tuple[int, ...],
    expected_code: str,
) -> None:
    certificates = _certificate_ders(response)
    changed = _rewrite_certificates(
        response,
        tuple(certificates[index] for index in certificate_indices),
    )
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == expected_code


def test_dedicated_root_is_not_an_admissible_embedded_extra(
    response: bytes,
    configured_profile,
) -> None:
    leaf, offline, _, _ = _certificate_ders(response)
    dedicated_root = (MATERIAL_FIXTURE / "timestamping_root_r45_self_signed.der").read_bytes()
    changed = _rewrite_certificates(response, (leaf, offline, dedicated_root))
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == "CERT_ROLE_SET"


def test_rotated_leaf_bytes_are_selected_without_a_permanent_leaf_pin_or_hidden_verification(
    response: bytes,
    configured_profile,
) -> None:
    leaf, offline, cross, r6 = _certificate_ders(response)
    mutated_leaf = _mutate_leaf_signature_value(response)
    assert hashlib.sha256(mutated_leaf).hexdigest() == (
        "c5dad9c5842564230cfa947b1f40d23f38d8594a92adf621828d4d46f224f5d6"
    )
    original_certificate = x509.load_der_x509_certificate(leaf)
    mutated_certificate = x509.load_der_x509_certificate(mutated_leaf)
    offline_certificate = x509.load_der_x509_certificate(offline)
    offline_certificate.public_key().verify(
        original_certificate.signature,
        original_certificate.tbs_certificate_bytes,
        padding.PKCS1v15(),
        hashes.SHA384(),
    )
    with pytest.raises(InvalidSignature):
        offline_certificate.public_key().verify(
            mutated_certificate.signature,
            mutated_certificate.tbs_certificate_bytes,
            padding.PKCS1v15(),
            hashes.SHA384(),
        )

    changed = _rewrite_certificates(response, (offline, cross, r6, mutated_leaf))
    changed = _patch_ess_hash(changed, hashlib.sha256(mutated_leaf).digest())
    snapshot = _parse(changed, configured_profile)
    payload = json.loads(snapshot.canonical_json_bytes())

    assert snapshot.selected_dynamic_signer_certificate_der == mutated_leaf
    assert (
        payload["dynamic_signer"]["certificate_der_sha256"]
        == hashlib.sha256(mutated_leaf).hexdigest()
    )
    assert snapshot.dynamic_signer_certificate_signature_validated is False
    assert snapshot.cms_signature_validated is False
    with pytest.raises(InvalidSignature):
        mutated_certificate.public_key().verify(
            snapshot.cms_signature_octets,
            snapshot.cms_signed_attributes_der_for_signature,
            padding.PKCS1v15(),
            hashes.SHA384(),
        )


def test_changed_cms_signature_is_retained_but_never_implicitly_verified(
    response: bytes,
    configured_profile,
) -> None:
    original = _parse(response, configured_profile)
    leaf = x509.load_der_x509_certificate(original.selected_dynamic_signer_certificate_der)
    leaf.public_key().verify(
        original.cms_signature_octets,
        original.cms_signed_attributes_der_for_signature,
        padding.PKCS1v15(),
        hashes.SHA384(),
    )

    changed = _mutate_cms_signature_value(response)
    snapshot = _parse(changed, configured_profile)
    assert snapshot.cms_signature_octets != original.cms_signature_octets
    assert snapshot.cms_signature_validated is False
    with pytest.raises(InvalidSignature):
        leaf.public_key().verify(
            snapshot.cms_signature_octets,
            snapshot.cms_signed_attributes_der_for_signature,
            padding.PKCS1v15(),
            hashes.SHA384(),
        )


def test_duplicate_basic_constraints_is_normalized_to_the_module_error(
    response: bytes,
    configured_profile,
) -> None:
    mutated_leaf = _mutate_leaf_with_duplicate_basic_constraints(response)
    changed = _replace_dynamic_leaf_and_sync_ess(response, mutated_leaf)
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == "DYNAMIC_SIGNER_EXTENSION"


@pytest.mark.parametrize(
    ("nonce_content", "expected_code"),
    (
        (b"\x00", "TSTINFO_TSTINFO_NONCE"),
        (b"\x80", "TSTINFO_TSTINFO_NONCE"),
        (b"\x00\x01", "TSTINFO_TSTINFO_NOT_DER"),
        (b"\x01", "TSTINFO_PROFILE"),
        (b"\x01" + b"\x00" * 14, "TSTINFO_PROFILE"),
        (b"\x01" + b"\x00" * 16, "TSTINFO_PROFILE"),
    ),
    ids=("zero", "negative", "nonminimal", "one-octet", "15-octet", "17-octet"),
)
def test_nonce_integer_domain_and_length_boundaries_fail_after_digest_synchronization(
    response: bytes,
    configured_profile,
    nonce_content: bytes,
    expected_code: str,
) -> None:
    changed = _mutate_tst_info_nonce_content(response, nonce_content)
    _assert_tst_info_message_digest_is_synchronized(changed)
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == expected_code


def test_exact_16_octet_positive_nonce_is_the_boundary_control(
    response: bytes,
    configured_profile,
) -> None:
    nonce_content = b"\x01" + b"\x00" * 15
    changed = _mutate_tst_info_nonce_content(response, nonce_content)
    _assert_tst_info_message_digest_is_synchronized(changed)
    legacy = old._parse_response(changed)[0]
    assert legacy["nonce_magnitude_hex"] == nonce_content.hex()
    assert legacy["nonce_magnitude_octets"] == 16
    snapshot = _parse(changed, configured_profile)
    assert snapshot.bindings["semantics"]["nonce_magnitude_hex"] == nonce_content.hex()


def test_spki_rsa_modulus_with_a_redundant_zero_is_not_strict_der(
    response: bytes,
    configured_profile,
) -> None:
    mutated_leaf = _mutate_leaf_spki_with_redundant_modulus_zero(response)
    changed = _replace_dynamic_leaf_and_sync_ess(response, mutated_leaf)
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == "DYNAMIC_SIGNER_PUBLIC_KEY"


def test_extension_value_with_trailing_inner_der_is_rejected(
    response: bytes,
    configured_profile,
) -> None:
    mutated_leaf = _mutate_leaf_basic_constraints_with_trailing_inner_der(response)
    changed = _replace_dynamic_leaf_and_sync_ess(response, mutated_leaf)
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == "DYNAMIC_SIGNER_BASIC_CONSTRAINTS"


@pytest.mark.parametrize(
    ("oid", "replacement_der", "expected_code"),
    (
        (
            "2.5.29.19",
            b"\x30\x03\x01\x01\xff",
            "DYNAMIC_SIGNER_BASIC_CONSTRAINTS",
        ),
        ("2.5.29.15", b"\x03\x02\x06\x40", "DYNAMIC_SIGNER_KEY_USAGE"),
        (
            "2.5.29.37",
            b"\x30\x03\x06\x01\x2a",
            "DYNAMIC_SIGNER_EXTENDED_KEY_USAGE",
        ),
        ("2.5.29.14", b"\x04\x13" + b"\x00" * 19, "DYNAMIC_SIGNER_SKI"),
        ("2.5.29.35", b"\x30\x00", "DYNAMIC_SIGNER_AKI"),
        (
            "2.5.29.32",
            b"\x30\x05\x30\x03\x06\x01\x2a",
            "DYNAMIC_SIGNER_POLICY",
        ),
        ("1.3.6.1.5.5.7.1.1", b"\x30\x00", "DYNAMIC_SIGNER_AIA"),
        ("2.5.29.31", b"\x30\x00", "DYNAMIC_SIGNER_CRL_DP"),
    ),
    ids=("basic", "key-usage", "eku", "ski", "aki", "policies", "aia", "crl-dp"),
)
def test_each_registered_extension_is_typed_by_the_module_owned_parser(
    response: bytes,
    configured_profile,
    oid: str,
    replacement_der: bytes,
    expected_code: str,
) -> None:
    mutated_leaf = _replace_leaf_extension_value(response, oid, replacement_der)
    changed = _replace_dynamic_leaf_and_sync_ess(response, mutated_leaf)
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == expected_code


def test_der_legal_non_digital_signature_key_usage_reaches_semantic_comparison(
    response: bytes,
    configured_profile,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key_usage_der = b"\x03\x02\x06\x40"
    key_usage_node = old._parse_single(key_usage_der, allow_indefinite=False)
    old._require_der_tree(key_usage_der, key_usage_node)
    assert _content(key_usage_der, key_usage_node) == b"\x06\x40"

    with pytest.raises(Error) as direct:
        semantic_v03._parse_key_usage(key_usage_der)
    assert direct.value.code == "DYNAMIC_SIGNER_KEY_USAGE"

    reached = False
    production_parser = semantic_v03._parse_key_usage

    def traced_parser(raw: bytes) -> tuple[str, ...]:
        nonlocal reached
        reached = True
        return production_parser(raw)

    monkeypatch.setattr(semantic_v03, "_parse_key_usage", traced_parser)
    mutated_leaf = _replace_leaf_extension_value(response, "2.5.29.15", key_usage_der)
    changed = _replace_dynamic_leaf_and_sync_ess(response, mutated_leaf)
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert reached is True
    assert captured.value.code == "DYNAMIC_SIGNER_KEY_USAGE"


def test_certificate_policy_qualifier_domain_is_explicit_and_fail_closed() -> None:
    policy_id = b"\x06\x01\x2a"
    cps_oid = b"\x06\x08\x2b\x06\x01\x05\x05\x07\x02\x01"
    notice_oid = b"\x06\x08\x2b\x06\x01\x05\x05\x07\x02\x02"
    cps_uri = b"http://a.test"
    cps_qualifier = _der_sequence(cps_oid + _der_tlv(0x16, cps_uri))
    user_notice = _der_sequence(_der_tlv(0x0C, b"notice"))
    notice_qualifier = _der_sequence(notice_oid + user_notice)
    supported = _der_sequence(
        _der_sequence(policy_id + _der_sequence(cps_qualifier + notice_qualifier))
    )
    policy_oids, qualifier_oids, cps_uris = semantic_v03._parse_certificate_policies(supported)
    assert policy_oids == ("1.2",)
    assert qualifier_oids == {
        "1.2": (
            semantic_v03._CPS_POINTER_QUALIFIER_OID,
            semantic_v03._USER_NOTICE_QUALIFIER_OID,
        )
    }
    assert cps_uris == {"1.2": (cps_uri.decode(),)}

    unknown_oid = b"\x06\x08\x2b\x06\x01\x05\x05\x07\x02\x03"
    unknown = _der_sequence(
        _der_sequence(policy_id + _der_sequence(_der_sequence(unknown_oid + b"\x05\x00")))
    )
    with pytest.raises(Error) as captured:
        semantic_v03._parse_certificate_policies(unknown)
    assert captured.value.code == "DYNAMIC_SIGNER_POLICY"


def test_surrogate_pair_bmp_user_notice_is_rejected_after_ess_synchronization(
    response: bytes,
    configured_profile,
) -> None:
    mutated_leaf = _mutate_leaf_policy_with_surrogate_bmp_user_notice(response)
    changed = _replace_dynamic_leaf_and_sync_ess(response, mutated_leaf)
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == "DYNAMIC_SIGNER_POLICY"


def test_tsa_name_must_equal_the_dynamically_selected_leaf_subject(
    response: bytes,
    configured_profile,
) -> None:
    changed = _patch_tsa_name_and_message_digest(response)
    old._parse_response(changed)
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == "TSTINFO_TSA_SIGNER_MISMATCH"


def test_joint_sid_and_ess_selection_rejects_a_hash_only_mismatch(
    response: bytes,
    configured_profile,
) -> None:
    changed = _patch_ess_hash(response, bytes.fromhex(OFFLINE_CA_SHA256))
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == "DYNAMIC_SIGNER_SELECTION"


@pytest.mark.parametrize("dimension", ("issuer", "serial"))
def test_synchronized_sid_and_ess_identity_dimensions_do_not_select_an_unchanged_leaf(
    response: bytes,
    configured_profile,
    dimension: str,
) -> None:
    changed, mutated_leaf = _mutate_sid_and_ess_identity(
        response,
        dimension=dimension,
        mutate_leaf=False,
    )
    assert mutated_leaf is None
    legacy = _parse_signer_identity_without_registered_certificate_pins(changed)
    assert (
        legacy["signer_identifier_issuer_name_der_sha256"] == legacy["ess_issuer_name_der_sha256"]
    )
    assert legacy["signer_identifier_serial_hex"] == legacy["ess_issuer_serial_hex"]
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == "DYNAMIC_SIGNER_SELECTION"


def test_fully_synchronized_leaf_ess_and_sid_issuer_reaches_dynamic_issuer_check(
    response: bytes,
    configured_profile,
) -> None:
    changed, mutated_leaf = _mutate_sid_and_ess_identity(
        response,
        dimension="issuer",
        mutate_leaf=True,
    )
    assert mutated_leaf is not None
    legacy = _parse_signer_identity_without_registered_certificate_pins(changed)
    identity = semantic_v03._certificate_identity(
        mutated_leaf,
        role=semantic_v03.DYNAMIC_SIGNER_ROLE,
    )
    assert legacy["ess_cert_id_v2_sha256"] == hashlib.sha256(mutated_leaf).hexdigest()
    assert (
        legacy["signer_identifier_issuer_name_der_sha256"]
        == legacy["ess_issuer_name_der_sha256"]
        == hashlib.sha256(identity["issuer_name_der"]).hexdigest()
    )
    assert (
        legacy["signer_identifier_serial_hex"]
        == legacy["ess_issuer_serial_hex"]
        == identity["serial_hex"]
    )
    with pytest.raises(Error) as captured:
        _parse(changed, configured_profile)
    assert captured.value.code == "DYNAMIC_SIGNER_ISSUER"


def test_fully_synchronized_leaf_ess_and_sid_serial_is_structurally_admitted(
    response: bytes,
    configured_profile,
) -> None:
    changed, mutated_leaf = _mutate_sid_and_ess_identity(
        response,
        dimension="serial",
        mutate_leaf=True,
    )
    assert mutated_leaf is not None
    legacy = _parse_signer_identity_without_registered_certificate_pins(changed)
    identity = semantic_v03._certificate_identity(
        mutated_leaf,
        role=semantic_v03.DYNAMIC_SIGNER_ROLE,
    )
    assert legacy["ess_cert_id_v2_sha256"] == hashlib.sha256(mutated_leaf).hexdigest()
    assert (
        legacy["signer_identifier_issuer_name_der_sha256"]
        == legacy["ess_issuer_name_der_sha256"]
        == hashlib.sha256(identity["issuer_name_der"]).hexdigest()
    )
    assert (
        legacy["signer_identifier_serial_hex"]
        == legacy["ess_issuer_serial_hex"]
        == identity["serial_hex"]
    )
    snapshot = _parse(changed, configured_profile)
    payload = json.loads(snapshot.canonical_json_bytes())
    assert payload["dynamic_signer"]["serial_number_hex"] == identity["serial_hex"]
    assert payload["cms_signature_validated"] is False
    assert payload["dynamic_signer_certificate_signature_validated"] is False


def test_every_validity_path_time_request_report_and_authority_state_is_false(
    response: bytes,
    configured_profile,
) -> None:
    snapshot = _parse(response, configured_profile)
    payload = json.loads(snapshot.canonical_json_bytes())
    assert frozenset(semantic_v03._FALSE_STATE_FIELDS) == _EXPECTED_FALSE_STATE_FIELDS
    assert len(semantic_v03._FALSE_STATE_FIELDS) == len(_EXPECTED_FALSE_STATE_FIELDS)
    for field in _EXPECTED_FALSE_STATE_FIELDS:
        assert payload[field] is False
        assert getattr(snapshot, field) is False
    assert payload["dynamic_signer"]["certificate_signature_verified"] is False
    assert set(payload["limitations"]) == {
        "UNTRUSTED_RESPONSE_BYTES",
        "CMS_SIGNATURE_NOT_VERIFIED",
        "DYNAMIC_SIGNER_CERTIFICATE_SIGNATURE_NOT_VERIFIED",
        "CERTIFICATE_PATH_NOT_VALIDATED",
        "REVOCATION_NOT_VALIDATED",
        "TEMPORAL_VALIDITY_NOT_EVALUATED",
        "PROJECT_REQUEST_RESPONSE_MATCH_NOT_EVALUATED",
        "SAME_PRIVILEGE_MODIFY_RESTORE_NOT_EXCLUDED",
    }
    with pytest.raises(TypeError):
        snapshot.bindings["semantic_state"] = "FORGED"  # type: ignore[index]
    with pytest.raises(TypeError):
        snapshot.bindings["semantics"]["pki_status"] = 1  # type: ignore[index]


def test_snapshot_profile_response_and_byte_material_seals_fail_closed(
    response: bytes,
    configured_profile,
) -> None:
    snapshot = _parse(response, configured_profile)
    retained = snapshot.canonical_json_bytes()
    replayed = load_snapshot(
        retained,
        exact_response_bytes=response,
        configured_profile=configured_profile,
        exact_configured_profile_file_bytes=configured_profile.canonical_json_bytes(),
    )
    assert replayed.canonical_json_bytes() == retained

    with pytest.raises(Error) as wrong_profile:
        semantic_v03.parse_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v03(
            response,
            configured_profile=configured_profile,
            exact_configured_profile_file_bytes=(
                configured_profile.canonical_json_bytes()[:-1] + b" "
            ),
        )
    assert wrong_profile.value.code == "PROFILE_FILE_BINDING"

    seal_tampered = _parse(response, configured_profile)
    object.__setattr__(seal_tampered, "_seal", b"\x00" * 32)
    with pytest.raises(Error) as bad_seal:
        _ = seal_tampered.exact_response_bytes
    assert bad_seal.value.code == "SNAPSHOT_SEAL"

    material_tampered = _parse(response, configured_profile)
    object.__setattr__(
        material_tampered,
        "_parts",
        replace(
            material_tampered._parts,
            signature_octets=material_tampered._parts.signature_octets[:-1] + b"\x00",
        ),
    )
    with pytest.raises(Error) as bad_material:
        _ = material_tampered.cms_signature_octets
    assert bad_material.value.code == "SNAPSHOT_REPLAY"

    forged = json.loads(retained)
    forged["cms_signature_validated"] = True
    forged_bytes = _reself_hash_snapshot(forged)
    with pytest.raises(Error) as authority:
        load_snapshot(
            forged_bytes,
            exact_response_bytes=response,
            configured_profile=configured_profile,
            exact_configured_profile_file_bytes=configured_profile.canonical_json_bytes(),
        )
    assert authority.value.code == "SNAPSHOT_AUTHORITY"


def test_reself_hashed_nonauthority_snapshot_change_reaches_exact_replay_check(
    response: bytes,
    configured_profile,
) -> None:
    retained = json.loads(_parse(response, configured_profile).canonical_json_bytes())
    original_response_hash = retained["timestamp_response"]["sha256"]
    retained["timestamp_response"]["sha256"] = (
        "0" * 64 if original_response_hash != "0" * 64 else "1" * 64
    )
    changed = _reself_hash_snapshot(retained)
    validated = semantic_v03._validate_snapshot_raw(changed)
    assert validated["timestamp_response"]["sha256"] != original_response_hash
    assert all(validated[field] is False for field in semantic_v03._FALSE_STATE_FIELDS)

    with pytest.raises(Error) as replay:
        load_snapshot(
            changed,
            exact_response_bytes=response,
            configured_profile=configured_profile,
            exact_configured_profile_file_bytes=configured_profile.canonical_json_bytes(),
        )
    assert replay.value.code == "SNAPSHOT_REPLAY"


def test_factory_constructor_and_subclass_bypasses_are_closed() -> None:
    with pytest.raises(TypeError):
        semantic_v03.FH1RFC3161R45UnvalidatedResponseSemanticSnapshotV03()

    class Subclass(semantic_v03.FH1RFC3161R45UnvalidatedResponseSemanticSnapshotV03):
        pass

    forged = object.__new__(Subclass)
    with pytest.raises(TypeError):
        semantic_v03._snapshot_parts(forged)
