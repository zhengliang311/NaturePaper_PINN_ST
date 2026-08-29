from __future__ import annotations

import hashlib
import json
import unicodedata
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs/environments/portable_requires_dist_replay_contract_v0.2.json"
PORTABLE_LOCK_PATH = ROOT / "configs/environments/common_linux_portable_runtime_lock_v0.2.json"
V01_CONTRACT_PATH = (
    ROOT / "configs/environments/portable_artifact_static_inspection_contract_v0.1.json"
)
V01_INSPECTOR_PATH = ROOT / "scripts/remote/inspect_portable_artifact_archives_v01.py"
DOC_PATH = ROOT / "docs/reproducibility/portable_requires_dist_replay_v0.2.md"


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, member in pairs:
        assert key not in value, f"duplicate JSON key: {key}"
        value[key] = member
    return value


def _load_contract() -> tuple[dict[str, Any], bytes]:
    raw = CONTRACT_PATH.read_bytes()
    assert raw.endswith(b"\n")
    assert not raw.endswith(b"\n\n")
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw
    text = raw.decode("utf-8", errors="strict")
    assert unicodedata.normalize("NFC", text) == text
    value = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    assert isinstance(value, dict)
    return value, raw


def _portable_lock() -> dict[str, Any]:
    value = json.loads(PORTABLE_LOCK_PATH.read_bytes(), object_pairs_hook=_reject_duplicate_keys)
    assert isinstance(value, dict)
    return value


