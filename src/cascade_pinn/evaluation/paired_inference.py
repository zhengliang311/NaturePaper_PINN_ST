"""Paired, cluster-aware inference primitives for confirmatory traffic studies.

The functions in this module deliberately do not choose scientific units,
failure-score bounds, clustering levels, effect margins, or multiplicity
families.  Those quantities must be fixed in the statistical analysis plan
before a locked evaluation is opened.

Positive effects always favour the candidate method.  Algorithmic repeats are
collapsed within a scientific unit before inference, so random seeds never
inflate the scientific sample size.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import stats

MetricDirection = Literal["LOWER_IS_BETTER", "HIGHER_IS_BETTER"]
ClusterLevel = Literal["PARENT_CLUSTER", "CITY"]
EffectKind = Literal["METHOD_EFFECT", "ENVIRONMENT_INTERACTION"]
FH1_BRIER_METRIC_DEFINITION_RECORD = (
    b'{"direction":"LOWER_IS_BETTER","failed_score":1,"metric_id":"Brier_score",'
    b'"schema_version":"FH1-BRIER-METRIC-v0.1","score_range":[0,1]}\n'
)
FH3_HARD_SAFETY_ENDPOINTS = frozenset(
    {
        "all_red_clearance_rule_violation",
        "emergency_access_hard_violation",
        "minimum_green_rule_violation",
        "phase_conflict_violation",
        "yellow_clearance_rule_violation",
    }
)
_MAX_IDENTITY_RECORD_BYTES = 16_000_000
_SCIENTIFIC_DESIGN_SCHEMA_VERSION = "PAIRED-CLUSTER-SCIENTIFIC-DESIGN-v0.1"


def _one_dimensional_array(name: str, values: ArrayLike) -> NDArray[np.float64]:
    array = np.asarray(values, dtype=np.float64)
    if array.ndim != 1 or array.size == 0:
        raise ValueError(f"{name} must be a non-empty one-dimensional array")
    return array


def _boolean_array(name: str, values: ArrayLike, shape: tuple[int, ...]) -> NDArray[np.bool_]:
    array = np.asarray(values)
    if array.dtype != np.bool_:
        raise TypeError(f"{name} must have boolean dtype")
    if array.shape != shape:
        raise ValueError(f"{name} must have shape {shape}")
    return np.asarray(array, dtype=np.bool_)


def _identifier_tuple(name: str, values: Sequence[str], length: int) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise TypeError(f"{name} must be a sequence of identifiers, not text")
    identifiers = tuple(values)
    if len(identifiers) != length:
        raise ValueError(f"{name} must contain exactly {length} identifiers")
    if any(not isinstance(value, str) or not value.strip() for value in identifiers):
        raise ValueError(f"{name} must contain only non-empty string identifiers")
    return identifiers


def _identity_record_bytes(name: str, value: bytes) -> bytes:
    if type(value) is not bytes:
        raise TypeError(f"{name} must be exact artifact bytes")
    if not value or len(value) > _MAX_IDENTITY_RECORD_BYTES:
        raise ValueError(f"{name} must be non-empty and bounded")
    return bytes(value)


def _validate_scientific_design_roster(
    record: bytes,
    *,
    scientific_unit_ids: tuple[str, ...],
    parent_cluster_ids: tuple[str, ...],
    city_ids: tuple[str, ...],
    repeat_roster: tuple[str, ...],
) -> None:
    try:
        payload = json.loads(record.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("scientific design record must be valid UTF-8 JSON") from exc
    required_keys = {
        "city_ids",
        "parent_cluster_ids",
        "repeat_roster",
        "schema_version",
        "scientific_unit_ids",
    }
    if type(payload) is not dict or set(payload) != required_keys:
        raise ValueError("scientific design record has an unexpected schema")
    if payload["schema_version"] != _SCIENTIFIC_DESIGN_SCHEMA_VERSION:
        raise ValueError("scientific design record has an unsupported schema version")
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
    if canonical != record:
        raise ValueError("scientific design record must use canonical JSON bytes")

    expected = {
        "scientific_unit_ids": scientific_unit_ids,
        "parent_cluster_ids": parent_cluster_ids,
        "city_ids": city_ids,
        "repeat_roster": repeat_roster,
    }
    for name, expected_values in expected.items():
        values = payload[name]
        if type(values) is not list or any(type(value) is not str for value in values):
            raise ValueError(f"scientific design record {name} must be a string array")
        if tuple(values) != expected_values:
            if name in {"parent_cluster_ids", "city_ids"}:
                raise ValueError("unit hierarchy differs from the scientific design record")
            if name == "repeat_roster":
                raise ValueError("repeat roster differs from the scientific design record")
            raise ValueError("scientific unit roster differs from the scientific design record")


def _count_tuple(name: str, values: Sequence[int], length: int) -> tuple[int, ...]:
    if isinstance(values, (str, bytes)):
        raise TypeError(f"{name} must be a sequence of integer counts")
    counts = tuple(values)
    if len(counts) != length or any(
        isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in counts
    ):
        raise ValueError(f"{name} must contain one non-negative integer per unit")
    return counts


def _immutable_float_copy(values: ArrayLike) -> NDArray[np.float64]:
    contiguous = np.ascontiguousarray(values, dtype=np.float64)
    return np.frombuffer(contiguous.tobytes(order="C"), dtype=np.float64).reshape(contiguous.shape)


def _immutable_bool_copy(values: ArrayLike) -> NDArray[np.bool_]:
    contiguous = np.ascontiguousarray(values, dtype=np.bool_)
    return np.frombuffer(contiguous.tobytes(order="C"), dtype=np.bool_).reshape(contiguous.shape)


def _method_effects_from_penalized_scores(
    candidate_scores: NDArray[np.float64],
    comparator_scores: NDArray[np.float64],
    candidate_failed: NDArray[np.bool_],
    comparator_failed: NDArray[np.bool_],
    *,
    failed_score: float,
    metric_direction: MetricDirection,
) -> NDArray[np.float64]:
    """Validate retained penalized scores and derive their method effects."""

    if not math.isfinite(failed_score):
        raise ValueError("failed_score must be finite")
    if metric_direction not in {"LOWER_IS_BETTER", "HIGHER_IS_BETTER"}:
        raise ValueError("unknown metric direction")
    if comparator_scores.shape != candidate_scores.shape:
        raise ValueError("candidate and comparator score evidence must have identical shapes")
    if candidate_failed.shape != candidate_scores.shape or comparator_failed.shape != (
        candidate_scores.shape
    ):
        raise ValueError("failure masks must have the retained-score shape")
    if not np.all(np.isfinite(candidate_scores)) or not np.all(np.isfinite(comparator_scores)):
        raise ValueError("retained penalized scores must be finite")
    if not np.all(candidate_scores[candidate_failed] == failed_score):
        raise ValueError("every failed candidate score must exactly equal failed_score")
    if not np.all(comparator_scores[comparator_failed] == failed_score):
        raise ValueError("every failed comparator score must exactly equal failed_score")

    candidate_success = ~candidate_failed
    comparator_success = ~comparator_failed
    if metric_direction == "LOWER_IS_BETTER":
        if np.any(candidate_scores[candidate_success] > failed_score) or np.any(
            comparator_scores[comparator_success] > failed_score
        ):
            raise ValueError("failed_score must be no better than every successful score")
        with np.errstate(over="ignore", invalid="ignore"):
            effects = comparator_scores - candidate_scores
    else:
        if np.any(candidate_scores[candidate_success] < failed_score) or np.any(
            comparator_scores[comparator_success] < failed_score
        ):
            raise ValueError("failed_score must be no better than every successful score")
        with np.errstate(over="ignore", invalid="ignore"):
            effects = candidate_scores - comparator_scores
    if not np.all(np.isfinite(effects)):
        raise FloatingPointError("direction-normalized score contrast is non-finite")
    return np.asarray(effects, dtype=np.float64)


@dataclass(frozen=True, slots=True)
class InferenceIdentityRecords:
    """Exact validated-record bytes whose identities are recomputed internally.

    Semantic and schema validation belongs to the record-producing integration
    layer.  This container closes the digest trust boundary: callers cannot pass
    an unrelated digest in place of the exact records used for inference.
    """

    scientific_design_record: bytes
    method_pair_record: bytes
    metric_definition_record: bytes

    def __post_init__(self) -> None:
        for name in (
            "scientific_design_record",
            "method_pair_record",
            "metric_definition_record",
        ):
            object.__setattr__(self, name, _identity_record_bytes(name, getattr(self, name)))

    @staticmethod
    def _digest(raw: bytes) -> str:
        return hashlib.sha256(raw).hexdigest()

    @property
    def scientific_design_sha256(self) -> str:
        return self._digest(self.scientific_design_record)

    @property
    def method_pair_sha256(self) -> str:
        return self._digest(self.method_pair_record)

    @property
    def metric_definition_sha256(self) -> str:
        return self._digest(self.metric_definition_record)


@dataclass(frozen=True, slots=True)
class PairedEffects:
    """Direction-normalized execution-cell effects with retained failures."""

    values: NDArray[np.float64]
    candidate_scores: NDArray[np.float64]
    comparator_scores: NDArray[np.float64]
    candidate_failed: NDArray[np.bool_]
    comparator_failed: NDArray[np.bool_]
    failed_score: float
    metric_direction: MetricDirection

    def __post_init__(self) -> None:
        values = _immutable_float_copy(self.values)
        candidate_scores = _immutable_float_copy(self.candidate_scores)
        comparator_scores = _immutable_float_copy(self.comparator_scores)
        candidate_failed = _immutable_bool_copy(self.candidate_failed)
        comparator_failed = _immutable_bool_copy(self.comparator_failed)
        if values.ndim != 1 or values.size == 0 or not np.all(np.isfinite(values)):
            raise ValueError("paired effects must be a non-empty finite one-dimensional array")
        if candidate_scores.shape != values.shape or comparator_scores.shape != values.shape:
            raise ValueError("retained scores must have the paired-effect shape")
        expected_values = _method_effects_from_penalized_scores(
            candidate_scores,
            comparator_scores,
            candidate_failed,
            comparator_failed,
            failed_score=self.failed_score,
            metric_direction=self.metric_direction,
        )
        if not np.array_equal(values, expected_values):
            raise ValueError("paired effects must exactly equal the retained penalized scores")
        candidate_only = candidate_failed & ~comparator_failed
        comparator_only = comparator_failed & ~candidate_failed
        joint_failure = candidate_failed & comparator_failed
        if np.any(values[candidate_only] > 0.0):
            raise ValueError("a candidate-only failure cannot favour the candidate")
        if np.any(values[comparator_only] < 0.0):
            raise ValueError("a comparator-only failure cannot disfavour the candidate")
        if np.any(values[joint_failure] != 0.0):
            raise ValueError("a joint failure must retain an exact zero contrast")
        object.__setattr__(self, "values", values)
        object.__setattr__(self, "candidate_scores", candidate_scores)
        object.__setattr__(self, "comparator_scores", comparator_scores)
        object.__setattr__(self, "candidate_failed", candidate_failed)
        object.__setattr__(self, "comparator_failed", comparator_failed)

    @property
    def n_pairs(self) -> int:
        return int(self.values.size)

    @property
    def n_candidate_failed(self) -> int:
        return int(np.count_nonzero(self.candidate_failed))

    @property
    def n_comparator_failed(self) -> int:
        return int(np.count_nonzero(self.comparator_failed))

    @property
    def n_both_failed(self) -> int:
        return int(np.count_nonzero(self.candidate_failed & self.comparator_failed))


@dataclass(frozen=True, slots=True)
class EnvironmentReliability:
    """Retained execution and failure counts for one compute environment."""

    compute_environment_record: bytes
    paired_attempts: int
    candidate_failures: int
    comparator_failures: int
    joint_failures: int

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "compute_environment_record",
            _identity_record_bytes("compute_environment_record", self.compute_environment_record),
        )
        for name in (
            "paired_attempts",
            "candidate_failures",
            "comparator_failures",
            "joint_failures",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.paired_attempts < 1:
            raise ValueError("paired_attempts must be positive")
        if self.candidate_failures > self.paired_attempts:
            raise ValueError("candidate_failures exceeds paired_attempts")
        if self.comparator_failures > self.paired_attempts:
            raise ValueError("comparator_failures exceeds paired_attempts")
        if self.joint_failures > min(self.candidate_failures, self.comparator_failures):
            raise ValueError("joint_failures exceeds a method-specific failure count")
        minimum_joint = max(
            0,
            self.candidate_failures + self.comparator_failures - self.paired_attempts,
        )
        if self.joint_failures < minimum_joint:
            raise ValueError("joint_failures violates the inclusion-exclusion lower bound")

    @property
    def compute_environment_sha256(self) -> str:
        return hashlib.sha256(self.compute_environment_record).hexdigest()

    @property
    def candidate_failure_rate(self) -> float:
        return self.candidate_failures / self.paired_attempts

    @property
    def comparator_failure_rate(self) -> float:
        return self.comparator_failures / self.paired_attempts

    @property
    def joint_failure_rate(self) -> float:
        return self.joint_failures / self.paired_attempts


@dataclass(frozen=True, slots=True)
class UnitEffects:
    """One effect per scientific unit after algorithmic-repeat collapse."""

    values: NDArray[np.float64]
    repeat_effects: NDArray[np.float64]
    environment_method_repeat_effects: NDArray[np.float64]
    environment_candidate_scores: NDArray[np.float64]
    environment_comparator_scores: NDArray[np.float64]
    candidate_failure_masks: NDArray[np.bool_]
    comparator_failure_masks: NDArray[np.bool_]
    scientific_unit_ids: tuple[str, ...]
    parent_cluster_ids: tuple[str, ...]
    city_ids: tuple[str, ...]
    repeat_roster: tuple[str, ...]
    paired_attempt_counts: tuple[int, ...]
    candidate_failure_counts: tuple[int, ...]
    comparator_failure_counts: tuple[int, ...]
    joint_failure_counts: tuple[int, ...]
    identity_records: InferenceIdentityRecords
    metric_direction: MetricDirection
    failed_score: float
    effect_kind: EffectKind
    environment_reliability: tuple[EnvironmentReliability, ...]

    def __post_init__(self) -> None:
        values = _immutable_float_copy(self.values)
        if values.ndim != 1 or values.size == 0 or not np.all(np.isfinite(values)):
            raise ValueError("unit effects must be a non-empty finite one-dimensional array")
        length = int(values.size)
        unit_ids = _identifier_tuple("scientific_unit_ids", self.scientific_unit_ids, length)
        parent_ids = _identifier_tuple("parent_cluster_ids", self.parent_cluster_ids, length)
        city_ids = _identifier_tuple("city_ids", self.city_ids, length)
        if len(set(unit_ids)) != length:
            raise ValueError("scientific_unit_ids must be unique after repeat collapse")
        repeat_roster = _identifier_tuple(
            "repeat_roster", self.repeat_roster, len(self.repeat_roster)
        )
        if not repeat_roster:
            raise ValueError("repeat_roster must not be empty")
        if len(set(repeat_roster)) != len(repeat_roster):
            raise ValueError("repeat_roster identifiers must be unique")
        repeat_effects = _immutable_float_copy(self.repeat_effects)
        if repeat_effects.shape != (length, len(repeat_roster)) or not np.all(
            np.isfinite(repeat_effects)
        ):
            raise ValueError(
                "repeat_effects must be a finite unit-by-repeat matrix matching the roster"
            )
        try:
            collapsed_repeat_effects = np.asarray(
                [
                    math.fsum(float(value) for value in row) / len(repeat_roster)
                    for row in repeat_effects
                ],
                dtype=np.float64,
            )
        except OverflowError as exc:
            raise FloatingPointError("repeat-effect collapse overflowed") from exc
        if not np.array_equal(values, collapsed_repeat_effects):
            raise ValueError("unit effects must exactly equal their collapsed repeat effects")
        paired_attempts = _count_tuple("paired_attempt_counts", self.paired_attempt_counts, length)
        candidate_failures = _count_tuple(
            "candidate_failure_counts", self.candidate_failure_counts, length
        )
        comparator_failures = _count_tuple(
            "comparator_failure_counts", self.comparator_failure_counts, length
        )
        joint_failures = _count_tuple("joint_failure_counts", self.joint_failure_counts, length)
        reliability = tuple(self.environment_reliability)
        if not reliability or any(
            type(record) is not EnvironmentReliability for record in reliability
        ):
            raise TypeError(
                "environment_reliability must contain exact EnvironmentReliability records"
            )
        environment_records = tuple(record.compute_environment_record for record in reliability)
        if len(set(environment_records)) != len(environment_records):
            raise ValueError("compute environment identities must be unique")
        if self.effect_kind == "METHOD_EFFECT":
            if len(reliability) != 1:
                raise ValueError("METHOD_EFFECT must bind exactly one compute environment")
        elif self.effect_kind == "ENVIRONMENT_INTERACTION":
            if len(reliability) != 2:
                raise ValueError(
                    "ENVIRONMENT_INTERACTION must bind exactly two compute environments"
                )
        else:
            raise ValueError("unknown effect kind")
        environment_method_repeat_effects = _immutable_float_copy(
            self.environment_method_repeat_effects
        )
        environment_candidate_scores = _immutable_float_copy(self.environment_candidate_scores)
        environment_comparator_scores = _immutable_float_copy(self.environment_comparator_scores)
        candidate_failure_masks = _immutable_bool_copy(self.candidate_failure_masks)
        comparator_failure_masks = _immutable_bool_copy(self.comparator_failure_masks)
        evidence_shape = (len(reliability), length, len(repeat_roster))
        if environment_method_repeat_effects.shape != evidence_shape or not np.all(
            np.isfinite(environment_method_repeat_effects)
        ):
            raise ValueError(
                "environment_method_repeat_effects must be a finite "
                "environment-by-unit-by-repeat array"
            )
        if (
            environment_candidate_scores.shape != evidence_shape
            or environment_comparator_scores.shape != evidence_shape
        ):
            raise ValueError(
                "retained scores must match the environment-by-unit-by-repeat evidence shape"
            )
        if (
            candidate_failure_masks.shape != evidence_shape
            or comparator_failure_masks.shape != evidence_shape
        ):
            raise ValueError(
                "failure masks must match the environment-by-unit-by-repeat evidence shape"
            )
        expected_method_effects = _method_effects_from_penalized_scores(
            environment_candidate_scores,
            environment_comparator_scores,
            candidate_failure_masks,
            comparator_failure_masks,
            failed_score=self.failed_score,
            metric_direction=self.metric_direction,
        )
        if not np.array_equal(environment_method_repeat_effects, expected_method_effects):
            raise ValueError(
                "environment method effects must exactly equal retained penalized scores"
            )
        if self.effect_kind == "METHOD_EFFECT":
            expected_repeat_effects = environment_method_repeat_effects[0]
        else:
            with np.errstate(over="ignore", invalid="ignore"):
                expected_repeat_effects = (
                    environment_method_repeat_effects[1] - environment_method_repeat_effects[0]
                )
            if not np.all(np.isfinite(expected_repeat_effects)):
                raise FloatingPointError("environment interaction evidence is non-finite")
        if not np.array_equal(repeat_effects, expected_repeat_effects):
            raise ValueError(
                "repeat effects must exactly match retained method or "
                "environment-interaction evidence"
            )
        candidate_only = candidate_failure_masks & ~comparator_failure_masks
        comparator_only = comparator_failure_masks & ~candidate_failure_masks
        joint_failure = candidate_failure_masks & comparator_failure_masks
        if np.any(environment_method_repeat_effects[candidate_only] > 0.0):
            raise ValueError("a candidate-only failure cannot favour the candidate")
        if np.any(environment_method_repeat_effects[comparator_only] < 0.0):
            raise ValueError("a comparator-only failure cannot disfavour the candidate")
        if np.any(environment_method_repeat_effects[joint_failure] != 0.0):
            raise ValueError("a joint failure must retain an exact zero contrast")
        expected_attempts_per_unit = len(repeat_roster) * len(reliability)
        if any(value != expected_attempts_per_unit for value in paired_attempts):
            raise ValueError(
                "paired attempts must equal repeat-roster size times environment count"
            )
        for position, attempts in enumerate(paired_attempts):
            if candidate_failures[position] > attempts:
                raise ValueError("candidate failures exceed paired attempts")
            if comparator_failures[position] > attempts:
                raise ValueError("comparator failures exceed paired attempts")
            if joint_failures[position] > min(
                candidate_failures[position], comparator_failures[position]
            ):
                raise ValueError("joint failures exceed a method-specific failure count")
            minimum_joint = max(
                0,
                candidate_failures[position] + comparator_failures[position] - attempts,
            )
            if joint_failures[position] < minimum_joint:
                raise ValueError("joint failures violate the inclusion-exclusion lower bound")
            if candidate_failures[position] != int(
                np.count_nonzero(candidate_failure_masks[:, position, :])
            ):
                raise ValueError("candidate failure count differs from retained failure masks")
            if comparator_failures[position] != int(
                np.count_nonzero(comparator_failure_masks[:, position, :])
            ):
                raise ValueError("comparator failure count differs from retained failure masks")
            if joint_failures[position] != int(np.count_nonzero(joint_failure[:, position, :])):
                raise ValueError("joint failure count differs from retained failure masks")
        attempts_per_environment = length * len(repeat_roster)
        for environment_position, record in enumerate(reliability):
            if record.paired_attempts != attempts_per_environment:
                raise ValueError("environment paired-attempt count differs from retained roster")
            if record.candidate_failures != int(
                np.count_nonzero(candidate_failure_masks[environment_position])
            ):
                raise ValueError("environment candidate-failure count differs from retained masks")
            if record.comparator_failures != int(
                np.count_nonzero(comparator_failure_masks[environment_position])
            ):
                raise ValueError("environment comparator-failure count differs from retained masks")
            if record.joint_failures != int(np.count_nonzero(joint_failure[environment_position])):
                raise ValueError("environment joint-failure count differs from retained masks")
        if sum(paired_attempts) != sum(record.paired_attempts for record in reliability):
            raise ValueError("environment paired-attempt totals are inconsistent")
        if sum(candidate_failures) != sum(record.candidate_failures for record in reliability):
            raise ValueError("environment candidate-failure totals are inconsistent")
        if sum(comparator_failures) != sum(record.comparator_failures for record in reliability):
            raise ValueError("environment comparator-failure totals are inconsistent")
        if sum(joint_failures) != sum(record.joint_failures for record in reliability):
            raise ValueError("environment joint-failure totals are inconsistent")
        if type(self.identity_records) is not InferenceIdentityRecords:
            raise TypeError("identity_records must be an exact InferenceIdentityRecords record")
        if self.metric_direction not in {"LOWER_IS_BETTER", "HIGHER_IS_BETTER"}:
            raise ValueError("unknown metric direction")
        if not math.isfinite(self.failed_score):
            raise ValueError("failed_score must be finite")
        parent_to_city: dict[str, str] = {}
        for parent, city in zip(parent_ids, city_ids, strict=True):
            previous = parent_to_city.setdefault(parent, city)
            if previous != city:
                raise ValueError("each parent cluster must be nested within exactly one city")
        _validate_scientific_design_roster(
            self.identity_records.scientific_design_record,
            scientific_unit_ids=unit_ids,
            parent_cluster_ids=parent_ids,
            city_ids=city_ids,
            repeat_roster=repeat_roster,
        )
        object.__setattr__(self, "values", values)
        object.__setattr__(self, "repeat_effects", repeat_effects)
        object.__setattr__(
            self,
            "environment_method_repeat_effects",
            environment_method_repeat_effects,
        )
        object.__setattr__(self, "environment_candidate_scores", environment_candidate_scores)
        object.__setattr__(self, "environment_comparator_scores", environment_comparator_scores)
        object.__setattr__(self, "candidate_failure_masks", candidate_failure_masks)
        object.__setattr__(self, "comparator_failure_masks", comparator_failure_masks)
        object.__setattr__(self, "scientific_unit_ids", unit_ids)
        object.__setattr__(self, "parent_cluster_ids", parent_ids)
        object.__setattr__(self, "city_ids", city_ids)
        object.__setattr__(self, "repeat_roster", repeat_roster)
        object.__setattr__(self, "paired_attempt_counts", paired_attempts)
        object.__setattr__(self, "candidate_failure_counts", candidate_failures)
        object.__setattr__(self, "comparator_failure_counts", comparator_failures)
        object.__setattr__(self, "joint_failure_counts", joint_failures)
        object.__setattr__(self, "environment_reliability", reliability)

    @property
    def scientific_design_sha256(self) -> str:
        return self.identity_records.scientific_design_sha256

    @property
    def method_pair_sha256(self) -> str:
        return self.identity_records.method_pair_sha256

    @property
    def metric_definition_sha256(self) -> str:
        return self.identity_records.metric_definition_sha256

    @property
    def n_scientific_units(self) -> int:
        return int(self.values.size)

    @property
    def candidate_failure_rate(self) -> float:
        return sum(self.candidate_failure_counts) / sum(self.paired_attempt_counts)

    @property
    def comparator_failure_rate(self) -> float:
        return sum(self.comparator_failure_counts) / sum(self.paired_attempt_counts)

    @property
    def joint_failure_rate(self) -> float:
        return sum(self.joint_failure_counts) / sum(self.paired_attempt_counts)

    @property
    def maximum_environment_candidate_failure_rate(self) -> float:
        return max(record.candidate_failure_rate for record in self.environment_reliability)

    @property
    def maximum_environment_comparator_failure_rate(self) -> float:
        return max(record.comparator_failure_rate for record in self.environment_reliability)


def _validated_identity_records_snapshot(
    records: InferenceIdentityRecords,
) -> InferenceIdentityRecords:
    if type(records) is not InferenceIdentityRecords:
        raise TypeError("identity_records must be an exact InferenceIdentityRecords record")
    return InferenceIdentityRecords(
        scientific_design_record=records.scientific_design_record,
        method_pair_record=records.method_pair_record,
        metric_definition_record=records.metric_definition_record,
    )


def _validated_paired_effects_snapshot(paired_effects: PairedEffects) -> PairedEffects:
    if type(paired_effects) is not PairedEffects:
        raise TypeError("paired_effects must be an exact PairedEffects record")
    return PairedEffects(
        values=paired_effects.values,
        candidate_scores=paired_effects.candidate_scores,
        comparator_scores=paired_effects.comparator_scores,
        candidate_failed=paired_effects.candidate_failed,
        comparator_failed=paired_effects.comparator_failed,
        failed_score=paired_effects.failed_score,
        metric_direction=paired_effects.metric_direction,
    )


def _validated_unit_effects_snapshot(unit_effects: UnitEffects) -> UnitEffects:
    """Defensively revalidate every evidence field at an inference boundary."""

    if type(unit_effects) is not UnitEffects:
        raise TypeError("unit_effects must be an exact UnitEffects record")
    reliability = tuple(unit_effects.environment_reliability)
    if any(type(record) is not EnvironmentReliability for record in reliability):
        raise TypeError("environment_reliability must contain exact records")
    reliability_snapshot = tuple(
        EnvironmentReliability(
            compute_environment_record=record.compute_environment_record,
            paired_attempts=record.paired_attempts,
            candidate_failures=record.candidate_failures,
            comparator_failures=record.comparator_failures,
            joint_failures=record.joint_failures,
        )
        for record in reliability
    )
    return UnitEffects(
        values=unit_effects.values,
        repeat_effects=unit_effects.repeat_effects,
        environment_method_repeat_effects=unit_effects.environment_method_repeat_effects,
        environment_candidate_scores=unit_effects.environment_candidate_scores,
        environment_comparator_scores=unit_effects.environment_comparator_scores,
        candidate_failure_masks=unit_effects.candidate_failure_masks,
        comparator_failure_masks=unit_effects.comparator_failure_masks,
        scientific_unit_ids=unit_effects.scientific_unit_ids,
        parent_cluster_ids=unit_effects.parent_cluster_ids,
        city_ids=unit_effects.city_ids,
        repeat_roster=unit_effects.repeat_roster,
        paired_attempt_counts=unit_effects.paired_attempt_counts,
        candidate_failure_counts=unit_effects.candidate_failure_counts,
        comparator_failure_counts=unit_effects.comparator_failure_counts,
        joint_failure_counts=unit_effects.joint_failure_counts,
        identity_records=_validated_identity_records_snapshot(unit_effects.identity_records),
        metric_direction=unit_effects.metric_direction,
        failed_score=unit_effects.failed_score,
        effect_kind=unit_effects.effect_kind,
        environment_reliability=reliability_snapshot,
    )


@dataclass(frozen=True, slots=True)
class ClusterMeanSummary:
    """CR1 cluster-robust inference for an intercept-only paired-effect model."""

    estimate: float
    standard_error: float
    confidence_interval_low: float
    confidence_interval_high: float
    confidence_level: float
    null_value: float
    two_sided_p_value: float
    degrees_of_freedom: int
    n_scientific_units: int
    n_inference_clusters: int
    cluster_level: ClusterLevel
    candidate_failure_rate: float
    comparator_failure_rate: float
    joint_failure_rate: float


@dataclass(frozen=True, slots=True)
class EquivalenceSummary:
    """Two one-sided tests for a machine-interaction equivalence margin."""

    estimate: float
    standard_error: float
    equivalence_margin: float
    interval_low: float
    interval_high: float
    interval_confidence_level: float
    lower_null_p_value: float
    upper_null_p_value: float
    alpha: float
    equivalent: bool
    degrees_of_freedom: int
    n_scientific_units: int
    n_inference_clusters: int
    cluster_level: ClusterLevel
    maximum_candidate_failure_rate: float
    maximum_comparator_failure_rate: float
    observed_maximum_environment_candidate_failure_rate: float
    observed_maximum_environment_comparator_failure_rate: float
    reliability_eligible: bool
    absolute_interaction_quantile: float
    maximum_absolute_interaction_at_quantile: float
    observed_absolute_interaction_quantile: float
    observed_maximum_absolute_unit_interaction: float
    heterogeneity_eligible: bool
    absolute_repeat_interaction_quantile: float
    maximum_absolute_repeat_interaction_at_quantile: float
    observed_absolute_repeat_interaction_quantile: float
    observed_maximum_absolute_repeat_interaction: float
    repeat_stability_eligible: bool


@dataclass(frozen=True, slots=True)
class SuperioritySummary:
    """One-sided cluster-robust test against a minimum important effect."""

    estimate: float
    standard_error: float
    minimum_effect: float
    lower_confidence_bound: float
    confidence_level: float
    p_value: float
    alpha: float
    superior: bool
    degrees_of_freedom: int
    n_scientific_units: int
    n_inference_clusters: int
    cluster_level: ClusterLevel
    maximum_candidate_failure_rate: float
    observed_candidate_failure_rate: float
    observed_comparator_failure_rate: float
    observed_joint_failure_rate: float
    observed_maximum_environment_candidate_failure_rate: float
    observed_maximum_environment_comparator_failure_rate: float
    reliability_eligible: bool


@dataclass(frozen=True, slots=True)
class FH1BrierDifferenceSummary:
    """Exact manuscript-to-internal sign mapping for the F-H1 Brier effect.

    The manuscript estimand is candidate Brier minus comparator Brier, for which
    negative values favour the candidate.  The generic implementation primitive
    uses comparator minus candidate so that positive values favour the candidate.
    These are exact additive inverses; the decision boundary is not silently
    re-oriented.
    """

    manuscript_candidate_minus_comparator_estimate: float
    internal_comparator_minus_candidate_estimate: float
    manuscript_negative_minimum_important_effect: float
    internal_positive_minimum_important_effect: float
    manuscript_upper_confidence_bound: float
    internal_lower_confidence_bound: float
    one_sided_p_value: float
    alpha: float
    benefit_established: bool
    internal_summary: SuperioritySummary

    @property
    def establishes_scientific_evidence_by_itself(self) -> bool:
        return False


@dataclass(frozen=True, slots=True)
class FH2RelativeCRPSDiagnosticSummary:
    """Diagnostic inference for the equal-parent-cluster F-H2 CRPS ratio.

    This summary is deliberately non-authorizing while the confirmatory
    finite-cluster method remains unresolved in the statistical analysis plan.
    """

    mean_candidate_crps: float
    mean_comparator_crps: float
    relative_crps_improvement: float
    standard_error: float
    lower_confidence_bound: float
    minimum_relative_improvement: float
    one_sided_p_value: float
    alpha: float
    diagnostic_margin_pass: bool
    n_parent_event_clusters: int
    n_inference_clusters: int
    degrees_of_freedom: int
    failed_score: float
    minimum_comparator_mean_crps_for_ratio: float
    candidate_failure_rate: float
    comparator_failure_rate: float

    @property
    def estimator(self) -> str:
        return "one_minus_mean_candidate_crps_over_mean_comparator_crps"

    @property
    def reference_variance(self) -> str:
        return "cluster_robust_delta_cr1_student_t_diagnostic_only"

    @property
    def confirmatory_inference_authorized(self) -> bool:
        return False

    @property
    def establishes_scientific_evidence_by_itself(self) -> bool:
        return False

    @property
    def verifies_upstream_collapse_or_evidence_bindings(self) -> bool:
        return False

    @property
    def input_scope(self) -> str:
        return "unverified_upstream_collapsed_parent_cluster_score_arrays"


@dataclass(frozen=True, slots=True)
class FH3RawInputConjunctiveSummary:
    """Structural conjunction of unbound F-H3 scalar and Boolean inputs."""

    itt_benefit_pass: bool
    all_soft_harm_noninferiority_pass: bool
    stress_suite_zero_hard_violations: bool
    target_operational_zero_hard_violations: bool
    target_operational_one_sided_risk_upper_bound: float
    frozen_maximum_acceptable_operational_risk: float
    operational_risk_upper_bound_pass: bool
    operational_exposure_count: int
    operational_risk_inputs_frozen: bool
    hard_safety_conjunction_pass: bool
    raw_input_structural_conjunction_pass: bool

    @property
    def stress_suite_establishes_operational_event_probability(self) -> bool:
        return False

    @property
    def establishes_scientific_evidence_by_itself(self) -> bool:
        return False

    @property
    def confirmatory_authorized(self) -> bool:
        return False

    @property
    def verifies_upstream_evidence_or_freeze_bindings(self) -> bool:
        return False


def direction_normalized_paired_effects(
    candidate_scores: ArrayLike,
    comparator_scores: ArrayLike,
    *,
    candidate_success: ArrayLike,
    comparator_success: ArrayLike,
    failed_score: float,
    metric_direction: MetricDirection,
) -> PairedEffects:
    """Create paired effects while retaining every registered failed run.

    A failed method receives the same pre-specified worst allowable score on the
    metric scale.  Thus a candidate-only failure cannot favour the candidate, a
    comparator-only failure cannot disadvantage it, and a joint failure is a
    retained zero contrast.  A one-sided failure can tie when a successful score
    lies exactly on the frozen failure-score boundary.  Successful scores must
    lie on the non-worse side of that boundary.
    """

    candidate = _one_dimensional_array("candidate_scores", candidate_scores)
    comparator = _one_dimensional_array("comparator_scores", comparator_scores)
    if comparator.shape != candidate.shape:
        raise ValueError("candidate_scores and comparator_scores must have identical shapes")
    candidate_ok = _boolean_array("candidate_success", candidate_success, candidate.shape)
    comparator_ok = _boolean_array("comparator_success", comparator_success, candidate.shape)
    if not math.isfinite(failed_score):
        raise ValueError("failed_score must be finite")
    if metric_direction not in {"LOWER_IS_BETTER", "HIGHER_IS_BETTER"}:
        raise ValueError("unknown metric direction")
    if not np.all(np.isfinite(candidate[candidate_ok])):
        raise ValueError("successful candidate scores must be finite")
    if not np.all(np.isfinite(comparator[comparator_ok])):
        raise ValueError("successful comparator scores must be finite")

    if metric_direction == "LOWER_IS_BETTER":
        if np.any(candidate[candidate_ok] > failed_score) or np.any(
            comparator[comparator_ok] > failed_score
        ):
            raise ValueError("failed_score must be no better than every successful score")
    elif np.any(candidate[candidate_ok] < failed_score) or np.any(
        comparator[comparator_ok] < failed_score
    ):
        raise ValueError("failed_score must be no better than every successful score")

    penalized_candidate = np.where(candidate_ok, candidate, failed_score)
    penalized_comparator = np.where(comparator_ok, comparator, failed_score)
    if metric_direction == "LOWER_IS_BETTER":
        effects = penalized_comparator - penalized_candidate
    else:
        effects = penalized_candidate - penalized_comparator
    return PairedEffects(
        values=np.asarray(effects, dtype=np.float64),
        candidate_scores=np.asarray(penalized_candidate, dtype=np.float64),
        comparator_scores=np.asarray(penalized_comparator, dtype=np.float64),
        candidate_failed=~candidate_ok,
        comparator_failed=~comparator_ok,
        failed_score=float(failed_score),
        metric_direction=metric_direction,
    )


def collapse_algorithmic_repeats(
    paired_effects: PairedEffects,
    *,
    scientific_unit_ids: Sequence[str],
    repeat_ids: Sequence[str],
    parent_cluster_ids: Sequence[str],
    city_ids: Sequence[str],
    identity_records: InferenceIdentityRecords,
    compute_environment_record: bytes,
) -> UnitEffects:
    """Average retained effects and bind exact identity-record bytes and failures."""

    paired_effects = _validated_paired_effects_snapshot(paired_effects)
    identity_records = _validated_identity_records_snapshot(identity_records)
    values = paired_effects.values
    length = int(values.size)
    units = _identifier_tuple("scientific_unit_ids", scientific_unit_ids, length)
    repeats = _identifier_tuple("repeat_ids", repeat_ids, length)
    parents = _identifier_tuple("parent_cluster_ids", parent_cluster_ids, length)
    cities = _identifier_tuple("city_ids", city_ids, length)
    if len(set(zip(units, repeats, strict=True))) != length:
        raise ValueError("each scientific-unit/repeat pair must be unique")

    grouped: dict[str, list[tuple[str, float, str, str, bool, bool, float, float]]] = {}
    for (
        unit,
        repeat,
        value,
        parent,
        city,
        candidate_failed,
        comparator_failed,
        candidate_score,
        comparator_score,
    ) in zip(
        units,
        repeats,
        values,
        parents,
        cities,
        paired_effects.candidate_failed,
        paired_effects.comparator_failed,
        paired_effects.candidate_scores,
        paired_effects.comparator_scores,
        strict=True,
    ):
        grouped.setdefault(unit, []).append(
            (
                repeat,
                float(value),
                parent,
                city,
                bool(candidate_failed),
                bool(comparator_failed),
                float(candidate_score),
                float(comparator_score),
            )
        )

    unit_order = tuple(sorted(grouped))
    common_roster: tuple[str, ...] | None = None
    collapsed_values: list[float] = []
    collapsed_repeat_effects: list[list[float]] = []
    collapsed_candidate_failure_masks: list[list[bool]] = []
    collapsed_comparator_failure_masks: list[list[bool]] = []
    collapsed_candidate_scores: list[list[float]] = []
    collapsed_comparator_scores: list[list[float]] = []
    collapsed_parents: list[str] = []
    collapsed_cities: list[str] = []
    paired_attempt_counts: list[int] = []
    candidate_failure_counts: list[int] = []
    comparator_failure_counts: list[int] = []
    joint_failure_counts: list[int] = []
    for unit in unit_order:
        records = sorted(grouped[unit], key=lambda row: row[0])
        roster = tuple(record[0] for record in records)
        if common_roster is None:
            common_roster = roster
        elif roster != common_roster:
            raise ValueError("all scientific units must have the same complete repeat roster")
        parent_set = {record[2] for record in records}
        city_set = {record[3] for record in records}
        if len(parent_set) != 1 or len(city_set) != 1:
            raise ValueError("cluster and city identifiers must be constant within each unit")
        repeat_values = [record[1] for record in records]
        collapsed_values.append(math.fsum(repeat_values) / len(records))
        collapsed_repeat_effects.append(repeat_values)
        collapsed_candidate_failure_masks.append([record[4] for record in records])
        collapsed_comparator_failure_masks.append([record[5] for record in records])
        collapsed_candidate_scores.append([record[6] for record in records])
        collapsed_comparator_scores.append([record[7] for record in records])
        collapsed_parents.append(next(iter(parent_set)))
        collapsed_cities.append(next(iter(city_set)))
        paired_attempt_counts.append(len(records))
        candidate_failure_counts.append(sum(record[4] for record in records))
        comparator_failure_counts.append(sum(record[5] for record in records))
        joint_failure_counts.append(sum(record[4] and record[5] for record in records))

    if common_roster is None:  # pragma: no cover - non-empty input establishes a roster
        raise AssertionError("repeat roster was not established")
    reliability = EnvironmentReliability(
        compute_environment_record=compute_environment_record,
        paired_attempts=paired_effects.n_pairs,
        candidate_failures=paired_effects.n_candidate_failed,
        comparator_failures=paired_effects.n_comparator_failed,
        joint_failures=paired_effects.n_both_failed,
    )

    return UnitEffects(
        values=np.asarray(collapsed_values, dtype=np.float64),
        repeat_effects=np.asarray(collapsed_repeat_effects, dtype=np.float64),
        environment_method_repeat_effects=np.asarray([collapsed_repeat_effects], dtype=np.float64),
        environment_candidate_scores=np.asarray([collapsed_candidate_scores], dtype=np.float64),
        environment_comparator_scores=np.asarray([collapsed_comparator_scores], dtype=np.float64),
        candidate_failure_masks=np.asarray([collapsed_candidate_failure_masks], dtype=np.bool_),
        comparator_failure_masks=np.asarray([collapsed_comparator_failure_masks], dtype=np.bool_),
        scientific_unit_ids=unit_order,
        parent_cluster_ids=tuple(collapsed_parents),
        city_ids=tuple(collapsed_cities),
        repeat_roster=common_roster,
        paired_attempt_counts=tuple(paired_attempt_counts),
        candidate_failure_counts=tuple(candidate_failure_counts),
        comparator_failure_counts=tuple(comparator_failure_counts),
        joint_failure_counts=tuple(joint_failure_counts),
        identity_records=identity_records,
        metric_direction=paired_effects.metric_direction,
        failed_score=paired_effects.failed_score,
        effect_kind="METHOD_EFFECT",
        environment_reliability=(reliability,),
    )


def paired_environment_interaction(
    reference_environment: UnitEffects,
    target_environment: UnitEffects,
) -> UnitEffects:
    """Return target-minus-reference method effects on exactly aligned units."""

    try:
        reference_environment = _validated_unit_effects_snapshot(reference_environment)
        target_environment = _validated_unit_effects_snapshot(target_environment)
    except TypeError as exc:
        raise TypeError("environment interaction inputs must be exact UnitEffects records") from exc
    if (
        reference_environment.effect_kind != "METHOD_EFFECT"
        or target_environment.effect_kind != "METHOD_EFFECT"
    ):
        raise ValueError("environment interaction inputs must be method effects")
    if (
        reference_environment.identity_records.scientific_design_record
        != target_environment.identity_records.scientific_design_record
    ):
        raise ValueError("scientific design identity differs across environments")
    if (
        reference_environment.identity_records.method_pair_record
        != target_environment.identity_records.method_pair_record
    ):
        raise ValueError("method-pair identity differs across environments")
    if (
        reference_environment.identity_records.metric_definition_record
        != target_environment.identity_records.metric_definition_record
        or reference_environment.metric_direction != target_environment.metric_direction
        or reference_environment.failed_score != target_environment.failed_score
    ):
        raise ValueError("metric definition, direction, or failed score differs")
    if (
        len(reference_environment.environment_reliability) != 1
        or len(target_environment.environment_reliability) != 1
    ):
        raise ValueError("each interaction input must contain exactly one compute environment")
    reference_environment_record = reference_environment.environment_reliability[
        0
    ].compute_environment_record
    target_environment_record = target_environment.environment_reliability[
        0
    ].compute_environment_record
    if reference_environment_record == target_environment_record:
        raise ValueError("reference and target compute-environment identities must differ")
    if reference_environment.repeat_roster != target_environment.repeat_roster:
        raise ValueError("algorithmic repeat roster differs across environments")

    reference_by_unit = {
        unit: position for position, unit in enumerate(reference_environment.scientific_unit_ids)
    }
    target_by_unit = {
        unit: position for position, unit in enumerate(target_environment.scientific_unit_ids)
    }
    if set(reference_by_unit) != set(target_by_unit):
        raise ValueError("reference and target environments must contain identical units")

    interactions: list[float] = []
    repeat_interactions: list[NDArray[np.float64]] = []
    parents: list[str] = []
    cities: list[str] = []
    attempts: list[int] = []
    candidate_failures: list[int] = []
    comparator_failures: list[int] = []
    joint_failures: list[int] = []
    for unit in reference_environment.scientific_unit_ids:
        reference_position = reference_by_unit[unit]
        target_position = target_by_unit[unit]
        reference_parent = reference_environment.parent_cluster_ids[reference_position]
        target_parent = target_environment.parent_cluster_ids[target_position]
        reference_city = reference_environment.city_ids[reference_position]
        target_city = target_environment.city_ids[target_position]
        if (reference_parent, reference_city) != (target_parent, target_city):
            raise ValueError("unit hierarchy differs across environments")
        repeat_interaction = (
            target_environment.repeat_effects[target_position]
            - reference_environment.repeat_effects[reference_position]
        )
        if not np.all(np.isfinite(repeat_interaction)):
            raise FloatingPointError("repeat-level environment interaction is non-finite")
        repeat_interactions.append(repeat_interaction)
        interactions.append(
            math.fsum(float(value) for value in repeat_interaction)
            / len(reference_environment.repeat_roster)
        )
        parents.append(reference_parent)
        cities.append(reference_city)
        attempts.append(
            reference_environment.paired_attempt_counts[reference_position]
            + target_environment.paired_attempt_counts[target_position]
        )
        candidate_failures.append(
            reference_environment.candidate_failure_counts[reference_position]
            + target_environment.candidate_failure_counts[target_position]
        )
        comparator_failures.append(
            reference_environment.comparator_failure_counts[reference_position]
            + target_environment.comparator_failure_counts[target_position]
        )
        joint_failures.append(
            reference_environment.joint_failure_counts[reference_position]
            + target_environment.joint_failure_counts[target_position]
        )
    return UnitEffects(
        values=np.asarray(interactions, dtype=np.float64),
        repeat_effects=np.asarray(repeat_interactions, dtype=np.float64),
        environment_method_repeat_effects=np.concatenate(
            (
                reference_environment.environment_method_repeat_effects,
                target_environment.environment_method_repeat_effects,
            ),
            axis=0,
        ),
        environment_candidate_scores=np.concatenate(
            (
                reference_environment.environment_candidate_scores,
                target_environment.environment_candidate_scores,
            ),
            axis=0,
        ),
        environment_comparator_scores=np.concatenate(
            (
                reference_environment.environment_comparator_scores,
                target_environment.environment_comparator_scores,
            ),
            axis=0,
        ),
        candidate_failure_masks=np.concatenate(
            (
                reference_environment.candidate_failure_masks,
                target_environment.candidate_failure_masks,
            ),
            axis=0,
        ),
        comparator_failure_masks=np.concatenate(
            (
                reference_environment.comparator_failure_masks,
                target_environment.comparator_failure_masks,
            ),
            axis=0,
        ),
        scientific_unit_ids=reference_environment.scientific_unit_ids,
        parent_cluster_ids=tuple(parents),
        city_ids=tuple(cities),
        repeat_roster=reference_environment.repeat_roster,
        paired_attempt_counts=tuple(attempts),
        candidate_failure_counts=tuple(candidate_failures),
        comparator_failure_counts=tuple(comparator_failures),
        joint_failure_counts=tuple(joint_failures),
        identity_records=reference_environment.identity_records,
        metric_direction=reference_environment.metric_direction,
        failed_score=reference_environment.failed_score,
        effect_kind="ENVIRONMENT_INTERACTION",
        environment_reliability=(
            reference_environment.environment_reliability[0],
            target_environment.environment_reliability[0],
        ),
    )


def _cluster_statistics(
    unit_effects: UnitEffects,
    *,
    cluster_level: ClusterLevel,
    minimum_clusters: int,
) -> tuple[float, float, int, int, UnitEffects]:
    unit_effects = _validated_unit_effects_snapshot(unit_effects)
    if isinstance(minimum_clusters, bool) or not isinstance(minimum_clusters, int):
        raise TypeError("minimum_clusters must be an integer")
    if minimum_clusters < 2:
        raise ValueError("minimum_clusters must be at least two")
    if cluster_level == "PARENT_CLUSTER":
        cluster_ids = unit_effects.parent_cluster_ids
    elif cluster_level == "CITY":
        cluster_ids = unit_effects.city_ids
    else:
        raise ValueError("unknown cluster level")

    unique_clusters = tuple(sorted(set(cluster_ids)))
    cluster_count = len(unique_clusters)
    if cluster_count < minimum_clusters:
        raise ValueError(
            f"only {cluster_count} inference clusters are available; "
            f"the pre-specified minimum is {minimum_clusters}"
        )
    try:
        estimate = math.fsum(float(value) for value in unit_effects.values) / len(
            unit_effects.values
        )
    except OverflowError as exc:
        raise FloatingPointError("cluster mean overflowed") from exc
    if not math.isfinite(estimate):
        raise FloatingPointError("cluster mean is non-finite")
    influence_sums = []
    for cluster in unique_clusters:
        try:
            influence = math.fsum(
                float(value) - estimate
                for value, identifier in zip(unit_effects.values, cluster_ids, strict=True)
                if identifier == cluster
            )
        except OverflowError as exc:
            raise FloatingPointError("cluster influence sum overflowed") from exc
        if not math.isfinite(influence):
            raise FloatingPointError("cluster influence sum is non-finite")
        influence_sums.append(influence)
    squared_influences = [value * value for value in influence_sums]
    if not all(math.isfinite(value) for value in squared_influences):
        raise FloatingPointError("cluster influence square overflowed")
    variance = (
        cluster_count
        / (cluster_count - 1)
        * math.fsum(squared_influences)
        / (len(unit_effects.values) ** 2)
    )
    if not math.isfinite(variance) or variance < 0.0:
        raise FloatingPointError("cluster-robust variance is invalid")
    standard_error = math.sqrt(variance)
    if not math.isfinite(standard_error):
        raise FloatingPointError("cluster-robust standard error is non-finite")
    return estimate, standard_error, cluster_count - 1, cluster_count, unit_effects


def _two_sided_p_value(estimate: float, standard_error: float, null: float, df: int) -> float:
    if standard_error == 0.0:
        return 1.0 if estimate == null else 0.0
    statistic = abs((estimate - null) / standard_error)
    if not math.isfinite(statistic):
        raise FloatingPointError("two-sided test statistic is non-finite")
    return float(2.0 * stats.t.sf(statistic, df=df))


def _failure_rate_limit(name: str, value: float) -> float:
    if not math.isfinite(value) or not 0.0 <= value < 1.0:
        raise ValueError(f"{name} must be finite and lie in [0, 1)")
    return float(value)


def cluster_robust_paired_mean(
    unit_effects: UnitEffects,
    *,
    cluster_level: ClusterLevel,
    minimum_clusters: int,
    confidence_level: float = 0.95,
    null_value: float = 0.0,
) -> ClusterMeanSummary:
    """Estimate a unit-weighted mean with a CR1 cluster-robust t interval."""

    if not 0.0 < confidence_level < 1.0:
        raise ValueError("confidence_level must lie strictly between zero and one")
    if not math.isfinite(null_value):
        raise ValueError("null_value must be finite")
    estimate, standard_error, degrees_of_freedom, cluster_count, unit_effects = _cluster_statistics(
        unit_effects,
        cluster_level=cluster_level,
        minimum_clusters=minimum_clusters,
    )
    critical = float(stats.t.ppf(0.5 + confidence_level / 2.0, df=degrees_of_freedom))
    half_width = critical * standard_error
    if not math.isfinite(critical) or not math.isfinite(half_width):
        raise FloatingPointError("cluster-robust confidence interval is non-finite")
    return ClusterMeanSummary(
        estimate=estimate,
        standard_error=standard_error,
        confidence_interval_low=estimate - half_width,
        confidence_interval_high=estimate + half_width,
        confidence_level=confidence_level,
        null_value=float(null_value),
        two_sided_p_value=_two_sided_p_value(
            estimate, standard_error, float(null_value), degrees_of_freedom
        ),
        degrees_of_freedom=degrees_of_freedom,
        n_scientific_units=unit_effects.n_scientific_units,
        n_inference_clusters=cluster_count,
        cluster_level=cluster_level,
        candidate_failure_rate=unit_effects.candidate_failure_rate,
        comparator_failure_rate=unit_effects.comparator_failure_rate,
        joint_failure_rate=unit_effects.joint_failure_rate,
    )


def clustered_equivalence_test(
    interaction_effects: UnitEffects,
    *,
    equivalence_margin: float,
    cluster_level: ClusterLevel,
    minimum_clusters: int,
    maximum_candidate_failure_rate: float,
    maximum_comparator_failure_rate: float,
    absolute_interaction_quantile: float,
    maximum_absolute_interaction_at_quantile: float,
    absolute_repeat_interaction_quantile: float,
    maximum_absolute_repeat_interaction_at_quantile: float,
    alpha: float,
) -> EquivalenceSummary:
    """Apply TOST to method-by-compute-environment interaction effects.

    Equivalence is established only when both one-sided null hypotheses are
    rejected.  A non-significant difference test is never used as evidence of
    equivalence.
    """

    if not math.isfinite(equivalence_margin) or equivalence_margin <= 0.0:
        raise ValueError("equivalence_margin must be finite and strictly positive")
    if not 0.0 < alpha < 0.5:
        raise ValueError("alpha must lie strictly between zero and one half")
    candidate_failure_limit = _failure_rate_limit(
        "maximum_candidate_failure_rate", maximum_candidate_failure_rate
    )
    comparator_failure_limit = _failure_rate_limit(
        "maximum_comparator_failure_rate", maximum_comparator_failure_rate
    )
    if not math.isfinite(absolute_interaction_quantile) or not (
        0.0 < absolute_interaction_quantile <= 1.0
    ):
        raise ValueError("absolute_interaction_quantile must lie in (0, 1]")
    if (
        not math.isfinite(maximum_absolute_interaction_at_quantile)
        or maximum_absolute_interaction_at_quantile <= 0.0
    ):
        raise ValueError("maximum_absolute_interaction_at_quantile must be finite and positive")
    if not math.isfinite(absolute_repeat_interaction_quantile) or not (
        0.0 < absolute_repeat_interaction_quantile <= 1.0
    ):
        raise ValueError("absolute_repeat_interaction_quantile must lie in (0, 1]")
    if (
        not math.isfinite(maximum_absolute_repeat_interaction_at_quantile)
        or maximum_absolute_repeat_interaction_at_quantile <= 0.0
    ):
        raise ValueError(
            "maximum_absolute_repeat_interaction_at_quantile must be finite and positive"
        )
    estimate, standard_error, degrees_of_freedom, cluster_count, interaction_effects = (
        _cluster_statistics(
            interaction_effects,
            cluster_level=cluster_level,
            minimum_clusters=minimum_clusters,
        )
    )
    if (
        interaction_effects.effect_kind != "ENVIRONMENT_INTERACTION"
        or len(interaction_effects.environment_reliability) != 2
    ):
        raise ValueError("machine-interaction equivalence requires exactly two environments")
    if standard_error == 0.0:
        lower_p = 0.0 if estimate > -equivalence_margin else 1.0
        upper_p = 0.0 if estimate < equivalence_margin else 1.0
    else:
        lower_statistic = (estimate + equivalence_margin) / standard_error
        upper_statistic = (estimate - equivalence_margin) / standard_error
        if not math.isfinite(lower_statistic) or not math.isfinite(upper_statistic):
            raise FloatingPointError("equivalence test statistic is non-finite")
        lower_p = float(stats.t.sf(lower_statistic, df=degrees_of_freedom))
        upper_p = float(stats.t.cdf(upper_statistic, df=degrees_of_freedom))
    critical = float(stats.t.ppf(1.0 - alpha, df=degrees_of_freedom))
    half_width = critical * standard_error
    interval_low = estimate - half_width
    interval_high = estimate + half_width
    if not all(
        math.isfinite(value) for value in (critical, half_width, interval_low, interval_high)
    ):
        raise FloatingPointError("equivalence interval is non-finite")
    observed_candidate_failure_rate = interaction_effects.maximum_environment_candidate_failure_rate
    observed_comparator_failure_rate = (
        interaction_effects.maximum_environment_comparator_failure_rate
    )
    reliability_eligible = bool(
        observed_candidate_failure_rate <= candidate_failure_limit
        and observed_comparator_failure_rate <= comparator_failure_limit
    )
    absolute_interactions = np.abs(interaction_effects.values)
    observed_interaction_quantile = float(
        np.quantile(
            absolute_interactions,
            absolute_interaction_quantile,
            method="inverted_cdf",
        )
    )
    observed_maximum_interaction = float(np.max(absolute_interactions))
    heterogeneity_eligible = bool(
        observed_interaction_quantile <= maximum_absolute_interaction_at_quantile
    )
    absolute_repeat_interactions = np.abs(interaction_effects.repeat_effects).reshape(-1)
    observed_repeat_interaction_quantile = float(
        np.quantile(
            absolute_repeat_interactions,
            absolute_repeat_interaction_quantile,
            method="inverted_cdf",
        )
    )
    observed_maximum_repeat_interaction = float(np.max(absolute_repeat_interactions))
    repeat_stability_eligible = bool(
        observed_repeat_interaction_quantile <= maximum_absolute_repeat_interaction_at_quantile
    )
    equivalent = bool(
        reliability_eligible
        and heterogeneity_eligible
        and repeat_stability_eligible
        and lower_p < alpha
        and upper_p < alpha
        and interval_low > -equivalence_margin
        and interval_high < equivalence_margin
    )
    return EquivalenceSummary(
        estimate=estimate,
        standard_error=standard_error,
        equivalence_margin=float(equivalence_margin),
        interval_low=interval_low,
        interval_high=interval_high,
        interval_confidence_level=1.0 - 2.0 * alpha,
        lower_null_p_value=lower_p,
        upper_null_p_value=upper_p,
        alpha=float(alpha),
        equivalent=equivalent,
        degrees_of_freedom=degrees_of_freedom,
        n_scientific_units=interaction_effects.n_scientific_units,
        n_inference_clusters=cluster_count,
        cluster_level=cluster_level,
        maximum_candidate_failure_rate=candidate_failure_limit,
        maximum_comparator_failure_rate=comparator_failure_limit,
        observed_maximum_environment_candidate_failure_rate=observed_candidate_failure_rate,
        observed_maximum_environment_comparator_failure_rate=observed_comparator_failure_rate,
        reliability_eligible=reliability_eligible,
        absolute_interaction_quantile=float(absolute_interaction_quantile),
        maximum_absolute_interaction_at_quantile=float(maximum_absolute_interaction_at_quantile),
        observed_absolute_interaction_quantile=observed_interaction_quantile,
        observed_maximum_absolute_unit_interaction=observed_maximum_interaction,
        heterogeneity_eligible=heterogeneity_eligible,
        absolute_repeat_interaction_quantile=float(absolute_repeat_interaction_quantile),
        maximum_absolute_repeat_interaction_at_quantile=float(
            maximum_absolute_repeat_interaction_at_quantile
        ),
        observed_absolute_repeat_interaction_quantile=(observed_repeat_interaction_quantile),
        observed_maximum_absolute_repeat_interaction=(observed_maximum_repeat_interaction),
        repeat_stability_eligible=repeat_stability_eligible,
    )


def clustered_superiority_test(
    unit_effects: UnitEffects,
    *,
    minimum_effect: float,
    cluster_level: ClusterLevel,
    minimum_clusters: int,
    maximum_candidate_failure_rate: float,
    alpha: float,
) -> SuperioritySummary:
    """Test whether a positive candidate effect exceeds a frozen minimum effect."""

    if not math.isfinite(minimum_effect) or minimum_effect < 0.0:
        raise ValueError("minimum_effect must be finite and non-negative for superiority")
    if not 0.0 < alpha < 0.5:
        raise ValueError("alpha must lie strictly between zero and one half")
    candidate_failure_limit = _failure_rate_limit(
        "maximum_candidate_failure_rate", maximum_candidate_failure_rate
    )
    estimate, standard_error, degrees_of_freedom, cluster_count, unit_effects = _cluster_statistics(
        unit_effects,
        cluster_level=cluster_level,
        minimum_clusters=minimum_clusters,
    )
    if (
        unit_effects.effect_kind != "METHOD_EFFECT"
        or len(unit_effects.environment_reliability) != 1
    ):
        raise ValueError("candidate superiority requires exactly one compute environment")
    if standard_error == 0.0:
        p_value = 0.0 if estimate > minimum_effect else 1.0
    else:
        statistic = (estimate - minimum_effect) / standard_error
        if not math.isfinite(statistic):
            raise FloatingPointError("superiority test statistic is non-finite")
        p_value = float(stats.t.sf(statistic, df=degrees_of_freedom))
    critical = float(stats.t.ppf(1.0 - alpha, df=degrees_of_freedom))
    lower_bound = estimate - critical * standard_error
    if not math.isfinite(critical) or not math.isfinite(lower_bound):
        raise FloatingPointError("superiority confidence bound is non-finite")
    observed_candidate_failure_rate = unit_effects.maximum_environment_candidate_failure_rate
    reliability_eligible = observed_candidate_failure_rate <= candidate_failure_limit
    superior = bool(reliability_eligible and p_value < alpha and lower_bound > minimum_effect)
    return SuperioritySummary(
        estimate=estimate,
        standard_error=standard_error,
        minimum_effect=float(minimum_effect),
        lower_confidence_bound=lower_bound,
        confidence_level=1.0 - alpha,
        p_value=p_value,
        alpha=float(alpha),
        superior=superior,
        degrees_of_freedom=degrees_of_freedom,
        n_scientific_units=unit_effects.n_scientific_units,
        n_inference_clusters=cluster_count,
        cluster_level=cluster_level,
        maximum_candidate_failure_rate=candidate_failure_limit,
        observed_candidate_failure_rate=unit_effects.candidate_failure_rate,
        observed_comparator_failure_rate=unit_effects.comparator_failure_rate,
        observed_joint_failure_rate=unit_effects.joint_failure_rate,
        observed_maximum_environment_candidate_failure_rate=observed_candidate_failure_rate,
        observed_maximum_environment_comparator_failure_rate=(
            unit_effects.maximum_environment_comparator_failure_rate
        ),
        reliability_eligible=reliability_eligible,
    )


def fh1_brier_difference_superiority_test(
    unit_effects: UnitEffects,
    *,
    minimum_brier_reduction: float,
    cluster_level: ClusterLevel,
    minimum_clusters: int,
    maximum_candidate_failure_rate: float,
    alpha: float,
) -> FH1BrierDifferenceSummary:
    """Test F-H1 without hiding the manuscript effect's negative orientation.

    For Brier score, ``unit_effects`` must use the lower-is-better internal
    primitive ``comparator - candidate``.  If ``delta`` denotes the manuscript
    effect ``candidate - comparator`` and ``m`` the positive minimum important
    Brier reduction, the exact hypotheses are ``H0: delta >= -m`` versus
    ``H1: delta < -m``.  They are equivalent to the internal hypotheses
    ``H0: -delta <= m`` versus ``H1: -delta > m``.
    """

    if (
        isinstance(minimum_brier_reduction, bool)
        or not math.isfinite(minimum_brier_reduction)
        or not (0.0 <= minimum_brier_reduction < 1.0)
    ):
        raise ValueError("minimum_brier_reduction must be finite and lie in [0, 1)")
    snapshot = _validated_unit_effects_snapshot(unit_effects)
    if snapshot.metric_direction != "LOWER_IS_BETTER":
        raise ValueError("F-H1 Brier inference requires a lower-is-better score")
    if snapshot.identity_records.metric_definition_record != FH1_BRIER_METRIC_DEFINITION_RECORD:
        raise ValueError("F-H1 requires the exact canonical Brier metric-definition record")
    if snapshot.failed_score != 1.0:
        raise ValueError("F-H1 canonical Brier inference requires failed_score exactly equal to 1")
    for retained_scores in (
        snapshot.environment_candidate_scores,
        snapshot.environment_comparator_scores,
    ):
        if np.any((retained_scores < 0.0) | (retained_scores > 1.0)):
            raise ValueError("all retained F-H1 Brier scores must lie in [0, 1]")
    internal = clustered_superiority_test(
        snapshot,
        minimum_effect=minimum_brier_reduction,
        cluster_level=cluster_level,
        minimum_clusters=minimum_clusters,
        maximum_candidate_failure_rate=maximum_candidate_failure_rate,
        alpha=alpha,
    )
    manuscript_estimate = -internal.estimate
    manuscript_upper_bound = -internal.lower_confidence_bound
    manuscript_boundary = -internal.minimum_effect
    benefit = bool(
        internal.superior
        and manuscript_upper_bound < manuscript_boundary
        and manuscript_estimate == -internal.estimate
    )
    return FH1BrierDifferenceSummary(
        manuscript_candidate_minus_comparator_estimate=manuscript_estimate,
        internal_comparator_minus_candidate_estimate=internal.estimate,
        manuscript_negative_minimum_important_effect=manuscript_boundary,
        internal_positive_minimum_important_effect=internal.minimum_effect,
        manuscript_upper_confidence_bound=manuscript_upper_bound,
        internal_lower_confidence_bound=internal.lower_confidence_bound,
        one_sided_p_value=internal.p_value,
        alpha=internal.alpha,
        benefit_established=benefit,
        internal_summary=internal,
    )


def fh2_equal_parent_cluster_relative_crps_diagnostic(
    candidate_parent_cluster_crps: ArrayLike,
    comparator_parent_cluster_crps: ArrayLike,
    *,
    candidate_success: ArrayLike,
    comparator_success: ArrayLike,
    failed_score: float,
    parent_event_cluster_ids: Sequence[str],
    inference_cluster_ids: Sequence[str],
    minimum_relative_improvement: float,
    minimum_comparator_mean_crps_for_ratio: float,
    minimum_inference_clusters: int,
    alpha: float,
) -> FH2RelativeCRPSDiagnosticSummary:
    """Estimate F-H2 as one minus the ratio of equal-cluster mean CRPS.

    Inputs contain exactly one already-collapsed score per parent event cluster.
    Duplicate parent identifiers are rejected, preventing interval rows from being
    passed to this scientific-unit estimator.  Failures receive the same supplied
    worst score before the two equal-weight means are computed.  The returned
    CR1/delta-method t bound is diagnostic only; it cannot substitute for the
    unresolved confirmatory finite-cluster method.
    """

    candidate = _one_dimensional_array(
        "candidate_parent_cluster_crps", candidate_parent_cluster_crps
    )
    comparator = _one_dimensional_array(
        "comparator_parent_cluster_crps", comparator_parent_cluster_crps
    )
    if comparator.shape != candidate.shape:
        raise ValueError("candidate and comparator parent-cluster CRPS must align")
    candidate_ok = _boolean_array("candidate_success", candidate_success, candidate.shape)
    comparator_ok = _boolean_array("comparator_success", comparator_success, candidate.shape)
    parent_ids = _identifier_tuple(
        "parent_event_cluster_ids", parent_event_cluster_ids, int(candidate.size)
    )
    if len(set(parent_ids)) != len(parent_ids):
        raise ValueError("F-H2 requires exactly one collapsed row per parent event cluster")
    outer_ids = _identifier_tuple(
        "inference_cluster_ids", inference_cluster_ids, int(candidate.size)
    )
    if isinstance(minimum_inference_clusters, bool) or not isinstance(
        minimum_inference_clusters, int
    ):
        raise TypeError("minimum_inference_clusters must be an integer")
    if minimum_inference_clusters < 2:
        raise ValueError("minimum_inference_clusters must be at least two")
    unique_outer = tuple(sorted(set(outer_ids)))
    if len(unique_outer) < minimum_inference_clusters:
        raise ValueError(
            f"only {len(unique_outer)} inference clusters are available; "
            f"the pre-specified minimum is {minimum_inference_clusters}"
        )
    if not math.isfinite(failed_score) or failed_score < 0.0:
        raise ValueError("failed_score must be finite and non-negative on the CRPS scale")
    if not np.all(np.isfinite(candidate[candidate_ok])) or np.any(candidate[candidate_ok] < 0.0):
        raise ValueError("successful candidate CRPS values must be finite and non-negative")
    if not np.all(np.isfinite(comparator[comparator_ok])) or np.any(
        comparator[comparator_ok] < 0.0
    ):
        raise ValueError("successful comparator CRPS values must be finite and non-negative")
    if np.any(candidate[candidate_ok] > failed_score) or np.any(
        comparator[comparator_ok] > failed_score
    ):
        raise ValueError("failed_score must be no better than every successful CRPS value")
    if not math.isfinite(minimum_relative_improvement) or not (
        0.0 <= minimum_relative_improvement < 1.0
    ):
        raise ValueError("minimum_relative_improvement must be finite and lie in [0, 1)")
    if (
        not math.isfinite(minimum_comparator_mean_crps_for_ratio)
        or minimum_comparator_mean_crps_for_ratio <= 0.0
    ):
        raise ValueError(
            "minimum_comparator_mean_crps_for_ratio must be finite and strictly positive"
        )
    if not 0.0 < alpha < 0.5:
        raise ValueError("alpha must lie strictly between zero and one half")

    penalized_candidate = np.where(candidate_ok, candidate, failed_score)
    penalized_comparator = np.where(comparator_ok, comparator, failed_score)
    n_clusters = int(candidate.size)
    try:
        candidate_mean = math.fsum(float(value) for value in penalized_candidate) / n_clusters
        comparator_mean = math.fsum(float(value) for value in penalized_comparator) / n_clusters
    except OverflowError as exc:
        raise FloatingPointError("F-H2 parent-cluster CRPS mean overflowed") from exc
    if not math.isfinite(candidate_mean) or not math.isfinite(comparator_mean):
        raise FloatingPointError("F-H2 parent-cluster CRPS mean is non-finite")
    if comparator_mean <= 0.0:
        raise ValueError(
            "mean comparator CRPS must be strictly positive; a non-positive denominator "
            "cannot support an F-H2 relative-improvement claim"
        )
    if comparator_mean <= minimum_comparator_mean_crps_for_ratio:
        raise ValueError(
            "mean comparator CRPS does not exceed the pre-specified denominator-separation "
            "threshold required for the draft delta diagnostic"
        )

    relative_improvement = 1.0 - candidate_mean / comparator_mean
    gradient_candidate = -1.0 / comparator_mean
    gradient_comparator = candidate_mean / (comparator_mean**2)
    with np.errstate(over="ignore", invalid="ignore"):
        unit_influence = gradient_candidate * (penalized_candidate - candidate_mean) + (
            gradient_comparator * (penalized_comparator - comparator_mean)
        )
    if not math.isfinite(relative_improvement) or not np.all(np.isfinite(unit_influence)):
        raise FloatingPointError("F-H2 ratio estimate or delta influence is non-finite")
    cluster_sums = []
    for cluster_id in unique_outer:
        try:
            cluster_sum = math.fsum(
                float(value)
                for value, observed_id in zip(unit_influence, outer_ids, strict=True)
                if observed_id == cluster_id
            )
        except OverflowError as exc:
            raise FloatingPointError("F-H2 cluster influence sum overflowed") from exc
        if not math.isfinite(cluster_sum):
            raise FloatingPointError("F-H2 cluster influence sum is non-finite")
        cluster_sums.append(cluster_sum)
    outer_count = len(unique_outer)
    try:
        variance = (
            outer_count
            / (outer_count - 1)
            * math.fsum(value * value for value in cluster_sums)
            / (n_clusters**2)
        )
    except OverflowError as exc:
        raise FloatingPointError("F-H2 diagnostic variance overflowed") from exc
    if not math.isfinite(variance) or variance < 0.0:
        raise FloatingPointError("F-H2 diagnostic variance is invalid")
    standard_error = math.sqrt(variance)
    degrees_of_freedom = outer_count - 1
    if standard_error == 0.0:
        p_value = 0.0 if relative_improvement > minimum_relative_improvement else 1.0
    else:
        statistic = (relative_improvement - minimum_relative_improvement) / standard_error
        if not math.isfinite(statistic):
            raise FloatingPointError("F-H2 diagnostic test statistic is non-finite")
        p_value = float(stats.t.sf(statistic, df=degrees_of_freedom))
    critical = float(stats.t.ppf(1.0 - alpha, df=degrees_of_freedom))
    lower_bound = relative_improvement - critical * standard_error
    if not math.isfinite(critical) or not math.isfinite(lower_bound):
        raise FloatingPointError("F-H2 diagnostic confidence bound is non-finite")
    diagnostic_pass = bool(p_value < alpha and lower_bound > minimum_relative_improvement)
    return FH2RelativeCRPSDiagnosticSummary(
        mean_candidate_crps=candidate_mean,
        mean_comparator_crps=comparator_mean,
        relative_crps_improvement=relative_improvement,
        standard_error=standard_error,
        lower_confidence_bound=lower_bound,
        minimum_relative_improvement=float(minimum_relative_improvement),
        one_sided_p_value=p_value,
        alpha=float(alpha),
        diagnostic_margin_pass=diagnostic_pass,
        n_parent_event_clusters=n_clusters,
        n_inference_clusters=outer_count,
        degrees_of_freedom=degrees_of_freedom,
        failed_score=float(failed_score),
        minimum_comparator_mean_crps_for_ratio=float(minimum_comparator_mean_crps_for_ratio),
        candidate_failure_rate=float(np.count_nonzero(~candidate_ok) / n_clusters),
        comparator_failure_rate=float(np.count_nonzero(~comparator_ok) / n_clusters),
    )


def _fh3_hard_event_counts(name: str, values: Mapping[str, int]) -> dict[str, int]:
    if not isinstance(values, Mapping) or set(values) != FH3_HARD_SAFETY_ENDPOINTS:
        raise ValueError(f"{name} must contain exactly the five F-H3 hard-safety endpoints")
    counts = dict(values)
    if any(
        isinstance(value, bool) or not isinstance(value, int) or value < 0
        for value in counts.values()
    ):
        raise ValueError(f"{name} values must be non-negative integer event counts")
    return counts


def fh3_raw_input_structural_conjunction(
    *,
    itt_benefit_pass: bool,
    all_soft_harm_noninferiority_pass: bool,
    stress_suite_hard_event_counts: Mapping[str, int],
    target_operational_hard_event_counts: Mapping[str, int],
    target_operational_one_sided_risk_upper_bound: float,
    maximum_acceptable_operational_risk: float,
    operational_exposure_count: int,
    maximum_acceptable_operational_risk_frozen_by_independent_roles: bool,
    operational_exposure_definition_frozen: bool,
    operational_dependence_and_confidence_method_frozen: bool,
) -> FH3RawInputConjunctiveSummary:
    """Check an unbound, non-authorizing F-H3 input conjunction.

    This pure function does not bind or verify upstream evidence, frozen analysis
    records, safety review, or scientific authorization.  A zero-violation stress
    suite is only a deterministic coverage check.  It does
    not estimate target-operational event probability.  In the target operational
    distribution, even zero observed events require a cluster-aware one-sided risk
    upper bound no larger than a prospectively frozen ``p_max``.  Any observed hard
    violation fails F-H3 and cannot be offset by benefit or soft-harm performance.
    """

    for name, value in (
        ("itt_benefit_pass", itt_benefit_pass),
        ("all_soft_harm_noninferiority_pass", all_soft_harm_noninferiority_pass),
        (
            "maximum_acceptable_operational_risk_frozen_by_independent_roles",
            maximum_acceptable_operational_risk_frozen_by_independent_roles,
        ),
        ("operational_exposure_definition_frozen", operational_exposure_definition_frozen),
        (
            "operational_dependence_and_confidence_method_frozen",
            operational_dependence_and_confidence_method_frozen,
        ),
    ):
        if type(value) is not bool:
            raise TypeError(f"{name} must be boolean")
    stress_counts = _fh3_hard_event_counts(
        "stress_suite_hard_event_counts", stress_suite_hard_event_counts
    )
    operational_counts = _fh3_hard_event_counts(
        "target_operational_hard_event_counts", target_operational_hard_event_counts
    )
    if (
        isinstance(target_operational_one_sided_risk_upper_bound, bool)
        or not math.isfinite(target_operational_one_sided_risk_upper_bound)
        or not 0.0 <= target_operational_one_sided_risk_upper_bound <= 1.0
    ):
        raise ValueError("target operational one-sided risk upper bound must lie in [0, 1]")
    if (
        isinstance(maximum_acceptable_operational_risk, bool)
        or not math.isfinite(maximum_acceptable_operational_risk)
        or not 0.0 <= maximum_acceptable_operational_risk < 1.0
    ):
        raise ValueError("maximum acceptable operational risk must lie in [0, 1)")
    if (
        isinstance(operational_exposure_count, bool)
        or not isinstance(operational_exposure_count, int)
        or operational_exposure_count < 1
    ):
        raise ValueError("operational_exposure_count must be a positive integer")
    if any(value > operational_exposure_count for value in operational_counts.values()):
        raise ValueError(
            "each target-operational hard-event count must not exceed the bound exposure count"
        )

    stress_zero = not any(stress_counts.values())
    operational_zero = not any(operational_counts.values())
    risk_inputs_frozen = bool(
        maximum_acceptable_operational_risk_frozen_by_independent_roles
        and operational_exposure_definition_frozen
        and operational_dependence_and_confidence_method_frozen
    )
    risk_bound_pass = bool(
        risk_inputs_frozen
        and target_operational_one_sided_risk_upper_bound <= maximum_acceptable_operational_risk
    )
    hard_safety_pass = bool(stress_zero and operational_zero and risk_bound_pass)
    conjunctive_pass = bool(
        itt_benefit_pass and all_soft_harm_noninferiority_pass and hard_safety_pass
    )
    return FH3RawInputConjunctiveSummary(
        itt_benefit_pass=itt_benefit_pass,
        all_soft_harm_noninferiority_pass=all_soft_harm_noninferiority_pass,
        stress_suite_zero_hard_violations=stress_zero,
        target_operational_zero_hard_violations=operational_zero,
        target_operational_one_sided_risk_upper_bound=float(
            target_operational_one_sided_risk_upper_bound
        ),
        frozen_maximum_acceptable_operational_risk=float(maximum_acceptable_operational_risk),
        operational_risk_upper_bound_pass=risk_bound_pass,
        operational_exposure_count=operational_exposure_count,
        operational_risk_inputs_frozen=risk_inputs_frozen,
        hard_safety_conjunction_pass=hard_safety_pass,
        raw_input_structural_conjunction_pass=conjunctive_pass,
    )


def holm_adjust(p_values: ArrayLike) -> NDArray[np.float64]:
    """Return Holm step-down adjusted p values in original order."""

    values = _one_dimensional_array("p_values", p_values)
    if not np.all(np.isfinite(values)) or np.any((values < 0.0) | (values > 1.0)):
        raise ValueError("p_values must be finite and lie in [0, 1]")
    order = np.argsort(values, kind="stable")
    adjusted = np.empty(values.shape, dtype=np.float64)
    running_maximum = 0.0
    count = len(values)
    for rank, position in enumerate(order):
        candidate = min(1.0, (count - rank) * float(values[position]))
        running_maximum = max(running_maximum, candidate)
        adjusted[position] = running_maximum
    return _immutable_float_copy(adjusted)
