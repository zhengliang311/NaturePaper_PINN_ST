from __future__ import annotations

import base64
import hashlib
import json
import subprocess
import sys
from types import MappingProxyType

import pytest

from cascade_pinn.evaluation.fh1_finite_cluster_power_lab import (
    ARTIFACT_PURPOSE,
    FH1FiniteClusterPowerLabError,
    FH1FiniteClusterPowerResultV01,
    FH1FiniteClusterPowerScenarioV01,
    build_fh1_finite_cluster_power_scenario_v01,
    load_fh1_finite_cluster_power_result_v01,
    load_fh1_finite_cluster_power_scenario_v01,
    run_fh1_finite_cluster_power_lab_v01,
    validate_fh1_finite_cluster_power_result_v01,
    validate_fh1_finite_cluster_power_scenario_v01,
)


def _parameters() -> dict[str, object]:
    return {
        "scenario_id": "fh1-finite-cluster-unit-test",
        "scenario_source_sha256": "0" * 64,
        "simulation_code_sha256": "1" * 64,
        "design_plan_sha256": "2" * 64,
        "compute_environment_record_raw": b'{"environment":"unit-test"}\n',
        "city_parent_cluster_counts": (("city-a", 3), ("city-b", 3)),
        "city_failure_probability_multipliers": (
            ("city-a", 1.0),
            ("city-b", 1.0),
        ),
        "city_unknown_probability_multipliers": (
            ("city-a", 1.0),
            ("city-b", 1.0),
        ),
        "inference_cluster_level": "PARENT_CLUSTER",
        "dependence_analysis_mode": "MATCHED_REFERENCE_STRUCTURE",
        "successful_pair_brier_midpoint": 0.5,
        "city_beta_shape_a": 2.0,
        "city_beta_shape_b": 2.0,
        "city_shared_improvement_scale": 0.0,
        "parent_beta_shape_a": 2.0,
        "parent_beta_shape_b": 2.0,
        "parent_cluster_improvement_scale": 0.1,
        "structural_tie_probability": 0.1,
        "candidate_only_failure_probability": 0.01,
        "comparator_only_failure_probability": 0.02,
        "joint_failure_probability": 0.01,
        "unknown_endpoint_base_probability": 0.0,
        "unknown_endpoint_mnar_slope": 0.0,
        "unknown_endpoint_handling_rule": ("CURRENT_SCORE_BRIDGE_BLOCK_ANY_UNKNOWN"),
        "minimum_brier_reduction": 0.05,
        "target_brier_reduction": 0.15,
        "alpha": 0.1,
        "minimum_inference_clusters": 6,
        "maximum_candidate_failure_rate": 0.5,
        "monte_carlo_replicates": 16,
        "monte_carlo_seed": 1729,
        "monte_carlo_confidence_level": 0.99,
        "maximum_monte_carlo_error": 0.5,
        "minimum_evaluable_replicate_fraction": 0.5,
        "wcr_exact_rademacher_max_clusters": 12,
        "wcr_monte_carlo_draws": 999,
    }


def _scenario(**overrides: object) -> FH1FiniteClusterPowerScenarioV01:
    parameters = _parameters()
    parameters.update(overrides)
    return build_fh1_finite_cluster_power_scenario_v01(
        **parameters,  # type: ignore[arg-type]
    )


def _decoded(artifact: object) -> dict[str, object]:
    return json.loads(artifact.canonical_json_bytes())  # type: ignore[attr-defined]


def _rate(record: dict[str, object]) -> float | None:
    value = record["estimate_binary64_hex"]
    return None if value is None else float.fromhex(value)  # type: ignore[arg-type]


def test_scenario_result_replay_and_permanent_non_authority() -> None:
    scenario = _scenario()
    result = run_fh1_finite_cluster_power_lab_v01(scenario)

    assert validate_fh1_finite_cluster_power_scenario_v01(scenario)
    assert validate_fh1_finite_cluster_power_result_v01(result, scenario=scenario)
    assert result.confirmatory_inference_authorized is False
    assert set(result.authority_flags.values()) == {False}
    assert set(scenario.authority_flags.values()) == {False}

    payload = _decoded(result)
    assert payload["artifact_purpose"] == ARTIFACT_PURPOSE
    assert payload["scenario_sha256"] == scenario.scenario_sha256
    assert payload["automatic_recommendation"] == {
        "confirmatory_method": None,
        "permitted": False,
        "sample_size": None,
        "status": "NO_AUTOMATIC_RECOMMENDATION_OR_FREEZE",
    }
    assert payload["numerical_adequacy"]["scientific_design_passed"] is False
    reference = payload["reference_inference"]
    assert reference["reference_type_i_or_power_role_permitted"] is False
    assert reference["production_workflow_operating_characteristics_authorized"] is False
    assert reference["production_score_bridge_hierarchy_reproduced"] is False
    assert reference["composite_null_effect_grid_implemented"] is False
    assert reference["alternative_power_curve_implemented"] is False
    assert reference["reference_rate_role_blockers"]
    assert payload["method_identity"]["distinct_method_families"] == [
        "CR1_STUDENT_T",
        "COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP",
    ]
    assert (
        payload["method_identity"]["cr1_and_wcr_receive_identical_generated_replicate_rows"] is True
    )


def test_analytic_failure_and_tie_calibration_matches_gold_values() -> None:
    scenario = _scenario(
        parent_cluster_improvement_scale=0.0,
        structural_tie_probability=0.25,
        candidate_only_failure_probability=0.1,
        comparator_only_failure_probability=0.2,
        joint_failure_probability=0.1,
        minimum_brier_reduction=0.1,
        target_brier_reduction=0.2,
    )
    payload = _decoded(scenario)
    calibration = payload["calibration"]
    assert float.fromhex(calibration["calibration_coefficient_binary64_hex"]) == pytest.approx(0.75)
    assert float.fromhex(calibration["calibration_offset_binary64_hex"]) == pytest.approx(0.05)
    assert float.fromhex(calibration["boundary_non_tie_location_binary64_hex"]) == pytest.approx(
        4.0 / 45.0
    )
    assert float.fromhex(calibration["target_non_tie_location_binary64_hex"]) == pytest.approx(
        4.0 / 15.0
    )
    assert calibration["post_penalty_estimand_calibrated"] is True


