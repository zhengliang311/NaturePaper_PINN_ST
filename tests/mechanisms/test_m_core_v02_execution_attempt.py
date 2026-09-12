from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import pytest

from cascade_pinn.mechanisms import m_core_phase1_roster_v02 as roster
from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound
from cascade_pinn.mechanisms import m_core_v02_execution_attempt as subject

ZERO_ON = "EXECUTION::G0::CANONICAL::EVENT::ZERO::MATCHED_RETURN_ON::FREE"


def _attempt_fields(*, suffix: str) -> dict[str, str]:
    return {
        "implementation_id": f"IMPLEMENTATION_{suffix}",
        "source_snapshot_id": f"SOURCE_SNAPSHOT_{suffix}",
        "source_archive_sha256": "1" * 64,
        "host_role": f"LOCAL_SOFTWARE_FIXTURE_{suffix}",
        "runtime_stack_id": f"RUNTIME_STACK_{suffix}",
        "runtime_stack_sha256": "2" * 64,
        "dependency_closure_manifest_sha256": "3" * 64,
        "host_identity_receipt_sha256": "4" * 64,
        "admission_receipt_sha256": "5" * 64,
        "thread_environment_id": f"THREAD_ENVIRONMENT_{suffix}",
        "shard_id": f"SHARD_{suffix}",
        "scheduled_repeat_id": f"REPEAT_{suffix}",
        "attempt_id": f"ATTEMPT_{suffix}",
    }


def _execution(
    *,
    suffix: str,
    operating_point_id: str = "U_ON_0_800_DEMAND",
) -> bound.BoundQueuedMatchedExecution:
    return bound.construct_m_core_v02_bound_execution(
        ZERO_ON,
        restriction_structure_id="PF0_CROSS_FIFO_NONE",
        operating_point_id=operating_point_id,
        **_attempt_fields(suffix=suffix),
    )


@pytest.fixture(scope="module")
def execution_a() -> bound.BoundQueuedMatchedExecution:
    return _execution(suffix="HOST_A")


@pytest.fixture(scope="module")
def successful_record(
    execution_a: bound.BoundQueuedMatchedExecution,
) -> subject.BoundExecutionAttemptRecord:
    record = subject.run_m_core_v02_execution_attempt(execution_a)
    assert record.status is subject.ExecutionAttemptStatus.SUCCESS
    return record


def _successful_stage_values(
    execution: bound.BoundQueuedMatchedExecution,
    record: subject.BoundExecutionAttemptRecord,
) -> dict[str, object]:
    outcome = record.successful_outcome
    assert outcome is not None
    return {
        subject.STAGE_ORDER[0]: execution,
        subject.STAGE_ORDER[1]: outcome.pre_event_result,
        subject.STAGE_ORDER[2]: outcome.analysis_initial_state,
        subject.STAGE_ORDER[3]: outcome.analysis_result,
        subject.STAGE_ORDER[4]: outcome.analysis_cumulative_flow,
        subject.STAGE_ORDER[5]: outcome.analysis_boundary_diagnostics[:-1],
        subject.STAGE_ORDER[6]: outcome.terminal_boundary,
        subject.STAGE_ORDER[7]: outcome,
    }


def _inject_failure_with_cached_prefix(
    monkeypatch: pytest.MonkeyPatch,
    *,
    failed_stage_id: str,
    stage_values: dict[str, object],
    exception: Exception,
) -> None:
    def injected(stage_id: str, operation: object) -> object:
        assert callable(operation)
        if stage_id == failed_stage_id:
            raise exception
        return stage_values[stage_id]

    monkeypatch.setattr(subject, "_execute_stage", injected)


