from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_discovery_poll_ledger as receipt_v01
from cascade_pinn.evaluation import fh1_discovery_poll_ledger_v02 as ledger_v02
from cascade_pinn.evaluation import fh1_discovery_poll_receipt_v02 as receipt_v02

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
    body.pop("manifest_sha256", None)
    result = dict(body)
    result["manifest_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def _receipt(
    sequence: int,
    previous: str,
    *,
    status: receipt_v01.DiscoveryPollStatus = receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS,
    marker: str = "main",
    identity_updates: dict[str, object] | None = None,
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
    retrieved_at: datetime | None = None,
    observed_at: datetime | None = None,
) -> receipt_v02.DiscoveryPollReceiptV02:
    started = BASE + timedelta(minutes=3 * sequence) if started_at is None else started_at
    completed = started + timedelta(minutes=1) if completed_at is None else completed_at
    retrieved = completed + timedelta(minutes=1) if retrieved_at is None else retrieved_at
    observed = (
        retrieved + timedelta(seconds=30) if observed_at is None else observed_at
    )
    raw = f'{{"sequence":{sequence},"marker":"{marker}"}}\n'.encode()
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
    body: dict[str, object] = {
        "city_id": "example_city",
        "clock_provenance_sha256": _digest("clock"),
        "completed_at": _text(completed),
        "ledger_id": "example.discovery",
        "ledger_observed_at": _text(observed),
        "parser_sha256": _digest("parser"),
        "poll_interval_sha256": _digest("cadence"),
        "poll_sequence": sequence,
        "previous_receipt_sha256": previous,
        "prior_http_2xx_exchange_observed": False,
        "query_sha256": _digest("query"),
        "requested_window_sha256": _digest(f"window-{sequence}-{marker}"),
        "raw_response_byte_count": len(raw),
        "raw_response_sha256": hashlib.sha256(raw).hexdigest(),
        "receipt_sha256": "0" * 64,
        "retrieved_at": _text(retrieved),
        "schema_version": receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION,
        "source_clock_relation": receipt_v01.SourceClockRelation.NOT_AFTER_RETRIEVED.value,
        "source_id": "example.events",
        "source_registration_sha256": _digest("registration"),
        "source_schema_sha256": _digest("source-schema"),
        "source_updated_at": _text(started - timedelta(minutes=1)),
        "started_at": _text(started),
        "status": status.value,
        "terminal_exchange_outcome": receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE.value,
        "transport_manifest_sha256": _digest(f"transport-{sequence}-{marker}"),
        **fields[status],
    }
    if identity_updates:
        body.update(identity_updates)
    return receipt_v02.load_discovery_poll_receipt_v02(_resign_receipt(body))


def _chain(
    count: int = 3,
    *,
    statuses: tuple[receipt_v01.DiscoveryPollStatus, ...] | None = None,
    marker: str = "main",
) -> tuple[tuple[receipt_v02.DiscoveryPollReceiptV02, ...], bytes]:
    statuses = statuses or tuple(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS for _ in range(count)
    )
    assert len(statuses) == count
    receipts: list[receipt_v02.DiscoveryPollReceiptV02] = []
    previous = ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256
    for sequence, status in enumerate(statuses):
        receipt = _receipt(
            sequence,
            previous,
            status=status,
            marker=marker,
        )
        receipts.append(receipt)
        previous = receipt.receipt_sha256
    return tuple(receipts), b"".join(item.canonical_json_bytes() for item in receipts)


def _v01_receipt(
    *, sequence: int = 0, previous: str = receipt_v01.GENESIS_PREVIOUS_RECEIPT_SHA256
) -> receipt_v01.DiscoveryPollReceipt:
    started = BASE + timedelta(minutes=3 * sequence)
    return receipt_v01.build_discovery_poll_receipt(
        ledger_id="example.discovery",
        source_id="example.events",
        city_id="example_city",
        source_registration_sha256=_digest("registration"),
        poll_sequence=sequence,
        previous_receipt_sha256=previous,
        query_sha256=_digest("query"),
        poll_interval_sha256=_digest("cadence"),
        requested_window_sha256=_digest(f"v01-window-{sequence}"),
        started_at=started,
        completed_at=started + timedelta(minutes=1),
        retrieved_at=started + timedelta(minutes=2),
        ledger_observed_at=started + timedelta(minutes=2, seconds=30),
        source_updated_at=started - timedelta(minutes=1),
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
        transport_manifest_sha256=_digest(f"v01-transport-{sequence}"),
        failure_detail_sha256=None,
    )


