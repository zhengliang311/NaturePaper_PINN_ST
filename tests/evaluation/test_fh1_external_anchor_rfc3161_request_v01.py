from __future__ import annotations

import hashlib
import json

import pytest

from cascade_pinn.evaluation import fh1_cadence_plan_v02 as plan_v02
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v01 as plan_anchor_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_request_v01 as request_v01
from tests.evaluation import test_fh1_external_anchor_rfc3161_plan_v01 as plan_fixture


def _context(
    label: str = "registered-validator-profile",
) -> tuple[
    plan_anchor_v01.FH1RFC3161AnchorValidationPolicyV01,
    plan_v02.FH1CadencePlanBundleV02,
    plan_anchor_v01.FH1RFC3161PlanAnchorRequestEnvelopeV01,
]:
    policy = plan_fixture._policy(label)
    plan = plan_fixture._plan(policy=policy)
    envelope = plan_anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(plan)
    return policy, plan, envelope


def _valid_nonce() -> bytes:
    return bytes(range(1, plan_anchor_v01.MINIMUM_NONCE_OCTETS + 1))


def _request_der(
    *,
    imprint: bytes,
    version_content: bytes = b"\x01",
    algorithm_oid: str = plan_anchor_v01.SHA256_OID,
    include_null: bool = True,
    hashed_message: bytes | None = None,
    policy_oid: str = plan_anchor_v01.GLOBALSIGN_TSA_POLICY_OID,
    nonce_content: bytes | None = None,
    boolean_content: bytes = b"\xff",
    extra: bytes = b"",
) -> bytes:
    algorithm_content = request_v01._der_tlv(
        request_v01.DER_OBJECT_IDENTIFIER,
        request_v01._oid_content(algorithm_oid),
    )
    if include_null:
        algorithm_content += request_v01._der_tlv(request_v01.DER_NULL, b"")
    algorithm = request_v01._der_tlv(request_v01.DER_SEQUENCE, algorithm_content)
    message = imprint if hashed_message is None else hashed_message
    message_imprint = request_v01._der_tlv(
        request_v01.DER_SEQUENCE,
        algorithm + request_v01._der_tlv(request_v01.DER_OCTET_STRING, message),
    )
    nonce = (
        request_v01._positive_integer_content(_valid_nonce())
        if nonce_content is None
        else nonce_content
    )
    content = b"".join(
        (
            request_v01._der_tlv(request_v01.DER_INTEGER, version_content),
            message_imprint,
            request_v01._der_tlv(
                request_v01.DER_OBJECT_IDENTIFIER,
                request_v01._oid_content(policy_oid),
            ),
            request_v01._der_tlv(request_v01.DER_INTEGER, nonce),
            request_v01._der_tlv(request_v01.DER_BOOLEAN, boolean_content),
            extra,
        )
    )
    return request_v01._der_tlv(request_v01.DER_SEQUENCE, content)


def test_generated_request_is_exact_replayable_der(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy, plan, envelope = _context()
    nonce = _valid_nonce()
    monkeypatch.setattr(request_v01.secrets, "token_bytes", lambda count: nonce)

    request = request_v01.generate_fh1_rfc3161_timestamp_request_v01(
        plan=plan,
        envelope=envelope,
        policy=policy,
    )
    raw = request.der_bytes
    bindings = dict(request.bindings)
    expected_imprint = hashlib.sha256(envelope.canonical_json_bytes()).hexdigest()

    assert len(raw) <= plan_anchor_v01.MAX_RFC3161_TIMESTAMP_REQUEST_DER_BYTES
    assert bindings["message_imprint_sha256"] == expected_imprint
    assert bindings["nonce_magnitude_hex"] == nonce.hex()
    assert bindings["timestamp_request_der_sha256"] == hashlib.sha256(raw).hexdigest()
    assert request.der_sha256 == hashlib.sha256(raw).hexdigest()
    loaded = request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
        raw,
        plan=plan,
        envelope=envelope,
        policy=policy,
    )
    assert loaded.der_bytes == raw
    assert loaded.bindings == request.bindings
    assert request.origin == request_v01.CSPRNG_GENERATED_THIS_PROCESS
    assert loaded.origin == request_v01.REPLAYED_FROM_EXACT_BYTES


