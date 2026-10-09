"""Run the fixed two-repeat M-Core roster on one CPU host.

This wrapper binds the actually received source archive to a newly extracted
source tree, captures checksum verification before and after execution, and
retains subprocess output without shell redirection.  Its hashes support byte
integrity and transfer comparison only; they do not prove host identity,
execution provenance, or a scientific road-traffic claim.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import time
import zipfile
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

_HEX40_OR_64 = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", re.ASCII)
_HEX64 = re.compile(r"[0-9a-f]{64}", re.ASCII)
_HOST_RUNS = {
    "cpu1": (("cpu1_r1", 1), ("cpu1_r2", 2)),
    "cpu2": (("cpu2_r1", 1), ("cpu2_r2", 2)),
}
_THREAD_ENVIRONMENT = {
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
    "PYTHONHASHSEED": "0",
    "PYTHONNOUSERSITE": "1",
}
_REMOVED_PYTHON_ENVIRONMENT = ("PYTHONHOME", "PYTHONPATH")
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


class HostRosterError(RuntimeError):
    """The host roster could not be executed without ambiguity."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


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
    byte_count = 0
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            byte_count += len(block)
            digest.update(block)
    return byte_count, digest.hexdigest()


def _exact_digest(value: object, *, name: str, revision: bool = False) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    pattern = _HEX40_OR_64 if revision else _HEX64
    if pattern.fullmatch(value) is None:
        raise ValueError(f"{name} is not a lowercase digest of the expected length")
    return value


def _lexical_absolute(path: Path) -> Path:
    return Path(os.path.abspath(os.fspath(path)))


def _is_reparse_or_link(path: Path) -> bool:
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return False
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if is_junction is not None and is_junction():
        return True
    return bool(getattr(metadata, "st_file_attributes", 0) & _FILE_ATTRIBUTE_REPARSE_POINT)


def _reject_existing_path_chain(path: Path, *, description: str) -> None:
    cursor = path
    existing: list[Path] = []
    while True:
        if cursor.exists() or _is_reparse_or_link(cursor):
            existing.append(cursor)
        if cursor.parent == cursor:
            break
        cursor = cursor.parent
    for component in reversed(existing):
        if _is_reparse_or_link(component):
            raise HostRosterError(f"{description} traverses a link or reparse point")


def _inside(parent: Path, child: Path) -> bool:
    try:
        child.relative_to(parent)
    except ValueError:
        return False
    return True


def _require_regular_single_link(path: Path, *, description: str) -> Path:
    _reject_existing_path_chain(_lexical_absolute(path), description=description)
    try:
        resolved = path.resolve(strict=True)
        metadata = path.stat(follow_symlinks=False)
    except OSError as exc:
        raise HostRosterError(f"cannot inspect {description}") from exc
    if _is_reparse_or_link(path) or not stat.S_ISREG(metadata.st_mode):
        raise HostRosterError(f"{description} must be a regular non-link file")
    if getattr(metadata, "st_nlink", 1) != 1:
        raise HostRosterError(f"{description} must not be a hard link")
    return resolved


def _portable_relative(raw: str, *, directory: bool = False) -> str:
    if type(raw) is not str or not raw or "\\" in raw:
        raise HostRosterError("ZIP member is not a portable relative path")
    if any(ord(character) < 32 or ord(character) == 127 for character in raw):
        raise HostRosterError("ZIP member contains a control character")
    expected_suffix = raw.endswith("/")
    if directory != expected_suffix:
        raise HostRosterError("ZIP member directory marker is inconsistent")
    candidate = raw[:-1] if directory else raw
    if not candidate or candidate.startswith("/"):
        raise HostRosterError("ZIP member is absolute or empty")
    parts = candidate.split("/")
    if any(part in {"", ".", ".."} or ":" in part for part in parts):
        raise HostRosterError("ZIP member has a non-portable path component")
    if PurePosixPath(candidate).as_posix() != candidate:
        raise HostRosterError("ZIP member path is not canonical")
    return candidate + ("/" if directory else "")


def _zip_regular_member(info: zipfile.ZipInfo) -> bool:
    unix_mode = (info.external_attr >> 16) & 0xFFFF
    if unix_mode == 0:
        return not info.is_dir()
    return stat.S_ISREG(unix_mode)


def _zip_directory_member(info: zipfile.ZipInfo) -> bool:
    unix_mode = (info.external_attr >> 16) & 0xFFFF
    if unix_mode == 0:
        return info.is_dir()
    return stat.S_ISDIR(unix_mode)


