from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_cadence_artifact_index_v01 as index_v01
from cascade_pinn.evaluation import fh1_cadence_artifact_index_v02_bridge as index_bridge_v02
from cascade_pinn.evaluation import fh1_cadence_plan_v02 as plan_v02
from cascade_pinn.evaluation import fh1_cadence_reconciliation_identity_v02 as identity_v02
from cascade_pinn.evaluation import fh1_cadence_slot_outcome_v02 as outcome_v02
from cascade_pinn.evaluation import fh1_cadence_temporal_relation_v02 as temporal_v02
from cascade_pinn.evaluation import fh1_discovery_poll_ledger as receipt_v01
from cascade_pinn.evaluation import fh1_discovery_poll_receipt_v02 as receipt_v02
from cascade_pinn.evaluation import fh1_discovery_poll_segment_chain_v03 as segment_v03
from cascade_pinn.evaluation import fh1_transport_page_manifest as transport_v01
from tests.evaluation import test_fh1_cadence_artifact_index_v02_bridge as fixture_v02
from tests.evaluation import test_fh1_discovery_poll_receipt_v02 as receipt_fixture
from tests.evaluation import test_fh1_transport_page_manifest as transport_fixture

BASE = fixture_v02.BASE


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        + b"\n"
    )


def _resign_outcome(payload: dict[str, object]) -> bytes:
    body = dict(payload)
    del body["outcome_body_sha256"]
    payload["outcome_body_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(payload)


def _codec_resident_bytes(raw: bytes) -> int:
    return 2 * len(raw) + max(len(line) for line in raw.splitlines(keepends=True))


def _parse_time(value: object) -> datetime:
    assert type(value) is str
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _time_text(value: datetime) -> str:
    assert value.utcoffset() == timedelta(0)
    return (
        f"{value.year:04d}-{value.month:02d}-{value.day:02d}T"
        f"{value.hour:02d}:{value.minute:02d}:{value.second:02d}."
        f"{value.microsecond:06d}Z"
    )


def _time_microseconds(value: datetime) -> int:
    return (
        (value.toordinal() - 1) * 86_400_000_000
        + (value.hour * 3_600 + value.minute * 60 + value.second) * 1_000_000
        + value.microsecond
    )


def _set_attempt_implied_due(attempt: dict[str, object], due_at: datetime) -> None:
    start_delta = _time_microseconds(_parse_time(attempt["started_at"])) - _time_microseconds(
        due_at
    )
    attempt["start_delta_microseconds"] = start_delta
    attempt["start_timing_class"] = (
        "LATE" if start_delta > 0 else "EARLY" if start_delta < 0 else "ON_TIME"
    )


def _shift_transport_fields(
    fields: dict[str, object],
    *,
    window_digest: str,
    marker: str,
    started_at: datetime,
    completed_at: datetime | None = None,
) -> dict[str, object]:
    shifted = copy.deepcopy(fields)
    original_started = _parse_time(shifted["started_at"])
    exchanges = shifted["exchanges"]
    assert type(exchanges) is list
    for exchange in exchanges:
        assert type(exchange) is dict
        exchange["started_at"] = fixture_v02._text(
            started_at + (_parse_time(exchange["started_at"]) - original_started)
        )
        exchange["ended_at"] = fixture_v02._text(
            started_at + (_parse_time(exchange["ended_at"]) - original_started)
        )
        witness = exchange["request_witness"]
        assert type(witness) is dict
        witness["public_query_sha256"] = fixture_v02._artifact_digest("query")
        witness["requested_window_sha256"] = window_digest
    if completed_at is not None:
        assert len(exchanges) == 1
        exchanges[0]["ended_at"] = fixture_v02._text(completed_at)
    last_completed = _parse_time(exchanges[-1]["ended_at"])
    shifted.update(
        {
            "transport_manifest_id": f"attempt-{marker}",
            "ledger_id": "example.discovery.0",
            "source_id": "example.events",
            "city_id": "example_city",
            "source_registration_sha256": fixture_v02._artifact_digest("registration"),
            "query_sha256": fixture_v02._artifact_digest("query"),
            "poll_interval_sha256": fixture_v02._artifact_digest("poll-interval"),
            "retry_policy_sha256": fixture_v02._artifact_digest("retry-policy"),
            "requested_window_sha256": window_digest,
            "started_at": fixture_v02._text(started_at),
            "completed_at": fixture_v02._text(last_completed),
            "retrieved_at": fixture_v02._text(last_completed + timedelta(seconds=1)),
            "source_updated_at": fixture_v02._text(started_at - timedelta(seconds=1)),
        }
    )
    return shifted


def _transport_for(
    *,
    status: receipt_v01.DiscoveryPollStatus,
    window_digest: str,
    marker: str,
    started_at: datetime,
    completed_at: datetime | None = None,
    retry: bool = False,
) -> tuple[transport_v01.DiscoveryPollTransportManifest, bytes, bytes]:
    if retry:
        fields, raw, parser_input = transport_fixture._partial_then_500_case()
        assert status is receipt_v01.DiscoveryPollStatus.TRUNCATED
    else:
        fields, raw, parser_input = receipt_fixture._case(status)
    shifted = _shift_transport_fields(
        fields,
        window_digest=window_digest,
        marker=marker,
        started_at=started_at,
        completed_at=completed_at,
    )
    return (
        transport_v01.build_discovery_poll_transport_manifest(
            shifted,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        ),
        raw,
        parser_input,
    )


def _slots(
    count: int,
    *,
    suspended: frozenset[int] = frozenset(),
    expected_windows: tuple[tuple[datetime, datetime], ...] | None = None,
) -> tuple[dict[str, object], ...]:
    reason = fixture_v02._artifact("planned-suspension")
    if expected_windows is None:
        expected_windows = tuple(
            (BASE + timedelta(minutes=index - 1), BASE + timedelta(minutes=index))
            for index in range(count)
        )
    assert len(expected_windows) == count
    return tuple(
        {
            "slot_id": f"slot.{index}",
            "slot_disposition": ("PREDECLARED_SUSPENSION" if index in suspended else "DUE"),
            "suspension_id": "maintenance.0" if index in suspended else None,
            "suspension_reason_artifact_bytes": reason if index in suspended else None,
            "expected_window_start_at": fixture_v02._text(expected_windows[index][0]),
            "expected_window_end_at": fixture_v02._text(expected_windows[index][1]),
        }
        for index in range(count)
    )


def _build_plan(slot_specs: tuple[dict[str, object], ...]) -> plan_v02.FH1CadencePlanBundleV02:
    kwargs = fixture_v02._plan_kwargs()
    kwargs["plan_end_at"] = fixture_v02._text(BASE + timedelta(minutes=len(slot_specs)))
    return plan_v02.build_fh1_cadence_plan_v02(slot_specs, **kwargs)


def _evidence(
    slot_specs: tuple[dict[str, object], ...],
    receipt_specs: tuple[dict[str, object], ...],
    *,
    plan_override: plan_v02.FH1CadencePlanBundleV02 | None = None,
) -> tuple[object, object, tuple[tuple[bytes, object], ...], tuple[object, ...], bytes]:
    plan = _build_plan(slot_specs) if plan_override is None else plan_override
    receipts: list[receipt_v02.DiscoveryPollReceiptV02] = []
    mappings: list[tuple[str, bytes, transport_v01.DiscoveryPollTransportManifest]] = []
    previous = receipt_v02.GENESIS_PREVIOUS_RECEIPT_SHA256
    for position, specification in enumerate(receipt_specs):
        slot_index = int(specification["slot_index"])
        window = fixture_v02._actual_window(
            slot_index,
            start=specification["window_start"],
            end=specification["window_end"],
        )
        status = specification.get("status", receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS)
        assert type(status) is receipt_v01.DiscoveryPollStatus
        manifest, raw, parser_input = _transport_for(
            status=status,
            window_digest=hashlib.sha256(window).hexdigest(),
            marker=f"{position}",
            started_at=specification.get("started_at", BASE + timedelta(seconds=position * 5)),
            completed_at=specification.get("completed_at"),
            retry=bool(specification.get("retry", False)),
        )
        receipt = receipt_v02.build_discovery_poll_receipt_v02(
            transport_manifest=manifest,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
            poll_sequence=position,
            previous_receipt_sha256=previous,
            ledger_observed_at=BASE + timedelta(minutes=30, seconds=position),
        )
        receipts.append(receipt)
        mappings.append((receipt.receipt_sha256, window, manifest))
        previous = receipt.receipt_sha256
    if receipts:
        segment_raw = b"".join(receipt.canonical_json_bytes() for receipt in receipts)
        segment_manifest = segment_v03.build_discovery_poll_segment_manifest_v03(
            segment_raw,
            segment_index=0,
            previous_manifest=None,
        )
        segments: tuple[tuple[bytes, object], ...] = ((segment_raw, segment_manifest),)
    else:
        segments = ()
    cut = fixture_v02._cut(plan, segments)
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan,
        cut,
        segments,
        tuple(mappings),
    ).canonical_jsonl_bytes()
    return plan, cut, segments, tuple(mappings), index_raw


