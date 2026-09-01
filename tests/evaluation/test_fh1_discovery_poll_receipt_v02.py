from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_discovery_poll_ledger as receipt_v01
from cascade_pinn.evaluation import fh1_discovery_poll_receipt_v02 as receipt_v02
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


def _resign_receipt(payload: dict[str, object]) -> bytes:
    body = copy.deepcopy(payload)
    body.pop("receipt_sha256", None)
    result = dict(body)
    result["receipt_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def _text(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _request() -> dict[str, object]:
    return {
        "authentication_class": "NONE",
        "body_semantics_sha256": _digest("body-semantics"),
        "content_negotiation_sha256": _digest("content-negotiation"),
        "credential_epoch_id": None,
        "endpoint_id": "events",
        "locator_sha256": _digest("page-0"),
        "method": "GET",
        "path_template_sha256": _digest("path-template"),
        "public_query_sha256": _digest("query"),
        "requested_window_sha256": _digest("window"),
        "timeout_milliseconds": 2_000,
    }


def _case(
    status: receipt_v01.DiscoveryPollStatus,
) -> tuple[dict[str, object], bytes, bytes]:
    raw = b'{"id":1}\n'
    parser_input = raw
    http_status: int | None = 200
    exchange_failure: str | None = None
    failure: str | None = None
    body_state = "TRANSFER_COMPLETE_NONEMPTY"
    parsed_rows = 1
    pagination_complete = True
    schema = receipt_v01.SchemaConformance.CONFORMS.value
    contribution = "STRUCTURAL_ROWS_ONLY"
    completed = True
    accepted = True
    closure_state = "DECLARED_COMPLETE"
    closure_class = "SINGLE_PAGE_TERMINUS"

    if status is receipt_v01.DiscoveryPollStatus.SUCCESS_ZERO:
        raw = parser_input = b"[]\n"
        parsed_rows = 0
        contribution = "STRUCTURAL_ZERO_ROWS_ONLY"
    elif status is receipt_v01.DiscoveryPollStatus.OUTAGE:
        raw = b"server error"
        parser_input = b""
        http_status = 500
        parsed_rows = 0
        pagination_complete = completed = accepted = False
        schema = receipt_v01.SchemaConformance.UNKNOWN.value
        failure = _digest("outage")
        contribution = "NONE"
        closure_state = "DECLARED_NOT_EVALUABLE"
        closure_class = "NOT_EVALUABLE_WITHOUT_NEXT_LOCATOR"
    elif status is receipt_v01.DiscoveryPollStatus.TRUNCATED:
        raw = b'{"id":1'
        parser_input = b""
        body_state = "TRANSFER_PARTIAL"
        exchange_failure = _digest("partial-transfer")
        pagination_complete = completed = accepted = False
        schema = receipt_v01.SchemaConformance.UNKNOWN.value
        failure = _digest("truncated")
        contribution = "NONE"
        closure_state = "DECLARED_INCOMPLETE"
        closure_class = "INCOMPLETE_WITHOUT_NEXT_LOCATOR"
    elif status is receipt_v01.DiscoveryPollStatus.SCHEMA_CHANGE:
        accepted = False
        schema = receipt_v01.SchemaConformance.DRIFT.value
        failure = _digest("schema-change")
        contribution = "NONE"
    elif status is receipt_v01.DiscoveryPollStatus.PARSE_FAILURE:
        parsed_rows = 0
        accepted = False
        schema = receipt_v01.SchemaConformance.UNKNOWN.value
        failure = _digest("parse-failure")
        contribution = "NONE"
    elif status is receipt_v01.DiscoveryPollStatus.ACCESS_DENIED:
        raw = b"denied"
        parser_input = b""
        http_status = 403
        parsed_rows = 0
        pagination_complete = completed = accepted = False
        schema = receipt_v01.SchemaConformance.UNKNOWN.value
        failure = _digest("access-denied")
        contribution = "NONE"
        closure_state = "DECLARED_NOT_EVALUABLE"
        closure_class = "NOT_EVALUABLE_WITHOUT_NEXT_LOCATOR"
    elif status is receipt_v01.DiscoveryPollStatus.REQUEST_REJECTED:
        raw = b"bad request"
        parser_input = b""
        http_status = 400
        parsed_rows = 0
        pagination_complete = completed = accepted = False
        schema = receipt_v01.SchemaConformance.UNKNOWN.value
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
    return (
        {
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
        },
        raw,
        parser_input,
    )


def _manifest(
    status: receipt_v01.DiscoveryPollStatus,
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


def _receipt(
    status: receipt_v01.DiscoveryPollStatus,
) -> tuple[
    receipt_v02.DiscoveryPollReceiptV02,
    transport.DiscoveryPollTransportManifest,
    bytes,
    bytes,
]:
    manifest, raw, parser_input = _manifest(status)
    receipt = receipt_v02.build_discovery_poll_receipt_v02(
        transport_manifest=manifest,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
        poll_sequence=0,
        previous_receipt_sha256=receipt_v02.GENESIS_PREVIOUS_RECEIPT_SHA256,
        ledger_observed_at=BASE + timedelta(seconds=4),
    )
    return receipt, manifest, raw, parser_input


def _partial_then_terminal(
    *,
    outcome: receipt_v02.TerminalExchangeOutcome,
    http_status: int | None,
) -> tuple[dict[str, object], bytes, bytes]:
    fields, _raw, _parser = _case(receipt_v01.DiscoveryPollStatus.OUTAGE)
    partial = b'{"id":'
    terminal_body = (
        b"terminal error"
        if outcome is receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE
        else b""
    )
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
            "body_state": (
                "TRANSFER_COMPLETE_NONEMPTY"
                if outcome is receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE
                else "TRANSFER_ABSENT"
            ),
            "ended_at": _text(BASE + timedelta(seconds=2)),
            "exchange_id": "exchange-1",
            "exchange_sequence": 1,
            "http_status_code": http_status,
            "outcome": outcome.value,
            "raw_body_byte_count": len(terminal_body),
            "raw_body_offset": len(partial),
            "raw_body_sha256": hashlib.sha256(terminal_body).hexdigest(),
            "started_at": _text(BASE + timedelta(seconds=1)),
            "transport_failure_sha256": (
                None
                if outcome is receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE
                else _digest(f"terminal-{outcome.value}")
            ),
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
    fields["failure_detail_sha256"] = _digest("partial-then-terminal")
    fields["http_status_code"] = http_status
    fields["pagination_closure"]["closure_evidence_class"] = (
        "INCOMPLETE_WITHOUT_NEXT_LOCATOR"
    )
    fields["pagination_closure"]["closure_state"] = "DECLARED_INCOMPLETE"
    fields["sample_contribution"] = "NONE"
    fields["schema_conformance"] = receipt_v01.SchemaConformance.UNKNOWN.value
    fields["status"] = receipt_v01.DiscoveryPollStatus.TRUNCATED.value
    fields["terminal_exchange_id"] = "exchange-1"
    return fields, partial + terminal_body, b""


def _build_from_fields(
    fields: dict[str, object], raw: bytes, parser_input: bytes
) -> tuple[
    receipt_v02.DiscoveryPollReceiptV02,
    transport.DiscoveryPollTransportManifest,
]:
    manifest = transport.build_discovery_poll_transport_manifest(
        fields,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )
    receipt = receipt_v02.build_discovery_poll_receipt_v02(
        transport_manifest=manifest,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
        poll_sequence=0,
        previous_receipt_sha256=receipt_v02.GENESIS_PREVIOUS_RECEIPT_SHA256,
        ledger_observed_at=BASE + timedelta(seconds=4),
    )
    return receipt, manifest


@pytest.mark.parametrize("status", tuple(receipt_v01.DiscoveryPollStatus))
def test_all_eight_transport_statuses_build_exact_v02_receipts(
    status: receipt_v01.DiscoveryPollStatus,
) -> None:
    receipt, manifest, raw, parser_input = _receipt(status)
    assert receipt.status is status
    assert receipt.terminal_exchange_outcome is receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE
    assert receipt.prior_http_2xx_exchange_observed is False
    assert receipt_v02.load_discovery_poll_receipt_v02(
        receipt.canonical_json_bytes()
    ).canonical_json_bytes() == receipt.canonical_json_bytes()
    receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
        receipt,
        transport_manifest=manifest,
    )
    receipt_v02.validate_discovery_poll_receipt_v02_against_transport_manifest(
        receipt,
        transport_manifest=manifest,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )


@pytest.mark.parametrize(
    ("outcome", "http_status"),
    [
        (receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE, 500),
        (receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE, 401),
        (receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE, 403),
        (receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE, 400),
        (receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE, 404),
        (receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE, 422),
        (receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE, 429),
        (receipt_v02.TerminalExchangeOutcome.TIMEOUT, None),
        (receipt_v02.TerminalExchangeOutcome.CANCELLED, None),
        (receipt_v02.TerminalExchangeOutcome.TRANSPORT_FAILURE, None),
    ],
)
def test_prior_partial_200_then_terminal_failure_is_honest_zero_count_truncation(
    outcome: receipt_v02.TerminalExchangeOutcome,
    http_status: int | None,
) -> None:
    fields, raw, parser_input = _partial_then_terminal(
        outcome=outcome,
        http_status=http_status,
    )
    receipt, manifest = _build_from_fields(fields, raw, parser_input)
    assert receipt.status is receipt_v01.DiscoveryPollStatus.TRUNCATED
    assert receipt.page_count == receipt.row_count == 0
    assert receipt.prior_http_2xx_exchange_observed is True
    assert receipt.terminal_exchange_outcome is outcome
    assert receipt.terminal_http_status_code == http_status
    receipt_v02.validate_discovery_poll_receipt_v02_against_transport_manifest(
        receipt,
        transport_manifest=manifest,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )


def test_single_partial_500_error_body_remains_zero_progress_outage() -> None:
    fields, raw, parser_input = _case(receipt_v01.DiscoveryPollStatus.OUTAGE)
    fields["exchanges"][0]["body_state"] = "TRANSFER_PARTIAL"
    fields["exchanges"][0]["transport_failure_sha256"] = _digest(
        "partial-error-body"
    )
    receipt, _manifest_value = _build_from_fields(fields, raw, parser_input)
    assert receipt.status is receipt_v01.DiscoveryPollStatus.OUTAGE
    assert receipt.prior_http_2xx_exchange_observed is False
    assert receipt.terminal_http_status_code == 500


def test_terminal_partial_200_is_progress_but_is_not_prior_history() -> None:
    receipt, _manifest_value, _raw, _parser = _receipt(
        receipt_v01.DiscoveryPollStatus.TRUNCATED
    )
    assert receipt.status is receipt_v01.DiscoveryPollStatus.TRUNCATED
    assert receipt.terminal_http_status_code == 200
    assert receipt.prior_http_2xx_exchange_observed is False


def test_incomplete_schema_change_after_prior_2xx_is_rejected_as_truncation() -> None:
    fields, raw, parser_input = _partial_then_terminal(
        outcome=receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE,
        http_status=200,
    )
    fields["schema_conformance"] = receipt_v01.SchemaConformance.DRIFT.value
    fields["status"] = receipt_v01.DiscoveryPollStatus.SCHEMA_CHANGE.value
    manifest = transport.build_discovery_poll_transport_manifest(
        fields,
        raw_bundle_bytes=raw,
        parser_input_bytes=parser_input,
    )
    with pytest.raises(
        receipt_v02.DiscoveryPollReceiptV02Error, match="SCHEMA_CHANGE"
    ):
        receipt_v02.build_discovery_poll_receipt_v02(
            transport_manifest=manifest,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
            poll_sequence=0,
            previous_receipt_sha256=receipt_v02.GENESIS_PREVIOUS_RECEIPT_SHA256,
            ledger_observed_at=BASE + timedelta(seconds=4),
        )


def test_prior_history_is_an_exact_boolean_and_cannot_be_downgraded() -> None:
    fields, raw, parser_input = _partial_then_terminal(
        outcome=receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE,
        http_status=500,
    )
    receipt, manifest = _build_from_fields(fields, raw, parser_input)
    payload = json.loads(receipt.canonical_json_bytes())
    payload["prior_http_2xx_exchange_observed"] = 1
    with pytest.raises(TypeError, match="exact boolean"):
        receipt_v02.load_discovery_poll_receipt_v02(_resign_receipt(payload))

    payload["prior_http_2xx_exchange_observed"] = False
    payload["status"] = receipt_v01.DiscoveryPollStatus.OUTAGE.value
    downgraded = receipt_v02.load_discovery_poll_receipt_v02(
        _resign_receipt(payload)
    )
    with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error):
        receipt_v02.validate_discovery_poll_receipt_v02_against_transport_manifest(
            downgraded,
            transport_manifest=manifest,
            raw_bundle_bytes=raw,
            parser_input_bytes=parser_input,
        )


