from __future__ import annotations

import ast
import copy
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from types import MappingProxyType

import pytest

from cascade_pinn.evaluation import fh1_cadence_plan_v02 as cadence_v02
from cascade_pinn.evaluation import fh1_discovery_poll_corpus_cut_v01 as cut_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v02 as anchor_v02
from tests.evaluation import test_fh1_cadence_plan_v02 as cadence_fixture

Error = anchor_v02.FH1ExternalAnchorRFC3161PlanV02Error

_DENIAL_FIELDS = (
    "provider_configured",
    "network_submission_allowed",
    "network_activity",
    "validation_performed",
    "report_issuance_allowed",
    "report_issued",
    "authorization_issued",
    "research_execution_allowed",
    "production_qualified",
)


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


def _resign(payload: dict[str, object], body_field: str) -> bytes:
    body = copy.deepcopy(payload)
    body.pop(body_field, None)
    result = dict(body)
    result[body_field] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def _profile_policy(
    label: str = "primary",
) -> tuple[anchor_v02.ValidatorProfileV02, anchor_v02.AnchorValidationPolicyV02]:
    source = anchor_v02.build_validator_source_closure_v02(f"{label}:source-closure\n".encode())
    runtime = anchor_v02.build_validator_runtime_closure_v02(f"{label}:runtime-closure\n".encode())
    profile = anchor_v02.build_validator_profile_v02(
        source_closure=source,
        runtime_closure=runtime,
    )
    return profile, anchor_v02.build_anchor_validation_policy_v02(profile)


def _plan_policy(
    label: str = "primary",
    **plan_updates: object,
) -> tuple[
    cadence_v02.FH1CadencePlanBundleV02,
    anchor_v02.ValidatorProfileV02,
    anchor_v02.AnchorValidationPolicyV02,
]:
    profile, policy = _profile_policy(label)
    plan = cadence_fixture._build_v02(
        anchor_validation_policy_artifact_bytes=policy.canonical_json_bytes(),
        **plan_updates,
    )
    return plan, profile, policy


def _cut(
    plan: cadence_v02.FH1CadencePlanBundleV02,
    *,
    at: datetime | None = None,
    plan_digest: str | None = None,
) -> cut_v01.DiscoveryPollCorpusCutBundleV01:
    return cadence_fixture._zero_cut(plan, cut_at=at, plan_digest=plan_digest)


def _payload(artifact: object) -> dict[str, object]:
    return json.loads(artifact.canonical_json_bytes())


def _final_deadline(plan: cadence_v02.FH1CadencePlanBundleV02) -> datetime:
    text = plan.planned_slots[-1]["completion_deadline_at"]
    assert type(text) is str
    return datetime.fromisoformat(text[:-1] + "+00:00")


def _assert_self_hash(payload: dict[str, object], field: str) -> None:
    body = dict(payload)
    observed = body.pop(field)
    assert observed == hashlib.sha256(_canonical(body)).hexdigest()


def _assert_all_denied(artifact: object, payload: dict[str, object]) -> None:
    for field in _DENIAL_FIELDS:
        assert payload[field] is False
        assert getattr(artifact, field) is False


def test_profile_and_policy_bind_complete_exact_files_and_remain_negative() -> None:
    source_raw = b"primary:source-closure\n"
    runtime_raw = b"primary:runtime-closure\n"
    profile, policy = _profile_policy()
    profile_raw = profile.canonical_json_bytes()
    profile_payload = json.loads(profile_raw)
    policy_raw = policy.canonical_json_bytes()
    policy_payload = json.loads(policy_raw)

    assert set(profile_payload) == anchor_v02._PROFILE_KEYS
    assert profile_payload["schema_version"] == (
        anchor_v02.RFC3161_VALIDATOR_PROFILE_V02_SCHEMA_VERSION
    )
    assert profile_payload["source_closure_file_sha256"] == hashlib.sha256(source_raw).hexdigest()
    assert profile_payload["runtime_closure_file_sha256"] == hashlib.sha256(runtime_raw).hexdigest()
    assert profile.canonical_file_sha256 == hashlib.sha256(profile_raw).hexdigest()
    _assert_self_hash(profile_payload, "validator_profile_body_sha256")
    _assert_all_denied(profile, profile_payload)

    assert set(policy_payload) == anchor_v02._POLICY_KEYS
    assert policy_payload["schema_version"] == (
        anchor_v02.RFC3161_ANCHOR_VALIDATION_POLICY_V02_SCHEMA_VERSION
    )
    assert (
        policy_payload["validator_profile_file_sha256"] == hashlib.sha256(profile_raw).hexdigest()
    )
    assert policy.canonical_file_sha256 == hashlib.sha256(policy_raw).hexdigest()
    _assert_self_hash(policy_payload, "anchor_validation_policy_body_sha256")
    _assert_all_denied(policy, policy_payload)


