from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_cadence_artifact_index_v01 as artifact_index_v01
from cascade_pinn.evaluation import fh1_cadence_plan_v01 as cadence_plan_v01
from cascade_pinn.evaluation import fh1_cadence_temporal_relation_v02 as temporal_v02

BASE = datetime(2026, 1, 2, 3, 4, 5, 0, tzinfo=UTC)


def _text(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _unique(
    start: datetime = BASE + timedelta(minutes=10),
    end: datetime = BASE + timedelta(minutes=20),
) -> temporal_v02.FH1CadenceDistinctWindowStateV02:
    return temporal_v02.FH1CadenceDistinctWindowStateV02(
        distinct_window_count=1,
        window_start_at=_text(start),
        window_end_at=_text(end),
    )


NO_ATTEMPT = temporal_v02.FH1CadenceDistinctWindowStateV02(0, None, None)
MULTIPLE = temporal_v02.FH1CadenceDistinctWindowStateV02(2, None, None)


@pytest.mark.parametrize(
    ("slot_index", "current", "previous", "expected"),
    [
        (0, NO_ATTEMPT, None, temporal_v02.NOT_EVALUABLE_NO_ATTEMPT),
        (0, MULTIPLE, None, temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS),
        (0, _unique(), None, temporal_v02.GENESIS),
        (1, _unique(), NO_ATTEMPT, temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT),
        (1, _unique(), MULTIPLE, temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS),
        (
            1,
            _unique(BASE, BASE + timedelta(minutes=5)),
            _unique(),
            temporal_v02.BOTH_ENDPOINTS_REGRESSION,
        ),
        (
            1,
            _unique(BASE + timedelta(minutes=5), BASE + timedelta(minutes=25)),
            _unique(),
            temporal_v02.START_ENDPOINT_REGRESSION,
        ),
        (
            1,
            _unique(BASE + timedelta(minutes=15), BASE + timedelta(minutes=19)),
            _unique(),
            temporal_v02.END_ENDPOINT_REGRESSION,
        ),
        (
            1,
            _unique(BASE + timedelta(minutes=20), BASE + timedelta(minutes=25)),
            _unique(),
            temporal_v02.CONTIGUOUS,
        ),
        (
            1,
            _unique(BASE + timedelta(minutes=21), BASE + timedelta(minutes=25)),
            _unique(),
            temporal_v02.GAP,
        ),
        (
            1,
            _unique(BASE + timedelta(minutes=15), BASE + timedelta(minutes=25)),
            _unique(),
            temporal_v02.OVERLAP,
        ),
    ],
    ids=(
        "current-no-attempt",
        "current-multiple",
        "genesis",
        "missing-adjacent-attempt",
        "previous-multiple",
        "both-endpoints-regress",
        "start-endpoint-regresses",
        "end-endpoint-regresses",
        "contiguous",
        "gap",
        "overlap",
    ),
)
def test_every_relation_state_is_reachable(
    slot_index: int,
    current: temporal_v02.FH1CadenceDistinctWindowStateV02,
    previous: temporal_v02.FH1CadenceDistinctWindowStateV02 | None,
    expected: str,
) -> None:
    observed = temporal_v02.classify_fh1_cadence_temporal_relation_v02(
        slot_index, current, previous
    )
    assert type(observed) is str
    assert observed == expected


def test_exported_relation_state_set_is_exact_and_immutable() -> None:
    assert type(temporal_v02.FH1_CADENCE_TEMPORAL_RELATION_STATES_V02) is frozenset
    assert temporal_v02.FH1_CADENCE_TEMPORAL_RELATION_STATES_V02 == {
        "GENESIS",
        "CONTIGUOUS",
        "GAP",
        "OVERLAP",
        "BOTH_ENDPOINTS_REGRESSION",
        "START_ENDPOINT_REGRESSION",
        "END_ENDPOINT_REGRESSION",
        "NOT_EVALUABLE_NO_ATTEMPT",
        "NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT",
        "NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS",
    }
    assert temporal_v02.MAX_FH1_CADENCE_DISTINCT_WINDOW_COUNT_V02 == 1_000
    assert temporal_v02.MAX_FH1_CADENCE_SLOT_INDEX_V02 == 99_999
    assert (
        temporal_v02.MAX_FH1_CADENCE_DISTINCT_WINDOW_COUNT_V02
        == artifact_index_v01.MAX_RETAINED_RECEIPTS_PER_SLOT
    )
    assert (
        temporal_v02.MAX_FH1_CADENCE_SLOT_INDEX_V02 == cadence_plan_v01.MAX_CADENCE_PLAN_SLOTS - 1
    )


@pytest.mark.parametrize(
    ("current", "previous", "expected"),
    [
        (NO_ATTEMPT, MULTIPLE, temporal_v02.NOT_EVALUABLE_NO_ATTEMPT),
        (MULTIPLE, NO_ATTEMPT, temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS),
        (MULTIPLE, MULTIPLE, temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS),
    ],
)
def test_current_cardinality_has_fixed_priority(
    current: temporal_v02.FH1CadenceDistinctWindowStateV02,
    previous: temporal_v02.FH1CadenceDistinctWindowStateV02,
    expected: str,
) -> None:
    assert temporal_v02.classify_fh1_cadence_temporal_relation_v02(1, current, previous) == expected


@pytest.mark.parametrize(
    ("current_start", "current_end", "expected"),
    [
        (
            BASE + timedelta(minutes=10),
            BASE + timedelta(minutes=20),
            temporal_v02.OVERLAP,
        ),
        (
            BASE + timedelta(minutes=15),
            BASE + timedelta(minutes=20),
            temporal_v02.OVERLAP,
        ),
        (
            BASE + timedelta(minutes=10),
            BASE + timedelta(minutes=25),
            temporal_v02.OVERLAP,
        ),
        (
            BASE + timedelta(minutes=5),
            BASE + timedelta(minutes=15),
            temporal_v02.BOTH_ENDPOINTS_REGRESSION,
        ),
        (
            BASE,
            BASE + timedelta(minutes=5),
            temporal_v02.BOTH_ENDPOINTS_REGRESSION,
        ),
    ],
    ids=(
        "exact-repeat",
        "strict-suffix",
        "same-start-expansion",
        "backward-overlap",
        "wholly-in-the-past",
    ),
)
def test_equal_expanding_and_backward_windows_have_explicit_semantics(
    current_start: datetime, current_end: datetime, expected: str
) -> None:
    assert (
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(
            1, _unique(current_start, current_end), _unique()
        )
        == expected
    )


@pytest.mark.parametrize(
    ("current_start", "current_end", "expected"),
    [
        (
            BASE + timedelta(minutes=20) - timedelta(microseconds=1),
            BASE + timedelta(minutes=25),
            temporal_v02.OVERLAP,
        ),
        (
            BASE + timedelta(minutes=20),
            BASE + timedelta(minutes=25),
            temporal_v02.CONTIGUOUS,
        ),
        (
            BASE + timedelta(minutes=20) + timedelta(microseconds=1),
            BASE + timedelta(minutes=25),
            temporal_v02.GAP,
        ),
        (
            BASE + timedelta(minutes=10) - timedelta(microseconds=1),
            BASE + timedelta(minutes=20),
            temporal_v02.START_ENDPOINT_REGRESSION,
        ),
        (
            BASE + timedelta(minutes=10),
            BASE + timedelta(minutes=20) - timedelta(microseconds=1),
            temporal_v02.END_ENDPOINT_REGRESSION,
        ),
        (
            BASE + timedelta(minutes=10) - timedelta(microseconds=1),
            BASE + timedelta(minutes=20) - timedelta(microseconds=1),
            temporal_v02.BOTH_ENDPOINTS_REGRESSION,
        ),
    ],
    ids=(
        "one-microsecond-overlap",
        "exact-boundary",
        "one-microsecond-gap",
        "start-regresses-one-microsecond",
        "end-regresses-one-microsecond",
        "both-regress-one-microsecond",
    ),
)
def test_microsecond_boundaries_are_exact(
    current_start: datetime, current_end: datetime, expected: str
) -> None:
    assert (
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(
            99_999, _unique(current_start, current_end), _unique()
        )
        == expected
    )


@pytest.mark.parametrize("count", [-1, 1_001])
def test_distinct_window_count_range_is_exact(count: int) -> None:
    with pytest.raises(temporal_v02.FH1CadenceTemporalRelationV02Error):
        temporal_v02.FH1CadenceDistinctWindowStateV02(count, None, None)


@pytest.mark.parametrize("count", [True, False, 1.0, "1", None])
def test_distinct_window_count_rejects_non_exact_integers(count: object) -> None:
    with pytest.raises(TypeError):
        temporal_v02.FH1CadenceDistinctWindowStateV02(count, None, None)  # type: ignore[arg-type]


def test_distinct_window_count_rejects_an_integer_subclass() -> None:
    class IntegerSubclass(int):
        pass

    with pytest.raises(TypeError):
        temporal_v02.FH1CadenceDistinctWindowStateV02(
            IntegerSubclass(1), _text(BASE), _text(BASE + timedelta(minutes=1))
        )


@pytest.mark.parametrize("count", [0, 2, 1_000])
@pytest.mark.parametrize(
    ("start", "end"),
    [
        (_text(BASE), None),
        (None, _text(BASE + timedelta(minutes=1))),
        (_text(BASE), _text(BASE + timedelta(minutes=1))),
    ],
)
def test_nonunique_states_require_both_endpoints_to_be_null(
    count: int, start: str | None, end: str | None
) -> None:
    with pytest.raises(temporal_v02.FH1CadenceTemporalRelationV02Error):
        temporal_v02.FH1CadenceDistinctWindowStateV02(count, start, end)


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (None, _text(BASE + timedelta(minutes=1))),
        (_text(BASE), None),
        (1, _text(BASE + timedelta(minutes=1))),
        (_text(BASE), b"2026-01-02T03:05:05.000000Z"),
    ],
)
def test_unique_state_requires_exact_string_endpoints(start: object, end: object) -> None:
    with pytest.raises(TypeError):
        temporal_v02.FH1CadenceDistinctWindowStateV02(1, start, end)  # type: ignore[arg-type]


