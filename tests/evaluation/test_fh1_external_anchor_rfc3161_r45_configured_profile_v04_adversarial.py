from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v02 as plan_v02
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_configured_profile_v03 as v03,
)
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_configured_profile_v04 as v04,
)
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_provider_material_v01 as material_v01,
)

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "fh1_rfc3161_globalsign_r45_dedicated_provider_v01"
)
FILES = {
    "retrieval_record_json_bytes": "retrieval_record.json",
    "timestamping_root_r45_self_signed_der": "timestamping_root_r45_self_signed.der",
    "offline_r45_timestamping_ca_2025_der": "offline_r45_timestamping_ca_2025.der",
    "dynamic_signer_issuer_crl_der": "dynamic_signer_issuer.crl",
    "offline_ca_issuer_crl_der": "offline_ca_issuer.crl",
    "timestamping_root_r45_by_r6_der": "timestamping_root_r45_by_r6.der",
    "globalsign_root_r6_der": "globalsign_root_r6.der",
}
Error = v04.FH1ExternalAnchorRFC3161R45ConfiguredProfileV04Error


@pytest.fixture(scope="module")
def predecessor():
    material = material_v01.derive_fh1_rfc3161_r45_provider_material_observation_v01(
        **{key: (FIXTURE / filename).read_bytes() for key, filename in FILES.items()}
    )
    source = plan_v02.build_validator_source_closure_v02(b"r45-v04-adversarial-source\n")
    runtime = plan_v02.build_validator_runtime_closure_v02(b"r45-v04-adversarial-runtime\n")
    base = plan_v02.build_validator_profile_v02(
        source_closure=source,
        runtime_closure=runtime,
    )
    return v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
        base_validator_profile=base,
        exact_base_validator_profile_file_bytes=base.canonical_json_bytes(),
        provider_material_observation=material,
        exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
    )


def _profile(predecessor):
    return v04.derive_fh1_rfc3161_r45_configured_provider_profile_v04(
        predecessor_profile=predecessor,
        exact_predecessor_profile_file_bytes=predecessor.canonical_json_bytes(),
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


def _reself_hash(payload: dict[str, object]) -> bytes:
    body = copy.deepcopy(payload)
    body.pop("configured_provider_profile_body_sha256", None)
    result = dict(body)
    result["configured_provider_profile_body_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(result)


def test_wrong_predecessor_bytes_and_type_are_rejected(predecessor) -> None:
    with pytest.raises(Error) as mismatch:
        v04.derive_fh1_rfc3161_r45_configured_provider_profile_v04(
            predecessor_profile=predecessor,
            exact_predecessor_profile_file_bytes=(predecessor.canonical_json_bytes()[:-1] + b" "),
        )
    assert mismatch.value.code == "PREDECESSOR_FILE_BINDING"
    with pytest.raises(TypeError):
        v04.derive_fh1_rfc3161_r45_configured_provider_profile_v04(
            predecessor_profile=object(),  # type: ignore[arg-type]
            exact_predecessor_profile_file_bytes=b"x",
        )


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        (("temporal_profile", "maximum_additional_future_skew_microseconds"), 1),
        (("temporal_profile", "caller_supplied_initial_validation_at_allowed"), True),
        (("temporal_profile", "initial_validation_at_retention_required"), False),
        (("revocation_profile", "negative_fact_requires_crl_time_currentness"), True),
        (("revocation_profile", "negative_fact_ignores_reason_code"), False),
        (("revocation_profile", "authenticated_applicable_negative_fact_requires"), []),
        (
            (
                "revocation_profile",
                "authenticated_applicable_negative_fact_requirement_combiner",
            ),
            "ANY",
        ),
        (("future_validation_outcome_profile", "nonproject_request_preimage_maps_to"), "VALID"),
        (("future_validation_outcome_profile", "rejected_precedence"), "NONE"),
        (("future_validation_outcome_profile", "outcome_scope"), "TECHNICAL-PKI"),
        (
            (
                "future_validation_outcome_profile",
                "configured_project_request_preimage_binding_required_before_rejected",
            ),
            False,
        ),
        (
            (
                "future_validation_outcome_profile",
                "nonproject_technical_pki_findings_are_diagnostic_only",
            ),
            False,
        ),
        (("execution_profile", "base_validator_source_and_runtime_complete_files_bound"), True),
        (
            (
                "execution_profile",
                "base_validator_source_and_runtime_closures_are_caller_designated_opaque_bytes",
            ),
            False,
        ),
        (("execution_profile", "base_validator_source_closure_completeness_established"), True),
        (("execution_profile", "base_validator_runtime_closure_completeness_established"), True),
        (("execution_profile", "base_validator_source_matches_executing_source_established"), True),
        (
            ("execution_profile", "base_validator_runtime_matches_executing_runtime_established"),
            True,
        ),
        (
            ("execution_profile", "complete_source_and_runtime_binding_required_before_validation"),
            False,
        ),
        (("execution_profile", "opaque_closure_bytes_confer_execution_identity"), True),
        (("execution_profile", "validation_may_rely_on_opaque_base_closure_labels"), True),
        (("execution_profile", "initial_validation_time_caller_override_allowed"), True),
        (("project_artifact_eligible",), True),
        (("executing_source_and_runtime_identity_established",), True),
    ],
)
def test_reself_hashed_policy_or_authority_changes_cannot_replay(
    predecessor,
    path: tuple[str, ...],
    replacement: object,
) -> None:
    profile = _profile(predecessor)
    payload = json.loads(profile.canonical_json_bytes())
    target = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = replacement
    forged = _reself_hash(payload)
    with pytest.raises(Error):
        v04.load_and_replay_fh1_rfc3161_r45_configured_provider_profile_v04(
            forged,
            predecessor_profile=predecessor,
            exact_predecessor_profile_file_bytes=predecessor.canonical_json_bytes(),
        )


