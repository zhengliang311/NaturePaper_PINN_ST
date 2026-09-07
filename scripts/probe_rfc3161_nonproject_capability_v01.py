#!/usr/bin/env python3
"""Prepare and inspect a permanently non-project RFC 3161 probe request.

This utility does not implement or perform RFC 3161 or HTTP transport, and it
does not inspect a timestamp response.  Filesystem placement, including a remote
filesystem, is outside that claim.  ``prepare`` requests challenge and nonce
bytes through ``secrets.token_bytes`` and constructs an exact RFC 3161 request.
``inspect-request`` replays the retained bytes and can report at most
``REQUEST_STRUCTURE_MATCHED_UNVALIDATED``.  Neither command establishes timestamp
authenticity, an external time claim, project-artifact eligibility, or any
scientific result.

The formal command-line interface is POSIX-only and accepts only an isolated
``python -I -S -B /absolute/path/to/this-script`` execution.  The retained
metadata records a claimed non-project scope and a call to
``secrets.token_bytes``; it does not prove random freshness or byte origin.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import stat
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

PREPARE_SCHEMA_VERSION: Final = "RFC3161-NONPROJECT-PROBE-PREPARE-v0.1"
INSPECT_REQUEST_SCHEMA_VERSION: Final = "RFC3161-NONPROJECT-PROBE-REQUEST-INSPECTION-v0.1"
NONPROJECT_SCOPE: Final = "PERMANENT_NONPROJECT_CAPABILITY_ONLY"
PREPARED_STATE: Final = "REQUEST_PREPARED_UNVALIDATED"
STRUCTURE_MATCHED_STATE: Final = "REQUEST_STRUCTURE_MATCHED_UNVALIDATED"
RANDOM_GENERATION_API: Final = "secrets.token_bytes"

DOMAIN_SEPARATOR: Final = b"CASCADE-PINN/RFC3161/NONPROJECT-CAPABILITY-PROBE/v0.1\x00"
R45_CODESIGN_POLICY_OID: Final = "1.3.6.1.4.1.4146.2.3.2.2"
SHA256_OID: Final = "2.16.840.1.101.3.4.2.1"
CHALLENGE_OCTETS: Final = 32
NONCE_OCTETS: Final = 16
MAX_RANDOM_DRAWS: Final = 256

CHALLENGE_FILE: Final = "challenge.bin"
PREIMAGE_FILE: Final = "message_imprint_preimage.bin"
REQUEST_FILE: Final = "timestamp_request.tsq"
PREPARE_MANIFEST_FILE: Final = "prepare_manifest.json"
INSPECT_REQUEST_MANIFEST_FILE: Final = "inspect_request_manifest.json"

MAX_PREIMAGE_BYTES: Final = 256
MAX_REQUEST_BYTES: Final = 16 * 1024
MAX_MANIFEST_BYTES: Final = 64 * 1024
MAX_IMPLEMENTATION_BYTES: Final = 512 * 1024

DER_SEQUENCE: Final = 0x30
DER_INTEGER: Final = 0x02
DER_OBJECT_IDENTIFIER: Final = 0x06
DER_NULL: Final = 0x05
DER_OCTET_STRING: Final = 0x04
DER_BOOLEAN: Final = 0x01
DER_TRUE: Final = b"\xff"

_LOWER_HEX_32 = re.compile(r"[0-9a-f]{32}\Z", re.ASCII)
_UTC_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z\Z", re.ASCII)
_PREPARE_MEMBERS: Final = {
    CHALLENGE_FILE,
    PREIMAGE_FILE,
    REQUEST_FILE,
    PREPARE_MANIFEST_FILE,
}
_COMPLETED_MEMBERS: Final = {*_PREPARE_MEMBERS, INSPECT_REQUEST_MANIFEST_FILE}

_PREPARE_KEYS: Final = {
    "cert_req",
    "challenge_file",
    "challenge_octets",
    "challenge_sha256",
    "claimed_probe_scope",
    "domain_separator_ascii",
    "filesystem_permission_assessment",
    "fresh_random_generation_established",
    "message_imprint_algorithm_oid",
    "message_imprint_preimage_file",
    "message_imprint_preimage_octets",
    "message_imprint_preimage_sha256",
    "nonce_magnitude_hex",
    "nonce_magnitude_octets",
    "nonproject_origin_established",
    "non_authoritative_prepared_at_utc",
    "outcome",
    "prepare_manifest_body_sha256",
    "claimed_random_generation_api_called",
    "request_profile_implementation_file",
    "request_profile_implementation_file_sha256",
    "schema_version",
    "timestamp_request_der_file",
    "timestamp_request_der_octets",
    "timestamp_request_der_sha256",
    "tsa_policy_oid",
}

_INSPECT_REQUEST_KEYS: Final = {
    "challenge_sha256",
    "claimed_probe_scope",
    "cryptographic_verification_performed",
    "fresh_random_generation_established",
    "inspection_manifest_body_sha256",
    "message_imprint_preimage_sha256",
    "non_authoritative_inspected_at_utc",
    "nonproject_origin_established",
    "outcome",
    "prepare_manifest_sha256",
    "project_artifact_eligibility_assessed",
    "request_profile_implementation_file_sha256",
    "response_inspection_performed",
    "rfc3161_transport_performed",
    "schema_version",
    "timestamp_request_der_sha256",
    "tsa_policy_oid",
}


class NonprojectRFC3161ProbeError(RuntimeError):
    """Raised when non-project request-only evidence fails closed."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(value: object) -> bytes:
    try:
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
    except (RecursionError, TypeError, ValueError) as exc:
        raise NonprojectRFC3161ProbeError("probe metadata is not finite JSON") from exc


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise NonprojectRFC3161ProbeError(f"duplicate metadata key {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise NonprojectRFC3161ProbeError(f"non-finite metadata constant {value!r}")


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _require_canonical_utc(value: object, *, name: str) -> str:
    if type(value) is not str or _UTC_TIMESTAMP.fullmatch(value) is None:
        raise NonprojectRFC3161ProbeError(f"{name} is not canonical UTC")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
    except ValueError as exc:
        raise NonprojectRFC3161ProbeError(f"{name} is not a calendar timestamp") from exc
    if parsed.isoformat(timespec="microseconds").replace("+00:00", "Z") != value:
        raise NonprojectRFC3161ProbeError(f"{name} does not round-trip canonically")
    return value


def _require_posix_filesystem() -> None:
    if os.name != "posix":
        raise NonprojectRFC3161ProbeError(
            "formal non-project probe filesystem operations require POSIX"
        )
    if not hasattr(os, "O_DIRECTORY") or not hasattr(os, "O_NOFOLLOW"):
        raise NonprojectRFC3161ProbeError(
            "required POSIX directory-descriptor protections are unavailable"
        )


def _directory_open_flags() -> int:
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)


