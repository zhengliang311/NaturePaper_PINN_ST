"""Offline replay of the permanently non-project R45 transport observation.

Passing these tests does not prove response authenticity, establish time, or
authorize project, validation, publication, or scientific use.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from cascade_pinn.evaluation.fh1_external_anchor_rfc3161_response_v01 import (
    parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01,
)

FIXTURE = (
    Path(__file__).parents[1]
    / "fixtures"
    / "fh1_rfc3161_globalsign_r45_nonproject_observation_v01"
)
SOURCE = "r45_nonproject_acquirer_2fc56831.py"
DOMAIN = b"CASCADE-PINN/RFC3161/NONPROJECT-R45-ACQUISITION/v0.1\x00"
POLICY = "1.3.6.1.4.1.4146.2.3.2.2"
SHA256 = "2.16.840.1.101.3.4.2.1"


def _hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=True,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        + b"\n"
    )


def _tlv(tag: int, content: bytes) -> bytes:
    if len(content) < 128:
        length = bytes((len(content),))
    else:
        raw = len(content).to_bytes((len(content).bit_length() + 7) // 8, "big")
        length = bytes((0x80 | len(raw),)) + raw
    return bytes((tag,)) + length + content


def _oid(text: str) -> bytes:
    arcs = [int(x) for x in text.split(".")]
    out = bytearray()
    for value in (40 * arcs[0] + arcs[1], *arcs[2:]):
        groups = [value & 0x7f]
        value >>= 7
        while value:
            groups.append(0x80 | (value & 0x7f))
            value >>= 7
        out.extend(reversed(groups))
    return _tlv(0x06, bytes(out))


def _request(imprint: bytes, nonce: bytes) -> bytes:
    integer = (b"\x00" if nonce[0] & 0x80 else b"") + nonce
    algorithm = _tlv(0x30, _oid(SHA256) + _tlv(0x05, b""))
    message_imprint = _tlv(0x30, algorithm + _tlv(0x04, imprint))
    return _tlv(
        0x30,
        _tlv(0x02, b"\x01")
        + message_imprint
        + _oid(POLICY)
        + _tlv(0x02, integer)
        + _tlv(0x01, b"\xff"),
    )


def _manifest() -> tuple[bytes, dict[str, object]]:
    raw = (FIXTURE / "acquisition_manifest.json").read_bytes()
    return raw, json.loads(raw)


def test_manifest_is_exact_canonical_json_and_retains_executed_schema() -> None:
    raw, manifest = _manifest()
    assert raw == _canonical(manifest)
    assert manifest["schema_version"] == "RFC3161-NONPROJECT-R45-ACQUISITION-v0.1"
    assert manifest["outcome"] == "NONPROJECT_TRANSPORT_RESPONSE_OBSERVED_UNVALIDATED"
    assert "manifest_sha256" not in manifest  # never retrofit later fields


def test_executed_source_has_exact_size_and_hash_binding() -> None:
    _, manifest = _manifest()
    source = (FIXTURE / SOURCE).read_bytes()
    assert manifest["implementation_file"] == SOURCE
    assert manifest["implementation_file_octets"] == len(source) == 20459
    assert manifest["implementation_file_sha256"] == _hash(source)
    assert _hash(source) == "2fc5683124d66cf4efa4fa50ea12a1fbe61ac398b6f5489c9d776f92f7a1ca48"


def test_challenge_preimage_and_request_rebuild_exactly_offline() -> None:
    _, manifest = _manifest()
    challenge = (FIXTURE / "challenge.bin").read_bytes()
    preimage = (FIXTURE / "message_imprint_preimage.bin").read_bytes()
    request = (FIXTURE / "timestamp_request.tsq").read_bytes()
    nonce = bytes.fromhex(str(manifest["nonce_magnitude_hex"]))
    assert len(challenge) == manifest["challenge_octets"] == 32
    assert preimage == DOMAIN + challenge
    assert len(nonce) == manifest["nonce_magnitude_octets"] == 16 and nonce[0] != 0
    assert request == _request(hashlib.sha256(preimage).digest(), nonce)


def test_request_profile_and_all_request_file_bindings_are_exact() -> None:
    _, manifest = _manifest()
    challenge = (FIXTURE / "challenge.bin").read_bytes()
    preimage = (FIXTURE / "message_imprint_preimage.bin").read_bytes()
    request = (FIXTURE / "timestamp_request.tsq").read_bytes()
    assert manifest["policy_oid"] == POLICY
    assert manifest["message_imprint_algorithm_oid"] == SHA256
    assert manifest["cert_req"] is True
    assert (len(challenge), _hash(challenge)) == (
        manifest["challenge_octets"],
        manifest["challenge_sha256"],
    )
    assert (len(preimage), _hash(preimage)) == (
        manifest["preimage_octets"],
        manifest["preimage_sha256"],
    )
    assert (len(request), _hash(request)) == (
        manifest["request_octets"],
        manifest["request_sha256"],
    )


def test_response_headers_are_canonical_and_exactly_bound() -> None:
    _, manifest = _manifest()
    raw = (FIXTURE / "response_headers.json").read_bytes()
    headers = json.loads(raw)
    assert raw == _canonical(headers)
    assert (len(raw), _hash(raw)) == (
        manifest["response_headers_octets"],
        manifest["response_headers_sha256"],
    )
    assert headers["http_status"] == manifest["http_status"] == 200
    assert headers["http_version"] == manifest["http_version"] == "HTTP/1.1"
    assert headers["ordered_fields"] == [
        ["Server", "nginx"],
        ["Date", "Tue, 08 Sep 2026 01:01:11 GMT"],
        ["Content-Type", "application/timestamp-reply"],
        ["Content-Length", "7668"],
        ["Connection", "close"],
        ["X-FRAME-OPTIONS", "DENY"],
    ]


def test_response_bytes_are_exactly_bound_but_remain_unvalidated() -> None:
    _, manifest = _manifest()
    response = (FIXTURE / "timestamp_response.tsr").read_bytes()
    assert (len(response), _hash(response)) == (
        manifest["response_octets"],
        manifest["response_sha256"],
    )
    assert manifest["response_structure_validated"] is False
    assert manifest["response_bytes_are_validation_evidence"] is False
    assert manifest["http_transport_is_authenticity_evidence"] is False


def test_every_project_scientific_validation_and_time_authority_is_false() -> None:
    _, manifest = _manifest()
    false_fields = {
        "cache_reuse_allowed",
        "certificate_path_validated",
        "cms_signature_validated",
        "cross_machine_result_pooling_allowed",
        "external_time_established",
        "filesystem_identity_proven",
        "fresh_random_generation_established",
        "http_transport_is_authenticity_evidence",
        "local_clock_is_authoritative",
        "nonproject_origin_established",
        "project_artifact_eligible",
        "publication_claim_authorized",
        "response_bytes_are_validation_evidence",
        "response_structure_validated",
        "revocation_validated",
        "same_privilege_process_mutation_excluded",
        "scientific_evidence_authorized",
        "validation_report_authorized",
    }
    assert all(type(manifest[name]) is bool and manifest[name] is False for name in false_fields)


def test_fixture_member_set_is_closed_and_contains_no_validator_report() -> None:
    assert {p.name for p in FIXTURE.iterdir()} == {
        "README.md",
        "acquisition_manifest.json",
        "challenge.bin",
        "message_imprint_preimage.bin",
        "r45_nonproject_acquirer_2fc56831.py",
        "response_headers.json",
        "timestamp_request.tsq",
        "timestamp_response.tsr",
    }


def test_offline_semantic_parser_observes_expected_shape_without_validation() -> None:
    _, manifest = _manifest()
    response = (FIXTURE / "timestamp_response.tsr").read_bytes()
    snapshot = parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(response)
    observed = dict(snapshot.bindings)
    assert observed == {
        "response_sha256": manifest["response_sha256"],
        "pki_status": 0,
        "cms_content_type_oid": "1.2.840.113549.1.7.2",
        "signed_data_version": 3,
        "cms_digest_algorithm_oid": "2.16.840.1.101.3.4.2.2",
        "embedded_certificate_count": 4,
        "embedded_certificate_sha256": (
            "2cabeafe37d06ca22aba7391c0033d25982952c453647349763a3ab5ad6ccf69",
            "52373a21b95b5e6de12a2bcf0ffb7d6a633b4caad725f64f6236fbe989dbc29e",
            "6afbc07c724c6f75c7743392f32bf5780bd5dd39268544d4882e7aec1add0282",
            "832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551",
        ),
        "embedded_crl_count": 0,
        "signer_info_count": 1,
        "signed_attribute_oids": (
            "1.2.840.113549.1.9.3",
            "1.2.840.113549.1.9.52",
            "1.2.840.113549.1.9.4",
            "1.2.840.113549.1.9.16.2.47",
        ),
        "cms_message_digest_sha384": (
            "44685b1e943cff01adaf66ebeb6b1e160eb0bf1f287981f2514e64b03fabdec13"
            "f373fbbffd19d015981281200d0e31f"
        ),
        "ess_cert_id_v2_sha256": (
            "832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551"
        ),
        "ess_issuer_name_der_sha256": (
            "d21c0c76422cb780302d0719ade25e2a82f0da4827dcc00332e18bf83485bff6"
        ),
        "ess_issuer_serial_hex": "84723fc195cc16f1db2ba2f660df2be4",
        "signer_identifier_issuer_name_der_sha256": (
            "d21c0c76422cb780302d0719ade25e2a82f0da4827dcc00332e18bf83485bff6"
        ),
        "signer_identifier_serial_hex": "84723fc195cc16f1db2ba2f660df2be4",
        "cms_signature_octets": 384,
        "tst_info_version": 1,
        "tsa_policy_oid": POLICY,
        "message_imprint_algorithm_oid": SHA256,
        "message_imprint_sha256": manifest["preimage_sha256"],
        "serial_number_hex": "1f83ff667490e1195976a9d4770e9104134253ac",
        "gen_time": "2026-09-08T01:01:11Z",
        "accuracy_microseconds": 1_000_000,
        "ordering": False,
        "nonce_magnitude_hex": manifest["nonce_magnitude_hex"],
        "nonce_magnitude_octets": 16,
        "tsa_name_present": True,
        "tsa_directory_name_der_sha256": (
            "b3b0627445668d2198d7734f16378cbf0e278e86bdd238d7024336f02dd2fe30"
        ),
        "extensions_present": False,
    }
    assert manifest["response_structure_validated"] is False
    assert manifest["cms_signature_validated"] is False