def _exact_keys(value: Any, expected: set[str]) -> None:
    assert isinstance(value, dict)
    assert set(value) == expected


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_contract_is_closed_at_every_policy_boundary() -> None:
    contract, _ = _load_contract()
    _exact_keys(
        contract,
        {
            "admission",
            "artifact_domain_partition",
            "attack_negative_test_contract",
            "blockers",
            "evidence_state",
            "extras_fixpoint_policy",
            "input_authority",
            "isolated_sumo_closure_policy",
            "marker_target_environment",
            "metadata_capture_contract",
            "operation_boundary",
            "parser_tcb_successor_policy",
            "replay_decision_policy",
            "resource_limits",
            "schema_version",
        },
    )
    _exact_keys(
        contract["admission"],
        {
            "execution_authorized",
            "formal_eligible",
            "production_evidence_collected",
            "research_execution_authorized",
            "status",
        },
    )
    partition = contract["artifact_domain_partition"]
    _exact_keys(
        partition,
        {
            "cross_domain_edge_inference_allowed",
            "isolated_eclipse_sumo",
            "non_wheel_archives",
            "partition_sum_must_equal_total",
            "scientific_environment",
            "total_artifact_count",
        },
    )
    _exact_keys(
        partition["scientific_environment"],
        {"artifact_selector", "expected_dependency_edge_count", "role", "wheel_count"},
    )
    _exact_keys(
        partition["isolated_eclipse_sumo"],
        {
            "artifact_selector",
            "dependency_edges_join_scientific_environment",
            "role",
            "wheel_count",
        },
    )
    _exact_keys(
        partition["non_wheel_archives"],
        {"artifact_selectors", "requires_dist_replay_applicable", "tar_archive_count"},
    )
    _exact_keys(
        contract["attack_negative_test_contract"],
        {
            "all_cases_must_preserve_false_authority",
            "required_cases",
            "successful_negative_case_can_authorize",
        },
    )
    for case in contract["attack_negative_test_contract"]["required_cases"]:
        _exact_keys(case, {"expected_action", "id"})
    _exact_keys(contract["evidence_state"], {"production", "synthetic"})
    _exact_keys(
        contract["evidence_state"]["production"],
        {
            "isolated_sumo_metadata_replayed",
            "real_42_artifact_bundle_replayed",
            "status",
            "vendored_parser_tcb_verified",
        },
    )
    _exact_keys(
        contract["evidence_state"]["synthetic"],
        {
            "contract_shape_and_policy_tests",
            "parser_implementation_present",
            "requirement_and_marker_semantics_exercised",
            "status",
        },
    )
    _exact_keys(
        contract["extras_fixpoint_policy"],
        {
            "active_requirement_condition",
            "dependency_requested_extras_propagate_to_target_distribution",
            "evaluate_base_extra_context_as_empty_string",
            "initial_distribution_extra_requests",
            "per_distribution_extra_context_isolated",
            "project_optional_extras_are_root_selection_only",
            "project_requested_optional_extras",
            "repeat_until_no_new_distribution_extra_activations",
            "undeclared_or_ambiguous_extra_action",
        },
    )
    _exact_keys(
        contract["input_authority"],
        {
            "artifact_manifest_artifact_count",
            "artifact_manifest_canonical_sha256",
            "bundle_receipt_external_sha256_required_for_production",
            "bundle_verification_report_external_sha256_required_for_production",
            "existing_v0_1_inspector_raw_sha256",
            "existing_v0_1_inspector_relative_path",
            "existing_v0_1_static_contract_raw_sha256",
            "existing_v0_1_static_contract_relative_path",
            "metadata_source",
            "portable_runtime_lock_raw_sha256",
            "portable_runtime_lock_relative_path",
            "portable_runtime_lock_schema_version",
            "prior_static_inspection_receipt_required_for_production",
            "v0_1_contract_or_inspector_mutation_required",
        },
    )
    _exact_keys(
        contract["isolated_sumo_closure_policy"],
        {
            "active_or_inactive_unlocked_requirement_name_action",
            "any_requires_dist_occurrence_action_when_separate_lock_empty",
            "artifact_name",
            "current_separate_locked_dependency_count",
            "dependency_edges_may_merge_into_scientific_36_edge_authority",
            "direct_url_in_wheel_metadata_allowed",
            "every_requires_dist_occurrence_must_be_parsed_and_recorded",
            "nonempty_requires_dist_without_separate_exact_lock_action",
            "separate_locked_dependencies",
            "wheel_count",
            "zero_requires_dist_occurrences_required_while_separate_lock_empty",
        },
    )
    marker = contract["marker_target_environment"]
    _exact_keys(
        marker,
        {
            "allowed_marker_variables",
            "extra_value_source",
            "frozen_values",
            "target_python_implementation",
            "unknown_marker_variable_action",
            "unfrozen_values",
            "unfrozen_variable_reference_action",
        },
    )
    _exact_keys(
        marker["frozen_values"],
        {
            "implementation_name",
            "implementation_version",
            "os_name",
            "platform_machine",
            "platform_python_implementation",
            "platform_system",
            "python_full_version",
            "python_version",
            "sys_platform",
        },
    )
    _exact_keys(marker["unfrozen_values"], {"platform_release", "platform_version"})
    metadata = contract["metadata_capture_contract"]
    _exact_keys(
        metadata,
        {
            "duplicate_single_use_field_action",
            "header_unfolding_allowed_only_after_original_hash",
            "metadata_encoding",
            "metadata_version",
            "ordered_header_occurrences_must_be_preserved",
            "original_header_hash_definition",
            "per_wheel_projection_required_keys",
            "provides_extra",
            "requires_dist",
            "requires_python",
            "unicode_normalization_policy",
        },
    )
    _exact_keys(metadata["metadata_version"], {"cardinality", "required_record_keys"})
    _exact_keys(metadata["provides_extra"], {"cardinality", "required_record_keys"})
    _exact_keys(
        metadata["requires_dist"],
        {
            "absent_marker_serialization",
            "cardinality",
            "required_record_keys",
            "silent_occurrence_deduplication_allowed",
        },
    )
    _exact_keys(
        metadata["requires_dist"]["absent_marker_serialization"],
        {
            "marker_absent",
            "marker_canonical",
            "marker_normalized",
            "marker_raw",
            "marker_variables",
        },
    )
    _exact_keys(
        metadata["requires_python"],
        {"cardinality", "required_record_keys_when_present", "target_mismatch_action"},
    )
    _exact_keys(
        contract["operation_boundary"],
        {
            "ambient_site_packages_import_allowed",
            "archive_extraction_allowed",
            "artifact_execution_allowed",
            "current_contract_has_executable_parser_entrypoint",
            "dynamic_loading_allowed",
            "network_access_allowed",
            "scientific_package_import_allowed",
            "subprocess_allowed",
            "sumo_traffic_simulation_allowed",
            "training_or_scientific_inference_allowed",
        },
    )
    _exact_keys(
        contract["parser_tcb_successor_policy"],
        {
            "ambient_packaging_import_fallback_allowed",
            "ambient_sys_path_search_allowed",
            "exact_upstream_source_archive_sha256_required",
            "exact_vendored_tree_sha256_required",
            "implementation_status",
            "independent_isolated_import_namespace_required",
            "metadata_parser_entrypoint",
            "monkeypatch_or_alternate_parser_fallback_allowed",
            "required_components",
            "required_provider_and_distribution",
            "runtime_download_allowed",
            "successor_contract_must_pin_exact_packaging_version",
            "successor_contract_required_before_parser_implementation",
            "tcb_manifest_and_license_required",
            "vendored_copy_required",
        },
    )
    replay = contract["replay_decision_policy"]
    _exact_keys(
        replay,
        {
            "any_hold_or_failure_preserves_all_false_authority",
            "inactive_requires_dist_occurrences_must_remain_in_receipt",
            "root_torch_direct_url_policy",
            "scientific_environment_closure",
            "wheel_internal_direct_url_default_action",
        },
    )
    _exact_keys(
        replay["root_torch_direct_url_policy"],
        {
            "allowed_only_in_frozen_root_requirement_authority",
            "exact_artifact_filename",
            "exact_artifact_sha256",
            "root_direct_url_is_not_wheel_internal_requires_dist_authority",
        },
    )
    _exact_keys(
        replay["scientific_environment_closure"],
        {
            "active_dependency_edge_comparison",
            "active_dependency_must_exist_in_39_wheel_lock",
            "active_locked_version_must_satisfy_specifier",
            "dependency_edge_authority_json_pointer",
            "expected_dependency_edge_count",
            "expected_locked_distribution_count",
            "isolated_sumo_included",
            "tar_archives_included",
            "unexpected_or_missing_edge_action",
        },
    )
    _exact_keys(
        contract["resource_limits"],
        {
            "maximum_extra_fixpoint_activations",
            "maximum_headers_per_metadata",
            "maximum_marker_ast_depth",
            "maximum_marker_ast_nodes",
            "maximum_marker_tokens",
            "maximum_marker_utf8_bytes",
            "maximum_metadata_bytes_per_wheel",
            "maximum_normalized_name_utf8_bytes",
            "maximum_provides_extra_occurrences_per_wheel",
            "maximum_raw_header_field_bytes",
            "maximum_requested_extras_per_requirement",
            "maximum_requires_dist_occurrences_across_40_wheels",
            "maximum_requires_dist_occurrences_per_wheel",
            "maximum_requirement_utf8_bytes",
            "maximum_specifier_utf8_bytes",
            "maximum_url_utf8_bytes",
            "resource_limit_exceeded_action",
        },
    )