def _build(
    evidence: tuple[object, object, tuple[tuple[bytes, object], ...], tuple[object, ...], bytes],
) -> outcome_v02.FH1CadenceSlotOutcomeCorpusV02:
    plan, cut, segments, mappings, index_raw = evidence
    return outcome_v02.build_fh1_cadence_slot_outcomes_v02(
        plan,
        cut,
        index_raw,
        segments,
        mappings,
    )


def test_existing_nonempty_fixture_builds_valid_exact_mechanical_corpus() -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    corpus = outcome_v02.build_fh1_cadence_slot_outcomes_v02(
        plan, cut, index_raw, segments, mappings
    )
    records = [dict(record) for record in corpus.outcomes]
    assert corpus.outcome_count == 2
    assert [record["slot_index"] for record in records] == [0, 1]
    assert [record["window_relation_assessment"] for record in records] == [
        outcome_v02.AS_PLANNED_GENESIS,
        outcome_v02.AS_PLANNED_CONTIGUOUS,
    ]
    assert [record["attempts"][0]["global_receipt_position"] for record in records] == [
        1,
        0,
    ]
    assert all(record["attempts"][0]["attempt_sequence_within_slot"] == 0 for record in records)
    identity = identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
        plan, cut, index_raw, segments, mappings
    )
    assert {record["reconciliation_id"] for record in records} == {identity.reconciliation_id}
    validated = outcome_v02.validate_fh1_cadence_slot_outcomes_v02(
        corpus.canonical_jsonl_bytes(),
        plan=plan,
        corpus_cut=cut,
        artifact_index_jsonl_bytes=index_raw,
        segments=segments,
        receipt_artifacts=mappings,
    )
    assert validated.canonical_jsonl_bytes() == corpus.canonical_jsonl_bytes()


def test_empty_cut_has_one_no_attempt_outcome_per_slot_and_complete_zero_counts() -> None:
    plan, cut = fixture_v02._empty_fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, (), ()
    ).canonical_jsonl_bytes()
    records = [
        dict(record)
        for record in outcome_v02.build_fh1_cadence_slot_outcomes_v02(
            plan, cut, index_raw, (), ()
        ).outcomes
    ]
    assert [record["slot_outcome"] for record in records] == [
        outcome_v02.NO_RECORDED_ATTEMPT,
        outcome_v02.NO_RECORDED_ATTEMPT,
    ]
    assert all(record["attempts"] == [] for record in records)
    assert all(sum(record["receipt_status_counts"].values()) == 0 for record in records)
    assert all(
        record["window_relation_assessment"] == temporal_v02.NOT_EVALUABLE_NO_ATTEMPT
        for record in records
    )


def test_all_five_slot_outcomes_and_suspension_precedence_are_retained() -> None:
    slot_specs = _slots(5, suspended=frozenset({3, 4}))
    receipt_specs = (
        {
            "slot_index": 0,
            "window_start": BASE - timedelta(minutes=1),
            "window_end": BASE,
            "started_at": BASE,
        },
        {
            "slot_index": 2,
            "window_start": BASE + timedelta(minutes=1),
            "window_end": BASE + timedelta(minutes=2),
            "started_at": BASE + timedelta(minutes=2),
        },
        {
            "slot_index": 2,
            "window_start": BASE + timedelta(minutes=1),
            "window_end": BASE + timedelta(minutes=2),
            "started_at": BASE + timedelta(minutes=2, seconds=1),
        },
        {
            "slot_index": 4,
            "window_start": BASE + timedelta(minutes=3),
            "window_end": BASE + timedelta(minutes=4),
            "started_at": BASE + timedelta(minutes=4),
        },
    )
    records = [dict(record) for record in _build(_evidence(slot_specs, receipt_specs)).outcomes]
    assert [record["slot_outcome"] for record in records] == [
        outcome_v02.ONE_RECORDED_ATTEMPT,
        outcome_v02.NO_RECORDED_ATTEMPT,
        outcome_v02.MULTIPLE_RECORDED_ATTEMPTS,
        outcome_v02.PREDECLARED_SUSPENSION,
        outcome_v02.UNEXPECTED_ATTEMPT_DURING_SUSPENSION,
    ]
    assert records[2]["actual_window_match"] == outcome_v02.EXACT
    assert records[2]["attempt_count"] == 2
    assert records[3]["window_relation_assessment"] == (
        outcome_v02.NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION
    )
    assert records[4]["window_relation_assessment"] == (
        outcome_v02.NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION
    )


def test_all_eight_receipt_statuses_are_counted_without_timing_filtering() -> None:
    window_start = BASE - timedelta(minutes=1)
    window_end = BASE
    receipt_specs = tuple(
        {
            "slot_index": 0,
            "window_start": window_start,
            "window_end": window_end,
            "started_at": BASE + timedelta(seconds=5 * position),
            "status": status,
        }
        for position, status in enumerate(receipt_v01.DiscoveryPollStatus)
    )
    record = dict(_build(_evidence(_slots(1), receipt_specs)).outcomes[0])
    assert record["attempt_count"] == 8
    assert record["slot_outcome"] == outcome_v02.MULTIPLE_RECORDED_ATTEMPTS
    assert record["actual_window_match"] == outcome_v02.EXACT
    assert record["receipt_status_counts"] == {
        status.value: 1 for status in receipt_v01.DiscoveryPollStatus
    }
    assert [attempt["receipt_status"] for attempt in record["attempts"]] == [
        status.value for status in receipt_v01.DiscoveryPollStatus
    ]


