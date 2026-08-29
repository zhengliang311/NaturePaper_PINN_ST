from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import FrozenInstanceError
from enum import IntEnum
from pathlib import Path

import pytest

from cascade_pinn.repro import machine_binding_wire_v05 as module

ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP_RAW = (ROOT / module.PARSER_BOOTSTRAP_RECORD_RELATIVE_PATH).read_bytes()


def _unchecked_json_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
        + b"\n"
    )


def _assert_non_authorizing(result: module.ParsedCanonicalJSONObject) -> None:
    diagnostic = result.diagnostic
    assert diagnostic.production_artifact_kind_schema_coverage == 0
    assert diagnostic.formal_machine_binding_admission is False
    assert diagnostic.formal_scientific_run_admission is False
    assert diagnostic.authorizes_sumo_execution is False
    assert diagnostic.authorizes_traci_connection is False
    assert diagnostic.authorizes_pinn_training is False
    assert diagnostic.authorizes_remote_dispatch is False
    assert diagnostic.authorizes_scientific_inference is False


def test_parser_bootstrap_record_is_exact_canonical_pinned_and_non_authorizing() -> None:
    result = module.verify_parser_bootstrap_record_bytes(BOOTSTRAP_RAW)

    assert result.exact_object == json.loads(BOOTSTRAP_RAW)
    assert module.canonical_json_bytes(result.exact_object) == BOOTSTRAP_RAW
    assert result.raw_sha256 == hashlib.sha256(BOOTSTRAP_RAW).hexdigest()
    assert result.raw_sha256 == module.PARSER_BOOTSTRAP_RECORD_RAW_SHA256
    assert result.byte_count == len(BOOTSTRAP_RAW)
    assert result.diagnostic.verification_status == (
        "PARSER_BOOTSTRAP_RECORD_VERIFIED_NON_AUTHORIZING"
    )
    assert result.exact_object["production_artifact_kind_schema_coverage"] == 0
    assert result.exact_object["trust_bootstrap_capability"] == {
        "caller_digest_key_or_status_argument_accepted": False,
        "evidence_bundle_supplied_trust_root_accepted": False,
        "preinstalled_trust_root_required_for_future_production_verification": True,
        "production_signature_verification_implemented": False,
        "status": "NOT_IMPLEMENTED_FAIL_CLOSED",
    }
    _assert_non_authorizing(result)


