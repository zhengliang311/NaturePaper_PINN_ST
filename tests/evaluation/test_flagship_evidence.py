from __future__ import annotations

import hashlib
import json
import math
from typing import Any

import numpy as np
import pytest

from cascade_pinn.evaluation import (
    FH2_MARGINAL_COMPONENTS,
    FH3_HARD_SAFETY_ENDPOINTS,
    fh2_typed_evidence_relative_crps_diagnostic,
    fh3_typed_evidence_conditional_cluster_binomial_reference,
)


def _canonical(payload: dict[str, Any]) -> bytes:
    return (
        json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _component_map(value: Any) -> dict[str, Any]:
    return {component: value for component in FH2_MARGINAL_COMPONENTS}


def _fh2_payloads() -> dict[str, dict[str, Any]]:
    design = {
        "confirmatory_authorized": False,
        "parent_event_clusters": [
            {
                "inference_cluster_id": "city-a",
                "interval_ids": ["p1-i1", "p1-i2"],
                "parent_event_cluster_id": "p1",
            },
            {
                "inference_cluster_id": "city-b",
                "interval_ids": ["p2-i1"],
                "parent_event_cluster_id": "p2",
            },
            {
                "inference_cluster_id": "city-c",
                "interval_ids": ["p3-i1"],
                "parent_event_cluster_id": "p3",
            },
        ],
        "primary_population_status": "DRAFT_CANDIDATE_NOT_FROZEN",
        "repeat_roster": ["r1", "r2"],
        "schema_version": "FH2-SCIENTIFIC-DESIGN-v0.1",
        "target_event_class": "UNPLANNED_ABRUPT_LOCALIZED_SUPPLY_LOSS",
    }
    method = {
        "candidate_method_id": "physics-informed-measurement",
        "comparator_method_id": "registered-assimilation-comparator",
        "confirmatory_authorized": False,
        "schema_version": "FH2-METHOD-PAIR-v0.1",
        "status": "DRAFT_NOT_ADMITTED",
    }
    metric = {
        "component_weights": [
            {"component": component, "denominator": 3, "numerator": 1}
            for component in FH2_MARGINAL_COMPONENTS
        ],
        "components": list(FH2_MARGINAL_COMPONENTS),
        "confirmatory_authorized": False,
        "direction": "LOWER_IS_BETTER",
        "failed_score": 1.0,
        "metric": "CRPS",
        "missing_component_rule": "FAIL_CLOSED_NO_RENORMALIZATION",
        "parent_method_failure_rule": (
            "ANY_REGISTERED_COMPONENT_INTERVAL_REPEAT_FAILURE_SETS_PARENT_SCORE_TO_FAILED_SCORE"
        ),
        "schema_version": "FH2-MARGINAL-CRPS-METRIC-v0.1",
    }
    design_raw = _canonical(design)
    method_raw = _canonical(method)
    metric_raw = _canonical(metric)
    failure_rows = []
    score_rows = []
    parent_scores = {"p1": (0.1, 0.2), "p2": (0.2, 0.4), "p3": (0.3, 0.6)}
    for parent in design["parent_event_clusters"]:
        parent_id = parent["parent_event_cluster_id"]
        candidate_score, comparator_score = parent_scores[parent_id]
        for interval_id in parent["interval_ids"]:
            for repeat_id in design["repeat_roster"]:
                coordinates = {
                    "interval_id": interval_id,
                    "parent_event_cluster_id": parent_id,
                    "repeat_id": repeat_id,
                }
                failure_rows.append(
                    {
                        **coordinates,
                        "candidate_component_success": _component_map(True),
                        "comparator_component_success": _component_map(True),
                    }
                )
                score_rows.append(
                    {
                        **coordinates,
                        "candidate_component_crps": _component_map(candidate_score),
                        "comparator_component_crps": _component_map(comparator_score),
                    }
                )
    failure = {
        "confirmatory_authorized": False,
        "method_pair_sha256": _sha(method_raw),
        "metric_definition_sha256": _sha(metric_raw),
        "rows": failure_rows,
        "schema_version": "FH2-FAILURE-ROSTER-v0.1",
        "scientific_design_sha256": _sha(design_raw),
    }
    failure_raw = _canonical(failure)
    scores = {
        "confirmatory_authorized": False,
        "failure_roster_sha256": _sha(failure_raw),
        "method_pair_sha256": _sha(method_raw),
        "metric_definition_sha256": _sha(metric_raw),
        "rows": score_rows,
        "schema_version": "FH2-MARGINAL-CRPS-SCORE-ROWS-v0.1",
        "scientific_design_sha256": _sha(design_raw),
    }
    return {
        "design": design,
        "failure": failure,
        "method": method,
        "metric": metric,
        "scores": scores,
    }


def _run_fh2(payloads: dict[str, dict[str, Any]], **numeric_overrides: Any):
    design_raw = _canonical(payloads["design"])
    method_raw = _canonical(payloads["method"])
    metric_raw = _canonical(payloads["metric"])
    payloads["failure"]["scientific_design_sha256"] = _sha(design_raw)
    payloads["failure"]["method_pair_sha256"] = _sha(method_raw)
    payloads["failure"]["metric_definition_sha256"] = _sha(metric_raw)
    failure_raw = _canonical(payloads["failure"])
    payloads["scores"]["scientific_design_sha256"] = _sha(design_raw)
    payloads["scores"]["method_pair_sha256"] = _sha(method_raw)
    payloads["scores"]["metric_definition_sha256"] = _sha(metric_raw)
    payloads["scores"]["failure_roster_sha256"] = _sha(failure_raw)
    numeric_parameters = {
        "alpha": 0.025,
        "minimum_comparator_mean_crps_for_ratio": 0.01,
        "minimum_inference_clusters": 3,
        "minimum_relative_improvement": 0.1,
        **numeric_overrides,
    }
    return fh2_typed_evidence_relative_crps_diagnostic(
        design_raw,
        method_raw,
        metric_raw,
        failure_raw,
        _canonical(payloads["scores"]),
        **numeric_parameters,
    )


def test_fh2_typed_evidence_collapses_intervals_and_repeats_before_equal_parent_weighting() -> None:
    payloads = _fh2_payloads()
    result = _run_fh2(payloads)

    assert result.internal_record_hash_bindings_verified is True
    assert result.exact_component_weights == ((1, 3), (1, 3), (1, 3))
    assert result.parent_event_cluster_ids == ("p1", "p2", "p3")
    assert result.n_registered_interval_repeat_rows == 8
    assert result.candidate_failed_parent_event_cluster_ids == ()
    assert result.comparator_failed_parent_event_cluster_ids == ()
    assert result.diagnostic.mean_candidate_crps == pytest.approx(0.2)
    assert result.diagnostic.mean_comparator_crps == pytest.approx(0.4)
    assert result.diagnostic.relative_crps_improvement == pytest.approx(0.5)
    assert result.confirmatory_inference_authorized is False
    assert result.establishes_scientific_evidence_by_itself is False


def test_fh2_any_registered_component_failure_penalizes_the_complete_parent_method() -> None:
    payloads = _fh2_payloads()
    payloads["failure"]["rows"][0]["candidate_component_success"]["network_state"] = False
    payloads["scores"]["rows"][0]["candidate_component_crps"]["network_state"] = None

    result = _run_fh2(payloads)

    assert result.candidate_failed_parent_event_cluster_ids == ("p1",)
    assert result.diagnostic.candidate_failure_rate == pytest.approx(1 / 3)
    assert result.diagnostic.mean_candidate_crps == pytest.approx(0.5)
    assert result.diagnostic.mean_comparator_crps == pytest.approx(0.4)


@pytest.mark.parametrize("record_name", ["failure", "scores"])
def test_fh2_rejects_an_incomplete_registered_coordinate_roster(record_name: str) -> None:
    payloads = _fh2_payloads()
    payloads[record_name]["rows"].pop()

    with pytest.raises(ValueError, match="complete interval-repeat roster"):
        _run_fh2(payloads)


def test_fh2_rejects_missing_component_without_weight_renormalization() -> None:
    payloads = _fh2_payloads()
    del payloads["scores"]["rows"][0]["candidate_component_crps"]["recovery_trajectory"]

    with pytest.raises(ValueError, match="three ordered F-H2 components"):
        _run_fh2(payloads)


def test_fh2_rejects_non_exact_component_weights() -> None:
    payloads = _fh2_payloads()
    payloads["metric"]["component_weights"][0]["numerator"] = 2

    with pytest.raises(ValueError, match="exact rational one-third"):
        _run_fh2(payloads)


def test_fh2_rejects_boolean_component_weight_as_integer_alias() -> None:
    payloads = _fh2_payloads()
    payloads["metric"]["component_weights"][0]["numerator"] = True

    with pytest.raises(ValueError, match="exact rational one-third"):
        _run_fh2(payloads)


@pytest.mark.parametrize(
    ("parameter", "value"),
    [
        ("minimum_relative_improvement", False),
        ("minimum_relative_improvement", np.bool_(False)),
        ("minimum_comparator_mean_crps_for_ratio", True),
        ("minimum_comparator_mean_crps_for_ratio", np.bool_(True)),
        ("minimum_inference_clusters", False),
        ("minimum_inference_clusters", np.bool_(False)),
        ("alpha", True),
        ("alpha", np.bool_(True)),
    ],
)
def test_fh2_rejects_boolean_public_numeric_aliases(parameter: str, value: Any) -> None:
    with pytest.raises(TypeError, match="must be"):
        _run_fh2(_fh2_payloads(), **{parameter: value})


@pytest.mark.parametrize(
    ("parameter", "value", "message"),
    [
        ("minimum_relative_improvement", math.nan, "finite"),
        ("minimum_relative_improvement", 1.0, r"\[0, 1\)"),
        ("minimum_comparator_mean_crps_for_ratio", math.inf, "finite"),
        ("minimum_comparator_mean_crps_for_ratio", 0.0, "strictly positive"),
        ("minimum_inference_clusters", 3.0, "exact integer"),
        ("minimum_inference_clusters", 1, "at least two"),
        ("alpha", math.nan, "finite"),
        ("alpha", 0.0, "strictly between"),
        ("alpha", 0.5, "strictly between"),
    ],
)
def test_fh2_validates_each_public_numeric_parameter_exactly(
    parameter: str, value: Any, message: str
) -> None:
    expected_exception = (
        TypeError if parameter == "minimum_inference_clusters" and value == 3.0 else ValueError
    )
    with pytest.raises(expected_exception, match=message):
        _run_fh2(_fh2_payloads(), **{parameter: value})


@pytest.mark.parametrize(
    ("candidate_id", "message"),
    [
        ("registered-assimilation-comparator ", "leading or trailing whitespace"),
        ("registered assimilation comparator", "conservative ASCII"),
        ("registered\u0000comparator", "control"),
        ("cafe\u0301", "NFC"),
    ],
)
def test_fh2_rejects_noncanonical_or_unsafe_method_identifiers(
    candidate_id: str, message: str
) -> None:
    payloads = _fh2_payloads()
    payloads["method"]["candidate_method_id"] = candidate_id

    with pytest.raises(ValueError, match=message):
        _run_fh2(payloads)


def test_fh2_rejects_planned_event_population_as_primary_evidence() -> None:
    payloads = _fh2_payloads()
    payloads["design"]["target_event_class"] = "PLANNED_ROADWORK"

    with pytest.raises(ValueError, match="unplanned supply-loss population"):
        _run_fh2(payloads)


def test_fh2_rejects_a_score_record_bound_to_another_failure_roster() -> None:
    payloads = _fh2_payloads()
    payloads["scores"]["failure_roster_sha256"] = "0" * 64
    design_raw = _canonical(payloads["design"])
    method_raw = _canonical(payloads["method"])
    metric_raw = _canonical(payloads["metric"])
    failure_raw = _canonical(payloads["failure"])

    with pytest.raises(ValueError, match="failure_roster_sha256"):
        fh2_typed_evidence_relative_crps_diagnostic(
            design_raw,
            method_raw,
            metric_raw,
            failure_raw,
            _canonical(payloads["scores"]),
            minimum_relative_improvement=0.1,
            minimum_comparator_mean_crps_for_ratio=0.01,
            minimum_inference_clusters=3,
            alpha=0.025,
        )


def test_fh2_rejects_noncanonical_exact_record_bytes() -> None:
    payloads = _fh2_payloads()
    pretty_design = json.dumps(payloads["design"], indent=2).encode("utf-8") + b"\n"

    with pytest.raises(ValueError, match="canonical JSON"):
        fh2_typed_evidence_relative_crps_diagnostic(
            pretty_design,
            _canonical(payloads["method"]),
            _canonical(payloads["metric"]),
            _canonical(payloads["failure"]),
            _canonical(payloads["scores"]),
            minimum_relative_improvement=0.1,
            minimum_comparator_mean_crps_for_ratio=0.01,
            minimum_inference_clusters=3,
            alpha=0.025,
        )


def _zero_hard_counts() -> dict[str, int]:
    return {endpoint: 0 for endpoint in sorted(FH3_HARD_SAFETY_ENDPOINTS)}


def _fh3_records(
    *,
    cluster_count: int = 50,
    maximum_risk: float = 0.1,
    event_cluster_index: int | None = None,
) -> dict[str, bytes]:
    policy = {
        "alpha": 0.05,
        "between_cluster_independence_verified": False,
        "common_cluster_event_probability_verified": False,
        "confirmatory_authorized": False,
        "correlation_structure_frozen": False,
        "exposure_unit": "REGISTERED_TARGET_OPERATIONAL_CLUSTER_COMPOSITE_INDICATOR",
        "independent_freeze_evidence_available": False,
        "maximum_acceptable_operational_risk": maximum_risk,
        "method": "IID_COMMON_P_CLUSTER_BERNOULLI_ONE_SIDED_CLOPPER_PEARSON_REFERENCE_ONLY",
        "schema_version": "FH3-OPERATIONAL-RISK-POLICY-v0.1",
        "status": "DRAFT_CANDIDATE_NOT_FROZEN",
        "target_population_sampling_or_transport_verified": False,
    }
    policy_raw = _canonical(policy)
    policy_sha = _sha(policy_raw)
    design = {
        "confirmatory_authorized": False,
        "risk_policy_sha256": policy_sha,
        "schema_version": "FH3-SCIENTIFIC-DESIGN-v0.1",
        "status": "DRAFT_CANDIDATE_NOT_FROZEN",
        "target_population": "REGISTERED_TARGET_OPERATIONAL_CLUSTERS",
    }
    design_raw = _canonical(design)
    method = {
        "candidate_method_id": "physics-informed-controller",
        "comparator_method_id": "registered-signal-control-comparator",
        "confirmatory_authorized": False,
        "risk_policy_sha256": policy_sha,
        "schema_version": "FH3-METHOD-PAIR-v0.1",
        "scientific_design_sha256": _sha(design_raw),
        "status": "DRAFT_NOT_ADMITTED",
    }
    method_raw = _canonical(method)
    common_bindings = {
        "confirmatory_authorized": False,
        "method_pair_sha256": _sha(method_raw),
        "risk_policy_sha256": policy_sha,
        "scientific_design_sha256": _sha(design_raw),
    }
    cluster_ids = [f"operational-cluster-{index:03d}" for index in range(cluster_count)]
    exposure = {
        **common_bindings,
        "cluster_ids": cluster_ids,
        "complete_roster": True,
        "schema_version": "FH3-TARGET-OPERATIONAL-EXPOSURE-v0.1",
    }
    exposure_raw = _canonical(exposure)
    operational_rows = []
    for index, cluster_id in enumerate(cluster_ids):
        counts = _zero_hard_counts()
        if event_cluster_index == index:
            counts["phase_conflict_violation"] = 1
        operational_rows.append(
            {
                "cluster_id": cluster_id,
                "evaluable": True,
                "hard_event_counts": counts,
                "missingness_status": "COMPLETE_OBSERVED",
            }
        )
    operational = {
        **common_bindings,
        "operational_exposure_sha256": _sha(exposure_raw),
        "rows": operational_rows,
        "schema_version": "FH3-TARGET-OPERATIONAL-HARD-EVENTS-v0.1",
    }
    stress_roster = {
        **common_bindings,
        "complete_roster": True,
        "independent_freeze_evidence_available": False,
        "scenario_ids": ["stress-a", "stress-b"],
        "schema_version": "FH3-STRESS-SCENARIO-ROSTER-v0.1",
        "status": "DRAFT_CANDIDATE_NOT_FROZEN",
    }
    stress_roster_raw = _canonical(stress_roster)
    stress = {
        **common_bindings,
        "rows": [
            {
                "evaluable": True,
                "hard_event_counts": _zero_hard_counts(),
                "missingness_status": "COMPLETE_OBSERVED",
                "scenario_id": "stress-a",
            },
            {
                "evaluable": True,
                "hard_event_counts": _zero_hard_counts(),
                "missingness_status": "COMPLETE_OBSERVED",
                "scenario_id": "stress-b",
            },
        ],
        "schema_version": "FH3-STRESS-HARD-EVENTS-v0.1",
        "stress_roster_sha256": _sha(stress_roster_raw),
    }
    itt_source = {
        **common_bindings,
        "benefit_pass": True,
        "schema_version": "FH3-ITT-SOURCE-RESULT-v0.1",
        "source_evidence_status": "INTERNAL_RECORD_ONLY_NOT_EXTERNALLY_VERIFIED",
    }
    itt_source_raw = _canonical(itt_source)
    soft_harm_source = {
        **common_bindings,
        "all_noninferiority_pass": True,
        "schema_version": "FH3-SOFT-HARM-SOURCE-RESULT-v0.1",
        "source_evidence_status": "INTERNAL_RECORD_ONLY_NOT_EXTERNALLY_VERIFIED",
    }
    soft_harm_source_raw = _canonical(soft_harm_source)
    itt = {
        **common_bindings,
        "benefit_pass": True,
        "itt_source_result_sha256": _sha(itt_source_raw),
        "paired_soft_harm_source_result_sha256": _sha(soft_harm_source_raw),
        "schema_version": "FH3-ITT-DIAGNOSTIC-v0.1",
    }
    soft_harm = {
        **common_bindings,
        "all_noninferiority_pass": True,
        "paired_itt_source_result_sha256": _sha(itt_source_raw),
        "schema_version": "FH3-SOFT-HARM-DIAGNOSTIC-v0.1",
        "soft_harm_source_result_sha256": _sha(soft_harm_source_raw),
    }
    return {
        "design": design_raw,
        "exposure": exposure_raw,
        "itt": _canonical(itt),
        "itt_source": itt_source_raw,
        "method": method_raw,
        "operational": _canonical(operational),
        "policy": policy_raw,
        "soft_harm": _canonical(soft_harm),
        "soft_harm_source": soft_harm_source_raw,
        "stress": _canonical(stress),
        "stress_roster": stress_roster_raw,
    }


def _run_fh3(records: dict[str, bytes]):
    return fh3_typed_evidence_conditional_cluster_binomial_reference(
        records["policy"],
        records["design"],
        records["method"],
        records["exposure"],
        records["operational"],
        records["stress_roster"],
        records["stress"],
        records["itt_source"],
        records["soft_harm_source"],
        records["itt"],
        records["soft_harm"],
    )


def test_fh3_recomputes_conditional_zero_event_reference_without_any_risk_pass() -> None:
    records = _fh3_records()
    result = _run_fh3(records)

    expected_upper = 1.0 - 0.05 ** (1.0 / 50.0)
    assert result.cluster_level_hard_event_count == 0
    assert result.target_operational_cluster_count == 50
    assert result.conditional_iid_common_p_cluster_bernoulli_cp_upper_reference == pytest.approx(
        expected_upper
    )
    assert result.conditional_reference_at_or_below_recorded_draft_threshold is True
    assert result.bound_records_satisfy_draft_arithmetic_conditions is True
    assert result.reference_model_assumptions_verified is False
    assert result.population_risk_upper_bound_established is False
    assert result.risk_threshold_decision_authorized is False
    assert result.raw_structural_summary.operational_risk_upper_bound_pass is False
    assert result.raw_structural_summary.hard_safety_conjunction_pass is False
    assert result.raw_structural_summary.raw_input_structural_conjunction_pass is False
    assert result.policy_freeze_or_chronology_verified is False
    assert result.confirmatory_authorized is False
    assert result.internal_record_hash_bindings_verified is True
    assert result.itt_and_soft_harm_source_records_internally_bound is True
    assert result.verifies_itt_or_soft_harm_source_evidence is False
    assert (
        result.source_evidence_status
        == "INTERNAL_RECORD_HASH_BINDINGS_ONLY_SOURCE_PROVENANCE_UNVERIFIED"
    )
    assert result.risk_policy_sha256 == _sha(records["policy"])


def test_fh3_zero_events_can_fail_the_conditional_draft_threshold_comparison() -> None:
    result = _run_fh3(_fh3_records(maximum_risk=0.01))

    assert result.bound_operational_records_contain_zero_hard_event_indicators is True
    assert result.conditional_reference_at_or_below_recorded_draft_threshold is False
    assert result.bound_records_satisfy_draft_arithmetic_conditions is False
    assert result.risk_threshold_decision_authorized is False


def test_fh3_any_operational_hard_event_vetoes_the_draft_arithmetic_conditions() -> None:
    result = _run_fh3(_fh3_records(event_cluster_index=7))

    assert result.cluster_level_hard_event_count == 1
    assert result.bound_operational_records_contain_zero_hard_event_indicators is False
    assert result.bound_records_satisfy_draft_arithmetic_conditions is False


@pytest.mark.parametrize("endpoint", sorted(FH3_HARD_SAFETY_ENDPOINTS))
def test_fh3_each_operational_hard_endpoint_individually_vetoes(endpoint: str) -> None:
    records = _fh3_records()
    operational = json.loads(records["operational"])
    operational["rows"][0]["hard_event_counts"][endpoint] = 1
    records["operational"] = _canonical(operational)

    result = _run_fh3(records)

    assert result.bound_operational_records_contain_zero_hard_event_indicators is False
    assert result.bound_records_satisfy_draft_arithmetic_conditions is False


@pytest.mark.parametrize("endpoint", sorted(FH3_HARD_SAFETY_ENDPOINTS))
def test_fh3_each_stress_hard_endpoint_individually_vetoes(endpoint: str) -> None:
    records = _fh3_records()
    stress = json.loads(records["stress"])
    stress["rows"][0]["hard_event_counts"][endpoint] = 1
    records["stress"] = _canonical(stress)

    result = _run_fh3(records)

    assert result.bound_stress_records_contain_zero_hard_event_counts is False
    assert result.bound_records_satisfy_draft_arithmetic_conditions is False


def test_fh3_rejects_an_operational_event_roster_out_of_exposure_order() -> None:
    records = _fh3_records()
    operational = json.loads(records["operational"])
    operational["rows"][0], operational["rows"][1] = (
        operational["rows"][1],
        operational["rows"][0],
    )
    records["operational"] = _canonical(operational)

    with pytest.raises(ValueError, match="follow the exposure roster"):
        _run_fh3(records)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("evaluable", False, "non-evaluable operational cluster"),
        ("missingness_status", "ENDPOINTS_MISSING", "completely observed"),
    ],
)
def test_fh3_rejects_operational_missingness_encoded_as_zero(
    field: str, value: Any, message: str
) -> None:
    records = _fh3_records()
    operational = json.loads(records["operational"])
    operational["rows"][0][field] = value
    records["operational"] = _canonical(operational)

    with pytest.raises(ValueError, match=message):
        _run_fh3(records)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("evaluable", False, "non-evaluable stress scenario"),
        ("missingness_status", "ENDPOINTS_MISSING", "completely observed"),
    ],
)
def test_fh3_rejects_stress_missingness_encoded_as_zero(
    field: str, value: Any, message: str
) -> None:
    records = _fh3_records()
    stress = json.loads(records["stress"])
    stress["rows"][0][field] = value
    records["stress"] = _canonical(stress)

    with pytest.raises(ValueError, match=message):
        _run_fh3(records)


