from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from dataclasses import fields, replace
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest

from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound
from cascade_pinn.mechanisms import m_core_v02_execution_attempt as attempt
from cascade_pinn.mechanisms import m_core_v02_output_coordinates as coordinates
from cascade_pinn.mechanisms import m_core_v02_raw_response_pairing as subject


def _attempt_fields(*, environment: str, attempt_label: str) -> dict[str, str]:
    environment_digit = str((sum(ord(character) for character in environment) % 8) + 1)
    return {
        "implementation_id": "RAW_PAIR_IMPLEMENTATION_SHARED",
        "source_snapshot_id": "RAW_PAIR_SOURCE_SNAPSHOT_SHARED",
        "source_archive_sha256": "1" * 64,
        "host_role": f"LOCAL_TRAFFIC_SOFTWARE_FIXTURE_{environment}",
        "runtime_stack_id": "RAW_PAIR_RUNTIME_STACK_SHARED",
        "runtime_stack_sha256": "2" * 64,
        "dependency_closure_manifest_sha256": "3" * 64,
        "host_identity_receipt_sha256": environment_digit * 64,
        "admission_receipt_sha256": environment_digit * 64,
        "thread_environment_id": f"RAW_PAIR_THREAD_{environment}",
        "shard_id": f"RAW_PAIR_SHARD_{attempt_label}",
        "scheduled_repeat_id": f"RAW_PAIR_REPEAT_{environment}",
        "attempt_id": f"RAW_PAIR_ATTEMPT_{attempt_label}",
    }


@pytest.fixture(scope="module")
def catalog() -> subject.MCoreV02RawResponsePairingCatalog:
    return subject.construct_m_core_v02_raw_response_pairing_catalog()


@pytest.fixture(scope="module")
def session(
    catalog: subject.MCoreV02RawResponsePairingCatalog,
) -> subject.ValidatedMCoreV02RawResponsePairingSession:
    return subject.open_m_core_v02_raw_response_pairing_session(catalog)


@pytest.fixture(scope="module")
def capacity_plan(
    catalog: subject.MCoreV02RawResponsePairingCatalog,
) -> subject.RawResponsePairPlan:
    return next(
        item
        for item in catalog.raw_pair_plans
        if item.perturbation_family == "MOVEMENT_CAPACITY_LOSS"
        and not item.zero_alias
        and item.solver_grid_id == "G0"
        and item.restriction_structure_id == "PF0_CROSS_FIFO_NONE"
        and item.operating_point_id == "U_ON_0_800_DEMAND"
    )


@pytest.fixture(scope="module")
def zero_alias_plan(
    catalog: subject.MCoreV02RawResponsePairingCatalog,
    capacity_plan: subject.RawResponsePairPlan,
) -> subject.RawResponsePairPlan:
    return next(
        item
        for item in catalog.raw_pair_plans
        if item.zero_alias
        and item.solver_grid_id == capacity_plan.solver_grid_id
        and item.restriction_structure_id == capacity_plan.restriction_structure_id
        and item.operating_point_id == capacity_plan.operating_point_id
        and item.reference_execution_unit_id == capacity_plan.reference_execution_unit_id
    )


def _execution(
    plan: subject.RawResponsePairPlan,
    *,
    side: str,
    environment: str,
    attempt_label: str,
    admission_receipt_sha256: str | None = None,
) -> bound.BoundQueuedMatchedExecution:
    execution_id = getattr(plan, f"{side}_execution_unit_id")
    attempt_fields = _attempt_fields(environment=environment, attempt_label=attempt_label)
    if admission_receipt_sha256 is not None:
        attempt_fields["admission_receipt_sha256"] = admission_receipt_sha256
    return bound.construct_m_core_v02_bound_execution(
        execution_id,
        restriction_structure_id=plan.restriction_structure_id,
        operating_point_id=plan.operating_point_id,
        **attempt_fields,
    )


@pytest.fixture(scope="module")
def capacity_attempts_a(
    capacity_plan: subject.RawResponsePairPlan,
) -> tuple[
    bound.BoundQueuedMatchedExecution,
    attempt.BoundExecutionAttemptRecord,
    bound.BoundQueuedMatchedExecution,
    attempt.BoundExecutionAttemptRecord,
]:
    reference = _execution(
        capacity_plan,
        side="reference",
        environment="ENV_A",
        attempt_label="REF_A",
    )
    perturbed = _execution(
        capacity_plan,
        side="perturbed",
        environment="ENV_A",
        attempt_label="PERT_A",
    )
    return (
        reference,
        attempt.run_m_core_v02_execution_attempt(reference),
        perturbed,
        attempt.run_m_core_v02_execution_attempt(perturbed),
    )


