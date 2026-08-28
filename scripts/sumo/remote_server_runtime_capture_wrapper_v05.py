#!/usr/bin/env python3
"""Fail-closed server wrapper for one formal runtime-attestation capture.

The wrapper has no SSH or endpoint handling.  It selects all scientific
runtime paths from its internal role registry, starts only the frozen
collector with an exact clean environment, and writes an independent durable
operator audit.  Standard output is reserved exclusively for raw receipt
bytes so an operator can save those bytes without a text transcoding step.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

try:  # The module is imported on Windows only by software-only tests.
    import pwd
except ImportError:  # pragma: no cover - exercised by Windows test imports.
    pwd = None  # type: ignore[assignment]


SCHEMA_VERSION = "T2-SUMO-RUNTIME-REMOTE-WRAPPER-v0.1.0"
AUDIT_SCHEMA_VERSION = "T2-SUMO-RUNTIME-OPERATOR-AUDIT-v0.1.0"
MANIFEST_SCHEMA_VERSION = "T2-SUMO-RUNTIME-DEPLOYMENT-MANIFEST-v0.1.0"
ATTESTATION_SCHEMA_VERSION = "T2-SUMO-SERVER-RUNTIME-ATTESTATION-v0.1.2"
DOMAIN_SCOPE = "road_transportation_network_only"
CLEAN_PATH = "/usr/bin:/bin"
LDD_PATH = "/usr/bin/ldd"
LOCK_RELATIVE_PATH = (
    "configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml"
)
COLLECTOR_RELATIVE_PATH = (
    "scripts/sumo/collect_server_runtime_attestation_v05.py"
)
WRAPPER_RELATIVE_PATH = (
    "scripts/sumo/remote_server_runtime_capture_wrapper_v05.py"
)
OPERATOR_CONTROLLED_SOURCE_PATHS = (
    "scripts/sumo/operator_server_runtime_capture_v05.py",
    "src/cascade_pinn/sumo/server_runtime_attestation_v05.py",
    "src/cascade_pinn/sumo/server_runtime_v05.py",
)
BUNDLE_RELATIVE_PATH = "source.tar"
MANIFEST_RELATIVE_PATH = "deployment_manifest.json"
DEPLOYED_SOURCE_PATHS = (
    LOCK_RELATIVE_PATH,
    COLLECTOR_RELATIVE_PATH,
    WRAPPER_RELATIVE_PATH,
)
LOCK_BYTE_COUNT = 14543
LOCK_SHA256 = (
    "e24ffa133bb27a1e1f7a92fcf1d692a218fd231165c20c249a1bee239060189f"
)
MAX_FILE_BYTES = 1 << 34
MAX_RECEIPT_BYTES = 524288
MAX_SUBPROCESS_BYTES = 1 << 20
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z", re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?\Z", re.ASCII)
_EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
_SUMMARY_PREFIX = "T2_OPERATOR_REMOTE_SUMMARY:"


class WrapperError(RuntimeError):
    """A capture or transfer precondition failed closed."""


def _require_isolated_python() -> None:
    if (
        sys.flags.isolated != 1
        or sys.flags.no_site != 1
        or sys.flags.dont_write_bytecode != 1
        or getattr(sys.flags, "safe_path", False) is not True
    ):
        raise WrapperError("formal wrapper requires Python -I -S -B")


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


def _identifier(value: str, name: str) -> str:
    if _ID.fullmatch(value) is None:
        raise WrapperError(f"{name} is not a frozen identifier")
    return value


def _digest(value: str, name: str) -> str:
    if _SHA.fullmatch(value) is None:
        raise WrapperError(f"{name} is not a SHA-256 digest")
    return value


def _safe_relative(value: str) -> str:
    path = PurePosixPath(value)
    if (
        not value
        or value.startswith("/")
        or "\\" in value
        or "\x00" in value
        or any(part in ("", ".", "..") for part in path.parts)
        or str(path) != value
    ):
        raise WrapperError("deployment manifest contains an unsafe path")
    return value


def _read_descriptor(descriptor: int, limit: int) -> bytes:
    output = bytearray()
    while True:
        chunk = os.read(descriptor, min(1 << 20, limit + 1 - len(output)))
        if not chunk:
            break
        output.extend(chunk)
        if len(output) > limit:
            raise WrapperError("file exceeds its byte limit")
    return bytes(output)


def _measure_nofollow(
    path: Path, *, limit: int = MAX_FILE_BYTES, include_paths: bool = False
) -> dict[str, Any]:
    absolute = Path(os.path.abspath(path))
    if absolute.is_symlink():
        raise WrapperError("measured file is a symlink")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(absolute, flags)
    except OSError as error:
        raise WrapperError("measured file cannot be opened") from error
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > limit
        ):
            raise WrapperError("measured file is not a bounded regular file")
        raw = _read_descriptor(descriptor, limit)
        after = os.fstat(descriptor)
        signature_before = (
            before.st_dev,
            before.st_ino,
            before.st_mode,
            before.st_size,
            before.st_mtime_ns,
            before.st_ctime_ns,
        )
        signature_after = (
            after.st_dev,
            after.st_ino,
            after.st_mode,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        )
        if signature_before != signature_after or len(raw) != before.st_size:
            raise WrapperError("measured file drifted during readback")
        record: dict[str, Any] = {
            "byte_count": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        if include_paths:
            record["logical_path"] = str(absolute)
            record["realpath"] = os.path.realpath(
                f"/proc/self/fd/{descriptor}"
            )
        return record
    finally:
        os.close(descriptor)


def _read_nofollow(
    path: Path, *, limit: int
) -> tuple[bytes, dict[str, Any]]:
    absolute = Path(os.path.abspath(path))
    if absolute.is_symlink():
        raise WrapperError("readback file is a symlink")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(absolute, flags)
    except OSError as error:
        raise WrapperError("readback file cannot be opened") from error
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > limit
        ):
            raise WrapperError("readback file is not a bounded regular file")
        raw = _read_descriptor(descriptor, limit)
        after = os.fstat(descriptor)
        if (
            before.st_dev,
            before.st_ino,
            before.st_mode,
            before.st_size,
            before.st_mtime_ns,
            before.st_ctime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_mode,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        ) or len(raw) != before.st_size:
            raise WrapperError("readback file drifted during measurement")
        return raw, {
            "byte_count": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    finally:
        os.close(descriptor)


def _write_exclusive(path: Path, raw: bytes) -> None:
    target = Path(os.path.abspath(path))
    if not target.parent.is_dir() or target.parent.is_symlink():
        raise WrapperError("durable output parent is unavailable")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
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
                raise WrapperError("durable write made no progress")
            offset += count
        os.fsync(descriptor)
        os.close(descriptor)
        descriptor = -1
        directory = os.open(
            target.parent,
            os.O_RDONLY | getattr(os, "O_DIRECTORY", 0),
        )
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        if _measure_nofollow(target)["sha256"] != hashlib.sha256(raw).hexdigest():
            raise WrapperError("durable output readback differs")
    except BaseException:
        if descriptor >= 0:
            os.close(descriptor)
        if created:
            try:
                os.unlink(target)
            except OSError:
                pass
        raise


def _parse_canonical_json(raw: bytes, name: str) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or b"\t" in raw:
        raise WrapperError(f"{name} encoding is not canonical")
    def duplicate_guard(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, item in pairs:
            if key in result:
                raise WrapperError(f"{name} contains a duplicate key")
            result[key] = item
        return result

    def reject_number(_value: str) -> None:
        raise WrapperError(f"{name} contains a forbidden number")

    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=duplicate_guard,
            parse_float=reject_number,
            parse_constant=reject_number,
        )
    except (UnicodeError, json.JSONDecodeError) as error:
        raise WrapperError(f"{name} JSON is invalid") from error
    if type(value) is not dict or _canonical_bytes(value) != raw:
        raise WrapperError(f"{name} is not canonical JSON")
    return value


def _validate_deployment_root(root: Path, run_id: str) -> Path:
    absolute = Path(os.path.abspath(root))
    if (
        platform.system() != "Linux"
        or not absolute.is_dir()
        or absolute.is_symlink()
        or os.path.realpath(absolute) != str(absolute)
        or absolute.parent.name != run_id
        or _COMMIT.fullmatch(absolute.name) is None
    ):
        raise WrapperError("deployment root is not the frozen run/commit root")
    return absolute


def _load_manifest(
    root: Path, expected_sha256: str, run_id: str
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    manifest_path = root / MANIFEST_RELATIVE_PATH
    raw, identity = _read_nofollow(manifest_path, limit=1 << 20)
    if identity["sha256"] != _digest(expected_sha256, "manifest SHA-256"):
        raise WrapperError("deployment manifest digest differs")
    value = _parse_canonical_json(raw, "deployment manifest")
    if set(value) != {
        "bundle",
        "files",
        "git_commit",
        "operator_controlled_sources",
        "run_id",
        "schema_version",
    }:
        raise WrapperError("deployment manifest key set differs")
    if (
        value["schema_version"] != MANIFEST_SCHEMA_VERSION
        or value["run_id"] != run_id
        or value["git_commit"] != root.name
        or _COMMIT.fullmatch(value["git_commit"]) is None
    ):
        raise WrapperError("deployment manifest identity differs")
    bundle = value["bundle"]
    if (
        type(bundle) is not dict
        or set(bundle) != {"byte_count", "relative_path", "sha256"}
        or bundle["relative_path"] != BUNDLE_RELATIVE_PATH
        or type(bundle["byte_count"]) is not int
        or bundle["byte_count"] < 1
        or type(bundle["sha256"]) is not str
        or _SHA.fullmatch(bundle["sha256"]) is None
    ):
        raise WrapperError("deployment bundle manifest is invalid")
    files = value["files"]
    if type(files) is not list or len(files) != len(DEPLOYED_SOURCE_PATHS):
        raise WrapperError("deployment file manifest size differs")
    by_path: dict[str, dict[str, Any]] = {}
    for record in files:
        if (
            type(record) is not dict
            or set(record) != {"byte_count", "git_mode", "path", "sha256"}
            or type(record["path"]) is not str
            or _safe_relative(record["path"]) != record["path"]
            or record["path"] in by_path
            or type(record["byte_count"]) is not int
            or record["byte_count"] < 1
            or record["git_mode"] not in ("100644", "100755")
            or type(record["sha256"]) is not str
            or _SHA.fullmatch(record["sha256"]) is None
        ):
            raise WrapperError("deployment file record is invalid")
        by_path[record["path"]] = record
    if tuple(sorted(by_path)) != tuple(sorted(DEPLOYED_SOURCE_PATHS)):
        raise WrapperError("deployment file set differs")
    controlled = value["operator_controlled_sources"]
    if type(controlled) is not list or len(controlled) != len(
        OPERATOR_CONTROLLED_SOURCE_PATHS
    ):
        raise WrapperError("operator controlled-source manifest size differs")
    controlled_paths = []
    for record in controlled:
        if (
            type(record) is not dict
            or set(record) != {"byte_count", "git_mode", "path", "sha256"}
            or type(record["path"]) is not str
            or _safe_relative(record["path"]) != record["path"]
            or type(record["byte_count"]) is not int
            or record["byte_count"] < 1
            or record["git_mode"] not in ("100644", "100755")
            or type(record["sha256"]) is not str
            or _SHA.fullmatch(record["sha256"]) is None
        ):
            raise WrapperError("operator controlled-source record is invalid")
        controlled_paths.append(record["path"])
    if tuple(sorted(controlled_paths)) != tuple(
        sorted(OPERATOR_CONTROLLED_SOURCE_PATHS)
    ) or len(set(controlled_paths)) != len(controlled_paths):
        raise WrapperError("operator controlled-source set differs")
    if (
        by_path[LOCK_RELATIVE_PATH]["byte_count"] != LOCK_BYTE_COUNT
        or by_path[LOCK_RELATIVE_PATH]["sha256"] != LOCK_SHA256
    ):
        raise WrapperError("runtime lock manifest differs from trust root")
    return value, by_path


def _source_snapshot(
    root: Path,
    manifest: dict[str, Any],
    files: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    bundle = _measure_nofollow(
        root / BUNDLE_RELATIVE_PATH,
        limit=manifest["bundle"]["byte_count"],
    )
    if bundle != {
        "byte_count": manifest["bundle"]["byte_count"],
        "sha256": manifest["bundle"]["sha256"],
    }:
        raise WrapperError("deployed source bundle differs")
    measured = []
    for relative in DEPLOYED_SOURCE_PATHS:
        expected = files[relative]
        identity = _measure_nofollow(
            root / relative, limit=expected["byte_count"]
        )
        if identity != {
            "byte_count": expected["byte_count"],
            "sha256": expected["sha256"],
        }:
            raise WrapperError("deployed source file differs")
        measured.append({"path": relative, **identity})
    if Path(os.path.realpath(__file__)) != root / WRAPPER_RELATIVE_PATH:
        raise WrapperError("running wrapper is outside the deployment root")
    return {"bundle": bundle, "files": measured}


def _account_home() -> Path:
    if pwd is None:
        raise WrapperError("account home resolution is Linux-only")
    try:
        value = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError) as error:
        raise WrapperError("account home cannot be resolved") from error
    if not value.is_absolute() or os.path.realpath(value) != str(value):
        raise WrapperError("account home is not a stable absolute path")
    return value


def _role_paths(role_id: str) -> dict[str, str]:
    home = _account_home().as_posix().rstrip("/")
    isolated = home + "/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo"
    roles = {
        "GPU1_ISOLATED_SUMO_1_25_REFERENCE": {
            "python": home + "/.conda/envs/resac-jax/bin/python3.11",
            "sumo_home": isolated,
            "sumo": isolated + "/bin/sumo",
            "netconvert": isolated + "/bin/netconvert",
            "duarouter": isolated + "/bin/duarouter",
        },
        "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY": {
            "python": "/usr/bin/python3.12",
            "sumo_home": "/usr/share/sumo",
            "sumo": "/usr/bin/sumo",
            "netconvert": "/usr/bin/netconvert",
            "duarouter": "/usr/bin/duarouter",
        },
        "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE": {
            "python": "/usr/bin/python3.12",
            "sumo_home": isolated,
            "sumo": isolated + "/bin/sumo",
            "netconvert": isolated + "/bin/netconvert",
            "duarouter": isolated + "/bin/duarouter",
        },
    }
    if role_id not in roles:
        raise WrapperError("role_id is not in the wrapper authority registry")
    return dict(roles[role_id])


def _clean_environment(paths: dict[str, str]) -> dict[str, str]:
    return {
        "LANG": "C",
        "LC_ALL": "C",
        "PATH": CLEAN_PATH,
        "PYTHONPATH": paths["sumo_home"].rstrip("/") + "/tools",
        "SUMO_HOME": paths["sumo_home"],
        "TZ": "UTC",
    }


def _ldd_identity() -> dict[str, Any]:
    value = _measure_nofollow(
        Path(LDD_PATH), limit=1 << 20, include_paths=True
    )
    if value["logical_path"] != LDD_PATH or value["realpath"] != LDD_PATH:
        raise WrapperError("ldd is not the fixed regular /usr/bin/ldd file")
    return value


def _receipt_identity(
    raw: bytes,
    *,
    role_id: str,
    run_id: str,
    capture_id: str,
    capture_sequence: int,
    ldd: dict[str, Any],
) -> dict[str, Any]:
    if len(raw) < 1 or len(raw) > MAX_RECEIPT_BYTES:
        raise WrapperError("receipt byte count is outside the cap")
    value = _parse_canonical_json(raw, "runtime receipt")
    if (
        value.get("schema_version") != ATTESTATION_SCHEMA_VERSION
        or value.get("domain_scope") != DOMAIN_SCOPE
        or value.get("evidence_status") != "SERVER_CAPTURE"
        or value.get("role_id") != role_id
        or value.get("run_id") != run_id
        or value.get("capture_id") != capture_id
        or value.get("capture_sequence") != capture_sequence
    ):
        raise WrapperError("receipt identity differs from the reservation")
    environment = value.get("environment")
    paths = _role_paths(role_id)
    if (
        type(environment) is not dict
        or environment.get("path_raw") != CLEAN_PATH
        or environment.get("ld_library_path_raw") != ""
        or environment.get("ld_preload_raw") != ""
        or environment.get("sumo_home_raw") != paths["sumo_home"]
        or environment.get("pythonpath_raw")
        != paths["sumo_home"].rstrip("/") + "/tools"
    ):
        raise WrapperError("receipt does not bind the exact clean environment")
    tools = value.get("tool_evidence")
    if type(tools) is not list or len(tools) != 1:
        raise WrapperError("receipt ldd tool evidence is missing")
    tool = tools[0]
    if (
        type(tool) is not dict
        or tool.get("tool_id") != "LDD"
        or tool.get("logical_path") != ldd["logical_path"]
        or tool.get("realpath") != ldd["realpath"]
        or tool.get("byte_count") != ldd["byte_count"]
        or tool.get("sha256") != ldd["sha256"]
        or tool.get("final_byte_count") != ldd["byte_count"]
        or tool.get("final_sha256") != ldd["sha256"]
        or tool.get("observation_count") != 10
    ):
        raise WrapperError("receipt ldd identity differs from wrapper readback")
    return {
        "byte_count": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _collector_summary(raw: bytes) -> dict[str, Any]:
    if len(raw) > 4096:
        raise WrapperError("collector summary exceeds its byte cap")
    value = _parse_canonical_json(raw, "collector summary")
    if set(value) != {
        "capture_id",
        "receipt_byte_count",
        "receipt_sha256",
        "status",
    }:
        raise WrapperError("collector summary key set differs")
    return value


def _emit_summary(value: dict[str, Any]) -> None:
    sys.stderr.buffer.write(_SUMMARY_PREFIX.encode("ascii") + _canonical_bytes(value))
    sys.stderr.buffer.flush()


def _stream_receipt(raw: bytes) -> None:
    sys.stdout.buffer.write(raw)
    sys.stdout.buffer.flush()


def _capture(arguments: argparse.Namespace) -> int:
    run_id = _identifier(arguments.run_id, "run_id")
    capture_id = _identifier(arguments.capture_id, "capture_id")
    session_id = _identifier(arguments.session_id, "session_id")
    if arguments.capture_sequence < 1:
        raise WrapperError("capture_sequence must be positive")
    root = _validate_deployment_root(arguments.deployment_root, run_id)
    manifest, files = _load_manifest(root, arguments.manifest_sha256, run_id)
    paths = _role_paths(arguments.role_id)
    if os.path.realpath(sys.executable) != os.path.realpath(paths["python"]):
        raise WrapperError("wrapper is not running under the role Python")
    receipt_path = root / "receipts" / f"{capture_id}.json"
    audit_path = root / "audits" / f"{capture_id}.json"
    if receipt_path.exists() or audit_path.exists():
        raise WrapperError("capture output already exists")

    source_initial = _source_snapshot(root, manifest, files)
    ldd_initial = _ldd_identity()
    clean_environment = _clean_environment(paths)
    collector = root / COLLECTOR_RELATIVE_PATH
    lock = root / LOCK_RELATIVE_PATH
    argv = [
        paths["python"],
        "-I",
        "-S",
        "-B",
        str(collector),
        "--runtime-lock",
        str(lock),
        "--role-id",
        arguments.role_id,
        "--run-id",
        run_id,
        "--capture-id",
        capture_id,
        "--capture-sequence",
        str(arguments.capture_sequence),
        "--output",
        str(receipt_path),
        "--sumo-home",
        paths["sumo_home"],
        "--sumo",
        paths["sumo"],
        "--netconvert",
        paths["netconvert"],
        "--duarouter",
        paths["duarouter"],
        "--python",
        paths["python"],
        "--schema-probe",
    ]
    started_at = _now()
    try:
        completed = subprocess.run(
            argv,
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=clean_environment,
            timeout=300,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise WrapperError("collector subprocess failed") from error
    ended_at = _now()
    if (
        len(completed.stdout) > MAX_SUBPROCESS_BYTES
        or len(completed.stderr) > MAX_SUBPROCESS_BYTES
    ):
        raise WrapperError("collector output exceeded its cap")
    if completed.returncode != 0 or completed.stderr != b"":
        raise WrapperError("collector did not complete with empty stderr")

    ldd_final = _ldd_identity()
    source_final = _source_snapshot(root, manifest, files)
    if ldd_final != ldd_initial or source_final != source_initial:
        raise WrapperError("source or ldd identity drifted during capture")
    receipt_raw, durable_receipt_identity = _read_nofollow(
        receipt_path, limit=MAX_RECEIPT_BYTES
    )
    receipt_identity = _receipt_identity(
        receipt_raw,
        role_id=arguments.role_id,
        run_id=run_id,
        capture_id=capture_id,
        capture_sequence=arguments.capture_sequence,
        ldd=ldd_initial,
    )
    if durable_receipt_identity != receipt_identity:
        raise WrapperError("durable receipt identity changed on wrapper readback")
    collector_summary = _collector_summary(completed.stdout)
    if collector_summary != {
        "capture_id": capture_id,
        "receipt_byte_count": receipt_identity["byte_count"],
        "receipt_sha256": receipt_identity["sha256"],
        "status": "CAPTURED",
    }:
        raise WrapperError("collector summary differs from durable receipt")

    audit = {
        "capture_id": capture_id,
        "capture_sequence": arguments.capture_sequence,
        "clean_environment_policy": {
            "lang": "C",
            "lc_all": "C",
            "ld_library_path_empty": True,
            "ld_preload_empty": True,
            "path": CLEAN_PATH,
            "role_paths_internal_authority": True,
            "tz": "UTC",
        },
        "clean_environment_sha256": hashlib.sha256(
            _canonical_bytes(clean_environment)
        ).hexdigest(),
        "collector_stdout_sha256": hashlib.sha256(completed.stdout).hexdigest(),
        "deployment_manifest_sha256": arguments.manifest_sha256,
        "domain_scope": DOMAIN_SCOPE,
        "ended_at_utc": ended_at,
        "git_commit": manifest["git_commit"],
        "ldd_identity": ldd_initial,
        "mode": "CAPTURE",
        "receipt": receipt_identity,
        "role_id": arguments.role_id,
        "run_id": run_id,
        "schema_version": AUDIT_SCHEMA_VERSION,
        "session_id": session_id,
        "source_initial": source_initial,
        "source_final": source_final,
        "started_at_utc": started_at,
        "transport_status": "READY_TO_STREAM",
    }
    audit_raw = _canonical_bytes(audit)
    _write_exclusive(audit_path, audit_raw)
    summary = {
        "audit_sha256": hashlib.sha256(audit_raw).hexdigest(),
        "capture_id": capture_id,
        "mode": "CAPTURE",
        "receipt_byte_count": receipt_identity["byte_count"],
        "receipt_sha256": receipt_identity["sha256"],
        "session_id": session_id,
        "status": "READY_TO_STREAM",
    }
    _emit_summary(summary)
    _stream_receipt(receipt_raw)
    return 0


def _transfer_only(arguments: argparse.Namespace) -> int:
    run_id = _identifier(arguments.run_id, "run_id")
    capture_id = _identifier(arguments.capture_id, "capture_id")
    session_id = _identifier(arguments.session_id, "session_id")
    if arguments.capture_sequence < 1:
        raise WrapperError("capture_sequence must be positive")
    root = _validate_deployment_root(arguments.deployment_root, run_id)
    manifest, files = _load_manifest(root, arguments.manifest_sha256, run_id)
    paths = _role_paths(arguments.role_id)
    if os.path.realpath(sys.executable) != os.path.realpath(paths["python"]):
        raise WrapperError("wrapper is not running under the role Python")
    source_initial = _source_snapshot(root, manifest, files)
    ldd_initial = _ldd_identity()
    receipt_path = root / "receipts" / f"{capture_id}.json"
    capture_audit_path = root / "audits" / f"{capture_id}.json"
    capture_audit_raw, _capture_audit_identity = _read_nofollow(
        capture_audit_path, limit=1 << 20
    )
    capture_audit = _parse_canonical_json(capture_audit_raw, "capture audit")
    capture_ldd = capture_audit.get("ldd_identity")
    if (
        type(capture_ldd) is not dict
        or set(capture_ldd)
        != {"byte_count", "logical_path", "realpath", "sha256"}
    ):
        raise WrapperError("capture audit ldd identity is incomplete")
    receipt_raw, durable_receipt_identity = _read_nofollow(
        receipt_path, limit=MAX_RECEIPT_BYTES
    )
    receipt_identity = _receipt_identity(
        receipt_raw,
        role_id=arguments.role_id,
        run_id=run_id,
        capture_id=capture_id,
        capture_sequence=arguments.capture_sequence,
        ldd=capture_ldd,
    )
    if durable_receipt_identity != receipt_identity:
        raise WrapperError("retained receipt identity changed")
    if (
        capture_audit.get("schema_version") != AUDIT_SCHEMA_VERSION
        or capture_audit.get("mode") != "CAPTURE"
        or capture_audit.get("run_id") != run_id
        or capture_audit.get("capture_id") != capture_id
        or capture_audit.get("capture_sequence") != arguments.capture_sequence
        or capture_audit.get("role_id") != arguments.role_id
        or capture_audit.get("git_commit") != manifest["git_commit"]
        or capture_audit.get("deployment_manifest_sha256")
        != arguments.manifest_sha256
        or capture_audit.get("receipt") != receipt_identity
    ):
        raise WrapperError("capture audit does not bind the retained receipt")
    source_final = _source_snapshot(root, manifest, files)
    ldd_final = _ldd_identity()
    if source_final != source_initial or ldd_final != ldd_initial:
        raise WrapperError("source or ldd drifted during transfer-only readback")
    transfer_audit = {
        "capture_audit_sha256": hashlib.sha256(capture_audit_raw).hexdigest(),
        "capture_id": capture_id,
        "capture_sequence": arguments.capture_sequence,
        "deployment_manifest_sha256": arguments.manifest_sha256,
        "domain_scope": DOMAIN_SCOPE,
        "git_commit": manifest["git_commit"],
        "ldd_identity": ldd_initial,
        "mode": "TRANSFER_ONLY",
        "receipt": receipt_identity,
        "role_id": arguments.role_id,
        "run_id": run_id,
        "schema_version": AUDIT_SCHEMA_VERSION,
        "session_id": session_id,
        "source_initial": source_initial,
        "source_final": source_final,
        "transferred_at_utc": _now(),
    }
    transfer_raw = _canonical_bytes(transfer_audit)
    transfer_path = root / "audits" / (
        f"transfer-{capture_id}-{session_id}.json"
    )
    _write_exclusive(transfer_path, transfer_raw)
    _emit_summary(
        {
            "audit_sha256": hashlib.sha256(transfer_raw).hexdigest(),
            "capture_id": capture_id,
            "mode": "TRANSFER_ONLY",
            "receipt_byte_count": receipt_identity["byte_count"],
            "receipt_sha256": receipt_identity["sha256"],
            "session_id": session_id,
            "status": "READY_TO_STREAM",
        }
    )
    _stream_receipt(receipt_raw)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run or recover one server runtime-attestation capture."
    )
    parser.add_argument(
        "mode", choices=("capture", "transfer-only"), help="explicit operation"
    )
    parser.add_argument("--deployment-root", required=True, type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument(
        "--role-id",
        required=True,
        choices=(
            "GPU1_ISOLATED_SUMO_1_25_REFERENCE",
            "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY",
            "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE",
        ),
    )
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--capture-id", required=True)
    parser.add_argument("--capture-sequence", required=True, type=int)
    parser.add_argument("--session-id", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        _require_isolated_python()
        if arguments.mode == "capture":
            return _capture(arguments)
        return _transfer_only(arguments)
    except (WrapperError, OSError, ValueError) as error:
        print(
            f"runtime capture wrapper failed: {type(error).__name__}",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
