#!/usr/bin/env python3
"""Linux-server-only TLS-SV01 zero-step evidence collector.

The collector validates a closed input archive and an already captured runtime
attestation, compiles one network per selected signal program with local XML
schemas, and runs four completely independent SUMO/TraCI sessions.  Its live
port exposes no simulation-step or TraCI-load operation.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import io
import json
import os
import platform
import re
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import unicodedata
import uuid
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence
from xml.etree import ElementTree


DOMAIN_SCOPE = "road_transportation_network_only"
COLLECTOR_SCHEMA_VERSION = "T2-TLS-SV01-SERVER-COLLECTOR-v0.1.0"
COMMAND_SCHEMA_VERSION = "T2-TLS-SV01-SUMO-COMMAND-v0.1.0"
PROCESS_SCHEMA_VERSION = "T2-TLS-SV01-SUMO-PROCESS-v0.1.0"
COMPILE_SCHEMA_VERSION = "T2-TLS-SV01-NETCONVERT-COMPILE-v0.2.0"
COMPILED_NETWORK_TRANSFORM_ID = (
    "T2-TLS-SV01-EXACT-TLLOGIC-BLOCK-PERMUTATION-v0.1.0"
)
EVIDENCE_SCHEMA_VERSION = "T2-TLS-SV01-SERVER-EVIDENCE-v0.2.0"
ROLE_SCHEMA_VERSION = "T2-TLS-SV01-SERVER-ROLE-v0.1.0"
MAX_ARCHIVE_BYTES = 32_000_000
MAX_MEMBER_BYTES = 16_000_000
MAX_LOG_BYTES = 2_000_000
MAX_MEMBERS = 64
MAX_FILE_BYTES = 1 << 34
MAX_TREE_FILES = 4096
MAX_TREE_TOTAL_BYTES = 1 << 40
CONNECT_DIAGNOSTIC_SCHEMA_VERSION = "T2-TRACI-CONNECT-DIAGNOSTICS-v0.1.0"
COMBINED_STDOUT_SCHEMA_VERSION = "T2-SUMO-AND-TRACI-STDOUT-EVIDENCE-v0.1.0"
FAILURE_SCHEMA_VERSION = "T2-TLS-SV01-SERVER-FAILURE-v0.1.0"
FAILURE_CONNECT_DIAGNOSTIC_SCHEMA_VERSION = (
    "T2-TRACI-CONNECT-FAILURE-DIAGNOSTICS-v0.1.0"
)
PROCESS_START_DIAGNOSTIC_SCHEMA_VERSION = (
    "T2-TLS-SV01-SUMO-PROCESS-START-DIAGNOSTIC-v0.1.0"
)
PROCESS_END_DIAGNOSTIC_SCHEMA_VERSION = (
    "T2-TLS-SV01-SUMO-PROCESS-END-DIAGNOSTIC-v0.1.0"
)
MAX_FAILURE_FILE_BYTES = 512_000
MAX_FAILURE_RETAINED_BYTES = 20_000_000
_FAILURE_PROGRAM_IDS = ("OFFSET_0", "OFFSET_STAGGERED")
_FAILURE_ARM_IDS = ("EVENT", "NO_EVENT")
_TREE_SPECS = (
    ("TRACI_PYTHON_SOURCE", ".py", "traci"),
    ("SUMOLIB_PYTHON_SOURCE", ".py", "sumolib"),
    ("SUMO_XML_SCHEMA", ".xsd", None),
    ("SUMO_TYPEMAP", ".xml", None),
)
_SHA = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}\Z", re.ASCII)
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)
_NETCONVERT_STDOUT = b"Success.\n"


class CollectionError(RuntimeError):
    """A source, runtime, process, live observation, or durability check failed."""


class _FailureEvidenceWritten(CollectionError):
    """The original collection failure has a durably written evidence archive."""

    def __init__(self, error: Exception, evidence_raw: bytes) -> None:
        super().__init__(str(error))
        self.error = error
        self.evidence_raw = evidence_raw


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


def _binary_observation(raw: bytes) -> dict[str, Any]:
    return {
        "base64": base64.b64encode(raw).decode("ascii"),
        "byte_count": len(raw),
        "sha256": _sha256(raw),
    }


def _connect_diagnostics_bytes(
    *,
    process: subprocess.Popen[bytes],
    retry_stdout: str,
    retry_stderr: str,
    succeeded: bool,
) -> bytes:
    stdout_raw = retry_stdout.encode("utf-8", errors="strict")
    stderr_raw = retry_stderr.encode("utf-8", errors="strict")
    if len(stdout_raw) > MAX_LOG_BYTES or len(stderr_raw) > MAX_LOG_BYTES:
        raise CollectionError("TraCI connection diagnostics exceed their byte bound")
    return _canonical_json(
        {
            "connection_succeeded": succeeded,
            "owned_process_pid": process.pid,
            "proc_argument_bound": True,
            "retry_stderr": _binary_observation(stderr_raw),
            "retry_stdout": _binary_observation(stdout_raw),
            "schema_version": CONNECT_DIAGNOSTIC_SCHEMA_VERSION,
        }
    )


def _combined_stdout_evidence(
    sumo_stdout: bytes,
    connect_diagnostics: bytes,
) -> bytes:
    return _canonical_json(
        {
            "schema_version": COMBINED_STDOUT_SCHEMA_VERSION,
            "sumo_process_stdout": _binary_observation(sumo_stdout),
            "traci_connect_diagnostics": _binary_observation(connect_diagnostics),
        }
    )


def _strict_sha(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA.fullmatch(value) is None:
        raise CollectionError(f"{name} is not a SHA-256 digest")
    return value


def _strict_id(value: object, *, name: str) -> str:
    if type(value) is not str or _ID.fullmatch(value) is None:
        raise CollectionError(f"{name} is not a strict identifier")
    return value


def _strict_object(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise CollectionError(f"{name} is not an exact string-keyed object")
    return value


def _strict_list(value: object, *, name: str) -> list[Any]:
    if type(value) is not list:
        raise CollectionError(f"{name} is not an exact array")
    return value


def _exact_keys(value: object, expected: Sequence[str] | set[str], *, name: str) -> dict[str, Any]:
    result = _strict_object(value, name=name)
    if set(result) != set(expected):
        raise CollectionError(f"{name} has extra or missing keys")
    return result


def _read_regular(path: Path, *, name: str, maximum: int, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
    except OSError as error:
        raise CollectionError(f"cannot stat {name}") from error
    minimum = 0 if allow_empty else 1
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or not minimum <= before.st_size <= maximum
    ):
        raise CollectionError(f"{name} is not a bounded non-symlink regular file")
    raw = path.read_bytes()
    after = path.lstat()
    identity = lambda row: (row.st_dev, row.st_ino, row.st_size, row.st_mtime_ns)
    if len(raw) > maximum or identity(before) != identity(after):
        raise CollectionError(f"{name} changed during read")
    return raw


def _safe_name(value: str) -> str:
    if not value or "\\" in value or "\x00" in value:
        raise CollectionError("archive member name is unsafe")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise CollectionError("archive member path is unsafe")
    if path.as_posix() != value or len(value.encode("utf-8")) > 512:
        raise CollectionError("archive member name is not canonical")
    return value


def _validate_tar_tail(raw: bytes, members: Sequence[tarfile.TarInfo]) -> None:
    if len(raw) % tarfile.BLOCKSIZE != 0 or not members:
        raise CollectionError("archive block framing differs")
    data_end = max(
        member.offset_data
        + ((member.size + tarfile.BLOCKSIZE - 1) // tarfile.BLOCKSIZE)
        * tarfile.BLOCKSIZE
        for member in members
    )
    end_marker = raw[data_end : data_end + (2 * tarfile.BLOCKSIZE)]
    trailing = raw[data_end + (2 * tarfile.BLOCKSIZE) :]
    if (
        len(end_marker) != 2 * tarfile.BLOCKSIZE
        or end_marker != b"\0" * (2 * tarfile.BLOCKSIZE)
        or any(trailing)
    ):
        raise CollectionError("archive has a missing marker or nonzero trailing bytes")


def _read_input_tar(path: Path) -> tuple[bytes, dict[str, bytes]]:
    raw = _read_regular(path, name="input bundle", maximum=MAX_ARCHIVE_BYTES)
    files: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
            members = archive.getmembers()
            if not 1 <= len(members) <= MAX_MEMBERS:
                raise CollectionError("input bundle member count differs")
            _validate_tar_tail(raw, members)
            if archive.pax_headers != {}:
                raise CollectionError("input bundle has global extension metadata")
            for member in members:
                name = _safe_name(member.name)
                if (
                    not member.isfile()
                    or member.type != tarfile.REGTYPE
                    or member.issym()
                    or member.islnk()
                    or name in files
                    or not 0 <= member.size <= MAX_MEMBER_BYTES
                    or member.mode != 0o600
                    or member.uid != 0
                    or member.gid != 0
                    or member.uname != ""
                    or member.gname != ""
                    or member.mtime != 0
                    or member.linkname != ""
                    or member.devmajor != 0
                    or member.devminor != 0
                    or member.pax_headers != {}
                ):
                    raise CollectionError("input bundle member metadata differs")
                stream = archive.extractfile(member)
                if stream is None:
                    raise CollectionError("input bundle member cannot be read")
                payload = stream.read(MAX_MEMBER_BYTES + 1)
                if len(payload) != member.size:
                    raise CollectionError("input bundle member size differs")
                files[name] = payload
    except (tarfile.TarError, OSError) as error:
        raise CollectionError("input bundle cannot be parsed") from error
    return raw, files


def _write_tree(root: Path, files: Mapping[str, bytes]) -> None:
    for relative, raw in sorted(files.items()):
        target = root.joinpath(*PurePosixPath(relative).parts)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            with target.open("xb", buffering=0) as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError as error:
            raise CollectionError(f"cannot materialize {relative}") from error
        if target.read_bytes() != raw:
            raise CollectionError(f"materialized bytes differ for {relative}")


def _write_file(path: Path, raw: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with path.open("xb", buffering=0) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as error:
        raise CollectionError(f"cannot durably write {path.name}") from error
    if path.read_bytes() != raw:
        raise CollectionError(f"durable reopen differs for {path.name}")


def _file_records(files: Mapping[str, bytes]) -> list[dict[str, object]]:
    return [
        {"byte_count": len(files[path]), "path": path, "sha256": _sha256(files[path])}
        for path in sorted(files)
    ]


def _write_tar(path: Path, files: Mapping[str, bytes]) -> bytes:
    if not 1 <= len(files) <= MAX_MEMBERS:
        raise CollectionError("evidence archive member count is outside its bound")
    normalized: dict[str, bytes] = {}
    for name, raw in files.items():
        safe_name = _safe_name(name)
        if safe_name in normalized or type(raw) is not bytes or len(raw) > MAX_MEMBER_BYTES:
            raise CollectionError("evidence archive member differs from its strict contract")
        normalized[safe_name] = raw
    try:
        buffer = io.BytesIO()
        with tarfile.open(
            fileobj=buffer,
            mode="w",
            format=tarfile.USTAR_FORMAT,
        ) as archive:
            for name in sorted(normalized):
                raw = normalized[name]
                info = tarfile.TarInfo(name)
                info.size = len(raw)
                info.mode = 0o600
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                info.mtime = 0
                archive.addfile(info, io.BytesIO(raw))
        archive_raw = buffer.getvalue()
        if not 1 <= len(archive_raw) <= MAX_ARCHIVE_BYTES:
            raise CollectionError("evidence archive byte count is outside its bound")
        with path.open("xb", buffering=0) as output:
            output.write(archive_raw)
            output.flush()
            os.fsync(output.fileno())
    except CollectionError:
        raise
    except (OSError, tarfile.TarError, ValueError) as error:
        raise CollectionError("cannot write evidence archive") from error
    if os.name == "posix":
        directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    reopened = _read_regular(path, name="evidence archive", maximum=MAX_ARCHIVE_BYTES)
    if reopened != archive_raw:
        raise CollectionError("evidence archive durable reopen differs")
    return reopened


def _bounded_receipt_text(value: object, *, maximum: int, fallback: str) -> str:
    if isinstance(value, Path):
        value = str(value)
    if type(value) is not str:
        return fallback
    rendered = value.encode("ascii", errors="backslashreplace").decode("ascii")
    if len(rendered) <= maximum:
        return rendered
    marker = "...[truncated]"
    return rendered[: maximum - len(marker)] + marker


def _initial_failure_digests(arguments: argparse.Namespace) -> dict[str, str | None]:
    observed: dict[str, str | None] = {
        "collector_source_sha256": None,
        "input_bundle_sha256": None,
        "runtime_receipt_sha256": None,
    }
    try:
        collector_raw = _read_regular(
            Path(__file__).resolve(),
            name="collector source",
            maximum=1_000_000,
        )
        observed["collector_source_sha256"] = _sha256(collector_raw)
    except (CollectionError, OSError, TypeError, ValueError):
        pass
    try:
        input_path = getattr(arguments, "input_bundle", None)
        if isinstance(input_path, Path):
            input_raw = _read_regular(
                input_path,
                name="input bundle",
                maximum=MAX_ARCHIVE_BYTES,
            )
            observed["input_bundle_sha256"] = _sha256(input_raw)
    except (CollectionError, OSError, TypeError, ValueError):
        pass
    return observed


def _failure_candidate_specs(root: Path) -> list[tuple[Path, str, str]]:
    candidates: list[tuple[Path, str, str]] = []
    for program_id in _FAILURE_PROGRAM_IDS:
        for name in (
            "netconvert_output_capture.json",
            "netconvert_native.net.xml",
            "netconvert_stderr.bin",
            "netconvert_stdout.bin",
            "original_two_corridor.net.xml",
            "selected_program.tll.xml",
        ):
            source_path = f"compile_work/{program_id}/{name}"
            archive_path = f"failure_evidence/compile/{program_id}/{name}"
            candidates.append((root / source_path, source_path, archive_path))
    for program_id in _FAILURE_PROGRAM_IDS:
        for arm_id in _FAILURE_ARM_IDS:
            cell = f"{program_id}--{arm_id}"
            for name in (
                "sumo_stderr.bin",
                "sumo_stdout.bin",
                "traci_connect_diagnostics.json",
                "traci_retry_stderr.bin",
                "traci_retry_stdout.bin",
            ):
                source_path = f"session_work/{cell}/{name}"
                archive_path = f"failure_evidence/sessions/{cell}/{name}"
                candidates.append((root / source_path, source_path, archive_path))
            for source_name, archive_name in (
                ("transient_connection_receipt.json", "connection_receipt.json"),
                ("transient_launch_receipt.json", "launch_receipt.json"),
                ("transient_process_end.json", "process_end_diagnostic.json"),
                ("transient_process_start.json", "process_start_diagnostic.json"),
                ("transient_sumo_command.json", "sumo_command.json"),
            ):
                source_path = f"session_work/{cell}/{source_name}"
                archive_path = f"failure_evidence/sessions/{cell}/{archive_name}"
                candidates.append((root / source_path, source_path, archive_path))
            for name in ("tls_sv01_session.json", "tls_sv01_trace.jsonl"):
                source_path = f"session_work/{cell}/core_evidence/{name}"
                archive_path = f"failure_evidence/sessions/{cell}/core/{name}"
                candidates.append((root / source_path, source_path, archive_path))
    return candidates


def _read_failure_prefix(path: Path) -> tuple[bytes, int, bool]:
    try:
        before = path.lstat()
    except FileNotFoundError:
        raise
    except OSError as error:
        raise CollectionError("cannot stat available failure evidence") from error
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or before.st_size < 0
        or before.st_size > MAX_FILE_BYTES
    ):
        raise CollectionError("available failure evidence is not a safe regular file")
    try:
        with path.open("rb", buffering=0) as stream:
            prefix = stream.read(MAX_FAILURE_FILE_BYTES + 1)
    except OSError as error:
        raise CollectionError("cannot read available failure evidence") from error
    after = path.lstat()
    identity = lambda row: (row.st_dev, row.st_ino, row.st_size, row.st_mtime_ns)
    if identity(before) != identity(after):
        raise CollectionError("available failure evidence changed during read")
    truncated = before.st_size > MAX_FAILURE_FILE_BYTES
    retained = prefix[:MAX_FAILURE_FILE_BYTES]
    if (not truncated and len(retained) != before.st_size) or (
        truncated and len(retained) != MAX_FAILURE_FILE_BYTES
    ):
        raise CollectionError("available failure evidence read is incomplete")
    return retained, before.st_size, truncated


def _gather_failure_evidence(
    root: Path | None,
) -> tuple[dict[str, bytes], list[dict[str, object]], list[dict[str, str]]]:
    if root is None:
        return {}, [], []
    files: dict[str, bytes] = {}
    records: list[dict[str, object]] = []
    omissions: list[dict[str, str]] = []
    retained_total = 0
    for path, source_path, archive_path in _failure_candidate_specs(root):
        try:
            raw, source_count, truncated = _read_failure_prefix(path)
        except FileNotFoundError:
            continue
        except (CollectionError, OSError, TypeError, ValueError) as error:
            omissions.append(
                {
                    "reason": _bounded_receipt_text(
                        type(error).__name__, maximum=128, fallback="EvidenceReadError"
                    ),
                    "source_path": source_path,
                }
            )
            continue
        remaining = MAX_FAILURE_RETAINED_BYTES - retained_total
        if remaining <= 0:
            omissions.append({"reason": "global_byte_bound", "source_path": source_path})
            continue
        if len(raw) > remaining:
            raw = raw[:remaining]
            truncated = True
        archive_path = _safe_name(archive_path)
        files[archive_path] = raw
        retained_total += len(raw)
        records.append(
            {
                "path": archive_path,
                "retained_byte_count": len(raw),
                "retained_sha256": _sha256(raw),
                "source_byte_count": source_count,
                "source_path": source_path,
                "truncated": truncated,
            }
        )
    records.sort(key=lambda item: str(item["path"]).encode("utf-8"))
    omissions.sort(key=lambda item: item["source_path"].encode("utf-8"))
    return files, records, omissions


def _write_failure_archive(
    arguments: argparse.Namespace,
    error: Exception,
    *,
    failure_stage: str,
    root: Path | None,
    observed_digests: Mapping[str, str | None] | None = None,
) -> bytes:
    output_value = getattr(arguments, "output", None)
    if not isinstance(output_value, Path):
        raise CollectionError("failure evidence output path is unavailable")
    output = Path(os.path.abspath(output_value))
    if output.exists() or output.is_symlink():
        raise CollectionError("failure evidence output target already exists")
    files, retained_records, omissions = _gather_failure_evidence(root)
    observed = dict(observed_digests or _initial_failure_digests(arguments))
    observed_record: dict[str, str | None] = {}
    for key in (
        "collector_source_sha256",
        "input_bundle_sha256",
        "runtime_receipt_sha256",
    ):
        value = observed.get(key)
        observed_record[key] = value if type(value) is str and _SHA.fullmatch(value) else None
    receipt = {
        "collector_schema_version": COLLECTOR_SCHEMA_VERSION,
        "domain_scope": DOMAIN_SCOPE,
        "evidence_role": "FAILURE_EVIDENCE",
        "expected_digests": {
            "collector_source_sha256": _bounded_receipt_text(
                getattr(arguments, "expected_collector_sha256", None),
                maximum=128,
                fallback="<unavailable>",
            ),
            "input_bundle_sha256": _bounded_receipt_text(
                getattr(arguments, "expected_input_bundle_sha256", None),
                maximum=128,
                fallback="<unavailable>",
            ),
            "runtime_receipt_sha256": _bounded_receipt_text(
                getattr(arguments, "expected_runtime_receipt_sha256", None),
                maximum=128,
                fallback="<unavailable>",
            ),
        },
        "failure_message": _bounded_receipt_text(
            str(error), maximum=2048, fallback="collection failure"
        ),
        "failure_stage": _bounded_receipt_text(
            failure_stage, maximum=128, fallback="unknown"
        ),
        "failure_type": _bounded_receipt_text(
            type(error).__name__, maximum=128, fallback="Exception"
        ),
        "observed_digests": observed_record,
        "research_execution_authorized": False,
        "retained_file_records": retained_records,
        "retention_omissions": omissions,
        "role_id": _bounded_receipt_text(
            getattr(arguments, "role_id", None), maximum=128, fallback="<unavailable>"
        ),
        "run_id": _bounded_receipt_text(
            getattr(arguments, "run_id", None), maximum=128, fallback="<unavailable>"
        ),
        "schema_version": FAILURE_SCHEMA_VERSION,
        "simulation_step_budget": 0,
        "simulation_step_called": False,
        "source_commit": _bounded_receipt_text(
            getattr(arguments, "source_commit", None),
            maximum=128,
            fallback="<unavailable>",
        ),
        "status": "FAIL",
        "traci_load_budget": 0,
        "traci_load_called": False,
        "zero_step_contract": True,
    }
    receipt_raw = _canonical_json(receipt)
    if len(receipt_raw) > MAX_MEMBER_BYTES:
        raise CollectionError("failure receipt exceeds its byte bound")
    files["failure_receipt.json"] = receipt_raw
    return _write_tar(output, files)


def _component(runtime: Mapping[str, Any], component_id: str) -> dict[str, Any]:
    rows = runtime.get("artifact_evidence")
    if type(rows) is not list:
        raise CollectionError("runtime artifact evidence is absent")
    matches = [
        row for row in rows if type(row) is dict and row.get("component_id") == component_id
    ]
    if len(matches) != 1:
        raise CollectionError(f"runtime lacks unique {component_id} evidence")
    return matches[0]


def _absolute_logical(path: str, name: str) -> str:
    value = os.path.abspath(path)
    if (
        not value.startswith("/")
        or "\\" in value
        or "\x00" in value
        or unicodedata.normalize("NFC", value) != value
        or any(part in (".", "..") for part in PurePosixPath(value).parts)
    ):
        raise CollectionError(f"{name} is not a safe absolute POSIX path")
    return value


def _sha_file(path: str) -> tuple[int, str]:
    size = os.path.getsize(path)
    if size < 0 or size > MAX_FILE_BYTES:
        raise CollectionError(f"file byte count outside limit: {path}")
    digest = hashlib.sha256()
    observed = 0
    with open(path, "rb") as stream:
        while True:
            chunk = stream.read(1 << 20)
            if not chunk:
                break
            observed += len(chunk)
            digest.update(chunk)
    if observed != size:
        raise CollectionError(f"file changed while hashing: {path}")
    return size, digest.hexdigest()


def _safe_relative(value: str) -> str:
    normalized = value.replace(os.sep, "/")
    if (
        not normalized
        or normalized.startswith("/")
        or "\\" in normalized
        or "\x00" in normalized
        or "\r" in normalized
        or "\n" in normalized
        or unicodedata.normalize("NFC", normalized) != normalized
        or any(part in (".", "..") for part in PurePosixPath(normalized).parts)
    ):
        raise CollectionError("unsafe relative tree path")
    return normalized


def _tree_summary(
    *,
    path: str,
    suffix: str,
    expected: dict[str, Any],
    path_id: str,
    contract_logical_path: str,
) -> dict[str, Any]:
    logical = _absolute_logical(path, "tree")
    real = os.path.realpath(logical)
    if not os.path.isdir(real):
        raise CollectionError(f"tree is not a directory: {logical}")
    records: list[tuple[str, int, str]] = []
    for current, directories, files in os.walk(real, followlinks=False):
        for directory in directories:
            candidate = os.path.join(current, directory)
            if os.path.islink(candidate):
                raise CollectionError("tree directory symlink is forbidden")
        directories[:] = [
            item for item in directories if item != "__pycache__"
        ]
        for filename in files:
            candidate = os.path.join(current, filename)
            if os.path.islink(candidate):
                raise CollectionError("tree file symlink is forbidden")
            mode = os.lstat(candidate).st_mode
            if not stat.S_ISREG(mode) or not filename.endswith(suffix):
                continue
            relative = _safe_relative(os.path.relpath(candidate, real))
            size, digest = _sha_file(candidate)
            records.append((relative, size, digest))
    records.sort(key=lambda item: item[0].encode("utf-8"))
    if len(records) > MAX_TREE_FILES:
        raise CollectionError("tree file count exceeds limit")
    total = sum(item[1] for item in records)
    if total > MAX_TREE_TOTAL_BYTES:
        raise CollectionError("tree bytes exceed limit")
    aggregate = hashlib.sha256()
    previous: bytes | None = None
    for relative, size, digest in records:
        encoded = relative.encode("utf-8")
        if previous is not None and encoded <= previous:
            raise CollectionError("tree order or uniqueness failed")
        previous = encoded
        aggregate.update(encoded)
        aggregate.update(b"\x00")
        aggregate.update(str(size).encode("ascii"))
        aggregate.update(b"\x00")
        aggregate.update(digest.encode("ascii"))
        aggregate.update(b"\n")
    measured = {
        "file_count": len(records),
        "total_bytes": total,
        "tree_sha256": aggregate.hexdigest(),
    }
    frozen = {
        "file_count": expected["file_count"],
        "total_bytes": expected["total_bytes"],
        "tree_sha256": expected["tree_sha256"],
    }
    if measured != frozen or expected["include_suffixes"] != [suffix]:
        raise CollectionError(
            f"tree differs from lock: {expected['tree_summary_id']}"
        )
    return {
        "contract_logical_path": contract_logical_path,
        "file_count": measured["file_count"],
        "include_suffixes": [suffix],
        "logical_path": logical,
        "path_id": path_id,
        "realpath": real,
        "total_bytes": measured["total_bytes"],
        "tree_kind": expected["tree_kind"],
        "tree_sha256": measured["tree_sha256"],
        "tree_summary_id": expected["tree_summary_id"],
    }


_TREE_EVIDENCE_KEYS = {
    "contract_logical_path",
    "file_count",
    "final_file_count",
    "final_realpath",
    "final_total_bytes",
    "final_tree_sha256",
    "include_suffixes",
    "logical_path",
    "path_id",
    "realpath",
    "total_bytes",
    "tree_kind",
    "tree_sha256",
    "tree_summary_id",
}
_IMPORT_EVIDENCE_KEYS = {
    "final_origin_byte_count",
    "final_origin_realpath",
    "final_origin_sha256",
    "module",
    "origin_byte_count",
    "origin_logical_path",
    "origin_realpath",
    "origin_sha256",
    "relative_path",
    "tree_summary_id",
}


def _runtime_guard(
    runtime: Mapping[str, Any],
    modules: Mapping[str, Any],
) -> dict[str, Any]:
    rows = _strict_list(runtime.get("tree_evidence"), name="runtime tree evidence")
    expected_kinds = [kind for kind, _suffix, _module in _TREE_SPECS]
    if (
        len(rows) != len(_TREE_SPECS)
        or any(type(row) is not dict for row in rows)
        or [row.get("tree_kind") for row in rows] != expected_kinds
    ):
        raise CollectionError("runtime tree evidence universe/order differs")
    measured_by_kind: dict[str, dict[str, Any]] = {}
    for row, (tree_kind, suffix, _module_name) in zip(rows, _TREE_SPECS, strict=True):
        record = _exact_keys(row, _TREE_EVIDENCE_KEYS, name=f"{tree_kind} tree evidence")
        if (
            record["include_suffixes"] != [suffix]
            or type(record["file_count"]) is not int
            or type(record["total_bytes"]) is not int
            or record["file_count"] < 0
            or record["total_bytes"] < 0
            or record["final_file_count"] != record["file_count"]
            or record["final_total_bytes"] != record["total_bytes"]
            or record["final_tree_sha256"] != record["tree_sha256"]
            or record["final_realpath"] != record["realpath"]
        ):
            raise CollectionError(f"{tree_kind} runtime tree final binding differs")
        measured = _tree_summary(
            path=record["logical_path"],
            suffix=suffix,
            expected=record,
            path_id=record["path_id"],
            contract_logical_path=record["contract_logical_path"],
        )
        expected_initial = {
            key: record[key]
            for key in (
                "contract_logical_path",
                "file_count",
                "include_suffixes",
                "logical_path",
                "path_id",
                "realpath",
                "total_bytes",
                "tree_kind",
                "tree_sha256",
                "tree_summary_id",
            )
        }
        if measured != expected_initial:
            raise CollectionError(f"{tree_kind} runtime tree evidence differs")
        measured_by_kind[tree_kind] = measured

    import_rows = _strict_list(
        runtime.get("import_evidence"),
        name="runtime import evidence",
    )
    if (
        set(modules) != {"traci", "sumolib"}
        or len(import_rows) != 2
        or any(type(row) is not dict for row in import_rows)
        or [row.get("module") for row in import_rows] != ["traci", "sumolib"]
    ):
        raise CollectionError("runtime import evidence universe/order differs")
    origins: dict[str, dict[str, Any]] = {}
    for row, (_tree_kind, _suffix, module_name) in zip(
        rows[:2],
        _TREE_SPECS[:2],
        strict=True,
    ):
        assert module_name is not None
        import_record = next(item for item in import_rows if item["module"] == module_name)
        import_record = _exact_keys(
            import_record,
            _IMPORT_EVIDENCE_KEYS,
            name=f"{module_name} import evidence",
        )
        tree = measured_by_kind[row["tree_kind"]]
        if (
            import_record["tree_summary_id"] != tree["tree_summary_id"]
            or import_record["final_origin_realpath"]
            != import_record["origin_realpath"]
            or import_record["final_origin_byte_count"]
            != import_record["origin_byte_count"]
            or import_record["final_origin_sha256"] != import_record["origin_sha256"]
        ):
            raise CollectionError(f"{module_name} runtime import final binding differs")
        origin_value = getattr(modules[module_name], "__file__", None)
        if type(origin_value) is not str:
            raise CollectionError(f"{module_name} import origin is unavailable")
        logical = _absolute_logical(origin_value, f"{module_name} origin")
        if logical != import_record["origin_logical_path"] or os.path.islink(logical):
            raise CollectionError(f"{module_name} import logical path differs")
        try:
            mode = os.lstat(logical).st_mode
        except OSError as error:
            raise CollectionError(f"{module_name} import origin cannot be read") from error
        if not stat.S_ISREG(mode):
            raise CollectionError(f"{module_name} import origin is not a regular file")
        real = os.path.realpath(logical)
        prefix = tree["realpath"].rstrip("/") + "/"
        if not real.startswith(prefix):
            raise CollectionError(f"{module_name} import is outside its frozen tree")
        relative = _safe_relative(real[len(prefix) :])
        size, digest = _sha_file(real)
        if (
            real != import_record["origin_realpath"]
            or relative != import_record["relative_path"]
            or size != import_record["origin_byte_count"]
            or digest != import_record["origin_sha256"]
        ):
            raise CollectionError(f"{module_name} import origin differs")
        origins[module_name] = {
            "byte_count": size,
            "realpath": real,
            "sha256": digest,
        }
    return {
        "imports": origins,
        "trees": [measured_by_kind[kind] for kind in expected_kinds],
    }


def _verify_executable(path: str, runtime: Mapping[str, Any], component_id: str) -> str:
    if type(path) is not str or not path.startswith("/"):
        raise CollectionError(f"{component_id} path is not absolute")
    evidence = _component(runtime, component_id)
    real = os.path.realpath(path)
    size, digest = _sha_file(real)
    if (
        real != evidence.get("realpath")
        or size != evidence.get("byte_count")
        or digest != evidence.get("sha256")
    ):
        raise CollectionError(f"{component_id} executable differs from runtime receipt")
    return real


def _verify_traci_origin(traci: Any, runtime: Mapping[str, Any]) -> dict[str, object]:
    origin = getattr(traci, "__file__", None)
    if type(origin) is not str:
        raise CollectionError("TraCI import origin is absent")
    real = os.path.realpath(origin)
    rows = runtime.get("import_evidence")
    if type(rows) is not list:
        raise CollectionError("runtime import evidence is absent")
    matches = [row for row in rows if type(row) is dict and row.get("module") == "traci"]
    if len(matches) != 1:
        raise CollectionError("runtime TraCI import evidence is not unique")
    size, digest = _sha_file(real)
    if (
        real != matches[0].get("origin_realpath")
        or size != matches[0].get("origin_byte_count")
        or digest != matches[0].get("origin_sha256")
    ):
        raise CollectionError("TraCI import origin differs from runtime receipt")
    return {"byte_count": size, "realpath": real, "sha256": digest}


def _persist_netconvert_output(
    directory: Path,
    stdout: bytes | None,
    stderr: bytes | None,
) -> tuple[bytes, bytes]:
    observations: dict[str, dict[str, object]] = {}
    retained: dict[str, bytes] = {}
    for stream_name, value in (("stdout", stdout), ("stderr", stderr)):
        available = value is not None
        if value is None:
            value = b""
        if type(value) is not bytes:
            raise CollectionError("netconvert returned a non-binary output stream")
        retained_raw = value[:MAX_LOG_BYTES]
        _write_file(directory / f"netconvert_{stream_name}.bin", retained_raw)
        retained[stream_name] = retained_raw
        observations[stream_name] = {
            "available": available,
            "byte_count": len(value),
            "retained_byte_count": len(retained_raw),
            "retained_sha256": _sha256(retained_raw),
            "sha256": _sha256(value),
            "truncated": len(retained_raw) != len(value),
        }
    _write_file(
        directory / "netconvert_output_capture.json",
        _canonical_json(
            {
                "schema_version": "T2-TLS-SV01-NETCONVERT-OUTPUT-CAPTURE-v0.1.0",
                "stderr": observations["stderr"],
                "stdout": observations["stdout"],
            }
        ),
    )
    return retained["stdout"], retained["stderr"]


def _compile_network(
    *,
    program_id: str,
    root: Path,
    input_files: Mapping[str, bytes],
    tls_server: Any,
    tls_module: Any,
    netconvert: str,
    timeout_seconds: int,
) -> tuple[bytes, dict[str, bytes]]:
    directory = root / program_id
    directory.mkdir(mode=0o700)
    names = {
        "network/original_two_corridor.nod.xml": "original_two_corridor.nod.xml",
        "network/original_two_corridor.edg.xml": "original_two_corridor.edg.xml",
        "network/original_two_corridor.con.xml": "original_two_corridor.con.xml",
    }
    for source, target in names.items():
        _write_file(directory / target, input_files[source])
    selected_tls = tls_server.selected_program_tls_input_bytes(
        input_files["network/original_two_corridor.tll.xml"], program_id
    )
    _write_file(directory / "selected_program.tll.xml", selected_tls)
    argv = [
        netconvert,
        "--node-files",
        "original_two_corridor.nod.xml",
        "--edge-files",
        "original_two_corridor.edg.xml",
        "--connection-files",
        "original_two_corridor.con.xml",
        "--tllogic-files",
        "selected_program.tll.xml",
        "--output-file",
        "netconvert_native.net.xml",
        "--no-turnarounds",
        "true",
        "--offset.disable-normalization",
        "true",
        "--xml-validation",
        "local",
    ]
    try:
        result = subprocess.run(
            argv,
            cwd=directory,
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=dict(os.environ),
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as error:
        stdout = error.stdout if type(error.stdout) is bytes else None
        stderr = error.stderr if type(error.stderr) is bytes else None
        _persist_netconvert_output(directory, stdout, stderr)
        raise CollectionError(f"netconvert timed out for {program_id}") from error
    except (OSError, subprocess.SubprocessError) as error:
        raise CollectionError(f"netconvert failed to execute for {program_id}") from error
    stdout_raw, stderr_raw = _persist_netconvert_output(
        directory,
        result.stdout,
        result.stderr,
    )
    if (
        result.returncode != 0
        or stdout_raw != _NETCONVERT_STDOUT
        or stderr_raw != b""
        or len(result.stdout) != len(stdout_raw)
        or len(result.stderr) != len(stderr_raw)
    ):
        raise CollectionError(f"netconvert output differs for {program_id}")
    native_network = _read_regular(
        directory / "netconvert_native.net.xml",
        name=f"{program_id} native compiled network",
        maximum=MAX_MEMBER_BYTES,
    )
    tls_module._compiled_tls_projection(native_network)
    try:
        network = tls_server.selected_program_compiled_network_bytes(
            native_network, program_id
        )
    except Exception as error:
        raise CollectionError(
            f"compiled network exact TLS permutation failed for {program_id}"
        ) from error
    _write_file(directory / "original_two_corridor.net.xml", network)
    tls_module._compiled_tls_projection(network)
    try:
        logic_rows = ElementTree.fromstring(network).findall("tlLogic")
    except ElementTree.ParseError as error:
        raise CollectionError("compiled network XML cannot be parsed") from error
    last_by_tls: dict[str, str] = {}
    for row in logic_rows:
        tls_id = row.attrib.get("id")
        loaded_program = row.attrib.get("programID")
        if tls_id in tls_module.TLS_IDS and loaded_program in tls_module.PROGRAM_IDS:
            last_by_tls[tls_id] = loaded_program
    if last_by_tls != {tls_id: program_id for tls_id in tls_module.TLS_IDS}:
        raise CollectionError(f"{program_id} is not the last-loaded initial TLS program")
    receipt = _canonical_json(
        {
            "launch_network_sha256": _sha256(network),
            "native_network_sha256": _sha256(native_network),
            "network_transform_id": COMPILED_NETWORK_TRANSFORM_ID,
            "program_id": program_id,
            "return_code": result.returncode,
            "schema_version": COMPILE_SCHEMA_VERSION,
            "selected_tls_input_sha256": _sha256(selected_tls),
            "simulation_step_called": False,
            "stderr_sha256": _sha256(stderr_raw),
            "stdout_sha256": _sha256(stdout_raw),
            "xml_validation_mode": "local",
        }
    )
    files = {
        f"compile/{program_id}/compile_receipt.json": receipt,
        f"compile/{program_id}/netconvert_native.net.xml": native_network,
        f"compile/{program_id}/netconvert_stderr.bin": stderr_raw,
        f"compile/{program_id}/netconvert_stdout.bin": stdout_raw,
        f"compile/{program_id}/original_two_corridor.net.xml": network,
        f"compile/{program_id}/selected_program.tll.xml": selected_tls,
    }
    return network, files


def _loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    if type(port) is not int or not 1024 <= port <= 65535:
        raise CollectionError("loopback port allocation failed")
    return port


def _process_start_ticks(pid: int) -> int:
    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="strict")
        fields = text[text.rfind(")") + 2 :].split()
        value = int(fields[19])
    except (OSError, ValueError, IndexError) as error:
        raise CollectionError("cannot bind the SUMO process start ticks") from error
    if value <= 0:
        raise CollectionError("SUMO process start ticks are invalid")
    return value


def _new_identity(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex}"


def _session_run_id(global_run_id: str, role_id: str, program_id: str, arm_id: str) -> str:
    preimage = f"{global_run_id}\0{role_id}\0{program_id}\0{arm_id}".encode("ascii")
    return f"tls-session-{hashlib.sha256(preimage).hexdigest()[:32]}"


def _pair_id(global_run_id: str, role_id: str, program_id: str) -> str:
    preimage = f"{global_run_id}\0{role_id}\0{program_id}".encode("ascii")
    return f"tls-pair-{hashlib.sha256(preimage).hexdigest()[:32]}"


def _terminate_owned_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def _run_session(
    *,
    program_id: str,
    arm_id: str,
    global_run_id: str,
    role_id: str,
    network: bytes,
    empty_route: bytes,
    runtime_lock: bytes,
    runtime_attestation: bytes,
    sumo: str,
    traci: Any,
    tls_module: Any,
    work_root: Path,
    timeout_seconds: int,
) -> tuple[Any, dict[str, bytes]]:
    cell = f"{program_id}--{arm_id}"
    work = work_root / cell
    work.mkdir(mode=0o700)
    _write_file(work / "network.net.xml", network)
    _write_file(work / "empty.rou.xml", empty_route)
    stdout_path = work / "sumo_stdout.bin"
    stderr_path = work / "sumo_stderr.bin"
    connect_diagnostics_path = work / "traci_connect_diagnostics.json"
    port_number = _loopback_port()
    frozen_contract = tls_module._parse_canonical_object(
        tls_module.FROZEN_LAUNCH_CONTRACT_BYTES,
        name="frozen launch contract",
    )
    frozen_options = frozen_contract["sumo_option_tokens"]
    argv = [
        sumo,
        "--net-file",
        "network.net.xml",
        "--route-files",
        "empty.rou.xml",
        "--remote-port",
        str(port_number),
        "--num-clients",
        "1",
        "--begin",
        "0",
        "--step-length",
        "0.5",
        "--xml-validation",
        "local",
        *frozen_options,
    ]
    command_raw = _canonical_json(
        {
            "begin_ms": 0,
            "client_count": 1,
            "frozen_option_tokens": frozen_options,
            "program_id": program_id,
            "schema_version": COMMAND_SCHEMA_VERSION,
            "simulation_step_budget": 0,
            "step_length_ms": 500,
            "traci_load_budget": 0,
            "xml_validation_mode": "local",
        }
    )
    process: subprocess.Popen[bytes] | None = None
    connection: Any | None = None
    evidence: Any | None = None
    launch_id = _new_identity("launch")
    connection_id = _new_identity("connection")
    session_id = _new_identity("session")
    capture_id = _new_identity("capture")
    session_run_id = _session_run_id(global_run_id, role_id, program_id, arm_id)
    pair_id = _pair_id(global_run_id, role_id, program_id)
    launch_raw = b""
    connection_raw = b""
    start_ticks = 0
    process_id: str | None = None
    fallback_close_attempted = False
    fallback_close_error: Exception | None = None
    try:
        _write_file(work / "transient_sumo_command.json", command_raw)
        with stdout_path.open("xb", buffering=0) as stdout_stream, stderr_path.open(
            "xb", buffering=0
        ) as stderr_stream:
            process = subprocess.Popen(
                argv,
                cwd=work,
                stdin=subprocess.DEVNULL,
                stdout=stdout_stream,
                stderr=stderr_stream,
                env=dict(os.environ),
                close_fds=True,
            )
            start_ticks = _process_start_ticks(process.pid)
            process_id = f"pid-{process.pid}-start-{start_ticks}"
            process_start_raw = _canonical_json(
                {
                    "arm_id": arm_id,
                    "command_sha256": _sha256(command_raw),
                    "domain_scope": DOMAIN_SCOPE,
                    "environment_role_id": role_id,
                    "launch_id": launch_id,
                    "owned_process_pid": process.pid,
                    "process_id": process_id,
                    "process_start_ticks": start_ticks,
                    "program_id": program_id,
                    "research_execution_authorized": False,
                    "run_id": session_run_id,
                    "scenario_pair_id": pair_id,
                    "schema_version": PROCESS_START_DIAGNOSTIC_SCHEMA_VERSION,
                    "session_id": session_id,
                    "simulation_step_called": False,
                    "traffic_process_started": True,
                    "traci_load_called": False,
                }
            )
            _write_file(work / "transient_process_start.json", process_start_raw)
            if process.poll() is not None:
                raise CollectionError(f"owned SUMO process exited before connect for {cell}")
            launch_raw = tls_module.canonical_json_bytes(
                {
                    "arm_id": arm_id,
                    "compiled_network_sha256": _sha256(network),
                    "domain_scope": DOMAIN_SCOPE,
                    "empty_route_sha256": _sha256(empty_route),
                    "environment_role_id": role_id,
                    "launch_contract_sha256": tls_module.FROZEN_LAUNCH_CONTRACT_SHA256,
                    "launch_id": launch_id,
                    "process_id": process_id,
                    "run_id": session_run_id,
                    "runtime_attestation_sha256": _sha256(runtime_attestation),
                    "scenario_pair_id": pair_id,
                    "schema_version": tls_module.LAUNCH_RECEIPT_SCHEMA_VERSION,
                    "traffic_process_started": True,
                }
            )
            _write_file(work / "transient_launch_receipt.json", launch_raw)
            retry_stdout = io.StringIO()
            retry_stderr = io.StringIO()
            connect_error: Exception | None = None
            try:
                with contextlib.redirect_stdout(retry_stdout), contextlib.redirect_stderr(
                    retry_stderr
                ):
                    connection = traci.connect(
                        port=port_number,
                        host="127.0.0.1",
                        numRetries=max(1, int(timeout_seconds / 0.1)),
                        waitBetweenRetries=0.1,
                        proc=process,
                    )
            except Exception as error:
                connect_error = error
            retry_stdout_text = retry_stdout.getvalue()
            retry_stderr_text = retry_stderr.getvalue()
            retry_stdout_raw = retry_stdout_text.encode(
                "utf-8", errors="backslashreplace"
            )
            retry_stderr_raw = retry_stderr_text.encode(
                "utf-8", errors="backslashreplace"
            )
            _write_file(
                work / "traci_retry_stdout.bin",
                retry_stdout_raw[:MAX_LOG_BYTES],
            )
            _write_file(
                work / "traci_retry_stderr.bin",
                retry_stderr_raw[:MAX_LOG_BYTES],
            )
            try:
                connect_diagnostics_raw = _connect_diagnostics_bytes(
                    process=process,
                    retry_stdout=retry_stdout_text,
                    retry_stderr=retry_stderr_text,
                    succeeded=connect_error is None,
                )
            except (CollectionError, UnicodeError) as diagnostics_error:
                diagnostic_stream_bound = MAX_FAILURE_FILE_BYTES // 4
                connect_diagnostics_raw = _canonical_json(
                    {
                        "connection_succeeded": connect_error is None,
                        "diagnostic_failure_message": _bounded_receipt_text(
                            str(diagnostics_error),
                            maximum=512,
                            fallback="diagnostic construction failed",
                        ),
                        "diagnostic_failure_type": type(diagnostics_error).__name__,
                        "owned_process_pid": process.pid,
                        "proc_argument_bound": True,
                        "retry_stderr": _binary_observation(
                            retry_stderr_raw[:diagnostic_stream_bound]
                        ),
                        "retry_stderr_truncated": (
                            len(retry_stderr_raw) > diagnostic_stream_bound
                        ),
                        "retry_stdout": _binary_observation(
                            retry_stdout_raw[:diagnostic_stream_bound]
                        ),
                        "retry_stdout_truncated": (
                            len(retry_stdout_raw) > diagnostic_stream_bound
                        ),
                        "schema_version": FAILURE_CONNECT_DIAGNOSTIC_SCHEMA_VERSION,
                    }
                )
                _write_file(connect_diagnostics_path, connect_diagnostics_raw)
                raise
            _write_file(connect_diagnostics_path, connect_diagnostics_raw)
            if connect_error is not None:
                raise CollectionError(f"TraCI connection failed for {cell}") from connect_error
            if connection is None or process.poll() is not None:
                raise CollectionError(f"owned SUMO process exited before capture for {cell}")
            connection_raw = tls_module.canonical_json_bytes(
                {
                    "arm_id": arm_id,
                    "capture_id": capture_id,
                    "connection_id": connection_id,
                    "domain_scope": DOMAIN_SCOPE,
                    "environment_role_id": role_id,
                    "exclusive_single_client": True,
                    "launch_id": launch_id,
                    "process_id": process_id,
                    "run_id": session_run_id,
                    "scenario_pair_id": pair_id,
                    "schema_version": tls_module.CONNECTION_RECEIPT_SCHEMA_VERSION,
                    "session_id": session_id,
                    "simulation_step_called": False,
                    "traci_connected": True,
                    "traci_load_called": False,
                }
            )
            _write_file(
                work / "transient_connection_receipt.json",
                connection_raw,
            )
            inputs = tls_module.TLSSV01SessionInputs(
                role_id,
                pair_id,
                arm_id,
                session_run_id,
                program_id,
                runtime_lock,
                runtime_attestation,
                network,
                empty_route,
                tls_module.FROZEN_LAUNCH_CONTRACT_BYTES,
                launch_raw,
                connection_raw,
            )
            evidence = tls_module.collect_tls_sv01_session(
                tls_module.TraciTLSSV01Port(connection),
                inputs=inputs,
                session_directory=work / "core_evidence",
            )
            connection = None
            if evidence.gate_status != "PASS" or evidence.physical_preimage_bytes is None:
                raise CollectionError(f"core TLS-SV01 session failed for {cell}")
            try:
                process.wait(timeout=timeout_seconds)
            except subprocess.TimeoutExpired as error:
                raise CollectionError(f"SUMO did not close normally for {cell}") from error
        if process.returncode != 0:
            raise CollectionError(f"SUMO returned nonzero for {cell}")
    finally:
        if connection is not None:
            fallback_close_attempted = True
            try:
                connection.close()
            except Exception as error:
                fallback_close_error = error
        termination_error: Exception | None = None
        try:
            if process is not None:
                _terminate_owned_process(process)
        except Exception as error:
            termination_error = error
        finally:
            process_return_code = process.returncode if process is not None else None
            process_end_raw = _canonical_json(
                {
                    "arm_id": arm_id,
                    "command_sha256": _sha256(command_raw),
                    "connection_id": connection_id,
                    "connection_receipt_written": connection_raw != b"",
                    "domain_scope": DOMAIN_SCOPE,
                    "environment_role_id": role_id,
                    "fallback_close_attempted": fallback_close_attempted,
                    "fallback_close_failure_message": (
                        _bounded_receipt_text(
                            str(fallback_close_error),
                            maximum=512,
                            fallback="connection close failed",
                        )
                        if fallback_close_error is not None
                        else None
                    ),
                    "fallback_close_failure_type": (
                        type(fallback_close_error).__name__
                        if fallback_close_error is not None
                        else None
                    ),
                    "launch_id": launch_id,
                    "launch_receipt_written": launch_raw != b"",
                    "owned_process_pid": process.pid if process is not None else None,
                    "owned_process_terminated": (
                        process is not None and process_return_code is not None
                    ),
                    "process_id": process_id,
                    "process_return_code": process_return_code,
                    "process_start_ticks": start_ticks if process_id is not None else None,
                    "program_id": program_id,
                    "research_execution_authorized": False,
                    "run_id": session_run_id,
                    "scenario_pair_id": pair_id,
                    "schema_version": PROCESS_END_DIAGNOSTIC_SCHEMA_VERSION,
                    "session_id": session_id,
                    "simulation_step_called": False,
                    "termination_failure_message": (
                        _bounded_receipt_text(
                            str(termination_error),
                            maximum=512,
                            fallback="process termination failed",
                        )
                        if termination_error is not None
                        else None
                    ),
                    "termination_failure_type": (
                        type(termination_error).__name__
                        if termination_error is not None
                        else None
                    ),
                    "traffic_process_started": process is not None,
                    "traci_connected": connection_raw != b"",
                    "traci_load_called": False,
                }
            )
            _write_file(work / "transient_process_end.json", process_end_raw)
        if termination_error is not None:
            raise CollectionError(
                f"owned SUMO process termination failed for {cell}"
            ) from termination_error
    if process is None or evidence is None:
        raise CollectionError(f"session evidence is incomplete for {cell}")
    sumo_stdout_raw = _read_regular(
        stdout_path, name=f"{cell} SUMO stdout", maximum=MAX_LOG_BYTES, allow_empty=True
    )
    stderr_raw = _read_regular(
        stderr_path, name=f"{cell} SUMO stderr", maximum=MAX_LOG_BYTES, allow_empty=True
    )
    connect_diagnostics_raw = _read_regular(
        connect_diagnostics_path,
        name=f"{cell} TraCI connect diagnostics",
        maximum=MAX_LOG_BYTES,
    )
    stdout_raw = _combined_stdout_evidence(sumo_stdout_raw, connect_diagnostics_raw)
    identity = dict(evidence.identity_ids)
    process_raw = _canonical_json(
        {
            "arm_id": arm_id,
            "close_completed": True,
            "command_sha256": _sha256(command_raw),
            "connection_id": identity["connection_id"],
            "domain_scope": DOMAIN_SCOPE,
            "environment_role_id": role_id,
            "launch_id": identity["launch_id"],
            "process_id": identity["process_id"],
            "process_return_code": process.returncode,
            "process_start_ticks": start_ticks,
            "program_id": program_id,
            "research_execution_authorized": False,
            "run_id": session_run_id,
            "schema_version": PROCESS_SCHEMA_VERSION,
            "session_id": identity["session_id"],
            "simulation_step_called": False,
            "stderr_byte_count": len(stderr_raw),
            "stderr_sha256": _sha256(stderr_raw),
            "stdout_byte_count": len(stdout_raw),
            "stdout_sha256": _sha256(stdout_raw),
            "traffic_process_started": True,
            "traci_connected": True,
            "traci_load_called": False,
        }
    )
    base = f"sessions/{cell}"
    return evidence, {
        f"{base}/connection_receipt.json": connection_raw,
        f"{base}/launch_receipt.json": launch_raw,
        f"{base}/physical_preimage.json": evidence.physical_preimage_bytes,
        f"{base}/process_receipt.json": process_raw,
        f"{base}/sumo_command.json": command_raw,
        f"{base}/sumo_stderr.bin": stderr_raw,
        f"{base}/sumo_stdout.bin": stdout_raw,
        f"{base}/tls_sv01_session.json": evidence.artifact_bytes,
        f"{base}/tls_sv01_trace.jsonl": evidence.trace_bytes,
    }


def collect(arguments: argparse.Namespace) -> bytes:
    if platform.system() != "Linux":
        raise CollectionError("TLS-SV01 collector is Linux-server-only")
    _strict_id(arguments.role_id, name="role ID")
    _strict_id(arguments.run_id, name="run ID")
    if _COMMIT.fullmatch(arguments.source_commit or "") is None:
        raise CollectionError("source commit is invalid")
    expected_bundle_sha = _strict_sha(
        arguments.expected_input_bundle_sha256, name="expected input bundle digest"
    )
    expected_collector_sha = _strict_sha(
        arguments.expected_collector_sha256, name="expected collector digest"
    )
    expected_runtime_sha = _strict_sha(
        arguments.expected_runtime_receipt_sha256, name="expected runtime digest"
    )
    collector_raw = _read_regular(
        Path(__file__).resolve(), name="collector source", maximum=1_000_000
    )
    if _sha256(collector_raw) != expected_collector_sha:
        raise CollectionError("collector source digest differs")
    input_raw, input_files = _read_input_tar(arguments.input_bundle)
    if _sha256(input_raw) != expected_bundle_sha:
        raise CollectionError("input bundle digest differs")
    observed_digests: dict[str, str | None] = {
        "collector_source_sha256": _sha256(collector_raw),
        "input_bundle_sha256": _sha256(input_raw),
        "runtime_receipt_sha256": None,
    }
    temporary_context = tempfile.TemporaryDirectory(
        prefix="t2-tls-sv01-", dir=arguments.output.parent
    )
    temporary = temporary_context.__enter__()
    root = Path(temporary)
    failure_stage = "input_materialization"
    try:
        _write_tree(root, input_files)
        source_root = root / "source"
        sys.path.insert(0, str(source_root))
        failure_stage = "controlled_input_verification"
        try:
            from cascade_pinn.sumo import tls_sv01 as tls_module
            from cascade_pinn.sumo import tls_sv01_server_v05 as tls_server
        except Exception as error:
            raise CollectionError("controlled TLS-SV01 source cannot be imported") from error
        if (
            tls_server.COMPILE_SCHEMA_VERSION != COMPILE_SCHEMA_VERSION
            or tls_server.COMPILED_NETWORK_TRANSFORM_ID
            != COMPILED_NETWORK_TRANSFORM_ID
            or tls_server.EVIDENCE_SCHEMA_VERSION != EVIDENCE_SCHEMA_VERSION
        ):
            raise CollectionError("controlled TLS-SV01 source schemas differ")
        source_digests = {
            path: _sha256(input_files[path]) for path in tls_server.SOURCE_PATHS
        }
        try:
            verified_input = tls_server.verify_tls_sv01_input_bundle_bytes(
                input_raw,
                expected_collector_sha256=expected_collector_sha,
                expected_role_id=arguments.role_id,
                expected_run_id=arguments.run_id,
                expected_source_commit=arguments.source_commit,
                expected_source_sha256=source_digests,
            )
        except (TypeError, ValueError) as error:
            raise CollectionError("input bundle failed production verification") from error
        runtime_raw = verified_input.files["runtime/runtime_attestation.json"]
        observed_digests["runtime_receipt_sha256"] = _sha256(runtime_raw)
        if _sha256(runtime_raw) != expected_runtime_sha:
            raise CollectionError("runtime receipt digest differs")
        failure_stage = "runtime_verification"
        runtime_value = json.loads(runtime_raw.decode("utf-8", errors="strict"))
        sumo = _verify_executable(arguments.sumo, runtime_value, "SUMO")
        netconvert = _verify_executable(arguments.netconvert, runtime_value, "NETCONVERT")
        python = _verify_executable(sys.executable, runtime_value, "PYTHON")
        if os.path.realpath(arguments.python) != python:
            raise CollectionError("collector Python argument differs from process executable")
        try:
            import traci
            import sumolib
        except Exception as error:
            raise CollectionError("SUMO Python modules cannot be imported") from error
        runtime_guard_before = _runtime_guard(
            runtime_value,
            {"sumolib": sumolib, "traci": traci},
        )
        traci_origin = _verify_traci_origin(traci, runtime_value)
        if runtime_guard_before["imports"]["traci"] != traci_origin:
            raise CollectionError("TraCI import identity disagrees across runtime checks")
        compile_root = root / "compile_work"
        session_root = root / "session_work"
        compile_root.mkdir(mode=0o700)
        session_root.mkdir(mode=0o700)
        evidence_files: dict[str, bytes] = {}
        networks: dict[str, bytes] = {}
        failure_stage = "network_compile"
        for program_id in tls_module.PROGRAM_IDS:
            network, compile_files = _compile_network(
                program_id=program_id,
                root=compile_root,
                input_files=verified_input.files,
                tls_server=tls_server,
                tls_module=tls_module,
                netconvert=netconvert,
                timeout_seconds=arguments.timeout_seconds,
            )
            networks[program_id] = network
            evidence_files.update(compile_files)
        evidences = []
        cells = []
        failure_stage = "zero_step_session"
        for program_id in tls_module.PROGRAM_IDS:
            for arm_id in ("EVENT", "NO_EVENT"):
                evidence, session_files = _run_session(
                    program_id=program_id,
                    arm_id=arm_id,
                    global_run_id=arguments.run_id,
                    role_id=arguments.role_id,
                    network=networks[program_id],
                    empty_route=verified_input.files["network/empty.rou.xml"],
                    runtime_lock=verified_input.files["runtime/runtime_lock.json"],
                    runtime_attestation=runtime_raw,
                    sumo=sumo,
                    traci=traci,
                    tls_module=tls_module,
                    work_root=session_root,
                    timeout_seconds=arguments.timeout_seconds,
                )
                evidences.append(evidence)
                evidence_files.update(session_files)
                cells.append(f"{program_id}--{arm_id}")
        failure_stage = "post_runtime_guard"
        runtime_guard_after = _runtime_guard(
            runtime_value,
            {"sumolib": sumolib, "traci": traci},
        )
        if runtime_guard_after != runtime_guard_before:
            raise CollectionError("runtime tree/import evidence changed during TLS-SV01")
        matrix = tls_module.verify_tls_sv01_environment_matrix(evidences)
        network_digests = {
            program: _sha256(network) for program, network in networks.items()
        }
        role_receipt = _canonical_json(
            {
                "compiled_network_sha256_by_program": network_digests,
                "first_step_action": "HOLD",
                "matrix_artifact_sha256": _sha256(matrix.artifact_bytes),
                "research_execution_authorized": False,
                "role_id": arguments.role_id,
                "run_id": arguments.run_id,
                "schema_version": ROLE_SCHEMA_VERSION,
                "session_cells": cells,
                "status": "PASS",
                "traci_origin": traci_origin,
            }
        )
        evidence_files["role_receipt.json"] = role_receipt
        _verify_executable(sumo, runtime_value, "SUMO")
        _verify_executable(netconvert, runtime_value, "NETCONVERT")
        _verify_executable(sys.executable, runtime_value, "PYTHON")
        if _verify_traci_origin(traci, runtime_value) != traci_origin:
            raise CollectionError("TraCI import origin changed during collection")
        manifest = {
            "compiled_network_sha256_by_program": network_digests,
            "domain_scope": DOMAIN_SCOPE,
            "file_records": _file_records(evidence_files),
            "input_bundle_sha256": _sha256(input_raw),
            "research_execution_authorized": False,
            "role_id": arguments.role_id,
            "run_id": arguments.run_id,
            "schema_version": EVIDENCE_SCHEMA_VERSION,
            "session_cells": cells,
            "simulation_step_called": False,
            "source_commit": arguments.source_commit,
        }
        manifest["manifest_payload_sha256"] = _sha256(_canonical_json(manifest))
        evidence_files["evidence_manifest.json"] = _canonical_json(manifest)
        evidence_raw = _write_tar(arguments.output, evidence_files)
    except (CollectionError, OSError, TypeError, ValueError) as error:
        failure_raw = _write_failure_archive(
            arguments,
            error,
            failure_stage=failure_stage,
            root=root,
            observed_digests=observed_digests,
        )
        raise _FailureEvidenceWritten(error, failure_raw) from error
    finally:
        if "source_root" in locals() and str(source_root) in sys.path:
            sys.path.remove(str(source_root))
        temporary_context.cleanup()
    return evidence_raw


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect server-only, zero-step TLS-SV01 evidence."
    )
    parser.add_argument("--input-bundle", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--role-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--expected-input-bundle-sha256", required=True)
    parser.add_argument("--expected-collector-sha256", required=True)
    parser.add_argument("--expected-runtime-receipt-sha256", required=True)
    parser.add_argument("--sumo", required=True)
    parser.add_argument("--netconvert", required=True)
    parser.add_argument("--python", required=True)
    parser.add_argument("--timeout-seconds", type=int, default=90)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    failure_stage = "argument_preflight"
    exit_code = 0
    status = "PASS_EVIDENCE_WRITTEN"
    error_to_report: Exception | None = None
    try:
        arguments.output = Path(os.path.abspath(arguments.output))
        if arguments.output.exists() or arguments.output.is_symlink():
            raise CollectionError("evidence output target already exists")
        if (
            type(arguments.timeout_seconds) is not int
            or type(arguments.timeout_seconds) is bool
            or not 10 <= arguments.timeout_seconds <= 300
        ):
            raise CollectionError("timeout is outside the frozen bound")
        arguments.input_bundle = arguments.input_bundle.resolve(strict=True)
        failure_stage = "input_validation"
        evidence_raw = collect(arguments)
    except _FailureEvidenceWritten as written:
        evidence_raw = written.evidence_raw
        error_to_report = written.error
        exit_code = 2
        status = "FAIL_EVIDENCE_WRITTEN"
    except (CollectionError, OSError, TypeError, ValueError) as error:
        error_to_report = error
        try:
            evidence_raw = _write_failure_archive(
                arguments,
                error,
                failure_stage=failure_stage,
                root=None,
            )
        except (CollectionError, OSError, TypeError, ValueError) as archive_error:
            print(
                f"TLS-SV01 collection failed: {error}; "
                f"failure evidence could not be written: {archive_error}",
                file=sys.stderr,
            )
            return 2
        exit_code = 2
        status = "FAIL_EVIDENCE_WRITTEN"
    if error_to_report is not None:
        print(f"TLS-SV01 collection failed: {error_to_report}", file=sys.stderr)
    sys.stdout.buffer.write(
        _canonical_json(
            {
                "byte_count": len(evidence_raw),
                "output_name": arguments.output.name,
                "sha256": _sha256(evidence_raw),
                "status": status,
            }
        )
    )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
