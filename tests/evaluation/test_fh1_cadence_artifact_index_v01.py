from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_cadence_artifact_index_v01 as index_v01
from cascade_pinn.evaluation import fh1_cadence_plan_v01 as plan_v01
from cascade_pinn.evaluation import fh1_discovery_poll_corpus_cut_v01 as cut_v01
from cascade_pinn.evaluation import fh1_discovery_poll_ledger as receipt_v01
from cascade_pinn.evaluation import fh1_discovery_poll_receipt_v02 as receipt_v02
from cascade_pinn.evaluation import fh1_discovery_poll_segment_chain_v03 as segment_v03
from cascade_pinn.evaluation import fh1_transport_page_manifest as transport_v01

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


def _artifact(label: str) -> bytes:
    return _canonical({"schema_version": "TEST-SEMANTIC-v0", "value": label})


def _artifact_digest(label: str) -> str:
    return hashlib.sha256(_artifact(label)).hexdigest()


def _text(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _build_plan() -> plan_v01.FH1CadencePlanBundleV01:
    slot_specs = tuple(
        {
            "slot_id": f"slot.{slot_index}",
            "slot_disposition": "DUE",
            "suspension_id": None,
            "suspension_reason_artifact_bytes": None,
            "expected_window_start_at": _text(
                BASE + timedelta(minutes=slot_index - 1)
            ),
            "expected_window_end_at": _text(BASE + timedelta(minutes=slot_index)),
        }
        for slot_index in range(3)
    )
    return plan_v01.build_fh1_cadence_plan_v01(
        slot_specs,
        plan_id="example.plan.0",
        ledger_id="example.discovery.0",
        source_id="example.events",
        city_id="example_city",
        source_registration_artifact_bytes=_artifact("registration"),
        query_artifact_bytes=_artifact("query"),
        poll_interval_artifact_bytes=_artifact("poll-interval"),
        plan_start_at=_text(BASE),
        plan_end_at=_text(BASE + timedelta(minutes=3)),
        cadence_microseconds=60_000_000,
        early_start_tolerance_microseconds=10_000_000,
        late_start_tolerance_microseconds=20_000_000,
        completion_deadline_microseconds=40_000_000,
        retry_policy_artifact_bytes=_artifact("retry-policy"),
        requested_window_policy_artifact_bytes=_artifact("window-policy"),
        anchor_validation_policy_artifact_bytes=_artifact("anchor-policy"),
        declared_frozen_at=_text(BASE - timedelta(hours=1)),
    )


def _actual_window(
    slot_index: int,
    *,
    start: datetime,
    end: datetime,
    slot_id: str | None = None,
) -> bytes:
    return _canonical(
        {
            "schema_version": plan_v01.REQUESTED_WINDOW_V01_SCHEMA_VERSION,
            "plan_id": "example.plan.0",
            "slot_id": slot_id or f"slot.{slot_index}",
            "slot_index": slot_index,
            "source_id": "example.events",
            "city_id": "example_city",
            "query_sha256": _artifact_digest("query"),
            "interval_start_at": _text(start),
            "interval_end_at": _text(end),
            "boundary_semantics": "HALF_OPEN",
        }
    )


def _request_witness(window_digest: str, *, marker: str) -> dict[str, object]:
    return {
        "authentication_class": "NONE",
        "body_semantics_sha256": _digest("body-semantics"),
        "content_negotiation_sha256": _digest("content-negotiation"),
        "credential_epoch_id": None,
        "endpoint_id": "events",
        "locator_sha256": _digest(f"locator-{marker}"),
        "method": "GET",
        "path_template_sha256": _digest("path-template"),
        "public_query_sha256": _artifact_digest("query"),
        "requested_window_sha256": window_digest,
        "timeout_milliseconds": 2_000,
    }


def _transport(
    *,
    marker: str,
    window_digest: str,
    started: datetime,
    retry_policy_sha256: str,
) -> tuple[transport_v01.DiscoveryPollTransportManifest, bytes, bytes]:
    raw = _canonical({"event": marker})
    parser_input = raw
    ended = started + timedelta(seconds=2)
    retrieved = ended + timedelta(seconds=1)
    exchange_id = f"exchange-{marker}"
    page_id = f"page-{marker}"
    completed_id = f"completed-{marker}"
    manifest_fields: dict[str, object] = {
        "accepted_pages": [
            {
                "acceptance_sequence": 0,
                "acceptance_witness_sha256": _digest(f"acceptance-{marker}"),
                "accepted_page_id": f"accepted-{marker}",
                "accepted_row_count": 1,
                "completed_page_id": completed_id,
            }
        ],
        "city_id": "example_city",
        "clock_provenance_sha256": _digest("clock"),
        "collector_sha256": _digest("collector"),
        "completed_at": _text(ended),
        "completed_pages": [
            {
                "completed_page_id": completed_id,
                "completion_sequence": 0,
                "completion_witness_sha256": _digest(f"completion-{marker}"),
                "logical_page_id": page_id,
                "parser_input_byte_count": len(parser_input),
                "parser_input_offset": 0,
                "parser_input_sha256": hashlib.sha256(parser_input).hexdigest(),
                "schema_parsed_row_count": 1,
                "terminal_exchange_id": exchange_id,
            }
        ],
        "exchanges": [
            {
                "body_state": "TRANSFER_COMPLETE_NONEMPTY",
                "ended_at": _text(ended),
                "exchange_id": exchange_id,
                "exchange_sequence": 0,
                "header_evidence": [],
                "http_status_code": 200,
                "logical_page_id": page_id,
                "outcome": "HTTP_RESPONSE",
                "raw_body_byte_count": len(raw),
                "raw_body_offset": 0,
                "raw_body_sha256": hashlib.sha256(raw).hexdigest(),
                "redirect_decision_sha256": None,
                "redirected_from_exchange_id": None,
                "request_witness": _request_witness(window_digest, marker=marker),
                "started_at": _text(started),
                "transport_failure_sha256": None,
            }
        ],
        "failure_detail_sha256": None,
        "header_redaction_spec_sha256": _digest("header-redaction"),
        "http_status_code": 200,
        "ledger_id": "example.discovery.0",
        "logical_pages": [
            {
                "exchange_ids": [exchange_id],
                "logical_page_id": page_id,
                "logical_page_sequence": 0,
                "predecessor_logical_page_id": None,
                "predecessor_transition_sha256": None,
                "request_locator_sha256": _digest(f"locator-{marker}"),
                "schema_parsed_row_count": 1,
                "terminal_exchange_id": exchange_id,
            }
        ],
        "pagination_closure": {
            "closure_evidence_class": "SINGLE_PAGE_TERMINUS",
            "closure_evidence_sha256": _digest(f"closure-{marker}"),
            "closure_state": "DECLARED_COMPLETE",
            "next_locator_sha256": None,
            "terminal_logical_page_id": page_id,
        },
        "pagination_complete": True,
        "pagination_mode": "SINGLE_PAGE",
        "pagination_spec_sha256": _digest("pagination-spec"),
        "parser_input_derivation_sha256": _digest("parser-input-derivation"),
        "parser_input_layer": transport_v01.PARSER_INPUT_LAYER,
        "parser_sha256": _digest("parser"),
        "poll_interval_sha256": _artifact_digest("poll-interval"),
        "query_sha256": _artifact_digest("query"),
        "raw_bundle_capture_layer": transport_v01.RAW_BUNDLE_CAPTURE_LAYER,
        "requested_window_sha256": window_digest,
        "retrieved_at": _text(retrieved),
        "retry_edges": [],
        "retry_policy_sha256": retry_policy_sha256,
        "sample_contribution": "STRUCTURAL_ROWS_ONLY",
        "schema_conformance": receipt_v01.SchemaConformance.CONFORMS.value,
        "source_id": "example.events",
        "source_registration_sha256": _artifact_digest("registration"),
        "source_schema_sha256": _digest("source-schema"),
        "source_updated_at": _text(started - timedelta(seconds=1)),
        "started_at": _text(started),
        "status": receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS.value,
        "terminal_exchange_id": exchange_id,
        "transport_manifest_id": f"attempt-{marker}",
    }
    manifest = transport_v01.build_discovery_poll_transport_manifest(
        manifest_fields,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )
    return manifest, raw, parser_input


def _fixture(
    *,
    wrong_retry_position: int | None = None,
    wrong_slot_id_position: int | None = None,
) -> tuple[
    plan_v01.FH1CadencePlanBundleV01,
    cut_v01.DiscoveryPollCorpusCutBundleV01,
    tuple[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03], ...],
    tuple[tuple[str, bytes, transport_v01.DiscoveryPollTransportManifest], ...],
]:
    plan = _build_plan()
    # Global receipt positions 0 and 2 map to slot 1.  Position 1 maps to slot 0.
    # Slot 1 windows are earlier than slot 0's window, intentionally preserving
    # an actual-window endpoint regression for the later reconciliation layer.
    specifications = (
        (1, BASE - timedelta(minutes=5), BASE - timedelta(minutes=4)),
        (0, BASE + timedelta(minutes=5), BASE + timedelta(minutes=6)),
        (1, BASE - timedelta(minutes=3), BASE - timedelta(minutes=2)),
    )
    receipts: list[receipt_v02.DiscoveryPollReceiptV02] = []
    mappings: list[
        tuple[str, bytes, transport_v01.DiscoveryPollTransportManifest]
    ] = []
    previous = receipt_v02.GENESIS_PREVIOUS_RECEIPT_SHA256
    for position, (slot_index, start, end) in enumerate(specifications):
        marker = str(position)
        window = _actual_window(
            slot_index,
            start=start,
            end=end,
            slot_id=(
                "wrong.slot"
                if wrong_slot_id_position == position
                else None
            ),
        )
        retry_digest = (
            _digest("wrong-retry")
            if wrong_retry_position == position
            else _artifact_digest("retry-policy")
        )
        manifest, raw, parser_input = _transport(
            marker=marker,
            window_digest=hashlib.sha256(window).hexdigest(),
            started=BASE + timedelta(seconds=10 * position),
            retry_policy_sha256=retry_digest,
        )
        receipt = receipt_v02.build_discovery_poll_receipt_v02(
            transport_manifest=manifest,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
            poll_sequence=position,
            previous_receipt_sha256=previous,
            ledger_observed_at=BASE + timedelta(seconds=10 * position + 4),
        )
        receipts.append(receipt)
        mappings.append((receipt.receipt_sha256, window, manifest))
        previous = receipt.receipt_sha256
    segment_raw = b"".join(receipt.canonical_json_bytes() for receipt in receipts)
    segment = segment_v03.build_discovery_poll_segment_manifest_v03(
        segment_raw, segment_index=0, previous_manifest=None
    )
    segments = ((segment_raw, segment),)
    plan_payload = json.loads(plan.manifest.canonical_json_bytes())
    cut = cut_v01.build_discovery_poll_corpus_cut_v01(
        segments,
        plan_id=plan_payload["plan_id"],
        plan_manifest_file_sha256=plan.manifest.canonical_file_sha256,
        ledger_id=plan_payload["ledger_id"],
        source_id=plan_payload["source_id"],
        city_id=plan_payload["city_id"],
        source_registration_sha256=plan_payload["source_registration_sha256"],
        query_sha256=plan_payload["query_sha256"],
        poll_interval_sha256=plan_payload["poll_interval_sha256"],
        corpus_cut_at=_text(BASE + timedelta(hours=1)),
    )
    return plan, cut, segments, tuple(mappings)


