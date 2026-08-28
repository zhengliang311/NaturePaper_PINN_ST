from __future__ import annotations

import copy
import hashlib
import inspect
import json
import pickle
from copy import deepcopy
from pathlib import Path

import pytest

import cascade_pinn.sumo.server_runtime_v05 as runtime_module
from cascade_pinn.sumo.server_runtime_v05 import (
    FROZEN_RUNTIME_LOCK_ARTIFACT_BYTE_COUNT,
    FROZEN_RUNTIME_LOCK_ARTIFACT_SHA256,
    MAX_JSON_DEPTH,
    MAX_JSON_NODES,
    MAX_JSON_STRING_UTF8_BYTES,
    MAX_PARSE_ARTIFACT_BYTES,
    MAX_TREE_PATH_UTF8_BYTES,
    MAX_TREE_RECORDS,
    MAX_TREE_TOTAL_BYTES,
    FROZEN_RUNTIME_LOCK_PATH,
    FROZEN_RUNTIME_LOCK_PAYLOAD_SHA256,
    ServerRuntimeLockError,
    VerifiedServerRuntimeLock,
    parse_canonical_runtime_lock_bytes,
    runtime_lock_payload_sha256,
    source_tree_records_sha256,
    validate_server_runtime_lock_payload,
    verify_server_runtime_lock_bytes,
)


ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = (
    ROOT / "configs" / "environments" / "t2_sumo_server_runtime_lock_v0.1.yaml"
)
EXPECTED_ARTIFACT_SHA256 = (
    "ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb"
)
EXPECTED_PAYLOAD_SHA256 = (
    "dfb09040cfc78642faf34c23e17f232ee773ad7f15b5a6ae9691902f665845b4"
)
ABC_SHA256 = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
TREE_KNOWN_ANSWER = (
    "d524b7bfd1dd051b93240da9edb75f92b7f23aa12722e070705df9e7828aeb4e"
)


def _raw() -> bytes:
    return CONTRACT_PATH.read_bytes()


def _payload() -> dict[str, object]:
    value = json.loads(_raw())
    assert type(value) is dict
    return value


def _independent_canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _rehash(payload: dict[str, object]) -> dict[str, object]:
    preimage = deepcopy(payload)
    preimage.pop("contract_payload_sha256")
    payload["contract_payload_sha256"] = hashlib.sha256(
        _independent_canonical(preimage)
    ).hexdigest()
    return payload


def test_frozen_artifact_and_payload_known_answers() -> None:
    raw = _raw()
    assert hashlib.sha256(raw).hexdigest() == EXPECTED_ARTIFACT_SHA256
    assert FROZEN_RUNTIME_LOCK_ARTIFACT_SHA256 == EXPECTED_ARTIFACT_SHA256
    assert FROZEN_RUNTIME_LOCK_PAYLOAD_SHA256 == EXPECTED_PAYLOAD_SHA256
    assert FROZEN_RUNTIME_LOCK_PATH.resolve() == CONTRACT_PATH.resolve()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw and b"\t" not in raw
    assert raw.endswith(b"\n") and not raw.endswith(b"\n\n")
    payload = _payload()
    embedded = payload.pop("contract_payload_sha256")
    assert embedded == EXPECTED_PAYLOAD_SHA256
    assert hashlib.sha256(_independent_canonical(payload)).hexdigest() == embedded


def test_contract_contains_no_endpoint_or_credential_material() -> None:
    lowered = _raw().lower()
    for forbidden in (b"password", b"/home/", b"http://", b"https://", b"@"):
        assert forbidden not in lowered


def test_raw_verify_returns_dedicated_fail_closed_type() -> None:
    verified = verify_server_runtime_lock_bytes(_raw())
    assert type(verified) is VerifiedServerRuntimeLock
    assert verified.artifact_sha256 == EXPECTED_ARTIFACT_SHA256
    assert verified.payload_sha256 == EXPECTED_PAYLOAD_SHA256
    assert verified.role_ids == (
        "GPU1_ISOLATED_SUMO_1_25_REFERENCE",
        "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY",
        "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE",
    )
    assert verified.gate_ids == tuple(
        f"T2-RUNTIME-SV0{index}" for index in range(1, 6)
    )
    assert verified.gate_decision == "HOLD"
    assert verified.research_authorized is False
    assert verified.is_authorization_capability is False


def test_verified_type_cannot_be_normally_constructed() -> None:
    with pytest.raises(TypeError):
        VerifiedServerRuntimeLock(
            EXPECTED_ARTIFACT_SHA256,
            EXPECTED_PAYLOAD_SHA256,
            (),
            (),
        )
    with pytest.raises(TypeError):
        VerifiedServerRuntimeLock(_token=object())


