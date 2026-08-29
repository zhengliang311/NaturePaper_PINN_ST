from __future__ import annotations

import copy
import itertools
import json
import unicodedata
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs/environments/t2_machine_binding_admission_contract_v0.4.json"
DOC_PATH = ROOT / "docs/reproducibility/t2_machine_binding_admission_v0.4.md"
V03_CONTRACT_PATH = ROOT / "configs/environments/compute_environment_identity_contract_v0.3.json"


class StrictJsonError(ValueError):
    pass


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise StrictJsonError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_float_or_constant(value: str) -> Any:
    raise StrictJsonError(f"JSON float or non-finite number is forbidden: {value}")


def _require_nfc(value: Any) -> None:
    if isinstance(value, str):
        if unicodedata.normalize("NFC", value) != value:
            raise StrictJsonError("JSON string is not NFC")
        return
    if isinstance(value, list):
        for item in value:
            _require_nfc(item)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _require_nfc(key)
            _require_nfc(item)


def _strict_json_bytes(raw: bytes) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf"):
        raise StrictJsonError("UTF-8 BOM is forbidden")
    if b"\r" in raw:
        raise StrictJsonError("only LF newlines are allowed")
    if not raw.endswith(b"\n") or raw.endswith(b"\n\n"):
        raise StrictJsonError("exactly one terminal LF is required")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise StrictJsonError("invalid UTF-8") from exc
    if unicodedata.normalize("NFC", text) != text:
        raise StrictJsonError("JSON source is not NFC")
    value = json.loads(
        text,
        object_pairs_hook=_reject_duplicate_pairs,
        parse_float=_reject_float_or_constant,
        parse_constant=_reject_float_or_constant,
    )
    if not isinstance(value, dict):
        raise StrictJsonError("contract root must be an object")
    _require_nfc(value)
    return value


def _contract() -> dict[str, Any]:
    return _strict_json_bytes(CONTRACT_PATH.read_bytes())


def _v03_contract() -> dict[str, Any]:
    return _strict_json_bytes(V03_CONTRACT_PATH.read_bytes())


def _matching_contrasts(
    contract: dict[str, Any],
    *,
    physical_instance_relation: str,
    changed_axes: set[str],
) -> list[str]:
    policy = contract["contrast_policy"]
    specific_names = [
        "SAME_HOST_REPEAT",
        "SAME_HOST_SUMO_VERSION",
        "CROSS_HOST_COMMON_RUNTIME",
        "CROSS_HOST_HARDWARE_STACK_BUNDLE",
    ]
    specific_matches: list[str] = []
    for name in specific_names:
        rule = policy[name]
        if rule["physical_instance_relation"] != physical_instance_relation:
            continue
        allowed = set(rule["allowed_changed_axes"])
        required = set(rule["required_changed_axes"])
        if required <= changed_axes <= allowed:
            specific_matches.append(name)

    matches = list(specific_matches)
    single = policy["SINGLE_AXIS_FACTOR_SENSITIVITY"]
    if (
        not specific_matches
        and len(changed_axes) == single["exact_changed_axis_count"]
        and changed_axes <= set(single["eligible_changed_axes"])
    ):
        matches.append("SINGLE_AXIS_FACTOR_SENSITIVITY")
    multi = policy["MULTI_AXIS_ROBUSTNESS"]
    if (
        not specific_matches
        and len(changed_axes) >= multi["minimum_changed_axis_count"]
    ):
        matches.append("MULTI_AXIS_ROBUSTNESS")
    return matches


def _runtime_selector_projection_is_valid(
    contract: dict[str, Any],
    *,
    changed_axes: set[str],
    differing_selector_fields: set[str],
) -> bool:
    pairing = contract["cross_role_scientific_pairing_policy"]
    dependencies = {
        field: set(axes)
        for field, axes in pairing["runtime_selector_field_axis_dependencies"].items()
    }
    exclusive = pairing["axis_exclusive_runtime_selector_field_by_axis"]
    required_exclusive = {exclusive[axis] for axis in changed_axes}
    actual_exclusive = differing_selector_fields & set(exclusive.values())
    if actual_exclusive != required_exclusive:
        return False
    return all(
        field in dependencies and bool(dependencies[field] & changed_axes)
        for field in differing_selector_fields
    )


def _core_leaf_instance_ids(contract: dict[str, Any]) -> set[str]:
    catalog = contract["raw_evidence_catalog"]
    instances = {
        f"GLOBAL::{kind}"
        for kind in catalog["core_replay_global_exact_raw_artifacts"]
    }
    instances.update(
        f"{role}::{kind}"
        for role in catalog["role_set"]
        for kind in catalog["per_role_exact_raw_artifacts"]
    )
    return instances