def _resigned_record_artifact(
    execution: bound.BoundQueuedMatchedExecution,
    record: subject.BoundExecutionAttemptRecord,
    *,
    stage_artifacts: Mapping[str, str],
    failure_evidence: subject.ExecutionAttemptFailureEvidence | None = None,
) -> str:
    return subject._record_artifact_sha256(
        contract=subject.load_m_core_v02_execution_attempt_contract(),
        execution=execution,
        status=record.status,
        retry_index=record.retry_index,
        retry_of_attempt_sha256=record.retry_of_attempt_sha256,
        retry_parent_record_artifact_sha256=(record.retry_parent_record_artifact_sha256),
        retry_parent_failure_evidence_sha256=(record.retry_parent_failure_evidence_sha256),
        retry_parent_status=record.retry_parent_status,
        retry_parent_retry_index=record.retry_parent_retry_index,
        completed_stage_ids=record.completed_stage_ids,
        stage_artifacts=stage_artifacts,
        scientific_result_payload_sha256=record.scientific_result_payload_sha256,
        failure_evidence=(
            record.failure_evidence if failure_evidence is None else failure_evidence
        ),
        raw_pair_member_role=record.raw_pair_member_role,
        logical_measurement_anchor_eligible=(record.logical_measurement_anchor_eligible),
    )


def test_contract_is_canonical_byte_bound_deeply_frozen_and_upstream_bound(
    tmp_path: Path,
) -> None:
    contract = subject.load_m_core_v02_execution_attempt_contract()
    assert contract.path == subject.M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_PATH
    assert contract.sha256 == hashlib.sha256(contract.path.read_bytes()).hexdigest()
    assert isinstance(contract.document, MappingProxyType)
    assert contract.document["scientific_scope"]["network_meaning"] == (
        "road_transportation_network_only"
    )
    assert contract.document["execution_authorized"] is False
    assert contract.document["execution_scope"]["formal_research_execution"] == "HELD"
    assert contract.document["digest_layers"]["attempt_identity_phase"] == "PRE_RESULT"
    assert tuple(contract.document["stage_order"]) == subject.STAGE_ORDER
    qualification = contract.document["pairing_qualification"]
    assert qualification["measurement_scheduled_success"] == {
        "logical_measurement_anchor_eligible": True,
        "raw_pair_member_role": "REFERENCE_OR_PERTURBED",
    }
    assert qualification["reference_support_success"] == {
        "logical_measurement_anchor_eligible": False,
        "may_generate_logical_measurement": False,
        "may_serve_as_perturbed_member": False,
        "raw_pair_member_role": "REFERENCE_ONLY",
    }
    assert qualification["failed_attempt"] == {
        "logical_measurement_anchor_eligible": False,
        "raw_pair_member_role": "INELIGIBLE",
    }
    assert (
        contract.document["record_model"]["completed_stage_evidence_is_retained_and_recomputed"]
        is True
    )
    assert (
        contract.document["retry_policy"]["full_parent_chain_required_for_public_retry_validation"]
        is True
    )
    assert contract.document["identity_binding"]["bound_execution_config"]["sha256"] == (
        bound.M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256
    )
    assert tuple(contract.transitive_upstream_sha256.items()) == (
        subject._TRANSITIVE_UPSTREAM_BINDINGS
    )
    with pytest.raises(TypeError):
        contract.document["status"] = "FORGED"  # type: ignore[index]

    copied = tmp_path / contract.path.name
    copied.write_bytes(contract.path.read_bytes())
    with pytest.raises(subject.MCoreV02ExecutionAttemptConfigurationError, match="canonical"):
        subject.load_m_core_v02_execution_attempt_contract(copied)


def test_runtime_and_upstream_digest_drift_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        subject,
        "M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256",
        "0" * 64,
    )
    with pytest.raises(
        subject.MCoreV02ExecutionAttemptConfigurationError,
        match="runtime",
    ):
        subject.load_m_core_v02_execution_attempt_contract()
    monkeypatch.undo()

    monkeypatch.setattr(bound, "M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256", "0" * 64)
    with pytest.raises(
        subject.MCoreV02ExecutionAttemptConfigurationError,
        match="bound-execution runtime",
    ):
        subject.load_m_core_v02_execution_attempt_contract()