def test_empty_manifest_explicitly_binds_v02_receipt_schema() -> None:
    manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(b"")
    payload = json.loads(manifest.canonical_json_bytes())
    assert manifest.receipt_count == 0
    assert manifest.tail_receipt_sha256 is None
    assert manifest.receipt_schema_version == (
        receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION
    )
    assert payload["receipt_schema_version"].endswith("v0.2")
    assert payload["ledger_jsonl_byte_count"] == 0
    assert payload["ledger_jsonl_sha256"] == hashlib.sha256(b"").hexdigest()
    assert all(value == 0 for value in payload["status_counts"].values())
    assert ledger_v02.validate_discovery_poll_ledger_v02_jsonl(
        b"", expected_manifest=manifest
    ) == ()


def test_homogeneous_segment_round_trip_binds_local_extent_identity_and_tail() -> None:
    receipts, raw = _chain(3)
    replayed = ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(raw)
    assert tuple(item.receipt_sha256 for item in replayed) == tuple(
        item.receipt_sha256 for item in receipts
    )
    manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(raw)
    payload = json.loads(manifest.canonical_json_bytes())
    assert payload["first_sequence"] == 0
    assert payload["last_sequence"] == 2
    assert payload["receipt_count"] == 3
    assert payload["ledger_jsonl_byte_count"] == len(raw)
    assert payload["ledger_jsonl_sha256"] == hashlib.sha256(raw).hexdigest()
    assert payload["genesis_receipt_sha256"] == receipts[0].receipt_sha256
    assert payload["tail_receipt_sha256"] == receipts[-1].receipt_sha256
    assert payload["ledger_id"] == "example.discovery"
    anchored = ledger_v02.validate_discovery_poll_ledger_v02_jsonl(
        raw, expected_manifest=manifest
    )
    assert tuple(item.receipt_sha256 for item in anchored) == tuple(
        item.receipt_sha256 for item in replayed
    )


def test_status_counts_are_exact_declarative_summaries_for_all_eight_states() -> None:
    statuses = tuple(receipt_v01.DiscoveryPollStatus)
    _receipts, raw = _chain(len(statuses), statuses=statuses)
    manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(raw)
    assert manifest.receipt_count == len(statuses)
    assert manifest.status_counts == {status.value: 1 for status in statuses}


@pytest.mark.parametrize(
    ("field", "different"),
    [
        ("ledger_id", "other.discovery"),
        ("source_id", "other.events"),
        ("city_id", "other_city"),
        ("source_registration_sha256", "f" * 64),
        ("query_sha256", "e" * 64),
        ("poll_interval_sha256", "d" * 64),
    ],
)
def test_fixed_segment_identity_drift_is_rejected(field: str, different: object) -> None:
    first = _receipt(0, ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256)
    second = _receipt(
        1,
        first.receipt_sha256,
        identity_updates={field: different},
    )
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="identity"):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(
            first.canonical_json_bytes() + second.canonical_json_bytes()
        )


def test_local_sequence_genesis_previous_link_reorder_and_duplicate_are_rejected() -> None:
    receipts, raw = _chain(3)
    payload = json.loads(receipts[1].canonical_json_bytes())
    payload["poll_sequence"] = 2
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="sequence"):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(
            receipts[0].canonical_json_bytes() + _resign_receipt(payload)
        )

    payload = json.loads(receipts[0].canonical_json_bytes())
    payload["previous_receipt_sha256"] = "f" * 64
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(
            _resign_receipt(payload)
        )

    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(
            receipts[1].canonical_json_bytes() + receipts[0].canonical_json_bytes()
        )
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(
            receipts[0].canonical_json_bytes() * 2
        )
    assert ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(raw)


def test_attempts_may_overlap_while_start_and_observation_clocks_remain_monotone() -> None:
    first = _receipt(
        0,
        ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256,
        started_at=BASE,
        completed_at=BASE + timedelta(minutes=10),
        retrieved_at=BASE + timedelta(minutes=11),
        observed_at=BASE + timedelta(minutes=12),
    )
    second = _receipt(
        1,
        first.receipt_sha256,
        started_at=BASE + timedelta(minutes=1),
        completed_at=BASE + timedelta(minutes=2),
        retrieved_at=BASE + timedelta(minutes=3),
        observed_at=BASE + timedelta(minutes=13),
    )
    raw = first.canonical_json_bytes() + second.canonical_json_bytes()
    assert len(ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(raw)) == 2
    assert ledger_v02.build_discovery_poll_ledger_manifest_v02(raw).receipt_count == 2