def test_failure_calibration_uses_declared_parent_or_city_weighting() -> None:
    common = {
        "city_parent_cluster_counts": (("city-a", 2), ("city-b", 6)),
        "city_failure_probability_multipliers": (
            ("city-a", 0.0),
            ("city-b", 1.0),
        ),
        "candidate_only_failure_probability": 0.1,
        "comparator_only_failure_probability": 0.2,
        "joint_failure_probability": 0.1,
    }
    parent_payload = _decoded(
        _scenario(
            **common,
            minimum_inference_clusters=8,
        )
    )
    assert float.fromhex(
        parent_payload["calibration"]["calibration_coefficient_binary64_hex"]
    ) == pytest.approx(0.8125)
    assert float.fromhex(
        parent_payload["calibration"]["calibration_offset_binary64_hex"]
    ) == pytest.approx(0.0375)

    city_payload = _decoded(
        _scenario(
            **common,
            inference_cluster_level="CITY",
            dependence_analysis_mode="MATCHED_REFERENCE_STRUCTURE",
            minimum_inference_clusters=2,
        )
    )
    assert float.fromhex(
        city_payload["calibration"]["calibration_coefficient_binary64_hex"]
    ) == pytest.approx(0.875)
    assert float.fromhex(
        city_payload["calibration"]["calibration_offset_binary64_hex"]
    ) == pytest.approx(0.025)


def test_fixed_seed_generated_estimator_recovers_post_penalty_calibration() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(
            parent_cluster_improvement_scale=0.0,
            structural_tie_probability=0.25,
            candidate_only_failure_probability=0.1,
            comparator_only_failure_probability=0.2,
            joint_failure_probability=0.1,
            minimum_brier_reduction=0.1,
            target_brier_reduction=0.2,
            monte_carlo_replicates=1000,
            minimum_evaluable_replicate_fraction=0.1,
        )
    )
    for arm, truth in (
        (result.boundary_null, 0.1),
        (result.target_alternative, 0.2),
    ):
        observed = float.fromhex(
            arm["pre_unknown_estimator_operating_characteristics"]["mean_estimate_binary64_hex"]
        )
        assert observed == pytest.approx(truth, abs=0.02)


def test_support_is_proved_without_clipping_and_infeasible_target_fails() -> None:
    payload = _decoded(_scenario())
    support = payload["distribution"]["successful_pair_improvement_support_without_clipping"]
    final_support = payload["distribution"][
        "failure_penalty_final_improvement_support_without_clipping"
    ]
    for arm in ("boundary_null", "target_alternative"):
        lower = float.fromhex(support[arm]["improvement_lower_binary64_hex"])
        upper = float.fromhex(support[arm]["improvement_upper_binary64_hex"])
        assert -1.0 <= lower <= upper <= 1.0
        for category in final_support[arm].values():
            category_lower = float.fromhex(category["improvement_lower_binary64_hex"])
            category_upper = float.fromhex(category["improvement_upper_binary64_hex"])
            assert -1.0 <= category_lower <= category_upper <= 1.0

    with pytest.raises(FH1FiniteClusterPowerLabError, match="support leaves"):
        _scenario(
            parent_cluster_improvement_scale=1.0,
            target_brier_reduction=0.8,
        )


def test_any_unknown_blocks_complete_replicate_without_pseudo_rate() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(_scenario(unknown_endpoint_base_probability=1.0))
    for arm in (result.boundary_null, result.target_alternative):
        assert arm["replicate_blocked_by_any_unknown_count"] == 16
        assert arm["pre_unknown_requested_replicate_count"] == 16
        assert arm["complete_case_replicate_count"] == 0
        assert arm["complete_case_estimand_calibrated"] is False
        assert arm["reference_type_i_or_power_role_permitted"] is False
        assert (
            arm["pre_unknown_estimator_operating_characteristics"]["evaluable_estimate_count"] == 16
        )
        assert (
            arm["complete_case_estimator_operating_characteristics"]["evaluable_estimate_count"]
            == 0
        )
        for method in arm["method_results"].values():
            assert method["evaluable_replicate_count"] == 0
            assert method["unknown_blocked_replicate_count"] == 16
            assert _rate(method["all_requested_reliability_gated_workflow_pass_rate"]) == 0.0
            assert (
                method["evaluable_conditional_reliability_gated_workflow_pass_rate"][
                    "estimate_binary64_hex"
                ]
                is None
            )
            assert method["evaluable_conditional_reliability_gated_workflow_pass_rate_role"] == (
                "NOT_APPLICABLE_ZERO_COMPLETE_CASE_SUPPORT"
            )
    reference = _decoded(result)["reference_inference"]
    assert reference["complete_case_zero_support_any_arm"] is True
    assert reference["complete_case_estimand_calibrated"] is False
    assert reference["reference_type_i_or_power_role_permitted"] is False
    assert result.numerical_adequacy["simulation_numerically_adequate"] is False


def test_arm_specific_zero_complete_case_support_from_mnar_slope_is_detected() -> None:
    scenario = _scenario(
        city_shared_improvement_scale=0.0,
        parent_cluster_improvement_scale=0.0,
        structural_tie_probability=0.0,
        candidate_only_failure_probability=0.0,
        comparator_only_failure_probability=0.0,
        joint_failure_probability=0.0,
        unknown_endpoint_base_probability=0.0,
        unknown_endpoint_mnar_slope=8.0,
        minimum_brier_reduction=0.05,
        target_brier_reduction=0.125,
        monte_carlo_replicates=8,
    )
    support = _decoded(scenario)["failure_and_unknown"]["complete_case_support_by_arm"]
    assert support["boundary_null"] == {
        "positive_support_certified": True,
        "zero_support": False,
    }
    assert support["target_alternative"] == {
        "positive_support_certified": False,
        "zero_support": True,
    }
    result = run_fh1_finite_cluster_power_lab_v01(scenario)
    assert result.boundary_null["complete_case_zero_support"] is False
    assert result.target_alternative["complete_case_zero_support"] is True
    assert result.target_alternative["complete_case_replicate_count"] == 0
    for method in result.target_alternative["method_results"].values():
        assert method["evaluable_conditional_reliability_gated_workflow_pass_rate_role"] == (
            "NOT_APPLICABLE_ZERO_COMPLETE_CASE_SUPPORT"
        )