def _assert_artifact_hash_dag(contract: dict[str, Any]) -> None:
    chronology = contract["trust_and_chronology_policy"]
    dag = chronology["artifact_hash_dag"]
    nodes = dag["nodes"]
    assert nodes == [
        "CORE_REPLAY_REPORT",
        "EXTERNAL_MACHINE_BINDING_RELEASE_PIN",
        "FINAL_ADMISSION_ENVELOPE",
    ]
    assert dag["required_topological_order"] == nodes
    assert dag["binding_edge_semantics"] == (
        "FROM_ARTIFACT_RAW_SHA256_IS_BOUND_BY_TO_ARTIFACT"
    )

    edges = {(edge["from"], edge["to"]) for edge in dag["directed_edges"]}
    forbidden = {
        (edge["from"], edge["to"]) for edge in dag["forbidden_directed_edges"]
    }
    assert (
        "FINAL_ADMISSION_ENVELOPE",
        "EXTERNAL_MACHINE_BINDING_RELEASE_PIN",
    ) in forbidden

    remaining = set(nodes)
    emitted: list[str] = []
    while remaining:
        eligible = sorted(
            node
            for node in remaining
            if all(source in emitted for source, target in edges if target == node)
        )
        assert eligible, "artifact hash graph contains a cycle"
        emitted.extend(eligible)
        remaining.difference_update(eligible)
    assert emitted == nodes
    assert edges == {
        ("CORE_REPLAY_REPORT", "EXTERNAL_MACHINE_BINDING_RELEASE_PIN"),
        ("CORE_REPLAY_REPORT", "FINAL_ADMISSION_ENVELOPE"),
        ("EXTERNAL_MACHINE_BINDING_RELEASE_PIN", "FINAL_ADMISSION_ENVELOPE"),
    }
    assert edges.isdisjoint(forbidden)

    raw_catalog = contract["raw_evidence_catalog"]
    assert "EXTERNAL_MACHINE_BINDING_RELEASE_PIN_RAW" not in raw_catalog[
        "core_replay_global_exact_raw_artifacts"
    ]
    assert "EXTERNAL_MACHINE_BINDING_RELEASE_PIN_RAW" in raw_catalog[
        "core_replay_forbidden_raw_artifacts"
    ]
    predecessor_map = {
        node: {source for source, target in edges if target == node} for node in nodes
    }
    assert predecessor_map == {
        "CORE_REPLAY_REPORT": set(),
        "EXTERNAL_MACHINE_BINDING_RELEASE_PIN": {"CORE_REPLAY_REPORT"},
        "FINAL_ADMISSION_ENVELOPE": {
            "CORE_REPLAY_REPORT",
            "EXTERNAL_MACHINE_BINDING_RELEASE_PIN",
        },
    }
    assert set(raw_catalog["external_release_pin_direct_derived_inputs"]) == (
        predecessor_map["EXTERNAL_MACHINE_BINDING_RELEASE_PIN"]
    )
    assert set(raw_catalog["final_admission_envelope_direct_derived_inputs"]) == (
        predecessor_map["FINAL_ADMISSION_ENVELOPE"]
    )

    core_leaves = _core_leaf_instance_ids(contract)
    global_leaves = {
        instance.removeprefix("GLOBAL::")
        for instance in core_leaves
        if instance.startswith("GLOBAL::")
    }
    pin_direct_leaves = set(raw_catalog["external_release_pin_direct_leaf_inputs"])
    assert pin_direct_leaves <= global_leaves
    assert raw_catalog["final_admission_envelope_direct_leaf_inputs"] == []
    direct_leaf_instances = {
        "CORE_REPLAY_REPORT": core_leaves,
        "EXTERNAL_MACHINE_BINDING_RELEASE_PIN": {
            f"GLOBAL::{kind}" for kind in pin_direct_leaves
        },
        "FINAL_ADMISSION_ENVELOPE": set(),
    }
    leaf_ancestors: dict[str, set[str]] = {}
    derived_ancestors: dict[str, set[str]] = {}
    for node in nodes:
        predecessors = predecessor_map[node]
        leaf_ancestors[node] = direct_leaf_instances[node] | set().union(
            *(leaf_ancestors[pred] for pred in predecessors)
        )
        derived_ancestors[node] = predecessors | set().union(
            *(derived_ancestors[pred] for pred in predecessors)
        )
    assert leaf_ancestors["FINAL_ADMISSION_ENVELOPE"] == core_leaves
    assert derived_ancestors["FINAL_ADMISSION_ENVELOPE"] == {
        "CORE_REPLAY_REPORT",
        "EXTERNAL_MACHINE_BINDING_RELEASE_PIN",
    }
    assert raw_catalog["final_envelope_ancestor_leaf_evidence_instance_count"] == len(
        leaf_ancestors["FINAL_ADMISSION_ENVELOPE"]
    )
    assert raw_catalog[
        "final_envelope_ancestor_derived_intermediate_instance_count"
    ] == len(derived_ancestors["FINAL_ADMISSION_ENVELOPE"])
    assert raw_catalog["complete_artifact_graph_instance_count_including_final_envelope"] == (
        len(core_leaves) + len(nodes)
    )

    report = contract["report_policy"]
    assert report["core_replay_report_policy"][
        "release_pin_bytes_or_raw_sha256_field_allowed"
    ] is False
    assert report["external_machine_binding_release_pin_policy"][
        "must_not_bind_final_admission_envelope_bytes_or_raw_sha256"
    ] is True
    assert report["same_release_pin_may_reverse_bind_final_admission_envelope"] is False
    forbidden_self_fields = report[
        "forbidden_exact_raw_self_sha256_field_name_by_artifact"
    ]
    assert forbidden_self_fields == {
        "CORE_REPLAY_REPORT": "core_replay_report_raw_sha256",
        "EXTERNAL_MACHINE_BINDING_RELEASE_PIN": (
            "external_machine_binding_release_pin_raw_sha256"
        ),
        "FINAL_ADMISSION_ENVELOPE": "final_admission_envelope_raw_sha256",
    }
    assert forbidden_self_fields["CORE_REPLAY_REPORT"] not in report[
        "core_replay_report_policy"
    ]["required_derived_sections"]
    assert forbidden_self_fields["EXTERNAL_MACHINE_BINDING_RELEASE_PIN"] not in chronology[
        "post_run_release_pin_must_bind"
    ]
    assert forbidden_self_fields["FINAL_ADMISSION_ENVELOPE"] not in report[
        "final_admission_envelope_policy"
    ]["must_bind"]
    for artifact_policy_name in (
        "core_replay_report_policy",
        "external_machine_binding_release_pin_policy",
        "final_admission_envelope_policy",
    ):
        artifact_policy = report[artifact_policy_name]
        assert artifact_policy["embedded_exact_raw_self_sha256_field_allowed"] is False
        assert artifact_policy[
            "consumer_must_obtain_exact_raw_bytes_and_recompute_raw_sha256"
        ] is True
        assert "self_hash_semantics" not in artifact_policy


