from __future__ import annotations

import hashlib
import inspect
import json
from collections import Counter
from dataclasses import fields
from types import MappingProxyType

import pytest

from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound_execution
from cascade_pinn.mechanisms import m_core_v02_execution_attempt as execution_attempt
from cascade_pinn.mechanisms import m_core_v02_raw_response_pairing as raw_pairing
from cascade_pinn.mechanisms import m_core_v02_result_blind_dispatch as subject

EXPECTED_BLOCK_COUNTS = (73, 73, 73, 73, 74, 73, 72, 74)
EXPECTED_SEMANTIC_COUNTS = (3357, 3348, 3339, 3312, 3348, 3375, 3321, 3357)
EXPECTED_G3_SELECTED_COUNTS = (99, 117, 108, 108, 90, 117, 117, 99)
EXPECTED_PRIMARY_COUNTS = (3339, 3330, 3321, 3294, 3330, 3357, 3303, 3339)
EXPECTED_DISPATCHED_COUNTS = (5481, 5481, 5481, 5508, 5508, 5481, 5481, 5481)
EXPECTED_ASSIGNMENT_SHA256 = "95adf0c0d2fe268f59ca913bc462cdfd4d024ff510d4bdec21dff81ba0906bb9"
EXPECTED_INITIAL_ASSIGNMENT_SHA256 = (
    "454ae67048bf47a162f4438a4a0bb08e1205baeb1cfccc85f463bcdff853f6fa"
)
EXPECTED_G3_COMPATIBILITY_SHA256 = (
    "fa8030647a0a77fd78d892fd21b77f7bf1dddcbb3a9feb6abe01e17e519e7015"
)
EXPECTED_SENTINEL_PARENT_SHA256 = "725a7e1700d2cdb97c2436c346ac0d993197fc775e7038c7ff8e3fd7f14ec7a1"
EXPECTED_SENTINEL_SEMANTIC_SHA256 = (
    "11decf363337148014ea0f20ccde572b65686a5442dbe7e5723d75af57c4193e"
)


@pytest.fixture(scope="module")
def universe() -> subject._ValidatedUniverse:
    return subject._load_validated_universe()


@pytest.fixture(scope="module")
def logical_plan() -> subject.MCoreV02ResultBlindLogicalPlan:
    return subject.construct_m_core_v02_result_blind_logical_plan()


def _target(
    index: int,
    *,
    host_role: str | None = None,
    runtime: str | None = None,
    runtime_sha256: str | None = None,
    dependency_sha256: str = "a" * 64,
    host_receipt_sha256: str | None = None,
    thread_environment_id: str | None = None,
    scheduled_repeat_id: str | None = None,
    admission_receipt_sha256: str | None = None,
):
    digit = f"{(index % 15) + 1:x}"
    return subject.construct_m_core_v02_admitted_host_runtime_identity(
        implementation_id="M_CORE_V02_LOCAL_TRAFFIC_SOFTWARE",
        source_snapshot_id="M_CORE_V02_SOURCE_SNAPSHOT",
        source_archive_sha256="1" * 64,
        host_role=host_role or f"CPU_HOST_{index}",
        runtime_stack_id=runtime or f"CPYTHON_STACK_{index}",
        runtime_stack_sha256=runtime_sha256 or digit * 64,
        dependency_closure_manifest_sha256=dependency_sha256,
        host_identity_receipt_sha256=host_receipt_sha256 or digit * 64,
        thread_environment_id=thread_environment_id or f"THREADS_{index}",
        scheduled_repeat_id=scheduled_repeat_id or f"REPEAT_{index}",
        admission_receipt_sha256=admission_receipt_sha256 or digit * 64,
    )


@pytest.fixture(scope="module")
def targets():
    return tuple(_target(index) for index in range(8))


@pytest.fixture(scope="module")
def placement_eight(logical_plan, targets):
    return subject.construct_m_core_v02_result_blind_placement_plan(
        logical_plan, admitted_targets=targets
    )


def _canonical_sha256(value: object) -> str:
    return hashlib.sha256(
        subject.canonical_m_core_v02_result_blind_dispatch_bytes(value)
    ).hexdigest()


def _unsafe_replace(instance: object, **changes: object) -> object:
    replacement = object.__new__(type(instance))
    for field in fields(instance):
        object.__setattr__(
            replacement,
            field.name,
            changes.get(field.name, getattr(instance, field.name)),
        )
    return replacement


