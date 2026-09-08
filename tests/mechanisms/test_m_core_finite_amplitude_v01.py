from __future__ import annotations

import copy

import numpy as np
import pytest

import cascade_pinn.mechanisms.m_core_finite_amplitude_v01 as campaign
from cascade_pinn.physics.integrated_signal_network import NetworkSignalPlan


@pytest.fixture(scope="module")
def report() -> dict:
    return campaign.run_m_core_finite_amplitude_development_v01()


def test_configuration_binds_true_loss_and_retains_scientific_limits() -> None:
    config = campaign.load_m_core_v01_configuration()
    document = config.document

    assert config.sha256 == campaign.M_CORE_V01_CONFIG_SHA256
    assert document["scientific_scope"]["domain"] == ("urban_road_traffic_network_signal_control")
    assert document["source_binding"]["reference_policy_id"] == "candidate_branch_open"
    assert document["input_perturbation"]["target_outgoing_link_id"] == "primary_sink"
    assert (
        document["road_traffic_network_design"]["topology_contrast_identifies_cycle_effect"]
        is False
    )
    assert document["sensitivity_design"]["solver_grid_convergence_evaluated"] is False
    assert document["feedback_viability"]["status"] == "NOT_IMPLEMENTED_NOT_EVALUATED"


def test_event_schedule_has_warmup_impairment_and_linear_recovery() -> None:
    config = campaign.load_m_core_v01_configuration()
    arm = campaign._source_arms(config)["CYCLE"]
    binding = campaign._event_binding(arm, 1.0, config)
    reference = binding.reference_plan
    event = binding.event_plan
    target_index = campaign._target_movement_index(reference, config)
    target = reference.configuration.movements[target_index]
    branch = next(
        movement
        for movement in reference.configuration.movements
        if movement.outgoing_link_id == "branch"
    )

    reference_values = [row[target] for row in reference.incident_factor_by_step]
    event_values = [row[target] for row in event.incident_factor_by_step]
    branch_values = [row[branch] for row in event.incident_factor_by_step]

    assert all(value == 1.0 for value in reference_values)
    assert event_values[:10] == [1.0] * 10
    assert event_values[10:30] == [0.0] * 20
    assert event_values[30] == 0.0
    assert event_values[39] == pytest.approx(0.9)
    assert event_values[40:] == [1.0] * 10
    assert np.all(np.diff(event_values[30:40]) > 0.0)
    assert branch_values == [1.0] * 50
    assert reference.request_by_step[40:] == (None,) * 10
    assert binding.audit_record()["time_grid"]["interval_semantics"] == (
        "left_closed_right_open_step_intervals"
    )
    assert campaign._mechanical_epsilon(reference, event, config) == 1.0


def test_non_target_schedule_drift_fails_the_paired_invariant() -> None:
    config = campaign.load_m_core_v01_configuration()
    arm = campaign._source_arms(config)["DAG"]
    binding = campaign._event_binding(arm, 0.5, config)
    reference = binding.reference_plan
    event = binding.event_plan
    branch = next(
        movement
        for movement in reference.configuration.movements
        if movement.outgoing_link_id == "branch"
    )
    rows = [dict(row) for row in event.incident_factor_by_step]
    rows[11][branch] = 0.75
    drifted = NetworkSignalPlan(
        event.node_id,
        event.configuration,
        event.initial_phase_id,
        event.request_by_step,
        tuple(rows),
    )

    invariants = campaign._paired_invariant_results(arm, reference, drifted, 0.5, config)

    assert invariants["all_non_target_incident_capacity_factors_including_branch_movement"] is False
    assert not all(invariants.values())


