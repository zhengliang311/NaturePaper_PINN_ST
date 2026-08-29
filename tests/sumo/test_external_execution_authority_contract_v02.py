from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from cascade_pinn.sumo.campaign_manifest_v05 import generate_campaign_manifest_v05

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = (
    ROOT / "configs" / "environments" / "sumo_external_execution_authority_contract_v0.2.json"
)
DOC_PATH = ROOT / "docs" / "reproducibility" / "sumo_external_execution_authority_v0.2.md"
ESTIMAND_PATH = (
    ROOT / "docs" / "reproducibility" / "urban_traffic_resilience_machine_estimand_v0.1.md"
)


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def _reject_float(value: str) -> object:
    raise ValueError(f"JSON floating-point value is forbidden: {value}")


def _contract() -> tuple[bytes, dict[str, Any]]:
    raw = CONTRACT_PATH.read_bytes()
    value = json.loads(
        raw,
        object_pairs_hook=_unique_object,
        parse_float=_reject_float,
        parse_constant=_reject_float,
    )
    assert type(value) is dict
    return raw, value


def _all_crosswalk_paths(value: dict[str, Any]) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    for section in value["crosswalk_policy"].values():
        if type(section) is not dict:
            continue
        for field, relative_path in section.items():
            if not field.endswith("relative_path"):
                continue
            prefix = field.removesuffix("relative_path")
            hash_field = f"{prefix}raw_sha256"
            if hash_field not in section:
                hash_field = f"{prefix}sha256"
            if hash_field in section:
                results.append((relative_path, section[hash_field]))
    return results


def test_contract_is_strict_utf8_lf_json_without_duplicate_keys_or_floats() -> None:
    raw, value = _contract()

    assert raw.startswith(b"{\n")
    assert raw.endswith(b"}\n")
    assert b"\r" not in raw
    assert b"\xef\xbb\xbf" not in raw
    assert value["schema_version"] == "SUMO-EXTERNAL-EXECUTION-AUTHORITY-CONTRACT-v0.2"
    assert value["contract_id"] == "SUMO-EXTERNAL-EXECUTION-AUTHORITY-v0.2"
    canonical = value["canonicalization_policy"]
    assert canonical["canonical_profile"].startswith("RFC8785_JCS_")
    assert canonical["all_json_floating_point_lexemes_including_decimal_and_exponent_forms"] == (
        "FORBIDDEN"
    )
    assert canonical["integer_minimum"] == -(2**63)
    assert canonical["integer_maximum"] == 2**63 - 1
    assert canonical["unicode_lone_surrogate_or_non_scalar_value"] == "FORBIDDEN"
    assert canonical["strings_unicode_normalization"] == (
        "REQUIRE_ALREADY_NFC_AND_REJECT_NON_NFC_WITHOUT_TRANSFORMATION"
    )

    with pytest.raises(ValueError, match="duplicate key"):
        json.loads(b'{"a":1,"a":2}\n', object_pairs_hook=_unique_object)
    with pytest.raises(ValueError, match="floating-point"):
        json.loads(b'{"a":1.25}\n', parse_float=_reject_float)


def test_contract_is_non_authorizing_and_test_only_cannot_promote_trust() -> None:
    _, value = _contract()
    admission = value["admission_policy"]
    assert admission
    assert all(item is False for item in admission.values())
    assert value["status"] == "DESIGN_IMPLEMENTED_EXTERNAL_ARTIFACTS_ABSENT_NON_AUTHORIZING"

    trust = value["issuer_trust_policy"]
    assert trust["current_activation_status"] == "NOT_ACTIVATED_FAIL_CLOSED"
    assert trust["fixed_production_public_key_raw_sha256"] is None
    assert trust["null_digest_is_never_a_wildcard"] is True
    assert trust["test_only_signatures_can_set_production_trust"] is False
    assert trust["test_only_trust_flags_are_unconditionally_false"] is True
    assert trust["caller_supplied_issuer_id_key_path_key_bytes_or_key_digest_forbidden"] is True