def _resign_target_placement(
    placement: subject.MCoreV02TargetPlacement, **changes: object
) -> subject.MCoreV02TargetPlacement:
    provisional = _unsafe_replace(placement, **changes, content_sha256="0" * 64)
    digest = hashlib.sha256(
        subject._canonical_bytes(subject._target_placement_payload(provisional))
    ).hexdigest()
    return subject.MCoreV02TargetPlacement(
        **{
            field.name: (
                digest if field.name == "content_sha256" else getattr(provisional, field.name)
            )
            for field in fields(subject.MCoreV02TargetPlacement)
        }
    )


def _unsafe_resign_target_placement(
    placement: subject.MCoreV02TargetPlacement, **changes: object
) -> subject.MCoreV02TargetPlacement:
    provisional = _unsafe_replace(placement, **changes, content_sha256="0" * 64)
    digest = hashlib.sha256(
        subject._canonical_bytes(subject._target_placement_payload(provisional))
    ).hexdigest()
    return _unsafe_replace(provisional, content_sha256=digest)


def _resign_placement_plan(
    plan: subject.MCoreV02ResultBlindPlacementPlan,
    **changes: object,
) -> subject.MCoreV02ResultBlindPlacementPlan:
    provisional = _unsafe_replace(plan, **changes, content_sha256="0" * 64)
    digest = hashlib.sha256(
        subject._canonical_bytes(subject._placement_plan_payload(provisional))
    ).hexdigest()
    return subject.MCoreV02ResultBlindPlacementPlan(
        **{
            field.name: (
                digest if field.name == "content_sha256" else getattr(provisional, field.name)
            )
            for field in fields(subject.MCoreV02ResultBlindPlacementPlan)
        }
    )


def _unsafe_resign_placement_plan(
    plan: subject.MCoreV02ResultBlindPlacementPlan,
    **changes: object,
) -> subject.MCoreV02ResultBlindPlacementPlan:
    provisional = _unsafe_replace(plan, **changes, content_sha256="0" * 64)
    digest = hashlib.sha256(
        subject._canonical_bytes(subject._placement_plan_payload(provisional))
    ).hexdigest()
    return _unsafe_replace(provisional, content_sha256=digest)


def _independent_reference_map(universe: subject._ValidatedUniverse) -> dict[str, str]:
    result: dict[str, str] = {}
    for pair in universe.pairing_catalog.raw_pair_plans:
        suffix = (
            f"::RESTRICTION::{pair.restriction_structure_id}::OPERATING::{pair.operating_point_id}"
        )
        perturbed = f"SCIENTIFIC::{pair.perturbed_execution_unit_id}{suffix}"
        reference = f"SCIENTIFIC::{pair.reference_execution_unit_id}{suffix}"
        assert result.setdefault(perturbed, reference) == reference
    return result


def test_contract_is_byte_bound_deep_frozen_and_formal_research_held() -> None:
    contract = subject.load_m_core_v02_result_blind_dispatch_contract()
    raw = contract.path.read_bytes()
    decoded = json.loads(raw)
    assert contract.sha256 == hashlib.sha256(raw).hexdigest()
    assert contract.canonical_sha256 == _canonical_sha256(decoded)
    assert contract.sha256 == subject.M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256
    assert (
        contract.canonical_sha256
        == subject.M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_CANONICAL_SHA256
    )
    assert contract.document["status"] == subject.M_CORE_V02_RESULT_BLIND_DISPATCH_STATUS
    assert contract.document["claim_boundary"]["formal_research_execution_allowed"] is False
    with pytest.raises(TypeError):
        contract.document["status"] = "AUTHORISED"
    with pytest.raises(subject.MCoreV02FormalResearchDispatchHeld):
        subject.assert_m_core_v02_formal_research_dispatch_held()


