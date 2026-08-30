from __future__ import annotations

import hashlib
import json
import platform

import numpy as np
import pytest
import scipy

from cascade_pinn.evaluation.fh2_power_lab import (
    ARTIFACT_PURPOSE,
    RNG_ALGORITHM,
    FH2PowerLabError,
    FH2PowerLabResult,
    FH2PowerScenario,
    build_fh2_power_scenario,
    run_fh2_power_lab,
    validate_fh2_power_lab_result,
    validate_fh2_power_scenario,
)


def _parameters() -> dict[str, object]:
    return {
        "scenario_id": "fh2-degenerate-design",
        "scenario_source_sha256": "0" * 64,
        "simulation_code_sha256": "1" * 64,
        "design_plan_sha256": "2" * 64,
        "compute_environment_record_raw": b'{"environment":"unit-test"}\n',
        "city_parent_cluster_counts": (("city-a", 4),),
        "city_failure_probability_multipliers": (("city-a", 1.0),),
        "inference_cluster_level": "PARENT_CLUSTER",
        "cluster_dependence_analysis_mode": "MATCHED_REFERENCE_STRUCTURE",
        "comparator_mean_crps": 0.5,
        "city_shared_crps_scale": 0.0,
        "parent_cluster_shared_crps_scale": 0.0,
        "candidate_residual_crps_scale": 0.0,
        "comparator_residual_crps_scale": 0.0,
        "paired_residual_gaussian_copula_latent_correlation": 0.0,
        "failed_score": 1.0,
        "candidate_only_failure_probability": 0.0,
        "comparator_only_failure_probability": 0.0,
        "joint_failure_probability": 0.0,
        "minimum_comparator_mean_crps_for_ratio": 0.1,
        "minimum_relative_improvement": 0.5,
        "target_relative_improvement": 0.75,
        "alpha": 0.025,
        "minimum_inference_clusters": 4,
        "monte_carlo_replicates": 40,
        "monte_carlo_seed": 1729,
        "monte_carlo_confidence_level": 0.95,
        "maximum_monte_carlo_error": 0.1,
        "minimum_evaluable_replicate_fraction": 1.0,
    }


def _scenario(**overrides: object) -> FH2PowerScenario:
    parameters = _parameters()
    parameters.update(overrides)
    return build_fh2_power_scenario(**parameters)  # type: ignore[arg-type]


def _decoded(result: FH2PowerLabResult) -> dict[str, object]:
    return json.loads(result.canonical_json_bytes())


def _rate(record: dict[str, object]) -> float | None:
    value = record["estimate_binary64_hex"]
    return None if value is None else float.fromhex(value)  # type: ignore[arg-type]


def test_degenerate_boundary_and_target_are_hand_checkable_and_non_authorizing() -> None:
    scenario = _scenario()
    result = run_fh2_power_lab(scenario)

    assert validate_fh2_power_scenario(scenario)
    assert validate_fh2_power_lab_result(result, scenario=scenario)
    assert scenario.observational_parent_cluster_count == 4
    assert scenario.monte_carlo_replicate_count == 40
    assert scenario.monte_carlo_seed == 1729

    boundary = result.boundary_null
    target = result.target_alternative
    assert _rate(boundary["all_requested_replicate_diagnostic_pass_rate"]) == 0.0
    assert _rate(target["all_requested_replicate_diagnostic_pass_rate"]) == 1.0
    assert float.fromhex(
        boundary["estimate_operating_characteristics"]["mean_estimate_binary64_hex"]
    ) == pytest.approx(0.5)
    assert float.fromhex(
        target["estimate_operating_characteristics"]["mean_estimate_binary64_hex"]
    ) == pytest.approx(0.75)
    assert _rate(boundary["evaluable_replicate_conditional_reference_lower_bound_coverage"]) == 1.0
    assert _rate(target["evaluable_replicate_conditional_reference_lower_bound_coverage"]) == 1.0
    assert float.fromhex(boundary["reference_lower_bound_nominal_coverage_binary64_hex"]) == 0.975
    assert result.numerical_adequacy["simulation_numerically_adequate"] is True
    assert result.confirmatory_inference_authorized is False
    assert result.establishes_scientific_evidence_by_itself is False
    assert all(value is False for value in result.authority_flags.values())

    payload = _decoded(result)
    assert payload["artifact_purpose"] == ARTIFACT_PURPOSE
    assert payload["automatic_recommendation"] == {
        "confirmatory_method": None,
        "permitted": False,
        "sample_size": None,
        "status": "NO_AUTOMATIC_RECOMMENDATION_OR_FREEZE",
    }
    assert payload["reference_inference"]["confirmatory_validity_claimed"] is False
    assert (
        payload["numerical_adequacy"][
            "simulation_numerically_adequate_implies_scientific_design_pass"
        ]
        is False
    )


