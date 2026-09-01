from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_discovery_poll_ledger as ledger

BASE = datetime(2026, 9, 1, 0, 0, tzinfo=UTC)
DIGESTS = {name: character * 64 for name, character in {
    "query": "1",
    "interval": "2",
    "schema": "3",
    "parser": "4",
    "clock": "5",
    "failure": "6",
    "registration": "7",
}.items()}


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


def _resign_receipt(value: dict[str, object]) -> bytes:
    body = dict(value)
    body.pop("receipt_sha256", None)
    value = dict(body)
    value["receipt_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(value)


def _receipt(
    sequence: int,
    previous: str,
    *,
    status: ledger.DiscoveryPollStatus = ledger.DiscoveryPollStatus.SUCCESS_ROWS,
    raw: bytes = b'[{"event":"e1"}]\n',
    query_sha256: str = DIGESTS["query"],
    interval_sha256: str = DIGESTS["interval"],
) -> ledger.DiscoveryPollReceipt:
    started = BASE + timedelta(minutes=3 * sequence)
    status_fields: dict[ledger.DiscoveryPollStatus, dict[str, object]] = {
        ledger.DiscoveryPollStatus.SUCCESS_ROWS: {
            "http_status_code": 200,
            "page_count": 1,
            "row_count": 1,
            "pagination_complete": True,
            "schema_conformance": ledger.SchemaConformance.CONFORMS,
            "failure_detail_sha256": None,
        },
        ledger.DiscoveryPollStatus.SUCCESS_ZERO: {
            "http_status_code": 200,
            "page_count": 1,
            "row_count": 0,
            "pagination_complete": True,
            "schema_conformance": ledger.SchemaConformance.CONFORMS,
            "failure_detail_sha256": None,
        },
        ledger.DiscoveryPollStatus.OUTAGE: {
            "http_status_code": None,
            "page_count": 0,
            "row_count": 0,
            "pagination_complete": False,
            "schema_conformance": ledger.SchemaConformance.UNKNOWN,
            "failure_detail_sha256": DIGESTS["failure"],
        },
        ledger.DiscoveryPollStatus.TRUNCATED: {
            "http_status_code": 200,
            "page_count": 1,
            "row_count": 1,
            "pagination_complete": False,
            "schema_conformance": ledger.SchemaConformance.UNKNOWN,
            "failure_detail_sha256": DIGESTS["failure"],
        },
        ledger.DiscoveryPollStatus.SCHEMA_CHANGE: {
            "http_status_code": 200,
            "page_count": 0,
            "row_count": 0,
            "pagination_complete": False,
            "schema_conformance": ledger.SchemaConformance.DRIFT,
            "failure_detail_sha256": DIGESTS["failure"],
        },
        ledger.DiscoveryPollStatus.PARSE_FAILURE: {
            "http_status_code": 200,
            "page_count": 1,
            "row_count": 0,
            "pagination_complete": True,
            "schema_conformance": ledger.SchemaConformance.UNKNOWN,
            "failure_detail_sha256": DIGESTS["failure"],
        },
        ledger.DiscoveryPollStatus.ACCESS_DENIED: {
            "http_status_code": 403,
            "page_count": 0,
            "row_count": 0,
            "pagination_complete": False,
            "schema_conformance": ledger.SchemaConformance.UNKNOWN,
            "failure_detail_sha256": DIGESTS["failure"],
        },
        ledger.DiscoveryPollStatus.REQUEST_REJECTED: {
            "http_status_code": 400,
            "page_count": 0,
            "row_count": 0,
            "pagination_complete": False,
            "schema_conformance": ledger.SchemaConformance.UNKNOWN,
            "failure_detail_sha256": DIGESTS["failure"],
        },
    }
    return ledger.build_discovery_poll_receipt(
        ledger_id="ny511.discovery",
        source_id="ny511.events",
        city_id="new_york_city",
        source_registration_sha256=DIGESTS["registration"],
        poll_sequence=sequence,
        previous_receipt_sha256=previous,
        query_sha256=query_sha256,
        poll_interval_sha256=interval_sha256,
        requested_window_sha256=hashlib.sha256(
            f"requested-window-{sequence}".encode()
        ).hexdigest(),
        started_at=started,
        completed_at=started + timedelta(minutes=1),
        retrieved_at=started + timedelta(minutes=2),
        ledger_observed_at=started + timedelta(minutes=2, seconds=30),
        source_updated_at=started - timedelta(minutes=1),
        status=status,
        raw_response_bytes=raw,
        source_schema_sha256=DIGESTS["schema"],
        parser_sha256=DIGESTS["parser"],
        clock_provenance_sha256=DIGESTS["clock"],
        transport_manifest_sha256=hashlib.sha256(
            f"transport-manifest-{sequence}".encode()
        ).hexdigest(),
        **status_fields[status],
    )


def _chain(count: int = 3) -> tuple[tuple[ledger.DiscoveryPollReceipt, ...], bytes]:
    receipts: list[ledger.DiscoveryPollReceipt] = []
    previous = ledger.GENESIS_PREVIOUS_RECEIPT_SHA256
    for sequence in range(count):
        receipt = _receipt(sequence, previous, raw=f'{{"sequence":{sequence}}}\n'.encode())
        receipts.append(receipt)
        previous = receipt.receipt_sha256
    return tuple(receipts), b"".join(item.canonical_json_bytes() for item in receipts)


@pytest.mark.parametrize("status", tuple(ledger.DiscoveryPollStatus))
def test_all_mutually_exclusive_statuses_have_one_valid_representation(
    status: ledger.DiscoveryPollStatus,
) -> None:
    receipt = _receipt(0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256, status=status)
    replay = ledger.load_discovery_poll_receipt(receipt.canonical_json_bytes())
    assert replay.status is status


@pytest.mark.parametrize(
    ("status", "updates"),
    [
        (ledger.DiscoveryPollStatus.SUCCESS_ROWS, {"row_count": 0}),
        (ledger.DiscoveryPollStatus.SUCCESS_ZERO, {"row_count": 1}),
        (ledger.DiscoveryPollStatus.OUTAGE, {"page_count": 1}),
        (ledger.DiscoveryPollStatus.TRUNCATED, {"pagination_complete": True}),
        (ledger.DiscoveryPollStatus.SCHEMA_CHANGE, {"failure_detail_sha256": None}),
        (ledger.DiscoveryPollStatus.PARSE_FAILURE, {"pagination_complete": False}),
        (ledger.DiscoveryPollStatus.ACCESS_DENIED, {"http_status_code": 500}),
        (ledger.DiscoveryPollStatus.REQUEST_REJECTED, {"http_status_code": 500}),
    ],
)
def test_status_contradictions_are_rejected_after_valid_self_hash(
    status: ledger.DiscoveryPollStatus,
    updates: dict[str, object],
) -> None:
    receipt = _receipt(0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256, status=status)
    value = json.loads(receipt.canonical_json_bytes())
    value.update(updates)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="contradictory"):
        ledger.load_discovery_poll_receipt(_resign_receipt(value))