def test_only_public_pair_facing_api_accepts_raw_bytes() -> None:
    assert runtime_module.__all__ == (
        "VerifiedServerRuntimeLock",
        "verify_server_runtime_lock_bytes",
    )
    assert tuple(inspect.signature(verify_server_runtime_lock_bytes).parameters) == (
        "raw",
    )


def test_tree_digest_hardcoded_known_answer() -> None:
    records = (
        ("a.py", 3, ABC_SHA256),
        ("sub/b.py", 0, EMPTY_SHA256),
    )
    assert source_tree_records_sha256(records) == TREE_KNOWN_ANSWER


@pytest.mark.parametrize(
    "records",
    [
        (("b.py", 0, EMPTY_SHA256), ("a.py", 3, ABC_SHA256)),
        (("a.py", 3, ABC_SHA256), ("a.py", 0, EMPTY_SHA256)),
        (("../a.py", 3, ABC_SHA256),),
        (("a.py", True, ABC_SHA256),),
        (("a.py", 3, ABC_SHA256.upper()),),
    ],
)
def test_tree_digest_rejects_ambiguous_records(records: object) -> None:
    with pytest.raises(ServerRuntimeLockError):
        source_tree_records_sha256(records)


def test_parser_rejects_duplicate_keys_floats_and_noncanonical_bytes() -> None:
    with pytest.raises(ServerRuntimeLockError, match="duplicate"):
        parse_canonical_runtime_lock_bytes(b'{"a":1,"a":2}\n')
    with pytest.raises(ServerRuntimeLockError, match="number"):
        parse_canonical_runtime_lock_bytes(b'{"a":1.0}\n')
    with pytest.raises(ServerRuntimeLockError, match="canonical"):
        parse_canonical_runtime_lock_bytes(b'{ "a":1}\n')
    with pytest.raises(ServerRuntimeLockError):
        parse_canonical_runtime_lock_bytes(b'{"a":1}\r\n')
    with pytest.raises(TypeError):
        parse_canonical_runtime_lock_bytes(bytearray(b"{}\n"))


def test_any_byte_mutation_cannot_receive_verified_type() -> None:
    raw = _raw()
    mutated = raw.replace(b'"HOLD"', b'"PASS"', 1)
    with pytest.raises(ServerRuntimeLockError, match="artifact SHA-256"):
        verify_server_runtime_lock_bytes(mutated)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("status",), "PASS"),
        (("gate_decision",), "GO"),
        (("research_authorized",), True),
        (("research_authorized",), 0),
        (("source_authority", "traffic_time_advanced"), True),
        (("source_authority", "sumo_process_started_for_traffic"), True),
        (
            (
                "source_authority",
                "audit_records",
                0,
                "observation_scope",
            ),
            ["NETCONVERT_LOCAL_SCHEMA_DIAGNOSTIC"],
        ),
        (("server_only_policy", "local_simulation_step_calls"), "ALLOWED"),
        (("server_gate_records", 0, "status"), "PASS"),
        (("role_records", 0, "runtime_gate_status"), "PASS"),
        (("role_records", 0, "research_authorized"), True),
        (("role_records", 0, "python_semver"), "3.11.14"),
        (("role_records", 1, "sumo_semver"), "1.25.0"),
        (("role_records", 1, "xml_validation_required"), False),
        (("role_records", 1, "xml_validation_mode"), "always"),
        (
            ("role_records", 1, "xml_schema_resolution"),
            "SUMO_HOME_DATA_XSD_REQUIRED",
        ),
        (("role_records", 2, "import_modules"), ["traci"]),
        (("cross_host_identity_constraints", 0, "gate_status"), "PASS"),
        (("tree_summary_records", 0, "file_count"), True),
        (("tree_summary_records", 0, "total_bytes"), 1),
        (("artifact_records", 0, "sha256"), "0" * 64),
        (("path_records", 0, "logical_path"), "../runtime/python"),
        (("path_records", 0, "logical_path"), "/home/redacted/python"),
    ],
)
def test_semantic_mutations_are_rejected(
    path: tuple[object, ...],
    value: object,
) -> None:
    payload = _payload()
    target: object = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    _rehash(payload)
    with pytest.raises(ServerRuntimeLockError):
        validate_server_runtime_lock_payload(payload)


def test_runtime_role_cannot_omit_local_validation_mode() -> None:
    payload = _payload()
    payload["role_records"][0].pop("xml_validation_mode")
    _rehash(payload)
    with pytest.raises(ServerRuntimeLockError, match="role keys are not exact"):
        validate_server_runtime_lock_payload(payload)


