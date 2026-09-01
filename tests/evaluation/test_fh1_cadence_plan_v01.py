from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_cadence_plan_v01 as plan_v01
from cascade_pinn.evaluation import fh1_discovery_poll_corpus_cut_v01 as cut_v01
from cascade_pinn.evaluation import fh1_discovery_poll_ledger as receipt_v01
from cascade_pinn.evaluation import fh1_discovery_poll_ledger_v02 as ledger_v02
from cascade_pinn.evaluation import fh1_discovery_poll_receipt_v02 as receipt_v02
from cascade_pinn.evaluation import fh1_discovery_poll_segment_chain_v03 as segment_v03

BASE = datetime(2026, 9, 1, 0, 0, tzinfo=UTC)
_USE_BUNDLE = object()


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


def _resign(payload: dict[str, object], body_field: str) -> bytes:
    body = copy.deepcopy(payload)
    body.pop(body_field, None)
    result = dict(body)
    result[body_field] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def _slot_specs(
    count: int = 3,
    *,
    first_window_start: datetime | None = None,
) -> tuple[dict[str, object], ...]:
    start = first_window_start or (BASE - timedelta(minutes=1))
    return tuple(
        {
            "slot_id": f"slot.{index}",
            "slot_disposition": "DUE",
            "suspension_id": None,
            "suspension_reason_artifact_bytes": None,
            "expected_window_start_at": _text(start + timedelta(minutes=index)),
            "expected_window_end_at": _text(
                start + timedelta(minutes=index + 1)
            ),
        }
        for index in range(count)
    )


def _two_window_specs(
    previous_start: datetime,
    previous_end: datetime,
    current_start: datetime,
    current_end: datetime,
) -> tuple[dict[str, object], ...]:
    specs = list(_slot_specs(2))
    specs[0] = dict(specs[0])
    specs[1] = dict(specs[1])
    specs[0]["expected_window_start_at"] = _text(previous_start)
    specs[0]["expected_window_end_at"] = _text(previous_end)
    specs[1]["expected_window_start_at"] = _text(current_start)
    specs[1]["expected_window_end_at"] = _text(current_end)
    return tuple(specs)


def _build_plan(
    *,
    slot_specs: object | None = None,
    start: datetime = BASE,
    end: datetime | None = None,
    cadence_microseconds: int = 60_000_000,
    early: int = 10_000_000,
    late: int = 20_000_000,
    deadline: int = 40_000_000,
    plan_id: str = "example.plan.0",
    ledger_id: str = "example.discovery.0",
    source_id: str = "example.events",
    city_id: str = "example_city",
    source_registration_artifact_bytes: bytes | None = None,
    query_artifact_bytes: bytes | None = None,
    poll_interval_artifact_bytes: bytes | None = None,
    retry_policy_artifact_bytes: bytes | None = None,
    requested_window_policy_artifact_bytes: bytes | None = None,
    anchor_validation_policy_artifact_bytes: bytes | None = None,
    previous_plan: plan_v01.FH1CadencePlanBundleV01 | None = None,
    declared_frozen_at: datetime | None = None,
) -> plan_v01.FH1CadencePlanBundleV01:
    finish = end or (start + timedelta(minutes=3))
    count = (
        int((finish - start).total_seconds() * 1_000_000)
        + cadence_microseconds
        - 1
    ) // cadence_microseconds
    specs = slot_specs
    if specs is None:
        specs = _slot_specs(
            count,
            first_window_start=(start - timedelta(minutes=1)),
        )
    return plan_v01.build_fh1_cadence_plan_v01(
        specs,
        plan_id=plan_id,
        ledger_id=ledger_id,
        source_id=source_id,
        city_id=city_id,
        source_registration_artifact_bytes=(
            _artifact("registration")
            if source_registration_artifact_bytes is None
            else source_registration_artifact_bytes
        ),
        query_artifact_bytes=(
            _artifact("query")
            if query_artifact_bytes is None
            else query_artifact_bytes
        ),
        poll_interval_artifact_bytes=(
            _artifact("cadence")
            if poll_interval_artifact_bytes is None
            else poll_interval_artifact_bytes
        ),
        plan_start_at=_text(start),
        plan_end_at=_text(finish),
        cadence_microseconds=cadence_microseconds,
        early_start_tolerance_microseconds=early,
        late_start_tolerance_microseconds=late,
        completion_deadline_microseconds=deadline,
        retry_policy_artifact_bytes=(
            _artifact("retry-policy")
            if retry_policy_artifact_bytes is None
            else retry_policy_artifact_bytes
        ),
        requested_window_policy_artifact_bytes=(
            _artifact("window-policy")
            if requested_window_policy_artifact_bytes is None
            else requested_window_policy_artifact_bytes
        ),
        anchor_validation_policy_artifact_bytes=(
            _artifact("anchor-policy")
            if anchor_validation_policy_artifact_bytes is None
            else anchor_validation_policy_artifact_bytes
        ),
        declared_frozen_at=_text(declared_frozen_at or (start - timedelta(hours=1))),
        previous_plan=previous_plan,
    )


def _validate_plan(
    bundle: plan_v01.FH1CadencePlanBundleV01,
    *,
    planned_slots_jsonl_bytes: bytes | None = None,
    expected_manifest: plan_v01.FH1CadencePlanManifestV01 | None = None,
    previous_plan: plan_v01.FH1CadencePlanBundleV01 | None = None,
    semantic_overrides: dict[str, object] | None = None,
    suspension_artifacts: object = _USE_BUNDLE,
) -> plan_v01.FH1CadencePlanBundleV01:
    artifacts: dict[str, object] = dict(bundle.semantic_artifact_file_bytes)
    if semantic_overrides is not None:
        artifacts.update(semantic_overrides)
    return plan_v01.validate_fh1_cadence_plan_v01(
        (
            bundle.planned_slots_jsonl_bytes
            if planned_slots_jsonl_bytes is None
            else planned_slots_jsonl_bytes
        ),
        expected_manifest=expected_manifest or bundle.manifest,
        source_registration_artifact_bytes=artifacts[
            "source_registration_sha256"
        ],
        query_artifact_bytes=artifacts["query_sha256"],
        poll_interval_artifact_bytes=artifacts["poll_interval_sha256"],
        retry_policy_artifact_bytes=artifacts["retry_policy_sha256"],
        requested_window_policy_artifact_bytes=artifacts[
            "requested_window_policy_sha256"
        ],
        anchor_validation_policy_artifact_bytes=artifacts[
            "anchor_validation_policy_sha256"
        ],
        suspension_reason_artifact_file_bytes=(
            bundle.suspension_reason_artifact_file_bytes
            if suspension_artifacts is _USE_BUNDLE
            else suspension_artifacts
        ),
        previous_plan=previous_plan,
    )


