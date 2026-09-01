from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_discovery_poll_ledger as receipt_v01
from cascade_pinn.evaluation import fh1_discovery_poll_ledger_v02 as ledger_v02
from cascade_pinn.evaluation import fh1_discovery_poll_receipt_v02 as receipt_v02
from cascade_pinn.evaluation import fh1_discovery_poll_segment_chain as segment_v02
from cascade_pinn.evaluation import fh1_discovery_poll_segment_chain_v03 as segment_v03

BASE = datetime(2026, 9, 1, 0, 0, tzinfo=UTC)


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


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


def _text(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _resign_receipt(payload: dict[str, object]) -> bytes:
    body = copy.deepcopy(payload)
    body.pop("receipt_sha256", None)
    result = dict(body)
    result["receipt_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def _resign_manifest(payload: dict[str, object]) -> bytes:
    body = copy.deepcopy(payload)
    body.pop("segment_manifest_body_sha256", None)
    result = dict(body)
    result["segment_manifest_body_sha256"] = hashlib.sha256(
        _canonical(body)
    ).hexdigest()
    return _canonical(result)


def _receipt(
    local_sequence: int,
    previous: str,
    *,
    absolute_slot: int,
    status: receipt_v01.DiscoveryPollStatus = (
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    ),
    marker: str = "main",
    identity_updates: dict[str, object] | None = None,
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
    retrieved_at: datetime | None = None,
    observed_at: datetime | None = None,
    prior_2xx_terminal_failure: bool = False,
) -> receipt_v02.DiscoveryPollReceiptV02:
    started = (
        BASE + timedelta(minutes=10 * absolute_slot)
        if started_at is None
        else started_at
    )
    completed = started + timedelta(minutes=1) if completed_at is None else completed_at
    retrieved = completed + timedelta(minutes=1) if retrieved_at is None else retrieved_at
    observed = (
        retrieved + timedelta(seconds=30) if observed_at is None else observed_at
    )
    raw = f'{{"slot":{absolute_slot},"marker":"{marker}"}}\n'.encode()
    fields: dict[receipt_v01.DiscoveryPollStatus, dict[str, object]] = {
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS: {
            "failure_detail_sha256": None,
            "page_count": 1,
            "pagination_complete": True,
            "row_count": 1,
            "schema_conformance": receipt_v01.SchemaConformance.CONFORMS.value,
            "terminal_http_status_code": 200,
        },
        receipt_v01.DiscoveryPollStatus.SUCCESS_ZERO: {
            "failure_detail_sha256": None,
            "page_count": 1,
            "pagination_complete": True,
            "row_count": 0,
            "schema_conformance": receipt_v01.SchemaConformance.CONFORMS.value,
            "terminal_http_status_code": 200,
        },
        receipt_v01.DiscoveryPollStatus.OUTAGE: {
            "failure_detail_sha256": _digest("outage"),
            "page_count": 0,
            "pagination_complete": False,
            "row_count": 0,
            "schema_conformance": receipt_v01.SchemaConformance.UNKNOWN.value,
            "terminal_http_status_code": 500,
        },
        receipt_v01.DiscoveryPollStatus.TRUNCATED: {
            "failure_detail_sha256": _digest("truncated"),
            "page_count": 1,
            "pagination_complete": False,
            "row_count": 1,
            "schema_conformance": receipt_v01.SchemaConformance.UNKNOWN.value,
            "terminal_http_status_code": 200,
        },
        receipt_v01.DiscoveryPollStatus.SCHEMA_CHANGE: {
            "failure_detail_sha256": _digest("schema-change"),
            "page_count": 1,
            "pagination_complete": True,
            "row_count": 1,
            "schema_conformance": receipt_v01.SchemaConformance.DRIFT.value,
            "terminal_http_status_code": 200,
        },
        receipt_v01.DiscoveryPollStatus.PARSE_FAILURE: {
            "failure_detail_sha256": _digest("parse-failure"),
            "page_count": 1,
            "pagination_complete": True,
            "row_count": 0,
            "schema_conformance": receipt_v01.SchemaConformance.UNKNOWN.value,
            "terminal_http_status_code": 200,
        },
        receipt_v01.DiscoveryPollStatus.ACCESS_DENIED: {
            "failure_detail_sha256": _digest("access-denied"),
            "page_count": 0,
            "pagination_complete": False,
            "row_count": 0,
            "schema_conformance": receipt_v01.SchemaConformance.UNKNOWN.value,
            "terminal_http_status_code": 403,
        },
        receipt_v01.DiscoveryPollStatus.REQUEST_REJECTED: {
            "failure_detail_sha256": _digest("request-rejected"),
            "page_count": 0,
            "pagination_complete": False,
            "row_count": 0,
            "schema_conformance": receipt_v01.SchemaConformance.UNKNOWN.value,
            "terminal_http_status_code": 400,
        },
    }
    prior_2xx = False
    if prior_2xx_terminal_failure:
        assert status is receipt_v01.DiscoveryPollStatus.TRUNCATED
        fields[status] = {
            "failure_detail_sha256": _digest("prior-2xx-then-500"),
            "page_count": 0,
            "pagination_complete": False,
            "row_count": 0,
            "schema_conformance": receipt_v01.SchemaConformance.UNKNOWN.value,
            "terminal_http_status_code": 500,
        }
        prior_2xx = True
        raw = b""
    body: dict[str, object] = {
        "city_id": "example_city",
        "clock_provenance_sha256": _digest("clock"),
        "completed_at": _text(completed),
        "ledger_id": "example.discovery",
        "ledger_observed_at": _text(observed),
        "parser_sha256": _digest("parser"),
        "poll_interval_sha256": _digest("cadence"),
        "poll_sequence": local_sequence,
        "previous_receipt_sha256": previous,
        "prior_http_2xx_exchange_observed": prior_2xx,
        "query_sha256": _digest("query"),
        "requested_window_sha256": _digest(
            f"window-{absolute_slot}-{marker}"
        ),
        "raw_response_byte_count": len(raw),
        "raw_response_sha256": hashlib.sha256(raw).hexdigest(),
        "receipt_sha256": "0" * 64,
        "retrieved_at": _text(retrieved),
        "schema_version": receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION,
        "source_clock_relation": (
            receipt_v01.SourceClockRelation.NOT_AFTER_RETRIEVED.value
        ),
        "source_id": "example.events",
        "source_registration_sha256": _digest("registration"),
        "source_schema_sha256": _digest("source-schema"),
        "source_updated_at": _text(started - timedelta(minutes=1)),
        "started_at": _text(started),
        "status": status.value,
        "terminal_exchange_outcome": (
            receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE.value
        ),
        "transport_manifest_sha256": _digest(
            f"transport-{absolute_slot}-{marker}"
        ),
        **fields[status],
    }
    if identity_updates:
        body.update(identity_updates)
    return receipt_v02.load_discovery_poll_receipt_v02(_resign_receipt(body))


def _segment(
    absolute_start: int,
    count: int,
    *,
    statuses: tuple[receipt_v01.DiscoveryPollStatus, ...] | None = None,
    marker: str = "main",
    identity_updates: dict[str, object] | None = None,
    clock_overrides: dict[int, dict[str, datetime]] | None = None,
    prior_failure_local: int | None = None,
) -> tuple[tuple[receipt_v02.DiscoveryPollReceiptV02, ...], bytes]:
    chosen = statuses or tuple(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS for _ in range(count)
    )
    assert len(chosen) == count
    receipts: list[receipt_v02.DiscoveryPollReceiptV02] = []
    previous = ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256
    for local_sequence, status in enumerate(chosen):
        clock_values = (clock_overrides or {}).get(local_sequence, {})
        receipt = _receipt(
            local_sequence,
            previous,
            absolute_slot=absolute_start + local_sequence,
            status=status,
            marker=marker,
            identity_updates=identity_updates,
            prior_2xx_terminal_failure=(prior_failure_local == local_sequence),
            **clock_values,
        )
        receipts.append(receipt)
        previous = receipt.receipt_sha256
    return tuple(receipts), b"".join(
        item.canonical_json_bytes() for item in receipts
    )


def _corpus(
    counts: tuple[int, ...] = (2, 2, 1),
    *,
    marker: str = "main",
) -> tuple[
    tuple[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03], ...],
    tuple[tuple[receipt_v02.DiscoveryPollReceiptV02, ...], ...],
]:
    items: list[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03]] = []
    all_receipts: list[tuple[receipt_v02.DiscoveryPollReceiptV02, ...]] = []
    previous: segment_v03.DiscoveryPollSegmentManifestV03 | None = None
    absolute_start = 0
    for index, count in enumerate(counts):
        receipts, raw = _segment(absolute_start, count, marker=marker)
        manifest = segment_v03.build_discovery_poll_segment_manifest_v03(
            raw, segment_index=index, previous_manifest=previous
        )
        items.append((raw, manifest))
        all_receipts.append(receipts)
        previous = manifest
        absolute_start += count
    return tuple(items), tuple(all_receipts)