def test_structural_tie_mass_prevents_false_zero_support_classification() -> None:
    scenario = _scenario(
        city_shared_improvement_scale=0.0,
        parent_cluster_improvement_scale=0.0,
        structural_tie_probability=0.5,
        candidate_only_failure_probability=0.0,
        comparator_only_failure_probability=0.0,
        joint_failure_probability=0.0,
        unknown_endpoint_base_probability=0.0,
        unknown_endpoint_mnar_slope=4.0,
        minimum_brier_reduction=0.05,
        target_brier_reduction=0.125,
        monte_carlo_replicates=8,
    )
    target_support = _decoded(scenario)["failure_and_unknown"]["complete_case_support_by_arm"][
        "target_alternative"
    ]
    assert target_support == {
        "positive_support_certified": False,
        "zero_support": False,
    }
    target = run_fh1_finite_cluster_power_lab_v01(scenario).target_alternative
    assert target["complete_case_zero_support"] is False
    for method in target["method_results"].values():
        assert method["evaluable_conditional_reliability_gated_workflow_pass_rate_role"] == (
            "OUTCOME_DEPENDENT_UNKNOWN_SELECTION_STRESS_WORKFLOW_PASS_DIAGNOSTIC_ONLY"
        )


def test_wcr_coverage_is_null_until_test_inversion_exists() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(_scenario())
    for arm in (result.boundary_null, result.target_alternative):
        wcr = arm["method_results"]["COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP"]
        assert wcr["one_sided_confidence_bound_coverage"] is None
        assert wcr["confidence_bound_inversion_implemented"] is False
    payload = _decoded(result)
    assert payload["reference_inference"]["wcr_coverage_claimed"] is False
    assert payload["reference_inference"]["wcr_confidence_bound_inversion_implemented"] is False


def test_dependence_mode_is_required_and_mismatch_roles_never_claim_power() -> None:
    with pytest.raises(FH1FiniteClusterPowerLabError, match="does not match"):
        _scenario(
            city_shared_improvement_scale=0.05,
            dependence_analysis_mode="MATCHED_REFERENCE_STRUCTURE",
        )
    mismatch = _scenario(
        city_shared_improvement_scale=0.05,
        dependence_analysis_mode=("KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST"),
    )
    result = run_fh1_finite_cluster_power_lab_v01(mismatch)
    payload = _decoded(result)
    assert payload["reference_inference"]["reference_dependence_structure_concordant"] is False
    for arm in (result.boundary_null, result.target_alternative):
        for method in arm["method_results"].values():
            role = method["evaluable_conditional_reliability_gated_workflow_pass_rate_role"]
            assert role == "DEPENDENCE_MISMATCH_STRESS_WORKFLOW_PASS_DIAGNOSTIC_ONLY"
            assert "TYPE_I" not in role
            assert "POWER" not in role


def test_city_outer_inference_is_explicit_and_uses_city_count() -> None:
    scenario = _scenario(
        inference_cluster_level="CITY",
        dependence_analysis_mode="MATCHED_REFERENCE_STRUCTURE",
        city_shared_improvement_scale=0.05,
        minimum_inference_clusters=2,
    )
    payload = _decoded(scenario)
    assert payload["study_design"]["inference_cluster_level"] == "CITY"
    assert payload["study_design"]["inference_cluster_count_per_replicate"] == 2
    result_payload = _decoded(run_fh1_finite_cluster_power_lab_v01(scenario))
    accounting = result_payload["unit_accounting"]
    assert accounting["observational_parent_event_cluster_count_per_replicate"] == 6
    assert accounting["inference_cluster_count_per_replicate"] == 2
    assert accounting["machine_count_contributes_to_scientific_n"] is False
    assert accounting["monte_carlo_replicates_contribute_to_scientific_n"] is False


def test_scenario_order_seed_and_environment_bind_deterministic_identity() -> None:
    first = _scenario(
        city_parent_cluster_counts=(("city-b", 3), ("city-a", 3)),
        city_failure_probability_multipliers=(
            ("city-b", 1.0),
            ("city-a", 1.0),
        ),
        city_unknown_probability_multipliers=(
            ("city-b", 1.0),
            ("city-a", 1.0),
        ),
    )
    second = _scenario()
    assert first.canonical_json_bytes() == second.canonical_json_bytes()
    assert (
        run_fh1_finite_cluster_power_lab_v01(first).canonical_json_bytes()
        == run_fh1_finite_cluster_power_lab_v01(second).canonical_json_bytes()
    )
    changed_seed = _scenario(monte_carlo_seed=1730)
    assert changed_seed.scenario_sha256 != first.scenario_sha256
    changed_environment = _scenario(
        compute_environment_record_raw=b'{"environment":"other-unit-test"}\n'
    )
    assert changed_environment.scenario_sha256 != first.scenario_sha256


def test_canonical_scenario_and_result_round_trip_across_factory_objects() -> None:
    scenario = _scenario()
    result = run_fh1_finite_cluster_power_lab_v01(scenario)
    loaded_scenario = load_fh1_finite_cluster_power_scenario_v01(
        scenario.canonical_json_bytes(),
        compute_environment_record_raw=b'{"environment":"unit-test"}\n',
        expected_scenario_sha256=scenario.scenario_sha256,
    )
    assert loaded_scenario is not scenario
    assert loaded_scenario.canonical_json_bytes() == scenario.canonical_json_bytes()
    assert loaded_scenario.scenario_sha256 == scenario.scenario_sha256

    loaded_result = load_fh1_finite_cluster_power_result_v01(
        result.canonical_json_bytes(),
        scenario=loaded_scenario,
        expected_result_sha256=result.result_sha256,
    )
    assert loaded_result is not result
    assert loaded_result.canonical_json_bytes() == result.canonical_json_bytes()
    assert validate_fh1_finite_cluster_power_result_v01(
        loaded_result,
        scenario=loaded_scenario,
    )


