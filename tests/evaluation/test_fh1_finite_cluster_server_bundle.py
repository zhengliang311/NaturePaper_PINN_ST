from __future__ import annotations

import hashlib
import json
import math

import pytest

import cascade_pinn.evaluation.fh1_finite_cluster_power_lab as power_lab_module
from cascade_pinn.evaluation.fh1_finite_cluster_power_lab import (
    FH1FiniteClusterPowerScenarioV01,
    build_fh1_finite_cluster_power_scenario_v01,
    run_fh1_finite_cluster_power_lab_v01,
    validate_fh1_finite_cluster_power_result_factory_binding_v01,
)
from cascade_pinn.evaluation.fh1_finite_cluster_server_bundle import (
    FH1FiniteClusterServerBundleError,
    FH1FiniteClusterServerSemanticProjectionV01,
    binary64_ulp_distance_v01,
    build_fh1_finite_cluster_server_semantic_projection_v01,
    build_fh1_finite_cluster_transport_projection_from_factory_result_v01,
    compare_fh1_finite_cluster_server_semantic_projections_v01,
    load_fh1_finite_cluster_server_semantic_projection_v01,
    materialize_fh1_finite_cluster_power_scenario_from_server_projection_v01,
    validate_fh1_finite_cluster_server_semantic_comparison_v01,
    validate_fh1_finite_cluster_server_semantic_projection_source_replay_v01,
    validate_fh1_finite_cluster_server_semantic_projection_v01,
)