def _build_fixture_index() -> tuple[
    index_v01.FH1CadenceArtifactIndexV01,
    plan_v01.FH1CadencePlanBundleV01,
    cut_v01.DiscoveryPollCorpusCutBundleV01,
    tuple[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03], ...],
    tuple[tuple[str, bytes, transport_v01.DiscoveryPollTransportManifest], ...],
]:
    plan, cut, segments, mappings = _fixture()
    artifact = index_v01.build_fh1_cadence_artifact_index_v01(
        plan, cut, segments, mappings
    )
    return artifact, plan, cut, segments, mappings


def test_round_trip_is_exact_immutable_and_preserves_actual_endpoint_regression() -> None:
    artifact, plan, cut, segments, mappings = _build_fixture_index()
    raw = artifact.canonical_jsonl_bytes()
    loaded = index_v01.load_fh1_cadence_artifact_index_v01(raw)
    records = loaded.records

    assert artifact.record_count == 9 == len(records)
    assert artifact.canonical_file_sha256 == hashlib.sha256(raw).hexdigest()
    assert loaded.canonical_jsonl_bytes() == raw
    assert [record["artifact_role"] for record in records] == [
        index_v01.EXPECTED_REQUESTED_WINDOW,
        index_v01.ACTUAL_REQUESTED_WINDOW,
        index_v01.TRANSPORT_MANIFEST,
        index_v01.EXPECTED_REQUESTED_WINDOW,
        index_v01.ACTUAL_REQUESTED_WINDOW,
        index_v01.ACTUAL_REQUESTED_WINDOW,
        index_v01.TRANSPORT_MANIFEST,
        index_v01.TRANSPORT_MANIFEST,
        index_v01.EXPECTED_REQUESTED_WINDOW,
    ]
    assert [
        record["attempt_sequence_within_slot"]
        for record in records
        if record["slot_index"] == 1
        and record["artifact_role"] == index_v01.ACTUAL_REQUESTED_WINDOW
    ] == [0, 1]
    assert index_v01.validate_fh1_cadence_artifact_index_v01(
        raw,
        plan=plan,
        corpus_cut=cut,
        segments=segments,
        receipt_artifacts=mappings,
    ).canonical_jsonl_bytes() == raw
    with pytest.raises(TypeError, match="factory-issued"):
        index_v01.FH1CadenceArtifactIndexV01()
    with pytest.raises(AttributeError, match="immutable"):
        artifact._canonical_bytes = b"tamper"  # type: ignore[misc]
    with pytest.raises(TypeError):
        records[0]["slot_index"] = 99  # type: ignore[index]