def _v01_receipt() -> receipt_v01.DiscoveryPollReceipt:
    return receipt_v01.build_discovery_poll_receipt(
        ledger_id="example.discovery",
        source_id="example.events",
        city_id="example_city",
        source_registration_sha256=_digest("registration"),
        poll_sequence=0,
        previous_receipt_sha256=receipt_v01.GENESIS_PREVIOUS_RECEIPT_SHA256,
        query_sha256=_digest("query"),
        poll_interval_sha256=_digest("cadence"),
        requested_window_sha256=_digest("v01-window"),
        started_at=BASE,
        completed_at=BASE + timedelta(minutes=1),
        retrieved_at=BASE + timedelta(minutes=2),
        ledger_observed_at=BASE + timedelta(minutes=2, seconds=30),
        source_updated_at=BASE - timedelta(minutes=1),
        status=receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS,
        http_status_code=200,
        page_count=1,
        row_count=1,
        pagination_complete=True,
        raw_response_bytes=b'{"v01":true}\n',
        source_schema_sha256=_digest("source-schema"),
        schema_conformance=receipt_v01.SchemaConformance.CONFORMS,
        parser_sha256=_digest("parser"),
        clock_provenance_sha256=_digest("clock"),
        transport_manifest_sha256=_digest("v01-transport"),
        failure_detail_sha256=None,
    )