def test_timing_boundaries_are_exact_and_orthogonal_to_outage_status() -> None:
    slot_specs = _slots(1)
    start_values = (
        BASE - timedelta(seconds=10, microseconds=1),
        BASE - timedelta(seconds=10),
        BASE + timedelta(seconds=20),
        BASE + timedelta(seconds=20, microseconds=1),
        BASE + timedelta(seconds=21),
    )
    receipt_specs = tuple(
        {
            "slot_index": 0,
            "window_start": BASE - timedelta(minutes=1),
            "window_end": BASE,
            "started_at": started,
            "completed_at": (
                BASE + timedelta(seconds=40)
                if position == 3
                else BASE + timedelta(seconds=40, microseconds=1)
                if position == 4
                else None
            ),
            "status": (
                receipt_v01.DiscoveryPollStatus.OUTAGE
                if position == 4
                else receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
            ),
        }
        for position, started in enumerate(start_values)
    )
    attempts = dict(_build(_evidence(slot_specs, receipt_specs)).outcomes[0])["attempts"]
    assert [attempt["start_timing_class"] for attempt in attempts] == [
        "EARLY",
        "ON_TIME",
        "ON_TIME",
        "LATE",
        "LATE",
    ]
    assert [attempt["start_delta_microseconds"] for attempt in attempts] == [
        -10_000_001,
        -10_000_000,
        20_000_000,
        20_000_001,
        21_000_000,
    ]
    assert attempts[3]["completion_timing_class"] == "ON_TIME"
    assert attempts[4]["completion_timing_class"] == "LATE"
    assert attempts[4]["receipt_status"] == receipt_v01.DiscoveryPollStatus.OUTAGE.value


def test_ten_raw_temporal_states_include_regressions_and_do_not_skip_missing_slot() -> None:
    slot_specs = _slots(10)
    windows: tuple[tuple[float, float] | None, ...] = (
        (-1.0, 0.0),
        (0.0, 1.0),
        (2.0, 3.0),
        (2.5, 3.5),
        (2.0, 4.0),
        (3.0, 3.8),
        (1.0, 3.0),
        None,
        (8.0, 9.0),
        (9.0, 10.0),
    )
    receipt_specs_list: list[dict[str, object]] = []
    for slot_index, window in enumerate(windows):
        if window is None:
            continue
        receipt_specs_list.append(
            {
                "slot_index": slot_index,
                "window_start": BASE + timedelta(minutes=window[0]),
                "window_end": BASE + timedelta(minutes=window[1]),
                "started_at": BASE + timedelta(seconds=slot_index * 5),
            }
        )
    receipt_specs_list.append(
        {
            "slot_index": 9,
            "window_start": BASE + timedelta(minutes=9, seconds=1),
            "window_end": BASE + timedelta(minutes=10, seconds=1),
            "started_at": BASE + timedelta(seconds=46),
        }
    )
    records = [
        dict(record) for record in _build(_evidence(slot_specs, tuple(receipt_specs_list))).outcomes
    ]
    assert [record["actual_previous_window_relation"] for record in records] == [
        temporal_v02.GENESIS,
        temporal_v02.CONTIGUOUS,
        temporal_v02.GAP,
        temporal_v02.OVERLAP,
        temporal_v02.START_ENDPOINT_REGRESSION,
        temporal_v02.END_ENDPOINT_REGRESSION,
        temporal_v02.BOTH_ENDPOINTS_REGRESSION,
        temporal_v02.NOT_EVALUABLE_NO_ATTEMPT,
        temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT,
        temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS,
    ]
    assert [records[index]["window_relation_assessment"] for index in (4, 5, 6)] == [
        outcome_v02.UNEXPECTED_START_ENDPOINT_REGRESSION,
        outcome_v02.UNEXPECTED_END_ENDPOINT_REGRESSION,
        outcome_v02.UNEXPECTED_BOTH_ENDPOINTS_REGRESSION,
    ]
    assert records[8]["actual_previous_window_relation"] == (
        temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT
    )


def _state(
    count: int,
    start: str | None = None,
    end: str | None = None,
) -> temporal_v02.FH1CadenceDistinctWindowStateV02:
    return temporal_v02.FH1CadenceDistinctWindowStateV02(count, start, end)


def _minimal_slot(
    *,
    disposition: str = "DUE",
    expected_relation: str = "CONTIGUOUS",
    start: datetime = BASE,
    end: datetime = BASE + timedelta(minutes=1),
) -> dict[str, object]:
    return {
        "slot_disposition": disposition,
        "expected_previous_window_relation": expected_relation,
        "expected_window_start_at": fixture_v02._text(start),
        "expected_window_end_at": fixture_v02._text(end),
    }


