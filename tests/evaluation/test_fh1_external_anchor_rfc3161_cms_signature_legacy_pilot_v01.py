from __future__ import annotations

import inspect
import json
import os
import sys
from pathlib import Path
from types import MappingProxyType

import pytest

from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_cms_material_v01 as material_v01,
)
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_cms_signature_legacy_pilot_v01 as pilot_v01,
)
from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_runtime_identity_v01 as runtime_v01
from tests.evaluation import test_fh1_external_anchor_rfc3161_cms_material_v01 as material_fixture


def _digest(character: str) -> str:
    return character * 64


def _capture(marker: str = "a") -> dict[str, object]:
    return {
        "capture_sha256": _digest(marker),
        "release_manifest_file": {"sha256": _digest("1")},
        "runtime_manifest_file": {"sha256": _digest("2")},
        "portable_lock": {
            "status": "DRAFT_BYTES_FROZEN_NOT_STAGED",
            "admission_decision": "HOLD",
        },
        "runtime_manifest": {
            "components": {
                "machine_profile": {"profile_sha256": _digest("3")},
                "python": {"running_process": {"version": "3.13.12"}},
                "cryptography": {"metadata_version": "46.0.7"},
                "openssl": {
                    "executable": {"sha256": _digest("4")},
                    "config_entry": {"sha256": _digest("5")},
                },
            }
        },
    }


def _locator(tmp_path: Path) -> runtime_v01.FH1RFC3161RuntimeLocatorV01:
    release = tmp_path / "release"
    runtime = tmp_path / "runtime"
    release.mkdir(exist_ok=True)
    runtime.mkdir(exist_ok=True)
    return runtime_v01.build_fh1_rfc3161_runtime_locator_v01(
        release_root=str(release.resolve()),
        runtime_root=str(runtime.resolve()),
    )


def _observation(backend_id: str, status: str) -> dict[str, object]:
    reason_codes = {
        (pilot_v01.CRYPTOGRAPHY_BACKEND_ID, pilot_v01.BACKEND_ACCEPTED): (
            "SIGNATURE_ACCEPTED"
        ),
        (pilot_v01.CRYPTOGRAPHY_BACKEND_ID, pilot_v01.BACKEND_REJECTED): (
            "INVALID_SIGNATURE"
        ),
        (pilot_v01.OPENSSL_BACKEND_ID, pilot_v01.BACKEND_ACCEPTED): (
            "SIGNATURE_AND_CONTENT_ACCEPTED"
        ),
        (pilot_v01.OPENSSL_BACKEND_ID, pilot_v01.BACKEND_REJECTED): (
            "CMS_SIGNATURE_OR_CONTENT_REJECTED"
        ),
    }
    extra: dict[str, object] = {}
    if backend_id == pilot_v01.CRYPTOGRAPHY_BACKEND_ID and status in {
        pilot_v01.BACKEND_ACCEPTED,
        pilot_v01.BACKEND_REJECTED,
    }:
        extra["message_digest_binding_checked"] = True
    if backend_id == pilot_v01.OPENSSL_BACKEND_ID and status == pilot_v01.BACKEND_ACCEPTED:
        parts, _, _ = pilot_v01._material_source(
            material_fixture._bundle().canonical_json_bytes()
        )
        extra.update(
            {
                "return_code": 0,
                "stdout_octets": len(parts.tst_info_der),
                "stdout_sha256": pilot_v01._sha256(parts.tst_info_der),
                "stdout_exactly_matches_tst_info": True,
                "temporary_cleanup_succeeded": True,
            }
        )
    if backend_id == pilot_v01.OPENSSL_BACKEND_ID and status == pilot_v01.BACKEND_REJECTED:
        stderr = b"error:1700009E:CMS routines:verification failure\n"
        extra.update(
            {
                "return_code": 32,
                "stderr_octets": len(stderr),
                "stderr_sha256": pilot_v01._sha256(stderr),
                "stderr_error_codes": ["1700009E"],
                "temporary_cleanup_succeeded": True,
            }
        )
    return pilot_v01._backend_observation(
        backend_id=backend_id,
        status=status,
        reason_code=reason_codes.get((backend_id, status), f"TEST_{status}"),
        extra=extra,
    )


def _patch_capture(monkeypatch: pytest.MonkeyPatch, *captures: object) -> list[str]:
    calls: list[str] = []
    iterator = iter(captures or (_capture(), _capture()))

    def capture(_locator: object) -> dict[str, object]:
        calls.append("capture")
        value = next(iterator)
        if isinstance(value, BaseException):
            raise value
        assert isinstance(value, dict)
        return value

    monkeypatch.setattr(pilot_v01._runtime_v01, "_capture", capture)
    return calls


def _patch_backends(
    monkeypatch: pytest.MonkeyPatch,
    *,
    cryptography_status: str,
    openssl_status: str,
) -> list[str]:
    calls: list[str] = []

    def cryptography_backend(
        _parts: object, *, expected_message_digest_hex: str
    ) -> dict[str, object]:
        assert len(expected_message_digest_hex) == 96
        calls.append("cryptography")
        return _observation(pilot_v01.CRYPTOGRAPHY_BACKEND_ID, cryptography_status)

    def openssl_backend(_parts: object, *, runtime_locator: object) -> dict[str, object]:
        assert type(runtime_locator) is runtime_v01.FH1RFC3161RuntimeLocatorV01
        calls.append("openssl")
        return _observation(pilot_v01.OPENSSL_BACKEND_ID, openssl_status)

    monkeypatch.setattr(pilot_v01, "_cryptography_backend", cryptography_backend)
    monkeypatch.setattr(pilot_v01, "_openssl_backend", openssl_backend)
    return calls


