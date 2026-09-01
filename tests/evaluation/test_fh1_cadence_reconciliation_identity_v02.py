from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping

import pytest

from cascade_pinn.evaluation import fh1_cadence_artifact_index_v01 as index_v01
from cascade_pinn.evaluation import fh1_cadence_artifact_index_v02_bridge as index_bridge_v02
from cascade_pinn.evaluation import fh1_cadence_plan_v02 as plan_v02
from cascade_pinn.evaluation import fh1_cadence_reconciliation_identity_v02 as identity_v02
from cascade_pinn.evaluation import fh1_discovery_poll_segment_chain_v03 as segment_v03
from tests.evaluation import test_fh1_cadence_artifact_index_v02_bridge as fixture_v02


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


def _flip_digest(value: str) -> str:
    return ("0" if value[0] != "0" else "1") + value[1:]


def _fixture(
    *, empty: bool = False
) -> tuple[object, object, tuple[tuple[bytes, object], ...], object, bytes]:
    if empty:
        plan, cut = fixture_v02._empty_fixture()
        segments: tuple[tuple[bytes, object], ...] = ()
        mappings: object = ()
    else:
        plan, cut, segments, mappings = fixture_v02._fixture()
    index = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    )
    return plan, cut, segments, mappings, index.canonical_jsonl_bytes()


def _derive(
    *, empty: bool = False
) -> tuple[
    identity_v02.FH1CadenceReconciliationIdentityV02,
    object,
    object,
    tuple[tuple[bytes, object], ...],
    object,
    bytes,
]:
    plan, cut, segments, mappings, index_raw = _fixture(empty=empty)
    identity = identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
        plan, cut, index_raw, segments, mappings
    )
    return identity, plan, cut, segments, mappings, index_raw


def test_nonempty_derivation_has_exact_preimage_hash_and_factory_semantics() -> None:
    identity, plan, cut, segments, mappings, index_raw = _derive()
    raw = identity.canonical_preimage_bytes()
    payload = json.loads(raw)
    assert set(payload) == identity_v02._PREIMAGE_KEYS
    assert payload == {
        "schema_version": identity_v02.CADENCE_RECONCILIATION_ID_V02_SCHEMA_VERSION,
        "plan_manifest_file_sha256": plan.manifest.canonical_file_sha256,
        "receipt_corpus_cut_manifest_file_sha256": (cut.manifest.canonical_file_sha256),
        "artifact_index_jsonl_sha256": hashlib.sha256(index_raw).hexdigest(),
        "anchor_validation_policy_sha256": json.loads(plan.manifest.canonical_json_bytes())[
            "anchor_validation_policy_sha256"
        ],
        "plan_anchor_validation_report_file_sha256": None,
        "corpus_cut_anchor_validation_report_file_sha256": None,
    }
    assert identity.reconciliation_id == hashlib.sha256(raw).hexdigest()
    assert isinstance(identity.bindings, Mapping)
    assert dict(identity.bindings) == payload
    with pytest.raises(TypeError):
        identity.bindings["schema_version"] = "tamper"  # type: ignore[index]
    with pytest.raises(AttributeError, match="immutable"):
        identity._canonical_bytes = b"tamper"  # type: ignore[misc]

    validated = identity_v02.validate_fh1_cadence_reconciliation_identity_v02(
        raw,
        plan=plan,
        corpus_cut=cut,
        artifact_index_jsonl_bytes=index_raw,
        segments=segments,
        receipt_artifacts=mappings,
    )
    assert validated.canonical_preimage_bytes() == raw
    assert validated.reconciliation_id == identity.reconciliation_id


def test_empty_cut_derivation_and_validation_are_exact() -> None:
    identity, plan, cut, segments, mappings, index_raw = _derive(empty=True)
    assert json.loads(cut.manifest.canonical_json_bytes())["receipt_count"] == 0
    assert (
        identity_v02.validate_fh1_cadence_reconciliation_identity_v02(
            identity.canonical_preimage_bytes(),
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
        ).reconciliation_id
        == identity.reconciliation_id
    )