def _manifest_for_slots(
    bundle: plan_v01.FH1CadencePlanBundleV01,
    slots_raw: bytes,
    **updates: object,
) -> plan_v01.FH1CadencePlanManifestV01:
    payload = json.loads(bundle.manifest.canonical_json_bytes())
    lines = slots_raw.splitlines(keepends=True)
    payload.update(
        {
            "slot_count": len(lines),
            "slots_jsonl_byte_count": len(slots_raw),
            "slots_jsonl_sha256": hashlib.sha256(slots_raw).hexdigest(),
            "genesis_slot_file_sha256": hashlib.sha256(lines[0]).hexdigest(),
            "tail_slot_file_sha256": hashlib.sha256(lines[-1]).hexdigest(),
        }
    )
    payload.update(updates)
    return plan_v01.load_fh1_cadence_plan_manifest_v01(
        _resign(payload, "plan_manifest_body_sha256")
    )


def _zero_cut(
    plan: plan_v01.FH1CadencePlanBundleV01,
    *,
    cut_at: datetime | None = None,
    **updates: str,
) -> cut_v01.DiscoveryPollCorpusCutBundleV01:
    payload = json.loads(plan.manifest.canonical_json_bytes())
    arguments = {
        "plan_id": payload["plan_id"],
        "plan_manifest_file_sha256": plan.manifest.canonical_file_sha256,
        "ledger_id": payload["ledger_id"],
        "source_id": payload["source_id"],
        "city_id": payload["city_id"],
        "source_registration_sha256": payload["source_registration_sha256"],
        "query_sha256": payload["query_sha256"],
        "poll_interval_sha256": payload["poll_interval_sha256"],
        "corpus_cut_at": _text(cut_at or (BASE + timedelta(hours=1))),
    }
    arguments.update(updates)
    return cut_v01.build_discovery_poll_corpus_cut_v01((), **arguments)


def _resign_receipt(payload: dict[str, object]) -> bytes:
    return _resign(payload, "receipt_sha256")


def _one_receipt() -> receipt_v02.DiscoveryPollReceiptV02:
    started = BASE
    completed = BASE + timedelta(seconds=10)
    retrieved = BASE + timedelta(seconds=11)
    observed = BASE + timedelta(seconds=12)
    raw = b'{"event":"one"}\n'
    payload: dict[str, object] = {
        "city_id": "example_city",
        "clock_provenance_sha256": _digest("clock"),
        "completed_at": _text(completed),
        "failure_detail_sha256": None,
        "ledger_id": "example.discovery.0",
        "ledger_observed_at": _text(observed),
        "page_count": 1,
        "pagination_complete": True,
        "parser_sha256": _digest("parser"),
        "poll_interval_sha256": _artifact_digest("cadence"),
        "poll_sequence": 0,
        "previous_receipt_sha256": ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256,
        "prior_http_2xx_exchange_observed": False,
        "query_sha256": _artifact_digest("query"),
        "raw_response_byte_count": len(raw),
        "raw_response_sha256": hashlib.sha256(raw).hexdigest(),
        "receipt_sha256": "0" * 64,
        "requested_window_sha256": _digest("actual-window"),
        "retrieved_at": _text(retrieved),
        "row_count": 1,
        "schema_conformance": receipt_v01.SchemaConformance.CONFORMS.value,
        "schema_version": receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION,
        "source_clock_relation": receipt_v01.SourceClockRelation.NOT_AFTER_RETRIEVED.value,
        "source_id": "example.events",
        "source_registration_sha256": _artifact_digest("registration"),
        "source_schema_sha256": _digest("source-schema"),
        "source_updated_at": _text(BASE - timedelta(seconds=1)),
        "started_at": _text(started),
        "status": receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS.value,
        "terminal_exchange_outcome": receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE.value,
        "terminal_http_status_code": 200,
        "transport_manifest_sha256": _digest("transport"),
    }
    return receipt_v02.load_discovery_poll_receipt_v02(_resign_receipt(payload))


def _nonempty_cut(
    plan: plan_v01.FH1CadencePlanBundleV01,
) -> cut_v01.DiscoveryPollCorpusCutBundleV01:
    receipt = _one_receipt()
    segment_raw = receipt.canonical_json_bytes()
    segment = segment_v03.build_discovery_poll_segment_manifest_v03(
        segment_raw, segment_index=0, previous_manifest=None
    )
    payload = json.loads(plan.manifest.canonical_json_bytes())
    return cut_v01.build_discovery_poll_corpus_cut_v01(
        ((segment_raw, segment),),
        plan_id=payload["plan_id"],
        plan_manifest_file_sha256=plan.manifest.canonical_file_sha256,
        ledger_id=payload["ledger_id"],
        source_id=payload["source_id"],
        city_id=payload["city_id"],
        source_registration_sha256=payload["source_registration_sha256"],
        query_sha256=payload["query_sha256"],
        poll_interval_sha256=payload["poll_interval_sha256"],
        corpus_cut_at=_text(BASE + timedelta(minutes=10)),
    )


def test_round_trip_materializes_exact_slots_and_expected_window_files() -> None:
    specs = list(_slot_specs())
    specs[2] = dict(specs[2])
    specs[2]["expected_window_start_at"] = _text(BASE + timedelta(seconds=30))
    bundle = _build_plan(slot_specs=tuple(specs))
    manifest = json.loads(bundle.manifest.canonical_json_bytes())
    slots = bundle.planned_slots

    assert set(manifest) == plan_v01._PLAN_MANIFEST_KEYS
    assert manifest["slot_count"] == 3
    assert len(slots) == len(bundle.expected_requested_window_file_bytes) == 3
    assert [slot["expected_previous_window_relation"] for slot in slots] == [
        "GENESIS",
        "CONTIGUOUS",
        "EXPECTED_OVERLAP",
    ]
    assert slots[2]["expected_overlap_microseconds"] == 30_000_000
    for slot, window_raw in zip(
        slots, bundle.expected_requested_window_file_bytes, strict=True
    ):
        window = json.loads(window_raw)
        assert set(window) == plan_v01._REQUESTED_WINDOW_KEYS
        assert window["boundary_semantics"] == "HALF_OPEN"
        assert hashlib.sha256(window_raw).hexdigest() == slot[
            "expected_requested_window_file_sha256"
        ]
    replayed = _validate_plan(bundle)
    assert replayed.planned_slots_jsonl_bytes == bundle.planned_slots_jsonl_bytes
    assert replayed.expected_requested_window_file_bytes == (
        bundle.expected_requested_window_file_bytes
    )


def test_scheduled_boundaries_are_derived_at_exact_microseconds() -> None:
    bundle = _build_plan()
    slots = bundle.planned_slots
    assert slots[0]["due_at"] == _text(BASE)
    assert slots[0]["earliest_start_at"] == _text(BASE - timedelta(seconds=10))
    assert slots[0]["latest_on_time_start_at"] == _text(
        BASE + timedelta(seconds=20)
    )
    assert slots[0]["completion_deadline_at"] == _text(
        BASE + timedelta(seconds=40)
    )
    assert slots[-1]["due_at"] == _text(BASE + timedelta(minutes=2))


def test_half_open_plan_interval_materializes_terminal_partial_cadence() -> None:
    end = BASE + timedelta(minutes=2, microseconds=1)
    bundle = _build_plan(end=end)
    assert bundle.manifest.slot_count == 3
    assert bundle.planned_slots[-1]["due_at"] == _text(BASE + timedelta(minutes=2))