def _archive_members(payload: bytes) -> tuple[list[dict[str, object]], dict[str, tuple[int, str]]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload), mode="r")
    except (OSError, zipfile.BadZipFile) as exc:
        raise HostRosterError("source archive is not a readable ZIP") from exc
    rows: list[dict[str, object]] = []
    files: dict[str, tuple[int, str]] = {}
    seen: set[str] = set()
    with archive:
        for info in archive.infolist():
            directory = info.is_dir()
            relative = _portable_relative(info.filename, directory=directory)
            if relative in seen:
                raise HostRosterError(f"duplicate ZIP member: {relative!r}")
            seen.add(relative)
            if directory:
                if not _zip_directory_member(info):
                    raise HostRosterError("ZIP directory member mode is invalid")
                rows.append(
                    {
                        "relative_path": relative,
                        "kind": "directory",
                        "byte_count": 0,
                        "sha256": _sha256_bytes(b""),
                    }
                )
                continue
            if not _zip_regular_member(info):
                raise HostRosterError("ZIP contains a link or non-regular member")
            try:
                payload = archive.read(info)
            except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                raise HostRosterError("cannot read a ZIP member") from exc
            digest = _sha256_bytes(payload)
            if info.file_size != len(payload):
                raise HostRosterError("ZIP member size is inconsistent")
            files[relative] = (len(payload), digest)
            rows.append(
                {
                    "relative_path": relative,
                    "kind": "regular_file",
                    "byte_count": len(payload),
                    "sha256": digest,
                }
            )
    rows.sort(key=lambda item: str(item["relative_path"]))
    return rows, files


def _scan_regular_tree(root: Path) -> dict[str, tuple[int, str]]:
    files: dict[str, tuple[int, str]] = {}

    def visit(directory: Path) -> None:
        try:
            entries = sorted(os.scandir(directory), key=lambda item: item.name)
        except OSError as exc:
            raise HostRosterError("cannot enumerate extracted source tree") from exc
        for entry in entries:
            path = Path(entry.path)
            try:
                # ``DirEntry.stat`` can report ``st_nlink=0`` for a newly
                # created Windows file even though an immediate path-level
                # stat reports the stable link count.  Use the path-level
                # observation for the retained integrity decision.
                metadata = path.stat(follow_symlinks=False)
            except OSError as exc:
                raise HostRosterError("cannot inspect extracted source entry") from exc
            if entry.is_symlink() or bool(
                getattr(metadata, "st_file_attributes", 0) & _FILE_ATTRIBUTE_REPARSE_POINT
            ):
                raise HostRosterError("extracted source tree contains a link or reparse point")
            if stat.S_ISDIR(metadata.st_mode):
                visit(path)
                continue
            if not stat.S_ISREG(metadata.st_mode):
                raise HostRosterError("extracted source tree contains a non-regular file")
            if getattr(metadata, "st_nlink", 1) != 1:
                relative = path.relative_to(root).as_posix()
                raise HostRosterError(
                    "scanned tree contains a file with an ambiguous link count: "
                    f"{relative!r} nlink={getattr(metadata, 'st_nlink', None)!r}"
                )
            relative = path.relative_to(root).as_posix()
            files[relative] = _sha256_file(path)

    visit(root)
    return files


def _exclusive_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _artifact_record(path: Path, root: Path, *, role: str) -> dict[str, object]:
    resolved = _require_regular_single_link(path, description=f"artifact {path.name!r}")
    if not _inside(root, resolved):
        raise HostRosterError("artifact escaped the evidence root")
    byte_count, digest = _sha256_file(resolved)
    return {
        "relative_path": resolved.relative_to(root).as_posix(),
        "role": role,
        "byte_count": byte_count,
        "sha256": digest,
    }


def _clean_child_environment() -> dict[str, str]:
    environment = dict(os.environ)
    for name in _REMOVED_PYTHON_ENVIRONMENT:
        environment.pop(name, None)
    environment.update(_THREAD_ENVIRONMENT)
    return environment


def _input_observations(
    paths: Mapping[str, Path] | None, *, root: Path
) -> dict[str, dict[str, object]]:
    observations: dict[str, dict[str, object]] = {}
    for name, path in sorted((paths or {}).items()):
        try:
            resolved = _require_regular_single_link(path, description=f"{name} process input")
            if not _inside(root, resolved):
                raise HostRosterError(f"{name} process input escaped the source root")
            size, digest = _sha256_file(resolved)
        except (HostRosterError, OSError) as exc:
            observations[name] = {"state": "INVALID", "reason": str(exc)[:1000]}
        else:
            observations[name] = {
                "state": "REGULAR_FILE",
                "relative_path": resolved.relative_to(root).as_posix(),
                "byte_count": size,
                "sha256": digest,
            }
    return observations


