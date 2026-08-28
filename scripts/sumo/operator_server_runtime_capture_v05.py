#!/usr/bin/env python3
"""Local operator for controlled SUMO runtime-attestation captures.

The default operation is a read-only plan.  The explicit ``execute`` command
creates a commit-derived deployment, reserves never-reused identifiers and
sequences outside the repository, runs three fixed server roles through SSH
aliases, saves exact receipt bytes with exclusive durable writes, and invokes
the production receipt verifier.  No endpoint, login name, credential, or
caller-supplied remote command is accepted or persisted.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import io
import json
import os
import re
import secrets
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, NoReturn, Sequence


SCHEMA_VERSION = "T2-SUMO-RUNTIME-OPERATOR-v0.1.0"
MANIFEST_SCHEMA_VERSION = "T2-SUMO-RUNTIME-DEPLOYMENT-MANIFEST-v0.1.0"
CHAINED_RESERVATION_SCHEMA_VERSION = (
    "T2-SUMO-RUNTIME-SEQUENCE-RESERVATION-v0.2.0"
)
EXECUTION_RESULT_SCHEMA_VERSION = (
    "T2-SUMO-RUNTIME-EXECUTION-RESULT-v0.2.0"
)
TRANSFER_RESULT_SCHEMA_VERSION = "T2-SUMO-RUNTIME-TRANSFER-RESULT-v0.2.0"
CAPTURE_FAILURE_SCHEMA_VERSION = (
    "T2-SUMO-RUNTIME-CAPTURE-FAILURE-v0.1.0"
)
DEPLOYMENT_FAILURE_SCHEMA_VERSION = (
    "T2-SUMO-RUNTIME-DEPLOYMENT-FAILURE-v0.1.0"
)
DEPLOYMENT_CAMPAIGN_FAILURE_SCHEMA_VERSION = (
    "T2-SUMO-RUNTIME-DEPLOYMENT-CAMPAIGN-FAILURE-v0.1.0"
)
CAMPAIGN_FAILURE_SCHEMA_VERSION = (
    "T2-SUMO-RUNTIME-CAMPAIGN-FAILURE-v0.1.0"
)
DOMAIN_SCOPE = "road_transportation_network_only"
LOCK_RELATIVE_PATH = (
    "configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml"
)
COLLECTOR_RELATIVE_PATH = (
    "scripts/sumo/collect_server_runtime_attestation_v05.py"
)
WRAPPER_RELATIVE_PATH = (
    "scripts/sumo/remote_server_runtime_capture_wrapper_v05.py"
)
OPERATOR_RELATIVE_PATH = (
    "scripts/sumo/operator_server_runtime_capture_v05.py"
)
SERVER_RUNTIME_RELATIVE_PATH = "src/cascade_pinn/sumo/server_runtime_v05.py"
ATTESTATION_VERIFIER_RELATIVE_PATH = (
    "src/cascade_pinn/sumo/server_runtime_attestation_v05.py"
)
DEPLOYED_SOURCE_PATHS = (
    LOCK_RELATIVE_PATH,
    COLLECTOR_RELATIVE_PATH,
    WRAPPER_RELATIVE_PATH,
)
LOCAL_CONTROLLED_SOURCE_PATHS = (
    OPERATOR_RELATIVE_PATH,
    SERVER_RUNTIME_RELATIVE_PATH,
    ATTESTATION_VERIFIER_RELATIVE_PATH,
)
LOCAL_SOURCE_PATHS = DEPLOYED_SOURCE_PATHS + LOCAL_CONTROLLED_SOURCE_PATHS
REMOTE_BASE = ".naturepaper-pinn-st/runtime-attestation-v05"
MAX_RECEIPT_BYTES = 524288
MAX_STDOUT_BYTES = 2 << 20
MAX_STDERR_BYTES = 2 << 20
MAX_FAILURE_ERROR_CHARS = 1000
MAX_UNEXPECTED_CAMPAIGN_ENTRIES = 64
MAX_SEQUENCE = (1 << 63) - 1
MAX_SEQUENCE_LEDGER_ENTRIES = 4096
MAX_SEQUENCE_RESERVATION_BYTES = 16_384
SSH_POLICY_SCHEMA_VERSION = "T2-SUMO-RUNTIME-SSH-POLICY-v0.1.0"
POLICY_BINDING_SCHEMA_VERSION = "T2-SUMO-RUNTIME-POLICY-BINDING-v0.1.0"
STATE_LOCATOR_SCHEMA_VERSION = "T2-SUMO-RUNTIME-STATE-LOCATOR-v0.2.0"
SEQUENCE_NAMESPACE_SCHEMA_VERSION = (
    "T2-SUMO-RUNTIME-SEQUENCE-NAMESPACE-v0.1.0"
)
SEQUENCE_NAMESPACE_FILENAME = "sequence_namespace.json"
STATE_LOCATOR_FILENAME = "runtime-attestation-v05-state-locator.json"
STATE_HEAD_FILENAME = "runtime-attestation-v05-state-head.json"
STATE_HEAD_PENDING_FILENAME = "runtime-attestation-v05-state-head.pending.json"
STATE_LOCK_FILENAME = "runtime-attestation-v05-authority.lock"
STATE_FAULT_FILENAME = "runtime-attestation-v05-authority-fault.json"
STATE_FAULT_PENDING_FILENAME = (
    "runtime-attestation-v05-authority-fault.pending.json"
)
STATE_LOCATOR_STATUS = "BOUND_SINGLE_ROOT_NO_MIGRATION"
SEQUENCE_NAMESPACE_STATUS = "ACTIVE_SINGLE_PERSISTENT_NAMESPACE"
STATE_HEAD_SCHEMA_VERSION = "T2-SUMO-RUNTIME-STATE-HEAD-v0.1.0"
STATE_HEAD_STATUS = "ACTIVE_EXACT_LEDGER_HEAD"
STATE_LOCK_SCHEMA_VERSION = "T2-SUMO-RUNTIME-AUTHORITY-LOCK-v0.1.0"
STATE_LOCK_STATUS = "PERSISTENT_KERNEL_LOCK_ANCHOR"
STATE_FAULT_SCHEMA_VERSION = "T2-SUMO-RUNTIME-AUTHORITY-FAULT-v0.1.0"
STATE_FAULT_CLEAR_STATUS = "CLEAR_NO_FAULT_LATCH"
STATE_FAULT_LATCHED_STATUS = "LATCHED_MANUAL_REVIEW_REQUIRED"
_STATE_ROOT_BINDING_DOMAIN = b"T2-SUMO-RUNTIME-STATE-ROOT-PATH-v1\x00"
_LEDGER_INVENTORY_DOMAIN = b"T2-SUMO-RUNTIME-LEDGER-INVENTORY-v1\x00"
_CONTROL_PATH_BINDING_DOMAIN = b"T2-SUMO-RUNTIME-CONTROL-PATH-v1\x00"
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z", re.ASCII)
_HOST_KEY_ALGORITHM = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9@+._-]{0,127}\Z", re.ASCII
)
_SHA = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?\Z", re.ASCII)
_UTC_TIMESTAMP = re.compile(
    r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:"
    r"[0-9]{2}\.[0-9]{6}Z\Z",
    re.ASCII,
)
_SEQUENCE_FILE = re.compile(r"sequence-([0-9]{20})\.json\Z", re.ASCII)
_REMOTE_SUMMARY = re.compile(
    rb"^T2_OPERATOR_REMOTE_SUMMARY:(\{[^\r\n]+\})$", re.MULTILINE
)
_HOST_KEY = re.compile(
    rb"Server host key:\s+(\S+)\s+(SHA256:[A-Za-z0-9+/=]+)"
)
_AUTH_PUBLICKEY = re.compile(rb"Authenticated to .* using [\"']publickey[\"']")
_ROLE_ORDER = (
    (
        "GPU1_ISOLATED_SUMO_1_25_REFERENCE",
        "GPU1",
        "g1ref",
    ),
    (
        "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY",
        "GPU2",
        "g2compat",
    ),
    (
        "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE",
        "GPU2",
        "g2candidate",
    ),
)
_AUTHORITY_LOCK_CONTEXT: dict[str, Any] | None = None
_SSH_OPTIONS = (
    "-o", "BatchMode=yes",
    "-o", "PasswordAuthentication=no",
    "-o", "KbdInteractiveAuthentication=no",
    "-o", "ChallengeResponseAuthentication=no",
    "-o", "PreferredAuthentications=publickey",
    "-o", "PubkeyAuthentication=yes",
    "-o", "IdentitiesOnly=yes",
    "-o", "StrictHostKeyChecking=yes",
    "-o", "VerifyHostKeyDNS=no",
    "-o", "KnownHostsCommand=none",
    "-o", "RemoteCommand=none",
    "-o", "IdentityAgent=none",
    "-o", "PKCS11Provider=none",
    "-o", "SecurityKeyProvider=internal",
    "-o", "UpdateHostKeys=no",
    "-o", "GlobalKnownHostsFile=none",
    "-o", "ForwardAgent=no",
    "-o", "ForwardX11=no",
    "-o", "ClearAllForwardings=yes",
    "-o", "Tunnel=no",
    "-o", "SendEnv=none",
    "-o", "ControlMaster=no",
    "-o", "ControlPath=none",
    "-o", "ControlPersist=no",
    "-o", "RequestTTY=no",
    "-o", "PermitLocalCommand=no",
    "-o", "ProxyCommand=none",
    "-o", "ProxyJump=none",
    "-o", "ExitOnForwardFailure=yes",
)


class OperatorError(RuntimeError):
    """A local source, provenance, transport, or receipt check failed."""


class _TransportForensicError(OperatorError):
    """A transport failed while retaining bounded diagnostic attributes."""

    def __init__(
        self,
        message: str,
        *,
        failure_stage: str | None = None,
        return_code: int | None = None,
        stdout: bytes | None = None,
        stdout_overbound: bool = False,
        stderr: bytes | None = None,
        stderr_overbound: bool = False,
        timed_out: bool = False,
        prior_sessions: Sequence[dict[str, Any]] = (),
    ) -> None:
        super().__init__(message)
        self.failure_stage = failure_stage
        self.return_code = return_code
        self.stdout = stdout
        self.stdout_overbound = stdout_overbound
        self.stderr = stderr
        self.stderr_overbound = stderr_overbound
        self.timed_out = timed_out
        self.prior_sessions = list(prior_sessions)


class _BoundedProcessResult:
    """Result of a process whose two output streams were concurrently capped."""

    __slots__ = (
        "returncode",
        "stderr",
        "stderr_overbound",
        "stdout",
        "stdout_overbound",
        "timed_out",
    )

    def __init__(
        self,
        *,
        returncode: int,
        stdout: bytes,
        stderr: bytes,
        stdout_overbound: bool,
        stderr_overbound: bool,
        timed_out: bool,
    ) -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.stdout_overbound = stdout_overbound
        self.stderr_overbound = stderr_overbound
        self.timed_out = timed_out


def _require_isolated_operator() -> None:
    if (
        sys.flags.isolated != 1
        or sys.flags.no_site != 1
        or sys.flags.dont_write_bytecode != 1
        or getattr(sys.flags, "safe_path", False) is not True
        or not os.path.isabs(sys.executable)
    ):
        raise OperatorError("formal operator requires Python -I -S -B")


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8", errors="strict")


def _now() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def _safe_id(value: str, name: str) -> str:
    if _ID.fullmatch(value) is None:
        raise OperatorError(f"{name} is not a safe identifier")
    return value


def _safe_git_environment(environment: dict[str, str] | None = None) -> dict[str, str]:
    source = dict(os.environ if environment is None else environment)
    dangerous = sorted(name for name in source if name.upper().startswith("GIT_"))
    if dangerous:
        raise OperatorError("caller Git environment is forbidden")
    clean = dict(source)
    clean["GIT_CONFIG_NOSYSTEM"] = "1"
    clean["GIT_CONFIG_GLOBAL"] = os.devnull
    clean["GIT_NO_REPLACE_OBJECTS"] = "1"
    clean["LC_ALL"] = "C"
    return clean


def _run_bounded_process(
    command: Sequence[str],
    *,
    environment: dict[str, str],
    timeout_seconds: float,
    stdout_limit: int,
    stderr_limit: int,
) -> _BoundedProcessResult:
    """Run a child with concurrent hard caps on both captured streams."""

    if (
        not command
        or timeout_seconds <= 0
        or stdout_limit < 0
        or stderr_limit < 0
    ):
        raise OperatorError("bounded process parameters are invalid")
    try:
        process = subprocess.Popen(
            list(command),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise _TransportForensicError("bounded process launch failed") from error
    if process.stdout is None or process.stderr is None:
        try:
            process.kill()
        except OSError:
            pass
        try:
            process.wait(timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
        raise OperatorError("bounded process pipes are unavailable")

    stop_event = threading.Event()
    stdout_buffer = bytearray()
    stderr_buffer = bytearray()
    stream_state: dict[str, Any] = {
        "stderr_error": None,
        "stderr_overbound": False,
        "stdout_error": None,
        "stdout_overbound": False,
    }

    def reader(
        stream: Any,
        buffer: bytearray,
        limit: int,
        name: str,
    ) -> None:
        try:
            while True:
                remaining = limit + 1 - len(buffer)
                if remaining <= 0:
                    stream_state[f"{name}_overbound"] = True
                    stop_event.set()
                    return
                chunk = stream.read(min(65536, remaining))
                if not chunk:
                    return
                if type(chunk) is not bytes:
                    raise OperatorError("bounded process stream is not bytes")
                buffer.extend(chunk)
                if len(buffer) > limit:
                    stream_state[f"{name}_overbound"] = True
                    stop_event.set()
                    return
        except BaseException as error:
            stream_state[f"{name}_error"] = error
            stop_event.set()
        finally:
            try:
                stream.close()
            except OSError:
                pass

    stdout_thread = threading.Thread(
        target=reader,
        args=(process.stdout, stdout_buffer, stdout_limit, "stdout"),
        daemon=True,
        name="runtime-stdout-capture",
    )
    stderr_thread = threading.Thread(
        target=reader,
        args=(process.stderr, stderr_buffer, stderr_limit, "stderr"),
        daemon=True,
        name="runtime-stderr-capture",
    )
    started_threads: list[threading.Thread] = []
    try:
        stdout_thread.start()
        started_threads.append(stdout_thread)
        stderr_thread.start()
        started_threads.append(stderr_thread)
    except BaseException as error:
        try:
            process.kill()
        except OSError:
            pass
        try:
            process.wait(timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
        for thread in started_threads:
            thread.join(timeout=10)
        raise _TransportForensicError(
            "bounded process stream reader could not start",
            stdout=bytes(stdout_buffer),
            stderr=bytes(stderr_buffer),
        ) from error
    deadline = time.monotonic() + timeout_seconds
    timed_out = False
    terminated = False
    while process.poll() is None:
        if stop_event.is_set():
            terminated = True
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timed_out = True
            terminated = True
            break
        stop_event.wait(min(0.01, remaining))
    if terminated:
        try:
            process.kill()
        except OSError:
            pass
    try:
        return_code = process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except OSError:
            pass
        try:
            return_code = process.wait(timeout=10)
        except (OSError, subprocess.SubprocessError) as final_error:
            raise _TransportForensicError(
                "bounded process could not be reaped",
                stdout=bytes(stdout_buffer),
                stdout_overbound=bool(stream_state["stdout_overbound"]),
                stderr=bytes(stderr_buffer),
                stderr_overbound=bool(stream_state["stderr_overbound"]),
                timed_out=timed_out,
            ) from final_error
    except (OSError, subprocess.SubprocessError) as error:
        try:
            process.kill()
        except OSError:
            pass
        raise _TransportForensicError(
            "bounded process wait failed",
            stdout=bytes(stdout_buffer),
            stdout_overbound=bool(stream_state["stdout_overbound"]),
            stderr=bytes(stderr_buffer),
            stderr_overbound=bool(stream_state["stderr_overbound"]),
            timed_out=timed_out,
        ) from error
    stdout_thread.join(timeout=10)
    stderr_thread.join(timeout=10)
    if stdout_thread.is_alive() or stderr_thread.is_alive():
        raise _TransportForensicError(
            "bounded process stream readers did not terminate",
            return_code=return_code,
            stdout=bytes(stdout_buffer),
            stdout_overbound=bool(stream_state["stdout_overbound"]),
            stderr=bytes(stderr_buffer),
            stderr_overbound=bool(stream_state["stderr_overbound"]),
            timed_out=timed_out,
        )
    reader_error = stream_state["stdout_error"] or stream_state["stderr_error"]
    if reader_error is not None:
        raise _TransportForensicError(
            "bounded process stream reader failed",
            return_code=return_code,
            stdout=bytes(stdout_buffer),
            stdout_overbound=bool(stream_state["stdout_overbound"]),
            stderr=bytes(stderr_buffer),
            stderr_overbound=bool(stream_state["stderr_overbound"]),
            timed_out=timed_out,
        ) from reader_error
    return _BoundedProcessResult(
        returncode=return_code,
        stdout=bytes(stdout_buffer),
        stderr=bytes(stderr_buffer),
        stdout_overbound=bool(stream_state["stdout_overbound"]),
        stderr_overbound=bool(stream_state["stderr_overbound"]),
        timed_out=timed_out,
    )


def _run_git(
    repo: Path,
    arguments: Sequence[str],
    *,
    git_executable: Path,
    binary: bool = False,
) -> bytes:
    command = [
        str(git_executable),
        "--no-replace-objects",
        "-c",
        "core.quotePath=false",
        "-C",
        str(repo),
        *arguments,
    ]
    try:
        result = subprocess.run(
            command,
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=_safe_git_environment(),
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise OperatorError("Git source query failed") from error
    if result.returncode != 0 or len(result.stderr) > MAX_STDERR_BYTES:
        raise OperatorError("Git source query did not complete")
    if not binary and b"\x00" in result.stdout:
        raise OperatorError("Git text query returned a NUL byte")
    return result.stdout


def _repository_snapshot(
    repo: Path, *, git_executable: Path
) -> tuple[str, dict[str, dict[str, Any]]]:
    _safe_git_environment()
    root = Path(os.path.abspath(repo))
    if not root.is_dir() or root.is_symlink():
        raise OperatorError("repository root is unavailable")
    top = _run_git(
        root,
        ("rev-parse", "--show-toplevel"),
        git_executable=git_executable,
    ).decode("utf-8").strip()
    if os.path.realpath(top) != os.path.realpath(root):
        raise OperatorError("requested directory is not the repository root")
    status = _run_git(
        root,
        ("status", "--porcelain=v1", "--untracked-files=all"),
        git_executable=git_executable,
    )
    if status != b"":
        raise OperatorError("formal source requires a clean working tree")
    commit = _run_git(
        root,
        ("rev-parse", "--verify", "HEAD^{commit}"),
        git_executable=git_executable,
    )\
        .decode("ascii", errors="strict").strip()
    if _COMMIT.fullmatch(commit) is None:
        raise OperatorError("HEAD is not a full frozen commit identifier")
    records: dict[str, dict[str, Any]] = {}
    for relative in LOCAL_SOURCE_PATHS:
        tree = _run_git(
            root,
            ("ls-tree", commit, "--", relative),
            git_executable=git_executable,
        )\
            .decode("utf-8", errors="strict").strip()
        match = re.fullmatch(
            r"(100644|100755) blob ([0-9a-f]{40}(?:[0-9a-f]{24})?)\t(.+)",
            tree,
        )
        if match is None or match.group(3) != relative:
            raise OperatorError("frozen source path is absent or not a regular blob")
        raw = _run_git(
            root,
            ("cat-file", "blob", f"{commit}:{relative}"),
            git_executable=git_executable,
            binary=True,
        )
        worktree = root / relative
        if worktree.is_symlink() or not worktree.is_file() or worktree.read_bytes() != raw:
            raise OperatorError("working-tree source differs from the commit object")
        records[relative] = {
            "byte_count": len(raw),
            "git_mode": match.group(1),
            "path": relative,
            "raw": raw,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    executed = Path(os.path.abspath(__file__))
    expected_operator = root / OPERATOR_RELATIVE_PATH
    if (
        executed.is_symlink()
        or _is_reparse_stat(os.lstat(executed))
        or os.path.realpath(executed) != os.path.realpath(expected_operator)
        or executed.read_bytes() != records[OPERATOR_RELATIVE_PATH]["raw"]
    ):
        raise OperatorError("executing operator bytes differ from the HEAD blob")
    return commit, records


def _bundle_bytes(records: dict[str, dict[str, Any]]) -> bytes:
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for relative in sorted(DEPLOYED_SOURCE_PATHS):
            record = records[relative]
            info = tarfile.TarInfo(relative)
            info.size = record["byte_count"]
            info.mode = 0o755 if record["git_mode"] == "100755" else 0o644
            info.mtime = 0
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            archive.addfile(info, io.BytesIO(record["raw"]))
    return stream.getvalue()


def _deployment_manifest(
    commit: str,
    run_id: str,
    records: dict[str, dict[str, Any]],
    bundle: bytes,
) -> dict[str, Any]:
    return {
        "bundle": {
            "byte_count": len(bundle),
            "relative_path": "source.tar",
            "sha256": hashlib.sha256(bundle).hexdigest(),
        },
        "files": [
            {
                name: record[name]
                for name in ("byte_count", "git_mode", "path", "sha256")
            }
            for relative in sorted(DEPLOYED_SOURCE_PATHS)
            for record in (records[relative],)
        ],
        "git_commit": commit,
        "operator_controlled_sources": [
            {
                name: record[name]
                for name in ("byte_count", "git_mode", "path", "sha256")
            }
            for relative in sorted(LOCAL_CONTROLLED_SOURCE_PATHS)
            for record in (records[relative],)
        ],
        "run_id": run_id,
        "schema_version": MANIFEST_SCHEMA_VERSION,
    }


def _fsync_parent(path: Path) -> None:
    if os.name == "nt":
        return
    descriptor = os.open(
        path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    )
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _write_exclusive(
    path: Path,
    raw: bytes,
    *,
    retain_on_failure: bool = False,
) -> None:
    target = Path(os.path.abspath(path))
    if not target.parent.is_dir() or target.parent.is_symlink():
        raise OperatorError("exclusive output parent is unavailable")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = -1
    created = False
    try:
        descriptor = os.open(target, flags, 0o600)
        created = True
        offset = 0
        while offset < len(raw):
            count = os.write(descriptor, raw[offset:])
            if count <= 0:
                raise OperatorError("exclusive write made no progress")
            offset += count
        os.fsync(descriptor)
        os.close(descriptor)
        descriptor = -1
        _fsync_parent(target)
        if target.read_bytes() != raw:
            raise OperatorError("exclusive output readback differs")
    except BaseException:
        if descriptor >= 0:
            os.close(descriptor)
        if created and not retain_on_failure:
            try:
                os.unlink(target)
            except OSError:
                pass
        raise


def _bounded_error_record(stage: str, error: BaseException) -> dict[str, Any]:
    message = str(error).encode(
        "utf-8", errors="backslashreplace"
    ).decode("utf-8", errors="strict")
    truncated = len(message) > MAX_FAILURE_ERROR_CHARS
    if truncated:
        message = message[:MAX_FAILURE_ERROR_CHARS]
    return {
        "error_type": type(error).__name__,
        "message": message,
        "message_truncated": truncated,
        "stage": stage,
    }


def _failure_directory(run_directory: Path) -> Path:
    target = run_directory / "failures"
    try:
        target.mkdir(exist_ok=True)
    except OSError as error:
        raise OperatorError("failure evidence directory is unavailable") from error
    metadata = os.lstat(target)
    if target.is_symlink() or _is_reparse_stat(metadata) or not target.is_dir():
        raise OperatorError("failure evidence directory is not controlled")
    return target


def _persist_failure_bytes(
    failure_directory: Path,
    filename: str,
    raw: bytes | None,
    *,
    maximum: int,
    stage: str,
    secondary_errors: list[dict[str, Any]],
    byte_count_hint: int | None = None,
    overbound: bool = False,
) -> dict[str, Any]:
    available = raw is not None or byte_count_hint is not None
    observed_byte_count = len(raw) if raw is not None else byte_count_hint
    truncated = overbound or (
        observed_byte_count is not None and observed_byte_count > maximum
    )
    prefix = raw[:maximum] if raw is not None else None
    bounded = observed_byte_count is not None and not truncated
    record: dict[str, Any] = {
        "available": available,
        "bounded": bounded if available else None,
        "byte_count": observed_byte_count if not truncated else None,
        "captured_prefix_byte_count": len(prefix) if prefix is not None else None,
        "file": None,
        "observed_byte_count_at_least": (
            max(maximum + 1, observed_byte_count or 0)
            if truncated
            else None
        ),
        "persisted": False,
        "sha256": hashlib.sha256(prefix).hexdigest() if prefix is not None else None,
        "truncated": truncated,
    }
    if prefix is None:
        if available and truncated:
            secondary_errors.append(
                _bounded_error_record(
                    stage,
                    OperatorError("forensic artifact exceeds its byte cap"),
                )
            )
        return record
    if truncated:
        secondary_errors.append(
            _bounded_error_record(
                stage,
                OperatorError(
                    "forensic artifact exceeded its byte cap; prefix retained"
                ),
            )
        )
    target = failure_directory / filename
    try:
        _write_exclusive(target, prefix)
    except BaseException as error:
        secondary_errors.append(_bounded_error_record(stage, error))
    else:
        record["file"] = target.name
        record["persisted"] = True
    return record


def _observe_failure_file(
    path: Path,
    *,
    maximum: int,
    stage: str,
    secondary_errors: list[dict[str, Any]],
    expected_raw: bytes | None = None,
    durable: bool = False,
) -> tuple[bytes | None, dict[str, Any]]:
    record: dict[str, Any] = {
        "available": False,
        "bounded": None,
        "byte_count": None,
        "file": path.name,
        "persisted": False,
        "sha256": None,
    }
    try:
        before = path.lstat()
    except FileNotFoundError:
        return None, record
    except OSError as error:
        secondary_errors.append(_bounded_error_record(stage, error))
        return None, record
    record["available"] = True
    record["byte_count"] = before.st_size
    record["bounded"] = 0 <= before.st_size <= maximum
    if (
        path.is_symlink()
        or _is_reparse_stat(before)
        or not stat.S_ISREG(before.st_mode)
        or record["bounded"] is not True
    ):
        secondary_errors.append(
            _bounded_error_record(
                stage,
                OperatorError("forensic file is not a bounded regular file"),
            )
        )
        return None, record
    def signature(item: os.stat_result) -> tuple[int, ...]:
        return (
            item.st_dev,
            item.st_ino,
            item.st_mode,
            item.st_size,
            item.st_mtime_ns,
            item.st_ctime_ns,
            getattr(item, "st_file_attributes", 0),
        )

    def path_identity(item: os.stat_result) -> tuple[int, ...]:
        return (
            item.st_dev,
            item.st_ino,
            item.st_mode,
            item.st_size,
            getattr(item, "st_file_attributes", 0),
        )
    flags = os.O_RDONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = -1
    try:
        descriptor = os.open(path, flags)
        opened = os.fstat(descriptor)
        if (
            path_identity(before) != path_identity(opened)
            or not stat.S_ISREG(opened.st_mode)
            or _is_reparse_stat(opened)
            or not 0 <= opened.st_size <= maximum
        ):
            raise OperatorError("forensic file identity changed before readback")
        chunks: list[bytes] = []
        observed = 0
        while True:
            chunk = os.read(
                descriptor,
                min(1 << 20, maximum + 1 - observed),
            )
            if not chunk:
                break
            chunks.append(chunk)
            observed += len(chunk)
            if observed > maximum:
                raise OperatorError("forensic file exceeds its byte cap")
        after = os.fstat(descriptor)
        raw = b"".join(chunks)
    except BaseException as error:
        secondary_errors.append(_bounded_error_record(stage, error))
        return None, record
    finally:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except BaseException as error:
                secondary_errors.append(
                    _bounded_error_record(f"{stage}_close", error)
                )
    if len(raw) != opened.st_size or signature(opened) != signature(after):
        secondary_errors.append(
            _bounded_error_record(
                stage,
                OperatorError("forensic file changed during readback"),
            )
        )
        return None, record
    record["sha256"] = hashlib.sha256(raw).hexdigest()
    record["persisted"] = durable and (
        expected_raw is None or raw == expected_raw
    )
    return raw, record


def _outside_repository(path: Path, repo: Path) -> Path:
    value = Path(os.path.abspath(path))
    repository = Path(os.path.abspath(repo))
    value_real = Path(os.path.realpath(value))
    repository_real = Path(os.path.realpath(repository))
    try:
        common = os.path.commonpath((str(value_real), str(repository_real)))
    except ValueError:
        common = ""
    if common == str(repository_real):
        raise OperatorError("operator state must be outside the repository")
    for candidate in (value, *value.parents):
        if candidate.exists():
            metadata = os.lstat(candidate)
            if candidate.is_symlink() or _is_reparse_stat(metadata):
                raise OperatorError(
                    "controlled local path contains a symlink or reparse point"
                )
    return value


def _is_reparse_stat(value: os.stat_result | object) -> bool:
    attributes = getattr(value, "st_file_attributes", 0)
    marker = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attributes & marker)


def _regular_nofollow_snapshot(
    path: Path,
    *,
    repo: Path,
    maximum_bytes: int = 1 << 20,
) -> dict[str, Any]:
    target = _outside_repository(path, repo)
    flags = os.O_RDONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(target, flags)
    except OSError as error:
        raise OperatorError("controlled policy file cannot be opened") from error
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or _is_reparse_stat(before)
            or before.st_size < 1
            or before.st_size > maximum_bytes
        ):
            raise OperatorError("controlled policy file is not a bounded regular file")
        chunks = []
        observed = 0
        while True:
            chunk = os.read(descriptor, min(1 << 20, maximum_bytes + 1 - observed))
            if not chunk:
                break
            chunks.append(chunk)
            observed += len(chunk)
            if observed > maximum_bytes:
                raise OperatorError("controlled policy file exceeds its byte cap")
        after = os.fstat(descriptor)
        signature = lambda item: (
            item.st_dev,
            item.st_ino,
            item.st_mode,
            item.st_size,
            item.st_mtime_ns,
            item.st_ctime_ns,
            getattr(item, "st_file_attributes", 0),
        )
        if signature(before) != signature(after) or observed != before.st_size:
            raise OperatorError("controlled policy file drifted during readback")
        raw = b"".join(chunks)
        return {
            "byte_count": len(raw),
            "realpath": os.path.realpath(target),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "raw": raw,
        }
    finally:
        os.close(descriptor)


def _assert_static_ssh_config(raw: bytes) -> None:
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeError as error:
        raise OperatorError("SSH config is not strict UTF-8") from error
    forbidden = {
        "addkeystoagent",
        "canonicaldomains",
        "canonicalizefallbacklocal",
        "canonicalizehostname",
        "canonicalizemaxdots",
        "canonicalizepermittedcnames",
        "certificatefile",
        "controlpath",
        "dynamicforward",
        "hostkeyalias",
        "include",
        "localforward",
        "match",
        "knownhostscommand",
        "remotecommand",
        "localcommand",
        "proxycommand",
        "proxyjump",
        "pkcs11provider",
        "remoteforward",
        "revokedhostkeys",
        "sendenv",
        "setenv",
        "tunnel",
        "tunneldevice",
    }
    for physical in text.splitlines():
        line = physical.split("#", 1)[0].strip()
        if not line:
            continue
        if "\\" in line:
            raise OperatorError("SSH config continuation/escape syntax is forbidden")
        try:
            tokens = shlex.split(line, posix=True)
        except ValueError as error:
            raise OperatorError("SSH config tokenization failed") from error
        if not tokens:
            continue
        directive = tokens[0].split("=", 1)[0].casefold()
        lowered = {item.casefold() for item in tokens}
        if (
            directive in forbidden
            or "exec" in lowered
            or any(item.startswith("exec=") for item in lowered)
        ):
            raise OperatorError("dynamic SSH config directive is forbidden")


def _policy_file_record(
    value: object,
    *,
    repo: Path,
    name: str,
    maximum_bytes: int = 1 << 20,
) -> dict[str, Any]:
    if (
        type(value) is not dict
        or set(value) != {"path", "sha256"}
        or type(value["path"]) is not str
        or not os.path.isabs(value["path"])
        or type(value["sha256"]) is not str
        or _SHA.fullmatch(value["sha256"]) is None
        or value["path"].casefold() == "none"
    ):
        raise OperatorError(f"{name} policy record is invalid")
    snapshot = _regular_nofollow_snapshot(
        Path(value["path"]), repo=repo, maximum_bytes=maximum_bytes
    )
    if snapshot["sha256"] != value["sha256"]:
        raise OperatorError(f"{name} bytes differ from the external policy")
    return {
        "expected_sha256": value["sha256"],
        "path": Path(value["path"]),
        "snapshot": snapshot,
    }


def _load_ssh_policy(repo: Path, manifest_path: Path) -> dict[str, Any]:
    manifest_snapshot = _regular_nofollow_snapshot(
        manifest_path, repo=repo, maximum_bytes=1 << 20
    )
    raw = manifest_snapshot["raw"]
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise OperatorError("SSH policy manifest JSON is invalid") from error
    if type(value) is not dict or _canonical_bytes(value) != raw:
        raise OperatorError("SSH policy manifest is not canonical JSON")
    if set(value) != {"clients", "schema_version", "slots"}:
        raise OperatorError("SSH policy manifest key set differs")
    if value["schema_version"] != SSH_POLICY_SCHEMA_VERSION:
        raise OperatorError("SSH policy manifest schema differs")
    clients_value = value["clients"]
    if type(clients_value) is not dict or set(clients_value) != {
        "git",
        "python",
        "scp",
        "ssh",
    }:
        raise OperatorError("controlled client registry differs")
    clients = {
        name: _policy_file_record(
            record, repo=repo, name=f"{name} client", maximum_bytes=1 << 28
        )
        for name, record in clients_value.items()
    }
    if os.path.realpath(sys.executable) != clients["python"]["snapshot"]["realpath"]:
        raise OperatorError("operator Python differs from the frozen client")
    slots_value = value["slots"]
    if type(slots_value) is not list or len(slots_value) != 2:
        raise OperatorError("exactly two SSH slots are required")
    slots: dict[str, dict[str, Any]] = {}
    for record in slots_value:
        if type(record) is not dict or set(record) != {
            "expected_host_key_algorithm",
            "expected_host_key_fingerprint",
            "identity_file",
            "known_hosts_file",
            "slot_id",
            "ssh_alias",
            "ssh_config",
        }:
            raise OperatorError("SSH slot record key set differs")
        slot_id = record["slot_id"]
        if slot_id not in ("GPU1", "GPU2") or slot_id in slots:
            raise OperatorError("SSH slot registry differs")
        alias = _safe_id(record["ssh_alias"], "SSH alias")
        algorithm = record["expected_host_key_algorithm"]
        fingerprint = record["expected_host_key_fingerprint"]
        if (
            type(algorithm) is not str
            or _HOST_KEY_ALGORITHM.fullmatch(algorithm) is None
            or type(fingerprint) is not str
            or re.fullmatch(r"SHA256:[A-Za-z0-9+/]{20,}={0,2}", fingerprint)
            is None
        ):
            raise OperatorError("expected host-key identity is invalid")
        config = _policy_file_record(
            record["ssh_config"], repo=repo, name="SSH config"
        )
        known = _policy_file_record(
            record["known_hosts_file"], repo=repo, name="known-hosts"
        )
        identity = _policy_file_record(
            record["identity_file"], repo=repo, name="identity file", maximum_bytes=1 << 24
        )
        _assert_static_ssh_config(config["snapshot"]["raw"])
        slots[slot_id] = {
            "alias": alias,
            "expected_host_key_algorithm": algorithm,
            "expected_host_key_fingerprint": fingerprint,
            "identity": identity,
            "known_hosts": known,
            "ssh_config": config,
        }
    if set(slots) != {"GPU1", "GPU2"}:
        raise OperatorError("GPU1/GPU2 SSH slots are incomplete")
    if slots["GPU1"]["alias"] == slots["GPU2"]["alias"]:
        raise OperatorError("GPU1/GPU2 SSH aliases must be distinct")
    if (
        slots["GPU1"]["expected_host_key_fingerprint"]
        == slots["GPU2"]["expected_host_key_fingerprint"]
    ):
        raise OperatorError("GPU1/GPU2 host-key fingerprints must be distinct")
    return {
        "clients": clients,
        "manifest": {
            "path": Path(os.path.abspath(manifest_path)),
            "snapshot": manifest_snapshot,
        },
        "slots": slots,
    }


def _revalidate_policy_snapshot(
    repo: Path, policy: dict[str, Any], slot_id: str
) -> None:
    records = [policy["manifest"], *policy["clients"].values()]
    slot = policy["slots"][slot_id]
    records.extend((slot["ssh_config"], slot["known_hosts"], slot["identity"]))
    _revalidate_frozen_records(repo, records)


def _revalidate_frozen_records(
    repo: Path, records: Sequence[dict[str, Any]]
) -> None:
    for record in records:
        try:
            observed = _regular_nofollow_snapshot(
                record["path"],
                repo=repo,
                maximum_bytes=max(record["snapshot"]["byte_count"], 1),
            )
        except OperatorError as error:
            raise OperatorError(
                "external SSH/client policy drifted during a session"
            ) from error
        if any(
            observed[name] != record["snapshot"][name]
            for name in ("byte_count", "realpath", "sha256")
        ):
            raise OperatorError("external SSH/client policy drifted during a session")


def _revalidate_all_policy_snapshots(
    repo: Path, policy: dict[str, Any]
) -> None:
    for slot_id in ("GPU1", "GPU2"):
        _revalidate_policy_snapshot(repo, policy, slot_id)


def _new_run_id(commit: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"rta-{stamp}-{commit[:12]}-{secrets.token_hex(12)}"


def _new_capture_id(label: str) -> str:
    return f"cap-{label}-{secrets.token_hex(16)}"


def _new_session_id() -> str:
    return f"ssh-{secrets.token_hex(16)}"


def _reserve_sequence(
    ledger: Path,
    *,
    repo: Path,
    state_authority: dict[str, Any],
    run_id: str,
    capture_id: str,
    role_id: str,
    commit: str,
    policy_binding_sha256: str,
) -> int:
    _require_authority_lock()
    _safe_id(run_id, "run_id")
    _safe_id(capture_id, "capture_id")
    if role_id not in {item[0] for item in _ROLE_ORDER}:
        raise OperatorError("sequence role is outside the frozen authority")
    if _COMMIT.fullmatch(commit) is None:
        raise OperatorError("sequence commit is invalid")
    if _SHA.fullmatch(policy_binding_sha256) is None:
        raise OperatorError("sequence policy binding is invalid")
    current = _revalidate_state_authority(
        repo, ledger.parent, state_authority
    )
    highest = current["high_water"]
    if highest >= min(MAX_SEQUENCE, MAX_SEQUENCE_LEDGER_ENTRIES):
        raise OperatorError("sequence ledger is saturated")
    sequence = highest + 1
    reservation = {
        "capture_id": capture_id,
        "capture_sequence": sequence,
        "git_commit": commit,
        "namespace_id": current["namespace_id"],
        "policy_binding_sha256": policy_binding_sha256,
        "previous_inventory": {
            "high_water": highest,
            "inventory_sha256": current["inventory_sha256"],
            "tail_sha256": current["tail_sha256"],
        },
        "reserved_at_utc": _now(),
        "role_id": role_id,
        "run_id": run_id,
        "schema_version": CHAINED_RESERVATION_SCHEMA_VERSION,
        "status": "RESERVED_NEVER_REUSE",
    }
    target = ledger / f"sequence-{sequence:020d}.json"
    try:
        _write_exclusive(
            target,
            _canonical_bytes(reservation),
            retain_on_failure=True,
        )
    except BaseException as error:
        if target.exists() or target.is_symlink():
            try:
                _latch_authority_fault(
                    stage="LEDGER_APPEND_WRITE_FAILED",
                    state_authority=current,
                )
            except BaseException as latch_error:
                raise OperatorError(
                    "ledger append failed and the fault latch also failed"
                ) from latch_error
        raise OperatorError("ledger append failed and was never recovered") from error
    try:
        observed_ledger = _validate_sequence_ledger(
            ledger,
            repo=repo,
            state_authority=current,
        )
    except BaseException:
        _fail_with_fault_latch(
            "ledger append validation failed",
            stage="LEDGER_APPEND_VALIDATION_FAILED",
            state_authority=current,
        )
    expected_head = _state_head_payload(
        locator_sha256=current["locator_sha256"],
        namespace_id=current["namespace_id"],
        state_root_binding_sha256=current["state_root_binding_sha256"],
        ledger=observed_ledger,
    )
    paths = _authority_control_paths()
    try:
        _replace_canonical_control_file(
            paths["head"],
            paths["head_pending"],
            _canonical_bytes(expected_head),
        )
    except BaseException as error:
        try:
            _latch_authority_fault(
                stage="HEAD_COMMIT_FAILED",
                state_authority=current,
            )
        except BaseException as latch_error:
            raise OperatorError(
                "head commit failed and the fault latch also failed"
            ) from latch_error
        raise OperatorError("head commit failed after durable ledger append") from error
    observed = _load_state_authority(repo, ledger.parent)
    if observed["reservations"][sequence - 1] != reservation:
        _fail_with_fault_latch(
            "sequence reservation readback differs",
            stage="LEDGER_APPEND_READBACK_FAILED",
            state_authority=observed,
        )
    state_authority.clear()
    state_authority.update(observed)
    return sequence


def _reserve_campaign(
    state_root: Path,
    commit: str,
    policy_binding_sha256: str,
    *,
    repo: Path,
    state_authority: dict[str, Any],
) -> dict[str, Any]:
    run_id = _new_run_id(commit)
    captures = []
    ledger = state_root / "ledger"
    for role_id, host_slot, label in _ROLE_ORDER:
        capture_id = _new_capture_id(label)
        sequence = _reserve_sequence(
            ledger,
            repo=repo,
            state_authority=state_authority,
            run_id=run_id,
            capture_id=capture_id,
            role_id=role_id,
            commit=commit,
            policy_binding_sha256=policy_binding_sha256,
        )
        captures.append(
            {
                "capture_id": capture_id,
                "capture_sequence": sequence,
                "host_slot": host_slot,
                "role_id": role_id,
            }
        )
    return {
        "captures": captures,
        "git_commit": commit,
        "policy_binding_sha256": policy_binding_sha256,
        "run_id": run_id,
        "schema_version": SCHEMA_VERSION,
    }


def _client_environment() -> dict[str, str]:
    environment = {"LC_ALL": "C"}
    names = ["SYSTEMROOT", "WINDIR"]
    if os.name == "nt":
        names.append("PROGRAMDATA")
    for name in names:
        if os.environ.get(name):
            environment[name] = os.environ[name]
    return environment


def _ssh_base(
    policy: dict[str, Any],
    slot_id: str,
    *,
    scp: bool = False,
    verbose: bool = False,
) -> list[str]:
    client = policy["clients"]["scp" if scp else "ssh"]["path"]
    config = policy["slots"][slot_id]["ssh_config"]["path"]
    command = [str(client), "-F", str(config), *_SSH_OPTIONS]
    if verbose:
        command.append("-v" if scp else "-vv")
    return command


def _validate_ssh_policy_once(
    repo: Path, policy: dict[str, Any], slot_id: str
) -> dict[str, Any]:
    slot = policy["slots"][slot_id]
    alias = slot["alias"]
    try:
        result = subprocess.run(
            [*_ssh_base(policy, slot_id), "-G", alias],
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=_client_environment(),
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise OperatorError("effective SSH policy query failed") from error
    if (
        result.returncode != 0
        or result.stderr != b""
        or len(result.stderr) > MAX_STDERR_BYTES
        or len(result.stdout) > MAX_STDERR_BYTES
    ):
        raise OperatorError("effective SSH policy query did not complete")
    values: dict[str, list[str]] = {}
    for line in result.stdout.decode("utf-8", errors="strict").splitlines():
        if " " not in line:
            continue
        key, value = line.split(" ", 1)
        values.setdefault(key.casefold(), []).append(value.strip())
    required = {
        "batchmode": {"yes"},
        "canonicalizehostname": {"no", "false"},
        "exitonforwardfailure": {"yes"},
        "passwordauthentication": {"no"},
        "kbdinteractiveauthentication": {"no"},
        "pubkeyauthentication": {"yes", "true"},
        "preferredauthentications": {"publickey"},
        "identitiesonly": {"yes"},
        "stricthostkeychecking": {"yes", "true"},
        "forwardagent": {"no"},
        "forwardx11": {"no"},
        "clearallforwardings": {"yes"},
        "verifyhostkeydns": {"no", "false"},
        "identityagent": {"none"},
        "securitykeyprovider": {"internal", "none"},
        "permitlocalcommand": {"no"},
        "controlmaster": {"no", "false"},
        "controlpersist": {"no", "false"},
        "globalknownhostsfile": {"none"},
        "requesttty": {"no", "false"},
        "tunnel": {"no", "false"},
        "updatehostkeys": {"no", "false"},
    }
    for key, accepted in required.items():
        if not values.get(key) or values[key][-1].casefold() not in accepted:
            raise OperatorError("effective SSH policy is not fail-closed")
    for key in (
        "controlpath",
        "knownhostscommand",
        "pkcs11provider",
        "remotecommand",
    ):
        normalized = [item.casefold() for item in values.get(key, [])]
        if normalized not in ([], ["none"]):
            raise OperatorError("omitted-none SSH policy is not fail-closed")
    for key in ("proxycommand", "proxyjump"):
        if values.get(key, ["none"])[-1].casefold() != "none":
            raise OperatorError("SSH proxying is forbidden")
    send_environment = [
        item.casefold()
        for value in values.get("sendenv", [])
        for item in value.split()
    ]
    externally_active = any(
        values.get(key)
        for key in (
            "certificatefile",
            "dynamicforward",
            "localforward",
            "remoteforward",
            "setenv",
        )
    )
    if send_environment != ["none"] or externally_active:
        raise OperatorError("SSH environment/certificate policy is not closed")
    known_hosts = [
        item
        for value in values.get("userknownhostsfile", [])
        for item in shlex.split(value, posix=os.name != "nt")
    ]
    identities = values.get("identityfile", [])
    if len(known_hosts) != 1 or len(identities) != 1:
        raise OperatorError("exactly one known-hosts and identity file are required")
    effective_known = os.path.realpath(
        os.path.expandvars(os.path.expanduser(known_hosts[0]))
    )
    effective_identity = os.path.realpath(
        os.path.expandvars(os.path.expanduser(identities[0]))
    )
    if (
        effective_known != slot["known_hosts"]["snapshot"]["realpath"]
        or effective_identity != slot["identity"]["snapshot"]["realpath"]
    ):
        raise OperatorError("effective SSH files differ from the slot policy")
    target_fields = []
    for key in ("hostname", "port", "user"):
        if len(values.get(key, [])) != 1:
            raise OperatorError("effective SSH target binding is incomplete")
        target_fields.append(values[key][0])
    return {
        "effective_policy_sha256": hashlib.sha256(result.stdout).hexdigest(),
        "expected_host_key_algorithm": slot["expected_host_key_algorithm"],
        "expected_host_key_fingerprint": slot["expected_host_key_fingerprint"],
        "identity_file_sha256": slot["identity"]["snapshot"]["sha256"],
        "known_hosts_sha256": slot["known_hosts"]["snapshot"]["sha256"],
        "ssh_config_sha256": slot["ssh_config"]["snapshot"]["sha256"],
        "ssh_policy_manifest_sha256": policy["manifest"]["snapshot"]["sha256"],
        "target_binding_sha256": hashlib.sha256(
            "\x00".join(target_fields).encode("utf-8", errors="strict")
        ).hexdigest(),
    }


def _validate_ssh_policy(
    repo: Path, policy: dict[str, Any], slot_id: str
) -> dict[str, Any]:
    _revalidate_policy_snapshot(repo, policy, slot_id)
    try:
        return _validate_ssh_policy_once(repo, policy, slot_id)
    finally:
        _revalidate_policy_snapshot(repo, policy, slot_id)


def _session_record(stderr: bytes, policy: dict[str, Any], session_id: str) -> dict[str, Any]:
    host_keys = _HOST_KEY.findall(stderr)
    if len(set(host_keys)) != 1 or _AUTH_PUBLICKEY.search(stderr) is None:
        raise OperatorError("SSH host-key/public-key session evidence is incomplete")
    algorithm, fingerprint = host_keys[0]
    algorithm_text = algorithm.decode("ascii", errors="strict")
    fingerprint_text = fingerprint.decode("ascii", errors="strict")
    if (
        algorithm_text != policy["expected_host_key_algorithm"]
        or fingerprint_text != policy["expected_host_key_fingerprint"]
    ):
        raise OperatorError("SSH session host key differs from the slot policy")
    return {
        **policy,
        "authentication_method": "publickey",
        "host_key_algorithm": algorithm_text,
        "host_key_fingerprint": fingerprint_text,
        "raw_stderr_sha256": hashlib.sha256(stderr).hexdigest(),
        "session_id": session_id,
    }


def _require_distinct_slot_targets(
    policies: dict[str, dict[str, Any]]
) -> None:
    if set(policies) != {"GPU1", "GPU2"}:
        raise OperatorError("effective GPU slot policy set differs")
    bindings = {
        slot_id: policies[slot_id].get("target_binding_sha256")
        for slot_id in ("GPU1", "GPU2")
    }
    if any(
        type(value) is not str or _SHA.fullmatch(value) is None
        for value in bindings.values()
    ):
        raise OperatorError("effective GPU slot target binding is invalid")
    if bindings["GPU1"] == bindings["GPU2"]:
        raise OperatorError("GPU1/GPU2 effective SSH targets must be distinct")


def _realpath_binding_sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="strict")).hexdigest()


def _policy_file_binding(record: dict[str, Any]) -> dict[str, Any]:
    snapshot = record["snapshot"]
    return {
        "byte_count": snapshot["byte_count"],
        "realpath_sha256": _realpath_binding_sha256(snapshot["realpath"]),
        "sha256": snapshot["sha256"],
    }


def _policy_binding(
    external_policy: dict[str, Any],
    effective_policies: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    _require_distinct_slot_targets(effective_policies)
    clients = [
        {
            "client_id": client_id,
            **_policy_file_binding(external_policy["clients"][client_id]),
        }
        for client_id in ("git", "python", "scp", "ssh")
    ]
    slots = []
    for slot_id in ("GPU1", "GPU2"):
        slot = external_policy["slots"][slot_id]
        effective = effective_policies[slot_id]
        expected = {
            "expected_host_key_algorithm": slot["expected_host_key_algorithm"],
            "expected_host_key_fingerprint": slot[
                "expected_host_key_fingerprint"
            ],
            "identity_file_sha256": slot["identity"]["snapshot"]["sha256"],
            "known_hosts_sha256": slot["known_hosts"]["snapshot"]["sha256"],
            "ssh_config_sha256": slot["ssh_config"]["snapshot"]["sha256"],
            "ssh_policy_manifest_sha256": external_policy["manifest"][
                "snapshot"
            ]["sha256"],
        }
        if any(effective.get(name) != value for name, value in expected.items()):
            raise OperatorError("effective SSH policy differs from frozen files")
        slots.append(
            {
                "effective_policy_sha256": effective[
                    "effective_policy_sha256"
                ],
                "expected_host_key_algorithm": slot[
                    "expected_host_key_algorithm"
                ],
                "expected_host_key_fingerprint": slot[
                    "expected_host_key_fingerprint"
                ],
                "identity_file": _policy_file_binding(slot["identity"]),
                "known_hosts_file": _policy_file_binding(slot["known_hosts"]),
                "slot_id": slot_id,
                "ssh_alias": slot["alias"],
                "ssh_config": _policy_file_binding(slot["ssh_config"]),
                "target_binding_sha256": effective["target_binding_sha256"],
            }
        )
    value = {
        "clients": clients,
        "schema_version": POLICY_BINDING_SCHEMA_VERSION,
        "slots": slots,
        "ssh_policy_manifest": _policy_file_binding(
            external_policy["manifest"]
        ),
    }
    _validate_policy_binding_shape(value)
    return value


def _validate_bound_file(value: object, name: str) -> None:
    if (
        type(value) is not dict
        or set(value) != {"byte_count", "realpath_sha256", "sha256"}
        or type(value["byte_count"]) is not int
        or value["byte_count"] < 1
        or type(value["realpath_sha256"]) is not str
        or _SHA.fullmatch(value["realpath_sha256"]) is None
        or type(value["sha256"]) is not str
        or _SHA.fullmatch(value["sha256"]) is None
    ):
        raise OperatorError(f"{name} binding is invalid")


def _validate_policy_binding_shape(value: object) -> None:
    if (
        type(value) is not dict
        or set(value)
        != {"clients", "schema_version", "slots", "ssh_policy_manifest"}
        or value["schema_version"] != POLICY_BINDING_SCHEMA_VERSION
    ):
        raise OperatorError("policy binding schema differs")
    _validate_bound_file(value["ssh_policy_manifest"], "policy manifest")
    clients = value["clients"]
    if type(clients) is not list or len(clients) != 4:
        raise OperatorError("policy client binding registry differs")
    for record, client_id in zip(clients, ("git", "python", "scp", "ssh")):
        if type(record) is not dict or set(record) != {
            "byte_count",
            "client_id",
            "realpath_sha256",
            "sha256",
        } or record["client_id"] != client_id:
            raise OperatorError("policy client binding record differs")
        _validate_bound_file(
            {name: record[name] for name in ("byte_count", "realpath_sha256", "sha256")},
            f"{client_id} client",
        )
    slots = value["slots"]
    if type(slots) is not list or len(slots) != 2:
        raise OperatorError("policy slot binding registry differs")
    aliases = []
    fingerprints = []
    targets = []
    for record, slot_id in zip(slots, ("GPU1", "GPU2")):
        if type(record) is not dict or set(record) != {
            "effective_policy_sha256",
            "expected_host_key_algorithm",
            "expected_host_key_fingerprint",
            "identity_file",
            "known_hosts_file",
            "slot_id",
            "ssh_alias",
            "ssh_config",
            "target_binding_sha256",
        } or record["slot_id"] != slot_id:
            raise OperatorError("policy slot binding record differs")
        alias = record["ssh_alias"]
        algorithm = record["expected_host_key_algorithm"]
        fingerprint = record["expected_host_key_fingerprint"]
        if (
            type(alias) is not str
            or _ID.fullmatch(alias) is None
            or type(algorithm) is not str
            or _HOST_KEY_ALGORITHM.fullmatch(algorithm) is None
            or type(fingerprint) is not str
            or re.fullmatch(r"SHA256:[A-Za-z0-9+/]{20,}={0,2}", fingerprint)
            is None
        ):
            raise OperatorError("policy slot host identity binding is invalid")
        for name in ("effective_policy_sha256", "target_binding_sha256"):
            if type(record[name]) is not str or _SHA.fullmatch(record[name]) is None:
                raise OperatorError("policy slot digest binding is invalid")
        for name in ("identity_file", "known_hosts_file", "ssh_config"):
            _validate_bound_file(record[name], f"{slot_id} {name}")
        aliases.append(alias)
        fingerprints.append(fingerprint)
        targets.append(record["target_binding_sha256"])
    if len(set(aliases)) != 2 or len(set(fingerprints)) != 2 or len(set(targets)) != 2:
        raise OperatorError("policy slot independence binding differs")


def _validate_recovery_policy_binding(
    stored_raw: bytes,
    stored: dict[str, Any],
    campaign: dict[str, Any],
    current: dict[str, Any],
) -> str:
    _validate_policy_binding_shape(stored)
    _validate_policy_binding_shape(current)
    digest = hashlib.sha256(stored_raw).hexdigest()
    if (
        campaign.get("policy_binding_sha256") != digest
        or stored != current
    ):
        raise OperatorError("recovery SSH/client policy differs from the campaign")
    return digest


def _run_ssh_text(
    repo: Path,
    external_policy: dict[str, Any],
    slot_id: str,
    remote_command: str,
    effective_policy: dict[str, Any],
) -> tuple[bytes, dict[str, Any]]:
    session_id = _new_session_id()
    alias = external_policy["slots"][slot_id]["alias"]
    _revalidate_policy_snapshot(repo, external_policy, slot_id)
    result: _BoundedProcessResult | None = None
    transport_error: _TransportForensicError | None = None
    try:
        result = _run_bounded_process(
            [
                *_ssh_base(external_policy, slot_id, verbose=True),
                alias,
                remote_command,
            ],
            environment=_client_environment(),
            timeout_seconds=120,
            stdout_limit=MAX_STDOUT_BYTES,
            stderr_limit=MAX_STDERR_BYTES,
        )
    except _TransportForensicError as error:
        transport_error = error
    except BaseException as error:
        transport_error = _TransportForensicError(
            "SSH bounded process failed"
        )
        transport_error.__cause__ = error
    try:
        _revalidate_policy_snapshot(repo, external_policy, slot_id)
    except BaseException as policy_error:
        if transport_error is None and result is None:
            raise
        raise _TransportForensicError(
            "SSH operation and policy revalidation failed",
            return_code=(
                result.returncode
                if result is not None
                else transport_error.return_code
            ),
            stdout=(result.stdout if result is not None else transport_error.stdout),
            stdout_overbound=(
                result.stdout_overbound
                if result is not None
                else transport_error.stdout_overbound
            ),
            stderr=(result.stderr if result is not None else transport_error.stderr),
            stderr_overbound=(
                result.stderr_overbound
                if result is not None
                else transport_error.stderr_overbound
            ),
            timed_out=(
                result.timed_out if result is not None else transport_error.timed_out
            ),
        ) from (transport_error or policy_error)
    if transport_error is not None:
        raise transport_error
    if result is None:
        raise OperatorError("SSH operation result is absent")
    if (
        result.timed_out
        or result.stdout_overbound
        or result.stderr_overbound
        or result.returncode != 0
    ):
        raise _TransportForensicError(
            "SSH operation did not complete",
            return_code=result.returncode,
            stdout=result.stdout,
            stdout_overbound=result.stdout_overbound,
            stderr=result.stderr,
            stderr_overbound=result.stderr_overbound,
            timed_out=result.timed_out,
        )
    try:
        session = _session_record(result.stderr, effective_policy, session_id)
    except BaseException as error:
        raise _TransportForensicError(
            "SSH operation session evidence failed",
            return_code=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        ) from error
    return result.stdout, session


def _remote_relative(run_id: str, commit: str) -> str:
    _safe_id(run_id, "run_id")
    if _COMMIT.fullmatch(commit) is None:
        raise OperatorError("commit identifier is invalid")
    return f"{REMOTE_BASE}/{run_id}/{commit}"


def _persist_deployment_failure(
    *,
    run_directory: Path,
    run_id: str,
    slot_id: str,
    stage: str,
    error: BaseException,
) -> None:
    failure_directory = _failure_directory(run_directory)
    observed_stdout = (
        error.stdout if isinstance(error, _TransportForensicError) else None
    )
    observed_stderr = (
        error.stderr if isinstance(error, _TransportForensicError) else None
    )
    observed_return_code = (
        error.return_code if isinstance(error, _TransportForensicError) else None
    )
    stdout_overbound = bool(
        getattr(error, "stdout_overbound", False)
    )
    stderr_overbound = bool(
        getattr(error, "stderr_overbound", False)
    )
    timed_out = bool(getattr(error, "timed_out", False))
    prior_sessions = list(getattr(error, "prior_sessions", ()))
    stdout = observed_stdout if type(observed_stdout) is bytes else None
    stderr = observed_stderr if type(observed_stderr) is bytes else None
    return_code = (
        observed_return_code
        if type(observed_return_code) is int
        and type(observed_return_code) is not bool
        else None
    )
    secondary_errors: list[dict[str, Any]] = []
    prefix = f"deployment-{slot_id}"
    artifacts = {
        "stdout": _persist_failure_bytes(
            failure_directory,
            f"{prefix}.stdout",
            stdout,
            maximum=MAX_STDOUT_BYTES,
            stage="deployment_failure_stdout_persistence",
            secondary_errors=secondary_errors,
            overbound=stdout_overbound,
        ),
        "stderr": _persist_failure_bytes(
            failure_directory,
            f"{prefix}.stderr",
            stderr,
            maximum=MAX_STDERR_BYTES,
            stage="deployment_failure_stderr_persistence",
            secondary_errors=secondary_errors,
            overbound=stderr_overbound,
        ),
    }
    complete = not secondary_errors and all(
        record["available"] is False or record["persisted"] is True
        for record in artifacts.values()
    )
    failure_record = {
        "artifacts": artifacts,
        "diagnostics_complete": complete,
        "domain_scope": DOMAIN_SCOPE,
        "host_slot": slot_id,
        "original_error": _bounded_error_record(stage, error),
        "return_code": return_code,
        "run_id": run_id,
        "schema_version": DEPLOYMENT_FAILURE_SCHEMA_VERSION,
        "secondary_errors": secondary_errors,
        "successful_prior_sessions": prior_sessions,
        "stage": stage,
        "status": (
            "DEPLOYMENT_FAILURE_DIAGNOSTICS_PERSISTED"
            if complete
            else "PARTIAL_DEPLOYMENT_FAILURE_DIAGNOSTICS_PERSISTED"
        ),
        "timed_out": timed_out,
    }
    try:
        _write_exclusive(
            failure_directory / f"{prefix}.failure.json",
            _canonical_bytes(failure_record),
        )
    except BaseException as persistence_error:
        raise OperatorError(
            "deployment failed and canonical diagnostics could not be persisted"
        ) from persistence_error


def _deploy_once(
    *,
    repo: Path,
    external_policy: dict[str, Any],
    slot_id: str,
    effective_policy: dict[str, Any],
    run_id: str,
    commit: str,
    bundle_path: Path,
    manifest_path: Path,
    bundle_sha256: str,
    manifest_sha256: str,
    source_records: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    alias = external_policy["slots"][slot_id]["alias"]
    relative = _remote_relative(run_id, commit)
    root = f"$HOME/{relative}"
    bootstrap = (
        "set -eu; umask 077; "
        f"BASE=\"$HOME/{REMOTE_BASE}\"; RUN=\"$BASE/{run_id}\"; "
        f"ROOT=\"{root}\"; /bin/mkdir -p -- \"$BASE\"; "
        "if [ ! -d \"$RUN\" ]; then /bin/mkdir -- \"$RUN\"; fi; "
        "/bin/mkdir -- \"$ROOT\"; "
        "/bin/mkdir -- \"$ROOT/receipts\" \"$ROOT/audits\""
    )
    try:
        _, bootstrap_session = _run_ssh_text(
            repo, external_policy, slot_id, bootstrap, effective_policy
        )
    except BaseException as error:
        raise _TransportForensicError(
            "deployment bootstrap failed",
            failure_stage="deployment_bootstrap",
            return_code=getattr(error, "return_code", None),
            stdout=getattr(error, "stdout", None),
            stdout_overbound=bool(getattr(error, "stdout_overbound", False)),
            stderr=getattr(error, "stderr", None),
            stderr_overbound=bool(getattr(error, "stderr_overbound", False)),
            timed_out=bool(getattr(error, "timed_out", False)),
        ) from error
    destination = f"{alias}:{relative}/"
    session_id = _new_session_id()
    _revalidate_policy_snapshot(repo, external_policy, slot_id)
    upload: _BoundedProcessResult | None = None
    upload_error: _TransportForensicError | None = None
    try:
        upload = _run_bounded_process(
            [
                *_ssh_base(
                    external_policy, slot_id, scp=True, verbose=True
                ),
                str(bundle_path),
                str(manifest_path),
                destination,
            ],
            environment=_client_environment(),
            timeout_seconds=120,
            stdout_limit=MAX_STDOUT_BYTES,
            stderr_limit=MAX_STDERR_BYTES,
        )
    except _TransportForensicError as error:
        upload_error = error
    except BaseException as error:
        upload_error = _TransportForensicError(
            "SCP bounded process failed"
        )
        upload_error.__cause__ = error
    try:
        _revalidate_policy_snapshot(repo, external_policy, slot_id)
    except BaseException as policy_error:
        upload_error = _TransportForensicError(
            "SCP deployment and policy revalidation failed",
            return_code=(
                upload.returncode
                if upload is not None
                else getattr(upload_error, "return_code", None)
            ),
            stdout=(
                upload.stdout
                if upload is not None
                else getattr(upload_error, "stdout", None)
            ),
            stdout_overbound=(
                upload.stdout_overbound
                if upload is not None
                else bool(getattr(upload_error, "stdout_overbound", False))
            ),
            stderr=(
                upload.stderr
                if upload is not None
                else getattr(upload_error, "stderr", None)
            ),
            stderr_overbound=(
                upload.stderr_overbound
                if upload is not None
                else bool(getattr(upload_error, "stderr_overbound", False))
            ),
            timed_out=(
                upload.timed_out
                if upload is not None
                else bool(getattr(upload_error, "timed_out", False))
            ),
        )
        upload_error.__cause__ = policy_error
    if upload_error is not None:
        raise _TransportForensicError(
            "SCP deployment failed",
            failure_stage="deployment_scp",
            return_code=upload_error.return_code,
            stdout=upload_error.stdout,
            stdout_overbound=upload_error.stdout_overbound,
            stderr=upload_error.stderr,
            stderr_overbound=upload_error.stderr_overbound,
            timed_out=upload_error.timed_out,
            prior_sessions=(bootstrap_session,),
        ) from upload_error
    if upload is None:
        raise _TransportForensicError(
            "SCP deployment result is absent",
            failure_stage="deployment_scp",
            prior_sessions=(bootstrap_session,),
        )
    if (
        upload.timed_out
        or upload.stdout_overbound
        or upload.stderr_overbound
        or upload.returncode != 0
    ):
        raise _TransportForensicError(
            "SCP deployment did not complete",
            failure_stage="deployment_scp",
            return_code=upload.returncode,
            stdout=upload.stdout,
            stdout_overbound=upload.stdout_overbound,
            stderr=upload.stderr,
            stderr_overbound=upload.stderr_overbound,
            timed_out=upload.timed_out,
            prior_sessions=(bootstrap_session,),
        )
    try:
        upload_session = _session_record(
            upload.stderr, effective_policy, session_id
        )
    except BaseException as error:
        raise _TransportForensicError(
            "SCP deployment session evidence failed",
            failure_stage="deployment_scp_session",
            return_code=upload.returncode,
            stdout=upload.stdout,
            stdout_overbound=upload.stdout_overbound,
            stderr=upload.stderr,
            stderr_overbound=upload.stderr_overbound,
            timed_out=upload.timed_out,
            prior_sessions=(bootstrap_session,),
        ) from error
    expected_members = "\n".join(sorted(DEPLOYED_SOURCE_PATHS))
    source_checks = "".join(
        "F=$(/usr/bin/sha256sum -- "
        + shlex.quote(relative_path)
        + "); F=${F%% *}; test \"$F\" = "
        + shlex.quote(source_records[relative_path]["sha256"])
        + "; "
        for relative_path in sorted(DEPLOYED_SOURCE_PATHS)
    )
    extract = (
        "set -eu; umask 077; "
        f"ROOT=\"{root}\"; cd -- \"$ROOT\"; "
        "B=$(/usr/bin/sha256sum -- source.tar); B=${B%% *}; "
        "M=$(/usr/bin/sha256sum -- deployment_manifest.json); M=${M%% *}; "
        f"test \"$B\" = {shlex.quote(bundle_sha256)}; "
        f"test \"$M\" = {shlex.quote(manifest_sha256)}; "
        "T=$(/bin/tar --list --file source.tar); "
        f"test \"$T\" = {shlex.quote(expected_members)}; "
        "/bin/tar --extract --file source.tar --no-same-owner "
        "--no-same-permissions; "
        + source_checks
        + "/bin/chmod 500 scripts/sumo/collect_server_runtime_attestation_v05.py "
        "scripts/sumo/remote_server_runtime_capture_wrapper_v05.py; "
        "/bin/chmod 400 configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml "
        "source.tar deployment_manifest.json"
    )
    try:
        _, extract_session = _run_ssh_text(
            repo, external_policy, slot_id, extract, effective_policy
        )
    except BaseException as error:
        raise _TransportForensicError(
            "deployment extraction failed",
            failure_stage="deployment_extract",
            return_code=getattr(error, "return_code", None),
            stdout=getattr(error, "stdout", None),
            stdout_overbound=bool(getattr(error, "stdout_overbound", False)),
            stderr=getattr(error, "stderr", None),
            stderr_overbound=bool(getattr(error, "stderr_overbound", False)),
            timed_out=bool(getattr(error, "timed_out", False)),
            prior_sessions=(bootstrap_session, upload_session),
        ) from error
    return [bootstrap_session, upload_session, extract_session]


def _deploy(
    *,
    repo: Path,
    external_policy: dict[str, Any],
    slot_id: str,
    effective_policy: dict[str, Any],
    run_id: str,
    commit: str,
    bundle_path: Path,
    manifest_path: Path,
    bundle_sha256: str,
    manifest_sha256: str,
    source_records: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    try:
        return _deploy_once(
            repo=repo,
            external_policy=external_policy,
            slot_id=slot_id,
            effective_policy=effective_policy,
            run_id=run_id,
            commit=commit,
            bundle_path=bundle_path,
            manifest_path=manifest_path,
            bundle_sha256=bundle_sha256,
            manifest_sha256=manifest_sha256,
            source_records=source_records,
        )
    except BaseException as error:
        stage = getattr(error, "failure_stage", None) or "deployment_unknown"
        _persist_deployment_failure(
            run_directory=bundle_path.parent,
            run_id=run_id,
            slot_id=slot_id,
            stage=stage,
            error=error,
        )
        raise OperatorError(f"runtime deployment failed at {stage}") from error


def _persist_deployment_campaign_failure(
    *,
    run_directory: Path,
    campaign: Mapping[str, Any],
    stage: str,
    error: BaseException,
    successful_slots: Mapping[str, Sequence[Mapping[str, Any]]],
) -> None:
    secondary_errors: list[dict[str, Any]] = []
    slot_artifacts: dict[str, dict[str, Any]] = {}
    successful_prior_sessions: list[dict[str, Any]] = []
    for slot_id, records in sorted(successful_slots.items()):
        expected = _canonical_bytes(
            {
                "host_slot": slot_id,
                "policy_binding_sha256": campaign["policy_binding_sha256"],
                "records": list(records),
                "schema_version": SCHEMA_VERSION,
                "status": "DEPLOYMENT_SLOT_COMPLETE",
            }
        )
        observed, record = _observe_failure_file(
            run_directory / f"deployment_sessions-{slot_id}.json",
            maximum=1 << 20,
            stage=f"deployment_campaign_slot_read:{slot_id}",
            secondary_errors=secondary_errors,
            expected_raw=expected,
            durable=True,
        )
        record["matches_expected"] = observed == expected if observed is not None else None
        slot_artifacts[slot_id] = record
        successful_prior_sessions.extend(dict(row) for row in records)
    _aggregate_raw, aggregate = _observe_failure_file(
        run_directory / "deployment_sessions.json",
        maximum=1 << 20,
        stage="deployment_campaign_aggregate_read",
        secondary_errors=secondary_errors,
        durable=True,
    )
    complete = (
        not secondary_errors
        and all(record["persisted"] is True for record in slot_artifacts.values())
    )
    failure_record = {
        "artifacts": {
            "aggregate_deployment_sessions": aggregate,
            "successful_slot_sessions": slot_artifacts,
        },
        "diagnostics_complete": complete,
        "domain_scope": DOMAIN_SCOPE,
        "git_commit": campaign.get("git_commit"),
        "operator_deployment_sessions_written": aggregate["available"] is True,
        "original_error": _bounded_error_record(stage, error),
        "policy_binding_sha256": campaign.get("policy_binding_sha256"),
        "run_id": campaign.get("run_id"),
        "schema_version": DEPLOYMENT_CAMPAIGN_FAILURE_SCHEMA_VERSION,
        "secondary_errors": secondary_errors,
        "stage": stage,
        "status": (
            "DEPLOYMENT_CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
            if complete
            else "PARTIAL_DEPLOYMENT_CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
        ),
        "successful_prior_sessions": successful_prior_sessions,
        "successful_slots": sorted(successful_slots),
    }
    try:
        _write_exclusive(
            run_directory / "deployment_campaign.failure.json",
            _canonical_bytes(failure_record),
        )
    except BaseException as persistence_error:
        raise OperatorError(
            "deployment campaign failed and diagnostics could not be persisted"
        ) from persistence_error


def _deploy_campaign(
    *,
    repo: Path,
    run_directory: Path,
    external_policy: dict[str, Any],
    policies: Mapping[str, dict[str, Any]],
    campaign: dict[str, Any],
    commit: str,
    bundle: bytes,
    manifest_sha: str,
    source_records: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    successful_slots: dict[str, list[dict[str, Any]]] = {}

    def reject(stage: str, error: BaseException) -> NoReturn:
        _persist_deployment_campaign_failure(
            run_directory=run_directory,
            campaign=campaign,
            stage=stage,
            error=error,
            successful_slots=successful_slots,
        )
        raise OperatorError(f"deployment campaign failed at {stage}") from error

    for slot_id in ("GPU1", "GPU2"):
        try:
            records = [
                {"host_slot": slot_id, **record}
                for record in _deploy(
                    repo=repo,
                    external_policy=external_policy,
                    slot_id=slot_id,
                    effective_policy=policies[slot_id],
                    run_id=campaign["run_id"],
                    commit=commit,
                    bundle_path=run_directory / "source.tar",
                    manifest_path=run_directory / "deployment_manifest.json",
                    bundle_sha256=hashlib.sha256(bundle).hexdigest(),
                    manifest_sha256=manifest_sha,
                    source_records=source_records,
                )
            ]
        except BaseException as error:
            reject(f"deployment_slot_execution:{slot_id}", error)
        slot_raw = _canonical_bytes(
            {
                "host_slot": slot_id,
                "policy_binding_sha256": campaign["policy_binding_sha256"],
                "records": records,
                "schema_version": SCHEMA_VERSION,
                "status": "DEPLOYMENT_SLOT_COMPLETE",
            }
        )
        successful_slots[slot_id] = records
        slot_path = run_directory / f"deployment_sessions-{slot_id}.json"
        try:
            _write_exclusive(slot_path, slot_raw)
            observed = _regular_nofollow_snapshot(
                slot_path,
                repo=repo,
                maximum_bytes=1 << 20,
            )["raw"]
            if observed != slot_raw:
                raise OperatorError("deployment slot evidence readback differs")
        except BaseException as error:
            reject(f"deployment_slot_persistence:{slot_id}", error)
    all_records = [
        record
        for slot_id in ("GPU1", "GPU2")
        for record in successful_slots[slot_id]
    ]
    aggregate_raw = _canonical_bytes(
        {
            "records": all_records,
            "policy_binding_sha256": campaign["policy_binding_sha256"],
            "schema_version": SCHEMA_VERSION,
        }
    )
    aggregate_path = run_directory / "deployment_sessions.json"
    try:
        _write_exclusive(aggregate_path, aggregate_raw)
        observed = _regular_nofollow_snapshot(
            aggregate_path,
            repo=repo,
            maximum_bytes=1 << 20,
        )["raw"]
        if observed != aggregate_raw:
            raise OperatorError("deployment session aggregate readback differs")
    except BaseException as error:
        reject("deployment_session_aggregate_persistence", error)
    return all_records


def _remote_wrapper_command(
    *,
    mode: str,
    role_id: str,
    run_id: str,
    capture_id: str,
    capture_sequence: int,
    session_id: str,
    commit: str,
    manifest_sha256: str,
) -> str:
    if mode not in ("capture", "transfer-only"):
        raise OperatorError("remote mode is not fixed")
    for value, name in (
        (role_id, "role_id"),
        (run_id, "run_id"),
        (capture_id, "capture_id"),
        (session_id, "session_id"),
    ):
        _safe_id(value, name)
    frozen_roles = {item[0] for item in _ROLE_ORDER}
    if role_id not in frozen_roles:
        raise OperatorError("role_id is outside the operator authority registry")
    if capture_sequence < 1 or _SHA.fullmatch(manifest_sha256) is None:
        raise OperatorError("remote capture identity is invalid")
    relative = _remote_relative(run_id, commit)
    if role_id == "GPU1_ISOLATED_SUMO_1_25_REFERENCE":
        python = '"$HOME/.conda/envs/resac-jax/bin/python3.11"'
    else:
        python = "/usr/bin/python3.12"
    root = f'"$HOME/{relative}"'
    wrapper = f'"$HOME/{relative}/{WRAPPER_RELATIVE_PATH}"'
    return (
        "set -eu; exec /usr/bin/env -i HOME=\"$HOME\" LANG=C LC_ALL=C "
        f"PATH=/usr/bin:/bin TZ=UTC {python} -I -S -B {wrapper} {mode} "
        f"--deployment-root {root} "
        f"--manifest-sha256 {manifest_sha256} --role-id {role_id} "
        f"--run-id {run_id} --capture-id {capture_id} "
        f"--capture-sequence {capture_sequence} --session-id {session_id}"
    )


_ISOLATED_VERIFIER_CODE = r'''
import base64,hashlib,json,sys,types

def raw(name):
    value=base64.b64decode(payload[name],validate=True)
    if hashlib.sha256(value).hexdigest()!=payload["source_sha256"][name]:
        raise RuntimeError("controlled source digest mismatch")
    return value

payload=json.loads(sys.stdin.buffer.read().decode("utf-8","strict"))
for name in tuple(sys.modules):
    if name=="cascade_pinn" or name.startswith("cascade_pinn."):
        del sys.modules[name]
package=types.ModuleType("cascade_pinn")
package.__path__=[]
sumo_package=types.ModuleType("cascade_pinn.sumo")
sumo_package.__path__=[]
sys.modules["cascade_pinn"]=package
sys.modules["cascade_pinn.sumo"]=sumo_package
runtime_name="cascade_pinn.sumo.server_runtime_v05"
runtime=types.ModuleType(runtime_name)
runtime.__file__="/controlled/src/cascade_pinn/sumo/server_runtime_v05.py"
runtime.__package__="cascade_pinn.sumo"
sys.modules[runtime_name]=runtime
runtime_code=compile(
    raw("runtime").decode("utf-8","strict"),
    runtime.__file__,
    "exec",
    dont_inherit=True,
    optimize=0,
)
exec(runtime_code,runtime.__dict__)
attestation_name="cascade_pinn.sumo.server_runtime_attestation_v05"
attestation=types.ModuleType(attestation_name)
attestation.__file__="/controlled/src/cascade_pinn/sumo/server_runtime_attestation_v05.py"
attestation.__package__="cascade_pinn.sumo"
sys.modules[attestation_name]=attestation
attestation_code=compile(
    raw("attestation").decode("utf-8","strict"),
    attestation.__file__,
    "exec",
    dont_inherit=True,
    optimize=0,
)
exec(attestation_code,attestation.__dict__)
lock=base64.b64decode(payload["lock"],validate=True)
if payload["mode"]=="verify":
    receipt_raw=base64.b64decode(payload["receipt"],validate=True)
    receipt=attestation.verify_server_runtime_attestation_bytes(lock,receipt_raw)
    result={
        "artifact_sha256":receipt.artifact_sha256,
        "capture_id":receipt.capture_id,
        "capture_sequence":receipt.capture_sequence,
        "gate_statuses":[list(item) for item in receipt.gate_statuses],
        "is_authorization_capability":receipt.is_authorization_capability,
        "is_server_capture":receipt.is_server_capture,
        "research_authorized":receipt.research_authorized,
        "role_id":receipt.role_id,
        "run_id":receipt.run_id,
    }
elif payload["mode"]=="sv05":
    reference=base64.b64decode(payload["reference"],validate=True)
    candidate=base64.b64decode(payload["candidate"],validate=True)
    receipt=attestation.aggregate_sv05_selected_identity(lock,reference,candidate)
    result={
        "candidate_capture_id":receipt.candidate_capture_id,
        "complete_runtime_byte_identity_claim":receipt.complete_runtime_byte_identity_claim,
        "gate_id":receipt.gate_id,
        "identity_scope":receipt.identity_scope,
        "is_authorization_capability":receipt.is_authorization_capability,
        "reference_capture_id":receipt.reference_capture_id,
        "run_id":receipt.run_id,
        "status":receipt.status,
    }
else:
    raise RuntimeError("isolated verifier mode differs")
encoded=(
    json.dumps(result,sort_keys=True,separators=(",",":"))+"\n"
).encode("utf-8")
sys.stdout.buffer.write(encoded)
'''


def _run_isolated_verifier(
    records: dict[str, dict[str, Any]],
    payload: dict[str, Any],
    *,
    repo: Path | None = None,
    external_policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    runtime = records[SERVER_RUNTIME_RELATIVE_PATH]
    attestation = records[ATTESTATION_VERIFIER_RELATIVE_PATH]
    request = {
        **payload,
        "attestation": base64.b64encode(attestation["raw"]).decode("ascii"),
        "runtime": base64.b64encode(runtime["raw"]).decode("ascii"),
        "source_sha256": {
            "attestation": attestation["sha256"],
            "runtime": runtime["sha256"],
        },
    }
    environment = {"LC_ALL": "C"}
    for name in ("SYSTEMROOT", "WINDIR"):
        if os.environ.get(name):
            environment[name] = os.environ[name]
    if (repo is None) != (external_policy is None):
        raise OperatorError("isolated verifier client policy is incomplete")
    if external_policy is None:
        python_executable = Path(os.path.abspath(sys.executable))
        python_record = None
    else:
        python_record = external_policy["clients"]["python"]
        python_executable = python_record["path"]
        _revalidate_frozen_records(repo, [python_record])
    try:
        result = subprocess.run(
            [
                str(python_executable),
                "-I",
                "-S",
                "-B",
                "-c",
                _ISOLATED_VERIFIER_CODE,
            ],
            check=False,
            input=_canonical_bytes(request),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise OperatorError("isolated production verifier failed") from error
    finally:
        if python_record is not None:
            _revalidate_frozen_records(repo, [python_record])
    if (
        result.returncode != 0
        or result.stderr != b""
        or len(result.stdout) > 65536
    ):
        raise OperatorError("isolated production verifier did not complete cleanly")
    try:
        value = json.loads(result.stdout.decode("utf-8", errors="strict"))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise OperatorError("isolated production verifier output is invalid") from error
    if type(value) is not dict or _canonical_bytes(value) != result.stdout:
        raise OperatorError("isolated production verifier output is noncanonical")
    return value


def _production_verify(
    records: dict[str, dict[str, Any]],
    lock_raw: bytes,
    receipt_raw: bytes,
    expected: dict[str, Any],
    *,
    repo: Path,
    external_policy: dict[str, Any],
) -> dict[str, Any]:
    receipt = _run_isolated_verifier(
        records,
        {
            "lock": base64.b64encode(lock_raw).decode("ascii"),
            "mode": "verify",
            "receipt": base64.b64encode(receipt_raw).decode("ascii"),
        },
        repo=repo,
        external_policy=external_policy,
    )
    if (
        receipt.get("role_id") != expected["role_id"]
        or receipt.get("run_id") != expected["run_id"]
        or receipt.get("capture_id") != expected["capture_id"]
        or receipt.get("capture_sequence") != expected["capture_sequence"]
        or receipt.get("is_server_capture") is not True
        or any(
            type(item) is not list
            or len(item) != 2
            or item[1] != "PASS"
            for item in receipt.get("gate_statuses", [])
        )
        or receipt.get("is_authorization_capability") is not False
        or receipt.get("research_authorized") is not False
    ):
        raise OperatorError("production verifier result differs from reservation")
    return receipt


def _persist_capture_failure(
    *,
    run_directory: Path,
    reservation: dict[str, Any],
    session_id: str,
    stage: str,
    error: BaseException,
    return_code: int | None,
    transport_stdout: bytes | None,
    transport_stdout_overbound: bool,
    transport_stderr: bytes | None,
    transport_stderr_overbound: bool,
    transport_timed_out: bool,
    attempt_path: Path,
    attempt_synced: bool,
    final_path: Path,
    session_audit_path: Path,
    summary: dict[str, Any] | None,
    session: dict[str, Any] | None,
    verified: dict[str, Any] | None,
    session_audit: dict[str, Any] | None,
    initial_secondary_errors: Sequence[dict[str, Any]],
) -> None:
    failure_directory = _failure_directory(run_directory)
    secondary_errors = list(initial_secondary_errors)
    attempt_raw, attempt_record = _observe_failure_file(
        attempt_path,
        maximum=MAX_RECEIPT_BYTES,
        stage="capture_failure_attempt_read",
        secondary_errors=secondary_errors,
        durable=attempt_synced,
    )
    observed_stdout = (
        transport_stdout if transport_stdout is not None else attempt_raw
    )
    stdout_hint: int | None = None
    if observed_stdout is None and attempt_record["available"] is True:
        stdout_hint = attempt_record["byte_count"]
    prefix = f"{reservation['capture_id']}-{session_id}"
    transport_artifacts = {
        "stdout": _persist_failure_bytes(
            failure_directory,
            f"{prefix}.ssh.stdout",
            observed_stdout,
            maximum=MAX_RECEIPT_BYTES,
            stage="capture_failure_stdout_persistence",
            secondary_errors=secondary_errors,
            byte_count_hint=stdout_hint,
            overbound=transport_stdout_overbound,
        ),
        "stderr": _persist_failure_bytes(
            failure_directory,
            f"{prefix}.ssh.stderr",
            transport_stderr,
            maximum=MAX_STDERR_BYTES,
            stage="capture_failure_stderr_persistence",
            secondary_errors=secondary_errors,
            overbound=transport_stderr_overbound,
        ),
    }
    _final_raw, final_record = _observe_failure_file(
        final_path,
        maximum=MAX_RECEIPT_BYTES,
        stage="capture_failure_final_read",
        secondary_errors=secondary_errors,
        expected_raw=attempt_raw,
        durable=True,
    )
    expected_session_raw: bytes | None = None
    if session_audit is not None:
        try:
            expected_session_raw = _canonical_bytes(session_audit)
        except BaseException as audit_error:
            secondary_errors.append(
                _bounded_error_record(
                    "capture_failure_session_audit_encoding",
                    audit_error,
                )
            )
    _audit_raw, audit_record = _observe_failure_file(
        session_audit_path,
        maximum=1 << 20,
        stage="capture_failure_session_audit_read",
        secondary_errors=secondary_errors,
        expected_raw=expected_session_raw,
        durable=True,
    )
    observed_records = (attempt_record, final_record, audit_record)
    complete = (
        not secondary_errors
        and all(
            record["available"] is False or record["persisted"] is True
            for record in observed_records
        )
        and all(
            record["available"] is False or record["persisted"] is True
            for record in transport_artifacts.values()
        )
    )
    failure_record = {
        "artifacts": {
            "attempt_receipt": attempt_record,
            "final_receipt": final_record,
            "session_audit": audit_record,
            "ssh_stderr": transport_artifacts["stderr"],
            "ssh_stdout": transport_artifacts["stdout"],
        },
        "capture_id": reservation["capture_id"],
        "capture_accepted": False,
        "capture_sequence": reservation["capture_sequence"],
        "diagnostics_complete": complete,
        "domain_scope": DOMAIN_SCOPE,
        "host_slot": reservation["host_slot"],
        "mode": reservation.get("mode"),
        "operator_result_written": False,
        "original_error": _bounded_error_record(stage, error),
        "production_verifier_passed": verified is not None,
        "return_code": return_code,
        "role_id": reservation["role_id"],
        "run_id": reservation["run_id"],
        "schema_version": CAPTURE_FAILURE_SCHEMA_VERSION,
        "secondary_errors": secondary_errors,
        "session": session,
        "session_audit_accepted": False,
        "session_id": session_id,
        "stage": stage,
        "status": (
            "CAPTURE_FAILURE_DIAGNOSTICS_PERSISTED"
            if complete
            else "PARTIAL_CAPTURE_FAILURE_DIAGNOSTICS_PERSISTED"
        ),
        "summary": summary,
        "transport_timed_out": transport_timed_out,
    }
    try:
        _write_exclusive(
            failure_directory
            / f"{reservation['capture_id']}-{session_id}.failure.json",
            _canonical_bytes(failure_record),
        )
    except BaseException as persistence_error:
        raise OperatorError(
            "runtime capture failed and canonical diagnostics could not be persisted"
        ) from persistence_error


def _capture_remote(
    *,
    mode: str,
    repo: Path,
    run_directory: Path,
    external_policy: dict[str, Any],
    slot_id: str,
    effective_policy: dict[str, Any],
    reservation: dict[str, Any],
    commit: str,
    manifest_sha256: str,
    policy_binding_sha256: str,
    lock_raw: bytes,
    controlled_records: dict[str, dict[str, Any]],
) -> tuple[bytes, dict[str, Any]]:
    if _SHA.fullmatch(policy_binding_sha256) is None:
        raise OperatorError("capture policy binding is invalid")
    alias = external_policy["slots"][slot_id]["alias"]
    session_id = _new_session_id()
    command = _remote_wrapper_command(
        mode=mode,
        role_id=reservation["role_id"],
        run_id=reservation["run_id"],
        capture_id=reservation["capture_id"],
        capture_sequence=reservation["capture_sequence"],
        session_id=session_id,
        commit=commit,
        manifest_sha256=manifest_sha256,
    )
    attempt = run_directory / "attempts" / (
        f"{reservation['capture_id']}-{session_id}.receipt"
    )
    final = run_directory / "receipts" / f"{reservation['capture_id']}.json"
    session_audit_path = run_directory / "sessions" / f"{session_id}.json"
    forensic_reservation = {
        **reservation,
        "mode": mode.upper().replace("-", "_"),
    }
    descriptor = -1
    attempt_synced = False
    return_code: int | None = None
    transport_stdout: bytes | None = None
    transport_stdout_overbound = False
    transport_stderr: bytes | None = None
    transport_stderr_overbound = False
    transport_timed_out = False
    session: dict[str, Any] | None = None
    summary: dict[str, Any] | None = None
    verified: dict[str, Any] | None = None
    session_audit: dict[str, Any] | None = None
    secondary_errors: list[dict[str, Any]] = []

    def reject(stage: str, error: BaseException) -> NoReturn:
        nonlocal descriptor, attempt_synced
        if descriptor >= 0:
            try:
                os.fsync(descriptor)
                attempt_synced = True
            except BaseException as sync_error:
                secondary_errors.append(
                    _bounded_error_record(
                        "capture_failure_attempt_sync",
                        sync_error,
                    )
                )
            try:
                os.close(descriptor)
            except BaseException as close_error:
                secondary_errors.append(
                    _bounded_error_record(
                        "capture_failure_attempt_close",
                        close_error,
                    )
                )
            descriptor = -1
        if attempt_synced:
            try:
                _fsync_parent(attempt)
            except BaseException as parent_error:
                attempt_synced = False
                secondary_errors.append(
                    _bounded_error_record(
                        "capture_failure_attempt_parent_sync",
                        parent_error,
                    )
                )
        try:
            _revalidate_policy_snapshot(repo, external_policy, slot_id)
        except BaseException as policy_error:
            secondary_errors.append(
                _bounded_error_record(
                    "capture_failure_policy_revalidation",
                    policy_error,
                )
            )
        _persist_capture_failure(
            run_directory=run_directory,
            reservation=forensic_reservation,
            session_id=session_id,
            stage=stage,
            error=error,
            return_code=return_code,
            transport_stdout=transport_stdout,
            transport_stdout_overbound=transport_stdout_overbound,
            transport_stderr=transport_stderr,
            transport_stderr_overbound=transport_stderr_overbound,
            transport_timed_out=transport_timed_out,
            attempt_path=attempt,
            attempt_synced=attempt_synced,
            final_path=final,
            session_audit_path=session_audit_path,
            summary=summary,
            session=session,
            verified=verified,
            session_audit=session_audit,
            initial_secondary_errors=secondary_errors,
        )
        raise OperatorError(f"runtime capture failed at {stage}") from error

    try:
        _failure_directory(run_directory)
        attempt.parent.mkdir(exist_ok=True)
        final.parent.mkdir(exist_ok=True)
        session_audit_path.parent.mkdir(exist_ok=True)
    except BaseException as error:
        reject("capture_attempt_parent_creation", error)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(attempt, flags, 0o600)
    except BaseException as error:
        reject("capture_attempt_creation", error)
    try:
        _revalidate_policy_snapshot(repo, external_policy, slot_id)
    except BaseException as error:
        reject("capture_pre_ssh_policy_revalidation", error)
    try:
        result = _run_bounded_process(
            [
                *_ssh_base(external_policy, slot_id, verbose=True),
                alias,
                command,
            ],
            environment=_client_environment(),
            timeout_seconds=420,
            stdout_limit=MAX_RECEIPT_BYTES,
            stderr_limit=MAX_STDERR_BYTES,
        )
    except _TransportForensicError as error:
        return_code = error.return_code
        transport_stdout = error.stdout
        transport_stdout_overbound = error.stdout_overbound
        transport_stderr = error.stderr
        transport_stderr_overbound = error.stderr_overbound
        transport_timed_out = error.timed_out
        try:
            prefix = (transport_stdout or b"")[:MAX_RECEIPT_BYTES]
            offset = 0
            while offset < len(prefix):
                count = os.write(descriptor, prefix[offset:])
                if count <= 0:
                    raise OperatorError(
                        "failed capture stdout prefix persistence made no progress"
                    )
                offset += count
        except BaseException as persistence_error:
            secondary_errors.append(
                _bounded_error_record(
                    "capture_failed_stdout_prefix_persistence",
                    persistence_error,
                )
            )
        failure_stage = "capture_ssh_execution"
        if transport_timed_out:
            failure_stage = "capture_ssh_timeout"
        elif transport_stdout_overbound:
            failure_stage = "capture_stdout_bound"
        elif transport_stderr_overbound:
            failure_stage = "capture_stderr_bound"
        reject(failure_stage, error)
    except BaseException as error:
        reject("capture_ssh_execution", error)
    return_code = result.returncode
    transport_stdout = result.stdout
    transport_stdout_overbound = result.stdout_overbound
    transport_stderr = result.stderr
    transport_stderr_overbound = result.stderr_overbound
    transport_timed_out = result.timed_out
    try:
        if (
            descriptor >= 0
            and transport_stdout is not None
            and os.fstat(descriptor).st_size == 0
        ):
            prefix = transport_stdout[:MAX_RECEIPT_BYTES]
            offset = 0
            while offset < len(prefix):
                count = os.write(descriptor, prefix[offset:])
                if count <= 0:
                    raise OperatorError(
                        "capture stdout persistence made no progress"
                    )
                offset += count
    except BaseException as error:
        reject("capture_attempt_stream_persistence", error)
    try:
        os.fsync(descriptor)
        attempt_synced = True
        os.close(descriptor)
        descriptor = -1
        _fsync_parent(attempt)
    except BaseException as error:
        reject("capture_attempt_stream_persistence", error)
    try:
        _revalidate_policy_snapshot(repo, external_policy, slot_id)
    except BaseException as error:
        reject("capture_post_ssh_policy_revalidation", error)
    if transport_timed_out:
        reject(
            "capture_ssh_timeout",
            OperatorError("capture SSH session timed out"),
        )
    if transport_stdout_overbound:
        reject(
            "capture_stdout_bound",
            OperatorError("capture SSH stdout exceeds the receipt byte cap"),
        )
    try:
        attempt_size = attempt.lstat().st_size
    except BaseException as error:
        reject("capture_attempt_stat", error)
    if attempt_size > MAX_RECEIPT_BYTES:
        reject(
            "capture_stdout_bound",
            OperatorError("capture SSH stdout exceeds the receipt byte cap"),
        )
    if transport_stderr is None:
        reject(
            "capture_stderr_unavailable",
            OperatorError("capture SSH stderr is unavailable"),
        )
    if transport_stderr_overbound:
        reject(
            "capture_stderr_bound",
            OperatorError("capture SSH stderr exceeds its byte cap"),
        )
    if return_code != 0:
        reject(
            "capture_ssh_return_code",
            OperatorError("capture SSH session returned nonzero"),
        )
    try:
        session = _session_record(
            transport_stderr,
            effective_policy,
            session_id,
        )
    except BaseException as error:
        reject("capture_session_evidence", error)
    summaries = _REMOTE_SUMMARY.findall(transport_stderr)
    if len(summaries) != 1:
        reject(
            "capture_remote_summary",
            OperatorError("remote wrapper summary is missing or duplicated"),
        )
    summary_raw = summaries[0]
    try:
        candidate = json.loads(summary_raw.decode("utf-8", errors="strict"))
        if (
            type(candidate) is not dict
            or _canonical_bytes(candidate) != summary_raw + b"\n"
            or set(candidate)
            != {
                "audit_sha256",
                "capture_id",
                "mode",
                "receipt_byte_count",
                "receipt_sha256",
                "session_id",
                "status",
            }
        ):
            raise OperatorError("remote wrapper summary is noncanonical")
        summary = candidate
    except BaseException as error:
        reject("capture_remote_summary", error)
    try:
        raw = _regular_nofollow_snapshot(
            attempt,
            repo=repo,
            maximum_bytes=MAX_RECEIPT_BYTES,
        )["raw"]
    except BaseException as error:
        reject("capture_attempt_read", error)
    if (
        type(summary.get("audit_sha256")) is not str
        or _SHA.fullmatch(summary["audit_sha256"]) is None
        or summary.get("capture_id") != reservation["capture_id"]
        or summary.get("mode") != mode.upper().replace("-", "_")
        or summary.get("session_id") != session_id
        or summary.get("status") != "READY_TO_STREAM"
        or type(summary.get("receipt_byte_count")) is not int
        or type(summary.get("receipt_byte_count")) is bool
        or summary.get("receipt_byte_count") != len(raw)
        or type(summary.get("receipt_sha256")) is not str
        or _SHA.fullmatch(summary["receipt_sha256"]) is None
        or summary.get("receipt_sha256") != hashlib.sha256(raw).hexdigest()
    ):
        reject(
            "capture_summary_binding",
            OperatorError("remote summary does not bind received bytes"),
        )
    expected = {**reservation, "run_id": reservation["run_id"]}
    try:
        verified = _production_verify(
            controlled_records,
            lock_raw,
            raw,
            expected,
            repo=repo,
            external_policy=external_policy,
        )
    except BaseException as error:
        reject("capture_production_verifier", error)
    if final.exists():
        if mode != "transfer-only":
            reject(
                "capture_final_receipt_persistence",
                OperatorError("local receipt target already exists"),
            )
    else:
        try:
            _write_exclusive(final, raw)
        except BaseException as error:
            reject("capture_final_receipt_persistence", error)
    try:
        final_raw = _regular_nofollow_snapshot(
            final,
            repo=repo,
            maximum_bytes=MAX_RECEIPT_BYTES,
        )["raw"]
    except BaseException as error:
        reject("capture_final_receipt_readback", error)
    if final_raw != raw:
        reject(
            "capture_final_receipt_readback",
            OperatorError("final receipt exact readback differs"),
        )
    try:
        session_audit = {
            **session,
            "artifact_sha256": verified["artifact_sha256"],
            "capture_id": reservation["capture_id"],
            "capture_sequence": reservation["capture_sequence"],
            "domain_scope": DOMAIN_SCOPE,
            "git_commit": commit,
            "host_slot": reservation["host_slot"],
            "mode": mode.upper().replace("-", "_"),
            "policy_binding_sha256": policy_binding_sha256,
            "receipt_byte_count": len(raw),
            "receipt_sha256": hashlib.sha256(raw).hexdigest(),
            "role_id": reservation["role_id"],
            "run_id": reservation["run_id"],
            "schema_version": SCHEMA_VERSION,
        }
        session_audit_raw = _canonical_bytes(session_audit)
    except BaseException as error:
        reject("capture_session_audit_construction", error)
    try:
        _write_exclusive(session_audit_path, session_audit_raw)
    except BaseException as error:
        reject("capture_session_audit_persistence", error)
    try:
        observed_audit_raw = _regular_nofollow_snapshot(
            session_audit_path,
            repo=repo,
            maximum_bytes=1 << 20,
        )["raw"]
    except BaseException as error:
        reject("capture_session_audit_readback", error)
    if observed_audit_raw != session_audit_raw:
        reject(
            "capture_session_audit_readback",
            OperatorError("session audit exact readback differs"),
        )
    return raw, session_audit


def _verify_sv05(
    records: dict[str, dict[str, Any]],
    lock_raw: bytes,
    receipts: dict[str, bytes],
    campaign: dict[str, Any],
    *,
    repo: Path,
    external_policy: dict[str, Any],
) -> dict[str, Any]:
    by_role = {item["role_id"]: item for item in campaign["captures"]}
    reference = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
    candidate = "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE"
    result = _run_isolated_verifier(
        records,
        {
            "candidate": base64.b64encode(receipts[candidate]).decode("ascii"),
            "lock": base64.b64encode(lock_raw).decode("ascii"),
            "mode": "sv05",
            "reference": base64.b64encode(receipts[reference]).decode("ascii"),
        },
        repo=repo,
        external_policy=external_policy,
    )
    if (
        result.get("status") != "PASS"
        or result.get("identity_scope")
        != "SELECTED_ARTIFACT_AND_TREE_IDENTITY_ONLY"
        or result.get("complete_runtime_byte_identity_claim") is not False
        or result.get("is_authorization_capability") is not False
    ):
        raise OperatorError("SV05 result exceeded its frozen narrow scope")
    return {
        "candidate_capture_id": by_role[candidate]["capture_id"],
        "complete_runtime_byte_identity_claim": False,
        "gate_id": result["gate_id"],
        "identity_scope": result["identity_scope"],
        "is_authorization_capability": False,
        "reference_capture_id": by_role[reference]["capture_id"],
        "run_id": result["run_id"],
        "status": result["status"],
    }


def _revalidate_campaign_inventory(
    directory: Path,
    expected_names: set[str],
    *,
    directory_name: str,
) -> None:
    def signature(item: os.stat_result) -> tuple[int, ...]:
        return (
            item.st_dev,
            item.st_ino,
            item.st_mode,
            item.st_size,
            item.st_mtime_ns,
            item.st_ctime_ns,
            getattr(item, "st_file_attributes", 0),
        )

    try:
        before = directory.lstat()
    except OSError as error:
        raise OperatorError(
            f"campaign {directory_name} inventory is unavailable"
        ) from error
    if (
        stat.S_ISLNK(before.st_mode)
        or _is_reparse_stat(before)
        or not stat.S_ISDIR(before.st_mode)
    ):
        raise OperatorError(f"campaign {directory_name} inventory differs")
    remaining = set(expected_names)
    observed_count = 0
    try:
        with os.scandir(directory) as stream:
            for entry in stream:
                observed_count += 1
                if (
                    observed_count > len(expected_names)
                    or entry.name not in remaining
                ):
                    raise OperatorError(
                        f"campaign {directory_name} inventory differs"
                    )
                remaining.remove(entry.name)
        after = directory.lstat()
    except OSError as error:
        raise OperatorError(
            f"campaign {directory_name} inventory is unavailable"
        ) from error
    if (
        remaining
        or signature(before) != signature(after)
        or stat.S_ISLNK(after.st_mode)
        or _is_reparse_stat(after)
        or not stat.S_ISDIR(after.st_mode)
    ):
        raise OperatorError(f"campaign {directory_name} inventory differs")


def _revalidate_campaign_artifacts(
    *,
    repo: Path,
    run_directory: Path,
    expected_receipts: Mapping[str, bytes],
    expected_session_audits: Mapping[str, bytes],
    expected_verification: bytes | None = None,
) -> None:
    expected_names = {
        "receipts": {f"{capture_id}.json" for capture_id in expected_receipts},
        "sessions": {f"{session_id}.json" for session_id in expected_session_audits},
    }
    for directory_name, names in expected_names.items():
        _revalidate_campaign_inventory(
            run_directory / directory_name,
            names,
            directory_name=directory_name,
        )
    for capture_id, expected_raw in expected_receipts.items():
        observed = _regular_nofollow_snapshot(
            run_directory / "receipts" / f"{capture_id}.json",
            repo=repo,
            maximum_bytes=MAX_RECEIPT_BYTES,
        )["raw"]
        if observed != expected_raw:
            raise OperatorError("campaign final receipt bytes changed")
    for session_id, expected_raw in expected_session_audits.items():
        observed = _regular_nofollow_snapshot(
            run_directory / "sessions" / f"{session_id}.json",
            repo=repo,
            maximum_bytes=1 << 20,
        )["raw"]
        if observed != expected_raw:
            raise OperatorError("campaign session audit bytes changed")
    if expected_verification is not None:
        observed = _regular_nofollow_snapshot(
            run_directory / "verification.json",
            repo=repo,
            maximum_bytes=1 << 20,
        )["raw"]
        if observed != expected_verification:
            raise OperatorError("campaign verification bytes changed")


def _capture_unexpected_campaign_entries(
    *,
    run_directory: Path,
    directory_name: str,
    expected_names: set[str],
    maximum: int,
    failure_directory: Path,
    secondary_errors: list[dict[str, Any]],
) -> dict[str, Any]:
    directory = run_directory / directory_name
    entries: list[dict[str, Any]] = []
    inventory_truncated = False
    try:
        metadata = directory.lstat()
        if (
            directory.is_symlink()
            or _is_reparse_stat(metadata)
            or not directory.is_dir()
        ):
            raise OperatorError("campaign artifact directory is not controlled")
        with os.scandir(directory) as stream:
            for entry in stream:
                if entry.name in expected_names:
                    continue
                if len(entries) >= MAX_UNEXPECTED_CAMPAIGN_ENTRIES:
                    inventory_truncated = True
                    break
                display_name = entry.name.encode(
                    "utf-8", errors="backslashreplace"
                ).decode("utf-8", errors="strict")
                name_truncated = len(display_name) > 512
                if name_truncated:
                    display_name = display_name[:512]
                name_sha256 = hashlib.sha256(
                    entry.name.encode("utf-8", errors="surrogatepass")
                ).hexdigest()
                path = directory / entry.name
                observed_raw, observation = _observe_failure_file(
                    path,
                    maximum=maximum,
                    stage=(
                        "campaign_failure_unexpected_read:"
                        f"{directory_name}:{name_sha256}"
                    ),
                    secondary_errors=secondary_errors,
                    durable=True,
                )
                copied = _persist_failure_bytes(
                    failure_directory,
                    f"campaign.unexpected.{directory_name}.{name_sha256}",
                    observed_raw,
                    maximum=maximum,
                    stage=(
                        "campaign_failure_unexpected_copy:"
                        f"{directory_name}:{name_sha256}"
                    ),
                    secondary_errors=secondary_errors,
                )
                try:
                    entry_metadata = entry.stat(follow_symlinks=False)
                except OSError:
                    entry_type = "UNAVAILABLE"
                else:
                    if stat.S_ISLNK(entry_metadata.st_mode):
                        entry_type = "SYMLINK"
                    elif _is_reparse_stat(entry_metadata):
                        entry_type = "REPARSE_POINT"
                    elif stat.S_ISREG(entry_metadata.st_mode):
                        entry_type = "REGULAR_FILE"
                    elif stat.S_ISDIR(entry_metadata.st_mode):
                        entry_type = "DIRECTORY"
                    else:
                        entry_type = "OTHER"
                entries.append(
                    {
                        "copy": copied,
                        "entry_type": entry_type,
                        "name": display_name,
                        "name_sha256": name_sha256,
                        "name_truncated": name_truncated,
                        "source_observation": observation,
                    }
                )
    except BaseException as error:
        secondary_errors.append(
            _bounded_error_record(
                f"campaign_failure_unexpected_inventory:{directory_name}",
                error,
            )
        )
        inventory_truncated = True
    if entries or inventory_truncated:
        secondary_errors.append(
            _bounded_error_record(
                f"campaign_failure_unexpected_inventory:{directory_name}",
                OperatorError("unexpected campaign artifact inventory observed"),
            )
        )
    return {
        "entries": entries,
        "entry_limit": MAX_UNEXPECTED_CAMPAIGN_ENTRIES,
        "inventory_complete": not inventory_truncated,
        "unexpected_entry_count_at_least": (
            len(entries) + (1 if inventory_truncated else 0)
        ),
    }


def _persist_campaign_failure(
    *,
    run_directory: Path,
    campaign: Mapping[str, Any],
    stage: str,
    error: BaseException,
    expected_receipts: Mapping[str, bytes],
    expected_session_audits: Mapping[str, bytes],
    expected_verification: bytes | None,
) -> None:
    secondary_errors: list[dict[str, Any]] = []
    failure_directory = _failure_directory(run_directory)
    copy_completeness: list[bool] = []

    def evidence_pair(
        *,
        identity: str,
        source_path: Path,
        expected_raw: bytes | None,
        maximum: int,
    ) -> dict[str, Any]:
        observed_raw, source_record = _observe_failure_file(
            source_path,
            maximum=maximum,
            stage=f"campaign_failure_source_read:{identity}",
            secondary_errors=secondary_errors,
            expected_raw=expected_raw,
            durable=True,
        )
        expected_copy = _persist_failure_bytes(
            failure_directory,
            f"campaign.{identity}.expected",
            expected_raw,
            maximum=maximum,
            stage=f"campaign_failure_expected_copy:{identity}",
            secondary_errors=secondary_errors,
        )
        observed_copy = _persist_failure_bytes(
            failure_directory,
            f"campaign.{identity}.observed",
            observed_raw,
            maximum=maximum,
            stage=f"campaign_failure_observed_copy:{identity}",
            secondary_errors=secondary_errors,
        )
        expected_required = expected_raw is not None
        observed_required = expected_required or source_record["available"] is True
        pair_complete = (
            (not expected_required or expected_copy["persisted"] is True)
            and (not observed_required or observed_copy["persisted"] is True)
        )
        if observed_required and observed_raw is None:
            secondary_errors.append(
                _bounded_error_record(
                    f"campaign_failure_observed_copy:{identity}",
                    OperatorError("observed campaign artifact is unavailable"),
                )
            )
        copy_completeness.append(pair_complete)
        return {
            "expected_copy": expected_copy,
            "matches_expected": (
                observed_raw == expected_raw
                if observed_raw is not None and expected_raw is not None
                else None
            ),
            "observed_copy": observed_copy,
            "source_observation": source_record,
        }

    receipts: dict[str, dict[str, Any]] = {}
    for capture_id, expected_raw in sorted(expected_receipts.items()):
        receipts[capture_id] = evidence_pair(
            identity=f"receipt.{capture_id}",
            source_path=run_directory / "receipts" / f"{capture_id}.json",
            expected_raw=expected_raw,
            maximum=MAX_RECEIPT_BYTES,
        )
    session_audits: dict[str, dict[str, Any]] = {}
    for session_id, expected_raw in sorted(expected_session_audits.items()):
        session_audits[session_id] = evidence_pair(
            identity=f"session.{session_id}",
            source_path=run_directory / "sessions" / f"{session_id}.json",
            expected_raw=expected_raw,
            maximum=1 << 20,
        )
    verification = evidence_pair(
        identity="verification",
        source_path=run_directory / "verification.json",
        expected_raw=expected_verification,
        maximum=1 << 20,
    )
    unexpected_entries = {
        "receipts": _capture_unexpected_campaign_entries(
            run_directory=run_directory,
            directory_name="receipts",
            expected_names={
                f"{capture_id}.json" for capture_id in expected_receipts
            },
            maximum=MAX_RECEIPT_BYTES,
            failure_directory=failure_directory,
            secondary_errors=secondary_errors,
        ),
        "sessions": _capture_unexpected_campaign_entries(
            run_directory=run_directory,
            directory_name="sessions",
            expected_names={
                f"{session_id}.json" for session_id in expected_session_audits
            },
            maximum=1 << 20,
            failure_directory=failure_directory,
            secondary_errors=secondary_errors,
        ),
    }
    complete = not secondary_errors and all(copy_completeness)
    failure_record = {
        "artifacts": {
            "final_receipts": receipts,
            "session_audits": session_audits,
            "unexpected_entries": unexpected_entries,
            "verification": verification,
        },
        "diagnostics_complete": complete,
        "domain_scope": DOMAIN_SCOPE,
        "git_commit": campaign.get("git_commit"),
        "operator_verification_written": (
            verification["source_observation"]["available"] is True
        ),
        "original_error": _bounded_error_record(stage, error),
        "research_authorized": False,
        "run_id": campaign.get("run_id"),
        "schema_version": CAMPAIGN_FAILURE_SCHEMA_VERSION,
        "secondary_errors": secondary_errors,
        "stage": stage,
        "status": (
            "CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
            if complete
            else "PARTIAL_CAMPAIGN_FAILURE_DIAGNOSTICS_PERSISTED"
        ),
        "verification_authoritative": False,
    }
    try:
        _write_exclusive(
            run_directory / "campaign.failure.json",
            _canonical_bytes(failure_record),
        )
    except BaseException as persistence_error:
        raise OperatorError(
            "campaign failed and canonical diagnostics could not be persisted"
        ) from persistence_error


def _prepare_run(
    repo: Path,
    state_root: Path,
    *,
    git_executable: Path,
    policy_binding: dict[str, Any],
    state_authority: dict[str, Any],
) -> tuple[Path, dict[str, Any], dict[str, dict[str, Any]], bytes, bytes, str]:
    commit, records = _repository_snapshot(
        repo, git_executable=git_executable
    )
    _validate_policy_binding_shape(policy_binding)
    policy_binding_raw = _canonical_bytes(policy_binding)
    policy_binding_sha256 = hashlib.sha256(policy_binding_raw).hexdigest()
    campaign = _reserve_campaign(
        state_root,
        commit,
        policy_binding_sha256,
        repo=repo,
        state_authority=state_authority,
    )
    run_directory = state_root / "runs" / campaign["run_id"]
    run_directory.parent.mkdir(parents=True, exist_ok=True)
    os.mkdir(run_directory, 0o700)
    for name in ("attempts", "failures", "receipts", "sessions"):
        os.mkdir(run_directory / name, 0o700)
    bundle = _bundle_bytes(records)
    manifest = _deployment_manifest(
        commit, campaign["run_id"], records, bundle
    )
    manifest_raw = _canonical_bytes(manifest)
    _write_exclusive(run_directory / "source.tar", bundle)
    _write_exclusive(
        run_directory / "deployment_manifest.json", manifest_raw
    )
    _write_exclusive(
        run_directory / "policy_binding.json", policy_binding_raw
    )
    _write_exclusive(
        run_directory / "campaign.json", _canonical_bytes(campaign)
    )
    return (
        run_directory,
        campaign,
        records,
        bundle,
        manifest_raw,
        hashlib.sha256(manifest_raw).hexdigest(),
    )


def _plan(repo: Path, ssh_policy_manifest: Path | None = None) -> dict[str, Any]:
    policy_sha256: str | None = None
    if ssh_policy_manifest is None:
        discovered = shutil.which("git")
        if discovered is None:
            raise OperatorError("plan cannot locate a Git client")
        git_executable = Path(os.path.realpath(os.path.abspath(discovered)))
        git_snapshot = _regular_nofollow_snapshot(
            git_executable, repo=repo, maximum_bytes=1 << 28
        )
        git_sha256 = git_snapshot["sha256"]
        git_authority = "PLAN_DISCOVERED_CLIENT"
    else:
        policy = _load_ssh_policy(repo, ssh_policy_manifest)
        _revalidate_all_policy_snapshots(repo, policy)
        git_executable = policy["clients"]["git"]["path"]
        git_sha256 = policy["clients"]["git"]["snapshot"]["sha256"]
        policy_sha256 = policy["manifest"]["snapshot"]["sha256"]
        git_authority = "EXTERNAL_FROZEN_POLICY"
    commit, records = _repository_snapshot(
        repo, git_executable=git_executable
    )
    bundle = _bundle_bytes(records)
    result = {
        "default_operation": "PLAN_READ_ONLY",
        "deployment_bundle_byte_count": len(bundle),
        "deployment_bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "domain_scope": DOMAIN_SCOPE,
        "execute_required": True,
        "git_commit": commit,
        "git_client_authority": git_authority,
        "git_client_sha256": git_sha256,
        "network_connection_made": False,
        "operator_source_sha256": records[OPERATOR_RELATIVE_PATH]["sha256"],
        "schema_version": SCHEMA_VERSION,
        "traffic_process_started": False,
    }
    if policy_sha256 is not None:
        result["ssh_policy_manifest_sha256"] = policy_sha256
    return result


def _read_canonical_object(
    path: Path,
    name: str,
    *,
    repo: Path,
    maximum_bytes: int = 1 << 24,
) -> tuple[bytes, dict[str, Any]]:
    raw = _regular_nofollow_snapshot(
        path, repo=repo, maximum_bytes=maximum_bytes
    )["raw"]
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or b"\t" in raw:
        raise OperatorError(f"{name} encoding is not canonical")
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise OperatorError(f"{name} JSON is invalid") from error
    if type(value) is not dict or _canonical_bytes(value) != raw:
        raise OperatorError(f"{name} is not canonical JSON")
    return raw, value


def _trusted_platform_state_base() -> Path:
    """Return an environment-independent per-user platform-state base."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class _Guid(ctypes.Structure):
                _fields_ = (
                    ("data1", wintypes.DWORD),
                    ("data2", wintypes.WORD),
                    ("data3", wintypes.WORD),
                    ("data4", ctypes.c_ubyte * 8),
                )

            local_app_data = _Guid(
                0xF1B32785,
                0x6FBA,
                0x4FCF,
                (ctypes.c_ubyte * 8)(
                    0x9D, 0x55, 0x7B, 0x8E, 0x7F, 0x15, 0x70, 0x91
                ),
            )
            shell32 = ctypes.WinDLL("shell32", use_last_error=True)
            ole32 = ctypes.WinDLL("ole32", use_last_error=True)
            with _known_folder_com_scope(ole32):
                shell32.SHGetKnownFolderPath.argtypes = (
                    ctypes.POINTER(_Guid),
                    wintypes.DWORD,
                    wintypes.HANDLE,
                    ctypes.POINTER(ctypes.c_wchar_p),
                )
                shell32.SHGetKnownFolderPath.restype = ctypes.c_long
                ole32.CoTaskMemFree.argtypes = (ctypes.c_void_p,)
                ole32.CoTaskMemFree.restype = None
                output = ctypes.c_wchar_p()
                try:
                    result = shell32.SHGetKnownFolderPath(
                        ctypes.byref(local_app_data),
                        0,
                        None,
                        ctypes.byref(output),
                    )
                    if result != 0 or not output.value:
                        raise OperatorError(
                            "Windows Known Folder lookup failed"
                        )
                    base = Path(output.value)
                finally:
                    if output:
                        ole32.CoTaskMemFree(
                            ctypes.cast(output, ctypes.c_void_p)
                        )
        except (AttributeError, OSError, TypeError, ValueError) as error:
            raise OperatorError("Windows platform-state lookup failed") from error
    else:
        try:
            import pwd

            record = pwd.getpwuid(os.getuid())
            home = record.pw_dir
        except (ImportError, KeyError, OSError) as error:
            raise OperatorError("POSIX account database lookup failed") from error
        if type(home) is not str or not home or not os.path.isabs(home):
            raise OperatorError("POSIX account home is not absolute")
        base = Path(home) / ".local" / "state"
    resolved = Path(os.path.abspath(base))
    if not resolved.is_absolute():
        raise OperatorError("platform-state base is not absolute")
    return resolved


