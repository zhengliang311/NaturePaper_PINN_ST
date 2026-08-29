from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs/environments/t2_machine_binding_phase1_contract_v0.5.json"
DOC_PATH = ROOT / "docs/reproducibility/t2_machine_binding_phase1_v0.5.md"


class Phase1ContractError(ValueError):
    pass


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise Phase1ContractError(f"duplicate JSON key: {key}")
        value[key] = item
    return value


def _reject_float_or_constant(value: str) -> None:
    raise Phase1ContractError(f"non-integer JSON number is forbidden: {value}")


def _assert_nfc(value: Any) -> None:
    if type(value) is str:
        assert unicodedata.normalize("NFC", value) == value
    elif type(value) is list:
        for item in value:
            _assert_nfc(item)
    elif type(value) is dict:
        for key, item in value.items():
            _assert_nfc(key)
            _assert_nfc(item)


def _contract() -> dict[str, Any]:
    raw = CONTRACT_PATH.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw
    assert raw.endswith(b"\n") and not raw.endswith(b"\n\n")
    value = json.loads(
        raw.decode("utf-8", errors="strict"),
        object_pairs_hook=_unique_object,
        parse_float=_reject_float_or_constant,
        parse_constant=_reject_float_or_constant,
    )
    assert type(value) is dict
    _assert_nfc(value)
    return value


def _walk(value: Any, path: tuple[str, ...] = ()) -> list[tuple[tuple[str, ...], Any]]:
    records = [(path, value)]
    if type(value) is dict:
        for key, item in value.items():
            records.extend(_walk(item, (*path, key)))
    elif type(value) is list:
        for index, item in enumerate(value):
            records.extend(_walk(item, (*path, str(index))))
    return records


def test_phase1_contract_has_exact_top_level_identity_and_fail_closed_state() -> None:
    contract = _contract()
    assert set(contract) == {
        "admission_policy",
        "alias_preflight_policy",
        "canonicalization_policy",
        "contract_id",
        "current_evidence_state",
        "domain_scope",
        "phase_1_scope",
        "report_policy",
        "resource_limits",
        "schema_version",
        "status",
        "upstream_compatibility",
    }
    assert contract["contract_id"] == ("t2-urban-road-traffic-machine-binding-phase1-v0.5.0")
    assert contract["schema_version"] == ("T2-MACHINE-BINDING-PHASE1-CONTRACT-v0.5.0")
    assert contract["status"] == (
        "LOCAL_STATIC_WIRE_AND_ALIAS_PREFLIGHT_IMPLEMENTED_NON_AUTHORIZING"
    )
    assert contract["current_evidence_state"] == {
        "alias_preflight_execution_state": "NOT_RUN",
        "external_trust_root_state": "UNAVAILABLE_NOT_IMPLEMENTED",
        "formal_machine_binding_admission": False,
        "formal_scientific_run_admission": False,
        "implementation_status": (
            "LOCAL_STATIC_WIRE_AND_ALIAS_PREFLIGHT_IMPLEMENTED_NON_AUTHORIZING"
        ),
        "physical_instance_registry_state": "UNAVAILABLE_NOT_FROZEN",
        "production_machine_evidence_state": "NOT_COLLECTED",
        "production_wire_schema_registry_state": "UNAVAILABLE_NOT_FROZEN",
        "synthetic_validation_state": "PASSED_LOCAL_SYNTHETIC_NONAUTHORIZING",
    }


def test_every_authority_or_formal_admission_field_is_exact_false() -> None:
    contract = _contract()
    admission = contract["admission_policy"]
    assert set(admission) == {
        "alias_preflight_is_machine_identity",
        "authorizes_pinn_training",
        "authorizes_remote_dispatch",
        "authorizes_scientific_inference",
        "authorizes_sumo_execution",
        "authorizes_traci_connection",
        "caller_boolean_or_digest_is_authority",
        "external_trust_established",
        "formal_machine_binding_admission",
        "formal_scientific_run_admission",
        "physical_instance_binding_established",
        "runtime_variant_binding_established",
    }
    assert all(type(value) is bool and value is False for value in admission.values())
    for path, value in _walk(contract):
        if path and (
            path[-1].startswith("authorizes_")
            or path[-1]
            in {
                "formal_machine_binding_admission",
                "formal_scientific_run_admission",
            }
            or path[-1].endswith("_is_authority")
            or path[-1].endswith("_established")
        ):
            assert type(value) is bool and value is False, ".".join(path)


def test_phase1_cannot_claim_v04_production_schema_or_graph_coverage() -> None:
    scope = _contract()["phase_1_scope"]
    assert scope["production_artifact_kind_schema_coverage_count"] == 0
    assert scope["v0_4_required_production_artifact_kind_count"] == 25
    assert scope["v0_4_required_graph_instance_count"] == 36
    assert scope["claims_complete_wire_schema_registry"] is False
    expected_local_capabilities = {
        "BOUNDED_EXACT_RAW_BYTE_CANONICAL_JSON_PRIMITIVE",
        "FIXED_NON_AUTHORIZING_DIAGNOSTIC_REPORT",
        "LOCAL_NONCONNECTING_ALIAS_MAP_STATIC_PREFLIGHT",
        "PARSER_BOOTSTRAP_CLOSED_RECORD_STATIC_VALIDATION",
    }
    assert set(scope["implemented_local_capabilities"]) == expected_local_capabilities
    assert set(scope["specified_local_capabilities"]) == expected_local_capabilities
    exclusions = set(scope["excluded_capabilities"])
    assert {
        "EXTERNAL_TRUST_ROOT_LOADING",
        "PHYSICAL_INSTANCE_AUTHENTICATION",
        "V03_PRE_WORKLOAD_POST_REPLAY",
        "SERVER_CONNECTION",
        "REMOTE_COMMAND_EXECUTION",
        "SUMO_OR_TRACI_EXECUTION",
        "PINN_TRAINING",
        "SCIENTIFIC_RESULT_INFERENCE",
    } <= exclusions


