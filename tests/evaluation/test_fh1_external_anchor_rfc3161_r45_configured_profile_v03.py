from __future__ import annotations

import copy
import hashlib
import inspect
import json
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v02 as plan_v02
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_configured_profile_v03 as configured_v03,
)
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_provider_material_v01 as material_v01,
)

Error = configured_v03.FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error
FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "fh1_rfc3161_globalsign_r45_dedicated_provider_v01"
)

_MATERIAL_FILES = {
    "retrieval_record_json_bytes": "retrieval_record.json",
    "timestamping_root_r45_self_signed_der": "timestamping_root_r45_self_signed.der",
    "offline_r45_timestamping_ca_2025_der": "offline_r45_timestamping_ca_2025.der",
    "dynamic_signer_issuer_crl_der": "dynamic_signer_issuer.crl",
    "offline_ca_issuer_crl_der": "offline_ca_issuer.crl",
    "timestamping_root_r45_by_r6_der": "timestamping_root_r45_by_r6.der",
    "globalsign_root_r6_der": "globalsign_root_r6.der",
}

_FALSE_STATES = (
    "provider_profile_authorized",
    "prospective_plan_bound",
    "transaction_artifact_schemas_bound",
    "network_submission_allowed",
    "network_acquisition_allowed",
    "crl_acquisition_allowed",
    "network_activity",
    "timestamp_request_generated",
    "timestamp_response_observed",
    "rfc3161_transaction_observed",
    "dynamic_signer_status_evaluated",
    "crl_currentness_evaluated",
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
    "cross_machine_pooling_allowed",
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


def _reself_hash(payload: dict[str, Any]) -> bytes:
    body = copy.deepcopy(payload)
    body.pop("configured_provider_profile_body_sha256", None)
    result = dict(body)
    result["configured_provider_profile_body_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def _material_inputs() -> dict[str, bytes]:
    return {key: (FIXTURE / name).read_bytes() for key, name in _MATERIAL_FILES.items()}


def _material():
    return material_v01.derive_fh1_rfc3161_r45_provider_material_observation_v01(
        **_material_inputs()
    )


def _base(label: str = "golden"):
    source = plan_v02.build_validator_source_closure_v02(f"{label}:source-v03\n".encode())
    runtime = plan_v02.build_validator_runtime_closure_v02(f"{label}:runtime-v03\n".encode())
    return plan_v02.build_validator_profile_v02(
        source_closure=source,
        runtime_closure=runtime,
    )


def _profile(*, base=None, material=None):
    selected_base = _base() if base is None else base
    selected_material = _material() if material is None else material
    return configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
        base_validator_profile=selected_base,
        exact_base_validator_profile_file_bytes=selected_base.canonical_json_bytes(),
        provider_material_observation=selected_material,
        exact_provider_material_observation_file_bytes=(selected_material.canonical_json_bytes()),
    )


def test_golden_profile_complete_file_identity_and_dependency_bindings() -> None:
    base = _base()
    material = _material()
    profile = _profile(base=base, material=material)
    raw = profile.canonical_json_bytes()
    payload = json.loads(raw)
    body = dict(payload)
    body_digest = body.pop("configured_provider_profile_body_sha256")

    assert set(payload) == configured_v03._PROFILE_KEYS
    assert payload["schema_version"] == (
        configured_v03.R45_CONFIGURED_PROVIDER_PROFILE_V03_SCHEMA_VERSION
    )
    assert payload["provider_profile_id"] == configured_v03.R45_CONFIGURED_PROVIDER_PROFILE_ID
    assert payload["configuration_state"] == configured_v03.R45_CONFIGURATION_STATE
    assert (
        payload["base_validator_profile_file_sha256"]
        == hashlib.sha256(base.canonical_json_bytes()).hexdigest()
    )
    assert (
        payload["provider_material_observation_file_sha256"]
        == hashlib.sha256(material.canonical_json_bytes()).hexdigest()
    )
    assert body_digest == hashlib.sha256(_canonical(body)).hexdigest()
    assert profile.canonical_file_sha256 == hashlib.sha256(raw).hexdigest()
    assert len(raw) <= configured_v03.MAX_CONFIGURED_PROVIDER_PROFILE_BYTES


def test_golden_profile_hash_is_deterministic() -> None:
    first = _profile()
    second = _profile()
    assert first.canonical_json_bytes() == second.canonical_json_bytes()
    assert first.canonical_file_sha256 == (
        "dde780ff3bdebb286cf06f0cec1a98be8c0ae735cb3aa7dcad2ff634af1a5361"
    )


def test_only_provider_configuration_state_is_positive() -> None:
    profile = _profile()
    payload = json.loads(profile.canonical_json_bytes())

    assert payload["provider_configured"] is True
    assert profile.provider_configured is True
    for field in _FALSE_STATES:
        assert payload[field] is False
        assert getattr(profile, field) is False


def test_exact_endpoint_request_and_transport_nontrust_profile() -> None:
    payload = json.loads(_profile().canonical_json_bytes())
    transport = payload["transport_profile"]
    request = payload["timestamp_request_profile"]

    assert transport == configured_v03._transport_profile()
    assert transport["timestamp_service_uri"] == ("http://timestamp.globalsign.com/tsa/r45standard")
    assert transport["method"] == "POST"
    assert transport["request_media_type"] == "application/timestamp-query"
    assert transport["response_media_type"] == "application/timestamp-reply"
    assert transport["redirect_allowed"] is False
    assert transport["request_uri_is_trust_anchor"] is False
    assert transport["http_transport_is_authenticity_evidence"] is False

    assert request["request_version"] == 1
    assert request["request_encoding"] == "STRICT-DER"
    assert request["message_imprint_algorithm_oid"] == configured_v03.SHA256_OID
    assert request["message_imprint_algorithm_parameters"] == "EXPLICIT-DER-NULL"
    assert request["tsa_policy_oid"] == configured_v03.R45_TSA_POLICY_OID
    assert request["nonce_unsigned_magnitude_octets"] == 16
    assert request["nonce_reuse_allowed"] is False
    assert request["cross_role_nonce_reuse_allowed"] is False
    assert request["cert_req"] is True
    assert request["extensions_present"] is False


def test_cms_tstinfo_and_dynamic_signer_profile_are_fully_selected() -> None:
    payload = json.loads(_profile().canonical_json_bytes())
    response = payload["timestamp_response_profile"]
    cms = payload["cms_profile"]
    signer = payload["dynamic_signer_profile"]

    assert response["accepted_pki_statuses"] == [0]
    assert response["tst_info_policy_must_match_request"] is True
    assert response["nonce_must_match_request"] is True
    assert response["maximum_accuracy_microseconds"] == 1_000_000
    assert response["ordering_value"] is False
    assert response["extensions_present"] is False

    assert cms["digest_algorithm_oid"] == configured_v03.SHA384_OID
    assert cms["signed_data_version"] == 3
    assert cms["digest_algorithm_count"] == 1
    assert cms["signature_algorithm_oid"] == configured_v03.SHA384_WITH_RSA_OID
    assert cms["signer_info_count"] == 1
    assert cms["signer_info_version"] == 1
    assert cms["exact_signed_attribute_oid_set"] == [
        configured_v03.CMS_CONTENT_TYPE_ATTRIBUTE_OID,
        configured_v03.CMS_MESSAGE_DIGEST_ATTRIBUTE_OID,
        configured_v03.CMS_ALGORITHM_PROTECTION_ATTRIBUTE_OID,
        configured_v03.ESS_SIGNING_CERTIFICATE_V2_ATTRIBUTE_OID,
    ]
    assert cms["unsigned_attributes_present"] is False
    assert cms["sid_ess_hash_ess_issuer_serial_leaf_must_agree"] is True
    assert cms["message_digest_attribute_must_equal_sha384_of_exact_tst_info_der"] is True
    assert cms["cms_signature_verification_with_selected_leaf_required"] is True

    assert signer["complete_der_permanently_pinned"] is False
    assert signer["certificate_set_order_used_for_selection"] is False
    assert signer["selected_leaf_embedded_exactly_once"] is True
    assert signer["issuer_certificate_der_sha256"] == material_v01.R45_OFFLINE_CA_DER_SHA256
    assert signer["minimum_rsa_modulus_bits"] == configured_v03.MIN_DYNAMIC_SIGNER_RSA_BITS
    assert signer["maximum_rsa_modulus_bits"] == configured_v03.MAX_DYNAMIC_SIGNER_RSA_BITS
    assert signer["rsa_public_exponent"] == 65537
    assert signer["extended_key_usage"]["exact_oid_set"] == [configured_v03.TIMESTAMPING_EKU_OID]
    assert signer["key_usage"]["exact_true_bits"] == ["digital_signature"]
    assert signer["certificate_policy_oid_set"] == [
        "1.3.6.1.4.1.4146.1.30",
        "2.23.140.1.4.2",
    ]
    assert signer["subject_key_identifier_profile"] == {
        "required": True,
        "critical": False,
        "octets": 20,
    }
    assert signer["authority_key_identifier_profile"]["key_identifier_required"] is True
    assert signer["aia_profile"]["access_description_count"] == 2
    assert signer["crl_distribution_point_profile"]["distribution_point_count"] == 1
    assert signer["exact_extension_oid_set"] == [
        "1.3.6.1.5.5.7.1.1",
        "2.5.29.14",
        "2.5.29.15",
        "2.5.29.19",
        "2.5.29.31",
        "2.5.29.32",
        "2.5.29.35",
        "2.5.29.37",
    ]


def test_unique_dedicated_path_inert_auxiliary_pair_and_two_rotating_crls() -> None:
    payload = json.loads(_profile().canonical_json_bytes())
    path = payload["primary_certificate_path_profile"]
    embedded = payload["embedded_certificate_set_profile"]
    revocation = payload["revocation_profile"]

    assert path["ordered_roles"] == [
        "DYNAMIC_TIMESTAMP_TOKEN_SIGNER",
        material_v01.OFFLINE_R45_TIMESTAMPING_CA_2025,
        material_v01.DEDICATED_TIMESTAMPING_ROOT_R45,
    ]
    assert path["fixed_offline_ca_der_sha256"] == material_v01.R45_OFFLINE_CA_DER_SHA256
    assert path["fixed_dedicated_root_der_sha256"] == (material_v01.R45_DEDICATED_ROOT_DER_SHA256)
    for field in (
        "system_trust_store_allowed",
        "aia_path_building_allowed",
        "alternate_path_building_allowed",
        "cross_path_fallback_allowed",
        "auxiliary_pair_path_building_allowed",
    ):
        assert path[field] is False

    assert embedded["auxiliary_pair_all_or_none"] is True
    assert embedded["auxiliary_pair_inert"] is True
    assert embedded["auxiliary_pair_may_change_primary_result"] is False
    assert embedded["auxiliary_cross_der_sha256"] == (
        material_v01.R45_BY_R6_CROSS_CERTIFICATE_DER_SHA256
    )
    assert embedded["auxiliary_r6_root_der_sha256"] == (material_v01.GLOBALSIGN_R6_ROOT_DER_SHA256)

    assert revocation["required_crl_count"] == 2
    assert revocation["seed_crl_complete_hashes_are_provider_identity"] is False
    assert revocation["higher_future_crl_number_admissible"] is True
    assert [role["minimum_crl_number"] for role in revocation["roles"]] == [3, 28]
    assert [role["distribution_uri"] for role in revocation["roles"]] == [
        material_v01.R45_DYNAMIC_SIGNER_CRL_URI,
        material_v01.R45_OFFLINE_CA_CRL_URI,
    ]
    assert all(role["target_serial_must_be_absent"] is True for role in revocation["roles"])


def test_all_seven_material_files_are_complete_file_bound() -> None:
    profile = _profile()
    payload = json.loads(profile.canonical_json_bytes())
    files = profile.provider_material_artifact_file_bytes
    records = payload["provider_material_artifacts"]

    assert tuple(files) == configured_v03._MATERIAL_ARTIFACT_KEYS
    assert len(records) == len(files) == 7
    for record in records:
        raw = files[record["artifact_key"]]
        assert record["octets"] == len(raw)
        assert record["sha256"] == hashlib.sha256(raw).hexdigest()


def test_resource_and_closed_interval_semantics_are_exact() -> None:
    payload = json.loads(_profile().canonical_json_bytes())
    limits = payload["resource_limits"]
    temporal = payload["temporal_profile"]

    assert limits == configured_v03._resource_limits()
    assert limits["maximum_certificate_count"] == 4
    assert limits["required_crl_count"] == 2
    assert limits["maximum_crl_der_bytes_aggregate"] == 1024 * 1024
    assert limits["maximum_signature_octets"] == configured_v03.MAX_SIGNATURE_OCTETS
    assert limits["maximum_serial_number_octets"] == configured_v03.MAX_SERIAL_NUMBER_OCTETS
    assert (
        payload["dynamic_signer_profile"]["maximum_serial_number_octets"]
        == limits["maximum_serial_number_octets"]
    )
    assert temporal["token_time_uncertainty_interval"] == (
        "CLOSED-[GENTIME-ACCURACY,GENTIME+ACCURACY]"
    )
    assert temporal["plan_role_predicate"] == ("G.upper<=required_plan_anchor_at_or_before")
    assert temporal["corpus_cut_role_predicate"] == ("G.lower>=required_corpus_cut_at_or_after")


def test_crl_acquisition_is_bounded_retained_and_non_authoritative() -> None:
    acquisition = json.loads(_profile().canonical_json_bytes())["crl_acquisition_profile"]
    assert acquisition == configured_v03._crl_acquisition_profile()
    assert acquisition["method"] == "GET"
    assert acquisition["required_http_status"] == 200
    assert acquisition["response_media_type"] == "application/pkix-crl"
    assert acquisition["maximum_acquisition_attempts_per_role"] == 1
    assert acquisition["redirect_allowed"] is False
    assert acquisition["content_coding_allowed"] is False
    assert acquisition["environment_proxy_discovery_allowed"] is False
    assert acquisition["exact_response_body_retention_required"] is True
    assert acquisition["response_body_sha256_retention_required"] is True
    assert acquisition["uri_or_http_metadata_confers_authenticity"] is False
    assert _profile().network_acquisition_allowed is False
    assert _profile().crl_acquisition_allowed is False
    assert [item["uri"] for item in acquisition["ordered_roles"]] == [
        material_v01.R45_DYNAMIC_SIGNER_CRL_URI,
        material_v01.R45_OFFLINE_CA_CRL_URI,
    ]


def test_outcome_vocabulary_is_future_only_and_not_a_report() -> None:
    payload = json.loads(_profile().canonical_json_bytes())
    outcomes = payload["future_validation_outcome_profile"]
    assert outcomes["outcomes"] == ["VALID", "INDETERMINATE", "REJECTED"]
    assert outcomes["configuration_state_is_validation_outcome"] is False
    assert outcomes["report_schema_bound"] is False
    assert outcomes["report_issuance_implemented"] is False
    assert outcomes["scientific_validity_inferred_from_timestamp"] is False


def test_retained_replay_reconstructs_profile_and_every_dependency() -> None:
    base = _base()
    material = _material()
    original = _profile(base=base, material=material)
    replay = configured_v03.load_and_replay_fh1_rfc3161_r45_configured_provider_profile_v03(
        original.canonical_json_bytes(),
        base_validator_profile=base,
        exact_base_validator_profile_file_bytes=base.canonical_json_bytes(),
        provider_material_observation=material,
        exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
    )

    assert replay.canonical_json_bytes() == original.canonical_json_bytes()
    assert replay.base_validator_profile_file_bytes == base.canonical_json_bytes()
    assert replay.provider_material_observation_file_bytes == material.canonical_json_bytes()
    assert dict(replay.provider_material_artifact_file_bytes) == _material_inputs()


def test_factory_only_exact_type_and_public_immutability() -> None:
    artifact_type = configured_v03.R45ConfiguredProviderProfileV03
    with pytest.raises(TypeError, match="factory-issued only"):
        artifact_type()

    class Derived(artifact_type):
        pass

    with pytest.raises(TypeError, match="factory-issued only"):
        Derived()
    forged = object.__new__(artifact_type)
    with pytest.raises(Error, match="PROVENANCE"):
        forged.canonical_json_bytes()
    with pytest.raises(AttributeError, match="immutable"):
        _profile().extra = True


def test_public_views_are_recursively_immutable() -> None:
    profile = _profile()
    bindings = profile.bindings
    assert type(bindings) is MappingProxyType
    assert type(bindings["provider_material_artifacts"]) is tuple
    assert type(bindings["provider_material_artifacts"][0]) is MappingProxyType
    with pytest.raises(TypeError):
        bindings["provider_configured"] = False
    with pytest.raises(TypeError):
        bindings["revocation_profile"]["roles"][0]["minimum_crl_number"] = 0
    with pytest.raises(TypeError):
        profile.provider_material_artifact_file_bytes["retrieval_record_json_bytes"] = b"x"


@pytest.mark.parametrize(
    "argument",
    [
        "exact_base_validator_profile_file_bytes",
        "exact_provider_material_observation_file_bytes",
    ],
)
def test_declared_dependency_files_require_exact_bytes(argument: str) -> None:
    base = _base()
    material = _material()
    kwargs: dict[str, object] = {
        "base_validator_profile": base,
        "exact_base_validator_profile_file_bytes": base.canonical_json_bytes(),
        "provider_material_observation": material,
        "exact_provider_material_observation_file_bytes": material.canonical_json_bytes(),
    }
    kwargs[argument] = bytearray(kwargs[argument])
    with pytest.raises(TypeError, match="exact type bytes"):
        configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(**kwargs)


def test_dependency_object_types_and_complete_file_bindings_are_exact() -> None:
    base = _base()
    material = _material()
    with pytest.raises(TypeError, match="exact type ValidatorProfileV02"):
        configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
            base_validator_profile=object(),
            exact_base_validator_profile_file_bytes=base.canonical_json_bytes(),
            provider_material_observation=material,
            exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
        )
    with pytest.raises(TypeError, match="exact type.*ProviderMaterial"):
        configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
            base_validator_profile=base,
            exact_base_validator_profile_file_bytes=base.canonical_json_bytes(),
            provider_material_observation=object(),
            exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
        )
    with pytest.raises(Error, match="BINDING"):
        configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
            base_validator_profile=base,
            exact_base_validator_profile_file_bytes=_base("other").canonical_json_bytes(),
            provider_material_observation=material,
            exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
        )


