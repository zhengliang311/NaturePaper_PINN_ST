from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from types import MappingProxyType, ModuleType

import pytest

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v01 as plan_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_request_v01 as request_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_response_v01 as response_v01

# Pin fixture imports to this repository on hosts where an unrelated installed
# package has claimed the otherwise-namespace-package name ``tests``.
_TESTS_NAMESPACE = ModuleType("tests")
_TESTS_NAMESPACE.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["tests"] = _TESTS_NAMESPACE


FIXTURE_DIRECTORY = Path("tests/fixtures/fh1_rfc3161_globalsign_canary_v01")
HISTORICAL_RESPONSE = (FIXTURE_DIRECTORY / "timestamp_response.tsr").read_bytes()
HISTORICAL_REQUEST = (FIXTURE_DIRECTORY / "historical_request.tsq").read_bytes()


def _length(length: int) -> bytes:
    if length < 0x80:
        return bytes((length,))
    encoded = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes((0x80 | len(encoded),)) + encoded


def _tlv(tag: int, content: bytes) -> bytes:
    return bytes((tag,)) + _length(len(content)) + content


def _sequence(content: bytes) -> bytes:
    return _tlv(0x30, content)


def _set(*values: bytes, sort: bool = True) -> bytes:
    ordered = sorted(values) if sort else list(values)
    return _tlv(0x31, b"".join(ordered))


def _integer(value: int) -> bytes:
    if value == 0:
        content = b"\x00"
    else:
        content = value.to_bytes((value.bit_length() + 7) // 8, "big")
        if content[0] & 0x80:
            content = b"\x00" + content
    return _tlv(0x02, content)


def _oid(value: str) -> bytes:
    return _tlv(0x06, request_v01._oid_content(value))


def _encoded(raw: bytes, node: object) -> bytes:
    return raw[node.start : node.end]  # type: ignore[attr-defined]


_RESPONSE_ROOT = response_v01._parse_single(HISTORICAL_RESPONSE, allow_indefinite=True)
_CONTENT_INFO = _RESPONSE_ROOT.children[1]
_SIGNED_DATA = _CONTENT_INFO.children[1].children[0]
_ENCAP = _SIGNED_DATA.children[2]
_CERTIFICATE_SET = _SIGNED_DATA.children[3]
_SIGNER_INFO = _SIGNED_DATA.children[4].children[0]
_FIXTURE_CERTIFICATES = tuple(
    _encoded(HISTORICAL_RESPONSE, node) for node in _CERTIFICATE_SET.children
)
_FIXTURE_TST_INFO = response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
    HISTORICAL_RESPONSE
).tst_info_der
_TST_ROOT = response_v01._parse_single(_FIXTURE_TST_INFO, allow_indefinite=False)
_TST_FIELDS = tuple(_encoded(_FIXTURE_TST_INFO, node) for node in _TST_ROOT.children)


def _attribute(oid: str, value: bytes) -> bytes:
    return _sequence(_oid(oid) + _set(value))


def _fixture_attributes(
    *,
    tst_info: bytes,
    ess_issuer_name_der: bytes | None = None,
) -> list[bytes]:
    result: list[bytes] = []
    signed_attributes = _SIGNER_INFO.children[3]
    for node in signed_attributes.children:
        observed_oid = response_v01._oid(
            HISTORICAL_RESPONSE,
            node.children[0],
            code="TEST",
            name="fixture attribute",
        )
        if observed_oid == response_v01.CMS_MESSAGE_DIGEST_ATTRIBUTE_OID:
            result.append(
                _attribute(
                    observed_oid,
                    _tlv(0x04, hashlib.sha384(tst_info).digest()),
                )
            )
        elif (
            observed_oid == response_v01.ESS_SIGNING_CERTIFICATE_V2_ATTRIBUTE_OID
            and ess_issuer_name_der is not None
        ):
            signing_certificate_v2 = node.children[1].children[0]
            ess_cert_id_v2 = signing_certificate_v2.children[0].children[0]
            issuer_serial = ess_cert_id_v2.children[1]
            replacement_issuer_serial = _sequence(
                _sequence(_tlv(0xA4, ess_issuer_name_der))
                + _encoded(HISTORICAL_RESPONSE, issuer_serial.children[1])
            )
            replacement_ess_cert_id_v2 = _sequence(
                _encoded(HISTORICAL_RESPONSE, ess_cert_id_v2.children[0])
                + replacement_issuer_serial
            )
            replacement_signing_certificate_v2 = _sequence(_sequence(replacement_ess_cert_id_v2))
            result.append(_attribute(observed_oid, replacement_signing_certificate_v2))
        else:
            result.append(_encoded(HISTORICAL_RESPONSE, node))
    return result