def test_all_pinned_upstream_bytes_match_including_regenerated_t2_manifest() -> None:
    _, value = _contract()
    t2 = value["crosswalk_policy"]["t2_v05"]
    generated = generate_campaign_manifest_v05(source_commit=t2["campaign_manifest_source_commit"])
    assert _sha256(generated) == t2["campaign_manifest_raw_sha256"]
    manifest = json.loads(generated, object_pairs_hook=_unique_object)
    assert manifest["manifest_payload_sha256"] == t2["campaign_manifest_payload_sha256"]
    assert manifest["combined_scenario_pair_count"] == 132
    assert manifest["combined_sumo_run_count"] == 264
    assert manifest["authorizes_sumo_execution"] is False

    generated_path = t2["campaign_manifest_relative_path"]
    for relative_path, expected in _all_crosswalk_paths(value):
        if relative_path == generated_path:
            raw = generated
        else:
            raw = (ROOT / relative_path).read_bytes()
        assert _sha256(raw) == expected, relative_path


def test_complete_two_by_two_by_two_matrix_and_descriptive_counts_are_exact() -> None:
    _, value = _contract()
    matrix = value["matrix_policy"]
    assert matrix["arm_roles"] == ["EVENT", "NO_EVENT"]
    assert matrix["method_roles"] == ["CANDIDATE", "STRONGEST_BASELINE"]
    assert matrix["environment_roles"] == ["REFERENCE", "TARGET"]
    assert matrix["exact_execution_slots_per_scientific_cell"] == 8
    assert matrix["scientific_sample_size_established"] is False
    assert matrix["slots_counted_as_independent_scientific_units"] is False
    assert matrix["seed_counted_as_scientific_replicate"] is False
    assert matrix["compute_environments_counted_as_scientific_replicates"] is False

    campaigns = value["external_roster_policy"]["campaign_records"]
    assert [
        (row["exact_scientific_cell_count"], row["exact_execution_slot_count"]) for row in campaigns
    ] == [
        (12, 96),
        (120, 960),
    ]
    assert sum(row["exact_scientific_cell_count"] for row in campaigns) == 132
    assert sum(row["exact_execution_slot_count"] for row in campaigns) == 1056
    assert all(
        row["exact_execution_slot_count"] == 8 * row["exact_scientific_cell_count"]
        for row in campaigns
    )

    limits = value["resource_limits"]
    assert 1056 <= limits["maximum_execution_slots_across_all_campaigns"]
    assert 132 <= limits["maximum_scientific_cells_across_all_campaigns"]
    # Worst case per campaign includes authority, two start records, the
    # bounded lease-renewal sequence, one mutually exclusive completion/stop
    # observation, one terminal per slot, and four campaign-level records.
    renewal_limit = limits["maximum_lease_renewals_per_slot_R"]
    maximum_records_needed = max(
        (5 + renewal_limit) * row["exact_execution_slot_count"] + 4 for row in campaigns
    )
    assert maximum_records_needed <= limits["maximum_authority_records_per_campaign"]
    assert limits["maximum_records_at_4096_slots"] == (5 + renewal_limit) * 4096 + 4
    anchor_transactions_per_slot = limits[
        "maximum_fresh_anchor_transactions_per_execution_branch_slot"
    ]
    assert anchor_transactions_per_slot == 74
    assert limits["issuer_anchor_registry_records_at_4096_slots"] == (
        anchor_transactions_per_slot * 4096 + 4
    )
    assert limits["issuer_transaction_wal_records_at_4096_slots"] == (
        limits["maximum_issuer_transaction_wal_phase_records_per_transaction"]
        * limits["issuer_anchor_registry_records_at_4096_slots"]
    )
    assert limits["combined_anchor_and_wal_initial_closure_reserve_bytes_at_4096_slots"] == (
        limits["initial_anchor_closure_reserve_bytes_at_4096_slots"]
        + limits["initial_wal_closure_reserve_bytes_at_4096_slots"]
    )