def _process_evidence(
    *,
    arguments: Sequence[str],
    cwd: Path,
    environment: Mapping[str, str],
    stdout_path: Path,
    stderr_path: Path,
    metadata_path: Path,
    evidence_root: Path,
    process_role: str,
    output_paths: Mapping[str, Path] | None = None,
    input_paths: Mapping[str, Path] | None = None,
    input_root: Path | None = None,
) -> dict[str, object]:
    observation_root = cwd if input_root is None else input_root
    input_state_before = _input_observations(input_paths, root=observation_root)
    started = _utc_now()
    monotonic_start = time.perf_counter()
    launch_error: dict[str, str] | None = None
    try:
        completed = subprocess.run(
            list(arguments),
            cwd=cwd,
            env=dict(environment),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
        )
        exit_code: int | None = completed.returncode
        stdout = completed.stdout
        stderr = completed.stderr
    except OSError as exc:
        exit_code = None
        stdout = b""
        stderr = b""
        launch_error = {
            "exception_type": type(exc).__name__,
            "message": str(exc)[:1000],
        }
    finished = _utc_now()
    elapsed = time.perf_counter() - monotonic_start
    input_state_after = _input_observations(input_paths, root=observation_root)
    _exclusive_write(stdout_path, stdout)
    _exclusive_write(stderr_path, stderr)
    output_state: dict[str, object] = {}
    for name, path in sorted((output_paths or {}).items()):
        if path.exists():
            try:
                resolved = _require_regular_single_link(path, description=f"{name} output")
            except HostRosterError as exc:
                output_state[name] = {"state": "INVALID", "reason": str(exc)}
            else:
                size, digest = _sha256_file(resolved)
                output_state[name] = {
                    "state": "REGULAR_FILE",
                    "relative_path": resolved.relative_to(evidence_root).as_posix()
                    if _inside(evidence_root, resolved)
                    else os.fspath(resolved),
                    "byte_count": size,
                    "sha256": digest,
                }
        else:
            output_state[name] = {"state": "MISSING"}
    record: dict[str, object] = {
        "schema_version": "0.1.0",
        "process_role": process_role,
        "arguments": list(arguments),
        "working_directory": os.fspath(cwd),
        "started_at_utc": started,
        "finished_at_utc": finished,
        "elapsed_seconds": elapsed,
        "exit_code": exit_code,
        "launch_error": launch_error,
        "input_state_before": input_state_before,
        "input_state_after": input_state_after,
        "stdout": {
            "relative_path": stdout_path.relative_to(evidence_root).as_posix(),
            "byte_count": len(stdout),
            "sha256": _sha256_bytes(stdout),
        },
        "stderr": {
            "relative_path": stderr_path.relative_to(evidence_root).as_posix(),
            "byte_count": len(stderr),
            "sha256": _sha256_bytes(stderr),
        },
        "output_state": output_state,
    }
    _exclusive_write(metadata_path, _canonical_bytes(record))
    return record


def _inventory(evidence_root: Path, role_by_path: Mapping[str, str]) -> list[dict[str, object]]:
    files = _scan_regular_tree(evidence_root)
    observed = set(files)
    expected = set(role_by_path)
    if observed != expected:
        missing = sorted(expected - observed)
        extra = sorted(observed - expected)
        raise HostRosterError(f"evidence roster drifted; missing={missing!r}, extra={extra!r}")
    return [
        {
            "relative_path": relative,
            "role": role_by_path[relative],
            "byte_count": files[relative][0],
            "sha256": files[relative][1],
        }
        for relative in sorted(files)
    ]


def _safe_error(exc: Exception, *, stage: str) -> dict[str, str]:
    return {
        "stage": stage,
        "exception_type": type(exc).__name__,
        "message": str(exc)[:1000],
    }


