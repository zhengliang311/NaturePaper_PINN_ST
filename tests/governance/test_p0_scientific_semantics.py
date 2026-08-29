from __future__ import annotations

import re
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parents[2]

CANDIDATES_PATH = "configs/governance/p0_scientific_decision_candidates_v0.1.yaml"
MANUAL_PATH = "configs/governance/endpoint_manual.yaml"
REGISTRY_PATH = "configs/governance/estimand_registry.yaml"
SAP_PATH = "configs/governance/statistical_analysis_plan.yaml"
INFERENCE_PATH = "configs/governance/statistical_inference_contract_v0.1.yaml"
READINESS_PATH = "reports/gates/G0_GP0_readiness.yaml"
FREEZE_PATH = "configs/governance/project_freeze.yaml"
SAMPLING_PATH = "configs/governance/event_sampling_frame.yaml"
PLAN_PATH = "极端扰动下城市路网级联_机制-物理智能测量双核心科学研究方案_v2.2.md"
SOP_PATH = "极端扰动路网级联_机制-物理智能测量双轨统一执行管线SOP_v2.2.md"

FH1_ENDPOINT_ID = "END-FH1-CASCADE-BINARY"
FH2_ENDPOINT_ID = "END-FH2-JOINT-INVERSE"
FH3_ENDPOINT_ID = "END-FH3-DIRECT-OPERATIONS"

FH2_CLOCK = "first_qualifying_location_record_available_at_plus_frozen_tau0"
FH2_EFFECT_SCALE = (
    "one minus ratio of cluster weighted mean candidate crps "
    "to cluster weighted mean comparator crps"
)

EXPECTED_WEIGHTS = {
    "network_state": Fraction(1, 3),
    "supply_loss_severity": Fraction(1, 3),
    "recovery_trajectory": Fraction(1, 3),
}

EXPECTED_HARD_SAFETY_VETOES = {
    "phase_conflict_violation",
    "minimum_green_rule_violation",
    "yellow_clearance_rule_violation",
    "all_red_clearance_rule_violation",
    "emergency_access_hard_violation",
}


def _load_yaml(relative: str) -> dict[str, Any]:
    yaml = YAML(typ="safe")
    yaml.allow_duplicate_keys = False
    value = yaml.load((ROOT / relative).read_text(encoding="utf-8"))
    assert isinstance(value, dict), f"{relative} must contain a YAML mapping"
    return value


@pytest.fixture(scope="module")
def candidates() -> dict[str, Any]:
    return _load_yaml(CANDIDATES_PATH)


@pytest.fixture(scope="module")
def manual() -> dict[str, Any]:
    return _load_yaml(MANUAL_PATH)


@pytest.fixture(scope="module")
def registry() -> dict[str, Any]:
    return _load_yaml(REGISTRY_PATH)


@pytest.fixture(scope="module")
def sap() -> dict[str, Any]:
    return _load_yaml(SAP_PATH)


@pytest.fixture(scope="module")
def inference() -> dict[str, Any]:
    return _load_yaml(INFERENCE_PATH)


@pytest.fixture(scope="module")
def readiness() -> dict[str, Any]:
    return _load_yaml(READINESS_PATH)


@pytest.fixture(scope="module")
def freeze() -> dict[str, Any]:
    return _load_yaml(FREEZE_PATH)


@pytest.fixture(scope="module")
def sampling() -> dict[str, Any]:
    return _load_yaml(SAMPLING_PATH)


def _record_by_id(records: Any, key: str, expected: str) -> dict[str, Any]:
    assert isinstance(records, list), f"records containing {expected} must be a list"
    matches = [
        record for record in records if isinstance(record, dict) and record.get(key) == expected
    ]
    assert len(matches) == 1, f"expected exactly one {key}={expected}, found {len(matches)}"
    return matches[0]


def _canonical_phrase(value: Any) -> str:
    assert isinstance(value, str) and value.strip(), "scientific semantic text must be nonempty"
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def _canonical_effect_scale(value: Any) -> str:
    return " ".join(token for token in _canonical_phrase(value).split() if token != "the")


def _assert_contains_all(value: Any, terms: tuple[str, ...], context: str) -> str:
    text = _canonical_phrase(value)
    missing = [term for term in terms if _canonical_phrase(term) not in text]
    assert not missing, f"{context} is missing semantics: {missing}"
    return text