@pytest.mark.parametrize(
    "attack",
    [
        "missing_lf",
        "extra_lf",
        "crlf",
        "bom",
        "duplicate",
        "nan",
        "unknown_key",
        "missing_key",
        "v01_marker",
        "uppercase_digest",
        "short_digest",
    ],
)
def test_loader_rejects_noncanonical_schema_and_digest_attacks(attack: str) -> None:
    raw = _derive()[0].canonical_preimage_bytes()
    payload = json.loads(raw)
    if attack == "missing_lf":
        attacked = raw[:-1]
    elif attack == "extra_lf":
        attacked = raw + b"\n"
    elif attack == "crlf":
        attacked = raw[:-1] + b"\r\n"
    elif attack == "bom":
        attacked = b"\xef\xbb\xbf" + raw
    elif attack == "duplicate":
        attacked = raw.replace(
            b'{"anchor_validation_policy_sha256":',
            b'{"schema_version":"x","anchor_validation_policy_sha256":',
        )
    elif attack == "nan":
        attacked = b'{"schema_version":NaN}\n'
    elif attack == "unknown_key":
        payload["unknown"] = None
        attacked = _canonical(payload)
    elif attack == "missing_key":
        del payload["artifact_index_jsonl_sha256"]
        attacked = _canonical(payload)
    elif attack == "v01_marker":
        payload["schema_version"] = "FH1-CADENCE-RECONCILIATION-ID-v0.1"
        attacked = _canonical(payload)
    elif attack == "uppercase_digest":
        payload["artifact_index_jsonl_sha256"] = payload["artifact_index_jsonl_sha256"].upper()
        attacked = _canonical(payload)
    else:
        payload["artifact_index_jsonl_sha256"] = "0" * 63
        attacked = _canonical(payload)
    with pytest.raises(identity_v02.FH1CadenceReconciliationIdentityV02Error):
        identity_v02.load_fh1_cadence_reconciliation_identity_v02(attacked)


@pytest.mark.parametrize(
    "field",
    [
        "plan_manifest_file_sha256",
        "receipt_corpus_cut_manifest_file_sha256",
        "artifact_index_jsonl_sha256",
        "anchor_validation_policy_sha256",
        "plan_anchor_validation_report_file_sha256",
        "corpus_cut_anchor_validation_report_file_sha256",
    ],
)
def test_each_binding_field_change_is_structural_but_fails_evidence_validation(
    field: str,
) -> None:
    identity, plan, cut, segments, mappings, index_raw = _derive()
    payload = json.loads(identity.canonical_preimage_bytes())
    value = payload[field]
    payload[field] = "0" * 64 if value is None else _flip_digest(value)
    attacked = _canonical(payload)
    loaded = identity_v02.load_fh1_cadence_reconciliation_identity_v02(attacked)
    assert loaded.reconciliation_id == hashlib.sha256(attacked).hexdigest()
    with pytest.raises(
        identity_v02.FH1CadenceReconciliationIdentityV02Error,
        match="mechanical derivation",
    ):
        identity_v02.validate_fh1_cadence_reconciliation_identity_v02(
            attacked,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
        )


@pytest.mark.parametrize("anchor_role", ["plan", "cut"])
def test_nonnull_anchor_report_inputs_fail_closed(anchor_role: str) -> None:
    identity, plan, cut, segments, mappings, index_raw = _derive()
    kwargs = {
        "plan_anchor_validation_report": (object() if anchor_role == "plan" else None),
        "corpus_cut_anchor_validation_report": (object() if anchor_role == "cut" else None),
    }
    with pytest.raises(
        identity_v02.FH1CadenceReconciliationIdentityV02Error,
        match="unsupported",
    ):
        identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
            plan,
            cut,
            index_raw,
            segments,
            mappings,
            **kwargs,
        )
    with pytest.raises(
        identity_v02.FH1CadenceReconciliationIdentityV02Error,
        match="unsupported",
    ):
        identity_v02.validate_fh1_cadence_reconciliation_identity_v02(
            identity.canonical_preimage_bytes(),
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
            **kwargs,
        )