def test_three_segment_221_round_trip_has_local_genesis_and_global_extent() -> None:
    corpus, expected = _corpus((2, 2, 1))
    replayed = segment_v03.validate_discovery_poll_segment_corpus_v03(
        corpus, expected_tail_manifest=corpus[-1][1]
    )
    assert tuple(len(group) for group in replayed) == (2, 2, 1)
    assert tuple(len(group) for group in expected) == (2, 2, 1)
    assert [
        (manifest.first_global_position, manifest.last_global_position)
        for _, manifest in corpus
    ] == [(0, 1), (2, 3), (4, 4)]
    for raw, manifest in corpus:
        receipts = ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(raw)
        assert [item.poll_sequence for item in receipts] == list(
            range(len(receipts))
        )
        assert receipts[0].previous_receipt_sha256 == (
            ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256
        )
        assert manifest.receipt_schema_version == (
            receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION
        )


def test_manifest_has_exact_40_fields_and_separates_body_from_file_digest() -> None:
    corpus, _ = _corpus((1, 1))
    first = corpus[0][1]
    second_payload = json.loads(corpus[1][1].canonical_json_bytes())
    assert len(second_payload) == 40
    assert first.canonical_file_sha256 == hashlib.sha256(
        first.canonical_json_bytes()
    ).hexdigest()
    assert first.canonical_file_sha256 != first.segment_manifest_body_sha256
    assert second_payload["previous_segment_manifest_file_sha256"] == (
        first.canonical_file_sha256
    )
    assert second_payload["previous_segment_manifest_file_sha256"] != (
        first.segment_manifest_body_sha256
    )