def test_success_is_complete_host_layered_and_has_scheduled_pairing_role(
    execution_a: bound.BoundQueuedMatchedExecution,
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    subject.validate_m_core_v02_execution_attempt_record(execution_a, successful_record)
    outcome = successful_record.successful_outcome
    assert outcome is not None
    assert successful_record.status is subject.ExecutionAttemptStatus.SUCCESS
    assert successful_record.completed_stage_ids == subject.STAGE_ORDER
    assert (
        tuple(evidence.stage_id for evidence in successful_record.completed_stage_evidence)
        == subject.STAGE_ORDER
    )
    assert tuple(successful_record.completed_stage_artifact_sha256_by_id) == (subject.STAGE_ORDER)
    assert successful_record.failure_evidence is None
    assert successful_record.scientific_result_payload_sha256 == (
        outcome.scientific_result_payload_sha256
    )
    assert successful_record.attempt_artifact_sha256 != (outcome.attempt_artifact_sha256)
    assert successful_record.raw_pair_member_role is (
        subject.RawPairMemberRole.REFERENCE_OR_PERTURBED
    )
    assert successful_record.logical_measurement_anchor_eligible is True
    assert successful_record.retry_overwrites_prior_attempt is False
    assert successful_record.execution_authorized is False
    assert successful_record.execution_scope == subject.SOFTWARE_VERIFICATION_FIXTURE
    assert (
        subject.qualify_m_core_v02_execution_attempt_for_raw_pairing(execution_a, successful_record)
        is outcome
    )
    assert (
        subject.qualify_m_core_v02_execution_attempt_as_logical_measurement_anchor(
            execution_a, successful_record
        )
        is outcome
    )


@pytest.mark.parametrize("failed_stage_id", subject.STAGE_ORDER)
def test_each_stage_failure_preserves_only_the_exact_completed_prefix(
    failed_stage_id: str,
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    stage_values = _successful_stage_values(execution_a, successful_record)
    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=failed_stage_id,
        stage_values=stage_values,
        exception=RuntimeError(f"injected at {failed_stage_id}"),
    )
    record = subject.run_m_core_v02_execution_attempt(execution_a)
    subject.validate_m_core_v02_execution_attempt_record(execution_a, record)
    expected_prefix = subject.STAGE_ORDER[: subject.STAGE_ORDER.index(failed_stage_id)]
    assert record.status is subject.ExecutionAttemptStatus.FAILED
    assert record.completed_stage_ids == expected_prefix
    assert tuple(evidence.stage_id for evidence in record.completed_stage_evidence) == (
        expected_prefix
    )
    assert tuple(record.completed_stage_artifact_sha256_by_id) == expected_prefix
    assert record.successful_outcome is None
    assert record.scientific_result_payload_sha256 is None
    assert record.raw_pair_member_role is subject.RawPairMemberRole.INELIGIBLE
    assert record.logical_measurement_anchor_eligible is False
    assert record.failure_evidence is not None
    assert record.failure_evidence.failed_stage_id == failed_stage_id
    assert record.failure_evidence.completed_stage_ids == expected_prefix
    assert record.failure_evidence.failure_class is (
        subject.ExecutionAttemptFailureClass.INTERNAL_FAILURE
    )
    assert not hasattr(record.failure_evidence, "scientific_result_payload_sha256")
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="ineligible"):
        subject.qualify_m_core_v02_execution_attempt_for_raw_pairing(execution_a, record)


