from __future__ import annotations

import ast
import copy
import hashlib
import inspect
import json
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import pytest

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

Error = semantic_v03.FH1ExternalAnchorRFC3161R45ResponseSemanticV03Error
PROVIDER_FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "fh1_rfc3161_globalsign_r45_dedicated_provider_v01"
)
RESPONSE_FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "fh1_rfc3161_globalsign_r45_nonproject_observation_v01"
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


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        + b"\n"
    )


def _material():
    return material_v01.derive_fh1_rfc3161_r45_provider_material_observation_v01(
        **{key: (PROVIDER_FIXTURE / name).read_bytes() for key, name in _MATERIAL_FILES.items()}
    )


def _predecessor():
    source = plan_v02.build_validator_source_closure_v02(b"semantic-v03-source\n")
    runtime = plan_v02.build_validator_runtime_closure_v02(b"semantic-v03-runtime\n")
    base = plan_v02.build_validator_profile_v02(
        source_closure=source,
        runtime_closure=runtime,
    )
    material = _material()
    return configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
        base_validator_profile=base,
        exact_base_validator_profile_file_bytes=base.canonical_json_bytes(),
        provider_material_observation=material,
        exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
    )


def _profile():
    predecessor = _predecessor()
    return configured_v04.derive_fh1_rfc3161_r45_configured_provider_profile_v04(
        predecessor_profile=predecessor,
        exact_predecessor_profile_file_bytes=predecessor.canonical_json_bytes(),
    )


def _response() -> bytes:
    return (RESPONSE_FIXTURE / "timestamp_response.tsr").read_bytes()


def _snapshot(*, profile=None):
    selected = _profile() if profile is None else profile
    return semantic_v03.parse_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v03(
        _response(),
        configured_profile=selected,
        exact_configured_profile_file_bytes=selected.canonical_json_bytes(),
    )


def _reself_hash(payload: dict[str, object]) -> bytes:
    body = copy.deepcopy(payload)
    body.pop("response_semantic_snapshot_body_sha256", None)
    result = dict(body)
    result["response_semantic_snapshot_body_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def test_real_r45_fixture_golden_semantics_and_exact_verification_material() -> None:
    snapshot = _snapshot()
    payload = json.loads(snapshot.canonical_json_bytes())

    assert len(snapshot.canonical_file_sha256) == 64
    assert payload["schema_version"] == semantic_v03.R45_RESPONSE_SEMANTIC_V03_SCHEMA_VERSION
    assert payload["configured_provider_profile_schema_version"] == (
        configured_v04.R45_CONFIGURED_PROVIDER_PROFILE_V04_SCHEMA_VERSION
    )
    assert payload["configured_provider_profile_id"] == (
        configured_v04.R45_CONFIGURED_PROVIDER_PROFILE_ID
    )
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
        "selected_dynamic_signer_der_sha256": (
            "832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551"
        ),
        "signature_octets": 384,
        "signature_sha256": ("befea7c5eac647d792337275335fa83200447b04203919db4324d380e42bacda"),
        "signed_attributes_der_for_signature_octets": 325,
        "signed_attributes_der_for_signature_sha256": (
            "4246bfbc67c6637c721eb3887f74300a1de3f48b2ddd42312beec7b54c327659"
        ),
        "tst_info_der_octets": 227,
        "tst_info_der_sha256": ("d5b44d5fad0253ef8eb3f0ba7db062f5e2809d6191018d24c54f74af9cee6c06"),
    }
    assert len(snapshot.exact_response_bytes) == 7668
    assert len(snapshot.cms_content_info_ber) == 7659
    assert len(snapshot.tst_info_der) == 227
    assert len(snapshot.cms_signed_attributes_der_for_signature) == 325
    assert len(snapshot.cms_signature_octets) == 384


