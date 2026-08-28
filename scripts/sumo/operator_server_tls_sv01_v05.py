#!/usr/bin/env python3
"""Controlled two-environment operator for TLS-SV01 zero-step evidence.

This local operator never imports SUMO or TraCI.  It requires a clean committed
source tree, the persistent runtime-state authority, an exact-commit runtime
attestation run, and the fixed SSH policy.  All traffic processes execute on
the two designated research servers.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import io
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tarfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA_VERSION = "T2-TLS-SV01-OPERATOR-v0.1.0"
LOCAL_ACCEPTANCE_FAILURE_SCHEMA_VERSION = (
    "T2-TLS-SV01-LOCAL-ACCEPTANCE-FAILURE-v0.1.0"
)
CAMPAIGN_FAILURE_SCHEMA_VERSION = "T2-TLS-SV01-CAMPAIGN-FAILURE-v0.1.0"
REMOTE_BASE = "NaturePaper_PINN_ST_zero_step_v05"
COLLECTOR_RELATIVE_PATH = "scripts/sumo/collect_server_tls_sv01_v05.py"
OPERATOR_RELATIVE_PATH = "scripts/sumo/operator_server_tls_sv01_v05.py"
RUNTIME_OPERATOR_RELATIVE_PATH = (
    "scripts/sumo/operator_server_runtime_capture_v05.py"
)
RUNTIME_LOCK_RELATIVE_PATH = (
    "configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml"
)
RUNTIME_COLLECTOR_RELATIVE_PATH = (
    "scripts/sumo/collect_server_runtime_attestation_v05.py"
)
RUNTIME_WRAPPER_RELATIVE_PATH = (
    "scripts/sumo/remote_server_runtime_capture_wrapper_v05.py"
)
CONTROLLED_SOURCE_PATHS = (
    RUNTIME_LOCK_RELATIVE_PATH,
    RUNTIME_COLLECTOR_RELATIVE_PATH,
    COLLECTOR_RELATIVE_PATH,
    RUNTIME_OPERATOR_RELATIVE_PATH,
    RUNTIME_WRAPPER_RELATIVE_PATH,
    OPERATOR_RELATIVE_PATH,
    "src/cascade_pinn/__init__.py",
    "src/cascade_pinn/sumo/__init__.py",
    "src/cascade_pinn/sumo/ledger.py",
    "src/cascade_pinn/sumo/mapping.py",
    "src/cascade_pinn/sumo/model.py",
    "src/cascade_pinn/sumo/server_runtime_v05.py",
    "src/cascade_pinn/sumo/server_runtime_attestation_v05.py",
    "src/cascade_pinn/sumo/tls_sv01.py",
    "src/cascade_pinn/sumo/tls_sv01_server_v05.py",
    "src/cascade_pinn/sumo/toy_assets.py",
)
REFERENCE_ROLE_ID = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
COMPATIBILITY_ROLE_ID = "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY"
SV05_CANDIDATE_ROLE_ID = "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE"
ROLE_SLOTS = {REFERENCE_ROLE_ID: "GPU1", COMPATIBILITY_ROLE_ID: "GPU2"}
MAX_ARCHIVE_BYTES = 32_000_000
MAX_STDERR_BYTES = 2_000_000
MAX_STDOUT_BYTES = 2_000_000
_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?\Z", re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)


class OperatorError(RuntimeError):
    """A controlled Git, source, policy, deployment, or evidence check failed."""


def _canonical_json(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _now_compact() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _strict_id(value: object, *, name: str) -> str:
    if type(value) is not str or _ID.fullmatch(value) is None:
        raise OperatorError(f"{name} is not a strict identifier")
    return value


def _regular_bytes(path: Path, *, name: str, maximum: int, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
    except OSError as error:
        raise OperatorError(f"cannot stat {name}") from error
    minimum = 0 if allow_empty else 1
    if (
        stat.S_ISLNK(before.st_mode)
        or _is_reparse_stat(before)
        or not stat.S_ISREG(before.st_mode)
        or not minimum <= before.st_size <= maximum
    ):
        raise OperatorError(f"{name} is not a bounded non-symlink regular file")
    raw = path.read_bytes()
    after = path.lstat()
    identity = lambda row: (
        row.st_dev,
        row.st_ino,
        row.st_mode,
        row.st_size,
        row.st_mtime_ns,
        row.st_ctime_ns,
        getattr(row, "st_file_attributes", 0),
    )
    if len(raw) > maximum or identity(before) != identity(after):
        raise OperatorError(f"{name} changed during read")
    return raw


def _is_reparse_stat(value: os.stat_result | object) -> bool:
    attributes = getattr(value, "st_file_attributes", 0)
    marker = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attributes & marker)


def _stat_identity(value: os.stat_result | object) -> tuple[object, ...]:
    return (
        getattr(value, "st_dev"),
        getattr(value, "st_ino"),
        getattr(value, "st_mode"),
        getattr(value, "st_size"),
        getattr(value, "st_mtime_ns"),
        getattr(value, "st_ctime_ns"),
        getattr(value, "st_file_attributes", 0),
    )


def _canonical_object(path: Path, *, name: str) -> tuple[bytes, dict[str, Any]]:
    raw = _regular_bytes(path, name=name, maximum=16_000_000)
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise OperatorError(f"{name} is not JSON") from error
    if type(value) is not dict or _canonical_json(value) != raw:
        raise OperatorError(f"{name} is not canonical JSON")
    return raw, value


def _load_module_from_commit_bytes(name: str, path: Path, raw: bytes) -> Any:
    spec = importlib.util.spec_from_loader(name, loader=None, origin=str(path))
    if spec is None:
        raise OperatorError(f"cannot define controlled module {name}")
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(path)
    sys.modules[name] = module
    try:
        code = compile(raw, str(path), "exec", dont_inherit=True, optimize=0)
        exec(code, module.__dict__)
    except Exception as error:
        raise OperatorError(f"controlled module {name} failed to load") from error
    return module


class _CommitSourceFinder:
    """Load the controlled ``cascade_pinn`` closure only from commit bytes."""

    def __init__(
        self,
        repo: Path,
        source_records: Mapping[str, Mapping[str, Any]],
    ) -> None:
        entries: dict[str, tuple[Path, bytes, bool]] = {}
        for relative, record in source_records.items():
            if not relative.startswith("src/cascade_pinn/") or not relative.endswith(".py"):
                continue
            parts = relative.split("/")
            if parts[0] != "src" or parts[1] != "cascade_pinn" or len(parts) < 3:
                raise OperatorError("controlled Python source path is invalid")
            is_package = parts[-1] == "__init__.py"
            module_parts = parts[1:-1] if is_package else [*parts[1:-1], parts[-1][:-3]]
            module_name = ".".join(module_parts)
            raw = record.get("raw") if type(record) is dict else None
            if (
                not module_name
                or module_name in entries
                or type(raw) is not bytes
                or not raw
            ):
                raise OperatorError("controlled Python source record is invalid")
            entries[module_name] = (repo / relative, raw, is_package)
        if "cascade_pinn" not in entries or "cascade_pinn.sumo" not in entries:
            raise OperatorError("controlled package roots are absent")
        self.entries = entries
        self.loaded: set[str] = set()

    def find_spec(
        self,
        fullname: str,
        _path: object = None,
        _target: object = None,
    ) -> Any:
        entry = self.entries.get(fullname)
        if entry is None:
            if fullname == "cascade_pinn" or fullname.startswith("cascade_pinn."):
                raise ModuleNotFoundError(
                    f"uncontrolled project module import is forbidden: {fullname}"
                )
            return None
        path, _raw, is_package = entry
        spec = importlib.util.spec_from_loader(
            fullname,
            self,
            origin=str(path),
            is_package=is_package,
        )
        if spec is None:
            raise OperatorError(f"cannot define controlled module {fullname}")
        if is_package:
            spec.submodule_search_locations = [str(path.parent)]
        return spec

    @staticmethod
    def create_module(_spec: object) -> None:
        return None

    def exec_module(self, module: Any) -> None:
        name = module.__spec__.name
        path, raw, _is_package = self.entries[name]
        if name in self.loaded:
            raise OperatorError(f"controlled module loaded more than once: {name}")
        module.__file__ = str(path)
        code = compile(raw, str(path), "exec", dont_inherit=True, optimize=0)
        exec(code, module.__dict__)
        self.loaded.add(name)


def _import_modules_from_commit_bytes(
    repo: Path,
    source_records: Mapping[str, Mapping[str, Any]],
    requested: Sequence[str],
) -> dict[str, Any]:
    if (
        not requested
        or len(set(requested)) != len(requested)
        or any(
            name == "cascade_pinn" or name.startswith("cascade_pinn.")
            for name in sys.modules
        )
    ):
        raise OperatorError("controlled project import precondition differs")
    finder = _CommitSourceFinder(repo, source_records)
    sys.meta_path.insert(0, finder)
    try:
        modules = {name: importlib.import_module(name) for name in requested}
        if finder.loaded != set(finder.entries):
            raise OperatorError("controlled project module closure was not loaded exactly")
        for name, (_path, _raw, is_package) in finder.entries.items():
            if is_package:
                package = sys.modules[name]
                package.__path__ = ()
                package.__spec__.submodule_search_locations = []
    except Exception as error:
        for name in tuple(sys.modules):
            if name == "cascade_pinn" or name.startswith("cascade_pinn."):
                del sys.modules[name]
        if isinstance(error, OperatorError):
            raise
        raise OperatorError("controlled project modules failed to load") from error
    finally:
        if finder in sys.meta_path:
            sys.meta_path.remove(finder)
    return modules


def _git(repo: Path, arguments: Sequence[str], git_executable: Path) -> bytes:
    environment = dict(os.environ)
    if any(name.upper().startswith("GIT_") for name in environment):
        raise OperatorError("caller Git environment is forbidden")
    environment.update(
        {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_NO_REPLACE_OBJECTS": "1",
            "LC_ALL": "C",
        }
    )
    try:
        result = subprocess.run(
            [
                str(git_executable),
                "--no-replace-objects",
                "-c",
                "core.quotePath=false",
                "-C",
                str(repo),
                *arguments,
            ],
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise OperatorError("controlled Git query failed") from error
    if result.returncode != 0 or len(result.stderr) > MAX_STDERR_BYTES:
        raise OperatorError("controlled Git query did not complete")
    return bytes(result.stdout)


def _bootstrap_trusted_platform_state_base() -> Path:
    """Locate platform state without trusting process environment variables."""

    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            buffer = ctypes.create_unicode_buffer(32768)
            shell32 = ctypes.WinDLL("shell32", use_last_error=True)
            shell32.SHGetFolderPathW.argtypes = (
                wintypes.HWND,
                ctypes.c_int,
                wintypes.HANDLE,
                wintypes.DWORD,
                wintypes.LPWSTR,
            )
            shell32.SHGetFolderPathW.restype = ctypes.c_long
            if shell32.SHGetFolderPathW(None, 28, None, 0, buffer) != 0 or not buffer.value:
                raise OperatorError("Windows platform-state lookup failed")
            base = Path(buffer.value)
        except (AttributeError, OSError, TypeError, ValueError) as error:
            raise OperatorError("Windows platform-state lookup failed") from error
    else:
        try:
            import pwd

            account_directory = pwd.getpwuid(os.getuid()).pw_dir
        except (ImportError, KeyError, OSError) as error:
            raise OperatorError("POSIX account database lookup failed") from error
        if (
            type(account_directory) is not str
            or not account_directory
            or not os.path.isabs(account_directory)
        ):
            raise OperatorError("POSIX account directory is invalid")
        base = Path(account_directory) / ".local" / "state"
    value = Path(os.path.abspath(base))
    if not value.is_absolute():
        raise OperatorError("platform-state base is not absolute")
    return value


def _path_outside_repository(path: Path, repo: Path, *, name: str) -> Path:
    value = Path(os.path.abspath(path))
    repository = Path(os.path.abspath(repo))
    try:
        common = os.path.commonpath((os.path.realpath(value), os.path.realpath(repository)))
    except ValueError:
        common = ""
    if common == os.path.realpath(repository):
        raise OperatorError(f"{name} must be outside the repository")
    for candidate in (value, *value.parents):
        if candidate.exists():
            metadata = os.lstat(candidate)
            if candidate.is_symlink() or _is_reparse_stat(metadata):
                raise OperatorError(f"{name} path contains a link or reparse point")
    return value


def _bootstrap_git_executable(repo: Path, policy_path: Path) -> Path:
    policy = _path_outside_repository(policy_path, repo, name="SSH policy manifest")
    raw = _regular_bytes(policy, name="SSH policy manifest", maximum=1 << 20)
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise OperatorError("SSH policy manifest is not strict JSON") from error
    if type(value) is not dict or _canonical_json(value) != raw:
        raise OperatorError("SSH policy manifest is not canonical JSON")
    clients = value.get("clients")
    record = clients.get("git") if type(clients) is dict else None
    if (
        type(record) is not dict
        or set(record) != {"path", "sha256"}
        or type(record.get("path")) is not str
        or not os.path.isabs(record["path"])
        or type(record.get("sha256")) is not str
        or _SHA.fullmatch(record["sha256"]) is None
    ):
        raise OperatorError("SSH policy Git client record is invalid")
    executable = _path_outside_repository(
        Path(record["path"]), repo, name="Git executable"
    )
    executable_raw = _regular_bytes(
        executable, name="Git executable", maximum=1 << 28
    )
    if _sha256(executable_raw) != record["sha256"]:
        raise OperatorError("Git executable differs from the SSH policy")
    return executable


def _repository_snapshot(
    repo: Path, git_executable: Path
) -> tuple[str, dict[str, dict[str, Any]]]:
    root = Path(os.path.abspath(repo))
    if not root.is_dir() or root.is_symlink() or _is_reparse_stat(os.lstat(root)):
        raise OperatorError("repository root is unavailable")
    top = _git(root, ("rev-parse", "--show-toplevel"), git_executable).decode(
        "utf-8", errors="strict"
    ).strip()
    if os.path.realpath(top) != os.path.realpath(root):
        raise OperatorError("requested directory is not the repository root")
    if _git(root, ("status", "--porcelain=v1", "--untracked-files=all"), git_executable):
        raise OperatorError("formal TLS-SV01 execution requires a clean Git tree")
    commit = _git(
        root, ("rev-parse", "--verify", "HEAD^{commit}"), git_executable
    ).decode("ascii", errors="strict").strip()
    if _COMMIT.fullmatch(commit) is None:
        raise OperatorError("Git HEAD is not a full commit")
    records: dict[str, dict[str, Any]] = {}
    for relative in CONTROLLED_SOURCE_PATHS:
        tree = _git(root, ("ls-tree", commit, "--", relative), git_executable).decode(
            "utf-8", errors="strict"
        ).strip()
        match = re.fullmatch(
            r"(100644|100755) blob ([0-9a-f]{40}(?:[0-9a-f]{24})?)\t(.+)",
            tree,
        )
        if match is None or match.group(3) != relative:
            raise OperatorError("controlled source is absent from the HEAD tree")
        raw = _git(
            root,
            ("cat-file", "blob", f"{commit}:{relative}"),
            git_executable,
        )
        worktree = root / Path(relative)
        expected_realpath = os.path.join(os.path.realpath(root), *Path(relative).parts)
        if os.path.realpath(worktree) != expected_realpath:
            raise OperatorError("controlled source path was redirected")
        observed = _regular_bytes(
            worktree, name=f"controlled source {relative}", maximum=32_000_000
        )
        if observed != raw:
            raise OperatorError("working-tree source differs from the HEAD blob")
        records[relative] = {
            "byte_count": len(raw),
            "git_mode": match.group(1),
            "path": relative,
            "raw": raw,
            "sha256": _sha256(raw),
        }
    executed = Path(os.path.abspath(__file__))
    expected = root / OPERATOR_RELATIVE_PATH
    if (
        os.path.realpath(executed) != os.path.realpath(expected)
        or executed.is_symlink()
        or _is_reparse_stat(os.lstat(executed))
        or _regular_bytes(executed, name="executing TLS-SV01 operator", maximum=2_000_000)
        != records[OPERATOR_RELATIVE_PATH]["raw"]
    ):
        raise OperatorError("executing TLS-SV01 operator differs from the HEAD blob")
    return commit, records


def _revalidate_repository_snapshot(
    repo: Path,
    git_executable: Path,
    commit: str,
    expected: Mapping[str, Mapping[str, Any]],
) -> None:
    observed_commit, observed = _repository_snapshot(repo, git_executable)
    if observed_commit != commit or set(observed) != set(expected):
        raise OperatorError("controlled source snapshot changed")
    for relative in expected:
        if any(
            observed[relative][field] != expected[relative][field]
            for field in ("byte_count", "git_mode", "path", "raw", "sha256")
        ):
            raise OperatorError("controlled source snapshot changed")


def _source_snapshot_sha256(records: Mapping[str, Mapping[str, Any]]) -> str:
    manifest = [
        {
            field: records[relative][field]
            for field in ("byte_count", "git_mode", "path", "sha256")
        }
        for relative in sorted(records)
    ]
    return _sha256(_canonical_json(manifest))


def _component_path(runtime: Mapping[str, Any], component_id: str) -> str:
    rows = runtime.get("artifact_evidence")
    if type(rows) is not list:
        raise OperatorError("runtime artifact evidence is absent")
    matches = [
        row for row in rows if type(row) is dict and row.get("component_id") == component_id
    ]
    if len(matches) != 1 or type(matches[0].get("realpath")) is not str:
        raise OperatorError(f"runtime receipt lacks unique {component_id} path")
    return matches[0]["realpath"]


def _revalidate_exact_state(
    runtime_operator: Any,
    *,
    repo: Path,
    state_root: Path,
    expected: dict[str, Any],
) -> dict[str, Any]:
    observed = runtime_operator._revalidate_state_authority(repo, state_root, expected)
    exact_fields = (
        "fault_path_binding_sha256",
        "genesis_high_water",
        "genesis_inventory_sha256",
        "head_path_binding_sha256",
        "head_sha256",
        "locator_path_binding_sha256",
        "locator_sha256",
        "lock_path_binding_sha256",
        "marker_sha256",
        "namespace_id",
        "state_root_binding_sha256",
        "high_water",
        "inventory_sha256",
        "tail_sha256",
    )
    if any(observed.get(field) != expected.get(field) for field in exact_fields):
        raise OperatorError("runtime state authority changed during TLS-SV01")
    return observed


_RUNTIME_FAILURE_AUTHORITIES = (
    "campaign.failure.json",
    "deployment_campaign.failure.json",
)


def _reject_runtime_failure_authority(
    runtime_run_dir: Path,
    *,
    expected_runtime_run_snapshot: tuple[int, ...] | None = None,
) -> None:
    before_snapshot = _runtime_run_directory_snapshot(runtime_run_dir)
    for filename in _RUNTIME_FAILURE_AUTHORITIES:
        marker = runtime_run_dir / filename
        try:
            marker.lstat()
        except FileNotFoundError:
            continue
        except OSError as error:
            raise OperatorError(
                f"runtime failure authority cannot be inspected: {filename}"
            ) from error
        raise OperatorError(f"runtime failure authority is present: {filename}")
    if (
        expected_runtime_run_snapshot is not None
        and before_snapshot != expected_runtime_run_snapshot
    ):
        raise OperatorError("runtime run directory identity differs")
    after_snapshot = _runtime_run_directory_snapshot(runtime_run_dir)
    if (
        after_snapshot != before_snapshot
        or (
            expected_runtime_run_snapshot is not None
            and after_snapshot != expected_runtime_run_snapshot
        )
    ):
        raise OperatorError(
            "runtime run directory changed during failure-authority inspection"
        )


def _directory_snapshot(value: os.stat_result) -> tuple[int, ...]:
    return (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_nlink,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
        int(getattr(value, "st_file_attributes", 0)),
    )


def _runtime_run_directory_snapshot(runtime_run_dir: Path) -> tuple[int, ...]:
    try:
        metadata = runtime_run_dir.lstat()
    except OSError as error:
        raise OperatorError("runtime run directory cannot be inspected") from error
    if not stat.S_ISDIR(metadata.st_mode) or _is_reparse_stat(metadata):
        raise OperatorError("runtime run directory is unavailable")
    return _directory_snapshot(metadata)


def _bounded_runtime_receipt_paths(
    receipt_dir: Path,
    expected_names: set[str],
) -> dict[str, Path]:
    try:
        before = receipt_dir.lstat()
    except OSError as error:
        raise OperatorError("runtime receipt directory is unavailable") from error
    if not stat.S_ISDIR(before.st_mode) or _is_reparse_stat(before):
        raise OperatorError("runtime receipt directory is unavailable")

    receipt_paths: dict[str, Path] = {}
    expected_count = len(expected_names)
    try:
        with os.scandir(receipt_dir) as entries:
            for observed_count, entry in enumerate(entries, start=1):
                filename = entry.name
                if (
                    observed_count > expected_count
                    or filename not in expected_names
                    or filename in receipt_paths
                ):
                    raise OperatorError(
                        "runtime receipt file universe differs from campaign"
                    )
                try:
                    metadata = entry.stat(follow_symlinks=False)
                except OSError as error:
                    raise OperatorError("runtime receipt is unavailable") from error
                if not stat.S_ISREG(metadata.st_mode) or _is_reparse_stat(metadata):
                    raise OperatorError("runtime receipt is not a regular file")
                receipt_paths[filename] = receipt_dir / filename
        after = receipt_dir.lstat()
    except OperatorError:
        raise
    except OSError as error:
        raise OperatorError("runtime receipt directory is unavailable") from error

    if (
        not stat.S_ISDIR(after.st_mode)
        or _is_reparse_stat(after)
        or _directory_snapshot(after) != _directory_snapshot(before)
        or set(receipt_paths) != expected_names
    ):
        raise OperatorError("runtime receipt file universe differs from campaign")
    return receipt_paths


def _runtime_inputs(
    runtime_run_dir: Path,
    *,
    commit: str,
    runtime_module: Any,
    runtime_operator: Any,
    runtime_lock_raw: bytes,
    repo: Path,
    state_root: Path,
    state_authority: dict[str, Any],
    current_policy_binding: dict[str, Any],
    source_records: Mapping[str, Mapping[str, Any]],
) -> tuple[bytes, dict[str, tuple[bytes, dict[str, Any]]]]:
    _reject_runtime_failure_authority(runtime_run_dir)
    authority_digest_fields = (
        "fault_path_binding_sha256",
        "genesis_inventory_sha256",
        "head_path_binding_sha256",
        "head_sha256",
        "inventory_sha256",
        "locator_path_binding_sha256",
        "locator_sha256",
        "lock_path_binding_sha256",
        "marker_sha256",
        "state_root_binding_sha256",
        "tail_sha256",
    )
    if (
        any(
            type(state_authority.get(field)) is not str
            or _SHA.fullmatch(state_authority[field]) is None
            for field in authority_digest_fields
        )
        or type(state_authority.get("high_water")) is not int
        or type(state_authority.get("genesis_high_water")) is not int
        or type(state_authority.get("namespace_id")) is not str
        or _ID.fullmatch(state_authority["namespace_id"]) is None
    ):
        raise OperatorError("runtime state authority shape differs")
    expected_parent = state_root / "runs"
    if (
        not expected_parent.is_dir()
        or expected_parent.is_symlink()
        or _is_reparse_stat(os.lstat(expected_parent))
        or runtime_run_dir.parent != expected_parent
        or os.path.realpath(runtime_run_dir.parent) != os.path.realpath(expected_parent)
        or runtime_run_dir.is_symlink()
        or not runtime_run_dir.is_dir()
        or _is_reparse_stat(os.lstat(runtime_run_dir))
    ):
        raise OperatorError("runtime run is outside the authoritative state namespace")
    deployment_raw, deployment = _canonical_object(
        runtime_run_dir / "deployment_manifest.json", name="runtime deployment manifest"
    )
    frozen_records = dict(source_records)
    expected_bundle = runtime_operator._bundle_bytes(frozen_records)
    expected_deployment = runtime_operator._deployment_manifest(
        commit,
        runtime_run_dir.name,
        frozen_records,
        expected_bundle,
    )
    observed_bundle = _regular_bytes(
        runtime_run_dir / "source.tar",
        name="runtime source bundle",
        maximum=len(expected_bundle),
    )
    if observed_bundle != expected_bundle or deployment != expected_deployment:
        raise OperatorError("runtime deployment differs from current HEAD blobs")
    _verification_raw, verification = _canonical_object(
        runtime_run_dir / "verification.json", name="runtime verification"
    )
    _campaign_raw, campaign = _canonical_object(
        runtime_run_dir / "campaign.json", name="runtime campaign"
    )
    policy_binding_raw, stored_policy_binding = _canonical_object(
        runtime_run_dir / "policy_binding.json", name="runtime policy binding"
    )
    expected_verification_keys = {
        "deployment_manifest_sha256",
        "domain_scope",
        "git_commit",
        "policy_binding_sha256",
        "research_authorized",
        "run_id",
        "schema_version",
        "sequence_ledger_high_water",
        "sequence_ledger_inventory_sha256",
        "sequence_namespace_id",
        "state_fault_path_binding_sha256",
        "state_head_path_binding_sha256",
        "state_head_sha256",
        "state_locator_path_binding_sha256",
        "state_locator_sha256",
        "state_lock_path_binding_sha256",
        "state_root_binding_sha256",
        "sv05",
        "traffic_process_started",
    }
    state_bindings = {
        "sequence_ledger_high_water": "high_water",
        "sequence_ledger_inventory_sha256": "inventory_sha256",
        "sequence_namespace_id": "namespace_id",
        "state_fault_path_binding_sha256": "fault_path_binding_sha256",
        "state_head_path_binding_sha256": "head_path_binding_sha256",
        "state_head_sha256": "head_sha256",
        "state_locator_path_binding_sha256": "locator_path_binding_sha256",
        "state_locator_sha256": "locator_sha256",
        "state_lock_path_binding_sha256": "lock_path_binding_sha256",
        "state_root_binding_sha256": "state_root_binding_sha256",
    }
    policy_binding_sha256 = runtime_operator._validate_recovery_policy_binding(
        policy_binding_raw,
        stored_policy_binding,
        campaign,
        current_policy_binding,
    )
    if (
        set(verification) != expected_verification_keys
        or set(deployment)
        != {
            "bundle",
            "files",
            "git_commit",
            "operator_controlled_sources",
            "run_id",
            "schema_version",
        }
        or deployment.get("schema_version") != runtime_operator.MANIFEST_SCHEMA_VERSION
        or deployment.get("git_commit") != commit
        or verification.get("git_commit") != commit
        or deployment.get("run_id") != verification.get("run_id")
        or runtime_run_dir.name != verification.get("run_id")
        or verification.get("schema_version")
        != runtime_operator.EXECUTION_RESULT_SCHEMA_VERSION
        or verification.get("domain_scope")
        != "road_transportation_network_only"
        or verification.get("deployment_manifest_sha256") != _sha256(deployment_raw)
        or verification.get("policy_binding_sha256") != policy_binding_sha256
        or any(
            verification.get(result_field) != state_authority.get(authority_field)
            for result_field, authority_field in state_bindings.items()
        )
        or verification.get("research_authorized") is not False
        or verification.get("traffic_process_started") is not False
    ):
        raise OperatorError("runtime attestation run is not bound to current clean commit")
    sv05 = verification.get("sv05")
    expected_sv05_keys = {
        "candidate_capture_id",
        "complete_runtime_byte_identity_claim",
        "gate_id",
        "identity_scope",
        "is_authorization_capability",
        "reference_capture_id",
        "run_id",
        "status",
    }
    if (
        type(sv05) is not dict
        or set(sv05) != expected_sv05_keys
        or sv05.get("run_id") != verification["run_id"]
        or sv05.get("gate_id") != "T2-RUNTIME-SV05"
        or sv05.get("status") != "PASS"
        or sv05.get("identity_scope")
        != "SELECTED_ARTIFACT_AND_TREE_IDENTITY_ONLY"
        or sv05.get("complete_runtime_byte_identity_claim") is not False
        or sv05.get("is_authorization_capability") is not False
    ):
        raise OperatorError("runtime SV05 evidence is absent or non-passing")
    captures = runtime_operator._validate_campaign_and_ledger(
        campaign,
        repo=repo,
        state_root=state_root,
        run_id=verification["run_id"],
        commit=commit,
        policy_binding_sha256=policy_binding_sha256,
        state_authority=state_authority,
    )
    campaign_by_role = {row["role_id"]: row for row in captures}
    if (
        set(campaign_by_role)
        != {REFERENCE_ROLE_ID, SV05_CANDIDATE_ROLE_ID, COMPATIBILITY_ROLE_ID}
        or sv05["reference_capture_id"]
        != campaign_by_role[REFERENCE_ROLE_ID]["capture_id"]
        or sv05["candidate_capture_id"]
        != campaign_by_role[SV05_CANDIDATE_ROLE_ID]["capture_id"]
    ):
        raise OperatorError("runtime SV05/campaign capture identity differs")
    receipt_dir = runtime_run_dir / "receipts"
    expected_receipts = {
        f"{row['capture_id']}.json": row for row in captures
    }
    receipt_paths = _bounded_runtime_receipt_paths(
        receipt_dir,
        set(expected_receipts),
    )
    roles: dict[str, tuple[bytes, dict[str, Any]]] = {}
    for filename in sorted(expected_receipts):
        path = receipt_paths[filename]
        raw, value = _canonical_object(path, name="runtime receipt")
        campaign_row = expected_receipts[filename]
        role_id = campaign_row["role_id"]
        try:
            verified = runtime_module.verify_server_runtime_attestation_bytes(
                runtime_lock_raw, raw
            )
        except (TypeError, ValueError) as error:
            raise OperatorError("runtime receipt failed production verification") from error
        if (
            not verified.is_server_capture
            or verified.run_id != deployment["run_id"]
            or verified.role_id != role_id
            or verified.capture_id != campaign_row["capture_id"]
            or verified.capture_sequence != campaign_row["capture_sequence"]
        ):
            raise OperatorError("runtime role receipt identity differs")
        if role_id in ROLE_SLOTS:
            if role_id in roles:
                raise OperatorError("runtime role receipt identity differs")
            roles[role_id] = (raw, value)
    if set(roles) != set(ROLE_SLOTS):
        raise OperatorError("runtime run lacks reference/compatibility receipts")
    _revalidate_exact_state(
        runtime_operator,
        repo=repo,
        state_root=state_root,
        expected=state_authority,
    )
    _bounded_runtime_receipt_paths(receipt_dir, set(expected_receipts))
    _reject_runtime_failure_authority(runtime_run_dir)
    return deployment_raw, roles


def _tar_bytes(path: Path, files: Mapping[str, bytes]) -> bytes:
    if path.exists() or path.is_symlink():
        raise OperatorError("input archive target already exists")
    try:
        with path.open("xb", buffering=0) as output:
            with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
                for name in sorted(files):
                    raw = files[name]
                    info = tarfile.TarInfo(name)
                    info.size = len(raw)
                    info.mode = 0o600
                    info.uid = 0
                    info.gid = 0
                    info.uname = ""
                    info.gname = ""
                    info.mtime = 0
                    archive.addfile(info, io.BytesIO(raw))
            output.flush()
            os.fsync(output.fileno())
    except (OSError, tarfile.TarError) as error:
        raise OperatorError("cannot create deterministic input archive") from error
    return _regular_bytes(path, name="input archive", maximum=MAX_ARCHIVE_BYTES)


def _source_files(
    source_records: Mapping[str, Mapping[str, Any]], tls_server: Any
) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for virtual in tls_server.SOURCE_PATHS:
        relative = virtual.removeprefix("source/")
        if relative == virtual:
            raise OperatorError("controlled source virtual path differs")
        repository_relative = f"src/{relative}"
        record = source_records.get(repository_relative)
        if type(record) is not dict or type(record.get("raw")) is not bytes:
            raise OperatorError("TLS input source is absent from the HEAD snapshot")
        files[virtual] = record["raw"]
    return files


def _input_bundle(
    path: Path,
    *,
    source_records: Mapping[str, Mapping[str, Any]],
    role_id: str,
    run_id: str,
    commit: str,
    collector_sha256: str,
    runtime_lock_raw: bytes,
    runtime_receipt_raw: bytes,
    deployment_raw: bytes,
    tls_server: Any,
    toy_assets: Any,
    tls_module: Any,
) -> tuple[bytes, dict[str, str]]:
    generated = toy_assets.original_two_corridor_asset_bytes()
    files = _source_files(source_records, tls_server)
    for name in (
        "original_two_corridor.nod.xml",
        "original_two_corridor.edg.xml",
        "original_two_corridor.con.xml",
        "original_two_corridor.tll.xml",
    ):
        files[f"network/{name}"] = generated[name]
    files["network/empty.rou.xml"] = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n<routes/>\n'
    )
    files["runtime/deployment_manifest.json"] = deployment_raw
    files["runtime/runtime_attestation.json"] = runtime_receipt_raw
    files["runtime/runtime_lock.json"] = runtime_lock_raw
    if set(files) != set(tls_server.INPUT_PAYLOAD_PATHS):
        raise OperatorError("input payload member universe differs")
    manifest = {
        "collector_source_sha256": collector_sha256,
        "domain_scope": tls_server.DOMAIN_SCOPE,
        "file_records": [
            {"byte_count": len(files[name]), "path": name, "sha256": _sha256(files[name])}
            for name in sorted(files)
        ],
        "launch_contract_sha256": tls_module.FROZEN_LAUNCH_CONTRACT_SHA256,
        "role_id": role_id,
        "run_id": run_id,
        "runtime_attestation_sha256": _sha256(runtime_receipt_raw),
        "runtime_deployment_manifest_sha256": _sha256(deployment_raw),
        "runtime_lock_sha256": _sha256(runtime_lock_raw),
        "schema_version": tls_server.INPUT_SCHEMA_VERSION,
        "source_commit": commit,
    }
    manifest["manifest_payload_sha256"] = _sha256(_canonical_json(manifest))
    files["input_manifest.json"] = _canonical_json(manifest)
    raw = _tar_bytes(path, files)
    source_digests = {name: _sha256(files[name]) for name in tls_server.SOURCE_PATHS}
    return raw, source_digests


def _revalidate_controls(
    runtime_operator: Any,
    *,
    repo: Path,
    state_root: Path,
    state_authority: dict[str, Any],
    policy: dict[str, Any],
    git_executable: Path,
    commit: str,
    source_records: Mapping[str, Mapping[str, Any]],
    runtime_run_dir: Path | None = None,
    expected_runtime_run_snapshot: tuple[int, ...] | None = None,
) -> None:
    if (runtime_run_dir is None) != (expected_runtime_run_snapshot is None):
        raise OperatorError("runtime failure-authority binding is incomplete")
    if runtime_run_dir is not None:
        _reject_runtime_failure_authority(
            runtime_run_dir,
            expected_runtime_run_snapshot=expected_runtime_run_snapshot,
        )
    _revalidate_exact_state(
        runtime_operator,
        repo=repo,
        state_root=state_root,
        expected=state_authority,
    )
    runtime_operator._revalidate_all_policy_snapshots(repo, policy)
    _revalidate_repository_snapshot(
        repo, git_executable, commit, source_records
    )
    _revalidate_exact_state(
        runtime_operator,
        repo=repo,
        state_root=state_root,
        expected=state_authority,
    )
    if runtime_run_dir is not None:
        _reject_runtime_failure_authority(
            runtime_run_dir,
            expected_runtime_run_snapshot=expected_runtime_run_snapshot,
        )


def _run_ssh_guarded(
    runtime_operator: Any,
    *,
    repo: Path,
    state_root: Path,
    state_authority: dict[str, Any],
    policy: dict[str, Any],
    effective_policy: dict[str, Any],
    slot_id: str,
    remote_command: str,
    git_executable: Path,
    commit: str,
    source_records: Mapping[str, Mapping[str, Any]],
    runtime_run_dir: Path | None = None,
    expected_runtime_run_snapshot: tuple[int, ...] | None = None,
) -> tuple[bytes, dict[str, Any]]:
    controls = {
        "runtime_operator": runtime_operator,
        "repo": repo,
        "state_root": state_root,
        "state_authority": state_authority,
        "policy": policy,
        "git_executable": git_executable,
        "commit": commit,
        "source_records": source_records,
        "runtime_run_dir": runtime_run_dir,
        "expected_runtime_run_snapshot": expected_runtime_run_snapshot,
    }
    _revalidate_controls(**controls)
    try:
        return runtime_operator._run_ssh_text(
            repo, policy, slot_id, remote_command, effective_policy
        )
    finally:
        _revalidate_controls(**controls)


def _scp(
    runtime_operator: Any,
    *,
    repo: Path,
    state_root: Path,
    state_authority: dict[str, Any],
    policy: dict[str, Any],
    git_executable: Path,
    commit: str,
    source_records: Mapping[str, Mapping[str, Any]],
    slot_id: str,
    runtime_run_dir: Path | None = None,
    expected_runtime_run_snapshot: tuple[int, ...] | None = None,
    sources: Sequence[Path] | None = None,
    remote_destination: str | None = None,
    remote_source: str | None = None,
    local_destination: Path | None = None,
) -> dict[str, Any]:
    upload = sources is not None
    if upload == (remote_source is not None):
        raise OperatorError("SCP direction is ambiguous")
    alias = policy["slots"][slot_id]["alias"]
    session_id = runtime_operator._new_session_id()
    controls = {
        "runtime_operator": runtime_operator,
        "repo": repo,
        "state_root": state_root,
        "state_authority": state_authority,
        "policy": policy,
        "git_executable": git_executable,
        "commit": commit,
        "source_records": source_records,
        "runtime_run_dir": runtime_run_dir,
        "expected_runtime_run_snapshot": expected_runtime_run_snapshot,
    }
    _revalidate_controls(**controls)
    if upload:
        if remote_destination is None or not sources:
            raise OperatorError("SCP upload arguments are incomplete")
        command = [
            *runtime_operator._ssh_base(policy, slot_id, scp=True, verbose=True),
            *(str(path) for path in sources),
            f"{alias}:{remote_destination}",
        ]
    else:
        if remote_source is None or local_destination is None:
            raise OperatorError("SCP download arguments are incomplete")
        if local_destination.exists() or local_destination.is_symlink():
            raise OperatorError("SCP download target already exists")
        command = [
            *runtime_operator._ssh_base(policy, slot_id, scp=True, verbose=True),
            f"{alias}:{remote_source}",
            str(local_destination),
        ]
    try:
        result = runtime_operator._run_bounded_process(
            command,
            environment=runtime_operator._client_environment(),
            timeout_seconds=240,
            stdout_limit=0,
            stderr_limit=MAX_STDERR_BYTES,
        )
    except BaseException as error:
        raise OperatorError("SCP bounded process failed") from error
    finally:
        _revalidate_controls(**controls)
    if (
        type(getattr(result, "returncode", None)) is not int
        or type(getattr(result, "stdout", None)) is not bytes
        or type(getattr(result, "stderr", None)) is not bytes
        or result.returncode != 0
        or result.stdout != b""
        or len(result.stderr) > MAX_STDERR_BYTES
        or bool(getattr(result, "stdout_overbound", False))
        or bool(getattr(result, "stderr_overbound", False))
        or bool(getattr(result, "timed_out", False))
    ):
        raise OperatorError("SCP operation did not complete")
    return runtime_operator._session_record(
        result.stderr,
        runtime_operator._validate_ssh_policy_once(repo, policy, slot_id),
        session_id,
    )


def _run_ssh_capture_guarded(
    runtime_operator: Any,
    *,
    repo: Path,
    state_root: Path,
    state_authority: dict[str, Any],
    policy: dict[str, Any],
    effective_policy: dict[str, Any],
    slot_id: str,
    remote_command: str,
    git_executable: Path,
    commit: str,
    source_records: Mapping[str, Mapping[str, Any]],
    runtime_run_dir: Path | None = None,
    expected_runtime_run_snapshot: tuple[int, ...] | None = None,
) -> tuple[
    bytes | None,
    bytes | None,
    int | None,
    dict[str, Any] | None,
    list[tuple[str, Exception]],
]:
    controls = {
        "runtime_operator": runtime_operator,
        "repo": repo,
        "state_root": state_root,
        "state_authority": state_authority,
        "policy": policy,
        "git_executable": git_executable,
        "commit": commit,
        "source_records": source_records,
        "runtime_run_dir": runtime_run_dir,
        "expected_runtime_run_snapshot": expected_runtime_run_snapshot,
    }
    errors: list[tuple[str, Exception]] = []
    try:
        _revalidate_controls(**controls)
    except Exception as error:
        errors.append(("execute_ssh_start_revalidation", error))
        return None, None, None, None, errors
    session_id = runtime_operator._new_session_id()
    alias = policy["slots"][slot_id]["alias"]
    result: Any = None
    stdout: bytes | None = None
    stderr: bytes | None = None
    return_code: int | None = None
    stdout_overbound = False
    stderr_overbound = False
    timed_out = False
    try:
        result = runtime_operator._run_bounded_process(
            [
                *runtime_operator._ssh_base(policy, slot_id, verbose=True),
                alias,
                remote_command,
            ],
            environment=runtime_operator._client_environment(),
            timeout_seconds=120,
            stdout_limit=MAX_STDOUT_BYTES,
            stderr_limit=MAX_STDERR_BYTES,
        )
    except Exception as error:
        raw_stdout = getattr(error, "stdout", None)
        raw_stderr = getattr(error, "stderr", None)
        stdout = (
            raw_stdout[:MAX_STDOUT_BYTES]
            if type(raw_stdout) is bytes
            else None
        )
        stderr = (
            raw_stderr[:MAX_STDERR_BYTES]
            if type(raw_stderr) is bytes
            else None
        )
        observed_return_code = getattr(error, "return_code", None)
        return_code = (
            observed_return_code
            if type(observed_return_code) is int
            else None
        )
        stdout_overbound = bool(getattr(error, "stdout_overbound", False)) or (
            type(raw_stdout) is bytes and len(raw_stdout) > MAX_STDOUT_BYTES
        )
        stderr_overbound = bool(getattr(error, "stderr_overbound", False)) or (
            type(raw_stderr) is bytes and len(raw_stderr) > MAX_STDERR_BYTES
        )
        timed_out = bool(getattr(error, "timed_out", False)) or isinstance(
            error, subprocess.TimeoutExpired
        )
        errors.append(
            ("execute_ssh_timeout" if timed_out else "execute_ssh_process", error)
        )
    try:
        _revalidate_controls(**controls)
    except Exception as error:
        errors.append(("execute_ssh_end_revalidation", error))
    if result is not None:
        raw_stdout = getattr(result, "stdout", None)
        raw_stderr = getattr(result, "stderr", None)
        observed_return_code = getattr(result, "returncode", None)
        if (
            type(raw_stdout) is not bytes
            or type(raw_stderr) is not bytes
            or type(observed_return_code) is not int
        ):
            errors.append(
                (
                    "execute_ssh_process",
                    OperatorError("bounded SSH process result is malformed"),
                )
            )
        stdout = (
            raw_stdout[:MAX_STDOUT_BYTES]
            if type(raw_stdout) is bytes
            else None
        )
        stderr = (
            raw_stderr[:MAX_STDERR_BYTES]
            if type(raw_stderr) is bytes
            else None
        )
        return_code = (
            observed_return_code
            if type(observed_return_code) is int
            else None
        )
        stdout_overbound = bool(
            getattr(result, "stdout_overbound", False)
        ) or (type(raw_stdout) is bytes and len(raw_stdout) > MAX_STDOUT_BYTES)
        stderr_overbound = bool(
            getattr(result, "stderr_overbound", False)
        ) or (type(raw_stderr) is bytes and len(raw_stderr) > MAX_STDERR_BYTES)
        timed_out = bool(getattr(result, "timed_out", False))
        if timed_out:
            errors.append(
                (
                    "execute_ssh_timeout",
                    OperatorError("SSH collector process timed out"),
                )
            )
    if stdout_overbound:
        errors.append(
            (
                "execute_ssh_stdout",
                OperatorError("SSH collector stdout exceeds the forensic bound"),
            )
        )
    if stderr_overbound:
        errors.append(
            (
                "execute_ssh_stderr",
                OperatorError("SSH transport stderr exceeds the forensic bound"),
            )
        )
    if (
        return_code is not None
        and return_code != 0
        and not timed_out
        and not stdout_overbound
        and not stderr_overbound
    ):
        errors.append(
            (
                "execute_ssh_return_code",
                OperatorError("SSH operation returned nonzero"),
            )
        )
    session: dict[str, Any] | None = None
    if (
        return_code == 0
        and stdout is not None
        and stderr is not None
        and not stdout_overbound
        and not stderr_overbound
        and not timed_out
        and not errors
    ):
        try:
            session = runtime_operator._session_record(
                stderr, effective_policy, session_id
            )
        except Exception as error:
            errors.append(("execute_ssh_session", error))
    return stdout, stderr, return_code, session, errors


def _remote_role(
    runtime_operator: Any,
    *,
    repo: Path,
    state_root: Path,
    state_authority: dict[str, Any],
    policy: dict[str, Any],
    effective_policy: dict[str, Any],
    run_id: str,
    commit: str,
    role_id: str,
    input_path: Path,
    input_raw: bytes,
    collector_path: Path,
    collector_raw: bytes,
    runtime_receipt: Mapping[str, Any],
    runtime_receipt_raw: bytes,
    local_evidence: Path,
    failure_dir: Path,
    git_executable: Path,
    source_records: Mapping[str, Mapping[str, Any]],
    runtime_run_dir: Path | None = None,
    expected_runtime_run_snapshot: tuple[int, ...] | None = None,
) -> list[dict[str, Any]]:
    slot_id = ROLE_SLOTS[role_id]
    remote_relative = f"{REMOTE_BASE}/{run_id}/{role_id}"
    root = f"$HOME/{remote_relative}"
    environment = runtime_receipt.get("environment")
    if type(environment) is not dict:
        raise OperatorError("runtime environment is absent")
    python_path = _component_path(runtime_receipt, "PYTHON")
    sumo_path = _component_path(runtime_receipt, "SUMO")
    netconvert_path = _component_path(runtime_receipt, "NETCONVERT")
    environment_values = {
        "HOME": "$HOME",
        "LC_ALL": "C",
        "PATH": environment.get("path_raw"),
        "PYTHONPATH": environment.get("pythonpath_raw"),
        "SUMO_HOME": environment.get("sumo_home_raw"),
    }
    if any(type(value) is not str or not value for value in environment_values.values()):
        raise OperatorError("runtime environment values are incomplete")
    env_command = ["env", "-i"]
    for name, value in environment_values.items():
        rendered = value if name == "HOME" else shlex.quote(value)
        env_command.append(f"{name}={rendered}")
    output_name = "tls_sv01_evidence.tar"
    stderr_name = "tls_sv01_collector.stderr"
    rc_name = "tls_sv01_collector.rc"
    presence_name = "tls_sv01_output_presence.txt"
    command = " ".join(env_command) + " " + " ".join(
        shlex.quote(value)
        for value in (
            python_path,
            "-B",
            "-S",
            collector_path.name,
            "--input-bundle",
            input_path.name,
            "--output",
            output_name,
            "--role-id",
            role_id,
            "--run-id",
            run_id,
            "--source-commit",
            commit,
            "--expected-input-bundle-sha256",
            _sha256(input_raw),
            "--expected-collector-sha256",
            _sha256(collector_raw),
            "--expected-runtime-receipt-sha256",
            _sha256(runtime_receipt_raw),
            "--sumo",
            sumo_path,
            "--netconvert",
            netconvert_path,
            "--python",
            python_path,
            "--timeout-seconds",
            "90",
        )
    )
    remote_command = (
        f"set -eu; cd \"{root}\"; STDERR={shlex.quote(stderr_name)}; "
        f"RCFILE={shlex.quote(rc_name)}; PRESENCEFILE={shlex.quote(presence_name)}; "
        f"OUTPUT={shlex.quote(output_name)}; set +e; {command} 2>\"$STDERR\"; "
        "rc=$?; set -e; RCTMP=\"$RCFILE.tmp.$$\"; "
        "PRESENCETMP=\"$PRESENCEFILE.tmp.$$\"; "
        "printf '%s\\n' \"$rc\" >\"$RCTMP\"; "
        "if [ -f \"$OUTPUT\" ]; then printf '1\\n' >\"$PRESENCETMP\"; "
        "else printf '0\\n' >\"$PRESENCETMP\"; fi; "
        "/bin/mv -f -- \"$RCTMP\" \"$RCFILE\"; "
        "/bin/mv -f -- \"$PRESENCETMP\" \"$PRESENCEFILE\"; exit 0"
    )
    controls = {
        "runtime_operator": runtime_operator,
        "repo": repo,
        "state_root": state_root,
        "state_authority": state_authority,
        "policy": policy,
        "git_executable": git_executable,
        "commit": commit,
        "source_records": source_records,
        "runtime_run_dir": runtime_run_dir,
        "expected_runtime_run_snapshot": expected_runtime_run_snapshot,
    }
    sessions: list[dict[str, Any]] = []
    operation_errors: list[dict[str, str]] = []
    transfer_errors: list[dict[str, str]] = []
    preparation_failed = False

    def error_record(stage: str, error: Exception) -> dict[str, str]:
        message = str(error)
        if len(message) > 1000:
            message = message[:1000]
        return {
            "error_type": type(error).__name__,
            "message": message,
            "stage": stage,
        }

    def revalidate_forensics(stage: str) -> bool:
        try:
            _revalidate_controls(**controls)
        except Exception as error:
            operation_errors.append(error_record(stage, error))
            return False
        return True

    bootstrap = (
        "set -eu; umask 077; "
        f"BASE=\"$HOME/{REMOTE_BASE}\"; RUN=\"$BASE/{run_id}\"; ROOT=\"{root}\"; "
        "/bin/mkdir -p -- \"$BASE\"; "
        "if [ ! -d \"$RUN\" ]; then /bin/mkdir -- \"$RUN\"; fi; "
        "/bin/mkdir -- \"$ROOT\""
    )
    try:
        _stdout, bootstrap_session = _run_ssh_guarded(
            runtime_operator,
            repo=repo,
            state_root=state_root,
            state_authority=state_authority,
            policy=policy,
            effective_policy=effective_policy,
            slot_id=slot_id,
            remote_command=bootstrap,
            git_executable=git_executable,
            commit=commit,
            source_records=source_records,
            runtime_run_dir=runtime_run_dir,
            expected_runtime_run_snapshot=expected_runtime_run_snapshot,
        )
        sessions.append(bootstrap_session)
    except Exception as error:
        revalidate_forensics("bootstrap_error_revalidation")
        operation_errors.append(error_record("bootstrap", error))
        preparation_failed = True
    if not preparation_failed:
        try:
            upload_session = _scp(
                runtime_operator,
                repo=repo,
                state_root=state_root,
                state_authority=state_authority,
                policy=policy,
                git_executable=git_executable,
                commit=commit,
                source_records=source_records,
                runtime_run_dir=runtime_run_dir,
                expected_runtime_run_snapshot=expected_runtime_run_snapshot,
                slot_id=slot_id,
                sources=(input_path, collector_path),
                remote_destination=f"{remote_relative}/",
            )
            sessions.append(upload_session)
        except Exception as error:
            revalidate_forensics("upload_error_revalidation")
            transfer_errors.append(error_record("upload", error))
            preparation_failed = True

    stdout: bytes | None = None
    execute_ssh_stderr: bytes | None = None
    execute_ssh_return_code: int | None = None
    execute_session: dict[str, Any] | None = None
    if not preparation_failed:
        try:
            (
                stdout,
                execute_ssh_stderr,
                execute_ssh_return_code,
                execute_session,
                execute_errors,
            ) = _run_ssh_capture_guarded(
                runtime_operator,
                repo=repo,
                state_root=state_root,
                state_authority=state_authority,
                policy=policy,
                effective_policy=effective_policy,
                slot_id=slot_id,
                remote_command=remote_command,
                git_executable=git_executable,
                commit=commit,
                source_records=source_records,
                runtime_run_dir=runtime_run_dir,
                expected_runtime_run_snapshot=expected_runtime_run_snapshot,
            )
            if execute_session is not None:
                sessions.append(execute_session)
            for stage, error in execute_errors:
                operation_errors.append(error_record(stage, error))
        except Exception as error:
            revalidate_forensics("execute_error_revalidation")
            operation_errors.append(error_record("execute", error))

    stage_prefix = local_evidence.with_name(f".{role_id}.tls-sv01")
    stage_paths = {
        "collector_return_code": stage_prefix.with_suffix(".collector.rc.download"),
        "output_presence": stage_prefix.with_suffix(".output-presence.download"),
        "collector_stderr": stage_prefix.with_suffix(".collector.stderr.download"),
        "evidence": stage_prefix.with_suffix(".evidence.download"),
    }
    remote_names = {
        "collector_return_code": rc_name,
        "output_presence": presence_name,
        "collector_stderr": stderr_name,
        "evidence": output_name,
    }
    for artifact in (
        "collector_return_code",
        "output_presence",
        "collector_stderr",
        "evidence",
    ):
        try:
            session = _scp(
                runtime_operator,
                repo=repo,
                state_root=state_root,
                state_authority=state_authority,
                policy=policy,
                git_executable=git_executable,
                commit=commit,
                source_records=source_records,
                runtime_run_dir=runtime_run_dir,
                expected_runtime_run_snapshot=expected_runtime_run_snapshot,
                slot_id=slot_id,
                remote_source=f"{remote_relative}/{remote_names[artifact]}",
                local_destination=stage_paths[artifact],
            )
            sessions.append(session)
        except Exception as error:
            revalidate_forensics(f"{artifact}_transfer_error_revalidation")
            transfer_errors.append(error_record(artifact, error))

    artifact_errors: list[dict[str, str]] = []
    artifact_limits = {
        "collector_return_code": 16,
        "output_presence": 16,
        "collector_stderr": MAX_STDERR_BYTES,
        "evidence": MAX_ARCHIVE_BYTES,
    }
    execute_ssh_return_code_raw = (
        f"{execute_ssh_return_code}\n".encode("ascii")
        if execute_ssh_return_code is not None
        else None
    )
    artifact_raw: dict[str, bytes | None] = {
        "collector_stdout": stdout,
        "execute_ssh_return_code": execute_ssh_return_code_raw,
        "execute_ssh_stderr": execute_ssh_stderr,
    }
    for artifact, path in stage_paths.items():
        try:
            path.lstat()
        except FileNotFoundError:
            artifact_raw[artifact] = None
            continue
        except OSError as error:
            artifact_raw[artifact] = None
            artifact_errors.append(error_record(artifact, error))
            continue
        try:
            artifact_raw[artifact] = _durable_existing_bytes(
                path,
                name=f"retrieved TLS-SV01 {artifact}",
                maximum=artifact_limits[artifact],
                allow_empty=True,
            )
        except Exception as error:
            revalidate_forensics(f"{artifact}_read_error_revalidation")
            artifact_raw[artifact] = None
            artifact_errors.append(error_record(artifact, error))

    revalidate_forensics("pre_result_decision_revalidation")

    summary: dict[str, Any] | None = None
    summary_error: str | None = None
    if stdout is None:
        summary_error = "collector_stdout_unavailable"
    else:
        try:
            candidate = json.loads(stdout.decode("utf-8", errors="strict"))
        except (UnicodeDecodeError, RecursionError, ValueError):
            summary_error = "collector_summary_not_json"
        else:
            try:
                canonical_candidate = _canonical_json(candidate)
            except (OverflowError, RecursionError, TypeError, ValueError):
                summary_error = "collector_summary_noncanonical_or_invalid"
            else:
                if (
                    type(candidate) is not dict
                    or set(candidate)
                    != {"byte_count", "output_name", "sha256", "status"}
                    or canonical_candidate != stdout
                    or candidate.get("status")
                    not in {"PASS_EVIDENCE_WRITTEN", "FAIL_EVIDENCE_WRITTEN"}
                    or candidate.get("output_name") != output_name
                    or type(candidate.get("byte_count")) is not int
                    or type(candidate.get("byte_count")) is bool
                    or not 1 <= candidate["byte_count"] <= MAX_ARCHIVE_BYTES
                    or type(candidate.get("sha256")) is not str
                    or _SHA.fullmatch(candidate["sha256"]) is None
                ):
                    summary_error = "collector_summary_noncanonical_or_invalid"
                else:
                    summary = candidate

    rc_raw = artifact_raw["collector_return_code"]
    presence_raw = artifact_raw["output_presence"]
    stderr_raw = artifact_raw["collector_stderr"]
    evidence_raw = artifact_raw["evidence"]
    issues: list[str] = []
    if operation_errors:
        issues.append("remote_operation_failed")
    if transfer_errors:
        issues.append("artifact_transfer_failed")
    if artifact_errors:
        issues.append("artifact_read_failed")
    if summary_error is not None:
        issues.append(summary_error)
    if execute_ssh_return_code != 0:
        issues.append("execute_ssh_return_code_invalid")
    if execute_ssh_stderr is None:
        issues.append("execute_ssh_stderr_unavailable")
    if execute_session is None:
        issues.append("execute_ssh_session_unavailable")
    if rc_raw not in {b"0\n", b"2\n"}:
        issues.append("collector_return_code_invalid")
    if presence_raw not in {b"0\n", b"1\n"}:
        issues.append("output_presence_invalid")
    if stderr_raw is None:
        issues.append("collector_stderr_unavailable")
    if evidence_raw is None:
        issues.append("collector_output_unavailable")
    if summary is not None and rc_raw in {b"0\n", b"2\n"}:
        expected_status = (
            "PASS_EVIDENCE_WRITTEN" if rc_raw == b"0\n" else "FAIL_EVIDENCE_WRITTEN"
        )
        if summary["status"] != expected_status:
            issues.append("collector_return_code_summary_mismatch")
    if presence_raw != b"1\n":
        issues.append("collector_output_not_present")
    if summary is not None and evidence_raw is not None:
        if (
            len(evidence_raw) != summary["byte_count"]
            or _sha256(evidence_raw) != summary["sha256"]
        ):
            issues.append("collector_output_summary_mismatch")
    if rc_raw == b"0\n" and stderr_raw != b"":
        issues.append("successful_collector_stderr_nonempty")

    def persist_failure(reason: str) -> bool:
        failure_names = {
            "collector_stdout": f"{role_id}.collector.stdout",
            "collector_stderr": f"{role_id}.collector.stderr",
            "collector_return_code": f"{role_id}.collector.rc",
            "execute_ssh_return_code": f"{role_id}.execute_ssh.rc",
            "execute_ssh_stderr": f"{role_id}.execute_ssh.stderr",
            "output_presence": f"{role_id}.collector.output_presence",
            "evidence": f"{role_id}.tls_sv01_evidence.tar",
        }
        persistence_errors: list[dict[str, str]] = []
        if not revalidate_forensics("failure_persistence_start_revalidation"):
            if "failure_persistence_revalidation_failed" not in issues:
                issues.append("failure_persistence_revalidation_failed")
        artifacts: dict[str, dict[str, Any]] = {}
        for artifact in (
            "collector_stdout",
            "collector_stderr",
            "collector_return_code",
            "execute_ssh_return_code",
            "execute_ssh_stderr",
            "output_presence",
            "evidence",
        ):
            raw = artifact_raw[artifact]
            if raw is None:
                artifacts[artifact] = {
                    "available": False,
                    "byte_count": None,
                    "file": None,
                    "persisted": False,
                    "sha256": None,
                }
                continue
            target = failure_dir / failure_names[artifact]
            artifacts[artifact] = {
                "available": True,
                "byte_count": len(raw),
                "file": None,
                "persisted": False,
                "sha256": _sha256(raw),
            }
            forensic_bound = {
                "collector_stdout": MAX_STDOUT_BYTES,
                "execute_ssh_stderr": MAX_STDERR_BYTES,
            }.get(artifact)
            if forensic_bound is not None and len(raw) > forensic_bound:
                persistence_errors.append(
                    error_record(
                        artifact,
                        OperatorError(
                            "raw SSH stream exceeds the durable forensic bound"
                        ),
                    )
                )
                continue
            try:
                _write_durable(target, raw)
            except Exception as error:
                persistence_errors.append(error_record(artifact, error))
                continue
            artifacts[artifact]["file"] = target.name
            artifacts[artifact]["persisted"] = True
        if not revalidate_forensics("failure_persistence_end_revalidation"):
            if "failure_persistence_revalidation_failed" not in issues:
                issues.append("failure_persistence_revalidation_failed")
        collector_return_code = (
            0 if rc_raw == b"0\n" else 2 if rc_raw == b"2\n" else None
        )
        collector_output_presence = (
            0 if presence_raw == b"0\n" else 1 if presence_raw == b"1\n" else None
        )
        collector_failure_fully_persisted = (
            reason == "collector_reported_failure"
            and not operation_errors
            and not persistence_errors
            and artifacts["evidence"]["persisted"] is True
        )
        if collector_failure_fully_persisted:
            failure_status = "FAIL_EVIDENCE_PERSISTED"
            effective_reason = reason
        elif persistence_errors:
            failure_status = "PARTIAL_FAILURE_DIAGNOSTICS_PERSISTED"
            effective_reason = "failure_artifact_persistence_incomplete"
        else:
            failure_status = "FAILURE_DIAGNOSTICS_PERSISTED"
            effective_reason = reason
        failure_record = {
            "artifact_errors": artifact_errors,
            "artifacts": artifacts,
            "collector_output_presence": collector_output_presence,
            "collector_return_code": collector_return_code,
            "collector_stderr_byte_count": (
                len(stderr_raw) if stderr_raw is not None else None
            ),
            "collector_stderr_sha256": (
                _sha256(stderr_raw) if stderr_raw is not None else None
            ),
            "evidence_byte_count": (
                len(evidence_raw) if evidence_raw is not None else None
            ),
            "evidence_sha256": (
                _sha256(evidence_raw) if evidence_raw is not None else None
            ),
            "execute_ssh_return_code": execute_ssh_return_code,
            "execute_ssh_stderr_byte_count": (
                len(execute_ssh_stderr) if execute_ssh_stderr is not None else None
            ),
            "execute_ssh_stderr_sha256": (
                _sha256(execute_ssh_stderr)
                if execute_ssh_stderr is not None
                else None
            ),
            "issues": issues,
            "operation_errors": operation_errors,
            "persistence_errors": persistence_errors,
            "reason": effective_reason,
            "role_id": role_id,
            "run_id": run_id,
            "sessions": sessions,
            "status": failure_status,
            "summary": summary,
            "summary_error": summary_error,
            "transfer_errors": transfer_errors,
        }
        _write_durable(
            failure_dir / f"{role_id}.failure.json",
            _canonical_json(failure_record),
        )
        return collector_failure_fully_persisted

    valid_failure = (
        not issues
        and rc_raw == b"2\n"
        and summary is not None
        and summary["status"] == "FAIL_EVIDENCE_WRITTEN"
    )
    if valid_failure:
        if persist_failure("collector_reported_failure"):
            raise OperatorError("remote TLS-SV01 collector wrote failure evidence")
        raise OperatorError("remote TLS-SV01 failure diagnostics are incomplete")
    valid_success = (
        not issues
        and rc_raw == b"0\n"
        and presence_raw == b"1\n"
        and stderr_raw == b""
        and evidence_raw is not None
        and summary is not None
        and summary["status"] == "PASS_EVIDENCE_WRITTEN"
    )
    if not valid_success:
        reason = issues[0] if issues else "collector_result_invalid"
        persist_failure(reason)
        raise OperatorError(f"remote TLS-SV01 collector result rejected: {reason}")
    if not revalidate_forensics("success_copy_start_revalidation"):
        issues.append("success_copy_revalidation_failed")
        persist_failure("success_copy_revalidation_failed")
        raise OperatorError("remote TLS-SV01 success copy revalidation failed")
    try:
        _write_durable(local_evidence, evidence_raw)
    except Exception as error:
        operation_errors.append(error_record("success_copy", error))
        issues.append("success_copy_failed")
        persist_failure("success_copy_failed")
        raise OperatorError("remote TLS-SV01 success evidence copy failed") from error
    if not revalidate_forensics("success_copy_end_revalidation"):
        issues.append("success_copy_revalidation_failed")
        persist_failure("success_copy_revalidation_failed")
        raise OperatorError("remote TLS-SV01 success copy revalidation failed")
    return sessions


def _write_durable(path: Path, raw: bytes) -> None:
    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor: int | None = None
    try:
        descriptor = os.open(path, flags, 0o600)
        created = os.fstat(descriptor)
        if not stat.S_ISREG(created.st_mode) or _is_reparse_stat(created):
            raise OperatorError(f"durable target {path.name} is not regular")
        offset = 0
        while offset < len(raw):
            written = os.write(descriptor, raw[offset:])
            if written < 1:
                raise OperatorError(f"durable write stalled for {path.name}")
            offset += written
        os.fsync(descriptor)
        os.lseek(descriptor, 0, os.SEEK_SET)
        chunks: list[bytes] = []
        remaining = len(raw)
        while remaining:
            chunk = os.read(descriptor, min(remaining, 65536))
            if not chunk:
                raise OperatorError(f"durable readback truncated for {path.name}")
            chunks.append(chunk)
            remaining -= len(chunk)
        if os.read(descriptor, 1):
            raise OperatorError(f"durable readback grew for {path.name}")
        synced = os.fstat(descriptor)
        if (
            _stat_identity(created)[:3] != _stat_identity(synced)[:3]
            or synced.st_size != len(raw)
            or b"".join(chunks) != raw
        ):
            raise OperatorError(f"durable readback differs for {path.name}")
    except OSError as error:
        raise OperatorError(f"cannot durably write {path.name}") from error
    finally:
        if descriptor is not None:
            os.close(descriptor)
    try:
        _fsync_parent(path)
        final = path.lstat()
    except OSError as error:
        raise OperatorError(f"cannot durably bind {path.name}") from error
    if (
        stat.S_ISLNK(final.st_mode)
        or _is_reparse_stat(final)
        or not stat.S_ISREG(final.st_mode)
        or _stat_identity(final)[:4] != _stat_identity(synced)[:4]
    ):
        raise OperatorError(f"durable path identity differs for {path.name}")


def _fsync_parent(path: Path) -> None:
    if os.name == "nt":
        return
    descriptor = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _durable_existing_bytes(
    path: Path,
    *,
    name: str,
    maximum: int,
    allow_empty: bool = False,
) -> bytes:
    flags = os.O_RDWR
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor: int | None = None
    try:
        descriptor = os.open(path, flags)
        before = os.fstat(descriptor)
        minimum = 0 if allow_empty else 1
        if (
            not stat.S_ISREG(before.st_mode)
            or _is_reparse_stat(before)
            or not minimum <= before.st_size <= maximum
        ):
            raise OperatorError(f"{name} is not a bounded regular file")
        chunks: list[bytes] = []
        remaining = before.st_size
        while remaining:
            chunk = os.read(descriptor, min(remaining, 65536))
            if not chunk:
                raise OperatorError(f"{name} readback was truncated")
            chunks.append(chunk)
            remaining -= len(chunk)
        if os.read(descriptor, 1):
            raise OperatorError(f"{name} grew during readback")
        os.fsync(descriptor)
        after = os.fstat(descriptor)
        raw = b"".join(chunks)
        if _stat_identity(before) != _stat_identity(after) or len(raw) > maximum:
            raise OperatorError(f"{name} changed during durable readback")
    except OSError as error:
        raise OperatorError(f"cannot durably sync {name}") from error
    finally:
        if descriptor is not None:
            os.close(descriptor)
    try:
        _fsync_parent(path)
        final = path.lstat()
    except OSError as error:
        raise OperatorError(f"cannot durably bind {name}") from error
    if (
        stat.S_ISLNK(final.st_mode)
        or _is_reparse_stat(final)
        or not stat.S_ISREG(final.st_mode)
        or _stat_identity(final)[:4] != _stat_identity(after)[:4]
    ):
        raise OperatorError(f"durable path identity differs for {name}")
    return raw


def _accept_tls_sv01_role_evidence(
    *,
    controls: Mapping[str, Any],
    role_id: str,
    run_id: str,
    attempt_path: Path,
    final_path: Path,
    failure_dir: Path,
    verified_input: Any,
    tls_server: Any,
    sessions: Sequence[Mapping[str, Any]],
) -> Any:
    """Verify and promote one role archive with durable local-failure evidence."""

    stage = "post_remote_control_revalidation"
    evidence_raw: bytes | None = None
    final_write_completed = False
    verified: Any = None
    try:
        _revalidate_controls(**controls)
        stage = "attempt_evidence_read"
        evidence_raw = _regular_bytes(
            attempt_path,
            name="TLS-SV01 role evidence",
            maximum=MAX_ARCHIVE_BYTES,
        )
        stage = "production_evidence_verification"
        verified = tls_server.verify_tls_sv01_role_evidence_bytes(
            evidence_raw,
            verified_input,
        )
        stage = "post_verify_control_revalidation"
        _revalidate_controls(**controls)
        stage = "final_evidence_persistence"
        _write_durable(final_path, evidence_raw)
        final_write_completed = True
        stage = "post_copy_control_revalidation"
        _revalidate_controls(**controls)
        stage = "post_copy_evidence_readback"
        final_raw = _durable_existing_bytes(
            final_path,
            name="accepted TLS-SV01 final evidence artifact",
            maximum=MAX_ARCHIVE_BYTES,
        )
        if final_raw != evidence_raw:
            raise OperatorError("TLS-SV01 final evidence bytes drifted after copy")
    except Exception as original_error:
        secondary_errors: list[dict[str, str]] = []

        def error_record(error_stage: str, error: Exception) -> dict[str, str]:
            message = str(error)
            if len(message) > 1000:
                message = message[:1000]
            return {
                "error_type": type(error).__name__,
                "message": message,
                "stage": error_stage,
            }

        # This check is diagnostic only.  Its failure must never gate recovery of
        # the already-downloaded attempt or persistence of the forensic record.
        try:
            _revalidate_controls(**controls)
        except Exception as error:
            secondary_errors.append(
                error_record("failure_diagnostic_control_revalidation", error)
            )

        recovered_attempt_raw = evidence_raw
        if recovered_attempt_raw is None:
            try:
                recovered_attempt_raw = _regular_bytes(
                    attempt_path,
                    name="failed TLS-SV01 local acceptance attempt",
                    maximum=MAX_ARCHIVE_BYTES,
                )
            except Exception as error:
                secondary_errors.append(
                    error_record("failure_diagnostic_attempt_read", error)
                )

        attempt_record: dict[str, Any] = {
            "available": recovered_attempt_raw is not None,
            "byte_count": (
                len(recovered_attempt_raw)
                if recovered_attempt_raw is not None
                else None
            ),
            "file": None,
            "persisted": False,
            "sha256": (
                _sha256(recovered_attempt_raw)
                if recovered_attempt_raw is not None
                else None
            ),
            "source_file": attempt_path.name,
        }
        if recovered_attempt_raw is not None:
            failure_copy = failure_dir / f"{role_id}.local_acceptance_attempt.tar"
            try:
                _write_durable(failure_copy, recovered_attempt_raw)
            except Exception as error:
                secondary_errors.append(
                    error_record("failure_diagnostic_attempt_persistence", error)
                )
            else:
                attempt_record["file"] = failure_copy.name
                attempt_record["persisted"] = True

        final_record: dict[str, Any] = {
            "available": False,
            "byte_count": None,
            "file": final_path.name,
            "forensic_file": None,
            "forensic_persisted": False,
            "matches_attempt": False,
            "persisted": False,
            "sha256": None,
        }
        try:
            final_path.lstat()
        except FileNotFoundError:
            pass
        except OSError as error:
            secondary_errors.append(
                error_record("failure_diagnostic_final_stat", error)
            )
        else:
            try:
                final_raw = _regular_bytes(
                    final_path,
                    name="failed TLS-SV01 final evidence artifact",
                    maximum=MAX_ARCHIVE_BYTES,
                )
            except Exception as error:
                secondary_errors.append(
                    error_record("failure_diagnostic_final_read", error)
                )
            else:
                final_forensic_copy = (
                    failure_dir / f"{role_id}.local_acceptance_final.tar"
                )
                final_forensic_persisted = False
                try:
                    _write_durable(final_forensic_copy, final_raw)
                except Exception as error:
                    secondary_errors.append(
                        error_record(
                            "failure_diagnostic_final_persistence",
                            error,
                        )
                    )
                else:
                    final_forensic_persisted = True
                final_record.update(
                    {
                        "available": True,
                        "byte_count": len(final_raw),
                        "forensic_file": (
                            final_forensic_copy.name
                            if final_forensic_persisted
                            else None
                        ),
                        "forensic_persisted": final_forensic_persisted,
                        "matches_attempt": (
                            recovered_attempt_raw is not None
                            and final_raw == recovered_attempt_raw
                        ),
                        "persisted": (
                            final_write_completed
                            and recovered_attempt_raw is not None
                            and final_raw == recovered_attempt_raw
                        ),
                        "sha256": _sha256(final_raw),
                    }
                )

        diagnostics_complete = (
            attempt_record["persisted"] is True and not secondary_errors
        )
        status = (
            "LOCAL_ACCEPTANCE_FAILURE_DIAGNOSTICS_PERSISTED"
            if diagnostics_complete
            else "PARTIAL_LOCAL_ACCEPTANCE_FAILURE_DIAGNOSTICS_PERSISTED"
        )
        failure_record = {
            "attempt_artifact": attempt_record,
            "final_artifact": final_record,
            "operator_result_written": False,
            "original_error": error_record(stage, original_error),
            "reason": "local_role_evidence_acceptance_failed",
            "role_accepted": False,
            "role_id": role_id,
            "run_id": run_id,
            "schema_version": LOCAL_ACCEPTANCE_FAILURE_SCHEMA_VERSION,
            "secondary_errors": secondary_errors,
            "sessions": list(sessions),
            "stage": stage,
            "status": status,
        }
        failure_manifest = failure_dir / f"{role_id}.failure.json"
        try:
            _write_durable(failure_manifest, _canonical_json(failure_record))
        except Exception:
            raise OperatorError(
                "local TLS-SV01 acceptance failed at "
                f"{stage}; canonical diagnostics could not be persisted"
            ) from original_error
        raise OperatorError(
            f"local TLS-SV01 role evidence acceptance failed at {stage}"
        ) from original_error
    assert evidence_raw is not None
    return verified, evidence_raw


def _default_state_root(runtime_operator: Any) -> Path:
    base = runtime_operator._trusted_platform_state_base()
    value = runtime_operator._default_state_root()
    if value != base / "NaturePaper_PINN_ST" / "runtime-attestation-v05":
        raise OperatorError("runtime state-root default differs from trusted platform state")
    return value


def _verify_imported_module(
    module: Any,
    *,
    repo: Path,
    relative: str,
    source_records: Mapping[str, Mapping[str, Any]],
) -> None:
    origin = getattr(module, "__file__", None)
    expected = repo / relative
    record = source_records.get(relative)
    if (
        type(origin) is not str
        or type(record) is not dict
        or os.path.realpath(origin) != os.path.realpath(expected)
        or _regular_bytes(expected, name=f"imported module {relative}", maximum=4_000_000)
        != record.get("raw")
    ):
        raise OperatorError("imported TLS/core module differs from the HEAD blob")


def _runtime_state_binding(state_authority: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "sequence_ledger_genesis_high_water": state_authority["genesis_high_water"],
        "sequence_ledger_genesis_inventory_sha256": state_authority[
            "genesis_inventory_sha256"
        ],
        "sequence_ledger_high_water": state_authority["high_water"],
        "sequence_ledger_inventory_sha256": state_authority["inventory_sha256"],
        "sequence_ledger_tail_sha256": state_authority["tail_sha256"],
        "sequence_namespace_id": state_authority["namespace_id"],
        "sequence_namespace_marker_sha256": state_authority["marker_sha256"],
        "state_fault_path_binding_sha256": state_authority[
            "fault_path_binding_sha256"
        ],
        "state_head_path_binding_sha256": state_authority[
            "head_path_binding_sha256"
        ],
        "state_head_sha256": state_authority["head_sha256"],
        "state_locator_path_binding_sha256": state_authority[
            "locator_path_binding_sha256"
        ],
        "state_locator_sha256": state_authority["locator_sha256"],
        "state_lock_path_binding_sha256": state_authority[
            "lock_path_binding_sha256"
        ],
        "state_root_binding_sha256": state_authority["state_root_binding_sha256"],
    }


def execute(arguments: argparse.Namespace) -> dict[str, Any]:
    if (
        sys.flags.isolated != 1
        or sys.flags.no_site != 1
        or sys.flags.dont_write_bytecode != 1
        or getattr(sys.flags, "safe_path", False) is not True
        or not os.path.isabs(sys.executable)
    ):
        raise OperatorError("formal operator requires Python -I -S -B")
    if arguments.ssh_policy_manifest is None:
        raise OperatorError(
            "formal execute requires explicit --ssh-policy-manifest"
        )
    repo = Path(os.path.abspath(arguments.repo))
    if not (repo / ".git").exists():
        raise OperatorError("repo is not the project Git worktree")
    bootstrap_base = _bootstrap_trusted_platform_state_base()
    bootstrap_policy_path = arguments.ssh_policy_manifest
    bootstrap_git = _bootstrap_git_executable(repo, bootstrap_policy_path)
    commit, source_records = _repository_snapshot(repo, bootstrap_git)
    runtime_operator = _load_module_from_commit_bytes(
        "_t2_runtime_operator_for_tls",
        repo / RUNTIME_OPERATOR_RELATIVE_PATH,
        source_records[RUNTIME_OPERATOR_RELATIVE_PATH]["raw"],
    )
    runtime_operator._require_isolated_operator()
    if runtime_operator._trusted_platform_state_base() != bootstrap_base:
        raise OperatorError("runtime platform-state authority differs from bootstrap")
    policy_path = arguments.ssh_policy_manifest
    state_root_argument = arguments.state_root or _default_state_root(runtime_operator)
    policy = runtime_operator._load_ssh_policy(repo, policy_path)
    git_executable = policy["clients"]["git"]["path"]
    if os.path.realpath(git_executable) != os.path.realpath(bootstrap_git):
        raise OperatorError("validated Git executable differs from bootstrap")
    _revalidate_repository_snapshot(repo, git_executable, commit, source_records)
    with runtime_operator._authority_kernel_lock(repo):
        return _execute_locked(
            arguments,
            repo=repo,
            runtime_operator=runtime_operator,
            policy=policy,
            state_root_argument=state_root_argument,
            git_executable=git_executable,
            commit=commit,
            source_records=source_records,
        )


def _execute_locked(
    arguments: argparse.Namespace,
    *,
    repo: Path,
    runtime_operator: Any,
    policy: dict[str, Any],
    state_root_argument: Path,
    git_executable: Path,
    commit: str,
    source_records: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    state_root = runtime_operator._outside_repository(state_root_argument, repo)
    state_authority = runtime_operator._load_state_authority(repo, state_root)
    _revalidate_exact_state(
        runtime_operator, repo=repo, state_root=state_root, expected=state_authority
    )
    effective = {
        slot: runtime_operator._validate_ssh_policy_once(repo, policy, slot)
        for slot in ("GPU1", "GPU2")
    }
    runtime_operator._require_distinct_slot_targets(effective)
    current_policy_binding = runtime_operator._policy_binding(policy, effective)
    controls = {
        "runtime_operator": runtime_operator,
        "repo": repo,
        "state_root": state_root,
        "state_authority": state_authority,
        "policy": policy,
        "git_executable": git_executable,
        "commit": commit,
        "source_records": source_records,
    }
    _revalidate_controls(**controls)
    runtime_lock_raw = source_records[RUNTIME_LOCK_RELATIVE_PATH]["raw"]
    if any(
        name == "cascade_pinn" or name.startswith("cascade_pinn.")
        for name in sys.modules
    ):
        raise OperatorError("preloaded cascade_pinn modules are forbidden")
    imported = _import_modules_from_commit_bytes(
        repo,
        source_records,
        (
            "cascade_pinn",
            "cascade_pinn.sumo",
            "cascade_pinn.sumo.model",
            "cascade_pinn.sumo.ledger",
            "cascade_pinn.sumo.mapping",
            "cascade_pinn.sumo.server_runtime_v05",
            "cascade_pinn.sumo.server_runtime_attestation_v05",
            "cascade_pinn.sumo.tls_sv01",
            "cascade_pinn.sumo.tls_sv01_server_v05",
            "cascade_pinn.sumo.toy_assets",
        ),
    )
    cascade_pinn = imported["cascade_pinn"]
    sumo_package = imported["cascade_pinn.sumo"]
    model = imported["cascade_pinn.sumo.model"]
    ledger = imported["cascade_pinn.sumo.ledger"]
    mapping = imported["cascade_pinn.sumo.mapping"]
    server_runtime_v05 = imported["cascade_pinn.sumo.server_runtime_v05"]
    server_runtime_attestation_v05 = imported[
        "cascade_pinn.sumo.server_runtime_attestation_v05"
    ]
    tls_sv01 = imported["cascade_pinn.sumo.tls_sv01"]
    tls_sv01_server_v05 = imported["cascade_pinn.sumo.tls_sv01_server_v05"]
    toy_assets = imported["cascade_pinn.sumo.toy_assets"]
    modules = {
        "src/cascade_pinn/__init__.py": cascade_pinn,
        "src/cascade_pinn/sumo/__init__.py": sumo_package,
        "src/cascade_pinn/sumo/ledger.py": ledger,
        "src/cascade_pinn/sumo/mapping.py": mapping,
        "src/cascade_pinn/sumo/model.py": model,
        "src/cascade_pinn/sumo/server_runtime_attestation_v05.py": (
            server_runtime_attestation_v05
        ),
        "src/cascade_pinn/sumo/server_runtime_v05.py": server_runtime_v05,
        "src/cascade_pinn/sumo/tls_sv01.py": tls_sv01,
        "src/cascade_pinn/sumo/tls_sv01_server_v05.py": tls_sv01_server_v05,
        "src/cascade_pinn/sumo/toy_assets.py": toy_assets,
    }
    for relative, module in modules.items():
        _verify_imported_module(
            module, repo=repo, relative=relative, source_records=source_records
        )
    _revalidate_controls(**controls)
    runtime_run_dir = Path(os.path.abspath(arguments.runtime_run_dir))
    expected_runtime_run_snapshot = _runtime_run_directory_snapshot(
        runtime_run_dir
    )
    deployment_raw, runtime_roles = _runtime_inputs(
        runtime_run_dir,
        commit=commit,
        runtime_module=server_runtime_attestation_v05,
        runtime_operator=runtime_operator,
        runtime_lock_raw=runtime_lock_raw,
        repo=repo,
        state_root=state_root,
        state_authority=state_authority,
        current_policy_binding=current_policy_binding,
        source_records=source_records,
    )
    controls["runtime_run_dir"] = runtime_run_dir
    controls["expected_runtime_run_snapshot"] = expected_runtime_run_snapshot
    _revalidate_controls(**controls)
    run_id = arguments.run_id or (
        f"tlssv01-{_now_compact()}-{commit[:12]}-{uuid.uuid4().hex[:24]}"
    )
    _strict_id(run_id, name="run ID")
    run_dir = runtime_operator._outside_repository(
        state_root / "zero-step-microgates" / "runs" / run_id, repo
    )
    _revalidate_controls(**controls)
    run_dir.mkdir(parents=True, exist_ok=False)
    inputs_dir = run_dir / "inputs"
    attempts_dir = run_dir / "attempts"
    failures_dir = attempts_dir / "failures"
    evidence_dir = run_dir / "evidence"
    for directory in (inputs_dir, attempts_dir, failures_dir, evidence_dir):
        directory.mkdir()
    _revalidate_controls(**controls)
    collector_raw = source_records[COLLECTOR_RELATIVE_PATH]["raw"]
    collector_path = inputs_dir / Path(COLLECTOR_RELATIVE_PATH).name
    _revalidate_controls(**controls)
    _write_durable(collector_path, collector_raw)
    _revalidate_controls(**controls)
    verified_roles = []
    accepted_role_raws: dict[str, bytes] = {}
    role_records: dict[str, dict[str, Any]] = {}
    session_records: dict[str, list[dict[str, Any]]] = {}

    def revalidate_final_evidence() -> None:
        _revalidate_controls(**controls)
        for accepted_role, expected_raw in accepted_role_raws.items():
            final_path = evidence_dir / f"{accepted_role}.tar"
            observed_raw = _durable_existing_bytes(
                final_path,
                name=f"accepted TLS-SV01 {accepted_role} final evidence",
                maximum=MAX_ARCHIVE_BYTES,
            )
            if observed_raw != expected_raw:
                raise OperatorError(
                    f"TLS-SV01 {accepted_role} final evidence drifted"
                )

    def persist_campaign_failure(*, stage: str, error: Exception) -> None:
        def error_record(error_stage: str, observed: Exception) -> dict[str, str]:
            message = str(observed)
            if len(message) > 1000:
                message = message[:1000]
            return {
                "error_type": type(observed).__name__,
                "message": message,
                "stage": error_stage,
            }

        operation_errors = [error_record(stage, error)]
        persistence_errors: list[dict[str, str]] = []
        role_artifacts: dict[str, dict[str, Any]] = {}
        diagnostics_complete = bool(accepted_role_raws)
        for accepted_role, expected_raw in accepted_role_raws.items():
            expected_name = f"campaign.{accepted_role}.accepted.tar"
            expected_persisted = False
            try:
                _write_durable(failures_dir / expected_name, expected_raw)
            except Exception as persistence_error:
                persistence_errors.append(
                    error_record(
                        f"campaign_{accepted_role}_accepted_persistence",
                        persistence_error,
                    )
                )
            else:
                expected_persisted = True
            final_path = evidence_dir / f"{accepted_role}.tar"
            final_entry_present = final_path.exists() or final_path.is_symlink()
            observed_raw: bytes | None = None
            if final_entry_present:
                try:
                    observed_raw = _regular_bytes(
                        final_path,
                        name=f"failed campaign {accepted_role} final evidence",
                        maximum=MAX_ARCHIVE_BYTES,
                        allow_empty=True,
                    )
                except Exception as read_error:
                    operation_errors.append(
                        error_record(
                            f"campaign_{accepted_role}_final_read",
                            read_error,
                        )
                    )
            observed_name: str | None = None
            observed_persisted = False
            if observed_raw is not None:
                observed_name = f"campaign.{accepted_role}.observed_final.tar"
                try:
                    _write_durable(failures_dir / observed_name, observed_raw)
                except Exception as persistence_error:
                    persistence_errors.append(
                        error_record(
                            f"campaign_{accepted_role}_final_persistence",
                            persistence_error,
                        )
                    )
                else:
                    observed_persisted = True
            role_complete = (
                expected_persisted
                and final_entry_present
                and observed_raw is not None
                and observed_persisted
            )
            diagnostics_complete = diagnostics_complete and role_complete
            claimed = role_records.get(accepted_role, {})
            role_artifacts[accepted_role] = {
                "accepted": {
                    "byte_count": len(expected_raw),
                    "file": expected_name if expected_persisted else None,
                    "persisted": expected_persisted,
                    "sha256": _sha256(expected_raw),
                    "verified_archive_sha256": claimed.get(
                        "evidence_archive_sha256"
                    ),
                },
                "final": {
                    "available": observed_raw is not None,
                    "byte_count": (
                        None if observed_raw is None else len(observed_raw)
                    ),
                    "file": observed_name if observed_persisted else None,
                    "matches_accepted": observed_raw == expected_raw,
                    "path_entry_present": final_entry_present,
                    "persisted": observed_persisted,
                    "sha256": (
                        None if observed_raw is None else _sha256(observed_raw)
                    ),
                },
            }
        related_artifacts: dict[str, dict[str, Any]] = {}
        for artifact_name in (
            "cross_environment_verdict.json",
            "operator_result.json",
        ):
            artifact_path = run_dir / artifact_name
            artifact_raw: bytes | None = None
            if artifact_path.exists() or artifact_path.is_symlink():
                try:
                    artifact_raw = _regular_bytes(
                        artifact_path,
                        name=f"failed campaign {artifact_name}",
                        maximum=MAX_ARCHIVE_BYTES,
                        allow_empty=True,
                    )
                except Exception as read_error:
                    operation_errors.append(
                        error_record(f"campaign_{artifact_name}_read", read_error)
                    )
            related_artifacts[artifact_name] = {
                "available": artifact_raw is not None,
                "byte_count": (
                    None if artifact_raw is None else len(artifact_raw)
                ),
                "sha256": None if artifact_raw is None else _sha256(artifact_raw),
            }
        failure_record = {
            "operator_result_written": related_artifacts[
                "operator_result.json"
            ]["available"],
            "operation_errors": operation_errors,
            "persistence_errors": persistence_errors,
            "reason": "tls_sv01_campaign_acceptance_failed",
            "related_artifacts": related_artifacts,
            "role_artifacts": role_artifacts,
            "run_id": run_id,
            "schema_version": CAMPAIGN_FAILURE_SCHEMA_VERSION,
            "sessions": session_records,
            "stage": stage,
            "status": (
                "CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
                if diagnostics_complete and not persistence_errors
                else "PARTIAL_CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
            ),
        }
        _write_durable(
            failures_dir / "campaign.failure.json",
            _canonical_json(failure_record),
        )

    def raise_campaign_failure(*, stage: str, error: Exception) -> None:
        try:
            persist_campaign_failure(stage=stage, error=error)
        except Exception:
            raise OperatorError(
                f"TLS-SV01 campaign failed at {stage}; "
                "canonical diagnostics could not be persisted"
            ) from error
        raise OperatorError(f"TLS-SV01 campaign failed at {stage}") from error

    def campaign_revalidate(stage: str) -> None:
        try:
            _revalidate_controls(**controls)
        except Exception as error:
            raise_campaign_failure(stage=stage, error=error)

    for role_id in (REFERENCE_ROLE_ID, COMPATIBILITY_ROLE_ID):
        runtime_raw, runtime_value = runtime_roles[role_id]
        input_path = inputs_dir / f"{role_id}.tar"
        campaign_revalidate(f"{role_id}_pre_input_bundle_revalidation")
        input_raw, source_digests = _input_bundle(
            input_path,
            source_records=source_records,
            role_id=role_id,
            run_id=run_id,
            commit=commit,
            collector_sha256=_sha256(collector_raw),
            runtime_lock_raw=runtime_lock_raw,
            runtime_receipt_raw=runtime_raw,
            deployment_raw=deployment_raw,
            tls_server=tls_sv01_server_v05,
            toy_assets=toy_assets,
            tls_module=tls_sv01,
        )
        campaign_revalidate(f"{role_id}_post_input_bundle_revalidation")
        verified_input = tls_sv01_server_v05.verify_tls_sv01_input_bundle_bytes(
            input_raw,
            expected_collector_sha256=_sha256(collector_raw),
            expected_role_id=role_id,
            expected_run_id=run_id,
            expected_source_commit=commit,
            expected_source_sha256=source_digests,
        )
        attempt_path = attempts_dir / f"{role_id}.tar"
        try:
            session_records[role_id] = _remote_role(
                runtime_operator,
                repo=repo,
                state_root=state_root,
                state_authority=state_authority,
                policy=policy,
                effective_policy=effective[ROLE_SLOTS[role_id]],
                run_id=run_id,
                commit=commit,
                role_id=role_id,
                input_path=input_path,
                input_raw=input_raw,
                collector_path=collector_path,
                collector_raw=collector_raw,
                runtime_receipt=runtime_value,
                runtime_receipt_raw=runtime_raw,
                local_evidence=attempt_path,
                failure_dir=failures_dir,
                git_executable=git_executable,
                source_records=source_records,
                runtime_run_dir=runtime_run_dir,
                expected_runtime_run_snapshot=expected_runtime_run_snapshot,
            )
        except Exception as error:
            raise_campaign_failure(
                stage=f"{role_id}_remote_role",
                error=error,
            )
        campaign_revalidate(f"{role_id}_post_remote_role_revalidation")
        final_path = evidence_dir / f"{role_id}.tar"
        try:
            verified, accepted_raw = _accept_tls_sv01_role_evidence(
                controls=controls,
                role_id=role_id,
                run_id=run_id,
                attempt_path=attempt_path,
                final_path=final_path,
                failure_dir=failures_dir,
                verified_input=verified_input,
                tls_server=tls_sv01_server_v05,
                sessions=session_records[role_id],
            )
        except Exception as error:
            raise_campaign_failure(
                stage=f"{role_id}_local_acceptance",
                error=error,
            )
        accepted_role_raws[role_id] = accepted_raw
        verified_roles.append(verified)
        role_records[role_id] = {
            "compiled_network_sha256_by_program": dict(
                verified.compiled_network_sha256_by_program
            ),
            "evidence_archive_sha256": verified.archive_sha256,
            "environment_matrix_sha256": _sha256(verified.matrix_decision.artifact_bytes),
            "input_bundle_sha256": verified.input_bundle_sha256,
            "status": verified.status,
        }
        campaign_revalidate(f"{role_id}_post_acceptance_revalidation")
    campaign_stage = "pre_cross_environment_final_evidence_revalidation"
    try:
        revalidate_final_evidence()
        campaign_stage = "cross_environment_aggregation"
        cross = tls_sv01_server_v05.aggregate_tls_sv01_cross_environment(
            verified_roles
        )
        campaign_stage = "post_cross_environment_final_evidence_revalidation"
        revalidate_final_evidence()
        campaign_stage = "cross_environment_verdict_prewrite_revalidation"
        _revalidate_controls(**controls)
        campaign_stage = "cross_environment_verdict_persistence"
        _write_durable(
            run_dir / "cross_environment_verdict.json",
            cross.artifact_bytes,
        )
        campaign_stage = "post_cross_environment_verdict_revalidation"
        _revalidate_controls(**controls)
        observed_cross_raw = _durable_existing_bytes(
            run_dir / "cross_environment_verdict.json",
            name="TLS-SV01 cross-environment verdict",
            maximum=MAX_STDOUT_BYTES,
        )
        if observed_cross_raw != cross.artifact_bytes:
            raise OperatorError("TLS-SV01 cross-environment verdict drifted")
        campaign_stage = "pre_result_final_evidence_revalidation"
        revalidate_final_evidence()
        campaign_stage = "operator_result_serialization"
        result = {
            "controlled_source_snapshot_sha256": _source_snapshot_sha256(
                source_records
            ),
            "cross_environment_verdict_sha256": _sha256(cross.artifact_bytes),
            "domain_scope": "road_transportation_network_only",
            "first_step_action": "HOLD",
            "git_commit": commit,
            "gate_id": "T2-TLS-SV01",
            "research_execution_authorized": False,
            "roles": role_records,
            "run_id": run_id,
            "runtime_state_binding": _runtime_state_binding(state_authority),
            "schema_version": SCHEMA_VERSION,
            "sessions": session_records,
            "simulation_step_called": False,
            "status": cross.status,
            "sumo_process_count": 8,
            "traffic_process_started_on_servers": True,
        }
        result_raw = _canonical_json(result)
        campaign_stage = "operator_result_prewrite_revalidation"
        _revalidate_controls(**controls)
        revalidate_final_evidence()
        campaign_stage = "operator_result_persistence"
        _write_durable(run_dir / "operator_result.json", result_raw)
        campaign_stage = "post_operator_result_control_revalidation"
        _revalidate_controls(**controls)
        campaign_stage = "final_authoritative_artifact_revalidation"
        revalidate_final_evidence()
        observed_cross_raw = _durable_existing_bytes(
            run_dir / "cross_environment_verdict.json",
            name="TLS-SV01 cross-environment verdict",
            maximum=MAX_STDOUT_BYTES,
        )
        if observed_cross_raw != cross.artifact_bytes:
            raise OperatorError("TLS-SV01 cross-environment verdict drifted")
        observed_result_raw = _durable_existing_bytes(
            run_dir / "operator_result.json",
            name="TLS-SV01 operator result",
            maximum=MAX_STDOUT_BYTES,
        )
        if observed_result_raw != result_raw:
            raise OperatorError("TLS-SV01 operator result drifted")
        campaign_stage = "final_runtime_failure_authority_revalidation"
        _reject_runtime_failure_authority(
            runtime_run_dir,
            expected_runtime_run_snapshot=expected_runtime_run_snapshot,
        )
    except Exception as error:
        try:
            persist_campaign_failure(stage=campaign_stage, error=error)
        except Exception:
            raise OperatorError(
                f"TLS-SV01 campaign failed at {campaign_stage}; "
                "canonical diagnostics could not be persisted"
            ) from error
        raise OperatorError(
            f"TLS-SV01 campaign failed at {campaign_stage}"
        ) from error
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Execute or plan the two-environment TLS-SV01 matrix."
    )
    parser.add_argument("mode", nargs="?", choices=("plan", "execute"), default="plan")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--state-root", type=Path, default=None)
    parser.add_argument("--ssh-policy-manifest", type=Path, default=None)
    parser.add_argument("--runtime-run-dir", required=True, type=Path)
    parser.add_argument("--run-id")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.mode == "plan":
            result = {
                "domain_scope": "road_transportation_network_only",
                "execute_required": True,
                "first_step_action": "HOLD",
                "gate_id": "T2-TLS-SV01",
                "network_connection_made": False,
                "required_roles": [REFERENCE_ROLE_ID, COMPATIBILITY_ROLE_ID],
                "schema_version": SCHEMA_VERSION,
                "selected_program_specific_compiles_per_role": 2,
                "simulation_step_called": False,
                "sumo_sessions_per_role": 4,
            }
        else:
            result = execute(arguments)
    except (OperatorError, OSError, TypeError, ValueError) as error:
        print(f"TLS-SV01 operator failed: {error}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(_canonical_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
