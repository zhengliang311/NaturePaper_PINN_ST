from __future__ import annotations

import copy
import hashlib
import json
from datetime import timedelta

import pytest

from cascade_pinn.evaluation import fh1_cadence_artifact_index_v01 as index_v01
from cascade_pinn.evaluation import fh1_cadence_artifact_index_v02_bridge as index_bridge_v02
from cascade_pinn.evaluation import fh1_cadence_reconciliation_manifest_v02 as manifest_v02
from cascade_pinn.evaluation import fh1_cadence_slot_outcome_v02 as outcome_v02
from cascade_pinn.evaluation import fh1_discovery_poll_ledger as receipt_v01
from tests.evaluation import test_fh1_cadence_artifact_index_v02_bridge as fixture_v02
from tests.evaluation import test_fh1_cadence_slot_outcome_v02 as outcome_fixture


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


def _identity_digest(payload: dict[str, object]) -> str:
    preimage = {
        "schema_version": "FH1-CADENCE-RECONCILIATION-ID-v0.2",
        "plan_manifest_file_sha256": payload["plan_manifest_file_sha256"],
        "receipt_corpus_cut_manifest_file_sha256": payload[
            "receipt_corpus_cut_manifest_file_sha256"
        ],
        "artifact_index_jsonl_sha256": payload["artifact_index_jsonl_sha256"],
        "anchor_validation_policy_sha256": payload["anchor_validation_policy_sha256"],
        "plan_anchor_validation_report_file_sha256": payload[
            "plan_anchor_validation_report_file_sha256"
        ],
        "corpus_cut_anchor_validation_report_file_sha256": payload[
            "corpus_cut_anchor_validation_report_file_sha256"
        ],
    }
    return hashlib.sha256(_canonical(preimage)).hexdigest()


def _resign_manifest(
    payload: dict[str, object],
    *,
    recompute_identity: bool = False,
) -> bytes:
    if recompute_identity:
        payload["reconciliation_id"] = _identity_digest(payload)
    body = dict(payload)
    body.pop("reconciliation_manifest_body_sha256", None)
    payload["reconciliation_manifest_body_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(payload)


def _codec_resident_bytes(raw: bytes) -> int:
    return 2 * len(raw) + max(len(line) for line in raw.splitlines(keepends=True))


def _nonempty_evidence() -> tuple[object, object, object, object, bytes]:
    plan, cut, segments, mappings = fixture_v02._fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan,
        cut,
        segments,
        mappings,
    ).canonical_jsonl_bytes()
    return plan, cut, segments, mappings, index_raw


def _build(
    evidence: tuple[object, object, object, object, bytes],
    **kwargs: object,
) -> manifest_v02.FH1CadenceReconciliationBundleV02:
    plan, cut, segments, mappings, index_raw = evidence
    return manifest_v02.build_fh1_cadence_reconciliation_manifest_v02(
        plan,
        cut,
        index_raw,
        segments,
        mappings,
        **kwargs,
    )


def _validate(
    bundle: manifest_v02.FH1CadenceReconciliationBundleV02,
    evidence: tuple[object, object, object, object, bytes],
    **kwargs: object,
) -> manifest_v02.FH1CadenceReconciliationBundleV02:
    plan, cut, segments, mappings, index_raw = evidence
    return manifest_v02.validate_fh1_cadence_reconciliation_manifest_v02(
        bundle.manifest.canonical_json_bytes(),
        bundle.outcomes_jsonl_bytes,
        plan=plan,
        corpus_cut=cut,
        artifact_index_jsonl_bytes=index_raw,
        segments=segments,
        receipt_artifacts=mappings,
        **kwargs,
    )


def _anchored_payload(
    bundle: manifest_v02.FH1CadenceReconciliationBundleV02,
    *,
    conformance: str,
) -> dict[str, object]:
    payload = copy.deepcopy(dict(bundle.manifest.fields))
    payload["plan_anchor_status"] = manifest_v02.VALIDATED_EXTERNAL_ANCHOR
    payload["corpus_cut_anchor_status"] = manifest_v02.VALIDATED_EXTERNAL_ANCHOR
    payload["plan_anchor_validation_report_file_sha256"] = "1" * 64
    payload["corpus_cut_anchor_validation_report_file_sha256"] = "2" * 64
    payload["cadence_conformance"] = conformance
    return payload


