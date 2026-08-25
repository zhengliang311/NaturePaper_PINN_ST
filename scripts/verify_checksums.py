"""Strictly verify a portable SHA256 manifest without modifying the worktree.

Each manifest record has the form ``<64 hex digits><two spaces><POSIX path>``.
The verifier intentionally accepts only canonical, repository-relative paths
and refuses links so that a manifest cannot escape (or ambiguously address)
the selected repository root.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = Path("checksums.sha256")
_RECORD = re.compile(r"(?P<digest>[0-9A-Fa-f]{64})  (?P<path>.+)", re.ASCII)
_WINDOWS_ABSOLUTE = re.compile(r"[A-Za-z]:/", re.ASCII)


class ChecksumVerificationError(ValueError):
    """Raised when a manifest or one of its listed files is not trustworthy."""


@dataclass(frozen=True, slots=True)
class ManifestEntry:
    """One parsed, canonical checksum record."""

    digest: str
    relative_path: str


@dataclass(frozen=True, slots=True)
class VerificationResult:
    """Read-only verification summary."""

    manifest: Path
    files_verified: int


def _error(message: str, *, line_number: int | None = None) -> ChecksumVerificationError:
    if line_number is None:
        return ChecksumVerificationError(message)
    return ChecksumVerificationError(f"manifest line {line_number}: {message}")


def _validate_relative_path(raw_path: str, *, line_number: int) -> str:
    if raw_path != raw_path.strip():
        raise _error("path has leading or trailing whitespace", line_number=line_number)
    if "\\" in raw_path:
        raise _error("backslashes are not permitted", line_number=line_number)
    if any(ord(character) < 32 or ord(character) == 127 for character in raw_path):
        raise _error("control characters are not permitted", line_number=line_number)
    if raw_path.startswith("/") or _WINDOWS_ABSOLUTE.match(raw_path):
        raise _error("absolute paths are not permitted", line_number=line_number)

    parts = raw_path.split("/")
    if any(":" in part for part in parts):
        raise _error("colon path components are not portable", line_number=line_number)
    if any(part == "" for part in parts):
        raise _error("path must use non-empty POSIX components", line_number=line_number)
    if any(part == "." for part in parts):
        raise _error("dot path components are not canonical", line_number=line_number)
    if any(part == ".." for part in parts):
        raise _error("parent path components are not permitted", line_number=line_number)

    parsed = PurePosixPath(raw_path)
    if parsed.is_absolute() or parsed.as_posix() != raw_path:
        raise _error("path is not a canonical POSIX relative path", line_number=line_number)
    return raw_path


def parse_manifest_bytes(payload: bytes) -> tuple[ManifestEntry, ...]:
    """Parse strict manifest bytes without touching any listed file."""

    try:
        text = payload.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ChecksumVerificationError("manifest is not valid UTF-8") from exc
    if not text:
        raise ChecksumVerificationError("manifest is empty")
    if "\r" in text.replace("\r\n", ""):
        raise ChecksumVerificationError("manifest has unsupported line endings")

    normalized = text.replace("\r\n", "\n")
    lines = normalized.split("\n")
    if lines[-1] == "":
        lines.pop()
    if not lines or any(line == "" for line in lines):
        raise ChecksumVerificationError("manifest contains a blank line")

    entries: list[ManifestEntry] = []
    seen_paths: set[str] = set()
    for line_number, line in enumerate(lines, start=1):
        match = _RECORD.fullmatch(line)
        if match is None:
            raise _error(
                "expected 64 hexadecimal digits, two spaces, and a path",
                line_number=line_number,
            )
        relative_path = _validate_relative_path(
            match.group("path"), line_number=line_number
        )
        if relative_path in seen_paths:
            raise _error("duplicate path", line_number=line_number)
        seen_paths.add(relative_path)
        entries.append(
            ManifestEntry(
                digest=match.group("digest").lower(),
                relative_path=relative_path,
            )
        )
    paths = [entry.relative_path for entry in entries]
    if paths != sorted(paths):
        raise ChecksumVerificationError(
            "manifest paths must be in strictly increasing POSIX order"
        )
    return tuple(entries)


def _lexical_absolute(path: Path) -> Path:
    return Path(os.path.abspath(os.fspath(path)))


def _inside(root: Path, target: Path, *, description: str) -> Path:
    target = _lexical_absolute(target)
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ChecksumVerificationError(f"{description} is outside the repository root") from exc
    return target


def _reject_symlink_components(root: Path, target: Path, *, description: str) -> None:
    relative = target.relative_to(root)
    cursor = root
    for part in relative.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ChecksumVerificationError(f"{description} traverses a symbolic link")


def _require_regular_file(path: Path, *, description: str) -> None:
    try:
        mode = path.stat(follow_symlinks=False).st_mode
    except FileNotFoundError as exc:
        raise ChecksumVerificationError(f"{description} is missing") from exc
    except OSError as exc:
        raise ChecksumVerificationError(f"cannot inspect {description}") from exc
    if stat.S_ISLNK(mode):
        raise ChecksumVerificationError(f"{description} is a symbolic link")
    if not stat.S_ISREG(mode):
        raise ChecksumVerificationError(f"{description} is not a regular file")


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                hasher.update(block)
    except OSError as exc:
        raise ChecksumVerificationError("cannot read a listed file") from exc
    return hasher.hexdigest()


def verify_checksums(
    *,
    root: Path = ROOT,
    manifest: Path = DEFAULT_MANIFEST,
) -> VerificationResult:
    """Verify every manifest entry and return a metadata-only summary.

    The function never writes files.  ``manifest`` is interpreted relative to
    ``root`` unless it is absolute, and in either case it must remain inside the
    repository root.
    """

    lexical_root = _lexical_absolute(root)
    if lexical_root.is_symlink():
        raise ChecksumVerificationError("repository root is a symbolic link")
    if not lexical_root.is_dir():
        raise ChecksumVerificationError("repository root is not an existing directory")
    resolved_root = lexical_root.resolve(strict=True)

    manifest_candidate = manifest if manifest.is_absolute() else resolved_root / manifest
    manifest_path = _inside(
        resolved_root,
        manifest_candidate,
        description="manifest",
    )
    _reject_symlink_components(
        resolved_root,
        manifest_path,
        description="manifest",
    )
    _require_regular_file(manifest_path, description="manifest")
    try:
        payload = manifest_path.read_bytes()
    except OSError as exc:
        raise ChecksumVerificationError("cannot read manifest") from exc
    entries = parse_manifest_bytes(payload)

    seen_filesystem_paths: set[str] = set()
    for entry in entries:
        candidate = resolved_root.joinpath(*entry.relative_path.split("/"))
        candidate = _inside(
            resolved_root,
            candidate,
            description=f"listed path {entry.relative_path!r}",
        )
        filesystem_key = os.path.normcase(os.fspath(candidate))
        if filesystem_key in seen_filesystem_paths:
            raise ChecksumVerificationError("manifest addresses one file more than once")
        seen_filesystem_paths.add(filesystem_key)

        if candidate == manifest_path:
            raise ChecksumVerificationError("manifest must not include itself")
        _reject_symlink_components(
            resolved_root,
            candidate,
            description=f"listed path {entry.relative_path!r}",
        )
        _require_regular_file(
            candidate,
            description=f"listed path {entry.relative_path!r}",
        )
        try:
            if os.path.samefile(candidate, manifest_path):
                raise ChecksumVerificationError("manifest must not include itself")
        except OSError as exc:
            raise ChecksumVerificationError("cannot compare a listed file to manifest") from exc
        if _sha256(candidate) != entry.digest:
            raise ChecksumVerificationError(
                f"checksum mismatch for listed path {entry.relative_path!r}"
            )

    return VerificationResult(manifest=manifest_path, files_verified=len(entries))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Strictly verify checksums.sha256 without modifying files."
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args(argv)
    try:
        result = verify_checksums(root=args.root, manifest=args.manifest)
    except Exception as exc:  # CLI must fail closed, including for unexpected I/O failures.
        if isinstance(exc, ChecksumVerificationError):
            message = str(exc)
        else:
            message = "unexpected verification failure"
        print(f"checksum verification failed: {message}", file=sys.stderr)
        return 1
    print(f"verified {result.files_verified} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
