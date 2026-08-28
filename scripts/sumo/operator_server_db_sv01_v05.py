#!/usr/bin/env python3
"""Controlled two-environment operator for the DB-SV01 zero-step study.

The operator requires a clean committed Git tree, a previously verified runtime
attestation run for that exact commit, the fixed external SSH policy, and the
single persistent runtime state namespace.  It creates role-specific closed
fixture archives, executes the self-contained collector on GPU1/SUMO 1.25 and
GPU2/SUMO 1.18, retrieves both receipts, and independently derives the paired
DB-SV01 verdict.  No local SUMO or TraCI operation is possible from this file.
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


SCHEMA_VERSION = "T2-DB-SV01-OPERATOR-v0.2.0"
LOCAL_ACCEPTANCE_FAILURE_SCHEMA_VERSION = (
    "T2-DB-SV01-LOCAL-ACCEPTANCE-FAILURE-v0.1.0"
)
CAMPAIGN_FAILURE_SCHEMA_VERSION = "T2-DB-SV01-CAMPAIGN-FAILURE-v0.2.0"
REMOTE_BASE = "NaturePaper_PINN_ST_zero_step_v05"
COLLECTOR_RELATIVE_PATH = "scripts/sumo/collect_server_db_sv01_v05.py"
OPERATOR_RELATIVE_PATH = "scripts/sumo/operator_server_db_sv01_v05.py"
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
AUTHORITY_PROJECTION_RELATIVE_PATH = (
    "configs/physics/t2_demand_authority_projection_v0.5.json"
)
CONTROLLED_SOURCE_PATHS = (
    AUTHORITY_PROJECTION_RELATIVE_PATH,
    "configs/physics/t2_demand_behaviour_contract_v0.5.yaml",
    "configs/physics/t2_sumo_structural_contract.yaml",
    RUNTIME_LOCK_RELATIVE_PATH,
    RUNTIME_COLLECTOR_RELATIVE_PATH,
    COLLECTOR_RELATIVE_PATH,
    RUNTIME_OPERATOR_RELATIVE_PATH,
    RUNTIME_WRAPPER_RELATIVE_PATH,
    OPERATOR_RELATIVE_PATH,
    "src/cascade_pinn/__init__.py",
    "src/cascade_pinn/sumo/__init__.py",
    "src/cascade_pinn/sumo/db_sv01_v05.py",
    "src/cascade_pinn/sumo/demand_v05.py",
    "src/cascade_pinn/sumo/ledger.py",
    "src/cascade_pinn/sumo/mapping.py",
    "src/cascade_pinn/sumo/model.py",
    "src/cascade_pinn/sumo/netconvert_validation.py",
    "src/cascade_pinn/sumo/route_xml_v05.py",
    "src/cascade_pinn/sumo/server_runtime_v05.py",
    "src/cascade_pinn/sumo/server_runtime_attestation_v05.py",
    "src/cascade_pinn/sumo/toy_assets.py",
)
REFERENCE_ROLE_ID = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
COMPATIBILITY_ROLE_ID = "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY"
SV05_CANDIDATE_ROLE_ID = "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE"
ROLE_SLOTS = {REFERENCE_ROLE_ID: "GPU1", COMPATIBILITY_ROLE_ID: "GPU2"}
MAX_STDOUT_BYTES = 8_000_000
MAX_STDERR_BYTES = 2_000_000
MAX_FIXTURE_BYTES = 32_000_000
_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?\Z", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)


class OperatorError(RuntimeError):
    """A controlled source, policy, deployment, or verification failure."""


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
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise OperatorError(f"{name} is not a strict identifier")
    return value


def _regular_bytes(
    path: Path, *, name: str, maximum: int, allow_empty: bool = False
) -> bytes:
    try:
        before = path.lstat()
    except OSError as error:
        raise OperatorError(f"cannot stat {name}") from error
    if (
        stat.S_ISLNK(before.st_mode)
        or _is_reparse_stat(before)
        or not stat.S_ISREG(before.st_mode)
    ):
        raise OperatorError(f"{name} must be a non-symlink regular file")
    minimum = 0 if allow_empty else 1
    if not minimum <= before.st_size <= maximum:
        raise OperatorError(f"{name} violates its byte bound")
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


def _canonical_object(
    path: Path,
    *,
    name: str,
    maximum: int = 16_000_000,
) -> tuple[bytes, dict[str, Any]]:
    raw = _regular_bytes(path, name=name, maximum=maximum)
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
        or _SHA256.fullmatch(record["sha256"]) is None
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
        raise OperatorError("formal DB-SV01 execution requires a clean Git tree")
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
        or _regular_bytes(executed, name="executing DB-SV01 operator", maximum=2_000_000)
        != records[OPERATOR_RELATIVE_PATH]["raw"]
    ):
        raise OperatorError("executing DB-SV01 operator differs from the HEAD blob")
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
    observed = runtime_operator._revalidate_state_authority(
        repo,
        state_root,
        expected,
    )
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
        raise OperatorError("runtime sequence ledger changed during DB-SV01")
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
) -> tuple[bytes, dict[str, tuple[Path, bytes, dict[str, Any]]]]:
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
            or _SHA256.fullmatch(state_authority[field]) is None
            for field in authority_digest_fields
        )
        or type(state_authority.get("high_water")) is not int
        or type(state_authority.get("genesis_high_water")) is not int
        or type(state_authority.get("namespace_id")) is not str
        or _IDENTIFIER.fullmatch(state_authority["namespace_id"]) is None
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
        runtime_run_dir / "deployment_manifest.json",
        name="runtime deployment manifest",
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
    verification_raw, verification = _canonical_object(
        runtime_run_dir / "verification.json",
        name="runtime verification",
    )
    campaign_raw, campaign = _canonical_object(
        runtime_run_dir / "campaign.json",
        name="runtime campaign",
    )
    del campaign_raw
    policy_binding_raw, stored_policy_binding = _canonical_object(
        runtime_run_dir / "policy_binding.json",
        name="runtime policy binding",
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
    high_water = verification.get("sequence_ledger_high_water")
    inventory_sha256 = verification.get("sequence_ledger_inventory_sha256")
    policy_binding_sha256 = runtime_operator._validate_recovery_policy_binding(
        policy_binding_raw,
        stored_policy_binding,
        campaign,
        current_policy_binding,
    )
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
        or verification.get("domain_scope") != "road_transportation_network_only"
        or verification.get("deployment_manifest_sha256") != _sha256(deployment_raw)
        or verification.get("policy_binding_sha256") != policy_binding_sha256
        or verification.get("research_authorized") is not False
        or verification.get("traffic_process_started") is not False
        or type(high_water) is not int
        or type(inventory_sha256) is not str
        or any(
            verification.get(result_field) != state_authority.get(authority_field)
            for result_field, authority_field in state_bindings.items()
        )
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
        raise OperatorError("runtime campaign/SV05 capture identity differs")
    _revalidate_exact_state(
        runtime_operator,
        repo=repo,
        state_root=state_root,
        expected=state_authority,
    )
    receipt_dir = runtime_run_dir / "receipts"
    expected_receipts = {f"{row['capture_id']}.json": row for row in captures}
    receipt_paths = _bounded_runtime_receipt_paths(
        receipt_dir,
        set(expected_receipts),
    )
    roles: dict[str, tuple[Path, bytes, dict[str, Any]]] = {}
    for filename in sorted(expected_receipts):
        path = receipt_paths[filename]
        raw, value = _canonical_object(path, name="runtime receipt")
        campaign_row = expected_receipts[filename]
        role_id = campaign_row["role_id"]
        try:
            verified = runtime_module.verify_server_runtime_attestation_bytes(
                runtime_lock_raw,
                raw,
            )
        except (TypeError, ValueError) as error:
            raise OperatorError("runtime receipt failed production verification") from error
        if (
            not verified.is_server_capture
            or verified.run_id != deployment["run_id"]
            or verified.role_id != role_id
            or verified.capture_id != campaign_row["capture_id"]
            or verified.capture_sequence
            != campaign_row["capture_sequence"]
        ):
            raise OperatorError("runtime role receipt identity differs")
        if role_id in ROLE_SLOTS:
            if role_id in roles:
                raise OperatorError("runtime role receipt identity differs")
            roles[role_id] = (path, raw, value)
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
    del verification_raw
    return deployment_raw, roles


def _tar_fixture(path: Path, files: Mapping[str, bytes]) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() or path.is_symlink():
        raise OperatorError("fixture tar target already exists")
    try:
        with path.open("xb") as output, tarfile.open(
            fileobj=output,
            mode="w",
            format=tarfile.USTAR_FORMAT,
        ) as archive:
            for name, raw in files.items():
                if type(name) is not str or type(raw) is not bytes:
                    raise OperatorError("fixture files are not exact name/byte pairs")
                info = tarfile.TarInfo(name)
                info.size = len(raw)
                info.mode = 0o644
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                info.mtime = 0
                archive.addfile(info, io.BytesIO(raw))
            output.flush()
            os.fsync(output.fileno())
    except (OSError, tarfile.TarError) as error:
        raise OperatorError("cannot create deterministic fixture tar") from error
    raw = _regular_bytes(path, name="fixture tar", maximum=MAX_FIXTURE_BYTES)
    return {"byte_count": len(raw), "sha256": _sha256(raw)}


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
    _revalidate_repository_snapshot(repo, git_executable, commit, source_records)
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
            timeout_seconds=180,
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
    fixture_tar: Path,
    collector_path: Path,
    collector_source_sha256: str,
    runtime_receipt: Mapping[str, Any],
    runtime_receipt_sha256: str,
    local_receipt: Path,
    failure_dir: Path,
    git_executable: Path,
    source_records: Mapping[str, Mapping[str, Any]],
    runtime_run_dir: Path | None = None,
    expected_runtime_run_snapshot: tuple[int, ...] | None = None,
) -> list[dict[str, Any]]:
    slot_id = ROLE_SLOTS[role_id]
    alias = policy["slots"][slot_id]["alias"]
    del alias
    remote_relative = f"{REMOTE_BASE}/{run_id}/{role_id}"
    root = f"$HOME/{remote_relative}"
    operation_errors: dict[str, str] = {}
    transfer_errors: list[dict[str, str]] = []
    sessions: list[dict[str, Any]] = []

    def describe(error: Exception) -> str:
        detail = str(error)
        if len(detail) > 1024:
            detail = detail[:1024]
        return f"{type(error).__name__}: {detail}"

    def error_record(stage: str, error: Exception) -> dict[str, str]:
        return {"error": describe(error), "stage": stage}

    bootstrap = (
        "set -eu; umask 077; "
        f"BASE=\"$HOME/{REMOTE_BASE}\"; RUN=\"$BASE/{run_id}\"; ROOT=\"{root}\"; "
        "/bin/mkdir -p -- \"$BASE\"; "
        "if [ ! -d \"$RUN\" ]; then /bin/mkdir -- \"$RUN\"; fi; "
        "/bin/mkdir -- \"$ROOT\""
    )
    _revalidate_exact_state(
        runtime_operator,
        repo=repo,
        state_root=state_root,
        expected=state_authority,
    )
    _revalidate_controls(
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
    )
    try:
        _, bootstrap_session = _run_ssh_guarded(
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
        operation_errors["bootstrap"] = describe(error)
    if not operation_errors:
        try:
            _revalidate_exact_state(
                runtime_operator,
                repo=repo,
                state_root=state_root,
                expected=state_authority,
            )
            _revalidate_controls(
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
            )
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
                sources=(fixture_tar, collector_path),
                remote_destination=f"{remote_relative}/",
            )
            sessions.append(upload_session)
            _revalidate_exact_state(
                runtime_operator,
                repo=repo,
                state_root=state_root,
                expected=state_authority,
            )
            _revalidate_controls(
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
            )
        except Exception as error:
            operation_errors["upload"] = describe(error)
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
    output_name = "db_sv01_receipt.json"
    stderr_name = "db_sv01_collector.stderr"
    rc_name = "db_sv01_collector.rc"
    presence_name = "db_sv01_output_presence.txt"
    command = " ".join(env_command) + " " + " ".join(
        shlex.quote(value)
        for value in (
            python_path,
            "-B",
            "-S",
            collector_path.name,
            "--bundle-tar",
            fixture_tar.name,
            "--output",
            output_name,
            "--role-id",
            role_id,
            "--run-id",
            run_id,
            "--source-commit",
            commit,
            "--expected-collector-sha256",
            collector_source_sha256,
            "--expected-runtime-receipt-sha256",
            runtime_receipt_sha256,
            "--sumo",
            sumo_path,
            "--netconvert",
            netconvert_path,
            "--timeout-seconds",
            "90",
        )
    )
    remote_command = (
        f"set -eu; cd \"{root}\"; STDERR={shlex.quote(stderr_name)}; "
        f"RCFILE={shlex.quote(rc_name)}; PRESENCEFILE={shlex.quote(presence_name)}; "
        'RCTMP="${RCFILE}.tmp.$$"; PRESENCETMP="${PRESENCEFILE}.tmp.$$"; '
        f"set +e; {command} 2>\"$STDERR\"; rc=$?; set -e; "
        "printf '%s\\n' \"$rc\" >\"$RCTMP\"; /bin/mv -- \"$RCTMP\" \"$RCFILE\"; "
        f"if [ -f {shlex.quote(output_name)} ]; then present=1; else present=0; fi; "
        "printf '%s\\n' \"$present\" >\"$PRESENCETMP\"; "
        "/bin/mv -- \"$PRESENCETMP\" \"$PRESENCEFILE\"; exit 0"
    )
    _revalidate_exact_state(
        runtime_operator,
        repo=repo,
        state_root=state_root,
        expected=state_authority,
    )
    _revalidate_controls(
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
    )
    stdout: bytes | None = None
    execute_ssh_stderr: bytes | None = None
    execute_ssh_return_code: int | None = None
    execute_session: dict[str, Any] | None = None
    if not operation_errors:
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
                operation_errors[stage] = describe(error)
        except Exception as error:
            operation_errors["execute"] = describe(error)
    try:
        _revalidate_exact_state(
            runtime_operator,
            repo=repo,
            state_root=state_root,
            expected=state_authority,
        )
        _revalidate_controls(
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
        )
    except Exception as error:
        operation_errors["post_execute_revalidation"] = describe(error)

    def download(
        stage: str,
        remote_name: str,
        local_path: Path,
        maximum: int,
        *,
        allow_empty: bool = False,
    ) -> bytes | None:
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
                remote_source=f"{remote_relative}/{remote_name}",
                local_destination=local_path,
            )
            sessions.append(session)
        except Exception as error:
            transfer_errors.append(error_record(stage, error))
        try:
            return _durable_existing_bytes(
                local_path,
                name=f"DB-SV01 {stage}",
                maximum=maximum,
                allow_empty=allow_empty,
            )
        except Exception as error:
            transfer_errors.append(error_record(f"{stage}_read", error))
            return None

    staging = local_receipt.parent
    rc_raw = download(
        "collector_return_code",
        rc_name,
        staging / f".{role_id}.collector.rc.staging",
        16,
    )
    presence_raw = download(
        "output_presence",
        presence_name,
        staging / f".{role_id}.output_presence.staging",
        16,
    )
    stderr_raw = download(
        "collector_stderr",
        stderr_name,
        staging / f".{role_id}.collector.stderr.staging",
        MAX_STDERR_BYTES,
        allow_empty=True,
    )
    summary: dict[str, Any] | None = None
    summary_error: str | None = None
    if stdout is None:
        summary_error = "collector_stdout_unavailable"
        operation_errors["summary_unavailable"] = "collector stdout is unavailable"
    else:
        try:
            candidate = json.loads(stdout.decode("utf-8", errors="strict"))
        except (UnicodeDecodeError, RecursionError, ValueError) as error:
            summary_error = "collector_summary_not_json"
            operation_errors["summary_decode"] = describe(error)
        else:
            try:
                canonical_candidate = _canonical_json(candidate)
            except (OverflowError, RecursionError, TypeError, ValueError) as error:
                summary_error = "collector_summary_noncanonical_or_invalid"
                operation_errors["summary_validation"] = describe(error)
            else:
                if (
                    type(candidate) is dict
                    and set(candidate)
                    == {"byte_count", "output_name", "sha256", "status"}
                    and canonical_candidate == stdout
                    and candidate.get("status")
                    in {"RECEIPT_WRITTEN", "FAIL_EVIDENCE_WRITTEN"}
                    and candidate.get("output_name") == output_name
                    and type(candidate.get("byte_count")) is int
                    and type(candidate.get("byte_count")) is not bool
                    and 1 <= candidate["byte_count"] <= MAX_STDOUT_BYTES
                    and type(candidate.get("sha256")) is str
                    and _SHA256.fullmatch(candidate["sha256"]) is not None
                ):
                    summary = candidate
                else:
                    summary_error = "collector_summary_noncanonical_or_invalid"
                    operation_errors["summary_validation"] = (
                        "collector summary differs"
                    )
    output_raw: bytes | None = None
    output_raw = download(
        "evidence",
        output_name,
        staging / f".{role_id}.collector.output.staging",
        MAX_STDOUT_BYTES,
    )
    output_matches = (
        summary is not None
        and output_raw is not None
        and len(output_raw) == summary["byte_count"]
        and _sha256(output_raw) == summary["sha256"]
    )
    verified_pass = (
        not operation_errors
        and not transfer_errors
        and execute_ssh_return_code == 0
        and execute_ssh_stderr is not None
        and execute_session is not None
        and summary is not None
        and summary["status"] == "RECEIPT_WRITTEN"
        and rc_raw == b"0\n"
        and presence_raw == b"1\n"
        and stderr_raw == b""
        and output_matches
    )
    verified_failure = (
        not operation_errors
        and not transfer_errors
        and execute_ssh_return_code == 0
        and execute_ssh_stderr is not None
        and execute_session is not None
        and summary is not None
        and summary["status"] == "FAIL_EVIDENCE_WRITTEN"
        and rc_raw == b"2\n"
        and presence_raw == b"1\n"
        and stderr_raw is not None
        and output_matches
    )
    if verified_pass:
        try:
            _revalidate_exact_state(
                runtime_operator,
                repo=repo,
                state_root=state_root,
                expected=state_authority,
            )
            _revalidate_controls(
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
            )
            assert output_raw is not None
            _write_durable(local_receipt, output_raw)
            _revalidate_controls(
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
            )
        except Exception as error:
            operation_errors["success_persistence"] = describe(error)
            verified_pass = False
        else:
            return sessions

    validation_errors: list[str] = []
    if execute_ssh_return_code != 0:
        validation_errors.append("execute_ssh_return_code_invalid")
    if execute_ssh_stderr is None:
        validation_errors.append("execute_ssh_stderr_unavailable")
    if execute_session is None:
        validation_errors.append("execute_ssh_session_unavailable")
    if summary is None:
        validation_errors.append("summary_unavailable_or_invalid")
    if rc_raw not in {b"0\n", b"2\n"}:
        validation_errors.append("return_code_unavailable_or_invalid")
    if presence_raw not in {b"0\n", b"1\n"}:
        validation_errors.append("output_presence_unavailable_or_invalid")
    if stderr_raw is None:
        validation_errors.append("stderr_unavailable_or_invalid")
    if output_raw is None:
        validation_errors.append("output_unavailable_or_invalid")
    if summary is not None and not output_matches:
        validation_errors.append("output_differs_from_summary")
    if summary is not None and summary["status"] == "RECEIPT_WRITTEN":
        if rc_raw != b"0\n":
            validation_errors.append("pass_summary_return_code_mismatch")
        if stderr_raw != b"":
            validation_errors.append("pass_summary_stderr_not_empty")
    if summary is not None and summary["status"] == "FAIL_EVIDENCE_WRITTEN":
        if rc_raw != b"2\n":
            validation_errors.append("failure_summary_return_code_mismatch")
    if presence_raw != b"1\n":
        validation_errors.append("collector_output_not_confirmed_present")
    try:
        _revalidate_controls(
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
        )
    except Exception as error:
        operation_errors["pre_persistence_revalidation"] = describe(error)

    execute_ssh_return_code_raw = (
        f"{execute_ssh_return_code}\n".encode("ascii")
        if execute_ssh_return_code is not None
        else None
    )
    artifact_sources: dict[str, tuple[str, bytes | None]] = {
        "collector_stdout": (f"{role_id}.collector.stdout", stdout),
        "collector_stderr": (f"{role_id}.collector.stderr", stderr_raw),
        "collector_return_code": (f"{role_id}.collector.rc", rc_raw),
        "execute_ssh_return_code": (
            f"{role_id}.execute_ssh.rc",
            execute_ssh_return_code_raw,
        ),
        "execute_ssh_stderr": (
            f"{role_id}.execute_ssh.stderr",
            execute_ssh_stderr,
        ),
        "output_presence": (f"{role_id}.collector.output_presence", presence_raw),
        "evidence": (f"{role_id}.db_sv01_failure.json", output_raw),
    }
    artifacts: dict[str, dict[str, Any]] = {}
    persistence_errors: list[dict[str, str]] = []
    for artifact_name, (filename, raw) in artifact_sources.items():
        if raw is None:
            artifacts[artifact_name] = {
                "available": False,
                "byte_count": None,
                "file": None,
                "persisted": False,
                "sha256": None,
            }
            continue
        artifacts[artifact_name] = {
            "available": True,
            "byte_count": len(raw),
            "file": None,
            "persisted": False,
            "sha256": _sha256(raw),
        }
        forensic_bound = {
            "collector_stdout": MAX_STDOUT_BYTES,
            "execute_ssh_stderr": MAX_STDERR_BYTES,
        }.get(artifact_name)
        if forensic_bound is not None and len(raw) > forensic_bound:
            persistence_errors.append(
                error_record(
                    artifact_name,
                    OperatorError("raw SSH stream exceeds the durable forensic bound"),
                )
            )
            continue
        try:
            _write_durable(failure_dir / filename, raw)
        except Exception as error:
            persistence_errors.append(error_record(artifact_name, error))
        else:
            artifacts[artifact_name]["file"] = filename
            artifacts[artifact_name]["persisted"] = True
    collector_return_code = None
    if rc_raw in {b"0\n", b"2\n"}:
        collector_return_code = int(rc_raw.rstrip(b"\n"))
    collector_failure_fully_persisted = (
        verified_failure
        and not operation_errors
        and not persistence_errors
        and artifacts["evidence"]["persisted"] is True
    )
    if collector_failure_fully_persisted:
        failure_status = "FAIL_EVIDENCE_PERSISTED"
        failure_reason = "collector_reported_failure"
    elif persistence_errors:
        failure_status = "PARTIAL_FAILURE_DIAGNOSTICS_PERSISTED"
        failure_reason = "failure_artifact_persistence_incomplete"
    else:
        failure_status = "FAILURE_DIAGNOSTICS_PERSISTED"
        failure_reason = (
            "successful_collector_stderr_nonempty"
            if "pass_summary_stderr_not_empty" in validation_errors
            else (
                validation_errors[0]
                if validation_errors
                else "transport_or_evidence_contract_violation"
            )
        )
    failure_record = {
        "artifacts": artifacts,
        "collector_return_code": collector_return_code,
        "collector_stderr_byte_count": (
            None if stderr_raw is None else len(stderr_raw)
        ),
        "collector_stderr_sha256": (
            None if stderr_raw is None else _sha256(stderr_raw)
        ),
        "evidence_byte_count": None if output_raw is None else len(output_raw),
        "evidence_sha256": None if output_raw is None else _sha256(output_raw),
        "execute_ssh_return_code": execute_ssh_return_code,
        "execute_ssh_stderr_byte_count": (
            None if execute_ssh_stderr is None else len(execute_ssh_stderr)
        ),
        "execute_ssh_stderr_sha256": (
            None if execute_ssh_stderr is None else _sha256(execute_ssh_stderr)
        ),
        "operation_errors": operation_errors,
        "persistence_errors": persistence_errors,
        "reason": failure_reason,
        "role_id": role_id,
        "run_id": run_id,
        "sessions": sessions,
        "status": failure_status,
        "summary": summary,
        "summary_error": summary_error,
        "transfer_errors": transfer_errors,
        "validation_errors": validation_errors,
    }
    _write_durable(
        failure_dir / f"{role_id}.failure.json",
        _canonical_json(failure_record),
    )
    if collector_failure_fully_persisted:
        raise OperatorError("remote DB-SV01 collector wrote failure evidence")
    raise OperatorError("remote DB-SV01 transport or evidence validation failed")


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
        raise OperatorError("imported DB/core module differs from the HEAD blob")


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
        "_t2_runtime_operator_controlled",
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
            "cascade_pinn.sumo.demand_v05",
            "cascade_pinn.sumo.toy_assets",
            "cascade_pinn.sumo.netconvert_validation",
            "cascade_pinn.sumo.route_xml_v05",
            "cascade_pinn.sumo.server_runtime_v05",
            "cascade_pinn.sumo.server_runtime_attestation_v05",
            "cascade_pinn.sumo.db_sv01_v05",
        ),
    )
    cascade_pinn = imported["cascade_pinn"]
    sumo_package = imported["cascade_pinn.sumo"]
    model = imported["cascade_pinn.sumo.model"]
    ledger = imported["cascade_pinn.sumo.ledger"]
    mapping = imported["cascade_pinn.sumo.mapping"]
    demand_v05 = imported["cascade_pinn.sumo.demand_v05"]
    toy_assets = imported["cascade_pinn.sumo.toy_assets"]
    netconvert_validation = imported["cascade_pinn.sumo.netconvert_validation"]
    route_xml_v05 = imported["cascade_pinn.sumo.route_xml_v05"]
    server_runtime_v05 = imported["cascade_pinn.sumo.server_runtime_v05"]
    server_runtime_attestation_v05 = imported[
        "cascade_pinn.sumo.server_runtime_attestation_v05"
    ]
    db_sv01_v05 = imported["cascade_pinn.sumo.db_sv01_v05"]
    modules = {
        "src/cascade_pinn/__init__.py": cascade_pinn,
        "src/cascade_pinn/sumo/__init__.py": sumo_package,
        "src/cascade_pinn/sumo/db_sv01_v05.py": db_sv01_v05,
        "src/cascade_pinn/sumo/demand_v05.py": demand_v05,
        "src/cascade_pinn/sumo/ledger.py": ledger,
        "src/cascade_pinn/sumo/mapping.py": mapping,
        "src/cascade_pinn/sumo/model.py": model,
        "src/cascade_pinn/sumo/netconvert_validation.py": netconvert_validation,
        "src/cascade_pinn/sumo/route_xml_v05.py": route_xml_v05,
        "src/cascade_pinn/sumo/server_runtime_attestation_v05.py": (
            server_runtime_attestation_v05
        ),
        "src/cascade_pinn/sumo/server_runtime_v05.py": server_runtime_v05,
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
        f"dbsv01-{_now_compact()}-{commit[:12]}-{uuid.uuid4().hex[:24]}"
    )
    _strict_id(run_id, name="run_id")
    run_dir = runtime_operator._outside_repository(
        state_root / "zero-step-microgates" / "runs" / run_id, repo
    )
    _revalidate_exact_state(
        runtime_operator, repo=repo, state_root=state_root, expected=state_authority
    )
    _revalidate_controls(**controls)
    run_dir.mkdir(parents=True, exist_ok=False)
    attempts_dir = run_dir / "attempts"
    failures_dir = attempts_dir / "failures"
    receipts_dir = run_dir / "receipts"
    fixtures_dir = run_dir / "fixtures"
    deployment_dir = run_dir / "deployment"
    for directory in (
        attempts_dir,
        failures_dir,
        receipts_dir,
        fixtures_dir,
        deployment_dir,
    ):
        directory.mkdir()
    _revalidate_exact_state(
        runtime_operator, repo=repo, state_root=state_root, expected=state_authority
    )
    _revalidate_controls(**controls)
    collector_raw = source_records[COLLECTOR_RELATIVE_PATH]["raw"]
    collector_path = deployment_dir / Path(COLLECTOR_RELATIVE_PATH).name
    _write_durable(collector_path, collector_raw)
    db_sv01_v05._COLLECTOR_SOURCE_PATH = collector_path
    _revalidate_controls(**controls)
    collector_sha256 = _sha256(collector_raw)
    local_receipts: dict[str, tuple[bytes, Any]] = {}
    session_records: dict[str, list[dict[str, Any]]] = {}
    fixture_records: dict[str, dict[str, Any]] = {}
    fixture_tars: dict[str, Path] = {}

    def persist_local_acceptance_failure(
        *,
        role_id: str,
        stage: str,
        error: Exception,
        attempt_path: Path,
        attempt_raw: bytes | None,
        final_path: Path,
        final_write_completed: bool,
        sessions: list[dict[str, Any]],
    ) -> None:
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
        try:
            _revalidate_controls(**controls)
        except Exception as revalidation_error:
            operation_errors.append(
                error_record(
                    "local_acceptance_failure_revalidation",
                    revalidation_error,
                )
            )
        if attempt_raw is None:
            try:
                attempt_raw = _regular_bytes(
                    attempt_path,
                    name="DB-SV01 rejected attempt",
                    maximum=MAX_STDOUT_BYTES,
                    allow_empty=True,
                )
            except Exception as read_error:
                operation_errors.append(
                    error_record("local_acceptance_attempt_read", read_error)
                )
        attempt_artifact = {
            "available": attempt_raw is not None,
            "byte_count": None if attempt_raw is None else len(attempt_raw),
            "file": None,
            "persisted": False,
            "sha256": None if attempt_raw is None else _sha256(attempt_raw),
        }
        if attempt_raw is not None:
            attempt_name = f"{role_id}.local_acceptance_attempt.json"
            try:
                _write_durable(failures_dir / attempt_name, attempt_raw)
            except Exception as persistence_error:
                persistence_errors.append(
                    error_record("local_acceptance_attempt", persistence_error)
                )
            else:
                attempt_artifact["file"] = attempt_name
                attempt_artifact["persisted"] = True
        final_raw: bytes | None = None
        final_entry_present = final_path.exists() or final_path.is_symlink()
        if final_entry_present:
            try:
                final_raw = _regular_bytes(
                    final_path,
                    name="DB-SV01 final receipt after local rejection",
                    maximum=MAX_STDOUT_BYTES,
                    allow_empty=True,
                )
            except Exception as read_error:
                operation_errors.append(
                    error_record("local_acceptance_final_read", read_error)
                )
        final_forensic_name: str | None = None
        final_forensic_persisted = False
        if final_raw is not None:
            final_forensic_name = f"{role_id}.local_acceptance_final.json"
            try:
                _write_durable(failures_dir / final_forensic_name, final_raw)
            except Exception as persistence_error:
                persistence_errors.append(
                    error_record("local_acceptance_final", persistence_error)
                )
            else:
                final_forensic_persisted = True
        final_artifact = {
            "available": final_raw is not None,
            "byte_count": None if final_raw is None else len(final_raw),
            "file": (
                None
                if final_raw is None
                else final_path.relative_to(run_dir).as_posix()
            ),
            "forensic_file": final_forensic_name,
            "forensic_persisted": final_forensic_persisted,
            "matches_attempt": (
                final_raw is not None
                and attempt_raw is not None
                and final_raw == attempt_raw
            ),
            "persisted": (
                final_write_completed
                and final_raw is not None
                and attempt_raw is not None
                and final_raw == attempt_raw
            ),
            "sha256": None if final_raw is None else _sha256(final_raw),
        }
        try:
            _revalidate_controls(**controls)
        except Exception as revalidation_error:
            operation_errors.append(
                error_record(
                    "local_acceptance_failure_final_revalidation",
                    revalidation_error,
                )
            )
        diagnostics_complete = (
            attempt_artifact["persisted"] is True and not persistence_errors
            and (
                not final_entry_present
                or (
                    final_raw is not None
                    and final_forensic_persisted
                )
            )
        )
        failure_record = {
            "artifacts": {
                "attempt": attempt_artifact,
                "final": final_artifact,
            },
            "operation_errors": operation_errors,
            "persistence_errors": persistence_errors,
            "reason": "local_production_acceptance_failed",
            "role_id": role_id,
            "run_id": run_id,
            "schema_version": LOCAL_ACCEPTANCE_FAILURE_SCHEMA_VERSION,
            "sessions": sessions,
            "stage": stage,
            "status": (
                "LOCAL_ACCEPTANCE_FAILURE_DIAGNOSTICS_PERSISTED"
                if diagnostics_complete
                else "PARTIAL_LOCAL_ACCEPTANCE_FAILURE_DIAGNOSTICS_PERSISTED"
            ),
        }
        manifest_path = failures_dir / f"{role_id}.failure.json"
        if manifest_path.exists() or manifest_path.is_symlink():
            raise OperatorError("DB-SV01 role failure manifest already exists")
        _write_durable(manifest_path, _canonical_json(failure_record))

    def revalidate_final_receipts() -> None:
        _revalidate_controls(**controls)
        for accepted_role, (expected_raw, _verified) in local_receipts.items():
            final_path = receipts_dir / f"{accepted_role}.json"
            observed_raw = _durable_existing_bytes(
                final_path,
                name=f"accepted DB-SV01 {accepted_role} final receipt",
                maximum=MAX_STDOUT_BYTES,
            )
            if observed_raw != expected_raw:
                raise OperatorError(
                    f"DB-SV01 {accepted_role} final receipt drifted"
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
        diagnostics_complete = bool(local_receipts)
        for accepted_role, (expected_raw, verified) in local_receipts.items():
            expected_name = f"campaign.{accepted_role}.accepted.json"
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
            final_path = receipts_dir / f"{accepted_role}.json"
            final_entry_present = final_path.exists() or final_path.is_symlink()
            observed_raw: bytes | None = None
            if final_entry_present:
                try:
                    observed_raw = _regular_bytes(
                        final_path,
                        name=f"failed campaign {accepted_role} final receipt",
                        maximum=MAX_STDOUT_BYTES,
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
                observed_name = f"campaign.{accepted_role}.observed_final.json"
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
            role_artifacts[accepted_role] = {
                "accepted": {
                    "byte_count": len(expected_raw),
                    "file": expected_name if expected_persisted else None,
                    "persisted": expected_persisted,
                    "sha256": _sha256(expected_raw),
                    "verified_artifact_sha256": verified.artifact_sha256,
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
        for artifact_name in ("paired_verdict.json", "operator_result.json"):
            artifact_path = run_dir / artifact_name
            artifact_raw: bytes | None = None
            if artifact_path.exists() or artifact_path.is_symlink():
                try:
                    artifact_raw = _regular_bytes(
                        artifact_path,
                        name=f"failed campaign {artifact_name}",
                        maximum=MAX_STDOUT_BYTES,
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
            "reason": "db_sv01_campaign_acceptance_failed",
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
                f"DB-SV01 campaign failed at {stage}; "
                "canonical diagnostics could not be persisted"
            ) from error
        raise OperatorError(f"DB-SV01 campaign failed at {stage}") from error

    def campaign_revalidate(stage: str) -> None:
        try:
            _revalidate_controls(**controls)
        except Exception as error:
            raise_campaign_failure(stage=stage, error=error)

    for role_id in (REFERENCE_ROLE_ID, COMPATIBILITY_ROLE_ID):
        _path, runtime_raw, runtime_value = runtime_roles[role_id]
        fixture_stage = "pre_fixture_revalidation"
        try:
            _revalidate_controls(**controls)
            fixture_stage = "fixture_build"
            fixture = db_sv01_v05.build_db_sv01_fixture(
                runtime_raw,
                deployment_raw,
                source_commit=commit,
                runtime_lock_raw=runtime_lock_raw,
            )
            fixture_stage = "fixture_tar"
            fixture_tar = fixtures_dir / f"{role_id}.tar"
            fixture_record = _tar_fixture(fixture_tar, fixture.files)
            fixture_record["fixture_manifest_sha256"] = fixture.manifest_sha256
            fixture_record["runtime_receipt_sha256"] = _sha256(runtime_raw)
            fixture_record["collector_source_sha256"] = collector_sha256
            fixture_records[role_id] = fixture_record
            fixture_tars[role_id] = fixture_tar
            fixture_stage = "post_fixture_revalidation"
            _revalidate_controls(**controls)
        except Exception as error:
            raise_campaign_failure(
                stage=f"{role_id}_{fixture_stage}",
                error=error,
            )

    for role_id in (REFERENCE_ROLE_ID, COMPATIBILITY_ROLE_ID):
        _path, runtime_raw, runtime_value = runtime_roles[role_id]
        fixture_tar = fixture_tars[role_id]
        local_receipt = attempts_dir / f"{role_id}.json"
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
                fixture_tar=fixture_tar,
                collector_path=collector_path,
                collector_source_sha256=collector_sha256,
                runtime_receipt=runtime_value,
                runtime_receipt_sha256=_sha256(runtime_raw),
                local_receipt=local_receipt,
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
        acceptance_stage = "post_remote_revalidation"
        receipt_raw: bytes | None = None
        final_path = receipts_dir / f"{role_id}.json"
        final_write_completed = False
        try:
            _revalidate_controls(**controls)
            acceptance_stage = "attempt_read"
            receipt_raw = _regular_bytes(
                local_receipt,
                name="DB-SV01 receipt",
                maximum=MAX_STDOUT_BYTES,
            )
            acceptance_stage = "production_verifier"
            verified = db_sv01_v05.verify_db_sv01_observation_bytes(
                receipt_raw,
                runtime_raw,
                deployment_raw,
                expected_run_id=run_id,
                source_commit=commit,
                runtime_lock_raw=runtime_lock_raw,
            )
            acceptance_stage = "post_verifier_revalidation"
            _revalidate_controls(**controls)
            acceptance_stage = "final_copy"
            _write_durable(final_path, receipt_raw)
            final_write_completed = True
            acceptance_stage = "post_final_copy_revalidation"
            _revalidate_controls(**controls)
            acceptance_stage = "post_final_copy_readback"
            final_raw = _durable_existing_bytes(
                final_path,
                name="accepted DB-SV01 final receipt",
                maximum=MAX_STDOUT_BYTES,
            )
            if final_raw != receipt_raw:
                raise OperatorError("DB-SV01 final receipt bytes drifted after copy")
        except Exception as error:
            try:
                persist_local_acceptance_failure(
                    role_id=role_id,
                    stage=acceptance_stage,
                    error=error,
                    attempt_path=local_receipt,
                    attempt_raw=receipt_raw,
                    final_path=final_path,
                    final_write_completed=final_write_completed,
                    sessions=session_records[role_id],
                )
            except Exception as persistence_error:
                raise_campaign_failure(
                    stage=f"{role_id}_{acceptance_stage}",
                    error=persistence_error,
                )
            raise_campaign_failure(
                stage=f"{role_id}_{acceptance_stage}",
                error=error,
            )
        assert receipt_raw is not None
        local_receipts[role_id] = (receipt_raw, verified)
        campaign_revalidate(f"{role_id}_post_acceptance_revalidation")
    campaign_stage = "pre_pair_final_receipt_revalidation"
    try:
        revalidate_final_receipts()
        campaign_stage = "pair_aggregation"
        paired = db_sv01_v05.aggregate_db_sv01_pair(
            local_receipts[REFERENCE_ROLE_ID][1],
            local_receipts[COMPATIBILITY_ROLE_ID][1],
        )
        campaign_stage = "post_pair_final_receipt_revalidation"
        revalidate_final_receipts()
        campaign_stage = "paired_verdict_serialization"
        paired_raw = paired.canonical_json_bytes()
        campaign_stage = "paired_verdict_prewrite_revalidation"
        _revalidate_controls(**controls)
        campaign_stage = "paired_verdict_persistence"
        _write_durable(run_dir / "paired_verdict.json", paired_raw)
        campaign_stage = "post_paired_verdict_revalidation"
        _revalidate_controls(**controls)
        observed_paired_raw = _durable_existing_bytes(
            run_dir / "paired_verdict.json",
            name="DB-SV01 paired verdict",
            maximum=MAX_STDOUT_BYTES,
        )
        if observed_paired_raw != paired_raw:
            raise OperatorError("DB-SV01 paired verdict drifted")
        campaign_stage = "pre_result_final_receipt_revalidation"
        revalidate_final_receipts()
        campaign_stage = "operator_result_serialization"
        result = {
            "controlled_source_snapshot_sha256": _source_snapshot_sha256(
                source_records
            ),
            "domain_scope": "road_transportation_network_only",
            "fixtures": fixture_records,
            "git_commit": commit,
            "gate_id": "DB-SV01",
            "paired_verdict_sha256": _sha256(paired_raw),
            "research_execution_authorized": False,
            "roles": {
                role: {
                    "artifact_sha256": verified.artifact_sha256,
                    "status": verified.status,
                }
                for role, (_raw, verified) in local_receipts.items()
            },
            "run_id": run_id,
            "runtime_state_binding": _runtime_state_binding(state_authority),
            "schema_version": SCHEMA_VERSION,
            "sessions": session_records,
            "status": paired.status,
            "traffic_process_started_on_servers": True,
            "simulation_step_called": False,
        }
        result_raw = _canonical_json(result)
        campaign_stage = "operator_result_prewrite_revalidation"
        _revalidate_controls(**controls)
        revalidate_final_receipts()
        campaign_stage = "operator_result_persistence"
        _write_durable(run_dir / "operator_result.json", result_raw)
        campaign_stage = "post_result_state_revalidation"
        _revalidate_exact_state(
            runtime_operator,
            repo=repo,
            state_root=state_root,
            expected=state_authority,
        )
        _revalidate_controls(**controls)
        campaign_stage = "final_authoritative_artifact_revalidation"
        revalidate_final_receipts()
        observed_paired_raw = _durable_existing_bytes(
            run_dir / "paired_verdict.json",
            name="DB-SV01 paired verdict",
            maximum=MAX_STDOUT_BYTES,
        )
        if observed_paired_raw != paired_raw:
            raise OperatorError("DB-SV01 paired verdict drifted")
        observed_result_raw = _durable_existing_bytes(
            run_dir / "operator_result.json",
            name="DB-SV01 operator result",
            maximum=MAX_STDOUT_BYTES,
        )
        if observed_result_raw != result_raw:
            raise OperatorError("DB-SV01 operator result drifted")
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
                f"DB-SV01 campaign failed at {campaign_stage}; "
                "canonical diagnostics could not be persisted"
            ) from error
        raise OperatorError(
            f"DB-SV01 campaign failed at {campaign_stage}"
        ) from error
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Execute or plan paired DB-SV01 zero-step capture."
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
                "gate_id": "DB-SV01",
                "network_connection_made": False,
                "required_roles": [REFERENCE_ROLE_ID, COMPATIBILITY_ROLE_ID],
                "schema_version": SCHEMA_VERSION,
                "simulation_step_called": False,
                "sumo_sessions_per_role": 12,
            }
        else:
            result = execute(arguments)
    except (OperatorError, OSError, ValueError) as error:
        print(f"DB-SV01 operator failed: {error}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(_canonical_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
