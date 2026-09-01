from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_discovery_poll_ledger as ledger
from cascade_pinn.evaluation import fh1_transport_page_manifest as transport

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


def _resign(payload: dict[str, object]) -> bytes:
    body = copy.deepcopy(payload)
    body.pop("manifest_sha256", None)
    result = dict(body)
    result["manifest_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def _resign_receipt(payload: dict[str, object]) -> bytes:
    body = copy.deepcopy(payload)
    body.pop("receipt_sha256", None)
    result = dict(body)
    result["receipt_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def _text(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _request(*, locator: str = "page-0") -> dict[str, object]:
    return {
        "authentication_class": "NONE",
        "body_semantics_sha256": _digest("body-semantics"),
        "content_negotiation_sha256": _digest("content-negotiation"),
        "credential_epoch_id": None,
        "endpoint_id": "events",
        "locator_sha256": _digest(locator),
        "method": "GET",
        "path_template_sha256": _digest("path-template"),
        "public_query_sha256": _digest("query"),
        "requested_window_sha256": _digest("window"),
        "timeout_milliseconds": 2_000,
    }


def _case(
    status: ledger.DiscoveryPollStatus = ledger.DiscoveryPollStatus.SUCCESS_ROWS,
) -> tuple[dict[str, object], bytes, bytes]:
    raw = b'{"id":1}\n'
    parser_input = b'{"id":1}\n'
    http_status: int | None = 200
    exchange_failure: str | None = None
    failure: str | None = None
    body_state = "TRANSFER_COMPLETE_NONEMPTY"
    parsed_rows = 1
    pagination_complete = True
    schema = ledger.SchemaConformance.CONFORMS.value
    contribution = "STRUCTURAL_ROWS_ONLY"
    completed = True
    accepted = True
    closure_state = "DECLARED_COMPLETE"
    closure_class = "SINGLE_PAGE_TERMINUS"

    if status is ledger.DiscoveryPollStatus.SUCCESS_ZERO:
        raw = parser_input = b"[]\n"
        parsed_rows = 0
        contribution = "STRUCTURAL_ZERO_ROWS_ONLY"
    elif status is ledger.DiscoveryPollStatus.OUTAGE:
        raw = b"server error"
        parser_input = b""
        http_status = 500
        parsed_rows = 0
        pagination_complete = completed = accepted = False
        schema = ledger.SchemaConformance.UNKNOWN.value
        failure = _digest("outage")
        contribution = "NONE"
        closure_state = "DECLARED_NOT_EVALUABLE"
        closure_class = "NOT_EVALUABLE_WITHOUT_NEXT_LOCATOR"
    elif status is ledger.DiscoveryPollStatus.TRUNCATED:
        raw = b'{"id":1'
        parser_input = b""
        body_state = "TRANSFER_PARTIAL"
        exchange_failure = _digest("partial-transfer")
        pagination_complete = completed = accepted = False
        schema = ledger.SchemaConformance.UNKNOWN.value
        failure = _digest("truncated")
        contribution = "NONE"
        closure_state = "DECLARED_INCOMPLETE"
        closure_class = "INCOMPLETE_WITHOUT_NEXT_LOCATOR"
    elif status is ledger.DiscoveryPollStatus.SCHEMA_CHANGE:
        accepted = False
        schema = ledger.SchemaConformance.DRIFT.value
        failure = _digest("schema-change")
        contribution = "NONE"
    elif status is ledger.DiscoveryPollStatus.PARSE_FAILURE:
        parsed_rows = 0
        accepted = False
        schema = ledger.SchemaConformance.UNKNOWN.value
        failure = _digest("parse-failure")
        contribution = "NONE"
    elif status is ledger.DiscoveryPollStatus.ACCESS_DENIED:
        raw = b"denied"
        parser_input = b""
        http_status = 403
        parsed_rows = 0
        pagination_complete = completed = accepted = False
        schema = ledger.SchemaConformance.UNKNOWN.value
        failure = _digest("access-denied")
        contribution = "NONE"
        closure_state = "DECLARED_NOT_EVALUABLE"
        closure_class = "NOT_EVALUABLE_WITHOUT_NEXT_LOCATOR"
    elif status is ledger.DiscoveryPollStatus.REQUEST_REJECTED:
        raw = b"bad request"
        parser_input = b""
        http_status = 400
        parsed_rows = 0
        pagination_complete = completed = accepted = False
        schema = ledger.SchemaConformance.UNKNOWN.value
        failure = _digest("request-rejected")
        contribution = "NONE"
        closure_state = "DECLARED_NOT_EVALUABLE"
        closure_class = "NOT_EVALUABLE_WITHOUT_NEXT_LOCATOR"

    started = BASE
    ended = BASE + timedelta(seconds=2)
    exchange = {
        "body_state": body_state,
        "ended_at": _text(ended),
        "exchange_id": "exchange-0",
        "exchange_sequence": 0,
        "header_evidence": [],
        "http_status_code": http_status,
        "logical_page_id": "page-0",
        "outcome": "HTTP_RESPONSE",
        "raw_body_byte_count": len(raw),
        "raw_body_offset": 0,
        "raw_body_sha256": hashlib.sha256(raw).hexdigest(),
        "redirect_decision_sha256": None,
        "redirected_from_exchange_id": None,
        "request_witness": _request(),
        "started_at": _text(started),
        "transport_failure_sha256": exchange_failure,
    }
    logical_page = {
        "exchange_ids": ["exchange-0"],
        "logical_page_id": "page-0",
        "logical_page_sequence": 0,
        "predecessor_logical_page_id": None,
        "predecessor_transition_sha256": None,
        "request_locator_sha256": _digest("page-0"),
        "schema_parsed_row_count": parsed_rows,
        "terminal_exchange_id": "exchange-0",
    }
    completed_pages: list[dict[str, object]] = []
    if completed:
        completed_pages.append(
            {
                "completed_page_id": "completed-0",
                "completion_sequence": 0,
                "completion_witness_sha256": _digest("completion-0"),
                "logical_page_id": "page-0",
                "parser_input_byte_count": len(parser_input),
                "parser_input_offset": 0,
                "parser_input_sha256": hashlib.sha256(parser_input).hexdigest(),
                "schema_parsed_row_count": parsed_rows,
                "terminal_exchange_id": "exchange-0",
            }
        )
    accepted_pages: list[dict[str, object]] = []
    if accepted:
        accepted_pages.append(
            {
                "acceptance_sequence": 0,
                "acceptance_witness_sha256": _digest("acceptance-0"),
                "accepted_page_id": "accepted-0",
                "accepted_row_count": parsed_rows,
                "completed_page_id": "completed-0",
            }
        )
    fields: dict[str, object] = {
        "accepted_pages": accepted_pages,
        "city_id": "example_city",
        "clock_provenance_sha256": _digest("clock"),
        "collector_sha256": _digest("collector"),
        "completed_at": _text(ended),
        "completed_pages": completed_pages,
        "exchanges": [exchange],
        "failure_detail_sha256": failure,
        "header_redaction_spec_sha256": _digest("header-redaction"),
        "http_status_code": http_status,
        "ledger_id": "example.discovery",
        "logical_pages": [logical_page],
        "pagination_closure": {
            "closure_evidence_class": closure_class,
            "closure_evidence_sha256": _digest("closure"),
            "closure_state": closure_state,
            "next_locator_sha256": None,
            "terminal_logical_page_id": "page-0",
        },
        "pagination_complete": pagination_complete,
        "pagination_mode": "SINGLE_PAGE",
        "pagination_spec_sha256": _digest("pagination-spec"),
        "parser_input_derivation_sha256": _digest("parser-input-derivation"),
        "parser_input_layer": transport.PARSER_INPUT_LAYER,
        "parser_sha256": _digest("parser"),
        "poll_interval_sha256": _digest("poll-interval"),
        "query_sha256": _digest("query"),
        "raw_bundle_capture_layer": transport.RAW_BUNDLE_CAPTURE_LAYER,
        "requested_window_sha256": _digest("window"),
        "retrieved_at": _text(ended + timedelta(seconds=1)),
        "retry_edges": [],
        "retry_policy_sha256": _digest("retry-policy"),
        "sample_contribution": contribution,
        "schema_conformance": schema,
        "source_id": "example.events",
        "source_registration_sha256": _digest("registration"),
        "source_schema_sha256": _digest("source-schema"),
        "source_updated_at": _text(BASE - timedelta(seconds=1)),
        "started_at": _text(started),
        "status": status.value,
        "terminal_exchange_id": "exchange-0",
        "transport_manifest_id": "attempt-0",
    }
    return fields, raw, parser_input


def _build(
    status: ledger.DiscoveryPollStatus = ledger.DiscoveryPollStatus.SUCCESS_ROWS,
) -> tuple[transport.DiscoveryPollTransportManifest, bytes, bytes]:
    fields, raw, parser_input = _case(status)
    return (
        transport.build_discovery_poll_transport_manifest(
            fields,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        ),
        raw,
        parser_input,
    )


def _partial_then_500_case() -> tuple[dict[str, object], bytes, bytes]:
    fields, _raw, _parser = _case(ledger.DiscoveryPollStatus.OUTAGE)
    partial = b'{"id":'
    error = b"server error"
    first = copy.deepcopy(fields["exchanges"][0])
    first.update(
        {
            "body_state": "TRANSFER_PARTIAL",
            "ended_at": _text(BASE + timedelta(seconds=1)),
            "http_status_code": 200,
            "raw_body_byte_count": len(partial),
            "raw_body_sha256": hashlib.sha256(partial).hexdigest(),
            "transport_failure_sha256": _digest("partial-success"),
        }
    )
    second = copy.deepcopy(first)
    second.update(
        {
            "body_state": "TRANSFER_COMPLETE_NONEMPTY",
            "ended_at": _text(BASE + timedelta(seconds=2)),
            "exchange_id": "exchange-1",
            "exchange_sequence": 1,
            "http_status_code": 500,
            "raw_body_byte_count": len(error),
            "raw_body_offset": len(partial),
            "raw_body_sha256": hashlib.sha256(error).hexdigest(),
            "started_at": _text(BASE + timedelta(seconds=1)),
            "transport_failure_sha256": None,
        }
    )
    fields["exchanges"] = [first, second]
    fields["logical_pages"][0]["exchange_ids"] = ["exchange-0", "exchange-1"]
    fields["logical_pages"][0]["terminal_exchange_id"] = "exchange-1"
    fields["retry_edges"] = [
        {
            "decision_artifact_sha256": _digest("retry-decision"),
            "from_exchange_id": "exchange-0",
            "reason": "PARTIAL_TRANSFER",
            "retry_id": "retry-0",
            "retry_sequence": 0,
            "scheduled_delay_milliseconds": 0,
            "to_exchange_id": "exchange-1",
        }
    ]
    fields["completed_at"] = second["ended_at"]
    fields["failure_detail_sha256"] = _digest("partial-then-500")
    fields["http_status_code"] = 500
    fields["pagination_closure"]["closure_evidence_class"] = (
        "INCOMPLETE_WITHOUT_NEXT_LOCATOR"
    )
    fields["pagination_closure"]["closure_state"] = "DECLARED_INCOMPLETE"
    fields["sample_contribution"] = "NONE"
    fields["schema_conformance"] = ledger.SchemaConformance.UNKNOWN.value
    fields["status"] = ledger.DiscoveryPollStatus.TRUNCATED.value
    fields["terminal_exchange_id"] = "exchange-1"
    return fields, partial + error, b""


def _redirect_success_case() -> tuple[dict[str, object], bytes, bytes]:
    fields, raw, parser_input = _case()
    success = copy.deepcopy(fields["exchanges"][0])
    redirect = copy.deepcopy(success)
    redirect.update(
        {
            "body_state": "TRANSFER_COMPLETE_EMPTY",
            "ended_at": _text(BASE + timedelta(seconds=1)),
            "header_evidence": [
                {
                    "name": "location",
                    "occurrence_index": 0,
                    "redacted_artifact_sha256": _digest("redacted-location"),
                }
            ],
            "http_status_code": 302,
            "raw_body_byte_count": 0,
            "raw_body_sha256": hashlib.sha256(b"").hexdigest(),
        }
    )
    success.update(
        {
            "ended_at": _text(BASE + timedelta(seconds=2)),
            "exchange_id": "exchange-1",
            "exchange_sequence": 1,
            "redirect_decision_sha256": _digest("redirect-decision"),
            "redirected_from_exchange_id": "exchange-0",
            "request_witness": _request(locator="redirect-target"),
            "started_at": _text(BASE + timedelta(seconds=1)),
        }
    )
    fields["exchanges"] = [redirect, success]
    fields["logical_pages"][0]["exchange_ids"] = ["exchange-0", "exchange-1"]
    fields["logical_pages"][0]["terminal_exchange_id"] = "exchange-1"
    fields["completed_pages"][0]["terminal_exchange_id"] = "exchange-1"
    fields["completed_at"] = success["ended_at"]
    fields["terminal_exchange_id"] = "exchange-1"
    return fields, raw, parser_input


def _two_page_case() -> tuple[dict[str, object], bytes, bytes]:
    fields, first_raw, first_parser = _case()
    second_raw = b'{"id":2}\n'
    second_parser = b'{"id":2}\n'
    second_exchange = copy.deepcopy(fields["exchanges"][0])
    second_exchange.update(
        {
            "ended_at": _text(BASE + timedelta(seconds=4)),
            "exchange_id": "exchange-1",
            "exchange_sequence": 1,
            "logical_page_id": "page-1",
            "raw_body_byte_count": len(second_raw),
            "raw_body_offset": len(first_raw),
            "raw_body_sha256": hashlib.sha256(second_raw).hexdigest(),
            "request_witness": _request(locator="page-1"),
            "started_at": _text(BASE + timedelta(seconds=2)),
        }
    )
    second_page = {
        "exchange_ids": ["exchange-1"],
        "logical_page_id": "page-1",
        "logical_page_sequence": 1,
        "predecessor_logical_page_id": "page-0",
        "predecessor_transition_sha256": _digest("page-transition-1"),
        "request_locator_sha256": _digest("page-1"),
        "schema_parsed_row_count": 1,
        "terminal_exchange_id": "exchange-1",
    }
    second_completed = {
        "completed_page_id": "completed-1",
        "completion_sequence": 1,
        "completion_witness_sha256": _digest("completion-1"),
        "logical_page_id": "page-1",
        "parser_input_byte_count": len(second_parser),
        "parser_input_offset": len(first_parser),
        "parser_input_sha256": hashlib.sha256(second_parser).hexdigest(),
        "schema_parsed_row_count": 1,
        "terminal_exchange_id": "exchange-1",
    }
    second_accepted = {
        "acceptance_sequence": 1,
        "acceptance_witness_sha256": _digest("acceptance-1"),
        "accepted_page_id": "accepted-1",
        "accepted_row_count": 1,
        "completed_page_id": "completed-1",
    }
    fields["exchanges"].append(second_exchange)
    fields["logical_pages"].append(second_page)
    fields["completed_pages"].append(second_completed)
    fields["accepted_pages"].append(second_accepted)
    fields["completed_at"] = second_exchange["ended_at"]
    fields["retrieved_at"] = _text(BASE + timedelta(seconds=5))
    fields["pagination_mode"] = "OFFSET"
    fields["pagination_closure"]["closure_evidence_class"] = "NO_NEXT_LOCATOR"
    fields["pagination_closure"]["terminal_logical_page_id"] = "page-1"
    fields["terminal_exchange_id"] = "exchange-1"
    return fields, first_raw + second_raw, first_parser + second_parser


def _payload(manifest: transport.DiscoveryPollTransportManifest) -> dict[str, object]:
    return json.loads(manifest.canonical_json_bytes())


def _receipt(
    manifest: transport.DiscoveryPollTransportManifest,
    raw: bytes,
    *,
    transport_manifest_sha256: str | None = None,
) -> ledger.DiscoveryPollReceipt:
    payload = _payload(manifest)
    return ledger.build_discovery_poll_receipt(
        ledger_id=str(payload["ledger_id"]),
        source_id=str(payload["source_id"]),
        city_id=str(payload["city_id"]),
        source_registration_sha256=str(payload["source_registration_sha256"]),
        poll_sequence=0,
        previous_receipt_sha256=ledger.GENESIS_PREVIOUS_RECEIPT_SHA256,
        query_sha256=str(payload["query_sha256"]),
        poll_interval_sha256=str(payload["poll_interval_sha256"]),
        requested_window_sha256=str(payload["requested_window_sha256"]),
        started_at=datetime.fromisoformat(str(payload["started_at"]).replace("Z", "+00:00")),
        completed_at=datetime.fromisoformat(
            str(payload["completed_at"]).replace("Z", "+00:00")
        ),
        retrieved_at=datetime.fromisoformat(
            str(payload["retrieved_at"]).replace("Z", "+00:00")
        ),
        ledger_observed_at=datetime.fromisoformat(
            str(payload["retrieved_at"]).replace("Z", "+00:00")
        )
        + timedelta(seconds=1),
        source_updated_at=datetime.fromisoformat(
            str(payload["source_updated_at"]).replace("Z", "+00:00")
        ),
        status=ledger.DiscoveryPollStatus(str(payload["status"])),
        http_status_code=payload["http_status_code"],
        page_count=int(payload["completed_page_count"]),
        row_count=int(payload["schema_parsed_row_count"]),
        pagination_complete=bool(payload["pagination_complete"]),
        raw_response_bytes=raw,
        source_schema_sha256=str(payload["source_schema_sha256"]),
        schema_conformance=ledger.SchemaConformance(str(payload["schema_conformance"])),
        parser_sha256=str(payload["parser_sha256"]),
        clock_provenance_sha256=str(payload["clock_provenance_sha256"]),
        transport_manifest_sha256=(
            hashlib.sha256(manifest.canonical_json_bytes()).hexdigest()
            if transport_manifest_sha256 is None
            else transport_manifest_sha256
        ),
        failure_detail_sha256=payload["failure_detail_sha256"],
    )


@pytest.mark.parametrize("status", list(ledger.DiscoveryPollStatus))
def test_all_eight_statuses_are_structurally_distinct_and_replay(
    status: ledger.DiscoveryPollStatus,
) -> None:
    manifest, raw, parser_input = _build(status)
    payload = _payload(manifest)

    transport.validate_discovery_poll_transport_manifest_bundles(
        manifest,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )
    assert payload["status"] == status.value
    assert payload["sample_contribution"] == (
        "STRUCTURAL_ROWS_ONLY"
        if status is ledger.DiscoveryPollStatus.SUCCESS_ROWS
        else (
            "STRUCTURAL_ZERO_ROWS_ONLY"
            if status is ledger.DiscoveryPollStatus.SUCCESS_ZERO
            else "NONE"
        )
    )


def test_builder_mechanically_derives_all_counts_and_both_bundle_digests() -> None:
    manifest, raw, parser_input = _build()
    payload = _payload(manifest)

    assert payload["exchange_count"] == 1
    assert payload["instantiated_logical_page_count"] == 1
    assert payload["retry_edge_count"] == 0
    assert payload["completed_page_count"] == 1
    assert payload["accepted_page_count"] == 1
    assert payload["schema_parsed_row_count"] == 1
    assert payload["accepted_row_count"] == 1
    assert payload["raw_bundle_sha256"] == hashlib.sha256(raw).hexdigest()
    assert payload["parser_input_sha256"] == hashlib.sha256(parser_input).hexdigest()


def test_canonical_file_digest_is_distinct_from_internal_self_hash_and_bridge_uses_file() -> None:
    manifest, raw, parser_input = _build()
    payload = _payload(manifest)
    full_digest = hashlib.sha256(manifest.canonical_json_bytes()).hexdigest()
    receipt = _receipt(manifest, raw)

    assert payload["manifest_sha256"] != full_digest
    assert manifest.canonical_file_sha256 == full_digest
    transport.validate_discovery_poll_transport_manifest_against_poll_receipt(
        manifest,
        receipt=receipt,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )


def test_bundle_validator_detects_raw_and_parser_slice_mutation() -> None:
    manifest, raw, parser_input = _build()
    with pytest.raises(transport.TransportPageManifestError, match="raw bundle"):
        transport.validate_discovery_poll_transport_manifest_bundles(
            manifest,
            raw_bundle_bytes=b"X" + raw[1:],
            parser_input_bytes=parser_input,
        )
    with pytest.raises(transport.TransportPageManifestError, match="parser-input"):
        transport.validate_discovery_poll_transport_manifest_bundles(
            manifest,
            raw_bundle_bytes=raw,
            parser_input_bytes=b"X" + parser_input[1:],
        )


def test_attempt_clock_boundaries_equal_first_start_and_last_end() -> None:
    manifest, _raw, _parser = _build()
    payload = _payload(manifest)
    payload["started_at"] = _text(BASE - timedelta(microseconds=1))
    with pytest.raises(transport.TransportPageManifestError, match="attempt start"):
        transport.load_discovery_poll_transport_manifest(_resign(payload))


def test_success_zero_is_only_a_structural_zero_row_declaration() -> None:
    manifest, _raw, _parser = _build(ledger.DiscoveryPollStatus.SUCCESS_ZERO)
    payload = _payload(manifest)
    assert payload["schema_parsed_row_count"] == 0
    assert payload["accepted_row_count"] == 0
    assert "event" not in payload
    assert "incident" not in payload


def test_repeated_allowlisted_headers_preserve_zero_based_occurrences() -> None:
    fields, raw, parser_input = _case()
    fields["exchanges"][0]["header_evidence"] = [
        {
            "name": "link",
            "occurrence_index": 0,
            "redacted_artifact_sha256": _digest("link-0"),
        },
        {
            "name": "link",
            "occurrence_index": 1,
            "redacted_artifact_sha256": _digest("link-1"),
        },
    ]
    manifest = transport.build_discovery_poll_transport_manifest(
        fields,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )
    assert len(_payload(manifest)["exchanges"][0]["header_evidence"]) == 2

    for bad_occurrences in ([1, 2], [0, 0], [1, 0]):
        bad = copy.deepcopy(fields)
        for item, occurrence in zip(
            bad["exchanges"][0]["header_evidence"], bad_occurrences, strict=True
        ):
            item["occurrence_index"] = occurrence
        with pytest.raises(transport.TransportPageManifestError, match="occurrence"):
            transport.build_discovery_poll_transport_manifest(
                bad,
                raw_bundle_bytes=raw,
                parser_input_bytes=parser_input,
            )


def test_request_and_header_exact_schemas_reject_secret_bearing_fields() -> None:
    fields, raw, parser_input = _case()
    fields["exchanges"][0]["request_witness"]["url"] = "https://secret.invalid/token"
    with pytest.raises(transport.TransportPageManifestError, match="schema"):
        transport.build_discovery_poll_transport_manifest(
            fields,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )

    fields, raw, parser_input = _case()
    fields["exchanges"][0]["header_evidence"] = [
        {
            "name": "authorization",
            "occurrence_index": 0,
            "redacted_artifact_sha256": _digest("must-not-be-accepted"),
        }
    ]
    with pytest.raises(transport.TransportPageManifestError, match="allowlisted"):
        transport.build_discovery_poll_transport_manifest(
            fields,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )


def test_redirect_requires_redacted_location_decision_and_causal_clock() -> None:
    fields, raw, parser_input = _redirect_success_case()
    transport.build_discovery_poll_transport_manifest(
        fields,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )

    no_location = copy.deepcopy(fields)
    no_location["exchanges"][0]["header_evidence"] = []
    with pytest.raises(transport.TransportPageManifestError, match="Location"):
        transport.build_discovery_poll_transport_manifest(
            no_location,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )

    no_decision = copy.deepcopy(fields)
    no_decision["exchanges"][1]["redirect_decision_sha256"] = None
    with pytest.raises(transport.TransportPageManifestError, match="decision"):
        transport.build_discovery_poll_transport_manifest(
            no_decision,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )

    clock_reversal = copy.deepcopy(fields)
    clock_reversal["exchanges"][1]["started_at"] = _text(
        BASE + timedelta(milliseconds=999)
    )
    with pytest.raises(transport.TransportPageManifestError, match="predecessor ends"):
        transport.build_discovery_poll_transport_manifest(
            clock_reversal,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )


def test_retry_requires_every_request_semantic_field_and_scheduled_clock() -> None:
    fields, raw, parser_input = _partial_then_500_case()
    transport.build_discovery_poll_transport_manifest(
        fields,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )

    drift = copy.deepcopy(fields)
    drift["exchanges"][1]["request_witness"]["method"] = "POST"
    with pytest.raises(transport.TransportPageManifestError, match="semantics"):
        transport.build_discovery_poll_transport_manifest(
            drift,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )

    early = copy.deepcopy(fields)
    early["retry_edges"][0]["scheduled_delay_milliseconds"] = 1
    with pytest.raises(transport.TransportPageManifestError, match="scheduled"):
        transport.build_discovery_poll_transport_manifest(
            early,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )


def test_retry_sequence_must_follow_causal_exchange_order() -> None:
    fields, raw, parser_input = _partial_then_500_case()
    third_raw = b"second server error"
    third = copy.deepcopy(fields["exchanges"][1])
    third.update(
        {
            "ended_at": _text(BASE + timedelta(seconds=3)),
            "exchange_id": "exchange-2",
            "exchange_sequence": 2,
            "raw_body_byte_count": len(third_raw),
            "raw_body_offset": len(raw),
            "raw_body_sha256": hashlib.sha256(third_raw).hexdigest(),
            "started_at": _text(BASE + timedelta(seconds=2)),
        }
    )
    fields["exchanges"].append(third)
    fields["logical_pages"][0]["exchange_ids"].append("exchange-2")
    fields["logical_pages"][0]["terminal_exchange_id"] = "exchange-2"
    fields["retry_edges"] = [
        {
            "decision_artifact_sha256": _digest("retry-decision-1"),
            "from_exchange_id": "exchange-1",
            "reason": "HTTP_STATUS",
            "retry_id": "retry-1",
            "retry_sequence": 0,
            "scheduled_delay_milliseconds": 0,
            "to_exchange_id": "exchange-2",
        },
        {
            **fields["retry_edges"][0],
            "retry_sequence": 1,
        },
    ]
    fields["completed_at"] = third["ended_at"]
    fields["retrieved_at"] = _text(BASE + timedelta(seconds=4))
    fields["terminal_exchange_id"] = "exchange-2"

    with pytest.raises(transport.TransportPageManifestError, match="causal exchange"):
        transport.build_discovery_poll_transport_manifest(
            fields,
            raw_bundle_bytes=raw + third_raw,
            parser_input_bytes=parser_input,
        )


def test_partial_success_then_500_is_retained_but_receipt_v01_bridge_fails_closed() -> None:
    fields, raw, parser_input = _partial_then_500_case()
    manifest = transport.build_discovery_poll_transport_manifest(
        fields,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )
    unrelated_manifest, unrelated_raw, _ = _build()
    receipt = _receipt(unrelated_manifest, unrelated_raw)

    assert _payload(manifest)["status"] == ledger.DiscoveryPollStatus.TRUNCATED.value
    with pytest.raises(
        transport.TransportPageManifestError,
        match="UNREPRESENTABLE_BY_RECEIPT_V0.1",
    ):
        transport.validate_discovery_poll_transport_manifest_against_poll_receipt(
            manifest,
            receipt=receipt,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )

    downgraded = copy.deepcopy(fields)
    downgraded["status"] = ledger.DiscoveryPollStatus.OUTAGE.value
    with pytest.raises(transport.TransportPageManifestError, match="zero-progress"):
        transport.build_discovery_poll_transport_manifest(
            downgraded,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )


def test_partial_500_error_body_remains_zero_progress_outage() -> None:
    fields, raw, parser_input = _case(ledger.DiscoveryPollStatus.OUTAGE)
    fields["exchanges"][0]["body_state"] = "TRANSFER_PARTIAL"
    fields["exchanges"][0]["transport_failure_sha256"] = _digest("partial-error-body")
    manifest = transport.build_discovery_poll_transport_manifest(
        fields,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )
    assert _payload(manifest)["status"] == ledger.DiscoveryPollStatus.OUTAGE.value


def test_schema_change_bridge_uses_schema_parsed_not_accepted_rows() -> None:
    manifest, raw, parser_input = _build(ledger.DiscoveryPollStatus.SCHEMA_CHANGE)
    payload = _payload(manifest)
    receipt = _receipt(manifest, raw)

    assert payload["schema_parsed_row_count"] == 1
    assert payload["accepted_row_count"] == 0
    transport.validate_discovery_poll_transport_manifest_against_poll_receipt(
        manifest,
        receipt=receipt,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )


@pytest.mark.parametrize("status", list(ledger.DiscoveryPollStatus))
def test_every_receipt_v01_representable_status_bridges_exactly(
    status: ledger.DiscoveryPollStatus,
) -> None:
    manifest, raw, parser_input = _build(status)
    transport.validate_discovery_poll_transport_manifest_against_poll_receipt(
        manifest,
        receipt=_receipt(manifest, raw),
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )


def test_bridge_rejects_internal_self_hash_in_place_of_full_file_digest() -> None:
    manifest, raw, parser_input = _build()
    receipt = _receipt(
        manifest,
        raw,
        transport_manifest_sha256=manifest.manifest_sha256,
    )
    with pytest.raises(transport.TransportPageManifestError, match="full-file"):
        transport.validate_discovery_poll_transport_manifest_against_poll_receipt(
            manifest,
            receipt=receipt,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )


@pytest.mark.parametrize(
    ("receipt_field", "replacement"),
    [
        ("ledger_id", "other.ledger"),
        ("source_id", "other.source"),
        ("city_id", "other_city"),
        ("source_registration_sha256", _digest("other-registration")),
        ("query_sha256", _digest("other-query")),
        ("poll_interval_sha256", _digest("other-cadence")),
        ("requested_window_sha256", _digest("other-window")),
        ("parser_sha256", _digest("other-parser")),
        ("source_schema_sha256", _digest("other-schema")),
        ("clock_provenance_sha256", _digest("other-clock")),
    ],
)
def test_bridge_rejects_each_fixed_receipt_identity_drift(
    receipt_field: str,
    replacement: str,
) -> None:
    manifest, raw, parser_input = _build()
    receipt = _receipt(manifest, raw)
    receipt_payload = json.loads(receipt.canonical_json_bytes())
    receipt_payload[receipt_field] = replacement
    changed = ledger.load_discovery_poll_receipt(_resign_receipt(receipt_payload))

    with pytest.raises(transport.TransportPageManifestError, match=receipt_field):
        transport.validate_discovery_poll_transport_manifest_against_poll_receipt(
            manifest,
            receipt=changed,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )


def test_manifest_rejects_raw_offset_gap_even_when_resigned() -> None:
    manifest, _raw, _parser_input = _build()
    payload = _payload(manifest)
    payload["exchanges"][0]["raw_body_offset"] = 1
    with pytest.raises(transport.TransportPageManifestError, match="offsets"):
        transport.load_discovery_poll_transport_manifest(_resign(payload))


def test_not_evaluable_is_valid_for_zero_progress_and_schema_failure_not_parse_failure() -> None:
    for status in (
        ledger.DiscoveryPollStatus.OUTAGE,
        ledger.DiscoveryPollStatus.ACCESS_DENIED,
        ledger.DiscoveryPollStatus.REQUEST_REJECTED,
    ):
        _build(status)

    schema_fields, schema_raw, _ = _case(ledger.DiscoveryPollStatus.OUTAGE)
    schema_fields["exchanges"][0]["http_status_code"] = 200
    schema_fields["failure_detail_sha256"] = _digest("schema-not-evaluable")
    schema_fields["http_status_code"] = 200
    schema_fields["schema_conformance"] = ledger.SchemaConformance.DRIFT.value
    schema_fields["status"] = ledger.DiscoveryPollStatus.SCHEMA_CHANGE.value
    transport.build_discovery_poll_transport_manifest(
        schema_fields,
        raw_bundle_bytes=schema_raw,
        parser_input_bytes=b"",
    )

    fields, raw, parser_input = _case(ledger.DiscoveryPollStatus.PARSE_FAILURE)
    fields["pagination_complete"] = False
    fields["pagination_closure"]["closure_state"] = "DECLARED_NOT_EVALUABLE"
    fields["pagination_closure"]["closure_evidence_class"] = (
        "NOT_EVALUABLE_WITHOUT_NEXT_LOCATOR"
    )
    with pytest.raises(transport.TransportPageManifestError, match="status summary"):
        transport.build_discovery_poll_transport_manifest(
            fields,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )


def test_canonical_loader_rejects_duplicate_nonfinite_cr_pretty_and_bad_self_hash() -> None:
    manifest, _raw, _parser_input = _build()
    raw = manifest.canonical_json_bytes()
    duplicate = raw.replace(b"{", b'{"city_id":"duplicate",', 1)
    with pytest.raises(transport.TransportPageManifestError, match="duplicate"):
        transport.load_discovery_poll_transport_manifest(duplicate)

    nonfinite = raw.replace(b'"accepted_page_count":1', b'"accepted_page_count":NaN')
    with pytest.raises(transport.TransportPageManifestError, match="non-finite"):
        transport.load_discovery_poll_transport_manifest(nonfinite)
    with pytest.raises(transport.TransportPageManifestError, match="LF-terminated"):
        transport.load_discovery_poll_transport_manifest(raw[:-1] + b"\r\n")

    payload = _payload(manifest)
    pretty = json.dumps(payload, indent=2, sort_keys=True).encode() + b"\n"
    with pytest.raises(transport.TransportPageManifestError, match="one bounded"):
        transport.load_discovery_poll_transport_manifest(pretty)
    payload["city_id"] = "changed"
    with pytest.raises(transport.TransportPageManifestError, match="self-hash"):
        transport.load_discovery_poll_transport_manifest(_canonical(payload))


def test_manifest_factory_is_exact_type_immutable_and_bounded() -> None:
    manifest, _raw, _parser_input = _build()
    with pytest.raises(TypeError, match="factory-issued"):
        transport.DiscoveryPollTransportManifest()
    with pytest.raises(AttributeError, match="immutable"):
        manifest._canonical_bytes = b"tamper"

    fields, raw, parser_input = _case()
    fields["exchanges"] = tuple(fields["exchanges"])
    with pytest.raises(TypeError, match="exact list"):
        transport.build_discovery_poll_transport_manifest(
            fields,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )

    fields, raw, parser_input = _case()
    fields["exchanges"] = [None] * (transport.MAX_EXCHANGES_PER_ATTEMPT + 1)
    with pytest.raises(transport.TransportPageManifestError, match="item cap"):
        transport.build_discovery_poll_transport_manifest(
            fields,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )


def test_two_page_complete_manifest_and_page_prefix_invariants() -> None:
    fields, raw, parser_input = _two_page_case()
    manifest = transport.build_discovery_poll_transport_manifest(
        fields,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )
    assert _payload(manifest)["instantiated_logical_page_count"] == 2

    single_page = copy.deepcopy(fields)
    single_page["pagination_mode"] = "SINGLE_PAGE"
    single_page["pagination_closure"]["closure_evidence_class"] = (
        "SINGLE_PAGE_TERMINUS"
    )
    with pytest.raises(transport.TransportPageManifestError, match="exactly one"):
        transport.build_discovery_poll_transport_manifest(
            single_page,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )

    skipped_completion = copy.deepcopy(fields)
    skipped_completion["completed_pages"] = [skipped_completion["completed_pages"][1]]
    skipped_completion["completed_pages"][0]["completion_sequence"] = 0
    skipped_completion["completed_pages"][0]["parser_input_offset"] = 0
    skipped_completion["accepted_pages"] = []
    with pytest.raises(transport.TransportPageManifestError, match="logical-page prefix"):
        transport.build_discovery_poll_transport_manifest(
            skipped_completion,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input[len(parser_input) // 2 :],
        )

    skipped_acceptance = copy.deepcopy(fields)
    skipped_acceptance["accepted_pages"] = [skipped_acceptance["accepted_pages"][1]]
    skipped_acceptance["accepted_pages"][0]["acceptance_sequence"] = 0
    with pytest.raises(transport.TransportPageManifestError, match="completed-page prefix"):
        transport.build_discovery_poll_transport_manifest(
            skipped_acceptance,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )


def test_complete_closure_cannot_leave_an_instantiated_page_uncompleted() -> None:
    fields, raw, parser_input = _two_page_case()
    fields["completed_pages"] = fields["completed_pages"][:1]
    fields["accepted_pages"] = []
    fields["status"] = ledger.DiscoveryPollStatus.SCHEMA_CHANGE.value
    fields["schema_conformance"] = ledger.SchemaConformance.DRIFT.value
    fields["failure_detail_sha256"] = _digest("schema-change-after-page-one")
    fields["sample_contribution"] = "NONE"
    with pytest.raises(transport.TransportPageManifestError, match="every instantiated"):
        transport.build_discovery_poll_transport_manifest(
            fields,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input[: len(parser_input) // 2],
        )


def test_page_exchange_interleaving_is_rejected() -> None:
    fields, raw, parser_input = _two_page_case()
    third_raw = b"retry"
    third = copy.deepcopy(fields["exchanges"][0])
    third.update(
        {
            "ended_at": _text(BASE + timedelta(seconds=6)),
            "exchange_id": "exchange-2",
            "exchange_sequence": 2,
            "raw_body_byte_count": len(third_raw),
            "raw_body_offset": len(raw),
            "raw_body_sha256": hashlib.sha256(third_raw).hexdigest(),
            "started_at": _text(BASE + timedelta(seconds=4)),
        }
    )
    fields["exchanges"].append(third)
    fields["logical_pages"][0]["exchange_ids"].append("exchange-2")
    fields["logical_pages"][0]["terminal_exchange_id"] = "exchange-2"
    fields["completed_pages"][0]["terminal_exchange_id"] = "exchange-2"
    fields["retry_edges"] = [
        {
            "decision_artifact_sha256": _digest("late-retry"),
            "from_exchange_id": "exchange-0",
            "reason": "HTTP_STATUS",
            "retry_id": "retry-0",
            "retry_sequence": 0,
            "scheduled_delay_milliseconds": 2_000,
            "to_exchange_id": "exchange-2",
        }
    ]
    fields["completed_at"] = third["ended_at"]
    fields["retrieved_at"] = _text(BASE + timedelta(seconds=7))
    fields["terminal_exchange_id"] = "exchange-2"
    with pytest.raises(transport.TransportPageManifestError, match="page-ordered"):
        transport.build_discovery_poll_transport_manifest(
            fields,
            raw_bundle_bytes=raw + third_raw,
            parser_input_bytes=parser_input,
        )


def test_query_and_window_are_bound_into_every_exchange() -> None:
    for field, message in (
        ("public_query_sha256", "public-query"),
        ("requested_window_sha256", "requested window"),
    ):
        fields, raw, parser_input = _case()
        fields["exchanges"][0]["request_witness"][field] = _digest(f"drift-{field}")
        with pytest.raises(transport.TransportPageManifestError, match=message):
            transport.build_discovery_poll_transport_manifest(
                fields,
                raw_bundle_bytes=raw,
                parser_input_bytes=parser_input,
            )


def test_single_page_mode_never_carries_a_next_page_locator() -> None:
    fields, raw, parser_input = _case(ledger.DiscoveryPollStatus.TRUNCATED)
    fields["pagination_closure"]["closure_evidence_class"] = (
        "INCOMPLETE_WITH_NEXT_LOCATOR"
    )
    fields["pagination_closure"]["next_locator_sha256"] = _digest("unexpected-next")
    with pytest.raises(transport.TransportPageManifestError, match="next-page locator"):
        transport.build_discovery_poll_transport_manifest(
            fields,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )


def test_204_zero_result_has_exactly_one_instantiated_page_and_no_page_artifacts() -> None:
    fields, _raw, _parser_input = _case(ledger.DiscoveryPollStatus.SUCCESS_ZERO)
    empty_sha = hashlib.sha256(b"").hexdigest()
    fields["exchanges"][0].update(
        {
            "body_state": "TRANSFER_COMPLETE_EMPTY",
            "http_status_code": 204,
            "raw_body_byte_count": 0,
            "raw_body_sha256": empty_sha,
        }
    )
    fields["completed_pages"] = []
    fields["accepted_pages"] = []
    fields["http_status_code"] = 204
    manifest = transport.build_discovery_poll_transport_manifest(
        fields,
        raw_bundle_bytes=b"",
        parser_input_bytes=b"",
    )
    assert _payload(manifest)["completed_page_count"] == 0

    extra_page = copy.deepcopy(fields)
    extra_exchange = copy.deepcopy(extra_page["exchanges"][0])
    extra_exchange.update(
        {
            "ended_at": _text(BASE + timedelta(seconds=3)),
            "exchange_id": "exchange-1",
            "exchange_sequence": 1,
            "logical_page_id": "page-1",
            "request_witness": _request(locator="page-1"),
            "started_at": _text(BASE + timedelta(seconds=2)),
        }
    )
    extra_page["exchanges"].append(extra_exchange)
    extra_page["logical_pages"].append(
        {
            "exchange_ids": ["exchange-1"],
            "logical_page_id": "page-1",
            "logical_page_sequence": 1,
            "predecessor_logical_page_id": "page-0",
            "predecessor_transition_sha256": _digest("page-transition-1"),
            "request_locator_sha256": _digest("page-1"),
            "schema_parsed_row_count": 0,
            "terminal_exchange_id": "exchange-1",
        }
    )
    extra_page["completed_at"] = extra_exchange["ended_at"]
    extra_page["retrieved_at"] = _text(BASE + timedelta(seconds=4))
    extra_page["pagination_mode"] = "OFFSET"
    extra_page["pagination_closure"]["closure_evidence_class"] = "NO_NEXT_LOCATOR"
    extra_page["pagination_closure"]["terminal_logical_page_id"] = "page-1"
    extra_page["terminal_exchange_id"] = "exchange-1"
    with pytest.raises(transport.TransportPageManifestError, match="terminal 204"):
        transport.build_discovery_poll_transport_manifest(
            extra_page,
            raw_bundle_bytes=b"",
            parser_input_bytes=b"",
        )


def test_204_parse_failure_cannot_bypass_single_page_zero_artifact_rule() -> None:
    fields, _raw, _parser_input = _case(ledger.DiscoveryPollStatus.PARSE_FAILURE)
    empty_sha = hashlib.sha256(b"").hexdigest()
    fields["exchanges"][0].update(
        {
            "body_state": "TRANSFER_COMPLETE_EMPTY",
            "http_status_code": 204,
            "raw_body_byte_count": 0,
            "raw_body_sha256": empty_sha,
        }
    )
    fields["logical_pages"][0]["schema_parsed_row_count"] = 0
    fields["completed_pages"] = []
    fields["accepted_pages"] = []
    fields["http_status_code"] = 204

    second = copy.deepcopy(fields["exchanges"][0])
    second.update(
        {
            "ended_at": _text(BASE + timedelta(seconds=3)),
            "exchange_id": "exchange-1",
            "exchange_sequence": 1,
            "logical_page_id": "page-1",
            "request_witness": _request(locator="page-1"),
            "started_at": _text(BASE + timedelta(seconds=2)),
        }
    )
    fields["exchanges"].append(second)
    fields["logical_pages"].append(
        {
            "exchange_ids": ["exchange-1"],
            "logical_page_id": "page-1",
            "logical_page_sequence": 1,
            "predecessor_logical_page_id": "page-0",
            "predecessor_transition_sha256": _digest("page-transition-1"),
            "request_locator_sha256": _digest("page-1"),
            "schema_parsed_row_count": 0,
            "terminal_exchange_id": "exchange-1",
        }
    )
    fields["completed_at"] = second["ended_at"]
    fields["retrieved_at"] = _text(BASE + timedelta(seconds=4))
    fields["pagination_mode"] = "OFFSET"
    fields["pagination_closure"]["closure_evidence_class"] = "NO_NEXT_LOCATOR"
    fields["pagination_closure"]["terminal_logical_page_id"] = "page-1"
    fields["terminal_exchange_id"] = "exchange-1"

    with pytest.raises(transport.TransportPageManifestError, match="terminal 204"):
        transport.build_discovery_poll_transport_manifest(
            fields,
            raw_bundle_bytes=b"",
            parser_input_bytes=b"",
        )