def test_canonical_round_trip_in_a_clean_python_process() -> None:
    scenario = _scenario(monte_carlo_replicates=2)
    result = run_fh1_finite_cluster_power_lab_v01(scenario)
    child_code = """
import base64
import json
import sys
from cascade_pinn.evaluation.fh1_finite_cluster_power_lab import (
    load_fh1_finite_cluster_power_result_v01,
    load_fh1_finite_cluster_power_scenario_v01,
    validate_fh1_finite_cluster_power_result_v01,
    validate_fh1_finite_cluster_power_scenario_v01,
)
transport = json.loads(sys.stdin.read())
scenario = load_fh1_finite_cluster_power_scenario_v01(
    base64.b64decode(transport["scenario"]),
    compute_environment_record_raw=base64.b64decode(transport["environment"]),
    expected_scenario_sha256=transport["scenario_sha256"],
)
result = load_fh1_finite_cluster_power_result_v01(
    base64.b64decode(transport["result"]),
    scenario=scenario,
    expected_result_sha256=transport["result_sha256"],
)
assert result._scenario is scenario
assert validate_fh1_finite_cluster_power_scenario_v01(scenario)
assert validate_fh1_finite_cluster_power_result_v01(result, scenario=scenario)
print("clean-process-round-trip-ok")
"""
    transport = json.dumps(
        {
            "environment": base64.b64encode(b'{"environment":"unit-test"}\n').decode(),
            "result": base64.b64encode(result.canonical_json_bytes()).decode(),
            "result_sha256": result.result_sha256,
            "scenario": base64.b64encode(scenario.canonical_json_bytes()).decode(),
            "scenario_sha256": scenario.scenario_sha256,
        }
    )
    completed = subprocess.run(
        [sys.executable, "-c", child_code],
        check=True,
        capture_output=True,
        input=transport,
        text=True,
    )
    assert completed.stdout.strip() == "clean-process-round-trip-ok"


def test_canonical_loaders_reject_manifest_environment_noncanonical_and_wrong_scenario() -> None:
    scenario = _scenario()
    result = run_fh1_finite_cluster_power_lab_v01(scenario)
    scenario_raw = scenario.canonical_json_bytes()
    with pytest.raises(FH1FiniteClusterPowerLabError, match="bound compute environment"):
        load_fh1_finite_cluster_power_scenario_v01(
            scenario_raw,
            compute_environment_record_raw=b'{"environment":"wrong"}\n',
            expected_scenario_sha256=scenario.scenario_sha256,
        )
    noncanonical = scenario_raw.rstrip(b"\n")
    with pytest.raises(FH1FiniteClusterPowerLabError, match="canonical JSON"):
        load_fh1_finite_cluster_power_scenario_v01(
            noncanonical,
            compute_environment_record_raw=b'{"environment":"unit-test"}\n',
            expected_scenario_sha256=hashlib.sha256(noncanonical).hexdigest(),
        )
    with pytest.raises(TypeError, match="exact bytes"):
        load_fh1_finite_cluster_power_scenario_v01(  # type: ignore[arg-type]
            bytearray(scenario_raw),
            compute_environment_record_raw=b'{"environment":"unit-test"}\n',
            expected_scenario_sha256=scenario.scenario_sha256,
        )
    with pytest.raises(FH1FiniteClusterPowerLabError, match="expected manifest digest"):
        load_fh1_finite_cluster_power_scenario_v01(
            scenario_raw,
            compute_environment_record_raw=b'{"environment":"unit-test"}\n',
            expected_scenario_sha256="f" * 64,
        )
    other = _scenario(monte_carlo_seed=1730)
    with pytest.raises(FH1FiniteClusterPowerLabError, match="bound scenario identity"):
        load_fh1_finite_cluster_power_result_v01(
            result.canonical_json_bytes(),
            scenario=other,
            expected_result_sha256=result.result_sha256,
        )