def test_closure_roles_exact_types_and_byte_identity_are_enforced() -> None:
    source = anchor_v02.build_validator_source_closure_v02(b"same\n")
    runtime = anchor_v02.build_validator_runtime_closure_v02(b"same\n")
    with pytest.raises((TypeError, Error), match="provenance|source|runtime|closure"):
        anchor_v02.build_validator_profile_v02(
            source_closure=runtime,
            runtime_closure=source,
        )
    with pytest.raises(TypeError, match="exact type bytes"):
        anchor_v02.build_validator_source_closure_v02(bytearray(b"source\n"))
    with pytest.raises(TypeError, match="factory-issued|exact private"):
        anchor_v02.build_validator_profile_v02(
            source_closure=object(),
            runtime_closure=runtime,
        )

    profile = anchor_v02.build_validator_profile_v02(
        source_closure=source,
        runtime_closure=runtime,
    )
    replacement = anchor_v02.build_validator_source_closure_v02(b"different\n")
    object.__setattr__(profile, "_source", replacement)
    with pytest.raises(Error, match="closure|digest|changed"):
        profile.canonical_json_bytes()


def test_equal_byte_factory_closure_replacement_is_semantically_equivalent() -> None:
    source = anchor_v02.build_validator_source_closure_v02(b"same-source\n")
    runtime = anchor_v02.build_validator_runtime_closure_v02(b"same-runtime\n")
    profile = anchor_v02.build_validator_profile_v02(
        source_closure=source,
        runtime_closure=runtime,
    )
    equivalent = anchor_v02.build_validator_source_closure_v02(b"same-source\n")
    object.__setattr__(profile, "_source", equivalent)
    assert profile.canonical_json_bytes()


@pytest.mark.parametrize(
    "artifact_type",
    [
        anchor_v02.ValidatorProfileV02,
        anchor_v02.AnchorValidationPolicyV02,
        anchor_v02.UnvalidatedRequestEnvelopeV02,
        anchor_v02.UnvalidatedRequestBundleV02,
    ],
)
def test_public_artifacts_are_factory_only_and_subclasses_cannot_bypass(
    artifact_type: type[object],
) -> None:
    with pytest.raises(TypeError, match="factory-issued only"):
        artifact_type()

    class Derived(artifact_type):  # type: ignore[misc, valid-type]
        pass

    with pytest.raises(TypeError, match="factory-issued only"):
        Derived()
    forged = object.__new__(artifact_type)
    public_name = (
        "request_envelopes"
        if artifact_type is anchor_v02.UnvalidatedRequestBundleV02
        else "canonical_json_bytes"
    )
    with pytest.raises((TypeError, Error, AttributeError)):
        value = getattr(forged, public_name)
        value() if callable(value) else value


def test_all_public_artifacts_are_immutable() -> None:
    plan, profile, policy = _plan_policy()
    cut = _cut(plan)
    envelope = anchor_v02.derive_plan_manifest_request_envelope_v02(plan, policy)
    bundle = anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, cut, policy)
    for artifact in (profile, policy, envelope, bundle):
        with pytest.raises(AttributeError, match="immutable"):
            artifact.extra = "forbidden"  # type: ignore[attr-defined]


def test_decoder_value_errors_are_normalized_across_public_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, profile, policy = _plan_policy()
    cut = _cut(plan)
    envelope = anchor_v02.derive_plan_manifest_request_envelope_v02(plan, policy)
    bundle = anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, cut, policy)

    def fail_decode(*_args: object, **_kwargs: object) -> object:
        raise ValueError("integer string conversion limit exceeded")

    monkeypatch.setattr(anchor_v02.json, "loads", fail_decode)
    for access in (
        profile.canonical_json_bytes,
        policy.canonical_json_bytes,
        envelope.canonical_json_bytes,
        bundle.canonical_jsonl_bytes,
    ):
        with pytest.raises(Error):
            access()