def test_t2_planned_run_identity_is_not_silently_relabelled() -> None:
    _, value = _contract()
    t2 = value["crosswalk_policy"]["t2_v05"]
    assert t2["authority_v02_may_override_or_reinterpret_t2_planned_run_id_semantics"] is False
    assert t2["current_t2_launch_manifest_must_reuse_planned_run_id_verbatim"] is True
    assert (
        t2[
            "eight_slot_expansion_requires_versioned_companion_or_superseding_manifest_explicit_refreeze"
        ]
        is True
    )
    assert t2["execution_authorized_before_companion_or_superseding_manifest_exists"] is False
    assert t2["versioned_companion_or_superseding_manifest_current_status"] == (
        "LOCAL_PURE_GENERATOR_IMPLEMENTED_PROJECT_BINDING_PLAN_AND_CONTRACT_PIN_ABSENT_FAIL_CLOSED"
    )

    companion = value["companion_manifest_policy"]
    assert companion["current_status"] == (
        "LOCAL_PURE_GENERATOR_IMPLEMENTED_PROJECT_BINDING_PLAN_AND_CONTRACT_PIN_ABSENT_FAIL_CLOSED"
    )
    assert companion["fixed_companion_or_superseding_manifest_raw_sha256"] is None
    assert companion["project_binding_plan_current_status"] == (
        "ABSENT_NO_REAL_BASELINE_SELECTION_OR_MACHINE_ADMISSION_EVIDENCE"
    )
    assert companion["local_structural_regeneration_can_authorize_execution"] is False
    for path_field, hash_field in (
        ("local_generator_relative_path", "local_generator_raw_sha256"),
        ("local_isolated_writer_relative_path", "local_isolated_writer_raw_sha256"),
        ("local_protocol_relative_path", "local_protocol_raw_sha256"),
    ):
        assert _sha256((ROOT / companion[path_field]).read_bytes()) == companion[hash_field]
    assert companion["null_companion_hash_is_never_wildcard"] is True
    assert companion["per_record_or_per_slot_caller_selected_companion_hash"] == "FORBIDDEN"
    assert companion["production_roster_requires_contract_level_non_null_exact_companion_hash_pin"]
    assert companion["host_to_environment_role_mapping_must_be_frozen"]
    assert companion["environment_contrast_family_and_type_must_be_frozen"]
    assert companion["blocked_randomization_and_execution_order_must_be_frozen"]
    assert companion["machine_role_is_technical_repeat_not_scientific_unit"]

    authority_fields = value["preexecution_authority_policy"]["authority_payload_required_fields"]
    assert "t2_v05_planned_run_id" in authority_fields
    assert "environment_contrast_type" in authority_fields
    assert "contrast_family_id" in authority_fields
    assert "host_role_id" in authority_fields


def test_signed_journal_state_machine_separates_launcher_and_issuer_service() -> None:
    _, value = _contract()
    journal = value["authority_journal_policy"]
    assert journal["record_types"] == [
        "ROSTER_FREEZE",
        "PREEXECUTION_AUTHORITY",
        "PREEXECUTION_SEAL",
        "EXECUTION_START_CLEARANCE",
        "EXECUTION_PRELAUNCH_FAILURE_OBSERVATION",
        "EXECUTION_START_CONFIRMATION",
        "EXECUTION_LEASE_RENEWAL",
        "EXECUTION_PROCESS_COMPLETION_OBSERVATION",
        "EXECUTION_STOP_OBSERVATION",
        "CAMPAIGN_HARD_STOP",
        "EXECUTION_TERMINAL",
        "CAMPAIGN_CLOSE_SEAL",
    ]
    assert journal["issuer_service_is_only_process_allowed_to_hold_private_key_sign_or_append"]
    assert journal["trusted_launcher_direct_journal_append_or_signature_forbidden"]
    assert journal[
        "trusted_launcher_submits_observations_and_waits_for_signed_durable_ack_and_bounded_checkpoint_suffix_consistency_inclusion_state_proof"
    ]

    transport = value["central_issuer_transport_policy"]
    assert transport["central_issuer_endpoint_and_transport_current_status"] == (
        "NOT_IMPLEMENTED_FAIL_CLOSED"
    )
    assert transport["fixed_production_issuer_endpoint_uri"] is None
    assert transport["fixed_production_issuer_server_spki_sha256"] is None
    assert transport["fixed_transport_message_schema_relative_path"] is None
    assert transport["fixed_transport_message_schema_raw_sha256"] is None
    assert transport["no_shared_filesystem_or_shared_mount_assumed"]
    assert transport["launcher_submits_only_through_fixed_authenticated_endpoint"]
    full_journal_response = transport[
        "returning_zero_genesis_to_ack_full_journal_bytes_on_every_dynamic_response"
    ]
    assert full_journal_response == "FORBIDDEN"
    assert transport["maximum_canonical_suffix_records_per_response"] == 128
    assert transport["maximum_total_proof_objects_per_response"] == 192
    assert transport["maximum_dynamic_ack_response_bytes"] == 33_554_432
    assert transport["checkpoint_schema_relative_path"] is None
    assert transport["checkpoint_schema_raw_sha256"] is None
    assert transport["launcher_verified_ack_state_schema_relative_path"] is None
    assert transport["issuer_launcher_ack_anchor_registry_schema_relative_path"] is None
    assert transport["issuer_transaction_wal_schema_relative_path"] is None
    assert transport["transport_or_fixed_endpoint_absence_blocks_all_cross_machine_execution"]

    start = value["start_protocol_policy"]
    assert start["launcher_private_key_access"] == "FORBIDDEN"
    assert start["launcher_waits_for_start_clearance_ack_before_scientific_workload_process_start"]
    assert start["launcher_waits_for_start_confirmation_ack_before_first_simulation_step"]
    assert start["start_confirmation_requires_prior_clearance_for_same_slot"]
    assert start["first_simulation_step_before_start_confirmation_signed_durable_ack"] == (
        "FORBIDDEN"
    )