def test_receipt_is_exact_canonical_self_hashing_and_factory_issued() -> None:
    receipt = _receipt(0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256)
    raw = receipt.canonical_json_bytes()
    value = json.loads(raw)
    body = dict(value)
    observed = body.pop("receipt_sha256")
    assert observed == hashlib.sha256(_canonical(body)).hexdigest()
    assert raw == _canonical(value)
    with pytest.raises(TypeError, match="factory-issued"):
        ledger.DiscoveryPollReceipt()
    with pytest.raises(AttributeError, match="immutable"):
        receipt.extra = "forbidden"  # type: ignore[attr-defined]


def test_raw_response_digest_and_size_bind_exact_bytes() -> None:
    raw = b"exact-local-response\x00\xff"
    receipt = _receipt(0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256, raw=raw)
    assert dict(receipt.raw_response_binding) == {
        "byte_count": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    ledger.validate_discovery_poll_raw_response(receipt, raw)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="differs"):
        ledger.validate_discovery_poll_raw_response(receipt, raw + b"!")


def test_success_zero_accepts_exact_empty_204_body_but_not_empty_200_page_claim() -> None:
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="contradictory"):
        _receipt(
            0,
            ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
            status=ledger.DiscoveryPollStatus.SUCCESS_ZERO,
            raw=b"",
        )
    receipt = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        status=ledger.DiscoveryPollStatus.SUCCESS_ZERO,
        raw=b"[]\n",
    )
    value = json.loads(receipt.canonical_json_bytes())
    value["http_status_code"] = 204
    value["page_count"] = 0
    value["raw_response_byte_count"] = 0
    value["raw_response_sha256"] = hashlib.sha256(b"").hexdigest()
    replay = ledger.load_discovery_poll_receipt(_resign_receipt(value))
    ledger.validate_discovery_poll_raw_response(replay, b"")