def test_result_loader_rejects_canonical_rehashed_method_tamper() -> None:
    scenario = _scenario()
    result = run_fh1_finite_cluster_power_lab_v01(scenario)
    payload = _decoded(result)
    payload["boundary_null"]["method_results"]["CR1_STUDENT_T"]["evaluable_replicate_count"] += 1
    tampered = (
        json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    with pytest.raises(FH1FiniteClusterPowerLabError, match="complete deterministic replay"):
        load_fh1_finite_cluster_power_result_v01(
            tampered,
            scenario=scenario,
            expected_result_sha256=hashlib.sha256(tampered).hexdigest(),
        )


def test_scenario_hidden_environment_bindings_fail_closed_when_tampered() -> None:
    scenario = _scenario()
    environment_tamper = object.__new__(FH1FiniteClusterPowerScenarioV01)
    for slot in FH1FiniteClusterPowerScenarioV01.__slots__:
        object.__setattr__(environment_tamper, slot, getattr(scenario, slot))
    object.__setattr__(
        environment_tamper,
        "_environment_raw",
        b'{"environment":"tampered"}\n',
    )
    with pytest.raises(FH1FiniteClusterPowerLabError, match="environment record differs"):
        environment_tamper.canonical_json_bytes()

    parameter_tamper = object.__new__(FH1FiniteClusterPowerScenarioV01)
    for slot in FH1FiniteClusterPowerScenarioV01.__slots__:
        object.__setattr__(parameter_tamper, slot, getattr(scenario, slot))
    changed = dict(parameter_tamper._parameters)
    changed["compute_environment_record_raw"] = b'{"environment":"tampered"}\n'
    object.__setattr__(parameter_tamper, "_parameters", MappingProxyType(changed))
    with pytest.raises(FH1FiniteClusterPowerLabError, match="replay parameters differ"):
        parameter_tamper.canonical_json_bytes()
    with pytest.raises(FH1FiniteClusterPowerLabError, match="replay parameters differ"):
        validate_fh1_finite_cluster_power_scenario_v01(parameter_tamper)


@pytest.mark.parametrize(
    ("key", "alias"),
    [
        ("monte_carlo_seed", 1729.0),
        ("unknown_endpoint_base_probability", 0),
        ("unknown_endpoint_base_probability", -0.0),
        ("compute_environment_record_raw", bytearray(b'{"environment":"unit-test"}\n')),
    ],
)
def test_scenario_hidden_replay_parameters_require_exact_normalized_types(
    key: str,
    alias: object,
) -> None:
    scenario = _scenario()
    tampered = object.__new__(FH1FiniteClusterPowerScenarioV01)
    for slot in FH1FiniteClusterPowerScenarioV01.__slots__:
        object.__setattr__(tampered, slot, getattr(scenario, slot))
    parameters = dict(tampered._parameters)
    parameters[key] = alias
    object.__setattr__(tampered, "_parameters", MappingProxyType(parameters))
    with pytest.raises(FH1FiniteClusterPowerLabError, match="replay parameters differ"):
        tampered.canonical_json_bytes()


def test_manifest_digest_and_strict_json_identity_fail_closed() -> None:
    scenario = _scenario()
    raw = scenario.canonical_json_bytes()
    environment_raw = b'{"environment":"unit-test"}\n'

    altered_payload = _decoded(scenario)
    altered_payload["monte_carlo"]["seed"] = 1730
    altered_raw = (
        json.dumps(
            altered_payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    with pytest.raises(FH1FiniteClusterPowerLabError, match="expected manifest digest"):
        load_fh1_finite_cluster_power_scenario_v01(
            altered_raw,
            compute_environment_record_raw=environment_raw,
            expected_scenario_sha256=scenario.scenario_sha256,
        )
    with pytest.raises(FH1FiniteClusterPowerLabError, match="lowercase SHA-256"):
        load_fh1_finite_cluster_power_scenario_v01(
            raw,
            compute_environment_record_raw=environment_raw,
            expected_scenario_sha256="A" * 64,
        )

    top_duplicate = raw.replace(
        b'{"artifact_purpose":',
        b'{"artifact_purpose":"duplicate","artifact_purpose":',
        1,
    )
    with pytest.raises(FH1FiniteClusterPowerLabError, match="duplicate JSON object key"):
        load_fh1_finite_cluster_power_scenario_v01(
            top_duplicate,
            compute_environment_record_raw=environment_raw,
            expected_scenario_sha256=hashlib.sha256(top_duplicate).hexdigest(),
        )
    nested_duplicate = raw.replace(b'"seed":1729,', b'"seed":1729,"seed":1729,', 1)
    with pytest.raises(FH1FiniteClusterPowerLabError, match="duplicate JSON object key"):
        load_fh1_finite_cluster_power_scenario_v01(
            nested_duplicate,
            compute_environment_record_raw=environment_raw,
            expected_scenario_sha256=hashlib.sha256(nested_duplicate).hexdigest(),
        )
    with pytest.raises(FH1FiniteClusterPowerLabError, match="duplicate JSON object key"):
        _scenario(
            compute_environment_record_raw=(
                b'{"environment":"unit-test","environment":"unit-test"}\n'
            )
        )


def test_result_hidden_scenario_binding_fails_closed_for_ordinary_accessors() -> None:
    scenario = _scenario()
    result = run_fh1_finite_cluster_power_lab_v01(scenario)
    other = _scenario(monte_carlo_seed=1730)
    tampered = object.__new__(FH1FiniteClusterPowerResultV01)
    for slot in FH1FiniteClusterPowerResultV01.__slots__:
        object.__setattr__(tampered, slot, getattr(result, slot))
    object.__setattr__(tampered, "_scenario", other)
    with pytest.raises(FH1FiniteClusterPowerLabError, match="bound scenario identity"):
        tampered.canonical_json_bytes()


def test_power_scenario_requires_preregistered_99_percent_confidence() -> None:
    for confidence in (0.01, 0.95, 0.999):
        with pytest.raises(FH1FiniteClusterPowerLabError, match="monte_carlo_confidence_level"):
            _scenario(monte_carlo_confidence_level=confidence)
    assert _decoded(_scenario())["monte_carlo"]["confidence_level_binary64_hex"] == (0.99).hex()


def test_factory_immutability_and_explicit_replay_reject_rehashed_tamper() -> None:
    scenario = _scenario()
    result = run_fh1_finite_cluster_power_lab_v01(scenario)
    with pytest.raises(TypeError, match="factory-issued"):
        FH1FiniteClusterPowerScenarioV01()
    with pytest.raises(TypeError, match="factory-issued"):
        FH1FiniteClusterPowerResultV01()
    with pytest.raises(AttributeError, match="immutable"):
        result.anything = 1  # type: ignore[attr-defined]

    scenario_clone = object.__new__(FH1FiniteClusterPowerScenarioV01)
    for slot in FH1FiniteClusterPowerScenarioV01.__slots__:
        object.__setattr__(scenario_clone, slot, getattr(scenario, slot))
    scenario_payload = json.loads(scenario_clone._canonical_bytes)
    scenario_payload["calibration"]["calibration_coefficient_binary64_hex"] = (0.5).hex()
    scenario_raw = (
        json.dumps(
            scenario_payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    object.__setattr__(scenario_clone, "_canonical_bytes", scenario_raw)
    object.__setattr__(
        scenario_clone,
        "_digest",
        hashlib.sha256(scenario_raw).hexdigest(),
    )
    with pytest.raises(
        FH1FiniteClusterPowerLabError,
        match="scenario differs from deterministic replay",
    ):
        validate_fh1_finite_cluster_power_scenario_v01(scenario_clone)

    cloned = object.__new__(FH1FiniteClusterPowerResultV01)
    for slot in FH1FiniteClusterPowerResultV01.__slots__:
        object.__setattr__(cloned, slot, getattr(result, slot))
    payload = json.loads(cloned._canonical_bytes)
    payload["boundary_null"]["method_results"]["CR1_STUDENT_T"]["evaluable_replicate_count"] += 1
    raw = (
        json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    object.__setattr__(cloned, "_canonical_bytes", raw)
    object.__setattr__(cloned, "_digest", hashlib.sha256(raw).hexdigest())
    with pytest.raises(
        FH1FiniteClusterPowerLabError,
        match="deterministic replay",
    ):
        validate_fh1_finite_cluster_power_result_v01(
            cloned,
            scenario=scenario,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("alpha", True),
        ("alpha", 0.10000000001),
        ("monte_carlo_replicates", True),
        ("target_brier_reduction", float("nan")),
        ("unknown_endpoint_handling_rule", "COMPLETE_CASE"),
        ("wcr_exact_rademacher_max_clusters", 21),
    ],
)
def test_exact_public_types_domains_and_alpha_grid_fail_closed(
    field: str,
    value: object,
) -> None:
    with pytest.raises((FH1FiniteClusterPowerLabError, TypeError)):
        _scenario(**{field: value})


@pytest.mark.parametrize("boundary", [0.05, 0.1, 0.125])
def test_reconstructed_constant_boundary_never_creates_a_wcr_false_rejection(
    boundary: float,
) -> None:
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(
            parent_cluster_improvement_scale=0.0,
            structural_tie_probability=0.0,
            candidate_only_failure_probability=0.0,
            comparator_only_failure_probability=0.0,
            joint_failure_probability=0.0,
            minimum_brier_reduction=boundary,
            target_brier_reduction=0.25,
            monte_carlo_replicates=8,
        )
    )
    boundary_wcr = result.boundary_null["method_results"][
        "COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP"
    ]
    assert boundary_wcr["all_restricted_scores_zero_count"] == 8
    assert boundary_wcr["evaluable_replicate_count"] == 0
    assert _rate(boundary_wcr["all_requested_reliability_gated_workflow_pass_rate"]) == 0.0


def test_method_specific_conditional_rates_are_not_directly_comparable() -> None:
    payload = _decoded(
        run_fh1_finite_cluster_power_lab_v01(
            _scenario(
                parent_cluster_improvement_scale=0.0,
                structural_tie_probability=0.0,
                candidate_only_failure_probability=0.0,
                comparator_only_failure_probability=0.0,
                joint_failure_probability=0.0,
                minimum_brier_reduction=0.125,
                target_brier_reduction=0.25,
                monte_carlo_replicates=8,
            )
        )
    )
    identity = payload["method_identity"]
    assert identity["conditional_pass_rates_directly_comparable"] is False
    assert identity["all_requested_rates_share_requested_denominator"] is True
    assert identity["conditional_rate_noncomparability_reason"] == (
        "METHOD_SPECIFIC_EVALUABILITY_SETS_MAY_DIFFER"
    )
    target = payload["target_alternative"]
    assert target["method_results"]["CR1_STUDENT_T"]["evaluable_replicate_count"] == 0
    assert (
        target["method_results"]["COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP"][
            "evaluable_replicate_count"
        ]
        == 8
    )
    common = target["cross_method_common_evaluable_comparison"]
    assert common["common_evaluable_replicate_count"] == 0
    assert common["conditional_pass_rates_directly_comparable"] is False
    assert common["comparison_role"] == "NOT_APPLICABLE_NO_COMMON_EVALUABLE_REPLICATES"


def test_outcome_dependent_unknown_is_selection_stress_and_pre_unknown_is_separate() -> None:
    common = {
        "parent_cluster_improvement_scale": 0.0,
        "structural_tie_probability": 0.5,
        "candidate_only_failure_probability": 0.0,
        "comparator_only_failure_probability": 0.0,
        "joint_failure_probability": 0.0,
        "minimum_brier_reduction": 0.125,
        "target_brier_reduction": 0.25,
        "monte_carlo_replicates": 128,
        "minimum_evaluable_replicate_fraction": 0.01,
    }
    mcar = run_fh1_finite_cluster_power_lab_v01(_scenario(**common))
    mnar = run_fh1_finite_cluster_power_lab_v01(
        _scenario(**common, unknown_endpoint_mnar_slope=2.0)
    )
    for mcar_arm, mnar_arm in (
        (mcar.boundary_null, mnar.boundary_null),
        (mcar.target_alternative, mnar.target_alternative),
    ):
        assert (
            mcar_arm["pre_unknown_estimator_operating_characteristics"]
            == mnar_arm["pre_unknown_estimator_operating_characteristics"]
        )
        assert mnar_arm["outcome_dependent_unknown_selection_configured"] is True
        assert mnar_arm["complete_case_estimand_calibrated"] is False
        assert mnar_arm["reference_type_i_or_power_role_permitted"] is False
        assert mnar_arm["complete_case_replicate_count"] < 128
        for method in mnar_arm["method_results"].values():
            role = method["evaluable_conditional_reliability_gated_workflow_pass_rate_role"]
            assert (
                role == "OUTCOME_DEPENDENT_UNKNOWN_SELECTION_STRESS_WORKFLOW_PASS_DIAGNOSTIC_ONLY"
            )
            assert "TYPE_I" not in role
            assert "POWER" not in role
    reference = _decoded(mnar)["reference_inference"]
    assert reference["complete_case_estimand_calibrated"] is False
    assert reference["reference_type_i_or_power_role_permitted"] is False


def test_single_replicate_can_never_pass_numerical_adequacy() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(
            monte_carlo_replicates=1,
            maximum_monte_carlo_error=0.99,
            minimum_evaluable_replicate_fraction=0.1,
        )
    )
    adequacy = result.numerical_adequacy
    assert adequacy["required_precision_metrics_complete"] is False
    assert adequacy["simulation_numerically_adequate"] is False
    assert "REQUIRED_MONTE_CARLO_INTERVAL_UNDEFINED" in adequacy["reason_codes"]
    assert adequacy["undefined_required_precision_metrics"]


def test_city_failure_gate_and_generated_rate_use_equal_city_weighting() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(
            city_parent_cluster_counts=(("city-a", 1), ("city-b", 9)),
            city_failure_probability_multipliers=(("city-a", 1.0), ("city-b", 0.0)),
            city_unknown_probability_multipliers=(("city-a", 1.0), ("city-b", 1.0)),
            inference_cluster_level="CITY",
            dependence_analysis_mode="MATCHED_REFERENCE_STRUCTURE",
            parent_cluster_improvement_scale=0.0,
            structural_tie_probability=0.0,
            candidate_only_failure_probability=1.0,
            comparator_only_failure_probability=0.0,
            joint_failure_probability=0.0,
            minimum_brier_reduction=0.05,
            target_brier_reduction=0.15,
            minimum_inference_clusters=2,
            maximum_candidate_failure_rate=0.2,
            monte_carlo_replicates=8,
        )
    )
    for arm in (result.boundary_null, result.target_alternative):
        raw = _rate(arm["all_generated_candidate_failure_rate"])
        candidate_rate_summary = arm["inference_weighted_generated_rate_operating_characteristics"][
            "candidate_endpoint_failure"
        ]
        weighted = float.fromhex(candidate_rate_summary["mean_estimate_binary64_hex"])
        assert float.fromhex(candidate_rate_summary["reference_truth_binary64_hex"]) == 0.5
        assert raw == 0.1
        assert weighted == 0.5
        assert (
            arm["inference_weighted_generated_rate_operating_characteristics"]["weighting_rule"]
            == "EQUAL_CITY_WEIGHT_OF_WITHIN_CITY_PARENT_EVENT_CLUSTER_RATES"
        )
        for method in arm["method_results"].values():
            assert _rate(method["all_requested_reliability_gated_workflow_pass_rate"]) == 0.0


def test_failure_categories_and_unknown_overlap_close_exactly() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(unknown_endpoint_base_probability=0.2, monte_carlo_replicates=32)
    )
    for arm in (result.boundary_null, result.target_alternative):
        accounting = arm["failure_category_accounting"]
        assert accounting["mutually_exclusive_category_counts_sum_to_generated_rows"] is True
        assert accounting["candidate_endpoint_failure_equals_candidate_only_plus_joint"] is True
        assert accounting["comparator_endpoint_failure_equals_comparator_only_plus_joint"] is True
        assert accounting["unknown_overlap_counts_sum_to_unknown_endpoints"] is True
        assert sum(accounting["mutually_exclusive_category_counts"].values()) == 32 * 6


def test_per_replicate_sampled_wcr_workload_cap_fails_before_simulation() -> None:
    with pytest.raises(FH1FiniteClusterPowerLabError, match="per-replicate WCR workload"):
        _scenario(
            city_parent_cluster_counts=(("city-a", 5001), ("city-b", 5001)),
            minimum_inference_clusters=2,
            monte_carlo_replicates=1,
            wcr_exact_rademacher_max_clusters=12,
            wcr_monte_carlo_draws=9999,
        )


def test_sampled_wcr_path_reports_inner_uncertainty() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(
            city_parent_cluster_counts=(("city-a", 7), ("city-b", 6)),
            minimum_inference_clusters=13,
            monte_carlo_replicates=8,
            wcr_exact_rademacher_max_clusters=12,
            wcr_monte_carlo_draws=999,
        )
    )
    for arm in (result.boundary_null, result.target_alternative):
        wcr = arm["method_results"]["COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP"]
        assert wcr["internal_wcr_sampled_evaluable_count"] > 0
        assert wcr["internal_wcr_monte_carlo_standard_error_max_binary64_hex"] is not None
        assert wcr["internal_wcr_monte_carlo_interval_maximum_half_width_binary64_hex"] is not None
    adequacy = result.numerical_adequacy
    assert adequacy["maximum_internal_wcr_monte_carlo_interval_half_width_binary64_hex"] is not None


