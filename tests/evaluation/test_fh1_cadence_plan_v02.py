from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation import fh1_cadence_artifact_index_v01 as index_v01
from cascade_pinn.evaluation import fh1_cadence_plan_v01 as plan_v01
from cascade_pinn.evaluation import fh1_cadence_plan_v02 as plan_v02
from cascade_pinn.evaluation import fh1_discovery_poll_corpus_cut_v01 as cut_v01
from cascade_pinn.evaluation import fh1_discovery_poll_ledger as receipt_v01
from cascade_pinn.evaluation import fh1_discovery_poll_ledger_v02 as ledger_v02
from cascade_pinn.evaluation import fh1_discovery_poll_receipt_v02 as receipt_v02
from cascade_pinn.evaluation import fh1_discovery_poll_segment_chain_v03 as segment_v03

BASE = datetime(2026, 9, 2, 0, 0, tzinfo=UTC)
WINDOW_BASE = BASE - timedelta(hours=2)
_USE_BUNDLE = object()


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


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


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


def _slot_specs(epoch: int) -> tuple[dict[str, object], ...]:
    first_start = WINDOW_BASE + timedelta(minutes=epoch * 10)
    return (
        {
            "slot_id": f"slot.{epoch}.0",
            "slot_disposition": "DUE",
            "suspension_id": None,
            "suspension_reason_artifact_bytes": None,
            "expected_window_start_at": _text(first_start),
            "expected_window_end_at": _text(first_start + timedelta(minutes=10)),
        },
        {
            "slot_id": f"slot.{epoch}.1",
            "slot_disposition": "DUE",
            "suspension_id": None,
            "suspension_reason_artifact_bytes": None,
            "expected_window_start_at": _text(first_start + timedelta(minutes=5)),
            "expected_window_end_at": _text(first_start + timedelta(minutes=15)),
        },
    )


def _build_kwargs(epoch: int) -> dict[str, object]:
    start = BASE + timedelta(minutes=epoch * 2)
    return {
        "plan_id": "example.plan.v02",
        "ledger_id": f"example.discovery.{epoch}",
        "source_id": "example.events",
        "city_id": "example_city",
        "source_registration_artifact_bytes": _artifact("registration"),
        "query_artifact_bytes": _artifact("query"),
        "poll_interval_artifact_bytes": _artifact("cadence"),
        "plan_start_at": _text(start),
        "plan_end_at": _text(start + timedelta(minutes=2)),
        "cadence_microseconds": 60_000_000,
        "early_start_tolerance_microseconds": 10_000_000,
        "late_start_tolerance_microseconds": 20_000_000,
        "completion_deadline_microseconds": 40_000_000,
        "retry_policy_artifact_bytes": _artifact("retry-policy"),
        "requested_window_policy_artifact_bytes": _artifact("window-policy"),
        "anchor_validation_policy_artifact_bytes": _artifact("anchor-policy"),
        "declared_frozen_at": _text(BASE - timedelta(hours=1)),
    }


def _build_v02(
    epoch: int = 0,
    *,
    previous_plan: plan_v02.FH1CadencePlanBundleV02 | None = None,
    slot_specs: object | None = None,
    **updates: object,
) -> plan_v02.FH1CadencePlanBundleV02:
    arguments = _build_kwargs(epoch)
    arguments.update(updates)
    return plan_v02.build_fh1_cadence_plan_v02(
        _slot_specs(epoch) if slot_specs is None else slot_specs,
        previous_plan=previous_plan,
        **arguments,
    )


def _build_v01(
    epoch: int = 0,
    *,
    previous_plan: plan_v01.FH1CadencePlanBundleV01 | None = None,
    **updates: object,
) -> plan_v01.FH1CadencePlanBundleV01:
    arguments = _build_kwargs(epoch)
    arguments.update(updates)
    return plan_v01.build_fh1_cadence_plan_v01(
        _slot_specs(epoch), previous_plan=previous_plan, **arguments
    )