def _rational_weights(value: Any, context: str) -> dict[str, Fraction]:
    assert isinstance(value, dict), f"{context} must be a rational mapping"
    assert set(value) == set(EXPECTED_WEIGHTS), (
        f"{context} must use exactly the semantic block keys {sorted(EXPECTED_WEIGHTS)}"
    )

    parsed: dict[str, Fraction] = {}
    for key, rational in value.items():
        assert isinstance(rational, dict), f"{context}.{key} must be a mapping"
        assert set(rational) == {"numerator", "denominator"}, (
            f"{context}.{key} must contain only numerator and denominator"
        )
        numerator = rational["numerator"]
        denominator = rational["denominator"]
        assert isinstance(numerator, int) and not isinstance(numerator, bool)
        assert isinstance(denominator, int) and not isinstance(denominator, bool)
        assert numerator >= 0 and denominator > 0
        parsed[key] = Fraction(numerator, denominator)

    assert parsed == EXPECTED_WEIGHTS, f"{context} must encode exact one-third weights"
    assert sum(parsed.values(), start=Fraction(0, 1)) == Fraction(1, 1)
    return parsed


def test_fh1_propagation_is_upstream_cycle_safe_and_not_topologically_ordered(
    candidates: dict[str, Any],
    manual: dict[str, Any],
    registry: dict[str, Any],
) -> None:
    binary = candidates["candidate_binary_endpoint"]
    graph = binary["propagation_graph_rule_candidate"]
    _assert_contains_all(
        graph["orientation"],
        ("upstream influence", "opposite", "traffic discharge direction"),
        "FH1 graph orientation",
    )
    _assert_contains_all(
        graph["cycle_rule"],
        ("cyclic road networks are allowed", "simple", "cannot count"),
        "FH1 cycle rule",
    )
    _assert_contains_all(
        binary["operational_definition_candidate"],
        ("immediately upstream", "no global topological order"),
        "candidate FH1 endpoint",
    )

    manual_fh1 = _record_by_id(manual["endpoints"], "endpoint_id", FH1_ENDPOINT_ID)
    _assert_contains_all(
        manual_fh1["operational_definition"],
        ("immediately upstream", "no global topological order", "simple"),
        "endpoint manual FH1",
    )
    registry_fh1 = _record_by_id(registry["endpoints"], "endpoint_id", FH1_ENDPOINT_ID)
    _assert_contains_all(
        registry_fh1["definition"],
        ("upstream spillback influence graph", "cycles", "simple"),
        "estimand registry FH1",
    )


def test_incident_aware_fh2_has_one_available_at_plus_tau0_clock_and_no_backfill(
    candidates: dict[str, Any], registry: dict[str, Any]
) -> None:
    fh2 = _record_by_id(registry["estimands"], "estimand_id", "EST-FH2-INVERSE")
    incident_task = fh2["task_definitions"]["incident_aware_prognosis"]
    declared_incident_clocks = {
        fh2["prediction_issue_time"],
        incident_task["clock"],
        candidates["candidate_s_core_information_regime"]["clock"],
    }
    assert declared_incident_clocks == {FH2_CLOCK}, (
        "incident-aware FH2 must have one canonical first-record available_at+tau0 clock"
    )
    _assert_contains_all(
        FH2_CLOCK,
        ("first", "qualifying", "location", "record", "available at", "tau0"),
        "incident-aware FH2 clock",
    )
    sensor_clock = fh2["task_definitions"]["sensor_only_detection_localisation"]["clock"]
    assert sensor_clock != FH2_CLOCK, "sensor-only support cannot redefine the FH2 clock"

    clocks = candidates["candidate_clocks"]
    assert clocks["location_granularity_backfill_from_later_revision_allowed"] is False
    candidate_location_rule = _canonical_phrase(clocks["location_resolution_rule"])
    registry_location_rule = _canonical_phrase(incident_task["location_resolution_rule"])
    for rule, context in (
        (candidate_location_rule, "candidate location rule"),
        (registry_location_rule, "registry location rule"),
    ):
        assert "later" in rule, f"{context} must address later revisions"
        assert "available at" in rule, f"{context} must preserve version availability"
        assert "cannot be backdated" in rule, f"{context} must prohibit retrospective backfill"