def _build_response(
    *,
    tst_info: bytes = _FIXTURE_TST_INFO,
    status: int = 0,
    token_count: int = 1,
    content_type_oid: str = response_v01.PKCS7_SIGNED_DATA_OID,
    econtent_type_oid: str = response_v01.TST_INFO_CONTENT_TYPE_OID,
    econtent_mode: str = "primitive",
    signed_attrs_mode: str = "der",
    certificate_der: tuple[bytes, ...] = _FIXTURE_CERTIFICATES,
    signer_count: int = 1,
    include_crls: bool = False,
    ess_issuer_name_der: bytes | None = None,
    signer_issuer_name_der: bytes | None = None,
) -> bytes:
    attributes = _fixture_attributes(
        tst_info=tst_info,
        ess_issuer_name_der=ess_issuer_name_der,
    )
    if signed_attrs_mode == "over-limit":
        attributes = [attributes[0]] * (response_v01.MAX_RFC3161_SIGNED_ATTRIBUTES + 1)
    ordered = sorted(attributes)
    if signed_attrs_mode == "unsorted":
        ordered = list(reversed(ordered))
    if signed_attrs_mode == "indefinite":
        signed_attributes = b"\xa0\x80" + b"".join(ordered) + b"\x00\x00"
    else:
        signed_attributes = _tlv(0xA0, b"".join(ordered))

    signer_children = _SIGNER_INFO.children
    signer_identifier = _encoded(HISTORICAL_RESPONSE, signer_children[1])
    if signer_issuer_name_der is not None:
        signer_identifier = _sequence(
            signer_issuer_name_der + _encoded(HISTORICAL_RESPONSE, signer_children[1].children[1])
        )
    signer_info = _sequence(
        b"".join(
            (
                _encoded(HISTORICAL_RESPONSE, signer_children[0]),
                signer_identifier,
                _encoded(HISTORICAL_RESPONSE, signer_children[2]),
                signed_attributes,
                _encoded(HISTORICAL_RESPONSE, signer_children[4]),
                _encoded(HISTORICAL_RESPONSE, signer_children[5]),
            )
        )
    )

    if econtent_mode == "primitive":
        octets = _tlv(0x04, tst_info)
    else:
        split = max(1, len(tst_info) // 2)
        segments = _tlv(0x04, tst_info[:split]) + _tlv(0x04, tst_info[split:])
        if econtent_mode == "constructed-definite":
            octets = _tlv(0x24, segments)
        elif econtent_mode == "constructed-indefinite":
            octets = b"\x24\x80" + segments + b"\x00\x00"
        else:
            raise AssertionError(f"unknown test eContent mode: {econtent_mode}")
    encap = _sequence(_oid(econtent_type_oid) + _tlv(0xA0, octets))
    certificate_set = _tlv(0xA0, b"".join(certificate_der))
    crls = _tlv(0xA1, _sequence(_integer(1))) if include_crls else b""
    signer_infos = _set(*(signer_info for _ in range(signer_count)))
    signed_data = _sequence(
        b"".join(
            (
                _encoded(HISTORICAL_RESPONSE, _SIGNED_DATA.children[0]),
                _encoded(HISTORICAL_RESPONSE, _SIGNED_DATA.children[1]),
                encap,
                certificate_set,
                crls,
                signer_infos,
            )
        )
    )
    token = _sequence(_oid(content_type_oid) + _tlv(0xA0, signed_data))
    status_info = _sequence(_integer(status))
    return _sequence(status_info + token * token_count)


def _replace_tst_field(index: int, value: bytes) -> bytes:
    fields = list(_TST_FIELDS)
    fields[index] = value
    return _sequence(b"".join(fields))


def _globalsign_name(
    *,
    common_name_value: bytes,
    country_name_value: bytes = b"BE",
    organization_name_value: bytes = b"GlobalSign nv-sa",
    rdn_oids: tuple[str, str, str] = ("2.5.4.6", "2.5.4.10", "2.5.4.3"),
) -> bytes:
    values = (
        _tlv(0x13, country_name_value),
        _tlv(0x13, organization_name_value),
        common_name_value,
    )
    return _sequence(
        b"".join(
            _set(_sequence(_oid(oid) + value)) for oid, value in zip(rdn_oids, values, strict=True)
        )
    )


def _strict_request_context() -> tuple[object, object, object]:
    from tests.evaluation import test_fh1_external_anchor_rfc3161_plan_v01 as plan_fixture

    policy = plan_fixture._policy("response-semantic-test")
    plan = plan_fixture._plan(policy=policy)
    envelope = plan_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(plan)
    return policy, plan, envelope


def _assert_code(raw: bytes, code: str) -> None:
    with pytest.raises(response_v01.FH1ExternalAnchorRFC3161ResponseV01Error) as exc_info:
        response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(raw)
    assert exc_info.value.code == code


def test_historical_canary_has_exact_unvalidated_semantic_snapshot() -> None:
    snapshot = response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
        HISTORICAL_RESPONSE
    )
    bindings = snapshot.bindings

    assert type(bindings) is MappingProxyType
    assert bindings["response_sha256"] == (
        "41a7824ecad0e34cc3d0d34913e164250db0bcd0491f8bbac48ce85fccd2c1d4"
    )
    assert bindings["pki_status"] == 0
    assert bindings["tsa_policy_oid"] == plan_v01.GLOBALSIGN_TSA_POLICY_OID
    assert bindings["message_imprint_sha256"] == (
        "c94cf4dc8fc17227944a2715cbdb61ebf021dc8e173a7982c9090b568ebbbcdb"
    )
    assert bindings["nonce_magnitude_hex"] == "24a5ab4e2dc3ca3a"
    assert bindings["nonce_magnitude_octets"] == 8
    assert bindings["gen_time"] == "2026-09-01T20:59:55Z"
    assert bindings["accuracy_microseconds"] == 1_000_000
    assert bindings["embedded_certificate_count"] == 4
    assert bindings["embedded_crl_count"] == 0
    assert bindings["ess_cert_id_v2_sha256"] == plan_v01.GLOBALSIGN_SIGNER_CERTIFICATE_SHA256
    assert (
        bindings["cms_message_digest_sha384"] == hashlib.sha384(snapshot.tst_info_der).hexdigest()
    )
    assert snapshot.cms_signed_attributes_der_for_signature[0] == 0x31
    assert hashlib.sha256(snapshot.cms_signed_attributes_der_for_signature).hexdigest() == (
        "45ddd0849f1ad77f8f84ca94c41a449f9d5a5bcac5167e762e50b849b9174aba"
    )
    assert "validation_result" not in bindings
    assert "valid" not in {key.lower() for key in bindings}
    with pytest.raises(TypeError):
        bindings["pki_status"] = 1  # type: ignore[index]