def test_complete_matrix_retains_full_simulations_and_claim_boundaries(report: dict) -> None:
    assert report["status"] == "DEVELOPMENT_COMPLETE"
    assert len(report["simulations"]) == 10
    assert len(report["measurements"]) == 720
    assert report["cycle_effect_identified"] is False
    assert report["causal_effect_claimed"] is False
    assert report["empirical_evidence_claimed"] is False
    assert report["solver_grid_convergence_evaluated"] is False
    assert report["feedback_viability_evaluated"] is False
    assert report["seconds_per_model_time_unit"] is None
    assert "does not explicitly accumulate" in report["residual_limitation"]

    for simulation in report["simulations"]:
        assert simulation["retained"] is True
        assert simulation["epsilon_matches_paired_schedule"] is True
        assert simulation["paired_invariants_all_pass"] is True
        assert simulation["total_delay_or_unserved_demand_interpretation_allowed"] is False
        evidence = simulation["retained_simulation_evidence"]
        assert len(evidence["model_time_coordinates"]) == 51
        assert evidence["road_link_order"] == [
            "source",
            "trunk",
            "branch",
            "primary_sink",
        ]
        assert all(len(history) == 51 for history in evidence["link_density_histories"].values())
        assert len(evidence["source_configured_demand_rate_history"]) == 50
        assert len(evidence["source_admitted_rate_history"]) == 50
        assert len(evidence["target_incident_capacity_factor_schedule"]) == 50
        assert evidence["source_plan_extension"]["extension_step_interval"] == [40, 50]
        assert evidence["event_bridge_audit_record"]["scientific_evidence"] is False
        assert all(count == 0 for count in evidence["hard_constraint_violation_counts"].values())
        assert evidence["mass_balance"]["maximum_absolute_cumulative_residual"] < 1e-12


def test_sensitivity_matrix_has_primary_domain_norms_windows_and_true_weights(
    report: dict,
) -> None:
    identities = {
        (
            row["active_set_id"],
            row["norm_order"],
            row["observation_grid_stride"],
            row["time_window_id"],
        )
        for row in report["measurements"]
    }
    assert len(identities) == 3 * 3 * 2 * 4
    assert {item[1] for item in identities} == {"1", "2", "positive_infinity"}
    assert {item[2] for item in identities} == {1, 2}
    primary = next(
        row
        for row in report["measurements"]
        if row["topology_context"] == "DAG"
        and row["declared_epsilon"] == 0.5
        and row["active_set_id"] == "upstream_source_trunk_cells"
        and row["norm_order"] == "2"
        and row["observation_grid_stride"] == 2
        and row["time_window_id"] == "post_onset_to_horizon"
    )
    assert primary["active_set_analysis_role"].startswith("PRIMARY_EXCLUDES")
    assert primary["time_weighting_verified"] == (
        "explicit_trapezoidal_on_selected_model_time_grid"
    )
    # The frozen T1 model uses dt=0.1 model-time units: 40 model steps span 4.0.
    assert primary["amplification"]["time_weight_sum"] == pytest.approx(4.0)


def test_zero_dose_and_null_signed_results_are_retained_not_promoted(report: dict) -> None:
    zero = [row for row in report["measurements"] if row["declared_epsilon"] == 0.0]
    assert len(zero) == 144
    assert all(row["amplification"]["degenerate"] for row in zero)
    assert report["summary"]["degenerate_measurement_count"] == 144
    assert report["summary"]["nondegenerate_measurement_count"] == 576
    assert report["topology_context_patterns"][0]["classification"] == "NULL_PRESENT"
    assert report["topology_context_patterns"][0]["retained"] is True


@pytest.mark.parametrize(
    ("dag", "cycle", "expected"),
    [
        (0.0, 1.0, "NULL_PRESENT"),
        (1.0, 2.0, "NONREVERSAL_BOTH_POSITIVE_BURDEN_PROXY"),
        (-1.0, -2.0, "NONREVERSAL_BOTH_NEGATIVE_BURDEN_PROXY"),
        (1.0, -1.0, "DAG_POSITIVE_CYCLE_NEGATIVE_REVERSAL"),
        (-1.0, 1.0, "DAG_NEGATIVE_CYCLE_POSITIVE_REVERSAL"),
        (None, 1.0, "ERROR_OR_NOT_ASSESSED"),
    ],
)
def test_signed_pattern_classifier_retains_null_reversal_nonreversal_and_error(
    dag: float | None, cycle: float | None, expected: str
) -> None:
    assert campaign.classify_topology_signed_boundary_pattern(dag, cycle) == expected