def test_configuration_freezes_evidence_and_exact_upstream_raw_pair_fields() -> None:
    document = subject.load_m_core_v02_result_blind_dispatch_contract().document
    dependencies = document["dependency_binding"]
    sharding = document["logical_sharding"]
    sentinel = document["cross_runtime_sentinel"]
    post_closure = document["post_closure_balance"]
    placement = document["placement"]
    raw_contract = raw_pairing.load_m_core_v02_raw_response_pairing_contract()
    raw_environment = raw_contract.document["within_pair_attempt_environment_equality"]
    assert sharding["shard_count"] == 8
    assert sharding["expected_shard_block_counts"] == EXPECTED_BLOCK_COUNTS
    assert sharding["expected_shard_semantic_execution_counts"] == EXPECTED_SEMANTIC_COUNTS
    assert sharding["expected_total_semantic_weight_range"] == 63
    assert sharding["expected_parent_to_shard_projection_sha256"] == EXPECTED_ASSIGNMENT_SHA256
    assert sentinel["candidate_parent_block_count"] == 485
    assert sentinel["selected_parent_block_count"] == 24
    assert sentinel["selected_semantic_execution_count"] == 972
    assert placement["reference_closure_equal_environment_fields"] == (
        raw_pairing._ATTEMPT_ENVIRONMENT_EQUAL_FIELDS
    )
    assert (
        placement["reference_closure_equal_environment_fields"]
        == (raw_environment["required_equal_fields"])
    )
    assert (
        placement["attempt_instance_fields_allowed_to_differ_within_pair"]
        == (raw_environment["allowed_instance_differences"])
    )
    assert "admission_receipt_sha256" in placement["reference_closure_equal_environment_fields"]
    assert placement["attempt_instance_fields_allowed_to_differ_within_pair"] == (
        "semantic_sha256",
        "shard_id",
        "attempt_id",
        "content_sha256",
    )
    forbidden_post_result_fields = {
        "host_completion_receipt_sha256",
        "runtime_receipt_sha256",
    }
    assert forbidden_post_result_fields.isdisjoint(
        placement["reference_closure_equal_environment_fields"]
    )
    assert forbidden_post_result_fields.isdisjoint(
        placement["attempt_instance_fields_allowed_to_differ_within_pair"]
    )
    assert set(placement["forbidden_post_result_identity_fields"]) == (forbidden_post_result_fields)
    assert placement["formal_attempt_identity_constructed_by_this_precontract"] is False
    assert placement["upstream_attempt_identity_phase_required"] == "PRE_RESULT"
    assert bound_execution.PRE_RESULT_IDENTITY_PHASE == "PRE_RESULT"
    assert set(bound_execution.PRE_RESULT_ATTEMPT_DIGEST_FIELDS) == {
        *raw_pairing._ATTEMPT_ENVIRONMENT_EQUAL_FIELDS,
        "semantic_sha256",
        "shard_id",
        "attempt_id",
    }
    assert forbidden_post_result_fields.isdisjoint(bound_execution.PRE_RESULT_ATTEMPT_DIGEST_FIELDS)
    assert dependencies["bound_execution_config_sha256"] == (
        bound_execution.M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256
    )
    assert dependencies["execution_attempt_config_sha256"] == (
        execution_attempt.M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256
    )
    assert dependencies["raw_pairing_config_sha256"] == (
        raw_pairing.M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256
    )
    assert placement["primary_semantic_execution_count"] == 26_613
    assert placement["primary_semantic_execution_domain"] == (
        "MEASUREMENT_SCHEDULED_ONLY_EXCLUDES_G3_REFERENCE_SUPPORT"
    )
    assert placement["required_target_count"] == 8
    assert placement["environment_identity_excluded_fields"] == (
        "scheduled_repeat_id",
        "admission_receipt_sha256",
    )
    assert placement["minimum_distinct_runtime_stack_dependency_identities"] == 2
    assert placement["post_completion_receipt_binding"] == (
        "DEFERRED_NOT_REQUIRED_OR_SYNTHESIZED_BY_THIS_PRECONTRACT"
    )
    admitted_fields = {field.name for field in fields(subject.MCoreV02AdmittedHostRuntimeIdentity)}
    assert "host_completion_receipt_sha256" not in admitted_fields
    assert "runtime_receipt_sha256" not in admitted_fields
    assert post_closure["expected_initial_parent_to_shard_projection_sha256"] == (
        EXPECTED_INITIAL_ASSIGNMENT_SHA256
    )
    assert post_closure["expected_g3_hash_selected_projection_sha256"] == (
        EXPECTED_G3_COMPATIBILITY_SHA256
    )
    assert post_closure["expected_primary_measurement_semantic_execution_counts_per_shard"] == (
        EXPECTED_PRIMARY_COUNTS
    )
    assert post_closure["expected_dispatched_semantic_execution_counts_per_shard"] == (
        EXPECTED_DISPATCHED_COUNTS
    )
    assert post_closure["expected_dispatched_semantic_execution_count_range"] == 27
    assert post_closure["maximum_dispatched_semantic_execution_count_range"] == 27
    assert post_closure["expected_total_dispatched_attempt_coordinate_count"] == 43_902