@pytest.fixture(scope="module")
def capacity_attempts_b(
    capacity_plan: subject.RawResponsePairPlan,
) -> tuple[
    bound.BoundQueuedMatchedExecution,
    attempt.BoundExecutionAttemptRecord,
    bound.BoundQueuedMatchedExecution,
    attempt.BoundExecutionAttemptRecord,
]:
    reference = _execution(
        capacity_plan,
        side="reference",
        environment="ENV_B",
        attempt_label="REF_B",
    )
    perturbed = _execution(
        capacity_plan,
        side="perturbed",
        environment="ENV_B",
        attempt_label="PERT_B",
    )
    return (
        reference,
        attempt.run_m_core_v02_execution_attempt(reference),
        perturbed,
        attempt.run_m_core_v02_execution_attempt(perturbed),
    )


@pytest.fixture(scope="module")
def pair_a(
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    capacity_plan: subject.RawResponsePairPlan,
    capacity_attempts_a: tuple[
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
    ],
) -> subject.BoundRawResponsePair:
    reference, reference_record, perturbed, perturbed_record = capacity_attempts_a
    return subject.bind_m_core_v02_raw_response_pair(
        session,
        capacity_plan,
        reference_execution=reference,
        reference_attempt_record=reference_record,
        perturbed_execution=perturbed,
        perturbed_attempt_record=perturbed_record,
    )


def test_contract_is_canonical_byte_bound_and_raw_only(tmp_path: Path) -> None:
    contract = subject.load_m_core_v02_raw_response_pairing_contract()
    assert contract.sha256 == hashlib.sha256(contract.path.read_bytes()).hexdigest()
    assert isinstance(contract.document, MappingProxyType)
    assert contract.document["scientific_scope"]["network_meaning"] == (
        "road_transportation_network_only"
    )
    assert (
        contract.document["extraction_binding"]["raw_coordinate_and_paired_numerator_only"] is True
    )
    assert contract.document["claim_boundary"]["directional_gain_computed"] is False
    assert contract.document["execution_authorized"] is False
    assert (
        tuple(
            contract.document["within_pair_attempt_environment_equality"]["required_equal_fields"]
        )
        == subject._ATTEMPT_ENVIRONMENT_EQUAL_FIELDS
    )
    policy = contract.document["within_pair_attempt_environment_equality"]
    assert "admission_receipt_sha256" in policy["required_equal_fields"]
    assert "host_completion_receipt_sha256" not in policy["allowed_instance_differences"]
    assert "runtime_receipt_sha256" not in policy["allowed_instance_differences"]
    copied = tmp_path / "copied.json"
    copied.write_bytes(contract.path.read_bytes())
    with pytest.raises(subject.MCoreV02RawResponsePairingConfigurationError):
        subject.load_m_core_v02_raw_response_pairing_contract(copied)


def test_contract_exact_axes_counts_and_dependency_direction() -> None:
    contract = subject.load_m_core_v02_raw_response_pairing_contract()
    assert tuple(contract.document["axes"]["solver_grid_order"]) == subject.GRID_ORDER
    assert (
        tuple(contract.document["axes"]["strict_subcritical_operating_point_order"])
        == subject.OPERATING_POINT_ORDER
    )
    assert "U_ON_1_000_DEMAND" not in subject.OPERATING_POINT_ORDER
    counts = contract.document["counts"]
    assert counts["raw_response_pairs"] == 29_394
    assert counts["coordinate_response_objects"] == 1_881_216
    assert counts["norm_measurement_rows"] == 5_643_648
    assert counts["contextual_structural_not_applicable"] == 5_832
    assert (
        counts["logical_context_measurement_rows_including_structural_not_applicable"] == 6_763_392
    )
    source = subject.__file__ and Path(subject.__file__).read_text(encoding="utf-8")
    assert "from cascade_pinn.mechanisms import m_core_v02_output_coordinates" in source
    output_source = Path(coordinates.__file__).read_text(encoding="utf-8")
    assert "m_core_v02_raw_response_pairing" not in output_source