def test_fh3_rejects_a_stress_event_omitted_from_the_independent_roster() -> None:
    records = _fh3_records()
    stress = json.loads(records["stress"])
    stress["rows"].pop()
    records["stress"] = _canonical(stress)

    with pytest.raises(ValueError, match="cover every registered scenario once"):
        _run_fh3(records)


def test_fh3_rejects_an_iid_opportunity_exposure_method() -> None:
    records = _fh3_records()
    policy = json.loads(records["policy"])
    policy["exposure_unit"] = "IID_SIGNAL_CYCLES"
    records["policy"] = _canonical(policy)

    with pytest.raises(ValueError, match="registered cluster composite indicator"):
        _run_fh3(records)


@pytest.mark.parametrize(
    "field",
    [
        "between_cluster_independence_verified",
        "common_cluster_event_probability_verified",
        "correlation_structure_frozen",
        "target_population_sampling_or_transport_verified",
    ],
)
@pytest.mark.parametrize("invalid_value", [True, 0])
def test_fh3_reference_policy_cannot_self_assert_model_or_sampling_evidence(
    field: str, invalid_value: Any
) -> None:
    records = _fh3_records()
    policy = json.loads(records["policy"])
    policy[field] = invalid_value
    records["policy"] = _canonical(policy)

    with pytest.raises(ValueError, match="cannot self-assert model or sampling evidence"):
        _run_fh3(records)


