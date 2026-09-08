from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path

import pytest

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v02 as plan_v02
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_configured_profile_v03 as configured_v03,
)
from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_r45_provider_material_v01 as material_v01,
)
from tests.evaluation import (
    test_fh1_external_anchor_rfc3161_r45_configured_profile_v03 as fixture,
)

Error = configured_v03.FH1ExternalAnchorRFC3161R45ConfiguredProfileV03Error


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


def test_module_has_no_transport_process_filesystem_random_or_clock_capability() -> None:
    source_path = Path(configured_v03.__file__)
    source = source_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports: set[str] = set()
    calls: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                calls.add(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                calls.add(node.func.attr)

    assert not imports & {
        "aiohttp",
        "datetime",
        "http",
        "os",
        "pathlib",
        "requests",
        "secrets",
        "socket",
        "subprocess",
        "time",
        "urllib",
    }
    assert not calls & {
        "connect",
        "exec",
        "eval",
        "open",
        "Popen",
        "run",
        "system",
        "token_bytes",
        "urlopen",
    }
    assert "r6advanced1" not in source
    assert "fh1_external_anchor_rfc3161_plan_v01" not in source
    assert "fh1_external_anchor_rfc3161_request_v01" not in source
    assert "fh1_external_anchor_rfc3161_response_v01" not in source


def test_public_surface_has_no_request_transport_validation_or_report_factory() -> None:
    public = {name for name in configured_v03.__all__ if callable(getattr(configured_v03, name))}
    assert not any(
        fragment in name.lower()
        for name in public
        for fragment in (
            "send",
            "submit",
            "transport",
            "request_envelope",
            "timestamp_request",
            "response_parser",
            "validate_token",
            "issue_report",
        )
    )


def test_profile_private_snapshots_require_exact_bytes_and_tuple() -> None:
    profile = fixture._profile()
    raw = profile.canonical_json_bytes()

    object.__setattr__(profile, "_raw", bytearray(raw))
    with pytest.raises(Error, match="SNAPSHOT"):
        profile.canonical_json_bytes()

    profile = fixture._profile()
    object.__setattr__(profile, "_base_profile_raw", bytearray(profile._base_profile_raw))
    with pytest.raises(Error, match="SNAPSHOT"):
        profile.canonical_json_bytes()

    profile = fixture._profile()
    changed = list(profile._material_parts)
    changed[0] = bytearray(changed[0])
    object.__setattr__(profile, "_material_parts", tuple(changed))
    with pytest.raises(Error, match="SNAPSHOT"):
        profile.canonical_json_bytes()


def test_equal_byte_factory_dependency_replacements_remain_replay_equivalent() -> None:
    base = fixture._base()
    material = fixture._material()
    profile = fixture._profile(base=base, material=material)

    equivalent_source = plan_v02.build_validator_source_closure_v02(b"golden:source-v03\n")
    object.__setattr__(base, "_source", equivalent_source)
    equivalent_material = material_v01.derive_fh1_rfc3161_r45_provider_material_observation_v01(
        **fixture._material_inputs()
    )
    object.__setattr__(profile, "_material_observation", equivalent_material)
    assert profile.canonical_json_bytes()


def test_wrong_material_observation_with_valid_own_manifest_cannot_replay_profile() -> None:
    base = fixture._base()
    material = fixture._material()
    profile = fixture._profile(base=base, material=material)
    other_inputs = fixture._material_inputs()
    retrieval = json.loads(other_inputs["retrieval_record_json_bytes"])
    retrieval["recorded_at_utc"] = "2026-09-07T21:08:34.000000Z"
    other_inputs["retrieval_record_json_bytes"] = _canonical(retrieval)
    other_material = material_v01.derive_fh1_rfc3161_r45_provider_material_observation_v01(
        **other_inputs
    )

    with pytest.raises(Error, match="REPLAY"):
        configured_v03.load_and_replay_fh1_rfc3161_r45_configured_provider_profile_v03(
            profile.canonical_json_bytes(),
            base_validator_profile=base,
            exact_base_validator_profile_file_bytes=base.canonical_json_bytes(),
            provider_material_observation=other_material,
            exact_provider_material_observation_file_bytes=(other_material.canonical_json_bytes()),
        )


def test_bool_as_int_and_integer_as_bool_semantic_mutations_fail() -> None:
    mutations = (
        ("provider_configured", 1),
        ("network_activity", 0),
    )
    for field, value in mutations:
        profile = fixture._profile()
        payload = json.loads(profile.canonical_json_bytes())
        payload[field] = value
        object.__setattr__(profile, "_raw", _reself_hash(payload))
        with pytest.raises(Error, match="SNAPSHOT"):
            profile.canonical_json_bytes()

    profile = fixture._profile()
    payload = json.loads(profile.canonical_json_bytes())
    payload["resource_limits"]["required_crl_count"] = True
    object.__setattr__(profile, "_raw", _reself_hash(payload))
    with pytest.raises(Error, match="SNAPSHOT"):
        profile.canonical_json_bytes()


def test_nested_path_and_crl_widening_cannot_be_resigned_into_profile() -> None:
    mutations = (
        ("primary_certificate_path_profile", "system_trust_store_allowed", True),
        ("primary_certificate_path_profile", "cross_path_fallback_allowed", True),
        ("embedded_certificate_set_profile", "auxiliary_pair_inert", False),
        ("revocation_profile", "seed_crl_complete_hashes_are_provider_identity", True),
        ("revocation_profile", "required_crl_count", 3),
    )
    for section, field, value in mutations:
        profile = fixture._profile()
        payload = json.loads(profile.canonical_json_bytes())
        payload[section][field] = value
        object.__setattr__(profile, "_raw", _reself_hash(payload))
        with pytest.raises(Error, match="SNAPSHOT"):
            profile.canonical_json_bytes()


def test_profile_detects_base_dependency_toctou(monkeypatch: pytest.MonkeyPatch) -> None:
    base = fixture._base()
    material = fixture._material()
    declared = base.canonical_json_bytes()
    original = configured_v03._base_profile_raw
    calls = 0

    def changing(value: object) -> bytes:
        nonlocal calls
        calls += 1
        raw = original(value)
        return raw if calls == 1 else raw + b"changed"

    monkeypatch.setattr(configured_v03, "_base_profile_raw", changing)
    with pytest.raises(Error, match="TOCTOU"):
        configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
            base_validator_profile=base,
            exact_base_validator_profile_file_bytes=declared,
            provider_material_observation=material,
            exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
        )