def test_duplicate_role_path_and_hash_are_rejected() -> None:
    payload = _payload()
    payload["role_records"][1]["role_id"] = payload["role_records"][0]["role_id"]
    _rehash(payload)
    with pytest.raises(ServerRuntimeLockError):
        validate_server_runtime_lock_payload(payload)

    payload = _payload()
    payload["path_records"][1]["logical_path"] = payload["path_records"][0][
        "logical_path"
    ]
    _rehash(payload)
    with pytest.raises(ServerRuntimeLockError, match="duplicate path"):
        validate_server_runtime_lock_payload(payload)

    payload = _payload()
    payload["artifact_records"][1]["sha256"] = payload["artifact_records"][0][
        "sha256"
    ]
    _rehash(payload)
    with pytest.raises(ServerRuntimeLockError):
        validate_server_runtime_lock_payload(payload)


def test_nfd_and_control_strings_are_rejected_before_hash_trust() -> None:
    payload = _payload()
    payload["document_id"] = "Cafe\u0301"
    _rehash(payload)
    with pytest.raises(ServerRuntimeLockError, match="NFC"):
        validate_server_runtime_lock_payload(payload)

    payload = _payload()
    payload["document_id"] = "bad\u0000id"
    _rehash(payload)
    with pytest.raises(ServerRuntimeLockError, match="control"):
        validate_server_runtime_lock_payload(payload)


def test_payload_digest_helper_and_semantic_audit_agree() -> None:
    payload = parse_canonical_runtime_lock_bytes(_raw())
    assert runtime_lock_payload_sha256(payload) == EXPECTED_PAYLOAD_SHA256
    audit = validate_server_runtime_lock_payload(payload)
    assert audit.payload_sha256 == EXPECTED_PAYLOAD_SHA256


def test_contract_remains_draft_hold_not_run() -> None:
    payload = _payload()
    assert payload["status"] == "DRAFT_NOT_RUN"
    assert payload["gate_decision"] == "HOLD"
    assert payload["research_authorized"] is False
    assert {row["status"] for row in payload["server_gate_records"]} == {
        "NOT_RUN"
    }
    assert {row["runtime_gate_status"] for row in payload["role_records"]} == {
        "NOT_RUN"
    }
    assert payload["failure_governance"]["current_launch_status"] == (
        "NOT_IMPLEMENTED_FAIL_CLOSED"
    )

def test_verified_receipt_is_not_copyable_mutable_pickleable_or_token_issued() -> None:
    verified = verify_server_runtime_lock_bytes(_raw())
    with pytest.raises(AttributeError):
        verified._artifact_sha256 = "0" * 64
    with pytest.raises(TypeError):
        copy.copy(verified)
    with pytest.raises(TypeError):
        copy.deepcopy(verified)
    with pytest.raises(TypeError):
        pickle.dumps(verified)
    assert not hasattr(runtime_module, "_TOKEN")
    assert verified.research_authorized is False
    assert verified.is_authorization_capability is False


def test_exact_artifact_length_is_checked_before_hashing() -> None:
    raw = _raw()
    assert len(raw) == FROZEN_RUNTIME_LOCK_ARTIFACT_BYTE_COUNT == 15089
    with pytest.raises(ServerRuntimeLockError, match="byte count"):
        verify_server_runtime_lock_bytes(raw + b" ")
    with pytest.raises(ServerRuntimeLockError, match="byte count"):
        verify_server_runtime_lock_bytes(raw[:-1])


def test_parser_resource_limits_and_exceptions_are_fail_closed() -> None:
    with pytest.raises(ServerRuntimeLockError, match="parser byte limit"):
        parse_canonical_runtime_lock_bytes(b" " * (MAX_PARSE_ARTIFACT_BYTES + 1))

    nested = b'{"x":' + b"[" * (MAX_JSON_DEPTH + 2) + b"0" + b"]" * (
        MAX_JSON_DEPTH + 2
    ) + b"}\n"
    with pytest.raises(ServerRuntimeLockError):
        parse_canonical_runtime_lock_bytes(nested)

    nodes = b'{"x":[' + b",".join(b"0" for _ in range(MAX_JSON_NODES + 1)) + b"]}\n"
    with pytest.raises(ServerRuntimeLockError, match="node count"):
        parse_canonical_runtime_lock_bytes(nodes)

    long_string = b'{"x":"' + b"a" * (MAX_JSON_STRING_UTF8_BYTES + 1) + b'"}\n'
    with pytest.raises(ServerRuntimeLockError, match="string-byte"):
        parse_canonical_runtime_lock_bytes(long_string)

    with pytest.raises(ServerRuntimeLockError, match="integer"):
        parse_canonical_runtime_lock_bytes(b'{"x":9223372036854775808}\n')
    with pytest.raises(ServerRuntimeLockError, match="Unicode scalar"):
        parse_canonical_runtime_lock_bytes(b'{"x":"\\ud800"}\n')
    with pytest.raises(ServerRuntimeLockError):
        parse_canonical_runtime_lock_bytes(b"[" * 1000 + b"]" * 1000 + b"\n")


