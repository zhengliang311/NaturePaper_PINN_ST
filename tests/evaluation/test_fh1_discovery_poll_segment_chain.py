from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_discovery_poll_ledger as ledger
from cascade_pinn.evaluation import fh1_discovery_poll_segment_chain as segment

BASE = datetime(2026, 9, 1, 0, 0, tzinfo=UTC)
DIGESTS = {
    name: character * 64
    for name, character in {
        "clock": "1",
        "interval": "2",
        "parser": "3",
        "query": "4",
        "registration": "5",
        "schema": "6",
    }.items()
}


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def _resign_manifest(value: dict[str, object]) -> bytes:
    body = dict(value)
    body.pop("manifest_sha256", None)
    result = dict(body)
    result["manifest_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def _receipt(
    local_position: int,
    previous_local_receipt: str,
    *,
    attempt_index: int,
    raw: bytes | None = None,
    ledger_id: str = "ny511.discovery",
    source_id: str = "ny511.events",
    city_id: str = "new_york_city",
    source_registration_sha256: str = DIGESTS["registration"],
    query_sha256: str = DIGESTS["query"],
    poll_interval_sha256: str = DIGESTS["interval"],
    status: ledger.DiscoveryPollStatus = ledger.DiscoveryPollStatus.SUCCESS_ROWS,
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
    retrieved_at: datetime | None = None,
    observed_at: datetime | None = None,
) -> ledger.DiscoveryPollReceipt:
    started = (
        BASE + timedelta(minutes=3 * attempt_index) if started_at is None else started_at
    )
    completed = started + timedelta(seconds=20) if completed_at is None else completed_at
    retrieved = completed + timedelta(seconds=10) if retrieved_at is None else retrieved_at
    observed = retrieved + timedelta(seconds=10) if observed_at is None else observed_at
    response = f'{{"attempt":{attempt_index}}}\n'.encode() if raw is None else raw
    row_count = 0 if status is ledger.DiscoveryPollStatus.SUCCESS_ZERO else 1
    return ledger.build_discovery_poll_receipt(
        ledger_id=ledger_id,
        source_id=source_id,
        city_id=city_id,
        source_registration_sha256=source_registration_sha256,
        poll_sequence=local_position,
        previous_receipt_sha256=previous_local_receipt,
        query_sha256=query_sha256,
        poll_interval_sha256=poll_interval_sha256,
        requested_window_sha256=hashlib.sha256(
            f"window-{attempt_index}".encode()
        ).hexdigest(),
        started_at=started,
        completed_at=completed,
        retrieved_at=retrieved,
        ledger_observed_at=observed,
        source_updated_at=started - timedelta(seconds=5),
        status=status,
        http_status_code=200,
        page_count=1,
        row_count=row_count,
        pagination_complete=True,
        raw_response_bytes=response,
        source_schema_sha256=DIGESTS["schema"],
        schema_conformance=ledger.SchemaConformance.CONFORMS,
        parser_sha256=DIGESTS["parser"],
        clock_provenance_sha256=DIGESTS["clock"],
        transport_manifest_sha256=hashlib.sha256(
            f"transport-{attempt_index}".encode()
        ).hexdigest(),
        failure_detail_sha256=None,
    )


def _corpus(
    sizes: tuple[int, ...] = (2, 2, 1),
) -> tuple[
    tuple[tuple[bytes, segment.DiscoveryPollSegmentManifest], ...],
    tuple[ledger.DiscoveryPollReceipt, ...],
]:
    attempt_index = 0
    previous_manifest: segment.DiscoveryPollSegmentManifest | None = None
    items: list[tuple[bytes, segment.DiscoveryPollSegmentManifest]] = []
    all_receipts: list[ledger.DiscoveryPollReceipt] = []
    for segment_index, size in enumerate(sizes):
        previous_local = ledger.GENESIS_PREVIOUS_RECEIPT_SHA256
        receipts: list[ledger.DiscoveryPollReceipt] = []
        for local_position in range(size):
            receipt = _receipt(
                local_position,
                previous_local,
                attempt_index=attempt_index,
            )
            receipts.append(receipt)
            all_receipts.append(receipt)
            previous_local = receipt.receipt_sha256
            attempt_index += 1
        raw = b"".join(receipt.canonical_json_bytes() for receipt in receipts)
        manifest = segment.build_discovery_poll_segment_manifest(
            raw,
            segment_index=segment_index,
            previous_manifest=previous_manifest,
        )
        items.append((raw, manifest))
        previous_manifest = manifest
    return tuple(items), tuple(all_receipts)


