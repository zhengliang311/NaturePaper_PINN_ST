"""Bounded mechanical F-H1 cadence-slot outcomes for the v0.2 tuple.

One canonical, self-hashing outcome is emitted for every planned slot.  The
builder first derives the v0.2 reconciliation identity through the complete
original-plan/original-cut artifact-index bridge.  It then replays the exact
segment corpus and receipt artifacts, ranks attempts only by global receipt
position, and derives timing, status, requested-window, and adjacent-window
classifications without accepting any caller-supplied identity or aggregate.

Endpoint regressions are retained as evaluable cadence deviations.  This module
does not validate an external anchor, construct a reconciliation manifest, or
establish cadence conformance, source authenticity, traffic-event completeness,
traffic-signal-control resilience, or physics-informed model performance.

The bounded resource measure counts exact canonical byte strings retained by
this codec: parser input plus its complete line snapshots, or generated record
parts plus their final concatenation.  It is not a process-RSS bound and
excludes Python object overhead, caller-resident non-outcome evidence, and
lower-layer replay objects.  Evidence that exceeds the selected bound requires
a future streaming outcome writer; that condition does not establish either
structural validity or invalidity.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Any, Final

from . import fh1_cadence_artifact_index_v01 as artifact_index_v01
from . import fh1_cadence_plan_v01 as plan_v01
from . import fh1_cadence_plan_v02 as plan_v02
from . import fh1_cadence_reconciliation_identity_v02 as identity_v02
from . import fh1_cadence_temporal_relation_v02 as temporal_v02
from . import fh1_discovery_poll_corpus_cut_v01 as corpus_cut_v01
from . import fh1_discovery_poll_ledger as receipt_v01
from . import fh1_discovery_poll_ledger_v02 as ledger_v02
from . import fh1_discovery_poll_receipt_v02 as receipt_v02
from . import fh1_discovery_poll_segment_chain_v03 as segment_v03
from . import fh1_transport_page_manifest as transport_v01

CADENCE_SLOT_OUTCOME_V02_SCHEMA_VERSION: Final = "FH1-CADENCE-SLOT-OUTCOME-v0.2"
MAX_CADENCE_SLOT_OUTCOME_V02_BYTES: Final = 32 * 1024 * 1024
MAX_CADENCE_SLOT_OUTCOMES_V02_JSONL_BYTES: Final = 4 * 1024 * 1024 * 1024
DEFAULT_SLOT_OUTCOME_V02_IN_MEMORY_BUDGET_BYTES: Final = 64 * 1024 * 1024
MAX_EXACT_INTEGER: Final = (1 << 63) - 1
MIN_SIGNED_EXACT_INTEGER: Final = -(1 << 63)
_MICROSECONDS_PER_SECOND: Final = 1_000_000
_MICROSECONDS_PER_DAY: Final = 86_400 * _MICROSECONDS_PER_SECOND
_MIN_CANONICAL_TIMESTAMP_MICROSECONDS: Final = 0
_MAX_CANONICAL_TIMESTAMP_MICROSECONDS: Final = (
    (datetime.max.toordinal() - 1) * _MICROSECONDS_PER_DAY
    + 86_399 * _MICROSECONDS_PER_SECOND
    + 999_999
)

ONE_RECORDED_ATTEMPT: Final = "ONE_RECORDED_ATTEMPT"
MULTIPLE_RECORDED_ATTEMPTS: Final = "MULTIPLE_RECORDED_ATTEMPTS"
NO_RECORDED_ATTEMPT: Final = "NO_RECORDED_ATTEMPT"
PREDECLARED_SUSPENSION: Final = "PREDECLARED_SUSPENSION"
UNEXPECTED_ATTEMPT_DURING_SUSPENSION: Final = "UNEXPECTED_ATTEMPT_DURING_SUSPENSION"

EXACT: Final = "EXACT"
MISMATCH: Final = "MISMATCH"

AS_PLANNED_GENESIS: Final = "AS_PLANNED_GENESIS"
GENESIS_WINDOW_BOUNDARY_MISMATCH: Final = "GENESIS_WINDOW_BOUNDARY_MISMATCH"
AS_PLANNED_CONTIGUOUS: Final = "AS_PLANNED_CONTIGUOUS"
AS_PLANNED_EXPECTED_OVERLAP: Final = "AS_PLANNED_EXPECTED_OVERLAP"
UNEXPECTED_CONTIGUITY: Final = "UNEXPECTED_CONTIGUITY"
UNEXPECTED_GAP: Final = "UNEXPECTED_GAP"
UNEXPECTED_OVERLAP: Final = "UNEXPECTED_OVERLAP"
WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION: Final = "WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION"
NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION: Final = "NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION"
NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION: Final = (
    "NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION"
)
UNEXPECTED_START_ENDPOINT_REGRESSION: Final = "UNEXPECTED_START_ENDPOINT_REGRESSION"
UNEXPECTED_END_ENDPOINT_REGRESSION: Final = "UNEXPECTED_END_ENDPOINT_REGRESSION"
UNEXPECTED_BOTH_ENDPOINTS_REGRESSION: Final = "UNEXPECTED_BOTH_ENDPOINTS_REGRESSION"

EARLY: Final = "EARLY"
ON_TIME: Final = "ON_TIME"
LATE: Final = "LATE"

FH1_CADENCE_SLOT_OUTCOME_STATES_V02: Final = frozenset(
    {
        ONE_RECORDED_ATTEMPT,
        MULTIPLE_RECORDED_ATTEMPTS,
        NO_RECORDED_ATTEMPT,
        PREDECLARED_SUSPENSION,
        UNEXPECTED_ATTEMPT_DURING_SUSPENSION,
    }
)
FH1_CADENCE_ACTUAL_WINDOW_MATCH_STATES_V02: Final = frozenset(
    {
        EXACT,
        MISMATCH,
        temporal_v02.NOT_EVALUABLE_NO_ATTEMPT,
        temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS,
    }
)
FH1_CADENCE_WINDOW_RELATION_ASSESSMENTS_V02: Final = frozenset(
    {
        AS_PLANNED_GENESIS,
        GENESIS_WINDOW_BOUNDARY_MISMATCH,
        AS_PLANNED_CONTIGUOUS,
        AS_PLANNED_EXPECTED_OVERLAP,
        UNEXPECTED_CONTIGUITY,
        UNEXPECTED_GAP,
        UNEXPECTED_OVERLAP,
        WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION,
        NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION,
        NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION,
        temporal_v02.NOT_EVALUABLE_NO_ATTEMPT,
        temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT,
        temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS,
        UNEXPECTED_START_ENDPOINT_REGRESSION,
        UNEXPECTED_END_ENDPOINT_REGRESSION,
        UNEXPECTED_BOTH_ENDPOINTS_REGRESSION,
    }
)
FH1_CADENCE_RECEIPT_STATUS_STATES_V02: Final = tuple(
    state.value for state in receipt_v01.DiscoveryPollStatus
)

_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_PROVENANCE = object()
_OUTCOME_KEYS: Final = {
    "schema_version",
    "reconciliation_id",
    "plan_manifest_file_sha256",
    "slot_id",
    "slot_index",
    "planned_slot_file_sha256",
    "slot_disposition",
    "slot_outcome",
    "attempt_count",
    "attempts",
    "receipt_status_counts",
    "expected_requested_window_file_sha256",
    "actual_window_match",
    "actual_previous_window_relation",
    "window_relation_assessment",
    "outcome_body_sha256",
}
_ATTEMPT_KEYS: Final = {
    "attempt_sequence_within_slot",
    "receipt_schema_version",
    "receipt_body_sha256",
    "global_receipt_position",
    "segment_index",
    "segment_position",
    "receipt_status",
    "started_at",
    "completed_at",
    "retrieved_at",
    "ledger_observed_at",
    "start_timing_class",
    "start_delta_microseconds",
    "completion_timing_class",
    "actual_requested_window_file_sha256",
    "transport_manifest_file_sha256",
    "exchange_count",
    "retry_edge_count",
}
_RELATION_ASSESSMENT_PAIRS: Final = {
    temporal_v02.GENESIS: {AS_PLANNED_GENESIS, GENESIS_WINDOW_BOUNDARY_MISMATCH},
    temporal_v02.CONTIGUOUS: {
        AS_PLANNED_CONTIGUOUS,
        UNEXPECTED_CONTIGUITY,
        WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION,
    },
    temporal_v02.GAP: {UNEXPECTED_GAP},
    temporal_v02.OVERLAP: {
        AS_PLANNED_EXPECTED_OVERLAP,
        UNEXPECTED_OVERLAP,
        WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION,
    },
    temporal_v02.START_ENDPOINT_REGRESSION: {UNEXPECTED_START_ENDPOINT_REGRESSION},
    temporal_v02.END_ENDPOINT_REGRESSION: {UNEXPECTED_END_ENDPOINT_REGRESSION},
    temporal_v02.BOTH_ENDPOINTS_REGRESSION: {UNEXPECTED_BOTH_ENDPOINTS_REGRESSION},
    temporal_v02.NOT_EVALUABLE_NO_ATTEMPT: {
        temporal_v02.NOT_EVALUABLE_NO_ATTEMPT,
        NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION,
    },
    temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT: {
        temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT,
        NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION,
    },
    temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS: {
        temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
    },
}


class FH1CadenceSlotOutcomeV02Error(ValueError):
    """Raised when a v0.2 outcome corpus or evidence binding is invalid."""


class FH1CadenceSlotOutcomeV02ResourceError(RuntimeError):
    """Base class for bounded local resource conditions without a validity claim."""


class FH1CadenceSlotOutcomeV02StreamingRequired(FH1CadenceSlotOutcomeV02ResourceError):
    """Raised when canonical outcome bytes exceed the selected bounded mode."""

    def __init__(self, *, required_bytes: int, budget_bytes: int) -> None:
        self.minimum_required_bytes = required_bytes
        self.required_bytes = required_bytes
        self.budget_bytes = budget_bytes
        super().__init__(
            "cadence slot outcomes require streaming mode "
            f"(observed canonical-JSONL lower bound {required_bytes} bytes exceeds "
            f"{budget_bytes}-byte in-memory budget)"
        )


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(value: object, *, maximum: int, name: str) -> bytes:
    try:
        raw = (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            + b"\n"
        )
    except (TypeError, ValueError, RecursionError) as exc:
        raise FH1CadenceSlotOutcomeV02Error(f"{name} is not finite JSON") from exc
    if len(raw) > maximum:
        raise FH1CadenceSlotOutcomeV02Error(f"{name} exceeds its canonical byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FH1CadenceSlotOutcomeV02Error(f"duplicate outcome key {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise FH1CadenceSlotOutcomeV02Error(
        f"non-finite cadence-slot outcome constant {value!r} is forbidden"
    )


def _exact_int(
    value: object,
    *,
    name: str,
    minimum: int = 0,
    maximum: int = MAX_EXACT_INTEGER,
) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if value < minimum or value > maximum:
        raise FH1CadenceSlotOutcomeV02Error(f"{name} is outside its allowed bounds")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    if _SHA256.fullmatch(value) is None:
        raise FH1CadenceSlotOutcomeV02Error(f"{name} is not a lowercase SHA-256 digest")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    if _SAFE_ID.fullmatch(value) is None:
        raise FH1CadenceSlotOutcomeV02Error(f"{name} is not a safe identifier")
    return value


def _enum(value: object, allowed: frozenset[str] | set[str], *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    if value not in allowed:
        raise FH1CadenceSlotOutcomeV02Error(f"{name} has an unsupported state")
    return value


def _timestamp(value: object, *, name: str) -> datetime:
    try:
        return plan_v01._timestamp(value, name=name)
    except plan_v01.FH1CadencePlanV01Error as exc:
        raise FH1CadenceSlotOutcomeV02Error(f"{name} is not canonical valid UTC") from exc


def _in_memory_budget(value: object) -> int:
    return _exact_int(
        value,
        name="slot-outcome in-memory budget",
        minimum=1,
        maximum=MAX_EXACT_INTEGER,
    )


def _validated_status_counts(value: object, *, attempt_count: int) -> dict[str, int]:
    if type(value) is not dict or set(value) != set(FH1_CADENCE_RECEIPT_STATUS_STATES_V02):
        raise FH1CadenceSlotOutcomeV02Error(
            "receipt-status counts do not have the exact eight-state key set"
        )
    checked = {
        state: _exact_int(value[state], name=f"receipt status count {state}")
        for state in FH1_CADENCE_RECEIPT_STATUS_STATES_V02
    }
    if sum(checked.values()) != attempt_count:
        raise FH1CadenceSlotOutcomeV02Error("receipt-status counts do not sum to attempt count")
    return checked


def _validated_attempt(value: object, *, expected_sequence: int) -> dict[str, Any]:
    if type(value) is not dict or set(value) != _ATTEMPT_KEYS:
        raise FH1CadenceSlotOutcomeV02Error("attempt item has an unexpected schema")
    sequence = _exact_int(
        value["attempt_sequence_within_slot"],
        name="attempt sequence within slot",
        maximum=artifact_index_v01.MAX_RETAINED_RECEIPTS_PER_SLOT - 1,
    )
    if sequence != expected_sequence:
        raise FH1CadenceSlotOutcomeV02Error(
            "attempt sequence within slot is not contiguous from zero"
        )
    if value["receipt_schema_version"] != receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION:
        raise FH1CadenceSlotOutcomeV02Error("attempt receipt schema version differs")
    _digest(value["receipt_body_sha256"], name="attempt receipt body digest")
    _exact_int(
        value["global_receipt_position"],
        name="global receipt position",
        maximum=corpus_cut_v01.MAX_CORPUS_CUT_RECEIPTS - 1,
    )
    _exact_int(
        value["segment_index"],
        name="attempt segment index",
        maximum=segment_v03.MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS - 1,
    )
    _exact_int(
        value["segment_position"],
        name="attempt segment position",
        maximum=ledger_v02.MAX_POLL_RECEIPTS_PER_SEGMENT - 1,
    )
    _enum(
        value["receipt_status"],
        frozenset(FH1_CADENCE_RECEIPT_STATUS_STATES_V02),
        name="attempt receipt status",
    )
    started = _timestamp(value["started_at"], name="attempt started_at")
    completed = _timestamp(value["completed_at"], name="attempt completed_at")
    retrieved = _timestamp(value["retrieved_at"], name="attempt retrieved_at")
    observed = _timestamp(value["ledger_observed_at"], name="attempt ledger_observed_at")
    if not started <= completed <= retrieved <= observed:
        raise FH1CadenceSlotOutcomeV02Error("attempt clocks are out of order")
    _enum(value["start_timing_class"], {EARLY, ON_TIME, LATE}, name="start timing class")
    _exact_int(
        value["start_delta_microseconds"],
        name="start delta microseconds",
        minimum=MIN_SIGNED_EXACT_INTEGER,
    )
    _enum(value["completion_timing_class"], {ON_TIME, LATE}, name="completion timing class")
    _digest(
        value["actual_requested_window_file_sha256"],
        name="actual requested-window file digest",
    )
    _digest(value["transport_manifest_file_sha256"], name="transport manifest file digest")
    exchange_count = _exact_int(
        value["exchange_count"],
        name="attempt exchange count",
        minimum=1,
        maximum=transport_v01.MAX_EXCHANGES_PER_ATTEMPT,
    )
    retry_count = _exact_int(
        value["retry_edge_count"],
        name="attempt retry-edge count",
        maximum=transport_v01.MAX_RETRIES_PER_ATTEMPT,
    )
    if retry_count >= exchange_count:
        raise FH1CadenceSlotOutcomeV02Error(
            "attempt retry-edge count cannot reach or exceed exchange count"
        )
    return value


def _slot_outcome_for(slot_disposition: str, attempt_count: int) -> str:
    if slot_disposition == "DUE":
        if attempt_count == 0:
            return NO_RECORDED_ATTEMPT
        if attempt_count == 1:
            return ONE_RECORDED_ATTEMPT
        return MULTIPLE_RECORDED_ATTEMPTS
    if attempt_count == 0:
        return PREDECLARED_SUSPENSION
    return UNEXPECTED_ATTEMPT_DURING_SUSPENSION


def _validated_outcome_payload_bytes(raw: object) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("cadence-slot outcome bytes must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_CADENCE_SLOT_OUTCOME_V02_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise FH1CadenceSlotOutcomeV02Error(
            "cadence-slot outcome must be one bounded LF-terminated JSON object"
        )
    try:
        payload = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, FH1CadenceSlotOutcomeV02Error):
            raise
        raise FH1CadenceSlotOutcomeV02Error("cadence-slot outcome is invalid JSON") from exc
    if type(payload) is not dict or set(payload) != _OUTCOME_KEYS:
        raise FH1CadenceSlotOutcomeV02Error("cadence-slot outcome has an unexpected schema")
    if payload["schema_version"] != CADENCE_SLOT_OUTCOME_V02_SCHEMA_VERSION:
        raise FH1CadenceSlotOutcomeV02Error("cadence-slot outcome schema version differs")
    _digest(payload["reconciliation_id"], name="reconciliation ID")
    _digest(payload["plan_manifest_file_sha256"], name="plan manifest file digest")
    _identifier(payload["slot_id"], name="slot ID")
    _exact_int(
        payload["slot_index"],
        name="slot index",
        maximum=plan_v01.MAX_CADENCE_PLAN_SLOTS - 1,
    )
    _digest(payload["planned_slot_file_sha256"], name="planned-slot file digest")
    disposition = _enum(
        payload["slot_disposition"],
        {"DUE", "PREDECLARED_SUSPENSION"},
        name="slot disposition",
    )
    outcome = _enum(
        payload["slot_outcome"],
        FH1_CADENCE_SLOT_OUTCOME_STATES_V02,
        name="slot outcome",
    )
    attempt_count = _exact_int(
        payload["attempt_count"],
        name="attempt count",
        maximum=artifact_index_v01.MAX_RETAINED_RECEIPTS_PER_SLOT,
    )
    attempts = payload["attempts"]
    if type(attempts) is not list or len(attempts) != attempt_count:
        raise FH1CadenceSlotOutcomeV02Error("attempt list extent differs from attempt count")
    checked_attempts = [
        _validated_attempt(attempt, expected_sequence=sequence)
        for sequence, attempt in enumerate(attempts)
    ]
    globals_in_slot = [int(attempt["global_receipt_position"]) for attempt in checked_attempts]
    if globals_in_slot != sorted(globals_in_slot) or len(set(globals_in_slot)) != len(
        globals_in_slot
    ):
        raise FH1CadenceSlotOutcomeV02Error(
            "attempts are not uniquely ranked by ascending global receipt position"
        )
    receipt_digests = [str(attempt["receipt_body_sha256"]) for attempt in checked_attempts]
    if len(set(receipt_digests)) != len(receipt_digests):
        raise FH1CadenceSlotOutcomeV02Error("a receipt recurs within one slot outcome")
    status_counts = _validated_status_counts(
        payload["receipt_status_counts"], attempt_count=attempt_count
    )
    observed_status_counts = {
        state: sum(attempt["receipt_status"] == state for attempt in checked_attempts)
        for state in FH1_CADENCE_RECEIPT_STATUS_STATES_V02
    }
    if status_counts != observed_status_counts:
        raise FH1CadenceSlotOutcomeV02Error(
            "receipt-status counts differ from the complete attempt list"
        )
    if outcome != _slot_outcome_for(disposition, attempt_count):
        raise FH1CadenceSlotOutcomeV02Error(
            "slot outcome differs from disposition and attempt count"
        )
    _digest(
        payload["expected_requested_window_file_sha256"],
        name="expected requested-window file digest",
    )
    window_match = _enum(
        payload["actual_window_match"],
        FH1_CADENCE_ACTUAL_WINDOW_MATCH_STATES_V02,
        name="actual-window match",
    )
    relation = _enum(
        payload["actual_previous_window_relation"],
        temporal_v02.FH1_CADENCE_TEMPORAL_RELATION_STATES_V02,
        name="actual previous-window relation",
    )
    assessment = _enum(
        payload["window_relation_assessment"],
        FH1_CADENCE_WINDOW_RELATION_ASSESSMENTS_V02,
        name="window-relation assessment",
    )
    if assessment not in _RELATION_ASSESSMENT_PAIRS[relation]:
        raise FH1CadenceSlotOutcomeV02Error("raw adjacent-window relation and assessment differ")
    if attempt_count == 0:
        if (
            window_match != temporal_v02.NOT_EVALUABLE_NO_ATTEMPT
            or relation != temporal_v02.NOT_EVALUABLE_NO_ATTEMPT
        ):
            raise FH1CadenceSlotOutcomeV02Error(
                "zero-attempt outcome has an evaluable or nonzero window state"
            )
    elif window_match == temporal_v02.NOT_EVALUABLE_NO_ATTEMPT:
        raise FH1CadenceSlotOutcomeV02Error(
            "nonzero-attempt outcome is labelled as no-attempt window evidence"
        )
    if (
        window_match == temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
        and relation != temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
    ):
        raise FH1CadenceSlotOutcomeV02Error(
            "multiple current windows have an incompatible raw relation"
        )
    observed_body = _digest(payload["outcome_body_sha256"], name="outcome body digest")
    body = dict(payload)
    del body["outcome_body_sha256"]
    expected_body = _sha256(
        _canonical_json_bytes(
            body,
            maximum=MAX_CADENCE_SLOT_OUTCOME_V02_BYTES,
            name="cadence-slot outcome body",
        )
    )
    if observed_body != expected_body:
        raise FH1CadenceSlotOutcomeV02Error("cadence-slot outcome body digest differs")
    if (
        _canonical_json_bytes(
            payload,
            maximum=MAX_CADENCE_SLOT_OUTCOME_V02_BYTES,
            name="cadence-slot outcome",
        )
        != raw
    ):
        raise FH1CadenceSlotOutcomeV02Error("cadence-slot outcome is not canonical JSON")
    return payload


def _validate_cross_outcome_window_states(records: tuple[dict[str, Any], ...]) -> None:
    distinct_counts: list[int] = []
    matches: list[str] = []
    for record in records:
        actual_digests = {
            attempt["actual_requested_window_file_sha256"] for attempt in record["attempts"]
        }
        distinct_count = len(actual_digests)
        distinct_counts.append(distinct_count)
        if distinct_count == 0:
            expected_match = temporal_v02.NOT_EVALUABLE_NO_ATTEMPT
        elif distinct_count > 1:
            expected_match = temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
        else:
            expected_match = (
                EXACT
                if next(iter(actual_digests)) == record["expected_requested_window_file_sha256"]
                else MISMATCH
            )
        if record["actual_window_match"] != expected_match:
            raise FH1CadenceSlotOutcomeV02Error(
                "actual-window match differs from complete attempt digest cardinality"
            )
        matches.append(expected_match)

    evaluable_adjacent_relations = {
        temporal_v02.CONTIGUOUS,
        temporal_v02.GAP,
        temporal_v02.OVERLAP,
        temporal_v02.START_ENDPOINT_REGRESSION,
        temporal_v02.END_ENDPOINT_REGRESSION,
        temporal_v02.BOTH_ENDPOINTS_REGRESSION,
    }
    for slot_index, record in enumerate(records):
        current_count = distinct_counts[slot_index]
        relation = record["actual_previous_window_relation"]
        assessment = record["window_relation_assessment"]
        if current_count == 0:
            expected_assessment = (
                NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION
                if record["slot_disposition"] == "PREDECLARED_SUSPENSION"
                else temporal_v02.NOT_EVALUABLE_NO_ATTEMPT
            )
            if (
                relation != temporal_v02.NOT_EVALUABLE_NO_ATTEMPT
                or assessment != expected_assessment
            ):
                raise FH1CadenceSlotOutcomeV02Error(
                    "zero-window current-slot cardinality precedence differs"
                )
            continue
        if current_count > 1:
            if (
                relation != temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
                or assessment != temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
            ):
                raise FH1CadenceSlotOutcomeV02Error(
                    "multiple current-window cardinality precedence differs"
                )
            continue
        if slot_index == 0:
            expected_assessment = (
                AS_PLANNED_GENESIS
                if matches[slot_index] == EXACT
                else GENESIS_WINDOW_BOUNDARY_MISMATCH
            )
            if relation != temporal_v02.GENESIS or assessment != expected_assessment:
                raise FH1CadenceSlotOutcomeV02Error(
                    "unique slot-zero window does not have exact genesis precedence"
                )
            continue

        previous_count = distinct_counts[slot_index - 1]
        previous = records[slot_index - 1]
        if previous_count == 0:
            expected_assessment = (
                NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION
                if previous["slot_disposition"] == "PREDECLARED_SUSPENSION"
                else temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT
            )
            if (
                relation != temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT
                or assessment != expected_assessment
            ):
                raise FH1CadenceSlotOutcomeV02Error(
                    "missing adjacent-window cardinality precedence differs"
                )
            continue
        if previous_count > 1:
            if (
                relation != temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
                or assessment != temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
            ):
                raise FH1CadenceSlotOutcomeV02Error(
                    "multiple previous-window cardinality precedence differs"
                )
            continue
        if relation not in evaluable_adjacent_relations:
            raise FH1CadenceSlotOutcomeV02Error(
                "two unique adjacent windows have a non-evaluable raw relation"
            )
        both_exact = matches[slot_index] == EXACT and matches[slot_index - 1] == EXACT
        if both_exact:
            exact_assessment = {
                temporal_v02.CONTIGUOUS: AS_PLANNED_CONTIGUOUS,
                temporal_v02.OVERLAP: AS_PLANNED_EXPECTED_OVERLAP,
            }.get(relation)
            if exact_assessment is None or assessment != exact_assessment:
                raise FH1CadenceSlotOutcomeV02Error(
                    "two exact adjacent windows are not assessed as their planned relation"
                )
        elif assessment in {AS_PLANNED_CONTIGUOUS, AS_PLANNED_EXPECTED_OVERLAP}:
            raise FH1CadenceSlotOutcomeV02Error(
                "an as-planned adjacent assessment has a mismatched window digest"
            )


def _timestamp_microseconds(value: object, *, name: str) -> int:
    parsed = _timestamp(value, name=name)
    return (
        (parsed.toordinal() - 1) * _MICROSECONDS_PER_DAY
        + (parsed.hour * 3_600 + parsed.minute * 60 + parsed.second) * _MICROSECONDS_PER_SECOND
        + parsed.microsecond
    )


def _validate_outcome_timing_satisfiability(
    records: tuple[dict[str, Any], ...],
) -> None:
    """Reject timing labels that no bounded v0.2 cadence plan can explain."""

    early_lower = 0
    early_upper = MAX_EXACT_INTEGER
    late_lower = 0
    late_upper = MAX_EXACT_INTEGER
    deadline_lower = 1
    deadline_upper = MAX_EXACT_INTEGER
    due_by_observed_slot: dict[int, int] = {}

    for record in records:
        slot_index = int(record["slot_index"])
        implied_slot_due: int | None = None
        for attempt in record["attempts"]:
            started = _timestamp_microseconds(attempt["started_at"], name="attempt started_at")
            start_delta = int(attempt["start_delta_microseconds"])
            implied_due = started - start_delta
            if not (
                _MIN_CANONICAL_TIMESTAMP_MICROSECONDS
                <= implied_due
                <= _MAX_CANONICAL_TIMESTAMP_MICROSECONDS
            ):
                raise FH1CadenceSlotOutcomeV02Error(
                    "attempt start and delta imply a due time outside datetime bounds"
                )
            if implied_slot_due is None:
                implied_slot_due = implied_due
            elif implied_due != implied_slot_due:
                raise FH1CadenceSlotOutcomeV02Error(
                    "attempts within one slot imply different due times"
                )

            start_class = attempt["start_timing_class"]
            if start_class == EARLY:
                if start_delta >= 0:
                    raise FH1CadenceSlotOutcomeV02Error(
                        "EARLY start timing has a nonnegative delta"
                    )
                early_upper = min(early_upper, -start_delta - 1)
            elif start_class == ON_TIME:
                if start_delta < 0:
                    early_lower = max(early_lower, -start_delta)
                elif start_delta > 0:
                    late_lower = max(late_lower, start_delta)
            else:
                if start_delta <= 0:
                    raise FH1CadenceSlotOutcomeV02Error("LATE start timing has a nonpositive delta")
                late_upper = min(late_upper, start_delta - 1)

            completed = _timestamp_microseconds(
                attempt["completed_at"], name="attempt completed_at"
            )
            completed_due_delta = completed - implied_due
            if attempt["completion_timing_class"] == ON_TIME:
                deadline_lower = max(deadline_lower, completed_due_delta)
            else:
                deadline_upper = min(deadline_upper, completed_due_delta - 1)

        if implied_slot_due is not None:
            due_by_observed_slot[slot_index] = implied_slot_due

    cadence: int | None = None
    due_zero: int | None = None
    if len(due_by_observed_slot) > 1:
        observed = sorted(due_by_observed_slot.items())
        base_index, base_due = observed[0]
        next_index, next_due = observed[1]
        index_delta = next_index - base_index
        due_delta = next_due - base_due
        if due_delta <= 0 or due_delta % index_delta != 0:
            raise FH1CadenceSlotOutcomeV02Error(
                "observed slot due times do not imply one positive integer cadence"
            )
        cadence = due_delta // index_delta
        if not 1 <= cadence <= MAX_EXACT_INTEGER:
            raise FH1CadenceSlotOutcomeV02Error(
                "observed slot due times imply an out-of-bounds cadence"
            )
        for slot_index, implied_due in observed[2:]:
            if implied_due != base_due + (slot_index - base_index) * cadence:
                raise FH1CadenceSlotOutcomeV02Error(
                    "observed slot due times do not share one uniform cadence"
                )
        due_zero = base_due - base_index * cadence
    elif due_by_observed_slot:
        observed_index, observed_due = next(iter(due_by_observed_slot.items()))
        cadence = 1
        due_zero = observed_due - observed_index

    if due_zero is not None:
        assert cadence is not None
        slot_count = len(records)
        due_tail = due_zero + (slot_count - 1) * cadence
        if due_zero < _MIN_CANONICAL_TIMESTAMP_MICROSECONDS:
            raise FH1CadenceSlotOutcomeV02Error(
                "observed slot due times leave no datetime headroom for slot zero"
            )
        if due_tail >= _MAX_CANONICAL_TIMESTAMP_MICROSECONDS:
            raise FH1CadenceSlotOutcomeV02Error(
                "observed slot due times leave no datetime headroom for plan end"
            )
        early_upper = min(
            early_upper,
            due_zero - _MIN_CANONICAL_TIMESTAMP_MICROSECONDS,
        )
        tail_headroom = _MAX_CANONICAL_TIMESTAMP_MICROSECONDS - due_tail
        late_upper = min(late_upper, tail_headroom)
        deadline_upper = min(deadline_upper, tail_headroom)

    if early_lower > MAX_EXACT_INTEGER or early_lower > early_upper:
        raise FH1CadenceSlotOutcomeV02Error("start timing classes admit no early-tolerance integer")
    if late_lower > MAX_EXACT_INTEGER or late_lower > late_upper:
        raise FH1CadenceSlotOutcomeV02Error("start timing classes admit no late-tolerance integer")
    if (
        deadline_lower > MAX_EXACT_INTEGER
        or deadline_lower > deadline_upper
        or max(deadline_lower, late_lower) > deadline_upper
    ):
        raise FH1CadenceSlotOutcomeV02Error(
            "completion timing classes admit no deadline with late tolerance at most deadline"
        )


def _parse_outcomes_jsonl(
    raw: object,
    *,
    in_memory_budget_bytes: int | None,
) -> tuple[dict[str, Any], ...]:
    if type(raw) is not bytes:
        raise TypeError("cadence-slot outcome JSONL must have exact type bytes")
    if not raw or len(raw) > MAX_CADENCE_SLOT_OUTCOMES_V02_JSONL_BYTES:
        raise FH1CadenceSlotOutcomeV02Error(
            "cadence-slot outcome JSONL is empty or exceeds its contract cap"
        )
    if b"\r" in raw or not raw.endswith(b"\n"):
        raise FH1CadenceSlotOutcomeV02Error(
            "cadence-slot outcome JSONL must contain canonical LF records"
        )
    count = raw.count(b"\n")
    if count < 1 or count > plan_v01.MAX_CADENCE_PLAN_SLOTS:
        raise FH1CadenceSlotOutcomeV02Error("cadence-slot outcome JSONL exceeds its record cap")
    maximum_record_bytes = 0
    record_start = 0
    for _ in range(count):
        newline_position = raw.find(b"\n", record_start)
        if newline_position < record_start:
            raise FH1CadenceSlotOutcomeV02Error("cadence-slot outcome JSONL framing differs")
        record_bytes = newline_position + 1 - record_start
        if record_bytes == 1:
            raise FH1CadenceSlotOutcomeV02Error(
                "cadence-slot outcome JSONL contains an empty record"
            )
        if record_bytes > MAX_CADENCE_SLOT_OUTCOME_V02_BYTES:
            raise FH1CadenceSlotOutcomeV02Error(
                "cadence-slot outcome record exceeds its canonical byte cap"
            )
        maximum_record_bytes = max(maximum_record_bytes, record_bytes)
        record_start = newline_position + 1
    if record_start != len(raw):
        raise FH1CadenceSlotOutcomeV02Error("cadence-slot outcome JSONL framing differs")
    parser_resident_bytes = 2 * len(raw) + maximum_record_bytes
    if in_memory_budget_bytes is not None and parser_resident_bytes > in_memory_budget_bytes:
        raise FH1CadenceSlotOutcomeV02StreamingRequired(
            required_bytes=parser_resident_bytes,
            budget_bytes=in_memory_budget_bytes,
        )
    lines: list[bytes] = []
    record_start = 0
    for _ in range(count):
        newline_position = raw.find(b"\n", record_start)
        lines.append(raw[record_start : newline_position + 1])
        record_start = newline_position + 1
    if len(lines) != count:
        raise FH1CadenceSlotOutcomeV02Error("cadence-slot outcome JSONL framing differs")
    records = tuple(_validated_outcome_payload_bytes(line) for line in lines)
    reconciliation_id = records[0]["reconciliation_id"]
    plan_digest = records[0]["plan_manifest_file_sha256"]
    slot_ids: set[str] = set()
    receipt_digests: set[str] = set()
    global_positions: list[int] = []
    segment_positions_by_global: dict[int, tuple[int, int]] = {}
    clocks_by_global: dict[int, tuple[datetime, datetime]] = {}
    total_attempt_count = 0
    for position, record in enumerate(records):
        if record["slot_index"] != position:
            raise FH1CadenceSlotOutcomeV02Error(
                "slot outcomes are deleted, duplicated, or reordered"
            )
        if record["slot_id"] in slot_ids:
            raise FH1CadenceSlotOutcomeV02Error("slot outcome ID is duplicated")
        slot_ids.add(str(record["slot_id"]))
        if (
            record["reconciliation_id"] != reconciliation_id
            or record["plan_manifest_file_sha256"] != plan_digest
        ):
            raise FH1CadenceSlotOutcomeV02Error(
                "slot outcome reconciliation or plan binding drifted"
            )
        total_attempt_count += len(record["attempts"])
        if total_attempt_count > corpus_cut_v01.MAX_CORPUS_CUT_RECEIPTS:
            raise FH1CadenceSlotOutcomeV02Error(
                "outcome corpus attempt count exceeds the corpus-cut receipt cap"
            )
        for attempt in record["attempts"]:
            receipt_digest = str(attempt["receipt_body_sha256"])
            if receipt_digest in receipt_digests:
                raise FH1CadenceSlotOutcomeV02Error(
                    "one receipt is assigned to multiple slot outcomes"
                )
            receipt_digests.add(receipt_digest)
            global_position = int(attempt["global_receipt_position"])
            if global_position in segment_positions_by_global:
                raise FH1CadenceSlotOutcomeV02Error(
                    "global receipt position is duplicated across slot outcomes"
                )
            global_positions.append(global_position)
            segment_positions_by_global[global_position] = (
                int(attempt["segment_index"]),
                int(attempt["segment_position"]),
            )
            clocks_by_global[global_position] = (
                _timestamp(attempt["started_at"], name="attempt started_at"),
                _timestamp(
                    attempt["ledger_observed_at"],
                    name="attempt ledger_observed_at",
                ),
            )
    _validate_cross_outcome_window_states(records)
    _validate_outcome_timing_satisfiability(records)
    if sorted(global_positions) != list(range(len(global_positions))):
        raise FH1CadenceSlotOutcomeV02Error(
            "outcome corpus global receipt positions are not complete from zero"
        )
    previous_segment = 0
    previous_position = -1
    previous_started_at: datetime | None = None
    previous_observed_at: datetime | None = None
    for global_position in range(len(global_positions)):
        segment_index, segment_position = segment_positions_by_global[global_position]
        if global_position == 0:
            if (segment_index, segment_position) != (0, 0):
                raise FH1CadenceSlotOutcomeV02Error(
                    "first receipt does not begin segment zero at position zero"
                )
        elif segment_index == previous_segment:
            if segment_position != previous_position + 1:
                raise FH1CadenceSlotOutcomeV02Error(
                    "within-segment receipt positions are not contiguous"
                )
        elif segment_index != previous_segment + 1 or segment_position != 0:
            raise FH1CadenceSlotOutcomeV02Error(
                "segment receipt positions have a gap, reorder, or nonzero genesis"
            )
        started_at, observed_at = clocks_by_global[global_position]
        if previous_started_at is not None and started_at < previous_started_at:
            raise FH1CadenceSlotOutcomeV02Error(
                "attempt-start clock regressed in global receipt order"
            )
        if previous_observed_at is not None and observed_at < previous_observed_at:
            raise FH1CadenceSlotOutcomeV02Error(
                "ledger-observation clock regressed in global receipt order"
            )
        previous_segment = segment_index
        previous_position = segment_position
        previous_started_at = started_at
        previous_observed_at = observed_at
    return records


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1CadenceSlotOutcomeCorpusV02(_FactoryArtifact):
    """Factory-issued immutable canonical v0.2 slot-outcome JSONL corpus."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_jsonl_bytes(self) -> bytes:
        _outcome_parts(self)
        return bytes(self._canonical_bytes)

    @property
    def canonical_jsonl_sha256(self) -> str:
        return _sha256(self.canonical_jsonl_bytes())

    @property
    def outcome_count(self) -> int:
        return len(_outcome_parts(self))

    @property
    def outcomes(self) -> tuple[Mapping[str, object], ...]:
        return tuple(MappingProxyType(dict(record)) for record in _outcome_parts(self))


