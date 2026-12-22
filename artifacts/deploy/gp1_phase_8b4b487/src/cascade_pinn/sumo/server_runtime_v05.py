"""Fail-closed verifier for the T2 v0.5 server runtime lock.

The lock is canonical JSON stored with a ``.yaml`` suffix (JSON is a YAML 1.2
subset). This module does not import SUMO or TraCI, start a process, compile a
network, or advance road-traffic simulation time.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any


__all__ = ("VerifiedServerRuntimeLock", "verify_server_runtime_lock_bytes")

RUNTIME_LOCK_SCHEMA_VERSION = "T2-SUMO-SERVER-RUNTIME-LOCK-v0.1.1"
RUNTIME_LOCK_DOCUMENT_ID = "T2-SUMO-SERVER-RUNTIME-LOCK-2026-08-28"
FROZEN_RUNTIME_LOCK_PAYLOAD_SHA256 = (
    "dfb09040cfc78642faf34c23e17f232ee773ad7f15b5a6ae9691902f665845b4"
)
FROZEN_RUNTIME_LOCK_ARTIFACT_SHA256 = (
    "ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb"
)
FROZEN_RUNTIME_LOCK_ARTIFACT_BYTE_COUNT = 15089
MAX_PARSE_ARTIFACT_BYTES = 65536
MAX_JSON_DEPTH = 32
MAX_JSON_NODES = 10000
MAX_JSON_STRING_UTF8_BYTES = 16384
MAX_TREE_RECORDS = 4096
MAX_TREE_PATH_UTF8_BYTES = 1024
MAX_TREE_FILE_BYTES = (1 << 63) - 1
MAX_TREE_TOTAL_BYTES = 1 << 40
_ROOT = Path(__file__).resolve().parents[3]
FROZEN_RUNTIME_LOCK_PATH = (
    _ROOT / "configs" / "environments" / "t2_sumo_server_runtime_lock_v0.1.yaml"
)

_TOP_KEYS = frozenset(
    {
        "artifact_records",
        "canonicalization",
        "contract_payload_sha256",
        "cross_host_identity_constraints",
        "decision_date",
        "document_id",
        "domain_scope",
        "failure_governance",
        "gate_decision",
        "path_records",
        "research_authorized",
        "role_records",
        "schema_version",
        "server_gate_records",
        "server_only_policy",
        "source_authority",
        "status",
        "tree_summary_algorithm",
        "tree_summary_records",
    }
)
_ARTIFACT_KEYS = frozenset({"artifact_id", "component_kind", "sha256"})
_TREE_KEYS = frozenset(
    {
        "file_count",
        "include_suffixes",
        "total_bytes",
        "tree_kind",
        "tree_sha256",
        "tree_summary_id",
    }
)
_PATH_KEYS = frozenset(
    {"host_id", "logical_path", "path_id", "target_id", "target_kind"}
)
_ROLE_KEYS = frozenset(
    {
        "duarouter_path_id",
        "host_id",
        "import_modules",
        "netconvert_path_id",
        "operating_system",
        "python_path_id",
        "python_semver",
        "pythonpath_tools_prepend_required",
        "read_only_probe_status",
        "research_authorized",
        "role_class",
        "role_id",
        "runtime_gate_status",
        "sumo_home_export_required",
        "sumo_home_path_id",
        "sumo_path_id",
        "sumo_semver",
        "sumo_version_first_line",
        "sumolib_tree_path_id",
        "tools_path_id",
        "traci_tree_path_id",
        "typemap_tree_path_id",
        "xml_schema_resolution",
        "xml_validation_mode",
        "xml_validation_required",
        "xsd_tree_path_id",
    }
)
_ID = re.compile(r"[A-Z0-9][A-Z0-9_.-]{0,127}\Z", flags=re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}\Z", flags=re.ASCII)
_IPV4 = re.compile(r"(?<![0-9])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9])")
_BARE_DOMAIN = re.compile(
    r"(?i)(?<![A-Z0-9_-])(?:[A-Z0-9-]+\.)+"
    r"(?:AI|APP|BIZ|CLOUD|CN|COM|DEV|EDU|GOV|INFO|IO|LOCAL|ME|NET|"
    r"ONLINE|ORG|SITE|TECH|XYZ)(?![A-Z0-9_-])"
)
_IPV6 = re.compile(
    r"(?i)(?<![0-9A-F:])(?:[0-9A-F]{1,4}:){2,7}[0-9A-F]{0,4}"
    r"(?![0-9A-F:])"
)
_HOST_PORT = re.compile(
    r"(?i)(?<![A-Z0-9_-])(?:LOCALHOST|[A-Z0-9-]+(?:\.[A-Z0-9-]+)*):"
    r"[0-9]{1,5}(?![0-9])"
)
_CREDENTIAL_WORD = re.compile(
    r"(?i)(?:ACCESS[_-]?TOKEN|API[_-]?KEY|AUTH[_-]?TOKEN|BEARER[_-]?TOKEN|"
    r"CREDENTIAL|PASSWD|PASSWORD|PRIVATE[_-]?KEY|SECRET|SSH[_-]?KEY)"
)
_FROZEN_REGISTRY_SHA256 = {
    "artifact_records": "854186aa7b746587a86d7a5bfae944d77137653ab98b1a0cf6a88a785f369942",
    "tree_summary_records": "63e0e877262d3899d069c2a74f73c87c912c987f9b53df8c150563d037ee8645",
    "path_records": "43cd686dd4f33b7d95fde45e050ddab318123d33202660eaf1d57c6b32704885",
    "role_records": "3c6c1118ef03ef59ed2cc28d6dc247f6faf58c4909a3330aff5c2d28357f60d4",
    "server_gate_records": "46fdf3b0f8e133c113bf0dc78a7454ca56bbc9998fd04b7621181a0bb3805a15",
    "cross_host_identity_constraints": (
        "ce6c6400e5e6aaf2ba4e0fce78fad931f580ea8241334266fe2649f2c570cbab"
    ),
}

_CANONICALIZATION = {
    "artifact_bom": "FORBIDDEN",
    "artifact_encoding": "UTF-8",
    "artifact_newlines": "LF",
    "artifact_tabs_and_trailing_whitespace": "FORBIDDEN",
    "artifact_terminal_lf_count": 1,
    "non_finite_numbers": "FORBIDDEN",
    "payload_json_key_order": "UTF-8_codepoint_ascending",
    "payload_json_separators": [",", ":"],
    "payload_json_terminal_lf_count": 1,
    "payload_preimage": (
        "canonical_JSON_of_full_document_except_contract_payload_sha256"
    ),
    "unicode_normalization": "NFC",
}
_SOURCE_AUTHORITY = {
    "audit_records": [
        {
            "audit_document": (
                "docs/audits/t2_remote_environment_probe_2026-08-27.md"
            ),
            "evidence_class": (
                "SERVER_RUNTIME_IDENTITY_DIAGNOSTIC_NOT_EXECUTION_GATE"
            ),
            "observation_scope": [
                "OS_AND_ARCH_READBACK",
                "VERSION_READBACK",
                "PYTHON_IMPORT_READBACK",
                "FILE_AND_TREE_SHA256",
            ],
        },
        {
            "audit_document": (
                "docs/audits/"
                "t2_runtime_schema_probe_diagnosis_2026-08-28.md"
            ),
            "evidence_class": "SERVER_SCHEMA_DIAGNOSTIC_NOT_EXECUTION_GATE",
            "observation_scope": ["NETCONVERT_LOCAL_SCHEMA_DIAGNOSTIC"],
        },
    ],
    "netconvert_compile_executed_for_this_lock": True,
    "probe_operations_allowed": [
        "OS_AND_ARCH_READBACK",
        "VERSION_READBACK",
        "PYTHON_IMPORT_READBACK",
        "FILE_AND_TREE_SHA256",
        "NETCONVERT_LOCAL_SCHEMA_DIAGNOSTIC",
    ],
    "sumo_process_started_for_traffic": False,
    "traffic_time_advanced": False,
}
_SERVER_ONLY_POLICY = {
    "local_allowed_operations": [
        "PURE_VALIDATOR_TESTS",
        "XML_PARSE_WITHOUT_TRAFFIC_STEP",
    ],
    "local_simulation_step_calls": "FORBIDDEN",
    "local_sumo_traffic_runs": "FORBIDDEN",
    "owner_constraint": "all_road_traffic_experiments_execute_on_servers_only",
    "server_only_operations": [
        "SV_MICRO_GATES",
        "DB_SV_MICRO_GATES",
        "SMOKE_RUNS",
        "CAMPAIGN_RUNS",
    ],
}
_TREE_ALGORITHM = {
    "aggregate_preimage": "concatenated_records",
    "algorithm_id": "T2-SOURCE-TREE-RECORDS-SHA256-v1",
    "digest": "SHA-256",
    "directory_symlink_traversal": "FORBIDDEN",
    "file_order": "relative_POSIX_path_UTF-8_byte_ascending",
    "file_symlinks": "FORBIDDEN",
    "python_cache_directories": "EXCLUDED",
    "record_preimage": (
        "relative_path_UTF8+NUL+size_base10+NUL+file_sha256_lowerhex+LF"
    ),
    "traversal": "recursive_regular_files_only",
}
_FAILURE_GOVERNANCE = {
    "any_mismatch": "CURRENT_RUN_AND_BATCH_HARD_FAILURE",
    "caller_supplied_contract_path": "FORBIDDEN",
    "caller_supplied_contract_sha256": "FORBIDDEN",
    "current_launch_status": "NOT_IMPLEMENTED_FAIL_CLOSED",
    "first_traffic_step_before_all_required_gates": "FORBIDDEN",
    "missing_or_pass_gate_before_server_attestation": "HARD_FAILURE",
    "rewritten_pass_or_authorization": "FORBIDDEN",
}
_ARTIFACT_HASHES = {
    "SUMO_125_SUMO_ELF": "19a464e239897f301436ede0a8a26ce5b84b6445d1fefb416625cf2f7d3adb85",
    "SUMO_125_NETCONVERT_ELF": "a2a34bf584871b2128424130f14aa466b251cd6bd6e7efaeed44cd75e5358fa9",
    "SUMO_125_DUAROUTER_ELF": "6159b1b9cc5333e362ea01b9b3d79c4d6f32a88ac9d4b720f55adffcdaafa7ec",
    "GPU1_PYTHON_31115_ELF": "0f91f9ae89204650b07481f2523e37924c787ac6c0ba91d404839c9639863ed9",
    "GPU2_PYTHON_3123_ELF": "1643dacd9feaedc58f3cc581e4d22577dfe25c09b10282936186ccf0f2e61118",
    "SUMO_118_SUMO_ELF": "362ee67a1132841c70e5aa3153907af3e6f55b392917a8e33312df79a8f1000b",
    "SUMO_118_NETCONVERT_ELF": "9ec5ab72d4e4a4c5d1447423d83a29bbbeb7e7191b3937ce6ea0b2aa340f1796",
    "SUMO_118_DUAROUTER_ELF": "10d7b80152a749b44d3e041368b726b22aa0e84ec3743d0c85f272f10298989d",
}
_TREE_SUMMARIES = {
    "SUMO_125_TRACI_PY_TREE": (
        35, 355803, "a4b29f305a5cf1b4ec10a2d859b22f04327d6ed279cad2fecd37c6a663e607c2"
    ),
    "SUMO_125_SUMOLIB_PY_TREE": (
        76, 571109, "6415e6f680fdc5c193090f709b388371f86c34fb82f5b8a8a8227beeae96b199"
    ),
    "SUMO_125_XSD_TREE": (
        75, 504270, "3158becb18e06938ea982dffe04636f09e2f743ea4816d283c8aa4c4f442e061"
    ),
    "SUMO_125_TYPEMAP_TREE": (
        18, 32394, "56a19ec5c4012e9e3e848f155bffb62487942acfd2eeab2fd47b368ab2b2818e"
    ),
    "SUMO_118_TRACI_PY_TREE": (
        35, 341269, "b36508bce74b22690d051c16dbb662134b0e826f662ce4c38c2465f28ed33ad9"
    ),
    "SUMO_118_SUMOLIB_PY_TREE": (
        76, 551010, "a6556342ca5e9c87eb16b414a1a0e3c6565d41981ab04cee9c981e5208614db1"
    ),
    "SUMO_118_XSD_TREE": (
        59, 442687, "c41308ea0b7cb8c611cbc4cbf862ab9719cb8fe15d46e8e2d0be88dffea5e26b"
    ),
    "SUMO_118_TYPEMAP_TREE": (
        18, 26488, "1a2c6abe02d2fb65a9c1f53320ce4eb5eba5ccc80bf5850e13e5b8cd5ddd2bd3"
    ),
}
_ROLE_CORES = {
    "GPU1_ISOLATED_SUMO_1_25_REFERENCE": (
        "GPU1", "REFERENCE", "1.25.0", "Eclipse SUMO sumo 1.25.0", "3.11.15"
    ),
    "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY": (
        "GPU2", "COMPATIBILITY", "1.18.0",
        "Eclipse SUMO sumo Version 1.18.0", "3.12.3"
    ),
    "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE": (
        "GPU2", "CROSS_HOST_CANDIDATE", "1.25.0",
        "Eclipse SUMO sumo 1.25.0", "3.12.3"
    ),
}
_GATES = (
    ("T2-RUNTIME-SV01", "VERSION_OS_ARCH_LOGICAL_AND_REALPATH_READBACK"),
    ("T2-RUNTIME-SV02", "ELF_BINARY_DYNAMIC_LOADER_AND_DEPENDENCY_HASH_READBACK"),
    ("T2-RUNTIME-SV03", "PYTHON_TRACI_SUMOLIB_TREE_AND_IMPORT_READBACK"),
    ("T2-RUNTIME-SV04", "SUMO_HOME_ENVIRONMENT_AND_SCHEMA_RESOLUTION_READBACK"),
    ("T2-RUNTIME-SV05", "CROSS_HOST_SELECTED_ARTIFACT_AND_TREE_IDENTITY"),
)


class ServerRuntimeLockError(ValueError):
    """Runtime lock bytes or semantics are incomplete, forged, or unsafe."""


@dataclass(frozen=True, slots=True)
class ServerRuntimeLockPayloadAudit:
    """Semantic audit result; it is deliberately not a frozen trust token."""

    payload_sha256: str
    role_ids: tuple[str, ...]
    gate_ids: tuple[str, ...]


class VerifiedServerRuntimeLock:
    """Immutable verifier receipt; never a launch-authorization capability."""

    __slots__ = ("_artifact_sha256", "_payload_sha256", "_role_ids", "_gate_ids")

    def __new__(cls, *_args: object, **_kwargs: object) -> "VerifiedServerRuntimeLock":
        raise TypeError("VerifiedServerRuntimeLock is verifier-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("VerifiedServerRuntimeLock is immutable")

    def __copy__(self) -> "VerifiedServerRuntimeLock":
        raise TypeError("VerifiedServerRuntimeLock cannot be copied")

    def __deepcopy__(self, _memo: object) -> "VerifiedServerRuntimeLock":
        raise TypeError("VerifiedServerRuntimeLock cannot be deep-copied")

    def __reduce__(self) -> object:
        raise TypeError("VerifiedServerRuntimeLock cannot be serialized")

    def __reduce_ex__(self, _protocol: int) -> object:
        raise TypeError("VerifiedServerRuntimeLock cannot be serialized")

    @property
    def artifact_sha256(self) -> str:
        return self._artifact_sha256

    @property
    def payload_sha256(self) -> str:
        return self._payload_sha256

    @property
    def role_ids(self) -> tuple[str, ...]:
        return self._role_ids

    @property
    def gate_ids(self) -> tuple[str, ...]:
        return self._gate_ids

    @property
    def research_authorized(self) -> bool:
        return False

    @property
    def gate_decision(self) -> str:
        return "HOLD"

    @property
    def is_authorization_capability(self) -> bool:
        return False


def _issue_verified_runtime_lock(
    artifact_sha256: str,
    audit: ServerRuntimeLockPayloadAudit,
) -> VerifiedServerRuntimeLock:
    receipt = object.__new__(VerifiedServerRuntimeLock)
    object.__setattr__(receipt, "_artifact_sha256", artifact_sha256)
    object.__setattr__(receipt, "_payload_sha256", audit.payload_sha256)
    object.__setattr__(receipt, "_role_ids", audit.role_ids)
    object.__setattr__(receipt, "_gate_ids", audit.gate_ids)
    return receipt

def _check_json_tree(
    value: object,
    *,
    name: str = "payload",
    depth: int = 0,
    budget: list[int] | None = None,
) -> None:
    if budget is None:
        budget = [0]
    if depth > MAX_JSON_DEPTH:
        raise ServerRuntimeLockError("JSON nesting depth exceeds the frozen limit")
    budget[0] += 1
    if budget[0] > MAX_JSON_NODES:
        raise ServerRuntimeLockError("JSON node count exceeds the frozen limit")
    if value is None or type(value) is bool:
        return
    if type(value) is int:
        if abs(value) > MAX_TREE_FILE_BYTES:
            raise ServerRuntimeLockError(f"{name} integer exceeds the frozen limit")
        return
    if type(value) is str:
        try:
            encoded = value.encode("utf-8", errors="strict")
            normalized = unicodedata.normalize("NFC", value)
        except UnicodeError as error:
            raise ServerRuntimeLockError(f"{name} is not a Unicode scalar string") from error
        if len(encoded) > MAX_JSON_STRING_UTF8_BYTES:
            raise ServerRuntimeLockError(f"{name} exceeds the string-byte limit")
        if normalized != value:
            raise ServerRuntimeLockError(f"{name} is not NFC")
        if any(unicodedata.category(character) == "Cc" for character in value):
            raise ServerRuntimeLockError(f"{name} contains a control character")
        if (
            "@" in value
            or "://" in value
            or "::" in value
            or _IPV4.search(value)
            or _IPV6.search(value)
            or _BARE_DOMAIN.search(value)
            or _HOST_PORT.search(value)
            or _CREDENTIAL_WORD.search(value)
        ):
            raise ServerRuntimeLockError(f"{name} contains endpoint/credential-like data")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _check_json_tree(
                item,
                name=f"{name}[{index}]",
                depth=depth + 1,
                budget=budget,
            )
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ServerRuntimeLockError(f"{name} has a non-string key")
            _check_json_tree(
                key,
                name=f"{name}.key",
                depth=depth + 1,
                budget=budget,
            )
            _check_json_tree(
                item,
                name=f"{name}.{key}",
                depth=depth + 1,
                budget=budget,
            )
        return
    raise ServerRuntimeLockError(f"{name} has forbidden type {type(value).__name__}")

def canonical_json_bytes(payload: object) -> bytes:
    try:
        _check_json_tree(payload)
        text = json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        return (text + "\n").encode("utf-8", errors="strict")
    except ServerRuntimeLockError:
        raise
    except (
        MemoryError,
        OverflowError,
        RecursionError,
        TypeError,
        UnicodeError,
        ValueError,
    ) as error:
        raise ServerRuntimeLockError("payload is not bounded canonical JSON") from error


def _duplicate_guard(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ServerRuntimeLockError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _reject_number(value: str) -> None:
    raise ServerRuntimeLockError(f"forbidden JSON number: {value}")


def _parse_int(value: str) -> int:
    if len(value) > 19:
        raise ServerRuntimeLockError("JSON integer exceeds the lexical limit")
    try:
        result = int(value, 10)
    except ValueError as error:
        raise ServerRuntimeLockError("JSON integer is invalid") from error
    if abs(result) > MAX_TREE_FILE_BYTES:
        raise ServerRuntimeLockError("JSON integer exceeds the numeric limit")
    return result


def parse_canonical_runtime_lock_bytes(raw: bytes) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("raw must be exact bytes")
    if len(raw) > MAX_PARSE_ARTIFACT_BYTES:
        raise ServerRuntimeLockError("artifact exceeds the parser byte limit")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or b"\t" in raw:
        raise ServerRuntimeLockError("BOM, CR, and TAB bytes are forbidden")
    if not raw.endswith(b"\n") or raw.endswith(b"\n\n"):
        raise ServerRuntimeLockError("artifact must end in exactly one LF")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_duplicate_guard,
            parse_constant=_reject_number,
            parse_float=_reject_number,
            parse_int=_parse_int,
        )
        if type(value) is not dict:
            raise ServerRuntimeLockError("top-level payload must be an object")
        _check_json_tree(value)
        if canonical_json_bytes(value) != raw:
            raise ServerRuntimeLockError("artifact bytes are not canonical JSON plus LF")
        return value
    except ServerRuntimeLockError:
        raise
    except (
        MemoryError,
        OverflowError,
        RecursionError,
        UnicodeError,
        json.JSONDecodeError,
    ) as error:
        raise ServerRuntimeLockError("artifact is not bounded strict JSON/YAML") from error


def runtime_lock_payload_sha256(payload: object) -> str:
    if type(payload) is not dict:
        raise ServerRuntimeLockError("payload must be an exact object")
    _check_json_tree(payload)
    try:
        preimage = deepcopy(payload)
    except (MemoryError, RecursionError) as error:
        raise ServerRuntimeLockError("payload cannot be safely copied") from error
    embedded = preimage.pop("contract_payload_sha256", None)
    if type(embedded) is not str:
        raise ServerRuntimeLockError("contract_payload_sha256 is missing")
    return hashlib.sha256(canonical_json_bytes(preimage)).hexdigest()


def _require_frozen_registry(name: str, value: object) -> None:
    expected = _FROZEN_REGISTRY_SHA256[name]
    actual = hashlib.sha256(canonical_json_bytes(value)).hexdigest()
    if actual != expected:
        raise ServerRuntimeLockError(f"{name} values are not exactly frozen")

def source_tree_records_sha256(
    records: tuple[tuple[str, int, str], ...],
) -> str:
    """Apply the bounded frozen tree algorithm to pre-read file records."""

    if type(records) is not tuple or not records:
        raise ServerRuntimeLockError("tree records must be a nonempty exact tuple")
    if len(records) > MAX_TREE_RECORDS:
        raise ServerRuntimeLockError("tree record count exceeds the frozen limit")
    hasher = hashlib.sha256()
    previous_path_bytes: bytes | None = None
    total_bytes = 0
    for record in records:
        if type(record) is not tuple or len(record) != 3:
            raise ServerRuntimeLockError("each tree record must be an exact triple")
        path, size, digest = record
        if type(path) is not str or not path:
            raise ServerRuntimeLockError("tree record path must be an exact string")
        try:
            path_bytes = path.encode("utf-8", errors="strict")
            normalized = unicodedata.normalize("NFC", path)
        except UnicodeError as error:
            raise ServerRuntimeLockError("tree path is not a Unicode scalar string") from error
        if len(path_bytes) > MAX_TREE_PATH_UTF8_BYTES:
            raise ServerRuntimeLockError("tree path exceeds the frozen byte limit")
        if normalized != path:
            raise ServerRuntimeLockError("tree path must already be NFC")
        if (
            "\\" in path
            or "\0" in path
            or "\r" in path
            or "\n" in path
            or any(unicodedata.category(character) == "Cc" for character in path)
        ):
            raise ServerRuntimeLockError("tree path contains a forbidden character")
        parsed = PurePosixPath(path)
        if (
            parsed.is_absolute()
            or parsed.as_posix() != path
            or any(part in {"", ".", ".."} for part in parsed.parts)
        ):
            raise ServerRuntimeLockError("tree record path is unsafe")
        if previous_path_bytes is not None and path_bytes <= previous_path_bytes:
            raise ServerRuntimeLockError("tree records are unsorted or duplicated")
        if type(size) is not int or size < 0 or size > MAX_TREE_FILE_BYTES:
            raise ServerRuntimeLockError("tree record size is outside the frozen limit")
        total_bytes += size
        if total_bytes > MAX_TREE_TOTAL_BYTES:
            raise ServerRuntimeLockError("tree total bytes exceed the frozen limit")
        if type(digest) is not str or _SHA.fullmatch(digest) is None:
            raise ServerRuntimeLockError("tree record digest is not lowercase SHA-256")
        hasher.update(path_bytes)
        hasher.update(b"\0")
        hasher.update(str(size).encode("ascii"))
        hasher.update(b"\0")
        hasher.update(digest.encode("ascii"))
        hasher.update(b"\n")
        previous_path_bytes = path_bytes
    return hasher.hexdigest()

def _exact(actual: object, expected: object, *, name: str) -> None:
    if type(actual) is not type(expected):
        raise ServerRuntimeLockError(f"{name} has the wrong exact type")
    if type(expected) is dict:
        if set(actual) != set(expected):
            raise ServerRuntimeLockError(f"{name} has non-exact keys")
        for key, expected_value in expected.items():
            _exact(actual[key], expected_value, name=f"{name}.{key}")
    elif type(expected) is list:
        if len(actual) != len(expected):
            raise ServerRuntimeLockError(f"{name} has the wrong length")
        for index, (item, expected_item) in enumerate(
            zip(actual, expected, strict=True)
        ):
            _exact(item, expected_item, name=f"{name}[{index}]")
    elif actual != expected:
        raise ServerRuntimeLockError(f"{name} is not frozen")


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _ID.fullmatch(value) is None:
        raise ServerRuntimeLockError(f"{name} is not a canonical identifier")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA.fullmatch(value) is None:
        raise ServerRuntimeLockError(f"{name} is not lowercase SHA-256")
    return value


def _logical_path(value: object) -> str:
    if type(value) is not str or not value or "\\" in value or ":" in value:
        raise ServerRuntimeLockError("logical path is not canonical POSIX syntax")
    if value.startswith("/home/") or "@" in value or "://" in value:
        raise ServerRuntimeLockError("logical path exposes endpoint/identity data")
    parsed = PurePosixPath(value)
    if parsed.as_posix() != value or any(part in {"", ".", ".."} for part in parsed.parts):
        raise ServerRuntimeLockError("logical path contains traversal or ambiguity")
    if any(character.isspace() or ord(character) < 32 for character in value):
        raise ServerRuntimeLockError("logical path contains whitespace/control data")
    return value


def _validate_artifacts(records: object) -> set[str]:
    if type(records) is not list or len(records) != len(_ARTIFACT_HASHES):
        raise ServerRuntimeLockError("artifact registry is incomplete")
    ids: list[str] = []
    hashes: list[str] = []
    for row in records:
        if type(row) is not dict or set(row) != _ARTIFACT_KEYS:
            raise ServerRuntimeLockError("artifact keys are not exact")
        artifact_id = _identifier(row["artifact_id"], name="artifact_id")
        digest = _digest(row["sha256"], name="artifact sha256")
        if _ARTIFACT_HASHES.get(artifact_id) != digest:
            raise ServerRuntimeLockError("artifact digest is not frozen")
        _identifier(row["component_kind"], name="component_kind")
        ids.append(artifact_id)
        hashes.append(digest)
    if len(set(ids)) != len(ids) or len(set(hashes)) != len(hashes):
        raise ServerRuntimeLockError("duplicate artifact id or hash")
    if set(ids) != set(_ARTIFACT_HASHES):
        raise ServerRuntimeLockError("artifact ids are not complete")
    return set(ids)


def _validate_trees(records: object) -> set[str]:
    if type(records) is not list or len(records) != len(_TREE_SUMMARIES):
        raise ServerRuntimeLockError("tree registry is incomplete")
    ids: list[str] = []
    hashes: list[str] = []
    for row in records:
        if type(row) is not dict or set(row) != _TREE_KEYS:
            raise ServerRuntimeLockError("tree summary keys are not exact")
        tree_id = _identifier(row["tree_summary_id"], name="tree_summary_id")
        if type(row["file_count"]) is not int or row["file_count"] <= 0:
            raise ServerRuntimeLockError("file_count must be an exact positive int")
        if type(row["total_bytes"]) is not int or row["total_bytes"] <= 0:
            raise ServerRuntimeLockError("total_bytes must be an exact positive int")
        digest = _digest(row["tree_sha256"], name="tree sha256")
        expected = _TREE_SUMMARIES.get(tree_id)
        if expected != (row["file_count"], row["total_bytes"], digest):
            raise ServerRuntimeLockError("tree summary is not frozen")
        if type(row["include_suffixes"]) is not list or len(row["include_suffixes"]) != 1:
            raise ServerRuntimeLockError("tree suffix selector is not exact")
        _identifier(row["tree_kind"], name="tree_kind")
        ids.append(tree_id)
        hashes.append(digest)
    if len(set(ids)) != len(ids) or len(set(hashes)) != len(hashes):
        raise ServerRuntimeLockError("duplicate tree id or hash")
    if set(ids) != set(_TREE_SUMMARIES):
        raise ServerRuntimeLockError("tree summary ids are not complete")
    return set(ids)


def _validate_paths(
    records: object,
    artifact_ids: set[str],
    tree_ids: set[str],
) -> dict[str, dict[str, Any]]:
    if type(records) is not list or len(records) != 29:
        raise ServerRuntimeLockError("path registry is incomplete")
    ids: list[str] = []
    paths: list[str] = []
    result: dict[str, dict[str, Any]] = {}
    for row in records:
        if type(row) is not dict or set(row) != _PATH_KEYS:
            raise ServerRuntimeLockError("path keys are not exact")
        path_id = _identifier(row["path_id"], name="path_id")
        host_id = _identifier(row["host_id"], name="host_id")
        if host_id not in {"GPU1", "GPU2"}:
            raise ServerRuntimeLockError("path host is not frozen")
        path = _logical_path(row["logical_path"])
        target_kind = row["target_kind"]
        target_id = _identifier(row["target_id"], name="target_id")
        if target_kind == "ARTIFACT" and target_id not in artifact_ids:
            raise ServerRuntimeLockError("path references an unknown artifact")
        if target_kind == "TREE" and target_id not in tree_ids:
            raise ServerRuntimeLockError("path references an unknown tree")
        if target_kind not in {"ARTIFACT", "TREE", "DIRECTORY"}:
            raise ServerRuntimeLockError("path target kind is forbidden")
        ids.append(path_id)
        paths.append(path)
        result[path_id] = row
    if len(set(ids)) != len(ids) or len(set(paths)) != len(paths):
        raise ServerRuntimeLockError("duplicate path id or logical path")
    return result


def _validate_roles(
    records: object,
    paths: dict[str, dict[str, Any]],
) -> tuple[str, ...]:
    if type(records) is not list or len(records) != 3:
        raise ServerRuntimeLockError("exactly three runtime roles are required")
    role_ids: list[str] = []
    path_fields = (
        "python_path_id",
        "sumo_path_id",
        "netconvert_path_id",
        "duarouter_path_id",
        "sumo_home_path_id",
        "tools_path_id",
        "traci_tree_path_id",
        "sumolib_tree_path_id",
        "xsd_tree_path_id",
        "typemap_tree_path_id",
    )
    for row in records:
        if type(row) is not dict or set(row) != _ROLE_KEYS:
            raise ServerRuntimeLockError("role keys are not exact")
        role_id = _identifier(row["role_id"], name="role_id")
        core = _ROLE_CORES.get(role_id)
        if core is None:
            raise ServerRuntimeLockError("runtime role is not frozen")
        host, role_class, sumo_version, version_line, python_version = core
        frozen = {
            "host_id": host,
            "import_modules": ["traci", "sumolib"],
            "operating_system": {
                "kernel_family": "Linux",
                "machine_architecture": "x86_64",
            },
            "python_semver": python_version,
            "pythonpath_tools_prepend_required": True,
            "read_only_probe_status": "OBSERVED_NOT_GATE",
            "research_authorized": False,
            "role_class": role_class,
            "runtime_gate_status": "NOT_RUN",
            "sumo_home_export_required": True,
            "sumo_semver": sumo_version,
            "sumo_version_first_line": version_line,
            "xml_schema_resolution": (
                "SUMO_HOME_DATA_XSD_LOCAL_ONLY_NO_NETWORK_FALLBACK"
            ),
            "xml_validation_mode": "local",
            "xml_validation_required": True,
        }
        for key, expected in frozen.items():
            _exact(row[key], expected, name=f"role.{role_id}.{key}")
        selected: dict[str, dict[str, Any]] = {}
        for field in path_fields:
            path_id = _identifier(row[field], name=field)
            if path_id not in paths or paths[path_id]["host_id"] != host:
                raise ServerRuntimeLockError("role path is missing or cross-host")
            selected[field] = paths[path_id]
        home = selected["sumo_home_path_id"]["logical_path"]
        tools = selected["tools_path_id"]["logical_path"]
        binary_root = "/usr/bin" if role_class == "COMPATIBILITY" else home + "/bin"
        expected_paths = {
            "sumo_path_id": binary_root + "/sumo",
            "netconvert_path_id": binary_root + "/netconvert",
            "duarouter_path_id": binary_root + "/duarouter",
            "tools_path_id": home + "/tools",
            "traci_tree_path_id": tools + "/traci",
            "sumolib_tree_path_id": tools + "/sumolib",
            "xsd_tree_path_id": home + "/data/xsd",
            "typemap_tree_path_id": home + "/data/typemap",
        }
        for field, expected_path in expected_paths.items():
            if selected[field]["logical_path"] != expected_path:
                raise ServerRuntimeLockError("SUMO_HOME/schema logical paths disagree")
        role_ids.append(role_id)
    if len(set(role_ids)) != len(role_ids) or set(role_ids) != set(_ROLE_CORES):
        raise ServerRuntimeLockError("duplicate or missing runtime role")
    return tuple(role_ids)


def _validate_gates(records: object) -> tuple[str, ...]:
    expected = [
        {
            "execution_location": "SERVER_ONLY",
            "gate_id": gate_id,
            "purpose": purpose,
            "status": "NOT_RUN",
        }
        for gate_id, purpose in _GATES
    ]
    _exact(records, expected, name="server_gate_records")
    return tuple(gate_id for gate_id, _ in _GATES)


def validate_server_runtime_lock_payload(
    payload: object,
) -> ServerRuntimeLockPayloadAudit:
    """Validate semantics without granting repository artifact trust."""

    _check_json_tree(payload)
    if type(payload) is not dict or set(payload) != _TOP_KEYS:
        raise ServerRuntimeLockError("top-level keys are not exact")
    frozen = {
        "decision_date": "2026-08-28",
        "document_id": RUNTIME_LOCK_DOCUMENT_ID,
        "domain_scope": "road_transportation_network_only",
        "gate_decision": "HOLD",
        "research_authorized": False,
        "schema_version": RUNTIME_LOCK_SCHEMA_VERSION,
        "status": "DRAFT_NOT_RUN",
    }
    for key, expected in frozen.items():
        _exact(payload[key], expected, name=key)
    _exact(payload["canonicalization"], _CANONICALIZATION, name="canonicalization")
    _exact(payload["source_authority"], _SOURCE_AUTHORITY, name="source_authority")
    _exact(payload["server_only_policy"], _SERVER_ONLY_POLICY, name="server_only_policy")
    _exact(payload["tree_summary_algorithm"], _TREE_ALGORITHM, name="tree algorithm")
    _exact(payload["failure_governance"], _FAILURE_GOVERNANCE, name="governance")
    artifacts = _validate_artifacts(payload["artifact_records"])
    _require_frozen_registry("artifact_records", payload["artifact_records"])
    trees = _validate_trees(payload["tree_summary_records"])
    _require_frozen_registry("tree_summary_records", payload["tree_summary_records"])
    paths = _validate_paths(payload["path_records"], artifacts, trees)
    _require_frozen_registry("path_records", payload["path_records"])
    roles = _validate_roles(payload["role_records"], paths)
    _require_frozen_registry("role_records", payload["role_records"])
    gates = _validate_gates(payload["server_gate_records"])
    _require_frozen_registry("server_gate_records", payload["server_gate_records"])
    constraints = payload["cross_host_identity_constraints"]
    if type(constraints) is not list or len(constraints) != 1:
        raise ServerRuntimeLockError("cross-host identity constraint is missing")
    constraint = constraints[0]
    expected_constraint = {
        "candidate_role_id": "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE",
        "complete_runtime_byte_identity_claim": (
            "FORBIDDEN_UNTIL_ELF_REALPATH_DYNAMIC_LOADER_AND_ENVIRONMENT_"
            "CLOSURE_RECEIPTS"
        ),
        "constraint_id": (
            "GPU1_GPU2_ISOLATED_SUMO_125_SELECTED_ARTIFACT_AND_TREE_IDENTITY"
        ),
        "gate_id": "T2-RUNTIME-SV05",
        "gate_status": "NOT_RUN",
        "identity_scope": "SELECTED_ARTIFACT_AND_TREE_IDENTITY_ONLY",
        "reference_role_id": "GPU1_ISOLATED_SUMO_1_25_REFERENCE",
        "shared_artifact_ids": [
            "SUMO_125_SUMO_ELF",
            "SUMO_125_NETCONVERT_ELF",
            "SUMO_125_DUAROUTER_ELF",
        ],
        "shared_tree_summary_ids": [
            "SUMO_125_TRACI_PY_TREE",
            "SUMO_125_SUMOLIB_PY_TREE",
            "SUMO_125_XSD_TREE",
            "SUMO_125_TYPEMAP_TREE",
        ],
    }
    _exact(constraint, expected_constraint, name="cross-host constraint")
    _require_frozen_registry(
        "cross_host_identity_constraints",
        payload["cross_host_identity_constraints"],
    )
    embedded = _digest(
        payload["contract_payload_sha256"],
        name="contract_payload_sha256",
    )
    computed = runtime_lock_payload_sha256(payload)
    if embedded != computed or embedded != FROZEN_RUNTIME_LOCK_PAYLOAD_SHA256:
        raise ServerRuntimeLockError("payload SHA-256 is not the frozen trust root")
    return ServerRuntimeLockPayloadAudit(embedded, roles, gates)


def verify_server_runtime_lock_bytes(raw: bytes) -> VerifiedServerRuntimeLock:
    """Verify exact raw bytes; the receipt never authorizes execution."""

    if type(raw) is not bytes:
        raise TypeError("raw must be exact bytes")
    if len(raw) != FROZEN_RUNTIME_LOCK_ARTIFACT_BYTE_COUNT:
        raise ServerRuntimeLockError("artifact byte count is not frozen")
    artifact_sha256 = hashlib.sha256(raw).hexdigest()
    if artifact_sha256 != FROZEN_RUNTIME_LOCK_ARTIFACT_SHA256:
        raise ServerRuntimeLockError("artifact SHA-256 is not the frozen trust root")
    payload = parse_canonical_runtime_lock_bytes(raw)
    audit = validate_server_runtime_lock_payload(payload)
    return _issue_verified_runtime_lock(artifact_sha256, audit)