def test_transport_decisions_action_retries_and_safe_closure_are_closed() -> None:
    _, value = _contract()
    transport = value["central_issuer_transport_policy"]

    expected_request_map = {
        "STATE_BOOTSTRAP_QUERY": None,
        "START_CLEARANCE_APPEND": "EXECUTION_START_CLEARANCE",
        "PRELAUNCH_FAILURE_OBSERVATION_APPEND": ("EXECUTION_PRELAUNCH_FAILURE_OBSERVATION"),
        "START_CONFIRMATION_APPEND": "EXECUTION_START_CONFIRMATION",
        "LEASE_RENEWAL_APPEND": "EXECUTION_LEASE_RENEWAL",
        "PROCESS_COMPLETION_OBSERVATION_APPEND": ("EXECUTION_PROCESS_COMPLETION_OBSERVATION"),
        "STOP_OBSERVATION_APPEND": "EXECUTION_STOP_OBSERVATION",
        "CAMPAIGN_HARD_STOP_APPEND": "CAMPAIGN_HARD_STOP",
        "TERMINAL_APPEND": "EXECUTION_TERMINAL",
    }
    assert transport["request_type_to_appended_record_type_or_null"] == expected_request_map
    assert set(transport["request_type_closed_enum"]) == set(expected_request_map)
    assert transport["action_authorizing_request_types"] == [
        "START_CLEARANCE_APPEND",
        "START_CONFIRMATION_APPEND",
        "LEASE_RENEWAL_APPEND",
    ]
    non_action_appends = set(
        transport[
            "non_action_append_request_types_may_use_same_record_and_response_idempotent_replay"
        ]
    )
    assert non_action_appends == {
        "PRELAUNCH_FAILURE_OBSERVATION_APPEND",
        "PROCESS_COMPLETION_OBSERVATION_APPEND",
        "STOP_OBSERVATION_APPEND",
        "CAMPAIGN_HARD_STOP_APPEND",
        "TERMINAL_APPEND",
    }
    assert "STATE_BOOTSTRAP_QUERY" not in non_action_appends
    assert transport[
        "state_bootstrap_query_is_non_appending_and_uses_only_STATE_QUERY_ACKNOWLEDGED_with_null_acknowledged_record"
    ]
    assert transport[
        "referenced_prior_acknowledged_record_non_null_allowed_cases_are_exactly_decision_INDETERMINATE_PRIOR_ACTION_RESPONSE_NOT_REISSUED_or_decision_DENIED_HARD_STOP_when_retry_references_pre_stop_append"
    ]
    assert transport[
        "both_prior_reference_allowed_cases_require_current_acknowledged_record_null_and_prior_record_is_audit_only_with_no_permit_effect"
    ]
    assert transport[
        "APPENDED_AND_ACKNOWLEDGED_or_IDEMPOTENT_REPLAY_ACKNOWLEDGED_response_requires_non_null_signed_acknowledged_record_durable_ack_reopened_head_and_bounded_proof"
    ]
    assert transport[
        "STATE_QUERY_DENIED_or_INDETERMINATE_response_requires_acknowledged_record_null_and_current_reopened_head_with_bounded_proof"
    ]
    assert transport[
        "retry_of_action_authorizing_request_after_any_first_response_release_attempt_never_returns_executable_permit_and_returns_INDETERMINATE_PRIOR_ACTION_RESPONSE_NOT_REISSUED_with_current_proof"
    ]
    assert transport[
        "launcher_persists_indeterminate_response_as_separate_non_authorizing_audit_evidence_and_enters_safe_closure_only_mode"
    ]
    assert transport[
        "after_indeterminate_audit_is_persisted_any_late_or_reordered_original_fresh_action_response_is_rejected_and_has_no_permit_effect"
    ]
    assert transport[
        "safe_closure_after_indeterminate_may_present_pending_previous_launcher_state_only_for_prelaunch_failure_stop_hard_stop_or_terminal_causal_closure_request"
    ]
    assert transport[
        "issuer_side_hard_stop_cannot_retroactively_erase_an_action_response_already_released_or_locally_consumed"
    ]
    assert transport[
        "released_confirmation_or_renewal_is_bounded_by_its_original_signed_lease_and_must_stop_on_verified_hard_stop_proof_or_local_effective_lease_expiry"
    ]