def test_snapshot_reparse_seal_rejects_object_setattr_mapping_forgery() -> None:
    snapshot = response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
        HISTORICAL_RESPONSE
    )
    forged = dict(snapshot.bindings)
    forged["pki_status"] = False  # equal to integer zero, but not the exact sealed type
    object.__setattr__(snapshot, "_bindings", MappingProxyType(forged))

    with pytest.raises(response_v01.FH1ExternalAnchorRFC3161ResponseV01Error) as exc_info:
        _ = snapshot.bindings
    assert exc_info.value.code == "SNAPSHOT_SEAL"


def test_constructed_definite_and_indefinite_econtent_are_bounded_and_flattened() -> None:
    for mode in ("constructed-definite", "constructed-indefinite"):
        snapshot = response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
            _build_response(econtent_mode=mode)
        )
        assert snapshot.tst_info_der == _FIXTURE_TST_INFO


def test_outer_indefinite_response_is_admitted_but_eoc_is_strict() -> None:
    baseline = _build_response()
    root = response_v01._parse_single(baseline, allow_indefinite=True)
    indefinite = b"\x30\x80" + baseline[root.header_end : root.content_end] + b"\x00\x00"
    response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(indefinite)
    _assert_code(indefinite[:-2], "ASN1_MISSING_EOC")
    _assert_code(_sequence(b"\x00\x00"), "ASN1_UNEXPECTED_EOC")
    _assert_code(b"\x04\x80\x00\x00", "ASN1_INDEFINITE_PRIMITIVE")


