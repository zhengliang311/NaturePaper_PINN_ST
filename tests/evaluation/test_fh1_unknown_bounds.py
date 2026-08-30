from __future__ import annotations

import hashlib
import itertools
import json
from dataclasses import replace

import pytest

from cascade_pinn.evaluation.fh1_score_bridge import (
    FH1ScoreBridgeError,
    build_score_bridge_manifest,
    materialize_cluster_brier_diagnostic,
)
from cascade_pinn.evaluation.fh1_unknown_bounds import (
    ABSOLUTE_BINARY64_TOLERANCE,
    ABSOLUTE_BINARY64_TOLERANCE_HEX,
    FH1UnknownEndpointBounds,
    materialize_unknown_endpoint_bounds,
    validate_unknown_endpoint_bounds,
)
from cascade_pinn.evaluation.spillback_endpoint import EndpointState
from tests.evaluation import test_fh1_score_bridge as bridge_fixtures


def _canonical(payload: object) -> bytes:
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


def _bundle(
    specifications: tuple[tuple[str, str, bool], ...],
    states: dict[str, EndpointState],
    clusters: tuple[tuple[str, str], ...],
    values: dict[tuple[str, str], tuple[float | None, float | None]] | None = None,
    *,
    repeats: tuple[str, ...] = ("repeat-1", "repeat-2"),
):
    landmarks = bridge_fixtures._landmarks(specifications)
    endpoints = tuple(
        bridge_fixtures._endpoint_input(
            landmarks,
            landmark,
            states[landmark.screened_event.event_id],
        )
        for landmark in landmarks.record_inputs
        if landmark.screened_event.event_id in states
    )
    roster, design = bridge_fixtures._design(landmarks, clusters, repeats)
    paired = bridge_fixtures._paired_records(endpoints, roster, design, values)
    manifest = build_score_bridge_manifest(
        landmarks,
        design,
        roster,
        endpoints,
        paired,
    )
    return landmarks, endpoints, roster, design, paired, manifest


def _materialize(bundle) -> FH1UnknownEndpointBounds:
    landmarks, endpoints, roster, design, paired, manifest = bundle
    return materialize_unknown_endpoint_bounds(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=endpoints,
        paired_probability_inputs=paired,
    )


def _replay(bounds: FH1UnknownEndpointBounds, bundle) -> bool:
    landmarks, endpoints, roster, design, paired, manifest = bundle
    return validate_unknown_endpoint_bounds(
        bounds,
        score_bridge_manifest=manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=endpoints,
        paired_probability_inputs=paired,
    )


def _one_unknown(
    values: dict[tuple[str, str], tuple[float | None, float | None]],
    *,
    repeats: tuple[str, ...] = ("repeat-1", "repeat-2"),
):
    return _bundle(
        (("event-1", "cluster-1", True),),
        {"event-1": EndpointState.UNKNOWN},
        (("cluster-1", "city-1"),),
        values,
        repeats=repeats,
    )


def _forge_payload(bounds: FH1UnknownEndpointBounds, payload: dict[str, object]) -> None:
    raw = _canonical(payload)
    _forge_raw(bounds, raw)


def _forge_raw(bounds: FH1UnknownEndpointBounds, raw: bytes) -> None:
    object.__setattr__(bounds, "_canonical_bytes", raw)
    object.__setattr__(bounds, "_bounds_sha256", hashlib.sha256(raw).hexdigest())


def _float(row: dict[str, object], field: str) -> float:
    value = row[field]
    assert isinstance(value, str)
    return float.fromhex(value)


def test_same_event_outcome_is_shared_across_repeats_before_extrema() -> None:
    # Per-repeat minimization would spuriously report [-0.8, 0.8].  A single
    # endpoint truth belongs to the event, so both repeat-averaged contrasts are zero.
    bundle = _one_unknown(
        {
            ("event-1", "repeat-1"): (0.1, 0.9),
            ("event-1", "repeat-2"): (0.9, 0.1),
        }
    )
    bounds = _materialize(bundle)
    row = bounds.event_rows[0]

    assert _float(row, "candidate_minus_comparator_if_no_binary64_hex") == 0.0
    assert _float(row, "candidate_minus_comparator_if_yes_binary64_hex") == 0.0
    assert _float(row, "candidate_minus_comparator_lower_binary64_hex") == 0.0
    assert _float(row, "candidate_minus_comparator_upper_binary64_hex") == 0.0
    assert _float(row, "interval_width_binary64_hex") == 0.0
    assert row["relative_direction_with_numerical_neutral_band"] == "EXACT_TIE"

    payload = json.loads(bounds.canonical_json_bytes())
    assert payload["assumptions"]["same_event_outcome_shared_across_repeats"] is True
    assert payload["aggregation"]["contrast_arithmetic"] == (
        "EVENT_CONTRAST_FIRST_LINEAR_REDUCTION"
    )