def test_primary_event_population_and_landmark_risk_set_are_consistent(
    candidates: dict[str, Any],
    freeze: dict[str, Any],
    manual: dict[str, Any],
    registry: dict[str, Any],
    sampling: dict[str, Any],
) -> None:
    expected = "unplanned_abrupt_localized_supply_loss"
    assert freeze["design_freeze"]["primary_event_class"] == expected
    assert sampling["primary_population"]["event_class"] == expected
    planned = sampling["separate_populations"]["planned_works_or_closures"]
    assert planned["may_enter_primary_fh1_fh2_population"] is False
    assert (
        registry["global_rules"]["planned_events_cannot_enter_unplanned_event_primary_population"]
        is True
    )

    binary = candidates["candidate_binary_endpoint"]
    _assert_contains_all(
        binary["eligible_risk_set"],
        ("independently eligible", "not already met", "prediction issue time"),
        "candidate FH1 landmark risk set",
    )
    manual_fh1 = _record_by_id(manual["endpoints"], "endpoint_id", FH1_ENDPOINT_ID)
    _assert_contains_all(
        manual_fh1["operational_definition"],
        ("independently eligible", "not already met", "prediction issue time"),
        "manual FH1 landmark risk set",
    )
    fh1 = _record_by_id(registry["estimands"], "estimand_id", "EST-FH1-PRED")
    _assert_contains_all(
        fh1["target_population"],
        ("unplanned", "issue time", "not yet cascade positive", "cannot redefine"),
        "FH1 estimand target population",
    )


def test_v22_root_docs_keep_fh2_and_replication_scales_candidate_scoped() -> None:
    plan = (ROOT / PLAN_PATH).read_text(encoding="utf-8")
    sop = (ROOT / SOP_PATH).read_text(encoding="utf-8")

    assert "当前未冻结的候选主 proper score" in plan
    assert "候选主效应尺度为" in plan
    assert "主效应尺度固定为" not in plan
    assert "当前候选规则要求" in sop
    assert "须由最终 SAP 与独立统计审查在结果前冻结" in sop
    assert "unplanned_abrupt_localized_supply_loss" in sop
    assert "`PRESENT`、`ABSENT`、`UNKNOWN` 三态" in sop
    assert "只有 `ABSENT` 在其他前瞻资格条件同时满足时进入 prospective 主风险集" in sop
    assert "不得用 issue time 后信息或随访端点裁决回填" in sop
    assert "Brier skill" not in plan
    assert "Brier skill" not in sop
    assert "candidate-minus-comparator Brier 差" in plan
    assert "candidate-minus-comparator Brier 差" in sop


def test_eligibility_unknown_and_endpoint_unknown_are_distinct_and_never_binary(
    candidates: dict[str, Any], manual: dict[str, Any], sap: dict[str, Any]
) -> None:
    binary = candidates["candidate_binary_endpoint"]
    unknown = binary["missing_or_conflicting_evidence"]
    assert set(unknown) >= {"eligibility_unknown", "endpoint_unknown"}
    assert unknown["eligibility_unknown"] != unknown["endpoint_unknown"]
    _assert_contains_all(
        unknown["eligibility_unknown"],
        ("screened event manifest", "do not place", "eligible primary risk set"),
        "eligibility UNKNOWN rule",
    )
    _assert_contains_all(
        unknown["endpoint_unknown"],
        ("otherwise eligible", "never encode unknown as zero or one", "never silently delete"),
        "endpoint UNKNOWN rule",
    )
    assert binary["event_eligibility_conditioned_on_endpoint_positive"] is False

    manual_fh1 = _record_by_id(manual["endpoints"], "endpoint_id", FH1_ENDPOINT_ID)
    assert manual_fh1["eligibility_unknown_policy"] != manual_fh1["ambiguous_case_policy"]
    _assert_contains_all(
        manual_fh1["ambiguous_case_policy"],
        ("unknown", "never encode unknown as zero or one", "silent exclusion"),
        "endpoint manual outcome-UNKNOWN rule",
    )
    _assert_contains_all(
        sap["missingness"]["primary_strategy"],
        ("eligibility uncertainty", "endpoint outcome uncertainty", "never coerce unknown"),
        "SAP UNKNOWN rule",
    )