def test_start_and_ledger_observation_regression_are_rejected_separately() -> None:
    first = _receipt(
        0,
        ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256,
        started_at=BASE + timedelta(minutes=2),
        completed_at=BASE + timedelta(minutes=3),
        retrieved_at=BASE + timedelta(minutes=4),
        observed_at=BASE + timedelta(minutes=5),
    )
    regressed_start = _receipt(
        1,
        first.receipt_sha256,
        started_at=BASE + timedelta(minutes=1),
        completed_at=BASE + timedelta(minutes=2),
        retrieved_at=BASE + timedelta(minutes=3),
        observed_at=BASE + timedelta(minutes=6),
    )
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="start clock"):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(
            first.canonical_json_bytes() + regressed_start.canonical_json_bytes()
        )

    first = _receipt(
        0,
        ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256,
        started_at=BASE,
        completed_at=BASE + timedelta(minutes=1),
        retrieved_at=BASE + timedelta(minutes=2),
        observed_at=BASE + timedelta(minutes=10),
    )
    regressed_observation = _receipt(
        1,
        first.receipt_sha256,
        started_at=BASE + timedelta(minutes=3),
        completed_at=BASE + timedelta(minutes=4),
        retrieved_at=BASE + timedelta(minutes=5),
        observed_at=BASE + timedelta(minutes=6),
    )
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="observation"):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(
            first.canonical_json_bytes()
            + regressed_observation.canonical_json_bytes()
        )


def test_v01_and_mixed_version_segments_are_rejected_without_reinterpretation() -> None:
    v01 = _v01_receipt()
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="foreign-version"):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(
            v01.canonical_json_bytes()
        )
    v02 = _receipt(0, ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256)
    v01_continuation = _v01_receipt(
        sequence=1,
        previous=v02.receipt_sha256,
    )
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="foreign-version"):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(
            v02.canonical_json_bytes() + v01_continuation.canonical_json_bytes()
        )


def test_exact_manifest_anchor_rejects_tail_deletion_replacement_and_branch() -> None:
    receipts, raw = _chain(3, marker="main")
    manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(raw)
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="anchor"):
        ledger_v02.validate_discovery_poll_ledger_v02_jsonl(
            b"".join(item.canonical_json_bytes() for item in receipts[:-1]),
            expected_manifest=manifest,
        )
    _alternative, alternative_raw = _chain(3, marker="alternative")
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="anchor"):
        ledger_v02.validate_discovery_poll_ledger_v02_jsonl(
            alternative_raw,
            expected_manifest=manifest,
        )
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error):
        ledger_v02.validate_discovery_poll_ledger_v02_jsonl(
            receipts[0].canonical_json_bytes()
            + receipts[2].canonical_json_bytes()
            + receipts[1].canonical_json_bytes(),
            expected_manifest=manifest,
        )


def test_unanchored_coherent_branch_cannot_claim_external_completeness() -> None:
    _receipts, original = _chain(3, marker="main")
    _branch_receipts, branch = _chain(3, marker="branch")
    assert len(ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(original)) == 3
    assert len(ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(branch)) == 3
    original_manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(original)
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="anchor"):
        ledger_v02.validate_discovery_poll_ledger_v02_jsonl(
            branch, expected_manifest=original_manifest
        )


def test_manifest_is_canonical_self_hashing_factory_issued_and_immutable() -> None:
    _receipts, raw = _chain(2)
    manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(raw)
    canonical = manifest.canonical_json_bytes()
    with pytest.raises(TypeError, match="factory-issued"):
        ledger_v02.DiscoveryPollLedgerManifestV02()
    with pytest.raises(AttributeError, match="immutable"):
        manifest._canonical_bytes = b"different"  # type: ignore[misc]
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="canonical"):
        ledger_v02.load_discovery_poll_ledger_manifest_v02(
            canonical.replace(b":", b": ", 1)
        )
    payload = json.loads(canonical)
    payload["manifest_sha256"] = "f" * 64
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="self-hash"):
        ledger_v02.load_discovery_poll_ledger_manifest_v02(_canonical(payload))
    duplicate = canonical.replace(
        b"{", b'{"schema_version":"duplicate",', 1
    )
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="duplicate"):
        ledger_v02.load_discovery_poll_ledger_manifest_v02(duplicate)