def test_unique_state_rejects_a_string_subclass() -> None:
    class StringSubclass(str):
        pass

    with pytest.raises(TypeError):
        temporal_v02.FH1CadenceDistinctWindowStateV02(
            1,
            StringSubclass(_text(BASE)),
            _text(BASE + timedelta(minutes=1)),
        )


@pytest.mark.parametrize(
    "bad_timestamp",
    [
        "2026-01-02T03:04:05Z",
        "2026-01-02T03:04:05.00000Z",
        "2026-01-02T03:04:05.0000000Z",
        "2026-01-02T03:04:05.000000+00:00",
        "2026-01-02t03:04:05.000000Z",
        "2026-01-02T03:04:05.000000z",
        "2026-02-30T03:04:05.000000Z",
        "2026-01-02T24:00:00.000000Z",
        "2026-01-02T03:04:05.000000Z\n",
    ],
)
def test_unique_state_requires_canonical_valid_utc(bad_timestamp: str) -> None:
    with pytest.raises(temporal_v02.FH1CadenceTemporalRelationV02Error) as captured:
        temporal_v02.FH1CadenceDistinctWindowStateV02(
            1, bad_timestamp, _text(BASE + timedelta(days=1))
        )
    assert isinstance(captured.value.__cause__, cadence_plan_v01.FH1CadencePlanV01Error)


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (BASE, BASE),
        (BASE + timedelta(microseconds=1), BASE),
    ],
)
def test_unique_window_must_be_nonempty_and_forward(start: datetime, end: datetime) -> None:
    with pytest.raises(temporal_v02.FH1CadenceTemporalRelationV02Error):
        _unique(start, end)


