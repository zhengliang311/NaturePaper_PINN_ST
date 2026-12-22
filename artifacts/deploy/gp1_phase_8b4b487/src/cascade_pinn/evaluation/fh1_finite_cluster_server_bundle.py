"""Environment-neutral F-H1 server-result projections and exact comparisons.

The projection deliberately removes runtime and caller-environment identity. A
factory-bound, source-replayed projection can support exact semantic comparison; a
manifest-loaded projection remains an unverified transport diagnostic until a separate
machine-bound receipt verifier promotes it. This is never an aggregation device: every
authority and pooling flag in this module is permanently false.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
from types import MappingProxyType
from typing import Any

from .fh1_finite_cluster_power_lab import (
    ARTIFACT_PURPOSE as POWER_LAB_ARTIFACT_PURPOSE,
)
from .fh1_finite_cluster_power_lab import (
    FAILURE_GATE_SEMANTICS as POWER_LAB_FAILURE_GATE_SEMANTICS,
)
from .fh1_finite_cluster_power_lab import (
    FAILURE_SCENARIO_ROLE as POWER_LAB_FAILURE_SCENARIO_ROLE,
)
from .fh1_finite_cluster_power_lab import (
    REFERENCE_ROLE_BLOCKERS as POWER_LAB_REFERENCE_ROLE_BLOCKERS,
)
from .fh1_finite_cluster_power_lab import (
    RESULT_SCHEMA_VERSION as POWER_LAB_RESULT_SCHEMA_VERSION,
)
from .fh1_finite_cluster_power_lab import (
    SCENARIO_SCHEMA_VERSION as POWER_LAB_SCENARIO_SCHEMA_VERSION,
)
from .fh1_finite_cluster_power_lab import (
    FH1FiniteClusterPowerResultV01,
    FH1FiniteClusterPowerScenarioV01,
    build_fh1_finite_cluster_power_scenario_v01,
    validate_fh1_finite_cluster_power_result_factory_binding_v01,
    validate_fh1_finite_cluster_power_result_v01,
    validate_fh1_finite_cluster_power_scenario_v01,
)

SEMANTIC_PROJECTION_SCHEMA_VERSION = "fh1-finite-cluster-server-semantic-projection-v0.1"
SEMANTIC_COMPARISON_SCHEMA_VERSION = "fh1-finite-cluster-server-semantic-comparison-v0.1"
ARTIFACT_PURPOSE = "ENVIRONMENT_NEUTRAL_FH1_SERVER_SEMANTIC_COMPARISON_ONLY"
BINARY64_ULP_DISTANCE_DEFINITION = (
    "MONOTONE_IEEE754_BIT_ORDER_SIGNED_ZEROS_ADJACENT_DISTANCE_ONE_"
    "CROSS_SIGN_DISTANCE_INCLUDES_NEGATIVE_ZERO_TO_POSITIVE_ZERO_STEP"
)

_MAX_ARTIFACT_BYTES = 16_000_000
_MAX_JSON_NESTING_DEPTH = 128
_PERMANENT_NON_AUTHORITY = {
    "automatic_method_selection_authorized": False,
    "automatic_sample_size_freeze_authorized": False,
    "confirmatory_inference_authorized": False,
    "finite_cluster_method_validated": False,
    "locked_outcomes_accessed": False,
    "publication_claim_authorized": False,
    "scientific_claim_established": False,
    "scientific_design_passed": False,
}
_PERMANENT_NON_POOLING = {
    "cross_machine_replicate_pooling_allowed": False,
    "duplicate_seed_replicate_pooling_allowed": False,
    "machine_count_contributes_to_scientific_n": False,
    "semantic_comparison_is_aggregation": False,
    "semantic_comparison_authorizes_pooling": False,
}
_COMPARABILITY_FIELDS = (
    "design_plan_sha256",
    "scenario_source_sha256",
    "simulation_code_sha256",
    "monte_carlo_seed",
    "scenario_configuration_sha256",
)
_FORBIDDEN_ENVIRONMENT_KEYS = {
    "caller_compute_environment_record_sha256",
    "runtime_environment",
    "scenario_sha256",
    "compute_environment_record_sha256",
    "hostname",
    "host_name",
    "machine_id",
    "node_id",
    "node_name",
    "scheduler_job_id",
}
_SCENARIO_PROJECTED_KEYS = {
    "artifact_purpose",
    "authority",
    "calibration",
    "decision",
    "dependence",
    "distribution",
    "failure_and_unknown",
    "identity",
    "monte_carlo",
    "reason_codes",
    "rng",
    "scenario_id",
    "schema_version",
    "study_design",
}
_RESULT_PROJECTED_KEYS = {
    "artifact_purpose",
    "authority",
    "automatic_recommendation",
    "boundary_null",
    "method_identity",
    "numerical_adequacy",
    "reason_codes",
    "reference_inference",
    "result_schema_version",
    "target_alternative",
    "unit_accounting",
}
_EXPECTED_AUTOMATIC_RECOMMENDATION = {
    "confirmatory_method": None,
    "permitted": False,
    "sample_size": None,
    "status": "NO_AUTOMATIC_RECOMMENDATION_OR_FREEZE",
}
_FALSE_UNIT_ACCOUNTING_FIELDS = (
    "algorithmic_repeats_contribute_to_scientific_n",
    "machine_count_contributes_to_scientific_n",
    "monte_carlo_replicates_contribute_to_scientific_n",
    "random_seed_contributes_to_scientific_n",
)
_FALSE_REFERENCE_INFERENCE_FIELDS = (
    "alternative_power_curve_implemented",
    "composite_null_effect_grid_implemented",
    "confirmatory_method_selection_authorized",
    "least_favourable_boundary_proved",
    "paired_attempt_failure_process_reproduced",
    "partial_parent_cluster_failure_represented",
    "production_failure_gate_weighting_reproduced",
    "production_score_bridge_hierarchy_reproduced",
    "production_workflow_operating_characteristics_authorized",
    "reference_type_i_or_power_role_permitted",
    "sample_size_freeze_authorized",
    "wcr_confidence_bound_inversion_implemented",
)
_EXPECTED_DECISION_KEYS = {
    "alpha_binary64_hex",
    "alternative_power_curve_implemented",
    "composite_null_effect_grid_implemented",
    "least_favourable_boundary_proved",
    "maximum_candidate_failure_rate_binary64_hex",
    "minimum_brier_reduction_binary64_hex",
    "minimum_inference_clusters",
    "target_brier_reduction_binary64_hex",
}
_EXPECTED_FAILURE_AND_UNKNOWN_KEYS = {
    "candidate_only_failure_probability_binary64_hex",
    "city_failure_probability_multipliers",
    "city_unknown_probability_multipliers",
    "comparator_only_failure_probability_binary64_hex",
    "complete_case_positive_support_certified_all_arms",
    "complete_case_support_by_arm",
    "complete_case_zero_support_any_arm",
    "failure_gate_semantics",
    "joint_failure_probability_binary64_hex",
    "paired_attempt_failure_process_reproduced",
    "partial_parent_cluster_failure_represented",
    "production_failure_gate_weighting_reproduced",
    "production_score_bridge_hierarchy_reproduced",
    "scenario_role",
    "unknown_endpoint_base_probability_binary64_hex",
    "unknown_endpoint_handling_rule",
    "unknown_endpoint_mnar_absolute_improvement_slope_binary64_hex",
}
_EXPECTED_REFERENCE_INFERENCE_KEYS = {
    "alternative_power_curve_implemented",
    "complete_case_estimand_calibrated",
    "complete_case_positive_support_certified_all_arms",
    "complete_case_support_by_arm",
    "complete_case_zero_support_any_arm",
    "composite_null_effect_grid_implemented",
    "confirmatory_method_selection_authorized",
    "confirmatory_validity_claimed",
    "dependence_analysis_mode",
    "failure_gate_semantics",
    "least_favourable_boundary_proved",
    "outcome_dependent_unknown_selection_configured",
    "paired_attempt_failure_process_reproduced",
    "partial_parent_cluster_failure_represented",
    "production_failure_gate_weighting_reproduced",
    "production_score_bridge_hierarchy_reproduced",
    "production_workflow_operating_characteristics_authorized",
    "reference_dependence_structure_concordant",
    "reference_rate_role_blockers",
    "reference_type_i_or_power_role_permitted",
    "sample_size_freeze_authorized",
    "scenario_role",
    "wcr_confidence_bound_inversion_implemented",
    "wcr_coverage_claimed",
}


class FH1FiniteClusterServerBundleError(ValueError):
    """Raised when a semantic projection or comparison fails closed."""


def _canonical_bytes(value: object) -> bytes:
    try:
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
    except (TypeError, UnicodeError, ValueError, RecursionError) as exc:
        raise FH1FiniteClusterServerBundleError(
            "server semantic artifact is not canonical-JSON serializable"
        ) from exc


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _json_clone(value: object) -> Any:
    return json.loads(_canonical_bytes(value))


def _exact_tree_equal(observed: object, expected: object) -> bool:
    if type(observed) is not type(expected):
        return False
    if type(expected) is dict:
        if set(observed) != set(expected):  # type: ignore[arg-type]
            return False
        return all(
            _exact_tree_equal(observed[key], expected[key])  # type: ignore[index]
            for key in expected
        )
    if type(expected) is list:
        return len(observed) == len(expected) and all(  # type: ignore[arg-type]
            _exact_tree_equal(left, right)
            for left, right in zip(observed, expected, strict=True)  # type: ignore[arg-type]
        )
    return observed == expected


def _assert_json_structure_limits(value: object, *, name: str) -> None:
    pending = [(value, 0)]
    while pending:
        current, depth = pending.pop()
        if type(current) is dict:
            if depth >= _MAX_JSON_NESTING_DEPTH:
                raise FH1FiniteClusterServerBundleError(
                    f"{name} exceeds the JSON nesting-depth cap"
                )
            pending.extend((child, depth + 1) for child in current.values())
        elif type(current) is list:
            if depth >= _MAX_JSON_NESTING_DEPTH:
                raise FH1FiniteClusterServerBundleError(
                    f"{name} exceeds the JSON nesting-depth cap"
                )
            pending.extend((child, depth + 1) for child in current)


def _decoded_canonical_object(raw: bytes, *, name: str) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > _MAX_ARTIFACT_BYTES:
        raise FH1FiniteClusterServerBundleError(f"{name} canonical bytes are invalid")

    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        decoded: dict[str, Any] = {}
        for key, value in pairs:
            if key in decoded:
                raise FH1FiniteClusterServerBundleError(
                    f"{name} contains duplicate JSON object key {key!r}"
                )
            decoded[key] = value
        return decoded

    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=reject_duplicate_keys)
    except FH1FiniteClusterServerBundleError:
        raise
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise FH1FiniteClusterServerBundleError(f"{name} is not canonical UTF-8 JSON") from exc
    _assert_json_structure_limits(value, name=name)
    if type(value) is not dict or _canonical_bytes(value) != raw:
        raise FH1FiniteClusterServerBundleError(f"{name} is not a canonical JSON object")
    return value


def _require_digest(value: object, *, name: str) -> str:
    if (
        type(value) is not str
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise FH1FiniteClusterServerBundleError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _assert_no_forbidden_environment_keys(value: object) -> None:
    pending = [value]
    while pending:
        current = pending.pop()
        if type(current) is dict:
            forbidden = _FORBIDDEN_ENVIRONMENT_KEYS.intersection(current)
            if forbidden:
                joined = ", ".join(sorted(forbidden))
                raise FH1FiniteClusterServerBundleError(
                    f"semantic projection contains forbidden machine-bound keys: {joined}"
                )
            pending.extend(current.values())
        elif type(current) is list:
            pending.extend(current)


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1FiniteClusterServerSemanticProjectionV01(_FactoryArtifact):
    """Factory-issued, environment-neutral scenario/result semantic projection."""

    __slots__ = (
        "_canonical_bytes",
        "_digest",
        "_provenance",
        "_result",
        "_scenario",
        "_local_source_replay_verified",
    )

    @property
    def semantic_projection_sha256(self) -> str:
        _validated_projection_payload(self)
        return self._digest

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_projection_payload(self)
        return MappingProxyType(dict(_PERMANENT_NON_AUTHORITY))

    @property
    def pooling_flags(self) -> MappingProxyType[str, bool]:
        _validated_projection_payload(self)
        return MappingProxyType(dict(_PERMANENT_NON_POOLING))

    @property
    def scenario_configuration_sha256(self) -> str:
        return _validated_projection_payload(self)["comparison_key"][
            "scenario_configuration_sha256"
        ]

    @property
    def local_source_replay_verified(self) -> bool:
        _validated_projection_payload(self)
        return self._local_source_replay_verified

    @property
    def scenario_semantics(self) -> dict[str, Any]:
        return _json_clone(_validated_projection_payload(self)["scenario_semantics"])

    @property
    def result_semantics(self) -> dict[str, Any]:
        return _json_clone(_validated_projection_payload(self)["result_semantics"])

    def canonical_json_bytes(self) -> bytes:
        _validated_projection_payload(self)
        return bytes(self._canonical_bytes)


class FH1FiniteClusterServerSemanticComparisonV01(_FactoryArtifact):
    """Factory-issued exact comparison of two server semantic projections."""

    __slots__ = ("_canonical_bytes", "_digest", "_left", "_provenance", "_right")

    @property
    def semantic_comparison_sha256(self) -> str:
        _validated_comparison_payload(self)
        return self._digest

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_comparison_payload(self)
        return MappingProxyType(dict(_PERMANENT_NON_AUTHORITY))

    @property
    def pooling_flags(self) -> MappingProxyType[str, bool]:
        _validated_comparison_payload(self)
        return MappingProxyType(dict(_PERMANENT_NON_POOLING))

    @property
    def comparison(self) -> dict[str, Any]:
        return _json_clone(_validated_comparison_payload(self)["comparison"])

    @property
    def differences(self) -> list[dict[str, Any]]:
        return _json_clone(_validated_comparison_payload(self)["differences"])

    def canonical_json_bytes(self) -> bytes:
        _validated_comparison_payload(self)
        return bytes(self._canonical_bytes)


_PROJECTION_PROVENANCE = object()
_COMPARISON_PROVENANCE = object()


def _artifact_payload(
    artifact: object,
    *,
    exact_type: type,
    provenance: object,
    name: str,
) -> dict[str, Any]:
    if type(artifact) is not exact_type:
        raise TypeError(f"{name} must have exact type {exact_type.__name__}")
    try:
        raw = artifact._canonical_bytes  # type: ignore[attr-defined]
        digest = artifact._digest  # type: ignore[attr-defined]
        observed_provenance = artifact._provenance  # type: ignore[attr-defined]
    except AttributeError as exc:
        raise FH1FiniteClusterServerBundleError(f"{name} is not factory issued") from exc
    if observed_provenance is not provenance:
        raise FH1FiniteClusterServerBundleError(f"{name} factory provenance is invalid")
    _require_digest(digest, name=f"{name} digest")
    if digest != _sha256(raw):
        raise FH1FiniteClusterServerBundleError(f"{name} digest differs from canonical bytes")
    return _decoded_canonical_object(raw, name=name)


def _project_scenario_payload(payload: dict[str, Any]) -> dict[str, Any]:
    identity = payload["identity"]
    rng = payload["rng"]
    return {
        "artifact_purpose": payload["artifact_purpose"],
        "authority": dict(_PERMANENT_NON_AUTHORITY),
        "calibration": _json_clone(payload["calibration"]),
        "decision": _json_clone(payload["decision"]),
        "dependence": _json_clone(payload["dependence"]),
        "distribution": _json_clone(payload["distribution"]),
        "failure_and_unknown": _json_clone(payload["failure_and_unknown"]),
        "identity": {
            "design_plan_sha256": identity["design_plan_sha256"],
            "scenario_source_sha256": identity["scenario_source_sha256"],
            "simulation_code_sha256": identity["simulation_code_sha256"],
        },
        "monte_carlo": _json_clone(payload["monte_carlo"]),
        "reason_codes": _json_clone(payload["reason_codes"]),
        "rng": {
            "algorithm": rng["algorithm"],
            "cross_machine_replicate_pooling_allowed": False,
            "duplicate_seed_replicate_pooling_allowed": False,
            "stream_policy": rng["stream_policy"],
            "stream_spawn_count": rng["stream_spawn_count"],
        },
        "scenario_id": payload["scenario_id"],
        "schema_version": payload["schema_version"],
        "study_design": _json_clone(payload["study_design"]),
    }


def _project_result_payload(payload: dict[str, Any]) -> dict[str, Any]:
    unit_accounting = payload["unit_accounting"]
    return {
        "artifact_purpose": payload["artifact_purpose"],
        "authority": dict(_PERMANENT_NON_AUTHORITY),
        "automatic_recommendation": _json_clone(payload["automatic_recommendation"]),
        "boundary_null": _json_clone(payload["boundary_null"]),
        "method_identity": _json_clone(payload["method_identity"]),
        "numerical_adequacy": _json_clone(payload["numerical_adequacy"]),
        "reason_codes": _json_clone(payload["reason_codes"]),
        "reference_inference": _json_clone(payload["reference_inference"]),
        "result_schema_version": payload["result_schema_version"],
        "target_alternative": _json_clone(payload["target_alternative"]),
        "unit_accounting": {
            "algorithmic_repeats_contribute_to_scientific_n": unit_accounting[
                "algorithmic_repeats_contribute_to_scientific_n"
            ],
            "inference_cluster_count_per_replicate": unit_accounting[
                "inference_cluster_count_per_replicate"
            ],
            "inference_cluster_level": unit_accounting["inference_cluster_level"],
            "machine_count_contributes_to_scientific_n": False,
            "monte_carlo_replicates_contribute_to_scientific_n": unit_accounting[
                "monte_carlo_replicates_contribute_to_scientific_n"
            ],
            "observational_parent_event_cluster_count_per_replicate": unit_accounting[
                "observational_parent_event_cluster_count_per_replicate"
            ],
            "random_seed_contributes_to_scientific_n": unit_accounting[
                "random_seed_contributes_to_scientific_n"
            ],
        },
    }


def _scenario_configuration_sha256(scenario_semantics: object) -> str:
    if type(scenario_semantics) is not dict:
        raise FH1FiniteClusterServerBundleError(
            "projected scenario semantics must be an exact object"
        )
    configuration = _json_clone(scenario_semantics)
    identity = configuration.pop("identity", None)
    monte_carlo = configuration.get("monte_carlo")
    if type(identity) is not dict or type(monte_carlo) is not dict:
        raise FH1FiniteClusterServerBundleError(
            "projected scenario configuration identity is malformed"
        )
    seed = monte_carlo.pop("seed", None)
    if type(seed) is not int:
        raise FH1FiniteClusterServerBundleError(
            "projected scenario configuration seed is malformed"
        )
    return _sha256(_canonical_bytes(configuration))


def _projection_payload_from_validated_inputs(
    scenario: FH1FiniteClusterPowerScenarioV01,
    result: FH1FiniteClusterPowerResultV01,
) -> dict[str, Any]:
    scenario_payload = _decoded_canonical_object(
        scenario.canonical_json_bytes(), name="validated F-H1 power scenario"
    )
    result_payload = _decoded_canonical_object(
        result.canonical_json_bytes(), name="validated F-H1 power result"
    )
    scenario_semantics = _project_scenario_payload(scenario_payload)
    result_semantics = _project_result_payload(result_payload)
    identity = scenario_semantics["identity"]
    return {
        "artifact_purpose": ARTIFACT_PURPOSE,
        "authority": dict(_PERMANENT_NON_AUTHORITY),
        "comparison_key": {
            "design_plan_sha256": identity["design_plan_sha256"],
            "monte_carlo_seed": scenario_semantics["monte_carlo"]["seed"],
            "scenario_configuration_sha256": _scenario_configuration_sha256(scenario_semantics),
            "scenario_source_sha256": identity["scenario_source_sha256"],
            "simulation_code_sha256": identity["simulation_code_sha256"],
        },
        "pooling": dict(_PERMANENT_NON_POOLING),
        "result_semantics": result_semantics,
        "scenario_semantics": scenario_semantics,
        "schema_version": SEMANTIC_PROJECTION_SCHEMA_VERSION,
    }


def _validated_projection_payload(
    projection: FH1FiniteClusterServerSemanticProjectionV01,
) -> dict[str, Any]:
    payload = _artifact_payload(
        projection,
        exact_type=FH1FiniteClusterServerSemanticProjectionV01,
        provenance=_PROJECTION_PROVENANCE,
        name="F-H1 server semantic projection",
    )
    if set(payload) != {
        "artifact_purpose",
        "authority",
        "comparison_key",
        "pooling",
        "result_semantics",
        "scenario_semantics",
        "schema_version",
    }:
        raise FH1FiniteClusterServerBundleError("semantic projection has an unexpected schema")
    if (
        payload["schema_version"] != SEMANTIC_PROJECTION_SCHEMA_VERSION
        or payload["artifact_purpose"] != ARTIFACT_PURPOSE
        or not _exact_tree_equal(payload["authority"], _PERMANENT_NON_AUTHORITY)
        or not _exact_tree_equal(payload["pooling"], _PERMANENT_NON_POOLING)
    ):
        raise FH1FiniteClusterServerBundleError("semantic projection semantics drifted")
    scenario = payload["scenario_semantics"]
    result = payload["result_semantics"]
    if type(scenario) is not dict or set(scenario) != _SCENARIO_PROJECTED_KEYS:
        raise FH1FiniteClusterServerBundleError("projected scenario has an unexpected schema")
    if type(result) is not dict or set(result) != _RESULT_PROJECTED_KEYS:
        raise FH1FiniteClusterServerBundleError("projected result has an unexpected schema")
    if not _exact_tree_equal(scenario["authority"], _PERMANENT_NON_AUTHORITY):
        raise FH1FiniteClusterServerBundleError("projected scenario authority drifted")
    if not _exact_tree_equal(result["authority"], _PERMANENT_NON_AUTHORITY):
        raise FH1FiniteClusterServerBundleError("projected result authority drifted")
    if (
        not _exact_tree_equal(scenario["artifact_purpose"], POWER_LAB_ARTIFACT_PURPOSE)
        or not _exact_tree_equal(scenario["schema_version"], POWER_LAB_SCENARIO_SCHEMA_VERSION)
        or not _exact_tree_equal(result["artifact_purpose"], POWER_LAB_ARTIFACT_PURPOSE)
        or not _exact_tree_equal(result["result_schema_version"], POWER_LAB_RESULT_SCHEMA_VERSION)
    ):
        raise FH1FiniteClusterServerBundleError("projected power-laboratory identity drifted")
    if not _exact_tree_equal(
        result["automatic_recommendation"], _EXPECTED_AUTOMATIC_RECOMMENDATION
    ):
        raise FH1FiniteClusterServerBundleError(
            "projected automatic-recommendation safety invariant drifted"
        )
    reference = result["reference_inference"]
    numerical = result["numerical_adequacy"]
    unit_accounting = result["unit_accounting"]
    if (
        type(reference) is not dict
        or set(reference) != _EXPECTED_REFERENCE_INFERENCE_KEYS
        or reference.get("confirmatory_validity_claimed") is not False
        or reference.get("wcr_coverage_claimed") is not False
        or any(reference.get(name) is not False for name in _FALSE_REFERENCE_INFERENCE_FIELDS)
        or reference.get("scenario_role") != POWER_LAB_FAILURE_SCENARIO_ROLE
        or reference.get("failure_gate_semantics") != POWER_LAB_FAILURE_GATE_SEMANTICS
        or reference.get("reference_rate_role_blockers") != list(POWER_LAB_REFERENCE_ROLE_BLOCKERS)
    ):
        raise FH1FiniteClusterServerBundleError(
            "projected reference-inference safety invariant drifted"
        )
    decision = scenario["decision"]
    failure_and_unknown = scenario["failure_and_unknown"]
    if (
        type(decision) is not dict
        or set(decision) != _EXPECTED_DECISION_KEYS
        or decision.get("alternative_power_curve_implemented") is not False
        or decision.get("composite_null_effect_grid_implemented") is not False
        or decision.get("least_favourable_boundary_proved") is not False
        or type(failure_and_unknown) is not dict
        or set(failure_and_unknown) != _EXPECTED_FAILURE_AND_UNKNOWN_KEYS
        or failure_and_unknown.get("paired_attempt_failure_process_reproduced") is not False
        or failure_and_unknown.get("partial_parent_cluster_failure_represented") is not False
        or failure_and_unknown.get("production_failure_gate_weighting_reproduced") is not False
        or failure_and_unknown.get("production_score_bridge_hierarchy_reproduced") is not False
        or failure_and_unknown.get("scenario_role") != POWER_LAB_FAILURE_SCENARIO_ROLE
        or failure_and_unknown.get("failure_gate_semantics") != POWER_LAB_FAILURE_GATE_SEMANTICS
    ):
        raise FH1FiniteClusterServerBundleError(
            "projected diagnostic-scope safety invariant drifted"
        )
    if (
        type(numerical) is not dict
        or numerical.get("scientific_design_passed") is not False
        or numerical.get("simulation_numerically_adequate_implies_scientific_design_pass")
        is not False
    ):
        raise FH1FiniteClusterServerBundleError(
            "projected numerical-adequacy safety invariant drifted"
        )
    if type(unit_accounting) is not dict or any(
        unit_accounting.get(name) is not False for name in _FALSE_UNIT_ACCOUNTING_FIELDS
    ):
        raise FH1FiniteClusterServerBundleError(
            "projected scientific-unit accounting safety invariant drifted"
        )
    method_identity = result["method_identity"]
    if (
        type(method_identity) is not dict
        or method_identity.get("conditional_pass_rates_directly_comparable") is not False
        or method_identity.get("sign_test_enters_method_selection") is not False
    ):
        raise FH1FiniteClusterServerBundleError(
            "projected method-selection safety invariant drifted"
        )
    for arm_name in ("boundary_null", "target_alternative"):
        arm = result[arm_name]
        if type(arm) is not dict:
            raise FH1FiniteClusterServerBundleError(
                "projected operating-characteristic arm schema is invalid"
            )
        common = arm.get("cross_method_common_evaluable_comparison")
        if (
            type(common) is not dict
            or common.get("method_selection_authorized") is not False
            or arm.get("reference_type_i_or_power_role_permitted") is not False
            or arm.get("reference_rate_role_blockers") != list(POWER_LAB_REFERENCE_ROLE_BLOCKERS)
        ):
            raise FH1FiniteClusterServerBundleError(
                "projected method-selection authorization drifted"
            )
    identity = scenario["identity"]
    if type(identity) is not dict or set(identity) != {
        "design_plan_sha256",
        "scenario_source_sha256",
        "simulation_code_sha256",
    }:
        raise FH1FiniteClusterServerBundleError(
            "projected scenario identity is not environment neutral"
        )
    for name, value in identity.items():
        _require_digest(value, name=f"projected scenario {name}")
    rng = scenario["rng"]
    monte_carlo = scenario["monte_carlo"]
    if type(rng) is not dict or type(monte_carlo) is not dict:
        raise FH1FiniteClusterServerBundleError("projected RNG or Monte Carlo schema is invalid")
    if type(monte_carlo.get("seed")) is not int:
        raise FH1FiniteClusterServerBundleError(
            "projected Monte Carlo seed must be an exact integer"
        )
    comparison_key = payload["comparison_key"]
    if type(comparison_key) is not dict or set(comparison_key) != set(_COMPARABILITY_FIELDS):
        raise FH1FiniteClusterServerBundleError("semantic comparison key has an unexpected schema")
    if (
        comparison_key["design_plan_sha256"] != identity["design_plan_sha256"]
        or comparison_key["scenario_source_sha256"] != identity["scenario_source_sha256"]
        or comparison_key["simulation_code_sha256"] != identity["simulation_code_sha256"]
        or comparison_key["monte_carlo_seed"] != monte_carlo["seed"]
        or comparison_key["scenario_configuration_sha256"]
        != _scenario_configuration_sha256(scenario)
    ):
        raise FH1FiniteClusterServerBundleError(
            "semantic comparison key is internally inconsistent"
        )
    _require_digest(comparison_key["design_plan_sha256"], name="comparison design digest")
    _require_digest(comparison_key["scenario_source_sha256"], name="comparison source digest")
    _require_digest(
        comparison_key["simulation_code_sha256"], name="comparison simulation-code digest"
    )
    _require_digest(
        comparison_key["scenario_configuration_sha256"],
        name="comparison scenario-configuration digest",
    )
    if type(comparison_key["monte_carlo_seed"]) is not int:
        raise FH1FiniteClusterServerBundleError("comparison seed must be an exact integer")
    if rng.get("cross_machine_replicate_pooling_allowed") is not False:
        raise FH1FiniteClusterServerBundleError("cross-machine pooling must remain false")
    if rng.get("duplicate_seed_replicate_pooling_allowed") is not False:
        raise FH1FiniteClusterServerBundleError("duplicate-seed pooling must remain false")
    if result["unit_accounting"].get("machine_count_contributes_to_scientific_n") is not False:
        raise FH1FiniteClusterServerBundleError("machine count must not contribute to scientific n")
    _assert_no_forbidden_environment_keys(payload)
    try:
        local_source_replay_verified = projection._local_source_replay_verified
        source_scenario = projection._scenario
        source_result = projection._result
    except AttributeError as exc:
        raise FH1FiniteClusterServerBundleError(
            "semantic projection source-binding state is absent"
        ) from exc
    if type(local_source_replay_verified) is not bool:
        raise FH1FiniteClusterServerBundleError(
            "semantic projection source-binding state is invalid"
        )
    if local_source_replay_verified:
        if (
            type(source_scenario) is not FH1FiniteClusterPowerScenarioV01
            or type(source_result) is not FH1FiniteClusterPowerResultV01
        ):
            raise FH1FiniteClusterServerBundleError(
                "local-source-replay projection lacks exact bound source artifacts"
            )
        try:
            result_bound_scenario = source_result._scenario
        except AttributeError as exc:
            raise FH1FiniteClusterServerBundleError(
                "source result lacks its exact bound scenario"
            ) from exc
        if result_bound_scenario is not source_scenario:
            raise FH1FiniteClusterServerBundleError(
                "source result is not bound to the projection source scenario"
            )
        expected_raw = _canonical_bytes(
            _projection_payload_from_validated_inputs(source_scenario, source_result)
        )
        if projection._canonical_bytes != expected_raw:
            raise FH1FiniteClusterServerBundleError(
                "local-source-replay projection differs from bound source artifacts"
            )
    elif source_scenario is not None or source_result is not None:
        raise FH1FiniteClusterServerBundleError(
            "transport-only projection must not retain source artifacts"
        )
    return payload


def build_fh1_finite_cluster_transport_projection_from_factory_result_v01(
    *,
    scenario: FH1FiniteClusterPowerScenarioV01,
    result: FH1FiniteClusterPowerResultV01,
) -> FH1FiniteClusterServerSemanticProjectionV01:
    """Build transport-only bytes from a factory result without a redundant rerun."""

    if type(scenario) is not FH1FiniteClusterPowerScenarioV01:
        raise TypeError("scenario must have exact type FH1FiniteClusterPowerScenarioV01")
    if type(result) is not FH1FiniteClusterPowerResultV01:
        raise TypeError("result must have exact type FH1FiniteClusterPowerResultV01")
    validate_fh1_finite_cluster_power_result_factory_binding_v01(
        result,
        scenario=scenario,
    )
    payload = _projection_payload_from_validated_inputs(scenario, result)
    raw = _canonical_bytes(payload)
    if len(raw) > _MAX_ARTIFACT_BYTES:
        raise FH1FiniteClusterServerBundleError("semantic projection exceeds byte cap")
    projection = object.__new__(FH1FiniteClusterServerSemanticProjectionV01)
    object.__setattr__(projection, "_canonical_bytes", raw)
    object.__setattr__(projection, "_digest", _sha256(raw))
    object.__setattr__(projection, "_provenance", _PROJECTION_PROVENANCE)
    object.__setattr__(projection, "_scenario", None)
    object.__setattr__(projection, "_result", None)
    object.__setattr__(projection, "_local_source_replay_verified", False)
    _validated_projection_payload(projection)
    return projection


def build_fh1_finite_cluster_server_semantic_projection_v01(
    *,
    scenario: FH1FiniteClusterPowerScenarioV01,
    result: FH1FiniteClusterPowerResultV01,
) -> FH1FiniteClusterServerSemanticProjectionV01:
    """Fully rerun, validate and project one exact scenario/result pair."""

    if type(scenario) is not FH1FiniteClusterPowerScenarioV01:
        raise TypeError("scenario must have exact type FH1FiniteClusterPowerScenarioV01")
    if type(result) is not FH1FiniteClusterPowerResultV01:
        raise TypeError("result must have exact type FH1FiniteClusterPowerResultV01")
    validate_fh1_finite_cluster_power_result_v01(result, scenario=scenario)
    payload = _projection_payload_from_validated_inputs(scenario, result)
    raw = _canonical_bytes(payload)
    if len(raw) > _MAX_ARTIFACT_BYTES:
        raise FH1FiniteClusterServerBundleError("semantic projection exceeds byte cap")
    projection = object.__new__(FH1FiniteClusterServerSemanticProjectionV01)
    object.__setattr__(projection, "_canonical_bytes", raw)
    object.__setattr__(projection, "_digest", _sha256(raw))
    object.__setattr__(projection, "_provenance", _PROJECTION_PROVENANCE)
    object.__setattr__(projection, "_scenario", scenario)
    object.__setattr__(projection, "_result", result)
    object.__setattr__(projection, "_local_source_replay_verified", True)
    _validated_projection_payload(projection)
    return projection


def validate_fh1_finite_cluster_server_semantic_projection_v01(
    projection: FH1FiniteClusterServerSemanticProjectionV01,
) -> bool:
    """Validate exact factory identity, canonical bytes, and projection semantics."""

    _validated_projection_payload(projection)
    return True


def validate_fh1_finite_cluster_server_semantic_projection_source_replay_v01(
    projection: FH1FiniteClusterServerSemanticProjectionV01,
) -> bool:
    """Revalidate locally bound source artifacts and reproduce projection bytes."""

    _validated_projection_payload(projection)
    try:
        scenario = projection._scenario
        result = projection._result
    except AttributeError as exc:
        raise FH1FiniteClusterServerBundleError(
            "semantic projection lacks factory-bound source artifacts"
        ) from exc
    if scenario is None or result is None:
        raise FH1FiniteClusterServerBundleError(
            "semantic projection lacks factory-bound source artifacts"
        )
    if type(scenario) is not FH1FiniteClusterPowerScenarioV01:
        raise FH1FiniteClusterServerBundleError("bound scenario has an invalid exact type")
    if type(result) is not FH1FiniteClusterPowerResultV01:
        raise FH1FiniteClusterServerBundleError("bound result has an invalid exact type")
    validate_fh1_finite_cluster_power_scenario_v01(scenario)
    validate_fh1_finite_cluster_power_result_v01(result, scenario=scenario)
    expected_raw = _canonical_bytes(_projection_payload_from_validated_inputs(scenario, result))
    if projection._canonical_bytes != expected_raw or projection._digest != _sha256(expected_raw):
        raise FH1FiniteClusterServerBundleError(
            "semantic projection differs from its validated source artifacts"
        )
    return True


def load_fh1_finite_cluster_server_semantic_projection_v01(
    canonical_json_raw: bytes,
    *,
    expected_projection_sha256: str,
) -> FH1FiniteClusterServerSemanticProjectionV01:
    """Load manifest-bound projection bytes without claiming source replay.

    This loader validates only canonical identity, fixed schema, permanent
    non-authority, and permanent non-pooling semantics. Complete remote replay
    additionally requires materialization, execution, and exact reproduction of
    these projection bytes.
    """

    if type(canonical_json_raw) is not bytes:
        raise TypeError("canonical_json_raw must be exact bytes")
    _require_digest(expected_projection_sha256, name="expected_projection_sha256")
    if _sha256(canonical_json_raw) != expected_projection_sha256:
        raise FH1FiniteClusterServerBundleError(
            "canonical projection bytes differ from the expected manifest digest"
        )
    _decoded_canonical_object(canonical_json_raw, name="manifest-bound semantic projection")
    projection = object.__new__(FH1FiniteClusterServerSemanticProjectionV01)
    object.__setattr__(projection, "_canonical_bytes", bytes(canonical_json_raw))
    object.__setattr__(projection, "_digest", expected_projection_sha256)
    object.__setattr__(projection, "_provenance", _PROJECTION_PROVENANCE)
    object.__setattr__(projection, "_scenario", None)
    object.__setattr__(projection, "_result", None)
    object.__setattr__(projection, "_local_source_replay_verified", False)
    _validated_projection_payload(projection)
    return projection


def _canonical_binary64_hex(value: object) -> float | None:
    if type(value) is not str:
        return None
    try:
        decoded = float.fromhex(value)
    except (ValueError, OverflowError):
        return None
    if not math.isfinite(decoded) or decoded.hex() != value:
        return None
    return decoded


def _required_finite_binary64(value: object, *, name: str) -> float:
    decoded = _canonical_binary64_hex(value)
    if decoded is None:
        raise FH1FiniteClusterServerBundleError(
            f"{name} must be a canonical finite binary64 hexadecimal string"
        )
    return decoded


def materialize_fh1_finite_cluster_power_scenario_from_server_projection_v01(
    projection: FH1FiniteClusterServerSemanticProjectionV01,
    *,
    compute_environment_record_raw: bytes,
    expected_design_plan_sha256: str,
    expected_scenario_source_sha256: str,
    expected_simulation_code_sha256: str,
    expected_monte_carlo_seed: int,
    expected_scenario_configuration_sha256: str,
) -> FH1FiniteClusterPowerScenarioV01:
    """Materialize an independently bound design in a target environment.

    All design/source/code/seed/configuration identities must come from an
    independently retained run manifest. This API supports replay, not first design
    registration. Complete cross-environment verification still requires running the
    materialized scenario and reproducing the transported projection bytes exactly.
    """

    payload = _validated_projection_payload(projection)
    expected = {
        "design_plan_sha256": _require_digest(
            expected_design_plan_sha256, name="expected_design_plan_sha256"
        ),
        "scenario_source_sha256": _require_digest(
            expected_scenario_source_sha256,
            name="expected_scenario_source_sha256",
        ),
        "simulation_code_sha256": _require_digest(
            expected_simulation_code_sha256,
            name="expected_simulation_code_sha256",
        ),
        "scenario_configuration_sha256": _require_digest(
            expected_scenario_configuration_sha256,
            name="expected_scenario_configuration_sha256",
        ),
    }
    if (
        type(expected_monte_carlo_seed) is not int
        or expected_monte_carlo_seed < 0
        or expected_monte_carlo_seed > 2**63 - 1
    ):
        raise FH1FiniteClusterServerBundleError(
            "expected_monte_carlo_seed must be an exact registered seed"
        )
    expected["monte_carlo_seed"] = expected_monte_carlo_seed
    mismatches = [
        name for name, value in expected.items() if payload["comparison_key"][name] != value
    ]
    if mismatches:
        raise FH1FiniteClusterServerBundleError(
            "projection differs from independently expected identities: "
            + ", ".join(sorted(mismatches))
        )
    if type(compute_environment_record_raw) is not bytes:
        raise TypeError("compute_environment_record_raw must be exact bytes")
    projected = _json_clone(payload["scenario_semantics"])
    identity = projected["identity"]
    try:
        study = projected["study_design"]
        distribution = projected["distribution"]
        failure = projected["failure_and_unknown"]
        decision = projected["decision"]
        monte_carlo = projected["monte_carlo"]
        float_parameters = {
            "alpha": (decision, "alpha_binary64_hex"),
            "candidate_only_failure_probability": (
                failure,
                "candidate_only_failure_probability_binary64_hex",
            ),
            "city_beta_shape_a": (distribution, "city_beta_shape_a_binary64_hex"),
            "city_beta_shape_b": (distribution, "city_beta_shape_b_binary64_hex"),
            "city_shared_improvement_scale": (
                distribution,
                "city_shared_improvement_scale_binary64_hex",
            ),
            "comparator_only_failure_probability": (
                failure,
                "comparator_only_failure_probability_binary64_hex",
            ),
            "joint_failure_probability": (
                failure,
                "joint_failure_probability_binary64_hex",
            ),
            "maximum_candidate_failure_rate": (
                decision,
                "maximum_candidate_failure_rate_binary64_hex",
            ),
            "maximum_monte_carlo_error": (monte_carlo, "maximum_error_binary64_hex"),
            "minimum_brier_reduction": (decision, "minimum_brier_reduction_binary64_hex"),
            "minimum_evaluable_replicate_fraction": (
                monte_carlo,
                "minimum_evaluable_replicate_fraction_binary64_hex",
            ),
            "monte_carlo_confidence_level": (
                monte_carlo,
                "confidence_level_binary64_hex",
            ),
            "parent_beta_shape_a": (distribution, "parent_beta_shape_a_binary64_hex"),
            "parent_beta_shape_b": (distribution, "parent_beta_shape_b_binary64_hex"),
            "parent_cluster_improvement_scale": (
                distribution,
                "parent_cluster_improvement_scale_binary64_hex",
            ),
            "structural_tie_probability": (
                distribution,
                "structural_tie_probability_binary64_hex",
            ),
            "successful_pair_brier_midpoint": (
                distribution,
                "successful_pair_brier_midpoint_binary64_hex",
            ),
            "target_brier_reduction": (decision, "target_brier_reduction_binary64_hex"),
            "unknown_endpoint_base_probability": (
                failure,
                "unknown_endpoint_base_probability_binary64_hex",
            ),
            "unknown_endpoint_mnar_slope": (
                failure,
                "unknown_endpoint_mnar_absolute_improvement_slope_binary64_hex",
            ),
        }
        parameters: dict[str, Any] = {
            name: _required_finite_binary64(section[key], name=name)
            for name, (section, key) in float_parameters.items()
        }
        parameters.update(
            {
                "city_failure_probability_multipliers": tuple(
                    (
                        row["city_id"],
                        _required_finite_binary64(
                            row["multiplier_binary64_hex"],
                            name="city failure probability multiplier",
                        ),
                    )
                    for row in failure["city_failure_probability_multipliers"]
                ),
                "city_parent_cluster_counts": tuple(
                    (row["city_id"], row["parent_cluster_count"])
                    for row in study["city_parent_cluster_counts"]
                ),
                "city_unknown_probability_multipliers": tuple(
                    (
                        row["city_id"],
                        _required_finite_binary64(
                            row["multiplier_binary64_hex"],
                            name="city UNKNOWN probability multiplier",
                        ),
                    )
                    for row in failure["city_unknown_probability_multipliers"]
                ),
                "compute_environment_record_raw": compute_environment_record_raw,
                "dependence_analysis_mode": projected["dependence"]["analysis_mode"],
                "design_plan_sha256": identity["design_plan_sha256"],
                "inference_cluster_level": study["inference_cluster_level"],
                "minimum_inference_clusters": decision["minimum_inference_clusters"],
                "monte_carlo_replicates": monte_carlo["replicate_count"],
                "monte_carlo_seed": monte_carlo["seed"],
                "scenario_id": projected["scenario_id"],
                "scenario_source_sha256": identity["scenario_source_sha256"],
                "simulation_code_sha256": identity["simulation_code_sha256"],
                "unknown_endpoint_handling_rule": failure["unknown_endpoint_handling_rule"],
                "wcr_exact_rademacher_max_clusters": monte_carlo[
                    "wcr_exact_rademacher_max_clusters"
                ],
                "wcr_monte_carlo_draws": monte_carlo["wcr_monte_carlo_draw_count"],
            }
        )
    except (KeyError, TypeError, IndexError) as exc:
        raise FH1FiniteClusterServerBundleError(
            "projected F-H1 scenario semantics cannot be materialized"
        ) from exc
    rebuilt = build_fh1_finite_cluster_power_scenario_v01(**parameters)
    validate_fh1_finite_cluster_power_scenario_v01(rebuilt)
    rebuilt_payload = _decoded_canonical_object(
        rebuilt.canonical_json_bytes(), name="materialized F-H1 power scenario"
    )
    if _canonical_bytes(_project_scenario_payload(rebuilt_payload)) != _canonical_bytes(projected):
        raise FH1FiniteClusterServerBundleError(
            "materialized scenario semantics differ from the transported projection"
        )
    return rebuilt


def _pointer_segment(value: object) -> str:
    return str(value).replace("~", "~0").replace("/", "~1")


def _binary64_monotone_code(value: float) -> int:
    bits = struct.unpack(">Q", struct.pack(">d", value))[0]
    if bits & (1 << 63):
        return (~bits) & ((1 << 64) - 1)
    return bits | (1 << 63)


def binary64_ulp_distance_v01(left_binary64_hex: str, right_binary64_hex: str) -> int:
    """Return monotone IEEE-754 ULP steps with signed zeros one step apart.

    Cross-sign distances include the transition from negative zero to positive zero;
    for example, ``-min_subnormal`` to ``+min_subnormal`` has distance three.
    """

    if type(left_binary64_hex) is not str or type(right_binary64_hex) is not str:
        raise TypeError("binary64 hexadecimal inputs must have exact type str")
    left = _required_finite_binary64(left_binary64_hex, name="left_binary64_hex")
    right = _required_finite_binary64(right_binary64_hex, name="right_binary64_hex")
    return abs(_binary64_monotone_code(left) - _binary64_monotone_code(right))


def _difference_record(
    *,
    pointer: str,
    left_present: bool,
    left_value: object,
    right_present: bool,
    right_value: object,
) -> dict[str, Any]:
    leaf_name = pointer.rsplit("/", maxsplit=1)[-1].replace("~1", "/").replace("~0", "~")
    binary64_field = leaf_name.endswith("_binary64_hex")
    left_float = _canonical_binary64_hex(left_value) if left_present and binary64_field else None
    right_float = _canonical_binary64_hex(right_value) if right_present and binary64_field else None
    absolute_difference = None
    absolute_difference_overflow = False
    ulp_distance = None
    if left_float is not None and right_float is not None:
        decoded_absolute_difference = abs(left_float - right_float)
        if math.isfinite(decoded_absolute_difference):
            absolute_difference = decoded_absolute_difference.hex()
        else:
            absolute_difference_overflow = True
        ulp_distance = binary64_ulp_distance_v01(left_value, right_value)
    decision_flip = (
        left_present
        and right_present
        and type(left_value) is bool
        and type(right_value) is bool
        and left_value is not right_value
    )
    status_change = (
        left_present
        and right_present
        and type(left_value) is str
        and type(right_value) is str
        and left_value != right_value
        and (leaf_name == "status" or leaf_name.endswith(("_status", "_role")))
    )
    return {
        "binary64_absolute_difference_hex": absolute_difference,
        "binary64_absolute_difference_overflow": absolute_difference_overflow,
        "binary64_ulp_distance": ulp_distance,
        "decision_flip": decision_flip,
        "json_pointer": pointer or "/",
        "left_present": left_present,
        "left_value": _json_clone(left_value) if left_present else None,
        "right_present": right_present,
        "right_value": _json_clone(right_value) if right_present else None,
        "status_change": status_change,
    }


def _recursive_leaf_differences(
    left: object,
    right: object,
    *,
    root_pointer: str = "",
) -> list[dict[str, Any]]:
    differences: list[dict[str, Any]] = []

    def visit(left_value: object, right_value: object, pointer: str) -> None:
        if type(left_value) is dict and type(right_value) is dict:
            keys = sorted(set(left_value) | set(right_value))
            if not keys and left_value != right_value:
                differences.append(
                    _difference_record(
                        pointer=pointer,
                        left_present=True,
                        left_value=left_value,
                        right_present=True,
                        right_value=right_value,
                    )
                )
            for key in keys:
                child_pointer = f"{pointer}/{_pointer_segment(key)}"
                if key not in left_value:
                    differences.append(
                        _difference_record(
                            pointer=child_pointer,
                            left_present=False,
                            left_value=None,
                            right_present=True,
                            right_value=right_value[key],
                        )
                    )
                elif key not in right_value:
                    differences.append(
                        _difference_record(
                            pointer=child_pointer,
                            left_present=True,
                            left_value=left_value[key],
                            right_present=False,
                            right_value=None,
                        )
                    )
                else:
                    visit(left_value[key], right_value[key], child_pointer)
            return
        if type(left_value) is list and type(right_value) is list:
            for index in range(max(len(left_value), len(right_value))):
                child_pointer = f"{pointer}/{index}"
                if index >= len(left_value):
                    differences.append(
                        _difference_record(
                            pointer=child_pointer,
                            left_present=False,
                            left_value=None,
                            right_present=True,
                            right_value=right_value[index],
                        )
                    )
                elif index >= len(right_value):
                    differences.append(
                        _difference_record(
                            pointer=child_pointer,
                            left_present=True,
                            left_value=left_value[index],
                            right_present=False,
                            right_value=None,
                        )
                    )
                else:
                    visit(left_value[index], right_value[index], child_pointer)
            return
        if left_value != right_value or type(left_value) is not type(right_value):
            differences.append(
                _difference_record(
                    pointer=pointer,
                    left_present=True,
                    left_value=left_value,
                    right_present=True,
                    right_value=right_value,
                )
            )

    visit(left, right, root_pointer)
    return differences


def _comparison_payload_from_projections(
    left: FH1FiniteClusterServerSemanticProjectionV01,
    right: FH1FiniteClusterServerSemanticProjectionV01,
) -> dict[str, Any]:
    left_payload = _validated_projection_payload(left)
    right_payload = _validated_projection_payload(right)
    left_key = left_payload["comparison_key"]
    right_key = right_payload["comparison_key"]
    comparability_mismatches = [
        {
            "field": field,
            "left_value": left_key[field],
            "right_value": right_key[field],
        }
        for field in _COMPARABILITY_FIELDS
        if left_key[field] != right_key[field]
    ]
    exact_transport_equality = left.canonical_json_bytes() == right.canonical_json_bytes()
    left_source_verified = left.local_source_replay_verified
    right_source_verified = right.local_source_replay_verified
    if comparability_mismatches:
        status = "INCOMPARABLE"
        exact_equality = None
        differences: list[dict[str, Any]] = []
        paired_finite_binary64_difference_count = None
        decision_flip_count = None
        leaf_difference_count = None
        status_change_count = None
    elif not left_source_verified or not right_source_verified:
        status = "UNVERIFIED_TRANSPORT_ONLY"
        exact_equality = None
        differences = _recursive_leaf_differences(
            left_payload["result_semantics"],
            right_payload["result_semantics"],
            root_pointer="/result_semantics",
        )
        paired_finite_binary64_difference_count = sum(
            item["binary64_ulp_distance"] is not None for item in differences
        )
        decision_flip_count = sum(item["decision_flip"] for item in differences)
        leaf_difference_count = len(differences)
        status_change_count = sum(item["status_change"] for item in differences)
    else:
        status = "COMPARABLE_LOCAL_SOURCE_REPLAY_DIAGNOSTIC_ONLY"
        differences = _recursive_leaf_differences(
            left_payload["result_semantics"],
            right_payload["result_semantics"],
            root_pointer="/result_semantics",
        )
        exact_equality = exact_transport_equality
        paired_finite_binary64_difference_count = sum(
            item["binary64_ulp_distance"] is not None for item in differences
        )
        decision_flip_count = sum(item["decision_flip"] for item in differences)
        leaf_difference_count = len(differences)
        status_change_count = sum(item["status_change"] for item in differences)
    return {
        "artifact_purpose": ARTIFACT_PURPOSE,
        "authority": dict(_PERMANENT_NON_AUTHORITY),
        "comparison": {
            "aggregation_performed": False,
            "paired_finite_binary64_leaf_difference_count": paired_finite_binary64_difference_count,
            "binary64_ulp_distance_definition": BINARY64_ULP_DISTANCE_DEFINITION,
            "cross_machine_pooling_performed": False,
            "independent_manifest_verified": False,
            "machine_bound_replay_receipt_verified": False,
            "scientific_repeatability_assessment_available": False,
            "decision_flip_count": decision_flip_count,
            "exact_semantic_equality": exact_equality,
            "exact_transport_byte_equality": exact_transport_equality,
            "comparability_mismatches": comparability_mismatches,
            "left_local_source_replay_verified": left_source_verified,
            "recursive_leaf_difference_count": leaf_difference_count,
            "required_comparability_fields": list(_COMPARABILITY_FIELDS),
            "right_local_source_replay_verified": right_source_verified,
            "status": status,
            "status_change_count": status_change_count,
        },
        "differences": differences,
        "left_semantic_projection_sha256": left.semantic_projection_sha256,
        "pooling": dict(_PERMANENT_NON_POOLING),
        "right_semantic_projection_sha256": right.semantic_projection_sha256,
        "schema_version": SEMANTIC_COMPARISON_SCHEMA_VERSION,
    }


def _validated_comparison_payload(
    comparison: FH1FiniteClusterServerSemanticComparisonV01,
) -> dict[str, Any]:
    payload = _artifact_payload(
        comparison,
        exact_type=FH1FiniteClusterServerSemanticComparisonV01,
        provenance=_COMPARISON_PROVENANCE,
        name="F-H1 server semantic comparison",
    )
    if set(payload) != {
        "artifact_purpose",
        "authority",
        "comparison",
        "differences",
        "left_semantic_projection_sha256",
        "pooling",
        "right_semantic_projection_sha256",
        "schema_version",
    }:
        raise FH1FiniteClusterServerBundleError("semantic comparison has an unexpected schema")
    if (
        payload["schema_version"] != SEMANTIC_COMPARISON_SCHEMA_VERSION
        or payload["artifact_purpose"] != ARTIFACT_PURPOSE
        or not _exact_tree_equal(payload["authority"], _PERMANENT_NON_AUTHORITY)
        or not _exact_tree_equal(payload["pooling"], _PERMANENT_NON_POOLING)
    ):
        raise FH1FiniteClusterServerBundleError("semantic comparison semantics drifted")
    _require_digest(
        payload["left_semantic_projection_sha256"], name="left semantic projection digest"
    )
    _require_digest(
        payload["right_semantic_projection_sha256"], name="right semantic projection digest"
    )
    summary = payload["comparison"]
    if type(summary) is not dict or set(summary) != {
        "aggregation_performed",
        "paired_finite_binary64_leaf_difference_count",
        "binary64_ulp_distance_definition",
        "cross_machine_pooling_performed",
        "independent_manifest_verified",
        "machine_bound_replay_receipt_verified",
        "scientific_repeatability_assessment_available",
        "decision_flip_count",
        "exact_semantic_equality",
        "exact_transport_byte_equality",
        "comparability_mismatches",
        "left_local_source_replay_verified",
        "recursive_leaf_difference_count",
        "required_comparability_fields",
        "right_local_source_replay_verified",
        "status",
        "status_change_count",
    }:
        raise FH1FiniteClusterServerBundleError("comparison summary has an unexpected schema")
    if (
        summary["aggregation_performed"] is not False
        or summary["cross_machine_pooling_performed"] is not False
        or summary["independent_manifest_verified"] is not False
        or summary["machine_bound_replay_receipt_verified"] is not False
        or summary["scientific_repeatability_assessment_available"] is not False
        or summary["binary64_ulp_distance_definition"] != BINARY64_ULP_DISTANCE_DEFINITION
        or summary["required_comparability_fields"] != list(_COMPARABILITY_FIELDS)
        or type(summary["exact_transport_byte_equality"]) is not bool
        or type(summary["left_local_source_replay_verified"]) is not bool
        or type(summary["right_local_source_replay_verified"]) is not bool
        or type(payload["differences"]) is not list
    ):
        raise FH1FiniteClusterServerBundleError("comparison non-pooling semantics drifted")
    if type(summary["comparability_mismatches"]) is not list:
        raise FH1FiniteClusterServerBundleError("comparability mismatches must be a list")
    for mismatch in summary["comparability_mismatches"]:
        if (
            type(mismatch) is not dict
            or set(mismatch) != {"field", "left_value", "right_value"}
            or mismatch["field"] not in _COMPARABILITY_FIELDS
            or mismatch["left_value"] == mismatch["right_value"]
        ):
            raise FH1FiniteClusterServerBundleError("comparability mismatch record is invalid")
    difference_keys = {
        "binary64_absolute_difference_hex",
        "binary64_absolute_difference_overflow",
        "binary64_ulp_distance",
        "decision_flip",
        "json_pointer",
        "left_present",
        "left_value",
        "right_present",
        "right_value",
        "status_change",
    }
    for difference in payload["differences"]:
        if type(difference) is not dict or set(difference) != difference_keys:
            raise FH1FiniteClusterServerBundleError("recursive leaf difference is invalid")
        if (
            type(difference["json_pointer"]) is not str
            or not difference["json_pointer"].startswith("/")
            or type(difference["left_present"]) is not bool
            or type(difference["right_present"]) is not bool
            or type(difference["binary64_absolute_difference_overflow"]) is not bool
            or type(difference["decision_flip"]) is not bool
            or type(difference["status_change"]) is not bool
        ):
            raise FH1FiniteClusterServerBundleError("recursive leaf difference types drifted")
        if not difference["left_present"] and difference["left_value"] is not None:
            raise FH1FiniteClusterServerBundleError("absent left leaf must use null value")
        if not difference["right_present"] and difference["right_value"] is not None:
            raise FH1FiniteClusterServerBundleError("absent right leaf must use null value")
        absolute_difference = difference["binary64_absolute_difference_hex"]
        absolute_difference_overflow = difference["binary64_absolute_difference_overflow"]
        ulp_distance = difference["binary64_ulp_distance"]
        leaf_name = difference["json_pointer"].rsplit("/", maxsplit=1)[-1]
        leaf_name = leaf_name.replace("~1", "/").replace("~0", "~")
        left_float = (
            _canonical_binary64_hex(difference["left_value"])
            if difference["left_present"] and leaf_name.endswith("_binary64_hex")
            else None
        )
        right_float = (
            _canonical_binary64_hex(difference["right_value"])
            if difference["right_present"] and leaf_name.endswith("_binary64_hex")
            else None
        )
        if left_float is None or right_float is None:
            if (
                absolute_difference is not None
                or absolute_difference_overflow is not False
                or ulp_distance is not None
            ):
                raise FH1FiniteClusterServerBundleError(
                    "binary64 metrics require paired canonical finite leaves"
                )
        elif type(ulp_distance) is not int or ulp_distance < 0:
            raise FH1FiniteClusterServerBundleError("binary64 difference metrics are invalid")
        else:
            expected_absolute_difference = abs(left_float - right_float)
            expected_overflow = not math.isfinite(expected_absolute_difference)
            if (
                ulp_distance
                != binary64_ulp_distance_v01(difference["left_value"], difference["right_value"])
                or absolute_difference_overflow is not expected_overflow
                or (expected_overflow and absolute_difference is not None)
                or (
                    not expected_overflow
                    and absolute_difference != expected_absolute_difference.hex()
                )
            ):
                raise FH1FiniteClusterServerBundleError(
                    "binary64 difference metrics differ from their leaves"
                )
    if summary["status"] == "INCOMPARABLE":
        if (
            not summary["comparability_mismatches"]
            or payload["differences"] != []
            or summary["exact_semantic_equality"] is not None
            or summary["exact_transport_byte_equality"] is not False
            or summary["paired_finite_binary64_leaf_difference_count"] is not None
            or summary["decision_flip_count"] is not None
            or summary["recursive_leaf_difference_count"] is not None
            or summary["status_change_count"] is not None
        ):
            raise FH1FiniteClusterServerBundleError("incomparable projection handling drifted")
    elif summary["status"] == "UNVERIFIED_TRANSPORT_ONLY":
        if (
            summary["comparability_mismatches"] != []
            or (
                summary["left_local_source_replay_verified"]
                and summary["right_local_source_replay_verified"]
            )
            or summary["exact_semantic_equality"] is not None
        ):
            raise FH1FiniteClusterServerBundleError("unverified transport handling drifted")
        if summary["recursive_leaf_difference_count"] != len(payload["differences"]):
            raise FH1FiniteClusterServerBundleError("transport recursive difference count drifted")
        if summary["paired_finite_binary64_leaf_difference_count"] != sum(
            item.get("binary64_ulp_distance") is not None for item in payload["differences"]
        ):
            raise FH1FiniteClusterServerBundleError(
                "transport paired-finite binary64 difference count drifted"
            )
        if summary["decision_flip_count"] != sum(
            item.get("decision_flip") is True for item in payload["differences"]
        ):
            raise FH1FiniteClusterServerBundleError("transport decision-flip count drifted")
        if summary["status_change_count"] != sum(
            item.get("status_change") is True for item in payload["differences"]
        ):
            raise FH1FiniteClusterServerBundleError("transport status-change count drifted")
    elif summary["status"] == "COMPARABLE_LOCAL_SOURCE_REPLAY_DIAGNOSTIC_ONLY":
        if (
            summary["comparability_mismatches"] != []
            or summary["left_local_source_replay_verified"] is not True
            or summary["right_local_source_replay_verified"] is not True
        ):
            raise FH1FiniteClusterServerBundleError("comparable projection identity drifted")
        if summary["recursive_leaf_difference_count"] != len(payload["differences"]):
            raise FH1FiniteClusterServerBundleError("recursive difference count drifted")
        if summary["paired_finite_binary64_leaf_difference_count"] != sum(
            item.get("binary64_ulp_distance") is not None for item in payload["differences"]
        ):
            raise FH1FiniteClusterServerBundleError(
                "paired-finite binary64 difference count drifted"
            )
        if summary["decision_flip_count"] != sum(
            item.get("decision_flip") is True for item in payload["differences"]
        ):
            raise FH1FiniteClusterServerBundleError("decision-flip count drifted")
        if summary["status_change_count"] != sum(
            item.get("status_change") is True for item in payload["differences"]
        ):
            raise FH1FiniteClusterServerBundleError("status-change count drifted")
        if (
            summary["exact_semantic_equality"] is not (not payload["differences"])
            or summary["exact_semantic_equality"] is not summary["exact_transport_byte_equality"]
        ):
            raise FH1FiniteClusterServerBundleError("exact semantic equality flag drifted")
    else:
        raise FH1FiniteClusterServerBundleError("comparison status is invalid")
    try:
        left = comparison._left
        right = comparison._right
    except AttributeError as exc:
        raise FH1FiniteClusterServerBundleError(
            "semantic comparison lacks factory-bound projections"
        ) from exc
    if (
        type(left) is not FH1FiniteClusterServerSemanticProjectionV01
        or type(right) is not FH1FiniteClusterServerSemanticProjectionV01
    ):
        raise FH1FiniteClusterServerBundleError(
            "semantic comparison bound projections have invalid exact types"
        )
    if (
        summary["left_local_source_replay_verified"] is not left.local_source_replay_verified
        or summary["right_local_source_replay_verified"] is not right.local_source_replay_verified
        or summary["exact_transport_byte_equality"]
        is not (left.canonical_json_bytes() == right.canonical_json_bytes())
    ):
        raise FH1FiniteClusterServerBundleError(
            "semantic comparison source or transport binding drifted"
        )
    expected_raw = _canonical_bytes(_comparison_payload_from_projections(left, right))
    if comparison._canonical_bytes != expected_raw:
        raise FH1FiniteClusterServerBundleError(
            "semantic comparison differs from its bound projections"
        )
    return payload


def compare_fh1_finite_cluster_server_semantic_projections_v01(
    left: FH1FiniteClusterServerSemanticProjectionV01,
    right: FH1FiniteClusterServerSemanticProjectionV01,
) -> FH1FiniteClusterServerSemanticComparisonV01:
    """Compare two projections exactly, without pooling or cross-machine aggregation."""

    if type(left) is not FH1FiniteClusterServerSemanticProjectionV01:
        raise TypeError("left must have exact type FH1FiniteClusterServerSemanticProjectionV01")
    if type(right) is not FH1FiniteClusterServerSemanticProjectionV01:
        raise TypeError("right must have exact type FH1FiniteClusterServerSemanticProjectionV01")
    validate_fh1_finite_cluster_server_semantic_projection_v01(left)
    validate_fh1_finite_cluster_server_semantic_projection_v01(right)
    payload = _comparison_payload_from_projections(left, right)
    raw = _canonical_bytes(payload)
    if len(raw) > _MAX_ARTIFACT_BYTES:
        raise FH1FiniteClusterServerBundleError("semantic comparison exceeds byte cap")
    comparison = object.__new__(FH1FiniteClusterServerSemanticComparisonV01)
    object.__setattr__(comparison, "_canonical_bytes", raw)
    object.__setattr__(comparison, "_digest", _sha256(raw))
    object.__setattr__(comparison, "_left", left)
    object.__setattr__(comparison, "_provenance", _COMPARISON_PROVENANCE)
    object.__setattr__(comparison, "_right", right)
    _validated_comparison_payload(comparison)
    return comparison


def validate_fh1_finite_cluster_server_semantic_comparison_v01(
    comparison: FH1FiniteClusterServerSemanticComparisonV01,
) -> bool:
    """Revalidate both bound projections and reproduce exact comparison bytes."""

    _validated_comparison_payload(comparison)
    try:
        left = comparison._left
        right = comparison._right
    except AttributeError as exc:
        raise FH1FiniteClusterServerBundleError(
            "semantic comparison lacks factory-bound projections"
        ) from exc
    validate_fh1_finite_cluster_server_semantic_projection_v01(left)
    validate_fh1_finite_cluster_server_semantic_projection_v01(right)
    expected_raw = _canonical_bytes(_comparison_payload_from_projections(left, right))
    if comparison._canonical_bytes != expected_raw or comparison._digest != _sha256(expected_raw):
        raise FH1FiniteClusterServerBundleError(
            "semantic comparison differs from its validated bound projections"
        )
    return True


__all__ = [
    "ARTIFACT_PURPOSE",
    "BINARY64_ULP_DISTANCE_DEFINITION",
    "FH1FiniteClusterServerBundleError",
    "FH1FiniteClusterServerSemanticComparisonV01",
    "FH1FiniteClusterServerSemanticProjectionV01",
    "SEMANTIC_COMPARISON_SCHEMA_VERSION",
    "SEMANTIC_PROJECTION_SCHEMA_VERSION",
    "binary64_ulp_distance_v01",
    "build_fh1_finite_cluster_transport_projection_from_factory_result_v01",
    "build_fh1_finite_cluster_server_semantic_projection_v01",
    "compare_fh1_finite_cluster_server_semantic_projections_v01",
    "load_fh1_finite_cluster_server_semantic_projection_v01",
    "materialize_fh1_finite_cluster_power_scenario_from_server_projection_v01",
    "validate_fh1_finite_cluster_server_semantic_comparison_v01",
    "validate_fh1_finite_cluster_server_semantic_projection_source_replay_v01",
    "validate_fh1_finite_cluster_server_semantic_projection_v01",
]