def test_golden_nonempty_build_has_exact_fields_bindings_and_replays() -> None:
    evidence = _nonempty_evidence()
    plan, cut, _segments, _mappings, index_raw = evidence
    bundle = _build(evidence)
    payload = dict(bundle.manifest.fields)
    outcome_raw = bundle.outcomes_jsonl_bytes
    outcome_lines = outcome_raw.splitlines(keepends=True)
    cut_payload = json.loads(cut.manifest.canonical_json_bytes())

    assert len(payload) == 42
    assert set(payload) == manifest_v02._MANIFEST_KEYS
    assert payload["schema_version"] == (
        manifest_v02.CADENCE_RECONCILIATION_MANIFEST_V02_SCHEMA_VERSION
    )
    assert payload["plan_manifest_file_sha256"] == plan.manifest.canonical_file_sha256
    assert payload["receipt_corpus_cut_manifest_file_sha256"] == (
        cut.manifest.canonical_file_sha256
    )
    assert payload["artifact_index_record_count"] == 2 + 2 * 2
    assert payload["artifact_index_jsonl_byte_count"] == len(index_raw)
    assert payload["artifact_index_jsonl_sha256"] == hashlib.sha256(index_raw).hexdigest()
    assert payload["outcomes_jsonl_byte_count"] == len(outcome_raw)
    assert payload["outcomes_jsonl_sha256"] == hashlib.sha256(outcome_raw).hexdigest()
    assert payload["first_outcome_file_sha256"] == hashlib.sha256(outcome_lines[0]).hexdigest()
    assert payload["tail_outcome_file_sha256"] == hashlib.sha256(outcome_lines[-1]).hexdigest()
    assert payload["plan_anchor_status"] == manifest_v02.NOT_SUPPLIED
    assert payload["corpus_cut_anchor_status"] == manifest_v02.NOT_SUPPLIED
    assert payload["plan_anchor_validation_report_file_sha256"] is None
    assert payload["corpus_cut_anchor_validation_report_file_sha256"] is None
    assert payload["cadence_conformance"] == manifest_v02.INCOMPLETE_EVIDENCE
    assert payload["evidence_ready_at"] == cut_payload["corpus_cut_at"]
    assert payload["reconciliation_id"] == _identity_digest(payload)
    validated = _validate(bundle, evidence)
    assert validated.manifest.canonical_json_bytes() == bundle.manifest.canonical_json_bytes()
    assert validated.outcomes_jsonl_bytes == outcome_raw


def test_empty_cut_retains_slot_counts_and_exact_zero_receipt_aggregates() -> None:
    plan, cut = fixture_v02._empty_fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan,
        cut,
        (),
        (),
    ).canonical_jsonl_bytes()
    bundle = _build((plan, cut, (), (), index_raw))
    payload = dict(bundle.manifest.fields)

    assert payload["segment_count"] == 0
    assert payload["receipt_count"] == 0
    assert payload["first_segment_manifest_file_sha256"] is None
    assert payload["tail_segment_manifest_file_sha256"] is None
    assert payload["first_global_receipt_position"] is None
    assert payload["last_global_receipt_position"] is None
    assert payload["artifact_index_record_count"] == payload["slot_outcome_count"]
    assert payload["slot_outcome_counts"][outcome_v02.NO_RECORDED_ATTEMPT] == 2
    assert sum(payload["receipt_status_counts"].values()) == 0
    assert sum(payload["timing_counts"]["start"].values()) == 0
    assert sum(payload["timing_counts"]["completion"].values()) == 0
    assert payload["retry_edge_count"] == 0
    assert set(payload["window_relation_counts"]) == set(
        outcome_v02.FH1_CADENCE_WINDOW_RELATION_ASSESSMENTS_V02
    )
    assert sum(payload["window_relation_counts"].values()) == 2