def _assert_critical_wiring(contract: dict[str, Any]) -> None:
    chronology = contract["trust_and_chronology_policy"]
    sequence = chronology["externally_signed_event_sequence"]
    assert sequence.index("ROLE_PAIR_SPEC_FROZEN") < sequence.index("ROLE_LAUNCHERS_OBSERVED")
    assert sequence.index("ROLE_LAUNCHERS_OBSERVED") < sequence.index(
        "ROLE_WORKLOADS_STARTED"
    )
    assert sequence.index("ROLE_WORKLOADS_STARTED") < sequence.index(
        "ROLE_WORKLOADS_CLOSED"
    )
    assert sequence.index("ROLE_WORKLOADS_CLOSED") < sequence.index(
        "LOCKED_RESULT_BYTES_FINALIZED"
    )
    assert sequence.index("LOCKED_RESULT_BYTES_FINALIZED") < sequence.index(
        "LOCKED_RESULT_IDENTITY_COMMITTED"
    )
    assert sequence.index("LOCKED_RESULT_IDENTITY_COMMITTED") < sequence.index(
        "LOCKED_RESULT_ACCESS_RELEASED"
    )

    issuer = chronology["issuer_separation_policy"]
    assert issuer[
        "allocation_controller_and_physical_instance_registry_signing_keys_must_differ"
    ] is True
    assert issuer[
        "allocation_controller_and_workload_launcher_signing_keys_must_differ"
    ] is True
    assert issuer[
        "physical_instance_registry_and_workload_launcher_signing_keys_must_differ"
    ] is True

    report_sections = set(
        contract["report_policy"]["core_replay_report_policy"][
            "required_derived_sections"
        ]
    )
    assert {
        "per_role_v03_internal_consistency_evidence_completeness_and_hard_blocker_disposition",
        "cross_role_scientific_binding_and_structured_command_projection_comparison",
        "signed_event_journal_chain_and_clock_results",
    } <= report_sections
    assert "WIRE_SCHEMA_FREEZE_REGISTRY_RAW" in contract["raw_evidence_catalog"][
        "core_replay_global_exact_raw_artifacts"
    ]
    assert "wire_schema_freeze_registry_raw_sha256" in chronology[
        "pre_run_static_trust_root_must_bind"
    ]
    assert "WIRE_SCHEMA_FREEZE_REGISTRY" in chronology["external_trust_root_bootstrap"]
    _assert_artifact_hash_dag(contract)