def test_prior_2xx_then_terminal_500_truncated_is_preserved_across_segments() -> None:
    _, raw0 = _segment(0, 1)
    manifest0 = segment_v03.build_discovery_poll_segment_manifest_v03(
        raw0, segment_index=0, previous_manifest=None
    )
    receipts1, raw1 = _segment(
        1,
        1,
        statuses=(receipt_v01.DiscoveryPollStatus.TRUNCATED,),
        prior_failure_local=0,
    )
    manifest1 = segment_v03.build_discovery_poll_segment_manifest_v03(
        raw1, segment_index=1, previous_manifest=manifest0
    )
    corpus = ((raw0, manifest0), (raw1, manifest1))
    replayed = segment_v03.validate_discovery_poll_segment_corpus_v03(
        corpus, expected_tail_manifest=manifest1
    )
    assert replayed[1][0].prior_http_2xx_exchange_observed is True
    assert replayed[1][0].terminal_http_status_code == 500
    assert replayed[1][0].status is receipt_v01.DiscoveryPollStatus.TRUNCATED
    assert receipts1[0].page_count == 0
    assert manifest1.status_counts["TRUNCATED"] == 1


def test_all_eight_statuses_are_counted_exactly() -> None:
    statuses = tuple(receipt_v01.DiscoveryPollStatus)
    _, raw = _segment(0, len(statuses), statuses=statuses)
    manifest = segment_v03.build_discovery_poll_segment_manifest_v03(
        raw, segment_index=0, previous_manifest=None
    )
    assert set(manifest.status_counts) == {status.value for status in statuses}
    assert all(value == 1 for value in manifest.status_counts.values())
    with pytest.raises(TypeError):
        manifest.status_counts["SUCCESS_ROWS"] = 2  # type: ignore[index]


def test_empty_segment_and_empty_corpus_are_rejected() -> None:
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            b"", segment_index=0, previous_manifest=None
        )
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(())


@pytest.mark.parametrize(
    ("field", "different"),
    (
        ("ledger_id", "different.ledger"),
        ("source_id", "different.events"),
        ("city_id", "different_city"),
        ("source_registration_sha256", _digest("different-registration")),
        ("query_sha256", _digest("different-query")),
        ("poll_interval_sha256", _digest("different-cadence")),
    ),
)
def test_all_six_identity_fields_are_fixed_across_segments(
    field: str, different: str
) -> None:
    _, raw0 = _segment(0, 1)
    manifest0 = segment_v03.build_discovery_poll_segment_manifest_v03(
        raw0, segment_index=0, previous_manifest=None
    )
    _, raw1 = _segment(1, 1, identity_updates={field: different})
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            raw1, segment_index=1, previous_manifest=manifest0
        )


def test_cross_segment_start_regression_is_rejected() -> None:
    _, raw0 = _segment(2, 1)
    manifest0 = segment_v03.build_discovery_poll_segment_manifest_v03(
        raw0, segment_index=0, previous_manifest=None
    )
    _, raw1 = _segment(1, 1)
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            raw1, segment_index=1, previous_manifest=manifest0
        )


