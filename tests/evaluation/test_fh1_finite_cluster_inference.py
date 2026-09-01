import hashlib
import itertools
import json
import math

import numpy as np
import pytest
from scipy import stats

import cascade_pinn.evaluation.fh1_finite_cluster_inference as inference_module
import cascade_pinn.evaluation.fh1_score_bridge_v02 as score_bridge_v02
from cascade_pinn.evaluation.fh1_finite_cluster_inference import (
    FH1FiniteClusterInferenceCandidatesV01,
    FH1FiniteClusterInferenceError,
    _candidate_method_payload,
    evaluate_fh1_parent_cluster_inference_candidates_v01,
    validate_fh1_parent_cluster_inference_candidates_v01,
)
from cascade_pinn.evaluation.fh1_score_bridge_v02 import (
    FH1ParentClusterBrierEvidenceV02,
    FH1ScoreBridgeV02Error,
    materialize_parent_cluster_brier_v02,
)
from tests.evaluation.test_fh1_score_bridge_v02 import (
    COMPUTE_ENVIRONMENT_RAW,
    _one_event_fixture,
)

ANALYSIS_PLAN_RAW = b'{"plan_id":"fh1-finite-cluster-candidate-plan-v0.1"}\n'
INFERENCE_SOURCE_RAW = b"test-pinned-inference-source\n"
INFERENCE_ENVIRONMENT_RAW = b'{"machine_id":"local-test-cpu","role":"software-test"}\n'


def _clone_brier_evidence(
    evidence: FH1ParentClusterBrierEvidenceV02,
) -> FH1ParentClusterBrierEvidenceV02:
    cloned = object.__new__(FH1ParentClusterBrierEvidenceV02)
    for slot in FH1ParentClusterBrierEvidenceV02.__slots__:
        object.__setattr__(cloned, slot, getattr(evidence, slot))
    return cloned


def _clone_inference_artifact(
    artifact: FH1FiniteClusterInferenceCandidatesV01,
) -> FH1FiniteClusterInferenceCandidatesV01:
    cloned = object.__new__(FH1FiniteClusterInferenceCandidatesV01)
    for slot in FH1FiniteClusterInferenceCandidatesV01.__slots__:
        object.__setattr__(cloned, slot, getattr(artifact, slot))
    return cloned


def _install_evidence_replay_counter(
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, int]:
    original = score_bridge_v02._validated_parent_cluster_brier_v02
    counts = {"full": 0, "shallow": 0}

    def counted(
        artifact: FH1ParentClusterBrierEvidenceV02,
        *,
        replay_dependencies: bool = True,
    ) -> dict[str, object]:
        counts["full" if replay_dependencies else "shallow"] += 1
        return original(artifact, replay_dependencies=replay_dependencies)

    monkeypatch.setattr(score_bridge_v02, "_validated_parent_cluster_brier_v02", counted)
    return counts