def test_one_execution_failure_is_retained_without_dropping_the_matrix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = campaign.run_integrated_signal_network

    def fail_one(base_network, initial_densities, plans):
        plan = plans[0]
        target = next(
            movement
            for movement in plan.configuration.movements
            if movement.outgoing_link_id == "primary_sink"
        )
        target_minimum = min(row[target] for row in plan.incident_factor_by_step)
        if base_network.require_acyclic is False and target_minimum == 0.5:
            raise RuntimeError("retained synthetic execution failure")
        return original(base_network, initial_densities, plans)

    monkeypatch.setattr(campaign, "run_integrated_signal_network", fail_one)
    failed = campaign.run_m_core_finite_amplitude_development_v01()

    assert failed["status"] == "DEVELOPMENT_COMPLETE_WITH_RETAINED_ERRORS"
    assert len(failed["simulations"]) == 10
    error = next(
        row
        for row in failed["simulations"]
        if row["topology_context"] == "CYCLE" and row["declared_epsilon"] == 0.5
    )
    assert error["execution_status"] == "ERROR"
    assert error["retained_simulation_evidence"] is None
    affected = [
        row
        for row in failed["measurements"]
        if row["topology_context"] == "CYCLE" and row["declared_epsilon"] == 0.5
    ]
    assert len(affected) == 72
    assert all(row["measurement_status"] == "ERROR" for row in affected)
    pattern = next(
        row for row in failed["topology_context_patterns"] if row["declared_epsilon"] == 0.5
    )
    assert pattern["classification"] == "ERROR_OR_NOT_ASSESSED"


def _reseal(report: dict) -> None:
    report["report_content_sha256"] = campaign._canonical_sha256(
        campaign._report_without_seal(report)
    )


def test_structure_only_validation_accepts_complete_report(report: dict) -> None:
    campaign.validate_m_core_finite_amplitude_v01_report(
        report,
        perform_numerical_replay=False,
    )


@pytest.mark.parametrize(
    "tamper_kind",
    [
        "empty_simulation_matrix",
        "extra_evidence_leaf",
        "extra_amplification_leaf",
        "simulation_boolean_dose_alias",
        "measurement_boolean_stride_alias",
        "huge_self_consistent_residuals",
    ],
)
def test_structure_only_validation_rejects_canonical_rehashed_schema_tampering(
    report: dict, tamper_kind: str
) -> None:
    tampered = copy.deepcopy(report)
    if tamper_kind == "empty_simulation_matrix":
        tampered["simulations"] = []
    elif tamper_kind == "extra_evidence_leaf":
        evidence = tampered["simulations"][0]["retained_simulation_evidence"]
        evidence["forged_numeric_leaf"] = 1.0
        evidence["evidence_content_sha256"] = campaign._canonical_sha256(
            {key: value for key, value in evidence.items() if key != "evidence_content_sha256"}
        )
    elif tamper_kind == "extra_amplification_leaf":
        tampered["measurements"][0]["amplification"]["forged_numeric_leaf"] = 1.0
    elif tamper_kind == "simulation_boolean_dose_alias":
        tampered["simulations"][0]["declared_epsilon"] = False
    elif tamper_kind == "measurement_boolean_stride_alias":
        tampered["measurements"][0]["observation_grid_stride"] = True
    else:
        evidence = tampered["simulations"][0]["retained_simulation_evidence"]
        mass_balance = evidence["mass_balance"]
        mass_balance["step_balance_residuals"] = [1_000_000.0] * 50
        mass_balance["cumulative_balance_residuals"] = [
            1_000_000.0 * (index + 1) for index in range(50)
        ]
        mass_balance["maximum_absolute_step_residual"] = 1_000_000.0
        mass_balance["maximum_absolute_cumulative_residual"] = 50_000_000.0
        evidence["evidence_content_sha256"] = campaign._canonical_sha256(
            {key: value for key, value in evidence.items() if key != "evidence_content_sha256"}
        )
    _reseal(tampered)

    with pytest.raises(campaign.MCoreReportError):
        campaign.validate_m_core_finite_amplitude_v01_report(
            tampered,
            perform_numerical_replay=False,
        )