def test_all_candidate_endpoint_foreign_keys_are_registered(
    candidates: dict[str, Any], registry: dict[str, Any]
) -> None:
    registered = {
        endpoint["endpoint_id"]
        for endpoint in registry["endpoints"]
        if isinstance(endpoint, dict) and isinstance(endpoint.get("endpoint_id"), str)
    }
    candidate_foreign_keys = {
        candidates["candidate_binary_endpoint"]["endpoint_id"],
        candidates["candidate_measurement_estimand"]["endpoint_id"],
        candidates["candidate_continuous_endpoint"]["endpoint_id"],
    }
    assert candidate_foreign_keys == {FH1_ENDPOINT_ID, FH2_ENDPOINT_ID, FH3_ENDPOINT_ID}
    assert candidate_foreign_keys <= registered
    assert candidates["candidate_primary_task"]["registered_endpoint_id"] == FH1_ENDPOINT_ID


def test_fh2_weights_are_identical_exact_rational_mappings_summing_to_one(
    candidates: dict[str, Any], registry: dict[str, Any], sap: dict[str, Any]
) -> None:
    registry_fh2 = _record_by_id(registry["endpoints"], "endpoint_id", FH2_ENDPOINT_ID)
    weight_sets = (
        _rational_weights(
            candidates["candidate_measurement_estimand"]["candidate_semantic_block_weights"],
            "candidate FH2 weights",
        ),
        _rational_weights(registry_fh2["component_weights"], "registry FH2 weights"),
        _rational_weights(
            sap["joint_inverse_primary_score"]["state_event_recovery_component_weights"],
            "SAP FH2 weights",
        ),
    )
    assert weight_sets[0] == weight_sets[1] == weight_sets[2]


def test_typed_fh2_and_fh3_evidence_adapters_are_linked_but_non_authorizing(
    inference: dict[str, Any],
    sap: dict[str, Any],
) -> None:
    fh2 = inference["claim_specific_inference"]["FH2"]
    assert fh2["typed_evidence_adapter"] == ("fh2_typed_evidence_relative_crps_diagnostic")
    assert fh2["typed_evidence_adapter_derives_collapsed_arrays_from_bound_records"] is True
    assert (
        fh2["typed_evidence_adapter_requires_exact_three_component_blocks_and_one_third_weights"]
        is True
    )
    assert fh2["typed_evidence_adapter_authorizes_confirmatory_inference"] is False
    assert (
        sap["joint_inverse_primary_score"]["typed_evidence_adapter"]
        == (fh2["typed_evidence_adapter"])
    )

    fh3 = inference["claim_specific_inference"]["FH3"]
    assert fh3["typed_evidence_diagnostic_adapter"] == (
        "fh3_typed_evidence_conditional_cluster_binomial_reference"
    )
    assert (
        fh3[
            "typed_adapter_recomputes_conditional_iid_common_p_cluster_binomial_reference_from_bound_records"
        ]
        is True
    )
    assert fh3["typed_adapter_uses_iid_cluster_binomial_reference"] is True
    assert fh3["typed_adapter_uses_iid_opportunity_level_rule_of_three"] is False
    assert fh3["typed_adapter_verifies_between_cluster_independence"] is False
    assert fh3["typed_adapter_verifies_common_cluster_event_probability"] is False
    assert fh3["typed_adapter_verifies_target_population_sampling_or_transport"] is False
    assert fh3["typed_adapter_verifies_correlation_structure"] is False
    assert fh3["typed_adapter_establishes_population_risk_upper_bound"] is False
    assert fh3["typed_adapter_authorizes_risk_threshold_decision"] is False
    assert fh3["typed_adapter_verifies_policy_freeze_chronology"] is False
    assert fh3["typed_adapter_verifies_itt_or_soft_harm_source_evidence"] is False
    assert fh3["typed_adapter_authorizes_confirmatory_inference"] is False
    sap_risk = sap["hard_safety_gate"]["target_operational_distribution"]
    assert (
        sap_risk["implemented_typed_evidence_diagnostic"]
        == (fh3["typed_evidence_diagnostic_adapter"])
    )
    assert sap_risk["implemented_diagnostic_validates_freeze_chronology"] is False
    assert sap_risk["implemented_reference_model_assumptions_verified"] is False
    assert sap_risk["implemented_reference_establishes_population_risk_upper_bound"] is False
    assert sap_risk["implemented_reference_authorizes_risk_threshold_decision"] is False
    assert sap_risk["implemented_diagnostic_authorizes_confirmatory_inference"] is False


