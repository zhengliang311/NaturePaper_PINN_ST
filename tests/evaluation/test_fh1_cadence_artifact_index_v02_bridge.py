from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_cadence_artifact_index_v01 as index_v01
from cascade_pinn.evaluation import fh1_cadence_artifact_index_v02_bridge as bridge_v02
from cascade_pinn.evaluation import fh1_cadence_plan_v01 as plan_v01
from cascade_pinn.evaluation import fh1_cadence_plan_v02 as plan_v02
from cascade_pinn.evaluation import fh1_discovery_poll_corpus_cut_v01 as cut_v01
from cascade_pinn.evaluation import fh1_discovery_poll_ledger as receipt_v01
from cascade_pinn.evaluation import fh1_discovery_poll_receipt_v02 as receipt_v02
from cascade_pinn.evaluation import fh1_discovery_poll_segment_chain_v03 as segment_v03
from cascade_pinn.evaluation import fh1_transport_page_manifest as transport_v01

BASE = datetime(2026, 9, 2, 0, 0, tzinfo=UTC)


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


def _slot_specs() -> tuple[dict[str, object], ...]:
    return tuple(
        {
            "slot_id": f"slot.{slot_index}",
            "slot_disposition": "DUE",
            "suspension_id": None,
            "suspension_reason_artifact_bytes": None,
            "expected_window_start_at": _text(BASE + timedelta(minutes=slot_index - 1)),
            "expected_window_end_at": _text(BASE + timedelta(minutes=slot_index)),
        }
        for slot_index in range(2)
    )


def _plan_kwargs() -> dict[str, object]:
    return {
        "plan_id": "example.plan.0",
        "ledger_id": "example.discovery.0",
        "source_id": "example.events",
        "city_id": "example_city",
        "source_registration_artifact_bytes": _artifact("registration"),
        "query_artifact_bytes": _artifact("query"),
        "poll_interval_artifact_bytes": _artifact("poll-interval"),
        "plan_start_at": _text(BASE),
        "plan_end_at": _text(BASE + timedelta(minutes=2)),
        "cadence_microseconds": 60_000_000,
        "early_start_tolerance_microseconds": 10_000_000,
        "late_start_tolerance_microseconds": 20_000_000,
        "completion_deadline_microseconds": 40_000_000,
        "retry_policy_artifact_bytes": _artifact("retry-policy"),
        "requested_window_policy_artifact_bytes": _artifact("window-policy"),
        "anchor_validation_policy_artifact_bytes": _artifact("anchor-policy"),
        "declared_frozen_at": _text(BASE - timedelta(hours=1)),
    }


def _build_plan_v02() -> plan_v02.FH1CadencePlanBundleV02:
    return plan_v02.build_fh1_cadence_plan_v02(_slot_specs(), **_plan_kwargs())


def _build_plan_v01() -> plan_v01.FH1CadencePlanBundleV01:
    return plan_v01.build_fh1_cadence_plan_v01(_slot_specs(), **_plan_kwargs())


def _actual_window(slot_index: int, *, start: datetime, end: datetime) -> bytes:
    return _canonical(
        {
            "schema_version": plan_v01.REQUESTED_WINDOW_V01_SCHEMA_VERSION,
            "plan_id": "example.plan.0",
            "slot_id": f"slot.{slot_index}",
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
    *, marker: str, window_digest: str, started: datetime
) -> tuple[transport_v01.DiscoveryPollTransportManifest, bytes, bytes]:
    raw = _canonical({"event": marker})
    parser_input = raw
    ended = started + timedelta(seconds=2)
    retrieved = ended + timedelta(seconds=1)
    exchange_id = f"exchange-{marker}"
    page_id = f"page-{marker}"
    completed_id = f"completed-{marker}"
    manifest = transport_v01.build_discovery_poll_transport_manifest(
        {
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
            "retry_policy_sha256": _artifact_digest("retry-policy"),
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
        },
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )
    return manifest, raw, parser_input


def _cut(
    plan: plan_v02.FH1CadencePlanBundleV02,
    segments: tuple[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03], ...],
    *,
    plan_digest: str | None = None,
) -> cut_v01.DiscoveryPollCorpusCutBundleV01:
    payload = json.loads(plan.manifest.canonical_json_bytes())
    return cut_v01.build_discovery_poll_corpus_cut_v01(
        segments,
        plan_id=payload["plan_id"],
        plan_manifest_file_sha256=plan_digest or plan.manifest.canonical_file_sha256,
        ledger_id=payload["ledger_id"],
        source_id=payload["source_id"],
        city_id=payload["city_id"],
        source_registration_sha256=payload["source_registration_sha256"],
        query_sha256=payload["query_sha256"],
        poll_interval_sha256=payload["poll_interval_sha256"],
        corpus_cut_at=_text(BASE + timedelta(hours=1)),
    )