@pytest.mark.parametrize(
    ("cryptography_status", "openssl_status", "expected"),
    (
        (
            pilot_v01.BACKEND_ACCEPTED,
            pilot_v01.BACKEND_ACCEPTED,
            pilot_v01.BOTH_ACCEPTED_SIGNATURE_ONLY,
        ),
        (
            pilot_v01.BACKEND_REJECTED,
            pilot_v01.BACKEND_REJECTED,
            pilot_v01.BOTH_REJECTED_SIGNATURE_ONLY,
        ),
        (
            pilot_v01.BACKEND_ACCEPTED,
            pilot_v01.BACKEND_REJECTED,
            pilot_v01.BACKEND_DISAGREEMENT,
        ),
        (
            pilot_v01.BACKEND_REJECTED,
            pilot_v01.BACKEND_ACCEPTED,
            pilot_v01.BACKEND_DISAGREEMENT,
        ),
        (
            pilot_v01.BACKEND_INDETERMINATE,
            pilot_v01.BACKEND_ACCEPTED,
            pilot_v01.INDETERMINATE,
        ),
    ),
)
def test_exact_four_state_classifier_and_permanent_nonqualification(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cryptography_status: str,
    openssl_status: str,
    expected: str,
) -> None:
    capture_calls = _patch_capture(monkeypatch, _capture(), _capture())
    backend_calls = _patch_backends(
        monkeypatch,
        cryptography_status=cryptography_status,
        openssl_status=openssl_status,
    )
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=material_fixture._bundle(),
        runtime_locator=_locator(tmp_path),
    )

    payload = json.loads(pilot.canonical_json_bytes())
    assert pilot.overall_status == expected
    assert capture_calls == ["capture", "capture"]
    assert backend_calls == ["cryptography", "openssl"]
    assert payload["runtime"]["post_capture_attempted"] is True
    assert payload["runtime"]["post_capture_succeeded"] is True
    assert payload["runtime"]["pre_post_identity_equal"] is True
    qualification = payload["qualification"]
    assert all(
        qualification[field] is False
        for field in qualification
        if field != "failure_codes"
    )
    assert "UNQUALIFIED_EXPLORATORY_PILOT" in qualification["failure_codes"]
    assert "LEGACY_V01_PROFILE_INCOMPATIBLE" in qualification["failure_codes"]
    assert pilot.canonical_json_bytes().endswith(b"\n")
    assert len(pilot.sha256) == 64


def test_historical_canary_cryptography_backend_really_accepts() -> None:
    bundle = material_fixture._bundle()
    parts, bindings, expected_digest = pilot_v01._material_source(bundle.canonical_json_bytes())
    observed = pilot_v01._cryptography_backend(
        parts,
        expected_message_digest_hex=expected_digest,
    )

    assert observed["status"] == pilot_v01.BACKEND_ACCEPTED, observed
    assert observed["reason_code"] == "SIGNATURE_ACCEPTED"
    assert observed["padding"] == "PKCS1V15"
    assert observed["hash_algorithm"] == "SHA384"
    assert observed["prehashed"] is False
    assert bindings["cms_verification_material_sha256"] == (
        "e5cf3c6b201576dab301f153ce211f668aa7b65d383b1f507dd03ee1c10812ba"
    )


def test_cryptography_signature_bitflip_is_a_determinate_rejection() -> None:
    bundle = material_fixture._bundle()
    parts, _, expected_digest = pilot_v01._material_source(bundle.canonical_json_bytes())
    changed_signature = bytes([parts.cms_signature_octets[0] ^ 1]) + parts.cms_signature_octets[1:]
    changed = material_v01._CMSMaterialParts(
        cms_content_info_ber=parts.cms_content_info_ber,
        cms_signature_octets=changed_signature,
        tst_info_der=parts.tst_info_der,
        cms_signed_attributes_der_for_signature=parts.cms_signed_attributes_der_for_signature,
        timestamp_token_signer_certificate_der=parts.timestamp_token_signer_certificate_der,
    )

    observed = pilot_v01._cryptography_backend(
        changed,
        expected_message_digest_hex=expected_digest,
    )
    assert observed["status"] == pilot_v01.BACKEND_REJECTED
    assert observed["reason_code"] == "INVALID_SIGNATURE"


def test_message_digest_mismatch_is_indeterminate_before_signature_acceptance() -> None:
    parts, _, _ = pilot_v01._material_source(material_fixture._bundle().canonical_json_bytes())
    observed = pilot_v01._cryptography_backend(
        parts,
        expected_message_digest_hex="0" * 96,
    )
    assert observed["status"] == pilot_v01.BACKEND_INDETERMINATE
    assert observed["reason_code"] == "TST_INFO_MESSAGE_DIGEST_BINDING_MISMATCH"


