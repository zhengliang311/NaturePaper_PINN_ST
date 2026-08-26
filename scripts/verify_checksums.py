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
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = Path("checksums.sha256")
_RECORD = re.compile(r"(?P<digest>[0-9A-Fa-f]{64})  (?P<path>.+)", re.ASCII)
_WINDOWS_ABSOLUTE = re.compile(r"[A-Za-z]:/", re.ASCII)
_EXCLUDED_ROOT_PREFIXES = frozenset(
    {
        (".git",),
        (".pytest_cache",),
        ("__pycache__",),
        (".venv",),
        (".agents",),
        (".codex",),
        ("patches",),
        ("data", "raw"),
        ("data", "interim"),
        ("data", "processed"),
        ("data", "locked_test"),
        ("artifacts", "runs"),
        ("artifacts", "checkpoints"),
    }
)
_REGULAR_MODES = frozenset({"100644", "100755"})
_SAFE_GIT_ENVIRONMENT = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_TERMINAL_PROMPT": "0",
}
_GIT_HARDENING_ARGUMENTS = (
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.untrackedCache=false",
)
_GIT_EXECUTABLE: Path | None = None
TrackedPolicy = Literal["index", "head"]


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


@dataclass(frozen=True, slots=True)
class _GitTrackedEntry:
    mode: str
    object_id: str
    content_digest: str


@dataclass(frozen=True, slots=True)
class _GitSnapshot:
    policy: TrackedPolicy
    head_commit: str | None
    head_tree: str | None
    entries: tuple[tuple[str, _GitTrackedEntry], ...]
    manifest_mode: str
    manifest_object_id: str
    manifest_payload: bytes
    snapshot_sha256: str


def _is_excluded(relative: str) -> bool:
    parts = tuple(part.casefold() for part in relative.split("/"))
    return any(
        parts[: len(prefix)] == prefix for prefix in _EXCLUDED_ROOT_PREFIXES
    )


def _error(message: str, *, line_number: int | None = None) -> ChecksumVerificationError:
    if line_number is None:
        return ChecksumVerificationError(message)
    return ChecksumVerificationError(f"manifest line {line_number}: {message}")


def _validate_relative_path(raw_path: str, *, line_number: int | None) -> str:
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


def _is_reparse_point(path: Path) -> bool:
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return False
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if is_junction is not None and is_junction():
        return True
    return bool(getattr(metadata, "st_file_attributes", 0) & 0x400)


def _reject_symlink_components(root: Path, target: Path, *, description: str) -> None:
    relative = target.relative_to(root)
    cursor = root
    for part in ("", *relative.parts):
        if part:
            cursor = cursor / part
        if _is_reparse_point(cursor):
            raise ChecksumVerificationError(
                f"{description} traverses a symbolic link or reparse point"
            )


def _require_regular_file(path: Path, *, description: str) -> None:
    try:
        metadata = path.stat(follow_symlinks=False)
    except FileNotFoundError as exc:
        raise ChecksumVerificationError(f"{description} is missing") from exc
    except OSError as exc:
        raise ChecksumVerificationError(f"cannot inspect {description}") from exc
    if stat.S_ISLNK(metadata.st_mode):
        raise ChecksumVerificationError(f"{description} is a symbolic link")
    if not stat.S_ISREG(metadata.st_mode):
        raise ChecksumVerificationError(f"{description} is not a regular file")
    if getattr(metadata, "st_nlink", 1) != 1:
        raise ChecksumVerificationError(f"{description} must not be a hard link")


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                hasher.update(block)
    except OSError as exc:
        raise ChecksumVerificationError("cannot read a listed file") from exc
    return hasher.hexdigest()


def _git_environment() -> dict[str, str]:
    overrides = sorted(
        name
        for name, value in os.environ.items()
        if name.startswith("GIT_")
        and (
            name not in _SAFE_GIT_ENVIRONMENT
            or value != _SAFE_GIT_ENVIRONMENT[name]
        )
    )
    if overrides:
        raise ChecksumVerificationError(
            f"unsupported Git environment overrides: {overrides!r}"
        )
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("GIT_")
    }
    environment.update(_SAFE_GIT_ENVIRONMENT)
    return environment

