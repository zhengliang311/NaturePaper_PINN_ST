from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_discovery_poll_corpus_cut_v01 as cut_v01
from cascade_pinn.evaluation import fh1_discovery_poll_ledger as receipt_v01
from cascade_pinn.evaluation import fh1_discovery_poll_ledger_v02 as ledger_v02
from cascade_pinn.evaluation import fh1_discovery_poll_receipt_v02 as receipt_v02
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
    body.pop("corpus_cut_manifest_body_sha256", None)
    result = dict(body)
    result["corpus_cut_manifest_body_sha256"] = hashlib.sha256(
        _canonical(body)
    ).hexdigest()
    return _canonical(result)


def _receipt(
    local_sequence: int,
    previous: str,
    *,
    absolute_slot: int,
    marker: str = "main",
) -> receipt_v02.DiscoveryPollReceiptV02:
    started = BASE + timedelta(minutes=10 * absolute_slot)
    completed = started + timedelta(minutes=1)
    retrieved = completed + timedelta(minutes=1)
    observed = retrieved + timedelta(seconds=30)
    raw = f'{{"slot":{absolute_slot},"marker":"{marker}"}}\n'.encode()
    body: dict[str, object] = {
        "city_id": "example_city",
        "clock_provenance_sha256": _digest("clock"),
        "completed_at": _text(completed),
        "failure_detail_sha256": None,
        "ledger_id": "example.discovery",
        "ledger_observed_at": _text(observed),
        "page_count": 1,
        "pagination_complete": True,
        "parser_sha256": _digest("parser"),
        "poll_interval_sha256": _digest("cadence"),
        "poll_sequence": local_sequence,
        "previous_receipt_sha256": previous,
        "prior_http_2xx_exchange_observed": False,
        "query_sha256": _digest("query"),
        "raw_response_byte_count": len(raw),
        "raw_response_sha256": hashlib.sha256(raw).hexdigest(),
        "receipt_sha256": "0" * 64,
        "requested_window_sha256": _digest(
            f"window-{absolute_slot}-{marker}"
        ),
        "retrieved_at": _text(retrieved),
        "row_count": 1,
        "schema_conformance": receipt_v01.SchemaConformance.CONFORMS.value,
        "schema_version": receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION,
        "source_clock_relation": (
            receipt_v01.SourceClockRelation.NOT_AFTER_RETRIEVED.value
        ),
        "source_id": "example.events",
        "source_registration_sha256": _digest("registration"),
        "source_schema_sha256": _digest("source-schema"),
        "source_updated_at": _text(started - timedelta(minutes=1)),
        "started_at": _text(started),
        "status": receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS.value,
        "terminal_exchange_outcome": (
            receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE.value
        ),
        "terminal_http_status_code": 200,
        "transport_manifest_sha256": _digest(
            f"transport-{absolute_slot}-{marker}"
        ),
    }
    return receipt_v02.load_discovery_poll_receipt_v02(_resign_receipt(body))


def _segment(
    absolute_start: int,
    count: int,
    *,
    marker: str = "main",
) -> bytes:
    receipts: list[receipt_v02.DiscoveryPollReceiptV02] = []
    previous = ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256
    for local_sequence in range(count):
        receipt = _receipt(
            local_sequence,
            previous,
            absolute_slot=absolute_start + local_sequence,
            marker=marker,
        )
        receipts.append(receipt)
        previous = receipt.receipt_sha256
    return b"".join(receipt.canonical_json_bytes() for receipt in receipts)


def _corpus(
    counts: tuple[int, ...] = (2, 2, 1),
    *,
    marker: str = "main",
) -> tuple[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03], ...]:
    result: list[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03]] = []
    previous: segment_v03.DiscoveryPollSegmentManifestV03 | None = None
    absolute_start = 0
    for segment_index, count in enumerate(counts):
        raw = _segment(absolute_start, count, marker=marker)
        manifest = segment_v03.build_discovery_poll_segment_manifest_v03(
            raw,
            segment_index=segment_index,
            previous_manifest=previous,
        )
        result.append((raw, manifest))
        previous = manifest
        absolute_start += count
    return tuple(result)


