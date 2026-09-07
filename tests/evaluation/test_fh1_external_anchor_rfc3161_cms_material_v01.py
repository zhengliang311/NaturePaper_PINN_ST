from __future__ import annotations

import copy
import hashlib
import inspect
import json
from dataclasses import replace
from types import MappingProxyType

import pytest

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_cms_material_v01 as material_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_evidence_v01 as evidence_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_response_v01 as response_v01
from tests.evaluation import test_fh1_external_anchor_rfc3161_evidence_v01 as evidence_fixture
from tests.evaluation import test_fh1_external_anchor_rfc3161_response_v01 as response_fixture


def _bundle(
    response_bytes: bytes = response_fixture.HISTORICAL_RESPONSE,
) -> evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01:
    profile, policy, plan, envelope, request = evidence_fixture._context()
    return evidence_v01.build_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
        plan=plan,  # type: ignore[arg-type]
        envelope=envelope,  # type: ignore[arg-type]
        policy=policy,  # type: ignore[arg-type]
        validator_profile=profile,  # type: ignore[arg-type]
        timestamp_request=request,
        timestamp_response_bytes=response_bytes,
        certificate_chain_der=evidence_fixture._certificate_chain(),
        crl_der=evidence_fixture._crls(),
        evidence_collected_at=evidence_fixture.COLLECTED_AT,
    )


def _material(
    response_bytes: bytes = response_fixture.HISTORICAL_RESPONSE,
) -> material_v01.FH1RFC3161UnvalidatedCMSVerificationMaterialV01:
    return material_v01.derive_fh1_rfc3161_unvalidated_cms_verification_material_v01(
        evidence_bundle=_bundle(response_bytes)
    )


def _cms_nodes(raw: bytes) -> tuple[object, object, object]:
    root = response_v01._parse_single(raw, allow_indefinite=True)
    content_info = root.children[1]
    signed_data = content_info.children[1].children[0]
    signer_info = signed_data.children[-1].children[0]
    signature = signer_info.children[5]
    return root, content_info, signature


def _signature_bitflip(raw: bytes) -> bytes:
    _, _, signature = _cms_nodes(raw)
    changed = bytearray(raw)
    changed[signature.header_end] ^= 0x01
    return bytes(changed)


