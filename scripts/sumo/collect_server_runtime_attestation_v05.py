#!/usr/bin/env python3
"""Self-contained Linux collector for T2 SUMO runtime micro-gates.

Only read-only runtime inspection and the optional netconvert schema compiler
probe are implemented. The collector never starts SUMO traffic, imports TraCI
in its own process, or calls simulationStep.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import stat
import struct
import subprocess
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


SCHEMA_VERSION = "T2-SUMO-SERVER-RUNTIME-ATTESTATION-v0.1.3"
DOMAIN_SCOPE = "road_transportation_network_only"
CLEAN_PATH = "/usr/bin:/bin"
LDD_LOGICAL_PATH = "/usr/bin/ldd"
LDD_TOOL_ID = "LDD"
LDD_FINAL_OBSERVATION_COUNT = 10
LOCK_ARTIFACT_SHA256 = (
    "ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb"
)
LOCK_PAYLOAD_SHA256 = (
    "dfb09040cfc78642faf34c23e17f232ee773ad7f15b5a6ae9691902f665845b4"
)
LOCK_BYTE_COUNT = 15089
MAX_FILE_BYTES = 1 << 34
MAX_TREE_FILES = 4096
MAX_TREE_TOTAL_BYTES = 1 << 40
MAX_SUBPROCESS_OUTPUT = 1 << 20
MAX_SCHEMA_OUTPUT_BYTES = 1 << 20
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z", re.ASCII)
ELF_PARSER_ALGORITHM = "T2-ELF-PT-INTERP-STDLIB-v1"
ELF_PATH_MAX = 4096
MAX_ELF_FILE_BYTES = 1 << 30
MAX_ELF_PROGRAM_HEADERS = 1024
MAX_ELF_PROGRAM_TABLE_BYTES = 1 << 20
PN_XNUM = 0xFFFF
PT_INTERP = 3
_LDD_ARROW = re.compile(
    r"^\s*(\S+)\s+=>\s+(\S+)\s+\(0x[0-9a-fA-F]+\)\s*$"
)
_LDD_DIRECT = re.compile(
    r"^\s*(/\S+)\s+\(0x[0-9a-fA-F]+\)\s*$"
)
_LDD_VIRTUAL = re.compile(
    r"^\s*((?:linux-vdso|linux-gate)\.\S+)\s+"
    r"\(0x[0-9a-fA-F]+\)\s*$"
)
_COMPONENT_ROLE_KEYS = (
    ("SUMO", "sumo_path_id"),
    ("NETCONVERT", "netconvert_path_id"),
    ("DUAROUTER", "duarouter_path_id"),
    ("PYTHON", "python_path_id"),
)
_TREE_ROLE_KEYS = (
    ("TRACI_PYTHON_SOURCE", "traci_tree_path_id", ".py"),
    ("SUMOLIB_PYTHON_SOURCE", "sumolib_tree_path_id", ".py"),
    ("SUMO_XML_SCHEMA", "xsd_tree_path_id", ".xsd"),
    ("SUMO_TYPEMAP", "typemap_tree_path_id", ".xml"),
)
_GATE_PURPOSES = (
    ("T2-RUNTIME-SV01", "VERSION_OS_ARCH_LOGICAL_AND_REALPATH_READBACK"),
    (
        "T2-RUNTIME-SV02",
        "ELF_BINARY_DYNAMIC_LOADER_AND_DEPENDENCY_HASH_READBACK",
    ),
    (
        "T2-RUNTIME-SV03",
        "PYTHON_TRACI_SUMOLIB_TREE_AND_IMPORT_READBACK",
    ),
    (
        "T2-RUNTIME-SV04",
        "SUMO_HOME_ENVIRONMENT_AND_SCHEMA_RESOLUTION_READBACK",
    ),
)
_TOY_NODES = (
    b'<?xml version="1.0" encoding="UTF-8"?>\n'
    b'<nodes xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    b'xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/'
    b'nodes_file.xsd">\n'
    b'  <node id="n0" x="0.0" y="0.0"/>\n'
    b'  <node id="n1" x="100.0" y="0.0"/>\n'
    b"</nodes>\n"
)
_TOY_EDGES = (
    b'<?xml version="1.0" encoding="UTF-8"?>\n'
    b'<edges xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    b'xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/'
    b'edges_file.xsd">\n'
    b'  <edge id="e0" from="n0" to="n1" numLanes="1" speed="13.89"/>\n'
    b"</edges>\n"
)
_EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
_NETCONVERT_SUCCESS_STDOUT = b"Success.\n"
_SCHEMA_PROBE_PROFILE_ID = "T2-NETCONVERT-PLAINXML-LOCAL-XSD-v1"
_SCHEMA_RESOLUTION_POLICY = (
    "SUMO_HOME_DATA_XSD_LOCAL_ONLY_NO_NETWORK_FALLBACK"
)


class CollectionError(RuntimeError):
    """A server measurement failed closed."""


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


def _duplicate_guard(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise CollectionError(f"duplicate lock key: {key}")
        value[key] = item
    return value


def _load_lock(path: Path) -> tuple[bytes, dict[str, Any]]:
    raw = path.read_bytes()
    if (
        len(raw) != LOCK_BYTE_COUNT
        or hashlib.sha256(raw).hexdigest() != LOCK_ARTIFACT_SHA256
    ):
        raise CollectionError("runtime lock artifact is not the frozen trust root")
    if (
        raw.startswith(b"\xef\xbb\xbf")
        or b"\r" in raw
        or b"\t" in raw
        or not raw.endswith(b"\n")
        or raw.endswith(b"\n\n")
    ):
        raise CollectionError("runtime lock encoding is not canonical")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_duplicate_guard,
            parse_float=lambda _value: (_ for _ in ()).throw(
                CollectionError("lock floats are forbidden")
            ),
            parse_constant=lambda _value: (_ for _ in ()).throw(
                CollectionError("lock non-finite numbers are forbidden")
            ),
        )
    except (UnicodeError, json.JSONDecodeError) as error:
        raise CollectionError("runtime lock JSON is invalid") from error
    if type(value) is not dict or _canonical_bytes(value) != raw:
        raise CollectionError("runtime lock JSON is not canonical")
    preimage = dict(value)
    embedded = preimage.pop("contract_payload_sha256", None)
    if (
        embedded != LOCK_PAYLOAD_SHA256
        or hashlib.sha256(_canonical_bytes(preimage)).hexdigest()
        != LOCK_PAYLOAD_SHA256
        or value.get("domain_scope") != DOMAIN_SCOPE
        or value.get("gate_decision") != "HOLD"
        or value.get("research_authorized") is not False
    ):
        raise CollectionError("runtime lock semantics are not frozen")
    return raw, value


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


def _require_clean_subprocess_environment(
    environment: dict[str, str],
) -> None:
    if (
        environment.get("PATH") != CLEAN_PATH
        or environment.get("LD_LIBRARY_PATH", "") != ""
        or environment.get("LD_PRELOAD", "") != ""
    ):
        raise CollectionError(
            "formal capture requires PATH=/usr/bin:/bin and empty "
            "LD_LIBRARY_PATH/LD_PRELOAD"
        )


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


def _file_identity(path: str, *, soname: str) -> dict[str, Any]:
    logical = _absolute_logical(path, "file")
    real = os.path.realpath(logical)
    if not os.path.isfile(real):
        raise CollectionError(f"not a regular file: {logical}")
    size, digest = _sha_file(real)
    if size <= 0:
        raise CollectionError(f"executable/dependency is empty: {logical}")
    return {
        "byte_count": size,
        "logical_path": logical,
        "realpath": real,
        "resolution_kind": "FILE",
        "sha256": digest,
        "soname": soname,
    }


def _run(
    argv: list[str], *, environment: dict[str, str]
) -> subprocess.CompletedProcess[bytes]:
    try:
        result = subprocess.run(
            argv,
            check=False,
            capture_output=True,
            env=environment,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise CollectionError(f"subprocess failed: {argv[0]}") from error
    if (
        len(result.stdout) > MAX_SUBPROCESS_OUTPUT
        or len(result.stderr) > MAX_SUBPROCESS_OUTPUT
    ):
        raise CollectionError(f"subprocess output exceeded cap: {argv[0]}")
    return result


def _first_line(result: subprocess.CompletedProcess[bytes], name: str) -> str:
    combined = result.stdout + b"\n" + result.stderr
    try:
        lines = combined.decode("utf-8", errors="strict").splitlines()
    except UnicodeError as error:
        raise CollectionError(f"{name} version output is not UTF-8") from error
    line = next((item.strip() for item in lines if item.strip()), "")
    if (
        result.returncode != 0
        or not line
        or len(line.encode("utf-8")) > 1024
        or any(unicodedata.category(character) == "Cc" for character in line)
    ):
        raise CollectionError(f"{name} version readback failed")
    return unicodedata.normalize("NFC", line)

def _pread_exact(descriptor: int, byte_count: int, offset: int) -> bytes:
    if byte_count < 0 or offset < 0:
        raise CollectionError("negative ELF read range")
    output = bytearray()
    while len(output) < byte_count:
        remaining = byte_count - len(output)
        current_offset = offset + len(output)
        try:
            if hasattr(os, "pread"):
                chunk = os.pread(descriptor, remaining, current_offset)
            else:
                # Non-Linux fallback exists only for local pure-parser tests.
                os.lseek(descriptor, current_offset, os.SEEK_SET)
                chunk = os.read(descriptor, remaining)
        except OSError as error:
            raise CollectionError("bounded ELF read failed") from error
        if not chunk:
            raise CollectionError("ELF read ended before the checked bound")
        output.extend(chunk)
    return bytes(output)


def _sha256_fd(descriptor: int, byte_count: int) -> str:
    digest = hashlib.sha256()
    offset = 0
    while offset < byte_count:
        size = min(1 << 20, byte_count - offset)
        digest.update(_pread_exact(descriptor, size, offset))
        offset += size
    return digest.hexdigest()


def _fstat_signature(value: os.stat_result) -> tuple[int, ...]:
    return (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )


def _measure_nofollow_regular_file(
    path: str, *, label: str
) -> dict[str, Any]:
    """Hash the regular file opened by one no-follow descriptor."""

    logical = _absolute_logical(path, label)
    if os.path.islink(logical):
        raise CollectionError(f"{label} symlink is forbidden")
    flags = (
        os.O_RDONLY
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(logical, flags)
    except OSError as error:
        raise CollectionError(f"{label} no-follow open failed") from error
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise CollectionError(f"{label} is not a regular file")
        if before.st_size <= 0 or before.st_size > MAX_FILE_BYTES:
            raise CollectionError(f"{label} byte count outside cap")
        initial_sha256 = _sha256_fd(descriptor, before.st_size)
        after = os.fstat(descriptor)
        if _fstat_signature(after) != _fstat_signature(before):
            raise CollectionError(f"{label} metadata drifted during hashing")
        final_sha256 = _sha256_fd(descriptor, before.st_size)
        final_stat = os.fstat(descriptor)
        if (
            _fstat_signature(final_stat) != _fstat_signature(before)
            or final_sha256 != initial_sha256
        ):
            raise CollectionError(f"{label} bytes drifted during hashing")
        proc_fd = f"/proc/self/fd/{descriptor}"
        opened_realpath = (
            os.path.realpath(proc_fd)
            if os.path.exists(proc_fd)
            else os.path.realpath(logical)
        )
        return {
            "byte_count": before.st_size,
            "logical_path": logical,
            "realpath": opened_realpath,
            "sha256": initial_sha256,
        }
    finally:
        os.close(descriptor)


def _read_nofollow_regular_file(
    path: Path, *, label: str, max_bytes: int
) -> bytes:
    """Read one stable, bounded regular file through a no-follow descriptor."""

    logical = os.path.abspath(os.fspath(path))
    if os.name == "posix":
        logical = _absolute_logical(logical, label)
    if os.path.islink(logical):
        raise CollectionError(f"{label} symlink is forbidden")
    flags = (
        os.O_RDONLY
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(logical, flags)
    except OSError as error:
        raise CollectionError(f"{label} no-follow open failed") from error
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise CollectionError(f"{label} is not a regular file")
        if before.st_size <= 0 or before.st_size > max_bytes:
            raise CollectionError(f"{label} byte count outside cap")
        initial_raw = _pread_exact(descriptor, before.st_size, 0)
        after = os.fstat(descriptor)
        if _fstat_signature(after) != _fstat_signature(before):
            raise CollectionError(f"{label} metadata drifted during read")
        final_raw = _pread_exact(descriptor, before.st_size, 0)
        final_stat = os.fstat(descriptor)
        if (
            _fstat_signature(final_stat) != _fstat_signature(before)
            or final_raw != initial_raw
        ):
            raise CollectionError(f"{label} bytes drifted during read")
        return initial_raw
    finally:
        os.close(descriptor)


def _initial_ldd_tool_evidence() -> dict[str, Any]:
    return {
        **_measure_nofollow_regular_file(
            LDD_LOGICAL_PATH, label="ldd measurement tool"
        ),
        "observation_count": 1,
        "tool_id": LDD_TOOL_ID,
    }


def _observe_ldd_tool_identity(
    record: dict[str, Any], *, final: bool = False
) -> None:
    observed = _measure_nofollow_regular_file(
        LDD_LOGICAL_PATH, label="ldd measurement tool"
    )
    if record["tool_id"] != LDD_TOOL_ID or any(
        observed[name] != record[name]
        for name in ("byte_count", "logical_path", "realpath", "sha256")
    ):
        raise CollectionError("ldd measurement-tool identity drifted")
    record["observation_count"] += 1
    if final:
        if record["observation_count"] != LDD_FINAL_OBSERVATION_COUNT:
            raise CollectionError("ldd observation count is incomplete")
        record["final_byte_count"] = observed["byte_count"]
        record["final_sha256"] = observed["sha256"]


def _validate_interp_path(raw: bytes) -> str:
    if len(raw) < 2 or len(raw) > ELF_PATH_MAX + 1:
        raise CollectionError("PT_INTERP payload length is outside the cap")
    if raw[-1:] != b"\x00" or b"\x00" in raw[:-1]:
        raise CollectionError(
            "PT_INTERP must contain one terminal NUL and no embedded NUL"
        )
    try:
        value = raw[:-1].decode("utf-8", errors="strict")
    except UnicodeError as error:
        raise CollectionError("PT_INTERP path is not strict UTF-8") from error
    if unicodedata.normalize("NFC", value) != value:
        raise CollectionError("PT_INTERP path is not NFC")
    if (
        not value.startswith("/")
        or "\\" in value
        or "\x00" in value
        or "//" in value
        or any(part in (".", "..") for part in value.split("/"))
        or any(unicodedata.category(character) == "Cc" for character in value)
    ):
        raise CollectionError("PT_INTERP is not a safe absolute POSIX path")
    return value


def _parse_elf_interpreter(
    path: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Parse one PT_INTERP from a bounded ELF using one file descriptor."""

    logical = _absolute_logical(path, "ELF executable")
    if os.path.islink(logical):
        raise CollectionError("ELF executable symlink is forbidden")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(logical, flags)
    except OSError as error:
        raise CollectionError("ELF executable open failed") from error
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise CollectionError("ELF executable is not a regular file")
        if before.st_size <= 0 or before.st_size > MAX_ELF_FILE_BYTES:
            raise CollectionError("ELF executable byte count outside cap")
        initial_sha256 = _sha256_fd(descriptor, before.st_size)
        ident = _pread_exact(descriptor, 16, 0)
        if ident[:4] != b"\x7fELF":
            raise CollectionError("ELF magic mismatch")
        elf_class = ident[4]
        data_encoding = ident[5]
        if elf_class not in (1, 2):
            raise CollectionError("ELF class must be 32-bit or 64-bit")
        if data_encoding not in (1, 2):
            raise CollectionError("ELF data encoding must be LE or BE")
        if ident[6] != 1:
            raise CollectionError("ELF ident version must equal one")
        endian = "<" if data_encoding == 1 else ">"
        if elf_class == 1:
            ehdr_format = endian + "HHIIIIIHHHHHH"
            phdr_format = endian + "IIIIIIII"
            expected_ehsize = 52
            expected_phentsize = 32
        else:
            ehdr_format = endian + "HHIQQQIHHHHHH"
            phdr_format = endian + "IIQQQQQQ"
            expected_ehsize = 64
            expected_phentsize = 56
        if struct.calcsize(ehdr_format) + 16 != expected_ehsize:
            raise CollectionError("internal ELF header format mismatch")
        if struct.calcsize(phdr_format) != expected_phentsize:
            raise CollectionError("internal program-header format mismatch")
        header = _pread_exact(descriptor, expected_ehsize, 0)
        fields = struct.unpack_from(ehdr_format, header, 16)
        elf_version = fields[2]
        phoff = fields[4]
        ehsize = fields[7]
        phentsize = fields[8]
        phnum = fields[9]
        if elf_version != 1:
            raise CollectionError("ELF header version must equal one")
        if ehsize != expected_ehsize or phentsize != expected_phentsize:
            raise CollectionError("ELF header or program-entry size mismatch")
        if phnum == PN_XNUM:
            raise CollectionError("ELF PN_XNUM program count is forbidden")
        if phnum < 1 or phnum > MAX_ELF_PROGRAM_HEADERS:
            raise CollectionError("ELF program-header count outside cap")
        table_size = phnum * phentsize
        if (
            table_size > MAX_ELF_PROGRAM_TABLE_BYTES
            or phoff < ehsize
            or phoff > before.st_size
            or table_size > before.st_size - phoff
        ):
            raise CollectionError("ELF program-header table is out of bounds")
        table = _pread_exact(descriptor, table_size, phoff)
        interpreter_ranges: list[tuple[int, int]] = []
        for index in range(phnum):
            program = struct.unpack_from(
                phdr_format, table, index * phentsize
            )
            if program[0] != PT_INTERP:
                continue
            if elf_class == 1:
                interp_offset = program[1]
                interp_size = program[4]
            else:
                interp_offset = program[2]
                interp_size = program[5]
            if (
                interp_size < 2
                or interp_size > ELF_PATH_MAX + 1
                or interp_offset > before.st_size
                or interp_size > before.st_size - interp_offset
            ):
                raise CollectionError("PT_INTERP range is out of bounds")
            interpreter_ranges.append((interp_offset, interp_size))
        if len(interpreter_ranges) != 1:
            raise CollectionError("ELF must contain exactly one PT_INTERP")
        interp_offset, interp_size = interpreter_ranges[0]
        interp_raw = _pread_exact(descriptor, interp_size, interp_offset)
        interpreter_path = _validate_interp_path(interp_raw)
        after = os.fstat(descriptor)
        if _fstat_signature(after) != _fstat_signature(before):
            raise CollectionError("ELF metadata drifted during bounded parsing")
        final_sha256 = _sha256_fd(descriptor, before.st_size)
        final_stat = os.fstat(descriptor)
        if (
            _fstat_signature(final_stat) != _fstat_signature(before)
            or final_sha256 != initial_sha256
        ):
            raise CollectionError("ELF bytes drifted during bounded parsing")
        proc_fd = f"/proc/self/fd/{descriptor}"
        opened_realpath = (
            os.path.realpath(proc_fd)
            if os.path.exists(proc_fd)
            else os.path.realpath(logical)
        )
        identity = {
            "byte_count": before.st_size,
            "logical_path": logical,
            "realpath": opened_realpath,
            "resolution_kind": "FILE",
            "sha256": initial_sha256,
            "soname": os.path.basename(logical),
        }
    finally:
        os.close(descriptor)
    interpreter = _file_identity(
        interpreter_path, soname=os.path.basename(interpreter_path)
    )
    return identity, interpreter