@pytest.mark.parametrize(
    ("outcome", "http_status"),
    [
        (receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE.value, None),
        (receipt_v02.TerminalExchangeOutcome.TIMEOUT.value, 500),
    ],
)
def test_terminal_outcome_and_http_status_are_structurally_separate(
    outcome: str, http_status: int | None
) -> None:
    fields, raw, parser_input = _partial_then_terminal(
        outcome=receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE,
        http_status=500,
    )
    receipt, _manifest_value = _build_from_fields(fields, raw, parser_input)
    payload = json.loads(receipt.canonical_json_bytes())
    payload["terminal_exchange_outcome"] = outcome
    payload["terminal_http_status_code"] = http_status
    with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error, match="terminal"):
        receipt_v02.load_discovery_poll_receipt_v02(_resign_receipt(payload))


def _v01_receipt_from_success_manifest() -> receipt_v01.DiscoveryPollReceipt:
    manifest, raw, _parser_input = _manifest(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    )
    payload = json.loads(manifest.canonical_json_bytes())
    return receipt_v01.build_discovery_poll_receipt(
        ledger_id=payload["ledger_id"],
        source_id=payload["source_id"],
        city_id=payload["city_id"],
        source_registration_sha256=payload["source_registration_sha256"],
        poll_sequence=0,
        previous_receipt_sha256=receipt_v01.GENESIS_PREVIOUS_RECEIPT_SHA256,
        query_sha256=payload["query_sha256"],
        poll_interval_sha256=payload["poll_interval_sha256"],
        requested_window_sha256=payload["requested_window_sha256"],
        started_at=receipt_v01.parse_discovery_poll_utc_timestamp(
            payload["started_at"], name="started_at"
        ),
        completed_at=receipt_v01.parse_discovery_poll_utc_timestamp(
            payload["completed_at"], name="completed_at"
        ),
        retrieved_at=receipt_v01.parse_discovery_poll_utc_timestamp(
            payload["retrieved_at"], name="retrieved_at"
        ),
        ledger_observed_at=BASE + timedelta(seconds=4),
        source_updated_at=receipt_v01.parse_discovery_poll_utc_timestamp(
            payload["source_updated_at"], name="source_updated_at"
        ),
        status=receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS,
        http_status_code=200,
        page_count=payload["completed_page_count"],
        row_count=payload["schema_parsed_row_count"],
        pagination_complete=True,
        raw_response_bytes=raw,
        source_schema_sha256=payload["source_schema_sha256"],
        schema_conformance=receipt_v01.SchemaConformance.CONFORMS,
        parser_sha256=payload["parser_sha256"],
        clock_provenance_sha256=payload["clock_provenance_sha256"],
        transport_manifest_sha256=manifest.canonical_file_sha256,
        failure_detail_sha256=None,
    )