def test_truncation_depth_and_node_budgets_fail_closed() -> None:
    _assert_code(HISTORICAL_RESPONSE[:-1], "ASN1_TRUNCATED")
    nested = b"\x05\x00"
    for _ in range(response_v01.MAX_RFC3161_RESPONSE_BER_DEPTH + 1):
        nested = _sequence(nested)
    _assert_code(nested, "ASN1_DEPTH_LIMIT")
    many_nodes = _sequence(b"\x05\x00" * response_v01.MAX_RFC3161_RESPONSE_BER_NODES)
    _assert_code(many_nodes, "ASN1_NODE_LIMIT")


def test_status_token_and_content_type_cardinality_are_exact() -> None:
    _assert_code(_sequence(b""), "PKI_STATUS_INFO_SHAPE")
    _assert_code(_sequence(_sequence(_integer(2))), "PKI_STATUS_NOT_GRANTED")
    _assert_code(_build_response(status=1), "PKI_STATUS_NOT_GRANTED")
    _assert_code(_build_response(token_count=0), "TIMESTAMP_TOKEN_MISSING")
    _assert_code(_build_response(token_count=2), "TIMESTAMP_TOKEN_CARDINALITY")
    _assert_code(_build_response(content_type_oid="1.2.3"), "CMS_CONTENT_TYPE_MISMATCH")
    _assert_code(_build_response(econtent_type_oid="1.2.3"), "CMS_ECONTENT_TYPE_MISMATCH")


@pytest.mark.parametrize(
    ("tst_info", "code"),
    (
        (_replace_tst_field(0, _integer(2)), "TSTINFO_VERSION"),
        (_replace_tst_field(1, _oid("1.2.3")), "TSTINFO_POLICY"),
        (
            _replace_tst_field(
                2,
                _sequence(
                    _sequence(_oid(plan_v01.SHA256_OID) + _tlv(0x05, b"")) + _tlv(0x04, b"x" * 31)
                ),
            ),
            "TSTINFO_MESSAGE_IMPRINT",
        ),
        (_replace_tst_field(4, _tlv(0x18, b"20260901205955.0Z")), "TSTINFO_GENTIME"),
        (_replace_tst_field(5, _sequence(_integer(2))), "TSTINFO_ACCURACY"),
        (_replace_tst_field(6, _tlv(0x02, b"\x00")), "TSTINFO_NONCE"),
        (
            _sequence(b"".join((*_TST_FIELDS[:7], _TST_FIELDS[6], _TST_FIELDS[7]))),
            "TSTINFO_NONCE",
        ),
        (_sequence(b"".join(_TST_FIELDS) + _tlv(0x05, b"")), "TSTINFO_UNKNOWN_FIELD"),
    ),
)
def test_tst_info_field_mutations_fail_with_specific_codes(tst_info: bytes, code: str) -> None:
    _assert_code(_build_response(tst_info=tst_info), code)


def test_tst_info_must_be_complete_strict_der_and_have_tsa_name() -> None:
    content = b"".join(_TST_FIELDS)
    indefinite_tst = b"\x30\x80" + content + b"\x00\x00"
    _assert_code(_build_response(tst_info=indefinite_tst), "TSTINFO_NOT_DER")
    without_tsa = _sequence(b"".join(_TST_FIELDS[:-1]))
    _assert_code(_build_response(tst_info=without_tsa), "TSTINFO_TSA_NAME")