def _ldd_dependencies(
    executable: str,
    *,
    environment: dict[str, str],
    ldd_tool_evidence: dict[str, Any],
) -> tuple[int, str, list[dict[str, Any]]]:
    _observe_ldd_tool_identity(ldd_tool_evidence)
    result = _run(
        [LDD_LOGICAL_PATH, executable], environment=environment
    )
    _observe_ldd_tool_identity(ldd_tool_evidence)
    if result.returncode != 0:
        raise CollectionError(f"ldd failed: {executable}")
    if result.stderr:
        raise CollectionError("ldd emitted a non-empty warning/error stream")
    stderr_sha256 = hashlib.sha256(result.stderr).hexdigest()
    try:
        text = result.stdout.decode("utf-8", errors="strict")
    except UnicodeError as error:
        raise CollectionError("ldd output is not UTF-8") from error
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if "not found" in line or "statically linked" in line:
            raise CollectionError("ldd closure contains an unresolved item")
        virtual = _LDD_VIRTUAL.fullmatch(line)
        arrow = _LDD_ARROW.fullmatch(line)
        direct = _LDD_DIRECT.fullmatch(line)
        if virtual is not None:
            soname = virtual.group(1)
            record = {
                "byte_count": 0,
                "logical_path": "",
                "realpath": "",
                "resolution_kind": "VIRTUAL",
                "sha256": "",
                "soname": soname,
            }
        elif arrow is not None:
            soname, logical = arrow.groups()
            if not logical.startswith("/"):
                raise CollectionError("ldd dependency is not an absolute path")
            record = _file_identity(logical, soname=soname)
        elif direct is not None:
            logical = direct.group(1)
            soname = os.path.basename(logical)
            record = _file_identity(logical, soname=soname)
        else:
            raise CollectionError(f"unparsed ldd line: {line}")
        if soname in seen:
            raise CollectionError(f"duplicate ldd soname: {soname}")
        seen.add(soname)
        records.append(record)
    if not records or len(records) > 256:
        raise CollectionError("ldd dependency count outside limit")
    records.sort(
        key=lambda item: (
            item["soname"].encode("utf-8"),
            item["realpath"].encode("utf-8"),
        )
    )
    return result.returncode, stderr_sha256, records


