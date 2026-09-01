from __future__ import annotations

import base64
import copy
import hashlib
import json
from pathlib import Path

import pytest

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_evidence_v01 as evidence_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v01 as plan_anchor_v01
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_request_v01 as request_v01
from tests.evaluation import test_fh1_external_anchor_rfc3161_plan_v01 as plan_fixture

FIXTURE_ROOT = Path(__file__).parents[1] / "fixtures" / "fh1_rfc3161_globalsign_canary_v01"
COLLECTED_AT = "2026-09-01T21:01:00.000000Z"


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


def _resign(payload: dict[str, object]) -> bytes:
    body = copy.deepcopy(payload)
    body.pop("evidence_bundle_body_sha256", None)
    result = dict(body)
    result["evidence_bundle_body_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def _certificate_chain() -> tuple[bytes, ...]:
    return (
        (FIXTURE_ROOT / "timestamp_token_signer.der").read_bytes(),
        (FIXTURE_ROOT / "signer_issuer.der").read_bytes(),
        (FIXTURE_ROOT / "timestamping_root.der").read_bytes(),
        (FIXTURE_ROOT / "trust_anchor.der").read_bytes(),
    )


def _crls() -> tuple[bytes, ...]:
    return (
        (FIXTURE_ROOT / "signer_issuer.crl").read_bytes(),
        (FIXTURE_ROOT / "intermediate_issuer.crl").read_bytes(),
        (FIXTURE_ROOT / "timestamp_root_issuer.crl").read_bytes(),
    )


def _context(
    label: str = "registered-validator-profile",
) -> tuple[
    object,
    object,
    object,
    object,
    request_v01.FH1RFC3161UnvalidatedTimestampRequestV01,
]:
    profile = plan_fixture._validator_profile(label)
    policy = plan_anchor_v01.build_fh1_rfc3161_anchor_validation_policy_v01(
        validator_profile=profile
    )
    plan = plan_fixture._plan(policy=policy)
    envelope = plan_anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(plan)
    request_raw = request_v01._timestamp_request_der(
        message_imprint=hashlib.sha256(envelope.canonical_json_bytes()).digest(),
        nonce_magnitude=bytes(range(1, plan_anchor_v01.MINIMUM_NONCE_OCTETS + 1)),
    )
    request = request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
        request_raw,
        plan=plan,
        envelope=envelope,
        policy=policy,
    )
    return profile, policy, plan, envelope, request


def _bundle(
    label: str = "registered-validator-profile",
) -> tuple[
    evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01,
    object,
    object,
    object,
    object,
    request_v01.FH1RFC3161UnvalidatedTimestampRequestV01,
]:
    profile, policy, plan, envelope, request = _context(label)
    bundle = evidence_v01.build_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
        plan=plan,  # type: ignore[arg-type]
        envelope=envelope,  # type: ignore[arg-type]
        policy=policy,  # type: ignore[arg-type]
        validator_profile=profile,  # type: ignore[arg-type]
        timestamp_request=request,
        timestamp_response_bytes=(FIXTURE_ROOT / "timestamp_response.tsr").read_bytes(),
        certificate_chain_der=_certificate_chain(),
        crl_der=_crls(),
        evidence_collected_at=COLLECTED_AT,
    )
    return bundle, profile, policy, plan, envelope, request


def test_public_fixture_has_exact_registered_four_certificate_chain() -> None:
    chain = _certificate_chain()
    assert tuple(hashlib.sha256(raw).hexdigest() for raw in chain) == (
        plan_anchor_v01.GLOBALSIGN_SIGNER_CERTIFICATE_SHA256,
        *plan_anchor_v01.GLOBALSIGN_INTERMEDIATE_CERTIFICATE_SHA256,
        plan_anchor_v01.GLOBALSIGN_TRUST_ANCHOR_CERTIFICATE_SHA256,
    )
    assert len(_crls()) == plan_anchor_v01.MAX_RFC3161_CRL_COUNT


def test_historical_public_request_is_a_permanent_strict_profile_negative() -> None:
    _, policy, plan, envelope, _ = _context()
    historical_request = (FIXTURE_ROOT / "historical_request.tsq").read_bytes()
    historical_response = (FIXTURE_ROOT / "timestamp_response.tsr").read_bytes()
    assert hashlib.sha256(historical_request).hexdigest() == (
        "700a1579c6253db42d86bdd92d8ea1c7eca11f046710f2046fac24650f4ff936"
    )
    assert hashlib.sha256(historical_response).hexdigest() == (
        "41a7824ecad0e34cc3d0d34913e164250db0bcd0491f8bbac48ce85fccd2c1d4"
    )
    with pytest.raises(request_v01.FH1ExternalAnchorRFC3161RequestV01Error):
        request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
            historical_request,
            plan=plan,  # type: ignore[arg-type]
            envelope=envelope,  # type: ignore[arg-type]
            policy=policy,  # type: ignore[arg-type]
        )


