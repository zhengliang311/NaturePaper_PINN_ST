"""Bounded, fail-closed PRE/operation/POST runtime observation.

Version 0.2 is permanently non-authorizing. It snapshots only an enumerated
set of source files, the interpreter file reported by ``sys.executable``, and
small Python/platform diagnostics around one module-owned SHA-256 operation.
It neither establishes complete runtime identity nor performs RFC 3161 or PKI
validation.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import stat
import sys
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, Final

SCHEMA_VERSION: Final = "FH1-RFC3161-NONAUTH-RUNTIME-IDENTITY-BRACKET-v0.2"
REGISTERED_OPERATION_ID: Final = "SHA256-PRE-OBSERVATION-DIAGNOSTIC-v0.2"
OBSERVED_STATE: Final = "BOUNDED_OBSERVATION_RECORDED_NONAUTHORIZING"
FAILED_STATE: Final = "FAILED_CLOSED_ATTEMPT_RECORDED"

MAX_SOURCE_FILE_BYTES: Final = 16 * 1024 * 1024
MAX_SOURCE_TOTAL_BYTES: Final = 64 * 1024 * 1024
MAX_PYTHON_EXECUTABLE_BYTES: Final = 128 * 1024 * 1024
MAX_ARTIFACT_BYTES: Final = 2 * 1024 * 1024
MAX_TEXT_CODEPOINTS: Final = 8 * 1024

_MODULE_RELATIVE_PATH: Final = (
    "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_runtime_identity_v02.py"
)
_SOURCE_MEMBERS: Final = (
    ("runtime_identity_bracket_v02", _MODULE_RELATIVE_PATH),
    (
        "dual_role_plan_v02",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_plan_v02.py",
    ),
    (
        "r45_provider_material_v01",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_r45_provider_material_v01.py",
    ),
    (
        "r45_configured_profile_v03",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_r45_configured_profile_v03.py",
    ),
    (
        "r45_configured_profile_v04",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_r45_configured_profile_v04.py",
    ),
    (
        "bounded_rfc3161_der_reader_v01",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_response_v01.py",
    ),
    (
        "r45_response_semantic_v03",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_r45_response_semantic_v03.py",
    ),
)

# These top-level states are deliberately false in every artifact, including a
# structurally successful observation. They prevent a diagnostic bracket from
# being promoted into validation, authorization, or scientific evidence.
_FALSE_STATE_FIELDS: Final = (
    "provider_profile_authorized",
    "prospective_plan_bound",
    "transaction_artifact_schemas_bound",
    "network_submission_allowed",
    "network_acquisition_allowed",
    "crl_acquisition_allowed",
    "network_activity",
    "timestamp_request_generated",
    "timestamp_response_observed",
    "rfc3161_transaction_observed",
    "dynamic_signer_status_evaluated",
    "crl_currentness_evaluated",
    "timestamp_token_validated",
    "validation_performed",
    "report_issuance_allowed",
    "report_issued",
    "external_anchor_validated",
    "authorization_issued",
    "research_execution_allowed",
    "production_qualified",
    "dynamic_response_profile_empirically_confirmed",
    "scientific_claim_authorized",
    "cross_machine_pooling_allowed",
    "initial_validation_at_captured",
    "runtime_identity_bracket_closed",
    "configured_project_request_preimage_used",
    "project_request_preimage_bound",
    "project_artifact_eligible",
    "present_crl_freshness_established",
    "base_validator_source_closure_completeness_established",
    "base_validator_runtime_closure_completeness_established",
    "base_validator_source_matches_executing_source_established",
    "base_validator_runtime_matches_executing_runtime_established",
    "executing_source_and_runtime_identity_established",
    "complete_validator_source_established",
    "complete_python_import_closure_established",
    "complete_native_library_closure_established",
    "loaded_memory_attested",
    "process_image_matches_reported_python_executable_established",
    "machine_equivalence_established",
    "local_wall_clock_is_external_time_authority",
    "system_clock_trust_established",
    "process_termination_artifact_guaranteed",
    "artifact_self_hash_authenticates_origin",
    "registered_operation_is_validation",
    "caller_supplied_execution_inputs_accepted",
)

_DIAGNOSTIC_SCOPE: Final = (
    "ENUMERATED_FILES_AND_LOCAL_RUNTIME_DIAGNOSTICS_ONLY_NOT_EXECUTING_IDENTITY"
)
_SOURCE_OBSERVATION_SCOPE: Final = "SEVEN_LISTED_FILES_SEQUENTIAL_NOT_COMPLETE_OR_ATOMIC"
_NETWORK_ACTIVITY_SCOPE: Final = (
    "NO_EXPLICIT_SOCKET_OR_HTTP_NETWORK_BACKED_STORAGE_AND_PROCESS_ACTIVITY_NOT_MONITORED"
)
_WALL_CLOCK_SCOPE: Final = "LOCAL_DIAGNOSTIC_STRINGS_ONLY_NOT_ORDERING_OR_AUTHORITY"
_ARTIFACT_PERSISTENCE_SCOPE: Final = "IN_MEMORY_RETURN_ONLY_NO_DURABLE_WRITE"
_HEX64 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_ERROR_CODE = re.compile(r"[A-Z][A-Z0-9_]{0,95}\Z", re.ASCII)
_UTC_MICROSECOND = re.compile(
    r"\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])T"
    r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d\.\d{6}Z\Z",
    re.ASCII,
)
_PROVENANCE = object()
_SEAL_DOMAIN: Final = b"FH1-RFC3161-NONAUTH-RUNTIME-IDENTITY-BRACKET-v0.2\x00"
_OPERATION_DOMAIN: Final = b"FH1-RFC3161-SHA256-PRE-OBSERVATION-DIAGNOSTIC-v0.2\x00"


class FH1ExternalAnchorRFC3161RuntimeIdentityV02Error(ValueError):
    """Raised when a bounded v0.2 bracket artifact is malformed."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code: str, message: str) -> None:
    raise FH1ExternalAnchorRFC3161RuntimeIdentityV02Error(code, message)


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(value: object, *, label: str) -> bytes:
    try:
        raw = (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            + b"\n"
        )
    except (RecursionError, TypeError, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV02Error(
            "CANONICAL_JSON", f"{label} is not finite canonical JSON"
        ) from exc
    if not raw or len(raw) > MAX_ARTIFACT_BYTES:
        _fail("RESOURCE_LIMIT", f"{label} exceeds the artifact byte cap")
    return raw


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail("CANONICAL_JSON", f"duplicate key {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    _fail("CANONICAL_JSON", f"non-finite constant {value!r}")


def _strict_json(raw: object) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("exact_artifact_file_bytes must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_ARTIFACT_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        _fail("ARTIFACT_ENCODING", "artifact must be one bounded LF-terminated JSON object")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except FH1ExternalAnchorRFC3161RuntimeIdentityV02Error:
        raise
    except (UnicodeDecodeError, ValueError, OverflowError, RecursionError) as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV02Error(
            "ARTIFACT_ENCODING", "artifact is invalid JSON"
        ) from exc
    if type(value) is not dict or _canonical_json_bytes(value, label="artifact") != raw:
        _fail("ARTIFACT_ENCODING", "artifact is not exact canonical JSON")
    return value


def _deep_freeze(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({str(key): _deep_freeze(child) for key, child in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(child) for child in value)
    return value


def _checked_text(value: object, *, label: str, maximum: int = MAX_TEXT_CODEPOINTS) -> str:
    if type(value) is not str or not value or len(value) > maximum:
        _fail("FIELD_TYPE", f"{label} must be a nonempty bounded string")
    if unicodedata.normalize("NFC", value) != value:
        _fail("FIELD_TEXT", f"{label} must use NFC")
    for character in value:
        if unicodedata.category(character) in {"Cc", "Cf", "Cs", "Zl", "Zp"}:
            _fail("FIELD_TEXT", f"{label} contains a forbidden code point")
    return value


def _checked_hex64(value: object, *, label: str) -> str:
    if type(value) is not str or _HEX64.fullmatch(value) is None:
        _fail("FIELD_TYPE", f"{label} must be lower-case SHA-256 hex")
    return value


def _checked_utc(value: object, *, label: str) -> str:
    if type(value) is not str or _UTC_MICROSECOND.fullmatch(value) is None:
        _fail("FIELD_TYPE", f"{label} must be UTC with six fractional digits")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
    except ValueError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV02Error(
            "FIELD_VALUE", f"{label} is not a calendar timestamp"
        ) from exc
    if parsed.strftime("%Y-%m-%dT%H:%M:%S.%fZ") != value:
        _fail("FIELD_VALUE", f"{label} is not canonical")
    return value


def _expect_keys(value: object, expected: set[str], *, label: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        _fail("SCHEMA", f"{label} keys differ from the fixed schema")
    return value


def _expect_exact_int(value: object, *, label: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or value < minimum or value > maximum:
        _fail("FIELD_TYPE", f"{label} is outside its exact integer bounds")
    return value


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _has_reparse_attribute(value: os.stat_result) -> bool:
    attribute = int(getattr(value, "st_file_attributes", 0))
    reparse_flag = int(getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
    return bool(attribute & reparse_flag)


def _stat_signature(value: os.stat_result) -> tuple[int, ...]:
    return (
        int(value.st_dev),
        int(value.st_ino),
        int(stat.S_IFMT(value.st_mode)),
        int(value.st_size),
        int(value.st_mtime_ns),
        int(getattr(value, "st_file_attributes", 0)),
        int(getattr(value, "st_reparse_tag", 0)),
    )


def _read_stable_regular_file(path: str, *, label: str, maximum: int) -> dict[str, object]:
    descriptor = -1
    try:
        before = os.lstat(path)
        if stat.S_ISLNK(before.st_mode) or _has_reparse_attribute(before):
            _fail("UNSAFE_FILE", f"{label} is a link or reparse point")
        if not stat.S_ISREG(before.st_mode):
            _fail("UNSAFE_FILE", f"{label} is not a regular file")
        if before.st_size < 0 or before.st_size > maximum:
            _fail("RESOURCE_LIMIT", f"{label} exceeds its byte cap")

        flags = os.O_RDONLY | int(getattr(os, "O_BINARY", 0))
        flags |= int(getattr(os, "O_NOFOLLOW", 0))
        descriptor = os.open(path, flags)
        opened = os.fstat(descriptor)
        if _stat_signature(opened) != _stat_signature(before):
            _fail("FILE_REPLACED", f"{label} path and descriptor identities differ")

        digest = hashlib.sha256()
        byte_count = 0
        while True:
            chunk = os.read(descriptor, min(1024 * 1024, maximum - byte_count + 1))
            if not chunk:
                break
            byte_count += len(chunk)
            if byte_count > maximum:
                _fail("RESOURCE_LIMIT", f"{label} exceeds its byte cap")
            digest.update(chunk)

        after_descriptor = os.fstat(descriptor)
        after_path = os.lstat(path)
        expected = _stat_signature(before)
        if (
            _stat_signature(after_descriptor) != expected
            or _stat_signature(after_path) != expected
            or byte_count != before.st_size
        ):
            _fail("FILE_DRIFT", f"{label} changed during observation")
        return {"byte_count": byte_count, "sha256": digest.hexdigest()}
    except FH1ExternalAnchorRFC3161RuntimeIdentityV02Error:
        raise
    except OSError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV02Error(
            "FILE_IO", f"{label} could not be observed"
        ) from exc
    finally:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except OSError:
                pass


def _release_root() -> str:
    module_path = os.path.abspath(__file__)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(module_path))))


def _fixed_source_path(root: str, relative_path: str) -> str:
    parts = relative_path.split("/")
    if any(not part or part in {".", ".."} for part in parts):
        _fail("SOURCE_REGISTRY", "module-owned source path is malformed")
    candidate = os.path.abspath(os.path.join(root, *parts))
    try:
        within = os.path.commonpath((root, candidate)) == root
    except ValueError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV02Error(
            "SOURCE_REGISTRY", "module-owned source path escapes its root"
        ) from exc
    if not within:
        _fail("SOURCE_REGISTRY", "module-owned source path escapes its root")
    return candidate


def _path_sha256(path: str, *, label: str) -> str:
    normalized = _checked_text(path, label=label)
    return _sha256(normalized.encode("utf-8", errors="strict"))


def _source_records() -> list[dict[str, object]]:
    root = _release_root()
    records: list[dict[str, object]] = []
    total = 0
    for member_id, relative_path in _SOURCE_MEMBERS:
        remaining = MAX_SOURCE_TOTAL_BYTES - total
        observed = _read_stable_regular_file(
            _fixed_source_path(root, relative_path),
            label=f"source member {member_id}",
            maximum=min(MAX_SOURCE_FILE_BYTES, remaining),
        )
        total += int(observed["byte_count"])
        if total > MAX_SOURCE_TOTAL_BYTES:
            _fail("RESOURCE_LIMIT", "listed source aggregate exceeds its byte cap")
        records.append(
            {
                "byte_count": observed["byte_count"],
                "member_id": member_id,
                "relative_path": relative_path,
                "sha256": observed["sha256"],
            }
        )
    return records


def _runtime_text(value: object, *, label: str) -> str:
    if type(value) is not str:
        _fail("RUNTIME_OBSERVATION", f"{label} did not return a string")
    normalized = value if value else "UNAVAILABLE"
    return _checked_text(normalized, label=label)


def _python_executable_record() -> dict[str, object]:
    reported = _runtime_text(sys.executable, label="sys.executable")
    if not os.path.isabs(reported):
        _fail("PYTHON_EXECUTABLE", "sys.executable is not absolute")
    resolved = os.path.realpath(reported)
    resolved = _runtime_text(resolved, label="resolved sys.executable")
    observed = _read_stable_regular_file(
        resolved,
        label="resolved sys.executable file",
        maximum=MAX_PYTHON_EXECUTABLE_BYTES,
    )
    return {
        "basename": _runtime_text(os.path.basename(resolved), label="Python executable basename"),
        "byte_count": observed["byte_count"],
        "reported_path_equal_resolved_path": os.path.normcase(reported)
        == os.path.normcase(resolved),
        "reported_path_sha256": _path_sha256(reported, label="sys.executable path"),
        "resolved_path_sha256": _path_sha256(resolved, label="resolved sys.executable path"),
        "sha256": observed["sha256"],
    }


def _python_runtime_record() -> dict[str, object]:
    implementation = sys.implementation
    version = sys.version_info
    cache_tag = implementation.cache_tag
    return {
        "byteorder": _runtime_text(sys.byteorder, label="sys.byteorder"),
        "cache_tag": _runtime_text(
            cache_tag if cache_tag is not None else "UNAVAILABLE",
            label="sys.implementation.cache_tag",
        ),
        "hexversion": int(sys.hexversion),
        "implementation_name": _runtime_text(implementation.name, label="sys.implementation.name"),
        "maxsize": int(sys.maxsize),
        "version_info": [
            int(version.major),
            int(version.minor),
            int(version.micro),
            _runtime_text(version.releaselevel, label="sys.version_info.releaselevel"),
            int(version.serial),
        ],
    }


def _platform_runtime_record() -> dict[str, object]:
    return {
        "machine": _runtime_text(platform.machine(), label="platform.machine"),
        "os_name": _runtime_text(os.name, label="os.name"),
        "processor": _runtime_text(platform.processor(), label="platform.processor"),
        "python_compiler": _runtime_text(
            platform.python_compiler(), label="platform.python_compiler"
        ),
        "release": _runtime_text(platform.release(), label="platform.release"),
        "system": _runtime_text(platform.system(), label="platform.system"),
        "version": _runtime_text(platform.version(), label="platform.version"),
    }


def _observation_identity(record: Mapping[str, object]) -> dict[str, object]:
    return {
        "listed_source_members": record["listed_source_members"],
        "platform_runtime": record["platform_runtime"],
        "python_executable": record["python_executable"],
        "python_runtime": record["python_runtime"],
    }


def _capture_observation() -> dict[str, object]:
    capture_started_utc = _utc_now()
    identity: dict[str, object] = {
        "listed_source_members": _source_records(),
        "platform_runtime": _platform_runtime_record(),
        "python_executable": _python_executable_record(),
        "python_runtime": _python_runtime_record(),
    }
    capture_completed_utc = _utc_now()
    return {
        "capture_completed_utc": capture_completed_utc,
        "capture_started_utc": capture_started_utc,
        **identity,
        "observation_identity_sha256": _sha256(
            _canonical_json_bytes(identity, label="observation identity")
        ),
    }


def _run_registered_operation(pre_observation_sha256: str) -> dict[str, object]:
    started_utc = _utc_now()
    output_sha256 = _sha256(_OPERATION_DOMAIN + bytes.fromhex(pre_observation_sha256))
    completed_utc = _utc_now()
    return {
        "completed_utc": completed_utc,
        "input_pre_observation_sha256": pre_observation_sha256,
        "operation_id": REGISTERED_OPERATION_ID,
        "output_sha256": output_sha256,
        "started_utc": started_utc,
    }


def _phase_failure_code(phase: str, exc: Exception) -> str:
    suffix = "UNEXPECTED_EXCEPTION"
    if isinstance(exc, FH1ExternalAnchorRFC3161RuntimeIdentityV02Error):
        candidate = exc.code
        if type(candidate) is str and _ERROR_CODE.fullmatch(candidate) is not None:
            suffix = candidate
    combined = f"{phase}_{suffix}"
    if _ERROR_CODE.fullmatch(combined) is None:
        return f"{phase}_INVALID_INTERNAL_ERROR_CODE"
    return combined


def _validate_file_record(
    value: object, *, label: str, maximum: int, include_path_diagnostics: bool
) -> None:
    expected = {"byte_count", "sha256"}
    if include_path_diagnostics:
        expected |= {
            "basename",
            "reported_path_equal_resolved_path",
            "reported_path_sha256",
            "resolved_path_sha256",
        }
    record = _expect_keys(value, expected, label=label)
    _expect_exact_int(record["byte_count"], label=f"{label}.byte_count", minimum=1, maximum=maximum)
    _checked_hex64(record["sha256"], label=f"{label}.sha256")
    if include_path_diagnostics:
        _checked_text(record["basename"], label=f"{label}.basename")
        if type(record["reported_path_equal_resolved_path"]) is not bool:
            _fail("FIELD_TYPE", f"{label}.reported_path_equal_resolved_path must be Boolean")
        _checked_hex64(record["reported_path_sha256"], label=f"{label}.reported_path_sha256")
        _checked_hex64(record["resolved_path_sha256"], label=f"{label}.resolved_path_sha256")


def _validate_source_records(value: object) -> None:
    if type(value) is not list or len(value) != len(_SOURCE_MEMBERS):
        _fail("SOURCE_REGISTRY", "listed source members differ from the fixed registry")
    total = 0
    for index, ((expected_id, expected_path), item) in enumerate(
        zip(_SOURCE_MEMBERS, value, strict=True)
    ):
        record = _expect_keys(
            item,
            {"byte_count", "member_id", "relative_path", "sha256"},
            label=f"listed_source_members[{index}]",
        )
        if record["member_id"] != expected_id or record["relative_path"] != expected_path:
            _fail("SOURCE_REGISTRY", "listed source member identity differs from the registry")
        _checked_text(record["member_id"], label=f"listed_source_members[{index}].member_id")
        _checked_text(
            record["relative_path"], label=f"listed_source_members[{index}].relative_path"
        )
        _validate_file_record(
            {"byte_count": record["byte_count"], "sha256": record["sha256"]},
            label=f"listed_source_members[{index}]",
            maximum=MAX_SOURCE_FILE_BYTES,
            include_path_diagnostics=False,
        )
        total += int(record["byte_count"])
        if total > MAX_SOURCE_TOTAL_BYTES:
            _fail("RESOURCE_LIMIT", "listed source aggregate exceeds its byte cap")


def _validate_python_runtime(value: object) -> None:
    record = _expect_keys(
        value,
        {"byteorder", "cache_tag", "hexversion", "implementation_name", "maxsize", "version_info"},
        label="python_runtime",
    )
    for name in ("byteorder", "cache_tag", "implementation_name"):
        _checked_text(record[name], label=f"python_runtime.{name}")
    if record["byteorder"] not in {"little", "big"}:
        _fail("FIELD_VALUE", "python_runtime.byteorder is unsupported")
    _expect_exact_int(
        record["hexversion"], label="python_runtime.hexversion", minimum=0, maximum=0xFFFFFFFF
    )
    _expect_exact_int(
        record["maxsize"], label="python_runtime.maxsize", minimum=2**31 - 1, maximum=2**127 - 1
    )
    version = record["version_info"]
    if type(version) is not list or len(version) != 5:
        _fail("FIELD_TYPE", "python_runtime.version_info must contain five entries")
    for index in (0, 1, 2, 4):
        _expect_exact_int(
            version[index],
            label=f"python_runtime.version_info[{index}]",
            minimum=0,
            maximum=1_000_000,
        )
    releaselevel = _checked_text(version[3], label="python_runtime.version_info[3]")
    if releaselevel not in {"alpha", "beta", "candidate", "final"}:
        _fail("FIELD_VALUE", "Python release level is unsupported")


def _validate_platform_runtime(value: object) -> None:
    record = _expect_keys(
        value,
        {"machine", "os_name", "processor", "python_compiler", "release", "system", "version"},
        label="platform_runtime",
    )
    for name in sorted(record):
        _checked_text(record[name], label=f"platform_runtime.{name}")


def _validate_observation(value: object) -> dict[str, Any]:
    record = _expect_keys(
        value,
        {
            "capture_completed_utc",
            "capture_started_utc",
            "listed_source_members",
            "observation_identity_sha256",
            "platform_runtime",
            "python_executable",
            "python_runtime",
        },
        label="observation",
    )
    _checked_utc(record["capture_started_utc"], label="observation.capture_started_utc")
    _checked_utc(record["capture_completed_utc"], label="observation.capture_completed_utc")
    _validate_source_records(record["listed_source_members"])
    _validate_file_record(
        record["python_executable"],
        label="python_executable",
        maximum=MAX_PYTHON_EXECUTABLE_BYTES,
        include_path_diagnostics=True,
    )
    _validate_python_runtime(record["python_runtime"])
    _validate_platform_runtime(record["platform_runtime"])
    observed_digest = _checked_hex64(
        record["observation_identity_sha256"], label="observation.observation_identity_sha256"
    )
    expected_digest = _sha256(
        _canonical_json_bytes(_observation_identity(record), label="observation identity replay")
    )
    if observed_digest != expected_digest:
        _fail("OBSERVATION_HASH", "observation identity digest does not replay")
    return record


def _validate_operation_result(value: object, *, expected_input_sha256: str) -> dict[str, Any]:
    record = _expect_keys(
        value,
        {
            "completed_utc",
            "input_pre_observation_sha256",
            "operation_id",
            "output_sha256",
            "started_utc",
        },
        label="operation.result",
    )
    _checked_utc(record["started_utc"], label="operation.result.started_utc")
    _checked_utc(record["completed_utc"], label="operation.result.completed_utc")
    if record["operation_id"] != REGISTERED_OPERATION_ID:
        _fail("OPERATION_RESULT", "registered operation identifier differs")
    input_digest = _checked_hex64(
        record["input_pre_observation_sha256"],
        label="operation.result.input_pre_observation_sha256",
    )
    if input_digest != expected_input_sha256:
        _fail("OPERATION_RESULT", "registered operation input differs from PRE")
    output_digest = _checked_hex64(record["output_sha256"], label="operation.result.output_sha256")
    expected_output = _sha256(_OPERATION_DOMAIN + bytes.fromhex(input_digest))
    if output_digest != expected_output:
        _fail("OPERATION_RESULT", "registered operation output does not replay")
    return record


def _validate_capture_phase(
    value: object, *, phase: str
) -> tuple[str, dict[str, Any] | None, str | None]:
    record = _expect_keys(value, {"failure_code", "observation", "status"}, label=phase)
    status = record["status"]
    if type(status) is not str or status not in {"SUCCEEDED", "FAILED"}:
        _fail("SCHEMA", f"{phase}.status is invalid")
    if status == "SUCCEEDED":
        if record["failure_code"] is not None:
            _fail("SCHEMA", f"{phase} success cannot retain a failure code")
        return status, _validate_observation(record["observation"]), None
    if record["observation"] is not None:
        _fail("SCHEMA", f"{phase} failure cannot retain an observation")
    code = record["failure_code"]
    if (
        type(code) is not str
        or _ERROR_CODE.fullmatch(code) is None
        or not code.startswith(f"{phase}_")
    ):
        _fail("SCHEMA", f"{phase}.failure_code is invalid")
    return status, None, code


def _validate_operation_phase(
    value: object, *, pre_status: str, pre_observation: Mapping[str, object] | None
) -> tuple[str, str | None]:
    record = _expect_keys(value, {"failure_code", "result", "status"}, label="operation")
    status = record["status"]
    if type(status) is not str or status not in {"SUCCEEDED", "FAILED", "NOT_RUN"}:
        _fail("SCHEMA", "operation.status is invalid")
    if pre_status == "FAILED":
        if (
            status != "NOT_RUN"
            or record["result"] is not None
            or record["failure_code"] != "OPERATION_NOT_RUN_AFTER_PRE_FAILURE"
        ):
            _fail("SCHEMA", "operation must be not-run after PRE failure")
        return status, str(record["failure_code"])
    if status == "NOT_RUN":
        _fail("SCHEMA", "operation cannot be not-run after PRE success")
    if status == "FAILED":
        if record["result"] is not None:
            _fail("SCHEMA", "operation failure cannot retain a result")
        code = record["failure_code"]
        if type(code) is not str or _ERROR_CODE.fullmatch(code) is None:
            _fail("SCHEMA", "operation.failure_code is invalid")
        if not code.startswith("OPERATION_"):
            _fail("SCHEMA", "operation.failure_code has the wrong phase")
        return status, code
    if record["failure_code"] is not None or pre_observation is None:
        _fail("SCHEMA", "operation success has inconsistent fields")
    _validate_operation_result(
        record["result"],
        expected_input_sha256=str(pre_observation["observation_identity_sha256"]),
    )
    return status, None


def _source_registry_record() -> list[dict[str, str]]:
    return [
        {"member_id": member_id, "relative_path": relative_path}
        for member_id, relative_path in _SOURCE_MEMBERS
    ]


def _expected_failure_codes(
    *,
    pre_status: str,
    pre_failure: str | None,
    operation_status: str,
    operation_failure: str | None,
    post_status: str,
    post_failure: str | None,
    observations_equal: bool,
) -> list[str]:
    failures: list[str] = []
    if pre_status == "FAILED" and pre_failure is not None:
        failures.append(pre_failure)
    if operation_status in {"FAILED", "NOT_RUN"} and operation_failure is not None:
        failures.append(operation_failure)
    if post_status == "FAILED" and post_failure is not None:
        failures.append(post_failure)
    if pre_status == "SUCCEEDED" and post_status == "SUCCEEDED" and not observations_equal:
        failures.append("PRE_POST_LISTED_OBSERVATION_DRIFT")
    return failures


def _seal_body(body: Mapping[str, object]) -> dict[str, str]:
    return {
        "algorithm": "SHA-256",
        "body_sha256": _sha256(
            _SEAL_DOMAIN + _canonical_json_bytes(dict(body), label="attempt body")
        ),
        "domain": SCHEMA_VERSION,
    }


def _validate_record(value: object) -> dict[str, Any]:
    expected_keys = {
        "artifact_persistence_scope",
        "attempt_state",
        "diagnostic_scope",
        "failure_codes",
        "network_activity_scope",
        "operation",
        "post",
        "pre",
        "pre_post_listed_observation_equal",
        "registered_operation_fixed_by_module",
        "registered_operation_id",
        "schema_version",
        "seal",
        "source_observation_scope",
        "source_registry",
        "source_registry_fixed_by_module",
        "wall_clock_scope",
        *_FALSE_STATE_FIELDS,
    }
    record = _expect_keys(value, expected_keys, label="attempt artifact")
    if record["schema_version"] != SCHEMA_VERSION:
        _fail("SCHEMA", "schema version differs")
    if record["diagnostic_scope"] != _DIAGNOSTIC_SCOPE:
        _fail("SCHEMA", "diagnostic scope differs")
    if record["source_observation_scope"] != _SOURCE_OBSERVATION_SCOPE:
        _fail("SCHEMA", "source-observation scope differs")
    if record["network_activity_scope"] != _NETWORK_ACTIVITY_SCOPE:
        _fail("SCHEMA", "network-activity scope differs")
    if record["wall_clock_scope"] != _WALL_CLOCK_SCOPE:
        _fail("SCHEMA", "wall-clock scope differs")
    if record["artifact_persistence_scope"] != _ARTIFACT_PERSISTENCE_SCOPE:
        _fail("SCHEMA", "artifact-persistence scope differs")
    if record["registered_operation_id"] != REGISTERED_OPERATION_ID:
        _fail("SCHEMA", "registered operation identifier differs")
    if record["source_registry"] != _source_registry_record():
        _fail("SOURCE_REGISTRY", "source registry differs from module-owned order")
    if record["source_registry_fixed_by_module"] is not True:
        _fail("SCHEMA", "source registry fixed-state must be true")
    if record["registered_operation_fixed_by_module"] is not True:
        _fail("SCHEMA", "registered operation fixed-state must be true")
    for field in _FALSE_STATE_FIELDS:
        if record[field] is not False:
            _fail("AUTHORITY_STATE", f"{field} must remain false")

    pre_status, pre_observation, pre_failure = _validate_capture_phase(record["pre"], phase="PRE")
    operation_status, operation_failure = _validate_operation_phase(
        record["operation"],
        pre_status=pre_status,
        pre_observation=pre_observation,
    )
    post_status, post_observation, post_failure = _validate_capture_phase(
        record["post"], phase="POST"
    )
    observations_equal = bool(
        pre_observation is not None
        and post_observation is not None
        and pre_observation["observation_identity_sha256"]
        == post_observation["observation_identity_sha256"]
    )
    if type(record["pre_post_listed_observation_equal"]) is not bool:
        _fail("FIELD_TYPE", "pre/post equality state must be Boolean")
    if record["pre_post_listed_observation_equal"] is not observations_equal:
        _fail("REPLAY", "pre/post equality state does not replay")

    failures = _expected_failure_codes(
        pre_status=pre_status,
        pre_failure=pre_failure,
        operation_status=operation_status,
        operation_failure=operation_failure,
        post_status=post_status,
        post_failure=post_failure,
        observations_equal=observations_equal,
    )
    if record["failure_codes"] != failures:
        _fail("REPLAY", "failure-code sequence does not replay")
    expected_state = (
        OBSERVED_STATE
        if pre_status == operation_status == post_status == "SUCCEEDED" and observations_equal
        else FAILED_STATE
    )
    if record["attempt_state"] != expected_state:
        _fail("REPLAY", "attempt state does not replay")

    seal = _expect_keys(record["seal"], {"algorithm", "body_sha256", "domain"}, label="seal")
    if seal["algorithm"] != "SHA-256" or seal["domain"] != SCHEMA_VERSION:
        _fail("SEAL", "seal algorithm or domain differs")
    observed_seal = _checked_hex64(seal["body_sha256"], label="seal.body_sha256")
    body = dict(record)
    del body["seal"]
    if observed_seal != _seal_body(body)["body_sha256"]:
        _fail("SEAL", "attempt body digest does not replay")
    return record


@dataclass(frozen=True, slots=True)
class FH1RFC3161NonAuthorizingRuntimeBracketV02:
    """Immutable carrier whose bytes always undergo pure structural replay."""

    _exact_bytes: bytes
    _provenance: object


def _issue_artifact(body: dict[str, object]) -> FH1RFC3161NonAuthorizingRuntimeBracketV02:
    record = {**body, "seal": _seal_body(body)}
    raw = _canonical_json_bytes(record, label="attempt artifact")
    return load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(raw)


def execute_fh1_rfc3161_non_authorizing_runtime_bracket_v02() -> (
    FH1RFC3161NonAuthorizingRuntimeBracketV02
):
    """Run the one fixed diagnostic between bounded PRE and POST captures."""

    pre_observation: dict[str, object] | None = None
    post_observation: dict[str, object] | None = None
    pre_phase: dict[str, object]
    operation_phase: dict[str, object]
    post_phase: dict[str, object]

    try:
        try:
            candidate_pre = _capture_observation()
            _validate_observation(candidate_pre)
            pre_observation = candidate_pre
            pre_phase = {"failure_code": None, "observation": candidate_pre, "status": "SUCCEEDED"}
        except Exception as exc:
            pre_phase = {
                "failure_code": _phase_failure_code("PRE", exc),
                "observation": None,
                "status": "FAILED",
            }

        if pre_observation is None:
            operation_phase = {
                "failure_code": "OPERATION_NOT_RUN_AFTER_PRE_FAILURE",
                "result": None,
                "status": "NOT_RUN",
            }
        else:
            try:
                operation_result = _run_registered_operation(
                    str(pre_observation["observation_identity_sha256"])
                )
                _validate_operation_result(
                    operation_result,
                    expected_input_sha256=str(pre_observation["observation_identity_sha256"]),
                )
                operation_phase = {
                    "failure_code": None,
                    "result": operation_result,
                    "status": "SUCCEEDED",
                }
            except Exception as exc:
                operation_phase = {
                    "failure_code": _phase_failure_code("OPERATION", exc),
                    "result": None,
                    "status": "FAILED",
                }
    finally:
        try:
            candidate_post = _capture_observation()
            _validate_observation(candidate_post)
            post_observation = candidate_post
            post_phase = {
                "failure_code": None,
                "observation": candidate_post,
                "status": "SUCCEEDED",
            }
        except Exception as exc:
            post_phase = {
                "failure_code": _phase_failure_code("POST", exc),
                "observation": None,
                "status": "FAILED",
            }

    observations_equal = bool(
        pre_observation is not None
        and post_observation is not None
        and pre_observation["observation_identity_sha256"]
        == post_observation["observation_identity_sha256"]
    )
    failures = _expected_failure_codes(
        pre_status=str(pre_phase["status"]),
        pre_failure=(
            str(pre_phase["failure_code"]) if pre_phase["failure_code"] is not None else None
        ),
        operation_status=str(operation_phase["status"]),
        operation_failure=(
            str(operation_phase["failure_code"])
            if operation_phase["failure_code"] is not None
            else None
        ),
        post_status=str(post_phase["status"]),
        post_failure=(
            str(post_phase["failure_code"]) if post_phase["failure_code"] is not None else None
        ),
        observations_equal=observations_equal,
    )
    successful = (
        pre_phase["status"] == operation_phase["status"] == post_phase["status"] == "SUCCEEDED"
        and observations_equal
    )
    body: dict[str, object] = {
        "artifact_persistence_scope": _ARTIFACT_PERSISTENCE_SCOPE,
        "attempt_state": OBSERVED_STATE if successful else FAILED_STATE,
        "diagnostic_scope": _DIAGNOSTIC_SCOPE,
        "failure_codes": failures,
        "network_activity_scope": _NETWORK_ACTIVITY_SCOPE,
        "operation": operation_phase,
        "post": post_phase,
        "pre": pre_phase,
        "pre_post_listed_observation_equal": observations_equal,
        "registered_operation_fixed_by_module": True,
        "registered_operation_id": REGISTERED_OPERATION_ID,
        "schema_version": SCHEMA_VERSION,
        "source_observation_scope": _SOURCE_OBSERVATION_SCOPE,
        "source_registry": _source_registry_record(),
        "source_registry_fixed_by_module": True,
        "wall_clock_scope": _WALL_CLOCK_SCOPE,
        **{field: False for field in _FALSE_STATE_FIELDS},
    }
    return _issue_artifact(body)


def load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(
    exact_artifact_file_bytes: bytes,
) -> FH1RFC3161NonAuthorizingRuntimeBracketV02:
    """Purely load and replay exact artifact bytes without capture or operation."""

    raw = exact_artifact_file_bytes
    record = _strict_json(raw)
    _validate_record(record)
    return FH1RFC3161NonAuthorizingRuntimeBracketV02(raw, _PROVENANCE)


def _artifact_bytes(artifact: object) -> bytes:
    if type(artifact) is not FH1RFC3161NonAuthorizingRuntimeBracketV02:
        raise TypeError("artifact must have exact v0.2 runtime-bracket type")
    if artifact._provenance is not _PROVENANCE or type(artifact._exact_bytes) is not bytes:
        _fail("PROVENANCE", "artifact was not factory issued")
    record = _strict_json(artifact._exact_bytes)
    _validate_record(record)
    return artifact._exact_bytes


def get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02(
    artifact: FH1RFC3161NonAuthorizingRuntimeBracketV02,
) -> bytes:
    """Return exact bytes after a pure in-memory replay."""

    return _artifact_bytes(artifact)


def get_fh1_rfc3161_non_authorizing_runtime_bracket_record_v02(
    artifact: FH1RFC3161NonAuthorizingRuntimeBracketV02,
) -> Mapping[str, object]:
    """Return a recursively immutable record after a pure in-memory replay."""

    return _deep_freeze(_strict_json(_artifact_bytes(artifact)))  # type: ignore[return-value]


__all__ = [
    "FAILED_STATE",
    "FH1ExternalAnchorRFC3161RuntimeIdentityV02Error",
    "FH1RFC3161NonAuthorizingRuntimeBracketV02",
    "MAX_ARTIFACT_BYTES",
    "MAX_PYTHON_EXECUTABLE_BYTES",
    "MAX_SOURCE_FILE_BYTES",
    "MAX_SOURCE_TOTAL_BYTES",
    "OBSERVED_STATE",
    "REGISTERED_OPERATION_ID",
    "SCHEMA_VERSION",
    "execute_fh1_rfc3161_non_authorizing_runtime_bracket_v02",
    "get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02",
    "get_fh1_rfc3161_non_authorizing_runtime_bracket_record_v02",
    "load_fh1_rfc3161_non_authorizing_runtime_bracket_v02",
]