def test_receipt_artifact_map_enumeration_does_not_change_bytes_or_rank() -> None:
    plan, cut, segments, mappings = _fixture()
    forward = index_v01.build_fh1_cadence_artifact_index_v01(
        plan, cut, segments, mappings
    )
    reverse = index_v01.build_fh1_cadence_artifact_index_v01(
        plan, cut, segments, tuple(reversed(mappings))
    )
    assert reverse.canonical_jsonl_bytes() == forward.canonical_jsonl_bytes()


def test_zero_receipt_cut_emits_one_expected_record_per_slot() -> None:
    plan = _build_plan()
    payload = json.loads(plan.manifest.canonical_json_bytes())
    cut = cut_v01.build_discovery_poll_corpus_cut_v01(
        (),
        plan_id=payload["plan_id"],
        plan_manifest_file_sha256=plan.manifest.canonical_file_sha256,
        ledger_id=payload["ledger_id"],
        source_id=payload["source_id"],
        city_id=payload["city_id"],
        source_registration_sha256=payload["source_registration_sha256"],
        query_sha256=payload["query_sha256"],
        poll_interval_sha256=payload["poll_interval_sha256"],
        corpus_cut_at=_text(BASE + timedelta(hours=1)),
    )
    artifact = index_v01.build_fh1_cadence_artifact_index_v01(
        plan, cut, (), ()
    )
    assert artifact.record_count == 3
    assert all(
        record["artifact_role"] == index_v01.EXPECTED_REQUESTED_WINDOW
        and record["attempt_sequence_within_slot"] is None
        and record["receipt_body_sha256"] is None
        for record in artifact.records
    )


