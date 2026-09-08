from __future__ import annotations

import json
from pathlib import Path
from types import MappingProxyType

import pytest

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v02 as plan_v02
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_configured_profile_v03 as v03,
)
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_configured_profile_v04 as v04,
)
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_provider_material_v01 as material_v01,
)

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "fh1_rfc3161_globalsign_r45_dedicated_provider_v01"
)
FILES = {
    "retrieval_record_json_bytes": "retrieval_record.json",
    "timestamping_root_r45_self_signed_der": "timestamping_root_r45_self_signed.der",
    "offline_r45_timestamping_ca_2025_der": "offline_r45_timestamping_ca_2025.der",
    "dynamic_signer_issuer_crl_der": "dynamic_signer_issuer.crl",
    "offline_ca_issuer_crl_der": "offline_ca_issuer.crl",
    "timestamping_root_r45_by_r6_der": "timestamping_root_r45_by_r6.der",
    "globalsign_root_r6_der": "globalsign_root_r6.der",
}


@pytest.fixture(scope="module")
def predecessor():
    material = material_v01.derive_fh1_rfc3161_r45_provider_material_observation_v01(
        **{key: (FIXTURE / filename).read_bytes() for key, filename in FILES.items()}
    )
    source = plan_v02.build_validator_source_closure_v02(b"r45-v04-test-source\n")
    runtime = plan_v02.build_validator_runtime_closure_v02(b"r45-v04-test-runtime\n")
    base = plan_v02.build_validator_profile_v02(
        source_closure=source,
        runtime_closure=runtime,
    )
    return v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
        base_validator_profile=base,
        exact_base_validator_profile_file_bytes=base.canonical_json_bytes(),
        provider_material_observation=material,
        exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
    )


def _profile(predecessor):
    return v04.derive_fh1_rfc3161_r45_configured_provider_profile_v04(
        predecessor_profile=predecessor,
        exact_predecessor_profile_file_bytes=predecessor.canonical_json_bytes(),
    )


def test_v04_is_an_exact_non_authorizing_successor(predecessor) -> None:
    profile = _profile(predecessor)
    payload = json.loads(profile.canonical_json_bytes())
    old = json.loads(predecessor.canonical_json_bytes())

    assert payload["schema_version"] == v04.R45_CONFIGURED_PROVIDER_PROFILE_V04_SCHEMA_VERSION
    assert payload["provider_profile_id"] == v04.R45_CONFIGURED_PROVIDER_PROFILE_ID
    assert payload["predecessor_configured_provider_profile_file_sha256"] == (
        predecessor.canonical_file_sha256
    )
    assert payload["predecessor_configured_provider_profile_schema_version"] == (
        v03.R45_CONFIGURED_PROVIDER_PROFILE_V03_SCHEMA_VERSION
    )
    assert payload["predecessor_configured_provider_profile_id"] == (
        v03.R45_CONFIGURED_PROVIDER_PROFILE_ID
    )
    assert profile.predecessor_configured_provider_profile_file_bytes == (
        predecessor.canonical_json_bytes()
    )
    assert payload["primary_certificate_path_profile"] == old["primary_certificate_path_profile"]
    assert payload["dynamic_signer_profile"] == old["dynamic_signer_profile"]
    assert payload["resource_limits"] == old["resource_limits"]
    assert payload["provider_material_artifacts"] == old["provider_material_artifacts"]
    assert predecessor.canonical_json_bytes() == (
        profile.predecessor_configured_provider_profile_file_bytes
    )
    changed = {
        "schema_version",
        "provider_profile_id",
        "configuration_state",
        "configured_provider_profile_body_sha256",
        "temporal_profile",
        "revocation_profile",
        "future_validation_outcome_profile",
        "execution_profile",
        *v04._PREDECESSOR_KEYS,
        *v04._NEW_FALSE_STATE_FIELDS,
    }
    assert {key: value for key, value in payload.items() if key not in changed} == {
        key: value for key, value in old.items() if key not in changed
    }


def test_v04_closes_clock_future_time_and_historical_replay_semantics(predecessor) -> None:
    temporal = json.loads(_profile(predecessor).canonical_json_bytes())["temporal_profile"]
    assert temporal["initial_validation_at_source"] == (
        "INTERNAL-RUNTIME-IDENTITY-BRACKET-PRE-UTC-WALL-CLOCK"
    )
    assert temporal["caller_supplied_initial_validation_at_allowed"] is False
    assert temporal["initial_validation_at_capture_phase"] == (
        "AFTER-ALL-REQUIRED-EVIDENCE-IS-SEALED-BEFORE-FIRST-VALIDITY-PREDICATE"
    )
    assert temporal["initial_validation_at_retention_required"] is True
    assert temporal["initial_validation_at_runtime_identity_binding_required"] is True
    assert temporal["initial_validation_at_is_external_time_authority"] is False
    assert temporal["future_gen_time_predicate"] == "G.upper<=initial_validation_at"
    assert temporal["maximum_additional_future_skew_microseconds"] == 0
    assert temporal["historical_replay_may_claim_present_crl_freshness"] is False