def test_catalog_exact_full_axis_arithmetic_and_no_na_attempt(
    catalog: subject.MCoreV02RawResponsePairingCatalog,
) -> None:
    subject.validate_m_core_v02_raw_response_pairing_catalog(catalog)
    assert len(catalog.raw_pair_plans) == 29_394
    assert len(catalog.structural_not_applicable_contexts) == 5_832
    assert len(catalog.measurement_definition_ids) == 192
    assert Counter(item.solver_grid_id for item in catalog.raw_pair_plans) == {
        "G0": 9_504,
        "G1": 9_504,
        "G2": 9_504,
        "G3": 882,
    }
    assert Counter(item.solver_grid_id for item in catalog.structural_not_applicable_contexts) == {
        "G0": 1_944,
        "G1": 1_944,
        "G2": 1_944,
    }
    assert 29_394 * 64 == 1_881_216
    assert 29_394 * 192 == 5_643_648
    assert (29_394 + 5_832) * 192 == 6_763_392
    na_contexts = catalog.structural_not_applicable_contexts
    assert all(item.attempt_required is False for item in na_contexts)
    assert all(not hasattr(item, "attempt_record") for item in na_contexts)
    assert all(not hasattr(item, "execution_unit_id") for item in na_contexts)


def test_g3_selected_alias_and_reference_support_closure(
    catalog: subject.MCoreV02RawResponsePairingCatalog,
) -> None:
    g3 = [item for item in catalog.raw_pair_plans if item.solver_grid_id == "G3"]
    logical = {item.logical_scenario_id: item for item in g3}
    assert sum(not item.zero_alias for item in logical.values()) == 94
    assert sum(item.zero_alias for item in logical.values()) == 4
    support_references = {
        item.reference_execution_unit_id
        for item in g3
        if item.reference_raw_pair_member_role == "REFERENCE_ONLY"
    }
    assert len(support_references) == 16
    assert all(item.perturbed_raw_pair_member_role == "REFERENCE_OR_PERTURBED" for item in g3)
    assert not any(item.perturbed_execution_unit_id in support_references for item in g3)
    assert not any(
        item.zero_alias and item.reference_raw_pair_member_role == "REFERENCE_ONLY" for item in g3
    )


def test_self_signed_catalog_remapping_is_rejected(
    catalog: subject.MCoreV02RawResponsePairingCatalog,
) -> None:
    plans = catalog.raw_pair_plans
    remapped_plans = (plans[1], plans[0], *plans[2:])
    provisional = {
        "configuration_sha256": catalog.contract.sha256,
        "raw_pair_plan_semantic_sha256": [item.semantic_sha256 for item in remapped_plans],
        "structural_na_semantic_sha256": [
            item.semantic_sha256 for item in catalog.structural_not_applicable_contexts
        ],
        "measurement_definition_row_sha256": list(catalog.measurement_definition_row_sha256),
    }
    forged = subject.MCoreV02RawResponsePairingCatalog(
        contract=catalog.contract,
        raw_pair_plans=remapped_plans,
        structural_not_applicable_contexts=(catalog.structural_not_applicable_contexts),
        measurement_definition_ids=catalog.measurement_definition_ids,
        measurement_definition_row_sha256=(catalog.measurement_definition_row_sha256),
        semantic_sha256=subject._sha256(subject._canonical_bytes(provisional)),
    )
    with pytest.raises(
        subject.MCoreV02RawResponsePairingValidationError,
        match="complete ordered universe",
    ):
        subject.validate_m_core_v02_raw_response_pairing_catalog(forged)


def test_capacity_and_initial_reference_semantics_preserve_logical_anchors(
    catalog: subject.MCoreV02RawResponsePairingCatalog,
) -> None:
    capacity = next(
        item
        for item in catalog.raw_pair_plans
        if item.perturbation_family == "MOVEMENT_CAPACITY_LOSS" and not item.zero_alias
    )
    initial = next(
        item
        for item in catalog.raw_pair_plans
        if item.perturbation_family == "INITIAL_STATE_PERTURBATION" and not item.zero_alias
    )
    assert capacity.anchor_id == capacity.logical_event_location_id
    assert capacity.reference_canonical_scenario_id == (
        f"CANONICAL::EVENT::ZERO::{capacity.topology_id}::{capacity.base_state_id}"
    )
    assert initial.anchor_id == initial.logical_direction_id
    assert initial.reference_canonical_scenario_id == (
        f"CANONICAL::INITIAL::ZERO::{initial.topology_id}::{initial.base_state_id}::"
        f"{initial.event_context_id}"
    )
    aliases = [item for item in catalog.raw_pair_plans if item.zero_alias]
    assert (
        len({(item.logical_scenario_id, item.logical_row_content_sha256) for item in aliases})
        == 120
    )
    assert len({(item.logical_scenario_id, item.solver_grid_id) for item in aliases}) == 364
    assert all(item.logical_event_location_id and item.logical_recovery_id for item in aliases)
    assert (
        len(
            {
                (
                    item.logical_scenario_id,
                    item.anchor_id,
                    item.logical_event_location_id,
                    item.logical_recovery_id,
                    item.logical_direction_id,
                )
                for item in aliases
            }
        )
        == 120
    )