@pytest.mark.parametrize(
    "mutator",
    [
        lambda raw: raw[:-1],
        lambda raw: raw.replace(b"\n", b"\r\n", 1),
        lambda raw: b"\xef\xbb\xbf" + raw,
        lambda raw: raw.replace(b'"artifact_role":', b'"artifact_role" :', 1),
        lambda raw: b"\n" + raw,
    ],
)
def test_loader_rejects_noncanonical_framing(mutator: object) -> None:
    raw = _build_fixture_index()[0].canonical_jsonl_bytes()
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error):
        index_v01.load_fh1_cadence_artifact_index_v01(mutator(raw))  # type: ignore[operator]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", "wrong"),
        ("artifact_role", "UNKNOWN"),
        ("slot_index", True),
        ("artifact_file_sha256", "A" * 64),
        ("artifact_byte_count", -1),
        ("attempt_sequence_within_slot", 0),
        ("receipt_body_sha256", "0" * 64),
    ],
)
def test_loader_rejects_invalid_expected_record_fields(field: str, value: object) -> None:
    artifact = _build_fixture_index()[0]
    records = [dict(record) for record in artifact.records]
    records[0][field] = value
    raw = b"".join(_canonical(record) for record in records)
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error):
        index_v01.load_fh1_cadence_artifact_index_v01(raw)