def _outcome_parts(artifact: object) -> tuple[dict[str, Any], ...]:
    if type(artifact) is not FH1CadenceSlotOutcomeCorpusV02:
        raise TypeError("artifact must have exact type FH1CadenceSlotOutcomeCorpusV02")
    if getattr(artifact, "_provenance", None) is not _PROVENANCE:
        raise FH1CadenceSlotOutcomeV02Error("slot-outcome corpus was not factory-issued")
    raw = getattr(artifact, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise FH1CadenceSlotOutcomeV02Error("slot-outcome corpus sealed bytes are absent")
    return _parse_outcomes_jsonl(raw, in_memory_budget_bytes=None)


def _issue_outcome_corpus(raw: bytes) -> FH1CadenceSlotOutcomeCorpusV02:
    _parse_outcomes_jsonl(raw, in_memory_budget_bytes=None)
    artifact = object.__new__(FH1CadenceSlotOutcomeCorpusV02)
    object.__setattr__(artifact, "_canonical_bytes", bytes(raw))
    object.__setattr__(artifact, "_provenance", _PROVENANCE)
    _outcome_parts(artifact)
    return artifact


def load_fh1_cadence_slot_outcomes_v02(
    raw: object,
    *,
    in_memory_budget_bytes: int = DEFAULT_SLOT_OUTCOME_V02_IN_MEMORY_BUDGET_BYTES,
) -> FH1CadenceSlotOutcomeCorpusV02:
    """Load canonical outcome JSONL without validating referenced evidence."""

    budget = _in_memory_budget(in_memory_budget_bytes)
    _parse_outcomes_jsonl(raw, in_memory_budget_bytes=budget)
    assert type(raw) is bytes
    return _issue_outcome_corpus(raw)


@dataclass(frozen=True, slots=True)
class _EvidenceSnapshot:
    plan_manifest_bytes: bytes
    planned_slots_jsonl_bytes: bytes
    expected_window_bytes: tuple[bytes, ...]
    cut_manifest_bytes: bytes
    cut_index_bytes: bytes
    artifact_index_bytes: bytes
    segments: tuple[tuple[bytes, bytes], ...]
    receipt_artifacts: tuple[tuple[str, bytes, bytes], ...]


def _snapshot_evidence(
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    artifact_index_jsonl_bytes: object,
    segments: object,
    receipt_artifacts: object,
) -> _EvidenceSnapshot:
    if type(plan) is not plan_v02.FH1CadencePlanBundleV02:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV02")
    if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact type DiscoveryPollCorpusCutBundleV01")
    if type(artifact_index_jsonl_bytes) is not bytes:
        raise TypeError("artifact-index JSONL must have exact type bytes")
    if type(segments) is not tuple:
        raise TypeError("segments must be an exact tuple of exact pairs")
    if type(receipt_artifacts) is not tuple:
        raise TypeError("receipt_artifacts must be an exact tuple of exact triples")
    plan_manifest_bytes = plan.manifest.canonical_json_bytes()
    planned_slots_jsonl_bytes = plan.planned_slots_jsonl_bytes
    expected_window_bytes = plan.expected_requested_window_file_bytes
    cut_manifest_bytes = corpus_cut.manifest.canonical_json_bytes()
    cut_index_bytes = corpus_cut.segment_manifest_index_jsonl_bytes
    cut_payload = json.loads(cut_manifest_bytes)
    if len(segments) > segment_v03.MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS:
        raise FH1CadenceSlotOutcomeV02Error("segment tuple exceeds the bounded corpus segment cap")
    if len(receipt_artifacts) > corpus_cut_v01.MAX_CORPUS_CUT_RECEIPTS:
        raise FH1CadenceSlotOutcomeV02Error(
            "receipt artifact tuple exceeds the bounded corpus receipt cap"
        )
    if len(segments) != cut_payload["segment_count"]:
        raise FH1CadenceSlotOutcomeV02Error(
            "segment tuple extent differs from the corpus-cut declaration"
        )
    if len(receipt_artifacts) != cut_payload["receipt_count"]:
        raise FH1CadenceSlotOutcomeV02Error(
            "receipt artifact tuple extent differs from the corpus-cut declaration"
        )
    segment_snapshot: list[tuple[bytes, bytes]] = []
    for item in segments:
        if type(item) is not tuple or len(item) != 2:
            raise TypeError("each segment must be an exact (bytes, manifest) tuple")
        segment_raw, manifest = item
        if type(segment_raw) is not bytes:
            raise TypeError("segment JSONL must have exact type bytes")
        if type(manifest) is not segment_v03.DiscoveryPollSegmentManifestV03:
            raise TypeError("segment manifest must have exact type DiscoveryPollSegmentManifestV03")
        segment_snapshot.append((bytes(segment_raw), manifest.canonical_json_bytes()))
    mapping_snapshot: list[tuple[str, bytes, bytes]] = []
    for item in receipt_artifacts:
        if type(item) is not tuple or len(item) != 3:
            raise TypeError("each receipt artifact mapping must be an exact triple")
        receipt_digest, actual_window_bytes, transport_manifest = item
        _digest(receipt_digest, name="receipt artifact mapping key")
        if type(actual_window_bytes) is not bytes:
            raise TypeError("actual requested-window file must have exact type bytes")
        if type(transport_manifest) is not transport_v01.DiscoveryPollTransportManifest:
            raise TypeError(
                "transport manifest must have exact type DiscoveryPollTransportManifest"
            )
        mapping_snapshot.append(
            (
                receipt_digest,
                bytes(actual_window_bytes),
                transport_manifest.canonical_json_bytes(),
            )
        )
    return _EvidenceSnapshot(
        plan_manifest_bytes=plan_manifest_bytes,
        planned_slots_jsonl_bytes=planned_slots_jsonl_bytes,
        expected_window_bytes=expected_window_bytes,
        cut_manifest_bytes=cut_manifest_bytes,
        cut_index_bytes=cut_index_bytes,
        artifact_index_bytes=bytes(artifact_index_jsonl_bytes),
        segments=tuple(segment_snapshot),
        receipt_artifacts=tuple(mapping_snapshot),
    )


@dataclass(frozen=True, slots=True)
class _AttemptEvidence:
    global_position: int
    segment_index: int
    segment_position: int
    receipt_payload: Mapping[str, Any]
    actual_window_bytes: bytes
    actual_window_payload: Mapping[str, Any]
    transport_bytes: bytes
    transport_payload: Mapping[str, Any]


def _snapshot_objects(
    snapshot: _EvidenceSnapshot,
) -> tuple[
    tuple[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03], ...],
    dict[
        str,
        tuple[
            bytes,
            plan_v01.FH1RequestedWindowV01,
            transport_v01.DiscoveryPollTransportManifest,
            bytes,
        ],
    ],
]:
    segments = tuple(
        (
            raw,
            segment_v03.load_discovery_poll_segment_manifest_v03(manifest_raw),
        )
        for raw, manifest_raw in snapshot.segments
    )
    artifacts: dict[
        str,
        tuple[
            bytes,
            plan_v01.FH1RequestedWindowV01,
            transport_v01.DiscoveryPollTransportManifest,
            bytes,
        ],
    ] = {}
    for receipt_digest, window_raw, transport_raw in snapshot.receipt_artifacts:
        if receipt_digest in artifacts:
            raise FH1CadenceSlotOutcomeV02Error("receipt artifact mapping key is duplicated")
        window = plan_v01.load_fh1_requested_window_v01(window_raw)
        transport = transport_v01.load_discovery_poll_transport_manifest(transport_raw)
        artifacts[receipt_digest] = (window_raw, window, transport, transport_raw)
    return segments, artifacts