def test_bundle_is_deterministic_self_hashed_and_replayable() -> None:
    bundle, profile, policy, plan, envelope, request = _bundle()
    second, *_ = _bundle()
    raw = bundle.canonical_json_bytes()
    payload = json.loads(raw)
    binary = bundle.binary_evidence

    assert raw == second.canonical_json_bytes()
    assert len(raw) <= plan_anchor_v01.MAX_RFC3161_ANCHOR_EVIDENCE_BUNDLE_BYTES
    assert bundle.canonical_file_sha256 == hashlib.sha256(raw).hexdigest()
    assert set(payload) == evidence_v01._BUNDLE_KEYS
    assert (
        payload["request_envelope_file_sha256"]
        == hashlib.sha256(
            envelope.canonical_json_bytes()  # type: ignore[attr-defined]
        ).hexdigest()
    )
    assert payload["anchor_validation_policy_sha256"] == policy.canonical_file_sha256  # type: ignore[attr-defined]
    assert payload["validator_profile_sha256"] == profile.canonical_file_sha256  # type: ignore[attr-defined]
    assert payload["timestamp_request_der_sha256"] == request.der_sha256
    assert tuple(record["role"] for record in payload["certificate_chain"]) == (
        evidence_v01.CERTIFICATE_ROLES
    )
    assert tuple(record["role"] for record in payload["crls"]) == evidence_v01.CRL_ROLES
    assert binary["timestamp_request_der"] == request.der_bytes
    assert (
        binary["timestamp_response_bytes"] == (FIXTURE_ROOT / "timestamp_response.tsr").read_bytes()
    )
    assert binary["certificate_chain_der"] == _certificate_chain()
    assert binary["crl_der"] == _crls()
    body = dict(payload)
    observed = body.pop("evidence_bundle_body_sha256")
    assert observed == hashlib.sha256(_canonical(body)).hexdigest()
    loaded = evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
        raw,
        plan=plan,  # type: ignore[arg-type]
        envelope=envelope,  # type: ignore[arg-type]
        policy=policy,  # type: ignore[arg-type]
    )
    assert loaded.canonical_json_bytes() == raw


def test_bundle_has_no_validation_result_or_valid_issuing_api() -> None:
    bundle, *_ = _bundle()
    payload = json.loads(bundle.canonical_json_bytes())
    assert "validation_result" not in payload
    assert "anchored_at" not in payload
    assert not hasattr(evidence_v01, "validate_and_issue_fh1_rfc3161_plan_anchor_report_v01")


def test_bundle_is_factory_only_deeply_immutable_and_revalidates_its_seal() -> None:
    with pytest.raises(TypeError, match="factory-issued only"):
        evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01()
    bundle, *_ = _bundle()
    with pytest.raises(AttributeError, match="immutable"):
        bundle.extra = "x"  # type: ignore[attr-defined]
    with pytest.raises(TypeError):
        bundle.bindings["schema_version"] = "x"  # type: ignore[index]
    certificate_record = bundle.bindings["certificate_chain"][0]  # type: ignore[index]
    with pytest.raises(TypeError):
        certificate_record["role"] = "x"  # type: ignore[index]
    object.__setattr__(bundle, "_canonical_bytes", b"{}\n")
    with pytest.raises(evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error):
        bundle.canonical_json_bytes()


@pytest.mark.parametrize(
    "field",
    [
        "request_envelope_file_sha256",
        "anchor_validation_policy_sha256",
        "validator_profile_sha256",
    ],
)
def test_resigned_top_level_identity_change_fails_full_context_replay(field: str) -> None:
    bundle, _, policy, plan, envelope, _ = _bundle()
    payload = json.loads(bundle.canonical_json_bytes())
    payload[field] = "f" * 64
    if field == "validator_profile_sha256":
        payload[field] = hashlib.sha256(
            base64.b64decode(payload["validator_profile_base64"])
        ).hexdigest()
        payload["validator_profile_base64"] = base64.b64encode(
            plan_fixture._validator_profile("alternate").canonical_json_bytes()
        ).decode("ascii")
        payload[field] = hashlib.sha256(
            base64.b64decode(payload["validator_profile_base64"])
        ).hexdigest()
    with pytest.raises(evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error):
        evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
            _resign(payload),
            plan=plan,  # type: ignore[arg-type]
            envelope=envelope,  # type: ignore[arg-type]
            policy=policy,  # type: ignore[arg-type]
        )