def test_expected_gap_is_rejected_but_exact_overlap_is_retained() -> None:
    specs = list(_slot_specs())
    specs[1] = dict(specs[1])
    specs[1]["expected_window_start_at"] = _text(BASE + timedelta(seconds=1))
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="gap"):
        _build_plan(slot_specs=tuple(specs))


@pytest.mark.parametrize(
    ("current_start", "current_end"),
    [
        (BASE, BASE + timedelta(minutes=5)),
        (BASE + timedelta(minutes=9), BASE + timedelta(minutes=25)),
        (BASE + timedelta(minutes=15), BASE + timedelta(minutes=19)),
    ],
    ids=("whole-window-rollback", "start-rollback", "end-rollback"),
)
def test_adjacent_expected_windows_reject_any_endpoint_regression(
    current_start: datetime, current_end: datetime
) -> None:
    specs = _two_window_specs(
        BASE + timedelta(minutes=10),
        BASE + timedelta(minutes=20),
        current_start,
        current_end,
    )
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="regresses"):
        _build_plan(
            slot_specs=specs,
            end=BASE + timedelta(minutes=2),
        )


def test_validator_rejects_regression_after_all_local_digests_are_rebound() -> None:
    bundle = _build_plan(
        slot_specs=_two_window_specs(
            BASE + timedelta(minutes=10),
            BASE + timedelta(minutes=20),
            BASE + timedelta(minutes=15),
            BASE + timedelta(minutes=25),
        ),
        end=BASE + timedelta(minutes=2),
    )
    plan_payload = json.loads(bundle.manifest.canonical_json_bytes())
    lines = bundle.planned_slots_jsonl_bytes.splitlines(keepends=True)
    attacked_slot = json.loads(lines[1])
    attacked_slot["expected_window_start_at"] = _text(BASE)
    attacked_slot["expected_window_end_at"] = _text(BASE + timedelta(minutes=5))
    attacked_window = plan_v01._requested_window_bytes(
        plan_payload, attacked_slot
    )
    attacked_slot["expected_requested_window_file_sha256"] = hashlib.sha256(
        attacked_window
    ).hexdigest()
    lines[1] = _resign(attacked_slot, "slot_body_sha256")
    attacked_slots_raw = b"".join(lines)
    attacked_manifest = _manifest_for_slots(bundle, attacked_slots_raw)

    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="regresses"):
        _validate_plan(
            bundle,
            planned_slots_jsonl_bytes=attacked_slots_raw,
            expected_manifest=attacked_manifest,
        )


@pytest.mark.parametrize(
    ("current_start", "current_end", "relation", "overlap"),
    [
        (
            BASE + timedelta(minutes=10),
            BASE + timedelta(minutes=20),
            "EXPECTED_OVERLAP",
            10 * 60_000_000,
        ),
        (
            BASE + timedelta(minutes=15),
            BASE + timedelta(minutes=20),
            "EXPECTED_OVERLAP",
            5 * 60_000_000,
        ),
        (
            BASE + timedelta(minutes=10),
            BASE + timedelta(minutes=25),
            "EXPECTED_OVERLAP",
            10 * 60_000_000,
        ),
        (
            BASE + timedelta(minutes=15),
            BASE + timedelta(minutes=25),
            "EXPECTED_OVERLAP",
            5 * 60_000_000,
        ),
        (
            BASE + timedelta(minutes=20) - timedelta(microseconds=1),
            BASE + timedelta(minutes=25),
            "EXPECTED_OVERLAP",
            1,
        ),
        (
            BASE + timedelta(minutes=20),
            BASE + timedelta(minutes=25),
            "CONTIGUOUS",
            0,
        ),
    ],
    ids=(
        "exact-repeat",
        "strict-suffix",
        "same-start-expansion",
        "normal-sliding-overlap",
        "one-microsecond-overlap",
        "exact-contiguity",
    ),
)
def test_adjacent_expected_relation_is_true_half_open_intersection(
    current_start: datetime,
    current_end: datetime,
    relation: str,
    overlap: int,
) -> None:
    previous_start = BASE + timedelta(minutes=10)
    previous_end = BASE + timedelta(minutes=20)
    bundle = _build_plan(
        slot_specs=_two_window_specs(
            previous_start,
            previous_end,
            current_start,
            current_end,
        ),
        end=BASE + timedelta(minutes=2),
    )
    slot = bundle.planned_slots[1]
    assert slot["expected_previous_window_relation"] == relation
    assert slot["expected_overlap_microseconds"] == overlap
    if relation == "EXPECTED_OVERLAP":
        actual_intersection = min(previous_end, current_end) - max(
            previous_start, current_start
        )
        assert overlap == int(actual_intersection.total_seconds() * 1_000_000)


def test_suspension_run_is_maximal_unique_and_reason_homogeneous() -> None:
    specs = list(_slot_specs())
    for index in (0, 1):
        specs[index] = dict(specs[index])
        specs[index].update(
            {
                "slot_disposition": "PREDECLARED_SUSPENSION",
                "suspension_id": "maintenance.1",
                "suspension_reason_artifact_bytes": _artifact("maintenance"),
            }
        )
    bundle = _build_plan(slot_specs=tuple(specs))
    assert bundle.planned_slots[0]["suspension_id"] == "maintenance.1"

    mixed = copy.deepcopy(specs)
    mixed[1]["suspension_id"] = "maintenance.2"
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="mixes"):
        _build_plan(slot_specs=tuple(mixed))

    recurring = copy.deepcopy(specs)
    recurring[1].update(
        {
            "slot_disposition": "DUE",
            "suspension_id": None,
            "suspension_reason_artifact_bytes": None,
        }
    )
    recurring[2].update(
        {
            "slot_disposition": "PREDECLARED_SUSPENSION",
            "suspension_id": "maintenance.1",
            "suspension_reason_artifact_bytes": _artifact("maintenance"),
        }
    )
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="recurs"):
        _build_plan(slot_specs=tuple(recurring))


def test_due_slot_cannot_carry_suspension_and_slot_ids_are_unique() -> None:
    specs = list(_slot_specs())
    specs[0] = dict(specs[0])
    specs[0]["suspension_id"] = "forbidden"
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="carries"):
        _build_plan(slot_specs=tuple(specs))

    duplicate = list(_slot_specs())
    duplicate[1] = dict(duplicate[1])
    duplicate[1]["slot_id"] = duplicate[0]["slot_id"]
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="duplicated"):
        _build_plan(slot_specs=tuple(duplicate))


@pytest.mark.parametrize("attack", ["delete", "reorder", "duplicate"])
def test_slot_deletion_reordering_and_duplication_are_rejected(attack: str) -> None:
    bundle = _build_plan()
    lines = bundle.planned_slots_jsonl_bytes.splitlines(keepends=True)
    if attack == "delete":
        attacked = b"".join(lines[:-1])
    elif attack == "reorder":
        attacked = b"".join((lines[1], lines[0], lines[2]))
    else:
        attacked = b"".join((lines[0], lines[1], lines[1], lines[2]))
    with pytest.raises(plan_v01.FH1CadencePlanV01Error):
        _validate_plan(
            bundle,
            planned_slots_jsonl_bytes=attacked,
        )