def test_assessment_vocabulary_has_exact_sixteen_states_and_exhaustive_mapping() -> None:
    assert len(outcome_v02.FH1_CADENCE_WINDOW_RELATION_ASSESSMENTS_V02) == 16
    previous = _minimal_slot(start=BASE - timedelta(minutes=1), end=BASE)
    current = _minimal_slot()
    previous_exact = _state(
        1,
        fixture_v02._text(BASE - timedelta(minutes=1)),
        fixture_v02._text(BASE),
    )
    current_exact = _state(
        1,
        fixture_v02._text(BASE),
        fixture_v02._text(BASE + timedelta(minutes=1)),
    )
    cases = [
        (
            0,
            current,
            None,
            current_exact,
            None,
            temporal_v02.GENESIS,
            outcome_v02.AS_PLANNED_GENESIS,
        ),
        (
            0,
            current,
            None,
            _state(
                1,
                fixture_v02._text(BASE + timedelta(seconds=1)),
                fixture_v02._text(BASE + timedelta(minutes=1, seconds=1)),
            ),
            None,
            temporal_v02.GENESIS,
            outcome_v02.GENESIS_WINDOW_BOUNDARY_MISMATCH,
        ),
        (
            1,
            current,
            previous,
            current_exact,
            previous_exact,
            temporal_v02.CONTIGUOUS,
            outcome_v02.AS_PLANNED_CONTIGUOUS,
        ),
        (
            1,
            _minimal_slot(expected_relation="EXPECTED_OVERLAP"),
            previous,
            current_exact,
            previous_exact,
            temporal_v02.OVERLAP,
            outcome_v02.AS_PLANNED_EXPECTED_OVERLAP,
        ),
        (
            1,
            _minimal_slot(expected_relation="EXPECTED_OVERLAP"),
            previous,
            current_exact,
            previous_exact,
            temporal_v02.CONTIGUOUS,
            outcome_v02.UNEXPECTED_CONTIGUITY,
        ),
        (
            1,
            current,
            previous,
            current_exact,
            previous_exact,
            temporal_v02.GAP,
            outcome_v02.UNEXPECTED_GAP,
        ),
        (
            1,
            current,
            previous,
            current_exact,
            previous_exact,
            temporal_v02.OVERLAP,
            outcome_v02.UNEXPECTED_OVERLAP,
        ),
        (
            1,
            current,
            previous,
            _state(
                1,
                fixture_v02._text(BASE + timedelta(seconds=1)),
                fixture_v02._text(BASE + timedelta(minutes=1, seconds=1)),
            ),
            previous_exact,
            temporal_v02.CONTIGUOUS,
            outcome_v02.WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION,
        ),
        (
            1,
            _minimal_slot(disposition="PREDECLARED_SUSPENSION"),
            previous,
            _state(0),
            previous_exact,
            temporal_v02.NOT_EVALUABLE_NO_ATTEMPT,
            outcome_v02.NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION,
        ),
        (
            1,
            current,
            _minimal_slot(disposition="PREDECLARED_SUSPENSION"),
            current_exact,
            _state(0),
            temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT,
            outcome_v02.NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION,
        ),
        (
            1,
            current,
            previous,
            _state(0),
            previous_exact,
            temporal_v02.NOT_EVALUABLE_NO_ATTEMPT,
            temporal_v02.NOT_EVALUABLE_NO_ATTEMPT,
        ),
        (
            1,
            current,
            previous,
            current_exact,
            _state(0),
            temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT,
            temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT,
        ),
        (
            1,
            current,
            previous,
            _state(2),
            previous_exact,
            temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS,
            temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS,
        ),
        (
            1,
            current,
            previous,
            current_exact,
            previous_exact,
            temporal_v02.START_ENDPOINT_REGRESSION,
            outcome_v02.UNEXPECTED_START_ENDPOINT_REGRESSION,
        ),
        (
            1,
            current,
            previous,
            current_exact,
            previous_exact,
            temporal_v02.END_ENDPOINT_REGRESSION,
            outcome_v02.UNEXPECTED_END_ENDPOINT_REGRESSION,
        ),
        (
            1,
            current,
            previous,
            current_exact,
            previous_exact,
            temporal_v02.BOTH_ENDPOINTS_REGRESSION,
            outcome_v02.UNEXPECTED_BOTH_ENDPOINTS_REGRESSION,
        ),
    ]
    observed = {
        outcome_v02._window_relation_assessment(
            slot_index=slot_index,
            slot=slot,
            previous_slot=previous_slot,
            state=state,
            previous_state=previous_state,
            raw_relation=raw_relation,
        )
        for (
            slot_index,
            slot,
            previous_slot,
            state,
            previous_state,
            raw_relation,
            _expected,
        ) in cases
    }
    assert observed == outcome_v02.FH1_CADENCE_WINDOW_RELATION_ASSESSMENTS_V02
    for case in cases:
        assert (
            outcome_v02._window_relation_assessment(
                slot_index=case[0],
                slot=case[1],
                previous_slot=case[2],
                state=case[3],
                previous_state=case[4],
                raw_relation=case[5],
            )
            == case[6]
        )


def test_same_relation_with_shifted_endpoints_is_not_as_planned() -> None:
    receipt_specs = (
        {
            "slot_index": 0,
            "window_start": BASE - timedelta(minutes=2),
            "window_end": BASE - timedelta(minutes=1),
            "started_at": BASE,
        },
        {
            "slot_index": 1,
            "window_start": BASE - timedelta(minutes=1),
            "window_end": BASE,
            "started_at": BASE + timedelta(seconds=5),
        },
    )
    records = [dict(record) for record in _build(_evidence(_slots(2), receipt_specs)).outcomes]
    assert records[1]["actual_previous_window_relation"] == temporal_v02.CONTIGUOUS
    assert records[1]["actual_window_match"] == outcome_v02.MISMATCH
    assert records[1]["window_relation_assessment"] == (
        outcome_v02.WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION
    )


def test_exact_expected_overlap_requires_both_adjacent_actual_windows_to_match() -> None:
    expected_windows = (
        (BASE - timedelta(minutes=2), BASE),
        (BASE - timedelta(minutes=1), BASE + timedelta(minutes=1)),
    )
    receipt_specs = tuple(
        {
            "slot_index": slot_index,
            "window_start": start,
            "window_end": end,
            "started_at": BASE + timedelta(seconds=slot_index * 5),
        }
        for slot_index, (start, end) in enumerate(expected_windows)
    )
    records = [
        dict(record)
        for record in _build(
            _evidence(_slots(2, expected_windows=expected_windows), receipt_specs)
        ).outcomes
    ]
    assert records[1]["actual_previous_window_relation"] == temporal_v02.OVERLAP
    assert records[1]["window_relation_assessment"] == (outcome_v02.AS_PLANNED_EXPECTED_OVERLAP)


def test_transport_exchange_and_retry_counts_are_preserved_inside_one_attempt() -> None:
    receipt_specs = (
        {
            "slot_index": 0,
            "window_start": BASE - timedelta(minutes=1),
            "window_end": BASE,
            "started_at": BASE,
            "status": receipt_v01.DiscoveryPollStatus.TRUNCATED,
            "retry": True,
        },
    )
    attempt = dict(_build(_evidence(_slots(1), receipt_specs)).outcomes[0])["attempts"][0]
    assert attempt["exchange_count"] == 2
    assert attempt["retry_edge_count"] == 1


def test_receipt_mapping_permutation_cannot_change_ranks_or_outcome_bytes() -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    forward = outcome_v02.build_fh1_cadence_slot_outcomes_v02(
        plan, cut, index_raw, segments, mappings
    )
    reverse = outcome_v02.build_fh1_cadence_slot_outcomes_v02(
        plan, cut, index_raw, segments, tuple(reversed(mappings))
    )
    assert reverse.canonical_jsonl_bytes() == forward.canonical_jsonl_bytes()