def test_noncanonical_duplicate_key_nan_and_wrong_self_hash_are_rejected() -> None:
    receipt = _receipt(0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256)
    value = json.loads(receipt.canonical_json_bytes())
    pretty = (json.dumps(value, indent=2) + "\n").encode()
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="LF-terminated|canonical"):
        ledger.load_discovery_poll_receipt(pretty)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="duplicate JSON key"):
        ledger.load_discovery_poll_receipt(b'{"x":1,"x":2}\n')
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="non-finite"):
        ledger.load_discovery_poll_receipt(b'{"x":NaN}\n')
    value["receipt_sha256"] = "f" * 64
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="self-hash"):
        ledger.load_discovery_poll_receipt(_canonical(value))


def test_genesis_sequence_and_previous_digest_must_agree() -> None:
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="genesis"):
        _receipt(0, "a" * 64)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="genesis"):
        _receipt(1, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256)


def test_acquisition_clocks_are_ordered_and_source_clock_conflict_is_retained() -> None:
    receipt = _receipt(0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256)
    value = json.loads(receipt.canonical_json_bytes())
    value["completed_at"] = "2026-08-31T23:59:59.000000Z"
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="clocks"):
        ledger.load_discovery_poll_receipt(_resign_receipt(value))
    value = json.loads(receipt.canonical_json_bytes())
    value["source_updated_at"] = "2026-09-01T00:03:00.000000Z"
    value["source_clock_relation"] = "AFTER_RETRIEVED"
    conflicted = ledger.load_discovery_poll_receipt(_resign_receipt(value))
    assert conflicted.source_clock_relation is ledger.SourceClockRelation.AFTER_RETRIEVED
    value["source_clock_relation"] = "NOT_AFTER_RETRIEVED"
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="relation"):
        ledger.load_discovery_poll_receipt(_resign_receipt(value))
    value = json.loads(receipt.canonical_json_bytes())
    value["ledger_observed_at"] = "2026-09-01T00:01:30.000000Z"
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="clocks"):
        ledger.load_discovery_poll_receipt(_resign_receipt(value))


def test_receipt_and_ledger_caps_are_checked_before_unbounded_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    receipt = _receipt(0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256)
    monkeypatch.setattr(ledger, "MAX_RECEIPT_CANONICAL_BYTES", 32)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="byte cap"):
        ledger.load_discovery_poll_receipt(receipt.canonical_json_bytes())
    monkeypatch.setattr(ledger, "MAX_LEDGER_JSONL_BYTES", 16)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="byte cap"):
        ledger.load_unanchored_discovery_poll_ledger_jsonl(b"x" * 17)