@pytest.mark.parametrize(
    "malformed_name",
    (
        _sequence(_tlv(0x05, b"")),
        _sequence(_set()),
        _sequence(_set(_sequence(_tlv(0x05, b"") + _tlv(0x0C, b"x")))),
        _sequence(_set(_sequence(_oid("2.5.4.3")))),
        _globalsign_name(common_name_value=_tlv(0x13, b"invalid@name")),
        _globalsign_name(common_name_value=_tlv(0x0C, b"\xff")),
        _globalsign_name(
            common_name_value=_tlv(0x13, b"Example"),
            rdn_oids=("2.5.4.3", "2.5.4.10", "2.5.4.6"),
        ),
        _globalsign_name(
            common_name_value=_tlv(0x13, b"Example"),
            country_name_value=b"be",
        ),
        _globalsign_name(
            common_name_value=_tlv(0x13, b"Example"),
            country_name_value=b"BEL",
        ),
        _globalsign_name(
            common_name_value=_tlv(0x13, b"x" * 65),
        ),
    ),
)
def test_tst_info_tsa_name_requires_x501_rdn_structure(malformed_name: bytes) -> None:
    malformed_tsa = _tlv(0xA0, _tlv(0xA4, malformed_name))
    _assert_code(
        _build_response(tst_info=_replace_tst_field(7, malformed_tsa)),
        "TSTINFO_TSA_NAME",
    )


def test_ess_and_signer_issuer_names_require_x501_rdn_structure() -> None:
    malformed_name = _sequence(_tlv(0x05, b""))
    _assert_code(
        _build_response(ess_issuer_name_der=malformed_name),
        "CMS_ESS_CERT_ID_V2_SHAPE",
    )
    _assert_code(
        _build_response(signer_issuer_name_der=malformed_name),
        "CMS_SIGNER_IDENTIFIER_SHAPE",
    )


def test_signed_attributes_are_strict_der_and_count_bounded() -> None:
    _assert_code(_build_response(signed_attrs_mode="unsorted"), "CMS_SIGNED_ATTRIBUTES_DER")
    _assert_code(
        _build_response(signed_attrs_mode="indefinite"),
        "CMS_SIGNED_ATTRIBUTES_DER",
    )
    _assert_code(
        _build_response(signed_attrs_mode="over-limit"),
        "CMS_SIGNED_ATTRIBUTES_LIMIT",
    )


def test_certificate_profile_and_signer_info_are_fail_closed() -> None:
    fake = _sequence(_integer(1))
    _assert_code(
        _build_response(certificate_der=(*_FIXTURE_CERTIFICATES[:3], fake)),
        "CMS_CERTIFICATE_UNREGISTERED",
    )
    _assert_code(
        _build_response(certificate_der=(_FIXTURE_CERTIFICATES[0],) * 2),
        "CMS_CERTIFICATE_DUPLICATE",
    )
    non_signer = tuple(
        item
        for item in _FIXTURE_CERTIFICATES
        if hashlib.sha256(item).hexdigest() != plan_v01.GLOBALSIGN_SIGNER_CERTIFICATE_SHA256
    )
    _assert_code(_build_response(certificate_der=non_signer), "CMS_SIGNER_CERTIFICATE_MISSING")
    _assert_code(_build_response(signer_count=0), "CMS_SIGNER_INFO_COUNT")
    _assert_code(_build_response(signer_count=2), "CMS_SIGNER_INFO_COUNT")
    _assert_code(_build_response(include_crls=True), "CMS_EMBEDDED_CRLS_UNSUPPORTED")