def test_global_hard_stop_and_terminal_union_are_closed_and_complete() -> None:
    _, value = _contract()
    hard_stop = value["hard_stop_policy"]
    assert hard_stop["campaign_hard_stop_record_count"] == "ZERO_OR_ONE"
    assert hard_stop[
        "issuer_service_refuses_all_later_start_clearance_prelaunch_failure_observation_confirmation_or_lease_renewal_requests"
    ]
    assert hard_stop[
        "snapshot_states_describe_only_durable_journal_records_before_hard_stop_not_actual_process_state"
    ]
    assert set(
        hard_stop["hard_stop_projection_state_closed_enum_is_mutually_exclusive_and_exhaustive"]
    ) == {
        "JOURNAL_OBSERVED_TERMINAL",
        "JOURNAL_OBSERVED_CONFIRMED_OPEN",
        "JOURNAL_OBSERVED_CLEARED_UNCONFIRMED",
        "JOURNAL_OBSERVED_NEVER_CLEARED",
    }
    assert hard_stop[
        "completion_before_hard_stop_supports_succeeded_scientific_workload_failure_postcompletion_validation_failure_or_completion_branch_infrastructure_failure_terminal_after_hard_stop_only_when_trusted_completion_observation_precedes_hard_stop"
    ]
    assert hard_stop[
        "terminal_outcome_and_cause_are_orthogonal_to_journal_observed_hard_stop_state"
    ]
    assert hard_stop["hard_stop_context_hash_does_not_imply_cancelled_outcome"]

    terminal = value["terminal_union_policy"]
    required = set(terminal["terminal_payload_required_fields"])
    assert "execution_start_confirmation_record_raw_sha256_or_null" in required
    assert "hard_stop_record_raw_sha256_or_null" in required
    assert {"CANCELLED_BY_HARD_STOP", "NOT_STARTED_AFTER_GLOBAL_HARD_STOP"} <= set(
        terminal["terminal_status_enum"]
    )
    assert terminal[
        "terminal_record_after_campaign_hard_stop_requires_exact_non_null_hard_stop_context_hash_regardless_of_outcome"
    ]
    assert terminal[
        "terminal_record_before_or_without_campaign_hard_stop_requires_null_hard_stop_context_hash"
    ]
    assert terminal["hard_stop_context_hash_is_not_terminal_outcome_or_cause"]
    assert terminal["every_frozen_slot_has_exactly_one_terminal_record"]
    assert terminal["complete_case_or_success_only_retention_forbidden"]
    assert terminal["failed_or_unattempted_slot_may_not_be_deleted"]
    assert (
        "INDETERMINATE_CONFIRMATION_OR_RENEWAL_RESPONSE_NOT_REISSUED"
        in terminal["poststart_infrastructure_qualifying_stop_reason_enum"]
    )
    assert terminal[
        "NORMAL_SUCCESS_completion_used_by_SUCCEEDED_POST_COMPLETION_VALIDATION_FAILURE_or_artifact_unavailable_INFRASTRUCTURE_FAILURE_always_requires_terminal_count_equal_positive_frozen_expected_work_and_matching_non_null_raw_count_evidence"
    ]

    close = value["campaign_close_policy"]
    assert "hard_stop_record_raw_sha256_or_null" in close["close_payload_required_fields"]
    assert close["close_requires_complete_terminal_union"]
    assert close["terminal_status_count_sum_must_equal_expected_execution_slot_count"]
    assert value["authority_journal_policy"]["campaign_close_is_final_record"]


