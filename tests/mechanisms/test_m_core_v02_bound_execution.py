from __future__ import annotations

import hashlib
import json
from dataclasses import fields, replace
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest

from cascade_pinn.mechanisms import m_core_phase1_roster_v02 as roster
from cascade_pinn.mechanisms import m_core_v02_bound_execution as subject
from cascade_pinn.physics import queued_network
from cascade_pinn.physics.network import NetworkLink, SynchronousNetworkCTM

CAPACITY_ON = (
    "EXECUTION::G0::CANONICAL::EVENT::MATCHED_RETURN_ON::FREE::PRIMARY_EXIT::SHORT_LINEAR::E0500"
)
CAPACITY_OFF_UPSTREAM = (
    "EXECUTION::G0::CANONICAL::EVENT::MATCHED_RETURN_OFF::FREE::UPSTREAM::SHORT_LINEAR::E0500"
)
INITIAL_ON = (
    "EXECUTION::G0::CANONICAL::INITIAL::MATCHED_RETURN_ON::FREE::UPSTREAM_BUMP::NO_EVENT::E0010"
)
ZERO_ON = "EXECUTION::G0::CANONICAL::EVENT::ZERO::MATCHED_RETURN_ON::FREE"
INITIAL_ZERO_ON = "EXECUTION::G0::CANONICAL::INITIAL::ZERO::MATCHED_RETURN_ON::FREE::NO_EVENT"


def _attempt_fields(*, suffix: str = "A") -> dict[str, str]:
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
    execution_unit_id: str = CAPACITY_ON,
    *,
    restriction: str = "PF1_NESTED_TWO_STRIP",
    operating: str = "U_ON_0_800_DEMAND",
    suffix: str = "A",
) -> subject.BoundQueuedMatchedExecution:
    return subject.construct_m_core_v02_bound_execution(
        execution_unit_id,
        restriction_structure_id=restriction,
        operating_point_id=operating,
        **_attempt_fields(suffix=suffix),
    )


def _resign_semantic(
    identity: subject.MCoreV02ExecutionSemanticIdentity,
    **changes: object,
) -> subject.MCoreV02ExecutionSemanticIdentity:
    values = {
        field.name: getattr(identity, field.name)
        for field in fields(subject.MCoreV02ExecutionSemanticIdentity)
        if field.name != "content_sha256"
    }
    values.update(changes)
    return subject.MCoreV02ExecutionSemanticIdentity(
        **values,
        content_sha256=subject._semantic_digest_from_fields(values),
    )


def _pre_result_on_network(
    execution: subject.BoundQueuedMatchedExecution,
    network: SynchronousNetworkCTM,
) -> queued_network.QueuedNetworkSimulationResult:
    return queued_network.run_queued_synchronous_network(
        network,
        execution.initial_densities,
        source_link_ids=execution.source_link_ids,
        sink_link_ids=execution.sink_link_ids,
        class_ids=execution.vehicle_class_ids,
        lane_counts=execution.lane_counts,
        initial_queues=np.zeros((1, 1), dtype=np.float64),
        arrival_rates=execution.pre_event_arrival_rates,
        start_time=0.0,
    )


def test_contract_is_exact_path_byte_bound_and_deeply_frozen(tmp_path: Path) -> None:
    contract = subject.load_m_core_v02_bound_execution_contract()
    assert contract.sha256 == hashlib.sha256(contract.path.read_bytes()).hexdigest()
    assert contract.path == subject.M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH
    assert isinstance(contract.document, MappingProxyType)
    assert contract.document["execution_authorized"] is False
    assert contract.document["scientific_scope"]["network_meaning"] == (
        "road_transportation_network_only"
    )
    with pytest.raises(TypeError):
        contract.document["status"] = "FORGED"  # type: ignore[index]

    copy_path = tmp_path / contract.path.name
    copy_path.write_bytes(contract.path.read_bytes())
    with pytest.raises(subject.MCoreV02BoundExecutionConfigurationError, match="canonical"):
        subject.load_m_core_v02_bound_execution_contract(copy_path)


def test_mappingproxy_backing_and_runtime_digest_drift_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contract = subject.load_m_core_v02_bound_execution_contract()
    backing = dict(contract.document)
    proxy = MappingProxyType(backing)
    backing["status"] = "FORGED"
    with pytest.raises(subject.MCoreV02BoundExecutionConfigurationError):
        subject.MCoreV02BoundExecutionContract(contract.path, contract.sha256, proxy)

    monkeypatch.setattr(subject, "M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256", "0" * 64)
    with pytest.raises(subject.MCoreV02BoundExecutionConfigurationError, match="runtime"):
        subject.load_m_core_v02_bound_execution_contract()


@pytest.mark.parametrize(
    ("time", "recovery", "expected"),
    [
        (1.9999999999999998, "ABRUPT", 0.0),
        (2.0, "ABRUPT", 0.5),
        (3.9999999999999996, "ABRUPT", 0.5),
        (4.0, "ABRUPT", 0.0),
        (4.0, "SHORT_LINEAR", 0.5),
        (4.5, "SHORT_LINEAR", 0.25),
        (5.0, "SHORT_LINEAR", 0.0),
        (4.0, "LONG_LINEAR", 0.5),
        (6.0, "LONG_LINEAR", 0.25),
        (8.0, "LONG_LINEAR", 0.0),
    ],
)
def test_capacity_loss_schedule_is_right_continuous(
    time: float, recovery: str, expected: float
) -> None:
    assert (
        subject.capacity_loss_at(
            time,
            epsilon=0.5,
            recovery_id=recovery,
            event_location_id="PRIMARY_EXIT",
        )
        == expected
    )