def _delta_microseconds(later: datetime, earlier: datetime) -> int:
    delta = later - earlier
    value = delta.days * 86_400_000_000 + delta.seconds * 1_000_000 + delta.microseconds
    return _exact_int(
        value,
        name="derived start delta microseconds",
        minimum=MIN_SIGNED_EXACT_INTEGER,
    )


def _distinct_state(
    attempts: list[_AttemptEvidence],
) -> temporal_v02.FH1CadenceDistinctWindowStateV02:
    by_digest = {
        _sha256(attempt.actual_window_bytes): attempt.actual_window_payload for attempt in attempts
    }
    if len(by_digest) != 1:
        return temporal_v02.FH1CadenceDistinctWindowStateV02(len(by_digest), None, None)
    payload = next(iter(by_digest.values()))
    return temporal_v02.FH1CadenceDistinctWindowStateV02(
        1,
        str(payload["interval_start_at"]),
        str(payload["interval_end_at"]),
    )


def _state_matches_expected(
    state: temporal_v02.FH1CadenceDistinctWindowStateV02,
    slot: Mapping[str, Any],
) -> bool:
    return (
        state.distinct_window_count == 1
        and state.window_start_at == slot["expected_window_start_at"]
        and state.window_end_at == slot["expected_window_end_at"]
    )