def test_request_mutation_rejects_even_when_digest_and_bundle_hash_are_recomputed() -> None:
    bundle, _, policy, plan, envelope, _ = _bundle()
    payload = json.loads(bundle.canonical_json_bytes())
    request_raw = bytearray(base64.b64decode(payload["timestamp_request_der_base64"]))
    request_raw[-1] ^= 1
    payload["timestamp_request_der_base64"] = base64.b64encode(request_raw).decode("ascii")
    payload["timestamp_request_der_sha256"] = hashlib.sha256(request_raw).hexdigest()
    with pytest.raises(
        evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error,
        match="registered DER profile",
    ):
        evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
            _resign(payload),
            plan=plan,  # type: ignore[arg-type]
            envelope=envelope,  # type: ignore[arg-type]
            policy=policy,  # type: ignore[arg-type]
        )


def test_certificate_reorder_or_replacement_is_rejected() -> None:
    bundle, _, policy, plan, envelope, _ = _bundle()
    for attack in ("swap-records", "replace-bytes"):
        payload = json.loads(bundle.canonical_json_bytes())
        if attack == "swap-records":
            payload["certificate_chain"][0], payload["certificate_chain"][1] = (
                payload["certificate_chain"][1],
                payload["certificate_chain"][0],
            )
        else:
            payload["certificate_chain"][0]["der_base64"] = payload["certificate_chain"][1][
                "der_base64"
            ]
            payload["certificate_chain"][0]["der_sha256"] = payload["certificate_chain"][1][
                "der_sha256"
            ]
        with pytest.raises(evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error):
            evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
                _resign(payload),
                plan=plan,  # type: ignore[arg-type]
                envelope=envelope,  # type: ignore[arg-type]
                policy=policy,  # type: ignore[arg-type]
            )


def test_crl_reorder_is_rejected_by_issuer_and_authority_key_mapping() -> None:
    bundle, _, policy, plan, envelope, _ = _bundle()
    payload = json.loads(bundle.canonical_json_bytes())
    first = payload["crls"][0]
    second = payload["crls"][1]
    first["der_base64"], second["der_base64"] = second["der_base64"], first["der_base64"]
    first["der_sha256"], second["der_sha256"] = second["der_sha256"], first["der_sha256"]
    with pytest.raises(
        evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error,
        match="registered certificate path",
    ):
        evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
            _resign(payload),
            plan=plan,  # type: ignore[arg-type]
            envelope=envelope,  # type: ignore[arg-type]
            policy=policy,  # type: ignore[arg-type]
        )


def test_crl_signature_tamper_stays_explicitly_unvalidated() -> None:
    bundle, _, policy, plan, envelope, _ = _bundle()
    payload = json.loads(bundle.canonical_json_bytes())
    record = payload["crls"][0]
    crl_raw = bytearray(base64.b64decode(record["der_base64"]))
    crl_raw[-1] ^= 1
    record["der_base64"] = base64.b64encode(crl_raw).decode("ascii")
    record["der_sha256"] = hashlib.sha256(crl_raw).hexdigest()

    replayed = evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
        _resign(payload),
        plan=plan,  # type: ignore[arg-type]
        envelope=envelope,  # type: ignore[arg-type]
        policy=policy,  # type: ignore[arg-type]
    )
    assert type(replayed) is evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01
    assert "validation_result" not in replayed.bindings


def test_response_change_is_bound_but_remains_structural_not_validated() -> None:
    bundle, _, policy, plan, envelope, _ = _bundle()
    payload = json.loads(bundle.canonical_json_bytes())
    response = bytearray(base64.b64decode(payload["timestamp_response_bytes_base64"]))
    response[-1] ^= 1
    payload["timestamp_response_bytes_base64"] = base64.b64encode(response).decode("ascii")
    payload["timestamp_response_bytes_sha256"] = hashlib.sha256(response).hexdigest()
    changed_raw = _resign(payload)
    changed = evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
        changed_raw,
        plan=plan,  # type: ignore[arg-type]
        envelope=envelope,  # type: ignore[arg-type]
        policy=policy,  # type: ignore[arg-type]
    )
    assert changed.canonical_file_sha256 != bundle.canonical_file_sha256
    assert "validation_result" not in changed.bindings


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("timestamp_request_der_base64", "!!!!"),
        ("timestamp_response_bytes_base64", "YQ"),
        ("validator_profile_base64", ""),
    ],
)
def test_noncanonical_or_invalid_base64_is_rejected(field: str, value: str) -> None:
    bundle, _, policy, plan, envelope, _ = _bundle()
    payload = json.loads(bundle.canonical_json_bytes())
    payload[field] = value
    with pytest.raises(evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error):
        evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
            _resign(payload),
            plan=plan,  # type: ignore[arg-type]
            envelope=envelope,  # type: ignore[arg-type]
            policy=policy,  # type: ignore[arg-type]
        )