def test_resolver_rejects_u100_legacy_and_unselected_g3(
    catalog: subject.MCoreV02RawResponsePairingCatalog,
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    capacity_plan: subject.RawResponsePairPlan,
) -> None:
    common = {
        "restriction_structure_id": capacity_plan.restriction_structure_id,
        "operating_point_id": capacity_plan.operating_point_id,
    }
    with pytest.raises(ValueError, match="legacy|unknown"):
        subject.resolve_m_core_v02_raw_response_context(
            session,
            capacity_plan.logical_scenario_id,
            solver_grid_id="LEGACY_G0",
            **common,
        )
    with pytest.raises(ValueError, match="U100|forbidden"):
        subject.resolve_m_core_v02_raw_response_context(
            session,
            capacity_plan.logical_scenario_id,
            solver_grid_id="G0",
            restriction_structure_id=capacity_plan.restriction_structure_id,
            operating_point_id="U_ON_1_000_DEMAND",
        )
    selected_g3_logical_ids = {
        item.logical_scenario_id for item in catalog.raw_pair_plans if item.solver_grid_id == "G3"
    }
    unselected = next(
        item
        for item in catalog.raw_pair_plans
        if item.solver_grid_id == "G0" and item.logical_scenario_id not in selected_g3_logical_ids
    )
    with pytest.raises(subject.MCoreV02RawResponsePairingValidationError):
        subject.resolve_m_core_v02_raw_response_context(
            session,
            unselected.logical_scenario_id,
            solver_grid_id="G3",
            restriction_structure_id=unselected.restriction_structure_id,
            operating_point_id=unselected.operating_point_id,
        )


def test_structural_na_resolves_without_execution_or_attempt(
    catalog: subject.MCoreV02RawResponsePairingCatalog,
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
) -> None:
    item = catalog.structural_not_applicable_contexts[0]
    resolved = subject.resolve_m_core_v02_raw_response_context(
        session,
        item.logical_scenario_id,
        solver_grid_id=item.solver_grid_id,
        restriction_structure_id=item.restriction_structure_id,
        operating_point_id=item.operating_point_id,
    )
    assert resolved is item
    assert resolved.attempt_required is False
    assert resolved.measurement_definition_count == 192
    assert resolved.logical_event_location_id == resolved.anchor_id


def test_validated_session_reuses_one_full_receive_boundary_for_bulk_lookup(
    monkeypatch: pytest.MonkeyPatch,
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
) -> None:
    assert isinstance(session.plan_by_pairing_id, MappingProxyType)

    def forbidden(_catalog: object) -> None:
        raise AssertionError("bulk lookup repeated the full catalog receive boundary")

    monkeypatch.setattr(
        subject,
        "validate_m_core_v02_raw_response_pairing_catalog",
        forbidden,
    )
    for plan in session.catalog.raw_pair_plans[:256]:
        assert (
            subject.resolve_m_core_v02_raw_response_context(
                session,
                plan.logical_scenario_id,
                solver_grid_id=plan.solver_grid_id,
                restriction_structure_id=plan.restriction_structure_id,
                operating_point_id=plan.operating_point_id,
            )
            is plan
        )
    with pytest.raises(TypeError):
        session.plan_by_pairing_id["FORGED"] = session.catalog.raw_pair_plans[0]


def test_bound_pair_requires_two_successful_attempts_and_exact_cohort(
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    pair_a: subject.BoundRawResponsePair,
) -> None:
    subject.validate_m_core_v02_bound_raw_response_pair(session, pair_a)
    assert pair_a.binding_status == "BOUND"
    assert pair_a.directional_gain_computed is False
    assert pair_a.reference_outcome is pair_a.reference_attempt_record.successful_outcome
    assert pair_a.perturbed_outcome is pair_a.perturbed_attempt_record.successful_outcome
    allowed = subject._CAPACITY_ALLOWED_DIFFERENCES
    for field in fields(bound.MCoreV02ExecutionSemanticIdentity):
        if field.name not in allowed:
            assert subject._exact_evidence_equal(
                getattr(pair_a.reference_execution.semantic_identity, field.name),
                getattr(pair_a.perturbed_execution.semantic_identity, field.name),
            )