def test_fh3_rejects_the_legacy_risk_bound_method_name() -> None:
    records = _fh3_records()
    policy = json.loads(records["policy"])
    policy["method"] = "CLUSTER_LEVEL_ONE_SIDED_EXACT_CLOPPER_PEARSON_DIAGNOSTIC"
    records["policy"] = _canonical(policy)

    with pytest.raises(ValueError, match="conditional reference method"):
        _run_fh3(records)


def test_fh3_rejects_a_missing_hard_safety_endpoint() -> None:
    records = _fh3_records()
    operational = json.loads(records["operational"])
    del operational["rows"][0]["hard_event_counts"]["phase_conflict_violation"]
    records["operational"] = _canonical(operational)

    with pytest.raises(ValueError, match="five ordered F-H3 hard endpoints"):
        _run_fh3(records)


def test_fh3_rejects_nonbinary_event_counts_for_cluster_level_risk() -> None:
    records = _fh3_records()
    operational = json.loads(records["operational"])
    operational["rows"][0]["hard_event_counts"]["phase_conflict_violation"] = 2
    records["operational"] = _canonical(operational)

    with pytest.raises(ValueError, match="binary cluster-level event indicators"):
        _run_fh3(records)


def test_fh3_rejects_self_asserted_independent_freeze_evidence() -> None:
    records = _fh3_records()
    policy = json.loads(records["policy"])
    policy["independent_freeze_evidence_available"] = True
    records["policy"] = _canonical(policy)

    with pytest.raises(ValueError, match="cannot self-assert"):
        _run_fh3(records)