def test_candidate_and_comparator_cannot_choose_different_event_truths() -> None:
    # Equal predictions have zero paired contrast under either common truth.
    # Letting each method choose a different truth would incorrectly create +/-0.6.
    bundle = _one_unknown(
        {
            ("event-1", "repeat-1"): (0.2, 0.2),
            ("event-1", "repeat-2"): (0.2, 0.2),
        }
    )
    bounds = _materialize(bundle)
    row = bounds.event_rows[0]

    assert _float(row, "candidate_minus_comparator_if_no_binary64_hex") == 0.0
    assert _float(row, "candidate_minus_comparator_if_yes_binary64_hex") == 0.0
    assert _float(row, "interval_width_binary64_hex") == 0.0
    payload = json.loads(bounds.canonical_json_bytes())
    assert payload["assumptions"]["same_event_outcome_shared_across_methods"] is True


def test_unknown_events_receive_independent_assignments_and_bounds_are_sharp() -> None:
    bundle = _bundle(
        (
            ("event-a", "cluster-1", True),
            ("event-b", "cluster-1", True),
        ),
        {"event-a": EndpointState.UNKNOWN, "event-b": EndpointState.UNKNOWN},
        (("cluster-1", "city-1"),),
        {
            (event_id, repeat_id): values
            for event_id, values in {
                "event-a": (0.2, 0.8),
                "event-b": (0.9, 0.4),
            }.items()
            for repeat_id in ("repeat-1", "repeat-2")
        },
    )
    bounds = _materialize(bundle)
    rows = {row["event_id"]: row for row in bounds.event_rows}
    assert _float(rows["event-a"], "candidate_minus_comparator_lower_binary64_hex") == (
        pytest.approx(-0.6)
    )
    assert _float(rows["event-a"], "candidate_minus_comparator_upper_binary64_hex") == (
        pytest.approx(0.6)
    )
    assert _float(rows["event-b"], "candidate_minus_comparator_lower_binary64_hex") == (
        pytest.approx(-0.35)
    )
    assert _float(rows["event-b"], "candidate_minus_comparator_upper_binary64_hex") == (
        pytest.approx(0.65)
    )

    cluster = bounds.cluster_rows[0]
    reported_lower = _float(cluster, "candidate_minus_comparator_lower_binary64_hex")
    reported_upper = _float(cluster, "candidate_minus_comparator_upper_binary64_hex")
    assert reported_lower == pytest.approx(-0.475)
    assert reported_upper == pytest.approx(0.625)

    attainable = []
    for state_a, state_b in itertools.product(("NO", "YES"), repeat=2):
        attainable.append(
            (
                _float(
                    rows["event-a"], f"candidate_minus_comparator_if_{state_a.lower()}_binary64_hex"
                )
                + _float(
                    rows["event-b"],
                    f"candidate_minus_comparator_if_{state_b.lower()}_binary64_hex",
                )
            )
            / 2.0
        )
    assert min(attainable) == pytest.approx(reported_lower)
    assert max(attainable) == pytest.approx(reported_upper)
    assert reported_lower < min(0.025, 0.125)  # incorrect one-truth-for-all-events bound
    assert reported_upper > max(0.025, 0.125)


