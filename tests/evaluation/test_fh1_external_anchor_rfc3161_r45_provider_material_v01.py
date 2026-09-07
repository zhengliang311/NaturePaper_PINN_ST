from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest
from cryptography import x509

from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_provider_material_v01 as material,
)

Error = material.FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error
FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "fh1_rfc3161_globalsign_r45_dedicated_provider_v01"
)
CANARY = Path(__file__).resolve().parents[1] / "fixtures" / "fh1_rfc3161_globalsign_canary_v01"

_DENIAL_FIELDS = (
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

_INPUT_FILES = {
    "retrieval_record_json_bytes": "retrieval_record.json",
    "timestamping_root_r45_self_signed_der": "timestamping_root_r45_self_signed.der",
    "offline_r45_timestamping_ca_2025_der": "offline_r45_timestamping_ca_2025.der",
    "dynamic_signer_issuer_crl_der": "dynamic_signer_issuer.crl",
    "offline_ca_issuer_crl_der": "offline_ca_issuer.crl",
    "timestamping_root_r45_by_r6_der": "timestamping_root_r45_by_r6.der",
    "globalsign_root_r6_der": "globalsign_root_r6.der",
}

_RETRIEVAL_POSITION = {
    "timestamping_root_r45_self_signed_der": 0,
    "offline_r45_timestamping_ca_2025_der": 1,
    "dynamic_signer_issuer_crl_der": 2,
    "offline_ca_issuer_crl_der": 3,
}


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


def _inputs() -> dict[str, bytes]:
    return {key: (FIXTURE / name).read_bytes() for key, name in _INPUT_FILES.items()}


def _derive(inputs: dict[str, bytes] | None = None):
    return material.derive_fh1_rfc3161_r45_provider_material_observation_v01(
        **(_inputs() if inputs is None else inputs)
    )


def _reself_hash(payload: dict[str, Any]) -> bytes:
    body = copy.deepcopy(payload)
    body.pop("provider_material_body_sha256", None)
    result = dict(body)
    result["provider_material_body_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def _bind_retrieved_file(
    inputs: dict[str, bytes],
    *,
    input_key: str,
    raw: bytes,
) -> dict[str, bytes]:
    result = dict(inputs)
    result[input_key] = raw
    payload = json.loads(result["retrieval_record_json_bytes"])
    record = payload["artifacts"][_RETRIEVAL_POSITION[input_key]]
    record["octets"] = len(raw)
    record["sha256"] = hashlib.sha256(raw).hexdigest()
    result["retrieval_record_json_bytes"] = _canonical(payload)
    return result


def _with_retrieval_payload(payload: dict[str, Any]) -> dict[str, bytes]:
    result = _inputs()
    result["retrieval_record_json_bytes"] = _canonical(payload)
    return result


def test_fixture_complete_file_hashes_and_canary_lineage() -> None:
    expected = {
        "timestamping_root_r45_self_signed.der": material.R45_DEDICATED_ROOT_DER_SHA256,
        "offline_r45_timestamping_ca_2025.der": material.R45_OFFLINE_CA_DER_SHA256,
        "dynamic_signer_issuer.crl": (
            "c858579bb6fcab679b5689f813bdcc3a484cf099b17eec2c004f91c2f91b41d4"
        ),
        "offline_ca_issuer.crl": (
            "acb50e48be77b7a2f6491622b0630236ede51dce85f3a71a47c65919391b1a69"
        ),
        "timestamping_root_r45_by_r6.der": (material.R45_BY_R6_CROSS_CERTIFICATE_DER_SHA256),
        "globalsign_root_r6.der": material.GLOBALSIGN_R6_ROOT_DER_SHA256,
    }
    for name, digest in expected.items():
        assert hashlib.sha256((FIXTURE / name).read_bytes()).hexdigest() == digest

    assert (FIXTURE / "offline_r45_timestamping_ca_2025.der").read_bytes() == (
        CANARY / "signer_issuer.der"
    ).read_bytes()
    assert (FIXTURE / "dynamic_signer_issuer.crl").read_bytes() == (
        CANARY / "signer_issuer.crl"
    ).read_bytes()
    assert (FIXTURE / "offline_ca_issuer.crl").read_bytes() == (
        CANARY / "intermediate_issuer.crl"
    ).read_bytes()


def test_provider_listed_sha1_fingerprints_are_secondary_diagnostics() -> None:
    assert (
        hashlib.sha1(  # noqa: S324 - comparison with provider-published identity
            (FIXTURE / "timestamping_root_r45_self_signed.der").read_bytes()
        ).hexdigest()
        == "139b1c712fd17c3ca5da6e5701afba0158f9d45d"
    )
    assert (
        hashlib.sha1(  # noqa: S324 - comparison with provider-published identity
            (FIXTURE / "offline_r45_timestamping_ca_2025.der").read_bytes()
        ).hexdigest()
        == "3af6cf0a9ac921545092785abce9e715fb53a248"
    )


def test_golden_manifest_exact_roles_records_and_self_hash() -> None:
    observation = _derive()
    raw = observation.canonical_json_bytes()
    payload = json.loads(raw)
    body = dict(payload)
    body_hash = body.pop("provider_material_body_sha256")

    assert observation.canonical_file_sha256 == hashlib.sha256(raw).hexdigest()
    assert observation.canonical_file_sha256 == (
        "9347a962a78c7dba78448cdc2940b5b41f08eddf28894993b7767fce8de4347f"
    )
    assert body_hash == hashlib.sha256(_canonical(body)).hexdigest()
    assert payload["schema_version"] == (
        material.R45_PROVIDER_MATERIAL_OBSERVATION_V01_SCHEMA_VERSION
    )
    assert payload["observation_id"] == material.R45_PROVIDER_MATERIAL_OBSERVATION_ID
    assert payload["primary_certificate_path_roles"] == list(material.R45_PRIMARY_CERTIFICATE_ROLES)
    assert payload["primary_crl_roles"] == list(material.R45_PRIMARY_CRL_ROLES)
    assert payload["inert_auxiliary_certificate_roles"] == list(
        material.R45_AUXILIARY_CERTIFICATE_ROLES
    )
    assert [item["der_sha256"] for item in payload["certificate_artifacts"]] == [
        material.R45_OFFLINE_CA_DER_SHA256,
        material.R45_DEDICATED_ROOT_DER_SHA256,
        material.R45_BY_R6_CROSS_CERTIFICATE_DER_SHA256,
        material.GLOBALSIGN_R6_ROOT_DER_SHA256,
    ]
    assert [item["crl_number"] for item in payload["crl_artifacts"]] == [3, 28]
    assert [item["revoked_entry_count"] for item in payload["crl_artifacts"]] == [
        0,
        2,
    ]
    assert payload["crl_artifacts"][0]["target_serial_absent"] is None
    assert payload["crl_artifacts"][1]["target_serial_absent"] is True
    assert payload["dedicated_root_and_cross_subject_equal"] is True
    assert payload["dedicated_root_and_cross_ski_equal"] is True
    assert payload["dedicated_root_and_cross_spki_equal"] is True
    assert payload["dedicated_root_and_cross_complete_der_different"] is True


def test_exact_retained_manifest_replay_round_trips_all_source_bytes() -> None:
    inputs = _inputs()
    original = _derive(inputs)
    replay = material.load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01(
        original.canonical_json_bytes(),
        **inputs,
    )

    assert replay.canonical_json_bytes() == original.canonical_json_bytes()
    assert dict(replay.artifact_file_bytes) == inputs


def test_all_authority_and_transaction_states_remain_exact_false() -> None:
    observation = _derive()
    payload = json.loads(observation.canonical_json_bytes())
    for field in _DENIAL_FIELDS:
        assert payload[field] is False
        assert getattr(observation, field) is False

    for field in (
        "system_trust_store_allowed",
        "aia_path_building_allowed",
        "alternate_path_building_allowed",
        "cross_path_fallback_allowed",
        "auxiliary_pair_path_building_allowed",
        "dynamic_signer_certificate_present",
        "dynamic_signer_status_evaluated",
        "crl_currentness_evaluated",
    ):
        assert payload[field] is False


def test_public_artifact_is_factory_only_exact_type_and_immutable() -> None:
    artifact_type = material.FH1RFC3161R45ProviderMaterialObservationV01
    with pytest.raises(TypeError, match="factory-issued only"):
        artifact_type()

    class Derived(artifact_type):
        pass

    with pytest.raises(TypeError, match="factory-issued only"):
        Derived()
    forged = object.__new__(artifact_type)
    with pytest.raises(Error, match="PROVENANCE"):
        forged.canonical_json_bytes()

    observation = _derive()
    with pytest.raises(AttributeError, match="immutable"):
        observation.extra = True


def test_public_views_are_recursively_immutable_and_detached() -> None:
    observation = _derive()
    bindings = observation.bindings
    assert type(bindings) is MappingProxyType
    assert type(bindings["certificate_artifacts"]) is tuple
    assert type(bindings["certificate_artifacts"][0]) is MappingProxyType
    with pytest.raises(TypeError):
        bindings["certificate_artifacts"][0]["role"] = "CHANGED"
    with pytest.raises(TypeError):
        bindings["primary_crl_roles"][0] = "CHANGED"
    with pytest.raises(TypeError):
        observation.artifact_file_bytes["retrieval_record_json_bytes"] = b"changed"
    assert _derive().canonical_json_bytes() == observation.canonical_json_bytes()


@pytest.mark.parametrize("input_key", list(_INPUT_FILES))
def test_every_public_input_requires_exact_bytes(input_key: str) -> None:
    inputs: dict[str, object] = _inputs()
    inputs[input_key] = bytearray(inputs[input_key])
    with pytest.raises(TypeError, match="exact type bytes"):
        material.derive_fh1_rfc3161_r45_provider_material_observation_v01(**inputs)


@pytest.mark.parametrize("input_key", list(_INPUT_FILES))
def test_empty_inputs_fail_closed(input_key: str) -> None:
    inputs = _inputs()
    inputs[input_key] = b""
    with pytest.raises(Error, match="RESOURCE_LIMIT"):
        _derive(inputs)


@pytest.mark.parametrize(
    ("input_key", "maximum"),
    [
        ("retrieval_record_json_bytes", material.MAX_R45_RETRIEVAL_RECORD_BYTES),
        (
            "timestamping_root_r45_self_signed_der",
            material.MAX_R45_CERTIFICATE_DER_BYTES,
        ),
        ("dynamic_signer_issuer_crl_der", material.MAX_R45_CRL_DER_BYTES),
    ],
)
def test_per_file_resource_limits_are_enforced(input_key: str, maximum: int) -> None:
    inputs = _inputs()
    inputs[input_key] = b"x" * (maximum + 1)
    with pytest.raises(Error, match="RESOURCE_LIMIT"):
        _derive(inputs)


def test_aggregate_resource_limit_is_enforced_without_exceeding_per_file_caps() -> None:
    inputs = _inputs()
    inputs["timestamping_root_r45_self_signed_der"] = b"c" * 60_000
    inputs["offline_r45_timestamping_ca_2025_der"] = b"c" * 60_000
    inputs["timestamping_root_r45_by_r6_der"] = b"c" * 60_000
    inputs["globalsign_root_r6_der"] = b"c" * 60_000
    inputs["dynamic_signer_issuer_crl_der"] = b"r" * 450_000
    inputs["offline_ca_issuer_crl_der"] = b"r" * 450_000
    assert all(
        len(inputs[key]) <= material.MAX_R45_CERTIFICATE_DER_BYTES
        for key in (
            "timestamping_root_r45_self_signed_der",
            "offline_r45_timestamping_ca_2025_der",
            "timestamping_root_r45_by_r6_der",
            "globalsign_root_r6_der",
        )
    )
    assert all(
        len(inputs[key]) <= material.MAX_R45_CRL_DER_BYTES
        for key in ("dynamic_signer_issuer_crl_der", "offline_ca_issuer_crl_der")
    )
    with pytest.raises(Error, match="aggregate"):
        _derive(inputs)


@pytest.mark.parametrize(
    "changed",
    [
        lambda raw: raw[:-1],
        lambda raw: raw + b"\n",
        lambda raw: raw.replace(b"\n", b"\r\n"),
        lambda raw: json.dumps(json.loads(raw), indent=2).encode() + b"\n",
    ],
)
def test_retrieval_record_must_be_single_line_canonical_json(changed) -> None:
    inputs = _inputs()
    inputs["retrieval_record_json_bytes"] = changed(inputs["retrieval_record_json_bytes"])
    with pytest.raises(Error, match="CANONICAL_JSON"):
        _derive(inputs)


def test_retrieval_record_duplicate_keys_are_rejected() -> None:
    inputs = _inputs()
    raw = inputs["retrieval_record_json_bytes"]
    inputs["retrieval_record_json_bytes"] = raw.replace(
        b'{"artifacts":',
        b'{"artifacts":[],"artifacts":',
        1,
    )
    with pytest.raises(Error, match="duplicate"):
        _derive(inputs)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", "changed"),
        ("collector_clock_authoritative", True),
        ("network_activity", False),
        ("project_anchor", True),
        ("provider_identity_authorized", True),
        ("recorded_at_utc", "2026-09-07T21:08:33Z"),
    ],
)
def test_retrieval_record_schema_authority_and_time_drift_fail(
    field: str,
    value: object,
) -> None:
    payload = json.loads(_inputs()["retrieval_record_json_bytes"])
    payload[field] = value
    with pytest.raises(Error, match="RETRIEVAL_RECORD|TIME"):
        _derive(_with_retrieval_payload(payload))