def _initialize_com_for_known_folder(ole32: object) -> bool:
    """Initialize COM and report whether this call must uninitialize it."""
    import ctypes
    from ctypes import wintypes

    ole32.CoInitializeEx.argtypes = (ctypes.c_void_p, wintypes.DWORD)
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = ()
    ole32.CoUninitialize.restype = None
    result = ole32.CoInitializeEx(None, 0x00000002)
    unsigned = int(result) & 0xFFFFFFFF
    if unsigned in {0x00000000, 0x00000001}:
        return True
    if unsigned == 0x80010106:
        # The thread is already initialized in a different apartment.  The
        # Known Folder call remains valid, but this function owns no COM count.
        return False
    raise OperatorError(f"COM initialization failed (0x{unsigned:08x})")


@contextlib.contextmanager
def _known_folder_com_scope(ole32: object):
    owned = _initialize_com_for_known_folder(ole32)
    try:
        yield
    finally:
        if owned:
            ole32.CoUninitialize()


def _authority_control_directory() -> Path:
    return _trusted_platform_state_base() / "NaturePaper_PINN_ST"


def _authority_control_paths() -> dict[str, Path]:
    base = _authority_control_directory()
    return {
        "fault": base / STATE_FAULT_FILENAME,
        "fault_pending": base / STATE_FAULT_PENDING_FILENAME,
        "head": base / STATE_HEAD_FILENAME,
        "head_pending": base / STATE_HEAD_PENDING_FILENAME,
        "locator": base / STATE_LOCATOR_FILENAME,
        "lock": base / STATE_LOCK_FILENAME,
    }