def test_structural_loader_and_evidence_validator_have_separate_authority() -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    corpus = outcome_v02.build_fh1_cadence_slot_outcomes_v02(
        plan, cut, index_raw, segments, mappings
    )
    lines = corpus.canonical_jsonl_bytes().splitlines(keepends=True)
    payload = json.loads(lines[1])
    payload["attempts"][0]["start_timing_class"] = (
        "ON_TIME" if payload["attempts"][0]["start_timing_class"] != "ON_TIME" else "EARLY"
    )
    body = dict(payload)
    del body["outcome_body_sha256"]
    payload["outcome_body_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    attacked = lines[0] + _canonical(payload)
    outcome_v02.load_fh1_cadence_slot_outcomes_v02(attacked)
    with pytest.raises(
        outcome_v02.FH1CadenceSlotOutcomeV02Error,
        match="mechanical replay",
    ):
        outcome_v02.validate_fh1_cadence_slot_outcomes_v02(
            attacked,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
        )


@pytest.mark.parametrize("attack", ["schema", "lf", "crlf", "duplicate", "body"])
def test_loader_rejects_version_canonicalization_and_hash_attacks(attack: str) -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    raw = outcome_v02.build_fh1_cadence_slot_outcomes_v02(
        plan, cut, index_raw, segments, mappings
    ).canonical_jsonl_bytes()
    lines = raw.splitlines(keepends=True)
    payload = json.loads(lines[0])
    if attack == "schema":
        payload["schema_version"] = "FH1-CADENCE-SLOT-OUTCOME-v0.1"
        attacked_line = _canonical(payload)
    elif attack == "lf":
        attacked_line = lines[0][:-1]
    elif attack == "crlf":
        attacked_line = lines[0][:-1] + b"\r\n"
    elif attack == "duplicate":
        attacked_line = lines[0].replace(
            b'{"actual_previous_window_relation":',
            b'{"slot_index":0,"actual_previous_window_relation":',
        )
    else:
        payload["outcome_body_sha256"] = "0" * 64
        attacked_line = _canonical(payload)
    attacked = attacked_line + b"".join(lines[1:])
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(attacked)


def test_loader_rejects_self_contained_window_and_suspension_contradictions() -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    raw = outcome_v02.build_fh1_cadence_slot_outcomes_v02(
        plan, cut, index_raw, segments, mappings
    ).canonical_jsonl_bytes()
    lines = raw.splitlines(keepends=True)

    wrong_match = json.loads(lines[0])
    wrong_match["attempts"][0]["actual_requested_window_file_sha256"] = "e" * 64
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="match differs"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(_resign_outcome(wrong_match) + lines[1])

    wrong_genesis = json.loads(lines[1])
    wrong_genesis["actual_previous_window_relation"] = temporal_v02.GENESIS
    wrong_genesis["window_relation_assessment"] = outcome_v02.AS_PLANNED_GENESIS
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="unique adjacent"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(lines[0] + _resign_outcome(wrong_genesis))

    empty_plan, empty_cut = fixture_v02._empty_fixture()
    empty_index = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        empty_plan, empty_cut, (), ()
    ).canonical_jsonl_bytes()
    empty_lines = (
        outcome_v02.build_fh1_cadence_slot_outcomes_v02(empty_plan, empty_cut, empty_index, (), ())
        .canonical_jsonl_bytes()
        .splitlines(keepends=True)
    )
    wrong_suspension = json.loads(empty_lines[0])
    wrong_suspension["slot_disposition"] = "PREDECLARED_SUSPENSION"
    wrong_suspension["slot_outcome"] = outcome_v02.PREDECLARED_SUSPENSION
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="precedence"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(
            _resign_outcome(wrong_suspension) + empty_lines[1]
        )


@pytest.mark.parametrize(
    ("start_class", "start_delta", "message"),
    [("EARLY", 1, "nonnegative"), ("LATE", -1, "nonpositive")],
)
def test_loader_rejects_resigned_start_class_sign_contradiction(
    start_class: str,
    start_delta: int,
    message: str,
) -> None:
    receipt_specs = (
        {
            "slot_index": 0,
            "window_start": BASE - timedelta(minutes=1),
            "window_end": BASE,
            "started_at": BASE + timedelta(seconds=1),
        },
    )
    payload = json.loads(_build(_evidence(_slots(1), receipt_specs)).canonical_jsonl_bytes())
    payload["attempts"][0]["start_timing_class"] = start_class
    payload["attempts"][0]["start_delta_microseconds"] = start_delta
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match=message):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(_resign_outcome(payload))


def test_loader_rejects_resigned_attempts_with_different_implied_due_in_one_slot() -> None:
    receipt_specs = tuple(
        {
            "slot_index": 0,
            "window_start": BASE - timedelta(minutes=1),
            "window_end": BASE,
            "started_at": BASE + timedelta(seconds=seconds),
        }
        for seconds in (0, 5)
    )
    payload = json.loads(_build(_evidence(_slots(1), receipt_specs)).canonical_jsonl_bytes())
    payload["attempts"][1]["start_delta_microseconds"] -= 1
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="different due"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(_resign_outcome(payload))


def test_loader_rejects_resigned_observed_slots_without_one_integer_cadence() -> None:
    receipt_specs = tuple(
        {
            "slot_index": slot_index,
            "window_start": BASE + timedelta(minutes=slot_index - 1),
            "window_end": BASE + timedelta(minutes=slot_index),
            "started_at": BASE + timedelta(minutes=slot_index),
        }
        for slot_index in range(3)
    )
    lines = (
        _build(_evidence(_slots(3), receipt_specs))
        .canonical_jsonl_bytes()
        .splitlines(keepends=True)
    )
    payload = json.loads(lines[2])
    payload["attempts"][0]["start_delta_microseconds"] = 1
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="uniform cadence"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(
            lines[0] + lines[1] + _resign_outcome(payload)
        )


@pytest.mark.parametrize("tolerance", ["early", "late"])
def test_loader_rejects_resigned_incompatible_start_tolerance_classes(
    tolerance: str,
) -> None:
    starts = (
        (BASE - timedelta(seconds=10), BASE - timedelta(seconds=5))
        if tolerance == "early"
        else (BASE + timedelta(seconds=10), BASE + timedelta(seconds=20))
    )
    receipt_specs = tuple(
        {
            "slot_index": 0,
            "window_start": BASE - timedelta(minutes=1),
            "window_end": BASE,
            "started_at": started,
        }
        for started in starts
    )
    payload = json.loads(_build(_evidence(_slots(1), receipt_specs)).canonical_jsonl_bytes())
    attacked_attempt = 1 if tolerance == "early" else 0
    payload["attempts"][attacked_attempt]["start_timing_class"] = tolerance.upper()
    with pytest.raises(
        outcome_v02.FH1CadenceSlotOutcomeV02Error,
        match=f"no {tolerance}-tolerance integer",
    ):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(_resign_outcome(payload))


def test_loader_rejects_resigned_deadline_incompatible_with_late_tolerance() -> None:
    receipt_specs = (
        {
            "slot_index": 0,
            "window_start": BASE - timedelta(minutes=1),
            "window_end": BASE,
            "started_at": BASE + timedelta(seconds=10),
        },
    )
    payload = json.loads(_build(_evidence(_slots(1), receipt_specs)).canonical_jsonl_bytes())
    attempt = payload["attempts"][0]
    attempt["completed_at"] = attempt["started_at"]
    attempt["completion_timing_class"] = "LATE"
    with pytest.raises(
        outcome_v02.FH1CadenceSlotOutcomeV02Error,
        match="late tolerance at most deadline",
    ):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(_resign_outcome(payload))


def test_loader_rejects_single_observed_nonzero_slot_due_at_timestamp_minimum() -> None:
    receipt_specs = (
        {
            "slot_index": 1,
            "window_start": BASE,
            "window_end": BASE + timedelta(minutes=1),
            "started_at": BASE + timedelta(minutes=1),
        },
    )
    lines = (
        _build(_evidence(_slots(2), receipt_specs))
        .canonical_jsonl_bytes()
        .splitlines(keepends=True)
    )
    payload = json.loads(lines[1])
    minimum = datetime.min.replace(tzinfo=BASE.tzinfo)
    _set_attempt_implied_due(payload["attempts"][0], minimum)
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="slot zero"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(lines[0] + _resign_outcome(payload))