@pytest.mark.parametrize("wrong_digest_kind", ["surrogate", "plan_body"])
def test_surrogate_or_plan_body_bound_cut_is_rejected(wrong_digest_kind: str) -> None:
    plan, _cut, segments, mappings, index_raw = _fixture()
    if wrong_digest_kind == "surrogate":
        wrong_digest = fixture_v02._build_plan_v01().manifest.canonical_file_sha256
    else:
        wrong_digest = plan.manifest.plan_manifest_body_sha256
    wrong_cut = fixture_v02._cut(plan, segments, plan_digest=wrong_digest)
    with pytest.raises(
        identity_v02.FH1CadenceReconciliationIdentityV02Error,
        match="evidence binding",
    ):
        identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
            plan, wrong_cut, index_raw, segments, mappings
        )


def test_v01_plan_and_canonical_index_artifact_digest_attack_are_rejected() -> None:
    plan, cut, segments, mappings, index_raw = _fixture()
    with pytest.raises(TypeError, match="FH1CadencePlanBundleV02"):
        identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
            fixture_v02._build_plan_v01(),  # type: ignore[arg-type]
            cut,
            index_raw,
            segments,
            mappings,
        )

    records = [json.loads(line) for line in index_raw.splitlines()]
    records[0]["artifact_file_sha256"] = json.loads(plan.planned_slots_jsonl_bytes.splitlines()[0])[
        "slot_body_sha256"
    ]
    attacked_index = b"".join(_canonical(record) for record in records)
    with pytest.raises(identity_v02.FH1CadenceReconciliationIdentityV02Error):
        identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
            plan, cut, attacked_index, segments, mappings
        )


@pytest.mark.parametrize("digest_domain", ["plan_body", "cut_body", "index_artifact_file"])
def test_identity_validation_rejects_body_and_foreign_file_digest_domains(
    digest_domain: str,
) -> None:
    identity, plan, cut, segments, mappings, index_raw = _derive()
    payload = json.loads(identity.canonical_preimage_bytes())
    if digest_domain == "plan_body":
        payload["plan_manifest_file_sha256"] = plan.manifest.plan_manifest_body_sha256
    elif digest_domain == "cut_body":
        payload["receipt_corpus_cut_manifest_file_sha256"] = (
            cut.manifest.corpus_cut_manifest_body_sha256
        )
    else:
        payload["artifact_index_jsonl_sha256"] = json.loads(index_raw.splitlines()[0])[
            "artifact_file_sha256"
        ]
    attacked = _canonical(payload)
    identity_v02.load_fh1_cadence_reconciliation_identity_v02(attacked)
    with pytest.raises(
        identity_v02.FH1CadenceReconciliationIdentityV02Error,
        match="mechanical derivation",
    ):
        identity_v02.validate_fh1_cadence_reconciliation_identity_v02(
            attacked,
            plan=plan,
            corpus_cut=cut,
            artifact_index_jsonl_bytes=index_raw,
            segments=segments,
            receipt_artifacts=mappings,
        )


def test_mapping_permutation_reproduces_identical_preimage_and_id() -> None:
    plan, cut, segments, mappings, index_raw = _fixture()
    forward = identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
        plan, cut, index_raw, segments, mappings
    )
    reverse = identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
        plan, cut, index_raw, segments, tuple(reversed(mappings))
    )
    assert reverse.canonical_preimage_bytes() == forward.canonical_preimage_bytes()
    assert reverse.reconciliation_id == forward.reconciliation_id


def test_factory_storage_provenance_exact_type_and_subclass_are_revalidated() -> None:
    with pytest.raises(TypeError, match="factory-issued"):
        identity_v02.FH1CadenceReconciliationIdentityV02()
    identity = _derive()[0]
    raw = identity.canonical_preimage_bytes()

    object.__setattr__(identity, "_canonical_bytes", raw[:-2] + b"x\n")
    with pytest.raises(identity_v02.FH1CadenceReconciliationIdentityV02Error):
        _ = identity.reconciliation_id

    identity = identity_v02.load_fh1_cadence_reconciliation_identity_v02(raw)
    object.__setattr__(identity, "_reconciliation_id", "0" * 64)
    with pytest.raises(
        identity_v02.FH1CadenceReconciliationIdentityV02Error,
        match="digest differs",
    ):
        identity.canonical_preimage_bytes()

    identity = identity_v02.load_fh1_cadence_reconciliation_identity_v02(raw)
    object.__setattr__(identity, "_provenance", object())
    with pytest.raises(
        identity_v02.FH1CadenceReconciliationIdentityV02Error,
        match="factory-issued",
    ):
        _ = identity.bindings

    class BytesSubclass(bytes):
        pass

    with pytest.raises(TypeError, match="exact type bytes"):
        identity_v02.load_fh1_cadence_reconciliation_identity_v02(BytesSubclass(raw))

    class IdentitySubclass(identity_v02.FH1CadenceReconciliationIdentityV02):
        pass

    forged = object.__new__(IdentitySubclass)
    with pytest.raises(TypeError, match="exact type"):
        identity_v02._identity_payload(forged)