def test_scenario_and_result_are_deterministic_and_input_order_is_canonical() -> None:
    common = {
        "city_parent_cluster_counts": (("city-b", 3), ("city-a", 2)),
        "city_failure_probability_multipliers": (("city-b", 0.5), ("city-a", 1.0)),
        "minimum_inference_clusters": 5,
        "city_shared_crps_scale": 0.01,
        "cluster_dependence_analysis_mode": "KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST",
        "parent_cluster_shared_crps_scale": 0.01,
        "candidate_residual_crps_scale": 0.01,
        "comparator_residual_crps_scale": 0.02,
        "paired_residual_gaussian_copula_latent_correlation": 0.7,
    }
    first = _scenario(**common)
    second = _scenario(
        **{
            **common,
            "city_parent_cluster_counts": tuple(reversed(common["city_parent_cluster_counts"])),
            "city_failure_probability_multipliers": tuple(
                reversed(common["city_failure_probability_multipliers"])
            ),
        }
    )
    assert first.canonical_json_bytes() == second.canonical_json_bytes()
    first_result = run_fh2_power_lab(first)
    second_result = run_fh2_power_lab(second)
    assert first_result.canonical_json_bytes() == second_result.canonical_json_bytes()
    assert first_result.result_sha256 == second_result.result_sha256

    changed_seed = _scenario(**{**common, "monte_carlo_seed": 1730})
    changed_result = run_fh2_power_lab(changed_seed)
    assert (
        changed_seed.observational_parent_cluster_count == first.observational_parent_cluster_count
    )
    assert changed_result.canonical_json_bytes() != first_result.canonical_json_bytes()


def test_non_symmetric_failures_are_calibrated_on_the_post_penalty_estimand() -> None:
    scenario = _scenario(
        city_parent_cluster_counts=(("city-a", 10),),
        minimum_inference_clusters=10,
        monte_carlo_replicates=40,
        candidate_only_failure_probability=0.05,
        comparator_only_failure_probability=0.2,
    )
    scenario_payload = json.loads(scenario.canonical_json_bytes())
    distribution = scenario_payload["distribution_model"]
    assert float.fromhex(
        distribution["expected_post_penalty_comparator_mean_crps_binary64_hex"]
    ) == pytest.approx(0.6)
    assert float.fromhex(
        distribution["boundary_expected_post_penalty_candidate_mean_crps_binary64_hex"]
    ) == pytest.approx(0.3)
    calibrated_boundary_success_mean = float.fromhex(
        distribution["boundary_calibrated_candidate_success_mean_crps_binary64_hex"]
    )
    assert calibrated_boundary_success_mean == pytest.approx((0.3 - 0.05) / 0.95)
    assert calibrated_boundary_success_mean != pytest.approx(0.25)

    result = run_fh2_power_lab(scenario)
    for arm, requested in (
        (result.boundary_null, 0.5),
        (result.target_alternative, 0.75),
    ):
        assert 0.0 < _rate(arm["candidate_failure_rate"]) < 0.2
        assert 0.05 < _rate(arm["comparator_failure_rate"]) < 0.4
        assert _rate(arm["joint_failure_rate"]) == 0.0
        assert float.fromhex(arm["requested_relative_improvement_binary64_hex"]) == requested
        assert float.fromhex(
            arm["post_penalty_true_relative_improvement_binary64_hex"]
        ) == pytest.approx(requested, abs=1e-14)
        assert (
            float.fromhex(arm["analytic_post_penalty_calibration_absolute_error_binary64_hex"])
            <= 64.0 * np.finfo(np.float64).eps
        )
        assert arm["observational_parent_event_cluster_count_per_replicate"] == 10

    payload = _decoded(result)
    sample_size = payload["unit_and_reference_count_accounting"]
    assert sample_size["observational_parent_event_cluster_count_per_replicate"] == 10
    assert sample_size["monte_carlo_replicates_contribute_to_n"] is False
    assert sample_size["random_seed_contributes_to_n"] is False
    assert sample_size["machine_count_contributes_to_n"] is False