def test_cross_build_profile_and_policy_byte_swaps_are_detected() -> None:
    first_profile, first_policy = _profile_policy("first")
    second_profile, second_policy = _profile_policy("second")
    object.__setattr__(first_profile, "_runtime", second_profile._runtime)
    with pytest.raises(Error, match="closure|digest|changed"):
        first_profile.canonical_json_bytes()

    object.__setattr__(first_policy, "_profile", second_policy._profile)
    with pytest.raises(Error, match="profile|binding|changed"):
        first_policy.canonical_json_bytes()


def test_equal_but_mutable_snapshot_storage_is_rejected() -> None:
    profile, policy = _profile_policy()
    object.__setattr__(profile, "_source_raw", bytearray(profile._source_raw))
    with pytest.raises(Error, match="closure|bytes|changed"):
        profile.canonical_json_bytes()

    object.__setattr__(policy, "_profile_raw", bytearray(policy._profile_raw))
    with pytest.raises(Error, match="profile|bytes|changed"):
        policy.canonical_json_bytes()


def test_plan_request_binds_original_complete_file_domain_policy_and_boundary() -> None:
    plan, _, policy = _plan_policy()
    envelope = anchor_v02.derive_plan_manifest_request_envelope_v02(plan, policy)
    raw = envelope.canonical_json_bytes()
    payload = json.loads(raw)
    plan_raw = plan.manifest.canonical_json_bytes()
    plan_payload = json.loads(plan_raw)
    surrogate = cadence_v02._bundle_parts(plan)[1]
    start = datetime.fromisoformat(plan_payload["plan_start_at"][:-1] + "+00:00")
    boundary = start - timedelta(microseconds=plan_payload["early_start_tolerance_microseconds"])

    assert set(payload) == anchor_v02._ENVELOPE_KEYS
    assert payload["role"] == "PLAN_MANIFEST"
    assert payload["request_domain_separator"] == (
        anchor_v02.PLAN_MANIFEST_REQUEST_DOMAIN_SEPARATOR_V02
    )
    assert payload["subject_sha256"] == hashlib.sha256(plan_raw).hexdigest()
    assert payload["subject_sha256"] != plan_payload["plan_manifest_body_sha256"]
    assert payload["subject_sha256"] != surrogate.manifest.canonical_file_sha256
    assert payload["anchor_validation_policy_file_sha256"] == (policy.canonical_file_sha256)
    assert payload["required_plan_anchor_at_or_before"] == cadence_fixture._text(boundary)
    assert payload["parent_plan_manifest_file_sha256"] is None
    assert payload["corpus_cut_at"] is None
    assert payload["required_corpus_cut_at_or_after"] is None
    assert payload["validation_result"] == "UNVALIDATED"
    _assert_all_denied(envelope, payload)
    assert envelope.canonical_file_sha256 == hashlib.sha256(raw).hexdigest()
    assert envelope.message_imprint_sha256 == hashlib.sha256(raw).hexdigest()
    assert envelope.message_imprint_sha256 != envelope.subject_sha256
    _assert_self_hash(payload, "request_envelope_body_sha256")


def test_cut_request_binds_cut_parent_policy_index_transitively_and_deadline() -> None:
    plan, _, policy = _plan_policy()
    deadline = _final_deadline(plan)
    cut = _cut(plan, at=deadline)
    envelope = anchor_v02.derive_receipt_corpus_cut_request_envelope_v02(plan, cut, policy)
    payload = _payload(envelope)
    plan_raw = plan.manifest.canonical_json_bytes()
    cut_raw = cut.manifest.canonical_json_bytes()
    cut_payload = json.loads(cut_raw)

    assert payload["role"] == "CORPUS_CUT_MANIFEST"
    assert payload["request_domain_separator"] == (
        anchor_v02.CORPUS_CUT_MANIFEST_REQUEST_DOMAIN_SEPARATOR_V02
    )
    assert payload["subject_sha256"] == hashlib.sha256(cut_raw).hexdigest()
    assert payload["subject_sha256"] != cut_payload["corpus_cut_manifest_body_sha256"]
    assert (
        cut_payload["segment_manifest_index_jsonl_sha256"]
        == hashlib.sha256(cut.segment_manifest_index_jsonl_bytes).hexdigest()
    )
    assert payload["parent_plan_manifest_file_sha256"] == hashlib.sha256(plan_raw).hexdigest()
    assert payload["anchor_validation_policy_file_sha256"] == (policy.canonical_file_sha256)
    assert payload["corpus_cut_at"] == cadence_fixture._text(deadline)
    assert (
        payload["required_corpus_cut_at_or_after"]
        == plan.planned_slots[-1]["completion_deadline_at"]
    )
    assert payload["required_plan_anchor_at_or_before"] is None
    assert payload["validation_result"] == "UNVALIDATED"
    _assert_all_denied(envelope, payload)
    assert (
        envelope.message_imprint_sha256
        == hashlib.sha256(envelope.canonical_json_bytes()).hexdigest()
    )
    assert envelope.message_imprint_sha256 != envelope.subject_sha256
    _assert_self_hash(payload, "request_envelope_body_sha256")