def test_known_endpoints_collapse_and_match_legacy_with_fixed_tolerance() -> None:
    bundle = _bundle(
        (
            ("event-no", "cluster-a", True),
            ("event-yes", "cluster-b", True),
        ),
        {"event-no": EndpointState.NO, "event-yes": EndpointState.YES},
        (("cluster-a", "city-1"), ("cluster-b", "city-1")),
        {
            ("event-no", "repeat-1"): (0.2, 0.7),
            ("event-no", "repeat-2"): (None, 0.1),
            ("event-yes", "repeat-1"): (0.8, 0.4),
            ("event-yes", "repeat-2"): (0.6, None),
        },
    )
    bounds = _materialize(bundle)
    landmarks, endpoints, roster, design, paired, manifest = bundle
    legacy = materialize_cluster_brier_diagnostic(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=endpoints,
        paired_probability_inputs=paired,
    )

    legacy_clusters = {row["parent_event_cluster_id"]: row for row in legacy.cluster_rows}
    for row in bounds.event_rows:
        assert (
            row["candidate_minus_comparator_lower_binary64_hex"]
            == row["candidate_minus_comparator_upper_binary64_hex"]
        )
        assert _float(row, "interval_width_binary64_hex") == 0.0
    for row in bounds.cluster_rows:
        observed = _float(row, "candidate_minus_comparator_lower_binary64_hex")
        expected = _float(
            legacy_clusters[row["parent_event_cluster_id"]],
            "candidate_minus_comparator_binary64_hex",
        )
        assert abs(observed - expected) <= 2**-46

    payload = json.loads(bounds.canonical_json_bytes())
    compatibility = payload["all_binary_legacy_compatibility"]
    assert compatibility["applicable"] is True
    assert compatibility["absolute_tolerance_binary64_hex"] == ABSOLUTE_BINARY64_TOLERANCE_HEX
    assert (
        float.fromhex(compatibility["maximum_absolute_discrepancy_binary64_hex"])
        <= ABSOLUTE_BINARY64_TOLERANCE
    )
    assert compatibility["legacy_cluster_brier_diagnostic_sha256"] == legacy.diagnostic_sha256


def test_legacy_compatibility_is_absolute_not_false_byte_identity() -> None:
    # Contrast-first and component-first reductions are mathematically identical,
    # but this registered binary64 counterexample differs by one unit-scale ulp.
    bundle = _bundle(
        (("event-no", "cluster-1", True),),
        {"event-no": EndpointState.NO},
        (("cluster-1", "city-1"),),
        {
            ("event-no", "repeat-1"): (0.0, 0.3),
            ("event-no", "repeat-2"): (0.1, 0.4),
        },
    )
    bounds = _materialize(bundle)
    landmarks, endpoints, roster, design, paired, manifest = bundle
    legacy = materialize_cluster_brier_diagnostic(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=endpoints,
        paired_probability_inputs=paired,
    )
    observed_hex = bounds.cluster_rows[0]["candidate_minus_comparator_lower_binary64_hex"]
    legacy_hex = legacy.cluster_rows[0]["candidate_minus_comparator_binary64_hex"]
    assert observed_hex != legacy_hex
    assert abs(float.fromhex(observed_hex) - float.fromhex(legacy_hex)) <= 2**-46
    compatibility = bounds.all_binary_legacy_compatibility
    assert compatibility["componentwise_score_byte_identity_guaranteed"] is False
    assert compatibility["status"] == "NUMERICALLY_EQUIVALENT_WITHIN_ABSOLUTE_TOLERANCE"
    assert float.fromhex(compatibility["maximum_absolute_discrepancy_binary64_hex"]) > 0.0


@pytest.mark.parametrize(
    ("candidate", "comparator", "lower", "upper", "counts"),
    [
        (None, None, 0.0, 0.0, (1, 1, 0, 0, 1)),
        (None, 0.0, 0.0, 1.0, (1, 0, 1, 0, 0)),
        (0.0, None, -1.0, 0.0, (0, 1, 0, 1, 0)),
    ],
)
def test_failure_penalty_individual_truth_table_bounds(
    candidate: float | None,
    comparator: float | None,
    lower: float,
    upper: float,
    counts: tuple[int, int, int, int, int],
) -> None:
    bundle = _one_unknown(
        {("event-1", "repeat-1"): (candidate, comparator)},
        repeats=("repeat-1",),
    )
    row = _materialize(bundle).event_rows[0]
    assert _float(row, "candidate_minus_comparator_lower_binary64_hex") == lower
    assert _float(row, "candidate_minus_comparator_upper_binary64_hex") == upper
    assert (
        row["candidate_failure_count"],
        row["comparator_failure_count"],
        row["candidate_only_failure_count"],
        row["comparator_only_failure_count"],
        row["joint_failure_count"],
    ) == counts