def _kwargs(*, cut_at: datetime | None = None) -> dict[str, str]:
    return {
        "plan_id": "example.plan.0",
        "plan_manifest_file_sha256": _digest("plan-manifest-file"),
        "ledger_id": "example.discovery",
        "source_id": "example.events",
        "city_id": "example_city",
        "source_registration_sha256": _digest("registration"),
        "query_sha256": _digest("query"),
        "poll_interval_sha256": _digest("cadence"),
        "corpus_cut_at": _text(cut_at or BASE + timedelta(hours=2)),
    }


def _build(
    corpus: object | None = None,
    **updates: str,
) -> cut_v01.DiscoveryPollCorpusCutBundleV01:
    arguments = _kwargs()
    arguments.update(updates)
    return cut_v01.build_discovery_poll_corpus_cut_v01(
        _corpus() if corpus is None else corpus,
        **arguments,
    )


def test_three_segment_221_round_trip_binds_complete_manifest_files() -> None:
    corpus = _corpus((2, 2, 1))
    bundle = _build(corpus)
    payload = json.loads(bundle.manifest.canonical_json_bytes())
    records = cut_v01.load_discovery_poll_corpus_cut_segment_index_v01(
        bundle.segment_manifest_index_jsonl_bytes
    )
    assert set(payload) == cut_v01._MANIFEST_KEYS
    assert payload["segment_count"] == 3
    assert payload["receipt_count"] == 5
    assert payload["first_global_receipt_position"] == 0
    assert payload["last_global_receipt_position"] == 4
    assert len(records) == 3
    assert [record["receipt_count"] for record in records] == [2, 2, 1]
    assert [
        (
            record["first_global_receipt_position"],
            record["last_global_receipt_position"],
        )
        for record in records
    ] == [(0, 1), (2, 3), (4, 4)]
    for record, (_, manifest) in zip(records, corpus, strict=True):
        manifest_bytes = manifest.canonical_json_bytes()
        manifest_payload = json.loads(manifest_bytes)
        assert set(record) == cut_v01._INDEX_KEYS
        assert record["segment_manifest_file_sha256"] == hashlib.sha256(
            manifest_bytes
        ).hexdigest()
        assert record["segment_manifest_file_sha256"] != manifest_payload[
            "segment_manifest_body_sha256"
        ]
    assert cut_v01.validate_discovery_poll_corpus_cut_v01(
        corpus,
        bundle.segment_manifest_index_jsonl_bytes,
        expected_manifest=bundle.manifest,
    ).manifest.canonical_file_sha256 == bundle.manifest.canonical_file_sha256


def test_zero_corpus_round_trip_has_explicit_identity_empty_index_and_null_endpoints() -> None:
    bundle = _build(())
    payload = json.loads(bundle.manifest.canonical_json_bytes())
    assert payload["ledger_id"] == "example.discovery"
    assert payload["source_id"] == "example.events"
    assert payload["city_id"] == "example_city"
    assert payload["segment_count"] == payload["receipt_count"] == 0
    assert bundle.segment_manifest_index_jsonl_bytes == b""
    assert payload["segment_manifest_index_jsonl_sha256"] == hashlib.sha256(
        b""
    ).hexdigest()
    endpoints = (
        "first_segment_manifest_file_sha256",
        "tail_segment_manifest_file_sha256",
        "first_global_receipt_position",
        "last_global_receipt_position",
    )
    assert all(payload[field] is None for field in endpoints)
    assert cut_v01.validate_discovery_poll_corpus_cut_v01(
        (), b"", expected_manifest=bundle.manifest
    ).manifest.receipt_count == 0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("segment_count", 1),
        ("receipt_count", 1),
        ("first_segment_manifest_file_sha256", "0" * 64),
        ("tail_segment_manifest_file_sha256", "0" * 64),
        ("first_global_receipt_position", 0),
        ("last_global_receipt_position", 0),
        ("segment_manifest_index_jsonl_byte_count", 1),
        ("segment_manifest_index_jsonl_sha256", "0" * 64),
    ],
)
def test_zero_corpus_rejects_nonzero_counts_endpoints_or_nonempty_index_binding(
    field: str, value: object
) -> None:
    payload = json.loads(_build(()).manifest.canonical_json_bytes())
    payload[field] = value
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_manifest_v01(
            _resign_manifest(payload)
        )