def test_cut_deadline_is_inclusive_and_minus_one_microsecond_is_rejected() -> None:
    plan, _, policy = _plan_policy()
    deadline = _final_deadline(plan)
    exact = _cut(plan, at=deadline)
    result = anchor_v02.derive_receipt_corpus_cut_request_envelope_v02(plan, exact, policy)
    assert _payload(result)["corpus_cut_at"] == cadence_fixture._text(deadline)

    early = _cut(plan, at=deadline - timedelta(microseconds=1))
    with pytest.raises(Error, match="precedes final deadline"):
        anchor_v02.derive_receipt_corpus_cut_request_envelope_v02(plan, early, policy)


def test_reself_hashed_cut_envelope_still_rejects_internal_deadline_violation() -> None:
    plan, _, policy = _plan_policy()
    deadline = _final_deadline(plan)
    cut = _cut(plan, at=deadline)
    envelope = anchor_v02.derive_receipt_corpus_cut_request_envelope_v02(plan, cut, policy)
    payload = _payload(envelope)
    payload["corpus_cut_at"] = cadence_fixture._text(deadline - timedelta(microseconds=1))
    object.__setattr__(
        envelope,
        "_raw",
        _resign(payload, "request_envelope_body_sha256"),
    )
    with pytest.raises(Error, match="deadline|precedes"):
        _ = envelope.validation_result


def test_deadline_predicate_requires_exact_true(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, _, policy = _plan_policy()
    cut = _cut(plan)
    monkeypatch.setattr(
        cadence_v02,
        "fh1_cadence_corpus_cut_reaches_final_deadline_v02",
        lambda _plan, _cut: 1,
    )
    with pytest.raises(Error, match="deadline|predicate|boolean|true"):
        anchor_v02.derive_receipt_corpus_cut_request_envelope_v02(plan, cut, policy)


@pytest.mark.parametrize("wrong_domain", ["body", "surrogate"])
def test_cut_rejects_plan_body_or_surrogate_as_parent_domain(wrong_domain: str) -> None:
    plan, _, policy = _plan_policy()
    surrogate = cadence_v02._bundle_parts(plan)[1]
    wrong_digest = (
        plan.manifest.plan_manifest_body_sha256
        if wrong_domain == "body"
        else surrogate.manifest.canonical_file_sha256
    )
    cut = _cut(plan, plan_digest=wrong_digest)
    with pytest.raises(Error, match="bridge failed"):
        anchor_v02.derive_receipt_corpus_cut_request_envelope_v02(plan, cut, policy)


def test_only_exact_factory_plan_cut_and_policy_types_are_accepted() -> None:
    plan, _, policy = _plan_policy()
    cut = _cut(plan)
    proxy = type("PlanProxy", (), {"manifest": plan.manifest})()
    with pytest.raises(TypeError, match="exact type FH1CadencePlanBundleV02"):
        anchor_v02.derive_plan_manifest_request_envelope_v02(proxy, policy)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="exact type DiscoveryPollCorpusCutBundleV01"):
        anchor_v02.derive_receipt_corpus_cut_request_envelope_v02(
            plan,
            object(),
            policy,  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError, match="exact type AnchorValidationPolicyV02"):
        anchor_v02.derive_plan_manifest_request_envelope_v02(
            plan,
            object(),  # type: ignore[arg-type]
        )
    assert cut.manifest.canonical_json_bytes()