def _regular_open_flags() -> int:
    return os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)


def _identity(details: os.stat_result) -> tuple[int, int]:
    return details.st_dev, details.st_ino


def _stable_file_identity(details: os.stat_result) -> tuple[int, int, int, int, int]:
    return (
        details.st_dev,
        details.st_ino,
        details.st_size,
        details.st_mtime_ns,
        details.st_ctime_ns,
    )


def _absolute_parts(path: Path, *, name: str) -> tuple[str, ...]:
    try:
        raw = os.fspath(path)
        if type(raw) is not str or "\x00" in raw:
            raise ValueError
        absolute = os.path.abspath(raw)
        parts = Path(absolute).parts
    except (OSError, ValueError) as exc:
        raise NonprojectRFC3161ProbeError(f"cannot normalize {name}") from exc
    if not parts or parts[0] != "/":
        raise NonprojectRFC3161ProbeError(f"{name} is not an absolute POSIX path")
    return tuple(parts[1:])


def _test_race_barrier(_stage: str) -> None:
    """No-op hook used only by directed descriptor-binding race tests."""


class _BoundDirectory:
    __slots__ = ("_bindings", "_closed", "_fds", "_root_identity")

    def __init__(self, root_fd: int, root_identity: tuple[int, int]) -> None:
        self._fds = [root_fd]
        self._bindings: list[tuple[int, str, int, tuple[int, int]]] = []
        self._root_identity = root_identity
        self._closed = False

    @property
    def fd(self) -> int:
        if self._closed:
            raise NonprojectRFC3161ProbeError("directory descriptor is already closed")
        return self._fds[-1]

    def append(self, *, parent_fd: int, name: str, child_fd: int) -> None:
        try:
            details = os.fstat(child_fd)
        except OSError as exc:
            raise NonprojectRFC3161ProbeError("cannot inspect directory descriptor") from exc
        if not stat.S_ISDIR(details.st_mode):
            raise NonprojectRFC3161ProbeError("opened path component is not a directory")
        identity = _identity(details)
        self._fds.append(child_fd)
        self._bindings.append((parent_fd, name, child_fd, identity))

    def verify(self) -> None:
        if self._closed:
            raise NonprojectRFC3161ProbeError("directory descriptor is already closed")
        try:
            root = os.fstat(self._fds[0])
        except OSError as exc:
            raise NonprojectRFC3161ProbeError("cannot recheck root directory identity") from exc
        if not stat.S_ISDIR(root.st_mode) or _identity(root) != self._root_identity:
            raise NonprojectRFC3161ProbeError("root directory identity changed")
        for parent_fd, name, child_fd, expected in self._bindings:
            try:
                held = os.fstat(child_fd)
                named = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
            except OSError as exc:
                raise NonprojectRFC3161ProbeError("directory binding changed") from exc
            if (
                not stat.S_ISDIR(held.st_mode)
                or not stat.S_ISDIR(named.st_mode)
                or _identity(held) != expected
                or _identity(named) != expected
            ):
                raise NonprojectRFC3161ProbeError("directory binding changed")

    def close(self, *, suppress_error: bool = False) -> None:
        if self._closed:
            return
        self._closed = True
        first_error: OSError | None = None
        for descriptor in reversed(self._fds):
            try:
                os.close(descriptor)
            except OSError as exc:
                if first_error is None:
                    first_error = exc
        if first_error is not None and not suppress_error:
            raise NonprojectRFC3161ProbeError("cannot close directory descriptor") from first_error

    def __enter__(self) -> _BoundDirectory:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close(suppress_error=exc_type is not None)


def _open_directory_parts(parts: tuple[str, ...]) -> _BoundDirectory:
    _require_posix_filesystem()
    try:
        root_fd = os.open("/", _directory_open_flags())
        root_details = os.fstat(root_fd)
    except OSError as exc:
        raise NonprojectRFC3161ProbeError("cannot open POSIX root directory") from exc
    if not stat.S_ISDIR(root_details.st_mode):
        try:
            os.close(root_fd)
        except OSError:
            pass
        raise NonprojectRFC3161ProbeError("POSIX root descriptor is not a directory")
    tree = _BoundDirectory(root_fd, _identity(root_details))
    try:
        for component in parts:
            parent_fd = tree.fd
            child_fd: int | None = None
            try:
                named_before = os.stat(component, dir_fd=parent_fd, follow_symlinks=False)
                child_fd = os.open(component, _directory_open_flags(), dir_fd=parent_fd)
                opened = os.fstat(child_fd)
            except OSError as exc:
                if child_fd is not None:
                    try:
                        os.close(child_fd)
                    except OSError:
                        pass
                raise NonprojectRFC3161ProbeError("cannot open directory path component") from exc
            if (
                not stat.S_ISDIR(named_before.st_mode)
                or not stat.S_ISDIR(opened.st_mode)
                or _identity(named_before) != _identity(opened)
            ):
                try:
                    os.close(child_fd)
                except OSError:
                    pass
                raise NonprojectRFC3161ProbeError("directory path component identity differs")
            try:
                tree.append(parent_fd=parent_fd, name=component, child_fd=child_fd)
            except BaseException:
                try:
                    os.close(child_fd)
                except OSError:
                    pass
                raise
        tree.verify()
        return tree
    except BaseException:
        tree.close(suppress_error=True)
        raise