def test_pre_capture_failure_starts_neither_material_nor_backend(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_capture(monkeypatch, RuntimeError("pre failed"))
    material_calls: list[str] = []

    def material_source(_raw: bytes) -> object:
        material_calls.append("material")
        raise AssertionError("must not run")

    monkeypatch.setattr(pilot_v01, "_material_source", material_source)
    with pytest.raises(
        pilot_v01.FH1ExternalAnchorRFC3161LegacyPilotV01Error,
        match="PRE_CAPTURE_RUNTIMEERROR",
    ):
        pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
            evidence_bundle=material_fixture._bundle(),
            runtime_locator=_locator(tmp_path),
        )
    assert material_calls == []


def test_material_failure_still_attempts_post_capture_and_seals_indeterminate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture_calls = _patch_capture(monkeypatch, _capture(), _capture())

    def fail_material(_raw: bytes) -> object:
        raise RuntimeError("material failed")

    monkeypatch.setattr(pilot_v01, "_material_source", fail_material)
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=material_fixture._bundle(),
        runtime_locator=_locator(tmp_path),
    )

    assert capture_calls == ["capture", "capture"]
    assert pilot.overall_status == pilot_v01.INDETERMINATE
    assert pilot.bindings["source"]["material_replayed"] is False
    assert set(pilot.bindings["backends"]["cryptography"]) == (
        pilot_v01._CRYPTOGRAPHY_BACKEND_FIELDS
    )
    assert set(pilot.bindings["backends"]["openssl"]) == (
        pilot_v01._OPENSSL_BACKEND_FIELDS
    )
    backend_payload = json.loads(pilot.canonical_json_bytes())["backends"]
    assert backend_payload["cryptography"] == pilot_v01._not_attempted(
        pilot_v01.CRYPTOGRAPHY_BACKEND_ID
    )
    assert backend_payload["openssl"] == pilot_v01._not_attempted(
        pilot_v01.OPENSSL_BACKEND_ID
    )
    assert "MATERIAL_REPLAY_RUNTIMEERROR" in pilot.bindings["qualification"]["failure_codes"]


def test_actual_invalid_evidence_replay_seals_indeterminate_after_post_capture(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture_calls = _patch_capture(monkeypatch, _capture(), _capture())
    bundle = material_fixture._bundle()
    object.__setattr__(bundle, "_canonical_bytes", bundle._canonical_bytes + b" ")
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=bundle,
        runtime_locator=_locator(tmp_path),
    )
    assert capture_calls == ["capture", "capture"]
    assert pilot.overall_status == pilot_v01.INDETERMINATE
    assert pilot.bindings["source"]["material_replayed"] is False
    assert any(
        code.startswith("MATERIAL_REPLAY_")
        for code in pilot.bindings["qualification"]["failure_codes"]
    )


def test_post_capture_failure_forces_indeterminate_after_both_backends(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture_calls = _patch_capture(monkeypatch, _capture(), RuntimeError("post failed"))
    backend_calls = _patch_backends(
        monkeypatch,
        cryptography_status=pilot_v01.BACKEND_ACCEPTED,
        openssl_status=pilot_v01.BACKEND_ACCEPTED,
    )
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=material_fixture._bundle(),
        runtime_locator=_locator(tmp_path),
    )

    assert capture_calls == ["capture", "capture"]
    assert backend_calls == ["cryptography", "openssl"]
    assert pilot.overall_status == pilot_v01.INDETERMINATE
    assert pilot.bindings["runtime"]["post_capture_succeeded"] is False
    assert "POST_CAPTURE_RUNTIMEERROR" in pilot.bindings["qualification"]["failure_codes"]


def test_malformed_post_capture_is_normalized_to_indeterminate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_capture(monkeypatch, _capture(), {"capture_sha256": _digest("b")})
    _patch_backends(
        monkeypatch,
        cryptography_status=pilot_v01.BACKEND_ACCEPTED,
        openssl_status=pilot_v01.BACKEND_ACCEPTED,
    )
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=material_fixture._bundle(),
        runtime_locator=_locator(tmp_path),
    )
    assert pilot.overall_status == pilot_v01.INDETERMINATE
    assert pilot.bindings["runtime"]["post_capture_succeeded"] is False
    assert "POST_CAPTURE_KEYERROR" in pilot.bindings["qualification"]["failure_codes"]


def test_pre_post_capture_drift_forces_indeterminate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_capture(monkeypatch, _capture("a"), _capture("b"))
    _patch_backends(
        monkeypatch,
        cryptography_status=pilot_v01.BACKEND_ACCEPTED,
        openssl_status=pilot_v01.BACKEND_ACCEPTED,
    )
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=material_fixture._bundle(),
        runtime_locator=_locator(tmp_path),
    )
    assert pilot.overall_status == pilot_v01.INDETERMINATE
    assert pilot.bindings["runtime"]["pre_post_identity_equal"] is False
    assert "PRE_POST_RUNTIME_IDENTITY_DRIFT" in (
        pilot.bindings["qualification"]["failure_codes"]
    )


def test_live_evidence_drift_is_recorded_in_a_self_contained_indeterminate_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_capture(monkeypatch, _capture(), _capture())
    bundle = material_fixture._bundle()
    original = bundle._canonical_bytes
    monkeypatch.setattr(
        pilot_v01,
        "_cryptography_backend",
        lambda _parts, *, expected_message_digest_hex: _observation(
            pilot_v01.CRYPTOGRAPHY_BACKEND_ID,
            pilot_v01.BACKEND_ACCEPTED,
        ),
    )

    def mutate_source(_parts: object, *, runtime_locator: object) -> dict[str, object]:
        object.__setattr__(bundle, "_canonical_bytes", original + b" ")
        return _observation(pilot_v01.OPENSSL_BACKEND_ID, pilot_v01.BACKEND_ACCEPTED)

    monkeypatch.setattr(pilot_v01, "_openssl_backend", mutate_source)
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=bundle,
        runtime_locator=_locator(tmp_path),
    )
    assert pilot.overall_status == pilot_v01.INDETERMINATE
    assert pilot.bindings["runtime"]["evidence_unchanged"] is False
    assert "EVIDENCE_DRIFT" in pilot.bindings["qualification"]["failure_codes"]
    assert pilot._evidence_raw == original