def _artifact_record(
    *,
    component_id: str,
    path_id: str,
    contract_logical_path: str,
    path: str,
    expected_sha256: str,
    environment: dict[str, str],
    ldd_tool_evidence: dict[str, Any],
) -> dict[str, Any]:
    identity, interpreter = _parse_elf_interpreter(path)
    if identity["sha256"] != expected_sha256:
        raise CollectionError(
            f"{component_id} bytes differ from the runtime lock"
        )
    version_result = _run([path, "--version"], environment=environment)
    if version_result.stderr:
        raise CollectionError(
            f"{component_id} --version emitted a non-empty stderr stream"
        )
    version_stdout_sha256 = hashlib.sha256(version_result.stdout).hexdigest()
    version_stderr_sha256 = hashlib.sha256(version_result.stderr).hexdigest()
    ldd_code, ldd_stderr_sha256, dependencies = _ldd_dependencies(
        path,
        environment=environment,
        ldd_tool_evidence=ldd_tool_evidence,
    )
    if not any(
        item["resolution_kind"] == "FILE"
        and item["realpath"] == interpreter["realpath"]
        for item in dependencies
    ):
        raise CollectionError("ELF interpreter absent from ldd closure")
    return {
        "byte_count": identity["byte_count"],
        "component_id": component_id,
        "contract_logical_path": contract_logical_path,
        "elf_interpreter": interpreter,
        "elf_parser_algorithm": ELF_PARSER_ALGORITHM,
        "elf_parser_status": "PASS",
        "ldd_complete": True,
        "ldd_dependencies": dependencies,
        "ldd_exit_code": ldd_code,
        "ldd_stderr_sha256": ldd_stderr_sha256,
        "logical_path": identity["logical_path"],
        "path_id": path_id,
        "realpath": identity["realpath"],
        "sha256": identity["sha256"],
        "version_first_line": _first_line(
            version_result, component_id
        ),
        "version_return_code": version_result.returncode,
        "version_stderr_sha256": version_stderr_sha256,
        "version_stdout_sha256": version_stdout_sha256,
    }