def _parameters() -> dict[str, object]:
    return {
        "scenario_id": "fh1-server-bundle-unit-test",
        "scenario_source_sha256": "0" * 64,
        "simulation_code_sha256": "1" * 64,
        "design_plan_sha256": "2" * 64,
        "compute_environment_record_raw": b'{"environment":"unit-test-a"}\n',
        "city_parent_cluster_counts": (("city-a", 3), ("city-b", 3)),
        "city_failure_probability_multipliers": (("city-a", 1.0), ("city-b", 1.0)),
        "city_unknown_probability_multipliers": (("city-a", 1.0), ("city-b", 1.0)),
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
        "unknown_endpoint_handling_rule": "CURRENT_SCORE_BRIDGE_BLOCK_ANY_UNKNOWN",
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
    return build_fh1_finite_cluster_power_scenario_v01(**parameters)  # type: ignore[arg-type]


def _projection(**scenario_overrides: object) -> FH1FiniteClusterServerSemanticProjectionV01:
    scenario = _scenario(**scenario_overrides)
    result = run_fh1_finite_cluster_power_lab_v01(scenario)
    return build_fh1_finite_cluster_server_semantic_projection_v01(
        scenario=scenario,
        result=result,
    )


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def _load_payload(payload: dict[str, object]) -> FH1FiniteClusterServerSemanticProjectionV01:
    raw = _canonical(payload)
    return load_fh1_finite_cluster_server_semantic_projection_v01(
        raw,
        expected_projection_sha256=hashlib.sha256(raw).hexdigest(),
    )


def _expected_bindings(
    projection: FH1FiniteClusterServerSemanticProjectionV01,
) -> dict[str, object]:
    return {
        "expected_design_plan_sha256": "2" * 64,
        "expected_scenario_source_sha256": "0" * 64,
        "expected_simulation_code_sha256": "1" * 64,
        "expected_monte_carlo_seed": 1729,
        "expected_scenario_configuration_sha256": (projection.scenario_configuration_sha256),
    }


def _scenario_configuration_sha256_from_payload(payload: dict[str, object]) -> str:
    scenario = json.loads(json.dumps(payload["scenario_semantics"]))
    scenario.pop("identity")
    scenario["monte_carlo"].pop("seed")
    return hashlib.sha256(_canonical(scenario)).hexdigest()


def _contains_key(value: object, key: str) -> bool:
    if type(value) is dict:
        return key in value or any(_contains_key(child, key) for child in value.values())
    if type(value) is list:
        return any(_contains_key(child, key) for child in value)
    return False


def test_different_environment_records_have_identical_semantic_projection() -> None:
    left_scenario = _scenario()
    right_scenario = _scenario(compute_environment_record_raw=b'{"environment":"unit-test-b"}\n')
    assert left_scenario.scenario_sha256 != right_scenario.scenario_sha256

    left_result = run_fh1_finite_cluster_power_lab_v01(left_scenario)
    right_result = run_fh1_finite_cluster_power_lab_v01(right_scenario)
    left = build_fh1_finite_cluster_server_semantic_projection_v01(
        scenario=left_scenario,
        result=left_result,
    )
    right = build_fh1_finite_cluster_server_semantic_projection_v01(
        scenario=right_scenario,
        result=right_result,
    )

    assert validate_fh1_finite_cluster_server_semantic_projection_source_replay_v01(left)
    assert validate_fh1_finite_cluster_server_semantic_projection_source_replay_v01(right)
    assert left.canonical_json_bytes() == right.canonical_json_bytes()
    payload = json.loads(left.canonical_json_bytes())
    for forbidden in (
        "caller_compute_environment_record_sha256",
        "runtime_environment",
        "scenario_sha256",
    ):
        assert not _contains_key(payload, forbidden)
    assert set(left.authority_flags.values()) == {False}
    assert set(left.pooling_flags.values()) == {False}

    comparison = compare_fh1_finite_cluster_server_semantic_projections_v01(left, right)
    assert validate_fh1_finite_cluster_server_semantic_comparison_v01(comparison)
    assert comparison.comparison["status"] == "COMPARABLE_LOCAL_SOURCE_REPLAY_DIAGNOSTIC_ONLY"
    assert comparison.comparison["exact_semantic_equality"] is True
    assert comparison.comparison["independent_manifest_verified"] is False
    assert comparison.comparison["machine_bound_replay_receipt_verified"] is False
    assert comparison.comparison["scientific_repeatability_assessment_available"] is False
    assert comparison.differences == []


def test_manifest_load_materialize_run_and_reproject_closes_cross_environment_replay() -> None:
    source = _projection()
    transported = load_fh1_finite_cluster_server_semantic_projection_v01(
        source.canonical_json_bytes(),
        expected_projection_sha256=source.semantic_projection_sha256,
    )
    assert validate_fh1_finite_cluster_server_semantic_projection_v01(transported)
    with pytest.raises(FH1FiniteClusterServerBundleError, match="source artifacts"):
        validate_fh1_finite_cluster_server_semantic_projection_source_replay_v01(transported)

    scenario = materialize_fh1_finite_cluster_power_scenario_from_server_projection_v01(
        transported,
        compute_environment_record_raw=b'{"environment":"unit-test-target"}\n',
        **_expected_bindings(transported),
    )
    replay = build_fh1_finite_cluster_server_semantic_projection_v01(
        scenario=scenario,
        result=run_fh1_finite_cluster_power_lab_v01(scenario),
    )
    assert replay.canonical_json_bytes() == transported.canonical_json_bytes()
    transport_comparison = compare_fh1_finite_cluster_server_semantic_projections_v01(
        transported, transported
    )
    assert transport_comparison.comparison["status"] == "UNVERIFIED_TRANSPORT_ONLY"
    assert transport_comparison.comparison["exact_semantic_equality"] is None
    assert transport_comparison.comparison["exact_transport_byte_equality"] is True


def test_factory_binding_and_transport_projection_do_not_rerun_power_lab(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario = _scenario(monte_carlo_replicates=1)
    result = run_fh1_finite_cluster_power_lab_v01(scenario)
    broad = build_fh1_finite_cluster_server_semantic_projection_v01(
        scenario=scenario,
        result=result,
    )
    calls: list[FH1FiniteClusterPowerScenarioV01] = []

    def forbidden_rerun(
        replay_scenario: FH1FiniteClusterPowerScenarioV01,
    ) -> object:
        calls.append(replay_scenario)
        raise AssertionError("factory binding and transport projection must not rerun")

    monkeypatch.setattr(
        power_lab_module,
        "run_fh1_finite_cluster_power_lab_v01",
        forbidden_rerun,
    )

    assert validate_fh1_finite_cluster_power_result_factory_binding_v01(
        result,
        scenario=scenario,
    )
    transport = build_fh1_finite_cluster_transport_projection_from_factory_result_v01(
        scenario=scenario,
        result=result,
    )

    assert calls == []
    assert transport.local_source_replay_verified is False
    assert transport.canonical_json_bytes() == broad.canonical_json_bytes()


def test_manifest_loader_rejects_wrong_digest_duplicate_keys_and_noncanonical_json() -> None:
    projection = _projection()
    raw = projection.canonical_json_bytes()
    with pytest.raises(FH1FiniteClusterServerBundleError, match="manifest digest"):
        load_fh1_finite_cluster_server_semantic_projection_v01(
            raw,
            expected_projection_sha256="f" * 64,
        )

    duplicate = raw.replace(
        b"{",
        b'{"schema_version":"duplicate",',
        1,
    )
    with pytest.raises(FH1FiniteClusterServerBundleError, match="duplicate JSON"):
        load_fh1_finite_cluster_server_semantic_projection_v01(
            duplicate,
            expected_projection_sha256=hashlib.sha256(duplicate).hexdigest(),
        )

    pretty = json.dumps(json.loads(raw), indent=2, sort_keys=True).encode("utf-8")
    with pytest.raises(FH1FiniteClusterServerBundleError, match="canonical JSON"):
        load_fh1_finite_cluster_server_semantic_projection_v01(
            pretty,
            expected_projection_sha256=hashlib.sha256(pretty).hexdigest(),
        )


@pytest.mark.parametrize("forbidden_key", ["runtime_environment", "hostname"])
def test_loader_rejects_environment_identity_injected_at_any_depth(
    forbidden_key: str,
) -> None:
    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["boundary_null"][forbidden_key] = {"fake": True}
    with pytest.raises(FH1FiniteClusterServerBundleError, match="machine-bound keys"):
        _load_payload(payload)


def test_loader_rejects_boolean_integer_aliases_in_fixed_safety_flags() -> None:
    payload = json.loads(_projection().canonical_json_bytes())
    payload["authority"]["publication_claim_authorized"] = 0
    with pytest.raises(FH1FiniteClusterServerBundleError, match="semantics drifted"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["authority"]["publication_claim_authorized"] = 0
    with pytest.raises(FH1FiniteClusterServerBundleError, match="authority drifted"):
        _load_payload(payload)


def test_loader_rejects_forged_scientific_authority_in_result_semantics() -> None:
    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["reference_inference"]["confirmatory_validity_claimed"] = True
    with pytest.raises(FH1FiniteClusterServerBundleError, match="safety invariant"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["unit_accounting"][
        "monte_carlo_replicates_contribute_to_scientific_n"
    ] = True
    with pytest.raises(FH1FiniteClusterServerBundleError, match="safety invariant"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["automatic_recommendation"]["permitted"] = True
    with pytest.raises(FH1FiniteClusterServerBundleError, match="safety invariant"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["boundary_null"]["cross_method_common_evaluable_comparison"][
        "method_selection_authorized"
    ] = True
    with pytest.raises(FH1FiniteClusterServerBundleError, match="authorization"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["method_identity"]["conditional_pass_rates_directly_comparable"] = (
        True
    )
    with pytest.raises(FH1FiniteClusterServerBundleError, match="selection safety"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["reference_inference"][
        "production_workflow_operating_characteristics_authorized"
    ] = True
    with pytest.raises(FH1FiniteClusterServerBundleError, match="reference-inference"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["reference_inference"][
        "wcr_confidence_bound_inversion_implemented"
    ] = True
    with pytest.raises(FH1FiniteClusterServerBundleError, match="reference-inference"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["reference_inference"]["reference_rate_role_blockers"] = []
    with pytest.raises(FH1FiniteClusterServerBundleError, match="reference-inference"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["reference_inference"]["fake_readiness_authorized"] = True
    with pytest.raises(FH1FiniteClusterServerBundleError, match="reference-inference"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["boundary_null"]["reference_type_i_or_power_role_permitted"] = True
    with pytest.raises(FH1FiniteClusterServerBundleError, match="authorization"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["result_semantics"]["boundary_null"]["reference_rate_role_blockers"] = []
    with pytest.raises(FH1FiniteClusterServerBundleError, match="authorization"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["scenario_semantics"]["failure_and_unknown"][
        "paired_attempt_failure_process_reproduced"
    ] = True
    payload["comparison_key"]["scenario_configuration_sha256"] = (
        _scenario_configuration_sha256_from_payload(payload)
    )
    with pytest.raises(FH1FiniteClusterServerBundleError, match="diagnostic-scope"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["scenario_semantics"]["failure_and_unknown"]["fake_readiness_authorized"] = True
    payload["comparison_key"]["scenario_configuration_sha256"] = (
        _scenario_configuration_sha256_from_payload(payload)
    )
    with pytest.raises(FH1FiniteClusterServerBundleError, match="diagnostic-scope"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    payload["scenario_semantics"]["decision"]["fake_readiness_authorized"] = True
    payload["comparison_key"]["scenario_configuration_sha256"] = (
        _scenario_configuration_sha256_from_payload(payload)
    )
    with pytest.raises(FH1FiniteClusterServerBundleError, match="diagnostic-scope"):
        _load_payload(payload)


def test_loader_rejects_malformed_rng_and_excessive_nesting() -> None:
    payload = json.loads(_projection().canonical_json_bytes())
    payload["scenario_semantics"]["rng"] = []
    payload["comparison_key"]["scenario_configuration_sha256"] = (
        _scenario_configuration_sha256_from_payload(payload)
    )
    with pytest.raises(FH1FiniteClusterServerBundleError, match="RNG or Monte Carlo"):
        _load_payload(payload)

    payload = json.loads(_projection().canonical_json_bytes())
    nested: object = 0
    for _ in range(130):
        nested = [nested]
    payload["result_semantics"]["boundary_null"]["transport_padding"] = nested
    with pytest.raises(FH1FiniteClusterServerBundleError, match="nesting-depth"):
        _load_payload(payload)


def test_generic_projection_validation_checks_exact_result_scenario_binding() -> None:
    left_scenario = _scenario()
    right_scenario = _scenario(compute_environment_record_raw=b'{"environment":"unit-test-b"}\n')
    projection = build_fh1_finite_cluster_server_semantic_projection_v01(
        scenario=left_scenario,
        result=run_fh1_finite_cluster_power_lab_v01(left_scenario),
    )
    object.__setattr__(
        projection,
        "_result",
        run_fh1_finite_cluster_power_lab_v01(right_scenario),
    )
    with pytest.raises(FH1FiniteClusterServerBundleError, match="not bound"):
        validate_fh1_finite_cluster_server_semantic_projection_v01(projection)


def test_materializer_requires_all_independently_expected_identities() -> None:
    projection = _projection()
    expected = _expected_bindings(projection)
    expected["expected_simulation_code_sha256"] = "3" * 64
    with pytest.raises(
        FH1FiniteClusterServerBundleError,
        match="independently expected identities",
    ):
        materialize_fh1_finite_cluster_power_scenario_from_server_projection_v01(
            projection,
            compute_environment_record_raw=b'{"environment":"target"}\\n',
            **expected,
        )


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"design_plan_sha256": "3" * 64}, "design_plan_sha256"),
        ({"scenario_source_sha256": "4" * 64}, "scenario_source_sha256"),
        ({"simulation_code_sha256": "5" * 64}, "simulation_code_sha256"),
        ({"monte_carlo_seed": 1730}, "monte_carlo_seed"),
    ],
)
def test_different_design_source_code_or_seed_is_hard_incomparable(
    overrides: dict[str, object], field: str
) -> None:
    comparison = compare_fh1_finite_cluster_server_semantic_projections_v01(
        _projection(),
        _projection(**overrides),
    )
    summary = comparison.comparison
    assert summary["status"] == "INCOMPARABLE"
    assert summary["exact_semantic_equality"] is None
    assert summary["recursive_leaf_difference_count"] is None
    assert comparison.differences == []
    assert summary["comparability_mismatches"] == [
        {
            "field": field,
            "left_value": _parameters()[field],
            "right_value": overrides[field],
        }
    ]


def test_transport_diagnostic_reports_one_ulp_and_signed_zero_distance() -> None:
    baseline = _projection()
    payload = json.loads(baseline.canonical_json_bytes())
    metric = payload["result_semantics"]["boundary_null"][
        "pre_unknown_estimator_operating_characteristics"
    ]
    observed = float.fromhex(metric["mean_estimate_binary64_hex"])
    metric["mean_estimate_binary64_hex"] = math.nextafter(observed, math.inf).hex()
    drifted = _load_payload(payload)

    comparison = compare_fh1_finite_cluster_server_semantic_projections_v01(
        baseline,
        drifted,
    )
    assert comparison.comparison["status"] == "UNVERIFIED_TRANSPORT_ONLY"
    assert comparison.comparison["exact_semantic_equality"] is None
    assert comparison.comparison["paired_finite_binary64_leaf_difference_count"] == 1
    assert comparison.differences[0]["binary64_ulp_distance"] == 1

    payload = json.loads(baseline.canonical_json_bytes())
    rate = payload["result_semantics"]["boundary_null"]["all_generated_unknown_endpoint_rate"]
    assert rate["estimate_binary64_hex"] == "0x0.0p+0"
    rate["estimate_binary64_hex"] = "-0x0.0p+0"
    signed_zero = _load_payload(payload)
    zero_comparison = compare_fh1_finite_cluster_server_semantic_projections_v01(
        baseline,
        signed_zero,
    )
    difference = zero_comparison.differences[0]
    assert difference["binary64_absolute_difference_hex"] == "0x0.0p+0"
    assert difference["binary64_absolute_difference_overflow"] is False
    assert difference["binary64_ulp_distance"] == 1


def test_boolean_decision_flip_and_categorical_status_change_are_separate() -> None:
    baseline = _projection()
    payload = json.loads(baseline.canonical_json_bytes())
    boundary = payload["result_semantics"]["boundary_null"]
    boundary["complete_case_estimand_calibrated"] = False
    common = boundary["cross_method_common_evaluable_comparison"]
    common["comparison_role"] = "TEST_ONLY_CHANGED_ROLE"
    drifted = _load_payload(payload)

    comparison = compare_fh1_finite_cluster_server_semantic_projections_v01(
        baseline,
        drifted,
    )
    assert comparison.comparison["status"] == "UNVERIFIED_TRANSPORT_ONLY"
    assert comparison.comparison["exact_semantic_equality"] is None
    assert comparison.comparison["decision_flip_count"] == 1
    assert comparison.comparison["status_change_count"] == 1
    by_pointer = {item["json_pointer"]: item for item in comparison.differences}
    assert (
        by_pointer["/result_semantics/boundary_null/complete_case_estimand_calibrated"][
            "decision_flip"
        ]
        is True
    )
    assert (
        by_pointer[
            "/result_semantics/boundary_null/"
            "cross_method_common_evaluable_comparison/comparison_role"
        ]["status_change"]
        is True
    )


def test_scenario_configuration_drift_is_hard_incomparable() -> None:
    baseline = _projection()
    payload = json.loads(baseline.canonical_json_bytes())
    decision = payload["scenario_semantics"]["decision"]
    observed = float.fromhex(decision["alpha_binary64_hex"])
    decision["alpha_binary64_hex"] = math.nextafter(observed, math.inf).hex()
    payload["comparison_key"]["scenario_configuration_sha256"] = (
        _scenario_configuration_sha256_from_payload(payload)
    )
    drifted = _load_payload(payload)

    comparison = compare_fh1_finite_cluster_server_semantic_projections_v01(baseline, drifted)
    assert comparison.comparison["status"] == "INCOMPARABLE"
    assert comparison.comparison["exact_semantic_equality"] is None
    assert comparison.differences == []
    assert comparison.comparison["comparability_mismatches"] == [
        {
            "field": "scenario_configuration_sha256",
            "left_value": baseline.scenario_configuration_sha256,
            "right_value": drifted.scenario_configuration_sha256,
        }
    ]


def test_hex_looking_categorical_role_is_not_reported_as_binary64() -> None:
    baseline_payload = json.loads(_projection().canonical_json_bytes())
    left_payload = json.loads(json.dumps(baseline_payload))
    right_payload = json.loads(json.dumps(baseline_payload))
    path = ["result_semantics", "boundary_null", "cross_method_common_evaluable_comparison"]
    left_role = left_payload
    right_role = right_payload
    for name in path:
        left_role = left_role[name]
        right_role = right_role[name]
    left_role["comparison_role"] = "0x1.0000000000000p+0"
    right_role["comparison_role"] = "0x1.0000000000001p+0"

    comparison = compare_fh1_finite_cluster_server_semantic_projections_v01(
        _load_payload(left_payload), _load_payload(right_payload)
    )
    assert comparison.comparison["status"] == "UNVERIFIED_TRANSPORT_ONLY"
    assert comparison.comparison["paired_finite_binary64_leaf_difference_count"] == 0
    assert comparison.differences[0]["binary64_ulp_distance"] is None
    assert comparison.differences[0]["status_change"] is True


def test_transport_diagnostic_handles_paired_finite_absolute_difference_overflow() -> None:
    baseline_payload = json.loads(_projection().canonical_json_bytes())
    left_payload = json.loads(json.dumps(baseline_payload))
    right_payload = json.loads(json.dumps(baseline_payload))
    path = [
        "result_semantics",
        "boundary_null",
        "pre_unknown_estimator_operating_characteristics",
    ]
    left_metric = left_payload
    right_metric = right_payload
    for name in path:
        left_metric = left_metric[name]
        right_metric = right_metric[name]
    left_metric["mean_estimate_binary64_hex"] = "-0x1.fffffffffffffp+1023"
    right_metric["mean_estimate_binary64_hex"] = "0x1.fffffffffffffp+1023"

    comparison = compare_fh1_finite_cluster_server_semantic_projections_v01(
        _load_payload(left_payload), _load_payload(right_payload)
    )
    difference = comparison.differences[0]
    assert comparison.comparison["status"] == "UNVERIFIED_TRANSPORT_ONLY"
    assert comparison.comparison["paired_finite_binary64_leaf_difference_count"] == 1
    assert difference["binary64_absolute_difference_hex"] is None
    assert difference["binary64_absolute_difference_overflow"] is True
    assert type(difference["binary64_ulp_distance"]) is int
    assert difference["binary64_ulp_distance"] > 0


def test_transport_diagnostic_does_not_count_null_to_finite_as_paired_finite() -> None:
    baseline_payload = json.loads(_projection().canonical_json_bytes())
    null_payload = json.loads(json.dumps(baseline_payload))
    metric = null_payload["result_semantics"]["boundary_null"][
        "pre_unknown_estimator_operating_characteristics"
    ]
    metric["mean_estimate_binary64_hex"] = None

    comparison = compare_fh1_finite_cluster_server_semantic_projections_v01(
        _load_payload(null_payload), _load_payload(baseline_payload)
    )
    difference = comparison.differences[0]
    assert comparison.comparison["paired_finite_binary64_leaf_difference_count"] == 0
    assert difference["binary64_absolute_difference_hex"] is None
    assert difference["binary64_absolute_difference_overflow"] is False
    assert difference["binary64_ulp_distance"] is None


def test_public_binary64_ulp_boundary_and_overflow_fail_closed() -> None:
    assert binary64_ulp_distance_v01("-0x0.0000000000001p-1022", "0x0.0000000000001p-1022") == 3
    with pytest.raises(FH1FiniteClusterServerBundleError, match="canonical finite"):
        binary64_ulp_distance_v01("0x1p+999999999999999999", "0x1p+0")


def test_ordinary_comparison_access_replays_bound_projections() -> None:
    projection = _projection()
    comparison = compare_fh1_finite_cluster_server_semantic_projections_v01(projection, projection)
    payload = json.loads(comparison.canonical_json_bytes())
    payload["left_semantic_projection_sha256"] = "f" * 64
    raw = _canonical(payload)
    object.__setattr__(comparison, "_canonical_bytes", raw)
    object.__setattr__(comparison, "_digest", hashlib.sha256(raw).hexdigest())
    with pytest.raises(FH1FiniteClusterServerBundleError, match="bound projections"):
        _ = comparison.comparison


def test_factory_construction_and_canonical_byte_tampering_fail_closed() -> None:
    with pytest.raises(TypeError, match="factory-issued"):
        FH1FiniteClusterServerSemanticProjectionV01()

    projection = _projection()
    object.__setattr__(projection, "_canonical_bytes", projection.canonical_json_bytes() + b" ")
    with pytest.raises(FH1FiniteClusterServerBundleError, match="digest differs"):
        validate_fh1_finite_cluster_server_semantic_projection_v01(projection)