def _v01_cut(
    plan: plan_v01.FH1CadencePlanBundleV01,
    segments: tuple[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03], ...],
) -> cut_v01.DiscoveryPollCorpusCutBundleV01:
    payload = json.loads(plan.manifest.canonical_json_bytes())
    return cut_v01.build_discovery_poll_corpus_cut_v01(
        segments,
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


def _fixture() -> tuple[
    plan_v02.FH1CadencePlanBundleV02,
    cut_v01.DiscoveryPollCorpusCutBundleV01,
    tuple[tuple[bytes, segment_v03.DiscoveryPollSegmentManifestV03], ...],
    tuple[tuple[str, bytes, transport_v01.DiscoveryPollTransportManifest], ...],
]:
    plan = _build_plan_v02()
    specifications = (
        (1, BASE, BASE + timedelta(minutes=1)),
        (0, BASE - timedelta(minutes=1), BASE),
    )
    receipts: list[receipt_v02.DiscoveryPollReceiptV02] = []
    mappings: list[tuple[str, bytes, transport_v01.DiscoveryPollTransportManifest]] = []
    previous = receipt_v02.GENESIS_PREVIOUS_RECEIPT_SHA256
    for position, (slot_index, start, end) in enumerate(specifications):
        marker = str(position)
        window = _actual_window(slot_index, start=start, end=end)
        manifest, raw, parser_input = _transport(
            marker=marker,
            window_digest=hashlib.sha256(window).hexdigest(),
            started=BASE + timedelta(seconds=10 * position),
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
    return plan, _cut(plan, segments), segments, tuple(mappings)


def _empty_fixture() -> tuple[
    plan_v02.FH1CadencePlanBundleV02,
    cut_v01.DiscoveryPollCorpusCutBundleV01,
]:
    plan = _build_plan_v02()
    return plan, _cut(plan, ())


def test_nonempty_build_validate_and_v01_wire_regression_are_exact() -> None:
    plan, cut, segments, mappings = _fixture()
    cut_payload = json.loads(cut.manifest.canonical_json_bytes())
    assert cut_payload["plan_manifest_file_sha256"] == (plan.manifest.canonical_file_sha256)

    artifact = bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(plan, cut, segments, mappings)
    raw = artifact.canonical_jsonl_bytes()
    assert type(artifact) is index_v01.FH1CadenceArtifactIndexV01
    assert (
        bridge_v02.validate_fh1_cadence_artifact_index_v02_bridge(
            raw,
            plan=plan,
            corpus_cut=cut,
            segments=segments,
            receipt_artifacts=mappings,
        ).canonical_jsonl_bytes()
        == raw
    )

    v01_plan = _build_plan_v01()
    v01_cut = _v01_cut(v01_plan, segments)
    v01_artifact = index_v01.build_fh1_cadence_artifact_index_v01(
        v01_plan, v01_cut, segments, mappings
    )
    assert v01_artifact.canonical_jsonl_bytes() == raw
    assert (
        index_v01.validate_fh1_cadence_artifact_index_v01(
            raw,
            plan=v01_plan,
            corpus_cut=v01_cut,
            segments=segments,
            receipt_artifacts=mappings,
        ).canonical_jsonl_bytes()
        == raw
    )


def test_empty_cut_emits_only_expected_window_records() -> None:
    plan, cut = _empty_fixture()
    artifact = bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(plan, cut, (), ())
    assert artifact.record_count == plan.manifest.slot_count
    assert all(
        record["artifact_role"] == index_v01.EXPECTED_REQUESTED_WINDOW
        for record in artifact.records
    )
    assert (
        bridge_v02.validate_fh1_cadence_artifact_index_v02_bridge(
            artifact.canonical_jsonl_bytes(),
            plan=plan,
            corpus_cut=cut,
            segments=(),
            receipt_artifacts=(),
        ).canonical_jsonl_bytes()
        == artifact.canonical_jsonl_bytes()
    )


@pytest.mark.parametrize("wrong_digest_kind", ["surrogate", "body"])
def test_surrogate_or_body_digest_cut_is_rejected(wrong_digest_kind: str) -> None:
    plan, _cut_original, segments, mappings = _fixture()
    if wrong_digest_kind == "surrogate":
        wrong_digest = _build_plan_v01().manifest.canonical_file_sha256
    else:
        wrong_digest = plan.manifest.plan_manifest_body_sha256
    wrong_cut = _cut(plan, segments, plan_digest=wrong_digest)
    with pytest.raises(
        bridge_v02.FH1CadenceArtifactIndexV02BridgeError,
        match="original v0.2 plan",
    ):
        bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(plan, wrong_cut, segments, mappings)


def test_segment_or_receipt_artifact_tamper_fails_closed() -> None:
    plan, cut, segments, mappings = _fixture()
    segment_raw, segment_manifest = segments[0]
    tampered_segments = ((segment_raw[:-2] + b"x\n", segment_manifest),)
    with pytest.raises(
        bridge_v02.FH1CadenceArtifactIndexV02BridgeError,
        match="exact replay context",
    ):
        bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
            plan, cut, tampered_segments, mappings
        )

    digest, actual_window, transport_manifest = mappings[0]
    payload = json.loads(actual_window)
    payload["interval_start_at"] = _text(BASE - timedelta(days=1))
    tampered_mappings = (
        (digest, _canonical(payload), transport_manifest),
        mappings[1],
    )
    with pytest.raises(
        bridge_v02.FH1CadenceArtifactIndexV02BridgeError,
        match="receipt artifacts",
    ):
        bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
            plan, cut, segments, tampered_mappings
        )