def _reverify_file_identity(record: dict[str, Any], label: str) -> None:
    logical = record["logical_path"]
    realpath = record["realpath"]
    if os.path.realpath(logical) != realpath or not os.path.isfile(realpath):
        raise CollectionError(f"{label} path resolution drifted during capture")
    byte_count, sha256 = _sha_file(realpath)
    if byte_count != record["byte_count"] or sha256 != record["sha256"]:
        raise CollectionError(f"{label} bytes drifted during capture")
    record["final_byte_count"] = byte_count
    record["final_sha256"] = sha256


def _reverify_artifact_closures(records: list[dict[str, Any]]) -> None:
    """Rehash every collected ELF identity after the final subprocess."""

    for artifact in records:
        component = artifact["component_id"]
        _reverify_file_identity(artifact, f"{component} executable")
        _reverify_file_identity(
            artifact["elf_interpreter"], f"{component} interpreter"
        )
        for dependency in artifact["ldd_dependencies"]:
            if dependency["resolution_kind"] == "FILE":
                _reverify_file_identity(
                    dependency,
                    f"{component} dependency {dependency['soname']}",
                )
            else:
                dependency["final_byte_count"] = 0
                dependency["final_sha256"] = ""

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


def _reverify_tree_evidence(records: list[dict[str, Any]]) -> None:
    """Resolve every root again and fully rescan each frozen source tree."""

    for record in records:
        expected = {
            "file_count": record["file_count"],
            "include_suffixes": record["include_suffixes"],
            "total_bytes": record["total_bytes"],
            "tree_kind": record["tree_kind"],
            "tree_sha256": record["tree_sha256"],
            "tree_summary_id": record["tree_summary_id"],
        }
        final = _tree_summary(
            path=record["logical_path"],
            suffix=record["include_suffixes"][0],
            expected=expected,
            path_id=record["path_id"],
            contract_logical_path=record["contract_logical_path"],
        )
        if final["realpath"] != record["realpath"]:
            raise CollectionError(
                f"tree root drifted: {record['tree_summary_id']}"
            )
        record["final_realpath"] = final["realpath"]
        record["final_file_count"] = final["file_count"]
        record["final_total_bytes"] = final["total_bytes"]
        record["final_tree_sha256"] = final["tree_sha256"]