def test_nonce_source_resamples_zero_leading_octet_without_caller_nonce(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy, plan, envelope = _context()
    values = iter((b"\x00" * 16, _valid_nonce()))
    calls: list[int] = []

    def token_bytes(count: int) -> bytes:
        calls.append(count)
        return next(values)

    monkeypatch.setattr(request_v01.secrets, "token_bytes", token_bytes)
    request = request_v01.generate_fh1_rfc3161_timestamp_request_v01(
        plan=plan,
        envelope=envelope,
        policy=policy,
    )
    assert request.bindings["nonce_magnitude_hex"] == _valid_nonce().hex()
    assert calls == [16, 16]


@pytest.mark.parametrize("returned", [b"short", bytearray(b"x" * 16), True])
def test_nonce_source_wrong_shape_fails_closed(
    monkeypatch: pytest.MonkeyPatch, returned: object
) -> None:
    policy, plan, envelope = _context()
    monkeypatch.setattr(request_v01.secrets, "token_bytes", lambda _count: returned)
    with pytest.raises(
        request_v01.FH1ExternalAnchorRFC3161RequestV01Error,
        match="nonce source",
    ):
        request_v01.generate_fh1_rfc3161_timestamp_request_v01(
            plan=plan,
            envelope=envelope,
            policy=policy,
        )


def test_nonce_source_repeated_zero_leading_octet_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy, plan, envelope = _context()
    calls = 0

    def zeros(count: int) -> bytes:
        nonlocal calls
        calls += 1
        return b"\x00" * count

    monkeypatch.setattr(request_v01.secrets, "token_bytes", zeros)
    with pytest.raises(
        request_v01.FH1ExternalAnchorRFC3161RequestV01Error,
        match="did not produce",
    ):
        request_v01.generate_fh1_rfc3161_timestamp_request_v01(
            plan=plan,
            envelope=envelope,
            policy=policy,
        )
    assert calls == 256


@pytest.mark.parametrize(
    "mutation",
    [
        {"version_content": b"\x02"},
        {"version_content": b"\x00\x01"},
        {"algorithm_oid": plan_anchor_v01.SHA384_OID},
        {"include_null": False},
        {"hashed_message": b"x" * 31},
        {"policy_oid": "1.2.3.4"},
        {"nonce_content": b"\x80" + b"x" * 15},
        {"nonce_content": b"\x00\x01" + b"x" * 15},
        {"nonce_content": b"\x01" * 15},
        {"nonce_content": b"\x01" * 17},
        {"nonce_content": b"\x01" * 33},
        {"boolean_content": b"\x01"},
        {"extra": b"\xa0\x00"},
    ],
)
def test_strict_der_profile_rejects_semantic_and_encoding_mutations(
    mutation: dict[str, object],
) -> None:
    policy, plan, envelope = _context()
    imprint = hashlib.sha256(envelope.canonical_json_bytes()).digest()
    raw = _request_der(imprint=imprint, **mutation)  # type: ignore[arg-type]
    with pytest.raises(request_v01.FH1ExternalAnchorRFC3161RequestV01Error):
        request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
            raw,
            plan=plan,
            envelope=envelope,
            policy=policy,
        )


def test_strict_der_rejects_nonminimal_indefinite_truncated_and_trailing_forms() -> None:
    policy, plan, envelope = _context()
    imprint = hashlib.sha256(envelope.canonical_json_bytes()).digest()
    raw = _request_der(imprint=imprint)
    assert raw[1] < 0x80
    invalid = (
        raw[:1] + b"\x81" + raw[1:],
        raw[:1] + b"\x80" + raw[2:] + b"\x00\x00",
        raw[:-1],
        raw + b"\x00",
        b"",
        b"x" * (plan_anchor_v01.MAX_RFC3161_TIMESTAMP_REQUEST_DER_BYTES + 1),
    )
    for candidate in invalid:
        with pytest.raises(request_v01.FH1ExternalAnchorRFC3161RequestV01Error):
            request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
                candidate,
                plan=plan,
                envelope=envelope,
                policy=policy,
            )