def _validate_v02(
    bundle: plan_v02.FH1CadencePlanBundleV02,
    *,
    previous_plan: plan_v02.FH1CadencePlanBundleV02 | None = None,
    expected_manifest: object | None = None,
    slots_raw: object | None = None,
    semantic_overrides: dict[str, object] | None = None,
    suspension_artifacts: object = _USE_BUNDLE,
) -> plan_v02.FH1CadencePlanBundleV02:
    artifacts: dict[str, object] = dict(bundle.semantic_artifact_file_bytes)
    if semantic_overrides is not None:
        artifacts.update(semantic_overrides)
    return plan_v02.validate_fh1_cadence_plan_v02(
        bundle.planned_slots_jsonl_bytes if slots_raw is None else slots_raw,
        expected_manifest=bundle.manifest if expected_manifest is None else expected_manifest,
        source_registration_artifact_bytes=artifacts["source_registration_sha256"],
        query_artifact_bytes=artifacts["query_sha256"],
        poll_interval_artifact_bytes=artifacts["poll_interval_sha256"],
        retry_policy_artifact_bytes=artifacts["retry_policy_sha256"],
        requested_window_policy_artifact_bytes=artifacts["requested_window_policy_sha256"],
        anchor_validation_policy_artifact_bytes=artifacts["anchor_validation_policy_sha256"],
        suspension_reason_artifact_file_bytes=(
            bundle.suspension_reason_artifact_file_bytes
            if suspension_artifacts is _USE_BUNDLE
            else suspension_artifacts
        ),
        previous_plan=previous_plan,
    )


def _surrogate(
    bundle: plan_v02.FH1CadencePlanBundleV02,
) -> plan_v01.FH1CadencePlanBundleV01:
    return plan_v02._bundle_parts(bundle)[1]