def test_denominator_separation_failure_is_reported_without_a_pseudo_decision() -> None:
    result = run_fh2_power_lab(_scenario(minimum_comparator_mean_crps_for_ratio=0.5))
    for arm, expected_conditional_role in (
        (
            result.boundary_null,
            "EVALUABLE_REPLICATE_CONDITIONAL_BOUNDARY_REFERENCE_TYPE_I_ERROR_"
            "OPERATING_CHARACTERISTIC_DIAGNOSTIC_ONLY",
        ),
        (
            result.target_alternative,
            "EVALUABLE_REPLICATE_CONDITIONAL_TARGET_REFERENCE_POWER_"
            "OPERATING_CHARACTERISTIC_DIAGNOSTIC_ONLY",
        ),
    ):
        assert _rate(arm["denominator_separation_failure_rate"]) == 1.0
        assert _rate(arm["evaluable_replicate_rate"]) == 0.0
        assert (
            arm["evaluable_replicate_conditional_diagnostic_pass_rate"]["estimate_binary64_hex"]
            is None
        )
        assert _rate(arm["all_requested_replicate_diagnostic_pass_rate"]) == 0.0
        assert (
            arm["evaluable_replicate_conditional_reference_lower_bound_coverage"][
                "estimate_binary64_hex"
            ]
            is None
        )
        assert float.fromhex(arm["reference_lower_bound_nominal_coverage_binary64_hex"]) == 0.975
        assert (
            arm["all_requested_replicate_diagnostic_pass_rate_role"]
            == "ALL_REQUESTED_REPLICATE_DIAGNOSTIC_PASS_PROBABILITY_NOT_TYPE_I_ERROR_"
            "OR_POWER_WHEN_NON_EVALUABLE"
        )
        assert (
            arm["evaluable_replicate_conditional_diagnostic_pass_rate_role"]
            == expected_conditional_role
        )
        assert arm["estimate_operating_characteristics"]["mean_estimate_binary64_hex"] is None
    assert result.numerical_adequacy["simulation_numerically_adequate"] is False
    assert _decoded(result)["automatic_recommendation"]["sample_size"] is None


def test_insufficient_inference_clusters_are_reported_not_silently_relaxed() -> None:
    result = run_fh2_power_lab(_scenario(minimum_inference_clusters=5))
    for arm in (result.boundary_null, result.target_alternative):
        assert _rate(arm["insufficient_inference_cluster_rate"]) == 1.0
        assert _rate(arm["evaluable_replicate_rate"]) == 0.0
        assert _rate(arm["diagnostic_method_failure_rate"]) == 0.0
    assert result.numerical_adequacy["simulation_numerically_adequate"] is False


def test_low_mc_precision_never_creates_a_recommendation() -> None:
    result = run_fh2_power_lab(_scenario(monte_carlo_replicates=2, maximum_monte_carlo_error=0.001))
    adequacy = result.numerical_adequacy
    assert adequacy["simulation_numerically_adequate"] is False
    assert "EXPLICIT_MC_ERROR_THRESHOLD_NOT_MET" in adequacy["reason_codes"]
    recommendation = _decoded(result)["automatic_recommendation"]
    assert recommendation["permitted"] is False
    assert recommendation["sample_size"] is None
    assert recommendation["confirmatory_method"] is None