def test_internal_chain_accepts_exact_contiguous_fixed_identity() -> None:
    receipts, raw = _chain()
    replay = ledger.load_unanchored_discovery_poll_ledger_jsonl(raw)
    assert tuple(item.receipt_sha256 for item in replay) == tuple(
        item.receipt_sha256 for item in receipts
    )


@pytest.mark.parametrize("mutation", ["delete_middle", "reorder", "duplicate"])
def test_internal_chain_rejects_deletion_reordering_and_duplicate_records(mutation: str) -> None:
    receipts, _raw = _chain()
    lines = [item.canonical_json_bytes() for item in receipts]
    if mutation == "delete_middle":
        modified = lines[0] + lines[2]
    elif mutation == "reorder":
        modified = lines[1] + lines[0] + lines[2]
    else:
        modified = lines[0] + lines[1] + lines[1] + lines[2]
    with pytest.raises(ledger.DiscoveryPollLedgerError):
        ledger.load_unanchored_discovery_poll_ledger_jsonl(modified)


def test_chain_rejects_fixed_query_and_interval_digest_drift() -> None:
    first = _receipt(0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256)
    query_drift = _receipt(1, first.receipt_sha256, query_sha256="a" * 64)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="identity drifted"):
        ledger.load_unanchored_discovery_poll_ledger_jsonl(
            first.canonical_json_bytes() + query_drift.canonical_json_bytes()
        )
    interval_drift = _receipt(1, first.receipt_sha256, interval_sha256="b" * 64)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="identity drifted"):
        ledger.load_unanchored_discovery_poll_ledger_jsonl(
            first.canonical_json_bytes() + interval_drift.canonical_json_bytes()
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [("city_id", "other_city"), ("source_registration_sha256", "c" * 64)],
)
def test_chain_rejects_city_or_source_registration_drift(field: str, value: str) -> None:
    first = _receipt(0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256)
    second_value = json.loads(_receipt(1, first.receipt_sha256).canonical_json_bytes())
    second_value[field] = value
    second_raw = _resign_receipt(second_value)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="identity drifted"):
        ledger.load_unanchored_discovery_poll_ledger_jsonl(
            first.canonical_json_bytes() + second_raw
        )


def test_chain_allows_overlapping_attempts_but_rejects_start_clock_regression() -> None:
    receipts, raw = _chain(2)
    second = json.loads(receipts[1].canonical_json_bytes())
    second["started_at"] = "2026-09-01T00:00:30.000000Z"
    overlapping = receipts[0].canonical_json_bytes() + _resign_receipt(second)
    assert ledger.load_unanchored_discovery_poll_ledger_jsonl(overlapping)
    second["started_at"] = "2026-08-31T23:59:59.000000Z"
    regressed = receipts[0].canonical_json_bytes() + _resign_receipt(second)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="start clock"):
        ledger.load_unanchored_discovery_poll_ledger_jsonl(regressed)
    assert ledger.load_unanchored_discovery_poll_ledger_jsonl(raw)


def test_chain_binds_varying_requested_windows_and_rejects_observation_regression() -> None:
    receipts, _raw = _chain(2)
    assert receipts[0].requested_window_sha256 != receipts[1].requested_window_sha256
    delayed_first = json.loads(receipts[0].canonical_json_bytes())
    delayed_first["ledger_observed_at"] = "2026-09-01T00:10:00.000000Z"
    first = ledger.load_discovery_poll_receipt(_resign_receipt(delayed_first))
    second = _receipt(1, first.receipt_sha256)
    modified = first.canonical_json_bytes() + second.canonical_json_bytes()
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="observation clock"):
        ledger.load_unanchored_discovery_poll_ledger_jsonl(modified)