def test_fh3_governance_and_reproducibility_text_do_not_overclaim_the_reference() -> None:
    paths = (
        ROOT / INFERENCE_PATH,
        ROOT / SAP_PATH,
        ROOT / "docs/reproducibility/paired_cluster_inference_v0.1.md",
        ROOT / "docs/audits/p0_scientific_freeze_synthesis_2026-08-29.md",
    )
    forbidden = (
        "fh3_typed_evidence_cluster_risk_diagnostic",
        "CLUSTER_LEVEL_ONE_SIDED_EXACT_CLOPPER_PEARSON_DIAGNOSTIC",
        "conservative software diagnostic",
        "cluster-level exact one-sided risk bound",
    )
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert all(term not in text for term in forbidden)


def test_marginal_crps_does_not_authorize_joint_dependence(
    candidates: dict[str, Any],
    manual: dict[str, Any],
    registry: dict[str, Any],
    sap: dict[str, Any],
) -> None:
    candidate = candidates["candidate_measurement_estimand"]
    assert "marginal crps" in _canonical_phrase(candidate["primary_score"])
    assert candidate["joint_posterior_dependence_identified_by_marginal_crps"] is False
    assert (
        candidate["joint_dependence_claim_requires_separately_frozen_multivariate_proper_score"]
        is True
    )

    manual_fh2 = _record_by_id(manual["endpoints"], "endpoint_id", FH2_ENDPOINT_ID)
    assert "marginal crps" in _canonical_phrase(manual_fh2["primary_score_scope"])
    assert manual_fh2["joint_posterior_dependence_identified_by_primary_score"] is False

    registry_fh2_endpoint = _record_by_id(registry["endpoints"], "endpoint_id", FH2_ENDPOINT_ID)
    registry_fh2_estimand = _record_by_id(registry["estimands"], "estimand_id", "EST-FH2-INVERSE")
    assert "marginal" in registry_fh2_endpoint["type"]
    assert "marginal crps" in _canonical_phrase(registry_fh2_estimand["primary_score"])
    assert registry_fh2_endpoint["joint_posterior_dependence_identified_by_primary_score"] is False

    sap_score = sap["joint_inverse_primary_score"]
    assert "marginal crps" in _canonical_phrase(sap_score["score"])
    assert sap_score["joint_posterior_dependence_identified_by_primary_score"] is False
    assert (
        sap_score["joint_dependence_claim_requires_separately_frozen_multivariate_proper_score"]
        is True
    )


def test_fh2_relative_effect_scale_is_consistent_after_parent_cluster_collapse(
    candidates: dict[str, Any], registry: dict[str, Any], sap: dict[str, Any]
) -> None:
    fh2 = _record_by_id(registry["estimands"], "estimand_id", "EST-FH2-INVERSE")
    scales = {
        _canonical_effect_scale(
            candidates["candidate_measurement_estimand"]["primary_effect_scale_candidate"]
        ),
        _canonical_effect_scale(fh2["summary_measure"]),
        _canonical_effect_scale(sap["joint_inverse_primary_score"]["primary_effect_scale"]),
    }
    assert scales == {FH2_EFFECT_SCALE}
    assert fh2["direction_of_benefit"] == "positive"
    assert fh2["sampling_unit"] == "parent_event_cluster"
    assert fh2["parent_event_cluster_collapse_before_analysis"] is True
    _assert_contains_all(
        fh2["within_scientific_unit_collapse"],
        (
            "interval level scores",
            "algorithmic repeats",
            "parent event cluster",
            "before cross cluster",
        ),
        "FH2 within-parent-event collapse",
    )
    sap_score = sap["joint_inverse_primary_score"]
    assert sap_score["aggregation_unit"] == "parent_event_cluster"
    assert "parent event cluster" in _canonical_phrase(sap_score["scientific_inference_unit"])
    assert sap_score["longer_events_receive_more_scientific_weight"] is False


def test_fh1_hypotheses_partition_the_effect_axis_at_negative_mie(
    registry: dict[str, Any],
) -> None:
    fh1_test = _record_by_id(registry["primary_tests"], "test_id", "TEST-FH1-PRED")
    assert fh1_test["null_hypothesis"] == (
        "candidate_Brier_minus_comparator_Brier_greater_than_or_equal_to_negative_MIE"
    )
    assert fh1_test["alternative_hypothesis"] == (
        "candidate_Brier_minus_comparator_Brier_less_than_negative_MIE"
    )


