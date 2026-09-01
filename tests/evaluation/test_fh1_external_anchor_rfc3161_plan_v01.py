from __future__ import annotations

import copy
import hashlib
import json
from datetime import timedelta

import pytest

from cascade_pinn.evaluation import fh1_cadence_plan_v01 as plan_v01
from cascade_pinn.evaluation import fh1_cadence_plan_v02 as plan_v02
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v01 as anchor_v01
from tests.evaluation import test_fh1_cadence_plan_v02 as fixture_v02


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


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("ascii")).hexdigest()


def _validator_profile(
    label: str = "registered-validator-profile",
) -> anchor_v01.FH1RFC3161ValidatorProfileV01:
    return anchor_v01.build_fh1_rfc3161_validator_profile_v01(
        validator_source_file_sha256=_digest(f"{label}:source"),
        validator_release_manifest_file_sha256=_digest(f"{label}:release-manifest"),
        portable_runtime_lock_file_sha256=_digest(f"{label}:runtime-lock"),
        openssl_runtime_manifest_file_sha256=_digest(f"{label}:openssl-runtime-manifest"),
        openssl_executable_file_sha256=_digest(f"{label}:openssl"),
        openssl_config_file_sha256=_digest(f"{label}:openssl-config"),
        openssl_version="OpenSSL 3.5.5 test fixture",
        cryptography_version="46.0.7",
        python_version="3.13.12",
    )


def _policy(
    label: str = "registered-validator-profile",
) -> anchor_v01.FH1RFC3161AnchorValidationPolicyV01:
    return anchor_v01.build_fh1_rfc3161_anchor_validation_policy_v01(
        validator_profile=_validator_profile(label)
    )


def test_validator_profile_is_canonical_factory_only_and_self_hashed() -> None:
    first = _validator_profile()
    second = _validator_profile()
    raw = first.canonical_json_bytes()
    payload = json.loads(raw)

    assert raw == second.canonical_json_bytes()
    assert first.canonical_file_sha256 == hashlib.sha256(raw).hexdigest()
    assert set(payload) == anchor_v01._VALIDATOR_PROFILE_KEYS
    assert payload["validator_implementation_id"] == (
        anchor_v01.RFC3161_VALIDATOR_IMPLEMENTATION_ID
    )
    assert payload["cms_verification_backend"] == (anchor_v01.RFC3161_CMS_VERIFICATION_BACKEND)
    assert payload["x509_crl_verification_backend"] == (
        anchor_v01.RFC3161_X509_CRL_VERIFICATION_BACKEND
    )
    assert payload["network_retrieval_during_validation"] is False
    assert payload["machine_result_policy"] == anchor_v01.RFC3161_MACHINE_RESULT_POLICY
    assert payload["profile_assertion_scope"] == anchor_v01.RFC3161_PROFILE_ASSERTION_SCOPE
    assert payload["semantic_parser_id"] == anchor_v01.RFC3161_SEMANTIC_PARSER_ID
    assert payload["accepted_pki_statuses"] == list(anchor_v01.ACCEPTED_PKI_STATUSES)
    assert payload["require_tst_info_accuracy"] is True
    assert payload["maximum_gen_time_fractional_digits"] == (
        anchor_v01.MAXIMUM_GEN_TIME_FRACTIONAL_DIGITS
    )
    assert payload["response_encoding_profile"] == (anchor_v01.RFC3161_RESPONSE_ENCODING_PROFILE)
    body = dict(payload)
    observed = body.pop("validator_profile_body_sha256")
    assert observed == hashlib.sha256(_canonical(body)).hexdigest()
    assert len(raw) <= anchor_v01.MAX_RFC3161_VALIDATOR_PROFILE_BYTES
    with pytest.raises(TypeError, match="factory-issued only"):
        anchor_v01.FH1RFC3161ValidatorProfileV01()
    with pytest.raises(AttributeError, match="immutable"):
        first.extra = "x"  # type: ignore[attr-defined]
    with pytest.raises(TypeError):
        first.bindings["accepted_pki_statuses"] = (1,)  # type: ignore[index]


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("validator_implementation_id", "CALLER-SELECTED-VALIDATOR"),
        ("cms_verification_backend", "CALLER-SELECTED-CMS"),
        ("x509_crl_verification_backend", "CALLER-SELECTED-X509"),
        ("trust_material_profile", "SYSTEM-TRUST-STORE"),
        ("network_retrieval_during_validation", True),
        ("machine_result_policy", "POOL-ACROSS-MACHINES"),
        ("profile_assertion_scope", "SELF-ATTESTED-AS-VALID"),
        ("semantic_parser_id", "CALLER-SELECTED-PARSER"),
        ("request_algorithm_parameters_profile", "ABSENT-PARAMETERS"),
        ("accepted_pki_statuses", [0, 1]),
        ("require_tst_info_accuracy", False),
        ("maximum_gen_time_fractional_digits", 9),
        ("cms_verification_profile", "OPENSSL-EXIT-ONLY"),
        ("response_encoding_profile", "REENCODE-WHOLE-CMS"),
        ("certificate_path_profile", "SYSTEM-ALTERNATE-PATH"),
        ("embedded_certificate_profile", "ALLOW-EXTRAS"),
        ("revocation_profile", "ONLINE-BEST-EFFORT"),
        ("backend_execution_profile", "SHELL-STRING"),
        ("validator_source_file_sha256", "A" * 64),
        ("openssl_version", "OpenSSL\n3.5.5"),
    ],
)
def test_resigned_validator_profile_cannot_change_fixed_semantics_or_identity_shape(
    field: str, replacement: object
) -> None:
    payload = json.loads(_validator_profile().canonical_json_bytes())
    payload[field] = replacement
    with pytest.raises((TypeError, anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error)):
        anchor_v01.load_fh1_rfc3161_validator_profile_v01(
            _resign(payload, "validator_profile_body_sha256")
        )