@pytest.mark.parametrize("slot_index", [-1, 100_000])
def test_slot_index_range_is_exact(slot_index: int) -> None:
    with pytest.raises(temporal_v02.FH1CadenceTemporalRelationV02Error):
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(slot_index, _unique(), None)


@pytest.mark.parametrize("slot_index", [True, False, 0.0, "0", None])
def test_slot_index_rejects_non_exact_integers(slot_index: object) -> None:
    with pytest.raises(TypeError):
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(slot_index, _unique(), None)


def test_slot_index_rejects_an_integer_subclass() -> None:
    class IntegerSubclass(int):
        pass

    with pytest.raises(TypeError):
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(IntegerSubclass(0), _unique(), None)


def test_slot_zero_requires_exact_null_previous_state() -> None:
    with pytest.raises(temporal_v02.FH1CadenceTemporalRelationV02Error):
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(0, _unique(), NO_ATTEMPT)


def test_later_slot_requires_exact_previous_state() -> None:
    with pytest.raises(TypeError):
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(1, _unique(), None)


def test_current_and_previous_states_require_exact_class() -> None:
    class StateSubclass(temporal_v02.FH1CadenceDistinctWindowStateV02):
        pass

    child = StateSubclass(1, _text(BASE), _text(BASE + timedelta(minutes=1)))
    with pytest.raises(TypeError):
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(0, child, None)
    with pytest.raises(TypeError):
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(1, _unique(), child)
    with pytest.raises(TypeError):
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(0, object(), None)