def test_fh1_sign_mapping_tristate_and_missing_outcomes_remain_fail_closed(
    candidates: dict[str, Any],
    inference: dict[str, Any],
    registry: dict[str, Any],
    sap: dict[str, Any],
) -> None:
    fh1 = _record_by_id(registry["estimands"], "estimand_id", "EST-FH1-PRED")
    assert fh1["summary_measure"].endswith("candidate_minus_comparator")
    assert fh1["direction_of_benefit"] == "negative"
    assert fh1["internal_implementation_effect"] == "comparator_Brier_minus_candidate_Brier"
    assert fh1["manuscript_to_internal_mapping"] == (
        "internal_effect_equals_negative_manuscript_effect"
    )
    assert fh1["silent_effect_sign_reversal_allowed"] is False

    binary = candidates["candidate_binary_endpoint"]
    assert binary["issue_time_cascade_state_values"] == ["PRESENT", "ABSENT", "UNKNOWN"]
    actions = binary["issue_time_cascade_state_risk_set_action"]
    assert actions["PRESENT"].startswith("EXCLUDE_")
    assert actions["ABSENT"].startswith("ADMIT_IF_")
    assert actions["UNKNOWN"].startswith("UNRESOLVED_FAIL_CLOSED")
    assert binary["later_endpoint_adjudication_may_change_issue_time_state_or_risk_set"] is False

    assert (
        binary["missing_or_conflicting_evidence"]["current_primary_strategy"]
        == "UNRESOLVED_FAIL_CLOSED"
    )
    assert sap["missingness"]["binary_endpoint_unknown_primary_strategy"].startswith("TBD_")
    assert fh1["endpoint_unknown_primary_strategy"].startswith("TBD_")
    assert inference["confirmatory_readiness"]["authorized"] is False


def test_fh2_population_ratio_and_finite_cluster_method_remain_draft(
    candidates: dict[str, Any],
    inference: dict[str, Any],
    registry: dict[str, Any],
    sap: dict[str, Any],
) -> None:
    fh2 = _record_by_id(registry["estimands"], "estimand_id", "EST-FH2-INVERSE")
    _assert_contains_all(
        fh2["target_population"],
        (
            "pre-registered sparse asynchronous sensor intervals",
            "independently eligible parent event clusters",
            "unplanned abrupt localized supply-loss events",
            "draft candidates to be frozen before outcome access",
        ),
        "FH2 target population",
    )
    assert fh2["planned_event_role"] == "SUPPORTIVE_ONLY_NOT_PRIMARY"
    assert fh2["primary_score_status"] == "DRAFT_CANDIDATE_NOT_FROZEN"
    _assert_contains_all(
        candidates["candidate_measurement_estimand"]["primary_score"],
        ("candidate", "marginal CRPS", "not frozen"),
        "candidate FH2 score",
    )
    sap_score = sap["joint_inverse_primary_score"]
    assert sap_score["dedicated_estimator_implementation"] == (
        "fh2_equal_parent_cluster_relative_crps_diagnostic"
    )
    assert sap_score["paired_event_interval_mean_difference_is_primary_estimator"] is False
    assert sap_score["confirmatory_finite_cluster_ratio_method"].startswith("TBD_")
    assert sap_score["confirmatory_authorized"] is False
    contract = inference["claim_specific_inference"]["FH2"]
    assert contract["draft_delta_reference_authorizes_few_cluster_confirmatory_inference"] is False
    assert contract["denominator_separation_threshold"].startswith("TBD_")


def test_fh3_endpoint_is_raw_and_uses_preassignment_or_exogenous_demand(
    candidates: dict[str, Any], manual: dict[str, Any], registry: dict[str, Any]
) -> None:
    candidate = candidates["candidate_continuous_endpoint"]
    assert candidate["treatment_or_control_contrast_inside_endpoint"] is False
    assert candidate["matched_or_randomized_control_trajectory_subtracted_inside_endpoint"] is False
    assert (
        candidate["post_assignment_entered_or_completed_vehicle_count_allowed_as_denominator"]
        is False
    )
    _assert_contains_all(
        candidate["denominator_candidate"],
        ("preassigned demand", "externally measured", "before policy assignment", "unaffected"),
        "candidate FH3 denominator",
    )

    manual_fh3 = _record_by_id(manual["endpoints"], "endpoint_id", FH3_ENDPOINT_ID)
    registry_fh3 = _record_by_id(registry["endpoints"], "endpoint_id", FH3_ENDPOINT_ID)
    for endpoint, context in ((manual_fh3, "manual FH3"), (registry_fh3, "registry FH3")):
        assert (
            endpoint["post_assignment_entered_or_completed_count_allowed_as_denominator"] is False
        )
        definition = _canonical_phrase(
            endpoint.get("operational_definition", endpoint.get("definition"))
        )
        assert "unaffected by the assigned" in definition, f"{context} denominator is endogenous"
        assert (
            "not in this endpoint" in definition
            or "endpoint contains no treatment control subtraction" in definition
        ), f"{context} improperly embeds the treatment-control contrast"