def test_fh3_rejects_nonboolean_upstream_diagnostic_decision() -> None:
    records = _fh3_records()
    itt = json.loads(records["itt"])
    itt["benefit_pass"] = 1
    records["itt"] = _canonical(itt)

    with pytest.raises(TypeError, match="must be boolean"):
        _run_fh3(records)


def test_fh3_requires_exact_itt_source_result_bytes() -> None:
    records = _fh3_records()
    records["itt_source"] = None  # type: ignore[assignment]

    with pytest.raises(TypeError, match="exact artifact bytes"):
        _run_fh3(records)


def test_fh3_rejects_source_result_bound_to_another_method() -> None:
    records = _fh3_records()
    source = json.loads(records["soft_harm_source"])
    source["method_pair_sha256"] = "0" * 64
    records["soft_harm_source"] = _canonical(source)

    with pytest.raises(ValueError, match="method_pair_sha256"):
        _run_fh3(records)


def test_fh3_rejects_unrelated_itt_and_soft_harm_source_result_mixing() -> None:
    records = _fh3_records()
    source = json.loads(records["soft_harm_source"])
    source["all_noninferiority_pass"] = False
    records["soft_harm_source"] = _canonical(source)

    with pytest.raises(ValueError, match="paired_soft_harm_source_result_sha256"):
        _run_fh3(records)