def test_manifest_rejects_receipt_version_drift_bool_integer_and_status_count_drift() -> None:
    _receipts, raw = _chain(2)
    manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(raw)
    payload = json.loads(manifest.canonical_json_bytes())
    payload["receipt_schema_version"] = receipt_v01.DISCOVERY_POLL_RECEIPT_SCHEMA_VERSION
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="receipt schema"):
        ledger_v02.load_discovery_poll_ledger_manifest_v02(_resign_manifest(payload))

    payload = json.loads(manifest.canonical_json_bytes())
    payload["receipt_count"] = True
    with pytest.raises(TypeError, match="exact integer"):
        ledger_v02.load_discovery_poll_ledger_manifest_v02(_resign_manifest(payload))

    payload = json.loads(manifest.canonical_json_bytes())
    payload["status_counts"]["SUCCESS_ROWS"] = 1
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="sum"):
        ledger_v02.load_discovery_poll_ledger_manifest_v02(_resign_manifest(payload))


@pytest.mark.parametrize(
    "field",
    ["first_sequence", "last_sequence", "ledger_jsonl_byte_count"],
)
def test_each_remaining_top_level_integer_binding_rejects_bool(field: str) -> None:
    _receipts, raw = _chain(2)
    manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(raw)
    payload = json.loads(manifest.canonical_json_bytes())
    payload[field] = True
    with pytest.raises(TypeError, match="exact integer"):
        ledger_v02.load_discovery_poll_ledger_manifest_v02(
            _resign_manifest(payload)
        )


@pytest.mark.parametrize("status", tuple(receipt_v01.DiscoveryPollStatus))
def test_each_status_count_rejects_bool(
    status: receipt_v01.DiscoveryPollStatus,
) -> None:
    _receipts, raw = _chain(2)
    manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(raw)
    payload = json.loads(manifest.canonical_json_bytes())
    payload["status_counts"][status.value] = True
    with pytest.raises(TypeError, match="exact integer"):
        ledger_v02.load_discovery_poll_ledger_manifest_v02(
            _resign_manifest(payload)
        )


def test_manifest_count_drift_that_preserves_sum_still_fails_exact_anchor() -> None:
    _receipts, raw = _chain(2)
    manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(raw)
    payload = json.loads(manifest.canonical_json_bytes())
    payload["status_counts"]["SUCCESS_ROWS"] -= 1
    payload["status_counts"]["SUCCESS_ZERO"] += 1
    altered = ledger_v02.load_discovery_poll_ledger_manifest_v02(
        _resign_manifest(payload)
    )
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="anchor"):
        ledger_v02.validate_discovery_poll_ledger_v02_jsonl(
            raw, expected_manifest=altered
        )


def test_noncanonical_foreign_and_bounded_jsonl_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    receipts, raw = _chain(2)
    with pytest.raises(TypeError, match="exact type bytes"):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl("not-bytes")
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="LF"):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(raw.rstrip(b"\n"))
    pretty = receipts[0].canonical_json_bytes().replace(b":", b": ", 1)
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="invalid"):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(pretty)

    monkeypatch.setattr(ledger_v02, "MAX_LEDGER_V02_JSONL_BYTES", len(raw) - 1)
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="byte cap"):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(raw)


def test_receipt_count_and_manifest_byte_caps_are_enforced_before_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _receipts, raw = _chain(2)
    monkeypatch.setattr(ledger_v02, "MAX_POLL_RECEIPTS_PER_SEGMENT", 1)
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="receipt count"):
        ledger_v02.load_unanchored_discovery_poll_ledger_v02_jsonl(raw)

    monkeypatch.undo()
    manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(raw)
    manifest_raw = manifest.canonical_json_bytes()
    monkeypatch.setattr(
        ledger_v02,
        "MAX_LEDGER_MANIFEST_V02_CANONICAL_BYTES",
        len(manifest_raw) - 1,
    )
    with pytest.raises(ledger_v02.DiscoveryPollLedgerV02Error, match="bounded"):
        ledger_v02.load_discovery_poll_ledger_manifest_v02(manifest_raw)


def test_manifest_schema_contains_no_global_slot_or_scientific_sample_fields() -> None:
    manifest = ledger_v02.build_discovery_poll_ledger_manifest_v02(b"")
    fields = set(json.loads(manifest.canonical_json_bytes()))
    assert not {
        "global_position",
        "planned_slot",
        "polling_slot",
        "sample_count",
        "eligible_event_count",
    } & fields