def test_policy_binds_exact_complete_validator_profile_file() -> None:
    profile = _validator_profile()
    policy = anchor_v01.build_fh1_rfc3161_anchor_validation_policy_v01(validator_profile=profile)
    payload = json.loads(policy.canonical_json_bytes())
    assert payload["validator_profile_sha256"] == profile.canonical_file_sha256
    assert payload["validator_profile_schema_version"] == (
        anchor_v01.RFC3161_VALIDATOR_PROFILE_V01_SCHEMA_VERSION
    )
    with pytest.raises(TypeError, match="exact type FH1RFC3161ValidatorProfileV01"):
        anchor_v01.build_fh1_rfc3161_anchor_validation_policy_v01(
            validator_profile=object()  # type: ignore[arg-type]
        )


def _plan(
    *,
    policy: anchor_v01.FH1RFC3161AnchorValidationPolicyV01 | None = None,
    **updates: object,
) -> plan_v02.FH1CadencePlanBundleV02:
    registered = _policy() if policy is None else policy
    return fixture_v02._build_v02(
        anchor_validation_policy_artifact_bytes=registered.canonical_json_bytes(),
        **updates,
    )


def test_registered_policy_is_deterministic_exact_and_self_hashed() -> None:
    first = _policy()
    second = _policy()
    raw = first.canonical_json_bytes()
    payload = json.loads(raw)

    assert raw == second.canonical_json_bytes()
    assert first.canonical_file_sha256 == hashlib.sha256(raw).hexdigest()
    assert set(payload) == anchor_v01._POLICY_KEYS
    assert payload["provider_profile_id"] == anchor_v01.GLOBALSIGN_PROVIDER_PROFILE_ID
    assert payload["anchor_provider_id"] == anchor_v01.GLOBALSIGN_ANCHOR_PROVIDER_ID
    assert payload["timestamp_service_uri"] == anchor_v01.GLOBALSIGN_TIMESTAMP_SERVICE_URI
    assert payload["tsa_policy_oid"] == anchor_v01.GLOBALSIGN_TSA_POLICY_OID
    assert payload["message_imprint_algorithm_oid"] == anchor_v01.SHA256_OID
    assert payload["cms_digest_algorithm_oid"] == anchor_v01.SHA384_OID
    assert payload["cms_signature_algorithm_oid"] == anchor_v01.SHA384_WITH_RSA_OID
    assert payload["signer_certificate_sha256"] == (anchor_v01.GLOBALSIGN_SIGNER_CERTIFICATE_SHA256)
    assert tuple(payload["intermediate_certificate_sha256"]) == (
        anchor_v01.GLOBALSIGN_INTERMEDIATE_CERTIFICATE_SHA256
    )
    assert payload["trust_anchor_certificate_sha256"] == (
        anchor_v01.GLOBALSIGN_TRUST_ANCHOR_CERTIFICATE_SHA256
    )
    assert tuple(payload["crl_distribution_uris"]) == (anchor_v01.GLOBALSIGN_CRL_DISTRIBUTION_URIS)
    assert payload["nonce_generation_profile"] == anchor_v01.RFC3161_NONCE_GENERATION_PROFILE
    assert payload["minimum_nonce_octets"] == anchor_v01.MINIMUM_NONCE_OCTETS
    assert payload["maximum_nonce_octets"] == anchor_v01.MAXIMUM_NONCE_OCTETS
    assert payload["validator_profile_schema_version"] == (
        anchor_v01.RFC3161_VALIDATOR_PROFILE_V01_SCHEMA_VERSION
    )
    assert payload["require_ess_cert_id_v2"] is True
    assert payload["require_exclusive_timestamping_eku"] is True
    assert payload["maximum_timestamp_request_der_bytes"] == (
        anchor_v01.MAX_RFC3161_TIMESTAMP_REQUEST_DER_BYTES
    )
    assert payload["maximum_timestamp_response_bytes"] == (
        anchor_v01.MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES
    )
    assert payload["maximum_certificate_count"] == anchor_v01.MAX_RFC3161_CERTIFICATE_COUNT
    assert payload["maximum_certificate_der_bytes"] == (
        anchor_v01.MAX_RFC3161_CERTIFICATE_DER_BYTES
    )
    assert payload["maximum_certificate_chain_der_bytes"] == (
        anchor_v01.MAX_RFC3161_CERTIFICATE_CHAIN_DER_BYTES
    )
    assert payload["maximum_crl_count"] == anchor_v01.MAX_RFC3161_CRL_COUNT
    assert payload["maximum_crl_der_bytes"] == anchor_v01.MAX_RFC3161_CRL_DER_BYTES
    assert payload["maximum_crl_aggregate_der_bytes"] == (
        anchor_v01.MAX_RFC3161_CRL_AGGREGATE_DER_BYTES
    )
    assert payload["maximum_anchor_evidence_bundle_bytes"] == (
        anchor_v01.MAX_RFC3161_ANCHOR_EVIDENCE_BUNDLE_BYTES
    )
    body = dict(payload)
    observed_body = body.pop("anchor_policy_body_sha256")
    assert observed_body == hashlib.sha256(_canonical(body)).hexdigest()
    assert len(raw) <= anchor_v01.MAX_RFC3161_ANCHOR_POLICY_BYTES