def _window_relation_assessment(
    *,
    slot_index: int,
    slot: Mapping[str, Any],
    previous_slot: Mapping[str, Any] | None,
    state: temporal_v02.FH1CadenceDistinctWindowStateV02,
    previous_state: temporal_v02.FH1CadenceDistinctWindowStateV02 | None,
    raw_relation: str,
) -> str:
    """Apply v0.2 assessment precedence to one mechanically derived raw relation."""

    if raw_relation == temporal_v02.NOT_EVALUABLE_NO_ATTEMPT:
        if slot["slot_disposition"] == "PREDECLARED_SUSPENSION":
            return NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION
        return temporal_v02.NOT_EVALUABLE_NO_ATTEMPT
    if raw_relation == temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT:
        assert previous_slot is not None
        assert previous_state is not None
        if (
            previous_slot["slot_disposition"] == "PREDECLARED_SUSPENSION"
            and previous_state.distinct_window_count == 0
        ):
            return NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION
        return temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT
    if raw_relation == temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS:
        return temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
    regression = {
        temporal_v02.START_ENDPOINT_REGRESSION: UNEXPECTED_START_ENDPOINT_REGRESSION,
        temporal_v02.END_ENDPOINT_REGRESSION: UNEXPECTED_END_ENDPOINT_REGRESSION,
        temporal_v02.BOTH_ENDPOINTS_REGRESSION: UNEXPECTED_BOTH_ENDPOINTS_REGRESSION,
    }
    if raw_relation in regression:
        return regression[raw_relation]

    current_exact = _state_matches_expected(state, slot)
    if slot_index == 0:
        if raw_relation != temporal_v02.GENESIS:
            raise FH1CadenceSlotOutcomeV02Error("slot-zero evaluable relation is not genesis")
        return AS_PLANNED_GENESIS if current_exact else GENESIS_WINDOW_BOUNDARY_MISMATCH

    assert previous_slot is not None
    assert previous_state is not None
    both_windows_exact = current_exact and _state_matches_expected(previous_state, previous_slot)
    expected_relation = slot["expected_previous_window_relation"]
    if raw_relation == temporal_v02.CONTIGUOUS:
        if expected_relation == "CONTIGUOUS":
            return (
                AS_PLANNED_CONTIGUOUS
                if both_windows_exact
                else WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION
            )
        return UNEXPECTED_CONTIGUITY
    if raw_relation == temporal_v02.GAP:
        return UNEXPECTED_GAP
    if raw_relation == temporal_v02.OVERLAP:
        if expected_relation == "EXPECTED_OVERLAP":
            return (
                AS_PLANNED_EXPECTED_OVERLAP
                if both_windows_exact
                else WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION
            )
        return UNEXPECTED_OVERLAP
    raise FH1CadenceSlotOutcomeV02Error("window relation has no v0.2 assessment mapping")