def test_cross_segment_observation_regression_is_rejected() -> None:
    previous_started = BASE
    _, raw0 = _segment(
        0,
        1,
        clock_overrides={
            0: {
                "started_at": previous_started,
                "completed_at": previous_started + timedelta(minutes=1),
                "retrieved_at": previous_started + timedelta(minutes=2),
                "observed_at": previous_started + timedelta(minutes=20),
            }
        },
    )
    manifest0 = segment_v03.build_discovery_poll_segment_manifest_v03(
        raw0, segment_index=0, previous_manifest=None
    )
    _, raw1 = _segment(1, 1)
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            raw1, segment_index=1, previous_manifest=manifest0
        )


def test_cross_segment_completion_and_retrieval_may_regress_under_overlap() -> None:
    _, raw0 = _segment(
        0,
        1,
        clock_overrides={
            0: {
                "started_at": BASE,
                "completed_at": BASE + timedelta(minutes=30),
                "retrieved_at": BASE + timedelta(minutes=31),
                "observed_at": BASE + timedelta(minutes=40),
            }
        },
    )
    manifest0 = segment_v03.build_discovery_poll_segment_manifest_v03(
        raw0, segment_index=0, previous_manifest=None
    )
    _, raw1 = _segment(
        1,
        1,
        clock_overrides={
            0: {
                "started_at": BASE + timedelta(minutes=10),
                "completed_at": BASE + timedelta(minutes=11),
                "retrieved_at": BASE + timedelta(minutes=12),
                "observed_at": BASE + timedelta(minutes=41),
            }
        },
    )
    manifest1 = segment_v03.build_discovery_poll_segment_manifest_v03(
        raw1, segment_index=1, previous_manifest=manifest0
    )
    payload0 = json.loads(manifest0.canonical_json_bytes())
    payload1 = json.loads(manifest1.canonical_json_bytes())
    assert payload1["first_completed_at"] < payload0["last_completed_at"]
    assert payload1["first_retrieved_at"] < payload0["last_retrieved_at"]
    assert segment_v03.validate_discovery_poll_segment_corpus_v03(
        ((raw0, manifest0), (raw1, manifest1)),
        expected_tail_manifest=manifest1,
    )


def test_segment_bytes_are_bound_exactly() -> None:
    corpus, _ = _corpus((2,))
    raw, manifest = corpus[0]
    mutated = raw.replace(b"example.events", b"example.eventt", 1)
    assert len(mutated) == len(raw)
    assert mutated != raw
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.validate_discovery_poll_segment_v03_jsonl(
            mutated, expected_manifest=manifest
        )


def test_missing_reordered_and_suffix_rollback_fail_exact_tail_validation() -> None:
    corpus, _ = _corpus((1, 1, 1))
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
            (corpus[0], corpus[2])
        )
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
            (corpus[1], corpus[0], corpus[2])
        )
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.validate_discovery_poll_segment_corpus_v03(
            corpus[:2], expected_tail_manifest=corpus[-1][1]
        )
    assert segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
        corpus[:2]
    )


def test_coherent_alternative_branch_fails_retained_tail_anchor() -> None:
    corpus, _ = _corpus((1, 1))
    _, alternative_raw = _segment(1, 1, marker="alternative")
    alternative_manifest = segment_v03.build_discovery_poll_segment_manifest_v03(
        alternative_raw,
        segment_index=1,
        previous_manifest=corpus[0][1],
    )
    alternative = (corpus[0], (alternative_raw, alternative_manifest))
    assert segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
        alternative
    )
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.validate_discovery_poll_segment_corpus_v03(
            alternative, expected_tail_manifest=corpus[-1][1]
        )


def test_body_hash_cannot_replace_predecessor_full_file_hash() -> None:
    corpus, _ = _corpus((1, 1))
    payload = json.loads(corpus[1][1].canonical_json_bytes())
    payload["previous_segment_manifest_file_sha256"] = corpus[0][
        1
    ].segment_manifest_body_sha256
    forged = segment_v03.load_discovery_poll_segment_manifest_v03(
        _resign_manifest(payload)
    )
    # A single manifest cannot prove its predecessor file.  Ordered corpus
    # replay supplies that missing comparison and rejects the digest-domain mix.
    assert segment_v03.validate_discovery_poll_segment_v03_jsonl(
        corpus[1][0], expected_manifest=forged
    )
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
            (corpus[0], (corpus[1][0], forged))
        )