def test_contract_uses_strict_json_and_rejects_ambiguous_inputs() -> None:
    contract = _contract()
    assert contract["contract_id"].endswith("v0.4.2")
    assert contract["schema_versions"]["contract"] == (
        "T2-MACHINE-BINDING-ADMISSION-CONTRACT-v0.4.2"
    )
    invalid = [
        b'{"x":false,"x":true}\n',
        b'{"x":1.5}\n',
        b'{"x":NaN}\n',
        b'\xef\xbb\xbf{"x":1}\n',
        b'{"x":1}\r\n',
        '{"x":"e\u0301"}\n'.encode(),
    ]
    for raw in invalid:
        with pytest.raises(StrictJsonError):
            _strict_json_bytes(raw)


def test_machine_binding_contract_is_currently_fail_closed() -> None:
    contract = _contract()
    admission = contract["admission_policy"]
    assert admission["authorizes_pinn_training"] is False
    assert admission["authorizes_scientific_inference"] is False
    assert admission["authorizes_sumo_execution"] is False
    assert admission["authorizes_traci_connection"] is False
    assert admission["formal_machine_binding_admission_default"] is False
    current = contract["current_evidence_state"]
    assert current["formal_machine_binding_admission"] is False
    assert current["formal_scientific_run_admission"] is False
    assert current["implementation_status"] == "SPECIFIED_NOT_IMPLEMENTED_FAIL_CLOSED"
    assert current["production_report_available"] is False
    report = contract["report_policy"]
    versions = contract["schema_versions"]
    assert report["artifact_order"] == [
        "CORE_REPLAY_REPORT",
        "EXTERNAL_MACHINE_BINDING_RELEASE_PIN",
        "FINAL_ADMISSION_ENVELOPE",
    ]
    assert report["core_replay_report_policy"]["schema_version"] == versions[
        "expected_core_replay_report"
    ]
    assert report["external_machine_binding_release_pin_policy"][
        "schema_version"
    ] == versions["expected_external_machine_binding_release_pin"]
    assert report["final_admission_envelope_policy"]["schema_version"] == versions[
        "expected_final_admission_envelope"
    ]
    assert report["core_replay_report_policy"][
        "formal_machine_binding_admission_field_allowed"
    ] is False
    assert report["external_machine_binding_release_pin_policy"][
        "must_not_contain_or_derive_formal_machine_binding_admission"
    ] is True
    assert report["final_admission_envelope_policy"][
        "formal_machine_binding_admission_is_derived_only_here"
    ] is True


def test_raw_artifact_instance_arithmetic_and_wire_schemas_remain_unfrozen() -> None:
    contract = _contract()
    catalog = contract["raw_evidence_catalog"]
    global_core = len(catalog["core_replay_global_exact_raw_artifacts"])
    per_role = len(catalog["per_role_exact_raw_artifacts"])
    role_count = len(catalog["role_set"])
    assert (global_core, per_role, role_count) == (11, 11, 2)
    assert catalog["core_replay_global_exact_raw_artifact_instance_count"] == global_core
    assert catalog["per_role_exact_raw_artifact_instance_count"] == per_role
    assert catalog["role_count"] == role_count
    leaf_count = global_core + per_role * role_count
    assert catalog["core_replay_leaf_exact_raw_artifact_instance_count"] == (
        global_core + per_role * role_count
    ) == 33
    dag_nodes = contract["trust_and_chronology_policy"]["artifact_hash_dag"]["nodes"]
    assert catalog["final_envelope_ancestor_leaf_evidence_instance_count"] == leaf_count
    assert catalog["final_envelope_ancestor_derived_intermediate_instance_count"] == (
        len(dag_nodes) - 1
    ) == 2
    assert catalog["final_envelope_instance_count"] == 1
    assert catalog["complete_artifact_graph_instance_count_including_final_envelope"] == (
        leaf_count + len(dag_nodes)
    ) == 36

    wire = contract["wire_schema_freeze_policy"]
    artifact_kinds = (
        set(catalog["core_replay_global_exact_raw_artifacts"])
        | set(catalog["per_role_exact_raw_artifacts"])
        | set(dag_nodes)
    )
    assert wire["artifact_instance_count_is_not_a_distinct_wire_schema_class_count"] is True
    assert wire["artifact_kind_count_requiring_schema_resolution"] == len(artifact_kinds) == 25
    assert wire["core_replay_leaf_artifact_instance_count_requiring_schema_coverage"] == (
        leaf_count
    ) == 33
    assert wire["derived_dag_artifact_instance_count_requiring_schema_coverage"] == (
        len(dag_nodes)
    ) == 3
    assert wire["complete_artifact_graph_instance_count_requiring_schema_coverage"] == (
        leaf_count + len(dag_nodes)
    ) == 36
    assert wire["wire_schema_freeze_registry_is_a_core_leaf_evidence_artifact"] is True
    assert wire["all_required_wire_schemas_frozen"] is False
    assert wire["wire_schema_freeze_registry_available"] is False
    assert wire["wire_schema_paths_raw_sha256_values_and_signatures_currently_available"] is (
        False
    )