def test_live_locator_drift_is_recorded_in_a_self_contained_indeterminate_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_capture(monkeypatch, _capture(), _capture())
    locator = _locator(tmp_path)
    original_seal = locator._seal
    monkeypatch.setattr(
        pilot_v01,
        "_cryptography_backend",
        lambda _parts, *, expected_message_digest_hex: _observation(
            pilot_v01.CRYPTOGRAPHY_BACKEND_ID,
            pilot_v01.BACKEND_ACCEPTED,
        ),
    )

    def mutate_locator(_parts: object, *, runtime_locator: object) -> dict[str, object]:
        object.__setattr__(locator, "_seal", "0" * 64)
        return _observation(pilot_v01.OPENSSL_BACKEND_ID, pilot_v01.BACKEND_ACCEPTED)

    monkeypatch.setattr(pilot_v01, "_openssl_backend", mutate_locator)
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=material_fixture._bundle(),
        runtime_locator=locator,
    )
    assert pilot.overall_status == pilot_v01.INDETERMINATE
    assert pilot.bindings["runtime"]["locator_unchanged"] is False
    assert "LOCATOR_DRIFT" in pilot.bindings["qualification"]["failure_codes"]
    assert pilot._locator_seal == original_seal


def test_backend_exception_is_normalized_and_post_capture_is_attempted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture_calls = _patch_capture(monkeypatch, _capture(), _capture())
    monkeypatch.setattr(
        pilot_v01,
        "_cryptography_backend",
        lambda _parts, *, expected_message_digest_hex: _observation(
            pilot_v01.CRYPTOGRAPHY_BACKEND_ID,
            pilot_v01.BACKEND_ACCEPTED,
        ),
    )

    def fail_openssl(_parts: object, *, runtime_locator: object) -> object:
        raise RuntimeError("backend failed")

    monkeypatch.setattr(pilot_v01, "_openssl_backend", fail_openssl)
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=material_fixture._bundle(),
        runtime_locator=_locator(tmp_path),
    )
    assert capture_calls == ["capture", "capture"]
    assert pilot.overall_status == pilot_v01.INDETERMINATE
    assert pilot.bindings["backends"]["openssl"]["reason_code"] == "OPENSSL_RUNTIMEERROR"


def test_factory_surface_rejects_injection_and_direct_construction(tmp_path: Path) -> None:
    signature = inspect.signature(pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01)
    assert tuple(signature.parameters) == ("evidence_bundle", "runtime_locator")
    assert all(
        item.kind is inspect.Parameter.KEYWORD_ONLY
        for item in signature.parameters.values()
    )
    with pytest.raises(TypeError):
        pilot_v01.FH1RFC3161NonAuthorizingLegacyCMSSignaturePilotV01()
    with pytest.raises(TypeError):
        pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(  # type: ignore[misc]
            material_fixture._bundle(),
            _locator(tmp_path),
        )
    with pytest.raises(TypeError, match="unexpected keyword"):
        pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
            evidence_bundle=material_fixture._bundle(),
            runtime_locator=_locator(tmp_path),
            argv=("openssl", "cms"),  # type: ignore[call-arg]
        )


def test_exact_input_types_and_factory_provenance_fail_before_capture(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture_calls = _patch_capture(monkeypatch, _capture(), _capture())
    locator = _locator(tmp_path)
    with pytest.raises(TypeError, match="evidence_bundle must have exact type"):
        pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
            evidence_bundle=object(),  # type: ignore[arg-type]
            runtime_locator=locator,
        )
    forged_evidence = object.__new__(
        material_fixture.evidence_v01.FH1RFC3161UnvalidatedAnchorEvidenceBundleV01
    )
    with pytest.raises(
        pilot_v01.FH1ExternalAnchorRFC3161LegacyPilotV01Error,
        match="EVIDENCE_PROVENANCE",
    ):
        pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
            evidence_bundle=forged_evidence,
            runtime_locator=locator,
        )
    with pytest.raises(TypeError, match="runtime_locator must have exact type"):
        pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
            evidence_bundle=material_fixture._bundle(),
            runtime_locator=object(),  # type: ignore[arg-type]
        )
    assert capture_calls == []


