#!/usr/bin/env python3
"""Collect future server-only DB-SV02--DB-SV06 TraCI evidence.

This is the only component in the v0.1 microgate package that can advance a
road-traffic simulation.  It is Linux-only, accepts a byte-closed fixture,
binds every executable/import to an independently verified runtime receipt,
and emits raw INTENT/RECEIPT plus native TraCI traces.  It never emits PASS.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import os
import re
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from cascade_pinn.sumo.db_sv02_sv06_v01 import (
    COLLECTOR_SHA256,
    CONTRACT_SHA256,
    FAILURE_SCHEMA,
    GATE_IDS,
    MAX_FAILURE_BYTES,
    MAX_TRACE_BYTES,
    RECEIPT_SCHEMA,
    ROLE_IDS,
    ROUTE_IDS,
    TRACE_RECORD_SCHEMA,
    _runtime_component,
    _verified_runtime,
    binary_record,
    build_fixture,
    encode_trace_value,
    load_contract,
    trace_context_sha256,
)
from cascade_pinn.sumo.db_sv02_sv06_v01 import (
    _canonical as _canonical_json,
)
from cascade_pinn.sumo.netconvert_validation import validate_compiled_network_xml

MAX_ARCHIVE_BYTES = 32_000_000
MAX_MEMBER_BYTES = 16_000_000
MAX_OUTPUT_BYTES = 48_000_000
MAX_LOG_BYTES = 2_000_000
MAX_WORK_FILES = 10_000
MAX_FAILURE_EMBEDDED_BYTES = 64_000_000
PROCESS_START_SCHEMA = "T2-DB-SV02-SV06-PROCESS-START-v0.1.0"
PROCESS_END_SCHEMA = "T2-DB-SV02-SV06-PROCESS-END-v0.1.0"
PREFLIGHT_SCHEMA = "T2-DB-SV02-SV06-PREFLIGHT-v0.1.0"
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}\Z", re.ASCII)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)


class CollectionError(RuntimeError):
    """A fail-closed fixture, runtime, trace, or persistence failure."""


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _bounded_error(error: BaseException) -> str:
    raw = str(error).encode("utf-8", errors="backslashreplace")[:1024]
    return raw.decode("utf-8", errors="ignore") or type(error).__name__


def _read_regular(path: Path, *, name: str, maximum: int, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
    except OSError as exc:
        raise CollectionError(f"cannot stat {name}") from exc
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise CollectionError(f"{name} must be a non-symlink regular file")
    minimum = 0 if allow_empty else 1
    if before.st_size < minimum or before.st_size > maximum:
        raise CollectionError(f"{name} violates its byte bound")
    try:
        with path.open("rb", buffering=0) as stream:
            opened = os.fstat(stream.fileno())
            raw = stream.read(maximum + 1)
            final_open = os.fstat(stream.fileno())
        after = path.lstat()
    except OSError as exc:
        raise CollectionError(f"cannot read {name}") from exc

    def identity(row: Any) -> tuple[object, object, object, object]:
        return row.st_dev, row.st_ino, row.st_size, row.st_mtime_ns

    if (
        len(raw) > maximum
        or identity(before) != identity(opened)
        or identity(opened) != identity(final_open)
        or identity(final_open) != identity(after)
    ):
        raise CollectionError(f"{name} changed during bounded read")
    return raw


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _write_exclusive(path: Path, raw: bytes, *, maximum: int) -> None:
    if type(raw) is not bytes or not raw or len(raw) > maximum:
        raise CollectionError("output bytes are absent or exceed the bound")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() or path.is_symlink():
        raise CollectionError("pre-existing output is forbidden")
    try:
        with path.open("xb", buffering=0) as stream:
            written = stream.write(raw)
            if written != len(raw):
                raise CollectionError("output write was incomplete")
            stream.flush()
            os.fsync(stream.fileno())
        _fsync_directory(path.parent)
    except OSError as exc:
        raise CollectionError("cannot create durable output") from exc
    if _read_regular(path, name="durable output", maximum=maximum) != raw:
        raise CollectionError("durable output bytes differ after reopen")


def _fsync_regular(path: Path, *, name: str) -> None:
    descriptor = -1
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode):
            raise CollectionError(f"{name} is not a regular file")
        os.fsync(descriptor)
    except OSError as exc:
        raise CollectionError(f"cannot fsync {name}") from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _safe_member(name: object) -> str:
    if type(name) is not str or not name or "\\" in name or "\x00" in name:
        raise CollectionError("fixture member name is unsafe")
    value = PurePosixPath(name)
    if value.is_absolute() or any(part in {"", ".", ".."} for part in value.parts):
        raise CollectionError("fixture member path is unsafe")
    if any(not part.replace("-", "_").replace(".", "_").isalnum() for part in value.parts):
        raise CollectionError("fixture member path contains unsupported characters")
    return name


def _fixture_members(raw: bytes) -> dict[str, bytes]:
    if not raw or len(raw) > MAX_ARCHIVE_BYTES:
        raise CollectionError("fixture archive is absent or exceeds its byte bound")
    members: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=__import__("io").BytesIO(raw), mode="r:") as archive:
            for member in archive.getmembers():
                name = _safe_member(member.name)
                if (
                    name in members
                    or not member.isfile()
                    or member.issym()
                    or member.islnk()
                    or member.size < 0
                    or member.size > MAX_MEMBER_BYTES
                ):
                    raise CollectionError("fixture has a duplicate or non-regular member")
                stream = archive.extractfile(member)
                if stream is None:
                    raise CollectionError("fixture member cannot be opened")
                value = stream.read(MAX_MEMBER_BYTES + 1)
                if len(value) != member.size:
                    raise CollectionError("fixture member size differs")
                members[name] = value
    except (tarfile.TarError, OSError) as exc:
        raise CollectionError("fixture is not a strict readable tar archive") from exc
    if len(members) > 100 or sum(map(len, members.values())) > MAX_ARCHIVE_BYTES:
        raise CollectionError("fixture member universe exceeds its bound")
    return members


def _materialize_fixture(root: Path, members: Mapping[str, bytes]) -> None:
    for name in sorted(members):
        target = root.joinpath(*PurePosixPath(name).parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        _write_exclusive(target, members[name], maximum=MAX_MEMBER_BYTES)


def _identity(path: Path, *, name: str, maximum: int = 1 << 34) -> dict[str, Any]:
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise CollectionError(f"cannot resolve {name}") from exc
    raw = _read_regular(resolved, name=name, maximum=maximum)
    return {"byte_count": len(raw), "realpath": str(resolved), "sha256": _sha(raw)}


def _verified_identity(path: Path, expected: Mapping[str, Any], *, name: str) -> dict[str, Any]:
    actual = _identity(path, name=name)
    projected = {key: expected[key] for key in ("byte_count", "realpath", "sha256")}
    if actual != projected:
        raise CollectionError(f"{name} identity differs from the runtime receipt")
    return actual


def _free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as stream:
        stream.bind(("127.0.0.1", 0))
        port = stream.getsockname()[1]
    if type(port) is not int or not 1024 <= port <= 65535:
        raise CollectionError("cannot allocate a loopback port")
    return port


def _child_environment(runtime: Mapping[str, Any]) -> tuple[dict[str, str], dict[str, Any]]:
    recorded = runtime["environment"]
    expected_current = {
        "LD_LIBRARY_PATH": recorded["ld_library_path_raw"],
        "LD_PRELOAD": recorded["ld_preload_raw"],
        "PATH": recorded["path_raw"],
        "PYTHONPATH": recorded["pythonpath_raw"],
        "SUMO_HOME": recorded["sumo_home_raw"],
    }
    if any(os.environ.get(key, "") != value for key, value in expected_current.items()):
        raise CollectionError("collector environment differs from the runtime receipt")
    if expected_current["LD_PRELOAD"]:
        raise CollectionError("LD_PRELOAD must be empty for the DB microgate")
    overrides = {
        "LANG": "C",
        "LC_ALL": "C",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "TZ": "UTC",
    }
    child = {**expected_current, **overrides}
    record = {
        "clean_environment_allowlist": sorted(child),
        "fixed_overrides": overrides,
        "runtime_environment_sha256": _sha(_canonical_json(recorded)),
    }
    return child, record


def _process_start_ticks(pid: int) -> int:
    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="strict")
        value = int(text[text.rfind(")") + 2 :].split()[19])
    except (OSError, ValueError, IndexError) as exc:
        raise CollectionError("cannot bind owned SUMO process start ticks") from exc
    if value <= 0:
        raise CollectionError("owned SUMO process start ticks are invalid")
    return value


class _TraceJournal:
    """Durable one-intent/one-receipt call journal."""

    def __init__(self, path: Path, *, context: Mapping[str, Any]) -> None:
        self._context = dict(context)
        self._context_sha256 = trace_context_sha256(self._context)
        self._session_id = self._context["session_id"]
        self._stream = path.open("xb", buffering=0)
        _fsync_directory(path.parent)
        self._head = self._context_sha256
        self._record_count = 0
        self._call_count = 0
        self._closed = False
        self._terminal_error = False
        self._byte_count = 0

    def _append(self, payload: Mapping[str, Any]) -> str:
        if self._closed:
            raise CollectionError("TraCI journal is closed")
        record = {
            **payload,
            "context_sha256": self._context_sha256,
            "previous_record_sha256": self._head,
            "record_index": self._record_count + 1,
            "schema_version": TRACE_RECORD_SCHEMA,
            "session_id": self._session_id,
        }
        digest = _sha(_canonical_json(record))
        raw = _canonical_json({**record, "record_sha256": digest})
        if self._byte_count + len(raw) > MAX_TRACE_BYTES:
            raise CollectionError("TraCI journal exceeds its byte bound")
        if self._stream.write(raw) != len(raw):
            raise CollectionError("TraCI journal append was incomplete")
        self._stream.flush()
        os.fsync(self._stream.fileno())
        self._byte_count += len(raw)
        self._record_count += 1
        self._head = digest
        return digest

    def call(self, method: str, operation: Callable[..., object], *arguments: object) -> object:
        if self._terminal_error:
            raise CollectionError("TraCI journal is in a terminal error state")
        call_index = self._call_count + 1
        intent = self._append(
            {
                "arguments": [encode_trace_value(value) for value in arguments],
                "call_index": call_index,
                "method": method,
                "phase": "INTENT",
            }
        )
        try:
            result = operation(*arguments)
            encoded = encode_trace_value(result)
        except Exception as error:
            try:
                self._append(
                    {
                        "call_index": call_index,
                        "error_message": _bounded_error(error),
                        "error_type": type(error).__name__,
                        "intent_record_sha256": intent,
                        "method": method,
                        "outcome": "ERROR",
                        "phase": "RECEIPT",
                    }
                )
            finally:
                self._terminal_error = True
            raise
        self._append(
            {
                "call_index": call_index,
                "intent_record_sha256": intent,
                "method": method,
                "outcome": "RETURN",
                "phase": "RECEIPT",
                "result": encoded,
            }
        )
        self._call_count = call_index
        return result

    def close(self) -> None:
        if not self._closed:
            self._stream.flush()
            os.fsync(self._stream.fileno())
            self._stream.close()
            self._closed = True


def _state(
    journal: _TraceJournal,
    connection: Any,
    vehicle_id: str,
) -> tuple[object, object]:
    road_id = journal.call("vehicle.getRoadID", connection.vehicle.getRoadID, vehicle_id)
    lane_id = journal.call("vehicle.getLaneID", connection.vehicle.getLaneID, vehicle_id)
    journal.call("vehicle.getRouteIndex", connection.vehicle.getRouteIndex, vehicle_id)
    journal.call("vehicle.getLanePosition", connection.vehicle.getLanePosition, vehicle_id)
    journal.call("lane.getLength", connection.lane.getLength, lane_id)
    journal.call("vehicle.getRoute", connection.vehicle.getRoute, vehicle_id)
    return road_id, lane_id


def _terminate_owned(process: subprocess.Popen[bytes] | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def _run_session(
    root: Path,
    *,
    compiled_network: Path,
    compiled_network_sha256: str,
    contract: Mapping[str, Any],
    fixture_manifest_sha256: str,
    role_id: str,
    route_id: str,
    run_id: str,
    runtime_receipt_sha256: str,
    source_commit: str,
    sumo: Path,
    timeout_seconds: int,
    traci: Any,
    child_environment: Mapping[str, str],
    child_environment_sha256: str,
) -> dict[str, Any]:
    route = next(item for item in contract["routes"] if item["route_id"] == route_id)
    route_path = root / "fixture" / "route_cases" / f"{route_id}.rou.xml"
    route_raw = _read_regular(route_path, name=f"{route_id} route XML", maximum=MAX_MEMBER_BYTES)
    work = root / "sessions" / route_id
    work.mkdir(parents=True, exist_ok=False)
    stdout_path = work / "sumo.stdout.bin"
    stderr_path = work / "sumo.stderr.bin"
    structured_path = work / "traci.intent-receipt.jsonl"
    native_path = work / "traci.native.py"
    process_start_path = work / "process-start.json"
    process_end_path = work / "process-end.json"
    port = _free_loopback_port()
    command_tail = list(contract["runtime_options"]["ordered_tail"])
    command = [
        str(sumo),
        "-n",
        str(compiled_network),
        "-r",
        str(route_path),
        *command_tail,
        "--remote-port",
        str(port),
    ]
    process: subprocess.Popen[bytes] | None = None
    connection: Any = None
    journal: _TraceJournal | None = None
    process_id: str | None = None
    close_error_type: str | None = None
    primary_error: BaseException | None = None
    with (
        stdout_path.open("xb", buffering=0) as stdout_stream,
        stderr_path.open("xb", buffering=0) as stderr_stream,
    ):
        _fsync_directory(work)
        try:
            process = subprocess.Popen(
                command,
                cwd=work,
                stdin=subprocess.DEVNULL,
                stdout=stdout_stream,
                stderr=stderr_stream,
                close_fds=True,
                env=dict(child_environment),
            )
            start_ticks = _process_start_ticks(process.pid)
            process_id = f"pid-{process.pid}-start-{start_ticks}"
            _write_exclusive(
                process_start_path,
                _canonical_json(
                    {
                        "process_id": process_id,
                        "route_id": route_id,
                        "schema_version": PROCESS_START_SCHEMA,
                        "child_environment_sha256": child_environment_sha256,
                        "simulation_step_policy": "SERVER_ONLY_EXACT_500_MS_TARGETS",
                    }
                ),
                maximum=100_000,
            )
            if process.poll() is not None:
                raise CollectionError("owned SUMO exited before TraCI connection")
            connection = traci.connect(
                port=port,
                numRetries=max(1, timeout_seconds * 10),
                host="127.0.0.1",
                proc=process,
                waitBetweenRetries=0.1,
                label=None,
            )
            if connection is None or process.poll() is not None:
                raise CollectionError("owned SUMO is unavailable after TraCI connection")
            domains = (connection.simulation, connection.vehicle, connection.lane)
            if any(getattr(domain, "_connection", None) is not connection for domain in domains):
                raise CollectionError("TraCI domain binding differs")
            context = {
                "compiled_network_sha256": compiled_network_sha256,
                "contract_sha256": CONTRACT_SHA256,
                "fixture_manifest_sha256": fixture_manifest_sha256,
                "process_id": process_id,
                "role_id": role_id,
                "route_id": route_id,
                "route_xml_sha256": _sha(route_raw),
                "run_id": run_id,
                "runtime_receipt_sha256": runtime_receipt_sha256,
                "schema_version": "T2-DB-SV02-SV06-TRACE-CONTEXT-v0.1.0",
                "session_id": f"{run_id}-{route_id}",
                "source_commit": source_commit,
            }
            journal = _TraceJournal(structured_path, context=context)
            if connection.startTracing(str(native_path), True, domains) is not True:
                raise CollectionError("TraCI native tracing did not start")
            journal.call("connection.getVersion", connection.getVersion)
            journal.call("simulation.getTime", connection.simulation.getTime)
            journal.call("vehicle.getIDList", connection.vehicle.getIDList)
            journal.call("simulation.getDepartedIDList", connection.simulation.getDepartedIDList)

            vehicle_id = f"dbsv_{route_id}"
            expected_movements = set(route["movement_ids"])
            movement_pairs = {
                (item["internal_road_id"], item["via_lane_id"]): item["movement_id"]
                for item in contract["movements"]
            }
            observed_movements: set[str] = set()
            target_ms = 500
            while target_ms <= contract["simulation"]["maximum_observation_time_ms"]:
                target_seconds = target_ms / 1000.0
                journal.call("simulationStep", connection.simulationStep, target_seconds)
                journal.call("simulation.getTime", connection.simulation.getTime)
                journal.call(
                    "simulation.getDepartedIDList",
                    connection.simulation.getDepartedIDList,
                )
                journal.call("simulation.getArrivedIDList", connection.simulation.getArrivedIDList)
                journal.call(
                    "simulation.getStartingTeleportIDList",
                    connection.simulation.getStartingTeleportIDList,
                )
                journal.call("vehicle.getIDList", connection.vehicle.getIDList)
                if target_ms == 1000:
                    journal.call(
                        "vehicle.getDeparture",
                        connection.vehicle.getDeparture,
                        vehicle_id,
                    )
                    journal.call(
                        "vehicle.getDepartDelay",
                        connection.vehicle.getDepartDelay,
                        vehicle_id,
                    )
                    _state(journal, connection, vehicle_id)
                    journal.call(
                        "vehicle.setRoute",
                        connection.vehicle.setRoute,
                        vehicle_id,
                        list(route["edge_ids"]),
                    )
                    journal.call("vehicle.getRoute", connection.vehicle.getRoute, vehicle_id)
                    _state(journal, connection, vehicle_id)
                elif target_ms > 1000:
                    road_id, lane_id = _state(journal, connection, vehicle_id)
                    movement_id = movement_pairs.get((road_id, lane_id))
                    if movement_id in expected_movements:
                        observed_movements.add(movement_id)
                if (
                    observed_movements == expected_movements
                    and target_ms > 1000
                    and road_id == route["sink_edge_id"]
                ):
                    break
                target_ms += 500
            if observed_movements != expected_movements:
                raise CollectionError("route session did not observe every required internal via")
        except Exception as error:
            primary_error = error
        finally:
            if journal is not None:
                try:
                    journal.close()
                except Exception as error:
                    if primary_error is None:
                        primary_error = error
            if connection is not None:
                try:
                    connection.close(wait=True)
                except Exception as error:
                    close_error_type = type(error).__name__
                    if primary_error is None:
                        primary_error = error
            _terminate_owned(process)
            if process is not None and process_id is not None:
                _write_exclusive(
                    process_end_path,
                    _canonical_json(
                        {
                            "close_error_type": close_error_type,
                            "process_id": process_id,
                            "process_return_code": process.returncode,
                            "route_id": route_id,
                            "schema_version": PROCESS_END_SCHEMA,
                        }
                    ),
                    maximum=100_000,
                )
            stdout_stream.flush()
            stderr_stream.flush()
            os.fsync(stdout_stream.fileno())
            os.fsync(stderr_stream.fileno())
    if primary_error is not None:
        raise CollectionError(f"route session failed: {route_id}") from primary_error
    if process is None or process_id is None or process.returncode != 0:
        raise CollectionError("owned SUMO process did not terminate successfully")
    _fsync_regular(native_path, name="native TraCI trace")
    stdout = _read_regular(stdout_path, name="SUMO stdout", maximum=MAX_LOG_BYTES, allow_empty=True)
    stderr = _read_regular(stderr_path, name="SUMO stderr", maximum=MAX_LOG_BYTES, allow_empty=True)
    structured = _read_regular(structured_path, name="TraCI journal", maximum=MAX_TRACE_BYTES)
    native = _read_regular(native_path, name="native TraCI trace", maximum=MAX_TRACE_BYTES)
    if stderr:
        raise CollectionError("SUMO stderr is non-empty")
    if _read_regular(route_path, name="final route XML", maximum=MAX_MEMBER_BYTES) != route_raw:
        raise CollectionError("route XML changed during SUMO loading")
    return {
        "capture_status": "COMPLETE_UNVERIFIED",
        "child_environment_sha256": child_environment_sha256,
        "close_error_type": close_error_type,
        "command_option_tail": command_tail,
        "native_trace": binary_record(native),
        "process_id": process_id,
        "process_return_code": process.returncode,
        "route_id": route_id,
        "route_xml_sha256": _sha(route_raw),
        "session_id": f"{run_id}-{route_id}",
        "stderr": binary_record(stderr),
        "stdout": binary_record(stdout),
        "trace_context": context,
        "trace_context_sha256": trace_context_sha256(context),
        "traci_trace": binary_record(structured),
    }


def _run_netconvert(
    root: Path,
    *,
    netconvert: Path,
    timeout_seconds: int,
    child_environment: Mapping[str, str],
    child_environment_sha256: str,
) -> tuple[Path, dict[str, Any]]:
    fixture = root / "fixture" / "network"
    work = root / "netconvert"
    work.mkdir(parents=True, exist_ok=False)
    output = work / "original_two_corridor.net.xml"
    option_tail = [
        "--no-turnarounds",
        "true",
        "--offset.disable-normalization",
        "true",
        "--xml-validation",
        "local",
    ]
    command = [
        str(netconvert),
        "-n",
        str(fixture / "original_two_corridor.nod.xml"),
        "-e",
        str(fixture / "original_two_corridor.edg.xml"),
        "-x",
        str(fixture / "original_two_corridor.con.xml"),
        "-i",
        str(fixture / "original_two_corridor.tll.xml"),
        "-o",
        str(output),
        *option_tail,
    ]
    try:
        result = subprocess.run(
            command,
            cwd=work,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
            env=dict(child_environment),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CollectionError("netconvert execution failed") from exc
    if result.stdout:
        _write_exclusive(work / "stdout.bin", result.stdout, maximum=MAX_LOG_BYTES)
    else:
        _write_exclusive(work / "stdout-empty.marker", b"EMPTY\n", maximum=100)
    if result.stderr:
        _write_exclusive(work / "stderr.bin", result.stderr, maximum=MAX_LOG_BYTES)
    else:
        _write_exclusive(work / "stderr-empty.marker", b"EMPTY\n", maximum=100)
    if result.returncode != 0 or result.stdout != b"Success.\n" or result.stderr != b"":
        raise CollectionError("netconvert return code or exact streams differ")
    network = _read_regular(output, name="compiled network", maximum=MAX_MEMBER_BYTES)
    return output, {
        "compiled_network": binary_record(network),
        "child_environment_sha256": child_environment_sha256,
        "option_tail": option_tail,
        "return_code": result.returncode,
        "stderr": binary_record(result.stderr),
        "stdout": binary_record(result.stdout),
    }


def _inventory(root: Path) -> tuple[list[dict[str, Any]], str, int]:
    paths: list[tuple[str, Path]] = []
    for current, directories, filenames in os.walk(root, followlinks=False):
        for directory in list(directories):
            candidate = Path(current) / directory
            if candidate.is_symlink():
                raise CollectionError("failure work tree contains a symlink directory")
        for filename in filenames:
            candidate = Path(current) / filename
            relative = candidate.relative_to(root).as_posix()
            paths.append((_safe_member(relative), candidate))
    paths.sort(key=lambda item: item[0])
    if len(paths) > MAX_WORK_FILES:
        raise CollectionError("failure work tree file count exceeds its bound")
    retained: list[dict[str, Any]] = []
    manifest: list[dict[str, Any]] = []
    total = 0
    for relative, path in paths:
        raw = _read_regular(
            path,
            name=f"failure work file {relative}",
            maximum=MAX_FAILURE_EMBEDDED_BYTES,
            allow_empty=True,
        )
        total += len(raw)
        if total > MAX_FAILURE_EMBEDDED_BYTES:
            raise CollectionError("failure work tree exceeds the all-file embedding bound")
        content = binary_record(raw)
        retained.append({"content": content, "relative_path": relative})
        manifest.append(
            {
                "byte_count": len(raw),
                "relative_path": relative,
                "sha256": _sha(raw),
            }
        )
    return retained, _sha(_canonical_json(manifest)), total


def _failure_receipt(
    arguments: argparse.Namespace,
    error: BaseException,
    *,
    root: Path,
    stage: str,
) -> bytes:
    retained, inventory_sha256, total = _inventory(root)
    collector_source = _read_regular(
        Path(__file__).resolve(), name="failure collector source", maximum=2_000_000
    )
    payload: dict[str, Any] = {
        "campaign_id": arguments.campaign_id,
        "collector": {
            "actual_source": {
                "byte_count": len(collector_source),
                "sha256": _sha(collector_source),
            },
            "expected_source_sha256": arguments.expected_collector_sha256,
        },
        "contract_sha256": CONTRACT_SHA256,
        "domain_scope": "road_transportation_network_only",
        "error": {
            "message": _bounded_error(error),
            "stage": stage,
            "type": type(error).__name__,
        },
        "gate_ids": list(GATE_IDS),
        "expected_fixture_archive_sha256": arguments.expected_fixture_archive_sha256,
        "expected_runtime_receipt_sha256": arguments.expected_runtime_receipt_sha256,
        "inventory_sha256": inventory_sha256,
        "retained_files": retained,
        "retention_policy": "ALL_REGULAR_FILES_OBSERVED_AT_FINAL_SCAN",
        "role_id": arguments.role_id,
        "run_id": arguments.run_id,
        "schema_version": FAILURE_SCHEMA,
        "snapshot_scan_completed": True,
        "snapshot_scope": "COLLECTOR_OBSERVED_FINAL_DIRECTORY_STATE_NON_ADVERSARIAL",
        "source_commit": arguments.source_commit,
        "status": "SERVER_CAPTURE_FAILED",
        "total_embedded_bytes": total,
        "work_file_count": len(retained),
    }
    payload["failure_receipt_sha256"] = _sha(_canonical_json(payload))
    return _canonical_json(payload)


def _collect(arguments: argparse.Namespace, *, root: Path) -> bytes:
    if sys.platform != "linux":
        raise CollectionError("DB-SV02--06 collection is Linux-server-only")
    source_raw = _read_regular(Path(__file__).resolve(), name="collector source", maximum=2_000_000)
    if (
        arguments.expected_collector_sha256 != COLLECTOR_SHA256
        or _sha(source_raw) != COLLECTOR_SHA256
    ):
        raise CollectionError("collector source differs from its operator pin")
    runtime_lock_raw = _read_regular(arguments.runtime_lock, name="runtime lock", maximum=2_000_000)
    archive_raw = _read_regular(
        arguments.fixture_tar,
        name="fixture archive",
        maximum=MAX_ARCHIVE_BYTES,
    )
    if _sha(archive_raw) != arguments.expected_fixture_archive_sha256:
        raise CollectionError("fixture archive differs from its operator pin")
    members = _fixture_members(archive_raw)
    required = {
        "fixture_manifest.json",
        "runtime/deployment_manifest.json",
        "runtime/runtime_receipt.json",
    }
    if not required.issubset(members):
        raise CollectionError("fixture lacks its manifest or runtime binding")
    runtime_receipt_raw = members["runtime/runtime_receipt.json"]
    if _sha(runtime_receipt_raw) != arguments.expected_runtime_receipt_sha256:
        raise CollectionError("runtime receipt differs from its operator pin")
    fixture = build_fixture(
        runtime_receipt_raw,
        members["runtime/deployment_manifest.json"],
        source_commit=arguments.source_commit,
        runtime_lock_raw=runtime_lock_raw,
        contract_raw=members["authority/contract.json"],
    )
    if fixture.role_id != arguments.role_id or fixture.tar_bytes() != archive_raw:
        raise CollectionError("fixture archive differs from deterministic reconstruction")
    _materialize_fixture(root / "fixture", members)
    contract, contract_raw = load_contract(members["authority/contract.json"])
    verified_runtime, runtime, deployment = _verified_runtime(
        runtime_lock_raw,
        runtime_receipt_raw,
        members["runtime/deployment_manifest.json"],
        source_commit=arguments.source_commit,
    )
    if (
        verified_runtime.role_id != arguments.role_id
        or verified_runtime.run_id != arguments.run_id
        or deployment["run_id"] != arguments.run_id
    ):
        raise CollectionError("runtime role/run differs from requested DB observation")
    python_expected = _runtime_component(runtime, "PYTHON")
    sumo_expected = _runtime_component(runtime, "SUMO")
    netconvert_expected = _runtime_component(runtime, "NETCONVERT")
    python_identity = _verified_identity(Path(sys.executable), python_expected, name="Python")
    sumo_identity = {
        **_verified_identity(arguments.sumo, sumo_expected, name="SUMO"),
        "version_first_line": sumo_expected["version_first_line"],
    }
    netconvert_identity = {
        **_verified_identity(arguments.netconvert, netconvert_expected, name="netconvert"),
        "version_first_line": netconvert_expected["version_first_line"],
    }

    traci = importlib.import_module("traci")
    traci_path = getattr(traci, "__file__", None)
    if type(traci_path) is not str:
        raise CollectionError("TraCI import origin is unavailable")
    rows = [
        item
        for item in runtime["import_evidence"]
        if type(item) is dict and item.get("module") == "traci"
    ]
    if len(rows) != 1:
        raise CollectionError("runtime receipt lacks unique TraCI import evidence")
    traci_expected = {
        "byte_count": rows[0]["final_origin_byte_count"],
        "realpath": rows[0]["final_origin_realpath"],
        "sha256": rows[0]["final_origin_sha256"],
    }
    traci_identity = _verified_identity(Path(traci_path), traci_expected, name="TraCI")
    if not callable(getattr(traci.vehicle, "getDepartDelay", None)) or callable(
        getattr(traci.vehicle, "getDepartureDelay", None)
    ):
        raise CollectionError("frozen TraCI vehicle departure-delay API surface differs")
    child_environment, execution_environment = _child_environment(runtime)
    child_environment_sha256 = _sha(_canonical_json(child_environment))

    network_path, netconvert_record = _run_netconvert(
        root,
        netconvert=arguments.netconvert.resolve(strict=True),
        timeout_seconds=arguments.timeout_seconds,
        child_environment=child_environment,
        child_environment_sha256=child_environment_sha256,
    )
    network_raw = _read_regular(network_path, name="compiled network", maximum=MAX_MEMBER_BYTES)
    role = next(item for item in contract["roles"] if item["role_id"] == arguments.role_id)
    try:
        validate_compiled_network_xml(network_raw, netconvert_version=role["expected_sumo_semver"])
    except (TypeError, ValueError, RuntimeError) as exc:
        raise CollectionError("compiled network failed structural validation") from exc

    sessions = [
        _run_session(
            root,
            compiled_network=network_path,
            compiled_network_sha256=_sha(network_raw),
            contract=contract,
            fixture_manifest_sha256=fixture.manifest_sha256,
            role_id=arguments.role_id,
            route_id=route_id,
            run_id=arguments.run_id,
            runtime_receipt_sha256=_sha(runtime_receipt_raw),
            source_commit=arguments.source_commit,
            sumo=arguments.sumo.resolve(strict=True),
            timeout_seconds=arguments.timeout_seconds,
            traci=traci,
            child_environment=child_environment,
            child_environment_sha256=child_environment_sha256,
        )
        for route_id in ROUTE_IDS
    ]
    if (
        _verified_identity(Path(sys.executable), python_expected, name="final Python")
        != python_identity
        or {
            **_verified_identity(arguments.sumo, sumo_expected, name="final SUMO"),
            "version_first_line": sumo_expected["version_first_line"],
        }
        != sumo_identity
        or {
            **_verified_identity(
                arguments.netconvert, netconvert_expected, name="final netconvert"
            ),
            "version_first_line": netconvert_expected["version_first_line"],
        }
        != netconvert_identity
        or _verified_identity(Path(traci_path), traci_expected, name="final TraCI")
        != traci_identity
        or _sha(
            _read_regular(
                Path(__file__).resolve(), name="final collector source", maximum=2_000_000
            )
        )
        != COLLECTOR_SHA256
        or _read_regular(network_path, name="final compiled network", maximum=MAX_MEMBER_BYTES)
        != network_raw
    ):
        raise CollectionError("collector/runtime bytes changed during DB capture")
    machine_context = {
        "host_id": runtime["host_id"],
        "kernel_family": runtime["platform"]["kernel_family"],
        "kernel_release": runtime["platform"]["kernel_release"],
        "machine_architecture": runtime["platform"]["machine_architecture"],
        "python_semver": runtime["platform"]["python_semver"],
        "role_class": runtime["role_class"],
    }
    payload: dict[str, Any] = {
        "campaign_id": arguments.campaign_id,
        "capture_status": "SERVER_CAPTURE_COMPLETE_UNVERIFIED",
        "collector": {
            "python": {
                **python_identity,
                "version_first_line": python_expected["version_first_line"],
            },
            "source": {"byte_count": len(source_raw), "sha256": _sha(source_raw)},
            "traci": traci_identity,
        },
        "contract_binding": {
            "contract_byte_count": len(contract_raw),
            "contract_sha256": CONTRACT_SHA256,
            "fixture_manifest_sha256": fixture.manifest_sha256,
        },
        "domain_scope": "road_transportation_network_only",
        "execution_environment": execution_environment,
        "gate_ids": list(GATE_IDS),
        "machine_context": machine_context,
        "netconvert": netconvert_record,
        "research_execution_authorized": False,
        "role_id": arguments.role_id,
        "run_id": arguments.run_id,
        "runtime_binding": {
            "capture_id": verified_runtime.capture_id,
            "capture_sequence": verified_runtime.capture_sequence,
            "deployment_manifest_sha256": _sha(members["runtime/deployment_manifest.json"]),
            "netconvert": netconvert_identity,
            "runtime_attestation_run_id": deployment["run_id"],
            "runtime_receipt_sha256": _sha(runtime_receipt_raw),
            "sumo": sumo_identity,
        },
        "schema_version": RECEIPT_SCHEMA,
        "sessions": sessions,
        "source_commit": arguments.source_commit,
    }
    payload["receipt_sha256"] = _sha(_canonical_json(payload))
    return _canonical_json(payload)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-tar", required=True, type=Path)
    parser.add_argument("--runtime-lock", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--role-id", required=True, choices=ROLE_IDS)
    parser.add_argument("--campaign-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--expected-collector-sha256", required=True)
    parser.add_argument("--expected-fixture-archive-sha256", required=True)
    parser.add_argument("--expected-runtime-receipt-sha256", required=True)
    parser.add_argument("--sumo", required=True, type=Path)
    parser.add_argument("--netconvert", required=True, type=Path)
    parser.add_argument("--timeout-seconds", type=int, default=60)
    parser.add_argument("--work-parent", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    if arguments.output.exists() or arguments.output.is_symlink():
        raise SystemExit("pre-existing output is forbidden")
    if arguments.timeout_seconds < 1 or arguments.timeout_seconds > 600:
        raise SystemExit("timeout-seconds must be in [1, 600]")
    if (
        _IDENTIFIER.fullmatch(arguments.campaign_id) is None
        or _IDENTIFIER.fullmatch(arguments.run_id) is None
        or _COMMIT.fullmatch(arguments.source_commit) is None
        or _SHA256.fullmatch(arguments.expected_collector_sha256) is None
        or _SHA256.fullmatch(arguments.expected_fixture_archive_sha256) is None
        or _SHA256.fullmatch(arguments.expected_runtime_receipt_sha256) is None
    ):
        raise SystemExit("identifier, commit, or SHA-256 argument is invalid")
    stage = "ARGUMENT_AND_PLATFORM_VALIDATION"
    with tempfile.TemporaryDirectory(prefix="t2-dbsv0206-", dir=arguments.work_parent) as temporary:
        root = Path(temporary)
        try:
            stage = "FIXTURE_RUNTIME_NETCONVERT_AND_TRACI_CAPTURE"
            _write_exclusive(
                root / "preflight.json",
                _canonical_json(
                    {
                        "campaign_id": arguments.campaign_id,
                        "contract_sha256": CONTRACT_SHA256,
                        "expected_collector_sha256": arguments.expected_collector_sha256,
                        "expected_fixture_archive_sha256": (
                            arguments.expected_fixture_archive_sha256
                        ),
                        "expected_runtime_receipt_sha256": (
                            arguments.expected_runtime_receipt_sha256
                        ),
                        "role_id": arguments.role_id,
                        "run_id": arguments.run_id,
                        "schema_version": PREFLIGHT_SCHEMA,
                        "source_commit": arguments.source_commit,
                    }
                ),
                maximum=100_000,
            )
            raw = _collect(arguments, root=root)
            stage = "SUCCESS_RECEIPT_DURABILITY"
            _write_exclusive(arguments.output, raw, maximum=MAX_OUTPUT_BYTES)
            return 0
        except Exception as error:
            try:
                failure = _failure_receipt(arguments, error, root=root, stage=stage)
                _write_exclusive(arguments.output, failure, maximum=MAX_FAILURE_BYTES)
            except Exception as failure_error:
                print(
                    "fatal: DB-SV02--06 capture and complete failure-evidence persistence failed: "
                    f"{type(failure_error).__name__}",
                    file=sys.stderr,
                )
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