def test_dynamic_leaf_is_semantically_bound_without_becoming_a_permanent_pin() -> None:
    payload = json.loads(_snapshot().canonical_json_bytes())
    leaf = payload["dynamic_signer"]
    semantics = payload["semantics"]

    assert leaf["certificate_der_sha256"] == semantics["ess_cert_id_v2_sha256"]
    assert leaf["serial_number_hex"] == semantics["signer_identifier_serial_hex"]
    assert leaf["issuer_name_der_sha256"] == semantics["signer_identifier_issuer_name_der_sha256"]
    assert leaf["subject_rdn_values"] == [
        {"oid": "2.5.4.6", "value": "BE"},
        {"oid": "2.5.4.10", "value": "GlobalSign nv-sa"},
        {"oid": "2.5.4.3", "value": "Globalsign R45 TSA for CodeSign 202510"},
    ]
    assert leaf["rsa_modulus_bits"] == 3072
    assert leaf["rsa_public_exponent"] == 65537
    assert leaf["certificate_signature_verified"] is False
    assert leaf["key_usage_true_bits"] == ["digital_signature"]
    assert leaf["extended_key_usage_oid_set"] == ["1.3.6.1.5.5.7.3.8"]
    assert leaf["basic_constraints_ca"] is False
    assert leaf["basic_constraints_path_length"] is None


def test_exact_four_role_set_is_canonical_and_preserves_each_der_file() -> None:
    snapshot = _snapshot()
    observed = snapshot.embedded_certificate_der_by_role
    assert isinstance(observed, MappingProxyType)
    assert tuple(observed) == (
        semantic_v03.DYNAMIC_SIGNER_ROLE,
        semantic_v03.OFFLINE_CA_ROLE,
        semantic_v03.CROSS_CERTIFICATE_ROLE,
        semantic_v03.R6_ROOT_ROLE,
    )
    payload = json.loads(snapshot.canonical_json_bytes())
    assert payload["semantics"]["embedded_certificate_roles"] == list(observed)
    for record in payload["embedded_certificates"]:
        raw = observed[record["role"]]
        assert record["octets"] == len(raw)
        assert record["der_sha256"] == hashlib.sha256(raw).hexdigest()
    with pytest.raises(TypeError):
        observed["EXTRA"] = b"forbidden"  # type: ignore[index]


def test_load_and_replay_reconstructs_the_complete_dependency_domain() -> None:
    profile = _profile()
    first = _snapshot(profile=profile)
    replay = (
        semantic_v03.load_and_replay_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v03(
            first.canonical_json_bytes(),
            exact_response_bytes=_response(),
            configured_profile=profile,
            exact_configured_profile_file_bytes=profile.canonical_json_bytes(),
        )
    )
    assert replay.canonical_json_bytes() == first.canonical_json_bytes()
    assert replay.exact_response_bytes == first.exact_response_bytes
    assert replay.embedded_certificate_der_by_role == first.embedded_certificate_der_by_role


def test_every_validation_authority_science_and_pooling_state_remains_false() -> None:
    snapshot = _snapshot()
    payload = json.loads(snapshot.canonical_json_bytes())
    assert frozenset(semantic_v03._FALSE_STATE_FIELDS) == _EXPECTED_FALSE_STATE_FIELDS
    assert len(semantic_v03._FALSE_STATE_FIELDS) == len(_EXPECTED_FALSE_STATE_FIELDS)
    for field in _EXPECTED_FALSE_STATE_FIELDS:
        assert payload[field] is False
        assert getattr(snapshot, field) is False


def test_module_has_no_high_level_x509_or_signature_verification_dependency() -> None:
    tree = ast.parse(inspect.getsource(semantic_v03))
    forbidden_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr
        in {"load_der_x509_certificate", "public_key", "public_numbers", "verify"}
    ]
    cryptography_imports = [
        node
        for node in ast.walk(tree)
        if (
            isinstance(node, ast.Import)
            and any(alias.name.startswith("cryptography") for alias in node.names)
        )
        or (isinstance(node, ast.ImportFrom) and (node.module or "").startswith("cryptography"))
    ]
    assert forbidden_calls == []
    assert cryptography_imports == []