def execute_host_roster(
    *,
    host_role: str,
    source_root: Path,
    evidence_root: Path,
    source_archive: Path,
    source_archive_sha256: str,
    source_commit: str,
    source_tree: str,
) -> tuple[dict[str, Any], bool]:
    """Execute one host's fixed two-repeat roster and return its manifest."""

    if type(host_role) is not str or host_role not in _HOST_RUNS:
        raise ValueError("host_role must be exactly cpu1 or cpu2")
    archive_expected = _exact_digest(source_archive_sha256, name="source_archive_sha256")
    commit = _exact_digest(source_commit, name="source_commit", revision=True)
    tree = _exact_digest(source_tree, name="source_tree", revision=True)
    source_root = _require_regular_source_directory(source_root)
    source_archive = _require_regular_single_link(source_archive, description="source archive")
    evidence_root = _lexical_absolute(evidence_root)
    _reject_existing_path_chain(evidence_root.parent, description="evidence root")
    if evidence_root.exists():
        raise FileExistsError("evidence root must be a new path")
    if (
        _inside(source_root, evidence_root)
        or _inside(evidence_root, source_root)
        or _inside(source_root, source_archive)
        or _inside(evidence_root, source_archive)
    ):
        raise HostRosterError("source, archive and evidence paths must be separate")
    evidence_root.parent.mkdir(parents=True, exist_ok=True)
    os.mkdir(evidence_root)

    role_by_path: dict[str, str] = {}

    def write(relative: str, payload: bytes, role: str) -> Path:
        if relative in role_by_path:
            raise HostRosterError(f"duplicate evidence path: {relative}")
        target = evidence_root.joinpath(*relative.split("/"))
        _exclusive_write(target, payload)
        role_by_path[relative] = role
        return target

    stage = "source_archive_observation"
    archive_observation: dict[str, Any]
    archive_files: dict[str, tuple[int, str]] = {}
    source_ready = False
    try:
        # Hash and parse the same immutable in-memory observation.  Separate
        # path reads could otherwise bind the digest of one concurrently
        # replaced archive to the member roster of another.
        archive_payload = source_archive.read_bytes()
        archive_size = len(archive_payload)
        archive_digest = _sha256_bytes(archive_payload)
        members, archive_files = _archive_members(archive_payload)
        extracted_files = _scan_regular_tree(source_root)
        archive_matches_expected = archive_digest == archive_expected
        extracted_tree_matches_archive = extracted_files == archive_files
        archive_observation = {
            "schema_version": "0.1.0",
            "status": (
                "PASS" if archive_matches_expected and extracted_tree_matches_archive else "FAIL"
            ),
            "source_archive_path": os.fspath(source_archive),
            "observed_archive_byte_count": archive_size,
            "observed_archive_sha256": archive_digest,
            "expected_archive_sha256": archive_expected,
            "archive_matches_expected_sha256": archive_matches_expected,
            "archive_member_count": len(members),
            "archive_regular_file_count": len(archive_files),
            "extracted_regular_file_count": len(extracted_files),
            "extracted_tree_matches_archive": extracted_tree_matches_archive,
            "archive_members": members,
            "integrity_scope": "byte_integrity_and_extracted_tree_identity_only",
        }
        source_ready = archive_matches_expected and extracted_tree_matches_archive
    except Exception as exc:
        archive_observation = {
            "schema_version": "0.1.0",
            "status": "ERROR",
            "error": _safe_error(exc, stage=stage),
            "expected_archive_sha256": archive_expected,
            "integrity_scope": "byte_integrity_and_extracted_tree_identity_only",
        }
    write(
        "source_archive_observation.json",
        _canonical_bytes(archive_observation),
        "received_source_observation",
    )

    environment = _clean_child_environment()
    python = os.fspath(Path(sys.executable).resolve(strict=True))
    verifier = source_root / "scripts" / "verify_checksums.py"
    runner = source_root / "scripts" / "run_m_core_finite_amplitude_v01.py"
    manifest_source = source_root / "checksums.sha256"
    source_tools: dict[str, object] = {}
    for name, path in (
        ("checksum_verifier", verifier),
        ("m_core_runner", runner),
        ("checksum_manifest", manifest_source),
    ):
        try:
            resolved = _require_regular_single_link(path, description=name)
        except HostRosterError as exc:
            source_tools[name] = {"state": "INVALID", "reason": str(exc)}
            source_ready = False
        else:
            size, digest = _sha256_file(resolved)
            source_tools[name] = {
                "state": "REGULAR_FILE",
                "relative_path": resolved.relative_to(source_root).as_posix(),
                "byte_count": size,
                "sha256": digest,
            }

    checksum_input_expected = {
        name: source_tools[name] for name in ("checksum_manifest", "checksum_verifier")
    }

    preflight: dict[str, object] | None = None
    runs: list[dict[str, object]] = []
    postflight: dict[str, object] | None = None
    post_execution_source_tree: dict[str, object] | None = None
    if source_ready:
        pre_args = [
            python,
            "-s",
            "-B",
            os.fspath(verifier),
            "--root",
            os.fspath(source_root),
            "--manifest",
            os.fspath(manifest_source),
            "--tracked-policy",
            "none",
        ]
        for relative, role in (
            ("checksums/preflight.stdout.bin", "checksum_preflight_stdout"),
            ("checksums/preflight.stderr.bin", "checksum_preflight_stderr"),
            ("checksums/preflight.metadata.json", "checksum_preflight_metadata"),
        ):
            role_by_path[relative] = role
        preflight = _process_evidence(
            arguments=pre_args,
            cwd=source_root,
            environment=environment,
            stdout_path=evidence_root / "checksums" / "preflight.stdout.bin",
            stderr_path=evidence_root / "checksums" / "preflight.stderr.bin",
            metadata_path=evidence_root / "checksums" / "preflight.metadata.json",
            evidence_root=evidence_root,
            process_role="checksum_preflight",
            input_paths={
                "checksum_manifest": manifest_source,
                "checksum_verifier": verifier,
            },
            input_root=source_root,
        )

        if (
            preflight["exit_code"] == 0
            and preflight["input_state_before"] == checksum_input_expected
            and preflight["input_state_after"] == checksum_input_expected
        ):
            for run_position, (run_label, repeat_index) in enumerate(
                _HOST_RUNS[host_role], start=1
            ):
                run_dir = evidence_root / "runs" / f"r{run_position}"
                report_path = run_dir / f"m_core_v01_{run_label}.report.json"
                receipt_path = run_dir / f"m_core_v01_{run_label}.receipt.json"
                run_args = [
                    python,
                    "-s",
                    "-B",
                    os.fspath(runner),
                    "--output",
                    os.fspath(report_path),
                    "--receipt",
                    os.fspath(receipt_path),
                    "--source-archive-sha256",
                    archive_expected,
                    "--source-commit",
                    commit,
                    "--source-tree",
                    tree,
                    "--run-label",
                    run_label,
                    "--repeat-index",
                    str(repeat_index),
                ]
                prefix = f"runs/r{run_position}"
                for relative, role in (
                    (f"{prefix}/runner.stdout.bin", "run_stdout"),
                    (f"{prefix}/runner.stderr.bin", "run_stderr"),
                    (f"{prefix}/process.metadata.json", "run_process_metadata"),
                ):
                    role_by_path[relative] = role
                process = _process_evidence(
                    arguments=run_args,
                    cwd=source_root,
                    environment=environment,
                    stdout_path=run_dir / "runner.stdout.bin",
                    stderr_path=run_dir / "runner.stderr.bin",
                    metadata_path=run_dir / "process.metadata.json",
                    evidence_root=evidence_root,
                    process_role=f"m_core_run_{run_label}",
                    output_paths={"report": report_path, "receipt": receipt_path},
                )
                for output_path, role in (
                    (report_path, "report"),
                    (receipt_path, "receipt"),
                ):
                    if output_path.exists():
                        role_by_path[output_path.relative_to(evidence_root).as_posix()] = role
                runs.append(
                    {
                        "run_label": run_label,
                        "repeat_index": repeat_index,
                        "process": process,
                    }
                )

            for relative, role in (
                ("checksums/postflight.stdout.bin", "checksum_postflight_stdout"),
                ("checksums/postflight.stderr.bin", "checksum_postflight_stderr"),
                ("checksums/postflight.metadata.json", "checksum_postflight_metadata"),
            ):
                role_by_path[relative] = role
            postflight = _process_evidence(
                arguments=pre_args,
                cwd=source_root,
                environment=environment,
                stdout_path=evidence_root / "checksums" / "postflight.stdout.bin",
                stderr_path=evidence_root / "checksums" / "postflight.stderr.bin",
                metadata_path=evidence_root / "checksums" / "postflight.metadata.json",
                evidence_root=evidence_root,
                process_role="checksum_postflight",
                input_paths={
                    "checksum_manifest": manifest_source,
                    "checksum_verifier": verifier,
                },
                input_root=source_root,
            )
            try:
                final_source_files = _scan_regular_tree(source_root)
                final_tree_matches_archive = final_source_files == archive_files
                post_execution_source_tree = {
                    "status": "PASS" if final_tree_matches_archive else "FAIL",
                    "regular_file_count": len(final_source_files),
                    "matches_received_archive": final_tree_matches_archive,
                }
            except Exception as exc:
                post_execution_source_tree = {
                    "status": "ERROR",
                    "matches_received_archive": False,
                    "error": _safe_error(exc, stage="post_execution_source_tree"),
                }

    def checksum_passed(process: dict[str, object] | None) -> bool:
        return bool(
            process is not None
            and process["exit_code"] == 0
            and process["input_state_before"] == checksum_input_expected
            and process["input_state_after"] == checksum_input_expected
        )

    preflight_passed = checksum_passed(preflight)
    postflight_passed = checksum_passed(postflight)
    final_source_tree_passed = (
        post_execution_source_tree is not None
        and post_execution_source_tree["matches_received_archive"] is True
    )
    runs_attempted = len(runs) == 2
    run_processes_passed = runs_attempted and all(
        row["process"]["exit_code"] == 0
        for row in runs  # type: ignore[index]
    )
    run_artifacts_present = runs_attempted and all(
        row["process"]["output_state"].get(name, {}).get("state") == "REGULAR_FILE"
        for row in runs
        for name in ("report", "receipt")
    )
    overall_success = bool(
        source_ready
        and preflight_passed
        and postflight_passed
        and final_source_tree_passed
        and run_processes_passed
        and run_artifacts_present
    )
    inventory = _inventory(evidence_root, role_by_path)
    host_manifest: dict[str, Any] = {
        "schema_version": "0.1.0",
        "purpose": "m_core_urban_road_traffic_host_roster_evidence",
        "status": "COMPLETE_ZERO_EXIT" if overall_success else "INCOMPLETE_OR_FAILED",
        "host_role": host_role,
        "source_identity": {
            "source_archive_sha256": archive_expected,
            "source_commit": commit,
            "source_tree": tree,
        },
        "source_archive_observation": archive_observation,
        "source_tools": source_tools,
        "child_environment": {
            "fixed_values": dict(sorted(_THREAD_ENVIRONMENT.items())),
            "removed_names": list(_REMOVED_PYTHON_ENVIRONMENT),
            "python_executable": python,
            "interpreter_flags": ["-s", "-B"],
        },
        "checksum_preflight": preflight,
        "runs": runs,
        "checksum_postflight": postflight,
        "post_execution_source_tree": post_execution_source_tree,
        "decision_inputs": {
            "source_ready": source_ready,
            "preflight_passed": preflight_passed,
            "two_runs_attempted": runs_attempted,
            "both_run_processes_zero_exit": run_processes_passed,
            "all_report_and_receipt_files_present": run_artifacts_present,
            "postflight_passed": postflight_passed,
            "post_execution_source_tree_matches_archive": final_source_tree_passed,
        },
        "artifact_inventory": inventory,
        "integrity_scope": {
            "self_hash_role": "accidental_byte_change_detection_only",
            "host_identity_proven": False,
            "execution_authenticity_proven": False,
            "scientific_or_publication_claim_proven": False,
        },
    }
    host_manifest["manifest_content_sha256"] = _sha256_bytes(_canonical_bytes(host_manifest))
    _exclusive_write(evidence_root / "host_manifest.json", _canonical_bytes(host_manifest))
    return host_manifest, overall_success


def _require_regular_source_directory(path: Path) -> Path:
    lexical = _lexical_absolute(path)
    _reject_existing_path_chain(lexical, description="source root")
    try:
        resolved = lexical.resolve(strict=True)
    except OSError as exc:
        raise HostRosterError("source root does not exist") from exc
    if not resolved.is_dir() or _is_reparse_or_link(lexical):
        raise HostRosterError("source root must be a regular non-link directory")
    return resolved


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run one CPU host's fixed M-Core road-traffic development roster."
    )
    parser.add_argument("--host-role", required=True, choices=tuple(_HOST_RUNS))
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--evidence-root", required=True, type=Path)
    parser.add_argument("--source-archive", required=True, type=Path)
    parser.add_argument("--source-archive-sha256", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--source-tree", required=True)
    args = parser.parse_args(argv)
    try:
        manifest, success = execute_host_roster(**vars(args))
    except Exception as exc:
        print(f"M-Core host roster failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "host_role": manifest["host_role"],
                "status": manifest["status"],
                "manifest_content_sha256": manifest["manifest_content_sha256"],
            },
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0 if success else 2


if __name__ == "__main__":
    raise SystemExit(main())