def test_policy_is_factory_only_immutable_and_revalidates_its_seal() -> None:
    with pytest.raises(TypeError, match="factory-issued only"):
        anchor_v01.FH1RFC3161AnchorValidationPolicyV01()
    policy = _policy()
    with pytest.raises(AttributeError, match="immutable"):
        policy.extra = "x"  # type: ignore[attr-defined]
    object.__setattr__(policy, "_canonical_bytes", b"{}\n")
    with pytest.raises(anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error):
        policy.canonical_json_bytes()


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("provider_profile_id", "CALLER-SELECTED-PROVIDER"),
        ("anchor_provider_id", "CALLER_SELECTED_PROVIDER"),
        ("timestamp_service_uri", "http://example.invalid/tsa"),
        ("tsa_policy_oid", "1.2.3.4"),
        ("message_imprint_algorithm_oid", anchor_v01.SHA384_OID),
        ("cms_digest_algorithm_oid", anchor_v01.SHA256_OID),
        ("cms_signature_algorithm_oid", "1.2.840.113549.1.1.11"),
        ("signer_certificate_sha256", "d" * 64),
        ("trust_anchor_certificate_sha256", "f" * 64),
        ("revocation_profile", "ONLINE_BEST_EFFORT"),
        ("require_nonce", False),
        ("nonce_generation_profile", "CALLER-SELECTED-NONCE"),
        ("minimum_nonce_octets", 15),
        ("maximum_nonce_octets", 17),
        ("cert_req", False),
        ("require_ess_cert_id_v2", False),
        ("require_exclusive_timestamping_eku", False),
        ("maximum_accuracy_microseconds", 1_000_001),
        ("minimum_plan_anchor_lead_microseconds", 59_999_999),
        ("maximum_timestamp_request_der_bytes", 16_383),
        ("maximum_timestamp_response_bytes", 262_143),
        ("maximum_certificate_count", 5),
        ("maximum_certificate_der_bytes", 65_535),
        ("maximum_certificate_chain_der_bytes", 262_143),
        ("maximum_crl_count", 4),
        ("maximum_crl_der_bytes", 524_287),
        ("maximum_crl_aggregate_der_bytes", 1_572_863),
        ("maximum_anchor_evidence_bundle_bytes", 4_194_303),
        ("validator_profile_schema_version", "CALLER-SELECTED-VALIDATOR"),
        ("validator_profile_sha256", "A" * 64),
    ],
)
def test_resigned_policy_cannot_change_registered_trust_or_algorithms(
    field: str, replacement: object
) -> None:
    payload = json.loads(_policy().canonical_json_bytes())
    payload[field] = replacement
    raw = _resign(payload, "anchor_policy_body_sha256")
    with pytest.raises((TypeError, anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error)):
        anchor_v01.load_fh1_rfc3161_anchor_validation_policy_v01(raw)