def test_all_five_slot_outcomes_remain_visible_under_incomplete_precedence() -> None:
    slots = outcome_fixture._slots(5, suspended=frozenset({3, 4}))
    receipts = (
        {
            "slot_index": 0,
            "window_start": outcome_fixture.BASE - timedelta(minutes=1),
            "window_end": outcome_fixture.BASE,
            "started_at": outcome_fixture.BASE,
        },
        {
            "slot_index": 2,
            "window_start": outcome_fixture.BASE + timedelta(minutes=1),
            "window_end": outcome_fixture.BASE + timedelta(minutes=2),
            "started_at": outcome_fixture.BASE + timedelta(minutes=2),
        },
        {
            "slot_index": 2,
            "window_start": outcome_fixture.BASE + timedelta(minutes=1),
            "window_end": outcome_fixture.BASE + timedelta(minutes=2),
            "started_at": outcome_fixture.BASE + timedelta(minutes=2, seconds=1),
        },
        {
            "slot_index": 4,
            "window_start": outcome_fixture.BASE + timedelta(minutes=3),
            "window_end": outcome_fixture.BASE + timedelta(minutes=4),
            "started_at": outcome_fixture.BASE + timedelta(minutes=4),
        },
    )
    evidence = outcome_fixture._evidence(slots, receipts)
    bundle = _build(evidence)
    payload = dict(bundle.manifest.fields)

    assert payload["cadence_conformance"] == manifest_v02.INCOMPLETE_EVIDENCE
    assert payload["slot_outcome_counts"] == {
        state: 1 for state in outcome_v02.FH1_CADENCE_SLOT_OUTCOME_STATES_V02
    }
    assert (
        payload["window_relation_counts"][outcome_v02.NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION]
        == 1
    )
    assert (
        payload["window_relation_counts"][outcome_v02.NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION]
        == 1
    )


def test_all_eight_statuses_timing_keys_and_retry_edges_are_mechanical() -> None:
    receipts = tuple(
        {
            "slot_index": 0,
            "window_start": outcome_fixture.BASE - timedelta(minutes=1),
            "window_end": outcome_fixture.BASE,
            "started_at": outcome_fixture.BASE + timedelta(seconds=position * 5),
            "status": status,
        }
        for position, status in enumerate(receipt_v01.DiscoveryPollStatus)
    )
    bundle = _build(outcome_fixture._evidence(outcome_fixture._slots(1), receipts))
    payload = dict(bundle.manifest.fields)

    assert payload["receipt_status_counts"] == {
        status.value: 1 for status in receipt_v01.DiscoveryPollStatus
    }
    assert set(payload["timing_counts"]["start"]) == {"EARLY", "ON_TIME", "LATE"}
    assert set(payload["timing_counts"]["completion"]) == {"ON_TIME", "LATE"}
    assert sum(payload["timing_counts"]["start"].values()) == 8
    assert sum(payload["timing_counts"]["completion"].values()) == 8
    assert set(payload["slot_outcome_counts"]) == set(
        outcome_v02.FH1_CADENCE_SLOT_OUTCOME_STATES_V02
    )
    assert set(payload["window_relation_counts"]) == set(
        outcome_v02.FH1_CADENCE_WINDOW_RELATION_ASSESSMENTS_V02
    )

    retry_receipt = (
        {
            "slot_index": 0,
            "window_start": outcome_fixture.BASE - timedelta(minutes=1),
            "window_end": outcome_fixture.BASE,
            "started_at": outcome_fixture.BASE,
            "status": receipt_v01.DiscoveryPollStatus.TRUNCATED,
            "retry": True,
        },
    )
    retry_bundle = _build(outcome_fixture._evidence(outcome_fixture._slots(1), retry_receipt))
    assert retry_bundle.manifest.fields["retry_edge_count"] == 1


@pytest.mark.parametrize(
    "raw",
    [
        b"{}",
        b"{}\r\n",
        b' {"x":1}\n',
        b'{"x":NaN}\n',
        b'{"x":1,"x":1}\n',
    ],
)
def test_loader_rejects_noncanonical_or_malformed_objects(raw: bytes) -> None:
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(raw)