def test_failed_attempt_cannot_enter_raw_pairing(
    monkeypatch: pytest.MonkeyPatch,
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    capacity_plan: subject.RawResponsePairPlan,
    capacity_attempts_a: tuple[
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
    ],
) -> None:
    reference, _reference_success, perturbed, perturbed_success = capacity_attempts_a
    original = attempt._execute_stage

    def injected(stage_id: str, operation: object) -> object:
        if stage_id == "PRE_EVENT_SIMULATED":
            raise FloatingPointError("injected traffic fixture failure")
        return original(stage_id, operation)  # type: ignore[arg-type]

    monkeypatch.setattr(attempt, "_execute_stage", injected)
    failed = attempt.run_m_core_v02_execution_attempt(reference)
    assert failed.status is attempt.ExecutionAttemptStatus.FAILED
    assert failed.successful_outcome is None
    assert failed.scientific_result_payload_sha256 is None
    with pytest.raises(attempt.MCoreV02ExecutionAttemptValidationError):
        subject.bind_m_core_v02_raw_response_pair(
            session,
            capacity_plan,
            reference_execution=reference,
            reference_attempt_record=failed,
            perturbed_execution=perturbed,
            perturbed_attempt_record=perturbed_success,
        )


def test_retry_parent_chain_is_forwarded_to_public_attempt_qualification(
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    capacity_plan: subject.RawResponsePairPlan,
    capacity_attempts_a: tuple[
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
    ],
) -> None:
    reference, reference_record, perturbed, perturbed_record = capacity_attempts_a
    with pytest.raises(
        attempt.MCoreV02ExecutionAttemptValidationError,
        match="initial attempt cannot have a retry parent chain",
    ):
        subject.bind_m_core_v02_raw_response_pair(
            session,
            capacity_plan,
            reference_execution=reference,
            reference_attempt_record=reference_record,
            reference_retry_parent_chain=(reference_record,),
            perturbed_execution=perturbed,
            perturbed_attempt_record=perturbed_record,
        )


@pytest.mark.parametrize("axis", ["grid", "restriction", "operating"])
def test_cross_cohort_pairing_is_rejected(
    axis: str,
    catalog: subject.MCoreV02RawResponsePairingCatalog,
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    capacity_plan: subject.RawResponsePairPlan,
    capacity_attempts_a: tuple[
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
    ],
) -> None:
    reference, reference_record, perturbed, perturbed_record = capacity_attempts_a
    candidates = [
        item
        for item in catalog.raw_pair_plans
        if item.logical_scenario_id == capacity_plan.logical_scenario_id
    ]
    drifted = next(
        item
        for item in candidates
        if (
            axis == "grid"
            and item.solver_grid_id != capacity_plan.solver_grid_id
            and item.restriction_structure_id == capacity_plan.restriction_structure_id
            and item.operating_point_id == capacity_plan.operating_point_id
        )
        or (
            axis == "restriction"
            and item.solver_grid_id == capacity_plan.solver_grid_id
            and item.restriction_structure_id != capacity_plan.restriction_structure_id
            and item.operating_point_id == capacity_plan.operating_point_id
        )
        or (
            axis == "operating"
            and item.solver_grid_id == capacity_plan.solver_grid_id
            and item.restriction_structure_id == capacity_plan.restriction_structure_id
            and item.operating_point_id != capacity_plan.operating_point_id
        )
    )
    with pytest.raises(subject.MCoreV02RawResponsePairingValidationError):
        subject.bind_m_core_v02_raw_response_pair(
            session,
            drifted,
            reference_execution=reference,
            reference_attempt_record=reference_record,
            perturbed_execution=perturbed,
            perturbed_attempt_record=perturbed_record,
        )


def test_positive_self_pair_and_nonidentical_zero_alias_are_rejected(
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    capacity_plan: subject.RawResponsePairPlan,
    zero_alias_plan: subject.RawResponsePairPlan,
    capacity_attempts_a: tuple[
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
    ],
) -> None:
    reference, reference_record, _perturbed, _perturbed_record = capacity_attempts_a
    with pytest.raises(subject.MCoreV02RawResponsePairingValidationError):
        subject.bind_m_core_v02_raw_response_pair(
            session,
            capacity_plan,
            reference_execution=reference,
            reference_attempt_record=reference_record,
            perturbed_execution=reference,
            perturbed_attempt_record=reference_record,
        )
    duplicate_execution = replace(reference)
    with pytest.raises(
        subject.MCoreV02RawResponsePairingValidationError,
        match="identical successful outcome",
    ):
        subject.bind_m_core_v02_raw_response_pair(
            session,
            zero_alias_plan,
            reference_execution=reference,
            reference_attempt_record=reference_record,
            perturbed_execution=duplicate_execution,
            perturbed_attempt_record=reference_record,
        )