def test_v01_and_v02_loaders_are_strictly_version_separated() -> None:
    v02, _manifest_value, _raw, _parser = _receipt(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    )
    v01 = _v01_receipt_from_success_manifest()
    with pytest.raises(receipt_v01.DiscoveryPollLedgerError):
        receipt_v01.load_discovery_poll_receipt(v02.canonical_json_bytes())
    with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error):
        receipt_v02.load_discovery_poll_receipt_v02(v01.canonical_json_bytes())
    assert json.loads(v01.canonical_json_bytes())["schema_version"].endswith("v0.1")
    assert json.loads(v02.canonical_json_bytes())["schema_version"].endswith("v0.2")


def test_v02_exact_fields_are_v01_minus_http_plus_three_separated_observations() -> None:
    v02, _manifest_value, _raw, _parser = _receipt(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    )
    v01 = _v01_receipt_from_success_manifest()
    v01_fields = set(json.loads(v01.canonical_json_bytes()))
    v02_fields = set(json.loads(v02.canonical_json_bytes()))
    assert v02_fields == (v01_fields - {"http_status_code"}) | {
        "terminal_exchange_outcome",
        "terminal_http_status_code",
        "prior_http_2xx_exchange_observed",
    }
    assert "http_status_code" not in v02_fields


def test_receipt_is_canonical_self_hashing_factory_issued_and_immutable() -> None:
    receipt, _manifest_value, _raw, _parser = _receipt(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    )
    raw = receipt.canonical_json_bytes()
    assert raw.endswith(b"\n") and raw.count(b"\n") == 1
    with pytest.raises(TypeError, match="factory-issued"):
        receipt_v02.DiscoveryPollReceiptV02()
    with pytest.raises(AttributeError, match="immutable"):
        receipt._canonical_bytes = b"different"  # type: ignore[misc]
    with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error, match="canonical"):
        receipt_v02.load_discovery_poll_receipt_v02(raw.replace(b":", b": ", 1))
    payload = json.loads(raw)
    payload["receipt_sha256"] = "f" * 64
    with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error, match="self-hash"):
        receipt_v02.load_discovery_poll_receipt_v02(_canonical(payload))