def test_v01_sequence_limit_remains_frozen() -> None:
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="outside its allowed bounds"):
        _receipt(
            ledger.MAX_POLL_RECEIPTS_PER_SEGMENT,
            "f" * 64,
            attempt_index=0,
        )


def test_every_segment_remains_an_unmodified_v01_local_ledger() -> None:
    items, _ = _corpus()
    assert [
        [
            receipt.poll_sequence
            for receipt in ledger.load_unanchored_discovery_poll_ledger_jsonl(raw)
        ]
        for raw, _manifest in items
    ] == [[0, 1], [0, 1], [0]]
    assert [
        ledger.load_unanchored_discovery_poll_ledger_jsonl(raw)[0].previous_receipt_sha256
        for raw, _manifest in items
    ] == [ledger.GENESIS_PREVIOUS_RECEIPT_SHA256] * 3


def test_three_segment_corpus_round_trip_separates_global_and_local_positions() -> None:
    items, expected = _corpus()
    replayed = segment.validate_discovery_poll_segment_corpus(
        items,
        expected_tail_manifest=items[-1][1],
    )
    assert [receipt.poll_sequence for group in replayed for receipt in group] == [
        0,
        1,
        0,
        1,
        0,
    ]
    global_start = 0
    for index, ((raw, manifest), receipts) in enumerate(zip(items, replayed, strict=True)):
        payload = json.loads(manifest.canonical_json_bytes())
        assert payload["segment_index"] == index
        assert payload["first_segment_position"] == 0
        assert payload["last_segment_position"] == len(receipts) - 1
        assert payload["first_global_position"] == global_start
        assert payload["last_global_position"] == global_start + len(receipts) - 1
        assert payload["segment_jsonl_byte_count"] == len(raw)
        assert payload["segment_jsonl_sha256"] == hashlib.sha256(raw).hexdigest()
        global_start += len(receipts)
    assert global_start == len(expected)


def test_continuation_binds_predecessor_manifest_tail_global_extent_and_times() -> None:
    items, _ = _corpus((1, 1))
    previous = json.loads(items[0][1].canonical_json_bytes())
    current = json.loads(items[1][1].canonical_json_bytes())
    assert current["previous_segment_manifest_sha256"] == previous["manifest_sha256"]
    assert current["previous_segment_tail_receipt_sha256"] == previous[
        "tail_receipt_sha256"
    ]
    assert current["previous_segment_last_global_position"] == previous[
        "last_global_position"
    ]
    assert current["previous_segment_last_started_at"] == previous["last_started_at"]
    assert current["previous_segment_last_ledger_observed_at"] == previous[
        "last_ledger_observed_at"
    ]
    assert current["first_previous_receipt_sha256"] == (
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256
    )


def test_overlapping_attempts_are_valid_when_monotone_chain_clocks_hold() -> None:
    first = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        attempt_index=0,
        started_at=BASE,
        completed_at=BASE + timedelta(minutes=10),
        retrieved_at=BASE + timedelta(minutes=11),
        observed_at=BASE + timedelta(minutes=12),
    )
    first_raw = first.canonical_json_bytes()
    first_manifest = segment.build_discovery_poll_segment_manifest(
        first_raw, segment_index=0, previous_manifest=None
    )
    second = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        attempt_index=1,
        started_at=BASE + timedelta(minutes=3),
        completed_at=BASE + timedelta(minutes=4),
        retrieved_at=BASE + timedelta(minutes=12),
        observed_at=BASE + timedelta(minutes=13),
    )
    second_raw = second.canonical_json_bytes()
    second_manifest = segment.build_discovery_poll_segment_manifest(
        second_raw, segment_index=1, previous_manifest=first_manifest
    )
    segment.validate_discovery_poll_segment_corpus(
        ((first_raw, first_manifest), (second_raw, second_manifest)),
        expected_tail_manifest=second_manifest,
    )