def test_sealed_result_is_immutable_and_detects_snapshot_tampering(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_capture(monkeypatch, _capture(), _capture())
    _patch_backends(
        monkeypatch,
        cryptography_status=pilot_v01.BACKEND_ACCEPTED,
        openssl_status=pilot_v01.BACKEND_ACCEPTED,
    )
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=material_fixture._bundle(),
        runtime_locator=_locator(tmp_path),
    )
    assert type(pilot.bindings) is MappingProxyType
    assert type(pilot.bindings["qualification"]) is MappingProxyType
    assert type(pilot.bindings["qualification"]["failure_codes"]) is tuple
    with pytest.raises(AttributeError):
        pilot._canonical_bytes = b"{}\n"  # type: ignore[misc]

    original = pilot._canonical_bytes
    object.__setattr__(pilot, "_canonical_bytes", b"{}\n")
    with pytest.raises(pilot_v01.FH1ExternalAnchorRFC3161LegacyPilotV01Error):
        _ = pilot.bindings
    object.__setattr__(pilot, "_canonical_bytes", original)
    assert pilot.overall_status == pilot_v01.BOTH_ACCEPTED_SIGNATURE_ONLY

    source_raw = pilot._evidence_raw
    object.__setattr__(pilot, "_evidence_raw", source_raw + b" ")
    with pytest.raises(
        pilot_v01.FH1ExternalAnchorRFC3161LegacyPilotV01Error,
        match="EVIDENCE_SNAPSHOT|PILOT_SEAL",
    ):
        _ = pilot.bindings
    object.__setattr__(pilot, "_evidence_raw", source_raw)

    locator_seal = pilot._locator_seal
    object.__setattr__(pilot, "_locator_seal", "0" * 64)
    with pytest.raises(pilot_v01.FH1ExternalAnchorRFC3161LegacyPilotV01Error):
        _ = pilot.bindings
    object.__setattr__(pilot, "_locator_seal", locator_seal)


def test_result_validator_rejects_resigned_extra_authority_and_missing_blocker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_capture(monkeypatch, _capture(), _capture())
    _patch_backends(
        monkeypatch,
        cryptography_status=pilot_v01.BACKEND_ACCEPTED,
        openssl_status=pilot_v01.BACKEND_ACCEPTED,
    )
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=material_fixture._bundle(),
        runtime_locator=_locator(tmp_path),
    )
    payload = json.loads(pilot.canonical_json_bytes())
    payload["qualification"]["external_anchor_valid"] = True
    with pytest.raises(
        pilot_v01.FH1ExternalAnchorRFC3161LegacyPilotV01Error,
        match="QUALIFICATION",
    ):
        pilot_v01._validate_result_bytes(pilot_v01._resign(payload))

    payload = json.loads(pilot.canonical_json_bytes())
    payload["qualification"]["failure_codes"].remove("LEGACY_V01_PROFILE_INCOMPATIBLE")
    with pytest.raises(
        pilot_v01.FH1ExternalAnchorRFC3161LegacyPilotV01Error,
        match="QUALIFICATION",
    ):
        pilot_v01._validate_result_bytes(pilot_v01._resign(payload))


@pytest.mark.parametrize(
    "mutation",
    (
        "cryptography_extra_key",
        "cryptography_missing_key",
        "cryptography_wrong_reason",
        "cryptography_binding_unchecked",
        "cryptography_indeterminate_with_accept_reason",
        "openssl_extra_key",
        "openssl_wrong_return_code",
        "openssl_stdout_not_exact",
        "openssl_timeout",
        "openssl_cleanup_failed",
        "openssl_stdout_identity_drift",
        "openssl_indeterminate_with_accept_reason",
        "openssl_shell_integer",
        "openssl_inherited_environment_integer",
        "openssl_timeout_integer",
        "openssl_cap_without_overflow",
        "openssl_nonempty_with_empty_hash",
        "unreplayed_source_with_attempted_backends",
    ),
)
def test_result_validator_rejects_resigned_backend_acceptance_contradictions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    _patch_capture(monkeypatch, _capture(), _capture())
    _patch_backends(
        monkeypatch,
        cryptography_status=pilot_v01.BACKEND_ACCEPTED,
        openssl_status=pilot_v01.BACKEND_ACCEPTED,
    )
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=material_fixture._bundle(),
        runtime_locator=_locator(tmp_path),
    )
    payload = json.loads(pilot.canonical_json_bytes())
    cryptography = payload["backends"]["cryptography"]
    openssl = payload["backends"]["openssl"]
    if mutation == "cryptography_extra_key":
        cryptography["unexpected"] = False
    elif mutation == "cryptography_missing_key":
        del cryptography["padding"]
    elif mutation == "cryptography_wrong_reason":
        cryptography["reason_code"] = "INVALID_SIGNATURE"
    elif mutation == "cryptography_binding_unchecked":
        cryptography["message_digest_binding_checked"] = False
    elif mutation == "cryptography_indeterminate_with_accept_reason":
        cryptography["status"] = pilot_v01.BACKEND_INDETERMINATE
        payload["overall_status"] = pilot_v01.INDETERMINATE
    elif mutation == "openssl_extra_key":
        openssl["unexpected"] = False
    elif mutation == "openssl_wrong_return_code":
        openssl["return_code"] = 32
    elif mutation == "openssl_stdout_not_exact":
        openssl["stdout_exactly_matches_tst_info"] = False
    elif mutation == "openssl_timeout":
        openssl["timed_out"] = True
    elif mutation == "openssl_cleanup_failed":
        openssl["temporary_cleanup_succeeded"] = False
    elif mutation == "openssl_stdout_identity_drift":
        openssl["stdout_sha256"] = "0" * 64
    elif mutation == "openssl_indeterminate_with_accept_reason":
        openssl["status"] = pilot_v01.BACKEND_INDETERMINATE
        payload["overall_status"] = pilot_v01.INDETERMINATE
    elif mutation == "openssl_shell_integer":
        openssl["shell"] = 0
    elif mutation == "openssl_inherited_environment_integer":
        openssl["inherited_environment"] = 0
    elif mutation == "openssl_timeout_integer":
        openssl["timeout_seconds"] = 10
    elif mutation == "openssl_cap_without_overflow":
        openssl["stderr_octets"] = pilot_v01.OPENSSL_STDERR_CAP_BYTES + 1
        openssl["stderr_sha256"] = "1" * 64
    elif mutation == "openssl_nonempty_with_empty_hash":
        openssl["stderr_octets"] = 1
    elif mutation == "unreplayed_source_with_attempted_backends":
        payload["source"] = {
            "evidence_bundle_sha256": payload["source"]["evidence_bundle_sha256"],
            "material_replayed": False,
        }
        payload["overall_status"] = pilot_v01.INDETERMINATE
    else:  # pragma: no cover - parametrization is closed above
        raise AssertionError(mutation)
    with pytest.raises(
        pilot_v01.FH1ExternalAnchorRFC3161LegacyPilotV01Error,
        match="BACKENDS",
    ):
        pilot_v01._validate_result_bytes(pilot_v01._resign(payload))