def test_historical_canary_has_exact_private_material_and_public_digests() -> None:
    material = _material()
    bindings = material.bindings
    parts = material_v01._material_parts(material)

    assert type(bindings) is MappingProxyType
    assert bindings == {
        "source_evidence_bundle_sha256": (
            "477ebb27a3074bc0947b287488c7223c413f2d00df558a8f42bf15cbb2e57717"
        ),
        "source_validator_profile_sha256": (
            "14beb5b11a2bcfba76382755983c319871c58f1e726129e0277b0cea2a80393c"
        ),
        "source_timestamp_response_sha256": (
            "41a7824ecad0e34cc3d0d34913e164250db0bcd0491f8bbac48ce85fccd2c1d4"
        ),
        "cms_content_info_ber_octets": 7651,
        "cms_content_info_ber_sha256": (
            "f2e0ef98d44fc2d81bb6388777d9b135998188e6c2cc3315180f2dcba4ff423d"
        ),
        "cms_signature_octets": 384,
        "cms_signature_sha256": (
            "3706fa4047679431b9a63959068b2bee74e6fc40494fa0a6c97fc8c242fef48e"
        ),
        "tst_info_der_octets": 219,
        "tst_info_der_sha256": ("d623e66dfb564463a386f30bb169ab9c32ca6e54bc88132755da011e9964aa51"),
        "cms_signed_attributes_der_for_signature_octets": 325,
        "cms_signed_attributes_der_for_signature_sha256": (
            "45ddd0849f1ad77f8f84ca94c41a449f9d5a5bcac5167e762e50b849b9174aba"
        ),
        "timestamp_token_signer_certificate_der_octets": 1678,
        "timestamp_token_signer_certificate_der_sha256": (
            "832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551"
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
        "cms_verification_material_sha256": (
            "e5cf3c6b201576dab301f153ce211f668aa7b65d383b1f507dd03ee1c10812ba"
        ),
    }
    assert tuple(
        (len(raw), hashlib.sha256(raw).hexdigest())
        for raw in (
            parts.cms_content_info_ber,
            parts.cms_signature_octets,
            parts.tst_info_der,
            parts.cms_signed_attributes_der_for_signature,
            parts.timestamp_token_signer_certificate_der,
        )
    ) == (
        (7651, "f2e0ef98d44fc2d81bb6388777d9b135998188e6c2cc3315180f2dcba4ff423d"),
        (384, "3706fa4047679431b9a63959068b2bee74e6fc40494fa0a6c97fc8c242fef48e"),
        (219, "d623e66dfb564463a386f30bb169ab9c32ca6e54bc88132755da011e9964aa51"),
        (325, "45ddd0849f1ad77f8f84ca94c41a449f9d5a5bcac5167e762e50b849b9174aba"),
        (1678, "832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551"),
    )


def test_content_info_preserves_exact_original_ber_without_reencoding() -> None:
    raw = response_fixture.HISTORICAL_RESPONSE
    root, content_info, _ = _cms_nodes(raw)
    status = response_v01._encoded(raw, root.children[0])
    definite_content_info = response_v01._encoded(raw, content_info)
    indefinite_content_info = (
        b"\x30\x80" + raw[content_info.header_end : content_info.content_end] + b"\x00\x00"
    )
    indefinite_response = response_fixture._sequence(status + indefinite_content_info)

    assert definite_content_info != indefinite_content_info
    parts = material_v01._material_parts(_material(indefinite_response))
    assert parts.cms_content_info_ber == indefinite_content_info
    assert parts.cms_content_info_ber[:2] == b"\x30\x80"
    assert parts.cms_content_info_ber[-2:] == b"\x00\x00"


@pytest.mark.parametrize("malformed_role", ("signed-data", "certificate-set", "signer-info"))
def test_extractor_rejects_direct_fake_navigation_trees(
    monkeypatch: pytest.MonkeyPatch,
    malformed_role: str,
) -> None:
    raw = response_fixture.HISTORICAL_RESPONSE
    original_parse_single = response_v01._parse_single
    root = original_parse_single(raw, allow_indefinite=True)
    content_info = root.children[1]
    explicit = content_info.children[1]
    signed_data = explicit.children[0]
    signed_children = list(signed_data.children)
    if malformed_role == "signed-data":
        signed_children.pop()
    elif malformed_role == "certificate-set":
        signed_children[3] = signed_children[4]
    else:
        signer_infos = signed_children[4]
        signer_info = replace(
            signer_infos.children[0], children=signer_infos.children[0].children[:5]
        )
        signed_children[4] = replace(signer_infos, children=(signer_info,))
    forged_signed_data = replace(signed_data, children=tuple(signed_children))
    forged_explicit = replace(explicit, children=(forged_signed_data,))
    forged_content_info = replace(
        content_info,
        children=(content_info.children[0], forged_explicit),
    )
    forged_root = replace(root, children=(root.children[0], forged_content_info))
    response_root_calls = 0

    def staged_parse_single(candidate: bytes, *, allow_indefinite: bool) -> object:
        nonlocal response_root_calls
        if candidate == raw and allow_indefinite:
            response_root_calls += 1
            if response_root_calls == 2:
                return forged_root
        return original_parse_single(candidate, allow_indefinite=allow_indefinite)

    monkeypatch.setattr(response_v01, "_parse_single", staged_parse_single)
    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as exc_info:
        material_v01._extract_cms_parts(raw)
    assert exc_info.value.code == "CMS_EXTRACTION"
    assert response_root_calls == 2


def test_signature_bitflip_changes_bundle_response_and_material_identity_only_as_expected() -> None:
    baseline = _material()
    changed_response = _signature_bitflip(response_fixture.HISTORICAL_RESPONSE)
    changed = _material(changed_response)
    before = baseline.bindings
    after = changed.bindings

    for key in (
        "source_evidence_bundle_sha256",
        "source_timestamp_response_sha256",
        "cms_content_info_ber_sha256",
        "cms_signature_sha256",
        "cms_verification_material_sha256",
    ):
        assert before[key] != after[key]
    for key in (
        "source_validator_profile_sha256",
        "tst_info_der_sha256",
        "cms_signed_attributes_der_for_signature_sha256",
        "timestamp_token_signer_certificate_der_sha256",
    ):
        assert before[key] == after[key]
    before_parts = material_v01._material_parts(baseline)
    after_parts = material_v01._material_parts(changed)
    assert before_parts.cms_signature_octets != after_parts.cms_signature_octets
    assert before_parts.tst_info_der == after_parts.tst_info_der
    assert (
        before_parts.cms_signed_attributes_der_for_signature
        == after_parts.cms_signed_attributes_der_for_signature
    )
    assert (
        before_parts.timestamp_token_signer_certificate_der
        == after_parts.timestamp_token_signer_certificate_der
    )


def test_private_roles_are_exact_and_cannot_be_confused() -> None:
    material = _material()
    parts = material_v01._material_parts(material)
    snapshot = response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
        response_fixture.HISTORICAL_RESPONSE
    )
    _, content_info, signature = _cms_nodes(response_fixture.HISTORICAL_RESPONSE)

    assert parts.cms_content_info_ber == response_v01._encoded(
        response_fixture.HISTORICAL_RESPONSE, content_info
    )
    assert parts.cms_signature_octets == response_v01._content(
        response_fixture.HISTORICAL_RESPONSE, signature
    )
    assert parts.tst_info_der == snapshot.tst_info_der
    assert (
        parts.cms_signed_attributes_der_for_signature
        == snapshot.cms_signed_attributes_der_for_signature
    )
    assert parts.timestamp_token_signer_certificate_der == evidence_fixture._certificate_chain()[0]
    assert parts.cms_content_info_ber[0] == 0x30
    assert parts.cms_signed_attributes_der_for_signature[0] == 0x31
    assert parts.tst_info_der[0] == 0x30
    role_bytes = (
        parts.cms_content_info_ber,
        parts.cms_signature_octets,
        parts.tst_info_der,
        parts.cms_signed_attributes_der_for_signature,
        parts.timestamp_token_signer_certificate_der,
    )
    assert len({hashlib.sha256(raw).digest() for raw in role_bytes}) == 5