def test_cross_segment_retrieval_may_regress_for_overlapping_attempts() -> None:
    first = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        attempt_index=0,
        started_at=BASE,
        completed_at=BASE + timedelta(minutes=10),
        retrieved_at=BASE + timedelta(minutes=20),
        observed_at=BASE + timedelta(minutes=30),
    )
    first_raw = first.canonical_json_bytes()
    first_manifest = segment.build_discovery_poll_segment_manifest(
        first_raw, segment_index=0, previous_manifest=None
    )
    second = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        attempt_index=1,
        started_at=BASE + timedelta(minutes=3),
        completed_at=BASE + timedelta(minutes=4),
        retrieved_at=BASE + timedelta(minutes=5),
        observed_at=BASE + timedelta(minutes=31),
    )
    second_raw = second.canonical_json_bytes()
    second_manifest = segment.build_discovery_poll_segment_manifest(
        second_raw, segment_index=1, previous_manifest=first_manifest
    )
    segment.validate_discovery_poll_segment_corpus(
        ((first_raw, first_manifest), (second_raw, second_manifest)),
        expected_tail_manifest=second_manifest,
    )


def test_cross_segment_start_clock_regression_is_rejected() -> None:
    items, _ = _corpus((1,))
    regressed = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        attempt_index=1,
        started_at=BASE - timedelta(seconds=1),
        completed_at=BASE + timedelta(minutes=1),
        retrieved_at=BASE + timedelta(minutes=2),
        observed_at=BASE + timedelta(minutes=3),
    )
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="start clock"):
        segment.build_discovery_poll_segment_manifest(
            regressed.canonical_json_bytes(),
            segment_index=1,
            previous_manifest=items[0][1],
        )


def test_cross_segment_observation_clock_regression_is_rejected() -> None:
    first = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        attempt_index=0,
        completed_at=BASE + timedelta(minutes=1),
        retrieved_at=BASE + timedelta(minutes=2),
        observed_at=BASE + timedelta(minutes=10),
    )
    first_manifest = segment.build_discovery_poll_segment_manifest(
        first.canonical_json_bytes(), segment_index=0, previous_manifest=None
    )
    second = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        attempt_index=1,
        started_at=BASE + timedelta(minutes=3),
        completed_at=BASE + timedelta(minutes=4),
        retrieved_at=BASE + timedelta(minutes=5),
        observed_at=BASE + timedelta(minutes=6),
    )
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="observation clock"):
        segment.build_discovery_poll_segment_manifest(
            second.canonical_json_bytes(),
            segment_index=1,
            previous_manifest=first_manifest,
        )


def test_segment_local_sequence_gap_is_rejected() -> None:
    receipt = _receipt(1, "e" * 64, attempt_index=0)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="poll sequence"):
        segment.build_discovery_poll_segment_manifest(
            receipt.canonical_json_bytes(), segment_index=0, previous_manifest=None
        )


def test_segment_local_receipt_link_mismatch_is_rejected() -> None:
    first = _receipt(
        0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256, attempt_index=0
    )
    second = _receipt(1, "e" * 64, attempt_index=1)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="previous receipt link"):
        segment.build_discovery_poll_segment_manifest(
            first.canonical_json_bytes() + second.canonical_json_bytes(),
            segment_index=0,
            previous_manifest=None,
        )


@pytest.mark.parametrize(
    ("field", "different"),
    [
        ("ledger_id", "other.discovery"),
        ("source_id", "other.events"),
        ("city_id", "other_city"),
        ("source_registration_sha256", "a" * 64),
        ("query_sha256", "b" * 64),
        ("poll_interval_sha256", "c" * 64),
    ],
)
def test_cross_segment_identity_drift_is_rejected(field: str, different: str) -> None:
    items, _ = _corpus((1,))
    receipt = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        attempt_index=1,
        **{field: different},
    )
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="identity drifted"):
        segment.build_discovery_poll_segment_manifest(
            receipt.canonical_json_bytes(),
            segment_index=1,
            previous_manifest=items[0][1],
        )