def test_slot_predecessor_and_tail_bind_complete_record_files() -> None:
    bundle = _build_plan()
    lines = bundle.planned_slots_jsonl_bytes.splitlines(keepends=True)
    slots = bundle.planned_slots
    assert slots[0]["previous_slot_file_sha256"] == "0" * 64
    assert slots[1]["previous_slot_file_sha256"] == hashlib.sha256(
        lines[0]
    ).hexdigest()
    assert json.loads(bundle.manifest.canonical_json_bytes())[
        "tail_slot_file_sha256"
    ] == hashlib.sha256(lines[-1]).hexdigest()
    assert slots[1]["previous_slot_file_sha256"] != slots[0]["slot_body_sha256"]


def test_deep_slot_tamper_fails_after_manifest_aggregate_is_rebound() -> None:
    bundle = _build_plan()
    lines = bundle.planned_slots_jsonl_bytes.splitlines(keepends=True)
    payload = json.loads(lines[1])
    payload["due_at"] = _text(BASE + timedelta(minutes=1, microseconds=1))
    lines[1] = _resign(payload, "slot_body_sha256")
    attacked = b"".join(lines)
    manifest = _manifest_for_slots(bundle, attacked)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="timing"):
        _validate_plan(
            bundle,
            planned_slots_jsonl_bytes=attacked,
            expected_manifest=manifest,
        )


def test_window_digest_is_full_canonical_file_and_cannot_be_substituted() -> None:
    bundle = _build_plan()
    lines = bundle.planned_slots_jsonl_bytes.splitlines(keepends=True)
    payload = json.loads(lines[0])
    payload["expected_requested_window_file_sha256"] = payload["slot_body_sha256"]
    lines[0] = _resign(payload, "slot_body_sha256")
    attacked = b"".join(lines)
    # Repair the next predecessor so the test reaches the window-file bridge.
    second = json.loads(lines[1])
    second["previous_slot_file_sha256"] = hashlib.sha256(lines[0]).hexdigest()
    lines[1] = _resign(second, "slot_body_sha256")
    attacked = b"".join(lines)
    manifest = _manifest_for_slots(bundle, attacked)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="window full-file"):
        _validate_plan(
            bundle,
            planned_slots_jsonl_bytes=attacked,
            expected_manifest=manifest,
        )


def test_plan_body_hash_and_complete_file_digest_are_distinct_domains() -> None:
    bundle = _build_plan()
    manifest_raw = bundle.manifest.canonical_json_bytes()
    payload = json.loads(manifest_raw)
    assert payload["plan_manifest_body_sha256"] == hashlib.sha256(
        _canonical(
            {
                key: value
                for key, value in payload.items()
                if key != "plan_manifest_body_sha256"
            }
        )
    ).hexdigest()
    assert payload["plan_manifest_body_sha256"] != hashlib.sha256(
        manifest_raw
    ).hexdigest()


def test_successor_binds_complete_previous_plan_and_epoch_boundaries() -> None:
    first = _build_plan()
    second_start = BASE + timedelta(minutes=3)
    second = _build_plan(
        start=second_start,
        end=second_start + timedelta(minutes=2),
        slot_specs=_slot_specs(
            2,
            first_window_start=BASE + timedelta(minutes=2),
        ),
        plan_id="example.plan.1",
        ledger_id="example.discovery.1",
        previous_plan=first,
    )
    payload = json.loads(second.manifest.canonical_json_bytes())
    assert payload["plan_index"] == 1
    assert payload["plan_start_at"] == json.loads(
        first.manifest.canonical_json_bytes()
    )["plan_end_at"]
    assert payload["previous_plan_manifest_file_sha256"] == hashlib.sha256(
        first.manifest.canonical_json_bytes()
    ).hexdigest()
    assert payload["previous_plan_manifest_file_sha256"] != (
        first.manifest.plan_manifest_body_sha256
    )
    assert _validate_plan(
        second,
        previous_plan=first,
    ).manifest.plan_index == 1


def test_successor_rejects_missing_previous_reused_ledger_or_boundary_gap() -> None:
    first = _build_plan()
    start = BASE + timedelta(minutes=3)
    specs = _slot_specs(2, first_window_start=BASE + timedelta(minutes=2))
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="lineage-unique"):
        _build_plan(
            start=start,
            end=start + timedelta(minutes=2),
            slot_specs=specs,
            previous_plan=first,
            ledger_id="example.discovery.0",
        )
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="start"):
        _build_plan(
            start=start + timedelta(microseconds=1),
            end=start + timedelta(minutes=2, microseconds=1),
            slot_specs=specs,
            previous_plan=first,
            ledger_id="example.discovery.1",
        )

    successor = _build_plan(
        start=start,
        end=start + timedelta(minutes=2),
        slot_specs=specs,
        previous_plan=first,
        ledger_id="example.discovery.1",
    )
    with pytest.raises(TypeError, match="previous"):
        _validate_plan(successor)


def test_successor_rejects_plan_body_hash_masquerading_as_previous_file_hash() -> None:
    first = _build_plan()
    start = BASE + timedelta(minutes=3)
    successor = _build_plan(
        start=start,
        end=start + timedelta(minutes=2),
        slot_specs=_slot_specs(2, first_window_start=BASE + timedelta(minutes=2)),
        previous_plan=first,
        ledger_id="example.discovery.1",
    )
    payload = json.loads(successor.manifest.canonical_json_bytes())
    payload["previous_plan_manifest_file_sha256"] = (
        first.manifest.plan_manifest_body_sha256
    )
    attacked = plan_v01.load_fh1_cadence_plan_manifest_v01(
        _resign(payload, "plan_manifest_body_sha256")
    )
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="full-file"):
        _validate_plan(
            successor,
            expected_manifest=attacked,
            previous_plan=first,
        )


def test_successor_accepts_contiguous_and_overlap_but_rejects_one_microsecond_gap() -> None:
    first = _build_plan()
    successor_start = BASE + timedelta(minutes=3)
    contiguous = _build_plan(
        start=successor_start,
        end=successor_start + timedelta(minutes=2),
        slot_specs=_slot_specs(
            2, first_window_start=BASE + timedelta(minutes=2)
        ),
        ledger_id="example.discovery.1",
        previous_plan=first,
    )
    assert contiguous.manifest.plan_index == 1
    overlap = _build_plan(
        start=successor_start,
        end=successor_start + timedelta(minutes=2),
        slot_specs=_slot_specs(
            2,
            first_window_start=(
                BASE + timedelta(minutes=2) - timedelta(microseconds=1)
            ),
        ),
        ledger_id="example.discovery.overlap",
        previous_plan=first,
    )
    assert overlap.manifest.plan_index == 1
    with pytest.raises(
        plan_v01.FH1CadencePlanV01Error, match="cross-epoch.*gap"
    ):
        _build_plan(
            start=successor_start,
            end=successor_start + timedelta(minutes=2),
            slot_specs=_slot_specs(
                2,
                first_window_start=(
                    BASE + timedelta(minutes=2) + timedelta(microseconds=1)
                ),
            ),
            ledger_id="example.discovery.gap",
            previous_plan=first,
        )