def test_only_exact_evidence_bundle_can_enter_the_public_factory() -> None:
    signature = inspect.signature(
        material_v01.derive_fh1_rfc3161_unvalidated_cms_verification_material_v01
    )
    assert tuple(signature.parameters) == ("evidence_bundle",)
    assert signature.parameters["evidence_bundle"].kind is inspect.Parameter.KEYWORD_ONLY
    bundle = _bundle()

    for forbidden in (
        bundle.canonical_json_bytes(),
        bundle.binary_evidence["timestamp_response_bytes"],
        response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
            response_fixture.HISTORICAL_RESPONSE
        ),
    ):
        with pytest.raises(TypeError, match="exact type"):
            material_v01.derive_fh1_rfc3161_unvalidated_cms_verification_material_v01(
                evidence_bundle=forbidden  # type: ignore[arg-type]
            )
    with pytest.raises(TypeError, match="unexpected keyword"):
        material_v01.derive_fh1_rfc3161_unvalidated_cms_verification_material_v01(
            evidence_bundle=bundle,
            expected_signature=b"x",  # type: ignore[call-arg]
        )
    with pytest.raises(TypeError):
        material_v01.derive_fh1_rfc3161_unvalidated_cms_verification_material_v01(bundle)  # type: ignore[misc]


def test_wrong_signer_role_and_identity_fail_closed() -> None:
    bundle = _bundle()
    payload, binary = evidence_v01._bundle_snapshot(bundle)
    chain = binary[2]

    wrong_role = copy.deepcopy(payload)
    wrong_role["certificate_chain"][0]["role"] = evidence_v01.SIGNER_ISSUER
    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as role_exc:
        material_v01._select_signer_certificate(wrong_role, chain)
    assert role_exc.value.code == "SIGNER_CERTIFICATE_ROLE"

    wrong_identity = copy.deepcopy(payload)
    wrong_chain = (chain[1], *chain[1:])
    wrong_identity["certificate_chain"][0]["der_sha256"] = hashlib.sha256(chain[1]).hexdigest()
    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as id_exc:
        material_v01._select_signer_certificate(wrong_identity, wrong_chain)
    assert id_exc.value.code == "SIGNER_CERTIFICATE_IDENTITY"