def _fsync_directory(descriptor: int) -> None:
    try:
        os.fsync(descriptor)
    except OSError as exc:
        raise NonprojectRFC3161ProbeError("cannot fsync fixed directory descriptor") from exc


def _new_bundle_directory(path: Path) -> _BoundDirectory:
    parts = _absolute_parts(path, name="bundle directory")
    if not parts:
        raise NonprojectRFC3161ProbeError("bundle directory must not be the POSIX root")
    tree = _open_directory_parts(parts[:-1])
    leaf = parts[-1]
    try:
        _test_race_barrier("prepare_parent_opened")
        tree.verify()
        parent_fd = tree.fd
        try:
            os.mkdir(leaf, mode=0o700, dir_fd=parent_fd)
        except FileExistsError:
            raise NonprojectRFC3161ProbeError(
                "bundle directory already exists; probe generations are never overwritten"
            ) from None
        except OSError as exc:
            raise NonprojectRFC3161ProbeError("cannot create bundle directory") from exc
        _fsync_directory(parent_fd)
        child_fd: int | None = None
        try:
            child_fd = os.open(leaf, _directory_open_flags(), dir_fd=parent_fd)
            os.fchmod(child_fd, 0o700)
        except OSError as exc:
            if child_fd is not None:
                try:
                    os.close(child_fd)
                except OSError:
                    pass
            raise NonprojectRFC3161ProbeError("cannot open created bundle directory") from exc
        assert child_fd is not None
        try:
            tree.append(parent_fd=parent_fd, name=leaf, child_fd=child_fd)
        except BaseException:
            try:
                os.close(child_fd)
            except OSError:
                pass
            raise
        _fsync_directory(tree.fd)
        _test_race_barrier("prepare_bundle_opened")
        tree.verify()
        _require_bundle_directory(tree)
        return tree
    except BaseException:
        tree.close(suppress_error=True)
        raise


def _open_bundle_directory(path: Path) -> _BoundDirectory:
    parts = _absolute_parts(path, name="bundle directory")
    if not parts:
        raise NonprojectRFC3161ProbeError("bundle directory must not be the POSIX root")
    tree = _open_directory_parts(parts)
    try:
        _test_race_barrier("inspect_bundle_opened")
        tree.verify()
        _require_bundle_directory(tree)
        return tree
    except BaseException:
        tree.close(suppress_error=True)
        raise


def _require_bundle_directory(bundle: _BoundDirectory) -> None:
    try:
        details = os.fstat(bundle.fd)
    except OSError as exc:
        raise NonprojectRFC3161ProbeError("cannot inspect bundle directory") from exc
    if not stat.S_ISDIR(details.st_mode):
        raise NonprojectRFC3161ProbeError("bundle descriptor is not a directory")
    if stat.S_IMODE(details.st_mode) != 0o700:
        raise NonprojectRFC3161ProbeError("POSIX bundle directory mode is not exact 0700")


def _member_names(bundle: _BoundDirectory, *, name: str) -> set[str]:
    try:
        with os.scandir(bundle.fd) as entries:
            return {entry.name for entry in entries}
    except OSError as exc:
        raise NonprojectRFC3161ProbeError(f"cannot enumerate {name}") from exc


def _require_prepare_members(bundle: _BoundDirectory) -> None:
    if _member_names(bundle, name="bundle directory") != _PREPARE_MEMBERS:
        raise NonprojectRFC3161ProbeError(
            "bundle member set differs from the four-file prepare profile"
        )


def _require_completed_members(bundle: _BoundDirectory) -> None:
    if _member_names(bundle, name="completed bundle") != _COMPLETED_MEMBERS:
        raise NonprojectRFC3161ProbeError(
            "bundle member set differs from the five-file inspected profile"
        )