def test_builder_enforces_exact_tuple_shapes_and_binary_caps() -> None:
    profile, policy, plan, envelope, request = _context()
    common = {
        "plan": plan,
        "envelope": envelope,
        "policy": policy,
        "validator_profile": profile,
        "timestamp_request": request,
        "timestamp_response_bytes": (FIXTURE_ROOT / "timestamp_response.tsr").read_bytes(),
        "certificate_chain_der": _certificate_chain(),
        "crl_der": _crls(),
        "evidence_collected_at": COLLECTED_AT,
    }
    with pytest.raises(evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error, match="four-item"):
        evidence_v01.build_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
            **{**common, "certificate_chain_der": list(_certificate_chain())}  # type: ignore[arg-type]
        )
    with pytest.raises(evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error, match="three-item"):
        evidence_v01.build_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
            **{**common, "crl_der": _crls()[:2]}  # type: ignore[arg-type]
        )
    with pytest.raises(evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error, match="response"):
        evidence_v01.build_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
            **{
                **common,
                "timestamp_response_bytes": b"x"
                * (plan_anchor_v01.MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES + 1),
            }  # type: ignore[arg-type]
        )


def test_loader_rejects_noncanonical_unknown_duplicate_and_oversized_json() -> None:
    bundle, _, policy, plan, envelope, _ = _bundle()
    raw = bundle.canonical_json_bytes()
    with pytest.raises(TypeError, match="exact type bytes"):
        evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
            bytearray(raw),  # type: ignore[arg-type]
            plan=plan,  # type: ignore[arg-type]
            envelope=envelope,  # type: ignore[arg-type]
            policy=policy,  # type: ignore[arg-type]
        )
    for invalid in (
        b" " + raw,
        raw.replace(
            b'{"anchor_validation_policy_sha256":',
            b'{"schema_version":"x","anchor_validation_policy_sha256":',
            1,
        ),
        b"x" * (plan_anchor_v01.MAX_RFC3161_ANCHOR_EVIDENCE_BUNDLE_BYTES + 1),
    ):
        with pytest.raises(evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error):
            evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
                invalid,
                plan=plan,  # type: ignore[arg-type]
                envelope=envelope,  # type: ignore[arg-type]
                policy=policy,  # type: ignore[arg-type]
            )


def test_alternate_plan_policy_or_profile_cannot_replay_bundle() -> None:
    bundle, _, _, _, _, _ = _bundle("first")
    _, alternate_policy, alternate_plan, alternate_envelope, _ = _context("alternate")
    with pytest.raises(evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error):
        evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
            bundle.canonical_json_bytes(),
            plan=alternate_plan,  # type: ignore[arg-type]
            envelope=alternate_envelope,  # type: ignore[arg-type]
            policy=alternate_policy,  # type: ignore[arg-type]
        )


def test_plan_replacement_during_request_replay_is_detected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle, _, policy, plan, envelope, _ = _bundle()
    alternate_plan = plan_fixture._plan(
        policy=policy,  # type: ignore[arg-type]
        ledger_id="example.discovery.replaced",
    )
    original_replay = request_v01.load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01

    def replay_then_replace(*args: object, **kwargs: object) -> object:
        result = original_replay(*args, **kwargs)  # type: ignore[arg-type]
        for field in ("_manifest", "_lineage_plan_manifest_bytes", "_surrogate_v01_bundle"):
            object.__setattr__(plan, field, getattr(alternate_plan, field))
        return result

    monkeypatch.setattr(
        request_v01,
        "load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01",
        replay_then_replace,
    )
    with pytest.raises(evidence_v01.FH1ExternalAnchorRFC3161EvidenceV01Error):
        evidence_v01.load_and_replay_fh1_rfc3161_unvalidated_anchor_evidence_bundle_v01(
            bundle.canonical_json_bytes(),
            plan=plan,  # type: ignore[arg-type]
            envelope=envelope,  # type: ignore[arg-type]
            policy=policy,  # type: ignore[arg-type]
        )