def test_factory_only_seals_material_and_replays_source_evidence() -> None:
    with pytest.raises(TypeError, match="factory-issued only"):
        material_v01.FH1RFC3161UnvalidatedCMSVerificationMaterialV01()
    material = _material()
    with pytest.raises(AttributeError, match="immutable"):
        material.extra = b"x"  # type: ignore[attr-defined]
    with pytest.raises(TypeError):
        material.bindings["cms_signature_octets"] = 1  # type: ignore[index]

    object.__setattr__(material, "_cms_signature_octets", b"x")
    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as exc_info:
        _ = material.bindings
    assert exc_info.value.code in {"MATERIAL_SEAL", "CMS_SIGNATURE_SIZE"}

    material = _material()
    object.__setattr__(material._evidence_bundle, "_canonical_bytes", b"{}\n")
    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as source_exc:
        _ = material.bindings
    assert source_exc.value.code == "EVIDENCE_REPLAY"

    forged_bundle = object.__new__(evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01)
    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as forged_exc:
        material_v01.derive_fh1_rfc3161_unvalidated_cms_verification_material_v01(
            evidence_bundle=forged_bundle
        )
    assert forged_exc.value.code == "EVIDENCE_REPLAY"

    material = _material()
    object.__setattr__(material, "_evidence_bundle", object())
    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as ref_exc:
        _ = material.bindings
    assert ref_exc.value.code == "MATERIAL_SEAL"


@pytest.mark.parametrize(
    "slot",
    (
        "_evidence_bundle",
        "_bindings",
        "_seal",
        "_cms_content_info_ber",
        "_cms_signature_octets",
        "_tst_info_der",
        "_signed_attributes_der",
        "_signer_certificate_der",
        "_provenance",
    ),
)
def test_each_sealed_material_slot_tamper_fails_with_a_domain_error(slot: str) -> None:
    material = _material()
    if slot == "_evidence_bundle":
        replacement: object = object()
    elif slot == "_bindings":
        forged = dict(material.bindings)
        forged["cms_signature_octets"] = int(forged["cms_signature_octets"]) + 1
        replacement = MappingProxyType(forged)
    elif slot == "_seal":
        replacement = bytes([material._seal[0] ^ 1]) + material._seal[1:]
    elif slot == "_provenance":
        replacement = object()
    else:
        raw = getattr(material, slot)
        replacement = bytes([raw[0] ^ 1]) + raw[1:]
    object.__setattr__(material, slot, replacement)

    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error):
        _ = material.bindings


def test_evidence_aba_cannot_mix_source_digest_and_decoded_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle = _bundle()
    alternate = _bundle(_signature_bitflip(response_fixture.HISTORICAL_RESPONSE))
    captured_raw = bundle._canonical_bytes
    alternate_raw = alternate._canonical_bytes
    original = evidence_v01._validated_snapshot
    observed_inputs: list[bytes] = []

    def aba(raw: object) -> object:
        assert type(raw) is bytes
        observed_inputs.append(raw)
        object.__setattr__(bundle, "_canonical_bytes", alternate_raw)
        try:
            return original(raw)
        finally:
            object.__setattr__(bundle, "_canonical_bytes", captured_raw)

    monkeypatch.setattr(evidence_v01, "_validated_snapshot", aba)
    material = material_v01.derive_fh1_rfc3161_unvalidated_cms_verification_material_v01(
        evidence_bundle=bundle
    )

    assert len(observed_inputs) >= 2
    assert all(raw == captured_raw for raw in observed_inputs)
    assert (
        material.bindings["source_timestamp_response_sha256"]
        == "41a7824ecad0e34cc3d0d34913e164250db0bcd0491f8bbac48ce85fccd2c1d4"
    )


def test_evidence_change_that_is_not_restored_is_detected_as_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle = _bundle()
    alternate_raw = _bundle(
        _signature_bitflip(response_fixture.HISTORICAL_RESPONSE)
    )._canonical_bytes
    original = evidence_v01._validated_snapshot

    def drift(raw: object) -> object:
        result = original(raw)
        object.__setattr__(bundle, "_canonical_bytes", alternate_raw)
        return result

    monkeypatch.setattr(evidence_v01, "_validated_snapshot", drift)
    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as exc_info:
        material_v01.derive_fh1_rfc3161_unvalidated_cms_verification_material_v01(
            evidence_bundle=bundle
        )
    assert exc_info.value.code == "EVIDENCE_DRIFT"


def test_bindings_property_returns_the_verified_local_capture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    material = _material()
    expected = dict(material.bindings)
    forged = dict(expected)
    forged["cms_signature_octets"] = 1
    forged_proxy = MappingProxyType(forged)
    original = material_v01._material_snapshot

    def swap_after_validation(value: object) -> object:
        captured = original(value)
        object.__setattr__(value, "_bindings", forged_proxy)
        return captured

    monkeypatch.setattr(material_v01, "_material_snapshot", swap_after_validation)
    observed = material.bindings
    assert dict(observed) == expected
    assert observed is not forged_proxy