def test_resigned_policy_cannot_change_chain_or_crl_sequence() -> None:
    payload = json.loads(_policy().canonical_json_bytes())
    payload["intermediate_certificate_sha256"] = list(
        reversed(payload["intermediate_certificate_sha256"])
    )
    with pytest.raises(
        anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error,
        match="intermediate certificate fingerprints",
    ):
        anchor_v01.load_fh1_rfc3161_anchor_validation_policy_v01(
            _resign(payload, "anchor_policy_body_sha256")
        )

    payload = json.loads(_policy().canonical_json_bytes())
    payload["crl_distribution_uris"] = list(reversed(payload["crl_distribution_uris"]))
    with pytest.raises(
        anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error,
        match="CRL distribution URIs",
    ):
        anchor_v01.load_fh1_rfc3161_anchor_validation_policy_v01(
            _resign(payload, "anchor_policy_body_sha256")
        )


def test_policy_loader_rejects_noncanonical_duplicate_unknown_and_bad_self_hash() -> None:
    raw = _policy().canonical_json_bytes()
    payload = json.loads(raw)

    with pytest.raises(TypeError, match="exact type bytes"):
        anchor_v01.load_fh1_rfc3161_anchor_validation_policy_v01(bytearray(raw))
    with pytest.raises(anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error, match="canonical"):
        anchor_v01.load_fh1_rfc3161_anchor_validation_policy_v01(b" " + raw)
    duplicate = raw.replace(
        b'{"anchor_policy_body_sha256":',
        b'{"schema_version":"x","anchor_policy_body_sha256":',
        1,
    )
    with pytest.raises(anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error, match="duplicate"):
        anchor_v01.load_fh1_rfc3161_anchor_validation_policy_v01(duplicate)
    payload["unknown"] = None
    with pytest.raises(anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error, match="key set"):
        anchor_v01.load_fh1_rfc3161_anchor_validation_policy_v01(_canonical(payload))
    payload = json.loads(raw)
    payload["anchor_policy_body_sha256"] = "0" * 64
    with pytest.raises(anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error, match="self-hash"):
        anchor_v01.load_fh1_rfc3161_anchor_validation_policy_v01(_canonical(payload))
    with pytest.raises(anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error, match="bounded"):
        anchor_v01.load_fh1_rfc3161_anchor_validation_policy_v01(
            b"x" * (anchor_v01.MAX_RFC3161_ANCHOR_POLICY_BYTES + 1)
        )