def _resolved_git_executable() -> Path:
    """Resolve and pin the Git executable before repository inspection."""

    global _GIT_EXECUTABLE
    if _GIT_EXECUTABLE is not None:
        return _GIT_EXECUTABLE
    discovered = shutil.which("git")
    if discovered is None:
        raise ChecksumVerificationError("cannot resolve an absolute Git executable")
    try:
        resolved = Path(discovered).resolve(strict=True)
    except OSError as exc:
        raise ChecksumVerificationError(
            "cannot resolve an absolute Git executable"
        ) from exc
    if not resolved.is_absolute() or not resolved.is_file():
        raise ChecksumVerificationError(
            "resolved Git executable is not an absolute regular file"
        )
    _GIT_EXECUTABLE = resolved
    return resolved


def _git_command(*arguments: str) -> list[str]:
    return [os.fspath(_resolved_git_executable()), *_GIT_HARDENING_ARGUMENTS, *arguments]



def _run_git(root: Path, *arguments: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        _git_command(*arguments),
        cwd=root,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        env=_git_environment(),
    )


def _git(root: Path, *arguments: str) -> bytes:
    completed = _run_git(root, *arguments)
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise ChecksumVerificationError(
            f"cannot inspect Git {arguments[0]!r} state: {message}"
        )
    if completed.stderr:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise ChecksumVerificationError(
            "Git inspection emitted unexpected stderr: "
            f"{message or '<non-text stderr>'}"
        )
    return completed.stdout



def _optional_git(root: Path, *arguments: str) -> bytes | None:
    completed = _run_git(root, *arguments)
    if completed.returncode == 0:
        if completed.stderr:
            message = completed.stderr.decode("utf-8", errors="replace").strip()
            raise ChecksumVerificationError(
                "Git inspection emitted unexpected stderr: "
                f"{message or '<non-text stderr>'}"
            )
        return completed.stdout
    if completed.returncode == 1 and not completed.stderr:
        return None
    message = completed.stderr.decode("utf-8", errors="replace").strip()
    raise ChecksumVerificationError(
        f"cannot inspect Git {arguments[0]!r} state: {message}"
    )

def _git_relative(raw_path: bytes) -> str:
    try:
        relative = raw_path.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ChecksumVerificationError("tracked path is not valid UTF-8") from exc
    return _validate_relative_path(relative, line_number=None)


def _require_git_root(root: Path) -> None:
    payload = _git(root, "rev-parse", "--show-toplevel")
    try:
        reported = Path(payload.decode("utf-8", errors="strict").strip())
    except UnicodeDecodeError as exc:
        raise ChecksumVerificationError("Git repository root is not valid UTF-8") from exc
    if reported.resolve(strict=True) != root:
        raise ChecksumVerificationError("selected root is not the Git repository root")


def _decode_object_id(payload: bytes, *, description: str) -> str:
    try:
        object_id = payload.decode("ascii", errors="strict").strip()
    except UnicodeDecodeError as exc:
        raise ChecksumVerificationError(f"{description} is not ASCII") from exc
    if not object_id or any(
        character not in "0123456789abcdef" for character in object_id
    ):
        raise ChecksumVerificationError(
            f"{description} is not a lowercase hexadecimal object ID"
        )
    return object_id


def _head_identity(root: Path) -> tuple[str | None, str | None]:
    payload = _optional_git(
        root,
        "rev-parse",
        "--verify",
        "--quiet",
        "HEAD^{commit}",
    )
    if payload is None:
        return None, None
    commit = _decode_object_id(payload, description="HEAD commit")
    tree = _decode_object_id(
        _git(root, "rev-parse", "--verify", f"{commit}^{{tree}}"),
        description="HEAD tree",
    )
    return commit, tree


def _snapshot_records(
    root: Path,
    policy: TrackedPolicy,
    *,
    head_commit: str | None,
) -> list[bytes]:
    if policy == "index":
        return [record for record in _git(root, "ls-files", "--stage", "-z").split(b"\0") if record]
    if policy == "head":
        if head_commit is None:
            raise ChecksumVerificationError(
                "HEAD policy requires an existing commit"
            )
        return [
            record
            for record in _git(
                root, "ls-tree", "-r", "-z", "--full-tree", head_commit
            ).split(b"\0")
            if record
        ]
    raise ChecksumVerificationError(f"unsupported tracked policy: {policy!r}")