def _index_record_map(snapshot: _EvidenceSnapshot) -> dict[tuple[object, ...], Mapping[str, Any]]:
    records = [json.loads(line) for line in snapshot.artifact_index_bytes.splitlines()]
    result: dict[tuple[object, ...], Mapping[str, Any]] = {}
    for record in records:
        key = (
            record["slot_index"],
            record["artifact_role"],
            record["attempt_sequence_within_slot"],
            record["receipt_body_sha256"],
        )
        if key in result:
            raise FH1CadenceSlotOutcomeV02Error("artifact-index mapping key is duplicated")
        result[key] = record
    return result


def _require_index_record(
    record_by_key: Mapping[tuple[object, ...], Mapping[str, Any]],
    consumed: set[tuple[object, ...]],
    *,
    role: str,
    plan_id: str,
    slot: Mapping[str, Any],
    attempt_sequence: int | None,
    receipt_digest: str | None,
    artifact_bytes: bytes,
) -> None:
    key = (slot["slot_index"], role, attempt_sequence, receipt_digest)
    record = record_by_key.get(key)
    if record is None:
        raise FH1CadenceSlotOutcomeV02Error(
            "artifact index omits a mechanically required slot/attempt mapping"
        )
    expected = {
        "schema_version": artifact_index_v01.CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION,
        "artifact_role": role,
        "plan_id": plan_id,
        "slot_id": slot["slot_id"],
        "slot_index": slot["slot_index"],
        "attempt_sequence_within_slot": attempt_sequence,
        "receipt_body_sha256": receipt_digest,
        "artifact_file_sha256": _sha256(artifact_bytes),
        "artifact_byte_count": len(artifact_bytes),
    }
    if dict(record) != expected:
        raise FH1CadenceSlotOutcomeV02Error(
            "artifact-index record differs from its exact evidence mapping"
        )
    consumed.add(key)


