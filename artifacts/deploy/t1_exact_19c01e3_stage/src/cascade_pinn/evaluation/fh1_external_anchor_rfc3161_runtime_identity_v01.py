"""Bounded, non-authorizing runtime identity receipt for F-H1 RFC 3161 work.

This module measures one deliberately fixed release/runtime layout twice.  It
records local software identity only.  It does not validate an RFC 3161 token,
does not authorize research execution, and cannot issue a ``VALID`` result.

The v0.1 receipt is intentionally tied to the current portable runtime lock,
which is DRAFT/HOLD and explicitly denies research execution.  A future
production validator needs a new admitted lock and a separate versioned API.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import re
import stat
import sys
import sysconfig
import unicodedata
from collections.abc import Mapping
from importlib.machinery import ModuleSpec
from types import MappingProxyType, ModuleType
from typing import Any

from cascade_pinn.evaluation import fh1_external_anchor_rfc3161_plan_v01 as plan_v01

SCHEMA_VERSION = "FH1-RFC3161-NONAUTH-RUNTIME-IDENTITY-RECEIPT-v0.1"
LAYOUT_ID = "FH1-RFC3161-RUNTIME-LAYOUT-v0.1"
RELEASE_MANIFEST_ID = "FH1-RFC3161-RELEASE-MANIFEST-v0.1"
RUNTIME_MANIFEST_ID = "FH1-RFC3161-RUNTIME-MANIFEST-v0.1"

MAX_FILE_BYTES = 128 * 1024 * 1024
MAX_TREE_FILES = 4096
MAX_TREE_ENTRIES = 8192
MAX_TREE_TOTAL_BYTES = 256 * 1024 * 1024
MAX_TREE_DEPTH = 24
MAX_CANONICAL_RECEIPT_BYTES = 2 * 1024 * 1024

_LOCK_SCHEMA = "COMMON_LINUX_PORTABLE_RUNTIME_LOCK-v0.2.1"
_LOCK_STATUS = "DRAFT_BYTES_FROZEN_NOT_STAGED"
_LOCK_ADMISSION = "HOLD"
_LOCK_BYTE_COUNT = 46993
_LOCK_SHA256 = "164f6ccbe231ae82a56ee37a3ae0ac1d19536b5d94ea462913aa4b6cb59f5786"
_LOCK_RELATIVE_PATH = "configs/environments/common_linux_portable_runtime_lock_v0.2.json"

_RELEASE_MEMBERS = (
    ("portable_runtime_lock", _LOCK_RELATIVE_PATH),
    (
        "rfc3161_plan_contract",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_plan_v01.py",
    ),
    (
        "rfc3161_request_contract",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_request_v01.py",
    ),
    (
        "rfc3161_evidence_contract",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_evidence_v01.py",
    ),
    (
        "rfc3161_response_semantic_contract",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_response_v01.py",
    ),
    (
        "rfc3161_runtime_identity_contract",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_runtime_identity_v01.py",
    ),
)

_PYTHON_EXECUTABLE_RELATIVE_PATH = "python/bin/python3.11"
_CP311_SITE_PACKAGES = "python/lib/python3.11/site-packages"
_CRYPTOGRAPHY_TREE_RELATIVE_PATH = f"{_CP311_SITE_PACKAGES}/cryptography"
_CRYPTOGRAPHY_DIST_INFO = f"{_CP311_SITE_PACKAGES}/cryptography-46.0.7.dist-info"
_CRYPTOGRAPHY_METADATA_RELATIVE_PATH = f"{_CRYPTOGRAPHY_DIST_INFO}/METADATA"
_CRYPTOGRAPHY_RECORD_RELATIVE_PATH = f"{_CRYPTOGRAPHY_DIST_INFO}/RECORD"
_OPENSSL_EXECUTABLE_RELATIVE_PATH = "openssl/bin/openssl"
_OPENSSL_CONFIG_ENTRY_RELATIVE_PATH = "openssl/config/openssl.cnf"
_OPENSSL_CONFIG_TREE_RELATIVE_PATH = "openssl/config"
_LIBCRYPTO_RELATIVE_PATH = "openssl/lib/libcrypto.so.3"
_LIBSSL_RELATIVE_PATH = "openssl/lib/libssl.so.3"
_OPENSSL_PROVIDER_TREE_RELATIVE_PATH = "openssl/lib/ossl-modules"
_RELEASE_MANIFEST_FILE_RELATIVE_PATH = "manifests/fh1_rfc3161_validator_release_manifest_v0.1.json"
_RUNTIME_MANIFEST_FILE_RELATIVE_PATH = "manifests/fh1_rfc3161_openssl_runtime_manifest_v0.1.json"
_VALIDATOR_SOURCE_ROLE = "rfc3161_response_semantic_contract"

_LOCATOR_PROVENANCE = object()
_RECEIPT_PROVENANCE = object()
_LOCATOR_SEAL_DOMAIN = b"FH1-RFC3161-RUNTIME-LOCATOR-v0.1\x00"
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_VERSION_TEXT = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+!_-]{0,63}\Z")


class FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(ValueError):
    """Raised when the fixed runtime identity cannot be reproduced exactly."""

    def __init__(self, code: str, message: str | None = None) -> None:
        if message is None:
            parsed_code, separator, parsed_message = code.partition(": ")
            self.code = parsed_code
            rendered = code if separator else f"{parsed_code}: runtime identity failure"
        else:
            self.code = code
            rendered = f"{code}: {message}"
        super().__init__(rendered)


def _fail(code: str, message: str) -> None:
    raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(code, message)


def _canonical_json_bytes(value: object) -> bytes:
    try:
        raw = (
            json.dumps(
                value,
                ensure_ascii=True,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
            + b"\n"
        )
    except (TypeError, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            "CANONICAL_JSON: receipt payload is not canonical-JSON encodable"
        ) from exc
    if not raw or len(raw) > MAX_CANONICAL_RECEIPT_BYTES:
        _fail("CANONICAL_JSON_SIZE", "canonical receipt bytes are outside the registered cap")
    return raw


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _duplicate_guard(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail("LOCK_DUPLICATE_KEY", f"portable lock repeats key {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    _fail("LOCK_NONFINITE_NUMBER", f"portable lock contains forbidden constant {value}")


def _strict_json_object(raw: bytes, *, label: str) -> dict[str, Any]:
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_duplicate_guard,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            f"LOCK_JSON: {label} is not strict UTF-8 JSON"
        ) from exc
    if type(value) is not dict:
        _fail("LOCK_JSON_SHAPE", f"{label} root is not an object")
    return value


def _has_reparse_attribute(value: os.stat_result) -> bool:
    attributes = getattr(value, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attributes & reparse_flag)


def _path_is_within(path: str, root: str) -> bool:
    try:
        return os.path.commonpath(
            (os.path.normcase(path), os.path.normcase(root))
        ) == os.path.normcase(root)
    except ValueError:
        return False


def _path_components(path: str) -> tuple[str, ...]:
    drive, tail = os.path.splitdrive(path)
    current = drive + os.sep if drive else os.sep
    result: list[str] = [current]
    if os.name == "nt":
        tail = tail.lstrip("/\\").replace("/", os.sep)
    else:
        tail = tail.lstrip("/")
    for component in tail.split(os.sep):
        if component:
            current = os.path.join(current, component)
            result.append(current)
    return tuple(result)


def _assert_no_link_or_reparse(path: str, *, label: str) -> None:
    for component in _path_components(path):
        try:
            measured = os.lstat(component)
        except (OSError, ValueError) as exc:
            raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
                f"PATH_UNREADABLE: {label} path component cannot be inspected"
            ) from exc
        if stat.S_ISLNK(measured.st_mode) or _has_reparse_attribute(measured):
            _fail("PATH_LINK_FORBIDDEN", f"{label} contains a symlink or reparse point")


def _normalized_absolute_root(value: object, *, label: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{label} must have exact type str")
    if (
        not value
        or "\x00" in value
        or "\r" in value
        or "\n" in value
        or unicodedata.normalize("NFC", value) != value
    ):
        _fail("ROOT_PATH_ENCODING", f"{label} is not a safe normalized path")
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            "ROOT_PATH_ENCODING: root path is not strict UTF-8"
        ) from exc
    if value.startswith(("\\\\", "//", "\\?\\", "\\.\\")):
        _fail("ROOT_PATH_DEVICE_OR_UNC", f"{label} cannot be a UNC or device path")
    if not os.path.isabs(value):
        _fail("ROOT_PATH_NOT_ABSOLUTE", f"{label} is not absolute")
    normalized = os.path.normpath(value)
    if normalized != value:
        _fail("ROOT_PATH_NOT_NORMALIZED", f"{label} is not lexically normalized")
    drive, tail = os.path.splitdrive(normalized)
    if os.name == "nt" and (not re.fullmatch(r"[A-Za-z]:", drive) or ":" in tail):
        _fail("ROOT_PATH_DEVICE_OR_ADS", f"{label} has a device or alternate-stream form")
    _assert_no_link_or_reparse(normalized, label=label)
    try:
        root_stat = os.lstat(normalized)
    except OSError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            f"ROOT_UNREADABLE: {label} cannot be inspected"
        ) from exc
    if not stat.S_ISDIR(root_stat.st_mode):
        _fail("ROOT_NOT_DIRECTORY", f"{label} is not a directory")
    try:
        realpath = os.path.realpath(normalized)
    except (OSError, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            f"ROOT_RESOLUTION: {label} cannot be resolved"
        ) from exc
    if os.path.normcase(realpath) != os.path.normcase(normalized):
        _fail("ROOT_RESOLUTION_DRIFT", f"{label} does not resolve to itself")
    return normalized


def _safe_relative_path(value: str) -> tuple[str, ...]:
    if (
        not value
        or value.startswith("/")
        or "\\" in value
        or "\x00" in value
        or "\r" in value
        or "\n" in value
        or unicodedata.normalize("NFC", value) != value
    ):
        _fail("FIXED_LAYOUT_PATH", "fixed layout contains an unsafe relative path")
    parts = tuple(value.split("/"))
    if any(part in ("", ".", "..") or ":" in part for part in parts):
        _fail("FIXED_LAYOUT_PATH", "fixed layout contains an unsafe path component")
    return parts


def _fixed_path(root: str, relative_path: str, *, label: str) -> str:
    candidate = os.path.normpath(os.path.join(root, *_safe_relative_path(relative_path)))
    if not _path_is_within(candidate, root) or candidate == root:
        _fail("FIXED_LAYOUT_ESCAPE", f"{label} escapes its registered root")
    _assert_no_link_or_reparse(candidate, label=label)
    return candidate


def _pread_exact(descriptor: int, byte_count: int, offset: int) -> bytes:
    result = bytearray()
    while len(result) < byte_count:
        remaining = byte_count - len(result)
        current = offset + len(result)
        try:
            if hasattr(os, "pread"):
                chunk = os.pread(descriptor, remaining, current)
            else:
                os.lseek(descriptor, current, os.SEEK_SET)
                chunk = os.read(descriptor, remaining)
        except OSError as exc:
            raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
                "FILE_READ: bounded descriptor read failed"
            ) from exc
        if not chunk:
            _fail("FILE_SHORT_READ", "bounded descriptor read ended early")
        result.extend(chunk)
    return bytes(result)


def _stat_signature(value: os.stat_result) -> tuple[int, ...]:
    return (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )


def _path_descriptor_signature(value: os.stat_result) -> tuple[int, ...]:
    if os.name == "nt":
        return (
            value.st_dev,
            value.st_ino,
            stat.S_IFMT(value.st_mode),
            value.st_size,
            value.st_mtime_ns,
            getattr(value, "st_file_attributes", 0),
            getattr(value, "st_reparse_tag", 0),
        )
    return (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )


def _revalidate_queued_directory(
    path: str,
    *,
    expected_stat: os.stat_result,
    role: str,
    phase: str,
) -> os.stat_result:
    try:
        measured = os.stat(path, follow_symlinks=False)
    except OSError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            f"TREE_DIRECTORY_STAT: {role} directory cannot be inspected {phase} scan"
        ) from exc
    if (
        not stat.S_ISDIR(measured.st_mode)
        or stat.S_ISLNK(measured.st_mode)
        or _has_reparse_attribute(measured)
    ):
        _fail(
            "TREE_DIRECTORY_TYPE",
            f"{role} queued directory is not a regular directory {phase} scan",
        )
    if _path_descriptor_signature(measured) != _path_descriptor_signature(expected_stat):
        _fail(
            "TREE_DIRECTORY_DRIFT",
            f"{role} queued directory identity changed {phase} scan",
        )
    return measured


def _read_stable_regular_file(
    path: str,
    *,
    label: str,
    maximum_bytes: int = MAX_FILE_BYTES,
    expected_stat: os.stat_result | None = None,
) -> bytes:
    if type(maximum_bytes) is not int or not 1 <= maximum_bytes <= MAX_FILE_BYTES:
        _fail("FILE_SIZE_LIMIT", f"{label} has an invalid effective byte cap")
    try:
        path_stat = os.stat(path, follow_symlinks=False)
    except (OSError, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            f"FILE_PATH_STAT: {label} path metadata cannot be inspected"
        ) from exc
    if (
        not stat.S_ISREG(path_stat.st_mode)
        or stat.S_ISLNK(path_stat.st_mode)
        or _has_reparse_attribute(path_stat)
    ):
        _fail("FILE_LINK_OR_TYPE", f"{label} is not a regular non-reparse file")
    if expected_stat is not None and _path_descriptor_signature(
        path_stat
    ) != _path_descriptor_signature(expected_stat):
        _fail("FILE_PATH_DRIFT", f"{label} path identity changed before open")
    flags = (
        os.O_RDONLY
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_BINARY", 0)
    )
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            f"FILE_OPEN: {label} descriptor open failed"
        ) from exc
    try:
        try:
            before = os.fstat(descriptor)
        except OSError as exc:
            raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
                "FILE_STAT: initial descriptor metadata read failed"
            ) from exc
        if not stat.S_ISREG(before.st_mode) or _has_reparse_attribute(before):
            _fail("FILE_NOT_REGULAR", f"{label} is not a regular non-reparse file")
        if _path_descriptor_signature(before) != _path_descriptor_signature(path_stat):
            _fail("FILE_PATH_DRIFT", f"{label} path identity changed before descriptor read")
        if before.st_size <= 0 or before.st_size > maximum_bytes:
            _fail("FILE_SIZE", f"{label} byte count is outside the registered cap")
        initial = _pread_exact(descriptor, before.st_size, 0)
        try:
            middle = os.fstat(descriptor)
        except OSError as exc:
            raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
                "FILE_STAT: middle descriptor metadata read failed"
            ) from exc
        final = _pread_exact(descriptor, before.st_size, 0)
        try:
            after = os.fstat(descriptor)
        except OSError as exc:
            raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
                "FILE_STAT: final descriptor metadata read failed"
            ) from exc
        if (
            _stat_signature(middle) != _stat_signature(before)
            or _stat_signature(after) != _stat_signature(before)
            or final != initial
        ):
            _fail("FILE_DRIFT", f"{label} changed during stable read")
        try:
            final_path_stat = os.stat(path, follow_symlinks=False)
        except (OSError, ValueError) as exc:
            raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
                f"FILE_PATH_STAT: {label} final path metadata cannot be inspected"
            ) from exc
        if _path_descriptor_signature(final_path_stat) != _path_descriptor_signature(path_stat):
            _fail("FILE_PATH_DRIFT", f"{label} path identity changed during descriptor read")
        return initial
    finally:
        try:
            os.close(descriptor)
        except OSError as exc:
            raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
                "FILE_CLOSE: descriptor close failed"
            ) from exc


def _file_record(root: str, *, role: str, relative_path: str) -> dict[str, object]:
    path = _fixed_path(root, relative_path, label=role)
    raw = _read_stable_regular_file(path, label=role)
    return {
        "role": role,
        "relative_path": relative_path,
        "byte_count": len(raw),
        "sha256": _sha256(raw),
    }


def _safe_entry_name(name: str) -> None:
    try:
        encoded = name.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            "TREE_ENTRY_NAME: runtime tree entry name is not strict UTF-8"
        ) from exc
    if (
        not name
        or len(encoded) > 1024
        or name in (".", "..")
        or "/" in name
        or "\\" in name
        or ":" in name
        or "\x00" in name
        or "\r" in name
        or "\n" in name
        or unicodedata.normalize("NFC", name) != name
        or any(
            unicodedata.category(character) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for character in name
        )
    ):
        _fail("TREE_ENTRY_NAME", "runtime tree contains an unsafe entry name")


def _tree_manifest(root: str, *, role: str, relative_path: str) -> dict[str, object]:
    tree_root = _fixed_path(root, relative_path, label=role)
    try:
        tree_stat = os.lstat(tree_root)
    except OSError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            f"TREE_UNREADABLE: {role} root cannot be inspected"
        ) from exc
    if (
        not stat.S_ISDIR(tree_stat.st_mode)
        or stat.S_ISLNK(tree_stat.st_mode)
        or _has_reparse_attribute(tree_stat)
    ):
        _fail("TREE_ROOT_TYPE", f"{role} root is not a regular directory")

    records: list[dict[str, object]] = []
    pending: list[tuple[str, tuple[str, ...], os.stat_result]] = [(tree_root, (), tree_stat)]
    entry_count = 0
    total_bytes = 0
    while pending:
        directory, relative_parts, expected_directory_stat = pending.pop()
        if len(relative_parts) > MAX_TREE_DEPTH:
            _fail("TREE_DEPTH", f"{role} exceeds the registered depth cap")
        before_scan = _revalidate_queued_directory(
            directory,
            expected_stat=expected_directory_stat,
            role=role,
            phase="before",
        )
        try:
            with os.scandir(directory) as scanner:
                entries = []
                for entry in scanner:
                    if entry_count >= MAX_TREE_ENTRIES:
                        _fail(
                            "TREE_ENTRY_COUNT",
                            f"{role} exceeds the registered entry-count cap",
                        )
                    _safe_entry_name(entry.name)
                    entries.append(entry)
                    entry_count += 1
        except OSError as exc:
            raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
                f"TREE_SCAN: {role} cannot be scanned"
            ) from exc
        _revalidate_queued_directory(
            directory,
            expected_stat=before_scan,
            role=role,
            phase="after",
        )
        entries.sort(key=lambda item: item.name.encode("utf-8"))
        for entry in entries:
            try:
                measured = os.stat(entry.path, follow_symlinks=False)
            except OSError as exc:
                raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
                    f"TREE_ENTRY_STAT: {role} entry cannot be inspected"
                ) from exc
            if stat.S_ISLNK(measured.st_mode) or _has_reparse_attribute(measured):
                _fail("TREE_LINK_FORBIDDEN", f"{role} contains a symlink or reparse point")
            parts = (*relative_parts, entry.name)
            if stat.S_ISDIR(measured.st_mode):
                pending.append((entry.path, parts, measured))
            elif stat.S_ISREG(measured.st_mode):
                if len(records) >= MAX_TREE_FILES:
                    _fail("TREE_FILE_COUNT", f"{role} exceeds the registered file-count cap")
                if measured.st_size <= 0 or measured.st_size > MAX_FILE_BYTES:
                    _fail("FILE_SIZE", f"{role}/{entry.name} byte count is outside the cap")
                remaining_tree_bytes = MAX_TREE_TOTAL_BYTES - total_bytes
                if remaining_tree_bytes <= 0 or measured.st_size > remaining_tree_bytes:
                    _fail("TREE_TOTAL_BYTES", f"{role} exceeds the registered byte cap")
                child_relative = "/".join(parts)
                raw = _read_stable_regular_file(
                    entry.path,
                    label=f"{role}/{child_relative}",
                    maximum_bytes=min(MAX_FILE_BYTES, remaining_tree_bytes),
                    expected_stat=measured,
                )
                total_bytes += len(raw)
                records.append(
                    {
                        "relative_path": child_relative,
                        "byte_count": len(raw),
                        "sha256": _sha256(raw),
                    }
                )
            else:
                _fail("TREE_ENTRY_TYPE", f"{role} contains a non-regular entry")
    records.sort(key=lambda item: str(item["relative_path"]).encode("utf-8"))
    if not records:
        _fail("TREE_EMPTY", f"{role} contains no regular files")
    records_raw = _canonical_json_bytes(records)
    return {
        "role": role,
        "relative_path": relative_path,
        "file_count": len(records),
        "total_bytes": total_bytes,
        "records_sha256": _sha256(records_raw),
        "records": records,
    }


def _release_manifest(release_root: str) -> dict[str, object]:
    records = [
        _file_record(release_root, role=role, relative_path=relative_path)
        for role, relative_path in _RELEASE_MEMBERS
    ]
    return {
        "manifest_id": RELEASE_MANIFEST_ID,
        "fixed_member_count": len(_RELEASE_MEMBERS),
        "records_sha256": _sha256(_canonical_json_bytes(records)),
        "records": records,
    }


def _metadata_version(raw: bytes) -> str:
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            "CRYPTOGRAPHY_METADATA_ENCODING: METADATA is not UTF-8"
        ) from exc
    names = [line[6:].strip() for line in text.splitlines() if line.startswith("Name: ")]
    versions = [line[9:].strip() for line in text.splitlines() if line.startswith("Version: ")]
    if names != ["cryptography"] or len(versions) != 1 or not _VERSION_TEXT.fullmatch(versions[0]):
        _fail("CRYPTOGRAPHY_METADATA_SHAPE", "METADATA lacks one exact package name/version")
    return versions[0]


def _actual_process_executable() -> tuple[str, str]:
    if os.name == "nt":
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            get_module_filename = kernel32.GetModuleFileNameW
            get_module_filename.argtypes = (
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                ctypes.c_uint32,
            )
            get_module_filename.restype = ctypes.c_uint32
            buffer = ctypes.create_unicode_buffer(32768)
            length = get_module_filename(None, buffer, len(buffer))
        except (AttributeError, OSError) as exc:
            raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
                "PYTHON_EXECUTABLE_IDENTITY_UNAVAILABLE: Windows process-image query failed"
            ) from exc
        if length == 0 or length >= len(buffer):
            _fail(
                "PYTHON_EXECUTABLE_IDENTITY_UNAVAILABLE",
                "Windows process-image query returned no bounded path",
            )
        executable = buffer.value
        identity_source = "WINDOWS_GET_MODULE_FILE_NAME_W"
    elif sys.platform.startswith("linux"):
        try:
            executable = os.readlink("/proc/self/exe")
        except OSError as exc:
            raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
                "PYTHON_EXECUTABLE_IDENTITY_UNAVAILABLE: Linux /proc/self/exe query failed"
            ) from exc
        identity_source = "LINUX_PROC_SELF_EXE"
    else:
        _fail(
            "PYTHON_EXECUTABLE_IDENTITY_UNAVAILABLE",
            "no registered OS process-image query exists for this platform",
        )
    if type(executable) is not str or not executable or not os.path.isabs(executable):
        _fail(
            "PYTHON_EXECUTABLE_IDENTITY_UNAVAILABLE",
            "OS process-image query returned a non-absolute path",
        )
    try:
        executable.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            "PYTHON_EXECUTABLE_PATH_ENCODING: process-image path is not strict UTF-8"
        ) from exc
    try:
        executable = os.path.normpath(os.path.realpath(executable))
    except (OSError, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            "PYTHON_EXECUTABLE_IDENTITY_UNAVAILABLE: OS process-image path normalization failed"
        ) from exc
    return executable, identity_source


def _path_identity_sha256(path: str, *, label: str) -> str:
    try:
        raw = os.path.normcase(os.path.realpath(path)).encode("utf-8", errors="strict")
    except (OSError, ValueError, UnicodeEncodeError) as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            f"PATH_IDENTITY: {label} cannot be normalized as strict UTF-8"
        ) from exc
    return _sha256(raw)


def _running_python_record() -> dict[str, object]:
    executable, identity_source = _actual_process_executable()
    _assert_no_link_or_reparse(executable, label="running Python executable")
    raw = _read_stable_regular_file(executable, label="running Python executable")
    try:
        reported_sys_executable_matches = (
            type(sys.executable) is str
            and os.path.isabs(sys.executable)
            and _path_identity_sha256(sys.executable, label="sys.executable claim")
            == _path_identity_sha256(executable, label="OS process image")
        )
    except FH1ExternalAnchorRFC3161RuntimeIdentityV01Error:
        reported_sys_executable_matches = False
    try:
        implementation = platform.python_implementation()
        version = platform.python_version()
        soabi = sysconfig.get_config_var("SOABI")
    except Exception as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            "PYTHON_RUNTIME_QUERY: running Python metadata query failed"
        ) from exc
    cache_tag = sys.implementation.cache_tag
    if (
        type(implementation) is not str
        or not implementation
        or type(version) is not str
        or not version
        or type(soabi) not in (str, type(None))
        or type(cache_tag) not in (str, type(None))
        or type(sys.byteorder) is not str
    ):
        _fail("PYTHON_RUNTIME_TYPE", "running Python metadata has an invalid type")
    return {
        "implementation": implementation,
        "version": version,
        "derived_abi": f"cp{sys.version_info.major}{sys.version_info.minor}",
        "cache_tag": cache_tag,
        "soabi": soabi,
        "byte_order": sys.byteorder,
        "executable_identity_source": identity_source,
        "reported_sys_executable_path_matches_process_image": reported_sys_executable_matches,
        "executable_realpath_sha256": _path_identity_sha256(executable, label="OS process image"),
        "executable_byte_count": len(raw),
        "executable_sha256": _sha256(raw),
    }


def _observed_origin_record(
    origin: object,
    *,
    tree_root: str,
    records_by_path: Mapping[str, Mapping[str, object]],
    expected_relative_path: str,
    label: str,
) -> dict[str, object]:
    if type(origin) is not str or not os.path.isabs(origin):
        return {
            "resolved": False,
            "expected_relative_path": expected_relative_path,
            "path_sha256": None,
            "relative_path": None,
            "within_layout_tree": False,
            "matches_manifest_record": False,
            "byte_count": None,
            "sha256": None,
        }
    if "\x00" in origin or "\r" in origin or "\n" in origin:
        _fail("OBSERVED_ORIGIN_PATH_ENCODING", f"{label} has an unsafe path")
    try:
        origin.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            f"OBSERVED_ORIGIN_PATH_ENCODING: {label} is not strict UTF-8"
        ) from exc
    _assert_no_link_or_reparse(origin, label=label)
    try:
        realpath = os.path.realpath(origin)
    except (OSError, ValueError) as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            f"OBSERVED_ORIGIN_RESOLUTION: {label} cannot be resolved"
        ) from exc
    if os.path.normcase(realpath) != os.path.normcase(os.path.normpath(origin)):
        _fail("OBSERVED_ORIGIN_RESOLUTION_DRIFT", f"{label} does not resolve to itself")
    raw = _read_stable_regular_file(realpath, label=label)
    within = _path_is_within(realpath, tree_root) and os.path.normcase(
        realpath
    ) != os.path.normcase(tree_root)
    relative: str | None = None
    manifest_matches = False
    if within:
        relative = os.path.relpath(realpath, tree_root).replace(os.sep, "/")
        manifest = records_by_path.get(relative)
        manifest_matches = bool(
            relative == expected_relative_path
            and manifest is not None
            and manifest.get("byte_count") == len(raw)
            and manifest.get("sha256") == _sha256(raw)
        )
    return {
        "resolved": True,
        "expected_relative_path": expected_relative_path,
        "path_sha256": _sha256(os.path.normcase(realpath).encode("utf-8", errors="strict")),
        "relative_path": relative,
        "within_layout_tree": within,
        "matches_manifest_record": manifest_matches,
        "byte_count": len(raw),
        "sha256": _sha256(raw),
    }


def _registered_module_origin(module: object, *, expected_name: str, label: str) -> str:
    namespace = vars(module) if type(module) is ModuleType else {}
    if (
        type(module) is not ModuleType
        or sys.modules.get(expected_name) is not module
        or type(namespace) is not dict
        or namespace.get("__name__") != expected_name
    ):
        _fail(
            "OBSERVED_CRYPTOGRAPHY_MODULE_IDENTITY",
            f"{label} is not the registered sys.modules module object",
        )
    specification = namespace.get("__spec__")
    file_origin = namespace.get("__file__")
    specification_namespace = vars(specification) if type(specification) is ModuleSpec else {}
    specification_origin = specification_namespace.get("origin")
    if (
        type(specification) is not ModuleSpec
        or specification_namespace.get("name") != expected_name
        or type(file_origin) is not str
        or type(specification_origin) is not str
        or not os.path.isabs(file_origin)
        or not os.path.isabs(specification_origin)
        or _path_identity_sha256(file_origin, label=f"{label} __file__")
        != _path_identity_sha256(specification_origin, label=f"{label} spec origin")
    ):
        _fail(
            "OBSERVED_CRYPTOGRAPHY_MODULE_ORIGIN",
            f"{label} module metadata lacks one consistent absolute origin",
        )
    return file_origin


def _cryptography_sys_modules_observation(
    runtime_root: str,
    *,
    tree_manifest: Mapping[str, object],
    rust_relative_path: str,
    layout_metadata_version: str,
) -> dict[str, object]:
    if type(sys.modules) is not dict:
        _fail(
            "SYS_MODULES_TYPE",
            "sys.modules is not the exact built-in registry mapping",
        )
    package = sys.modules.get("cryptography")
    rust_module = sys.modules.get("cryptography.hazmat.bindings._rust")
    tree_root = _fixed_path(
        runtime_root,
        _CRYPTOGRAPHY_TREE_RELATIVE_PATH,
        label="cryptography package tree",
    )
    records_by_path = {
        str(item["relative_path"]): item
        for item in tree_manifest["records"]  # type: ignore[index]
    }
    package_origin_path = (
        _registered_module_origin(
            package,
            expected_name="cryptography",
            label="observed cryptography package object",
        )
        if package is not None
        else None
    )
    rust_origin_path = (
        _registered_module_origin(
            rust_module,
            expected_name="cryptography.hazmat.bindings._rust",
            label="observed cryptography Rust-extension object",
        )
        if rust_module is not None
        else None
    )
    module_version = vars(package).get("__version__") if type(package) is ModuleType else None
    package_origin = _observed_origin_record(
        package_origin_path,
        tree_root=tree_root,
        records_by_path=records_by_path,
        expected_relative_path="__init__.py",
        label="observed cryptography package-origin metadata",
    )
    rust_origin = _observed_origin_record(
        rust_origin_path,
        tree_root=tree_root,
        records_by_path=records_by_path,
        expected_relative_path=rust_relative_path,
        label="observed cryptography Rust-origin metadata",
    )
    return {
        "observation_mode": "PASSIVE_SYS_MODULES_ONLY_NO_IMPORT",
        "package_module_object_registered": package is not None,
        "rust_module_object_registered": rust_module is not None,
        "all_required_module_objects_registered": package is not None and rust_module is not None,
        "registered_module_execution_established": False,
        "loaded_memory_attested": False,
        "observed_module_version": module_version,
        "observed_module_version_matches_layout_metadata": (
            type(module_version) is str and module_version == layout_metadata_version
        ),
        "package_origin": package_origin,
        "rust_origin": rust_origin,
    }


def _machine_profile() -> dict[str, object]:
    try:
        hostname_text = platform.node()
        processor_text = platform.processor()
        operating_system = platform.system()
        operating_system_release = platform.release()
        machine_architecture = platform.machine()
    except Exception as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            "MACHINE_PROFILE_QUERY: machine profile query failed"
        ) from exc
    if any(
        type(value) is not str
        for value in (
            hostname_text,
            processor_text,
            operating_system,
            operating_system_release,
            machine_architecture,
        )
    ):
        _fail("MACHINE_PROFILE_TYPE", "machine profile query returned non-text")
    try:
        encoded_profile_text = tuple(
            value.encode("utf-8", errors="strict")
            for value in (
                hostname_text,
                processor_text,
                operating_system,
                operating_system_release,
                machine_architecture,
            )
        )
    except UnicodeEncodeError as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            "MACHINE_PROFILE_ENCODING: machine profile text is not strict UTF-8"
        ) from exc
    hostname, processor, _, _, _ = encoded_profile_text
    profile = {
        "evidence_class": "LOCAL_PROCESS_DIAGNOSTIC_NOT_MACHINE_EQUIVALENCE",
        "operating_system": operating_system,
        "operating_system_release": operating_system_release,
        "machine_architecture": machine_architecture,
        "processor_text_sha256": _sha256(processor),
        "hostname_sha256": _sha256(hostname),
    }
    return {**profile, "profile_sha256": _sha256(_canonical_json_bytes(profile))}


def _portable_lock_summary(release_root: str) -> dict[str, object]:
    path = _fixed_path(release_root, _LOCK_RELATIVE_PATH, label="portable runtime lock")
    raw = _read_stable_regular_file(path, label="portable runtime lock")
    if len(raw) != _LOCK_BYTE_COUNT or _sha256(raw) != _LOCK_SHA256:
        _fail(
            "LOCK_FROZEN_FILE_IDENTITY",
            "portable lock bytes differ from the registered immutable DRAFT/HOLD artifact",
        )
    lock = _strict_json_object(raw, label="portable runtime lock")
    admission = lock.get("admission")
    target = lock.get("target_platform")
    closure = lock.get("distribution_closure")
    if type(admission) is not dict or type(target) is not dict or type(closure) is not dict:
        _fail("LOCK_REQUIRED_OBJECT", "portable lock lacks an exact required object")
    records = closure.get("records")
    if type(records) is not list:
        _fail("LOCK_DISTRIBUTION_CLOSURE", "portable lock distribution records are absent")
    cryptography_records = [
        item for item in records if type(item) is dict and item.get("name") == "cryptography"
    ]
    if len(cryptography_records) != 1:
        _fail("LOCK_CRYPTOGRAPHY_RECORD", "portable lock lacks one cryptography record")
    crypto = cryptography_records[0]
    required_exact = {
        "schema_version": _LOCK_SCHEMA,
        "status": _LOCK_STATUS,
        "formal_eligible": False,
        "research_execution_authorized": False,
    }
    if any(
        type(lock.get(key)) is not type(value) or lock.get(key) != value
        for key, value in required_exact.items()
    ):
        _fail(
            "LOCK_IN_PLACE_PROMOTION_FORBIDDEN", "v0.2.1 lock is not the registered DRAFT/HOLD form"
        )
    if (
        type(admission.get("decision")) is not str
        or admission.get("decision") != _LOCK_ADMISSION
        or admission.get("formal_eligible") is not False
        or admission.get("research_execution_authorized") is not False
        or admission.get("fail_closed") is not True
        or admission.get("in_place_status_promotion_allowed") is not False
    ):
        _fail("LOCK_ADMISSION", "portable lock admission is not exact fail-closed HOLD")
    for key in ("python_semver_exact", "python_abi", "operating_system", "machine_architecture"):
        if type(target.get(key)) is not str or not target[key]:
            _fail("LOCK_TARGET", f"portable lock target {key} is absent")
    if (
        type(crypto.get("version")) is not str
        or type(crypto.get("sha256")) is not str
        or not _HEX64.fullmatch(crypto["sha256"])
    ):
        _fail("LOCK_CRYPTOGRAPHY_RECORD", "portable lock cryptography identity is malformed")
    return {
        "schema_version": lock["schema_version"],
        "lock_id": lock.get("lock_id"),
        "lock_sha256": _sha256(raw),
        "status": lock["status"],
        "formal_eligible": False,
        "research_execution_authorized": False,
        "admission_decision": admission["decision"],
        "admission_fail_closed": True,
        "target_operating_system": target["operating_system"],
        "target_machine_architecture": target["machine_architecture"],
        "target_python_version": target["python_semver_exact"],
        "target_python_abi": target["python_abi"],
        "target_cryptography_version": crypto["version"],
        "target_cryptography_wheel_sha256": crypto["sha256"],
    }


def _runtime_manifest(runtime_root: str, *, lock: Mapping[str, object]) -> dict[str, object]:
    python_executable = _file_record(
        runtime_root,
        role="python_executable",
        relative_path=_PYTHON_EXECUTABLE_RELATIVE_PATH,
    )
    cryptography_tree = _tree_manifest(
        runtime_root,
        role="cryptography_package_tree",
        relative_path=_CRYPTOGRAPHY_TREE_RELATIVE_PATH,
    )
    cryptography_metadata = _file_record(
        runtime_root,
        role="cryptography_metadata",
        relative_path=_CRYPTOGRAPHY_METADATA_RELATIVE_PATH,
    )
    metadata_path = _fixed_path(
        runtime_root,
        _CRYPTOGRAPHY_METADATA_RELATIVE_PATH,
        label="cryptography metadata",
    )
    metadata_version = _metadata_version(
        _read_stable_regular_file(metadata_path, label="cryptography metadata")
    )
    cryptography_record = _file_record(
        runtime_root,
        role="cryptography_install_record",
        relative_path=_CRYPTOGRAPHY_RECORD_RELATIVE_PATH,
    )
    rust_origins = [
        item
        for item in cryptography_tree["records"]
        if re.fullmatch(
            r"hazmat/bindings/_rust(?:\.[A-Za-z0-9_]+)*\.(?:so|pyd)", str(item["relative_path"])
        )
    ]
    if len(rust_origins) != 1:
        _fail("CRYPTOGRAPHY_RUST_ORIGIN", "cryptography tree lacks one exact Rust extension")

    openssl_executable = _file_record(
        runtime_root,
        role="openssl_executable",
        relative_path=_OPENSSL_EXECUTABLE_RELATIVE_PATH,
    )
    openssl_config_entry = _file_record(
        runtime_root,
        role="openssl_config_entry",
        relative_path=_OPENSSL_CONFIG_ENTRY_RELATIVE_PATH,
    )
    openssl_config_closure = _tree_manifest(
        runtime_root,
        role="openssl_config_closure",
        relative_path=_OPENSSL_CONFIG_TREE_RELATIVE_PATH,
    )
    libcrypto = _file_record(
        runtime_root,
        role="openssl_libcrypto",
        relative_path=_LIBCRYPTO_RELATIVE_PATH,
    )
    libssl = _file_record(
        runtime_root,
        role="openssl_libssl",
        relative_path=_LIBSSL_RELATIVE_PATH,
    )
    provider_closure = _tree_manifest(
        runtime_root,
        role="openssl_provider_closure",
        relative_path=_OPENSSL_PROVIDER_TREE_RELATIVE_PATH,
    )

    running_python = _running_python_record()
    cryptography_observation = _cryptography_sys_modules_observation(
        runtime_root,
        tree_manifest=cryptography_tree,
        rust_relative_path=str(rust_origins[0]["relative_path"]),
        layout_metadata_version=metadata_version,
    )
    machine = _machine_profile()
    target_python_matches = (
        running_python["version"] == lock["target_python_version"]
        and running_python["derived_abi"] == lock["target_python_abi"]
    )
    layout_python_bytes_match = (
        python_executable["byte_count"] == running_python["executable_byte_count"]
        and python_executable["sha256"] == running_python["executable_sha256"]
    )
    layout_python_path = _fixed_path(
        runtime_root,
        _PYTHON_EXECUTABLE_RELATIVE_PATH,
        label="python executable",
    )
    layout_python_path_matches = (
        _path_identity_sha256(layout_python_path, label="layout Python executable")
        == running_python["executable_realpath_sha256"]
    )
    metadata_matches_lock = metadata_version == lock["target_cryptography_version"]
    observed_cryptography_version_matches_metadata = (
        cryptography_observation["observed_module_version"] == metadata_version
        and cryptography_observation["observed_module_version_matches_layout_metadata"] is True
    )
    observed_cryptography_origins_match = (
        cryptography_observation["package_origin"]["matches_manifest_record"] is True
        and cryptography_observation["rust_origin"]["matches_manifest_record"] is True
    )
    target_machine_matches = (
        machine["operating_system"] == lock["target_operating_system"]
        and machine["machine_architecture"] == lock["target_machine_architecture"]
    )
    components = {
        "machine_profile": machine,
        "python": {
            "layout_executable": python_executable,
            "running_process": running_python,
            "layout_executable_bytes_match_running_process": layout_python_bytes_match,
            "layout_executable_path_matches_running_process": layout_python_path_matches,
            "layout_executable_exactly_matches_running_process": (
                layout_python_bytes_match and layout_python_path_matches
            ),
            "running_process_matches_lock_target": target_python_matches,
        },
        "cryptography": {
            "package_tree": cryptography_tree,
            "metadata": cryptography_metadata,
            "install_record": cryptography_record,
            "metadata_version": metadata_version,
            "rust_extension": rust_origins[0],
            "sys_modules_observation": cryptography_observation,
            "metadata_version_matches_lock_target": metadata_matches_lock,
            "observed_module_version_matches_metadata": (
                observed_cryptography_version_matches_metadata
            ),
            "observed_module_origins_match_layout_manifest": (observed_cryptography_origins_match),
        },
        "openssl": {
            "executable": openssl_executable,
            "config_entry": openssl_config_entry,
            "config_closure": openssl_config_closure,
            "libcrypto": libcrypto,
            "libssl": libssl,
            "provider_closure": provider_closure,
            "python_ssl_module_observation_performed": False,
            "python_ssl_module_reported_openssl_version": None,
            "read_only_subprocess_probe_performed": False,
            "caller_supplied_argv_or_environment_accepted": False,
        },
        "machine_matches_lock_target": target_machine_matches,
    }
    return {
        "manifest_id": RUNTIME_MANIFEST_ID,
        "layout_id": LAYOUT_ID,
        "components_sha256": _sha256(_canonical_json_bytes(components)),
        "components": components,
    }


def _exact_canonical_manifest_file(
    root: str,
    *,
    role: str,
    relative_path: str,
    recomputed_manifest: Mapping[str, object],
) -> dict[str, object]:
    expected = _canonical_json_bytes(recomputed_manifest)
    path = _fixed_path(root, relative_path, label=role)
    observed = _read_stable_regular_file(path, label=role)
    if not observed.endswith(b"\n") or observed.endswith(b"\n\n"):
        _fail("MANIFEST_TERMINAL_LF", f"{role} lacks one terminal LF")
    if observed != expected:
        _fail("MANIFEST_RECOMPUTATION_MISMATCH", f"{role} differs from actual recomputation")
    return {
        "role": role,
        "relative_path": relative_path,
        "byte_count": len(observed),
        "sha256": _sha256(observed),
        "canonical_complete_file": True,
        "one_terminal_lf": True,
    }


def _comparison_record(declared: object, observed: object) -> dict[str, object]:
    return {
        "declared": declared,
        "observed": observed,
        "matches": type(declared) is type(observed) and declared == observed,
    }


def _profile_canonical_bytes(profile: object) -> bytes:
    if type(profile) is not plan_v01.FH1RFC3161ValidatorProfileV01:
        raise TypeError("profile must have exact type FH1RFC3161ValidatorProfileV01")
    try:
        return profile.canonical_json_bytes()
    except plan_v01.FH1ExternalAnchorRFC3161PlanV01Error as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            "PROFILE_SEAL", "validator profile is not intact"
        ) from exc


def _profile_comparison(
    profile: plan_v01.FH1RFC3161ValidatorProfileV01,
    *,
    capture: Mapping[str, object],
) -> dict[str, object]:
    profile_raw = _profile_canonical_bytes(profile)
    try:
        declared = dict(profile.bindings)
    except plan_v01.FH1ExternalAnchorRFC3161PlanV01Error as exc:
        raise FH1ExternalAnchorRFC3161RuntimeIdentityV01Error(
            "PROFILE_SEAL", "validator profile bindings are not intact"
        ) from exc
    release_records = {
        item["role"]: item
        for item in capture["release_manifest"]["records"]  # type: ignore[index]
    }
    source_record = release_records[_VALIDATOR_SOURCE_ROLE]
    runtime_components = capture["runtime_manifest"]["components"]  # type: ignore[index]
    openssl = runtime_components["openssl"]
    cryptography = runtime_components["cryptography"]
    python = runtime_components["python"]
    comparisons = {
        "validator_source_file_sha256": _comparison_record(
            declared["validator_source_file_sha256"], source_record["sha256"]
        ),
        "validator_release_manifest_file_sha256": _comparison_record(
            declared["validator_release_manifest_file_sha256"],
            capture["release_manifest_file"]["sha256"],  # type: ignore[index]
        ),
        "portable_runtime_lock_file_sha256": _comparison_record(
            declared["portable_runtime_lock_file_sha256"],
            capture["portable_lock"]["lock_sha256"],  # type: ignore[index]
        ),
        "openssl_runtime_manifest_file_sha256": _comparison_record(
            declared["openssl_runtime_manifest_file_sha256"],
            capture["runtime_manifest_file"]["sha256"],  # type: ignore[index]
        ),
        "openssl_executable_file_sha256": _comparison_record(
            declared["openssl_executable_file_sha256"], openssl["executable"]["sha256"]
        ),
        "openssl_config_file_sha256": _comparison_record(
            declared["openssl_config_file_sha256"], openssl["config_entry"]["sha256"]
        ),
        "openssl_version": _comparison_record(declared["openssl_version"], None),
        "cryptography_version": _comparison_record(
            declared["cryptography_version"], cryptography["metadata_version"]
        ),
        "python_version": _comparison_record(
            declared["python_version"], python["running_process"]["version"]
        ),
    }
    return {
        "profile_file_sha256": _sha256(profile_raw),
        "profile_replayed_from_factory_seal": True,
        "validator_source_role": _VALIDATOR_SOURCE_ROLE,
        "validator_source_is_complete_validator": False,
        "openssl_version_probe_performed": False,
        "comparisons": comparisons,
        "all_declared_fields_match": all(item["matches"] is True for item in comparisons.values()),
    }


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1RFC3161RuntimeLocatorV01(_FactoryArtifact):
    """Factory-issued roots for the one fixed v0.1 runtime layout."""

    __slots__ = ("_provenance", "_release_root", "_runtime_root", "_seal")

    @property
    def release_root(self) -> str:
        release_root, _ = _locator_parts(self)
        return release_root

    @property
    def runtime_root(self) -> str:
        _, runtime_root = _locator_parts(self)
        return runtime_root

    @property
    def layout_id(self) -> str:
        _locator_parts(self)
        return LAYOUT_ID


class FH1RFC3161NonAuthorizingRuntimeIdentityReceiptV01(_FactoryArtifact):
    """Sealed local software identity; never an execution or validity authorization."""

    __slots__ = ("_canonical_bytes", "_locator", "_profile", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        raw, _ = _receipt_parts(self)
        return bytes(raw)

    @property
    def sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def bindings(self) -> Mapping[str, object]:
        _, payload = _receipt_parts(self)
        qualification = payload["qualification"]
        return MappingProxyType(
            {
                "schema_version": payload["schema_version"],
                "production_qualified": qualification["production_qualified"],
                "authorization_issued": qualification["authorization_issued"],
                "cryptographic_validation_performed": qualification[
                    "cryptographic_validation_performed"
                ],
                "portable_lock_status": payload["portable_lock"]["status"],
                "portable_lock_admission": payload["portable_lock"]["admission_decision"],
                "release_manifest_sha256": payload["release_manifest_file"]["sha256"],
                "runtime_manifest_sha256": payload["runtime_manifest_file"]["sha256"],
                "validator_profile_sha256": payload["profile_comparison"]["profile_file_sha256"],
                "all_declared_profile_fields_match": payload["profile_comparison"][
                    "all_declared_fields_match"
                ],
                "locator_identity_sha256": _sha256(
                    _canonical_json_bytes(payload["locator_identity"])
                ),
                "machine_profile_sha256": payload["runtime_manifest"]["components"][
                    "machine_profile"
                ]["profile_sha256"],
                "pre_post_identity_equal": payload["pre_post_identity_equal"],
                "failure_codes": tuple(qualification["failure_codes"]),
            }
        )


def _locator_seal(release_root: str, runtime_root: str) -> str:
    return _sha256(
        _LOCATOR_SEAL_DOMAIN
        + release_root.encode("utf-8", errors="strict")
        + b"\x00"
        + runtime_root.encode("utf-8", errors="strict")
    )


def _locator_parts(locator: object) -> tuple[str, str]:
    if type(locator) is not FH1RFC3161RuntimeLocatorV01:
        raise TypeError("locator must have exact type FH1RFC3161RuntimeLocatorV01")
    if getattr(locator, "_provenance", None) is not _LOCATOR_PROVENANCE:
        _fail("LOCATOR_PROVENANCE", "runtime locator was not factory-issued")
    release_root = getattr(locator, "_release_root", None)
    runtime_root = getattr(locator, "_runtime_root", None)
    seal = getattr(locator, "_seal", None)
    if type(release_root) is not str or type(runtime_root) is not str or type(seal) is not str:
        _fail("LOCATOR_SEAL", "runtime locator seal is absent")
    expected_release = _normalized_absolute_root(release_root, label="release_root")
    expected_runtime = _normalized_absolute_root(runtime_root, label="runtime_root")
    if expected_release != release_root or expected_runtime != runtime_root:
        _fail("LOCATOR_SEAL", "runtime locator roots changed")
    if seal != _locator_seal(release_root, runtime_root):
        _fail("LOCATOR_SEAL", "runtime locator root-pair seal differs")
    if _path_is_within(release_root, runtime_root) or _path_is_within(runtime_root, release_root):
        _fail("LOCATOR_ROOT_OVERLAP", "release and runtime roots must not overlap")
    return release_root, runtime_root


def build_fh1_rfc3161_runtime_locator_v01(
    *,
    release_root: str,
    runtime_root: str,
) -> FH1RFC3161RuntimeLocatorV01:
    """Bind two absolute roots; all child paths remain fixed by this module."""

    normalized_release = _normalized_absolute_root(release_root, label="release_root")
    normalized_runtime = _normalized_absolute_root(runtime_root, label="runtime_root")
    if _path_is_within(normalized_release, normalized_runtime) or _path_is_within(
        normalized_runtime, normalized_release
    ):
        _fail("LOCATOR_ROOT_OVERLAP", "release and runtime roots must not overlap")
    locator = object.__new__(FH1RFC3161RuntimeLocatorV01)
    object.__setattr__(locator, "_release_root", normalized_release)
    object.__setattr__(locator, "_runtime_root", normalized_runtime)
    object.__setattr__(locator, "_seal", _locator_seal(normalized_release, normalized_runtime))
    object.__setattr__(locator, "_provenance", _LOCATOR_PROVENANCE)
    _locator_parts(locator)
    return locator


def _capture(locator: FH1RFC3161RuntimeLocatorV01) -> dict[str, object]:
    release_root, runtime_root = _locator_parts(locator)
    release_manifest = _release_manifest(release_root)
    portable_lock = _portable_lock_summary(release_root)
    runtime_manifest = _runtime_manifest(runtime_root, lock=portable_lock)
    release_manifest_file = _exact_canonical_manifest_file(
        release_root,
        role="validator_release_manifest_file",
        relative_path=_RELEASE_MANIFEST_FILE_RELATIVE_PATH,
        recomputed_manifest=release_manifest,
    )
    runtime_manifest_file = _exact_canonical_manifest_file(
        runtime_root,
        role="openssl_runtime_manifest_file",
        relative_path=_RUNTIME_MANIFEST_FILE_RELATIVE_PATH,
        recomputed_manifest=runtime_manifest,
    )
    capture = {
        "locator_identity": {
            "layout_id": LAYOUT_ID,
            "release_root_path_sha256": _sha256(
                os.path.normcase(release_root).encode("utf-8", errors="strict")
            ),
            "runtime_root_path_sha256": _sha256(
                os.path.normcase(runtime_root).encode("utf-8", errors="strict")
            ),
            "raw_paths_embedded": False,
        },
        "release_manifest": release_manifest,
        "release_manifest_file": release_manifest_file,
        "portable_lock": portable_lock,
        "runtime_manifest": runtime_manifest,
        "runtime_manifest_file": runtime_manifest_file,
    }
    return {**capture, "capture_sha256": _sha256(_canonical_json_bytes(capture))}


def _receipt_payload(
    locator: FH1RFC3161RuntimeLocatorV01,
    profile: plan_v01.FH1RFC3161ValidatorProfileV01,
) -> dict[str, object]:
    if type(profile) is not plan_v01.FH1RFC3161ValidatorProfileV01:
        raise TypeError("profile must have exact type FH1RFC3161ValidatorProfileV01")
    profile_raw_before = _profile_canonical_bytes(profile)
    before = _capture(locator)
    after = _capture(locator)
    profile_raw_after = _profile_canonical_bytes(profile)
    if _canonical_json_bytes(before) != _canonical_json_bytes(after):
        _fail("PRE_POST_IDENTITY_DRIFT", "release or runtime identity changed during capture")
    if profile_raw_before != profile_raw_after:
        _fail("PROFILE_DRIFT", "validator profile changed during runtime identity capture")
    lock = after["portable_lock"]
    runtime_components = after["runtime_manifest"]["components"]
    python_record = runtime_components["python"]
    crypto_record = runtime_components["cryptography"]
    profile_comparison = _profile_comparison(profile, capture=after)
    failure_codes = [
        "NON_AUTHORIZING_RECEIPT_BY_DESIGN",
        "PORTABLE_LOCK_DRAFT",
        "PORTABLE_LOCK_ADMISSION_HOLD",
        "PORTABLE_LOCK_NOT_FORMALLY_ELIGIBLE",
        "PORTABLE_LOCK_RESEARCH_EXECUTION_NOT_AUTHORIZED",
        "OPENSSL_READ_ONLY_PROBE_NOT_PERFORMED",
        "REGISTERED_COMPLETE_VALIDATOR_SOURCE_NOT_PRESENT",
        "PYTHON_ELF_LOADER_CLOSURE_NOT_VERIFIED",
        "CRYPTOGRAPHY_RECORD_NOT_REPLAYED",
        "OPENSSL_DYNAMIC_LIBRARY_CLOSURE_NOT_VERIFIED",
        "OPENSSL_CONFIG_INCLUDE_SEMANTICS_NOT_REPLAYED",
        "OPENSSL_PROVIDER_ACTIVATION_NOT_VERIFIED",
        "REGISTERED_PYTHON_MODULE_MEMORY_NOT_ATTESTED",
        "EXECUTING_RELEASE_CODE_MEMORY_NOT_ATTESTED",
        "COLLECTOR_IMPORT_GRAPH_PRECEDES_IDENTITY_CAPTURE",
        "RUNTIME_TREE_MOUNT_BOUNDARY_NOT_VERIFIED",
        "RUNTIME_TREE_HARDLINK_ALIASING_NOT_EXCLUDED",
        "VALIDATION_OPERATION_NOT_BRACKETED",
        "SAME_PRIVILEGE_MODIFY_RESTORE_NOT_EXCLUDED",
        "CMS_SIGNATURE_NOT_VALIDATED",
        "X509_PATH_REVOCATION_AND_TIME_NOT_VALIDATED",
    ]
    if runtime_components["machine_matches_lock_target"] is not True:
        failure_codes.append("MACHINE_PROFILE_DIFFERS_FROM_LOCK_TARGET")
    if not hasattr(os, "O_NOFOLLOW"):
        failure_codes.append("DESCRIPTOR_LEVEL_NOFOLLOW_OPEN_NOT_AVAILABLE")
    if python_record["layout_executable_exactly_matches_running_process"] is not True:
        failure_codes.append("LAYOUT_PYTHON_DIFFERS_FROM_RUNNING_PROCESS")
    if (
        python_record["running_process"]["reported_sys_executable_path_matches_process_image"]
        is not True
    ):
        failure_codes.append("SYS_EXECUTABLE_CLAIM_DIFFERS_FROM_PROCESS_IMAGE")
    if python_record["running_process_matches_lock_target"] is not True:
        failure_codes.append("RUNNING_PYTHON_DIFFERS_FROM_LOCK_TARGET")
    if crypto_record["metadata_version_matches_lock_target"] is not True:
        failure_codes.append("CRYPTOGRAPHY_METADATA_DIFFERS_FROM_LOCK_TARGET")
    if crypto_record["observed_module_version_matches_metadata"] is not True:
        failure_codes.append("OBSERVED_CRYPTOGRAPHY_DIFFERS_FROM_LAYOUT_METADATA")
    if crypto_record["observed_module_origins_match_layout_manifest"] is not True:
        failure_codes.append("OBSERVED_CRYPTOGRAPHY_ORIGINS_OUTSIDE_LAYOUT")
    if (
        crypto_record["sys_modules_observation"]["all_required_module_objects_registered"]
        is not True
    ):
        failure_codes.append("CRYPTOGRAPHY_SYS_MODULE_OBJECTS_NOT_OBSERVED")
    for field, comparison in profile_comparison["comparisons"].items():
        if comparison["matches"] is not True:
            failure_codes.append(f"PROFILE_{field.upper()}_MISMATCH")
    qualification = {
        "receipt_class": "LOCAL_SOFTWARE_IDENTITY_DIAGNOSTIC_ONLY",
        "production_qualified": False,
        "authorization_issued": False,
        "cryptographic_validation_performed": False,
        "research_execution_allowed": False,
        "machine_equivalence_established": False,
        "cross_machine_pooling_allowed": False,
        "failure_codes": failure_codes,
    }
    if (
        lock["status"] != _LOCK_STATUS
        or lock["admission_decision"] != _LOCK_ADMISSION
        or lock["formal_eligible"] is not False
        or lock["research_execution_authorized"] is not False
    ):
        _fail("LOCK_FAIL_CLOSED", "portable lock cannot support this non-authorizing receipt")
    return {
        "schema_version": SCHEMA_VERSION,
        "layout_id": LAYOUT_ID,
        "pre_capture_sha256": before["capture_sha256"],
        "post_capture_sha256": after["capture_sha256"],
        "pre_post_identity_equal": True,
        "locator_identity": after["locator_identity"],
        "release_manifest": after["release_manifest"],
        "portable_lock": lock,
        "runtime_manifest": after["runtime_manifest"],
        "release_manifest_file": after["release_manifest_file"],
        "runtime_manifest_file": after["runtime_manifest_file"],
        "profile_comparison": profile_comparison,
        "qualification": qualification,
    }


def recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01(
    *,
    locator: FH1RFC3161RuntimeLocatorV01,
    profile: plan_v01.FH1RFC3161ValidatorProfileV01,
) -> FH1RFC3161NonAuthorizingRuntimeIdentityReceiptV01:
    """Measure the fixed layout twice and issue an explicitly non-authorizing receipt."""

    if type(locator) is not FH1RFC3161RuntimeLocatorV01:
        raise TypeError("locator must have exact type FH1RFC3161RuntimeLocatorV01")
    if type(profile) is not plan_v01.FH1RFC3161ValidatorProfileV01:
        raise TypeError("profile must have exact type FH1RFC3161ValidatorProfileV01")
    raw = _canonical_json_bytes(_receipt_payload(locator, profile))
    receipt = object.__new__(FH1RFC3161NonAuthorizingRuntimeIdentityReceiptV01)
    object.__setattr__(receipt, "_canonical_bytes", raw)
    object.__setattr__(receipt, "_locator", locator)
    object.__setattr__(receipt, "_profile", profile)
    object.__setattr__(receipt, "_provenance", _RECEIPT_PROVENANCE)
    _receipt_parts(receipt)
    return receipt


def _receipt_parts(
    receipt: object,
) -> tuple[bytes, dict[str, object]]:
    if type(receipt) is not FH1RFC3161NonAuthorizingRuntimeIdentityReceiptV01:
        raise TypeError(
            "receipt must have exact type FH1RFC3161NonAuthorizingRuntimeIdentityReceiptV01"
        )
    if getattr(receipt, "_provenance", None) is not _RECEIPT_PROVENANCE:
        _fail("RECEIPT_PROVENANCE", "runtime identity receipt was not factory-issued")
    raw = getattr(receipt, "_canonical_bytes", None)
    locator = getattr(receipt, "_locator", None)
    profile = getattr(receipt, "_profile", None)
    if (
        type(raw) is not bytes
        or type(locator) is not FH1RFC3161RuntimeLocatorV01
        or type(profile) is not plan_v01.FH1RFC3161ValidatorProfileV01
    ):
        _fail("RECEIPT_SEAL", "runtime identity receipt seal is absent")
    expected_raw = _canonical_json_bytes(_receipt_payload(locator, profile))
    if raw != expected_raw:
        _fail("RECEIPT_SEAL", "runtime identity receipt differs from recomputed inputs")
    payload = _strict_json_object(raw, label="runtime identity receipt")
    if _canonical_json_bytes(payload) != raw:
        _fail("RECEIPT_ENCODING", "runtime identity receipt is not canonical JSON")
    return bytes(raw), payload


__all__ = [
    "FH1ExternalAnchorRFC3161RuntimeIdentityV01Error",
    "FH1RFC3161NonAuthorizingRuntimeIdentityReceiptV01",
    "FH1RFC3161RuntimeLocatorV01",
    "LAYOUT_ID",
    "RELEASE_MANIFEST_ID",
    "RUNTIME_MANIFEST_ID",
    "SCHEMA_VERSION",
    "build_fh1_rfc3161_runtime_locator_v01",
    "recompute_fh1_rfc3161_non_authorizing_runtime_identity_receipt_v01",
]