def test_logical_plan_reconstructs_exact_semantic_universe_without_block_split(
    logical_plan, universe
) -> None:
    semantic_ids = tuple(
        semantic_id
        for assignment in logical_plan.block_assignments
        for semantic_id in assignment.scientific_execution_ids
    )
    matrix_ids = universe.matrix.scientific_execution_ids
    assert len(logical_plan.block_assignments) == 585
    assert len(semantic_ids) == len(set(semantic_ids)) == 26_757
    assert set(semantic_ids) == set(matrix_ids)
    assert len(universe.matrix.measurement_scheduled_scientific_execution_ids) == 26_613
    assert len(universe.matrix.g3_reference_support_scientific_execution_ids) == 144
    assert len({item.parent_pair_id for item in logical_plan.block_assignments}) == 585
    assert logical_plan.parent_blocks_split is False
    assert logical_plan.runtime_observation_inputs_used is False
    assert logical_plan.host_or_runtime_inputs_used is False
    assert logical_plan.execution_authorized is False
    assert logical_plan.formal_research_execution_allowed is False
    assert not any("U_ON_1_000_BOUNDARY" in value for value in semantic_ids)
    assert not any("NOT_APPLICABLE" in value for value in semantic_ids)


def test_deterministic_sharding_has_exact_balance_and_all_coverable_levels(
    logical_plan, universe
) -> None:
    assert tuple(logical_plan.shard_parent_block_counts.values()) == EXPECTED_BLOCK_COUNTS
    assert tuple(logical_plan.shard_semantic_execution_counts.values()) == (
        EXPECTED_SEMANTIC_COUNTS
    )
    assert max(EXPECTED_SEMANTIC_COUNTS) - min(EXPECTED_SEMANTIC_COUNTS) == 63 <= 72
    assert tuple(logical_plan.post_closure_primary_measurement_counts.values()) == (
        EXPECTED_PRIMARY_COUNTS
    )
    assert tuple(logical_plan.post_closure_dispatched_counts.values()) == (
        EXPECTED_DISPATCHED_COUNTS
    )
    assert logical_plan.post_closure_dispatched_count_range == 27
    assert logical_plan.post_closure_refinement_iteration_count == 4
    assert logical_plan.g3_hash_selected_compatibility_semantic_execution_count == 855
    assert logical_plan.g3_hash_selected_compatibility_projection_sha256 == (
        EXPECTED_G3_COMPATIBILITY_SHA256
    )
    support = set(universe.matrix.g3_reference_support_scientific_execution_ids)
    support_counts = tuple(
        sum(
            semantic_id in support
            for assignment in logical_plan.block_assignments
            if assignment.shard_id == shard_id
            for semantic_id in assignment.scientific_execution_ids
        )
        for shard_id in subject.LOGICAL_SHARD_IDS
    )
    assert support_counts == (18,) * 8
    selected_counts = tuple(
        sum(
            universe.blocks_by_parent_pair_id[assignment.parent_pair_id]
            .axis_counts["planned_grid_role"]
            .get("G3_HASH_SELECTED_SENTINEL", 0)
            for assignment in logical_plan.block_assignments
            if assignment.shard_id == shard_id
        )
        for shard_id in subject.LOGICAL_SHARD_IDS
    )
    assert selected_counts == EXPECTED_G3_SELECTED_COUNTS
    assert all(
        evidence.coverage_satisfied
        and evidence.observed_range <= evidence.allowed_range
        and (
            evidence.carrier_parent_block_count < 8
            or all(value > 0 for value in evidence.shard_semantic_execution_counts)
        )
        for evidence in logical_plan.axis_level_balance_evidence
    )
    projection = [
        {"parent_pair_id": item.parent_pair_id, "shard_id": item.shard_id}
        for item in logical_plan.block_assignments
    ]
    assert _canonical_sha256(projection) == EXPECTED_ASSIGNMENT_SHA256