def _zero_cut(
    plan: plan_v02.FH1CadencePlanBundleV02,
    *,
    cut_at: datetime | None = None,
    plan_digest: str | None = None,
    **updates: str,
) -> cut_v01.DiscoveryPollCorpusCutBundleV01:
    payload = json.loads(plan.manifest.canonical_json_bytes())
    arguments = {
        "plan_id": payload["plan_id"],
        "plan_manifest_file_sha256": (
            plan.manifest.canonical_file_sha256 if plan_digest is None else plan_digest
        ),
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
    raw_response = b'{"event":"one"}\n'
    payload: dict[str, object] = {
        "city_id": "example_city",
        "clock_provenance_sha256": _digest("clock"),
        "completed_at": _text(BASE + timedelta(seconds=10)),
        "failure_detail_sha256": None,
        "ledger_id": "example.discovery.0",
        "ledger_observed_at": _text(BASE + timedelta(seconds=12)),
        "page_count": 1,
        "pagination_complete": True,
        "parser_sha256": _digest("parser"),
        "poll_interval_sha256": _artifact_digest("cadence"),
        "poll_sequence": 0,
        "previous_receipt_sha256": ledger_v02.GENESIS_PREVIOUS_RECEIPT_SHA256,
        "prior_http_2xx_exchange_observed": False,
        "query_sha256": _artifact_digest("query"),
        "raw_response_byte_count": len(raw_response),
        "raw_response_sha256": hashlib.sha256(raw_response).hexdigest(),
        "receipt_sha256": "0" * 64,
        "requested_window_sha256": _digest("actual-window"),
        "retrieved_at": _text(BASE + timedelta(seconds=11)),
        "row_count": 1,
        "schema_conformance": receipt_v01.SchemaConformance.CONFORMS.value,
        "schema_version": receipt_v02.DISCOVERY_POLL_RECEIPT_V02_SCHEMA_VERSION,
        "source_clock_relation": receipt_v01.SourceClockRelation.NOT_AFTER_RETRIEVED.value,
        "source_id": "example.events",
        "source_registration_sha256": _artifact_digest("registration"),
        "source_schema_sha256": _digest("source-schema"),
        "source_updated_at": _text(BASE - timedelta(seconds=1)),
        "started_at": _text(BASE),
        "status": receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS.value,
        "terminal_exchange_outcome": receipt_v02.TerminalExchangeOutcome.HTTP_RESPONSE.value,
        "terminal_http_status_code": 200,
        "transport_manifest_sha256": _digest("transport"),
    }
    return receipt_v02.load_discovery_poll_receipt_v02(_resign_receipt(payload))


def _nonempty_cut(
    plan: plan_v02.FH1CadencePlanBundleV02,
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


def test_genesis_build_seals_exact_v02_tuple_and_v01_shared_artifacts() -> None:
    bundle = _build_v02()
    surrogate = _surrogate(bundle)
    payload = json.loads(bundle.manifest.canonical_json_bytes())
    shadow = json.loads(surrogate.manifest.canonical_json_bytes())

    assert payload["schema_version"] == plan_v02.CADENCE_PLAN_MANIFEST_V02_SCHEMA_VERSION
    assert (
        payload["slot_outcome_schema_version"] == plan_v02.CADENCE_SLOT_OUTCOME_V02_SCHEMA_VERSION
    )
    assert (
        payload["reconciliation_manifest_schema_version"]
        == plan_v02.CADENCE_RECONCILIATION_MANIFEST_V02_SCHEMA_VERSION
    )
    assert (
        payload["artifact_index_schema_version"]
        == plan_v01.CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION
    )
    assert payload["planned_slot_schema_version"] == (
        plan_v01.CADENCE_PLANNED_SLOT_V01_SCHEMA_VERSION
    )
    assert payload["requested_window_artifact_schema_version"] == (
        plan_v01.REQUESTED_WINDOW_V01_SCHEMA_VERSION
    )
    changed = {key for key in payload if payload[key] != shadow[key]}
    assert changed == {
        "schema_version",
        "slot_outcome_schema_version",
        "reconciliation_manifest_schema_version",
        "plan_manifest_body_sha256",
    }
    assert bundle.planned_slots_jsonl_bytes == surrogate.planned_slots_jsonl_bytes
    assert bundle.expected_requested_window_file_bytes == (
        surrogate.expected_requested_window_file_bytes
    )
    assert dict(bundle.semantic_artifact_file_bytes) == dict(surrogate.semantic_artifact_file_bytes)
    assert bundle.suspension_reason_artifact_file_bytes == ()
    assert bundle.ledger_id_lineage == ("example.discovery.0",)
    assert bundle.lineage_plan_manifest_file_bytes == (bundle.manifest.canonical_json_bytes(),)
    assert len(bundle.planned_slots) == bundle.manifest.slot_count == 2


def test_requested_window_files_remain_exact_v01_factory_artifacts() -> None:
    bundle = _build_v02()
    for raw in bundle.expected_requested_window_file_bytes:
        window = plan_v01.load_fh1_requested_window_v01(raw)
        assert type(window) is plan_v01.FH1RequestedWindowV01
        assert window.schema_version == plan_v01.REQUESTED_WINDOW_V01_SCHEMA_VERSION


def test_load_and_validate_round_trip_preserve_exact_v02_bytes() -> None:
    bundle = _build_v02()
    loaded = plan_v02.load_fh1_cadence_plan_manifest_v02(bundle.manifest.canonical_json_bytes())
    replayed = _validate_v02(bundle, expected_manifest=loaded)
    assert type(loaded) is plan_v02.FH1CadencePlanManifestV02
    assert type(replayed) is plan_v02.FH1CadencePlanBundleV02
    assert replayed.manifest.canonical_json_bytes() == bundle.manifest.canonical_json_bytes()
    assert replayed.planned_slots_jsonl_bytes == bundle.planned_slots_jsonl_bytes
    assert replayed.expected_requested_window_file_bytes == (
        bundle.expected_requested_window_file_bytes
    )


def test_planned_slot_loader_replays_v01_records_under_v02_manifest() -> None:
    bundle = _build_v02()
    records = plan_v02.load_fh1_cadence_planned_slots_v02_jsonl(
        bundle.planned_slots_jsonl_bytes,
        plan_manifest=bundle.manifest,
        suspension_reason_artifact_file_bytes=(),
    )
    assert tuple(dict(record) for record in records) == tuple(
        dict(record) for record in bundle.planned_slots
    )
    with pytest.raises(TypeError):
        plan_v02.load_fh1_cadence_planned_slots_v02_jsonl(
            bundle.planned_slots_jsonl_bytes,
            plan_manifest=_surrogate(bundle).manifest,  # type: ignore[arg-type]
            suspension_reason_artifact_file_bytes=(),
        )


def test_body_hash_and_complete_file_hash_use_distinct_domains() -> None:
    bundle = _build_v02()
    raw = bundle.manifest.canonical_json_bytes()
    payload = json.loads(raw)
    body = {key: value for key, value in payload.items() if key != "plan_manifest_body_sha256"}
    assert payload["plan_manifest_body_sha256"] == hashlib.sha256(_canonical(body)).hexdigest()
    assert bundle.manifest.canonical_file_sha256 == hashlib.sha256(raw).hexdigest()
    assert bundle.manifest.canonical_file_sha256 != bundle.manifest.plan_manifest_body_sha256
    assert (
        bundle.manifest.canonical_file_sha256 != hashlib.sha256(raw.removesuffix(b"\n")).hexdigest()
    )


@pytest.mark.parametrize(
    "mutator",
    [
        lambda raw: b"\xef\xbb\xbf" + raw,
        lambda raw: raw.replace(b"\n", b"\r\n"),
        lambda raw: raw.removesuffix(b"\n"),
        lambda raw: raw.replace(b"{", b"{ ", 1),
        lambda raw: raw.replace(b'"plan_index":0', b'"plan_index":NaN'),
        lambda raw: raw.replace(
            b"{",
            b'{"schema_version":"FH1-CADENCE-PLAN-MANIFEST-v0.2",',
            1,
        ),
    ],
    ids=("bom", "crlf", "missing-lf", "noncanonical-space", "nan", "duplicate-key"),
)
def test_native_loader_rejects_framing_and_json_attacks_before_projection(
    mutator: object,
) -> None:
    raw = _build_v02().manifest.canonical_json_bytes()
    attacked = mutator(raw)  # type: ignore[operator]
    with pytest.raises(plan_v02.FH1CadencePlanV02Error) as captured:
        plan_v02.load_fh1_cadence_plan_manifest_v02(attacked)
    assert not isinstance(captured.value.__cause__, plan_v01.FH1CadencePlanV01Error)


def test_native_loader_rejects_wrong_body_before_projection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = _build_v02().manifest.canonical_json_bytes()
    payload = json.loads(raw)
    payload["declared_frozen_at"] = _text(BASE - timedelta(hours=2))

    def forbidden_projection(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("projection ran before native body-hash validation")

    monkeypatch.setattr(plan_v02, "_project_v02_payload_to_v01_manifest", forbidden_projection)
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="body self-hash"):
        plan_v02.load_fh1_cadence_plan_manifest_v02(_canonical(payload))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", plan_v01.CADENCE_PLAN_MANIFEST_V01_SCHEMA_VERSION),
        ("slot_outcome_schema_version", plan_v01.CADENCE_SLOT_OUTCOME_V01_SCHEMA_VERSION),
        (
            "reconciliation_manifest_schema_version",
            plan_v01.CADENCE_RECONCILIATION_MANIFEST_V01_SCHEMA_VERSION,
        ),
        ("artifact_index_schema_version", "FH1-CADENCE-ARTIFACT-INDEX-v0.2"),
        ("planned_slot_schema_version", "FH1-CADENCE-PLANNED-SLOT-v0.2"),
        ("requested_window_artifact_schema_version", "FH1-REQUESTED-WINDOW-v0.2"),
    ],
)
def test_loader_rejects_every_mixed_or_unsupported_schema_tuple(field: str, value: str) -> None:
    payload = json.loads(_build_v02().manifest.canonical_json_bytes())
    payload[field] = value
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="tuple|profile"):
        plan_v02.load_fh1_cadence_plan_manifest_v02(_resign(payload, "plan_manifest_body_sha256"))


