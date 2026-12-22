"""Fail-closed, zero-step TLS-SV01 server micro-validation.

This module is deliberately independent from the development-only initial-state
evidence implementation.  It can observe a live TraCI connection, but its port
surface has no ``simulationStep`` or ``load`` capability.  A successful result
passes only the narrow traffic-signal micro-gate; it never authorizes a research
run or the first traffic-simulation step.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import struct
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import InitVar, dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Protocol
from xml.etree import ElementTree

from .server_runtime_attestation_v05 import verify_server_runtime_attestation_bytes

DOMAIN_SCOPE = "road_transportation_network_only"
SESSION_SCHEMA_VERSION = "T2-TLS-SV01-ZERO-STEP-SESSION-v0.1.0"
PAIR_SCHEMA_VERSION = "T2-TLS-SV01-ZERO-STEP-PAIR-v0.1.0"
MATRIX_SCHEMA_VERSION = "T2-TLS-SV01-ZERO-STEP-MATRIX-v0.1.0"
TRACE_SCHEMA_VERSION = "T2-TLS-SV01-ZERO-STEP-TRACE-v0.1.0"
PHYSICAL_PREIMAGE_SCHEMA_VERSION = "T2-TLS-SV01-PHYSICAL-PREIMAGE-v0.1.0"
LAUNCH_CONTRACT_SCHEMA_VERSION = "T2-TLS-SV01-LAUNCH-CONTRACT-v0.1.0"
LAUNCH_RECEIPT_SCHEMA_VERSION = "T2-TLS-SV01-LAUNCH-RECEIPT-v0.1.0"
CONNECTION_RECEIPT_SCHEMA_VERSION = "T2-TLS-SV01-CONNECTION-RECEIPT-v0.1.0"

TLS_IDS = ("U1", "L1", "U2", "L2")
PROGRAM_IDS = ("OFFSET_0", "OFFSET_STAGGERED")
PHASE_STATES = ("GGr", "yyr", "rrr", "rrG", "rry", "rrr")
PHASE_DURATIONS_MS = (28_000, 3_000, 2_000, 22_000, 3_000, 2_000)
PHASE_NAMES = (
    "CORRIDOR_GREEN",
    "CORRIDOR_YELLOW",
    "ALL_RED_1",
    "CONNECTOR_GREEN",
    "CONNECTOR_YELLOW",
    "ALL_RED_2",
)
OFFSETS_MS = {
    "OFFSET_0": {"U1": 0, "L1": 0, "U2": 0, "L2": 0},
    "OFFSET_STAGGERED": {"U1": 0, "L1": 15_000, "U2": 30_000, "L2": 45_000},
}
CYCLE_MS = 60_000

RUNTIME_ROLES = frozenset(
    {
        "GPU1_ISOLATED_SUMO_1_25_REFERENCE",
        "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY",
        "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE",
    }
)
REQUIRED_RUNTIME_GATES = (
    "T2-RUNTIME-SV01",
    "T2-RUNTIME-SV02",
    "T2-RUNTIME-SV03",
    "T2-RUNTIME-SV04",
)

SUCCESS_CALL_COUNT = 28
SUCCESS_TRACE_RECORD_COUNT = SUCCESS_CALL_COUNT * 2
MAX_RAW_BYTES = 64 * 1024 * 1024
MAX_TRACE_BYTES = 16 * 1024 * 1024
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z", re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_SEAL = object()


class TLSSV01Error(ValueError):
    """An input, live observation, or evidence relationship failed closed."""


class TLSSV01DurabilityError(RuntimeError):
    """A trace or result could not be durably written and reopened exactly."""


class TLSSV01Port(Protocol):
    """The entire live capability surface; intentionally contains no step/load."""

    def get_time(self) -> float: ...

    def get_tls_ids(self) -> tuple[str, ...]: ...

    def get_all_program_logics(self, tls_id: str) -> object: ...

    def set_program(self, tls_id: str, program_id: str) -> None: ...

    def get_program(self, tls_id: str) -> str: ...

    def get_phase(self, tls_id: str) -> int: ...

    def get_state(self, tls_id: str) -> str: ...

    def get_next_switch(self, tls_id: str) -> float: ...

    def close(self) -> None: ...


class TraciTLSSV01Port:
    """Narrow adapter around an already-open, exclusive TraCI connection."""

    __slots__ = ("_connection",)

    def __init__(self, connection: object) -> None:
        self._connection = connection

    def get_time(self) -> float:
        return self._connection.simulation.getTime()

    def get_tls_ids(self) -> tuple[str, ...]:
        return self._connection.trafficlight.getIDList()

    def get_all_program_logics(self, tls_id: str) -> object:
        return self._connection.trafficlight.getAllProgramLogics(tls_id)

    def set_program(self, tls_id: str, program_id: str) -> None:
        return self._connection.trafficlight.setProgram(tls_id, program_id)

    def get_program(self, tls_id: str) -> str:
        return self._connection.trafficlight.getProgram(tls_id)

    def get_phase(self, tls_id: str) -> int:
        return self._connection.trafficlight.getPhase(tls_id)

    def get_state(self, tls_id: str) -> str:
        return self._connection.trafficlight.getRedYellowGreenState(tls_id)

    def get_next_switch(self, tls_id: str) -> float:
        return self._connection.trafficlight.getNextSwitch(tls_id)

    def close(self) -> None:
        return self._connection.close()


def _validate_json_value(
    value: object,
    *,
    depth: int = 0,
    budget: list[int] | None = None,
) -> None:
    if budget is None:
        budget = [0]
    if depth > 48:
        raise TLSSV01Error("JSON nesting exceeds the bound")
    budget[0] += 1
    if budget[0] > 200_000:
        raise TLSSV01Error("JSON node count exceeds the bound")
    if value is None or type(value) in {bool, int}:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise TLSSV01Error("non-finite JSON float is forbidden")
        return
    if type(value) is str:
        if unicodedata.normalize("NFC", value) != value:
            raise TLSSV01Error("JSON string is not NFC-normalized")
        if any(unicodedata.category(character) in {"Cc", "Cf"} for character in value):
            raise TLSSV01Error("JSON string contains a control/format character")
        if len(value.encode("utf-8", errors="strict")) > 1_048_576:
            raise TLSSV01Error("JSON string exceeds the byte bound")
        return
    if type(value) is list:
        for item in value:
            _validate_json_value(item, depth=depth + 1, budget=budget)
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise TLSSV01Error("JSON object key is not an exact string")
            _validate_json_value(key, depth=depth + 1, budget=budget)
            _validate_json_value(item, depth=depth + 1, budget=budget)
        return
    raise TLSSV01Error(f"JSON contains forbidden type {type(value).__name__}")


def canonical_json_bytes(value: object) -> bytes:
    _validate_json_value(value)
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
            raise TLSSV01Error(f"duplicate JSON key: {key}")
        value[key] = item
    return value


def _parse_canonical_object(
    raw: bytes,
    *,
    name: str,
    maximum: int = MAX_RAW_BYTES,
) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum:
        raise TLSSV01Error(f"{name} must be bounded nonempty exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        raise TLSSV01Error(f"{name} encoding is not canonical")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_duplicate_guard,
            parse_constant=lambda token: (_ for _ in ()).throw(
                TLSSV01Error(f"{name} contains {token}")
            ),
        )
    except (UnicodeError, json.JSONDecodeError) as error:
        raise TLSSV01Error(f"{name} is invalid JSON") from error
    if type(value) is not dict or canonical_json_bytes(value) != raw:
        raise TLSSV01Error(f"{name} is not a canonical JSON object")
    return value


def _safe_id(value: object, *, name: str) -> str:
    if type(value) is not str or _ID.fullmatch(value) is None:
        raise TLSSV01Error(f"{name} is not a safe identifier")
    return value


def _sha256(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise TypeError("hash input must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def frozen_launch_contract_bytes() -> bytes:
    """Return the shared physical launch contract; paths/ports are deliberately absent."""

    return canonical_json_bytes(
        {
            "begin_ms": 0,
            "client_count": 1,
            "domain_scope": DOMAIN_SCOPE,
            "forbidden_calls": [
                "traci.load",
                "traci.simulationStep",
                "traci.trafficlight.setPhase",
                "traci.trafficlight.setPhaseDuration",
                "traci.trafficlight.setRedYellowGreenState",
                "traci.trafficlight.setProgramLogic",
            ],
            "launch_contract_schema_version": LAUNCH_CONTRACT_SCHEMA_VERSION,
            "route_fixture": "EMPTY_ROUTES_NO_DEPARTURES",
            "simulation_step_budget": 0,
            "step_length_ms": 500,
            "sumo_option_tokens": [
                "--route-steps=0",
                "--ignore-route-errors=false",
                "--no-internal-links=false",
                "--time-to-teleport=-1",
                "--collision.action=warn",
                "--collision.check-junctions=true",
                "--collision.mingap-factor=1.0",
                "--emergencydecel.warning-threshold=1",
                "--scale=1",
            ],
            "traci_load_budget": 0,
        }
    )


FROZEN_LAUNCH_CONTRACT_BYTES = frozen_launch_contract_bytes()
FROZEN_LAUNCH_CONTRACT_SHA256 = _sha256(FROZEN_LAUNCH_CONTRACT_BYTES)


@dataclass(frozen=True, slots=True)
class TLSSV01SessionInputs:
    environment_role_id: str
    scenario_pair_id: str
    arm_id: str
    run_id: str
    selected_program_id: str
    runtime_lock_raw: bytes
    runtime_attestation_raw: bytes
    compiled_network_raw: bytes
    empty_route_raw: bytes
    launch_contract_raw: bytes
    launch_receipt_raw: bytes
    connection_receipt_raw: bytes

    def __post_init__(self) -> None:
        for name in ("environment_role_id", "scenario_pair_id", "arm_id", "run_id"):
            object.__setattr__(self, name, _safe_id(getattr(self, name), name=name))
        if self.environment_role_id not in RUNTIME_ROLES:
            raise TLSSV01Error("environment role is outside the frozen runtime roles")
        if self.arm_id not in {"EVENT", "NO_EVENT"}:
            raise TLSSV01Error("arm_id must be EVENT or NO_EVENT")
        if self.selected_program_id not in PROGRAM_IDS:
            raise TLSSV01Error("selected program is outside the frozen plan IDs")
        for name in (
            "runtime_lock_raw",
            "runtime_attestation_raw",
            "compiled_network_raw",
            "empty_route_raw",
            "launch_contract_raw",
            "launch_receipt_raw",
            "connection_receipt_raw",
        ):
            raw = getattr(self, name)
            if type(raw) is not bytes or not raw or len(raw) > MAX_RAW_BYTES:
                raise TLSSV01Error(f"{name} must be bounded nonempty exact bytes")
        if self.launch_contract_raw != FROZEN_LAUNCH_CONTRACT_BYTES:
            raise TLSSV01Error("launch contract differs from the frozen zero-step contract")


def _exact_keys(value: dict[str, Any], expected: set[str], *, name: str) -> dict[str, Any]:
    if set(value) != expected:
        raise TLSSV01Error(f"{name} keys differ")
    return value


def _parse_execution_receipts(inputs: TLSSV01SessionInputs) -> dict[str, str]:
    launch = _exact_keys(
        _parse_canonical_object(inputs.launch_receipt_raw, name="launch receipt"),
        {
            "arm_id",
            "compiled_network_sha256",
            "domain_scope",
            "empty_route_sha256",
            "environment_role_id",
            "launch_contract_sha256",
            "launch_id",
            "process_id",
            "run_id",
            "runtime_attestation_sha256",
            "scenario_pair_id",
            "schema_version",
            "traffic_process_started",
        },
        name="launch receipt",
    )
    connection = _exact_keys(
        _parse_canonical_object(inputs.connection_receipt_raw, name="connection receipt"),
        {
            "arm_id",
            "capture_id",
            "connection_id",
            "domain_scope",
            "environment_role_id",
            "exclusive_single_client",
            "launch_id",
            "process_id",
            "run_id",
            "scenario_pair_id",
            "schema_version",
            "session_id",
            "simulation_step_called",
            "traci_connected",
            "traci_load_called",
        },
        name="connection receipt",
    )
    common = {
        "domain_scope": DOMAIN_SCOPE,
        "environment_role_id": inputs.environment_role_id,
        "scenario_pair_id": inputs.scenario_pair_id,
        "arm_id": inputs.arm_id,
        "run_id": inputs.run_id,
    }
    for key, expected in common.items():
        if launch[key] != expected or connection[key] != expected:
            raise TLSSV01Error(f"execution receipts disagree on {key}")
    if launch["schema_version"] != LAUNCH_RECEIPT_SCHEMA_VERSION:
        raise TLSSV01Error("launch receipt schema differs")
    if connection["schema_version"] != CONNECTION_RECEIPT_SCHEMA_VERSION:
        raise TLSSV01Error("connection receipt schema differs")
    expected_hashes = {
        "runtime_attestation_sha256": _sha256(inputs.runtime_attestation_raw),
        "compiled_network_sha256": _sha256(inputs.compiled_network_raw),
        "empty_route_sha256": _sha256(inputs.empty_route_raw),
        "launch_contract_sha256": FROZEN_LAUNCH_CONTRACT_SHA256,
    }
    for key, expected in expected_hashes.items():
        if launch[key] != expected:
            raise TLSSV01Error(f"launch receipt {key} differs")
    for key in ("launch_id", "process_id"):
        _safe_id(launch[key], name=key)
        if connection[key] != launch[key]:
            raise TLSSV01Error(f"connection receipt {key} differs")
    for key in ("session_id", "connection_id", "capture_id"):
        _safe_id(connection[key], name=key)
    if launch["traffic_process_started"] is not True:
        raise TLSSV01Error("launch receipt does not prove a traffic process was started")
    if (
        connection["exclusive_single_client"] is not True
        or connection["traci_connected"] is not True
        or connection["simulation_step_called"] is not False
        or connection["traci_load_called"] is not False
    ):
        raise TLSSV01Error("connection receipt violates the zero-step exclusive session")
    return {
        "capture_id": connection["capture_id"],
        "connection_id": connection["connection_id"],
        "launch_id": launch["launch_id"],
        "process_id": launch["process_id"],
        "session_id": connection["session_id"],
    }


def _verify_empty_route(raw: bytes) -> None:
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise TLSSV01Error("empty route fixture contains a forbidden declaration")
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as error:
        raise TLSSV01Error("empty route fixture is not XML") from error
    if root.tag != "routes" or root.attrib or list(root):
        raise TLSSV01Error("TLS-SV01 route fixture must be exactly an empty routes element")


def _decimal_ms(value: object, *, name: str, allow_zero: bool) -> int:
    if type(value) is not str or not value:
        raise TLSSV01Error(f"{name} must be an exact decimal string")
    try:
        decimal = Decimal(value)
    except InvalidOperation as error:
        raise TLSSV01Error(f"{name} is not decimal") from error
    milliseconds = decimal * 1000
    if not milliseconds.is_finite() or milliseconds != milliseconds.to_integral():
        raise TLSSV01Error(f"{name} is not exact integer milliseconds")
    result = int(milliseconds)
    if result < 0 or (result == 0 and not allow_zero):
        raise TLSSV01Error(f"{name} is outside its range")
    return result


def _compiled_tls_projection(raw: bytes) -> dict[str, Any]:
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise TLSSV01Error("compiled network contains a forbidden declaration")
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as error:
        raise TLSSV01Error("compiled network is not XML") from error
    if root.tag != "net":
        raise TLSSV01Error("compiled network root is not net")
    by_key: dict[tuple[str, str], ElementTree.Element] = {}
    for logic in root.findall("tlLogic"):
        if set(logic.attrib) != {"id", "programID", "type", "offset"}:
            raise TLSSV01Error("compiled tlLogic attributes are not exact")
        key = (logic.attrib["id"], logic.attrib["programID"])
        if key in by_key:
            raise TLSSV01Error("compiled TLS program is duplicated")
        by_key[key] = logic
    expected_keys = {(tls_id, program_id) for tls_id in TLS_IDS for program_id in PROGRAM_IDS}
    if set(by_key) != expected_keys:
        raise TLSSV01Error("compiled TLS ID/program universe differs")
    rows: list[dict[str, Any]] = []
    for tls_id in TLS_IDS:
        for program_id in PROGRAM_IDS:
            logic = by_key[(tls_id, program_id)]
            if logic.attrib["type"] != "static":
                raise TLSSV01Error("compiled TLS program is not static")
            offset_ms = _decimal_ms(
                logic.attrib["offset"], name="compiled TLS offset", allow_zero=True
            )
            if offset_ms != OFFSETS_MS[program_id][tls_id]:
                raise TLSSV01Error("compiled TLS offset differs")
            children = list(logic)
            if len(children) != len(PHASE_STATES) or any(
                child.tag != "phase" for child in children
            ):
                raise TLSSV01Error("compiled TLS phase count/order differs")
            phases: list[dict[str, Any]] = []
            for index, phase in enumerate(children):
                if set(phase.attrib) != {"duration", "state", "name"}:
                    raise TLSSV01Error("compiled phase attributes are not exact")
                duration_ms = _decimal_ms(
                    phase.attrib["duration"],
                    name="compiled phase duration",
                    allow_zero=False,
                )
                row = {
                    "duration_ms": duration_ms,
                    "phase_index": index,
                    "phase_name": phase.attrib["name"],
                    "state": phase.attrib["state"],
                }
                expected = {
                    "duration_ms": PHASE_DURATIONS_MS[index],
                    "phase_index": index,
                    "phase_name": PHASE_NAMES[index],
                    "state": PHASE_STATES[index],
                }
                if row != expected:
                    raise TLSSV01Error("compiled TLS phase differs from the frozen plan")
                phases.append(row)
            rows.append(
                {
                    "offset_ms": offset_ms,
                    "phases": phases,
                    "program_id": program_id,
                    "tls_id": tls_id,
                }
            )
    return {"program_records": rows, "tls_ids": list(TLS_IDS)}


def _expected_state(program_id: str, tls_id: str) -> dict[str, Any]:
    position = (-OFFSETS_MS[program_id][tls_id]) % CYCLE_MS
    cumulative = 0
    for index, duration in enumerate(PHASE_DURATIONS_MS):
        end = cumulative + duration
        if cumulative <= position < end:
            return {
                "next_switch_ms": end - position,
                "phase_index": index,
                "program_id": program_id,
                "state": PHASE_STATES[index],
                "tls_id": tls_id,
            }
        cumulative = end
    raise AssertionError("frozen phase durations do not cover the cycle")


def _float_ms(value: object, *, name: str, allow_zero: bool) -> int:
    if type(value) is not float or not math.isfinite(value):
        raise TLSSV01Error(f"{name} must be a finite exact binary64")
    milliseconds = value * 1000.0
    if not milliseconds.is_integer():
        raise TLSSV01Error(f"{name} is not exact integer milliseconds")
    result = int(milliseconds)
    if result < 0 or (result == 0 and not allow_zero):
        raise TLSSV01Error(f"{name} is outside its range")
    return result


def _positive_zero_payload(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not float or struct.pack(">d", value) != b"\x00" * 8:
        raise TLSSV01Error(f"{name} must be exact binary64 positive zero")
    return {"binary64_hex": value.hex(), "milliseconds": 0}


def _logic_attribute(value: object, name: str) -> object:
    try:
        return getattr(value, name)
    except AttributeError as error:
        raise TLSSV01Error(f"live Logic lacks {name}") from error


def _normalize_live_logics(value: object, *, tls_id: str) -> list[dict[str, Any]]:
    if type(value) not in {tuple, list}:
        raise TLSSV01Error("getAllProgramLogics must return an exact tuple/list")
    by_program: dict[str, dict[str, Any]] = {}
    for logic in value:
        program_id = _logic_attribute(logic, "programID")
        logic_type = _logic_attribute(logic, "type")
        current_phase = _logic_attribute(logic, "currentPhaseIndex")
        phases_value = _logic_attribute(logic, "phases")
        sub_parameter = _logic_attribute(logic, "subParameter")
        if type(program_id) is not str or program_id not in PROGRAM_IDS:
            raise TLSSV01Error("live program ID is outside the frozen universe")
        if program_id in by_program:
            raise TLSSV01Error("live program ID is duplicated")
        if type(logic_type) is not int or logic_type != 0:
            raise TLSSV01Error("live program type is not exact static type 0")
        if type(current_phase) is not int or type(current_phase) is bool:
            raise TLSSV01Error("live current phase index is not an exact int")
        if type(sub_parameter) is not dict or sub_parameter:
            raise TLSSV01Error("live static program has unexpected sub-parameters")
        if type(phases_value) not in {tuple, list} or len(phases_value) != len(PHASE_STATES):
            raise TLSSV01Error("live phase count differs")
        phases: list[dict[str, Any]] = []
        for index, phase in enumerate(phases_value):
            duration = _logic_attribute(phase, "duration")
            state = _logic_attribute(phase, "state")
            name = _logic_attribute(phase, "name")
            next_value = getattr(phase, "next", ())
            if type(state) is not str or type(name) is not str:
                raise TLSSV01Error("live phase state/name has the wrong exact type")
            if type(next_value) not in {tuple, list} or next_value:
                raise TLSSV01Error("live static phase has an unexpected explicit next branch")
            row = {
                "duration_ms": _float_ms(duration, name="live phase duration", allow_zero=False),
                "phase_index": index,
                "phase_name": name,
                "state": state,
            }
            expected = {
                "duration_ms": PHASE_DURATIONS_MS[index],
                "phase_index": index,
                "phase_name": PHASE_NAMES[index],
                "state": PHASE_STATES[index],
            }
            if row != expected:
                raise TLSSV01Error("live phase differs from the frozen program")
            phases.append(row)
        # TraCI exposes currentPhaseIndex on every Logic but does not expose the
        # XML offset in this object or define an inactive-program clock oracle.
        # Retain that index as raw live evidence, but validate offset semantics
        # only after the program is selected through getPhase/state/nextSwitch.
        if not 0 <= current_phase < len(PHASE_STATES):
            raise TLSSV01Error("live reported phase index is outside the program")
        by_program[program_id] = {
            "reported_current_phase_index": current_phase,
            "logic_type": logic_type,
            "phases": phases,
            "program_id": program_id,
            "tls_id": tls_id,
        }
    if set(by_program) != set(PROGRAM_IDS):
        raise TLSSV01Error("live program universe is incomplete")
    return [by_program[program_id] for program_id in PROGRAM_IDS]


class _DurableTraceJournal:
    def __init__(self, path: Path, *, context_sha256: str) -> None:
        if type(context_sha256) is not str or _SHA.fullmatch(context_sha256) is None:
            raise TLSSV01Error("trace context digest is invalid")
        self.path = path
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_BINARY"):
            flags |= os.O_BINARY
        try:
            self._fd = os.open(path, flags, 0o600)
        except OSError as error:
            raise TLSSV01DurabilityError("cannot exclusively create trace") from error
        self._closed = False
        self._sequence = 0
        self._head = "0" * 64
        self._context = context_sha256

    @property
    def record_count(self) -> int:
        return self._sequence

    @property
    def head_sha256(self) -> str:
        return self._head

    def append(self, payload: dict[str, Any]) -> None:
        if self._closed:
            raise TLSSV01DurabilityError("trace is already closed")
        base = {
            **payload,
            "previous_record_sha256": self._head,
            "trace_context_sha256": self._context,
            "trace_schema_version": TRACE_SCHEMA_VERSION,
            "trace_sequence": self._sequence,
        }
        digest = _sha256(canonical_json_bytes(base))
        line = canonical_json_bytes({**base, "record_sha256": digest})
        try:
            view = memoryview(line)
            while view:
                written = os.write(self._fd, view)
                if written <= 0:
                    raise OSError("short trace write")
                view = view[written:]
            os.fsync(self._fd)
        except OSError as error:
            raise TLSSV01DurabilityError("trace append/fsync failed") from error
        self._head = digest
        self._sequence += 1

    def close_and_reopen(self) -> bytes:
        if not self._closed:
            try:
                os.fsync(self._fd)
                os.close(self._fd)
            except OSError as error:
                raise TLSSV01DurabilityError("trace close failed") from error
            self._closed = True
        raw = self.path.read_bytes()
        if len(raw) > MAX_TRACE_BYTES:
            raise TLSSV01DurabilityError("trace exceeds its byte bound")
        _verify_trace_bytes(raw)
        return raw


def _verify_trace_bytes(raw: bytes) -> tuple[int, str]:
    if type(raw) is not bytes or len(raw) > MAX_TRACE_BYTES:
        raise TLSSV01Error("trace bytes are invalid")
    previous = "0" * 64
    context: str | None = None
    lines = raw.splitlines(keepends=True)
    for sequence, line in enumerate(lines):
        row = _parse_canonical_object(line, name=f"trace line {sequence}", maximum=1 << 20)
        digest = row.pop("record_sha256", None)
        if type(digest) is not str or _SHA.fullmatch(digest) is None:
            raise TLSSV01Error("trace record digest is invalid")
        if (
            row.get("trace_schema_version") != TRACE_SCHEMA_VERSION
            or row.get("trace_sequence") != sequence
            or row.get("previous_record_sha256") != previous
            or _sha256(canonical_json_bytes(row)) != digest
        ):
            raise TLSSV01Error("trace chain differs")
        current_context = row.get("trace_context_sha256")
        if type(current_context) is not str or _SHA.fullmatch(current_context) is None:
            raise TLSSV01Error("trace context digest is invalid")
        if context is None:
            context = current_context
        elif current_context != context:
            raise TLSSV01Error("trace context changed")
        expected_type = "CALL_INTENT" if sequence % 2 == 0 else "CALL_RECEIPT"
        if row.get("record_type") != expected_type:
            raise TLSSV01Error("trace intent/receipt alternation differs")
        previous = digest
    return len(lines), previous


def _exclusive_durable_write(path: Path, raw: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    try:
        fd = os.open(path, flags, 0o600)
        try:
            view = memoryview(raw)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError("short artifact write")
                view = view[written:]
            os.fsync(fd)
        finally:
            os.close(fd)
        if path.read_bytes() != raw:
            raise OSError("artifact reopen differs")
    except OSError as error:
        raise TLSSV01DurabilityError(f"durable write failed for {path.name}") from error


def _ensure_new_session_dir(path: Path) -> None:
    if not isinstance(path, Path) or not path.is_absolute():
        raise TLSSV01Error("session_directory must be an absolute pathlib.Path")
    try:
        path.mkdir(mode=0o700, parents=False, exist_ok=False)
    except OSError as error:
        raise TLSSV01DurabilityError("session directory must be new") from error


def _error_payload(error: BaseException) -> dict[str, str]:
    message = "".join(
        character if unicodedata.category(character) not in {"Cc", "Cf"} else "?"
        for character in str(error)
    )
    if len(message) > 512:
        message = message[:512]
    return {"error_type": type(error).__name__, "message": message}


def _port_surface(port: object) -> None:
    required = (
        "get_time",
        "get_tls_ids",
        "get_all_program_logics",
        "set_program",
        "get_program",
        "get_phase",
        "get_state",
        "get_next_switch",
        "close",
    )
    missing = [name for name in required if not callable(getattr(port, name, None))]
    if missing:
        raise TLSSV01Error(f"TLS-SV01 port lacks methods: {missing!r}")
    forbidden = (
        "simulationStep",
        "simulation_step",
        "load",
        "set_phase",
        "set_phase_duration",
        "set_state",
        "set_program_logic",
    )
    exposed = [name for name in forbidden if callable(getattr(port, name, None))]
    if exposed:
        raise TLSSV01Error(f"TLS-SV01 port exposes forbidden capabilities: {exposed!r}")


def _invoke(
    journal: _DurableTraceJournal,
    port: object,
    *,
    operation_id: str,
    method_name: str,
    traci_method: str,
    arguments: dict[str, str],
    encoder: Callable[[object], object],
) -> object:
    journal.append(
        {
            "arguments": arguments,
            "operation_id": operation_id,
            "record_type": "CALL_INTENT",
            "traci_method": traci_method,
        }
    )
    method = getattr(port, method_name)
    try:
        result = method(*arguments.values())
    except BaseException as error:
        journal.append(
            {
                "error": _error_payload(error),
                "operation_id": operation_id,
                "outcome": "CALL_EXCEPTION",
                "record_type": "CALL_RECEIPT",
                "traci_method": traci_method,
            }
        )
        raise TLSSV01Error(f"{traci_method} raised") from error
    try:
        encoded = encoder(result)
    except BaseException as error:
        journal.append(
            {
                "error": _error_payload(error),
                "operation_id": operation_id,
                "outcome": "INVALID_RETURN",
                "record_type": "CALL_RECEIPT",
                "traci_method": traci_method,
            }
        )
        if isinstance(error, TLSSV01Error):
            raise
        raise TLSSV01Error(f"{traci_method} return validation failed") from error
    journal.append(
        {
            "operation_id": operation_id,
            "outcome": "SUCCESS",
            "record_type": "CALL_RECEIPT",
            "return_value": encoded,
            "traci_method": traci_method,
        }
    )
    return result


def _none(value: object) -> None:
    if value is not None:
        raise TLSSV01Error("setter/close must return exact None")
    return None


def _tls_ids(value: object) -> list[str]:
    if type(value) is not tuple or any(type(item) is not str for item in value):
        raise TLSSV01Error("trafficlight.getIDList must return an exact tuple of strings")
    if len(set(value)) != len(value) or set(value) != set(TLS_IDS):
        raise TLSSV01Error("live TLS ID universe differs")
    return sorted(value)


def _program(value: object, *, expected: str) -> str:
    if type(value) is not str or value != expected:
        raise TLSSV01Error("active program readback differs")
    return value


def _phase(value: object, *, expected: int) -> int:
    if type(value) is not int or type(value) is bool or value != expected:
        raise TLSSV01Error("phase readback differs")
    return value


def _state(value: object, *, expected: str) -> str:
    if type(value) is not str or value != expected or len(value) != 3:
        raise TLSSV01Error("signal-state readback differs")
    return value


def _next_switch(value: object, *, expected_ms: int) -> dict[str, Any]:
    observed_ms = _float_ms(value, name="getNextSwitch", allow_zero=False)
    if observed_ms != expected_ms:
        raise TLSSV01Error("absolute nextSwitch readback differs")
    return {"absolute_ms_from_simulation_start": observed_ms, "binary64_hex": value.hex()}


@dataclass(frozen=True, slots=True)
class TLSSV01SessionEvidence:
    artifact_bytes: bytes
    trace_bytes: bytes
    launch_receipt_raw: bytes
    connection_receipt_raw: bytes
    physical_preimage_bytes: bytes | None
    gate_status: str
    environment_role_id: str
    scenario_pair_id: str
    arm_id: str
    run_id: str
    selected_program_id: str
    identity_ids: tuple[tuple[str, str], ...]
    _validation_seal: InitVar[object] = None

    def __post_init__(self, _validation_seal: object) -> None:
        if _validation_seal is not _SEAL:
            raise TypeError("TLS-SV01 evidence is collector/verifier-issued only")
        if self.gate_status not in {"PASS", "FAIL"}:
            raise TLSSV01Error("TLS-SV01 status is invalid")

    @property
    def research_execution_authorized(self) -> bool:
        return False

    @property
    def first_step_action(self) -> str:
        return "HOLD"


def _issue_session_evidence(
    *,
    artifact_bytes: bytes,
    trace_bytes: bytes,
    inputs: TLSSV01SessionInputs,
    physical_preimage_bytes: bytes | None,
    status: str,
    identity: dict[str, str],
) -> TLSSV01SessionEvidence:
    _parse_canonical_object(artifact_bytes, name="TLS-SV01 session artifact")
    _verify_trace_bytes(trace_bytes)
    return TLSSV01SessionEvidence(
        artifact_bytes,
        trace_bytes,
        inputs.launch_receipt_raw,
        inputs.connection_receipt_raw,
        physical_preimage_bytes,
        status,
        inputs.environment_role_id,
        inputs.scenario_pair_id,
        inputs.arm_id,
        inputs.run_id,
        inputs.selected_program_id,
        tuple(sorted(identity.items())),
        _validation_seal=_SEAL,
    )


def collect_tls_sv01_session(
    port: object,
    *,
    inputs: TLSSV01SessionInputs,
    session_directory: Path,
) -> TLSSV01SessionEvidence:
    """Collect one independent arm without any simulation step.

    Runtime-call failures are returned as durable ``FAIL`` evidence.  A PASS is
    still non-authorizing and leaves the first-step action at HOLD.
    """

    if type(inputs) is not TLSSV01SessionInputs:
        raise TypeError("inputs must be exact TLSSV01SessionInputs")
    _ensure_new_session_dir(session_directory)
    trace_context = _sha256(
        canonical_json_bytes(
            {
                "arm_id": inputs.arm_id,
                "connection_receipt_sha256": _sha256(inputs.connection_receipt_raw),
                "launch_receipt_sha256": _sha256(inputs.launch_receipt_raw),
                "run_id": inputs.run_id,
                "scenario_pair_id": inputs.scenario_pair_id,
            }
        )
    )
    journal = _DurableTraceJournal(
        session_directory / "tls_sv01_trace.jsonl",
        context_sha256=trace_context,
    )
    status = "FAIL"
    failure: dict[str, str] | None = None
    identity: dict[str, str] = {}
    compiled: dict[str, Any] | None = None
    live_definitions: list[dict[str, Any]] = []
    readbacks: list[dict[str, Any]] = []
    start_time: dict[str, Any] | None = None
    end_time: dict[str, Any] | None = None
    close_succeeded = False
    runtime_capture_id: str | None = None
    try:
        verified_runtime = verify_server_runtime_attestation_bytes(
            inputs.runtime_lock_raw, inputs.runtime_attestation_raw
        )
        if (
            verified_runtime.is_server_capture is not True
            or verified_runtime.role_id != inputs.environment_role_id
            or tuple(verified_runtime.gate_statuses)
            != tuple((gate_id, "PASS") for gate_id in REQUIRED_RUNTIME_GATES)
        ):
            raise TLSSV01Error("runtime attestation is not the required server PASS")
        runtime_capture_id = verified_runtime.capture_id
        identity = _parse_execution_receipts(inputs)
        _verify_empty_route(inputs.empty_route_raw)
        compiled = _compiled_tls_projection(inputs.compiled_network_raw)
        _port_surface(port)

        start_raw = _invoke(
            journal,
            port,
            operation_id="TLS_SV01_TIME_START",
            method_name="get_time",
            traci_method="traci.simulation.getTime",
            arguments={},
            encoder=lambda value: _positive_zero_payload(value, name="start time"),
        )
        start_time = _positive_zero_payload(start_raw, name="start time")
        _invoke(
            journal,
            port,
            operation_id="TLS_SV01_TLS_ID_LIST",
            method_name="get_tls_ids",
            traci_method="traci.trafficlight.getIDList",
            arguments={},
            encoder=_tls_ids,
        )
        for tls_id in TLS_IDS:
            raw_logics = _invoke(
                journal,
                port,
                operation_id=f"TLS_SV01_{tls_id}_ALL_PROGRAM_LOGICS",
                method_name="get_all_program_logics",
                traci_method="traci.trafficlight.getAllProgramLogics",
                arguments={"tls_id": tls_id},
                encoder=lambda value, current=tls_id: _normalize_live_logics(value, tls_id=current),
            )
            normalized_logics = _normalize_live_logics(raw_logics, tls_id=tls_id)
            live_definitions.extend(
                {key: item for key, item in row.items() if key != "reported_current_phase_index"}
                for row in normalized_logics
            )
        for tls_id in TLS_IDS:
            _invoke(
                journal,
                port,
                operation_id=f"TLS_SV01_{tls_id}_SET_PROGRAM",
                method_name="set_program",
                traci_method="traci.trafficlight.setProgram",
                arguments={"tls_id": tls_id, "program_id": inputs.selected_program_id},
                encoder=_none,
            )
        for tls_id in TLS_IDS:
            expected = _expected_state(inputs.selected_program_id, tls_id)
            program = _invoke(
                journal,
                port,
                operation_id=f"TLS_SV01_{tls_id}_GET_PROGRAM",
                method_name="get_program",
                traci_method="traci.trafficlight.getProgram",
                arguments={"tls_id": tls_id},
                encoder=lambda value, selected=inputs.selected_program_id: _program(
                    value, expected=selected
                ),
            )
            phase = _invoke(
                journal,
                port,
                operation_id=f"TLS_SV01_{tls_id}_GET_PHASE",
                method_name="get_phase",
                traci_method="traci.trafficlight.getPhase",
                arguments={"tls_id": tls_id},
                encoder=lambda value, selected=expected["phase_index"]: _phase(
                    value, expected=selected
                ),
            )
            state = _invoke(
                journal,
                port,
                operation_id=f"TLS_SV01_{tls_id}_GET_STATE",
                method_name="get_state",
                traci_method="traci.trafficlight.getRedYellowGreenState",
                arguments={"tls_id": tls_id},
                encoder=lambda value, selected=expected["state"]: _state(value, expected=selected),
            )
            next_raw = _invoke(
                journal,
                port,
                operation_id=f"TLS_SV01_{tls_id}_GET_NEXT_SWITCH",
                method_name="get_next_switch",
                traci_method="traci.trafficlight.getNextSwitch",
                arguments={"tls_id": tls_id},
                encoder=lambda value, selected=expected["next_switch_ms"]: _next_switch(
                    value, expected_ms=selected
                ),
            )
            readbacks.append(
                {
                    "next_switch_ms": _float_ms(next_raw, name="getNextSwitch", allow_zero=False),
                    "phase_index": phase,
                    "program_id": program,
                    "state": state,
                    "tls_id": tls_id,
                }
            )
        end_raw = _invoke(
            journal,
            port,
            operation_id="TLS_SV01_TIME_END",
            method_name="get_time",
            traci_method="traci.simulation.getTime",
            arguments={},
            encoder=lambda value: _positive_zero_payload(value, name="end time"),
        )
        end_time = _positive_zero_payload(end_raw, name="end time")
        status = "PASS"
    except BaseException as error:
        failure = _error_payload(error)
    finally:
        if callable(getattr(port, "close", None)):
            try:
                _invoke(
                    journal,
                    port,
                    operation_id="TLS_SV01_TRACI_CLOSE",
                    method_name="close",
                    traci_method="traci.close",
                    arguments={},
                    encoder=_none,
                )
                close_succeeded = True
            except BaseException as close_error:
                if failure is None:
                    failure = _error_payload(close_error)
                status = "FAIL"
        else:
            status = "FAIL"
            if failure is None:
                failure = {
                    "error_type": "TLSSV01Error",
                    "message": "port has no close capability",
                }

    if not close_succeeded:
        status = "FAIL"
    trace_bytes = journal.close_and_reopen()
    record_count, trace_head = _verify_trace_bytes(trace_bytes)
    if status == "PASS" and record_count != SUCCESS_TRACE_RECORD_COUNT:
        status = "FAIL"
        failure = {
            "error_type": "TLSSV01Error",
            "message": "successful trace record count differs",
        }

    physical: dict[str, Any] | None = None
    physical_bytes: bytes | None = None
    if status == "PASS":
        if compiled is None or start_time is None or end_time is None:
            raise AssertionError("PASS lacks complete physical evidence")
        physical = {
            "compiled_network_sha256": _sha256(inputs.compiled_network_raw),
            "compiled_tls_definition": compiled,
            "domain_scope": DOMAIN_SCOPE,
            "empty_route_sha256": _sha256(inputs.empty_route_raw),
            "environment_role_id": inputs.environment_role_id,
            "execution_constraints": {
                "normal_traci_close": True,
                "prohibited_tls_mutator_call_count": 0,
                "simulation_step_call_count": 0,
                "successful_call_count": SUCCESS_CALL_COUNT,
                "traci_load_call_count": 0,
            },
            "launch_contract_sha256": FROZEN_LAUNCH_CONTRACT_SHA256,
            "live_tls_definitions": live_definitions,
            "offset_observation_semantics": (
                "COMPILED_XML_OFFSET_PLUS_SELECTED_ACTIVE_PROGRAM_PHASE_STATE_"
                "ABSOLUTE_NEXT_SWITCH_NOT_INACTIVE_LOGIC_INDEX"
            ),
            "physical_preimage_schema_version": PHYSICAL_PREIMAGE_SCHEMA_VERSION,
            "runtime_attestation_sha256": _sha256(inputs.runtime_attestation_raw),
            "runtime_lock_sha256": _sha256(inputs.runtime_lock_raw),
            "selected_program_id": inputs.selected_program_id,
            "selected_program_readbacks": readbacks,
            "simulation_time_end": end_time,
            "simulation_time_start": start_time,
        }
        physical_bytes = canonical_json_bytes(physical)

    artifact_payload: dict[str, Any] = {
        "arm_id": inputs.arm_id,
        "artifact_inputs": {
            "compiled_network_sha256": _sha256(inputs.compiled_network_raw),
            "connection_receipt_sha256": _sha256(inputs.connection_receipt_raw),
            "empty_route_sha256": _sha256(inputs.empty_route_raw),
            "launch_contract_sha256": _sha256(inputs.launch_contract_raw),
            "launch_receipt_sha256": _sha256(inputs.launch_receipt_raw),
            "runtime_attestation_sha256": _sha256(inputs.runtime_attestation_raw),
            "runtime_lock_sha256": _sha256(inputs.runtime_lock_raw),
        },
        "domain_scope": DOMAIN_SCOPE,
        "environment_role_id": inputs.environment_role_id,
        "failure": failure,
        "first_step_action": "HOLD",
        "gate_id": "T2-TLS-SV01",
        "gate_status": status,
        "identity": identity,
        "physical_preimage_sha256": (
            _sha256(physical_bytes) if physical_bytes is not None else None
        ),
        "research_execution_authorized": False,
        "run_id": inputs.run_id,
        "runtime_attestation_capture_id": runtime_capture_id,
        "scenario_pair_id": inputs.scenario_pair_id,
        "schema_version": SESSION_SCHEMA_VERSION,
        "selected_program_id": inputs.selected_program_id,
        "trace": {
            "byte_count": len(trace_bytes),
            "head_sha256": trace_head,
            "record_count": record_count,
            "sha256": _sha256(trace_bytes),
        },
    }
    artifact_payload["session_payload_sha256"] = _sha256(canonical_json_bytes(artifact_payload))
    artifact_bytes = canonical_json_bytes(artifact_payload)
    _exclusive_durable_write(session_directory / "tls_sv01_session.json", artifact_bytes)
    return _issue_session_evidence(
        artifact_bytes=artifact_bytes,
        trace_bytes=trace_bytes,
        inputs=inputs,
        physical_preimage_bytes=physical_bytes,
        status=status,
        identity=identity,
    )


@dataclass(frozen=True, slots=True)
class TLSSV01PairDecision:
    artifact_bytes: bytes
    physical_preimage_bytes: bytes
    event_artifact_sha256: str
    no_event_artifact_sha256: str
    _validation_seal: InitVar[object] = None

    def __post_init__(self, _validation_seal: object) -> None:
        if _validation_seal is not _SEAL:
            raise TypeError("TLS-SV01 pair decision is verifier-issued only")

    @property
    def gate_status(self) -> str:
        return "PASS"

    @property
    def research_execution_authorized(self) -> bool:
        return False

    @property
    def first_step_action(self) -> str:
        return "HOLD"


def _reverify_session(value: object) -> TLSSV01SessionEvidence:
    if type(value) is not TLSSV01SessionEvidence:
        raise TypeError("pair member must be exact TLS-SV01 evidence")
    artifact = _parse_canonical_object(value.artifact_bytes, name="TLS-SV01 session artifact")
    payload_digest = artifact.get("session_payload_sha256")
    digest_preimage = dict(artifact)
    digest_preimage.pop("session_payload_sha256", None)
    if (
        type(payload_digest) is not str
        or _SHA.fullmatch(payload_digest) is None
        or _sha256(canonical_json_bytes(digest_preimage)) != payload_digest
    ):
        raise TLSSV01Error("session payload digest differs")
    count, head = _verify_trace_bytes(value.trace_bytes)
    if artifact.get("schema_version") != SESSION_SCHEMA_VERSION:
        raise TLSSV01Error("session artifact schema differs")
    expected = {
        "environment_role_id": value.environment_role_id,
        "scenario_pair_id": value.scenario_pair_id,
        "arm_id": value.arm_id,
        "run_id": value.run_id,
        "selected_program_id": value.selected_program_id,
        "gate_status": value.gate_status,
        "research_execution_authorized": False,
        "first_step_action": "HOLD",
    }
    for key, item in expected.items():
        if artifact.get(key) != item:
            raise TLSSV01Error(f"session artifact {key} differs")
    if artifact.get("identity") != dict(value.identity_ids):
        raise TLSSV01Error("session identity projection differs")
    artifact_inputs = artifact.get("artifact_inputs")
    if type(artifact_inputs) is not dict:
        raise TLSSV01Error("session input binding is absent")
    if artifact_inputs.get("launch_receipt_sha256") != _sha256(
        value.launch_receipt_raw
    ) or artifact_inputs.get("connection_receipt_sha256") != _sha256(value.connection_receipt_raw):
        raise TLSSV01Error("raw execution receipt binding differs")
    launch = _parse_canonical_object(value.launch_receipt_raw, name="launch receipt")
    connection = _parse_canonical_object(value.connection_receipt_raw, name="connection receipt")
    if (
        launch.get("schema_version") != LAUNCH_RECEIPT_SCHEMA_VERSION
        or connection.get("schema_version") != CONNECTION_RECEIPT_SCHEMA_VERSION
    ):
        raise TLSSV01Error("raw execution receipt schema differs")
    identity = dict(value.identity_ids)
    for key in ("launch_id", "process_id"):
        if launch.get(key) != identity.get(key) or connection.get(key) != identity.get(key):
            raise TLSSV01Error(f"raw receipts disagree on {key}")
    for key in ("session_id", "connection_id", "capture_id"):
        if connection.get(key) != identity.get(key):
            raise TLSSV01Error(f"raw connection receipt disagrees on {key}")
    trace = artifact.get("trace")
    if type(trace) is not dict or trace != {
        "byte_count": len(value.trace_bytes),
        "head_sha256": head,
        "record_count": count,
        "sha256": _sha256(value.trace_bytes),
    }:
        raise TLSSV01Error("session trace binding differs")
    if value.gate_status == "PASS":
        if value.physical_preimage_bytes is None:
            raise TLSSV01Error("PASS session lacks a physical preimage")
        _parse_canonical_object(value.physical_preimage_bytes, name="physical preimage")
        if artifact.get("physical_preimage_sha256") != _sha256(value.physical_preimage_bytes):
            raise TLSSV01Error("physical preimage digest differs")
    return value


def verify_tls_sv01_pair(
    event_evidence: object,
    no_event_evidence: object,
) -> TLSSV01PairDecision:
    """Verify raw-identity separation and identity-stripped physical equality."""

    event = _reverify_session(event_evidence)
    no_event = _reverify_session(no_event_evidence)
    if event.gate_status != "PASS" or no_event.gate_status != "PASS":
        raise TLSSV01Error("both pair members must independently PASS")
    if event.arm_id != "EVENT" or no_event.arm_id != "NO_EVENT":
        raise TLSSV01Error("pair arms must be exact EVENT and NO_EVENT")
    for name in ("environment_role_id", "scenario_pair_id", "selected_program_id"):
        if getattr(event, name) != getattr(no_event, name):
            raise TLSSV01Error(f"pair {name} differs")
    if event.run_id == no_event.run_id:
        raise TLSSV01Error("pair run IDs must be distinct")
    if (
        event.launch_receipt_raw == no_event.launch_receipt_raw
        or event.connection_receipt_raw == no_event.connection_receipt_raw
        or event.artifact_bytes == no_event.artifact_bytes
        or event.trace_bytes == no_event.trace_bytes
    ):
        raise TLSSV01Error("pair raw receipts/artifacts/traces must be distinct")
    event_ids = dict(event.identity_ids)
    no_event_ids = dict(no_event.identity_ids)
    if set(event_ids) != {"capture_id", "connection_id", "launch_id", "process_id", "session_id"}:
        raise TLSSV01Error("event identity receipt is incomplete")
    if set(no_event_ids) != set(event_ids):
        raise TLSSV01Error("no-event identity receipt is incomplete")
    if any(event_ids[key] == no_event_ids[key] for key in event_ids):
        raise TLSSV01Error("pair process/session/connection identities are not independent")
    if event.physical_preimage_bytes != no_event.physical_preimage_bytes:
        raise TLSSV01Error("identity-stripped physical preimage bytes differ")
    physical = event.physical_preimage_bytes
    if physical is None:
        raise AssertionError("PASS pair lacks a physical preimage")
    payload = {
        "domain_scope": DOMAIN_SCOPE,
        "event_artifact_sha256": _sha256(event.artifact_bytes),
        "first_step_action": "HOLD",
        "gate_status": "PASS",
        "no_event_artifact_sha256": _sha256(no_event.artifact_bytes),
        "pair_schema_version": PAIR_SCHEMA_VERSION,
        "physical_preimage_sha256": _sha256(physical),
        "raw_receipt_policy": {
            "connection_receipts_distinct": True,
            "launch_receipts_distinct": True,
            "physical_preimage_byte_identical": True,
        },
        "research_execution_authorized": False,
        "scenario_pair_id": event.scenario_pair_id,
        "selected_program_id": event.selected_program_id,
    }
    raw = canonical_json_bytes(payload)
    return TLSSV01PairDecision(
        raw,
        physical,
        payload["event_artifact_sha256"],
        payload["no_event_artifact_sha256"],
        _validation_seal=_SEAL,
    )


@dataclass(frozen=True, slots=True)
class TLSSV01EnvironmentMatrixDecision:
    artifact_bytes: bytes
    pair_decisions: tuple[TLSSV01PairDecision, ...]
    _validation_seal: InitVar[object] = None

    def __post_init__(self, _validation_seal: object) -> None:
        if _validation_seal is not _SEAL:
            raise TypeError("TLS-SV01 matrix decision is verifier-issued only")

    @property
    def gate_status(self) -> str:
        return "PASS"

    @property
    def research_execution_authorized(self) -> bool:
        return False

    @property
    def first_step_action(self) -> str:
        return "HOLD"


def verify_tls_sv01_environment_matrix(
    evidences: Sequence[TLSSV01SessionEvidence],
) -> TLSSV01EnvironmentMatrixDecision:
    """Require exactly 2 programs x 2 independent arms in one environment."""

    if type(evidences) not in {tuple, list} or len(evidences) != 4:
        raise TLSSV01Error("environment matrix must contain exactly four sessions")
    by_key: dict[tuple[str, str], TLSSV01SessionEvidence] = {}
    identity_names = (
        "capture_id",
        "connection_id",
        "launch_id",
        "process_id",
        "session_id",
    )
    all_ids: dict[str, set[str]] = {key: set() for key in identity_names}
    environment: str | None = None
    for raw in evidences:
        evidence = _reverify_session(raw)
        if environment is None:
            environment = evidence.environment_role_id
        elif evidence.environment_role_id != environment:
            raise TLSSV01Error("matrix mixes runtime environments")
        key = (evidence.selected_program_id, evidence.arm_id)
        if key in by_key:
            raise TLSSV01Error("matrix session cell is duplicated")
        by_key[key] = evidence
        for name, value in evidence.identity_ids:
            if value in all_ids[name]:
                raise TLSSV01Error(f"matrix reuses {name}")
            all_ids[name].add(value)
    expected = {(program, arm) for program in PROGRAM_IDS for arm in ("EVENT", "NO_EVENT")}
    if set(by_key) != expected:
        raise TLSSV01Error("matrix does not cover both programs and arms")
    decisions = tuple(
        verify_tls_sv01_pair(by_key[(program, "EVENT")], by_key[(program, "NO_EVENT")])
        for program in PROGRAM_IDS
    )
    payload = {
        "domain_scope": DOMAIN_SCOPE,
        "environment_role_id": environment,
        "first_step_action": "HOLD",
        "gate_status": "PASS",
        "matrix_schema_version": MATRIX_SCHEMA_VERSION,
        "pair_artifact_sha256": [_sha256(item.artifact_bytes) for item in decisions],
        "program_ids": list(PROGRAM_IDS),
        "research_execution_authorized": False,
        "session_count": 4,
    }
    return TLSSV01EnvironmentMatrixDecision(
        canonical_json_bytes(payload), decisions, _validation_seal=_SEAL
    )


__all__ = (
    "CONNECTION_RECEIPT_SCHEMA_VERSION",
    "FROZEN_LAUNCH_CONTRACT_BYTES",
    "FROZEN_LAUNCH_CONTRACT_SHA256",
    "LAUNCH_RECEIPT_SCHEMA_VERSION",
    "OFFSETS_MS",
    "PHASE_DURATIONS_MS",
    "PHASE_NAMES",
    "PHASE_STATES",
    "PROGRAM_IDS",
    "SUCCESS_CALL_COUNT",
    "SUCCESS_TRACE_RECORD_COUNT",
    "TLS_IDS",
    "TLSSV01EnvironmentMatrixDecision",
    "TLSSV01Error",
    "TLSSV01PairDecision",
    "TLSSV01Port",
    "TLSSV01SessionEvidence",
    "TLSSV01SessionInputs",
    "TraciTLSSV01Port",
    "canonical_json_bytes",
    "collect_tls_sv01_session",
    "frozen_launch_contract_bytes",
    "verify_tls_sv01_environment_matrix",
    "verify_tls_sv01_pair",
)