def test_profile_detects_material_dependency_toctou(monkeypatch: pytest.MonkeyPatch) -> None:
    base = fixture._base()
    material = fixture._material()
    declared = material.canonical_json_bytes()
    original = configured_v03._material_parts
    calls = 0

    def changing(value: object):
        nonlocal calls
        calls += 1
        raw, parts = original(value)
        return (raw, parts) if calls == 1 else (raw + b"changed", parts)

    monkeypatch.setattr(configured_v03, "_material_parts", changing)
    with pytest.raises(Error, match="TOCTOU"):
        configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
            base_validator_profile=base,
            exact_base_validator_profile_file_bytes=base.canonical_json_bytes(),
            provider_material_observation=material,
            exact_provider_material_observation_file_bytes=declared,
        )


def test_dependency_failures_are_normalized_but_memory_error_propagates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = fixture._base()
    material = fixture._material()
    object.__setattr__(base, "_raw", b"not-json\n")
    with pytest.raises(Error, match="DEPENDENCY"):
        configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
            base_validator_profile=base,
            exact_base_validator_profile_file_bytes=b"not-json\n",
            provider_material_observation=material,
            exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
        )

    monkeypatch.setattr(
        configured_v03,
        "_base_profile_raw",
        lambda _value: (_ for _ in ()).throw(MemoryError("sentinel")),
    )
    with pytest.raises(MemoryError, match="sentinel"):
        configured_v03.derive_fh1_rfc3161_r45_configured_provider_profile_v03(
            base_validator_profile=fixture._base(),
            exact_base_validator_profile_file_bytes=b"placeholder",
            provider_material_observation=material,
            exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
        )


def test_oversized_retained_profile_rejected_before_json_parsing() -> None:
    base = fixture._base()
    material = fixture._material()
    with pytest.raises(Error, match="RESOURCE_LIMIT"):
        configured_v03.load_and_replay_fh1_rfc3161_r45_configured_provider_profile_v03(
            b"x" * (configured_v03.MAX_DEPENDENCY_PROFILE_BYTES + 1),
            base_validator_profile=base,
            exact_base_validator_profile_file_bytes=base.canonical_json_bytes(),
            provider_material_observation=material,
            exact_provider_material_observation_file_bytes=material.canonical_json_bytes(),
        )