def _reverify_import_evidence(
    imports: list[dict[str, Any]],
    trees: list[dict[str, Any]],
) -> None:
    """Re-resolve and rehash imported package origins after tree rescan."""

    tree_by_id = {item["tree_summary_id"]: item for item in trees}
    for record in imports:
        logical = record["origin_logical_path"]
        if os.path.islink(logical):
            raise CollectionError(
                f"{record['module']} final origin is a file symlink"
            )
        try:
            mode = os.lstat(logical).st_mode
        except OSError as error:
            raise CollectionError(
                f"{record['module']} final origin cannot be read"
            ) from error
        if not stat.S_ISREG(mode):
            raise CollectionError(
                f"{record['module']} final origin is not a regular file"
            )
        final_realpath = os.path.realpath(logical)
        tree = tree_by_id[record["tree_summary_id"]]
        prefix = tree["final_realpath"].rstrip("/") + "/"
        if not final_realpath.startswith(prefix):
            raise CollectionError(
                f"{record['module']} final origin is outside final tree"
            )
        if final_realpath != prefix + record["relative_path"]:
            raise CollectionError(
                f"{record['module']} final relative path changed"
            )
        byte_count, sha256 = _sha_file(final_realpath)
        if (
            final_realpath != record["origin_realpath"]
            or byte_count != record["origin_byte_count"]
            or sha256 != record["origin_sha256"]
        ):
            raise CollectionError(
                f"{record['module']} import origin drifted during capture"
            )
        record["final_origin_realpath"] = final_realpath
        record["final_origin_byte_count"] = byte_count
        record["final_origin_sha256"] = sha256

def _import_origins(
    python_path: str,
    *,
    environment: dict[str, str],
) -> tuple[int, str, str, dict[str, dict[str, str]]]:
    program = (
        "import importlib,json,os;"
        "r={};"
        "[(lambda m,n:r.__setitem__(n,"
        "{'logical':os.path.abspath(m.__file__),"
        "'real':os.path.realpath(m.__file__)}))"
        "(importlib.import_module(n),n) for n in ('traci','sumolib')];"
        "print(json.dumps(r,sort_keys=True,separators=(',',':')))"
    )
    result = _run(
        [python_path, "-B", "-S", "-c", program],
        environment=environment,
    )
    if result.returncode != 0:
        raise CollectionError("Python import-origin probe failed")
    if result.stderr:
        raise CollectionError(
            "Python import-origin probe emitted a non-empty stderr stream"
        )
    stdout_sha256 = hashlib.sha256(result.stdout).hexdigest()
    stderr_sha256 = hashlib.sha256(result.stderr).hexdigest()
    try:
        value = json.loads(
            result.stdout.decode("utf-8", errors="strict")
        )
    except (UnicodeError, json.JSONDecodeError) as error:
        raise CollectionError("import-origin output is invalid") from error
    if (
        type(value) is not dict
        or set(value) != {"traci", "sumolib"}
    ):
        raise CollectionError("import-origin module set differs")
    return result.returncode, stdout_sha256, stderr_sha256, value