def test_every_v02_field_is_required_and_old_http_field_is_forbidden() -> None:
    receipt, _manifest_value, _raw, _parser = _receipt(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    )
    payload = json.loads(receipt.canonical_json_bytes())
    for field in tuple(payload):
        missing = dict(payload)
        del missing[field]
        with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error, match="schema"):
            receipt_v02.load_discovery_poll_receipt_v02(_canonical(missing))
    payload["http_status_code"] = 200
    with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error, match="schema"):
        receipt_v02.load_discovery_poll_receipt_v02(_canonical(payload))


def test_metadata_bridge_needs_no_bytes_but_full_bridge_replays_both_bundles() -> None:
    receipt, manifest, raw, parser_input = _receipt(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    )
    assert receipt.raw_response_binding == {
        "byte_count": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    receipt_v02.validate_discovery_poll_receipt_v02_raw_response(receipt, raw)
    with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error, match="raw response"):
        receipt_v02.validate_discovery_poll_receipt_v02_raw_response(
            receipt, raw[:-1] + b"x"
        )
    receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
        receipt,
        transport_manifest=manifest,
    )
    for different_raw, different_parser in (
        (raw[:-1] + b"x", parser_input),
        (raw, parser_input[:-1] + b"x"),
    ):
        with pytest.raises(
            receipt_v02.DiscoveryPollReceiptV02Error, match="byte bundles"
        ):
            receipt_v02.validate_discovery_poll_receipt_v02_against_transport_manifest(
                receipt,
                transport_manifest=manifest,
                raw_bundle_bytes=different_raw,
                parser_input_bytes=different_parser,
            )