def test_zero_corpus_validator_rejects_any_index_record() -> None:
    bundle = _build(())
    nonempty_index = _build(_corpus((1,))).segment_manifest_index_jsonl_bytes
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.validate_discovery_poll_corpus_cut_v01(
            (), nonempty_index, expected_manifest=bundle.manifest
        )


@pytest.mark.parametrize("attack", ["delete", "reorder", "duplicate"])
def test_segment_index_delete_reorder_and_duplicate_are_rejected(attack: str) -> None:
    bundle = _build()
    lines = bundle.segment_manifest_index_jsonl_bytes.splitlines(keepends=True)
    if attack == "delete":
        attacked = b"".join((lines[0], lines[2]))
    elif attack == "reorder":
        attacked = b"".join((lines[1], lines[0], lines[2]))
    else:
        attacked = b"".join((lines[0], lines[0], lines[1], lines[2]))
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_segment_index_v01(attacked)


def test_same_length_index_digest_tamper_is_rejected_by_mechanical_replay() -> None:
    corpus = _corpus()
    bundle = _build(corpus)
    records = [
        json.loads(line)
        for line in bundle.segment_manifest_index_jsonl_bytes.splitlines()
    ]
    original = records[1]["segment_jsonl_sha256"]
    records[1]["segment_jsonl_sha256"] = (
        ("0" if original[0] != "0" else "1") + original[1:]
    )
    attacked = b"".join(_canonical(record) for record in records)
    assert len(attacked) == len(bundle.segment_manifest_index_jsonl_bytes)
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.validate_discovery_poll_corpus_cut_v01(
            corpus, attacked, expected_manifest=bundle.manifest
        )


def test_segment_body_hash_cannot_masquerade_as_complete_manifest_file_hash() -> None:
    corpus = _corpus()
    bundle = _build(corpus)
    records = [
        json.loads(line)
        for line in bundle.segment_manifest_index_jsonl_bytes.splitlines()
    ]
    records[0]["segment_manifest_file_sha256"] = json.loads(
        corpus[0][1].canonical_json_bytes()
    )["segment_manifest_body_sha256"]
    attacked = b"".join(_canonical(record) for record in records)
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.validate_discovery_poll_corpus_cut_v01(
            corpus, attacked, expected_manifest=bundle.manifest
        )


def test_identity_drift_and_cut_before_tail_observation_are_rejected() -> None:
    corpus = _corpus()
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        _build(corpus, source_id="different.events")
    tail_observed_at = json.loads(corpus[-1][1].canonical_json_bytes())[
        "last_ledger_observed_at"
    ]
    assert _build(corpus, corpus_cut_at=tail_observed_at).manifest.receipt_count == 5
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        _build(
            corpus,
            corpus_cut_at=_text(
                datetime.fromisoformat(tail_observed_at[:-1] + "+00:00")
                - timedelta(microseconds=1)
            ),
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ledger_id", "different.ledger"),
        ("source_id", "different.events"),
        ("city_id", "different_city"),
        ("source_registration_sha256", _digest("different-registration")),
        ("query_sha256", _digest("different-query")),
        ("poll_interval_sha256", _digest("different-cadence")),
    ],
)
def test_each_nonempty_corpus_identity_field_is_replayed(
    field: str, value: str
) -> None:
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        _build(_corpus(), **{field: value})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", "FH1-DISCOVERY-POLL-CORPUS-CUT-MANIFEST-v0.0"),
        ("receipt_schema_version", "FH1-DISCOVERY-POLL-RECEIPT-v0.1"),
        (
            "segment_manifest_schema_version",
            "FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.2",
        ),
        ("transport_manifest_schema_version", "FH1-TRANSPORT-v0.0"),
        ("segment_manifest_index_schema_version", "FH1-INDEX-v0.0"),
        ("corpus_cut_at", "2026-09-01T02:00:00Z"),
    ],
)
def test_old_or_foreign_versions_and_noncanonical_cut_time_are_rejected(
    field: str, value: object
) -> None:
    payload = json.loads(_build().manifest.canonical_json_bytes())
    payload[field] = value
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_manifest_v01(
            _resign_manifest(payload)
        )


