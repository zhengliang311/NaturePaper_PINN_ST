"""Create an audited source ZIP for the M-Core road-traffic model.

The creator accepts only a clean Git ``HEAD`` whose committed checksum
manifest passes the repository verifier.  It then asks one resolved Git
executable to archive that exact commit, checks every ZIP member against the
regular files in the commit, and writes a separate canonical origin record.

The record's hashes establish byte integrity only.  They do not establish that
an archive was executed, that a named compute host produced a result, or that
the road-traffic model has empirical or causal validity.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = Path("checksums.sha256")
DEFAULT_VERIFIER = Path("scripts/verify_checksums.py")
_HEX_OBJECT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", re.ASCII)
_WINDOWS_ABSOLUTE = re.compile(r"[A-Za-z]:/", re.ASCII)
_REGULAR_GIT_MODES = frozenset({"100644", "100755"})
_GIT_HARDENING_ARGUMENTS = (
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.untrackedCache=false",
)
_SAFE_GIT_ENVIRONMENT = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_TERMINAL_PROMPT": "0",
}


class SourceArchiveError(RuntimeError):
    """The source snapshot could not be archived without ambiguity."""


@dataclass(frozen=True, slots=True)
class _HeadFile:
    path: str
    mode: str
    object_id: str
    size: int
    sha256: str


def _utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            size += len(block)
            digest.update(block)
    return size, digest.hexdigest()


def _git_environment(git: Path) -> dict[str, str]:
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    environment.update(_SAFE_GIT_ENVIRONMENT)
    current_path = environment.get("PATH", "")
    environment["PATH"] = os.fspath(git.parent) + (
        os.pathsep + current_path if current_path else ""
    )
    return environment


def _resolve_git(value: Path | None) -> Path:
    candidate = os.fspath(value) if value is not None else shutil.which("git")
    if candidate is None:
        raise SourceArchiveError("cannot resolve a Git executable")
    try:
        resolved = Path(candidate).resolve(strict=True)
    except OSError as exc:
        raise SourceArchiveError("cannot resolve the selected Git executable") from exc
    if not resolved.is_absolute() or not resolved.is_file():
        raise SourceArchiveError("the selected Git executable is not an absolute regular file")
    return resolved


def _git_command(git: Path, *arguments: str) -> list[str]:
    return [os.fspath(git), *_GIT_HARDENING_ARGUMENTS, *arguments]


def _run_git(
    *,
    root: Path,
    git: Path,
    environment: dict[str, str],
    arguments: Sequence[str],
    input_bytes: bytes | None = None,
    stdout: int | BinaryIO = subprocess.PIPE,
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        _git_command(git, *arguments),
        cwd=root,
        env=environment,
        stdin=None if input_bytes is not None else subprocess.DEVNULL,
        input=input_bytes,
        stdout=stdout,
        stderr=subprocess.PIPE,
        check=False,
    )


def _git_bytes(
    root: Path,
    git: Path,
    environment: dict[str, str],
    *arguments: str,
) -> bytes:
    completed = _run_git(
        root=root,
        git=git,
        environment=environment,
        arguments=arguments,
    )
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise SourceArchiveError(f"Git {arguments[0]!r} failed: {message}")
    if completed.stderr:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise SourceArchiveError(
            f"Git inspection emitted unexpected standard error: {message or '<non-text output>'}"
        )
    assert isinstance(completed.stdout, bytes)
    return completed.stdout


def _decode_object_id(payload: bytes, *, name: str) -> str:
    try:
        value = payload.decode("ascii", errors="strict").strip()
    except UnicodeDecodeError as exc:
        raise SourceArchiveError(f"{name} is not ASCII") from exc
    if _HEX_OBJECT.fullmatch(value) is None:
        raise SourceArchiveError(f"{name} is not a lowercase Git object ID")
    return value


def _portable_member_path(raw: str, *, directory: bool) -> str:
    if type(raw) is not str or not raw:
        raise SourceArchiveError("ZIP member path must be a non-empty string")
    if "\\" in raw:
        raise SourceArchiveError(f"ZIP member path contains a backslash: {raw!r}")
    if raw.startswith("/") or _WINDOWS_ABSOLUTE.match(raw):
        raise SourceArchiveError(f"ZIP member path is absolute: {raw!r}")
    if any(ord(character) < 32 or ord(character) == 127 for character in raw):
        raise SourceArchiveError(f"ZIP member path contains a control character: {raw!r}")
    normalized = raw[:-1] if directory and raw.endswith("/") else raw
    if not normalized or (directory and not raw.endswith("/")):
        raise SourceArchiveError(f"ZIP directory member is not canonical: {raw!r}")
    if not directory and raw.endswith("/"):
        raise SourceArchiveError(f"ZIP regular-file member ends with '/': {raw!r}")
    parts = normalized.split("/")
    if any(part in {"", ".", ".."} or ":" in part for part in parts):
        raise SourceArchiveError(f"ZIP member path is not canonical: {raw!r}")
    if (
        PurePosixPath(normalized).is_absolute()
        or PurePosixPath(normalized).as_posix() != normalized
    ):
        raise SourceArchiveError(f"ZIP member path is not portable POSIX form: {raw!r}")
    return normalized + ("/" if directory else "")


def _decode_tree_path(raw: bytes) -> str:
    try:
        value = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise SourceArchiveError("a HEAD path is not valid UTF-8") from exc
    return _portable_member_path(value, directory=False)


def _head_identity(root: Path, git: Path, environment: dict[str, str]) -> tuple[str, str]:
    commit = _decode_object_id(
        _git_bytes(root, git, environment, "rev-parse", "--verify", "HEAD^{commit}"),
        name="HEAD commit",
    )
    tree = _decode_object_id(
        _git_bytes(root, git, environment, "rev-parse", "--verify", f"{commit}^{{tree}}"),
        name="HEAD tree",
    )
    return commit, tree


def _require_clean_head(root: Path, git: Path, environment: dict[str, str]) -> None:
    status = _git_bytes(
        root,
        git,
        environment,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
    )
    if status:
        raise SourceArchiveError("the repository must have a clean Git HEAD")


def _parse_head_tree(
    root: Path,
    git: Path,
    environment: dict[str, str],
    commit: str,
) -> list[tuple[str, str, str]]:
    payload = _git_bytes(
        root,
        git,
        environment,
        "ls-tree",
        "-r",
        "-z",
        "--full-tree",
        commit,
    )
    rows: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for record in payload.split(b"\0"):
        if not record:
            continue
        metadata, separator, raw_path = record.partition(b"\t")
        fields = metadata.split(b" ")
        if not separator or len(fields) != 3:
            raise SourceArchiveError("cannot parse a Git HEAD tree entry")
        try:
            mode, object_type, object_id = (
                field.decode("ascii", errors="strict") for field in fields
            )
        except UnicodeDecodeError as exc:
            raise SourceArchiveError("Git HEAD tree metadata is not ASCII") from exc
        path = _decode_tree_path(raw_path)
        if path in seen:
            raise SourceArchiveError(f"Git HEAD contains duplicate path {path!r}")
        seen.add(path)
        if mode not in _REGULAR_GIT_MODES or object_type != "blob":
            raise SourceArchiveError(
                f"Git HEAD path {path!r} is not an allowed regular file ({mode} {object_type})"
            )
        if _HEX_OBJECT.fullmatch(object_id) is None:
            raise SourceArchiveError(f"Git HEAD path {path!r} has an invalid object ID")
        rows.append((path, mode, object_id))
    if not rows:
        raise SourceArchiveError("Git HEAD contains no regular files")
    return rows


def _load_head_files(
    root: Path,
    git: Path,
    environment: dict[str, str],
    rows: Sequence[tuple[str, str, str]],
) -> tuple[_HeadFile, ...]:
    request = b"".join(object_id.encode("ascii") + b"\n" for _, _, object_id in rows)
    completed = _run_git(
        root=root,
        git=git,
        environment=environment,
        arguments=("cat-file", "--batch"),
        input_bytes=request,
    )
    if completed.returncode != 0 or completed.stderr:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise SourceArchiveError(f"cannot read Git HEAD blobs: {message}")
    assert isinstance(completed.stdout, bytes)
    payload = completed.stdout
    cursor = 0
    files: list[_HeadFile] = []
    for path, mode, expected_object_id in rows:
        newline = payload.find(b"\n", cursor)
        if newline < 0:
            raise SourceArchiveError("Git batch output ended before a blob header")
        header = payload[cursor:newline].split(b" ")
        cursor = newline + 1
        if len(header) != 3:
            raise SourceArchiveError("Git batch returned a malformed blob header")
        try:
            observed_object_id = header[0].decode("ascii", errors="strict")
            object_type = header[1].decode("ascii", errors="strict")
            size = int(header[2].decode("ascii", errors="strict"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise SourceArchiveError("Git batch blob header is invalid") from exc
        if observed_object_id != expected_object_id or object_type != "blob" or size < 0:
            raise SourceArchiveError("Git batch blob identity disagrees with HEAD")
        end = cursor + size
        if end >= len(payload) or payload[end : end + 1] != b"\n":
            raise SourceArchiveError("Git batch blob framing is invalid")
        content = payload[cursor:end]
        cursor = end + 1
        files.append(
            _HeadFile(
                path=path,
                mode=mode,
                object_id=expected_object_id,
                size=size,
                sha256=_sha256_bytes(content),
            )
        )
    if cursor != len(payload):
        raise SourceArchiveError("Git batch returned unexpected trailing bytes")
    return tuple(files)


def _preflight_record(
    *,
    root: Path,
    verifier: Path,
    manifest: Path,
    environment: dict[str, str],
) -> dict[str, Any]:
    arguments = [
        os.fspath(Path(sys.executable).resolve()),
        "-B",
        os.fspath(verifier),
        "--root",
        os.fspath(root),
        "--manifest",
        os.fspath(manifest),
        "--tracked-policy",
        "head",
    ]
    started = _utc_now()
    completed = subprocess.run(
        arguments,
        cwd=root,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    finished = _utc_now()
    record = {
        "arguments": arguments,
        "started_at_utc": started,
        "finished_at_utc": finished,
        "exit_code": completed.returncode,
        "stdout_byte_count": len(completed.stdout),
        "stdout_sha256": _sha256_bytes(completed.stdout),
        "stdout_base64": base64.b64encode(completed.stdout).decode("ascii"),
        "stderr_byte_count": len(completed.stderr),
        "stderr_sha256": _sha256_bytes(completed.stderr),
        "stderr_base64": base64.b64encode(completed.stderr).decode("ascii"),
    }
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise SourceArchiveError(
            "checksum verification with tracked_policy=head did not pass; "
            f"exit code {completed.returncode}: {message or '<no standard error>'}"
        )
    return record


def _expected_directories(files: Sequence[_HeadFile]) -> set[str]:
    directories: set[str] = set()
    for item in files:
        parts = item.path.split("/")[:-1]
        for end in range(1, len(parts) + 1):
            directories.add("/".join(parts[:end]) + "/")
    return directories


def _audit_zip(
    path: Path, expected_files: Sequence[_HeadFile]
) -> tuple[list[dict[str, Any]], int, str]:
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise SourceArchiveError("cannot read the completed ZIP archive") from exc
    expected = {item.path: item for item in expected_files}
    expected_directories = _expected_directories(expected_files)
    observed_files: set[str] = set()
    observed_directories: set[str] = set()
    observed_all: set[str] = set()
    members: list[dict[str, Any]] = []
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload), mode="r")
    except zipfile.BadZipFile as exc:
        raise SourceArchiveError("Git did not produce a readable ZIP archive") from exc
    with archive:
        for info in archive.infolist():
            is_directory = info.is_dir()
            member_path = _portable_member_path(info.filename, directory=is_directory)
            if member_path in observed_all:
                raise SourceArchiveError(f"ZIP contains duplicate member {member_path!r}")
            observed_all.add(member_path)
            if info.flag_bits & 0x1:
                raise SourceArchiveError(f"ZIP member {member_path!r} is encrypted")
            unix_mode = (info.external_attr >> 16) & 0xFFFF
            if unix_mode:
                file_type = stat.S_IFMT(unix_mode)
                allowed_type = stat.S_IFDIR if is_directory else stat.S_IFREG
                if file_type not in {0, allowed_type}:
                    raise SourceArchiveError(
                        f"ZIP member {member_path!r} is a link or special file"
                    )
            try:
                with archive.open(info, mode="r") as handle:
                    digest = hashlib.sha256()
                    actual_size = 0
                    for block in iter(lambda: handle.read(1024 * 1024), b""):
                        actual_size += len(block)
                        digest.update(block)
            except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                raise SourceArchiveError(f"cannot read ZIP member {member_path!r}") from exc
            if actual_size != info.file_size:
                raise SourceArchiveError(f"ZIP member {member_path!r} size metadata disagrees")
            content_sha256 = digest.hexdigest()
            if is_directory:
                if actual_size != 0:
                    raise SourceArchiveError(f"ZIP directory {member_path!r} is not empty")
                observed_directories.add(member_path)
                kind = "directory"
            else:
                source = expected.get(member_path)
                if source is None:
                    raise SourceArchiveError(
                        f"ZIP contains unexpected regular file {member_path!r}"
                    )
                if actual_size != source.size or content_sha256 != source.sha256:
                    raise SourceArchiveError(
                        f"ZIP member {member_path!r} does not equal its Git HEAD blob"
                    )
                observed_files.add(member_path)
                kind = "regular_file"
            members.append(
                {
                    "path": member_path,
                    "kind": kind,
                    "size": actual_size,
                    "content_sha256": content_sha256,
                }
            )
    if observed_files != set(expected):
        missing = sorted(set(expected) - observed_files)
        extra = sorted(observed_files - set(expected))
        raise SourceArchiveError(
            "ZIP regular-file member set differs from Git HEAD; "
            f"missing={missing!r}, extra={extra!r}"
        )
    if observed_directories != expected_directories:
        missing = sorted(expected_directories - observed_directories)
        extra = sorted(observed_directories - expected_directories)
        raise SourceArchiveError(
            f"ZIP directory member set differs from Git HEAD; missing={missing!r}, extra={extra!r}"
        )
    return members, len(payload), _sha256_bytes(payload)


def _reserve_outputs(archive: Path, record: Path) -> tuple[BinaryIO, BinaryIO]:
    archive.parent.mkdir(parents=True, exist_ok=True)
    record.parent.mkdir(parents=True, exist_ok=True)
    archive_fd = os.open(archive, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        record_fd = os.open(record, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except BaseException:
        os.close(archive_fd)
        archive.unlink(missing_ok=True)
        raise
    return os.fdopen(archive_fd, "wb"), os.fdopen(record_fd, "wb")


def create_source_archive(
    *,
    output: Path,
    record: Path,
    root: Path = ROOT,
    manifest: Path = DEFAULT_MANIFEST,
    verifier: Path = DEFAULT_VERIFIER,
    git_executable: Path | None = None,
) -> dict[str, Any]:
    """Create one new ZIP and one new canonical origin record."""

    try:
        resolved_root = root.resolve(strict=True)
    except OSError as exc:
        raise SourceArchiveError("repository root does not exist") from exc
    if not resolved_root.is_dir() or resolved_root.is_symlink():
        raise SourceArchiveError("repository root must be a non-link directory")
    output = output.resolve()
    record = record.resolve()
    if output == record:
        raise SourceArchiveError("archive and origin-record paths must differ")
    if output.exists() or record.exists():
        raise FileExistsError("archive and origin-record outputs must both be new paths")
    manifest_path = (
        (resolved_root / manifest).resolve() if not manifest.is_absolute() else manifest.resolve()
    )
    verifier_path = (
        (resolved_root / verifier).resolve() if not verifier.is_absolute() else verifier.resolve()
    )
    for path, name in ((manifest_path, "manifest"), (verifier_path, "verifier")):
        try:
            path.relative_to(resolved_root)
        except ValueError as exc:
            raise SourceArchiveError(f"{name} must remain inside the repository root") from exc
        if not path.is_file() or path.is_symlink():
            raise SourceArchiveError(f"{name} must be a regular non-link file")

    git = _resolve_git(git_executable)
    environment = _git_environment(git)
    git_size, git_sha256 = _sha256_file(git)
    manifest_size, manifest_sha256 = _sha256_file(manifest_path)
    verifier_size, verifier_sha256 = _sha256_file(verifier_path)
    preflight = _preflight_record(
        root=resolved_root,
        verifier=verifier_path,
        manifest=manifest_path,
        environment=environment,
    )
    if _sha256_file(manifest_path) != (manifest_size, manifest_sha256):
        raise SourceArchiveError("manifest bytes changed during checksum verification")
    if _sha256_file(verifier_path) != (verifier_size, verifier_sha256):
        raise SourceArchiveError("verifier bytes changed during checksum verification")
    if _sha256_file(git) != (git_size, git_sha256):
        raise SourceArchiveError("Git executable bytes changed during checksum verification")
    _require_clean_head(resolved_root, git, environment)
    top_level = Path(
        _git_bytes(resolved_root, git, environment, "rev-parse", "--show-toplevel")
        .decode("utf-8", errors="strict")
        .strip()
    ).resolve(strict=True)
    if top_level != resolved_root:
        raise SourceArchiveError("selected root is not the Git repository root")
    commit, tree = _head_identity(resolved_root, git, environment)
    tree_rows = _parse_head_tree(resolved_root, git, environment, commit)
    head_files = _load_head_files(resolved_root, git, environment, tree_rows)

    archive_handle: BinaryIO | None = None
    record_handle: BinaryIO | None = None
    outputs_reserved = False
    completed_successfully = False
    try:
        archive_handle, record_handle = _reserve_outputs(output, record)
        # From this point onward both O_EXCL-created paths belong to this
        # invocation.  If reservation itself fails, it is responsible for
        # cleaning only the path it actually created; the outer cleanup must
        # not unlink a competing writer's path.
        outputs_reserved = True
        archive_arguments = ("archive", "--format=zip", commit)
        archive_started = _utc_now()
        completed = _run_git(
            root=resolved_root,
            git=git,
            environment=environment,
            arguments=archive_arguments,
            stdout=archive_handle,
        )
        archive_handle.flush()
        os.fsync(archive_handle.fileno())
        archive_handle.close()
        archive_handle = None
        archive_finished = _utc_now()
        if completed.returncode != 0 or completed.stderr:
            message = completed.stderr.decode("utf-8", errors="replace").strip()
            raise SourceArchiveError(f"Git archive did not complete cleanly: {message}")
        members, archive_size, archive_sha256 = _audit_zip(output, head_files)
        if _head_identity(resolved_root, git, environment) != (commit, tree):
            raise SourceArchiveError("Git HEAD changed while the archive was created")
        if _sha256_file(manifest_path) != (manifest_size, manifest_sha256):
            raise SourceArchiveError("manifest bytes changed while the archive was created")
        if _sha256_file(verifier_path) != (verifier_size, verifier_sha256):
            raise SourceArchiveError("verifier bytes changed while the archive was created")
        if _sha256_file(git) != (git_size, git_sha256):
            raise SourceArchiveError("Git executable bytes changed while the archive was created")

        body: dict[str, Any] = {
            "schema_version": "0.1.0",
            "purpose": "m_core_urban_road_traffic_model_source_archive_origin",
            "status": "SOURCE_ARCHIVE_CREATED_AND_AUDITED",
            "source": {
                "requested_revision": "HEAD",
                "head_commit": commit,
                "head_tree": tree,
                "clean_head_required": True,
                "regular_file_count": len(head_files),
            },
            "checksum_preflight": preflight,
            "verified_inputs": {
                "manifest": {
                    "path": manifest_path.relative_to(resolved_root).as_posix(),
                    "byte_count": manifest_size,
                    "sha256": manifest_sha256,
                },
                "verifier": {
                    "path": verifier_path.relative_to(resolved_root).as_posix(),
                    "byte_count": verifier_size,
                    "sha256": verifier_sha256,
                },
            },
            "creation": {
                "archive_format": "zip",
                "git_arguments": list(archive_arguments),
                "git_executable": os.fspath(git),
                "git_executable_byte_count": git_size,
                "git_executable_sha256": git_sha256,
                "repository_root": os.fspath(resolved_root),
                "archive_output": os.fspath(output),
                "origin_record_output": os.fspath(record),
                "started_at_utc": archive_started,
                "finished_at_utc": archive_finished,
            },
            "archive": {
                "byte_count": archive_size,
                "sha256": archive_sha256,
                "member_count": len(members),
                "regular_file_member_count": sum(
                    item["kind"] == "regular_file" for item in members
                ),
                "directory_member_count": sum(item["kind"] == "directory" for item in members),
                "members": members,
            },
            "integrity_scope": {
                "record_self_hash_role": "accidental_byte_change_detection_only",
                "record_self_hash_preimage": (
                    "canonical_json_without_record_content_sha256_with_terminal_lf"
                ),
                "archive_execution_proven": False,
                "compute_host_identity_proven": False,
                "empirical_or_causal_road_traffic_claim_proven": False,
            },
        }
        body["record_content_sha256"] = _sha256_bytes(_canonical_bytes(body))
        payload = _canonical_bytes(body)
        record_handle.write(payload)
        record_handle.flush()
        os.fsync(record_handle.fileno())
        record_handle.close()
        record_handle = None
        if _sha256_file(output) != (archive_size, archive_sha256):
            raise SourceArchiveError("archive bytes changed before origin-record publication")
        if record.read_bytes() != payload:
            raise SourceArchiveError("origin-record bytes differ from canonical serialization")
        completed_successfully = True
        return body
    finally:
        if archive_handle is not None:
            archive_handle.close()
        if record_handle is not None:
            record_handle.close()
        if outputs_reserved and not completed_successfully:
            output.unlink(missing_ok=True)
            record.unlink(missing_ok=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create an audited M-Core urban road-traffic source ZIP from clean HEAD."
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--record", required=True, type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--verifier", type=Path, default=DEFAULT_VERIFIER)
    parser.add_argument("--git-executable", type=Path)
    args = parser.parse_args(argv)
    try:
        result = create_source_archive(**vars(args))
    except Exception as exc:
        print(
            f"M-Core source archive creation failed: {type(exc).__name__}: {exc}", file=sys.stderr
        )
        return 1
    print(
        json.dumps(
            {
                "archive_sha256": result["archive"]["sha256"],
                "head_commit": result["source"]["head_commit"],
                "head_tree": result["source"]["head_tree"],
                "member_count": result["archive"]["member_count"],
                "record_content_sha256": result["record_content_sha256"],
            },
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