@pytest.mark.parametrize(
    ("exception", "expected_class"),
    [
        (
            subject.MCoreV02ExecutionAttemptConfigurationError("configuration"),
            subject.ExecutionAttemptFailureClass.CONFIGURATION_FAILURE,
        ),
        (TypeError("validation"), subject.ExecutionAttemptFailureClass.VALIDATION_FAILURE),
        (
            FloatingPointError("numerical"),
            subject.ExecutionAttemptFailureClass.NUMERICAL_FAILURE,
        ),
        (OSError("resource"), subject.ExecutionAttemptFailureClass.RESOURCE_FAILURE),
        (RuntimeError("internal"), subject.ExecutionAttemptFailureClass.INTERNAL_FAILURE),
    ],
)
def test_failure_classes_are_stable_and_evidence_digests_are_retained(
    exception: Exception,
    expected_class: subject.ExecutionAttemptFailureClass,
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[0],
        stage_values=_successful_stage_values(execution_a, successful_record),
        exception=exception,
    )
    record = subject.run_m_core_v02_execution_attempt(execution_a)
    failure = record.failure_evidence
    assert failure is not None
    assert failure.failure_class is expected_class
    assert len(failure.error_payload_sha256) == 64
    assert len(failure.traceback_sha256) == 64
    assert len(failure.content_sha256) == 64
    assert record.scientific_result_payload_sha256 is None


def test_cross_attempt_science_is_host_neutral_but_artifacts_are_host_specific(
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    execution_b = _execution(suffix="HOST_B")
    record_b = subject.run_m_core_v02_execution_attempt(execution_b)
    assert record_b.status is subject.ExecutionAttemptStatus.SUCCESS
    assert successful_record.semantic_identity.content_sha256 == (
        record_b.semantic_identity.content_sha256
    )
    assert successful_record.scientific_result_payload_sha256 == (
        record_b.scientific_result_payload_sha256
    )
    assert successful_record.attempt_identity.content_sha256 != (
        record_b.attempt_identity.content_sha256
    )
    assert successful_record.attempt_artifact_sha256 != record_b.attempt_artifact_sha256
    assert successful_record.successful_outcome is not None
    assert record_b.successful_outcome is not None
    assert successful_record.successful_outcome.attempt_artifact_sha256 != (
        record_b.successful_outcome.attempt_artifact_sha256
    )


def test_admission_identity_is_attempt_specific_but_scientific_result_is_not(
    successful_record: subject.BoundExecutionAttemptRecord,
    execution_a: bound.BoundQueuedMatchedExecution,
) -> None:
    attempt_fields = _attempt_fields(suffix="HOST_A")
    attempt_fields["admission_receipt_sha256"] = "7" * 64
    changed_attempt = bound.construct_m_core_v02_software_verification_attempt_identity(
        execution_a.semantic_identity,
        **attempt_fields,
    )
    changed_execution = replace(execution_a, attempt_identity=changed_attempt)
    changed_record = subject.run_m_core_v02_execution_attempt(changed_execution)
    assert changed_record.status is subject.ExecutionAttemptStatus.SUCCESS
    assert changed_record.scientific_result_payload_sha256 == (
        successful_record.scientific_result_payload_sha256
    )
    assert changed_record.attempt_identity.content_sha256 != (
        successful_record.attempt_identity.content_sha256
    )
    assert changed_record.attempt_artifact_sha256 != successful_record.attempt_artifact_sha256


def test_g3_reference_support_is_reference_only_and_not_a_logical_measurement_anchor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configuration, artifacts = roster.construct_m_core_phase1_roster_v02()
    support_row = next(
        row
        for row in artifacts["execution_rows.jsonl"]
        if row["planned_grid_role"] == "G3_REFERENCE_SUPPORT"
    )
    support_execution = bound.construct_m_core_v02_bound_execution(
        support_row["execution_unit_id"],
        restriction_structure_id="PF0_CROSS_FIFO_NONE",
        operating_point_id="U_ON_0_800_DEMAND",
        **_attempt_fields(suffix="G3_REFERENCE_SUPPORT"),
    )
    role, anchor_eligible = subject._successful_pairing_qualification(support_execution)
    assert role is subject.RawPairMemberRole.REFERENCE_ONLY
    assert anchor_eligible is False

    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[0],
        stage_values={},
        exception=RuntimeError("support attempt failed before validation completed"),
    )
    failed = subject.run_m_core_v02_execution_attempt(support_execution)
    assert failed.raw_pair_member_role is subject.RawPairMemberRole.INELIGIBLE
    assert failed.logical_measurement_anchor_eligible is False