def test_contrast_classification_is_exclusive_over_all_axis_subsets() -> None:
    contract = _contract()
    contrasts = contract["contrast_policy"]
    axes = contract["factor_axis_policy"]["axis_order"]
    for relation in ("SAME", "DIFFERENT"):
        for size in range(len(axes) + 1):
            for combination in itertools.combinations(axes, size):
                changed = set(combination)
                matches = _matching_contrasts(
                    contract,
                    physical_instance_relation=relation,
                    changed_axes=changed,
                )
                assert len(matches) == 1

    assert _matching_contrasts(
        contract,
        physical_instance_relation="DIFFERENT",
        changed_axes={"physical_hardware", "firmware_driver"},
    ) == ["CROSS_HOST_HARDWARE_STACK_BUNDLE"]
    for axis in (
        "firmware_driver",
        "os_kernel",
        "interpreter_runtime",
        "scientific_libraries",
        "numerical_policy",
    ):
        assert _matching_contrasts(
            contract,
            physical_instance_relation="SAME",
            changed_axes={axis},
        ) == ["SINGLE_AXIS_FACTOR_SENSITIVITY"]
    assert _matching_contrasts(
        contract,
        physical_instance_relation="SAME",
        changed_axes={"os_kernel", "scientific_libraries"},
    ) == ["MULTI_AXIS_ROBUSTNESS"]
    assert contrasts["classification_priority"][-1] == "MULTI_AXIS_ROBUSTNESS"
    assert contrasts["derived_evidence_must_match_exactly_one_contrast_after_exclusions"] is True
    assert contrasts[
        "all_zero_one_or_multi_axis_comparisons_must_resolve_to_exactly_one_contrast_after_priority_and_exclusions"
    ] is True


def test_scientific_pairing_and_command_projection_are_verifier_derived() -> None:
    contract = _contract()
    pairing = contract["cross_role_scientific_pairing_policy"]
    assert pairing["scientific_workload_bytes_may_differ_between_roles"] is False
    assert pairing["non_executable_command_arguments_must_be_exactly_equal"] is True
    assert pairing["non_runtime_environment_bindings_must_be_exactly_equal"] is True
    assert pairing["caller_supplied_argument_or_environment_classification_is_authoritative"] is (
        False
    )
    assert pairing[
        "structured_projection_is_derived_by_verifier_from_exact_argv_and_environment"
    ] is True
    assert pairing["shell_command_string_instead_of_exact_argv"] == "FORBIDDEN"
    assert pairing["command_manifest_schema_version"] == (
        "T2-STRUCTURED-SUMO-COMMAND-MANIFEST-v0.4"
    )
    assert set(pairing["runtime_selector_fields_allowed_to_differ"]) == set(
        pairing["runtime_selector_field_axis_dependencies"]
    )
    assert set(pairing["axis_exclusive_runtime_selector_field_by_axis"]) == set(
        contract["factor_axis_policy"]["axis_order"]
    )
    selector_scenarios = [
        ({"os_kernel"}, {"os_kernel_registry_record_id"}),
        (
            {"interpreter_runtime"},
            {
                "interpreter_runtime_registry_record_id",
                "portable_runtime_lock_registry_record_id",
            },
        ),
        (
            {"scientific_libraries"},
            {
                "scientific_libraries_registry_record_id",
                "portable_runtime_lock_registry_record_id",
            },
        ),
        ({"numerical_policy"}, {"numerical_policy_registry_record_id"}),
        (
            {"os_kernel", "scientific_libraries", "numerical_policy"},
            {
                "os_kernel_registry_record_id",
                "scientific_libraries_registry_record_id",
                "numerical_policy_registry_record_id",
                "portable_runtime_lock_registry_record_id",
            },
        ),
    ]
    for changed_axes, differing_fields in selector_scenarios:
        assert _runtime_selector_projection_is_valid(
            contract,
            changed_axes=changed_axes,
            differing_selector_fields=differing_fields,
        )
    assert not _runtime_selector_projection_is_valid(
        contract,
        changed_axes={"os_kernel"},
        differing_selector_fields={"scientific_libraries_registry_record_id"},
    )
    assert not _runtime_selector_projection_is_valid(
        contract,
        changed_axes={"scientific_libraries"},
        differing_selector_fields=set(),
    )
    assert {
        "road_network_raw_sha256",
        "traffic_demand_raw_sha256",
        "extreme_event_specification_raw_sha256",
        "signal_control_method_and_configuration_raw_sha256",
        "random_seed_and_rng_roster_raw_sha256",
        "fixed_work_budget_specification_raw_sha256",
        "start_step_terminal_time_grid",
    }.issubset(pairing["exact_equal_scientific_bindings"])
    assert any(
        condition.startswith("CROSS_ROLE_SCIENTIFIC_BINDINGS")
        for condition in contract["formal_success_conditions"]
    )


