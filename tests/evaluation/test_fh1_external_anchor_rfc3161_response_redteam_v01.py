from __future__ import annotations

import hashlib
import random
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v01 as plan_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_request_v01 as request_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_response_v01 as response_v01
from tests.evaluation import test_fh1_external_anchor_rfc3161_request_v01 as request_fixture

FIXTURE_RESPONSE = (
    Path(__file__).parents[1]
    / "fixtures"
    / "fh1_rfc3161_globalsign_canary_v01"
    / "timestamp_response.tsr"
)


def _snapshot() -> response_v01.FH1RFC3161UnvalidatedResponseSemanticSnapshotV01:
    return response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
        FIXTURE_RESPONSE.read_bytes()
    )


def _request(
    monkeypatch: pytest.MonkeyPatch,
) -> request_v01.FH1RFC3161UnvalidatedTimestampRequestV01:
    policy, plan, envelope = request_fixture._context("response-redteam")
    monkeypatch.setattr(
        request_v01.secrets,
        "token_bytes",
        lambda count: bytes(range(1, count + 1)),
    )
    return request_v01.generate_fh1_rfc3161_timestamp_request_v01(
        plan=plan,
        envelope=envelope,
        policy=policy,
    )


def test_canary_semantics_are_internally_cross_checkable_but_never_validity() -> None:
    snapshot = _snapshot()
    bindings = dict(snapshot.bindings)

    assert bindings["response_sha256"] == hashlib.sha256(FIXTURE_RESPONSE.read_bytes()).hexdigest()
    assert (
        bindings["cms_message_digest_sha384"] == hashlib.sha384(snapshot.tst_info_der).hexdigest()
    )
    assert bindings["ess_cert_id_v2_sha256"] == plan_v01.GLOBALSIGN_SIGNER_CERTIFICATE_SHA256
    assert bindings["tsa_name_present"] is True
    assert snapshot.cms_signed_attributes_der_for_signature.startswith(b"\x31")
    assert not {
        "VALID",
        "anchored_at",
        "validation_result",
        "validated_at",
    }.intersection(bindings)


def test_signature_byte_mutation_remains_explicitly_unvalidated_semantics() -> None:
    raw = FIXTURE_RESPONSE.read_bytes()
    mutated = raw[:-1] + bytes((raw[-1] ^ 1,))

    original = _snapshot()
    changed = response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(mutated)
    original_bindings = dict(original.bindings)
    changed_bindings = dict(changed.bindings)

    assert changed_bindings["response_sha256"] != original_bindings["response_sha256"]
    for name in (
        "message_imprint_sha256",
        "nonce_magnitude_hex",
        "gen_time",
        "cms_message_digest_sha384",
        "ess_cert_id_v2_sha256",
    ):
        assert changed_bindings[name] == original_bindings[name]
    assert "validation_result" not in changed_bindings


def test_canary_signature_input_matches_an_independent_rsa_sha384_verifier() -> None:
    raw = FIXTURE_RESPONSE.read_bytes()
    snapshot = _snapshot()
    root = response_v01._parse_single(raw, allow_indefinite=True)
    signed_data = root.children[1].children[1].children[0]
    certificates = signed_data.children[3]
    signer_info = signed_data.children[4].children[0]

    signer_der = next(
        response_v01._encoded(raw, certificate)
        for certificate in certificates.children
        if hashlib.sha256(response_v01._encoded(raw, certificate)).hexdigest()
        == plan_v01.GLOBALSIGN_SIGNER_CERTIFICATE_SHA256
    )
    public_key = x509.load_der_x509_certificate(signer_der).public_key()
    assert isinstance(public_key, rsa.RSAPublicKey)
    public_key.verify(
        response_v01._content(raw, signer_info.children[5]),
        snapshot.cms_signed_attributes_der_for_signature,
        padding.PKCS1v15(),
        hashes.SHA384(),
    )
    assert len(snapshot.cms_signed_attributes_der_for_signature) == 325
    assert hashlib.sha256(snapshot.cms_signed_attributes_der_for_signature).hexdigest() == (
        "45ddd0849f1ad77f8f84ca94c41a449f9d5a5bcac5167e762e50b849b9174aba"
    )
    assert "validation_result" not in snapshot.bindings


