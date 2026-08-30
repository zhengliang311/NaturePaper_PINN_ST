from __future__ import annotations

import base64
import copy
import hashlib
import inspect
import json
import os
import pickle
import runpy
import stat
import struct
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

import cascade_pinn.sumo.server_runtime_attestation_v05 as attestation_module
from cascade_pinn.sumo.server_runtime_attestation_v05 import (
    ATTESTATION_SCHEMA_VERSION,
    MAX_ATTESTATION_BYTES,
    TOY_EDGES_SHA256,
    TOY_NODES_SHA256,
    ServerRuntimeAttestationError,
    VerifiedServerRuntimeAttestation,
    VerifiedSV05SelectedIdentity,
    aggregate_sv05_selected_identity,
    canonical_attestation_json_bytes,
    parse_canonical_attestation_bytes,
    verify_server_runtime_attestation_bytes,
)
from cascade_pinn.sumo.server_runtime_v05 import ServerRuntimeLockError

ROOT = Path(__file__).resolve().parents[2]
LOCK_PATH = (
    ROOT
    / "configs"
    / "environments"
    / "t2_sumo_server_runtime_lock_v0.1.yaml"
)
COLLECTOR_PATH = (
    ROOT
    / "scripts"
    / "sumo"
    / "collect_server_runtime_attestation_v05.py"
)
OPERATOR_PATH = (
    ROOT
    / "scripts"
    / "sumo"
    / "operator_server_runtime_capture_v05.py"
)
REMOTE_WRAPPER_PATH = (
    ROOT
    / "scripts"
    / "sumo"
    / "remote_server_runtime_capture_wrapper_v05.py"
)
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
NETCONVERT_SUCCESS_STDOUT_SHA256 = hashlib.sha256(b"Success.\n").hexdigest()
SCHEMA_PROBE_PROFILE_ID = "T2-NETCONVERT-PLAINXML-LOCAL-XSD-v1"
SCHEMA_RESOLUTION_POLICY = "SUMO_HOME_DATA_XSD_LOCAL_ONLY_NO_NETWORK_FALLBACK"
TREE_KNOWN_ANSWER = (
    "d524b7bfd1dd051b93240da9edb75f92b7f23aa12722e070705df9e7828aeb4e"
)
ELF_PARSER_ALGORITHM = "T2-ELF-PT-INTERP-STDLIB-v1"


def _lock_raw() -> bytes:
    return LOCK_PATH.read_bytes()


def _lock() -> dict[str, object]:
    value = json.loads(_lock_raw())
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


def _fixture(
    role_id: str = "GPU1_ISOLATED_SUMO_1_25_REFERENCE",
) -> dict[str, object]:
    roles = {
        item["role_id"]: item
        for item in _lock()["role_records"]  # type: ignore[index]
    }
    role = roles[role_id]
    purposes = (
        ("T2-RUNTIME-SV01", "VERSION_OS_ARCH_LOGICAL_AND_REALPATH_READBACK"),
        (
            "T2-RUNTIME-SV02",
            "ELF_BINARY_DYNAMIC_LOADER_AND_DEPENDENCY_HASH_READBACK",
        ),
        (
            "T2-RUNTIME-SV03",
            "PYTHON_TRACI_SUMOLIB_TREE_AND_IMPORT_READBACK",
        ),
        (
            "T2-RUNTIME-SV04",
            "SUMO_HOME_ENVIRONMENT_AND_SCHEMA_RESOLUTION_READBACK",
        ),
    )
    return {
        "artifact_evidence": [],
        "capture_id": f"{role_id}.SOFTWARE.FIXTURE",
        "capture_process": {},
        "capture_sequence": 0,
        "captured_at_utc": "NOT_RUN",
        "domain_scope": "road_transportation_network_only",
        "durability": {
            "method": "WRITE_FSYNC_CLOSE_REOPEN_BYTE_COMPARE",
            "status": "NOT_RUN",
        },
        "environment": {},
        "evidence_status": "NOT_RUN_SOFTWARE_FIXTURE",
        "gate_results": [
            {
                "gate_id": gate_id,
                "purpose": purpose,
                "status": "NOT_RUN",
            }
            for gate_id, purpose in purposes
        ],
        "host_id": role["host_id"],
        "import_evidence": [],
        "import_probe": {
            "argv_flags": ["-B", "-S"],
            "python_path_id": role["python_path_id"],
            "return_code": -1,
            "status": "NOT_RUN",
            "stderr_sha256": EMPTY_SHA256,
            "stdout_sha256": EMPTY_SHA256,
        },
        "platform": {},
        "role_class": role["role_class"],
        "role_id": role_id,
        "run_id": "SOFTWARE.RUNTIME.ATTESTATION.TEST",
        "runtime_lock": {
            "artifact_byte_count": 15089,
            "artifact_sha256": (
                "ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb"
            ),
            "payload_sha256": (
                "dfb09040cfc78642faf34c23e17f232ee773ad7f15b5a6ae9691902f665845b4"
            ),
        },
        "schema_probe": {
            "probe_profile_id": SCHEMA_PROBE_PROFILE_ID,
            "schema_resolution_policy": SCHEMA_RESOLUTION_POLICY,
            "status": "NOT_RUN",
            "warnings_suppressed": False,
            "xml_validation_mode": "local",
        },
        "schema_version": ATTESTATION_SCHEMA_VERSION,
        "traffic_safety": {
            "netconvert_schema_probe_only": False,
            "simulation_step_called": False,
            "sumo_traffic_process_started": False,
            "traci_imported_in_collector_process": False,
        },
        "tool_evidence": [],
        "tree_evidence": [],
    }


def _fixture_raw(role_id: str = "GPU1_ISOLATED_SUMO_1_25_REFERENCE") -> bytes:
    return _independent_canonical(_fixture(role_id))


def _server_capture_fixture() -> dict[str, object]:
    """Construct a complete, synthetic receipt for verifier red-team tests."""

    lock = _lock()
    role = next(
        item
        for item in lock["role_records"]  # type: ignore[index]
        if item["role_id"] == "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
    )
    paths = {
        item["path_id"]: item
        for item in lock["path_records"]  # type: ignore[index]
    }
    artifacts = {
        item["artifact_id"]: item
        for item in lock["artifact_records"]  # type: ignore[index]
    }
    trees = {
        item["tree_summary_id"]: item
        for item in lock["tree_summary_records"]  # type: ignore[index]
    }
    component_specs = (
        ("SUMO", "sumo_path_id", "/runtime/sumo/bin/sumo", "Eclipse SUMO sumo 1.25.0"),
        (
            "NETCONVERT",
            "netconvert_path_id",
            "/runtime/sumo/bin/netconvert",
            "Eclipse SUMO netconvert 1.25.0",
        ),
        (
            "DUAROUTER",
            "duarouter_path_id",
            "/runtime/sumo/bin/duarouter",
            "Eclipse SUMO duarouter 1.25.0",
        ),
        ("PYTHON", "python_path_id", "/runtime/python/bin/python3.11", "Python 3.11.15"),
    )
    interpreter_sha = "a" * 64
    interpreter = {
        "byte_count": 123,
        "final_byte_count": 123,
        "final_sha256": interpreter_sha,
        "logical_path": "/lib64/ld-linux-x86-64.so.2",
        "realpath": "/lib64/ld-linux-x86-64.so.2",
        "resolution_kind": "FILE",
        "sha256": interpreter_sha,
        "soname": "ld-linux-x86-64.so.2",
    }
    artifact_evidence: list[dict[str, object]] = []
    for index, (component, role_key, logical, version) in enumerate(
        component_specs
    ):
        path_id = role[role_key]
        path_spec = paths[path_id]
        digest = artifacts[path_spec["target_id"]]["sha256"]
        byte_count = 1000 + index
        artifact_evidence.append(
            {
                "byte_count": byte_count,
                "component_id": component,
                "contract_logical_path": path_spec["logical_path"],
                "elf_interpreter": dict(interpreter),
                "elf_parser_algorithm": ELF_PARSER_ALGORITHM,
                "elf_parser_status": "PASS",
                "final_byte_count": byte_count,
                "final_sha256": digest,
                "ldd_complete": True,
                "ldd_dependencies": [dict(interpreter)],
                "ldd_exit_code": 0,
                "ldd_stderr_sha256": EMPTY_SHA256,
                "logical_path": logical,
                "path_id": path_id,
                "realpath": logical,
                "sha256": digest,
                "version_first_line": version,
                "version_return_code": 0,
                "version_stderr_sha256": EMPTY_SHA256,
                "version_stdout_sha256": hashlib.sha256(
                    (version + "\n").encode()
                ).hexdigest(),
            }
        )

    tree_specs = (
        ("TRACI_PYTHON_SOURCE", "traci_tree_path_id", "/runtime/sumo/tools/traci"),
        (
            "SUMOLIB_PYTHON_SOURCE",
            "sumolib_tree_path_id",
            "/runtime/sumo/tools/sumolib",
        ),
        ("SUMO_XML_SCHEMA", "xsd_tree_path_id", "/runtime/sumo/data/xsd"),
        ("SUMO_TYPEMAP", "typemap_tree_path_id", "/runtime/sumo/data/typemap"),
    )
    tree_evidence: list[dict[str, object]] = []
    for tree_kind, role_key, logical in tree_specs:
        path_id = role[role_key]
        path_spec = paths[path_id]
        expected = trees[path_spec["target_id"]]
        tree_evidence.append(
            {
                "contract_logical_path": path_spec["logical_path"],
                "file_count": expected["file_count"],
                "final_file_count": expected["file_count"],
                "final_realpath": logical,
                "final_total_bytes": expected["total_bytes"],
                "final_tree_sha256": expected["tree_sha256"],
                "include_suffixes": expected["include_suffixes"],
                "logical_path": logical,
                "path_id": path_id,
                "realpath": logical,
                "total_bytes": expected["total_bytes"],
                "tree_kind": tree_kind,
                "tree_sha256": expected["tree_sha256"],
                "tree_summary_id": path_spec["target_id"],
            }
        )

    import_evidence = []
    for module, tree in zip(("traci", "sumolib"), tree_evidence[:2], strict=True):
        origin = f"{tree['realpath']}/__init__.py"
        digest = hashlib.sha256(module.encode()).hexdigest()
        import_evidence.append(
            {
                "final_origin_byte_count": len(module),
                "final_origin_realpath": origin,
                "final_origin_sha256": digest,
                "module": module,
                "origin_byte_count": len(module),
                "origin_logical_path": origin,
                "origin_realpath": origin,
                "origin_sha256": digest,
                "relative_path": "__init__.py",
                "tree_summary_id": tree["tree_summary_id"],
            }
        )

    python_record = artifact_evidence[3]
    nodes_size = len(attestation_module._TOY_NODES)
    edges_size = len(attestation_module._TOY_EDGES)
    purposes = (
        ("T2-RUNTIME-SV01", "VERSION_OS_ARCH_LOGICAL_AND_REALPATH_READBACK"),
        (
            "T2-RUNTIME-SV02",
            "ELF_BINARY_DYNAMIC_LOADER_AND_DEPENDENCY_HASH_READBACK",
        ),
        (
            "T2-RUNTIME-SV03",
            "PYTHON_TRACI_SUMOLIB_TREE_AND_IMPORT_READBACK",
        ),
        (
            "T2-RUNTIME-SV04",
            "SUMO_HOME_ENVIRONMENT_AND_SCHEMA_RESOLUTION_READBACK",
        ),
    )
    return {
        "artifact_evidence": artifact_evidence,
        "capture_id": "GPU1.SYNTHETIC.SERVER.CAPTURE",
        "capture_process": {
            "executable_byte_count": python_record["byte_count"],
            "executable_logical_path": python_record["logical_path"],
            "executable_realpath": python_record["realpath"],
            "executable_sha256": python_record["sha256"],
            "pid": 101,
            "ppid": 1,
            "process_start_ticks": 12345,
        },
        "capture_sequence": 1,
        "captured_at_utc": "2026-08-28T00:00:00.000000Z",
        "domain_scope": "road_transportation_network_only",
        "durability": {
            "method": "WRITE_FSYNC_CLOSE_REOPEN_BYTE_COMPARE",
            "status": "PASS",
        },
        "environment": {
            "ld_library_path_raw": "",
            "ld_preload_raw": "",
            "path_raw": "/usr/bin:/bin",
            "pythonpath_entries": ["/runtime/sumo/tools"],
            "pythonpath_raw": "/runtime/sumo/tools",
            "sumo_home_logical_path": "/runtime/sumo",
            "sumo_home_raw": "/runtime/sumo",
            "sumo_home_realpath": "/runtime/sumo",
            "tools_prepend_realpath": "/runtime/sumo/tools",
        },
        "evidence_status": "SERVER_CAPTURE",
        "gate_results": [
            {"gate_id": gate, "purpose": purpose, "status": "PASS"}
            for gate, purpose in purposes
        ],
        "host_id": role["host_id"],
        "import_evidence": import_evidence,
        "import_probe": {
            "argv_flags": ["-B", "-S"],
            "python_path_id": role["python_path_id"],
            "return_code": 0,
            "status": "PASS",
            "stderr_sha256": EMPTY_SHA256,
            "stdout_sha256": hashlib.sha256(b"synthetic-imports\n").hexdigest(),
        },
        "platform": {
            "kernel_family": "Linux",
            "kernel_release": "synthetic",
            "machine_architecture": "x86_64",
            "python_semver": "3.11.15",
            "python_version_first_line": "Python 3.11.15",
        },
        "role_class": role["role_class"],
        "role_id": role["role_id"],
        "run_id": "SYNTHETIC.RUNTIME.ATTESTATION.TEST",
        "runtime_lock": _fixture()["runtime_lock"],
        "schema_probe": {
            "edges_final_byte_count": edges_size,
            "edges_final_sha256": TOY_EDGES_SHA256,
            "edges_initial_byte_count": edges_size,
            "edges_initial_sha256": TOY_EDGES_SHA256,
            "edges_plain_xml_sha256": TOY_EDGES_SHA256,
            "netconvert_path_id": role["netconvert_path_id"],
            "network_output_byte_count": 10,
            "network_output_sha256": hashlib.sha256(b"<net/>\n").hexdigest(),
            "network_root_tag": "net",
            "nodes_final_byte_count": nodes_size,
            "nodes_final_sha256": TOY_NODES_SHA256,
            "nodes_initial_byte_count": nodes_size,
            "nodes_initial_sha256": TOY_NODES_SHA256,
            "nodes_plain_xml_sha256": TOY_NODES_SHA256,
            "return_code": 0,
            "status": "PASS",
            "stderr_byte_count": 0,
            "stderr_sha256": EMPTY_SHA256,
            "stdout_byte_count": len(b"Success.\n"),
            "stdout_sha256": NETCONVERT_SUCCESS_STDOUT_SHA256,
            "probe_profile_id": SCHEMA_PROBE_PROFILE_ID,
            "schema_resolution_policy": SCHEMA_RESOLUTION_POLICY,
            "warnings_suppressed": False,
            "xml_validation_mode": "local",
        },
        "schema_version": ATTESTATION_SCHEMA_VERSION,
        "traffic_safety": {
            "netconvert_schema_probe_only": True,
            "simulation_step_called": False,
            "sumo_traffic_process_started": False,
            "traci_imported_in_collector_process": False,
        },
        "tool_evidence": [
            {
                "byte_count": 512,
                "final_byte_count": 512,
                "final_sha256": "c" * 64,
                "logical_path": "/usr/bin/ldd",
                "observation_count": 10,
                "realpath": "/usr/bin/ldd",
                "sha256": "c" * 64,
                "tool_id": "LDD",
            }
        ],
        "tree_evidence": tree_evidence,
    }