def test_block_assignment_is_deterministic_under_input_mapping_reordering(
    universe, logical_plan
) -> None:
    normal_blocks = universe.blocks_by_parent_pair_id
    reversed_blocks = MappingProxyType(dict(reversed(tuple(normal_blocks.items()))))
    normal = subject._assign_blocks(normal_blocks, subject._global_axis_totals(normal_blocks))
    reordered = subject._assign_blocks(
        reversed_blocks, subject._global_axis_totals(reversed_blocks)
    )
    assert reordered == normal
    model = subject._build_post_closure_workload_model(
        universe,
        logical_plan.cross_runtime_sentinel,
    )
    normal_refined, normal_iterations = subject._refine_post_closure_balance(
        normal_blocks,
        normal,
        model,
    )
    reordered_refined, reordered_iterations = subject._refine_post_closure_balance(
        reversed_blocks,
        reordered,
        model,
    )
    assert dict(reordered_refined) == dict(normal_refined)
    assert reordered_iterations == normal_iterations == 4


def test_cross_runtime_sentinel_is_complete_disjoint_all_axis_and_frozen(
    logical_plan, universe
) -> None:
    sentinel = logical_plan.cross_runtime_sentinel
    candidates = set(sentinel.candidate_parent_pair_ids)
    selected = set(sentinel.selected_parent_pair_ids)
    g3 = set(sentinel.g3_parent_pair_ids)
    assert len(candidates) == 485
    assert len(selected) == 24 == 485 // 20
    assert len(sentinel.selected_scientific_execution_ids) == 972
    assert not selected & g3
    assert candidates | g3 == set(universe.blocks_by_parent_pair_id)
    assert all(
        set(universe.blocks_by_parent_pair_id[parent_id].scientific_execution_ids)
        <= set(sentinel.selected_scientific_execution_ids)
        for parent_id in selected
    )
    assert _canonical_sha256(list(sentinel.selected_parent_pair_ids)) == (
        EXPECTED_SENTINEL_PARENT_SHA256
    )
    assert _canonical_sha256(list(sentinel.selected_scientific_execution_ids)) == (
        EXPECTED_SENTINEL_SEMANTIC_SHA256
    )
    for axis in subject.BALANCE_AXES:
        candidate_levels = {
            level
            for parent_id in candidates
            for level in universe.blocks_by_parent_pair_id[parent_id].axis_counts[axis]
        }
        selected_levels = {
            level
            for parent_id in selected
            for level in universe.blocks_by_parent_pair_id[parent_id].axis_counts[axis]
        }
        assert selected_levels == candidate_levels


def test_public_constructors_do_not_accept_runtime_observations(logical_plan, targets) -> None:
    functions = (
        subject.construct_m_core_v02_result_blind_logical_plan,
        subject.construct_m_core_v02_admitted_host_runtime_identity,
        subject.construct_m_core_v02_result_blind_placement_plan,
    )
    for function in functions:
        parameters = set(inspect.signature(function).parameters)
        assert not parameters & set(subject.FORBIDDEN_RUNTIME_OBSERVATION_INPUTS)
    with pytest.raises(TypeError):
        subject.construct_m_core_v02_result_blind_logical_plan(result="fast")
    with pytest.raises(TypeError):
        subject.construct_m_core_v02_result_blind_placement_plan(
            logical_plan, admitted_targets=targets, latency=0.01
        )