def test_retry_binds_failed_prior_without_overwriting_it(
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    stage_values = _successful_stage_values(execution_a, successful_record)
    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[0],
        stage_values=stage_values,
        exception=RuntimeError("first attempt failure"),
    )
    first = subject.run_m_core_v02_execution_attempt(execution_a)
    first_artifact_sha256 = first.attempt_artifact_sha256
    execution_b = _execution(suffix="RETRY_B")
    second = subject.run_m_core_v02_execution_attempt(execution_b, retry_of=first)
    assert first.status is subject.ExecutionAttemptStatus.FAILED
    assert second.status is subject.ExecutionAttemptStatus.FAILED
    assert second.retry_index == 1
    assert second.retry_of_attempt_sha256 == first.attempt_identity.content_sha256
    assert second.retry_parent_record_artifact_sha256 == first.attempt_artifact_sha256
    assert second.retry_parent_failure_evidence_sha256 == (first.failure_evidence.content_sha256)
    assert second.retry_parent_status is subject.ExecutionAttemptStatus.FAILED
    assert second.retry_parent_retry_index == 0
    assert second.attempt_identity.content_sha256 != first.attempt_identity.content_sha256
    assert second.attempt_artifact_sha256 != first.attempt_artifact_sha256
    assert first.attempt_artifact_sha256 == first_artifact_sha256
    assert first.retry_overwrites_prior_attempt is False
    assert second.retry_overwrites_prior_attempt is False


def test_retry_rejects_success_same_attempt_and_different_semantic_identity(
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    execution_b = _execution(suffix="RETRY_REJECTIONS")
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="failed prior"):
        subject.run_m_core_v02_execution_attempt(execution_b, retry_of=successful_record)

    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[0],
        stage_values=_successful_stage_values(execution_a, successful_record),
        exception=RuntimeError("failed parent"),
    )
    failed = subject.run_m_core_v02_execution_attempt(execution_a)
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="distinct"):
        subject.run_m_core_v02_execution_attempt(execution_a, retry_of=failed)
    different_semantic = _execution(
        suffix="DIFFERENT_SEMANTIC",
        operating_point_id="U_ON_0_600_DEMAND",
    )
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="semantic"):
        subject.run_m_core_v02_execution_attempt(different_semantic, retry_of=failed)


def test_success_failed_exclusivity_and_raw_pairing_qualification_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[0],
        stage_values=_successful_stage_values(execution_a, successful_record),
        exception=RuntimeError("failed evidence"),
    )
    failed = subject.run_m_core_v02_execution_attempt(execution_a)
    assert failed.failure_evidence is not None
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="mutually"):
        replace(successful_record, failure_evidence=failed.failure_evidence)
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="scientific"):
        replace(failed, scientific_result_payload_sha256="0" * 64)
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="ineligible"):
        replace(
            failed,
            raw_pair_member_role=subject.RawPairMemberRole.REFERENCE_ONLY,
        )
    with pytest.raises(TypeError, match="status"):
        replace(successful_record, status="SUCCESS")  # type: ignore[arg-type]


def test_stage_prefix_failure_stage_and_retry_types_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[2],
        stage_values=_successful_stage_values(execution_a, successful_record),
        exception=RuntimeError("prefix fixture"),
    )
    failed = subject.run_m_core_v02_execution_attempt(execution_a)
    assert failed.failure_evidence is not None
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="prefix"):
        replace(failed, completed_stage_ids=(subject.STAGE_ORDER[1],))
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="successor"):
        replace(
            failed.failure_evidence,
            failed_stage_id=subject.STAGE_ORDER[3],
        )
    with pytest.raises(TypeError, match="exact int"):
        replace(successful_record, retry_index=True)
    with pytest.raises(bound.MCoreV02FormalExecutionHeld, match="scope"):
        replace(successful_record, execution_scope="FORMAL_RESEARCH_EXECUTION")
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="authorize"):
        replace(successful_record, execution_authorized=True)