@pytest.mark.parametrize(
    ("identity", "code"),
    (
        (("0" * 64, "01"), "SIGNER_CERTIFICATE_ISSUER"),
        (
            (
                "d21c0c76422cb780302d0719ade25e2a82f0da4827dcc00332e18bf83485bff6",
                "01",
            ),
            "SIGNER_CERTIFICATE_SERIAL",
        ),
    ),
)
def test_sid_and_ess_agreement_cannot_override_actual_certificate_identity(
    monkeypatch: pytest.MonkeyPatch,
    identity: tuple[str, str],
    code: str,
) -> None:
    monkeypatch.setattr(material_v01, "_certificate_issuer_and_serial", lambda _raw: identity)
    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as exc_info:
        _material()
    assert exc_info.value.code == code


def test_real_response_with_internally_equal_wrong_sid_and_ess_issuer_is_rejected() -> None:
    wrong_issuer = response_fixture._globalsign_name(
        country_name_value=b"US",
        organization_name_value=b"Unrelated Issuer",
        common_name_value=response_fixture._tlv(0x13, b"Unrelated TSA"),
    )
    response = response_fixture._build_response(
        ess_issuer_name_der=wrong_issuer,
        signer_issuer_name_der=wrong_issuer,
    )
    snapshot = response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(response)
    assert (
        snapshot.bindings["signer_identifier_issuer_name_der_sha256"]
        == snapshot.bindings["ess_issuer_name_der_sha256"]
    )

    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as exc_info:
        _material(response)
    assert exc_info.value.code == "SIGNER_CERTIFICATE_ISSUER"


def test_access_replays_response_parser_and_resource_caps_are_domain_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    material = _material()
    original = (
        material_v01._response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01
    )
    calls = 0

    def counted(raw: object) -> object:
        nonlocal calls
        calls += 1
        return original(raw)

    monkeypatch.setattr(
        material_v01._response_v01,
        "parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01",
        counted,
    )
    _ = material.bindings
    _ = material.bindings
    assert calls == 2

    monkeypatch.setattr(material_v01, "MAX_RFC3161_CMS_SIGNATURE_BYTES", 1)
    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as cap_exc:
        _ = material.bindings
    assert cap_exc.value.code == "CMS_SIGNATURE_SIZE"


def test_malformed_response_error_is_normalized_at_material_boundary() -> None:
    malformed_bundle = _bundle(b"not-an-rfc3161-response")
    with pytest.raises(material_v01.FH1ExternalAnchorRFC3161CMSMaterialV01Error) as exc_info:
        material_v01.derive_fh1_rfc3161_unvalidated_cms_verification_material_v01(
            evidence_bundle=malformed_bundle
        )
    assert exc_info.value.code == "RESPONSE_REPLAY"


def test_public_surface_leaks_no_bytes_and_every_qualification_is_false() -> None:
    material = _material()
    bindings = material.bindings
    qualification_keys = {
        "cryptographic_verification_performed",
        "cms_signature_authenticity_established",
        "certificate_path_trust_established",
        "revocation_status_established",
        "temporal_validity_established",
        "eligible_for_external_anchor_report",
        "authorizes_research_execution",
        "production_qualified",
        "authorization_issued",
        "research_execution_allowed",
        "cross_machine_pooling_allowed",
    }

    assert all(bindings[key] is False for key in qualification_keys)
    assert all(type(value) is not bytes for value in bindings.values())
    assert "validation_result" not in bindings
    assert "VALID" not in bindings.values()
    assert not hasattr(material, "validate")
    assert not hasattr(material, "report")
    assert not hasattr(material, "cms_content_info_ber")
    assert not hasattr(material, "cms_signature_octets")
    assert not hasattr(material, "tst_info_der")
    assert not hasattr(material, "cms_signed_attributes_der_for_signature")
    assert not hasattr(material, "timestamp_token_signer_certificate_der")
    assert all(not name.lower().startswith("validate") for name in material_v01.__all__)
    assert all("report" not in name.lower() for name in material_v01.__all__)
    assert json.dumps(dict(bindings), allow_nan=False)