def _control_path_binding_sha256(label: str, path: Path) -> str:
    if label not in {"fault", "head", "locator", "lock"}:
        raise OperatorError("control-path binding label is invalid")
    normalized = os.path.normcase(os.path.realpath(os.path.abspath(path)))
    try:
        encoded = normalized.encode("utf-8", errors="strict")
    except UnicodeError as error:
        raise OperatorError("control path is not strict UTF-8") from error
    return hashlib.sha256(
        _CONTROL_PATH_BINDING_DOMAIN
        + label.encode("ascii")
        + b"\x00"
        + encoded
    ).hexdigest()


def _canonical_object_from_raw(raw: bytes, name: str) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or b"\t" in raw:
        raise OperatorError(f"{name} encoding is not canonical")
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise OperatorError(f"{name} JSON is invalid") from error
    if type(value) is not dict or _canonical_bytes(value) != raw:
        raise OperatorError(f"{name} is not canonical JSON")
    return value


def _read_lock_descriptor(descriptor: int) -> bytes:
    before = os.fstat(descriptor)
    if (
        not stat.S_ISREG(before.st_mode)
        or _is_reparse_stat(before)
        or before.st_size < 1
        or before.st_size > (1 << 20)
    ):
        raise OperatorError("authority lock anchor is not a bounded regular file")
    os.lseek(descriptor, 0, os.SEEK_SET)
    chunks: list[bytes] = []
    remaining = before.st_size
    while remaining:
        chunk = os.read(descriptor, min(remaining, 65536))
        if not chunk:
            raise OperatorError("authority lock anchor read was truncated")
        chunks.append(chunk)
        remaining -= len(chunk)
    if os.read(descriptor, 1):
        raise OperatorError("authority lock anchor grew during read")
    after = os.fstat(descriptor)
    identity_fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
    if any(getattr(before, name) != getattr(after, name) for name in identity_fields):
        raise OperatorError("authority lock anchor drifted during read")
    return b"".join(chunks)