def test_exact_42_artifact_partition_and_scientific_edge_domain() -> None:
    contract, _ = _load_contract()
    lock = _portable_lock()
    partition = contract["artifact_domain_partition"]
    scientific = partition["scientific_environment"]
    sumo = partition["isolated_eclipse_sumo"]
    archives = partition["non_wheel_archives"]

    assert partition["total_artifact_count"] == 42
    assert scientific["wheel_count"] == 39
    assert sumo["wheel_count"] == 1
    assert archives["tar_archive_count"] == 2
    assert 39 + 1 + 2 == partition["total_artifact_count"]
    assert partition["partition_sum_must_equal_total"] is True
    assert partition["cross_domain_edge_inference_allowed"] is False
    assert len(lock["distribution_closure"]["records"]) == scientific["wheel_count"]
    assert lock["artifact_bundle_projection"]["artifact_count"] == 42
    assert set(lock["publisher_artifacts"]) == {"cpython", "eclipse_sumo", "uv"}

    edges = lock["distribution_closure"]["resolver_evidence"]["dependency_edges"]
    assert len(edges) == scientific["expected_dependency_edge_count"] == 36
    assert len({(edge["required_by"], edge["dependency"]) for edge in edges}) == 36
    assert all("eclipse-sumo" not in edge.values() for edge in edges)
    assert sumo["dependency_edges_join_scientific_environment"] is False
    closure = contract["replay_decision_policy"]["scientific_environment_closure"]
    assert closure["dependency_edge_authority_json_pointer"] == (
        "/distribution_closure/resolver_evidence/dependency_edges"
    )
    assert closure["expected_locked_distribution_count"] == 39
    assert closure["expected_dependency_edge_count"] == 36
    assert closure["isolated_sumo_included"] is False
    assert closure["tar_archives_included"] is False