def test_retrieval_record_key_set_and_order_are_exact() -> None:
    payload = json.loads(_inputs()["retrieval_record_json_bytes"])
    payload["unexpected"] = False
    with pytest.raises(Error, match="key set"):
        _derive(_with_retrieval_payload(payload))

    payload = json.loads(_inputs()["retrieval_record_json_bytes"])
    payload["artifacts"][0], payload["artifacts"][1] = (
        payload["artifacts"][1],
        payload["artifacts"][0],
    )
    with pytest.raises(Error, match="binding"):
        _derive(_with_retrieval_payload(payload))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("role", "CHANGED"),
        ("source_uri", "https://example.invalid/artifact"),
        ("content_type", "application/octet-stream"),
        ("http_status", 201),
        ("http_status", True),
        ("redirect_count", 1),
        ("redirect_count", False),
        ("octets", 0),
        ("octets", True),
        ("sha256", "0" * 64),
        ("sha256", "A" * 64),
    ],
)
def test_retrieval_artifact_binding_drift_fails(field: str, value: object) -> None:
    payload = json.loads(_inputs()["retrieval_record_json_bytes"])
    payload["artifacts"][0][field] = value
    with pytest.raises(Error, match="RETRIEVAL_RECORD|DIGEST"):
        _derive(_with_retrieval_payload(payload))