def test_loader_rejects_unknown_duplicate_key_reorder_and_oversized_line() -> None:
    raw = _build_fixture_index()[0].canonical_jsonl_bytes()
    records = [dict(record) for record in _build_fixture_index()[0].records]
    records[0]["unknown"] = 1
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="nine-field"):
        index_v01.load_fh1_cadence_artifact_index_v01(
            b"".join(_canonical(record) for record in records)
        )

    first, rest = raw.split(b"\n", 1)
    duplicate = first.replace(b"{", b'{"schema_version":"duplicate",', 1) + b"\n" + rest
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="duplicate"):
        index_v01.load_fh1_cadence_artifact_index_v01(duplicate)

    lines = raw.splitlines(keepends=True)
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="order"):
        index_v01.load_fh1_cadence_artifact_index_v01(
            lines[1] + lines[0] + b"".join(lines[2:])
        )
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="oversized"):
        index_v01.load_fh1_cadence_artifact_index_v01(b"x" * 2048 + b"\n")


def test_standalone_loader_rejects_one_slot_id_reused_by_two_indexes() -> None:
    records = [dict(record) for record in _build_fixture_index()[0].records]
    for record in records:
        if record["slot_index"] == 1:
            record["slot_id"] = "slot.0"
    attacked = b"".join(_canonical(record) for record in records)
    with pytest.raises(
        index_v01.FH1CadenceArtifactIndexV01Error,
        match="slot ID maps to multiple slot indexes",
    ):
        index_v01.load_fh1_cadence_artifact_index_v01(attacked)


def test_standalone_loader_rejects_two_slot_ids_on_one_index() -> None:
    records = [dict(record) for record in _build_fixture_index()[0].records]
    changed = next(
        record
        for record in records
        if record["slot_index"] == 1
        and record["artifact_role"] == index_v01.ACTUAL_REQUESTED_WINDOW
    )
    changed["slot_id"] = "slot.1.attack"
    attacked = b"".join(_canonical(record) for record in records)
    with pytest.raises(
        index_v01.FH1CadenceArtifactIndexV01Error,
        match="slot index carries multiple slot IDs",
    ):
        index_v01.load_fh1_cadence_artifact_index_v01(attacked)