def test_zero_alias_self_pair_retains_distinct_logical_anchor(
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    zero_alias_plan: subject.RawResponsePairPlan,
    capacity_attempts_a: tuple[
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
    ],
) -> None:
    reference, reference_record, _perturbed, _perturbed_record = capacity_attempts_a
    pair = subject.bind_m_core_v02_raw_response_pair(
        session,
        zero_alias_plan,
        reference_execution=reference,
        reference_attempt_record=reference_record,
        perturbed_execution=reference,
        perturbed_attempt_record=reference_record,
    )
    assert pair.reference_outcome is pair.perturbed_outcome
    assert pair.plan.logical_event_location_id != (
        pair.reference_execution.semantic_identity.event_location_id
    )
    assert pair.plan.logical_recovery_id != (pair.reference_execution.semantic_identity.recovery_id)
    assert pair.plan.logical_row_content_sha256


def test_host_neutral_science_and_host_specific_attempt_layers(
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    capacity_plan: subject.RawResponsePairPlan,
    pair_a: subject.BoundRawResponsePair,
    capacity_attempts_b: tuple[
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
    ],
) -> None:
    reference, reference_record, perturbed, perturbed_record = capacity_attempts_b
    pair_b = subject.bind_m_core_v02_raw_response_pair(
        session,
        capacity_plan,
        reference_execution=reference,
        reference_attempt_record=reference_record,
        perturbed_execution=perturbed,
        perturbed_attempt_record=perturbed_record,
    )
    assert pair_a.semantic_sha256 == pair_b.semantic_sha256
    assert pair_a.scientific_result_payload_sha256 == pair_b.scientific_result_payload_sha256
    assert pair_a.attempt_artifact_sha256 != pair_b.attempt_artifact_sha256
    response_a = subject.construct_m_core_v02_bound_raw_coordinate_response(
        session,
        pair_a,
        coordinate_id="NORMALIZED_DENSITY",
        active_set_id="ALL_ROAD_CELLS",
        horizon_id="H4",
    )
    response_b = subject.construct_m_core_v02_bound_raw_coordinate_response(
        session,
        pair_b,
        coordinate_id="NORMALIZED_DENSITY",
        active_set_id="ALL_ROAD_CELLS",
        horizon_id="H4",
    )
    assert response_a.semantic_sha256 == response_b.semantic_sha256
    assert (
        response_a.scientific_result_payload_sha256 == response_b.scientific_result_payload_sha256
    )
    assert response_a.attempt_artifact_sha256 != response_b.attempt_artifact_sha256


def test_within_pair_cross_environment_attempts_are_rejected(
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    capacity_plan: subject.RawResponsePairPlan,
    capacity_attempts_a: tuple[
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
    ],
    capacity_attempts_b: tuple[
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
    ],
) -> None:
    reference_a, reference_record_a, _perturbed_a, _perturbed_record_a = capacity_attempts_a
    _reference_b, _reference_record_b, perturbed_b, perturbed_record_b = capacity_attempts_b
    with pytest.raises(
        subject.MCoreV02RawResponsePairingValidationError,
        match="execution environment",
    ):
        subject.bind_m_core_v02_raw_response_pair(
            session,
            capacity_plan,
            reference_execution=reference_a,
            reference_attempt_record=reference_record_a,
            perturbed_execution=perturbed_b,
            perturbed_attempt_record=perturbed_record_b,
        )


def test_within_pair_differing_admission_receipts_are_rejected(
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    capacity_plan: subject.RawResponsePairPlan,
    capacity_attempts_a: tuple[
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
    ],
) -> None:
    reference, reference_record, _perturbed, _perturbed_record = capacity_attempts_a
    changed_perturbed = _execution(
        capacity_plan,
        side="perturbed",
        environment="ENV_A",
        attempt_label="PERT_ADMISSION_CHANGED",
        admission_receipt_sha256="8" * 64,
    )
    changed_record = attempt.run_m_core_v02_execution_attempt(changed_perturbed)
    with pytest.raises(
        subject.MCoreV02RawResponsePairingValidationError,
        match="admission_receipt_sha256",
    ):
        subject.bind_m_core_v02_raw_response_pair(
            session,
            capacity_plan,
            reference_execution=reference,
            reference_attempt_record=reference_record,
            perturbed_execution=changed_perturbed,
            perturbed_attempt_record=changed_record,
        )


@pytest.fixture(scope="module")
def responses_a(
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    pair_a: subject.BoundRawResponsePair,
) -> tuple[subject.BoundRawCoordinateResponse, ...]:
    return subject.materialize_m_core_v02_bound_raw_coordinate_responses(
        session,
        pair_a,
    )