@pytest.mark.parametrize(
    "input_key",
    [
        "timestamping_root_r45_self_signed_der",
        "offline_r45_timestamping_ca_2025_der",
        "timestamping_root_r45_by_r6_der",
        "globalsign_root_r6_der",
    ],
)
def test_certificate_tamper_or_truncation_fails_closed(input_key: str) -> None:
    inputs = _inputs()
    for changed in (inputs[input_key][:-1], inputs[input_key][:-17]):
        candidate = dict(inputs)
        if input_key in _RETRIEVAL_POSITION:
            candidate = _bind_retrieved_file(candidate, input_key=input_key, raw=changed)
        else:
            candidate[input_key] = changed
        with pytest.raises(Error):
            _derive(candidate)


def test_primary_and_auxiliary_certificate_role_swaps_fail_closed() -> None:
    inputs = _inputs()
    root = inputs["timestamping_root_r45_self_signed_der"]
    ca = inputs["offline_r45_timestamping_ca_2025_der"]
    swapped = _bind_retrieved_file(
        inputs,
        input_key="timestamping_root_r45_self_signed_der",
        raw=ca,
    )
    swapped = _bind_retrieved_file(
        swapped,
        input_key="offline_r45_timestamping_ca_2025_der",
        raw=root,
    )
    with pytest.raises(Error):
        _derive(swapped)

    swapped = _inputs()
    swapped["timestamping_root_r45_by_r6_der"], swapped["globalsign_root_r6_der"] = (
        swapped["globalsign_root_r6_der"],
        swapped["timestamping_root_r45_by_r6_der"],
    )
    with pytest.raises(Error):
        _derive(swapped)