def test_loader_rejects_unknown_missing_and_nonexact_field_types() -> None:
    payload = json.loads(_build_v02().manifest.canonical_json_bytes())
    extra = dict(payload, extra=True)
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="key set"):
        plan_v02.load_fh1_cadence_plan_manifest_v02(_resign(extra, "plan_manifest_body_sha256"))
    missing = dict(payload)
    del missing["city_id"]
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="key set"):
        plan_v02.load_fh1_cadence_plan_manifest_v02(_resign(missing, "plan_manifest_body_sha256"))
    wrong_type = dict(payload)
    wrong_type["schema_version"] = 2
    with pytest.raises(TypeError):
        plan_v02.load_fh1_cadence_plan_manifest_v02(
            _resign(wrong_type, "plan_manifest_body_sha256")
        )
    boolean_index = dict(payload)
    boolean_index["plan_index"] = False
    with pytest.raises(TypeError):
        plan_v02.load_fh1_cadence_plan_manifest_v02(
            _resign(boolean_index, "plan_manifest_body_sha256")
        )


def test_three_epoch_lineages_keep_original_and_surrogate_hash_domains_separate() -> None:
    first = _build_v02(0)
    second = _build_v02(1, previous_plan=first)
    third = _build_v02(2, previous_plan=second)
    v02_lineage = third.lineage_plan_manifest_file_bytes
    surrogate = _surrogate(third)
    v01_lineage = surrogate.lineage_plan_manifest_file_bytes

    assert third.ledger_id_lineage == (
        "example.discovery.0",
        "example.discovery.1",
        "example.discovery.2",
    )
    assert len(v02_lineage) == len(v01_lineage) == 3
    for position, (v02_raw, v01_raw) in enumerate(zip(v02_lineage, v01_lineage, strict=True)):
        v02_payload = json.loads(v02_raw)
        v01_payload = json.loads(v01_raw)
        if position == 0:
            expected_v02_previous = expected_v01_previous = "0" * 64
        else:
            expected_v02_previous = hashlib.sha256(v02_lineage[position - 1]).hexdigest()
            expected_v01_previous = hashlib.sha256(v01_lineage[position - 1]).hexdigest()
        assert v02_payload["previous_plan_manifest_file_sha256"] == (expected_v02_previous)
        assert v01_payload["previous_plan_manifest_file_sha256"] == (expected_v01_previous)
        if position:
            assert expected_v02_previous != expected_v01_previous
        projected = plan_v02._project_v02_payload_to_v01_manifest(
            v02_payload, previous_v01_file_sha256=expected_v01_previous
        )
        assert projected.canonical_json_bytes() == v01_raw
        assert (
            plan_v02._project_v01_manifest_to_v02_bytes(
                projected, previous_v02_file_sha256=expected_v02_previous
            )
            == v02_raw
        )
        assert expected_v02_previous != v02_payload["plan_manifest_body_sha256"]