def test_event_mapping_changes_only_one_target_and_never_movement_one() -> None:
    assert subject.event_factors_at(
        2.0,
        epsilon=0.5,
        recovery_id="SHORT_LINEAR",
        event_location_id="UPSTREAM",
    ) == (0.5, 1.0, 1.0, 1.0, 1.0)
    assert subject.event_factors_at(
        2.0,
        epsilon=0.5,
        recovery_id="SHORT_LINEAR",
        event_location_id="FEEDBACK_RETURN",
    ) == (1.0, 1.0, 0.5, 1.0, 1.0)
    with pytest.raises(TypeError):
        subject.capacity_loss_at(2, epsilon=0.5, recovery_id="ABRUPT", event_location_id="UPSTREAM")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        subject.capacity_loss_at(
            2.0, epsilon=True, recovery_id="ABRUPT", event_location_id="UPSTREAM"
        )  # type: ignore[arg-type]


def test_bound_object_binds_all_contracts_and_complete_union_tensor() -> None:
    execution = _execution()
    subject.validate_m_core_v02_bound_execution(execution)
    semantic = execution.semantic_identity
    assert semantic.roster_execution_unit_id == CAPACITY_ON
    assert semantic.scientific_execution_id.endswith(
        "RESTRICTION::PF1_NESTED_TWO_STRIP::OPERATING::U_ON_0_800_DEMAND"
    )
    assert semantic.pre_event_signal_plan_sha256 != semantic.analysis_signal_plan_sha256
    assert semantic.pre_event_union_controller_sha256 != (semantic.analysis_union_controller_sha256)
    assert execution.vehicle_class_ids == ("AGGREGATE_VEHICLE_CLASS",)
    assert execution.execution_authorized is False
    assert execution.execution_scope == subject.SOFTWARE_VERIFICATION_FIXTURE
    assert execution.raw_pair_member_role == "REFERENCE_OR_PERTURBED"
    assert execution.logical_measurement_anchor_eligible is True
    node_a, node_b = execution.network.junctions
    assert node_a.factors_at(2.0).tolist() == [1.0, 1.0]
    assert node_b.mutual_restriction_intervals.shape == (1, 3, 3, 2)
    assert np.array_equal(
        node_b.mutual_restriction_intervals,
        execution.partial_fifo_restriction.structure.union_tensor,
    )
    assert node_b.mutual_restriction_intervals.shape != (
        *execution.partial_fifo_restriction.active_tensor.shape,
    )


def test_semantic_and_attempt_identity_are_separate() -> None:
    first = _execution(suffix="A")
    second = _execution(suffix="B")
    assert first.semantic_identity.content_sha256 == second.semantic_identity.content_sha256
    assert first.attempt_identity.content_sha256 != second.attempt_identity.content_sha256
    assert first.attempt_identity.source_archive_sha256 == "1" * 64
    assert first.attempt_identity.dependency_closure_manifest_sha256 == "3" * 64


@pytest.mark.parametrize(
    "forbidden_field",
    ["host_completion_receipt_sha256", "runtime_receipt_sha256"],
)
def test_pre_result_attempt_identity_rejects_post_result_receipt_kwargs(
    forbidden_field: str,
) -> None:
    execution = _execution()
    attempt_fields = _attempt_fields(suffix="FORBIDDEN")
    attempt_fields[forbidden_field] = "6" * 64
    with pytest.raises(TypeError, match=forbidden_field):
        subject.construct_m_core_v02_software_verification_attempt_identity(
            execution.semantic_identity,
            **attempt_fields,
        )


def test_pre_result_identity_schema_and_configuration_forbid_post_result_receipts() -> None:
    execution = _execution()
    identity = execution.attempt_identity
    assert identity.identity_phase == subject.PRE_RESULT_IDENTITY_PHASE
    assert tuple(field.name for field in fields(subject.ExecutionAttemptIdentity)) == (
        *subject.PRE_RESULT_ATTEMPT_DIGEST_FIELDS,
        "content_sha256",
    )
    payload = subject._attempt_payload(identity)
    assert tuple(payload) == subject.PRE_RESULT_ATTEMPT_DIGEST_FIELDS
    assert "host_completion_receipt_sha256" not in payload
    assert "runtime_receipt_sha256" not in payload

    for forbidden_field in ("host_completion_receipt_sha256", "runtime_receipt_sha256"):
        document = json.loads(subject.M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH.read_text("utf-8"))
        document["attempt_identity"][forbidden_field] = "0" * 64
        with pytest.raises(
            subject.MCoreV02BoundExecutionConfigurationError,
            match="post-result receipt fields",
        ):
            subject._validate_document(document)