@pytest.mark.parametrize(
    "mode",
    [
        "mixed_plan",
        "missing_transport_pair",
        "attempt_gap",
        "slot_gap",
        "receipt_reused_across_slots",
    ],
)
def test_loader_rejects_internally_incoherent_record_set(mode: str) -> None:
    records = [dict(record) for record in _build_fixture_index()[0].records]
    if mode == "mixed_plan":
        records[-2]["plan_id"] = "another.plan"
    elif mode == "missing_transport_pair":
        records.pop(7)
    elif mode == "attempt_gap":
        for record in records:
            if (
                record["slot_index"] == 1
                and record["attempt_sequence_within_slot"] == 1
            ):
                record["attempt_sequence_within_slot"] = 2
    elif mode == "slot_gap":
        records = [record for record in records if record["slot_index"] != 1]
    else:
        slot_zero_receipt = next(
            str(record["receipt_body_sha256"])
            for record in records
            if record["slot_index"] == 0
            and record["artifact_role"] == index_v01.ACTUAL_REQUESTED_WINDOW
        )
        for record in records:
            if (
                record["slot_index"] == 1
                and record["attempt_sequence_within_slot"] == 0
                and record["artifact_role"] != index_v01.EXPECTED_REQUESTED_WINDOW
            ):
                record["receipt_body_sha256"] = slot_zero_receipt
    records.sort(key=index_v01._record_sort_key)
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error):
        index_v01.load_fh1_cadence_artifact_index_v01(
            b"".join(_canonical(record) for record in records)
        )


def test_contract_cap_and_in_memory_budget_are_distinct_failure_classes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifact, plan, cut, segments, mappings = _build_fixture_index()
    raw = artifact.canonical_jsonl_bytes()
    with pytest.raises(index_v01.FH1CadenceArtifactIndexStreamingRequired) as exc_info:
        index_v01.load_fh1_cadence_artifact_index_v01(
            raw, in_memory_budget_bytes=len(raw) - 1
        )
    assert exc_info.value.required_bytes == len(raw)
    assert exc_info.value.budget_bytes == len(raw) - 1
    resident_preimages = sum(
        len(window) for window in plan.expected_requested_window_file_bytes
    ) + sum(
        len(actual_window) + len(manifest.canonical_json_bytes())
        for _, actual_window, manifest in mappings
    )
    exact_build_budget = resident_preimages + len(raw)
    assert index_v01.build_fh1_cadence_artifact_index_v01(
        plan,
        cut,
        segments,
        mappings,
        in_memory_budget_bytes=exact_build_budget,
    ).canonical_jsonl_bytes() == raw
    with pytest.raises(index_v01.FH1CadenceArtifactIndexResourceError) as build_exc:
        index_v01.build_fh1_cadence_artifact_index_v01(
            plan,
            cut,
            segments,
            mappings,
            in_memory_budget_bytes=exact_build_budget - 1,
        )
    assert type(build_exc.value) is index_v01.FH1CadenceArtifactIndexStreamingRequired
    assert build_exc.value.required_bytes == exact_build_budget
    assert build_exc.value.budget_bytes == exact_build_budget - 1
    exact_validation_budget = resident_preimages + 2 * len(raw)
    assert index_v01.validate_fh1_cadence_artifact_index_v01(
        raw,
        plan=plan,
        corpus_cut=cut,
        segments=segments,
        receipt_artifacts=mappings,
        in_memory_budget_bytes=exact_validation_budget,
    ).canonical_jsonl_bytes() == raw
    with pytest.raises(index_v01.FH1CadenceArtifactIndexStreamingRequired) as validation_exc:
        index_v01.validate_fh1_cadence_artifact_index_v01(
            raw,
            plan=plan,
            corpus_cut=cut,
            segments=segments,
            receipt_artifacts=mappings,
            in_memory_budget_bytes=exact_validation_budget - 1,
        )
    assert validation_exc.value.required_bytes == exact_validation_budget
    assert validation_exc.value.budget_bytes == exact_validation_budget - 1

    monkeypatch.setattr(index_v01, "MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES", len(raw) - 1)
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="contract byte cap"):
        index_v01.load_fh1_cadence_artifact_index_v01(
            raw, in_memory_budget_bytes=len(raw) * 2
        )