def test_failure_penalty_truth_table_is_applied_before_event_bounds() -> None:
    repeats = ("repeat-1", "repeat-2", "repeat-3", "repeat-4")
    bundle = _one_unknown(
        {
            ("event-1", "repeat-1"): (None, 0.25),
            ("event-1", "repeat-2"): (0.75, None),
            ("event-1", "repeat-3"): (None, None),
            ("event-1", "repeat-4"): (0.25, 0.75),
        },
        repeats=repeats,
    )
    bounds = _materialize(bundle)
    row = bounds.event_rows[0]

    assert _float(row, "candidate_minus_comparator_if_no_binary64_hex") == 0.0
    assert _float(row, "candidate_minus_comparator_if_yes_binary64_hex") == 0.0
    assert row["paired_attempt_count"] == 4
    assert row["candidate_failure_count"] == 2
    assert row["comparator_failure_count"] == 2
    assert row["candidate_only_failure_count"] == 1
    assert row["comparator_only_failure_count"] == 1
    assert row["joint_failure_count"] == 1
    summary = bounds.summary
    for field in (
        "candidate_failure_count",
        "comparator_failure_count",
        "candidate_only_failure_count",
        "comparator_only_failure_count",
        "joint_failure_count",
    ):
        assert summary[field] == row[field]


def test_event_cluster_city_weighting_order_is_explicit_and_distinct() -> None:
    specifications = (
        ("event-a1", "cluster-a", True),
        ("event-a2", "cluster-a", True),
        ("event-b", "cluster-b", True),
        ("event-c", "cluster-c", True),
    )
    bundle = _bundle(
        specifications,
        {event_id: EndpointState.NO for event_id, _, _ in specifications},
        (
            ("cluster-a", "city-1"),
            ("cluster-b", "city-2"),
            ("cluster-c", "city-2"),
        ),
        {
            ("event-a1", "repeat-1"): (1.0, 0.0),
            ("event-a2", "repeat-1"): (0.0, 1.0),
            ("event-b", "repeat-1"): (1.0, 0.0),
            ("event-c", "repeat-1"): (1.0, 0.0),
        },
        repeats=("repeat-1",),
    )
    bounds = _materialize(bundle)
    clusters = {row["parent_event_cluster_id"]: row for row in bounds.cluster_rows}
    cities = {row["city_id"]: row for row in bounds.city_rows}

    assert _float(clusters["cluster-a"], "candidate_minus_comparator_lower_binary64_hex") == 0.0
    assert _float(clusters["cluster-b"], "candidate_minus_comparator_lower_binary64_hex") == 1.0
    assert _float(clusters["cluster-c"], "candidate_minus_comparator_lower_binary64_hex") == 1.0
    assert _float(cities["city-1"], "candidate_minus_comparator_lower_binary64_hex") == 0.0
    assert _float(cities["city-2"], "candidate_minus_comparator_lower_binary64_hex") == 1.0

    summary = bounds.summary
    assert _float(
        summary, "candidate_minus_comparator_cluster_equal_lower_binary64_hex"
    ) == pytest.approx(2.0 / 3.0)
    assert _float(summary, "candidate_minus_comparator_cross_city_equal_lower_binary64_hex") == 0.5
    payload = json.loads(bounds.canonical_json_bytes())
    assert payload["aggregation"]["event_weighting_within_parent_cluster"] == "EQUAL"
    assert payload["aggregation"]["parent_cluster_weighting_in_city"] == "EQUAL"
    assert payload["aggregation"]["parent_cluster_weighting_in_global_description"] == "EQUAL"
    assert payload["aggregation"]["city_weighting_in_cross_city_description"] == "EQUAL"


def test_direction_uses_registered_absolute_neutral_band() -> None:
    specifications = (
        ("event-benefit", "cluster-benefit", True),
        ("event-harm", "cluster-harm", True),
        ("event-near-zero", "cluster-near-zero", True),
        ("event-tie", "cluster-tie", True),
    )
    bundle = _bundle(
        specifications,
        {event_id: EndpointState.NO for event_id, _, _ in specifications},
        tuple(
            (cluster_id, f"city-{index}") for index, (_, cluster_id, _) in enumerate(specifications)
        ),
        {
            ("event-benefit", "repeat-1"): (0.0, 2**-22),
            ("event-harm", "repeat-1"): (2**-22, 0.0),
            ("event-near-zero", "repeat-1"): (2**-24, 0.0),
            ("event-tie", "repeat-1"): (0.2, 0.2),
        },
        repeats=("repeat-1",),
    )
    bounds = _materialize(bundle)
    rows = {row["event_id"]: row for row in bounds.event_rows}
    assert rows["event-benefit"]["relative_direction_with_numerical_neutral_band"] == (
        "BENEFIT_FOR_ALL_BINARY_ASSIGNMENTS"
    )
    assert rows["event-harm"]["relative_direction_with_numerical_neutral_band"] == (
        "HARM_FOR_ALL_BINARY_ASSIGNMENTS"
    )
    assert rows["event-near-zero"]["relative_direction_with_numerical_neutral_band"] == (
        "DIRECTION_INDETERMINATE_WITH_NUMERICAL_NEUTRAL_BAND"
    )
    assert rows["event-tie"]["relative_direction_with_numerical_neutral_band"] == "EXACT_TIE"
    summary = bounds.summary
    assert summary["benefit_for_all_assignments_city_count"] == 1
    assert summary["harm_for_all_assignments_city_count"] == 1
    assert summary["direction_indeterminate_city_count"] == 1
    assert summary["exact_tie_city_count"] == 1
    assert summary["opposite_strict_city_directions_present"] is True