def test_builder_and_loader_accept_partial_final_cadence_period_at_datetime_maximum() -> None:
    maximum = datetime.max.replace(tzinfo=BASE.tzinfo)
    due_zero = maximum - timedelta(microseconds=11)
    due_tail = maximum - timedelta(microseconds=1)
    expected_windows = (
        (due_zero - timedelta(microseconds=1), due_zero),
        (due_zero, due_tail),
    )
    slot_specs = _slots(2, expected_windows=expected_windows)
    kwargs = fixture_v02._plan_kwargs()
    kwargs.update(
        {
            "plan_start_at": _time_text(due_zero),
            "plan_end_at": _time_text(maximum),
            "cadence_microseconds": 10,
            "early_start_tolerance_microseconds": 0,
            "late_start_tolerance_microseconds": 0,
            "completion_deadline_microseconds": 1,
        }
    )
    plan = plan_v02.build_fh1_cadence_plan_v02(slot_specs, **kwargs)
    receipt_specs = tuple(
        {
            "slot_index": slot_index,
            "window_start": expected_windows[slot_index][0],
            "window_end": expected_windows[slot_index][1],
            "started_at": BASE + timedelta(seconds=slot_index),
        }
        for slot_index in range(2)
    )
    raw = _build(_evidence(slot_specs, receipt_specs, plan_override=plan)).canonical_jsonl_bytes()
    loaded = outcome_v02.load_fh1_cadence_slot_outcomes_v02(raw)
    assert loaded.canonical_jsonl_bytes() == raw


@pytest.mark.parametrize("edge", ["head", "tail"])
def test_loader_rejects_fixed_cadence_extrapolation_outside_timestamp_domain(
    edge: str,
) -> None:
    if edge == "head":
        slot_count = 3
        receipt_specs = tuple(
            {
                "slot_index": slot_index,
                "window_start": BASE + timedelta(minutes=slot_index - 1),
                "window_end": BASE + timedelta(minutes=slot_index),
                "started_at": BASE + timedelta(minutes=slot_index),
            }
            for slot_index in (1, 2)
        )
        minimum = datetime.min.replace(tzinfo=BASE.tzinfo)
        implied_dues = (minimum + timedelta(microseconds=1), minimum + timedelta(microseconds=3))
        message = "slot zero"
    else:
        slot_count = 2
        receipt_specs = tuple(
            {
                "slot_index": slot_index,
                "window_start": BASE + timedelta(minutes=slot_index - 1),
                "window_end": BASE + timedelta(minutes=slot_index),
                "started_at": BASE + timedelta(minutes=slot_index),
            }
            for slot_index in (0, 1)
        )
        maximum = datetime.max.replace(tzinfo=BASE.tzinfo)
        implied_dues = (maximum - timedelta(microseconds=1), maximum)
        message = "plan end"
    lines = list(
        _build(_evidence(_slots(slot_count), receipt_specs))
        .canonical_jsonl_bytes()
        .splitlines(keepends=True)
    )
    for receipt_spec, implied_due in zip(receipt_specs, implied_dues, strict=True):
        slot_index = int(receipt_spec["slot_index"])
        payload = json.loads(lines[slot_index])
        _set_attempt_implied_due(payload["attempts"][0], implied_due)
        lines[slot_index] = _resign_outcome(payload)
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match=message):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(b"".join(lines))


def test_loader_rejects_early_tolerance_without_slot_zero_timestamp_headroom() -> None:
    receipt_specs = (
        {
            "slot_index": 1,
            "window_start": BASE,
            "window_end": BASE + timedelta(minutes=1),
            "started_at": BASE + timedelta(minutes=1),
        },
    )
    lines = (
        _build(_evidence(_slots(2), receipt_specs))
        .canonical_jsonl_bytes()
        .splitlines(keepends=True)
    )
    payload = json.loads(lines[1])
    attempt = payload["attempts"][0]
    minimum = datetime.min.replace(tzinfo=BASE.tzinfo)
    minimum_text = _time_text(minimum)
    for field in ("started_at", "completed_at", "retrieved_at", "ledger_observed_at"):
        attempt[field] = minimum_text
    _set_attempt_implied_due(attempt, minimum + timedelta(microseconds=5))
    attempt["start_timing_class"] = "ON_TIME"
    attempt["completion_timing_class"] = "ON_TIME"
    with pytest.raises(
        outcome_v02.FH1CadenceSlotOutcomeV02Error,
        match="no early-tolerance integer",
    ):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(lines[0] + _resign_outcome(payload))


@pytest.mark.parametrize(
    ("constraint", "message"),
    [("deadline", "completion timing"), ("late_and_deadline", "late-tolerance")],
)
def test_loader_rejects_tail_timing_tolerance_without_timestamp_headroom(
    constraint: str,
    message: str,
) -> None:
    receipt_specs = (
        {
            "slot_index": 0,
            "window_start": BASE - timedelta(minutes=1),
            "window_end": BASE,
            "started_at": BASE,
        },
    )
    lines = (
        _build(_evidence(_slots(2), receipt_specs))
        .canonical_jsonl_bytes()
        .splitlines(keepends=True)
    )
    payload = json.loads(lines[0])
    attempt = payload["attempts"][0]
    maximum = datetime.max.replace(tzinfo=BASE.tzinfo)
    due_zero = maximum - timedelta(microseconds=3)
    started_at = maximum if constraint == "late_and_deadline" else due_zero
    attempt["started_at"] = _time_text(started_at)
    maximum_text = _time_text(maximum)
    for field in ("completed_at", "retrieved_at", "ledger_observed_at"):
        attempt[field] = maximum_text
    _set_attempt_implied_due(attempt, due_zero)
    attempt["start_timing_class"] = "ON_TIME"
    attempt["completion_timing_class"] = "ON_TIME"
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match=message):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(_resign_outcome(payload) + lines[1])


@pytest.mark.parametrize("clock", ["started_at", "ledger_observed_at"])
def test_loader_rejects_resigned_clock_regression_in_global_receipt_order(
    clock: str,
) -> None:
    receipt_specs = tuple(
        {
            "slot_index": slot_index,
            "window_start": BASE + timedelta(minutes=slot_index - 1),
            "window_end": BASE + timedelta(minutes=slot_index),
            "started_at": BASE + timedelta(minutes=slot_index),
        }
        for slot_index in range(2)
    )
    lines = (
        _build(_evidence(_slots(2), receipt_specs))
        .canonical_jsonl_bytes()
        .splitlines(keepends=True)
    )
    payload = json.loads(lines[1])
    attempt = payload["attempts"][0]
    if clock == "started_at":
        attempt["started_at"] = _time_text(BASE - timedelta(seconds=1))
        attempt["start_delta_microseconds"] = -61_000_000
        attempt["start_timing_class"] = "EARLY"
        message = "attempt-start clock regressed"
    else:
        attempt["ledger_observed_at"] = _time_text(BASE + timedelta(minutes=29))
        message = "ledger-observation clock regressed"
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match=message):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(lines[0] + _resign_outcome(payload))


def test_loader_rejects_resigned_segment_position_gap_in_global_receipt_order() -> None:
    receipt_specs = tuple(
        {
            "slot_index": 0,
            "window_start": BASE - timedelta(minutes=1),
            "window_end": BASE,
            "started_at": BASE + timedelta(seconds=position),
        }
        for position in range(2)
    )
    payload = json.loads(_build(_evidence(_slots(1), receipt_specs)).canonical_jsonl_bytes())
    payload["attempts"][1]["segment_position"] = 0
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="not contiguous"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(_resign_outcome(payload))