def test_loader_rejects_schema_exact_type_and_oversize_before_decode() -> None:
    bundle = _build(_nonempty_evidence())
    payload = dict(bundle.manifest.fields)
    payload["schema_version"] = "FH1-CADENCE-RECONCILIATION-MANIFEST-v0.1"
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error, match="version"):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(_resign_manifest(payload))
    with pytest.raises(TypeError, match="exact type bytes"):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(bytearray(b"{}\n"))
    oversized = b"{" + b" " * manifest_v02.MAX_CADENCE_RECONCILIATION_MANIFEST_V02_BYTES
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error, match="bounded"):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(oversized)


@pytest.mark.parametrize("attack", ["aggregate", "identity", "endpoint", "conformance"])
def test_loader_rejects_resigned_self_contained_contradictions(attack: str) -> None:
    bundle = _build(_nonempty_evidence())
    payload = copy.deepcopy(dict(bundle.manifest.fields))
    if attack == "aggregate":
        payload["slot_outcome_counts"][outcome_v02.ONE_RECORDED_ATTEMPT] -= 1
    elif attack == "identity":
        payload["reconciliation_id"] = "0" * 64
    elif attack == "endpoint":
        payload["last_global_receipt_position"] += 1
    else:
        payload["cadence_conformance"] = manifest_v02.NONCONFORMING
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(_resign_manifest(payload))


def test_loader_accepts_future_anchor_syntax_but_enforces_status_digest_precedence() -> None:
    bundle = _build(_nonempty_evidence())
    payload = _anchored_payload(bundle, conformance=manifest_v02.NONCONFORMING)
    future_raw = _resign_manifest(payload, recompute_identity=True)
    loaded = manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(future_raw)
    assert loaded.cadence_conformance == manifest_v02.NONCONFORMING

    attacked = copy.deepcopy(payload)
    attacked["plan_anchor_validation_report_file_sha256"] = None
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error, match="disagree"):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(
            _resign_manifest(attacked, recompute_identity=True)
        )

    hidden_deviation = copy.deepcopy(payload)
    hidden_deviation["cadence_conformance"] = manifest_v02.CONFORMING
    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="visible cadence deviation",
    ):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(
            _resign_manifest(hidden_deviation, recompute_identity=True)
        )


@pytest.mark.parametrize(
    "attack",
    (
        "no_attempt_exact",
        "current_suspension_exact",
        "previous_suspension_bound",
        "missing_adjacent_bound",
        "multiple_window_bound",
        "genesis_upper_bound",
        "genesis_required",
    ),
)
def test_loader_rejects_resigned_joint_slot_window_count_contradictions(attack: str) -> None:
    payload = copy.deepcopy(dict(_build(_nonempty_evidence()).manifest.fields))
    window_counts = payload["window_relation_counts"]
    assert type(window_counts) is dict
    contiguous = outcome_v02.AS_PLANNED_CONTIGUOUS
    if attack == "no_attempt_exact":
        window_counts[contiguous] -= 1
        window_counts[manifest_v02.temporal_v02.NOT_EVALUABLE_NO_ATTEMPT] += 1
    elif attack == "current_suspension_exact":
        window_counts[contiguous] -= 1
        window_counts[outcome_v02.NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION] += 1
    elif attack == "previous_suspension_bound":
        window_counts[contiguous] -= 1
        window_counts[outcome_v02.NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION] += 1
    elif attack == "missing_adjacent_bound":
        window_counts[contiguous] -= 1
        window_counts[manifest_v02.temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT] += 1
    elif attack == "multiple_window_bound":
        window_counts[contiguous] -= 1
        window_counts[manifest_v02.temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS] += 1
    elif attack == "genesis_upper_bound":
        window_counts[contiguous] -= 1
        window_counts[outcome_v02.GENESIS_WINDOW_BOUNDARY_MISMATCH] += 1
    else:
        window_counts[outcome_v02.AS_PLANNED_GENESIS] -= 1
        window_counts[contiguous] += 1
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(_resign_manifest(payload))