def test_historical_request_is_inadmissible_and_strict_request_mismatch_prioritizes_imprint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy, plan, envelope = _strict_request_context()
    with pytest.raises(request_v01.FH1ExternalAnchorRFC3161RequestV01Error):
        request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
            HISTORICAL_REQUEST,
            plan=plan,
            envelope=envelope,
            policy=policy,
        )

    nonce = bytes(range(1, plan_v01.MINIMUM_NONCE_OCTETS + 1))
    monkeypatch.setattr(request_v01.secrets, "token_bytes", lambda count: nonce)
    request = request_v01.generate_fh1_rfc3161_timestamp_request_v01(
        plan=plan,
        envelope=envelope,
        policy=policy,
    )
    response = response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
        HISTORICAL_RESPONSE
    )
    comparison = response_v01.compare_fh1_rfc3161_unvalidated_response_to_request_v01(
        response=response,
        request=request,
    )
    assert comparison.failure_code == response_v01.MESSAGE_IMPRINT_MISMATCH
    assert comparison.bindings == {
        "message_imprint_matches": False,
        "nonce_matches": False,
        "failure_code": response_v01.MESSAGE_IMPRINT_MISMATCH,
        "cryptographic_validation_performed": False,
    }
    forged = dict(comparison.bindings)
    forged["failure_code"] = response_v01.NO_REQUEST_SEMANTIC_MISMATCH_DETECTED
    object.__setattr__(comparison, "_bindings", MappingProxyType(forged))
    with pytest.raises(response_v01.FH1ExternalAnchorRFC3161ResponseV01Error) as exc_info:
        _ = comparison.failure_code
    assert exc_info.value.code == "COMPARISON_SEAL"


def test_strict_request_comparison_covers_nonce_only_and_no_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy, plan, envelope = _strict_request_context()
    nonce = bytes(range(1, plan_v01.MINIMUM_NONCE_OCTETS + 1))
    monkeypatch.setattr(request_v01.secrets, "token_bytes", lambda count: nonce)
    request = request_v01.generate_fh1_rfc3161_timestamp_request_v01(
        plan=plan,
        envelope=envelope,
        policy=policy,
    )
    request_bindings = request.bindings

    def snapshot_with_nonce(
        response_nonce: bytes,
    ) -> response_v01.FH1RFC3161UnvalidatedResponseSemanticSnapshotV01:
        fields = list(_TST_FIELDS)
        fields[2] = _sequence(
            _sequence(_oid(plan_v01.SHA256_OID) + _tlv(0x05, b""))
            + _tlv(0x04, bytes.fromhex(str(request_bindings["message_imprint_sha256"])))
        )
        fields[6] = _integer(int.from_bytes(response_nonce, "big"))
        tst_info = _sequence(b"".join(fields))
        return response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
            _build_response(tst_info=tst_info)
        )

    nonce_mismatch = response_v01.compare_fh1_rfc3161_unvalidated_response_to_request_v01(
        response=snapshot_with_nonce(bytes(range(17, 33))),
        request=request,
    )
    assert nonce_mismatch.bindings == {
        "message_imprint_matches": True,
        "nonce_matches": False,
        "failure_code": response_v01.NONCE_MISMATCH,
        "cryptographic_validation_performed": False,
    }

    no_mismatch = response_v01.compare_fh1_rfc3161_unvalidated_response_to_request_v01(
        response=snapshot_with_nonce(nonce),
        request=request,
    )
    assert no_mismatch.bindings == {
        "message_imprint_matches": True,
        "nonce_matches": True,
        "failure_code": response_v01.NO_REQUEST_SEMANTIC_MISMATCH_DETECTED,
        "cryptographic_validation_performed": False,
    }


def test_factories_and_input_types_do_not_misrepresent_validity() -> None:
    with pytest.raises(TypeError, match="factory-issued"):
        response_v01.FH1RFC3161UnvalidatedResponseSemanticSnapshotV01()
    with pytest.raises(TypeError):
        response_v01.parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
            bytearray(HISTORICAL_RESPONSE)
        )
    _assert_code(b"", "RESPONSE_SIZE")
    _assert_code(
        b"x" * (plan_v01.MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES + 1),
        "RESPONSE_SIZE",
    )
    assert not hasattr(response_v01, "validate_fh1_rfc3161_response_v01")
