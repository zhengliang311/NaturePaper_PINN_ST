"""Create a deterministic SHA256 manifest from the staged Git index.

Only stage-zero regular-file entries are eligible. Bytes are read from Git
blobs, never from the worktree, so an unstaged edit cannot silently enter an
evidence manifest. Paths are emitted as canonical POSIX repository-relative
names and the selected output manifest excludes itself.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "checksums.sha256"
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


@dataclass(frozen=True, slots=True)
class _HeadIdentity:
    commit: str | None
    tree: str | None


@dataclass(frozen=True, slots=True)
class _IndexEntry:
    relative_path: str
    mode: str
    object_id: str
    content_digest: str


@dataclass(frozen=True, slots=True)
class _IndexSnapshot:
    head: _HeadIdentity
    entries: tuple[_IndexEntry, ...]


def _is_excluded(relative: str) -> bool:
    parts = tuple(part.casefold() for part in relative.split("/"))
    return any(
        parts[: len(prefix)] == prefix for prefix in _EXCLUDED_ROOT_PREFIXES
    )


def _is_reparse_point(path: Path) -> bool:
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return False
    if stat_is_symlink := path.is_symlink():
        return stat_is_symlink
    is_junction = getattr(path, "is_junction", None)
    if is_junction is not None and is_junction():
        return True
    attributes = getattr(metadata, "st_file_attributes", 0)
    return bool(attributes & 0x400)


def _reject_reparse_components(root: Path, target: Path, *, description: str) -> None:
    relative = target.relative_to(root)
    cursor = root
    for part in ("", *relative.parts):
        if part:
            cursor = cursor / part
        if _is_reparse_point(cursor):
            raise RuntimeError(f"{description} traverses a link or reparse point")


def _portable_relative(raw_path: bytes) -> str:
    try:
        relative = raw_path.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise RuntimeError("tracked path is not valid UTF-8") from exc
    parts = relative.split("/")
    if (
        not relative
        or "\\" in relative
        or relative.startswith("/")
        or any(ord(character) < 32 or ord(character) == 127 for character in relative)
        or any(part in {"", ".", ".."} or ":" in part for part in parts)
        or PurePosixPath(relative).as_posix() != relative
    ):
        raise RuntimeError(f"tracked path is not a portable POSIX path: {relative!r}")
    return relative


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
        raise RuntimeError(f"unsupported Git environment overrides: {overrides!r}")
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("GIT_")
    }
    environment.update(_SAFE_GIT_ENVIRONMENT)
    return environment


def _resolved_git_executable() -> Path:
    """Resolve Git once so repository state cannot redirect later calls via PATH."""

    global _GIT_EXECUTABLE
    if _GIT_EXECUTABLE is not None:
        return _GIT_EXECUTABLE
    discovered = shutil.which("git")
    if discovered is None:
        raise RuntimeError("cannot resolve an absolute Git executable")
    try:
        resolved = Path(discovered).resolve(strict=True)
    except OSError as exc:
        raise RuntimeError("cannot resolve an absolute Git executable") from exc
    if not resolved.is_absolute() or not resolved.is_file():
        raise RuntimeError("resolved Git executable is not an absolute regular file")
    _GIT_EXECUTABLE = resolved
    return resolved


def _git_command(*arguments: str) -> list[str]:
    return [
        os.fspath(_resolved_git_executable()),
        *_GIT_HARDENING_ARGUMENTS,
        *arguments,
    ]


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
        raise RuntimeError(f"git {' '.join(arguments)} failed: {message}")
    if completed.stderr:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            "Git inspection emitted unexpected stderr: "
            f"{message or '<non-text stderr>'}"
        )
    return completed.stdout


def _require_git_root(root: Path) -> None:
    payload = _git(root, "rev-parse", "--show-toplevel")
    try:
        reported = Path(payload.decode("utf-8", errors="strict").strip()).resolve(
            strict=True
        )
    except (UnicodeDecodeError, OSError) as exc:
        raise RuntimeError("Git repository root cannot be resolved safely") from exc
    if reported != root:
        raise RuntimeError("selected root is not the Git repository root")


def _optional_git(root: Path, *arguments: str) -> bytes | None:
    completed = _run_git(root, *arguments)
    if completed.returncode == 0:
        if completed.stderr:
            message = completed.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(
                "Git inspection emitted unexpected stderr: "
                f"{message or '<non-text stderr>'}"
            )
        return completed.stdout
    if completed.returncode == 1 and not completed.stderr:
        return None
    message = completed.stderr.decode("utf-8", errors="replace").strip()
    raise RuntimeError(f"git {' '.join(arguments)} failed: {message}")


def _decode_object_id(payload: bytes, *, description: str) -> str:
    try:
        object_id = payload.decode("ascii", errors="strict").strip()
    except UnicodeDecodeError as exc:
        raise RuntimeError(f"{description} is not ASCII") from exc
    if not object_id or any(character not in "0123456789abcdef" for character in object_id):
        raise RuntimeError(f"{description} is not a lowercase hexadecimal object ID")
    return object_id


def _head_identity(root: Path) -> _HeadIdentity:
    payload = _optional_git(
        root,
        "rev-parse",
        "--verify",
        "--quiet",
        "HEAD^{commit}",
    )
    if payload is None:
        return _HeadIdentity(commit=None, tree=None)
    commit = _decode_object_id(payload, description="HEAD commit")
    tree = _decode_object_id(
        _git(root, "rev-parse", "--verify", f"{commit}^{{tree}}"),
        description="HEAD tree",
    )
    return _HeadIdentity(commit=commit, tree=tree)


def _index_snapshot(
    root: Path,
    *,
    output_relative: str,
) -> _IndexSnapshot:
    head_before = _head_identity(root)
    entries: list[_IndexEntry] = []
    seen: set[str] = set()
    for record in _git(root, "ls-files", "--stage", "-z").split(b"\0"):
        if not record:
            continue
        metadata, separator, raw_path = record.partition(b"\t")
        fields = metadata.split(b" ")
        if not separator or len(fields) != 3:
            raise RuntimeError("cannot parse a Git index entry")
        mode = fields[0].decode("ascii", errors="strict")
        object_id = fields[1].decode("ascii", errors="strict")
        stage = fields[2].decode("ascii", errors="strict")
        relative = _portable_relative(raw_path)
        if relative in seen:
            raise RuntimeError(f"Git index has multiple entries for {relative!r}")
        seen.add(relative)
        if stage != "0":
            raise RuntimeError(f"Git index entry {relative!r} is unmerged")
        if relative == output_relative:
            if mode not in _REGULAR_MODES:
                raise RuntimeError(
                    f"checksum output is not a regular Git file (mode {mode})"
                )
            continue
        if _is_excluded(relative):
            continue
        if mode not in _REGULAR_MODES:
            raise RuntimeError(
                f"tracked path {relative!r} is not a regular Git file (mode {mode})"
            )
        blob = _git(root, "cat-file", "blob", object_id)
        entries.append(
            _IndexEntry(
                relative_path=relative,
                mode=mode,
                object_id=object_id,
                content_digest=hashlib.sha256(blob).hexdigest(),
            )
        )
    head_after = _head_identity(root)
    if head_before != head_after:
        raise RuntimeError("HEAD changed while reading the Git index")
    entries.sort(key=lambda entry: entry.relative_path)
    return _IndexSnapshot(head=head_before, entries=tuple(entries))


def build(output: Path, *, root: Path = ROOT) -> list[str]:
    """Return records for the current stage-zero index, excluding ``output``."""

    lexical_root = Path(os.path.abspath(os.fspath(root)))
    if lexical_root.is_symlink() or not lexical_root.is_dir():
        raise RuntimeError("repository root must be an existing non-symlink directory")
    root = lexical_root.resolve(strict=True)
    _reject_reparse_components(root, root, description="repository root")
    _git_environment()
    _require_git_root(root)
    output_candidate = output if output.is_absolute() else root / output
    output = Path(os.path.abspath(os.fspath(output_candidate)))
    try:
        output_relative = output.relative_to(root).as_posix()
    except ValueError as exc:
        raise RuntimeError("checksum output must remain inside the repository root") from exc
    if output_relative.startswith("../") or output_relative == "..":
        raise RuntimeError("checksum output must remain inside the repository root")
    _reject_reparse_components(root, output, description="checksum output")

    snapshot = _index_snapshot(root, output_relative=output_relative)
    refreshed = _index_snapshot(root, output_relative=output_relative)
    if snapshot != refreshed:
        raise RuntimeError("Git index or HEAD changed while building checksums")
    if not snapshot.entries:
        raise RuntimeError("checksum manifest would contain no eligible entries")
    return [
        f"{entry.content_digest}  {entry.relative_path}"
        for entry in snapshot.entries
    ]


def atomic_write(output: Path, lines: list[str]) -> None:
    output = Path(os.path.abspath(os.fspath(output)))
    anchor = Path(output.anchor)
    _reject_reparse_components(anchor, output, description="checksum output")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{output.name}.", dir=output.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(lines) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, output)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output = args.output.resolve()
    lines = build(output)
    atomic_write(output, lines)
    print(f"wrote {len(lines)} entries to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
