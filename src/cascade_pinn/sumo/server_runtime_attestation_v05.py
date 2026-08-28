"""Raw-byte verifier for T2 road-traffic server runtime attestations.

This module parses durable collector receipts. It does not import SUMO or
TraCI, open a connection, launch a traffic process, or advance simulation time.
A verified receipt is evidence, never an execution-authorization capability.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import PurePosixPath
from typing import Any

from cascade_pinn.sumo.server_runtime_v05 import (
    FROZEN_RUNTIME_LOCK_ARTIFACT_BYTE_COUNT,
    FROZEN_RUNTIME_LOCK_ARTIFACT_SHA256,
    FROZEN_RUNTIME_LOCK_PAYLOAD_SHA256,
    parse_canonical_runtime_lock_bytes,
    verify_server_runtime_lock_bytes,
)


__all__ = (
    "VerifiedServerRuntimeAttestation",
    "VerifiedSV05SelectedIdentity",
    "aggregate_sv05_selected_identity",
    "verify_server_runtime_attestation_bytes",
)

ATTESTATION_SCHEMA_VERSION = "T2-SUMO-SERVER-RUNTIME-ATTESTATION-v0.1.3"
DOMAIN_SCOPE = "road_transportation_network_only"
ELF_PARSER_ALGORITHM = "T2-ELF-PT-INTERP-STDLIB-v1"
CLEAN_PATH = "/usr/bin:/bin"
LDD_LOGICAL_PATH = "/usr/bin/ldd"
LDD_TOOL_ID = "LDD"
LDD_FINAL_OBSERVATION_COUNT = 10
MAX_ATTESTATION_BYTES = 524288
MAX_JSON_DEPTH = 40
MAX_JSON_NODES = 30000
MAX_JSON_STRING_UTF8_BYTES = 32768
MAX_DEPENDENCIES_PER_ARTIFACT = 256
MAX_ENVIRONMENT_BYTES = 65536
MAX_SCHEMA_OUTPUT_BYTES = 1 << 20
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z", re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_NETCONVERT_SUCCESS_STDOUT_SHA256 = hashlib.sha256(b"Success.\n").hexdigest()
_SCHEMA_PROBE_PROFILE_ID = "T2-NETCONVERT-PLAINXML-LOCAL-XSD-v1"
_SCHEMA_RESOLUTION_POLICY = (
    "SUMO_HOME_DATA_XSD_LOCAL_ONLY_NO_NETWORK_FALLBACK"
)
_TIMESTAMP = re.compile(
    r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:"
    r"[0-9]{2}\.[0-9]{6}Z\Z",
    re.ASCII,
)
_COMPONENT_ROLE_KEYS = (
    ("SUMO", "sumo_path_id"),
    ("NETCONVERT", "netconvert_path_id"),
    ("DUAROUTER", "duarouter_path_id"),
    ("PYTHON", "python_path_id"),
)
_TREE_ROLE_KEYS = (
    ("TRACI_PYTHON_SOURCE", "traci_tree_path_id"),
    ("SUMOLIB_PYTHON_SOURCE", "sumolib_tree_path_id"),
    ("SUMO_XML_SCHEMA", "xsd_tree_path_id"),
    ("SUMO_TYPEMAP", "typemap_tree_path_id"),
)
_GATE_PURPOSES = (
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
_SELECTED_ARTIFACT_IDS = (
    "SUMO_125_SUMO_ELF",
    "SUMO_125_NETCONVERT_ELF",
    "SUMO_125_DUAROUTER_ELF",
)
_SELECTED_TREE_IDS = (
    "SUMO_125_TRACI_PY_TREE",
    "SUMO_125_SUMOLIB_PY_TREE",
    "SUMO_125_XSD_TREE",
    "SUMO_125_TYPEMAP_TREE",
)
_REFERENCE_ROLE = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
_CANDIDATE_ROLE = "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE"
_EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
_TOY_NODES = (
    b'<?xml version="1.0" encoding="UTF-8"?>\n'
    b'<nodes xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    b'xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/'
    b'nodes_file.xsd">\n'
    b'  <node id="n0" x="0.0" y="0.0"/>\n'
    b'  <node id="n1" x="100.0" y="0.0"/>\n'
    b"</nodes>\n"
)
_TOY_EDGES = (
    b'<?xml version="1.0" encoding="UTF-8"?>\n'
    b'<edges xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    b'xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/'
    b'edges_file.xsd">\n'
    b'  <edge id="e0" from="n0" to="n1" numLanes="1" speed="13.89"/>\n'
    b"</edges>\n"
)
TOY_NODES_SHA256 = hashlib.sha256(_TOY_NODES).hexdigest()
TOY_EDGES_SHA256 = hashlib.sha256(_TOY_EDGES).hexdigest()


class ServerRuntimeAttestationError(ValueError):
    """The raw runtime receipt is malformed, incomplete, or inconsistent."""


class VerifiedServerRuntimeAttestation:
    """Immutable verifier-issued evidence; never a launch capability."""

    __slots__ = (
        "_artifact_sha256",
        "_role_id",
        "_run_id",
        "_capture_id",
        "_capture_sequence",
        "_gate_statuses",
        "_selected_artifacts",
        "_selected_trees",
        "_server_capture",
    )

    def __new__(cls, *_args: object, **_kwargs: object) -> object:
        raise TypeError("VerifiedServerRuntimeAttestation is verifier-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("VerifiedServerRuntimeAttestation is immutable")

    def __copy__(self) -> object:
        raise TypeError("VerifiedServerRuntimeAttestation cannot be copied")

    def __deepcopy__(self, _memo: object) -> object:
        raise TypeError("VerifiedServerRuntimeAttestation cannot be deep-copied")

    def __reduce__(self) -> object:
        raise TypeError("VerifiedServerRuntimeAttestation cannot be serialized")

    def __reduce_ex__(self, _protocol: int) -> object:
        raise TypeError("VerifiedServerRuntimeAttestation cannot be serialized")

    @property
    def artifact_sha256(self) -> str:
        return self._artifact_sha256

    @property
    def role_id(self) -> str:
        return self._role_id

    @property
    def run_id(self) -> str:
        return self._run_id

    @property
    def capture_id(self) -> str:
        return self._capture_id

    @property
    def capture_sequence(self) -> int:
        return self._capture_sequence

    @property
    def gate_statuses(self) -> tuple[tuple[str, str], ...]:
        return self._gate_statuses

    @property
    def is_server_capture(self) -> bool:
        return self._server_capture

    @property
    def research_authorized(self) -> bool:
        return False

    @property
    def is_authorization_capability(self) -> bool:
        return False


class VerifiedSV05SelectedIdentity:
    """Immutable SV05 comparison result with deliberately narrow scope."""

    __slots__ = (
        "_run_id",
        "_reference_capture_id",
        "_candidate_capture_id",
        "_artifact_ids",
        "_tree_ids",
    )

    def __new__(cls, *_args: object, **_kwargs: object) -> object:
        raise TypeError("VerifiedSV05SelectedIdentity is verifier-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("VerifiedSV05SelectedIdentity is immutable")

    def __copy__(self) -> object:
        raise TypeError("VerifiedSV05SelectedIdentity cannot be copied")

    def __deepcopy__(self, _memo: object) -> object:
        raise TypeError("VerifiedSV05SelectedIdentity cannot be deep-copied")

    def __reduce__(self) -> object:
        raise TypeError("VerifiedSV05SelectedIdentity cannot be serialized")

    def __reduce_ex__(self, _protocol: int) -> object:
        raise TypeError("VerifiedSV05SelectedIdentity cannot be serialized")

    @property
    def status(self) -> str:
        return "PASS"

    @property
    def gate_id(self) -> str:
        return "T2-RUNTIME-SV05"

    @property
    def identity_scope(self) -> str:
        return "SELECTED_ARTIFACT_AND_TREE_IDENTITY_ONLY"

    @property
    def complete_runtime_byte_identity_claim(self) -> bool:
        return False

    @property
    def run_id(self) -> str:
        return self._run_id

    @property
    def reference_capture_id(self) -> str:
        return self._reference_capture_id

    @property
    def candidate_capture_id(self) -> str:
        return self._candidate_capture_id

    @property
    def artifact_ids(self) -> tuple[str, ...]:
        return self._artifact_ids

    @property
    def tree_ids(self) -> tuple[str, ...]:
        return self._tree_ids

    @property
    def is_authorization_capability(self) -> bool:
        return False


def _issue_attestation(
    *,
    artifact_sha256: str,
    role_id: str,
    run_id: str,
    capture_id: str,
    capture_sequence: int,
    gate_statuses: tuple[tuple[str, str], ...],
    selected_artifacts: tuple[tuple[str, str, int], ...],
    selected_trees: tuple[tuple[str, str, int, int], ...],
    server_capture: bool,
) -> VerifiedServerRuntimeAttestation:
    receipt = object.__new__(VerifiedServerRuntimeAttestation)
    values = {
        "_artifact_sha256": artifact_sha256,
        "_role_id": role_id,
        "_run_id": run_id,
        "_capture_id": capture_id,
        "_capture_sequence": capture_sequence,
        "_gate_statuses": gate_statuses,
        "_selected_artifacts": selected_artifacts,
        "_selected_trees": selected_trees,
        "_server_capture": server_capture,
    }
    for name, value in values.items():
        object.__setattr__(receipt, name, value)
    return receipt


def _issue_sv05(
    reference: VerifiedServerRuntimeAttestation,
    candidate: VerifiedServerRuntimeAttestation,
) -> VerifiedSV05SelectedIdentity:
    result = object.__new__(VerifiedSV05SelectedIdentity)
    object.__setattr__(result, "_run_id", reference.run_id)
    object.__setattr__(
        result, "_reference_capture_id", reference.capture_id
    )
    object.__setattr__(
        result, "_candidate_capture_id", candidate.capture_id
    )
    object.__setattr__(result, "_artifact_ids", _SELECTED_ARTIFACT_IDS)
    object.__setattr__(result, "_tree_ids", _SELECTED_TREE_IDS)
    return result

def canonical_attestation_json_bytes(value: object) -> bytes:
    try:
        text = json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        return (text + "\n").encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeError, OverflowError) as error:
        raise ServerRuntimeAttestationError("cannot canonicalize receipt") from error


def _duplicate_guard(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ServerRuntimeAttestationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_number(_value: str) -> None:
    raise ServerRuntimeAttestationError("floating/non-finite number forbidden")


def _parse_int(value: str) -> int:
    if len(value.lstrip("-")) > 19:
        raise ServerRuntimeAttestationError("integer token exceeds limit")
    try:
        parsed = int(value)
    except (ValueError, OverflowError) as error:
        raise ServerRuntimeAttestationError("invalid integer") from error
    if abs(parsed) > (1 << 63) - 1:
        raise ServerRuntimeAttestationError("integer exceeds limit")
    return parsed


def _check_tree(
    value: object,
    *,
    depth: int = 0,
    budget: list[int] | None = None,
) -> None:
    if budget is None:
        budget = [0]
    if depth > MAX_JSON_DEPTH:
        raise ServerRuntimeAttestationError("JSON depth exceeds limit")
    budget[0] += 1
    if budget[0] > MAX_JSON_NODES:
        raise ServerRuntimeAttestationError("JSON node count exceeds limit")
    if value is None or type(value) in (bool, int):
        return
    if type(value) is str:
        try:
            encoded = value.encode("utf-8", errors="strict")
        except UnicodeError as error:
            raise ServerRuntimeAttestationError("non-scalar string") from error
        if len(encoded) > MAX_JSON_STRING_UTF8_BYTES:
            raise ServerRuntimeAttestationError("string exceeds byte limit")
        if unicodedata.normalize("NFC", value) != value:
            raise ServerRuntimeAttestationError("string is not NFC")
        if any(unicodedata.category(character) == "Cc" for character in value):
            raise ServerRuntimeAttestationError("control character forbidden")
        lowered = value.casefold()
        if "://" in lowered or "@" in value:
            raise ServerRuntimeAttestationError("endpoint-like text forbidden")
        for word in ("password", "passwd", "credential", "private_key"):
            if word in lowered:
                raise ServerRuntimeAttestationError("credential-like text forbidden")
        return
    if type(value) is list:
        for item in value:
            _check_tree(item, depth=depth + 1, budget=budget)
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ServerRuntimeAttestationError("JSON key must be string")
            _check_tree(key, depth=depth + 1, budget=budget)
            _check_tree(item, depth=depth + 1, budget=budget)
        return
    raise ServerRuntimeAttestationError("unsupported JSON value type")


def parse_canonical_attestation_bytes(raw: bytes) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("attestation_raw must be exact bytes")
    if not raw or len(raw) > MAX_ATTESTATION_BYTES:
        raise ServerRuntimeAttestationError("receipt byte count outside limit")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or b"\t" in raw:
        raise ServerRuntimeAttestationError("BOM, CR, or TAB forbidden")
    if not raw.endswith(b"\n") or raw.endswith(b"\n\n"):
        raise ServerRuntimeAttestationError("exactly one terminal LF required")
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_duplicate_guard,
            parse_float=_reject_number,
            parse_constant=_reject_number,
            parse_int=_parse_int,
        )
    except ServerRuntimeAttestationError:
        raise
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise ServerRuntimeAttestationError("invalid JSON receipt") from error
    if type(value) is not dict:
        raise ServerRuntimeAttestationError("receipt root must be object")
    _check_tree(value)
    if canonical_attestation_json_bytes(value) != raw:
        raise ServerRuntimeAttestationError("receipt is not canonical JSON")
    return value


def _keys(value: object, expected: set[str], name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        raise ServerRuntimeAttestationError(f"{name} keys are not exact")
    return value


def _string(value: object, name: str, *, empty: bool = False) -> str:
    if type(value) is not str or (not empty and not value):
        raise ServerRuntimeAttestationError(f"{name} must be a string")
    return value


def _identifier(value: object, name: str) -> str:
    result = _string(value, name)
    if _ID.fullmatch(result) is None:
        raise ServerRuntimeAttestationError(f"{name} is not an identifier")
    return result


def _digest(value: object, name: str) -> str:
    result = _string(value, name)
    if _SHA.fullmatch(result) is None:
        raise ServerRuntimeAttestationError(f"{name} is not SHA-256")
    return result


def _integer(value: object, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ServerRuntimeAttestationError(f"{name} is not a valid integer")
    return value


def _posix_path(value: object, name: str) -> str:
    result = _string(value, name)
    if (
        not result.startswith("/")
        or "\\" in result
        or "\x00" in result
        or "//" in result
        or any(part in (".", "..") for part in PurePosixPath(result).parts)
    ):
        raise ServerRuntimeAttestationError(f"{name} is not an absolute POSIX path")
    return result


def _timestamp(value: object) -> str:
    result = _string(value, "captured_at_utc")
    if _TIMESTAMP.fullmatch(result) is None:
        raise ServerRuntimeAttestationError("captured_at_utc format is not frozen")
    try:
        datetime.fromisoformat(result[:-1] + "+00:00")
    except ValueError as error:
        raise ServerRuntimeAttestationError("invalid capture timestamp") from error
    return result


def _gate_results(
    value: object, expected_statuses: tuple[str, ...]
) -> tuple[tuple[str, str], ...]:
    if type(value) is not list or len(value) != 4:
        raise ServerRuntimeAttestationError("exactly four role gate results required")
    output = []
    for index, ((gate_id, purpose), expected_status) in enumerate(
        zip(_GATE_PURPOSES, expected_statuses, strict=True)
    ):
        record = _keys(
            value[index],
            {"gate_id", "purpose", "status"},
            f"gate_results[{index}]",
        )
        if (
            record["gate_id"] != gate_id
            or record["purpose"] != purpose
            or record["status"] != expected_status
        ):
            raise ServerRuntimeAttestationError("gate result is not derived")
        output.append((gate_id, expected_status))
    return tuple(output)


def _validate_not_run(
    receipt: dict[str, Any],
    role: dict[str, Any],
) -> tuple[
    tuple[tuple[str, str], ...],
    tuple[tuple[str, str, int], ...],
    tuple[tuple[str, str, int, int], ...],
]:
    for name in (
        "artifact_evidence",
        "tree_evidence",
        "import_evidence",
        "tool_evidence",
    ):
        if receipt[name] != []:
            raise ServerRuntimeAttestationError("software fixture carries evidence")
    for name in ("capture_process", "platform", "environment"):
        if receipt[name] != {}:
            raise ServerRuntimeAttestationError("software fixture carries runtime data")
    if receipt["captured_at_utc"] != "NOT_RUN":
        raise ServerRuntimeAttestationError(
            "software fixture timestamp must be NOT_RUN"
        )
    if _integer(receipt["capture_sequence"], "capture_sequence", 0) != 0:
        raise ServerRuntimeAttestationError("software fixture sequence must be zero")
    fixture_probe = _keys(
        receipt["schema_probe"],
        {
            "probe_profile_id",
            "schema_resolution_policy",
            "status",
            "warnings_suppressed",
            "xml_validation_mode",
        },
        "schema_probe",
    )
    if (
        fixture_probe["probe_profile_id"] != _SCHEMA_PROBE_PROFILE_ID
        or fixture_probe["schema_resolution_policy"]
        != _SCHEMA_RESOLUTION_POLICY
        or fixture_probe["status"] != "NOT_RUN"
        or fixture_probe["warnings_suppressed"] is not False
        or fixture_probe["xml_validation_mode"] != "local"
    ):
        raise ServerRuntimeAttestationError("software fixture probe is not frozen")
    if receipt["import_probe"] != {
        "argv_flags": ["-B", "-S"],
        "python_path_id": role["python_path_id"],
        "return_code": -1,
        "status": "NOT_RUN",
        "stderr_sha256": _EMPTY_SHA256,
        "stdout_sha256": _EMPTY_SHA256,
    }:
        raise ServerRuntimeAttestationError(
            "software fixture import probe is not frozen"
        )
    if receipt["durability"] != {
        "method": "WRITE_FSYNC_CLOSE_REOPEN_BYTE_COMPARE",
        "status": "NOT_RUN",
    }:
        raise ServerRuntimeAttestationError("software fixture durability is not frozen")
    fixture_safety = _keys(
        receipt["traffic_safety"],
        {
            "netconvert_schema_probe_only",
            "simulation_step_called",
            "sumo_traffic_process_started",
            "traci_imported_in_collector_process",
        },
        "traffic_safety",
    )
    if any(value is not False for value in fixture_safety.values()):
        raise ServerRuntimeAttestationError("software fixture traffic status is wrong")
    gates = _gate_results(receipt["gate_results"], ("NOT_RUN",) * 4)
    return gates, (), ()


def _file_record(
    value: object,
    name: str,
    *,
    allow_virtual: bool = False,
) -> dict[str, Any]:
    expected = {
        "byte_count",
        "final_byte_count",
        "final_sha256",
        "logical_path",
        "realpath",
        "resolution_kind",
        "sha256",
        "soname",
    }
    record = _keys(value, expected, name)
    kind = record["resolution_kind"]
    soname = _string(record["soname"], f"{name}.soname")
    if kind == "VIRTUAL":
        byte_count = _integer(record["byte_count"], f"{name}.byte_count", 0)
        final_byte_count = _integer(
            record["final_byte_count"], f"{name}.final_byte_count", 0
        )
        if (
            not allow_virtual
            or not soname.startswith(("linux-vdso.", "linux-gate."))
            or record["logical_path"] != ""
            or record["realpath"] != ""
            or byte_count != 0
            or final_byte_count != 0
            or record["sha256"] != ""
            or record["final_sha256"] != ""
        ):
            raise ServerRuntimeAttestationError("invalid virtual dependency")
    elif kind == "FILE":
        _posix_path(record["logical_path"], f"{name}.logical_path")
        _posix_path(record["realpath"], f"{name}.realpath")
        byte_count = _integer(
            record["byte_count"], f"{name}.byte_count", 1
        )
        final_byte_count = _integer(
            record["final_byte_count"], f"{name}.final_byte_count", 1
        )
        sha256 = _digest(record["sha256"], f"{name}.sha256")
        final_sha256 = _digest(
            record["final_sha256"], f"{name}.final_sha256"
        )
        if final_byte_count != byte_count or final_sha256 != sha256:
            raise ServerRuntimeAttestationError(
                f"{name} final rehash does not match initial identity"
            )
    else:
        raise ServerRuntimeAttestationError("unknown dependency resolution kind")
    return record

def _validate_empty_subprocess_stderr(record: dict[str, Any]) -> None:
    for field in ("version_stderr_sha256", "ldd_stderr_sha256"):
        digest = _digest(record[field], field)
        if digest != _EMPTY_SHA256:
            raise ServerRuntimeAttestationError(
                "version/ldd warning or error stream is non-empty"
            )

def _validate_final_tree_observation(
    record: dict[str, Any],
    expected: dict[str, Any],
) -> None:
    required = {
        "file_count",
        "final_file_count",
        "final_realpath",
        "final_total_bytes",
        "final_tree_sha256",
        "include_suffixes",
        "realpath",
        "total_bytes",
        "tree_sha256",
    }
    if not required.issubset(record):
        raise ServerRuntimeAttestationError(
            "final tree observation fields are incomplete"
        )
    initial_realpath = _posix_path(record["realpath"], "tree realpath")
    final_realpath = _posix_path(
        record["final_realpath"], "tree final realpath"
    )
    if (
        record["include_suffixes"] != expected["include_suffixes"]
        or record["file_count"] != expected["file_count"]
        or record["total_bytes"] != expected["total_bytes"]
        or record["tree_sha256"] != expected["tree_sha256"]
        or final_realpath != initial_realpath
        or record["final_file_count"] != expected["file_count"]
        or record["final_total_bytes"] != expected["total_bytes"]
        or record["final_tree_sha256"] != expected["tree_sha256"]
    ):
        raise ServerRuntimeAttestationError(
            "initial/final tree summary differs from lock"
        )

def _validate_actual(
    receipt: dict[str, Any],
    lock: dict[str, Any],
    role: dict[str, Any],
) -> tuple[
    tuple[tuple[str, str], ...],
    tuple[tuple[str, str, int], ...],
    tuple[tuple[str, str, int, int], ...],
]:
    _timestamp(receipt["captured_at_utc"])
    _integer(receipt["capture_sequence"], "capture_sequence", 1)
    process = _keys(
        receipt["capture_process"],
        {
            "executable_byte_count",
            "executable_logical_path",
            "executable_realpath",
            "executable_sha256",
            "pid",
            "ppid",
            "process_start_ticks",
        },
        "capture_process",
    )
    _integer(process["pid"], "capture_process.pid", 1)
    _integer(process["ppid"], "capture_process.ppid", 0)
    _integer(process["process_start_ticks"], "process_start_ticks", 1)
    _posix_path(process["executable_logical_path"], "capture executable logical")
    process_real = _posix_path(
        process["executable_realpath"], "capture executable realpath"
    )
    _integer(process["executable_byte_count"], "capture executable bytes", 1)
    process_sha = _digest(
        process["executable_sha256"], "capture executable SHA-256"
    )

    platform_record = _keys(
        receipt["platform"],
        {
            "kernel_family",
            "kernel_release",
            "machine_architecture",
            "python_semver",
            "python_version_first_line",
        },
        "platform",
    )
    if (
        platform_record["kernel_family"]
        != role["operating_system"]["kernel_family"]
        or platform_record["machine_architecture"]
        != role["operating_system"]["machine_architecture"]
        or platform_record["python_semver"] != role["python_semver"]
        or platform_record["python_version_first_line"]
        != f"Python {role['python_semver']}"
    ):
        raise ServerRuntimeAttestationError("platform does not match frozen role")
    _string(platform_record["kernel_release"], "kernel_release")

    tool_values = receipt["tool_evidence"]
    if type(tool_values) is not list or len(tool_values) != 1:
        raise ServerRuntimeAttestationError(
            "exactly one ldd measurement-tool record is required"
        )
    ldd_tool = _keys(
        tool_values[0],
        {
            "byte_count",
            "final_byte_count",
            "final_sha256",
            "logical_path",
            "observation_count",
            "realpath",
            "sha256",
            "tool_id",
        },
        "tool_evidence[0]",
    )
    tool_bytes = _integer(
        ldd_tool["byte_count"], "ldd tool byte_count", 1
    )
    final_tool_bytes = _integer(
        ldd_tool["final_byte_count"], "ldd tool final_byte_count", 1
    )
    tool_sha256 = _digest(ldd_tool["sha256"], "ldd tool SHA-256")
    final_tool_sha256 = _digest(
        ldd_tool["final_sha256"], "ldd tool final SHA-256"
    )
    observation_count = _integer(
        ldd_tool["observation_count"], "ldd tool observation_count", 1
    )
    if (
        ldd_tool["tool_id"] != LDD_TOOL_ID
        or ldd_tool["logical_path"] != LDD_LOGICAL_PATH
        or _posix_path(ldd_tool["realpath"], "ldd tool realpath") == ""
        or observation_count != LDD_FINAL_OBSERVATION_COUNT
        or final_tool_bytes != tool_bytes
        or final_tool_sha256 != tool_sha256
    ):
        raise ServerRuntimeAttestationError(
            "ldd measurement-tool identity or checkpoints are incomplete"
        )

    path_specs = {item["path_id"]: item for item in lock["path_records"]}
    artifact_specs = {
        item["artifact_id"]: item for item in lock["artifact_records"]
    }
    tree_specs = {
        item["tree_summary_id"]: item for item in lock["tree_summary_records"]
    }

    artifact_values = receipt["artifact_evidence"]
    if type(artifact_values) is not list or len(artifact_values) != 4:
        raise ServerRuntimeAttestationError("four executable records required")
    selected_artifacts: list[tuple[str, str, int]] = []
    artifacts_by_component: dict[str, dict[str, Any]] = {}
    for index, (component_id, role_key) in enumerate(_COMPONENT_ROLE_KEYS):
        record = _keys(
            artifact_values[index],
            {
                "byte_count",
                "component_id",
                "contract_logical_path",
                "elf_interpreter",
                "elf_parser_algorithm",
                "elf_parser_status",
                "final_byte_count",
                "final_sha256",
                "ldd_complete",
                "ldd_dependencies",
                "ldd_exit_code",
                "ldd_stderr_sha256",
                "logical_path",
                "path_id",
                "realpath",
                "sha256",
                "version_first_line",
                "version_return_code",
                "version_stderr_sha256",
                "version_stdout_sha256",
            },
            f"artifact_evidence[{index}]",
        )
        path_id = role[role_key]
        path_spec = path_specs[path_id]
        artifact_spec = artifact_specs[path_spec["target_id"]]
        if (
            record["component_id"] != component_id
            or record["path_id"] != path_id
            or record["contract_logical_path"] != path_spec["logical_path"]
            or record["sha256"] != artifact_spec["sha256"]
        ):
            raise ServerRuntimeAttestationError("artifact does not match lock")
        _posix_path(record["logical_path"], "artifact logical path")
        realpath = _posix_path(record["realpath"], "artifact realpath")
        byte_count = _integer(record["byte_count"], "artifact bytes", 1)
        final_byte_count = _integer(
            record["final_byte_count"], "artifact final bytes", 1
        )
        final_sha256 = _digest(
            record["final_sha256"], "artifact final SHA-256"
        )
        if (
            final_byte_count != byte_count
            or final_sha256 != record["sha256"]
        ):
            raise ServerRuntimeAttestationError(
                "artifact final rehash does not match initial identity"
            )
        if (
            _integer(
                record["version_return_code"], "version return code", 0
            )
            != 0
        ):
            raise ServerRuntimeAttestationError("version readback did not complete")
        _digest(record["version_stdout_sha256"], "version stdout SHA-256")
        version_line = _string(record["version_first_line"], "version first line")
        if component_id == "SUMO":
            if version_line != role["sumo_version_first_line"]:
                raise ServerRuntimeAttestationError("SUMO version line mismatch")
        elif component_id == "PYTHON":
            if version_line != f"Python {role['python_semver']}":
                raise ServerRuntimeAttestationError("Python version line mismatch")
        elif (
            component_id.casefold() not in version_line.casefold()
            or role["sumo_semver"] not in version_line
        ):
            raise ServerRuntimeAttestationError("tool version line mismatch")
        ldd_exit_code = _integer(record["ldd_exit_code"], "ldd exit code", 0)
        if (
            record["elf_parser_algorithm"] != ELF_PARSER_ALGORITHM
            or record["elf_parser_status"] != "PASS"
            or ldd_exit_code != 0
            or record["ldd_complete"] is not True
        ):
            raise ServerRuntimeAttestationError(
                "ELF parser or dependency closure did not complete"
            )
        _validate_empty_subprocess_stderr(record)
        interpreter = _file_record(
            record["elf_interpreter"], "elf_interpreter"
        )
        dependencies = record["ldd_dependencies"]
        if (
            type(dependencies) is not list
            or not dependencies
            or len(dependencies) > MAX_DEPENDENCIES_PER_ARTIFACT
        ):
            raise ServerRuntimeAttestationError("dependency closure size invalid")
        parsed_dependencies = [
            _file_record(item, f"dependency[{item_index}]", allow_virtual=True)
            for item_index, item in enumerate(dependencies)
        ]
        order = [
            (
                item["soname"].encode("utf-8"),
                item["realpath"].encode("utf-8"),
            )
            for item in parsed_dependencies
        ]
        if order != sorted(order) or len(
            {item["soname"] for item in parsed_dependencies}
        ) != len(parsed_dependencies):
            raise ServerRuntimeAttestationError("dependencies not uniquely sorted")
        if not any(
            item["resolution_kind"] == "FILE"
            and item["realpath"] == interpreter["realpath"]
            for item in parsed_dependencies
        ):
            raise ServerRuntimeAttestationError(
                "ELF interpreter absent from ldd closure"
            )
        if component_id == "PYTHON":
            if realpath != process_real or record["sha256"] != process_sha:
                raise ServerRuntimeAttestationError(
                    "collector Python is not role Python"
                )
            if byte_count != process["executable_byte_count"]:
                raise ServerRuntimeAttestationError(
                    "collector Python byte count differs"
                )
        if path_spec["target_id"] in _SELECTED_ARTIFACT_IDS:
            selected_artifacts.append(
                (path_spec["target_id"], record["sha256"], byte_count)
            )
        artifacts_by_component[component_id] = record

    tree_values = receipt["tree_evidence"]
    if type(tree_values) is not list or len(tree_values) != 4:
        raise ServerRuntimeAttestationError("four frozen tree records required")
    selected_trees: list[tuple[str, str, int, int]] = []
    trees_by_kind: dict[str, dict[str, Any]] = {}
    for index, (tree_kind, role_key) in enumerate(_TREE_ROLE_KEYS):
        record = _keys(
            tree_values[index],
            {
                "contract_logical_path",
                "file_count",
                "final_file_count",
                "final_realpath",
                "final_total_bytes",
                "final_tree_sha256",
                "include_suffixes",
                "logical_path",
                "path_id",
                "realpath",
                "total_bytes",
                "tree_kind",
                "tree_sha256",
                "tree_summary_id",
            },
            f"tree_evidence[{index}]",
        )
        path_id = role[role_key]
        path_spec = path_specs[path_id]
        expected = tree_specs[path_spec["target_id"]]
        if (
            record["tree_kind"] != tree_kind
            or record["path_id"] != path_id
            or record["tree_summary_id"] != path_spec["target_id"]
            or record["contract_logical_path"] != path_spec["logical_path"]
        ):
            raise ServerRuntimeAttestationError("tree path binding mismatch")
        _posix_path(record["logical_path"], "tree logical path")
        _validate_final_tree_observation(record, expected)
        if record["tree_summary_id"] in _SELECTED_TREE_IDS:
            selected_trees.append(
                (
                    record["tree_summary_id"],
                    record["tree_sha256"],
                    record["file_count"],
                    record["total_bytes"],
                )
            )
        trees_by_kind[tree_kind] = record

    import_probe = _keys(
        receipt["import_probe"],
        {
            "argv_flags",
            "python_path_id",
            "return_code",
            "status",
            "stderr_sha256",
            "stdout_sha256",
        },
        "import_probe",
    )
    import_return_code = _integer(
        import_probe["return_code"], "import_probe.return_code", 0
    )
    if (
        import_probe["argv_flags"] != ["-B", "-S"]
        or import_probe["python_path_id"] != role["python_path_id"]
        or import_return_code != 0
        or import_probe["status"] != "PASS"
        or import_probe["stderr_sha256"] != _EMPTY_SHA256
    ):
        raise ServerRuntimeAttestationError(
            "Python import-origin probe did not complete cleanly"
        )
    _digest(import_probe["stdout_sha256"], "import probe stdout SHA-256")
    imports = receipt["import_evidence"]
    if type(imports) is not list or len(imports) != 2:
        raise ServerRuntimeAttestationError("traci and sumolib origins required")
    for index, (module, tree_kind) in enumerate(
        (("traci", "TRACI_PYTHON_SOURCE"), ("sumolib", "SUMOLIB_PYTHON_SOURCE"))
    ):
        record = _keys(
            imports[index],
            {
                "final_origin_byte_count",
                "final_origin_realpath",
                "final_origin_sha256",
                "module",
                "origin_byte_count",
                "origin_logical_path",
                "origin_realpath",
                "origin_sha256",
                "relative_path",
                "tree_summary_id",
            },
            f"import_evidence[{index}]",
        )
        tree = trees_by_kind[tree_kind]
        if (
            record["module"] != module
            or record["tree_summary_id"] != tree["tree_summary_id"]
        ):
            raise ServerRuntimeAttestationError("import module/tree binding mismatch")
        _posix_path(record["origin_logical_path"], "import logical origin")
        origin = _posix_path(record["origin_realpath"], "import real origin")
        final_origin = _posix_path(
            record["final_origin_realpath"], "import final real origin"
        )
        relative = _string(record["relative_path"], "import relative path")
        if (
            relative.startswith("/")
            or "\\" in relative
            or any(
                part in (".", "..")
                for part in PurePosixPath(relative).parts
            )
            or not origin.startswith(
                tree["final_realpath"].rstrip("/") + "/"
            )
        ):
            raise ServerRuntimeAttestationError(
                "import origin is outside frozen tree"
            )
        expected_origin = (
            tree["final_realpath"].rstrip("/") + "/" + relative
        )
        if origin != expected_origin or final_origin != expected_origin:
            raise ServerRuntimeAttestationError(
                "initial/final import relative path is inconsistent"
            )
        origin_bytes = _integer(
            record["origin_byte_count"], "import origin bytes", 1
        )
        final_origin_bytes = _integer(
            record["final_origin_byte_count"],
            "import final origin bytes",
            1,
        )
        origin_sha256 = _digest(
            record["origin_sha256"], "import origin SHA-256"
        )
        final_origin_sha256 = _digest(
            record["final_origin_sha256"],
            "import final origin SHA-256",
        )
        if (
            final_origin_bytes != origin_bytes
            or final_origin_sha256 != origin_sha256
        ):
            raise ServerRuntimeAttestationError(
                "final import origin differs from initial identity"
            )

    environment = _keys(
        receipt["environment"],
        {
            "ld_library_path_raw",
            "ld_preload_raw",
            "path_raw",
            "pythonpath_entries",
            "pythonpath_raw",
            "sumo_home_logical_path",
            "sumo_home_raw",
            "sumo_home_realpath",
            "tools_prepend_realpath",
        },
        "environment",
    )
    sumo_home = _posix_path(
        environment["sumo_home_logical_path"], "SUMO_HOME logical path"
    )
    sumo_home_raw = _posix_path(
        environment["sumo_home_raw"], "SUMO_HOME raw value"
    )
    sumo_home_real = _posix_path(
        environment["sumo_home_realpath"], "SUMO_HOME realpath"
    )
    if str(PurePosixPath(sumo_home_raw)) != sumo_home:
        raise ServerRuntimeAttestationError("SUMO_HOME raw/logical mismatch")
    entries = environment["pythonpath_entries"]
    if type(entries) is not list or not entries:
        raise ServerRuntimeAttestationError("PYTHONPATH entries missing")
    for index, entry in enumerate(entries):
        _posix_path(entry, f"PYTHONPATH entry {index}")
    tools_real = _posix_path(
        environment["tools_prepend_realpath"], "tools prepend realpath"
    )
    pythonpath_raw = _string(
        environment["pythonpath_raw"], "PYTHONPATH raw value"
    )
    if entries != pythonpath_raw.split(":"):
        raise ServerRuntimeAttestationError(
            "PYTHONPATH raw/entry sequence mismatch"
        )
    expected_tools_logical = sumo_home.rstrip("/") + "/tools"
    if str(PurePosixPath(entries[0])) != expected_tools_logical:
        raise ServerRuntimeAttestationError(
            "SUMO tools are not first in PYTHONPATH"
        )
    traci_tools_real = str(
        PurePosixPath(
            trees_by_kind["TRACI_PYTHON_SOURCE"]["realpath"]
        ).parent
    )
    sumolib_tools_real = str(
        PurePosixPath(
            trees_by_kind["SUMOLIB_PYTHON_SOURCE"]["realpath"]
        ).parent
    )
    if tools_real != traci_tools_real or tools_real != sumolib_tools_real:
        raise ServerRuntimeAttestationError(
            "tools tree does not parent both Python packages"
        )
    if (
        str(
            PurePosixPath(
                trees_by_kind["SUMO_XML_SCHEMA"]["realpath"]
            ).parent.parent
        )
        != sumo_home_real
    ):
        raise ServerRuntimeAttestationError(
            "XSD tree does not resolve under SUMO_HOME"
        )
    if (
        str(
            PurePosixPath(
                trees_by_kind["SUMO_TYPEMAP"]["realpath"]
            ).parent.parent
        )
        != sumo_home_real
    ):
        raise ServerRuntimeAttestationError(
            "typemap tree does not resolve under SUMO_HOME"
        )
    if role["role_class"] != "COMPATIBILITY":
        prefix = sumo_home.rstrip("/") + "/"
        if any(
            not artifacts_by_component[component]["logical_path"].startswith(
                prefix
            )
            for component in ("SUMO", "NETCONVERT", "DUAROUTER")
        ):
            raise ServerRuntimeAttestationError(
                "isolated SUMO tools are outside SUMO_HOME"
            )
    path_raw = _string(environment["path_raw"], "PATH raw value")
    ld_library_path_raw = _string(
        environment["ld_library_path_raw"],
        "LD_LIBRARY_PATH raw value",
        empty=True,
    )
    ld_preload_raw = _string(
        environment["ld_preload_raw"],
        "LD_PRELOAD raw value",
        empty=True,
    )
    if (
        path_raw != CLEAN_PATH
        or ld_library_path_raw != ""
        or ld_preload_raw != ""
    ):
        raise ServerRuntimeAttestationError(
            "formal capture environment is not clean and frozen"
        )
    environment_bytes = sum(
        len(_string(environment[name], name, empty=True).encode("utf-8"))
        for name in (
            "ld_library_path_raw",
            "ld_preload_raw",
            "path_raw",
            "pythonpath_raw",
        )
    )
    if environment_bytes > MAX_ENVIRONMENT_BYTES:
        raise ServerRuntimeAttestationError("environment exceeds byte limit")

    probe = _keys(
        receipt["schema_probe"],
        {
            "edges_final_byte_count",
            "edges_final_sha256",
            "edges_initial_byte_count",
            "edges_initial_sha256",
            "edges_plain_xml_sha256",
            "netconvert_path_id",
            "network_output_byte_count",
            "network_output_sha256",
            "network_root_tag",
            "nodes_final_byte_count",
            "nodes_final_sha256",
            "nodes_initial_byte_count",
            "nodes_initial_sha256",
            "nodes_plain_xml_sha256",
            "probe_profile_id",
            "return_code",
            "schema_resolution_policy",
            "status",
            "stderr_byte_count",
            "stderr_sha256",
            "stdout_byte_count",
            "stdout_sha256",
            "warnings_suppressed",
            "xml_validation_mode",
        },
        "schema_probe",
    )
    for name in (
        "edges_final_byte_count",
        "edges_initial_byte_count",
        "network_output_byte_count",
        "nodes_final_byte_count",
        "nodes_initial_byte_count",
        "stderr_byte_count",
        "stdout_byte_count",
    ):
        _integer(probe[name], f"schema_probe.{name}", 0)
    _integer(probe["return_code"], "schema_probe.return_code", -1)
    if (
        probe["nodes_plain_xml_sha256"] != TOY_NODES_SHA256
        or probe["edges_plain_xml_sha256"] != TOY_EDGES_SHA256
        or probe["netconvert_path_id"] != role["netconvert_path_id"]
        or probe["probe_profile_id"] != _SCHEMA_PROBE_PROFILE_ID
        or probe["schema_resolution_policy"] != _SCHEMA_RESOLUTION_POLICY
        or probe["warnings_suppressed"] is not False
        or probe["xml_validation_mode"] != "local"
    ):
        raise ServerRuntimeAttestationError("schema probe is not frozen")
    probe_status = probe["status"]
    if probe_status == "PASS":
        if (
            probe["return_code"] != 0
            or probe["nodes_initial_byte_count"] != len(_TOY_NODES)
            or probe["nodes_final_byte_count"] != len(_TOY_NODES)
            or probe["nodes_initial_sha256"] != TOY_NODES_SHA256
            or probe["nodes_final_sha256"] != TOY_NODES_SHA256
            or probe["edges_initial_byte_count"] != len(_TOY_EDGES)
            or probe["edges_final_byte_count"] != len(_TOY_EDGES)
            or probe["edges_initial_sha256"] != TOY_EDGES_SHA256
            or probe["edges_final_sha256"] != TOY_EDGES_SHA256
            or probe["network_output_byte_count"] <= 0
            or probe["network_output_byte_count"] > MAX_SCHEMA_OUTPUT_BYTES
            or probe["network_root_tag"] != "net"
            or probe["stderr_byte_count"] != 0
            or probe["stderr_sha256"] != _EMPTY_SHA256
            or probe["stdout_byte_count"] != len(b"Success.\n")
            or probe["stdout_sha256"]
            != _NETCONVERT_SUCCESS_STDOUT_SHA256
        ):
            raise ServerRuntimeAttestationError(
                "schema probe PASS is incomplete"
            )
        for name in (
            "network_output_sha256",
            "stderr_sha256",
            "stdout_sha256",
        ):
            _digest(probe[name], f"schema_probe.{name}")
        gate4 = "PASS"
    elif probe_status == "NOT_RUN":
        if (
            probe["return_code"] != -1
            or probe["nodes_initial_byte_count"] != 0
            or probe["nodes_final_byte_count"] != 0
            or probe["nodes_initial_sha256"] != _EMPTY_SHA256
            or probe["nodes_final_sha256"] != _EMPTY_SHA256
            or probe["edges_initial_byte_count"] != 0
            or probe["edges_final_byte_count"] != 0
            or probe["edges_initial_sha256"] != _EMPTY_SHA256
            or probe["edges_final_sha256"] != _EMPTY_SHA256
            or probe["network_output_byte_count"] != 0
            or probe["network_output_sha256"] != _EMPTY_SHA256
            or probe["network_root_tag"] != ""
            or probe["stderr_byte_count"] != 0
            or probe["stderr_sha256"] != _EMPTY_SHA256
            or probe["stdout_byte_count"] != 0
            or probe["stdout_sha256"] != _EMPTY_SHA256
        ):
            raise ServerRuntimeAttestationError(
                "NOT_RUN probe carries results"
            )
        gate4 = "NOT_RUN"
    else:
        raise ServerRuntimeAttestationError(
            "schema probe status is invalid"
        )

    traffic_safety = _keys(
        receipt["traffic_safety"],
        {
            "netconvert_schema_probe_only",
            "simulation_step_called",
            "sumo_traffic_process_started",
            "traci_imported_in_collector_process",
        },
        "traffic_safety",
    )
    if (
        traffic_safety["netconvert_schema_probe_only"]
        is not (probe_status == "PASS")
        or traffic_safety["simulation_step_called"] is not False
        or traffic_safety["sumo_traffic_process_started"] is not False
        or traffic_safety["traci_imported_in_collector_process"] is not False
    ):
        raise ServerRuntimeAttestationError(
            "traffic safety record is inconsistent"
        )
    if receipt["durability"] != {
        "method": "WRITE_FSYNC_CLOSE_REOPEN_BYTE_COMPARE",
        "status": "PASS",
    }:
        raise ServerRuntimeAttestationError(
            "durable readback was not reported"
        )
    gates = _gate_results(
        receipt["gate_results"], ("PASS", "PASS", "PASS", gate4)
    )
    return gates, tuple(sorted(selected_artifacts)), tuple(
        sorted(selected_trees)
    )


def verify_server_runtime_attestation_bytes(
    runtime_lock_raw: bytes,
    attestation_raw: bytes,
) -> VerifiedServerRuntimeAttestation:
    """Verify raw lock and raw receipt bytes without granting execution."""

    if (
        type(runtime_lock_raw) is not bytes
        or type(attestation_raw) is not bytes
    ):
        raise TypeError(
            "runtime_lock_raw and attestation_raw must be exact bytes"
        )
    verify_server_runtime_lock_bytes(runtime_lock_raw)
    lock = parse_canonical_runtime_lock_bytes(runtime_lock_raw)
    receipt = parse_canonical_attestation_bytes(attestation_raw)
    expected_top_keys = {
        "artifact_evidence",
        "capture_id",
        "capture_process",
        "capture_sequence",
        "captured_at_utc",
        "domain_scope",
        "durability",
        "environment",
        "evidence_status",
        "gate_results",
        "host_id",
        "import_evidence",
        "import_probe",
        "platform",
        "role_class",
        "role_id",
        "run_id",
        "runtime_lock",
        "schema_probe",
        "schema_version",
        "traffic_safety",
        "tool_evidence",
        "tree_evidence",
    }
    _keys(receipt, expected_top_keys, "receipt")
    if receipt["schema_version"] != ATTESTATION_SCHEMA_VERSION:
        raise ServerRuntimeAttestationError("schema version mismatch")
    if receipt["domain_scope"] != DOMAIN_SCOPE:
        raise ServerRuntimeAttestationError("domain scope mismatch")
    lock_binding = _keys(
        receipt["runtime_lock"],
        {"artifact_byte_count", "artifact_sha256", "payload_sha256"},
        "runtime_lock",
    )
    if lock_binding != {
        "artifact_byte_count": FROZEN_RUNTIME_LOCK_ARTIFACT_BYTE_COUNT,
        "artifact_sha256": FROZEN_RUNTIME_LOCK_ARTIFACT_SHA256,
        "payload_sha256": FROZEN_RUNTIME_LOCK_PAYLOAD_SHA256,
    }:
        raise ServerRuntimeAttestationError(
            "runtime lock binding mismatch"
        )
    role_id = _identifier(receipt["role_id"], "role_id")
    roles = {item["role_id"]: item for item in lock["role_records"]}
    if role_id not in roles:
        raise ServerRuntimeAttestationError("role is not frozen")
    role = roles[role_id]
    if (
        receipt["role_class"] != role["role_class"]
        or receipt["host_id"] != role["host_id"]
    ):
        raise ServerRuntimeAttestationError("role metadata mismatch")
    run_id = _identifier(receipt["run_id"], "run_id")
    capture_id = _identifier(receipt["capture_id"], "capture_id")
    status = receipt["evidence_status"]
    if status == "NOT_RUN_SOFTWARE_FIXTURE":
        gates, artifacts, trees = _validate_not_run(receipt, role)
        server_capture = False
    elif status == "SERVER_CAPTURE":
        gates, artifacts, trees = _validate_actual(
            receipt, lock, role
        )
        server_capture = True
    else:
        raise ServerRuntimeAttestationError(
            "evidence status is invalid"
        )
    artifact_sha = hashlib.sha256(attestation_raw).hexdigest()
    return _issue_attestation(
        artifact_sha256=artifact_sha,
        role_id=role_id,
        run_id=run_id,
        capture_id=capture_id,
        capture_sequence=receipt["capture_sequence"],
        gate_statuses=gates,
        selected_artifacts=artifacts,
        selected_trees=trees,
        server_capture=server_capture,
    )


def aggregate_sv05_selected_identity(
    runtime_lock_raw: bytes,
    reference_attestation_raw: bytes,
    candidate_attestation_raw: bytes,
) -> VerifiedSV05SelectedIdentity:
    """Compare only the frozen selected 1.25 artifacts and source trees."""

    if (
        type(runtime_lock_raw) is not bytes
        or type(reference_attestation_raw) is not bytes
        or type(candidate_attestation_raw) is not bytes
    ):
        raise TypeError("all aggregation inputs must be exact bytes")
    reference = verify_server_runtime_attestation_bytes(
        runtime_lock_raw, reference_attestation_raw
    )
    candidate = verify_server_runtime_attestation_bytes(
        runtime_lock_raw, candidate_attestation_raw
    )
    if (
        reference.role_id != _REFERENCE_ROLE
        or candidate.role_id != _CANDIDATE_ROLE
    ):
        raise ServerRuntimeAttestationError(
            "SV05 roles or order are not frozen"
        )
    required = tuple(
        (gate_id, "PASS") for gate_id, _ in _GATE_PURPOSES
    )
    if (
        not reference.is_server_capture
        or not candidate.is_server_capture
        or reference.gate_statuses != required
        or candidate.gate_statuses != required
    ):
        raise ServerRuntimeAttestationError(
            "SV01-SV04 must PASS before SV05"
        )
    if reference.run_id != candidate.run_id:
        raise ServerRuntimeAttestationError(
            "SV05 receipts bind different runs"
        )
    if reference.capture_id == candidate.capture_id:
        raise ServerRuntimeAttestationError(
            "SV05 capture IDs must be distinct"
        )
    if candidate.capture_sequence <= reference.capture_sequence:
        raise ServerRuntimeAttestationError(
            "SV05 capture sequence is not increasing"
        )
    if reference._selected_artifacts != candidate._selected_artifacts:
        raise ServerRuntimeAttestationError(
            "selected artifact identities differ"
        )
    if reference._selected_trees != candidate._selected_trees:
        raise ServerRuntimeAttestationError(
            "selected tree identities differ"
        )
    if tuple(
        item[0] for item in reference._selected_artifacts
    ) != tuple(sorted(_SELECTED_ARTIFACT_IDS)):
        raise ServerRuntimeAttestationError(
            "selected artifact set is incomplete"
        )
    if tuple(
        item[0] for item in reference._selected_trees
    ) != tuple(sorted(_SELECTED_TREE_IDS)):
        raise ServerRuntimeAttestationError(
            "selected tree set is incomplete"
        )
    return _issue_sv05(reference, candidate)