def test_os_interpreter_pytorch_scientific_and_numerical_axes_are_explicit() -> None:
    contract = _contract()
    component_axes = contract["factor_axis_policy"][
        "named_component_axis_classification"
    ]
    assert component_axes == {
        "cpython_executable_build_abi_and_loaded_runtime_closure": "interpreter_runtime",
        "cuda_or_accelerator_driver_and_firmware_identity": "firmware_driver",
        "operating_system_distribution_build_and_kernel_identity": "os_kernel",
        "pytorch_build_abi_compiler_flags_and_loaded_scientific_dependency_closure": (
            "scientific_libraries"
        ),
        "precision_determinism_threading_backend_and_reduction_policy": (
            "numerical_policy"
        ),
    }
    for axis in set(component_axes.values()):
        assert _matching_contrasts(
            contract,
            physical_instance_relation="SAME",
            changed_axes={axis},
        ) == ["SINGLE_AXIS_FACTOR_SENSITIVITY"]


def test_runtime_lock_registries_pin_exact_build_variants() -> None:
    contract = _contract()
    portable = contract["portable_runtime_host_completion_policy"]
    assert portable["current_runtime_lock_registry_available"] is False
    assert portable["unsupported_platform_or_runtime_tuple_action"] == "FAIL_CLOSED"
    assert portable["role_may_bind_different_externally_frozen_lock_records"] is True
    assert portable["role_lock_selection_key"][-1] == "runtime_variant_id"
    assert portable["selection_tuple_must_resolve_to_exactly_one_active_registry_record"] is True
    assert any(
        "sumo_semantic_version_build_id_source_commit" in field
        for field in portable["runtime_lock_registry_record_must_bind"]
    )

    server = contract["server_runtime_lock_registry_policy"]
    assert server["current_registry_available"] is False
    assert server["pair_spec_must_preselect_exact_record_id_and_raw_sha256_for_each_role"] is (
        True
    )
    assert server["selection_tuple_must_resolve_to_exactly_one_active_registry_record"] is True
    assert server["unsupported_or_ambiguous_record_action"] == "FAIL_CLOSED"


def test_chronology_static_dynamic_and_release_authorities_are_separated() -> None:
    contract = _contract()
    _assert_critical_wiring(contract)
    chronology = contract["trust_and_chronology_policy"]
    assert chronology["dynamic_run_artifacts_are_prehashed_in_pre_run_static_trust_root"] is (
        False
    )
    assert chronology["journal_gap_duplicate_fork_or_nonzero_loss_counter_action"] == (
        "FAIL_CLOSED"
    )
    assert {
        "journal_id_gapless_sequence_number_and_previous_entry_raw_sha256",
        "signed_time_domain_clock_source_and_uncertainty_interval",
        "issuer_key_id_signature_and_registry_validity_evidence",
    } <= set(chronology["journal_entries_must_bind"])
    assert {
        "role_pair_spec_raw_sha256",
        "trusted_machine_evidence_issuer_registry_raw_sha256",
        "portable_runtime_lock_registry_raw_sha256",
        "wire_schema_freeze_registry_raw_sha256",
    } <= set(chronology["pre_run_static_trust_root_must_bind"])
    assert {
        "final_signed_event_journal_raw_sha256",
        "core_replay_report_raw_sha256",
    } <= set(chronology["post_run_release_pin_must_bind"])
    assert "final_admission_envelope_raw_sha256" not in chronology[
        "post_run_release_pin_must_bind"
    ]
    assert chronology[
        "post_run_release_pin_cannot_redefine_pre_run_contract_keys_registries_or_pair_spec"
    ] is True
    assert chronology["issuer_separation_policy"][
        "event_journal_signing_key_must_differ_from_all_workload_launcher_signing_keys"
    ] is True
    _assert_artifact_hash_dag(contract)

    time = contract["time_semantics_policy"]
    assert time["cross_machine_monotonic_values_are_directly_comparable"] is False
    assert time["time_domain_or_uncertainty_missing_action"] == "FAIL_CLOSED"
    assert time["verified_order_requires_nonoverlapping_uncertainty_intervals"] is True