def test_only_genesis_segment_may_omit_predecessor() -> None:
    receipt = _receipt(
        0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256, attempt_index=0
    )
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="segment zero"):
        segment.build_discovery_poll_segment_manifest(
            receipt.canonical_json_bytes(), segment_index=1, previous_manifest=None
        )


def test_segment_index_gap_is_rejected_by_builder() -> None:
    items, _ = _corpus((1,))
    receipt = _receipt(
        0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256, attempt_index=1
    )
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="index is not contiguous"):
        segment.build_discovery_poll_segment_manifest(
            receipt.canonical_json_bytes(),
            segment_index=2,
            previous_manifest=items[0][1],
        )


def test_empty_segment_and_empty_corpus_are_rejected() -> None:
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="must not be empty"):
        segment.build_discovery_poll_segment_manifest(
            b"", segment_index=0, previous_manifest=None
        )
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="must not be empty"):
        segment.load_unanchored_discovery_poll_segment_corpus(())


def test_manifest_is_factory_issued_immutable_and_canonical() -> None:
    items, _ = _corpus((1,))
    manifest = items[0][1]
    with pytest.raises(TypeError, match="factory-issued"):
        segment.DiscoveryPollSegmentManifest()
    with pytest.raises(AttributeError, match="immutable"):
        manifest._canonical_bytes = b"changed"  # type: ignore[misc]
    assert (
        segment.load_discovery_poll_segment_manifest(
            manifest.canonical_json_bytes()
        ).canonical_json_bytes()
        == manifest.canonical_json_bytes()
    )


def test_manifest_rejects_noncanonical_duplicate_and_bad_self_hash() -> None:
    items, _ = _corpus((1,))
    raw = items[0][1].canonical_json_bytes()
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="LF-terminated|canonical"):
        segment.load_discovery_poll_segment_manifest(raw.replace(b":", b": ", 1))
    duplicate = raw.replace(b'{"city_id":', b'{"city_id":"duplicate","city_id":', 1)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="duplicate JSON key"):
        segment.load_discovery_poll_segment_manifest(duplicate)
    payload = json.loads(raw)
    payload["manifest_sha256"] = "a" * 64
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="self-hash"):
        segment.load_discovery_poll_segment_manifest(_canonical(payload))


def test_segment_byte_mutation_fails_exact_manifest_replay() -> None:
    items, _ = _corpus((2,))
    raw, manifest = items[0]
    with pytest.raises(ledger.DiscoveryPollLedgerError):
        segment.validate_discovery_poll_segment_jsonl(
            raw.replace(b'"row_count":1', b'"row_count":2', 1),
            expected_manifest=manifest,
        )


def test_missing_segment_and_reordered_segment_are_rejected() -> None:
    items, _ = _corpus((1, 1, 1))
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="gap or reorder"):
        segment.validate_discovery_poll_segment_corpus(
            (items[0], items[2]), expected_tail_manifest=items[2][1]
        )
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="gap or reorder"):
        segment.validate_discovery_poll_segment_corpus(
            (items[1], items[0], items[2]), expected_tail_manifest=items[2][1]
        )


def test_suffix_rollback_is_rejected_relative_to_external_tail() -> None:
    items, _ = _corpus((1, 1, 1))
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="external tail"):
        segment.validate_discovery_poll_segment_corpus(
            items[:2], expected_tail_manifest=items[-1][1]
        )


def test_unanchored_coherent_prefix_cannot_detect_suffix_rollback() -> None:
    items, _ = _corpus((1, 1, 1))
    replayed = segment.load_unanchored_discovery_poll_segment_corpus(items[:2])
    assert [receipt.poll_sequence for group in replayed for receipt in group] == [0, 0]