def _git_snapshot(
    root: Path,
    *,
    policy: TrackedPolicy,
    manifest_relative: str,
) -> _GitSnapshot:
    _require_git_root(root)
    head_before = _head_identity(root)
    records = _snapshot_records(
        root,
        policy,
        head_commit=head_before[0],
    )
    serialized_records = b"\0".join(records) + (b"\0" if records else b"")
    snapshot_sha256 = hashlib.sha256(serialized_records).hexdigest()
    snapshot: dict[str, _GitTrackedEntry] = {}
    seen_paths: set[str] = set()
    manifest_payload: bytes | None = None
    manifest_mode: str | None = None
    manifest_object_id: str | None = None
    for record in records:
        metadata, separator, raw_path = record.partition(b"\t")
        fields = metadata.split(b" ")
        expected_fields = 3
        if not separator or len(fields) != expected_fields:
            raise ChecksumVerificationError(f"cannot parse Git {policy} metadata")
        try:
            mode = fields[0].decode("ascii", errors="strict")
            object_id = fields[1 if policy == "index" else 2].decode(
                "ascii", errors="strict"
            )
            stage = fields[2].decode("ascii", errors="strict") if policy == "index" else "0"
        except UnicodeDecodeError as exc:
            raise ChecksumVerificationError("Git metadata is not ASCII") from exc
        relative = _git_relative(raw_path)
        if relative in seen_paths:
            raise ChecksumVerificationError(f"Git {policy} has duplicate path {relative!r}")
        seen_paths.add(relative)
        if stage != "0":
            raise ChecksumVerificationError(f"Git index path {relative!r} is unmerged")
        if relative == manifest_relative:
            if mode not in _REGULAR_MODES:
                raise ChecksumVerificationError(
                    f"manifest is not a regular Git file (mode {mode})"
                )
            manifest_payload = _git(root, "cat-file", "blob", object_id)
            manifest_mode = mode
            manifest_object_id = object_id
            continue
        if _is_excluded(relative):
            continue
        if mode not in _REGULAR_MODES:
            raise ChecksumVerificationError(
                f"tracked path {relative!r} is not a regular Git file (mode {mode})"
            )
        blob = _git(root, "cat-file", "blob", object_id)
        snapshot[relative] = _GitTrackedEntry(
            mode=mode,
            object_id=object_id,
            content_digest=hashlib.sha256(blob).hexdigest(),
        )
    if manifest_payload is None:
        raise ChecksumVerificationError(
            f"manifest is missing from Git {policy} snapshot"
        )
    if manifest_mode is None or manifest_object_id is None:
        raise ChecksumVerificationError("manifest Git metadata is incomplete")
    head_after = _head_identity(root)
    if head_before != head_after:
        raise ChecksumVerificationError("HEAD changed while reading Git snapshot")
    return _GitSnapshot(
        policy=policy,
        head_commit=head_before[0],
        head_tree=head_before[1],
        entries=tuple(sorted(snapshot.items())),
        manifest_mode=manifest_mode,
        manifest_object_id=manifest_object_id,
        manifest_payload=manifest_payload,
        snapshot_sha256=snapshot_sha256,
    )


def _verify_snapshot_completeness(
    entries: tuple[ManifestEntry, ...],
    snapshot: _GitSnapshot,
) -> None:
    tracked = dict(snapshot.entries)
    actual = {entry.relative_path: entry.digest for entry in entries}
    missing = sorted(tracked.keys() - actual.keys())
    extra = sorted(actual.keys() - tracked.keys())
    if missing or extra:
        details = []
        if missing:
            details.append(f"missing {missing!r}")
        if extra:
            details.append(f"unexpected {extra!r}")
        raise ChecksumVerificationError(
            "manifest completeness mismatch: " + "; ".join(details)
        )
    for relative, expected_entry in tracked.items():
        if actual[relative] != expected_entry.content_digest:
            raise ChecksumVerificationError(
                f"manifest digest does not match Git snapshot for {relative!r}"
            )


