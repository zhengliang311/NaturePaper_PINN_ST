from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

import cascade_pinn.evaluation.fh1_external_anchor_rfc3161_r45_provider_material_v01 as material

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "fh1_rfc3161_globalsign_r45_dedicated_provider_v01"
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


def _inputs() -> dict[str, bytes]:
    return {
        "retrieval_record_json_bytes": (FIXTURE / "retrieval_record.json").read_bytes(),
        "timestamping_root_r45_self_signed_der": (
            FIXTURE / "timestamping_root_r45_self_signed.der"
        ).read_bytes(),
        "offline_r45_timestamping_ca_2025_der": (
            FIXTURE / "offline_r45_timestamping_ca_2025.der"
        ).read_bytes(),
        "dynamic_signer_issuer_crl_der": (FIXTURE / "dynamic_signer_issuer.crl").read_bytes(),
        "offline_ca_issuer_crl_der": (FIXTURE / "offline_ca_issuer.crl").read_bytes(),
        "timestamping_root_r45_by_r6_der": (
            FIXTURE / "timestamping_root_r45_by_r6.der"
        ).read_bytes(),
        "globalsign_root_r6_der": (FIXTURE / "globalsign_root_r6.der").read_bytes(),
    }


def _bind_changed_crl(
    inputs: dict[str, bytes],
    *,
    input_key: str,
    retrieval_position: int,
    changed: bytes,
) -> dict[str, bytes]:
    result = dict(inputs)
    result[input_key] = changed
    record = json.loads(result["retrieval_record_json_bytes"])
    record["artifacts"][retrieval_position]["octets"] = len(changed)
    record["artifacts"][retrieval_position]["sha256"] = hashlib.sha256(changed).hexdigest()
    result["retrieval_record_json_bytes"] = _canonical(record)
    return result


def _reself_hash_manifest(payload: dict[str, Any]) -> bytes:
    body = dict(payload)
    del body["provider_material_body_sha256"]
    payload["provider_material_body_sha256"] = hashlib.sha256(_canonical(body)).hexdigest()
    return _canonical(payload)


def test_positive_fixture_is_exact_non_authorizing_observation() -> None:
    observation = material.derive_fh1_rfc3161_r45_provider_material_observation_v01(**_inputs())

    assert observation.canonical_file_sha256 == (
        "9347a962a78c7dba78448cdc2940b5b41f08eddf28894993b7767fce8de4347f"
    )
    assert len(observation.canonical_json_bytes()) == 5755
    assert tuple(observation.bindings["primary_certificate_path_roles"]) == (
        material.OFFLINE_R45_TIMESTAMPING_CA_2025,
        material.DEDICATED_TIMESTAMPING_ROOT_R45,
    )
    certificate_records = observation.bindings["certificate_artifacts"]
    assert type(certificate_records) is tuple
    with pytest.raises(TypeError):
        certificate_records[0]["role"] = "CHANGED"
    for field in (
        "provider_profile_authorized",
        "provider_configured",
        "network_submission_allowed",
        "network_activity",
        "rfc3161_transaction_observed",
        "timestamp_token_validated",
        "validation_performed",
        "report_issuance_allowed",
        "report_issued",
        "authorization_issued",
        "research_execution_allowed",
        "production_qualified",
    ):
        assert getattr(observation, field) is False


@pytest.mark.parametrize(
    "field",
    [
        "primary_certificate_path_roles",
        "primary_crl_roles",
        "inert_auxiliary_certificate_roles",
    ],
)
def test_reself_hashed_non_array_role_fields_fail_with_domain_error(field: str) -> None:
    inputs = _inputs()
    observation = material.derive_fh1_rfc3161_r45_provider_material_observation_v01(**inputs)
    payload = json.loads(observation.canonical_json_bytes())
    payload[field] = 1
    changed = _reself_hash_manifest(payload)

    with pytest.raises(material.FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error):
        material.load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01(
            changed,
            **inputs,
        )