def test_future_result_sensitivity_requires_external_final_envelope_hashing() -> None:
    contract = _contract()
    policy = contract["future_result_sensitivity_inference_policy"]
    assert policy["current_result_sensitivity_inference_authorized"] is False
    assert policy["final_admission_envelope_is_execution_or_scientific_inference_authority"] is (
        False
    )
    assert policy["formal_final_admission_envelope_exact_raw_bytes_are_a_mandatory_input"] is (
        True
    )
    assert policy[
        "inference_consumer_must_recompute_final_admission_envelope_raw_sha256_from_complete_exact_bytes"
    ] is True
    final = contract["report_policy"]["final_admission_envelope_policy"]
    assert final["authorizes_result_sensitivity_inference"] is False
    assert final["authorizes_scientific_inference"] is False
    assert final["authorizes_sumo_execution"] is False
    assert final["authorizes_traci_connection"] is False
    assert any(
        condition.startswith("ANY_FUTURE_RESULT_SENSITIVITY_INFERENCE_CONSUMES")
        for condition in contract["formal_success_conditions"]
    )


def test_v03_reason_partition_matches_authoritative_upstream_contract() -> None:
    contract = _contract()
    upstream = _v03_contract()["formal_admission_policy"]["hard_blockers"]
    policy = contract["upstream_v03_reason_code_policy"]
    supplementable = set(
        policy["machine_binding_hard_blockers_supplementable_only_by_named_v04_evidence"]
    )
    scientific = set(policy["non_machine_scientific_hard_blockers_retained_without_promotion"])
    assert supplementable.isdisjoint(scientific)
    assert supplementable | scientific == set(upstream)
    assert policy["internal_consistency_must_be_true"] is True
    assert policy["internal_consistency_reason_codes_must_be_empty"] is True
    assert policy["evidence_completeness_reason_codes_must_be_empty"] is True
    assert policy["unknown_or_unclassified_reason_code_action"] == (
        "BLOCK_MACHINE_BINDING_ADMISSION"
    )
    assert policy[
        "non_machine_scientific_hard_blockers_continue_to_block_formal_scientific_run_admission"
    ] is True


def test_instance_commitment_process_lifecycle_and_resources_are_closed() -> None:
    contract = _contract()
    instance = contract["physical_instance_policy"]
    assert instance["active_registry_records_are_globally_injective_over_anchor_combinations"] is (
        True
    )
    assert instance["anchor_commitment_domain"] == (
        "T2-PHYSICAL-INSTANCE-ANCHOR-COMMITMENT-v0.4"
    )
    assert instance["anchor_preimage_format_is_kind_specific_canonical_and_placeholder_free"] is (
        True
    )
    assert instance[
        "same_physical_instance_may_have_two_overlapping_active_registry_record_ids"
    ] is False
    assert instance["registry_conflict_rules"]["unknown_or_null_anchor"] == "FAIL_CLOSED"

    allocation = contract["identity_and_allocation_policy"]
    bindings = set(allocation["allocation_proof_must_bind"])
    assert {
        "complete_python_launcher_sumo_and_descendant_process_tree_with_parent_child_edges",
        "traci_endpoint_ownership_and_python_sumo_process_pairing",
        "trusted_process_lifecycle_event_stream_raw_sha256",
        "process_lifecycle_gap_loss_and_overflow_counters",
    } <= bindings
    assert allocation[
        "complete_process_tree_requires_continuous_exec_exit_and_cgroup_membership_observation"
    ] is True
    assert allocation["point_in_time_process_snapshot_is_complete_process_tree_evidence"] is False
    assert allocation[
        "process_lifecycle_event_sequence_must_be_gapless_and_loss_counters_zero"
    ] is True
    assert (
        "TRUSTED_PROCESS_LIFECYCLE_EVENT_STREAM_RAW"
        in contract["raw_evidence_catalog"]["per_role_exact_raw_artifacts"]
    )

    limits = contract["resource_limits"]
    assert limits["compressed_or_archive_evidence_input_allowed"] is False
    assert limits["maximum_canonical_json_aggregate_nodes_per_artifact"] >= limits[
        "maximum_canonical_json_array_items_per_array"
    ]
    assert limits["maximum_canonical_json_aggregate_nodes_per_artifact"] >= limits[
        "maximum_canonical_json_object_members_per_object"
    ]
    assert "maximum_canonical_json_member_count_per_artifact" not in limits
    assert limits["maximum_total_evidence_bytes"] > 2 * limits[
        "maximum_per_role_evidence_bytes"
    ]
    assert limits["oversize_or_resource_limit_violation_action"] == "FAIL_BEFORE_PARSE"