def test_coherent_alternative_branch_fails_retained_tail_anchor() -> None:
    items, _ = _corpus((1, 1, 1))
    alternative_one = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        attempt_index=1,
        raw=b'{"branch":"alt"}\n',
    )
    alternative_one_raw = alternative_one.canonical_json_bytes()
    alternative_one_manifest = segment.build_discovery_poll_segment_manifest(
        alternative_one_raw, segment_index=1, previous_manifest=items[0][1]
    )
    alternative_two = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        attempt_index=2,
        raw=b'{"branch":"alt2"}\n',
    )
    alternative_two_raw = alternative_two.canonical_json_bytes()
    alternative_two_manifest = segment.build_discovery_poll_segment_manifest(
        alternative_two_raw,
        segment_index=2,
        previous_manifest=alternative_one_manifest,
    )
    alternative = (
        items[0],
        (alternative_one_raw, alternative_one_manifest),
        (alternative_two_raw, alternative_two_manifest),
    )
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="external tail"):
        segment.validate_discovery_poll_segment_corpus(
            alternative, expected_tail_manifest=items[-1][1]
        )


def test_re_signed_predecessor_anchor_tamper_is_rejected_by_corpus() -> None:
    items, _ = _corpus((1, 1))
    payload = json.loads(items[1][1].canonical_json_bytes())
    payload["previous_segment_manifest_sha256"] = "a" * 64
    tampered = segment.load_discovery_poll_segment_manifest(_resign_manifest(payload))
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="predecessor anchor"):
        segment.validate_discovery_poll_segment_corpus(
            (items[0], (items[1][0], tampered)), expected_tail_manifest=tampered
        )


def test_duplicate_v01_receipt_across_segments_is_rejected_by_corpus() -> None:
    receipt = _receipt(
        0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256, attempt_index=0
    )
    raw = receipt.canonical_json_bytes()
    first_manifest = segment.build_discovery_poll_segment_manifest(
        raw, segment_index=0, previous_manifest=None
    )
    second_manifest = segment.build_discovery_poll_segment_manifest(
        raw, segment_index=1, previous_manifest=first_manifest
    )
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="receipt replay or fork"):
        segment.validate_discovery_poll_segment_corpus(
            ((raw, first_manifest), (raw, second_manifest)),
            expected_tail_manifest=second_manifest,
        )


def test_status_counts_are_declarative_receipt_summaries() -> None:
    items, _ = _corpus((3,))
    payload = json.loads(items[0][1].canonical_json_bytes())
    assert payload["status_counts"][ledger.DiscoveryPollStatus.SUCCESS_ROWS.value] == 3
    assert sum(payload["status_counts"].values()) == 3


def test_success_zero_is_counted_only_as_its_declared_receipt_status() -> None:
    receipt = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        attempt_index=0,
        raw=b"[]\n",
        status=ledger.DiscoveryPollStatus.SUCCESS_ZERO,
    )
    manifest = segment.build_discovery_poll_segment_manifest(
        receipt.canonical_json_bytes(), segment_index=0, previous_manifest=None
    )
    payload = json.loads(manifest.canonical_json_bytes())
    assert payload["status_counts"][ledger.DiscoveryPollStatus.SUCCESS_ZERO.value] == 1
    assert payload["status_counts"][ledger.DiscoveryPollStatus.SUCCESS_ROWS.value] == 0


def test_corpus_requires_exact_tuple_snapshot_and_exact_pairs() -> None:
    items, _ = _corpus((1,))
    with pytest.raises(TypeError, match="exact tuple"):
        segment.validate_discovery_poll_segment_corpus(
            list(items), expected_tail_manifest=items[0][1]
        )
    with pytest.raises(TypeError, match="exact .* tuple"):
        segment.validate_discovery_poll_segment_corpus(
            (list(items[0]),),  # type: ignore[list-item]
            expected_tail_manifest=items[0][1],
        )


def test_manifest_position_tamper_is_rejected_even_when_re_signed() -> None:
    items, _ = _corpus((2,))
    payload = json.loads(items[0][1].canonical_json_bytes())
    payload["last_segment_position"] = 0
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="line-position"):
        segment.load_discovery_poll_segment_manifest(_resign_manifest(payload))


def test_manifest_global_extent_tamper_is_rejected_even_when_re_signed() -> None:
    items, _ = _corpus((1, 1))
    payload = json.loads(items[1][1].canonical_json_bytes())
    payload["first_global_position"] = 2
    payload["last_global_position"] = 2
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="global extent"):
        segment.load_discovery_poll_segment_manifest(_resign_manifest(payload))