def test_not_run_fixture_verifies_without_promoting_any_gate() -> None:
    raw = _fixture_raw()
    verified = verify_server_runtime_attestation_bytes(_lock_raw(), raw)
    assert type(verified) is VerifiedServerRuntimeAttestation
    assert verified.role_id == "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
    assert verified.run_id == "SOFTWARE.RUNTIME.ATTESTATION.TEST"
    assert verified.capture_sequence == 0
    assert verified.is_server_capture is False
    assert verified.gate_statuses == tuple(
        (f"T2-RUNTIME-SV0{index}", "NOT_RUN")
        for index in range(1, 5)
    )
    assert verified.artifact_sha256 == hashlib.sha256(raw).hexdigest()
    assert verified.research_authorized is False
    assert verified.is_authorization_capability is False


def test_verifier_uses_only_raw_lock_and_receipt_bytes() -> None:
    assert attestation_module.__all__ == (
        "VerifiedServerRuntimeAttestation",
        "VerifiedSV05SelectedIdentity",
        "aggregate_sv05_selected_identity",
        "verify_server_runtime_attestation_bytes",
    )
    assert tuple(
        inspect.signature(
            verify_server_runtime_attestation_bytes
        ).parameters
    ) == ("runtime_lock_raw", "attestation_raw")
    assert tuple(
        inspect.signature(aggregate_sv05_selected_identity).parameters
    ) == (
        "runtime_lock_raw",
        "reference_attestation_raw",
        "candidate_attestation_raw",
    )
    with pytest.raises(TypeError):
        verify_server_runtime_attestation_bytes(
            bytearray(_lock_raw()), _fixture_raw()  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), bytearray(_fixture_raw())  # type: ignore[arg-type]
        )


def test_verified_types_are_immutable_nonserializable_and_verifier_only() -> None:
    with pytest.raises(TypeError):
        VerifiedServerRuntimeAttestation()
    with pytest.raises(TypeError):
        VerifiedSV05SelectedIdentity()
    verified = verify_server_runtime_attestation_bytes(
        _lock_raw(), _fixture_raw()
    )
    with pytest.raises(AttributeError):
        verified._run_id = "CHANGED"  # type: ignore[misc]
    with pytest.raises(TypeError):
        copy.copy(verified)
    with pytest.raises(TypeError):
        copy.deepcopy(verified)
    with pytest.raises(TypeError):
        pickle.dumps(verified)


def test_exact_runtime_lock_bytes_are_reverified() -> None:
    mutated = bytearray(_lock_raw())
    mutated[100] ^= 1
    with pytest.raises((ServerRuntimeAttestationError, ServerRuntimeLockError)):
        verify_server_runtime_attestation_bytes(
            bytes(mutated), _fixture_raw()
        )


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("domain_scope",), "computer_network"),
        (("evidence_status",), "SERVER_CAPTURE"),
        (("capture_sequence",), 1),
        (("captured_at_utc",), "2026-08-28T00:00:00.000000Z"),
        (("runtime_lock", "artifact_byte_count"), 14542),
        (("runtime_lock", "artifact_sha256"), "0" * 64),
        (("schema_probe", "status"), "PASS"),
        (("import_probe", "status"), "PASS"),
        (("durability", "status"), "PASS"),
        (("traffic_safety", "simulation_step_called"), True),
        (("gate_results", 0, "status"), "PASS"),
    ],
)
def test_not_run_fixture_cannot_carry_promoted_claims(
    path: tuple[object, ...], value: object
) -> None:
    payload = _fixture()
    target: object = payload
    for item in path[:-1]:
        target = target[item]  # type: ignore[index]
    target[path[-1]] = value  # type: ignore[index]
    with pytest.raises(ServerRuntimeAttestationError):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


@pytest.mark.parametrize("invalid", (False, True, "0", None))
def test_not_run_capture_sequence_requires_exact_integer(invalid: object) -> None:
    payload = _fixture()
    payload["capture_sequence"] = invalid
    with pytest.raises(ServerRuntimeAttestationError, match="valid integer"):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


@pytest.mark.parametrize("invalid", (True, 0, 1, "false", None))
def test_not_run_schema_warning_flag_requires_exact_false(
    invalid: object,
) -> None:
    payload = _fixture()
    payload["schema_probe"]["warnings_suppressed"] = invalid  # type: ignore[index]
    with pytest.raises(ServerRuntimeAttestationError, match="probe is not frozen"):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


@pytest.mark.parametrize(
    "field",
    (
        "netconvert_schema_probe_only",
        "simulation_step_called",
        "sumo_traffic_process_started",
        "traci_imported_in_collector_process",
    ),
)
@pytest.mark.parametrize("invalid", (True, 0, 1, "false", None))
def test_not_run_traffic_safety_requires_exact_false(
    field: str, invalid: object
) -> None:
    payload = _fixture()
    payload["traffic_safety"][field] = invalid  # type: ignore[index]
    with pytest.raises(ServerRuntimeAttestationError, match="traffic status"):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


def test_fixture_cannot_carry_runtime_evidence() -> None:
    payload = _fixture()
    payload["artifact_evidence"] = [{}]
    with pytest.raises(ServerRuntimeAttestationError):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


def test_canonical_parser_rejects_ambiguous_or_unsafe_bytes() -> None:
    with pytest.raises(ServerRuntimeAttestationError, match="duplicate"):
        parse_canonical_attestation_bytes(b'{"a":1,"a":2}\n')
    with pytest.raises(ServerRuntimeAttestationError, match="number"):
        parse_canonical_attestation_bytes(b'{"a":1.0}\n')
    with pytest.raises(ServerRuntimeAttestationError):
        parse_canonical_attestation_bytes(b'{ "a":1}\n')
    with pytest.raises(ServerRuntimeAttestationError):
        parse_canonical_attestation_bytes(b'{"a":1}\r\n')
    with pytest.raises(ServerRuntimeAttestationError):
        parse_canonical_attestation_bytes(b'{"a":"http://x"}\n')
    with pytest.raises(ServerRuntimeAttestationError):
        parse_canonical_attestation_bytes(b'{"password":"x"}\n')
    with pytest.raises(ServerRuntimeAttestationError):
        parse_canonical_attestation_bytes(b"\xef\xbb\xbf{}\n")
    with pytest.raises(ServerRuntimeAttestationError):
        parse_canonical_attestation_bytes(b"{}\n\n")
    with pytest.raises(ServerRuntimeAttestationError):
        parse_canonical_attestation_bytes(b"{" + b"a" * MAX_ATTESTATION_BYTES + b"}\n")


def test_canonical_serializer_matches_independent_implementation() -> None:
    payload = _fixture()
    assert canonical_attestation_json_bytes(payload) == _independent_canonical(
        payload
    )

def test_sv05_refuses_not_run_software_fixtures() -> None:
    reference = _fixture_raw(
        "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
    )
    candidate = _fixture_raw(
        "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE"
    )
    with pytest.raises(
        ServerRuntimeAttestationError,
        match="SV01-SV04 must PASS",
    ):
        aggregate_sv05_selected_identity(
            _lock_raw(), reference, candidate
        )


def test_toy_probe_preimages_are_frozen_across_modules() -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    assert (
        collector["MAX_SCHEMA_OUTPUT_BYTES"]
        == attestation_module.MAX_SCHEMA_OUTPUT_BYTES
        == 1 << 20
    )
    assert (
        hashlib.sha256(collector["_TOY_NODES"]).hexdigest()
        == TOY_NODES_SHA256
    )
    assert (
        hashlib.sha256(collector["_TOY_EDGES"]).hexdigest()
        == TOY_EDGES_SHA256
    )
    probe = collector["_schema_probe"](
        enabled=False,
        netconvert="/not/executed/netconvert",
        netconvert_path_id="GPU1_NETCONVERT",
        environment={},
        output_parent=ROOT,
    )
    assert probe == {
        "edges_final_byte_count": 0,
        "edges_final_sha256": EMPTY_SHA256,
        "edges_initial_byte_count": 0,
        "edges_initial_sha256": EMPTY_SHA256,
        "edges_plain_xml_sha256": TOY_EDGES_SHA256,
        "netconvert_path_id": "GPU1_NETCONVERT",
        "network_output_byte_count": 0,
        "network_output_sha256": EMPTY_SHA256,
        "network_root_tag": "",
        "nodes_final_byte_count": 0,
        "nodes_final_sha256": EMPTY_SHA256,
        "nodes_initial_byte_count": 0,
        "nodes_initial_sha256": EMPTY_SHA256,
        "nodes_plain_xml_sha256": TOY_NODES_SHA256,
        "probe_profile_id": SCHEMA_PROBE_PROFILE_ID,
        "return_code": -1,
        "schema_resolution_policy": SCHEMA_RESOLUTION_POLICY,
        "status": "NOT_RUN",
        "stderr_byte_count": 0,
        "stderr_sha256": EMPTY_SHA256,
        "stdout_byte_count": 0,
        "stdout_sha256": EMPTY_SHA256,
        "warnings_suppressed": False,
        "xml_validation_mode": "local",
    }


