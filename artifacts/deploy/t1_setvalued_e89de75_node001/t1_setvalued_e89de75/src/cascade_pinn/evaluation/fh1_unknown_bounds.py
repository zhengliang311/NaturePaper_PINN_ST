"""Sharp finite-roster bounds for F-H1 endpoint outcomes recorded as UNKNOWN.

This module is deliberately separate from the primary Brier materializer.  The
primary materializer continues to reject a roster containing any UNKNOWN
endpoint.  Here, UNKNOWN events retain their registered denominators and are
assigned the two possible binary outcomes only to form a non-authorizing,
finite-roster partial-identification diagnostic.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from types import MappingProxyType
from typing import Any, Final

from .fh1_score_bridge import (
    EndpointValidationInput,
    FH1ScoreBridgeError,
    FH1ScoreBridgeManifest,
    FH1ScoreDesign,
    FrozenAlgorithmicRepeatRoster,
    LandmarkValidationInput,
    PairedProbabilityValidationInput,
    ProbabilityResultStatus,
    materialize_cluster_brier_diagnostic,
    validate_score_bridge_manifest,
)
from .paired_inference import FH1_BRIER_METRIC_DEFINITION_RECORD
from .spillback_endpoint import EndpointState

UNKNOWN_ENDPOINT_BOUNDS_SCHEMA_VERSION: Final = "FH1-UNKNOWN-ENDPOINT-BOUNDS-v0.1"
ARTIFACT_PURPOSE: Final = "VERIFIER_ONLY_NON_AUTHORIZING_PARTIAL_IDENTIFICATION"
ABSOLUTE_BINARY64_TOLERANCE_HEX: Final = "0x1.0000000000000p-46"
ABSOLUTE_BINARY64_TOLERANCE: Final = float.fromhex(ABSOLUTE_BINARY64_TOLERANCE_HEX)
MAX_EVENTS: Final = 25_000
MAX_PAIRED_RECORDS: Final = 25_000
MAX_CANONICAL_BYTES: Final = 64 * 1024 * 1024

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_PROVENANCE = object()

_AUTHORITY_FLAGS: Final = MappingProxyType(
    {
        "confirmatory_use_authorized": False,
        "cross_city_inference_authorized": False,
        "endpoint_adjudication_externally_verified": False,
        "finite_population_generalization_authorized": False,
        "formal_missing_outcome_strategy_frozen": False,
        "formal_score_established": False,
        "parent_event_cluster_assignment_verified": False,
        "research_authorized": False,
        "research_use_authorized": False,
        "sampling_uncertainty_inference_authorized": False,
        "scientific_claim_established": False,
        "screened_master_roster_external_completeness_verified": False,
    }
)

_REASON_CODES: Final = (
    "CITY_MAPPING_EXTERNAL_BINDING_NOT_VERIFIED",
    "CROSS_CITY_POOLING_RULE_NOT_FROZEN",
    "ENDPOINT_ADJUDICATION_NOT_EXTERNALLY_VERIFIED",
    "FINITE_REGISTERED_ROSTER_ONLY_NO_POPULATION_GENERALIZATION",
    "MACHINE_ENVIRONMENT_MUST_REMAIN_AN_EXTERNAL_STRATUM",
    "METHOD_PAIR_AND_REPEAT_ROSTER_NOT_CONFIRMATORILY_FROZEN",
    "PARENT_EVENT_CLUSTER_ASSIGNMENT_NOT_EXTERNALLY_VERIFIED",
    "PRIMARY_UNKNOWN_ENDPOINT_STRATEGY_NOT_PROSPECTIVELY_FROZEN",
    "RESEARCH_AND_CONFIRMATORY_USE_NOT_AUTHORIZED",
    "SAMPLING_UNCERTAINTY_NOT_IMPLEMENTED_NOT_AUTHORIZED",
    "SCREENED_MASTER_ROSTER_EXTERNAL_COMPLETENESS_NOT_VERIFIED",
)

_ASSUMPTIONS: Final = {
    "binary_outcome_support": [EndpointState.NO.value, EndpointState.YES.value],
    "cross_event_outcome_constraints": None,
    "endpoint_rate_constraint": None,
    "finite_registered_roster_only": True,
    "fixed_nonnegative_linear_aggregation_weights": True,
    "fixed_prediction_and_failure_records": True,
    "independent_assignment_per_unknown_event_permitted": True,
    "same_event_outcome_shared_across_methods": True,
    "same_event_outcome_shared_across_repeats": True,
    "sharpness_scope": "NO_ASSUMPTION_BINARY_OUTCOMES_ON_FIXED_REGISTERED_ROSTER",
    "unknown_is_failure": False,
    "unknown_is_no": False,
    "unknown_rows_may_be_dropped": False,
}

_AGGREGATION: Final = {
    "binary64_absolute_compatibility_tolerance": ABSOLUTE_BINARY64_TOLERANCE_HEX,
    "city_specific_rows_primary": True,
    "city_weighting_in_cross_city_description": "EQUAL",
    "componentwise_score_byte_identity_guaranteed": False,
    "contrast_arithmetic": "EVENT_CONTRAST_FIRST_LINEAR_REDUCTION",
    "event_weighting_within_parent_cluster": "EQUAL",
    "failed_prediction_loss": "PRESPECIFIED_MAXIMUM_LOSS_ONE",
    "legacy_component_reduction_compatibility": (
        "NUMERICALLY_EQUIVALENT_WITHIN_FIXED_ABSOLUTE_TOLERANCE"
    ),
    "parent_cluster_weighting_in_city": "EQUAL",
    "parent_cluster_weighting_in_global_description": "EQUAL",
    "pooled_description_can_override_city_rows": False,
    "relative_compatibility_tolerance": "0x0.0p+0",
    "repeat_weighting_within_event": "EQUAL",
    "reported_loss_label": "FAILURE_PENALIZED_BRIER_LOSS_DIFFERENCE_BOUNDS",
    "valid_prediction_loss": "BINARY_BRIER_LOSS",
}


def _canonical_bytes(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _exact_keys(value: object, keys: set[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise FH1ScoreBridgeError(f"{name} has an unexpected schema")
    return value


def _require_exact_tree(value: object, expected: object, *, name: str) -> None:
    """Compare JSON trees without allowing bool/int or subclass equivalence."""

    if type(value) is not type(expected):
        raise TypeError(f"{name} has an inexact JSON scalar or container type")
    if type(expected) is dict:
        observed_dict = value
        expected_dict = expected
        if set(observed_dict) != set(expected_dict):
            raise FH1ScoreBridgeError(f"{name} has an unexpected schema")
        for key in expected_dict:
            _require_exact_tree(observed_dict[key], expected_dict[key], name=f"{name}.{key}")
        return
    if type(expected) is list:
        observed_list = value
        expected_list = expected
        if len(observed_list) != len(expected_list):
            raise FH1ScoreBridgeError(f"{name} has an unexpected array length")
        for index, (observed_item, expected_item) in enumerate(
            zip(observed_list, expected_list, strict=True)
        ):
            _require_exact_tree(observed_item, expected_item, name=f"{name}[{index}]")
        return
    if value != expected:
        raise FH1ScoreBridgeError(f"{name} drifted")


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact Boolean")
    return value


def _exact_int(value: object, *, name: str, minimum: int, maximum: int) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if not minimum <= value <= maximum:
        raise FH1ScoreBridgeError(f"{name} must lie in [{minimum}, {maximum}]")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise FH1ScoreBridgeError(f"{name} is not a safe identifier")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise FH1ScoreBridgeError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _finite_hex(
    value: object,
    *,
    name: str,
    minimum: float,
    maximum: float,
) -> float:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    try:
        parsed = float.fromhex(value)
    except ValueError as exc:
        raise FH1ScoreBridgeError(f"{name} is not binary64 hexadecimal text") from exc
    if not math.isfinite(parsed) or parsed.hex() != value:
        raise FH1ScoreBridgeError(f"{name} must be canonical finite binary64 hexadecimal text")
    if parsed == 0.0 and math.copysign(1.0, parsed) < 0.0:
        raise FH1ScoreBridgeError(f"{name} cannot be negative zero")
    if not minimum <= parsed <= maximum:
        raise FH1ScoreBridgeError(f"{name} is outside [{minimum}, {maximum}]")
    return parsed


def _hex(value: float, *, name: str, minimum: float = -1.0, maximum: float = 1.0) -> str:
    if not math.isfinite(value) or not minimum <= value <= maximum:
        raise FH1ScoreBridgeError(f"{name} is outside its finite mathematical range")
    if value == 0.0:
        value = 0.0
    return value.hex()


def _mean(values: list[float]) -> float:
    if not values:
        raise FH1ScoreBridgeError("cannot average an empty bounds stratum")
    return math.fsum(values) / len(values)


def _direction(lower: float, upper: float) -> str:
    if lower == 0.0 and upper == 0.0:
        return "EXACT_TIE"
    if upper < -ABSOLUTE_BINARY64_TOLERANCE:
        return "BENEFIT_FOR_ALL_BINARY_ASSIGNMENTS"
    if lower > ABSOLUTE_BINARY64_TOLERANCE:
        return "HARM_FOR_ALL_BINARY_ASSIGNMENTS"
    return "DIRECTION_INDETERMINATE_WITH_NUMERICAL_NEUTRAL_BAND"


def _loss(status: ProbabilityResultStatus, probability: float | None, outcome: float) -> float:
    if status is ProbabilityResultStatus.FAILED:
        if probability is not None:  # validation upstream should already make this impossible
            raise FH1ScoreBridgeError("failed prediction unexpectedly carries a probability")
        return 1.0
    if probability is None:
        raise FH1ScoreBridgeError("valid prediction is missing a probability")
    return (probability - outcome) ** 2


def _attainers(state: EndpointState, no_value: float, yes_value: float) -> tuple[str, str]:
    if state is EndpointState.NO:
        return EndpointState.NO.value, EndpointState.NO.value
    if state is EndpointState.YES:
        return EndpointState.YES.value, EndpointState.YES.value
    if no_value <= yes_value:
        lower = EndpointState.NO.value
    else:
        lower = EndpointState.YES.value
    if no_value >= yes_value:
        upper = EndpointState.NO.value
    else:
        upper = EndpointState.YES.value
    return lower, upper


def _event_extrema(
    state: EndpointState, no_value: float, yes_value: float
) -> tuple[float, float, str, str]:
    lower_state, upper_state = _attainers(state, no_value, yes_value)
    if state is EndpointState.NO:
        return no_value, no_value, lower_state, upper_state
    if state is EndpointState.YES:
        return yes_value, yes_value, lower_state, upper_state
    return min(no_value, yes_value), max(no_value, yes_value), lower_state, upper_state


_EVENT_KEYS = {
    "candidate_failure_count",
    "candidate_minus_comparator_if_no_binary64_hex",
    "candidate_minus_comparator_if_yes_binary64_hex",
    "candidate_minus_comparator_lower_binary64_hex",
    "candidate_minus_comparator_upper_binary64_hex",
    "candidate_only_failure_count",
    "city_id",
    "comparator_failure_count",
    "comparator_only_failure_count",
    "endpoint_state",
    "event_id",
    "interval_width_binary64_hex",
    "joint_failure_count",
    "lower_attaining_endpoint_state",
    "paired_attempt_count",
    "parent_event_cluster_id",
    "relative_direction_with_numerical_neutral_band",
    "upper_attaining_endpoint_state",
}


def _validate_event_row(row: object) -> dict[str, Any]:
    row = _exact_keys(row, _EVENT_KEYS, name="unknown-bounds event row")
    for field in ("event_id", "parent_event_cluster_id", "city_id"):
        _identifier(row[field], name=f"event row {field}")
    try:
        state = EndpointState(row["endpoint_state"])
    except (TypeError, ValueError) as exc:
        raise FH1ScoreBridgeError("event row endpoint state is invalid") from exc
    attempts = _exact_int(
        row["paired_attempt_count"],
        name="event paired attempts",
        minimum=1,
        maximum=MAX_PAIRED_RECORDS,
    )
    counts: dict[str, int] = {}
    for field in (
        "candidate_failure_count",
        "candidate_only_failure_count",
        "comparator_failure_count",
        "comparator_only_failure_count",
        "joint_failure_count",
    ):
        counts[field] = _exact_int(row[field], name=f"event {field}", minimum=0, maximum=attempts)
    if (
        counts["candidate_failure_count"]
        != counts["candidate_only_failure_count"] + counts["joint_failure_count"]
        or counts["comparator_failure_count"]
        != counts["comparator_only_failure_count"] + counts["joint_failure_count"]
        or counts["candidate_only_failure_count"]
        + counts["comparator_only_failure_count"]
        + counts["joint_failure_count"]
        > attempts
    ):
        raise FH1ScoreBridgeError("event failure-category accounting drifted")
    no_value = _finite_hex(
        row["candidate_minus_comparator_if_no_binary64_hex"],
        name="event contrast if NO",
        minimum=-1.0,
        maximum=1.0,
    )
    yes_value = _finite_hex(
        row["candidate_minus_comparator_if_yes_binary64_hex"],
        name="event contrast if YES",
        minimum=-1.0,
        maximum=1.0,
    )
    lower = _finite_hex(
        row["candidate_minus_comparator_lower_binary64_hex"],
        name="event lower bound",
        minimum=-1.0,
        maximum=1.0,
    )
    upper = _finite_hex(
        row["candidate_minus_comparator_upper_binary64_hex"],
        name="event upper bound",
        minimum=-1.0,
        maximum=1.0,
    )
    width = _finite_hex(
        row["interval_width_binary64_hex"],
        name="event interval width",
        minimum=0.0,
        maximum=2.0,
    )
    expected_lower, expected_upper, lower_state, upper_state = _event_extrema(
        state, no_value, yes_value
    )
    expected = {
        "candidate_minus_comparator_lower_binary64_hex": _hex(
            expected_lower, name="expected event lower"
        ),
        "candidate_minus_comparator_upper_binary64_hex": _hex(
            expected_upper, name="expected event upper"
        ),
        "interval_width_binary64_hex": _hex(
            expected_upper - expected_lower,
            name="expected event width",
            minimum=0.0,
            maximum=2.0,
        ),
        "lower_attaining_endpoint_state": lower_state,
        "upper_attaining_endpoint_state": upper_state,
        "relative_direction_with_numerical_neutral_band": _direction(
            expected_lower, expected_upper
        ),
    }
    for field, value in expected.items():
        if row[field] != value:
            raise FH1ScoreBridgeError(f"event bounds arithmetic drifted: {field}")
    if upper < lower or width != upper - lower:
        raise FH1ScoreBridgeError("event interval ordering drifted")
    return row


_AGGREGATE_KEYS = {
    "admitted_event_count",
    "candidate_failure_count",
    "candidate_minus_comparator_lower_binary64_hex",
    "candidate_minus_comparator_upper_binary64_hex",
    "candidate_only_failure_count",
    "city_id",
    "comparator_failure_count",
    "comparator_only_failure_count",
    "endpoint_no_count",
    "endpoint_unknown_count",
    "endpoint_yes_count",
    "interval_width_binary64_hex",
    "joint_failure_count",
    "paired_attempt_count",
    "parent_event_cluster_id",
    "relative_direction_with_numerical_neutral_band",
}


def _aggregate_row(
    *,
    cluster_id: str,
    city_id: str,
    event_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    lower = _mean(
        [float.fromhex(row["candidate_minus_comparator_lower_binary64_hex"]) for row in event_rows]
    )
    upper = _mean(
        [float.fromhex(row["candidate_minus_comparator_upper_binary64_hex"]) for row in event_rows]
    )
    states = Counter(row["endpoint_state"] for row in event_rows)
    return {
        "admitted_event_count": len(event_rows),
        "candidate_failure_count": sum(row["candidate_failure_count"] for row in event_rows),
        "candidate_minus_comparator_lower_binary64_hex": _hex(lower, name="cluster lower"),
        "candidate_minus_comparator_upper_binary64_hex": _hex(upper, name="cluster upper"),
        "candidate_only_failure_count": sum(
            row["candidate_only_failure_count"] for row in event_rows
        ),
        "city_id": city_id,
        "comparator_failure_count": sum(row["comparator_failure_count"] for row in event_rows),
        "comparator_only_failure_count": sum(
            row["comparator_only_failure_count"] for row in event_rows
        ),
        "endpoint_no_count": states[EndpointState.NO.value],
        "endpoint_unknown_count": states[EndpointState.UNKNOWN.value],
        "endpoint_yes_count": states[EndpointState.YES.value],
        "interval_width_binary64_hex": _hex(
            upper - lower, name="cluster width", minimum=0.0, maximum=2.0
        ),
        "joint_failure_count": sum(row["joint_failure_count"] for row in event_rows),
        "paired_attempt_count": sum(row["paired_attempt_count"] for row in event_rows),
        "parent_event_cluster_id": cluster_id,
        "relative_direction_with_numerical_neutral_band": _direction(lower, upper),
    }


def _cluster_rows_from_events(event_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in event_rows:
        grouped[row["parent_event_cluster_id"]].append(row)
    result: list[dict[str, Any]] = []
    for cluster_id in sorted(grouped):
        rows = grouped[cluster_id]
        cities = {row["city_id"] for row in rows}
        if len(cities) != 1:
            raise FH1ScoreBridgeError("one parent event cluster cannot span multiple cities")
        result.append(
            _aggregate_row(
                cluster_id=cluster_id,
                city_id=next(iter(cities)),
                event_rows=rows,
            )
        )
    return result


def _validate_cluster_row(row: object) -> dict[str, Any]:
    row = _exact_keys(row, _AGGREGATE_KEYS, name="unknown-bounds cluster row")
    _identifier(row["parent_event_cluster_id"], name="cluster id")
    _identifier(row["city_id"], name="cluster city id")
    event_count = _exact_int(
        row["admitted_event_count"], name="cluster event count", minimum=1, maximum=MAX_EVENTS
    )
    attempts = _exact_int(
        row["paired_attempt_count"],
        name="cluster paired attempts",
        minimum=event_count,
        maximum=MAX_PAIRED_RECORDS,
    )
    for field in (
        "candidate_failure_count",
        "candidate_only_failure_count",
        "comparator_failure_count",
        "comparator_only_failure_count",
        "joint_failure_count",
    ):
        _exact_int(row[field], name=f"cluster {field}", minimum=0, maximum=attempts)
    endpoint_total = 0
    for field in ("endpoint_no_count", "endpoint_unknown_count", "endpoint_yes_count"):
        endpoint_total += _exact_int(
            row[field], name=f"cluster {field}", minimum=0, maximum=event_count
        )
    if endpoint_total != event_count:
        raise FH1ScoreBridgeError("cluster endpoint counts do not close")
    lower = _finite_hex(
        row["candidate_minus_comparator_lower_binary64_hex"],
        name="cluster lower",
        minimum=-1.0,
        maximum=1.0,
    )
    upper = _finite_hex(
        row["candidate_minus_comparator_upper_binary64_hex"],
        name="cluster upper",
        minimum=-1.0,
        maximum=1.0,
    )
    width = _finite_hex(
        row["interval_width_binary64_hex"],
        name="cluster width",
        minimum=0.0,
        maximum=2.0,
    )
    if lower > upper or row["interval_width_binary64_hex"] != _hex(
        upper - lower, name="cluster expected width", minimum=0.0, maximum=2.0
    ):
        raise FH1ScoreBridgeError("cluster interval ordering drifted")
    if width != upper - lower:
        raise FH1ScoreBridgeError("cluster width arithmetic drifted")
    if row["relative_direction_with_numerical_neutral_band"] != _direction(lower, upper):
        raise FH1ScoreBridgeError("cluster direction drifted")
    return row


_CITY_KEYS = (_AGGREGATE_KEYS - {"parent_event_cluster_id"}) | {"parent_event_cluster_count"}


def _city_rows_from_clusters(cluster_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in cluster_rows:
        grouped[row["city_id"]].append(row)
    result: list[dict[str, Any]] = []
    for city_id in sorted(grouped):
        rows = grouped[city_id]
        lower = _mean(
            [float.fromhex(row["candidate_minus_comparator_lower_binary64_hex"]) for row in rows]
        )
        upper = _mean(
            [float.fromhex(row["candidate_minus_comparator_upper_binary64_hex"]) for row in rows]
        )
        result.append(
            {
                "admitted_event_count": sum(row["admitted_event_count"] for row in rows),
                "candidate_failure_count": sum(row["candidate_failure_count"] for row in rows),
                "candidate_minus_comparator_lower_binary64_hex": _hex(lower, name="city lower"),
                "candidate_minus_comparator_upper_binary64_hex": _hex(upper, name="city upper"),
                "candidate_only_failure_count": sum(
                    row["candidate_only_failure_count"] for row in rows
                ),
                "city_id": city_id,
                "comparator_failure_count": sum(row["comparator_failure_count"] for row in rows),
                "comparator_only_failure_count": sum(
                    row["comparator_only_failure_count"] for row in rows
                ),
                "endpoint_no_count": sum(row["endpoint_no_count"] for row in rows),
                "endpoint_unknown_count": sum(row["endpoint_unknown_count"] for row in rows),
                "endpoint_yes_count": sum(row["endpoint_yes_count"] for row in rows),
                "interval_width_binary64_hex": _hex(
                    upper - lower, name="city width", minimum=0.0, maximum=2.0
                ),
                "joint_failure_count": sum(row["joint_failure_count"] for row in rows),
                "paired_attempt_count": sum(row["paired_attempt_count"] for row in rows),
                "parent_event_cluster_count": len(rows),
                "relative_direction_with_numerical_neutral_band": _direction(lower, upper),
            }
        )
    return result


def _validate_city_row(row: object) -> dict[str, Any]:
    row = _exact_keys(row, _CITY_KEYS, name="unknown-bounds city row")
    _identifier(row["city_id"], name="city id")
    clusters = _exact_int(
        row["parent_event_cluster_count"],
        name="city cluster count",
        minimum=1,
        maximum=MAX_EVENTS,
    )
    events = _exact_int(
        row["admitted_event_count"],
        name="city event count",
        minimum=clusters,
        maximum=MAX_EVENTS,
    )
    attempts = _exact_int(
        row["paired_attempt_count"],
        name="city paired attempts",
        minimum=events,
        maximum=MAX_PAIRED_RECORDS,
    )
    for field in (
        "candidate_failure_count",
        "candidate_only_failure_count",
        "comparator_failure_count",
        "comparator_only_failure_count",
        "joint_failure_count",
    ):
        _exact_int(row[field], name=f"city {field}", minimum=0, maximum=attempts)
    endpoint_total = sum(
        _exact_int(row[field], name=f"city {field}", minimum=0, maximum=events)
        for field in ("endpoint_no_count", "endpoint_unknown_count", "endpoint_yes_count")
    )
    if endpoint_total != events:
        raise FH1ScoreBridgeError("city endpoint counts do not close")
    lower = _finite_hex(
        row["candidate_minus_comparator_lower_binary64_hex"],
        name="city lower",
        minimum=-1.0,
        maximum=1.0,
    )
    upper = _finite_hex(
        row["candidate_minus_comparator_upper_binary64_hex"],
        name="city upper",
        minimum=-1.0,
        maximum=1.0,
    )
    _finite_hex(
        row["interval_width_binary64_hex"],
        name="city width",
        minimum=0.0,
        maximum=2.0,
    )
    if lower > upper or row["interval_width_binary64_hex"] != _hex(
        upper - lower, name="city expected width", minimum=0.0, maximum=2.0
    ):
        raise FH1ScoreBridgeError("city interval arithmetic drifted")
    if row["relative_direction_with_numerical_neutral_band"] != _direction(lower, upper):
        raise FH1ScoreBridgeError("city direction drifted")
    return row


def _summary_from_rows(
    event_rows: list[dict[str, Any]],
    cluster_rows: list[dict[str, Any]],
    city_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    cluster_lower = _mean(
        [
            float.fromhex(row["candidate_minus_comparator_lower_binary64_hex"])
            for row in cluster_rows
        ]
    )
    cluster_upper = _mean(
        [
            float.fromhex(row["candidate_minus_comparator_upper_binary64_hex"])
            for row in cluster_rows
        ]
    )
    city_lower = _mean(
        [float.fromhex(row["candidate_minus_comparator_lower_binary64_hex"]) for row in city_rows]
    )
    city_upper = _mean(
        [float.fromhex(row["candidate_minus_comparator_upper_binary64_hex"]) for row in city_rows]
    )
    state_counts = Counter(row["endpoint_state"] for row in event_rows)
    directions = Counter(row["relative_direction_with_numerical_neutral_band"] for row in city_rows)
    return {
        "admitted_event_count": len(event_rows),
        "benefit_for_all_assignments_city_count": directions["BENEFIT_FOR_ALL_BINARY_ASSIGNMENTS"],
        "candidate_failure_count": sum(row["candidate_failure_count"] for row in event_rows),
        "candidate_minus_comparator_cluster_equal_lower_binary64_hex": _hex(
            cluster_lower, name="global cluster-equal lower"
        ),
        "candidate_minus_comparator_cluster_equal_upper_binary64_hex": _hex(
            cluster_upper, name="global cluster-equal upper"
        ),
        "candidate_minus_comparator_cross_city_equal_lower_binary64_hex": _hex(
            city_lower, name="cross-city-equal lower"
        ),
        "candidate_minus_comparator_cross_city_equal_upper_binary64_hex": _hex(
            city_upper, name="cross-city-equal upper"
        ),
        "candidate_only_failure_count": sum(
            row["candidate_only_failure_count"] for row in event_rows
        ),
        "city_count": len(city_rows),
        "cluster_equal_interval_width_binary64_hex": _hex(
            cluster_upper - cluster_lower,
            name="global cluster-equal width",
            minimum=0.0,
            maximum=2.0,
        ),
        "cluster_equal_relative_direction_with_numerical_neutral_band": _direction(
            cluster_lower, cluster_upper
        ),
        "comparator_failure_count": sum(row["comparator_failure_count"] for row in event_rows),
        "comparator_only_failure_count": sum(
            row["comparator_only_failure_count"] for row in event_rows
        ),
        "cross_city_equal_interval_width_binary64_hex": _hex(
            city_upper - city_lower,
            name="cross-city-equal width",
            minimum=0.0,
            maximum=2.0,
        ),
        "cross_city_equal_relative_direction_with_numerical_neutral_band": _direction(
            city_lower, city_upper
        ),
        "direction_indeterminate_city_count": directions[
            "DIRECTION_INDETERMINATE_WITH_NUMERICAL_NEUTRAL_BAND"
        ],
        "endpoint_no_count": state_counts[EndpointState.NO.value],
        "endpoint_unknown_count": state_counts[EndpointState.UNKNOWN.value],
        "endpoint_yes_count": state_counts[EndpointState.YES.value],
        "exact_tie_city_count": directions["EXACT_TIE"],
        "harm_for_all_assignments_city_count": directions["HARM_FOR_ALL_BINARY_ASSIGNMENTS"],
        "joint_failure_count": sum(row["joint_failure_count"] for row in event_rows),
        "opposite_strict_city_directions_present": (
            directions["BENEFIT_FOR_ALL_BINARY_ASSIGNMENTS"] > 0
            and directions["HARM_FOR_ALL_BINARY_ASSIGNMENTS"] > 0
        ),
        "paired_attempt_count": sum(row["paired_attempt_count"] for row in event_rows),
        "parent_event_cluster_count": len(cluster_rows),
    }


_SUMMARY_KEYS = {
    "admitted_event_count",
    "benefit_for_all_assignments_city_count",
    "candidate_failure_count",
    "candidate_minus_comparator_cluster_equal_lower_binary64_hex",
    "candidate_minus_comparator_cluster_equal_upper_binary64_hex",
    "candidate_minus_comparator_cross_city_equal_lower_binary64_hex",
    "candidate_minus_comparator_cross_city_equal_upper_binary64_hex",
    "candidate_only_failure_count",
    "city_count",
    "cluster_equal_interval_width_binary64_hex",
    "cluster_equal_relative_direction_with_numerical_neutral_band",
    "comparator_failure_count",
    "comparator_only_failure_count",
    "cross_city_equal_interval_width_binary64_hex",
    "cross_city_equal_relative_direction_with_numerical_neutral_band",
    "direction_indeterminate_city_count",
    "endpoint_no_count",
    "endpoint_unknown_count",
    "endpoint_yes_count",
    "exact_tie_city_count",
    "harm_for_all_assignments_city_count",
    "joint_failure_count",
    "opposite_strict_city_directions_present",
    "paired_attempt_count",
    "parent_event_cluster_count",
}


def _compatibility_payload(
    *,
    unknown_count: int,
    diagnostic_sha256: str | None,
    discrepancies: list[float],
) -> dict[str, Any]:
    if unknown_count:
        return {
            "absolute_tolerance_binary64_hex": ABSOLUTE_BINARY64_TOLERANCE_HEX,
            "applicable": False,
            "componentwise_score_byte_identity_guaranteed": False,
            "legacy_cluster_brier_diagnostic_sha256": None,
            "maximum_absolute_discrepancy_binary64_hex": None,
            "relative_tolerance_binary64_hex": "0x0.0p+0",
            "status": "NOT_APPLICABLE_ENDPOINT_UNKNOWN_PRESENT",
        }
    if diagnostic_sha256 is None or not discrepancies:
        raise FH1ScoreBridgeError("all-binary compatibility requires a legacy diagnostic")
    maximum = max(discrepancies)
    if maximum > ABSOLUTE_BINARY64_TOLERANCE:
        raise FH1ScoreBridgeError("linear contrast reducer exceeds legacy absolute tolerance")
    return {
        "absolute_tolerance_binary64_hex": ABSOLUTE_BINARY64_TOLERANCE_HEX,
        "applicable": True,
        "componentwise_score_byte_identity_guaranteed": False,
        "legacy_cluster_brier_diagnostic_sha256": diagnostic_sha256,
        "maximum_absolute_discrepancy_binary64_hex": _hex(
            maximum, name="legacy maximum discrepancy", minimum=0.0, maximum=2.0
        ),
        "relative_tolerance_binary64_hex": "0x0.0p+0",
        "status": "NUMERICALLY_EQUIVALENT_WITHIN_ABSOLUTE_TOLERANCE",
    }


class FH1UnknownEndpointBounds:
    """Factory-issued finite-roster partial-identification diagnostic."""

    __slots__ = ("_bounds_sha256", "_canonical_bytes", "_provenance")

    def __new__(cls, *_args: object, **_kwargs: object) -> FH1UnknownEndpointBounds:
        raise TypeError("FH1UnknownEndpointBounds instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("FH1UnknownEndpointBounds is immutable")

    @property
    def bounds_sha256(self) -> str:
        _validated_payload(self)
        return self._bounds_sha256

    @property
    def event_rows(self) -> tuple[dict[str, Any], ...]:
        rows = _validated_payload(self)["event_rows"]
        return tuple(json.loads(json.dumps(row)) for row in rows)

    @property
    def cluster_rows(self) -> tuple[dict[str, Any], ...]:
        rows = _validated_payload(self)["cluster_rows"]
        return tuple(json.loads(json.dumps(row)) for row in rows)

    @property
    def city_rows(self) -> tuple[dict[str, Any], ...]:
        rows = _validated_payload(self)["city_rows"]
        return tuple(json.loads(json.dumps(row)) for row in rows)

    @property
    def summary(self) -> dict[str, Any]:
        return json.loads(json.dumps(_validated_payload(self)["summary"]))

    @property
    def all_binary_legacy_compatibility(self) -> dict[str, Any]:
        """Return the record; its upstream digest binding requires full replay validation."""

        value = _validated_payload(self)["all_binary_legacy_compatibility"]
        return json.loads(json.dumps(value))

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_payload(self)["reason_codes"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    @property
    def establishes_scientific_evidence_by_itself(self) -> bool:
        _validated_payload(self)
        return False

    def canonical_json_bytes(self) -> bytes:
        _validated_payload(self)
        return bytes(self._canonical_bytes)


def _artifact_payload(bounds: FH1UnknownEndpointBounds) -> dict[str, Any]:
    if type(bounds) is not FH1UnknownEndpointBounds:
        raise TypeError("bounds must have exact type FH1UnknownEndpointBounds")
    try:
        raw = bounds._canonical_bytes
        provenance = bounds._provenance
        digest = bounds._bounds_sha256
    except AttributeError as exc:
        raise FH1ScoreBridgeError("bounds artifact is not factory issued") from exc
    if type(raw) is not bytes or len(raw) > MAX_CANONICAL_BYTES:
        raise FH1ScoreBridgeError("bounds canonical bytes are invalid or oversized")
    if provenance is not _PROVENANCE:
        raise FH1ScoreBridgeError("bounds artifact provenance is invalid")
    _digest(digest, name="bounds digest")
    if digest != _sha256(raw):
        raise FH1ScoreBridgeError("bounds digest does not match canonical bytes")
    try:
        payload = json.loads(raw.decode("utf-8"))
        canonical = _canonical_bytes(payload)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise FH1ScoreBridgeError("bounds bytes are not valid canonical JSON") from exc
    if type(payload) is not dict or canonical != raw:
        raise FH1ScoreBridgeError("bounds bytes are not canonical JSON")
    return payload


def _validated_payload(bounds: FH1UnknownEndpointBounds) -> dict[str, Any]:
    payload = _exact_keys(
        _artifact_payload(bounds),
        {
            "aggregation",
            "all_binary_legacy_compatibility",
            "assumptions",
            "authority",
            "city_rows",
            "cluster_rows",
            "endpoint_roster_sha256",
            "event_rows",
            "inference",
            "landmark_manifest_sha256",
            "metric_definition_sha256",
            "prediction_roster_sha256",
            "purpose",
            "reason_codes",
            "repeat_roster_sha256",
            "schema_version",
            "score_bridge_manifest_sha256",
            "score_design_sha256",
            "summary",
        },
        name="F-H1 unknown-endpoint bounds",
    )
    if payload["schema_version"] != UNKNOWN_ENDPOINT_BOUNDS_SCHEMA_VERSION:
        raise FH1ScoreBridgeError("unsupported unknown-endpoint-bounds schema")
    if payload["purpose"] != ARTIFACT_PURPOSE:
        raise FH1ScoreBridgeError("unknown-endpoint-bounds purpose drifted")
    for field in (
        "endpoint_roster_sha256",
        "landmark_manifest_sha256",
        "metric_definition_sha256",
        "prediction_roster_sha256",
        "repeat_roster_sha256",
        "score_bridge_manifest_sha256",
        "score_design_sha256",
    ):
        _digest(payload[field], name=f"bounds {field}")
    if payload["metric_definition_sha256"] != _sha256(FH1_BRIER_METRIC_DEFINITION_RECORD):
        raise FH1ScoreBridgeError("bounds Brier metric definition drifted")
    _require_exact_tree(payload["authority"], dict(_AUTHORITY_FLAGS), name="bounds authority")
    _require_exact_tree(payload["reason_codes"], list(_REASON_CODES), name="bounds reason codes")
    _require_exact_tree(payload["assumptions"], _ASSUMPTIONS, name="bounds assumptions")
    _require_exact_tree(payload["aggregation"], _AGGREGATION, name="bounds aggregation")
    _require_exact_tree(
        payload["inference"],
        {
            "confidence_interval": None,
            "hypothesis_test": None,
            "p_value": None,
            "population_generalization": None,
            "standard_error": None,
            "status": "NOT_IMPLEMENTED_NOT_AUTHORIZED_BOUNDS_ARE_NOT_CONFIDENCE_INTERVALS",
        },
        name="bounds inference",
    )

    raw_events = payload["event_rows"]
    if type(raw_events) is not list or not raw_events or len(raw_events) > MAX_EVENTS:
        raise FH1ScoreBridgeError("bounds event rows must be non-empty and bounded")
    event_rows = [_validate_event_row(row) for row in raw_events]
    if event_rows != sorted(event_rows, key=lambda row: row["event_id"]):
        raise FH1ScoreBridgeError("bounds event rows are not canonical")
    if len({row["event_id"] for row in event_rows}) != len(event_rows):
        raise FH1ScoreBridgeError("bounds event rows contain duplicate events")
    repeat_counts = {row["paired_attempt_count"] for row in event_rows}
    if len(repeat_counts) != 1:
        raise FH1ScoreBridgeError("all bounded events must use one exact repeat roster")
    if sum(row["paired_attempt_count"] for row in event_rows) > MAX_PAIRED_RECORDS:
        raise FH1ScoreBridgeError("bounds paired-record cap exceeded")

    raw_clusters = payload["cluster_rows"]
    if type(raw_clusters) is not list or not raw_clusters or len(raw_clusters) > MAX_EVENTS:
        raise FH1ScoreBridgeError("bounds cluster rows must be non-empty and bounded")
    cluster_rows = [_validate_cluster_row(row) for row in raw_clusters]
    if cluster_rows != sorted(cluster_rows, key=lambda row: row["parent_event_cluster_id"]):
        raise FH1ScoreBridgeError("bounds cluster rows are not canonical")
    _require_exact_tree(
        cluster_rows,
        _cluster_rows_from_events(event_rows),
        name="bounds cluster rows derived from events",
    )

    raw_cities = payload["city_rows"]
    if type(raw_cities) is not list or not raw_cities or len(raw_cities) > MAX_EVENTS:
        raise FH1ScoreBridgeError("bounds city rows must be non-empty and bounded")
    city_rows = [_validate_city_row(row) for row in raw_cities]
    if city_rows != sorted(city_rows, key=lambda row: row["city_id"]):
        raise FH1ScoreBridgeError("bounds city rows are not canonical")
    _require_exact_tree(
        city_rows,
        _city_rows_from_clusters(cluster_rows),
        name="bounds city rows derived from clusters",
    )

    summary = _exact_keys(payload["summary"], _SUMMARY_KEYS, name="bounds summary")
    _require_exact_tree(
        summary,
        _summary_from_rows(event_rows, cluster_rows, city_rows),
        name="bounds summary derived from rows",
    )

    compatibility = _exact_keys(
        payload["all_binary_legacy_compatibility"],
        {
            "absolute_tolerance_binary64_hex",
            "applicable",
            "componentwise_score_byte_identity_guaranteed",
            "legacy_cluster_brier_diagnostic_sha256",
            "maximum_absolute_discrepancy_binary64_hex",
            "relative_tolerance_binary64_hex",
            "status",
        },
        name="all-binary compatibility",
    )
    if compatibility["absolute_tolerance_binary64_hex"] != ABSOLUTE_BINARY64_TOLERANCE_HEX:
        raise FH1ScoreBridgeError("legacy compatibility tolerance drifted")
    if compatibility["relative_tolerance_binary64_hex"] != "0x0.0p+0":
        raise FH1ScoreBridgeError("legacy relative tolerance must remain zero")
    _exact_bool(
        compatibility["componentwise_score_byte_identity_guaranteed"],
        name="componentwise byte identity flag",
    )
    if compatibility["componentwise_score_byte_identity_guaranteed"] is not False:
        raise FH1ScoreBridgeError("componentwise byte identity cannot be claimed")
    applicable = _exact_bool(compatibility["applicable"], name="compatibility applicable")
    expected_applicable = summary["endpoint_unknown_count"] == 0
    if applicable is not expected_applicable:
        raise FH1ScoreBridgeError("all-binary compatibility applicability drifted")
    if applicable:
        _digest(
            compatibility["legacy_cluster_brier_diagnostic_sha256"],
            name="legacy diagnostic digest",
        )
        discrepancy = _finite_hex(
            compatibility["maximum_absolute_discrepancy_binary64_hex"],
            name="legacy maximum discrepancy",
            minimum=0.0,
            maximum=2.0,
        )
        if discrepancy > ABSOLUTE_BINARY64_TOLERANCE:
            raise FH1ScoreBridgeError("legacy compatibility exceeds its absolute tolerance")
        if compatibility["status"] != "NUMERICALLY_EQUIVALENT_WITHIN_ABSOLUTE_TOLERANCE":
            raise FH1ScoreBridgeError("legacy compatibility status drifted")
    elif compatibility != _compatibility_payload(
        unknown_count=summary["endpoint_unknown_count"],
        diagnostic_sha256=None,
        discrepancies=[],
    ):
        raise FH1ScoreBridgeError("non-applicable legacy compatibility payload drifted")
    return payload


def _legacy_compatibility(
    *,
    score_bridge_manifest: FH1ScoreBridgeManifest,
    landmark_input: LandmarkValidationInput,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInput, ...],
    paired_probability_inputs: tuple[PairedProbabilityValidationInput, ...],
    cluster_rows: list[dict[str, Any]],
    city_rows: list[dict[str, Any]],
    summary: dict[str, Any],
) -> dict[str, Any]:
    if summary["endpoint_unknown_count"]:
        return _compatibility_payload(
            unknown_count=summary["endpoint_unknown_count"],
            diagnostic_sha256=None,
            discrepancies=[],
        )
    diagnostic = materialize_cluster_brier_diagnostic(
        score_bridge_manifest,
        landmark_input=landmark_input,
        score_design=score_design,
        repeat_roster=repeat_roster,
        endpoint_inputs=endpoint_inputs,
        paired_probability_inputs=paired_probability_inputs,
    )
    legacy_clusters = {row["parent_event_cluster_id"]: row for row in diagnostic.cluster_rows}
    legacy_cities = {row["city_id"]: row for row in diagnostic.city_rows}
    if set(legacy_clusters) != {row["parent_event_cluster_id"] for row in cluster_rows}:
        raise FH1ScoreBridgeError("legacy and bounds parent-cluster rosters disagree")
    if set(legacy_cities) != {row["city_id"] for row in city_rows}:
        raise FH1ScoreBridgeError("legacy and bounds city rosters disagree")
    discrepancies: list[float] = []
    for row in cluster_rows:
        value = float.fromhex(row["candidate_minus_comparator_lower_binary64_hex"])
        if (
            row["candidate_minus_comparator_lower_binary64_hex"]
            != row["candidate_minus_comparator_upper_binary64_hex"]
        ):
            raise FH1ScoreBridgeError("all-binary cluster bounds did not collapse")
        legacy = float.fromhex(
            legacy_clusters[row["parent_event_cluster_id"]][
                "candidate_minus_comparator_binary64_hex"
            ]
        )
        discrepancies.append(abs(value - legacy))
    for row in city_rows:
        value = float.fromhex(row["candidate_minus_comparator_lower_binary64_hex"])
        if (
            row["candidate_minus_comparator_lower_binary64_hex"]
            != row["candidate_minus_comparator_upper_binary64_hex"]
        ):
            raise FH1ScoreBridgeError("all-binary city bounds did not collapse")
        legacy = float.fromhex(
            legacy_cities[row["city_id"]][
                "candidate_minus_comparator_parent_cluster_equal_binary64_hex"
            ]
        )
        discrepancies.append(abs(value - legacy))
    legacy_summary = diagnostic.summary
    summary_pairs = (
        (
            "candidate_minus_comparator_cluster_equal_lower_binary64_hex",
            "candidate_minus_comparator_cluster_equal_upper_binary64_hex",
            "candidate_minus_comparator_cluster_equal_binary64_hex",
        ),
        (
            "candidate_minus_comparator_cross_city_equal_lower_binary64_hex",
            "candidate_minus_comparator_cross_city_equal_upper_binary64_hex",
            "candidate_minus_comparator_cross_city_equal_binary64_hex",
        ),
    )
    for lower_field, upper_field, legacy_field in summary_pairs:
        if summary[lower_field] != summary[upper_field]:
            raise FH1ScoreBridgeError("all-binary summary bounds did not collapse")
        discrepancies.append(
            abs(float.fromhex(summary[lower_field]) - float.fromhex(legacy_summary[legacy_field]))
        )
    return _compatibility_payload(
        unknown_count=0,
        diagnostic_sha256=diagnostic.diagnostic_sha256,
        discrepancies=discrepancies,
    )


def materialize_unknown_endpoint_bounds(
    score_bridge_manifest: FH1ScoreBridgeManifest,
    *,
    landmark_input: LandmarkValidationInput,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInput, ...],
    paired_probability_inputs: tuple[PairedProbabilityValidationInput, ...],
) -> FH1UnknownEndpointBounds:
    """Build sharp binary-outcome bounds on the complete admitted finite roster."""

    validate_score_bridge_manifest(
        score_bridge_manifest,
        landmark_input=landmark_input,
        score_design=score_design,
        repeat_roster=repeat_roster,
        endpoint_inputs=endpoint_inputs,
        paired_probability_inputs=paired_probability_inputs,
    )
    if score_bridge_manifest.counts["admitted_event_count"] == 0:
        raise FH1ScoreBridgeError("zero admitted events are auditable but cannot be bounded")

    endpoint_by_event = {item.binding.event_id: item.binding for item in endpoint_inputs}
    city_by_cluster = dict(score_design.parent_cluster_city_mapping)
    predictions: dict[str, list[PairedProbabilityValidationInput]] = defaultdict(list)
    for item in paired_probability_inputs:
        predictions[item.record.event_id].append(item)

    event_rows: list[dict[str, Any]] = []
    for event_id in sorted(endpoint_by_event):
        binding = endpoint_by_event[event_id]
        rows = sorted(predictions[event_id], key=lambda item: item.record.repeat_id)
        if not rows:
            raise FH1ScoreBridgeError("admitted event has no paired predictions")
        if len(rows) != len(repeat_roster.repeat_ids):
            raise FH1ScoreBridgeError("event predictions do not cover the exact repeat roster")
        no_differences: list[float] = []
        yes_differences: list[float] = []
        candidate_failures = comparator_failures = 0
        candidate_only = comparator_only = joint = 0
        for item in rows:
            candidate_status = item.candidate_result.status
            comparator_status = item.comparator_result.status
            candidate_probability = item.candidate_result.probability
            comparator_probability = item.comparator_result.probability
            candidate_failed = candidate_status is ProbabilityResultStatus.FAILED
            comparator_failed = comparator_status is ProbabilityResultStatus.FAILED
            candidate_failures += int(candidate_failed)
            comparator_failures += int(comparator_failed)
            candidate_only += int(candidate_failed and not comparator_failed)
            comparator_only += int(comparator_failed and not candidate_failed)
            joint += int(candidate_failed and comparator_failed)
            for outcome, destination in ((0.0, no_differences), (1.0, yes_differences)):
                destination.append(
                    _loss(candidate_status, candidate_probability, outcome)
                    - _loss(comparator_status, comparator_probability, outcome)
                )
        no_value = _mean(no_differences)
        yes_value = _mean(yes_differences)
        state = binding.endpoint_state
        lower, upper, lower_state, upper_state = _event_extrema(state, no_value, yes_value)
        cluster_id = binding.parent_event_cluster_id
        city_id = city_by_cluster.get(cluster_id)
        if city_id is None:
            raise FH1ScoreBridgeError("event cluster has no city mapping")
        event_rows.append(
            {
                "candidate_failure_count": candidate_failures,
                "candidate_minus_comparator_if_no_binary64_hex": _hex(
                    no_value, name="event contrast if NO"
                ),
                "candidate_minus_comparator_if_yes_binary64_hex": _hex(
                    yes_value, name="event contrast if YES"
                ),
                "candidate_minus_comparator_lower_binary64_hex": _hex(lower, name="event lower"),
                "candidate_minus_comparator_upper_binary64_hex": _hex(upper, name="event upper"),
                "candidate_only_failure_count": candidate_only,
                "city_id": city_id,
                "comparator_failure_count": comparator_failures,
                "comparator_only_failure_count": comparator_only,
                "endpoint_state": state.value,
                "event_id": event_id,
                "interval_width_binary64_hex": _hex(
                    upper - lower, name="event width", minimum=0.0, maximum=2.0
                ),
                "joint_failure_count": joint,
                "lower_attaining_endpoint_state": lower_state,
                "paired_attempt_count": len(rows),
                "parent_event_cluster_id": cluster_id,
                "relative_direction_with_numerical_neutral_band": _direction(lower, upper),
                "upper_attaining_endpoint_state": upper_state,
            }
        )
    cluster_rows = _cluster_rows_from_events(event_rows)
    city_rows = _city_rows_from_clusters(cluster_rows)
    summary = _summary_from_rows(event_rows, cluster_rows, city_rows)
    compatibility = _legacy_compatibility(
        score_bridge_manifest=score_bridge_manifest,
        landmark_input=landmark_input,
        score_design=score_design,
        repeat_roster=repeat_roster,
        endpoint_inputs=endpoint_inputs,
        paired_probability_inputs=paired_probability_inputs,
        cluster_rows=cluster_rows,
        city_rows=city_rows,
        summary=summary,
    )
    payload = {
        "aggregation": dict(_AGGREGATION),
        "all_binary_legacy_compatibility": compatibility,
        "assumptions": json.loads(json.dumps(_ASSUMPTIONS)),
        "authority": dict(_AUTHORITY_FLAGS),
        "city_rows": city_rows,
        "cluster_rows": cluster_rows,
        "endpoint_roster_sha256": score_bridge_manifest.endpoint_roster_sha256,
        "event_rows": event_rows,
        "inference": {
            "confidence_interval": None,
            "hypothesis_test": None,
            "p_value": None,
            "population_generalization": None,
            "standard_error": None,
            "status": "NOT_IMPLEMENTED_NOT_AUTHORIZED_BOUNDS_ARE_NOT_CONFIDENCE_INTERVALS",
        },
        "landmark_manifest_sha256": landmark_input.manifest.manifest_sha256,
        "metric_definition_sha256": _sha256(FH1_BRIER_METRIC_DEFINITION_RECORD),
        "prediction_roster_sha256": score_bridge_manifest.prediction_roster_sha256,
        "purpose": ARTIFACT_PURPOSE,
        "reason_codes": list(_REASON_CODES),
        "repeat_roster_sha256": repeat_roster.roster_sha256,
        "schema_version": UNKNOWN_ENDPOINT_BOUNDS_SCHEMA_VERSION,
        "score_bridge_manifest_sha256": score_bridge_manifest.manifest_sha256,
        "score_design_sha256": score_design.design_sha256,
        "summary": summary,
    }
    result = object.__new__(FH1UnknownEndpointBounds)
    raw = _canonical_bytes(payload)
    if len(raw) > MAX_CANONICAL_BYTES:
        raise FH1ScoreBridgeError("bounds canonical artifact exceeds its byte cap")
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_bounds_sha256", _sha256(raw))
    object.__setattr__(result, "_provenance", _PROVENANCE)
    _validated_payload(result)
    return result


def validate_unknown_endpoint_bounds(
    bounds: FH1UnknownEndpointBounds,
    *,
    score_bridge_manifest: FH1ScoreBridgeManifest,
    landmark_input: LandmarkValidationInput,
    score_design: FH1ScoreDesign,
    repeat_roster: FrozenAlgorithmicRepeatRoster,
    endpoint_inputs: tuple[EndpointValidationInput, ...],
    paired_probability_inputs: tuple[PairedProbabilityValidationInput, ...],
) -> bool:
    """Replay every upstream input and require byte-identical bounds regeneration."""

    _validated_payload(bounds)
    regenerated = materialize_unknown_endpoint_bounds(
        score_bridge_manifest,
        landmark_input=landmark_input,
        score_design=score_design,
        repeat_roster=repeat_roster,
        endpoint_inputs=endpoint_inputs,
        paired_probability_inputs=paired_probability_inputs,
    )
    if bounds._canonical_bytes != regenerated._canonical_bytes:
        raise FH1ScoreBridgeError("unknown-endpoint bounds differ from deterministic replay")
    return True


__all__ = [
    "ABSOLUTE_BINARY64_TOLERANCE",
    "ABSOLUTE_BINARY64_TOLERANCE_HEX",
    "ARTIFACT_PURPOSE",
    "FH1UnknownEndpointBounds",
    "UNKNOWN_ENDPOINT_BOUNDS_SCHEMA_VERSION",
    "materialize_unknown_endpoint_bounds",
    "validate_unknown_endpoint_bounds",
]