def test_plan_construction_error_defaults_are_locked_in_structure_only_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = campaign._event_binding

    def fail_one(arm, epsilon, config):
        if arm.network.require_acyclic is True and epsilon == 0.125:
            raise RuntimeError("retained synthetic plan-construction failure")
        return original(arm, epsilon, config)

    monkeypatch.setattr(campaign, "_event_binding", fail_one)
    failed = campaign.run_m_core_finite_amplitude_development_v01()
    monkeypatch.setattr(campaign, "_event_binding", original)
    campaign.validate_m_core_finite_amplitude_v01_report(
        failed,
        perform_numerical_replay=False,
    )
    tampered = copy.deepcopy(failed)
    target = next(
        row
        for row in tampered["simulations"]
        if row["topology_context"] == "DAG" and row["declared_epsilon"] == 0.125
    )
    target["mechanically_computed_normalized_epsilon"] = 0.25
    _reseal(tampered)

    with pytest.raises(campaign.MCoreReportError, match="plan-construction failure prefix"):
        campaign.validate_m_core_finite_amplitude_v01_report(
            tampered,
            perform_numerical_replay=False,
        )

    unreachable = copy.deepcopy(failed)
    target = next(
        row
        for row in unreachable["simulations"]
        if row["topology_context"] == "DAG" and row["declared_epsilon"] == 0.125
    )
    config = campaign.load_m_core_v01_configuration()
    arm = campaign._source_arms(config)["DAG"]
    binding = campaign._event_binding(arm, 0.125, config)
    invariants = campaign._paired_invariant_results(
        arm,
        binding.reference_plan,
        binding.event_plan,
        0.125,
        config,
    )
    target.update(
        {
            "mechanically_computed_normalized_epsilon": 0.125,
            "schedule_audit": campaign._schedule_audit(
                binding.reference_plan, binding.event_plan, config
            ),
            "epsilon_matches_paired_schedule": True,
            "paired_invariant_results": invariants,
            "paired_invariants_all_pass": True,
            "paired_invariant_evidence_mode": {
                key: (
                    "CONSTRUCTION_OWNED_SHARED_NETWORK_OR_INITIAL_INPUT"
                    if key in set(campaign._INVARIANT_KEYS[:5])
                    else "DIRECT_EXACT_PLAN_COMPARISON"
                )
                for key in campaign._INVARIANT_KEYS
            },
        }
    )
    _reseal(unreachable)
    with pytest.raises(campaign.MCoreReportError, match="plan-construction failure prefix"):
        campaign.validate_m_core_finite_amplitude_v01_report(
            unreachable,
            perform_numerical_replay=False,
        )


def test_projection_error_uses_its_exact_distinct_schema(report: dict) -> None:
    row = copy.deepcopy(report["measurements"][0])
    row.update(
        {
            "measurement_status": "ERROR",
            "amplification": None,
            "time_weighting_verified": None,
            "error": {
                "stage": "trajectory_projection_or_amplification",
                "exception_type": "SyntheticProjectionError",
                "message": "retained synthetic projection failure",
            },
        }
    )
    config = campaign.load_m_core_v01_configuration()
    arm = campaign._source_arms(config)["DAG"]
    simulations_by_key = {
        (item["topology_context"], item["declared_epsilon"]): item for item in report["simulations"]
    }
    campaign._validate_measurement_structure(
        row,
        active_set=config.document["active_sets"][0],
        window=config.document["sensitivity_design"]["time_windows"][0],
        arm=arm,
        norm_order=1.0,
        simulations_by_key=simulations_by_key,
        config=config,
    )
    del row["time_weighting_verified"]
    with pytest.raises(campaign.MCoreReportError, match="trajectory-projection failure"):
        campaign._validate_measurement_structure(
            row,
            active_set=config.document["active_sets"][0],
            window=config.document["sensitivity_design"]["time_windows"][0],
            arm=arm,
            norm_order=1.0,
            simulations_by_key=simulations_by_key,
            config=config,
        )