@pytest.mark.parametrize(
    "mutation",
    (
        "wrong_reason",
        "wrong_return_code",
        "empty_error_codes",
        "unregistered_error_code",
        "timeout",
        "execution_error",
        "cleanup_failed",
    ),
)
def test_result_validator_rejects_resigned_openssl_rejection_contradictions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    _patch_capture(monkeypatch, _capture(), _capture())
    _patch_backends(
        monkeypatch,
        cryptography_status=pilot_v01.BACKEND_REJECTED,
        openssl_status=pilot_v01.BACKEND_REJECTED,
    )
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=material_fixture._bundle(),
        runtime_locator=_locator(tmp_path),
    )
    payload = json.loads(pilot.canonical_json_bytes())
    openssl = payload["backends"]["openssl"]
    if mutation == "wrong_reason":
        openssl["reason_code"] = "OPENSSL_FAILURE_NOT_UNAMBIGUOUS"
    elif mutation == "wrong_return_code":
        openssl["return_code"] = 1
    elif mutation == "empty_error_codes":
        openssl["stderr_error_codes"] = []
    elif mutation == "unregistered_error_code":
        openssl["stderr_error_codes"] = ["07800069"]
    elif mutation == "timeout":
        openssl["timed_out"] = True
    elif mutation == "execution_error":
        openssl["execution_error_code"] = "OPENSSL_PROCESS_NOT_TERMINATED"
    elif mutation == "cleanup_failed":
        openssl["temporary_cleanup_succeeded"] = False
    else:  # pragma: no cover - parametrization is closed above
        raise AssertionError(mutation)
    with pytest.raises(
        pilot_v01.FH1ExternalAnchorRFC3161LegacyPilotV01Error,
        match="BACKENDS",
    ):
        pilot_v01._validate_result_bytes(pilot_v01._resign(payload))


@pytest.mark.parametrize(
    ("capture", "expected"),
    (
        (
            pilot_v01._ProcessCapture(
                32,
                b"",
                b"error:1700009E:CMS routines:CMS_SignerInfo_verify:verification failure\n",
                False,
                False,
                False,
                None,
            ),
            True,
        ),
        (
            pilot_v01._ProcessCapture(
                32,
                b"",
                b"error:1700009E:verification failure\nerror:07800069:provider failure\n",
                False,
                False,
                False,
                None,
            ),
            False,
        ),
        (
            pilot_v01._ProcessCapture(1, b"", b"configuration error", False, False, False, None),
            False,
        ),
    ),
)
def test_openssl_rejection_requires_the_exact_bounded_error_set(
    capture: pilot_v01._ProcessCapture,
    expected: bool,
) -> None:
    assert pilot_v01._openssl_rejection_is_unambiguous(capture) is expected


def _openssl_locator(tmp_path: Path) -> runtime_v01.FH1RFC3161RuntimeLocatorV01:
    release = tmp_path / "release"
    runtime = tmp_path / "runtime"
    (runtime / "openssl" / "bin").mkdir(parents=True)
    (runtime / "openssl" / "config").mkdir(parents=True)
    (runtime / "openssl" / "lib" / "ossl-modules").mkdir(parents=True)
    release.mkdir()
    (runtime / "openssl" / "bin" / "openssl").write_bytes(b"synthetic")
    (runtime / "openssl" / "config" / "openssl.cnf").write_bytes(b"openssl_conf = init\n")
    return runtime_v01.build_fh1_rfc3161_runtime_locator_v01(
        release_root=str(release.resolve()),
        runtime_root=str(runtime.resolve()),
    )