def test_dual_role_bundle_has_exact_order_cardinality_parent_and_common_policy() -> None:
    plan, _, policy = _plan_policy()
    cut = _cut(plan)
    bundle = anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, cut, policy)
    envelopes = bundle.request_envelopes

    assert type(envelopes) is tuple
    assert len(envelopes) == 2
    assert tuple(envelope.role for envelope in envelopes) == (
        anchor_v02.RFC3161_ANCHOR_REQUEST_ROLES
    )
    assert envelopes == (
        bundle.plan_manifest_request_envelope,
        bundle.receipt_corpus_cut_request_envelope,
    )
    bundle_raw = bundle.canonical_jsonl_bytes()
    assert bundle_raw == b"".join(envelope.canonical_json_bytes() for envelope in envelopes)
    assert bundle.canonical_file_sha256 == hashlib.sha256(bundle_raw).hexdigest()
    assert bundle.request_envelope_file_sha256 == tuple(
        hashlib.sha256(envelope.canonical_json_bytes()).hexdigest() for envelope in envelopes
    )
    plan_payload, cut_payload = (_payload(envelope) for envelope in envelopes)
    assert cut_payload["parent_plan_manifest_file_sha256"] == plan_payload["subject_sha256"]
    assert (
        cut_payload["anchor_validation_policy_file_sha256"]
        == plan_payload["anchor_validation_policy_file_sha256"]
    )
    assert all(getattr(bundle, field) is False for field in _DENIAL_FIELDS)


def test_retained_envelopes_and_bundle_replay_byte_for_byte() -> None:
    plan, _, policy = _plan_policy()
    cut = _cut(plan)
    bundle = anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, cut, policy)
    plan_raw, cut_raw = (envelope.canonical_json_bytes() for envelope in bundle.request_envelopes)

    replayed_plan = anchor_v02.load_and_replay_plan_manifest_request_envelope_v02(
        plan_raw, plan, policy
    )
    replayed_cut = anchor_v02.load_and_replay_receipt_corpus_cut_request_envelope_v02(
        cut_raw, plan, cut, policy
    )
    replayed_bundle = anchor_v02.load_and_replay_dual_role_unvalidated_request_bundle_v02(
        plan_raw + cut_raw, plan, cut, policy
    )

    assert replayed_plan.canonical_json_bytes() == plan_raw
    assert replayed_cut.canonical_json_bytes() == cut_raw
    assert replayed_bundle.canonical_jsonl_bytes() == plan_raw + cut_raw
    assert all(getattr(replayed_bundle, field) is False for field in _DENIAL_FIELDS)


def test_retained_replay_rejects_reself_hash_reorder_extra_record_and_wrong_type() -> None:
    plan, _, policy = _plan_policy()
    cut = _cut(plan)
    bundle = anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, cut, policy)
    plan_raw, cut_raw = (envelope.canonical_json_bytes() for envelope in bundle.request_envelopes)
    attacked = json.loads(plan_raw)
    attacked["subject_sha256"] = "f" * 64
    attacked_raw = _resign(attacked, "request_envelope_body_sha256")

    with pytest.raises(Error, match="differs from replayed sources"):
        anchor_v02.load_and_replay_plan_manifest_request_envelope_v02(attacked_raw, plan, policy)
    with pytest.raises(Error, match="differs from replayed sources"):
        anchor_v02.load_and_replay_dual_role_unvalidated_request_bundle_v02(
            cut_raw + plan_raw, plan, cut, policy
        )
    with pytest.raises(Error, match="exactly two records"):
        anchor_v02.load_and_replay_dual_role_unvalidated_request_bundle_v02(
            plan_raw + cut_raw + cut_raw, plan, cut, policy
        )
    with pytest.raises(TypeError, match="exact type bytes"):
        anchor_v02.load_and_replay_plan_manifest_request_envelope_v02(
            bytearray(plan_raw), plan, policy
        )
    with pytest.raises(TypeError, match="exact type bytes"):
        anchor_v02.load_and_replay_dual_role_unvalidated_request_bundle_v02(
            bytearray(plan_raw + cut_raw), plan, cut, policy
        )


def test_bundle_rejects_cross_build_envelope_replacement_and_role_reordering() -> None:
    plan, _, policy = _plan_policy("first")
    cut = _cut(plan)
    bundle = anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, cut, policy)
    other_plan, _, other_policy = _plan_policy("second", ledger_id="other.ledger")
    other_cut = _cut(other_plan)
    other = anchor_v02.build_dual_role_unvalidated_request_bundle_v02(
        other_plan, other_cut, other_policy
    )

    object.__setattr__(bundle, "_cut", other.receipt_corpus_cut_request_envelope)
    with pytest.raises(Error, match="parent|policy|source|snapshot|binding"):
        _ = bundle.request_envelopes

    fresh = anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, cut, policy)
    first, second = fresh.request_envelopes
    object.__setattr__(fresh, "_plan", second)
    object.__setattr__(fresh, "_cut", first)
    with pytest.raises(Error, match="role order"):
        _ = fresh.request_envelopes