def test_dependency_mutation_after_sealing_fails_closed() -> None:
    base = _base()
    material = _material()
    profile = _profile(base=base, material=material)
    replacement = plan_v02.build_validator_source_closure_v02(b"changed-source\n")
    object.__setattr__(base, "_source", replacement)
    with pytest.raises(Error, match="DEPENDENCY"):
        profile.canonical_json_bytes()


def test_provider_material_mutation_after_sealing_fails_closed() -> None:
    material = _material()
    profile = _profile(material=material)
    parts = list(material._parts)
    parts[1] = parts[1][:-1]
    object.__setattr__(material, "_parts", tuple(parts))
    with pytest.raises(Error, match="DEPENDENCY"):
        profile.canonical_json_bytes()


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("provider_configured", False),
        ("network_submission_allowed", True),
        ("provider_profile_authorized", True),
        ("configuration_state", "VALID"),
        ("provider_profile_id", "changed"),
        ("transport_profile", {"timestamp_service_uri": "http://example.invalid"}),
    ],
)
def test_semantic_changes_fail_even_after_public_self_hash_recalculation(
    field: str,
    replacement: object,
) -> None:
    profile = _profile()
    payload = json.loads(profile.canonical_json_bytes())
    payload[field] = replacement
    object.__setattr__(profile, "_raw", _reself_hash(payload))
    with pytest.raises(Error, match="SNAPSHOT"):
        profile.canonical_json_bytes()