@pytest.mark.parametrize(
    "successor_specs",
    [
        _two_window_specs(
            BASE,
            BASE + timedelta(minutes=1),
            BASE + timedelta(minutes=1),
            BASE + timedelta(minutes=2),
        ),
        _two_window_specs(
            BASE,
            BASE + timedelta(minutes=3),
            BASE + timedelta(minutes=3),
            BASE + timedelta(minutes=4),
        ),
        _two_window_specs(
            BASE + timedelta(minutes=1, seconds=30),
            BASE + timedelta(minutes=1, seconds=59),
            BASE + timedelta(minutes=1, seconds=59),
            BASE + timedelta(minutes=3),
        ),
    ],
    ids=("whole-window-rollback", "start-rollback", "end-rollback"),
)
def test_successor_rejects_cross_epoch_false_overlap_or_endpoint_rollback(
    successor_specs: tuple[dict[str, object], ...],
) -> None:
    first = _build_plan()
    successor_start = BASE + timedelta(minutes=3)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="regresses"):
        _build_plan(
            start=successor_start,
            end=successor_start + timedelta(minutes=2),
            slot_specs=successor_specs,
            ledger_id="example.discovery.rollback",
            previous_plan=first,
        )


@pytest.mark.parametrize(
    "successor_specs",
    [
        _two_window_specs(
            BASE + timedelta(minutes=1),
            BASE + timedelta(minutes=2),
            BASE + timedelta(minutes=2),
            BASE + timedelta(minutes=3),
        ),
        _two_window_specs(
            BASE + timedelta(minutes=1, seconds=30),
            BASE + timedelta(minutes=2),
            BASE + timedelta(minutes=2),
            BASE + timedelta(minutes=3),
        ),
    ],
    ids=("exact-repeat", "strict-suffix"),
)
def test_successor_allows_cross_epoch_repeat_and_true_suffix_overlap(
    successor_specs: tuple[dict[str, object], ...],
) -> None:
    first = _build_plan()
    successor_start = BASE + timedelta(minutes=3)
    successor = _build_plan(
        start=successor_start,
        end=successor_start + timedelta(minutes=2),
        slot_specs=successor_specs,
        ledger_id="example.discovery.allowed",
        previous_plan=first,
    )
    assert successor.manifest.plan_index == 1


@pytest.mark.parametrize(
    ("argument", "value"),
    [
        ("source_id", "another.source"),
        ("city_id", "another_city"),
        ("source_registration_artifact_bytes", _artifact("another-registration")),
        ("query_artifact_bytes", _artifact("another-query")),
        ("poll_interval_artifact_bytes", _artifact("another-cadence")),
    ],
)
def test_successor_freezes_five_nonledger_discovery_identities(
    argument: str, value: object
) -> None:
    first = _build_plan()
    successor_start = BASE + timedelta(minutes=3)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="lineage"):
        _build_plan(
            start=successor_start,
            end=successor_start + timedelta(minutes=2),
            slot_specs=_slot_specs(
                2, first_window_start=BASE + timedelta(minutes=2)
            ),
            ledger_id="example.discovery.1",
            previous_plan=first,
            **{argument: value},
        )


def test_transitive_lineage_rejects_a_b_a_ledger_reuse_and_storage_tamper() -> None:
    first = _build_plan(ledger_id="ledger.A")
    second_start = BASE + timedelta(minutes=3)
    second = _build_plan(
        start=second_start,
        end=second_start + timedelta(minutes=2),
        slot_specs=_slot_specs(
            2, first_window_start=BASE + timedelta(minutes=2)
        ),
        ledger_id="ledger.B",
        previous_plan=first,
    )
    assert second.ledger_id_lineage == ("ledger.A", "ledger.B")
    third_start = BASE + timedelta(minutes=5)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="lineage-unique"):
        _build_plan(
            start=third_start,
            end=third_start + timedelta(minutes=2),
            slot_specs=_slot_specs(
                2, first_window_start=BASE + timedelta(minutes=4)
            ),
            ledger_id="ledger.A",
            previous_plan=second,
        )
    replacement_genesis = _build_plan(ledger_id="ledger.C")
    object.__setattr__(
        second,
        "_lineage_plan_manifest_bytes",
        (
            replacement_genesis.manifest.canonical_json_bytes(),
            second.manifest.canonical_json_bytes(),
        ),
    )
    with pytest.raises(
        plan_v01.FH1CadencePlanV01Error, match="predecessor full-file"
    ):
        _ = second.ledger_id_lineage
    with pytest.raises(plan_v01.FH1CadencePlanV01Error):
        _build_plan(
            start=third_start,
            end=third_start + timedelta(minutes=2),
            slot_specs=_slot_specs(
                2, first_window_start=BASE + timedelta(minutes=4)
            ),
            ledger_id="ledger.A",
            previous_plan=second,
        )


def test_lineage_outer_caps_accept_equality_reject_plus_one_before_json_parse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(plan_v01, "MAX_CADENCE_PLAN_LINEAGE_EPOCHS", 2)
    monkeypatch.setattr(plan_v01, "MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES", 10)
    equal = (b"a" * 5, b"b" * 5)
    assert plan_v01._validated_lineage_outer_bounds(equal) == equal
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="total-byte cap"):
        plan_v01._validated_lineage_outer_bounds((b"a" * 5, b"b" * 6))
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="epoch cap"):
        plan_v01._validated_lineage_outer_bounds(
            (b"not-json", b"also-not-json", b"still-not-json")
        )


def test_bundle_checks_lineage_outer_cap_before_current_artifact_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle = _build_plan()
    object.__setattr__(
        bundle,
        "_lineage_plan_manifest_bytes",
        (b"not-json", b"not-json", b"not-json"),
    )
    monkeypatch.setattr(plan_v01, "MAX_CADENCE_PLAN_LINEAGE_EPOCHS", 2)

    def _must_not_replay(_manifest: object) -> dict[str, object]:
        raise AssertionError("current plan replay ran before lineage outer precheck")

    monkeypatch.setattr(plan_v01, "_manifest_payload", _must_not_replay)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="epoch cap"):
        plan_v01._bundle_parts(bundle)


def test_successor_build_rejects_lineage_epoch_cap_before_append(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _build_plan(ledger_id="ledger.A")
    second_start = BASE + timedelta(minutes=3)
    second = _build_plan(
        start=second_start,
        end=second_start + timedelta(minutes=2),
        slot_specs=_slot_specs(
            2, first_window_start=BASE + timedelta(minutes=2)
        ),
        ledger_id="ledger.B",
        previous_plan=first,
    )
    monkeypatch.setattr(plan_v01, "MAX_CADENCE_PLAN_LINEAGE_EPOCHS", 2)
    third_start = BASE + timedelta(minutes=5)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="epoch cap"):
        _build_plan(
            start=third_start,
            end=third_start + timedelta(minutes=2),
            slot_specs=_slot_specs(
                2, first_window_start=BASE + timedelta(minutes=4)
            ),
            ledger_id="ledger.C",
            previous_plan=second,
        )