def test_loader_rejects_resigned_duplicate_global_position_before_mapping() -> None:
    receipt_specs = tuple(
        {
            "slot_index": slot_index,
            "window_start": BASE + timedelta(minutes=slot_index - 1),
            "window_end": BASE + timedelta(minutes=slot_index),
            "started_at": BASE + timedelta(minutes=slot_index),
        }
        for slot_index in range(2)
    )
    lines = (
        _build(_evidence(_slots(2), receipt_specs))
        .canonical_jsonl_bytes()
        .splitlines(keepends=True)
    )
    payload = json.loads(lines[1])
    payload["attempts"][0]["global_receipt_position"] = 0
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="duplicated"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(lines[0] + _resign_outcome(payload))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("global_receipt_position", outcome_v02.corpus_cut_v01.MAX_CORPUS_CUT_RECEIPTS),
        ("segment_position", outcome_v02.ledger_v02.MAX_POLL_RECEIPTS_PER_SEGMENT),
    ],
)
def test_loader_rejects_resigned_attempt_positions_beyond_frozen_caps(
    field: str,
    value: int,
) -> None:
    receipt_specs = (
        {
            "slot_index": 0,
            "window_start": BASE - timedelta(minutes=1),
            "window_end": BASE,
            "started_at": BASE,
        },
    )
    payload = json.loads(_build(_evidence(_slots(1), receipt_specs)).canonical_jsonl_bytes())
    payload["attempts"][0][field] = value
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match=field.replace("_", " ")):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(_resign_outcome(payload))


def test_snapshot_checks_outer_extents_before_iterating_caller_tuples() -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    oversized_segments = (object(),) * (segment_v03.MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS + 1)
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="segment cap"):
        outcome_v02._snapshot_evidence(plan, cut, index_raw, oversized_segments, mappings)
    oversized_mappings = (object(),) * (outcome_v02.corpus_cut_v01.MAX_CORPUS_CUT_RECEIPTS + 1)
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="receipt cap"):
        outcome_v02._snapshot_evidence(plan, cut, index_raw, segments, oversized_mappings)


def test_factory_provenance_immutability_and_exact_types_are_revalidated() -> None:
    with pytest.raises(TypeError, match="factory-issued"):
        outcome_v02.FH1CadenceSlotOutcomeCorpusV02()
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    corpus = outcome_v02.build_fh1_cadence_slot_outcomes_v02(
        plan, cut, index_raw, segments, mappings
    )
    with pytest.raises(AttributeError, match="immutable"):
        corpus._canonical_bytes = b"tamper"  # type: ignore[misc]
    object.__setattr__(corpus, "_provenance", object())
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="factory-issued"):
        corpus.canonical_jsonl_bytes()
    with pytest.raises(TypeError, match="exact type bytes"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(bytearray(b"{}\n"))


def test_v01_plan_exact_type_is_rejected_before_outcome_derivation() -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    with pytest.raises(TypeError, match="FH1CadencePlanBundleV02"):
        outcome_v02.build_fh1_cadence_slot_outcomes_v02(
            fixture_v02._build_plan_v01(),  # type: ignore[arg-type]
            cut,
            index_raw,
            segments,
            mappings,
        )


@pytest.mark.parametrize("replacement", ["plan", "cut", "both"])
def test_valid_evidence_storage_swap_after_identity_replay_is_rejected(
    replacement: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    alternate_kwargs = fixture_v02._plan_kwargs()
    alternate_kwargs["anchor_validation_policy_artifact_bytes"] = fixture_v02._artifact(
        "alternate-outcome-anchor-policy"
    )
    alternate_plan = plan_v02.build_fh1_cadence_plan_v02(
        fixture_v02._slot_specs(), **alternate_kwargs
    )
    alternate_cut = fixture_v02._cut(alternate_plan, segments)
    alternate_index = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        alternate_plan, alternate_cut, segments, mappings
    ).canonical_jsonl_bytes()
    assert alternate_index == index_raw
    original_derive = identity_v02.derive_fh1_cadence_reconciliation_identity_v02

    def derive_then_replace(*args: object, **kwargs: object) -> object:
        identity = original_derive(*args, **kwargs)
        if replacement in {"plan", "both"}:
            for field in (
                "_manifest",
                "_lineage_plan_manifest_bytes",
                "_surrogate_v01_bundle",
                "_provenance",
            ):
                object.__setattr__(plan, field, getattr(alternate_plan, field))
        if replacement in {"cut", "both"}:
            for field in ("_manifest", "_segment_index_bytes", "_provenance"):
                object.__setattr__(cut, field, getattr(alternate_cut, field))
        return identity

    monkeypatch.setattr(
        outcome_v02.identity_v02,
        "derive_fh1_cadence_reconciliation_identity_v02",
        derive_then_replace,
    )
    with pytest.raises(
        outcome_v02.FH1CadenceSlotOutcomeV02Error,
        match="changed during identity replay",
    ):
        outcome_v02.build_fh1_cadence_slot_outcomes_v02(plan, cut, index_raw, segments, mappings)


def test_outcome_deletion_reorder_and_cross_record_identity_drift_fail_closed() -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    raw = outcome_v02.build_fh1_cadence_slot_outcomes_v02(
        plan, cut, index_raw, segments, mappings
    ).canonical_jsonl_bytes()
    lines = raw.splitlines(keepends=True)

    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="reordered"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(b"".join(reversed(lines)))

    drifted = json.loads(lines[1])
    drifted["reconciliation_id"] = "f" * 64
    body = dict(drifted)
    del body["outcome_body_sha256"]
    drifted["outcome_body_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="binding drifted"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(lines[0] + _canonical(drifted))

    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match="positions"):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(lines[0])


@pytest.mark.parametrize(
    ("raw", "message"),
    [(b"{}\r\n", "canonical LF"), (b"{}\n\n", "empty record")],
)
def test_parser_rejects_invalid_framing_before_resource_classification(
    raw: bytes,
    message: str,
) -> None:
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02Error, match=message):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(
            raw,
            in_memory_budget_bytes=1,
        )


def test_parser_rejects_record_cap_before_resource_classification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(outcome_v02, "MAX_CADENCE_SLOT_OUTCOME_V02_BYTES", 3)
    with pytest.raises(
        outcome_v02.FH1CadenceSlotOutcomeV02Error,
        match="record exceeds",
    ):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(
            b"{ }\n",
            in_memory_budget_bytes=1,
        )


def test_parser_rejects_record_count_cap_before_resource_classification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(outcome_v02.plan_v01, "MAX_CADENCE_PLAN_SLOTS", 1)
    with pytest.raises(
        outcome_v02.FH1CadenceSlotOutcomeV02Error,
        match="record cap",
    ):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(
            b"{}\n{}\n",
            in_memory_budget_bytes=1,
        )