@pytest.mark.parametrize("wrong_kind", ["body", "surrogate"])
def test_successor_validation_rejects_nonoriginal_predecessor_digest(
    wrong_kind: str,
) -> None:
    first = _build_v02(0)
    second = _build_v02(1, previous_plan=first)
    payload = json.loads(second.manifest.canonical_json_bytes())
    if wrong_kind == "body":
        wrong_digest = first.manifest.plan_manifest_body_sha256
    else:
        wrong_digest = _surrogate(first).manifest.canonical_file_sha256
    payload["previous_plan_manifest_file_sha256"] = wrong_digest
    attacked = plan_v02.load_fh1_cadence_plan_manifest_v02(
        _resign(payload, "plan_manifest_body_sha256")
    )
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="complete-file"):
        _validate_v02(second, expected_manifest=attacked, previous_plan=first)


def test_successor_validate_round_trip_requires_exact_previous_v02_bundle() -> None:
    first = _build_v02(0)
    second = _build_v02(1, previous_plan=first)
    replayed = _validate_v02(second, previous_plan=first)
    assert replayed.manifest.canonical_json_bytes() == second.manifest.canonical_json_bytes()
    with pytest.raises(TypeError):
        _validate_v02(second, previous_plan=None)
    with pytest.raises(TypeError):
        _validate_v02(second, previous_plan=_surrogate(first))  # type: ignore[arg-type]
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="genesis"):
        _validate_v02(first, previous_plan=second)