def test_mappingproxy_inputs_are_snapshotted_against_backing_mutation(
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    backing = dict(successful_record.completed_stage_artifact_sha256_by_id)
    proxy = MappingProxyType(backing)
    rebuilt = replace(
        successful_record,
        completed_stage_artifact_sha256_by_id=proxy,
    )
    backing[subject.STAGE_ORDER[0]] = "0" * 64
    assert rebuilt.completed_stage_artifact_sha256_by_id[subject.STAGE_ORDER[0]] != ("0" * 64)
    assert tuple(rebuilt.completed_stage_artifact_sha256_by_id) == subject.STAGE_ORDER


def test_failure_evidence_digest_and_attempt_record_digest_cannot_be_forged(
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[1],
        stage_values=_successful_stage_values(execution_a, successful_record),
        exception=RuntimeError("digest fixture"),
    )
    failed = subject.run_m_core_v02_execution_attempt(execution_a)
    assert failed.failure_evidence is not None
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="content digest"):
        replace(failed.failure_evidence, content_sha256="0" * 64)
    with pytest.raises(subject.MCoreV02ExecutionAttemptValidationError, match="artifact digest"):
        replace(failed, attempt_artifact_sha256="0" * 64)

    forged_evidence = list(failed.completed_stage_evidence)
    forged_evidence[0] = replace(forged_evidence[0], artifact_sha256="0" * 64)
    forged_artifacts = MappingProxyType({subject.STAGE_ORDER[0]: "0" * 64})
    failure = failed.failure_evidence
    failure_payload = subject._failure_payload(
        configuration_sha256=failure.configuration_sha256,
        semantic_sha256=failure.semantic_sha256,
        attempt_sha256=failure.attempt_sha256,
        failure_class=failure.failure_class,
        failed_stage_id=failure.failed_stage_id,
        completed_stage_ids=failure.completed_stage_ids,
        completed_stage_artifact_sha256_by_id=forged_artifacts,
        exception_type_id=failure.exception_type_id,
        exception_message=failure.exception_message,
        error_payload_sha256=failure.error_payload_sha256,
        traceback_sha256=failure.traceback_sha256,
    )
    forged_failure = replace(
        failure,
        completed_stage_artifact_sha256_by_id=forged_artifacts,
        content_sha256=subject._sha256(subject._canonical_bytes(failure_payload)),
    )
    resigned = subject._record_artifact_sha256(
        contract=subject.load_m_core_v02_execution_attempt_contract(),
        execution=execution_a,
        status=failed.status,
        retry_index=failed.retry_index,
        retry_of_attempt_sha256=failed.retry_of_attempt_sha256,
        retry_parent_record_artifact_sha256=(failed.retry_parent_record_artifact_sha256),
        retry_parent_failure_evidence_sha256=(failed.retry_parent_failure_evidence_sha256),
        retry_parent_status=failed.retry_parent_status,
        retry_parent_retry_index=failed.retry_parent_retry_index,
        completed_stage_ids=failed.completed_stage_ids,
        stage_artifacts=forged_artifacts,
        scientific_result_payload_sha256=None,
        failure_evidence=forged_failure,
        raw_pair_member_role=failed.raw_pair_member_role,
        logical_measurement_anchor_eligible=False,
    )
    with pytest.raises(
        subject.MCoreV02ExecutionAttemptValidationError,
        match="stage evidence artifact drifted",
    ):
        replace(
            failed,
            completed_stage_evidence=tuple(forged_evidence),
            completed_stage_artifact_sha256_by_id=forged_artifacts,
            failure_evidence=forged_failure,
            attempt_artifact_sha256=resigned,
        )