def _tampered_brier_identity(evidence: FH1ParentClusterBrierEvidenceV02) -> tuple[bytes, str]:
    payload = json.loads(evidence._canonical_bytes)
    row = payload["cluster_rows"][0]
    comparator = float.fromhex(row["comparator_brier_binary64_hex"])
    candidate = 0.5 if row["candidate_brier_binary64_hex"] != (0.5).hex() else 0.25
    row["candidate_brier_binary64_hex"] = candidate.hex()
    row["candidate_minus_comparator_brier_binary64_hex"] = (candidate - comparator).hex()
    raw = (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    return raw, hashlib.sha256(raw).hexdigest()


def _methods(
    values: list[float],
    *,
    boundary: float,
    alpha: float = 0.025,
    minimum_clusters: int = 2,
    candidate_failure_rate: float = 0.0,
    maximum_candidate_failure_rate: float = 0.5,
    exact_max: int = 12,
    draws: int = 9999,
    seed: int = 419,
) -> dict[str, object]:
    return _candidate_method_payload(
        np.asarray(values, dtype=np.float64),
        minimum_brier_reduction=boundary,
        alpha=alpha,
        minimum_parent_clusters=minimum_clusters,
        maximum_candidate_failure_rate=maximum_candidate_failure_rate,
        observed_candidate_failure_rate=candidate_failure_rate,
        exact_rademacher_max_clusters=exact_max,
        monte_carlo_draws=draws,
        monte_carlo_seed=seed,
    )


def _float(record: dict[str, object], field: str) -> float:
    value = record[field]
    assert isinstance(value, str)
    return float.fromhex(value)


def test_hand_computed_cr1_cr2_and_full_rademacher_wcr_gold_standard() -> None:
    values = [0.0, 0.125, 0.5, 0.75]
    methods = _methods(values, boundary=0.25)
    cr1 = methods["cr1_student_t"]
    cr2 = methods["cr2_working_independence"]
    wcr_c = methods["restricted_wild_cluster_bootstrap_classical"]
    wcr_s = methods["restricted_wild_cluster_bootstrap_score_transformed"]
    assert isinstance(cr1, dict) and isinstance(cr2, dict)
    assert isinstance(wcr_c, dict) and isinstance(wcr_s, dict)

    expected_se = math.sqrt(91.0 / 3072.0)
    expected_t = math.sqrt(27.0 / 91.0)
    expected_p = float(stats.t.sf(expected_t, df=3))
    assert _float(cr1, "internal_comparator_minus_candidate_estimate_binary64_hex") == (0.34375)
    assert _float(cr1, "standard_error_binary64_hex") == expected_se
    observed_t = cr1["observed_t_statistic"]
    assert isinstance(observed_t, dict)
    assert float.fromhex(observed_t["finite_binary64_hex"]) == expected_t
    assert _float(cr1, "one_sided_p_value_binary64_hex") == expected_p
    assert cr2 == {
        **cr1,
        "algebraically_identical_to_cr1": True,
        "identity_scope": ("ONE_EQUAL_ROW_PER_PARENT_CLUSTER_INTERCEPT_ONLY_WORKING_INDEPENDENCE"),
        "satterthwaite_degrees_of_freedom": 3,
    }
    assert wcr_c["bootstrap_realized_draw_count"] == 16
    assert wcr_c["bootstrap_exceedance_count"] == 6
    assert _float(wcr_c, "one_sided_p_value_binary64_hex") == 0.375
    assert wcr_s == {
        **wcr_c,
        "algebraically_identical_to_wcr_c": True,
        "identity_scope": ("SOLE_INTERCEPT_FIXED_UNDER_NULL_NO_RESTRICTED_NUISANCE_PARAMETERS"),
        "transformed_restricted_scores_equal_classical_restricted_scores": True,
    }
    assert _float(cr1, "manuscript_candidate_minus_comparator_estimate_binary64_hex") == -0.34375


@pytest.mark.parametrize("boundary", [0.05, 0.1, 0.125])
def test_score_reconstruction_at_boundary_is_numerically_normalized_without_rejection(
    boundary: float,
) -> None:
    comparator = np.full(6, 0.5 + boundary / 2.0, dtype=np.float64)
    candidate = np.full(6, 0.5 - boundary / 2.0, dtype=np.float64)
    reconstructed = comparator - candidate
    methods = _methods(reconstructed.tolist(), boundary=boundary, alpha=0.1)

    cr1 = methods["cr1_student_t"]
    wcr = methods["restricted_wild_cluster_bootstrap_classical"]
    sign = methods["sign_test_sensitivity"]
    assert isinstance(cr1, dict) and isinstance(wcr, dict) and isinstance(sign, dict)
    assert cr1["diagnostic_boundary_pass"] is False
    assert cr1["status"] == "NOT_EVALUABLE_ZERO_EMPIRICAL_STANDARD_ERROR"
    assert wcr["diagnostic_boundary_pass"] is False
    assert wcr["all_restricted_scores_zero"] is True
    assert wcr["status"] == "NOT_EVALUABLE_ALL_RESTRICTED_SCORES_ZERO"
    assert sign["diagnostic_boundary_pass"] is False
    assert sign["non_tied_count"] == 0
    assert wcr["restricted_score_numerical_boundary_ambiguous_count"] == 6
    assert _float(cr1, "boundary_normalized_internal_estimate_binary64_hex") == boundary
    assert _float(cr1, "boundary_normalized_mean_excess_binary64_hex") == 0.0
    expected_adjusted = int(np.count_nonzero(reconstructed - boundary))
    assert wcr["restricted_score_numerically_zeroed_count"] == expected_adjusted
    assert cr1["boundary_numerical_normalization_applied"] is bool(expected_adjusted)


@pytest.mark.parametrize(
    ("positive_count", "negative_count"),
    [(6, 7), (6, 5)],
)
def test_numerical_boundary_policy_never_snaps_a_subset_into_rejection(
    positive_count: int,
    negative_count: int,
) -> None:
    boundary = 0.05
    unit = math.ulp(boundary)
    values = [boundary + 2049 * unit] * positive_count + [boundary - 2048 * unit] * negative_count
    methods = _methods(values, boundary=boundary, alpha=0.025, exact_max=20)
    cr1 = methods["cr1_student_t"]
    wcr = methods["restricted_wild_cluster_bootstrap_classical"]
    sign = methods["sign_test_sensitivity"]
    assert isinstance(cr1, dict) and isinstance(wcr, dict) and isinstance(sign, dict)
    assert cr1["all_restricted_scores_within_numerical_boundary_band"] is False
    assert cr1["restricted_score_numerically_zeroed_count"] == 0
    assert cr1["diagnostic_boundary_pass"] is False
    assert wcr["diagnostic_boundary_pass"] is False
    assert sign["diagnostic_boundary_pass"] is False
    raw = math.fsum(value - boundary for value in values) / len(values)
    assert _float(cr1, "boundary_normalized_mean_excess_binary64_hex") == raw


def test_cr1_pass_cannot_disagree_with_the_serialized_lower_bound_at_one_ulp() -> None:
    boundary = 0.05
    tiny_positive = float(boundary + 1.5e-14) - boundary
    values = [boundary + tiny_positive] * 5 + [float.fromhex("0x1.9999999998d95p-5")]
    cr1 = _methods(values, boundary=boundary, alpha=0.1)["cr1_student_t"]
    assert isinstance(cr1, dict)
    assert _float(cr1, "one_sided_p_value_binary64_hex") < 0.1
    assert _float(cr1, "internal_lower_one_sided_confidence_bound_excess_binary64_hex") > 0.0
    assert _float(cr1, "internal_lower_one_sided_confidence_bound_binary64_hex") == boundary
    assert cr1["diagnostic_boundary_pass"] is False


def test_exact_enumeration_matches_independent_inclusive_upper_tail_calculation() -> None:
    values = np.asarray([0.0, 0.125, 0.5, 0.75], dtype=np.float64)
    boundary = 0.25
    z = values - boundary
    observed_mean = float(np.mean(z))
    observed_se = float(np.std(z, ddof=1) / math.sqrt(z.size))
    observed_t = observed_mean / observed_se
    bootstrap_t: list[float] = []
    for pattern in itertools.product((-1.0, 1.0), repeat=z.size):
        transformed = z * np.asarray(pattern)
        mean = float(np.mean(transformed))
        se = float(np.std(transformed, ddof=1) / math.sqrt(z.size))
        if se == 0.0:
            bootstrap_t.append(math.copysign(math.inf, mean) if mean != 0.0 else 0.0)
        else:
            bootstrap_t.append(mean / se)
    expected = sum(value >= observed_t for value in bootstrap_t) / len(bootstrap_t)
    methods = _methods(values.tolist(), boundary=boundary)
    wcr = methods["restricted_wild_cluster_bootstrap_classical"]
    assert isinstance(wcr, dict)
    assert _float(wcr, "one_sided_p_value_binary64_hex") == expected


def test_zero_scores_ties_and_infinite_bootstrap_statistics_keep_probability_mass() -> None:
    ties = _methods([0.0, 0.0, 0.5, 0.5], boundary=0.0)
    ties_wcr = ties["restricted_wild_cluster_bootstrap_classical"]
    assert isinstance(ties_wcr, dict)
    assert ties_wcr["bootstrap_exceedance_count"] == 4
    assert _float(ties_wcr, "one_sided_p_value_binary64_hex") == 0.25

    infinite = _methods([-0.5, 0.5, -0.5, 0.5], boundary=0.0)
    infinite_wcr = infinite["restricted_wild_cluster_bootstrap_classical"]
    assert isinstance(infinite_wcr, dict)
    assert infinite_wcr["bootstrap_exceedance_count"] == 11
    assert _float(infinite_wcr, "one_sided_p_value_binary64_hex") == 11 / 16


def test_reference_grid_floor_ties_and_zero_variance_have_no_false_authority() -> None:
    five = _methods([value / 8 for value in range(1, 6)], boundary=0.0)
    five_wcr = five["restricted_wild_cluster_bootstrap_classical"]
    assert isinstance(five_wcr, dict)
    assert _float(five_wcr, "one_sided_p_value_binary64_hex") == 1 / 32
    assert _float(five_wcr, "reference_grid_floor_binary64_hex") == 1 / 32
    assert five_wcr["reference_grid_floor_below_alpha"] is False
    assert five_wcr["data_conditional_minimum_attainable_p_value_computed"] is False

    six = _methods([value / 8 for value in range(1, 7)], boundary=0.0)
    six_wcr = six["restricted_wild_cluster_bootstrap_classical"]
    assert isinstance(six_wcr, dict)
    assert _float(six_wcr, "one_sided_p_value_binary64_hex") == 1 / 64
    assert _float(six_wcr, "reference_grid_floor_binary64_hex") == 1 / 64
    assert six_wcr["reference_grid_floor_below_alpha"] is True
    assert six_wcr["reference_grid_floor_kind"] == (
        "THEORETICAL_RADEMACHER_SUPPORT_FLOOR_IGNORING_TIES"
    )

    tie_heavy = _methods([0.0, 0.0, 0.0, 0.0, 0.0, 1.0], boundary=0.0)
    tie_heavy_wcr = tie_heavy["restricted_wild_cluster_bootstrap_classical"]
    assert isinstance(tie_heavy_wcr, dict)
    assert _float(tie_heavy_wcr, "one_sided_p_value_binary64_hex") == 0.5
    assert _float(tie_heavy_wcr, "reference_grid_floor_binary64_hex") == 1 / 64
    assert tie_heavy_wcr["data_conditional_minimum_attainable_p_value_computed"] is False

    constant = _methods([0.25] * 6, boundary=0.0)
    constant_cr1 = constant["cr1_student_t"]
    constant_wcr = constant["restricted_wild_cluster_bootstrap_classical"]
    assert isinstance(constant_cr1, dict) and isinstance(constant_wcr, dict)
    assert constant_cr1["status"] == "NOT_EVALUABLE_ZERO_EMPIRICAL_STANDARD_ERROR"
    assert constant_cr1["diagnostic_boundary_pass"] is False
    assert _float(constant_wcr, "one_sided_p_value_binary64_hex") == 1 / 64

    zero_information = _methods([0.0] * 6, boundary=0.0)
    zero_wcr = zero_information["restricted_wild_cluster_bootstrap_classical"]
    assert isinstance(zero_wcr, dict)
    assert zero_wcr["status"] == "NOT_EVALUABLE_ALL_RESTRICTED_SCORES_ZERO"
    assert zero_wcr["one_sided_p_value_binary64_hex"] is None
    assert zero_wcr["diagnostic_boundary_pass"] is False


def test_exact_wcr_observed_statistic_uses_identical_numerical_kernel() -> None:
    values = [
        0.17323240852128974,
        0.5476457587099829,
        0.37263489116987336,
        0.5796681147235003,
        0.29783790444848696,
        0.5394691880450571,
        0.6724296031221344,
        0.14481769098971178,
        0.20034437248157275,
        0.3999189670042518,
        0.8277232905682618,
        0.4926917974347912,
        0.13194398365938104,
    ]
    wcr = _methods(values, boundary=0.0, exact_max=20)[
        "restricted_wild_cluster_bootstrap_classical"
    ]
    assert isinstance(wcr, dict)
    assert wcr["bootstrap_realized_draw_count"] == 8192
    assert wcr["bootstrap_exceedance_count"] == 1
    assert _float(wcr, "one_sided_p_value_binary64_hex") >= 1 / 8192


def test_failure_gate_and_strict_boundary_do_not_change_method_p_values() -> None:
    reliable = _methods(
        [0.2, 0.25, 0.3, 0.35, 0.4, 0.45],
        boundary=0.0,
        alpha=0.1,
        candidate_failure_rate=0.1,
        maximum_candidate_failure_rate=0.2,
    )
    unreliable = _methods(
        [0.2, 0.25, 0.3, 0.35, 0.4, 0.45],
        boundary=0.0,
        alpha=0.1,
        candidate_failure_rate=0.3,
        maximum_candidate_failure_rate=0.2,
    )
    for name in ("cr1_student_t", "restricted_wild_cluster_bootstrap_classical"):
        reliable_method = reliable[name]
        unreliable_method = unreliable[name]
        assert isinstance(reliable_method, dict) and isinstance(unreliable_method, dict)
        assert (
            reliable_method["one_sided_p_value_binary64_hex"]
            == (unreliable_method["one_sided_p_value_binary64_hex"])
        )
        assert unreliable_method["diagnostic_boundary_pass"] is False


def test_failure_rate_equal_to_registered_limit_remains_eligible() -> None:
    at_limit = _methods(
        [0.2, 0.25, 0.3, 0.35, 0.4, 0.45],
        boundary=0.0,
        alpha=0.1,
        candidate_failure_rate=0.2,
        maximum_candidate_failure_rate=0.2,
    )
    assert at_limit["cr1_student_t"]["diagnostic_boundary_pass"] is True
    assert (
        at_limit["restricted_wild_cluster_bootstrap_classical"]["diagnostic_boundary_pass"] is True
    )


def test_corrected_monte_carlo_p_value_is_strict_at_alpha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import cascade_pinn.evaluation.fh1_finite_cluster_inference as module

    monkeypatch.setattr(
        module,
        "_rademacher_exceedance_count",
        lambda *_args, **_kwargs: (249, 9999),
    )
    at_alpha = _methods(
        [0.1 + index / 1000 for index in range(13)],
        boundary=0.0,
        exact_max=12,
    )["restricted_wild_cluster_bootstrap_classical"]
    assert isinstance(at_alpha, dict)
    assert _float(at_alpha, "one_sided_p_value_binary64_hex") == 0.025
    assert at_alpha["diagnostic_boundary_pass"] is False

    monkeypatch.setattr(
        module,
        "_rademacher_exceedance_count",
        lambda *_args, **_kwargs: (248, 9999),
    )
    below_alpha = _methods(
        [0.1 + index / 1000 for index in range(13)],
        boundary=0.0,
        exact_max=12,
    )["restricted_wild_cluster_bootstrap_classical"]
    assert isinstance(below_alpha, dict)
    assert _float(below_alpha, "one_sided_p_value_binary64_hex") == 0.0249
    assert below_alpha["diagnostic_boundary_pass"] is True


@pytest.mark.parametrize(
    ("exceedances", "expected_p"),
    [(0, 0.0001), (9999, 1.0)],
)
def test_monte_carlo_standard_error_remains_positive_at_boundary_counts(
    monkeypatch: pytest.MonkeyPatch,
    exceedances: int,
    expected_p: float,
) -> None:
    import cascade_pinn.evaluation.fh1_finite_cluster_inference as module

    monkeypatch.setattr(
        module,
        "_rademacher_exceedance_count",
        lambda *_args, **_kwargs: (exceedances, 9999),
    )
    wcr = _methods(
        [0.1 + index / 1000 for index in range(13)],
        boundary=0.0,
        exact_max=12,
    )["restricted_wild_cluster_bootstrap_classical"]
    assert isinstance(wcr, dict)
    assert _float(wcr, "one_sided_p_value_binary64_hex") == expected_p
    assert _float(wcr, "monte_carlo_standard_error_binary64_hex") > 0.0
    assert wcr["monte_carlo_standard_error_estimator"] == (
        "ADD_ONE_SMOOTHED_BINOMIAL_STANDARD_ERROR"
    )
    lower = _float(
        wcr,
        "monte_carlo_exceedance_probability_interval_lower_binary64_hex",
    )
    upper = _float(
        wcr,
        "monte_carlo_exceedance_probability_interval_upper_binary64_hex",
    )
    assert lower <= exceedances / 9999 <= upper
    assert upper - lower > 0.0
    assert (
        _float(
            wcr,
            "monte_carlo_exceedance_probability_interval_confidence_level_binary64_hex",
        )
        == 0.95
    )
    assert wcr["monte_carlo_exceedance_probability_interval_method"] == (
        "EQUAL_TAIL_CLOPPER_PEARSON_EXCEEDANCE_PROBABILITY_INTERVAL"
    )


def test_monte_carlo_weight_stream_is_invariant_to_chunk_schedule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import cascade_pinn.evaluation.fh1_finite_cluster_inference as module

    scores = np.asarray([0.02 + index / 100.0 for index in range(13)], dtype=np.float64)
    observed_t = float(module._bootstrap_t_statistics(scores[None, :])[0])

    one_block_generator = np.random.PCG64(419)
    one_block = module._raw_rademacher_weight_block(
        one_block_generator,
        rows=100,
        n_clusters=13,
    )
    split_block_generator = np.random.PCG64(419)
    split_blocks = np.vstack(
        (
            module._raw_rademacher_weight_block(
                split_block_generator,
                rows=37,
                n_clusters=13,
            ),
            module._raw_rademacher_weight_block(
                split_block_generator,
                rows=63,
                n_clusters=13,
            ),
        )
    )
    np.testing.assert_array_equal(one_block, split_blocks)

    monkeypatch.setattr(module, "_MAX_BOOTSTRAP_CHUNK_ROWS", 7)
    seven_rows = module._rademacher_exceedance_count(
        scores,
        observed_t=observed_t,
        exact=False,
        draws=257,
        seed=419,
    )
    monkeypatch.setattr(module, "_MAX_BOOTSTRAP_CHUNK_ROWS", 31)
    thirty_one_rows = module._rademacher_exceedance_count(
        scores,
        observed_t=observed_t,
        exact=False,
        draws=257,
        seed=419,
    )
    assert seven_rows == thirty_one_rows


def test_monte_carlo_workload_cap_fails_closed_before_large_allocation() -> None:
    with pytest.raises(FH1FiniteClusterInferenceError, match="transformed-element cap"):
        _methods(
            [0.1] * 10_002,
            boundary=0.0,
            exact_max=12,
            draws=9999,
        )


@pytest.fixture(scope="module")
def one_cluster_evidence():
    fixture = _one_event_fixture()
    evidence = materialize_parent_cluster_brier_v02(
        fixture.manifest,
        landmark_validation=fixture.landmark_validation,
        score_design=fixture.score_design,
        repeat_roster=fixture.repeat_roster,
        endpoint_inputs=(fixture.endpoint,),
        prediction_inputs=fixture.predictions,
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    return evidence


def _evaluate_one_cluster(
    evidence: FH1ParentClusterBrierEvidenceV02,
) -> FH1FiniteClusterInferenceCandidatesV01:
    return evaluate_fh1_parent_cluster_inference_candidates_v01(
        evidence,
        minimum_brier_reduction=0.05,
        alpha=0.025,
        minimum_parent_clusters=2,
        maximum_candidate_failure_rate=0.9,
        exact_rademacher_max_clusters=12,
        monte_carlo_draws=9999,
        monte_carlo_seed=419,
        analysis_plan_record_raw=ANALYSIS_PLAN_RAW,
        inference_source_record_raw=INFERENCE_SOURCE_RAW,
        inference_compute_environment_record_raw=INFERENCE_ENVIRONMENT_RAW,
    )


@pytest.fixture(scope="module")
def one_cluster_artifact(one_cluster_evidence):
    return _evaluate_one_cluster(one_cluster_evidence)


def test_evidence_snapshot_preserves_frozen_identity_and_inference_product(
    one_cluster_evidence: FH1ParentClusterBrierEvidenceV02,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frozen_runtime = {
        "architecture": {"bits": "64bit", "linkage": "TEST"},
        "machine": "test-machine",
        "numpy_version": "test-numpy",
        "platform": "test-platform",
        "python_version": "test-python",
        "runtime_environment_semantics_externally_verified": False,
        "scipy_version": "test-scipy",
    }
    monkeypatch.setattr(inference_module, "_runtime_environment", lambda: frozen_runtime)

    raw, digest = one_cluster_evidence.validated_canonical_snapshot()
    assert type(raw) is bytes
    assert type(digest) is str
    assert hashlib.sha256(raw).hexdigest() == digest
    assert digest == "d2973613370d746c320f3f5740be4506341d899ab4b634f9d4c0372bf61795ae"

    artifact = _evaluate_one_cluster(one_cluster_evidence)
    assert artifact.artifact_sha256 == (
        "3285a4ca456f60238180b6a284bd1f260dd53278cc1d18414252cb8669392f33"
    )


def test_inference_uses_one_full_evidence_replay_per_public_call(
    one_cluster_evidence: FH1ParentClusterBrierEvidenceV02,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = score_bridge_v02._validated_parent_cluster_brier_v02
    counts = {"full": 0, "shallow": 0}

    def counted(
        artifact: FH1ParentClusterBrierEvidenceV02,
        *,
        replay_dependencies: bool = True,
    ) -> dict[str, object]:
        counts["full" if replay_dependencies else "shallow"] += 1
        return original(artifact, replay_dependencies=replay_dependencies)

    monkeypatch.setattr(score_bridge_v02, "_validated_parent_cluster_brier_v02", counted)
    artifact = _evaluate_one_cluster(one_cluster_evidence)
    assert counts["full"] == 1
    assert counts["shallow"] == 1

    counts.update(full=0, shallow=0)
    _ = artifact.artifact_sha256
    _ = artifact.method_results
    _ = artifact.authority_flags
    _ = artifact.confirmatory_inference_authorized
    artifact.canonical_json_bytes()
    assert counts == {"full": 0, "shallow": 0}

    counts.update(full=0, shallow=0)
    _evaluate_one_cluster(one_cluster_evidence)
    _evaluate_one_cluster(one_cluster_evidence)
    assert counts["full"] == 2
    assert counts["shallow"] == 2

    counts.update(full=0, shallow=0)
    one_cluster_evidence.canonical_json_bytes()
    _ = one_cluster_evidence.evidence_sha256
    assert counts["full"] == 2
    assert counts["shallow"] == 2

    counts.update(full=0, shallow=0)
    assert validate_fh1_parent_cluster_inference_candidates_v01(
        artifact,
        evidence=one_cluster_evidence,
        minimum_brier_reduction=0.05,
        alpha=0.025,
        minimum_parent_clusters=2,
        maximum_candidate_failure_rate=0.9,
        exact_rademacher_max_clusters=12,
        monte_carlo_draws=9999,
        monte_carlo_seed=419,
        analysis_plan_record_raw=ANALYSIS_PLAN_RAW,
        inference_source_record_raw=INFERENCE_SOURCE_RAW,
        inference_compute_environment_record_raw=INFERENCE_ENVIRONMENT_RAW,
    )
    assert counts["full"] == 1
    assert counts["shallow"] == 1


def test_snapshot_rejects_rehashed_dependency_inconsistent_brier_payload(
    one_cluster_evidence: FH1ParentClusterBrierEvidenceV02,
) -> None:
    cloned = _clone_brier_evidence(one_cluster_evidence)
    raw, digest = _tampered_brier_identity(cloned)
    object.__setattr__(cloned, "_canonical_bytes", raw)
    object.__setattr__(cloned, "_brier_sha256", digest)

    with pytest.raises(FH1ScoreBridgeV02Error, match="dependency replay"):
        cloned.validated_canonical_snapshot()


def test_snapshot_rejects_post_validation_self_consistent_slot_swap(
    one_cluster_evidence: FH1ParentClusterBrierEvidenceV02,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cloned = _clone_brier_evidence(one_cluster_evidence)
    swapped_raw, swapped_digest = _tampered_brier_identity(cloned)
    original = score_bridge_v02._validated_parent_cluster_brier_v02

    def swap_after_validation(
        artifact: FH1ParentClusterBrierEvidenceV02,
        *,
        replay_dependencies: bool = True,
    ) -> dict[str, object]:
        payload = original(artifact, replay_dependencies=replay_dependencies)
        if artifact is cloned and replay_dependencies:
            object.__setattr__(artifact, "_canonical_bytes", swapped_raw)
            object.__setattr__(artifact, "_brier_sha256", swapped_digest)
        return payload

    monkeypatch.setattr(
        score_bridge_v02,
        "_validated_parent_cluster_brier_v02",
        swap_after_validation,
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="drifted after dependency replay"):
        cloned.validated_canonical_snapshot()


def test_snapshot_rejects_post_validation_direct_attachment_replacement(
    one_cluster_evidence: FH1ParentClusterBrierEvidenceV02,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cloned = _clone_brier_evidence(one_cluster_evidence)
    original = score_bridge_v02._validated_parent_cluster_brier_v02
    replacement_endpoint_inputs = tuple(list(cloned._endpoint_inputs))
    assert replacement_endpoint_inputs == cloned._endpoint_inputs
    assert replacement_endpoint_inputs is not cloned._endpoint_inputs

    def replace_attachment_after_validation(
        artifact: FH1ParentClusterBrierEvidenceV02,
        *,
        replay_dependencies: bool = True,
    ) -> dict[str, object]:
        payload = original(artifact, replay_dependencies=replay_dependencies)
        if artifact is cloned and replay_dependencies:
            object.__setattr__(artifact, "_endpoint_inputs", replacement_endpoint_inputs)
        return payload

    monkeypatch.setattr(
        score_bridge_v02,
        "_validated_parent_cluster_brier_v02",
        replace_attachment_after_validation,
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="direct attachment drifted"):
        cloned.validated_canonical_snapshot()


def test_snapshot_has_no_cross_call_cache_and_recovers_after_attachment_restore(
    one_cluster_evidence: FH1ParentClusterBrierEvidenceV02,
) -> None:
    cloned = _clone_brier_evidence(one_cluster_evidence)
    expected = cloned.validated_canonical_snapshot()
    original_compute_raw = cloned._compute_environment_record_raw
    object.__setattr__(cloned, "_compute_environment_record_raw", b"tampered-environment\n")
    with pytest.raises(FH1ScoreBridgeV02Error, match="attachment drifted"):
        cloned.validated_canonical_snapshot()
    object.__setattr__(cloned, "_compute_environment_record_raw", original_compute_raw)
    assert cloned.validated_canonical_snapshot() == expected


def test_snapshot_rejects_counterfeit_and_exact_type_subclass(
    one_cluster_evidence: FH1ParentClusterBrierEvidenceV02,
) -> None:
    counterfeit = _clone_brier_evidence(one_cluster_evidence)
    object.__setattr__(counterfeit, "_provenance", object())
    with pytest.raises(FH1ScoreBridgeV02Error, match="factory-issued"):
        counterfeit.validated_canonical_snapshot()

    class EvidenceSubclass(FH1ParentClusterBrierEvidenceV02):
        __slots__ = ()

    subclass = object.__new__(EvidenceSubclass)
    for slot in FH1ParentClusterBrierEvidenceV02.__slots__:
        object.__setattr__(subclass, slot, getattr(one_cluster_evidence, slot))
    with pytest.raises(TypeError, match="exact type"):
        subclass.validated_canonical_snapshot()


def test_typed_evidence_adapter_keeps_parent_cluster_as_the_only_sample_size(
    one_cluster_artifact: FH1FiniteClusterInferenceCandidatesV01,
) -> None:
    payload = json.loads(one_cluster_artifact.canonical_json_bytes())
    accounting = payload["unit_accounting"]
    assert accounting["observational_parent_event_cluster_count"] == 1
    assert accounting["inference_cluster_count"] == 1
    assert accounting["minimum_required_parent_event_cluster_count"] == 2
    assert accounting["degrees_of_freedom_reference"] == 0
    assert accounting["algorithmic_repeat_count"] == 3
    assert accounting["repeats_are_scientific_sample_size"] is False
    row = payload["analysis_rows"][0]
    improvement = float.fromhex(row["improvement_comparator_minus_candidate_binary64_hex"])
    manuscript = float.fromhex(row["manuscript_candidate_minus_comparator_brier_binary64_hex"])
    assert improvement == pytest.approx(0.2)
    assert manuscript == -improvement
    assert payload["method_results"]["cr1_student_t"]["status"] == (
        "NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT_UNMET"
    )
    sign = payload["method_results"]["sign_test_sensitivity"]
    assert sign["evaluable"] is False
    assert sign["diagnostic_boundary_pass"] is False
    assert sign["status"] == "NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT_UNMET"
    assert payload["method_identity_audit"] == {
        "cr2_equals_cr1": True,
        "four_labels_are_four_independent_robustness_results": False,
        "restricted_model_nuisance_parameter_count": 0,
        "wcr_s_equals_wcr_c": True,
    }
    assert set(payload["authority"].values()) == {False}
    assert payload["data_access"]["design_blind_method_selection_allowed"] is False
    estimand = payload["estimand_and_hypothesis"]
    assert estimand["observed_estimator"] == (
        "EQUAL_WEIGHT_MEAN_ACROSS_OBSERVED_PARENT_EVENT_CLUSTERS"
    )
    assert estimand["inference_target_population_resolved"] is False
    assert estimand["hypothesis_scope"] == "CANDIDATE_WORKING_HYPOTHESIS_NOT_AUTHORIZED"
    computation = payload["computation"]
    assert computation["bootstrap_weight_stream_mapping"] == (
        "PCG64_RAW_UINT64_LSB_GLOBAL_ROW_MAJOR_V1"
    )
    assert computation["bootstrap_chunk_row_count"] >= 1
    assert computation["bootstrap_working_memory_cap_bytes"] == 64 * 1024 * 1024
    assert computation["maximum_bootstrap_transformed_elements"] == 100_000_000
    assert computation["restricted_score_zero_epsilon_multiplier"] == 64
    assert computation["restricted_score_numerical_zero_policy"] == (
        "WHOLE_VECTOR_ZERO_ONLY_IF_ALL_ABS_E_MINUS_M_LE_64_TIMES_BINARY64_EPS_TIMES_SCALE_OTHERWISE_RAW"
    )


def test_explicit_validator_replays_all_inputs_and_rejects_wrong_plan(
    one_cluster_artifact: FH1FiniteClusterInferenceCandidatesV01,
    one_cluster_evidence,
) -> None:
    assert validate_fh1_parent_cluster_inference_candidates_v01(
        one_cluster_artifact,
        evidence=one_cluster_evidence,
        minimum_brier_reduction=0.05,
        alpha=0.025,
        minimum_parent_clusters=2,
        maximum_candidate_failure_rate=0.9,
        exact_rademacher_max_clusters=12,
        monte_carlo_draws=9999,
        monte_carlo_seed=419,
        analysis_plan_record_raw=ANALYSIS_PLAN_RAW,
        inference_source_record_raw=INFERENCE_SOURCE_RAW,
        inference_compute_environment_record_raw=INFERENCE_ENVIRONMENT_RAW,
    )
    with pytest.raises(FH1FiniteClusterInferenceError, match="deterministic replay"):
        validate_fh1_parent_cluster_inference_candidates_v01(
            one_cluster_artifact,
            evidence=one_cluster_evidence,
            minimum_brier_reduction=0.05,
            alpha=0.025,
            minimum_parent_clusters=3,
            maximum_candidate_failure_rate=0.9,
            exact_rademacher_max_clusters=12,
            monte_carlo_draws=9999,
            monte_carlo_seed=419,
            analysis_plan_record_raw=ANALYSIS_PLAN_RAW,
            inference_source_record_raw=INFERENCE_SOURCE_RAW,
            inference_compute_environment_record_raw=INFERENCE_ENVIRONMENT_RAW,
        )
    with pytest.raises(FH1FiniteClusterInferenceError, match="deterministic replay"):
        validate_fh1_parent_cluster_inference_candidates_v01(
            one_cluster_artifact,
            evidence=one_cluster_evidence,
            minimum_brier_reduction=0.05,
            alpha=0.025,
            minimum_parent_clusters=2,
            maximum_candidate_failure_rate=0.9,
            exact_rademacher_max_clusters=12,
            monte_carlo_draws=9999,
            monte_carlo_seed=419,
            analysis_plan_record_raw=b'{"plan_id":"different-plan"}\n',
            inference_source_record_raw=INFERENCE_SOURCE_RAW,
            inference_compute_environment_record_raw=INFERENCE_ENVIRONMENT_RAW,
        )


@pytest.mark.parametrize(
    "attachment_name",
    (
        "_evidence",
        "_parameters",
        "_analysis_plan_record_raw",
        "_inference_source_record_raw",
        "_inference_compute_environment_record_raw",
    ),
)
def test_explicit_validator_rejects_equal_factory_attachment_replacement(
    one_cluster_artifact: FH1FiniteClusterInferenceCandidatesV01,
    one_cluster_evidence: FH1ParentClusterBrierEvidenceV02,
    attachment_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    counts = _install_evidence_replay_counter(monkeypatch)
    cloned = _clone_inference_artifact(one_cluster_artifact)
    original_canonical_bytes = cloned._canonical_bytes
    original = getattr(cloned, attachment_name)
    if attachment_name == "_evidence":
        replacement = _clone_brier_evidence(one_cluster_evidence)
        assert replacement._canonical_bytes == original._canonical_bytes
    elif attachment_name == "_parameters":
        replacement = tuple(list(original))
        assert replacement == original
    else:
        replacement = bytes(bytearray(original))
        assert replacement == original
    assert replacement is not original
    object.__setattr__(cloned, attachment_name, replacement)
    assert cloned._canonical_bytes == original_canonical_bytes

    with pytest.raises(
        FH1FiniteClusterInferenceError,
        match="factory-bound attachment identity drifted",
    ):
        validate_fh1_parent_cluster_inference_candidates_v01(
            cloned,
            evidence=one_cluster_evidence,
            minimum_brier_reduction=0.05,
            alpha=0.025,
            minimum_parent_clusters=2,
            maximum_candidate_failure_rate=0.9,
            exact_rademacher_max_clusters=12,
            monte_carlo_draws=9999,
            monte_carlo_seed=419,
            analysis_plan_record_raw=ANALYSIS_PLAN_RAW,
            inference_source_record_raw=INFERENCE_SOURCE_RAW,
            inference_compute_environment_record_raw=INFERENCE_ENVIRONMENT_RAW,
        )
    assert counts == {"full": 0, "shallow": 0}


def test_explicit_validator_requires_exact_factory_bound_evidence_identity(
    one_cluster_artifact: FH1FiniteClusterInferenceCandidatesV01,
    one_cluster_evidence: FH1ParentClusterBrierEvidenceV02,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    counts = _install_evidence_replay_counter(monkeypatch)
    canonical_equal_evidence = _clone_brier_evidence(one_cluster_evidence)
    assert canonical_equal_evidence._canonical_bytes == one_cluster_evidence._canonical_bytes
    with pytest.raises(FH1FiniteClusterInferenceError, match="caller evidence differs"):
        validate_fh1_parent_cluster_inference_candidates_v01(
            one_cluster_artifact,
            evidence=canonical_equal_evidence,
            minimum_brier_reduction=0.05,
            alpha=0.025,
            minimum_parent_clusters=2,
            maximum_candidate_failure_rate=0.9,
            exact_rademacher_max_clusters=12,
            monte_carlo_draws=9999,
            monte_carlo_seed=419,
            analysis_plan_record_raw=ANALYSIS_PLAN_RAW,
            inference_source_record_raw=INFERENCE_SOURCE_RAW,
            inference_compute_environment_record_raw=INFERENCE_ENVIRONMENT_RAW,
        )
    assert counts == {"full": 0, "shallow": 0}


@pytest.mark.parametrize(
    ("field", "wrong_value"),
    (
        ("minimum_parent_clusters", 3),
        ("analysis_plan_record_raw", b'{"plan_id":"different-plan"}\n'),
        ("inference_source_record_raw", b"different-inference-source\n"),
        (
            "inference_compute_environment_record_raw",
            b'{"machine_id":"other-test-cpu","role":"software-test"}\n',
        ),
    ),
)
def test_wrong_caller_boundary_is_rejected_before_full_evidence_replay(
    one_cluster_artifact: FH1FiniteClusterInferenceCandidatesV01,
    one_cluster_evidence: FH1ParentClusterBrierEvidenceV02,
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    wrong_value: object,
) -> None:
    counts = _install_evidence_replay_counter(monkeypatch)
    arguments: dict[str, object] = {
        "evidence": one_cluster_evidence,
        "minimum_brier_reduction": 0.05,
        "alpha": 0.025,
        "minimum_parent_clusters": 2,
        "maximum_candidate_failure_rate": 0.9,
        "exact_rademacher_max_clusters": 12,
        "monte_carlo_draws": 9999,
        "monte_carlo_seed": 419,
        "analysis_plan_record_raw": ANALYSIS_PLAN_RAW,
        "inference_source_record_raw": INFERENCE_SOURCE_RAW,
        "inference_compute_environment_record_raw": INFERENCE_ENVIRONMENT_RAW,
    }
    arguments[field] = wrong_value
    with pytest.raises(FH1FiniteClusterInferenceError, match="deterministic replay"):
        validate_fh1_parent_cluster_inference_candidates_v01(
            one_cluster_artifact,
            **arguments,  # type: ignore[arg-type]
        )
    assert counts == {"full": 0, "shallow": 0}


@pytest.mark.parametrize(
    ("source_raw", "environment_raw"),
    [
        (b"different-inference-source\n", INFERENCE_ENVIRONMENT_RAW),
        (
            INFERENCE_SOURCE_RAW,
            b'{"machine_id":"other-test-cpu","role":"software-test"}\n',
        ),
    ],
)
def test_explicit_validator_binds_source_and_environment_records(
    one_cluster_artifact: FH1FiniteClusterInferenceCandidatesV01,
    one_cluster_evidence,
    source_raw: bytes,
    environment_raw: bytes,
) -> None:
    with pytest.raises(FH1FiniteClusterInferenceError, match="deterministic replay"):
        validate_fh1_parent_cluster_inference_candidates_v01(
            one_cluster_artifact,
            evidence=one_cluster_evidence,
            minimum_brier_reduction=0.05,
            alpha=0.025,
            minimum_parent_clusters=2,
            maximum_candidate_failure_rate=0.9,
            exact_rademacher_max_clusters=12,
            monte_carlo_draws=9999,
            monte_carlo_seed=419,
            analysis_plan_record_raw=ANALYSIS_PLAN_RAW,
            inference_source_record_raw=source_raw,
            inference_compute_environment_record_raw=environment_raw,
        )


def test_factory_immutability_and_explicit_replay_rejects_rehashed_method_tamper(
    one_cluster_artifact: FH1FiniteClusterInferenceCandidatesV01,
    one_cluster_evidence,
) -> None:
    with pytest.raises(TypeError, match="factory-issued"):
        FH1FiniteClusterInferenceCandidatesV01()
    with pytest.raises(AttributeError, match="immutable"):
        one_cluster_artifact.anything = 1  # type: ignore[attr-defined]

    cloned = object.__new__(FH1FiniteClusterInferenceCandidatesV01)
    for slot in FH1FiniteClusterInferenceCandidatesV01.__slots__:
        object.__setattr__(cloned, slot, getattr(one_cluster_artifact, slot))
    payload = json.loads(cloned._canonical_bytes)
    payload["method_results"]["cr1_student_t"]["diagnostic_boundary_pass"] = True
    payload["method_results"]["cr2_working_independence"]["diagnostic_boundary_pass"] = True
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

    assert cloned.artifact_sha256 == hashlib.sha256(raw).hexdigest()
    with pytest.raises(FH1FiniteClusterInferenceError, match="deterministic replay"):
        validate_fh1_parent_cluster_inference_candidates_v01(
            cloned,
            evidence=one_cluster_evidence,
            minimum_brier_reduction=0.05,
            alpha=0.025,
            minimum_parent_clusters=2,
            maximum_candidate_failure_rate=0.9,
            exact_rademacher_max_clusters=12,
            monte_carlo_draws=9999,
            monte_carlo_seed=419,
            analysis_plan_record_raw=ANALYSIS_PLAN_RAW,
            inference_source_record_raw=INFERENCE_SOURCE_RAW,
            inference_compute_environment_record_raw=INFERENCE_ENVIRONMENT_RAW,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("minimum_brier_reduction", True),
        ("minimum_brier_reduction", float("nan")),
        ("alpha", 0.5),
        ("alpha", 0.02555),
        ("alpha", 0.02500000001),
        ("minimum_parent_clusters", True),
        ("maximum_candidate_failure_rate", 1.0),
        ("exact_rademacher_max_clusters", 21),
        ("monte_carlo_draws", 998),
        ("monte_carlo_seed", True),
    ],
)
def test_public_boundary_exact_types_and_domains_fail_closed(
    one_cluster_evidence,
    field: str,
    value: object,
) -> None:
    parameters: dict[str, object] = {
        "minimum_brier_reduction": 0.05,
        "alpha": 0.025,
        "minimum_parent_clusters": 2,
        "maximum_candidate_failure_rate": 0.9,
        "exact_rademacher_max_clusters": 12,
        "monte_carlo_draws": 9999,
        "monte_carlo_seed": 419,
        "analysis_plan_record_raw": ANALYSIS_PLAN_RAW,
        "inference_source_record_raw": INFERENCE_SOURCE_RAW,
        "inference_compute_environment_record_raw": INFERENCE_ENVIRONMENT_RAW,
    }
    parameters[field] = value
    with pytest.raises((FH1FiniteClusterInferenceError, TypeError)):
        evaluate_fh1_parent_cluster_inference_candidates_v01(
            one_cluster_evidence,
            **parameters,  # type: ignore[arg-type]
        )


def test_analysis_plan_and_inference_environment_must_be_canonical_json_objects(
    one_cluster_evidence,
) -> None:
    common = {
        "minimum_brier_reduction": 0.05,
        "alpha": 0.025,
        "minimum_parent_clusters": 2,
        "maximum_candidate_failure_rate": 0.9,
        "exact_rademacher_max_clusters": 12,
        "monte_carlo_draws": 9999,
        "monte_carlo_seed": 419,
        "inference_source_record_raw": INFERENCE_SOURCE_RAW,
    }
    with pytest.raises(FH1FiniteClusterInferenceError, match="canonical UTF-8 JSON"):
        evaluate_fh1_parent_cluster_inference_candidates_v01(
            one_cluster_evidence,
            analysis_plan_record_raw=b"not-json",
            inference_compute_environment_record_raw=INFERENCE_ENVIRONMENT_RAW,
            **common,
        )
    with pytest.raises(FH1FiniteClusterInferenceError, match="canonical UTF-8 JSON"):
        evaluate_fh1_parent_cluster_inference_candidates_v01(
            one_cluster_evidence,
            analysis_plan_record_raw=ANALYSIS_PLAN_RAW,
            inference_compute_environment_record_raw=b'{"z":1, "a":2}\n',
            **common,
        )