def test_loader_rejects_receipts_exceeding_declared_segment_capacity() -> None:
    payload = copy.deepcopy(dict(_build(_nonempty_evidence()).manifest.fields))
    receipt_count = manifest_v02.receipt_v01.MAX_POLL_RECEIPTS_PER_SEGMENT + 1
    slot_count = receipt_count // index_v01.MAX_RETAINED_RECEIPTS_PER_SLOT + 1
    payload["receipt_count"] = receipt_count
    payload["last_global_receipt_position"] = receipt_count - 1
    payload["slot_outcome_count"] = slot_count
    payload["artifact_index_record_count"] = slot_count + 2 * receipt_count
    payload["artifact_index_jsonl_byte_count"] = 3 * payload["artifact_index_record_count"]
    payload["outcomes_jsonl_byte_count"] = max(
        payload["outcomes_jsonl_byte_count"],
        3 * slot_count,
    )
    payload["slot_outcome_counts"] = {
        state: 0 for state in outcome_v02.FH1_CADENCE_SLOT_OUTCOME_STATES_V02
    }
    payload["slot_outcome_counts"][outcome_v02.MULTIPLE_RECORDED_ATTEMPTS] = slot_count
    payload["receipt_status_counts"] = {state.value: 0 for state in receipt_v01.DiscoveryPollStatus}
    payload["receipt_status_counts"][receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS.value] = (
        receipt_count
    )
    payload["timing_counts"] = {
        "start": {
            outcome_v02.EARLY: 0,
            outcome_v02.ON_TIME: receipt_count,
            outcome_v02.LATE: 0,
        },
        "completion": {
            outcome_v02.ON_TIME: receipt_count,
            outcome_v02.LATE: 0,
        },
    }
    payload["window_relation_counts"] = {
        state: 0 for state in outcome_v02.FH1_CADENCE_WINDOW_RELATION_ASSESSMENTS_V02
    }
    payload["window_relation_counts"][
        manifest_v02.temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
    ] = slot_count
    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="segment capacity",
    ):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(_resign_manifest(payload))


def test_loader_requires_genesis_for_same_window_multiple_attempts_at_slot_zero() -> None:
    receipts = tuple(
        {
            "slot_index": 0,
            "window_start": outcome_fixture.BASE - timedelta(minutes=1),
            "window_end": outcome_fixture.BASE,
            "started_at": outcome_fixture.BASE + timedelta(seconds=sequence),
        }
        for sequence in range(2)
    )
    bundle = _build(outcome_fixture._evidence(outcome_fixture._slots(1), receipts))
    payload = copy.deepcopy(dict(bundle.manifest.fields))
    assert payload["slot_outcome_counts"][outcome_v02.MULTIPLE_RECORDED_ATTEMPTS] == 1
    assert (
        payload["window_relation_counts"][
            manifest_v02.temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
        ]
        == 0
    )
    payload["window_relation_counts"][outcome_v02.AS_PLANNED_GENESIS] -= 1
    payload["window_relation_counts"][outcome_v02.AS_PLANNED_CONTIGUOUS] += 1
    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="no linear adjacent-slot realization",
    ):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(_resign_manifest(payload))


def test_loader_rejects_an_adjacent_unique_relation_without_two_unique_slots() -> None:
    plan, cut = fixture_v02._empty_fixture()
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan,
        cut,
        (),
        (),
    ).canonical_jsonl_bytes()
    payload = copy.deepcopy(dict(_build((plan, cut, (), (), index_raw)).manifest.fields))
    payload["slot_outcome_counts"][outcome_v02.NO_RECORDED_ATTEMPT] -= 1
    payload["slot_outcome_counts"][outcome_v02.ONE_RECORDED_ATTEMPT] += 1
    payload["receipt_count"] = 1
    payload["segment_count"] = 1
    payload["first_segment_manifest_file_sha256"] = "4" * 64
    payload["tail_segment_manifest_file_sha256"] = "4" * 64
    payload["first_global_receipt_position"] = 0
    payload["last_global_receipt_position"] = 0
    payload["artifact_index_record_count"] += 2
    payload["artifact_index_jsonl_byte_count"] = max(
        payload["artifact_index_jsonl_byte_count"],
        3 * payload["artifact_index_record_count"],
    )
    payload["receipt_status_counts"][receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS.value] = 1
    payload["timing_counts"]["start"][outcome_v02.ON_TIME] = 1
    payload["timing_counts"]["completion"][outcome_v02.ON_TIME] = 1
    payload["window_relation_counts"][manifest_v02.temporal_v02.NOT_EVALUABLE_NO_ATTEMPT] -= 1
    payload["window_relation_counts"][outcome_v02.AS_PLANNED_CONTIGUOUS] += 1
    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="no linear adjacent-slot realization",
    ):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(_resign_manifest(payload))