def test_manifest_and_index_reject_bool_and_out_of_bounds() -> None:
    payload = json.loads(_build().manifest.canonical_json_bytes())
    payload["receipt_count"] = True
    with pytest.raises(TypeError):
        cut_v01.load_discovery_poll_corpus_cut_manifest_v01(
            _resign_manifest(payload)
        )
    record = json.loads(_build(_corpus((1,))).segment_manifest_index_jsonl_bytes)
    record["segment_index"] = False
    with pytest.raises(TypeError):
        cut_v01.load_discovery_poll_corpus_cut_segment_index_v01(
            _canonical(record)
        )
    record["segment_index"] = 0
    record["receipt_count"] = cut_v01.MAX_CORPUS_CUT_RECEIPTS + 1
    record["last_global_receipt_position"] = cut_v01.MAX_CORPUS_CUT_RECEIPTS
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_segment_index_v01(
            _canonical(record)
        )


def test_segment_receipt_and_index_byte_caps_are_enforced_without_large_inputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpus = _corpus((2, 2, 1))
    original_replay = (
        segment_v03.load_unanchored_discovery_poll_segment_corpus_v03
    )
    original_corpus_byte_cap = segment_v03.MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES
    monkeypatch.setattr(cut_v01, "MAX_CORPUS_CUT_SEGMENTS", 2)
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        _build(corpus)
    monkeypatch.setattr(cut_v01, "MAX_CORPUS_CUT_SEGMENTS", 10_000)
    exact_corpus_byte_count = sum(len(raw) for raw, _ in corpus)
    monkeypatch.setattr(
        segment_v03,
        "MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES",
        exact_corpus_byte_count,
    )
    assert _build(corpus).manifest.receipt_count == 5
    monkeypatch.setattr(
        segment_v03,
        "MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES",
        exact_corpus_byte_count - 1,
    )
    monkeypatch.setattr(
        segment_v03,
        "load_unanchored_discovery_poll_segment_corpus_v03",
        lambda *_args, **_kwargs: pytest.fail(
            "corpus byte cap must be checked before receipt JSONL replay"
        ),
    )
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        _build(corpus)
    monkeypatch.setattr(
        segment_v03,
        "MAX_DISCOVERY_POLL_CORPUS_JSONL_BYTES",
        original_corpus_byte_cap,
    )
    monkeypatch.setattr(cut_v01, "MAX_CORPUS_CUT_RECEIPTS", 4)
    monkeypatch.setattr(
        segment_v03,
        "load_unanchored_discovery_poll_segment_corpus_v03",
        lambda *_args, **_kwargs: pytest.fail(
            "receipt cap must be checked before receipt JSONL replay"
        ),
    )
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        _build(corpus)
    monkeypatch.setattr(
        segment_v03,
        "load_unanchored_discovery_poll_segment_corpus_v03",
        original_replay,
    )
    monkeypatch.setattr(cut_v01, "MAX_CORPUS_CUT_RECEIPTS", 200_000)
    one_bundle = _build(_corpus((1,)))
    index = one_bundle.segment_manifest_index_jsonl_bytes
    manifest_raw = one_bundle.manifest.canonical_json_bytes()
    monkeypatch.setattr(cut_v01, "MAX_CORPUS_CUT_INDEX_JSONL_BYTES", len(index) - 1)
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_segment_index_v01(index)
    monkeypatch.setattr(cut_v01, "MAX_CORPUS_CUT_INDEX_JSONL_BYTES", 64 * 1024 * 1024)
    monkeypatch.setattr(
        cut_v01, "MAX_CORPUS_CUT_INDEX_RECORD_BYTES", len(index) - 1
    )
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_segment_index_v01(index)
    monkeypatch.setattr(
        cut_v01, "MAX_CORPUS_CUT_MANIFEST_BYTES", len(manifest_raw) - 1
    )
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_manifest_v01(manifest_raw)


@pytest.mark.parametrize(
    "raw",
    [
        b'{}\r\n',
        b'\xef\xbb\xbf{}\n',
        b'{"schema_version":NaN}\n',
        b'{"schema_version":"x","schema_version":"x"}\n',
        b'{}\n\n',
        b"\xff\n",
    ],
)
def test_index_rejects_noncanonical_duplicate_nan_blank_bom_cr_and_utf8(
    raw: bytes,
) -> None:
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_segment_index_v01(raw)