@pytest.mark.parametrize(
    "path",
    [
        "a\x00.py",
        "a\r.py",
        "a\n.py",
        "a\\b.py",
        "Cafe\u0301.py",
        "a\x1f.py",
        "\ud800.py",
    ],
)
def test_tree_digest_rejects_noncanonical_path_text(path: str) -> None:
    with pytest.raises(ServerRuntimeLockError):
        source_tree_records_sha256(((path, 1, ABC_SHA256),))


def test_tree_digest_enforces_count_path_and_total_byte_limits() -> None:
    too_many = tuple(
        (f"{index:05d}.py", 0, EMPTY_SHA256)
        for index in range(MAX_TREE_RECORDS + 1)
    )
    with pytest.raises(ServerRuntimeLockError, match="record count"):
        source_tree_records_sha256(too_many)
    with pytest.raises(ServerRuntimeLockError, match="path.*byte limit"):
        source_tree_records_sha256(
            (("a" * (MAX_TREE_PATH_UTF8_BYTES + 1), 0, EMPTY_SHA256),)
        )
    with pytest.raises(ServerRuntimeLockError, match="total bytes"):
        source_tree_records_sha256(
            (("a.py", MAX_TREE_TOTAL_BYTES + 1, EMPTY_SHA256),)
        )


@pytest.mark.parametrize(
    "value",
    [
        "research.example.com",
        "2001:db8::1",
        "2001:0db8:0000:0000:0000:ff00:0042:8329",
        "node:2200",
        "192.0.2.1",
        "PASSWORD",
    ],
)
def test_generic_endpoint_and_credential_values_are_rejected(value: str) -> None:
    payload = _payload()
    payload["document_id"] = value
    _rehash(payload)
    with pytest.raises(ServerRuntimeLockError, match="endpoint/credential"):
        validate_server_runtime_lock_payload(payload)


def test_credential_like_key_is_rejected() -> None:
    payload = _payload()
    payload["canonicalization"]["api_key"] = "REDACTED"
    _rehash(payload)
    with pytest.raises(ServerRuntimeLockError, match="endpoint/credential"):
        validate_server_runtime_lock_payload(payload)


@pytest.mark.parametrize(
    ("registry", "index", "field", "value"),
    [
        ("artifact_records", 0, "component_kind", "PYTHON_EXECUTABLE"),
        ("tree_summary_records", 0, "tree_kind", "SUMOLIB_PYTHON_SOURCE"),
        ("tree_summary_records", 0, "include_suffixes", [".xml"]),
        ("path_records", 1, "target_kind", "DIRECTORY"),
        ("path_records", 1, "target_id", "SUMO_118_SUMO_ELF"),
        ("role_records", 0, "sumo_path_id", "GPU1_NETCONVERT"),
    ],
)
def test_every_registry_value_is_frozen_by_independent_section_root(
    registry: str,
    index: int,
    field: str,
    value: object,
) -> None:
    payload = _payload()
    payload[registry][index][field] = value
    _rehash(payload)
    with pytest.raises(ServerRuntimeLockError):
        validate_server_runtime_lock_payload(payload)


def test_cross_host_claim_is_selected_identity_only() -> None:
    payload = _payload()
    constraint = payload["cross_host_identity_constraints"][0]
    assert constraint["identity_scope"] == (
        "SELECTED_ARTIFACT_AND_TREE_IDENTITY_ONLY"
    )
    assert constraint["complete_runtime_byte_identity_claim"].startswith(
        "FORBIDDEN_UNTIL_ELF_REALPATH_DYNAMIC_LOADER"
    )
    gates = {row["gate_id"]: row for row in payload["server_gate_records"]}
    assert gates["T2-RUNTIME-SV05"]["purpose"] == (
        "CROSS_HOST_SELECTED_ARTIFACT_AND_TREE_IDENTITY"
    )
    assert all(row["status"] == "NOT_RUN" for row in gates.values())