def test_reported_maximum_error_covers_every_registered_interval_half_width() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(monte_carlo_replicates=32, unknown_endpoint_base_probability=0.05)
    )
    observed: list[float] = []

    def collect(value: object) -> None:
        if isinstance(value, dict):
            for key, nested in value.items():
                if (
                    key
                    in {
                        "maximum_interval_half_width_binary64_hex",
                        "mean_monte_carlo_interval_maximum_half_width_binary64_hex",
                        "rmse_monte_carlo_interval_maximum_half_width_binary64_hex",
                        "internal_wcr_monte_carlo_interval_maximum_half_width_binary64_hex",
                    }
                    and nested is not None
                ):
                    observed.append(float.fromhex(nested))
                else:
                    collect(nested)
        elif isinstance(value, list):
            for nested in value:
                collect(nested)

    collect(result.boundary_null)
    collect(result.target_alternative)
    assert observed
    reported = float.fromhex(
        result.numerical_adequacy["maximum_reported_monte_carlo_error_binary64_hex"]
    )
    assert reported == max(observed)


def test_sampled_wcr_uses_familywise_bonferroni_decision_stability() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(
            city_parent_cluster_counts=(("city-a", 7), ("city-b", 6)),
            minimum_inference_clusters=13,
            monte_carlo_replicates=2,
            monte_carlo_seed=246,
            monte_carlo_confidence_level=0.99,
            maximum_monte_carlo_error=1.0,
            minimum_evaluable_replicate_fraction=0.1,
            wcr_exact_rademacher_max_clusters=12,
            wcr_monte_carlo_draws=999,
        )
    )
    boundary_wcr = result.boundary_null["method_results"][
        "COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP"
    ]
    assert float.fromhex(
        boundary_wcr["internal_wcr_monte_carlo_interval_confidence_level_binary64_hex"]
    ) == pytest.approx(0.9975)
    assert (
        boundary_wcr["internal_wcr_monte_carlo_interval_confidence_matches_bonferroni_target"]
        is True
    )
    adequacy = result.numerical_adequacy
    assert adequacy["sampled_wcr_bonferroni_family_size"] == 4
    assert float.fromhex(
        adequacy["sampled_wcr_pointwise_bonferroni_confidence_level_binary64_hex"]
    ) == pytest.approx(0.9975)
    assert adequacy["internal_wcr_interval_confidence_matches_bonferroni_target"] is True
    assert adequacy["sampled_wcr_final_decision_instability_count"] > 0
    assert adequacy["simulation_numerically_adequate"] is False