@pytest.mark.parametrize(
    "input_key",
    ["dynamic_signer_issuer_crl_der", "offline_ca_issuer_crl_der"],
)
def test_crl_tamper_and_truncation_fail_closed(input_key: str) -> None:
    inputs = _inputs()
    for changed in (inputs[input_key][:-1], inputs[input_key][:-19]):
        candidate = _bind_retrieved_file(inputs, input_key=input_key, raw=changed)
        with pytest.raises(Error):
            _derive(candidate)


def test_crl_role_swap_fails_even_with_updated_retrieval_hashes() -> None:
    inputs = _inputs()
    signer = inputs["dynamic_signer_issuer_crl_der"]
    offline = inputs["offline_ca_issuer_crl_der"]
    swapped = _bind_retrieved_file(
        inputs,
        input_key="dynamic_signer_issuer_crl_der",
        raw=offline,
    )
    swapped = _bind_retrieved_file(
        swapped,
        input_key="offline_ca_issuer_crl_der",
        raw=signer,
    )
    with pytest.raises(Error, match="CRL_ROLE|CRYPTOGRAPHY_MATERIAL"):
        _derive(swapped)


def test_certificate_and_crl_structural_shapes_match_narrow_fixture() -> None:
    root = x509.load_der_x509_certificate(
        (FIXTURE / "timestamping_root_r45_self_signed.der").read_bytes()
    )
    ca = x509.load_der_x509_certificate(
        (FIXTURE / "offline_r45_timestamping_ca_2025.der").read_bytes()
    )
    cross = x509.load_der_x509_certificate(
        (FIXTURE / "timestamping_root_r45_by_r6.der").read_bytes()
    )
    signer_crl = x509.load_der_x509_crl((FIXTURE / "dynamic_signer_issuer.crl").read_bytes())
    ca_crl = x509.load_der_x509_crl((FIXTURE / "offline_ca_issuer.crl").read_bytes())

    ca_constraints = ca.extensions.get_extension_for_class(x509.BasicConstraints)
    ca_eku = ca.extensions.get_extension_for_class(x509.ExtendedKeyUsage)
    assert ca_constraints.critical is True
    assert ca_constraints.value.ca is True
    assert ca_constraints.value.path_length == 0
    assert [oid.dotted_string for oid in ca_eku.value] == ["1.3.6.1.5.5.7.3.8"]
    assert root.subject.public_bytes() == cross.subject.public_bytes()
    assert root.public_key().public_numbers() == cross.public_key().public_numbers()
    for crl in (signer_crl, ca_crl):
        assert {extension.oid for extension in crl.extensions} == {
            x509.ExtensionOID.AUTHORITY_KEY_IDENTIFIER,
            x509.ExtensionOID.CRL_NUMBER,
        }
        with pytest.raises(x509.ExtensionNotFound):
            crl.extensions.get_extension_for_class(x509.DeltaCRLIndicator)
        with pytest.raises(x509.ExtensionNotFound):
            crl.extensions.get_extension_for_class(x509.IssuingDistributionPoint)
        assert crl.next_update_utc is not None
        assert crl.last_update_utc < crl.next_update_utc


