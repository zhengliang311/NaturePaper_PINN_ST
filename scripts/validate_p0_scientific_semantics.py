"""Fail-closed cross-file validation of draft P0 scientific semantics.

This validator checks only internal consistency among the draft scientific
contracts.  A valid result is not evidence, a Gate decision, permission to run a
confirmatory analysis, or permission to access locked outcomes.  JSON is always
emitted by the command-line interface; ``--strict`` returns exit status 1 when a
semantic or input error is present.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

ROOT = Path(__file__).resolve().parents[1]

FILES: dict[str, Path] = {
    "baseline": Path("configs/governance/baseline_fairness_contract.yaml"),
    "candidates": Path("configs/governance/p0_scientific_decision_candidates_v0.1.yaml"),
    "manual": Path("configs/governance/endpoint_manual.yaml"),
    "registry": Path("configs/governance/estimand_registry.yaml"),
    "readiness": Path("reports/gates/G0_GP0_readiness.yaml"),
    "sampling": Path("configs/governance/event_sampling_frame.yaml"),
    "sap": Path("configs/governance/statistical_analysis_plan.yaml"),
    "sparse": Path("configs/observations/sparse_async_contract.yaml"),
    "freeze": Path("configs/governance/project_freeze.yaml"),
    "inference": Path("configs/governance/statistical_inference_contract_v0.1.yaml"),
}

CHECKS: tuple[str, ...] = (
    "authorization_sources_fail_closed",
    "candidate_endpoint_foreign_keys",
    "draft_candidates_not_gate_resolved",
    "fh1_effect_sign_mapping",
    "fh1_issue_time_cascade_tristate",
    "fh1_missing_outcome_fail_closed",
    "fh1_hypothesis_partition",
    "fh1_upstream_cycle_safe_propagation",
    "fh2_effect_scale_and_cluster_collapse",
    "fh2_draft_population_and_score_scope",
    "fh2_equal_parent_cluster_ratio_inference",
    "fh2_exact_rational_weights",
    "fh3_raw_endpoint_and_preassignment_denominator",
    "fh3_conjunctive_operational_safety",
    "hard_safety_veto_identity",
    "incident_aware_clock_and_revision_boundary",
    "marginal_crps_claim_boundary",
    "primary_event_population_and_landmark_risk_set",
    "typed_diagnostic_evidence_adapters_fail_closed",
    "unknown_state_separation",
)

FH1_ENDPOINT_ID = "END-FH1-CASCADE-BINARY"
FH2_ENDPOINT_ID = "END-FH2-JOINT-INVERSE"
FH3_ENDPOINT_ID = "END-FH3-DIRECT-OPERATIONS"
PRIMARY_EVENT_CLASS = "unplanned_abrupt_localized_supply_loss"
FH2_CLOCK = "first_qualifying_location_record_available_at_plus_frozen_tau0"
FH2_EFFECT_SCALE = (
    "one_minus_ratio_of_cluster_weighted_mean_candidate_CRPS_to_"
    "cluster_weighted_mean_comparator_CRPS"
)
FH2_ESTIMATOR_FORMULA = (
    "one_minus_arithmetic_mean_over_equal_parent_event_clusters_of_candidate_CRPS_"
    "divided_by_arithmetic_mean_over_the_same_equal_parent_event_clusters_of_comparator_CRPS"
)
FH2_NULL_HYPOTHESIS = (
    "relative_CRPS_improvement_does_not_meet_frozen_margin_or_calibration_"
    "requirement_fails_or_latency_requirement_fails"
)
FH2_ALTERNATIVE_HYPOTHESIS = (
    "relative_CRPS_improvement_meets_frozen_margin_and_calibration_requirement_"
    "passes_and_latency_requirement_passes"
)
FH2_WEIGHT_KEYS = frozenset({"network_state", "supply_loss_severity", "recovery_trajectory"})
HARD_SAFETY_VETOES = frozenset(
    {
        "phase_conflict_violation",
        "minimum_green_rule_violation",
        "yellow_clearance_rule_violation",
        "all_red_clearance_rule_violation",
        "emergency_access_hard_violation",
    }
)
FH3_CONJUNCTIVE_COMPONENTS = (
    "ITT_BENEFIT_SUPERIORITY",
    "ALL_SOFT_HARM_NONINFERIORITY",
    "ZERO_HARD_SAFETY_VIOLATIONS_IN_STRESS_SUITE",
    "ZERO_HARD_SAFETY_VIOLATIONS_IN_TARGET_OPERATIONAL_DISTRIBUTION",
    "TARGET_OPERATIONAL_CLUSTER_AWARE_ONE_SIDED_HARD_EVENT_RISK_UCB_AT_OR_BELOW_FROZEN_P_MAX",
)
FH3_ALTERNATIVE_HYPOTHESIS = (
    "ITT_benefit_passes_and_all_soft_harm_noninferiority_tests_pass_and_all_five_"
    "hard_safety_veto_counts_are_zero_in_stress_and_target_operational_evaluation_"
    "and_target_operational_cluster_aware_one_sided_hard_event_risk_UCB_is_at_or_"
    "below_frozen_p_max"
)
FH3_NULL_HYPOTHESIS = (
    "ITT_benefit_fails_or_any_soft_harm_noninferiority_fails_or_any_hard_safety_"
    "violation_occurs_or_target_operational_cluster_aware_one_sided_hard_event_"
    "risk_UCB_exceeds_frozen_p_max"
)


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """One deterministic, machine-readable scientific-semantic defect."""

    code: str
    check: str
    source: str
    path: str
    message: str


def _normalise_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def _contains_all(value: Any, terms: Iterable[str]) -> bool:
    text = _normalise_text(value)
    return bool(text) and all(_normalise_text(term) in text for term in terms)


def _is_tbd(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("TBD_")


def _same_exact_scalar(actual: Any, expected: Any) -> bool:
    """Compare governed scalars without bool/int or subclass aliases."""

    return type(actual) is type(expected) and actual == expected


def _record_by_id(records: Any, key: str, expected: str) -> dict[str, Any] | None:
    if not isinstance(records, list):
        return None
    matches = [
        record for record in records if isinstance(record, dict) and record.get(key) == expected
    ]
    return matches[0] if len(matches) == 1 else None


class _Validator:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.documents: dict[str, dict[str, Any]] = {}
        self.issues: list[ValidationIssue] = []
        self.check_status = {name: True for name in CHECKS}

    def issue(
        self,
        code: str,
        check: str,
        source: Path | str,
        path: str,
        message: str,
    ) -> None:
        self.check_status[check] = False
        self.issues.append(
            ValidationIssue(
                code=code,
                check=check,
                source=str(source).replace("\\", "/"),
                path=path,
                message=message,
            )
        )

    def load(self) -> None:
        parser = YAML(typ="safe")
        parser.allow_duplicate_keys = False
        for name, relative in sorted(FILES.items()):
            path = self.root / relative
            if not path.is_file():
                for check in CHECKS:
                    self.issue(
                        "INPUT_FILE_MISSING",
                        check,
                        relative,
                        "$",
                        f"required input {relative.as_posix()} is missing",
                    )
                continue
            try:
                value = parser.load(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, YAMLError) as exc:
                for check in CHECKS:
                    self.issue(
                        "INPUT_YAML_INVALID",
                        check,
                        relative,
                        "$",
                        f"required input cannot be parsed: {type(exc).__name__}",
                    )
                continue
            if not isinstance(value, dict):
                for check in CHECKS:
                    self.issue(
                        "INPUT_ROOT_NOT_MAPPING",
                        check,
                        relative,
                        "$",
                        "required input root must be a mapping",
                    )
                continue
            self.documents[name] = value

    def require_document(self, name: str, check: str) -> dict[str, Any] | None:
        document = self.documents.get(name)
        if document is None:
            self.check_status[check] = False
        return document

    def require_record(
        self,
        document_name: str,
        records: Any,
        key: str,
        expected: str,
        check: str,
        path: str,
    ) -> dict[str, Any] | None:
        record = _record_by_id(records, key, expected)
        if record is None:
            self.issue(
                "REQUIRED_RECORD_NOT_UNIQUE",
                check,
                FILES[document_name],
                path,
                f"expected exactly one {key}={expected}",
            )
        return record

    def run(self) -> dict[str, Any]:
        self.load()
        self.check_authorization_sources_fail_closed()
        self.check_candidate_endpoint_foreign_keys()
        self.check_primary_event_population_and_landmark()
        self.check_incident_clock()
        self.check_fh1_propagation()
        self.check_unknown_states()
        self.check_fh2_weights()
        self.check_marginal_crps_boundary()
        self.check_fh2_effect_and_collapse()
        self.check_fh2_draft_population_and_score_scope()
        self.check_fh2_ratio_inference()
        self.check_fh1_hypotheses()
        self.check_fh1_effect_sign_mapping()
        self.check_fh1_issue_time_tristate()
        self.check_fh1_missing_outcome_fail_closed()
        self.check_fh3_endpoint()
        self.check_hard_safety()
        self.check_fh3_conjunctive_operational_safety()
        self.check_typed_diagnostic_evidence_adapters()
        self.check_draft_not_resolved()

        ordered_issues = sorted(
            self.issues,
            key=lambda item: (item.code, item.check, item.source, item.path, item.message),
        )
        freeze = self.documents.get("freeze", {})
        readiness = self.documents.get("readiness", {})
        freeze_authorization = freeze.get("authorization", {}) or {}
        return {
            "schema_version": "0.1.0",
            "validator_id": "P0-SCIENTIFIC-SEMANTICS-v0.1",
            "valid": not ordered_issues,
            "meaning_of_valid": (
                "internal_draft_semantic_consistency_only_not_scientific_evidence_or_authority"
            ),
            "authorization_boundary": {
                "authorizes_confirmatory_analysis": False,
                "authorizes_field_control": False,
                "authorizes_g0_or_gp0": False,
                "authorizes_locked_result_access": False,
                "freezes_project_protocol": False,
                "scientific_evidence": False,
            },
            "governed_authorization_state": {
                "project_freeze_authorization": {
                    name: freeze_authorization.get(name)
                    for name in (
                        "confirmatory_scientific_execution_authorized",
                        "locked_result_access_authorized",
                        "publication_claim_authorized",
                        "real_world_signal_control_authorized",
                    )
                },
                "readiness_confirmatory_runs_authorized": readiness.get(
                    "confirmatory_runs_authorized"
                ),
                "readiness_decision": readiness.get("decision"),
                "readiness_g0_passed": readiness.get("g0_passed"),
                "readiness_gp0_passed": readiness.get("gp0_passed"),
            },
            "checked_files": sorted(path.as_posix() for path in FILES.values()),
            "checks": {name: self.check_status[name] for name in sorted(self.check_status)},
            "error_count": len(ordered_issues),
            "errors": [asdict(issue) for issue in ordered_issues],
        }

    def check_authorization_sources_fail_closed(self) -> None:
        check = "authorization_sources_fail_closed"
        freeze = self.require_document("freeze", check)
        readiness = self.require_document("readiness", check)
        if freeze is None or readiness is None:
            return
        authorization = freeze.get("authorization", {}) or {}
        for field in (
            "confirmatory_scientific_execution_authorized",
            "locked_result_access_authorized",
            "real_world_signal_control_authorized",
            "publication_claim_authorized",
        ):
            if authorization.get(field) is not False:
                self.issue(
                    "PROJECT_FREEZE_AUTHORIZATION_NOT_FALSE",
                    check,
                    FILES["freeze"],
                    f"$.authorization.{field}",
                    "every project-freeze authorization must remain explicitly false",
                )
        if readiness.get("confirmatory_runs_authorized") is not False:
            self.issue(
                "READINESS_CONFIRMATORY_AUTHORIZATION_NOT_FALSE",
                check,
                FILES["readiness"],
                "$.confirmatory_runs_authorized",
                "the readiness record must explicitly prohibit confirmatory runs",
            )
        for field in ("g0_passed", "gp0_passed"):
            if readiness.get(field) is not False:
                self.issue(
                    "READINESS_GATE_PASS_STATE_INVALID",
                    check,
                    FILES["readiness"],
                    f"$.{field}",
                    "G0 and GP0 must remain explicitly unpassed",
                )
        decision_tokens = _normalise_text(readiness.get("decision")).split()
        if decision_tokens and decision_tokens[0] in {"pass", "passed", "approved", "go"}:
            self.issue(
                "READINESS_GATE_DECISION_IS_PASS",
                check,
                FILES["readiness"],
                "$.decision",
                "the draft readiness decision cannot be a pass state",
            )

    def check_candidate_endpoint_foreign_keys(self) -> None:
        check = "candidate_endpoint_foreign_keys"
        candidates = self.require_document("candidates", check)
        registry = self.require_document("registry", check)
        if candidates is None or registry is None:
            return

        endpoint_records = registry.get("endpoints")
        if not isinstance(endpoint_records, list):
            self.issue(
                "REGISTRY_ENDPOINTS_NOT_LIST",
                check,
                FILES["registry"],
                "$.endpoints",
                "estimand-registry endpoints must be a list",
            )
            return
        registered_ids = [
            item.get("endpoint_id")
            for item in endpoint_records
            if isinstance(item, dict) and isinstance(item.get("endpoint_id"), str)
        ]
        if len(registered_ids) != len(set(registered_ids)):
            self.issue(
                "REGISTRY_ENDPOINT_ID_NOT_UNIQUE",
                check,
                FILES["registry"],
                "$.endpoints[*].endpoint_id",
                "registered endpoint identifiers must be unique",
            )

        references = {
            "$.candidate_primary_task.registered_endpoint_id": (
                candidates.get("candidate_primary_task", {})
            ).get("registered_endpoint_id"),
            "$.candidate_binary_endpoint.endpoint_id": (
                candidates.get("candidate_binary_endpoint", {})
            ).get("endpoint_id"),
            "$.candidate_measurement_estimand.endpoint_id": (
                candidates.get("candidate_measurement_estimand", {})
            ).get("endpoint_id"),
            "$.candidate_continuous_endpoint.endpoint_id": (
                candidates.get("candidate_continuous_endpoint", {})
            ).get("endpoint_id"),
        }
        for path, endpoint_id in sorted(references.items()):
            if not isinstance(endpoint_id, str) or endpoint_id not in registered_ids:
                self.issue(
                    "CANDIDATE_ENDPOINT_FK_MISSING",
                    check,
                    FILES["candidates"],
                    path,
                    "candidate endpoint reference must identify one registered endpoint",
                )

        expected = {
            "$.candidate_binary_endpoint.endpoint_id": FH1_ENDPOINT_ID,
            "$.candidate_measurement_estimand.endpoint_id": FH2_ENDPOINT_ID,
            "$.candidate_continuous_endpoint.endpoint_id": FH3_ENDPOINT_ID,
        }
        for path, endpoint_id in expected.items():
            if references[path] != endpoint_id:
                self.issue(
                    "CANDIDATE_ENDPOINT_ROLE_MISMATCH",
                    check,
                    FILES["candidates"],
                    path,
                    f"candidate endpoint role must reference {endpoint_id}",
                )
        if (
            references["$.candidate_primary_task.registered_endpoint_id"]
            != references["$.candidate_binary_endpoint.endpoint_id"]
        ):
            self.issue(
                "PRIMARY_TASK_ENDPOINT_MISMATCH",
                check,
                FILES["candidates"],
                "$.candidate_primary_task.registered_endpoint_id",
                "primary-task endpoint must equal the candidate binary endpoint",
            )

    def check_primary_event_population_and_landmark(self) -> None:
        check = "primary_event_population_and_landmark_risk_set"
        candidates = self.require_document("candidates", check)
        freeze = self.require_document("freeze", check)
        manual = self.require_document("manual", check)
        registry = self.require_document("registry", check)
        sampling = self.require_document("sampling", check)
        if any(value is None for value in (candidates, freeze, manual, registry, sampling)):
            return
        candidates = candidates or {}
        freeze = freeze or {}
        manual = manual or {}
        registry = registry or {}
        sampling = sampling or {}

        declared_classes = {
            (freeze.get("design_freeze", {}) or {}).get("primary_event_class"),
            (sampling.get("primary_population", {}) or {}).get("event_class"),
        }
        if declared_classes != {PRIMARY_EVENT_CLASS}:
            self.issue(
                "PRIMARY_EVENT_CLASS_INCONSISTENT",
                check,
                FILES["freeze"],
                "$.design_freeze.primary_event_class",
                "project freeze and sampling frame must use one unplanned abrupt "
                "localized supply-loss population",
            )

        planned = (sampling.get("separate_populations", {}) or {}).get(
            "planned_works_or_closures", {}
        )
        global_rules = registry.get("global_rules", {}) or {}
        if (
            not isinstance(planned, dict)
            or planned.get("may_enter_primary_fh1_fh2_population") is not False
            or global_rules.get("planned_events_cannot_enter_unplanned_event_primary_population")
            is not True
        ):
            self.issue(
                "PLANNED_EVENT_PRIMARY_POPULATION_EXCLUSION_MISSING",
                check,
                FILES["sampling"],
                "$.separate_populations.planned_works_or_closures",
                "planned works must remain outside the unplanned F-H1/F-H2 primary population",
            )

        binary = candidates.get("candidate_binary_endpoint", {}) or {}
        if not _contains_all(
            binary.get("eligible_risk_set"),
            ("independently eligible", "not already met", "prediction issue time"),
        ):
            self.issue(
                "FH1_LANDMARK_RISK_SET_INVALID",
                check,
                FILES["candidates"],
                "$.candidate_binary_endpoint.eligible_risk_set",
                "FH1 prospective risk set must exclude events already cascade-positive "
                "at issue time",
            )
        if not _contains_all(
            binary.get("landmark_eligibility_rule"),
            ("prediction issue time", "only records available", "may not redefine"),
        ):
            self.issue(
                "FH1_RETROSPECTIVE_LANDMARK_REDEFINITION_NOT_FORBIDDEN",
                check,
                FILES["candidates"],
                "$.candidate_binary_endpoint.landmark_eligibility_rule",
                "retrospective endpoint adjudication cannot redefine the issue-time "
                "landmark population",
            )

        manual_fh1 = self.require_record(
            "manual",
            manual.get("endpoints"),
            "endpoint_id",
            FH1_ENDPOINT_ID,
            check,
            "$.endpoints",
        )
        estimand_fh1 = self.require_record(
            "registry",
            registry.get("estimands"),
            "estimand_id",
            "EST-FH1-PRED",
            check,
            "$.estimands",
        )
        if manual_fh1 is not None and not _contains_all(
            manual_fh1.get("operational_definition"),
            ("independently eligible", "not already met", "prediction issue time"),
        ):
            self.issue(
                "FH1_MANUAL_LANDMARK_RISK_SET_INVALID",
                check,
                FILES["manual"],
                "$.endpoints[END-FH1-CASCADE-BINARY].operational_definition",
                "endpoint manual must preserve the prospective landmark risk set",
            )
        if estimand_fh1 is not None and not _contains_all(
            estimand_fh1.get("target_population"),
            ("unplanned", "issue time", "not yet cascade positive", "cannot redefine"),
        ):
            self.issue(
                "FH1_ESTIMAND_TARGET_POPULATION_INVALID",
                check,
                FILES["registry"],
                "$.estimands[EST-FH1-PRED].target_population",
                "FH1 estimand must use the unplanned prospective landmark population",
            )

    def check_incident_clock(self) -> None:
        check = "incident_aware_clock_and_revision_boundary"
        required = {
            name: self.require_document(name, check)
            for name in ("baseline", "candidates", "freeze", "registry", "sparse")
        }
        if any(value is None for value in required.values()):
            return
        baseline = required["baseline"] or {}
        candidates = required["candidates"] or {}
        freeze = required["freeze"] or {}
        registry = required["registry"] or {}
        sparse = required["sparse"] or {}

        fh2 = self.require_record(
            "registry",
            registry.get("estimands"),
            "estimand_id",
            "EST-FH2-INVERSE",
            check,
            "$.estimands",
        )
        if fh2 is None:
            return
        task_definitions = fh2.get("task_definitions", {})
        incident_task = (
            task_definitions.get("incident_aware_prognosis", {})
            if isinstance(task_definitions, dict)
            else {}
        )
        sparse_primary = sparse.get("primary_task_freeze", {})
        sparse_incident = (
            sparse_primary.get("incident_aware_prognosis", {})
            if isinstance(sparse_primary, dict)
            else {}
        )
        candidate_information = candidates.get("candidate_s_core_information_regime", {})
        clock_values = {
            "candidate": candidate_information.get("clock")
            if isinstance(candidate_information, dict)
            else None,
            "registry_estimand": fh2.get("prediction_issue_time"),
            "registry_task": incident_task.get("clock")
            if isinstance(incident_task, dict)
            else None,
            "sparse_task": sparse_incident.get("clock_id")
            if isinstance(sparse_incident, dict)
            else None,
        }
        if set(clock_values.values()) != {FH2_CLOCK}:
            self.issue(
                "INCIDENT_CLOCK_NOT_UNIQUE_OR_CANONICAL",
                check,
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].prediction_issue_time",
                "all incident-aware declarations must use one canonical "
                "available_at-plus-tau0 clock",
            )

        candidate_clocks = candidates.get("candidate_clocks", {})
        if not isinstance(candidate_clocks, dict):
            candidate_clocks = {}
        if (
            candidate_clocks.get("location_granularity_backfill_from_later_revision_allowed")
            is not False
        ):
            self.issue(
                "LATE_LOCATION_BACKFILL_NOT_FORBIDDEN",
                check,
                FILES["candidates"],
                "$.candidate_clocks.location_granularity_backfill_from_later_revision_allowed",
                "later location revisions must never be backfilled to the original issue time",
            )
        if _normalise_text(candidate_clocks.get("prediction_issue_time")) != "t0 tau0":
            self.issue(
                "ISSUE_TIME_NOT_T0_PLUS_TAU0",
                check,
                FILES["candidates"],
                "$.candidate_clocks.prediction_issue_time",
                "candidate issue time must be t0 plus tau0",
            )

        t0_definition = candidate_clocks.get("t0_definition", {})
        t0_text = t0_definition.get("candidate") if isinstance(t0_definition, dict) else None
        if not (
            _contains_all(t0_text, ("available at", "first", "immutable", "record"))
            and "localiz" in _normalise_text(t0_text)
        ):
            self.issue(
                "T0_NOT_FIRST_IMMUTABLE_AVAILABLE_RECORD",
                check,
                FILES["candidates"],
                "$.candidate_clocks.t0_definition.candidate",
                "t0 must be based on the first immutable available_at location record",
            )
        if not _contains_all(t0_text, ("later revisions", "forbidden")):
            self.issue(
                "T0_LATE_REVISION_GUARD_MISSING",
                check,
                FILES["candidates"],
                "$.candidate_clocks.t0_definition.candidate",
                "t0 definition must forbid later revisions from redefining t0",
            )

        revision_rules: Sequence[tuple[Any, str, Path]] = (
            (
                candidate_clocks.get("location_resolution_rule"),
                "$.candidate_clocks.location_resolution_rule",
                FILES["candidates"],
            ),
            (
                incident_task.get("location_resolution_rule"),
                "$.estimands[EST-FH2-INVERSE].task_definitions.incident_aware_prognosis.location_resolution_rule",
                FILES["registry"],
            ),
            (
                sparse_incident.get("issue_schedule"),
                "$.primary_task_freeze.incident_aware_prognosis.issue_schedule",
                FILES["sparse"],
            ),
            (
                (freeze.get("design_freeze", {}) or {}).get("prediction_origin_definition"),
                "$.design_freeze.prediction_origin_definition",
                FILES["freeze"],
            ),
            (
                (baseline.get("information_set", {}) or {}).get("decision_timestamp_definition"),
                "$.information_set.decision_timestamp_definition",
                FILES["baseline"],
            ),
        )
        for text, path, source in revision_rules:
            normalised = _normalise_text(text)
            has_available_clock = "available at" in normalised
            has_late_revision = "later" in normalised and (
                "revision" in normalised or "correction" in normalised or "geocod" in normalised
            )
            has_anti_backfill = any(
                phrase in normalised
                for phrase in (
                    "cannot be backdated",
                    "forbidden from being backdated",
                    "no later revision may redefine",
                    "no retrospective onset or later revision may redefine",
                )
            )
            if not (has_available_clock and has_late_revision and has_anti_backfill):
                self.issue(
                    "LATE_LOCATION_REVISION_BOUNDARY_INCOMPLETE",
                    check,
                    source,
                    path,
                    "location revisions need their own availability and cannot "
                    "backfill the issue-time location",
                )

    def check_fh1_propagation(self) -> None:
        check = "fh1_upstream_cycle_safe_propagation"
        candidates = self.require_document("candidates", check)
        manual = self.require_document("manual", check)
        registry = self.require_document("registry", check)
        if candidates is None or manual is None or registry is None:
            return
        binary = candidates.get("candidate_binary_endpoint", {})
        graph = (
            binary.get("propagation_graph_rule_candidate", {}) if isinstance(binary, dict) else {}
        )
        manual_fh1 = self.require_record(
            "manual", manual.get("endpoints"), "endpoint_id", FH1_ENDPOINT_ID, check, "$.endpoints"
        )
        registry_fh1 = self.require_record(
            "registry",
            registry.get("endpoints"),
            "endpoint_id",
            FH1_ENDPOINT_ID,
            check,
            "$.endpoints",
        )
        if manual_fh1 is None or registry_fh1 is None:
            return

        requirements: Sequence[tuple[Any, tuple[str, ...], Path, str]] = (
            (
                graph.get("orientation") if isinstance(graph, dict) else None,
                ("upstream influence", "opposite", "traffic discharge direction"),
                FILES["candidates"],
                "$.candidate_binary_endpoint.propagation_graph_rule_candidate.orientation",
            ),
            (
                graph.get("cycle_rule") if isinstance(graph, dict) else None,
                ("cyclic road networks are allowed", "simple", "cannot count"),
                FILES["candidates"],
                "$.candidate_binary_endpoint.propagation_graph_rule_candidate.cycle_rule",
            ),
            (
                binary.get("operational_definition_candidate")
                if isinstance(binary, dict)
                else None,
                ("upstream", "simple path", "strictly increasing", "no global topological order"),
                FILES["candidates"],
                "$.candidate_binary_endpoint.operational_definition_candidate",
            ),
            (
                manual_fh1.get("operational_definition"),
                ("upstream", "simple", "strictly ordered", "no global topological order"),
                FILES["manual"],
                "$.endpoints[END-FH1-CASCADE-BINARY].operational_definition",
            ),
            (
                registry_fh1.get("definition"),
                ("upstream", "simple", "cycles"),
                FILES["registry"],
                "$.endpoints[END-FH1-CASCADE-BINARY].definition",
            ),
        )
        for text, terms, source, path in requirements:
            if not _contains_all(text, terms):
                self.issue(
                    "FH1_PROPAGATION_SEMANTICS_INCOMPLETE",
                    check,
                    source,
                    path,
                    "FH1 propagation must be directed upstream, cycle-safe, "
                    "simple-path based, and time ordered",
                )
            normalised = _normalise_text(text)
            if any(
                forbidden in normalised
                for forbidden in (
                    "global topological order required",
                    "requires global topological order",
                    "road network must be acyclic",
                    "cycles are forbidden",
                )
            ):
                self.issue(
                    "FH1_GLOBAL_TOPOLOGY_DEPENDENCE_FORBIDDEN",
                    check,
                    source,
                    path,
                    "FH1 cannot depend on a global topological order or an acyclic road network",
                )

    def check_unknown_states(self) -> None:
        check = "unknown_state_separation"
        candidates = self.require_document("candidates", check)
        manual = self.require_document("manual", check)
        sampling = self.require_document("sampling", check)
        sap = self.require_document("sap", check)
        if any(value is None for value in (candidates, manual, sampling, sap)):
            return
        candidates = candidates or {}
        manual = manual or {}
        sampling = sampling or {}
        sap = sap or {}
        binary = candidates.get("candidate_binary_endpoint", {})
        missing = (
            binary.get("missing_or_conflicting_evidence", {}) if isinstance(binary, dict) else {}
        )
        eligibility = missing.get("eligibility_unknown") if isinstance(missing, dict) else None
        endpoint = missing.get("endpoint_unknown") if isinstance(missing, dict) else None
        if not _contains_all(
            eligibility, ("screened event manifest", "do not place", "eligible primary risk set")
        ):
            self.issue(
                "ELIGIBILITY_UNKNOWN_POLICY_INVALID",
                check,
                FILES["candidates"],
                "$.candidate_binary_endpoint.missing_or_conflicting_evidence.eligibility_unknown",
                "eligibility UNKNOWN must remain screened but outside the "
                "eligible primary risk set",
            )
        if not _contains_all(
            endpoint,
            ("otherwise eligible", "never encode unknown as zero or one", "never silently"),
        ):
            self.issue(
                "ENDPOINT_UNKNOWN_POLICY_INVALID",
                check,
                FILES["candidates"],
                "$.candidate_binary_endpoint.missing_or_conflicting_evidence.endpoint_unknown",
                "endpoint UNKNOWN must remain distinct and must never be binary "
                "encoded or silently deleted",
            )
        if (
            eligibility == endpoint
            or binary.get("event_eligibility_conditioned_on_endpoint_positive") is not False
        ):
            self.issue(
                "ELIGIBILITY_AND_ENDPOINT_UNKNOWN_NOT_SEPARATE",
                check,
                FILES["candidates"],
                "$.candidate_binary_endpoint.missing_or_conflicting_evidence",
                "eligibility uncertainty and endpoint-outcome uncertainty are different states",
            )

        manual_fh1 = self.require_record(
            "manual", manual.get("endpoints"), "endpoint_id", FH1_ENDPOINT_ID, check, "$.endpoints"
        )
        if manual_fh1 is not None:
            manual_eligibility = manual_fh1.get("eligibility_unknown_policy")
            manual_endpoint = manual_fh1.get("ambiguous_case_policy")
            if manual_eligibility == manual_endpoint or not _contains_all(
                manual_endpoint,
                ("unknown", "never encode unknown as zero or one", "silent exclusion"),
            ):
                self.issue(
                    "MANUAL_UNKNOWN_POLICIES_INVALID",
                    check,
                    FILES["manual"],
                    "$.endpoints[END-FH1-CASCADE-BINARY]",
                    "manual eligibility and endpoint UNKNOWN policies must be "
                    "separate and non-binary",
                )

        population = sampling.get("primary_population", {})
        if not isinstance(population, dict) or set(
            population.get("eligibility_state_values", [])
        ) != {
            "ELIGIBLE",
            "INELIGIBLE",
            "UNKNOWN",
        }:
            self.issue(
                "ELIGIBILITY_STATE_DOMAIN_INVALID",
                check,
                FILES["sampling"],
                "$.primary_population.eligibility_state_values",
                "eligibility state domain must explicitly retain UNKNOWN",
            )
        primary_strategy = (sap.get("missingness", {}) or {}).get("primary_strategy")
        if not _contains_all(
            primary_strategy,
            ("eligibility uncertainty", "endpoint outcome uncertainty", "never coerce unknown"),
        ):
            self.issue(
                "SAP_UNKNOWN_POLICY_INVALID",
                check,
                FILES["sap"],
                "$.missingness.primary_strategy",
                "SAP must distinguish eligibility UNKNOWN from endpoint UNKNOWN "
                "without binary coercion",
            )

    def _parse_weights(
        self,
        value: Any,
        check: str,
        source: Path,
        path: str,
    ) -> dict[str, Fraction] | None:
        if not isinstance(value, dict) or set(value) != FH2_WEIGHT_KEYS:
            self.issue(
                "FH2_WEIGHT_KEYS_INVALID",
                check,
                source,
                path,
                "FH2 weights must use exactly the three shared semantic-block keys",
            )
            return None
        parsed: dict[str, Fraction] = {}
        for key in sorted(value):
            rational = value[key]
            if not isinstance(rational, dict) or set(rational) != {"numerator", "denominator"}:
                self.issue(
                    "FH2_WEIGHT_NOT_RATIONAL_MAPPING",
                    check,
                    source,
                    f"{path}.{key}",
                    "each FH2 weight must contain only integer numerator and denominator",
                )
                return None
            numerator = rational.get("numerator")
            denominator = rational.get("denominator")
            if (
                not isinstance(numerator, int)
                or isinstance(numerator, bool)
                or numerator < 0
                or not isinstance(denominator, int)
                or isinstance(denominator, bool)
                or denominator <= 0
            ):
                self.issue(
                    "FH2_WEIGHT_RATIONAL_INVALID",
                    check,
                    source,
                    f"{path}.{key}",
                    "weight numerator must be a nonnegative integer and denominator "
                    "a positive integer",
                )
                return None
            parsed[key] = Fraction(numerator, denominator)
        if sum(parsed.values(), start=Fraction(0, 1)) != Fraction(1, 1):
            self.issue(
                "FH2_WEIGHTS_DO_NOT_SUM_TO_ONE",
                check,
                source,
                path,
                "exact rational FH2 weights must sum exactly to one",
            )
            return None
        return parsed

    def check_fh2_weights(self) -> None:
        check = "fh2_exact_rational_weights"
        candidates = self.require_document("candidates", check)
        registry = self.require_document("registry", check)
        sap = self.require_document("sap", check)
        if candidates is None or registry is None or sap is None:
            return
        registry_fh2 = self.require_record(
            "registry",
            registry.get("endpoints"),
            "endpoint_id",
            FH2_ENDPOINT_ID,
            check,
            "$.endpoints",
        )
        if registry_fh2 is None:
            return
        values = (
            self._parse_weights(
                (candidates.get("candidate_measurement_estimand", {}) or {}).get(
                    "candidate_semantic_block_weights"
                ),
                check,
                FILES["candidates"],
                "$.candidate_measurement_estimand.candidate_semantic_block_weights",
            ),
            self._parse_weights(
                registry_fh2.get("component_weights"),
                check,
                FILES["registry"],
                "$.endpoints[END-FH2-JOINT-INVERSE].component_weights",
            ),
            self._parse_weights(
                (sap.get("joint_inverse_primary_score", {}) or {}).get(
                    "state_event_recovery_component_weights"
                ),
                check,
                FILES["sap"],
                "$.joint_inverse_primary_score.state_event_recovery_component_weights",
            ),
        )
        if all(value is not None for value in values) and not (values[0] == values[1] == values[2]):
            self.issue(
                "FH2_WEIGHT_MAPPINGS_DIFFER",
                check,
                FILES["registry"],
                "$.endpoints[END-FH2-JOINT-INVERSE].component_weights",
                "candidate, estimand-registry, and SAP rational weight mappings must be identical",
            )
        components = registry_fh2.get("components")
        if not isinstance(components, list) or set(components) != FH2_WEIGHT_KEYS:
            self.issue(
                "FH2_COMPONENT_KEYS_DIFFER_FROM_WEIGHT_KEYS",
                check,
                FILES["registry"],
                "$.endpoints[END-FH2-JOINT-INVERSE].components",
                "FH2 component identifiers must equal the shared weight keys",
            )

    def check_marginal_crps_boundary(self) -> None:
        check = "marginal_crps_claim_boundary"
        candidates = self.require_document("candidates", check)
        manual = self.require_document("manual", check)
        registry = self.require_document("registry", check)
        sap = self.require_document("sap", check)
        if any(value is None for value in (candidates, manual, registry, sap)):
            return
        candidates = candidates or {}
        manual = manual or {}
        registry = registry or {}
        sap = sap or {}
        manual_fh2 = self.require_record(
            "manual", manual.get("endpoints"), "endpoint_id", FH2_ENDPOINT_ID, check, "$.endpoints"
        )
        endpoint_fh2 = self.require_record(
            "registry",
            registry.get("endpoints"),
            "endpoint_id",
            FH2_ENDPOINT_ID,
            check,
            "$.endpoints",
        )
        estimand_fh2 = self.require_record(
            "registry",
            registry.get("estimands"),
            "estimand_id",
            "EST-FH2-INVERSE",
            check,
            "$.estimands",
        )
        if any(value is None for value in (manual_fh2, endpoint_fh2, estimand_fh2)):
            return
        candidate = candidates.get("candidate_measurement_estimand", {}) or {}
        sap_score = sap.get("joint_inverse_primary_score", {}) or {}
        score_fields: Sequence[tuple[Any, Path, str]] = (
            (
                candidate.get("primary_score"),
                FILES["candidates"],
                "$.candidate_measurement_estimand.primary_score",
            ),
            (
                manual_fh2.get("primary_score_scope"),
                FILES["manual"],
                "$.endpoints[END-FH2-JOINT-INVERSE].primary_score_scope",
            ),
            (
                estimand_fh2.get("primary_score"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].primary_score",
            ),
            (sap_score.get("score"), FILES["sap"], "$.joint_inverse_primary_score.score"),
        )
        for value, source, path in score_fields:
            if not _contains_all(value, ("marginal", "crps")):
                self.issue(
                    "FH2_PRIMARY_SCORE_NOT_MARGINAL_CRPS",
                    check,
                    source,
                    path,
                    "FH2 primary score must be explicitly marginal CRPS",
                )

        false_flags: Sequence[tuple[Any, Path, str]] = (
            (
                candidate.get("joint_posterior_dependence_identified_by_marginal_crps"),
                FILES["candidates"],
                "$.candidate_measurement_estimand.joint_posterior_dependence_identified_by_marginal_crps",
            ),
            (
                manual_fh2.get("joint_posterior_dependence_identified_by_primary_score"),
                FILES["manual"],
                "$.endpoints[END-FH2-JOINT-INVERSE].joint_posterior_dependence_identified_by_primary_score",
            ),
            (
                endpoint_fh2.get("joint_posterior_dependence_identified_by_primary_score"),
                FILES["registry"],
                "$.endpoints[END-FH2-JOINT-INVERSE].joint_posterior_dependence_identified_by_primary_score",
            ),
            (
                sap_score.get("joint_posterior_dependence_identified_by_primary_score"),
                FILES["sap"],
                "$.joint_inverse_primary_score.joint_posterior_dependence_identified_by_primary_score",
            ),
        )
        for value, source, path in false_flags:
            if value is not False:
                self.issue(
                    "MARGINAL_CRPS_JOINT_DEPENDENCE_CLAIM_FORBIDDEN",
                    check,
                    source,
                    path,
                    "marginal CRPS cannot identify joint posterior dependence",
                )
        for value, source, path in (
            (
                candidate.get(
                    "joint_dependence_claim_requires_separately_frozen_multivariate_proper_score"
                ),
                FILES["candidates"],
                "$.candidate_measurement_estimand.joint_dependence_claim_requires_separately_frozen_multivariate_proper_score",
            ),
            (
                sap_score.get(
                    "joint_dependence_claim_requires_separately_frozen_multivariate_proper_score"
                ),
                FILES["sap"],
                "$.joint_inverse_primary_score.joint_dependence_claim_requires_separately_frozen_multivariate_proper_score",
            ),
        ):
            if value is not True:
                self.issue(
                    "JOINT_DEPENDENCE_SEPARATE_SCORE_REQUIREMENT_MISSING",
                    check,
                    source,
                    path,
                    "a joint-dependence claim requires a separately frozen "
                    "multivariate proper score",
                )

    def check_fh2_effect_and_collapse(self) -> None:
        check = "fh2_effect_scale_and_cluster_collapse"
        candidates = self.require_document("candidates", check)
        registry = self.require_document("registry", check)
        sap = self.require_document("sap", check)
        if candidates is None or registry is None or sap is None:
            return
        fh2 = self.require_record(
            "registry",
            registry.get("estimands"),
            "estimand_id",
            "EST-FH2-INVERSE",
            check,
            "$.estimands",
        )
        if fh2 is None:
            return
        sap_score = sap.get("joint_inverse_primary_score", {}) or {}
        effect_values = {
            (candidates.get("candidate_measurement_estimand", {}) or {}).get(
                "primary_effect_scale_candidate"
            ),
            fh2.get("summary_measure"),
            sap_score.get("primary_effect_scale"),
        }
        if effect_values != {FH2_EFFECT_SCALE}:
            self.issue(
                "FH2_RELATIVE_EFFECT_SCALE_INCONSISTENT",
                check,
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].summary_measure",
                "all FH2 declarations must use the same one-minus-ratio "
                "cluster-weighted effect scale",
            )
        if fh2.get("direction_of_benefit") != "positive":
            self.issue(
                "FH2_EFFECT_DIRECTION_INVALID",
                check,
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].direction_of_benefit",
                "positive one-minus-ratio values must be the direction of benefit",
            )

        collapse_checks: Sequence[tuple[bool, Path, str]] = (
            (
                fh2.get("sampling_unit") == "parent_event_cluster",
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].sampling_unit",
            ),
            (
                fh2.get("parent_event_cluster_collapse_before_analysis") is True,
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].parent_event_cluster_collapse_before_analysis",
            ),
            (
                _contains_all(
                    fh2.get("within_scientific_unit_collapse"),
                    (
                        "interval",
                        "algorithmic repeats",
                        "parent event cluster",
                        "before cross cluster",
                    ),
                ),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].within_scientific_unit_collapse",
            ),
            (
                sap_score.get("aggregation_unit") == "parent_event_cluster",
                FILES["sap"],
                "$.joint_inverse_primary_score.aggregation_unit",
            ),
            (
                "parent event cluster"
                in _normalise_text(sap_score.get("scientific_inference_unit")),
                FILES["sap"],
                "$.joint_inverse_primary_score.scientific_inference_unit",
            ),
            (
                sap_score.get("longer_events_receive_more_scientific_weight") is False,
                FILES["sap"],
                "$.joint_inverse_primary_score.longer_events_receive_more_scientific_weight",
            ),
            (
                "parent event cluster"
                in _normalise_text((sap.get("analysis_units", {}) or {}).get("FH2")),
                FILES["sap"],
                "$.analysis_units.FH2",
            ),
        )
        for valid, source, path in collapse_checks:
            if not valid:
                self.issue(
                    "FH2_PARENT_CLUSTER_COLLAPSE_INCONSISTENT",
                    check,
                    source,
                    path,
                    "FH2 intervals and algorithmic repeats must collapse within "
                    "parent event cluster before analysis",
                )

    def check_fh2_draft_population_and_score_scope(self) -> None:
        check = "fh2_draft_population_and_score_scope"
        candidates = self.require_document("candidates", check)
        registry = self.require_document("registry", check)
        sap = self.require_document("sap", check)
        if candidates is None or registry is None or sap is None:
            return
        fh2 = self.require_record(
            "registry",
            registry.get("estimands"),
            "estimand_id",
            "EST-FH2-INVERSE",
            check,
            "$.estimands",
        )
        if fh2 is None:
            return
        candidate = candidates.get("candidate_measurement_estimand", {}) or {}
        sap_score = sap.get("joint_inverse_primary_score", {}) or {}
        if not _contains_all(
            fh2.get("target_population"),
            (
                "pre registered sparse asynchronous sensor intervals",
                "independently eligible parent event clusters",
                "unplanned abrupt localized supply loss events",
                "draft candidates to be frozen before outcome access",
            ),
        ):
            self.issue(
                "FH2_TARGET_POPULATION_SCOPE_INVALID",
                check,
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].target_population",
                "F-H2 intervals must be nested in eligible unplanned-event parent "
                "clusters and remain draft",
            )
        if fh2.get("planned_event_role") != "SUPPORTIVE_ONLY_NOT_PRIMARY":
            self.issue(
                "FH2_PLANNED_EVENT_ROLE_INVALID",
                check,
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].planned_event_role",
                "planned events cannot enter the F-H2 primary population",
            )
        for value, source, path in (
            (
                candidate.get("primary_score"),
                FILES["candidates"],
                "$.candidate_measurement_estimand.primary_score",
            ),
            (
                fh2.get("primary_score"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].primary_score",
            ),
        ):
            if not _contains_all(value, ("candidate", "marginal CRPS")):
                self.issue(
                    "FH2_DRAFT_SCORE_MISREPRESENTED_AS_FROZEN",
                    check,
                    source,
                    path,
                    "the marginal-CRPS score must be explicitly candidate-scoped",
                )
        if not _contains_all(candidate.get("primary_score"), ("not frozen",)):
            self.issue(
                "FH2_DRAFT_SCORE_MISREPRESENTED_AS_FROZEN",
                check,
                FILES["candidates"],
                "$.candidate_measurement_estimand.primary_score",
                "the candidate record must state that the F-H2 score is not frozen",
            )
        for value, source, path in (
            (
                fh2.get("target_population_status"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].target_population_status",
            ),
            (
                fh2.get("primary_score_status"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].primary_score_status",
            ),
            (
                fh2.get("latency_requirement_status"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].latency_requirement_status",
            ),
            (sap_score.get("status"), FILES["sap"], "$.joint_inverse_primary_score.status"),
        ):
            if value != "DRAFT_CANDIDATE_NOT_FROZEN":
                self.issue(
                    "FH2_DRAFT_STATUS_INVALID",
                    check,
                    source,
                    path,
                    "F-H2 population, score, latency, and SAP declarations remain draft candidates",
                )
        if not _contains_all(
            fh2.get("latency_requirement"),
            ("candidate", "operational cycle", "to be frozen before outcome access"),
        ):
            self.issue(
                "FH2_DRAFT_LATENCY_SCOPE_INVALID",
                check,
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].latency_requirement",
                "the latency requirement must remain a candidate pending pre-outcome freeze",
            )

    def check_fh2_ratio_inference(self) -> None:
        check = "fh2_equal_parent_cluster_ratio_inference"
        inference = self.require_document("inference", check)
        registry = self.require_document("registry", check)
        sap = self.require_document("sap", check)
        if inference is None or registry is None or sap is None:
            return
        fh2 = self.require_record(
            "registry",
            registry.get("estimands"),
            "estimand_id",
            "EST-FH2-INVERSE",
            check,
            "$.estimands",
        )
        test = self.require_record(
            "registry",
            registry.get("primary_tests"),
            "test_id",
            "TEST-FH2-INVERSE",
            check,
            "$.primary_tests",
        )
        if fh2 is None or test is None:
            return
        sap_score = sap.get("joint_inverse_primary_score", {}) or {}
        contract = (inference.get("claim_specific_inference", {}) or {}).get("FH2", {}) or {}
        expected_implementation = "fh2_equal_parent_cluster_relative_crps_diagnostic"
        implementation_values = (
            (
                fh2.get("dedicated_estimator"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].dedicated_estimator",
            ),
            (
                sap_score.get("dedicated_estimator_implementation"),
                FILES["sap"],
                "$.joint_inverse_primary_score.dedicated_estimator_implementation",
            ),
            (
                contract.get("implementation"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.implementation",
            ),
        )
        for value, source, path in implementation_values:
            if value != expected_implementation:
                self.issue(
                    "FH2_RATIO_INFERENCE_CONTRACT_INVALID",
                    check,
                    source,
                    path,
                    "F-H2 must use the dedicated equal-parent-cluster CRPS-ratio primitive",
                )

        formula_values = (
            (
                fh2.get("exact_estimator_formula"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].exact_estimator_formula",
            ),
            (
                sap_score.get("exact_estimator_formula"),
                FILES["sap"],
                "$.joint_inverse_primary_score.exact_estimator_formula",
            ),
            (
                contract.get("estimator"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.estimator",
            ),
        )
        for value, source, path in formula_values:
            if value != FH2_ESTIMATOR_FORMULA:
                self.issue(
                    "FH2_RATIO_INFERENCE_CONTRACT_INVALID",
                    check,
                    source,
                    path,
                    "F-H2 must be one minus the ratio of the two equal-parent-cluster "
                    "mean CRPS values",
                )

        false_requirements: Sequence[tuple[Any, Path, str]] = (
            (
                fh2.get("paired_interval_mean_difference_may_substitute_for_primary_estimator"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].paired_interval_mean_difference_may_substitute_for_primary_estimator",
            ),
            (
                fh2.get("diagnostic_delta_cr1_authorizes_confirmatory_inference"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].diagnostic_delta_cr1_authorizes_confirmatory_inference",
            ),
            (
                fh2.get("confirmatory_authorized"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].confirmatory_authorized",
            ),
            (
                sap_score.get("paired_event_interval_mean_difference_is_primary_estimator"),
                FILES["sap"],
                "$.joint_inverse_primary_score.paired_event_interval_mean_difference_is_primary_estimator",
            ),
            (
                sap_score.get(
                    "draft_delta_reference_authorizes_few_cluster_confirmatory_inference"
                ),
                FILES["sap"],
                "$.joint_inverse_primary_score.draft_delta_reference_authorizes_few_cluster_confirmatory_inference",
            ),
            (
                sap_score.get("confirmatory_authorized"),
                FILES["sap"],
                "$.joint_inverse_primary_score.confirmatory_authorized",
            ),
            (
                contract.get("paired_event_interval_mean_difference_may_substitute"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.paired_event_interval_mean_difference_may_substitute",
            ),
            (
                contract.get("draft_delta_reference_authorizes_few_cluster_confirmatory_inference"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.draft_delta_reference_authorizes_few_cluster_confirmatory_inference",
            ),
            (
                contract.get("confirmatory_authorized"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.confirmatory_authorized",
            ),
            (
                contract.get("input_arrays_are_upstream_collapsed_but_verified_by_this_primitive"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.input_arrays_are_upstream_collapsed_but_verified_by_this_primitive",
            ),
            (
                contract.get("establishes_scientific_evidence_by_itself"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.establishes_scientific_evidence_by_itself",
            ),
        )
        for value, source, path in false_requirements:
            if value is not False:
                self.issue(
                    "FH2_CONFIRMATORY_METHOD_NOT_FAIL_CLOSED",
                    check,
                    source,
                    path,
                    "a paired mean difference or draft delta/CR1 diagnostic cannot authorize F-H2",
                )

        true_requirements: Sequence[tuple[Any, Path, str]] = (
            (
                fh2.get("comparator_mean_crps_must_be_strictly_positive"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].comparator_mean_crps_must_be_strictly_positive",
            ),
            (
                sap_score.get("exactly_one_collapsed_score_row_per_parent_event_cluster"),
                FILES["sap"],
                "$.joint_inverse_primary_score.exactly_one_collapsed_score_row_per_parent_event_cluster",
            ),
            (
                sap_score.get("comparator_mean_crps_must_be_strictly_positive"),
                FILES["sap"],
                "$.joint_inverse_primary_score.comparator_mean_crps_must_be_strictly_positive",
            ),
            (
                contract.get("exactly_one_collapsed_score_row_per_parent_event_cluster"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.exactly_one_collapsed_score_row_per_parent_event_cluster",
            ),
            (
                contract.get("comparator_mean_crps_must_be_strictly_positive"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.comparator_mean_crps_must_be_strictly_positive",
            ),
            (
                contract.get(
                    "ratio_wald_or_delta_reference_can_have_unboundedly_poor_near_zero_denominator_coverage"
                ),
                FILES["inference"],
                "$.claim_specific_inference.FH2.ratio_wald_or_delta_reference_can_have_unboundedly_poor_near_zero_denominator_coverage",
            ),
        )
        for value, source, path in true_requirements:
            if value is not True:
                self.issue(
                    "FH2_RATIO_INFERENCE_CONTRACT_INVALID",
                    check,
                    source,
                    path,
                    "F-H2 must preserve equal cluster weights and fail closed near a "
                    "zero denominator",
                )

        tbd_requirements: Sequence[tuple[Any, Path, str]] = (
            (
                fh2.get("denominator_separation_threshold"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].denominator_separation_threshold",
            ),
            (
                fh2.get("confirmatory_finite_cluster_ratio_method"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].confirmatory_finite_cluster_ratio_method",
            ),
            (
                fh2.get("minimum_independent_inference_clusters"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].minimum_independent_inference_clusters",
            ),
            (
                fh2.get("claim_specific_failed_crps_score"),
                FILES["registry"],
                "$.estimands[EST-FH2-INVERSE].claim_specific_failed_crps_score",
            ),
            (
                sap_score.get("denominator_separation_threshold"),
                FILES["sap"],
                "$.joint_inverse_primary_score.denominator_separation_threshold",
            ),
            (
                sap_score.get("confirmatory_finite_cluster_ratio_method"),
                FILES["sap"],
                "$.joint_inverse_primary_score.confirmatory_finite_cluster_ratio_method",
            ),
            (
                sap_score.get("minimum_independent_inference_clusters"),
                FILES["sap"],
                "$.joint_inverse_primary_score.minimum_independent_inference_clusters",
            ),
            (
                sap_score.get("claim_specific_failed_crps_score"),
                FILES["sap"],
                "$.joint_inverse_primary_score.claim_specific_failed_crps_score",
            ),
            (
                contract.get("denominator_separation_threshold"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.denominator_separation_threshold",
            ),
            (
                contract.get("confirmatory_finite_cluster_ratio_method"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.confirmatory_finite_cluster_ratio_method",
            ),
            (
                contract.get("minimum_independent_inference_clusters"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.minimum_independent_inference_clusters",
            ),
            (
                contract.get("failed_crps_score"),
                FILES["inference"],
                "$.claim_specific_inference.FH2.failed_crps_score",
            ),
        )
        for value, source, path in tbd_requirements:
            if not _is_tbd(value):
                self.issue(
                    "FH2_CONFIRMATORY_METHOD_NOT_FAIL_CLOSED",
                    check,
                    source,
                    path,
                    "F-H2 denominator separation, failure score, cluster minimum, "
                    "and ratio method remain TBD",
                )
        if (
            test.get("null_hypothesis") != FH2_NULL_HYPOTHESIS
            or test.get("alternative_hypothesis") != FH2_ALTERNATIVE_HYPOTHESIS
        ):
            self.issue(
                "FH2_PRIMARY_HYPOTHESES_NOT_EXACT_CONJUNCTION",
                check,
                FILES["registry"],
                "$.primary_tests[TEST-FH2-INVERSE]",
                "F-H2 H0/H1 must be the exact complementary ratio-margin, "
                "calibration, and latency logic",
            )

    def check_fh1_hypotheses(self) -> None:
        check = "fh1_hypothesis_partition"
        registry = self.require_document("registry", check)
        if registry is None:
            return
        test = self.require_record(
            "registry",
            registry.get("primary_tests"),
            "test_id",
            "TEST-FH1-PRED",
            check,
            "$.primary_tests",
        )
        if test is None:
            return
        expected_null = (
            "candidate_Brier_minus_comparator_Brier_greater_than_or_equal_to_negative_MIE"
        )
        expected_alternative = "candidate_Brier_minus_comparator_Brier_less_than_negative_MIE"
        if (
            test.get("null_hypothesis") != expected_null
            or test.get("alternative_hypothesis") != expected_alternative
        ):
            self.issue(
                "FH1_NEGATIVE_MIE_PARTITION_INVALID",
                check,
                FILES["registry"],
                "$.primary_tests[TEST-FH1-PRED]",
                "FH1 null and alternative must completely partition the effect "
                "axis at negative_MIE",
            )

    def check_fh1_effect_sign_mapping(self) -> None:
        check = "fh1_effect_sign_mapping"
        inference = self.require_document("inference", check)
        registry = self.require_document("registry", check)
        sap = self.require_document("sap", check)
        if inference is None or registry is None or sap is None:
            return
        fh1 = self.require_record(
            "registry",
            registry.get("estimands"),
            "estimand_id",
            "EST-FH1-PRED",
            check,
            "$.estimands",
        )
        if fh1 is None:
            return
        orientation = inference.get("effect_orientation", {}) or {}
        contract = (inference.get("claim_specific_inference", {}) or {}).get("FH1", {}) or {}
        sap_fh1 = sap.get("fh1_primary_score_inference", {}) or {}
        expected_values: Sequence[tuple[Any, Any, Path, str]] = (
            (
                fh1.get("summary_measure"),
                "paired_event_cluster_mean_Brier_difference_candidate_minus_comparator",
                FILES["registry"],
                "$.estimands[EST-FH1-PRED].summary_measure",
            ),
            (
                fh1.get("direction_of_benefit"),
                "negative",
                FILES["registry"],
                "$.estimands[EST-FH1-PRED].direction_of_benefit",
            ),
            (
                fh1.get("internal_implementation_effect"),
                "comparator_Brier_minus_candidate_Brier",
                FILES["registry"],
                "$.estimands[EST-FH1-PRED].internal_implementation_effect",
            ),
            (
                fh1.get("manuscript_to_internal_mapping"),
                "internal_effect_equals_negative_manuscript_effect",
                FILES["registry"],
                "$.estimands[EST-FH1-PRED].manuscript_to_internal_mapping",
            ),
            (
                sap_fh1.get("manuscript_effect"),
                "candidate_Brier_minus_comparator_Brier",
                FILES["sap"],
                "$.fh1_primary_score_inference.manuscript_effect",
            ),
            (
                sap_fh1.get("manuscript_direction_of_benefit"),
                "negative",
                FILES["sap"],
                "$.fh1_primary_score_inference.manuscript_direction_of_benefit",
            ),
            (
                sap_fh1.get("internal_direction_normalized_effect"),
                "comparator_Brier_minus_candidate_Brier",
                FILES["sap"],
                "$.fh1_primary_score_inference.internal_direction_normalized_effect",
            ),
            (
                sap_fh1.get("exact_sign_mapping"),
                "internal_effect_equals_negative_manuscript_effect",
                FILES["sap"],
                "$.fh1_primary_score_inference.exact_sign_mapping",
            ),
            (
                contract.get("manuscript_effect"),
                "candidate_Brier_minus_comparator_Brier",
                FILES["inference"],
                "$.claim_specific_inference.FH1.manuscript_effect",
            ),
            (
                contract.get("internal_effect"),
                "comparator_Brier_minus_candidate_Brier",
                FILES["inference"],
                "$.claim_specific_inference.FH1.internal_effect",
            ),
            (
                contract.get("exact_sign_mapping"),
                "internal_effect_equals_negative_manuscript_effect",
                FILES["inference"],
                "$.claim_specific_inference.FH1.exact_sign_mapping",
            ),
            (
                orientation.get("FH1_manuscript_effect"),
                "candidate_Brier_minus_comparator_Brier",
                FILES["inference"],
                "$.effect_orientation.FH1_manuscript_effect",
            ),
            (
                orientation.get("FH1_internal_direction_normalized_effect"),
                "comparator_Brier_minus_candidate_Brier",
                FILES["inference"],
                "$.effect_orientation.FH1_internal_direction_normalized_effect",
            ),
        )
        for observed, expected, source, path in expected_values:
            if observed != expected:
                self.issue(
                    "FH1_EFFECT_SIGN_MAPPING_INVALID",
                    check,
                    source,
                    path,
                    "F-H1 manuscript and internal Brier effects must remain exact "
                    "additive inverses",
                )
        expected_boundary = (
            "manuscript_upper_bound_below_negative_MIE_if_and_only_if_"
            "internal_lower_bound_above_positive_MIE"
        )
        for value, source, path in (
            (
                fh1.get("equivalent_decision_boundary"),
                FILES["registry"],
                "$.estimands[EST-FH1-PRED].equivalent_decision_boundary",
            ),
            (
                sap_fh1.get("equivalent_decision_boundary"),
                FILES["sap"],
                "$.fh1_primary_score_inference.equivalent_decision_boundary",
            ),
            (
                contract.get("equivalent_interval_decision"),
                FILES["inference"],
                "$.claim_specific_inference.FH1.equivalent_interval_decision",
            ),
        ):
            if value != expected_boundary:
                self.issue(
                    "FH1_EFFECT_SIGN_MAPPING_INVALID",
                    check,
                    source,
                    path,
                    "the manuscript upper-bound and internal lower-bound decisions "
                    "must be equivalent",
                )
        for value, source, path in (
            (
                fh1.get("silent_effect_sign_reversal_allowed"),
                FILES["registry"],
                "$.estimands[EST-FH1-PRED].silent_effect_sign_reversal_allowed",
            ),
            (
                sap_fh1.get("silent_effect_sign_reversal_allowed"),
                FILES["sap"],
                "$.fh1_primary_score_inference.silent_effect_sign_reversal_allowed",
            ),
            (
                contract.get("silent_effect_sign_reversal_allowed"),
                FILES["inference"],
                "$.claim_specific_inference.FH1.silent_effect_sign_reversal_allowed",
            ),
            (
                orientation.get("FH1_silent_effect_sign_reversal_allowed"),
                FILES["inference"],
                "$.effect_orientation.FH1_silent_effect_sign_reversal_allowed",
            ),
        ):
            if value is not False:
                self.issue(
                    "FH1_SILENT_SIGN_REVERSAL_NOT_FORBIDDEN",
                    check,
                    source,
                    path,
                    "F-H1 cannot silently reverse the manuscript effect orientation",
                )

    def check_fh1_issue_time_tristate(self) -> None:
        check = "fh1_issue_time_cascade_tristate"
        candidates = self.require_document("candidates", check)
        registry = self.require_document("registry", check)
        sap = self.require_document("sap", check)
        if candidates is None or registry is None or sap is None:
            return
        fh1 = self.require_record(
            "registry",
            registry.get("estimands"),
            "estimand_id",
            "EST-FH1-PRED",
            check,
            "$.estimands",
        )
        if fh1 is None:
            return
        candidate = candidates.get("candidate_binary_endpoint", {}) or {}
        sap_risk = sap.get("fh1_landmark_risk_set", {}) or {}
        sources: Sequence[tuple[dict[str, Any], str, Path, str]] = (
            (
                candidate,
                "issue_time_cascade_state_risk_set_action",
                FILES["candidates"],
                "$.candidate_binary_endpoint",
            ),
            (
                fh1,
                "issue_time_cascade_state_risk_set_action",
                FILES["registry"],
                "$.estimands[EST-FH1-PRED]",
            ),
            (sap_risk, "admission_rule", FILES["sap"], "$.fh1_landmark_risk_set"),
        )
        expected_states = ["PRESENT", "ABSENT", "UNKNOWN"]
        for section, action_key, source, path in sources:
            states = section.get("issue_time_cascade_state_values")
            actions = section.get(action_key)
            valid_actions = isinstance(actions, dict) and set(actions) == set(expected_states)
            if states != expected_states or not valid_actions:
                self.issue(
                    "FH1_ISSUE_TIME_TRISTATE_INVALID",
                    check,
                    source,
                    path,
                    "issue-time cascade state must be exactly PRESENT, ABSENT, or UNKNOWN",
                )
                continue
            assert isinstance(actions, dict)
            if not (
                str(actions["PRESENT"]).startswith("EXCLUDE_")
                and str(actions["ABSENT"]).startswith("ADMIT_IF_")
                and (
                    str(actions["UNKNOWN"]).startswith("TBD_")
                    or str(actions["UNKNOWN"]).startswith("UNRESOLVED_FAIL_CLOSED")
                )
            ):
                self.issue(
                    "FH1_ISSUE_TIME_TRISTATE_INVALID",
                    check,
                    source,
                    f"{path}.{action_key}",
                    "only ABSENT may enter the risk set; PRESENT is excluded and "
                    "UNKNOWN stays fail-closed",
                )
        if candidate.get("issue_time_state_uses_only_records_available_by_issue_time") is not True:
            self.issue(
                "FH1_ISSUE_TIME_TRISTATE_INVALID",
                check,
                FILES["candidates"],
                "$.candidate_binary_endpoint.issue_time_state_uses_only_records_available_by_issue_time",
                "issue-time state must use only information available at the landmark",
            )
        for value, source, path in (
            (
                candidate.get(
                    "later_endpoint_adjudication_may_change_issue_time_state_or_risk_set"
                ),
                FILES["candidates"],
                "$.candidate_binary_endpoint.later_endpoint_adjudication_may_change_issue_time_state_or_risk_set",
            ),
            (
                sap_risk.get("later_endpoint_backfill_may_change_state_or_membership"),
                FILES["sap"],
                "$.fh1_landmark_risk_set.later_endpoint_backfill_may_change_state_or_membership",
            ),
        ):
            if value is not False:
                self.issue(
                    "FH1_LATE_ENDPOINT_BACKFILL_CHANGES_RISK_SET",
                    check,
                    source,
                    path,
                    "later endpoint adjudication cannot redefine issue-time cascade "
                    "state or eligibility",
                )
        if fh1.get("issue_time_unknown_cannot_be_resolved_by_later_endpoint_backfill") is not True:
            self.issue(
                "FH1_LATE_ENDPOINT_BACKFILL_CHANGES_RISK_SET",
                check,
                FILES["registry"],
                "$.estimands[EST-FH1-PRED].issue_time_unknown_cannot_be_resolved_by_later_endpoint_backfill",
                "the registry must forbid endpoint backfill of issue-time UNKNOWN",
            )

    def check_fh1_missing_outcome_fail_closed(self) -> None:
        check = "fh1_missing_outcome_fail_closed"
        candidates = self.require_document("candidates", check)
        inference = self.require_document("inference", check)
        registry = self.require_document("registry", check)
        sap = self.require_document("sap", check)
        if candidates is None or inference is None or registry is None or sap is None:
            return
        fh1 = self.require_record(
            "registry",
            registry.get("estimands"),
            "estimand_id",
            "EST-FH1-PRED",
            check,
            "$.estimands",
        )
        if fh1 is None:
            return
        missing = (candidates.get("candidate_binary_endpoint", {}) or {}).get(
            "missing_or_conflicting_evidence", {}
        ) or {}
        sap_missing = sap.get("missingness", {}) or {}
        readiness = inference.get("confirmatory_readiness", {}) or {}
        requirements: Sequence[tuple[bool, Path, str]] = (
            (
                missing.get("current_primary_strategy") == "UNRESOLVED_FAIL_CLOSED",
                FILES["candidates"],
                "$.candidate_binary_endpoint.missing_or_conflicting_evidence.current_primary_strategy",
            ),
            (
                _is_tbd(sap_missing.get("binary_endpoint_unknown_primary_strategy")),
                FILES["sap"],
                "$.missingness.binary_endpoint_unknown_primary_strategy",
            ),
            (
                _is_tbd(fh1.get("endpoint_unknown_primary_strategy")),
                FILES["registry"],
                "$.estimands[EST-FH1-PRED].endpoint_unknown_primary_strategy",
            ),
            (
                sap_missing.get("current_fh1_authorization_state") == "UNRESOLVED_FAIL_CLOSED",
                FILES["sap"],
                "$.missingness.current_fh1_authorization_state",
            ),
            (
                sap_missing.get("endpoint_unknown_encoded_as_zero_or_one") is False,
                FILES["sap"],
                "$.missingness.endpoint_unknown_encoded_as_zero_or_one",
            ),
            (
                readiness.get("authorized") is False,
                FILES["inference"],
                "$.confirmatory_readiness.authorized",
            ),
            (
                readiness.get("any_tbd_value_blocks_authorization") is True,
                FILES["inference"],
                "$.confirmatory_readiness.any_tbd_value_blocks_authorization",
            ),
        )
        for valid, source, path in requirements:
            if not valid:
                self.issue(
                    "FH1_MISSING_OUTCOME_STRATEGY_NOT_FAIL_CLOSED",
                    check,
                    source,
                    path,
                    "endpoint-UNKNOWN partial identification remains unresolved, "
                    "non-binary, and non-authorizing",
                )
        if not _contains_all(
            missing.get("partial_identification_candidate"),
            ("both possible binary assignments", "worst case bounds", "not frozen"),
        ):
            self.issue(
                "FH1_PARTIAL_IDENTIFICATION_CANDIDATE_BOUNDARY_INVALID",
                check,
                FILES["candidates"],
                "$.candidate_binary_endpoint.missing_or_conflicting_evidence.partial_identification_candidate",
                "the partial-identification proposal must remain an explicitly "
                "unfrozen worst-case candidate",
            )

    def check_fh3_endpoint(self) -> None:
        check = "fh3_raw_endpoint_and_preassignment_denominator"
        candidates = self.require_document("candidates", check)
        manual = self.require_document("manual", check)
        registry = self.require_document("registry", check)
        if candidates is None or manual is None or registry is None:
            return
        candidate = candidates.get("candidate_continuous_endpoint", {}) or {}
        manual_fh3 = self.require_record(
            "manual", manual.get("endpoints"), "endpoint_id", FH3_ENDPOINT_ID, check, "$.endpoints"
        )
        registry_fh3 = self.require_record(
            "registry",
            registry.get("endpoints"),
            "endpoint_id",
            FH3_ENDPOINT_ID,
            check,
            "$.endpoints",
        )
        if manual_fh3 is None or registry_fh3 is None:
            return
        false_flags: Sequence[tuple[Any, Path, str]] = (
            (
                candidate.get("treatment_or_control_contrast_inside_endpoint"),
                FILES["candidates"],
                "$.candidate_continuous_endpoint.treatment_or_control_contrast_inside_endpoint",
            ),
            (
                candidate.get(
                    "matched_or_randomized_control_trajectory_subtracted_inside_endpoint"
                ),
                FILES["candidates"],
                "$.candidate_continuous_endpoint.matched_or_randomized_control_trajectory_subtracted_inside_endpoint",
            ),
            (
                candidate.get(
                    "post_assignment_entered_or_completed_vehicle_count_allowed_as_denominator"
                ),
                FILES["candidates"],
                "$.candidate_continuous_endpoint.post_assignment_entered_or_completed_vehicle_count_allowed_as_denominator",
            ),
            (
                manual_fh3.get("post_assignment_entered_or_completed_count_allowed_as_denominator"),
                FILES["manual"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].post_assignment_entered_or_completed_count_allowed_as_denominator",
            ),
            (
                registry_fh3.get(
                    "post_assignment_entered_or_completed_count_allowed_as_denominator"
                ),
                FILES["registry"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].post_assignment_entered_or_completed_count_allowed_as_denominator",
            ),
        )
        for value, source, path in false_flags:
            if value is not False:
                self.issue(
                    "FH3_ENDPOINT_OR_DENOMINATOR_ENDOGENOUS",
                    check,
                    source,
                    path,
                    "FH3 endpoint cannot embed a contrast or use post-assignment "
                    "entered/completed counts",
                )

        denominator = candidate.get("denominator_candidate")
        if not _contains_all(
            denominator, ("before policy assignment", "unaffected", "preassigned demand")
        ) or any(
            phrase in _normalise_text(denominator)
            for phrase in ("post assignment entered", "post assignment completed")
        ):
            self.issue(
                "FH3_DENOMINATOR_NOT_PREASSIGNMENT",
                check,
                FILES["candidates"],
                "$.candidate_continuous_endpoint.denominator_candidate",
                "FH3 denominator must be fixed before assignment and unaffected by policy",
            )
        for endpoint, source, path, definition_key in (
            (
                manual_fh3,
                FILES["manual"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].operational_definition",
                "operational_definition",
            ),
            (
                registry_fh3,
                FILES["registry"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].definition",
                "definition",
            ),
        ):
            definition = _normalise_text(endpoint.get(definition_key))
            no_contrast = (
                "not in this endpoint" in definition
                or "endpoint contains no treatment control subtraction" in definition
            )
            preassignment = "before assignment" in definition or "preassignment" in definition
            unaffected = "unaffected by the assigned" in definition
            if not (no_contrast and preassignment and unaffected):
                self.issue(
                    "FH3_RAW_ENDPOINT_DEFINITION_INVALID",
                    check,
                    source,
                    path,
                    "FH3 raw endpoint must exclude treatment-control subtraction "
                    "and use exogenous attempted demand",
                )

    def check_hard_safety(self) -> None:
        check = "hard_safety_veto_identity"
        candidates = self.require_document("candidates", check)
        manual = self.require_document("manual", check)
        registry = self.require_document("registry", check)
        sap = self.require_document("sap", check)
        if any(value is None for value in (candidates, manual, registry, sap)):
            return
        candidates = candidates or {}
        manual = manual or {}
        registry = registry or {}
        sap = sap or {}
        manual_fh3 = self.require_record(
            "manual", manual.get("endpoints"), "endpoint_id", FH3_ENDPOINT_ID, check, "$.endpoints"
        )
        registry_fh3 = self.require_record(
            "registry",
            registry.get("endpoints"),
            "endpoint_id",
            FH3_ENDPOINT_ID,
            check,
            "$.endpoints",
        )
        if manual_fh3 is None or registry_fh3 is None:
            return
        safety = candidates.get("safety_principles", {}) or {}
        sap_safety = sap.get("hard_safety_gate", {}) or {}
        veto_sources: Sequence[tuple[Any, Path, str]] = (
            (
                safety.get("zero_tolerance_hard_violations"),
                FILES["candidates"],
                "$.safety_principles.zero_tolerance_hard_violations",
            ),
            (
                manual_fh3.get("hard_safety_veto_endpoints"),
                FILES["manual"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].hard_safety_veto_endpoints",
            ),
            (
                registry_fh3.get("hard_safety_veto_endpoints"),
                FILES["registry"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].hard_safety_veto_endpoints",
            ),
            (sap_safety.get("endpoints"), FILES["sap"], "$.hard_safety_gate.endpoints"),
        )
        observed_sets: list[frozenset[str]] = []
        for vetoes, source, path in veto_sources:
            valid_list = (
                isinstance(vetoes, list)
                and all(isinstance(item, str) for item in vetoes)
                and len(vetoes) == len(set(vetoes))
            )
            observed = frozenset(vetoes) if valid_list else frozenset()
            observed_sets.append(observed)
            if not valid_list or observed != HARD_SAFETY_VETOES:
                self.issue(
                    "HARD_SAFETY_VETO_SET_INVALID",
                    check,
                    source,
                    path,
                    "each hard-veto list must be duplicate-free and equal the full canonical set",
                )
        if len(set(observed_sets)) != 1:
            self.issue(
                "HARD_SAFETY_VETO_SETS_DIFFER",
                check,
                FILES["sap"],
                "$.hard_safety_gate.endpoints",
                "the candidate, endpoint manual, estimand registry, and SAP hard-veto sets differ",
            )

        false_flags: Sequence[tuple[Any, Path, str]] = (
            (
                safety.get("hard_safety_violation_may_be_replaced_by_failed_run_worst_score"),
                FILES["candidates"],
                "$.safety_principles.hard_safety_violation_may_be_replaced_by_failed_run_worst_score",
            ),
            (
                safety.get("benefit_may_compensate_harm"),
                FILES["candidates"],
                "$.safety_principles.benefit_may_compensate_harm",
            ),
            (
                manual_fh3.get("hard_safety_violation_may_be_replaced_by_failed_run_worst_score"),
                FILES["manual"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].hard_safety_violation_may_be_replaced_by_failed_run_worst_score",
            ),
            (
                registry_fh3.get("hard_safety_violation_may_be_replaced_by_failed_run_worst_score"),
                FILES["registry"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].hard_safety_violation_may_be_replaced_by_failed_run_worst_score",
            ),
            (
                sap_safety.get("failed_run_worst_score_may_replace_hard_safety_accounting"),
                FILES["sap"],
                "$.hard_safety_gate.failed_run_worst_score_may_replace_hard_safety_accounting",
            ),
            (
                sap_safety.get("benefit_or_average_harm_may_offset_hard_violation"),
                FILES["sap"],
                "$.hard_safety_gate.benefit_or_average_harm_may_offset_hard_violation",
            ),
        )
        for value, source, path in false_flags:
            if value is not False:
                self.issue(
                    "HARD_SAFETY_CANNOT_BE_REPLACED_OR_OFFSET",
                    check,
                    source,
                    path,
                    "hard-veto accounting cannot be replaced by a worst score or offset by benefit",
                )

    def check_fh3_conjunctive_operational_safety(self) -> None:
        check = "fh3_conjunctive_operational_safety"
        candidates = self.require_document("candidates", check)
        inference = self.require_document("inference", check)
        manual = self.require_document("manual", check)
        registry = self.require_document("registry", check)
        sap = self.require_document("sap", check)
        if any(value is None for value in (candidates, inference, manual, registry, sap)):
            return
        candidates = candidates or {}
        inference = inference or {}
        manual = manual or {}
        registry = registry or {}
        sap = sap or {}
        fh3 = self.require_record(
            "registry",
            registry.get("estimands"),
            "estimand_id",
            "EST-FH3-ITT",
            check,
            "$.estimands",
        )
        endpoint = self.require_record(
            "registry",
            registry.get("endpoints"),
            "endpoint_id",
            FH3_ENDPOINT_ID,
            check,
            "$.endpoints",
        )
        test = self.require_record(
            "registry",
            registry.get("primary_tests"),
            "test_id",
            "TEST-FH3-ITT",
            check,
            "$.primary_tests",
        )
        manual_endpoint = self.require_record(
            "manual",
            manual.get("endpoints"),
            "endpoint_id",
            FH3_ENDPOINT_ID,
            check,
            "$.endpoints",
        )
        if any(value is None for value in (fh3, endpoint, test, manual_endpoint)):
            return
        fh3 = fh3 or {}
        endpoint = endpoint or {}
        test = test or {}
        manual_endpoint = manual_endpoint or {}
        sap_safety = sap.get("hard_safety_gate", {}) or {}
        contract = (inference.get("claim_specific_inference", {}) or {}).get("FH3", {}) or {}
        if contract.get("implementation") != "fh3_raw_input_structural_conjunction":
            self.issue(
                "FH3_RAW_INPUT_PRIMITIVE_IDENTITY_INVALID",
                check,
                FILES["inference"],
                "$.claim_specific_inference.FH3.implementation",
                "F-H3 must name the non-authorizing raw-input structural-conjunction primitive",
            )
        component_lists: Sequence[tuple[Any, Path, str]] = (
            (
                fh3.get("conjunctive_decision_components"),
                FILES["registry"],
                "$.estimands[EST-FH3-ITT].conjunctive_decision_components",
            ),
            (
                sap_safety.get("fh3_conjunctive_components"),
                FILES["sap"],
                "$.hard_safety_gate.fh3_conjunctive_components",
            ),
            (
                contract.get("required_conjunctive_components"),
                FILES["inference"],
                "$.claim_specific_inference.FH3.required_conjunctive_components",
            ),
        )
        for values, source, path in component_lists:
            if values != list(FH3_CONJUNCTIVE_COMPONENTS):
                self.issue(
                    "FH3_CONJUNCTIVE_COMPONENTS_INVALID",
                    check,
                    source,
                    path,
                    "F-H3 requires ITT benefit, every soft-harm margin, both zero-veto "
                    "checks, and the operational risk UCB",
                )

        safety = candidates.get("safety_principles", {}) or {}
        candidate_risk = safety.get("target_operational_distribution_hard_event_rule", {}) or {}
        manual_risk = (
            manual_endpoint.get("target_operational_distribution_hard_event_risk", {}) or {}
        )
        registry_risk = fh3.get("target_operational_hard_event_risk", {}) or {}
        sap_risk = sap_safety.get("target_operational_distribution", {}) or {}
        contract_risk = contract.get("target_operational_distribution", {}) or {}
        stress_probability_flags: Sequence[tuple[Any, Path, str]] = (
            (
                manual_endpoint.get(
                    "stress_suite_zero_violation_estimates_target_operational_event_probability"
                ),
                FILES["manual"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].stress_suite_zero_violation_estimates_target_operational_event_probability",
            ),
            (
                endpoint.get(
                    "stress_suite_zero_violation_estimates_target_operational_event_probability"
                ),
                FILES["registry"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].stress_suite_zero_violation_estimates_target_operational_event_probability",
            ),
            (
                (sap_safety.get("stress_suite", {}) or {}).get(
                    "estimates_target_operational_event_probability"
                ),
                FILES["sap"],
                "$.hard_safety_gate.stress_suite.estimates_target_operational_event_probability",
            ),
        )
        for value, source, path in stress_probability_flags:
            if value is not False:
                self.issue(
                    "FH3_STRESS_SUITE_PROBABILITY_CLAIM_FORBIDDEN",
                    check,
                    source,
                    path,
                    "zero stress-suite violations are a coverage check, not an "
                    "operational risk estimate",
                )
        for value, source, path in (
            (
                safety.get("stress_suite_zero_violation_role"),
                FILES["candidates"],
                "$.safety_principles.stress_suite_zero_violation_role",
            ),
            (
                manual_endpoint.get("stress_suite_zero_violation_role"),
                FILES["manual"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].stress_suite_zero_violation_role",
            ),
            (
                fh3.get("stress_suite_zero_violation_role"),
                FILES["registry"],
                "$.estimands[EST-FH3-ITT].stress_suite_zero_violation_role",
            ),
            (
                (sap_safety.get("stress_suite", {}) or {}).get("zero_violation_role"),
                FILES["sap"],
                "$.hard_safety_gate.stress_suite.zero_violation_role",
            ),
            (
                contract.get("stress_suite_zero_violation_role"),
                FILES["inference"],
                "$.claim_specific_inference.FH3.stress_suite_zero_violation_role",
            ),
        ):
            if (
                not _contains_all(value, ("coverage check",))
                or "probability" not in _normalise_text(value)
                and source != FILES["sap"]
            ):
                self.issue(
                    "FH3_STRESS_SUITE_ROLE_INVALID",
                    check,
                    source,
                    path,
                    "stress-suite zero violations must be labelled coverage-only and "
                    "non-probabilistic",
                )

        risk_sections: Sequence[tuple[dict[str, Any], str, str, Path, str]] = (
            (
                candidate_risk,
                "maximum_acceptable_risk_p_max",
                "dependence_and_one_sided_confidence_method",
                FILES["candidates"],
                "$.safety_principles.target_operational_distribution_hard_event_rule",
            ),
            (
                manual_risk,
                "maximum_acceptable_risk_p_max",
                "cluster_aware_one_sided_confidence_method",
                FILES["manual"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].target_operational_distribution_hard_event_risk",
            ),
            (
                registry_risk,
                "maximum_acceptable_risk_p_max",
                "cluster_aware_one_sided_confidence_method",
                FILES["registry"],
                "$.estimands[EST-FH3-ITT].target_operational_hard_event_risk",
            ),
            (
                sap_risk,
                "maximum_acceptable_risk_p_max",
                "cluster_aware_one_sided_confidence_method",
                FILES["sap"],
                "$.hard_safety_gate.target_operational_distribution",
            ),
            (
                contract_risk,
                "maximum_acceptable_risk_p_max",
                "cluster_aware_one_sided_confidence_method",
                FILES["inference"],
                "$.claim_specific_inference.FH3.target_operational_distribution",
            ),
        )
        for section, pmax_key, method_key, source, path in risk_sections:
            tbd_values = (
                section.get(pmax_key),
                section.get("exposure_unit_and_denominator"),
                section.get(method_key),
            )
            if not all(_is_tbd(value) for value in tbd_values):
                self.issue(
                    "FH3_OPERATIONAL_RISK_INPUTS_NOT_TBD",
                    check,
                    source,
                    path,
                    "p_max, operational exposure denominator, and cluster-aware "
                    "one-sided method remain TBD",
                )
            if source != FILES["candidates"] and not _is_tbd(section.get("correlation_structure")):
                self.issue(
                    "FH3_OPERATIONAL_RISK_INPUTS_NOT_TBD",
                    check,
                    source,
                    f"{path}.correlation_structure",
                    "the target-operational correlation structure remains TBD",
                )
            if (
                section.get("iid_bernoulli_rule_of_three_allowed_under_cluster_dependence")
                is not False
            ):
                self.issue(
                    "FH3_IID_RULE_OF_THREE_UNDER_CLUSTERING_FORBIDDEN",
                    check,
                    source,
                    f"{path}.iid_bernoulli_rule_of_three_allowed_under_cluster_dependence",
                    "the iid Bernoulli rule-of-three cannot replace cluster-aware "
                    "traffic-operation inference",
                )

        true_requirements: Sequence[tuple[Any, Path, str]] = (
            (
                candidate_risk.get("any_observed_hard_violation_fails_fh3"),
                FILES["candidates"],
                "$.safety_principles.target_operational_distribution_hard_event_rule.any_observed_hard_violation_fails_fh3",
            ),
            (
                candidate_risk.get(
                    "zero_observed_still_requires_cluster_aware_one_sided_upper_bound"
                ),
                FILES["candidates"],
                "$.safety_principles.target_operational_distribution_hard_event_rule.zero_observed_still_requires_cluster_aware_one_sided_upper_bound",
            ),
            (
                manual_risk.get("any_observed_hard_violation_fails_fh3"),
                FILES["manual"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].target_operational_distribution_hard_event_risk.any_observed_hard_violation_fails_fh3",
            ),
            (
                manual_risk.get("zero_observed_events_still_require_cluster_aware_one_sided_ucb"),
                FILES["manual"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].target_operational_distribution_hard_event_risk.zero_observed_events_still_require_cluster_aware_one_sided_ucb",
            ),
            (
                endpoint.get("target_operational_any_observed_hard_violation_fails_fh3"),
                FILES["registry"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].target_operational_any_observed_hard_violation_fails_fh3",
            ),
            (
                endpoint.get("target_operational_zero_events_still_require_cluster_aware_ucb"),
                FILES["registry"],
                "$.endpoints[END-FH3-DIRECT-OPERATIONS].target_operational_zero_events_still_require_cluster_aware_ucb",
            ),
            (
                sap_safety.get("every_component_must_pass"),
                FILES["sap"],
                "$.hard_safety_gate.every_component_must_pass",
            ),
            (
                sap_risk.get("any_observed_hard_violation_fails_fh3"),
                FILES["sap"],
                "$.hard_safety_gate.target_operational_distribution.any_observed_hard_violation_fails_fh3",
            ),
            (
                sap_risk.get("zero_observed_events_still_require_cluster_aware_one_sided_ucb"),
                FILES["sap"],
                "$.hard_safety_gate.target_operational_distribution.zero_observed_events_still_require_cluster_aware_one_sided_ucb",
            ),
            (
                contract.get("any_hard_violation_cannot_be_offset"),
                FILES["inference"],
                "$.claim_specific_inference.FH3.any_hard_violation_cannot_be_offset",
            ),
            (
                contract_risk.get("zero_events_still_require_cluster_aware_one_sided_ucb"),
                FILES["inference"],
                "$.claim_specific_inference.FH3.target_operational_distribution.zero_events_still_require_cluster_aware_one_sided_ucb",
            ),
        )
        for value, source, path in true_requirements:
            if value is not True:
                self.issue(
                    "FH3_OPERATIONAL_SAFETY_CONJUNCTION_INVALID",
                    check,
                    source,
                    path,
                    "every hard-safety veto and the target-operational risk bound are "
                    "non-compensable",
                )
        for value, source, path in (
            (
                candidate_risk.get("confirmatory_ready"),
                FILES["candidates"],
                "$.safety_principles.target_operational_distribution_hard_event_rule.confirmatory_ready",
            ),
            (
                fh3.get("confirmatory_authorized"),
                FILES["registry"],
                "$.estimands[EST-FH3-ITT].confirmatory_authorized",
            ),
            (
                sap_safety.get("confirmatory_authorized"),
                FILES["sap"],
                "$.hard_safety_gate.confirmatory_authorized",
            ),
            (
                contract.get("confirmatory_authorized"),
                FILES["inference"],
                "$.claim_specific_inference.FH3.confirmatory_authorized",
            ),
            (
                contract.get("establishes_scientific_evidence_by_itself"),
                FILES["inference"],
                "$.claim_specific_inference.FH3.establishes_scientific_evidence_by_itself",
            ),
            (
                contract.get(
                    "pure_function_boolean_or_numeric_inputs_verify_upstream_evidence_bindings"
                ),
                FILES["inference"],
                "$.claim_specific_inference.FH3.pure_function_boolean_or_numeric_inputs_verify_upstream_evidence_bindings",
            ),
            (
                test.get("benefit_or_soft_harm_may_offset_hard_safety_failure"),
                FILES["registry"],
                "$.primary_tests[TEST-FH3-ITT].benefit_or_soft_harm_may_offset_hard_safety_failure",
            ),
        ):
            if value is not False:
                self.issue(
                    "FH3_DECISION_OR_AUTHORIZATION_NOT_FAIL_CLOSED",
                    check,
                    source,
                    path,
                    "the pure conjunction neither verifies evidence bindings nor "
                    "authorizes confirmatory use",
                )
        if (
            test.get("null_hypothesis") != FH3_NULL_HYPOTHESIS
            or test.get("alternative_hypothesis") != FH3_ALTERNATIVE_HYPOTHESIS
        ):
            self.issue(
                "FH3_PRIMARY_TEST_NOT_FULL_CONJUNCTION",
                check,
                FILES["registry"],
                "$.primary_tests[TEST-FH3-ITT].alternative_hypothesis",
                "the F-H3 null and alternative must be the exact complementary "
                "benefit, harm, veto, and risk-bound logic",
            )

    def check_typed_diagnostic_evidence_adapters(self) -> None:
        check = "typed_diagnostic_evidence_adapters_fail_closed"
        inference = self.documents.get("inference", {})
        sap = self.documents.get("sap", {})
        inference_claims = inference.get("claim_specific_inference", {})
        fh2 = inference_claims.get("FH2", {})
        fh3 = inference_claims.get("FH3", {})
        sap_fh2 = sap.get("joint_inverse_primary_score", {})
        sap_fh3 = (sap.get("hard_safety_gate", {}) or {}).get("target_operational_distribution", {})

        fh2_expectations = {
            "typed_evidence_adapter": "fh2_typed_evidence_relative_crps_diagnostic",
            "typed_evidence_adapter_derives_collapsed_arrays_from_bound_records": True,
            (
                "typed_evidence_adapter_requires_exact_three_component_blocks_and_one_third_weights"
            ): True,
            "typed_evidence_adapter_requires_complete_interval_repeat_and_failure_rosters": True,
            "typed_evidence_adapter_recomputes_design_method_metric_failure_and_score_hashes": True,
            "typed_evidence_adapter_parent_method_failure_rule": (
                "ANY_REGISTERED_COMPONENT_INTERVAL_REPEAT_FAILURE_SETS_PARENT_SCORE_TO_FAILED_SCORE"
            ),
            "typed_evidence_adapter_authorizes_confirmatory_inference": False,
        }
        for key, expected in fh2_expectations.items():
            if not _same_exact_scalar(fh2.get(key), expected):
                self.issue(
                    "FH2_TYPED_EVIDENCE_ADAPTER_INVALID",
                    check,
                    FILES["inference"],
                    f"$.claim_specific_inference.FH2.{key}",
                    "the F-H2 typed adapter must bind complete canonical evidence and "
                    "remain non-authorizing",
                )
        for key, expected in (
            ("typed_evidence_adapter", fh2_expectations["typed_evidence_adapter"]),
            (
                "typed_evidence_adapter_parent_method_failure_rule",
                fh2_expectations["typed_evidence_adapter_parent_method_failure_rule"],
            ),
            ("typed_evidence_adapter_authorizes_confirmatory_inference", False),
        ):
            if not _same_exact_scalar(sap_fh2.get(key), expected):
                self.issue(
                    "FH2_TYPED_EVIDENCE_SAP_LINK_INVALID",
                    check,
                    FILES["sap"],
                    f"$.joint_inverse_primary_score.{key}",
                    "the SAP must retain the non-authorizing F-H2 typed evidence adapter",
                )

        fh3_expectations = {
            "typed_evidence_diagnostic_adapter": (
                "fh3_typed_evidence_conditional_cluster_binomial_reference"
            ),
            (
                "typed_adapter_recomputes_conditional_iid_common_p_cluster_binomial_"
                "reference_from_bound_records"
            ): True,
            "typed_adapter_diagnostic_method": (
                "IID_COMMON_P_CLUSTER_BERNOULLI_ONE_SIDED_CLOPPER_PEARSON_REFERENCE_ONLY"
            ),
            "typed_adapter_uses_iid_cluster_binomial_reference": True,
            "typed_adapter_uses_iid_opportunity_level_rule_of_three": False,
            "typed_adapter_verifies_between_cluster_independence": False,
            "typed_adapter_verifies_common_cluster_event_probability": False,
            "typed_adapter_verifies_target_population_sampling_or_transport": False,
            "typed_adapter_verifies_correlation_structure": False,
            "typed_adapter_establishes_population_risk_upper_bound": False,
            "typed_adapter_authorizes_risk_threshold_decision": False,
            "typed_reference_satisfies_required_confirmatory_risk_ucb_conjunct": False,
            "typed_adapter_verifies_policy_freeze_chronology": False,
            "typed_adapter_verifies_itt_or_soft_harm_source_evidence": False,
            "typed_adapter_authorizes_confirmatory_inference": False,
        }
        for key, expected in fh3_expectations.items():
            if not _same_exact_scalar(fh3.get(key), expected):
                self.issue(
                    "FH3_CONDITIONAL_BINOMIAL_REFERENCE_MISREPRESENTED",
                    check,
                    FILES["inference"],
                    f"$.claim_specific_inference.FH3.{key}",
                    "the F-H3 adapter may expose only a conditional iid common-p cluster-"
                    "binomial reference and cannot establish a population-risk bound or pass",
                )
        sap_fh3_expectations = {
            "implemented_typed_evidence_diagnostic": (
                "fh3_typed_evidence_conditional_cluster_binomial_reference"
            ),
            "implemented_diagnostic_method": (
                "IID_COMMON_P_CLUSTER_BERNOULLI_ONE_SIDED_CLOPPER_PEARSON_REFERENCE_ONLY"
            ),
            "implemented_reference_aggregates_within_cluster_hard_events": True,
            "implemented_reference_uses_iid_common_p_cluster_binomial_model": True,
            "implemented_reference_model_assumptions_verified": False,
            "implemented_reference_establishes_population_risk_upper_bound": False,
            "implemented_reference_authorizes_risk_threshold_decision": False,
            "implemented_diagnostic_validates_freeze_chronology": False,
            "implemented_diagnostic_authorizes_confirmatory_inference": False,
        }
        for key, expected in sap_fh3_expectations.items():
            if not _same_exact_scalar(sap_fh3.get(key), expected):
                self.issue(
                    "FH3_CONDITIONAL_BINOMIAL_REFERENCE_SAP_INVALID",
                    check,
                    FILES["sap"],
                    f"$.hard_safety_gate.target_operational_distribution.{key}",
                    "the SAP must label the F-H3 computation as a conditional arithmetic "
                    "reference with no population-risk or threshold authority",
                )

    def check_draft_not_resolved(self) -> None:
        check = "draft_candidates_not_gate_resolved"
        candidates = self.require_document("candidates", check)
        readiness = self.require_document("readiness", check)
        if candidates is None or readiness is None:
            return
        admission = candidates.get("admission_boundary", {}) or {}
        for field in (
            "freezes_project_protocol",
            "passes_g0_or_gp0",
            "authorizes_confirmatory_analysis",
            "authorizes_locked_result_access",
            "authorizes_field_control",
        ):
            if admission.get(field) is not False:
                self.issue(
                    "DRAFT_CANDIDATE_AUTHORITY_ESCALATION",
                    check,
                    FILES["candidates"],
                    f"$.admission_boundary.{field}",
                    "a draft candidate cannot freeze, pass a Gate, or authorize "
                    "scientific execution",
                )
        for section in (
            "candidate_primary_task",
            "candidate_binary_endpoint",
            "candidate_measurement_estimand",
            "candidate_continuous_endpoint",
        ):
            record = candidates.get(section, {}) or {}
            if record.get("frozen") is not False:
                self.issue(
                    "DRAFT_CANDIDATE_MARKED_FROZEN",
                    check,
                    FILES["candidates"],
                    f"$.{section}.frozen",
                    "the P0 scientific candidate remains draft and must not be marked frozen",
                )

        resolved = readiness.get("resolved")
        if not isinstance(resolved, list) or not all(isinstance(item, str) for item in resolved):
            self.issue(
                "G0_RESOLVED_NOT_STRING_LIST",
                check,
                FILES["readiness"],
                "$.resolved",
                "G0 resolved entries must be a list of strings",
            )
            return
        marker_values = {
            "candidate",
            _normalise_text((candidates.get("candidate_primary_task", {}) or {}).get("task_id")),
            _normalise_text(
                (candidates.get("candidate_primary_task", {}) or {}).get("registered_endpoint_id")
            ),
            "incident aware prognosis",
            "incident aware spillback prognosis",
            "equal typed weights",
            "cycle safe upstream spillback",
            "t0 semantics",
        }
        marker_values.discard("")
        for index, entry in enumerate(resolved):
            text = _normalise_text(entry)
            if any(marker in text for marker in marker_values):
                self.issue(
                    "DRAFT_CANDIDATE_APPEARS_GATE_RESOLVED",
                    check,
                    FILES["readiness"],
                    f"$.resolved[{index}]",
                    "draft scientific-candidate content must not appear in the G0 resolved list",
                )

        draft_section = readiness.get("draft_candidates_not_gate_resolved")
        draft_text = _normalise_text(
            " ".join(str(item) for item in draft_section) if isinstance(draft_section, list) else ""
        )
        if not (
            isinstance(draft_section, list)
            and draft_section
            and "draft" in draft_text
            and "independently frozen" in draft_text
            and "signoff" in draft_text
            and any(negation in draft_text for negation in ("not", "neither", "none"))
        ):
            self.issue(
                "DRAFT_CANDIDATE_DISCLOSURE_INCOMPLETE",
                check,
                FILES["readiness"],
                "$.draft_candidates_not_gate_resolved",
                "readiness report must segregate candidates as draft, unfrozen, and unsigned",
            )


def validate_p0_scientific_semantics(root: Path = ROOT) -> dict[str, Any]:
    """Return a deterministic fail-closed scientific-semantic validation report."""

    return _Validator(Path(root)).run()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="repository root containing the governed files (default: this repository)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="return exit status 1 when validation is not valid",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    result = validate_p0_scientific_semantics(args.root)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 1 if args.strict and not result["valid"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