def test_build_rejects_v01_to_v02_and_v02_to_v01_previous_mixing() -> None:
    first_v01 = _build_v01()
    first_v02 = _build_v02()
    with pytest.raises(TypeError):
        _build_v02(1, previous_plan=first_v01)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        _build_v01(1, previous_plan=first_v02)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        plan_v02.validate_fh1_cadence_plan_v02(
            first_v02.planned_slots_jsonl_bytes,
            expected_manifest=first_v01.manifest,  # type: ignore[arg-type]
            source_registration_artifact_bytes=_artifact("registration"),
            query_artifact_bytes=_artifact("query"),
            poll_interval_artifact_bytes=_artifact("cadence"),
            retry_policy_artifact_bytes=_artifact("retry-policy"),
            requested_window_policy_artifact_bytes=_artifact("window-policy"),
            anchor_validation_policy_artifact_bytes=_artifact("anchor-policy"),
            suspension_reason_artifact_file_bytes=(),
        )


def test_ledger_identity_and_epoch_boundary_drift_are_rejected() -> None:
    first = _build_v02(0)
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="shared"):
        _build_v02(1, previous_plan=first, ledger_id="example.discovery.0")
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="shared"):
        _build_v02(1, previous_plan=first, source_id="other.events")
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="shared"):
        _build_v02(
            1,
            previous_plan=first,
            plan_start_at=_text(BASE + timedelta(minutes=3)),
            plan_end_at=_text(BASE + timedelta(minutes=5)),
        )


def test_transitive_a_b_a_ledger_reuse_is_rejected() -> None:
    first = _build_v02(0)
    second = _build_v02(1, previous_plan=first)
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="shared"):
        _build_v02(2, previous_plan=second, ledger_id="example.discovery.0")


@pytest.mark.parametrize("mode", ["delete", "reorder", "ledger", "identity", "boundary"])
def test_original_lineage_storage_tamper_is_rejected(mode: str) -> None:
    first = _build_v02(0)
    second = _build_v02(1, previous_plan=first)
    third = _build_v02(2, previous_plan=second)
    lineage = list(third.lineage_plan_manifest_file_bytes)
    if mode == "delete":
        lineage = lineage[1:]
    elif mode == "reorder":
        lineage[0], lineage[1] = lineage[1], lineage[0]
    else:
        position = 1
        payload = json.loads(lineage[position])
        if mode == "ledger":
            payload["ledger_id"] = "example.discovery.0"
        elif mode == "identity":
            payload["city_id"] = "other_city"
        else:
            payload["plan_start_at"] = _text(BASE + timedelta(minutes=3))
        lineage[position] = _resign(payload, "plan_manifest_body_sha256")
    object.__setattr__(third, "_lineage_plan_manifest_bytes", tuple(lineage))
    with pytest.raises(plan_v02.FH1CadencePlanV02Error):
        _ = third.manifest


@pytest.mark.parametrize(
    "attribute",
    [
        "manifest",
        "planned_slots_jsonl_bytes",
        "expected_requested_window_file_bytes",
        "semantic_artifact_file_bytes",
        "suspension_reason_artifact_file_bytes",
        "ledger_id_lineage",
        "lineage_plan_manifest_file_bytes",
        "planned_slots",
    ],
)
def test_every_public_bundle_property_rejects_surrogate_tamper(attribute: str) -> None:
    bundle = _build_v02()
    object.__setattr__(bundle, "_surrogate_v01_bundle", object())
    with pytest.raises(plan_v02.FH1CadencePlanV02Error):
        getattr(bundle, attribute)