def test_arbitrary_resigned_predecessor_file_digest_fails_only_with_predecessor() -> None:
    corpus, _ = _corpus((1, 1))
    payload = json.loads(corpus[1][1].canonical_json_bytes())
    payload["previous_segment_manifest_file_sha256"] = _digest(
        "coherent-but-wrong-predecessor-file"
    )
    forged = segment_v03.load_discovery_poll_segment_manifest_v03(
        _resign_manifest(payload)
    )
    assert segment_v03.validate_discovery_poll_segment_v03_jsonl(
        corpus[1][0], expected_manifest=forged
    )
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
            (corpus[0], (corpus[1][0], forged))
        )


def test_resigned_global_extent_still_fails_actual_predecessor_extent() -> None:
    corpus, _ = _corpus((1, 1))
    payload = json.loads(corpus[1][1].canonical_json_bytes())
    payload["previous_segment_last_global_position"] = 5
    payload["first_global_position"] = 6
    payload["last_global_position"] = 6
    forged = segment_v03.load_discovery_poll_segment_manifest_v03(
        _resign_manifest(payload)
    )
    assert segment_v03.validate_discovery_poll_segment_v03_jsonl(
        corpus[1][0], expected_manifest=forged
    )
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
            (corpus[0], (corpus[1][0], forged))
        )


@pytest.mark.parametrize(
    "field",
    (
        "previous_segment_tail_receipt_sha256",
        "previous_segment_last_started_at",
        "previous_segment_last_completed_at",
        "previous_segment_last_retrieved_at",
        "previous_segment_last_ledger_observed_at",
    ),
)
def test_resigned_predecessor_anchor_tamper_is_rejected_by_corpus(
    field: str,
) -> None:
    corpus, _ = _corpus((1, 1))
    payload = json.loads(corpus[1][1].canonical_json_bytes())
    payload[field] = (
        _digest(f"tampered-{field}")
        if field.endswith("sha256")
        else _text(BASE + timedelta(days=1))
    )
    if field == "previous_segment_last_started_at":
        payload["first_started_at"] = payload[field]
        payload["first_completed_at"] = _text(BASE + timedelta(days=1, minutes=1))
        payload["first_retrieved_at"] = _text(BASE + timedelta(days=1, minutes=2))
        payload["first_ledger_observed_at"] = _text(
            BASE + timedelta(days=1, minutes=3)
        )
    with pytest.raises((segment_v03.DiscoveryPollSegmentChainV03Error, TypeError)):
        forged = segment_v03.load_discovery_poll_segment_manifest_v03(
            _resign_manifest(payload)
        )
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
            (corpus[0], (corpus[1][0], forged))
        )


def test_v01_receipt_and_mixed_receipt_segment_are_rejected() -> None:
    foreign = _v01_receipt().canonical_json_bytes()
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            foreign, segment_index=0, previous_manifest=None
        )
    _, v02_raw = _segment(0, 1)
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            v02_raw + foreign, segment_index=0, previous_manifest=None
        )


def test_old_manifest_object_and_bytes_are_rejected() -> None:
    foreign_raw = _v01_receipt().canonical_json_bytes()
    old_manifest = segment_v02.build_discovery_poll_segment_manifest(
        foreign_raw, segment_index=0, previous_manifest=None
    )
    with pytest.raises(TypeError):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            _segment(1, 1)[1],
            segment_index=1,
            previous_manifest=old_manifest,  # type: ignore[arg-type]
        )
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_discovery_poll_segment_manifest_v03(
            old_manifest.canonical_json_bytes()
        )


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("schema_version", "FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.2"),
        ("receipt_schema_version", "FH1-DISCOVERY-POLL-RECEIPT-v0.1"),
    ),
)
def test_foreign_schema_versions_are_rejected(field: str, value: str) -> None:
    corpus, _ = _corpus((1,))
    payload = json.loads(corpus[0][1].canonical_json_bytes())
    payload[field] = value
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_discovery_poll_segment_manifest_v03(
            _resign_manifest(payload)
        )


