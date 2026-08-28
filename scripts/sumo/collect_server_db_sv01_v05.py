#!/usr/bin/env python3
"""Collect the server-only, zero-step DB-SV01 SUMO observations.

The collector is deliberately self-contained and Linux-only.  It verifies a
closed fixture archive and the frozen server-runtime receipt, compiles the road
network with the attested ``netconvert``, then starts one fresh SUMO/TraCI
session for each of the twelve frozen demand bundles.  It never calls
``simulationStep`` (or any equivalent move command).  The resulting receipt is
an observation, not an execution capability; an independent verifier must
derive the DB-SV01 verdict from its bytes.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import io
import json
import math
import os
import re
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import unicodedata
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterable, Mapping, Sequence


SCHEMA_VERSION = "T2-DB-SV01-SERVER-OBSERVATION-v0.3.0"
FIXTURE_SCHEMA_VERSION = "T2-DB-SV01-FIXTURE-v0.2.0"
GATE_ID = "DB-SV01"
EVIDENCE_STATUS = "SERVER_ZERO_STEP_CAPTURE"
MAX_ARCHIVE_BYTES = 32_000_000
MAX_MEMBER_BYTES = 2_000_000
MAX_RECEIPT_BYTES = 8_000_000
MAX_LOG_BYTES = 256_000
MAX_TRACE_BYTES = 512_000
MAX_TRACE_SEQUENCE_ITEMS = 2_500
MAX_TRACE_STRING_BYTES = 4_096
MAX_TRACE_VALUE_DEPTH = 4
MAX_CASES = 12
MAX_FAILURE_RETAINED_BYTES = 3_000_000
MAX_FAILURE_FILES = MAX_CASES * 7 + 3
MAX_FILE_BYTES = 1 << 34
MAX_TREE_FILES = 4096
MAX_TREE_TOTAL_BYTES = 1 << 40
CONNECT_DIAGNOSTIC_SCHEMA_VERSION = "T2-TRACI-CONNECT-DIAGNOSTICS-v0.1.0"
COMBINED_STDOUT_SCHEMA_VERSION = "T2-SUMO-AND-TRACI-STDOUT-EVIDENCE-v0.1.0"
FAILURE_SCHEMA_VERSION = "T2-DB-SV01-FAILURE-EVIDENCE-v0.2.0"
PROCESS_START_SCHEMA_VERSION = "T2-DB-SV01-PROCESS-START-v0.1.0"
PROCESS_END_SCHEMA_VERSION = "T2-DB-SV01-PROCESS-END-v0.1.0"
GETTER_TRACE_SCHEMA_VERSION = "T2-DB-SV01-GETTER-TRACE-RECORD-v0.1.0"
GETTER_TRACE_CONTEXT_SCHEMA_VERSION = "T2-DB-SV01-GETTER-TRACE-CONTEXT-v0.1.0"
_TREE_SPECS = (
    ("TRACI_PYTHON_SOURCE", ".py", "traci"),
    ("SUMOLIB_PYTHON_SOURCE", ".py", "sumolib"),
    ("SUMO_XML_SCHEMA", ".xsd", None),
    ("SUMO_TYPEMAP", ".xml", None),
)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}\Z", re.ASCII)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)
_CASE_ID = re.compile(r"(?:NOMINAL|HIGH)-[0-9]{8}\Z", re.ASCII)
_SAFE_MEMBER = re.compile(
    r"(?:fixture_manifest\.json|runtime_deployment_manifest\.json|runtime_receipt\.json|"
    r"original_two_corridor\.(?:nod|edg|con|tll)\.xml|"
    r"route_cases/(?:NOMINAL|HIGH)-[0-9]{8}\.rou\.xml)\Z",
    re.ASCII,
)
_ROUTE_IDS = (
    "LL_DIRECT",
    "LL_VIA_UPPER",
    "LU_VIA_X1",
    "LU_VIA_X2",
    "UL_VIA_X1",
    "UL_VIA_X2",
    "UU_DIRECT",
    "UU_VIA_LOWER",
)
_VTYPE_FLOAT_GETTERS = (
    ("length", "length", "getLength"),
    ("minGap", "minGap", "getMinGap"),
    ("maxSpeed", "maxSpeed", "getMaxSpeed"),
    ("accel", "accel", "getAccel"),
    ("decel", "decel", "getDecel"),
    ("emergencyDecel", "emergencyDecel", "getEmergencyDecel"),
    ("tau", "tau", "getTau"),
    ("sigma", "sigma", "getImperfection"),
    ("speedFactor", "speedFactor", "getSpeedFactor"),
    ("speedDev", "speedDev", "getSpeedDeviation"),
)
_NET_INPUTS = (
    "original_two_corridor.nod.xml",
    "original_two_corridor.edg.xml",
    "original_two_corridor.con.xml",
    "original_two_corridor.tll.xml",
)
_NON_OBSERVABLE = (
    "vType.carFollowModel",
    "vType.numeric_XML_lexemes",
    "vehicle.type",
    "vehicle.route",
    "vehicle.depart",
    "vehicle.departLane",
    "vehicle.departPos",
    "vehicle.departSpeed",
    "vehicle.arrivalLane",
    "vehicle.arrivalPos",
    "vehicle.arrivalSpeed",
)


class CollectionError(RuntimeError):
    """A fail-closed fixture, runtime, or observation failure."""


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


def _strict_sha(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        raise CollectionError(f"{name} must be lowercase SHA-256 hexadecimal")
    return value


def _strict_commit(value: object, *, name: str = "source_commit") -> str:
    if type(value) is not str or _COMMIT.fullmatch(value) is None:
        raise CollectionError(f"{name} must be a full lowercase Git commit")
    return value


def _strict_identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise CollectionError(f"{name} is not a strict identifier")
    return value


def _strict_int(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise CollectionError(f"{name} must be an exact integer >= {minimum}")
    return value


def _strict_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise CollectionError(f"{name} must be an exact boolean")
    return value


def _strict_object(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise CollectionError(f"{name} must be an object")
    if any(type(key) is not str for key in value):
        raise CollectionError(f"{name} keys must be exact strings")
    return value


def _strict_list(value: object, *, name: str) -> list[Any]:
    if type(value) is not list:
        raise CollectionError(f"{name} must be an array")
    return value


def _exact_keys(value: object, expected: Iterable[str], *, name: str) -> dict[str, Any]:
    result = _strict_object(value, name=name)
    keys = set(expected)
    if set(result) != keys:
        raise CollectionError(f"{name} has extra or missing keys")
    return result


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


def _read_regular(path: Path, *, name: str, maximum: int) -> bytes:
    try:
        before = path.lstat()
    except OSError as error:
        raise CollectionError(f"cannot stat {name}") from error
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise CollectionError(f"{name} must be a non-symlink regular file")
    if before.st_size < 1 or before.st_size > maximum:
        raise CollectionError(f"{name} violates its byte bound")
    try:
        with path.open("rb", buffering=0) as stream:
            opened = os.fstat(stream.fileno())
            if not stat.S_ISREG(opened.st_mode):
                raise CollectionError(f"opened {name} is not a regular file")
            raw = stream.read(maximum + 1)
            after_open = os.fstat(stream.fileno())
    except OSError as error:
        raise CollectionError(f"cannot read {name}") from error
    try:
        after = path.lstat()
    except OSError as error:
        raise CollectionError(f"cannot restat {name}") from error
    identity = lambda row: (row.st_dev, row.st_ino, row.st_size, row.st_mtime_ns)
    if (
        len(raw) > maximum
        or identity(before) != identity(opened)
        or identity(opened) != identity(after_open)
        or identity(after_open) != identity(after)
    ):
        raise CollectionError(f"{name} changed during its bounded read")
    return raw


def _strict_json(raw: bytes, *, name: str) -> dict[str, Any]:
    if not raw.endswith(b"\n") or raw.startswith(b"\xef\xbb\xbf"):
        raise CollectionError(f"{name} must be UTF-8 JSON with one terminal LF")

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise CollectionError(f"{name} has a duplicate JSON key")
            result[key] = value
        return result

    def reject_constant(token: str) -> None:
        raise CollectionError(f"{name} contains non-finite JSON number {token}")

    try:
        value = json.loads(
            raw,
            object_pairs_hook=unique,
            parse_constant=reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CollectionError(f"{name} is not strict JSON") from error
    result = _strict_object(value, name=name)
    if _canonical_json(result) != raw:
        raise CollectionError(f"{name} is not canonical JSON")
    return result


def _safe_extract(archive_path: Path, target: Path) -> tuple[str, ...]:
    raw = _read_regular(archive_path, name="fixture archive", maximum=MAX_ARCHIVE_BYTES)
    try:
        archive = tarfile.open(fileobj=io.BytesIO(raw), mode="r:")
    except (tarfile.TarError, OSError) as error:
        raise CollectionError("fixture archive is not an uncompressed POSIX tar") from error
    names: list[str] = []
    total = 0
    try:
        members = archive.getmembers()
        _validate_tar_tail(raw, members)
        if archive.pax_headers != {}:
            raise CollectionError("fixture archive has global extension metadata")
        for member in members:
            name = member.name
            if (
                type(name) is not str
                or _SAFE_MEMBER.fullmatch(name) is None
                or name in names
                or not member.isfile()
                or member.type != tarfile.REGTYPE
                or member.issym()
                or member.islnk()
                or member.size < 1
                or member.size > MAX_MEMBER_BYTES
                or member.mode != 0o644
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
                raise CollectionError("fixture archive member metadata differs")
            total += member.size
            if total > MAX_ARCHIVE_BYTES:
                raise CollectionError("fixture archive extracted size is excessive")
            destination = target.joinpath(*name.split("/"))
            resolved_parent = destination.parent.resolve()
            if target.resolve() not in (resolved_parent, *resolved_parent.parents):
                raise CollectionError("fixture member escapes the extraction root")
            destination.parent.mkdir(parents=True, exist_ok=True)
            source = archive.extractfile(member)
            if source is None:
                raise CollectionError("fixture member has no file stream")
            payload = source.read(MAX_MEMBER_BYTES + 1)
            if len(payload) != member.size:
                raise CollectionError("fixture member size changed during extraction")
            with destination.open("xb", buffering=0) as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            names.append(name)
    finally:
        archive.close()
    return tuple(sorted(names))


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


def _validate_runtime_receipt(
    raw: bytes,
    *,
    expected_sha256: str,
    role_id: str,
    deployment_manifest: Mapping[str, Any],
) -> dict[str, Any]:
    if _sha256(raw) != expected_sha256:
        raise CollectionError("runtime receipt SHA-256 differs")
    value = _strict_json(raw, name="runtime receipt")
    if (
        value.get("evidence_status") != "SERVER_CAPTURE"
        or value.get("role_id") != role_id
        or value.get("run_id") != deployment_manifest.get("run_id")
    ):
        raise CollectionError("runtime receipt identity/status differs")
    capture_sequence = value.get("capture_sequence")
    _strict_int(capture_sequence, name="runtime capture_sequence", minimum=1)
    _exact_keys(
        value.get("runtime_lock"),
        ("artifact_byte_count", "artifact_sha256", "payload_sha256"),
        name="runtime_lock",
    )
    gate_results = _strict_list(value.get("gate_results"), name="runtime gate_results")
    expected_gates = [f"T2-RUNTIME-SV{index:02d}" for index in range(1, 5)]
    if [row.get("gate_id") for row in gate_results if type(row) is dict] != expected_gates:
        raise CollectionError("runtime SV01-SV04 universe/order differs")
    if any(row.get("status") != "PASS" for row in gate_results):
        raise CollectionError("runtime receipt has a non-passing gate")
    safety = _strict_object(value.get("traffic_safety"), name="runtime traffic_safety")
    for key in (
        "netconvert_schema_probe_only",
        "simulation_step_called",
        "sumo_traffic_process_started",
        "traci_imported_in_collector_process",
    ):
        _strict_bool(safety.get(key), name=f"runtime traffic_safety.{key}")
    if (
        safety["netconvert_schema_probe_only"] is not True
        or safety["simulation_step_called"] is not False
        or safety["sumo_traffic_process_started"] is not False
        or safety["traci_imported_in_collector_process"] is not False
    ):
        raise CollectionError("runtime receipt traffic-safety state differs")
    return value


def _validate_runtime_deployment_manifest(
    raw: bytes,
    *,
    source_commit: str,
) -> dict[str, Any]:
    value = _strict_json(raw, name="runtime deployment manifest")
    if value.get("schema_version") != "T2-SUMO-RUNTIME-DEPLOYMENT-MANIFEST-v0.1.0":
        raise CollectionError("runtime deployment manifest schema differs")
    if value.get("git_commit") != source_commit:
        raise CollectionError("runtime deployment manifest source commit differs")
    _strict_identifier(value.get("run_id"), name="runtime attestation run_id")
    bundle = _strict_object(value.get("bundle"), name="runtime deployment bundle")
    _strict_int(bundle.get("byte_count"), name="runtime bundle byte_count", minimum=1)
    _strict_sha(bundle.get("sha256"), name="runtime bundle SHA")
    if bundle.get("relative_path") != "source.tar":
        raise CollectionError("runtime deployment bundle name differs")
    return value


def _component(runtime: Mapping[str, Any], component_id: str) -> dict[str, Any]:
    evidence = _strict_list(runtime.get("artifact_evidence"), name="artifact_evidence")
    matches = [
        row
        for row in evidence
        if type(row) is dict and row.get("component_id") == component_id
    ]
    if len(matches) != 1:
        raise CollectionError(f"runtime receipt lacks unique {component_id} evidence")
    return matches[0]


def _verify_executable(
    supplied: Path,
    runtime: Mapping[str, Any],
    component_id: str,
) -> dict[str, Any]:
    row = _component(runtime, component_id)
    real = supplied.resolve(strict=True)
    if not real.is_file() or supplied.is_symlink():
        raise CollectionError(f"{component_id} path must resolve to a regular file")
    raw = _read_regular(real, name=component_id, maximum=64_000_000)
    if (
        str(real) != row.get("realpath")
        or len(raw) != row.get("final_byte_count")
        or _sha256(raw) != row.get("final_sha256")
    ):
        raise CollectionError(f"{component_id} bytes differ from runtime receipt")
    return {
        "byte_count": len(raw),
        "realpath": str(real),
        "sha256": _sha256(raw),
        "version_first_line": row.get("version_first_line"),
    }


def _collector_source_identity(expected_sha256: str) -> dict[str, Any]:
    source_path = Path(__file__)
    if source_path.is_symlink():
        raise CollectionError("collector source path must not be a symlink")
    realpath = source_path.resolve(strict=True)
    raw = _read_regular(
        realpath,
        name="DB-SV01 collector source",
        maximum=1_000_000,
    )
    if _sha256(raw) != expected_sha256:
        raise CollectionError("collector source differs from the controlled commit bytes")
    return {"byte_count": len(raw), "sha256": expected_sha256}


def _validate_fixture(
    root: Path,
    *,
    expected_source_commit: str,
    expected_runtime_receipt_sha256: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    manifest_raw = _read_regular(
        root / "fixture_manifest.json",
        name="fixture manifest",
        maximum=MAX_MEMBER_BYTES,
    )
    manifest = _strict_json(manifest_raw, name="fixture manifest")
    expected_keys = {
        "authority_projection_sha256",
        "cases",
        "contract_artifact_sha256",
        "files",
        "fixture_payload_sha256",
        "runtime_deployment_manifest_sha256",
        "runtime_receipt_sha256",
        "schema_version",
        "source_commit",
        "structural_contract_artifact_sha256",
    }
    if set(manifest) != expected_keys or manifest.get("schema_version") != FIXTURE_SCHEMA_VERSION:
        raise CollectionError("fixture manifest schema/keys differ")
    payload = dict(manifest)
    embedded = _strict_sha(payload.pop("fixture_payload_sha256"), name="fixture payload SHA")
    if _sha256(_canonical_json(payload)) != embedded:
        raise CollectionError("fixture manifest self-hash differs")
    if _strict_commit(manifest["source_commit"]) != expected_source_commit:
        raise CollectionError("fixture source commit differs")
    if (
        _strict_sha(manifest["runtime_receipt_sha256"], name="runtime receipt SHA")
        != expected_runtime_receipt_sha256
    ):
        raise CollectionError("fixture runtime receipt binding differs")
    _strict_sha(
        manifest["runtime_deployment_manifest_sha256"],
        name="runtime deployment manifest SHA",
    )
    _strict_sha(manifest["contract_artifact_sha256"], name="contract artifact SHA")
    _strict_sha(
        manifest["authority_projection_sha256"],
        name="authority projection SHA",
    )
    _strict_sha(
        manifest["structural_contract_artifact_sha256"],
        name="structural contract artifact SHA",
    )
    files = _strict_list(manifest["files"], name="fixture files")
    file_names: list[str] = []
    for index, value in enumerate(files):
        row = _exact_keys(
            value,
            ("byte_count", "relative_path", "sha256"),
            name=f"fixture file {index}",
        )
        name = row["relative_path"]
        if type(name) is not str or _SAFE_MEMBER.fullmatch(name) is None:
            raise CollectionError("fixture manifest has an unsafe relative path")
        if name == "fixture_manifest.json" or name in file_names:
            raise CollectionError("fixture file list is duplicated or recursive")
        raw = _read_regular(root.joinpath(*name.split("/")), name=name, maximum=MAX_MEMBER_BYTES)
        if (
            _strict_int(row["byte_count"], name=f"{name} byte_count", minimum=1) != len(raw)
            or _strict_sha(row["sha256"], name=f"{name} SHA") != _sha256(raw)
        ):
            raise CollectionError(f"fixture file binding differs for {name}")
        file_names.append(name)
    cases = _strict_list(manifest["cases"], name="fixture cases")
    if len(cases) != MAX_CASES:
        raise CollectionError("DB-SV01 requires exactly twelve cases")
    expected_case_ids = [
        "NOMINAL-26082701",
        "NOMINAL-26082702",
        *(f"NOMINAL-{seed}" for seed in range(26082811, 26082816)),
        *(f"HIGH-{seed}" for seed in range(26082811, 26082816)),
    ]
    if [row.get("case_id") for row in cases if type(row) is dict] != expected_case_ids:
        raise CollectionError("DB-SV01 case identity/order differs")
    expected_files = [
        *_NET_INPUTS,
        "runtime_deployment_manifest.json",
        "runtime_receipt.json",
    ] + [
        f"route_cases/{case_id}.rou.xml" for case_id in expected_case_ids
    ]
    if file_names != expected_files:
        raise CollectionError("fixture file order/universe differs")
    return manifest, {row["case_id"]: row for row in cases}


def _write_log_exclusive(path: Path, raw: bytes) -> None:
    """Durably retain a bounded process stream, including an empty stream."""

    if len(raw) > MAX_MEMBER_BYTES:
        raise CollectionError("process stream exceeds its retention bound")
    try:
        with path.open("xb", buffering=0) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as error:
        raise CollectionError("cannot durably retain a process stream") from error
    retained = _read_regular_allow_empty(
        path,
        name="retained process stream",
        maximum=MAX_MEMBER_BYTES,
    )
    if retained != raw:
        raise CollectionError("retained process stream bytes differ")


def _compile_network(
    root: Path,
    work: Path,
    *,
    netconvert: Path,
    timeout_seconds: int,
) -> tuple[Path, dict[str, Any]]:
    output = work / "original_two_corridor.net.xml"
    command = [
        str(netconvert),
        "--node-files",
        str(root / _NET_INPUTS[0]),
        "--edge-files",
        str(root / _NET_INPUTS[1]),
        "--connection-files",
        str(root / _NET_INPUTS[2]),
        "--tllogic-files",
        str(root / _NET_INPUTS[3]),
        "--output-file",
        str(output),
        "--no-turnarounds",
        "true",
        "--offset.disable-normalization",
        "true",
        "--xml-validation",
        "local",
    ]
    try:
        result = subprocess.run(
            command,
            check=False,
            cwd=work,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as error:
        timeout_stdout = b"" if error.stdout is None else error.stdout
        timeout_stderr = b"" if error.stderr is None else error.stderr
        if type(timeout_stdout) is not bytes or type(timeout_stderr) is not bytes:
            raise CollectionError("netconvert timeout streams have invalid types") from error
        _write_log_exclusive(work / "netconvert.stdout.bin", timeout_stdout)
        _write_log_exclusive(work / "netconvert.stderr.bin", timeout_stderr)
        raise CollectionError("netconvert execution timed out") from error
    except (OSError, subprocess.SubprocessError) as error:
        raise CollectionError("netconvert execution failed") from error
    stdout = bytes(result.stdout)
    stderr = bytes(result.stderr)
    _write_log_exclusive(work / "netconvert.stdout.bin", stdout)
    _write_log_exclusive(work / "netconvert.stderr.bin", stderr)
    if type(result.returncode) is not int or result.returncode != 0:
        raise CollectionError("netconvert returned nonzero")
    if stdout != b"Success.\n" or stderr != b"":
        raise CollectionError("netconvert output differs from the frozen successful grammar")
    network = _read_regular(output, name="compiled network", maximum=8_000_000)
    try:
        network_text = network.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise CollectionError("compiled network is not strict UTF-8") from error
    return output, {
        "arguments": command[1:],
        "compiled_network_byte_count": len(network),
        "compiled_network_sha256": _sha256(network),
        "compiled_network_utf8": network_text,
        "return_code": result.returncode,
        "stderr_sha256": _sha256(stderr),
        "stdout_sha256": _sha256(stdout),
        "xml_validation": "local",
    }


def _free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as stream:
        stream.bind(("127.0.0.1", 0))
        port = stream.getsockname()[1]
    if type(port) is not int or not 1024 <= port <= 65535:
        raise CollectionError("cannot allocate a valid loopback port")
    return port


def _process_start_ticks(pid: int) -> int:
    """Read the owned Linux process start time used to disambiguate PID reuse."""

    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="strict")
        fields = text[text.rfind(")") + 2 :].split()
        value = int(fields[19])
    except (OSError, ValueError, IndexError) as error:
        raise CollectionError("cannot bind the SUMO process start ticks") from error
    if value <= 0:
        raise CollectionError("SUMO process start ticks are invalid")
    return value


def _text_observation(raw: bytes, *, name: str, maximum: int) -> dict[str, Any]:
    if len(raw) > maximum:
        raise CollectionError(f"{name} exceeds its retained byte limit")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise CollectionError(f"{name} is not strict UTF-8") from error
    return {
        "byte_count": len(raw),
        "sha256": _sha256(raw),
        "text": text,
    }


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


def _failed_process_log_observations(work: Path, case_id: str) -> dict[str, Any]:
    """Retain process logs after an exceptional session exit.

    Successful session rows use strict UTF-8 text observations. This fallback
    is binary-safe so a non-UTF-8 fatal diagnostic is not lost when the session
    cannot reach its normal structured-return path.
    """

    records: dict[str, Any] = {}
    retention_failures: dict[str, Any] = {}
    paths = {
        "process_end": (work / f"{case_id}.process-end.json", MAX_LOG_BYTES),
        "process_start": (work / f"{case_id}.process-start.json", MAX_LOG_BYTES),
        "stderr": (work / f"{case_id}.sumo.stderr", MAX_LOG_BYTES),
        "stdout": (work / f"{case_id}.sumo.stdout", MAX_LOG_BYTES),
        "traci_connect": (work / f"{case_id}.traci-connect.json", MAX_LOG_BYTES),
        "traci_getter_trace": (
            work / f"{case_id}.traci-getters.jsonl",
            MAX_TRACE_BYTES,
        ),
        "traci_bound_domain_native_trace": (
            work / f"{case_id}.traci.py",
            MAX_TRACE_BYTES,
        ),
    }
    for stream_name, (path, maximum) in paths.items():
        if not path.exists() and not path.is_symlink():
            continue
        try:
            raw = _read_regular_allow_empty(
                path,
                name=f"failed SUMO {stream_name}",
                maximum=maximum,
            )
        except CollectionError as error:
            retention_failures[stream_name] = {
                "failure_message": str(error)[:512],
                "failure_type": type(error).__name__,
            }
            continue
        records[stream_name] = {
            "base64": base64.b64encode(raw).decode("ascii"),
            "byte_count": len(raw),
            "sha256": _sha256(raw),
        }
    return {
        "records": records,
        "retention_failures": retention_failures,
    }


def _session_native_trace_text(session: Mapping[str, Any]) -> str | None:
    direct = session.get("traci_bound_domain_native_trace")
    if type(direct) is dict and type(direct.get("text")) is str:
        return direct["text"]
    retained = session.get("retained_process_logs")
    if type(retained) is not dict or type(retained.get("records")) is not dict:
        return None
    observation = retained["records"].get("traci_bound_domain_native_trace")
    if type(observation) is not dict or type(observation.get("base64")) is not str:
        return None
    try:
        raw = base64.b64decode(observation["base64"].encode("ascii"), validate=True)
        return raw.decode("utf-8", errors="strict")
    except (UnicodeDecodeError, UnicodeEncodeError, ValueError):
        return None


def _ordered_string_list(value: object, *, name: str) -> list[str]:
    if not isinstance(value, (list, tuple)):
        raise CollectionError(f"{name} must be a TraCI string list")
    result = list(value)
    if any(type(item) is not str for item in result) or len(set(result)) != len(result):
        raise CollectionError(f"{name} contains invalid/duplicate IDs")
    return result


def _case_expectation(value: object) -> dict[str, Any]:
    row = _exact_keys(
        value,
        (
            "case_id",
            "demand_route_bundle_sha256",
            "profile_id",
            "route_records",
            "route_xml_byte_count",
            "route_xml_relative_path",
            "route_xml_sha256",
            "seed",
            "vehicle_ids",
            "vehicle_type",
        ),
        name="case expectation",
    )
    case_id = row["case_id"]
    if type(case_id) is not str or _CASE_ID.fullmatch(case_id) is None:
        raise CollectionError("case_id is invalid")
    profile = row["profile_id"]
    if profile not in ("NOMINAL", "HIGH"):
        raise CollectionError("profile_id is invalid")
    seed = _strict_int(row["seed"], name="seed", minimum=1)
    if case_id != f"{profile}-{seed}":
        raise CollectionError("case identity fields disagree")
    _strict_sha(row["demand_route_bundle_sha256"], name="bundle SHA")
    _strict_sha(row["route_xml_sha256"], name="route XML SHA")
    _strict_int(row["route_xml_byte_count"], name="route XML byte_count", minimum=1)
    route_path = row["route_xml_relative_path"]
    if route_path != f"route_cases/{case_id}.rou.xml":
        raise CollectionError("route XML path differs from case identity")
    routes = _strict_list(row["route_records"], name="route records")
    if len(routes) != len(_ROUTE_IDS):
        raise CollectionError("exactly eight frozen routes are required")
    route_ids: list[str] = []
    for route in routes:
        route_row = _exact_keys(route, ("edge_ids", "route_id"), name="route record")
        route_id = route_row["route_id"]
        if type(route_id) is not str:
            raise CollectionError("route ID must be a string")
        edges = _strict_list(route_row["edge_ids"], name="route edges")
        if not edges or any(type(edge) is not str for edge in edges):
            raise CollectionError("route edges must be nonempty strings")
        route_ids.append(route_id)
    if tuple(route_ids) != _ROUTE_IDS:
        raise CollectionError("frozen route IDs/order differ")
    vehicle_ids = _strict_list(row["vehicle_ids"], name="vehicle IDs")
    expected_count = 1_500 if profile == "NOMINAL" else 2_000
    if (
        len(vehicle_ids) != expected_count
        or any(type(item) is not str for item in vehicle_ids)
        or len(set(vehicle_ids)) != expected_count
    ):
        raise CollectionError("vehicle ID universe/count differs")
    vtype = _exact_keys(
        row["vehicle_type"],
        (
            "accel",
            "carFollowModel",
            "decel",
            "emergencyDecel",
            "length",
            "maxSpeed",
            "minGap",
            "sigma",
            "speedDev",
            "speedFactor",
            "tau",
            "type_id",
            "vClass",
        ),
        name="vehicle type expectation",
    )
    for key, item in vtype.items():
        if type(item) is not str or not item:
            raise CollectionError(f"vehicle type {key} must be a nonempty string")
    return row


def _expected_getter_calls(
    expected: Mapping[str, Any],
) -> tuple[tuple[str, tuple[object, ...]], ...]:
    type_id = expected["vehicle_type"]["type_id"]
    calls: list[tuple[str, tuple[object, ...]]] = [
        ("connection.getVersion", ()),
        ("simulation.getTime", ()),
        ("route.getIDList", ()),
    ]
    calls.extend(("route.getEdges", (route_id,)) for route_id in _ROUTE_IDS)
    calls.append(("vehicletype.getIDList", ()))
    calls.extend(
        (f"vehicletype.{method_name}", (type_id,))
        for _field, _source, method_name in _VTYPE_FLOAT_GETTERS
    )
    calls.extend(
        (
            ("vehicletype.getVehicleClass", (type_id,)),
            ("vehicle.getLoadedIDList", ()),
            ("vehicle.getIDList", ()),
            ("simulation.getDepartedIDList", ()),
            ("simulation.getTime", ()),
        )
    )
    return tuple(calls)


def _trace_value(value: object, *, depth: int = 0) -> dict[str, Any]:
    if depth > MAX_TRACE_VALUE_DEPTH:
        raise CollectionError("TraCI getter trace value exceeds its depth bound")
    if value is None:
        return {"kind": "null", "value": None}
    if type(value) is bool:
        return {"kind": "boolean", "value": value}
    if type(value) is int:
        if not -(1 << 63) <= value < (1 << 63):
            raise CollectionError("TraCI getter trace integer exceeds its bound")
        return {"kind": "integer", "value": value}
    if type(value) is float:
        if not math.isfinite(value):
            raise CollectionError("TraCI getter trace contains a non-finite float")
        return {"kind": "binary64", "value": value.hex()}
    if type(value) is str:
        if len(value.encode("utf-8", errors="strict")) > MAX_TRACE_STRING_BYTES:
            raise CollectionError("TraCI getter trace string exceeds its byte bound")
        return {"kind": "string", "value": value}
    if isinstance(value, (list, tuple)):
        if len(value) > MAX_TRACE_SEQUENCE_ITEMS:
            raise CollectionError("TraCI getter trace sequence exceeds its item bound")
        return {
            "kind": "sequence",
            "value": [_trace_value(item, depth=depth + 1) for item in value],
        }
    raise CollectionError("TraCI getter trace contains an unsupported value type")


def _getter_trace_context_sha256(
    *,
    case_id: str,
    demand_route_bundle_sha256: str,
    execution_context: Mapping[str, Any],
    expected_calls: tuple[tuple[str, tuple[object, ...]], ...],
    process_id: str,
    route_xml_sha256: str,
) -> str:
    bound_execution_context = _exact_keys(
        execution_context,
        (
            "compiled_network_sha256",
            "role_id",
            "run_id",
            "runtime_receipt_sha256",
            "source_commit",
        ),
        name="TraCI getter trace execution context",
    )
    _strict_sha(
        bound_execution_context["compiled_network_sha256"],
        name="compiled network SHA-256",
    )
    _strict_identifier(bound_execution_context["role_id"], name="role_id")
    _strict_identifier(bound_execution_context["run_id"], name="run_id")
    _strict_sha(
        bound_execution_context["runtime_receipt_sha256"],
        name="runtime receipt SHA-256",
    )
    _strict_commit(bound_execution_context["source_commit"])
    return _sha256(
        _canonical_json(
            {
                "case_id": case_id,
                "demand_route_bundle_sha256": demand_route_bundle_sha256,
                "execution_context": bound_execution_context,
                "getter_allowlist": [
                    {
                        "arguments": [_trace_value(value) for value in arguments],
                        "method": method,
                    }
                    for method, arguments in expected_calls
                ],
                "process_id": process_id,
                "route_xml_sha256": route_xml_sha256,
                "schema_version": GETTER_TRACE_CONTEXT_SCHEMA_VERSION,
            }
        )
    )


def _expected_native_trace(expected: Mapping[str, Any]) -> bytes:
    type_id = expected["vehicle_type"]["type_id"]
    lines = [
        "traci.simulation.getTime()",
        "traci.route.getIDList()",
        *(f"traci.route.getEdges({route_id!r})" for route_id in _ROUTE_IDS),
        "traci.vehicletype.getIDList()",
        *(
            f"traci.vehicletype.{method_name}({type_id!r})"
            for _field, _source, method_name in _VTYPE_FLOAT_GETTERS
        ),
        f"traci.vehicletype.getVehicleClass({type_id!r})",
        "traci.vehicle.getLoadedIDList()",
        "traci.vehicle.getIDList()",
        "traci.simulation.getDepartedIDList()",
        "traci.simulation.getTime()",
        "traci.close()",
    ]
    return ("\n".join(lines) + "\n").encode("utf-8", errors="strict")


def _bounded_error_message(error: BaseException, *, maximum: int = 512) -> str:
    raw = str(error).encode("utf-8", errors="backslashreplace")
    return raw[:maximum].decode("utf-8", errors="ignore")


class _GetterTrace:
    """Durable append-only intent/receipt evidence for an exact getter allowlist."""

    def __init__(
        self,
        path: Path,
        *,
        case_id: str,
        context_sha256: str,
        expected_calls: tuple[tuple[str, tuple[object, ...]], ...],
    ) -> None:
        self._case_id = case_id
        self._context_sha256 = _strict_sha(
            context_sha256,
            name="TraCI getter trace context SHA-256",
        )
        self._expected_calls = expected_calls
        self._stream = path.open("xb", buffering=0)
        if sys.platform == "linux":
            directory_fd: int | None = None
            try:
                directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
                directory_flags |= getattr(os, "O_CLOEXEC", 0)
                directory_fd = os.open(path.parent, directory_flags)
                os.fsync(directory_fd)
            except OSError:
                self._stream.close()
                raise
            finally:
                if directory_fd is not None:
                    os.close(directory_fd)
        self._head_sha256 = self._context_sha256
        self._record_count = 0
        self._completed_calls = 0
        self._byte_count = 0
        self._closed = False
        self._failed = False

    def _append(self, fields: Mapping[str, Any]) -> str:
        if self._closed:
            raise CollectionError("TraCI getter trace is already closed")
        payload = {
            "case_id": self._case_id,
            **fields,
            "context_sha256": self._context_sha256,
            "previous_record_sha256": self._head_sha256,
            "record_index": self._record_count + 1,
            "schema_version": GETTER_TRACE_SCHEMA_VERSION,
        }
        record_sha256 = _sha256(_canonical_json(payload))
        raw = _canonical_json({**payload, "record_sha256": record_sha256})
        if self._byte_count + len(raw) > MAX_TRACE_BYTES:
            raise CollectionError("TraCI getter trace exceeds its retained byte limit")
        written = self._stream.write(raw)
        if written != len(raw):
            raise CollectionError("TraCI getter trace append was incomplete")
        self._stream.flush()
        os.fsync(self._stream.fileno())
        self._byte_count += len(raw)
        self._record_count += 1
        self._head_sha256 = record_sha256
        return record_sha256

    def call(
        self,
        method: str,
        callable_getter: Callable[..., object],
        *arguments: object,
    ) -> object:
        if self._failed:
            raise CollectionError("TraCI getter trace is in a failed terminal state")
        call_index = self._completed_calls + 1
        if call_index > len(self._expected_calls):
            self._failed = True
            raise CollectionError("TraCI getter call exceeds the exact allowlist")
        expected_method, expected_arguments = self._expected_calls[call_index - 1]
        if method != expected_method or arguments != expected_arguments:
            self._failed = True
            raise CollectionError("TraCI getter call differs from the exact allowlist")
        try:
            intent_sha256 = self._append(
                {
                    "arguments": [_trace_value(value) for value in arguments],
                    "call_index": call_index,
                    "method": method,
                    "phase": "INTENT",
                }
            )
        except Exception:
            self._failed = True
            raise
        try:
            result = callable_getter(*arguments)
            encoded_result = _trace_value(result)
        except Exception as error:
            try:
                self._append(
                    {
                        "call_index": call_index,
                        "error_message": _bounded_error_message(error),
                        "error_type": type(error).__name__,
                        "intent_record_sha256": intent_sha256,
                        "method": method,
                        "outcome": "ERROR",
                        "phase": "RECEIPT",
                    }
                )
            except Exception as receipt_error:
                if hasattr(error, "add_note"):
                    error.add_note(
                        "TraCI getter error receipt persistence also failed: "
                        f"{type(receipt_error).__name__}"
                    )
            finally:
                self._failed = True
            raise
        try:
            self._append(
                {
                    "call_index": call_index,
                    "intent_record_sha256": intent_sha256,
                    "method": method,
                    "outcome": "RETURN",
                    "phase": "RECEIPT",
                    "result": encoded_result,
                }
            )
        except Exception:
            self._failed = True
            raise
        self._completed_calls = call_index
        return result

    def assert_complete(self) -> None:
        if (
            self._failed
            or self._completed_calls != len(self._expected_calls)
            or self._record_count != 2 * len(self._expected_calls)
        ):
            raise CollectionError("TraCI getter trace is incomplete")

    @property
    def call_count(self) -> int:
        return self._completed_calls

    @property
    def context_sha256(self) -> str:
        return self._context_sha256

    @property
    def head_sha256(self) -> str:
        return self._head_sha256

    @property
    def record_count(self) -> int:
        return self._record_count

    def close(self) -> None:
        if not self._closed:
            self._stream.flush()
            os.fsync(self._stream.fileno())
            self._stream.close()
            self._closed = True


def _getter_observation(
    returned: object,
    expected_decimal: str,
    *,
    field: str,
) -> dict[str, Any]:
    expected = float(expected_decimal)
    if (
        not math.isfinite(expected)
        or type(returned) is not float
        or not math.isfinite(returned)
    ):
        raise CollectionError(f"TraCI {field} getter returned a non-float")
    return {
        "exact_binary64_match": returned == expected,
        "expected_decimal": expected_decimal,
        "expected_float_hex": expected.hex(),
        "field": field,
        "returned_float_hex": returned.hex(),
    }


def _close_session_traces(
    getter_trace: _GetterTrace | None,
    connection: Any,
) -> tuple[str | None, Exception | None]:
    getter_trace_close_error: Exception | None = None
    connection_close_error: str | None = None
    if getter_trace is not None:
        try:
            getter_trace.close()
        except Exception as error:
            getter_trace_close_error = error
    if connection is not None:
        try:
            connection.close(wait=True)
        except Exception as error:
            connection_close_error = type(error).__name__
    return connection_close_error, getter_trace_close_error


def _run_case(
    root: Path,
    work: Path,
    *,
    case: Mapping[str, Any],
    network: Path,
    sumo: Path,
    traci: Any,
    trace_execution_context: Mapping[str, Any],
    timeout_seconds: int,
) -> dict[str, Any]:
    expected = _case_expectation(case)
    case_id = expected["case_id"]
    route_path = root.joinpath(*expected["route_xml_relative_path"].split("/"))
    route_before = _read_regular(route_path, name=f"{case_id} route XML", maximum=MAX_MEMBER_BYTES)
    if (
        len(route_before) != expected["route_xml_byte_count"]
        or _sha256(route_before) != expected["route_xml_sha256"]
    ):
        raise CollectionError("route XML changed before SUMO loading")
    port = _free_loopback_port()
    stdout_path = work / f"{case_id}.sumo.stdout"
    stderr_path = work / f"{case_id}.sumo.stderr"
    getter_trace_path = work / f"{case_id}.traci-getters.jsonl"
    native_trace_path = work / f"{case_id}.traci.py"
    connect_diagnostics_path = work / f"{case_id}.traci-connect.json"
    process_start_path = work / f"{case_id}.process-start.json"
    process_end_path = work / f"{case_id}.process-end.json"
    command = [
        str(sumo),
        "-n",
        str(network),
        "-r",
        str(route_path),
        "--begin",
        "0",
        "--end",
        "4500",
        "--step-length",
        "0.5",
        "--route-steps",
        "0",
        "--ignore-route-errors",
        "false",
        "--no-internal-links",
        "false",
        "--time-to-teleport",
        "-1",
        "--collision.action",
        "warn",
        "--collision.check-junctions",
        "true",
        "--collision.mingap-factor",
        "1.0",
        "--emergencydecel.warning-threshold",
        "1",
        "--scale",
        "1",
        "--no-step-log",
        "true",
        "--xml-validation",
        "local",
        "--remote-port",
        str(port),
    ]
    process: subprocess.Popen[bytes] | None = None
    process_id: str | None = None
    connection: Any = None
    getter_trace: _GetterTrace | None = None
    getter_trace_complete = False
    close_error: str | None = None
    observations: dict[str, Any] = {}
    with stdout_path.open("xb", buffering=0) as stdout_stream, stderr_path.open(
        "xb", buffering=0
    ) as stderr_stream:
        try:
            process = subprocess.Popen(
                command,
                cwd=work,
                stdin=subprocess.DEVNULL,
                stdout=stdout_stream,
                stderr=stderr_stream,
                close_fds=True,
            )
            start_ticks = _process_start_ticks(process.pid)
            process_id = f"pid-{process.pid}-start-{start_ticks}"
            _write_exclusive(
                process_start_path,
                _canonical_json(
                    {
                        "case_id": case_id,
                        "owned_process_pid": process.pid,
                        "process_id": process_id,
                        "process_start_ticks": start_ticks,
                        "schema_version": PROCESS_START_SCHEMA_VERSION,
                        "simulation_step_called": False,
                    }
                ),
            )
            if process.poll() is not None:
                raise CollectionError("owned SUMO process exited before TraCI connect")
            getter_trace = _GetterTrace(
                getter_trace_path,
                case_id=case_id,
                context_sha256=_getter_trace_context_sha256(
                    case_id=case_id,
                    demand_route_bundle_sha256=expected[
                        "demand_route_bundle_sha256"
                    ],
                    execution_context=trace_execution_context,
                    expected_calls=_expected_getter_calls(expected),
                    process_id=process_id,
                    route_xml_sha256=expected["route_xml_sha256"],
                ),
                expected_calls=_expected_getter_calls(expected),
            )
            retry_stdout = io.StringIO()
            retry_stderr = io.StringIO()
            connect_error: Exception | None = None
            try:
                with contextlib.redirect_stdout(retry_stdout), contextlib.redirect_stderr(
                    retry_stderr
                ):
                    connection = traci.connect(
                        port=port,
                        numRetries=max(1, timeout_seconds * 10),
                        host="127.0.0.1",
                        proc=process,
                        waitBetweenRetries=0.1,
                        label=None,
                    )
            except Exception as error:
                connect_error = error
            _write_exclusive(
                connect_diagnostics_path,
                _connect_diagnostics_bytes(
                    process=process,
                    retry_stdout=retry_stdout.getvalue(),
                    retry_stderr=retry_stderr.getvalue(),
                    succeeded=connect_error is None,
                ),
            )
            if connect_error is not None:
                raise CollectionError("TraCI connection failed") from connect_error
            if connection is None or process.poll() is not None:
                raise CollectionError("owned SUMO process is not alive after TraCI connect")
            bound_domains = (
                connection.simulation,
                connection.route,
                connection.vehicletype,
                connection.vehicle,
            )
            if any(
                getattr(domain, "_connection", None) is not connection
                for domain in bound_domains
            ):
                raise CollectionError("TraCI bound domain registration differs")
            if connection.startTracing(
                str(native_trace_path),
                True,
                bound_domains,
            ) is not True:
                raise CollectionError("TraCI bound-domain native tracing did not start")
            version = getter_trace.call(
                "connection.getVersion",
                connection.getVersion,
            )
            if not isinstance(version, (tuple, list)) or len(version) != 2:
                raise CollectionError("TraCI getVersion returned an invalid value")
            api_version, version_text = version
            _strict_int(api_version, name="TraCI API version", minimum=1)
            if type(version_text) is not str or not version_text:
                raise CollectionError("TraCI version text is invalid")
            time_before = getter_trace.call(
                "simulation.getTime",
                connection.simulation.getTime,
            )
            if type(time_before) is not float or time_before != 0.0:
                raise CollectionError("SUMO time is not exactly zero before DB readback")

            expected_routes = {
                row["route_id"]: list(row["edge_ids"])
                for row in expected["route_records"]
            }
            observed_route_ids = sorted(
                _ordered_string_list(
                    getter_trace.call(
                        "route.getIDList",
                        connection.route.getIDList,
                    ),
                    name="route ID list",
                )
            )
            route_readback = []
            for route_id in _ROUTE_IDS:
                edges = _ordered_string_list(
                    getter_trace.call(
                        "route.getEdges",
                        connection.route.getEdges,
                        route_id,
                    ),
                    name=f"route {route_id} edges",
                )
                route_readback.append(
                    {
                        "edge_ids": edges,
                        "exact_edge_sequence_match": edges == expected_routes[route_id],
                        "route_id": route_id,
                    }
                )

            vtype = expected["vehicle_type"]
            type_id = vtype["type_id"]
            observed_type_ids = sorted(
                _ordered_string_list(
                    getter_trace.call(
                        "vehicletype.getIDList",
                        connection.vehicletype.getIDList,
                    ),
                    name="vehicle type ID list",
                )
            )
            expected_type_id_observed_count = observed_type_ids.count(type_id)
            float_rows = []
            for field, expected_key, method_name in _VTYPE_FLOAT_GETTERS:
                method = getattr(connection.vehicletype, method_name, None)
                if not callable(method):
                    raise CollectionError(f"TraCI lacks required vehicle-type getter {method_name}")
                returned = getter_trace.call(
                    f"vehicletype.{method_name}",
                    method,
                    type_id,
                )
                float_rows.append(
                    _getter_observation(
                        returned,
                        vtype[expected_key],
                        field=field,
                    )
                )
            observed_vclass = getter_trace.call(
                "vehicletype.getVehicleClass",
                connection.vehicletype.getVehicleClass,
                type_id,
            )
            if type(observed_vclass) is not str:
                raise CollectionError("TraCI vehicle-class getter returned a non-string")

            loaded_ids = sorted(
                _ordered_string_list(
                    getter_trace.call(
                        "vehicle.getLoadedIDList",
                        connection.vehicle.getLoadedIDList,
                    ),
                    name="loaded vehicle ID list",
                )
            )
            running_ids = sorted(
                _ordered_string_list(
                    getter_trace.call(
                        "vehicle.getIDList",
                        connection.vehicle.getIDList,
                    ),
                    name="running vehicle ID list",
                )
            )
            departed_ids = sorted(
                _ordered_string_list(
                    getter_trace.call(
                        "simulation.getDepartedIDList",
                        connection.simulation.getDepartedIDList,
                    ),
                    name="departed vehicle ID list",
                )
            )
            time_after = getter_trace.call(
                "simulation.getTime",
                connection.simulation.getTime,
            )
            if type(time_after) is not float:
                raise CollectionError("SUMO time readback has the wrong type")
            getter_trace.assert_complete()
            getter_trace_complete = True
            expected_vehicle_ids = sorted(expected["vehicle_ids"])
            observations = {
                "loaded_vehicle_ids": loaded_ids,
                "loaded_vehicle_ids_exact_set_match": loaded_ids == expected_vehicle_ids,
                "no_departed_vehicles": departed_ids == [],
                "no_running_vehicles": running_ids == [],
                "observed_departed_vehicle_ids": departed_ids,
                "observed_route_ids": observed_route_ids,
                "observed_running_vehicle_ids": running_ids,
                "route_id_universe_exact_match": observed_route_ids == sorted(_ROUTE_IDS),
                "route_readback": route_readback,
                "simulation_time_after_getters_float_hex": time_after.hex(),
                "simulation_time_before_getters_float_hex": time_before.hex(),
                "simulation_time_remained_zero": time_after == 0.0,
                "traci_api_version": api_version,
                "traci_version_text": version_text,
                "vehicle_type": {
                    "all_observable_binary64_values_match": all(
                        row["exact_binary64_match"] is True for row in float_rows
                    ),
                    "float_readback": float_rows,
                    "expected_type_id_observed_count": (
                        expected_type_id_observed_count
                    ),
                    "observed_type_ids": observed_type_ids,
                    "observed_vClass": observed_vclass,
                    "vClass_exact_match": observed_vclass == vtype["vClass"],
                },
            }
        finally:
            primary_error = sys.exc_info()[1]
            close_error, getter_trace_close_error = _close_session_traces(
                getter_trace,
                connection,
            )
            if process is not None and process.poll() is None:
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
            if process is not None and process_id is not None:
                _write_exclusive(
                    process_end_path,
                    _canonical_json(
                        {
                            "case_id": case_id,
                            "close_error_type": close_error,
                            "process_id": process_id,
                            "process_return_code": process.returncode,
                            "schema_version": PROCESS_END_SCHEMA_VERSION,
                            "simulation_step_called": False,
                        }
                    ),
                )
            stdout_stream.flush()
            stderr_stream.flush()
            os.fsync(stdout_stream.fileno())
            os.fsync(stderr_stream.fileno())
            if getter_trace_close_error is not None:
                if primary_error is not None:
                    if hasattr(primary_error, "add_note"):
                        primary_error.add_note(
                            "TraCI getter trace durable close also failed: "
                            f"{type(getter_trace_close_error).__name__}"
                        )
                else:
                    raise CollectionError(
                        "cannot close TraCI getter trace durably"
                    ) from getter_trace_close_error

    if process is None or process_id is None or type(process.returncode) is not int:
        raise CollectionError("SUMO process return code is unavailable")
    sumo_stdout = _read_regular_allow_empty(
        stdout_path,
        name="SUMO stdout",
        maximum=MAX_LOG_BYTES,
    )
    stderr = _read_regular_allow_empty(stderr_path, name="SUMO stderr", maximum=MAX_LOG_BYTES)
    connect_diagnostics = _read_regular(
        connect_diagnostics_path,
        name="TraCI connect diagnostics",
        maximum=MAX_LOG_BYTES,
    )
    stdout = _combined_stdout_evidence(sumo_stdout, connect_diagnostics)
    getter_trace_raw = _read_regular(
        getter_trace_path,
        name="TraCI getter trace",
        maximum=MAX_TRACE_BYTES,
    )
    getter_trace_text = getter_trace_raw.decode("utf-8", errors="strict")
    forbidden_trace_tokens = ("simulationStep(", ".executeMove(", "CMD_SIMSTEP")
    getter_trace_exact = getter_trace_complete and not any(
        token in getter_trace_text for token in forbidden_trace_tokens
    )
    native_trace_raw = _read_regular(
        native_trace_path,
        name="TraCI bound-domain native trace",
        maximum=MAX_TRACE_BYTES,
    )
    native_trace_exact = native_trace_raw == _expected_native_trace(expected)
    route_after = _read_regular(
        route_path,
        name=f"{case_id} route XML",
        maximum=MAX_MEMBER_BYTES,
    )
    if route_after != route_before:
        raise CollectionError("route XML changed during SUMO loading")
    stderr_exactly_empty = stderr == b""
    criteria = [
        process.returncode == 0,
        close_error is None,
        getter_trace_exact,
        native_trace_exact,
        stderr_exactly_empty,
        observations.get("route_id_universe_exact_match") is True,
        all(
            row["exact_edge_sequence_match"] is True
            for row in observations.get("route_readback", [])
        ),
        observations.get("loaded_vehicle_ids_exact_set_match") is True,
        observations.get("no_running_vehicles") is True,
        observations.get("no_departed_vehicles") is True,
        observations.get("simulation_time_remained_zero") is True,
        observations.get("vehicle_type", {}).get(
            "expected_type_id_observed_count"
        )
        == 1,
        observations.get("vehicle_type", {}).get("vClass_exact_match") is True,
        observations.get("vehicle_type", {}).get(
            "all_observable_binary64_values_match"
        )
        is True,
    ]
    return {
        "case_id": case_id,
        "close_error_type": close_error,
        "command_options": command[1:-2],
        "demand_route_bundle_sha256": expected["demand_route_bundle_sha256"],
        "native_load_and_observable_readback_pass": all(value is True for value in criteria),
        "observations": observations,
        "process_id": process_id,
        "process_return_code": process.returncode,
        "route_xml_byte_count": len(route_after),
        "route_xml_sha256": _sha256(route_after),
        "stderr": _text_observation(stderr, name="SUMO stderr", maximum=MAX_LOG_BYTES),
        "stderr_exactly_empty": stderr_exactly_empty,
        "stdout": _text_observation(stdout, name="SUMO stdout", maximum=MAX_LOG_BYTES),
        "traci_bound_domain_native_trace": _text_observation(
            native_trace_raw,
            name="TraCI bound-domain native trace",
            maximum=MAX_TRACE_BYTES,
        ),
        "traci_bound_domain_native_trace_exact_allowlist_match": native_trace_exact,
        "traci_getter_call_count": getter_trace.call_count,
        "traci_getter_record_count": getter_trace.record_count,
        "traci_getter_trace": _text_observation(
            getter_trace_raw,
            name="TraCI getter trace",
            maximum=MAX_TRACE_BYTES,
        ),
        "traci_getter_trace_context_sha256": getter_trace.context_sha256,
        "traci_getter_trace_execution_context": dict(trace_execution_context),
        "traci_getter_trace_exact_allowlist_match": getter_trace_exact,
        "traci_getter_trace_head_sha256": getter_trace.head_sha256,
    }


def _read_regular_allow_empty(path: Path, *, name: str, maximum: int) -> bytes:
    try:
        before = path.lstat()
    except OSError as error:
        raise CollectionError(f"cannot stat {name}") from error
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise CollectionError(f"{name} must be a regular file")
    if before.st_size < 0 or before.st_size > maximum:
        raise CollectionError(f"{name} violates its byte bound")
    raw = path.read_bytes()
    after = path.lstat()
    identity = lambda row: (row.st_dev, row.st_ino, row.st_size, row.st_mtime_ns)
    if len(raw) > maximum or identity(before) != identity(after):
        raise CollectionError(f"{name} changed during read")
    return raw


def _verify_traci_origin(traci: Any, runtime: Mapping[str, Any]) -> dict[str, Any]:
    evidence = _strict_list(runtime.get("import_evidence"), name="runtime import_evidence")
    matches = [
        row for row in evidence if type(row) is dict and row.get("module") == "traci"
    ]
    if len(matches) != 1:
        raise CollectionError("runtime receipt lacks unique traci import evidence")
    path_value = getattr(traci, "__file__", None)
    if type(path_value) is not str:
        raise CollectionError("traci module origin is unavailable")
    path = Path(path_value).resolve(strict=True)
    raw = _read_regular(path, name="traci module origin", maximum=2_000_000)
    expected = matches[0]
    if (
        str(path) != expected.get("final_origin_realpath")
        or len(raw) != expected.get("final_origin_byte_count")
        or _sha256(raw) != expected.get("final_origin_sha256")
    ):
        raise CollectionError("traci import origin differs from runtime receipt")
    return {"byte_count": len(raw), "realpath": str(path), "sha256": _sha256(raw)}


def _write_exclusive(path: Path, raw: bytes) -> None:
    if len(raw) < 1 or len(raw) > MAX_RECEIPT_BYTES:
        raise CollectionError("receipt violates its byte bound")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise CollectionError("receipt output path is a symlink")
    try:
        with path.open("xb", buffering=0) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as error:
        raise CollectionError("cannot durably create receipt") from error
    if _read_regular(path, name="written receipt", maximum=MAX_RECEIPT_BYTES) != raw:
        raise CollectionError("written receipt bytes differ")


def _failure_text(value: object) -> str:
    return str(value).encode("utf-8", errors="backslashreplace").decode("utf-8")[:512]


def _is_failure_evidence_candidate(relative: str) -> bool:
    name = PurePosixPath(relative).name
    return (
        relative.startswith("sessions/")
        and (
            name
            in {
                "netconvert.stderr.bin",
                "netconvert.stdout.bin",
                "original_two_corridor.net.xml",
            }
            or name.endswith(".sumo.stderr")
            or name.endswith(".sumo.stdout")
            or name.endswith(".process-end.json")
            or name.endswith(".process-start.json")
            or name.endswith(".traci-connect.json")
            or name.endswith(".traci-getters.jsonl")
            or name.endswith(".traci.py")
        )
    )


def _retained_failure_records(work_root: Path) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    candidates: list[tuple[str, Path]] = []
    failures: list[dict[str, str]] = []
    for current, directories, files in os.walk(work_root, followlinks=False):
        kept_directories = []
        for directory in sorted(directories):
            candidate = Path(current) / directory
            if candidate.is_symlink():
                failures.append(
                    {
                        "failure_message": "symlink directory rejected",
                        "path": _safe_relative(os.path.relpath(candidate, work_root)),
                    }
                )
            else:
                kept_directories.append(directory)
        directories[:] = kept_directories
        for filename in sorted(files):
            candidate = Path(current) / filename
            relative = _safe_relative(os.path.relpath(candidate, work_root))
            if _is_failure_evidence_candidate(relative):
                candidates.append((relative, candidate))
    candidates.sort(key=lambda row: row[0].encode("utf-8"))
    if len(candidates) > MAX_FAILURE_FILES:
        failures.append(
            {
                "failure_message": "failure candidate count exceeded retention bound",
                "path": "sessions",
            }
        )
        candidates = candidates[:MAX_FAILURE_FILES]

    records: list[dict[str, Any]] = []
    remaining = MAX_FAILURE_RETAINED_BYTES
    for relative, path in candidates:
        try:
            raw = _read_regular_allow_empty(
                path,
                name=f"failure evidence {relative}",
                maximum=8_000_000,
            )
        except CollectionError as error:
            failures.append(
                {"failure_message": _failure_text(error), "path": relative}
            )
            continue
        per_file = (
            128_000
            if relative.endswith((".traci-getters.jsonl", ".traci.py"))
            else 256_000
        )
        retained = raw[: min(per_file, remaining)]
        remaining -= len(retained)
        records.append(
            {
                "original_byte_count": len(raw),
                "original_sha256": _sha256(raw),
                "path": relative,
                "retained_prefix": _binary_observation(retained),
                "truncated": len(retained) != len(raw),
            }
        )
    return records, failures


def _write_failure_evidence(
    arguments: argparse.Namespace,
    error: BaseException,
    *,
    work_root: Path | None,
) -> bytes:
    output = Path(os.path.abspath(arguments.output))
    if output.exists() or output.is_symlink():
        raise CollectionError("failure evidence output target already exists")
    if work_root is None:
        retained: list[dict[str, Any]] = []
        retention_failures: list[dict[str, str]] = []
    else:
        retained, retention_failures = _retained_failure_records(work_root)
    payload: dict[str, Any] = {
        "advancement_call_observation_status": "UNOBSERVED",
        "all_advancement_call_observations_complete": False,
        "all_time_observations_complete": False,
        "collector_exit_code": 2,
        "domain_scope": "road_transportation_network_only",
        "expected_collector_sha256": getattr(arguments, "expected_collector_sha256", None),
        "expected_runtime_receipt_sha256": getattr(
            arguments, "expected_runtime_receipt_sha256", None
        ),
        "failure": {
            "failure_message": _failure_text(error),
            "failure_type": type(error).__name__,
        },
        "gate_id": GATE_ID,
        "execute_move_called": None,
        "research_execution_authorized": False,
        "retained_files": retained,
        "retention_failures": retention_failures,
        "role_id": getattr(arguments, "role_id", None),
        "run_id": getattr(arguments, "run_id", None),
        "schema_version": FAILURE_SCHEMA_VERSION,
        "simulation_step_called": None,
        "source_commit": getattr(arguments, "source_commit", None),
        "status": "FAIL",
        "time_zero_observation_status": "UNOBSERVED_OR_INCOMPLETE",
    }
    payload["receipt_sha256"] = _sha256(_canonical_json(payload))
    raw = _canonical_json(payload)
    _write_exclusive(output, raw)
    return raw


def _verify_failure_evidence_bytes(raw: bytes) -> dict[str, Any]:
    value = _exact_keys(
        _strict_json(raw, name="DB-SV01 failure evidence"),
        {
            "advancement_call_observation_status",
            "all_advancement_call_observations_complete",
            "all_time_observations_complete",
            "collector_exit_code",
            "domain_scope",
            "expected_collector_sha256",
            "expected_runtime_receipt_sha256",
            "execute_move_called",
            "failure",
            "gate_id",
            "receipt_sha256",
            "research_execution_authorized",
            "retained_files",
            "retention_failures",
            "role_id",
            "run_id",
            "schema_version",
            "simulation_step_called",
            "source_commit",
            "status",
            "time_zero_observation_status",
        },
        name="DB-SV01 failure evidence",
    )
    if (
        value["schema_version"] != FAILURE_SCHEMA_VERSION
        or value["advancement_call_observation_status"] != "UNOBSERVED"
        or value["all_advancement_call_observations_complete"] is not False
        or value["all_time_observations_complete"] is not False
        or value["status"] != "FAIL"
        or value["collector_exit_code"] != 2
        or value["domain_scope"] != "road_transportation_network_only"
        or value["gate_id"] != GATE_ID
        or value["research_execution_authorized"] is not False
        or value["execute_move_called"] is not None
        or value["simulation_step_called"] is not None
        or value["time_zero_observation_status"]
        != "UNOBSERVED_OR_INCOMPLETE"
        or type(value["retained_files"]) is not list
        or type(value["retention_failures"]) is not list
    ):
        raise CollectionError("DB-SV01 failure evidence control fields differ")
    expected_sha = _strict_sha(value["receipt_sha256"], name="failure receipt SHA")
    payload = dict(value)
    del payload["receipt_sha256"]
    if _sha256(_canonical_json(payload)) != expected_sha:
        raise CollectionError("DB-SV01 failure evidence receipt SHA differs")
    return value


@contextlib.contextmanager
def _failure_capturing_workdir(arguments: argparse.Namespace) -> Iterable[Path]:
    with tempfile.TemporaryDirectory(prefix="t2-db-sv01-") as directory_name:
        work_root = Path(directory_name)
        try:
            yield work_root
        except (CollectionError, OSError, TypeError, ValueError) as error:
            try:
                _write_failure_evidence(arguments, error, work_root=work_root)
            except (CollectionError, OSError, TypeError, ValueError) as retention_error:
                raise CollectionError("cannot retain DB-SV01 failure evidence") from retention_error
            raise


def collect(arguments: argparse.Namespace) -> bytes:
    if sys.platform != "linux":
        raise CollectionError("DB-SV01 collector is Linux server-only")
    role_id = _strict_identifier(arguments.role_id, name="role_id")
    run_id = _strict_identifier(arguments.run_id, name="run_id")
    source_commit = _strict_commit(arguments.source_commit)
    runtime_sha = _strict_sha(
        arguments.expected_runtime_receipt_sha256,
        name="expected runtime receipt SHA",
    )
    collector_source_sha = _strict_sha(
        arguments.expected_collector_sha256,
        name="expected collector source SHA",
    )
    collector_source_identity = _collector_source_identity(collector_source_sha)
    timeout = _strict_int(arguments.timeout_seconds, name="timeout_seconds", minimum=1)
    archive = arguments.bundle_tar.resolve(strict=True)
    output = arguments.output.resolve(strict=False)
    if output.exists() or output.is_symlink():
        raise CollectionError("receipt output must not exist")

    with _failure_capturing_workdir(arguments) as work_root:
        fixture_root = work_root / "fixture"
        fixture_root.mkdir(mode=0o700)
        member_names = _safe_extract(archive, fixture_root)
        manifest, cases = _validate_fixture(
            fixture_root,
            expected_source_commit=source_commit,
            expected_runtime_receipt_sha256=runtime_sha,
        )
        expected_members = {
            "fixture_manifest.json",
            *[row["relative_path"] for row in manifest["files"]],
        }
        if set(member_names) != expected_members:
            raise CollectionError("archive member universe differs from fixture manifest")
        runtime_raw = _read_regular(
            fixture_root / "runtime_receipt.json",
            name="runtime receipt",
            maximum=MAX_MEMBER_BYTES,
        )
        deployment_raw = _read_regular(
            fixture_root / "runtime_deployment_manifest.json",
            name="runtime deployment manifest",
            maximum=MAX_MEMBER_BYTES,
        )
        if _sha256(deployment_raw) != manifest["runtime_deployment_manifest_sha256"]:
            raise CollectionError("runtime deployment manifest SHA-256 differs")
        deployment_manifest = _validate_runtime_deployment_manifest(
            deployment_raw,
            source_commit=source_commit,
        )
        runtime = _validate_runtime_receipt(
            runtime_raw,
            expected_sha256=runtime_sha,
            role_id=role_id,
            deployment_manifest=deployment_manifest,
        )
        sumo_identity = _verify_executable(arguments.sumo, runtime, "SUMO")
        netconvert_identity = _verify_executable(arguments.netconvert, runtime, "NETCONVERT")
        python_identity = _verify_executable(Path(sys.executable), runtime, "PYTHON")

        environment = _strict_object(runtime.get("environment"), name="runtime environment")
        if (
            os.environ.get("SUMO_HOME", "") != environment.get("sumo_home_raw")
            or os.environ.get("PYTHONPATH", "") != environment.get("pythonpath_raw")
        ):
            raise CollectionError("collector SUMO_HOME/PYTHONPATH differs from runtime receipt")
        try:
            import traci  # type: ignore[import-not-found]
            import sumolib  # type: ignore[import-not-found]
        except Exception as error:
            raise CollectionError("cannot import attested SUMO Python modules") from error
        runtime_guard_before = _runtime_guard(
            runtime,
            {"sumolib": sumolib, "traci": traci},
        )
        traci_identity = _verify_traci_origin(traci, runtime)
        if runtime_guard_before["imports"]["traci"] != traci_identity:
            raise CollectionError("TraCI import identity disagrees across runtime checks")

        session_root = work_root / "sessions"
        session_root.mkdir(mode=0o700)
        network, compilation = _compile_network(
            fixture_root,
            session_root,
            netconvert=arguments.netconvert,
            timeout_seconds=timeout,
        )
        sessions: list[dict[str, Any]] = []
        trace_execution_context = {
            "compiled_network_sha256": compilation["compiled_network_sha256"],
            "role_id": role_id,
            "run_id": run_id,
            "runtime_receipt_sha256": runtime_sha,
            "source_commit": source_commit,
        }
        for case_id in cases:
            started = time.monotonic_ns()
            try:
                session = _run_case(
                    fixture_root,
                    session_root,
                    case=cases[case_id],
                    network=network,
                    sumo=arguments.sumo,
                    traci=traci,
                    trace_execution_context=trace_execution_context,
                    timeout_seconds=timeout,
                )
            except Exception as error:
                session = {
                    "case_id": case_id,
                    "failure_message": str(error)[:512],
                    "failure_type": type(error).__name__,
                    "native_load_and_observable_readback_pass": False,
                    "retained_process_logs": _failed_process_log_observations(
                        session_root,
                        case_id,
                    ),
                }
            session["collector_elapsed_monotonic_ns"] = time.monotonic_ns() - started
            sessions.append(session)

        runtime_guard_after = _runtime_guard(
            runtime,
            {"sumolib": sumolib, "traci": traci},
        )
        if runtime_guard_after != runtime_guard_before:
            raise CollectionError("runtime tree/import evidence changed during DB-SV01")

        observed_pass = (
            len(sessions) == MAX_CASES
            and all(
                row.get("native_load_and_observable_readback_pass") is True
                for row in sessions
            )
        )
        all_time_observations_complete = len(sessions) == MAX_CASES and all(
            type(row.get("observations", {}).get(key)) is str
            for row in sessions
            for key in (
                "simulation_time_before_getters_float_hex",
                "simulation_time_after_getters_float_hex",
            )
        )
        all_sessions_remained_at_time_zero = (
            all_time_observations_complete
            and all(
                row.get("observations", {}).get("simulation_time_remained_zero")
                is True
                for row in sessions
            )
        )
        if not all_time_observations_complete:
            time_zero_observation_status = "INCOMPLETE"
        elif all_sessions_remained_at_time_zero:
            time_zero_observation_status = "ALL_SESSIONS_OBSERVED_ZERO"
        else:
            time_zero_observation_status = "NONZERO_OBSERVED"
        native_trace_texts = [
            text
            for row in sessions
            if (text := _session_native_trace_text(row)) is not None
        ]
        simulation_step_detected = any(
            token in text
            for text in native_trace_texts
            for token in (
                "traci.simulationStep(",
                "traci.simulation.step(",
            )
        )
        execute_move_detected = any(
            "traci.simulation.executeMove(" in text for text in native_trace_texts
        )
        all_advancement_observations_complete = (
            len(sessions) == MAX_CASES
            and all(
                row.get(
                    "traci_bound_domain_native_trace_exact_allowlist_match"
                )
                is True
                for row in sessions
            )
        )
        if simulation_step_detected or execute_move_detected:
            advancement_call_observation_status = "ADVANCEMENT_CALL_DETECTED"
        elif all_advancement_observations_complete:
            advancement_call_observation_status = (
                "ALL_SESSIONS_OBSERVED_NO_ADVANCEMENT_CALL"
            )
        else:
            advancement_call_observation_status = "INCOMPLETE"
        payload: dict[str, Any] = {
            "collector": {
                "python": python_identity,
                "source": collector_source_identity,
                "traci_origin": traci_identity,
            },
            "domain_scope": "road_transportation_network_only",
            "evidence_status": EVIDENCE_STATUS,
            "fixture_binding": {
                "authority_projection_sha256": manifest[
                    "authority_projection_sha256"
                ],
                "contract_artifact_sha256": manifest["contract_artifact_sha256"],
                "fixture_manifest_sha256": _sha256(
                    _read_regular(
                        fixture_root / "fixture_manifest.json",
                        name="fixture manifest",
                        maximum=MAX_MEMBER_BYTES,
                    )
                ),
                "structural_contract_artifact_sha256": manifest[
                    "structural_contract_artifact_sha256"
                ],
            },
            "gate_id": GATE_ID,
            "gate_observation_status": "OBSERVED_PASS" if observed_pass else "OBSERVED_FAIL",
            "native_parse_scope": (
                "EXACT_ROUTE_XML_BYTES_NATIVE_FULL_LOAD_ROUTE_AND_SUPPORTED_TYPE_READBACK"
            ),
            "netconvert": compilation,
            "non_observable_xml_fields": list(_NON_OBSERVABLE),
            "research_execution_authorized": False,
            "role_id": role_id,
            "run_id": run_id,
            "runtime_binding": {
                "capture_id": runtime["capture_id"],
                "capture_sequence": runtime["capture_sequence"],
                "deployment_manifest_sha256": manifest[
                    "runtime_deployment_manifest_sha256"
                ],
                "runtime_attestation_run_id": deployment_manifest["run_id"],
                "netconvert": netconvert_identity,
                "runtime_receipt_sha256": runtime_sha,
                "sumo": sumo_identity,
            },
            "schema_version": SCHEMA_VERSION,
            "sessions": sessions,
            "source_commit": source_commit,
            "traffic_safety": {
                "advancement_call_observation_status": (
                    advancement_call_observation_status
                ),
                "all_advancement_call_observations_complete": (
                    all_advancement_observations_complete
                ),
                "all_sessions_remained_at_time_zero": (
                    all_sessions_remained_at_time_zero
                ),
                "all_time_observations_complete": all_time_observations_complete,
                "execute_move_called": (
                    True
                    if execute_move_detected
                    else False
                    if all_advancement_observations_complete
                    else None
                ),
                "session_count": len(sessions),
                "simulation_step_called": (
                    True
                    if simulation_step_detected
                    else False
                    if all_advancement_observations_complete
                    else None
                ),
                "sumo_traffic_process_started": True,
                "time_zero_observation_status": time_zero_observation_status,
                "traci_imported_in_collector_process": True,
            },
        }
        payload["receipt_sha256"] = _sha256(_canonical_json(payload))
        return _canonical_json(payload)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect DB-SV01 server observations without a simulation step."
    )
    parser.add_argument("--bundle-tar", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--role-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--expected-collector-sha256", required=True)
    parser.add_argument("--expected-runtime-receipt-sha256", required=True)
    parser.add_argument("--sumo", required=True, type=Path)
    parser.add_argument("--netconvert", required=True, type=Path)
    parser.add_argument("--timeout-seconds", type=int, default=90)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    arguments.output = Path(os.path.abspath(arguments.output))
    output_preexisted = arguments.output.exists() or arguments.output.is_symlink()
    try:
        raw = collect(arguments)
        _write_exclusive(arguments.output, raw)
    except (CollectionError, OSError, TypeError, ValueError) as error:
        try:
            if output_preexisted:
                raise CollectionError("failure evidence target pre-existed the collector")
            if not arguments.output.exists() and not arguments.output.is_symlink():
                raw = _write_failure_evidence(arguments, error, work_root=None)
            else:
                raw = _read_regular(
                    arguments.output,
                    name="DB-SV01 failure evidence",
                    maximum=MAX_RECEIPT_BYTES,
                )
            _verify_failure_evidence_bytes(raw)
        except (CollectionError, OSError, TypeError, ValueError) as retention_error:
            print(
                f"DB-SV01 collection and failure retention failed: {retention_error}",
                file=sys.stderr,
            )
            return 3
        status = "FAIL_EVIDENCE_WRITTEN"
        return_code = 2
        print(f"DB-SV01 collection failed: {error}", file=sys.stderr)
    else:
        status = "RECEIPT_WRITTEN"
        return_code = 0
    summary = {
        "byte_count": len(raw),
        "output_name": arguments.output.name,
        "sha256": _sha256(raw),
        "status": status,
    }
    sys.stdout.buffer.write(_canonical_json(summary))
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