@pytest.mark.parametrize(
    ("field", "different"),
    [
        ("city_id", "other_city"),
        ("clock_provenance_sha256", "f" * 64),
        ("completed_at", "2026-09-01T00:00:02.100000Z"),
        ("failure_detail_sha256", "f" * 64),
        ("ledger_id", "other.discovery"),
        ("page_count", 2),
        ("parser_sha256", "f" * 64),
        ("poll_interval_sha256", "f" * 64),
        ("query_sha256", "f" * 64),
        ("raw_response_byte_count", 11),
        ("raw_response_sha256", "f" * 64),
        ("requested_window_sha256", "f" * 64),
        ("retrieved_at", "2026-09-01T00:00:03.100000Z"),
        ("row_count", 2),
        ("source_id", "other.events"),
        ("source_registration_sha256", "f" * 64),
        ("source_schema_sha256", "f" * 64),
        ("source_updated_at", "2026-08-31T23:59:58.000000Z"),
        ("started_at", "2026-09-01T00:00:00.100000Z"),
        ("transport_manifest_sha256", "f" * 64),
    ],
)
def test_metadata_bridge_rejects_every_independently_mutable_shared_field(
    field: str, different: object
) -> None:
    status = (
        receipt_v01.DiscoveryPollStatus.TRUNCATED
        if field == "failure_detail_sha256"
        else receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    )
    receipt, manifest, raw, parser_input = _receipt(status)
    payload = json.loads(receipt.canonical_json_bytes())
    payload[field] = different
    drifted = receipt_v02.load_discovery_poll_receipt_v02(_resign_receipt(payload))
    with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error):
        receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
            drifted,
            transport_manifest=manifest,
        )