def test_validated_anchor_conformance_precedence_and_hidden_suspension_ambiguity() -> None:
    exact_receipts = tuple(
        {
            "slot_index": index,
            "window_start": outcome_fixture.BASE + timedelta(minutes=index - 1),
            "window_end": outcome_fixture.BASE + timedelta(minutes=index),
            "started_at": outcome_fixture.BASE + timedelta(minutes=index),
        }
        for index in range(2)
    )
    exact_bundle = _build(outcome_fixture._evidence(outcome_fixture._slots(2), exact_receipts))
    conforming = _anchored_payload(exact_bundle, conformance=manifest_v02.CONFORMING)
    manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(
        _resign_manifest(conforming, recompute_identity=True)
    )
    false_nonconforming = copy.deepcopy(conforming)
    false_nonconforming["cadence_conformance"] = manifest_v02.NONCONFORMING
    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="require conformance",
    ):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(
            _resign_manifest(false_nonconforming, recompute_identity=True)
        )

    hidden_receipt = (
        {
            "slot_index": 1,
            "window_start": outcome_fixture.BASE,
            "window_end": outcome_fixture.BASE + timedelta(minutes=1),
            "started_at": outcome_fixture.BASE + timedelta(minutes=1),
        },
    )
    hidden_bundle = _build(
        outcome_fixture._evidence(
            outcome_fixture._slots(2, suspended=frozenset({0})),
            hidden_receipt,
        )
    )
    assert (
        hidden_bundle.manifest.fields["window_relation_counts"][
            outcome_v02.NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION
        ]
        == 1
    )
    for state in (manifest_v02.CONFORMING, manifest_v02.NONCONFORMING):
        ambiguous = _anchored_payload(hidden_bundle, conformance=state)
        loaded = manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(
            _resign_manifest(ambiguous, recompute_identity=True)
        )
        assert loaded.cadence_conformance == state


@pytest.mark.parametrize("attack", ["receipt_multiplicity", "retry_cap", "index_bytes"])
def test_loader_rejects_impossible_count_and_byte_combinations(attack: str) -> None:
    payload = copy.deepcopy(dict(_build(_nonempty_evidence()).manifest.fields))
    if attack == "receipt_multiplicity":
        payload["slot_outcome_counts"] = {
            state: 0 for state in outcome_v02.FH1_CADENCE_SLOT_OUTCOME_STATES_V02
        }
        payload["slot_outcome_counts"][outcome_v02.NO_RECORDED_ATTEMPT] = payload[
            "slot_outcome_count"
        ]
    elif attack == "retry_cap":
        payload["retry_edge_count"] = (
            payload["receipt_count"] * manifest_v02.transport_v01.MAX_RETRIES_PER_ATTEMPT + 1
        )
    else:
        payload["artifact_index_jsonl_byte_count"] = 3 * payload["artifact_index_record_count"] - 1
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error):
        manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(_resign_manifest(payload))


def test_factory_bundle_and_sealed_storage_are_revalidated() -> None:
    with pytest.raises(TypeError, match="factory-issued"):
        manifest_v02.FH1CadenceReconciliationManifestV02()
    with pytest.raises(TypeError, match="factory-issued"):
        manifest_v02.FH1CadenceReconciliationBundleV02()
    bundle = _build(_nonempty_evidence())
    with pytest.raises(AttributeError, match="immutable"):
        bundle.manifest._canonical_bytes = b"tamper"  # type: ignore[misc]

    manifest = manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(
        bundle.manifest.canonical_json_bytes()
    )
    object.__setattr__(manifest, "_provenance", object())
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error, match="factory"):
        manifest.canonical_json_bytes()

    object.__setattr__(bundle, "_provenance", object())
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error, match="factory"):
        _ = bundle.manifest