def test_exact_wire_resource_profile_is_frozen_without_bool_aliases() -> None:
    limits = _contract()["resource_limits"]
    expected = {
        "maximum_artifact_bytes": 1_048_576,
        "maximum_canonical_json_aggregate_nodes_including_object_keys": 100_000,
        "maximum_canonical_json_array_items_per_array": 4_096,
        "maximum_canonical_json_depth": 32,
        "maximum_canonical_json_integer_absolute_value": 9_223_372_036_854_775_807,
        "maximum_canonical_json_object_members_per_object": 1_024,
        "maximum_canonical_json_string_or_key_utf8_bytes": 65_536,
        "oversize_action": "FAIL_BEFORE_DECODE_OR_PARSE",
    }
    assert limits == expected
    for key, value in limits.items():
        if key.startswith("maximum_"):
            assert type(value) is int and value > 0


def test_parser_and_alias_boundaries_exclude_dispatch_and_caller_authority() -> None:
    contract = _contract()
    canonical = contract["canonicalization_policy"]
    assert canonical["accepted_public_parser_input_exact_type"] == "bytes"
    assert canonical["hash_must_complete_before_utf8_decode_or_json_parse"] is True
    assert canonical["canonical_reencode_must_equal_input_bytes"] is True
    assert canonical["caller_expected_digest_key_status_or_preparsed_mapping_accepted"] is False
    assert canonical["file_or_path_ingestion_by_public_parser"] is False
    assert canonical["wire_parser_establishes_authentication_or_authority"] is False

    alias = contract["alias_preflight_policy"]
    assert alias["alias_is_a_non_authoritative_deployment_label"] is True
    assert alias["arbitrary_callback_or_dispatch_api_allowed"] is False
    assert alias["connection_attempt_allowed"] is False
    assert alias["local_command_or_process_execution_allowed_by_library_api"] is False
    assert alias["remote_command_or_workload_execution_allowed"] is False
    assert alias["credential_or_endpoint_material_allowed_in_deployment_map"] is False
    assert alias["preflight_failure_action"] == "NOT_RUN_FAIL_CLOSED_NON_AUTHORIZING"


def test_diagnostic_always_retains_global_non_authority_reason_codes() -> None:
    report = _contract()["report_policy"]
    reasons = report["required_persistent_reason_codes"]
    assert reasons == sorted(set(reasons))
    assert reasons == [
        "EXTERNAL_TRUST_ROOT_UNAVAILABLE",
        "FINAL_MACHINE_BINDING_ENVELOPE_UNAVAILABLE",
        "FORMAL_SCIENTIFIC_EXECUTION_NOT_AUTHORIZED",
        "PHYSICAL_INSTANCE_BINDING_UNESTABLISHED",
        "PRODUCTION_WIRE_SCHEMA_REGISTRY_UNAVAILABLE",
        "SIGNED_ALLOCATION_LAUNCHER_LIFECYCLE_EVIDENCE_UNAVAILABLE",
        "V03_TRIPLET_REPLAY_NOT_PERFORMED",
    ]
    assert report["formal_authority_fields_are_fixed_false"] is True
    assert report["queried_alias_or_raw_input_bytes_may_be_echoed"] is False
    assert (
        report[
            "declared_opaque_physical_and_runtime_record_ids_may_be_returned_as_non_authoritative_labels"
        ]
        is True
    )


def test_upstream_contracts_and_test_only_signatures_are_not_promoted() -> None:
    compatibility = _contract()["upstream_compatibility"]
    assert compatibility == {
        "compute_environment_v0_3_contract_is_modified_or_promoted": False,
        "machine_binding_v0_4_contract_is_modified_or_promoted": False,
        "production_reuse_requires_v0_5_exact_raw_wrapper_and_external_expected_hashes": True,
        "test_only_signed_journal_may_be_imported_by_production_code": False,
        "v0_3_pair_self_hash_or_caller_report_is_authentication": False,
    }


@pytest.mark.parametrize(
    "phrase",
    [
        "Internal reproducibility record only",
        "urban road transportation network",
        "not manuscript or",
        "production wire-schema coverage is exactly 0 of the 25",
        "complete evidence graph coverage is 0 of 36",
        "does not implement or claim",
        "Machine runs and seeds never create additional",
    ],
)
def test_audit_document_keeps_non_submission_and_non_authority_boundary(
    phrase: str,
) -> None:
    text = " ".join(DOC_PATH.read_text(encoding="utf-8").split()).replace(" > ", " ")
    assert phrase.casefold() in text.casefold()