@pytest.mark.parametrize(
    "changed",
    [
        lambda raw: raw[:-1],
        lambda raw: raw + b"\n",
        lambda raw: raw.replace(b"\n", b"\r\n"),
        lambda raw: b"\xef\xbb\xbf" + raw,
        lambda raw: raw.replace(
            b'"base_validator_profile_file_sha256":',
            b'"x":0,"x":1,"base_validator_profile_file_sha256":',
            1,
        ),
    ],
)
def test_retained_profile_requires_exact_canonical_single_object(changed) -> None:
    base = _base()
    material = _material()
    raw = changed(_profile(base=base, material=material).canonical_json_bytes())
    with pytest.raises(Error):
        configured_v03.load_and_replay_fh1_rfc3161_r45_configured_provider_profile_v03(
            raw,
            base_validator_profile=base,
            exact_base_validator_profile_file_bytes=base.canonical_json_bytes(),
            provider_material_observation=material,
            exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
        )


def test_configuration_factory_exposes_no_caller_selected_provider_fields() -> None:
    parameters = set(
        inspect.signature(
            configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03
        ).parameters
    )
    assert parameters == {
        "base_validator_profile",
        "exact_base_validator_profile_file_bytes",
        "provider_material_observation",
        "exact_provider_material_observation_file_bytes",
    }
    assert not parameters & {
        "provider_profile_id",
        "timestamp_service_uri",
        "tsa_policy_oid",
        "trust_anchor_sha256",
        "crl_number_floor",
        "network_submission_allowed",
    }