def test_factory_surface_exact_types_and_immutability() -> None:
    profile = _profile()
    predecessor = _predecessor()
    with pytest.raises(TypeError):
        semantic_v03.FH1RFC3161R45UnvalidatedResponseSemanticSnapshotV03()
    with pytest.raises(TypeError):
        semantic_v03.parse_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v03(
            bytearray(_response()),
            configured_profile=profile,
            exact_configured_profile_file_bytes=profile.canonical_json_bytes(),
        )
    with pytest.raises(TypeError):
        semantic_v03.parse_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v03(
            _response(),
            configured_profile=profile,
            exact_configured_profile_file_bytes=bytearray(profile.canonical_json_bytes()),
        )
    with pytest.raises(TypeError):
        semantic_v03.parse_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v03(
            _response(),
            configured_profile=predecessor,  # type: ignore[arg-type]
            exact_configured_profile_file_bytes=predecessor.canonical_json_bytes(),
        )
    snapshot = _snapshot(profile=profile)
    assert snapshot.predecessor_configured_provider_profile_file_bytes == (
        profile.predecessor_configured_provider_profile_file_bytes
    )
    with pytest.raises(AttributeError):
        snapshot.extra = True  # type: ignore[attr-defined]
    assert isinstance(snapshot.bindings, MappingProxyType)
    with pytest.raises(TypeError):
        snapshot.bindings["validation_performed"] = True  # type: ignore[index]


def test_declared_profile_and_retained_snapshot_mismatches_fail_closed() -> None:
    profile = _profile()
    with pytest.raises(Error) as profile_error:
        semantic_v03.parse_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v03(
            _response(),
            configured_profile=profile,
            exact_configured_profile_file_bytes=profile.canonical_json_bytes() + b" ",
        )
    assert profile_error.value.code == "PROFILE_FILE_BINDING"

    snapshot = _snapshot(profile=profile)
    payload = json.loads(snapshot.canonical_json_bytes())
    payload["validation_performed"] = True
    forged = _reself_hash(payload)
    with pytest.raises(Error) as authority_error:
        semantic_v03.load_and_replay_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v03(
            forged,
            exact_response_bytes=_response(),
            configured_profile=profile,
            exact_configured_profile_file_bytes=profile.canonical_json_bytes(),
        )
    assert authority_error.value.code == "SNAPSHOT_AUTHORITY"


def test_stale_snapshot_body_digest_reaches_the_body_hash_guard() -> None:
    profile = _profile()
    snapshot = _snapshot(profile=profile)
    payload = json.loads(snapshot.canonical_json_bytes())
    payload["response_semantic_snapshot_body_sha256"] = "0" * 64

    with pytest.raises(Error) as captured:
        semantic_v03.load_and_replay_fh1_rfc3161_r45_unvalidated_response_semantic_snapshot_v03(
            _canonical(payload),
            exact_response_bytes=_response(),
            configured_profile=profile,
            exact_configured_profile_file_bytes=profile.canonical_json_bytes(),
        )
    assert captured.value.code == "SNAPSHOT_BODY_HASH"


def test_internal_snapshot_slot_tampering_is_detected_on_every_access() -> None:
    snapshot = _snapshot()
    parts = snapshot._parts
    tampered = replace(parts, signature_octets=parts.signature_octets[:-1] + b"\x00")
    object.__setattr__(snapshot, "_parts", tampered)
    with pytest.raises(Error) as exc_info:
        snapshot.canonical_json_bytes()
    assert exc_info.value.code in {"SNAPSHOT_REPLAY", "SNAPSHOT_SEAL"}


def test_json_contains_identities_not_raw_cms_or_certificate_material() -> None:
    snapshot = _snapshot()
    raw = snapshot.canonical_json_bytes()
    assert len(raw) < 16 * 1024
    assert snapshot.cms_signature_octets not in raw
    assert snapshot.selected_dynamic_signer_certificate_der not in raw