def test_old_manifest_hash_field_cannot_replace_v03_body_hash_field() -> None:
    corpus, _ = _corpus((1,))
    payload = json.loads(corpus[0][1].canonical_json_bytes())
    payload["manifest_sha256"] = payload.pop("segment_manifest_body_sha256")
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_discovery_poll_segment_manifest_v03(_canonical(payload))


def test_manifest_is_factory_issued_immutable_and_canonical() -> None:
    corpus, _ = _corpus((1,))
    manifest = corpus[0][1]
    with pytest.raises(TypeError):
        segment_v03.DiscoveryPollSegmentManifestV03()
    with pytest.raises(AttributeError):
        manifest.extra = "forbidden"  # type: ignore[attr-defined]
    assert segment_v03.load_discovery_poll_segment_manifest_v03(
        manifest.canonical_json_bytes()
    ).canonical_json_bytes() == manifest.canonical_json_bytes()


def test_manifest_rejects_noncanonical_duplicate_and_bad_body_hash() -> None:
    corpus, _ = _corpus((1,))
    raw = corpus[0][1].canonical_json_bytes()
    payload = json.loads(raw)
    pretty = json.dumps(payload, indent=2).encode() + b"\n"
    duplicate = b'{"city_id":"duplicate",' + raw[1:]
    bad = dict(payload)
    bad["segment_manifest_body_sha256"] = "f" * 64
    for candidate in (pretty, duplicate, _canonical(bad), raw.rstrip(b"\n")):
        with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
            segment_v03.load_discovery_poll_segment_manifest_v03(candidate)
    payload["segment_manifest_body_sha256"] = corpus[0][1].canonical_file_sha256
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_discovery_poll_segment_manifest_v03(_canonical(payload))


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("segment_index", True),
        ("receipt_count", True),
        ("segment_jsonl_byte_count", True),
        ("first_segment_position", True),
        ("last_global_position", True),
        ("receipt_count", 0),
        ("segment_jsonl_byte_count", 0),
        ("first_global_position", -1),
        ("segment_index", segment_v03.MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS),
        ("last_global_position", (1 << 63)),
        ("receipt_count", ledger_v02.MAX_POLL_RECEIPTS_PER_SEGMENT + 1),
        ("segment_jsonl_byte_count", ledger_v02.MAX_LEDGER_V02_JSONL_BYTES + 1),
    ),
)
def test_manifest_rejects_bool_and_out_of_bound_integers(
    field: str, value: object
) -> None:
    corpus, _ = _corpus((1,))
    payload = json.loads(corpus[0][1].canonical_json_bytes())
    payload[field] = value
    with pytest.raises((TypeError, segment_v03.DiscoveryPollSegmentChainV03Error)):
        segment_v03.load_discovery_poll_segment_manifest_v03(
            _resign_manifest(payload)
        )


def test_status_count_bool_and_wrong_total_are_rejected() -> None:
    corpus, _ = _corpus((1,))
    for replacement in (True, 2):
        payload = json.loads(corpus[0][1].canonical_json_bytes())
        payload["status_counts"]["SUCCESS_ROWS"] = replacement
        with pytest.raises((TypeError, segment_v03.DiscoveryPollSegmentChainV03Error)):
            segment_v03.load_discovery_poll_segment_manifest_v03(
                _resign_manifest(payload)
            )