def test_terminal_reason_and_disposition_maps_are_closed() -> None:
    _, value = _contract()
    terminal = value["terminal_union_policy"]
    terminal_statuses = set(terminal["terminal_status_enum"])
    special = "BY_REFERENCED_PRELAUNCH_FAILURE_CODE_UNIQUE_MAPPING"

    prelaunch = value["prelaunch_failure_observation_policy"]
    assert set(prelaunch["failure_code_to_terminal_status"]) == set(
        prelaunch["failure_code_closed_enum"]
    )
    assert set(prelaunch["failure_code_to_terminal_status"].values()) == set(
        prelaunch["allowed_terminal_statuses"]
    )
    assert set(prelaunch["allowed_terminal_statuses"]) <= terminal_statuses

    observation = value["lease_and_process_observation_policy"]
    assert set(observation["stop_reason_to_terminal_status"]) == set(
        observation["stop_reason_code_closed_enum"]
    )
    assert set(observation["stop_reason_to_terminal_status"].values()) <= (
        terminal_statuses | {special}
    )
    assert set(terminal["poststart_infrastructure_qualifying_stop_reason_enum"]) <= set(
        observation["stop_reason_code_closed_enum"]
    )
    assert all(
        observation["stop_reason_to_terminal_status"][reason] == "INFRASTRUCTURE_FAILURE"
        for reason in terminal["poststart_infrastructure_qualifying_stop_reason_enum"]
    )

    tombstone = value["central_failure_tombstone_policy"]
    assert set(tombstone["reason_code_to_terminal_status"]) == set(
        tombstone["host_unreachability_or_never_launched_reason_code_closed_enum"]
    )
    assert set(tombstone["reason_code_to_terminal_status"].values()) <= (
        terminal_statuses | {special}
    )

    dispositions = set(terminal["post_completion_validation_or_artifact_disposition_closed_enum"])
    host_failures = set(terminal["host_postcompletion_validation_failure_dispositions"])
    unavailable = set(terminal["artifact_unavailable_dispositions"])
    assert host_failures <= dispositions
    assert unavailable <= dispositions
    assert host_failures.isdisjoint(unavailable)


def test_lease_machine_binding_tombstone_and_trusted_path_rules_fail_closed() -> None:
    _, value = _contract()

    lease = value["lease_and_process_observation_policy"]
    assert lease["current_status"] == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert lease["initial_lease_is_embedded_in_signed_start_confirmation"]
    assert lease["lease_duration_ms"] == 300_000
    assert lease["maximum_heartbeat_interval_ms"] <= lease["lease_duration_ms"]
    assert lease["maximum_lease_renewal_records_per_slot"] == 64
    assert lease[
        "launcher_may_advance_only_when_unexpired_signed_lease_covers_next_simulation_step_ordinal"
    ]
    assert lease["issuer_refuses_renewal_after_hard_stop_terminal_or_lease_limit"]
    assert lease["completion_and_stop_observation_records_are_mutually_exclusive_per_slot"]
    assert lease[
        "completion_or_stop_observation_accepted_only_from_mtls_client_mapped_to_same_frozen_host_role"
    ]

    binding = value["slot_execution_cross_binding_policy"]
    assert binding["current_status"] == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert binding[
        "client_certificate_identity_must_map_to_exact_frozen_host_role_in_fixed_registry"
    ]
    assert {
        "physical_instance_identity_sha256",
        "cpuset_identity_sha256",
        "gpu_visible_set_identity_sha256",
        "selected_device_identity_sha256",
        "compute_environment_identity_sha256",
        "verified_environment_identity_sha256",
    } <= set(binding["observed_process_and_machine_fields_rederived_from_raw_evidence"])
    assert binding["v03_pre_workload_post_and_work_count_raw_replay_must_match_same_slot"]
    assert binding[
        "all_actual_bindings_must_equal_same_slot_roster_authority_launcher_and_native_manifest"
    ]
    assert binding["valid_bundle_from_another_host_role_machine_process_slot_or_run"] == (
        "HARD_FAILURE"
    )
    assert binding[
        "any_cross_binding_mismatch_forbids_trusted_success_production_trust_and_formal_admission"
    ]

    tombstone = value["central_failure_tombstone_policy"]
    assert tombstone["tombstone_schema_current_status"] == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert tombstone["host_native_or_terminal_bundle_may_be_null_only_in_central_tombstone_mode"]
    assert tombstone["issuer_service_exclusively_creates_signs_fsyncs_reopens_and_hashes_tombstone"]
    assert tombstone["success_status_with_central_tombstone_mode"] == "FORBIDDEN"
    assert tombstone["tombstone_is_failure_retention_not_substitute_for_raw_success_evidence"]

    filesystem = value["trusted_filesystem_policy"]
    assert filesystem["current_status"] == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert filesystem["fixed_trusted_issuer_uid"] is None
    assert filesystem["fixed_trusted_issuer_gid"] is None
    assert filesystem["null_owner_identity_is_never_wildcard"]
    assert filesystem[
        "descriptor_relative_openat2_no_follow_and_required_resolve_flags_for_every_protected_artifact"
    ]
    assert filesystem[
        "pre_and_post_fstat_uid_gid_mode_device_inode_mount_id_link_count_size_and_mtime_replay_required"
    ]
    assert filesystem["contract_fixed_path_override_or_fallback_path"] == "FORBIDDEN"

    host = value["host_qualification_policy"]
    assert host["current_status"] == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert host["linux_kernel_must_support_required_openat2_resolve_flags"]
    assert host[
        "missing_manifest_pin_permission_kernel_feature_container_runtime_persistent_disk_or_transfer_window_makes_host_role_ineligible"
    ]
    assert host["ineligible_host_may_not_change_contract_fixed_paths_or_downgrade_security"]