@pytest.mark.parametrize(
    "tamper_kind",
    [
        "times",
        "density",
        "mass_balance",
        "target_schedule",
        "arm_digest",
        "amplification",
        "summary",
        "error_dependency",
        "signed_pattern",
        "status",
        "residual_limitation",
    ],
)
def test_report_validator_rejects_rehashed_semantic_tampering(
    report: dict, tamper_kind: str
) -> None:
    tampered = copy.deepcopy(report)
    simulation = tampered["simulations"][1]
    evidence = simulation["retained_simulation_evidence"]
    if tamper_kind == "times":
        evidence["model_time_coordinates"][1] += 0.01
    elif tamper_kind == "density":
        evidence["link_density_histories"]["source"][1][0] += 0.01
    elif tamper_kind == "mass_balance":
        evidence["mass_balance"]["step_balance_residuals"][0] += 0.01
    elif tamper_kind == "target_schedule":
        evidence["target_incident_capacity_factor_schedule"][10] += 0.01
    elif tamper_kind == "arm_digest":
        simulation["source_arm_definition_sha256"] = "0" * 64
    elif tamper_kind == "amplification":
        tampered["measurements"][72]["amplification"]["value"] += 0.01
    elif tamper_kind == "summary":
        tampered["summary"]["successful_measurement_count"] -= 1
    elif tamper_kind == "error_dependency":
        measurement = tampered["measurements"][72]
        measurement["measurement_status"] = "ERROR"
        measurement["amplification"] = None
        measurement.pop("time_weighting_verified")
        measurement["error"] = {
            "stage": "upstream_simulation",
            "exception_type": "UpstreamSimulationError",
            "message": "forged",
        }
    elif tamper_kind == "signed_pattern":
        tampered["topology_context_patterns"][1]["classification"] = "NULL_PRESENT"
    elif tamper_kind == "status":
        tampered["status"] = "DEVELOPMENT_COMPLETE_WITH_RETAINED_ERRORS"
    else:
        tampered["residual_limitation"] = "forged scientific interpretation"
    evidence["evidence_content_sha256"] = campaign._canonical_sha256(
        {key: value for key, value in evidence.items() if key != "evidence_content_sha256"}
    )
    _reseal(tampered)

    with pytest.raises(campaign.MCoreReportError):
        campaign.validate_m_core_finite_amplitude_v01_report(tampered)


@pytest.mark.parametrize("failing_stage", ["boundary_metrics", "retained_evidence"])
def test_post_execution_audit_failure_retains_complete_matrix(
    monkeypatch: pytest.MonkeyPatch, failing_stage: str
) -> None:
    function_name = {
        "boundary_metrics": "_cumulative_boundary_metrics",
        "retained_evidence": "_retained_simulation_evidence",
    }[failing_stage]
    original = getattr(campaign, function_name)

    def fail_one(*args, **kwargs):
        if failing_stage == "boundary_metrics":
            result = args[0]
            is_target = result.bound_network.require_acyclic is False
        else:
            arm, _result, binding = args[:3]
            target = next(
                movement
                for movement in binding.event_plan.configuration.movements
                if movement.outgoing_link_id == "primary_sink"
            )
            is_target = (
                arm.network.require_acyclic is False
                and min(row[target] for row in binding.event_plan.incident_factor_by_step) == 0.5
            )
        if is_target:
            raise RuntimeError(f"retained synthetic {failing_stage} failure")
        return original(*args, **kwargs)

    monkeypatch.setattr(campaign, function_name, fail_one)
    failed = campaign.run_m_core_finite_amplitude_development_v01()

    assert len(failed["simulations"]) == 10
    assert len(failed["measurements"]) == 720
    errors = [row for row in failed["simulations"] if row["execution_status"] == "ERROR"]
    assert errors
    assert all(row["error"]["stage"] == failing_stage for row in errors)
    for error in errors:
        affected = [
            row
            for row in failed["measurements"]
            if row["topology_context"] == error["topology_context"]
            and (
                row["declared_epsilon"] == error["declared_epsilon"]
                or error["declared_epsilon"] == 0.0
            )
        ]
        assert affected
        assert all(row["measurement_status"] == "ERROR" for row in affected)