def test_admission_receipt_changes_preidentity_and_artifact_but_not_science() -> None:
    first_execution = _execution(
        ZERO_ON,
        restriction="PF0_CROSS_FIFO_NONE",
        suffix="ADMISSION",
    )
    changed_fields = _attempt_fields(suffix="ADMISSION")
    changed_fields["admission_receipt_sha256"] = "7" * 64
    second_attempt = subject.construct_m_core_v02_software_verification_attempt_identity(
        first_execution.semantic_identity,
        **changed_fields,
    )
    second_execution = replace(first_execution, attempt_identity=second_attempt)

    first = subject.run_m_core_v02_two_segment_software_fixture(first_execution)
    second = subject.run_m_core_v02_two_segment_software_fixture(second_execution)
    assert first.semantic_sha256 == second.semantic_sha256
    assert first.scientific_result_payload_sha256 == second.scientific_result_payload_sha256
    assert first.attempt_sha256 != second.attempt_sha256
    assert first.attempt_artifact_sha256 != second.attempt_artifact_sha256


def test_formal_scope_and_critical_boundary_are_held() -> None:
    with pytest.raises(subject.MCoreV02FormalExecutionHeld, match="formal"):
        subject.construct_m_core_v02_bound_execution(
            CAPACITY_ON,
            restriction_structure_id="PF0_CROSS_FIFO_NONE",
            operating_point_id="U_ON_0_800_DEMAND",
            execution_scope="FORMAL_RESEARCH_EXECUTION",
            **_attempt_fields(),
        )
    with pytest.raises(subject.MCoreV02FormalExecutionHeld, match="analytic-only"):
        _execution(operating="U_ON_1_000_BOUNDARY")


def test_legacy_roster_rows_are_rejected() -> None:
    with pytest.raises(subject.MCoreV02BoundExecutionValidationError, match="legacy"):
        _execution("EXECUTION::G0::LEGACY::DAG::E0500")


def test_initial_state_direction_is_applied_at_t0_and_requires_separate_pre_runs() -> None:
    execution = _execution(INITIAL_ON)
    assert execution.initial_state_perturbation is not None
    assert execution.pre_event_state_policy == (
        "REFERENCE_AND_PERTURBED_MUST_RUN_PRE_EVENT_SEPARATELY_FROM_THEIR_T0_STATES"
    )
    assert any(
        not np.array_equal(execution.initial_densities[link], execution.base_state.densities[link])
        for link in subject.LINK_ORDER
    )
    assert execution.semantic_identity.applied_capacity_event_epsilon == 0.0


def test_analysis_t2_diagnostic_uses_true_demand_sources_and_exogenous_k() -> None:
    execution = _execution()
    diagnostic = subject.compute_m_core_v02_analysis_boundary_diagnostic(
        execution,
        execution.initial_densities,
        external_queue=0.3,
        boundary_index=0,
        terminal_arrival_rate=execution.source_arrival_rate,
    )
    node_a = diagnostic.network_flows.node_flows["A"]
    node_b = diagnostic.network_flows.node_flows["B"]
    assert diagnostic.model_time == 2.0
    assert diagnostic.source_available_rate == 0.3 / execution.network.dt + 0.2
    assert diagnostic.demand[0] == node_a.raw_incoming_demands[0]
    assert diagnostic.demand[1] == node_a.raw_incoming_demands[1]
    assert np.array_equal(
        diagnostic.demand[2:],
        node_b.raw_incoming_demands[0]
        * np.asarray(execution.matched_arm.turning_ratios_in_b_order),
    )
    assert diagnostic.demand[3] == 0.0
    assert diagnostic.signal_factors.tolist() == [1.0, 1.0, 1.0, 0.0, 1.0]
    assert diagnostic.event_factors.tolist() == [1.0, 1.0, 1.0, 1.0, 0.5]
    assert diagnostic.nominal_movement_capacity.tolist() == [0.5, 0.5, 0.25, 0.0, 0.25]
    assert diagnostic.exogenous_effective_movement_capacity.tolist() == [
        0.5,
        0.5,
        0.25,
        0.0,
        0.125,
    ]
    assert diagnostic.integrated_into_interval_totals is False


def test_upstream_event_affects_only_node_a_first_movement_k() -> None:
    execution = _execution(CAPACITY_OFF_UPSTREAM)
    diagnostic = subject.compute_m_core_v02_analysis_boundary_diagnostic(
        execution,
        execution.initial_densities,
        external_queue=0.0,
        boundary_index=0,
        terminal_arrival_rate=execution.source_arrival_rate,
    )
    assert diagnostic.event_factors.tolist() == [0.5, 1.0, 1.0, 1.0, 1.0]
    assert diagnostic.exogenous_effective_movement_capacity.tolist() == [
        0.25,
        0.5,
        0.0,
        0.25,
        0.25,
    ]
    assert subject.analytic_pre_event_static_threshold_if_applicable(execution) is None