def test_v04_freezes_authenticated_negative_fact_precedence(predecessor) -> None:
    payload = json.loads(_profile(predecessor).canonical_json_bytes())
    revocation = payload["revocation_profile"]
    outcome = payload["future_validation_outcome_profile"]
    assert revocation["authenticated_applicable_negative_fact_requires"] == [
        "TARGET_IDENTITY_AUTHENTICATED",
        "STRICT_DER",
        "REGISTERED_ROLE",
        "EXACT_FIXED_ISSUER",
        "ISSUER_NAME_DER_MATCH",
        "AKI_EQUALS_ISSUER_SKI",
        "ISSUER_SIGNATURE_VALID",
        "COMPLETE_DIRECT_BASE_SCOPE",
        "NO_UNSUPPORTED_CRITICAL_SEMANTICS",
        "TARGET_SERIAL_PRESENT",
    ]
    assert revocation["authenticated_applicable_negative_fact_requirement_combiner"] == "ALL"
    assert revocation["negative_fact_requires_crl_number_floor"] is False
    assert revocation["negative_fact_requires_crl_time_currentness"] is False
    assert revocation["negative_fact_ignores_revocation_date"] is True
    assert revocation["negative_fact_ignores_reason_code"] is True
    assert revocation["authenticated_negative_fact_with_stale_crl_maps_to"] == "REJECTED"
    assert revocation["authenticated_negative_fact_with_below_floor_crl_maps_to"] == ("REJECTED")
    assert revocation["unauthenticated_or_scope_ambiguous_serial_entry_maps_to"] == (
        "INDETERMINATE"
    )
    assert outcome["rejected_dominates_missing_or_stale_other_crl_role"] is True
    assert outcome["rejected_precedence"] == ("ANY-AUTHENTICATED-APPLICABLE-TARGET-SERIAL-FACT")
    assert outcome["outcome_scope"] == "CONFIGURED-PROJECT-ARTIFACT-ONLY"
    assert outcome["rejected_precedence_scope"] == (
        "AFTER-CONFIGURED-PROJECT-TARGET-IDENTITY-AUTHENTICATION"
    )
    assert outcome["configured_project_request_preimage_binding_required_before_rejected"] is True
    assert outcome["profile_or_target_identity_drift_prevents_rejected"] is True


def test_nonproject_and_every_operational_authority_remain_false(predecessor) -> None:
    profile = _profile(predecessor)
    payload = json.loads(profile.canonical_json_bytes())
    for field in v04._FALSE_STATE_FIELDS:
        assert payload[field] is False
        assert getattr(profile, field) is False
    outcome = payload["future_validation_outcome_profile"]
    assert outcome["valid_requires_configured_project_request_preimage_binding"] is True
    assert outcome["nonproject_request_preimage_maps_to"] == "INDETERMINATE"
    assert outcome["nonproject_technical_pki_findings_are_diagnostic_only"] is True
    assert outcome["technical_pki_success_does_not_establish_project_anchor"] is True
    assert profile.provider_configured is True


def test_opaque_base_closures_never_claim_completeness_or_execution_identity(
    predecessor,
) -> None:
    payload = json.loads(_profile(predecessor).canonical_json_bytes())
    execution = payload["execution_profile"]
    assert v04._NEW_FALSE_STATE_FIELDS == (
        "initial_validation_at_captured",
        "runtime_identity_bracket_closed",
        "configured_project_request_preimage_used",
        "project_request_preimage_bound",
        "project_artifact_eligible",
        "present_crl_freshness_established",
        "base_validator_source_closure_completeness_established",
        "base_validator_runtime_closure_completeness_established",
        "base_validator_source_matches_executing_source_established",
        "base_validator_runtime_matches_executing_runtime_established",
        "executing_source_and_runtime_identity_established",
    )
    assert execution == {
        **json.loads(predecessor.canonical_json_bytes())["execution_profile"],
        "base_validator_source_and_runtime_complete_files_bound": False,
        "base_validator_source_and_runtime_closures_are_caller_designated_opaque_bytes": True,
        "base_validator_source_closure_completeness_established": False,
        "base_validator_runtime_closure_completeness_established": False,
        "base_validator_source_matches_executing_source_established": False,
        "base_validator_runtime_matches_executing_runtime_established": False,
        "complete_source_and_runtime_binding_required_before_validation": True,
        "opaque_closure_bytes_confer_execution_identity": False,
        "validation_may_rely_on_opaque_base_closure_labels": False,
        "initial_validation_time_caller_override_allowed": False,
        "historical_assessment_replay_is_fresh_validation": False,
    }


def test_replay_immutability_and_exact_provider_material_delegation(predecessor) -> None:
    profile = _profile(predecessor)
    replay = v04.load_and_replay_fh1_rfc3161_r45_configured_provider_profile_v04(
        profile.canonical_json_bytes(),
        predecessor_profile=predecessor,
        exact_predecessor_profile_file_bytes=predecessor.canonical_json_bytes(),
    )
    assert replay.canonical_json_bytes() == profile.canonical_json_bytes()
    assert replay.canonical_file_sha256 == profile.canonical_file_sha256
    assert replay.base_validator_profile_file_bytes == predecessor.base_validator_profile_file_bytes
    assert replay.provider_material_observation_file_bytes == (
        predecessor.provider_material_observation_file_bytes
    )
    observed = replay.provider_material_artifact_file_bytes
    assert isinstance(observed, MappingProxyType)
    assert dict(observed) == dict(predecessor.provider_material_artifact_file_bytes)
    with pytest.raises(TypeError):
        replay.bindings["provider_configured"] = False  # type: ignore[index]
    with pytest.raises(TypeError):
        observed["extra"] = b"forbidden"  # type: ignore[index]