def test_receipt_mapping_enumeration_is_byte_stable() -> None:
    plan, cut, segments, mappings = _fixture()
    forward = bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(plan, cut, segments, mappings)
    reverse = bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, tuple(reversed(mappings))
    )
    assert reverse.canonical_jsonl_bytes() == forward.canonical_jsonl_bytes()


def test_v01_plan_exact_type_is_rejected() -> None:
    plan, cut, segments, mappings = _fixture()
    v01_plan = _build_plan_v01()
    with pytest.raises(TypeError, match="FH1CadencePlanBundleV02"):
        bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
            v01_plan,  # type: ignore[arg-type]
            cut,
            segments,
            mappings,
        )
    assert type(plan) is plan_v02.FH1CadencePlanBundleV02


def test_private_shadow_drift_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    plan, cut, segments, mappings = _fixture()

    def _return_original_cut(*_args: object, **_kwargs: object) -> object:
        return cut

    monkeypatch.setattr(
        cut_v01,
        "build_discovery_poll_corpus_cut_v01",
        _return_original_cut,
    )
    with pytest.raises(
        bridge_v02.FH1CadenceArtifactIndexV02BridgeError,
        match="does not bind the complete v0.1 surrogate",
    ):
        bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(plan, cut, segments, mappings)


def test_budget_boundaries_preserve_streaming_required_semantics() -> None:
    plan, cut, segments, mappings = _fixture()
    artifact = bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(plan, cut, segments, mappings)
    raw = artifact.canonical_jsonl_bytes()
    resident_preimages = sum(
        len(window) for window in plan.expected_requested_window_file_bytes
    ) + sum(
        len(actual_window) + len(manifest.canonical_json_bytes())
        for _, actual_window, manifest in mappings
    )
    exact_build_budget = resident_preimages + len(raw)
    assert (
        bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
            plan,
            cut,
            segments,
            mappings,
            in_memory_budget_bytes=exact_build_budget,
        ).canonical_jsonl_bytes()
        == raw
    )
    with pytest.raises(index_v01.FH1CadenceArtifactIndexStreamingRequired) as build_exc:
        bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
            plan,
            cut,
            segments,
            mappings,
            in_memory_budget_bytes=exact_build_budget - 1,
        )
    assert build_exc.value.required_bytes == exact_build_budget

    exact_validation_budget = resident_preimages + 2 * len(raw)
    assert (
        bridge_v02.validate_fh1_cadence_artifact_index_v02_bridge(
            raw,
            plan=plan,
            corpus_cut=cut,
            segments=segments,
            receipt_artifacts=mappings,
            in_memory_budget_bytes=exact_validation_budget,
        ).canonical_jsonl_bytes()
        == raw
    )
    with pytest.raises(index_v01.FH1CadenceArtifactIndexStreamingRequired) as validation_exc:
        bridge_v02.validate_fh1_cadence_artifact_index_v02_bridge(
            raw,
            plan=plan,
            corpus_cut=cut,
            segments=segments,
            receipt_artifacts=mappings,
            in_memory_budget_bytes=exact_validation_budget - 1,
        )
    assert validation_exc.value.required_bytes == exact_validation_budget


def test_validation_rejects_canonical_artifact_index_tamper() -> None:
    plan, cut, segments, mappings = _fixture()
    artifact = bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(plan, cut, segments, mappings)
    records = [dict(record) for record in artifact.records]
    records[0]["artifact_file_sha256"] = _digest("wrong-index-artifact")
    tampered = b"".join(_canonical(record) for record in records)
    with pytest.raises(
        bridge_v02.FH1CadenceArtifactIndexV02BridgeError,
        match="supplied artifact index",
    ):
        bridge_v02.validate_fh1_cadence_artifact_index_v02_bridge(
            tampered,
            plan=plan,
            corpus_cut=cut,
            segments=segments,
            receipt_artifacts=mappings,
        )