def _derive_outcome_bytes(
    snapshot: _EvidenceSnapshot,
    identity: identity_v02.FH1CadenceReconciliationIdentityV02,
    *,
    outcome_in_memory_budget_bytes: int,
) -> bytes:
    if type(identity) is not identity_v02.FH1CadenceReconciliationIdentityV02:
        raise TypeError("identity must have exact type FH1CadenceReconciliationIdentityV02")
    plan_payload = json.loads(snapshot.plan_manifest_bytes)
    cut_payload = json.loads(snapshot.cut_manifest_bytes)
    if plan_payload["schema_version"] != plan_v02.CADENCE_PLAN_MANIFEST_V02_SCHEMA_VERSION:
        raise FH1CadenceSlotOutcomeV02Error("cadence plan is not the v0.2 schema")
    if plan_payload["slot_outcome_schema_version"] != CADENCE_SLOT_OUTCOME_V02_SCHEMA_VERSION:
        raise FH1CadenceSlotOutcomeV02Error(
            "cadence plan freezes another slot-outcome schema version"
        )
    if identity.bindings != {
        "schema_version": identity_v02.CADENCE_RECONCILIATION_ID_V02_SCHEMA_VERSION,
        "plan_manifest_file_sha256": _sha256(snapshot.plan_manifest_bytes),
        "receipt_corpus_cut_manifest_file_sha256": _sha256(snapshot.cut_manifest_bytes),
        "artifact_index_jsonl_sha256": _sha256(snapshot.artifact_index_bytes),
        "anchor_validation_policy_sha256": plan_payload["anchor_validation_policy_sha256"],
        "plan_anchor_validation_report_file_sha256": None,
        "corpus_cut_anchor_validation_report_file_sha256": None,
    }:
        raise FH1CadenceSlotOutcomeV02Error(
            "mechanically derived reconciliation identity bindings differ"
        )

    slot_lines = snapshot.planned_slots_jsonl_bytes.splitlines(keepends=True)
    slots = tuple(json.loads(line) for line in slot_lines)
    if len(slots) != plan_payload["slot_count"] or len(snapshot.expected_window_bytes) != len(
        slots
    ):
        raise FH1CadenceSlotOutcomeV02Error("plan slot/window extent differs")

    cloned_segments, artifacts = _snapshot_objects(snapshot)
    if cloned_segments:
        replayed_segments = segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
            cloned_segments
        )
    else:
        replayed_segments = ()
    if len(replayed_segments) != cut_payload["segment_count"]:
        raise FH1CadenceSlotOutcomeV02Error("segment extent differs from corpus cut")

    attempts_by_slot: dict[int, list[_AttemptEvidence]] = {
        slot_index: [] for slot_index in range(len(slots))
    }
    observed_receipt_digests: set[str] = set()
    observed_global_positions: list[int] = []
    for segment_index, ((_, manifest), receipts) in enumerate(
        zip(cloned_segments, replayed_segments, strict=True)
    ):
        manifest_payload = json.loads(manifest.canonical_json_bytes())
        if manifest_payload["segment_index"] != segment_index:
            raise FH1CadenceSlotOutcomeV02Error("segment index differs during outcome replay")
        first_global = int(manifest_payload["first_global_position"])
        for segment_position, receipt in enumerate(receipts):
            global_position = first_global + segment_position
            receipt_payload = json.loads(receipt.canonical_json_bytes())
            receipt_digest = receipt.receipt_sha256
            if receipt_digest in observed_receipt_digests:
                raise FH1CadenceSlotOutcomeV02Error("receipt recurs during outcome replay")
            observed_receipt_digests.add(receipt_digest)
            observed_global_positions.append(global_position)
            mapped = artifacts.get(receipt_digest)
            if mapped is None:
                raise FH1CadenceSlotOutcomeV02Error(
                    "receipt artifact mapping is absent during outcome replay"
                )
            window_raw, window, transport, transport_raw = mapped
            receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
                receipt, transport_manifest=transport
            )
            window_payload = json.loads(window.canonical_json_bytes())
            transport_payload = json.loads(transport.canonical_json_bytes())
            if receipt_payload["requested_window_sha256"] != _sha256(window_raw):
                raise FH1CadenceSlotOutcomeV02Error(
                    "receipt requested-window digest differs during outcome replay"
                )
            if receipt_payload["transport_manifest_sha256"] != _sha256(transport_raw):
                raise FH1CadenceSlotOutcomeV02Error(
                    "receipt transport digest differs during outcome replay"
                )
            slot_index = int(window_payload["slot_index"])
            if slot_index not in attempts_by_slot:
                raise FH1CadenceSlotOutcomeV02Error(
                    "actual requested window maps outside the cadence plan"
                )
            attempts_by_slot[slot_index].append(
                _AttemptEvidence(
                    global_position=global_position,
                    segment_index=segment_index,
                    segment_position=segment_position,
                    receipt_payload=MappingProxyType(dict(receipt_payload)),
                    actual_window_bytes=window_raw,
                    actual_window_payload=MappingProxyType(dict(window_payload)),
                    transport_bytes=transport_raw,
                    transport_payload=MappingProxyType(dict(transport_payload)),
                )
            )
    if sorted(observed_global_positions) != list(range(len(observed_global_positions))):
        raise FH1CadenceSlotOutcomeV02Error(
            "global receipt positions are not complete and contiguous from zero"
        )
    if len(observed_global_positions) != cut_payload["receipt_count"]:
        raise FH1CadenceSlotOutcomeV02Error("receipt extent differs from corpus cut")
    if set(artifacts) != observed_receipt_digests:
        raise FH1CadenceSlotOutcomeV02Error("receipt artifact mappings are missing or orphaned")

    states: list[temporal_v02.FH1CadenceDistinctWindowStateV02] = []
    for slot_index in range(len(slots)):
        attempts_by_slot[slot_index].sort(key=lambda item: item.global_position)
        if len(attempts_by_slot[slot_index]) > artifact_index_v01.MAX_RETAINED_RECEIPTS_PER_SLOT:
            raise FH1CadenceSlotOutcomeV02Error(
                f"slot {slot_index} exceeds its retained-receipt cap"
            )
        states.append(_distinct_state(attempts_by_slot[slot_index]))

    record_by_key = _index_record_map(snapshot)
    consumed_index_keys: set[tuple[object, ...]] = set()
    parts: list[bytes] = []
    byte_count = 0
    maximum_outcome_record_bytes = 0
    plan_digest = _sha256(snapshot.plan_manifest_bytes)
    for slot_index, (slot, slot_raw, expected_window_raw, state) in enumerate(
        zip(slots, slot_lines, snapshot.expected_window_bytes, states, strict=True)
    ):
        attempts = attempts_by_slot[slot_index]
        _require_index_record(
            record_by_key,
            consumed_index_keys,
            role=artifact_index_v01.EXPECTED_REQUESTED_WINDOW,
            plan_id=str(plan_payload["plan_id"]),
            slot=slot,
            attempt_sequence=None,
            receipt_digest=None,
            artifact_bytes=expected_window_raw,
        )
        attempt_items: list[dict[str, object]] = []
        status_counts = {state_name: 0 for state_name in FH1_CADENCE_RECEIPT_STATUS_STATES_V02}
        due = _timestamp(slot["due_at"], name="slot due_at")
        earliest = _timestamp(slot["earliest_start_at"], name="slot earliest_start_at")
        latest = _timestamp(slot["latest_on_time_start_at"], name="slot latest_on_time_start_at")
        deadline = _timestamp(slot["completion_deadline_at"], name="slot completion_deadline_at")
        for sequence, attempt in enumerate(attempts):
            receipt_payload = attempt.receipt_payload
            transport_payload = attempt.transport_payload
            receipt_digest = str(receipt_payload["receipt_sha256"])
            _require_index_record(
                record_by_key,
                consumed_index_keys,
                role=artifact_index_v01.ACTUAL_REQUESTED_WINDOW,
                plan_id=str(plan_payload["plan_id"]),
                slot=slot,
                attempt_sequence=sequence,
                receipt_digest=receipt_digest,
                artifact_bytes=attempt.actual_window_bytes,
            )
            _require_index_record(
                record_by_key,
                consumed_index_keys,
                role=artifact_index_v01.TRANSPORT_MANIFEST,
                plan_id=str(plan_payload["plan_id"]),
                slot=slot,
                attempt_sequence=sequence,
                receipt_digest=receipt_digest,
                artifact_bytes=attempt.transport_bytes,
            )
            started = _timestamp(receipt_payload["started_at"], name="receipt started_at")
            completed = _timestamp(receipt_payload["completed_at"], name="receipt completed_at")
            if started < earliest:
                start_class = EARLY
            elif started > latest:
                start_class = LATE
            else:
                start_class = ON_TIME
            completion_class = ON_TIME if completed <= deadline else LATE
            status = str(receipt_payload["status"])
            status_counts[status] += 1
            attempt_items.append(
                {
                    "attempt_sequence_within_slot": sequence,
                    "receipt_schema_version": receipt_payload["schema_version"],
                    "receipt_body_sha256": receipt_digest,
                    "global_receipt_position": attempt.global_position,
                    "segment_index": attempt.segment_index,
                    "segment_position": attempt.segment_position,
                    "receipt_status": status,
                    "started_at": receipt_payload["started_at"],
                    "completed_at": receipt_payload["completed_at"],
                    "retrieved_at": receipt_payload["retrieved_at"],
                    "ledger_observed_at": receipt_payload["ledger_observed_at"],
                    "start_timing_class": start_class,
                    "start_delta_microseconds": _delta_microseconds(started, due),
                    "completion_timing_class": completion_class,
                    "actual_requested_window_file_sha256": _sha256(attempt.actual_window_bytes),
                    "transport_manifest_file_sha256": _sha256(attempt.transport_bytes),
                    "exchange_count": transport_payload["exchange_count"],
                    "retry_edge_count": transport_payload["retry_edge_count"],
                }
            )
        distinct_count = state.distinct_window_count
        if distinct_count == 0:
            window_match = temporal_v02.NOT_EVALUABLE_NO_ATTEMPT
        elif distinct_count > 1:
            window_match = temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
        else:
            only_digest = _sha256(attempts[0].actual_window_bytes)
            window_match = (
                EXACT if only_digest == slot["expected_requested_window_file_sha256"] else MISMATCH
            )
        previous_state = None if slot_index == 0 else states[slot_index - 1]
        raw_relation = temporal_v02.classify_fh1_cadence_temporal_relation_v02(
            slot_index,
            state,
            previous_state,
        )
        previous_slot = None if slot_index == 0 else slots[slot_index - 1]
        assessment = _window_relation_assessment(
            slot_index=slot_index,
            slot=slot,
            previous_slot=previous_slot,
            state=state,
            previous_state=previous_state,
            raw_relation=raw_relation,
        )
        body: dict[str, object] = {
            "schema_version": CADENCE_SLOT_OUTCOME_V02_SCHEMA_VERSION,
            "reconciliation_id": identity.reconciliation_id,
            "plan_manifest_file_sha256": plan_digest,
            "slot_id": slot["slot_id"],
            "slot_index": slot_index,
            "planned_slot_file_sha256": _sha256(slot_raw),
            "slot_disposition": slot["slot_disposition"],
            "slot_outcome": _slot_outcome_for(str(slot["slot_disposition"]), len(attempts)),
            "attempt_count": len(attempts),
            "attempts": attempt_items,
            "receipt_status_counts": status_counts,
            "expected_requested_window_file_sha256": slot["expected_requested_window_file_sha256"],
            "actual_window_match": window_match,
            "actual_previous_window_relation": raw_relation,
            "window_relation_assessment": assessment,
        }
        body["outcome_body_sha256"] = _sha256(
            _canonical_json_bytes(
                body,
                maximum=MAX_CADENCE_SLOT_OUTCOME_V02_BYTES,
                name="cadence-slot outcome body",
            )
        )
        outcome_raw = _canonical_json_bytes(
            body,
            maximum=MAX_CADENCE_SLOT_OUTCOME_V02_BYTES,
            name="cadence-slot outcome",
        )
        byte_count += len(outcome_raw)
        maximum_outcome_record_bytes = max(
            maximum_outcome_record_bytes,
            len(outcome_raw),
        )
        if byte_count > MAX_CADENCE_SLOT_OUTCOMES_V02_JSONL_BYTES:
            raise FH1CadenceSlotOutcomeV02Error(
                "cadence-slot outcome JSONL exceeds its contract byte cap"
            )
        generated_resident_bytes = 2 * byte_count + maximum_outcome_record_bytes
        if generated_resident_bytes > outcome_in_memory_budget_bytes:
            raise FH1CadenceSlotOutcomeV02StreamingRequired(
                required_bytes=generated_resident_bytes,
                budget_bytes=outcome_in_memory_budget_bytes,
            )
        parts.append(outcome_raw)
    if consumed_index_keys != set(record_by_key):
        raise FH1CadenceSlotOutcomeV02Error(
            "artifact index contains an unconsumed or orphaned mapping"
        )
    return b"".join(parts)


