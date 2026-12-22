"""Zero-outcome finite-sample design laboratory for the draft F-H2 CRPS ratio.

This module evaluates the operating characteristics of the already implemented
equal-parent-event-cluster CRPS ratio diagnostic under explicitly supplied synthetic
scenarios.  It never reads study outcomes, selects a confirmatory method, freezes a
sample size, or authorizes a scientific claim.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal

import numpy as np
import scipy
from scipy import special, stats

from cascade_pinn.evaluation.paired_inference import (
    fh2_equal_parent_cluster_relative_crps_diagnostic,
)

SCENARIO_SCHEMA_VERSION = "FH2-RATIO-CRPS-POWER-SCENARIO-v0.1"
RESULT_SCHEMA_VERSION = "FH2-RATIO-CRPS-POWER-RESULT-v0.1"
ARTIFACT_PURPOSE = "ZERO_OUTCOME_DRAFT_NON_AUTHORIZING_DESIGN_LAB"
RNG_ALGORITHM = "numpy.random.PCG64"
RNG_STREAM_POLICY = "SeedSequence(seed).spawn(boundary_null,target_alternative)"
GENERATOR_MODEL = "BOUNDED_ADDITIVE_GAUSSIAN_COPULA_UNIFORM_MARGINS-v0.1"
REFERENCE_METHOD = "fh2_equal_parent_cluster_relative_crps_diagnostic"
REFERENCE_VARIANCE = "CR1_DELTA_STUDENT_T_DIAGNOSTIC_ONLY"
_MAX_RECORD_BYTES = 16_000_000
_MAX_CITIES = 10_000
_MAX_PARENT_CLUSTERS = 1_000_000
_MAX_MC_REPLICATES = 1_000_000
_MAX_SIMULATED_CLUSTER_ROWS = 100_000_000

_AUTHORITY = {
    "automatic_method_selection_authorized": False,
    "automatic_sample_size_freeze_authorized": False,
    "confirmatory_inference_authorized": False,
    "finite_cluster_method_validated": False,
    "locked_outcomes_accessed": False,
    "publication_claim_authorized": False,
    "scientific_claim_established": False,
    "scientific_design_passed": False,
}
_REASON_CODES = (
    "ZERO_OUTCOME_SYNTHETIC_DESIGN_EXPERIMENT",
    "CR1_DELTA_REFERENCE_NOT_CONFIRMATORY_VALIDATION",
    "MC_REPLICATES_AND_SEED_ARE_NOT_SCIENTIFIC_SAMPLE_SIZE",
    "INTERVALS_REPEATS_AND_MACHINES_ARE_NOT_SCIENTIFIC_SAMPLE_SIZE",
    "NO_AUTOMATIC_SAMPLE_SIZE_OR_METHOD_RECOMMENDATION",
    "CROSS_MACHINE_MONTE_CARLO_REPLICATE_POOLING_FORBIDDEN",
    "DUPLICATE_SEED_STREAM_MONTE_CARLO_REPLICATE_POOLING_FORBIDDEN",
)

InferenceClusterLevel = Literal["PARENT_CLUSTER", "CITY"]
ClusterDependenceAnalysisMode = Literal[
    "MATCHED_REFERENCE_STRUCTURE",
    "KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST",
]


class FH2PowerLabError(ValueError):
    """Raised when a scenario or result violates the power-lab contract."""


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
        raise FH2PowerLabError("artifact is not canonical-JSON serializable") from exc


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _exact_keys(value: object, keys: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise FH2PowerLabError(f"{name} has an unexpected schema")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or not value or value != value.strip() or len(value) > 256:
        raise FH2PowerLabError(f"{name} must be a bounded non-empty exact string")
    if any(ord(character) < 32 for character in value):
        raise FH2PowerLabError(f"{name} contains a control character")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str or len(value) != 64:
        raise FH2PowerLabError(f"{name} must be a lowercase SHA-256 digest")
    if any(character not in "0123456789abcdef" for character in value):
        raise FH2PowerLabError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _exact_int(
    value: object,
    *,
    name: str,
    minimum: int,
    maximum: int,
) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise FH2PowerLabError(f"{name} must be an exact integer in [{minimum}, {maximum}]")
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
        raise FH2PowerLabError(f"{name} must be an exact finite float")
    checked = 0.0 if value == 0.0 else value
    if minimum is not None and (checked < minimum or (minimum_open and checked == minimum)):
        relation = "greater than" if minimum_open else "at least"
        raise FH2PowerLabError(f"{name} must be {relation} {minimum}")
    if maximum is not None and (checked > maximum or (maximum_open and checked == maximum)):
        relation = "less than" if maximum_open else "at most"
        raise FH2PowerLabError(f"{name} must be {relation} {maximum}")
    return checked


def _hex(value: float) -> str:
    if not math.isfinite(value):
        raise FH2PowerLabError("non-finite value cannot enter an artifact")
    return (0.0 if value == 0.0 else float(value)).hex()


def _finite_hex(value: object, *, name: str) -> float:
    if type(value) is not str:
        raise FH2PowerLabError(f"{name} must be a canonical binary64 hexadecimal string")
    try:
        decoded = float.fromhex(value)
    except ValueError as exc:
        raise FH2PowerLabError(f"{name} is not binary64 hexadecimal") from exc
    if not math.isfinite(decoded) or _hex(decoded) != value:
        raise FH2PowerLabError(f"{name} is not canonical finite binary64 hexadecimal")
    return decoded


def _exact_record_bytes(value: bytes, *, name: str) -> bytes:
    if type(value) is not bytes or not value or len(value) > _MAX_RECORD_BYTES:
        raise FH2PowerLabError(f"{name} must be non-empty bounded exact bytes")
    return bytes(value)


def _runtime_environment() -> dict[str, Any]:
    """Return the exact runtime identity used by this deterministic experiment."""

    architecture_bits, architecture_linkage = platform.architecture()
    return {
        "architecture": {
            "bits": architecture_bits,
            "linkage": architecture_linkage,
        },
        "machine": platform.machine(),
        "numpy_version": np.__version__,
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "runtime_environment_semantics_externally_verified": False,
        "scipy_version": scipy.__version__,
    }


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH2PowerScenario(_FactoryArtifact):
    """Factory-issued zero-outcome Monte Carlo scenario."""

    __slots__ = (
        "_canonical_bytes",
        "_compute_environment_record_raw",
        "_provenance",
        "_scenario_sha256",
    )

    @property
    def scenario_sha256(self) -> str:
        _validated_scenario_payload(self)
        return self._scenario_sha256

    @property
    def observational_parent_cluster_count(self) -> int:
        payload = _validated_scenario_payload(self)
        return int(payload["study_design"]["observational_parent_event_cluster_count"])

    @property
    def monte_carlo_replicate_count(self) -> int:
        payload = _validated_scenario_payload(self)
        return int(payload["monte_carlo"]["replicate_count"])

    @property
    def monte_carlo_seed(self) -> int:
        payload = _validated_scenario_payload(self)
        return int(payload["monte_carlo"]["seed"])

    @property
    def caller_compute_environment_sha256(self) -> str:
        payload = _validated_scenario_payload(self)
        return str(payload["identity"]["caller_compute_environment_record_sha256"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_scenario_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    @property
    def establishes_scientific_evidence_by_itself(self) -> bool:
        _validated_scenario_payload(self)
        return False

    def canonical_json_bytes(self) -> bytes:
        _validated_scenario_payload(self)
        return bytes(self._canonical_bytes)


class FH2PowerLabResult(_FactoryArtifact):
    """Factory-issued, non-authorizing operating-characteristic result."""

    __slots__ = ("_canonical_bytes", "_provenance", "_result_sha256", "_scenario")

    @property
    def result_sha256(self) -> str:
        _validated_result_payload(self)
        return self._result_sha256

    @property
    def boundary_null(self) -> dict[str, Any]:
        return json.loads(json.dumps(_validated_result_payload(self)["boundary_null"]))

    @property
    def target_alternative(self) -> dict[str, Any]:
        return json.loads(json.dumps(_validated_result_payload(self)["target_alternative"]))

    @property
    def numerical_adequacy(self) -> dict[str, Any]:
        return json.loads(json.dumps(_validated_result_payload(self)["numerical_adequacy"]))

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_result_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    @property
    def confirmatory_inference_authorized(self) -> bool:
        _validated_result_payload(self)
        return False

    @property
    def establishes_scientific_evidence_by_itself(self) -> bool:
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
    digest_slot: str,
    name: str,
) -> dict[str, Any]:
    if type(artifact) is not exact_type:
        raise TypeError(f"{name} must have exact type {exact_type.__name__}")
    try:
        raw = artifact._canonical_bytes  # type: ignore[attr-defined]
        observed_provenance = artifact._provenance  # type: ignore[attr-defined]
        digest = getattr(artifact, digest_slot)
    except AttributeError as exc:
        raise FH2PowerLabError(f"{name} is not factory issued") from exc
    if type(raw) is not bytes or not raw or len(raw) > _MAX_RECORD_BYTES:
        raise FH2PowerLabError(f"{name} canonical bytes are invalid")
    if observed_provenance is not provenance:
        raise FH2PowerLabError(f"{name} factory provenance is invalid")
    _digest(digest, name=f"{name} digest")
    if digest != _sha256(raw):
        raise FH2PowerLabError(f"{name} digest does not match its canonical bytes")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH2PowerLabError(f"{name} is not valid UTF-8 JSON") from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw:
        raise FH2PowerLabError(f"{name} bytes are not canonical JSON")
    return payload


def _scenario_payload(
    *,
    scenario_id: str,
    scenario_source_sha256: str,
    simulation_code_sha256: str,
    design_plan_sha256: str,
    compute_environment_record_raw: bytes,
    city_parent_cluster_counts: tuple[tuple[str, int], ...],
    city_failure_probability_multipliers: tuple[tuple[str, float], ...],
    inference_cluster_level: InferenceClusterLevel,
    cluster_dependence_analysis_mode: ClusterDependenceAnalysisMode,
    comparator_mean_crps: float,
    city_shared_crps_scale: float,
    parent_cluster_shared_crps_scale: float,
    candidate_residual_crps_scale: float,
    comparator_residual_crps_scale: float,
    paired_residual_gaussian_copula_latent_correlation: float,
    failed_score: float,
    candidate_only_failure_probability: float,
    comparator_only_failure_probability: float,
    joint_failure_probability: float,
    minimum_comparator_mean_crps_for_ratio: float,
    minimum_relative_improvement: float,
    target_relative_improvement: float,
    alpha: float,
    minimum_inference_clusters: int,
    monte_carlo_replicates: int,
    monte_carlo_seed: int,
    monte_carlo_confidence_level: float,
    maximum_monte_carlo_error: float,
    minimum_evaluable_replicate_fraction: float,
) -> dict[str, Any]:
    scenario_id = _identifier(scenario_id, name="scenario_id")
    scenario_source_sha256 = _digest(scenario_source_sha256, name="scenario_source_sha256")
    simulation_code_sha256 = _digest(simulation_code_sha256, name="simulation_code_sha256")
    design_plan_sha256 = _digest(design_plan_sha256, name="design_plan_sha256")
    environment_raw = _exact_record_bytes(
        compute_environment_record_raw, name="compute_environment_record_raw"
    )
    if type(city_parent_cluster_counts) is not tuple or not city_parent_cluster_counts:
        raise TypeError("city_parent_cluster_counts must be a non-empty exact tuple")
    if len(city_parent_cluster_counts) > _MAX_CITIES:
        raise FH2PowerLabError("city count exceeds the power-lab cap")
    counts: list[tuple[str, int]] = []
    for index, row in enumerate(city_parent_cluster_counts):
        if type(row) is not tuple or len(row) != 2:
            raise TypeError(f"city_parent_cluster_counts[{index}] must be an exact pair tuple")
        counts.append(
            (
                _identifier(row[0], name="city_id"),
                _exact_int(
                    row[1],
                    name="parent cluster count",
                    minimum=1,
                    maximum=_MAX_PARENT_CLUSTERS,
                ),
            )
        )
    if len({city for city, _count in counts}) != len(counts):
        raise FH2PowerLabError("city_parent_cluster_counts contains duplicate cities")
    counts.sort()
    total_clusters = sum(count for _city, count in counts)
    if total_clusters > _MAX_PARENT_CLUSTERS:
        raise FH2PowerLabError("total parent-event-cluster count exceeds the cap")

    if (
        type(city_failure_probability_multipliers) is not tuple
        or not city_failure_probability_multipliers
    ):
        raise TypeError("city_failure_probability_multipliers must be a non-empty exact tuple")
    multipliers: list[tuple[str, float]] = []
    for index, row in enumerate(city_failure_probability_multipliers):
        if type(row) is not tuple or len(row) != 2:
            raise TypeError(
                f"city_failure_probability_multipliers[{index}] must be an exact pair tuple"
            )
        multipliers.append(
            (
                _identifier(row[0], name="failure multiplier city_id"),
                _exact_float(row[1], name="city failure probability multiplier", minimum=0.0),
            )
        )
    if len({city for city, _value in multipliers}) != len(multipliers):
        raise FH2PowerLabError("failure multipliers contain duplicate cities")
    multipliers.sort()
    if {city for city, _count in counts} != {city for city, _value in multipliers}:
        raise FH2PowerLabError("failure multipliers must exactly cover the city roster")

    if type(inference_cluster_level) is not str or inference_cluster_level not in {
        "PARENT_CLUSTER",
        "CITY",
    }:
        raise FH2PowerLabError("inference_cluster_level must be PARENT_CLUSTER or CITY")
    if type(
        cluster_dependence_analysis_mode
    ) is not str or cluster_dependence_analysis_mode not in {
        "MATCHED_REFERENCE_STRUCTURE",
        "KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST",
    }:
        raise FH2PowerLabError(
            "cluster_dependence_analysis_mode must be MATCHED_REFERENCE_STRUCTURE or "
            "KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST"
        )
    comparator_mean_crps = _exact_float(
        comparator_mean_crps,
        name="comparator_mean_crps",
        minimum=0.0,
        minimum_open=True,
    )
    city_shared_crps_scale = _exact_float(
        city_shared_crps_scale, name="city_shared_crps_scale", minimum=0.0
    )
    parent_cluster_shared_crps_scale = _exact_float(
        parent_cluster_shared_crps_scale,
        name="parent_cluster_shared_crps_scale",
        minimum=0.0,
    )
    candidate_residual_crps_scale = _exact_float(
        candidate_residual_crps_scale,
        name="candidate_residual_crps_scale",
        minimum=0.0,
    )
    comparator_residual_crps_scale = _exact_float(
        comparator_residual_crps_scale,
        name="comparator_residual_crps_scale",
        minimum=0.0,
    )
    paired_residual_gaussian_copula_latent_correlation = _exact_float(
        paired_residual_gaussian_copula_latent_correlation,
        name="paired_residual_gaussian_copula_latent_correlation",
        minimum=-1.0,
        maximum=1.0,
    )
    failed_score = _exact_float(failed_score, name="failed_score", minimum=0.0, minimum_open=True)
    candidate_only_failure_probability = _exact_float(
        candidate_only_failure_probability,
        name="candidate_only_failure_probability",
        minimum=0.0,
        maximum=1.0,
    )
    comparator_only_failure_probability = _exact_float(
        comparator_only_failure_probability,
        name="comparator_only_failure_probability",
        minimum=0.0,
        maximum=1.0,
    )
    joint_failure_probability = _exact_float(
        joint_failure_probability,
        name="joint_failure_probability",
        minimum=0.0,
        maximum=1.0,
    )
    minimum_comparator_mean_crps_for_ratio = _exact_float(
        minimum_comparator_mean_crps_for_ratio,
        name="minimum_comparator_mean_crps_for_ratio",
        minimum=0.0,
        minimum_open=True,
    )
    minimum_relative_improvement = _exact_float(
        minimum_relative_improvement,
        name="minimum_relative_improvement",
        minimum=0.0,
        maximum=1.0,
        maximum_open=True,
    )
    target_relative_improvement = _exact_float(
        target_relative_improvement,
        name="target_relative_improvement",
        minimum=minimum_relative_improvement,
        maximum=1.0,
        minimum_open=True,
        maximum_open=True,
    )
    alpha = _exact_float(
        alpha, name="alpha", minimum=0.0, maximum=0.5, minimum_open=True, maximum_open=True
    )
    minimum_inference_clusters = _exact_int(
        minimum_inference_clusters,
        name="minimum_inference_clusters",
        minimum=2,
        maximum=_MAX_PARENT_CLUSTERS,
    )
    monte_carlo_replicates = _exact_int(
        monte_carlo_replicates,
        name="monte_carlo_replicates",
        minimum=2,
        maximum=_MAX_MC_REPLICATES,
    )
    monte_carlo_seed = _exact_int(
        monte_carlo_seed,
        name="monte_carlo_seed",
        minimum=0,
        maximum=(2**64) - 1,
    )
    monte_carlo_confidence_level = _exact_float(
        monte_carlo_confidence_level,
        name="monte_carlo_confidence_level",
        minimum=0.5,
        maximum=1.0,
        minimum_open=True,
        maximum_open=True,
    )
    maximum_monte_carlo_error = _exact_float(
        maximum_monte_carlo_error,
        name="maximum_monte_carlo_error",
        minimum=0.0,
        maximum=1.0,
        minimum_open=True,
        maximum_open=True,
    )
    minimum_evaluable_replicate_fraction = _exact_float(
        minimum_evaluable_replicate_fraction,
        name="minimum_evaluable_replicate_fraction",
        minimum=0.0,
        maximum=1.0,
        minimum_open=True,
    )
    known_city_dependence_is_ignored = bool(
        inference_cluster_level == "PARENT_CLUSTER" and city_shared_crps_scale > 0.0
    )
    required_dependence_mode = (
        "KNOWN_CITY_DEPENDENCE_IGNORED_STRESS_TEST"
        if known_city_dependence_is_ignored
        else "MATCHED_REFERENCE_STRUCTURE"
    )
    if cluster_dependence_analysis_mode != required_dependence_mode:
        raise FH2PowerLabError(
            "cluster_dependence_analysis_mode does not match the generated and reference "
            "dependence structures"
        )
    reference_dependence_structure_concordant = not known_city_dependence_is_ignored
    if total_clusters * monte_carlo_replicates > _MAX_SIMULATED_CLUSTER_ROWS:
        raise FH2PowerLabError("scenario exceeds the simulated cluster-row cap")

    base_failure_probability = (
        candidate_only_failure_probability
        + comparator_only_failure_probability
        + joint_failure_probability
    )
    for city, multiplier in multipliers:
        if base_failure_probability * multiplier > 1.0:
            raise FH2PowerLabError(f"failure-category probabilities exceed one in city {city}")

    multiplier_by_city = dict(multipliers)
    weighted_failure_multiplier = (
        math.fsum(count * multiplier_by_city[city] for city, count in counts) / total_clusters
    )
    candidate_failure_probability = (
        candidate_only_failure_probability + joint_failure_probability
    ) * weighted_failure_multiplier
    comparator_failure_probability = (
        comparator_only_failure_probability + joint_failure_probability
    ) * weighted_failure_multiplier
    if candidate_failure_probability >= 1.0:
        raise FH2PowerLabError(
            "candidate failure probability must be below one for effect calibration"
        )
    expected_post_penalty_comparator_mean = (
        1.0 - comparator_failure_probability
    ) * comparator_mean_crps + comparator_failure_probability * failed_score

    def calibrated_candidate(effect: float) -> tuple[float, float, float, float]:
        expected_candidate = (1.0 - effect) * expected_post_penalty_comparator_mean
        successful_candidate = (
            expected_candidate - candidate_failure_probability * failed_score
        ) / (1.0 - candidate_failure_probability)
        if not math.isfinite(successful_candidate) or not 0.0 < successful_candidate < failed_score:
            raise FH2PowerLabError(
                "requested post-penalty effect has no finite candidate success mean "
                "in (0, failed_score)"
            )
        reconstructed_candidate = (
            1.0 - candidate_failure_probability
        ) * successful_candidate + candidate_failure_probability * failed_score
        reconstructed_effect = 1.0 - reconstructed_candidate / expected_post_penalty_comparator_mean
        calibration_error = abs(reconstructed_effect - effect)
        tolerance = 64.0 * np.finfo(np.float64).eps * max(1.0, abs(effect))
        if calibration_error > tolerance:
            raise FH2PowerLabError("post-penalty effect calibration exceeded roundoff tolerance")
        return (
            successful_candidate,
            reconstructed_candidate,
            reconstructed_effect,
            calibration_error,
        )

    (
        boundary_candidate_mean,
        boundary_expected_candidate,
        boundary_post_penalty_effect,
        boundary_calibration_error,
    ) = calibrated_candidate(minimum_relative_improvement)
    (
        target_candidate_mean,
        target_expected_candidate,
        target_post_penalty_effect,
        target_calibration_error,
    ) = calibrated_candidate(target_relative_improvement)
    comparator_deviation = (
        city_shared_crps_scale + parent_cluster_shared_crps_scale + comparator_residual_crps_scale
    )
    candidate_deviation = (
        city_shared_crps_scale + parent_cluster_shared_crps_scale + candidate_residual_crps_scale
    )
    if comparator_mean_crps - comparator_deviation < 0.0:
        raise FH2PowerLabError("comparator distribution support would become negative")
    if target_candidate_mean - candidate_deviation < 0.0:
        raise FH2PowerLabError("target candidate distribution support would become negative")
    if comparator_mean_crps + comparator_deviation > failed_score:
        raise FH2PowerLabError("successful comparator support exceeds failed_score")
    if boundary_candidate_mean + candidate_deviation > failed_score:
        raise FH2PowerLabError("successful boundary candidate support exceeds failed_score")

    city_rows = [
        {
            "city_failure_probability_multiplier_binary64_hex": _hex(multiplier_by_city[city]),
            "city_id": city,
            "parent_event_cluster_count": count,
        }
        for city, count in counts
    ]
    inference_count = total_clusters if inference_cluster_level == "PARENT_CLUSTER" else len(counts)
    return {
        "artifact_purpose": ARTIFACT_PURPOSE,
        "authority": dict(_AUTHORITY),
        "decision_reference": {
            "alpha_binary64_hex": _hex(alpha),
            "minimum_comparator_mean_crps_for_ratio_binary64_hex": _hex(
                minimum_comparator_mean_crps_for_ratio
            ),
            "minimum_inference_clusters": minimum_inference_clusters,
            "minimum_relative_improvement_binary64_hex": _hex(minimum_relative_improvement),
            "reference_method": REFERENCE_METHOD,
            "reference_variance": REFERENCE_VARIANCE,
            "target_relative_improvement_binary64_hex": _hex(target_relative_improvement),
        },
        "distribution_model": {
            "average_candidate_failure_probability_binary64_hex": _hex(
                candidate_failure_probability
            ),
            "average_comparator_failure_probability_binary64_hex": _hex(
                comparator_failure_probability
            ),
            "boundary_calibrated_candidate_success_mean_crps_binary64_hex": _hex(
                boundary_candidate_mean
            ),
            "boundary_expected_post_penalty_candidate_mean_crps_binary64_hex": _hex(
                boundary_expected_candidate
            ),
            "boundary_post_penalty_calibration_absolute_error_binary64_hex": _hex(
                boundary_calibration_error
            ),
            "boundary_post_penalty_true_relative_improvement_binary64_hex": _hex(
                boundary_post_penalty_effect
            ),
            "candidate_residual_crps_scale_binary64_hex": _hex(candidate_residual_crps_scale),
            "city_shared_crps_scale_binary64_hex": _hex(city_shared_crps_scale),
            "comparator_success_mean_crps_binary64_hex": _hex(comparator_mean_crps),
            "comparator_residual_crps_scale_binary64_hex": _hex(comparator_residual_crps_scale),
            "expected_post_penalty_comparator_mean_crps_binary64_hex": _hex(
                expected_post_penalty_comparator_mean
            ),
            "failed_score_binary64_hex": _hex(failed_score),
            "model_id": GENERATOR_MODEL,
            "paired_residual_gaussian_copula_latent_correlation_binary64_hex": _hex(
                paired_residual_gaussian_copula_latent_correlation
            ),
            "parent_cluster_shared_crps_scale_binary64_hex": _hex(parent_cluster_shared_crps_scale),
            "support_is_nonnegative_and_bounded_by_failed_score": True,
            "target_calibrated_candidate_success_mean_crps_binary64_hex": _hex(
                target_candidate_mean
            ),
            "target_expected_post_penalty_candidate_mean_crps_binary64_hex": _hex(
                target_expected_candidate
            ),
            "target_post_penalty_calibration_absolute_error_binary64_hex": _hex(
                target_calibration_error
            ),
            "target_post_penalty_true_relative_improvement_binary64_hex": _hex(
                target_post_penalty_effect
            ),
        },
        "failure_mechanism": {
            "candidate_only_failure_probability_binary64_hex": _hex(
                candidate_only_failure_probability
            ),
            "categories_are_mutually_exclusive": True,
            "comparator_only_failure_probability_binary64_hex": _hex(
                comparator_only_failure_probability
            ),
            "failed_parent_cluster_score_replaced_by_failed_score": True,
            "joint_failure_probability_binary64_hex": _hex(joint_failure_probability),
            "multipliers_apply_to_all_three_failure_categories": True,
        },
        "identity": {
            "caller_compute_environment_record_sha256": _sha256(environment_raw),
            "caller_compute_environment_record_semantics_externally_verified": False,
            "design_plan_sha256": design_plan_sha256,
            "runtime_environment": _runtime_environment(),
            "scenario_source_sha256": scenario_source_sha256,
            "simulation_code_sha256": simulation_code_sha256,
        },
        "monte_carlo": {
            "confidence_level_binary64_hex": _hex(monte_carlo_confidence_level),
            "maximum_monte_carlo_error_binary64_hex": _hex(maximum_monte_carlo_error),
            "minimum_evaluable_replicate_fraction_binary64_hex": _hex(
                minimum_evaluable_replicate_fraction
            ),
            "replicate_count": monte_carlo_replicates,
            "rng_algorithm": RNG_ALGORITHM,
            "rng_stream_policy": RNG_STREAM_POLICY,
            "seed": monte_carlo_seed,
        },
        "outcome_data_accessed": False,
        "reason_codes": list(_REASON_CODES),
        "scenario_id": scenario_id,
        "schema_version": SCENARIO_SCHEMA_VERSION,
        "study_design": {
            "city_rows": city_rows,
            "cluster_dependence_analysis_mode": cluster_dependence_analysis_mode,
            "inference_cluster_count": inference_count,
            "inference_cluster_level": inference_cluster_level,
            "inference_unit": (
                "PARENT_EVENT_CLUSTER" if inference_cluster_level == "PARENT_CLUSTER" else "CITY"
            ),
            "monte_carlo_replicates_are_scientific_n": False,
            "observational_parent_event_cluster_count": total_clusters,
            "observational_unit": "PARENT_EVENT_CLUSTER",
            "random_seed_is_scientific_n": False,
            "reference_degrees_of_freedom": inference_count - 1,
            "reference_dependence_structure_concordant": (
                reference_dependence_structure_concordant
            ),
            "scientific_sample_size_claimed_or_frozen": False,
        },
        "status": "DRAFT",
        "zero_outcome_design": True,
    }


def build_fh2_power_scenario(
    *,
    scenario_id: str,
    scenario_source_sha256: str,
    simulation_code_sha256: str,
    design_plan_sha256: str,
    compute_environment_record_raw: bytes,
    city_parent_cluster_counts: tuple[tuple[str, int], ...],
    city_failure_probability_multipliers: tuple[tuple[str, float], ...],
    inference_cluster_level: InferenceClusterLevel,
    cluster_dependence_analysis_mode: ClusterDependenceAnalysisMode,
    comparator_mean_crps: float,
    city_shared_crps_scale: float,
    parent_cluster_shared_crps_scale: float,
    candidate_residual_crps_scale: float,
    comparator_residual_crps_scale: float,
    paired_residual_gaussian_copula_latent_correlation: float,
    failed_score: float,
    candidate_only_failure_probability: float,
    comparator_only_failure_probability: float,
    joint_failure_probability: float,
    minimum_comparator_mean_crps_for_ratio: float,
    minimum_relative_improvement: float,
    target_relative_improvement: float,
    alpha: float,
    minimum_inference_clusters: int,
    monte_carlo_replicates: int,
    monte_carlo_seed: int,
    monte_carlo_confidence_level: float,
    maximum_monte_carlo_error: float,
    minimum_evaluable_replicate_fraction: float,
) -> FH2PowerScenario:
    """Build a fully explicit, factory-issued zero-outcome simulation scenario."""

    payload = _scenario_payload(
        scenario_id=scenario_id,
        scenario_source_sha256=scenario_source_sha256,
        simulation_code_sha256=simulation_code_sha256,
        design_plan_sha256=design_plan_sha256,
        compute_environment_record_raw=compute_environment_record_raw,
        city_parent_cluster_counts=city_parent_cluster_counts,
        city_failure_probability_multipliers=city_failure_probability_multipliers,
        inference_cluster_level=inference_cluster_level,
        cluster_dependence_analysis_mode=cluster_dependence_analysis_mode,
        comparator_mean_crps=comparator_mean_crps,
        city_shared_crps_scale=city_shared_crps_scale,
        parent_cluster_shared_crps_scale=parent_cluster_shared_crps_scale,
        candidate_residual_crps_scale=candidate_residual_crps_scale,
        comparator_residual_crps_scale=comparator_residual_crps_scale,
        paired_residual_gaussian_copula_latent_correlation=(
            paired_residual_gaussian_copula_latent_correlation
        ),
        failed_score=failed_score,
        candidate_only_failure_probability=candidate_only_failure_probability,
        comparator_only_failure_probability=comparator_only_failure_probability,
        joint_failure_probability=joint_failure_probability,
        minimum_comparator_mean_crps_for_ratio=minimum_comparator_mean_crps_for_ratio,
        minimum_relative_improvement=minimum_relative_improvement,
        target_relative_improvement=target_relative_improvement,
        alpha=alpha,
        minimum_inference_clusters=minimum_inference_clusters,
        monte_carlo_replicates=monte_carlo_replicates,
        monte_carlo_seed=monte_carlo_seed,
        monte_carlo_confidence_level=monte_carlo_confidence_level,
        maximum_monte_carlo_error=maximum_monte_carlo_error,
        minimum_evaluable_replicate_fraction=minimum_evaluable_replicate_fraction,
    )
    result = object.__new__(FH2PowerScenario)
    raw = _canonical_bytes(payload)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(
        result, "_compute_environment_record_raw", bytes(compute_environment_record_raw)
    )
    object.__setattr__(result, "_provenance", _SCENARIO_PROVENANCE)
    object.__setattr__(result, "_scenario_sha256", _sha256(raw))
    _validated_scenario_payload(result)
    return result


def _validated_scenario_payload(scenario: FH2PowerScenario) -> dict[str, Any]:
    payload = _artifact_payload(
        scenario,
        exact_type=FH2PowerScenario,
        provenance=_SCENARIO_PROVENANCE,
        digest_slot="_scenario_sha256",
        name="F-H2 power scenario",
    )
    _exact_keys(
        payload,
        {
            "artifact_purpose",
            "authority",
            "decision_reference",
            "distribution_model",
            "failure_mechanism",
            "identity",
            "monte_carlo",
            "outcome_data_accessed",
            "reason_codes",
            "scenario_id",
            "schema_version",
            "study_design",
            "status",
            "zero_outcome_design",
        },
        name="F-H2 power scenario",
    )
    if payload["schema_version"] != SCENARIO_SCHEMA_VERSION:
        raise FH2PowerLabError("unsupported F-H2 power-scenario schema")
    if payload["artifact_purpose"] != ARTIFACT_PURPOSE or payload["status"] != "DRAFT":
        raise FH2PowerLabError("F-H2 power scenario purpose or status drifted")
    if payload["authority"] != _AUTHORITY or payload["reason_codes"] != list(_REASON_CODES):
        raise FH2PowerLabError("F-H2 power scenario authority or reasons drifted")
    if payload["outcome_data_accessed"] is not False or payload["zero_outcome_design"] is not True:
        raise FH2PowerLabError("F-H2 power scenario must remain zero-outcome")
    try:
        environment_raw = scenario._compute_environment_record_raw
    except AttributeError as exc:
        raise FH2PowerLabError("scenario lost its compute-environment record") from exc
    environment_raw = _exact_record_bytes(environment_raw, name="compute environment record")
    identity = _exact_keys(
        payload["identity"],
        {
            "caller_compute_environment_record_semantics_externally_verified",
            "caller_compute_environment_record_sha256",
            "design_plan_sha256",
            "runtime_environment",
            "scenario_source_sha256",
            "simulation_code_sha256",
        },
        name="scenario identity",
    )
    for field in (
        "caller_compute_environment_record_sha256",
        "design_plan_sha256",
        "scenario_source_sha256",
        "simulation_code_sha256",
    ):
        _digest(identity[field], name=field)
    if identity["caller_compute_environment_record_sha256"] != _sha256(environment_raw):
        raise FH2PowerLabError("compute environment identity differs from bound raw record")
    if identity["caller_compute_environment_record_semantics_externally_verified"] is not False:
        raise FH2PowerLabError("caller compute-environment semantics cannot be self-verified")
    if identity["runtime_environment"] != _runtime_environment():
        raise FH2PowerLabError("runtime environment identity differs from the executing runtime")
    design = _exact_keys(
        payload["study_design"],
        {
            "city_rows",
            "cluster_dependence_analysis_mode",
            "inference_cluster_count",
            "inference_cluster_level",
            "inference_unit",
            "monte_carlo_replicates_are_scientific_n",
            "observational_parent_event_cluster_count",
            "observational_unit",
            "random_seed_is_scientific_n",
            "reference_degrees_of_freedom",
            "reference_dependence_structure_concordant",
            "scientific_sample_size_claimed_or_frozen",
        },
        name="scenario study design",
    )
    if (
        design["monte_carlo_replicates_are_scientific_n"] is not False
        or design["random_seed_is_scientific_n"] is not False
        or design["scientific_sample_size_claimed_or_frozen"] is not False
        or design["observational_unit"] != "PARENT_EVENT_CLUSTER"
    ):
        raise FH2PowerLabError("study-unit and sample-size semantics drifted")
    cities = design["city_rows"]
    if type(cities) is not list or not cities:
        raise FH2PowerLabError("scenario city rows must be non-empty")
    city_counts: list[tuple[str, int]] = []
    multipliers: list[tuple[str, float]] = []
    for row in cities:
        checked = _exact_keys(
            row,
            {
                "city_failure_probability_multiplier_binary64_hex",
                "city_id",
                "parent_event_cluster_count",
            },
            name="scenario city row",
        )
        city = _identifier(checked["city_id"], name="city_id")
        city_counts.append(
            (
                city,
                _exact_int(
                    checked["parent_event_cluster_count"],
                    name="parent cluster count",
                    minimum=1,
                    maximum=_MAX_PARENT_CLUSTERS,
                ),
            )
        )
        multipliers.append(
            (
                city,
                _finite_hex(
                    checked["city_failure_probability_multiplier_binary64_hex"],
                    name="failure multiplier",
                ),
            )
        )
    decision = _exact_keys(
        payload["decision_reference"],
        {
            "alpha_binary64_hex",
            "minimum_comparator_mean_crps_for_ratio_binary64_hex",
            "minimum_inference_clusters",
            "minimum_relative_improvement_binary64_hex",
            "reference_method",
            "reference_variance",
            "target_relative_improvement_binary64_hex",
        },
        name="scenario decision reference",
    )
    distribution = _exact_keys(
        payload["distribution_model"],
        {
            "average_candidate_failure_probability_binary64_hex",
            "average_comparator_failure_probability_binary64_hex",
            "boundary_calibrated_candidate_success_mean_crps_binary64_hex",
            "boundary_expected_post_penalty_candidate_mean_crps_binary64_hex",
            "boundary_post_penalty_calibration_absolute_error_binary64_hex",
            "boundary_post_penalty_true_relative_improvement_binary64_hex",
            "candidate_residual_crps_scale_binary64_hex",
            "city_shared_crps_scale_binary64_hex",
            "comparator_residual_crps_scale_binary64_hex",
            "comparator_success_mean_crps_binary64_hex",
            "expected_post_penalty_comparator_mean_crps_binary64_hex",
            "failed_score_binary64_hex",
            "model_id",
            "paired_residual_gaussian_copula_latent_correlation_binary64_hex",
            "parent_cluster_shared_crps_scale_binary64_hex",
            "support_is_nonnegative_and_bounded_by_failed_score",
            "target_calibrated_candidate_success_mean_crps_binary64_hex",
            "target_expected_post_penalty_candidate_mean_crps_binary64_hex",
            "target_post_penalty_calibration_absolute_error_binary64_hex",
            "target_post_penalty_true_relative_improvement_binary64_hex",
        },
        name="scenario distribution model",
    )
    failure = _exact_keys(
        payload["failure_mechanism"],
        {
            "candidate_only_failure_probability_binary64_hex",
            "categories_are_mutually_exclusive",
            "comparator_only_failure_probability_binary64_hex",
            "failed_parent_cluster_score_replaced_by_failed_score",
            "joint_failure_probability_binary64_hex",
            "multipliers_apply_to_all_three_failure_categories",
        },
        name="scenario failure mechanism",
    )
    monte_carlo = _exact_keys(
        payload["monte_carlo"],
        {
            "confidence_level_binary64_hex",
            "maximum_monte_carlo_error_binary64_hex",
            "minimum_evaluable_replicate_fraction_binary64_hex",
            "replicate_count",
            "rng_algorithm",
            "rng_stream_policy",
            "seed",
        },
        name="scenario Monte Carlo record",
    )
    if (
        distribution["model_id"] != GENERATOR_MODEL
        or distribution["support_is_nonnegative_and_bounded_by_failed_score"] is not True
        or decision["reference_method"] != REFERENCE_METHOD
        or decision["reference_variance"] != REFERENCE_VARIANCE
        or failure["categories_are_mutually_exclusive"] is not True
        or failure["failed_parent_cluster_score_replaced_by_failed_score"] is not True
        or failure["multipliers_apply_to_all_three_failure_categories"] is not True
        or monte_carlo["rng_algorithm"] != RNG_ALGORITHM
        or monte_carlo["rng_stream_policy"] != RNG_STREAM_POLICY
    ):
        raise FH2PowerLabError("scenario fixed model or RNG semantics drifted")
    expected = _scenario_payload(
        scenario_id=payload["scenario_id"],
        scenario_source_sha256=identity["scenario_source_sha256"],
        simulation_code_sha256=identity["simulation_code_sha256"],
        design_plan_sha256=identity["design_plan_sha256"],
        compute_environment_record_raw=environment_raw,
        city_parent_cluster_counts=tuple(city_counts),
        city_failure_probability_multipliers=tuple(multipliers),
        inference_cluster_level=design["inference_cluster_level"],
        cluster_dependence_analysis_mode=design["cluster_dependence_analysis_mode"],
        comparator_mean_crps=_finite_hex(
            distribution["comparator_success_mean_crps_binary64_hex"],
            name="comparator mean",
        ),
        city_shared_crps_scale=_finite_hex(
            distribution["city_shared_crps_scale_binary64_hex"], name="city scale"
        ),
        parent_cluster_shared_crps_scale=_finite_hex(
            distribution["parent_cluster_shared_crps_scale_binary64_hex"],
            name="cluster scale",
        ),
        candidate_residual_crps_scale=_finite_hex(
            distribution["candidate_residual_crps_scale_binary64_hex"],
            name="candidate residual scale",
        ),
        comparator_residual_crps_scale=_finite_hex(
            distribution["comparator_residual_crps_scale_binary64_hex"],
            name="comparator residual scale",
        ),
        paired_residual_gaussian_copula_latent_correlation=_finite_hex(
            distribution["paired_residual_gaussian_copula_latent_correlation_binary64_hex"],
            name="paired residual Gaussian-copula latent correlation",
        ),
        failed_score=_finite_hex(distribution["failed_score_binary64_hex"], name="failed score"),
        candidate_only_failure_probability=_finite_hex(
            failure["candidate_only_failure_probability_binary64_hex"],
            name="candidate-only failure probability",
        ),
        comparator_only_failure_probability=_finite_hex(
            failure["comparator_only_failure_probability_binary64_hex"],
            name="comparator-only failure probability",
        ),
        joint_failure_probability=_finite_hex(
            failure["joint_failure_probability_binary64_hex"],
            name="joint failure probability",
        ),
        minimum_comparator_mean_crps_for_ratio=_finite_hex(
            decision["minimum_comparator_mean_crps_for_ratio_binary64_hex"],
            name="denominator separation",
        ),
        minimum_relative_improvement=_finite_hex(
            decision["minimum_relative_improvement_binary64_hex"], name="MIE"
        ),
        target_relative_improvement=_finite_hex(
            decision["target_relative_improvement_binary64_hex"], name="target effect"
        ),
        alpha=_finite_hex(decision["alpha_binary64_hex"], name="alpha"),
        minimum_inference_clusters=decision["minimum_inference_clusters"],
        monte_carlo_replicates=monte_carlo["replicate_count"],
        monte_carlo_seed=monte_carlo["seed"],
        monte_carlo_confidence_level=_finite_hex(
            monte_carlo["confidence_level_binary64_hex"], name="MC confidence level"
        ),
        maximum_monte_carlo_error=_finite_hex(
            monte_carlo["maximum_monte_carlo_error_binary64_hex"], name="MC error threshold"
        ),
        minimum_evaluable_replicate_fraction=_finite_hex(
            monte_carlo["minimum_evaluable_replicate_fraction_binary64_hex"],
            name="minimum evaluable fraction",
        ),
    )
    if expected != payload:
        raise FH2PowerLabError("scenario differs from deterministic semantic reconstruction")
    return payload


def validate_fh2_power_scenario(scenario: FH2PowerScenario) -> bool:
    _validated_scenario_payload(scenario)
    return True


@dataclass(frozen=True, slots=True)
class _SimulationDesign:
    parent_ids: tuple[str, ...]
    city_ids: tuple[str, ...]
    inference_ids: tuple[str, ...]
    city_slices: tuple[tuple[str, np.ndarray], ...]


def _simulation_design(payload: dict[str, Any]) -> _SimulationDesign:
    parent_ids: list[str] = []
    city_ids: list[str] = []
    city_slices: list[tuple[str, np.ndarray]] = []
    position = 0
    for city_row in payload["study_design"]["city_rows"]:
        city = city_row["city_id"]
        count = city_row["parent_event_cluster_count"]
        indices = np.arange(position, position + count, dtype=np.int64)
        city_slices.append((city, indices))
        for within_city in range(count):
            parent_ids.append(f"{city}::parent::{within_city:08d}")
            city_ids.append(city)
        position += count
    if payload["study_design"]["inference_cluster_level"] == "PARENT_CLUSTER":
        inference_ids = tuple(parent_ids)
    else:
        inference_ids = tuple(city_ids)
    return _SimulationDesign(
        parent_ids=tuple(parent_ids),
        city_ids=tuple(city_ids),
        inference_ids=inference_ids,
        city_slices=tuple(city_slices),
    )


def _rate_metric(count: int, denominator: int, confidence_level: float) -> dict[str, Any]:
    if denominator == 0:
        return {
            "count": count,
            "denominator": 0,
            "estimate_binary64_hex": None,
            "mc_ci_half_width_binary64_hex": None,
            "mc_ci_high_binary64_hex": None,
            "mc_ci_low_binary64_hex": None,
            "mc_standard_error_binary64_hex": None,
        }
    estimate = count / denominator
    standard_error = math.sqrt(estimate * (1.0 - estimate) / denominator)
    z = float(stats.norm.ppf(0.5 + confidence_level / 2.0))
    z2 = z * z
    scale = 1.0 + z2 / denominator
    centre = (estimate + z2 / (2.0 * denominator)) / scale
    half = (
        z
        * math.sqrt(estimate * (1.0 - estimate) / denominator + z2 / (4.0 * denominator**2))
        / scale
    )
    low = max(0.0, centre - half)
    high = min(1.0, centre + half)
    return {
        "count": count,
        "denominator": denominator,
        "estimate_binary64_hex": _hex(estimate),
        "mc_ci_half_width_binary64_hex": _hex(max(centre - low, high - centre)),
        "mc_ci_high_binary64_hex": _hex(high),
        "mc_ci_low_binary64_hex": _hex(low),
        "mc_standard_error_binary64_hex": _hex(standard_error),
    }


def _estimate_metric(
    estimates: list[float], true_effect: float, confidence_level: float
) -> dict[str, Any]:
    count = len(estimates)
    if count == 0:
        return {
            "bias_binary64_hex": None,
            "bias_mc_ci_high_binary64_hex": None,
            "bias_mc_ci_low_binary64_hex": None,
            "evaluable_replicate_count": 0,
            "mean_estimate_binary64_hex": None,
            "mean_estimate_mc_ci_high_binary64_hex": None,
            "mean_estimate_mc_ci_low_binary64_hex": None,
            "mean_estimate_mc_standard_error_binary64_hex": None,
            "true_relative_improvement_binary64_hex": _hex(true_effect),
        }
    mean = math.fsum(estimates) / count
    bias = mean - true_effect
    if count < 2:
        standard_error = low = high = None
    else:
        sum_squares = math.fsum((value - mean) ** 2 for value in estimates)
        standard_error = math.sqrt(sum_squares / (count - 1) / count)
        critical = float(stats.t.ppf(0.5 + confidence_level / 2.0, df=count - 1))
        low = mean - critical * standard_error
        high = mean + critical * standard_error
    return {
        "bias_binary64_hex": _hex(bias),
        "bias_mc_ci_high_binary64_hex": None if high is None else _hex(high - true_effect),
        "bias_mc_ci_low_binary64_hex": None if low is None else _hex(low - true_effect),
        "evaluable_replicate_count": count,
        "mean_estimate_binary64_hex": _hex(mean),
        "mean_estimate_mc_ci_high_binary64_hex": None if high is None else _hex(high),
        "mean_estimate_mc_ci_low_binary64_hex": None if low is None else _hex(low),
        "mean_estimate_mc_standard_error_binary64_hex": (
            None if standard_error is None else _hex(standard_error)
        ),
        "true_relative_improvement_binary64_hex": _hex(true_effect),
    }


def _diagnostic_pass_rate_roles(*, arm_id: str, reference_concordant: bool) -> tuple[str, str]:
    if reference_concordant:
        conditional_role = (
            "EVALUABLE_REPLICATE_CONDITIONAL_BOUNDARY_REFERENCE_TYPE_I_ERROR_"
            "OPERATING_CHARACTERISTIC_DIAGNOSTIC_ONLY"
            if arm_id == "boundary_null"
            else "EVALUABLE_REPLICATE_CONDITIONAL_TARGET_REFERENCE_POWER_"
            "OPERATING_CHARACTERISTIC_DIAGNOSTIC_ONLY"
        )
        return (
            "ALL_REQUESTED_REPLICATE_DIAGNOSTIC_PASS_PROBABILITY_NOT_TYPE_I_ERROR_"
            "OR_POWER_WHEN_NON_EVALUABLE",
            conditional_role,
        )
    return (
        "ALL_REQUESTED_REPLICATE_KNOWN_DEPENDENCE_MISMATCH_STRESS_DIAGNOSTIC_PASS_RATE",
        "EVALUABLE_REPLICATE_CONDITIONAL_KNOWN_DEPENDENCE_MISMATCH_STRESS_DIAGNOSTIC_PASS_RATE",
    )


def _simulate_arm(
    *,
    payload: dict[str, Any],
    design: _SimulationDesign,
    rng: np.random.Generator,
    arm_id: str,
) -> dict[str, Any]:
    distribution = payload["distribution_model"]
    failure = payload["failure_mechanism"]
    decision = payload["decision_reference"]
    mc = payload["monte_carlo"]
    repetitions = mc["replicate_count"]
    confidence_level = _finite_hex(mc["confidence_level_binary64_hex"], name="MC level")
    n = len(design.parent_ids)
    comparator_mean = _finite_hex(
        distribution["comparator_success_mean_crps_binary64_hex"], name="comparator mean"
    )
    if arm_id == "boundary_null":
        requested_effect_field = "minimum_relative_improvement_binary64_hex"
        candidate_mean_field = "boundary_calibrated_candidate_success_mean_crps_binary64_hex"
        expected_candidate_field = "boundary_expected_post_penalty_candidate_mean_crps_binary64_hex"
        true_effect_field = "boundary_post_penalty_true_relative_improvement_binary64_hex"
        calibration_error_field = "boundary_post_penalty_calibration_absolute_error_binary64_hex"
    elif arm_id == "target_alternative":
        requested_effect_field = "target_relative_improvement_binary64_hex"
        candidate_mean_field = "target_calibrated_candidate_success_mean_crps_binary64_hex"
        expected_candidate_field = "target_expected_post_penalty_candidate_mean_crps_binary64_hex"
        true_effect_field = "target_post_penalty_true_relative_improvement_binary64_hex"
        calibration_error_field = "target_post_penalty_calibration_absolute_error_binary64_hex"
    else:  # pragma: no cover - the runner owns the exact two-arm roster
        raise FH2PowerLabError("unknown F-H2 power-lab arm")
    requested_effect = _finite_hex(
        decision[requested_effect_field], name="requested relative improvement"
    )
    candidate_mean = _finite_hex(
        distribution[candidate_mean_field], name="calibrated candidate success mean"
    )
    expected_candidate_mean = _finite_hex(
        distribution[expected_candidate_field], name="expected post-penalty candidate mean"
    )
    expected_comparator_mean = _finite_hex(
        distribution["expected_post_penalty_comparator_mean_crps_binary64_hex"],
        name="expected post-penalty comparator mean",
    )
    true_effect = _finite_hex(
        distribution[true_effect_field], name="post-penalty true relative improvement"
    )
    calibration_error = _finite_hex(distribution[calibration_error_field], name="calibration error")
    city_scale = _finite_hex(distribution["city_shared_crps_scale_binary64_hex"], name="city scale")
    cluster_scale = _finite_hex(
        distribution["parent_cluster_shared_crps_scale_binary64_hex"], name="cluster scale"
    )
    candidate_scale = _finite_hex(
        distribution["candidate_residual_crps_scale_binary64_hex"], name="candidate scale"
    )
    comparator_scale = _finite_hex(
        distribution["comparator_residual_crps_scale_binary64_hex"], name="comparator scale"
    )
    rho = _finite_hex(
        distribution["paired_residual_gaussian_copula_latent_correlation_binary64_hex"],
        name="rho",
    )
    failed_score = _finite_hex(distribution["failed_score_binary64_hex"], name="failed score")
    base_candidate_only = _finite_hex(
        failure["candidate_only_failure_probability_binary64_hex"], name="candidate-only p"
    )
    base_comparator_only = _finite_hex(
        failure["comparator_only_failure_probability_binary64_hex"], name="comparator-only p"
    )
    base_joint = _finite_hex(failure["joint_failure_probability_binary64_hex"], name="joint p")
    threshold = _finite_hex(
        decision["minimum_comparator_mean_crps_for_ratio_binary64_hex"], name="threshold"
    )
    mie = _finite_hex(decision["minimum_relative_improvement_binary64_hex"], name="MIE")
    alpha = _finite_hex(decision["alpha_binary64_hex"], name="alpha")
    minimum_clusters = decision["minimum_inference_clusters"]
    multiplier_by_city = {
        row["city_id"]: _finite_hex(
            row["city_failure_probability_multiplier_binary64_hex"], name="multiplier"
        )
        for row in payload["study_design"]["city_rows"]
    }
    multipliers = np.asarray([multiplier_by_city[city] for city in design.city_ids])
    unique_inference_clusters = len(set(design.inference_ids))
    estimates: list[float] = []
    coverage_count = decision_count = 0
    denominator_failure_count = insufficient_count = diagnostic_failure_count = 0
    candidate_failure_count = comparator_failure_count = joint_failure_count = 0
    city_failure_counts = {
        city: {"candidate": 0, "comparator": 0, "joint": 0, "attempts": 0}
        for city, _indices in design.city_slices
    }
    sqrt_residual = math.sqrt(max(0.0, 1.0 - rho * rho))

    for _replicate in range(repetitions):
        city_latent = 2.0 * special.ndtr(rng.standard_normal(len(design.city_slices))) - 1.0
        city_component = np.empty(n, dtype=np.float64)
        for city_position, (_city, indices) in enumerate(design.city_slices):
            city_component[indices] = city_scale * city_latent[city_position]
        cluster_component = cluster_scale * (2.0 * special.ndtr(rng.standard_normal(n)) - 1.0)
        comparator_latent_normal = rng.standard_normal(n)
        candidate_latent_normal = (
            rho * comparator_latent_normal + sqrt_residual * rng.standard_normal(n)
        )
        comparator_residual = comparator_scale * (
            2.0 * special.ndtr(comparator_latent_normal) - 1.0
        )
        candidate_residual = candidate_scale * (2.0 * special.ndtr(candidate_latent_normal) - 1.0)
        comparator = np.clip(
            comparator_mean + city_component + cluster_component + comparator_residual,
            0.0,
            failed_score,
        )
        candidate = np.clip(
            candidate_mean + city_component + cluster_component + candidate_residual,
            0.0,
            failed_score,
        )
        failure_draw = rng.random(n)
        joint_threshold = base_joint * multipliers
        candidate_threshold = joint_threshold + base_candidate_only * multipliers
        comparator_threshold = candidate_threshold + base_comparator_only * multipliers
        joint_failed = failure_draw < joint_threshold
        candidate_only_failed = (failure_draw >= joint_threshold) & (
            failure_draw < candidate_threshold
        )
        comparator_only_failed = (failure_draw >= candidate_threshold) & (
            failure_draw < comparator_threshold
        )
        candidate_success = ~(joint_failed | candidate_only_failed)
        comparator_success = ~(joint_failed | comparator_only_failed)
        candidate_failure_count += int(np.count_nonzero(~candidate_success))
        comparator_failure_count += int(np.count_nonzero(~comparator_success))
        joint_failure_count += int(np.count_nonzero(joint_failed))
        for city, indices in design.city_slices:
            record = city_failure_counts[city]
            record["attempts"] += len(indices)
            record["candidate"] += int(np.count_nonzero(~candidate_success[indices]))
            record["comparator"] += int(np.count_nonzero(~comparator_success[indices]))
            record["joint"] += int(np.count_nonzero(joint_failed[indices]))

        penalized_comparator = np.where(comparator_success, comparator, failed_score)
        comparator_observed_mean = math.fsum(float(value) for value in penalized_comparator) / n
        denominator_failed = comparator_observed_mean <= threshold
        insufficient = unique_inference_clusters < minimum_clusters
        denominator_failure_count += int(denominator_failed)
        insufficient_count += int(insufficient)
        if denominator_failed or insufficient:
            continue
        try:
            summary = fh2_equal_parent_cluster_relative_crps_diagnostic(
                candidate,
                comparator,
                candidate_success=candidate_success,
                comparator_success=comparator_success,
                failed_score=failed_score,
                parent_event_cluster_ids=design.parent_ids,
                inference_cluster_ids=design.inference_ids,
                minimum_relative_improvement=mie,
                minimum_comparator_mean_crps_for_ratio=threshold,
                minimum_inference_clusters=minimum_clusters,
                alpha=alpha,
            )
        except (ValueError, FloatingPointError, OverflowError):
            diagnostic_failure_count += 1
            continue
        estimates.append(summary.relative_crps_improvement)
        coverage_count += int(summary.lower_confidence_bound <= true_effect)
        decision_count += int(summary.diagnostic_margin_pass)

    evaluable = len(estimates)
    city_rows = []
    for city in sorted(city_failure_counts):
        record = city_failure_counts[city]
        city_rows.append(
            {
                "candidate_failure_rate": _rate_metric(
                    record["candidate"], record["attempts"], confidence_level
                ),
                "city_id": city,
                "comparator_failure_rate": _rate_metric(
                    record["comparator"], record["attempts"], confidence_level
                ),
                "joint_failure_rate": _rate_metric(
                    record["joint"], record["attempts"], confidence_level
                ),
            }
        )
    reference_concordant = payload["study_design"]["reference_dependence_structure_concordant"]
    all_requested_role, conditional_role = _diagnostic_pass_rate_roles(
        arm_id=arm_id, reference_concordant=reference_concordant
    )
    return {
        "all_requested_replicate_diagnostic_pass_rate": _rate_metric(
            decision_count, repetitions, confidence_level
        ),
        "all_requested_replicate_diagnostic_pass_rate_role": all_requested_role,
        "arm_id": arm_id,
        "analytic_post_penalty_calibration_absolute_error_binary64_hex": _hex(calibration_error),
        "calibrated_candidate_success_mean_crps_binary64_hex": _hex(candidate_mean),
        "candidate_failure_rate": _rate_metric(
            candidate_failure_count, repetitions * n, confidence_level
        ),
        "city_failure_concentration_rows": city_rows,
        "comparator_failure_rate": _rate_metric(
            comparator_failure_count, repetitions * n, confidence_level
        ),
        "denominator_separation_failure_rate": _rate_metric(
            denominator_failure_count, repetitions, confidence_level
        ),
        "diagnostic_method_failure_rate": _rate_metric(
            diagnostic_failure_count, repetitions, confidence_level
        ),
        "evaluable_replicate_conditional_diagnostic_pass_rate": _rate_metric(
            decision_count, evaluable, confidence_level
        ),
        "evaluable_replicate_conditional_diagnostic_pass_rate_role": conditional_role,
        "evaluable_replicate_conditional_reference_lower_bound_coverage": _rate_metric(
            coverage_count, evaluable, confidence_level
        ),
        "estimate_operating_characteristics": _estimate_metric(
            estimates, true_effect, confidence_level
        ),
        "evaluable_replicate_rate": _rate_metric(evaluable, repetitions, confidence_level),
        "expected_post_penalty_candidate_mean_crps_binary64_hex": _hex(expected_candidate_mean),
        "expected_post_penalty_comparator_mean_crps_binary64_hex": _hex(expected_comparator_mean),
        "inference_cluster_count_per_replicate": unique_inference_clusters,
        "inference_unit": payload["study_design"]["inference_unit"],
        "insufficient_inference_cluster_rate": _rate_metric(
            insufficient_count, repetitions, confidence_level
        ),
        "joint_failure_rate": _rate_metric(joint_failure_count, repetitions * n, confidence_level),
        "monte_carlo_replicate_count": repetitions,
        "observational_parent_event_cluster_count_per_replicate": n,
        "observational_unit": "PARENT_EVENT_CLUSTER",
        "post_penalty_true_relative_improvement_binary64_hex": _hex(true_effect),
        "reference_degrees_of_freedom_per_replicate": unique_inference_clusters - 1,
        "reference_dependence_structure_concordant": reference_concordant,
        "reference_lower_bound_nominal_coverage_binary64_hex": _hex(1.0 - alpha),
        "requested_relative_improvement_binary64_hex": _hex(requested_effect),
    }


def _metric_error(metric: dict[str, Any]) -> float | None:
    value = metric["mc_ci_half_width_binary64_hex"]
    return None if value is None else _finite_hex(value, name="MC interval half width")


def _numerical_adequacy(
    payload: dict[str, Any], boundary: dict[str, Any], target: dict[str, Any]
) -> dict[str, Any]:
    threshold = _finite_hex(
        payload["monte_carlo"]["maximum_monte_carlo_error_binary64_hex"],
        name="MC error threshold",
    )
    minimum_evaluable = _finite_hex(
        payload["monte_carlo"]["minimum_evaluable_replicate_fraction_binary64_hex"],
        name="minimum evaluable fraction",
    )
    errors: list[float] = []
    missing = False
    for arm in (boundary, target):
        for field in (
            "all_requested_replicate_diagnostic_pass_rate",
            "candidate_failure_rate",
            "comparator_failure_rate",
            "denominator_separation_failure_rate",
            "diagnostic_method_failure_rate",
            "evaluable_replicate_conditional_diagnostic_pass_rate",
            "evaluable_replicate_conditional_reference_lower_bound_coverage",
            "evaluable_replicate_rate",
            "insufficient_inference_cluster_rate",
            "joint_failure_rate",
        ):
            error = _metric_error(arm[field])
            if error is None:
                missing = True
            else:
                errors.append(error)
        estimate_se = arm["estimate_operating_characteristics"][
            "mean_estimate_mc_standard_error_binary64_hex"
        ]
        if estimate_se is None:
            missing = True
        else:
            errors.append(_finite_hex(estimate_se, name="estimate MC standard error"))
    maximum_observed = None if not errors else max(errors)
    evaluable_fractions = [
        _finite_hex(arm["evaluable_replicate_rate"]["estimate_binary64_hex"], name="evaluable rate")
        for arm in (boundary, target)
        if arm["evaluable_replicate_rate"]["estimate_binary64_hex"] is not None
    ]
    adequate = bool(
        not missing
        and maximum_observed is not None
        and maximum_observed <= threshold
        and len(evaluable_fractions) == 2
        and min(evaluable_fractions) >= minimum_evaluable
    )
    reasons = []
    if missing:
        reasons.append("REQUIRED_MC_PRECISION_QUANTITY_UNAVAILABLE")
    if maximum_observed is None or maximum_observed > threshold:
        reasons.append("EXPLICIT_MC_ERROR_THRESHOLD_NOT_MET")
    if len(evaluable_fractions) != 2 or min(evaluable_fractions, default=0.0) < minimum_evaluable:
        reasons.append("MINIMUM_EVALUABLE_REPLICATE_FRACTION_NOT_MET")
    if adequate:
        reasons.append("SIMULATION_NUMERICALLY_ADEQUATE_ONLY_NOT_SCIENTIFIC_DESIGN_PASS")
    return {
        "maximum_monte_carlo_error_threshold_binary64_hex": _hex(threshold),
        "maximum_observed_monte_carlo_error_binary64_hex": (
            None if maximum_observed is None else _hex(maximum_observed)
        ),
        "minimum_evaluable_replicate_fraction_binary64_hex": _hex(minimum_evaluable),
        "reason_codes": reasons,
        "simulation_numerically_adequate": adequate,
        "simulation_numerically_adequate_implies_scientific_design_pass": False,
    }


def _result_identity(scenario_payload: dict[str, Any], *, scenario_sha256: str) -> dict[str, Any]:
    return {
        "caller_compute_environment_record_semantics_externally_verified": False,
        "caller_compute_environment_record_sha256": scenario_payload["identity"][
            "caller_compute_environment_record_sha256"
        ],
        "design_plan_sha256": scenario_payload["identity"]["design_plan_sha256"],
        "rng_algorithm": RNG_ALGORITHM,
        "rng_stream_policy": RNG_STREAM_POLICY,
        "runtime_environment": scenario_payload["identity"]["runtime_environment"],
        "scenario_sha256": scenario_sha256,
        "scenario_source_sha256": scenario_payload["identity"]["scenario_source_sha256"],
        "simulation_code_sha256": scenario_payload["identity"]["simulation_code_sha256"],
    }


def _machine_pooling_policy() -> dict[str, Any]:
    return {
        "cross_machine_replicate_pooling_allowed": False,
        "duplicate_seed_stream_replicate_pooling_allowed": False,
        "required_analysis": "SEPARATE_ENVIRONMENT_AND_SEED_STREAM_SPECIFIC_RESULTS",
        "same_seed_streams_are_independent_replicates": False,
    }


def run_fh2_power_lab(scenario: FH2PowerScenario) -> FH2PowerLabResult:
    """Run deterministic boundary-null and target-alternative synthetic experiments."""

    payload = _validated_scenario_payload(scenario)
    design = _simulation_design(payload)
    seed = payload["monte_carlo"]["seed"]
    child_sequences = np.random.SeedSequence(seed).spawn(2)
    boundary_rng = np.random.Generator(np.random.PCG64(child_sequences[0]))
    target_rng = np.random.Generator(np.random.PCG64(child_sequences[1]))
    boundary = _simulate_arm(
        payload=payload,
        design=design,
        rng=boundary_rng,
        arm_id="boundary_null",
    )
    target = _simulate_arm(
        payload=payload,
        design=design,
        rng=target_rng,
        arm_id="target_alternative",
    )
    city_counts = [
        row["parent_event_cluster_count"] for row in payload["study_design"]["city_rows"]
    ]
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
        "cluster_imbalance": {
            "city_count": len(city_counts),
            "maximum_parent_clusters_in_city": max(city_counts),
            "maximum_to_minimum_city_cluster_count_ratio_binary64_hex": _hex(
                max(city_counts) / min(city_counts)
            ),
            "minimum_parent_clusters_in_city": min(city_counts),
            "unequal_city_cluster_counts_present": len(set(city_counts)) > 1,
        },
        "identity": _result_identity(payload, scenario_sha256=scenario.scenario_sha256),
        "machine_pooling": _machine_pooling_policy(),
        "numerical_adequacy": _numerical_adequacy(payload, boundary, target),
        "reason_codes": list(_REASON_CODES),
        "reference_inference": {
            "cluster_dependence_analysis_mode": payload["study_design"][
                "cluster_dependence_analysis_mode"
            ],
            "confirmatory_validity_claimed": False,
            "method": REFERENCE_METHOD,
            "reference_dependence_structure_concordant": payload["study_design"][
                "reference_dependence_structure_concordant"
            ],
            "variance": REFERENCE_VARIANCE,
        },
        "schema_version": RESULT_SCHEMA_VERSION,
        "unit_and_reference_count_accounting": {
            "inference_cluster_count_per_replicate": len(set(design.inference_ids)),
            "inference_unit": payload["study_design"]["inference_unit"],
            "interval_count_contributes_to_n": False,
            "machine_count_contributes_to_n": False,
            "monte_carlo_replicates_contribute_to_n": False,
            "observational_parent_event_cluster_count_per_replicate": len(design.parent_ids),
            "observational_unit": "PARENT_EVENT_CLUSTER",
            "random_seed_contributes_to_n": False,
            "reference_degrees_of_freedom_per_replicate": (len(set(design.inference_ids)) - 1),
            "scientific_sample_size_claimed_or_frozen": False,
        },
        "status": "DRAFT_NON_AUTHORIZING",
        "target_alternative": target,
        "zero_outcome_design": True,
    }
    result = object.__new__(FH2PowerLabResult)
    raw = _canonical_bytes(result_payload)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_provenance", _RESULT_PROVENANCE)
    object.__setattr__(result, "_result_sha256", _sha256(raw))
    object.__setattr__(result, "_scenario", scenario)
    _validated_result_payload(result)
    return result


def _validated_result_payload(result: FH2PowerLabResult) -> dict[str, Any]:
    payload = _artifact_payload(
        result,
        exact_type=FH2PowerLabResult,
        provenance=_RESULT_PROVENANCE,
        digest_slot="_result_sha256",
        name="F-H2 power-lab result",
    )
    _exact_keys(
        payload,
        {
            "artifact_purpose",
            "authority",
            "automatic_recommendation",
            "boundary_null",
            "cluster_imbalance",
            "identity",
            "machine_pooling",
            "numerical_adequacy",
            "reason_codes",
            "reference_inference",
            "schema_version",
            "status",
            "target_alternative",
            "unit_and_reference_count_accounting",
            "zero_outcome_design",
        },
        name="F-H2 power-lab result",
    )
    if payload["schema_version"] != RESULT_SCHEMA_VERSION:
        raise FH2PowerLabError("unsupported F-H2 power-result schema")
    if (
        payload["artifact_purpose"] != ARTIFACT_PURPOSE
        or payload["status"] != "DRAFT_NON_AUTHORIZING"
        or payload["zero_outcome_design"] is not True
    ):
        raise FH2PowerLabError("power-result purpose, status, or outcome scope drifted")
    if payload["authority"] != _AUTHORITY or payload["reason_codes"] != list(_REASON_CODES):
        raise FH2PowerLabError("power-result authority or reasons drifted")
    if payload["automatic_recommendation"] != {
        "confirmatory_method": None,
        "permitted": False,
        "sample_size": None,
        "status": "NO_AUTOMATIC_RECOMMENDATION_OR_FREEZE",
    }:
        raise FH2PowerLabError("power-result automatic recommendation drifted")
    if payload["machine_pooling"] != _machine_pooling_policy():
        raise FH2PowerLabError("power-result machine-pooling rule drifted")
    sample_size = _exact_keys(
        payload["unit_and_reference_count_accounting"],
        {
            "inference_cluster_count_per_replicate",
            "inference_unit",
            "interval_count_contributes_to_n",
            "machine_count_contributes_to_n",
            "monte_carlo_replicates_contribute_to_n",
            "observational_parent_event_cluster_count_per_replicate",
            "observational_unit",
            "random_seed_contributes_to_n",
            "reference_degrees_of_freedom_per_replicate",
            "scientific_sample_size_claimed_or_frozen",
        },
        name="result unit and reference-count accounting",
    )
    if (
        sample_size.get("observational_unit") != "PARENT_EVENT_CLUSTER"
        or sample_size.get("monte_carlo_replicates_contribute_to_n") is not False
        or sample_size.get("random_seed_contributes_to_n") is not False
        or sample_size.get("interval_count_contributes_to_n") is not False
        or sample_size.get("machine_count_contributes_to_n") is not False
        or sample_size.get("scientific_sample_size_claimed_or_frozen") is not False
    ):
        raise FH2PowerLabError("power-result unit and reference-count semantics drifted")
    for arm_name in ("boundary_null", "target_alternative"):
        arm = payload[arm_name]
        if type(arm) is not dict or arm.get("arm_id") != arm_name:
            raise FH2PowerLabError(f"{arm_name} arm schema drifted")
        for arm_field, accounting_field in (
            (
                "observational_parent_event_cluster_count_per_replicate",
                "observational_parent_event_cluster_count_per_replicate",
            ),
            ("inference_cluster_count_per_replicate", "inference_cluster_count_per_replicate"),
            (
                "reference_degrees_of_freedom_per_replicate",
                "reference_degrees_of_freedom_per_replicate",
            ),
            ("observational_unit", "observational_unit"),
            ("inference_unit", "inference_unit"),
        ):
            if arm.get(arm_field) != sample_size.get(accounting_field):
                raise FH2PowerLabError("arm unit or reference count differs from result accounting")
        reference_concordant = arm.get("reference_dependence_structure_concordant")
        if type(reference_concordant) is not bool:
            raise FH2PowerLabError("arm reference-dependence concordance is invalid")
        expected_roles = _diagnostic_pass_rate_roles(
            arm_id=arm_name, reference_concordant=reference_concordant
        )
        observed_roles = (
            arm.get("all_requested_replicate_diagnostic_pass_rate_role"),
            arm.get("evaluable_replicate_conditional_diagnostic_pass_rate_role"),
        )
        if observed_roles != expected_roles:
            raise FH2PowerLabError("arm diagnostic-pass-rate roles drifted")
        if reference_concordant is False:
            if any("TYPE_I" in role or "POWER" in role for role in observed_roles):
                raise FH2PowerLabError(
                    "dependence-mismatched arm cannot be labelled as type-I error or power"
                )
    adequacy = payload["numerical_adequacy"]
    if type(adequacy) is not dict or (
        adequacy.get("simulation_numerically_adequate_implies_scientific_design_pass") is not False
    ):
        raise FH2PowerLabError("numerical adequacy was promoted to scientific design passage")
    try:
        bound_scenario = result._scenario
    except AttributeError as exc:
        raise FH2PowerLabError("result lost its bound scenario") from exc
    bound_scenario_payload = _validated_scenario_payload(bound_scenario)
    expected_identity = _result_identity(
        bound_scenario_payload, scenario_sha256=bound_scenario.scenario_sha256
    )
    if payload["identity"] != expected_identity:
        raise FH2PowerLabError("result identity differs from bound-scenario reconstruction")
    bound_design = bound_scenario_payload["study_design"]
    expected_reference = {
        "cluster_dependence_analysis_mode": bound_design["cluster_dependence_analysis_mode"],
        "confirmatory_validity_claimed": False,
        "method": REFERENCE_METHOD,
        "reference_dependence_structure_concordant": bound_design[
            "reference_dependence_structure_concordant"
        ],
        "variance": REFERENCE_VARIANCE,
    }
    if payload["reference_inference"] != expected_reference:
        raise FH2PowerLabError("result reference inference differs from bound scenario")
    expected_accounting = {
        "inference_cluster_count_per_replicate": bound_design["inference_cluster_count"],
        "inference_unit": bound_design["inference_unit"],
        "interval_count_contributes_to_n": False,
        "machine_count_contributes_to_n": False,
        "monte_carlo_replicates_contribute_to_n": False,
        "observational_parent_event_cluster_count_per_replicate": bound_design[
            "observational_parent_event_cluster_count"
        ],
        "observational_unit": "PARENT_EVENT_CLUSTER",
        "random_seed_contributes_to_n": False,
        "reference_degrees_of_freedom_per_replicate": bound_design["reference_degrees_of_freedom"],
        "scientific_sample_size_claimed_or_frozen": False,
    }
    if sample_size != expected_accounting:
        raise FH2PowerLabError("result unit accounting differs from bound scenario")
    for arm_name in ("boundary_null", "target_alternative"):
        if (
            payload[arm_name]["reference_dependence_structure_concordant"]
            is not bound_design["reference_dependence_structure_concordant"]
        ):
            raise FH2PowerLabError("arm dependence concordance differs from bound scenario")
    return payload


def validate_fh2_power_lab_result(
    result: FH2PowerLabResult,
    *,
    scenario: FH2PowerScenario,
) -> bool:
    """Re-run the complete deterministic simulation and require byte identity."""

    payload = _validated_result_payload(result)
    _validated_scenario_payload(scenario)
    if payload["identity"]["scenario_sha256"] != scenario.scenario_sha256:
        raise FH2PowerLabError("result is bound to a different scenario")
    regenerated = run_fh2_power_lab(scenario)
    if result.canonical_json_bytes() != regenerated.canonical_json_bytes():
        raise FH2PowerLabError("result differs from deterministic full replay")
    return True


__all__ = [
    "ARTIFACT_PURPOSE",
    "ClusterDependenceAnalysisMode",
    "FH2PowerLabError",
    "FH2PowerLabResult",
    "FH2PowerScenario",
    "GENERATOR_MODEL",
    "REFERENCE_METHOD",
    "REFERENCE_VARIANCE",
    "RESULT_SCHEMA_VERSION",
    "RNG_ALGORITHM",
    "SCENARIO_SCHEMA_VERSION",
    "build_fh2_power_scenario",
    "run_fh2_power_lab",
    "validate_fh2_power_lab_result",
    "validate_fh2_power_scenario",
]