def test_hard_safety_veto_sets_match_and_worst_score_cannot_replace_them(
    candidates: dict[str, Any],
    inference: dict[str, Any],
    manual: dict[str, Any],
    registry: dict[str, Any],
    sap: dict[str, Any],
) -> None:
    manual_fh3 = _record_by_id(manual["endpoints"], "endpoint_id", FH3_ENDPOINT_ID)
    registry_fh3 = _record_by_id(registry["endpoints"], "endpoint_id", FH3_ENDPOINT_ID)
    veto_lists = (
        candidates["safety_principles"]["zero_tolerance_hard_violations"],
        manual_fh3["hard_safety_veto_endpoints"],
        registry_fh3["hard_safety_veto_endpoints"],
        sap["hard_safety_gate"]["endpoints"],
    )
    for vetoes in veto_lists:
        assert isinstance(vetoes, list)
        assert len(vetoes) == len(set(vetoes)), "hard-safety vetoes cannot be duplicated"
        assert set(vetoes) == EXPECTED_HARD_SAFETY_VETOES

    assert "severe_queue_or_equity_harm" not in EXPECTED_HARD_SAFETY_VETOES
    assert (
        candidates["safety_principles"][
            "hard_safety_violation_may_be_replaced_by_failed_run_worst_score"
        ]
        is False
    )
    assert manual_fh3["hard_safety_violation_may_be_replaced_by_failed_run_worst_score"] is False
    assert registry_fh3["hard_safety_violation_may_be_replaced_by_failed_run_worst_score"] is False
    assert (
        sap["hard_safety_gate"]["failed_run_worst_score_may_replace_hard_safety_accounting"]
        is False
    )
    components = sap["hard_safety_gate"]["fh3_conjunctive_components"]
    assert (
        components
        == inference["claim_specific_inference"]["FH3"]["required_conjunctive_components"]
    )
    assert len(components) == 5
    operational = sap["hard_safety_gate"]["target_operational_distribution"]
    assert operational["maximum_acceptable_risk_p_max"].startswith("TBD_")
    assert operational["exposure_unit_and_denominator"].startswith("TBD_")
    assert operational["correlation_structure"].startswith("TBD_")
    assert operational["cluster_aware_one_sided_confidence_method"].startswith("TBD_")
    assert operational["iid_bernoulli_rule_of_three_allowed_under_cluster_dependence"] is False
    assert sap["hard_safety_gate"]["confirmatory_authorized"] is False


def test_nonfrozen_scientific_candidates_are_not_gate_resolved(
    candidates: dict[str, Any], readiness: dict[str, Any]
) -> None:
    assert candidates["admission_boundary"]["freezes_project_protocol"] is False
    assert candidates["candidate_primary_task"]["frozen"] is False
    assert candidates["candidate_binary_endpoint"]["frozen"] is False
    assert candidates["candidate_measurement_estimand"]["frozen"] is False
    assert candidates["candidate_continuous_endpoint"]["frozen"] is False

    candidate_markers = (
        "incident aware",
        "task candidate",
        "endpoint semantics",
        "semantic block weights",
        "t0 semantics",
    )
    prohibited_status = re.compile(r"\b(?:selected|fixed|frozen|resolved)\b", re.IGNORECASE)
    for resolved_entry in readiness["resolved"]:
        text = _canonical_phrase(resolved_entry)
        if any(marker in text for marker in candidate_markers):
            assert prohibited_status.search(str(resolved_entry)) is None, (
                "a nonfrozen scientific candidate cannot be labelled selected, fixed, "
                "frozen, or resolved in the G0 resolved section"
            )

    draft_section = readiness["draft_candidates_not_gate_resolved"]
    assert isinstance(draft_section, list) and draft_section
    draft_text = _canonical_phrase(" ".join(str(item) for item in draft_section))
    assert "draft" in draft_text
    assert "independently frozen" in draft_text
    assert "neither" in draft_text or "not independently frozen" in draft_text
    assert "none is an endpoint or statistical signoff" in draft_text