def test_zero_accepted_row_partial_page_is_honestly_truncated() -> None:
    receipt = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        status=ledger.DiscoveryPollStatus.TRUNCATED,
    )
    value = json.loads(receipt.canonical_json_bytes())
    value["row_count"] = 0
    replay = ledger.load_discovery_poll_receipt(_resign_receipt(value))
    assert replay.status is ledger.DiscoveryPollStatus.TRUNCATED
    before_first_complete_page = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        status=ledger.DiscoveryPollStatus.TRUNCATED,
    )
    value = json.loads(before_first_complete_page.canonical_json_bytes())
    value["page_count"] = 0
    value["row_count"] = 0
    value["raw_response_byte_count"] = 0
    value["raw_response_sha256"] = hashlib.sha256(b"").hexdigest()
    replay = ledger.load_discovery_poll_receipt(_resign_receipt(value))
    assert replay.raw_response_binding["byte_count"] == 0


@pytest.mark.parametrize("terminal_status", [401, 403, 400, 404, 422, 500])
def test_later_page_failure_after_progress_is_truncated_regardless_of_terminal_status(
    terminal_status: int,
) -> None:
    receipt = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        status=ledger.DiscoveryPollStatus.TRUNCATED,
    )
    value = json.loads(receipt.canonical_json_bytes())
    value["http_status_code"] = terminal_status
    replay = ledger.load_discovery_poll_receipt(_resign_receipt(value))
    assert replay.status is ledger.DiscoveryPollStatus.TRUNCATED


def test_later_page_schema_drift_after_rows_remains_non_sample_truncated() -> None:
    receipt = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        status=ledger.DiscoveryPollStatus.TRUNCATED,
    )
    value = json.loads(receipt.canonical_json_bytes())
    value["http_status_code"] = 422
    value["schema_conformance"] = "DRIFT"
    replay = ledger.load_discovery_poll_receipt(_resign_receipt(value))
    assert replay.status is ledger.DiscoveryPollStatus.TRUNCATED
    assert replay.schema_conformance is ledger.SchemaConformance.DRIFT


def test_zero_progress_schema_drift_payload_cannot_be_relabelled_truncated() -> None:
    receipt = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        status=ledger.DiscoveryPollStatus.SCHEMA_CHANGE,
    )
    value = json.loads(receipt.canonical_json_bytes())
    value["page_count"] = 0
    schema_change = ledger.load_discovery_poll_receipt(_resign_receipt(value))
    assert schema_change.status is ledger.DiscoveryPollStatus.SCHEMA_CHANGE
    value["status"] = "TRUNCATED"
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="contradictory"):
        ledger.load_discovery_poll_receipt(_resign_receipt(value))


def test_complete_schema_change_cannot_claim_rows_without_a_complete_page() -> None:
    receipt = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        status=ledger.DiscoveryPollStatus.SCHEMA_CHANGE,
    )
    value = json.loads(receipt.canonical_json_bytes())
    value["pagination_complete"] = True
    value["page_count"] = 0
    value["row_count"] = 1
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="contradictory"):
        ledger.load_discovery_poll_receipt(_resign_receipt(value))

    value["row_count"] = 0
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="contradictory"):
        ledger.load_discovery_poll_receipt(_resign_receipt(value))

    value["page_count"] = 1
    assert ledger.load_discovery_poll_receipt(_resign_receipt(value)).status is (
        ledger.DiscoveryPollStatus.SCHEMA_CHANGE
    )

    value["status"] = "TRUNCATED"
    value["pagination_complete"] = False
    value["schema_conformance"] = "UNKNOWN"
    assert ledger.load_discovery_poll_receipt(_resign_receipt(value)).status is (
        ledger.DiscoveryPollStatus.TRUNCATED
    )


