from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from ruamel.yaml import YAML

from scripts.validate_p0_scientific_semantics import (
    FILES,
    validate_p0_scientific_semantics,
)

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "validate_p0_scientific_semantics.py"


def _copy_bundle(tmp_path: Path) -> Path:
    root = tmp_path / "bundle"
    for relative in FILES.values():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    return root


def _load(path: Path) -> dict[str, Any]:
    parser = YAML(typ="safe")
    parser.allow_duplicate_keys = False
    value = parser.load(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _write(path: Path, value: dict[str, Any]) -> None:
    emitter = YAML()
    emitter.default_flow_style = False
    emitter.allow_unicode = True
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        emitter.dump(value, stream)


def _record(records: Any, key: str, value: str) -> dict[str, Any]:
    matches = [
        record for record in records if isinstance(record, dict) and record.get(key) == value
    ]
    assert len(matches) == 1
    return matches[0]


def _mutate(
    root: Path,
    document_name: str,
    mutation: Callable[[dict[str, Any]], None],
) -> None:
    path = root / FILES[document_name]
    value = _load(path)
    mutation(value)
    _write(path, value)


def _codes(result: dict[str, Any]) -> set[str]:
    errors = result["errors"]
    assert isinstance(errors, list)
    return {str(error["code"]) for error in errors}


def _assert_mutation_fails(
    tmp_path: Path,
    document_name: str,
    mutation: Callable[[dict[str, Any]], None],
    expected_code: str,
    expected_check: str,
) -> dict[str, Any]:
    root = _copy_bundle(tmp_path)
    _mutate(root, document_name, mutation)
    result = validate_p0_scientific_semantics(root)
    assert result["valid"] is False
    assert expected_code in _codes(result)
    assert result["checks"][expected_check] is False
    assert all(value is False for value in result["authorization_boundary"].values())
    return result


def test_clean_repository_is_internally_consistent_but_never_authorizing() -> None:
    first = validate_p0_scientific_semantics(ROOT)
    second = validate_p0_scientific_semantics(ROOT)

    assert first == second
    assert first["valid"] is True, json.dumps(first["errors"], indent=2)
    assert first["errors"] == []
    assert all(first["checks"].values())
    assert all(value is False for value in first["authorization_boundary"].values())
    assert first["meaning_of_valid"] == (
        "internal_draft_semantic_consistency_only_not_scientific_evidence_or_authority"
    )


def test_typed_diagnostic_adapter_authorization_or_method_drift_fails(tmp_path: Path) -> None:
    def fh2_authorization_mutation(document: dict[str, Any]) -> None:
        document["claim_specific_inference"]["FH2"][
            "typed_evidence_adapter_authorizes_confirmatory_inference"
        ] = True

    _assert_mutation_fails(
        tmp_path,
        "inference",
        fh2_authorization_mutation,
        "FH2_TYPED_EVIDENCE_ADAPTER_INVALID",
        "typed_diagnostic_evidence_adapters_fail_closed",
    )

    def fh3_method_mutation(document: dict[str, Any]) -> None:
        document["hard_safety_gate"]["target_operational_distribution"][
            "implemented_diagnostic_method"
        ] = "IID_RULE_OF_THREE"

    _assert_mutation_fails(
        tmp_path,
        "sap",
        fh3_method_mutation,
        "FH3_CONDITIONAL_BINOMIAL_REFERENCE_SAP_INVALID",
        "typed_diagnostic_evidence_adapters_fail_closed",
    )

    def fh3_population_bound_mutation(document: dict[str, Any]) -> None:
        document["claim_specific_inference"]["FH3"][
            "typed_adapter_establishes_population_risk_upper_bound"
        ] = True

    _assert_mutation_fails(
        tmp_path,
        "inference",
        fh3_population_bound_mutation,
        "FH3_CONDITIONAL_BINOMIAL_REFERENCE_MISREPRESENTED",
        "typed_diagnostic_evidence_adapters_fail_closed",
    )

    def fh3_threshold_authority_mutation(document: dict[str, Any]) -> None:
        document["hard_safety_gate"]["target_operational_distribution"][
            "implemented_reference_authorizes_risk_threshold_decision"
        ] = True

    _assert_mutation_fails(
        tmp_path,
        "sap",
        fh3_threshold_authority_mutation,
        "FH3_CONDITIONAL_BINOMIAL_REFERENCE_SAP_INVALID",
        "typed_diagnostic_evidence_adapters_fail_closed",
    )


@pytest.mark.parametrize(
    ("document_name", "path", "alias", "expected_code"),
    [
        (
            "inference",
            (
                "claim_specific_inference",
                "FH2",
                "typed_evidence_adapter_derives_collapsed_arrays_from_bound_records",
            ),
            1,
            "FH2_TYPED_EVIDENCE_ADAPTER_INVALID",
        ),
        (
            "inference",
            (
                "claim_specific_inference",
                "FH2",
                "typed_evidence_adapter_authorizes_confirmatory_inference",
            ),
            0,
            "FH2_TYPED_EVIDENCE_ADAPTER_INVALID",
        ),
        (
            "inference",
            (
                "claim_specific_inference",
                "FH3",
                "typed_adapter_recomputes_conditional_iid_common_p_cluster_binomial_reference_from_bound_records",
            ),
            1,
            "FH3_CONDITIONAL_BINOMIAL_REFERENCE_MISREPRESENTED",
        ),
        (
            "sap",
            (
                "hard_safety_gate",
                "target_operational_distribution",
                "implemented_reference_model_assumptions_verified",
            ),
            0,
            "FH3_CONDITIONAL_BINOMIAL_REFERENCE_SAP_INVALID",
        ),
    ],
)
def test_typed_diagnostic_adapter_rejects_integer_boolean_aliases(
    tmp_path: Path,
    document_name: str,
    path: tuple[str, ...],
    alias: int,
    expected_code: str,
) -> None:
    def mutation(document: dict[str, Any]) -> None:
        target: dict[str, Any] = document
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = alias

    _assert_mutation_fails(
        tmp_path,
        document_name,
        mutation,
        expected_code,
        "typed_diagnostic_evidence_adapters_fail_closed",
    )


def test_candidate_endpoint_foreign_key_mutation_fails(tmp_path: Path) -> None:
    def mutation(document: dict[str, Any]) -> None:
        document["candidate_continuous_endpoint"]["endpoint_id"] = "END-NOT-REGISTERED"

    _assert_mutation_fails(
        tmp_path,
        "candidates",
        mutation,
        "CANDIDATE_ENDPOINT_FK_MISSING",
        "candidate_endpoint_foreign_keys",
    )


def test_incident_clock_or_late_revision_backfill_mutations_fail(tmp_path: Path) -> None:
    def clock_mutation(document: dict[str, Any]) -> None:
        fh2 = _record(document["estimands"], "estimand_id", "EST-FH2-INVERSE")
        fh2["task_definitions"]["incident_aware_prognosis"]["clock"] = (
            "retrospective_physical_onset_plus_tau0"
        )

    _assert_mutation_fails(
        tmp_path,
        "registry",
        clock_mutation,
        "INCIDENT_CLOCK_NOT_UNIQUE_OR_CANONICAL",
        "incident_aware_clock_and_revision_boundary",
    )

    def revision_mutation(document: dict[str, Any]) -> None:
        document["candidate_clocks"][
            "location_granularity_backfill_from_later_revision_allowed"
        ] = True

    _assert_mutation_fails(
        tmp_path,
        "candidates",
        revision_mutation,
        "LATE_LOCATION_BACKFILL_NOT_FORBIDDEN",
        "incident_aware_clock_and_revision_boundary",
    )


def test_primary_event_population_or_landmark_mutations_fail(tmp_path: Path) -> None:
    def population_mutation(document: dict[str, Any]) -> None:
        document["design_freeze"]["primary_event_class"] = "abrupt_localized_supply_loss"

    _assert_mutation_fails(
        tmp_path,
        "freeze",
        population_mutation,
        "PRIMARY_EVENT_CLASS_INCONSISTENT",
        "primary_event_population_and_landmark_risk_set",
    )

    def landmark_mutation(document: dict[str, Any]) -> None:
        document["candidate_binary_endpoint"]["eligible_risk_set"] = (
            "All independently eligible events, including prevalent cascades."
        )

    _assert_mutation_fails(
        tmp_path,
        "candidates",
        landmark_mutation,
        "FH1_LANDMARK_RISK_SET_INVALID",
        "primary_event_population_and_landmark_risk_set",
    )


def test_fh1_global_topological_or_acyclic_dependency_fails(tmp_path: Path) -> None:
    def mutation(document: dict[str, Any]) -> None:
        graph = document["candidate_binary_endpoint"]["propagation_graph_rule_candidate"]
        graph["cycle_rule"] = (
            "Cycles are forbidden; the road network must be acyclic and requires "
            "global topological order."
        )

    result = _assert_mutation_fails(
        tmp_path,
        "candidates",
        mutation,
        "FH1_GLOBAL_TOPOLOGY_DEPENDENCE_FORBIDDEN",
        "fh1_upstream_cycle_safe_propagation",
    )
    assert "FH1_PROPAGATION_SEMANTICS_INCOMPLETE" in _codes(result)


def test_eligibility_and_endpoint_unknown_collapse_or_binary_encoding_fails(
    tmp_path: Path,
) -> None:
    def mutation(document: dict[str, Any]) -> None:
        missing = document["candidate_binary_endpoint"]["missing_or_conflicting_evidence"]
        missing["endpoint_unknown"] = missing["eligibility_unknown"]

    result = _assert_mutation_fails(
        tmp_path,
        "candidates",
        mutation,
        "ELIGIBILITY_AND_ENDPOINT_UNKNOWN_NOT_SEPARATE",
        "unknown_state_separation",
    )
    assert "ENDPOINT_UNKNOWN_POLICY_INVALID" in _codes(result)


@pytest.mark.parametrize(
    ("mutation", "expected_code"),
    [
        (
            lambda document: document["candidate_measurement_estimand"][
                "candidate_semantic_block_weights"
            ].__setitem__(
                "traffic_state",
                document["candidate_measurement_estimand"]["candidate_semantic_block_weights"].pop(
                    "network_state"
                ),
            ),
            "FH2_WEIGHT_KEYS_INVALID",
        ),
        (
            lambda document: document["candidate_measurement_estimand"][
                "candidate_semantic_block_weights"
            ]["network_state"].__setitem__("denominator", 0),
            "FH2_WEIGHT_RATIONAL_INVALID",
        ),
        (
            lambda document: document["candidate_measurement_estimand"][
                "candidate_semantic_block_weights"
            ]["network_state"].__setitem__("numerator", 2),
            "FH2_WEIGHTS_DO_NOT_SUM_TO_ONE",
        ),
    ],
    ids=("keys", "positive_integer_denominator", "exact_sum"),
)
def test_fh2_rational_weight_mutations_fail(
    tmp_path: Path,
    mutation: Callable[[dict[str, Any]], None],
    expected_code: str,
) -> None:
    _assert_mutation_fails(
        tmp_path,
        "candidates",
        mutation,
        expected_code,
        "fh2_exact_rational_weights",
    )


def test_marginal_crps_cannot_authorize_joint_dependence(tmp_path: Path) -> None:
    def mutation(document: dict[str, Any]) -> None:
        document["joint_inverse_primary_score"][
            "joint_posterior_dependence_identified_by_primary_score"
        ] = True

    _assert_mutation_fails(
        tmp_path,
        "sap",
        mutation,
        "MARGINAL_CRPS_JOINT_DEPENDENCE_CLAIM_FORBIDDEN",
        "marginal_crps_claim_boundary",
    )


def test_fh2_effect_scale_and_parent_cluster_collapse_mutations_fail(
    tmp_path: Path,
) -> None:
    def scale_mutation(document: dict[str, Any]) -> None:
        document["candidate_measurement_estimand"]["primary_effect_scale_candidate"] = (
            "absolute_candidate_minus_comparator_CRPS"
        )

    _assert_mutation_fails(
        tmp_path,
        "candidates",
        scale_mutation,
        "FH2_RELATIVE_EFFECT_SCALE_INCONSISTENT",
        "fh2_effect_scale_and_cluster_collapse",
    )

    def collapse_mutation(document: dict[str, Any]) -> None:
        fh2 = _record(document["estimands"], "estimand_id", "EST-FH2-INVERSE")
        fh2["parent_event_cluster_collapse_before_analysis"] = False

    _assert_mutation_fails(
        tmp_path,
        "registry",
        collapse_mutation,
        "FH2_PARENT_CLUSTER_COLLAPSE_INCONSISTENT",
        "fh2_effect_scale_and_cluster_collapse",
    )


def test_fh1_negative_mie_partition_mutation_fails(tmp_path: Path) -> None:
    def mutation(document: dict[str, Any]) -> None:
        fh1 = _record(document["primary_tests"], "test_id", "TEST-FH1-PRED")
        fh1["alternative_hypothesis"] = "candidate_Brier_minus_comparator_Brier_less_than_zero"

    _assert_mutation_fails(
        tmp_path,
        "registry",
        mutation,
        "FH1_NEGATIVE_MIE_PARTITION_INVALID",
        "fh1_hypothesis_partition",
    )


def test_fh1_effect_sign_mapping_mutation_fails(tmp_path: Path) -> None:
    def mutation(document: dict[str, Any]) -> None:
        document["effect_orientation"]["FH1_internal_direction_normalized_effect"] = (
            "candidate_Brier_minus_comparator_Brier"
        )

    _assert_mutation_fails(
        tmp_path,
        "inference",
        mutation,
        "FH1_EFFECT_SIGN_MAPPING_INVALID",
        "fh1_effect_sign_mapping",
    )


def test_fh1_issue_time_tristate_and_late_backfill_mutations_fail(tmp_path: Path) -> None:
    def admission_mutation(document: dict[str, Any]) -> None:
        document["candidate_binary_endpoint"]["issue_time_cascade_state_risk_set_action"][
            "UNKNOWN"
        ] = "ADMIT_IF_ENDPOINT_LATER_NEGATIVE"

    _assert_mutation_fails(
        tmp_path,
        "candidates",
        admission_mutation,
        "FH1_ISSUE_TIME_TRISTATE_INVALID",
        "fh1_issue_time_cascade_tristate",
    )

    def backfill_mutation(document: dict[str, Any]) -> None:
        document["fh1_landmark_risk_set"][
            "later_endpoint_backfill_may_change_state_or_membership"
        ] = True

    _assert_mutation_fails(
        tmp_path,
        "sap",
        backfill_mutation,
        "FH1_LATE_ENDPOINT_BACKFILL_CHANGES_RISK_SET",
        "fh1_issue_time_cascade_tristate",
    )


@pytest.mark.parametrize(
    ("document_name", "mutation"),
    [
        (
            "candidates",
            lambda document: document["candidate_binary_endpoint"][
                "missing_or_conflicting_evidence"
            ].__setitem__("current_primary_strategy", "COMPLETE_CASE_PRIMARY"),
        ),
        (
            "sap",
            lambda document: document["missingness"].__setitem__(
                "binary_endpoint_unknown_primary_strategy", "UNKNOWN_AS_ZERO"
            ),
        ),
        (
            "registry",
            lambda document: _record(
                document["estimands"], "estimand_id", "EST-FH1-PRED"
            ).__setitem__("endpoint_unknown_primary_strategy", "UNKNOWN_AS_ONE"),
        ),
    ],
    ids=("candidate_strategy", "sap_strategy", "registry_strategy"),
)
def test_fh1_missing_outcome_strategy_mutations_fail(
    tmp_path: Path,
    document_name: str,
    mutation: Callable[[dict[str, Any]], None],
) -> None:
    _assert_mutation_fails(
        tmp_path,
        document_name,
        mutation,
        "FH1_MISSING_OUTCOME_STRATEGY_NOT_FAIL_CLOSED",
        "fh1_missing_outcome_fail_closed",
    )


def test_fh2_ratio_formula_or_confirmatory_delta_mutations_fail(tmp_path: Path) -> None:
    def formula_mutation(document: dict[str, Any]) -> None:
        document["joint_inverse_primary_score"]["exact_estimator_formula"] = (
            "mean paired interval candidate minus comparator CRPS"
        )

    _assert_mutation_fails(
        tmp_path,
        "sap",
        formula_mutation,
        "FH2_RATIO_INFERENCE_CONTRACT_INVALID",
        "fh2_equal_parent_cluster_ratio_inference",
    )

    def method_mutation(document: dict[str, Any]) -> None:
        document["claim_specific_inference"]["FH2"]["confirmatory_finite_cluster_ratio_method"] = (
            "CR1_DELTA_STUDENT_T"
        )

    _assert_mutation_fails(
        tmp_path,
        "inference",
        method_mutation,
        "FH2_CONFIRMATORY_METHOD_NOT_FAIL_CLOSED",
        "fh2_equal_parent_cluster_ratio_inference",
    )


def test_fh2_primary_population_or_draft_score_mutations_fail(tmp_path: Path) -> None:
    def population_mutation(document: dict[str, Any]) -> None:
        fh2 = _record(document["estimands"], "estimand_id", "EST-FH2-INVERSE")
        fh2["target_population"] = "Frozen sparse intervals including planned events."

    _assert_mutation_fails(
        tmp_path,
        "registry",
        population_mutation,
        "FH2_TARGET_POPULATION_SCOPE_INVALID",
        "fh2_draft_population_and_score_scope",
    )

    def score_mutation(document: dict[str, Any]) -> None:
        document["candidate_measurement_estimand"]["primary_score"] = (
            "frozen weighted mean marginal CRPS"
        )

    _assert_mutation_fails(
        tmp_path,
        "candidates",
        score_mutation,
        "FH2_DRAFT_SCORE_MISREPRESENTED_AS_FROZEN",
        "fh2_draft_population_and_score_scope",
    )


def test_fh3_conjunction_operational_risk_and_stress_mutations_fail(tmp_path: Path) -> None:
    def component_mutation(document: dict[str, Any]) -> None:
        document["hard_safety_gate"]["fh3_conjunctive_components"].pop()

    _assert_mutation_fails(
        tmp_path,
        "sap",
        component_mutation,
        "FH3_CONJUNCTIVE_COMPONENTS_INVALID",
        "fh3_conjunctive_operational_safety",
    )

    def pmax_mutation(document: dict[str, Any]) -> None:
        document["hard_safety_gate"]["target_operational_distribution"][
            "maximum_acceptable_risk_p_max"
        ] = 0.01

    _assert_mutation_fails(
        tmp_path,
        "sap",
        pmax_mutation,
        "FH3_OPERATIONAL_RISK_INPUTS_NOT_TBD",
        "fh3_conjunctive_operational_safety",
    )

    def stress_mutation(document: dict[str, Any]) -> None:
        endpoint = _record(document["endpoints"], "endpoint_id", "END-FH3-DIRECT-OPERATIONS")
        endpoint["stress_suite_zero_violation_estimates_target_operational_event_probability"] = (
            True
        )

    _assert_mutation_fails(
        tmp_path,
        "manual",
        stress_mutation,
        "FH3_STRESS_SUITE_PROBABILITY_CLAIM_FORBIDDEN",
        "fh3_conjunctive_operational_safety",
    )

    def upstream_binding_mutation(document: dict[str, Any]) -> None:
        document["claim_specific_inference"]["FH3"][
            "pure_function_boolean_or_numeric_inputs_verify_upstream_evidence_bindings"
        ] = True

    _assert_mutation_fails(
        tmp_path,
        "inference",
        upstream_binding_mutation,
        "FH3_DECISION_OR_AUTHORIZATION_NOT_FAIL_CLOSED",
        "fh3_conjunctive_operational_safety",
    )


def test_governed_authorization_source_mutations_are_visible_and_fail(tmp_path: Path) -> None:
    def freeze_mutation(document: dict[str, Any]) -> None:
        document["authorization"]["confirmatory_scientific_execution_authorized"] = True

    result = _assert_mutation_fails(
        tmp_path,
        "freeze",
        freeze_mutation,
        "PROJECT_FREEZE_AUTHORIZATION_NOT_FALSE",
        "authorization_sources_fail_closed",
    )
    assert (
        result["governed_authorization_state"]["project_freeze_authorization"][
            "confirmatory_scientific_execution_authorized"
        ]
        is True
    )

    def readiness_mutation(document: dict[str, Any]) -> None:
        document["confirmatory_runs_authorized"] = True
        document["g0_passed"] = True
        document["decision"] = "PASS"

    result = _assert_mutation_fails(
        tmp_path,
        "readiness",
        readiness_mutation,
        "READINESS_CONFIRMATORY_AUTHORIZATION_NOT_FALSE",
        "authorization_sources_fail_closed",
    )
    assert "READINESS_GATE_PASS_STATE_INVALID" in _codes(result)
    assert "READINESS_GATE_DECISION_IS_PASS" in _codes(result)
    assert result["governed_authorization_state"]["readiness_confirmatory_runs_authorized"] is True
    assert result["governed_authorization_state"]["readiness_decision"] == "PASS"


def test_fh2_formula_keyword_preserving_extra_operation_fails(tmp_path: Path) -> None:
    root = _copy_bundle(tmp_path)

    def registry_mutation(document: dict[str, Any]) -> None:
        fh2 = _record(document["estimands"], "estimand_id", "EST-FH2-INVERSE")
        fh2["exact_estimator_formula"] += "_then_add_one"

    def sap_mutation(document: dict[str, Any]) -> None:
        document["joint_inverse_primary_score"]["exact_estimator_formula"] += "_then_add_one"

    def inference_mutation(document: dict[str, Any]) -> None:
        document["claim_specific_inference"]["FH2"]["estimator"] += "_then_add_one"

    _mutate(root, "registry", registry_mutation)
    _mutate(root, "sap", sap_mutation)
    _mutate(root, "inference", inference_mutation)
    result = validate_p0_scientific_semantics(root)
    assert result["valid"] is False
    assert "FH2_RATIO_INFERENCE_CONTRACT_INVALID" in _codes(result)
    assert result["checks"]["fh2_equal_parent_cluster_ratio_inference"] is False


@pytest.mark.parametrize(
    ("field", "suffix"),
    [
        ("null_hypothesis", "_AND_mean_difference_is_nonzero"),
        ("alternative_hypothesis", "_OR_paired_mean_difference_passes"),
    ],
)
def test_fh2_hypothesis_keyword_preserving_logic_bypass_fails(
    tmp_path: Path, field: str, suffix: str
) -> None:
    def mutation(document: dict[str, Any]) -> None:
        test = _record(document["primary_tests"], "test_id", "TEST-FH2-INVERSE")
        test[field] += suffix

    _assert_mutation_fails(
        tmp_path,
        "registry",
        mutation,
        "FH2_PRIMARY_HYPOTHESES_NOT_EXACT_CONJUNCTION",
        "fh2_equal_parent_cluster_ratio_inference",
    )


def test_fh3_alternative_keyword_preserving_or_bypass_fails(tmp_path: Path) -> None:
    def mutation(document: dict[str, Any]) -> None:
        test = _record(document["primary_tests"], "test_id", "TEST-FH3-ITT")
        test["alternative_hypothesis"] += "_OR_ITT_benefit_alone"

    _assert_mutation_fails(
        tmp_path,
        "registry",
        mutation,
        "FH3_PRIMARY_TEST_NOT_FULL_CONJUNCTION",
        "fh3_conjunctive_operational_safety",
    )

    def null_mutation(document: dict[str, Any]) -> None:
        test = _record(document["primary_tests"], "test_id", "TEST-FH3-ITT")
        test["null_hypothesis"] += "_AND_extra_condition"

    _assert_mutation_fails(
        tmp_path,
        "registry",
        null_mutation,
        "FH3_PRIMARY_TEST_NOT_FULL_CONJUNCTION",
        "fh3_conjunctive_operational_safety",
    )


def test_fh3_contract_cannot_drift_back_to_an_authoritative_decision_name(
    tmp_path: Path,
) -> None:
    def mutation(document: dict[str, Any]) -> None:
        document["claim_specific_inference"]["FH3"]["implementation"] = (
            "fh3_conjunctive_traffic_control_decision"
        )

    _assert_mutation_fails(
        tmp_path,
        "inference",
        mutation,
        "FH3_RAW_INPUT_PRIMITIVE_IDENTITY_INVALID",
        "fh3_conjunctive_operational_safety",
    )


def test_fh3_embedded_contrast_or_postassignment_denominator_fails(
    tmp_path: Path,
) -> None:
    def mutation(document: dict[str, Any]) -> None:
        endpoint = document["candidate_continuous_endpoint"]
        endpoint["treatment_or_control_contrast_inside_endpoint"] = True
        endpoint["post_assignment_entered_or_completed_vehicle_count_allowed_as_denominator"] = True

    _assert_mutation_fails(
        tmp_path,
        "candidates",
        mutation,
        "FH3_ENDPOINT_OR_DENOMINATOR_ENDOGENOUS",
        "fh3_raw_endpoint_and_preassignment_denominator",
    )


def test_hard_veto_set_drift_or_worst_score_substitution_fails(tmp_path: Path) -> None:
    def set_mutation(document: dict[str, Any]) -> None:
        document["hard_safety_gate"]["endpoints"].pop()

    result = _assert_mutation_fails(
        tmp_path,
        "sap",
        set_mutation,
        "HARD_SAFETY_VETO_SET_INVALID",
        "hard_safety_veto_identity",
    )
    assert "HARD_SAFETY_VETO_SETS_DIFFER" in _codes(result)

    def substitution_mutation(document: dict[str, Any]) -> None:
        document["hard_safety_gate"][
            "failed_run_worst_score_may_replace_hard_safety_accounting"
        ] = True

    _assert_mutation_fails(
        tmp_path,
        "sap",
        substitution_mutation,
        "HARD_SAFETY_CANNOT_BE_REPLACED_OR_OFFSET",
        "hard_safety_veto_identity",
    )


def test_draft_candidate_in_g0_resolved_fails(tmp_path: Path) -> None:
    def mutation(document: dict[str, Any]) -> None:
        document["resolved"].append("INCIDENT_AWARE_SPILLBACK_PROGNOSIS candidate is now resolved")

    _assert_mutation_fails(
        tmp_path,
        "readiness",
        mutation,
        "DRAFT_CANDIDATE_APPEARS_GATE_RESOLVED",
        "draft_candidates_not_gate_resolved",
    )


def test_missing_input_fails_closed(tmp_path: Path) -> None:
    root = _copy_bundle(tmp_path)
    (root / FILES["manual"]).unlink()
    result = validate_p0_scientific_semantics(root)
    assert result["valid"] is False
    assert "INPUT_FILE_MISSING" in _codes(result)


def test_cli_emits_deterministic_json_and_strict_mode_exits_one(
    tmp_path: Path,
) -> None:
    root = _copy_bundle(tmp_path)

    def mutation(document: dict[str, Any]) -> None:
        fh1 = _record(document["primary_tests"], "test_id", "TEST-FH1-PRED")
        fh1["null_hypothesis"] = "candidate_Brier_minus_comparator_Brier_greater_than_zero"

    _mutate(root, "registry", mutation)
    relaxed = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    strict = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root), "--strict"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    relaxed_payload = json.loads(relaxed.stdout)
    strict_payload = json.loads(strict.stdout)
    assert relaxed.returncode == 0
    assert strict.returncode == 1
    assert relaxed_payload == strict_payload
    assert relaxed_payload["valid"] is False
    assert "FH1_NEGATIVE_MIE_PARTITION_INVALID" in _codes(strict_payload)