def test_input_authority_and_v01_bytes_are_unchanged() -> None:
    contract, _ = _load_contract()
    authority = contract["input_authority"]
    assert authority["portable_runtime_lock_relative_path"] == (
        "configs/environments/common_linux_portable_runtime_lock_v0.2.json"
    )
    assert _sha256(PORTABLE_LOCK_PATH) == authority["portable_runtime_lock_raw_sha256"]
    assert authority["portable_runtime_lock_schema_version"] == _portable_lock()["schema_version"]
    assert authority["artifact_manifest_artifact_count"] == 42
    assert (
        authority["artifact_manifest_canonical_sha256"]
        == (_portable_lock()["artifact_bundle_projection"]["canonical_manifest_sha256"])
    )
    assert _sha256(V01_CONTRACT_PATH) == authority["existing_v0_1_static_contract_raw_sha256"]
    assert _sha256(V01_INSPECTOR_PATH) == authority["existing_v0_1_inspector_raw_sha256"]
    assert authority["v0_1_contract_or_inspector_mutation_required"] is False
    assert authority["bundle_receipt_external_sha256_required_for_production"] is True
    assert authority["bundle_verification_report_external_sha256_required_for_production"] is True
    assert authority["prior_static_inspection_receipt_required_for_production"] is True


def test_marker_target_is_exact_and_unfrozen_or_unknown_variables_fail_safely() -> None:
    contract, _ = _load_contract()
    marker = contract["marker_target_environment"]
    assert marker["target_python_implementation"] == "CPython"
    assert marker["frozen_values"] == {
        "implementation_name": "cpython",
        "implementation_version": "3.11.15",
        "os_name": "posix",
        "platform_machine": "x86_64",
        "platform_python_implementation": "CPython",
        "platform_system": "Linux",
        "python_full_version": "3.11.15",
        "python_version": "3.11",
        "sys_platform": "linux",
    }
    assert marker["unfrozen_values"] == {
        "platform_release": None,
        "platform_version": None,
    }
    assert marker["unfrozen_variable_reference_action"] == "HOLD_BEFORE_EVALUATION"
    allowed = set(marker["allowed_marker_variables"])
    assert set(marker["unfrozen_values"]) <= allowed
    assert "extra" in allowed
    assert "future_new_marker_variable" not in allowed
    assert marker["unknown_marker_variable_action"] == "FAIL_CLOSED"


def test_per_wheel_and_requires_dist_evidence_fields_are_complete() -> None:
    contract, _ = _load_contract()
    metadata = contract["metadata_capture_contract"]
    assert metadata["per_wheel_projection_required_keys"] == [
        "artifact_id",
        "locked_wheel_filename",
        "locked_wheel_sha256",
        "dependency_domain",
        "metadata_member_path",
        "metadata_raw_sha256",
        "metadata_version",
        "name_raw",
        "name_normalized",
        "version_raw",
        "version_canonical",
        "requires_python",
        "provides_extra",
        "requires_dist",
        "decision",
    ]
    required = metadata["requires_dist"]["required_record_keys"]
    assert required == [
        "ordinal",
        "original_header_field_sha256",
        "raw_value",
        "normalized_name",
        "requested_extras",
        "specifier",
        "direct_url",
        "marker_raw",
        "marker_normalized",
        "marker_canonical",
        "marker_absent",
        "marker_variables",
        "activation_contexts",
        "activation",
        "locked_version",
        "locked_version_satisfaction",
        "closure_domain",
        "decision",
    ]
    assert len(required) == len(set(required))
    assert metadata["requires_dist"]["absent_marker_serialization"] == {
        "marker_absent": True,
        "marker_canonical": None,
        "marker_normalized": None,
        "marker_raw": None,
        "marker_variables": [],
    }
    assert metadata["requires_dist"]["silent_occurrence_deduplication_allowed"] is False
    assert metadata["ordered_header_occurrences_must_be_preserved"] is True
    assert metadata["header_unfolding_allowed_only_after_original_hash"] is True
    assert metadata["requires_python"]["target_mismatch_action"] == "FAIL_CLOSED"