def test_successor_lineage_cap_precedes_current_slot_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _build_plan(ledger_id="ledger.A")
    second_start = BASE + timedelta(minutes=3)
    second = _build_plan(
        start=second_start,
        end=second_start + timedelta(minutes=2),
        slot_specs=_slot_specs(
            2, first_window_start=BASE + timedelta(minutes=2)
        ),
        ledger_id="ledger.B",
        previous_plan=first,
    )
    current_slots = second.planned_slots_jsonl_bytes
    current_manifest = second.manifest
    current_payload = json.loads(current_manifest.canonical_json_bytes())
    original_parse = plan_v01._parse_slots_jsonl

    def _guarded_parse(raw: object) -> object:
        if raw == current_slots:
            raise AssertionError("current slots parsed before lineage cap")
        return original_parse(raw)

    monkeypatch.setattr(plan_v01, "_parse_slots_jsonl", _guarded_parse)
    monkeypatch.setattr(plan_v01, "MAX_CADENCE_PLAN_LINEAGE_EPOCHS", 1)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="epoch cap"):
        plan_v01._validate_epoch_predecessor(
            current_payload,
            first,
            current_slots,
            current_manifest,
        )


def test_builder_checks_predecessor_epoch_cap_before_slot_spec_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _build_plan(ledger_id="ledger.A")
    monkeypatch.setattr(plan_v01, "MAX_CADENCE_PLAN_LINEAGE_EPOCHS", 1)
    original_semantic = plan_v01._semantic_artifact_bytes
    semantic_call_count = 0

    def _guarded_semantic(*args: object, **kwargs: object) -> bytes:
        nonlocal semantic_call_count
        semantic_call_count += 1
        if semantic_call_count > 6:
            raise AssertionError(
                "current semantic artifact parsed before predecessor lineage cap"
            )
        return original_semantic(*args, **kwargs)

    def _must_not_validate_specs(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("slot specs replayed before predecessor lineage cap")

    monkeypatch.setattr(plan_v01, "_semantic_artifact_bytes", _guarded_semantic)
    monkeypatch.setattr(plan_v01, "_validated_slot_specs", _must_not_validate_specs)
    start = BASE + timedelta(minutes=3)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="epoch cap"):
        _build_plan(
            start=start,
            end=start + timedelta(minutes=2),
            slot_specs=_slot_specs(
                2, first_window_start=BASE + timedelta(minutes=2)
            ),
            ledger_id="ledger.B",
            previous_plan=first,
        )
    assert semantic_call_count == 6


def test_public_validator_checks_lineage_cap_before_current_deep_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _build_plan(ledger_id="ledger.A")
    start = BASE + timedelta(minutes=3)
    second = _build_plan(
        start=start,
        end=start + timedelta(minutes=2),
        slot_specs=_slot_specs(
            2, first_window_start=BASE + timedelta(minutes=2)
        ),
        ledger_id="ledger.B",
        previous_plan=first,
    )
    current_raw = second.planned_slots_jsonl_bytes
    current_manifest = second.manifest
    artifacts = dict(second.semantic_artifact_file_bytes)
    suspension_artifacts = second.suspension_reason_artifact_file_bytes
    monkeypatch.setattr(plan_v01, "MAX_CADENCE_PLAN_LINEAGE_EPOCHS", 1)
    original_semantic_replay = plan_v01._validated_plan_semantic_artifacts
    original_slot_replay = plan_v01._validate_slots_against_manifest

    def _guarded_semantic_replay(
        manifest_payload: dict[str, object], raw_artifacts: object
    ) -> object:
        if manifest_payload["ledger_id"] == "ledger.B":
            raise AssertionError(
                "current semantic replay ran before successor lineage cap"
            )
        return original_semantic_replay(manifest_payload, raw_artifacts)

    def _guarded_slot_replay(
        raw: object,
        manifest_payload: dict[str, object],
        reason_artifacts: object,
    ) -> object:
        if manifest_payload["ledger_id"] == "ledger.B":
            raise AssertionError(
                "current slot replay ran before successor lineage cap"
            )
        return original_slot_replay(raw, manifest_payload, reason_artifacts)

    monkeypatch.setattr(
        plan_v01, "_validated_plan_semantic_artifacts", _guarded_semantic_replay
    )
    monkeypatch.setattr(
        plan_v01, "_validate_slots_against_manifest", _guarded_slot_replay
    )
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="epoch cap"):
        plan_v01.validate_fh1_cadence_plan_v01(
            current_raw,
            expected_manifest=current_manifest,
            source_registration_artifact_bytes=artifacts[
                "source_registration_sha256"
            ],
            query_artifact_bytes=artifacts["query_sha256"],
            poll_interval_artifact_bytes=artifacts["poll_interval_sha256"],
            retry_policy_artifact_bytes=artifacts["retry_policy_sha256"],
            requested_window_policy_artifact_bytes=artifacts[
                "requested_window_policy_sha256"
            ],
            anchor_validation_policy_artifact_bytes=artifacts[
                "anchor_validation_policy_sha256"
            ],
            suspension_reason_artifact_file_bytes=suspension_artifacts,
            previous_plan=first,
        )


@pytest.mark.parametrize(
    "field",
    [
        "receipt_schema_version",
        "segment_manifest_schema_version",
        "corpus_cut_manifest_schema_version",
        "segment_manifest_index_schema_version",
        "planned_slot_schema_version",
        "requested_window_artifact_schema_version",
        "transport_manifest_schema_version",
        "artifact_index_schema_version",
        "slot_outcome_schema_version",
        "reconciliation_manifest_schema_version",
        "anchor_validation_report_schema_version",
    ],
)
def test_plan_loader_rejects_every_schema_tuple_drift(field: str) -> None:
    payload = json.loads(_build_plan().manifest.canonical_json_bytes())
    payload[field] = "FOREIGN-v9"
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="frozen tuple"):
        plan_v01.load_fh1_cadence_plan_manifest_v01(
            _resign(payload, "plan_manifest_body_sha256")
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("expected_max_recorded_attempts_per_slot", 2),
        ("expected_max_recorded_attempts_per_slot", True),
        ("cadence_microseconds", True),
        ("early_start_tolerance_microseconds", -1),
        ("late_start_tolerance_microseconds", 41_000_000),
        ("slot_count", 2),
        ("plan_start_at", "2026-09-01T00:00:00Z"),
    ],
)
def test_plan_loader_rejects_integer_and_interval_contradictions(
    field: str, value: object
) -> None:
    payload = json.loads(_build_plan().manifest.canonical_json_bytes())
    payload[field] = value
    with pytest.raises((TypeError, plan_v01.FH1CadencePlanV01Error)):
        plan_v01.load_fh1_cadence_plan_manifest_v01(
            _resign(payload, "plan_manifest_body_sha256")
        )