def test_openssl_argv_and_environment_are_instantiated_from_one_fixed_template() -> None:
    argv = pilot_v01._build_openssl_argv(
        executable="/runtime/openssl/bin/openssl",
        config="/runtime/openssl/config/openssl.cnf",
        providers="/runtime/openssl/lib/ossl-modules",
        token="/tmp/private/token.der",
        signer="/tmp/private/signer.pem",
    )
    assert argv == (
        "/runtime/openssl/bin/openssl",
        "cms",
        "-config",
        "/runtime/openssl/config/openssl.cnf",
        "-provider-path",
        "/runtime/openssl/lib/ossl-modules",
        "-provider",
        "default",
        "-propquery",
        "provider=default",
        "-verify",
        "-binary",
        "-inform",
        "DER",
        "-in",
        "/tmp/private/token.der",
        "-certfile",
        "/tmp/private/signer.pem",
        "-nointern",
        "-noverify",
        "-no-CAfile",
        "-no-CApath",
        "-no-CAstore",
        "-verify_retcode",
    )
    assert not pilot_v01._FORBIDDEN_OPENSSL_FLAGS.intersection(argv)
    env = pilot_v01._build_openssl_env(
        config="/runtime/openssl/config/openssl.cnf",
        providers="/runtime/openssl/lib/ossl-modules",
        library="/runtime/openssl/lib",
    )
    assert dict(env) == {
        "LANG": "C",
        "LC_ALL": "C",
        "LD_LIBRARY_PATH": "/runtime/openssl/lib",
        "OPENSSL_CONF": "/runtime/openssl/config/openssl.cnf",
        "OPENSSL_MODULES": "/runtime/openssl/lib/ossl-modules",
        "TZ": "UTC",
    }


@pytest.mark.skipif(
    os.name != "posix" or not sys.platform.startswith("linux"),
    reason="legacy OpenSSL process execution is POSIX/Linux-only",
)
def test_openssl_runner_uses_fixed_argv_closed_environment_and_exact_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    locator = _openssl_locator(tmp_path)
    private = tmp_path / "private"
    private.mkdir()
    monkeypatch.setattr(pilot_v01, "_private_temporary_directory", lambda: str(private))
    parts, _, _ = pilot_v01._material_source(material_fixture._bundle().canonical_json_bytes())
    seen: dict[str, object] = {}

    def execute(
        argv: tuple[str, ...], env: MappingProxyType[str, str], *, cwd: str
    ) -> pilot_v01._ProcessCapture:
        assert cwd == str(private)
        seen["argv"] = argv
        seen["env"] = dict(env)
        seen["token"] = Path(argv[argv.index("-in") + 1]).read_bytes()
        seen["certificate"] = Path(argv[argv.index("-certfile") + 1]).read_bytes()
        return pilot_v01._ProcessCapture(
            0,
            parts.tst_info_der,
            b"CMS Verification successful\n",
            False,
            False,
            False,
            None,
        )

    monkeypatch.setattr(pilot_v01, "_execute_openssl", execute)
    observed = pilot_v01._openssl_backend(parts, runtime_locator=locator)
    assert observed["status"] == pilot_v01.BACKEND_ACCEPTED, observed
    argv = seen["argv"]
    assert isinstance(argv, tuple)
    assert argv[1] == "cms"
    assert "-verify" in argv
    assert "-nointern" in argv
    assert "-noverify" in argv
    assert "-content" not in argv
    assert not pilot_v01._FORBIDDEN_OPENSSL_FLAGS.intersection(argv)
    assert seen["token"] == parts.cms_content_info_ber
    assert isinstance(seen["certificate"], bytes)
    assert seen["certificate"].startswith(b"-----BEGIN CERTIFICATE-----\n")
    assert set(seen["env"]) == {
        "LANG",
        "LC_ALL",
        "LD_LIBRARY_PATH",
        "OPENSSL_CONF",
        "OPENSSL_MODULES",
        "TZ",
    }
    assert observed["stdout_exactly_matches_tst_info"] is True
    assert observed["shell"] is False
    assert observed["inherited_environment"] is False
    assert not private.exists()


@pytest.mark.parametrize(
    ("capture", "reason"),
    (
        (
            pilot_v01._ProcessCapture(0, b"wrong", b"", False, False, False, None),
            "OPENSSL_SUCCESS_OUTPUT_MISMATCH",
        ),
        (
            pilot_v01._ProcessCapture(None, b"", b"", True, False, False, None),
            "OPENSSL_TIMEOUT",
        ),
        (
            pilot_v01._ProcessCapture(None, b"x", b"", False, True, False, None),
            "OPENSSL_OUTPUT_CAP_EXCEEDED",
        ),
        (
            pilot_v01._ProcessCapture(1, b"", b"configuration error", False, False, False, None),
            "OPENSSL_FAILURE_NOT_UNAMBIGUOUS",
        ),
        (
            pilot_v01._ProcessCapture(
                0,
                b"<EXACT_TST_INFO>",
                b"error:1700009E:unexpected success-path error stack\n",
                False,
                False,
                False,
                None,
            ),
            "OPENSSL_SUCCESS_WITH_ERROR_STACK",
        ),
    ),
)
@pytest.mark.skipif(
    os.name != "posix" or not sys.platform.startswith("linux"),
    reason="legacy OpenSSL process execution is POSIX/Linux-only",
)
def test_openssl_nonacceptance_paths_are_conservatively_indeterminate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capture: pilot_v01._ProcessCapture,
    reason: str,
) -> None:
    locator = _openssl_locator(tmp_path)
    private = tmp_path / "private"
    private.mkdir()
    monkeypatch.setattr(pilot_v01, "_private_temporary_directory", lambda: str(private))
    parts, _, _ = pilot_v01._material_source(material_fixture._bundle().canonical_json_bytes())
    effective_capture = capture
    if capture.stdout == b"<EXACT_TST_INFO>":
        effective_capture = pilot_v01._ProcessCapture(
            capture.return_code,
            parts.tst_info_der,
            capture.stderr,
            capture.timed_out,
            capture.stdout_overflow,
            capture.stderr_overflow,
            capture.launch_error_code,
        )
    monkeypatch.setattr(
        pilot_v01,
        "_execute_openssl",
        lambda _argv, _env, *, cwd: effective_capture,
    )
    observed = pilot_v01._openssl_backend(parts, runtime_locator=locator)
    assert observed["status"] == pilot_v01.BACKEND_INDETERMINATE
    assert observed["reason_code"] == reason