def verify_checksums(
    *,
    root: Path = ROOT,
    manifest: Path = DEFAULT_MANIFEST,
    tracked_policy: TrackedPolicy | None = "index",
    expected_head_commit: str | None = None,
    expected_snapshot_sha256: str | None = None,
    expected_manifest_object_id: str | None = None,
) -> VerificationResult:
    """Verify every manifest entry and return a metadata-only summary.

    The function never writes files.  ``manifest`` is interpreted relative to
    ``root`` unless it is absolute, and in either case it must remain inside the
    repository root. By default, the manifest must exactly cover the eligible
    stage-zero Git index and must contain each index blob digest. ``"head"``
    selects the committed tree instead; ``None`` disables only this Git snapshot
    check. Listed worktree bytes are always verified.
    Optional expected values bind a formal caller to a snapshot captured before
    this function starts, preventing a restored HEAD/index swap from being
    accepted as the intended snapshot.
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
    manifest_relative = manifest_path.relative_to(resolved_root).as_posix()
    if any(entry.relative_path == manifest_relative for entry in entries):
        raise ChecksumVerificationError("manifest must not include itself")
    snapshot: _GitSnapshot | None = None
    if tracked_policy is None and any(
        value is not None
        for value in (
            expected_head_commit,
            expected_snapshot_sha256,
            expected_manifest_object_id,
        )
    ):
        raise ChecksumVerificationError(
            "expected Git snapshot bindings require a tracked policy"
        )
    if tracked_policy is not None:
        if tracked_policy not in {"index", "head"}:
            raise ChecksumVerificationError(
                f"unsupported tracked policy: {tracked_policy!r}"
            )
        snapshot = _git_snapshot(
            resolved_root,
            policy=tracked_policy,
            manifest_relative=manifest_relative,
        )
        if payload != snapshot.manifest_payload:
            raise ChecksumVerificationError(
                f"worktree manifest bytes do not match Git {tracked_policy} snapshot"
            )
        _verify_snapshot_completeness(entries, snapshot)

        if (
            expected_head_commit is not None
            and snapshot.head_commit != expected_head_commit
        ):
            raise ChecksumVerificationError("Git HEAD does not match expected snapshot")
        if (
            expected_snapshot_sha256 is not None
            and snapshot.snapshot_sha256 != expected_snapshot_sha256
        ):
            raise ChecksumVerificationError(
                f"Git {tracked_policy} metadata does not match expected snapshot"
            )
        if (
            expected_manifest_object_id is not None
            and snapshot.manifest_object_id != expected_manifest_object_id
        ):
            raise ChecksumVerificationError(
                "manifest object ID does not match expected snapshot"
            )
    seen_filesystem_paths: set[str] = set()
    verified_files: list[tuple[Path, str]] = []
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
        verified_files.append((candidate, entry.digest))

    try:
        if manifest_path.read_bytes() != payload:
            raise ChecksumVerificationError("manifest changed during verification")
    except OSError as exc:
        raise ChecksumVerificationError("cannot re-read manifest") from exc
    if tracked_policy is not None:
        refreshed_snapshot = _git_snapshot(
            resolved_root,
            policy=tracked_policy,
            manifest_relative=manifest_relative,
        )
        if snapshot != refreshed_snapshot:
            raise ChecksumVerificationError(
                f"Git {tracked_policy} snapshot changed during verification"
            )
    for candidate, expected_digest in verified_files:
        if _sha256(candidate) != expected_digest:
            raise ChecksumVerificationError(
                "listed worktree bytes changed during verification"
            )

    return VerificationResult(manifest=manifest_path, files_verified=len(entries))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Strictly verify checksums.sha256 without modifying files."
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument(
        "--tracked-policy",
        choices=("index", "head", "none"),
        default="index",
        help="expected Git snapshot for completeness (default: index)",
    )
    args = parser.parse_args(argv)
    try:
        policy = None if args.tracked_policy == "none" else args.tracked_policy
        result = verify_checksums(
            root=args.root, manifest=args.manifest, tracked_policy=policy
        )
    except Exception as exc:  # CLI must fail closed, including for unexpected I/O failures.
        if isinstance(exc, ChecksumVerificationError):
            message = str(exc)
        else:
            message = "unexpected verification failure"
        print(f"checksum verification failed: {message}", file=sys.stderr)
        return 1
    print(
        f"verified {result.files_verified} files (tracked_policy={args.tracked_policy})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