def test_exactly_64_bound_cells_with_required_inner_status(
    responses_a: tuple[subject.BoundRawCoordinateResponse, ...],
) -> None:
    assert len(responses_a) == 64
    assert (
        len({(item.coordinate_id, item.active_set_id, item.horizon_id) for item in responses_a})
        == 64
    )
    assert all(item.binding_status == "BOUND" for item in responses_a)
    assert all(
        item.paired_numerator.runner_binding_status
        == "RUNNER_BINDING_REQUIRED_BEFORE_RESEARCH_EXECUTION"
        for item in responses_a
    )
    assert all(item.directional_gain_computed is False for item in responses_a)
    assert (
        sum(
            item.disposition_status == coordinates.STRUCTURAL_NOT_APPLICABLE for item in responses_a
        )
        >= 12
    )


def test_self_signed_coordinate_not_derived_from_outcomes_is_rejected(
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    responses_a: tuple[subject.BoundRawCoordinateResponse, ...],
) -> None:
    response = next(
        item
        for item in responses_a
        if item.disposition_status == coordinates.APPLICABLE
        and subject._extraction_payload(item.reference_extraction)
        != subject._extraction_payload(item.perturbed_extraction)
    )
    assert subject._extraction_payload(response.reference_extraction) != (
        subject._extraction_payload(response.perturbed_extraction)
    )
    forged_reference = response.perturbed_extraction
    forged_paired = coordinates.pair_coordinate_extractions(
        forged_reference,
        response.perturbed_extraction,
        pairing_id=response.pairing_id,
        reference_scenario_id=(response.bound_pair.plan.reference_canonical_scenario_id),
        perturbed_scenario_id=(response.bound_pair.plan.perturbed_canonical_scenario_id),
    )
    scientific = subject._sha256(
        subject._canonical_bytes(
            {
                "semantic_sha256": response.semantic_sha256,
                "bound_pair_scientific_result_payload_sha256": (
                    response.bound_pair.scientific_result_payload_sha256
                ),
                "paired_numerator": subject._paired_coordinate_payload(forged_paired),
            }
        )
    )
    attempt_artifact = subject._sha256(
        subject._canonical_bytes(
            {
                "scientific_result_payload_sha256": scientific,
                "bound_pair_attempt_artifact_sha256": (response.bound_pair.attempt_artifact_sha256),
            }
        )
    )
    forged = replace(
        response,
        reference_extraction=forged_reference,
        paired_numerator=forged_paired,
        scientific_result_payload_sha256=scientific,
        attempt_artifact_sha256=attempt_artifact,
    )
    with pytest.raises(
        subject.MCoreV02RawResponsePairingValidationError,
        match="not extracted",
    ):
        subject.validate_m_core_v02_bound_raw_coordinate_response(session, forged)
    with pytest.raises(
        subject.MCoreV02RawResponsePairingValidationError,
        match="not extracted",
    ):
        subject.construct_m_core_v02_raw_response_norm_measurement(
            session,
            forged,
            norm_id="L2",
        )


def test_horizon_prefixes_are_inclusive_and_h8_uses_terminal_dkf(
    pair_a: subject.BoundRawResponsePair,
    responses_a: tuple[subject.BoundRawCoordinateResponse, ...],
) -> None:
    for horizon in subject.HORIZON_ORDER:
        response = next(
            item
            for item in responses_a
            if item.coordinate_id == "NORMALIZED_DENSITY"
            and item.active_set_id == "ALL_ROAD_CELLS"
            and item.horizon_id == horizon
        )
        expected = coordinates.horizon_boundary_times("G0", horizon)
        assert np.array_equal(response.reference_extraction.block.times, expected)
        assert np.array_equal(
            pair_a.reference_outcome.analysis_result.times[: expected.size], expected
        )
    movement = next(
        item
        for item in responses_a
        if item.coordinate_id == "MOVEMENT_DEMAND_CAPACITY_FLOW"
        and item.active_set_id == "ALL_ROAD_CELLS"
        and item.horizon_id == "H8"
    )
    diagnostics = pair_a.reference_outcome.analysis_boundary_diagnostics
    assert diagnostics[-1] is pair_a.reference_outcome.terminal_boundary.diagnostic
    assert np.array_equal(
        movement.reference_extraction.composite.blocks[0].values[-1],
        diagnostics[-1].demand,
    )
    assert np.array_equal(
        movement.reference_extraction.composite.blocks[1].values[-1],
        diagnostics[-1].exogenous_effective_movement_capacity,
    )
    assert np.array_equal(
        movement.reference_extraction.composite.blocks[2].values[-1],
        diagnostics[-1].realized_flow,
    )