def test_city_imbalance_and_failure_concentration_are_explicit() -> None:
    scenario = _scenario(
        city_parent_cluster_counts=(("city-a", 2), ("city-b", 6)),
        city_failure_probability_multipliers=(("city-a", 0.0), ("city-b", 1.0)),
        minimum_inference_clusters=8,
        candidate_only_failure_probability=0.1,
    )
    result = run_fh2_power_lab(scenario)
    payload = _decoded(result)
    scenario_payload = json.loads(scenario.canonical_json_bytes())
    assert float.fromhex(
        scenario_payload["distribution_model"]["average_candidate_failure_probability_binary64_hex"]
    ) == pytest.approx(0.075)
    assert payload["cluster_imbalance"]["unequal_city_cluster_counts_present"] is True
    assert (
        float.fromhex(
            payload["cluster_imbalance"]["maximum_to_minimum_city_cluster_count_ratio_binary64_hex"]
        )
        == 3.0
    )
    rows = {row["city_id"]: row for row in result.boundary_null["city_failure_concentration_rows"]}
    assert _rate(rows["city-a"]["candidate_failure_rate"]) == 0.0
    assert _rate(rows["city-b"]["candidate_failure_rate"]) > 0.0


def test_dependence_mode_fails_closed_and_mismatch_roles_are_stress_only() -> None:
    missing_mode = _parameters()
    missing_mode.pop("cluster_dependence_analysis_mode")
    with pytest.raises(TypeError, match="cluster_dependence_analysis_mode"):
        build_fh2_power_scenario(**missing_mode)  # type: ignore[arg-type]
    with pytest.raises(FH2PowerLabError, match="does not match"):
        _scenario(city_shared_crps_scale=0.01)
    with pytest.raises(FH2PowerLabError, match="does not match"):
        _scenario(cluster_dependence_analysis_mode=("KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST"))
    with pytest.raises(FH2PowerLabError, match="does not match"):
        _scenario(
            city_parent_cluster_counts=(("city-a", 2), ("city-b", 2)),
            city_failure_probability_multipliers=(("city-a", 1.0), ("city-b", 1.0)),
            inference_cluster_level="CITY",
            cluster_dependence_analysis_mode=("KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST"),
            minimum_inference_clusters=2,
        )

    scenario = _scenario(
        city_shared_crps_scale=0.01,
        cluster_dependence_analysis_mode="KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST",
    )
    scenario_payload = json.loads(scenario.canonical_json_bytes())
    assert scenario_payload["study_design"]["reference_dependence_structure_concordant"] is False
    result_payload = _decoded(run_fh2_power_lab(scenario))
    assert (
        result_payload["reference_inference"]["reference_dependence_structure_concordant"] is False
    )
    for arm_name in ("boundary_null", "target_alternative"):
        roles = (
            result_payload[arm_name]["all_requested_replicate_diagnostic_pass_rate_role"],
            result_payload[arm_name]["evaluable_replicate_conditional_diagnostic_pass_rate_role"],
        )
        for role in roles:
            assert "TYPE_I" not in role
            assert "POWER" not in role
            assert "MISMATCH_STRESS" in role


def test_fixed_seed_city_dependence_counterexample_remains_visible() -> None:
    common = {
        "city_parent_cluster_counts": tuple((f"city-{index}", 5) for index in range(4)),
        "city_failure_probability_multipliers": tuple((f"city-{index}", 1.0) for index in range(4)),
        "city_shared_crps_scale": 0.15,
        "parent_cluster_shared_crps_scale": 0.0,
        "candidate_residual_crps_scale": 0.005,
        "comparator_residual_crps_scale": 0.005,
        "paired_residual_gaussian_copula_latent_correlation": 0.0,
        "minimum_relative_improvement": 0.1,
        "target_relative_improvement": 0.2,
        "monte_carlo_replicates": 600,
        "minimum_evaluable_replicate_fraction": 1.0,
        "maximum_monte_carlo_error": 0.1,
    }
    mismatched = run_fh2_power_lab(
        _scenario(
            **common,
            inference_cluster_level="PARENT_CLUSTER",
            cluster_dependence_analysis_mode=("KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST"),
            minimum_inference_clusters=20,
        )
    )
    city_matched = run_fh2_power_lab(
        _scenario(
            **common,
            inference_cluster_level="CITY",
            cluster_dependence_analysis_mode="MATCHED_REFERENCE_STRUCTURE",
            minimum_inference_clusters=4,
        )
    )
    mismatched_boundary = mismatched.boundary_null
    matched_boundary = city_matched.boundary_null
    mismatched_pass = _rate(
        mismatched_boundary["evaluable_replicate_conditional_diagnostic_pass_rate"]
    )
    matched_pass = _rate(matched_boundary["evaluable_replicate_conditional_diagnostic_pass_rate"])
    mismatched_coverage = _rate(
        mismatched_boundary["evaluable_replicate_conditional_reference_lower_bound_coverage"]
    )
    matched_coverage = _rate(
        matched_boundary["evaluable_replicate_conditional_reference_lower_bound_coverage"]
    )
    assert mismatched_pass is not None and matched_pass is not None
    assert mismatched_coverage is not None and matched_coverage is not None
    assert mismatched_pass - matched_pass > 0.10
    assert matched_coverage - mismatched_coverage > 0.10