@pytest.mark.parametrize(
    "other_status",
    [
        status
        for status in ledger.DiscoveryPollStatus
        if status is not ledger.DiscoveryPollStatus.PARSE_FAILURE
    ],
)
def test_complete_2xx_unknown_parse_failure_cannot_be_relabelled(
    other_status: ledger.DiscoveryPollStatus,
) -> None:
    receipt = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        status=ledger.DiscoveryPollStatus.PARSE_FAILURE,
        raw=b"",
    )
    assert receipt.raw_response_binding == {
        "byte_count": 0,
        "sha256": hashlib.sha256(b"").hexdigest(),
    }
    value = json.loads(receipt.canonical_json_bytes())
    value["status"] = other_status.value
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="contradictory"):
        ledger.load_discovery_poll_receipt(_resign_receipt(value))


@pytest.mark.parametrize(
    "other_status",
    [
        status
        for status in ledger.DiscoveryPollStatus
        if status is not ledger.DiscoveryPollStatus.PARSE_FAILURE
    ],
)
def test_unexpected_empty_204_parse_failure_cannot_be_relabelled(
    other_status: ledger.DiscoveryPollStatus,
) -> None:
    receipt = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        status=ledger.DiscoveryPollStatus.PARSE_FAILURE,
    )
    value = json.loads(receipt.canonical_json_bytes())
    value["http_status_code"] = 204
    value["page_count"] = 0
    value["row_count"] = 0
    value["raw_response_byte_count"] = 0
    value["raw_response_sha256"] = hashlib.sha256(b"").hexdigest()
    replay = ledger.load_discovery_poll_receipt(_resign_receipt(value))
    assert replay.status is ledger.DiscoveryPollStatus.PARSE_FAILURE

    value["status"] = other_status.value
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="contradictory"):
        ledger.load_discovery_poll_receipt(_resign_receipt(value))


def test_empty_2xx_parse_failure_cannot_claim_a_parsed_row() -> None:
    receipt = _receipt(
        0,
        ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        status=ledger.DiscoveryPollStatus.PARSE_FAILURE,
        raw=b"",
    )
    value = json.loads(receipt.canonical_json_bytes())
    value["row_count"] = 1
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="contradictory"):
        ledger.load_discovery_poll_receipt(_resign_receipt(value))


def test_manifest_is_exact_self_hashing_status_accounting_anchor() -> None:
    first = _receipt(0, ledger.GENESIS_PREVIOUS_RECEIPT_SHA256)
    second = _receipt(
        1,
        first.receipt_sha256,
        status=ledger.DiscoveryPollStatus.SUCCESS_ZERO,
        raw=b"[]\n",
    )
    third = _receipt(
        2,
        second.receipt_sha256,
        status=ledger.DiscoveryPollStatus.PARSE_FAILURE,
        raw=b'{"unparsed":"body"}\n',
    )
    raw = (
        first.canonical_json_bytes()
        + second.canonical_json_bytes()
        + third.canonical_json_bytes()
    )
    manifest = ledger.build_discovery_poll_ledger_manifest(raw)
    value = json.loads(manifest.canonical_json_bytes())
    body = dict(value)
    observed = body.pop("manifest_sha256")
    assert observed == hashlib.sha256(_canonical(body)).hexdigest()
    assert value["receipt_count"] == 3
    assert value["tail_receipt_sha256"] == third.receipt_sha256
    assert value["city_id"] == "new_york_city"
    assert value["source_registration_sha256"] == DIGESTS["registration"]
    assert value["first_requested_window_sha256"] == first.requested_window_sha256
    assert value["last_requested_window_sha256"] == third.requested_window_sha256
    assert value["first_transport_manifest_sha256"] == first.transport_manifest_sha256
    assert value["last_transport_manifest_sha256"] == third.transport_manifest_sha256
    assert value["status_counts"]["SUCCESS_ROWS"] == 1
    assert value["status_counts"]["SUCCESS_ZERO"] == 1
    assert value["status_counts"]["PARSE_FAILURE"] == 1
    replay = ledger.validate_discovery_poll_ledger_jsonl(raw, expected_manifest=manifest)
    assert tuple(item.receipt_sha256 for item in replay) == (
        first.receipt_sha256,
        second.receipt_sha256,
        third.receipt_sha256,
    )