def test_manifest_rejects_unknown_key_bad_body_hash_and_noncanonical_bytes() -> None:
    raw = _build().manifest.canonical_json_bytes()
    payload = json.loads(raw)
    payload["unknown"] = 1
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_manifest_v01(
            _resign_manifest(payload)
        )
    payload = json.loads(raw)
    payload["corpus_cut_manifest_body_sha256"] = "0" * 64
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_manifest_v01(_canonical(payload))
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_manifest_v01(raw[:-1])


def test_exact_tuple_pair_byte_manifest_and_timestamp_types_are_required() -> None:
    corpus = _corpus((1,))
    with pytest.raises(TypeError):
        _build(list(corpus))
    with pytest.raises(TypeError):
        _build((list(corpus[0]),))
    with pytest.raises(TypeError):
        _build(((bytearray(corpus[0][0]), corpus[0][1]),))
    with pytest.raises(TypeError):
        cut_v01.build_discovery_poll_corpus_cut_v01(
            (), **{**_kwargs(), "corpus_cut_at": BASE}
        )
    bundle = _build(())
    with pytest.raises(TypeError):
        cut_v01.validate_discovery_poll_corpus_cut_v01(
            (), bytearray(), expected_manifest=bundle.manifest
        )


def test_factory_issued_manifest_and_bundle_are_immutable_and_sealed() -> None:
    with pytest.raises(TypeError):
        cut_v01.DiscoveryPollCorpusCutManifestV01()
    with pytest.raises(TypeError):
        cut_v01.DiscoveryPollCorpusCutBundleV01()
    bundle = _build()
    with pytest.raises(AttributeError):
        bundle._segment_index_bytes = b""
    with pytest.raises(AttributeError):
        bundle.manifest._canonical_bytes = b""
    assert isinstance(bundle.segment_manifest_index_jsonl_bytes, bytes)
    loaded = cut_v01.load_discovery_poll_corpus_cut_manifest_v01(
        bundle.manifest.canonical_json_bytes()
    )
    assert loaded.canonical_file_sha256 == bundle.manifest.canonical_file_sha256
    records = cut_v01.load_discovery_poll_corpus_cut_segment_index_v01(
        bundle.segment_manifest_index_jsonl_bytes
    )
    with pytest.raises(TypeError):
        records[0]["receipt_count"] = 99


def test_tampered_segment_seal_is_normalized_to_corpus_cut_domain() -> None:
    raw, manifest = _corpus((1,))[0]
    object.__setattr__(manifest, "_canonical_bytes", b"{}\n")
    with pytest.raises(
        cut_v01.DiscoveryPollCorpusCutV01Error,
        match="factory-issued v0.3 artifact",
    ):
        _build(((raw, manifest),))


def test_canonicalization_recursion_is_normalized() -> None:
    cyclic: dict[str, object] = {}
    cyclic["self"] = cyclic
    with pytest.raises(
        cut_v01.DiscoveryPollCorpusCutV01Error,
        match="not finite JSON",
    ):
        cut_v01._canonical_json_bytes(
            cyclic,
            maximum=cut_v01.MAX_CORPUS_CUT_MANIFEST_BYTES,
            name="cyclic test object",
        )


def test_bundle_sealing_cross_checks_index_aggregate_counts_and_endpoints() -> None:
    bundle = _build(_corpus((1,)))
    payload = json.loads(bundle.manifest.canonical_json_bytes())
    payload["receipt_count"] = 2
    payload["last_global_receipt_position"] = 1
    inconsistent_manifest = cut_v01.load_discovery_poll_corpus_cut_manifest_v01(
        _resign_manifest(payload)
    )
    with pytest.raises(
        cut_v01.DiscoveryPollCorpusCutV01Error,
        match="aggregate counts",
    ):
        cut_v01._issue_bundle(
            inconsistent_manifest,
            bundle.segment_manifest_index_jsonl_bytes,
        )

    payload = json.loads(bundle.manifest.canonical_json_bytes())
    payload["first_segment_manifest_file_sha256"] = "0" * 64
    inconsistent_manifest = cut_v01.load_discovery_poll_corpus_cut_manifest_v01(
        _resign_manifest(payload)
    )
    with pytest.raises(
        cut_v01.DiscoveryPollCorpusCutV01Error,
        match="endpoints",
    ):
        cut_v01._issue_bundle(
            inconsistent_manifest,
            bundle.segment_manifest_index_jsonl_bytes,
        )