def build_fh1_cadence_slot_outcomes_v02(
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    artifact_index_jsonl_bytes: object,
    segments: object,
    receipt_artifacts: object,
    *,
    artifact_index_in_memory_budget_bytes: int = (
        artifact_index_v01.DEFAULT_IN_MEMORY_BUDGET_BYTES
    ),
    outcome_in_memory_budget_bytes: int = (DEFAULT_SLOT_OUTCOME_V02_IN_MEMORY_BUDGET_BYTES),
) -> FH1CadenceSlotOutcomeCorpusV02:
    """Build one outcome per slot from one exact original-v0.2 evidence binding."""

    outcome_budget = _in_memory_budget(outcome_in_memory_budget_bytes)
    try:
        before = _snapshot_evidence(
            plan,
            corpus_cut,
            artifact_index_jsonl_bytes,
            segments,
            receipt_artifacts,
        )
        identity = identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
            plan,
            corpus_cut,
            artifact_index_jsonl_bytes,
            segments,
            receipt_artifacts,
            in_memory_budget_bytes=artifact_index_in_memory_budget_bytes,
        )
        after = _snapshot_evidence(
            plan,
            corpus_cut,
            artifact_index_jsonl_bytes,
            segments,
            receipt_artifacts,
        )
        if after != before:
            raise FH1CadenceSlotOutcomeV02Error(
                "plan, cut, index, segment, or receipt evidence changed during identity replay"
            )
        raw = _derive_outcome_bytes(
            before,
            identity,
            outcome_in_memory_budget_bytes=outcome_budget,
        )
        final = _snapshot_evidence(
            plan,
            corpus_cut,
            artifact_index_jsonl_bytes,
            segments,
            receipt_artifacts,
        )
        if final != before:
            raise FH1CadenceSlotOutcomeV02Error(
                "plan, cut, index, segment, or receipt evidence changed during outcome replay"
            )
    except (
        identity_v02.FH1CadenceReconciliationIdentityV02Error,
        plan_v02.FH1CadencePlanV02Error,
        plan_v01.FH1CadencePlanV01Error,
        corpus_cut_v01.DiscoveryPollCorpusCutV01Error,
        segment_v03.DiscoveryPollSegmentChainV03Error,
        receipt_v02.DiscoveryPollReceiptV02Error,
        transport_v01.TransportPageManifestError,
        temporal_v02.FH1CadenceTemporalRelationV02Error,
        artifact_index_v01.FH1CadenceArtifactIndexV01Error,
    ) as exc:
        raise FH1CadenceSlotOutcomeV02Error(
            "v0.2 slot outcomes do not reproduce one complete evidence binding"
        ) from exc
    return _issue_outcome_corpus(raw)