def test_completed_stage_artifact_cannot_be_changed_and_consistently_resigned(
    execution_a: bound.BoundQueuedMatchedExecution,
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    evidence = list(successful_record.completed_stage_evidence)
    forged_pre = replace(evidence[1], artifact_sha256="0" * 64)
    evidence[1] = forged_pre
    artifacts = dict(successful_record.completed_stage_artifact_sha256_by_id)
    artifacts[subject.STAGE_ORDER[1]] = "0" * 64
    frozen_artifacts = MappingProxyType(artifacts)
    resigned = _resigned_record_artifact(
        execution_a,
        successful_record,
        stage_artifacts=frozen_artifacts,
    )
    with pytest.raises(
        subject.MCoreV02ExecutionAttemptValidationError,
        match="stage evidence artifact drifted",
    ):
        replace(
            successful_record,
            completed_stage_evidence=tuple(evidence),
            completed_stage_artifact_sha256_by_id=frozen_artifacts,
            attempt_artifact_sha256=resigned,
        )

    outcome = successful_record.successful_outcome
    assert outcome is not None
    wrong_pre_evidence = subject._build_completed_stage_evidence(
        execution_a,
        stage_id=subject.STAGE_ORDER[1],
        component=outcome.analysis_result,
    )
    evidence = list(successful_record.completed_stage_evidence)
    evidence[1] = wrong_pre_evidence
    artifacts = dict(successful_record.completed_stage_artifact_sha256_by_id)
    artifacts[subject.STAGE_ORDER[1]] = wrong_pre_evidence.artifact_sha256
    frozen_artifacts = MappingProxyType(artifacts)
    forged_record = replace(
        successful_record,
        completed_stage_evidence=tuple(evidence),
        completed_stage_artifact_sha256_by_id=frozen_artifacts,
        attempt_artifact_sha256=_resigned_record_artifact(
            execution_a,
            successful_record,
            stage_artifacts=frozen_artifacts,
        ),
    )
    with pytest.raises(
        subject.MCoreV02ExecutionAttemptValidationError,
        match="retained PRE_EVENT_SIMULATED evidence disagrees with successful outcome",
    ):
        subject.validate_m_core_v02_execution_attempt_record(
            execution_a,
            forged_record,
        )


def test_operation_success_then_stage_artifact_failure_keeps_prior_prefix(
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
    successful_record: subject.BoundExecutionAttemptRecord,
) -> None:
    outcome = successful_record.successful_outcome
    assert outcome is not None
    operation_completed = False

    def cached_pre(
        _execution: bound.BoundQueuedMatchedExecution,
    ) -> object:
        nonlocal operation_completed
        operation_completed = True
        return outcome.pre_event_result

    original_artifact = subject._stage_artifact_sha256

    def artifact_failure(
        execution: bound.BoundQueuedMatchedExecution,
        *,
        stage_id: str,
        component_identity: object,
    ) -> str:
        if stage_id == subject.STAGE_ORDER[1]:
            assert operation_completed is True
            raise RuntimeError("artifact construction failed after PRE_EVENT operation")
        return original_artifact(
            execution,
            stage_id=stage_id,
            component_identity=component_identity,
        )

    monkeypatch.setattr(bound, "run_m_core_v02_pre_event_software_fixture", cached_pre)
    monkeypatch.setattr(subject, "_stage_artifact_sha256", artifact_failure)
    record = subject.run_m_core_v02_execution_attempt(execution_a)
    subject.validate_m_core_v02_execution_attempt_record(execution_a, record)
    assert record.status is subject.ExecutionAttemptStatus.FAILED
    assert record.completed_stage_ids == (subject.STAGE_ORDER[0],)
    assert tuple(item.stage_id for item in record.completed_stage_evidence) == (
        subject.STAGE_ORDER[0],
    )
    assert record.failure_evidence is not None
    assert record.failure_evidence.failed_stage_id == subject.STAGE_ORDER[1]


def test_exception_text_changes_only_failure_and_attempt_evidence(
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
) -> None:
    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[0],
        stage_values={},
        exception=RuntimeError("failure message alpha"),
    )
    alpha = subject.run_m_core_v02_execution_attempt(execution_a)
    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[0],
        stage_values={},
        exception=RuntimeError("failure message beta"),
    )
    beta = subject.run_m_core_v02_execution_attempt(execution_a)
    assert alpha.scientific_result_payload_sha256 is None
    assert beta.scientific_result_payload_sha256 is None
    assert alpha.failure_evidence is not None
    assert beta.failure_evidence is not None
    assert alpha.failure_evidence.error_payload_sha256 != (
        beta.failure_evidence.error_payload_sha256
    )
    assert alpha.failure_evidence.content_sha256 != beta.failure_evidence.content_sha256
    assert alpha.failure_evidence.traceback_sha256 != beta.failure_evidence.traceback_sha256
    assert alpha.attempt_artifact_sha256 != beta.attempt_artifact_sha256