def test_unknown_bounds_do_not_unlock_primary_materializer_or_inference() -> None:
    bundle = _one_unknown(
        {
            ("event-1", "repeat-1"): (0.2, 0.8),
            ("event-1", "repeat-2"): (0.2, 0.8),
        }
    )
    bounds = _materialize(bundle)
    landmarks, endpoints, roster, design, paired, manifest = bundle
    with pytest.raises(FH1ScoreBridgeError, match="UNKNOWN endpoints retain the denominator"):
        materialize_cluster_brier_diagnostic(
            manifest,
            landmark_input=landmarks,
            score_design=design,
            repeat_roster=roster,
            endpoint_inputs=endpoints,
            paired_probability_inputs=paired,
        )

    payload = json.loads(bounds.canonical_json_bytes())
    assert set(bounds.authority_flags.values()) == {False}
    assert bounds.establishes_scientific_evidence_by_itself is False
    assert all(value is None for key, value in payload["inference"].items() if key != "status")
    assert payload["assumptions"]["unknown_is_no"] is False
    assert payload["assumptions"]["unknown_is_failure"] is False
    assert payload["assumptions"]["unknown_rows_may_be_dropped"] is False


def test_zero_admitted_roster_is_auditable_but_cannot_be_bounded() -> None:
    bundle = _bundle(
        (("event-0", "cluster-0", False),),
        {},
        (),
        {},
    )
    landmarks, endpoints, roster, design, paired, manifest = bundle
    assert manifest.counts["admitted_event_count"] == 0
    with pytest.raises(FH1ScoreBridgeError, match="zero admitted events"):
        materialize_unknown_endpoint_bounds(
            manifest,
            landmark_input=landmarks,
            score_design=design,
            repeat_roster=roster,
            endpoint_inputs=endpoints,
            paired_probability_inputs=paired,
        )


def test_input_permutation_is_byte_deterministic_and_replay_validates() -> None:
    bundle = _bundle(
        (
            ("event-a", "cluster-a", True),
            ("event-b", "cluster-b", True),
        ),
        {"event-a": EndpointState.UNKNOWN, "event-b": EndpointState.YES},
        (("cluster-a", "city-1"), ("cluster-b", "city-2")),
        {
            (event_id, repeat_id): (0.3, 0.7)
            for event_id in ("event-a", "event-b")
            for repeat_id in ("repeat-1", "repeat-2")
        },
    )
    first = _materialize(bundle)
    landmarks, endpoints, roster, design, paired, manifest = bundle
    second = materialize_unknown_endpoint_bounds(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=tuple(reversed(endpoints)),
        paired_probability_inputs=tuple(reversed(paired)),
    )
    assert first.canonical_json_bytes() == second.canonical_json_bytes()
    assert first.bounds_sha256 == second.bounds_sha256
    assert _replay(first, bundle)


def test_factory_immutability_and_defensive_row_copies() -> None:
    with pytest.raises(TypeError, match="factory-issued"):
        FH1UnknownEndpointBounds()
    bounds = _materialize(
        _one_unknown(
            {
                ("event-1", "repeat-1"): (0.2, 0.8),
                ("event-1", "repeat-2"): (0.2, 0.8),
            }
        )
    )
    with pytest.raises((TypeError, AttributeError)):
        replace(bounds)  # type: ignore[arg-type]
    with pytest.raises(AttributeError, match="immutable"):
        bounds.extra = True  # type: ignore[attr-defined]
    rows = bounds.event_rows
    rows[0]["event_id"] = "mutated"
    assert bounds.event_rows[0]["event_id"] == "event-1"