def test_openssl_cleanup_failure_cannot_return_acceptance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    locator = _openssl_locator(tmp_path)
    private = tmp_path / "private"
    private.mkdir()
    parts, _, _ = pilot_v01._material_source(material_fixture._bundle().canonical_json_bytes())
    monkeypatch.setattr(pilot_v01, "_private_temporary_directory", lambda: str(private))
    monkeypatch.setattr(
        pilot_v01,
        "_write_private_file",
        lambda directory, name, raw: str(Path(directory) / name),
    )
    monkeypatch.setattr(
        pilot_v01,
        "_execute_openssl",
        lambda _argv, _env, *, cwd: pilot_v01._ProcessCapture(
            0,
            parts.tst_info_der,
            b"CMS Verification successful\n",
            False,
            False,
            False,
            None,
        ),
    )

    def fail_cleanup(_path: str) -> None:
        raise RuntimeError("cleanup failed")

    monkeypatch.setattr(pilot_v01.shutil, "rmtree", fail_cleanup)
    observed = pilot_v01._openssl_backend(parts, runtime_locator=locator)
    assert observed["status"] == pilot_v01.BACKEND_INDETERMINATE
    assert observed["reason_code"] == "TEMPORARY_CLEANUP_RUNTIMEERROR"
    assert observed["temporary_cleanup_succeeded"] is False


def test_public_result_contains_digests_but_no_raw_cms_material(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_capture(monkeypatch, _capture(), _capture())
    _patch_backends(
        monkeypatch,
        cryptography_status=pilot_v01.BACKEND_ACCEPTED,
        openssl_status=pilot_v01.BACKEND_ACCEPTED,
    )
    bundle = material_fixture._bundle()
    parts, _, _ = pilot_v01._material_source(bundle.canonical_json_bytes())
    pilot = pilot_v01.diagnose_fh1_rfc3161_legacy_cms_signature_pilot_v01(
        evidence_bundle=bundle,
        runtime_locator=_locator(tmp_path),
    )
    raw = pilot.canonical_json_bytes()
    assert _digest("4").encode() in raw
    assert parts.cms_signature_octets not in raw
    assert parts.tst_info_der not in raw
    assert parts.timestamp_token_signer_certificate_der not in raw


@pytest.mark.skipif(
    os.name != "posix" or not sys.platform.startswith("linux"),
    reason="legacy OpenSSL process execution is POSIX/Linux-only",
)
def test_bounded_executor_drains_both_binary_streams_without_a_shell(tmp_path: Path) -> None:
    capture = pilot_v01._execute_openssl(
        (
            sys.executable,
            "-c",
            (
                "import sys;"
                "sys.stdout.buffer.write(b'out\\x00bytes');"
                "sys.stderr.buffer.write(b'err\\x00bytes')"
            ),
        ),
        MappingProxyType({}),
        cwd=str(tmp_path),
    )
    assert capture.return_code == 0
    assert capture.stdout == b"out\x00bytes"
    assert capture.stderr == b"err\x00bytes"
    assert capture.timed_out is False
    assert capture.stdout_overflow is False
    assert capture.stderr_overflow is False


@pytest.mark.skipif(
    os.name != "posix" or not sys.platform.startswith("linux"),
    reason="legacy OpenSSL process execution is POSIX/Linux-only",
)
def test_bounded_executor_terminates_on_stdout_overflow(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pilot_v01, "OPENSSL_STDOUT_CAP_BYTES", 32)
    capture = pilot_v01._execute_openssl(
        (
            sys.executable,
            "-c",
            "import sys,time;sys.stdout.buffer.write(b'x'*100000);sys.stdout.flush();time.sleep(2)",
        ),
        MappingProxyType({}),
        cwd=str(tmp_path),
    )
    assert capture.stdout_overflow is True
    assert len(capture.stdout) == 33
    assert capture.timed_out is False


@pytest.mark.skipif(
    os.name != "posix" or not sys.platform.startswith("linux"),
    reason="legacy OpenSSL process execution is POSIX/Linux-only",
)
def test_bounded_executor_terminates_on_timeout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pilot_v01, "OPENSSL_TIMEOUT_SECONDS", 0.05)
    capture = pilot_v01._execute_openssl(
        (sys.executable, "-c", "import time;time.sleep(5)"),
        MappingProxyType({}),
        cwd=str(tmp_path),
    )
    assert capture.timed_out is True
    assert capture.return_code != 0


@pytest.mark.skipif(
    os.name != "posix" or not sys.platform.startswith("linux"),
    reason="legacy OpenSSL process execution is POSIX/Linux-only",
)
def test_bounded_executor_normalizes_launch_failure(tmp_path: Path) -> None:
    capture = pilot_v01._execute_openssl(
        (str(tmp_path / "missing-executable"),),
        MappingProxyType({}),
        cwd=str(tmp_path),
    )
    assert capture.return_code is None
    assert capture.launch_error_code is not None
    assert capture.launch_error_code.startswith("OPENSSL_LAUNCH_")
