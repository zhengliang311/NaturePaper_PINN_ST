"""Pure adjacent actual-window relation classification for F-H1 cadence v0.2.

This module is the smallest successor needed to retain temporal regressions as
observed cadence evidence.  It classifies only the current slot's distinct-window
state relative to the immediately preceding slot.  It does not select attempts,
reconcile a cadence plan, construct slot outcomes, or confer scientific validity.

The classifier is constant-space and has no I/O.  Its half-open windows are
``[start, end)``: equality of the previous end and current start is contiguous,
while one microsecond on either side is respectively overlap or gap.  A structurally
valid regression is returned as a relation state; it is deliberately not raised as
an error.

The caller remains responsible for mechanically deriving each count from distinct
complete-file SHA-256 digests of actual requested-window artifacts and for supplying
states from adjacent plan slot indexes.  Multiple receipts bound to the same window
therefore still have count one.  This module does not prove those upstream facts.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final

from . import fh1_cadence_artifact_index_v01 as artifact_index_v01
from . import fh1_cadence_plan_v01 as cadence_plan_v01

MAX_FH1_CADENCE_DISTINCT_WINDOW_COUNT_V02: Final = artifact_index_v01.MAX_RETAINED_RECEIPTS_PER_SLOT
MAX_FH1_CADENCE_SLOT_INDEX_V02: Final = cadence_plan_v01.MAX_CADENCE_PLAN_SLOTS - 1

GENESIS: Final = "GENESIS"
CONTIGUOUS: Final = "CONTIGUOUS"
GAP: Final = "GAP"
OVERLAP: Final = "OVERLAP"
BOTH_ENDPOINTS_REGRESSION: Final = "BOTH_ENDPOINTS_REGRESSION"
START_ENDPOINT_REGRESSION: Final = "START_ENDPOINT_REGRESSION"
END_ENDPOINT_REGRESSION: Final = "END_ENDPOINT_REGRESSION"
NOT_EVALUABLE_NO_ATTEMPT: Final = "NOT_EVALUABLE_NO_ATTEMPT"
NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT: Final = "NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT"
NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS: Final = "NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS"

FH1_CADENCE_TEMPORAL_RELATION_STATES_V02: Final = frozenset(
    {
        GENESIS,
        CONTIGUOUS,
        GAP,
        OVERLAP,
        BOTH_ENDPOINTS_REGRESSION,
        START_ENDPOINT_REGRESSION,
        END_ENDPOINT_REGRESSION,
        NOT_EVALUABLE_NO_ATTEMPT,
        NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT,
        NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS,
    }
)


class FH1CadenceTemporalRelationV02Error(ValueError):
    """Raised when v0.2 adjacent-window classifier input is structurally invalid."""


def _exact_int(value: object, *, name: str, minimum: int, maximum: int) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if value < minimum or value > maximum:
        raise FH1CadenceTemporalRelationV02Error(f"{name} is outside its allowed bounds")
    return value


def _timestamp(value: object, *, name: str) -> datetime:
    """Reuse the frozen v0.1 canonical-UTC grammar under the v0.2 error type."""

    try:
        return cadence_plan_v01._timestamp(value, name=name)
    except cadence_plan_v01.FH1CadencePlanV01Error as exc:
        raise FH1CadenceTemporalRelationV02Error(
            f"{name} is not canonical valid UTC with six microsecond digits"
        ) from exc


def _validate_state_fields(
    distinct_window_count: object,
    window_start_at: object,
    window_end_at: object,
    *,
    name: str,
) -> tuple[int, datetime | None, datetime | None]:
    count = _exact_int(
        distinct_window_count,
        name=f"{name}.distinct_window_count",
        minimum=0,
        maximum=MAX_FH1_CADENCE_DISTINCT_WINDOW_COUNT_V02,
    )
    if count != 1:
        if window_start_at is not None or window_end_at is not None:
            raise FH1CadenceTemporalRelationV02Error(
                f"{name} endpoints must both be null unless exactly one distinct window exists"
            )
        return count, None, None

    start = _timestamp(window_start_at, name=f"{name}.window_start_at")
    end = _timestamp(window_end_at, name=f"{name}.window_end_at")
    if start >= end:
        raise FH1CadenceTemporalRelationV02Error(
            f"{name}.window_start_at must precede {name}.window_end_at"
        )
    return count, start, end


@dataclass(frozen=True, slots=True)
class FH1CadenceDistinctWindowStateV02:
    """Exact distinct actual-window state for one cadence slot.

    Endpoints are present only when the slot binds exactly one distinct actual
    requested-window complete-file digest.  Cardinality zero means no attempt;
    cardinality greater than one means that selecting one observed window would be
    ambiguous.  Repeated receipts that bind the same digest retain cardinality one.
    """

    distinct_window_count: int
    window_start_at: str | None
    window_end_at: str | None

    def __post_init__(self) -> None:
        _validate_state_fields(
            self.distinct_window_count,
            self.window_start_at,
            self.window_end_at,
            name="distinct-window state",
        )


def _validated_state(value: object, *, name: str) -> tuple[int, datetime | None, datetime | None]:
    if type(value) is not FH1CadenceDistinctWindowStateV02:
        raise TypeError(f"{name} must have exact FH1CadenceDistinctWindowStateV02 type")
    return _validate_state_fields(
        value.distinct_window_count,
        value.window_start_at,
        value.window_end_at,
        name=name,
    )


def classify_fh1_cadence_temporal_relation_v02(
    slot_index: object,
    current_window_state: object,
    previous_window_state: object,
) -> str:
    """Classify one current actual window against its immediately adjacent slot.

    Current-slot cardinality has precedence over genesis and previous-slot
    cardinality.  For two unique windows, endpoint regressions have precedence over
    ordinary half-open contiguity, gap, and overlap states.
    """

    checked_slot_index = _exact_int(
        slot_index,
        name="slot_index",
        minimum=0,
        maximum=MAX_FH1_CADENCE_SLOT_INDEX_V02,
    )
    current_count, current_start, current_end = _validated_state(
        current_window_state, name="current_window_state"
    )

    if checked_slot_index == 0:
        if previous_window_state is not None:
            raise FH1CadenceTemporalRelationV02Error(
                "slot zero must not have a previous window state"
            )
        previous_count = None
        previous_start = None
        previous_end = None
    else:
        previous_count, previous_start, previous_end = _validated_state(
            previous_window_state, name="previous_window_state"
        )

    if current_count == 0:
        return NOT_EVALUABLE_NO_ATTEMPT
    if current_count > 1:
        return NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
    if checked_slot_index == 0:
        return GENESIS

    assert previous_count is not None
    if previous_count == 0:
        return NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT
    if previous_count > 1:
        return NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS

    assert current_start is not None
    assert current_end is not None
    assert previous_start is not None
    assert previous_end is not None
    start_regresses = current_start < previous_start
    end_regresses = current_end < previous_end
    if start_regresses and end_regresses:
        return BOTH_ENDPOINTS_REGRESSION
    if start_regresses:
        return START_ENDPOINT_REGRESSION
    if end_regresses:
        return END_ENDPOINT_REGRESSION
    if previous_end == current_start:
        return CONTIGUOUS
    if previous_end < current_start:
        return GAP
    return OVERLAP


__all__ = [
    "BOTH_ENDPOINTS_REGRESSION",
    "CONTIGUOUS",
    "END_ENDPOINT_REGRESSION",
    "FH1_CADENCE_TEMPORAL_RELATION_STATES_V02",
    "GAP",
    "GENESIS",
    "MAX_FH1_CADENCE_DISTINCT_WINDOW_COUNT_V02",
    "MAX_FH1_CADENCE_SLOT_INDEX_V02",
    "NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT",
    "NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS",
    "NOT_EVALUABLE_NO_ATTEMPT",
    "OVERLAP",
    "START_ENDPOINT_REGRESSION",
    "FH1CadenceDistinctWindowStateV02",
    "FH1CadenceTemporalRelationV02Error",
    "classify_fh1_cadence_temporal_relation_v02",
]
