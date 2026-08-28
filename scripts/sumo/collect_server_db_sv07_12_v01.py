#!/usr/bin/env python3
"""Server-only raw collector for demand/behaviour micro-gates DB-SV07--12.

Importing this module is pure: it neither imports TraCI nor starts SUMO.  The
traffic entry point is guarded by Linux, an explicit server acknowledgement,
fresh runtime evidence, and TLS-SV01 evidence.  Every logical INTENT/RECEIPT is
append-flush-fsync chained, while official TraCI tracing records the bound
domain calls independently.  The collector emits observations only; the
separate verifier derives all gate decisions from raw bytes.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import math
import os
import re
import socket
import subprocess
import sys
import tarfile
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

SCHEMA_VERSION = "T2-DB-SV07-SV12-ROLE-ARCHIVE-v0.1.0"
CONTRACT_SCHEMA_VERSION = "T2-DB-SV07-SV12-SERVER-CONTRACT-v0.1.0"
CONTEXT_SCHEMA_VERSION = "T2-DB-SV07-SV12-TRACE-CONTEXT-v0.1.0"
TRACE_SCHEMA_VERSION = "T2-DB-SV07-SV12-LOGICAL-TRACE-v0.1.0"
PROCESS_SCHEMA_VERSION = "T2-DB-SV07-SV12-PROCESS-v0.1.0"
FAILURE_SCHEMA_VERSION = "T2-DB-SV07-SV12-FAILURE-v0.1.0"
SPEC_SCHEMA_VERSION = "T2-DB-SV07-SV12-SERVER-SPEC-v0.1.0"
DOMAIN_SCOPE = "road_transportation_network_only"
SERVER_ACK_NAME = "T2_DB_SV07_12_SERVER_EXECUTION_ACK"
SERVER_ACK_VALUE = "SERVER_ONLY_TRAFFIC_EXECUTION_AUTHORIZED"
REFERENCE_ROLE = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
COMPATIBILITY_ROLE = "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY"
REQUIRED_ROLES = (REFERENCE_ROLE, COMPATIBILITY_ROLE)
RUNTIME_GATES = tuple(f"T2-RUNTIME-SV0{index}" for index in range(1, 5))
PROGRAM_IDS = ("OFFSET_0", "OFFSET_STAGGERED")
CONTRACT_RELATIVE_PATH = "configs/physics/t2_db_sv07_12_server_contract_v0.1.json"
TLS_COLLECTOR_RELATIVE_PATH = "scripts/sumo/collect_server_tls_sv01_v05.py"
MAX_TRACE_BYTES = 64_000_000
MAX_ARCHIVE_BYTES = 128_000_000
MAX_LOG_BYTES = 2_000_000
MAX_MEMBER_BYTES = 72_000_000
MAX_MEMBERS = 128
STEP_MS = 500
EVENT_MS = 1_500_000
ISSUE_MS = 1_560_000
MAX_VEHICLE_SPEED_MPS = 13.89
MAX_STEP_DISPLACEMENT_M = MAX_VEHICLE_SPEED_MPS * (STEP_MS / 1000.0)
FREE_FLOW_SPEED_UM_PER_S = 13_890_000
FREE_FLOW_500M_TIME_US = 35_997_120
CANARY_ID = "veh_U_0315"
PREVIOUS_STEP_ID = "dbsv_previous_step"
PENDING_ID = "veh_L_0315"
FROZEN_EDGES = (
    "l_c",
    "l_e",
    "l_w",
    "u_c",
    "u_e",
    "u_w",
    "x1_down",
    "x1_up",
    "x2_down",
    "x2_up",
)
EXTERNAL_LANES: dict[str, frozenset[str]] = {
    "l_c": frozenset({"l_c_0", "l_c_1"}),
    "l_e": frozenset({"l_e_0"}),
    "l_w": frozenset({"l_w_0", "l_w_1"}),
    "u_c": frozenset({"u_c_0", "u_c_1"}),
    "u_e": frozenset({"u_e_0"}),
    "u_w": frozenset({"u_w_0", "u_w_1"}),
    "x1_down": frozenset({"x1_down_0"}),
    "x1_up": frozenset({"x1_up_0"}),
    "x2_down": frozenset({"x2_down_0"}),
    "x2_up": frozenset({"x2_up_0"}),
}
INTERNAL_LANE_BY_ROAD = {
    ":L1_0": ":L1_0_0",
    ":L1_1": ":L1_1_0",
    ":L1_2": ":L1_2_0",
    ":L2_0": ":L2_0_0",
    ":L2_1": ":L2_1_0",
    ":L2_2": ":L2_2_0",
    ":U1_0": ":U1_0_0",
    ":U1_1": ":U1_1_0",
    ":U1_2": ":U1_2_0",
    ":U2_0": ":U2_0_0",
    ":U2_1": ":U2_1_0",
    ":U2_2": ":U2_2_0",
}
INTERNAL_ADJACENCY = {
    ":L1_0": ("x1_down", "l_c"),
    ":L1_1": ("l_w", "l_c"),
    ":L1_2": ("l_w", "x1_up"),
    ":L2_0": ("x2_down", "l_e"),
    ":L2_1": ("l_c", "l_e"),
    ":L2_2": ("l_c", "x2_up"),
    ":U1_0": ("x1_up", "u_c"),
    ":U1_1": ("u_w", "x1_down"),
    ":U1_2": ("u_w", "u_c"),
    ":U2_0": ("x2_up", "u_e"),
    ":U2_1": ("u_c", "x2_down"),
    ":U2_2": ("u_c", "u_e"),
}
MOVEMENT_LANES_BY_INTERNAL_ROAD = {
    ":L1_0": ("x1_down_0", "l_c_1"),
    ":L1_1": ("l_w_0", "l_c_0"),
    ":L1_2": ("l_w_1", "x1_up_0"),
    ":L2_0": ("x2_down_0", "l_e_0"),
    ":L2_1": ("l_c_0", "l_e_0"),
    ":L2_2": ("l_c_1", "x2_up_0"),
    ":U1_0": ("x1_up_0", "u_c_0"),
    ":U1_1": ("u_w_0", "x1_down_0"),
    ":U1_2": ("u_w_1", "u_c_1"),
    ":U2_0": ("x2_up_0", "u_e_0"),
    ":U2_1": ("u_c_0", "x2_down_0"),
    ":U2_2": ("u_c_1", "u_e_0"),
}
ROUTES: dict[str, tuple[str, ...]] = {
    "LL_DIRECT": ("l_w", "l_c", "l_e"),
    "LL_VIA_UPPER": ("l_w", "x1_up", "u_c", "x2_down", "l_e"),
    "LU_VIA_X1": ("l_w", "x1_up", "u_c", "u_e"),
    "LU_VIA_X2": ("l_w", "l_c", "x2_up", "u_e"),
    "UL_VIA_X1": ("u_w", "x1_down", "l_c", "l_e"),
    "UL_VIA_X2": ("u_w", "u_c", "x2_down", "l_e"),
    "UU_DIRECT": ("u_w", "u_c", "u_e"),
    "UU_VIA_LOWER": ("u_w", "x1_down", "l_c", "x2_up", "u_e"),
}
EVENT_LANE_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "LL_DIRECT": (),
    "LL_VIA_UPPER": ("u_c_0", "u_c_0"),
    "LU_VIA_X1": ("u_c_0", "u_c_1"),
    "LU_VIA_X2": (),
    "UL_VIA_X1": (),
    "UL_VIA_X2": ("u_c_1", "u_c_0"),
    "UU_DIRECT": ("u_c_1", "u_c_1"),
    "UU_VIA_LOWER": (),
}
SESSION_IDS = (
    "SV07_08_PREVIOUS_STEP_EMPTY_EDGE",
    "SV10_PENDING_MUTATION",
    *(f"SV11_ROUTE_{route_id}" for route_id in ROUTES),
    "SV09_12_EVENT_AND_GOLDEN_ORDER",
)
BOUND_DOMAIN_NAMES = ("simulation", "edge", "vehicle", "lane")
MUTATOR_OPERATIONS = frozenset(
    {
        "traci.vehicle.setRoute",
        "traci.vehicle.rerouteTraveltime",
        "traci.vehicle.rerouteEffort",
        "traci.vehicle.setSpeed",
        "traci.vehicle.remove",
        "traci.vehicle.moveTo",
        "traci.vehicle.moveToXY",
    }
)
_SHA = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}\Z", re.ASCII)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z", re.ASCII)


class CollectionError(RuntimeError):
    """The server prerequisite or raw observation failed closed."""


def canonical_json(value: object) -> bytes:
    """Return the one accepted JSON byte representation."""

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


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _strict_id(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise CollectionError(f"{name} is not a strict identifier")
    return value


def _strict_sha(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA.fullmatch(value) is None:
        raise CollectionError(f"{name} is not lowercase SHA-256 hexadecimal")
    return value


def _strict_commit(value: object) -> str:
    if type(value) is not str or _COMMIT.fullmatch(value) is None:
        raise CollectionError("source_commit must be a full lowercase Git commit")
    return value


def _strict_object(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise CollectionError(f"{name} must be an object with string keys")
    return value


def _exact_keys(value: object, expected: Iterable[str], *, name: str) -> dict[str, Any]:
    result = _strict_object(value, name=name)
    if set(result) != set(expected):
        raise CollectionError(f"{name} has extra or missing keys")
    return result


def _read_canonical_json(path: Path, *, name: str, maximum: int) -> tuple[bytes, dict[str, Any]]:
    raw = path.read_bytes()
    if not raw or len(raw) > maximum:
        raise CollectionError(f"{name} byte count is outside its bound")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CollectionError(f"{name} is not strict UTF-8 JSON") from error
    value = _strict_object(value, name=name)
    if raw != canonical_json(value):
        raise CollectionError(f"{name} is not canonical JSON")
    return raw, value


def _safe_absolute_file(value: object, *, name: str) -> Path:
    if type(value) is not str or not value.startswith("/") or "\\" in value or "\x00" in value:
        raise CollectionError(f"{name} must be an absolute POSIX path")
    if unicodedata.normalize("NFC", value) != value:
        raise CollectionError(f"{name} must be NFC-normalized")
    path = Path(value)
    if any(part in (".", "..") for part in PurePosixPath(value).parts):
        raise CollectionError(f"{name} contains an unsafe path component")
    if not path.is_file() or path.is_symlink():
        raise CollectionError(f"{name} must be a regular non-symlink file")
    return path


def _encode(value: object, *, depth: int = 0) -> dict[str, Any]:
    if depth > 8:
        raise CollectionError("trace value exceeds its depth bound")
    if value is None:
        return {"kind": "null", "value": None}
    if type(value) is bool:
        return {"kind": "boolean", "value": value}
    if type(value) is int:
        if not -(1 << 63) <= value < (1 << 63):
            raise CollectionError("trace integer exceeds signed 64-bit")
        return {"kind": "integer", "value": value}
    if type(value) is float:
        if math.isnan(value):
            rendered = "nan"
        elif math.isinf(value):
            rendered = "+inf" if value > 0 else "-inf"
        else:
            rendered = value.hex()
        return {"kind": "binary64", "value": rendered}
    if type(value) is str:
        if len(value.encode("utf-8")) > 16_384:
            raise CollectionError("trace string exceeds its byte bound")
        return {"kind": "string", "value": value}
    if type(value) in {list, tuple}:
        if len(value) > 20_000:
            raise CollectionError("trace sequence exceeds its item bound")
        return {
            "kind": "tuple" if type(value) is tuple else "list",
            "value": [_encode(item, depth=depth + 1) for item in value],
        }
    if type(value) is dict:
        if any(type(key) is not str for key in value) or len(value) > 20_000:
            raise CollectionError("trace mapping is invalid")
        return {
            "kind": "object",
            "value": {key: _encode(value[key], depth=depth + 1) for key in sorted(value)},
        }
    raise CollectionError(f"unsupported trace value type: {type(value).__name__}")


class TraceRecorder:
    """Append-only, fsync-per-record logical call evidence."""

    __slots__ = (
        "_call_index",
        "_context_sha256",
        "_head_sha256",
        "_path",
        "_record_index",
        "_session_id",
        "_stream",
    )

    def __init__(self, path: Path, context: Mapping[str, object]) -> None:
        if path.exists():
            raise CollectionError("logical trace path already exists")
        context_raw = canonical_json(dict(context))
        context_path = path.with_name("context.json")
        _write_exclusive(context_path, context_raw)
        self._path = path
        self._stream = path.open("xb", buffering=0)
        self._context_sha256 = sha256(context_raw)
        self._head_sha256 = self._context_sha256
        self._session_id = _strict_id(context.get("session_id"), name="session_id")
        self._call_index = 0
        self._record_index = 0

    @property
    def head_sha256(self) -> str:
        return self._head_sha256

    @property
    def call_count(self) -> int:
        return self._call_index

    @property
    def record_count(self) -> int:
        return self._record_index

    @property
    def raw(self) -> bytes:
        self._stream.flush()
        os.fsync(self._stream.fileno())
        return self._path.read_bytes()

    def close(self) -> None:
        if not self._stream.closed:
            self._stream.flush()
            os.fsync(self._stream.fileno())
            self._stream.close()

    def _append(self, payload: dict[str, Any]) -> str:
        self._record_index += 1
        payload["record_index"] = self._record_index
        payload["previous_record_sha256"] = self._head_sha256
        raw_without_hash = canonical_json(payload)
        record_sha = sha256(raw_without_hash)
        record = dict(payload)
        record["record_sha256"] = record_sha
        raw = canonical_json(record)
        if self._path.stat().st_size + len(raw) > MAX_TRACE_BYTES:
            raise CollectionError("logical trace exceeds its byte bound")
        self._stream.write(raw)
        self._stream.flush()
        os.fsync(self._stream.fileno())
        self._head_sha256 = record_sha
        return record_sha

    def call(
        self,
        operation: str,
        time_ms: int,
        function: Callable[..., object],
        *arguments: object,
    ) -> tuple[object, str]:
        if type(operation) is not str or not operation.startswith("traci."):
            raise CollectionError("TraCI operation name is invalid")
        if type(time_ms) is not int or time_ms < 0:
            raise CollectionError("logical call time must be a nonnegative integer")
        self._call_index += 1
        call_index = self._call_index
        intent_sha = self._append(
            {
                "arguments": _encode(list(arguments)),
                "call_index": call_index,
                "context_sha256": self._context_sha256,
                "operation": operation,
                "phase": "INTENT",
                "schema_version": TRACE_SCHEMA_VERSION,
                "session_id": self._session_id,
                "time_ms": time_ms,
            }
        )
        try:
            result = function(*arguments)
        except BaseException as error:
            self._append(
                {
                    "call_index": call_index,
                    "context_sha256": self._context_sha256,
                    "error": _encode(
                        {
                            "class": f"{type(error).__module__}.{type(error).__qualname__}",
                            "message": str(error)[:4096],
                        }
                    ),
                    "intent_record_sha256": intent_sha,
                    "operation": operation,
                    "outcome": "EXCEPTION",
                    "phase": "RECEIPT",
                    "result": _encode(None),
                    "schema_version": TRACE_SCHEMA_VERSION,
                    "session_id": self._session_id,
                    "time_ms": time_ms,
                }
            )
            raise
        receipt_sha = self._append(
            {
                "call_index": call_index,
                "context_sha256": self._context_sha256,
                "error": _encode(None),
                "intent_record_sha256": intent_sha,
                "operation": operation,
                "outcome": "RETURN",
                "phase": "RECEIPT",
                "result": _encode(result),
                "schema_version": TRACE_SCHEMA_VERSION,
                "session_id": self._session_id,
                "time_ms": time_ms,
            }
        )
        return result, receipt_sha

    def marker(
        self,
        operation: str,
        time_ms: int,
        *,
        arguments: Mapping[str, object],
        result: Mapping[str, object],
    ) -> str:
        if type(operation) is not str or not operation.startswith("controller."):
            raise CollectionError("controller marker name is invalid")
        self._call_index += 1
        call_index = self._call_index
        intent_sha = self._append(
            {
                "arguments": _encode(dict(arguments)),
                "call_index": call_index,
                "context_sha256": self._context_sha256,
                "operation": operation,
                "phase": "INTENT",
                "schema_version": TRACE_SCHEMA_VERSION,
                "session_id": self._session_id,
                "time_ms": time_ms,
            }
        )
        return self._append(
            {
                "call_index": call_index,
                "context_sha256": self._context_sha256,
                "error": _encode(None),
                "intent_record_sha256": intent_sha,
                "operation": operation,
                "outcome": "RETURN",
                "phase": "RECEIPT",
                "result": _encode(dict(result)),
                "schema_version": TRACE_SCHEMA_VERSION,
                "session_id": self._session_id,
                "time_ms": time_ms,
            }
        )


class _AdapterAuditSink:
    """Production event-adapter sink with one fsync per audit record."""

    __slots__ = ("_path", "_record_count", "_stream")

    def __init__(self, path: Path) -> None:
        if path.exists():
            raise CollectionError("event-adapter audit path already exists")
        self._path = path
        self._stream = path.open("xb", buffering=0)
        self._record_count = 0

    @property
    def record_count(self) -> int:
        return self._record_count

    @property
    def raw(self) -> bytes:
        self._stream.flush()
        os.fsync(self._stream.fileno())
        return self._path.read_bytes()

    def append_and_flush(self, record: object) -> None:
        try:
            value = {
                "error_type": record.error_type,
                "operation": record.operation.value,
                "payload_json": record.payload_json,
                "phase": record.phase.value,
                "plan_sha256": record.plan_sha256,
                "sequence_index": record.sequence_index,
                "status": record.status.value,
                "target_id": record.target_id,
                "time_ms": record.time_ms,
            }
        except AttributeError as error:
            raise CollectionError("event-adapter sink received an invalid record") from error
        raw = canonical_json(value)
        if self._path.stat().st_size + len(raw) > MAX_TRACE_BYTES:
            raise CollectionError("event-adapter audit exceeds its byte bound")
        self._stream.write(raw)
        self._stream.flush()
        os.fsync(self._stream.fileno())
        self._record_count += 1

    def close(self) -> None:
        if not self._stream.closed:
            self._stream.flush()
            os.fsync(self._stream.fileno())
            self._stream.close()


class _ProductionBoundaryPort:
    """Narrow production BoundaryPort backed only by traced official calls."""

    __slots__ = ("_connection", "_recorder", "_time_ms")

    def __init__(self, connection: object, recorder: TraceRecorder, time_ms: int) -> None:
        self._connection = connection
        self._recorder = recorder
        self._time_ms = time_ms

    def set_disallowed(self, lane_id: str, classes: tuple[str, ...]) -> None:
        _call(
            self._recorder,
            "traci.lane.setDisallowed",
            self._time_ms,
            self._connection.lane.setDisallowed,
            lane_id,
            classes,
        )

    def set_allowed(self, lane_id: str, classes: tuple[str, ...]) -> None:
        _call(
            self._recorder,
            "traci.lane.setAllowed",
            self._time_ms,
            self._connection.lane.setAllowed,
            lane_id,
            classes,
        )

    def set_max_speed(self, lane_id: str, speed_mps: float) -> None:
        _call(
            self._recorder,
            "traci.lane.setMaxSpeed",
            self._time_ms,
            self._connection.lane.setMaxSpeed,
            lane_id,
            speed_mps,
        )

    def get_allowed(self, lane_id: str) -> tuple[str, ...]:
        value = _call(
            self._recorder,
            "traci.lane.getAllowed",
            self._time_ms,
            self._connection.lane.getAllowed,
            lane_id,
        )
        return tuple(_sorted_ids(value, name=f"{lane_id} allowed classes"))

    def get_disallowed(self, lane_id: str) -> tuple[str, ...]:
        value = _call(
            self._recorder,
            "traci.lane.getDisallowed",
            self._time_ms,
            self._connection.lane.getDisallowed,
            lane_id,
        )
        return tuple(_sorted_ids(value, name=f"{lane_id} disallowed classes"))

    def get_max_speed(self, lane_id: str) -> float:
        value = _call(
            self._recorder,
            "traci.lane.getMaxSpeed",
            self._time_ms,
            self._connection.lane.getMaxSpeed,
            lane_id,
        )
        if type(value) is not float:
            raise CollectionError("event-adapter max-speed getter is not binary64")
        return value

    def get_vehicle_route(self, vehicle_id: str) -> tuple[str, ...]:
        value = _call(
            self._recorder,
            "traci.vehicle.getRoute",
            self._time_ms,
            self._connection.vehicle.getRoute,
            vehicle_id,
        )
        return tuple(_sorted_route(value, name="event-adapter vehicle route"))

    def update_best_lanes(self, vehicle_id: str) -> None:
        _call(
            self._recorder,
            "traci.vehicle.updateBestLanes",
            self._time_ms,
            self._connection.vehicle.updateBestLanes,
            vehicle_id,
        )


def _write_exclusive(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb", buffering=0) as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    if path.read_bytes() != raw:
        raise CollectionError(f"durable byte comparison failed for {path.name}")


def _sorted_ids(value: object, *, name: str) -> list[str]:
    if not isinstance(value, list | tuple) or any(type(item) is not str for item in value):
        raise CollectionError(f"{name} is not a string sequence")
    result = sorted(value)
    if len(result) != len(set(result)):
        raise CollectionError(f"{name} contains duplicate IDs")
    return result


def _call(
    recorder: TraceRecorder,
    operation: str,
    time_ms: int,
    function: Callable[..., object],
    *arguments: object,
) -> object:
    return recorder.call(operation, time_ms, function, *arguments)[0]


def _step_to(connection: object, recorder: TraceRecorder, time_ms: int) -> None:
    target_seconds = time_ms / 1000.0
    responses = _call(
        recorder,
        "traci.simulationStep",
        time_ms,
        connection.simulationStep,
        target_seconds,
    )
    if type(responses) is not list or responses:
        raise CollectionError("subscription-free simulationStep return is not exact empty list")
    observed = _call(
        recorder,
        "traci.simulation.getTime",
        time_ms,
        connection.simulation.getTime,
    )
    if type(observed) is not float or observed != target_seconds:
        raise CollectionError(f"SUMO exact time readback differs at {time_ms} ms")


def _ledger(
    connection: object,
    recorder: TraceRecorder,
    time_ms: int,
    cumulative_departed: set[str],
    cumulative_arrived: set[str],
    expected_vehicle_ids: set[str],
) -> tuple[dict[str, list[str]], str]:
    departed = _sorted_ids(
        _call(
            recorder,
            "traci.simulation.getDepartedIDList",
            time_ms,
            connection.simulation.getDepartedIDList,
        ),
        name="departed IDs",
    )
    arrived = _sorted_ids(
        _call(
            recorder,
            "traci.simulation.getArrivedIDList",
            time_ms,
            connection.simulation.getArrivedIDList,
        ),
        name="arrived IDs",
    )
    active = _sorted_ids(
        _call(
            recorder,
            "traci.vehicle.getIDList",
            time_ms,
            connection.vehicle.getIDList,
        ),
        name="active IDs",
    )
    observed_ids = set(departed) | set(arrived) | set(active)
    if not observed_ids.issubset(expected_vehicle_ids):
        raise CollectionError("ledger contains a vehicle outside the isolated session")
    if set(departed) & cumulative_departed:
        raise CollectionError("ledger reports a duplicate vehicle departure")
    if any(vehicle_id not in cumulative_departed for vehicle_id in arrived):
        raise CollectionError("ledger reports an arrival without a prior departure receipt")
    cumulative_departed.update(departed)
    if set(arrived) & cumulative_arrived:
        raise CollectionError("ledger reports a duplicate vehicle arrival")
    cumulative_arrived.update(arrived)
    if active != sorted(cumulative_departed - cumulative_arrived):
        raise CollectionError("ledger active IDs differ from departed-minus-arrived state")
    value = {
        "active_ids": active,
        "arrived_step_ids": arrived,
        "cumulative_departed_ids": sorted(cumulative_departed),
        "departed_step_ids": departed,
    }
    receipt_sha = recorder.marker(
        "controller.ledger.flush",
        time_ms,
        arguments={"time_ms": time_ms},
        result=value,
    )
    return value, receipt_sha


def _edge_sample(
    connection: object,
    recorder: TraceRecorder,
    *,
    edge_id: str,
    time_ms: int,
) -> tuple[int, float]:
    count = _call(
        recorder,
        "traci.edge.getLastStepVehicleNumber",
        time_ms,
        connection.edge.getLastStepVehicleNumber,
        edge_id,
    )
    speed = _call(
        recorder,
        "traci.edge.getLastStepMeanSpeed",
        time_ms,
        connection.edge.getLastStepMeanSpeed,
        edge_id,
    )
    if type(count) is not int or count < 0 or type(speed) is not float:
        raise CollectionError("edge last-step getter types differ")
    if count > 0 and (not math.isfinite(speed) or speed < 0.0):
        raise CollectionError("occupied-edge mean speed is invalid")
    return count, speed


def run_previous_step_and_empty_edge_session(
    connection: object,
    recorder: TraceRecorder,
    production_controller: object,
) -> dict[str, object]:
    """Collect DB-SV07/08 in one controlled zero-to-one transition."""

    observed_time = _call(
        recorder,
        "traci.simulation.getTime",
        0,
        connection.simulation.getTime,
    )
    if type(observed_time) is not float or observed_time != 0.0:
        raise CollectionError("DB-SV07 session did not start at exact zero")
    before_count, before_speed = _edge_sample(
        connection,
        recorder,
        edge_id="l_w",
        time_ms=0,
    )
    before_ids = _sorted_ids(
        _call(
            recorder,
            "traci.edge.getLastStepVehicleIDs",
            0,
            connection.edge.getLastStepVehicleIDs,
            "l_w",
        ),
        name="pre-step edge vehicle IDs",
    )
    if before_count != 0 or before_ids:
        raise CollectionError("DB-SV07 controlled edge is not empty before the first step")

    _step_to(connection, recorder, STEP_MS)
    cumulative: set[str] = set()
    cumulative_arrived: set[str] = set()
    ledger, ledger_sha = _ledger(
        connection,
        recorder,
        STEP_MS,
        cumulative,
        cumulative_arrived,
        {PREVIOUS_STEP_ID},
    )
    after_count, after_speed = _edge_sample(
        connection,
        recorder,
        edge_id="l_w",
        time_ms=STEP_MS,
    )
    after_ids = _sorted_ids(
        _call(
            recorder,
            "traci.edge.getLastStepVehicleIDs",
            STEP_MS,
            connection.edge.getLastStepVehicleIDs,
            "l_w",
        ),
        name="completed-step edge vehicle IDs",
    )
    vehicle_speed = _call(
        recorder,
        "traci.vehicle.getSpeed",
        STEP_MS,
        connection.vehicle.getSpeed,
        PREVIOUS_STEP_ID,
    )
    if (
        ledger["departed_step_ids"] != [PREVIOUS_STEP_ID]
        or ledger["active_ids"] != [PREVIOUS_STEP_ID]
        or after_count != 1
        or after_ids != [PREVIOUS_STEP_ID]
        or type(vehicle_speed) is not float
        or not math.isfinite(after_speed)
        or not math.isfinite(vehicle_speed)
        or after_speed.hex() != vehicle_speed.hex()
    ):
        raise CollectionError("DB-SV07 controlled completed-step observation differs")
    previous_sha = recorder.marker(
        "controller.previous_step_sample.flush",
        STEP_MS,
        arguments={"edge_id": "l_w", "sample_time_ms": STEP_MS},
        result={
            "completed_interval_ms": [0, STEP_MS],
            "count": after_count,
            "ledger_receipt_sha256": ledger_sha,
            "mean_speed_binary64": after_speed.hex(),
            "vehicle_ids": after_ids,
            "vehicle_speed_binary64": vehicle_speed.hex(),
        },
    )

    empty_count, empty_speed = _edge_sample(
        connection,
        recorder,
        edge_id="u_e",
        time_ms=STEP_MS,
    )
    if empty_count != 0:
        raise CollectionError("DB-SV08 control edge is unexpectedly occupied")
    fallback_500 = production_controller.occupied_sample_travel_time_us(500, 0, None)
    fallback_300 = production_controller.free_flow_travel_time_us(300)
    if fallback_500 != FREE_FLOW_500M_TIME_US or fallback_300 != 21_598_272:
        raise CollectionError("production controller free-flow fallback differs")
    fallback_sha = recorder.marker(
        "controller.production.empty_edge_fallback.flush",
        STEP_MS,
        arguments={"edge_id": "u_e", "sample_time_ms": STEP_MS},
        result={
            "count": 0,
            "fallback_300m_travel_time_us": fallback_300,
            "fallback_500m_travel_time_us": fallback_500,
            "production_function": "occupied_sample_travel_time_us",
            "normalized_mean_speed": None,
            "raw_mean_speed_binary64": (
                "nan"
                if math.isnan(empty_speed)
                else "+inf"
                if math.isinf(empty_speed) and empty_speed > 0
                else "-inf"
                if math.isinf(empty_speed)
                else empty_speed.hex()
            ),
            "raw_mean_speed_consumed": False,
        },
    )
    return {
        "empty_fallback_receipt_sha256": fallback_sha,
        "pre_step_mean_speed_binary64": (
            "nan"
            if math.isnan(before_speed)
            else "+inf"
            if math.isinf(before_speed) and before_speed > 0
            else "-inf"
            if math.isinf(before_speed)
            else before_speed.hex()
        ),
        "previous_step_receipt_sha256": previous_sha,
    }


def run_pending_mutation_session(
    connection: object,
    recorder: TraceRecorder,
    production: Mapping[str, object],
    session_dir: Path,
) -> dict[str, object]:
    """Exercise the production B1 deferred-departure decision before setRoute."""

    controller = production["controller"]
    contract_raw = production["behaviour_contract_raw"]
    bundle_raw = production["bundle_raw"]
    bundle = _strict_object(json.loads(bundle_raw), name="production demand bundle")
    plans = [row for row in bundle["planned_vehicle_records"] if row["vehicle_id"] == PENDING_ID]
    if (
        len(plans) != 1
        or plans[0]["depart_time_ms"] != 1_560_500
        or plans[0]["initial_route_id"] != "LU_VIA_X1"
    ):
        raise CollectionError("frozen production deferred plan differs")
    observed_time = _call(
        recorder,
        "traci.simulation.getTime",
        0,
        connection.simulation.getTime,
    )
    loaded = _sorted_ids(
        _call(
            recorder,
            "traci.vehicle.getLoadedIDList",
            0,
            connection.vehicle.getLoadedIDList,
        ),
        name="loaded IDs",
    )
    if observed_time != 0.0 or loaded != [PENDING_ID]:
        raise CollectionError("production deferred vehicle is not loaded/pending at zero")
    cumulative: set[str] = set()
    cumulative_arrived: set[str] = set()
    _step_to(connection, recorder, ISSUE_MS)
    issue_ledger, issue_ledger_sha = _ledger(
        connection,
        recorder,
        ISSUE_MS,
        cumulative,
        cumulative_arrived,
        {PENDING_ID},
    )
    if issue_ledger["cumulative_departed_ids"] or issue_ledger["active_ids"]:
        raise CollectionError("production deferred vehicle is active at the issue epoch")
    recorder.marker(
        "controller.pending_snapshot.flush",
        ISSUE_MS,
        arguments={"time_ms": ISSUE_MS},
        result={
            "loaded_ids": loaded,
            "pending_ids": [PENDING_ID],
            "vehicle_mutator_call_count": 0,
        },
    )
    signal_raw = canonical_json(
        {
            "arm_id": "EVENT",
            "observed_time_ms": EVENT_MS,
            "passenger_disallowed_lane_ids": ["u_c_1"],
            "schema_version": controller.SIGNAL_SCHEMA,
            "severity_id": "PARTIAL_ONE_OF_TWO_LANES",
            "signal": "INCIDENT_REGISTERED",
        }
    )
    issue_vehicle_ledger_raw = canonical_json(
        {
            "active_vehicle_records": [],
            "cumulative_departed_vehicle_ids": [],
            "schema_version": controller.VEHICLE_LEDGER_SCHEMA,
            "time_ms": ISSUE_MS,
        }
    )
    decision_ledger_raw = controller.build_decision_ledger(
        contract_raw,
        bundle_raw,
        [],
    ).canonical_json_bytes
    issue_raw = controller.build_b1_issue_record(
        contract_raw,
        bundle_raw,
        signal_raw,
        issue_vehicle_ledger_raw,
        decision_ledger_raw,
    ).canonical_json_bytes
    issue_payload = _strict_object(json.loads(issue_raw), name="production B1 issue")
    if PENDING_ID not in issue_payload.get("deferred_vehicle_ids", []):
        raise CollectionError("production B1 issue did not classify the future vehicle deferred")
    for name, raw in {
        "b1_signal_receipt.json": signal_raw,
        "decision_ledger.json": decision_ledger_raw,
        "issue_record.json": issue_raw,
        "issue_vehicle_ledger.json": issue_vehicle_ledger_raw,
    }.items():
        _write_exclusive(session_dir / "production" / name, raw)
    issue_marker_sha = recorder.marker(
        "controller.production.b1_issue.flush",
        ISSUE_MS,
        arguments={"ledger_receipt_sha256": issue_ledger_sha},
        result={
            "artifact_sha256": sha256(issue_raw),
            "pending_vehicle_is_deferred": True,
        },
    )

    departure_time_ms = 1_560_500
    _step_to(connection, recorder, departure_time_ms)
    departure_ledger, departure_ledger_sha = _ledger(
        connection,
        recorder,
        departure_time_ms,
        cumulative,
        cumulative_arrived,
        {PENDING_ID},
    )
    if departure_ledger["departed_step_ids"] != [PENDING_ID] or departure_ledger["active_ids"] != [
        PENDING_ID
    ]:
        raise CollectionError("production deferred departure ledger differs")
    vehicle_record = _production_vehicle_record(
        connection,
        recorder,
        departure_time_ms,
        PENDING_ID,
        expected_route=list(ROUTES["LU_VIA_X1"]),
    )
    departure_receipt_raw = canonical_json(
        {
            "schema_version": controller.B1_DEPARTURE_SCHEMA,
            "time_ms": departure_time_ms,
            "vehicle_record": vehicle_record,
        }
    )
    deferred_raw = controller.build_b1_deferred_departure_record(
        contract_raw,
        bundle_raw,
        signal_raw,
        issue_raw,
        departure_receipt_raw,
        decision_ledger_raw,
    ).canonical_json_bytes
    deferred_payload = _strict_object(
        json.loads(deferred_raw),
        name="production B1 deferred decision",
    )
    decision = _strict_object(
        deferred_payload.get("decision_record"),
        name="production deferred decision record",
    )
    target_route = decision.get("new_route_edge_ids")
    if (
        deferred_payload.get("eligible") is not True
        or decision.get("vehicle_id") != PENDING_ID
        or decision.get("mutator_required") is not True
        or target_route != list(ROUTES["LU_VIA_X2"])
    ):
        raise CollectionError("production deferred decision is not the frozen mutation")
    _write_exclusive(
        session_dir / "production" / "departure_receipt.json",
        departure_receipt_raw,
    )
    _write_exclusive(
        session_dir / "production" / "deferred_decision.json",
        deferred_raw,
    )
    deferred_marker_sha = recorder.marker(
        "controller.production.b1_deferred_decision.flush",
        departure_time_ms,
        arguments={
            "departure_ledger_receipt_sha256": departure_ledger_sha,
            "issue_marker_sha256": issue_marker_sha,
        },
        result={
            "artifact_sha256": sha256(deferred_raw),
            "mutator_required": True,
            "target_edge_ids": target_route,
            "vehicle_id": PENDING_ID,
        },
    )
    _call(
        recorder,
        "traci.vehicle.setRoute",
        departure_time_ms,
        connection.vehicle.setRoute,
        PENDING_ID,
        target_route,
    )
    readback = _sorted_route(
        _call(
            recorder,
            "traci.vehicle.getRoute",
            departure_time_ms,
            connection.vehicle.getRoute,
            PENDING_ID,
        ),
        name="production deferred post-mutation route",
    )
    if readback != target_route:
        raise CollectionError("production-driven post-departure route readback differs")
    mutation_sha = recorder.marker(
        "controller.production.post_departure_mutation.flush",
        departure_time_ms,
        arguments={"deferred_decision_marker_sha256": deferred_marker_sha},
        result={
            "departure_ledger_receipt_sha256": departure_ledger_sha,
            "readback_edge_ids": readback,
            "set_route_edge_ids": target_route,
            "vehicle_id": PENDING_ID,
        },
    )
    return {"production_post_departure_mutation_receipt_sha256": mutation_sha}


def _sorted_route(value: object, *, name: str) -> list[str]:
    if not isinstance(value, list | tuple) or any(type(item) is not str for item in value):
        raise CollectionError(f"{name} is not an edge-ID sequence")
    return list(value)


def _collapsed(values: Sequence[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        if not result or result[-1] != value:
            result.append(value)
    return result


def _internal_road_between(from_edge: str, to_edge: str) -> str:
    matches = [
        road_id
        for road_id, adjacency in INTERNAL_ADJACENCY.items()
        if adjacency == (from_edge, to_edge)
    ]
    if len(matches) != 1:
        raise CollectionError("frozen external-edge pair lacks one internal-road authority")
    return matches[0]


def _route_road_sequence(route_id: str) -> tuple[str, ...]:
    edges = ROUTES[route_id]
    result: list[str] = [edges[0]]
    for from_edge, to_edge in zip(edges, edges[1:], strict=False):
        result.extend((_internal_road_between(from_edge, to_edge), to_edge))
    return tuple(result)


def _validate_collected_route_progression(
    route_id: str,
    state_history: Sequence[tuple[int, str, str, float, float]],
) -> tuple[list[str], list[str]]:
    if not state_history:
        raise CollectionError("DB-SV11 route has no active state history")
    expected_roads = list(_route_road_sequence(route_id))
    observed_roads = [row[1] for row in state_history]
    if _collapsed(observed_roads) != expected_roads:
        raise CollectionError("DB-SV11 omits, repeats, or jumps a required road segment")
    lanes_by_road: dict[str, list[str]] = {road_id: [] for road_id in expected_roads}
    lengths_by_road: dict[str, list[float]] = {road_id: [] for road_id in expected_roads}
    for _, road_id, lane_id, _, lane_length in state_history:
        lanes_by_road[road_id].append(lane_id)
        lengths_by_road[road_id].append(lane_length)
        if road_id.startswith(":") and lane_id != INTERNAL_LANE_BY_ROAD[road_id]:
            raise CollectionError("DB-SV11 internal road uses a non-authoritative lane")
    edges = ROUTES[route_id]
    for from_edge, to_edge in zip(edges, edges[1:], strict=False):
        internal_road = _internal_road_between(from_edge, to_edge)
        from_lane, to_lane = MOVEMENT_LANES_BY_INTERNAL_ROAD[internal_road]
        if (
            not lanes_by_road[internal_road]
            or lanes_by_road[from_edge][-1] != from_lane
            or lanes_by_road[to_edge][0] != to_lane
        ):
            raise CollectionError("DB-SV11 external/internal movement-lane binding differs")
    segment_lengths: dict[str, float] = {}
    for road_id, values in lengths_by_road.items():
        if not values or any(value.hex() != values[0].hex() for value in values):
            raise CollectionError("DB-SV11 observed segment lane lengths differ")
        segment_lengths[road_id] = values[0]
    upper = math.nextafter(MAX_STEP_DISPLACEMENT_M, math.inf)
    if any(
        segment_lengths[road_id] <= upper for road_id in expected_roads if road_id.startswith(":")
    ):
        raise CollectionError("DB-SV11 internal road is too short for guaranteed observation")
    segment_starts: dict[str, float] = {}
    total_length = 0.0
    for road_id in expected_roads:
        segment_starts[road_id] = total_length
        total_length += segment_lengths[road_id]
    progress = [
        segment_starts[road_id] + lane_position for _, road_id, _, lane_position, _ in state_history
    ]
    if progress[0] < 0.0 or progress[0] > upper:
        raise CollectionError("DB-SV11 first active state is unreachable from route origin")
    for previous, current in zip(progress, progress[1:], strict=False):
        displacement = current - previous
        if displacement < 0.0 or displacement > upper:
            raise CollectionError("DB-SV11 per-step global progress is nonphysical")
    remaining = total_length - progress[-1]
    if remaining <= 0.0 or remaining > upper:
        raise CollectionError("DB-SV11 arrival is unreachable from the last active state")
    return expected_roads, [road_id for road_id in expected_roads if road_id.startswith(":")]


def run_route_completion_session(
    connection: object,
    recorder: TraceRecorder,
    route_id: str,
) -> dict[str, object]:
    """Collect one isolated exact-route completion for DB-SV11."""

    if route_id not in ROUTES:
        raise CollectionError("route session has an unknown frozen route")
    vehicle_id = f"dbsv_route_{route_id}"
    expected_route = list(ROUTES[route_id])
    cumulative: set[str] = set()
    cumulative_arrived: set[str] = set()
    all_departed: list[str] = []
    all_arrived: list[str] = []
    external_roads: list[str] = []
    internal_roads: list[str] = []
    event_lanes: list[str] = []
    state_history: list[tuple[int, str, str, float, float]] = []
    first_ledger: dict[str, list[str]] | None = None
    previously_active = False
    previous_route_index = -1
    terminal_time_ms: int | None = None

    for time_ms in range(STEP_MS, 600_000 + STEP_MS, STEP_MS):
        _step_to(connection, recorder, time_ms)
        ledger, ledger_sha = _ledger(
            connection,
            recorder,
            time_ms,
            cumulative,
            cumulative_arrived,
            {vehicle_id},
        )
        if first_ledger is None:
            first_ledger = ledger
        all_departed.extend(ledger["departed_step_ids"])
        all_arrived.extend(ledger["arrived_step_ids"])
        starting = _sorted_ids(
            _call(
                recorder,
                "traci.simulation.getStartingTeleportIDList",
                time_ms,
                connection.simulation.getStartingTeleportIDList,
            ),
            name="starting teleport IDs",
        )
        ending = _sorted_ids(
            _call(
                recorder,
                "traci.simulation.getEndingTeleportIDList",
                time_ms,
                connection.simulation.getEndingTeleportIDList,
            ),
            name="ending teleport IDs",
        )
        if starting or ending:
            raise CollectionError("DB-SV11 observed a teleport")
        active = vehicle_id in ledger["active_ids"]
        if previously_active and not active and vehicle_id not in ledger["arrived_step_ids"]:
            raise CollectionError("DB-SV11 vehicle disappeared without an arrival receipt")
        if active:
            road_id = _call(
                recorder,
                "traci.vehicle.getRoadID",
                time_ms,
                connection.vehicle.getRoadID,
                vehicle_id,
            )
            lane_id = _call(
                recorder,
                "traci.vehicle.getLaneID",
                time_ms,
                connection.vehicle.getLaneID,
                vehicle_id,
            )
            route_index = _call(
                recorder,
                "traci.vehicle.getRouteIndex",
                time_ms,
                connection.vehicle.getRouteIndex,
                vehicle_id,
            )
            lane_position = _call(
                recorder,
                "traci.vehicle.getLanePosition",
                time_ms,
                connection.vehicle.getLanePosition,
                vehicle_id,
            )
            lane_length = _call(
                recorder,
                "traci.lane.getLength",
                time_ms,
                connection.lane.getLength,
                lane_id,
            )
            route_readback = _sorted_route(
                _call(
                    recorder,
                    "traci.vehicle.getRoute",
                    time_ms,
                    connection.vehicle.getRoute,
                    vehicle_id,
                ),
                name="route session readback",
            )
            if (
                type(road_id) is not str
                or type(lane_id) is not str
                or type(route_index) is not int
                or type(lane_position) is not float
                or type(lane_length) is not float
                or not math.isfinite(lane_position)
                or not math.isfinite(lane_length)
                or lane_position < 0.0
                or lane_length <= 0.0
                or lane_position >= lane_length
                or route_readback != expected_route
                or not 0 <= route_index < len(expected_route)
                or route_index < previous_route_index
            ):
                raise CollectionError("DB-SV11 active vehicle readback differs")
            if road_id.startswith(":"):
                if (
                    INTERNAL_LANE_BY_ROAD.get(road_id) != lane_id
                    or route_index >= len(expected_route) - 1
                    or tuple(expected_route[route_index : route_index + 2])
                    != INTERNAL_ADJACENCY.get(road_id)
                ):
                    raise CollectionError("DB-SV11 internal road/lane is outside authority")
                internal_roads.append(road_id)
            elif (
                road_id not in EXTERNAL_LANES
                or lane_id not in EXTERNAL_LANES[road_id]
                or road_id != expected_route[route_index]
            ):
                raise CollectionError("DB-SV11 external road/lane/routeIndex differs")
            else:
                external_roads.append(road_id)
            if road_id == "u_c":
                if lane_id not in ("u_c_0", "u_c_1"):
                    raise CollectionError("DB-SV11 u_c lane is outside the frozen pair")
                event_lanes.append(lane_id)
            state_history.append((time_ms, road_id, lane_id, lane_position, lane_length))
            previous_route_index = route_index
            recorder.marker(
                "controller.route_state.flush",
                time_ms,
                arguments={"route_id": route_id, "vehicle_id": vehicle_id},
                result={
                    "lane_id": lane_id,
                    "lane_length_binary64": lane_length.hex(),
                    "lane_position_binary64": lane_position.hex(),
                    "ledger_receipt_sha256": ledger_sha,
                    "road_id": road_id,
                    "route_edge_ids": route_readback,
                    "route_index": route_index,
                },
            )
        previously_active = active
        if vehicle_id in ledger["arrived_step_ids"]:
            terminal_time_ms = time_ms
            break

    collapsed_roads = _collapsed(external_roads)
    collapsed_internal_roads = _collapsed(internal_roads)
    collapsed_lanes = _collapsed(event_lanes)
    _, expected_internal_roads = _validate_collected_route_progression(
        route_id,
        state_history,
    )
    if (
        terminal_time_ms is None
        or first_ledger is None
        or first_ledger["departed_step_ids"] != [vehicle_id]
        or all_departed != [vehicle_id]
        or all_arrived != [vehicle_id]
        or collapsed_roads != expected_route
        or collapsed_internal_roads != expected_internal_roads
        or not collapsed_roads
        or collapsed_roads[-1] != expected_route[-1]
    ):
        raise CollectionError("DB-SV11 exact route completion differs")
    expected_transition = EVENT_LANE_TRANSITIONS[route_id]
    if expected_transition:
        if (
            len(event_lanes) < 2
            or event_lanes[0] != expected_transition[0]
            or event_lanes[-1] != expected_transition[-1]
            or (
                expected_transition[0] != expected_transition[-1]
                and collapsed_lanes != list(expected_transition)
            )
            or (
                expected_transition[0] == expected_transition[-1]
                and collapsed_lanes != [expected_transition[0]]
            )
        ):
            raise CollectionError("DB-SV11 complete frozen u_c lane transition differs")
    terminal_sha = recorder.marker(
        "controller.route_terminal.flush",
        terminal_time_ms,
        arguments={"route_id": route_id, "vehicle_id": vehicle_id},
        result={
            "arrived_count": 1,
            "collapsed_event_lane_ids": collapsed_lanes,
            "collapsed_external_edge_ids": collapsed_roads,
            "collapsed_internal_road_ids": collapsed_internal_roads,
            "departed_count": 1,
            "expected_edge_ids": expected_route,
            "rejection_count": 0,
            "route_error_count": 0,
            "stuck_count": 0,
            "teleport_count": 0,
            "terminal_time_ms": terminal_time_ms,
            "unexpected_removal_count": 0,
        },
    )
    return {
        "route_id": route_id,
        "route_terminal_receipt_sha256": terminal_sha,
        "terminal_time_ms": terminal_time_ms,
    }


def run_event_and_golden_order_session(
    connection: object,
    recorder: TraceRecorder,
    production: Mapping[str, object],
    session_dir: Path,
) -> dict[str, object]:
    """Run production adapter/controller paths at both frozen boundaries."""

    controller = production["controller"]
    event_adapter = production["event_adapter"]
    event_schedule = production["event_schedule"]
    contract_raw = production["behaviour_contract_raw"]
    bundle_raw = production["bundle_raw"]
    if not all(type(value) is bytes for value in (contract_raw, bundle_raw)):
        raise CollectionError("production controller inputs are not exact bytes")
    bundle = _strict_object(json.loads(bundle_raw), name="production demand bundle")
    plans = [row for row in bundle["planned_vehicle_records"] if row["vehicle_id"] == CANARY_ID]
    if (
        len(plans) != 1
        or plans[0]["depart_time_ms"] != ISSUE_MS
        or plans[0]["initial_route_id"] != "UU_DIRECT"
    ):
        raise CollectionError("frozen production canary plan differs")

    observed_time = _call(
        recorder,
        "traci.simulation.getTime",
        0,
        connection.simulation.getTime,
    )
    if type(observed_time) is not float or observed_time != 0.0:
        raise CollectionError("event/golden session did not start at exact zero")
    baseline_lanes = []
    baseline_rows: list[dict[str, object]] = []
    for lane_id in ("u_c_0", "u_c_1"):
        allowed = tuple(
            _sorted_ids(
                _call(
                    recorder,
                    "traci.lane.getAllowed",
                    0,
                    connection.lane.getAllowed,
                    lane_id,
                ),
                name=f"{lane_id} baseline allowed classes",
            )
        )
        disallowed = tuple(
            _sorted_ids(
                _call(
                    recorder,
                    "traci.lane.getDisallowed",
                    0,
                    connection.lane.getDisallowed,
                    lane_id,
                ),
                name=f"{lane_id} baseline disallowed classes",
            )
        )
        max_speed = _call(
            recorder,
            "traci.lane.getMaxSpeed",
            0,
            connection.lane.getMaxSpeed,
            lane_id,
        )
        if type(max_speed) is not float or not math.isfinite(max_speed) or max_speed <= 0.0:
            raise CollectionError("baseline lane max speed is invalid")
        baseline_lanes.append(
            event_schedule.BaselineLaneState(
                lane_id,
                allowed,
                disallowed,
                max_speed,
            )
        )
        baseline_rows.append(
            {
                "allowed_classes": list(allowed),
                "disallowed_classes": list(disallowed),
                "lane_id": lane_id,
                "max_speed_binary64": max_speed.hex(),
            }
        )
    baseline = event_schedule.BaselineSnapshot(tuple(baseline_lanes))
    baseline_raw = canonical_json(
        {
            "lane_rows": baseline_rows,
            "schema_version": "T2-DB-SV07-SV12-PRODUCTION-BASELINE-v0.1.0",
            "state_sha256": baseline.state_sha256,
        }
    )
    _write_exclusive(session_dir / "production" / "event_baseline.json", baseline_raw)
    baseline_marker_sha = recorder.marker(
        "controller.production.event_baseline.flush",
        0,
        arguments={"lane_ids": ["u_c_0", "u_c_1"]},
        result={
            "artifact_sha256": sha256(baseline_raw),
            "state_sha256": baseline.state_sha256,
        },
    )

    cumulative: set[str] = set()
    cumulative_arrived: set[str] = set()
    b2_sample_rows: list[dict[str, object]] = []
    _step_to(connection, recorder, 1_439_500)
    initial_ledger, _ = _ledger(
        connection,
        recorder,
        1_439_500,
        cumulative,
        cumulative_arrived,
        {CANARY_ID},
    )
    if any(initial_ledger.values()):
        raise CollectionError("event/golden pre-issue ledger is not empty")
    lane_state_marker_sha = ""
    boundary_sample_marker_sha = ""
    event_adapter_marker_sha = ""
    for time_ms in range(1_440_000, ISSUE_MS + STEP_MS, STEP_MS):
        _step_to(connection, recorder, time_ms)
        ledger, ledger_sha = _ledger(
            connection,
            recorder,
            time_ms,
            cumulative,
            cumulative_arrived,
            {CANARY_ID},
        )
        if time_ms < ISSUE_MS and any(ledger.values()):
            raise CollectionError("event/golden pre-issue ledger is not empty")
        if time_ms < EVENT_MS and time_ms % 5_000 == 0:
            for edge_id in FROZEN_EDGES:
                count, _speed = _edge_sample(
                    connection,
                    recorder,
                    edge_id=edge_id,
                    time_ms=time_ms,
                )
                if count != 0:
                    raise CollectionError("pre-event B2 micro-window is not empty")
                b2_sample_rows.append(
                    {
                        "edge_id": edge_id,
                        "mean_speed_mps_decimal": None,
                        "sample_time_ms": time_ms,
                        "vehicle_count": 0,
                    }
                )
        if time_ms == EVENT_MS:
            if CANARY_ID in ledger["cumulative_departed_ids"]:
                raise CollectionError("1560 canary departed before the event boundary")
            boundary_rows: list[dict[str, object]] = []
            for edge_id in FROZEN_EDGES:
                count, speed = _edge_sample(
                    connection,
                    recorder,
                    edge_id=edge_id,
                    time_ms=time_ms,
                )
                boundary_rows.append({"count": count, "edge_id": edge_id, "raw_mean_speed": speed})
            if any(row["count"] != 0 for row in boundary_rows):
                raise CollectionError("event-boundary completed interval is not empty")
            boundary_sample_marker_sha = recorder.marker(
                "controller.edge_samples.flush",
                EVENT_MS,
                arguments={"sample_time_ms": EVENT_MS},
                result={
                    "completed_interval_ms": [EVENT_MS - STEP_MS, EVENT_MS],
                    "edge_rows": boundary_rows,
                    "ledger_receipt_sha256": ledger_sha,
                },
            )
            audit_sink = _AdapterAuditSink(session_dir / "production" / "event_adapter_audit.jsonl")
            try:
                adapter_result = event_adapter.execute_boundary(
                    _ProductionBoundaryPort(connection, recorder, EVENT_MS),
                    audit_sink,
                    baseline,
                    contract_sha256=(
                        "e717f076bada5bd79095ee0b63cdc6c41eadcc5e415dbcc98391e91ee73c0ca0"
                    ),
                    pair_member=event_schedule.PairMember.EVENT,
                    severity=event_schedule.Severity.PARTIAL_ONE_OF_TWO_LANES,
                    time_ms=EVENT_MS,
                    active_passenger_vehicle_ids=(),
                )
                adapter_audit_raw = audit_sink.raw
            finally:
                audit_sink.close()
            disallowed_lanes = sorted(
                state.lane_id
                for state in adapter_result.observed_lane_states
                if not state.passenger_effectively_allowed
            )
            if disallowed_lanes != ["u_c_1"]:
                raise CollectionError("production event adapter lane state differs")
            lane_state_raw = canonical_json(
                {
                    "receipts": [
                        {
                            "observed_time_ms": EVENT_MS,
                            "passenger_disallowed_lane_ids": disallowed_lanes,
                        }
                    ],
                    "schema_version": controller.LANE_STATE_SCHEMA,
                }
            )
            _write_exclusive(
                session_dir / "production" / "b2_lane_state_receipts.json",
                lane_state_raw,
            )
            event_adapter_marker_sha = recorder.marker(
                "controller.production.event_adapter.flush",
                EVENT_MS,
                arguments={
                    "baseline_marker_sha256": baseline_marker_sha,
                    "severity_id": "PARTIAL_ONE_OF_TWO_LANES",
                },
                result={
                    "adapter_audit_record_count": adapter_result.audit_record_count,
                    "adapter_audit_sha256": sha256(adapter_audit_raw),
                    "lane_state_artifact_sha256": sha256(lane_state_raw),
                    "plan_sha256": adapter_result.plan_sha256,
                },
            )
            lane_state_marker_sha = recorder.marker(
                "controller.production.lane_state.flush",
                EVENT_MS,
                arguments={"observed_time_ms": EVENT_MS},
                result={
                    "event_adapter_receipt_sha256": event_adapter_marker_sha,
                    "lane_state_artifact_sha256": sha256(lane_state_raw),
                    "passenger_disallowed_lane_ids": disallowed_lanes,
                },
            )
        if time_ms == ISSUE_MS:
            if ledger != {
                "active_ids": [CANARY_ID],
                "arrived_step_ids": [],
                "cumulative_departed_ids": [CANARY_ID],
                "departed_step_ids": [CANARY_ID],
            }:
                raise CollectionError("1560 canary is not active before production classification")
            vehicle_record = _production_vehicle_record(
                connection,
                recorder,
                time_ms,
                CANARY_ID,
                expected_route=list(ROUTES["UU_DIRECT"]),
            )
            ledger_raw = canonical_json(
                {
                    "active_vehicle_records": [vehicle_record],
                    "cumulative_departed_vehicle_ids": [CANARY_ID],
                    "schema_version": controller.VEHICLE_LEDGER_SCHEMA,
                    "time_ms": ISSUE_MS,
                }
            )
            signal_raw = canonical_json(
                {
                    "arm_id": "EVENT",
                    "observed_time_ms": EVENT_MS,
                    "passenger_disallowed_lane_ids": ["u_c_1"],
                    "schema_version": controller.SIGNAL_SCHEMA,
                    "severity_id": "PARTIAL_ONE_OF_TWO_LANES",
                    "signal": "INCIDENT_REGISTERED",
                }
            )
            decision_ledger_raw = controller.build_decision_ledger(
                contract_raw,
                bundle_raw,
                [],
            ).canonical_json_bytes
            b2_samples_raw = canonical_json(
                {
                    "samples": b2_sample_rows,
                    "schema_version": controller.SAMPLE_SCHEMA,
                }
            )
            if len(b2_sample_rows) != 120:
                raise CollectionError("production B2 window does not contain 120 rows")
            initial_epoch_raw = controller.build_initial_b2_epoch(
                contract_raw,
                bundle_raw,
            ).canonical_json_bytes
            lane_state_raw = (
                session_dir / "production" / "b2_lane_state_receipts.json"
            ).read_bytes()
            b2_epoch_raw = controller.build_b2_epoch(
                contract_raw,
                bundle_raw,
                initial_epoch_raw,
                b2_samples_raw,
                lane_state_raw,
                ISSUE_MS,
            ).canonical_json_bytes
            b1_raw = controller.build_b1_issue_record(
                contract_raw,
                bundle_raw,
                signal_raw,
                ledger_raw,
                decision_ledger_raw,
            ).canonical_json_bytes
            b2_decisions_raw = controller.build_b2_active_decisions(
                contract_raw,
                bundle_raw,
                b2_epoch_raw,
                ledger_raw,
                decision_ledger_raw,
            ).canonical_json_bytes
            production_files = {
                "b1_issue_record.json": b1_raw,
                "b1_signal_receipt.json": signal_raw,
                "b2_active_decisions.json": b2_decisions_raw,
                "b2_epoch.json": b2_epoch_raw,
                "b2_initial_epoch.json": initial_epoch_raw,
                "b2_sample_receipt.json": b2_samples_raw,
                "decision_ledger.json": decision_ledger_raw,
                "vehicle_ledger_1560000.json": ledger_raw,
            }
            for name, raw in production_files.items():
                _write_exclusive(session_dir / "production" / name, raw)
            b2_epoch_payload = _strict_object(
                json.loads(b2_epoch_raw),
                name="production B2 epoch",
            )
            if b2_epoch_payload[
                "selected_availability_observed_time_ms"
            ] != EVENT_MS or b2_epoch_payload["availability_receipt_sha256"] != sha256(
                lane_state_raw
            ):
                raise CollectionError("production B2 did not select the flushed lane receipt")
            availability_sha = recorder.marker(
                "controller.production.b2_epoch.flush",
                ISSUE_MS,
                arguments={
                    "lane_state_marker_sha256": lane_state_marker_sha,
                    "update_time_ms": ISSUE_MS,
                },
                result={
                    "artifact_sha256": sha256(b2_epoch_raw),
                    "lane_state_artifact_sha256": sha256(lane_state_raw),
                    "selected_observed_time_ms": EVENT_MS,
                },
            )
            b1_payload = _strict_object(json.loads(b1_raw), name="production B1 issue")
            b2_payload = _strict_object(
                json.loads(b2_decisions_raw),
                name="production B2 active decisions",
            )
            _require_production_active_not_deferred(b1_payload, CANARY_ID, "B1")
            _require_production_active_not_deferred(b2_payload, CANARY_ID, "B2")
            b1_sha = recorder.marker(
                "controller.production.b1_issue.flush",
                ISSUE_MS,
                arguments={"ledger_receipt_sha256": ledger_sha},
                result={
                    "artifact_sha256": sha256(b1_raw),
                    "deferred_contains_canary": False,
                    "eligible_canary": True,
                },
            )
            b2_sha = recorder.marker(
                "controller.production.b2_active_decisions.flush",
                ISSUE_MS,
                arguments={
                    "availability_receipt_sha256": availability_sha,
                    "ledger_receipt_sha256": ledger_sha,
                },
                result={
                    "artifact_sha256": sha256(b2_decisions_raw),
                    "deferred_contains_canary": False,
                    "eligible_canary": True,
                },
            )
            return {
                "b1_production_receipt_sha256": b1_sha,
                "b2_production_receipt_sha256": b2_sha,
                "boundary_sample_receipt_sha256": boundary_sample_marker_sha,
                "event_adapter_receipt_sha256": event_adapter_marker_sha,
                "lane_state_receipt_sha256": lane_state_marker_sha,
                "production_availability_receipt_sha256": availability_sha,
            }
    raise CollectionError("event/golden loop ended without the issue-time production records")


def _production_vehicle_record(
    connection: object,
    recorder: TraceRecorder,
    time_ms: int,
    vehicle_id: str,
    *,
    expected_route: list[str],
) -> dict[str, object]:
    road_id = _call(
        recorder,
        "traci.vehicle.getRoadID",
        time_ms,
        connection.vehicle.getRoadID,
        vehicle_id,
    )
    lane_id = _call(
        recorder,
        "traci.vehicle.getLaneID",
        time_ms,
        connection.vehicle.getLaneID,
        vehicle_id,
    )
    route_index = _call(
        recorder,
        "traci.vehicle.getRouteIndex",
        time_ms,
        connection.vehicle.getRouteIndex,
        vehicle_id,
    )
    lane_position = _call(
        recorder,
        "traci.vehicle.getLanePosition",
        time_ms,
        connection.vehicle.getLanePosition,
        vehicle_id,
    )
    route = _sorted_route(
        _call(
            recorder,
            "traci.vehicle.getRoute",
            time_ms,
            connection.vehicle.getRoute,
            vehicle_id,
        ),
        name="production active route",
    )
    if (
        type(road_id) is not str
        or type(lane_id) is not str
        or type(route_index) is not int
        or type(lane_position) is not float
        or not math.isfinite(lane_position)
        or lane_position < 0.0
        or route != expected_route
        or not 0 <= route_index < len(expected_route)
        or road_id != expected_route[route_index]
        or road_id not in EXTERNAL_LANES
        or lane_id not in EXTERNAL_LANES[road_id]
        or lane_position >= 500.0
    ):
        raise CollectionError("production vehicle state is invalid")
    return {
        "current_route_edge_ids": route,
        "lane_id": lane_id,
        "lane_position_um": round(lane_position * 1_000_000),
        "road_id": road_id,
        "route_index": route_index,
        "vehicle_id": vehicle_id,
    }


def _require_production_active_not_deferred(
    payload: Mapping[str, Any],
    vehicle_id: str,
    behaviour_id: str,
) -> None:
    if payload.get("behaviour_id") != behaviour_id:
        raise CollectionError("production classification behaviour identity differs")
    deferred = payload.get("deferred_vehicle_ids")
    eligibility = payload.get("active_eligibility_records")
    if type(deferred) is not list or type(eligibility) is not list:
        raise CollectionError("production classification partitions are absent")
    rows = [row for row in eligibility if type(row) is dict and row.get("vehicle_id") == vehicle_id]
    if len(rows) != 1 or rows[0].get("eligible") is not True or vehicle_id in deferred:
        raise CollectionError("production controller classified the issue canary incorrectly")


def _route_xml(route_id: str, vehicle_id: str, depart_seconds: str) -> bytes:
    if route_id not in ROUTES:
        raise CollectionError("route XML requests an unknown route")
    _strict_id(vehicle_id, name="vehicle_id")
    if not re.fullmatch(r"(?:0|2|1560)\.00", depart_seconds):
        raise CollectionError("microcase departure decimal is not frozen")
    edges = " ".join(ROUTES[route_id])
    text = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<routes>\n"
        '  <vType id="passenger_micro" vClass="passenger" length="5.00" '
        'minGap="2.50" maxSpeed="13.89" accel="2.60" decel="4.50" '
        'emergencyDecel="9.00" tau="1.00" sigma="0.00"/>\n'
        f'  <route id="{route_id}" edges="{edges}"/>\n'
        f'  <vehicle id="{vehicle_id}" type="passenger_micro" route="{route_id}" '
        f'depart="{depart_seconds}" departLane="best" departPos="base" '
        'departSpeed="0.00" arrivalLane="current" arrivalPos="max" '
        'arrivalSpeed="current"/>\n'
        "</routes>\n"
    )
    return text.encode("utf-8")


def _session_route_xml(session_id: str) -> bytes:
    if session_id == "SV07_08_PREVIOUS_STEP_EMPTY_EDGE":
        return _route_xml("LL_DIRECT", PREVIOUS_STEP_ID, "0.00")
    if session_id == "SV10_PENDING_MUTATION":
        return _pending_route_xml()
    if session_id.startswith("SV11_ROUTE_"):
        route_id = session_id.removeprefix("SV11_ROUTE_")
        return _route_xml(route_id, f"dbsv_route_{route_id}", "0.00")
    if session_id == "SV09_12_EVENT_AND_GOLDEN_ORDER":
        return _event_route_xml()
    raise CollectionError("unknown micro-session ID")


def _event_route_xml() -> bytes:
    return (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b"<routes>\n"
        b'  <vType id="passenger_v1" vClass="passenger" carFollowModel="Krauss" '
        b'length="5.00" minGap="2.50" maxSpeed="13.89" accel="2.60" '
        b'decel="4.50" emergencyDecel="9.00" tau="1.00" sigma="0.00" '
        b'speedFactor="1.00" speedDev="0.00"/>\n'
        b'  <route id="UU_DIRECT" edges="u_w u_c u_e"/>\n'
        b'  <vehicle id="veh_U_0315" type="passenger_v1" route="UU_DIRECT" '
        b'depart="1560.0" departLane="best" departPos="base" departSpeed="max" '
        b'arrivalLane="current" arrivalPos="max" arrivalSpeed="current"/>\n'
        b"</routes>\n"
    )


def _pending_route_xml() -> bytes:
    return (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b"<routes>\n"
        b'  <vType id="passenger_v1" vClass="passenger" carFollowModel="Krauss" '
        b'length="5.00" minGap="2.50" maxSpeed="13.89" accel="2.60" '
        b'decel="4.50" emergencyDecel="9.00" tau="1.00" sigma="0.00" '
        b'speedFactor="1.00" speedDev="0.00"/>\n'
        b'  <route id="LU_VIA_X1" edges="l_w x1_up u_c u_e"/>\n'
        b'  <vehicle id="veh_L_0315" type="passenger_v1" route="LU_VIA_X1" '
        b'depart="1560.5" departLane="best" departPos="base" departSpeed="max" '
        b'arrivalLane="current" arrivalPos="max" arrivalSpeed="current"/>\n'
        b"</routes>\n"
    )


def _dispatch_session(
    session_id: str,
    connection: object,
    recorder: TraceRecorder,
    production: Mapping[str, object],
    session_dir: Path,
) -> dict[str, object]:
    if session_id == "SV07_08_PREVIOUS_STEP_EMPTY_EDGE":
        return run_previous_step_and_empty_edge_session(
            connection,
            recorder,
            production["controller"],
        )
    if session_id == "SV10_PENDING_MUTATION":
        return run_pending_mutation_session(
            connection,
            recorder,
            production,
            session_dir,
        )
    if session_id.startswith("SV11_ROUTE_"):
        return run_route_completion_session(
            connection,
            recorder,
            session_id.removeprefix("SV11_ROUTE_"),
        )
    if session_id == "SV09_12_EVENT_AND_GOLDEN_ORDER":
        return run_event_and_golden_order_session(
            connection,
            recorder,
            production,
            session_dir,
        )
    raise CollectionError("unknown micro-session ID")


def _session_end_seconds(session_id: str) -> str:
    return (
        "1600"
        if session_id in {"SV10_PENDING_MUTATION", "SV09_12_EVENT_AND_GOLDEN_ORDER"}
        else "600"
    )


def _frozen_command_tail(session_id: str) -> list[str]:
    return [
        "--begin",
        "0",
        "--end",
        _session_end_seconds(session_id),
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
    ]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    if type(port) is not int or not 1024 <= port <= 65535:
        raise CollectionError("failed to allocate a loopback TCP port")
    return port


def _process_start_ticks(pid: int) -> int:
    try:
        fields = Path(f"/proc/{pid}/stat").read_text(encoding="ascii").split()
        value = int(fields[21])
    except (OSError, UnicodeError, ValueError, IndexError) as error:
        raise CollectionError("cannot bind the owned SUMO process start ticks") from error
    if value <= 0:
        raise CollectionError("owned SUMO process start ticks are invalid")
    return value


def _file_identity(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    return {
        "byte_count": len(raw),
        "path": str(path.resolve()),
        "sha256": sha256(raw),
    }


def _context(
    *,
    collector_sha256: str,
    contract_sha256: str,
    network_sha256: str,
    role_id: str,
    run_id: str,
    runtime_attestation_sha256: str,
    session_id: str,
    source_commit: str,
    tls_evidence_sha256: str,
) -> dict[str, object]:
    return {
        "collector_sha256": collector_sha256,
        "contract_sha256": contract_sha256,
        "domain_scope": DOMAIN_SCOPE,
        "network_sha256": network_sha256,
        "role_id": role_id,
        "run_id": run_id,
        "runtime_attestation_sha256": runtime_attestation_sha256,
        "schema_version": CONTEXT_SCHEMA_VERSION,
        "session_id": session_id,
        "source_commit": source_commit,
        "tls_evidence_sha256": tls_evidence_sha256,
    }


def _run_session(
    *,
    traci: object,
    session_id: str,
    session_dir: Path,
    sumo_binary: Path,
    network_path: Path,
    bindings: Mapping[str, str],
    production: Mapping[str, object],
) -> dict[str, object]:
    session_dir.mkdir(parents=False, exist_ok=False)
    route_path = session_dir / "microcase.rou.xml"
    logical_path = session_dir / "logical_trace.jsonl"
    native_path = session_dir / "native_traci_trace.py"
    _write_exclusive(route_path, _session_route_xml(session_id))
    port = _free_port()
    command = [
        str(sumo_binary),
        "-n",
        str(network_path),
        "-r",
        str(route_path),
        "--remote-port",
        str(port),
        *_frozen_command_tail(session_id),
    ]
    process: subprocess.Popen[bytes] | None = None
    connection: object | None = None
    recorder: TraceRecorder | None = None
    retry_stdout = io.StringIO()
    retry_stderr = io.StringIO()
    start_ticks: int | None = None
    summary: dict[str, object] | None = None
    process_stdout = b""
    process_stderr = b""
    return_code: int | None = None
    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(session_dir),
            close_fds=True,
        )
        start_ticks = _process_start_ticks(process.pid)
        with contextlib.redirect_stdout(retry_stdout), contextlib.redirect_stderr(retry_stderr):
            connection = traci.connect(
                port=port,
                numRetries=600,
                host="127.0.0.1",
                proc=process,
                waitBetweenRetries=0.1,
                label=None,
            )
        if process.poll() is not None:
            raise CollectionError("owned SUMO process exited during TraCI connection")
        bound_domains = tuple(getattr(connection, name) for name in BOUND_DOMAIN_NAMES)
        if any(getattr(domain, "_connection", None) is not connection for domain in bound_domains):
            raise CollectionError("TraCI domain is not bound to the owned connection")
        if connection.startTracing(str(native_path), True, bound_domains) is not True:
            raise CollectionError("official TraCI native tracing did not start")
        recorder = TraceRecorder(
            logical_path,
            _context(
                collector_sha256=bindings["collector_sha256"],
                contract_sha256=bindings["contract_sha256"],
                network_sha256=bindings["network_sha256"],
                role_id=bindings["role_id"],
                run_id=bindings["run_id"],
                runtime_attestation_sha256=bindings["runtime_attestation_sha256"],
                session_id=session_id,
                source_commit=bindings["source_commit"],
                tls_evidence_sha256=bindings["tls_evidence_sha256"],
            ),
        )
        summary = _dispatch_session(
            session_id,
            connection,
            recorder,
            production,
            session_dir,
        )
        recorder.close()
        connection.close(False)
        connection = None
        try:
            process_stdout, process_stderr = process.communicate(timeout=30)
        except subprocess.TimeoutExpired as error:
            raise CollectionError("owned SUMO process did not exit after TraCI close") from error
        return_code = process.returncode
        if return_code != 0:
            raise CollectionError("owned SUMO process returned nonzero")
        if process_stderr != b"":
            raise CollectionError("owned SUMO process stderr is not exact empty bytes")
        if len(process_stdout) > MAX_LOG_BYTES:
            raise CollectionError("SUMO stdout exceeds its bound")
        if not native_path.is_file() or native_path.stat().st_size > MAX_TRACE_BYTES:
            raise CollectionError("native TraCI trace is missing or exceeds its bound")
    finally:
        if recorder is not None:
            recorder.close()
        if connection is not None:
            with contextlib.suppress(BaseException):
                connection.close(False)
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                extra_stdout, extra_stderr = process.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                extra_stdout, extra_stderr = process.communicate(timeout=10)
            process_stdout += extra_stdout
            process_stderr += extra_stderr
            return_code = process.returncode

    if recorder is None or summary is None or process is None or start_ticks is None:
        raise CollectionError("successful session lacks its owned process/trace state")
    _write_exclusive(session_dir / "sumo_stdout.bin", process_stdout)
    _write_exclusive(session_dir / "sumo_stderr.bin", process_stderr)
    _write_exclusive(session_dir / "connect_stdout.bin", retry_stdout.getvalue().encode("utf-8"))
    _write_exclusive(session_dir / "connect_stderr.bin", retry_stderr.getvalue().encode("utf-8"))
    trace_raw = logical_path.read_bytes()
    native_raw = native_path.read_bytes()
    process_receipt = {
        "command": command,
        "connect_stderr_sha256": sha256((session_dir / "connect_stderr.bin").read_bytes()),
        "connect_stdout_sha256": sha256((session_dir / "connect_stdout.bin").read_bytes()),
        "logical_trace_byte_count": len(trace_raw),
        "logical_trace_call_count": recorder.call_count,
        "logical_trace_head_sha256": recorder.head_sha256,
        "logical_trace_record_count": recorder.record_count,
        "logical_trace_sha256": sha256(trace_raw),
        "native_trace_byte_count": len(native_raw),
        "native_trace_sha256": sha256(native_raw),
        "network_sha256": bindings["network_sha256"],
        "owned_process_pid": process.pid,
        "owned_process_start_ticks": start_ticks,
        "return_code": return_code,
        "route_xml_sha256": sha256(route_path.read_bytes()),
        "schema_version": PROCESS_SCHEMA_VERSION,
        "session_id": session_id,
        "simulation_step_call_count": sum(
            1
            for line in trace_raw.splitlines()
            if b'"operation":"traci.simulationStep"' in line and b'"phase":"INTENT"' in line
        ),
        "stderr_byte_count": len(process_stderr),
        "stderr_sha256": sha256(process_stderr),
        "stdout_byte_count": len(process_stdout),
        "stdout_sha256": sha256(process_stdout),
        "summary": summary,
    }
    _write_exclusive(session_dir / "process_receipt.json", canonical_json(process_receipt))
    return summary


def _authority_check(contract: Mapping[str, Any], root: Path) -> None:
    gates = contract.get("gates")
    formal = contract.get("formal_admission_policy")
    sampling = contract.get("sampling_semantics")
    if (
        contract.get("schema_version") != CONTRACT_SCHEMA_VERSION
        or contract.get("contract_id") != CONTRACT_SCHEMA_VERSION
        or contract.get("domain_scope") != DOMAIN_SCOPE
        or contract.get("status") != "DRAFT_NOT_RUN"
        or type(gates) is not list
        or [row.get("status") for row in gates if type(row) is dict] != ["NOT_RUN"] * 6
        or type(formal) is not dict
        or formal.get("formal_DB_SV07_through_DB_SV12_admission_passed") is not False
        or formal.get("gate_decision") != "HOLD"
        or type(sampling) is not dict
        or sampling.get("subscription_free_simulationStep_return") != "EXACT_EMPTY_LIST"
    ):
        raise CollectionError("contract schema or fixed-HOLD semantics differ")
    authorities = _strict_object(contract.get("authority_bindings"), name="authority bindings")
    for name, raw_record in authorities.items():
        record = _exact_keys(raw_record, {"byte_count", "path", "sha256"}, name=name)
        relative = record["path"]
        if type(relative) is not str or relative.startswith(("/", "\\")):
            raise CollectionError(f"{name} authority path is invalid")
        path = root / relative
        raw = path.read_bytes()
        if len(raw) != record["byte_count"] or sha256(raw) != record["sha256"]:
            raise CollectionError(f"{name} authority bytes differ")


def _tls_expected_source_sha256(root: Path, source_paths: Sequence[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for archive_path in source_paths:
        if not archive_path.startswith("source/"):
            raise CollectionError("TLS source path is outside the frozen source namespace")
        path = root / archive_path.removeprefix("source/")
        result[archive_path] = sha256(path.read_bytes())
    return result


def _sumo_attested_identity(attestation: Mapping[str, Any], sumo_binary: Path) -> None:
    rows = attestation.get("artifact_evidence")
    if type(rows) is not list:
        raise CollectionError("runtime attestation artifact evidence is absent")
    matches = [row for row in rows if type(row) is dict and row.get("component_id") == "SUMO"]
    if len(matches) != 1:
        raise CollectionError("runtime attestation lacks exactly one SUMO artifact")
    row = matches[0]
    identity = _file_identity(sumo_binary)
    if (
        row.get("realpath") != identity["path"]
        or row.get("final_sha256") != identity["sha256"]
        or row.get("final_byte_count") != identity["byte_count"]
    ):
        raise CollectionError("current SUMO executable differs from fresh runtime evidence")


def _verify_server_inputs(
    spec_raw: bytes,
    spec: Mapping[str, Any],
) -> tuple[dict[str, Any], object, dict[str, object]]:
    if not sys.platform.startswith("linux") or os.uname().machine != "x86_64":
        raise CollectionError("traffic collector is Linux x86_64 server-only")
    if os.environ.get(SERVER_ACK_NAME) != SERVER_ACK_VALUE:
        raise CollectionError("explicit server-only traffic acknowledgement is absent")
    expected_keys = {
        "compiled_network",
        "program_id",
        "role_id",
        "run_id",
        "runtime_attestation",
        "runtime_lock",
        "schema_version",
        "source_commit",
        "sumo_binary",
        "tls_evidence_archive",
        "tls_input_archive",
        "upstream_tls_run_id",
    }
    spec = _exact_keys(spec, expected_keys, name="server run spec")
    if spec_raw != canonical_json(spec) or spec["schema_version"] != SPEC_SCHEMA_VERSION:
        raise CollectionError("server run spec bytes/schema differ")
    role_id = _strict_id(spec["role_id"], name="role_id")
    if role_id not in REQUIRED_ROLES:
        raise CollectionError("server run spec role is outside the frozen pair")
    run_id = _strict_id(spec["run_id"], name="run_id")
    tls_run_id = _strict_id(spec["upstream_tls_run_id"], name="upstream TLS run_id")
    source_commit = _strict_commit(spec["source_commit"])
    program_id = spec["program_id"]
    if program_id not in PROGRAM_IDS:
        raise CollectionError("selected TLS program is not frozen")
    root = _repo_root()
    contract_path = root / CONTRACT_RELATIVE_PATH
    contract_raw, contract = _read_canonical_json(
        contract_path,
        name="DB-SV07--12 contract",
        maximum=1_000_000,
    )
    _authority_check(contract, root)
    paths = {
        key: _safe_absolute_file(spec[key], name=key)
        for key in (
            "compiled_network",
            "runtime_attestation",
            "runtime_lock",
            "sumo_binary",
            "tls_evidence_archive",
            "tls_input_archive",
        )
    }
    src_path = root / "src"
    if str(src_path) not in sys.path:
        sys.path.insert(0, str(src_path))
    from cascade_pinn.sumo import (
        behaviour_controller_v05,
        demand_v05,
        event_adapter,
        event_schedule,
        server_runtime_attestation_v05,
        tls_sv01_server_v05,
    )

    runtime_lock_raw = paths["runtime_lock"].read_bytes()
    runtime_attestation_raw = paths["runtime_attestation"].read_bytes()
    verified_runtime = server_runtime_attestation_v05.verify_server_runtime_attestation_bytes(
        runtime_lock_raw,
        runtime_attestation_raw,
    )
    if (
        not verified_runtime.is_server_capture
        or verified_runtime.role_id != role_id
        or verified_runtime.gate_statuses != tuple((gate_id, "PASS") for gate_id in RUNTIME_GATES)
    ):
        raise CollectionError("fresh runtime evidence is not a same-role SV01--SV04 PASS")
    tls_input_raw = paths["tls_input_archive"].read_bytes()
    tls_evidence_raw = paths["tls_evidence_archive"].read_bytes()
    tls_collector_sha = sha256((root / TLS_COLLECTOR_RELATIVE_PATH).read_bytes())
    verified_input = tls_sv01_server_v05.verify_tls_sv01_input_bundle_bytes(
        tls_input_raw,
        expected_collector_sha256=tls_collector_sha,
        expected_role_id=role_id,
        expected_run_id=tls_run_id,
        expected_source_commit=source_commit,
        expected_source_sha256=_tls_expected_source_sha256(
            root,
            tls_sv01_server_v05.SOURCE_PATHS,
        ),
    )
    verified_tls = tls_sv01_server_v05.verify_tls_sv01_role_evidence_bytes(
        tls_evidence_raw,
        verified_input,
    )
    if verified_tls.status != "PASS" or verified_tls.role_id != role_id:
        raise CollectionError("same-role TLS-SV01 evidence is not verified PASS")
    if (
        verified_input.files["runtime/runtime_lock.json"] != runtime_lock_raw
        or verified_input.files["runtime/runtime_attestation.json"] != runtime_attestation_raw
    ):
        raise CollectionError("runtime evidence differs between DB and TLS input bundles")
    network_sha = sha256(paths["compiled_network"].read_bytes())
    if dict(verified_tls.compiled_network_sha256_by_program).get(program_id) != network_sha:
        raise CollectionError("compiled network differs from selected TLS-SV01 program")
    attestation = json.loads(runtime_attestation_raw)
    _sumo_attested_identity(attestation, paths["sumo_binary"])
    collector_sha = sha256(Path(__file__).read_bytes())
    behaviour_contract_raw = (
        root / "configs/physics/t2_demand_behaviour_contract_v0.5.yaml"
    ).read_bytes()
    bundle_raw = demand_v05.generate_demand_route_bundle(
        "NOMINAL",
        26082814,
        expected_contract_artifact_sha256=demand_v05.FROZEN_CONTRACT_ARTIFACT_SHA256,
    ).artifact_bytes
    behaviour_controller_v05.verify_behaviour_inputs(
        behaviour_contract_raw,
        bundle_raw,
    )
    bundle = _strict_object(json.loads(bundle_raw), name="production demand bundle")
    coordinates = {
        row["vehicle_id"]: (row["depart_time_ms"], row["initial_route_id"])
        for row in bundle["planned_vehicle_records"]
        if row["vehicle_id"] in {CANARY_ID, PENDING_ID}
    }
    if coordinates != {
        CANARY_ID: (ISSUE_MS, "UU_DIRECT"),
        PENDING_ID: (1_560_500, "LU_VIA_X1"),
    }:
        raise CollectionError("production demand bundle microcase coordinates differ")
    return (
        {
            "collector_sha256": collector_sha,
            "contract_raw": contract_raw,
            "contract_sha256": sha256(contract_raw),
            "network_sha256": network_sha,
            "paths": paths,
            "program_id": program_id,
            "role_id": role_id,
            "run_id": run_id,
            "runtime_attestation_sha256": sha256(runtime_attestation_raw),
            "source_commit": source_commit,
            "spec_raw": spec_raw,
            "production_bundle_raw": bundle_raw,
            "tls_evidence_sha256": sha256(tls_evidence_raw),
            "tls_input_sha256": sha256(tls_input_raw),
            "tls_run_id": tls_run_id,
        },
        __import__("traci"),
        {
            "behaviour_contract_raw": behaviour_contract_raw,
            "bundle_raw": bundle_raw,
            "controller": behaviour_controller_v05,
            "event_adapter": event_adapter,
            "event_schedule": event_schedule,
        },
    )


def _read_canonical_or_formatted_json(
    path: Path,
    *,
    name: str,
    maximum: int,
) -> tuple[bytes, dict[str, Any]]:
    raw = path.read_bytes()
    if not raw or len(raw) > maximum:
        raise CollectionError(f"{name} byte count is outside its bound")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CollectionError(f"{name} is not UTF-8 JSON") from error
    return raw, _strict_object(value, name=name)


def _relative_files(root: Path) -> dict[str, bytes]:
    result: dict[str, bytes] = {}
    total = 0
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().encode("utf-8")):
        if path.is_symlink():
            raise CollectionError("work evidence contains a symlink")
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if (
            not relative
            or relative.startswith("/")
            or "\\" in relative
            or any(part in (".", "..") for part in PurePosixPath(relative).parts)
        ):
            raise CollectionError("work evidence contains an unsafe path")
        raw = path.read_bytes()
        if len(raw) > MAX_MEMBER_BYTES:
            raise CollectionError(f"evidence member exceeds its byte bound: {relative}")
        total += len(raw)
        if total > MAX_ARCHIVE_BYTES:
            raise CollectionError("work evidence exceeds its aggregate byte bound")
        result[relative] = raw
    if len(result) > MAX_MEMBERS:
        raise CollectionError("work evidence contains too many files")
    return result


def _file_records(files: Mapping[str, bytes]) -> list[dict[str, object]]:
    return [
        {"byte_count": len(files[path]), "path": path, "sha256": sha256(files[path])}
        for path in sorted(files, key=lambda value: value.encode("utf-8"))
    ]


def _tar_bytes(files: Mapping[str, bytes]) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name in sorted(files, key=lambda value: value.encode("utf-8")):
            raw = files[name]
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            info.mode = 0o444
            info.mtime = 0
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            archive.addfile(info, io.BytesIO(raw))
    raw = output.getvalue()
    if len(raw) > MAX_ARCHIVE_BYTES:
        raise CollectionError("output evidence archive exceeds its byte bound")
    return raw


def _copy_inputs(work_dir: Path, verified: Mapping[str, Any]) -> None:
    paths: Mapping[str, Path] = verified["paths"]
    values = {
        "inputs/collector_source.py": Path(__file__).read_bytes(),
        "inputs/compiled_network.net.xml": paths["compiled_network"].read_bytes(),
        "inputs/contract.json": verified["contract_raw"],
        "inputs/production_demand_bundle.json": verified["production_bundle_raw"],
        "inputs/runtime_attestation.json": paths["runtime_attestation"].read_bytes(),
        "inputs/runtime_lock.json": paths["runtime_lock"].read_bytes(),
        "inputs/server_run_spec.json": verified["spec_raw"],
        "inputs/tls_evidence_archive.tar": paths["tls_evidence_archive"].read_bytes(),
        "inputs/tls_input_archive.tar": paths["tls_input_archive"].read_bytes(),
    }
    for relative, raw in values.items():
        _write_exclusive(work_dir / relative, raw)


def collect_server_role(
    *,
    spec_raw: bytes,
    spec: Mapping[str, Any],
    work_dir: Path,
) -> bytes:
    """Run all eleven server micro-sessions and return an observation archive."""

    if work_dir.exists():
        raise CollectionError("work directory already exists")
    work_dir.mkdir(parents=True, exist_ok=False)
    verified, traci, production = _verify_server_inputs(spec_raw, spec)
    _copy_inputs(work_dir, verified)
    paths: Mapping[str, Path] = verified["paths"]
    bindings = {
        key: verified[key]
        for key in (
            "collector_sha256",
            "contract_sha256",
            "network_sha256",
            "role_id",
            "run_id",
            "runtime_attestation_sha256",
            "source_commit",
            "tls_evidence_sha256",
        )
    }
    session_summaries: dict[str, object] = {}
    (work_dir / "sessions").mkdir(parents=False, exist_ok=False)
    for session_id in SESSION_IDS:
        session_summaries[session_id] = _run_session(
            traci=traci,
            session_id=session_id,
            session_dir=work_dir / "sessions" / session_id,
            sumo_binary=paths["sumo_binary"],
            network_path=paths["compiled_network"],
            bindings=bindings,
            production=production,
        )

    if sha256(Path(__file__).read_bytes()) != verified["collector_sha256"]:
        raise CollectionError("collector source changed during the role capture")
    if sha256(paths["compiled_network"].read_bytes()) != verified["network_sha256"]:
        raise CollectionError("compiled network changed during the role capture")
    _sumo_attested_identity(
        json.loads(paths["runtime_attestation"].read_bytes()),
        paths["sumo_binary"],
    )
    role_receipt = {
        "collector_observation_status": "SERVER_CAPTURE_PENDING_INDEPENDENT_REPLAY",
        "contract_sha256": verified["contract_sha256"],
        "domain_scope": DOMAIN_SCOPE,
        "first_step_action": "HOLD",
        "gate_observations": [
            {"gate_id": f"DB-SV{index:02d}", "status": "OBSERVED_NOT_VERIFIED"}
            for index in range(7, 13)
        ],
        "network_sha256": verified["network_sha256"],
        "program_id": verified["program_id"],
        "research_execution_authorized": False,
        "role_id": verified["role_id"],
        "run_id": verified["run_id"],
        "schema_version": SCHEMA_VERSION,
        "session_ids": list(SESSION_IDS),
        "session_summaries": session_summaries,
        "source_commit": verified["source_commit"],
        "upstream_runtime_attestation_sha256": verified["runtime_attestation_sha256"],
        "upstream_tls_evidence_sha256": verified["tls_evidence_sha256"],
        "upstream_tls_input_sha256": verified["tls_input_sha256"],
        "upstream_tls_run_id": verified["tls_run_id"],
    }
    _write_exclusive(work_dir / "role_receipt.json", canonical_json(role_receipt))
    files = _relative_files(work_dir)
    manifest_payload = {
        "collector_sha256": verified["collector_sha256"],
        "contract_sha256": verified["contract_sha256"],
        "domain_scope": DOMAIN_SCOPE,
        "file_records": _file_records(files),
        "first_step_action": "HOLD",
        "network_sha256": verified["network_sha256"],
        "program_id": verified["program_id"],
        "research_execution_authorized": False,
        "role_id": verified["role_id"],
        "run_id": verified["run_id"],
        "schema_version": SCHEMA_VERSION,
        "session_ids": list(SESSION_IDS),
        "source_commit": verified["source_commit"],
        "status": "SERVER_CAPTURE_PENDING_INDEPENDENT_REPLAY",
    }
    manifest = dict(manifest_payload)
    manifest["manifest_payload_sha256"] = sha256(canonical_json(manifest_payload))
    files["evidence_manifest.json"] = canonical_json(manifest)
    return _tar_bytes(files)


def _failure_archive(
    work_dir: Path,
    *,
    error: BaseException,
    spec_raw: bytes | None,
) -> bytes:
    work_dir.mkdir(parents=True, exist_ok=True)
    if spec_raw is not None and not (work_dir / "failure_input_spec.bin").exists():
        _write_exclusive(work_dir / "failure_input_spec.bin", spec_raw)
    completed = [
        session_id
        for session_id in SESSION_IDS
        if (work_dir / "sessions" / session_id / "process_receipt.json").is_file()
    ]
    failure_payload = {
        "completed_session_ids": completed,
        "domain_scope": DOMAIN_SCOPE,
        "error_class": f"{type(error).__module__}.{type(error).__qualname__}",
        "error_message": str(error)[:4096],
        "first_step_action": "HOLD",
        "gate_results": [
            {
                "gate_id": f"DB-SV{index:02d}",
                "missing_reason": "SERVER_CAPTURE_ABORTED_BEFORE_INDEPENDENT_REPLAY",
                "status": "NOT_RUN",
            }
            for index in range(7, 13)
        ],
        "remaining_unobserved_session_ids": [
            session_id for session_id in SESSION_IDS if session_id not in completed
        ],
        "research_execution_authorized": False,
        "schema_version": FAILURE_SCHEMA_VERSION,
        "status": "FAIL_HOLD",
    }
    failure = dict(failure_payload)
    failure["receipt_sha256"] = sha256(canonical_json(failure_payload))
    failure_path = work_dir / "failure_receipt.json"
    if not failure_path.exists():
        _write_exclusive(failure_path, canonical_json(failure))
    files = _relative_files(work_dir)
    manifest_payload = {
        "domain_scope": DOMAIN_SCOPE,
        "file_records": _file_records(files),
        "first_step_action": "HOLD",
        "research_execution_authorized": False,
        "schema_version": FAILURE_SCHEMA_VERSION,
        "status": "FAIL_HOLD",
    }
    manifest = dict(manifest_payload)
    manifest["manifest_payload_sha256"] = sha256(canonical_json(manifest_payload))
    files["failure_manifest.json"] = canonical_json(manifest)
    return _tar_bytes(files)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect raw server-only DB-SV07--12 SUMO micro-gate evidence."
    )
    parser.add_argument("--spec", required=True, help="Canonical server run-spec JSON")
    parser.add_argument("--work-dir", required=True, help="New durable evidence directory")
    parser.add_argument("--output", required=True, help="New role or failure USTAR archive")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    output = Path(arguments.output)
    work_dir = Path(arguments.work_dir)
    if output.exists():
        raise CollectionError("output archive already exists")
    spec_raw: bytes | None = None
    try:
        spec_path = Path(arguments.spec)
        spec_raw, spec = _read_canonical_json(
            spec_path,
            name="server run spec",
            maximum=64_000,
        )
        archive_raw = collect_server_role(
            spec_raw=spec_raw,
            spec=spec,
            work_dir=work_dir,
        )
        _write_exclusive(output, archive_raw)
        return 0
    except BaseException as error:
        if output.exists():
            raise
        failure_raw = _failure_archive(work_dir, error=error, spec_raw=spec_raw)
        _write_exclusive(output, failure_raw)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