def test_bundle_rejects_mutated_or_mutable_retained_envelope_bytes() -> None:
    plan, _, policy = _plan_policy()
    cut = _cut(plan)
    bundle = anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, cut, policy)
    object.__setattr__(
        bundle,
        "_plan_envelope_raw",
        bytearray(bundle._plan_envelope_raw),
    )
    with pytest.raises(Error, match="exact type bytes"):
        bundle.canonical_jsonl_bytes()

    fresh = anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, cut, policy)
    object.__setattr__(fresh, "_cut_envelope_raw", b"{}\n")
    with pytest.raises(Error, match="snapshot|binding"):
        _ = fresh.request_envelope_file_sha256


@pytest.mark.parametrize(
    "attribute",
    [
        "canonical_json_bytes",
        "canonical_file_sha256",
        "validator_profile_body_sha256",
        *_DENIAL_FIELDS,
    ],
)
def test_every_profile_property_replays_sealed_state(attribute: str) -> None:
    profile, _ = _profile_policy()
    object.__setattr__(profile, "_raw", b"{}\n")
    with pytest.raises(Error):
        value = getattr(profile, attribute)
        value() if callable(value) else value


@pytest.mark.parametrize(
    "attribute",
    [
        "canonical_json_bytes",
        "canonical_file_sha256",
        "validator_profile_file_sha256",
        *_DENIAL_FIELDS,
    ],
)
def test_every_policy_property_replays_sealed_state(attribute: str) -> None:
    _, policy = _profile_policy()
    object.__setattr__(policy, "_raw", b"{}\n")
    with pytest.raises(Error):
        value = getattr(policy, attribute)
        value() if callable(value) else value


@pytest.mark.parametrize(
    "attribute",
    [
        "canonical_json_bytes",
        "canonical_file_sha256",
        "message_imprint_sha256",
        "role",
        "subject_sha256",
        "validation_result",
        *_DENIAL_FIELDS,
    ],
)
def test_every_envelope_property_replays_source_snapshots(attribute: str) -> None:
    plan, _, policy = _plan_policy()
    envelope = anchor_v02.derive_plan_manifest_request_envelope_v02(plan, policy)
    object.__setattr__(policy, "_raw", b"{}\n")
    with pytest.raises(Error):
        value = getattr(envelope, attribute)
        value() if callable(value) else value


@pytest.mark.parametrize(
    "attribute",
    [
        "canonical_jsonl_bytes",
        "canonical_file_sha256",
        "plan_manifest_request_envelope",
        "receipt_corpus_cut_request_envelope",
        "request_envelopes",
        "request_envelope_file_sha256",
        *_DENIAL_FIELDS,
    ],
)
def test_every_bundle_property_replays_plan_cut_policy_sources(attribute: str) -> None:
    plan, _, policy = _plan_policy()
    cut = _cut(plan)
    bundle = anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, cut, policy)
    object.__setattr__(cut, "_segment_index_bytes", b"adversarial-index\n")
    with pytest.raises((Error, cut_v01.DiscoveryPollCorpusCutV01Error)):
        value = getattr(bundle, attribute)
        value() if callable(value) else value


def test_plan_manifest_and_policy_change_during_derivation_are_detected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, _, policy = _plan_policy()
    other_plan, _, _ = _plan_policy("other", ledger_id="other.ledger")
    original_manifest = plan.manifest
    replacement_manifest = other_plan.manifest
    calls = 0

    def manifest_getter(_self: object) -> object:
        nonlocal calls
        calls += 1
        return original_manifest if calls == 1 else replacement_manifest

    monkeypatch.setattr(
        cadence_v02.FH1CadencePlanBundleV02,
        "manifest",
        property(manifest_getter),
    )
    with pytest.raises(Error, match="changed|plan|policy|snapshot"):
        anchor_v02.derive_plan_manifest_request_envelope_v02(plan, policy)


def test_policy_change_during_derivation_is_detected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, _, policy = _plan_policy()
    _, other_policy = _profile_policy("other")
    original_raw = policy._raw
    replacement_raw = other_policy._raw
    calls = 0

    def policy_bytes(_self: object) -> bytes:
        nonlocal calls
        calls += 1
        return original_raw if calls == 1 else replacement_raw

    monkeypatch.setattr(
        anchor_v02.AnchorValidationPolicyV02,
        "canonical_json_bytes",
        policy_bytes,
    )
    with pytest.raises(Error, match="changed|plan|policy|snapshot"):
        anchor_v02.derive_plan_manifest_request_envelope_v02(plan, policy)