def test_parser_accounts_for_near_cap_record_without_copying_during_scan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = b"{" + b" " * (outcome_v02.MAX_CADENCE_SLOT_OUTCOME_V02_BYTES - 3) + b"}\n"
    assert len(raw) == outcome_v02.MAX_CADENCE_SLOT_OUTCOME_V02_BYTES
    exact_resident_bytes = 3 * len(raw)
    calls = 0

    def reached_record_validator(_raw: object) -> object:
        nonlocal calls
        calls += 1
        raise outcome_v02.FH1CadenceSlotOutcomeV02Error("reached record validator")

    monkeypatch.setattr(
        outcome_v02,
        "_validated_outcome_payload_bytes",
        reached_record_validator,
    )
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02StreamingRequired) as boundary_exc:
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(
            raw,
            in_memory_budget_bytes=exact_resident_bytes - 1,
        )
    assert boundary_exc.value.required_bytes == exact_resident_bytes
    assert calls == 0
    with pytest.raises(
        outcome_v02.FH1CadenceSlotOutcomeV02Error,
        match="reached record validator",
    ):
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(
            raw,
            in_memory_budget_bytes=exact_resident_bytes,
        )
    assert calls == 1


def test_validate_accounts_for_unequal_supplied_and_regenerated_lengths() -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    expected = outcome_v02.build_fh1_cadence_slot_outcomes_v02(
        plan, cut, index_raw, segments, mappings
    ).canonical_jsonl_bytes()
    lines = expected.splitlines(keepends=True)
    payload = json.loads(lines[1])
    payload["slot_id"] = "slot.one.with.a.different.serialized.length"
    supplied = lines[0] + _resign_outcome(payload)
    assert len(supplied) != len(expected)
    outcome_v02.load_fh1_cadence_slot_outcomes_v02(supplied)

    exact_resident_bytes = len(supplied) + _codec_resident_bytes(expected)
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02StreamingRequired) as boundary_exc:
        outcome_v02.validate_fh1_cadence_slot_outcomes_v02(
            supplied,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
            outcome_in_memory_budget_bytes=exact_resident_bytes - 1,
        )
    assert boundary_exc.value.required_bytes == exact_resident_bytes
    with pytest.raises(
        outcome_v02.FH1CadenceSlotOutcomeV02Error,
        match="complete mechanical replay",
    ):
        outcome_v02.validate_fh1_cadence_slot_outcomes_v02(
            supplied,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
            outcome_in_memory_budget_bytes=exact_resident_bytes,
        )


def test_resource_conditions_are_not_normalized_to_structural_invalidity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    with pytest.raises(index_v01.FH1CadenceArtifactIndexStreamingRequired) as index_exc:
        outcome_v02.build_fh1_cadence_slot_outcomes_v02(
            plan,
            cut,
            index_raw,
            segments,
            mappings,
            artifact_index_in_memory_budget_bytes=1,
        )
    assert type(index_exc.value) is index_v01.FH1CadenceArtifactIndexStreamingRequired
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02StreamingRequired) as outcome_exc:
        outcome_v02.build_fh1_cadence_slot_outcomes_v02(
            plan,
            cut,
            index_raw,
            segments,
            mappings,
            outcome_in_memory_budget_bytes=1,
        )
    assert type(outcome_exc.value) is outcome_v02.FH1CadenceSlotOutcomeV02StreamingRequired

    baseline = outcome_v02.build_fh1_cadence_slot_outcomes_v02(
        plan, cut, index_raw, segments, mappings
    )
    raw = baseline.canonical_jsonl_bytes()
    exact_codec_resident_bytes = _codec_resident_bytes(raw)
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02StreamingRequired) as build_boundary_exc:
        outcome_v02.build_fh1_cadence_slot_outcomes_v02(
            plan,
            cut,
            index_raw,
            segments,
            mappings,
            outcome_in_memory_budget_bytes=exact_codec_resident_bytes - 1,
        )
    assert build_boundary_exc.value.required_bytes == exact_codec_resident_bytes
    assert (
        outcome_v02.build_fh1_cadence_slot_outcomes_v02(
            plan,
            cut,
            index_raw,
            segments,
            mappings,
            outcome_in_memory_budget_bytes=exact_codec_resident_bytes,
        ).canonical_jsonl_bytes()
        == raw
    )

    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02StreamingRequired) as load_boundary_exc:
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(
            raw,
            in_memory_budget_bytes=exact_codec_resident_bytes - 1,
        )
    assert load_boundary_exc.value.required_bytes == exact_codec_resident_bytes
    assert (
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(
            raw,
            in_memory_budget_bytes=exact_codec_resident_bytes,
        ).canonical_jsonl_bytes()
        == raw
    )

    exact_validation_resident_bytes = len(raw) + exact_codec_resident_bytes
    with pytest.raises(
        outcome_v02.FH1CadenceSlotOutcomeV02StreamingRequired
    ) as validation_boundary_exc:
        outcome_v02.validate_fh1_cadence_slot_outcomes_v02(
            raw,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
            outcome_in_memory_budget_bytes=exact_validation_resident_bytes - 1,
        )
    assert validation_boundary_exc.value.required_bytes == exact_validation_resident_bytes
    assert (
        outcome_v02.validate_fh1_cadence_slot_outcomes_v02(
            raw,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
            outcome_in_memory_budget_bytes=exact_validation_resident_bytes,
        ).canonical_jsonl_bytes()
        == raw
    )

    with pytest.raises(index_v01.FH1CadenceArtifactIndexStreamingRequired) as validate_index_exc:
        outcome_v02.validate_fh1_cadence_slot_outcomes_v02(
            raw,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
            artifact_index_in_memory_budget_bytes=1,
            outcome_in_memory_budget_bytes=exact_validation_resident_bytes,
        )
    assert type(validate_index_exc.value) is index_v01.FH1CadenceArtifactIndexStreamingRequired

    original_validator = outcome_v02._validated_outcome_payload_bytes

    def exhaust_parser(_raw: object) -> object:
        raise MemoryError("synthetic outcome parser exhaustion")

    monkeypatch.setattr(outcome_v02, "_validated_outcome_payload_bytes", exhaust_parser)
    with pytest.raises(MemoryError, match="synthetic outcome parser exhaustion") as parser_exc:
        outcome_v02.load_fh1_cadence_slot_outcomes_v02(
            raw,
            in_memory_budget_bytes=exact_codec_resident_bytes,
        )
    assert type(parser_exc.value) is MemoryError
    monkeypatch.setattr(
        outcome_v02,
        "_validated_outcome_payload_bytes",
        original_validator,
    )

    def exhaust(*_args: object, **_kwargs: object) -> object:
        raise MemoryError("synthetic outcome replay exhaustion")

    monkeypatch.setattr(identity_v02, "derive_fh1_cadence_reconciliation_identity_v02", exhaust)
    with pytest.raises(MemoryError, match="synthetic outcome replay exhaustion") as memory_exc:
        outcome_v02.build_fh1_cadence_slot_outcomes_v02(plan, cut, index_raw, segments, mappings)
    assert type(memory_exc.value) is MemoryError


def test_duck_typed_identity_cannot_inject_a_free_reconciliation_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()
    real_identity = identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
        plan, cut, index_raw, segments, mappings
    )

    class DuckIdentity:
        bindings = real_identity.bindings
        reconciliation_id = "d" * 64

    monkeypatch.setattr(
        outcome_v02.identity_v02,
        "derive_fh1_cadence_reconciliation_identity_v02",
        lambda *_args, **_kwargs: DuckIdentity(),
    )
    with pytest.raises(TypeError, match="exact type FH1CadenceReconciliationIdentityV02"):
        outcome_v02.build_fh1_cadence_slot_outcomes_v02(plan, cut, index_raw, segments, mappings)