def test_terminal_dry_run_never_calls_step_and_preserves_nonzero_queue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    execution = _execution()

    def forbidden_step(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("terminal dry-run called step")

    monkeypatch.setattr(SynchronousNetworkCTM, "step", forbidden_step)
    terminal = subject.compute_m_core_v02_terminal_boundary_dry_run(
        execution,
        execution.initial_densities,
        final_external_queue=0.375,
        terminal_arrival_rate=execution.source_arrival_rate,
    )
    assert terminal.segment_id == "ANALYSIS"
    assert terminal.boundary_index == execution.analysis_signal_plan.step_count
    assert terminal.model_time == 10.0
    assert terminal.final_external_queue == 0.375
    assert terminal.diagnostic.source_available_rate == 0.375 / execution.network.dt + 0.2
    assert terminal.density_state_advanced is False
    assert terminal.external_queue_advanced is False
    assert terminal.cumulative_ledgers_advanced is False
    assert terminal.terminal_flux_integrated is False


def test_formal_pre_event_wrapper_passes_bound_initial_queue_to_shared_adapter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    execution = _execution()
    captured: dict[str, object] = {}

    def intercept_adapter(**kwargs: object) -> None:
        captured.update(kwargs)
        raise RuntimeError("adapter intercepted")

    monkeypatch.setattr(
        subject,
        "run_m_core_v02_queued_segment_software_adapter",
        intercept_adapter,
    )
    with pytest.raises(RuntimeError, match="adapter intercepted"):
        subject.run_m_core_v02_pre_event_software_fixture(execution)
    assert captured["initial_external_queue"] is execution.initial_external_queue
    assert captured["segment_id"] == "PRE_EVENT"


def test_analysis_cumulative_coordinates_reset_and_integrate_only_n_intervals() -> None:
    execution = _execution()
    count = execution.analysis_signal_plan.step_count
    admitted = np.full(count, 0.2, dtype=np.float64)
    discharged = np.full((count, 2), 0.1, dtype=np.float64)
    evidence = subject.accumulate_m_core_v02_analysis_cumulative_flows(
        execution, admitted, discharged
    )
    assert evidence.cumulative_admitted[0] == 0.0
    assert evidence.cumulative_discharged[0].tolist() == [0.0, 0.0]
    assert evidence.cumulative_admitted[-1] == pytest.approx(1.6)
    assert evidence.cumulative_discharged[-1].tolist() == pytest.approx([0.8, 0.8])
    assert evidence.terminal_dry_run_integrated is False
    expected_admitted = subject.accumulate_m_core_v02_interval_rates_fsum(
        admitted[:, None],
        dt=execution.network.dt,
    )[:, 0]
    expected_discharged = subject.accumulate_m_core_v02_interval_rates_fsum(
        discharged,
        dt=execution.network.dt,
    )
    assert evidence.cumulative_admitted.tobytes() == expected_admitted.tobytes()
    assert evidence.cumulative_discharged.tobytes() == expected_discharged.tobytes()
    with pytest.raises(ValueError, match="exactly N"):
        subject.accumulate_m_core_v02_analysis_cumulative_flows(
            execution,
            np.full(count + 1, 0.2, dtype=np.float64),
            np.full((count + 1, 2), 0.1, dtype=np.float64),
        )


def test_arrival_only_overlay_and_threshold_scope() -> None:
    lower = _execution(operating="U_ON_0_600_DEMAND", suffix="LOW")
    upper = _execution(operating="U_ON_0_900_DEMAND", suffix="HIGH")
    subject.validate_m_core_v02_arrival_only_overlay(lower, upper)
    assert lower.source_arrival_rate == 0.15
    assert upper.source_arrival_rate == 0.225
    assert subject.analytic_pre_event_static_threshold_if_applicable(lower) == 0.4


def test_writable_or_wrong_class_terminal_evidence_fails_closed() -> None:
    execution = _execution()
    writable = {
        link: np.array(values, copy=True) for link, values in execution.initial_densities.items()
    }
    with pytest.raises(TypeError, match="immutable"):
        subject.compute_m_core_v02_terminal_boundary_dry_run(
            execution,
            writable,
            final_external_queue=0.0,
            terminal_arrival_rate=execution.source_arrival_rate,
        )
    with pytest.raises(ValueError, match="vehicle_class_ids"):
        replace(execution, vehicle_class_ids=("AGGREGATE_VEHICLE",))


def test_g3_reference_support_rows_are_bindable_without_becoming_hash_selected() -> None:
    _config, artifacts = roster.construct_m_core_phase1_roster_v02()
    support = next(
        row
        for row in artifacts["execution_rows.jsonl"]
        if row["planned_grid_role"] == "G3_REFERENCE_SUPPORT"
    )
    assert support["g3_candidate_selected"] is False
    execution = _execution(support["execution_unit_id"], suffix="G3REF")
    assert execution.semantic_identity.solver_grid_id == "G3"
    assert (
        execution.semantic_identity.roster_canonical_scenario_id == support["canonical_scenario_id"]
    )
    assert execution.raw_pair_member_role == "REFERENCE_ONLY"
    assert execution.semantic_identity.raw_pair_member_role == "REFERENCE_ONLY"
    assert execution.logical_measurement_anchor_eligible is False
    assert execution.semantic_identity.logical_measurement_anchor_eligible is False
    with pytest.raises(subject.MCoreV02BoundExecutionValidationError, match="raw-pair role"):
        replace(execution, raw_pair_member_role="REFERENCE_OR_PERTURBED")

    selected = next(
        row
        for row in artifacts["execution_rows.jsonl"]
        if row["planned_grid_role"] == "G3_HASH_SELECTED_SENTINEL"
    )
    selected_execution = _execution(selected["execution_unit_id"], suffix="G3SELECTED")
    assert selected_execution.raw_pair_member_role == "REFERENCE_OR_PERTURBED"
    assert selected_execution.logical_measurement_anchor_eligible is True


def test_two_segment_fixture_binds_n_plus_one_diagnostics_and_three_digest_layers() -> None:
    execution = _execution(ZERO_ON, restriction="PF0_CROSS_FIFO_NONE", suffix="RUN")
    outcome = subject.run_m_core_v02_two_segment_software_fixture(execution)
    subject.validate_m_core_v02_software_verification_outcome(execution, outcome)
    assert outcome.pre_event_result.times[0] == 0.0
    assert outcome.pre_event_result.times[-1] == 2.0
    assert outcome.analysis_result.times[0] == 2.0
    assert outcome.analysis_result.times[-1] == 10.0
    assert len(outcome.analysis_boundary_diagnostics) == (
        execution.analysis_signal_plan.step_count + 1
    )
    assert outcome.analysis_boundary_diagnostics[-1] is outcome.terminal_boundary.diagnostic
    assert outcome.semantic_sha256 == execution.semantic_identity.content_sha256
    assert outcome.scientific_result_payload_sha256 != outcome.attempt_artifact_sha256
    assert outcome.execution_authorized is False
    rebuilt = subject.assemble_m_core_v02_software_verification_outcome(
        execution,
        pre_event_result=outcome.pre_event_result,
        analysis_initial_state=outcome.analysis_initial_state,
        analysis_result=outcome.analysis_result,
        analysis_cumulative_flow=outcome.analysis_cumulative_flow,
        analysis_boundary_diagnostics=outcome.analysis_boundary_diagnostics,
        terminal_boundary=outcome.terminal_boundary,
    )
    assert rebuilt.scientific_result_payload_sha256 == (outcome.scientific_result_payload_sha256)
    assert rebuilt.attempt_artifact_sha256 == outcome.attempt_artifact_sha256
    with pytest.raises(TypeError, match="pre_event_result"):
        subject.assemble_m_core_v02_software_verification_outcome(
            execution,
            pre_event_result=object(),  # type: ignore[arg-type]
            analysis_initial_state=outcome.analysis_initial_state,
            analysis_result=outcome.analysis_result,
            analysis_cumulative_flow=outcome.analysis_cumulative_flow,
            analysis_boundary_diagnostics=outcome.analysis_boundary_diagnostics,
            terminal_boundary=outcome.terminal_boundary,
        )
    forged_queue = 0.375
    forged_queue_initial = subject.AnalysisInitialStateBinding(
        semantic_sha256=outcome.analysis_initial_state.semantic_sha256,
        attempt_sha256=outcome.analysis_initial_state.attempt_sha256,
        pre_event_result_binding_sha256=(
            outcome.analysis_initial_state.pre_event_result_binding_sha256
        ),
        analysis_initial_densities=(outcome.analysis_initial_state.analysis_initial_densities),
        analysis_initial_external_queue=forged_queue,
        analysis_cumulative_admitted_initial=0.0,
        analysis_cumulative_discharged_initial=(
            outcome.analysis_initial_state.analysis_cumulative_discharged_initial
        ),
        content_sha256=subject._analysis_initial_binding_digest(
            semantic_sha256=outcome.analysis_initial_state.semantic_sha256,
            pre_event_result_binding_sha256=(
                outcome.analysis_initial_state.pre_event_result_binding_sha256
            ),
            densities=outcome.analysis_initial_state.analysis_initial_densities,
            queue=forged_queue,
        ),
    )
    with pytest.raises(ValueError, match="PRE_EVENT terminal queue"):
        subject.run_m_core_v02_analysis_software_fixture(
            execution,
            outcome.pre_event_result,
            forged_queue_initial,
        )
    with pytest.raises(ValueError, match="PRE_EVENT terminal queue"):
        subject.assemble_m_core_v02_software_verification_outcome(
            execution,
            pre_event_result=outcome.pre_event_result,
            analysis_initial_state=forged_queue_initial,
            analysis_result=outcome.analysis_result,
            analysis_cumulative_flow=outcome.analysis_cumulative_flow,
            analysis_boundary_diagnostics=outcome.analysis_boundary_diagnostics,
            terminal_boundary=outcome.terminal_boundary,
        )

    forged_density_values = dict(outcome.analysis_initial_state.analysis_initial_densities)
    changed_source = np.array(forged_density_values["SOURCE"], copy=True)
    changed_source[0] += 0.001
    forged_density_values["SOURCE"] = subject._readonly(
        changed_source,
        name="forged_analysis_initial_source",
        ndim=1,
    )
    forged_densities = MappingProxyType(forged_density_values)
    forged_density_initial = subject.AnalysisInitialStateBinding(
        semantic_sha256=outcome.analysis_initial_state.semantic_sha256,
        attempt_sha256=outcome.analysis_initial_state.attempt_sha256,
        pre_event_result_binding_sha256=(
            outcome.analysis_initial_state.pre_event_result_binding_sha256
        ),
        analysis_initial_densities=forged_densities,
        analysis_initial_external_queue=(
            outcome.analysis_initial_state.analysis_initial_external_queue
        ),
        analysis_cumulative_admitted_initial=0.0,
        analysis_cumulative_discharged_initial=(
            outcome.analysis_initial_state.analysis_cumulative_discharged_initial
        ),
        content_sha256=subject._analysis_initial_binding_digest(
            semantic_sha256=outcome.analysis_initial_state.semantic_sha256,
            pre_event_result_binding_sha256=(
                outcome.analysis_initial_state.pre_event_result_binding_sha256
            ),
            densities=forged_densities,
            queue=outcome.analysis_initial_state.analysis_initial_external_queue,
        ),
    )
    with pytest.raises(ValueError, match="PRE_EVENT terminal state"):
        subject.run_m_core_v02_analysis_software_fixture(
            execution,
            outcome.pre_event_result,
            forged_density_initial,
        )
    with pytest.raises(ValueError, match="PRE_EVENT terminal state"):
        subject.assemble_m_core_v02_software_verification_outcome(
            execution,
            pre_event_result=outcome.pre_event_result,
            analysis_initial_state=forged_density_initial,
            analysis_result=outcome.analysis_result,
            analysis_cumulative_flow=outcome.analysis_cumulative_flow,
            analysis_boundary_diagnostics=outcome.analysis_boundary_diagnostics,
            terminal_boundary=outcome.terminal_boundary,
        )


def test_same_numerical_result_across_attempts_has_one_scientific_digest() -> None:
    first_execution = _execution(
        ZERO_ON,
        restriction="PF0_CROSS_FIFO_NONE",
        suffix="HOST_A",
    )
    second_execution = _execution(
        ZERO_ON,
        restriction="PF0_CROSS_FIFO_NONE",
        suffix="HOST_B",
    )
    first = subject.run_m_core_v02_two_segment_software_fixture(first_execution)
    second = subject.run_m_core_v02_two_segment_software_fixture(second_execution)
    assert first.semantic_sha256 == second.semantic_sha256
    assert first.scientific_result_payload_sha256 == second.scientific_result_payload_sha256
    assert first.attempt_sha256 != second.attempt_sha256
    assert first.attempt_artifact_sha256 != second.attempt_artifact_sha256


def test_boundary_diagnostic_rejects_demand_capacity_and_dormant_zero_forgery() -> None:
    execution = _execution()
    diagnostic = subject.compute_m_core_v02_analysis_boundary_diagnostic(
        execution,
        execution.initial_densities,
        external_queue=0.0,
        boundary_index=0,
        terminal_arrival_rate=execution.source_arrival_rate,
    )
    demand_bound_flow = np.array(diagnostic.realized_flow, copy=True)
    demand_bound_flow[0] = diagnostic.demand[0] + 2.0e-14
    with pytest.raises(ValueError, match="exceeds demand"):
        replace(
            diagnostic,
            realized_flow=subject._readonly(
                demand_bound_flow,
                name="forged_demand_bound_flow",
                ndim=1,
            ),
        )

    capacity_only_demand = np.array(diagnostic.demand, copy=True)
    capacity_only_demand[4] = 0.2
    capacity_bound_flow = np.array(diagnostic.realized_flow, copy=True)
    capacity_bound_flow[4] = diagnostic.exogenous_effective_movement_capacity[4] + 2.0e-14
    with pytest.raises(ValueError, match="exogenous effective movement capacity"):
        replace(
            diagnostic,
            demand=subject._readonly(
                capacity_only_demand,
                name="forged_capacity_bound_demand",
                ndim=1,
            ),
            realized_flow=subject._readonly(
                capacity_bound_flow,
                name="forged_capacity_bound_flow",
                ndim=1,
            ),
        )

    negative_zero_demand = np.array(diagnostic.demand, copy=True)
    negative_zero_demand[3] = -0.0
    with pytest.raises(ValueError, match="exact positive zero"):
        replace(
            diagnostic,
            demand=subject._readonly(
                negative_zero_demand,
                name="forged_negative_zero_demand",
                ndim=1,
            ),
        )


def test_resigned_semantic_cannot_change_roster_dose_or_operating_arrival() -> None:
    execution = _execution()
    dose_forgery = _resign_semantic(
        execution.semantic_identity,
        epsilon_label="0.250",
        epsilon_milli=250,
        epsilon=0.25,
        applied_capacity_event_epsilon=0.25,
    )
    dose_attempt = subject.construct_m_core_v02_software_verification_attempt_identity(
        dose_forgery,
        **_attempt_fields(suffix="FORGED_DOSE"),
    )
    with pytest.raises(subject.MCoreV02BoundExecutionValidationError, match="roster"):
        replace(
            execution,
            semantic_identity=dose_forgery,
            attempt_identity=dose_attempt,
        )

    forged_arrival = 0.225
    arrival_forgery = _resign_semantic(
        execution.semantic_identity,
        source_arrival_label="0.225",
        source_arrival_milli=225,
        source_arrival_binary64_hex=forged_arrival.hex(),
        pre_event_arrival_interval_array_sha256=subject._array_sha256(
            subject._readonly(
                np.full(execution.pre_event_arrival_rates.shape, forged_arrival),
                name="forged_pre_arrivals",
                ndim=3,
            )
        ),
        analysis_arrival_interval_array_sha256=subject._array_sha256(
            subject._readonly(
                np.full(execution.analysis_arrival_rates.shape, forged_arrival),
                name="forged_analysis_arrivals",
                ndim=3,
            )
        ),
    )
    arrival_attempt = subject.construct_m_core_v02_software_verification_attempt_identity(
        arrival_forgery,
        **_attempt_fields(suffix="FORGED_ARRIVAL"),
    )
    forged_pre = subject._readonly(
        np.full(execution.pre_event_arrival_rates.shape, forged_arrival),
        name="forged_pre_arrivals",
        ndim=3,
    )
    forged_analysis = subject._readonly(
        np.full(execution.analysis_arrival_rates.shape, forged_arrival),
        name="forged_analysis_arrivals",
        ndim=3,
    )
    forged_network = subject._construct_executable_network(
        arm=execution.matched_arm,
        restriction=execution.partial_fifo_restriction,
        source_arrival_rate=forged_arrival,
        applied_capacity_event_epsilon=(execution.semantic_identity.applied_capacity_event_epsilon),
        event_location_id=execution.semantic_identity.event_location_id,
        recovery_id=execution.semantic_identity.recovery_id,
    )
    with pytest.raises(ValueError, match="operating point"):
        replace(
            execution,
            semantic_identity=arrival_forgery,
            attempt_identity=arrival_attempt,
            source_arrival_rate=forged_arrival,
            pre_event_arrival_rates=forged_pre,
            analysis_arrival_rates=forged_analysis,
            network=forged_network,
        )


def test_bound_and_result_networks_are_cross_bound_to_matched_physics() -> None:
    execution = _execution(ZERO_ON)
    source = execution.network.links[0]
    forged_source = NetworkLink(
        link_id=source.link_id,
        fd=source.fd,
        length=2.0,
        n_cells=source.n_cells,
        upstream_node=source.upstream_node,
        downstream_node=source.downstream_node,
    )
    forged_geometry_network = SynchronousNetworkCTM(
        links=(forged_source, *execution.network.links[1:]),
        junctions=execution.network.junctions,
        dt=execution.network.dt,
        source_demands=execution.network.source_demands,
        sink_supplies=execution.network.sink_supplies,
        mass_balance_tolerance=execution.network.mass_balance_tolerance,
        require_acyclic=execution.network.require_acyclic,
    )
    with pytest.raises(subject.MCoreV02BoundExecutionValidationError, match="geometry"):
        replace(execution, network=forged_geometry_network)

    wrong_geometry_result = _pre_result_on_network(execution, forged_geometry_network)
    with pytest.raises(subject.MCoreV02BoundExecutionValidationError, match="replay-spec"):
        subject.bind_m_core_v02_analysis_initial_state(execution, wrong_geometry_result)

    wrong_sink_network = SynchronousNetworkCTM(
        links=execution.network.links,
        junctions=execution.network.junctions,
        dt=execution.network.dt,
        source_demands=execution.network.source_demands,
        sink_supplies={sink_id: 0.01 for sink_id in execution.sink_link_ids},
        mass_balance_tolerance=execution.network.mass_balance_tolerance,
        require_acyclic=execution.network.require_acyclic,
    )
    wrong_sink_result = _pre_result_on_network(execution, wrong_sink_network)
    with pytest.raises(subject.MCoreV02BoundExecutionValidationError, match="sink supply"):
        subject.bind_m_core_v02_analysis_initial_state(execution, wrong_sink_result)


def test_pre_event_pairing_is_bitwise_shared_only_for_capacity_family() -> None:
    zero_capacity = _execution(ZERO_ON, suffix="ZERO_CAPACITY")
    positive_capacity = _execution(CAPACITY_ON, suffix="POSITIVE_CAPACITY")
    zero_capacity_result = subject.run_m_core_v02_pre_event_software_fixture(zero_capacity)
    positive_capacity_result = subject.run_m_core_v02_pre_event_software_fixture(positive_capacity)
    assert zero_capacity_result.ordered_identity_binding_sha256 == (
        positive_capacity_result.ordered_identity_binding_sha256
    )
    assert np.array_equal(zero_capacity_result.queues[-1], positive_capacity_result.queues[-1])
    assert all(
        np.array_equal(
            zero_capacity_result.link_densities[link_id][-1],
            positive_capacity_result.link_densities[link_id][-1],
        )
        for link_id in subject.LINK_ORDER
    )

    zero_initial = _execution(INITIAL_ZERO_ON, suffix="ZERO_INITIAL")
    positive_initial = _execution(INITIAL_ON, suffix="POSITIVE_INITIAL")
    zero_initial_result = subject.run_m_core_v02_pre_event_software_fixture(zero_initial)
    positive_initial_result = subject.run_m_core_v02_pre_event_software_fixture(positive_initial)
    assert zero_initial_result.ordered_identity_binding_sha256 != (
        positive_initial_result.ordered_identity_binding_sha256
    )
    assert any(
        not np.array_equal(
            zero_initial_result.link_densities[link_id][-1],
            positive_initial_result.link_densities[link_id][-1],
        )
        for link_id in subject.LINK_ORDER
    )


def test_analysis_handoff_and_cumulative_origins_reject_negative_zero() -> None:
    execution = _execution(ZERO_ON)
    forged_initial_values = dict(execution.initial_densities)
    changed_return = np.array(forged_initial_values["FEEDBACK_RETURN"], copy=True)
    assert changed_return[0].hex() == (0.0).hex()
    changed_return[0] = -0.0
    forged_initial_values["FEEDBACK_RETURN"] = subject._readonly(
        changed_return,
        name="negative_zero_initial_density",
        ndim=1,
    )
    with pytest.raises(ValueError, match="positive zero"):
        replace(execution, initial_densities=MappingProxyType(forged_initial_values))

    pre_result = subject.run_m_core_v02_pre_event_software_fixture(execution)
    initial = subject.bind_m_core_v02_analysis_initial_state(execution, pre_result)
    negative_zero_pair = subject._readonly(
        np.asarray((-0.0, 0.0), dtype=np.float64),
        name="negative_zero_pair",
        ndim=1,
    )
    with pytest.raises(ValueError, match="positive zero"):
        replace(initial, analysis_cumulative_discharged_initial=negative_zero_pair)
    with pytest.raises(ValueError, match="negative zero"):
        replace(initial, analysis_cumulative_admitted_initial=-0.0)

    count = execution.analysis_signal_plan.step_count
    cumulative = subject.accumulate_m_core_v02_analysis_cumulative_flows(
        execution,
        np.zeros(count, dtype=np.float64),
        np.zeros((count, 2), dtype=np.float64),
    )
    forged_admitted = np.array(cumulative.cumulative_admitted, copy=True)
    forged_admitted[0] = -0.0
    with pytest.raises(ValueError, match="positive zero"):
        replace(
            cumulative,
            cumulative_admitted=subject._readonly(
                forged_admitted,
                name="negative_zero_cumulative_admitted",
                ndim=1,
            ),
        )

    nonzero_queue = 0.375
    nonzero_digest = subject._analysis_initial_binding_digest(
        semantic_sha256=initial.semantic_sha256,
        pre_event_result_binding_sha256=initial.pre_event_result_binding_sha256,
        densities=initial.analysis_initial_densities,
        queue=nonzero_queue,
    )
    preserved = subject.AnalysisInitialStateBinding(
        semantic_sha256=initial.semantic_sha256,
        attempt_sha256=initial.attempt_sha256,
        pre_event_result_binding_sha256=initial.pre_event_result_binding_sha256,
        analysis_initial_densities=initial.analysis_initial_densities,
        analysis_initial_external_queue=nonzero_queue,
        analysis_cumulative_admitted_initial=0.0,
        analysis_cumulative_discharged_initial=subject._readonly(
            np.zeros(2, dtype=np.float64),
            name="positive_zero_discharge_origin",
            ndim=1,
        ),
        content_sha256=nonzero_digest,
    )
    assert preserved.analysis_initial_external_queue == nonzero_queue


@pytest.mark.parametrize("field", ["segments", "formal_execution_holds", "attempt_identity"])
def test_critical_configuration_semantics_fail_closed_before_freezing(field: str) -> None:
    document = json.loads(subject.M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH.read_text("utf-8"))
    if field == "segments":
        document[field]["ANALYSIS"]["end_time"] = 9.0
    elif field == "formal_execution_holds":
        document[field]["formal_execution_authorized"] = True
    else:
        document[field]["result_digest_layers"]["semantic_sha256"] = "FORGED"
    with pytest.raises(subject.MCoreV02BoundExecutionConfigurationError):
        subject._validate_document(document)


def test_u60_u80_u90_operating_matrix_is_frozen_and_u100_is_excluded() -> None:
    matrix = subject.construct_m_core_v02_operating_point_execution_matrix()
    subject.validate_m_core_v02_operating_point_execution_matrix(matrix)
    assert len(matrix.canonical_roster_execution_unit_ids) == 2973
    assert len(matrix.legacy_execution_unit_ids) == 26
    assert len(matrix.matched_partial_fifo_execution_keys) == 8919
    assert len(matrix.scientific_execution_ids) == 26757
    assert len(matrix.measurement_scheduled_scientific_execution_ids) == 26613
    assert len(matrix.primary_scientific_execution_ids) == 8919
    assert len(matrix.supporting_scientific_execution_ids) == 17838
    assert len(matrix.g3_reference_support_scientific_execution_ids) == 144
    assert (
        len(
            set(matrix.measurement_scheduled_scientific_execution_ids)
            & set(matrix.g3_reference_support_scientific_execution_ids)
        )
        == 0
    )
    assert matrix.reference_support_excluded_from_measurement_and_pooling is True
    assert matrix.execution_semantics_are_scientific_samples is False
    assert matrix.runtime_attempts_are_scientific_samples is False
    assert all(
        item.endswith("::OPERATING::U_ON_0_800_DEMAND")
        for item in matrix.primary_scientific_execution_ids
    )
    assert all("U_ON_1_000_BOUNDARY" not in item for item in matrix.scientific_execution_ids)
    assert all(
        legacy_id not in scientific_id
        for legacy_id in matrix.legacy_execution_unit_ids
        for scientific_id in matrix.scientific_execution_ids
    )
    assert matrix.execution_authorized is False


@pytest.mark.parametrize("operating", ["U_ON_0_600_DEMAND", "U_ON_0_900_DEMAND"])
def test_supporting_operating_points_bind_before_execution(operating: str) -> None:
    execution = _execution(operating=operating, suffix=operating)
    subject.validate_m_core_v02_bound_execution(execution)
    assert execution.semantic_identity.operating_point_id == operating
    assert execution.execution_authorized is False