def test_classifier_revalidates_a_forged_exact_state() -> None:
    forged = object.__new__(temporal_v02.FH1CadenceDistinctWindowStateV02)
    object.__setattr__(forged, "distinct_window_count", 1)
    object.__setattr__(forged, "window_start_at", _text(BASE))
    object.__setattr__(forged, "window_end_at", None)
    with pytest.raises(TypeError):
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(0, forged, None)


def test_current_priority_does_not_short_circuit_malformed_previous_input() -> None:
    forged = object.__new__(temporal_v02.FH1CadenceDistinctWindowStateV02)
    object.__setattr__(forged, "distinct_window_count", 2)
    object.__setattr__(forged, "window_start_at", _text(BASE))
    object.__setattr__(forged, "window_end_at", None)
    with pytest.raises(temporal_v02.FH1CadenceTemporalRelationV02Error):
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(1, NO_ATTEMPT, forged)


def test_distinct_window_state_is_strictly_immutable_and_slotted() -> None:
    state = _unique()
    assert not hasattr(state, "__dict__")
    with pytest.raises(FrozenInstanceError):
        state.distinct_window_count = 0  # type: ignore[misc]
    with pytest.raises((AttributeError, TypeError)):
        state.unexpected = "field"  # type: ignore[attr-defined]


def test_classification_is_deterministic_and_has_no_stateful_progression() -> None:
    current = _unique(BASE + timedelta(minutes=15), BASE + timedelta(minutes=25))
    previous = _unique()
    observed = tuple(
        temporal_v02.classify_fh1_cadence_temporal_relation_v02(50_000, current, previous)
        for _ in range(1_000)
    )
    assert observed == (temporal_v02.OVERLAP,) * 1_000


def test_v02_wrapper_does_not_change_v01_timestamp_error_semantics() -> None:
    invalid = "2026-01-02T03:04:05Z"
    with pytest.raises(cadence_plan_v01.FH1CadencePlanV01Error):
        cadence_plan_v01._timestamp(invalid, name="v0.1 timestamp")
    with pytest.raises(temporal_v02.FH1CadenceTemporalRelationV02Error):
        temporal_v02.FH1CadenceDistinctWindowStateV02(
            1, invalid, _text(BASE + timedelta(minutes=1))
        )