@pytest.mark.parametrize("field", _DENIAL_FIELDS)
def test_reself_hashed_authority_change_is_rejected(field: str) -> None:
    inputs = _inputs()
    payload = json.loads(_derive(inputs).canonical_json_bytes())
    payload[field] = True
    with pytest.raises(Error, match="AUTHORITY"):
        material.load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01(
            _reself_hash(payload),
            **inputs,
        )


def test_manifest_self_hash_and_exact_replay_both_block_mutation() -> None:
    inputs = _inputs()
    raw = _derive(inputs).canonical_json_bytes()
    payload = json.loads(raw)
    payload["strict_der_roundtrip_matched"] = False
    with pytest.raises(Error, match="self-hash"):
        material.load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01(
            _canonical(payload),
            **inputs,
        )

    payload = json.loads(raw)
    payload["certificate_artifacts"][0]["serial_hex"] = "00"
    with pytest.raises(Error, match="REPLAY"):
        material.load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01(
            _reself_hash(payload),
            **inputs,
        )


def test_retained_manifest_requires_exact_bytes_and_source_match() -> None:
    inputs = _inputs()
    raw = _derive(inputs).canonical_json_bytes()
    with pytest.raises(TypeError, match="exact type bytes"):
        material.load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01(
            bytearray(raw),
            **inputs,
        )

    changed = dict(inputs)
    changed["timestamping_root_r45_by_r6_der"] = changed["timestamping_root_r45_by_r6_der"][:-1]
    with pytest.raises(Error):
        material.load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01(
            raw,
            **changed,
        )


def test_stored_manifest_and_parts_are_revalidated_on_every_access() -> None:
    observation = _derive()
    raw = object.__getattribute__(observation, "_manifest_raw")
    object.__setattr__(observation, "_manifest_raw", bytearray(raw))
    with pytest.raises(Error, match="SNAPSHOT"):
        _ = observation.canonical_file_sha256

    observation = _derive()
    parts = object.__getattribute__(observation, "_parts")
    object.__setattr__(observation, "_parts", parts[:-1])
    with pytest.raises(Error, match="SNAPSHOT"):
        _ = observation.artifact_file_bytes


def test_json_decoder_long_integer_error_is_normalized() -> None:
    malformed = b'{"value":' + (b"9" * 5000) + b"}\n"
    with pytest.raises(Error, match="CANONICAL_JSON"):
        material.load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01(
            malformed,
            **_inputs(),
        )