@pytest.mark.parametrize("tamper", ["provenance", "manifest", "lineage"])
def test_every_public_bundle_property_rejects_original_storage_tamper(
    tamper: str,
) -> None:
    bundle = _build_v02()
    if tamper == "provenance":
        object.__setattr__(bundle, "_provenance", object())
    elif tamper == "manifest":
        attacked = object.__new__(plan_v02.FH1CadencePlanManifestV02)
        object.__setattr__(attacked, "_canonical_bytes", b"{}\n")
        object.__setattr__(attacked, "_provenance", plan_v02._MANIFEST_PROVENANCE)
        object.__setattr__(bundle, "_manifest", attacked)
    else:
        object.__setattr__(bundle, "_lineage_plan_manifest_bytes", (b"{}\n",))
    for attribute in (
        "manifest",
        "planned_slots_jsonl_bytes",
        "expected_requested_window_file_bytes",
        "semantic_artifact_file_bytes",
        "suspension_reason_artifact_file_bytes",
        "ledger_id_lineage",
        "lineage_plan_manifest_file_bytes",
        "planned_slots",
    ):
        with pytest.raises(plan_v02.FH1CadencePlanV02Error):
            getattr(bundle, attribute)


def test_factory_objects_are_exact_immutable_and_forgery_revalidated() -> None:
    with pytest.raises(TypeError, match="factory-issued only"):
        plan_v02.FH1CadencePlanManifestV02()
    with pytest.raises(TypeError, match="factory-issued only"):
        plan_v02.FH1CadencePlanBundleV02()
    bundle = _build_v02()
    with pytest.raises(AttributeError):
        bundle.extra = True  # type: ignore[attr-defined]
    forged = object.__new__(plan_v02.FH1CadencePlanManifestV02)
    object.__setattr__(forged, "_canonical_bytes", bundle.manifest.canonical_json_bytes())
    object.__setattr__(forged, "_provenance", object())
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="factory-issued"):
        _ = forged.canonical_file_sha256


def test_manifest_and_bundle_subclasses_are_rejected() -> None:
    class ManifestSubclass(plan_v02.FH1CadencePlanManifestV02):
        pass

    class BundleSubclass(plan_v02.FH1CadencePlanBundleV02):
        pass

    bundle = _build_v02()
    manifest_child = object.__new__(ManifestSubclass)
    object.__setattr__(manifest_child, "_canonical_bytes", bundle.manifest.canonical_json_bytes())
    object.__setattr__(manifest_child, "_provenance", plan_v02._MANIFEST_PROVENANCE)
    with pytest.raises(TypeError):
        plan_v02._manifest_payload(manifest_child)
    bundle_child = object.__new__(BundleSubclass)
    with pytest.raises(TypeError):
        plan_v02._bundle_parts(bundle_child)


def test_v02_original_lineage_epoch_and_byte_caps_are_independent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _build_v02()
    monkeypatch.setattr(plan_v02, "MAX_CADENCE_PLAN_LINEAGE_EPOCHS", 1)
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="epoch cap"):
        _build_v02(1, previous_plan=first)

    monkeypatch.setattr(plan_v02, "MAX_CADENCE_PLAN_LINEAGE_EPOCHS", 1_000)
    total = sum(len(raw) for raw in first.lineage_plan_manifest_file_bytes)
    monkeypatch.setattr(plan_v02, "MAX_CADENCE_PLAN_LINEAGE_MANIFEST_BYTES", total)
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="byte cap"):
        _build_v02(1, previous_plan=first)


def test_surrogate_v01_lineage_cap_is_revalidated_independently(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle = _build_v02()
    assert len(bundle.lineage_plan_manifest_file_bytes) == 1
    monkeypatch.setattr(plan_v01, "MAX_CADENCE_PLAN_LINEAGE_EPOCHS", 0)
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="surrogate"):
        _ = bundle.manifest