def _read_bounded_regular_at(
    directory_fd: int,
    member: str,
    *,
    maximum: int,
    name: str,
    require_artifact_mode: bool = True,
) -> bytes:
    descriptor: int | None = None
    try:
        named_before = os.stat(member, dir_fd=directory_fd, follow_symlinks=False)
        descriptor = os.open(member, _regular_open_flags(), dir_fd=directory_fd)
    except FileNotFoundError:
        raise NonprojectRFC3161ProbeError(f"{name} is absent") from None
    except OSError as exc:
        raise NonprojectRFC3161ProbeError(f"cannot open {name}") from exc
    try:
        try:
            before = os.fstat(descriptor)
        except OSError as exc:
            raise NonprojectRFC3161ProbeError(f"cannot inspect {name}") from exc
        if (
            not stat.S_ISREG(named_before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or _identity(named_before) != _identity(before)
        ):
            raise NonprojectRFC3161ProbeError(f"{name} is not a fixed regular file")
        if before.st_nlink != 1:
            raise NonprojectRFC3161ProbeError(f"{name} must have exactly one filesystem link")
        if require_artifact_mode and stat.S_IMODE(before.st_mode) != 0o600:
            raise NonprojectRFC3161ProbeError(f"POSIX {name} mode is not exact 0600")
        if before.st_size < 0 or before.st_size > maximum:
            raise NonprojectRFC3161ProbeError(f"{name} exceeds its byte cap")
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining:
            try:
                chunk = os.read(descriptor, min(64 * 1024, remaining))
            except OSError as exc:
                raise NonprojectRFC3161ProbeError(f"cannot read {name}") from exc
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        raw = b"".join(chunks)
        try:
            after = os.fstat(descriptor)
            named_after = os.stat(member, dir_fd=directory_fd, follow_symlinks=False)
        except OSError as exc:
            raise NonprojectRFC3161ProbeError(f"cannot recheck {name}") from exc
        if len(raw) > maximum:
            raise NonprojectRFC3161ProbeError(f"{name} exceeds its byte cap")
        if (
            _stable_file_identity(before) != _stable_file_identity(after)
            or _identity(named_after) != _identity(after)
            or not stat.S_ISREG(named_after.st_mode)
            or len(raw) != after.st_size
        ):
            raise NonprojectRFC3161ProbeError(f"{name} changed while being read")
        return raw
    finally:
        if descriptor is not None:
            active_exception = sys.exc_info()[0] is not None
            try:
                os.close(descriptor)
            except OSError as exc:
                if not active_exception:
                    raise NonprojectRFC3161ProbeError(f"cannot close {name}") from exc


def _implementation_bytes() -> bytes:
    path = Path(__file__)
    if not path.is_absolute():
        raise NonprojectRFC3161ProbeError("request-profile implementation path is not absolute")
    parts = _absolute_parts(path, name="request-profile implementation")
    if not parts:
        raise NonprojectRFC3161ProbeError("request-profile implementation path is invalid")
    with _open_directory_parts(parts[:-1]) as parent:
        raw = _read_bounded_regular_at(
            parent.fd,
            parts[-1],
            maximum=MAX_IMPLEMENTATION_BYTES,
            name="request-profile implementation",
            require_artifact_mode=False,
        )
        parent.verify()
        return raw


def _unlink_created_member(
    directory_fd: int,
    member: str,
    expected_identity: tuple[int, int] | None,
) -> None:
    if expected_identity is None:
        return
    try:
        observed = os.stat(member, dir_fd=directory_fd, follow_symlinks=False)
        if _identity(observed) == expected_identity and stat.S_ISREG(observed.st_mode):
            os.unlink(member, dir_fd=directory_fd)
            os.fsync(directory_fd)
    except OSError:
        return


def _write_exclusive_at(directory_fd: int, member: str, raw: bytes) -> None:
    if type(raw) is not bytes:
        raise TypeError("published probe artifact must have exact type bytes")
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    descriptor: int | None = None
    created_identity: tuple[int, int] | None = None
    failure: BaseException | None = None
    try:
        descriptor = os.open(member, flags, 0o600, dir_fd=directory_fd)
        details = os.fstat(descriptor)
        if not stat.S_ISREG(details.st_mode) or details.st_nlink != 1:
            raise NonprojectRFC3161ProbeError("new probe artifact is not a unique regular file")
        created_identity = _identity(details)
        os.fchmod(descriptor, 0o600)
        offset = 0
        while offset < len(raw):
            written = os.write(descriptor, raw[offset:])
            if written <= 0:
                raise OSError
            offset += written
        os.fsync(descriptor)
        after = os.fstat(descriptor)
        named = os.stat(member, dir_fd=directory_fd, follow_symlinks=False)
        if (
            _identity(after) != created_identity
            or _identity(named) != created_identity
            or not stat.S_ISREG(named.st_mode)
            or after.st_size != len(raw)
            or stat.S_IMODE(after.st_mode) != 0o600
        ):
            raise NonprojectRFC3161ProbeError("new probe artifact identity differs")
    except FileExistsError:
        failure = NonprojectRFC3161ProbeError(
            f"{member} already exists; probe evidence is never overwritten"
        )
    except NonprojectRFC3161ProbeError as exc:
        failure = exc
    except OSError as exc:
        failure = NonprojectRFC3161ProbeError("cannot publish probe artifact")
        failure.__cause__ = exc
    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError as exc:
                if failure is None:
                    failure = NonprojectRFC3161ProbeError("cannot close probe artifact")
                    failure.__cause__ = exc
        if failure is not None:
            _unlink_created_member(directory_fd, member, created_identity)
    if failure is not None:
        raise failure


def _fresh_random_octets(count: int, *, name: str, require_nonzero_leading: bool) -> bytes:
    for _ in range(MAX_RANDOM_DRAWS):
        try:
            candidate = secrets.token_bytes(count)
        except Exception as exc:
            raise NonprojectRFC3161ProbeError("secrets API call failed") from exc
        if type(candidate) is not bytes or len(candidate) != count:
            raise NonprojectRFC3161ProbeError(f"secrets API returned a malformed {name}")
        if not require_nonzero_leading or candidate[0] != 0:
            return candidate
    raise NonprojectRFC3161ProbeError(f"secrets API did not return a positive {count}-octet {name}")


def _der_length(length: int) -> bytes:
    if type(length) is not int or length < 0:
        raise NonprojectRFC3161ProbeError("DER content length is invalid")
    if length < 0x80:
        return bytes((length,))
    encoded = length.to_bytes((length.bit_length() + 7) // 8, "big")
    if len(encoded) > 4:
        raise NonprojectRFC3161ProbeError("DER content length is too large")
    return bytes((0x80 | len(encoded),)) + encoded


def _der_tlv(tag: int, content: bytes) -> bytes:
    if type(tag) is not int or not 0 <= tag <= 0xFF or type(content) is not bytes:
        raise TypeError("DER tag/content types differ")
    return bytes((tag,)) + _der_length(len(content)) + content


def _base128(value: int) -> bytes:
    if value < 0:
        raise NonprojectRFC3161ProbeError("OID arc is negative")
    encoded = [value & 0x7F]
    value >>= 7
    while value:
        encoded.append(0x80 | (value & 0x7F))
        value >>= 7
    return bytes(reversed(encoded))


def _oid_content(text: str) -> bytes:
    if type(text) is not str:
        raise TypeError("OID must have exact type str")
    try:
        arcs = tuple(int(part) for part in text.split("."))
    except ValueError as exc:
        raise NonprojectRFC3161ProbeError("OID contains a non-integer arc") from exc
    if len(arcs) < 2 or arcs[0] not in {0, 1, 2} or arcs[1] < 0:
        raise NonprojectRFC3161ProbeError("OID root is invalid")
    if arcs[0] < 2 and arcs[1] > 39:
        raise NonprojectRFC3161ProbeError("OID second arc exceeds its root")
    return b"".join((_base128(40 * arcs[0] + arcs[1]), *(_base128(x) for x in arcs[2:])))


def _positive_integer_content(magnitude: bytes) -> bytes:
    if type(magnitude) is not bytes or not magnitude or magnitude[0] == 0:
        raise NonprojectRFC3161ProbeError("positive INTEGER magnitude is not minimal")
    return (b"\x00" if magnitude[0] & 0x80 else b"") + magnitude


def _timestamp_request_der(*, message_imprint: bytes, nonce: bytes) -> bytes:
    if type(message_imprint) is not bytes or len(message_imprint) != 32:
        raise NonprojectRFC3161ProbeError("message imprint is not exactly 32 bytes")
    algorithm = _der_tlv(
        DER_SEQUENCE,
        _der_tlv(DER_OBJECT_IDENTIFIER, _oid_content(SHA256_OID)) + _der_tlv(DER_NULL, b""),
    )
    imprint = _der_tlv(
        DER_SEQUENCE,
        algorithm + _der_tlv(DER_OCTET_STRING, message_imprint),
    )
    return _der_tlv(
        DER_SEQUENCE,
        b"".join(
            (
                _der_tlv(DER_INTEGER, b"\x01"),
                imprint,
                _der_tlv(DER_OBJECT_IDENTIFIER, _oid_content(R45_CODESIGN_POLICY_OID)),
                _der_tlv(DER_INTEGER, _positive_integer_content(nonce)),
                _der_tlv(DER_BOOLEAN, DER_TRUE),
            )
        ),
    )


class _DERReader:
    __slots__ = ("_position", "_raw")

    def __init__(self, raw: bytes) -> None:
        self._raw = raw
        self._position = 0

    def read(self, tag: int, *, name: str) -> bytes:
        if self._position >= len(self._raw) or self._raw[self._position] != tag:
            raise NonprojectRFC3161ProbeError(f"{name} DER tag is absent or unexpected")
        self._position += 1
        if self._position >= len(self._raw):
            raise NonprojectRFC3161ProbeError(f"{name} DER length is absent")
        first = self._raw[self._position]
        self._position += 1
        if first < 0x80:
            length = first
        else:
            count = first & 0x7F
            if count == 0 or count > 4 or self._position + count > len(self._raw):
                raise NonprojectRFC3161ProbeError(f"{name} DER length is invalid")
            encoded = self._raw[self._position : self._position + count]
            self._position += count
            if encoded[0] == 0:
                raise NonprojectRFC3161ProbeError(f"{name} DER length is non-minimal")
            length = int.from_bytes(encoded, "big")
            if length < 0x80:
                raise NonprojectRFC3161ProbeError(f"{name} DER length is non-minimal")
        end = self._position + length
        if end > len(self._raw):
            raise NonprojectRFC3161ProbeError(f"{name} DER content is truncated")
        content = self._raw[self._position : end]
        self._position = end
        return content

    def require_end(self, *, name: str) -> None:
        if self._position != len(self._raw):
            raise NonprojectRFC3161ProbeError(f"{name} has trailing DER content")


def _integer_magnitude(content: bytes, *, name: str) -> bytes:
    if not content or content[0] & 0x80:
        raise NonprojectRFC3161ProbeError(f"{name} INTEGER is empty or negative")
    if content[0] == 0:
        if len(content) == 1 or not content[1] & 0x80:
            raise NonprojectRFC3161ProbeError(f"{name} INTEGER has a redundant zero")
        content = content[1:]
    if not content or not any(content):
        raise NonprojectRFC3161ProbeError(f"{name} INTEGER is not positive")
    return content


def _parse_timestamp_request_der(raw: bytes) -> tuple[bytes, bytes]:
    if type(raw) is not bytes or not raw or len(raw) > MAX_REQUEST_BYTES:
        raise NonprojectRFC3161ProbeError("timestamp request is empty or exceeds its cap")
    root = _DERReader(raw)
    sequence = _DERReader(root.read(DER_SEQUENCE, name="TimeStampReq"))
    root.require_end(name="TimeStampReq")
    if sequence.read(DER_INTEGER, name="version") != b"\x01":
        raise NonprojectRFC3161ProbeError("TimeStampReq version differs from v1")
    message_imprint = _DERReader(sequence.read(DER_SEQUENCE, name="messageImprint"))
    algorithm = _DERReader(message_imprint.read(DER_SEQUENCE, name="hashAlgorithm"))
    if algorithm.read(DER_OBJECT_IDENTIFIER, name="algorithm OID") != _oid_content(SHA256_OID):
        raise NonprojectRFC3161ProbeError("message-imprint algorithm differs")
    if algorithm.read(DER_NULL, name="algorithm NULL") != b"":
        raise NonprojectRFC3161ProbeError("message-imprint parameters differ")
    algorithm.require_end(name="hashAlgorithm")
    imprint = message_imprint.read(DER_OCTET_STRING, name="hashedMessage")
    message_imprint.require_end(name="messageImprint")
    if len(imprint) != 32:
        raise NonprojectRFC3161ProbeError("hashedMessage is not exactly 32 bytes")
    if sequence.read(DER_OBJECT_IDENTIFIER, name="reqPolicy") != _oid_content(
        R45_CODESIGN_POLICY_OID
    ):
        raise NonprojectRFC3161ProbeError("reqPolicy differs from fixed R45 CodeSign policy")
    nonce = _integer_magnitude(sequence.read(DER_INTEGER, name="nonce"), name="nonce")
    if len(nonce) != NONCE_OCTETS:
        raise NonprojectRFC3161ProbeError("nonce magnitude is not exactly 16 octets")
    if sequence.read(DER_BOOLEAN, name="certReq") != DER_TRUE:
        raise NonprojectRFC3161ProbeError("certReq is not exact DER TRUE")
    sequence.require_end(name="TimeStampReq")
    rebuilt = _timestamp_request_der(message_imprint=imprint, nonce=nonce)
    if rebuilt != raw:
        raise NonprojectRFC3161ProbeError("timestamp request is not canonical DER")
    return imprint, nonce


def _build_request(*, preimage: bytes, nonce: bytes) -> bytes:
    if type(preimage) is not bytes or not preimage.startswith(DOMAIN_SEPARATOR):
        raise NonprojectRFC3161ProbeError("non-project message-imprint preimage is malformed")
    if type(nonce) is not bytes or len(nonce) != NONCE_OCTETS or nonce[0] == 0:
        raise NonprojectRFC3161ProbeError("nonce is not a 16-octet positive magnitude")
    raw = _timestamp_request_der(
        message_imprint=hashlib.sha256(preimage).digest(),
        nonce=nonce,
    )
    imprint, parsed_nonce = _parse_timestamp_request_der(raw)
    if imprint != hashlib.sha256(preimage).digest() or parsed_nonce != nonce:
        raise NonprojectRFC3161ProbeError("generated timestamp request bindings differ")
    return raw


def _seal_manifest(body: dict[str, object], *, digest_key: str) -> bytes:
    if digest_key in body:
        raise NonprojectRFC3161ProbeError("manifest digest field is already present")
    payload = dict(body)
    payload[digest_key] = _sha256(_canonical_json_bytes(body))
    raw = _canonical_json_bytes(payload)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise NonprojectRFC3161ProbeError("probe manifest exceeds its byte cap")
    return raw


def _load_prepare_manifest(raw: bytes) -> dict[str, Any]:
    if (
        not raw
        or len(raw) > MAX_MANIFEST_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise NonprojectRFC3161ProbeError(
            "prepare manifest must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except NonprojectRFC3161ProbeError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise NonprojectRFC3161ProbeError("prepare manifest is invalid JSON") from exc
    if type(value) is not dict or set(value) != _PREPARE_KEYS:
        raise NonprojectRFC3161ProbeError("prepare manifest has an unexpected schema")
    if _canonical_json_bytes(value) != raw:
        raise NonprojectRFC3161ProbeError("prepare manifest is not canonical JSON")
    digest = value["prepare_manifest_body_sha256"]
    if type(digest) is not str or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise NonprojectRFC3161ProbeError("prepare manifest body digest is malformed")
    body = dict(value)
    del body["prepare_manifest_body_sha256"]
    if _sha256(_canonical_json_bytes(body)) != digest:
        raise NonprojectRFC3161ProbeError("prepare manifest body digest differs")
    return value


def _load_inspection_manifest(raw: bytes) -> dict[str, Any]:
    if (
        not raw
        or len(raw) > MAX_MANIFEST_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise NonprojectRFC3161ProbeError(
            "request-inspection manifest must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except NonprojectRFC3161ProbeError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise NonprojectRFC3161ProbeError("request-inspection manifest is invalid JSON") from exc
    if type(value) is not dict or set(value) != _INSPECT_REQUEST_KEYS:
        raise NonprojectRFC3161ProbeError("request-inspection manifest has an unexpected schema")
    if _canonical_json_bytes(value) != raw:
        raise NonprojectRFC3161ProbeError("request-inspection manifest is not canonical JSON")
    digest = value["inspection_manifest_body_sha256"]
    if type(digest) is not str or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise NonprojectRFC3161ProbeError("request-inspection manifest body digest is malformed")
    body = dict(value)
    del body["inspection_manifest_body_sha256"]
    if _sha256(_canonical_json_bytes(body)) != digest:
        raise NonprojectRFC3161ProbeError("request-inspection manifest body digest differs")
    fixed: dict[str, object] = {
        "claimed_probe_scope": NONPROJECT_SCOPE,
        "cryptographic_verification_performed": False,
        "fresh_random_generation_established": False,
        "nonproject_origin_established": False,
        "outcome": STRUCTURE_MATCHED_STATE,
        "project_artifact_eligibility_assessed": False,
        "response_inspection_performed": False,
        "rfc3161_transport_performed": False,
        "schema_version": INSPECT_REQUEST_SCHEMA_VERSION,
        "tsa_policy_oid": R45_CODESIGN_POLICY_OID,
    }
    for key, expected in fixed.items():
        if type(value[key]) is not type(expected) or value[key] != expected:
            raise NonprojectRFC3161ProbeError(f"request-inspection manifest {key} differs")
    _require_canonical_utc(
        value["non_authoritative_inspected_at_utc"],
        name="non-authoritative inspection time",
    )
    for key in (
        "challenge_sha256",
        "message_imprint_preimage_sha256",
        "prepare_manifest_sha256",
        "request_profile_implementation_file_sha256",
        "timestamp_request_der_sha256",
    ):
        if type(value[key]) is not str or re.fullmatch(r"[0-9a-f]{64}", value[key]) is None:
            raise NonprojectRFC3161ProbeError(f"request-inspection manifest {key} is malformed")
    return value


def _exact_int(value: object, *, expected: int, name: str) -> None:
    if type(value) is not int or value != expected:
        raise NonprojectRFC3161ProbeError(f"prepare manifest {name} differs")


def _inspect_prepared_bytes(
    bundle: _BoundDirectory,
    *,
    completed: bool = False,
) -> tuple[dict[str, Any], bytes, bytes, bytes, bytes]:
    _require_bundle_directory(bundle)
    if completed:
        _require_completed_members(bundle)
    else:
        _require_prepare_members(bundle)
    manifest_raw = _read_bounded_regular_at(
        bundle.fd,
        PREPARE_MANIFEST_FILE,
        maximum=MAX_MANIFEST_BYTES,
        name="prepare manifest",
    )
    manifest = _load_prepare_manifest(manifest_raw)
    fixed = {
        "schema_version": PREPARE_SCHEMA_VERSION,
        "claimed_probe_scope": NONPROJECT_SCOPE,
        "outcome": PREPARED_STATE,
        "domain_separator_ascii": DOMAIN_SEPARATOR.decode("ascii"),
        "filesystem_permission_assessment": "POSIX_EXACT_0700_DIRECTORY_0600_FILES",
        "fresh_random_generation_established": False,
        "message_imprint_algorithm_oid": SHA256_OID,
        "nonproject_origin_established": False,
        "claimed_random_generation_api_called": RANDOM_GENERATION_API,
        "tsa_policy_oid": R45_CODESIGN_POLICY_OID,
        "cert_req": True,
        "challenge_file": CHALLENGE_FILE,
        "message_imprint_preimage_file": PREIMAGE_FILE,
        "timestamp_request_der_file": REQUEST_FILE,
        "request_profile_implementation_file": Path(__file__).name,
    }
    for key, expected in fixed.items():
        if type(manifest[key]) is not type(expected) or manifest[key] != expected:
            raise NonprojectRFC3161ProbeError(f"prepare manifest {key} differs")
    _exact_int(manifest["challenge_octets"], expected=CHALLENGE_OCTETS, name="challenge size")
    _exact_int(manifest["nonce_magnitude_octets"], expected=NONCE_OCTETS, name="nonce size")
    _require_canonical_utc(
        manifest["non_authoritative_prepared_at_utc"],
        name="non-authoritative preparation time",
    )
    implementation = _implementation_bytes()
    if manifest["request_profile_implementation_file_sha256"] != _sha256(implementation):
        raise NonprojectRFC3161ProbeError("request-profile implementation digest differs")

    challenge = _read_bounded_regular_at(
        bundle.fd,
        CHALLENGE_FILE,
        maximum=CHALLENGE_OCTETS,
        name="challenge",
    )
    preimage = _read_bounded_regular_at(
        bundle.fd,
        PREIMAGE_FILE,
        maximum=MAX_PREIMAGE_BYTES,
        name="message-imprint preimage",
    )
    request = _read_bounded_regular_at(
        bundle.fd,
        REQUEST_FILE,
        maximum=MAX_REQUEST_BYTES,
        name="timestamp request",
    )
    if len(challenge) != CHALLENGE_OCTETS or preimage != DOMAIN_SEPARATOR + challenge:
        raise NonprojectRFC3161ProbeError("retained non-project challenge preimage differs")
    if (
        manifest["challenge_sha256"] != _sha256(challenge)
        or manifest["message_imprint_preimage_sha256"] != _sha256(preimage)
        or manifest["timestamp_request_der_sha256"] != _sha256(request)
    ):
        raise NonprojectRFC3161ProbeError("retained artifact digest differs")
    _exact_int(
        manifest["message_imprint_preimage_octets"],
        expected=len(preimage),
        name="preimage size",
    )
    _exact_int(
        manifest["timestamp_request_der_octets"],
        expected=len(request),
        name="request size",
    )
    nonce_hex = manifest["nonce_magnitude_hex"]
    if type(nonce_hex) is not str or _LOWER_HEX_32.fullmatch(nonce_hex) is None:
        raise NonprojectRFC3161ProbeError("prepare manifest nonce is malformed")
    try:
        nonce = bytes.fromhex(nonce_hex)
    except ValueError as exc:
        raise NonprojectRFC3161ProbeError("prepare manifest nonce is malformed") from exc
    if len(nonce) != NONCE_OCTETS or nonce[0] == 0:
        raise NonprojectRFC3161ProbeError("prepare manifest nonce is not a positive magnitude")
    expected_request = _build_request(preimage=preimage, nonce=nonce)
    if request != expected_request:
        raise NonprojectRFC3161ProbeError("retained request differs from exact reconstruction")
    bundle.verify()
    return manifest, manifest_raw, challenge, preimage, request


def prepare_nonproject_probe(bundle_dir: Path) -> dict[str, Any]:
    """Create a claimed non-project request without RFC 3161 transport."""

    if type(bundle_dir) is not type(Path()):
        raise TypeError("bundle_dir must have the exact concrete pathlib.Path type")
    _require_posix_filesystem()
    implementation_before = _implementation_bytes()
    with _new_bundle_directory(bundle_dir) as bundle:
        challenge = _fresh_random_octets(
            CHALLENGE_OCTETS,
            name="challenge",
            require_nonzero_leading=False,
        )
        nonce = _fresh_random_octets(
            NONCE_OCTETS,
            name="nonce",
            require_nonzero_leading=True,
        )
        preimage = DOMAIN_SEPARATOR + challenge
        request = _build_request(preimage=preimage, nonce=nonce)
        implementation_after = _implementation_bytes()
        if implementation_after != implementation_before:
            raise NonprojectRFC3161ProbeError(
                "request-profile implementation changed during request preparation"
            )
        body: dict[str, object] = {
            "cert_req": True,
            "challenge_file": CHALLENGE_FILE,
            "challenge_octets": len(challenge),
            "challenge_sha256": _sha256(challenge),
            "claimed_probe_scope": NONPROJECT_SCOPE,
            "domain_separator_ascii": DOMAIN_SEPARATOR.decode("ascii"),
            "filesystem_permission_assessment": "POSIX_EXACT_0700_DIRECTORY_0600_FILES",
            "fresh_random_generation_established": False,
            "message_imprint_algorithm_oid": SHA256_OID,
            "message_imprint_preimage_file": PREIMAGE_FILE,
            "message_imprint_preimage_octets": len(preimage),
            "message_imprint_preimage_sha256": _sha256(preimage),
            "nonce_magnitude_hex": nonce.hex(),
            "nonce_magnitude_octets": len(nonce),
            "non_authoritative_prepared_at_utc": _utc_now(),
            "nonproject_origin_established": False,
            "outcome": PREPARED_STATE,
            "claimed_random_generation_api_called": RANDOM_GENERATION_API,
            "request_profile_implementation_file": Path(__file__).name,
            "request_profile_implementation_file_sha256": _sha256(implementation_before),
            "schema_version": PREPARE_SCHEMA_VERSION,
            "timestamp_request_der_file": REQUEST_FILE,
            "timestamp_request_der_octets": len(request),
            "timestamp_request_der_sha256": _sha256(request),
            "tsa_policy_oid": R45_CODESIGN_POLICY_OID,
        }
        manifest_raw = _seal_manifest(body, digest_key="prepare_manifest_body_sha256")
        _write_exclusive_at(bundle.fd, CHALLENGE_FILE, challenge)
        _write_exclusive_at(bundle.fd, PREIMAGE_FILE, preimage)
        _write_exclusive_at(bundle.fd, REQUEST_FILE, request)
        _write_exclusive_at(bundle.fd, PREPARE_MANIFEST_FILE, manifest_raw)
        _fsync_directory(bundle.fd)
        bundle.verify()
        observed, _, _, _, _ = _inspect_prepared_bytes(bundle)
        bundle.verify()
        return observed


def inspect_nonproject_request(bundle_dir: Path) -> dict[str, Any]:
    """Inspect request bytes without RFC 3161 transport or response authentication."""

    if type(bundle_dir) is not type(Path()):
        raise TypeError("bundle_dir must have the exact concrete pathlib.Path type")
    _require_posix_filesystem()
    with _open_bundle_directory(bundle_dir) as bundle:
        captured = _inspect_prepared_bytes(bundle)
        manifest, manifest_raw, challenge, preimage, request = captured
        implementation_sha256 = manifest["request_profile_implementation_file_sha256"]
        body: dict[str, object] = {
            "challenge_sha256": _sha256(challenge),
            "claimed_probe_scope": NONPROJECT_SCOPE,
            "cryptographic_verification_performed": False,
            "fresh_random_generation_established": False,
            "message_imprint_preimage_sha256": _sha256(preimage),
            "non_authoritative_inspected_at_utc": _utc_now(),
            "nonproject_origin_established": False,
            "outcome": STRUCTURE_MATCHED_STATE,
            "prepare_manifest_sha256": _sha256(manifest_raw),
            "project_artifact_eligibility_assessed": False,
            "request_profile_implementation_file_sha256": implementation_sha256,
            "response_inspection_performed": False,
            "rfc3161_transport_performed": False,
            "schema_version": INSPECT_REQUEST_SCHEMA_VERSION,
            "timestamp_request_der_sha256": _sha256(request),
            "tsa_policy_oid": manifest["tsa_policy_oid"],
        }
        raw = _seal_manifest(body, digest_key="inspection_manifest_body_sha256")
        _write_exclusive_at(bundle.fd, INSPECT_REQUEST_MANIFEST_FILE, raw)
        _fsync_directory(bundle.fd)
        _test_race_barrier("inspection_published_before_replay")
        bundle.verify()
        replayed = _inspect_prepared_bytes(bundle, completed=True)
        if replayed != captured:
            raise NonprojectRFC3161ProbeError(
                "prepared request bytes changed after inspection publication"
            )
        observed = _read_bounded_regular_at(
            bundle.fd,
            INSPECT_REQUEST_MANIFEST_FILE,
            maximum=MAX_MANIFEST_BYTES,
            name="request-inspection manifest",
        )
        report = _load_inspection_manifest(observed)
        if observed != raw:
            raise NonprojectRFC3161ProbeError("request-inspection manifest differs after fsync")
        expected_digests = {
            "challenge_sha256": _sha256(challenge),
            "message_imprint_preimage_sha256": _sha256(preimage),
            "prepare_manifest_sha256": _sha256(manifest_raw),
            "request_profile_implementation_file_sha256": implementation_sha256,
            "timestamp_request_der_sha256": _sha256(request),
        }
        for key, expected in expected_digests.items():
            if report[key] != expected:
                raise NonprojectRFC3161ProbeError(f"request-inspection manifest {key} differs")
        bundle.verify()
        return report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser(
        "prepare",
        help="create one request bundle without performing RFC 3161 transport",
    )
    prepare.add_argument("--bundle-dir", required=True, type=Path)
    inspect_request = commands.add_parser(
        "inspect-request",
        help="inspect one retained request without performing RFC 3161 transport",
    )
    inspect_request.add_argument("--bundle-dir", required=True, type=Path)
    return parser


def _require_formal_cli_execution() -> None:
    if os.name != "posix":
        raise NonprojectRFC3161ProbeError("formal command-line probe requires POSIX")
    if sys.flags.isolated != 1 or sys.flags.no_site != 1 or sys.flags.dont_write_bytecode != 1:
        raise NonprojectRFC3161ProbeError("formal command-line probe requires python -I -S -B")
    if not sys.argv or type(sys.argv[0]) is not str or not os.path.isabs(sys.argv[0]):
        raise NonprojectRFC3161ProbeError(
            "formal command-line probe requires an absolute script path"
        )
    if os.path.normpath(sys.argv[0]) != sys.argv[0]:
        raise NonprojectRFC3161ProbeError(
            "formal command-line probe requires a normalized absolute script path"
        )
    implementation = os.fspath(Path(__file__))
    if not os.path.isabs(implementation) or os.path.normpath(implementation) != sys.argv[0]:
        raise NonprojectRFC3161ProbeError(
            "executing script identity differs from the absolute command-line path"
        )


def main(argv: Sequence[str] | None = None) -> int:
    try:
        _require_formal_cli_execution()
        arguments = _parser().parse_args(argv)
        if arguments.command == "prepare":
            result = prepare_nonproject_probe(arguments.bundle_dir)
        elif arguments.command == "inspect-request":
            result = inspect_nonproject_request(arguments.bundle_dir)
        else:  # pragma: no cover - argparse enforces the command set
            raise NonprojectRFC3161ProbeError("unknown request-only probe command")
    except NonprojectRFC3161ProbeError as exc:
        print(f"NONPROJECT_PROBE_ERROR: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError):
        print("NONPROJECT_PROBE_ERROR: operating-system operation failed", file=sys.stderr)
        return 2
    print(_canonical_json_bytes(result).decode("ascii"), end="")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