@pytest.mark.parametrize("corpus", [(), _corpus((1, 2))])
def test_plan_binding_projection_changes_only_its_three_digest_domains(
    corpus: tuple[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03], ...],
) -> None:
    original = _build(corpus)
    original_payload = json.loads(original.manifest.canonical_json_bytes())
    replacement = _digest("replacement-plan-manifest-file")
    projected = cut_v01.project_discovery_poll_corpus_cut_plan_binding_v01(
        original,
        expected_current_plan_manifest_file_sha256=original_payload[
            "plan_manifest_file_sha256"
        ],
        replacement_plan_manifest_file_sha256=replacement,
    )
    projected_payload = json.loads(projected.manifest.canonical_json_bytes())

    assert type(projected) is cut_v01.DiscoveryPollCorpusCutBundleV01
    assert projected.segment_manifest_index_jsonl_bytes == (
        original.segment_manifest_index_jsonl_bytes
    )
    assert projected_payload["plan_manifest_file_sha256"] == replacement
    assert projected_payload["corpus_cut_manifest_body_sha256"] != original_payload[
        "corpus_cut_manifest_body_sha256"
    ]
    assert projected.manifest.canonical_file_sha256 != (
        original.manifest.canonical_file_sha256
    )
    assert {
        field
        for field in original_payload
        if projected_payload[field] != original_payload[field]
    } == {
        "plan_manifest_file_sha256",
        "corpus_cut_manifest_body_sha256",
    }


def test_plan_binding_projection_requires_exact_current_and_distinct_replacement() -> None:
    original = _build(())
    current = json.loads(original.manifest.canonical_json_bytes())[
        "plan_manifest_file_sha256"
    ]
    with pytest.raises(
        cut_v01.DiscoveryPollCorpusCutV01Error,
        match="expected current",
    ):
        cut_v01.project_discovery_poll_corpus_cut_plan_binding_v01(
            original,
            expected_current_plan_manifest_file_sha256=_digest("wrong-current"),
            replacement_plan_manifest_file_sha256=_digest("replacement"),
        )
    with pytest.raises(
        cut_v01.DiscoveryPollCorpusCutV01Error,
        match="must differ",
    ):
        cut_v01.project_discovery_poll_corpus_cut_plan_binding_v01(
            original,
            expected_current_plan_manifest_file_sha256=current,
            replacement_plan_manifest_file_sha256=current,
        )
    with pytest.raises(TypeError):
        cut_v01.project_discovery_poll_corpus_cut_plan_binding_v01(
            object(),  # type: ignore[arg-type]
            expected_current_plan_manifest_file_sha256=current,
            replacement_plan_manifest_file_sha256=_digest("replacement"),
        )


def test_plan_binding_projection_revalidates_sealed_bundle_storage() -> None:
    original = _build(_corpus((1,)))
    current = json.loads(original.manifest.canonical_json_bytes())[
        "plan_manifest_file_sha256"
    ]
    object.__setattr__(original, "_segment_index_bytes", b"")
    with pytest.raises(
        cut_v01.DiscoveryPollCorpusCutV01Error,
        match="segment index differs",
    ):
        cut_v01.project_discovery_poll_corpus_cut_plan_binding_v01(
            original,
            expected_current_plan_manifest_file_sha256=current,
            replacement_plan_manifest_file_sha256=_digest("replacement"),
        )

    manifest_tampered = _build(())
    manifest_current = json.loads(manifest_tampered.manifest.canonical_json_bytes())[
        "plan_manifest_file_sha256"
    ]
    object.__setattr__(manifest_tampered.manifest, "_canonical_bytes", b"{}\n")
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.project_discovery_poll_corpus_cut_plan_binding_v01(
            manifest_tampered,
            expected_current_plan_manifest_file_sha256=manifest_current,
            replacement_plan_manifest_file_sha256=_digest("replacement"),
        )