@pytest.mark.parametrize(
    "attack",
    ("plan_redundancy", "cut_redundancy", "evidence_ready_at"),
)
def test_bundle_rejects_separately_valid_manifest_storage_replacement(attack: str) -> None:
    bundle = _build(_nonempty_evidence())
    payload = copy.deepcopy(dict(bundle.manifest.fields))
    if attack == "plan_redundancy":
        payload["slots_jsonl_sha256"] = "a" * 64
    elif attack == "cut_redundancy":
        payload["first_segment_manifest_file_sha256"] = "b" * 64
        payload["tail_segment_manifest_file_sha256"] = "b" * 64
    else:
        payload["evidence_ready_at"] = "2026-09-02T01:00:00.000001Z"
    replacement = manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(
        _resign_manifest(payload)
    )
    object.__setattr__(bundle, "_manifest", replacement)

    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="sealed issuance bytes",
    ):
        _ = bundle.manifest
    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="sealed issuance bytes",
    ):
        _ = bundle.outcome_corpus
    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="sealed issuance bytes",
    ):
        _ = bundle.outcomes_jsonl_bytes


def test_bundle_rejects_separately_valid_outcome_storage_replacement() -> None:
    bundle = _build(_nonempty_evidence())
    empty_plan, empty_cut = fixture_v02._empty_fixture()
    empty_index = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        empty_plan,
        empty_cut,
        (),
        (),
    ).canonical_jsonl_bytes()
    replacement = _build((empty_plan, empty_cut, (), (), empty_index)).outcome_corpus
    object.__setattr__(bundle, "_outcome_corpus", replacement)

    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="sealed issuance bytes",
    ):
        _ = bundle.manifest
    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="sealed issuance bytes",
    ):
        _ = bundle.outcome_corpus
    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="sealed issuance bytes",
    ):
        _ = bundle.outcomes_jsonl_bytes


def test_build_rejects_anchor_inputs_v01_plan_and_free_caller_fields() -> None:
    evidence = _nonempty_evidence()
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error, match="unsupported"):
        _build(evidence, plan_anchor_validation_report=b"report")
    v01_plan = fixture_v02._build_plan_v01()
    _plan, cut, segments, mappings, index_raw = evidence
    with pytest.raises(TypeError, match="FH1CadencePlanBundleV02"):
        manifest_v02.build_fh1_cadence_reconciliation_manifest_v02(
            v01_plan,
            cut,
            index_raw,
            segments,
            mappings,
        )
    with pytest.raises(TypeError, match="unexpected keyword"):
        manifest_v02.build_fh1_cadence_reconciliation_manifest_v02(
            *evidence[:2],
            evidence[4],
            evidence[2],
            evidence[3],
            reconciliation_id="0" * 64,  # type: ignore[call-arg]
        )


def test_mapping_permutation_reproduces_identical_outcomes_and_manifest() -> None:
    evidence = _nonempty_evidence()
    baseline = _build(evidence)
    plan, cut, segments, mappings, index_raw = evidence
    permuted = _build((plan, cut, segments, tuple(reversed(mappings)), index_raw))
    assert permuted.outcomes_jsonl_bytes == baseline.outcomes_jsonl_bytes
    assert permuted.manifest.canonical_json_bytes() == baseline.manifest.canonical_json_bytes()


def test_validate_distinguishes_structural_load_from_complete_mechanical_replay() -> None:
    evidence = _nonempty_evidence()
    bundle = _build(evidence)
    payload = copy.deepcopy(dict(bundle.manifest.fields))
    payload["receipt_status_counts"][receipt_v01.DiscoveryPollStatus.SUCCESS_ROWS.value] -= 1
    payload["receipt_status_counts"][receipt_v01.DiscoveryPollStatus.OUTAGE.value] += 1
    attacked_manifest = _resign_manifest(payload)
    manifest_v02.load_fh1_cadence_reconciliation_manifest_v02(attacked_manifest)
    plan, cut, segments, mappings, index_raw = evidence
    with pytest.raises(
        manifest_v02.FH1CadenceReconciliationManifestV02Error,
        match="complete mechanical replay",
    ):
        manifest_v02.validate_fh1_cadence_reconciliation_manifest_v02(
            attacked_manifest,
            bundle.outcomes_jsonl_bytes,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
        )