def test_internal_raw_predecessor_and_seal_tampering_fail_on_access(predecessor) -> None:
    raw_tampered = _profile(predecessor)
    object.__setattr__(raw_tampered, "_canonical_bytes", b"{}\n")
    with pytest.raises(Error):
        _ = raw_tampered.bindings

    predecessor_tampered = _profile(predecessor)
    stored = predecessor_tampered._predecessor_snapshot
    object.__setattr__(
        predecessor_tampered,
        "_predecessor_snapshot",
        v04._PredecessorSnapshot(
            stored.raw[:-1] + b" ",
            stored.material_raw,
            stored.material_parts,
        ),
    )
    with pytest.raises(Error):
        _ = predecessor_tampered.canonical_file_sha256

    seal_tampered = _profile(predecessor)
    object.__setattr__(seal_tampered, "_seal", b"\x00" * 32)
    with pytest.raises(Error) as captured:
        _ = seal_tampered.provider_material_artifact_file_bytes
    assert captured.value.code == "PROFILE_SEAL"


@pytest.mark.parametrize("operation", ["delete", "add", "wrong-type"])
def test_reself_hashed_field_shape_changes_cannot_replay(predecessor, operation) -> None:
    payload = json.loads(_profile(predecessor).canonical_json_bytes())
    execution = payload["execution_profile"]
    if operation == "delete":
        del execution[
            "base_validator_source_and_runtime_closures_are_caller_designated_opaque_bytes"
        ]
    elif operation == "add":
        execution["unregistered_execution_claim"] = False
    else:
        execution["base_validator_source_and_runtime_complete_files_bound"] = 0
    with pytest.raises(Error):
        v04.load_and_replay_fh1_rfc3161_r45_configured_provider_profile_v04(
            _reself_hash(payload),
            predecessor_profile=predecessor,
            exact_predecessor_profile_file_bytes=predecessor.canonical_json_bytes(),
        )


def test_constructor_subclass_and_mapping_mutation_are_closed(predecessor) -> None:
    with pytest.raises(TypeError):
        v04.R45ConfiguredProviderProfileV04()

    class Subclass(v04.R45ConfiguredProviderProfileV04):
        pass

    with pytest.raises(TypeError):
        Subclass()
    profile = _profile(predecessor)
    with pytest.raises(AttributeError):
        profile._seal = b"forged"
    with pytest.raises(TypeError):
        profile.bindings["temporal_profile"]["maximum_additional_future_skew_microseconds"] = 1  # type: ignore[index]


def test_v03_predecessor_remains_byte_identical_after_v04_derivation(predecessor) -> None:
    before = predecessor.canonical_json_bytes()
    profile = _profile(predecessor)
    assert predecessor.canonical_json_bytes() == before
    assert profile.predecessor_configured_provider_profile_file_bytes == before