def test_placement_is_reference_closed_and_preserves_logical_block_semantics(
    logical_plan, universe, placement_eight
) -> None:
    reference_map = _independent_reference_map(universe)
    sentinel_ids = logical_plan.cross_runtime_sentinel.selected_scientific_execution_ids
    primary_ids = [
        semantic_id
        for placement in placement_eight.target_placements
        for semantic_id in placement.primary_scientific_execution_ids
    ]
    support = set(universe.matrix.g3_reference_support_scientific_execution_ids)
    assert len(primary_ids) == len(set(primary_ids)) == 26_613
    assert set(primary_ids) == set(universe.matrix.measurement_scheduled_scientific_execution_ids)
    assert not set(primary_ids) & support
    assert all(
        item.sentinel_scientific_execution_ids == sentinel_ids
        for item in placement_eight.target_placements
    )
    g3_compatibility_ids = universe.g3_hash_selected_measurement_scientific_execution_ids
    assert len(g3_compatibility_ids) == 855
    assert _canonical_sha256(list(g3_compatibility_ids)) == (EXPECTED_G3_COMPATIBILITY_SHA256)
    assert len({item.target.environment_id for item in placement_eight.target_placements}) == 8
    assert {item.primary_shard_ids[0] for item in placement_eight.target_placements} == set(
        subject.LOGICAL_SHARD_IDS
    )
    assert all(len(item.primary_shard_ids) == 1 for item in placement_eight.target_placements)
    primary_occurrences = Counter(primary_ids)
    assert all(primary_occurrences[semantic_id] == 1 for semantic_id in g3_compatibility_ids)
    for item in placement_eight.target_placements:
        assert item.g3_hash_selected_compatibility_scientific_execution_ids == (
            g3_compatibility_ids
        )
        dispatched = set(item.dispatched_scientific_execution_ids)
        for semantic_id in dispatched & set(reference_map):
            assert reference_map[semantic_id] in dispatched
        assert set(item.required_reference_scientific_execution_ids) <= dispatched
        assert item.runtime_and_repeat_copies_are_scientific_samples is False
    assignment_shard = {
        assignment.parent_pair_id: assignment.shard_id
        for assignment in logical_plan.block_assignments
    }
    rows = universe.rows_by_execution_unit_id
    cross_shard_pair = next(
        pair
        for pair in universe.pairing_catalog.raw_pair_plans
        if assignment_shard[rows[pair.perturbed_execution_unit_id]["parent_pair_id"]]
        != assignment_shard[rows[pair.reference_execution_unit_id]["parent_pair_id"]]
    )
    pair_ids = {
        f"SCIENTIFIC::{cross_shard_pair.perturbed_execution_unit_id}"
        f"::RESTRICTION::{cross_shard_pair.restriction_structure_id}"
        f"::OPERATING::{cross_shard_pair.operating_point_id}",
        f"SCIENTIFIC::{cross_shard_pair.reference_execution_unit_id}"
        f"::RESTRICTION::{cross_shard_pair.restriction_structure_id}"
        f"::OPERATING::{cross_shard_pair.operating_point_id}",
    }
    assert any(
        pair_ids <= set(item.dispatched_scientific_execution_ids)
        for item in placement_eight.target_placements
    )
    assert not support & set(reference_map)
    assert support <= set(reference_map.values())
    assert support <= {
        semantic_id
        for item in placement_eight.target_placements
        for semantic_id in item.required_reference_scientific_execution_ids
    }
    assert all(
        set(item.g3_reference_support_scientific_execution_ids) == support
        for item in placement_eight.target_placements
    )
    assert (
        tuple(placement_eight.shard_dispatched_semantic_execution_counts.values())
        == EXPECTED_DISPATCHED_COUNTS
    )
    assert placement_eight.post_closure_dispatched_semantic_execution_count_range == 27
    assert placement_eight.total_target_attempt_coordinate_count == 43_902


def test_host_list_changes_placement_but_never_logical_plan(logical_plan, targets) -> None:
    original = subject.construct_m_core_v02_result_blind_placement_plan(
        logical_plan, admitted_targets=targets
    )
    changed_targets = (*targets[:-1], _target(8))
    changed = subject.construct_m_core_v02_result_blind_placement_plan(
        logical_plan, admitted_targets=changed_targets
    )
    assert original.content_sha256 != changed.content_sha256
    assert original.logical_plan_sha256 == changed.logical_plan_sha256
    assert changed.logical_plan_sha256 == logical_plan.content_sha256
    assert original.logical_plan_changed_by_target_list is False
    assert changed.logical_plan_changed_by_target_list is False


def test_target_id_is_collision_safe_for_delimiter_bearing_components() -> None:
    left = _target(0, host_role="A::B", runtime="C")
    right = _target(0, host_role="A", runtime="B::C")
    assert left.target_id != right.target_id
    assert left.content_sha256 != right.content_sha256
    assert left.target_id == f"TARGET::{left.content_sha256}"
    assert right.target_id == f"TARGET::{right.content_sha256}"


def test_repeat_or_admission_receipt_cannot_manufacture_a_compute_environment(
    logical_plan, targets
) -> None:
    repeat_only_variant = _target(
        0,
        scheduled_repeat_id="REPEAT_ONLY_VARIANT",
        admission_receipt_sha256="f" * 64,
    )
    assert repeat_only_variant.environment_id == targets[0].environment_id
    assert repeat_only_variant.target_id != targets[0].target_id
    duplicated_environment_targets = (
        targets[0],
        repeat_only_variant,
        *targets[2:],
    )
    with pytest.raises(subject.MCoreV02ResultBlindDispatchValidationError):
        subject.construct_m_core_v02_result_blind_placement_plan(
            logical_plan,
            admitted_targets=duplicated_environment_targets,
        )