def test_cut_manifest_aba_getter_cannot_validate_b_then_seal_early_a(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, _, policy = _plan_policy()
    deadline = _final_deadline(plan)
    early_cut = _cut(plan, at=deadline - timedelta(microseconds=1))
    valid_cut = _cut(plan, at=deadline)
    early_manifest = early_cut.manifest
    valid_manifest = valid_cut.manifest
    calls = 0

    def manifest_getter(_self: object) -> object:
        nonlocal calls
        calls += 1
        return early_manifest if calls == 1 or calls >= 5 else valid_manifest

    monkeypatch.setattr(
        cut_v01.DiscoveryPollCorpusCutBundleV01,
        "manifest",
        property(manifest_getter),
    )
    with pytest.raises(
        (Error, cut_v01.DiscoveryPollCorpusCutV01Error),
        match="changed|snapshot|deadline|precedes",
    ):
        anchor_v02.derive_receipt_corpus_cut_request_envelope_v02(plan, early_cut, policy)


def test_cut_index_aba_getter_cannot_hide_intermediate_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, _, policy = _plan_policy()
    cut = _cut(plan)
    original = cut.segment_manifest_index_jsonl_bytes
    calls = 0

    def index_getter(_self: object) -> bytes:
        nonlocal calls
        calls += 1
        return original if calls == 1 or calls >= 4 else b"adversarial-index\n"

    monkeypatch.setattr(
        cut_v01.DiscoveryPollCorpusCutBundleV01,
        "segment_manifest_index_jsonl_bytes",
        property(index_getter),
    )
    with pytest.raises((Error, cut_v01.DiscoveryPollCorpusCutV01Error), match="changed|snapshot"):
        anchor_v02.derive_receipt_corpus_cut_request_envelope_v02(plan, cut, policy)


def test_bundle_outer_cut_manifest_aba_cannot_evade_nested_snapshot_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, _, policy = _plan_policy()
    deadline = _final_deadline(plan)
    first_cut = _cut(plan, at=deadline)
    second_cut = _cut(plan, at=deadline + timedelta(microseconds=1))
    first_manifest = first_cut.manifest
    second_manifest = second_cut.manifest
    calls = 0

    def manifest_getter(_self: object) -> object:
        nonlocal calls
        calls += 1
        return first_manifest if calls % 2 else second_manifest

    monkeypatch.setattr(
        cut_v01.DiscoveryPollCorpusCutBundleV01,
        "manifest",
        property(manifest_getter),
    )
    with pytest.raises(
        (Error, cut_v01.DiscoveryPollCorpusCutV01Error),
        match="changed|snapshot|cut|source",
    ):
        anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, first_cut, policy)


def test_bundle_outer_cut_index_aba_cannot_restore_before_final_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan, _, policy = _plan_policy()
    cut = _cut(plan)
    original = cut.segment_manifest_index_jsonl_bytes
    calls = 0

    def index_getter(_self: object) -> bytes:
        nonlocal calls
        calls += 1
        return original if calls == 1 or calls >= 6 else b"intermediate-index\n"

    monkeypatch.setattr(
        cut_v01.DiscoveryPollCorpusCutBundleV01,
        "segment_manifest_index_jsonl_bytes",
        property(index_getter),
    )
    with pytest.raises(
        (Error, cut_v01.DiscoveryPollCorpusCutV01Error),
        match="changed|snapshot|index|source",
    ):
        anchor_v02.build_dual_role_unvalidated_request_bundle_v02(plan, cut, policy)