def test_city_reference_records_observational_n_inference_g_and_g_minus_one_df() -> None:
    scenario = _scenario(
        city_parent_cluster_counts=(("city-a", 2), ("city-b", 6)),
        city_failure_probability_multipliers=(("city-a", 1.0), ("city-b", 1.0)),
        inference_cluster_level="CITY",
        cluster_dependence_analysis_mode="MATCHED_REFERENCE_STRUCTURE",
        city_shared_crps_scale=0.01,
        minimum_inference_clusters=2,
    )
    scenario_payload = json.loads(scenario.canonical_json_bytes())
    design = scenario_payload["study_design"]
    assert design["observational_unit"] == "PARENT_EVENT_CLUSTER"
    assert design["observational_parent_event_cluster_count"] == 8
    assert design["inference_unit"] == "CITY"
    assert design["inference_cluster_count"] == 2
    assert design["reference_degrees_of_freedom"] == 1
    assert design["scientific_sample_size_claimed_or_frozen"] is False

    result_payload = _decoded(run_fh2_power_lab(scenario))
    accounting = result_payload["unit_and_reference_count_accounting"]
    assert accounting["observational_parent_event_cluster_count_per_replicate"] == 8
    assert accounting["observational_unit"] == "PARENT_EVENT_CLUSTER"
    assert accounting["inference_cluster_count_per_replicate"] == 2
    assert accounting["inference_unit"] == "CITY"
    assert accounting["reference_degrees_of_freedom_per_replicate"] == 1
    assert "scientific_unit" not in accounting


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("cluster_dependence_analysis_mode", "UNKNOWN"),
        ("comparator_mean_crps", True),
        ("comparator_mean_crps", float("nan")),
        ("failed_score", float("inf")),
        ("paired_residual_gaussian_copula_latent_correlation", 2.0),
        ("monte_carlo_replicates", True),
        ("monte_carlo_seed", True),
        ("minimum_inference_clusters", 1),
        ("target_relative_improvement", 0.5),
    ],
)
def test_exact_types_finiteness_and_domains_fail_closed(field: str, value: object) -> None:
    with pytest.raises((FH2PowerLabError, TypeError)):
        _scenario(**{field: value})


def test_nested_bool_nan_and_invalid_support_fail_closed() -> None:
    with pytest.raises(FH2PowerLabError, match="exact integer"):
        _scenario(city_parent_cluster_counts=(("city-a", True),))
    with pytest.raises(FH2PowerLabError, match="finite float"):
        _scenario(city_failure_probability_multipliers=(("city-a", float("nan")),))
    with pytest.raises(FH2PowerLabError, match="probabilities exceed one"):
        _scenario(
            candidate_only_failure_probability=0.5,
            comparator_only_failure_probability=0.4,
            joint_failure_probability=0.2,
        )
    with pytest.raises(FH2PowerLabError, match="support would become negative"):
        _scenario(candidate_residual_crps_scale=0.2)
    with pytest.raises(FH2PowerLabError, match="below one for effect calibration"):
        _scenario(candidate_only_failure_probability=1.0)