def test_sumo_empty_separate_lock_rejects_any_requires_dist_before_activation() -> None:
    contract, _ = _load_contract()
    policy = contract["isolated_sumo_closure_policy"]
    assert policy["artifact_name"] == "eclipse-sumo"
    assert policy["wheel_count"] == 1
    assert policy["current_separate_locked_dependency_count"] == 0
    assert policy["separate_locked_dependencies"] == []
    assert policy["zero_requires_dist_occurrences_required_while_separate_lock_empty"] is True
    assert policy["any_requires_dist_occurrence_action_when_separate_lock_empty"] == (
        "FAIL_CLOSED_BEFORE_MARKER_ACTIVATION"
    )
    assert policy["active_or_inactive_unlocked_requirement_name_action"] == "FAIL_CLOSED"
    assert policy["nonempty_requires_dist_without_separate_exact_lock_action"] == "FAIL_CLOSED"
    assert policy["dependency_edges_may_merge_into_scientific_36_edge_authority"] is False
    assert policy["direct_url_in_wheel_metadata_allowed"] is False


def test_extras_fixpoint_and_direct_url_policies_are_non_ambient_and_fail_closed() -> None:
    contract, _ = _load_contract()
    extras = contract["extras_fixpoint_policy"]
    assert extras["project_requested_optional_extras"] == ["pinn"]
    assert extras["project_optional_extras_are_root_selection_only"] is True
    assert extras["initial_distribution_extra_requests"] == {}
    assert extras["per_distribution_extra_context_isolated"] is True
    assert extras["dependency_requested_extras_propagate_to_target_distribution"] is True
    assert extras["repeat_until_no_new_distribution_extra_activations"] is True
    assert extras["undeclared_or_ambiguous_extra_action"] == "FAIL_CLOSED"

    replay = contract["replay_decision_policy"]
    assert replay["wheel_internal_direct_url_default_action"] == "FAIL_CLOSED"
    torch = replay["root_torch_direct_url_policy"]
    assert torch["allowed_only_in_frozen_root_requirement_authority"] is True
    assert torch["root_direct_url_is_not_wheel_internal_requires_dist_authority"] is True
    assert torch["exact_artifact_filename"] == ("torch-2.6.0+cu118-cp311-cp311-linux_x86_64.whl")
    assert torch["exact_artifact_sha256"] == (
        "3e73419aab6dbcd888a3cc6a00d1f52f5950d918d7289ea6aeae751346613edc"
    )


def test_future_parser_tcb_is_vendored_pypa_packaging_without_ambient_fallback() -> None:
    contract, _ = _load_contract()
    policy = contract["parser_tcb_successor_policy"]
    assert policy["implementation_status"] == "NOT_IMPLEMENTED"
    assert policy["required_provider_and_distribution"] == "PyPA packaging"
    assert policy["required_components"] == [
        "packaging.markers.Marker",
        "packaging.metadata.Metadata",
        "packaging.requirements.Requirement",
        "packaging.specifiers.SpecifierSet",
        "packaging.utils.canonicalize_name",
        "packaging.version.Version",
    ]
    assert policy["metadata_parser_entrypoint"] == (
        "packaging.metadata.Metadata.from_email(data, validate=True)"
    )
    assert policy["vendored_copy_required"] is True
    assert policy["independent_isolated_import_namespace_required"] is True
    assert policy["successor_contract_must_pin_exact_packaging_version"] is True
    assert policy["exact_upstream_source_archive_sha256_required"] is True
    assert policy["exact_vendored_tree_sha256_required"] is True
    assert policy["ambient_packaging_import_fallback_allowed"] is False
    assert policy["ambient_sys_path_search_allowed"] is False
    assert policy["monkeypatch_or_alternate_parser_fallback_allowed"] is False
    assert policy["runtime_download_allowed"] is False


def test_synthetic_and_production_evidence_are_separate_and_non_authorizing() -> None:
    contract, _ = _load_contract()
    assert contract["schema_version"] == "PORTABLE-REQUIRES-DIST-REPLAY-CONTRACT-v0.2"
    assert contract["admission"] == {
        "execution_authorized": False,
        "formal_eligible": False,
        "production_evidence_collected": False,
        "research_execution_authorized": False,
        "status": "DESIGN_ONLY_NON_AUTHORIZING",
    }
    synthetic = contract["evidence_state"]["synthetic"]
    production = contract["evidence_state"]["production"]
    assert synthetic["status"] == "CONTRACT_ONLY_NO_PARSER_EVIDENCE"
    assert synthetic["parser_implementation_present"] is False
    assert synthetic["requirement_and_marker_semantics_exercised"] is False
    assert production["status"] == "NOT_COLLECTED"
    assert production["real_42_artifact_bundle_replayed"] is False
    assert production["isolated_sumo_metadata_replayed"] is False
    assert production["vendored_parser_tcb_verified"] is False
    assert len(contract["blockers"]) == 7
    assert len(contract["blockers"]) == len(set(contract["blockers"]))
    assert all(value is False for value in contract["operation_boundary"].values())