def test_reliability_ineligible_sampled_wcr_is_finally_stable_false() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(
            city_parent_cluster_counts=(("city-a", 7), ("city-b", 6)),
            minimum_inference_clusters=13,
            monte_carlo_replicates=8,
            monte_carlo_seed=0,
            candidate_only_failure_probability=0.2,
            comparator_only_failure_probability=0.0,
            joint_failure_probability=0.0,
            maximum_candidate_failure_rate=0.0,
            maximum_monte_carlo_error=1.0,
            minimum_evaluable_replicate_fraction=0.1,
            wcr_exact_rademacher_max_clusters=12,
            wcr_monte_carlo_draws=999,
        )
    )
    adequacy = result.numerical_adequacy
    assert adequacy["sampled_wcr_ungated_p_decision_instability_count"] >= 1
    assert adequacy["sampled_wcr_final_decision_instability_count"] == 0
    boundary_wcr = result.boundary_null["method_results"][
        "COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP"
    ]
    assert boundary_wcr["reliability_gate_suppressed_otherwise_pass_count"] >= 0
    assert (
        boundary_wcr["nominal_statistical_pass_count_before_reliability_gate"]
        >= boundary_wcr["reliability_gate_suppressed_otherwise_pass_count"]
    )
    all_nominal = boundary_wcr["all_requested_ungated_nominal_rejection_rate"]
    conditional_nominal = boundary_wcr["evaluable_conditional_ungated_nominal_rejection_rate"]
    reliability_conditional = boundary_wcr["reliability_eligible_evaluable_workflow_pass_rate"]
    assert (
        all_nominal["count"]
        == boundary_wcr["nominal_statistical_pass_count_before_reliability_gate"]
    )
    assert all_nominal["denominator"] == boundary_wcr["requested_replicate_count"]
    assert conditional_nominal["denominator"] == boundary_wcr["evaluable_replicate_count"]
    assert (
        reliability_conditional["denominator"]
        == boundary_wcr["reliability_eligible_evaluable_replicate_count"]
    )
    assert (
        boundary_wcr["reliability_gated_final_pass_count"]
        == boundary_wcr["all_requested_reliability_gated_workflow_pass_rate"]["count"]
    )
    assert adequacy["sampled_wcr_ungated_p_decision_stability_passed"] is False
    assert "SAMPLED_WCR_UNGATED_P_DECISION_MONTE_CARLO_UNSTABLE" in adequacy["reason_codes"]

    common = result.boundary_null["cross_method_common_evaluable_comparison"]
    assert (
        sum(common["intrinsic_nominal_rejection_discordance_counts"].values())
        == common["common_evaluable_replicate_count"]
    )
    assert (
        sum(common["reliability_gated_workflow_pass_discordance_counts"].values())
        == common["common_evaluable_replicate_count"]
    )
    for rate in common["intrinsic_nominal_rejection_rates"].values():
        assert rate["denominator"] == common["common_evaluable_replicate_count"]
        assert rate["interval_method"] == "TWO_SIDED_WILSON_SCORE"