def test_eight_environments_require_two_runtime_dependency_identities(
    logical_plan,
) -> None:
    one_runtime = tuple(
        _target(
            index,
            runtime="ONE_SHARED_RUNTIME",
            runtime_sha256="b" * 64,
            dependency_sha256="c" * 64,
        )
        for index in range(8)
    )
    assert len({target.environment_id for target in one_runtime}) == 8
    with pytest.raises(subject.MCoreV02ResultBlindDispatchValidationError):
        subject.construct_m_core_v02_result_blind_placement_plan(
            logical_plan,
            admitted_targets=one_runtime,
        )


def test_public_placement_validator_rejects_extra_and_missing_dispatched_ids(
    logical_plan, universe, placement_eight
) -> None:
    first = placement_eight.target_placements[0]
    missing_from_first = next(
        item
        for item in universe.matrix.scientific_execution_ids
        if item not in set(first.dispatched_scientific_execution_ids)
    )
    expanded = tuple((*first.dispatched_scientific_execution_ids, missing_from_first))
    altered_first = _resign_target_placement(first, dispatched_scientific_execution_ids=expanded)
    altered_targets = (altered_first, *placement_eight.target_placements[1:])
    extra_plan = _unsafe_resign_placement_plan(
        placement_eight,
        target_placements=altered_targets,
        total_target_attempt_coordinate_count=(
            placement_eight.total_target_attempt_coordinate_count + 1
        ),
    )
    with pytest.raises(subject.MCoreV02ResultBlindDispatchValidationError):
        subject.validate_m_core_v02_result_blind_placement_plan(logical_plan, extra_plan)

    primary_or_sentinel = set(first.primary_scientific_execution_ids) | set(
        first.sentinel_scientific_execution_ids
    )
    removable_reference = next(
        item
        for item in first.required_reference_scientific_execution_ids
        if item not in primary_or_sentinel
        and item not in set(first.g3_reference_support_scientific_execution_ids)
    )
    missing_reference_target = _resign_target_placement(
        first,
        required_reference_scientific_execution_ids=tuple(
            item
            for item in first.required_reference_scientific_execution_ids
            if item != removable_reference
        ),
        dispatched_scientific_execution_ids=tuple(
            item
            for item in first.dispatched_scientific_execution_ids
            if item != removable_reference
        ),
    )
    missing_targets = (missing_reference_target, *placement_eight.target_placements[1:])
    missing_plan = _unsafe_resign_placement_plan(
        placement_eight,
        target_placements=missing_targets,
        total_target_attempt_coordinate_count=(
            placement_eight.total_target_attempt_coordinate_count - 1
        ),
    )
    with pytest.raises(subject.MCoreV02ResultBlindDispatchValidationError):
        subject.validate_m_core_v02_result_blind_placement_plan(logical_plan, missing_plan)


def test_public_validator_rejects_one_missing_resigned_g3_compatibility_copy(
    logical_plan, placement_eight
) -> None:
    first = placement_eight.target_placements[0]
    other_roles = (
        set(first.primary_scientific_execution_ids)
        | set(first.sentinel_scientific_execution_ids)
        | set(first.required_reference_scientific_execution_ids)
    )
    removed = next(
        semantic_id
        for semantic_id in first.g3_hash_selected_compatibility_scientific_execution_ids
        if semantic_id not in other_roles
    )
    altered = _unsafe_resign_target_placement(
        first,
        g3_hash_selected_compatibility_scientific_execution_ids=tuple(
            semantic_id
            for semantic_id in first.g3_hash_selected_compatibility_scientific_execution_ids
            if semantic_id != removed
        ),
        dispatched_scientific_execution_ids=tuple(
            semantic_id
            for semantic_id in first.dispatched_scientific_execution_ids
            if semantic_id != removed
        ),
    )
    altered_targets = (altered, *placement_eight.target_placements[1:])
    altered_plan = _unsafe_resign_placement_plan(
        placement_eight,
        target_placements=altered_targets,
        total_target_attempt_coordinate_count=(
            placement_eight.total_target_attempt_coordinate_count - 1
        ),
    )
    with pytest.raises(subject.MCoreV02ResultBlindDispatchValidationError):
        subject.validate_m_core_v02_result_blind_placement_plan(
            logical_plan,
            altered_plan,
        )