@pytest.mark.parametrize(
    "attack",
    [
        b'{}\r\n',
        b'\xef\xbb\xbf{}\n',
        b'{"schema_version":NaN}\n',
        b'{"a":1,"a":2}\n',
        b'{ "a":1}\n',
        b'\xff\n',
    ],
)
def test_manifest_parser_rejects_cr_bom_nan_duplicate_noncanonical_and_utf8(
    attack: bytes,
) -> None:
    with pytest.raises(plan_v01.FH1CadencePlanV01Error):
        plan_v01.load_fh1_cadence_plan_manifest_v01(attack)


def test_outer_type_and_record_caps_are_checked_before_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(TypeError):
        plan_v01.build_fh1_cadence_plan_v01(  # type: ignore[arg-type]
            list(_slot_specs()),
            plan_id="x",
            ledger_id="l",
            source_id="s",
            city_id="c",
            source_registration_artifact_bytes=_artifact("r"),
            query_artifact_bytes=_artifact("q"),
            poll_interval_artifact_bytes=_artifact("p"),
            plan_start_at=_text(BASE),
            plan_end_at=_text(BASE + timedelta(minutes=3)),
            cadence_microseconds=60_000_000,
            early_start_tolerance_microseconds=0,
            late_start_tolerance_microseconds=0,
            completion_deadline_microseconds=1,
            retry_policy_artifact_bytes=_artifact("retry"),
            requested_window_policy_artifact_bytes=_artifact("window"),
            anchor_validation_policy_artifact_bytes=_artifact("anchor"),
            declared_frozen_at=_text(BASE - timedelta(hours=1)),
        )
    monkeypatch.setattr(plan_v01, "MAX_CADENCE_PLAN_SLOTS", 2)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="slot count"):
        _build_plan()


def test_factory_objects_are_immutable_and_not_publicly_constructible() -> None:
    bundle = _build_plan()
    with pytest.raises(TypeError):
        plan_v01.FH1CadencePlanManifestV01()
    with pytest.raises(TypeError):
        plan_v01.FH1CadencePlanBundleV01()
    with pytest.raises(AttributeError):
        bundle.manifest._canonical_bytes = b"{}\n"  # type: ignore[misc]
    with pytest.raises(AttributeError):
        bundle._slots_jsonl_bytes = b"{}\n"  # type: ignore[misc]


def test_declared_freeze_time_is_only_a_declaration_not_local_anchor_proof() -> None:
    late = BASE + timedelta(days=1)
    bundle = _build_plan(declared_frozen_at=late)
    payload = json.loads(bundle.manifest.canonical_json_bytes())
    assert payload["declared_frozen_at"] == _text(late)


def test_plan_digests_are_derived_from_all_six_sealed_semantic_artifacts() -> None:
    bundle = _build_plan()
    payload = json.loads(bundle.manifest.canonical_json_bytes())
    artifacts = bundle.semantic_artifact_file_bytes
    assert set(artifacts) == set(plan_v01._SEMANTIC_DIGEST_FIELDS)
    for field, raw in artifacts.items():
        assert payload[field] == hashlib.sha256(raw).hexdigest()


@pytest.mark.parametrize(
    "argument",
    [
        "source_registration_artifact_bytes",
        "query_artifact_bytes",
        "poll_interval_artifact_bytes",
        "retry_policy_artifact_bytes",
        "requested_window_policy_artifact_bytes",
        "anchor_validation_policy_artifact_bytes",
    ],
)
def test_builder_rejects_missing_or_noncanonical_semantic_artifact_bytes(
    argument: str,
) -> None:
    with pytest.raises(plan_v01.FH1CadencePlanV01Error):
        _build_plan(**{argument: b'{ "value":"not-canonical"}\n'})
    with pytest.raises(plan_v01.FH1CadencePlanV01Error):
        _build_plan(**{argument: b""})


@pytest.mark.parametrize(
    "attack",
    [
        b'\xef\xbb\xbf{"value":"x"}\n',
        b'{"value":"x"}\r\n',
        b'{"value":1,"value":2}\n',
        b'{"value":NaN}\n',
        b'\xff\n',
        pytest.param(
            b'"' + b"x" * plan_v01.MAX_SEMANTIC_ARTIFACT_BYTES + b'"\n',
            id="oversized",
        ),
    ],
)
def test_semantic_artifact_parser_rejects_bom_cr_duplicate_nan_utf8_and_cap(
    attack: bytes,
) -> None:
    with pytest.raises(plan_v01.FH1CadencePlanV01Error):
        _build_plan(query_artifact_bytes=attack)


@pytest.mark.parametrize("field", list(plan_v01._SEMANTIC_DIGEST_FIELDS))
def test_validator_rejects_same_length_semantic_artifact_tamper(field: str) -> None:
    bundle = _build_plan()
    original = bundle.semantic_artifact_file_bytes[field]
    payload = json.loads(original)
    value = str(payload["value"])
    payload["value"] = ("x" if value[-1:] != "x" else "y") + value[1:]
    attacked = _canonical(payload)
    assert len(attacked) == len(original)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="exact semantic"):
        _validate_plan(bundle, semantic_overrides={field: attacked})


def test_bundle_detects_semantic_artifact_storage_tamper() -> None:
    bundle = _build_plan()
    artifacts = list(bundle.semantic_artifact_file_bytes.values())
    artifacts[0] = _artifact("tamper-registr")
    object.__setattr__(bundle, "_semantic_artifact_bytes", tuple(artifacts))
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="exact semantic"):
        _ = bundle.semantic_artifact_file_bytes


def test_suspension_reason_preimage_is_mandatory_exact_and_has_no_orphans() -> None:
    specs = list(_slot_specs())
    specs[1] = dict(specs[1])
    specs[1].update(
        {
            "slot_disposition": "PREDECLARED_SUSPENSION",
            "suspension_id": "maintenance.1",
            "suspension_reason_artifact_bytes": _artifact("maintenance"),
        }
    )
    bundle = _build_plan(slot_specs=tuple(specs))
    expected = (("maintenance.1", _artifact("maintenance")),)
    assert bundle.suspension_reason_artifact_file_bytes == expected
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="missing"):
        _validate_plan(bundle, suspension_artifacts=())
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="orphaned"):
        _validate_plan(
            bundle,
            suspension_artifacts=(
                *expected,
                ("orphan.1", _artifact("orphan")),
            ),
        )
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="digest differs"):
        _validate_plan(
            bundle,
            suspension_artifacts=(("maintenance.1", _artifact("maintenancf")),),
        )


def test_builder_snapshots_slot_specs_without_mutating_caller_input() -> None:
    specs = list(_slot_specs())
    specs[0] = dict(specs[0])
    specs[0].update(
        {
            "slot_disposition": "PREDECLARED_SUSPENSION",
            "suspension_id": "maintenance.1",
            "suspension_reason_artifact_bytes": _artifact("maintenance"),
        }
    )
    supplied = tuple(specs)
    before = copy.deepcopy(supplied)
    before_reason = supplied[0]["suspension_reason_artifact_bytes"]
    _build_plan(slot_specs=supplied)
    assert supplied == before
    assert supplied[0]["suspension_reason_artifact_bytes"] is before_reason


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("plan_id", "another.plan"),
        ("ledger_id", "another.ledger"),
        ("source_id", "another.source"),
        ("city_id", "another_city"),
        ("source_registration_sha256", _digest("another-registration")),
        ("query_sha256", _digest("another-query")),
        ("poll_interval_sha256", _digest("another-cadence")),
    ],
)
def test_zero_corpus_bridge_rejects_plan_and_all_six_identity_drifts(
    field: str, value: str
) -> None:
    plan = _build_plan()
    cut = _zero_cut(plan, **{field: value})
    with pytest.raises(plan_v01.FH1CadencePlanV01Error):
        plan_v01.validate_fh1_cadence_plan_corpus_cut_bridge_v01(plan, cut)