@pytest.mark.parametrize(
    ("path", "replacement", "message"),
    [
        (("event_rows", 0, "paired_attempt_count"), True, "exact integer"),
        (
            ("event_rows", 0, "candidate_minus_comparator_lower_binary64_hex"),
            "-0x0.0p+0",
            "negative zero",
        ),
        (
            ("event_rows", 0, "candidate_minus_comparator_upper_binary64_hex"),
            "nan",
            "canonical finite binary64",
        ),
    ],
)
def test_types_and_canonical_binary64_fields_fail_closed(
    path: tuple[str | int, ...], replacement: object, message: str
) -> None:
    bounds = _materialize(
        _one_unknown(
            {
                ("event-1", "repeat-1"): (0.2, 0.8),
                ("event-1", "repeat-2"): (0.2, 0.8),
            }
        )
    )
    payload = json.loads(bounds.canonical_json_bytes())
    target = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = replacement
    _forge_payload(bounds, payload)
    with pytest.raises((TypeError, FH1ScoreBridgeError), match=message):
        _ = bounds.summary


def test_schema_and_non_authorizing_fields_reject_digest_recomputed_tampering() -> None:
    bounds = _materialize(
        _one_unknown(
            {
                ("event-1", "repeat-1"): (0.2, 0.8),
                ("event-1", "repeat-2"): (0.2, 0.8),
            }
        )
    )
    payload = json.loads(bounds.canonical_json_bytes())
    payload["unexpected"] = None
    _forge_payload(bounds, payload)
    with pytest.raises(FH1ScoreBridgeError, match="unexpected schema"):
        _ = bounds.summary

    bounds = _materialize(
        _one_unknown(
            {
                ("event-1", "repeat-1"): (0.2, 0.8),
                ("event-1", "repeat-2"): (0.2, 0.8),
            }
        )
    )
    payload = json.loads(bounds.canonical_json_bytes())
    payload["inference"]["p_value"] = 0.01
    _forge_payload(bounds, payload)
    with pytest.raises(
        (TypeError, FH1ScoreBridgeError),
        match="inexact JSON scalar|cannot carry uncertainty inference",
    ):
        _ = bounds.summary

    bounds = _materialize(
        _one_unknown(
            {
                ("event-1", "repeat-1"): (0.2, 0.8),
                ("event-1", "repeat-2"): (0.2, 0.8),
            }
        )
    )
    assert "UNKNOWN_ENDPOINT_PARTIAL_IDENTIFICATION_NOT_IMPLEMENTED" not in bounds.reason_codes
    assert "PRIMARY_UNKNOWN_ENDPOINT_STRATEGY_NOT_PROSPECTIVELY_FROZEN" in bounds.reason_codes
    payload = json.loads(bounds.canonical_json_bytes())
    payload["summary"]["admitted_event_count"] = True
    _forge_payload(bounds, payload)
    with pytest.raises(TypeError, match="inexact JSON scalar"):
        _ = bounds.summary


def test_seal_mismatch_and_upstream_replay_mismatch_fail_closed() -> None:
    bundle = _one_unknown(
        {
            ("event-1", "repeat-1"): (0.2, 0.8),
            ("event-1", "repeat-2"): (0.2, 0.8),
        }
    )
    bounds = _materialize(bundle)
    object.__setattr__(bounds, "_bounds_sha256", "0" * 64)
    with pytest.raises(FH1ScoreBridgeError, match="digest does not match"):
        _ = bounds.bounds_sha256

    first_bundle = _one_unknown(
        {
            ("event-1", "repeat-1"): (0.2, 0.8),
            ("event-1", "repeat-2"): (0.2, 0.8),
        }
    )
    first = _materialize(first_bundle)
    changed_bundle = _one_unknown(
        {
            ("event-1", "repeat-1"): (0.3, 0.8),
            ("event-1", "repeat-2"): (0.2, 0.8),
        }
    )
    with pytest.raises(FH1ScoreBridgeError):
        _replay(first, changed_bundle)


@pytest.mark.parametrize("wire_kind", ["nan", "oversized_integer"])
def test_malformed_json_failures_are_normalized(wire_kind: str) -> None:
    bounds = _materialize(
        _one_unknown(
            {
                ("event-1", "repeat-1"): (0.2, 0.8),
                ("event-1", "repeat-2"): (0.2, 0.8),
            }
        )
    )
    if wire_kind == "nan":
        raw = bounds.canonical_json_bytes().replace(b'"p_value":null', b'"p_value":NaN')
    else:  # oversized_integer
        raw = b'{"value":' + (b"1" * 5_000) + b"}\n"
    _forge_raw(bounds, raw)
    with pytest.raises(FH1ScoreBridgeError, match="canonical JSON"):
        _ = bounds.summary
