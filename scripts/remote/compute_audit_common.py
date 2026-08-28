"""Strict, standard-library helpers for compute-environment evidence."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
IDENTIFIER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")


class ComputeAuditError(ValueError):
    """Raised when compute-audit evidence is malformed or inconsistent."""


def canonical_json_bytes(value: object) -> bytes:
    try:
        return (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("ascii")
    except (TypeError, ValueError) as exc:
        raise ComputeAuditError("value is not canonical-JSON serializable") from exc


def sha256_bytes(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise TypeError("raw must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def sha256_value(value: object) -> str:
    return sha256_bytes(canonical_json_bytes(value))


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ComputeAuditError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise ComputeAuditError(f"non-finite JSON number is forbidden: {value}")


def load_json_bytes(raw: bytes, *, name: str, require_canonical: bool) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("raw must be exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise ComputeAuditError(f"{name} has a BOM or CR byte")
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ComputeAuditError(f"{name} is not strict UTF-8 JSON") from exc
    if type(value) is not dict:
        raise ComputeAuditError(f"{name} must be a JSON object")
    if require_canonical and raw != canonical_json_bytes(value):
        raise ComputeAuditError(f"{name} is not canonical JSON with one terminal LF")
    return value


def load_json_file(
    path: Path, *, name: str, require_canonical: bool
) -> tuple[dict[str, Any], bytes]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ComputeAuditError(f"cannot read {name}") from exc
    return load_json_bytes(raw, name=name, require_canonical=require_canonical), raw


def require_exact_keys(value: object, expected: Iterable[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise ComputeAuditError(f"{name} must be an exact JSON object")
    expected_set = set(expected)
    actual_set = set(value)
    if actual_set != expected_set:
        missing = sorted(expected_set - actual_set)
        extra = sorted(actual_set - expected_set)
        raise ComputeAuditError(f"{name} keys differ; missing={missing}, extra={extra}")
    return value


def require_identifier(value: object, *, name: str) -> str:
    if type(value) is not str or IDENTIFIER_RE.fullmatch(value) is None:
        raise ComputeAuditError(f"{name} must be a safe non-empty identifier")
    return value


def require_sha256(value: object, *, name: str) -> str:
    if type(value) is not str or SHA256_RE.fullmatch(value) is None:
        raise ComputeAuditError(f"{name} must be lowercase SHA-256 hex")
    return value


def require_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise ComputeAuditError(f"{name} must be an exact boolean")
    return value


def require_int(value: object, *, name: str, minimum: int | None = None) -> int:
    if type(value) is not int:
        raise ComputeAuditError(f"{name} must be an exact integer")
    if minimum is not None and value < minimum:
        raise ComputeAuditError(f"{name} must be at least {minimum}")
    return value


def require_hex_float(value: object, *, name: str, non_negative: bool = False) -> float:
    if type(value) is not str or not value.startswith(("0x", "-0x")):
        raise ComputeAuditError(f"{name} must use Python binary64 hex encoding")
    try:
        result = float.fromhex(value)
    except ValueError as exc:
        raise ComputeAuditError(f"{name} is not a binary64 hex value") from exc
    if not result == result or result in {float("inf"), float("-inf")}:
        raise ComputeAuditError(f"{name} must be finite")
    if result.hex() != value:
        raise ComputeAuditError(f"{name} is not canonical binary64 hex")
    if non_negative and result < 0.0:
        raise ComputeAuditError(f"{name} must be non-negative")
    return result


def file_sha256(path: Path) -> str | None:
    try:
        if not path.is_file():
            return None
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def hash_records(records: Iterable[Mapping[str, object]]) -> str:
    ordered = sorted((dict(record) for record in records), key=canonical_json_bytes)
    return sha256_value(ordered)


def write_exclusive(path: Path, raw: bytes) -> None:
    """Create and fsync a new evidence file; existing evidence is never replaced."""

    if type(raw) is not bytes:
        raise TypeError("raw must be exact bytes")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise ComputeAuditError("refusing to replace an existing evidence file") from exc
    try:
        with os.fdopen(descriptor, "wb", closefd=True) as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def nested_get(value: Mapping[str, Any], dotted_path: str) -> Any:
    current: Any = value
    for component in dotted_path.split("."):
        if type(current) is not dict or component not in current:
            raise ComputeAuditError(f"missing comparison field {dotted_path!r}")
        current = current[component]
    return current