def _measure_frozen_schema_input(
    path: Path,
    expected_raw: bytes,
    label: str,
) -> tuple[int, str]:
    raw = _read_nofollow_regular_file(
        path,
        label=f"{label} schema input",
        max_bytes=len(expected_raw),
    )
    byte_count = len(raw)
    sha256 = hashlib.sha256(raw).hexdigest()
    if raw != expected_raw:
        raise CollectionError(f"{label} schema input differs from frozen bytes")
    return byte_count, sha256

def _schema_probe(
    *,
    enabled: bool,
    netconvert: str,
    netconvert_path_id: str,
    environment: dict[str, str],
    output_parent: Path,
) -> dict[str, Any]:
    base = {
        "edges_plain_xml_sha256": hashlib.sha256(_TOY_EDGES).hexdigest(),
        "netconvert_path_id": netconvert_path_id,
        "nodes_plain_xml_sha256": hashlib.sha256(_TOY_NODES).hexdigest(),
        "probe_profile_id": _SCHEMA_PROBE_PROFILE_ID,
        "schema_resolution_policy": _SCHEMA_RESOLUTION_POLICY,
        "warnings_suppressed": False,
        "xml_validation_mode": "local",
    }
    if not enabled:
        return {
            **base,
            "edges_final_byte_count": 0,
            "edges_final_sha256": _EMPTY_SHA256,
            "edges_initial_byte_count": 0,
            "edges_initial_sha256": _EMPTY_SHA256,
            "network_output_byte_count": 0,
            "network_output_sha256": _EMPTY_SHA256,
            "nodes_final_byte_count": 0,
            "nodes_final_sha256": _EMPTY_SHA256,
            "nodes_initial_byte_count": 0,
            "nodes_initial_sha256": _EMPTY_SHA256,
            "network_root_tag": "",
            "return_code": -1,
            "status": "NOT_RUN",
            "stderr_byte_count": 0,
            "stderr_sha256": _EMPTY_SHA256,
            "stdout_byte_count": 0,
            "stdout_sha256": _EMPTY_SHA256,
        }
    with tempfile.TemporaryDirectory(
        prefix="t2-runtime-schema-", dir=output_parent
    ) as temporary:
        root = Path(temporary)
        nodes = root / "toy.nod.xml"
        edges = root / "toy.edg.xml"
        network = root / "toy.net.xml"
        nodes.write_bytes(_TOY_NODES)
        edges.write_bytes(_TOY_EDGES)
        nodes_initial_count, nodes_initial_sha256 = (
            _measure_frozen_schema_input(nodes, _TOY_NODES, "nodes")
        )
        edges_initial_count, edges_initial_sha256 = (
            _measure_frozen_schema_input(edges, _TOY_EDGES, "edges")
        )
        argv = [
            netconvert,
            "--node-files",
            str(nodes),
            "--edge-files",
            str(edges),
            "--output-file",
            str(network),
            "--xml-validation",
            "local",
        ]
        result = _run(argv, environment=environment)
        nodes_final_count, nodes_final_sha256 = (
            _measure_frozen_schema_input(nodes, _TOY_NODES, "nodes")
        )
        edges_final_count, edges_final_sha256 = (
            _measure_frozen_schema_input(edges, _TOY_EDGES, "edges")
        )
        if result.returncode != 0:
            raise CollectionError("netconvert schema probe failed")
        if result.stderr:
            raise CollectionError(
                "netconvert schema probe emitted non-empty stderr"
            )
        if result.stdout != _NETCONVERT_SUCCESS_STDOUT:
            raise CollectionError(
                "netconvert schema probe emitted unexpected stdout"
            )
        network_raw = _read_nofollow_regular_file(
            network,
            label="netconvert schema output",
            max_bytes=MAX_SCHEMA_OUTPUT_BYTES,
        )
        try:
            root_tag = ET.fromstring(network_raw).tag
        except ET.ParseError as error:
            raise CollectionError(
                "netconvert output is not well-formed XML"
            ) from error
        if root_tag != "net":
            raise CollectionError("netconvert output root is not net")
        return {
            **base,
            "edges_final_byte_count": edges_final_count,
            "edges_final_sha256": edges_final_sha256,
            "edges_initial_byte_count": edges_initial_count,
            "edges_initial_sha256": edges_initial_sha256,
            "network_output_byte_count": len(network_raw),
            "network_output_sha256": hashlib.sha256(
                network_raw
            ).hexdigest(),
            "network_root_tag": root_tag,
            "nodes_final_byte_count": nodes_final_count,
            "nodes_final_sha256": nodes_final_sha256,
            "nodes_initial_byte_count": nodes_initial_count,
            "nodes_initial_sha256": nodes_initial_sha256,
            "return_code": result.returncode,
            "status": "PASS",
            "stderr_byte_count": len(result.stderr),
            "stderr_sha256": hashlib.sha256(
                result.stderr
            ).hexdigest(),
            "stdout_byte_count": len(result.stdout),
            "stdout_sha256": hashlib.sha256(
                result.stdout
            ).hexdigest(),
        }


def _write_durable_exclusive(path: Path, raw: bytes) -> None:
    target = Path(os.path.abspath(path))
    if not target.parent.is_dir():
        raise CollectionError("receipt parent directory does not exist")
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
            written = os.write(descriptor, raw[offset:])
            if written <= 0:
                raise CollectionError("receipt write made no progress")
            offset += written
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
        read_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        reopened = os.open(target, read_flags)
        try:
            chunks = []
            while True:
                chunk = os.read(reopened, 1 << 20)
                if not chunk:
                    break
                chunks.append(chunk)
        finally:
            os.close(reopened)
        if b"".join(chunks) != raw:
            raise CollectionError("receipt reopen byte comparison failed")
    except BaseException:
        if descriptor >= 0:
            os.close(descriptor)
        if created:
            try:
                os.unlink(target)
            except OSError:
                pass
        raise