def test_public_validators_reject_block_split_and_sentinel_drift(logical_plan) -> None:
    duplicate_parent = _unsafe_replace(
        logical_plan.block_assignments[1],
        parent_pair_id=logical_plan.block_assignments[0].parent_pair_id,
    )
    split_assignments = (
        logical_plan.block_assignments[0],
        duplicate_parent,
        *logical_plan.block_assignments[2:],
    )
    split_plan = _unsafe_replace(logical_plan, block_assignments=split_assignments)
    with pytest.raises(subject.MCoreV02ResultBlindDispatchValidationError):
        subject.validate_m_core_v02_result_blind_logical_plan(split_plan)

    sentinel = logical_plan.cross_runtime_sentinel
    drifted_sentinel = _unsafe_replace(
        sentinel,
        selected_parent_pair_ids=tuple(reversed(sentinel.selected_parent_pair_ids)),
    )
    drifted_plan = _unsafe_replace(logical_plan, cross_runtime_sentinel=drifted_sentinel)
    with pytest.raises(subject.MCoreV02ResultBlindDispatchValidationError):
        subject.validate_m_core_v02_result_blind_logical_plan(drifted_plan)


def test_exact_types_duplicates_invalid_identifiers_and_target_design_limit(
    logical_plan, targets
) -> None:
    with pytest.raises(TypeError):
        subject.construct_m_core_v02_result_blind_placement_plan(
            logical_plan, admitted_targets=list(targets)
        )
    with pytest.raises(subject.MCoreV02ResultBlindDispatchValidationError):
        subject.construct_m_core_v02_result_blind_placement_plan(
            logical_plan, admitted_targets=targets[:7]
        )
    with pytest.raises(subject.MCoreV02ResultBlindDispatchValidationError):
        subject.construct_m_core_v02_result_blind_placement_plan(
            logical_plan, admitted_targets=tuple(_target(index) for index in range(9))
        )
    with pytest.raises(TypeError):
        subject.construct_m_core_v02_admitted_host_runtime_identity(
            implementation_id=True,
            source_snapshot_id="SOURCE",
            source_archive_sha256="1" * 64,
            host_role="CPU",
            runtime_stack_id="CPYTHON",
            runtime_stack_sha256="2" * 64,
            dependency_closure_manifest_sha256="3" * 64,
            host_identity_receipt_sha256="4" * 64,
            thread_environment_id="THREAD",
            scheduled_repeat_id="REPEAT",
            admission_receipt_sha256="5" * 64,
        )
    with pytest.raises(TypeError):
        subject.construct_m_core_v02_admitted_host_runtime_identity(
            implementation_id="IMPLEMENTATION",
            source_snapshot_id="SOURCE",
            source_archive_sha256=float("nan"),
            host_role="CPU",
            runtime_stack_id="CPYTHON",
            runtime_stack_sha256="2" * 64,
            dependency_closure_manifest_sha256="3" * 64,
            host_identity_receipt_sha256="4" * 64,
            thread_environment_id="THREAD",
            scheduled_repeat_id="REPEAT",
            admission_receipt_sha256="5" * 64,
        )


@pytest.mark.parametrize(
    "raw",
    (
        b'{"a":1,"a":2}\n',
        b'{"a":NaN}\n',
        b'{"a":1.0}\n',
        b'{"a":1}\r\n',
        b'\xef\xbb\xbf{"a":1}\n',
    ),
)
def test_strict_json_decoder_rejects_ambiguous_or_hostile_bytes(raw: bytes) -> None:
    with pytest.raises(subject.MCoreV02ResultBlindDispatchConfigurationError):
        subject._decode_strict_json(raw, name="hostile")


@pytest.mark.parametrize(
    "semantic_id",
    (
        "LEGACY::ROW",
        "SCIENTIFIC::EXECUTION::G0::X::RESTRICTION::PF0_CROSS_FIFO_NONE"
        "::OPERATING::U_ON_1_000_BOUNDARY",
        "SCIENTIFIC::EXECUTION::G0::X::RESTRICTION::STRUCTURAL_NOT_APPLICABLE"
        "::OPERATING::U_ON_0_800_DEMAND",
    ),
)
def test_legacy_u100_and_structural_not_applicable_attempt_ids_are_rejected(
    semantic_id: str,
) -> None:
    with pytest.raises(subject.MCoreV02ResultBlindDispatchValidationError):
        subject._parse_scientific_execution_id(semantic_id)