@pytest.mark.parametrize(
    ("record_position", "field", "value"),
    [
        (0, "artifact_byte_count", 0),
        (
            0,
            "artifact_byte_count",
            plan_v01.MAX_REQUESTED_WINDOW_BYTES + 1,
        ),
        (0, "slot_index", plan_v01.MAX_CADENCE_PLAN_SLOTS),
        (
            2,
            "artifact_byte_count",
            transport_v01.MAX_TRANSPORT_MANIFEST_CANONICAL_BYTES + 1,
        ),
    ],
)
def test_standalone_loader_enforces_role_specific_artifact_and_slot_caps(
    record_position: int,
    field: str,
    value: int,
) -> None:
    record = dict(_build_fixture_index()[0].records[record_position])
    record[field] = value
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="bounds"):
        index_v01.load_fh1_cadence_artifact_index_v01(_canonical(record))


def test_build_replays_public_expected_window_loader_and_plan_index_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, cut, segments, mappings = _fixture()
    original_loader = plan_v01.load_fh1_requested_window_v01
    observed: list[bytes] = []

    def _observing_loader(raw: object) -> plan_v01.FH1RequestedWindowV01:
        assert type(raw) is bytes
        observed.append(raw)
        return original_loader(raw)

    monkeypatch.setattr(plan_v01, "load_fh1_requested_window_v01", _observing_loader)
    index_v01.build_fh1_cadence_artifact_index_v01(
        plan, cut, segments, mappings
    )
    assert observed[:3] == list(plan.expected_requested_window_file_bytes)
    assert len(observed) == 9

    monkeypatch.setattr(
        index_v01,
        "CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION",
        "FH1-CADENCE-ARTIFACT-INDEX-v0.1-test-drift",
    )
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="schema"):
        index_v01.build_fh1_cadence_artifact_index_v01(
            plan, cut, segments, mappings
        )


@pytest.mark.parametrize("mode", ["missing", "orphan", "duplicate"])
def test_build_rejects_missing_orphan_or_duplicate_receipt_mapping(mode: str) -> None:
    plan, cut, segments, mappings = _fixture()
    if mode == "missing":
        supplied = mappings[:-1]
    elif mode == "orphan":
        supplied = mappings[:-1] + (("0" * 64, mappings[-1][1], mappings[-1][2]),)
    else:
        supplied = mappings + (mappings[0],)
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error):
        index_v01.build_fh1_cadence_artifact_index_v01(
            plan, cut, segments, supplied
        )


def test_build_rejects_actual_window_digest_or_slot_identity_drift() -> None:
    plan, cut, segments, mappings = _fixture()
    mismatched = list(mappings)
    mismatched[0] = (
        mismatched[0][0],
        plan.expected_requested_window_file_bytes[1],
        mismatched[0][2],
    )
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error):
        index_v01.build_fh1_cadence_artifact_index_v01(
            plan, cut, segments, tuple(mismatched)
        )

    wrong_plan, wrong_cut, wrong_segments, wrong_mappings = _fixture(
        wrong_slot_id_position=0
    )
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="another plan or slot"):
        index_v01.build_fh1_cadence_artifact_index_v01(
            wrong_plan, wrong_cut, wrong_segments, wrong_mappings
        )


def test_build_rejects_transport_pairing_and_retry_policy_drift() -> None:
    plan, cut, segments, mappings = _fixture()
    swapped = list(mappings)
    swapped[0] = (swapped[0][0], swapped[0][1], mappings[1][2])
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="metadata bridge"):
        index_v01.build_fh1_cadence_artifact_index_v01(
            plan, cut, segments, tuple(swapped)
        )

    wrong_plan, wrong_cut, wrong_segments, wrong_mappings = _fixture(
        wrong_retry_position=1
    )
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="retry policy"):
        index_v01.build_fh1_cadence_artifact_index_v01(
            wrong_plan, wrong_cut, wrong_segments, wrong_mappings
        )