def test_anchor_rejects_tail_truncation_and_coherent_fork() -> None:
    receipts, raw = _chain(3)
    manifest = ledger.build_discovery_poll_ledger_manifest(raw)
    shortened = b"".join(item.canonical_json_bytes() for item in receipts[:2])
    assert len(ledger.load_unanchored_discovery_poll_ledger_jsonl(shortened)) == 2
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="external manifest"):
        ledger.validate_discovery_poll_ledger_jsonl(
            shortened, expected_manifest=manifest
        )

    fork = _receipt(1, receipts[0].receipt_sha256, raw=b'{"fork":true}\n')
    fork_raw = receipts[0].canonical_json_bytes() + fork.canonical_json_bytes()
    assert len(ledger.load_unanchored_discovery_poll_ledger_jsonl(fork_raw)) == 2
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="external manifest"):
        ledger.validate_discovery_poll_ledger_jsonl(
            fork_raw, expected_manifest=manifest
        )


def test_manifest_rejects_noncanonical_duplicate_key_nan_and_status_count_drift() -> None:
    _receipts, raw = _chain(1)
    manifest = ledger.build_discovery_poll_ledger_manifest(raw)
    value = json.loads(manifest.canonical_json_bytes())
    pretty = (json.dumps(value, indent=2) + "\n").encode()
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="LF-terminated|canonical"):
        ledger.load_discovery_poll_ledger_manifest(pretty)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="duplicate JSON key"):
        ledger.load_discovery_poll_ledger_manifest(b'{"x":1,"x":2}\n')
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="non-finite"):
        ledger.load_discovery_poll_ledger_manifest(b'{"x":NaN}\n')
    value["status_counts"]["SUCCESS_ROWS"] = 0
    body = dict(value)
    body.pop("manifest_sha256")
    value["manifest_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="do not sum"):
        ledger.load_discovery_poll_ledger_manifest(_canonical(value))


@pytest.mark.parametrize(("field", "value"), [("first_sequence", False), ("last_sequence", False)])
def test_manifest_sequence_extent_rejects_boolean_integer_impersonation(
    field: str, value: bool
) -> None:
    _receipts, raw = _chain(1)
    manifest_value = json.loads(
        ledger.build_discovery_poll_ledger_manifest(raw).canonical_json_bytes()
    )
    manifest_value[field] = value
    body = dict(manifest_value)
    body.pop("manifest_sha256")
    manifest_value["manifest_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    with pytest.raises(TypeError, match="exact integer"):
        ledger.load_discovery_poll_ledger_manifest(_canonical(manifest_value))


def test_empty_ledger_has_explicit_canonical_manifest_and_validates() -> None:
    manifest = ledger.build_discovery_poll_ledger_manifest(b"")
    value = json.loads(manifest.canonical_json_bytes())
    assert value["receipt_count"] == 0
    assert value["genesis_previous_receipt_sha256"] == "0" * 64
    assert value["tail_receipt_sha256"] is None
    assert ledger.validate_discovery_poll_ledger_jsonl(
        b"", expected_manifest=manifest
    ) == ()


def test_receipt_count_cap_rejects_an_otherwise_valid_longer_chain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _receipts, raw = _chain(3)
    monkeypatch.setattr(ledger, "MAX_POLL_RECEIPTS_PER_SEGMENT", 2)
    with pytest.raises(ledger.DiscoveryPollLedgerError, match="segment receipt count"):
        ledger.load_unanchored_discovery_poll_ledger_jsonl(raw)


def test_receipt_cap_is_explicitly_per_segment_not_a_study_limit() -> None:
    assert ledger.MAX_POLL_RECEIPTS == ledger.MAX_POLL_RECEIPTS_PER_SEGMENT
    assert ledger.MAX_POLL_RECEIPTS_PER_SEGMENT == 100_000
    assert "single-segment pilot" in (ledger.__doc__ or "")