def test_combined_dependence_and_selection_stress_roles_propagate_locally() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(
            city_shared_improvement_scale=0.05,
            dependence_analysis_mode="KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST",
            unknown_endpoint_mnar_slope=1.0,
            minimum_evaluable_replicate_fraction=0.01,
            monte_carlo_replicates=32,
        )
    )
    for arm in (result.boundary_null, result.target_alternative):
        common = arm["cross_method_common_evaluable_comparison"]
        assert common["method_selection_authorized"] is False
        assert common["comparison_role"] == (
            "DEPENDENCE_MISMATCH_AND_OUTCOME_DEPENDENT_UNKNOWN_SELECTION_STRESS_WORKFLOW_PASS"
        )
        cr1 = arm["method_results"]["CR1_STUDENT_T"]
        assert cr1["one_sided_confidence_bound_coverage_role"] == (
            "DEPENDENCE_MISMATCH_AND_OUTCOME_DEPENDENT_SELECTION_STRESS_COVERAGE_"
            "AGAINST_PRE_UNKNOWN_TRUTH"
        )
        summary = cr1["estimate_operating_characteristics"]
        assert summary["reference_truth_binary64_hex"] is None
        assert summary["bias_binary64_hex"] is None
        assert summary["rmse_binary64_hex"] is None
        assert cr1["estimate_mean_difference_from_pre_unknown_truth_binary64_hex"] is not None
        assert "UNRESOLVED" in cr1["estimate_operating_characteristics_reference_truth_role"]


def test_evaluability_criterion_uses_interval_lower_bound_not_only_point_fraction() -> None:
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(
            monte_carlo_replicates=16,
            minimum_evaluable_replicate_fraction=1.0,
            maximum_monte_carlo_error=1.0,
        )
    )
    for arm in (result.boundary_null, result.target_alternative):
        for method in arm["method_results"].values():
            rate = method["evaluable_replicate_rate"]
            assert _rate(rate) == 1.0
            assert float.fromhex(rate["interval_lower_binary64_hex"]) < 1.0
    adequacy = result.numerical_adequacy
    assert adequacy["simulation_numerically_adequate"] is False
    assert "MINIMUM_EVALUABLE_REPLICATE_FRACTION_NOT_MET" in adequacy["reason_codes"]
    assert adequacy["evaluable_fraction_criterion"] == (
        "TWO_SIDED_WILSON_INTERVAL_LOWER_BOUND_AT_OR_ABOVE_DECLARED_MINIMUM"
    )


def test_algorithm_numerical_failure_is_an_independent_adequacy_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import cascade_pinn.evaluation.fh1_finite_cluster_power_lab as module

    def fail(*_args: object, **_kwargs: object) -> dict[str, object]:
        raise module.FH1FiniteClusterInferenceError("injected numerical failure")

    monkeypatch.setattr(module, "_candidate_method_payload", fail)
    result = run_fh1_finite_cluster_power_lab_v01(
        _scenario(
            monte_carlo_replicates=2,
            maximum_monte_carlo_error=1.0,
            minimum_evaluable_replicate_fraction=0.1,
        )
    )
    adequacy = result.numerical_adequacy
    assert adequacy["numerical_failure_replicate_count"] == 4
    assert adequacy["method_unavailable_due_to_numerical_failure_count"] == 8
    assert adequacy["numerical_failure_free"] is False
    assert adequacy["simulation_numerically_adequate"] is False
    assert "ALGORITHM_NUMERICAL_FAILURE_OBSERVED" in adequacy["reason_codes"]