def test_validation_rejects_semantic_and_slot_mutation() -> None:
    bundle = _build_v02()
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="shared"):
        _validate_v02(
            bundle,
            semantic_overrides={"query_sha256": _artifact("other-query")},
        )
    attacked_slots = bundle.planned_slots_jsonl_bytes.replace(b"slot.0.0", b"slot.X.0")
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="shared"):
        _validate_v02(bundle, slots_raw=attacked_slots)


@pytest.mark.parametrize("nonempty", [False, True])
def test_cut_bridge_accepts_original_v02_complete_file_digest(nonempty: bool) -> None:
    bundle = _build_v02()
    cut = _nonempty_cut(bundle) if nonempty else _zero_cut(bundle)
    assert plan_v02.validate_fh1_cadence_plan_corpus_cut_bridge_v02(bundle, cut) is cut


@pytest.mark.parametrize("wrong_digest", ["body", "surrogate"])
def test_cut_bridge_rejects_body_and_surrogate_digest_domains(
    wrong_digest: str,
) -> None:
    bundle = _build_v02()
    digest = (
        bundle.manifest.plan_manifest_body_sha256
        if wrong_digest == "body"
        else _surrogate(bundle).manifest.canonical_file_sha256
    )
    cut = _zero_cut(bundle, plan_digest=digest)
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="complete original"):
        plan_v02.validate_fh1_cadence_plan_corpus_cut_bridge_v02(bundle, cut)


def test_cut_bridge_rejects_identity_drift_and_v01_plan_type() -> None:
    bundle = _build_v02()
    wrong = _zero_cut(bundle, city_id="other_city")
    with pytest.raises(plan_v02.FH1CadencePlanV02Error, match="city_id"):
        plan_v02.validate_fh1_cadence_plan_corpus_cut_bridge_v02(bundle, wrong)
    with pytest.raises(TypeError):
        plan_v02.validate_fh1_cadence_plan_corpus_cut_bridge_v02(
            _surrogate(bundle),
            _zero_cut(bundle),  # type: ignore[arg-type]
        )


def test_deadline_boundary_is_exact_to_one_microsecond() -> None:
    bundle = _build_v02()
    final_deadline = BASE + timedelta(minutes=1, seconds=40)
    assert plan_v02.fh1_cadence_corpus_cut_reaches_final_deadline_v02(
        bundle, _zero_cut(bundle, cut_at=final_deadline)
    )
    assert not plan_v02.fh1_cadence_corpus_cut_reaches_final_deadline_v02(
        bundle, _zero_cut(bundle, cut_at=final_deadline - timedelta(microseconds=1))
    )


def test_v01_plan_and_artifact_index_golden_path_remains_byte_deterministic() -> None:
    first = _build_v01()
    second = _build_v01()
    assert first.manifest.canonical_json_bytes() == second.manifest.canonical_json_bytes()
    assert first.planned_slots_jsonl_bytes == second.planned_slots_jsonl_bytes
    payload = json.loads(first.manifest.canonical_json_bytes())
    cut = cut_v01.build_discovery_poll_corpus_cut_v01(
        (),
        plan_id=payload["plan_id"],
        plan_manifest_file_sha256=first.manifest.canonical_file_sha256,
        ledger_id=payload["ledger_id"],
        source_id=payload["source_id"],
        city_id=payload["city_id"],
        source_registration_sha256=payload["source_registration_sha256"],
        query_sha256=payload["query_sha256"],
        poll_interval_sha256=payload["poll_interval_sha256"],
        corpus_cut_at=_text(BASE + timedelta(hours=1)),
    )
    first_index = index_v01.build_fh1_cadence_artifact_index_v01(first, cut, (), ())
    second_index = index_v01.build_fh1_cadence_artifact_index_v01(second, cut, (), ())
    assert first_index.canonical_jsonl_bytes() == second_index.canonical_jsonl_bytes()
    assert first_index.record_count == 2


def test_direct_v01_artifact_index_api_still_rejects_v02_plan() -> None:
    bundle = _build_v02()
    with pytest.raises(TypeError):
        index_v01.build_fh1_cadence_artifact_index_v01(
            bundle,
            _zero_cut(bundle),
            (),
            (),  # type: ignore[arg-type]
        )
