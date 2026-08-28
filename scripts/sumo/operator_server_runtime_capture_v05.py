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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence


SCHEMA_VERSION = "T2-SUMO-RUNTIME-OPERATOR-v0.1.0"
MANIFEST_SCHEMA_VERSION = "T2-SUMO-RUNTIME-DEPLOYMENT-MANIFEST-v0.1.0"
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
MAX_STDERR_BYTES = 2 << 20
MAX_SEQUENCE = (1 << 63) - 1
SSH_POLICY_SCHEMA_VERSION = "T2-SUMO-RUNTIME-SSH-POLICY-v0.1.0"
POLICY_BINDING_SCHEMA_VERSION = "T2-SUMO-RUNTIME-POLICY-BINDING-v0.1.0"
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


def _write_exclusive(path: Path, raw: bytes) -> None:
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
        if created:
            try:
                os.unlink(target)
            except OSError:
                pass
        raise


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
    run_id: str,
    capture_id: str,
    role_id: str,
    commit: str,
    policy_binding_sha256: str,
) -> int:
    if _SHA.fullmatch(policy_binding_sha256) is None:
        raise OperatorError("sequence policy binding is invalid")
    ledger.mkdir(parents=True, exist_ok=True)
    if ledger.is_symlink():
        raise OperatorError("sequence ledger is a symlink")
    while True:
        observed = [
            int(match.group(1))
            for item in ledger.iterdir()
            for match in (_SEQUENCE_FILE.fullmatch(item.name),)
            if match is not None
        ]
        highest = max(observed, default=0)
        if highest >= MAX_SEQUENCE:
            raise OperatorError("sequence ledger is saturated")
        sequence = highest + 1
        reservation = {
            "capture_id": capture_id,
            "capture_sequence": sequence,
            "git_commit": commit,
            "policy_binding_sha256": policy_binding_sha256,
            "reserved_at_utc": _now(),
            "role_id": role_id,
            "run_id": run_id,
            "schema_version": SCHEMA_VERSION,
            "status": "RESERVED_NEVER_REUSE",
        }
        target = ledger / f"sequence-{sequence:020d}.json"
        try:
            _write_exclusive(target, _canonical_bytes(reservation))
            return sequence
        except FileExistsError:
            continue