def test_hash_is_observably_completed_before_json_parse(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []
    real_hash = module._sha256_raw
    real_parse_after_hash = module._parse_after_hash

    def hash_spy(raw: bytes) -> str:
        events.append("hash")
        return real_hash(raw)

    def decode_parse_entry_spy(raw: bytes) -> dict[str, object]:
        events.append("decode_parse_entry")
        return real_parse_after_hash(raw)

    monkeypatch.setattr(module, "_sha256_raw", hash_spy)
    monkeypatch.setattr(module, "_parse_after_hash", decode_parse_entry_spy)

    result = module.parse_canonical_json_bytes(b'{"value":1}\n')

    assert events == ["hash", "decode_parse_entry"]
    assert result.raw_sha256 == hashlib.sha256(b'{"value":1}\n').hexdigest()
    _assert_non_authorizing(result)


def test_hash_failure_sentinel_prevents_parse(monkeypatch: pytest.MonkeyPatch) -> None:
    decode_parse_entry_called = False

    def hash_failure(_raw: bytes) -> str:
        raise RuntimeError("synthetic hash failure")

    def forbidden_decode_parse_entry(_raw: bytes) -> dict[str, object]:
        nonlocal decode_parse_entry_called
        decode_parse_entry_called = True
        raise AssertionError("decode/parse entry must not run after a hash failure")

    monkeypatch.setattr(module, "_sha256_raw", hash_failure)
    monkeypatch.setattr(module, "_parse_after_hash", forbidden_decode_parse_entry)

    with pytest.raises(module.MachineBindingWireV05Error) as caught:
        module.parse_canonical_json_bytes(b'{"value":1}\n')

    assert caught.value.code == "RAW_SHA256_FAILED"
    assert decode_parse_entry_called is False


def test_bootstrap_pin_mismatch_prevents_parse(monkeypatch: pytest.MonkeyPatch) -> None:
    decode_parse_entry_called = False
    candidate_object = {**json.loads(BOOTSTRAP_RAW), "unknown_field": "forbidden"}

    def forbidden_decode_parse_entry(_raw: bytes) -> dict[str, object]:
        nonlocal decode_parse_entry_called
        decode_parse_entry_called = True
        raise AssertionError("decode/parse entry must not run after a bootstrap hash mismatch")

    monkeypatch.setattr(module, "_parse_after_hash", forbidden_decode_parse_entry)
    candidate = module.canonical_json_bytes(candidate_object)

    with pytest.raises(module.MachineBindingWireV05Error) as caught:
        module.verify_parser_bootstrap_record_bytes(candidate)

    assert caught.value.code == "PARSER_BOOTSTRAP_RECORD_RAW_SHA256_MISMATCH"
    assert decode_parse_entry_called is False


@pytest.mark.parametrize(
    "mutation",
    [
        "unknown_root_field",
        "missing_root_field",
        "bool_for_integer_alias",
        "changed_status",
        "changed_false_to_true",
    ],
)
def test_bootstrap_semantic_shape_rejects_changes_after_pin(
    mutation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate = copy.deepcopy(json.loads(BOOTSTRAP_RAW))
    if mutation == "unknown_root_field":
        candidate["unknown_root_field"] = "forbidden"
    elif mutation == "missing_root_field":
        candidate.pop("status")
    elif mutation == "bool_for_integer_alias":
        candidate["production_artifact_kind_schema_coverage"] = False
    elif mutation == "changed_status":
        candidate["status"] = "PARSER_BOOTSTRAP_ONLY_CHANGED"
    elif mutation == "changed_false_to_true":
        candidate["authorization"]["authorizes_remote_dispatch"] = True
    else:  # pragma: no cover - exhaustive fixed test cases above
        raise AssertionError("unhandled synthetic mutation")
    candidate_raw = module.canonical_json_bytes(candidate)
    monkeypatch.setattr(
        module,
        "PARSER_BOOTSTRAP_RECORD_RAW_SHA256",
        hashlib.sha256(candidate_raw).hexdigest(),
    )

    with pytest.raises(module.MachineBindingWireV05Error) as caught:
        module.verify_parser_bootstrap_record_bytes(candidate_raw)

    assert caught.value.code == ("PARSER_BOOTSTRAP_RECORD_UNKNOWN_MISSING_OR_CHANGED_FIELD")


@pytest.mark.parametrize(
    ("raw", "reason_code"),
    [
        (b'\xef\xbb\xbf{"a":1}\n', "UTF8_BOM_FORBIDDEN"),
        (b'{"a":1}\r\n', "CARRIAGE_RETURN_FORBIDDEN"),
        (b'{"a":1,"a":2}\n', "DUPLICATE_JSON_KEY"),
        (b'{"a":1.0}\n', "JSON_FLOAT_FORBIDDEN"),
        (b'{"a":NaN}\n', "JSON_NONFINITE_FORBIDDEN"),
        (b'{"a":Infinity}\n', "JSON_NONFINITE_FORBIDDEN"),
        ('{"a":"e\u0301"}\n'.encode(), "JSON_UNICODE_NOT_NFC"),
        (b'{"a":1}', "EXACT_TERMINAL_LF_REQUIRED"),
        (b'{"a":1}\n\n', "EXACT_TERMINAL_LF_REQUIRED"),
        (b'{ "a":1}\n', "CANONICAL_JSON_BYTE_MISMATCH"),
        (b'{"b":2,"a":1}\n', "CANONICAL_JSON_BYTE_MISMATCH"),
        (b'{"a":9223372036854775808}\n', "JSON_INTEGER_LIMIT_EXCEEDED"),
    ],
)
def test_strict_wire_rejections(raw: bytes, reason_code: str) -> None:
    with pytest.raises(module.MachineBindingWireV05Error) as caught:
        module.parse_canonical_json_bytes(raw)

    assert caught.value.code == reason_code


@pytest.mark.parametrize(
    "invalid_input",
    [
        bytearray(b'{"a":1}\n'),
        memoryview(b'{"a":1}\n'),
        {"a": 1},
        Path("artifact.json"),
        3,
        True,
    ],
)
def test_only_exact_bytes_are_accepted(invalid_input: object) -> None:
    with pytest.raises(module.MachineBindingWireV05Error) as caught:
        module.parse_canonical_json_bytes(invalid_input)  # type: ignore[arg-type]

    assert caught.value.code == "EXACT_BYTES_REQUIRED"


def test_artifact_byte_cap_is_checked_before_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    hash_called = False

    def forbidden_hash(_raw: bytes) -> str:
        nonlocal hash_called
        hash_called = True
        raise AssertionError("oversize input must fail before hashing")

    monkeypatch.setattr(module, "_sha256_raw", forbidden_hash)
    oversize = b"{" + (b" " * module.MAX_ARTIFACT_BYTES) + b"}\n"

    with pytest.raises(module.MachineBindingWireV05Error) as caught:
        module.parse_canonical_json_bytes(oversize)

    assert caught.value.code == "ARTIFACT_BYTE_LIMIT_EXCEEDED"
    assert hash_called is False


def test_depth_cap_is_checked_before_json_load(monkeypatch: pytest.MonkeyPatch) -> None:
    parse_called = False
    depth = module.MAX_CANONICAL_JSON_DEPTH + 1
    raw = b'{"a":' + (b"[" * depth) + (b"]" * depth) + b"}\n"

    def forbidden_parse(*_args: object, **_kwargs: object) -> object:
        nonlocal parse_called
        parse_called = True
        raise AssertionError("JSON loader must not run after depth preflight failure")

    monkeypatch.setattr(module.json, "loads", forbidden_parse)

    with pytest.raises(module.MachineBindingWireV05Error) as caught:
        module.parse_canonical_json_bytes(raw)

    assert caught.value.code == "JSON_DEPTH_LIMIT_EXCEEDED"
    assert parse_called is False


def test_tree_resource_limits_fail_closed() -> None:
    too_many_members = {
        f"k{index:04d}": None for index in range(module.MAX_CANONICAL_JSON_OBJECT_MEMBERS + 1)
    }
    too_many_array_items = {"items": [None] * (module.MAX_CANONICAL_JSON_ARRAY_ITEMS + 1)}
    too_long_string = {"value": "x" * (module.MAX_CANONICAL_JSON_STRING_UTF8_BYTES + 1)}
    too_many_nodes = {"groups": [[[] for _ in range(4_096)] for _ in range(25)]}

    cases = [
        (too_many_members, "JSON_OBJECT_MEMBER_LIMIT_EXCEEDED"),
        (too_many_array_items, "JSON_ARRAY_ITEM_LIMIT_EXCEEDED"),
        (too_long_string, "JSON_STRING_LIMIT_EXCEEDED"),
        (too_many_nodes, "JSON_NODE_LIMIT_EXCEEDED"),
    ]
    for value, reason_code in cases:
        raw = _unchecked_json_bytes(value)
        with pytest.raises(module.MachineBindingWireV05Error) as caught:
            module.parse_canonical_json_bytes(raw)
        assert caught.value.code == reason_code


def test_parsed_object_is_isolated_from_caller_mutation() -> None:
    result = module.parse_canonical_json_bytes(b'{"nested":{"value":1}}\n')
    first = result.exact_object
    first["nested"]["value"] = 99

    assert result.exact_object == {"nested": {"value": 1}}
    with pytest.raises(AttributeError):
        assert result._value is None  # type: ignore[attr-defined]
    with pytest.raises(FrozenInstanceError):
        result._canonical_raw = b'{"nested":{"value":99}}\n'  # type: ignore[misc]


def test_file_ingestion_is_explicitly_unimplemented_and_non_authorizing() -> None:
    capability = module.file_ingestion_capability()

    assert capability.status == "NOT_IMPLEMENTED_FAIL_CLOSED"
    assert capability.accepts_paths is False
    assert capability.accepts_file_descriptors is False
    assert capability.readonly_access_mode_verified is False
    assert capability.nofollow_open_verified is False
    assert capability.regular_file_verified is False
    assert capability.pre_post_fstat_stability_verified is False
    if module.os.name == "nt":
        assert capability.reason_code == ("WINDOWS_SECURE_FILE_INGESTION_UNAVAILABLE_FAIL_CLOSED")
    assert capability.formal_machine_binding_admission is False
    assert capability.formal_scientific_run_admission is False
    assert capability.authorizes_sumo_execution is False
    assert capability.authorizes_traci_connection is False
    assert capability.authorizes_pinn_training is False
    assert capability.authorizes_remote_dispatch is False
    assert capability.authorizes_scientific_inference is False


@pytest.mark.parametrize(
    ("integer_value", "accepted"),
    [
        (9_223_372_036_854_775_807, True),
        (-9_223_372_036_854_775_807, True),
        (9_223_372_036_854_775_808, False),
        (-9_223_372_036_854_775_808, False),
    ],
)
def test_signed_integer_magnitude_boundaries(integer_value: int, accepted: bool) -> None:
    raw = f'{{"value":{integer_value}}}\n'.encode()
    if accepted:
        assert module.parse_canonical_json_bytes(raw).exact_object == {"value": integer_value}
    else:
        with pytest.raises(module.MachineBindingWireV05Error) as caught:
            module.parse_canonical_json_bytes(raw)
        assert caught.value.code == "JSON_INTEGER_LIMIT_EXCEEDED"


class _SyntheticIntEnum(IntEnum):
    ONE = 1


class _SyntheticDict(dict[str, object]):
    pass


@pytest.mark.parametrize(
    "invalid_value",
    [
        {"value": 1.0},
        {"value": float("nan")},
        {"value": "e\u0301"},
        {"value": 9_223_372_036_854_775_808},
        {"value": _SyntheticIntEnum.ONE},
        _SyntheticDict(value=1),
        {"value": (1, 2)},
    ],
)
def test_public_canonical_encoder_rejects_values_outside_exact_subset(
    invalid_value: object,
) -> None:
    with pytest.raises(module.MachineBindingWireV05Error):
        module.canonical_json_bytes(invalid_value)


def test_bootstrap_verified_diagnostic_status_is_not_a_caller_argument() -> None:
    with pytest.raises(TypeError):
        module.NonAuthorizingWireDiagnostic(
            byte_count=2,
            raw_sha256=hashlib.sha256(b"{}").hexdigest(),
            verification_status="CALLER_SUPPLIED_PASS",
        )  # type: ignore[call-arg]

    with pytest.raises(TypeError):
        module.NonAuthorizingWireDiagnostic(
            byte_count=2,
            raw_sha256=hashlib.sha256(b"{}").hexdigest(),
            verification_status="PARSER_BOOTSTRAP_RECORD_VERIFIED_NON_AUTHORIZING",
        )  # type: ignore[call-arg]