def test_outer_indefinite_ber_is_bounded_and_semantically_equivalent() -> None:
    raw = FIXTURE_RESPONSE.read_bytes()
    assert raw[:2] == b"\x30\x82"
    indefinite = b"\x30\x80" + raw[4:] + b"\x00\x00"

    definite = _snapshot()
    replayed = response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(indefinite)
    expected = dict(definite.bindings)
    observed = dict(replayed.bindings)
    expected.pop("response_sha256")
    observed.pop("response_sha256")
    assert observed == expected


def test_nonminimal_ber_length_depth_and_node_exhaustion_fail_closed() -> None:
    raw = FIXTURE_RESPONSE.read_bytes()
    nonminimal_length = raw[:1] + b"\x83\x00" + raw[2:]
    depth_bomb = b"\x30\x80" * (response_v01.MAX_RFC3161_RESPONSE_BER_DEPTH + 1)
    depth_bomb += b"\x05\x00"
    depth_bomb += b"\x00\x00" * (response_v01.MAX_RFC3161_RESPONSE_BER_DEPTH + 1)
    node_bomb = (
        b"\x30\x80" + b"\x05\x00" * (response_v01.MAX_RFC3161_RESPONSE_BER_NODES + 1) + b"\x00\x00"
    )

    for candidate, code in (
        (nonminimal_length, "ASN1_NON_MINIMAL_LENGTH"),
        (depth_bomb, "ASN1_DEPTH_LIMIT"),
        (node_bomb, "ASN1_NODE_LIMIT"),
    ):
        with pytest.raises(response_v01.FH1ExternalAnchorRFC3161ResponseV01Error) as raised:
            response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(candidate)
        assert raised.value.code == code


def test_snapshot_seal_cannot_be_mutated_through_its_private_mapping() -> None:
    snapshot = _snapshot()
    original_status = snapshot.bindings["pki_status"]

    with pytest.raises(TypeError):
        snapshot._bindings["pki_status"] = 99  # type: ignore[index]
    assert snapshot.bindings["pki_status"] == original_status


def test_comparison_is_a_negative_semantic_result_and_its_seal_is_immutable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    comparison = response_v01.compare_fh1_rfc3161_unvalidated_response_to_request_v01(
        response=_snapshot(),
        request=_request(monkeypatch),
    )

    assert comparison.failure_code == response_v01.MESSAGE_IMPRINT_MISMATCH
    assert comparison.bindings["cryptographic_validation_performed"] is False
    with pytest.raises(TypeError):
        comparison._bindings["failure_code"] = "VALID"  # type: ignore[index]
    assert comparison.failure_code == response_v01.MESSAGE_IMPRINT_MISMATCH


def test_deterministic_random_inputs_have_only_the_domain_failure_surface() -> None:
    generator = random.Random(3161)
    for _ in range(500):
        raw = bytes(generator.randrange(256) for _ in range(generator.randrange(513)))
        try:
            response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(raw)
        except response_v01.FH1ExternalAnchorRFC3161ResponseV01Error:
            pass


def test_deterministic_canary_bit_mutations_never_escape_the_domain_surface() -> None:
    baseline = FIXTURE_RESPONSE.read_bytes()
    generator = random.Random(5035)
    accepted_unvalidated = 0
    for _ in range(500):
        raw = bytearray(baseline)
        for _ in range(1 + generator.randrange(4)):
            position = generator.randrange(len(raw))
            raw[position] ^= 1 << generator.randrange(8)
        try:
            response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(bytes(raw))
            accepted_unvalidated += 1
        except response_v01.FH1ExternalAnchorRFC3161ResponseV01Error:
            pass
    assert 0 < accepted_unvalidated < 500


@pytest.mark.parametrize("invalid", [bytearray(b"x"), memoryview(b"x"), "x", None])
def test_public_parser_requires_exact_bytes(invalid: object) -> None:
    with pytest.raises(TypeError, match="exact type bytes"):
        response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
            invalid  # type: ignore[arg-type]
        )