def test_streaming_required_resource_condition_is_not_normalized() -> None:
    plan, cut, segments, mappings, index_raw = _fixture()
    with pytest.raises(index_v01.FH1CadenceArtifactIndexStreamingRequired) as exc_info:
        identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
            plan,
            cut,
            index_raw,
            segments,
            mappings,
            in_memory_budget_bytes=1,
        )
    assert type(exc_info.value) is index_v01.FH1CadenceArtifactIndexStreamingRequired


def test_memory_error_from_complete_bridge_replay_is_not_normalized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, cut, segments, mappings, index_raw = _fixture()

    def exhaust_memory(*args: object, **kwargs: object) -> object:
        raise MemoryError("synthetic bounded-replay exhaustion")

    monkeypatch.setattr(
        identity_v02.artifact_index_bridge_v02,
        "validate_fh1_cadence_artifact_index_v02_bridge",
        exhaust_memory,
    )
    with pytest.raises(MemoryError, match="synthetic bounded-replay exhaustion") as exc_info:
        identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
            plan, cut, index_raw, segments, mappings
        )
    assert type(exc_info.value) is MemoryError


@pytest.mark.parametrize("attack", ["segment", "actual_window", "transport"])
def test_identity_derivation_rejects_direct_receipt_evidence_tamper(attack: str) -> None:
    plan, cut, segments, mappings, index_raw = _fixture()
    attacked_segments = segments
    attacked_mappings = mappings
    if attack == "segment":
        segment_raw, segment_manifest = segments[0]
        attacked_segments = ((segment_raw[:-2] + b"x\n", segment_manifest),)
    elif attack == "actual_window":
        digest, actual_window, transport_manifest = mappings[0]
        payload = json.loads(actual_window)
        payload["interval_start_at"] = fixture_v02._text(fixture_v02.BASE.replace(year=2025))
        attacked_mappings = (
            (digest, _canonical(payload), transport_manifest),
            mappings[1],
        )
    else:
        digest, actual_window, _transport_manifest = mappings[0]
        alternate_transport, _raw, _parser_input = fixture_v02._transport(
            marker="alternate",
            window_digest=hashlib.sha256(actual_window).hexdigest(),
            started=fixture_v02.BASE,
        )
        attacked_mappings = (
            (digest, actual_window, alternate_transport),
            mappings[1],
        )

    with pytest.raises(
        identity_v02.FH1CadenceReconciliationIdentityV02Error,
        match="evidence binding",
    ):
        identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
            plan,
            cut,
            index_raw,
            attacked_segments,
            attacked_mappings,
        )