def test_cumulative_ledger_is_sliced_without_reintegration(
    pair_a: subject.BoundRawResponsePair,
    responses_a: tuple[subject.BoundRawCoordinateResponse, ...],
) -> None:
    response = next(
        item
        for item in responses_a
        if item.coordinate_id == "EXTERNAL_QUEUE_CUMULATIVE_FLOW"
        and item.active_set_id == "ALL_ROAD_CELLS"
        and item.horizon_id == "H4"
    )
    count = coordinates.horizon_boundary_times("G0", "H4").size
    blocks = response.reference_extraction.composite.blocks
    assert np.array_equal(
        blocks[1].values[:, 0],
        pair_a.reference_outcome.analysis_cumulative_flow.cumulative_admitted[:count],
    )
    assert np.array_equal(
        blocks[2].values,
        pair_a.reference_outcome.analysis_cumulative_flow.cumulative_discharged[:count],
    )
    assert pair_a.reference_outcome.analysis_cumulative_flow.terminal_dry_run_integrated is False


def test_materializes_192_numerator_norms_without_directional_gain(
    monkeypatch: pytest.MonkeyPatch,
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    pair_a: subject.BoundRawResponsePair,
) -> None:
    def forbidden(*args: object, **kwargs: object) -> object:
        raise AssertionError("directional ratio must not be called")

    monkeypatch.setattr(coordinates, "scheduled_capacity_directional_ratio", forbidden)
    measurements = subject.materialize_m_core_v02_raw_response_norm_measurements(
        session,
        pair_a,
    )
    assert len(measurements) == 192
    assert tuple(item.measurement_definition_id for item in measurements) == (
        session.catalog.measurement_definition_ids
    )
    assert all(item.quantity_kind == "RAW_PAIRED_RESPONSE_NORM_NUMERATOR" for item in measurements)
    assert all(item.directional_gain_computed is False for item in measurements)
    assert all(not hasattr(item, "denominator") for item in measurements)
    assert all(not hasattr(item, "directional_gain") for item in measurements)
    assert sum(item.value is None for item in measurements) >= 36
    subject.validate_m_core_v02_raw_response_norm_measurement(
        session,
        next(item for item in measurements if item.value is not None),
    )


def test_zero_alias_has_exact_positive_zero_raw_responses_and_norms(
    monkeypatch: pytest.MonkeyPatch,
    session: subject.ValidatedMCoreV02RawResponsePairingSession,
    zero_alias_plan: subject.RawResponsePairPlan,
    capacity_attempts_a: tuple[
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
        bound.BoundQueuedMatchedExecution,
        attempt.BoundExecutionAttemptRecord,
    ],
) -> None:
    reference, reference_record, _perturbed, _perturbed_record = capacity_attempts_a
    pair = subject.bind_m_core_v02_raw_response_pair(
        session,
        zero_alias_plan,
        reference_execution=reference,
        reference_attempt_record=reference_record,
        perturbed_execution=reference,
        perturbed_attempt_record=reference_record,
    )
    monkeypatch.setattr(
        coordinates,
        "scheduled_capacity_directional_ratio",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("directional ratio must not be called")
        ),
    )
    responses = subject.materialize_m_core_v02_bound_raw_coordinate_responses(
        session,
        pair,
    )
    numeric_arrays: list[np.ndarray] = []
    for response in responses:
        paired = response.paired_numerator
        if paired.block is not None:
            numeric_arrays.append(paired.block.values)
        elif paired.composite is not None:
            numeric_arrays.extend(block.values for block in paired.composite.blocks)
    assert numeric_arrays
    assert all(np.all(array == 0.0) for array in numeric_arrays)
    assert all(not np.any(np.signbit(array)) for array in numeric_arrays)
    measurements = subject.materialize_m_core_v02_raw_response_norm_measurements(
        session,
        pair,
    )
    numeric = [item.value for item in measurements if item.value is not None]
    assert numeric and all(value == 0.0 for value in numeric)
    assert all(math.copysign(1.0, value) == 1.0 for value in numeric)


def test_plan_and_measurement_digest_tampering_fails_closed(
    capacity_plan: subject.RawResponsePairPlan,
    responses_a: tuple[subject.BoundRawCoordinateResponse, ...],
) -> None:
    with pytest.raises(subject.MCoreV02RawResponsePairingValidationError):
        replace(capacity_plan, logical_row_content_sha256="0" * 64)
    response = next(
        item for item in responses_a if item.disposition_status == coordinates.APPLICABLE
    )
    with pytest.raises(subject.MCoreV02RawResponsePairingValidationError):
        replace(response, scientific_result_payload_sha256="0" * 64)


def test_configuration_json_is_one_canonical_record() -> None:
    raw = subject.M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_PATH.read_bytes()
    assert raw.count(b"\n") == 1 and raw.endswith(b"\n") and b"\r" not in raw
    decoded = json.loads(raw.decode("utf-8"))
    canonical = (
        json.dumps(
            decoded,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
    assert canonical == raw