def test_envelope_rejects_post_derivation_plan_cut_policy_and_index_changes() -> None:
    mutations = ("plan", "cut", "policy", "index")
    for mutation in mutations:
        plan, _, policy = _plan_policy(mutation)
        cut = _cut(plan)
        envelope = anchor_v02.derive_receipt_corpus_cut_request_envelope_v02(plan, cut, policy)
        if mutation == "plan":
            object.__setattr__(plan, "_manifest", object())
        elif mutation == "cut":
            object.__setattr__(cut, "_manifest", object())
        elif mutation == "policy":
            object.__setattr__(policy, "_raw", b"{}\n")
        else:
            object.__setattr__(cut, "_segment_index_bytes", b"changed\n")
        with pytest.raises((TypeError, Error, cut_v01.DiscoveryPollCorpusCutV01Error)):
            _ = envelope.subject_sha256


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("role", "CORPUS_CUT_MANIFEST"),
        ("request_domain_separator", "ATTACK:PLAN"),
        ("subject_sha256", "f" * 64),
        ("anchor_validation_policy_file_sha256", "e" * 64),
        ("required_plan_anchor_at_or_before", "2026-09-01T00:00:00.000000Z"),
    ],
)
@pytest.mark.parametrize(
    "attribute",
    [
        "canonical_json_bytes",
        "canonical_file_sha256",
        "message_imprint_sha256",
        "role",
        "subject_sha256",
        "validation_result",
        *_DENIAL_FIELDS,
    ],
)
def test_reself_hashed_plan_envelope_field_attack_fails_source_replay(
    field: str,
    replacement: object,
    attribute: str,
) -> None:
    plan, _, policy = _plan_policy()
    envelope = anchor_v02.derive_plan_manifest_request_envelope_v02(plan, policy)
    original_raw = envelope.canonical_json_bytes()
    payload = json.loads(original_raw)
    payload[field] = replacement
    attacked_raw = _resign(payload, "request_envelope_body_sha256")
    assert hashlib.sha256(attacked_raw).digest() != hashlib.sha256(original_raw).digest()
    object.__setattr__(envelope, "_raw", attacked_raw)
    with pytest.raises(Error):
        value = getattr(envelope, attribute)
        value() if callable(value) else value


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("role", "PLAN_MANIFEST"),
        ("request_domain_separator", "ATTACK:CUT"),
        ("subject_sha256", "f" * 64),
        ("parent_plan_manifest_file_sha256", "d" * 64),
        ("anchor_validation_policy_file_sha256", "e" * 64),
        ("corpus_cut_at", "2026-09-03T00:00:00.000000Z"),
        ("required_corpus_cut_at_or_after", "2026-09-03T00:00:00.000001Z"),
    ],
)
@pytest.mark.parametrize(
    "attribute",
    [
        "canonical_json_bytes",
        "canonical_file_sha256",
        "message_imprint_sha256",
        "role",
        "subject_sha256",
        "validation_result",
        *_DENIAL_FIELDS,
    ],
)
def test_reself_hashed_cut_envelope_field_attack_fails_source_replay(
    field: str,
    replacement: object,
    attribute: str,
) -> None:
    plan, _, policy = _plan_policy()
    cut = _cut(plan)
    envelope = anchor_v02.derive_receipt_corpus_cut_request_envelope_v02(plan, cut, policy)
    original_raw = envelope.canonical_json_bytes()
    payload = json.loads(original_raw)
    payload[field] = replacement
    attacked_raw = _resign(payload, "request_envelope_body_sha256")
    assert hashlib.sha256(attacked_raw).digest() != hashlib.sha256(original_raw).digest()
    object.__setattr__(envelope, "_raw", attacked_raw)
    with pytest.raises(Error):
        value = getattr(envelope, attribute)
        value() if callable(value) else value


def test_no_legacy_rfc3161_network_generic_role_or_valid_authority_surface() -> None:
    source = Path(anchor_v02.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    exact_valid_literals: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
        elif isinstance(node, ast.Constant) and node.value == "VALID":
            exact_valid_literals.append(node.value)

    forbidden_import_fragments = (
        "fh1_external_anchor_rfc3161_plan_v01",
        "urllib",
        "requests",
        "httpx",
        "socket",
        "subprocess",
    )
    assert not any(
        fragment in imported_name
        for fragment in forbidden_import_fragments
        for imported_name in imported
    )
    assert not exact_valid_literals
    assert not any(
        name in anchor_v02.__all__
        for name in (
            "issue_request_envelope_v02",
            "build_request_envelope_v02",
            "derive_request_envelope_v02",
            "submit_request_v02",
            "validate_response_v02",
        )
    )
    assert not hasattr(anchor_v02, "timestamp_service_uri")
    assert not hasattr(anchor_v02, "network_client")


def test_external_mappings_cannot_reassign_plan_policy_binding() -> None:
    plan, _, policy = _plan_policy()
    artifacts = plan.semantic_artifact_file_bytes
    assert type(artifacts) is MappingProxyType
    with pytest.raises(TypeError):
        artifacts["anchor_validation_policy_sha256"] = b"changed"  # type: ignore[index]
    assert artifacts["anchor_validation_policy_sha256"] == policy.canonical_json_bytes()