def test_zero_corpus_bridge_rejects_plan_body_hash_as_file_hash() -> None:
    plan = _build_plan()
    cut = _zero_cut(
        plan,
        plan_manifest_file_sha256=plan.manifest.plan_manifest_body_sha256,
    )
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="complete plan file"):
        plan_v01.validate_fh1_cadence_plan_corpus_cut_bridge_v01(plan, cut)


def test_zero_corpus_bridge_accepts_early_cut_but_reports_deadline_not_reached() -> None:
    plan = _build_plan()
    early_cut = _zero_cut(plan, cut_at=BASE + timedelta(minutes=1))
    assert plan_v01.validate_fh1_cadence_plan_corpus_cut_bridge_v01(
        plan, early_cut
    ) is early_cut
    assert not plan_v01.fh1_cadence_corpus_cut_reaches_final_deadline_v01(
        plan, early_cut
    )
    late_cut = _zero_cut(plan, cut_at=BASE + timedelta(minutes=3))
    assert plan_v01.fh1_cadence_corpus_cut_reaches_final_deadline_v01(
        plan, late_cut
    )


def test_nonempty_corpus_uses_the_same_strict_structural_bridge() -> None:
    plan = _build_plan()
    cut = _nonempty_cut(plan)
    assert cut.manifest.receipt_count == 1
    assert plan_v01.validate_fh1_cadence_plan_corpus_cut_bridge_v01(
        plan, cut
    ) is cut


def test_bridge_rejects_attacked_schema_tuple_even_if_factory_storage_is_replaced() -> None:
    plan = _build_plan()
    cut = _zero_cut(plan)
    payload = json.loads(cut.manifest.canonical_json_bytes())
    payload["receipt_schema_version"] = "FOREIGN-v9"
    attacked_raw = _resign(payload, "corpus_cut_manifest_body_sha256")
    with pytest.raises(cut_v01.DiscoveryPollCorpusCutV01Error):
        cut_v01.load_discovery_poll_corpus_cut_manifest_v01(attacked_raw)
    # Even direct storage replacement cannot turn malformed bytes into a bridge.
    object.__setattr__(cut.manifest, "_canonical_bytes", attacked_raw)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="not intact"):
        plan_v01.validate_fh1_cadence_plan_corpus_cut_bridge_v01(plan, cut)


def test_bundle_detects_expected_window_storage_tamper() -> None:
    bundle = _build_plan()
    windows = list(bundle.expected_requested_window_file_bytes)
    windows[0] = windows[0].replace(b"HALF_OPEN", b"HALF_CLOSED")
    object.__setattr__(bundle, "_expected_window_bytes", tuple(windows))
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="sealed expected-window"):
        _ = bundle.expected_requested_window_file_bytes


def test_public_requested_window_loader_roundtrips_exact_complete_file() -> None:
    raw = _build_plan().expected_requested_window_file_bytes[0]
    payload = json.loads(raw)
    window = plan_v01.load_fh1_requested_window_v01(raw)

    assert type(window) is plan_v01.FH1RequestedWindowV01
    assert window.canonical_json_bytes() == raw
    assert window.canonical_file_sha256 == hashlib.sha256(raw).hexdigest()
    assert window.schema_version == plan_v01.REQUESTED_WINDOW_V01_SCHEMA_VERSION
    assert window.plan_id == payload["plan_id"]
    assert window.slot_id == payload["slot_id"]
    assert window.slot_index == payload["slot_index"]
    assert window.source_id == payload["source_id"]
    assert window.city_id == payload["city_id"]
    assert window.query_sha256 == payload["query_sha256"]
    assert window.interval_start_at == payload["interval_start_at"]
    assert window.interval_end_at == payload["interval_end_at"]
    assert window.boundary_semantics == "HALF_OPEN"


def test_requested_window_constructor_is_closed_and_instance_is_immutable() -> None:
    with pytest.raises(TypeError, match="factory-issued only"):
        plan_v01.FH1RequestedWindowV01()
    window = plan_v01.load_fh1_requested_window_v01(
        _build_plan().expected_requested_window_file_bytes[0]
    )
    with pytest.raises(AttributeError, match="immutable"):
        window.plan_id = "attack"  # type: ignore[misc]


def test_requested_window_every_access_rejects_sealed_storage_tamper() -> None:
    window = plan_v01.load_fh1_requested_window_v01(
        _build_plan().expected_requested_window_file_bytes[0]
    )
    attacked = window.canonical_json_bytes().replace(b"HALF_OPEN", b"HALF_CLOSED")
    object.__setattr__(window, "_canonical_bytes", attacked)
    with pytest.raises(plan_v01.FH1CadencePlanV01Error):
        _ = window.boundary_semantics
    with pytest.raises(plan_v01.FH1CadencePlanV01Error):
        _ = window.canonical_file_sha256


def test_requested_window_every_access_rejects_provenance_tamper() -> None:
    window = plan_v01.load_fh1_requested_window_v01(
        _build_plan().expected_requested_window_file_bytes[0]
    )
    object.__setattr__(window, "_provenance", object())
    with pytest.raises(plan_v01.FH1CadencePlanV01Error, match="factory-issued"):
        _ = window.plan_id


@pytest.mark.parametrize(
    "attack",
    [
        lambda raw: raw[:-1],
        lambda raw: raw.replace(b"\n", b"\r\n"),
        lambda raw: b"\xef\xbb\xbf" + raw,
        lambda raw: raw.replace(b'"boundary_semantics":', b'"boundary_semantics" :'),
        lambda raw: raw.replace(
            b'"boundary_semantics":"HALF_OPEN"',
            b'"boundary_semantics":"HALF_OPEN","boundary_semantics":"HALF_OPEN"',
        ),
    ],
)
def test_requested_window_loader_rejects_noncanonical_complete_files(attack) -> None:
    raw = _build_plan().expected_requested_window_file_bytes[0]
    with pytest.raises(plan_v01.FH1CadencePlanV01Error):
        plan_v01.load_fh1_requested_window_v01(attack(raw))


def test_requested_window_digest_is_complete_file_domain_not_body_domain() -> None:
    raw = _build_plan().expected_requested_window_file_bytes[0]
    window = plan_v01.load_fh1_requested_window_v01(raw)
    assert window.canonical_file_sha256 == hashlib.sha256(raw).hexdigest()
    assert window.canonical_file_sha256 != hashlib.sha256(raw.removesuffix(b"\n")).hexdigest()
    assert window.canonical_file_sha256 != window.query_sha256