def test_wrong_envelope_imprint_and_wrong_policy_are_rejected() -> None:
    first_policy, first_plan, first_envelope = _context("first")
    second_policy, _, second_envelope = _context("second")
    raw = request_v01._timestamp_request_der(
        message_imprint=hashlib.sha256(second_envelope.canonical_json_bytes()).digest(),
        nonce_magnitude=_valid_nonce(),
    )
    with pytest.raises(
        request_v01.FH1ExternalAnchorRFC3161RequestV01Error,
        match="message imprint differs",
    ):
        request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
            raw,
            plan=first_plan,
            envelope=first_envelope,
            policy=first_policy,
        )
    with pytest.raises(
        request_v01.FH1ExternalAnchorRFC3161RequestV01Error,
        match="policy digests differ",
    ):
        request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
            raw,
            plan=first_plan,
            envelope=first_envelope,
            policy=second_policy,
        )


def test_structurally_loaded_envelope_for_false_subject_cannot_generate_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy, plan, envelope = _context()
    payload = json.loads(envelope.canonical_json_bytes())
    payload["subject_file_sha256"] = "f" * 64
    fake = plan_anchor_v01.load_fh1_rfc3161_plan_anchor_request_envelope_v01(
        plan_fixture._resign(payload, "request_envelope_body_sha256")
    )
    monkeypatch.setattr(request_v01.secrets, "token_bytes", lambda _count: _valid_nonce())
    with pytest.raises(
        request_v01.FH1ExternalAnchorRFC3161RequestV01Error,
        match="not intact",
    ):
        request_v01.generate_fh1_rfc3161_timestamp_request_v01(
            plan=plan,
            envelope=fake,
            policy=policy,
        )


def test_request_is_factory_only_immutable_and_revalidates_sealed_der(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(TypeError, match="factory-issued only"):
        request_v01.FH1RFC3161UnvalidatedTimestampRequestV01()
    policy, plan, envelope = _context()
    monkeypatch.setattr(request_v01.secrets, "token_bytes", lambda _count: _valid_nonce())
    request = request_v01.generate_fh1_rfc3161_timestamp_request_v01(
        plan=plan,
        envelope=envelope,
        policy=policy,
    )
    with pytest.raises(AttributeError, match="immutable"):
        request.extra = "x"  # type: ignore[attr-defined]
    object.__setattr__(request, "_der_bytes", b"\x30\x00")
    with pytest.raises(request_v01.FH1ExternalAnchorRFC3161RequestV01Error):
        _ = request.der_bytes


def test_loader_requires_exact_types() -> None:
    policy, plan, envelope = _context()
    with pytest.raises(TypeError, match="exact type bytes"):
        request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
            bytearray(b"x"),  # type: ignore[arg-type]
            plan=plan,
            envelope=envelope,
            policy=policy,
        )
    with pytest.raises(TypeError, match="exact type FH1RFC3161PlanAnchorRequestEnvelopeV01"):
        request_v01.generate_fh1_rfc3161_timestamp_request_v01(
            plan=plan,
            envelope=object(),  # type: ignore[arg-type]
            policy=policy,
        )
    with pytest.raises(TypeError, match="exact type FH1CadencePlanBundleV02"):
        request_v01.generate_fh1_rfc3161_timestamp_request_v01(
            plan=object(),  # type: ignore[arg-type]
            envelope=envelope,
            policy=policy,
        )
    with pytest.raises(TypeError, match="exact type FH1RFC3161AnchorValidationPolicyV01"):
        request_v01.generate_fh1_rfc3161_timestamp_request_v01(
            plan=plan,
            envelope=envelope,
            policy=object(),  # type: ignore[arg-type]
        )


def test_valid_policy_replacement_during_generation_is_detected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy, plan, envelope = _context("first")
    alternate, _, _ = _context("alternate")

    def replace_policy(_count: int) -> bytes:
        object.__setattr__(policy, "_canonical_bytes", alternate.canonical_json_bytes())
        return _valid_nonce()

    monkeypatch.setattr(request_v01.secrets, "token_bytes", replace_policy)
    with pytest.raises(
        request_v01.FH1ExternalAnchorRFC3161RequestV01Error,
        match="policy digests differ|changed during request generation",
    ):
        request_v01.generate_fh1_rfc3161_timestamp_request_v01(
            plan=plan,
            envelope=envelope,
            policy=policy,
        )