def test_validator_profile_loader_rejects_noncanonical_and_tampered_seal() -> None:
    profile = _validator_profile()
    raw = profile.canonical_json_bytes()
    with pytest.raises(TypeError, match="exact type bytes"):
        anchor_v01.load_fh1_rfc3161_validator_profile_v01(bytearray(raw))
    with pytest.raises(anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error, match="canonical"):
        anchor_v01.load_fh1_rfc3161_validator_profile_v01(b" " + raw)
    payload = json.loads(raw)
    payload["validator_profile_body_sha256"] = "0" * 64
    with pytest.raises(anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error, match="self-hash"):
        anchor_v01.load_fh1_rfc3161_validator_profile_v01(_canonical(payload))
    object.__setattr__(profile, "_canonical_bytes", b"{}\n")
    with pytest.raises(anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error):
        profile.canonical_json_bytes()


def test_plan_request_binds_exact_original_v02_file_policy_and_null_cut() -> None:
    policy = _policy()
    plan = _plan(policy=policy)
    envelope = anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(plan)
    raw = envelope.canonical_json_bytes()
    payload = json.loads(raw)
    plan_raw = plan.manifest.canonical_json_bytes()
    surrogate = plan_v02._bundle_parts(plan)[1]

    assert set(payload) == anchor_v01._ENVELOPE_KEYS
    assert payload["anchor_role"] == anchor_v01.PLAN_MANIFEST
    assert payload["subject_schema_version"] == (plan_v02.CADENCE_PLAN_MANIFEST_V02_SCHEMA_VERSION)
    assert payload["subject_file_sha256"] == hashlib.sha256(plan_raw).hexdigest()
    assert payload["subject_file_sha256"] != json.loads(plan_raw)["plan_manifest_body_sha256"]
    assert payload["subject_file_sha256"] != surrogate.manifest.canonical_file_sha256
    assert payload["anchor_validation_policy_sha256"] == policy.canonical_file_sha256
    assert payload["corpus_cut_at"] is None
    assert envelope.message_imprint_sha256 == hashlib.sha256(raw).hexdigest()
    body = dict(payload)
    observed_body = body.pop("request_envelope_body_sha256")
    assert observed_body == hashlib.sha256(_canonical(body)).hexdigest()


def test_request_is_factory_only_immutable_and_revalidates_its_seal() -> None:
    with pytest.raises(TypeError, match="factory-issued only"):
        anchor_v01.FH1RFC3161PlanAnchorRequestEnvelopeV01()
    envelope = anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(_plan())
    with pytest.raises(AttributeError, match="immutable"):
        envelope.extra = "x"  # type: ignore[attr-defined]
    object.__setattr__(envelope, "_canonical_bytes", b"{}\n")
    with pytest.raises(anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error):
        _ = envelope.message_imprint_sha256


def test_request_loader_is_structural_but_full_validation_rebuilds_plan_binding() -> None:
    policy = _policy()
    plan = _plan(policy=policy)
    raw = anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(
        plan
    ).canonical_json_bytes()
    loaded = anchor_v01.load_fh1_rfc3161_plan_anchor_request_envelope_v01(raw)
    assert loaded.canonical_json_bytes() == raw
    assert (
        anchor_v01.validate_fh1_rfc3161_plan_anchor_request_envelope_v01(
            raw, plan=plan
        ).canonical_json_bytes()
        == raw
    )

    alternate = _plan(policy=policy, ledger_id="alternate.discovery.ledger")
    with pytest.raises(
        anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error,
        match="differs from complete derivation",
    ):
        anchor_v01.validate_fh1_rfc3161_plan_anchor_request_envelope_v01(raw, plan=alternate)


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("anchor_role", "RECEIPT_CORPUS_CUT"),
        ("subject_schema_version", plan_v01.CADENCE_PLAN_MANIFEST_V01_SCHEMA_VERSION),
        ("subject_file_sha256", "f" * 64),
        ("anchor_validation_policy_sha256", "e" * 64),
        ("corpus_cut_at", "2026-09-02T00:00:00.000000Z"),
    ],
)
def test_resigned_request_cannot_change_role_subject_policy_or_cut(
    field: str, replacement: object
) -> None:
    raw = anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(
        _plan()
    ).canonical_json_bytes()
    payload = json.loads(raw)
    payload[field] = replacement
    changed = _resign(payload, "request_envelope_body_sha256")
    if field in {"subject_file_sha256", "anchor_validation_policy_sha256"}:
        loaded = anchor_v01.load_fh1_rfc3161_plan_anchor_request_envelope_v01(changed)
        assert loaded.canonical_json_bytes() == changed
        with pytest.raises(
            anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error,
            match="differs from complete derivation",
        ):
            anchor_v01.validate_fh1_rfc3161_plan_anchor_request_envelope_v01(changed, plan=_plan())
    else:
        with pytest.raises(anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error):
            anchor_v01.load_fh1_rfc3161_plan_anchor_request_envelope_v01(changed)