def validate_fh1_cadence_slot_outcomes_v02(
    outcomes_jsonl_bytes: object,
    *,
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    artifact_index_jsonl_bytes: object,
    segments: object,
    receipt_artifacts: object,
    artifact_index_in_memory_budget_bytes: int = (
        artifact_index_v01.DEFAULT_IN_MEMORY_BUDGET_BYTES
    ),
    outcome_in_memory_budget_bytes: int = (DEFAULT_SLOT_OUTCOME_V02_IN_MEMORY_BUDGET_BYTES),
) -> FH1CadenceSlotOutcomeCorpusV02:
    """Regenerate all records and require byte-identical canonical outcome JSONL."""

    budget = _in_memory_budget(outcome_in_memory_budget_bytes)
    load_fh1_cadence_slot_outcomes_v02(
        outcomes_jsonl_bytes,
        in_memory_budget_bytes=budget,
    )
    assert type(outcomes_jsonl_bytes) is bytes
    remaining = budget - len(outcomes_jsonl_bytes)
    if remaining < 1:
        raise FH1CadenceSlotOutcomeV02StreamingRequired(
            required_bytes=len(outcomes_jsonl_bytes) + 1,
            budget_bytes=budget,
        )
    try:
        regenerated = build_fh1_cadence_slot_outcomes_v02(
            plan,
            corpus_cut,
            artifact_index_jsonl_bytes,
            segments,
            receipt_artifacts,
            artifact_index_in_memory_budget_bytes=artifact_index_in_memory_budget_bytes,
            outcome_in_memory_budget_bytes=remaining,
        )
    except FH1CadenceSlotOutcomeV02StreamingRequired as exc:
        raise FH1CadenceSlotOutcomeV02StreamingRequired(
            required_bytes=len(outcomes_jsonl_bytes) + exc.required_bytes,
            budget_bytes=budget,
        ) from exc
    if outcomes_jsonl_bytes != regenerated.canonical_jsonl_bytes():
        raise FH1CadenceSlotOutcomeV02Error(
            "supplied slot outcomes differ from complete mechanical replay"
        )
    return regenerated


__all__ = [
    "AS_PLANNED_CONTIGUOUS",
    "AS_PLANNED_EXPECTED_OVERLAP",
    "AS_PLANNED_GENESIS",
    "CADENCE_SLOT_OUTCOME_V02_SCHEMA_VERSION",
    "DEFAULT_SLOT_OUTCOME_V02_IN_MEMORY_BUDGET_BYTES",
    "EXACT",
    "FH1_CADENCE_ACTUAL_WINDOW_MATCH_STATES_V02",
    "FH1_CADENCE_RECEIPT_STATUS_STATES_V02",
    "FH1_CADENCE_SLOT_OUTCOME_STATES_V02",
    "FH1_CADENCE_WINDOW_RELATION_ASSESSMENTS_V02",
    "FH1CadenceSlotOutcomeCorpusV02",
    "FH1CadenceSlotOutcomeV02Error",
    "FH1CadenceSlotOutcomeV02ResourceError",
    "FH1CadenceSlotOutcomeV02StreamingRequired",
    "GENESIS_WINDOW_BOUNDARY_MISMATCH",
    "MAX_CADENCE_SLOT_OUTCOMES_V02_JSONL_BYTES",
    "MAX_CADENCE_SLOT_OUTCOME_V02_BYTES",
    "MISMATCH",
    "MULTIPLE_RECORDED_ATTEMPTS",
    "NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION",
    "NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION",
    "NO_RECORDED_ATTEMPT",
    "ONE_RECORDED_ATTEMPT",
    "PREDECLARED_SUSPENSION",
    "UNEXPECTED_ATTEMPT_DURING_SUSPENSION",
    "UNEXPECTED_BOTH_ENDPOINTS_REGRESSION",
    "UNEXPECTED_CONTIGUITY",
    "UNEXPECTED_END_ENDPOINT_REGRESSION",
    "UNEXPECTED_GAP",
    "UNEXPECTED_OVERLAP",
    "UNEXPECTED_START_ENDPOINT_REGRESSION",
    "WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION",
    "build_fh1_cadence_slot_outcomes_v02",
    "load_fh1_cadence_slot_outcomes_v02",
    "validate_fh1_cadence_slot_outcomes_v02",
]