def test_terminal_outcome_status_and_prior_history_are_each_bridged() -> None:
    fields, raw, parser_input = _partial_then_terminal(
        outcome=receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE,
        http_status=500,
    )
    receipt, manifest = _build_from_fields(fields, raw, parser_input)
    base = json.loads(receipt.canonical_json_bytes())
    mutations = [
        ("terminal_exchange_outcome", "TIMEOUT"),
        ("terminal_http_status_code", 501),
        ("prior_http_2xx_exchange_observed", False),
    ]
    for field, different in mutations:
        payload = copy.deepcopy(base)
        payload[field] = different
        if field == "terminal_exchange_outcome":
            payload["terminal_http_status_code"] = None
        if field == "prior_http_2xx_exchange_observed":
            payload["status"] = receipt_v01.DiscoveryPollStatus.OUTAGE.value
        drifted = receipt_v02.load_discovery_poll_receipt_v02(
            _resign_receipt(payload)
        )
        with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error):
            receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
                drifted,
                transport_manifest=manifest,
            )


@pytest.mark.parametrize(
    ("field", "different"),
    [
        ("pagination_complete", False),
        ("schema_conformance", receipt_v01.SchemaConformance.UNKNOWN.value),
        ("source_clock_relation", receipt_v01.SourceClockRelation.AFTER_RETRIEVED.value),
        ("status", receipt_v01.DiscoveryPollStatus.SUCCESS_ZERO.value),
    ],
)
def test_status_or_clock_constrained_field_drift_fails_at_loader(
    field: str, different: object
) -> None:
    receipt, _manifest_value, _raw, _parser = _receipt(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    )
    payload = json.loads(receipt.canonical_json_bytes())
    payload[field] = different
    with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error):
        receipt_v02.load_discovery_poll_receipt_v02(_resign_receipt(payload))


