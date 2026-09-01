#!/usr/bin/env python3
"""Independently replay and bind an F-H1 finite-cluster runner bundle.

This is an internal compute-audit utility.  It never grants formal scientific
admission, publication authority, cross-machine pooling, or an increment in
scientific sample size.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote import fh1_finite_cluster_replay_common_v01 as replay_common
    from scripts.remote.compute_audit_common import (
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - direct-path CLI and isolated child
    import fh1_finite_cluster_replay_common_v01 as replay_common
    from compute_audit_common import (
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )


RECEIPT_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-MACHINE-REPLAY-RECEIPT-v0.1"
OUTPUT_MANIFEST_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-MACHINE-REPLAY-OUTPUT-MANIFEST-v0.1"
ERROR_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-MACHINE-REPLAY-ERROR-v0.1"
SELF_HASH_SEMANTICS = "SHA256_CANONICAL_JSON_WITH_SELF_HASH_FIELD_OMITTED"

VERIFIER_PRE_RELATIVE_PATH = replay_common.ENVIRONMENT_PRE_FILE_NAME
VERIFIER_WORKLOAD_RELATIVE_PATH = replay_common.ENVIRONMENT_WORKLOAD_FILE_NAME
VERIFIER_POST_RELATIVE_PATH = replay_common.ENVIRONMENT_POST_FILE_NAME
VERIFIER_PAIR_RELATIVE_PATH = replay_common.ENVIRONMENT_PAIR_FILE_NAME
VERIFIER_SOURCE_PRE_RELATIVE_PATHS = replay_common.SOURCE_PRE_RELATIVE_PATHS
VERIFIER_SOURCE_POST_RELATIVE_PATHS = replay_common.SOURCE_POST_RELATIVE_PATHS
REPLAY_RECEIPT_RELATIVE_PATH = "fh1_machine_replay_receipt.json"
OUTPUT_MANIFEST_RELATIVE_PATH = "fh1_machine_replay_output_manifest.json"
OUTPUT_PAYLOAD_RELATIVE_PATHS = tuple(
    sorted((*replay_common.RUNNER_RECEIPT_BOUND_RELATIVE_PATHS, REPLAY_RECEIPT_RELATIVE_PATH))
)
REQUIRED_OUTPUT_RELATIVE_PATHS = (
    *OUTPUT_PAYLOAD_RELATIVE_PATHS,
    OUTPUT_MANIFEST_RELATIVE_PATH,
)
_INTERNAL_WORKER_ENVIRONMENT = "FH1_MACHINE_REPLAY_INTERNAL_WORKER_V01"
_MAX_PLAN_BYTES = 16 * 1024 * 1024
_MAX_BUNDLE_FILE_BYTES = 256 * 1024 * 1024
_MAX_RECEIPT_FILE_BYTES = 64 * 1024 * 1024
_CHUNK_BYTES = 1024 * 1024
_CHILD_TIMEOUT_SECONDS = 7 * 24 * 60 * 60
_SCHEDULER_ENVIRONMENT = (
    "LSB_JOBID",
    "PBS_JOBID",
    "PBS_NP",
    "SLURM_CPUS_ON_NODE",
    "SLURM_CPU_BIND_LIST",
    "SLURM_JOB_ID",
    "SLURM_JOB_NODELIST",
    "SLURM_LOCALID",
    "SLURM_NODEID",
    "SLURM_NTASKS",
    "SLURM_PROCID",
)
_AUTHORITY_FIELDS = {
    "confirmatory_inference_authorized": False,
    "cross_machine_pooling_authorized": False,
    "formal_admission": False,
    "monte_carlo_pooling_authorized": False,
    "publication_authorized": False,
    "scientific_sample_size_increment_authorized": False,
}


class FH1MachineReplayError(ValueError):
    """Raised when independent F-H1 machine replay fails closed."""


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _resolved_directory(path: Path, *, name: str) -> Path:
    try:
        if path.is_symlink() or not path.is_dir():
            raise FH1MachineReplayError(f"{name} is not an existing real directory")
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise FH1MachineReplayError(f"{name} is not an existing real directory") from exc
    if resolved.is_symlink():
        raise FH1MachineReplayError(f"{name} cannot be a symbolic link")
    return resolved


def _prepare_output_directory(path: Path, *, repo: Path, bundle_dir: Path) -> Path:
    try:
        unresolved = path.absolute()
        if path.exists() or path.is_symlink():
            raise FH1MachineReplayError("receipt output directory must not already exist")
        parent = path.parent.resolve(strict=True)
        candidate = parent / path.name
    except (OSError, RuntimeError) as exc:
        raise FH1MachineReplayError("receipt output parent is unavailable") from exc
    if not path.name or path.name in {".", ".."}:
        raise FH1MachineReplayError("receipt output directory name is invalid")
    if _is_within(candidate, repo) or _is_within(repo, candidate):
        raise FH1MachineReplayError("receipt output directory must be outside the repository")
    if _is_within(candidate, bundle_dir) or _is_within(bundle_dir, candidate):
        raise FH1MachineReplayError("receipt output directory must be separate from the bundle")
    try:
        unresolved.mkdir(mode=0o700)
        resolved = unresolved.resolve(strict=True)
    except OSError as exc:
        raise FH1MachineReplayError("cannot create receipt output directory") from exc
    if resolved != candidate or resolved.is_symlink():
        raise FH1MachineReplayError("receipt output directory resolution changed")
    return resolved


def _verified_file_link_count(descriptor: int, metadata: os.stat_result) -> int:
    if metadata.st_nlink > 0:
        return metadata.st_nlink
    if os.name != "nt":
        raise FH1MachineReplayError("regular-file link count is unavailable")
    try:
        import ctypes
        import msvcrt
        from ctypes import wintypes

        class _ByHandleFileInformation(ctypes.Structure):
            _fields_ = [
                ("dwFileAttributes", wintypes.DWORD),
                ("ftCreationTime", wintypes.FILETIME),
                ("ftLastAccessTime", wintypes.FILETIME),
                ("ftLastWriteTime", wintypes.FILETIME),
                ("dwVolumeSerialNumber", wintypes.DWORD),
                ("nFileSizeHigh", wintypes.DWORD),
                ("nFileSizeLow", wintypes.DWORD),
                ("nNumberOfLinks", wintypes.DWORD),
                ("nFileIndexHigh", wintypes.DWORD),
                ("nFileIndexLow", wintypes.DWORD),
            ]

        information = _ByHandleFileInformation()
        get_information = ctypes.windll.kernel32.GetFileInformationByHandle
        get_information.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(_ByHandleFileInformation),
        ]
        get_information.restype = wintypes.BOOL
        success = get_information(
            wintypes.HANDLE(msvcrt.get_osfhandle(descriptor)),
            ctypes.byref(information),
        )
        if not success or information.nNumberOfLinks < 1:
            raise FH1MachineReplayError("regular-file link count is unavailable")
        return int(information.nNumberOfLinks)
    except (AttributeError, OSError, ValueError) as exc:
        raise FH1MachineReplayError("regular-file link count is unavailable") from exc


def _read_regular_file(path: Path, *, maximum_bytes: int, name: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise FH1MachineReplayError(f"{name} is not a readable regular file") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size < 0:
            raise FH1MachineReplayError(f"{name} is not a regular file")
        if _verified_file_link_count(descriptor, before) != 1:
            raise FH1MachineReplayError(f"{name} is not a single-link regular file")
        if before.st_size > maximum_bytes:
            raise FH1MachineReplayError(f"{name} exceeds its byte limit")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(descriptor, _CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            if total > maximum_bytes:
                raise FH1MachineReplayError(f"{name} exceeds its byte limit")
            chunks.append(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise FH1MachineReplayError(f"{name} could not be read stably") from exc
    finally:
        os.close(descriptor)
    stable_fields = (
        "st_dev",
        "st_ino",
        "st_mode",
        "st_nlink",
        "st_size",
        "st_mtime_ns",
        "st_ctime_ns",
    )
    if any(getattr(before, field) != getattr(after, field) for field in stable_fields):
        raise FH1MachineReplayError(f"{name} changed while it was read")
    raw = b"".join(chunks)
    if len(raw) != before.st_size:
        raise FH1MachineReplayError(f"{name} size changed while it was read")
    return raw


def _closed_directory_bytes(
    directory: Path,
    *,
    required_relative_paths: Sequence[str],
    maximum_bytes: int,
    name: str,
) -> dict[str, bytes]:
    expected_files = set(required_relative_paths)
    if len(expected_files) != len(required_relative_paths):
        raise FH1MachineReplayError("internal closed-directory inventory is invalid")
    expected_directories: set[str] = set()
    for raw_relative in required_relative_paths:
        if type(raw_relative) is not str or not raw_relative or "\\" in raw_relative:
            raise FH1MachineReplayError("internal closed-directory inventory is invalid")
        components = raw_relative.split("/")
        if any(component in {"", ".", ".."} for component in components):
            raise FH1MachineReplayError("internal closed-directory inventory is invalid")
        for count in range(1, len(components)):
            expected_directories.add("/".join(components[:count]))

    def enumerate_tree() -> tuple[dict[str, Path], dict[str, tuple[int, ...]]]:
        files: dict[str, Path] = {}
        identities: dict[str, tuple[int, ...]] = {}
        pending: list[tuple[Path, str]] = [(directory, "")]
        actual_directories: set[str] = set()
        while pending:
            current, prefix = pending.pop()
            try:
                entries = list(os.scandir(current))
            except OSError as exc:
                raise FH1MachineReplayError(f"{name} cannot be enumerated") from exc
            seen: set[str] = set()
            for entry in entries:
                if entry.name in seen or entry.name in {"", ".", ".."}:
                    raise FH1MachineReplayError(f"{name} has an invalid directory entry")
                seen.add(entry.name)
                relative = f"{prefix}/{entry.name}" if prefix else entry.name
                try:
                    metadata = entry.stat(follow_symlinks=False)
                    if entry.is_symlink():
                        raise FH1MachineReplayError(f"{name} contains a symbolic link")
                except OSError as exc:
                    raise FH1MachineReplayError(f"{name} entry identity is unavailable") from exc
                base_identity = (
                    metadata.st_dev,
                    metadata.st_ino,
                    metadata.st_mode,
                    metadata.st_nlink,
                )
                if stat.S_ISDIR(metadata.st_mode):
                    # A second exact recursive enumeration closes directory
                    # membership.  Some Windows virtual filesystems defer a
                    # parent-directory mtime update until the first child open,
                    # so directory timestamps are not treated as file bytes.
                    identities[relative] = base_identity
                    if relative not in expected_directories:
                        raise FH1MachineReplayError(f"{name} contains an extra directory")
                    actual_directories.add(relative)
                    pending.append((Path(entry.path), relative))
                elif stat.S_ISREG(metadata.st_mode):
                    identities[relative] = (
                        *base_identity,
                        metadata.st_size,
                        metadata.st_mtime_ns,
                        metadata.st_ctime_ns,
                    )
                    if metadata.st_nlink > 1:
                        raise FH1MachineReplayError(f"{name} contains a hard-linked file")
                    if relative not in expected_files:
                        raise FH1MachineReplayError(f"{name} contains an extra file")
                    files[relative] = Path(entry.path)
                else:
                    raise FH1MachineReplayError(f"{name} contains a special entry")
        if set(files) != expected_files or actual_directories != expected_directories:
            raise FH1MachineReplayError(f"{name} inventory differs from the exact contract")
        return files, identities

    first_files, first_identities = enumerate_tree()
    raws = {
        relative: _read_regular_file(
            first_files[relative], maximum_bytes=maximum_bytes, name=f"{name} member"
        )
        for relative in required_relative_paths
    }
    _, second_identities = enumerate_tree()
    if second_identities != first_identities:
        raise FH1MachineReplayError(f"{name} changed while the closed inventory was read")
    return raws


def _sanitized_error(exc: BaseException) -> dict[str, str]:
    message = str(exc).encode("utf-8", errors="replace")
    return {
        "error_message_sha256": hashlib.sha256(message).hexdigest(),
        "error_schema_version": ERROR_SCHEMA_VERSION,
        "error_type": type(exc).__name__,
    }


def _print_sanitized_error(exc: BaseException) -> None:
    try:
        raw = canonical_json_bytes(_sanitized_error(exc))
    except BaseException:  # pragma: no cover - last-resort path remains content-free
        raw = (
            b'{"error_message_sha256":"0000000000000000000000000000000000000000'
            b'000000000000000000000000","error_schema_version":"FH1-FINITE-CLUSTER-'
            b'MACHINE-REPLAY-ERROR-v0.1","error_type":"InternalError"}\n'
        )
    sys.stderr.buffer.write(raw)
    sys.stderr.buffer.flush()


def _child_environment() -> dict[str, str]:
    # Preserve only bootstrap, loader, and allocation variables needed to keep
    # the fresh process inside the original scheduler/runtime boundary.  Python
    # source-path injection and all unrelated (possibly secret) variables are
    # absent.  Scientific variables are overwritten by the exact fixed policy.
    inherited = {
        "LD_LIBRARY_PATH",
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        *_SCHEDULER_ENVIRONMENT,
    }
    result = {name: os.environ[name] for name in inherited if name in os.environ}
    result.update(dict(replay_common.FIXED_CPU_ENVIRONMENT))
    result.update(
        {
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            _INTERNAL_WORKER_ENVIRONMENT: "1",
        }
    )
    result.pop("PYTHONHOME", None)
    return result


_FIXED_PYTHON_FLAGS = {
    "bytes_warning": 0,
    "debug": 0,
    "dev_mode": False,
    "dont_write_bytecode": 1,
    "hash_randomization": 0,
    "ignore_environment": 0,
    "inspect": 0,
    "int_max_str_digits": 4300,
    "interactive": 0,
    "isolated": 0,
    "no_site": 0,
    "no_user_site": 1,
    "optimize": 0,
    "quiet": 0,
    "safe_path": False,
    "utf8_mode": 0,
    "verbose": 0,
    "warn_default_encoding": 0,
}
_OPTIONAL_FIXED_PYTHON_FLAGS = {"gil": 1}


def _require_fixed_worker_runtime(system: Any | None = None) -> None:
    runtime = sys if system is None else system
    if not runtime.platform.startswith("linux"):
        raise FH1MachineReplayError("F-H1 fixed replay requires Linux")
    if any(
        os.environ.get(name) != value for name, value in replay_common.FIXED_CPU_ENVIRONMENT.items()
    ):
        raise FH1MachineReplayError("fixed CPU prelaunch environment differs")
    required_flags_differ = any(
        type(getattr(runtime.flags, name, None)) is not type(value)
        or getattr(runtime.flags, name, None) != value
        for name, value in _FIXED_PYTHON_FLAGS.items()
    )
    optional_flags_differ = any(
        hasattr(runtime.flags, name)
        and (
            type(getattr(runtime.flags, name)) is not type(value)
            or getattr(runtime.flags, name) != value
        )
        for name, value in _OPTIONAL_FIXED_PYTHON_FLAGS.items()
    )
    try:
        effective_int_limit = runtime.get_int_max_str_digits()
    except (AttributeError, TypeError, ValueError):
        effective_int_limit = None
    effective_int_limit_differ = type(effective_int_limit) is not int or effective_int_limit != 4300
    if (
        runtime.dont_write_bytecode is not True
        or required_flags_differ
        or optional_flags_differ
        or effective_int_limit_differ
    ):
        raise FH1MachineReplayError("fixed Python startup flags differ")


def _build_output_manifest(payload_raw_by_path: Mapping[str, bytes]) -> bytes:
    if type(payload_raw_by_path) is not dict or set(payload_raw_by_path) != set(
        OUTPUT_PAYLOAD_RELATIVE_PATHS
    ):
        raise FH1MachineReplayError("verifier output payload inventory differs")
    records = [
        {
            "byte_length": len(payload_raw_by_path[path]),
            "relative_path": path,
            "sha256": sha256_bytes(payload_raw_by_path[path]),
        }
        for path in sorted(payload_raw_by_path)
    ]
    material: dict[str, Any] = {
        **_AUTHORITY_FIELDS,
        "artifacts": records,
        "complete": True,
        "manifest_self_hash_semantics": SELF_HASH_SEMANTICS,
        "schema_version": OUTPUT_MANIFEST_SCHEMA_VERSION,
    }
    material["manifest_sha256"] = sha256_value(material)
    return canonical_json_bytes(material)


def _replay_output_manifest(
    raw: bytes,
    *,
    payload_raw_by_path: Mapping[str, bytes],
    expected_manifest_sha256: str,
) -> dict[str, Any]:
    require_sha256(expected_manifest_sha256, name="expected output-manifest SHA-256")
    if sha256_bytes(raw) != expected_manifest_sha256:
        raise FH1MachineReplayError("output manifest differs from its expected digest")
    manifest = load_json_bytes(raw, name="F-H1 verifier output manifest", require_canonical=True)
    require_exact_keys(
        manifest,
        {
            *_AUTHORITY_FIELDS,
            "artifacts",
            "complete",
            "manifest_self_hash_semantics",
            "manifest_sha256",
            "schema_version",
        },
        name="F-H1 verifier output manifest",
    )
    if (
        manifest["schema_version"] != OUTPUT_MANIFEST_SCHEMA_VERSION
        or manifest["complete"] is not True
        or manifest["manifest_self_hash_semantics"] != SELF_HASH_SEMANTICS
        or any(manifest[field] is not False for field in _AUTHORITY_FIELDS)
    ):
        raise FH1MachineReplayError("output-manifest identity or authority drifted")
    material = dict(manifest)
    claimed = require_sha256(material.pop("manifest_sha256"), name="output-manifest self SHA-256")
    if sha256_value(material) != claimed:
        raise FH1MachineReplayError("output-manifest self hash differs")
    rebuilt = _build_output_manifest(dict(payload_raw_by_path))
    if rebuilt != raw:
        raise FH1MachineReplayError("output manifest differs from exact payload bytes")
    return manifest


def _run_git(repo: Path, arguments: Sequence[str]) -> bytes:
    completed = subprocess.run(
        ["git", "-C", os.fspath(repo), *arguments],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        shell=False,
        check=False,
        timeout=60,
    )
    if completed.returncode != 0 or completed.stderr:
        raise FH1MachineReplayError("Git source observation failed")
    return completed.stdout


def _parse_git_tree(raw: bytes, *, object_format: str) -> dict[str, dict[str, str]]:
    hex_length = 40 if object_format == "sha1" else 64 if object_format == "sha256" else 0
    if not hex_length:
        raise FH1MachineReplayError("Git object format is unsupported")
    records: dict[str, dict[str, str]] = {}
    for item in raw.split(b"\0"):
        if not item:
            continue
        try:
            header, path_raw = item.split(b"\t", 1)
            mode, kind, object_id = header.decode("ascii").split(" ")
            relative = path_raw.decode("utf-8")
        except (UnicodeError, ValueError) as exc:
            raise FH1MachineReplayError("Git tree material is malformed") from exc
        components = relative.split("/")
        if (
            not relative
            or "\\" in relative
            or relative.startswith("/")
            or any(component in {"", ".", ".."} for component in components)
            or kind not in {"blob", "commit"}
            or len(object_id) != hex_length
            or any(character not in "0123456789abcdef" for character in object_id)
            or relative in records
        ):
            raise FH1MachineReplayError("Git tree material is malformed")
        records[relative] = {"mode": mode, "object_id": object_id, "type": kind}
    if not records:
        raise FH1MachineReplayError("Git tree material is empty")
    return records


def _replay_source_raws(
    raws: Mapping[str, bytes], *, expected_commit: str, expected_repo: Path
) -> tuple[dict[str, Any], dict[str, dict[str, str]]]:
    if type(raws) is not dict or set(raws) != set(replay_common.SOURCE_MATERIAL_FILE_NAMES):
        raise FH1MachineReplayError("source material inventory differs")
    try:
        commit = raws["commit.raw"].decode("ascii").removesuffix("\n")
        object_format = raws["object_format.raw"].decode("ascii").removesuffix("\n")
        top_level = raws["top_level.raw"].decode("utf-8").removesuffix("\n")
    except UnicodeError as exc:
        raise FH1MachineReplayError("source identity text encoding is invalid") from exc
    if (
        commit != expected_commit
        or len(commit) not in {40, 64}
        or any(character not in "0123456789abcdef" for character in commit)
    ):
        raise FH1MachineReplayError("source commit differs from the replay plan")
    if raws["status.raw"] != b"":
        raise FH1MachineReplayError("source worktree is not clean")
    try:
        if Path(top_level).resolve(strict=True) != expected_repo:
            raise FH1MachineReplayError("source top level differs from the repository")
    except (OSError, RuntimeError) as exc:
        raise FH1MachineReplayError("source top level is unavailable") from exc
    tree = _parse_git_tree(raws["tree.raw"], object_format=object_format)
    return (
        {
            "clean": True,
            "commit": commit,
            "object_format": object_format,
            "status_sha256": sha256_bytes(raws["status.raw"]),
            "tree_sha256": sha256_bytes(raws["tree.raw"]),
        },
        tree,
    )


def _collect_source_raws(
    repo: Path, *, expected_commit: str
) -> tuple[dict[str, Any], dict[str, bytes], dict[str, dict[str, str]]]:
    raws = {
        "commit.raw": _run_git(repo, ("rev-parse", "--verify", "HEAD^{commit}")),
        "object_format.raw": _run_git(repo, ("rev-parse", "--show-object-format")),
        "status.raw": _run_git(repo, ("status", "--porcelain=v1", "-z", "--untracked-files=all")),
        "tree.raw": _run_git(repo, ("ls-tree", "-r", "--full-tree", "-z", expected_commit)),
        "top_level.raw": _run_git(repo, ("rev-parse", "--show-toplevel")),
    }
    identity, tree = _replay_source_raws(raws, expected_commit=expected_commit, expected_repo=repo)
    return identity, raws, tree


def _git_blob_id(raw: bytes, *, object_format: str) -> str:
    digest = hashlib.new(object_format)
    digest.update(f"blob {len(raw)}\0".encode("ascii"))
    digest.update(raw)
    return digest.hexdigest()


def _verify_critical_source_blobs(
    *, repo: Path, source_identity: Mapping[str, Any], tree: Mapping[str, Mapping[str, str]]
) -> list[dict[str, str]]:
    object_format = source_identity["object_format"]
    origins: list[dict[str, str]] = []
    for relative in _CRITICAL_SOURCE_RELATIVE_PATHS:
        record = tree.get(relative)
        if type(record) is not dict or record.get("type") != "blob":
            raise FH1MachineReplayError("critical implementation is absent from the Git tree")
        expected_path = (repo / Path(*relative.split("/"))).resolve(strict=True)
        raw = _read_regular_file(
            expected_path, maximum_bytes=_MAX_RECEIPT_FILE_BYTES, name="critical source file"
        )
        blob_id = _git_blob_id(raw, object_format=object_format)
        if blob_id != record.get("object_id"):
            raise FH1MachineReplayError("critical implementation differs from its Git blob")
        origins.append(
            {
                "git_blob_id": blob_id,
                "raw_sha256": sha256_bytes(raw),
                "relative_path": relative,
            }
        )
    return origins


def _critical_module_has_tracked_origin(
    module: Any,
    *,
    expected_path: Path,
    allow_direct_main_spec_none: bool,
) -> bool:
    module_file = getattr(module, "__file__", None)
    if type(module_file) is not str:
        return False
    try:
        if Path(module_file).resolve(strict=True) != expected_path:
            return False
    except (OSError, RuntimeError):
        return False
    module_spec = getattr(module, "__spec__", None)
    if allow_direct_main_spec_none:
        return module_spec is None
    module_origin = getattr(module_spec, "origin", None)
    if type(module_origin) is not str:
        return False
    try:
        return Path(module_origin).resolve(strict=True) == expected_path
    except (OSError, RuntimeError):
        return False


def _bind_tracked_scientific_modules(
    *,
    repo: Path,
    source_identity: Mapping[str, Any],
    tree: Mapping[str, Mapping[str, str]],
    environment_verifier_module: Any,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], list[dict[str, str]]]:
    pycache_raw = os.environ.get("PYTHONPYCACHEPREFIX")
    if not pycache_raw or sys.pycache_prefix is None:
        raise FH1MachineReplayError("isolated Python bytecode-cache prefix is missing")
    try:
        pycache = Path(pycache_raw).resolve(strict=False)
        if Path(sys.pycache_prefix).resolve(strict=False) != pycache or _is_within(pycache, repo):
            raise FH1MachineReplayError("isolated Python bytecode-cache prefix drifted")
        if pycache.exists() or pycache.is_symlink():
            raise FH1MachineReplayError("isolated Python bytecode-cache prefix is not new")
    except (OSError, RuntimeError) as exc:
        raise FH1MachineReplayError("isolated Python bytecode-cache prefix is invalid") from exc
    if any(name == "cascade_pinn" or name.startswith("cascade_pinn.") for name in sys.modules):
        raise FH1MachineReplayError("cascade_pinn was imported before source admission")
    source_root = (repo / "src").resolve(strict=True)
    sys.path.insert(0, os.fspath(source_root))

    import importlib

    power_module = importlib.import_module("cascade_pinn.evaluation.fh1_finite_cluster_power_lab")
    server_module = importlib.import_module(
        "cascade_pinn.evaluation.fh1_finite_cluster_server_bundle"
    )
    inference_module = importlib.import_module(
        "cascade_pinn.evaluation.fh1_finite_cluster_inference"
    )
    trusted_source_module = importlib.import_module(
        "scripts.remote.compute_trusted_run_common_v03"
        if __package__
        else "compute_trusted_run_common_v03"
    )
    module_by_relative = {
        "scripts/remote/compute_audit_common.py": sys.modules[
            "scripts.remote.compute_audit_common" if __package__ else "compute_audit_common"
        ],
        "scripts/remote/collect_compute_environment_v01.py": (
            environment_verifier_module.collector.inventory
        ),
        "scripts/remote/collect_compute_environment_v03.py": (
            environment_verifier_module.collector
        ),
        "scripts/remote/compute_trusted_run_common_v03.py": trusted_source_module,
        "scripts/remote/verify_compute_environment_v03.py": environment_verifier_module,
        "scripts/remote/fh1_finite_cluster_replay_common_v01.py": replay_common,
        "scripts/remote/verify_fh1_finite_cluster_replay_receipt_v01.py": sys.modules[__name__],
        "src/cascade_pinn/evaluation/fh1_finite_cluster_inference.py": inference_module,
        "src/cascade_pinn/evaluation/fh1_finite_cluster_power_lab.py": power_module,
        "src/cascade_pinn/evaluation/fh1_finite_cluster_server_bundle.py": server_module,
    }
    origins: list[dict[str, str]] = []
    object_format = source_identity["object_format"]
    for relative in _CRITICAL_SOURCE_RELATIVE_PATHS:
        record = tree.get(relative)
        if type(record) is not dict or record.get("type") != "blob":
            raise FH1MachineReplayError("critical implementation is absent from the Git tree")
        expected_path = (repo / Path(*relative.split("/"))).resolve(strict=True)
        raw = _read_regular_file(
            expected_path, maximum_bytes=_MAX_RECEIPT_FILE_BYTES, name="critical source file"
        )
        blob_id = _git_blob_id(raw, object_format=object_format)
        if blob_id != record.get("object_id"):
            raise FH1MachineReplayError("critical implementation differs from its Git blob")
        module = module_by_relative.get(relative)
        if module is not None:
            direct_main_entrypoint = (
                relative == "scripts/remote/verify_fh1_finite_cluster_replay_receipt_v01.py"
                and __name__ == "__main__"
                and module is sys.modules.get("__main__")
            )
            if not _critical_module_has_tracked_origin(
                module,
                expected_path=expected_path,
                allow_direct_main_spec_none=direct_main_entrypoint,
            ):
                raise FH1MachineReplayError("critical module resolved outside the admitted source")
        origins.append(
            {
                "git_blob_id": blob_id,
                "raw_sha256": sha256_bytes(raw),
                "relative_path": relative,
            }
        )
    return power_module, server_module, inference_module, origins


REPLAY_RECEIPT_BOUND_RELATIVE_PATHS = tuple(
    path for path in OUTPUT_PAYLOAD_RELATIVE_PATHS if path != REPLAY_RECEIPT_RELATIVE_PATH
)
_WORKLOAD_COMMAND_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-MACHINE-REPLAY-COMMAND-v0.1"
_CRITICAL_SOURCE_RELATIVE_PATHS = (
    "configs/environments/compute_environment_identity_contract_v0.3.json",
    "scripts/remote/compute_audit_common.py",
    "scripts/remote/collect_compute_environment_v01.py",
    "scripts/remote/collect_compute_environment_v03.py",
    "scripts/remote/compute_trusted_run_common_v03.py",
    "scripts/remote/fh1_finite_cluster_replay_common_v01.py",
    "scripts/remote/run_fh1_finite_cluster_power_v01.py",
    "scripts/remote/verify_compute_environment_v03.py",
    "scripts/remote/verify_fh1_finite_cluster_replay_receipt_v01.py",
    "src/cascade_pinn/evaluation/fh1_finite_cluster_inference.py",
    "src/cascade_pinn/evaluation/fh1_finite_cluster_power_lab.py",
    "src/cascade_pinn/evaluation/fh1_finite_cluster_server_bundle.py",
)


def _environment_pair_summary(pair: Mapping[str, Any], raw: bytes) -> dict[str, Any]:
    if (
        type(pair) is not dict
        or pair.get("formal_admission") is not False
        or pair.get("internal_consistency") is not True
        or pair.get("raw_replay_complete") is not True
    ):
        raise FH1MachineReplayError("environment pair is not complete and internally consistent")
    comparison = pair.get("comparison_values")
    if type(comparison) is not dict:
        raise FH1MachineReplayError("environment pair lacks comparison values")
    physical = comparison.get("physical_instance_identity")
    if type(physical) is not dict or physical.get("physical_host_verifiable") is not True:
        raise FH1MachineReplayError("physical host identity is not independently verifiable")
    reason_codes = pair.get("reason_codes")
    evidence_codes = pair.get("evidence_completeness_reason_codes")
    if (
        type(reason_codes) is not list
        or type(evidence_codes) is not list
        or not all(type(value) is str for value in (*reason_codes, *evidence_codes))
    ):
        raise FH1MachineReplayError("environment pair reason-code evidence is invalid")
    summary = {
        "allocation_identity_sha256": require_sha256(
            pair.get("allocation_identity_sha256"), name="allocation identity SHA-256"
        ),
        "formal_admission": False,
        "internal_consistency": True,
        "pair_raw_sha256": sha256_bytes(raw),
        "pair_sha256": require_sha256(pair.get("pair_sha256"), name="pair SHA-256"),
        "physical_host_verifiable": True,
        "physical_instance_identity_sha256": require_sha256(
            pair.get("physical_instance_identity_sha256"),
            name="physical-instance identity SHA-256",
        ),
        "process_identity_sha256": require_sha256(
            pair.get("process_identity_sha256"), name="process identity SHA-256"
        ),
        "process_nonce": require_sha256(pair.get("process_nonce"), name="process nonce"),
        "raw_replay_complete": True,
        "reason_codes": list(reason_codes),
        "evidence_completeness_reason_codes": list(evidence_codes),
        "runtime_equivalence_identity_sha256": require_sha256(
            pair.get("runtime_equivalence_identity_sha256"),
            name="runtime-equivalence identity SHA-256",
        ),
    }
    return summary


def _replay_environment_summary(
    artifacts: Mapping[str, bytes],
    *,
    expected_replay_plan_sha256: str,
    expected_scientific_manifest_sha256: str,
    contract_path: Path,
    environment_verifier: Any | None = None,
) -> dict[str, Any]:
    verifier = environment_verifier or _load_environment_verifier()
    workload = verifier.verify_workload_receipt(
        artifacts[replay_common.ENVIRONMENT_WORKLOAD_FILE_NAME],
        contract_path=contract_path,
    )
    expected_bindings = {
        "checkpoint_input_manifest_sha256": sha256_bytes(
            artifacts[replay_common.REFERENCE_PROJECTION_FILE_NAME]
        ),
        "checkpoint_output_manifest_sha256": expected_scientific_manifest_sha256,
        "result_manifest_sha256": expected_scientific_manifest_sha256,
        "scientific_input_manifest_sha256": expected_replay_plan_sha256,
        "workload_command_manifest_sha256": sha256_bytes(
            artifacts[replay_common.WORKLOAD_COMMAND_FILE_NAME]
        ),
        "workload_spec_sha256": expected_replay_plan_sha256,
    }
    if any(workload[field] != value for field, value in expected_bindings.items()):
        raise FH1MachineReplayError("environment workload receipt bindings differ")
    if type(workload["exit_code"]) is not int or workload["exit_code"] != 0:
        raise FH1MachineReplayError("environment workload did not complete successfully")
    pair_raw = artifacts[replay_common.ENVIRONMENT_PAIR_FILE_NAME]
    pair = verifier.verify_pair_artifact(
        pair_raw,
        pre_raw=artifacts[replay_common.ENVIRONMENT_PRE_FILE_NAME],
        workload_raw=artifacts[replay_common.ENVIRONMENT_WORKLOAD_FILE_NAME],
        post_raw=artifacts[replay_common.ENVIRONMENT_POST_FILE_NAME],
        expected_workload_spec_raw_sha256=expected_replay_plan_sha256,
        expected_scientific_input_manifest_sha256=expected_replay_plan_sha256,
        contract_path=contract_path,
    )
    return _environment_pair_summary(pair, pair_raw)


def _require_environment_summary(value: object, *, name: str) -> dict[str, Any]:
    summary = require_exact_keys(
        value,
        {
            "allocation_identity_sha256",
            "formal_admission",
            "internal_consistency",
            "pair_raw_sha256",
            "pair_sha256",
            "physical_host_verifiable",
            "physical_instance_identity_sha256",
            "process_identity_sha256",
            "process_nonce",
            "raw_replay_complete",
            "reason_codes",
            "evidence_completeness_reason_codes",
            "runtime_equivalence_identity_sha256",
        },
        name=name,
    )
    for field in (
        "allocation_identity_sha256",
        "pair_raw_sha256",
        "pair_sha256",
        "physical_instance_identity_sha256",
        "process_identity_sha256",
        "process_nonce",
        "runtime_equivalence_identity_sha256",
    ):
        require_sha256(summary[field], name=f"{name} {field}")
    for field in ("reason_codes", "evidence_completeness_reason_codes"):
        if type(summary[field]) is not list or not all(
            type(value) is str for value in summary[field]
        ):
            raise FH1MachineReplayError(f"{name} reason-code evidence drifted")
    if (
        summary["formal_admission"] is not False
        or summary["internal_consistency"] is not True
        or summary["physical_host_verifiable"] is not True
        or summary["raw_replay_complete"] is not True
    ):
        raise FH1MachineReplayError(f"{name} status drifted")
    return summary


def _build_workload_command_raw(
    *, replay_plan_sha256: str, original_bundle_manifest_sha256: str
) -> bytes:
    require_sha256(replay_plan_sha256, name="replay-plan SHA-256")
    require_sha256(original_bundle_manifest_sha256, name="bundle-manifest SHA-256")
    return canonical_json_bytes(
        {
            "arbitrary_command_surface_present": False,
            "fixed_operation": "VERIFY_FH1_FINITE_CLUSTER_MACHINE_REPLAY_V01",
            "original_bundle_manifest_sha256": original_bundle_manifest_sha256,
            "replay_plan_sha256": replay_plan_sha256,
            "schema_version": _WORKLOAD_COMMAND_SCHEMA_VERSION,
        }
    )


def _build_machine_replay_receipt(
    *,
    replay_artifacts: Mapping[str, bytes],
    original_bundle_artifacts: Mapping[str, bytes],
    replay_plan_sha256: str,
    original_bundle_manifest_sha256: str,
    original_environment: Mapping[str, Any],
    verifier_environment: Mapping[str, Any],
    source_commit: str,
    source_tree_sha256: str,
    module_origins: Sequence[Mapping[str, str]],
    numerical_adequacy: bool,
) -> bytes:
    if type(replay_artifacts) is not dict or set(replay_artifacts) != set(
        REPLAY_RECEIPT_BOUND_RELATIVE_PATHS
    ):
        raise FH1MachineReplayError("replay receipt artifact inventory differs")
    if type(original_bundle_artifacts) is not dict or set(original_bundle_artifacts) != set(
        replay_common.REQUIRED_OUTPUT_RELATIVE_PATHS
    ):
        raise FH1MachineReplayError("original bundle inventory differs")
    require_sha256(replay_plan_sha256, name="replay-plan SHA-256")
    require_sha256(original_bundle_manifest_sha256, name="bundle-manifest SHA-256")
    require_sha256(source_tree_sha256, name="source tree SHA-256")
    if type(source_commit) is not str or source_commit != (
        original_bundle_artifacts[replay_common.SOURCE_PRE_RELATIVE_PATHS[0]]
        .decode("ascii")
        .strip()
    ):
        raise FH1MachineReplayError("source commit binding differs")
    if type(numerical_adequacy) is not bool:
        raise FH1MachineReplayError("numerical adequacy must be an exact boolean")
    original = _require_environment_summary(dict(original_environment), name="original environment")
    fresh = _require_environment_summary(dict(verifier_environment), name="verifier environment")
    equivalent_fields = (
        "allocation_identity_sha256",
        "physical_instance_identity_sha256",
        "runtime_equivalence_identity_sha256",
    )
    if any(original[field] != fresh[field] for field in equivalent_fields):
        raise FH1MachineReplayError("fresh replay machine identity is not equivalent")
    if (
        original["process_identity_sha256"] == fresh["process_identity_sha256"]
        or original["process_nonce"] == fresh["process_nonce"]
    ):
        raise FH1MachineReplayError("fresh replay did not use an independent process")
    origins = [dict(record) for record in module_origins]
    if [record.get("relative_path") for record in origins] != list(_CRITICAL_SOURCE_RELATIVE_PATHS):
        raise FH1MachineReplayError("critical source-origin inventory differs")
    for record in origins:
        require_exact_keys(
            record,
            {"git_blob_id", "raw_sha256", "relative_path"},
            name="critical source origin",
        )
        require_sha256(record["raw_sha256"], name="critical source raw SHA-256")
        if type(record["git_blob_id"]) is not str or not record["git_blob_id"]:
            raise FH1MachineReplayError("critical source Git blob ID is invalid")

    payload: dict[str, Any] = {
        "artifact_purpose": replay_common.REPLAY_ARTIFACT_PURPOSE,
        "authority": dict(replay_common.AUTHORITY_FLAGS),
        "formal_admission": False,
        "module_origins": origins,
        "original_bundle": {
            "artifact_sha256": {
                path: sha256_bytes(original_bundle_artifacts[path])
                for path in sorted(original_bundle_artifacts)
            },
            "bundle_manifest_sha256": original_bundle_manifest_sha256,
            "pre_post_exact_bytes_equal": True,
        },
        "pooling": dict(replay_common.POOLING_FLAGS),
        "publication_authorized": False,
        "receipt_self_hash_semantics": SELF_HASH_SEMANTICS,
        "replay": {
            "bundle_manifest_replayed": True,
            "external_plan_bytes_equal_bundle_plan_bytes": True,
            "independent_clean_process_replay_verified": True,
            "numerical_adequacy": numerical_adequacy,
            "numerical_inadequacy_is_technical_failure": False,
            "original_result_exact_source_replay_verified": True,
            "original_triplet_raw_replay_verified": True,
            "replay_comparison_exact_bytes_verified": True,
            "replay_projection_exact_bytes_verified": True,
            "scientific_manifest_replayed": True,
            "technical_success": True,
        },
        "replay_artifact_sha256": {
            path: sha256_bytes(replay_artifacts[path]) for path in sorted(replay_artifacts)
        },
        "replay_plan_sha256": replay_plan_sha256,
        "schema_version": RECEIPT_SCHEMA_VERSION,
        "source": {
            "clean_exact_head_pre_post_verified": True,
            "original_and_verifier_source_equal": True,
            "source_commit": source_commit,
            "source_tree_sha256": source_tree_sha256,
        },
        "verifier_environment": fresh,
        "original_environment": original,
        "machine_equivalence": {
            "allocation_identity_equal": True,
            "physical_instance_identity_equal": True,
            "runtime_equivalence_identity_equal": True,
        },
    }
    payload["receipt_sha256"] = sha256_value(payload)
    return canonical_json_bytes(payload)


def load_fh1_machine_replay_receipt_v01(
    raw: bytes,
    *,
    replay_artifacts: Mapping[str, bytes],
    original_bundle_artifacts: Mapping[str, bytes],
    expected_replay_plan_sha256: str,
    expected_bundle_manifest_sha256: str,
) -> dict[str, Any]:
    require_sha256(expected_replay_plan_sha256, name="expected replay-plan SHA-256")
    require_sha256(expected_bundle_manifest_sha256, name="expected bundle-manifest SHA-256")
    receipt = load_json_bytes(raw, name="F-H1 machine replay receipt", require_canonical=True)
    require_exact_keys(
        receipt,
        {
            "artifact_purpose",
            "authority",
            "formal_admission",
            "machine_equivalence",
            "module_origins",
            "original_bundle",
            "original_environment",
            "pooling",
            "publication_authorized",
            "receipt_self_hash_semantics",
            "receipt_sha256",
            "replay",
            "replay_artifact_sha256",
            "replay_plan_sha256",
            "schema_version",
            "source",
            "verifier_environment",
        },
        name="F-H1 machine replay receipt",
    )
    if (
        receipt["schema_version"] != RECEIPT_SCHEMA_VERSION
        or receipt["artifact_purpose"] != replay_common.REPLAY_ARTIFACT_PURPOSE
        or receipt["formal_admission"] is not False
        or receipt["publication_authorized"] is not False
        or receipt["replay_plan_sha256"] != expected_replay_plan_sha256
        or receipt["receipt_self_hash_semantics"] != SELF_HASH_SEMANTICS
        or receipt["authority"] != dict(replay_common.AUTHORITY_FLAGS)
        or receipt["pooling"] != dict(replay_common.POOLING_FLAGS)
        or any(value is not False for value in receipt["authority"].values())
        or any(value is not False for value in receipt["pooling"].values())
    ):
        raise FH1MachineReplayError("machine-replay receipt identity or authority drifted")
    claimed = require_sha256(receipt["receipt_sha256"], name="receipt self SHA-256")
    material = dict(receipt)
    material.pop("receipt_sha256")
    if sha256_value(material) != claimed:
        raise FH1MachineReplayError("machine-replay receipt self hash differs")
    if type(replay_artifacts) is not dict or set(replay_artifacts) != set(
        REPLAY_RECEIPT_BOUND_RELATIVE_PATHS
    ):
        raise FH1MachineReplayError("machine-replay artifact set differs")
    expected_replay_hashes = {
        path: sha256_bytes(replay_artifacts[path]) for path in sorted(replay_artifacts)
    }
    if receipt["replay_artifact_sha256"] != expected_replay_hashes:
        raise FH1MachineReplayError("machine-replay receipt artifact hashes differ")
    if type(original_bundle_artifacts) is not dict or set(original_bundle_artifacts) != set(
        replay_common.REQUIRED_OUTPUT_RELATIVE_PATHS
    ):
        raise FH1MachineReplayError("original bundle artifact set differs")
    original_bundle = require_exact_keys(
        receipt["original_bundle"],
        {"artifact_sha256", "bundle_manifest_sha256", "pre_post_exact_bytes_equal"},
        name="original bundle receipt",
    )
    if (
        original_bundle["bundle_manifest_sha256"] != expected_bundle_manifest_sha256
        or original_bundle["pre_post_exact_bytes_equal"] is not True
        or original_bundle["artifact_sha256"]
        != {
            path: sha256_bytes(original_bundle_artifacts[path])
            for path in sorted(original_bundle_artifacts)
        }
    ):
        raise FH1MachineReplayError("original bundle receipt binding differs")
    original = _require_environment_summary(
        receipt["original_environment"], name="original environment receipt"
    )
    fresh = _require_environment_summary(
        receipt["verifier_environment"], name="verifier environment receipt"
    )
    equivalence = require_exact_keys(
        receipt["machine_equivalence"],
        {
            "allocation_identity_equal",
            "physical_instance_identity_equal",
            "runtime_equivalence_identity_equal",
        },
        name="machine equivalence",
    )
    if any(value is not True for value in equivalence.values()):
        raise FH1MachineReplayError("machine equivalence is incomplete")
    for field in (
        "allocation_identity_sha256",
        "physical_instance_identity_sha256",
        "runtime_equivalence_identity_sha256",
    ):
        if original[field] != fresh[field]:
            raise FH1MachineReplayError("machine-equivalence digest differs")
    if (
        original["process_identity_sha256"] == fresh["process_identity_sha256"]
        or original["process_nonce"] == fresh["process_nonce"]
    ):
        raise FH1MachineReplayError("machine replay process is not independent")
    replay = require_exact_keys(
        receipt["replay"],
        {
            "bundle_manifest_replayed",
            "external_plan_bytes_equal_bundle_plan_bytes",
            "independent_clean_process_replay_verified",
            "numerical_adequacy",
            "numerical_inadequacy_is_technical_failure",
            "original_result_exact_source_replay_verified",
            "original_triplet_raw_replay_verified",
            "replay_comparison_exact_bytes_verified",
            "replay_projection_exact_bytes_verified",
            "scientific_manifest_replayed",
            "technical_success",
        },
        name="machine replay status",
    )
    required_true = set(replay) - {
        "numerical_adequacy",
        "numerical_inadequacy_is_technical_failure",
    }
    if (
        any(replay[field] is not True for field in required_true)
        or type(replay["numerical_adequacy"]) is not bool
        or replay["numerical_inadequacy_is_technical_failure"] is not False
    ):
        raise FH1MachineReplayError("machine replay status drifted")
    source = require_exact_keys(
        receipt["source"],
        {
            "clean_exact_head_pre_post_verified",
            "original_and_verifier_source_equal",
            "source_commit",
            "source_tree_sha256",
        },
        name="machine replay source",
    )
    if (
        source["clean_exact_head_pre_post_verified"] is not True
        or source["original_and_verifier_source_equal"] is not True
        or type(source["source_commit"]) is not str
    ):
        raise FH1MachineReplayError("machine replay source status drifted")
    require_sha256(source["source_tree_sha256"], name="source tree SHA-256")
    origins = receipt["module_origins"]
    if type(origins) is not list or [item.get("relative_path") for item in origins] != list(
        _CRITICAL_SOURCE_RELATIVE_PATHS
    ):
        raise FH1MachineReplayError("critical module-origin receipt differs")
    for item in origins:
        require_exact_keys(
            item,
            {"git_blob_id", "raw_sha256", "relative_path"},
            name="critical module origin receipt",
        )
        require_sha256(item["raw_sha256"], name="critical module raw SHA-256")
        if type(item["git_blob_id"]) is not str or not item["git_blob_id"]:
            raise FH1MachineReplayError("critical module Git blob ID is invalid")

    if (
        replay_artifacts[replay_common.REPLAY_PLAN_FILE_NAME]
        != original_bundle_artifacts[replay_common.REPLAY_PLAN_FILE_NAME]
        or sha256_bytes(replay_artifacts[replay_common.REPLAY_PLAN_FILE_NAME])
        != expected_replay_plan_sha256
    ):
        raise FH1MachineReplayError("receipt replay-plan raw binding differs")
    plan = replay_common.load_fh1_finite_cluster_replay_plan_v01(
        replay_artifacts[replay_common.REPLAY_PLAN_FILE_NAME],
        expected_plan_sha256=expected_replay_plan_sha256,
    )
    replay_common.load_fh1_workload_command_v01(
        original_bundle_artifacts[replay_common.WORKLOAD_COMMAND_FILE_NAME],
        plan=plan,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
    )
    expected_verifier_command = _build_workload_command_raw(
        replay_plan_sha256=expected_replay_plan_sha256,
        original_bundle_manifest_sha256=expected_bundle_manifest_sha256,
    )
    if replay_artifacts[replay_common.WORKLOAD_COMMAND_FILE_NAME] != expected_verifier_command:
        raise FH1MachineReplayError("verifier workload command differs from its exact rebuild")

    original_scientific_sha256 = sha256_bytes(
        original_bundle_artifacts[replay_common.SCIENTIFIC_MANIFEST_FILE_NAME]
    )
    replay_scientific_sha256 = sha256_bytes(
        replay_artifacts[replay_common.SCIENTIFIC_MANIFEST_FILE_NAME]
    )
    replay_common.replay_fh1_scientific_artifact_manifest_v01(
        original_bundle_artifacts[replay_common.SCIENTIFIC_MANIFEST_FILE_NAME],
        expected_manifest_sha256=original_scientific_sha256,
        artifacts={
            path: original_bundle_artifacts[path]
            for path in replay_common.SCIENTIFIC_ARTIFACT_RELATIVE_PATHS
        },
        expected_replay_plan_sha256=expected_replay_plan_sha256,
    )
    replay_common.replay_fh1_scientific_artifact_manifest_v01(
        replay_artifacts[replay_common.SCIENTIFIC_MANIFEST_FILE_NAME],
        expected_manifest_sha256=replay_scientific_sha256,
        artifacts={
            path: replay_artifacts[path]
            for path in replay_common.SCIENTIFIC_ARTIFACT_RELATIVE_PATHS
        },
        expected_replay_plan_sha256=expected_replay_plan_sha256,
    )
    replay_common.replay_fh1_bundle_manifest_v01(
        original_bundle_artifacts[replay_common.BUNDLE_MANIFEST_FILE_NAME],
        expected_bundle_manifest_sha256=expected_bundle_manifest_sha256,
        artifacts={
            path: original_bundle_artifacts[path]
            for path in replay_common.PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS
        },
        expected_replay_plan_sha256=expected_replay_plan_sha256,
        expected_scientific_manifest_sha256=original_scientific_sha256,
    )
    for path in (
        replay_common.REFERENCE_PROJECTION_FILE_NAME,
        replay_common.SEMANTIC_COMPARISON_FILE_NAME,
        replay_common.SEMANTIC_PROJECTION_FILE_NAME,
    ):
        if replay_artifacts[path] != original_bundle_artifacts[path]:
            raise FH1MachineReplayError("receipt semantic replay bytes differ from the original")

    original_source_pre = replay_common.source_material_from_artifacts_v01(
        original_bundle_artifacts,
        phase="source_pre",
    )
    original_source_post = replay_common.source_material_from_artifacts_v01(
        original_bundle_artifacts,
        phase="source_post",
    )
    replay_source_pre = replay_common.source_material_from_artifacts_v01(
        replay_artifacts,
        phase="source_pre",
    )
    replay_source_post = replay_common.source_material_from_artifacts_v01(
        replay_artifacts,
        phase="source_post",
    )
    if not (original_source_pre == original_source_post == replay_source_pre == replay_source_post):
        raise FH1MachineReplayError("receipt source PRE/POST raw evidence differs")
    try:
        source_repo = Path(original_source_pre["top_level.raw"].decode("utf-8").strip())
    except (UnicodeError, ValueError) as exc:
        raise FH1MachineReplayError("receipt source top-level evidence is invalid") from exc
    source_identity, source_tree = _replay_source_raws(
        original_source_pre,
        expected_commit=plan["source_commit"],
        expected_repo=source_repo,
    )
    if (
        source["source_commit"] != plan["source_commit"]
        or source["source_tree_sha256"] != source_identity["tree_sha256"]
    ):
        raise FH1MachineReplayError("receipt source identity differs from raw evidence")
    expected_origins = _verify_critical_source_blobs(
        repo=source_repo.resolve(strict=True),
        source_identity=source_identity,
        tree=source_tree,
    )
    if origins != expected_origins:
        raise FH1MachineReplayError("receipt critical source origins differ from Git blobs")

    contract_path = source_repo / replay_common.ENVIRONMENT_CONTRACT_RELATIVE_PATH
    expected_original_environment = _replay_environment_summary(
        original_bundle_artifacts,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
        expected_scientific_manifest_sha256=original_scientific_sha256,
        contract_path=contract_path,
    )
    expected_verifier_environment = _replay_environment_summary(
        replay_artifacts,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
        expected_scientific_manifest_sha256=replay_scientific_sha256,
        contract_path=contract_path,
    )
    if original != expected_original_environment or fresh != expected_verifier_environment:
        raise FH1MachineReplayError("receipt environment summary differs from raw pair replay")

    result_payload = load_json_bytes(
        replay_artifacts[replay_common.RESULT_FILE_NAME],
        name="fresh replay result",
        require_canonical=True,
    )
    numerical = result_payload.get("numerical_adequacy")
    raw_numerical_adequacy = (
        numerical.get("simulation_numerically_adequate") if type(numerical) is dict else None
    )
    if (
        type(raw_numerical_adequacy) is not bool
        or replay["numerical_adequacy"] is not raw_numerical_adequacy
    ):
        raise FH1MachineReplayError("receipt numerical adequacy differs from result raw bytes")

    rebuilt = _build_machine_replay_receipt(
        replay_artifacts=dict(replay_artifacts),
        original_bundle_artifacts=dict(original_bundle_artifacts),
        replay_plan_sha256=expected_replay_plan_sha256,
        original_bundle_manifest_sha256=expected_bundle_manifest_sha256,
        original_environment=expected_original_environment,
        verifier_environment=expected_verifier_environment,
        source_commit=plan["source_commit"],
        source_tree_sha256=source_identity["tree_sha256"],
        module_origins=expected_origins,
        numerical_adequacy=raw_numerical_adequacy,
    )
    if rebuilt != raw:
        raise FH1MachineReplayError("machine-replay receipt differs from its exact rebuild")
    return receipt


def _fsync_output_directory(path: Path) -> None:
    if not sys.platform.startswith("linux"):
        return
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise FH1MachineReplayError(
            "output directory cannot be opened for synchronization"
        ) from exc
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISDIR(metadata.st_mode):
            raise FH1MachineReplayError("output synchronization path is not a real directory")
        os.fsync(descriptor)
    except OSError as exc:
        raise FH1MachineReplayError("output directory cannot be synchronized") from exc
    finally:
        os.close(descriptor)


def _output_directory_identity(path: Path) -> tuple[int, int]:
    metadata = path.stat(follow_symlinks=False)
    if not stat.S_ISDIR(metadata.st_mode) or path.is_symlink():
        raise FH1MachineReplayError("receipt output is not a real directory")
    return metadata.st_dev, metadata.st_ino


def _stage_output_payloads(
    output_dir: Path,
    *,
    payload_raw_by_path: Mapping[str, bytes],
    output_manifest_raw: bytes,
) -> None:
    if type(payload_raw_by_path) is not dict or set(payload_raw_by_path) != set(
        OUTPUT_PAYLOAD_RELATIVE_PATHS
    ):
        raise FH1MachineReplayError("verifier publication inventory differs")
    _replay_output_manifest(
        output_manifest_raw,
        payload_raw_by_path=payload_raw_by_path,
        expected_manifest_sha256=sha256_bytes(output_manifest_raw),
    )
    try:
        if list(os.scandir(output_dir)):
            raise FH1MachineReplayError("receipt output directory is not empty")
    except OSError as exc:
        raise FH1MachineReplayError("receipt output directory cannot be enumerated") from exc
    for relative_path in sorted(payload_raw_by_path):
        write_exclusive(
            output_dir / Path(*relative_path.split("/")),
            payload_raw_by_path[relative_path],
        )
    nested_directories = {
        (output_dir / Path(*relative_path.split("/")[:-1])).resolve(strict=True)
        for relative_path in payload_raw_by_path
        if "/" in relative_path
    }
    for directory in sorted(
        nested_directories,
        key=lambda value: len(value.parts),
        reverse=True,
    ):
        _fsync_output_directory(directory)
    _fsync_output_directory(output_dir)
    _fsync_output_directory(output_dir.parent)


def _publish_output_completion_marker(
    output_dir: Path,
    *,
    expected_identity: tuple[int, int],
    output_manifest_raw: bytes,
) -> None:
    if type(output_manifest_raw) is not bytes or not output_manifest_raw:
        raise TypeError("output_manifest_raw must be non-empty exact bytes")
    if not sys.platform.startswith("linux"):
        if _output_directory_identity(output_dir) != expected_identity:
            raise FH1MachineReplayError("verified receipt directory identity changed")
        write_exclusive(output_dir / OUTPUT_MANIFEST_RELATIVE_PATH, output_manifest_raw)
        return
    root_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        root_descriptor = os.open(output_dir, root_flags)
    except OSError as exc:
        raise FH1MachineReplayError("verified receipt directory cannot be reopened") from exc
    marker_created = False
    try:
        root_metadata = os.fstat(root_descriptor)
        current_metadata = os.stat(output_dir, follow_symlinks=False)
        if (
            not stat.S_ISDIR(root_metadata.st_mode)
            or not stat.S_ISDIR(current_metadata.st_mode)
            or output_dir.is_symlink()
            or (root_metadata.st_dev, root_metadata.st_ino) != expected_identity
            or (current_metadata.st_dev, current_metadata.st_ino) != expected_identity
        ):
            raise FH1MachineReplayError("verified receipt directory identity changed")
        marker_flags = (
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_BINARY", 0)
            | getattr(os, "O_NOFOLLOW", 0)
        )
        marker_descriptor = os.open(
            OUTPUT_MANIFEST_RELATIVE_PATH,
            marker_flags,
            0o600,
            dir_fd=root_descriptor,
        )
        marker_created = True
        try:
            view = memoryview(output_manifest_raw)
            while view:
                written = os.write(marker_descriptor, view)
                if written <= 0:
                    raise OSError("completion marker write made no progress")
                view = view[written:]
            os.fsync(marker_descriptor)
        finally:
            os.close(marker_descriptor)
        os.fsync(root_descriptor)
    except BaseException as exc:
        if marker_created:
            try:
                os.unlink(OUTPUT_MANIFEST_RELATIVE_PATH, dir_fd=root_descriptor)
                os.fsync(root_descriptor)
            except OSError:
                pass
        if isinstance(exc, FH1MachineReplayError):
            raise
        raise FH1MachineReplayError("output completion publication failed") from exc
    finally:
        try:
            os.close(root_descriptor)
        except OSError:
            pass


def _write_output_payloads(
    output_dir: Path,
    *,
    payload_raw_by_path: Mapping[str, bytes],
    output_manifest_raw: bytes,
) -> None:
    """Compatibility entry point with closed verification before completion."""

    _stage_output_payloads(
        output_dir,
        payload_raw_by_path=payload_raw_by_path,
        output_manifest_raw=output_manifest_raw,
    )
    output_identity = _output_directory_identity(output_dir)
    staged = _closed_directory_bytes(
        output_dir,
        required_relative_paths=OUTPUT_PAYLOAD_RELATIVE_PATHS,
        maximum_bytes=_MAX_BUNDLE_FILE_BYTES,
        name="staged machine replay receipt directory",
    )
    if staged != payload_raw_by_path:
        raise FH1MachineReplayError("staged machine replay payload bytes differ")
    _replay_output_manifest(
        output_manifest_raw,
        payload_raw_by_path=staged,
        expected_manifest_sha256=sha256_bytes(output_manifest_raw),
    )
    _publish_output_completion_marker(
        output_dir,
        expected_identity=output_identity,
        output_manifest_raw=output_manifest_raw,
    )


def _active_scheduler_job_id() -> str | None:
    identifiers = [
        os.environ[name]
        for name in ("LSB_JOBID", "PBS_JOBID", "SLURM_JOB_ID")
        if os.environ.get(name)
    ]
    if len(identifiers) > 1:
        raise FH1MachineReplayError("multiple scheduler job identifiers are active")
    return identifiers[0] if identifiers else None


def _load_environment_verifier() -> Any:
    import importlib

    name = (
        "scripts.remote.verify_compute_environment_v03"
        if __package__
        else "verify_compute_environment_v03"
    )
    module = importlib.import_module(name)
    required = (
        "verify_pair_artifact",
        "verify_run",
        "verify_workload_receipt",
    )
    if not all(callable(getattr(module, item, None)) for item in required):
        raise FH1MachineReplayError("v0.3 environment triplet verifier is unavailable")
    return module


def _verify_worker(
    *,
    repo: Path,
    bundle_dir: Path,
    expected_bundle_manifest_sha256: str,
    replay_plan_raw: bytes,
    expected_replay_plan_sha256: str,
    receipt_output_dir: Path,
) -> dict[str, Any]:
    require_sha256(expected_bundle_manifest_sha256, name="expected bundle-manifest SHA-256")
    require_sha256(expected_replay_plan_sha256, name="expected replay-plan SHA-256")
    _require_fixed_worker_runtime()
    if (
        type(replay_plan_raw) is not bytes
        or not replay_plan_raw
        or len(replay_plan_raw) > _MAX_PLAN_BYTES
    ):
        raise FH1MachineReplayError("external replay plan is empty or oversized")
    repo = _resolved_directory(repo, name="repository")
    bundle_dir = _resolved_directory(bundle_dir, name="original bundle")
    contract_path = repo / "configs/environments/compute_environment_identity_contract_v0.3.json"
    receipt_output_dir = _resolved_directory(receipt_output_dir, name="receipt output directory")
    expected_pycache = receipt_output_dir.parent / (f".{receipt_output_dir.name}.python-cache-v01")
    pycache_raw = os.environ.get("PYTHONPYCACHEPREFIX")
    if (
        not pycache_raw
        or sys.pycache_prefix is None
        or Path(pycache_raw).resolve(strict=False) != expected_pycache.resolve(strict=False)
        or Path(sys.pycache_prefix).resolve(strict=False) != expected_pycache.resolve(strict=False)
        or expected_pycache.exists()
        or expected_pycache.is_symlink()
    ):
        raise FH1MachineReplayError("isolated Python bytecode-cache prefix differs")
    if _is_within(receipt_output_dir, repo) or _is_within(repo, receipt_output_dir):
        raise FH1MachineReplayError("receipt output directory must be outside the repository")
    try:
        if list(os.scandir(receipt_output_dir)):
            raise FH1MachineReplayError("receipt output directory is not initially empty")
    except OSError as exc:
        raise FH1MachineReplayError("receipt output directory cannot be enumerated") from exc

    original_bundle = _closed_directory_bytes(
        bundle_dir,
        required_relative_paths=replay_common.REQUIRED_OUTPUT_RELATIVE_PATHS,
        maximum_bytes=_MAX_BUNDLE_FILE_BYTES,
        name="original bundle",
    )
    plan = replay_common.load_fh1_finite_cluster_replay_plan_v01(
        replay_plan_raw, expected_plan_sha256=expected_replay_plan_sha256
    )
    if original_bundle[replay_common.REPLAY_PLAN_FILE_NAME] != replay_plan_raw:
        raise FH1MachineReplayError("external replay-plan bytes differ from the bundle copy")

    scientific_manifest_raw = original_bundle[replay_common.SCIENTIFIC_MANIFEST_FILE_NAME]
    scientific_manifest_sha256 = sha256_bytes(scientific_manifest_raw)
    scientific_artifacts = {
        path: original_bundle[path] for path in replay_common.SCIENTIFIC_ARTIFACT_RELATIVE_PATHS
    }
    replay_common.replay_fh1_scientific_artifact_manifest_v01(
        scientific_manifest_raw,
        expected_manifest_sha256=scientific_manifest_sha256,
        artifacts=scientific_artifacts,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
    )
    pre_bundle_artifacts = {
        path: original_bundle[path] for path in replay_common.PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS
    }
    replay_common.replay_fh1_bundle_manifest_v01(
        original_bundle[replay_common.BUNDLE_MANIFEST_FILE_NAME],
        expected_bundle_manifest_sha256=expected_bundle_manifest_sha256,
        artifacts=pre_bundle_artifacts,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
        expected_scientific_manifest_sha256=scientific_manifest_sha256,
    )
    original_source_pre = replay_common.source_material_from_artifacts_v01(
        original_bundle, phase="source_pre"
    )
    original_source_post = replay_common.source_material_from_artifacts_v01(
        original_bundle, phase="source_post"
    )
    original_source_identity, original_tree = _replay_source_raws(
        original_source_pre, expected_commit=plan["source_commit"], expected_repo=repo
    )
    post_identity, post_tree = _replay_source_raws(
        original_source_post, expected_commit=plan["source_commit"], expected_repo=repo
    )
    if (
        original_source_pre != original_source_post
        or original_source_identity != post_identity
        or original_tree != post_tree
    ):
        raise FH1MachineReplayError("original source PRE/POST material differs")
    current_source_identity, current_source_pre, current_tree = _collect_source_raws(
        repo, expected_commit=plan["source_commit"]
    )
    if current_source_pre != original_source_pre or current_tree != original_tree:
        raise FH1MachineReplayError("current source differs from the original admitted source")
    preimport_origins = _verify_critical_source_blobs(
        repo=repo,
        source_identity=current_source_identity,
        tree=current_tree,
    )
    replay_common.load_fh1_workload_command_v01(
        original_bundle[replay_common.WORKLOAD_COMMAND_FILE_NAME],
        plan=plan,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
    )

    # Replay the original raw PRE/workload/POST triplet before importing any
    # F-H1 or NumPy implementation from the working tree.
    environment_verifier = _load_environment_verifier()
    original_workload = environment_verifier.verify_workload_receipt(
        original_bundle[replay_common.ENVIRONMENT_WORKLOAD_FILE_NAME],
        contract_path=contract_path,
    )
    if (
        original_workload["workload_spec_sha256"] != expected_replay_plan_sha256
        or original_workload["scientific_input_manifest_sha256"] != expected_replay_plan_sha256
        or original_workload["checkpoint_input_manifest_sha256"]
        != plan["reference_projection"]["sha256"]
        or original_workload["workload_command_manifest_sha256"]
        != sha256_bytes(original_bundle[replay_common.WORKLOAD_COMMAND_FILE_NAME])
        or original_workload["result_manifest_sha256"] != scientific_manifest_sha256
        or original_workload["checkpoint_output_manifest_sha256"] != scientific_manifest_sha256
    ):
        raise FH1MachineReplayError("original workload receipt bindings differ")
    original_pair = environment_verifier.verify_pair_artifact(
        original_bundle[replay_common.ENVIRONMENT_PAIR_FILE_NAME],
        pre_raw=original_bundle[replay_common.ENVIRONMENT_PRE_FILE_NAME],
        workload_raw=original_bundle[replay_common.ENVIRONMENT_WORKLOAD_FILE_NAME],
        post_raw=original_bundle[replay_common.ENVIRONMENT_POST_FILE_NAME],
        expected_workload_spec_raw_sha256=expected_replay_plan_sha256,
        expected_scientific_input_manifest_sha256=expected_replay_plan_sha256,
        contract_path=contract_path,
    )
    original_environment = _environment_pair_summary(
        original_pair, original_bundle[replay_common.ENVIRONMENT_PAIR_FILE_NAME]
    )

    power_module, server_module, _, module_origins = _bind_tracked_scientific_modules(
        repo=repo,
        source_identity=current_source_identity,
        tree=current_tree,
        environment_verifier_module=environment_verifier,
    )
    if module_origins != preimport_origins:
        raise FH1MachineReplayError("critical source changed across module import")
    collector = environment_verifier.collector
    verifier_context = collector.begin_evidence(
        repo=repo,
        contract_path=contract_path,
        profile="STRICT_CPU_REF",
        run_id=f"fh1-machine-replay-{expected_bundle_manifest_sha256[:24]}",
        workload_id="fh1-finite-cluster-machine-replay-v01",
        workload_spec_sha256=expected_replay_plan_sha256,
        scientific_input_manifest_sha256=expected_replay_plan_sha256,
        seed_registry_sha256=expected_replay_plan_sha256,
        checkpoint_input_manifest_sha256=plan["reference_projection"]["sha256"],
        scheduler_job_id=_active_scheduler_job_id(),
    )
    verifier_pre = canonical_json_bytes(
        collector.collect_receipt(verifier_context, phase="ENV_PRE")
    )

    workload_start = time.monotonic_ns()

    runner_bound = {
        path: original_bundle[path] for path in replay_common.RUNNER_RECEIPT_BOUND_RELATIVE_PATHS
    }
    runner_receipt = replay_common.load_fh1_runner_receipt_v01(
        original_bundle[replay_common.RUNNER_RECEIPT_FILE_NAME],
        expected_receipt_sha256=sha256_bytes(
            original_bundle[replay_common.RUNNER_RECEIPT_FILE_NAME]
        ),
        artifacts=runner_bound,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
        expected_scientific_manifest_sha256=scientific_manifest_sha256,
    )
    if runner_receipt["source"]["source_commit"] != plan["source_commit"]:
        raise FH1MachineReplayError("runner receipt source commit differs from the plan")

    reference = replay_common.load_manifest_bound_reference_projection_v01(
        original_bundle[replay_common.REFERENCE_PROJECTION_FILE_NAME], plan=plan
    )

    comparison_key = plan["expected_comparison_key"]
    replay_scenario = (
        server_module.materialize_fh1_finite_cluster_power_scenario_from_server_projection_v01(
            reference,
            compute_environment_record_raw=verifier_pre,
            expected_design_plan_sha256=comparison_key["design_plan_sha256"],
            expected_scenario_source_sha256=comparison_key["scenario_source_sha256"],
            expected_simulation_code_sha256=comparison_key["simulation_code_sha256"],
            expected_monte_carlo_seed=comparison_key["monte_carlo_seed"],
            expected_scenario_configuration_sha256=comparison_key["scenario_configuration_sha256"],
        )
    )
    replay_result = power_module.run_fh1_finite_cluster_power_lab_v01(replay_scenario)
    replay_projection = (
        server_module.build_fh1_finite_cluster_transport_projection_from_factory_result_v01(
            scenario=replay_scenario, result=replay_result
        )
    )
    replay_projection_raw = replay_projection.canonical_json_bytes()
    if replay_projection_raw != original_bundle[replay_common.SEMANTIC_PROJECTION_FILE_NAME]:
        raise FH1MachineReplayError("fresh semantic projection differs from original exact bytes")
    replay_comparison = server_module.compare_fh1_finite_cluster_server_semantic_projections_v01(
        reference, replay_projection
    )
    replay_comparison_raw = replay_comparison.canonical_json_bytes()
    if replay_comparison_raw != original_bundle[replay_common.SEMANTIC_COMPARISON_FILE_NAME]:
        raise FH1MachineReplayError("fresh semantic comparison differs from original exact bytes")
    comparison_payload = replay_comparison.comparison
    reconstructed_summary = {
        "comparability_mismatch_count": len(comparison_payload["comparability_mismatches"]),
        "recursive_leaf_difference_count": comparison_payload["recursive_leaf_difference_count"],
        "scientific_repeatability_assessment_available": False,
        "semantic_difference_recorded": bool(replay_comparison.differences),
        "status": comparison_payload["status"],
    }
    if runner_receipt["comparison"] != reconstructed_summary:
        raise FH1MachineReplayError("runner comparison summary differs from exact reconstruction")
    numerical_adequacy = replay_result.numerical_adequacy.get("simulation_numerically_adequate")
    if (
        type(numerical_adequacy) is not bool
        or runner_receipt["replay"]["numerical_adequacy"] is not numerical_adequacy
    ):
        raise FH1MachineReplayError("runner numerical adequacy differs from replay result")

    replay_scientific_artifacts = {
        replay_common.COMPUTE_ENVIRONMENT_FILE_NAME: verifier_pre,
        replay_common.REFERENCE_PROJECTION_FILE_NAME: original_bundle[
            replay_common.REFERENCE_PROJECTION_FILE_NAME
        ],
        replay_common.REPLAY_PLAN_FILE_NAME: replay_plan_raw,
        replay_common.RESULT_FILE_NAME: replay_result.canonical_json_bytes(),
        replay_common.SCENARIO_FILE_NAME: replay_scenario.canonical_json_bytes(),
        replay_common.SEMANTIC_COMPARISON_FILE_NAME: replay_comparison_raw,
        replay_common.SEMANTIC_PROJECTION_FILE_NAME: replay_projection_raw,
    }
    replay_scientific_manifest = replay_common.build_fh1_scientific_artifact_manifest_v01(
        replay_scientific_artifacts, replay_plan_sha256=expected_replay_plan_sha256
    )
    replay_scientific_manifest_sha256 = sha256_bytes(replay_scientific_manifest)
    current_source_post_identity, current_source_post, current_post_tree = _collect_source_raws(
        repo, expected_commit=plan["source_commit"]
    )
    if (
        current_source_post != current_source_pre
        or current_source_post_identity != current_source_identity
        or current_post_tree != current_tree
    ):
        raise FH1MachineReplayError("verifier source PRE/POST material differs")
    workload_end = time.monotonic_ns()
    verifier_post = canonical_json_bytes(
        collector.collect_receipt(
            verifier_context,
            phase="ENV_POST",
            checkpoint_output_manifest_sha256=replay_scientific_manifest_sha256,
        )
    )
    verifier_command = _build_workload_command_raw(
        replay_plan_sha256=expected_replay_plan_sha256,
        original_bundle_manifest_sha256=expected_bundle_manifest_sha256,
    )
    verifier_workload = canonical_json_bytes(
        collector.build_workload_receipt(
            verifier_context,
            pre_raw=verifier_pre,
            post_raw=verifier_post,
            workload_start_monotonic_ns=workload_start,
            workload_end_monotonic_ns=workload_end,
            workload_command_manifest_sha256=sha256_bytes(verifier_command),
            scientific_input_manifest_sha256=expected_replay_plan_sha256,
            result_manifest_sha256=replay_scientific_manifest_sha256,
            exit_code=0,
        )
    )
    verifier_pair = environment_verifier.verify_run(
        pre_raw=verifier_pre,
        workload_raw=verifier_workload,
        post_raw=verifier_post,
        expected_workload_spec_raw_sha256=expected_replay_plan_sha256,
        expected_scientific_input_manifest_sha256=expected_replay_plan_sha256,
        contract_path=contract_path,
    )
    verifier_pair_raw = canonical_json_bytes(verifier_pair)
    verifier_environment = _environment_pair_summary(verifier_pair, verifier_pair_raw)
    for field in (
        "allocation_identity_sha256",
        "physical_instance_identity_sha256",
        "runtime_equivalence_identity_sha256",
    ):
        if original_environment[field] != verifier_environment[field]:
            raise FH1MachineReplayError("original and verifier machine identities differ")
    if (
        original_environment["process_identity_sha256"]
        == verifier_environment["process_identity_sha256"]
        or original_environment["process_nonce"] == verifier_environment["process_nonce"]
    ):
        raise FH1MachineReplayError("original and verifier process identities are not distinct")

    replay_artifacts: dict[str, bytes] = {
        **replay_scientific_artifacts,
        replay_common.SCIENTIFIC_MANIFEST_FILE_NAME: replay_scientific_manifest,
        replay_common.WORKLOAD_COMMAND_FILE_NAME: verifier_command,
        replay_common.ENVIRONMENT_WORKLOAD_FILE_NAME: verifier_workload,
        replay_common.ENVIRONMENT_POST_FILE_NAME: verifier_post,
        replay_common.ENVIRONMENT_PAIR_FILE_NAME: verifier_pair_raw,
        **replay_common.source_material_to_artifacts_v01(current_source_pre, phase="source_pre"),
        **replay_common.source_material_to_artifacts_v01(current_source_post, phase="source_post"),
    }
    if set(replay_artifacts) != set(REPLAY_RECEIPT_BOUND_RELATIVE_PATHS):
        raise FH1MachineReplayError("fresh replay artifact inventory differs")
    receipt_raw = _build_machine_replay_receipt(
        replay_artifacts=replay_artifacts,
        original_bundle_artifacts=original_bundle,
        replay_plan_sha256=expected_replay_plan_sha256,
        original_bundle_manifest_sha256=expected_bundle_manifest_sha256,
        original_environment=original_environment,
        verifier_environment=verifier_environment,
        source_commit=plan["source_commit"],
        source_tree_sha256=current_source_identity["tree_sha256"],
        module_origins=module_origins,
        numerical_adequacy=numerical_adequacy,
    )
    all_payloads = {**replay_artifacts, REPLAY_RECEIPT_RELATIVE_PATH: receipt_raw}
    output_manifest_raw = _build_output_manifest(all_payloads)

    if (
        _closed_directory_bytes(
            bundle_dir,
            required_relative_paths=replay_common.REQUIRED_OUTPUT_RELATIVE_PATHS,
            maximum_bytes=_MAX_BUNDLE_FILE_BYTES,
            name="original bundle",
        )
        != original_bundle
    ):
        raise FH1MachineReplayError("original bundle changed during fresh replay")
    pycache = Path(os.environ["PYTHONPYCACHEPREFIX"])
    if pycache.exists() or pycache.is_symlink():
        raise FH1MachineReplayError("isolated Python bytecode-cache path was materialized")
    _stage_output_payloads(
        receipt_output_dir,
        payload_raw_by_path=all_payloads,
        output_manifest_raw=output_manifest_raw,
    )
    output_identity = _output_directory_identity(receipt_output_dir)
    staged = _closed_directory_bytes(
        receipt_output_dir,
        required_relative_paths=OUTPUT_PAYLOAD_RELATIVE_PATHS,
        maximum_bytes=_MAX_BUNDLE_FILE_BYTES,
        name="staged machine replay receipt directory",
    )
    if staged != all_payloads:
        raise FH1MachineReplayError("staged machine replay payload bytes differ")
    _replay_output_manifest(
        output_manifest_raw,
        payload_raw_by_path=staged,
        expected_manifest_sha256=sha256_bytes(output_manifest_raw),
    )
    verified_receipt = load_fh1_machine_replay_receipt_v01(
        staged[REPLAY_RECEIPT_RELATIVE_PATH],
        replay_artifacts={path: staged[path] for path in REPLAY_RECEIPT_BOUND_RELATIVE_PATHS},
        original_bundle_artifacts=original_bundle,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
        expected_bundle_manifest_sha256=expected_bundle_manifest_sha256,
    )
    if (
        _closed_directory_bytes(
            bundle_dir,
            required_relative_paths=replay_common.REQUIRED_OUTPUT_RELATIVE_PATHS,
            maximum_bytes=_MAX_BUNDLE_FILE_BYTES,
            name="original bundle",
        )
        != original_bundle
    ):
        raise FH1MachineReplayError("original bundle changed during output staging")
    final_source_identity, final_source_raws, final_tree = _collect_source_raws(
        repo,
        expected_commit=plan["source_commit"],
    )
    if (
        final_source_identity != current_source_identity
        or final_source_raws != current_source_pre
        or final_tree != current_tree
    ):
        raise FH1MachineReplayError("verifier source changed before completion publication")
    if pycache.exists() or pycache.is_symlink():
        raise FH1MachineReplayError("isolated Python bytecode-cache path was materialized")
    _publish_output_completion_marker(
        receipt_output_dir,
        expected_identity=output_identity,
        output_manifest_raw=output_manifest_raw,
    )
    return verified_receipt


class _SanitizedArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise FH1MachineReplayError("command-line arguments are invalid")


def _parser() -> argparse.ArgumentParser:
    parser = _SanitizedArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--bundle-dir", type=Path, required=True)
    parser.add_argument("--expected-bundle-manifest-sha256", required=True)
    parser.add_argument("--replay-plan", type=Path, required=True)
    parser.add_argument("--expected-replay-plan-sha256", required=True)
    parser.add_argument("--receipt-output-dir", type=Path, required=True)
    return parser


def _child_error_identity(stderr: bytes) -> tuple[str, str]:
    try:
        value = load_json_bytes(stderr, name="worker error", require_canonical=True)
        require_exact_keys(
            value,
            {"error_message_sha256", "error_schema_version", "error_type"},
            name="worker error",
        )
        if value["error_schema_version"] != ERROR_SCHEMA_VERSION:
            raise FH1MachineReplayError("worker error schema differs")
        error_type = value["error_type"]
        if (
            type(error_type) is not str
            or not error_type
            or len(error_type) > 128
            or not all(character.isalnum() or character == "_" for character in error_type)
        ):
            raise FH1MachineReplayError("worker error type is invalid")
        digest = require_sha256(value["error_message_sha256"], name="worker error-message SHA-256")
        return error_type, digest
    except BaseException:
        return "WorkerProtocolError", sha256_bytes(stderr)


def verify_fh1_machine_replay_v01(
    *,
    repo: Path,
    bundle_dir: Path,
    expected_bundle_manifest_sha256: str,
    replay_plan_raw: bytes,
    expected_replay_plan_sha256: str,
    receipt_output_dir: Path,
) -> dict[str, Any]:
    """Run all F-H1 replay validation in a fresh, fixed-policy process."""

    if not all(isinstance(path, Path) for path in (repo, bundle_dir, receipt_output_dir)):
        raise TypeError("repo, bundle_dir, and receipt_output_dir must be pathlib paths")
    require_sha256(expected_bundle_manifest_sha256, name="expected bundle-manifest SHA-256")
    require_sha256(expected_replay_plan_sha256, name="expected replay-plan SHA-256")
    if (
        type(replay_plan_raw) is not bytes
        or not replay_plan_raw
        or len(replay_plan_raw) > _MAX_PLAN_BYTES
    ):
        raise FH1MachineReplayError("external replay plan is empty or oversized")
    repo_resolved = _resolved_directory(repo, name="repository")
    bundle_resolved = _resolved_directory(bundle_dir, name="original bundle")
    bundle_before = _closed_directory_bytes(
        bundle_resolved,
        required_relative_paths=replay_common.REQUIRED_OUTPUT_RELATIVE_PATHS,
        maximum_bytes=_MAX_BUNDLE_FILE_BYTES,
        name="original bundle",
    )
    output_absolute = receipt_output_dir.absolute()
    pycache = output_absolute.parent / f".{output_absolute.name}.python-cache-v01"
    if (
        pycache.exists()
        or pycache.is_symlink()
        or _is_within(pycache.resolve(False), repo_resolved)
    ):
        raise FH1MachineReplayError("isolated Python bytecode-cache path must be new")
    output_resolved = _prepare_output_directory(
        receipt_output_dir, repo=repo_resolved, bundle_dir=bundle_resolved
    )
    child_environment = _child_environment()
    child_environment["PYTHONPYCACHEPREFIX"] = os.fspath(pycache.resolve(strict=False))
    command = [
        os.fspath(Path(sys.executable).resolve(strict=True)),
        "-B",
        os.fspath(Path(__file__).resolve(strict=True)),
        "--repo",
        os.fspath(repo_resolved),
        "--bundle-dir",
        os.fspath(bundle_resolved),
        "--expected-bundle-manifest-sha256",
        expected_bundle_manifest_sha256,
        "--replay-plan",
        "-",
        "--expected-replay-plan-sha256",
        expected_replay_plan_sha256,
        "--receipt-output-dir",
        os.fspath(output_resolved),
    ]
    completed: subprocess.CompletedProcess[bytes] | None = None
    process_error: BaseException | None = None
    try:
        completed = subprocess.run(
            command,
            input=replay_plan_raw,
            capture_output=True,
            cwd=output_resolved,
            env=child_environment,
            shell=False,
            check=False,
            timeout=_CHILD_TIMEOUT_SECONDS,
        )
    except BaseException as exc:
        process_error = exc
    try:
        bundle_after = _closed_directory_bytes(
            bundle_resolved,
            required_relative_paths=replay_common.REQUIRED_OUTPUT_RELATIVE_PATHS,
            maximum_bytes=_MAX_BUNDLE_FILE_BYTES,
            name="original bundle",
        )
        if bundle_after != bundle_before:
            raise FH1MachineReplayError("original bundle changed during child replay")
    except BaseException:
        raise
    if process_error is not None:
        error_type, digest = _child_error_identity(type(process_error).__name__.encode("ascii"))
        raise FH1MachineReplayError(
            f"independent replay worker failed: {error_type}:{digest}"
        ) from None
    if completed is None:  # pragma: no cover - defensive type narrowing
        raise FH1MachineReplayError("independent replay worker did not return")
    if completed.returncode != 0 or completed.stdout or completed.stderr:
        error_type, digest = _child_error_identity(completed.stderr)
        raise FH1MachineReplayError(f"independent replay worker failed: {error_type}:{digest}")
    if pycache.exists() or pycache.is_symlink():
        raise FH1MachineReplayError("isolated Python bytecode-cache path was materialized")
    try:
        published = _closed_directory_bytes(
            output_resolved,
            required_relative_paths=REQUIRED_OUTPUT_RELATIVE_PATHS,
            maximum_bytes=_MAX_BUNDLE_FILE_BYTES,
            name="machine replay receipt directory",
        )
        payloads = {path: published[path] for path in OUTPUT_PAYLOAD_RELATIVE_PATHS}
        _replay_output_manifest(
            published[OUTPUT_MANIFEST_RELATIVE_PATH],
            payload_raw_by_path=payloads,
            expected_manifest_sha256=sha256_bytes(published[OUTPUT_MANIFEST_RELATIVE_PATH]),
        )
        if published[replay_common.REPLAY_PLAN_FILE_NAME] != replay_plan_raw:
            raise FH1MachineReplayError("published replay plan differs from external bytes")
        receipt = load_fh1_machine_replay_receipt_v01(
            published[REPLAY_RECEIPT_RELATIVE_PATH],
            replay_artifacts={
                path: published[path] for path in REPLAY_RECEIPT_BOUND_RELATIVE_PATHS
            },
            original_bundle_artifacts=bundle_before,
            expected_replay_plan_sha256=expected_replay_plan_sha256,
            expected_bundle_manifest_sha256=expected_bundle_manifest_sha256,
        )
    except BaseException:
        raise
    return receipt


verify_fh1_finite_cluster_replay_receipt_v01 = verify_fh1_machine_replay_v01


def _read_stdin_plan() -> bytes:
    raw = sys.stdin.buffer.read(_MAX_PLAN_BYTES + 1)
    if not raw or len(raw) > _MAX_PLAN_BYTES:
        raise FH1MachineReplayError("external replay plan is empty or oversized")
    return raw


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
        internal = os.environ.get(_INTERNAL_WORKER_ENVIRONMENT) == "1"
        if internal:
            if args.replay_plan != Path("-"):
                raise FH1MachineReplayError("internal worker requires plan bytes on stdin")
            _verify_worker(
                repo=args.repo,
                bundle_dir=args.bundle_dir,
                expected_bundle_manifest_sha256=args.expected_bundle_manifest_sha256,
                replay_plan_raw=_read_stdin_plan(),
                expected_replay_plan_sha256=args.expected_replay_plan_sha256,
                receipt_output_dir=args.receipt_output_dir,
            )
        else:
            replay_plan_raw = _read_regular_file(
                args.replay_plan,
                maximum_bytes=_MAX_PLAN_BYTES,
                name="external replay plan",
            )
            receipt = verify_fh1_machine_replay_v01(
                repo=args.repo,
                bundle_dir=args.bundle_dir,
                expected_bundle_manifest_sha256=args.expected_bundle_manifest_sha256,
                replay_plan_raw=replay_plan_raw,
                expected_replay_plan_sha256=args.expected_replay_plan_sha256,
                receipt_output_dir=args.receipt_output_dir,
            )
            try:
                published = _closed_directory_bytes(
                    args.receipt_output_dir.resolve(strict=True),
                    required_relative_paths=REQUIRED_OUTPUT_RELATIVE_PATHS,
                    maximum_bytes=_MAX_BUNDLE_FILE_BYTES,
                    name="machine replay receipt directory",
                )
                payloads = {path: published[path] for path in OUTPUT_PAYLOAD_RELATIVE_PATHS}
                manifest_raw = published[OUTPUT_MANIFEST_RELATIVE_PATH]
                _replay_output_manifest(
                    manifest_raw,
                    payload_raw_by_path=payloads,
                    expected_manifest_sha256=sha256_bytes(manifest_raw),
                )
                if published[REPLAY_RECEIPT_RELATIVE_PATH] != canonical_json_bytes(receipt):
                    raise FH1MachineReplayError(
                        "CLI output differs from the fully verified replay receipt"
                    )
            except BaseException:
                raise
            sys.stdout.buffer.write(
                canonical_json_bytes(
                    {
                        "output_manifest_sha256": sha256_bytes(manifest_raw),
                        "schema_version": "FH1-MACHINE-REPLAY-CLI-SUCCESS-v0.1",
                    }
                )
            )
            sys.stdout.buffer.flush()
    except SystemExit as exc:
        return int(exc.code or 0)
    except BaseException as exc:
        _print_sanitized_error(exc)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover - direct CLI
    raise SystemExit(main())


__all__ = [
    "FH1MachineReplayError",
    "OUTPUT_MANIFEST_RELATIVE_PATH",
    "OUTPUT_PAYLOAD_RELATIVE_PATHS",
    "RECEIPT_SCHEMA_VERSION",
    "REPLAY_RECEIPT_RELATIVE_PATH",
    "REQUIRED_OUTPUT_RELATIVE_PATHS",
    "load_fh1_machine_replay_receipt_v01",
    "verify_fh1_finite_cluster_replay_receipt_v01",
    "verify_fh1_machine_replay_v01",
]