def test_multihop_retry_requires_complete_unambiguous_failed_parent_chain(
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
) -> None:
    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[0],
        stage_values={},
        exception=RuntimeError("root failed"),
    )
    root = subject.run_m_core_v02_execution_attempt(execution_a)
    execution_b = _execution(suffix="RETRY_LEVEL_1")
    level_1 = subject.run_m_core_v02_execution_attempt(execution_b, retry_of=root)
    execution_c = _execution(suffix="RETRY_LEVEL_2")
    level_2 = subject.run_m_core_v02_execution_attempt(
        execution_c,
        retry_of=level_1,
        retry_ancestor_chain=(root,),
    )
    assert level_2.retry_index == 2
    assert level_2.retry_parent_retry_index == 1
    assert level_2.retry_parent_record_artifact_sha256 == level_1.attempt_artifact_sha256
    assert level_1.failure_evidence is not None
    assert level_2.retry_parent_failure_evidence_sha256 == (level_1.failure_evidence.content_sha256)
    subject.validate_m_core_v02_execution_attempt_record(
        execution_c,
        level_2,
        retry_parent_chain=(root, level_1),
    )
    with pytest.raises(
        subject.MCoreV02ExecutionAttemptValidationError,
        match="complete persisted parent chain",
    ):
        subject.validate_m_core_v02_execution_attempt_record(execution_c, level_2)
    with pytest.raises(
        subject.MCoreV02ExecutionAttemptValidationError,
        match="start at index zero|retry edge",
    ):
        subject.validate_m_core_v02_execution_attempt_record(
            execution_c,
            level_2,
            retry_parent_chain=(level_1, root),
        )


def test_failure_traceback_sink_receives_the_bytes_bound_by_the_record(
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
) -> None:
    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[0],
        stage_values={},
        exception=FloatingPointError("worker trace capture"),
    )
    captured: list[bytes] = []
    record = subject.run_m_core_v02_execution_attempt(
        execution_a, failure_traceback_sink=captured.append
    )
    assert record.status is subject.ExecutionAttemptStatus.FAILED
    assert len(captured) == 1
    assert b"FloatingPointError: worker trace capture" in captured[0]
    assert hashlib.sha256(captured[0]).hexdigest() == record.failure_evidence.traceback_sha256


def test_failure_traceback_sink_error_is_an_output_error(
    monkeypatch: pytest.MonkeyPatch,
    execution_a: bound.BoundQueuedMatchedExecution,
) -> None:
    _inject_failure_with_cached_prefix(
        monkeypatch,
        failed_stage_id=subject.STAGE_ORDER[0],
        stage_values={},
        exception=FloatingPointError("model failure before output failure"),
    )

    def disk_full(raw: bytes) -> None:
        assert b"model failure before output failure" in raw
        raise OSError("traceback disk full")

    with pytest.raises(OSError, match="traceback disk full"):
        subject.run_m_core_v02_execution_attempt(execution_a, failure_traceback_sink=disk_full)