def test_builder_exposes_only_transport_evidence_and_three_chain_arguments() -> None:
    import inspect

    assert set(inspect.signature(receipt_v02.build_discovery_poll_receipt_v02).parameters) == {
        "transport_manifest",
        "raw_bundle_bytes",
        "parser_input_bytes",
        "poll_sequence",
        "previous_receipt_sha256",
        "ledger_observed_at",
    }


def test_metadata_bridge_rejects_body_hash_masquerading_as_full_file_hash() -> None:
    receipt, manifest, _raw, _parser_input = _receipt(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    )
    assert manifest.manifest_sha256 != manifest.canonical_file_sha256
    payload = json.loads(receipt.canonical_json_bytes())
    payload["transport_manifest_sha256"] = manifest.manifest_sha256
    body_hash_bound = receipt_v02.load_discovery_poll_receipt_v02(
        _resign_receipt(payload)
    )
    with pytest.raises(
        receipt_v02.DiscoveryPollReceiptV02Error, match="full-file"
    ):
        receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
            body_hash_bound,
            transport_manifest=manifest,
        )


def test_metadata_bridge_replays_factory_provenance_for_both_artifacts() -> None:
    receipt, manifest, _raw, _parser_input = _receipt(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    )
    forged_receipt = object.__new__(receipt_v02.DiscoveryPollReceiptV02)
    object.__setattr__(
        forged_receipt, "_canonical_bytes", receipt.canonical_json_bytes()
    )
    with pytest.raises(
        receipt_v02.DiscoveryPollReceiptV02Error, match="factory-issued"
    ):
        receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
            forged_receipt,
            transport_manifest=manifest,
        )

    forged_manifest = object.__new__(transport.DiscoveryPollTransportManifest)
    object.__setattr__(
        forged_manifest, "_canonical_bytes", manifest.canonical_json_bytes()
    )
    with pytest.raises(
        receipt_v02.DiscoveryPollReceiptV02Error, match="metadata are invalid"
    ):
        receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
            receipt,
            transport_manifest=forged_manifest,
        )


def test_metadata_bridge_rejects_sealed_artifact_byte_tampering() -> None:
    receipt, manifest, _raw, _parser_input = _receipt(
        receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS
    )
    tampered_receipt = receipt_v02.load_discovery_poll_receipt_v02(
        receipt.canonical_json_bytes()
    )
    receipt_payload = json.loads(tampered_receipt.canonical_json_bytes())
    receipt_payload["receipt_sha256"] = "f" * 64
    object.__setattr__(tampered_receipt, "_canonical_bytes", _canonical(receipt_payload))
    with pytest.raises(receipt_v02.DiscoveryPollReceiptV02Error, match="self-hash"):
        receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
            tampered_receipt,
            transport_manifest=manifest,
        )

    tampered_manifest = transport.load_discovery_poll_transport_manifest(
        manifest.canonical_json_bytes()
    )
    manifest_payload = json.loads(tampered_manifest.canonical_json_bytes())
    manifest_payload["manifest_sha256"] = "f" * 64
    object.__setattr__(
        tampered_manifest, "_canonical_bytes", _canonical(manifest_payload)
    )
    with pytest.raises(
        receipt_v02.DiscoveryPollReceiptV02Error, match="metadata are invalid"
    ):
        receipt_v02.validate_discovery_poll_receipt_v02_metadata_against_transport_manifest(
            receipt,
            transport_manifest=tampered_manifest,
        )


def test_metadata_bridge_is_public_byte_free_and_explicitly_bounded() -> None:
    import inspect

    name = (
        "validate_discovery_poll_receipt_v02_metadata_against_transport_manifest"
    )
    assert name in receipt_v02.__all__
    bridge = getattr(receipt_v02, name)
    assert set(inspect.signature(bridge).parameters) == {
        "receipt",
        "transport_manifest",
    }
    doc = inspect.getdoc(bridge)
    assert doc is not None
    for limitation in (
        "preimage",
        "source authenticity",
        "transformation",
        "schema truth",
    ):
        assert limitation in doc