def test_generic_semantic_policy_cannot_be_reinterpreted_as_registered_policy() -> None:
    generic_plan = fixture_v02._build_v02()
    with pytest.raises(
        anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error,
        match="unexpected key set",
    ):
        anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(generic_plan)


def test_only_exact_v02_plan_bundle_is_accepted() -> None:
    with pytest.raises(TypeError, match="exact type FH1CadencePlanBundleV02"):
        anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(object())
    v01_plan = fixture_v02._build_v01(
        anchor_validation_policy_artifact_bytes=_policy().canonical_json_bytes()
    )
    with pytest.raises(TypeError, match="exact type FH1CadencePlanBundleV02"):
        anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(v01_plan)  # type: ignore[arg-type]


def test_declared_freeze_headroom_boundary_and_minus_one_microsecond() -> None:
    baseline = _plan()
    earliest = fixture_v02.datetime.fromisoformat(
        baseline.planned_slots[0]["earliest_start_at"][:-1] + "+00:00"
    )
    required = (
        anchor_v01.MAXIMUM_ACCURACY_MICROSECONDS + anchor_v01.MINIMUM_PLAN_ANCHOR_LEAD_MICROSECONDS
    )
    exact_freeze = fixture_v02._text(earliest - timedelta(microseconds=required))
    exact = _plan(declared_frozen_at=exact_freeze)
    anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(exact)

    too_late_freeze = fixture_v02._text(earliest - timedelta(microseconds=required - 1))
    too_late = _plan(declared_frozen_at=too_late_freeze)
    with pytest.raises(
        anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error,
        match="insufficient time",
    ):
        anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(too_late)


def test_request_derivation_does_not_materialize_public_slot_views(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = _plan()

    def forbidden(_self: object) -> object:
        raise AssertionError("request derivation must not materialize the public slot view")

    monkeypatch.setattr(
        plan_v02.FH1CadencePlanBundleV02,
        "planned_slots",
        property(forbidden),
    )
    monkeypatch.setattr(
        plan_v02.FH1CadencePlanBundleV02,
        "planned_slots_jsonl_bytes",
        property(forbidden),
    )
    anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(plan)


def test_valid_plan_replacement_during_derivation_is_detected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first_policy = _policy("first-validator")
    alternate_policy = _policy("alternate-validator")
    plan = _plan(policy=first_policy)
    alternate = _plan(policy=alternate_policy)
    original_loader = anchor_v01.load_fh1_rfc3161_anchor_validation_policy_v01

    def load_then_replace(raw: object) -> object:
        result = original_loader(raw)
        for field in (
            "_manifest",
            "_lineage_plan_manifest_bytes",
            "_surrogate_v01_bundle",
            "_provenance",
        ):
            object.__setattr__(plan, field, getattr(alternate, field))
        return result

    monkeypatch.setattr(
        anchor_v01,
        "load_fh1_rfc3161_anchor_validation_policy_v01",
        load_then_replace,
    )
    with pytest.raises(
        anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error,
        match="changed during request derivation",
    ):
        anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(plan)


def test_mapping_views_do_not_allow_binding_reassignment() -> None:
    policy = _policy()
    envelope = anchor_v01.derive_fh1_rfc3161_plan_anchor_request_envelope_v01(_plan(policy=policy))
    with pytest.raises(TypeError):
        policy.bindings["anchor_provider_id"] = "x"  # type: ignore[index]
    with pytest.raises(TypeError):
        envelope.bindings["anchor_role"] = "x"  # type: ignore[index]