def test_collector_tree_algorithm_matches_hardcoded_known_answer(
    tmp_path: Path,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    root = tmp_path / "tree"
    (root / "sub").mkdir(parents=True)
    (root / "a.py").write_bytes(b"abc")
    (root / "sub" / "b.py").write_bytes(b"")
    globals_ = collector["_tree_summary"].__globals__
    original_absolute = globals_["_absolute_logical"]
    globals_["_absolute_logical"] = (
        lambda value, _name: str(Path(value).absolute())
    )
    try:
        record = collector["_tree_summary"](
            path=str(root),
            suffix=".py",
            expected={
                "file_count": 2,
                "include_suffixes": [".py"],
                "total_bytes": 3,
                "tree_kind": "KNOWN_ANSWER",
                "tree_sha256": TREE_KNOWN_ANSWER,
                "tree_summary_id": "KNOWN_ANSWER_TREE",
            },
            path_id="KNOWN_ANSWER_PATH",
            contract_logical_path="KNOWN_ANSWER_ROOT",
        )
    finally:
        globals_["_absolute_logical"] = original_absolute
    assert record["tree_sha256"] == TREE_KNOWN_ANSWER
    assert record["file_count"] == 2
    assert record["total_bytes"] == 3


def test_collector_ldd_parser_accounts_for_file_and_virtual_lines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    completed = __import__("subprocess").CompletedProcess(
        ["ldd", "/frozen/tool"],
        0,
        (
            b"\tlinux-vdso.so.1 (0x00007fff00000000)\n"
            b"\tlibz.so.1 => /lib/libz.so.1 (0x00007f0000000000)\n"
            b"\t/lib64/ld-linux-x86-64.so.2 (0x00007f0000000000)\n"
        ),
        b"",
    )

    def fake_run(
        argv: list[str], *, environment: dict[str, str]
    ) -> object:
        assert environment == {"PATH": "/usr/bin"}
        assert argv == ["/usr/bin/ldd", "/frozen/tool"]
        return completed

    def fake_identity(path: str, *, soname: str) -> dict[str, object]:
        return {
            "byte_count": len(path),
            "logical_path": path,
            "realpath": path,
            "resolution_kind": "FILE",
            "sha256": hashlib.sha256(path.encode()).hexdigest(),
            "soname": soname,
        }

    globals_ = collector["_ldd_dependencies"].__globals__
    monkeypatch.setitem(globals_, "_run", fake_run)
    monkeypatch.setitem(globals_, "_file_identity", fake_identity)
    monkeypatch.setitem(
        globals_, "_observe_ldd_tool_identity", lambda _record: None
    )
    code, stderr_sha256, records = collector["_ldd_dependencies"](
        "/frozen/tool",
        environment={"PATH": "/usr/bin"},
        ldd_tool_evidence={},
    )
    assert code == 0
    assert stderr_sha256 == EMPTY_SHA256
    assert {item["resolution_kind"] for item in records} == {
        "FILE",
        "VIRTUAL",
    }
    assert [item["soname"] for item in records] == sorted(
        item["soname"] for item in records
    )


@pytest.mark.parametrize(
    "line",
    [
        b"\tlibmissing.so => not found\n",
        b"\tunparsed dependency output\n",
        b"\tstatically linked\n",
    ],
)
def test_collector_ldd_parser_fails_closed_on_incomplete_lines(
    line: bytes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    completed = __import__("subprocess").CompletedProcess(
        ["ldd", "/frozen/tool"], 0, line, b""
    )
    globals_ = collector["_ldd_dependencies"].__globals__
    monkeypatch.setitem(
        globals_, "_run", lambda _argv, *, environment: completed
    )
    monkeypatch.setitem(
        globals_, "_observe_ldd_tool_identity", lambda _record: None
    )
    with pytest.raises(collector["CollectionError"]):
        collector["_ldd_dependencies"](
            "/frozen/tool",
            environment={"PATH": "/usr/bin"},
            ldd_tool_evidence={},
        )


def test_collector_is_linux_server_only_and_has_no_traffic_step_api() -> None:
    source = COLLECTOR_PATH.read_text(encoding="utf-8")
    assert "platform.system() != \"Linux\"" in source
    assert "--xml-validation" in source
    assert "\"local\"" in source
    assert "--no-warnings" not in source
    assert "simulationStep(" not in source
    assert "traci.simulationStep" not in source
    assert "import socket" not in source
    assert "from socket" not in source
    assert "paramiko" not in source
    assert '"research_authorized":true' not in source
    assert "first_traffic_step" not in source
    assert "read" + "elf" not in source


def test_module_and_collector_do_not_import_sumo_or_traci() -> None:
    module_source = Path(attestation_module.__file__).read_text(
        encoding="utf-8"
    )
    for forbidden in (
        "import traci",
        "from traci",
        "import sumolib",
        "import libsumo",
        "simulationStep(",
    ):
        assert forbidden not in module_source
    collector_source = COLLECTOR_PATH.read_text(encoding="utf-8")
    assert "import traci" not in collector_source
    assert "import sumolib" not in collector_source


def test_all_checked_in_software_gate_statuses_remain_not_run() -> None:
    raw = _fixture_raw()
    assert b'"status":"PASS"' not in raw
    assert raw.count(b'"status":"NOT_RUN"') == 7
    verified = verify_server_runtime_attestation_bytes(_lock_raw(), raw)
    assert not verified.is_server_capture


def test_collector_exclusive_write_never_removes_existing_target(
    tmp_path: Path,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    target = tmp_path / "existing.receipt.json"
    target.write_bytes(b"owner-data")
    with pytest.raises(FileExistsError):
        collector["_write_durable_exclusive"](target, b"replacement\n")
    assert target.read_bytes() == b"owner-data"


def test_collector_rejects_nonempty_ldd_stderr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    completed = __import__("subprocess").CompletedProcess(
        ["ldd", "/frozen/tool"],
        0,
        b"\tlinux-vdso.so.1 (0x00007fff00000000)\n",
        b"warning\n",
    )
    globals_ = collector["_ldd_dependencies"].__globals__
    monkeypatch.setitem(
        globals_, "_run", lambda _argv, *, environment: completed
    )
    monkeypatch.setitem(
        globals_, "_observe_ldd_tool_identity", lambda _record: None
    )
    with pytest.raises(
        collector["CollectionError"], match="non-empty warning"
    ):
        collector["_ldd_dependencies"](
            "/frozen/tool",
            environment={"PATH": "/usr/bin"},
            ldd_tool_evidence={},
        )


@pytest.mark.parametrize(
    "environment",
    (
        {"PATH": "/usr/bin"},
        {"PATH": "/usr/bin:/bin", "LD_LIBRARY_PATH": "/tmp"},
        {"PATH": "/usr/bin:/bin", "LD_PRELOAD": "/tmp/lib.so"},
    ),
)
def test_collector_rejects_nonfrozen_formal_environment(
    environment: dict[str, str],
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    with pytest.raises(collector["CollectionError"], match="formal capture"):
        collector["_require_clean_subprocess_environment"](environment)


def test_collector_accepts_exact_clean_formal_environment() -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    collector["_require_clean_subprocess_environment"](
        {
            "PATH": "/usr/bin:/bin",
            "LD_LIBRARY_PATH": "",
            "LD_PRELOAD": "",
            "PYTHONPATH": "/runtime/sumo/tools:/deploy/src",
        }
    )


def test_ldd_tool_evidence_is_nofollow_reobserved_and_finalized(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    tool = tmp_path / "ldd"
    raw = b"#!/bin/sh\nexit 0\n"
    tool.write_bytes(raw)
    globals_ = collector["_initial_ldd_tool_evidence"].__globals__
    monkeypatch.setitem(globals_, "LDD_LOGICAL_PATH", str(tool.absolute()))
    monkeypatch.setitem(
        globals_,
        "_absolute_logical",
        lambda value, _name: str(Path(value).absolute()),
    )
    record = collector["_initial_ldd_tool_evidence"]()
    for _ in range(8):
        collector["_observe_ldd_tool_identity"](record)
    collector["_observe_ldd_tool_identity"](record, final=True)
    assert record["observation_count"] == 10
    assert record["sha256"] == hashlib.sha256(raw).hexdigest()
    assert record["final_sha256"] == record["sha256"]
    assert record["final_byte_count"] == record["byte_count"]
    tool.write_bytes(b"drifted\n")
    with pytest.raises(collector["CollectionError"], match="drifted"):
        collector["_observe_ldd_tool_identity"](record)


def _elf_image(
    *,
    elf_class: int = 2,
    data_encoding: int = 1,
    ident_version: int = 1,
    header_version: int = 1,
    magic: bytes = b"\x7fELF",
    ph_types: tuple[int, ...] = (3,),
    phnum: int | None = None,
    phoff: int | None = None,
    ehsize: int | None = None,
    phentsize: int | None = None,
    interp: bytes = b"/lib64/ld-linux-x86-64.so.2\x00",
    interp_offset: int | None = None,
    interp_size: int | None = None,
) -> bytes:
    """Build a tiny synthetic ELF; fields can be made adversarial."""

    endian = "<" if data_encoding == 1 else ">"
    expected_ehsize = 52 if elf_class == 1 else 64
    expected_phentsize = 32 if elf_class == 1 else 56
    actual_phoff = expected_ehsize
    payload_offset = actual_phoff + expected_phentsize * len(ph_types)
    header_phoff = actual_phoff if phoff is None else phoff
    header_phnum = len(ph_types) if phnum is None else phnum
    header_ehsize = expected_ehsize if ehsize is None else ehsize
    header_phentsize = (
        expected_phentsize if phentsize is None else phentsize
    )
    program_interp_offset = (
        payload_offset if interp_offset is None else interp_offset
    )
    program_interp_size = len(interp) if interp_size is None else interp_size
    ident = (
        magic
        + bytes((elf_class, data_encoding, ident_version, 0, 0))
        + b"\x00" * 7
    )
    if elf_class == 1:
        header = struct.pack(
            endian + "HHIIIIIHHHHHH",
            2,
            3,
            header_version,
            0,
            header_phoff,
            0,
            0,
            header_ehsize,
            header_phentsize,
            header_phnum,
            0,
            0,
            0,
        )
        programs = b"".join(
            struct.pack(
                endian + "IIIIIIII",
                p_type,
                program_interp_offset,
                0,
                0,
                program_interp_size,
                program_interp_size,
                0,
                1,
            )
            for p_type in ph_types
        )
    else:
        header = struct.pack(
            endian + "HHIQQQIHHHHHH",
            2,
            62,
            header_version,
            0,
            header_phoff,
            0,
            0,
            header_ehsize,
            header_phentsize,
            header_phnum,
            0,
            0,
            0,
        )
        programs = b"".join(
            struct.pack(
                endian + "IIQQQQQQ",
                p_type,
                0,
                program_interp_offset,
                0,
                0,
                program_interp_size,
                program_interp_size,
                1,
            )
            for p_type in ph_types
        )
    return ident + header + programs + interp


def _configure_elf_parser_for_local_test(
    collector: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    globals_ = collector["_parse_elf_interpreter"].__globals__  # type: ignore[attr-defined]
    monkeypatch.setitem(
        globals_,
        "_absolute_logical",
        lambda value, _name: str(Path(value).absolute()),
    )
    monkeypatch.setitem(
        globals_,
        "_file_identity",
        lambda path, *, soname: {
            "byte_count": 321,
            "logical_path": path,
            "realpath": path,
            "resolution_kind": "FILE",
            "sha256": "b" * 64,
            "soname": soname,
        },
    )


@pytest.mark.parametrize(
    ("elf_class", "data_encoding"),
    ((1, 1), (1, 2), (2, 1), (2, 2)),
    ids=("ELF32-LE", "ELF32-BE", "ELF64-LE", "ELF64-BE"),
)
def test_stdlib_elf_parser_accepts_all_class_endian_pairs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    elf_class: int,
    data_encoding: int,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    _configure_elf_parser_for_local_test(collector, monkeypatch)
    raw = _elf_image(elf_class=elf_class, data_encoding=data_encoding)
    executable = tmp_path / f"elf-{elf_class}-{data_encoding}"
    executable.write_bytes(raw)
    identity, interpreter = collector["_parse_elf_interpreter"](
        str(executable)
    )
    assert identity["byte_count"] == len(raw)
    assert identity["sha256"] == hashlib.sha256(raw).hexdigest()
    assert interpreter["logical_path"] == "/lib64/ld-linux-x86-64.so.2"


@pytest.mark.parametrize(
    "case",
    (
        "magic",
        "class",
        "data",
        "ident-version",
        "header-version",
        "ehsize",
        "phentsize",
        "phnum-zero",
        "phnum-cap",
        "phnum-xnum",
        "phoff-before-header",
        "phoff-out-of-file",
        "no-interp",
        "duplicate-interp",
        "interp-size-one",
        "interp-size-cap",
        "interp-range",
        "no-terminal-nul",
        "embedded-nul",
        "invalid-utf8",
        "non-nfc",
        "relative",
        "dotdot",
        "control",
        "backslash",
    ),
)
def test_stdlib_elf_parser_rejects_malformed_or_unsafe_inputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: str,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    _configure_elf_parser_for_local_test(collector, monkeypatch)
    kwargs: dict[str, object] = {}
    if case == "magic":
        kwargs["magic"] = b"NOPE"
    elif case == "class":
        kwargs["elf_class"] = 0
    elif case == "data":
        kwargs["data_encoding"] = 0
    elif case == "ident-version":
        kwargs["ident_version"] = 0
    elif case == "header-version":
        kwargs["header_version"] = 0
    elif case == "ehsize":
        kwargs["ehsize"] = 63
    elif case == "phentsize":
        kwargs["phentsize"] = 55
    elif case == "phnum-zero":
        kwargs["phnum"] = 0
    elif case == "phnum-cap":
        kwargs["phnum"] = 1025
    elif case == "phnum-xnum":
        kwargs["phnum"] = 0xFFFF
    elif case == "phoff-before-header":
        kwargs["phoff"] = 1
    elif case == "phoff-out-of-file":
        kwargs["phoff"] = 1 << 20
    elif case == "no-interp":
        kwargs["ph_types"] = (1,)
    elif case == "duplicate-interp":
        kwargs["ph_types"] = (3, 3)
    elif case == "interp-size-one":
        kwargs["interp_size"] = 1
    elif case == "interp-size-cap":
        kwargs["interp"] = b"/" + b"a" * 4096 + b"\x00"
    elif case == "interp-range":
        kwargs["interp_offset"] = 1 << 20
    elif case == "no-terminal-nul":
        kwargs["interp"] = b"/lib/ld.so"
    elif case == "embedded-nul":
        kwargs["interp"] = b"/lib\x00/ld.so\x00"
    elif case == "invalid-utf8":
        kwargs["interp"] = b"/lib/\xff\x00"
    elif case == "non-nfc":
        kwargs["interp"] = "/lib/e\u0301\x00".encode()
    elif case == "relative":
        kwargs["interp"] = b"lib/ld.so\x00"
    elif case == "dotdot":
        kwargs["interp"] = b"/lib/../ld.so\x00"
    elif case == "control":
        kwargs["interp"] = b"/lib/ld\n.so\x00"
    elif case == "backslash":
        kwargs["interp"] = b"/lib\\ld.so\x00"
    raw = _elf_image(**kwargs)  # type: ignore[arg-type]
    executable = tmp_path / f"bad-{case}"
    executable.write_bytes(raw)
    with pytest.raises(collector["CollectionError"]):
        collector["_parse_elf_interpreter"](str(executable))


def test_stdlib_elf_parser_rejects_executable_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    _configure_elf_parser_for_local_test(collector, monkeypatch)
    globals_ = collector["_parse_elf_interpreter"].__globals__
    monkeypatch.setattr(globals_["os"].path, "islink", lambda _path: True)
    executable = tmp_path / "symlink"
    executable.write_bytes(_elf_image())
    with pytest.raises(collector["CollectionError"], match="symlink"):
        collector["_parse_elf_interpreter"](str(executable))


def test_stdlib_elf_parser_rejects_final_same_fd_digest_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    _configure_elf_parser_for_local_test(collector, monkeypatch)
    executable = tmp_path / "drift"
    executable.write_bytes(_elf_image())
    globals_ = collector["_parse_elf_interpreter"].__globals__
    original = globals_["_sha256_fd"]
    calls = 0

    def changed_on_second_read(descriptor: int, byte_count: int) -> str:
        nonlocal calls
        calls += 1
        digest = original(descriptor, byte_count)
        return digest if calls == 1 else "0" * 64

    monkeypatch.setitem(globals_, "_sha256_fd", changed_on_second_read)
    with pytest.raises(collector["CollectionError"], match="drifted"):
        collector["_parse_elf_interpreter"](str(executable))


def test_validator_rejects_nonempty_subprocess_stderr_digest() -> None:
    clean = {
        "ldd_stderr_sha256": EMPTY_SHA256,
        "version_stderr_sha256": EMPTY_SHA256,
    }
    attestation_module._validate_empty_subprocess_stderr(clean)
    warned = dict(clean)
    warned["ldd_stderr_sha256"] = hashlib.sha256(b"warning\n").hexdigest()
    with pytest.raises(
        ServerRuntimeAttestationError, match="stream is non-empty"
    ):
        attestation_module._validate_empty_subprocess_stderr(warned)


def test_global_final_rehash_detects_executable_closure_drift(
    tmp_path: Path,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    executable = tmp_path / "tool"
    executable.write_bytes(b"frozen-bytes")
    logical = str(executable.absolute())
    realpath = str(executable.resolve())
    identity = {
        "byte_count": len(b"frozen-bytes"),
        "logical_path": logical,
        "realpath": realpath,
        "resolution_kind": "FILE",
        "sha256": hashlib.sha256(b"frozen-bytes").hexdigest(),
        "soname": "tool",
    }
    artifact = {
        **identity,
        "component_id": "SUMO",
        "elf_interpreter": dict(identity),
        "ldd_dependencies": [dict(identity)],
    }
    collector["_reverify_artifact_closures"]([artifact])
    executable.write_bytes(b"drifted-bytes")
    with pytest.raises(collector["CollectionError"], match="drifted"):
        collector["_reverify_artifact_closures"]([artifact])


def test_global_rehash_occurs_after_optional_schema_subprocess() -> None:
    source = COLLECTOR_PATH.read_text(encoding="utf-8")
    probe_call = source.index("    probe = _schema_probe(")
    final_rehash_call = source.index(
        "    _reverify_artifact_closures(artifact_records)"
    )
    gate_derivation = source.index(
        "    gate4_status =", final_rehash_call
    )
    assert probe_call < final_rehash_call < gate_derivation


def test_validator_rejects_mismatched_final_file_rehash() -> None:
    initial = hashlib.sha256(b"frozen").hexdigest()
    record = {
        "byte_count": 6,
        "final_byte_count": 6,
        "final_sha256": initial,
        "logical_path": "/frozen/lib.so",
        "realpath": "/frozen/lib.so",
        "resolution_kind": "FILE",
        "sha256": initial,
        "soname": "lib.so",
    }
    attestation_module._file_record(record, "test_file")
    drifted = dict(record)
    drifted["final_sha256"] = hashlib.sha256(b"drifted").hexdigest()
    with pytest.raises(
        ServerRuntimeAttestationError, match="final rehash"
    ):
        attestation_module._file_record(drifted, "test_file")


@pytest.mark.parametrize("field", ("byte_count", "final_byte_count"))
@pytest.mark.parametrize("invalid", (False, True, "0", None))
def test_virtual_dependency_counts_require_exact_integers(
    field: str, invalid: object
) -> None:
    record = {
        "byte_count": 0,
        "final_byte_count": 0,
        "final_sha256": "",
        "logical_path": "",
        "realpath": "",
        "resolution_kind": "VIRTUAL",
        "sha256": "",
        "soname": "linux-vdso.so.1",
    }
    record[field] = invalid
    with pytest.raises(ServerRuntimeAttestationError, match="valid integer"):
        attestation_module._file_record(
            record, "virtual_dependency", allow_virtual=True
        )


def test_collector_rejects_nonempty_version_stderr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    expected_sha256 = "1" * 64
    identity = {
        "byte_count": 10,
        "logical_path": "/frozen/sumo",
        "realpath": "/frozen/sumo",
        "resolution_kind": "FILE",
        "sha256": expected_sha256,
        "soname": "sumo",
    }
    completed = __import__("subprocess").CompletedProcess(
        ["/frozen/sumo", "--version"],
        0,
        b"Eclipse SUMO sumo 1.25.0\n",
        b"warning\n",
    )
    globals_ = collector["_artifact_record"].__globals__
    monkeypatch.setitem(
        globals_,
        "_parse_elf_interpreter",
        lambda _path: (dict(identity), dict(identity)),
    )
    monkeypatch.setitem(
        globals_,
        "_run",
        lambda _argv, *, environment: completed,
    )
    with pytest.raises(
        collector["CollectionError"], match="non-empty stderr"
    ):
        collector["_artifact_record"](
            component_id="SUMO",
            path_id="GPU1_SUMO",
            contract_logical_path="FROZEN_SUMO",
            path="/frozen/sumo",
            expected_sha256=expected_sha256,
            environment={"PATH": "/usr/bin"},
            ldd_tool_evidence={},
        )


def test_import_probe_uses_isolated_flags_and_rejects_stderr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    completed = __import__("subprocess").CompletedProcess(
        ["/frozen/python", "-B", "-S", "-c", "program"],
        0,
        b'{"sumolib":{},"traci":{}}\n',
        b"warning\n",
    )

    def fake_run(
        argv: list[str], *, environment: dict[str, str]
    ) -> object:
        assert argv[1:3] == ["-B", "-S"]
        assert environment == {"PATH": "/usr/bin"}
        return completed

    monkeypatch.setitem(
        collector["_import_origins"].__globals__, "_run", fake_run
    )
    with pytest.raises(
        collector["CollectionError"], match="non-empty stderr"
    ):
        collector["_import_origins"](
            "/frozen/python", environment={"PATH": "/usr/bin"}
        )


def _single_file_tree_expected() -> dict[str, object]:
    file_sha256 = hashlib.sha256(b"abc").hexdigest()
    preimage = (
        b"a.py\x00"
        + b"3"
        + b"\x00"
        + file_sha256.encode("ascii")
        + b"\n"
    )
    return {
        "file_count": 1,
        "include_suffixes": [".py"],
        "total_bytes": 3,
        "tree_kind": "KNOWN_ANSWER",
        "tree_sha256": hashlib.sha256(preimage).hexdigest(),
        "tree_summary_id": "KNOWN_ANSWER_TREE",
    }


def test_final_tree_rescan_detects_file_drift(
    tmp_path: Path,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    root = tmp_path / "tree-drift"
    root.mkdir()
    source = root / "a.py"
    source.write_bytes(b"abc")
    globals_ = collector["_tree_summary"].__globals__
    original_absolute = globals_["_absolute_logical"]
    globals_["_absolute_logical"] = (
        lambda value, _name: str(Path(value).absolute())
    )
    try:
        record = collector["_tree_summary"](
            path=str(root),
            suffix=".py",
            expected=_single_file_tree_expected(),
            path_id="KNOWN_ANSWER_PATH",
            contract_logical_path="KNOWN_ANSWER_ROOT",
        )
        collector["_reverify_tree_evidence"]([record])
        assert record["final_realpath"] == record["realpath"]
        assert record["final_tree_sha256"] == record["tree_sha256"]
        source.write_bytes(b"abd")
        with pytest.raises(
            collector["CollectionError"], match="tree differs"
        ):
            collector["_reverify_tree_evidence"]([record])
    finally:
        globals_["_absolute_logical"] = original_absolute


def test_final_tree_rescan_detects_root_redirection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    expected = _single_file_tree_expected()
    record = {
        "contract_logical_path": "KNOWN_ANSWER_ROOT",
        "file_count": expected["file_count"],
        "include_suffixes": expected["include_suffixes"],
        "logical_path": "/logical/tree",
        "path_id": "KNOWN_ANSWER_PATH",
        "realpath": "/frozen/tree",
        "total_bytes": expected["total_bytes"],
        "tree_kind": expected["tree_kind"],
        "tree_sha256": expected["tree_sha256"],
        "tree_summary_id": expected["tree_summary_id"],
    }
    redirected = dict(record)
    redirected["realpath"] = "/redirected/tree"
    monkeypatch.setitem(
        collector["_reverify_tree_evidence"].__globals__,
        "_tree_summary",
        lambda **_kwargs: redirected,
    )
    with pytest.raises(
        collector["CollectionError"], match="root drifted"
    ):
        collector["_reverify_tree_evidence"]([record])


def test_final_import_origin_recheck_detects_byte_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    initial_sha256 = hashlib.sha256(b"initial").hexdigest()
    state = {"sha256": initial_sha256}
    fake_os = types.SimpleNamespace(
        lstat=lambda _path: types.SimpleNamespace(st_mode=0o100644),
        path=types.SimpleNamespace(
            islink=lambda _path: False,
            realpath=lambda path: path,
        ),
    )
    globals_ = collector["_reverify_import_evidence"].__globals__
    monkeypatch.setitem(globals_, "os", fake_os)
    monkeypatch.setitem(
        globals_,
        "_sha_file",
        lambda _path: (7, state["sha256"]),
    )
    record = {
        "module": "traci",
        "origin_byte_count": 7,
        "origin_logical_path": "/tree/traci/__init__.py",
        "origin_realpath": "/tree/traci/__init__.py",
        "origin_sha256": initial_sha256,
        "relative_path": "__init__.py",
        "tree_summary_id": "TRACI_TREE",
    }
    tree = {
        "final_realpath": "/tree/traci",
        "tree_summary_id": "TRACI_TREE",
    }
    collector["_reverify_import_evidence"]([record], [tree])
    assert record["final_origin_realpath"] == record["origin_realpath"]
    assert record["final_origin_sha256"] == record["origin_sha256"]
    state["sha256"] = hashlib.sha256(b"drifted").hexdigest()
    with pytest.raises(
        collector["CollectionError"], match="import origin drifted"
    ):
        collector["_reverify_import_evidence"]([record], [tree])


def test_schema_probe_detects_input_replacement_after_launch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))

    def replacing_run(
        argv: list[str], *, environment: dict[str, str]
    ) -> object:
        assert environment == {"PATH": "/usr/bin"}
        nodes = Path(argv[argv.index("--node-files") + 1])
        network = Path(argv[argv.index("--output-file") + 1])
        nodes.write_bytes(b"replaced")
        network.write_bytes(b"<net/>")
        return __import__("subprocess").CompletedProcess(
            argv, 0, b"", b""
        )

    monkeypatch.setitem(
        collector["_schema_probe"].__globals__, "_run", replacing_run
    )
    with pytest.raises(
        collector["CollectionError"], match="differs from frozen bytes"
    ):
        collector["_schema_probe"](
            enabled=True,
            netconvert="/frozen/netconvert",
            netconvert_path_id="GPU1_NETCONVERT",
            environment={"PATH": "/usr/bin"},
            output_parent=tmp_path,
        )


def test_schema_probe_freezes_local_validation_and_exact_success_stdout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))

    def successful_run(
        argv: list[str], *, environment: dict[str, str]
    ) -> object:
        assert environment == {"PATH": "/usr/bin:/bin"}
        assert argv[argv.index("--xml-validation") + 1] == "local"
        assert "--no-warnings" not in argv
        network = Path(argv[argv.index("--output-file") + 1])
        network.write_bytes(b"<net/>\n")
        return __import__("subprocess").CompletedProcess(
            argv, 0, b"Success.\n", b""
        )

    monkeypatch.setitem(
        collector["_schema_probe"].__globals__, "_run", successful_run
    )
    probe = collector["_schema_probe"](
        enabled=True,
        netconvert="/frozen/netconvert",
        netconvert_path_id="GPU1_NETCONVERT",
        environment={"PATH": "/usr/bin:/bin"},
        output_parent=tmp_path,
    )
    assert probe["status"] == "PASS"
    assert probe["probe_profile_id"] == SCHEMA_PROBE_PROFILE_ID
    assert probe["schema_resolution_policy"] == SCHEMA_RESOLUTION_POLICY
    assert probe["warnings_suppressed"] is False
    assert probe["xml_validation_mode"] == "local"
    assert probe["stdout_byte_count"] == 9
    assert probe["stdout_sha256"] == NETCONVERT_SUCCESS_STDOUT_SHA256
    assert probe["stderr_byte_count"] == 0
    assert probe["stderr_sha256"] == EMPTY_SHA256


def test_schema_probe_rejects_any_netconvert_stderr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))

    def warning_run(
        argv: list[str], *, environment: dict[str, str]
    ) -> object:
        network = Path(argv[argv.index("--output-file") + 1])
        network.write_bytes(b"<net/>\n")
        return __import__("subprocess").CompletedProcess(
            argv, 0, b"", b"warning\n"
        )

    monkeypatch.setitem(
        collector["_schema_probe"].__globals__, "_run", warning_run
    )
    with pytest.raises(
        collector["CollectionError"], match="non-empty stderr"
    ):
        collector["_schema_probe"](
            enabled=True,
            netconvert="/frozen/netconvert",
            netconvert_path_id="GPU1_NETCONVERT",
            environment={"PATH": "/usr/bin:/bin"},
            output_parent=tmp_path,
        )


def test_schema_probe_reports_nonzero_return_as_compiler_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))

    def failed_run(
        argv: list[str], *, environment: dict[str, str]
    ) -> object:
        return __import__("subprocess").CompletedProcess(
            argv, 1, b"", b"schema error\n"
        )

    monkeypatch.setitem(
        collector["_schema_probe"].__globals__, "_run", failed_run
    )
    with pytest.raises(
        collector["CollectionError"], match="schema probe failed"
    ):
        collector["_schema_probe"](
            enabled=True,
            netconvert="/frozen/netconvert",
            netconvert_path_id="GPU1_NETCONVERT",
            environment={"PATH": "/usr/bin:/bin"},
            output_parent=tmp_path,
        )