def test_build_rejects_segments_that_do_not_reproduce_cut() -> None:
    plan, cut, _segments, mappings = _fixture()
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="segments"):
        index_v01.build_fh1_cadence_artifact_index_v01(plan, cut, (), mappings)


def test_resource_preflight_is_validity_unknown_and_reports_a_lower_bound() -> None:
    plan, cut, _segments, mappings = _fixture()
    orphaned = mappings[:-1] + (("0" * 64, mappings[-1][1], mappings[-1][2]),)
    serialized_preimages = sum(
        len(window) for window in plan.expected_requested_window_file_bytes
    ) + sum(
        len(actual_window) + len(manifest.canonical_json_bytes())
        for _, actual_window, manifest in orphaned
    )
    with pytest.raises(index_v01.FH1CadenceArtifactIndexStreamingRequired) as exc_info:
        index_v01.build_fh1_cadence_artifact_index_v01(
            plan,
            cut,
            (),
            orphaned,
            in_memory_budget_bytes=serialized_preimages - 1,
        )
    # Resource preflight neither accepts nor rejects the still-unreplayed bad
    # segments/orphan mapping.  A streaming validator must continue and reject it.
    assert exc_info.value.minimum_required_bytes == serialized_preimages
    assert exc_info.value.required_bytes == serialized_preimages
    assert serialized_preimages < (
        serialized_preimages + len(_build_fixture_index()[0].canonical_jsonl_bytes())
    )


def test_validation_rejects_canonical_but_semantically_tampered_index() -> None:
    artifact, plan, cut, segments, mappings = _build_fixture_index()
    records = [dict(record) for record in artifact.records]
    records[0]["artifact_file_sha256"] = "0" * 64
    tampered = b"".join(_canonical(record) for record in records)
    index_v01.load_fh1_cadence_artifact_index_v01(tampered)
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="mechanical replay"):
        index_v01.validate_fh1_cadence_artifact_index_v01(
            tampered,
            plan=plan,
            corpus_cut=cut,
            segments=segments,
            receipt_artifacts=mappings,
        )


def test_validation_rejects_canonically_resorted_attempt_rank_tamper() -> None:
    artifact, plan, cut, segments, mappings = _build_fixture_index()
    records = [dict(record) for record in artifact.records]
    for role in (
        index_v01.ACTUAL_REQUESTED_WINDOW,
        index_v01.TRANSPORT_MANIFEST,
    ):
        role_records = [
            record
            for record in records
            if record["slot_index"] == 1 and record["artifact_role"] == role
        ]
        assert len(role_records) == 2
        for field in (
            "receipt_body_sha256",
            "artifact_file_sha256",
            "artifact_byte_count",
        ):
            role_records[0][field], role_records[1][field] = (
                role_records[1][field],
                role_records[0][field],
            )
    records.sort(key=index_v01._record_sort_key)
    tampered = b"".join(_canonical(record) for record in records)
    index_v01.load_fh1_cadence_artifact_index_v01(tampered)
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="mechanical replay"):
        index_v01.validate_fh1_cadence_artifact_index_v01(
            tampered,
            plan=plan,
            corpus_cut=cut,
            segments=segments,
            receipt_artifacts=mappings,
        )


def test_sealed_storage_and_provenance_tamper_are_rejected() -> None:
    artifact = _build_fixture_index()[0]
    object.__setattr__(artifact, "_canonical_bytes", b"{}\n")
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error):
        artifact.canonical_jsonl_bytes()

    artifact = _build_fixture_index()[0]
    object.__setattr__(artifact, "_provenance", object())
    with pytest.raises(index_v01.FH1CadenceArtifactIndexV01Error, match="factory-issued"):
        artifact.canonical_jsonl_bytes()
