"""Typed, non-authorizing evidence adapters for the F-H2 and F-H3 diagnostics.

These adapters close narrow software trust boundaries that scalar/array helpers
cannot close.  They validate canonical records, recompute every cross-record
digest, enforce complete registered rosters and derive diagnostic inputs from
the bound records.  They do not validate institutional freeze chronology,
authorize confirmatory inference, or replace the unresolved finite-cluster
methods in the statistical analysis plan.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import stats

from .paired_inference import (
    FH3_HARD_SAFETY_ENDPOINTS,
    FH2RelativeCRPSDiagnosticSummary,
    FH3RawInputConjunctiveSummary,
    fh2_equal_parent_cluster_relative_crps_diagnostic,
    fh3_raw_input_structural_conjunction,
)

FH2_MARGINAL_COMPONENTS = (
    "network_state",
    "supply_loss_severity",
    "recovery_trajectory",
)
_MAX_RECORD_BYTES = 16_000_000
_FH2_DESIGN_SCHEMA = "FH2-SCIENTIFIC-DESIGN-v0.1"
_FH2_METHOD_PAIR_SCHEMA = "FH2-METHOD-PAIR-v0.1"
_FH2_METRIC_SCHEMA = "FH2-MARGINAL-CRPS-METRIC-v0.1"
_FH2_FAILURE_SCHEMA = "FH2-FAILURE-ROSTER-v0.1"
_FH2_SCORE_SCHEMA = "FH2-MARGINAL-CRPS-SCORE-ROWS-v0.1"
_FH3_POLICY_SCHEMA = "FH3-OPERATIONAL-RISK-POLICY-v0.1"
_FH3_DESIGN_SCHEMA = "FH3-SCIENTIFIC-DESIGN-v0.1"
_FH3_METHOD_PAIR_SCHEMA = "FH3-METHOD-PAIR-v0.1"
_FH3_EXPOSURE_SCHEMA = "FH3-TARGET-OPERATIONAL-EXPOSURE-v0.1"
_FH3_EVENT_SCHEMA = "FH3-TARGET-OPERATIONAL-HARD-EVENTS-v0.1"
_FH3_STRESS_ROSTER_SCHEMA = "FH3-STRESS-SCENARIO-ROSTER-v0.1"
_FH3_STRESS_SCHEMA = "FH3-STRESS-HARD-EVENTS-v0.1"
_FH3_ITT_SOURCE_SCHEMA = "FH3-ITT-SOURCE-RESULT-v0.1"
_FH3_SOFT_HARM_SOURCE_SCHEMA = "FH3-SOFT-HARM-SOURCE-RESULT-v0.1"
_FH3_ITT_SCHEMA = "FH3-ITT-DIAGNOSTIC-v0.1"
_FH3_SOFT_HARM_SCHEMA = "FH3-SOFT-HARM-DIAGNOSTIC-v0.1"
_FH3_SOURCE_STATUS = "INTERNAL_RECORD_ONLY_NOT_EXTERNALLY_VERIFIED"
_SAFE_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")


def _reject_nonfinite_json(value: str) -> None:
    raise ValueError(f"non-finite JSON token is forbidden: {value}")


def _canonical_record(name: str, raw: bytes) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError(f"{name} must be exact artifact bytes")
    if not raw or len(raw) > _MAX_RECORD_BYTES:
        raise ValueError(f"{name} must be non-empty and bounded")
    try:
        payload = json.loads(raw.decode("utf-8"), parse_constant=_reject_nonfinite_json)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{name} must be valid UTF-8 JSON") from exc
    if type(payload) is not dict:
        raise ValueError(f"{name} must contain a JSON object")
    canonical = (
        json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    if canonical != raw:
        raise ValueError(f"{name} must use canonical JSON bytes")
    return payload


def _exact_keys(name: str, payload: dict[str, Any], expected: set[str]) -> None:
    if set(payload) != expected:
        raise ValueError(f"{name} has an unexpected schema")


def _identifier(name: str, value: Any) -> str:
    if type(value) is not str or not value:
        raise ValueError(f"{name} must be a non-empty string")
    if value != value.strip():
        raise ValueError(f"{name} must not contain leading or trailing whitespace")
    if unicodedata.normalize("NFC", value) != value:
        raise ValueError(f"{name} must already use Unicode NFC normalization")
    if any(unicodedata.category(character).startswith("C") for character in value):
        raise ValueError(f"{name} must not contain Unicode control characters")
    if _SAFE_IDENTIFIER.fullmatch(value) is None:
        raise ValueError(f"{name} must use 1-128 conservative ASCII identifier characters")
    return value


def _identifier_list(name: str, value: Any) -> tuple[str, ...]:
    if type(value) is not list or not value:
        raise ValueError(f"{name} must be a non-empty identifier array")
    result = tuple(_identifier(name, item) for item in value)
    if len(set(result)) != len(result):
        raise ValueError(f"{name} must not contain duplicates")
    return result


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _bound_sha(name: str, value: Any, expected: str) -> None:
    if type(value) is not str or value != expected:
        raise ValueError(f"{name} does not bind the supplied exact record bytes")


def _finite_number(name: str, value: Any, *, minimum: float | None = None) -> float:
    if type(value) not in (int, float):
        raise TypeError(f"{name} must be numeric")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and number < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return number


def _bool_map(name: str, value: Any, keys: tuple[str, ...]) -> dict[str, bool]:
    if type(value) is not dict or set(value) != set(keys):
        raise ValueError(f"{name} must contain the three ordered F-H2 components")
    if any(type(item) is not bool for item in value.values()):
        raise TypeError(f"{name} values must be boolean")
    return dict(value)


def _score_map(
    name: str,
    value: Any,
    success: dict[str, bool],
    *,
    failed_score: float,
) -> dict[str, float | None]:
    if type(value) is not dict or set(value) != set(FH2_MARGINAL_COMPONENTS):
        raise ValueError(f"{name} must contain the three ordered F-H2 components")
    result: dict[str, float | None] = {}
    for component in FH2_MARGINAL_COMPONENTS:
        score = value[component]
        if success[component]:
            number = _finite_number(f"{name}.{component}", score, minimum=0.0)
            if number > failed_score:
                raise ValueError("a successful F-H2 CRPS cannot be worse than failed_score")
            result[component] = number
        else:
            if score is not None:
                raise ValueError("a failed F-H2 component must retain null raw score evidence")
            result[component] = None
    return result


@dataclass(frozen=True, slots=True)
class _FH2Design:
    parent_ids: tuple[str, ...]
    inference_ids: tuple[str, ...]
    intervals_by_parent: tuple[tuple[str, ...], ...]
    repeat_roster: tuple[str, ...]

    @property
    def coordinates(self) -> tuple[tuple[str, str, str], ...]:
        return tuple(
            (parent_id, interval_id, repeat_id)
            for parent_id, intervals in zip(self.parent_ids, self.intervals_by_parent, strict=True)
            for interval_id in intervals
            for repeat_id in self.repeat_roster
        )


def _fh2_design(payload: dict[str, Any]) -> _FH2Design:
    _exact_keys(
        "F-H2 scientific-design record",
        payload,
        {
            "confirmatory_authorized",
            "parent_event_clusters",
            "primary_population_status",
            "repeat_roster",
            "schema_version",
            "target_event_class",
        },
    )
    if payload["schema_version"] != _FH2_DESIGN_SCHEMA:
        raise ValueError("unsupported F-H2 scientific-design schema")
    if payload["target_event_class"] != "UNPLANNED_ABRUPT_LOCALIZED_SUPPLY_LOSS":
        raise ValueError("F-H2 primary evidence requires the unplanned supply-loss population")
    if payload["primary_population_status"] != "DRAFT_CANDIDATE_NOT_FROZEN":
        raise ValueError("this diagnostic accepts only the explicit draft population status")
    if payload["confirmatory_authorized"] is not False:
        raise ValueError("F-H2 typed diagnostic records cannot authorize confirmation")
    repeats = _identifier_list("F-H2 repeat_roster", payload["repeat_roster"])
    clusters = payload["parent_event_clusters"]
    if type(clusters) is not list or not clusters:
        raise ValueError("F-H2 design requires parent event clusters")
    parent_ids: list[str] = []
    inference_ids: list[str] = []
    intervals_by_parent: list[tuple[str, ...]] = []
    all_intervals: list[str] = []
    for cluster in clusters:
        if type(cluster) is not dict:
            raise ValueError("F-H2 parent cluster records must be objects")
        _exact_keys(
            "F-H2 parent cluster",
            cluster,
            {"inference_cluster_id", "interval_ids", "parent_event_cluster_id"},
        )
        parent_ids.append(
            _identifier("parent_event_cluster_id", cluster["parent_event_cluster_id"])
        )
        inference_ids.append(_identifier("inference_cluster_id", cluster["inference_cluster_id"]))
        intervals = _identifier_list("interval_ids", cluster["interval_ids"])
        intervals_by_parent.append(intervals)
        all_intervals.extend(intervals)
    if len(set(parent_ids)) != len(parent_ids):
        raise ValueError("F-H2 parent event cluster identifiers must be unique")
    if len(set(all_intervals)) != len(all_intervals):
        raise ValueError("F-H2 interval identifiers must be globally unique")
    return _FH2Design(
        parent_ids=tuple(parent_ids),
        inference_ids=tuple(inference_ids),
        intervals_by_parent=tuple(intervals_by_parent),
        repeat_roster=repeats,
    )


def _fh2_method_pair(payload: dict[str, Any]) -> None:
    _exact_keys(
        "F-H2 method-pair record",
        payload,
        {
            "candidate_method_id",
            "comparator_method_id",
            "confirmatory_authorized",
            "schema_version",
            "status",
        },
    )
    if payload["schema_version"] != _FH2_METHOD_PAIR_SCHEMA:
        raise ValueError("unsupported F-H2 method-pair schema")
    candidate = _identifier("candidate_method_id", payload["candidate_method_id"])
    comparator = _identifier("comparator_method_id", payload["comparator_method_id"])
    if candidate == comparator:
        raise ValueError("candidate and comparator method identifiers must differ")
    if payload["status"] != "DRAFT_NOT_ADMITTED" or payload["confirmatory_authorized"] is not False:
        raise ValueError("F-H2 method-pair record must remain non-authorizing")


def _fh2_metric(payload: dict[str, Any]) -> float:
    _exact_keys(
        "F-H2 metric-definition record",
        payload,
        {
            "component_weights",
            "components",
            "confirmatory_authorized",
            "direction",
            "failed_score",
            "metric",
            "missing_component_rule",
            "parent_method_failure_rule",
            "schema_version",
        },
    )
    if payload["schema_version"] != _FH2_METRIC_SCHEMA:
        raise ValueError("unsupported F-H2 metric-definition schema")
    if type(payload["components"]) is not list or tuple(payload["components"]) != (
        FH2_MARGINAL_COMPONENTS
    ):
        raise ValueError("F-H2 metric components differ from the exact three-block definition")
    expected_weights = [
        {"component": component, "denominator": 3, "numerator": 1}
        for component in FH2_MARGINAL_COMPONENTS
    ]
    weights = payload["component_weights"]
    weights_well_typed = bool(
        type(weights) is list
        and len(weights) == len(expected_weights)
        and all(
            type(weight) is dict
            and set(weight) == {"component", "denominator", "numerator"}
            and type(weight["component"]) is str
            and type(weight["denominator"]) is int
            and type(weight["numerator"]) is int
            for weight in weights
        )
    )
    if not weights_well_typed or weights != expected_weights:
        raise ValueError("F-H2 requires exact rational one-third component weights")
    if payload["metric"] != "CRPS" or payload["direction"] != "LOWER_IS_BETTER":
        raise ValueError("F-H2 typed evidence requires lower-is-better marginal CRPS")
    if payload["missing_component_rule"] != "FAIL_CLOSED_NO_RENORMALIZATION":
        raise ValueError("F-H2 missing component evidence must fail closed without renormalizing")
    if (
        payload["parent_method_failure_rule"]
        != "ANY_REGISTERED_COMPONENT_INTERVAL_REPEAT_FAILURE_SETS_PARENT_SCORE_TO_FAILED_SCORE"
    ):
        raise ValueError("unsupported F-H2 parent failure rule")
    if payload["confirmatory_authorized"] is not False:
        raise ValueError("F-H2 metric definition cannot authorize confirmation")
    return _finite_number("F-H2 failed_score", payload["failed_score"], minimum=0.0)


def _fh2_bound_record(
    name: str,
    payload: dict[str, Any],
    *,
    schema: str,
    design_sha: str,
    method_sha: str,
    metric_sha: str,
    extra_keys: set[str],
) -> None:
    _exact_keys(
        name,
        payload,
        {
            "confirmatory_authorized",
            "method_pair_sha256",
            "metric_definition_sha256",
            "schema_version",
            "scientific_design_sha256",
            *extra_keys,
        },
    )
    if payload["schema_version"] != schema:
        raise ValueError(f"unsupported {name} schema")
    if payload["confirmatory_authorized"] is not False:
        raise ValueError(f"{name} cannot authorize confirmation")
    _bound_sha("scientific_design_sha256", payload["scientific_design_sha256"], design_sha)
    _bound_sha("method_pair_sha256", payload["method_pair_sha256"], method_sha)
    _bound_sha("metric_definition_sha256", payload["metric_definition_sha256"], metric_sha)


@dataclass(frozen=True, slots=True)
class FH2TypedEvidenceDiagnosticSummary:
    """F-H2 diagnostic derived from complete canonical interval/repeat evidence."""

    diagnostic: FH2RelativeCRPSDiagnosticSummary
    scientific_design_sha256: str
    method_pair_sha256: str
    metric_definition_sha256: str
    failure_roster_sha256: str
    score_record_sha256: str
    parent_event_cluster_ids: tuple[str, ...]
    candidate_failed_parent_event_cluster_ids: tuple[str, ...]
    comparator_failed_parent_event_cluster_ids: tuple[str, ...]
    n_registered_interval_repeat_rows: int

    @property
    def internal_record_hash_bindings_verified(self) -> bool:
        return True

    @property
    def exact_component_weights(self) -> tuple[tuple[int, int], ...]:
        return ((1, 3), (1, 3), (1, 3))

    @property
    def confirmatory_inference_authorized(self) -> bool:
        return False

    @property
    def establishes_scientific_evidence_by_itself(self) -> bool:
        return False


def fh2_typed_evidence_relative_crps_diagnostic(
    scientific_design_record: bytes,
    method_pair_record: bytes,
    metric_definition_record: bytes,
    failure_roster_record: bytes,
    score_record: bytes,
    *,
    minimum_relative_improvement: float,
    minimum_comparator_mean_crps_for_ratio: float,
    minimum_inference_clusters: int,
    alpha: float,
) -> FH2TypedEvidenceDiagnosticSummary:
    """Validate F-H2 evidence, collapse intervals/repeats and run the ratio diagnostic.

    Any failed registered component makes that method's complete parent-event-
    cluster score equal the recorded draft failed score.  Complete successful parents
    average every registered interval and repeat within each component before
    applying the exact one-third component weights.  Parent clusters then receive
    equal weight irrespective of their interval counts.
    """

    checked_minimum_relative_improvement = _finite_number(
        "minimum_relative_improvement", minimum_relative_improvement
    )
    if not 0.0 <= checked_minimum_relative_improvement < 1.0:
        raise ValueError("minimum_relative_improvement must lie in [0, 1)")
    checked_minimum_comparator_mean = _finite_number(
        "minimum_comparator_mean_crps_for_ratio",
        minimum_comparator_mean_crps_for_ratio,
    )
    if checked_minimum_comparator_mean <= 0.0:
        raise ValueError("minimum_comparator_mean_crps_for_ratio must be strictly positive")
    if type(minimum_inference_clusters) is not int:
        raise TypeError("minimum_inference_clusters must be an exact integer")
    if minimum_inference_clusters < 2:
        raise ValueError("minimum_inference_clusters must be at least two")
    checked_alpha = _finite_number("alpha", alpha)
    if not 0.0 < checked_alpha < 0.5:
        raise ValueError("alpha must lie strictly between zero and one half")

    design_payload = _canonical_record("scientific_design_record", scientific_design_record)
    method_payload = _canonical_record("method_pair_record", method_pair_record)
    metric_payload = _canonical_record("metric_definition_record", metric_definition_record)
    failure_payload = _canonical_record("failure_roster_record", failure_roster_record)
    score_payload = _canonical_record("score_record", score_record)
    design = _fh2_design(design_payload)
    _fh2_method_pair(method_payload)
    failed_score = _fh2_metric(metric_payload)
    design_sha = _sha256(scientific_design_record)
    method_sha = _sha256(method_pair_record)
    metric_sha = _sha256(metric_definition_record)
    _fh2_bound_record(
        "F-H2 failure-roster record",
        failure_payload,
        schema=_FH2_FAILURE_SCHEMA,
        design_sha=design_sha,
        method_sha=method_sha,
        metric_sha=metric_sha,
        extra_keys={"rows"},
    )
    failure_sha = _sha256(failure_roster_record)
    _fh2_bound_record(
        "F-H2 score record",
        score_payload,
        schema=_FH2_SCORE_SCHEMA,
        design_sha=design_sha,
        method_sha=method_sha,
        metric_sha=metric_sha,
        extra_keys={"failure_roster_sha256", "rows"},
    )
    _bound_sha("failure_roster_sha256", score_payload["failure_roster_sha256"], failure_sha)

    expected_coordinates = design.coordinates
    failure_rows = failure_payload["rows"]
    score_rows = score_payload["rows"]
    if type(failure_rows) is not list or type(score_rows) is not list:
        raise ValueError("F-H2 row collections must be arrays")
    if len(failure_rows) != len(expected_coordinates) or len(score_rows) != len(
        expected_coordinates
    ):
        raise ValueError("F-H2 records must cover the complete interval-repeat roster exactly")

    candidate_values: dict[str, dict[str, list[float]]] = {
        parent: {component: [] for component in FH2_MARGINAL_COMPONENTS}
        for parent in design.parent_ids
    }
    comparator_values: dict[str, dict[str, list[float]]] = {
        parent: {component: [] for component in FH2_MARGINAL_COMPONENTS}
        for parent in design.parent_ids
    }
    candidate_parent_ok = {parent: True for parent in design.parent_ids}
    comparator_parent_ok = {parent: True for parent in design.parent_ids}
    for expected, failure_row, score_row in zip(
        expected_coordinates, failure_rows, score_rows, strict=True
    ):
        if type(failure_row) is not dict or type(score_row) is not dict:
            raise ValueError("F-H2 rows must be objects")
        _exact_keys(
            "F-H2 failure row",
            failure_row,
            {
                "candidate_component_success",
                "comparator_component_success",
                "interval_id",
                "parent_event_cluster_id",
                "repeat_id",
            },
        )
        _exact_keys(
            "F-H2 score row",
            score_row,
            {
                "candidate_component_crps",
                "comparator_component_crps",
                "interval_id",
                "parent_event_cluster_id",
                "repeat_id",
            },
        )
        coordinates = tuple(
            failure_row[key]
            for key in (
                "parent_event_cluster_id",
                "interval_id",
                "repeat_id",
            )
        )
        score_coordinates = tuple(
            score_row[key]
            for key in (
                "parent_event_cluster_id",
                "interval_id",
                "repeat_id",
            )
        )
        if coordinates != expected or score_coordinates != expected:
            raise ValueError("F-H2 rows must follow the exact registered coordinate roster")
        parent_id = expected[0]
        candidate_success = _bool_map(
            "candidate_component_success",
            failure_row["candidate_component_success"],
            FH2_MARGINAL_COMPONENTS,
        )
        comparator_success = _bool_map(
            "comparator_component_success",
            failure_row["comparator_component_success"],
            FH2_MARGINAL_COMPONENTS,
        )
        candidate_scores = _score_map(
            "candidate_component_crps",
            score_row["candidate_component_crps"],
            candidate_success,
            failed_score=failed_score,
        )
        comparator_scores = _score_map(
            "comparator_component_crps",
            score_row["comparator_component_crps"],
            comparator_success,
            failed_score=failed_score,
        )
        candidate_parent_ok[parent_id] &= all(candidate_success.values())
        comparator_parent_ok[parent_id] &= all(comparator_success.values())
        for component in FH2_MARGINAL_COMPONENTS:
            if candidate_scores[component] is not None:
                candidate_values[parent_id][component].append(candidate_scores[component])
            if comparator_scores[component] is not None:
                comparator_values[parent_id][component].append(comparator_scores[component])

    def collapsed_score(parent_id: str, values: dict[str, dict[str, list[float]]]) -> float:
        component_means = []
        for component in FH2_MARGINAL_COMPONENTS:
            component_values = values[parent_id][component]
            if not component_values:
                return failed_score
            component_means.append(math.fsum(component_values) / len(component_values))
        return math.fsum(component_means) / 3.0

    candidate_parent_scores = np.asarray(
        [collapsed_score(parent, candidate_values) for parent in design.parent_ids],
        dtype=np.float64,
    )
    comparator_parent_scores = np.asarray(
        [collapsed_score(parent, comparator_values) for parent in design.parent_ids],
        dtype=np.float64,
    )
    candidate_success_array = np.asarray(
        [candidate_parent_ok[parent] for parent in design.parent_ids], dtype=np.bool_
    )
    comparator_success_array = np.asarray(
        [comparator_parent_ok[parent] for parent in design.parent_ids], dtype=np.bool_
    )
    diagnostic = fh2_equal_parent_cluster_relative_crps_diagnostic(
        candidate_parent_scores,
        comparator_parent_scores,
        candidate_success=candidate_success_array,
        comparator_success=comparator_success_array,
        failed_score=failed_score,
        parent_event_cluster_ids=design.parent_ids,
        inference_cluster_ids=design.inference_ids,
        minimum_relative_improvement=checked_minimum_relative_improvement,
        minimum_comparator_mean_crps_for_ratio=checked_minimum_comparator_mean,
        minimum_inference_clusters=minimum_inference_clusters,
        alpha=checked_alpha,
    )
    return FH2TypedEvidenceDiagnosticSummary(
        diagnostic=diagnostic,
        scientific_design_sha256=design_sha,
        method_pair_sha256=method_sha,
        metric_definition_sha256=metric_sha,
        failure_roster_sha256=failure_sha,
        score_record_sha256=_sha256(score_record),
        parent_event_cluster_ids=design.parent_ids,
        candidate_failed_parent_event_cluster_ids=tuple(
            parent for parent in design.parent_ids if not candidate_parent_ok[parent]
        ),
        comparator_failed_parent_event_cluster_ids=tuple(
            parent for parent in design.parent_ids if not comparator_parent_ok[parent]
        ),
        n_registered_interval_repeat_rows=len(expected_coordinates),
    )


def _fh3_hard_counts(name: str, value: Any, *, binary: bool = False) -> dict[str, int]:
    ordered_endpoints = tuple(sorted(FH3_HARD_SAFETY_ENDPOINTS))
    if type(value) is not dict or tuple(value) != ordered_endpoints:
        raise ValueError(f"{name} must contain the five ordered F-H3 hard endpoints")
    if any(
        isinstance(item, bool) or not isinstance(item, int) or item < 0 for item in value.values()
    ):
        raise ValueError(f"{name} values must be non-negative integer counts")
    if binary and any(item > 1 for item in value.values()):
        raise ValueError(f"{name} values must be binary cluster-level event indicators")
    return dict(value)


def _fh3_design(payload: dict[str, Any], *, policy_sha: str) -> None:
    _exact_keys(
        "F-H3 scientific-design record",
        payload,
        {
            "confirmatory_authorized",
            "risk_policy_sha256",
            "schema_version",
            "status",
            "target_population",
        },
    )
    if payload["schema_version"] != _FH3_DESIGN_SCHEMA:
        raise ValueError("unsupported F-H3 scientific-design schema")
    _bound_sha("risk_policy_sha256", payload["risk_policy_sha256"], policy_sha)
    if payload["target_population"] != "REGISTERED_TARGET_OPERATIONAL_CLUSTERS":
        raise ValueError("unsupported F-H3 target population")
    if payload["status"] != "DRAFT_CANDIDATE_NOT_FROZEN":
        raise ValueError("this adapter accepts only an explicit draft F-H3 design")
    if payload["confirmatory_authorized"] is not False:
        raise ValueError("F-H3 scientific-design records cannot authorize confirmation")


def _fh3_method_pair(payload: dict[str, Any], *, policy_sha: str, design_sha: str) -> None:
    _exact_keys(
        "F-H3 method-pair record",
        payload,
        {
            "candidate_method_id",
            "comparator_method_id",
            "confirmatory_authorized",
            "risk_policy_sha256",
            "schema_version",
            "scientific_design_sha256",
            "status",
        },
    )
    if payload["schema_version"] != _FH3_METHOD_PAIR_SCHEMA:
        raise ValueError("unsupported F-H3 method-pair schema")
    _bound_sha("risk_policy_sha256", payload["risk_policy_sha256"], policy_sha)
    _bound_sha("scientific_design_sha256", payload["scientific_design_sha256"], design_sha)
    candidate = _identifier("candidate_method_id", payload["candidate_method_id"])
    comparator = _identifier("comparator_method_id", payload["comparator_method_id"])
    if candidate == comparator:
        raise ValueError("candidate and comparator method identifiers must differ")
    if payload["status"] != "DRAFT_NOT_ADMITTED":
        raise ValueError("this adapter accepts only an explicit draft F-H3 method pair")
    if payload["confirmatory_authorized"] is not False:
        raise ValueError("F-H3 method-pair records cannot authorize confirmation")


def _fh3_bound_record(
    name: str,
    payload: dict[str, Any],
    *,
    schema: str,
    policy_sha: str,
    design_sha: str,
    method_sha: str,
    extra_keys: set[str],
) -> None:
    _exact_keys(
        name,
        payload,
        {
            "confirmatory_authorized",
            "method_pair_sha256",
            "risk_policy_sha256",
            "schema_version",
            "scientific_design_sha256",
            *extra_keys,
        },
    )
    if payload["schema_version"] != schema:
        raise ValueError(f"unsupported {name} schema")
    if payload["confirmatory_authorized"] is not False:
        raise ValueError(f"{name} cannot authorize confirmation")
    _bound_sha("risk_policy_sha256", payload["risk_policy_sha256"], policy_sha)
    _bound_sha("scientific_design_sha256", payload["scientific_design_sha256"], design_sha)
    _bound_sha("method_pair_sha256", payload["method_pair_sha256"], method_sha)


@dataclass(frozen=True, slots=True)
class FH3TypedEvidenceConditionalReferenceSummary:
    """Non-authorizing arithmetic reference recomputed from bound F-H3 records."""

    raw_structural_summary: FH3RawInputConjunctiveSummary
    cluster_level_hard_event_count: int
    target_operational_cluster_count: int
    conditional_iid_common_p_cluster_bernoulli_cp_upper_reference: float
    conditional_reference_at_or_below_recorded_draft_threshold: bool
    bound_records_satisfy_draft_arithmetic_conditions: bool
    bound_stress_records_contain_zero_hard_event_counts: bool
    bound_operational_records_contain_zero_hard_event_indicators: bool
    itt_source_record_declares_benefit_criterion_satisfied: bool
    soft_harm_source_record_declares_all_noninferiority_criteria_satisfied: bool
    risk_policy_sha256: str
    scientific_design_sha256: str
    method_pair_sha256: str
    operational_exposure_sha256: str
    operational_event_sha256: str
    stress_roster_sha256: str
    stress_event_sha256: str
    itt_source_result_sha256: str
    soft_harm_source_result_sha256: str
    itt_diagnostic_sha256: str
    soft_harm_diagnostic_sha256: str

    @property
    def conditional_reference_method(self) -> str:
        return "iid_common_p_cluster_bernoulli_one_sided_clopper_pearson_reference_only"

    @property
    def reference_model_assumptions_verified(self) -> bool:
        return False

    @property
    def population_risk_upper_bound_established(self) -> bool:
        return False

    @property
    def risk_threshold_decision_authorized(self) -> bool:
        return False

    @property
    def policy_freeze_or_chronology_verified(self) -> bool:
        return False

    @property
    def confirmatory_authorized(self) -> bool:
        return False

    @property
    def establishes_scientific_evidence_by_itself(self) -> bool:
        return False

    @property
    def verifies_itt_or_soft_harm_source_evidence(self) -> bool:
        return False

    @property
    def internal_record_hash_bindings_verified(self) -> bool:
        return True

    @property
    def itt_and_soft_harm_source_records_internally_bound(self) -> bool:
        return True

    @property
    def source_evidence_status(self) -> str:
        return "INTERNAL_RECORD_HASH_BINDINGS_ONLY_SOURCE_PROVENANCE_UNVERIFIED"


def _conditional_iid_cluster_binomial_cp_upper_reference(
    cluster_events: int, cluster_count: int, alpha: float
) -> float:
    if cluster_events == cluster_count:
        return 1.0
    upper = float(stats.beta.ppf(1.0 - alpha, cluster_events + 1, cluster_count - cluster_events))
    if not math.isfinite(upper) or not 0.0 <= upper <= 1.0:
        raise FloatingPointError("conditional cluster-binomial reference endpoint is invalid")
    return upper


def fh3_typed_evidence_conditional_cluster_binomial_reference(
    risk_policy_record: bytes,
    scientific_design_record: bytes,
    method_pair_record: bytes,
    operational_exposure_record: bytes,
    operational_event_record: bytes,
    stress_roster_record: bytes,
    stress_event_record: bytes,
    itt_source_result_record: bytes,
    soft_harm_source_result_record: bytes,
    itt_diagnostic_record: bytes,
    soft_harm_diagnostic_record: bytes,
) -> FH3TypedEvidenceConditionalReferenceSummary:
    """Recompute an iid common-p cluster-Bernoulli arithmetic reference.

    Each bound cluster record is reduced to a composite indicator for any of
    the five hard endpoints.  The beta quantile is a Clopper--Pearson endpoint
    only conditional on independent common-probability cluster Bernoulli
    sampling.  This adapter verifies neither that model nor target-population
    sampling/transport, correlation structure, or pre-outcome freeze.  The
    returned number is therefore not a population-risk upper bound and cannot
    produce a scientific pass.
    """

    policy = _canonical_record("risk_policy_record", risk_policy_record)
    _exact_keys(
        "F-H3 risk-policy record",
        policy,
        {
            "alpha",
            "between_cluster_independence_verified",
            "common_cluster_event_probability_verified",
            "confirmatory_authorized",
            "correlation_structure_frozen",
            "exposure_unit",
            "independent_freeze_evidence_available",
            "maximum_acceptable_operational_risk",
            "method",
            "schema_version",
            "status",
            "target_population_sampling_or_transport_verified",
        },
    )
    if policy["schema_version"] != _FH3_POLICY_SCHEMA:
        raise ValueError("unsupported F-H3 risk-policy schema")
    if (
        policy["method"]
        != "IID_COMMON_P_CLUSTER_BERNOULLI_ONE_SIDED_CLOPPER_PEARSON_REFERENCE_ONLY"
    ):
        raise ValueError("unsupported F-H3 conditional reference method")
    if policy["exposure_unit"] != "REGISTERED_TARGET_OPERATIONAL_CLUSTER_COMPOSITE_INDICATOR":
        raise ValueError("F-H3 reference unit must be a registered cluster composite indicator")
    if policy["status"] != "DRAFT_CANDIDATE_NOT_FROZEN":
        raise ValueError("this adapter accepts only an explicit draft risk policy")
    if policy["independent_freeze_evidence_available"] is not False:
        raise ValueError("the diagnostic record cannot self-assert independent freeze evidence")
    for field in (
        "between_cluster_independence_verified",
        "common_cluster_event_probability_verified",
        "correlation_structure_frozen",
        "target_population_sampling_or_transport_verified",
    ):
        if policy[field] is not False:
            raise ValueError("the reference policy cannot self-assert model or sampling evidence")
    if policy["confirmatory_authorized"] is not False:
        raise ValueError("the F-H3 risk-policy record cannot authorize confirmation")
    alpha = _finite_number("F-H3 alpha", policy["alpha"])
    if not 0.0 < alpha < 0.5:
        raise ValueError("F-H3 alpha must lie strictly between zero and one half")
    maximum_risk = _finite_number(
        "maximum_acceptable_operational_risk",
        policy["maximum_acceptable_operational_risk"],
        minimum=0.0,
    )
    if maximum_risk >= 1.0:
        raise ValueError("maximum acceptable operational risk must be below one")
    policy_sha = _sha256(risk_policy_record)

    design = _canonical_record("scientific_design_record", scientific_design_record)
    _fh3_design(design, policy_sha=policy_sha)
    design_sha = _sha256(scientific_design_record)

    method = _canonical_record("method_pair_record", method_pair_record)
    _fh3_method_pair(method, policy_sha=policy_sha, design_sha=design_sha)
    method_sha = _sha256(method_pair_record)

    exposure = _canonical_record("operational_exposure_record", operational_exposure_record)
    _fh3_bound_record(
        "F-H3 operational-exposure record",
        exposure,
        schema=_FH3_EXPOSURE_SCHEMA,
        policy_sha=policy_sha,
        design_sha=design_sha,
        method_sha=method_sha,
        extra_keys={"cluster_ids", "complete_roster"},
    )
    if exposure["complete_roster"] is not True:
        raise ValueError("F-H3 operational exposure roster must be complete")
    cluster_ids = _identifier_list("target-operational cluster_ids", exposure["cluster_ids"])
    exposure_sha = _sha256(operational_exposure_record)

    operational = _canonical_record("operational_event_record", operational_event_record)
    _fh3_bound_record(
        "F-H3 operational-event record",
        operational,
        schema=_FH3_EVENT_SCHEMA,
        policy_sha=policy_sha,
        design_sha=design_sha,
        method_sha=method_sha,
        extra_keys={"operational_exposure_sha256", "rows"},
    )
    _bound_sha(
        "operational_exposure_sha256",
        operational["operational_exposure_sha256"],
        exposure_sha,
    )
    operational_rows = operational["rows"]
    if type(operational_rows) is not list or len(operational_rows) != len(cluster_ids):
        raise ValueError("F-H3 operational events must cover every registered cluster once")
    endpoint_totals = {endpoint: 0 for endpoint in FH3_HARD_SAFETY_ENDPOINTS}
    positive_clusters = 0
    ordered_endpoints = tuple(sorted(FH3_HARD_SAFETY_ENDPOINTS))
    for cluster_id, row in zip(cluster_ids, operational_rows, strict=True):
        if type(row) is not dict:
            raise ValueError("F-H3 operational-event rows must be objects")
        _exact_keys(
            "F-H3 operational-event row",
            row,
            {"cluster_id", "evaluable", "hard_event_counts", "missingness_status"},
        )
        if row["cluster_id"] != cluster_id:
            raise ValueError("F-H3 operational-event rows must follow the exposure roster")
        if type(row["evaluable"]) is not bool:
            raise TypeError("F-H3 operational-event evaluable must be boolean")
        if row["evaluable"] is not True:
            raise ValueError("a non-evaluable operational cluster cannot be encoded as zero")
        if row["missingness_status"] != "COMPLETE_OBSERVED":
            raise ValueError("F-H3 operational hard endpoints must be completely observed")
        counts = _fh3_hard_counts("hard_event_counts", row["hard_event_counts"], binary=True)
        positive_clusters += int(any(counts.values()))
        for endpoint in ordered_endpoints:
            endpoint_totals[endpoint] += counts[endpoint]

    stress_roster = _canonical_record("stress_roster_record", stress_roster_record)
    _fh3_bound_record(
        "F-H3 stress-scenario-roster record",
        stress_roster,
        schema=_FH3_STRESS_ROSTER_SCHEMA,
        policy_sha=policy_sha,
        design_sha=design_sha,
        method_sha=method_sha,
        extra_keys={
            "complete_roster",
            "independent_freeze_evidence_available",
            "scenario_ids",
            "status",
        },
    )
    if stress_roster["complete_roster"] is not True:
        raise ValueError("F-H3 stress scenario roster must be complete")
    if stress_roster["independent_freeze_evidence_available"] is not False:
        raise ValueError("the stress roster cannot self-assert independent freeze evidence")
    if stress_roster["status"] != "DRAFT_CANDIDATE_NOT_FROZEN":
        raise ValueError("this adapter accepts only an explicit draft stress roster")
    stress_ids = _identifier_list("F-H3 stress scenario_ids", stress_roster["scenario_ids"])
    stress_roster_sha = _sha256(stress_roster_record)

    stress = _canonical_record("stress_event_record", stress_event_record)
    _fh3_bound_record(
        "F-H3 stress-event record",
        stress,
        schema=_FH3_STRESS_SCHEMA,
        policy_sha=policy_sha,
        design_sha=design_sha,
        method_sha=method_sha,
        extra_keys={"rows", "stress_roster_sha256"},
    )
    _bound_sha("stress_roster_sha256", stress["stress_roster_sha256"], stress_roster_sha)
    stress_rows = stress["rows"]
    if type(stress_rows) is not list or len(stress_rows) != len(stress_ids):
        raise ValueError("F-H3 stress events must cover every registered scenario once")
    stress_totals = {endpoint: 0 for endpoint in FH3_HARD_SAFETY_ENDPOINTS}
    for scenario_id, row in zip(stress_ids, stress_rows, strict=True):
        if type(row) is not dict:
            raise ValueError("F-H3 stress-event rows must be objects")
        _exact_keys(
            "F-H3 stress-event row",
            row,
            {"evaluable", "hard_event_counts", "missingness_status", "scenario_id"},
        )
        if row["scenario_id"] != scenario_id:
            raise ValueError("F-H3 stress-event rows must follow the stress roster")
        if type(row["evaluable"]) is not bool:
            raise TypeError("F-H3 stress-event evaluable must be boolean")
        if row["evaluable"] is not True:
            raise ValueError("a non-evaluable stress scenario cannot be encoded as zero")
        if row["missingness_status"] != "COMPLETE_OBSERVED":
            raise ValueError("F-H3 stress hard endpoints must be completely observed")
        counts = _fh3_hard_counts("hard_event_counts", row["hard_event_counts"])
        for endpoint in ordered_endpoints:
            stress_totals[endpoint] += counts[endpoint]

    itt_source = _canonical_record("itt_source_result_record", itt_source_result_record)
    _fh3_bound_record(
        "F-H3 ITT source-result record",
        itt_source,
        schema=_FH3_ITT_SOURCE_SCHEMA,
        policy_sha=policy_sha,
        design_sha=design_sha,
        method_sha=method_sha,
        extra_keys={"benefit_pass", "source_evidence_status"},
    )
    soft_harm_source = _canonical_record(
        "soft_harm_source_result_record", soft_harm_source_result_record
    )
    _fh3_bound_record(
        "F-H3 soft-harm source-result record",
        soft_harm_source,
        schema=_FH3_SOFT_HARM_SOURCE_SCHEMA,
        policy_sha=policy_sha,
        design_sha=design_sha,
        method_sha=method_sha,
        extra_keys={"all_noninferiority_pass", "source_evidence_status"},
    )
    if (
        type(itt_source["benefit_pass"]) is not bool
        or type(soft_harm_source["all_noninferiority_pass"]) is not bool
    ):
        raise TypeError("F-H3 benefit and soft-harm source decisions must be boolean")
    if (
        itt_source["source_evidence_status"] != _FH3_SOURCE_STATUS
        or soft_harm_source["source_evidence_status"] != _FH3_SOURCE_STATUS
    ):
        raise ValueError("F-H3 source results must remain explicitly externally unverified")
    itt_source_sha = _sha256(itt_source_result_record)
    soft_harm_source_sha = _sha256(soft_harm_source_result_record)

    itt = _canonical_record("itt_diagnostic_record", itt_diagnostic_record)
    _fh3_bound_record(
        "F-H3 ITT diagnostic record",
        itt,
        schema=_FH3_ITT_SCHEMA,
        policy_sha=policy_sha,
        design_sha=design_sha,
        method_sha=method_sha,
        extra_keys={
            "benefit_pass",
            "itt_source_result_sha256",
            "paired_soft_harm_source_result_sha256",
        },
    )
    soft_harm = _canonical_record("soft_harm_diagnostic_record", soft_harm_diagnostic_record)
    _fh3_bound_record(
        "F-H3 soft-harm diagnostic record",
        soft_harm,
        schema=_FH3_SOFT_HARM_SCHEMA,
        policy_sha=policy_sha,
        design_sha=design_sha,
        method_sha=method_sha,
        extra_keys={
            "all_noninferiority_pass",
            "paired_itt_source_result_sha256",
            "soft_harm_source_result_sha256",
        },
    )
    _bound_sha("itt_source_result_sha256", itt["itt_source_result_sha256"], itt_source_sha)
    _bound_sha(
        "paired_soft_harm_source_result_sha256",
        itt["paired_soft_harm_source_result_sha256"],
        soft_harm_source_sha,
    )
    _bound_sha(
        "soft_harm_source_result_sha256",
        soft_harm["soft_harm_source_result_sha256"],
        soft_harm_source_sha,
    )
    _bound_sha(
        "paired_itt_source_result_sha256",
        soft_harm["paired_itt_source_result_sha256"],
        itt_source_sha,
    )
    if (
        type(itt["benefit_pass"]) is not bool
        or type(soft_harm["all_noninferiority_pass"]) is not bool
    ):
        raise TypeError("F-H3 benefit and soft-harm diagnostic decisions must be boolean")
    if itt["benefit_pass"] is not itt_source["benefit_pass"]:
        raise ValueError("F-H3 ITT diagnostic decision differs from its exact source result")
    if soft_harm["all_noninferiority_pass"] is not soft_harm_source["all_noninferiority_pass"]:
        raise ValueError("F-H3 soft-harm diagnostic decision differs from its exact source result")

    cluster_count = len(cluster_ids)
    upper_reference = _conditional_iid_cluster_binomial_cp_upper_reference(
        positive_clusters, cluster_count, alpha
    )
    reference_comparison = upper_reference <= maximum_risk
    stress_zero = not any(stress_totals.values())
    operational_zero = not any(endpoint_totals.values())
    arithmetic_conditions = bool(
        itt["benefit_pass"]
        and soft_harm["all_noninferiority_pass"]
        and stress_zero
        and operational_zero
        and reference_comparison
    )
    raw_summary = fh3_raw_input_structural_conjunction(
        itt_benefit_pass=itt["benefit_pass"],
        all_soft_harm_noninferiority_pass=soft_harm["all_noninferiority_pass"],
        stress_suite_hard_event_counts=stress_totals,
        target_operational_hard_event_counts=endpoint_totals,
        target_operational_one_sided_risk_upper_bound=upper_reference,
        maximum_acceptable_operational_risk=maximum_risk,
        operational_exposure_count=cluster_count,
        maximum_acceptable_operational_risk_frozen_by_independent_roles=False,
        operational_exposure_definition_frozen=False,
        operational_dependence_and_confidence_method_frozen=False,
    )
    if (
        raw_summary.operational_risk_upper_bound_pass
        or raw_summary.hard_safety_conjunction_pass
        or raw_summary.raw_input_structural_conjunction_pass
    ):
        raise AssertionError("an unverified conditional reference cannot produce a risk pass")
    return FH3TypedEvidenceConditionalReferenceSummary(
        raw_structural_summary=raw_summary,
        cluster_level_hard_event_count=positive_clusters,
        target_operational_cluster_count=cluster_count,
        conditional_iid_common_p_cluster_bernoulli_cp_upper_reference=upper_reference,
        conditional_reference_at_or_below_recorded_draft_threshold=reference_comparison,
        bound_records_satisfy_draft_arithmetic_conditions=arithmetic_conditions,
        bound_stress_records_contain_zero_hard_event_counts=stress_zero,
        bound_operational_records_contain_zero_hard_event_indicators=operational_zero,
        itt_source_record_declares_benefit_criterion_satisfied=itt["benefit_pass"],
        soft_harm_source_record_declares_all_noninferiority_criteria_satisfied=soft_harm[
            "all_noninferiority_pass"
        ],
        risk_policy_sha256=policy_sha,
        scientific_design_sha256=design_sha,
        method_pair_sha256=method_sha,
        operational_exposure_sha256=exposure_sha,
        operational_event_sha256=_sha256(operational_event_record),
        stress_roster_sha256=stress_roster_sha,
        stress_event_sha256=_sha256(stress_event_record),
        itt_source_result_sha256=itt_source_sha,
        soft_harm_source_result_sha256=soft_harm_source_sha,
        itt_diagnostic_sha256=_sha256(itt_diagnostic_record),
        soft_harm_diagnostic_sha256=_sha256(soft_harm_diagnostic_record),
    )