def test_negative_mutations_break_critical_contract_wiring() -> None:
    contract = _contract()
    mutations: list[dict[str, Any]] = []

    missing_start = copy.deepcopy(contract)
    missing_start["trust_and_chronology_policy"]["externally_signed_event_sequence"].remove(
        "ROLE_WORKLOADS_STARTED"
    )
    mutations.append(missing_start)

    shared_registry_allocation_key = copy.deepcopy(contract)
    shared_registry_allocation_key["trust_and_chronology_policy"]["issuer_separation_policy"][
        "allocation_controller_and_physical_instance_registry_signing_keys_must_differ"
    ] = False
    mutations.append(shared_registry_allocation_key)

    missing_pairing_report = copy.deepcopy(contract)
    missing_pairing_report["report_policy"]["core_replay_report_policy"][
        "required_derived_sections"
    ].remove(
        "cross_role_scientific_binding_and_structured_command_projection_comparison"
    )
    mutations.append(missing_pairing_report)

    untrusted_wire_schema_registry = copy.deepcopy(contract)
    untrusted_wire_schema_registry["trust_and_chronology_policy"][
        "pre_run_static_trust_root_must_bind"
    ].remove("wire_schema_freeze_registry_raw_sha256")
    mutations.append(untrusted_wire_schema_registry)

    incomplete_final_dependencies = copy.deepcopy(contract)
    incomplete_final_dependencies["raw_evidence_catalog"][
        "final_admission_envelope_direct_derived_inputs"
    ].remove("CORE_REPLAY_REPORT")
    mutations.append(incomplete_final_dependencies)

    embedded_core_self_hash = copy.deepcopy(contract)
    embedded_core_self_hash["report_policy"]["core_replay_report_policy"][
        "embedded_exact_raw_self_sha256_field_allowed"
    ] = True
    mutations.append(embedded_core_self_hash)

    for mutation in mutations:
        with pytest.raises((AssertionError, ValueError)):
            _assert_critical_wiring(mutation)


def test_reverse_release_pin_binding_mutation_is_rejected_as_a_cycle() -> None:
    mutation = copy.deepcopy(_contract())
    mutation["trust_and_chronology_policy"]["artifact_hash_dag"][
        "directed_edges"
    ].append(
        {
            "from": "FINAL_ADMISSION_ENVELOPE",
            "to": "EXTERNAL_MACHINE_BINDING_RELEASE_PIN",
        }
    )
    with pytest.raises(AssertionError):
        _assert_artifact_hash_dag(mutation)


def test_reproducibility_document_matches_contract_boundary() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")
    assert "non-submission reproducibility archive" in text
    assert "T2-STRUCTURED-SUMO-COMMAND-MANIFEST-v0.4" in text
    assert "post-run external release pin" in text
    assert "CORE_REPLAY_REPORT" in text
    assert "EXTERNAL_MACHINE_BINDING_RELEASE_PIN" in text
    assert "FINAL_ADMISSION_ENVELOPE" in text
    assert "11 + 2 x 11 = 33" in text
    assert "33 + 2 + 1 = 36" in text
    assert "never reverse-binds the final-envelope hash" in text
    assert "wire-schema freeze registry" in text
    assert "None of the three DAG artifacts embeds its own exact-raw SHA-256" in text
    assert "signed lifecycle stream" in text
    assert "pairwise-distinct signing keys" in text
    assert "runtime-variant id" in text
    assert "SINGLE_AXIS_FACTOR_SENSITIVITY" in text
    assert "PyTorch build" in text
    assert "Any future result-sensitivity analysis must consume" in text
    assert "formal_machine_binding_admission = false" in text
    assert "authorizes_sumo_execution = false" in text