def test_schema_probe_rejects_unexpected_success_stdout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))

    def noisy_success_run(
        argv: list[str], *, environment: dict[str, str]
    ) -> object:
        network = Path(argv[argv.index("--output-file") + 1])
        network.write_bytes(b"<net/>\n")
        return __import__("subprocess").CompletedProcess(
            argv, 0, b"Success.\nextra\n", b""
        )

    monkeypatch.setitem(
        collector["_schema_probe"].__globals__, "_run", noisy_success_run
    )
    with pytest.raises(
        collector["CollectionError"], match="unexpected stdout"
    ):
        collector["_schema_probe"](
            enabled=True,
            netconvert="/frozen/netconvert",
            netconvert_path_id="GPU1_NETCONVERT",
            environment={"PATH": "/usr/bin:/bin"},
            output_parent=tmp_path,
        )


def test_schema_output_reader_accepts_one_stable_bounded_regular_file(
    tmp_path: Path,
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    target = tmp_path / "network.xml"
    target.write_bytes(b"<net/>\n")
    assert collector["_read_nofollow_regular_file"](
        target, label="schema output", max_bytes=8
    ) == b"<net/>\n"


def test_schema_output_reader_rejects_symlink_before_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    target = tmp_path / "network.xml"
    target.write_bytes(b"<net/>\n")
    globals_ = collector["_read_nofollow_regular_file"].__globals__
    monkeypatch.setattr(globals_["os"].path, "islink", lambda _path: True)
    with pytest.raises(collector["CollectionError"], match="symlink"):
        collector["_read_nofollow_regular_file"](
            target, label="schema output", max_bytes=8
        )


def test_schema_output_reader_rejects_fifo_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    target = tmp_path / "network.xml"
    target.write_bytes(b"<net/>\n")
    globals_ = collector["_read_nofollow_regular_file"].__globals__
    fifo_stat = types.SimpleNamespace(st_mode=stat.S_IFIFO)
    monkeypatch.setattr(globals_["os"], "fstat", lambda _fd: fifo_stat)
    with pytest.raises(collector["CollectionError"], match="regular file"):
        collector["_read_nofollow_regular_file"](
            target, label="schema output", max_bytes=8
        )


@pytest.mark.parametrize("raw", (b"", b"123456789"))
def test_schema_output_reader_rejects_empty_or_oversize_file(
    tmp_path: Path, raw: bytes
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    target = tmp_path / "network.xml"
    target.write_bytes(raw)
    with pytest.raises(collector["CollectionError"], match="outside cap"):
        collector["_read_nofollow_regular_file"](
            target, label="schema output", max_bytes=8
        )


def test_schema_output_reader_rejects_metadata_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = runpy.run_path(str(COLLECTOR_PATH))
    target = tmp_path / "network.xml"
    target.write_bytes(b"<net/>\n")
    globals_ = collector["_read_nofollow_regular_file"].__globals__
    original_signature = globals_["_fstat_signature"]
    calls = 0

    def drifting_signature(value: os.stat_result) -> tuple[int, ...]:
        nonlocal calls
        calls += 1
        signature = original_signature(value)
        if calls == 2:
            return (*signature[:-1], signature[-1] + 1)
        return signature

    monkeypatch.setitem(globals_, "_fstat_signature", drifting_signature)
    with pytest.raises(collector["CollectionError"], match="metadata drifted"):
        collector["_read_nofollow_regular_file"](
            target, label="schema output", max_bytes=8
        )


def test_validator_rejects_tampered_or_missing_final_tree_fields() -> None:
    expected = {
        "file_count": 1,
        "include_suffixes": [".py"],
        "total_bytes": 3,
        "tree_sha256": "2" * 64,
    }
    record = {
        **expected,
        "final_file_count": 1,
        "final_realpath": "/frozen/tree",
        "final_total_bytes": 3,
        "final_tree_sha256": "2" * 64,
        "realpath": "/frozen/tree",
    }
    attestation_module._validate_final_tree_observation(record, expected)
    tampered = dict(record)
    tampered["final_tree_sha256"] = "3" * 64
    with pytest.raises(
        ServerRuntimeAttestationError, match="differs from lock"
    ):
        attestation_module._validate_final_tree_observation(
            tampered, expected
        )
    missing = dict(record)
    missing.pop("final_realpath")
    with pytest.raises(
        ServerRuntimeAttestationError, match="incomplete"
    ):
        attestation_module._validate_final_tree_observation(
            missing, expected
        )


def test_complete_synthetic_server_capture_verifies() -> None:
    payload = _server_capture_fixture()
    verified = verify_server_runtime_attestation_bytes(
        _lock_raw(), _independent_canonical(payload)
    )
    assert verified.is_server_capture is True
    assert verified.gate_statuses == tuple(
        (f"T2-RUNTIME-SV0{index}", "PASS")
        for index in range(1, 5)
    )


def test_old_attestation_schema_cannot_enter_current_verifier() -> None:
    payload = _server_capture_fixture()
    payload["schema_version"] = "T2-SUMO-SERVER-RUNTIME-ATTESTATION-v0.1.2"
    with pytest.raises(ServerRuntimeAttestationError, match="schema version"):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


@pytest.mark.parametrize("artifact_index", range(4))
@pytest.mark.parametrize("field", ("version_return_code", "ldd_exit_code"))
@pytest.mark.parametrize("invalid", (False, True, "0", None))
def test_artifact_process_return_codes_require_exact_integers(
    artifact_index: int, field: str, invalid: object
) -> None:
    payload = _server_capture_fixture()
    payload["artifact_evidence"][artifact_index][field] = invalid  # type: ignore[index]
    with pytest.raises(ServerRuntimeAttestationError, match="valid integer"):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


@pytest.mark.parametrize("invalid", (False, True, "0", None))
def test_import_probe_return_code_requires_exact_integer(invalid: object) -> None:
    payload = _server_capture_fixture()
    payload["import_probe"]["return_code"] = invalid  # type: ignore[index]
    with pytest.raises(ServerRuntimeAttestationError, match="valid integer"):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


@pytest.mark.parametrize(
    "field",
    (
        "edges_final_byte_count",
        "edges_initial_byte_count",
        "network_output_byte_count",
        "nodes_final_byte_count",
        "nodes_initial_byte_count",
        "return_code",
        "stderr_byte_count",
        "stdout_byte_count",
    ),
)
@pytest.mark.parametrize("invalid", (False, True, "0", None))
def test_schema_probe_rejects_non_exact_integer_fields(
    field: str, invalid: object
) -> None:
    payload = _server_capture_fixture()
    payload["schema_probe"][field] = invalid  # type: ignore[index]
    with pytest.raises(ServerRuntimeAttestationError, match="valid integer"):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


def test_schema_probe_rejects_network_output_above_frozen_cap() -> None:
    payload = _server_capture_fixture()
    payload["schema_probe"]["network_output_byte_count"] = (  # type: ignore[index]
        attestation_module.MAX_SCHEMA_OUTPUT_BYTES + 1
    )
    with pytest.raises(ServerRuntimeAttestationError, match="PASS is incomplete"):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


@pytest.mark.parametrize(
    ("field", "invalid"),
    (
        ("netconvert_schema_probe_only", 1),
        ("netconvert_schema_probe_only", False),
        ("netconvert_schema_probe_only", "true"),
        ("simulation_step_called", 0),
        ("simulation_step_called", True),
        ("sumo_traffic_process_started", 0),
        ("sumo_traffic_process_started", True),
        ("traci_imported_in_collector_process", 0),
        ("traci_imported_in_collector_process", True),
    ),
)
def test_server_capture_traffic_safety_requires_exact_booleans(
    field: str, invalid: object
) -> None:
    payload = _server_capture_fixture()
    payload["traffic_safety"][field] = invalid  # type: ignore[index]
    with pytest.raises(ServerRuntimeAttestationError, match="traffic safety"):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


@pytest.mark.parametrize(
    "case",
    (
        "artifact-final-sha",
        "interpreter-missing-final-sha",
        "dependency-final-size",
        "tree-final-sha",
        "import-final-sha",
        "schema-final-input-sha",
        "schema-stderr-sha",
        "schema-stderr-size",
        "schema-stdout-sha",
        "schema-stdout-size",
        "schema-profile",
        "schema-resolution-policy",
        "schema-warning-suppression",
        "schema-validation-mode",
        "environment-path",
        "environment-ld-library-path",
        "environment-ld-preload",
        "tool-final-sha",
        "tool-observation-count",
        "artifact-order",
        "tree-order",
        "import-order",
    ),
)
def test_complete_server_capture_rejects_final_tamper_or_order(
    case: str,
) -> None:
    payload = _server_capture_fixture()
    artifacts = payload["artifact_evidence"]
    trees = payload["tree_evidence"]
    imports = payload["import_evidence"]
    if case == "artifact-final-sha":
        artifacts[0]["final_sha256"] = "0" * 64  # type: ignore[index]
    elif case == "interpreter-missing-final-sha":
        artifacts[0]["elf_interpreter"].pop("final_sha256")  # type: ignore[index,union-attr]
    elif case == "dependency-final-size":
        artifacts[0]["ldd_dependencies"][0]["final_byte_count"] = 124  # type: ignore[index]
    elif case == "tree-final-sha":
        trees[0]["final_tree_sha256"] = "0" * 64  # type: ignore[index]
    elif case == "import-final-sha":
        imports[0]["final_origin_sha256"] = "0" * 64  # type: ignore[index]
    elif case == "schema-final-input-sha":
        payload["schema_probe"]["nodes_final_sha256"] = "0" * 64  # type: ignore[index]
    elif case == "schema-stderr-sha":
        payload["schema_probe"]["stderr_sha256"] = hashlib.sha256(  # type: ignore[index]
            b"warning\n"
        ).hexdigest()
    elif case == "schema-stderr-size":
        payload["schema_probe"]["stderr_byte_count"] = 1  # type: ignore[index]
    elif case == "schema-stdout-sha":
        payload["schema_probe"]["stdout_sha256"] = EMPTY_SHA256  # type: ignore[index]
    elif case == "schema-stdout-size":
        payload["schema_probe"]["stdout_byte_count"] = 8  # type: ignore[index]
    elif case == "schema-profile":
        payload["schema_probe"]["probe_profile_id"] = "OTHER"  # type: ignore[index]
    elif case == "schema-resolution-policy":
        payload["schema_probe"]["schema_resolution_policy"] = "WEB_FALLBACK"  # type: ignore[index]
    elif case == "schema-warning-suppression":
        payload["schema_probe"]["warnings_suppressed"] = True  # type: ignore[index]
    elif case == "schema-validation-mode":
        payload["schema_probe"]["xml_validation_mode"] = "always"  # type: ignore[index]
    elif case == "environment-path":
        payload["environment"]["path_raw"] = "/usr/bin"  # type: ignore[index]
    elif case == "environment-ld-library-path":
        payload["environment"]["ld_library_path_raw"] = "/tmp"  # type: ignore[index]
    elif case == "environment-ld-preload":
        payload["environment"]["ld_preload_raw"] = "/tmp/lib.so"  # type: ignore[index]
    elif case == "tool-final-sha":
        payload["tool_evidence"][0]["final_sha256"] = "0" * 64  # type: ignore[index]
    elif case == "tool-observation-count":
        payload["tool_evidence"][0]["observation_count"] = 9  # type: ignore[index]
    elif case == "artifact-order":
        artifacts[0], artifacts[1] = artifacts[1], artifacts[0]  # type: ignore[index]
    elif case == "tree-order":
        trees[0], trees[1] = trees[1], trees[0]  # type: ignore[index]
    elif case == "import-order":
        imports[0], imports[1] = imports[1], imports[0]  # type: ignore[index]
    with pytest.raises(ServerRuntimeAttestationError):
        verify_server_runtime_attestation_bytes(
            _lock_raw(), _independent_canonical(payload)
        )


def _operator_module() -> dict[str, object]:
    return runpy.run_path(str(OPERATOR_PATH))


def _operator_state_authority_fixture(
    operator: dict[str, object],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    count: int = 6,
) -> tuple[Path, Path, Path, dict[str, object]]:
    repo = tmp_path / "repo"
    repo.mkdir()
    state = tmp_path / "state"
    ledger = state / "ledger"
    ledger.mkdir(parents=True)
    roles = [item[0] for item in operator["_ROLE_ORDER"]]
    raws: list[tuple[int, bytes]] = []
    for sequence in range(1, count + 1):
        reservation = {
            "capture_id": f"cap-existing-{sequence}",
            "capture_sequence": sequence,
            "git_commit": "a" * 40,
            "policy_binding_sha256": "f" * 64,
            "reserved_at_utc": (
                f"2026-08-28T00:00:{sequence:02d}.000000Z"
            ),
            "role_id": roles[(sequence - 1) % len(roles)],
            "run_id": f"run-existing-{sequence}",
            "schema_version": operator["SCHEMA_VERSION"],
            "status": "RESERVED_NEVER_REUSE",
        }
        raw = operator["_canonical_bytes"](reservation)
        (ledger / f"sequence-{sequence:020d}.json").write_bytes(raw)
        raws.append((sequence, raw))
    namespace_id = "t2-sumo-runtime-test-namespace"
    marker = {
        "namespace_id": namespace_id,
        "schema_version": operator[
            "SEQUENCE_NAMESPACE_SCHEMA_VERSION"
        ],
        "status": operator["SEQUENCE_NAMESPACE_STATUS"],
    }
    marker_raw = operator["_canonical_bytes"](marker)
    (state / operator["SEQUENCE_NAMESPACE_FILENAME"]).write_bytes(
        marker_raw
    )
    platform_base = tmp_path / "trusted-platform-state"
    monkeypatch.setitem(
        operator["_authority_control_paths"].__globals__,
        "_trusted_platform_state_base",
        lambda: platform_base,
    )
    control_paths = operator["_authority_control_paths"]()
    control_paths["locator"].parent.mkdir(parents=True)
    root_binding = operator["_state_root_binding_sha256"](state)
    lock_raw = operator["_canonical_bytes"](
        operator["_state_lock_payload"](namespace_id, root_binding)
    )
    fault_raw = operator["_canonical_bytes"](
        operator["_state_fault_clear_payload"](namespace_id, root_binding)
    )
    control_paths["lock"].write_bytes(lock_raw)
    control_paths["fault"].write_bytes(fault_raw)
    locator = control_paths["locator"]
    locator_payload = {
        "clear_fault_sha256": hashlib.sha256(fault_raw).hexdigest(),
        "genesis_high_water": count,
        "genesis_inventory_sha256": operator[
            "_sequence_inventory_sha256"
        ](raws),
        "lock_anchor_sha256": hashlib.sha256(lock_raw).hexdigest(),
        "namespace_id": namespace_id,
        "namespace_marker_sha256": hashlib.sha256(marker_raw).hexdigest(),
        "schema_version": operator["STATE_LOCATOR_SCHEMA_VERSION"],
        "state_root_binding_sha256": root_binding,
        "status": operator["STATE_LOCATOR_STATUS"],
    }
    locator_raw = operator["_canonical_bytes"](locator_payload)
    locator.write_bytes(locator_raw)
    ledger_snapshot = {
        "high_water": count,
        "inventory_sha256": operator["_sequence_inventory_sha256"](raws),
        "tail_sha256": hashlib.sha256(raws[-1][1]).hexdigest(),
    }
    head = operator["_state_head_payload"](
        locator_sha256=hashlib.sha256(locator_raw).hexdigest(),
        namespace_id=namespace_id,
        state_root_binding_sha256=root_binding,
        ledger=ledger_snapshot,
    )
    control_paths["head"].write_bytes(operator["_canonical_bytes"](head))
    with operator["_authority_kernel_lock"](repo):
        authority = operator["_load_state_authority"](repo, state)
    return repo, state, locator, authority


def _remote_wrapper_module() -> dict[str, object]:
    return runpy.run_path(str(REMOTE_WRAPPER_PATH))


def test_operator_defaults_to_read_only_plan_and_exposes_transfer_only() -> None:
    operator = _operator_module()
    parser = operator["_parser"]()
    assert parser.parse_args([]).operation == "plan"
    recovered = parser.parse_args(
        [
            "transfer-only",
            "--run-id",
            "run-1",
            "--capture-id",
            "cap-1",
        ]
    )
    assert recovered.operation == "transfer-only"
    assert "execute_required" in inspect.getsource(operator["_plan"])


def test_operator_rejects_all_caller_git_environment() -> None:
    operator = _operator_module()
    with pytest.raises(
        operator["OperatorError"], match="Git environment"  # type: ignore[arg-type]
    ):
        operator["_safe_git_environment"](
            {"PATH": "/usr/bin", "GIT_OBJECT_DIRECTORY": "/redirect"}
        )
    clean = operator["_safe_git_environment"]({"PATH": "/usr/bin"})
    assert clean["GIT_NO_REPLACE_OBJECTS"] == "1"
    assert clean["GIT_CONFIG_NOSYSTEM"] == "1"


def test_operator_bundle_is_deterministic_and_commit_blob_only() -> None:
    operator = _operator_module()
    records = {
        path: {
            "byte_count": len(path.encode("ascii")),
            "git_mode": "100644",
            "path": path,
            "raw": path.encode("ascii"),
            "sha256": hashlib.sha256(path.encode("ascii")).hexdigest(),
        }
        for path in operator["DEPLOYED_SOURCE_PATHS"]
    }
    first = operator["_bundle_bytes"](records)
    second = operator["_bundle_bytes"](copy.deepcopy(records))
    assert first == second
    with __import__("tarfile").open(fileobj=__import__("io").BytesIO(first)) as archive:
        members = archive.getmembers()
        assert [item.name for item in members] == sorted(records)
        assert all(item.uid == 0 and item.gid == 0 and item.mtime == 0 for item in members)
        assert {
            item.name: archive.extractfile(item).read()  # type: ignore[union-attr]
            for item in members
        } == {path: path.encode("ascii") for path in sorted(records)}


def test_operator_exclusive_write_never_overwrites(tmp_path: Path) -> None:
    operator = _operator_module()
    target = tmp_path / "receipt.json"
    operator["_write_exclusive"](target, b"first\n")
    with pytest.raises(FileExistsError):
        operator["_write_exclusive"](target, b"second\n")
    assert target.read_bytes() == b"first\n"


def test_operator_sequence_reservations_are_monotonic_and_never_reused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    repo, state, _locator, authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    initial_inventory = authority["inventory_sha256"]
    initial_tail = authority["tail_sha256"]
    ledger = state / "ledger"
    sequences = []
    with operator["_authority_kernel_lock"](repo):
        for capture_id, role_id in (
            ("cap-next-a", "GPU1_ISOLATED_SUMO_1_25_REFERENCE"),
            ("cap-next-b", "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY"),
            ("cap-next-c", "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE"),
        ):
            sequences.append(
                operator["_reserve_sequence"](
                    ledger,
                    repo=repo,
                    state_authority=authority,
                    run_id="run-next",
                    capture_id=capture_id,
                    role_id=role_id,
                    commit="b" * 40,
                    policy_binding_sha256="e" * 64,
                )
            )
        snapshot = operator["_validate_sequence_ledger"](
            ledger,
            repo=repo,
            state_authority=authority,
        )
    assert sequences == [7, 8, 9]
    assert snapshot["high_water"] == 9
    assert len(snapshot["reservations"]) == 9
    assert all(
        item["status"] == "RESERVED_NEVER_REUSE"
        for item in snapshot["reservations"]
    )
    seventh = snapshot["reservations"][6]
    assert snapshot["reservations"][0]["schema_version"] == operator[
        "SCHEMA_VERSION"
    ]
    assert seventh["schema_version"] == operator[
        "CHAINED_RESERVATION_SCHEMA_VERSION"
    ]
    assert seventh["namespace_id"] == authority["namespace_id"]
    assert seventh["previous_inventory"] == {
        "high_water": 6,
        "inventory_sha256": initial_inventory,
        "tail_sha256": initial_tail,
    }


def test_sequence_ledger_streaming_scan_rejects_declared_bound_plus_one(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    repo, state, _locator, authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    ledger = state / "ledger"
    seventh = ledger / "sequence-00000000000000000007.json"
    seventh.write_bytes(b"bounded scan must reject before parsing\n")
    monkeypatch.setitem(
        operator["_validate_sequence_ledger"].__globals__,
        "MAX_SEQUENCE_LEDGER_ENTRIES",
        6,
    )

    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"], match="scan bound"):
            operator["_validate_sequence_ledger"](
                ledger,
                repo=repo,
                state_authority=authority,
            )


def test_sequence_ledger_streaming_scan_rejects_first_unexpected_entry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    repo, state, _locator, authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    ledger = state / "ledger"
    pulls = 0

    class UnexpectedEntries:
        def __enter__(self) -> UnexpectedEntries:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def __iter__(self) -> UnexpectedEntries:
            return self

        def __next__(self) -> object:
            nonlocal pulls
            pulls += 1
            if pulls == 1:
                return type("UnexpectedEntry", (), {"name": "README.txt"})()
            raise AssertionError("scanner pulled beyond the first invalid entry")

    monkeypatch.setattr(
        operator["_validate_sequence_ledger"].__globals__["os"],
        "scandir",
        lambda _path: UnexpectedEntries(),
    )
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"], match="unexpected entry"):
            operator["_validate_sequence_ledger"](
                ledger,
                repo=repo,
                state_authority=authority,
            )
    assert pulls == 1


def test_sequence_ledger_directory_replacement_during_scan_is_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    repo, state, _locator, authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    ledger = state / "ledger"
    displaced = state / "displaced-ledger"
    operator_os = operator["_validate_sequence_ledger"].__globals__["os"]
    real_scandir = operator_os.scandir

    class ReplacingScandir:
        def __init__(self, path: Path) -> None:
            self._stream = real_scandir(path)

        def __enter__(self) -> ReplacingScandir:
            return self

        def __exit__(self, *_args: object) -> None:
            self._stream.close()
            ledger.rename(displaced)
            ledger.mkdir()

        def __iter__(self) -> object:
            return iter(self._stream)

    monkeypatch.setattr(
        operator_os,
        "scandir",
        lambda path: ReplacingScandir(Path(path)),
    )
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"], match="directory drifted"):
            operator["_validate_sequence_ledger"](
                ledger,
                repo=repo,
                state_authority=authority,
            )
    assert displaced.is_dir()


def test_operator_platform_authority_paths_ignore_environment_redirects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    expected_base = operator["_trusted_platform_state_base"]()
    expected_paths = operator["_authority_control_paths"]()
    for name in (
        "HOME",
        "HOMEDRIVE",
        "HOMEPATH",
        "LOCALAPPDATA",
        "USERPROFILE",
        "XDG_STATE_HOME",
    ):
        monkeypatch.setenv(name, str(Path("Z:/untrusted-environment-redirect")))
    assert operator["_trusted_platform_state_base"]() == expected_base
    assert operator["_authority_control_paths"]() == expected_paths
    assert operator["_default_state_root"]().parent == (
        expected_base / "NaturePaper_PINN_ST"
    )


@pytest.mark.parametrize(
    ("hresult", "owned"),
    [(0x00000000, True), (0x00000001, True), (0x80010106, False)],
)
def test_operator_com_initialization_ownership_is_exact(
    hresult: int,
    owned: bool,
) -> None:
    operator = _operator_module()

    class FakeFunction:
        def __init__(self, result: object) -> None:
            self.result = result
            self.calls: list[tuple[object, ...]] = []

        def __call__(self, *arguments: object) -> object:
            self.calls.append(arguments)
            return self.result

    fake = types.SimpleNamespace(
        CoInitializeEx=FakeFunction(hresult),
        CoUninitialize=FakeFunction(None),
    )
    assert operator["_initialize_com_for_known_folder"](fake) is owned
    assert len(fake.CoInitializeEx.calls) == 1
    assert fake.CoUninitialize.calls == []
    scoped = types.SimpleNamespace(
        CoInitializeEx=FakeFunction(hresult),
        CoUninitialize=FakeFunction(None),
    )
    with operator["_known_folder_com_scope"](scoped):
        pass
    assert len(scoped.CoInitializeEx.calls) == 1
    assert len(scoped.CoUninitialize.calls) == (1 if owned else 0)


def test_operator_com_initialization_rejects_other_hresult() -> None:
    operator = _operator_module()

    class FakeFunction:
        def __init__(self, result: int) -> None:
            self.result = result

        def __call__(self, *_arguments: object) -> int:
            return self.result

    fake = types.SimpleNamespace(
        CoInitializeEx=FakeFunction(0x80004005),
        CoUninitialize=FakeFunction(0),
    )
    with pytest.raises(operator["OperatorError"], match="80004005"):
        operator["_initialize_com_for_known_folder"](fake)


@pytest.mark.skipif(os.name != "nt", reason="Windows Known Folder smoke")
def test_operator_windows_known_folder_smoke_under_preinitialized_com() -> None:
    code = (
        "import ctypes,runpy,sys;"
        "ole=ctypes.WinDLL('ole32');"
        "ole.CoInitializeEx.restype=ctypes.c_long;"
        "hr=ole.CoInitializeEx(None,0);"
        "m=runpy.run_path(sys.argv[1]);"
        "p=m['_trusted_platform_state_base']();"
        "print(p);"
        "ole.CoUninitialize() if (int(hr)&0xffffffff) in (0,1) else None"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", code, str(OPERATOR_PATH)],
        check=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.decode().strip()).is_absolute()


def test_operator_authority_read_requires_kernel_lock(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    repo, state, _locator, _authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    with pytest.raises(operator["OperatorError"], match="kernel lock"):
        operator["_load_state_authority"](repo, state)


def test_operator_public_authority_binds_head_and_all_fixed_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    _repo, _state, _locator, authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    assert authority["head_sha256"] == hashlib.sha256(
        operator["_authority_control_paths"]()["head"].read_bytes()
    ).hexdigest()
    for name in ("fault", "head", "locator", "lock"):
        assert authority[f"{name}_path_binding_sha256"] == operator[
            "_control_path_binding_sha256"
        ](name, operator["_authority_control_paths"]()[name])


def test_operator_execute_and_transfer_hold_lock_for_entire_locked_body(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    repo, _state, _locator, _authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    globals_ = operator["_execute"].__globals__
    monkeypatch.setitem(globals_, "_require_isolated_operator", lambda: None)

    def locked_body(_arguments: object, observed_repo: Path) -> dict[str, object]:
        assert observed_repo == repo
        assert globals_["_AUTHORITY_LOCK_CONTEXT"] is not None
        return {"locked": True}

    monkeypatch.setitem(globals_, "_execute_locked", locked_body)
    monkeypatch.setitem(globals_, "_transfer_only_locked", locked_body)
    arguments = types.SimpleNamespace(repo=repo)
    assert operator["_execute"](arguments) == {"locked": True}
    assert globals_["_AUTHORITY_LOCK_CONTEXT"] is None
    assert operator["_transfer_only"](arguments) == {"locked": True}
    assert globals_["_AUTHORITY_LOCK_CONTEXT"] is None


def test_operator_kernel_lock_rejects_competing_process(
    tmp_path: Path,
) -> None:
    operator = _operator_module()
    anchor = tmp_path / "kernel-lock-anchor"
    anchor.write_bytes(b"anchor\n")
    code = (
        "import os,runpy,sys;"
        "m=runpy.run_path(sys.argv[1]);"
        "fd=os.open(sys.argv[2],os.O_RDWR);"
        "token=m['_acquire_kernel_lock'](fd);"
        "sys.stdout.write('LOCKED\\n');sys.stdout.flush();"
        "sys.stdin.buffer.read(1);"
        "m['_release_kernel_lock'](fd,token);os.close(fd)"
    )
    process = subprocess.Popen(
        [sys.executable, "-I", "-S", "-B", "-c", code, str(OPERATOR_PATH), str(anchor)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        assert process.stdout is not None
        assert process.stdout.readline().rstrip(b"\r\n") == b"LOCKED"
        descriptor = os.open(anchor, os.O_RDWR)
        try:
            with pytest.raises(operator["OperatorError"], match="lock is held"):
                operator["_acquire_kernel_lock"](descriptor)
        finally:
            os.close(descriptor)
    finally:
        stdout, stderr = process.communicate(input=b"x", timeout=10)
        assert process.returncode == 0, (stdout, stderr)


def test_operator_kernel_lock_is_released_by_abrupt_handle_close(
    tmp_path: Path,
) -> None:
    operator = _operator_module()
    anchor = tmp_path / "abrupt-close-kernel-lock"
    anchor.write_bytes(b"anchor\n")
    code = (
        "import os,runpy,sys,time;"
        "m=runpy.run_path(sys.argv[1]);"
        "fd=os.open(sys.argv[2],os.O_RDWR);"
        "m['_acquire_kernel_lock'](fd);"
        "sys.stdout.write('LOCKED\\n');sys.stdout.flush();"
        "time.sleep(60)"
    )
    process = subprocess.Popen(
        [sys.executable, "-I", "-S", "-B", "-c", code, str(OPERATOR_PATH), str(anchor)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        assert process.stdout is not None
        assert process.stdout.readline().rstrip(b"\r\n") == b"LOCKED"
        process.kill()
        process.wait(timeout=10)
        descriptor = os.open(anchor, os.O_RDWR)
        operator_error = operator["OperatorError"]
        deadline = time.monotonic() + 2.0
        try:
            while True:
                try:
                    token = operator["_acquire_kernel_lock"](descriptor)
                except operator_error as error:  # type: ignore[misc]
                    if "kernel lock is held" not in str(error) or time.monotonic() >= deadline:
                        raise
                    time.sleep(0.01)
                else:
                    break
            operator["_release_kernel_lock"](descriptor, token)
        finally:
            os.close(descriptor)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)


def test_operator_state_must_be_outside_repository(tmp_path: Path) -> None:
    operator = _operator_module()
    repo = tmp_path / "repo"
    repo.mkdir()
    with pytest.raises(
        operator["OperatorError"], match="outside"  # type: ignore[arg-type]
    ):
        operator["_outside_repository"](repo / "audit", repo)
    external = tmp_path / "state"
    assert operator["_outside_repository"](external, repo) == external


def test_operator_rejects_empty_or_relocated_state_before_policy_use(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    repo, state, _locator, _authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    replacement = tmp_path / "replacement"
    replacement.mkdir()
    missing = tmp_path / "missing"
    calls: list[str] = []
    execute_globals = operator["_execute"].__globals__
    monkeypatch.setitem(execute_globals, "_require_isolated_operator", lambda: None)
    monkeypatch.setitem(
        execute_globals,
        "_load_ssh_policy",
        lambda *_args: calls.append("policy"),
    )
    arguments = types.SimpleNamespace(
        repo=repo,
        state_root=missing,
        ssh_policy_manifest=tmp_path / "unused-policy.json",
    )
    with pytest.raises(operator["OperatorError"], match="uninitialized"):
        operator["_execute"](arguments)
    assert not missing.exists()
    assert calls == []

    arguments.state_root = replacement
    with pytest.raises(
        operator["OperatorError"], match="replacement state-root"
    ):
        operator["_execute"](arguments)
    assert calls == []

    relocated = tmp_path / "relocated"
    relocated_ledger = relocated / "ledger"
    relocated_ledger.mkdir(parents=True)
    for source in (state / "ledger").iterdir():
        (relocated_ledger / source.name).write_bytes(source.read_bytes())
    marker_name = operator["SEQUENCE_NAMESPACE_FILENAME"]
    (relocated / marker_name).write_bytes((state / marker_name).read_bytes())
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(
            operator["OperatorError"], match="migration is forbidden"
        ):
            operator["_load_state_authority"](repo, relocated)


@pytest.mark.parametrize(
    "corruption",
    [
        "gap",
        "truncated-tail",
        "unexpected-entry",
        "directory-reservation",
        "noncanonical-reservation",
        "sequence-payload-mismatch",
        "duplicate-capture-id",
        "duplicate-run-role",
        "genesis-byte-drift",
    ],
)
def test_operator_full_sequence_ledger_validation_fails_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    corruption: str,
) -> None:
    operator = _operator_module()
    repo, state, _locator, authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    ledger = state / "ledger"
    sixth = ledger / "sequence-00000000000000000006.json"
    if corruption == "gap":
        sixth.rename(ledger / "sequence-00000000000000000007.json")
    elif corruption == "truncated-tail":
        sixth.unlink()
    elif corruption == "unexpected-entry":
        (ledger / "README.txt").write_bytes(b"not-ledger-state\n")
    elif corruption == "directory-reservation":
        sixth.unlink()
        sixth.mkdir()
    elif corruption == "noncanonical-reservation":
        sixth.write_bytes(b"{}\n")
    else:
        payload = json.loads(sixth.read_bytes())
        if corruption == "sequence-payload-mismatch":
            payload["capture_sequence"] = 5
        elif corruption in {"duplicate-capture-id", "duplicate-run-role"}:
            first = json.loads(
                (ledger / "sequence-00000000000000000001.json").read_bytes()
            )
            if corruption == "duplicate-capture-id":
                payload["capture_id"] = first["capture_id"]
            else:
                payload["run_id"] = first["run_id"]
                payload["role_id"] = first["role_id"]
        else:
            payload["capture_id"] = "cap-existing-six-drifted"
        sixth.write_bytes(operator["_canonical_bytes"](payload))
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"]):
            operator["_validate_sequence_ledger"](
                ledger,
                repo=repo,
                state_authority=authority,
            )


@pytest.mark.parametrize(
    "drift",
    ["ahead", "behind", "inventory-digest", "tail-digest"],
)
def test_operator_mutable_head_must_exactly_match_ledger(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    drift: str,
) -> None:
    operator = _operator_module()
    repo, state, _locator, _authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    paths = operator["_authority_control_paths"]()
    head = json.loads(paths["head"].read_bytes())
    if drift == "ahead":
        head["high_water"] += 1
    elif drift == "behind":
        head["high_water"] -= 1
    elif drift == "inventory-digest":
        head["inventory_sha256"] = "1" * 64
    else:
        head["tail_sha256"] = "2" * 64
    paths["head"].write_bytes(operator["_canonical_bytes"](head))
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"], match="head differ"):
            operator["_load_state_authority"](repo, state)
    fault = json.loads(paths["fault"].read_bytes())
    assert fault["status"] == operator["STATE_FAULT_LATCHED_STATUS"]
    assert fault["failure_stage"] == "LEDGER_HEAD_MISMATCH"


def test_operator_post_genesis_tail_rollback_is_latched(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    repo, state, _locator, authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    with operator["_authority_kernel_lock"](repo):
        sequence = operator["_reserve_sequence"](
            state / "ledger",
            repo=repo,
            state_authority=authority,
            run_id="run-tail-rollback",
            capture_id="cap-tail-rollback",
            role_id="GPU1_ISOLATED_SUMO_1_25_REFERENCE",
            commit="b" * 40,
            policy_binding_sha256="e" * 64,
        )
    assert sequence == 7
    tail = state / "ledger" / f"sequence-{sequence:020d}.json"
    tail.unlink()
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"], match="head differ"):
            operator["_load_state_authority"](repo, state)
    fault = json.loads(operator["_authority_control_paths"]()["fault"].read_bytes())
    assert fault["status"] == operator["STATE_FAULT_LATCHED_STATUS"]


@pytest.mark.parametrize("crash_stage", ["write", "fsync", "replace"])
def test_operator_append_crash_never_unlinks_ledger_and_latches_fault(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crash_stage: str,
) -> None:
    operator = _operator_module()
    repo, state, _locator, authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    globals_ = operator["_reserve_sequence"].__globals__
    paths = operator["_authority_control_paths"]()
    if crash_stage == "write":
        original = os.write
        injected = False

        def crash_once(descriptor: int, raw: bytes) -> int:
            nonlocal injected
            if not injected:
                injected = True
                if raw:
                    original(descriptor, raw[:1])
                raise OSError("injected ledger write crash")
            return original(descriptor, raw)

        monkeypatch.setattr(globals_["os"], "write", crash_once)
    elif crash_stage == "fsync":
        original_fsync = os.fsync
        injected = False

        def fsync_crash_once(descriptor: int) -> None:
            nonlocal injected
            if not injected:
                injected = True
                raise OSError("injected ledger fsync crash")
            original_fsync(descriptor)

        monkeypatch.setattr(globals_["os"], "fsync", fsync_crash_once)
    else:
        original_replace = os.replace

        def head_replace_crash(source: object, destination: object) -> None:
            if Path(destination) == paths["head"]:
                raise OSError("injected head replace crash")
            original_replace(source, destination)

        monkeypatch.setattr(globals_["os"], "replace", head_replace_crash)
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"]):
            operator["_reserve_sequence"](
                state / "ledger",
                repo=repo,
                state_authority=authority,
                run_id=f"run-crash-{crash_stage}",
                capture_id=f"cap-crash-{crash_stage}",
                role_id="GPU1_ISOLATED_SUMO_1_25_REFERENCE",
                commit="b" * 40,
                policy_binding_sha256="e" * 64,
            )
    seventh = state / "ledger" / "sequence-00000000000000000007.json"
    assert seventh.exists()
    fault = json.loads(paths["fault"].read_bytes())
    assert fault["status"] == operator["STATE_FAULT_LATCHED_STATUS"]
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"], match="fault latch"):
            operator["_load_state_authority"](repo, state)
    assert not (
        state / "ledger" / "sequence-00000000000000000008.json"
    ).exists()


def test_operator_state_authority_rejects_locator_or_marker_drift(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    repo, state, locator, _authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    locator_raw = locator.read_bytes()
    locator.unlink()
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"]):
            operator["_load_state_authority"](repo, state)
    locator.write_bytes(locator_raw)

    marker_path = state / operator["SEQUENCE_NAMESPACE_FILENAME"]
    marker = json.loads(marker_path.read_bytes())
    marker["status"] = "REPLACED"
    marker_path.write_bytes(operator["_canonical_bytes"](marker))
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"], match="marker differs"):
            operator["_load_state_authority"](repo, state)

    marker["status"] = operator["SEQUENCE_NAMESPACE_STATUS"]
    marker_raw = operator["_canonical_bytes"](marker)
    marker_path.write_bytes(marker_raw)
    locator_payload = json.loads(locator.read_bytes())
    locator_payload["namespace_marker_sha256"] = hashlib.sha256(
        marker_raw
    ).hexdigest()
    locator.write_bytes(operator["_canonical_bytes"](locator_payload))
    first = state / "ledger" / "sequence-00000000000000000001.json"
    first_payload = json.loads(first.read_bytes())
    first_payload["capture_id"] = "cap-existing-one-drifted"
    first.write_bytes(operator["_canonical_bytes"](first_payload))
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(
            operator["OperatorError"], match="sequence ledger validation failed"
        ):
            operator["_load_state_authority"](repo, state)


def test_operator_remote_command_has_only_frozen_role_authority() -> None:
    operator = _operator_module()
    command = operator["_remote_wrapper_command"](
        mode="capture",
        role_id="GPU1_ISOLATED_SUMO_1_25_REFERENCE",
        run_id="run-1",
        capture_id="cap-1",
        capture_sequence=7,
        session_id="ssh-1",
        commit="a" * 40,
        manifest_sha256="b" * 64,
    )
    assert "PasswordAuthentication" not in command
    assert "collect_server_runtime_attestation" not in command
    assert "remote_server_runtime_capture_wrapper_v05.py" in command
    assert " -I -S -B " in command
    assert " capture --deployment-root " in command
    assert "/home/" not in command
    with pytest.raises(
        operator["OperatorError"], match="authority"  # type: ignore[arg-type]
    ):
        operator["_remote_wrapper_command"](
            mode="capture",
            role_id="CALLER_ROLE",
            run_id="run-1",
            capture_id="cap-1",
            capture_sequence=7,
            session_id="ssh-1",
            commit="a" * 40,
            manifest_sha256="b" * 64,
        )


def test_operator_ssh_options_forbid_password_forwarding_and_reuse() -> None:
    operator = _operator_module()
    options = " ".join(operator["_SSH_OPTIONS"])
    for required in (
        "BatchMode=yes",
        "PasswordAuthentication=no",
        "KbdInteractiveAuthentication=no",
        "StrictHostKeyChecking=yes",
        "VerifyHostKeyDNS=no",
        "KnownHostsCommand=none",
        "RemoteCommand=none",
        "IdentityAgent=none",
        "PKCS11Provider=none",
        "SecurityKeyProvider=internal",
        "ForwardAgent=no",
        "ForwardX11=no",
        "ClearAllForwardings=yes",
        "Tunnel=no",
        "SendEnv=none",
        "ControlMaster=no",
        "ControlPersist=no",
        "ProxyCommand=none",
        "ProxyJump=none",
    ):
        assert required in options


def test_operator_client_environment_is_real_platform_minimal_whitelist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    monkeypatch.setenv("PROGRAMDATA", r"C:\ProgramData")
    forbidden = {
        "PATH": r"C:\untrusted-bin",
        "PYTHONHOME": r"C:\untrusted-python",
        "PYTHONPATH": r"C:\untrusted-modules",
        "GIT_DIR": r"C:\redirected-git",
        "GIT_SSH_COMMAND": "untrusted-command",
        "SSH_AUTH_SOCK": r"C:\agent.sock",
        "SSH_ASKPASS": r"C:\askpass.exe",
        "PASSWORD": "dummy_credential_like_value",
        "AWS_SECRET_ACCESS_KEY": "dummy_credential_like_value",
    }
    for name, value in forbidden.items():
        monkeypatch.setenv(name, value)
    environment = operator["_client_environment"]()
    allowed = {"LC_ALL", "SYSTEMROOT", "WINDIR"}
    if os.name == "nt":
        allowed.add("PROGRAMDATA")
        assert environment["PROGRAMDATA"] == r"C:\ProgramData"
    else:
        assert "PROGRAMDATA" not in environment
    assert environment["LC_ALL"] == "C"
    assert set(environment) <= allowed
    assert set(environment).isdisjoint(forbidden)


def _external_ssh_policy_fixture(
    operator: dict[str, object],
    tmp_path: Path,
    *,
    same_alias: bool = False,
    same_fingerprint: bool = False,
) -> tuple[Path, Path, dict[str, Path]]:
    repo = tmp_path / "repo"
    repo.mkdir()
    external = tmp_path / "external"
    external.mkdir()
    paths: dict[str, Path] = {}

    def frozen_file(name: str, raw: bytes) -> dict[str, str]:
        path = external / name
        path.write_bytes(raw)
        paths[name] = path
        return {
            "path": str(path.resolve()),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }

    clients = {
        "git": frozen_file("git-client", b"git-client\n"),
        "python": {
            "path": str(Path(sys.executable).resolve()),
            "sha256": hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest(),
        },
        "scp": frozen_file("scp-client", b"scp-client\n"),
        "ssh": frozen_file("ssh-client", b"ssh-client\n"),
    }
    first_fingerprint = "SHA256:" + "A" * 43
    second_fingerprint = (
        first_fingerprint if same_fingerprint else "SHA256:" + "B" * 43
    )
    slots = []
    for slot_id, alias, fingerprint in (
        ("GPU1", "gpu-one", first_fingerprint),
        ("GPU2", "gpu-one" if same_alias else "gpu-two", second_fingerprint),
    ):
        slots.append(
            {
                "expected_host_key_algorithm": "ssh-ed25519",
                "expected_host_key_fingerprint": fingerprint,
                "identity_file": frozen_file(
                    f"{slot_id}.identity", f"identity-{slot_id}\n".encode()
                ),
                "known_hosts_file": frozen_file(
                    f"{slot_id}.known_hosts", f"known-{slot_id}\n".encode()
                ),
                "slot_id": slot_id,
                "ssh_alias": alias,
                "ssh_config": frozen_file(
                    f"{slot_id}.ssh_config", f"Host {alias}\n".encode()
                ),
            }
        )
    manifest = {
        "clients": clients,
        "schema_version": operator["SSH_POLICY_SCHEMA_VERSION"],
        "slots": slots,
    }
    manifest_path = external / "ssh-policy.json"
    manifest_path.write_bytes(operator["_canonical_bytes"](manifest))
    paths["manifest"] = manifest_path
    return repo, manifest_path, paths


def _effective_binding_policies(
    external_policy: dict[str, object],
) -> dict[str, dict[str, str]]:
    result = {}
    for slot_id, target in (("GPU1", b"target-one"), ("GPU2", b"target-two")):
        slot = external_policy["slots"][slot_id]  # type: ignore[index]
        result[slot_id] = {
            "effective_policy_sha256": hashlib.sha256(
                b"effective-" + target
            ).hexdigest(),
            "expected_host_key_algorithm": slot[
                "expected_host_key_algorithm"
            ],
            "expected_host_key_fingerprint": slot[
                "expected_host_key_fingerprint"
            ],
            "identity_file_sha256": slot["identity"]["snapshot"]["sha256"],
            "known_hosts_sha256": slot["known_hosts"]["snapshot"]["sha256"],
            "ssh_config_sha256": slot["ssh_config"]["snapshot"]["sha256"],
            "ssh_policy_manifest_sha256": external_policy["manifest"][
                "snapshot"
            ]["sha256"],  # type: ignore[index]
            "target_binding_sha256": hashlib.sha256(target).hexdigest(),
        }
    return result


def _windows_omitted_none_ssh_g(
    slot: dict[str, object], *, explicit: tuple[str, str] | None = None
) -> bytes:
    known = slot["known_hosts"]["path"]  # type: ignore[index]
    identity = slot["identity"]["path"]  # type: ignore[index]
    lines = [
        "batchmode yes",
        "canonicalizehostname false",
        "exitonforwardfailure yes",
        "passwordauthentication no",
        "kbdinteractiveauthentication no",
        "pubkeyauthentication yes",
        "preferredauthentications publickey",
        "identitiesonly yes",
        "stricthostkeychecking yes",
        "forwardagent no",
        "forwardx11 no",
        "clearallforwardings yes",
        "verifyhostkeydns no",
        "identityagent none",
        "securitykeyprovider internal",
        "permitlocalcommand no",
        "controlmaster no",
        "controlpersist no",
        "globalknownhostsfile none",
        "requesttty false",
        "tunnel false",
        "updatehostkeys false",
        "sendenv none",
        "proxycommand none",
        "proxyjump none",
        f"userknownhostsfile {known.as_posix()}",
        f"identityfile {identity.as_posix()}",
        "hostname internal-gpu-one",
        "port 22",
        "user operator",
    ]
    if explicit is not None:
        lines.append(f"{explicit[0]} {explicit[1]}")
    return ("\n".join(lines) + "\n").encode()


def test_operator_ssh_policy_and_session_audit_are_sanitized(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator_module()
    repo, manifest_path, _paths = _external_ssh_policy_fixture(
        operator, tmp_path
    )
    external_policy = operator["_load_ssh_policy"](repo, manifest_path)
    slot = external_policy["slots"]["GPU1"]
    known = slot["known_hosts"]["path"]
    identity = slot["identity"]["path"]
    effective = (
        "batchmode yes\npasswordauthentication no\n"
        "canonicalizehostname false\nexitonforwardfailure yes\n"
        "kbdinteractiveauthentication no\npubkeyauthentication yes\n"
        "preferredauthentications publickey\n"
        "identitiesonly yes\nstricthostkeychecking yes\n"
        "forwardagent no\nforwardx11 no\nclearallforwardings yes\n"
        "verifyhostkeydns no\nknownhostscommand none\nremotecommand none\n"
        "identityagent none\npkcs11provider none\nsecuritykeyprovider internal\n"
        "permitlocalcommand no\ncontrolmaster no\ncontrolpath none\n"
        "controlpersist no\nproxycommand none\nproxyjump none\n"
        "globalknownhostsfile none\nrequesttty false\ntunnel false\n"
        "updatehostkeys false\nsendenv none\n"
        f"userknownhostsfile {known.as_posix()}\n"
        f"identityfile {identity.as_posix()}\n"
        "hostname internal-gpu-one\nport 22\nuser operator\n"
    ).encode()

    def fake_run(*_args: object, **_kwargs: object) -> object:
        return __import__("subprocess").CompletedProcess([], 0, effective, b"")

    monkeypatch.setitem(
        operator["_validate_ssh_policy"].__globals__, "subprocess",  # type: ignore[attr-defined]
        types.SimpleNamespace(run=fake_run, DEVNULL=-1, PIPE=-1, SubprocessError=Exception),
    )
    policy = operator["_validate_ssh_policy"](
        repo, external_policy, "GPU1"
    )
    assert policy["known_hosts_sha256"] == hashlib.sha256(
        known.read_bytes()
    ).hexdigest()
    fingerprint = slot["expected_host_key_fingerprint"]
    raw = (
        f"debug1: Server host key: ssh-ed25519 {fingerprint}\n".encode()
        + b'debug1: Authenticated to secret.example (1.2.3.4) using "publickey".\n'
    )
    session = operator["_session_record"](raw, policy, "ssh-1")
    serialized = json.dumps(session)
    assert "secret.example" not in serialized
    assert "1.2.3.4" not in serialized
    assert session["authentication_method"] == "publickey"
    assert session["host_key_fingerprint"] == fingerprint


def test_operator_accepts_windows_ssh_g_omitted_none_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator_module()
    repo, manifest_path, _paths = _external_ssh_policy_fixture(operator, tmp_path)
    external_policy = operator["_load_ssh_policy"](repo, manifest_path)
    output = _windows_omitted_none_ssh_g(external_policy["slots"]["GPU1"])
    monkeypatch.setitem(
        operator["_validate_ssh_policy"].__globals__,  # type: ignore[attr-defined]
        "subprocess",
        types.SimpleNamespace(
            DEVNULL=-1,
            PIPE=-1,
            SubprocessError=Exception,
            run=lambda *_args, **_kwargs: types.SimpleNamespace(
                returncode=0, stdout=output, stderr=b""
            ),
        ),
    )
    result = operator["_validate_ssh_policy"](
        repo, external_policy, "GPU1"
    )
    assert result["target_binding_sha256"] == hashlib.sha256(
        b"internal-gpu-one\x0022\x00operator"
    ).hexdigest()


@pytest.mark.parametrize(
    "key,value",
    [
        ("knownhostscommand", "/bin/helper"),
        ("remotecommand", "/bin/helper"),
        ("pkcs11provider", "/bin/provider"),
        ("controlpath", "/tmp/control"),
    ],
)
def test_operator_rejects_explicit_non_none_for_omitted_none_fields(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    value: str,
) -> None:
    operator = _operator_module()
    repo, manifest_path, _paths = _external_ssh_policy_fixture(operator, tmp_path)
    external_policy = operator["_load_ssh_policy"](repo, manifest_path)
    output = _windows_omitted_none_ssh_g(
        external_policy["slots"]["GPU1"], explicit=(key, value)
    )
    monkeypatch.setitem(
        operator["_validate_ssh_policy"].__globals__,  # type: ignore[attr-defined]
        "subprocess",
        types.SimpleNamespace(
            DEVNULL=-1,
            PIPE=-1,
            SubprocessError=Exception,
            run=lambda *_args, **_kwargs: types.SimpleNamespace(
                returncode=0, stdout=output, stderr=b""
            ),
        ),
    )
    with pytest.raises(operator["OperatorError"], match="omitted-none"):
        operator["_validate_ssh_policy"](repo, external_policy, "GPU1")


@pytest.mark.parametrize("failure", ["alias", "fingerprint"])
def test_operator_rejects_same_gpu_alias_or_host_fingerprint(
    tmp_path: Path, failure: str
) -> None:
    operator = _operator_module()
    repo, manifest_path, _paths = _external_ssh_policy_fixture(
        operator,
        tmp_path,
        same_alias=failure == "alias",
        same_fingerprint=failure == "fingerprint",
    )
    with pytest.raises(operator["OperatorError"], match="must be distinct"):
        operator["_load_ssh_policy"](repo, manifest_path)


@pytest.mark.parametrize(
    "config",
    [
        b"Include=/private/extra.conf\n",
        b"Match exec /usr/bin/true\n",
        b"KnownHostsCommand /usr/bin/helper\n",
        b"RemoteCommand /usr/bin/helper\n",
        b"ProxyCommand=/usr/bin/helper\n",
        b"SetEnv TOKEN=value\n",
        b"SendEnv LANG\n",
        b"CertificateFile /private/certificate\n",
        b"CanonicalizeHostname yes\n",
        b"CanonicalDomains example.invalid\n",
        b"CanonicalizeMaxDots 2\n",
        b"CanonicalizeFallbackLocal yes\n",
        b"CanonicalizePermittedCNAMEs *.a:*.b\n",
        b"Tunnel yes\n",
        b"TunnelDevice any:any\n",
        b"LocalForward 1 localhost:1\n",
        b"RemoteForward 1 localhost:1\n",
        b"DynamicForward 1\n",
    ],
)
def test_operator_rejects_dynamic_ssh_config(config: bytes) -> None:
    operator = _operator_module()
    with pytest.raises(operator["OperatorError"], match="dynamic SSH"):
        operator["_assert_static_ssh_config"](config)


def test_operator_policy_snapshot_uses_absolute_clients_and_detects_drift(
    tmp_path: Path,
) -> None:
    operator = _operator_module()
    repo, manifest_path, paths = _external_ssh_policy_fixture(operator, tmp_path)
    policy = operator["_load_ssh_policy"](repo, manifest_path)
    command = operator["_ssh_base"](policy, "GPU1")
    assert Path(command[0]).is_absolute()
    assert Path(command[2]).is_absolute()
    assert Path(policy["clients"]["git"]["path"]).is_absolute()
    paths["ssh-client"].write_bytes(b"drifted-client\n")
    with pytest.raises(operator["OperatorError"], match="drifted"):
        operator["_revalidate_policy_snapshot"](repo, policy, "GPU1")


@pytest.mark.parametrize("changed", ["manifest", "target", "key", "client"])
def test_operator_recovery_rejects_changed_policy_binding(
    tmp_path: Path, changed: str
) -> None:
    operator = _operator_module()
    repo, manifest_path, _paths = _external_ssh_policy_fixture(operator, tmp_path)
    external_policy = operator["_load_ssh_policy"](repo, manifest_path)
    effective = _effective_binding_policies(external_policy)
    stored = operator["_policy_binding"](external_policy, effective)
    stored_raw = operator["_canonical_bytes"](stored)
    campaign = {
        "policy_binding_sha256": hashlib.sha256(stored_raw).hexdigest()
    }
    current = copy.deepcopy(stored)
    if changed == "manifest":
        current["ssh_policy_manifest"]["sha256"] = "c" * 64
    elif changed == "target":
        current["slots"][0]["target_binding_sha256"] = "c" * 64
    elif changed == "key":
        current["slots"][0]["expected_host_key_fingerprint"] = (
            "SHA256:" + "C" * 43
        )
    else:
        current["clients"][0]["sha256"] = "c" * 64
    with pytest.raises(operator["OperatorError"], match="differs from the campaign"):
        operator["_validate_recovery_policy_binding"](
            stored_raw, stored, campaign, current
        )


def test_operator_campaign_requires_exact_ledger_reservations(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    repo, state, _locator, authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    binding_sha = "d" * 64
    commit = "a" * 40
    with operator["_authority_kernel_lock"](repo):
        campaign = operator["_reserve_campaign"](
            state,
            commit,
            binding_sha,
            repo=repo,
            state_authority=authority,
        )
        captures = operator["_validate_campaign_and_ledger"](
            campaign,
            repo=repo,
            state_root=state,
            run_id=campaign["run_id"],
            commit=commit,
            policy_binding_sha256=binding_sha,
            state_authority=authority,
        )
    assert captures == campaign["captures"]
    first = captures[0]
    ledger_path = state / "ledger" / (
        f"sequence-{first['capture_sequence']:020d}.json"
    )
    tampered = json.loads(ledger_path.read_bytes())
    tampered["policy_binding_sha256"] = "e" * 64
    ledger_path.write_bytes(operator["_canonical_bytes"](tampered))
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"]):
            operator["_validate_campaign_and_ledger"](
                campaign,
                repo=repo,
                state_root=state,
                run_id=campaign["run_id"],
                commit=commit,
                policy_binding_sha256=binding_sha,
                state_authority=authority,
            )


def test_operator_rejects_same_effective_target_under_distinct_aliases() -> None:
    operator = _operator_module()
    same = hashlib.sha256(b"same-logical-target").hexdigest()
    policies = {
        "GPU1": {"target_binding_sha256": same},
        "GPU2": {"target_binding_sha256": same},
    }
    with pytest.raises(operator["OperatorError"], match="targets must be distinct"):
        operator["_require_distinct_slot_targets"](policies)
    policies["GPU2"]["target_binding_sha256"] = hashlib.sha256(
        b"different-logical-target"
    ).hexdigest()
    operator["_require_distinct_slot_targets"](policies)


def test_operator_rejects_windows_reparse_points(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator_module()
    assert operator["_is_reparse_stat"](
        types.SimpleNamespace(st_file_attributes=0x400)
    )
    repo = tmp_path / "repo"
    repo.mkdir()
    external = tmp_path / "external"
    external.mkdir()
    monkeypatch.setitem(
        operator["_outside_repository"].__globals__,  # type: ignore[attr-defined]
        "_is_reparse_stat",
        lambda _value: True,
    )
    with pytest.raises(operator["OperatorError"], match="reparse"):
        operator["_outside_repository"](external, repo)


def test_operator_sequence_ledger_saturation_fails_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator_module()
    repo, state, _locator, authority = _operator_state_authority_fixture(
        operator, tmp_path, monkeypatch
    )
    monkeypatch.setitem(
        operator["_reserve_sequence"].__globals__, "MAX_SEQUENCE", 6
    )
    monkeypatch.setitem(
        operator["_reserve_sequence"].__globals__,
        "_revalidate_state_authority",
        lambda *_args: authority,
    )
    with operator["_authority_kernel_lock"](repo):
        with pytest.raises(operator["OperatorError"], match="saturated"):
            operator["_reserve_sequence"](
                state / "ledger",
                repo=repo,
                state_authority=authority,
                run_id="run-a",
                capture_id="cap-a",
                role_id="GPU1_ISOLATED_SUMO_1_25_REFERENCE",
                commit="a" * 40,
                policy_binding_sha256="f" * 64,
            )


def test_operator_ssh_session_rejects_oversized_stderr_before_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator_module()
    repo, manifest_path, _paths = _external_ssh_policy_fixture(operator, tmp_path)
    policy = operator["_load_ssh_policy"](repo, manifest_path)
    oversized = b"x" * (operator["MAX_STDERR_BYTES"] + 1)
    monkeypatch.setitem(
        operator["_run_ssh_text"].__globals__,  # type: ignore[attr-defined]
        "_run_bounded_process",
        lambda *_args, **_kwargs: types.SimpleNamespace(
            returncode=1,
            stdout=b"",
            stdout_overbound=False,
            stderr=oversized,
            stderr_overbound=True,
            timed_out=False,
        ),
    )
    with pytest.raises(operator["OperatorError"], match="did not complete"):
        operator["_run_ssh_text"](
            repo,
            policy,
            "GPU1",
            "set -eu; true",
            {
                "expected_host_key_algorithm": "ssh-ed25519",
                "expected_host_key_fingerprint": "SHA256:" + "A" * 43,
            },
        )


def test_operator_ssh_g_failure_still_revalidates_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator_module()
    repo, manifest_path, _paths = _external_ssh_policy_fixture(operator, tmp_path)
    policy = operator["_load_ssh_policy"](repo, manifest_path)
    globals_ = operator["_validate_ssh_policy"].__globals__  # type: ignore[attr-defined]
    checkpoints: list[str] = []
    monkeypatch.setitem(
        globals_,
        "_revalidate_policy_snapshot",
        lambda _repo, _policy, slot: checkpoints.append(slot),
    )
    monkeypatch.setitem(
        globals_,
        "subprocess",
        types.SimpleNamespace(
            DEVNULL=-1,
            PIPE=-1,
            SubprocessError=Exception,
            run=lambda *_args, **_kwargs: types.SimpleNamespace(
                returncode=1, stdout=b"", stderr=b"failed"
            ),
        ),
    )
    with pytest.raises(operator["OperatorError"], match="did not complete"):
        operator["_validate_ssh_policy"](repo, policy, "GPU1")
    assert checkpoints == ["GPU1", "GPU1"]


def test_operator_deploy_command_verifies_exact_tar_members_and_hashes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator_module()
    commands: list[str] = []
    host_fingerprint = "SHA256:" + "A" * 43
    policy = {
        "clients": {"scp": {"path": tmp_path / "scp"}},
        "slots": {
            "GPU1": {
                "alias": "gpu-one",
                "ssh_config": {"path": tmp_path / "ssh-config"},
            }
        },
    }
    effective = {
        "expected_host_key_algorithm": "ssh-ed25519",
        "expected_host_key_fingerprint": host_fingerprint,
    }
    globals_ = operator["_deploy"].__globals__  # type: ignore[attr-defined]

    def fake_ssh(
        _repo: Path,
        _policy: dict[str, object],
        _slot: str,
        command: str,
        _effective: dict[str, object],
    ) -> tuple[bytes, dict[str, str]]:
        commands.append(command)
        return b"", {"session_id": "ssh-fake"}

    monkeypatch.setitem(globals_, "_run_ssh_text", fake_ssh)
    monkeypatch.setitem(globals_, "_revalidate_policy_snapshot", lambda *_: None)
    ssh_evidence = (
        f"Server host key: ssh-ed25519 {host_fingerprint}\n".encode()
        + b'Authenticated to hidden using "publickey"\n'
    )
    monkeypatch.setitem(
        globals_,
        "_run_bounded_process",
        lambda *_args, **_kwargs: types.SimpleNamespace(
            returncode=0,
            stdout=b"",
            stdout_overbound=False,
            stderr=ssh_evidence,
            stderr_overbound=False,
            timed_out=False,
        ),
    )
    source_records = {
        relative: {"sha256": hashlib.sha256(relative.encode()).hexdigest()}
        for relative in operator["DEPLOYED_SOURCE_PATHS"]
    }
    operator["_deploy"](
        repo=tmp_path / "repo",
        external_policy=policy,
        slot_id="GPU1",
        effective_policy=effective,
        run_id="run-1",
        commit="a" * 40,
        bundle_path=tmp_path / "source.tar",
        manifest_path=tmp_path / "manifest.json",
        bundle_sha256="b" * 64,
        manifest_sha256="c" * 64,
        source_records=source_records,
    )
    extract = commands[-1]
    assert "/bin/mkdir" in commands[0]
    assert "/bin/chmod 500" in extract
    assert "/bin/chmod 400" in extract
    assert "/bin/tar --list --file source.tar" in extract
    assert "--no-same-permissions" in extract
    for relative, record in source_records.items():
        assert relative in extract
        assert record["sha256"] in extract


def test_operator_session_audit_binds_campaign_policy() -> None:
    operator = _operator_module()
    source = inspect.getsource(operator["_capture_remote"])
    assert '"policy_binding_sha256": policy_binding_sha256' in source


def test_operator_isolated_verifier_ignores_parent_module_and_site_poison(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = _operator_module()
    records = {}
    for relative in (
        operator["SERVER_RUNTIME_RELATIVE_PATH"],
        operator["ATTESTATION_VERIFIER_RELATIVE_PATH"],
    ):
        raw = (ROOT / relative).read_bytes()
        records[relative] = {
            "raw": raw,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    poison = tmp_path / "poison"
    poison.mkdir()
    marker = tmp_path / "sitecustomize-loaded"
    (poison / "sitecustomize.py").write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('loaded')\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PYTHONPATH", str(poison))
    monkeypatch.setitem(
        sys.modules,
        "cascade_pinn.sumo.server_runtime_v05",
        types.SimpleNamespace(verify_server_runtime_lock_bytes=lambda *_: None),
    )
    receipt_raw = _independent_canonical(_server_capture_fixture())
    result = operator["_run_isolated_verifier"](
        records,
        {
            "lock": base64.b64encode(_lock_raw()).decode("ascii"),
            "mode": "verify",
            "receipt": base64.b64encode(receipt_raw).decode("ascii"),
        },
    )
    assert result["is_server_capture"] is True
    assert not marker.exists()


def test_remote_wrapper_requires_isolated_python_and_collector_flags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wrapper = _remote_wrapper_module()
    globals_ = wrapper["_require_isolated_python"].__globals__  # type: ignore[attr-defined]
    good_flags = types.SimpleNamespace(
        isolated=1, no_site=1, dont_write_bytecode=1, safe_path=True
    )
    monkeypatch.setitem(globals_, "sys", types.SimpleNamespace(flags=good_flags))
    wrapper["_require_isolated_python"]()
    bad_flags = types.SimpleNamespace(
        isolated=1, no_site=0, dont_write_bytecode=1, safe_path=True
    )
    monkeypatch.setitem(globals_, "sys", types.SimpleNamespace(flags=bad_flags))
    with pytest.raises(wrapper["WrapperError"], match="-I -S -B"):
        wrapper["_require_isolated_python"]()
    capture_source = inspect.getsource(wrapper["_capture"])
    assert '"-I"' in capture_source
    assert '"-S"' in capture_source
    assert '"-B"' in capture_source


def test_remote_wrapper_role_paths_and_environment_are_internal_authority(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wrapper = _remote_wrapper_module()
    monkeypatch.setitem(
        wrapper["_role_paths"].__globals__,  # type: ignore[attr-defined]
        "_account_home",
        lambda: Path("/frozen/account-home"),
    )
    paths = wrapper["_role_paths"](
        "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE"
    )
    assert paths["python"] == "/usr/bin/python3.12"
    assert paths["sumo"].endswith("/sumo/bin/sumo")
    environment = wrapper["_clean_environment"](paths)
    assert environment == {
        "LANG": "C",
        "LC_ALL": "C",
        "PATH": "/usr/bin:/bin",
        "PYTHONPATH": paths["sumo_home"] + "/tools",
        "SUMO_HOME": paths["sumo_home"],
        "TZ": "UTC",
    }
    assert "LD_LIBRARY_PATH" not in environment
    assert "LD_PRELOAD" not in environment
    with pytest.raises(
        wrapper["WrapperError"], match="authority registry"  # type: ignore[arg-type]
    ):
        wrapper["_role_paths"]("CALLER_ROLE")


def test_remote_wrapper_separates_receipt_stdout_from_summary_stderr(
    capfd: pytest.CaptureFixture[str],
) -> None:
    wrapper = _remote_wrapper_module()
    receipt = b'{"receipt":true}\n'
    wrapper["_emit_summary"]({"status": "READY_TO_STREAM"})
    wrapper["_stream_receipt"](receipt)
    stdout, stderr = capfd.readouterr()
    assert stdout.encode() == receipt
    assert stderr.startswith("T2_OPERATOR_REMOTE_SUMMARY:")
    assert "receipt" not in stderr


def test_remote_transfer_only_never_starts_collector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wrapper = _remote_wrapper_module()
    run_id = "run-1"
    capture_id = "cap-1"
    role_id = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
    sequence = 11
    commit = "a" * 40
    manifest_sha = "b" * 64
    receipt_raw = b'{"retained":true}\n'
    receipt_identity = {
        "byte_count": len(receipt_raw),
        "sha256": hashlib.sha256(receipt_raw).hexdigest(),
    }
    ldd = {
        "byte_count": 10,
        "logical_path": "/usr/bin/ldd",
        "realpath": "/usr/bin/ldd",
        "sha256": "c" * 64,
    }
    capture_audit = {
        "capture_id": capture_id,
        "capture_sequence": sequence,
        "deployment_manifest_sha256": manifest_sha,
        "git_commit": commit,
        "ldd_identity": ldd,
        "mode": "CAPTURE",
        "receipt": receipt_identity,
        "role_id": role_id,
        "run_id": run_id,
        "schema_version": wrapper["AUDIT_SCHEMA_VERSION"],
    }
    capture_audit_raw = wrapper["_canonical_bytes"](capture_audit)
    fake_root = tmp_path / run_id / commit
    writes: list[tuple[Path, bytes]] = []
    streamed: list[bytes] = []

    globals_ = wrapper["_transfer_only"].__globals__  # type: ignore[attr-defined]
    monkeypatch.setitem(globals_, "_validate_deployment_root", lambda *_: fake_root)
    monkeypatch.setitem(
        globals_, "_load_manifest", lambda *_: ({"git_commit": commit}, {})
    )
    monkeypatch.setitem(
        globals_, "_role_paths", lambda *_: {"python": __import__("sys").executable}
    )
    monkeypatch.setitem(globals_, "_source_snapshot", lambda *_: {"source": "same"})
    monkeypatch.setitem(globals_, "_ldd_identity", lambda: ldd)

    def fake_read(path: Path, *, limit: int) -> tuple[bytes, dict[str, object]]:
        if path.name == f"{capture_id}.json" and path.parent.name == "audits":
            return capture_audit_raw, {
                "byte_count": len(capture_audit_raw),
                "sha256": hashlib.sha256(capture_audit_raw).hexdigest(),
            }
        return receipt_raw, receipt_identity

    monkeypatch.setitem(globals_, "_read_nofollow", fake_read)
    monkeypatch.setitem(globals_, "_receipt_identity", lambda *_args, **_kw: receipt_identity)
    monkeypatch.setitem(globals_, "_write_exclusive", lambda p, r: writes.append((p, r)))
    monkeypatch.setitem(globals_, "_emit_summary", lambda _value: None)
    monkeypatch.setitem(globals_, "_stream_receipt", lambda raw: streamed.append(raw))
    monkeypatch.setitem(
        globals_,
        "subprocess",
        types.SimpleNamespace(
            run=lambda *_a, **_k: (_ for _ in ()).throw(
                AssertionError("collector must not run")
            )
        ),
    )
    arguments = types.SimpleNamespace(
        run_id=run_id,
        capture_id=capture_id,
        session_id="ssh-recovery",
        capture_sequence=sequence,
        deployment_root=fake_root,
        manifest_sha256=manifest_sha,
        role_id=role_id,
    )
    assert wrapper["_transfer_only"](arguments) == 0
    assert streamed == [receipt_raw]
    assert len(writes) == 1
    assert b"TRANSFER_ONLY" in writes[0][1]