def _acquire_kernel_lock(descriptor: int) -> object:
    if os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes

        class _Overlapped(ctypes.Structure):
            _fields_ = (
                ("internal", ctypes.c_size_t),
                ("internal_high", ctypes.c_size_t),
                ("offset", wintypes.DWORD),
                ("offset_high", wintypes.DWORD),
                ("event", wintypes.HANDLE),
            )

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.LockFileEx.argtypes = (
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(_Overlapped),
        )
        kernel32.LockFileEx.restype = wintypes.BOOL
        overlapped = _Overlapped()
        handle = wintypes.HANDLE(msvcrt.get_osfhandle(descriptor))
        flags = 0x00000002 | 0x00000001
        if not kernel32.LockFileEx(
            handle, flags, 0, 1, 0, ctypes.byref(overlapped)
        ):
            error = ctypes.get_last_error()
            if error in {32, 33, 36, 158}:
                raise OperatorError("authority kernel lock is held")
            raise OperatorError(f"authority kernel lock failed ({error})")
        return kernel32, handle, overlapped
    try:
        import fcntl

        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        raise OperatorError("authority kernel lock is held") from error
    except OSError as error:
        raise OperatorError("authority kernel lock failed") from error
    return None


def _release_kernel_lock(descriptor: int, token: object) -> None:
    if os.name == "nt":
        import ctypes

        kernel32, handle, overlapped = token
        from ctypes import wintypes

        kernel32.UnlockFileEx.argtypes = (
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(type(overlapped)),
        )
        kernel32.UnlockFileEx.restype = wintypes.BOOL
        if not kernel32.UnlockFileEx(
            handle, 0, 1, 0, ctypes.byref(overlapped)
        ):
            raise OperatorError("authority kernel unlock failed")
        return
    import fcntl

    fcntl.flock(descriptor, fcntl.LOCK_UN)