def test_exact_container_and_byte_types_are_required() -> None:
    corpus, _ = _corpus((1,))
    raw, manifest = corpus[0]
    with pytest.raises(TypeError):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            bytearray(raw), segment_index=0, previous_manifest=None  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError):
        segment_v03.load_discovery_poll_segment_manifest_v03(
            bytearray(manifest.canonical_json_bytes())  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(list(corpus))
    with pytest.raises(TypeError):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03((list(corpus[0]),))


def test_manifest_canonicalization_recursion_is_normalized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpus, _ = _corpus((1,))
    raw = corpus[0][1].canonical_json_bytes()

    def _recursive_failure(*_args: object, **_kwargs: object) -> str:
        raise RecursionError("synthetic recursion")

    monkeypatch.setattr(segment_v03.json, "dumps", _recursive_failure)
    with pytest.raises(
        segment_v03.DiscoveryPollSegmentChainV03Error,
        match="not finite JSON",
    ):
        segment_v03.load_discovery_poll_segment_manifest_v03(raw)


def test_builder_requires_genesis_and_contiguous_segment_indexes() -> None:
    _, raw = _segment(0, 1)
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            raw, segment_index=1, previous_manifest=None
        )
    manifest0 = segment_v03.build_discovery_poll_segment_manifest_v03(
        raw, segment_index=0, previous_manifest=None
    )
    _, raw1 = _segment(1, 1)
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            raw1, segment_index=2, previous_manifest=manifest0
        )
    with pytest.raises(TypeError):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            raw, segment_index=True, previous_manifest=None
        )


def test_duplicate_receipt_replay_across_segments_is_rejected() -> None:
    _, raw = _segment(0, 1)
    manifest0 = segment_v03.build_discovery_poll_segment_manifest_v03(
        raw, segment_index=0, previous_manifest=None
    )
    manifest1 = segment_v03.build_discovery_poll_segment_manifest_v03(
        raw, segment_index=1, previous_manifest=manifest0
    )
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(
            ((raw, manifest0), (raw, manifest1))
        )


def test_corpus_caps_are_enforced_without_large_allocations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpus, _ = _corpus((1, 1))
    exact_bytes = sum(len(raw) for raw, _manifest in corpus)
    monkeypatch.setattr(segment_v03, "MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS", 2)
    monkeypatch.setattr(segment_v03, "MAX_DISCOVERY_POLL_CORPUS_RECEIPTS", 2)
    monkeypatch.setattr(
        segment_v03, "MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES", exact_bytes
    )
    assert segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(corpus)
    monkeypatch.setattr(segment_v03, "MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS", 1)
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(corpus)
    monkeypatch.setattr(segment_v03, "MAX_DISCOVERY_POLL_SEGMENTS_PER_CORPUS", 10)
    monkeypatch.setattr(segment_v03, "MAX_DISCOVERY_POLL_CORPUS_RECEIPTS", 1)
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(corpus)
    monkeypatch.setattr(segment_v03, "MAX_DISCOVERY_POLL_CORPUS_RECEIPTS", 10)
    monkeypatch.setattr(
        segment_v03,
        "MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES",
        len(corpus[0][0]) + len(corpus[1][0]) - 1,
    )
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03(corpus)


def test_global_position_exhaustion_is_rejected_by_next_builder() -> None:
    corpus, _ = _corpus((1, 1))
    payload = json.loads(corpus[1][1].canonical_json_bytes())
    maximum = segment_v03.MAX_DISCOVERY_POLL_GLOBAL_POSITION
    payload["previous_segment_last_global_position"] = maximum - 1
    payload["first_global_position"] = maximum
    payload["last_global_position"] = maximum
    exhausted = segment_v03.load_discovery_poll_segment_manifest_v03(
        _resign_manifest(payload)
    )
    _, raw2 = _segment(2, 1)
    with pytest.raises(segment_v03.DiscoveryPollSegmentChainV03Error):
        segment_v03.build_discovery_poll_segment_manifest_v03(
            raw2, segment_index=2, previous_manifest=exhausted
        )