def test_deployment_manifest_machine_identity_has_no_dual_description_gap() -> None:
    _, value = _contract()
    deployment = value["execution_namespace_deployment_policy"]

    assert deployment["current_status"] == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert deployment["host_side_pre_namespace_bootstrap_binding_source"] == (
        "CONTRACT_OR_VERSIONED_COMPANION_EXACT_HOST_ROLE_MAP_REQUIRING_CONTRACT_REFREEZE"
    )
    assert deployment["host_side_pre_namespace_bootstrap_manifest_closed_map_by_host_role"] is None
    assert deployment["deployment_manifest_schema_relative_path"] is None
    assert deployment["deployment_manifest_schema_raw_sha256"] is None
    mode_map = deployment["deployment_mode_to_inline_deployment_mode_class_closed_map"]
    assert set(mode_map) == set(deployment["allowed_deployment_modes"])
    assert len(mode_map.values()) == len(set(mode_map.values()))
    assert deployment[
        "top_level_container_runtime_binary_hash_version_and_image_or_sif_digest_must_equal_inline_normalized_environment_corresponding_fields_exactly"
    ]
    assert deployment[
        "top_level_deployment_namespace_id_inline_common_profile_deployment_namespace_id_and_global_fixed_deployment_namespace_id_must_all_equal_exactly"
    ]
    assert deployment[
        "top_level_deployment_mode_and_inline_common_deployment_mode_class_must_equal_unique_closed_map_entry"
    ]
    assert deployment[
        "actual_launched_runtime_binary_version_image_or_sif_digest_must_equal_both_top_level_and_inline_normalized_values"
    ]
    assert deployment[
        "signed_manifest_internal_duplicate_field_mismatch_is_hard_failure_even_when_each_independent_hash_or_signature_passes"
    ]
    assert value["global_execution_identity_policy"]["fixed_deployment_namespace_id"] == (
        "SUMO-EXTERNAL-AUTHORITY-DEPLOYMENT-NAMESPACE-v0.2"
    )


def test_slot_state_aggregate_hash_output_path_and_machine_role_rules_are_closed() -> None:
    _, value = _contract()

    transition = value["per_slot_transition_policy"]
    assert transition["authority_record_count_per_frozen_slot"] == 1
    assert transition["clearance_record_count_per_frozen_slot"] == "ZERO_OR_ONE"
    assert transition["confirmation_record_count_per_frozen_slot"] == "ZERO_OR_ONE"
    assert transition["terminal_record_count_per_frozen_slot"] == 1
    assert transition["terminal_is_absorbing_per_slot"]
    assert transition["unknown_extra_duplicate_or_unfrozen_slot_record"] == "HARD_FAILURE"
    assert transition["cross_slot_cross_run_cross_authority_or_cross_campaign_reference"] == (
        "HARD_FAILURE"
    )

    aggregates = value["aggregate_preimage_policy"]
    assert aggregates["aggregate_hash_algorithm"] == "SHA-256"
    assert aggregates["aggregate_preimage"].startswith("UTF8_DOMAIN_SEPARATOR+NUL+")
    assert aggregates["union_domains_are_pairwise_distinct_and_not_interchangeable"]
    assert aggregates["union_element_count_must_equal_frozen_slot_count"]
    assert (
        len(
            {
                aggregates["authority_union_domain_separator"],
                aggregates["hard_stop_snapshot_domain_separator"],
                aggregates["frozen_slot_union_domain_separator"],
                aggregates["terminal_union_domain_separator"],
            }
        )
        == 4
    )

    output = value["output_artifact_path_policy"]
    assert output["output_artifact_current_secure_transfer_and_offline_raw_replay_status"] == (
        "NOT_IMPLEMENTED_FAIL_CLOSED"
    )
    assert output["output_artifact_root_from_record_or_launcher_request"] == "FORBIDDEN"
    assert output["canonical_relative_path_must_be_recomputed_from_frozen_identifiers"]
    assert output["descriptor_relative_open_required"]
    assert output[
        "toctou_protection_uses_directory_fd_and_open_descriptor_not_string_path_reresolution"
    ]

    matrix = value["matrix_policy"]
    assert matrix[
        "same_cell_same_environment_role_identity_equal_across_both_arms_and_both_methods"
    ]
    assert matrix[
        "reference_target_relationship_must_match_frozen_environment_contrast_type_and_changed_factor_axes"
    ]
    assert matrix[
        "host_to_role_contrast_family_blocked_randomization_and_execution_order_come_only_from_fixed_companion_and_roster"
    ]
    assert matrix["cpu_gpu_hpc_or_other_machine_results_may_not_be_arbitrarily_pooled"]
    assert matrix["machine_observations_are_technical_repeats_only"]