def test_reself_hashed_nested_manifest_change_cannot_replace_source_replay() -> None:
    inputs = _inputs()
    observation = material.derive_fh1_rfc3161_r45_provider_material_observation_v01(**inputs)
    payload = json.loads(observation.canonical_json_bytes())
    payload["certificate_artifacts"][0]["role"] = "CHANGED"
    changed = _reself_hash_manifest(payload)

    with pytest.raises(
        material.FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error,
        match="REPLAY",
    ):
        material.load_and_replay_fh1_rfc3161_r45_provider_material_observation_v01(
            changed,
            **inputs,
        )


def test_equal_bytearray_snapshot_is_rejected_on_public_access() -> None:
    observation = material.derive_fh1_rfc3161_r45_provider_material_observation_v01(**_inputs())
    parts = list(object.__getattribute__(observation, "_parts"))
    parts[3] = bytearray(parts[3])
    object.__setattr__(observation, "_parts", tuple(parts))

    with pytest.raises(
        material.FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error,
        match="SNAPSHOT",
    ):
        _ = observation.network_activity


@pytest.mark.parametrize(
    ("input_key", "retrieval_position", "forced_positions"),
    [
        ("dynamic_signer_issuer_crl_der", 2, (9, 177)),
        ("offline_ca_issuer_crl_der", 3, (9, 177)),
    ],
)
def test_deterministic_crl_byte_mutations_never_leak_library_errors(
    input_key: str,
    retrieval_position: int,
    forced_positions: tuple[int, ...],
) -> None:
    original_inputs = _inputs()
    raw = original_inputs[input_key]
    stride = max(1, len(raw) // 31)
    positions = sorted({0, len(raw) - 1, *forced_positions, *range(0, len(raw), stride)})

    for position in positions:
        changed = bytearray(raw)
        changed[position] ^= 0x01
        inputs = _bind_changed_crl(
            original_inputs,
            input_key=input_key,
            retrieval_position=retrieval_position,
            changed=bytes(changed),
        )
        try:
            material.derive_fh1_rfc3161_r45_provider_material_observation_v01(**inputs)
        except material.FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error:
            continue
        except Exception as exc:  # pragma: no cover - failure reports the leaked type
            pytest.fail(f"mutation at {input_key}[{position}] leaked {type(exc).__name__}: {exc}")
        pytest.fail(f"mutation at {input_key}[{position}] was accepted")


def test_memory_error_from_der_decoder_is_not_swallowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def exhaust_memory(_raw: bytes) -> None:
        raise MemoryError("sentinel")

    monkeypatch.setattr(material.x509, "load_der_x509_certificate", exhaust_memory)
    with pytest.raises(MemoryError, match="sentinel"):
        material.derive_fh1_rfc3161_r45_provider_material_observation_v01(**_inputs())


def test_recursion_error_from_der_decoder_is_normalized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def recurse(_raw: bytes) -> None:
        raise RecursionError("sentinel")

    monkeypatch.setattr(material.x509, "load_der_x509_certificate", recurse)
    with pytest.raises(
        material.FH1ExternalAnchorRFC3161R45ProviderMaterialV01Error,
        match="CERTIFICATE_DER|CRYPTOGRAPHY_MATERIAL",
    ):
        material.derive_fh1_rfc3161_r45_provider_material_observation_v01(**_inputs())


def test_module_has_no_transport_process_or_legacy_validator_dependency() -> None:
    source_path = Path(material.__file__).resolve()
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    forbidden_roots = {
        "aiohttp",
        "http",
        "requests",
        "socket",
        "ssl",
        "subprocess",
        "urllib",
    }
    imported_roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_roots.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".", 1)[0])

    assert imported_roots.isdisjoint(forbidden_roots)
    assert "fh1_external_anchor_rfc3161_plan_v01" not in source
    assert "fh1_external_anchor_rfc3161_response_v01" not in source