def test_validate_rejects_outcome_manifest_and_evidence_tampering() -> None:
    evidence = _nonempty_evidence()
    bundle = _build(evidence)
    plan, cut, segments, mappings, index_raw = evidence
    lines = bundle.outcomes_jsonl_bytes.splitlines(keepends=True)
    outcome_payload = json.loads(lines[1])
    outcome_payload["slot_id"] = "slot.changed"
    attacked_outcomes = lines[0] + outcome_fixture._resign_outcome(outcome_payload)
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error):
        manifest_v02.validate_fh1_cadence_reconciliation_manifest_v02(
            bundle.manifest.canonical_json_bytes(),
            attacked_outcomes,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
        )

    manifest_payload = copy.deepcopy(dict(bundle.manifest.fields))
    manifest_payload["outcomes_jsonl_sha256"] = "3" * 64
    attacked_manifest = _resign_manifest(manifest_payload)
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error):
        manifest_v02.validate_fh1_cadence_reconciliation_manifest_v02(
            attacked_manifest,
            bundle.outcomes_jsonl_bytes,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
        )

    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error):
        manifest_v02.validate_fh1_cadence_reconciliation_manifest_v02(
            bundle.manifest.canonical_json_bytes(),
            bundle.outcomes_jsonl_bytes,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw[:-1] + b"x",
            segments=segments,
            receipt_artifacts=mappings,
        )


def test_valid_evidence_storage_swap_during_outcome_replay_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence = _nonempty_evidence()
    plan, _cut, _segments, _mappings, _index_raw = evidence
    alternate_plan = outcome_fixture._build_plan(outcome_fixture._slots(3))
    original = outcome_v02.build_fh1_cadence_slot_outcomes_v02

    def swap_after_replay(*args: object, **kwargs: object) -> object:
        result = original(*args, **kwargs)
        for field in (
            "_manifest",
            "_lineage_plan_manifest_bytes",
            "_surrogate_v01_bundle",
            "_provenance",
        ):
            object.__setattr__(plan, field, getattr(alternate_plan, field))
        return result

    monkeypatch.setattr(outcome_v02, "build_fh1_cadence_slot_outcomes_v02", swap_after_replay)
    with pytest.raises(manifest_v02.FH1CadenceReconciliationManifestV02Error, match="changed"):
        _build(evidence)


def test_outcome_resource_boundaries_and_exceptions_remain_resource_conditions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    evidence = _nonempty_evidence()
    baseline = _build(evidence)
    raw = baseline.outcomes_jsonl_bytes
    build_required = _codec_resident_bytes(raw)
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02StreamingRequired) as build_exc:
        _build(evidence, outcome_in_memory_budget_bytes=build_required - 1)
    assert build_exc.value.required_bytes == build_required
    assert (
        _build(evidence, outcome_in_memory_budget_bytes=build_required).outcomes_jsonl_bytes == raw
    )

    validation_required = len(raw) + build_required
    with pytest.raises(outcome_v02.FH1CadenceSlotOutcomeV02StreamingRequired) as validate_exc:
        _validate(
            baseline,
            evidence,
            outcome_in_memory_budget_bytes=validation_required - 1,
        )
    assert validate_exc.value.required_bytes == validation_required
    assert (
        _validate(
            baseline,
            evidence,
            outcome_in_memory_budget_bytes=validation_required,
        ).outcomes_jsonl_bytes
        == raw
    )

    with pytest.raises(index_v01.FH1CadenceArtifactIndexStreamingRequired) as index_exc:
        _build(evidence, artifact_index_in_memory_budget_bytes=1)
    assert type(index_exc.value) is index_v01.FH1CadenceArtifactIndexStreamingRequired

    def exhaust(*_args: object, **_kwargs: object) -> object:
        raise MemoryError("synthetic reconciliation outcome exhaustion")

    monkeypatch.setattr(outcome_v02, "build_fh1_cadence_slot_outcomes_v02", exhaust)
    with pytest.raises(MemoryError, match="synthetic reconciliation outcome exhaustion"):
        _build(evidence)