def test_contract_and_schema_pins_fail_closed_until_external_artifacts_exist() -> None:
    _, value = _contract()
    binding = value["authority_contract_binding_policy"]
    assert binding["contract_raw_sha256_binding_is_required_in_every_record_outer_object"]
    assert binding["contract_raw_sha256_cannot_be_self_pinned_inside_same_contract"]
    assert binding["fixed_trusted_deployment_contract_pin_current_status"] == (
        "NOT_IMPLEMENTED_FAIL_CLOSED"
    )

    records = value["record_payload_policy"]
    assert records["record_schema_artifact_current_status"] == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert records["record_schema_relative_path"] is None
    assert records["record_schema_raw_sha256"] is None
    assert records["record_schema_raw_sha256_null_is_never_wildcard"]

    roster = value["external_roster_policy"]
    assert roster["artifact_schema_current_status"] == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert roster["artifact_schema_relative_path"] is None
    assert roster["artifact_schema_raw_sha256"] is None
    assert roster["artifact_schema_raw_sha256_null_is_never_wildcard"]
    assert roster["frozen_roster_artifact_currently_exists"] is False

    for section_name, path_field, hash_field in (
        (
            "lease_and_process_observation_policy",
            "process_observation_schema_relative_path",
            "process_observation_schema_raw_sha256",
        ),
        (
            "slot_execution_cross_binding_policy",
            "cross_binding_report_schema_relative_path",
            "cross_binding_report_schema_raw_sha256",
        ),
        (
            "central_failure_tombstone_policy",
            "tombstone_schema_relative_path",
            "tombstone_schema_raw_sha256",
        ),
    ):
        section = value[section_name]
        assert section.get("current_status", section.get("tombstone_schema_current_status")) == (
            "NOT_IMPLEMENTED_FAIL_CLOSED"
        )
        assert section[path_field] is None
        assert section[hash_field] is None

    assert value["admission_policy"]
    assert all(item is False for item in value["admission_policy"].values())


def test_server_only_boundary_and_internal_document_language_are_explicit() -> None:
    raw, value = _contract()
    server = value["server_only_policy"]
    assert server["production_execution_location"] == "SERVER_ONLY"
    assert server["local_sumo_or_traci_process_start"] == "FORBIDDEN"
    assert server["local_traffic_simulation_step"] == "FORBIDDEN"
    assert server["local_pinn_training"] == "FORBIDDEN"
    assert server["test_only_artifacts_authorize_server_execution"] is False

    lowered = raw.lower()
    assert b"password" not in lowered
    assert b"ssh://" not in lowered
    assert b"ssh -p" not in lowered

    document = DOC_PATH.read_text(encoding="utf-8")
    assert "Internal reproducibility and audit record only" in document
    assert "urban road-transportation network" in document
    assert "must not enter a manuscript or Supplementary Information" in document
    assert "2 traffic-event arms x 2 traffic-control methods x 2 compute environments" in document
    assert "top-level container-runtime binary hash" in document
    assert "A mismatch is a hard failure" in document

    estimand = ESTIMAND_PATH.read_text(encoding="utf-8")
    estimand_single_space = " ".join(estimand.split())
    assert "The eight executions are coverage members, not eight independent observations." in (
        estimand_single_space
    )
    assert "Seeds, devices, hosts and processes do not increase the scientific sample size." in (
        estimand_single_space
    )
    assert "A non-significant difference in \\(I\\) is not evidence of equivalence." in (
        estimand_single_space
    )
    assert "Wall-clock performance is not part of \\(Y\\), \\(L\\), \\(D\\) or \\(I\\)." in (
        estimand_single_space
    )