@contextlib.contextmanager
def _authority_kernel_lock(repo: Path):
    global _AUTHORITY_LOCK_CONTEXT
    if _AUTHORITY_LOCK_CONTEXT is not None:
        raise OperatorError("authority kernel lock is already active")
    path = _outside_repository(_authority_control_paths()["lock"], repo)
    flags = os.O_RDWR
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
    except OSError as error:
        raise OperatorError("authority lock anchor cannot be opened") from error
    token: object | None = None
    try:
        token = _acquire_kernel_lock(descriptor)
        raw = _read_lock_descriptor(descriptor)
        lock = _canonical_object_from_raw(raw, "authority lock anchor")
        _AUTHORITY_LOCK_CONTEXT = {
            "lock": lock,
            "path": path,
            "path_binding_sha256": _control_path_binding_sha256("lock", path),
            "raw": raw,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        yield _AUTHORITY_LOCK_CONTEXT
    finally:
        _AUTHORITY_LOCK_CONTEXT = None
        try:
            if token is not None:
                _release_kernel_lock(descriptor, token)
        finally:
            os.close(descriptor)


def _require_authority_lock() -> dict[str, Any]:
    if _AUTHORITY_LOCK_CONTEXT is None:
        raise OperatorError("authority read requires the cross-process kernel lock")
    return _AUTHORITY_LOCK_CONTEXT


def _state_root_binding_sha256(state_root: Path) -> str:
    normalized = os.path.normcase(
        os.path.realpath(os.path.abspath(state_root))
    )
    try:
        encoded = normalized.encode("utf-8", errors="strict")
    except UnicodeError as error:
        raise OperatorError("state-root path is not strict UTF-8") from error
    return hashlib.sha256(_STATE_ROOT_BINDING_DOMAIN + encoded).hexdigest()


def _sequence_inventory_sha256(
    records: Sequence[tuple[int, bytes]],
) -> str:
    digest = hashlib.sha256()
    digest.update(_LEDGER_INVENTORY_DOMAIN)
    for sequence, raw in records:
        if type(sequence) is not int or sequence < 1 or sequence > MAX_SEQUENCE:
            raise OperatorError("sequence inventory index is invalid")
        if type(raw) is not bytes:
            raise OperatorError("sequence inventory bytes are invalid")
        name = f"sequence-{sequence:020d}.json".encode("ascii")
        digest.update(name)
        digest.update(b"\x00")
        digest.update(str(len(raw)).encode("ascii"))
        digest.update(b"\x00")
        digest.update(hashlib.sha256(raw).hexdigest().encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def _validate_sequence_ledger(
    ledger: Path,
    *,
    repo: Path,
    state_authority: dict[str, Any],
) -> dict[str, Any]:
    _require_authority_lock()
    required_authority = {
        "genesis_high_water",
        "genesis_inventory_sha256",
        "namespace_id",
    }
    if not required_authority.issubset(state_authority):
        raise OperatorError("sequence authority is incomplete")
    genesis_high_water = state_authority["genesis_high_water"]
    genesis_inventory_sha256 = state_authority[
        "genesis_inventory_sha256"
    ]
    namespace_id = state_authority["namespace_id"]
    if (
        type(genesis_high_water) is not int
        or genesis_high_water < 1
        or genesis_high_water > MAX_SEQUENCE
        or type(genesis_inventory_sha256) is not str
        or _SHA.fullmatch(genesis_inventory_sha256) is None
        or type(namespace_id) is not str
        or _ID.fullmatch(namespace_id) is None
    ):
        raise OperatorError("sequence authority is invalid")
    controlled = _outside_repository(ledger, repo)
    if not controlled.is_dir():
        raise OperatorError("sequence ledger is absent or not a directory")
    metadata_before = os.lstat(controlled)
    if controlled.is_symlink() or _is_reparse_stat(metadata_before):
        raise OperatorError("sequence ledger is a symlink or reparse point")
    declared_high_water = state_authority.get(
        "declared_high_water", state_authority.get("high_water")
    )
    if (
        declared_high_water is not None
        and (
            type(declared_high_water) is not int
            or declared_high_water < 1
            or declared_high_water > MAX_SEQUENCE_LEDGER_ENTRIES
        )
    ):
        raise OperatorError("sequence ledger scan bound is invalid")
    scan_limit = MAX_SEQUENCE_LEDGER_ENTRIES
    if declared_high_water is not None:
        scan_limit = min(
            scan_limit,
            max(declared_high_water, genesis_high_water) + 1,
        )
    entry_count = 0
    high_water = 0
    try:
        with os.scandir(controlled) as children:
            for child in children:
                entry_count += 1
                if entry_count > scan_limit:
                    raise OperatorError("sequence ledger exceeds its scan bound")
                match = _SEQUENCE_FILE.fullmatch(child.name)
                if match is None:
                    raise OperatorError(
                        "sequence ledger contains an unexpected entry"
                    )
                sequence = int(match.group(1))
                if sequence < 1 or sequence > MAX_SEQUENCE_LEDGER_ENTRIES:
                    raise OperatorError("sequence ledger filename is invalid")
                child_metadata = child.stat(follow_symlinks=False)
                if (
                    not stat.S_ISREG(child_metadata.st_mode)
                    or _is_reparse_stat(child_metadata)
                ):
                    raise OperatorError(
                        "sequence ledger contains a non-regular entry"
                    )
                high_water = max(high_water, sequence)
        metadata_after = os.lstat(controlled)
    except OperatorError:
        raise
    except OSError as error:
        raise OperatorError("sequence ledger cannot be enumerated") from error
    directory_signature = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_mode,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
        getattr(item, "st_file_attributes", 0),
    )
    if (
        directory_signature(metadata_before) != directory_signature(metadata_after)
        or stat.S_ISLNK(metadata_after.st_mode)
        or _is_reparse_stat(metadata_after)
        or not stat.S_ISDIR(metadata_after.st_mode)
    ):
        raise OperatorError("sequence ledger directory drifted during enumeration")
    if entry_count == 0:
        raise OperatorError("sequence ledger is empty and cannot be initialized")
    if entry_count != high_water:
        raise OperatorError("sequence ledger is not contiguous from one")
    raw_records: list[tuple[int, bytes]] = []
    reservations: list[dict[str, Any]] = []
    capture_ids: set[str] = set()
    run_roles: set[tuple[str, str]] = set()
    valid_roles = {item[0] for item in _ROLE_ORDER}
    legacy_reservation_keys = {
        "capture_id",
        "capture_sequence",
        "git_commit",
        "policy_binding_sha256",
        "reserved_at_utc",
        "role_id",
        "run_id",
        "schema_version",
        "status",
    }
    chained_reservation_keys = legacy_reservation_keys | {
        "namespace_id",
        "previous_inventory",
    }
    for sequence in range(1, high_water + 1):
        try:
            raw, reservation = _read_canonical_object(
                controlled / f"sequence-{sequence:020d}.json",
                "sequence reservation",
                repo=repo,
                maximum_bytes=MAX_SEQUENCE_RESERVATION_BYTES,
            )
        except OperatorError as error:
            raise OperatorError(
                "sequence ledger contains a noncanonical reservation"
            ) from error
        capture_id = reservation.get("capture_id")
        run_id = reservation.get("run_id")
        role_id = reservation.get("role_id")
        run_role = (run_id, role_id)
        expected_keys = (
            legacy_reservation_keys
            if sequence <= genesis_high_water
            else chained_reservation_keys
        )
        previous_inventory = reservation.get("previous_inventory")
        expected_previous_inventory = {
            "high_water": sequence - 1,
            "inventory_sha256": _sequence_inventory_sha256(raw_records),
            "tail_sha256": (
                hashlib.sha256(raw_records[-1][1]).hexdigest()
                if raw_records
                else None
            ),
        }
        if (
            set(reservation) != expected_keys
            or reservation.get("schema_version")
            != (
                SCHEMA_VERSION
                if sequence <= genesis_high_water
                else CHAINED_RESERVATION_SCHEMA_VERSION
            )
            or reservation.get("status") != "RESERVED_NEVER_REUSE"
            or type(reservation.get("capture_sequence")) is not int
            or reservation.get("capture_sequence") != sequence
            or type(capture_id) is not str
            or _ID.fullmatch(capture_id) is None
            or capture_id in capture_ids
            or type(run_id) is not str
            or _ID.fullmatch(run_id) is None
            or type(role_id) is not str
            or role_id not in valid_roles
            or run_role in run_roles
            or type(reservation.get("git_commit")) is not str
            or _COMMIT.fullmatch(reservation["git_commit"]) is None
            or type(reservation.get("policy_binding_sha256")) is not str
            or _SHA.fullmatch(reservation["policy_binding_sha256"]) is None
            or type(reservation.get("reserved_at_utc")) is not str
            or _UTC_TIMESTAMP.fullmatch(reservation["reserved_at_utc"])
            is None
            or (
                sequence > genesis_high_water
                and (
                    reservation.get("namespace_id") != namespace_id
                    or type(previous_inventory) is not dict
                    or set(previous_inventory)
                    != {"high_water", "inventory_sha256", "tail_sha256"}
                    or previous_inventory != expected_previous_inventory
                )
            )
        ):
            raise OperatorError("sequence ledger reservation schema differs")
        capture_ids.add(capture_id)
        run_roles.add(run_role)
        raw_records.append((sequence, raw))
        reservations.append(reservation)
    for sequence, expected_raw in raw_records:
        observed_raw = _regular_nofollow_snapshot(
            controlled / f"sequence-{sequence:020d}.json",
            repo=repo,
            maximum_bytes=MAX_SEQUENCE_RESERVATION_BYTES,
        )["raw"]
        if observed_raw != expected_raw:
            raise OperatorError("sequence ledger reservation drifted during validation")
    try:
        metadata_final = os.lstat(controlled)
    except OSError as error:
        raise OperatorError("sequence ledger cannot be revalidated") from error
    if (
        directory_signature(metadata_before) != directory_signature(metadata_final)
        or stat.S_ISLNK(metadata_final.st_mode)
        or _is_reparse_stat(metadata_final)
        or not stat.S_ISDIR(metadata_final.st_mode)
    ):
        raise OperatorError("sequence ledger directory drifted during validation")
    if high_water < genesis_high_water:
        raise OperatorError("sequence ledger predates the frozen genesis")
    if (
        _sequence_inventory_sha256(raw_records[:genesis_high_water])
        != genesis_inventory_sha256
    ):
        raise OperatorError("sequence ledger genesis inventory differs")
    return {
        "high_water": high_water,
        "inventory_sha256": _sequence_inventory_sha256(raw_records),
        "reservations": reservations,
        "tail_sha256": hashlib.sha256(raw_records[-1][1]).hexdigest(),
    }


def _state_head_payload(
    *,
    locator_sha256: str,
    namespace_id: str,
    state_root_binding_sha256: str,
    ledger: dict[str, Any],
) -> dict[str, Any]:
    return {
        "high_water": ledger["high_water"],
        "inventory_sha256": ledger["inventory_sha256"],
        "namespace_id": namespace_id,
        "schema_version": STATE_HEAD_SCHEMA_VERSION,
        "state_locator_sha256": locator_sha256,
        "state_root_binding_sha256": state_root_binding_sha256,
        "status": STATE_HEAD_STATUS,
        "tail_sha256": ledger["tail_sha256"],
    }


def _state_lock_payload(
    namespace_id: str, state_root_binding_sha256: str
) -> dict[str, Any]:
    return {
        "namespace_id": namespace_id,
        "schema_version": STATE_LOCK_SCHEMA_VERSION,
        "state_root_binding_sha256": state_root_binding_sha256,
        "status": STATE_LOCK_STATUS,
    }


def _state_fault_clear_payload(
    namespace_id: str, state_root_binding_sha256: str
) -> dict[str, Any]:
    return {
        "namespace_id": namespace_id,
        "schema_version": STATE_FAULT_SCHEMA_VERSION,
        "state_root_binding_sha256": state_root_binding_sha256,
        "status": STATE_FAULT_CLEAR_STATUS,
    }


def _replace_canonical_control_file(
    target: Path,
    pending: Path,
    raw: bytes,
) -> None:
    if pending.exists() or pending.is_symlink():
        raise OperatorError("authority pending mutation already exists")
    _write_exclusive(pending, raw, retain_on_failure=True)
    try:
        os.replace(pending, target)
        _fsync_parent(target)
        if target.read_bytes() != raw:
            raise OperatorError("authority replacement readback differs")
    except BaseException:
        # A pending file or the replaced target is evidence.  Neither is ever
        # removed automatically after a failed authority mutation.
        raise


def _latch_authority_fault(
    *,
    stage: str,
    state_authority: dict[str, Any],
) -> None:
    if _ID.fullmatch(stage) is None:
        raise OperatorError("authority fault stage is invalid")
    paths = _authority_control_paths()
    payload = {
        "failure_stage": stage,
        "head_sha256_before": state_authority["head_sha256"],
        "namespace_id": state_authority["namespace_id"],
        "observed_at_utc": _now(),
        "schema_version": STATE_FAULT_SCHEMA_VERSION,
        "state_root_binding_sha256": state_authority[
            "state_root_binding_sha256"
        ],
        "status": STATE_FAULT_LATCHED_STATUS,
    }
    _replace_canonical_control_file(
        paths["fault"], paths["fault_pending"], _canonical_bytes(payload)
    )


def _fail_with_fault_latch(
    message: str,
    *,
    stage: str,
    state_authority: dict[str, Any],
) -> NoReturn:
    try:
        _latch_authority_fault(
            stage=stage,
            state_authority=state_authority,
        )
    except BaseException as latch_error:
        raise OperatorError(
            f"{message}; durable authority fault latch also failed"
        ) from latch_error
    raise OperatorError(message)


def _load_state_authority(repo: Path, state_root: Path) -> dict[str, Any]:
    lock_context = _require_authority_lock()
    controlled_root = _outside_repository(state_root, repo)
    if not controlled_root.is_dir():
        raise OperatorError(
            "state-root is uninitialized; automatic bootstrap is forbidden"
        )
    paths = _authority_control_paths()
    locator_raw, locator = _read_canonical_object(
        paths["locator"], "state locator", repo=repo
    )
    locator_keys = {
        "clear_fault_sha256",
        "genesis_high_water",
        "genesis_inventory_sha256",
        "lock_anchor_sha256",
        "namespace_id",
        "namespace_marker_sha256",
        "schema_version",
        "state_root_binding_sha256",
        "status",
    }
    if (
        set(locator) != locator_keys
        or locator.get("schema_version") != STATE_LOCATOR_SCHEMA_VERSION
        or locator.get("status") != STATE_LOCATOR_STATUS
        or type(locator.get("namespace_id")) is not str
        or _ID.fullmatch(locator["namespace_id"]) is None
        or type(locator.get("genesis_high_water")) is not int
        or locator["genesis_high_water"] < 1
        or locator["genesis_high_water"] > MAX_SEQUENCE
        or type(locator.get("genesis_inventory_sha256")) is not str
        or _SHA.fullmatch(locator["genesis_inventory_sha256"]) is None
        or type(locator.get("namespace_marker_sha256")) is not str
        or _SHA.fullmatch(locator["namespace_marker_sha256"]) is None
        or type(locator.get("state_root_binding_sha256")) is not str
        or _SHA.fullmatch(locator["state_root_binding_sha256"]) is None
        or type(locator.get("lock_anchor_sha256")) is not str
        or _SHA.fullmatch(locator["lock_anchor_sha256"]) is None
        or type(locator.get("clear_fault_sha256")) is not str
        or _SHA.fullmatch(locator["clear_fault_sha256"]) is None
    ):
        raise OperatorError("state locator schema differs")
    expected_lock = _state_lock_payload(
        locator["namespace_id"], locator["state_root_binding_sha256"]
    )
    if (
        lock_context["path"] != _outside_repository(paths["lock"], repo)
        or lock_context["lock"] != expected_lock
        or lock_context["sha256"] != locator["lock_anchor_sha256"]
    ):
        raise OperatorError("authority lock anchor differs")
    if locator["state_root_binding_sha256"] != _state_root_binding_sha256(
        controlled_root
    ):
        raise OperatorError("replacement state-root or migration is forbidden")
    marker_raw, marker = _read_canonical_object(
        controlled_root / SEQUENCE_NAMESPACE_FILENAME,
        "sequence namespace marker",
        repo=repo,
    )
    if (
        set(marker) != {"namespace_id", "schema_version", "status"}
        or marker.get("schema_version") != SEQUENCE_NAMESPACE_SCHEMA_VERSION
        or marker.get("status") != SEQUENCE_NAMESPACE_STATUS
        or marker.get("namespace_id") != locator["namespace_id"]
        or hashlib.sha256(marker_raw).hexdigest()
        != locator["namespace_marker_sha256"]
    ):
        raise OperatorError("sequence namespace marker differs")
    locator_sha256 = hashlib.sha256(locator_raw).hexdigest()
    authority = {
        "fault_path_binding_sha256": _control_path_binding_sha256(
            "fault", paths["fault"]
        ),
        "genesis_high_water": locator["genesis_high_water"],
        "genesis_inventory_sha256": locator[
            "genesis_inventory_sha256"
        ],
        "head_path_binding_sha256": _control_path_binding_sha256(
            "head", paths["head"]
        ),
        "head_sha256": "0" * 64,
        "locator_path_binding_sha256": _control_path_binding_sha256(
            "locator", paths["locator"]
        ),
        "locator_sha256": locator_sha256,
        "lock_path_binding_sha256": lock_context["path_binding_sha256"],
        "marker_sha256": hashlib.sha256(marker_raw).hexdigest(),
        "namespace_id": locator["namespace_id"],
        "state_root_binding_sha256": locator[
            "state_root_binding_sha256"
        ],
    }
    if paths["fault_pending"].exists() or paths["fault_pending"].is_symlink():
        raise OperatorError("authority fault mutation is incomplete")
    fault_raw, fault = _read_canonical_object(
        paths["fault"], "authority fault state", repo=repo
    )
    if fault.get("status") != STATE_FAULT_CLEAR_STATUS:
        raise OperatorError("durable authority fault latch requires manual review")
    if (
        fault
        != _state_fault_clear_payload(
            locator["namespace_id"], locator["state_root_binding_sha256"]
        )
        or hashlib.sha256(fault_raw).hexdigest()
        != locator["clear_fault_sha256"]
    ):
        raise OperatorError("authority clear-fault state differs")
    if paths["head_pending"].exists() or paths["head_pending"].is_symlink():
        _fail_with_fault_latch(
            "authority head mutation is incomplete",
            stage="HEAD_PENDING_PRESENT",
            state_authority=authority,
        )
    try:
        head_raw, head = _read_canonical_object(
            paths["head"],
            "mutable authority head",
            repo=repo,
            maximum_bytes=1 << 20,
        )
    except BaseException:
        _fail_with_fault_latch(
            "mutable authority head cannot be validated",
            stage="HEAD_VALIDATION_FAILED",
            state_authority=authority,
        )
    head_keys = {
        "high_water",
        "inventory_sha256",
        "namespace_id",
        "schema_version",
        "state_locator_sha256",
        "state_root_binding_sha256",
        "status",
        "tail_sha256",
    }
    if (
        set(head) != head_keys
        or head.get("schema_version") != STATE_HEAD_SCHEMA_VERSION
        or head.get("status") != STATE_HEAD_STATUS
        or head.get("namespace_id") != locator["namespace_id"]
        or head.get("state_locator_sha256") != locator_sha256
        or head.get("state_root_binding_sha256")
        != locator["state_root_binding_sha256"]
        or type(head.get("high_water")) is not int
        or not 1 <= head["high_water"] <= MAX_SEQUENCE_LEDGER_ENTRIES
        or type(head.get("inventory_sha256")) is not str
        or _SHA.fullmatch(head["inventory_sha256"]) is None
        or type(head.get("tail_sha256")) is not str
        or _SHA.fullmatch(head["tail_sha256"]) is None
    ):
        _fail_with_fault_latch(
            "mutable authority head cannot be validated",
            stage="HEAD_VALIDATION_FAILED",
            state_authority=authority,
        )
    authority["head_sha256"] = hashlib.sha256(head_raw).hexdigest()
    try:
        ledger = _validate_sequence_ledger(
            controlled_root / "ledger",
            repo=repo,
            state_authority={
                **authority,
                "declared_high_water": head["high_water"],
            },
        )
    except BaseException:
        _fail_with_fault_latch(
            "sequence ledger validation failed",
            stage="LEDGER_VALIDATION_FAILED",
            state_authority=authority,
        )
    expected_head = _state_head_payload(
        locator_sha256=locator_sha256,
        namespace_id=locator["namespace_id"],
        state_root_binding_sha256=locator["state_root_binding_sha256"],
        ledger=ledger,
    )
    if head != expected_head:
        _fail_with_fault_latch(
            "ledger and mutable authority head differ",
            stage="LEDGER_HEAD_MISMATCH",
            state_authority=authority,
        )
    return {**authority, **ledger}


def _revalidate_state_authority(
    repo: Path,
    state_root: Path,
    expected: dict[str, Any],
) -> dict[str, Any]:
    observed = _load_state_authority(repo, state_root)
    exact_fields = (
        "fault_path_binding_sha256",
        "genesis_high_water",
        "genesis_inventory_sha256",
        "head_path_binding_sha256",
        "head_sha256",
        "locator_sha256",
        "locator_path_binding_sha256",
        "lock_path_binding_sha256",
        "marker_sha256",
        "namespace_id",
        "state_root_binding_sha256",
        "high_water",
        "inventory_sha256",
        "tail_sha256",
    )
    if any(observed[name] != expected[name] for name in exact_fields):
        raise OperatorError("state authority drifted during the operation")
    return observed


def _validate_campaign_and_ledger(
    campaign: dict[str, Any],
    *,
    repo: Path,
    state_root: Path,
    run_id: str,
    commit: str,
    policy_binding_sha256: str,
    state_authority: dict[str, Any],
) -> list[dict[str, Any]]:
    _validate_sequence_ledger(
        state_root / "ledger",
        repo=repo,
        state_authority=state_authority,
    )
    if (
        set(campaign)
        != {
            "captures",
            "git_commit",
            "policy_binding_sha256",
            "run_id",
            "schema_version",
        }
        or campaign["schema_version"] != SCHEMA_VERSION
        or campaign["run_id"] != run_id
        or campaign["git_commit"] != commit
        or campaign["policy_binding_sha256"] != policy_binding_sha256
    ):
        raise OperatorError("campaign identity/schema differs")
    captures = campaign["captures"]
    if type(captures) is not list or len(captures) != len(_ROLE_ORDER):
        raise OperatorError("campaign capture registry differs")
    previous_sequence = 0
    observed_ids = set()
    for capture, expected in zip(captures, _ROLE_ORDER):
        role_id, host_slot, _label = expected
        if (
            type(capture) is not dict
            or set(capture)
            != {"capture_id", "capture_sequence", "host_slot", "role_id"}
            or capture["role_id"] != role_id
            or capture["host_slot"] != host_slot
            or type(capture["capture_id"]) is not str
            or _ID.fullmatch(capture["capture_id"]) is None
            or capture["capture_id"] in observed_ids
            or type(capture["capture_sequence"]) is not int
            or capture["capture_sequence"] <= previous_sequence
            or capture["capture_sequence"] > MAX_SEQUENCE
        ):
            raise OperatorError("campaign capture reservation differs")
        observed_ids.add(capture["capture_id"])
        previous_sequence = capture["capture_sequence"]
        _ledger_raw, ledger_record = _read_canonical_object(
            state_root
            / "ledger"
            / f"sequence-{capture['capture_sequence']:020d}.json",
            "sequence reservation",
            repo=repo,
        )
        if (
            set(ledger_record)
            != {
                "capture_id",
                "capture_sequence",
                "git_commit",
                "namespace_id",
                "policy_binding_sha256",
                "previous_inventory",
                "reserved_at_utc",
                "role_id",
                "run_id",
                "schema_version",
                "status",
            }
            or ledger_record["schema_version"]
            != CHAINED_RESERVATION_SCHEMA_VERSION
            or ledger_record["status"] != "RESERVED_NEVER_REUSE"
            or ledger_record["run_id"] != run_id
            or ledger_record["git_commit"] != commit
            or ledger_record["policy_binding_sha256"]
            != policy_binding_sha256
            or ledger_record["namespace_id"]
            != state_authority["namespace_id"]
            or ledger_record["capture_id"] != capture["capture_id"]
            or ledger_record["capture_sequence"]
            != capture["capture_sequence"]
            or ledger_record["role_id"] != role_id
            or type(ledger_record["reserved_at_utc"]) is not str
            or _UTC_TIMESTAMP.fullmatch(ledger_record["reserved_at_utc"])
            is None
        ):
            raise OperatorError("sequence reservation differs from campaign")
    return captures


def _transfer_only(arguments: argparse.Namespace) -> dict[str, Any]:
    _require_isolated_operator()
    repo = Path(os.path.abspath(arguments.repo))
    with _authority_kernel_lock(repo):
        return _transfer_only_locked(arguments, repo)


def _reject_transfer_failure_authority(
    run_directory: Path,
    *,
    expected_run_directory_snapshot: tuple[int, ...] | None = None,
) -> tuple[int, ...]:
    def directory_signature(item: os.stat_result) -> tuple[int, ...]:
        return (
            item.st_dev,
            item.st_ino,
            item.st_mode,
            item.st_size,
            item.st_mtime_ns,
            item.st_ctime_ns,
            getattr(item, "st_file_attributes", 0),
        )

    try:
        before = run_directory.lstat()
    except OSError as error:
        raise OperatorError(
            "campaign failure authority cannot be checked"
        ) from error
    if (
        stat.S_ISLNK(before.st_mode)
        or _is_reparse_stat(before)
        or not stat.S_ISDIR(before.st_mode)
    ):
        raise OperatorError("campaign failure authority cannot be checked")
    before_signature = directory_signature(before)
    for filename in (
        "deployment_campaign.failure.json",
        "campaign.failure.json",
    ):
        try:
            (run_directory / filename).lstat()
        except FileNotFoundError:
            continue
        except OSError as error:
            raise OperatorError(
                "campaign failure authority cannot be checked"
            ) from error
        raise OperatorError("campaign failure record prevents transfer recovery")
    if (
        expected_run_directory_snapshot is not None
        and before_signature != expected_run_directory_snapshot
    ):
        raise OperatorError("campaign failure authority cannot be checked")
    try:
        after = run_directory.lstat()
    except OSError as error:
        raise OperatorError(
            "campaign failure authority cannot be checked"
        ) from error
    if (
        before_signature != directory_signature(after)
        or stat.S_ISLNK(after.st_mode)
        or _is_reparse_stat(after)
        or not stat.S_ISDIR(after.st_mode)
    ):
        raise OperatorError("campaign failure authority cannot be checked")
    return before_signature


def _transfer_only_locked(
    arguments: argparse.Namespace, repo: Path
) -> dict[str, Any]:
    state_root = _outside_repository(arguments.state_root, repo)
    state_authority = _load_state_authority(repo, state_root)
    run_id = _safe_id(arguments.run_id, "run_id")
    capture_id = _safe_id(arguments.capture_id, "capture_id")
    run_directory = state_root / "runs" / run_id
    expected_run_directory_snapshot = _reject_transfer_failure_authority(
        run_directory
    )
    external_policy = _load_ssh_policy(
        repo, arguments.ssh_policy_manifest
    )
    policies = {
        slot_id: _validate_ssh_policy(repo, external_policy, slot_id)
        for slot_id in ("GPU1", "GPU2")
    }
    _require_distinct_slot_targets(policies)
    policy_binding = _policy_binding(external_policy, policies)
    _campaign_raw, campaign = _read_canonical_object(
        run_directory / "campaign.json", "campaign", repo=repo
    )
    policy_binding_raw, stored_policy_binding = _read_canonical_object(
        run_directory / "policy_binding.json", "policy binding", repo=repo
    )
    policy_binding_sha256 = _validate_recovery_policy_binding(
        policy_binding_raw,
        stored_policy_binding,
        campaign,
        policy_binding,
    )
    _revalidate_all_policy_snapshots(repo, external_policy)
    commit, records = _repository_snapshot(
        repo, git_executable=external_policy["clients"]["git"]["path"]
    )
    _revalidate_all_policy_snapshots(repo, external_policy)
    captures = _validate_campaign_and_ledger(
        campaign,
        repo=repo,
        state_root=state_root,
        run_id=run_id,
        commit=commit,
        policy_binding_sha256=policy_binding_sha256,
        state_authority=state_authority,
    )
    state_authority = _revalidate_state_authority(
        repo, state_root, state_authority
    )
    manifest_raw, manifest = _read_canonical_object(
        run_directory / "deployment_manifest.json",
        "deployment manifest",
        repo=repo,
    )
    bundle = _bundle_bytes(records)
    expected_manifest = _deployment_manifest(commit, run_id, records, bundle)
    if (
        campaign.get("schema_version") != SCHEMA_VERSION
        or campaign.get("run_id") != run_id
        or campaign.get("git_commit") != commit
        or manifest.get("schema_version") != MANIFEST_SCHEMA_VERSION
        or manifest.get("run_id") != run_id
        or manifest.get("git_commit") != commit
        or manifest != expected_manifest
    ):
        raise OperatorError("recovery state differs from the current frozen commit")
    local_bundle = _regular_nofollow_snapshot(
        run_directory / "source.tar",
        repo=repo,
        maximum_bytes=len(bundle),
    )["raw"]
    if local_bundle != bundle:
        raise OperatorError("recovery bundle differs from the frozen commit")
    matches = [item for item in captures if item.get("capture_id") == capture_id]
    if len(matches) != 1:
        raise OperatorError("capture_id is not uniquely reserved in this run")
    reservation = {**matches[0], "run_id": run_id}
    slot_id = reservation["host_slot"]
    if slot_id not in policies:
        raise OperatorError("capture reservation host slot is invalid")
    state_authority = _revalidate_state_authority(
        repo, state_root, state_authority
    )
    _reject_transfer_failure_authority(
        run_directory,
        expected_run_directory_snapshot=expected_run_directory_snapshot,
    )
    raw, session = _capture_remote(
        mode="transfer-only",
        repo=repo,
        run_directory=run_directory,
        external_policy=external_policy,
        slot_id=slot_id,
        effective_policy=policies[slot_id],
        reservation=reservation,
        commit=commit,
        manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
        policy_binding_sha256=policy_binding_sha256,
        lock_raw=records[LOCK_RELATIVE_PATH]["raw"],
        controlled_records=records,
    )
    state_authority = _revalidate_state_authority(
        repo, state_root, state_authority
    )
    _reject_transfer_failure_authority(
        run_directory,
        expected_run_directory_snapshot=expected_run_directory_snapshot,
    )
    final_raw = _regular_nofollow_snapshot(
        run_directory / "receipts" / f"{capture_id}.json",
        repo=repo,
        maximum_bytes=MAX_RECEIPT_BYTES,
    )["raw"]
    if final_raw != raw:
        raise OperatorError("transfer-only final receipt exact readback differs")
    expected_session_raw = _canonical_bytes(session)
    observed_session_raw = _regular_nofollow_snapshot(
        run_directory / "sessions" / f"{session['session_id']}.json",
        repo=repo,
        maximum_bytes=1 << 20,
    )["raw"]
    if observed_session_raw != expected_session_raw:
        raise OperatorError("transfer-only session audit exact readback differs")
    _reject_transfer_failure_authority(
        run_directory,
        expected_run_directory_snapshot=expected_run_directory_snapshot,
    )
    return {
        "capture_id": capture_id,
        "domain_scope": DOMAIN_SCOPE,
        "git_commit": commit,
        "mode": "TRANSFER_ONLY",
        "policy_binding_sha256": policy_binding_sha256,
        "receipt_byte_count": len(raw),
        "receipt_sha256": hashlib.sha256(raw).hexdigest(),
        "run_id": run_id,
        "schema_version": TRANSFER_RESULT_SCHEMA_VERSION,
        "sequence_ledger_high_water": state_authority["high_water"],
        "sequence_ledger_inventory_sha256": state_authority[
            "inventory_sha256"
        ],
        "sequence_namespace_id": state_authority["namespace_id"],
        "session_id": session["session_id"],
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
        "state_root_binding_sha256": state_authority[
            "state_root_binding_sha256"
        ],
        "traffic_process_started": False,
    }


def _execute(arguments: argparse.Namespace) -> dict[str, Any]:
    _require_isolated_operator()
    repo = Path(os.path.abspath(arguments.repo))
    with _authority_kernel_lock(repo):
        return _execute_locked(arguments, repo)


def _execute_locked(
    arguments: argparse.Namespace, repo: Path
) -> dict[str, Any]:
    state_root = _outside_repository(arguments.state_root, repo)
    state_authority = _load_state_authority(repo, state_root)
    external_policy = _load_ssh_policy(
        repo, arguments.ssh_policy_manifest
    )
    policies = {
        slot_id: _validate_ssh_policy(repo, external_policy, slot_id)
        for slot_id in ("GPU1", "GPU2")
    }
    _require_distinct_slot_targets(policies)
    policy_binding = _policy_binding(external_policy, policies)
    _revalidate_all_policy_snapshots(repo, external_policy)
    state_authority = _revalidate_state_authority(
        repo, state_root, state_authority
    )
    (
        run_directory,
        campaign,
        records,
        bundle,
        manifest_raw,
        manifest_sha,
    ) = _prepare_run(
        repo,
        state_root,
        git_executable=external_policy["clients"]["git"]["path"],
        policy_binding=policy_binding,
        state_authority=state_authority,
    )
    state_authority = _revalidate_state_authority(
        repo, state_root, state_authority
    )
    _revalidate_all_policy_snapshots(repo, external_policy)
    commit = campaign["git_commit"]
    _deploy_campaign(
        repo=repo,
        run_directory=run_directory,
        external_policy=external_policy,
        policies=policies,
        campaign=campaign,
        commit=commit,
        bundle=bundle,
        manifest_sha=manifest_sha,
        source_records=records,
    )
    lock_raw = records[LOCK_RELATIVE_PATH]["raw"]
    receipts: dict[str, bytes] = {}
    expected_receipts: dict[str, bytes] = {}
    expected_session_audits: dict[str, bytes] = {}
    expected_verification_raw: bytes | None = None

    def reject_campaign(stage: str, error: BaseException) -> NoReturn:
        _persist_campaign_failure(
            run_directory=run_directory,
            campaign=campaign,
            stage=stage,
            error=error,
            expected_receipts=expected_receipts,
            expected_session_audits=expected_session_audits,
            expected_verification=expected_verification_raw,
        )
        raise OperatorError(f"runtime campaign failed at {stage}") from error

    for reservation in campaign["captures"]:
        capture = {**reservation, "run_id": campaign["run_id"]}
        raw, session_audit = _capture_remote(
            mode="capture",
            repo=repo,
            run_directory=run_directory,
            external_policy=external_policy,
            slot_id=reservation["host_slot"],
            effective_policy=policies[reservation["host_slot"]],
            reservation=capture,
            commit=commit,
            manifest_sha256=manifest_sha,
            policy_binding_sha256=campaign["policy_binding_sha256"],
            lock_raw=lock_raw,
            controlled_records=records,
        )
        try:
            receipts[reservation["role_id"]] = raw
            expected_receipts[reservation["capture_id"]] = raw
            expected_session_audits[session_audit["session_id"]] = (
                _canonical_bytes(session_audit)
            )
        except BaseException as error:
            reject_campaign("campaign_capture_acceptance_binding", error)
        try:
            _revalidate_campaign_artifacts(
                repo=repo,
                run_directory=run_directory,
                expected_receipts=expected_receipts,
                expected_session_audits=expected_session_audits,
            )
        except BaseException as error:
            reject_campaign("campaign_post_capture_revalidation", error)
    stage = "campaign_pre_sv05_revalidation"
    try:
        state_authority = _revalidate_state_authority(
            repo, state_root, state_authority
        )
        _revalidate_campaign_artifacts(
            repo=repo,
            run_directory=run_directory,
            expected_receipts=expected_receipts,
            expected_session_audits=expected_session_audits,
        )
        stage = "campaign_sv05_aggregation"
        sv05 = _verify_sv05(
            records,
            lock_raw,
            receipts,
            campaign,
            repo=repo,
            external_policy=external_policy,
        )
        stage = "campaign_post_sv05_revalidation"
        _revalidate_campaign_artifacts(
            repo=repo,
            run_directory=run_directory,
            expected_receipts=expected_receipts,
            expected_session_audits=expected_session_audits,
        )
        state_authority = _revalidate_state_authority(
            repo, state_root, state_authority
        )
        stage = "campaign_verification_construction"
        result = {
            "deployment_manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(),
            "domain_scope": DOMAIN_SCOPE,
            "git_commit": commit,
            "policy_binding_sha256": campaign["policy_binding_sha256"],
            "research_authorized": False,
            "run_id": campaign["run_id"],
            "schema_version": EXECUTION_RESULT_SCHEMA_VERSION,
            "sequence_ledger_high_water": state_authority["high_water"],
            "sequence_ledger_inventory_sha256": state_authority[
                "inventory_sha256"
            ],
            "sequence_namespace_id": state_authority["namespace_id"],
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
            "state_root_binding_sha256": state_authority[
                "state_root_binding_sha256"
            ],
            "sv05": sv05,
            "traffic_process_started": False,
        }
        expected_verification_raw = _canonical_bytes(result)
        stage = "campaign_pre_verification_revalidation"
        _revalidate_campaign_artifacts(
            repo=repo,
            run_directory=run_directory,
            expected_receipts=expected_receipts,
            expected_session_audits=expected_session_audits,
        )
        stage = "campaign_verification_persistence"
        verification_path = run_directory / "verification.json"
        _write_exclusive(verification_path, expected_verification_raw)
        stage = "campaign_verification_readback"
        observed_verification_raw = _regular_nofollow_snapshot(
            verification_path,
            repo=repo,
            maximum_bytes=1 << 20,
        )["raw"]
        if observed_verification_raw != expected_verification_raw:
            raise OperatorError("campaign verification exact readback differs")
        stage = "campaign_post_verification_revalidation"
        _revalidate_campaign_artifacts(
            repo=repo,
            run_directory=run_directory,
            expected_receipts=expected_receipts,
            expected_session_audits=expected_session_audits,
            expected_verification=expected_verification_raw,
        )
        stage = "campaign_final_state_revalidation"
        state_authority = _revalidate_state_authority(
            repo, state_root, state_authority
        )
        stage = "campaign_final_artifact_revalidation"
        _revalidate_campaign_artifacts(
            repo=repo,
            run_directory=run_directory,
            expected_receipts=expected_receipts,
            expected_session_audits=expected_session_audits,
            expected_verification=expected_verification_raw,
        )
    except BaseException as error:
        reject_campaign(stage, error)
    return result


def _default_state_root() -> Path:
    return _authority_control_directory() / "runtime-attestation-v05"


def _default_state_locator() -> Path:
    return _authority_control_paths()["locator"]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Controlled operator for server runtime attestations."
    )
    parser.add_argument(
        "operation",
        nargs="?",
        choices=("plan", "execute", "transfer-only"),
        default="plan",
        help="plan is read-only and is the default",
    )
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--state-root", type=Path, default=_default_state_root())
    parser.add_argument("--ssh-policy-manifest", type=Path)
    parser.add_argument("--run-id")
    parser.add_argument("--capture-id")
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.operation == "plan":
            result = _plan(
                Path(os.path.abspath(arguments.repo)),
                arguments.ssh_policy_manifest,
            )
        elif arguments.operation == "execute":
            if arguments.ssh_policy_manifest is None:
                raise OperatorError(
                    "execute requires an external frozen SSH policy manifest"
                )
            result = _execute(arguments)
        else:
            if (
                arguments.ssh_policy_manifest is None
                or arguments.run_id is None
                or arguments.capture_id is None
            ):
                raise OperatorError(
                    "transfer-only requires the frozen policy and reserved IDs"
                )
            result = _transfer_only(arguments)
    except (OperatorError, OSError, ValueError) as error:
        print(f"runtime operator failed: {error}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(_canonical_bytes(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