def test_fh3_rejects_a_diagnostic_decision_that_differs_from_its_source() -> None:
    records = _fh3_records()
    source = json.loads(records["itt_source"])
    source["benefit_pass"] = False
    records["itt_source"] = _canonical(source)
    source_sha = _sha(records["itt_source"])
    itt = json.loads(records["itt"])
    itt["itt_source_result_sha256"] = source_sha
    records["itt"] = _canonical(itt)
    soft_harm = json.loads(records["soft_harm"])
    soft_harm["paired_itt_source_result_sha256"] = source_sha
    records["soft_harm"] = _canonical(soft_harm)

    with pytest.raises(ValueError, match="differs from its exact source result"):
        _run_fh3(records)


def test_fh3_rejects_source_records_that_claim_external_verification() -> None:
    records = _fh3_records()
    source = json.loads(records["itt_source"])
    source["source_evidence_status"] = "EXTERNALLY_VERIFIED"
    records["itt_source"] = _canonical(source)

    with pytest.raises(ValueError, match="externally unverified"):
        _run_fh3(records)


def test_fh3_rejects_duplicate_stress_scenario_identifiers() -> None:
    records = _fh3_records()
    roster = json.loads(records["stress_roster"])
    roster["scenario_ids"][1] = roster["scenario_ids"][0]
    records["stress_roster"] = _canonical(roster)

    with pytest.raises(ValueError, match="must not contain duplicates"):
        _run_fh3(records)


def test_fh3_bound_hashes_reject_a_policy_substitution() -> None:
    records = _fh3_records()
    policy = json.loads(records["policy"])
    policy["maximum_acceptable_operational_risk"] = math.nextafter(0.1, 1.0)
    records["policy"] = _canonical(policy)

    with pytest.raises(ValueError, match="risk_policy_sha256"):
        _run_fh3(records)