def test_identity_derivation_rejects_multi_segment_order_attack() -> None:
    plan = fixture_v02._build_plan_v02()
    segments_list: list[tuple[bytes, object]] = []
    mappings_list: list[tuple[str, bytes, object]] = []
    previous_manifest = None
    for segment_index, slot_index in enumerate((0, 1)):
        start = fixture_v02.BASE + fixture_v02.timedelta(minutes=slot_index - 1)
        end = start + fixture_v02.timedelta(minutes=1)
        actual_window = fixture_v02._actual_window(slot_index, start=start, end=end)
        transport_manifest, raw_bundle, parser_input = fixture_v02._transport(
            marker=f"segment-{segment_index}",
            window_digest=hashlib.sha256(actual_window).hexdigest(),
            started=fixture_v02.BASE + fixture_v02.timedelta(seconds=10 * segment_index),
        )
        receipt = fixture_v02.receipt_v02.build_discovery_poll_receipt_v02(
            transport_manifest=transport_manifest,
            raw_bundle_bytes=raw_bundle,
            parser_input_bytes=parser_input,
            poll_sequence=0,
            previous_receipt_sha256=(fixture_v02.receipt_v02.GENESIS_PREVIOUS_RECEIPT_SHA256),
            ledger_observed_at=(
                fixture_v02.BASE + fixture_v02.timedelta(seconds=10 * segment_index + 4)
            ),
        )
        segment_raw = receipt.canonical_json_bytes()
        segment_manifest = segment_v03.build_discovery_poll_segment_manifest_v03(
            segment_raw,
            segment_index=segment_index,
            previous_manifest=previous_manifest,
        )
        segments_list.append((segment_raw, segment_manifest))
        mappings_list.append((receipt.receipt_sha256, actual_window, transport_manifest))
        previous_manifest = segment_manifest
    segments = tuple(segments_list)
    mappings = tuple(mappings_list)
    cut = fixture_v02._cut(plan, segments)
    index_raw = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        plan, cut, segments, mappings
    ).canonical_jsonl_bytes()

    with pytest.raises(
        identity_v02.FH1CadenceReconciliationIdentityV02Error,
        match="evidence binding",
    ):
        identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
            plan, cut, index_raw, tuple(reversed(segments)), mappings
        )


def test_loader_can_inspect_future_nonnull_anchor_digest_without_validating_it() -> None:
    identity = _derive()[0]
    payload = json.loads(identity.canonical_preimage_bytes())
    payload["plan_anchor_validation_report_file_sha256"] = "a" * 64
    raw = _canonical(payload)
    loaded = identity_v02.load_fh1_cadence_reconciliation_identity_v02(raw)
    assert loaded.bindings["plan_anchor_validation_report_file_sha256"] == "a" * 64
    assert loaded.reconciliation_id == hashlib.sha256(raw).hexdigest()


@pytest.mark.parametrize("replacement", ["plan", "cut", "both"])
def test_valid_bundle_replacement_after_bridge_replay_is_rejected(
    replacement: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, cut, segments, mappings, index_raw = _fixture()
    alternate_kwargs = fixture_v02._plan_kwargs()
    alternate_kwargs["anchor_validation_policy_artifact_bytes"] = fixture_v02._artifact(
        "alternate-anchor-policy"
    )
    alternate_plan = plan_v02.build_fh1_cadence_plan_v02(
        fixture_v02._slot_specs(), **alternate_kwargs
    )
    alternate_cut = fixture_v02._cut(alternate_plan, segments)
    alternate_index = index_bridge_v02.build_fh1_cadence_artifact_index_v02_bridge(
        alternate_plan, alternate_cut, segments, mappings
    ).canonical_jsonl_bytes()
    assert alternate_index == index_raw
    assert alternate_plan.manifest.canonical_json_bytes() != (plan.manifest.canonical_json_bytes())
    assert alternate_cut.manifest.canonical_json_bytes() != (cut.manifest.canonical_json_bytes())

    original_validator = (
        identity_v02.artifact_index_bridge_v02.validate_fh1_cadence_artifact_index_v02_bridge
    )

    def validate_then_replace(*args: object, **kwargs: object) -> object:
        artifact = original_validator(*args, **kwargs)
        if replacement in {"plan", "both"}:
            for field in (
                "_manifest",
                "_lineage_plan_manifest_bytes",
                "_surrogate_v01_bundle",
                "_provenance",
            ):
                object.__setattr__(plan, field, getattr(alternate_plan, field))
        if replacement in {"cut", "both"}:
            for field in ("_manifest", "_segment_index_bytes", "_provenance"):
                object.__setattr__(cut, field, getattr(alternate_cut, field))
        return artifact

    monkeypatch.setattr(
        identity_v02.artifact_index_bridge_v02,
        "validate_fh1_cadence_artifact_index_v02_bridge",
        validate_then_replace,
    )
    with pytest.raises(
        identity_v02.FH1CadenceReconciliationIdentityV02Error,
        match="changed during identity derivation",
    ):
        identity_v02.derive_fh1_cadence_reconciliation_identity_v02(
            plan, cut, index_raw, segments, mappings
        )