def _process_start_ticks() -> int:
    try:
        text = Path("/proc/self/stat").read_text(
            encoding="ascii", errors="strict"
        )
        remainder = text[text.rfind(")") + 2 :].split()
        value = int(remainder[19])
    except (OSError, ValueError, IndexError) as error:
        raise CollectionError("cannot read capture process start ticks") from error
    if value <= 0:
        raise CollectionError("capture process start ticks are invalid")
    return value


def _build_receipt(
    arguments: argparse.Namespace,
    lock: dict[str, Any],
) -> dict[str, Any]:
    if _ID.fullmatch(arguments.run_id) is None:
        raise CollectionError("run_id is not a frozen identifier")
    if _ID.fullmatch(arguments.capture_id) is None:
        raise CollectionError("capture_id is not a frozen identifier")
    if arguments.capture_sequence <= 0:
        raise CollectionError("capture_sequence must be positive")
    roles = {item["role_id"]: item for item in lock["role_records"]}
    if arguments.role_id not in roles:
        raise CollectionError("role_id is not frozen")
    role = roles[arguments.role_id]
    if (
        role.get("xml_validation_mode") != "local"
        or role.get("xml_schema_resolution")
        != "SUMO_HOME_DATA_XSD_LOCAL_ONLY_NO_NETWORK_FALLBACK"
        or role.get("xml_validation_required") is not True
    ):
        raise CollectionError("runtime role schema policy is not local-only")
    if (
        platform.system() != role["operating_system"]["kernel_family"]
        or platform.machine()
        != role["operating_system"]["machine_architecture"]
        or platform.python_version() != role["python_semver"]
    ):
        raise CollectionError("collector platform differs from frozen role")

    sumo_home = _absolute_logical(arguments.sumo_home, "SUMO_HOME")
    sumo_home_raw = os.environ.get("SUMO_HOME", "")
    if (
        not sumo_home_raw
        or os.path.realpath(sumo_home_raw) != os.path.realpath(sumo_home)
    ):
        raise CollectionError("effective SUMO_HOME differs from argument")
    tools = os.path.join(sumo_home, "tools")
    traci_tree = os.path.join(tools, "traci")
    sumolib_tree = os.path.join(tools, "sumolib")
    xsd_tree = os.path.join(sumo_home, "data", "xsd")
    typemap_tree = os.path.join(sumo_home, "data", "typemap")
    pythonpath_raw = os.environ.get("PYTHONPATH", "")
    pythonpath_entries = pythonpath_raw.split(os.pathsep) if pythonpath_raw else []
    if (
        not pythonpath_entries
        or not all(item.startswith("/") for item in pythonpath_entries)
        or os.path.realpath(pythonpath_entries[0]) != os.path.realpath(tools)
    ):
        raise CollectionError("SUMO tools must be first in PYTHONPATH")
    environment = dict(os.environ)
    _require_clean_subprocess_environment(environment)
    ldd_tool_evidence = _initial_ldd_tool_evidence()

    path_specs = {item["path_id"]: item for item in lock["path_records"]}
    artifact_specs = {
        item["artifact_id"]: item for item in lock["artifact_records"]
    }
    tree_specs = {
        item["tree_summary_id"]: item
        for item in lock["tree_summary_records"]
    }
    component_paths = {
        "SUMO": arguments.sumo,
        "NETCONVERT": arguments.netconvert,
        "DUAROUTER": arguments.duarouter,
        "PYTHON": arguments.python,
    }
    artifact_records = []
    for component_id, role_key in _COMPONENT_ROLE_KEYS:
        path_id = role[role_key]
        path_spec = path_specs[path_id]
        artifact_spec = artifact_specs[path_spec["target_id"]]
        artifact_records.append(
            _artifact_record(
                component_id=component_id,
                path_id=path_id,
                contract_logical_path=path_spec["logical_path"],
                path=component_paths[component_id],
                expected_sha256=artifact_spec["sha256"],
                environment=environment,
                ldd_tool_evidence=ldd_tool_evidence,
            )
        )

    if os.path.realpath(sys.executable) != artifact_records[3]["realpath"]:
        raise CollectionError(
            "collector must run under the frozen role Python"
        )
    process_size, process_digest = _sha_file(
        artifact_records[3]["realpath"]
    )

    tree_paths = {
        "TRACI_PYTHON_SOURCE": traci_tree,
        "SUMOLIB_PYTHON_SOURCE": sumolib_tree,
        "SUMO_XML_SCHEMA": xsd_tree,
        "SUMO_TYPEMAP": typemap_tree,
    }
    tree_records = []
    for tree_kind, role_key, suffix in _TREE_ROLE_KEYS:
        path_id = role[role_key]
        path_spec = path_specs[path_id]
        expected = tree_specs[path_spec["target_id"]]
        tree_records.append(
            _tree_summary(
                path=tree_paths[tree_kind],
                suffix=suffix,
                expected=expected,
                path_id=path_id,
                contract_logical_path=path_spec["logical_path"],
            )
        )
    tree_by_kind = {
        item["tree_kind"]: item for item in tree_records
    }

    (
        import_return_code,
        import_stdout_sha256,
        import_stderr_sha256,
        observed_imports,
    ) = _import_origins(arguments.python, environment=environment)
    import_records = []
    for module, tree_kind in (
        ("traci", "TRACI_PYTHON_SOURCE"),
        ("sumolib", "SUMOLIB_PYTHON_SOURCE"),
    ):
        observed = observed_imports[module]
        logical = _absolute_logical(
            observed["logical"], f"{module} origin"
        )
        if os.path.islink(logical):
            raise CollectionError(f"{module} origin is a file symlink")
        try:
            origin_mode = os.lstat(logical).st_mode
        except OSError as error:
            raise CollectionError(f"{module} origin cannot be read") from error
        if not stat.S_ISREG(origin_mode):
            raise CollectionError(f"{module} origin is not a regular file")
        real = os.path.realpath(logical)
        if real != observed["real"]:
            raise CollectionError(f"{module} origin realpath changed")
        tree = tree_by_kind[tree_kind]
        prefix = tree["realpath"].rstrip("/") + "/"
        if not real.startswith(prefix):
            raise CollectionError(f"{module} imported outside frozen tree")
        relative = _safe_relative(real[len(prefix) :])
        size, digest = _sha_file(real)
        import_records.append(
            {
                "module": module,
                "origin_byte_count": size,
                "origin_logical_path": logical,
                "origin_realpath": real,
                "origin_sha256": digest,
                "relative_path": relative,
                "tree_summary_id": tree["tree_summary_id"],
            }
        )

    probe = _schema_probe(
        enabled=arguments.schema_probe,
        netconvert=arguments.netconvert,
        netconvert_path_id=role["netconvert_path_id"],
        environment=environment,
        output_parent=arguments.output.parent,
    )
    _reverify_artifact_closures(artifact_records)
    _reverify_tree_evidence(tree_records)
    _reverify_import_evidence(import_records, tree_records)
    _observe_ldd_tool_identity(ldd_tool_evidence, final=True)
    gate4_status = "PASS" if probe["status"] == "PASS" else "NOT_RUN"
    gate_statuses = ("PASS", "PASS", "PASS", gate4_status)
    gate_results = [
        {
            "gate_id": gate_id,
            "purpose": purpose,
            "status": status,
        }
        for (gate_id, purpose), status in zip(
            _GATE_PURPOSES, gate_statuses, strict=True
        )
    ]
    return {
        "artifact_evidence": artifact_records,
        "capture_id": arguments.capture_id,
        "capture_process": {
            "executable_byte_count": process_size,
            "executable_logical_path": _absolute_logical(
                sys.executable, "collector Python"
            ),
            "executable_realpath": os.path.realpath(sys.executable),
            "executable_sha256": process_digest,
            "pid": os.getpid(),
            "ppid": os.getppid(),
            "process_start_ticks": _process_start_ticks(),
        },
        "capture_sequence": arguments.capture_sequence,
        "captured_at_utc": datetime.now(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z"),
        "domain_scope": DOMAIN_SCOPE,
        "durability": {
            "method": "WRITE_FSYNC_CLOSE_REOPEN_BYTE_COMPARE",
            "status": "PASS",
        },
        "environment": {
            "ld_library_path_raw": environment.get(
                "LD_LIBRARY_PATH", ""
            ),
            "ld_preload_raw": environment.get("LD_PRELOAD", ""),
            "path_raw": environment["PATH"],
            "pythonpath_entries": pythonpath_entries,
            "pythonpath_raw": pythonpath_raw,
            "sumo_home_logical_path": sumo_home,
            "sumo_home_raw": sumo_home_raw,
            "sumo_home_realpath": os.path.realpath(sumo_home),
            "tools_prepend_realpath": os.path.realpath(tools),
        },
        "evidence_status": "SERVER_CAPTURE",
        "gate_results": gate_results,
        "host_id": role["host_id"],
        "import_evidence": import_records,
        "import_probe": {
            "argv_flags": ["-B", "-S"],
            "python_path_id": role["python_path_id"],
            "return_code": import_return_code,
            "status": "PASS",
            "stderr_sha256": import_stderr_sha256,
            "stdout_sha256": import_stdout_sha256,
        },
        "platform": {
            "kernel_family": platform.system(),
            "kernel_release": platform.release(),
            "machine_architecture": platform.machine(),
            "python_semver": platform.python_version(),
            "python_version_first_line": (
                f"Python {platform.python_version()}"
            ),
        },
        "role_class": role["role_class"],
        "role_id": role["role_id"],
        "run_id": arguments.run_id,
        "runtime_lock": {
            "artifact_byte_count": LOCK_BYTE_COUNT,
            "artifact_sha256": LOCK_ARTIFACT_SHA256,
            "payload_sha256": LOCK_PAYLOAD_SHA256,
        },
        "schema_probe": probe,
        "schema_version": SCHEMA_VERSION,
        "traffic_safety": {
            "netconvert_schema_probe_only": probe["status"] == "PASS",
            "simulation_step_called": False,
            "sumo_traffic_process_started": False,
            "traci_imported_in_collector_process": False,
        },
        "tool_evidence": [ldd_tool_evidence],
        "tree_evidence": tree_records,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Collect a durable, server-only SUMO runtime attestation "
            "without advancing road-traffic simulation time."
        )
    )
    parser.add_argument("--runtime-lock", required=True, type=Path)
    parser.add_argument("--role-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--capture-id", required=True)
    parser.add_argument("--capture-sequence", required=True, type=int)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--sumo-home", required=True)
    parser.add_argument("--sumo", required=True)
    parser.add_argument("--netconvert", required=True)
    parser.add_argument("--duarouter", required=True)
    parser.add_argument("--python", required=True)
    parser.add_argument(
        "--schema-probe",
        action="store_true",
        help=(
            "Run only frozen toy netconvert compilation with "
            "--xml-validation local; no SUMO traffic process is started."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if platform.system() != "Linux":
            raise CollectionError("collector execution is Linux-server-only")
        arguments.output = Path(os.path.abspath(arguments.output))
        _, lock = _load_lock(arguments.runtime_lock)
        receipt = _build_receipt(arguments, lock)
        raw = _canonical_bytes(receipt)
        _write_durable_exclusive(arguments.output, raw)
    except (CollectionError, OSError, ValueError) as error:
        print(f"runtime attestation collection failed: {error}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "capture_id": arguments.capture_id,
                "receipt_byte_count": len(raw),
                "receipt_sha256": hashlib.sha256(raw).hexdigest(),
                "status": "CAPTURED",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