def _reserve_campaign(
    state_root: Path, commit: str, policy_binding_sha256: str
) -> dict[str, Any]:
    run_id = _new_run_id(commit)
    captures = []
    ledger = state_root / "ledger"
    for role_id, host_slot, label in _ROLE_ORDER:
        capture_id = _new_capture_id(label)
        sequence = _reserve_sequence(
            ledger,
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
    try:
        result = subprocess.run(
            [
                *_ssh_base(external_policy, slot_id, verbose=True),
                alias,
                remote_command,
            ],
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=_client_environment(),
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise OperatorError("SSH operation failed") from error
    finally:
        _revalidate_policy_snapshot(repo, external_policy, slot_id)
    if len(result.stderr) > MAX_STDERR_BYTES or result.returncode != 0:
        raise OperatorError("SSH operation did not complete")
    return result.stdout, _session_record(
        result.stderr, effective_policy, session_id
    )


def _remote_relative(run_id: str, commit: str) -> str:
    _safe_id(run_id, "run_id")
    if _COMMIT.fullmatch(commit) is None:
        raise OperatorError("commit identifier is invalid")
    return f"{REMOTE_BASE}/{run_id}/{commit}"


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
    _, bootstrap_session = _run_ssh_text(
        repo, external_policy, slot_id, bootstrap, effective_policy
    )
    destination = f"{alias}:{relative}/"
    session_id = _new_session_id()
    _revalidate_policy_snapshot(repo, external_policy, slot_id)
    try:
        upload = subprocess.run(
            [
                *_ssh_base(
                    external_policy, slot_id, scp=True, verbose=True
                ),
                str(bundle_path),
                str(manifest_path),
                destination,
            ],
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=_client_environment(),
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise OperatorError("SCP deployment failed") from error
    finally:
        _revalidate_policy_snapshot(repo, external_policy, slot_id)
    if upload.returncode != 0 or len(upload.stderr) > MAX_STDERR_BYTES:
        raise OperatorError("SCP deployment did not complete")
    upload_session = _session_record(
        upload.stderr, effective_policy, session_id
    )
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
    _, extract_session = _run_ssh_text(
        repo, external_policy, slot_id, extract, effective_policy
    )
    return [bootstrap_session, upload_session, extract_session]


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
exec(compile(raw("runtime").decode("utf-8","strict"),runtime.__file__,"exec",dont_inherit=True,optimize=0),runtime.__dict__)
attestation_name="cascade_pinn.sumo.server_runtime_attestation_v05"
attestation=types.ModuleType(attestation_name)
attestation.__file__="/controlled/src/cascade_pinn/sumo/server_runtime_attestation_v05.py"
attestation.__package__="cascade_pinn.sumo"
sys.modules[attestation_name]=attestation
exec(compile(raw("attestation").decode("utf-8","strict"),attestation.__file__,"exec",dont_inherit=True,optimize=0),attestation.__dict__)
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
sys.stdout.buffer.write((json.dumps(result,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8"))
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
    attempt.parent.mkdir(exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(attempt, flags, 0o600)
    _revalidate_policy_snapshot(repo, external_policy, slot_id)
    try:
        result = subprocess.run(
            [
                *_ssh_base(external_policy, slot_id, verbose=True),
                alias,
                command,
            ],
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=descriptor,
            stderr=subprocess.PIPE,
            env=_client_environment(),
            timeout=420,
        )
        os.fsync(descriptor)
    except (OSError, subprocess.SubprocessError) as error:
        raise OperatorError("capture SSH session failed") from error
    finally:
        os.close(descriptor)
        _revalidate_policy_snapshot(repo, external_policy, slot_id)
    _fsync_parent(attempt)
    stderr = result.stderr
    if result.returncode != 0 or len(stderr) > MAX_STDERR_BYTES:
        raise OperatorError("capture SSH session did not complete")
    session = _session_record(stderr, effective_policy, session_id)
    summaries = _REMOTE_SUMMARY.findall(stderr)
    if len(summaries) != 1:
        raise OperatorError("remote wrapper summary is missing or duplicated")
    try:
        summary = json.loads(summaries[0].decode("utf-8", errors="strict"))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise OperatorError("remote wrapper summary is invalid") from error
    raw = attempt.read_bytes()
    if (
        len(raw) < 1
        or len(raw) > MAX_RECEIPT_BYTES
        or summary.get("capture_id") != reservation["capture_id"]
        or summary.get("mode") != mode.upper().replace("-", "_")
        or summary.get("session_id") != session_id
        or summary.get("status") != "READY_TO_STREAM"
        or summary.get("receipt_byte_count") != len(raw)
        or summary.get("receipt_sha256") != hashlib.sha256(raw).hexdigest()
    ):
        raise OperatorError("remote summary does not bind received bytes")
    expected = {**reservation, "run_id": reservation["run_id"]}
    verified = _production_verify(
        controlled_records,
        lock_raw,
        raw,
        expected,
        repo=repo,
        external_policy=external_policy,
    )
    final = run_directory / "receipts" / f"{reservation['capture_id']}.json"
    final.parent.mkdir(exist_ok=True)
    if final.exists():
        if mode != "transfer-only" or final.read_bytes() != raw:
            raise OperatorError("local receipt target already exists")
    else:
        _write_exclusive(final, raw)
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
    _write_exclusive(
        run_directory / "sessions" / f"{session_id}.json",
        _canonical_bytes(session_audit),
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


def _prepare_run(
    repo: Path,
    state_root: Path,
    *,
    git_executable: Path,
    policy_binding: dict[str, Any],
) -> tuple[Path, dict[str, Any], dict[str, dict[str, Any]], bytes, bytes, str]:
    commit, records = _repository_snapshot(
        repo, git_executable=git_executable
    )
    _validate_policy_binding_shape(policy_binding)
    policy_binding_raw = _canonical_bytes(policy_binding)
    policy_binding_sha256 = hashlib.sha256(policy_binding_raw).hexdigest()
    campaign = _reserve_campaign(
        state_root, commit, policy_binding_sha256
    )
    run_directory = state_root / "runs" / campaign["run_id"]
    run_directory.parent.mkdir(parents=True, exist_ok=True)
    os.mkdir(run_directory, 0o700)
    for name in ("attempts", "receipts", "sessions"):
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
    path: Path, name: str, *, repo: Path
) -> tuple[bytes, dict[str, Any]]:
    raw = _regular_nofollow_snapshot(
        path, repo=repo, maximum_bytes=1 << 24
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


def _validate_campaign_and_ledger(
    campaign: dict[str, Any],
    *,
    repo: Path,
    state_root: Path,
    run_id: str,
    commit: str,
    policy_binding_sha256: str,
) -> list[dict[str, Any]]:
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
                "policy_binding_sha256",
                "reserved_at_utc",
                "role_id",
                "run_id",
                "schema_version",
                "status",
            }
            or ledger_record["schema_version"] != SCHEMA_VERSION
            or ledger_record["status"] != "RESERVED_NEVER_REUSE"
            or ledger_record["run_id"] != run_id
            or ledger_record["git_commit"] != commit
            or ledger_record["policy_binding_sha256"]
            != policy_binding_sha256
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
    state_root = _outside_repository(arguments.state_root, repo)
    run_id = _safe_id(arguments.run_id, "run_id")
    capture_id = _safe_id(arguments.capture_id, "capture_id")
    external_policy = _load_ssh_policy(
        repo, arguments.ssh_policy_manifest
    )
    policies = {
        slot_id: _validate_ssh_policy(repo, external_policy, slot_id)
        for slot_id in ("GPU1", "GPU2")
    }
    _require_distinct_slot_targets(policies)
    policy_binding = _policy_binding(external_policy, policies)
    run_directory = state_root / "runs" / run_id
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
    return {
        "capture_id": capture_id,
        "domain_scope": DOMAIN_SCOPE,
        "git_commit": commit,
        "mode": "TRANSFER_ONLY",
        "policy_binding_sha256": policy_binding_sha256,
        "receipt_byte_count": len(raw),
        "receipt_sha256": hashlib.sha256(raw).hexdigest(),
        "run_id": run_id,
        "schema_version": SCHEMA_VERSION,
        "session_id": session["session_id"],
        "traffic_process_started": False,
    }


def _execute(arguments: argparse.Namespace) -> dict[str, Any]:
    _require_isolated_operator()
    repo = Path(os.path.abspath(arguments.repo))
    state_root = _outside_repository(arguments.state_root, repo)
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
    state_root.mkdir(parents=True, exist_ok=True)
    _outside_repository(state_root, repo)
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
    )
    _revalidate_all_policy_snapshots(repo, external_policy)
    commit = campaign["git_commit"]
    deployment_sessions = []
    for slot in ("GPU1", "GPU2"):
        for record in _deploy(
            repo=repo,
            external_policy=external_policy,
            slot_id=slot,
            effective_policy=policies[slot],
            run_id=campaign["run_id"],
            commit=commit,
            bundle_path=run_directory / "source.tar",
            manifest_path=run_directory / "deployment_manifest.json",
            bundle_sha256=hashlib.sha256(bundle).hexdigest(),
            manifest_sha256=manifest_sha,
            source_records=records,
        ):
            deployment_sessions.append({"host_slot": slot, **record})
    _write_exclusive(
        run_directory / "deployment_sessions.json",
        _canonical_bytes(
            {
                "records": deployment_sessions,
                "policy_binding_sha256": campaign["policy_binding_sha256"],
                "schema_version": SCHEMA_VERSION,
            }
        ),
    )
    lock_raw = records[LOCK_RELATIVE_PATH]["raw"]
    receipts: dict[str, bytes] = {}
    for reservation in campaign["captures"]:
        capture = {**reservation, "run_id": campaign["run_id"]}
        raw, _session = _capture_remote(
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
        receipts[reservation["role_id"]] = raw
    sv05 = _verify_sv05(
        records,
        lock_raw,
        receipts,
        campaign,
        repo=repo,
        external_policy=external_policy,
    )
    result = {
        "deployment_manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(),
        "domain_scope": DOMAIN_SCOPE,
        "git_commit": commit,
        "policy_binding_sha256": campaign["policy_binding_sha256"],
        "research_authorized": False,
        "run_id": campaign["run_id"],
        "schema_version": SCHEMA_VERSION,
        "sv05": sv05,
        "traffic_process_started": False,
    }
    _write_exclusive(run_directory / "verification.json", _canonical_bytes(result))
    return result


def _default_state_root() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "NaturePaper_PINN_ST" / "runtime-attestation-v05"
    return Path.home() / ".local/state/NaturePaper_PINN_ST/runtime-attestation-v05"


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
