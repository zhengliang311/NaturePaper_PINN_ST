"""Zero-outcome operating-characteristic laboratory for F-H1 finite-cluster methods.

It generates bounded paired Brier-score rows and evaluates the two genuinely distinct
candidate families: CR1/Student-t and the common restricted wild-cluster bootstrap.
It reads no study outcome, selects no method and authorizes no scientific claim.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
from types import MappingProxyType
from typing import Any, Final, Literal

import numpy as np
import scipy
from scipy import stats

from cascade_pinn.evaluation.fh1_finite_cluster_inference import (
    _MAX_BOOTSTRAP_TRANSFORMED_ELEMENTS,
    FH1FiniteClusterInferenceError,
    _candidate_method_payload,
)

SCENARIO_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-POWER-SCENARIO-v0.1"
RESULT_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-POWER-RESULT-v0.1"
ARTIFACT_PURPOSE = "ZERO_OUTCOME_NON_AUTHORIZING_FINITE_CLUSTER_METHOD_LAB"
RNG_ALGORITHM = "numpy.random.PCG64"
RNG_STREAM_POLICY = "SeedSequence(seed).spawn(boundary_dgp,boundary_wcr,target_dgp,target_wcr)"
GENERATOR_MODEL = "BOUNDED_CENTERED_BETA_BRIER_IMPROVEMENT_MIXTURE-v0.1"
UNKNOWN_HANDLING_RULE = "CURRENT_SCORE_BRIDGE_BLOCK_ANY_UNKNOWN"
_MAX_RECORD_BYTES = 16_000_000
_MAX_CITIES = 10_000
_MAX_PARENT_CLUSTERS = 25_000
_MAX_MC_REPLICATES = 1_000_000
_MAX_SIMULATED_PARENT_CLUSTER_ROWS = 100_000_000
_MAX_LAB_WCR_TRANSFORMED_ELEMENTS = 10_000_000_000
_REQUIRED_MONTE_CARLO_CONFIDENCE_LEVEL = 0.99

InferenceClusterLevel = Literal["PARENT_CLUSTER", "CITY"]
DependenceAnalysisMode = Literal[
    "MATCHED_REFERENCE_STRUCTURE",
    "KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST",
]

_AUTHORITY: Final = {
    "automatic_method_selection_authorized": False,
    "automatic_sample_size_freeze_authorized": False,
    "confirmatory_inference_authorized": False,
    "finite_cluster_method_validated": False,
    "locked_outcomes_accessed": False,
    "publication_claim_authorized": False,
    "scientific_claim_established": False,
    "scientific_design_passed": False,
}
FAILURE_SCENARIO_ROLE: Final = "PARENT_CLUSTER_ROW_LEVEL_ALL_OR_NONE_FAILURE_POINT_MASS_STRESS_ONLY"
FAILURE_GATE_SEMANTICS: Final = "INFERENCE_WEIGHTED_PARENT_ROW_PROXY_NOT_GLOBAL_PAIRED_ATTEMPT_RATE"
REFERENCE_ROLE_BLOCKERS: Final = (
    "PRODUCTION_SCORE_BRIDGE_HIERARCHY_NOT_REPRODUCED",
    "PAIRED_ATTEMPT_FAILURE_PROCESS_NOT_REPRODUCED",
    "PARTIAL_PARENT_CLUSTER_FAILURE_NOT_REPRESENTED",
    "PRODUCTION_FAILURE_GATE_WEIGHTING_NOT_REPRODUCED",
    "COMPOSITE_NULL_EFFECT_GRID_NOT_IMPLEMENTED",
    "ALTERNATIVE_POWER_CURVE_NOT_IMPLEMENTED",
    "LEAST_FAVOURABLE_BOUNDARY_NOT_PROVED",
    "WCR_CONFIDENCE_BOUND_INVERSION_NOT_IMPLEMENTED",
)
_REASON_CODES: Final = (
    "ZERO_OUTCOME_SYNTHETIC_METHOD_EXPERIMENT",
    "CR1_STUDENT_T_IS_DIAGNOSTIC_ONLY",
    "COMMON_RESTRICTED_WCR_IS_DIAGNOSTIC_ONLY",
    "CR2_EQUALS_CR1_IN_CURRENT_PURE_INTERCEPT_MODEL",
    "WCR_S_EQUALS_WCR_C_IN_CURRENT_FULLY_RESTRICTED_MODEL",
    "WCR_CONFIDENCE_BOUND_INVERSION_NOT_IMPLEMENTED",
    "UNKNOWN_ENDPOINT_BLOCKS_THE_COMPLETE_REPLICATE",
    "MONTE_CARLO_REPLICATES_SEEDS_AND_MACHINES_ARE_NOT_SCIENTIFIC_SAMPLE_SIZE",
    "CROSS_MACHINE_MONTE_CARLO_POOLING_FORBIDDEN",
    "NO_AUTOMATIC_METHOD_OR_SAMPLE_SIZE_RECOMMENDATION",
    "OUTCOME_DEPENDENT_UNKNOWN_SELECTION_IS_STRESS_NOT_REFERENCE_POWER",
    "POOLED_ENDPOINT_COUNTS_ARE_DESCRIPTIVE_WITHOUT_BINOMIAL_INTERVAL_CLAIM",
    "METHOD_SPECIFIC_CONDITIONAL_RATES_ARE_NOT_DIRECTLY_COMPARABLE",
    "ALL_REQUIRED_MONTE_CARLO_INTERVALS_ENTER_NUMERICAL_ADEQUACY",
    "SAMPLED_WCR_FINAL_DECISION_STABILITY_IS_REPORTED_SEPARATELY",
    "SAMPLED_WCR_INTERVALS_USE_BONFERRONI_FAMILYWISE_CONFIDENCE_CONTROL",
    "EVALUABILITY_REQUIRES_WILSON_LOWER_BOUND_ABOVE_DECLARED_MINIMUM",
    "ALGORITHM_NUMERICAL_FAILURE_FORCES_NUMERICAL_INADEQUACY",
    "RELIABILITY_GATE_EFFECTS_ARE_SEPARATELY_ACCOUNTED",
    "UNGATED_NOMINAL_REJECTION_RATES_ARE_SEPARATE_FROM_WORKFLOW_PASS_RATES",
    "SAMPLED_WCR_UNGATED_DECISION_STABILITY_IS_REQUIRED_FOR_NUMERICAL_ADEQUACY",
    *REFERENCE_ROLE_BLOCKERS,
)


class FH1FiniteClusterPowerLabError(ValueError):
    """Raised when an F-H1 power-laboratory contract fails closed."""


def _canonical_bytes(value: object) -> bytes:
    try:
        return (
            json.dumps(
                value,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            + b"\n"
        )
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise FH1FiniteClusterPowerLabError("artifact is not canonical-JSON serializable") from exc


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _hex(value: float) -> str:
    if not math.isfinite(value):
        raise FH1FiniteClusterPowerLabError("non-finite value cannot enter an artifact")
    return (0.0 if value == 0.0 else float(value)).hex()


def _finite_hex(value: object, *, name: str) -> float:
    if type(value) is not str:
        raise FH1FiniteClusterPowerLabError(
            f"{name} must be a canonical binary64 hexadecimal string"
        )
    try:
        decoded = float.fromhex(value)
    except ValueError as exc:
        raise FH1FiniteClusterPowerLabError(f"{name} is not binary64 hexadecimal") from exc
    if not math.isfinite(decoded) or _hex(decoded) != value:
        raise FH1FiniteClusterPowerLabError(f"{name} is not canonical finite binary64 hexadecimal")
    return decoded


def _exact_float(
    value: object,
    *,
    name: str,
    minimum: float | None = None,
    maximum: float | None = None,
    minimum_open: bool = False,
    maximum_open: bool = False,
) -> float:
    if type(value) is not float or not math.isfinite(value):
        raise FH1FiniteClusterPowerLabError(f"{name} must be an exact finite float")
    checked = 0.0 if value == 0.0 else value
    if minimum is not None and (checked < minimum or (minimum_open and checked == minimum)):
        relation = "greater than" if minimum_open else "at least"
        raise FH1FiniteClusterPowerLabError(f"{name} must be {relation} {minimum}")
    if maximum is not None and (checked > maximum or (maximum_open and checked == maximum)):
        relation = "less than" if maximum_open else "at most"
        raise FH1FiniteClusterPowerLabError(f"{name} must be {relation} {maximum}")
    return checked


def _exact_int(value: object, *, name: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise FH1FiniteClusterPowerLabError(
            f"{name} must be an exact integer in [{minimum}, {maximum}]"
        )
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or not value or value != value.strip() or len(value) > 256:
        raise FH1FiniteClusterPowerLabError(f"{name} must be a bounded non-empty exact string")
    if any(ord(character) < 32 for character in value):
        raise FH1FiniteClusterPowerLabError(f"{name} contains a control character")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str or len(value) != 64:
        raise FH1FiniteClusterPowerLabError(f"{name} must be a lowercase SHA-256 digest")
    if any(character not in "0123456789abcdef" for character in value):
        raise FH1FiniteClusterPowerLabError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _strict_json_object(raw: bytes, *, name: str) -> dict[str, Any]:
    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        decoded: dict[str, Any] = {}
        for key, value in pairs:
            if key in decoded:
                raise FH1FiniteClusterPowerLabError(f"{name} contains a duplicate JSON object key")
            decoded[key] = value
        return decoded

    def reject_nonstandard_constant(value: str) -> None:
        raise FH1FiniteClusterPowerLabError(f"{name} contains a non-standard JSON constant {value}")

    try:
        decoded = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_nonstandard_constant,
        )
    except FH1FiniteClusterPowerLabError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise FH1FiniteClusterPowerLabError(
            f"{name} must be a canonical UTF-8 JSON object"
        ) from exc
    if type(decoded) is not dict:
        raise FH1FiniteClusterPowerLabError(f"{name} must be a canonical UTF-8 JSON object")
    return decoded


def _exact_tree_equal(observed: object, expected: object) -> bool:
    if type(observed) is not type(expected):
        return False
    if type(expected) is dict:
        observed_dict = observed
        expected_dict = expected
        if len(observed_dict) != len(expected_dict):
            return False
        for expected_key, expected_value in expected_dict.items():
            matching_keys = [
                observed_key
                for observed_key in observed_dict
                if type(observed_key) is type(expected_key) and observed_key == expected_key
            ]
            if len(matching_keys) != 1:
                return False
            if not _exact_tree_equal(
                observed_dict[matching_keys[0]],
                expected_value,
            ):
                return False
        return True
    if type(expected) in (tuple, list):
        return len(observed) == len(expected) and all(
            _exact_tree_equal(observed_value, expected_value)
            for observed_value, expected_value in zip(observed, expected, strict=True)
        )
    if type(expected) is float:
        return observed.hex() == expected.hex()
    return observed == expected


def _canonical_json_object_record(value: object, *, name: str) -> bytes:
    if type(value) is not bytes or not value or len(value) > _MAX_RECORD_BYTES:
        raise FH1FiniteClusterPowerLabError(f"{name} must be non-empty bounded exact bytes")
    raw = bytes(value)
    decoded = _strict_json_object(raw, name=name)
    if _canonical_bytes(decoded) != raw:
        raise FH1FiniteClusterPowerLabError(f"{name} must be a canonical UTF-8 JSON object")
    return raw


def _runtime_environment() -> dict[str, Any]:
    bits, linkage = platform.architecture()
    return {
        "architecture": {"bits": bits, "linkage": linkage},
        "machine": platform.machine(),
        "numpy_version": np.__version__,
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "runtime_environment_semantics_externally_verified": False,
        "scipy_version": scipy.__version__,
    }


def _roster(
    value: object,
    *,
    name: str,
    integer_values: bool,
) -> tuple[tuple[str, int | float], ...]:
    if type(value) is not tuple or not value or len(value) > _MAX_CITIES:
        raise FH1FiniteClusterPowerLabError(f"{name} must be a non-empty bounded tuple")
    rows: list[tuple[str, int | float]] = []
    for index, row in enumerate(value):
        if type(row) is not tuple or len(row) != 2:
            raise FH1FiniteClusterPowerLabError(f"{name}[{index}] must be an exact pair")
        city = _identifier(row[0], name=f"{name}[{index}] city")
        if integer_values:
            number: int | float = _exact_int(
                row[1],
                name=f"{name}[{index}] value",
                minimum=1,
                maximum=_MAX_PARENT_CLUSTERS,
            )
        else:
            number = _exact_float(
                row[1],
                name=f"{name}[{index}] value",
                minimum=0.0,
                maximum=100.0,
            )
        rows.append((city, number))
    if len({city for city, _ in rows}) != len(rows):
        raise FH1FiniteClusterPowerLabError(f"{name} contains duplicate cities")
    return tuple(sorted(rows, key=lambda row: row[0]))


def _weighted_city_average(
    values: dict[str, float],
    counts: dict[str, int],
    *,
    inference_cluster_level: InferenceClusterLevel,
) -> float:
    if inference_cluster_level == "PARENT_CLUSTER":
        total = math.fsum(counts.values())
        return math.fsum(counts[city] * values[city] for city in counts) / total
    return math.fsum(values.values()) / len(values)


def _inference_weighted_rate(
    indicators: np.ndarray,
    city_indices: dict[str, np.ndarray],
    *,
    inference_cluster_level: InferenceClusterLevel,
) -> float:
    numeric = np.asarray(indicators, dtype=np.float64)
    if inference_cluster_level == "PARENT_CLUSTER":
        return float(np.mean(numeric, dtype=np.float64))
    return math.fsum(
        float(np.mean(numeric[indices], dtype=np.float64)) for indices in city_indices.values()
    ) / len(city_indices)


def _analysis_values(
    improvements: np.ndarray,
    city_indices: dict[str, np.ndarray],
    *,
    inference_cluster_level: InferenceClusterLevel,
) -> np.ndarray:
    if inference_cluster_level == "PARENT_CLUSTER":
        return improvements
    return np.asarray(
        [
            float(np.mean(improvements[indices], dtype=np.float64))
            for indices in city_indices.values()
        ],
        dtype=np.float64,
    )


def _wilson_rate(successes: int, trials: int, confidence_level: float) -> dict[str, Any]:
    if trials == 0:
        return {
            "count": successes,
            "denominator": 0,
            "estimate_binary64_hex": None,
            "interval_confidence_level_binary64_hex": _hex(confidence_level),
            "interval_lower_binary64_hex": None,
            "interval_method": "TWO_SIDED_WILSON_SCORE",
            "interval_upper_binary64_hex": None,
            "maximum_interval_half_width_binary64_hex": None,
        }
    estimate = successes / trials
    z = float(stats.norm.ppf(0.5 + confidence_level / 2.0))
    denominator = 1.0 + z * z / trials
    center = (estimate + z * z / (2.0 * trials)) / denominator
    half = (
        z
        * math.sqrt(estimate * (1.0 - estimate) / trials + z * z / (4.0 * trials * trials))
        / denominator
    )
    lower = max(0.0, center - half)
    upper = min(1.0, center + half)
    return {
        "count": successes,
        "denominator": trials,
        "estimate_binary64_hex": _hex(estimate),
        "interval_confidence_level_binary64_hex": _hex(confidence_level),
        "interval_lower_binary64_hex": _hex(lower),
        "interval_method": "TWO_SIDED_WILSON_SCORE",
        "interval_upper_binary64_hex": _hex(upper),
        "maximum_interval_half_width_binary64_hex": _hex(max(estimate - lower, upper - estimate)),
    }


def _descriptive_rate(successes: int, trials: int) -> dict[str, Any]:
    return {
        "count": successes,
        "denominator": trials,
        "estimate_binary64_hex": None if trials == 0 else _hex(successes / trials),
        "interval_confidence_level_binary64_hex": None,
        "interval_lower_binary64_hex": None,
        "interval_method": "NOT_APPLICABLE_DESCRIPTIVE_EVENT_ACCOUNTING_ONLY",
        "interval_upper_binary64_hex": None,
        "maximum_interval_half_width_binary64_hex": None,
    }


def _estimate_summary(
    values: list[float],
    truth: float | None,
    confidence_level: float,
) -> dict[str, Any]:
    if not values:
        return {
            "bias_binary64_hex": None,
            "evaluable_estimate_count": 0,
            "mean_estimate_binary64_hex": None,
            "mean_monte_carlo_interval_confidence_level_binary64_hex": _hex(confidence_level),
            "mean_monte_carlo_interval_lower_binary64_hex": None,
            "mean_monte_carlo_interval_maximum_half_width_binary64_hex": None,
            "mean_monte_carlo_interval_method": "STUDENT_T_ACROSS_INDEPENDENT_REPLICATES",
            "mean_monte_carlo_interval_upper_binary64_hex": None,
            "mean_monte_carlo_standard_error_binary64_hex": None,
            "reference_truth_binary64_hex": None if truth is None else _hex(truth),
            "rmse_binary64_hex": None,
            "rmse_monte_carlo_interval_lower_binary64_hex": None,
            "rmse_monte_carlo_interval_maximum_half_width_binary64_hex": None,
            "rmse_monte_carlo_interval_method": (
                "NOT_APPLICABLE_NO_REFERENCE_TRUTH"
                if truth is None
                else "STUDENT_T_INTERVAL_ON_MEAN_SQUARED_ERROR_SQUARE_ROOT_TRANSFORM"
            ),
            "rmse_monte_carlo_interval_upper_binary64_hex": None,
        }
    mean = math.fsum(values) / len(values)
    if len(values) < 2:
        standard_error = None
        lower = None
        upper = None
        mean_half_width = None
    else:
        centered_sum = math.fsum((value - mean) ** 2 for value in values)
        standard_error = math.sqrt(centered_sum / (len(values) * (len(values) - 1)))
        critical = float(stats.t.ppf(0.5 + confidence_level / 2.0, df=len(values) - 1))
        lower = mean - critical * standard_error
        upper = mean + critical * standard_error
        mean_half_width = max(mean - lower, upper - mean)

    if truth is None:
        bias = None
        rmse = None
        rmse_lower = None
        rmse_upper = None
        rmse_half_width = None
        rmse_method = "NOT_APPLICABLE_NO_REFERENCE_TRUTH"
    else:
        errors_squared = [(value - truth) ** 2 for value in values]
        mean_squared_error = math.fsum(errors_squared) / len(errors_squared)
        bias = mean - truth
        rmse = math.sqrt(mean_squared_error)
        rmse_method = "STUDENT_T_INTERVAL_ON_MEAN_SQUARED_ERROR_SQUARE_ROOT_TRANSFORM"
        if len(errors_squared) < 2:
            rmse_lower = None
            rmse_upper = None
            rmse_half_width = None
        else:
            mse_centered_sum = math.fsum(
                (value - mean_squared_error) ** 2 for value in errors_squared
            )
            mse_standard_error = math.sqrt(
                mse_centered_sum / (len(errors_squared) * (len(errors_squared) - 1))
            )
            mse_critical = float(
                stats.t.ppf(0.5 + confidence_level / 2.0, df=len(errors_squared) - 1)
            )
            rmse_lower = math.sqrt(max(0.0, mean_squared_error - mse_critical * mse_standard_error))
            rmse_upper = math.sqrt(max(0.0, mean_squared_error + mse_critical * mse_standard_error))
            rmse_half_width = max(rmse - rmse_lower, rmse_upper - rmse)

    return {
        "bias_binary64_hex": None if bias is None else _hex(bias),
        "evaluable_estimate_count": len(values),
        "mean_estimate_binary64_hex": _hex(mean),
        "mean_monte_carlo_interval_confidence_level_binary64_hex": _hex(confidence_level),
        "mean_monte_carlo_interval_lower_binary64_hex": None if lower is None else _hex(lower),
        "mean_monte_carlo_interval_maximum_half_width_binary64_hex": (
            None if mean_half_width is None else _hex(mean_half_width)
        ),
        "mean_monte_carlo_interval_method": "STUDENT_T_ACROSS_INDEPENDENT_REPLICATES",
        "mean_monte_carlo_interval_upper_binary64_hex": None if upper is None else _hex(upper),
        "mean_monte_carlo_standard_error_binary64_hex": (
            None if standard_error is None else _hex(standard_error)
        ),
        "reference_truth_binary64_hex": None if truth is None else _hex(truth),
        "rmse_binary64_hex": None if rmse is None else _hex(rmse),
        "rmse_monte_carlo_interval_lower_binary64_hex": (
            None if rmse_lower is None else _hex(rmse_lower)
        ),
        "rmse_monte_carlo_interval_maximum_half_width_binary64_hex": (
            None if rmse_half_width is None else _hex(rmse_half_width)
        ),
        "rmse_monte_carlo_interval_method": rmse_method,
        "rmse_monte_carlo_interval_upper_binary64_hex": (
            None if rmse_upper is None else _hex(rmse_upper)
        ),
    }


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1FiniteClusterPowerScenarioV01(_FactoryArtifact):
    """Factory-issued zero-outcome F-H1 method-laboratory scenario."""

    __slots__ = ("_canonical_bytes", "_digest", "_environment_raw", "_parameters", "_provenance")

    @property
    def scenario_sha256(self) -> str:
        _validated_scenario_payload(self)
        return self._digest

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_scenario_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    def canonical_json_bytes(self) -> bytes:
        _validated_scenario_payload(self)
        return bytes(self._canonical_bytes)


class FH1FiniteClusterPowerResultV01(_FactoryArtifact):
    """Factory-issued deterministic F-H1 operating-characteristic result."""

    __slots__ = ("_canonical_bytes", "_digest", "_provenance", "_scenario")

    @property
    def result_sha256(self) -> str:
        _validated_result_payload(self)
        return self._digest

    @property
    def boundary_null(self) -> dict[str, Any]:
        payload = _validated_result_payload(self)
        return json.loads(json.dumps(payload["boundary_null"]))

    @property
    def target_alternative(self) -> dict[str, Any]:
        payload = _validated_result_payload(self)
        return json.loads(json.dumps(payload["target_alternative"]))

    @property
    def numerical_adequacy(self) -> dict[str, Any]:
        payload = _validated_result_payload(self)
        return json.loads(json.dumps(payload["numerical_adequacy"]))

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_result_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    @property
    def confirmatory_inference_authorized(self) -> bool:
        _validated_result_payload(self)
        return False

    def canonical_json_bytes(self) -> bytes:
        _validated_result_payload(self)
        return bytes(self._canonical_bytes)


_SCENARIO_PROVENANCE = object()
_RESULT_PROVENANCE = object()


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
        raise FH1FiniteClusterPowerLabError(f"{name} is not factory issued") from exc
    if type(raw) is not bytes or not raw or len(raw) > _MAX_RECORD_BYTES:
        raise FH1FiniteClusterPowerLabError(f"{name} canonical bytes are invalid")
    if observed_provenance is not provenance:
        raise FH1FiniteClusterPowerLabError(f"{name} factory provenance is invalid")
    _digest(digest, name=f"{name} digest")
    if digest != _sha256(raw):
        raise FH1FiniteClusterPowerLabError(f"{name} digest differs from canonical bytes")
    payload = _strict_json_object(raw, name=name)
    if _canonical_bytes(payload) != raw:
        raise FH1FiniteClusterPowerLabError(f"{name} is not canonical JSON")
    return payload


def _validated_scenario_payload(
    scenario: FH1FiniteClusterPowerScenarioV01,
    *,
    require_factory_bindings: bool = True,
) -> dict[str, Any]:
    payload = _artifact_payload(
        scenario,
        exact_type=FH1FiniteClusterPowerScenarioV01,
        provenance=_SCENARIO_PROVENANCE,
        name="F-H1 power scenario",
    )
    required = {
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
    if set(payload) != required:
        raise FH1FiniteClusterPowerLabError("F-H1 power scenario has an unexpected schema")
    if (
        payload["schema_version"] != SCENARIO_SCHEMA_VERSION
        or payload["artifact_purpose"] != ARTIFACT_PURPOSE
        or payload["authority"] != _AUTHORITY
        or payload["reason_codes"] != list(_REASON_CODES)
    ):
        raise FH1FiniteClusterPowerLabError("F-H1 power scenario semantics drifted")
    if payload["rng"] != {
        "algorithm": RNG_ALGORITHM,
        "cross_machine_replicate_pooling_allowed": False,
        "duplicate_seed_replicate_pooling_allowed": False,
        "stream_policy": RNG_STREAM_POLICY,
        "stream_spawn_count": 4,
    }:
        raise FH1FiniteClusterPowerLabError("F-H1 power scenario RNG semantics drifted")
    if payload["identity"]["runtime_environment"] != _runtime_environment():
        raise FH1FiniteClusterPowerLabError(
            "F-H1 power scenario belongs to a different runtime environment"
        )
    try:
        environment_raw = scenario._environment_raw
    except AttributeError as exc:
        raise FH1FiniteClusterPowerLabError(
            "F-H1 power scenario lacks its bound compute environment record"
        ) from exc
    canonical_environment_raw = _canonical_json_object_record(
        environment_raw,
        name="bound compute environment record",
    )
    if (
        _sha256(canonical_environment_raw)
        != payload["identity"]["caller_compute_environment_record_sha256"]
    ):
        raise FH1FiniteClusterPowerLabError(
            "bound compute environment record differs from the scenario identity"
        )
    if require_factory_bindings:
        try:
            parameters = scenario._parameters
        except AttributeError as exc:
            raise FH1FiniteClusterPowerLabError(
                "F-H1 power scenario lacks factory-bound replay inputs"
            ) from exc
        if type(parameters) is not MappingProxyType:
            raise FH1FiniteClusterPowerLabError(
                "F-H1 power scenario replay parameters have an invalid exact type"
            )
        reconstructed_parameters = _scenario_factory_parameters_from_payload(
            payload,
            compute_environment_record_raw=canonical_environment_raw,
        )
        if not _exact_tree_equal(dict(parameters), reconstructed_parameters):
            raise FH1FiniteClusterPowerLabError(
                "F-H1 power scenario replay parameters differ from canonical identity"
            )
    return payload


def _validated_result_payload(result: FH1FiniteClusterPowerResultV01) -> dict[str, Any]:
    payload = _artifact_payload(
        result,
        exact_type=FH1FiniteClusterPowerResultV01,
        provenance=_RESULT_PROVENANCE,
        name="F-H1 power result",
    )
    required = {
        "artifact_purpose",
        "authority",
        "automatic_recommendation",
        "boundary_null",
        "method_identity",
        "numerical_adequacy",
        "reason_codes",
        "reference_inference",
        "result_schema_version",
        "scenario_sha256",
        "target_alternative",
        "unit_accounting",
    }
    if set(payload) != required:
        raise FH1FiniteClusterPowerLabError("F-H1 power result has an unexpected schema")
    if (
        payload["result_schema_version"] != RESULT_SCHEMA_VERSION
        or payload["artifact_purpose"] != ARTIFACT_PURPOSE
        or payload["authority"] != _AUTHORITY
        or payload["reason_codes"] != list(_REASON_CODES)
    ):
        raise FH1FiniteClusterPowerLabError("F-H1 power result semantics drifted")
    if payload["automatic_recommendation"] != {
        "confirmatory_method": None,
        "permitted": False,
        "sample_size": None,
        "status": "NO_AUTOMATIC_RECOMMENDATION_OR_FREEZE",
    }:
        raise FH1FiniteClusterPowerLabError("F-H1 automatic recommendation drifted")
    _digest(payload["scenario_sha256"], name="F-H1 power result scenario digest")
    try:
        bound_scenario = result._scenario
    except AttributeError as exc:
        raise FH1FiniteClusterPowerLabError("F-H1 power result lacks its bound scenario") from exc
    if type(bound_scenario) is not FH1FiniteClusterPowerScenarioV01:
        raise FH1FiniteClusterPowerLabError(
            "F-H1 power result bound scenario has an invalid exact type"
        )
    _validated_scenario_payload(bound_scenario)
    if payload["scenario_sha256"] != bound_scenario._digest:
        raise FH1FiniteClusterPowerLabError(
            "F-H1 power result differs from its bound scenario identity"
        )
    return payload


def _calibration_for_arm(
    desired_improvement: float,
    *,
    midpoint: float,
    tie_probability: float,
    q_candidate: float,
    q_comparator: float,
    q_joint: float,
) -> tuple[float, float, float]:
    coefficient = 1.0 - q_joint - 0.5 * (q_candidate + q_comparator)
    offset = (q_comparator - q_candidate) * (1.0 - midpoint)
    if coefficient <= 0.0 or tie_probability >= 1.0:
        raise FH1FiniteClusterPowerLabError("post-penalty calibration is not identifiable")
    successful_pair_mean = (desired_improvement - offset) / coefficient
    non_tie_location = successful_pair_mean / (1.0 - tie_probability)
    return coefficient, offset, non_tie_location


def build_fh1_finite_cluster_power_scenario_v01(
    *,
    scenario_id: str,
    scenario_source_sha256: str,
    simulation_code_sha256: str,
    design_plan_sha256: str,
    compute_environment_record_raw: bytes,
    city_parent_cluster_counts: tuple[tuple[str, int], ...],
    city_failure_probability_multipliers: tuple[tuple[str, float], ...],
    city_unknown_probability_multipliers: tuple[tuple[str, float], ...],
    inference_cluster_level: InferenceClusterLevel,
    dependence_analysis_mode: DependenceAnalysisMode,
    successful_pair_brier_midpoint: float,
    city_beta_shape_a: float,
    city_beta_shape_b: float,
    city_shared_improvement_scale: float,
    parent_beta_shape_a: float,
    parent_beta_shape_b: float,
    parent_cluster_improvement_scale: float,
    structural_tie_probability: float,
    candidate_only_failure_probability: float,
    comparator_only_failure_probability: float,
    joint_failure_probability: float,
    unknown_endpoint_base_probability: float,
    unknown_endpoint_mnar_slope: float,
    unknown_endpoint_handling_rule: str,
    minimum_brier_reduction: float,
    target_brier_reduction: float,
    alpha: float,
    minimum_inference_clusters: int,
    maximum_candidate_failure_rate: float,
    monte_carlo_replicates: int,
    monte_carlo_seed: int,
    monte_carlo_confidence_level: float,
    maximum_monte_carlo_error: float,
    minimum_evaluable_replicate_fraction: float,
    wcr_exact_rademacher_max_clusters: int,
    wcr_monte_carlo_draws: int,
) -> FH1FiniteClusterPowerScenarioV01:
    """Build a canonical, zero-outcome F-H1 finite-cluster simulation scenario."""

    scenario_id = _identifier(scenario_id, name="scenario_id")
    for digest, name in (
        (scenario_source_sha256, "scenario_source_sha256"),
        (simulation_code_sha256, "simulation_code_sha256"),
        (design_plan_sha256, "design_plan_sha256"),
    ):
        _digest(digest, name=name)
    environment_raw = _canonical_json_object_record(
        compute_environment_record_raw,
        name="compute_environment_record_raw",
    )
    counts_rows = _roster(
        city_parent_cluster_counts,
        name="city_parent_cluster_counts",
        integer_values=True,
    )
    failure_rows = _roster(
        city_failure_probability_multipliers,
        name="city_failure_probability_multipliers",
        integer_values=False,
    )
    unknown_rows = _roster(
        city_unknown_probability_multipliers,
        name="city_unknown_probability_multipliers",
        integer_values=False,
    )
    counts = {city: int(value) for city, value in counts_rows}
    failure_multipliers = {city: float(value) for city, value in failure_rows}
    unknown_multipliers = {city: float(value) for city, value in unknown_rows}
    if set(counts) != set(failure_multipliers) or set(counts) != set(unknown_multipliers):
        raise FH1FiniteClusterPowerLabError("city rosters must have exact common coverage")
    parent_count = sum(counts.values())
    if parent_count > _MAX_PARENT_CLUSTERS:
        raise FH1FiniteClusterPowerLabError("parent-cluster count exceeds cap")
    if inference_cluster_level not in ("PARENT_CLUSTER", "CITY"):
        raise FH1FiniteClusterPowerLabError("inference_cluster_level is invalid")
    if dependence_analysis_mode not in (
        "MATCHED_REFERENCE_STRUCTURE",
        "KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST",
    ):
        raise FH1FiniteClusterPowerLabError("dependence_analysis_mode is invalid")

    midpoint = _exact_float(
        successful_pair_brier_midpoint,
        name="successful_pair_brier_midpoint",
        minimum=0.0,
        maximum=1.0,
        minimum_open=True,
        maximum_open=True,
    )
    city_a = _exact_float(
        city_beta_shape_a,
        name="city_beta_shape_a",
        minimum=0.0,
        minimum_open=True,
    )
    city_b = _exact_float(
        city_beta_shape_b,
        name="city_beta_shape_b",
        minimum=0.0,
        minimum_open=True,
    )
    city_scale = _exact_float(
        city_shared_improvement_scale,
        name="city_shared_improvement_scale",
        minimum=0.0,
        maximum=2.0,
    )
    parent_a = _exact_float(
        parent_beta_shape_a,
        name="parent_beta_shape_a",
        minimum=0.0,
        minimum_open=True,
    )
    parent_b = _exact_float(
        parent_beta_shape_b,
        name="parent_beta_shape_b",
        minimum=0.0,
        minimum_open=True,
    )
    parent_scale = _exact_float(
        parent_cluster_improvement_scale,
        name="parent_cluster_improvement_scale",
        minimum=0.0,
        maximum=2.0,
    )
    tie_probability = _exact_float(
        structural_tie_probability,
        name="structural_tie_probability",
        minimum=0.0,
        maximum=1.0,
        maximum_open=True,
    )
    q_c_base = _exact_float(
        candidate_only_failure_probability,
        name="candidate_only_failure_probability",
        minimum=0.0,
        maximum=1.0,
    )
    q_r_base = _exact_float(
        comparator_only_failure_probability,
        name="comparator_only_failure_probability",
        minimum=0.0,
        maximum=1.0,
    )
    q_j_base = _exact_float(
        joint_failure_probability,
        name="joint_failure_probability",
        minimum=0.0,
        maximum=1.0,
    )
    unknown_base = _exact_float(
        unknown_endpoint_base_probability,
        name="unknown_endpoint_base_probability",
        minimum=0.0,
        maximum=1.0,
    )
    unknown_slope = _exact_float(
        unknown_endpoint_mnar_slope,
        name="unknown_endpoint_mnar_slope",
        minimum=0.0,
        maximum=100.0,
    )
    if unknown_endpoint_handling_rule != UNKNOWN_HANDLING_RULE:
        raise FH1FiniteClusterPowerLabError("unknown endpoint handling rule is unsupported")
    minimum_reduction = _exact_float(
        minimum_brier_reduction,
        name="minimum_brier_reduction",
        minimum=0.0,
        maximum=1.0,
        maximum_open=True,
    )
    target_reduction = _exact_float(
        target_brier_reduction,
        name="target_brier_reduction",
        minimum=minimum_reduction,
        maximum=1.0,
        minimum_open=True,
        maximum_open=True,
    )
    alpha = _exact_float(
        alpha,
        name="alpha",
        minimum=0.0,
        maximum=0.5,
        minimum_open=True,
        maximum_open=True,
    )
    minimum_clusters = _exact_int(
        minimum_inference_clusters,
        name="minimum_inference_clusters",
        minimum=2,
        maximum=_MAX_PARENT_CLUSTERS,
    )
    failure_limit = _exact_float(
        maximum_candidate_failure_rate,
        name="maximum_candidate_failure_rate",
        minimum=0.0,
        maximum=1.0,
        maximum_open=True,
    )
    replicates = _exact_int(
        monte_carlo_replicates,
        name="monte_carlo_replicates",
        minimum=1,
        maximum=_MAX_MC_REPLICATES,
    )
    seed = _exact_int(
        monte_carlo_seed,
        name="monte_carlo_seed",
        minimum=0,
        maximum=2**63 - 1,
    )
    confidence = _exact_float(
        monte_carlo_confidence_level,
        name="monte_carlo_confidence_level",
        minimum=_REQUIRED_MONTE_CARLO_CONFIDENCE_LEVEL,
        maximum=_REQUIRED_MONTE_CARLO_CONFIDENCE_LEVEL,
    )
    maximum_error = _exact_float(
        maximum_monte_carlo_error,
        name="maximum_monte_carlo_error",
        minimum=0.0,
        maximum=1.0,
        minimum_open=True,
    )
    minimum_evaluable = _exact_float(
        minimum_evaluable_replicate_fraction,
        name="minimum_evaluable_replicate_fraction",
        minimum=0.0,
        maximum=1.0,
        minimum_open=True,
    )
    exact_max = _exact_int(
        wcr_exact_rademacher_max_clusters,
        name="wcr_exact_rademacher_max_clusters",
        minimum=1,
        maximum=20,
    )
    wcr_draws = _exact_int(
        wcr_monte_carlo_draws,
        name="wcr_monte_carlo_draws",
        minimum=999,
        maximum=1_000_000,
    )
    alpha_position = alpha * (wcr_draws + 1)
    if not math.isclose(alpha_position, round(alpha_position), rel_tol=0.0, abs_tol=1e-12):
        raise FH1FiniteClusterPowerLabError(
            "alpha times WCR Monte Carlo draws plus one must be an integer"
        )
    if replicates * parent_count > _MAX_SIMULATED_PARENT_CLUSTER_ROWS:
        raise FH1FiniteClusterPowerLabError("simulated parent-cluster row count exceeds cap")

    if inference_cluster_level == "PARENT_CLUSTER":
        inference_count = parent_count
        expected_mode = (
            "MATCHED_REFERENCE_STRUCTURE"
            if city_scale == 0.0
            else "KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST"
        )
    else:
        inference_count = len(counts)
        expected_mode = "MATCHED_REFERENCE_STRUCTURE"
    if dependence_analysis_mode != expected_mode:
        raise FH1FiniteClusterPowerLabError(
            "dependence analysis mode does not match generated and inferred structure"
        )
    if inference_count < 2:
        raise FH1FiniteClusterPowerLabError("at least two inference clusters are required")

    q_candidate_city = {city: q_c_base * failure_multipliers[city] for city in counts}
    q_comparator_city = {city: q_r_base * failure_multipliers[city] for city in counts}
    q_joint_city = {city: q_j_base * failure_multipliers[city] for city in counts}
    for city in counts:
        if q_candidate_city[city] + q_comparator_city[city] + q_joint_city[city] > 1.0:
            raise FH1FiniteClusterPowerLabError(
                "city-scaled mutually exclusive failure probabilities are invalid"
            )
    q_candidate = _weighted_city_average(
        q_candidate_city,
        counts,
        inference_cluster_level=inference_cluster_level,
    )
    q_comparator = _weighted_city_average(
        q_comparator_city,
        counts,
        inference_cluster_level=inference_cluster_level,
    )
    q_joint = _weighted_city_average(
        q_joint_city,
        counts,
        inference_cluster_level=inference_cluster_level,
    )
    coefficient, offset, boundary_location = _calibration_for_arm(
        minimum_reduction,
        midpoint=midpoint,
        tie_probability=tie_probability,
        q_candidate=q_candidate,
        q_comparator=q_comparator,
        q_joint=q_joint,
    )
    target_coefficient, target_offset, target_location = _calibration_for_arm(
        target_reduction,
        midpoint=midpoint,
        tie_probability=tie_probability,
        q_candidate=q_candidate,
        q_comparator=q_comparator,
        q_joint=q_joint,
    )
    if coefficient != target_coefficient or offset != target_offset:
        raise FH1FiniteClusterPowerLabError("arm calibration constants unexpectedly differ")

    city_mean = city_a / (city_a + city_b)
    parent_mean = parent_a / (parent_a + parent_b)
    random_lower = -city_scale * city_mean - parent_scale * parent_mean
    random_upper = city_scale * (1.0 - city_mean) + parent_scale * (1.0 - parent_mean)
    score_margin = 2.0 * min(midpoint, 1.0 - midpoint)
    support_rows: dict[str, dict[str, str]] = {}
    final_support_rows: dict[str, dict[str, dict[str, str]]] = {}
    non_tie_support_bounds: dict[str, tuple[float, float]] = {}
    for arm_name, location in (
        ("boundary_null", boundary_location),
        ("target_alternative", target_location),
    ):
        non_tie_lower = location + random_lower
        non_tie_upper = location + random_upper
        non_tie_support_bounds[arm_name] = (non_tie_lower, non_tie_upper)
        lower = min(0.0, non_tie_lower)
        upper = max(0.0, non_tie_upper)
        if lower < -score_margin or upper > score_margin:
            raise FH1FiniteClusterPowerLabError(
                f"{arm_name} successful paired Brier support leaves [0, 1]"
            )
        support_rows[arm_name] = {
            "improvement_lower_binary64_hex": _hex(lower),
            "improvement_upper_binary64_hex": _hex(upper),
            "non_tie_location_binary64_hex": _hex(location),
        }
        final_support_rows[arm_name] = {
            "candidate_only_failure": {
                "improvement_lower_binary64_hex": _hex(midpoint + lower / 2.0 - 1.0),
                "improvement_upper_binary64_hex": _hex(midpoint + upper / 2.0 - 1.0),
            },
            "comparator_only_failure": {
                "improvement_lower_binary64_hex": _hex(1.0 - midpoint + lower / 2.0),
                "improvement_upper_binary64_hex": _hex(1.0 - midpoint + upper / 2.0),
            },
            "joint_failure": {
                "improvement_lower_binary64_hex": _hex(0.0),
                "improvement_upper_binary64_hex": _hex(0.0),
            },
            "no_failure": {
                "improvement_lower_binary64_hex": _hex(lower),
                "improvement_upper_binary64_hex": _hex(upper),
            },
        }

    complete_case_support_by_arm: dict[str, dict[str, bool]] = {}
    for arm_name, (non_tie_lower, non_tie_upper) in non_tie_support_bounds.items():
        maximum_abs_improvement = max(abs(non_tie_lower), abs(non_tie_upper))
        if tie_probability > 0.0 or non_tie_lower <= 0.0 <= non_tie_upper:
            minimum_abs_improvement = 0.0
        else:
            minimum_abs_improvement = min(abs(non_tie_lower), abs(non_tie_upper))
        zero_support = False
        positive_support_certified = True
        for city in counts:
            base_unknown_probability = unknown_base * unknown_multipliers[city]
            minimum_unknown_probability = (
                base_unknown_probability + unknown_slope * minimum_abs_improvement
            )
            maximum_unknown_probability = (
                base_unknown_probability + unknown_slope * maximum_abs_improvement
            )
            if maximum_unknown_probability > 1.0:
                raise FH1FiniteClusterPowerLabError("UNKNOWN probability support exceeds one")
            zero_support = zero_support or minimum_unknown_probability >= 1.0
            positive_support_certified = (
                positive_support_certified and maximum_unknown_probability < 1.0
            )
        complete_case_support_by_arm[arm_name] = {
            "positive_support_certified": positive_support_certified,
            "zero_support": zero_support,
        }
    complete_case_zero_support_any_arm = any(
        row["zero_support"] for row in complete_case_support_by_arm.values()
    )
    complete_case_positive_support_certified_all_arms = all(
        row["positive_support_certified"] for row in complete_case_support_by_arm.values()
    )
    per_arm_wcr_elements = (
        inference_count * (1 << inference_count)
        if inference_count <= exact_max
        else inference_count * wcr_draws
    )
    if inference_count > exact_max and per_arm_wcr_elements > _MAX_BOOTSTRAP_TRANSFORMED_ELEMENTS:
        raise FH1FiniteClusterPowerLabError(
            "per-replicate WCR workload exceeds the inference-kernel cap"
        )
    total_wcr_elements = 2 * replicates * per_arm_wcr_elements
    if total_wcr_elements > _MAX_LAB_WCR_TRANSFORMED_ELEMENTS:
        raise FH1FiniteClusterPowerLabError("laboratory WCR workload exceeds cap")
    payload = {
        "artifact_purpose": ARTIFACT_PURPOSE,
        "authority": dict(_AUTHORITY),
        "calibration": {
            "boundary_non_tie_location_binary64_hex": _hex(boundary_location),
            "calibration_coefficient_binary64_hex": _hex(coefficient),
            "calibration_offset_binary64_hex": _hex(offset),
            "complete_case_estimand_calibrated": (
                unknown_slope == 0.0 and not complete_case_zero_support_any_arm
            ),
            "post_penalty_estimand_calibrated": True,
            "post_penalty_estimand_role": "PRE_UNKNOWN_UNCONDITIONAL_FINITE_ROSTER_MEAN",
            "target_non_tie_location_binary64_hex": _hex(target_location),
        },
        "decision": {
            "alpha_binary64_hex": _hex(alpha),
            "alternative_power_curve_implemented": False,
            "composite_null_effect_grid_implemented": False,
            "least_favourable_boundary_proved": False,
            "maximum_candidate_failure_rate_binary64_hex": _hex(failure_limit),
            "minimum_brier_reduction_binary64_hex": _hex(minimum_reduction),
            "minimum_inference_clusters": minimum_clusters,
            "target_brier_reduction_binary64_hex": _hex(target_reduction),
        },
        "dependence": {
            "analysis_mode": dependence_analysis_mode,
            "reference_dependence_structure_concordant": (
                dependence_analysis_mode == "MATCHED_REFERENCE_STRUCTURE"
            ),
        },
        "distribution": {
            "city_beta_shape_a_binary64_hex": _hex(city_a),
            "city_beta_shape_b_binary64_hex": _hex(city_b),
            "city_shared_improvement_scale_binary64_hex": _hex(city_scale),
            "generator_model": GENERATOR_MODEL,
            "parent_beta_shape_a_binary64_hex": _hex(parent_a),
            "parent_beta_shape_b_binary64_hex": _hex(parent_b),
            "parent_cluster_improvement_scale_binary64_hex": _hex(parent_scale),
            "failure_penalty_final_improvement_support_without_clipping": final_support_rows,
            "structural_tie_probability_binary64_hex": _hex(tie_probability),
            "successful_pair_brier_midpoint_binary64_hex": _hex(midpoint),
            "successful_pair_improvement_support_without_clipping": support_rows,
        },
        "failure_and_unknown": {
            "candidate_only_failure_probability_binary64_hex": _hex(q_c_base),
            "complete_case_positive_support_certified_all_arms": (
                complete_case_positive_support_certified_all_arms
            ),
            "complete_case_support_by_arm": complete_case_support_by_arm,
            "complete_case_zero_support_any_arm": complete_case_zero_support_any_arm,
            "city_failure_probability_multipliers": [
                {"city_id": city, "multiplier_binary64_hex": _hex(float(value))}
                for city, value in failure_rows
            ],
            "city_unknown_probability_multipliers": [
                {"city_id": city, "multiplier_binary64_hex": _hex(float(value))}
                for city, value in unknown_rows
            ],
            "comparator_only_failure_probability_binary64_hex": _hex(q_r_base),
            "failure_gate_semantics": FAILURE_GATE_SEMANTICS,
            "joint_failure_probability_binary64_hex": _hex(q_j_base),
            "paired_attempt_failure_process_reproduced": False,
            "partial_parent_cluster_failure_represented": False,
            "production_failure_gate_weighting_reproduced": False,
            "production_score_bridge_hierarchy_reproduced": False,
            "scenario_role": FAILURE_SCENARIO_ROLE,
            "unknown_endpoint_base_probability_binary64_hex": _hex(unknown_base),
            "unknown_endpoint_handling_rule": UNKNOWN_HANDLING_RULE,
            "unknown_endpoint_mnar_absolute_improvement_slope_binary64_hex": _hex(unknown_slope),
        },
        "identity": {
            "caller_compute_environment_record_sha256": _sha256(environment_raw),
            "design_plan_sha256": design_plan_sha256,
            "runtime_environment": _runtime_environment(),
            "scenario_source_sha256": scenario_source_sha256,
            "simulation_code_sha256": simulation_code_sha256,
        },
        "monte_carlo": {
            "confidence_level_binary64_hex": _hex(confidence),
            "maximum_error_binary64_hex": _hex(maximum_error),
            "maximum_inference_wcr_transformed_elements_per_replicate": (
                _MAX_BOOTSTRAP_TRANSFORMED_ELEMENTS
            ),
            "maximum_lab_wcr_transformed_elements": _MAX_LAB_WCR_TRANSFORMED_ELEMENTS,
            "minimum_evaluable_replicate_fraction_binary64_hex": _hex(minimum_evaluable),
            "replicate_count": replicates,
            "seed": seed,
            "wcr_exact_rademacher_max_clusters": exact_max,
            "wcr_monte_carlo_draw_count": wcr_draws,
            "wcr_total_transformed_element_request": total_wcr_elements,
        },
        "reason_codes": list(_REASON_CODES),
        "rng": {
            "algorithm": RNG_ALGORITHM,
            "cross_machine_replicate_pooling_allowed": False,
            "duplicate_seed_replicate_pooling_allowed": False,
            "stream_policy": RNG_STREAM_POLICY,
            "stream_spawn_count": 4,
        },
        "scenario_id": scenario_id,
        "schema_version": SCENARIO_SCHEMA_VERSION,
        "study_design": {
            "city_count": len(counts),
            "city_parent_cluster_counts": [
                {"city_id": city, "parent_cluster_count": int(value)} for city, value in counts_rows
            ],
            "calibrated_target": "PRE_UNKNOWN_UNCONDITIONAL_FINITE_ROSTER_EXPECTATION",
            "failure_gate_weighting": (
                "EQUAL_PARENT_EVENT_CLUSTER_WEIGHT"
                if inference_cluster_level == "PARENT_CLUSTER"
                else "EQUAL_CITY_WEIGHT_OF_WITHIN_CITY_PARENT_EVENT_CLUSTER_RATES"
            ),
            "inference_cluster_count_per_replicate": inference_count,
            "inference_cluster_level": inference_cluster_level,
            "inference_target_population": "UNRESOLVED_BEYOND_FINITE_SIMULATED_ROSTER",
            "observational_parent_event_cluster_count_per_replicate": parent_count,
            "observational_unit": "PARENT_EVENT_CLUSTER",
            "observed_estimator": (
                "EQUAL_WEIGHT_MEAN_ACROSS_PARENT_EVENT_CLUSTERS"
                if inference_cluster_level == "PARENT_CLUSTER"
                else "EQUAL_WEIGHT_MEAN_OF_WITHIN_CITY_PARENT_CLUSTER_MEANS"
            ),
        },
    }
    raw = _canonical_bytes(payload)
    if len(raw) > _MAX_RECORD_BYTES:
        raise FH1FiniteClusterPowerLabError("F-H1 power scenario exceeds byte cap")
    scenario = object.__new__(FH1FiniteClusterPowerScenarioV01)
    object.__setattr__(scenario, "_canonical_bytes", raw)
    object.__setattr__(scenario, "_digest", _sha256(raw))
    object.__setattr__(scenario, "_environment_raw", environment_raw)
    object.__setattr__(
        scenario,
        "_parameters",
        MappingProxyType(
            {
                "alpha": alpha,
                "candidate_only_failure_probability": q_c_base,
                "city_beta_shape_a": city_a,
                "city_beta_shape_b": city_b,
                "city_failure_probability_multipliers": failure_rows,
                "city_parent_cluster_counts": counts_rows,
                "city_shared_improvement_scale": city_scale,
                "city_unknown_probability_multipliers": unknown_rows,
                "compute_environment_record_raw": environment_raw,
                "comparator_only_failure_probability": q_r_base,
                "dependence_analysis_mode": dependence_analysis_mode,
                "design_plan_sha256": design_plan_sha256,
                "inference_cluster_level": inference_cluster_level,
                "joint_failure_probability": q_j_base,
                "maximum_candidate_failure_rate": failure_limit,
                "maximum_monte_carlo_error": maximum_error,
                "minimum_brier_reduction": minimum_reduction,
                "minimum_evaluable_replicate_fraction": minimum_evaluable,
                "minimum_inference_clusters": minimum_clusters,
                "monte_carlo_confidence_level": confidence,
                "monte_carlo_replicates": replicates,
                "monte_carlo_seed": seed,
                "parent_beta_shape_a": parent_a,
                "parent_beta_shape_b": parent_b,
                "parent_cluster_improvement_scale": parent_scale,
                "scenario_id": scenario_id,
                "scenario_source_sha256": scenario_source_sha256,
                "simulation_code_sha256": simulation_code_sha256,
                "structural_tie_probability": tie_probability,
                "successful_pair_brier_midpoint": midpoint,
                "target_brier_reduction": target_reduction,
                "unknown_endpoint_base_probability": unknown_base,
                "unknown_endpoint_handling_rule": UNKNOWN_HANDLING_RULE,
                "unknown_endpoint_mnar_slope": unknown_slope,
                "wcr_exact_rademacher_max_clusters": exact_max,
                "wcr_monte_carlo_draws": wcr_draws,
            }
        ),
    )
    object.__setattr__(scenario, "_provenance", _SCENARIO_PROVENANCE)
    _validated_scenario_payload(scenario)
    return scenario


def _scenario_factory_parameters_from_payload(
    payload: dict[str, Any],
    *,
    compute_environment_record_raw: bytes,
) -> dict[str, Any]:
    environment_raw = _canonical_json_object_record(
        compute_environment_record_raw,
        name="compute_environment_record_raw",
    )
    try:
        identity = payload["identity"]
        study_design = payload["study_design"]
        distribution = payload["distribution"]
        failure = payload["failure_and_unknown"]
        decision = payload["decision"]
        monte_carlo = payload["monte_carlo"]
        dependence = payload["dependence"]
        if _sha256(environment_raw) != identity["caller_compute_environment_record_sha256"]:
            raise FH1FiniteClusterPowerLabError(
                "compute environment record digest differs from the scenario"
            )
        counts = tuple(
            (row["city_id"], row["parent_cluster_count"])
            for row in study_design["city_parent_cluster_counts"]
        )
        failure_multipliers = tuple(
            (
                row["city_id"],
                _finite_hex(
                    row["multiplier_binary64_hex"],
                    name="city failure probability multiplier",
                ),
            )
            for row in failure["city_failure_probability_multipliers"]
        )
        unknown_multipliers = tuple(
            (
                row["city_id"],
                _finite_hex(
                    row["multiplier_binary64_hex"],
                    name="city UNKNOWN probability multiplier",
                ),
            )
            for row in failure["city_unknown_probability_multipliers"]
        )
        return {
            "alpha": _finite_hex(decision["alpha_binary64_hex"], name="alpha"),
            "candidate_only_failure_probability": _finite_hex(
                failure["candidate_only_failure_probability_binary64_hex"],
                name="candidate-only failure probability",
            ),
            "city_beta_shape_a": _finite_hex(
                distribution["city_beta_shape_a_binary64_hex"],
                name="city beta shape a",
            ),
            "city_beta_shape_b": _finite_hex(
                distribution["city_beta_shape_b_binary64_hex"],
                name="city beta shape b",
            ),
            "city_failure_probability_multipliers": failure_multipliers,
            "city_parent_cluster_counts": counts,
            "city_shared_improvement_scale": _finite_hex(
                distribution["city_shared_improvement_scale_binary64_hex"],
                name="city shared improvement scale",
            ),
            "city_unknown_probability_multipliers": unknown_multipliers,
            "compute_environment_record_raw": environment_raw,
            "comparator_only_failure_probability": _finite_hex(
                failure["comparator_only_failure_probability_binary64_hex"],
                name="comparator-only failure probability",
            ),
            "dependence_analysis_mode": dependence["analysis_mode"],
            "design_plan_sha256": identity["design_plan_sha256"],
            "inference_cluster_level": study_design["inference_cluster_level"],
            "joint_failure_probability": _finite_hex(
                failure["joint_failure_probability_binary64_hex"],
                name="joint failure probability",
            ),
            "maximum_candidate_failure_rate": _finite_hex(
                decision["maximum_candidate_failure_rate_binary64_hex"],
                name="maximum candidate failure rate",
            ),
            "maximum_monte_carlo_error": _finite_hex(
                monte_carlo["maximum_error_binary64_hex"],
                name="maximum Monte Carlo error",
            ),
            "minimum_brier_reduction": _finite_hex(
                decision["minimum_brier_reduction_binary64_hex"],
                name="minimum Brier reduction",
            ),
            "minimum_evaluable_replicate_fraction": _finite_hex(
                monte_carlo["minimum_evaluable_replicate_fraction_binary64_hex"],
                name="minimum evaluable replicate fraction",
            ),
            "minimum_inference_clusters": decision["minimum_inference_clusters"],
            "monte_carlo_confidence_level": _finite_hex(
                monte_carlo["confidence_level_binary64_hex"],
                name="Monte Carlo confidence level",
            ),
            "monte_carlo_replicates": monte_carlo["replicate_count"],
            "monte_carlo_seed": monte_carlo["seed"],
            "parent_beta_shape_a": _finite_hex(
                distribution["parent_beta_shape_a_binary64_hex"],
                name="parent beta shape a",
            ),
            "parent_beta_shape_b": _finite_hex(
                distribution["parent_beta_shape_b_binary64_hex"],
                name="parent beta shape b",
            ),
            "parent_cluster_improvement_scale": _finite_hex(
                distribution["parent_cluster_improvement_scale_binary64_hex"],
                name="parent-cluster improvement scale",
            ),
            "scenario_id": payload["scenario_id"],
            "scenario_source_sha256": identity["scenario_source_sha256"],
            "simulation_code_sha256": identity["simulation_code_sha256"],
            "structural_tie_probability": _finite_hex(
                distribution["structural_tie_probability_binary64_hex"],
                name="structural tie probability",
            ),
            "successful_pair_brier_midpoint": _finite_hex(
                distribution["successful_pair_brier_midpoint_binary64_hex"],
                name="successful-pair Brier midpoint",
            ),
            "target_brier_reduction": _finite_hex(
                decision["target_brier_reduction_binary64_hex"],
                name="target Brier reduction",
            ),
            "unknown_endpoint_base_probability": _finite_hex(
                failure["unknown_endpoint_base_probability_binary64_hex"],
                name="UNKNOWN endpoint base probability",
            ),
            "unknown_endpoint_handling_rule": failure["unknown_endpoint_handling_rule"],
            "unknown_endpoint_mnar_slope": _finite_hex(
                failure["unknown_endpoint_mnar_absolute_improvement_slope_binary64_hex"],
                name="UNKNOWN endpoint MNAR slope",
            ),
            "wcr_exact_rademacher_max_clusters": monte_carlo["wcr_exact_rademacher_max_clusters"],
            "wcr_monte_carlo_draws": monte_carlo["wcr_monte_carlo_draw_count"],
        }
    except (KeyError, TypeError, IndexError) as exc:
        raise FH1FiniteClusterPowerLabError(
            "F-H1 power scenario cannot be reconstructed from its canonical schema"
        ) from exc


def load_fh1_finite_cluster_power_scenario_v01(
    canonical_json_raw: bytes,
    *,
    compute_environment_record_raw: bytes,
    expected_scenario_sha256: str,
) -> FH1FiniteClusterPowerScenarioV01:
    """Load a manifest-bound scenario and rebuild it in the recorded runtime."""

    if type(canonical_json_raw) is not bytes:
        raise TypeError("canonical_json_raw must be exact bytes")
    if not canonical_json_raw or len(canonical_json_raw) > _MAX_RECORD_BYTES:
        raise FH1FiniteClusterPowerLabError("canonical scenario bytes are empty or oversized")
    _digest(expected_scenario_sha256, name="expected_scenario_sha256")
    if _sha256(canonical_json_raw) != expected_scenario_sha256:
        raise FH1FiniteClusterPowerLabError(
            "canonical scenario bytes differ from the expected manifest digest"
        )
    if type(compute_environment_record_raw) is not bytes:
        raise TypeError("compute_environment_record_raw must be exact bytes")
    provisional = object.__new__(FH1FiniteClusterPowerScenarioV01)
    object.__setattr__(provisional, "_canonical_bytes", bytes(canonical_json_raw))
    object.__setattr__(provisional, "_digest", _sha256(canonical_json_raw))
    object.__setattr__(provisional, "_environment_raw", bytes(compute_environment_record_raw))
    object.__setattr__(provisional, "_parameters", MappingProxyType({}))
    object.__setattr__(provisional, "_provenance", _SCENARIO_PROVENANCE)
    payload = _validated_scenario_payload(
        provisional,
        require_factory_bindings=False,
    )
    parameters = _scenario_factory_parameters_from_payload(
        payload,
        compute_environment_record_raw=compute_environment_record_raw,
    )
    rebuilt = build_fh1_finite_cluster_power_scenario_v01(**parameters)
    if rebuilt.canonical_json_bytes() != canonical_json_raw:
        raise FH1FiniteClusterPowerLabError(
            "loaded F-H1 power scenario differs from deterministic reconstruction"
        )
    return rebuilt


def _decode_scenario(payload: dict[str, Any]) -> dict[str, Any]:
    counts = {
        row["city_id"]: row["parent_cluster_count"]
        for row in payload["study_design"]["city_parent_cluster_counts"]
    }
    failure_multipliers = {
        row["city_id"]: _finite_hex(
            row["multiplier_binary64_hex"],
            name="failure multiplier",
        )
        for row in payload["failure_and_unknown"]["city_failure_probability_multipliers"]
    }
    unknown_multipliers = {
        row["city_id"]: _finite_hex(
            row["multiplier_binary64_hex"],
            name="UNKNOWN multiplier",
        )
        for row in payload["failure_and_unknown"]["city_unknown_probability_multipliers"]
    }
    return {
        "alpha": _finite_hex(payload["decision"]["alpha_binary64_hex"], name="alpha"),
        "boundary": _finite_hex(
            payload["decision"]["minimum_brier_reduction_binary64_hex"],
            name="minimum Brier reduction",
        ),
        "boundary_location": _finite_hex(
            payload["calibration"]["boundary_non_tie_location_binary64_hex"],
            name="boundary location",
        ),
        "city_a": _finite_hex(
            payload["distribution"]["city_beta_shape_a_binary64_hex"],
            name="city beta a",
        ),
        "city_b": _finite_hex(
            payload["distribution"]["city_beta_shape_b_binary64_hex"],
            name="city beta b",
        ),
        "city_scale": _finite_hex(
            payload["distribution"]["city_shared_improvement_scale_binary64_hex"],
            name="city scale",
        ),
        "confidence": _finite_hex(
            payload["monte_carlo"]["confidence_level_binary64_hex"],
            name="Monte Carlo confidence",
        ),
        "complete_case_positive_support_certified_all_arms": payload["failure_and_unknown"][
            "complete_case_positive_support_certified_all_arms"
        ],
        "complete_case_support_by_arm": payload["failure_and_unknown"][
            "complete_case_support_by_arm"
        ],
        "complete_case_zero_support_any_arm": payload["failure_and_unknown"][
            "complete_case_zero_support_any_arm"
        ],
        "counts": counts,
        "exact_max": payload["monte_carlo"]["wcr_exact_rademacher_max_clusters"],
        "failure_limit": _finite_hex(
            payload["decision"]["maximum_candidate_failure_rate_binary64_hex"],
            name="failure limit",
        ),
        "failure_multipliers": failure_multipliers,
        "inference_level": payload["study_design"]["inference_cluster_level"],
        "minimum_clusters": payload["decision"]["minimum_inference_clusters"],
        "midpoint": _finite_hex(
            payload["distribution"]["successful_pair_brier_midpoint_binary64_hex"],
            name="Brier midpoint",
        ),
        "parent_a": _finite_hex(
            payload["distribution"]["parent_beta_shape_a_binary64_hex"],
            name="parent beta a",
        ),
        "parent_b": _finite_hex(
            payload["distribution"]["parent_beta_shape_b_binary64_hex"],
            name="parent beta b",
        ),
        "parent_scale": _finite_hex(
            payload["distribution"]["parent_cluster_improvement_scale_binary64_hex"],
            name="parent scale",
        ),
        "q_c": _finite_hex(
            payload["failure_and_unknown"]["candidate_only_failure_probability_binary64_hex"],
            name="candidate-only failure probability",
        ),
        "q_j": _finite_hex(
            payload["failure_and_unknown"]["joint_failure_probability_binary64_hex"],
            name="joint failure probability",
        ),
        "q_r": _finite_hex(
            payload["failure_and_unknown"]["comparator_only_failure_probability_binary64_hex"],
            name="comparator-only failure probability",
        ),
        "replicates": payload["monte_carlo"]["replicate_count"],
        "seed": payload["monte_carlo"]["seed"],
        "target": _finite_hex(
            payload["decision"]["target_brier_reduction_binary64_hex"],
            name="target Brier reduction",
        ),
        "target_location": _finite_hex(
            payload["calibration"]["target_non_tie_location_binary64_hex"],
            name="target location",
        ),
        "tie_probability": _finite_hex(
            payload["distribution"]["structural_tie_probability_binary64_hex"],
            name="tie probability",
        ),
        "unknown_base": _finite_hex(
            payload["failure_and_unknown"]["unknown_endpoint_base_probability_binary64_hex"],
            name="UNKNOWN base probability",
        ),
        "unknown_multipliers": unknown_multipliers,
        "unknown_slope": _finite_hex(
            payload["failure_and_unknown"][
                "unknown_endpoint_mnar_absolute_improvement_slope_binary64_hex"
            ],
            name="UNKNOWN MNAR slope",
        ),
        "wcr_draws": payload["monte_carlo"]["wcr_monte_carlo_draw_count"],
    }


def _conditional_role(
    *,
    arm: str,
    matched: bool,
    selection_stress: bool,
    complete_case_zero_support: bool,
) -> str:
    if complete_case_zero_support:
        return "NOT_APPLICABLE_ZERO_COMPLETE_CASE_SUPPORT"
    if not matched and selection_stress:
        return "DEPENDENCE_MISMATCH_AND_OUTCOME_DEPENDENT_UNKNOWN_SELECTION_STRESS_WORKFLOW_PASS"
    if not matched:
        return "DEPENDENCE_MISMATCH_STRESS_WORKFLOW_PASS_DIAGNOSTIC_ONLY"
    if selection_stress:
        return "OUTCOME_DEPENDENT_UNKNOWN_SELECTION_STRESS_WORKFLOW_PASS_DIAGNOSTIC_ONLY"
    if arm == "boundary_null":
        return "EVALUABLE_CONDITIONAL_BOUNDARY_RELIABILITY_GATED_WORKFLOW_PASS_DIAGNOSTIC_ONLY"
    return "EVALUABLE_CONDITIONAL_TARGET_RELIABILITY_GATED_WORKFLOW_PASS_DIAGNOSTIC_ONLY"


def _ungated_nominal_role(
    *,
    arm: str,
    matched: bool,
    selection_stress: bool,
    complete_case_zero_support: bool,
) -> str:
    if complete_case_zero_support:
        return "NOT_APPLICABLE_ZERO_COMPLETE_CASE_SUPPORT"
    if not matched and selection_stress:
        return (
            "DEPENDENCE_MISMATCH_AND_OUTCOME_DEPENDENT_UNKNOWN_SELECTION_UNGATED_REJECTION_STRESS"
        )
    if not matched:
        return "DEPENDENCE_MISMATCH_UNGATED_REJECTION_STRESS_DIAGNOSTIC_ONLY"
    if selection_stress:
        return "OUTCOME_DEPENDENT_UNKNOWN_SELECTION_UNGATED_REJECTION_STRESS_DIAGNOSTIC_ONLY"
    if arm == "boundary_null":
        return "SYNTHETIC_DGP_EVALUABLE_CONDITIONAL_UNGATED_BOUNDARY_REJECTION_DIAGNOSTIC_ONLY"
    return "SYNTHETIC_DGP_EVALUABLE_CONDITIONAL_UNGATED_TARGET_REJECTION_DIAGNOSTIC_ONLY"


def _method_summary(
    state: dict[str, Any],
    *,
    requested: int,
    truth: float,
    confidence: float,
    arm: str,
    matched: bool,
    method: str,
    selection_stress: bool,
    complete_case_zero_support: bool,
    wcr_pointwise_confidence: float,
) -> dict[str, Any]:
    if any(value != wcr_pointwise_confidence for value in state["wcr_mc_confidence_level"]):
        raise FH1FiniteClusterPowerLabError(
            "sampled-WCR interval confidence differs from the Bonferroni target"
        )
    all_rate = _wilson_rate(state["passes"], requested, confidence)
    conditional_rate = _wilson_rate(state["passes"], state["evaluable"], confidence)
    reliability_eligible_rate = _wilson_rate(
        state["passes"], state["reliability_eligible_evaluable"], confidence
    )
    all_ungated_rate = _wilson_rate(state["nominal_passes"], requested, confidence)
    conditional_ungated_rate = _wilson_rate(state["nominal_passes"], state["evaluable"], confidence)
    evaluable_rate = _wilson_rate(state["evaluable"], requested, confidence)
    coverage = (
        _wilson_rate(state["covered"], state["coverage_count"], confidence)
        if method == "CR1_STUDENT_T"
        else None
    )
    estimate_summary = _estimate_summary(
        state["estimates"],
        None if selection_stress or complete_case_zero_support else truth,
        confidence,
    )
    estimate_difference = (
        None
        if not state["estimates"]
        else math.fsum(state["estimates"]) / len(state["estimates"]) - truth
    )
    if method != "CR1_STUDENT_T":
        coverage_role = "NOT_APPLICABLE_NO_CONFIDENCE_BOUND_INVERSION"
    elif complete_case_zero_support:
        coverage_role = "NOT_APPLICABLE_ZERO_COMPLETE_CASE_SUPPORT"
    elif not matched and selection_stress:
        coverage_role = (
            "DEPENDENCE_MISMATCH_AND_OUTCOME_DEPENDENT_SELECTION_STRESS_COVERAGE_"
            "AGAINST_PRE_UNKNOWN_TRUTH"
        )
    elif selection_stress:
        coverage_role = "SELECTION_STRESS_COVERAGE_AGAINST_PRE_UNKNOWN_TRUTH"
    elif not matched:
        coverage_role = "DEPENDENCE_MISMATCH_STRESS_COVERAGE"
    else:
        coverage_role = "EVALUABLE_CONDITIONAL_REFERENCE_COVERAGE_DIAGNOSTIC_ONLY"
    return {
        "all_requested_reliability_gated_workflow_pass_rate": all_rate,
        "all_requested_reliability_gated_workflow_pass_rate_role": (
            "ALL_REQUESTED_WORKFLOW_DIAGNOSTIC_PASS_PROBABILITY"
        ),
        "all_requested_ungated_nominal_rejection_rate": all_ungated_rate,
        "all_requested_ungated_nominal_rejection_rate_role": (
            "ALL_REQUESTED_UNGATED_STATISTICAL_REJECTION_PROBABILITY_"
            "WITH_NON_EVALUABLE_REPLICATES_AS_NON_REJECTIONS"
        ),
        "all_restricted_scores_zero_count": state["all_zero"],
        "confidence_bound_inversion_implemented": method == "CR1_STUDENT_T",
        "evaluable_conditional_reliability_gated_workflow_pass_rate": conditional_rate,
        "evaluable_conditional_reliability_gated_workflow_pass_rate_role": _conditional_role(
            arm=arm,
            matched=matched,
            selection_stress=selection_stress,
            complete_case_zero_support=complete_case_zero_support,
        ),
        "evaluable_conditional_ungated_nominal_rejection_rate": conditional_ungated_rate,
        "evaluable_conditional_ungated_nominal_rejection_rate_role": (
            _ungated_nominal_role(
                arm=arm,
                matched=matched,
                selection_stress=selection_stress,
                complete_case_zero_support=complete_case_zero_support,
            )
        ),
        "evaluable_replicate_count": state["evaluable"],
        "evaluable_replicate_rate": evaluable_rate,
        "estimate_mean_difference_from_pre_unknown_truth_binary64_hex": (
            None if estimate_difference is None else _hex(estimate_difference)
        ),
        "estimate_operating_characteristics": estimate_summary,
        "estimate_operating_characteristics_reference_truth_role": (
            "ZERO_COMPLETE_CASE_SUPPORT_NO_CALIBRATED_BIAS_OR_RMSE"
            if complete_case_zero_support
            else (
                "UNRESOLVED_COMPLETE_CASE_SELECTION_STRESS_NO_CALIBRATED_BIAS_OR_RMSE"
                if selection_stress
                else "CALIBRATED_PRE_UNKNOWN_TRUTH_ALSO_VALID_UNDER_OUTCOME_INDEPENDENT_BLOCKING"
            )
        ),
        "estimate_operating_characteristics_role": (
            "METHOD_EVALUABLE_SUBSET_OF_COMPLETE_CASE_REPLICATES"
        ),
        "insufficient_inference_cluster_count": state["insufficient"],
        "internal_wcr_monte_carlo_interval_confidence_level_binary64_hex": (
            None
            if not state["wcr_mc_confidence_level"]
            else _hex(state["wcr_mc_confidence_level"][0])
        ),
        "internal_wcr_monte_carlo_interval_confidence_matches_bonferroni_target": (
            None if not state["wcr_mc_confidence_level"] else True
        ),
        "internal_wcr_monte_carlo_interval_maximum_half_width_binary64_hex": (
            None
            if not state["wcr_mc_interval_half_width"]
            else _hex(max(state["wcr_mc_interval_half_width"]))
        ),
        "internal_wcr_monte_carlo_interval_method": (
            "NOT_APPLICABLE_NO_SAMPLED_WCR"
            if not state["wcr_mc_confidence_level"]
            else "EQUAL_TAIL_CLOPPER_PEARSON_EXCEEDANCE_PROBABILITY_INTERVAL"
        ),
        "internal_wcr_monte_carlo_standard_error_max_binary64_hex": (
            None if not state["wcr_mc_se"] else _hex(max(state["wcr_mc_se"]))
        ),
        "internal_wcr_sampled_evaluable_count": state["wcr_mc_evaluable"],
        "internal_wcr_sampled_final_decision_instability_count": (
            state["wcr_mc_final_decision_unstable"]
        ),
        "internal_wcr_sampled_ungated_p_decision_instability_count": (
            state["wcr_mc_ungated_decision_unstable"]
        ),
        "method": method,
        "nominal_statistical_pass_count_before_reliability_gate": state["nominal_passes"],
        "numerical_failure_count": state["numerical_failure"],
        "one_sided_confidence_bound_coverage": coverage,
        "one_sided_confidence_bound_coverage_role": coverage_role,
        "reliability_eligible_evaluable_workflow_pass_rate": reliability_eligible_rate,
        "reliability_eligible_evaluable_workflow_pass_rate_role": (
            "RELIABILITY_ELIGIBLE_EVALUABLE_BRIER_PLUS_RELIABILITY_WORKFLOW_PASS"
        ),
        "reliability_eligible_evaluable_replicate_count": state["reliability_eligible_evaluable"],
        "reliability_gate_suppressed_otherwise_pass_count": state["reliability_suppressed"],
        "reliability_gated_final_pass_count": state["passes"],
        "requested_replicate_count": requested,
        "unknown_blocked_replicate_count": state["unknown"],
        "wcr_reference_grid_floor_below_alpha_count": state["resolution_below"],
        "zero_empirical_standard_error_count": state["zero_se"],
    }


def _empty_method_state() -> dict[str, Any]:
    return {
        "all_zero": 0,
        "covered": 0,
        "coverage_count": 0,
        "estimates": [],
        "evaluable": 0,
        "insufficient": 0,
        "nominal_passes": 0,
        "numerical_failure": 0,
        "passes": 0,
        "reliability_eligible_evaluable": 0,
        "reliability_suppressed": 0,
        "resolution_below": 0,
        "unknown": 0,
        "wcr_mc_confidence_level": [],
        "wcr_mc_evaluable": 0,
        "wcr_mc_final_decision_unstable": 0,
        "wcr_mc_interval_half_width": [],
        "wcr_mc_se": [],
        "wcr_mc_ungated_decision_unstable": 0,
        "zero_se": 0,
    }


def _run_arm(
    config: dict[str, Any],
    *,
    arm: str,
    truth: float,
    location: float,
    dgp_seed: np.random.SeedSequence,
    wcr_seed: np.random.SeedSequence,
    matched: bool,
) -> dict[str, Any]:
    dgp = np.random.Generator(np.random.PCG64(dgp_seed))
    bootstrap_seed_generator = np.random.Generator(np.random.PCG64(wcr_seed))
    cities = tuple(config["counts"])
    city_indices: dict[str, np.ndarray] = {}
    city_roster: list[str] = []
    for city in cities:
        start = len(city_roster)
        city_roster.extend([city] * config["counts"][city])
        city_indices[city] = np.arange(start, len(city_roster), dtype=np.int64)
    n_parent = len(city_roster)
    failure_multiplier = np.asarray(
        [config["failure_multipliers"][city] for city in city_roster],
        dtype=np.float64,
    )
    unknown_multiplier = np.asarray(
        [config["unknown_multipliers"][city] for city in city_roster],
        dtype=np.float64,
    )
    states = {
        "CR1_STUDENT_T": _empty_method_state(),
        "COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP": _empty_method_state(),
    }
    common_evaluable = 0
    common_nominal_rejections = {name: 0 for name in states}
    common_passes = {name: 0 for name in states}
    common_nominal_discordance = {
        "both_reject": 0,
        "cr1_only_reject": 0,
        "neither_reject": 0,
        "wcr_only_reject": 0,
    }
    common_workflow_discordance = {
        "both_pass": 0,
        "cr1_only_pass": 0,
        "neither_pass": 0,
        "wcr_only_pass": 0,
    }
    category_counts = {
        "none": 0,
        "candidate_only": 0,
        "comparator_only": 0,
        "joint": 0,
    }
    unknown_by_category = {name: 0 for name in category_counts}
    generated_candidate_failures = 0
    generated_comparator_failures = 0
    generated_unknown = 0
    numerical_failure_replicate_count = 0
    pre_unknown_estimates: list[float] = []
    complete_case_estimates: list[float] = []
    reliability_eligible_complete_case_count = 0
    weighted_candidate_failure_rates: list[float] = []
    weighted_comparator_failure_rates: list[float] = []
    weighted_joint_failure_rates: list[float] = []
    weighted_unknown_rates: list[float] = []
    total_generated = config["replicates"] * n_parent
    city_center = config["city_a"] / (config["city_a"] + config["city_b"])
    parent_center = config["parent_a"] / (config["parent_a"] + config["parent_b"])
    selection_stress = config["unknown_slope"] > 0.0
    complete_case_support = config["complete_case_support_by_arm"][arm]
    complete_case_zero_support = complete_case_support["zero_support"]
    complete_case_positive_support_certified = complete_case_support["positive_support_certified"]
    weighted_failure_multiplier = _weighted_city_average(
        config["failure_multipliers"],
        config["counts"],
        inference_cluster_level=config["inference_level"],
    )
    expected_candidate_failure_rate = (config["q_c"] + config["q_j"]) * (
        weighted_failure_multiplier
    )
    expected_comparator_failure_rate = (config["q_r"] + config["q_j"]) * (
        weighted_failure_multiplier
    )
    expected_joint_failure_rate = config["q_j"] * weighted_failure_multiplier

    for _replicate in range(config["replicates"]):
        replicate_wcr_seed = int(bootstrap_seed_generator.integers(0, 2**63, dtype=np.int64))
        city_effect = {
            city: config["city_scale"]
            * (float(dgp.beta(config["city_a"], config["city_b"])) - city_center)
            for city in cities
        }
        parent_effect = config["parent_scale"] * (
            dgp.beta(config["parent_a"], config["parent_b"], size=n_parent) - parent_center
        )
        non_tie_improvement = np.asarray(
            [
                location + city_effect[city_roster[index]] + parent_effect[index]
                for index in range(n_parent)
            ],
            dtype=np.float64,
        )
        ties = dgp.random(n_parent) < config["tie_probability"]
        successful_improvement = np.where(ties, 0.0, non_tie_improvement)
        comparator_success = config["midpoint"] + successful_improvement / 2.0
        candidate_success = config["midpoint"] - successful_improvement / 2.0
        if (
            np.any(comparator_success < 0.0)
            or np.any(comparator_success > 1.0)
            or np.any(candidate_success < 0.0)
            or np.any(candidate_success > 1.0)
        ):
            raise FH1FiniteClusterPowerLabError(
                "generated successful Brier score left [0, 1] without clipping"
            )

        category_draw = dgp.random(n_parent)
        q_joint = config["q_j"] * failure_multiplier
        q_candidate = config["q_c"] * failure_multiplier
        q_comparator = config["q_r"] * failure_multiplier
        joint = category_draw < q_joint
        candidate_only = (category_draw >= q_joint) & (category_draw < q_joint + q_candidate)
        comparator_only = (category_draw >= q_joint + q_candidate) & (
            category_draw < q_joint + q_candidate + q_comparator
        )
        no_failure = ~(joint | candidate_only | comparator_only)
        category_masks = {
            "none": no_failure,
            "candidate_only": candidate_only,
            "comparator_only": comparator_only,
            "joint": joint,
        }
        for name, mask in category_masks.items():
            category_counts[name] += int(np.count_nonzero(mask))
        candidate_failure = joint | candidate_only
        comparator_failure = joint | comparator_only
        generated_candidate_failures += int(np.count_nonzero(candidate_failure))
        generated_comparator_failures += int(np.count_nonzero(comparator_failure))

        candidate = candidate_success.copy()
        comparator = comparator_success.copy()
        candidate[candidate_failure] = 1.0
        comparator[comparator_failure] = 1.0
        improvements = comparator - candidate
        analysis_values = _analysis_values(
            improvements,
            city_indices,
            inference_cluster_level=config["inference_level"],
        )
        pre_unknown_estimates.append(float(np.mean(analysis_values, dtype=np.float64)))
        weighted_candidate_failure_rates.append(
            _inference_weighted_rate(
                candidate_failure,
                city_indices,
                inference_cluster_level=config["inference_level"],
            )
        )
        weighted_comparator_failure_rates.append(
            _inference_weighted_rate(
                comparator_failure,
                city_indices,
                inference_cluster_level=config["inference_level"],
            )
        )
        weighted_joint_failure_rates.append(
            _inference_weighted_rate(
                joint,
                city_indices,
                inference_cluster_level=config["inference_level"],
            )
        )

        unknown_probability = config["unknown_base"] * unknown_multiplier + config[
            "unknown_slope"
        ] * np.abs(successful_improvement)
        unknown = dgp.random(n_parent) < unknown_probability
        unknown_count = int(np.count_nonzero(unknown))
        generated_unknown += unknown_count
        for name, mask in category_masks.items():
            unknown_by_category[name] += int(np.count_nonzero(unknown & mask))
        weighted_unknown_rates.append(
            _inference_weighted_rate(
                unknown,
                city_indices,
                inference_cluster_level=config["inference_level"],
            )
        )
        if unknown_count:
            for state in states.values():
                state["unknown"] += 1
            continue

        complete_case_estimates.append(float(np.mean(analysis_values, dtype=np.float64)))
        observed_candidate_failure_rate = _inference_weighted_rate(
            candidate_failure,
            city_indices,
            inference_cluster_level=config["inference_level"],
        )
        reliability_eligible = observed_candidate_failure_rate <= config["failure_limit"]
        reliability_eligible_complete_case_count += int(reliability_eligible)
        try:
            methods = _candidate_method_payload(
                analysis_values,
                minimum_brier_reduction=config["boundary"],
                alpha=config["alpha"],
                minimum_parent_clusters=config["minimum_clusters"],
                maximum_candidate_failure_rate=config["failure_limit"],
                observed_candidate_failure_rate=observed_candidate_failure_rate,
                exact_rademacher_max_clusters=config["exact_max"],
                monte_carlo_draws=config["wcr_draws"],
                monte_carlo_seed=replicate_wcr_seed,
                monte_carlo_uncertainty_confidence_level=config["wcr_pointwise_confidence"],
            )
        except (FH1FiniteClusterInferenceError, FloatingPointError, OverflowError):
            numerical_failure_replicate_count += 1
            for state in states.values():
                state["numerical_failure"] += 1
            continue

        cr1 = methods["cr1_student_t"]
        wcr = methods["restricted_wild_cluster_bootstrap_classical"]
        cr1_state = states["CR1_STUDENT_T"]
        wcr_state = states["COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP"]
        estimate = float.fromhex(cr1["internal_comparator_minus_candidate_estimate_binary64_hex"])
        if cr1["evaluable"]:
            cr1_state["evaluable"] += 1
            cr1_state["estimates"].append(estimate)
            lower = float.fromhex(cr1["internal_lower_one_sided_confidence_bound_binary64_hex"])
            lower_excess = float.fromhex(
                cr1["internal_lower_one_sided_confidence_bound_excess_binary64_hex"]
            )
            cr1_p_value = float.fromhex(cr1["one_sided_p_value_binary64_hex"])
            cr1_nominal_pass = (
                cr1_p_value < config["alpha"] and lower_excess > 0.0 and lower > config["boundary"]
            )
            if cr1["diagnostic_boundary_pass"] is not (cr1_nominal_pass and reliability_eligible):
                raise FH1FiniteClusterPowerLabError("CR1 reliability gate accounting drifted")
            cr1_state["nominal_passes"] += int(cr1_nominal_pass)
            cr1_state["passes"] += int(cr1["diagnostic_boundary_pass"])
            cr1_state["reliability_eligible_evaluable"] += int(reliability_eligible)
            cr1_state["reliability_suppressed"] += int(
                cr1_nominal_pass and not reliability_eligible
            )
            cr1_state["coverage_count"] += 1
            cr1_state["covered"] += int(lower <= truth)
        elif cr1["status"] == "NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT_UNMET":
            cr1_state["insufficient"] += 1
        else:
            cr1_state["zero_se"] += 1

        if wcr["evaluable"]:
            wcr_state["evaluable"] += 1
            wcr_state["estimates"].append(estimate)
            wcr_p_value = float.fromhex(wcr["one_sided_p_value_binary64_hex"])
            wcr_nominal_pass = wcr_p_value < config["alpha"]
            if wcr["diagnostic_boundary_pass"] is not (wcr_nominal_pass and reliability_eligible):
                raise FH1FiniteClusterPowerLabError("WCR reliability gate accounting drifted")
            wcr_state["nominal_passes"] += int(wcr_nominal_pass)
            wcr_state["passes"] += int(wcr["diagnostic_boundary_pass"])
            wcr_state["reliability_eligible_evaluable"] += int(reliability_eligible)
            wcr_state["reliability_suppressed"] += int(
                wcr_nominal_pass and not reliability_eligible
            )
            wcr_state["resolution_below"] += int(wcr["reference_grid_floor_below_alpha"])
            if wcr["monte_carlo_standard_error_binary64_hex"] is not None:
                wcr_state["wcr_mc_evaluable"] += 1
                wcr_state["wcr_mc_confidence_level"].append(
                    float.fromhex(
                        wcr[
                            "monte_carlo_exceedance_probability_interval_confidence_level_binary64_hex"
                        ]
                    )
                )
                wcr_state["wcr_mc_se"].append(
                    float.fromhex(wcr["monte_carlo_standard_error_binary64_hex"])
                )
                lower_probability = float.fromhex(
                    wcr["monte_carlo_exceedance_probability_interval_lower_binary64_hex"]
                )
                upper_probability = float.fromhex(
                    wcr["monte_carlo_exceedance_probability_interval_upper_binary64_hex"]
                )
                exceedance_probability = (
                    wcr["bootstrap_exceedance_count"] / wcr["bootstrap_realized_draw_count"]
                )
                wcr_state["wcr_mc_interval_half_width"].append(
                    max(
                        exceedance_probability - lower_probability,
                        upper_probability - exceedance_probability,
                    )
                )
                draws = wcr["bootstrap_realized_draw_count"]
                corrected_lower = (1.0 + draws * lower_probability) / (draws + 1.0)
                corrected_upper = (1.0 + draws * upper_probability) / (draws + 1.0)
                ungated_decision_stable = (
                    corrected_upper < config["alpha"] or corrected_lower >= config["alpha"]
                )
                final_decision_stable = (not reliability_eligible) or ungated_decision_stable
                wcr_state["wcr_mc_ungated_decision_unstable"] += int(not ungated_decision_stable)
                wcr_state["wcr_mc_final_decision_unstable"] += int(not final_decision_stable)
        elif wcr["status"] == "NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT_UNMET":
            wcr_state["insufficient"] += 1
        else:
            wcr_state["all_zero"] += 1
        if cr1["evaluable"] and wcr["evaluable"]:
            common_evaluable += 1
            cr1_final_pass = cr1["diagnostic_boundary_pass"] is True
            wcr_final_pass = wcr["diagnostic_boundary_pass"] is True
            common_nominal_rejections["CR1_STUDENT_T"] += int(cr1_nominal_pass)
            common_nominal_rejections["COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP"] += int(
                wcr_nominal_pass
            )
            common_passes["CR1_STUDENT_T"] += int(cr1_final_pass)
            common_passes["COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP"] += int(wcr_final_pass)
            nominal_category = (
                "both_reject"
                if cr1_nominal_pass and wcr_nominal_pass
                else (
                    "cr1_only_reject"
                    if cr1_nominal_pass
                    else "wcr_only_reject"
                    if wcr_nominal_pass
                    else "neither_reject"
                )
            )
            workflow_category = (
                "both_pass"
                if cr1_final_pass and wcr_final_pass
                else (
                    "cr1_only_pass"
                    if cr1_final_pass
                    else "wcr_only_pass"
                    if wcr_final_pass
                    else "neither_pass"
                )
            )
            common_nominal_discordance[nominal_category] += 1
            common_workflow_discordance[workflow_category] += 1

    methods_payload = {
        name: _method_summary(
            state,
            requested=config["replicates"],
            truth=truth,
            confidence=config["confidence"],
            arm=arm,
            matched=matched,
            method=name,
            selection_stress=selection_stress,
            complete_case_zero_support=complete_case_zero_support,
            wcr_pointwise_confidence=config["wcr_pointwise_confidence"],
        )
        for name, state in states.items()
    }
    joint_count = category_counts["joint"]
    candidate_only_count = category_counts["candidate_only"]
    comparator_only_count = category_counts["comparator_only"]
    category_total = sum(category_counts.values())
    complete_case_summary = _estimate_summary(
        complete_case_estimates,
        None if selection_stress or complete_case_zero_support else truth,
        config["confidence"],
    )
    complete_case_difference = (
        None
        if not complete_case_estimates
        else math.fsum(complete_case_estimates) / len(complete_case_estimates) - truth
    )
    common_comparison_role = (
        "NOT_APPLICABLE_NO_COMMON_EVALUABLE_REPLICATES"
        if common_evaluable == 0
        else _conditional_role(
            arm=arm,
            matched=matched,
            selection_stress=selection_stress,
            complete_case_zero_support=complete_case_zero_support,
        )
    )
    common_intrinsic_role = (
        "NOT_APPLICABLE_NO_COMMON_EVALUABLE_REPLICATES"
        if common_evaluable == 0
        else _ungated_nominal_role(
            arm=arm,
            matched=matched,
            selection_stress=selection_stress,
            complete_case_zero_support=complete_case_zero_support,
        )
    )
    return {
        "all_generated_candidate_failure_rate": _descriptive_rate(
            generated_candidate_failures,
            total_generated,
        ),
        "all_generated_comparator_failure_rate": _descriptive_rate(
            generated_comparator_failures,
            total_generated,
        ),
        "all_generated_joint_failure_rate": _descriptive_rate(joint_count, total_generated),
        "all_generated_unknown_endpoint_rate": _descriptive_rate(
            generated_unknown,
            total_generated,
        ),
        "arm": arm,
        "complete_case_estimand_calibrated": (
            not selection_stress and not complete_case_zero_support
        ),
        "complete_case_positive_support_certified": (complete_case_positive_support_certified),
        "complete_case_zero_support": complete_case_zero_support,
        "complete_case_estimator_mean_difference_from_pre_unknown_truth_binary64_hex": (
            None if complete_case_difference is None else _hex(complete_case_difference)
        ),
        "complete_case_estimator_operating_characteristics": complete_case_summary,
        "complete_case_estimator_reference_truth_role": (
            "ZERO_COMPLETE_CASE_SUPPORT_NO_CALIBRATED_BIAS_OR_RMSE"
            if complete_case_zero_support
            else (
                "UNRESOLVED_SELECTION_STRESS_NO_CALIBRATED_BIAS_OR_RMSE"
                if selection_stress
                else "CALIBRATED_PRE_UNKNOWN_TRUTH_ALSO_VALID_UNDER_OUTCOME_INDEPENDENT_BLOCKING"
            )
        ),
        "complete_case_replicate_count": len(complete_case_estimates),
        "cross_method_common_evaluable_comparison": {
            "common_evaluable_replicate_count": common_evaluable,
            "comparison_role": common_comparison_role,
            "conditional_pass_rates_directly_comparable": common_evaluable > 0,
            "denominator_definition": "INTERSECTION_OF_CR1_AND_WCR_EVALUABLE_REPLICATES",
            "intrinsic_nominal_rejection_discordance_counts": common_nominal_discordance,
            "intrinsic_nominal_rejection_rates": {
                name: _wilson_rate(count, common_evaluable, config["confidence"])
                for name, count in common_nominal_rejections.items()
            },
            "intrinsic_nominal_rejection_role": common_intrinsic_role,
            "reliability_gated_method_workflow_pass_rates": {
                name: _wilson_rate(count, common_evaluable, config["confidence"])
                for name, count in common_passes.items()
            },
            "reliability_gated_method_workflow_pass_rates_role": (
                "COMMON_EVALUABLE_BRIER_PLUS_RELIABILITY_WORKFLOW_PASS_DIAGNOSTIC_ONLY"
            ),
            "method_selection_authorized": False,
            "reliability_gated_workflow_pass_discordance_counts": (common_workflow_discordance),
        },
        "failure_category_accounting": {
            "candidate_endpoint_failure_equals_candidate_only_plus_joint": (
                generated_candidate_failures == candidate_only_count + joint_count
            ),
            "comparator_endpoint_failure_equals_comparator_only_plus_joint": (
                generated_comparator_failures == comparator_only_count + joint_count
            ),
            "mutually_exclusive_category_counts": dict(category_counts),
            "mutually_exclusive_category_counts_sum_to_generated_rows": (
                category_total == total_generated
            ),
            "unknown_overlap_counts_by_failure_category": dict(unknown_by_category),
            "unknown_overlap_counts_sum_to_unknown_endpoints": (
                sum(unknown_by_category.values()) == generated_unknown
            ),
        },
        "inference_weighted_generated_rate_operating_characteristics": {
            "candidate_endpoint_failure": _estimate_summary(
                weighted_candidate_failure_rates,
                expected_candidate_failure_rate,
                config["confidence"],
            ),
            "comparator_endpoint_failure": _estimate_summary(
                weighted_comparator_failure_rates,
                expected_comparator_failure_rate,
                config["confidence"],
            ),
            "joint_failure": _estimate_summary(
                weighted_joint_failure_rates,
                expected_joint_failure_rate,
                config["confidence"],
            ),
            "unknown_endpoint": _estimate_summary(
                weighted_unknown_rates,
                None,
                config["confidence"],
            ),
            "weighting_rule": (
                "EQUAL_PARENT_EVENT_CLUSTER_WEIGHT"
                if config["inference_level"] == "PARENT_CLUSTER"
                else "EQUAL_CITY_WEIGHT_OF_WITHIN_CITY_PARENT_EVENT_CLUSTER_RATES"
            ),
        },
        "method_results": methods_payload,
        "numerical_failure_replicate_count": numerical_failure_replicate_count,
        "outcome_dependent_unknown_selection_configured": selection_stress,
        "post_penalty_true_improvement_binary64_hex": _hex(truth),
        "post_penalty_true_improvement_role": "PRE_UNKNOWN_UNCONDITIONAL_DGP_ESTIMAND",
        "pre_unknown_estimator_operating_characteristics": _estimate_summary(
            pre_unknown_estimates,
            truth,
            config["confidence"],
        ),
        "pre_unknown_requested_replicate_count": len(pre_unknown_estimates),
        "reference_rate_role_blockers": list(REFERENCE_ROLE_BLOCKERS),
        "reference_type_i_or_power_role_permitted": False,
        "reliability_eligible_complete_case_replicate_count": (
            reliability_eligible_complete_case_count
        ),
        "reliability_eligible_complete_case_replicate_rate": _wilson_rate(
            reliability_eligible_complete_case_count,
            len(complete_case_estimates),
            config["confidence"],
        ),
        "replicate_blocked_by_any_unknown_count": states["CR1_STUDENT_T"]["unknown"],
        "replicate_blocked_by_any_unknown_rate": _wilson_rate(
            states["CR1_STUDENT_T"]["unknown"],
            config["replicates"],
            config["confidence"],
        ),
        "requested_replicate_count": config["replicates"],
        "selection_stress_downgrades_reference_rate_roles": selection_stress,
    }


def run_fh1_finite_cluster_power_lab_v01(
    scenario: FH1FiniteClusterPowerScenarioV01,
) -> FH1FiniteClusterPowerResultV01:
    """Run deterministic boundary and target arms for one canonical scenario."""

    validate_fh1_finite_cluster_power_scenario_v01(scenario)
    payload = _validated_scenario_payload(scenario)
    config = _decode_scenario(payload)
    wcr_family_size = 2 * config["replicates"]
    config["wcr_family_size"] = wcr_family_size
    config["wcr_pointwise_confidence"] = 1.0 - (1.0 - config["confidence"]) / wcr_family_size
    streams = np.random.SeedSequence(config["seed"]).spawn(4)
    matched = payload["dependence"]["reference_dependence_structure_concordant"]
    boundary = _run_arm(
        config,
        arm="boundary_null",
        truth=config["boundary"],
        location=config["boundary_location"],
        dgp_seed=streams[0],
        wcr_seed=streams[1],
        matched=matched,
    )
    target = _run_arm(
        config,
        arm="target_alternative",
        truth=config["target"],
        location=config["target_location"],
        dgp_seed=streams[2],
        wcr_seed=streams[3],
        matched=matched,
    )

    rate_interval_half_widths: list[float] = []
    student_mean_interval_half_widths: list[float] = []
    rmse_interval_half_widths: list[float] = []
    estimator_standard_errors: list[float] = []
    internal_wcr_interval_half_widths: list[float] = []
    internal_wcr_standard_errors: list[float] = []
    undefined_precision_metrics: list[str] = []
    evaluable_fraction_interval_lower_bounds: list[float] = []
    numerical_failure_replicate_count = 0
    method_unavailable_due_to_numerical_failure_count = 0
    internal_wcr_confidence_match_values: list[bool | None] = []
    sampled_wcr_final_decision_instability_count = 0
    sampled_wcr_ungated_p_decision_instability_count = 0

    def register_rate(record: dict[str, Any], label: str) -> None:
        value = record["maximum_interval_half_width_binary64_hex"]
        if value is None:
            undefined_precision_metrics.append(label)
        else:
            rate_interval_half_widths.append(float.fromhex(value))

    def register_estimate(
        summary: dict[str, Any],
        label: str,
        *,
        require_rmse: bool,
    ) -> None:
        standard_error = summary["mean_monte_carlo_standard_error_binary64_hex"]
        if standard_error is not None:
            estimator_standard_errors.append(float.fromhex(standard_error))
        mean_half_width = summary["mean_monte_carlo_interval_maximum_half_width_binary64_hex"]
        if mean_half_width is None:
            undefined_precision_metrics.append(f"{label}:mean")
        else:
            student_mean_interval_half_widths.append(float.fromhex(mean_half_width))
        if require_rmse:
            rmse_half_width = summary["rmse_monte_carlo_interval_maximum_half_width_binary64_hex"]
            if rmse_half_width is None:
                undefined_precision_metrics.append(f"{label}:rmse")
            else:
                rmse_interval_half_widths.append(float.fromhex(rmse_half_width))

    sampled_wcr_expected = (
        payload["study_design"]["inference_cluster_count_per_replicate"] > config["exact_max"]
    )
    for arm_payload in (boundary, target):
        arm_name = arm_payload["arm"]
        numerical_failure_replicate_count += arm_payload["numerical_failure_replicate_count"]
        register_rate(
            arm_payload["replicate_blocked_by_any_unknown_rate"],
            f"{arm_name}:replicate_blocked_by_any_unknown_rate",
        )
        register_rate(
            arm_payload["reliability_eligible_complete_case_replicate_rate"],
            f"{arm_name}:reliability_eligible_complete_case_replicate_rate",
        )
        register_estimate(
            arm_payload["pre_unknown_estimator_operating_characteristics"],
            f"{arm_name}:pre_unknown_estimator",
            require_rmse=True,
        )
        register_estimate(
            arm_payload["complete_case_estimator_operating_characteristics"],
            f"{arm_name}:complete_case_estimator",
            require_rmse=not arm_payload["outcome_dependent_unknown_selection_configured"],
        )
        for rate_name, summary in arm_payload[
            "inference_weighted_generated_rate_operating_characteristics"
        ].items():
            if rate_name == "weighting_rule":
                continue
            register_estimate(
                summary,
                f"{arm_name}:inference_weighted_{rate_name}",
                require_rmse=summary["reference_truth_binary64_hex"] is not None,
            )
        for method_name, method_payload in arm_payload["method_results"].items():
            register_rate(
                method_payload["all_requested_reliability_gated_workflow_pass_rate"],
                f"{arm_name}:{method_name}:all_requested_pass_rate",
            )
            register_rate(
                method_payload["evaluable_conditional_reliability_gated_workflow_pass_rate"],
                f"{arm_name}:{method_name}:conditional_pass_rate",
            )
            register_rate(
                method_payload["all_requested_ungated_nominal_rejection_rate"],
                f"{arm_name}:{method_name}:all_requested_ungated_nominal_rejection_rate",
            )
            register_rate(
                method_payload["evaluable_conditional_ungated_nominal_rejection_rate"],
                f"{arm_name}:{method_name}:conditional_ungated_nominal_rejection_rate",
            )
            register_rate(
                method_payload["reliability_eligible_evaluable_workflow_pass_rate"],
                f"{arm_name}:{method_name}:reliability_eligible_conditional_pass_rate",
            )
            evaluable_rate = method_payload["evaluable_replicate_rate"]
            register_rate(
                evaluable_rate,
                f"{arm_name}:{method_name}:evaluable_replicate_rate",
            )
            evaluable_lower = evaluable_rate["interval_lower_binary64_hex"]
            if evaluable_lower is None:
                undefined_precision_metrics.append(
                    f"{arm_name}:{method_name}:evaluable_replicate_rate_lower"
                )
            else:
                evaluable_fraction_interval_lower_bounds.append(float.fromhex(evaluable_lower))
            coverage = method_payload["one_sided_confidence_bound_coverage"]
            if coverage is not None:
                register_rate(
                    coverage,
                    f"{arm_name}:{method_name}:confidence_bound_coverage",
                )
            register_estimate(
                method_payload["estimate_operating_characteristics"],
                f"{arm_name}:{method_name}:method_estimator",
                require_rmse=not arm_payload["outcome_dependent_unknown_selection_configured"],
            )
            method_unavailable_due_to_numerical_failure_count += method_payload[
                "numerical_failure_count"
            ]
            internal_wcr_se = method_payload[
                "internal_wcr_monte_carlo_standard_error_max_binary64_hex"
            ]
            if internal_wcr_se is not None:
                internal_wcr_standard_errors.append(float.fromhex(internal_wcr_se))
            if method_name == "COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP":
                internal_wcr_confidence_match_values.append(
                    method_payload[
                        "internal_wcr_monte_carlo_interval_confidence_matches_bonferroni_target"
                    ]
                )
                sampled_wcr_final_decision_instability_count += method_payload[
                    "internal_wcr_sampled_final_decision_instability_count"
                ]
                sampled_wcr_ungated_p_decision_instability_count += method_payload[
                    "internal_wcr_sampled_ungated_p_decision_instability_count"
                ]
                internal_interval = method_payload[
                    "internal_wcr_monte_carlo_interval_maximum_half_width_binary64_hex"
                ]
                if sampled_wcr_expected:
                    if internal_interval is None:
                        undefined_precision_metrics.append(
                            f"{arm_name}:{method_name}:internal_wcr_interval"
                        )
                    else:
                        internal_wcr_interval_half_widths.append(float.fromhex(internal_interval))

        common = arm_payload["cross_method_common_evaluable_comparison"]
        for method_name, common_rate in common[
            "reliability_gated_method_workflow_pass_rates"
        ].items():
            register_rate(
                common_rate,
                f"{arm_name}:common_evaluable:{method_name}:pass_rate",
            )
        for method_name, common_rate in common["intrinsic_nominal_rejection_rates"].items():
            register_rate(
                common_rate,
                f"{arm_name}:common_evaluable:{method_name}:ungated_nominal_rejection_rate",
            )

    reported_interval_half_widths = (
        rate_interval_half_widths
        + student_mean_interval_half_widths
        + rmse_interval_half_widths
        + internal_wcr_interval_half_widths
    )
    maximum_reported_error = (
        max(reported_interval_half_widths) if reported_interval_half_widths else math.inf
    )
    maximum_error = _finite_hex(
        payload["monte_carlo"]["maximum_error_binary64_hex"],
        name="maximum Monte Carlo error",
    )
    minimum_evaluable = _finite_hex(
        payload["monte_carlo"]["minimum_evaluable_replicate_fraction_binary64_hex"],
        name="minimum evaluable fraction",
    )
    precision_metrics_complete = not undefined_precision_metrics
    precision_ok = precision_metrics_complete and maximum_reported_error <= maximum_error
    evaluability_ok = bool(evaluable_fraction_interval_lower_bounds) and all(
        value >= minimum_evaluable for value in evaluable_fraction_interval_lower_bounds
    )
    numerical_failure_free = numerical_failure_replicate_count == 0
    wcr_final_decision_stability_ok = sampled_wcr_final_decision_instability_count == 0
    wcr_ungated_decision_stability_ok = sampled_wcr_ungated_p_decision_instability_count == 0
    if sampled_wcr_expected:
        internal_wcr_confidence_matches = len(internal_wcr_confidence_match_values) == 2 and all(
            value is True for value in internal_wcr_confidence_match_values
        )
    else:
        internal_wcr_confidence_matches = None
    internal_wcr_confidence_ok = not sampled_wcr_expected or internal_wcr_confidence_matches is True
    numerically_adequate = (
        precision_ok
        and evaluability_ok
        and numerical_failure_free
        and wcr_ungated_decision_stability_ok
        and internal_wcr_confidence_ok
    )
    adequacy_reasons: list[str] = []
    if not precision_metrics_complete:
        adequacy_reasons.append("REQUIRED_MONTE_CARLO_INTERVAL_UNDEFINED")
    if precision_metrics_complete and not precision_ok:
        adequacy_reasons.append("EXPLICIT_MONTE_CARLO_ERROR_THRESHOLD_NOT_MET")
    if not evaluability_ok:
        adequacy_reasons.append("MINIMUM_EVALUABLE_REPLICATE_FRACTION_NOT_MET")
    if not numerical_failure_free:
        adequacy_reasons.append("ALGORITHM_NUMERICAL_FAILURE_OBSERVED")
    if not wcr_ungated_decision_stability_ok:
        adequacy_reasons.append("SAMPLED_WCR_UNGATED_P_DECISION_MONTE_CARLO_UNSTABLE")
    if not wcr_final_decision_stability_ok:
        adequacy_reasons.append("SAMPLED_WCR_FINAL_DECISION_MONTE_CARLO_UNSTABLE_DIAGNOSTIC")
    if not internal_wcr_confidence_ok:
        adequacy_reasons.append("SAMPLED_WCR_BONFERRONI_CONFIDENCE_BINDING_FAILED")
    if numerically_adequate:
        adequacy_reasons.append("NUMERICAL_ADEQUACY_ONLY_NO_SCIENTIFIC_AUTHORITY")
    result_payload = {
        "artifact_purpose": ARTIFACT_PURPOSE,
        "authority": dict(_AUTHORITY),
        "automatic_recommendation": {
            "confirmatory_method": None,
            "permitted": False,
            "sample_size": None,
            "status": "NO_AUTOMATIC_RECOMMENDATION_OR_FREEZE",
        },
        "boundary_null": boundary,
        "method_identity": {
            "all_requested_rates_share_requested_denominator": True,
            "conditional_pass_rates_directly_comparable": False,
            "conditional_rate_noncomparability_reason": (
                "METHOD_SPECIFIC_EVALUABILITY_SETS_MAY_DIFFER"
            ),
            "cr1_and_wcr_receive_identical_generated_replicate_rows": True,
            "cr2_is_a_separate_method_family": False,
            "cr2_equals_cr1_in_current_model": True,
            "distinct_method_families": [
                "CR1_STUDENT_T",
                "COMMON_RESTRICTED_WILD_CLUSTER_BOOTSTRAP",
            ],
            "sign_test_enters_method_selection": False,
            "wcr_s_is_a_separate_method_family": False,
            "wcr_s_equals_wcr_c_in_current_model": True,
        },
        "numerical_adequacy": {
            "declared_monte_carlo_confidence_level_binary64_hex": _hex(config["confidence"]),
            "evaluable_fraction_criterion": (
                "TWO_SIDED_WILSON_INTERVAL_LOWER_BOUND_AT_OR_ABOVE_DECLARED_MINIMUM"
            ),
            "internal_wcr_interval_confidence_matches_bonferroni_target": (
                internal_wcr_confidence_matches
            ),
            "sampled_wcr_bonferroni_family_size": (
                wcr_family_size if sampled_wcr_expected else None
            ),
            "sampled_wcr_familywise_confidence_level_binary64_hex": (
                _hex(config["confidence"]) if sampled_wcr_expected else None
            ),
            "sampled_wcr_pointwise_bonferroni_confidence_level_binary64_hex": (
                _hex(config["wcr_pointwise_confidence"]) if sampled_wcr_expected else None
            ),
            "sampled_wcr_stability_confidence_scope": (
                "BONFERRONI_FAMILYWISE_OVER_ALL_REQUESTED_WCR_DECISIONS_IN_TWO_ARMS"
                if sampled_wcr_expected
                else "NOT_APPLICABLE_EXACT_WCR_ENUMERATION"
            ),
            "maximum_estimator_monte_carlo_standard_error_binary64_hex": (
                None if not estimator_standard_errors else _hex(max(estimator_standard_errors))
            ),
            "maximum_internal_wcr_monte_carlo_interval_half_width_binary64_hex": (
                None
                if not internal_wcr_interval_half_widths
                else _hex(max(internal_wcr_interval_half_widths))
            ),
            "maximum_internal_wcr_monte_carlo_standard_error_binary64_hex": (
                None
                if not internal_wcr_standard_errors
                else _hex(max(internal_wcr_standard_errors))
            ),
            "maximum_rate_interval_half_width_binary64_hex": (
                None if not rate_interval_half_widths else _hex(max(rate_interval_half_widths))
            ),
            "maximum_reported_monte_carlo_error_binary64_hex": (
                None if not reported_interval_half_widths else _hex(maximum_reported_error)
            ),
            "maximum_rmse_interval_half_width_binary64_hex": (
                None if not rmse_interval_half_widths else _hex(max(rmse_interval_half_widths))
            ),
            "maximum_student_t_mean_interval_half_width_binary64_hex": (
                None
                if not student_mean_interval_half_widths
                else _hex(max(student_mean_interval_half_widths))
            ),
            "reason_codes": adequacy_reasons,
            "required_precision_metric_count": (
                len(reported_interval_half_widths) + len(undefined_precision_metrics)
            ),
            "method_unavailable_due_to_numerical_failure_count": (
                method_unavailable_due_to_numerical_failure_count
            ),
            "numerical_failure_replicate_count": numerical_failure_replicate_count,
            "numerical_failure_free": numerical_failure_free,
            "required_precision_metrics_complete": precision_metrics_complete,
            "sampled_wcr_final_decision_instability_count": (
                sampled_wcr_final_decision_instability_count
            ),
            "sampled_wcr_final_decision_stability_passed": (
                wcr_final_decision_stability_ok if sampled_wcr_expected else None
            ),
            "sampled_wcr_ungated_p_decision_stability_passed": (
                wcr_ungated_decision_stability_ok if sampled_wcr_expected else None
            ),
            "sampled_wcr_ungated_p_decision_instability_count": (
                sampled_wcr_ungated_p_decision_instability_count
            ),
            "scientific_design_passed": False,
            "simulation_numerically_adequate": numerically_adequate,
            "simulation_numerically_adequate_implies_scientific_design_pass": False,
            "undefined_required_precision_metrics": sorted(undefined_precision_metrics),
        },
        "reason_codes": list(_REASON_CODES),
        "reference_inference": {
            "complete_case_estimand_calibrated": (
                config["unknown_slope"] == 0.0 and not config["complete_case_zero_support_any_arm"]
            ),
            "complete_case_positive_support_certified_all_arms": config[
                "complete_case_positive_support_certified_all_arms"
            ],
            "complete_case_support_by_arm": config["complete_case_support_by_arm"],
            "complete_case_zero_support_any_arm": config["complete_case_zero_support_any_arm"],
            "confirmatory_validity_claimed": False,
            "dependence_analysis_mode": payload["dependence"]["analysis_mode"],
            "outcome_dependent_unknown_selection_configured": config["unknown_slope"] > 0.0,
            "reference_dependence_structure_concordant": matched,
            "alternative_power_curve_implemented": False,
            "composite_null_effect_grid_implemented": False,
            "confirmatory_method_selection_authorized": False,
            "failure_gate_semantics": FAILURE_GATE_SEMANTICS,
            "least_favourable_boundary_proved": False,
            "paired_attempt_failure_process_reproduced": False,
            "partial_parent_cluster_failure_represented": False,
            "production_failure_gate_weighting_reproduced": False,
            "production_score_bridge_hierarchy_reproduced": False,
            "production_workflow_operating_characteristics_authorized": False,
            "reference_rate_role_blockers": list(REFERENCE_ROLE_BLOCKERS),
            "reference_type_i_or_power_role_permitted": False,
            "sample_size_freeze_authorized": False,
            "scenario_role": FAILURE_SCENARIO_ROLE,
            "wcr_confidence_bound_inversion_implemented": False,
            "wcr_coverage_claimed": False,
        },
        "result_schema_version": RESULT_SCHEMA_VERSION,
        "scenario_sha256": scenario.scenario_sha256,
        "target_alternative": target,
        "unit_accounting": {
            "algorithmic_repeats_contribute_to_scientific_n": False,
            "inference_cluster_count_per_replicate": payload["study_design"][
                "inference_cluster_count_per_replicate"
            ],
            "inference_cluster_level": payload["study_design"]["inference_cluster_level"],
            "machine_count_contributes_to_scientific_n": False,
            "monte_carlo_replicates_contribute_to_scientific_n": False,
            "observational_parent_event_cluster_count_per_replicate": payload["study_design"][
                "observational_parent_event_cluster_count_per_replicate"
            ],
            "random_seed_contributes_to_scientific_n": False,
        },
    }
    raw = _canonical_bytes(result_payload)
    if len(raw) > _MAX_RECORD_BYTES:
        raise FH1FiniteClusterPowerLabError("F-H1 power result exceeds byte cap")
    result = object.__new__(FH1FiniteClusterPowerResultV01)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_digest", _sha256(raw))
    object.__setattr__(result, "_provenance", _RESULT_PROVENANCE)
    object.__setattr__(result, "_scenario", scenario)
    _validated_result_payload(result)
    return result


def load_fh1_finite_cluster_power_result_v01(
    canonical_json_raw: bytes,
    *,
    scenario: FH1FiniteClusterPowerScenarioV01,
    expected_result_sha256: str,
) -> FH1FiniteClusterPowerResultV01:
    """Load a manifest-bound result and require complete deterministic replay."""

    if type(canonical_json_raw) is not bytes:
        raise TypeError("canonical_json_raw must be exact bytes")
    if not canonical_json_raw or len(canonical_json_raw) > _MAX_RECORD_BYTES:
        raise FH1FiniteClusterPowerLabError("canonical result bytes are empty or oversized")
    _digest(expected_result_sha256, name="expected_result_sha256")
    if _sha256(canonical_json_raw) != expected_result_sha256:
        raise FH1FiniteClusterPowerLabError(
            "canonical result bytes differ from the expected manifest digest"
        )
    validate_fh1_finite_cluster_power_scenario_v01(scenario)
    provisional = object.__new__(FH1FiniteClusterPowerResultV01)
    object.__setattr__(provisional, "_canonical_bytes", bytes(canonical_json_raw))
    object.__setattr__(provisional, "_digest", _sha256(canonical_json_raw))
    object.__setattr__(provisional, "_provenance", _RESULT_PROVENANCE)
    object.__setattr__(provisional, "_scenario", scenario)
    payload = _validated_result_payload(provisional)
    if payload["scenario_sha256"] != scenario.scenario_sha256:
        raise FH1FiniteClusterPowerLabError(
            "loaded F-H1 power result belongs to a different scenario"
        )
    rebuilt = run_fh1_finite_cluster_power_lab_v01(scenario)
    if rebuilt.canonical_json_bytes() != canonical_json_raw:
        raise FH1FiniteClusterPowerLabError(
            "loaded F-H1 power result differs from complete deterministic replay"
        )
    return rebuilt


def validate_fh1_finite_cluster_power_scenario_v01(
    scenario: FH1FiniteClusterPowerScenarioV01,
) -> bool:
    """Regenerate the scenario from all factory-bound inputs and compare bytes."""

    _validated_scenario_payload(scenario)
    try:
        parameters = scenario._parameters
    except AttributeError as exc:
        raise FH1FiniteClusterPowerLabError(
            "F-H1 power scenario lacks factory-bound replay inputs"
        ) from exc
    if type(parameters) is not MappingProxyType:
        raise FH1FiniteClusterPowerLabError("F-H1 power scenario replay parameters drifted")
    if parameters.get("compute_environment_record_raw") != scenario._environment_raw:
        raise FH1FiniteClusterPowerLabError(
            "F-H1 power scenario replay environment differs from its bound record"
        )
    regenerated = build_fh1_finite_cluster_power_scenario_v01(**dict(parameters))
    if scenario._canonical_bytes != regenerated._canonical_bytes:
        raise FH1FiniteClusterPowerLabError("F-H1 power scenario differs from deterministic replay")
    if scenario._digest != regenerated._digest:
        raise FH1FiniteClusterPowerLabError(
            "F-H1 power scenario digest differs from deterministic replay"
        )
    return True


def validate_fh1_finite_cluster_power_result_factory_binding_v01(
    result: FH1FiniteClusterPowerResultV01,
    *,
    scenario: FH1FiniteClusterPowerScenarioV01,
) -> bool:
    """Validate immutable factory provenance and bindings without a numerical rerun."""

    payload = _validated_result_payload(result)
    if type(scenario) is not FH1FiniteClusterPowerScenarioV01:
        raise TypeError("scenario must have exact type FH1FiniteClusterPowerScenarioV01")
    if result._scenario is not scenario:
        raise FH1FiniteClusterPowerLabError(
            "F-H1 power result is not bound to the supplied scenario object"
        )
    validate_fh1_finite_cluster_power_scenario_v01(scenario)
    if payload["scenario_sha256"] != scenario.scenario_sha256:
        raise FH1FiniteClusterPowerLabError(
            "F-H1 power result differs from the supplied scenario identity"
        )
    return True


def validate_fh1_finite_cluster_power_result_v01(
    result: FH1FiniteClusterPowerResultV01,
    *,
    scenario: FH1FiniteClusterPowerScenarioV01,
) -> bool:
    """Rerun all deterministic streams and compare canonical result bytes."""

    validate_fh1_finite_cluster_power_result_factory_binding_v01(
        result,
        scenario=scenario,
    )
    regenerated = run_fh1_finite_cluster_power_lab_v01(scenario)
    if result._canonical_bytes != regenerated._canonical_bytes:
        raise FH1FiniteClusterPowerLabError("F-H1 power result differs from deterministic replay")
    if result._digest != regenerated._digest:
        raise FH1FiniteClusterPowerLabError(
            "F-H1 power result digest differs from deterministic replay"
        )
    return True


__all__ = [
    "ARTIFACT_PURPOSE",
    "FAILURE_GATE_SEMANTICS",
    "FAILURE_SCENARIO_ROLE",
    "FH1FiniteClusterPowerLabError",
    "FH1FiniteClusterPowerResultV01",
    "FH1FiniteClusterPowerScenarioV01",
    "REFERENCE_ROLE_BLOCKERS",
    "RESULT_SCHEMA_VERSION",
    "SCENARIO_SCHEMA_VERSION",
    "build_fh1_finite_cluster_power_scenario_v01",
    "load_fh1_finite_cluster_power_result_v01",
    "load_fh1_finite_cluster_power_scenario_v01",
    "run_fh1_finite_cluster_power_lab_v01",
    "validate_fh1_finite_cluster_power_result_factory_binding_v01",
    "validate_fh1_finite_cluster_power_result_v01",
    "validate_fh1_finite_cluster_power_scenario_v01",
]
