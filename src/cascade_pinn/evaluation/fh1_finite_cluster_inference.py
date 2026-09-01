"""Non-authorizing finite-parent-cluster candidate inference for F-H1.

The only scientific rows accepted here are the exactly-one-row-per-parent-event-cluster
outputs of :mod:`fh1_score_bridge_v02`.  The manuscript-facing improvement is
``comparator Brier - candidate Brier`` so that positive values favour the candidate.

This module deliberately does not select a confirmatory method.  In the present
intercept-only, one-row-per-parent-cluster model, working-independence CR2 is exactly the
CR1/one-sample variance and the restricted transformed scores used by WCR-S are exactly
the classical WCR-C scores.  Those identities are reported rather than presented as
four independent robustness checks.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final, Literal

import numpy as np
import scipy
from scipy import stats

from cascade_pinn.evaluation.fh1_score_bridge_v02 import (
    FH1ParentClusterBrierEvidenceV02,
)

SCHEMA_VERSION = "FH1-FINITE-PARENT-CLUSTER-INFERENCE-CANDIDATES-v0.1"
ARTIFACT_PURPOSE = "NON_AUTHORIZING_FINITE_CLUSTER_CANDIDATE_DIAGNOSTICS"
ARTIFACT_STATUS = "CANDIDATE_DIAGNOSTICS_ONLY"
RNG_ALGORITHM = "numpy.random.PCG64"
BOOTSTRAP_WEIGHT_DISTRIBUTION = "RADEMACHER_MINUS_ONE_PLUS_ONE_EQUAL_PROBABILITY"
BOOTSTRAP_WEIGHT_STREAM_MAPPING = "PCG64_RAW_UINT64_LSB_GLOBAL_ROW_MAJOR_V1"
BOOTSTRAP_CHUNK_ALGORITHM = "DYNAMIC_MEMORY_CAP_BY_PARENT_CLUSTER_COUNT_V1"
_MAX_RECORD_BYTES = 16_000_000
_MAX_PARENT_CLUSTERS = 25_000
_MAX_BOOTSTRAP_DRAWS = 1_000_000
_MAX_EXACT_ENUMERATION_CLUSTERS = 20
_MAX_BOOTSTRAP_CHUNK_ROWS = 16_384
_MAX_BOOTSTRAP_WORK_BYTES = 64 * 1024 * 1024
_ESTIMATED_BOOTSTRAP_BYTES_PER_ELEMENT = 40
_MAX_BOOTSTRAP_TRANSFORMED_ELEMENTS = 100_000_000
_MONTE_CARLO_UNCERTAINTY_CONFIDENCE_LEVEL = 0.95
_RESTRICTED_SCORE_ZERO_EPSILON_MULTIPLIER = 64
RESTRICTED_SCORE_NUMERICAL_ZERO_POLICY = (
    "WHOLE_VECTOR_ZERO_ONLY_IF_ALL_ABS_E_MINUS_M_LE_64_TIMES_BINARY64_EPS_TIMES_SCALE_OTHERWISE_RAW"
)

BootstrapExecutionMode = Literal[
    "EXACT_RADEMACHER_ENUMERATION",
    "CORRECTED_MONTE_CARLO_RADEMACHER",
]

_AUTHORITY: Final = {
    "automatic_method_selection_authorized": False,
    "automatic_sample_size_freeze_authorized": False,
    "city_population_inference_authorized": False,
    "confirmatory_inference_authorized": False,
    "finite_cluster_method_validated": False,
    "method_selection_using_observed_evidence_authorized": False,
    "publication_claim_authorized": False,
    "scientific_claim_established": False,
}

_REASON_CODES: Final = (
    "PARENT_EVENT_CLUSTER_ROWS_REPLAYED_FROM_FH1_SCORE_BRIDGE_V02",
    "CR1_STUDENT_T_IS_A_DIAGNOSTIC_REFERENCE_ONLY",
    "CR2_EQUALS_CR1_IN_ONE_ROW_PER_CLUSTER_INTERCEPT_ONLY_MODEL",
    "WCR_S_EQUALS_WCR_C_WHEN_THE_SOLE_INTERCEPT_IS_FIXED_UNDER_THE_NULL",
    "WILD_BOOTSTRAP_IS_NOT_RANDOMIZATION_INFERENCE",
    "SIGN_TEST_TARGETS_A_DIFFERENT_SIGN_OR_MEDIAN_ESTIMAND",
    "PARENT_CLUSTER_INDEPENDENCE_AND_CITY_GENERALIZATION_NOT_EXTERNALLY_VERIFIED",
    "NO_AUTOMATIC_METHOD_SELECTION_OR_SCIENTIFIC_CLAIM",
    "CROSS_MACHINE_BOOTSTRAP_REPLICATE_POOLING_FORBIDDEN",
    "RESTRICTED_SCORE_BOUNDARY_TIES_USE_FROZEN_SCALE_AWARE_64_EPSILON_RULE",
)


class FH1FiniteClusterInferenceError(ValueError):
    """Raised when an F-H1 finite-cluster candidate artifact fails closed."""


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
        raise FH1FiniteClusterInferenceError("artifact is not canonical-JSON serializable") from exc


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _exact_keys(value: object, keys: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise FH1FiniteClusterInferenceError(f"{name} has an unexpected schema")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or not value or value != value.strip() or len(value) > 256:
        raise FH1FiniteClusterInferenceError(f"{name} must be a bounded non-empty exact string")
    if any(ord(character) < 32 for character in value):
        raise FH1FiniteClusterInferenceError(f"{name} contains a control character")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str or len(value) != 64:
        raise FH1FiniteClusterInferenceError(f"{name} must be a lowercase SHA-256 digest")
    if any(character not in "0123456789abcdef" for character in value):
        raise FH1FiniteClusterInferenceError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _exact_int(value: object, *, name: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise FH1FiniteClusterInferenceError(
            f"{name} must be an exact integer in [{minimum}, {maximum}]"
        )
    return value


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
        raise FH1FiniteClusterInferenceError(f"{name} must be an exact finite float")
    checked = 0.0 if value == 0.0 else value
    if minimum is not None and (checked < minimum or (minimum_open and checked == minimum)):
        relation = "greater than" if minimum_open else "at least"
        raise FH1FiniteClusterInferenceError(f"{name} must be {relation} {minimum}")
    if maximum is not None and (checked > maximum or (maximum_open and checked == maximum)):
        relation = "less than" if maximum_open else "at most"
        raise FH1FiniteClusterInferenceError(f"{name} must be {relation} {maximum}")
    return checked


def _exact_record_bytes(value: object, *, name: str) -> bytes:
    if type(value) is not bytes or not value or len(value) > _MAX_RECORD_BYTES:
        raise FH1FiniteClusterInferenceError(f"{name} must be non-empty bounded exact bytes")
    return bytes(value)


def _canonical_json_object_record_bytes(value: object, *, name: str) -> bytes:
    raw = _exact_record_bytes(value, name=name)
    try:
        decoded = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1FiniteClusterInferenceError(
            f"{name} must be a canonical UTF-8 JSON object record"
        ) from exc
    if type(decoded) is not dict or _canonical_bytes(decoded) != raw:
        raise FH1FiniteClusterInferenceError(
            f"{name} must be an exact canonical UTF-8 JSON object record"
        )
    return raw


def _hex(value: float) -> str:
    if not math.isfinite(value):
        raise FH1FiniteClusterInferenceError("non-finite value cannot enter an artifact")
    return (0.0 if value == 0.0 else float(value)).hex()


def _finite_hex(value: object, *, name: str) -> float:
    if type(value) is not str:
        raise FH1FiniteClusterInferenceError(
            f"{name} must be a canonical binary64 hexadecimal string"
        )
    try:
        decoded = float.fromhex(value)
    except ValueError as exc:
        raise FH1FiniteClusterInferenceError(f"{name} is not binary64 hexadecimal") from exc
    if not math.isfinite(decoded) or _hex(decoded) != value:
        raise FH1FiniteClusterInferenceError(f"{name} is not canonical finite binary64 hexadecimal")
    return decoded


def _runtime_environment() -> dict[str, Any]:
    architecture_bits, architecture_linkage = platform.architecture()
    return {
        "architecture": {"bits": architecture_bits, "linkage": architecture_linkage},
        "machine": platform.machine(),
        "numpy_version": np.__version__,
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "runtime_environment_semantics_externally_verified": False,
        "scipy_version": scipy.__version__,
    }


def _decoded_evidence(
    evidence: FH1ParentClusterBrierEvidenceV02,
) -> tuple[dict[str, Any], bytes]:
    if type(evidence) is not FH1ParentClusterBrierEvidenceV02:
        raise TypeError("evidence must have exact type FH1ParentClusterBrierEvidenceV02")
    raw, declared_digest = evidence.validated_canonical_snapshot()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1FiniteClusterInferenceError("source evidence is not valid UTF-8 JSON") from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw:
        raise FH1FiniteClusterInferenceError("source evidence is not canonical JSON")
    if declared_digest != _sha256(raw):
        raise FH1FiniteClusterInferenceError("source evidence digest differs from its bytes")
    return payload, raw


def _extended_t(numerator: float, standard_error: float) -> float:
    if standard_error == 0.0:
        if numerator > 0.0:
            return math.inf
        if numerator < 0.0:
            return -math.inf
        return 0.0
    value = numerator / standard_error
    if math.isnan(value):
        raise FH1FiniteClusterInferenceError("test statistic became NaN")
    return value


def _display_extended_t(value: float) -> dict[str, Any]:
    if value == math.inf:
        return {"finite_binary64_hex": None, "state": "POSITIVE_INFINITY"}
    if value == -math.inf:
        return {"finite_binary64_hex": None, "state": "NEGATIVE_INFINITY"}
    return {"finite_binary64_hex": _hex(value), "state": "FINITE"}


def _bootstrap_t_statistics(transformed: np.ndarray) -> np.ndarray:
    means = np.mean(transformed, axis=1, dtype=np.float64)
    centered = transformed - means[:, None]
    n_clusters = transformed.shape[1]
    standard_errors = np.sqrt(
        np.einsum("ij,ij->i", centered, centered, optimize=False) / (n_clusters * (n_clusters - 1))
    )
    statistics = np.empty_like(means)
    regular = standard_errors > 0.0
    statistics[regular] = means[regular] / standard_errors[regular]
    degenerate = ~regular
    statistics[degenerate & (means > 0.0)] = math.inf
    statistics[degenerate & (means < 0.0)] = -math.inf
    statistics[degenerate & (means == 0.0)] = 0.0
    if np.any(np.isnan(statistics)):
        raise FH1FiniteClusterInferenceError("bootstrap statistic became NaN")
    return statistics


def _bootstrap_chunk_rows(n_clusters: int) -> int:
    """Return the deterministic memory-capped row count for one bootstrap chunk."""

    if type(n_clusters) is not int or n_clusters < 1:
        raise FH1FiniteClusterInferenceError("bootstrap cluster count must be a positive integer")
    memory_limited_rows = _MAX_BOOTSTRAP_WORK_BYTES // (
        _ESTIMATED_BOOTSTRAP_BYTES_PER_ELEMENT * n_clusters
    )
    return max(1, min(_MAX_BOOTSTRAP_CHUNK_ROWS, memory_limited_rows))


def _raw_rademacher_weight_block(
    bit_generator: np.random.PCG64,
    *,
    rows: int,
    n_clusters: int,
) -> np.ndarray:
    """Map the next contiguous PCG64 raw block to row-major Rademacher weights."""

    raw = bit_generator.random_raw(rows * n_clusters).reshape(rows, n_clusters)
    return 1.0 - 2.0 * (raw & np.uint64(1)).astype(np.float64)


def _clopper_pearson_interval(
    successes: int,
    trials: int,
    *,
    confidence_level: float,
) -> tuple[float, float]:
    """Return an equal-tail interval for the Monte Carlo exceedance probability."""

    if not math.isfinite(confidence_level) or not 0.0 < confidence_level < 1.0:
        raise FH1FiniteClusterInferenceError(
            "Monte Carlo uncertainty confidence level must be finite and inside (0, 1)"
        )
    tail = (1.0 - confidence_level) / 2.0
    lower = (
        0.0 if successes == 0 else float(stats.beta.ppf(tail, successes, trials - successes + 1))
    )
    upper = (
        1.0
        if successes == trials
        else float(stats.beta.ppf(1.0 - tail, successes + 1, trials - successes))
    )
    if not 0.0 <= lower <= upper <= 1.0:
        raise FH1FiniteClusterInferenceError(
            "Monte Carlo exceedance-probability interval became invalid"
        )
    return lower, upper


def _rademacher_exceedance_count(
    restricted_scores: np.ndarray,
    *,
    observed_t: float,
    exact: bool,
    draws: int,
    seed: int,
) -> tuple[int, int]:
    n_clusters = int(restricted_scores.size)
    chunk_rows = _bootstrap_chunk_rows(n_clusters)
    exceedances = 0
    if exact:
        total = 1 << n_clusters
        shifts = np.arange(n_clusters, dtype=np.uint64)
        for start in range(0, total, chunk_rows):
            stop = min(start + chunk_rows, total)
            indices = np.arange(start, stop, dtype=np.uint64)
            bits = ((indices[:, None] >> shifts[None, :]) & 1).astype(np.int8)
            weights = 1.0 - 2.0 * bits.astype(np.float64)
            statistics = _bootstrap_t_statistics(weights * restricted_scores[None, :])
            exceedances += int(np.count_nonzero(statistics >= observed_t))
        if not 0 <= exceedances <= total:
            raise FH1FiniteClusterInferenceError("exact bootstrap count violates its support")
        return exceedances, total

    bit_generator = np.random.PCG64(seed)
    completed = 0
    while completed < draws:
        take = min(chunk_rows, draws - completed)
        weights = _raw_rademacher_weight_block(
            bit_generator,
            rows=take,
            n_clusters=n_clusters,
        )
        statistics = _bootstrap_t_statistics(weights * restricted_scores[None, :])
        exceedances += int(np.count_nonzero(statistics >= observed_t))
        completed += take
    if completed != draws or not 0 <= exceedances <= draws:
        raise FH1FiniteClusterInferenceError("Monte Carlo bootstrap count violates its request")
    return exceedances, draws


def _candidate_method_payload(
    improvements: np.ndarray,
    *,
    minimum_brier_reduction: float,
    alpha: float,
    minimum_parent_clusters: int,
    maximum_candidate_failure_rate: float,
    observed_candidate_failure_rate: float,
    exact_rademacher_max_clusters: int,
    monte_carlo_draws: int,
    monte_carlo_seed: int,
    monte_carlo_uncertainty_confidence_level: float = (_MONTE_CARLO_UNCERTAINTY_CONFIDENCE_LEVEL),
) -> dict[str, Any]:
    n_clusters = int(improvements.size)
    raw_estimate = math.fsum(float(value) for value in improvements) / n_clusters
    numerical_zero_scale = max(
        1.0,
        abs(minimum_brier_reduction),
        max(abs(float(value)) for value in improvements),
    )
    restricted_score_zero_tolerance = (
        _RESTRICTED_SCORE_ZERO_EPSILON_MULTIPLIER * np.finfo(np.float64).eps * numerical_zero_scale
    )
    raw_restricted_scores = improvements - minimum_brier_reduction
    numerical_boundary_ambiguous_mask = (
        np.abs(raw_restricted_scores) <= restricted_score_zero_tolerance
    )
    all_restricted_scores_within_numerical_boundary_band = bool(
        np.all(numerical_boundary_ambiguous_mask)
    )
    numerically_adjusted_mask = (
        numerical_boundary_ambiguous_mask
        & all_restricted_scores_within_numerical_boundary_band
        & (raw_restricted_scores != 0.0)
    )
    restricted_scores = (
        np.zeros_like(raw_restricted_scores)
        if all_restricted_scores_within_numerical_boundary_band
        else raw_restricted_scores.copy()
    )
    restricted_mean = math.fsum(float(value) for value in restricted_scores) / n_clusters
    normalized_estimate = minimum_brier_reduction + restricted_mean
    centered = restricted_scores - restricted_mean
    standard_error = (
        0.0
        if n_clusters < 2
        else math.sqrt(
            math.fsum(float(value * value) for value in centered) / (n_clusters * (n_clusters - 1))
        )
    )
    adequate_count = n_clusters >= minimum_parent_clusters
    nondegenerate = standard_error > 0.0
    evaluable = adequate_count and nondegenerate
    reliability_eligible = observed_candidate_failure_rate <= maximum_candidate_failure_rate
    degrees_of_freedom = n_clusters - 1
    observed_t = _extended_t(restricted_mean, standard_error)

    if evaluable:
        cr1_p_value = float(stats.t.sf(observed_t, df=degrees_of_freedom))
        critical = float(stats.t.ppf(1.0 - alpha, df=degrees_of_freedom))
        lower_excess = restricted_mean - critical * standard_error
        lower_bound = minimum_brier_reduction + lower_excess
        cr1_pass = bool(
            reliability_eligible
            and cr1_p_value < alpha
            and lower_excess > 0.0
            and lower_bound > minimum_brier_reduction
        )
    else:
        cr1_p_value = None
        critical = None
        lower_bound = None
        lower_excess = None
        cr1_pass = False

    cr1 = {
        "alpha_binary64_hex": _hex(alpha),
        "degrees_of_freedom": degrees_of_freedom,
        "diagnostic_boundary_pass": cr1_pass,
        "evaluable": evaluable,
        "boundary_normalized_internal_estimate_binary64_hex": _hex(normalized_estimate),
        "boundary_normalized_manuscript_estimate_binary64_hex": _hex(-normalized_estimate),
        "boundary_normalized_mean_excess_binary64_hex": _hex(restricted_mean),
        "boundary_numerical_normalization_applied": bool(np.any(numerically_adjusted_mask)),
        "internal_comparator_minus_candidate_estimate_binary64_hex": _hex(raw_estimate),
        "internal_lower_one_sided_confidence_bound_binary64_hex": (
            None if lower_bound is None else _hex(lower_bound)
        ),
        "internal_lower_one_sided_confidence_bound_excess_binary64_hex": (
            None if lower_excess is None else _hex(lower_excess)
        ),
        "internal_positive_minimum_brier_reduction_binary64_hex": _hex(minimum_brier_reduction),
        "manuscript_candidate_minus_comparator_estimate_binary64_hex": _hex(-raw_estimate),
        "manuscript_negative_minimum_brier_reduction_binary64_hex": _hex(-minimum_brier_reduction),
        "manuscript_upper_one_sided_confidence_bound_binary64_hex": (
            None if lower_bound is None else _hex(-lower_bound)
        ),
        "observed_t_statistic": _display_extended_t(observed_t),
        "one_sided_p_value_binary64_hex": (None if cr1_p_value is None else _hex(cr1_p_value)),
        "reference_critical_value_binary64_hex": None if critical is None else _hex(critical),
        "restricted_score_numerical_zero_tolerance_binary64_hex": _hex(
            restricted_score_zero_tolerance
        ),
        "all_restricted_scores_within_numerical_boundary_band": (
            all_restricted_scores_within_numerical_boundary_band
        ),
        "restricted_score_numerical_boundary_ambiguous_count": int(
            np.count_nonzero(numerical_boundary_ambiguous_mask)
        ),
        "restricted_score_numerically_zeroed_count": int(
            np.count_nonzero(numerically_adjusted_mask)
        ),
        "standard_error_binary64_hex": _hex(standard_error),
        "status": (
            "EVALUABLE_DIAGNOSTIC_ONLY"
            if evaluable
            else (
                "NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT_UNMET"
                if not adequate_count
                else "NOT_EVALUABLE_ZERO_EMPIRICAL_STANDARD_ERROR"
            )
        ),
    }
    cr2 = {
        **cr1,
        "algebraically_identical_to_cr1": True,
        "identity_scope": "ONE_EQUAL_ROW_PER_PARENT_CLUSTER_INTERCEPT_ONLY_WORKING_INDEPENDENCE",
        "satterthwaite_degrees_of_freedom": degrees_of_freedom,
    }

    all_restricted_scores_zero = bool(np.all(restricted_scores == 0.0))
    wcr_evaluable = adequate_count and not all_restricted_scores_zero
    wcr_observed_t = (
        observed_t
        if n_clusters < 2
        else float(_bootstrap_t_statistics(restricted_scores[None, :])[0])
    )
    if wcr_evaluable:
        exact = n_clusters <= exact_rademacher_max_clusters
        if not exact and n_clusters * monte_carlo_draws > _MAX_BOOTSTRAP_TRANSFORMED_ELEMENTS:
            raise FH1FiniteClusterInferenceError(
                "requested Monte Carlo bootstrap workload exceeds the transformed-element cap"
            )
        bootstrap_mode: BootstrapExecutionMode = (
            "EXACT_RADEMACHER_ENUMERATION" if exact else "CORRECTED_MONTE_CARLO_RADEMACHER"
        )
        exceedances, realized_draws = _rademacher_exceedance_count(
            restricted_scores,
            observed_t=wcr_observed_t,
            exact=exact,
            draws=monte_carlo_draws,
            seed=monte_carlo_seed,
        )
        if exact:
            if exceedances < 1:
                raise FH1FiniteClusterInferenceError(
                    "exact Rademacher support omitted its observed all-positive sign vector"
                )
            bootstrap_p_value = exceedances / realized_draws
            correction = "EXACT_SUPPORT_PROPORTION_NO_MONTE_CARLO_CORRECTION"
            monte_carlo_standard_error = None
            monte_carlo_standard_error_estimator = "NOT_APPLICABLE_EXACT_ENUMERATION"
            monte_carlo_interval_lower = None
            monte_carlo_interval_upper = None
            monte_carlo_interval_method = "NOT_APPLICABLE_EXACT_ENUMERATION"
        else:
            bootstrap_p_value = (1 + exceedances) / (realized_draws + 1)
            correction = "ONE_PLUS_EXCEEDANCES_OVER_DRAWS_PLUS_ONE"
            smoothed_fraction = (exceedances + 1) / (realized_draws + 2)
            monte_carlo_standard_error = math.sqrt(
                smoothed_fraction * (1.0 - smoothed_fraction) / (realized_draws + 2)
            )
            monte_carlo_standard_error_estimator = "ADD_ONE_SMOOTHED_BINOMIAL_STANDARD_ERROR"
            monte_carlo_interval_lower, monte_carlo_interval_upper = _clopper_pearson_interval(
                exceedances,
                realized_draws,
                confidence_level=monte_carlo_uncertainty_confidence_level,
            )
            monte_carlo_interval_method = (
                "EQUAL_TAIL_CLOPPER_PEARSON_EXCEEDANCE_PROBABILITY_INTERVAL"
            )
        wcr_pass = bool(reliability_eligible and bootstrap_p_value < alpha)
        wcr_status = "EVALUABLE_DIAGNOSTIC_ONLY"
    else:
        bootstrap_mode = (
            "EXACT_RADEMACHER_ENUMERATION"
            if n_clusters <= exact_rademacher_max_clusters
            else "CORRECTED_MONTE_CARLO_RADEMACHER"
        )
        exceedances = None
        realized_draws = 0
        bootstrap_p_value = None
        correction = "NOT_APPLIED_NON_EVALUABLE"
        monte_carlo_standard_error = None
        monte_carlo_standard_error_estimator = "NOT_APPLICABLE_NON_EVALUABLE"
        monte_carlo_interval_lower = None
        monte_carlo_interval_upper = None
        monte_carlo_interval_method = "NOT_APPLICABLE_NON_EVALUABLE"
        wcr_pass = False
        wcr_status = (
            "NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT_UNMET"
            if not adequate_count
            else "NOT_EVALUABLE_ALL_RESTRICTED_SCORES_ZERO"
        )

    reference_grid_floor = (
        1.0 / (1 << n_clusters)
        if bootstrap_mode == "EXACT_RADEMACHER_ENUMERATION"
        else 1.0 / (monte_carlo_draws + 1)
    )

    wcr_c = {
        "alpha_binary64_hex": _hex(alpha),
        "all_restricted_scores_zero": all_restricted_scores_zero,
        "bootstrap_execution_mode": bootstrap_mode,
        "bootstrap_exceedance_count": exceedances,
        "bootstrap_realized_draw_count": realized_draws,
        "bootstrap_weight_distribution": BOOTSTRAP_WEIGHT_DISTRIBUTION,
        "confidence_bound": None,
        "confidence_bound_inversion_implemented": False,
        "diagnostic_boundary_pass": wcr_pass,
        "evaluable": wcr_evaluable,
        "data_conditional_minimum_attainable_p_value_computed": False,
        "monte_carlo_correction": correction,
        "monte_carlo_exceedance_probability_interval_confidence_level_binary64_hex": (
            _hex(monte_carlo_uncertainty_confidence_level)
            if monte_carlo_interval_lower is not None
            else None
        ),
        "monte_carlo_exceedance_probability_interval_lower_binary64_hex": (
            None if monte_carlo_interval_lower is None else _hex(monte_carlo_interval_lower)
        ),
        "monte_carlo_exceedance_probability_interval_method": monte_carlo_interval_method,
        "monte_carlo_exceedance_probability_interval_upper_binary64_hex": (
            None if monte_carlo_interval_upper is None else _hex(monte_carlo_interval_upper)
        ),
        "monte_carlo_seed": monte_carlo_seed,
        "monte_carlo_standard_error_binary64_hex": (
            None if monte_carlo_standard_error is None else _hex(monte_carlo_standard_error)
        ),
        "monte_carlo_standard_error_estimator": monte_carlo_standard_error_estimator,
        "observed_t_statistic": _display_extended_t(wcr_observed_t),
        "one_sided_p_value_binary64_hex": (
            None if bootstrap_p_value is None else _hex(bootstrap_p_value)
        ),
        "requested_monte_carlo_draw_count": monte_carlo_draws,
        "restricted_score_numerical_zero_tolerance_binary64_hex": _hex(
            restricted_score_zero_tolerance
        ),
        "all_restricted_scores_within_numerical_boundary_band": (
            all_restricted_scores_within_numerical_boundary_band
        ),
        "restricted_score_numerical_boundary_ambiguous_count": int(
            np.count_nonzero(numerical_boundary_ambiguous_mask)
        ),
        "restricted_score_numerically_zeroed_count": int(
            np.count_nonzero(numerically_adjusted_mask)
        ),
        "reference_grid_floor_below_alpha": reference_grid_floor < alpha,
        "reference_grid_floor_binary64_hex": _hex(reference_grid_floor),
        "reference_grid_floor_kind": (
            "THEORETICAL_RADEMACHER_SUPPORT_FLOOR_IGNORING_TIES"
            if bootstrap_mode == "EXACT_RADEMACHER_ENUMERATION"
            else "CORRECTED_MONTE_CARLO_REPORTED_P_VALUE_GRID_FLOOR"
        ),
        "status": wcr_status,
        "test_direction": "RIGHT_TAIL_MEAN_IMPROVEMENT_ABOVE_FIXED_BOUNDARY",
    }
    wcr_s = {
        **wcr_c,
        "algebraically_identical_to_wcr_c": True,
        "identity_scope": "SOLE_INTERCEPT_FIXED_UNDER_NULL_NO_RESTRICTED_NUISANCE_PARAMETERS",
        "transformed_restricted_scores_equal_classical_restricted_scores": True,
    }

    centered_at_boundary = restricted_scores
    positive = int(np.count_nonzero(centered_at_boundary > 0.0))
    negative = int(np.count_nonzero(centered_at_boundary < 0.0))
    ties = n_clusters - positive - negative
    non_tied = positive + negative
    sign_p_value = (
        None
        if non_tied == 0
        else float(stats.binomtest(positive, non_tied, p=0.5, alternative="greater").pvalue)
    )
    sign_evaluable = adequate_count and non_tied > 0
    sign_test = {
        "alpha_binary64_hex": _hex(alpha),
        "diagnostic_boundary_pass": bool(
            sign_evaluable
            and reliability_eligible
            and sign_p_value is not None
            and sign_p_value < alpha
        ),
        "evaluable": sign_evaluable,
        "mean_improvement_estimand_compatible": False,
        "negative_count": negative,
        "non_tied_count": non_tied,
        "one_sided_p_value_binary64_hex": (None if sign_p_value is None else _hex(sign_p_value)),
        "positive_count": positive,
        "restricted_score_numerical_zero_tolerance_binary64_hex": _hex(
            restricted_score_zero_tolerance
        ),
        "all_restricted_scores_within_numerical_boundary_band": (
            all_restricted_scores_within_numerical_boundary_band
        ),
        "restricted_score_numerical_boundary_ambiguous_count": int(
            np.count_nonzero(numerical_boundary_ambiguous_mask)
        ),
        "restricted_score_numerically_zeroed_count": int(
            np.count_nonzero(numerically_adjusted_mask)
        ),
        "sensitivity_estimand": "PROBABILITY_IMPROVEMENT_EXCEEDS_BOUNDARY_AMONG_NON_TIES",
        "status": (
            "SENSITIVITY_ONLY_DIFFERENT_ESTIMAND"
            if sign_evaluable
            else (
                "NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT_UNMET"
                if not adequate_count
                else "NOT_EVALUABLE_ALL_VALUES_TIED_AT_BOUNDARY"
            )
        ),
        "tie_count": ties,
    }

    return {
        "cr1_student_t": cr1,
        "cr2_working_independence": cr2,
        "restricted_wild_cluster_bootstrap_classical": wcr_c,
        "restricted_wild_cluster_bootstrap_score_transformed": wcr_s,
        "sign_test_sensitivity": sign_test,
    }


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1FiniteClusterInferenceCandidatesV01(_FactoryArtifact):
    """Factory-issued candidate-method comparison bound to exact F-H1 v0.2 evidence."""

    __slots__ = (
        "_analysis_plan_record_raw",
        "_attachment_snapshot",
        "_canonical_bytes",
        "_digest",
        "_evidence",
        "_inference_compute_environment_record_raw",
        "_inference_source_record_raw",
        "_parameters",
        "_provenance",
    )

    @property
    def artifact_sha256(self) -> str:
        _validated_artifact_payload(self)
        return self._digest

    @property
    def method_results(self) -> dict[str, Any]:
        payload = _validated_artifact_payload(self)
        return json.loads(json.dumps(payload["method_results"]))

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_artifact_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    @property
    def confirmatory_inference_authorized(self) -> bool:
        _validated_artifact_payload(self)
        return False

    def canonical_json_bytes(self) -> bytes:
        _validated_artifact_payload(self)
        return bytes(self._canonical_bytes)


_PROVENANCE = object()
_ATTACHMENT_SNAPSHOT_PROVENANCE = object()


@dataclass(frozen=True, slots=True)
class _FactoryAttachmentSnapshot:
    evidence: FH1ParentClusterBrierEvidenceV02
    parameters: tuple[float | int, ...]
    analysis_plan_record_raw: bytes
    inference_source_record_raw: bytes
    inference_compute_environment_record_raw: bytes
    provenance: object


@dataclass(frozen=True, slots=True)
class _NormalizedInferenceRequest:
    minimum_brier_reduction: float
    alpha: float
    minimum_parent_clusters: int
    maximum_candidate_failure_rate: float
    exact_rademacher_max_clusters: int
    monte_carlo_draws: int
    monte_carlo_seed: int
    analysis_plan_record_raw: bytes
    inference_source_record_raw: bytes
    inference_compute_environment_record_raw: bytes

    @property
    def parameters(self) -> tuple[float | int, ...]:
        return (
            self.minimum_brier_reduction,
            self.alpha,
            self.minimum_parent_clusters,
            self.maximum_candidate_failure_rate,
            self.exact_rademacher_max_clusters,
            self.monte_carlo_draws,
            self.monte_carlo_seed,
        )


def _artifact_payload(artifact: object) -> dict[str, Any]:
    if type(artifact) is not FH1FiniteClusterInferenceCandidatesV01:
        raise TypeError("artifact must have exact type FH1FiniteClusterInferenceCandidatesV01")
    try:
        raw = artifact._canonical_bytes  # type: ignore[attr-defined]
        provenance = artifact._provenance  # type: ignore[attr-defined]
        digest = artifact._digest  # type: ignore[attr-defined]
    except AttributeError as exc:
        raise FH1FiniteClusterInferenceError("artifact is not factory issued") from exc
    if type(raw) is not bytes or not raw or len(raw) > _MAX_RECORD_BYTES:
        raise FH1FiniteClusterInferenceError("artifact canonical bytes are invalid")
    if provenance is not _PROVENANCE:
        raise FH1FiniteClusterInferenceError("artifact factory provenance is invalid")
    _digest(digest, name="artifact digest")
    if digest != _sha256(raw):
        raise FH1FiniteClusterInferenceError("artifact digest differs from canonical bytes")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1FiniteClusterInferenceError("artifact is not valid UTF-8 JSON") from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw:
        raise FH1FiniteClusterInferenceError("artifact bytes are not canonical JSON")
    return payload


_TOP_LEVEL_KEYS: Final = {
    "analysis_rows",
    "authority",
    "computation",
    "data_access",
    "estimand_and_hypothesis",
    "identity",
    "method_identity_audit",
    "method_results",
    "purpose",
    "reason_codes",
    "reliability",
    "schema_version",
    "status",
    "unit_accounting",
}


def _validated_artifact_payload(
    artifact: FH1FiniteClusterInferenceCandidatesV01,
    *,
    replay_dependencies: bool = False,
) -> dict[str, Any]:
    payload = _artifact_payload(artifact)
    _exact_keys(payload, set(_TOP_LEVEL_KEYS), name="F-H1 finite-cluster artifact")
    if payload["schema_version"] != SCHEMA_VERSION:
        raise FH1FiniteClusterInferenceError("unsupported finite-cluster schema")
    if payload["purpose"] != ARTIFACT_PURPOSE or payload["status"] != ARTIFACT_STATUS:
        raise FH1FiniteClusterInferenceError("finite-cluster purpose or status drifted")
    if payload["authority"] != _AUTHORITY:
        raise FH1FiniteClusterInferenceError("finite-cluster authority flags drifted")
    if payload["reason_codes"] != list(_REASON_CODES):
        raise FH1FiniteClusterInferenceError("finite-cluster reason codes drifted")

    identity = _exact_keys(
        payload["identity"],
        {
            "analysis_plan_record_sha256",
            "analysis_plan_timing_and_semantics_externally_verified",
            "fh1_parent_cluster_brier_evidence_sha256",
            "inference_compute_environment_record_sha256",
            "inference_source_record_sha256",
            "inference_source_semantics_externally_verified",
            "source_evidence_lineage",
        },
        name="finite-cluster identity",
    )
    for field in (
        "analysis_plan_record_sha256",
        "fh1_parent_cluster_brier_evidence_sha256",
        "inference_compute_environment_record_sha256",
        "inference_source_record_sha256",
    ):
        _digest(identity[field], name=field)
    if (
        identity["analysis_plan_timing_and_semantics_externally_verified"] is not False
        or identity["inference_source_semantics_externally_verified"] is not False
    ):
        raise FH1FiniteClusterInferenceError(
            "caller-supplied plan or source bytes cannot self-verify external semantics"
        )
    if type(identity["source_evidence_lineage"]) is not dict:
        raise FH1FiniteClusterInferenceError("source evidence lineage must be an exact object")
    for field, value in identity["source_evidence_lineage"].items():
        _identifier(field, name="source lineage field")
        _digest(value, name=f"source lineage {field}")

    rows = payload["analysis_rows"]
    if type(rows) is not list or not rows or len(rows) > _MAX_PARENT_CLUSTERS:
        raise FH1FiniteClusterInferenceError("analysis rows must be non-empty and bounded")
    if rows != sorted(rows, key=lambda row: row["parent_event_cluster_id"]):
        raise FH1FiniteClusterInferenceError("analysis rows are not canonical")
    cluster_ids: list[str] = []
    for row in rows:
        _exact_keys(
            row,
            {
                "candidate_brier_binary64_hex",
                "city_id",
                "comparator_brier_binary64_hex",
                "improvement_comparator_minus_candidate_binary64_hex",
                "manuscript_candidate_minus_comparator_brier_binary64_hex",
                "parent_event_cluster_id",
            },
            name="finite-cluster analysis row",
        )
        cluster_ids.append(_identifier(row["parent_event_cluster_id"], name="parent cluster id"))
        _identifier(row["city_id"], name="city id")
        candidate = _finite_hex(row["candidate_brier_binary64_hex"], name="candidate Brier")
        comparator = _finite_hex(row["comparator_brier_binary64_hex"], name="comparator Brier")
        improvement = _finite_hex(
            row["improvement_comparator_minus_candidate_binary64_hex"],
            name="Brier improvement",
        )
        manuscript_difference = _finite_hex(
            row["manuscript_candidate_minus_comparator_brier_binary64_hex"],
            name="manuscript Brier difference",
        )
        if not 0.0 <= candidate <= 1.0 or not 0.0 <= comparator <= 1.0:
            raise FH1FiniteClusterInferenceError("Brier scores must lie in [0, 1]")
        if (
            row["improvement_comparator_minus_candidate_binary64_hex"]
            != _hex(comparator - candidate)
            or improvement != comparator - candidate
            or row["manuscript_candidate_minus_comparator_brier_binary64_hex"]
            != _hex(candidate - comparator)
            or manuscript_difference != candidate - comparator
            or _hex(improvement) != _hex(-manuscript_difference)
        ):
            raise FH1FiniteClusterInferenceError("analysis-row improvement arithmetic drifted")
    if len(set(cluster_ids)) != len(cluster_ids):
        raise FH1FiniteClusterInferenceError("analysis rows contain duplicate parent clusters")

    accounting = _exact_keys(
        payload["unit_accounting"],
        {
            "admitted_event_count",
            "algorithmic_repeat_count",
            "city_count_observed",
            "degrees_of_freedom_reference",
            "inference_cluster_count",
            "inference_unit",
            "minimum_required_parent_event_cluster_count",
            "observational_parent_event_cluster_count",
            "observational_unit",
            "parent_clusters_are_scientific_sample_size",
            "repeats_are_scientific_sample_size",
        },
        name="finite-cluster unit accounting",
    )
    n_clusters = _exact_int(
        accounting["observational_parent_event_cluster_count"],
        name="observational parent cluster count",
        minimum=1,
        maximum=_MAX_PARENT_CLUSTERS,
    )
    if (
        n_clusters != len(rows)
        or accounting["inference_cluster_count"] != n_clusters
        or accounting["degrees_of_freedom_reference"] != n_clusters - 1
        or accounting["observational_unit"] != "PARENT_EVENT_CLUSTER"
        or accounting["inference_unit"] != "PARENT_EVENT_CLUSTER"
        or accounting["parent_clusters_are_scientific_sample_size"] is not True
        or accounting["repeats_are_scientific_sample_size"] is not False
    ):
        raise FH1FiniteClusterInferenceError("finite-cluster unit accounting drifted")
    for field in ("admitted_event_count", "algorithmic_repeat_count", "city_count_observed"):
        _exact_int(accounting[field], name=field, minimum=1, maximum=_MAX_PARENT_CLUSTERS)
    _exact_int(
        accounting["minimum_required_parent_event_cluster_count"],
        name="minimum required parent event cluster count",
        minimum=2,
        maximum=_MAX_PARENT_CLUSTERS,
    )

    estimand = _exact_keys(
        payload["estimand_and_hypothesis"],
        {
            "alternative",
            "candidate_minus_comparator_direction_of_benefit",
            "city_population_estimand_claimed",
            "equal_parent_cluster_weighting",
            "improvement_direction_of_benefit",
            "improvement_scale",
            "minimum_brier_reduction_binary64_hex",
            "null",
            "hypothesis_scope",
            "inference_target_population",
            "inference_target_population_resolved",
            "observed_estimator",
        },
        name="finite-cluster estimand",
    )
    _finite_hex(estimand["minimum_brier_reduction_binary64_hex"], name="minimum Brier reduction")
    if estimand != {
        **estimand,
        "alternative": "MEAN_IMPROVEMENT_GREATER_THAN_MINIMUM_BRIER_REDUCTION",
        "candidate_minus_comparator_direction_of_benefit": "NEGATIVE",
        "city_population_estimand_claimed": False,
        "equal_parent_cluster_weighting": True,
        "improvement_direction_of_benefit": "POSITIVE",
        "improvement_scale": "COMPARATOR_BRIER_MINUS_CANDIDATE_BRIER",
        "null": "MEAN_IMPROVEMENT_LESS_THAN_OR_EQUAL_TO_MINIMUM_BRIER_REDUCTION",
        "hypothesis_scope": "CANDIDATE_WORKING_HYPOTHESIS_NOT_AUTHORIZED",
        "inference_target_population": "UNRESOLVED_REQUIRES_PROSPECTIVE_SAMPLING_FRAME",
        "inference_target_population_resolved": False,
        "observed_estimator": "EQUAL_WEIGHT_MEAN_ACROSS_OBSERVED_PARENT_EVENT_CLUSTERS",
    }:
        raise FH1FiniteClusterInferenceError("finite-cluster estimand semantics drifted")

    reliability = _exact_keys(
        payload["reliability"],
        {
            "maximum_candidate_failure_rate_binary64_hex",
            "observed_candidate_failure_rate_binary64_hex",
            "observed_comparator_failure_rate_binary64_hex",
            "observed_joint_failure_rate_binary64_hex",
            "reliability_eligible",
        },
        name="finite-cluster reliability",
    )
    reliability_values = {
        field: _finite_hex(reliability[field], name=field)
        for field in reliability
        if field.endswith("binary64_hex")
    }
    if any(not 0.0 <= value <= 1.0 for value in reliability_values.values()):
        raise FH1FiniteClusterInferenceError("failure rates must lie in [0, 1]")
    if reliability["reliability_eligible"] is not (
        reliability_values["observed_candidate_failure_rate_binary64_hex"]
        <= reliability_values["maximum_candidate_failure_rate_binary64_hex"]
    ):
        raise FH1FiniteClusterInferenceError("reliability eligibility arithmetic drifted")

    computation = _exact_keys(
        payload["computation"],
        {
            "bootstrap_chunk_algorithm",
            "bootstrap_chunk_row_count",
            "bootstrap_rng_algorithm",
            "bootstrap_weight_stream_mapping",
            "bootstrap_working_memory_cap_bytes",
            "cross_machine_bootstrap_replicate_pooling_allowed",
            "exact_rademacher_max_clusters",
            "inference_runtime_environment",
            "maximum_bootstrap_transformed_elements",
            "monte_carlo_alpha_grid_aligned",
            "monte_carlo_draw_count",
            "monte_carlo_seed",
            "restricted_score_numerical_zero_policy",
            "restricted_score_zero_epsilon_multiplier",
        },
        name="finite-cluster computation",
    )
    if (
        computation["bootstrap_rng_algorithm"] != RNG_ALGORITHM
        or computation["bootstrap_chunk_algorithm"] != BOOTSTRAP_CHUNK_ALGORITHM
        or computation["bootstrap_weight_stream_mapping"] != BOOTSTRAP_WEIGHT_STREAM_MAPPING
        or computation["bootstrap_working_memory_cap_bytes"] != _MAX_BOOTSTRAP_WORK_BYTES
        or computation["maximum_bootstrap_transformed_elements"]
        != _MAX_BOOTSTRAP_TRANSFORMED_ELEMENTS
        or computation["cross_machine_bootstrap_replicate_pooling_allowed"] is not False
        or computation["monte_carlo_alpha_grid_aligned"] is not True
        or computation["restricted_score_numerical_zero_policy"]
        != RESTRICTED_SCORE_NUMERICAL_ZERO_POLICY
        or computation["restricted_score_zero_epsilon_multiplier"]
        != _RESTRICTED_SCORE_ZERO_EPSILON_MULTIPLIER
        or type(computation["inference_runtime_environment"]) is not dict
    ):
        raise FH1FiniteClusterInferenceError("finite-cluster computation semantics drifted")
    if computation["bootstrap_chunk_row_count"] != _bootstrap_chunk_rows(n_clusters):
        raise FH1FiniteClusterInferenceError("finite-cluster bootstrap chunk schedule drifted")
    _exact_int(
        computation["exact_rademacher_max_clusters"],
        name="exact Rademacher maximum clusters",
        minimum=1,
        maximum=_MAX_EXACT_ENUMERATION_CLUSTERS,
    )
    _exact_int(
        computation["monte_carlo_draw_count"],
        name="Monte Carlo draw count",
        minimum=999,
        maximum=_MAX_BOOTSTRAP_DRAWS,
    )
    _exact_int(
        computation["monte_carlo_seed"],
        name="Monte Carlo seed",
        minimum=0,
        maximum=2**63 - 1,
    )

    method_identity = _exact_keys(
        payload["method_identity_audit"],
        {
            "cr2_equals_cr1",
            "four_labels_are_four_independent_robustness_results",
            "restricted_model_nuisance_parameter_count",
            "wcr_s_equals_wcr_c",
        },
        name="finite-cluster method identity audit",
    )
    if method_identity != {
        "cr2_equals_cr1": True,
        "four_labels_are_four_independent_robustness_results": False,
        "restricted_model_nuisance_parameter_count": 0,
        "wcr_s_equals_wcr_c": True,
    }:
        raise FH1FiniteClusterInferenceError("finite-cluster method identities drifted")
    if type(payload["method_results"]) is not dict or set(payload["method_results"]) != {
        "cr1_student_t",
        "cr2_working_independence",
        "restricted_wild_cluster_bootstrap_classical",
        "restricted_wild_cluster_bootstrap_score_transformed",
        "sign_test_sensitivity",
    }:
        raise FH1FiniteClusterInferenceError("finite-cluster method results drifted")
    if payload["method_results"]["cr2_working_independence"] != {
        **payload["method_results"]["cr1_student_t"],
        "algebraically_identical_to_cr1": True,
        "identity_scope": "ONE_EQUAL_ROW_PER_PARENT_CLUSTER_INTERCEPT_ONLY_WORKING_INDEPENDENCE",
        "satterthwaite_degrees_of_freedom": n_clusters - 1,
    }:
        raise FH1FiniteClusterInferenceError("CR2 identity to CR1 drifted")
    if payload["method_results"]["restricted_wild_cluster_bootstrap_score_transformed"] != {
        **payload["method_results"]["restricted_wild_cluster_bootstrap_classical"],
        "algebraically_identical_to_wcr_c": True,
        "identity_scope": "SOLE_INTERCEPT_FIXED_UNDER_NULL_NO_RESTRICTED_NUISANCE_PARAMETERS",
        "transformed_restricted_scores_equal_classical_restricted_scores": True,
    }:
        raise FH1FiniteClusterInferenceError("WCR-S identity to WCR-C drifted")
    if payload["data_access"] != {
        "design_blind_method_selection_allowed": False,
        "method_validation_role": "NONE_OBSERVED_EVIDENCE_CANNOT_VALIDATE_METHOD_CHOICE",
        "source_evidence_contains_scored_endpoint_outcomes": True,
    }:
        raise FH1FiniteClusterInferenceError("finite-cluster data-access semantics drifted")
    if replay_dependencies:
        try:
            evidence = artifact._evidence
            parameters = artifact._parameters
            analysis_raw = artifact._analysis_plan_record_raw
            source_raw = artifact._inference_source_record_raw
            environment_raw = artifact._inference_compute_environment_record_raw
        except AttributeError as exc:
            raise FH1FiniteClusterInferenceError(
                "finite-cluster artifact lacks factory-bound replay inputs"
            ) from exc
        if type(parameters) is not tuple or len(parameters) != 7:
            raise FH1FiniteClusterInferenceError(
                "finite-cluster artifact replay parameters drifted"
            )
        regenerated = _build_artifact(
            evidence,
            minimum_brier_reduction=parameters[0],
            alpha=parameters[1],
            minimum_parent_clusters=parameters[2],
            maximum_candidate_failure_rate=parameters[3],
            exact_rademacher_max_clusters=parameters[4],
            monte_carlo_draws=parameters[5],
            monte_carlo_seed=parameters[6],
            analysis_plan_record_raw=analysis_raw,
            inference_source_record_raw=source_raw,
            inference_compute_environment_record_raw=environment_raw,
        )
        if artifact._canonical_bytes != regenerated._canonical_bytes:
            raise FH1FiniteClusterInferenceError(
                "finite-cluster artifact differs from factory-bound deterministic replay"
            )
        if artifact._digest != regenerated._digest:
            raise FH1FiniteClusterInferenceError(
                "finite-cluster artifact digest differs from factory-bound deterministic replay"
            )
    return payload


def _normalize_inference_request(
    *,
    minimum_brier_reduction: float,
    alpha: float,
    minimum_parent_clusters: int,
    maximum_candidate_failure_rate: float,
    exact_rademacher_max_clusters: int,
    monte_carlo_draws: int,
    monte_carlo_seed: int,
    analysis_plan_record_raw: bytes,
    inference_source_record_raw: bytes,
    inference_compute_environment_record_raw: bytes,
) -> _NormalizedInferenceRequest:
    minimum_brier_reduction = _exact_float(
        minimum_brier_reduction,
        name="minimum_brier_reduction",
        minimum=0.0,
        maximum=1.0,
        maximum_open=True,
    )
    alpha = _exact_float(
        alpha, name="alpha", minimum=0.0, maximum=0.5, minimum_open=True, maximum_open=True
    )
    minimum_parent_clusters = _exact_int(
        minimum_parent_clusters,
        name="minimum_parent_clusters",
        minimum=2,
        maximum=_MAX_PARENT_CLUSTERS,
    )
    maximum_candidate_failure_rate = _exact_float(
        maximum_candidate_failure_rate,
        name="maximum_candidate_failure_rate",
        minimum=0.0,
        maximum=1.0,
        maximum_open=True,
    )
    exact_rademacher_max_clusters = _exact_int(
        exact_rademacher_max_clusters,
        name="exact_rademacher_max_clusters",
        minimum=1,
        maximum=_MAX_EXACT_ENUMERATION_CLUSTERS,
    )
    monte_carlo_draws = _exact_int(
        monte_carlo_draws,
        name="monte_carlo_draws",
        minimum=999,
        maximum=_MAX_BOOTSTRAP_DRAWS,
    )
    monte_carlo_seed = _exact_int(
        monte_carlo_seed,
        name="monte_carlo_seed",
        minimum=0,
        maximum=2**63 - 1,
    )
    alpha_grid_position = alpha * (monte_carlo_draws + 1)
    if not math.isclose(
        alpha_grid_position,
        round(alpha_grid_position),
        rel_tol=0.0,
        abs_tol=1e-12,
    ):
        raise FH1FiniteClusterInferenceError(
            "alpha times Monte Carlo draws plus one must be an integer"
        )
    analysis_raw = _canonical_json_object_record_bytes(
        analysis_plan_record_raw, name="analysis_plan_record_raw"
    )
    source_raw = _exact_record_bytes(
        inference_source_record_raw, name="inference_source_record_raw"
    )
    inference_environment_raw = _canonical_json_object_record_bytes(
        inference_compute_environment_record_raw,
        name="inference_compute_environment_record_raw",
    )
    return _NormalizedInferenceRequest(
        minimum_brier_reduction=minimum_brier_reduction,
        alpha=alpha,
        minimum_parent_clusters=minimum_parent_clusters,
        maximum_candidate_failure_rate=maximum_candidate_failure_rate,
        exact_rademacher_max_clusters=exact_rademacher_max_clusters,
        monte_carlo_draws=monte_carlo_draws,
        monte_carlo_seed=monte_carlo_seed,
        analysis_plan_record_raw=analysis_raw,
        inference_source_record_raw=source_raw,
        inference_compute_environment_record_raw=inference_environment_raw,
    )


def _build_artifact(
    evidence: FH1ParentClusterBrierEvidenceV02,
    *,
    minimum_brier_reduction: float,
    alpha: float,
    minimum_parent_clusters: int,
    maximum_candidate_failure_rate: float,
    exact_rademacher_max_clusters: int,
    monte_carlo_draws: int,
    monte_carlo_seed: int,
    analysis_plan_record_raw: bytes,
    inference_source_record_raw: bytes,
    inference_compute_environment_record_raw: bytes,
) -> FH1FiniteClusterInferenceCandidatesV01:
    request = _normalize_inference_request(
        minimum_brier_reduction=minimum_brier_reduction,
        alpha=alpha,
        minimum_parent_clusters=minimum_parent_clusters,
        maximum_candidate_failure_rate=maximum_candidate_failure_rate,
        exact_rademacher_max_clusters=exact_rademacher_max_clusters,
        monte_carlo_draws=monte_carlo_draws,
        monte_carlo_seed=monte_carlo_seed,
        analysis_plan_record_raw=analysis_plan_record_raw,
        inference_source_record_raw=inference_source_record_raw,
        inference_compute_environment_record_raw=inference_compute_environment_record_raw,
    )
    (
        minimum_brier_reduction,
        alpha,
        minimum_parent_clusters,
        maximum_candidate_failure_rate,
        exact_rademacher_max_clusters,
        monte_carlo_draws,
        monte_carlo_seed,
    ) = request.parameters
    analysis_raw = request.analysis_plan_record_raw
    source_raw = request.inference_source_record_raw
    inference_environment_raw = request.inference_compute_environment_record_raw
    evidence_payload, evidence_raw = _decoded_evidence(evidence)
    source_rows = evidence_payload.get("cluster_rows")
    if type(source_rows) is not list or not source_rows:
        raise FH1FiniteClusterInferenceError("source evidence contains no parent-cluster rows")
    if len(source_rows) > _MAX_PARENT_CLUSTERS:
        raise FH1FiniteClusterInferenceError("source parent-cluster row count exceeds cap")
    analysis_rows: list[dict[str, Any]] = []
    improvements: list[float] = []
    for source_row in source_rows:
        candidate = float.fromhex(source_row["candidate_brier_binary64_hex"])
        comparator = float.fromhex(source_row["comparator_brier_binary64_hex"])
        manuscript_difference = float.fromhex(
            source_row["candidate_minus_comparator_brier_binary64_hex"]
        )
        improvement = comparator - candidate
        if _hex(manuscript_difference) != _hex(candidate - comparator) or _hex(improvement) != _hex(
            -manuscript_difference
        ):
            raise FH1FiniteClusterInferenceError(
                "source Brier row fails explicit dual-direction arithmetic"
            )
        improvements.append(improvement)
        analysis_rows.append(
            {
                "candidate_brier_binary64_hex": _hex(candidate),
                "city_id": source_row["city_id"],
                "comparator_brier_binary64_hex": _hex(comparator),
                "improvement_comparator_minus_candidate_binary64_hex": _hex(improvement),
                "manuscript_candidate_minus_comparator_brier_binary64_hex": _hex(
                    manuscript_difference
                ),
                "parent_event_cluster_id": source_row["parent_event_cluster_id"],
            }
        )
    analysis_rows.sort(key=lambda row: row["parent_event_cluster_id"])
    counts = evidence_payload["counts"]
    paired_attempts = counts["paired_attempt_count"]
    candidate_failure_rate = counts["candidate_failure_count"] / paired_attempts
    comparator_failure_rate = counts["comparator_failure_count"] / paired_attempts
    joint_failure_rate = counts["joint_failure_count"] / paired_attempts
    reliability_eligible = candidate_failure_rate <= maximum_candidate_failure_rate
    methods = _candidate_method_payload(
        np.asarray(improvements, dtype=np.float64),
        minimum_brier_reduction=minimum_brier_reduction,
        alpha=alpha,
        minimum_parent_clusters=minimum_parent_clusters,
        maximum_candidate_failure_rate=maximum_candidate_failure_rate,
        observed_candidate_failure_rate=candidate_failure_rate,
        exact_rademacher_max_clusters=exact_rademacher_max_clusters,
        monte_carlo_draws=monte_carlo_draws,
        monte_carlo_seed=monte_carlo_seed,
    )
    n_clusters = len(analysis_rows)
    payload = {
        "analysis_rows": analysis_rows,
        "authority": dict(_AUTHORITY),
        "computation": {
            "bootstrap_chunk_algorithm": BOOTSTRAP_CHUNK_ALGORITHM,
            "bootstrap_chunk_row_count": _bootstrap_chunk_rows(n_clusters),
            "bootstrap_rng_algorithm": RNG_ALGORITHM,
            "bootstrap_weight_stream_mapping": BOOTSTRAP_WEIGHT_STREAM_MAPPING,
            "bootstrap_working_memory_cap_bytes": _MAX_BOOTSTRAP_WORK_BYTES,
            "cross_machine_bootstrap_replicate_pooling_allowed": False,
            "exact_rademacher_max_clusters": exact_rademacher_max_clusters,
            "inference_runtime_environment": _runtime_environment(),
            "maximum_bootstrap_transformed_elements": _MAX_BOOTSTRAP_TRANSFORMED_ELEMENTS,
            "monte_carlo_alpha_grid_aligned": True,
            "monte_carlo_draw_count": monte_carlo_draws,
            "monte_carlo_seed": monte_carlo_seed,
            "restricted_score_numerical_zero_policy": (RESTRICTED_SCORE_NUMERICAL_ZERO_POLICY),
            "restricted_score_zero_epsilon_multiplier": (_RESTRICTED_SCORE_ZERO_EPSILON_MULTIPLIER),
        },
        "data_access": {
            "design_blind_method_selection_allowed": False,
            "method_validation_role": "NONE_OBSERVED_EVIDENCE_CANNOT_VALIDATE_METHOD_CHOICE",
            "source_evidence_contains_scored_endpoint_outcomes": True,
        },
        "estimand_and_hypothesis": {
            "alternative": "MEAN_IMPROVEMENT_GREATER_THAN_MINIMUM_BRIER_REDUCTION",
            "candidate_minus_comparator_direction_of_benefit": "NEGATIVE",
            "city_population_estimand_claimed": False,
            "equal_parent_cluster_weighting": True,
            "improvement_direction_of_benefit": "POSITIVE",
            "improvement_scale": "COMPARATOR_BRIER_MINUS_CANDIDATE_BRIER",
            "minimum_brier_reduction_binary64_hex": _hex(minimum_brier_reduction),
            "null": "MEAN_IMPROVEMENT_LESS_THAN_OR_EQUAL_TO_MINIMUM_BRIER_REDUCTION",
            "hypothesis_scope": "CANDIDATE_WORKING_HYPOTHESIS_NOT_AUTHORIZED",
            "inference_target_population": "UNRESOLVED_REQUIRES_PROSPECTIVE_SAMPLING_FRAME",
            "inference_target_population_resolved": False,
            "observed_estimator": "EQUAL_WEIGHT_MEAN_ACROSS_OBSERVED_PARENT_EVENT_CLUSTERS",
        },
        "identity": {
            "analysis_plan_record_sha256": _sha256(analysis_raw),
            "analysis_plan_timing_and_semantics_externally_verified": False,
            "fh1_parent_cluster_brier_evidence_sha256": _sha256(evidence_raw),
            "inference_compute_environment_record_sha256": _sha256(inference_environment_raw),
            "inference_source_record_sha256": _sha256(source_raw),
            "inference_source_semantics_externally_verified": False,
            "source_evidence_lineage": dict(evidence_payload["lineage"]),
        },
        "method_identity_audit": {
            "cr2_equals_cr1": True,
            "four_labels_are_four_independent_robustness_results": False,
            "restricted_model_nuisance_parameter_count": 0,
            "wcr_s_equals_wcr_c": True,
        },
        "method_results": methods,
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_REASON_CODES),
        "reliability": {
            "maximum_candidate_failure_rate_binary64_hex": _hex(maximum_candidate_failure_rate),
            "observed_candidate_failure_rate_binary64_hex": _hex(candidate_failure_rate),
            "observed_comparator_failure_rate_binary64_hex": _hex(comparator_failure_rate),
            "observed_joint_failure_rate_binary64_hex": _hex(joint_failure_rate),
            "reliability_eligible": reliability_eligible,
        },
        "schema_version": SCHEMA_VERSION,
        "status": ARTIFACT_STATUS,
        "unit_accounting": {
            "admitted_event_count": counts["admitted_event_count"],
            "algorithmic_repeat_count": counts["repeat_count"],
            "city_count_observed": len({row["city_id"] for row in analysis_rows}),
            "degrees_of_freedom_reference": n_clusters - 1,
            "inference_cluster_count": n_clusters,
            "inference_unit": "PARENT_EVENT_CLUSTER",
            "minimum_required_parent_event_cluster_count": minimum_parent_clusters,
            "observational_parent_event_cluster_count": n_clusters,
            "observational_unit": "PARENT_EVENT_CLUSTER",
            "parent_clusters_are_scientific_sample_size": True,
            "repeats_are_scientific_sample_size": False,
        },
    }
    raw = _canonical_bytes(payload)
    if len(raw) > _MAX_RECORD_BYTES:
        raise FH1FiniteClusterInferenceError("finite-cluster artifact exceeds byte cap")
    artifact = object.__new__(FH1FiniteClusterInferenceCandidatesV01)
    object.__setattr__(artifact, "_analysis_plan_record_raw", analysis_raw)
    object.__setattr__(artifact, "_canonical_bytes", raw)
    object.__setattr__(artifact, "_digest", _sha256(raw))
    object.__setattr__(artifact, "_evidence", evidence)
    object.__setattr__(
        artifact,
        "_inference_compute_environment_record_raw",
        inference_environment_raw,
    )
    object.__setattr__(artifact, "_inference_source_record_raw", source_raw)
    parameters = request.parameters
    object.__setattr__(artifact, "_parameters", parameters)
    object.__setattr__(
        artifact,
        "_attachment_snapshot",
        _FactoryAttachmentSnapshot(
            evidence=evidence,
            parameters=parameters,
            analysis_plan_record_raw=analysis_raw,
            inference_source_record_raw=source_raw,
            inference_compute_environment_record_raw=inference_environment_raw,
            provenance=_ATTACHMENT_SNAPSHOT_PROVENANCE,
        ),
    )
    object.__setattr__(artifact, "_provenance", _PROVENANCE)
    _validated_artifact_payload(artifact, replay_dependencies=False)
    return artifact


def evaluate_fh1_parent_cluster_inference_candidates_v01(
    evidence: FH1ParentClusterBrierEvidenceV02,
    *,
    minimum_brier_reduction: float,
    alpha: float,
    minimum_parent_clusters: int,
    maximum_candidate_failure_rate: float,
    exact_rademacher_max_clusters: int,
    monte_carlo_draws: int,
    monte_carlo_seed: int,
    analysis_plan_record_raw: bytes,
    inference_source_record_raw: bytes,
    inference_compute_environment_record_raw: bytes,
) -> FH1FiniteClusterInferenceCandidatesV01:
    """Evaluate non-authorizing candidate methods on exact F-H1 parent-cluster rows."""

    return _build_artifact(
        evidence,
        minimum_brier_reduction=minimum_brier_reduction,
        alpha=alpha,
        minimum_parent_clusters=minimum_parent_clusters,
        maximum_candidate_failure_rate=maximum_candidate_failure_rate,
        exact_rademacher_max_clusters=exact_rademacher_max_clusters,
        monte_carlo_draws=monte_carlo_draws,
        monte_carlo_seed=monte_carlo_seed,
        analysis_plan_record_raw=analysis_plan_record_raw,
        inference_source_record_raw=inference_source_record_raw,
        inference_compute_environment_record_raw=inference_compute_environment_record_raw,
    )


def validate_fh1_parent_cluster_inference_candidates_v01(
    artifact: FH1FiniteClusterInferenceCandidatesV01,
    *,
    evidence: FH1ParentClusterBrierEvidenceV02,
    minimum_brier_reduction: float,
    alpha: float,
    minimum_parent_clusters: int,
    maximum_candidate_failure_rate: float,
    exact_rademacher_max_clusters: int,
    monte_carlo_draws: int,
    monte_carlo_seed: int,
    analysis_plan_record_raw: bytes,
    inference_source_record_raw: bytes,
    inference_compute_environment_record_raw: bytes,
) -> bool:
    """Validate the caller boundary and the exact factory-bound replay attachments."""

    _validated_artifact_payload(artifact, replay_dependencies=False)
    try:
        attached_evidence = artifact._evidence
        attached_parameters = artifact._parameters
        attached_analysis_raw = artifact._analysis_plan_record_raw
        attached_source_raw = artifact._inference_source_record_raw
        attached_environment_raw = artifact._inference_compute_environment_record_raw
        snapshot = artifact._attachment_snapshot
    except AttributeError as exc:
        raise FH1FiniteClusterInferenceError(
            "finite-cluster artifact lacks factory-bound validation attachments"
        ) from exc
    if (
        type(snapshot) is not _FactoryAttachmentSnapshot
        or snapshot.provenance is not _ATTACHMENT_SNAPSHOT_PROVENANCE
        or attached_evidence is not snapshot.evidence
        or attached_parameters is not snapshot.parameters
        or attached_analysis_raw is not snapshot.analysis_plan_record_raw
        or attached_source_raw is not snapshot.inference_source_record_raw
        or attached_environment_raw is not snapshot.inference_compute_environment_record_raw
    ):
        raise FH1FiniteClusterInferenceError(
            "finite-cluster factory-bound attachment identity drifted"
        )
    if type(evidence) is not FH1ParentClusterBrierEvidenceV02:
        raise TypeError("evidence must have exact type FH1ParentClusterBrierEvidenceV02")
    if attached_evidence is not evidence:
        raise FH1FiniteClusterInferenceError(
            "caller evidence differs from the factory-bound deterministic replay input"
        )
    request = _normalize_inference_request(
        minimum_brier_reduction=minimum_brier_reduction,
        alpha=alpha,
        minimum_parent_clusters=minimum_parent_clusters,
        maximum_candidate_failure_rate=maximum_candidate_failure_rate,
        exact_rademacher_max_clusters=exact_rademacher_max_clusters,
        monte_carlo_draws=monte_carlo_draws,
        monte_carlo_seed=monte_carlo_seed,
        analysis_plan_record_raw=analysis_plan_record_raw,
        inference_source_record_raw=inference_source_record_raw,
        inference_compute_environment_record_raw=inference_compute_environment_record_raw,
    )
    if type(attached_parameters) is not tuple or attached_parameters != request.parameters:
        raise FH1FiniteClusterInferenceError(
            "caller parameters differ from the factory-bound deterministic replay input"
        )
    for name, attached, supplied in (
        (
            "analysis plan record",
            attached_analysis_raw,
            request.analysis_plan_record_raw,
        ),
        (
            "inference source record",
            attached_source_raw,
            request.inference_source_record_raw,
        ),
        (
            "inference compute-environment record",
            attached_environment_raw,
            request.inference_compute_environment_record_raw,
        ),
    ):
        if type(attached) is not bytes or attached != supplied:
            raise FH1FiniteClusterInferenceError(
                f"caller {name} differs from the factory-bound deterministic replay input"
            )
    _validated_artifact_payload(artifact, replay_dependencies=True)
    return True


__all__ = [
    "ARTIFACT_PURPOSE",
    "ARTIFACT_STATUS",
    "FH1FiniteClusterInferenceCandidatesV01",
    "FH1FiniteClusterInferenceError",
    "SCHEMA_VERSION",
    "evaluate_fh1_parent_cluster_inference_candidates_v01",
    "validate_fh1_parent_cluster_inference_candidates_v01",
]