def test_attack_matrix_is_exact_and_resources_are_bounded() -> None:
    contract, _ = _load_contract()
    attacks = contract["attack_negative_test_contract"]
    cases = attacks["required_cases"]
    assert len(cases) == 27
    assert len({case["id"] for case in cases}) == 27
    hold_ids = {case["id"] for case in cases if case["expected_action"] == "HOLD_BEFORE_EVALUATION"}
    assert hold_ids == {
        "UNFROZEN_PLATFORM_RELEASE_REFERENCE",
        "UNFROZEN_PLATFORM_VERSION_REFERENCE",
    }
    assert all(
        case["expected_action"] in {"FAIL_CLOSED", "HOLD_BEFORE_EVALUATION"} for case in cases
    )
    assert {case["id"] for case in cases if case["expected_action"] == "FAIL_CLOSED"} == {
        "ACTIVE_UNLOCKED_DEPENDENCY",
        "AMBIENT_PACKAGING_FALLBACK",
        "DUPLICATE_SINGLE_USE_METADATA_FIELD",
        "EXTRAS_FIXPOINT_NONTERMINATION",
        "LOCKED_VERSION_SPECIFIER_MISMATCH",
        "MALFORMED_MARKER",
        "MALFORMED_REQUIREMENT",
        "MARKER_AST_DEPTH_LIMIT",
        "MARKER_TOKEN_LIMIT",
        "METADATA_SIZE_LIMIT",
        "NON_NFC_PARSED_TEXT",
        "NON_UTF8_METADATA",
        "NORMALIZED_NAME_OR_EXTRA_COLLISION",
        "RAW_HEADER_HASH_OR_ORDINAL_DRIFT",
        "REQUIRES_DIST_COUNT_LIMIT",
        "REQUIRES_DIST_OCCURRENCE_SILENT_DEDUPLICATION",
        "REQUIRES_DIST_VALUE_SIZE_LIMIT",
        "REQUIRES_PYTHON_TARGET_MISMATCH",
        "SCIENTIFIC_EDGE_SET_DRIFT",
        "SCIENTIFIC_EDGE_TO_SUMO_DOMAIN_LEAKAGE",
        "SUMO_NONEMPTY_UNLOCKED_REQUIRES_DIST",
        "TORCH_ROOT_DIRECT_URL_DRIFT",
        "UNDECLARED_EXTRA_REFERENCE",
        "UNKNOWN_MARKER_VARIABLE",
        "WHEEL_INTERNAL_DIRECT_URL",
    }
    assert attacks["all_cases_must_preserve_false_authority"] is True
    assert attacks["successful_negative_case_can_authorize"] is False

    limits = contract["resource_limits"]
    numeric_limits = {key: value for key, value in limits.items() if key.startswith("maximum_")}
    assert len(numeric_limits) == 16
    assert all(type(value) is int and value > 0 for value in numeric_limits.values())
    assert limits["maximum_metadata_bytes_per_wheel"] == 8_388_608
    assert limits["maximum_requires_dist_occurrences_per_wheel"] == 4_096
    assert limits["maximum_requires_dist_occurrences_across_40_wheels"] == 65_536
    assert limits["maximum_marker_tokens"] == 4_096
    assert limits["maximum_marker_ast_nodes"] == 8_192
    assert limits["maximum_marker_ast_depth"] == 64
    assert limits["maximum_extra_fixpoint_activations"] == 10_000
    assert limits["resource_limit_exceeded_action"] == (
        "FAIL_CLOSED_BEFORE_AUTHORITY_OR_CLOSURE_COMPARISON"
    )


def test_document_is_explicitly_internal_and_does_not_claim_parser_or_production_evidence() -> None:
    raw = DOC_PATH.read_bytes()
    assert raw.endswith(b"\n") and not raw.endswith(b"\n\n")
    assert b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8", errors="strict")
    assert unicodedata.normalize("NFC", text) == text
    assert "内部复现与审计档案" in text
    assert "不得进入 Nature 主刊或重点子刊的投稿叙事" in text
    assert "没有实现 requirement/marker 解析器" in text
    assert "production 状态为 `NOT_COLLECTED`" in text
    assert "39 + 1 + 2 = 42" in text
    assert "只适用于当前 SUMO 独立空锁" in text