def test_factory_immutability_environment_binding_and_tamper_detection() -> None:
    with pytest.raises(TypeError, match="factory-issued"):
        FH2PowerScenario()
    with pytest.raises(TypeError, match="factory-issued"):
        FH2PowerLabResult()

    scenario = _scenario()
    assert (
        scenario.caller_compute_environment_sha256
        == hashlib.sha256(_parameters()["compute_environment_record_raw"]).hexdigest()
    )
    with pytest.raises(AttributeError, match="immutable"):
        scenario.anything = 1  # type: ignore[attr-defined]

    scenario_payload = json.loads(scenario.canonical_json_bytes())
    scenario_payload["study_design"]["observational_parent_event_cluster_count"] = 99
    scenario_raw = (
        json.dumps(
            scenario_payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        + b"\n"
    )
    object.__setattr__(scenario, "_canonical_bytes", scenario_raw)
    object.__setattr__(scenario, "_scenario_sha256", hashlib.sha256(scenario_raw).hexdigest())
    with pytest.raises(FH2PowerLabError):
        validate_fh2_power_scenario(scenario)

    clean = _scenario()
    result = run_fh2_power_lab(clean)
    result_payload = json.loads(result.canonical_json_bytes())
    result_payload["authority"]["confirmatory_inference_authorized"] = True
    result_raw = (
        json.dumps(
            result_payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        + b"\n"
    )
    object.__setattr__(result, "_canonical_bytes", result_raw)
    object.__setattr__(result, "_result_sha256", hashlib.sha256(result_raw).hexdigest())
    with pytest.raises(FH2PowerLabError, match="authority"):
        _ = result.boundary_null

    identity_tamper = run_fh2_power_lab(clean)
    identity_payload = json.loads(identity_tamper.canonical_json_bytes())
    identity_payload["identity"]["runtime_environment"]["scipy_version"] = "tampered"
    identity_raw = (
        json.dumps(
            identity_payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        + b"\n"
    )
    object.__setattr__(identity_tamper, "_canonical_bytes", identity_raw)
    object.__setattr__(
        identity_tamper,
        "_result_sha256",
        hashlib.sha256(identity_raw).hexdigest(),
    )
    with pytest.raises(FH2PowerLabError, match="bound-scenario reconstruction"):
        _ = identity_tamper.result_sha256

    replay_tamper = run_fh2_power_lab(clean)
    replay_payload = json.loads(replay_tamper.canonical_json_bytes())
    replay_payload["boundary_null"]["post_penalty_true_relative_improvement_binary64_hex"] = (
        0.25
    ).hex()
    replay_raw = (
        json.dumps(
            replay_payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        + b"\n"
    )
    object.__setattr__(replay_tamper, "_canonical_bytes", replay_raw)
    object.__setattr__(
        replay_tamper,
        "_result_sha256",
        hashlib.sha256(replay_raw).hexdigest(),
    )
    with pytest.raises(FH2PowerLabError, match="deterministic full replay"):
        validate_fh2_power_lab_result(replay_tamper, scenario=clean)


def test_rng_code_plan_environment_and_cross_machine_nonpooling_are_recorded() -> None:
    scenario = _scenario()
    scenario_payload = json.loads(scenario.canonical_json_bytes())
    assert scenario_payload["monte_carlo"]["rng_algorithm"] == RNG_ALGORITHM
    runtime = scenario_payload["identity"]["runtime_environment"]
    assert runtime == {
        "architecture": {
            "bits": platform.architecture()[0],
            "linkage": platform.architecture()[1],
        },
        "machine": platform.machine(),
        "numpy_version": np.__version__,
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "runtime_environment_semantics_externally_verified": False,
        "scipy_version": scipy.__version__,
    }
    assert scenario_payload["identity"]["simulation_code_sha256"] == "1" * 64
    assert scenario_payload["identity"]["design_plan_sha256"] == "2" * 64
    assert (
        scenario_payload["identity"][
            "caller_compute_environment_record_semantics_externally_verified"
        ]
        is False
    )

    result_payload = _decoded(run_fh2_power_lab(scenario))
    assert result_payload["identity"]["rng_algorithm"] == RNG_ALGORITHM
    assert result_payload["identity"]["runtime_environment"] == runtime
    assert result_payload["machine_pooling"]["cross_machine_replicate_pooling_allowed"] is False
    assert (
        result_payload["machine_pooling"]["duplicate_seed_stream_replicate_pooling_allowed"]
        is False
    )
    assert (
        result_payload["machine_pooling"]["same_seed_streams_are_independent_replicates"] is False
    )
    assert (
        result_payload["machine_pooling"]["required_analysis"]
        == "SEPARATE_ENVIRONMENT_AND_SEED_STREAM_SPECIFIC_RESULTS"
    )
