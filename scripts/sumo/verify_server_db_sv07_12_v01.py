#!/usr/bin/env python3
"""Independent raw replay for server-only DB-SV07--DB-SV12 evidence.

This module never imports TraCI, starts SUMO, or calls ``simulationStep``.  It
replays canonical bytes, both trace layers, exact time/order invariants, route
histories, and the upstream runtime/TLS evidence.  A collector summary is not
accepted as a gate decision.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
import sys
import tarfile
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import InitVar, dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Any

SCHEMA_VERSION = "T2-DB-SV07-SV12-ROLE-ARCHIVE-v0.1.0"
CONTRACT_SCHEMA_VERSION = "T2-DB-SV07-SV12-SERVER-CONTRACT-v0.1.0"
CONTEXT_SCHEMA_VERSION = "T2-DB-SV07-SV12-TRACE-CONTEXT-v0.1.0"
TRACE_SCHEMA_VERSION = "T2-DB-SV07-SV12-LOGICAL-TRACE-v0.1.0"
PROCESS_SCHEMA_VERSION = "T2-DB-SV07-SV12-PROCESS-v0.1.0"
FAILURE_SCHEMA_VERSION = "T2-DB-SV07-SV12-FAILURE-v0.1.0"
SPEC_SCHEMA_VERSION = "T2-DB-SV07-SV12-SERVER-SPEC-v0.1.0"
CROSS_SCHEMA_VERSION = "T2-DB-SV07-SV12-CROSS-ENVIRONMENT-v0.1.0"
DOMAIN_SCOPE = "road_transportation_network_only"
REFERENCE_ROLE = "GPU1_ISOLATED_SUMO_1_25_REFERENCE"
COMPATIBILITY_ROLE = "GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY"
REQUIRED_ROLES = (REFERENCE_ROLE, COMPATIBILITY_ROLE)
RUNTIME_GATES = tuple(f"T2-RUNTIME-SV0{index}" for index in range(1, 5))
PROGRAM_IDS = ("OFFSET_0", "OFFSET_STAGGERED")
CONTRACT_RELATIVE_PATH = "configs/physics/t2_db_sv07_12_server_contract_v0.1.json"
COLLECTOR_RELATIVE_PATH = "scripts/sumo/collect_server_db_sv07_12_v01.py"
TLS_COLLECTOR_RELATIVE_PATH = "scripts/sumo/collect_server_tls_sv01_v05.py"
MAX_ARCHIVE_BYTES = 128_000_000
MAX_MEMBER_BYTES = 72_000_000
MAX_MEMBERS = 128
MAX_TRACE_BYTES = 64_000_000
MAX_JSON_BYTES = 2_000_000
STEP_MS = 500
EVENT_MS = 1_500_000
ISSUE_MS = 1_560_000
MAX_VEHICLE_SPEED_MPS = 13.89
MAX_STEP_DISPLACEMENT_M = MAX_VEHICLE_SPEED_MPS * (STEP_MS / 1000.0)
FREE_FLOW_500M_TIME_US = 35_997_120
LANE_LENGTH_AUTHORITY = (
    "every_traci_lane_getLength_binary64_must_equal_the_archived_"
    "compiled_network_XML_lane_length_binary64"
)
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
FORMAL_BLOCKERS = (
    "CURRENT_COLLECTOR_PROCESS_EXECUTED_RUNTIME_BINDING_UNIMPLEMENTED",
    "SUMO_CHILD_PROCESS_EXE_CMDLINE_ENVIRONMENT_BINDING_UNIMPLEMENTED",
    "SOURCE_COMMIT_OBJECT_BINDING_UNIMPLEMENTED",
    "MACHINE_EFFECT_NOT_IDENTIFIABLE_FROM_CONFOUNDED_ROLE_PAIR",
)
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
_SEAL = object()


class VerificationError(ValueError):
    """Raw evidence is malformed, incomplete, reordered, or scientifically false."""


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


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _object(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise VerificationError(f"{name} must be an object with string keys")
    return value


def _keys(value: object, expected: Iterable[str], *, name: str) -> dict[str, Any]:
    result = _object(value, name=name)
    if set(result) != set(expected):
        raise VerificationError(f"{name} has extra or missing keys")
    return result


def _array(value: object, *, name: str) -> list[Any]:
    if type(value) is not list:
        raise VerificationError(f"{name} must be an array")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise VerificationError(f"{name} is not a strict identifier")
    return value


def _sha(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA.fullmatch(value) is None:
        raise VerificationError(f"{name} is not lowercase SHA-256 hexadecimal")
    return value


def _commit(value: object) -> str:
    if type(value) is not str or _COMMIT.fullmatch(value) is None:
        raise VerificationError("source_commit is not a full lowercase Git commit")
    return value


def _integer(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise VerificationError(f"{name} must be an exact integer >= {minimum}")
    return value


def _parse_canonical_object(raw: bytes, *, name: str, maximum: int) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum:
        raise VerificationError(f"{name} byte count is outside its bound")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise VerificationError(f"{name} is not strict UTF-8 JSON") from error
    value = _object(value, name=name)
    if raw != _canonical_json(value):
        raise VerificationError(f"{name} is not canonical JSON")
    return value


def _parse_json_object(raw: bytes, *, name: str, maximum: int) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum:
        raise VerificationError(f"{name} byte count is outside its bound")
    try:
        return _object(json.loads(raw), name=name)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise VerificationError(f"{name} is not UTF-8 JSON") from error


def _decode(value: object, *, name: str, depth: int = 0) -> object:
    if depth > 8:
        raise VerificationError(f"{name} exceeds its depth bound")
    encoded = _keys(value, {"kind", "value"}, name=name)
    kind = encoded["kind"]
    raw = encoded["value"]
    if kind == "null" and raw is None:
        return None
    if kind == "boolean" and type(raw) is bool:
        return raw
    if kind == "integer" and type(raw) is int and -(1 << 63) <= raw < (1 << 63):
        return raw
    if kind == "binary64" and type(raw) is str:
        if raw == "nan":
            return float("nan")
        if raw == "+inf":
            return float("inf")
        if raw == "-inf":
            return float("-inf")
        try:
            result = float.fromhex(raw)
        except ValueError as error:
            raise VerificationError(f"{name} has invalid binary64 hexadecimal") from error
        if not math.isfinite(result) or result.hex() != raw:
            raise VerificationError(f"{name} binary64 encoding is not canonical")
        return result
    if kind == "string" and type(raw) is str and len(raw.encode("utf-8")) <= 16_384:
        return raw
    if kind in {"list", "tuple"}:
        items = _array(raw, name=f"{name} sequence")
        if len(items) > 20_000:
            raise VerificationError(f"{name} sequence exceeds its item bound")
        decoded = [
            _decode(item, name=f"{name}[{index}]", depth=depth + 1)
            for index, item in enumerate(items)
        ]
        return tuple(decoded) if kind == "tuple" else decoded
    if kind == "object":
        mapping = _object(raw, name=f"{name} mapping")
        if len(mapping) > 20_000:
            raise VerificationError(f"{name} mapping exceeds its item bound")
        return {
            key: _decode(mapping[key], name=f"{name}.{key}", depth=depth + 1)
            for key in sorted(mapping)
        }
    raise VerificationError(f"{name} has an unsupported tagged value")


@dataclass(frozen=True, slots=True)
class TraceCall:
    call_index: int
    intent_record_index: int
    intent_sha256: str
    operation: str
    time_ms: int
    arguments: object
    receipt_record_index: int
    receipt_sha256: str
    result: object


@dataclass(frozen=True, slots=True)
class ParsedTrace:
    calls: tuple[TraceCall, ...]
    context: Mapping[str, Any]
    context_sha256: str
    head_sha256: str
    record_count: int


def parse_logical_trace_bytes(context_raw: bytes, trace_raw: bytes) -> ParsedTrace:
    """Replay the complete alternating INTENT/RECEIPT hash chain."""

    context = _keys(
        _parse_canonical_object(context_raw, name="trace context", maximum=MAX_JSON_BYTES),
        {
            "collector_sha256",
            "contract_sha256",
            "domain_scope",
            "network_sha256",
            "role_id",
            "run_id",
            "runtime_attestation_sha256",
            "schema_version",
            "session_id",
            "source_commit",
            "tls_evidence_sha256",
        },
        name="trace context",
    )
    if (
        context["schema_version"] != CONTEXT_SCHEMA_VERSION
        or context["domain_scope"] != DOMAIN_SCOPE
    ):
        raise VerificationError("trace context schema/domain differs")
    for key in (
        "collector_sha256",
        "contract_sha256",
        "network_sha256",
        "runtime_attestation_sha256",
        "tls_evidence_sha256",
    ):
        _sha(context[key], name=f"trace context {key}")
    _identifier(context["role_id"], name="trace role_id")
    _identifier(context["run_id"], name="trace run_id")
    _identifier(context["session_id"], name="trace session_id")
    _commit(context["source_commit"])
    if type(trace_raw) is not bytes or not trace_raw or len(trace_raw) > MAX_TRACE_BYTES:
        raise VerificationError("logical trace byte count is outside its bound")
    lines = trace_raw.splitlines(keepends=True)
    if b"".join(lines) != trace_raw or any(not line.endswith(b"\n") for line in lines):
        raise VerificationError("logical trace line framing differs")
    if len(lines) % 2 != 0:
        raise VerificationError("logical trace does not alternate complete call pairs")
    context_sha = _sha256(context_raw)
    head = context_sha
    calls: list[TraceCall] = []
    for call_index in range(1, len(lines) // 2 + 1):
        intent = _keys(
            _parse_canonical_object(
                lines[2 * call_index - 2],
                name=f"trace intent {call_index}",
                maximum=MAX_JSON_BYTES,
            ),
            {
                "arguments",
                "call_index",
                "context_sha256",
                "operation",
                "phase",
                "previous_record_sha256",
                "record_index",
                "record_sha256",
                "schema_version",
                "session_id",
                "time_ms",
            },
            name=f"trace intent {call_index}",
        )
        intent_sha = _sha(intent["record_sha256"], name="intent record SHA-256")
        intent_payload = dict(intent)
        del intent_payload["record_sha256"]
        operation = intent["operation"]
        if (
            intent["schema_version"] != TRACE_SCHEMA_VERSION
            or intent["session_id"] != context["session_id"]
            or intent["context_sha256"] != context_sha
            or intent["phase"] != "INTENT"
            or intent["call_index"] != call_index
            or intent["record_index"] != 2 * call_index - 1
            or intent["previous_record_sha256"] != head
            or _sha256(_canonical_json(intent_payload)) != intent_sha
            or type(operation) is not str
            or not operation.startswith(("traci.", "controller."))
        ):
            raise VerificationError("trace intent identity/order/hash differs")
        time_ms = _integer(intent["time_ms"], name="trace intent time_ms")
        arguments = _decode(intent["arguments"], name="trace intent arguments")

        receipt = _keys(
            _parse_canonical_object(
                lines[2 * call_index - 1],
                name=f"trace receipt {call_index}",
                maximum=MAX_JSON_BYTES,
            ),
            {
                "call_index",
                "context_sha256",
                "error",
                "intent_record_sha256",
                "operation",
                "outcome",
                "phase",
                "previous_record_sha256",
                "record_index",
                "record_sha256",
                "result",
                "schema_version",
                "session_id",
                "time_ms",
            },
            name=f"trace receipt {call_index}",
        )
        receipt_sha = _sha(receipt["record_sha256"], name="receipt record SHA-256")
        receipt_payload = dict(receipt)
        del receipt_payload["record_sha256"]
        if (
            receipt["schema_version"] != TRACE_SCHEMA_VERSION
            or receipt["session_id"] != context["session_id"]
            or receipt["context_sha256"] != context_sha
            or receipt["phase"] != "RECEIPT"
            or receipt["call_index"] != call_index
            or receipt["record_index"] != 2 * call_index
            or receipt["previous_record_sha256"] != intent_sha
            or receipt["intent_record_sha256"] != intent_sha
            or receipt["operation"] != operation
            or receipt["time_ms"] != time_ms
            or receipt["outcome"] != "RETURN"
            or _decode(receipt["error"], name="trace receipt error") is not None
            or _sha256(_canonical_json(receipt_payload)) != receipt_sha
        ):
            raise VerificationError("trace receipt identity/order/hash/outcome differs")
        result = _decode(receipt["result"], name="trace receipt result")
        calls.append(
            TraceCall(
                call_index,
                2 * call_index - 1,
                intent_sha,
                operation,
                time_ms,
                arguments,
                2 * call_index,
                receipt_sha,
                result,
            )
        )
        head = receipt_sha
    return ParsedTrace(
        tuple(calls),
        MappingProxyType(dict(context)),
        context_sha,
        head,
        len(lines),
    )


def _python_literal(value: object) -> str:
    if value is None or type(value) in {bool, int, str}:
        return repr(value)
    if type(value) is float:
        if not math.isfinite(value):
            raise VerificationError("native trace argument contains non-finite binary64")
        return repr(value)
    if type(value) is list:
        return "[" + ", ".join(_python_literal(item) for item in value) + "]"
    if type(value) is tuple:
        body = ", ".join(_python_literal(item) for item in value)
        if len(value) == 1:
            body += ","
        return "(" + body + ")"
    raise VerificationError("native trace argument uses a forbidden type")


def expected_native_trace_bytes(trace: ParsedTrace) -> bytes:
    lines: list[str] = []
    for call in trace.calls:
        if not call.operation.startswith("traci."):
            continue
        arguments = call.arguments
        if type(arguments) is not list:
            raise VerificationError("TraCI call arguments are not a top-level list")
        lines.append(
            f"{call.operation}("
            + ", ".join(_python_literal(argument) for argument in arguments)
            + ")"
        )
    lines.append("traci.close()")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _string_list(value: object, *, name: str, sorted_unique: bool = True) -> list[str]:
    if type(value) not in {list, tuple} or any(type(item) is not str for item in value):
        raise VerificationError(f"{name} is not a string sequence")
    result = list(value)
    if sorted_unique and (result != sorted(result) or len(result) != len(set(result))):
        raise VerificationError(f"{name} is not sorted and unique")
    return result


def _result_object(call: TraceCall, *, operation: str) -> dict[str, Any]:
    if call.operation != operation:
        raise VerificationError(f"expected {operation}, observed {call.operation}")
    return _object(call.result, name=f"{operation} result")


def _argument_object(call: TraceCall, *, operation: str) -> dict[str, Any]:
    if call.operation != operation:
        raise VerificationError(f"expected {operation}, observed {call.operation}")
    return _object(call.arguments, name=f"{operation} arguments")


def _exact_operations(trace: ParsedTrace, operations: Sequence[str], *, name: str) -> None:
    observed = [call.operation for call in trace.calls]
    if observed != list(operations):
        raise VerificationError(f"{name} operation order/universe differs")


def _round_half_even_ratio(numerator: int, denominator: int) -> int:
    if (
        type(numerator) is not int
        or type(denominator) is not int
        or numerator < 0
        or denominator <= 0
    ):
        raise VerificationError("half-even ratio arguments are invalid")
    quotient, remainder = divmod(numerator, denominator)
    doubled = 2 * remainder
    if doubled > denominator or (doubled == denominator and quotient % 2 == 1):
        quotient += 1
    return quotient


def exact_free_flow_time_us(edge_length_um: int) -> int:
    """Frozen integer implementation of round_half_even(L*1e6/13,890,000)."""

    return _round_half_even_ratio(edge_length_um * 1_000_000, 13_890_000)


def _validate_algorithm_vectors() -> None:
    if (
        exact_free_flow_time_us(500_000_000) != FREE_FLOW_500M_TIME_US
        or exact_free_flow_time_us(300_000_000) != 21_598_272
    ):
        raise VerificationError("frozen free-flow half-even vectors differ")


def _internal_road_between(from_edge: str, to_edge: str) -> str:
    matches = [
        road_id
        for road_id, adjacency in INTERNAL_ADJACENCY.items()
        if adjacency == (from_edge, to_edge)
    ]
    if len(matches) != 1:
        raise VerificationError("frozen external-edge pair lacks one internal-road authority")
    return matches[0]


def _route_road_sequence(route_id: str) -> tuple[str, ...]:
    edges = ROUTES[route_id]
    result: list[str] = [edges[0]]
    for from_edge, to_edge in zip(edges, edges[1:], strict=False):
        result.extend((_internal_road_between(from_edge, to_edge), to_edge))
    return tuple(result)


def _require_calls_at_time(
    calls: Sequence[TraceCall],
    expected_time_ms: int,
    *,
    name: str,
) -> None:
    if any(call.time_ms != expected_time_ms for call in calls):
        raise VerificationError(f"{name} logical times differ")


def _validate_ledger_chain(
    trace: ParsedTrace,
    *,
    expected_vehicle_ids: Iterable[str],
) -> dict[int, tuple[dict[str, Any], str]]:
    expected_universe = set(expected_vehicle_ids)
    if not expected_universe or any(type(value) is not str for value in expected_universe):
        raise VerificationError("ledger expected vehicle universe is invalid")
    cumulative_departed: set[str] = set()
    cumulative_arrived: set[str] = set()
    receipts: dict[int, tuple[dict[str, Any], str]] = {}
    for index, call in enumerate(trace.calls):
        if call.operation != "controller.ledger.flush":
            continue
        if index < 3:
            raise VerificationError("ledger marker lacks its three raw getters")
        departed_call, arrived_call, active_call = trace.calls[index - 3 : index]
        if [item.operation for item in (departed_call, arrived_call, active_call)] != [
            "traci.simulation.getDepartedIDList",
            "traci.simulation.getArrivedIDList",
            "traci.vehicle.getIDList",
        ]:
            raise VerificationError("ledger raw getter order differs")
        if any(item.arguments != [] for item in (departed_call, arrived_call, active_call)):
            raise VerificationError("ledger raw getters unexpectedly have arguments")
        if any(item.time_ms != call.time_ms for item in (departed_call, arrived_call, active_call)):
            raise VerificationError("ledger raw getter times differ")
        departed = _string_list(departed_call.result, name="departed IDs")
        arrived = _string_list(arrived_call.result, name="arrived IDs")
        active = _string_list(active_call.result, name="active IDs")
        observed_ids = set(departed) | set(arrived) | set(active)
        if not observed_ids.issubset(expected_universe):
            raise VerificationError("ledger contains a vehicle outside the isolated session")
        if set(departed) & cumulative_departed:
            raise VerificationError("ledger reports a duplicate vehicle departure")
        if any(vehicle_id not in cumulative_departed for vehicle_id in arrived):
            raise VerificationError("ledger reports an arrival without a prior departure receipt")
        cumulative_departed.update(departed)
        if set(arrived) & cumulative_arrived:
            raise VerificationError("ledger reports a duplicate vehicle arrival")
        cumulative_arrived.update(arrived)
        expected_active = sorted(cumulative_departed - cumulative_arrived)
        if active != expected_active:
            raise VerificationError("ledger active IDs differ from departed-minus-arrived state")
        arguments = _argument_object(call, operation="controller.ledger.flush")
        result = _result_object(call, operation="controller.ledger.flush")
        expected = {
            "active_ids": active,
            "arrived_step_ids": arrived,
            "cumulative_departed_ids": sorted(cumulative_departed),
            "departed_step_ids": departed,
        }
        if arguments != {"time_ms": call.time_ms} or result != expected:
            raise VerificationError("ledger marker does not exactly bind raw getters")
        if call.time_ms in receipts:
            raise VerificationError("duplicate ledger receipt time")
        receipts[call.time_ms] = (result, call.receipt_sha256)
    return receipts


def _assert_mutators_follow_departure(trace: ParsedTrace) -> None:
    cumulative: set[str] = set()
    for call in trace.calls:
        if call.operation == "controller.ledger.flush":
            result = _result_object(call, operation=call.operation)
            cumulative = set(
                _string_list(
                    result.get("cumulative_departed_ids"),
                    name="cumulative departed IDs",
                )
            )
        if call.operation in MUTATOR_OPERATIONS:
            arguments = call.arguments
            if type(arguments) is not list or not arguments or type(arguments[0]) is not str:
                raise VerificationError("vehicle mutator lacks an exact vehicle ID")
            if arguments[0] not in cumulative:
                raise VerificationError("vehicle mutator precedes its departed ledger receipt")


def audit_previous_step_and_empty_edge(
    trace: ParsedTrace,
    production_controller: object | None = None,
) -> dict[str, object]:
    operations = [
        "traci.simulation.getTime",
        "traci.edge.getLastStepVehicleNumber",
        "traci.edge.getLastStepMeanSpeed",
        "traci.edge.getLastStepVehicleIDs",
        "traci.simulationStep",
        "traci.simulation.getTime",
        "traci.simulation.getDepartedIDList",
        "traci.simulation.getArrivedIDList",
        "traci.vehicle.getIDList",
        "controller.ledger.flush",
        "traci.edge.getLastStepVehicleNumber",
        "traci.edge.getLastStepMeanSpeed",
        "traci.edge.getLastStepVehicleIDs",
        "traci.vehicle.getSpeed",
        "controller.previous_step_sample.flush",
        "traci.edge.getLastStepVehicleNumber",
        "traci.edge.getLastStepMeanSpeed",
        "controller.production.empty_edge_fallback.flush",
    ]
    _exact_operations(trace, operations, name="DB-SV07/08")
    calls = trace.calls
    _require_calls_at_time(calls[:4], 0, name="DB-SV07/08 pre-step calls")
    _require_calls_at_time(calls[4:], STEP_MS, name="DB-SV07/08 completed-step calls")
    ledgers = _validate_ledger_chain(trace, expected_vehicle_ids={PREVIOUS_STEP_ID})
    if calls[0].arguments != [] or calls[0].result != 0.0:
        raise VerificationError("DB-SV07 pre-step time is not exact zero")
    if (
        calls[1].arguments != ["l_w"]
        or calls[1].result != 0
        or calls[2].arguments != ["l_w"]
        or type(calls[2].result) is not float
        or calls[3].arguments != ["l_w"]
        or _string_list(calls[3].result, name="pre-step edge IDs") != []
    ):
        raise VerificationError("DB-SV07 controlled pre-step edge evidence differs")
    if (
        calls[4].time_ms != STEP_MS
        or calls[4].arguments != [0.5]
        or type(calls[4].result) is not list
        or calls[4].result != []
        or calls[5].arguments != []
        or calls[5].result != 0.5
    ):
        raise VerificationError("DB-SV07 exact first simulation step differs")
    ledger, ledger_sha = ledgers[STEP_MS]
    if (
        ledger["departed_step_ids"] != [PREVIOUS_STEP_ID]
        or ledger["active_ids"] != [PREVIOUS_STEP_ID]
        or ledger["arrived_step_ids"] != []
    ):
        raise VerificationError("DB-SV07 completed-step ledger differs")
    mean_speed = calls[11].result
    vehicle_speed = calls[13].result
    if (
        calls[10].arguments != ["l_w"]
        or calls[10].result != 1
        or calls[11].arguments != ["l_w"]
        or type(mean_speed) is not float
        or not math.isfinite(mean_speed)
        or mean_speed < 0.0
        or calls[12].arguments != ["l_w"]
        or _string_list(calls[12].result, name="completed-step edge IDs") != [PREVIOUS_STEP_ID]
        or calls[13].arguments != [PREVIOUS_STEP_ID]
        or type(vehicle_speed) is not float
        or not math.isfinite(vehicle_speed)
        or mean_speed.hex() != vehicle_speed.hex()
    ):
        raise VerificationError("DB-SV07 completed previous-step edge evidence differs")
    previous_arguments = _argument_object(
        calls[14], operation="controller.previous_step_sample.flush"
    )
    previous_result = _result_object(calls[14], operation="controller.previous_step_sample.flush")
    if previous_arguments != {"edge_id": "l_w", "sample_time_ms": STEP_MS} or previous_result != {
        "completed_interval_ms": [0, STEP_MS],
        "count": 1,
        "ledger_receipt_sha256": ledger_sha,
        "mean_speed_binary64": mean_speed.hex(),
        "vehicle_ids": [PREVIOUS_STEP_ID],
        "vehicle_speed_binary64": vehicle_speed.hex(),
    }:
        raise VerificationError("DB-SV07 completed interval marker differs from raw calls")

    _validate_algorithm_vectors()
    if production_controller is not None and (
        production_controller.occupied_sample_travel_time_us(500, 0, None)
        != exact_free_flow_time_us(500_000_000)
        or production_controller.free_flow_travel_time_us(300)
        != exact_free_flow_time_us(300_000_000)
    ):
        raise VerificationError("production fallback functions differ from exact replay")
    empty_speed = calls[16].result
    if (
        calls[15].arguments != ["u_e"]
        or calls[15].result != 0
        or calls[16].arguments != ["u_e"]
        or type(empty_speed) is not float
    ):
        raise VerificationError("DB-SV08 zero-count raw getter evidence differs")
    empty_arguments = _argument_object(
        calls[17], operation="controller.production.empty_edge_fallback.flush"
    )
    empty_result = _result_object(
        calls[17], operation="controller.production.empty_edge_fallback.flush"
    )
    rendered = (
        "nan"
        if math.isnan(empty_speed)
        else "+inf"
        if math.isinf(empty_speed) and empty_speed > 0
        else "-inf"
        if math.isinf(empty_speed)
        else empty_speed.hex()
    )
    if empty_arguments != {"edge_id": "u_e", "sample_time_ms": STEP_MS} or empty_result != {
        "count": 0,
        "fallback_300m_travel_time_us": exact_free_flow_time_us(300_000_000),
        "fallback_500m_travel_time_us": exact_free_flow_time_us(500_000_000),
        "normalized_mean_speed": None,
        "production_function": "occupied_sample_travel_time_us",
        "raw_mean_speed_binary64": rendered,
        "raw_mean_speed_consumed": False,
    }:
        raise VerificationError("DB-SV08 fallback does not safely ignore the raw speed")
    _assert_mutators_follow_departure(trace)
    return {
        "db_sv07_raw_replay_check_passed": True,
        "db_sv08_raw_replay_check_passed": True,
        "free_flow_300m_time_us": exact_free_flow_time_us(300_000_000),
        "free_flow_500m_time_us": exact_free_flow_time_us(500_000_000),
    }


def audit_pending_mutation(
    trace: ParsedTrace,
    *,
    production_files: Mapping[str, bytes] | None = None,
    production_controller: object | None = None,
    behaviour_contract_raw: bytes | None = None,
    bundle_raw: bytes | None = None,
) -> dict[str, object]:
    operations = [
        "traci.simulation.getTime",
        "traci.vehicle.getLoadedIDList",
        "traci.simulationStep",
        "traci.simulation.getTime",
        "traci.simulation.getDepartedIDList",
        "traci.simulation.getArrivedIDList",
        "traci.vehicle.getIDList",
        "controller.ledger.flush",
        "controller.pending_snapshot.flush",
        "controller.production.b1_issue.flush",
        "traci.simulationStep",
        "traci.simulation.getTime",
        "traci.simulation.getDepartedIDList",
        "traci.simulation.getArrivedIDList",
        "traci.vehicle.getIDList",
        "controller.ledger.flush",
        "traci.vehicle.getRoadID",
        "traci.vehicle.getLaneID",
        "traci.vehicle.getRouteIndex",
        "traci.vehicle.getLanePosition",
        "traci.vehicle.getRoute",
        "controller.production.b1_deferred_decision.flush",
        "traci.vehicle.setRoute",
        "traci.vehicle.getRoute",
        "controller.production.post_departure_mutation.flush",
    ]
    _exact_operations(trace, operations, name="DB-SV10 production deferred path")
    calls = trace.calls
    _require_calls_at_time(calls[:2], 0, name="DB-SV10 initial calls")
    _require_calls_at_time(calls[2:10], ISSUE_MS, name="DB-SV10 issue calls")
    departure_time_ms = 1_560_500
    _require_calls_at_time(
        calls[10:],
        departure_time_ms,
        name="DB-SV10 departure/mutation calls",
    )
    loaded = _string_list(calls[1].result, name="loaded future IDs")
    if calls[0].arguments != [] or calls[1].arguments != [] or calls[0].result != 0.0:
        raise VerificationError("DB-SV10 exact initial getter calls differ")
    if loaded != [PENDING_ID]:
        raise VerificationError("DB-SV10 future vehicle is not loaded at exact zero")
    if (
        calls[2].arguments != [1560.0]
        or type(calls[2].result) is not list
        or calls[2].result != []
        or calls[3].arguments != []
        or calls[3].result != 1560.0
    ):
        raise VerificationError("DB-SV10 issue step/time differs")
    ledgers = _validate_ledger_chain(trace, expected_vehicle_ids={PENDING_ID})
    issue_ledger, issue_ledger_sha = ledgers[ISSUE_MS]
    if issue_ledger["cumulative_departed_ids"] or issue_ledger["active_ids"]:
        raise VerificationError("DB-SV10 pending vehicle appears in the issue ledger")
    pending_marker = calls[8]
    if _argument_object(pending_marker, operation=pending_marker.operation) != {
        "time_ms": ISSUE_MS
    } or _result_object(pending_marker, operation=pending_marker.operation) != {
        "loaded_ids": loaded,
        "pending_ids": [PENDING_ID],
        "vehicle_mutator_call_count": 0,
    }:
        raise VerificationError("DB-SV10 pending snapshot differs")
    issue_marker = calls[9]
    issue_marker_result = _result_object(issue_marker, operation=issue_marker.operation)
    if (
        _argument_object(issue_marker, operation=issue_marker.operation)
        != {"ledger_receipt_sha256": issue_ledger_sha}
        or issue_marker_result.get("pending_vehicle_is_deferred") is not True
        or set(issue_marker_result) != {"artifact_sha256", "pending_vehicle_is_deferred"}
    ):
        raise VerificationError("DB-SV10 production issue marker differs")
    _sha(issue_marker_result["artifact_sha256"], name="DB-SV10 issue artifact SHA-256")
    if (
        calls[10].arguments != [1560.5]
        or type(calls[10].result) is not list
        or calls[10].result != []
        or calls[11].arguments != []
        or calls[11].result != 1560.5
    ):
        raise VerificationError("DB-SV10 exact deferred departure step/time differs")
    departure_ledger, departure_sha = ledgers[departure_time_ms]
    if departure_ledger["departed_step_ids"] != [PENDING_ID] or departure_ledger["active_ids"] != [
        PENDING_ID
    ]:
        raise VerificationError("DB-SV10 deferred departure ledger differs")
    expected_old = list(ROUTES["LU_VIA_X1"])
    road, lane, route_index, lane_position, route = (calls[index].result for index in range(16, 21))
    if (
        calls[16].arguments != [PENDING_ID]
        or calls[17].arguments != [PENDING_ID]
        or calls[18].arguments != [PENDING_ID]
        or calls[19].arguments != [PENDING_ID]
        or calls[20].arguments != [PENDING_ID]
        or road != "l_w"
        or lane not in EXTERNAL_LANES["l_w"]
        or route_index != 0
        or type(lane_position) is not float
        or not 0.0 <= lane_position < 500.0
        or _string_list(route, name="deferred old route", sorted_unique=False) != expected_old
    ):
        raise VerificationError("DB-SV10 departure vehicle state differs")
    deferred_marker = calls[21]
    deferred_result = _result_object(deferred_marker, operation=deferred_marker.operation)
    target = list(ROUTES["LU_VIA_X2"])
    if (
        _argument_object(deferred_marker, operation=deferred_marker.operation)
        != {
            "departure_ledger_receipt_sha256": departure_sha,
            "issue_marker_sha256": issue_marker.receipt_sha256,
        }
        or set(deferred_result)
        != {"artifact_sha256", "mutator_required", "target_edge_ids", "vehicle_id"}
        or deferred_result["mutator_required"] is not True
        or deferred_result["target_edge_ids"] != target
        or deferred_result["vehicle_id"] != PENDING_ID
    ):
        raise VerificationError("DB-SV10 production deferred marker differs")
    _sha(deferred_result["artifact_sha256"], name="DB-SV10 deferred artifact SHA-256")
    setter, getter, mutation_marker = calls[22:25]
    if (
        setter.arguments != [PENDING_ID, target]
        or setter.result is not None
        or getter.arguments != [PENDING_ID]
        or _string_list(getter.result, name="deferred route readback", sorted_unique=False)
        != target
        or _argument_object(mutation_marker, operation=mutation_marker.operation)
        != {"deferred_decision_marker_sha256": deferred_marker.receipt_sha256}
        or _result_object(mutation_marker, operation=mutation_marker.operation)
        != {
            "departure_ledger_receipt_sha256": departure_sha,
            "readback_edge_ids": target,
            "set_route_edge_ids": target,
            "vehicle_id": PENDING_ID,
        }
    ):
        raise VerificationError("DB-SV10 production-driven mutator/readback differs")
    _assert_mutators_follow_departure(trace)

    if production_files is not None:
        if not all(
            value is not None
            for value in (production_controller, behaviour_contract_raw, bundle_raw)
        ):
            raise VerificationError("production replay dependencies are incomplete")
        expected_issue = production_controller.build_b1_issue_record(
            behaviour_contract_raw,
            bundle_raw,
            production_files["b1_signal_receipt.json"],
            production_files["issue_vehicle_ledger.json"],
            production_files["decision_ledger.json"],
        ).canonical_json_bytes
        if expected_issue != production_files["issue_record.json"]:
            raise VerificationError("production B1 issue exact-byte replay differs")
        expected_deferred = production_controller.build_b1_deferred_departure_record(
            behaviour_contract_raw,
            bundle_raw,
            production_files["b1_signal_receipt.json"],
            production_files["issue_record.json"],
            production_files["departure_receipt.json"],
            production_files["decision_ledger.json"],
        ).canonical_json_bytes
        if expected_deferred != production_files["deferred_decision.json"]:
            raise VerificationError("production B1 deferred exact-byte replay differs")
        if issue_marker_result.get("artifact_sha256") != _sha256(
            expected_issue
        ) or deferred_result.get("artifact_sha256") != _sha256(expected_deferred):
            raise VerificationError("production DB-SV10 marker/artifact binding differs")
    return {
        "db_sv10_raw_replay_check_passed": True,
        "production_deferred_path_replayed": production_files is not None,
        "vehicle_mutator_call_count": 1,
    }


def _collapsed(values: Sequence[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        if not result or result[-1] != value:
            result.append(value)
    return result


def _authoritative_road_length(
    road_id: str,
    expected_lane_lengths: Mapping[str, float],
) -> float:
    lane_ids = (
        (INTERNAL_LANE_BY_ROAD[road_id],)
        if road_id.startswith(":")
        else tuple(sorted(EXTERNAL_LANES[road_id]))
    )
    if any(lane_id not in expected_lane_lengths for lane_id in lane_ids):
        raise VerificationError("compiled network omits a route segment lane")
    values = [expected_lane_lengths[lane_id] for lane_id in lane_ids]
    if any(
        type(value) is not float
        or not math.isfinite(value)
        or value <= 0.0
        or value.hex() != values[0].hex()
        for value in values
    ):
        raise VerificationError("compiled route segment lane lengths differ")
    return values[0]


def _validate_route_progression(
    route_id: str,
    state_history: Sequence[tuple[int, str, str, float, float]],
    *,
    expected_lane_lengths: Mapping[str, float],
) -> tuple[list[str], list[str]]:
    if not state_history:
        raise VerificationError("DB-SV11 route has no active state history")
    expected_roads = list(_route_road_sequence(route_id))
    if len(expected_roads) != len(set(expected_roads)):
        raise VerificationError("frozen DB-SV11 route repeats a road segment")
    observed_roads = [row[1] for row in state_history]
    collapsed_roads = _collapsed(observed_roads)
    if collapsed_roads != expected_roads:
        raise VerificationError("DB-SV11 omits, repeats, or jumps a required road segment")

    lanes_by_road: dict[str, list[str]] = {road_id: [] for road_id in expected_roads}
    for _, road_id, lane_id, _, _ in state_history:
        lanes_by_road[road_id].append(lane_id)
        if road_id.startswith(":") and lane_id != INTERNAL_LANE_BY_ROAD[road_id]:
            raise VerificationError("DB-SV11 internal road uses a non-authoritative lane")
    edges = ROUTES[route_id]
    for from_edge, to_edge in zip(edges, edges[1:], strict=False):
        internal_road = _internal_road_between(from_edge, to_edge)
        from_lane, to_lane = MOVEMENT_LANES_BY_INTERNAL_ROAD[internal_road]
        if (
            not lanes_by_road[internal_road]
            or lanes_by_road[from_edge][-1] != from_lane
            or lanes_by_road[to_edge][0] != to_lane
        ):
            raise VerificationError("DB-SV11 external/internal movement-lane binding differs")

    segment_lengths = {
        road_id: _authoritative_road_length(road_id, expected_lane_lengths)
        for road_id in expected_roads
    }
    upper = math.nextafter(MAX_STEP_DISPLACEMENT_M, math.inf)
    if any(
        segment_lengths[road_id] <= upper for road_id in expected_roads if road_id.startswith(":")
    ):
        raise VerificationError("compiled internal road is too short for guaranteed observation")
    segment_starts: dict[str, float] = {}
    total_length = 0.0
    for road_id in expected_roads:
        segment_starts[road_id] = total_length
        total_length += segment_lengths[road_id]
    progress = [
        segment_starts[road_id] + lane_position for _, road_id, _, lane_position, _ in state_history
    ]
    if progress[0] < 0.0 or progress[0] > upper:
        raise VerificationError("DB-SV11 first active state is unreachable from route origin")
    for previous, current in zip(progress, progress[1:], strict=False):
        displacement = current - previous
        if displacement < 0.0 or displacement > upper:
            raise VerificationError("DB-SV11 per-step global progress is nonphysical")
    remaining = total_length - progress[-1]
    if remaining <= 0.0 or remaining > upper:
        raise VerificationError("DB-SV11 arrival is unreachable from the last active state")
    return expected_roads, [road_id for road_id in expected_roads if road_id.startswith(":")]


def audit_route_completion(
    trace: ParsedTrace,
    route_id: str,
    *,
    expected_lane_lengths: Mapping[str, float],
) -> dict[str, object]:
    """Derive DB-SV11 only from every raw state call, never its summary counts."""

    if route_id not in ROUTES:
        raise VerificationError("DB-SV11 route ID is not frozen")
    expected = list(ROUTES[route_id])
    vehicle_id = f"dbsv_route_{route_id}"
    ledgers = _validate_ledger_chain(trace, expected_vehicle_ids={vehicle_id})
    index = 0
    expected_time_ms = STEP_MS
    previous_route_index = -1
    previously_active = False
    departed_all: list[str] = []
    arrived_all: list[str] = []
    external_roads: list[str] = []
    internal_roads: list[str] = []
    event_lanes: list[str] = []
    state_history: list[tuple[int, str, str, float, float]] = []
    terminal_time_ms: int | None = None
    while index < len(trace.calls):
        if trace.calls[index].operation == "controller.route_terminal.flush":
            break
        if index + 7 >= len(trace.calls):
            raise VerificationError("DB-SV11 step trace is truncated")
        base = trace.calls[index : index + 8]
        if [call.operation for call in base] != [
            "traci.simulationStep",
            "traci.simulation.getTime",
            "traci.simulation.getDepartedIDList",
            "traci.simulation.getArrivedIDList",
            "traci.vehicle.getIDList",
            "controller.ledger.flush",
            "traci.simulation.getStartingTeleportIDList",
            "traci.simulation.getEndingTeleportIDList",
        ]:
            raise VerificationError("DB-SV11 per-step operation order differs")
        if (
            any(call.time_ms != expected_time_ms for call in base)
            or base[0].arguments != [expected_time_ms / 1000.0]
            or type(base[0].result) is not list
            or base[0].result != []
            or base[1].arguments != []
            or base[1].result != expected_time_ms / 1000.0
            or base[6].arguments != []
            or base[7].arguments != []
        ):
            raise VerificationError("DB-SV11 exact 500ms step/time sequence differs")
        ledger, ledger_sha = ledgers[expected_time_ms]
        departed_all.extend(ledger["departed_step_ids"])
        arrived_all.extend(ledger["arrived_step_ids"])
        if _string_list(base[6].result, name="starting teleport IDs") or _string_list(
            base[7].result, name="ending teleport IDs"
        ):
            raise VerificationError("DB-SV11 observed a teleport")
        active = vehicle_id in ledger["active_ids"]
        if previously_active and not active and vehicle_id not in ledger["arrived_step_ids"]:
            raise VerificationError("DB-SV11 vehicle disappeared without arrival")
        index += 8
        if active:
            if index + 6 >= len(trace.calls):
                raise VerificationError("DB-SV11 active-state trace is truncated")
            state_calls = trace.calls[index : index + 7]
            if [call.operation for call in state_calls] != [
                "traci.vehicle.getRoadID",
                "traci.vehicle.getLaneID",
                "traci.vehicle.getRouteIndex",
                "traci.vehicle.getLanePosition",
                "traci.lane.getLength",
                "traci.vehicle.getRoute",
                "controller.route_state.flush",
            ]:
                raise VerificationError("DB-SV11 active-state operation order differs")
            if any(call.time_ms != expected_time_ms for call in state_calls):
                raise VerificationError("DB-SV11 active-state call time differs")
            for offset in (0, 1, 2, 3, 5):
                if state_calls[offset].arguments != [vehicle_id]:
                    raise VerificationError("DB-SV11 vehicle getter ID differs")
            road_id = state_calls[0].result
            lane_id = state_calls[1].result
            route_index = state_calls[2].result
            lane_position = state_calls[3].result
            lane_length = state_calls[4].result
            route = _string_list(
                state_calls[5].result,
                name="DB-SV11 full route",
                sorted_unique=False,
            )
            if (
                type(road_id) is not str
                or type(lane_id) is not str
                or type(route_index) is not int
                or type(lane_position) is not float
                or type(lane_length) is not float
                or not math.isfinite(lane_position)
                or not math.isfinite(lane_length)
                or not 0.0 <= lane_position < lane_length
                or lane_length <= 0.0
                or lane_id not in expected_lane_lengths
                or lane_length.hex() != expected_lane_lengths[lane_id].hex()
                or route != expected
                or not 0 <= route_index < len(expected)
                or route_index < previous_route_index
                or state_calls[4].arguments != [lane_id]
            ):
                raise VerificationError("DB-SV11 raw state type/bounds/route differs")
            if road_id.startswith(":"):
                if (
                    INTERNAL_LANE_BY_ROAD.get(road_id) != lane_id
                    or route_index >= len(expected) - 1
                    or tuple(expected[route_index : route_index + 2])
                    != INTERNAL_ADJACENCY.get(road_id)
                ):
                    raise VerificationError("DB-SV11 internal movement is not authoritative")
                internal_roads.append(road_id)
            else:
                if (
                    road_id not in EXTERNAL_LANES
                    or lane_id not in EXTERNAL_LANES[road_id]
                    or road_id != expected[route_index]
                ):
                    raise VerificationError("DB-SV11 external road/lane/index differs")
                external_roads.append(road_id)
                if road_id == "u_c":
                    event_lanes.append(lane_id)
            state_history.append((expected_time_ms, road_id, lane_id, lane_position, lane_length))
            marker = _result_object(
                state_calls[6],
                operation="controller.route_state.flush",
            )
            marker_arguments = _argument_object(
                state_calls[6],
                operation="controller.route_state.flush",
            )
            if marker_arguments != {"route_id": route_id, "vehicle_id": vehicle_id} or marker != {
                "lane_id": lane_id,
                "lane_length_binary64": lane_length.hex(),
                "lane_position_binary64": lane_position.hex(),
                "ledger_receipt_sha256": ledger_sha,
                "road_id": road_id,
                "route_edge_ids": expected,
                "route_index": route_index,
            }:
                raise VerificationError("DB-SV11 state marker does not bind raw getters")
            previous_route_index = route_index
            index += 7
        previously_active = active
        if vehicle_id in ledger["arrived_step_ids"]:
            terminal_time_ms = expected_time_ms
            break
        expected_time_ms += STEP_MS
        if expected_time_ms > 600_000:
            raise VerificationError("DB-SV11 route did not terminate within the bound")
    if terminal_time_ms is None or index >= len(trace.calls):
        raise VerificationError("DB-SV11 terminal receipt is absent")
    terminal = trace.calls[index]
    if index != len(trace.calls) - 1 or terminal.operation != "controller.route_terminal.flush":
        raise VerificationError("DB-SV11 contains post-terminal or unexpected calls")
    collapsed_roads = _collapsed(external_roads)
    collapsed_internal_roads = _collapsed(internal_roads)
    collapsed_lanes = _collapsed(event_lanes)
    first_ledger, _ = ledgers[STEP_MS]
    if (
        first_ledger["departed_step_ids"] != [vehicle_id]
        or departed_all != [vehicle_id]
        or arrived_all != [vehicle_id]
        or collapsed_roads != expected
    ):
        raise VerificationError("DB-SV11 exact isolated departure/route/arrival differs")
    _, expected_internal_roads = _validate_route_progression(
        route_id,
        state_history,
        expected_lane_lengths=expected_lane_lengths,
    )
    if collapsed_internal_roads != expected_internal_roads:
        raise VerificationError("DB-SV11 internal-road history differs")
    transition = EVENT_LANE_TRANSITIONS[route_id]
    if transition:
        if (
            len(event_lanes) < 2
            or event_lanes[0] != transition[0]
            or event_lanes[-1] != transition[-1]
            or (transition[0] == transition[-1] and collapsed_lanes != [transition[0]])
            or (transition[0] != transition[-1] and collapsed_lanes != list(transition))
        ):
            raise VerificationError("DB-SV11 complete u_c lane transition differs")
    elif event_lanes:
        raise VerificationError("DB-SV11 non-u_c route reports a u_c lane")
    terminal_result = _result_object(terminal, operation=terminal.operation)
    if terminal_result != {
        "arrived_count": 1,
        "collapsed_event_lane_ids": collapsed_lanes,
        "collapsed_external_edge_ids": collapsed_roads,
        "collapsed_internal_road_ids": collapsed_internal_roads,
        "departed_count": 1,
        "expected_edge_ids": expected,
        "rejection_count": 0,
        "route_error_count": 0,
        "stuck_count": 0,
        "teleport_count": 0,
        "terminal_time_ms": terminal_time_ms,
        "unexpected_removal_count": 0,
    }:
        raise VerificationError("DB-SV11 terminal marker differs from raw derivation")
    if _argument_object(terminal, operation=terminal.operation) != {
        "route_id": route_id,
        "vehicle_id": vehicle_id,
    }:
        raise VerificationError("DB-SV11 terminal coordinates differ")
    return {
        "db_sv11_raw_replay_check_passed": True,
        "event_lane_transition": list(transition),
        "route_id": route_id,
    }


class _ReplayBoundaryPort:
    __slots__ = ("_calls", "_index")

    def __init__(self, calls: Sequence[TraceCall]) -> None:
        self._calls = tuple(calls)
        self._index = 0

    def _consume(self, operation: str, arguments: list[object]) -> object:
        if self._index >= len(self._calls):
            raise VerificationError("production event-adapter replay exhausted raw calls")
        call = self._calls[self._index]
        self._index += 1
        if call.operation != operation or call.arguments != arguments:
            raise VerificationError("production event-adapter replay call differs")
        return call.result

    def finish(self) -> None:
        if self._index != len(self._calls):
            raise VerificationError("production event-adapter replay left raw calls unused")

    def set_disallowed(self, lane_id: str, classes: tuple[str, ...]) -> None:
        if self._consume("traci.lane.setDisallowed", [lane_id, classes]) is not None:
            raise VerificationError("event setDisallowed return differs")

    def set_allowed(self, lane_id: str, classes: tuple[str, ...]) -> None:
        if self._consume("traci.lane.setAllowed", [lane_id, classes]) is not None:
            raise VerificationError("event setAllowed return differs")

    def set_max_speed(self, lane_id: str, speed_mps: float) -> None:
        if self._consume("traci.lane.setMaxSpeed", [lane_id, speed_mps]) is not None:
            raise VerificationError("event setMaxSpeed return differs")

    def get_allowed(self, lane_id: str) -> tuple[str, ...]:
        return tuple(
            _string_list(
                self._consume("traci.lane.getAllowed", [lane_id]),
                name="event-adapter replay allowed classes",
            )
        )

    def get_disallowed(self, lane_id: str) -> tuple[str, ...]:
        return tuple(
            _string_list(
                self._consume("traci.lane.getDisallowed", [lane_id]),
                name="event-adapter replay disallowed classes",
            )
        )

    def get_max_speed(self, lane_id: str) -> float:
        value = self._consume("traci.lane.getMaxSpeed", [lane_id])
        if type(value) is not float:
            raise VerificationError("event-adapter replay max speed is not binary64")
        return value

    def get_vehicle_route(self, vehicle_id: str) -> tuple[str, ...]:
        return tuple(
            _string_list(
                self._consume("traci.vehicle.getRoute", [vehicle_id]),
                name="event-adapter replay route",
                sorted_unique=False,
            )
        )

    def update_best_lanes(self, vehicle_id: str) -> None:
        if self._consume("traci.vehicle.updateBestLanes", [vehicle_id]) is not None:
            raise VerificationError("event updateBestLanes return differs")


class _MemoryAdapterSink:
    __slots__ = ("records",)

    def __init__(self) -> None:
        self.records: list[bytes] = []

    def append_and_flush(self, record: object) -> None:
        self.records.append(
            _canonical_json(
                {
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
            )
        )

    @property
    def raw(self) -> bytes:
        return b"".join(self.records)


def _assert_event_boundary_marker_order(trace: ParsedTrace) -> None:
    """Reject a same-time event mutator that precedes sampled/ledger receipts."""

    indexed = list(enumerate(trace.calls))

    def unique_index(operation: str, time_ms: int) -> int:
        matches = [
            index
            for index, call in indexed
            if call.operation == operation and call.time_ms == time_ms
        ]
        if len(matches) != 1:
            raise VerificationError(f"event-order marker universe differs: {operation}")
        return matches[0]

    event_ledger = unique_index("controller.ledger.flush", EVENT_MS)
    event_sample = unique_index("controller.edge_samples.flush", EVENT_MS)
    event_mutators = [
        index
        for index, call in indexed
        if call.time_ms == EVENT_MS
        and call.operation
        in {
            "traci.lane.setAllowed",
            "traci.lane.setDisallowed",
            "traci.lane.setMaxSpeed",
            "traci.vehicle.updateBestLanes",
        }
    ]
    if not event_mutators or not event_ledger < event_sample < min(event_mutators):
        raise VerificationError("event mutator precedes the same-time ledger/sample receipt")
    issue_ledger = unique_index("controller.ledger.flush", ISSUE_MS)
    availability = unique_index("controller.production.b2_epoch.flush", ISSUE_MS)
    b1 = unique_index("controller.production.b1_issue.flush", ISSUE_MS)
    b2 = unique_index("controller.production.b2_active_decisions.flush", ISSUE_MS)
    if not issue_ledger < availability < b1 < b2:
        raise VerificationError("issue-time availability/B1/B2 order differs")


def audit_event_and_golden_order(
    trace: ParsedTrace,
    *,
    production_files: Mapping[str, bytes],
    production_controller: object,
    event_adapter: object,
    event_schedule: object,
    behaviour_contract_raw: bytes,
    bundle_raw: bytes,
) -> dict[str, object]:
    """Replay actual event-adapter and B1/B2 canonical production artifacts."""

    calls = trace.calls
    _assert_event_boundary_marker_order(trace)
    ledgers = _validate_ledger_chain(trace, expected_vehicle_ids={CANARY_ID})
    if (
        not calls
        or calls[0].operation != "traci.simulation.getTime"
        or calls[0].time_ms != 0
        or calls[0].arguments != []
        or calls[0].result != 0.0
    ):
        raise VerificationError("DB-SV09/12 initial time differs")
    index = 1
    baseline_rows: list[dict[str, object]] = []
    baseline_lanes = []
    for lane_id in ("u_c_0", "u_c_1"):
        group = calls[index : index + 3]
        if [call.operation for call in group] != [
            "traci.lane.getAllowed",
            "traci.lane.getDisallowed",
            "traci.lane.getMaxSpeed",
        ] or any(call.arguments != [lane_id] or call.time_ms != 0 for call in group):
            raise VerificationError("DB-SV09 production baseline getter order differs")
        allowed = tuple(_string_list(group[0].result, name="baseline allowed classes"))
        disallowed = tuple(_string_list(group[1].result, name="baseline disallowed classes"))
        speed = group[2].result
        if type(speed) is not float or not math.isfinite(speed) or speed <= 0.0:
            raise VerificationError("DB-SV09 baseline max speed differs")
        baseline_lanes.append(event_schedule.BaselineLaneState(lane_id, allowed, disallowed, speed))
        baseline_rows.append(
            {
                "allowed_classes": list(allowed),
                "disallowed_classes": list(disallowed),
                "lane_id": lane_id,
                "max_speed_binary64": speed.hex(),
            }
        )
        index += 3
    baseline = event_schedule.BaselineSnapshot(tuple(baseline_lanes))
    expected_baseline_raw = _canonical_json(
        {
            "lane_rows": baseline_rows,
            "schema_version": "T2-DB-SV07-SV12-PRODUCTION-BASELINE-v0.1.0",
            "state_sha256": baseline.state_sha256,
        }
    )
    if production_files["event_baseline.json"] != expected_baseline_raw:
        raise VerificationError("production event baseline exact bytes differ")
    baseline_marker = calls[index]
    if (
        baseline_marker.operation != "controller.production.event_baseline.flush"
        or baseline_marker.time_ms != 0
        or _argument_object(baseline_marker, operation=baseline_marker.operation)
        != {"lane_ids": ["u_c_0", "u_c_1"]}
        or _result_object(baseline_marker, operation=baseline_marker.operation)
        != {
            "artifact_sha256": _sha256(expected_baseline_raw),
            "state_sha256": baseline.state_sha256,
        }
    ):
        raise VerificationError("production event baseline marker differs")
    index += 1

    sample_rows: list[dict[str, object]] = []
    boundary_sample_marker: TraceCall | None = None
    adapter_calls: tuple[TraceCall, ...] | None = None
    adapter_marker: TraceCall | None = None
    lane_marker: TraceCall | None = None
    issue_getters: tuple[TraceCall, ...] | None = None
    production_markers: tuple[TraceCall, ...] | None = None
    issue_ledger_sha = ""
    expected_step_times = [1_439_500, *range(1_440_000, ISSUE_MS + STEP_MS, STEP_MS)]
    for time_ms in expected_step_times:
        group = calls[index : index + 6]
        if [call.operation for call in group] != [
            "traci.simulationStep",
            "traci.simulation.getTime",
            "traci.simulation.getDepartedIDList",
            "traci.simulation.getArrivedIDList",
            "traci.vehicle.getIDList",
            "controller.ledger.flush",
        ] or any(call.time_ms != time_ms for call in group):
            raise VerificationError("DB-SV09/12 exact step-ledger order differs")
        if (
            group[0].arguments != [time_ms / 1000.0]
            or type(group[0].result) is not list
            or group[0].result != []
            or group[1].arguments != []
            or group[1].result != time_ms / 1000.0
        ):
            raise VerificationError("DB-SV09/12 exact time readback differs")
        ledger, ledger_sha = ledgers[time_ms]
        if time_ms < ISSUE_MS and any(
            ledger[key]
            for key in (
                "active_ids",
                "arrived_step_ids",
                "cumulative_departed_ids",
                "departed_step_ids",
            )
        ):
            raise VerificationError("DB-SV09/12 pre-issue vehicle ledger is not exact empty")
        index += 6
        if EVENT_MS - 60_000 <= time_ms < EVENT_MS and time_ms % 5_000 == 0:
            for edge_id in FROZEN_EDGES:
                pair = calls[index : index + 2]
                if [call.operation for call in pair] != [
                    "traci.edge.getLastStepVehicleNumber",
                    "traci.edge.getLastStepMeanSpeed",
                ] or any(call.arguments != [edge_id] or call.time_ms != time_ms for call in pair):
                    raise VerificationError("production B2 sample getter order differs")
                if pair[0].result != 0 or type(pair[1].result) is not float:
                    raise VerificationError("production B2 empty-window control differs")
                sample_rows.append(
                    {
                        "edge_id": edge_id,
                        "mean_speed_mps_decimal": None,
                        "sample_time_ms": time_ms,
                        "vehicle_count": 0,
                    }
                )
                index += 2
        if time_ms == EVENT_MS:
            if CANARY_ID in ledger["cumulative_departed_ids"]:
                raise VerificationError("1560 canary appears before the event boundary")
            boundary_pairs: list[tuple[int, float]] = []
            for edge_id in FROZEN_EDGES:
                pair = calls[index : index + 2]
                if [call.operation for call in pair] != [
                    "traci.edge.getLastStepVehicleNumber",
                    "traci.edge.getLastStepMeanSpeed",
                ] or any(call.arguments != [edge_id] or call.time_ms != EVENT_MS for call in pair):
                    raise VerificationError("1500 boundary sample getter order differs")
                if (
                    type(pair[0].result) is not int
                    or pair[0].result != 0
                    or type(pair[1].result) is not float
                ):
                    raise VerificationError("1500 boundary isolated empty sample differs")
                boundary_pairs.append((pair[0].result, pair[1].result))
                index += 2
            boundary_sample_marker = calls[index]
            if (
                boundary_sample_marker.operation != "controller.edge_samples.flush"
                or boundary_sample_marker.time_ms != EVENT_MS
                or _argument_object(
                    boundary_sample_marker,
                    operation=boundary_sample_marker.operation,
                )
                != {"sample_time_ms": EVENT_MS}
            ):
                raise VerificationError("1500 sample is not durably marked before setter")
            result = _result_object(
                boundary_sample_marker,
                operation=boundary_sample_marker.operation,
            )
            expected_rows = [
                {"count": count, "edge_id": edge_id, "raw_mean_speed": speed}
                for edge_id, (count, speed) in zip(FROZEN_EDGES, boundary_pairs, strict=True)
            ]
            if result != {
                "completed_interval_ms": [EVENT_MS - STEP_MS, EVENT_MS],
                "edge_rows": expected_rows,
                "ledger_receipt_sha256": ledger_sha,
            }:
                raise VerificationError("1500 sample marker differs from raw getters")
            index += 1
            adapter_calls = tuple(calls[index : index + 7])
            _require_calls_at_time(
                adapter_calls,
                EVENT_MS,
                name="DB-SV09 production event-adapter calls",
            )
            index += 7
            adapter_marker = calls[index]
            lane_marker = calls[index + 1]
            if (
                adapter_marker.operation != "controller.production.event_adapter.flush"
                or lane_marker.operation != "controller.production.lane_state.flush"
                or adapter_marker.time_ms != EVENT_MS
                or lane_marker.time_ms != EVENT_MS
            ):
                raise VerificationError("production event/lane receipt order differs")
            index += 2
        if time_ms == ISSUE_MS:
            if ledger != {
                "active_ids": [CANARY_ID],
                "arrived_step_ids": [],
                "cumulative_departed_ids": [CANARY_ID],
                "departed_step_ids": [CANARY_ID],
            }:
                raise VerificationError("1560 canary is not departed and active")
            issue_ledger_sha = ledger_sha
            issue_getters = tuple(calls[index : index + 5])
            if [call.operation for call in issue_getters] != [
                "traci.vehicle.getRoadID",
                "traci.vehicle.getLaneID",
                "traci.vehicle.getRouteIndex",
                "traci.vehicle.getLanePosition",
                "traci.vehicle.getRoute",
            ] or any(call.arguments != [CANARY_ID] for call in issue_getters):
                raise VerificationError("1560 production vehicle getter order differs")
            _require_calls_at_time(
                issue_getters,
                ISSUE_MS,
                name="DB-SV12 issue vehicle getters",
            )
            index += 5
            production_markers = tuple(calls[index : index + 3])
            if [call.operation for call in production_markers] != [
                "controller.production.b2_epoch.flush",
                "controller.production.b1_issue.flush",
                "controller.production.b2_active_decisions.flush",
            ]:
                raise VerificationError("production availability/B1/B2 marker order differs")
            _require_calls_at_time(
                production_markers,
                ISSUE_MS,
                name="DB-SV12 production classification markers",
            )
            index += 3
    if index != len(calls):
        raise VerificationError("DB-SV09/12 trace contains an unclassified extra call")
    if (
        boundary_sample_marker is None
        or adapter_calls is None
        or adapter_marker is None
        or lane_marker is None
        or issue_getters is None
        or production_markers is None
    ):
        raise VerificationError("DB-SV09/12 event-boundary evidence is incomplete")

    replay_port = _ReplayBoundaryPort(adapter_calls)
    replay_sink = _MemoryAdapterSink()
    adapter_result = event_adapter.execute_boundary(
        replay_port,
        replay_sink,
        baseline,
        contract_sha256="e717f076bada5bd79095ee0b63cdc6c41eadcc5e415dbcc98391e91ee73c0ca0",
        pair_member=event_schedule.PairMember.EVENT,
        severity=event_schedule.Severity.PARTIAL_ONE_OF_TWO_LANES,
        time_ms=EVENT_MS,
        active_passenger_vehicle_ids=(),
    )
    replay_port.finish()
    if replay_sink.raw != production_files["event_adapter_audit.jsonl"]:
        raise VerificationError("production event-adapter audit exact-byte replay differs")
    lane_state_raw = production_files["b2_lane_state_receipts.json"]
    lane_state_payload = _parse_canonical_object(
        lane_state_raw,
        name="production B2 lane-state receipts",
        maximum=MAX_JSON_BYTES,
    )
    if lane_state_payload != {
        "receipts": [
            {
                "observed_time_ms": EVENT_MS,
                "passenger_disallowed_lane_ids": ["u_c_1"],
            }
        ],
        "schema_version": production_controller.LANE_STATE_SCHEMA,
    }:
        raise VerificationError("production B2 lane-state artifact differs")
    adapter_result_marker = _result_object(adapter_marker, operation=adapter_marker.operation)
    if _argument_object(adapter_marker, operation=adapter_marker.operation) != {
        "baseline_marker_sha256": baseline_marker.receipt_sha256,
        "severity_id": "PARTIAL_ONE_OF_TWO_LANES",
    } or adapter_result_marker != {
        "adapter_audit_record_count": adapter_result.audit_record_count,
        "adapter_audit_sha256": _sha256(replay_sink.raw),
        "lane_state_artifact_sha256": _sha256(lane_state_raw),
        "plan_sha256": adapter_result.plan_sha256,
    }:
        raise VerificationError("production event-adapter marker binding differs")
    lane_result = _result_object(lane_marker, operation=lane_marker.operation)
    if _argument_object(lane_marker, operation=lane_marker.operation) != {
        "observed_time_ms": EVENT_MS
    } or lane_result != {
        "event_adapter_receipt_sha256": adapter_marker.receipt_sha256,
        "lane_state_artifact_sha256": _sha256(lane_state_raw),
        "passenger_disallowed_lane_ids": ["u_c_1"],
    }:
        raise VerificationError("production lane-state marker binding differs")

    expected_samples_raw = _canonical_json(
        {"samples": sample_rows, "schema_version": production_controller.SAMPLE_SCHEMA}
    )
    if production_files["b2_sample_receipt.json"] != expected_samples_raw:
        raise VerificationError("production B2 sample artifact differs from raw getters")
    road_id, lane_id, route_index, lane_position, route = (call.result for call in issue_getters)
    if (
        road_id != "u_w"
        or lane_id not in EXTERNAL_LANES["u_w"]
        or route_index != 0
        or type(lane_position) is not float
        or not 0.0 <= lane_position < 500.0
        or _string_list(route, name="1560 canary route", sorted_unique=False)
        != list(ROUTES["UU_DIRECT"])
    ):
        raise VerificationError("1560 production canary state differs")
    expected_vehicle_ledger_raw = _canonical_json(
        {
            "active_vehicle_records": [
                {
                    "current_route_edge_ids": list(ROUTES["UU_DIRECT"]),
                    "lane_id": lane_id,
                    "lane_position_um": round(lane_position * 1_000_000),
                    "road_id": road_id,
                    "route_index": 0,
                    "vehicle_id": CANARY_ID,
                }
            ],
            "cumulative_departed_vehicle_ids": [CANARY_ID],
            "schema_version": production_controller.VEHICLE_LEDGER_SCHEMA,
            "time_ms": ISSUE_MS,
        }
    )
    if production_files["vehicle_ledger_1560000.json"] != expected_vehicle_ledger_raw:
        raise VerificationError("production vehicle ledger differs from raw 1560 getters")
    expected_initial = production_controller.build_initial_b2_epoch(
        behaviour_contract_raw,
        bundle_raw,
    ).canonical_json_bytes
    if expected_initial != production_files["b2_initial_epoch.json"]:
        raise VerificationError("production initial B2 epoch replay differs")
    expected_epoch = production_controller.build_b2_epoch(
        behaviour_contract_raw,
        bundle_raw,
        expected_initial,
        expected_samples_raw,
        lane_state_raw,
        ISSUE_MS,
    ).canonical_json_bytes
    if expected_epoch != production_files["b2_epoch.json"]:
        raise VerificationError("production B2 epoch exact-byte replay differs")
    expected_b1 = production_controller.build_b1_issue_record(
        behaviour_contract_raw,
        bundle_raw,
        production_files["b1_signal_receipt.json"],
        production_files["vehicle_ledger_1560000.json"],
        production_files["decision_ledger.json"],
    ).canonical_json_bytes
    if expected_b1 != production_files["b1_issue_record.json"]:
        raise VerificationError("production B1 issue exact-byte replay differs")
    expected_b2 = production_controller.build_b2_active_decisions(
        behaviour_contract_raw,
        bundle_raw,
        expected_epoch,
        production_files["vehicle_ledger_1560000.json"],
        production_files["decision_ledger.json"],
    ).canonical_json_bytes
    if expected_b2 != production_files["b2_active_decisions.json"]:
        raise VerificationError("production B2 classification exact-byte replay differs")
    markers = production_markers
    availability_result = _result_object(markers[0], operation=markers[0].operation)
    b1_result = _result_object(markers[1], operation=markers[1].operation)
    b2_result = _result_object(markers[2], operation=markers[2].operation)
    if (
        _argument_object(markers[0], operation=markers[0].operation)
        != {
            "lane_state_marker_sha256": lane_marker.receipt_sha256,
            "update_time_ms": ISSUE_MS,
        }
        or availability_result
        != {
            "artifact_sha256": _sha256(expected_epoch),
            "lane_state_artifact_sha256": _sha256(lane_state_raw),
            "selected_observed_time_ms": EVENT_MS,
        }
        or _argument_object(markers[1], operation=markers[1].operation)
        != {"ledger_receipt_sha256": issue_ledger_sha}
        or b1_result
        != {
            "artifact_sha256": _sha256(expected_b1),
            "deferred_contains_canary": False,
            "eligible_canary": True,
        }
        or _argument_object(markers[2], operation=markers[2].operation)
        != {
            "availability_receipt_sha256": markers[0].receipt_sha256,
            "ledger_receipt_sha256": issue_ledger_sha,
        }
        or b2_result
        != {
            "artifact_sha256": _sha256(expected_b2),
            "deferred_contains_canary": False,
            "eligible_canary": True,
        }
    ):
        raise VerificationError("production B1/B2 marker/artifact binding differs")
    for raw, name in ((expected_b1, "B1"), (expected_b2, "B2")):
        payload = _parse_canonical_object(raw, name=f"production {name}", maximum=MAX_JSON_BYTES)
        deferred = payload.get("deferred_vehicle_ids")
        eligibility = payload.get("active_eligibility_records")
        rows = (
            [row for row in eligibility if type(row) is dict and row.get("vehicle_id") == CANARY_ID]
            if type(eligibility) is list
            else []
        )
        if (
            type(deferred) is not list
            or CANARY_ID in deferred
            or len(rows) != 1
            or rows[0].get("eligible") is not True
        ):
            raise VerificationError(f"production {name} classified the 1560 canary incorrectly")
    return {
        "db_sv09_raw_replay_check_passed": True,
        "db_sv12_raw_replay_check_passed": True,
        "production_adapter_exact_byte_replayed": True,
        "production_b1_b2_exact_byte_replayed": True,
    }


def _read_archive(raw: bytes, *, name: str) -> dict[str, bytes]:
    if type(raw) is not bytes or not raw or len(raw) > MAX_ARCHIVE_BYTES:
        raise VerificationError(f"{name} byte count is outside its bound")
    files: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
            members = archive.getmembers()
            if len(members) > MAX_MEMBERS:
                raise VerificationError(f"{name} contains too many members")
            for member in members:
                path = member.name
                if (
                    not member.isfile()
                    or member.issym()
                    or member.islnk()
                    or not path
                    or path.startswith("/")
                    or "\\" in path
                    or any(part in (".", "..") for part in PurePosixPath(path).parts)
                    or path in files
                    or member.size < 0
                    or member.size > MAX_MEMBER_BYTES
                    or member.mtime != 0
                    or member.uid != 0
                    or member.gid != 0
                    or member.mode != 0o444
                ):
                    raise VerificationError(f"{name} member metadata/path differs")
                stream = archive.extractfile(member)
                if stream is None:
                    raise VerificationError(f"{name} member cannot be extracted")
                member_raw = stream.read(MAX_MEMBER_BYTES + 1)
                if len(member_raw) != member.size:
                    raise VerificationError(f"{name} member byte count differs")
                files[path] = member_raw
    except (tarfile.TarError, OSError) as error:
        raise VerificationError(f"{name} is not deterministic uncompressed USTAR") from error
    return files


def _records(files: Mapping[str, bytes]) -> list[dict[str, object]]:
    return [
        {"byte_count": len(files[path]), "path": path, "sha256": _sha256(files[path])}
        for path in sorted(files, key=lambda value: value.encode("utf-8"))
    ]


def _expected_route_xml(route_id: str, vehicle_id: str, depart_seconds: str) -> bytes:
    edges = " ".join(ROUTES[route_id])
    return (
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
    ).encode()


def _expected_event_route_xml() -> bytes:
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


def _expected_pending_route_xml() -> bytes:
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


def _expected_session_route(session_id: str) -> bytes:
    if session_id == "SV07_08_PREVIOUS_STEP_EMPTY_EDGE":
        return _expected_route_xml("LL_DIRECT", PREVIOUS_STEP_ID, "0.00")
    if session_id == "SV10_PENDING_MUTATION":
        return _expected_pending_route_xml()
    if session_id.startswith("SV11_ROUTE_"):
        route_id = session_id.removeprefix("SV11_ROUTE_")
        return _expected_route_xml(route_id, f"dbsv_route_{route_id}", "0.00")
    if session_id == "SV09_12_EVENT_AND_GOLDEN_ORDER":
        return _expected_event_route_xml()
    raise VerificationError("unknown session route")


def _command_tail(session_id: str) -> list[str]:
    end = (
        "1600"
        if session_id
        in {
            "SV10_PENDING_MUTATION",
            "SV09_12_EVENT_AND_GOLDEN_ORDER",
        }
        else "600"
    )
    return [
        "--begin",
        "0",
        "--end",
        end,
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


def _verify_process_receipt(
    files: Mapping[str, bytes],
    *,
    base: str,
    session_id: str,
    trace: ParsedTrace,
    network_sha256: str,
    expected_network_path: str,
    expected_sumo_binary: str,
    expected_summary: object,
) -> tuple[int, int, int]:
    receipt = _keys(
        _parse_canonical_object(
            files[f"{base}/process_receipt.json"],
            name=f"{session_id} process receipt",
            maximum=MAX_JSON_BYTES,
        ),
        {
            "command",
            "connect_stderr_sha256",
            "connect_stdout_sha256",
            "logical_trace_byte_count",
            "logical_trace_call_count",
            "logical_trace_head_sha256",
            "logical_trace_record_count",
            "logical_trace_sha256",
            "native_trace_byte_count",
            "native_trace_sha256",
            "network_sha256",
            "owned_process_pid",
            "owned_process_start_ticks",
            "return_code",
            "route_xml_sha256",
            "schema_version",
            "session_id",
            "simulation_step_call_count",
            "stderr_byte_count",
            "stderr_sha256",
            "stdout_byte_count",
            "stdout_sha256",
            "summary",
        },
        name=f"{session_id} process receipt",
    )
    logical_raw = files[f"{base}/logical_trace.jsonl"]
    native_raw = files[f"{base}/native_traci_trace.py"]
    stdout_raw = files[f"{base}/sumo_stdout.bin"]
    stderr_raw = files[f"{base}/sumo_stderr.bin"]
    connect_stdout = files[f"{base}/connect_stdout.bin"]
    connect_stderr = files[f"{base}/connect_stderr.bin"]
    route_raw = files[f"{base}/microcase.rou.xml"]
    command = _array(receipt["command"], name="SUMO command")
    if (
        any(type(token) is not str for token in command)
        or len(command) < 8
        or command[0] != expected_sumo_binary
        or command[1] != "-n"
        or command[2] != expected_network_path
        or command[3] != "-r"
        or not command[4].startswith("/")
        or not command[4].endswith(f"/{base}/microcase.rou.xml")
        or command[5] != "--remote-port"
        or not command[6].isdigit()
        or command[7:] != _command_tail(session_id)
    ):
        raise VerificationError("SUMO command option order differs")
    expected_native = expected_native_trace_bytes(trace)
    if native_raw != expected_native:
        raise VerificationError("native TraCI trace differs from exact logical call allowlist")
    expected_scalars = {
        "connect_stderr_sha256": _sha256(connect_stderr),
        "connect_stdout_sha256": _sha256(connect_stdout),
        "logical_trace_byte_count": len(logical_raw),
        "logical_trace_call_count": len(trace.calls),
        "logical_trace_head_sha256": trace.head_sha256,
        "logical_trace_record_count": trace.record_count,
        "logical_trace_sha256": _sha256(logical_raw),
        "native_trace_byte_count": len(native_raw),
        "native_trace_sha256": _sha256(native_raw),
        "network_sha256": network_sha256,
        "return_code": 0,
        "route_xml_sha256": _sha256(route_raw),
        "schema_version": PROCESS_SCHEMA_VERSION,
        "session_id": session_id,
        "simulation_step_call_count": sum(
            call.operation == "traci.simulationStep" for call in trace.calls
        ),
        "stderr_byte_count": 0,
        "stderr_sha256": _sha256(stderr_raw),
        "stdout_byte_count": len(stdout_raw),
        "stdout_sha256": _sha256(stdout_raw),
        "summary": expected_summary,
    }
    for key, expected in expected_scalars.items():
        if receipt.get(key) != expected:
            raise VerificationError(f"{session_id} process receipt {key} differs")
    if stderr_raw != b"" or route_raw != _expected_session_route(session_id):
        raise VerificationError("SUMO stderr or exact microcase route XML differs")
    pid = _integer(receipt["owned_process_pid"], name="SUMO PID", minimum=1)
    ticks = _integer(
        receipt["owned_process_start_ticks"],
        name="SUMO process start ticks",
        minimum=1,
    )
    port = _integer(int(command[6]), name="SUMO remote port", minimum=1024)
    if port > 65_535:
        raise VerificationError("SUMO remote port exceeds the TCP bound")
    return pid, ticks, port


def _expected_member_paths() -> set[str]:
    result = {
        "evidence_manifest.json",
        "inputs/collector_source.py",
        "inputs/compiled_network.net.xml",
        "inputs/contract.json",
        "inputs/production_demand_bundle.json",
        "inputs/runtime_attestation.json",
        "inputs/runtime_lock.json",
        "inputs/server_run_spec.json",
        "inputs/tls_evidence_archive.tar",
        "inputs/tls_input_archive.tar",
        "role_receipt.json",
    }
    core = {
        "connect_stderr.bin",
        "connect_stdout.bin",
        "context.json",
        "logical_trace.jsonl",
        "microcase.rou.xml",
        "native_traci_trace.py",
        "process_receipt.json",
        "sumo_stderr.bin",
        "sumo_stdout.bin",
    }
    for session_id in SESSION_IDS:
        result.update(f"sessions/{session_id}/{name}" for name in core)
    pending = {
        "b1_signal_receipt.json",
        "decision_ledger.json",
        "deferred_decision.json",
        "departure_receipt.json",
        "issue_record.json",
        "issue_vehicle_ledger.json",
    }
    result.update(f"sessions/SV10_PENDING_MUTATION/production/{name}" for name in pending)
    event = {
        "b1_issue_record.json",
        "b1_signal_receipt.json",
        "b2_active_decisions.json",
        "b2_epoch.json",
        "b2_initial_epoch.json",
        "b2_lane_state_receipts.json",
        "b2_sample_receipt.json",
        "decision_ledger.json",
        "event_adapter_audit.jsonl",
        "event_baseline.json",
        "vehicle_ledger_1560000.json",
    }
    result.update(f"sessions/SV09_12_EVENT_AND_GOLDEN_ORDER/production/{name}" for name in event)
    return result


def _compiled_lane_lengths(network_raw: bytes) -> Mapping[str, float]:
    """Derive the complete authoritative lane-length map from archived net XML."""

    if type(network_raw) is not bytes or not network_raw or len(network_raw) > MAX_MEMBER_BYTES:
        raise VerificationError("compiled network byte count is outside its bound")
    if b"<!DOCTYPE" in network_raw.upper() or b"<!ENTITY" in network_raw.upper():
        raise VerificationError("compiled network declares a forbidden DTD/entity")
    try:
        root = ET.fromstring(network_raw)
    except ET.ParseError as error:
        raise VerificationError("compiled network is not well-formed XML") from error
    result: dict[str, float] = {}
    for element in root.iter("lane"):
        lane_id = element.get("id")
        raw_length = element.get("length")
        if type(lane_id) is not str or not lane_id or type(raw_length) is not str:
            raise VerificationError("compiled network lane identity/length is absent")
        try:
            length = float(raw_length)
        except ValueError as error:
            raise VerificationError("compiled network lane length is not decimal") from error
        if lane_id in result or not math.isfinite(length) or length <= 0.0:
            raise VerificationError("compiled network lane length map is invalid")
        result[lane_id] = length
    required = set().union(*EXTERNAL_LANES.values(), INTERNAL_LANE_BY_ROAD.values())
    if not result or not required.issubset(result):
        raise VerificationError("compiled network omits a frozen external/internal lane")
    return MappingProxyType(result)


def _deterministic_tar_bytes(files: Mapping[str, bytes]) -> bytes:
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
    return output.getvalue()


def _validate_contract(contract: Mapping[str, Any]) -> None:
    gates = contract.get("gates")
    current = _object(contract.get("current_evidence"), name="contract current evidence")
    formal = _object(
        contract.get("formal_admission_policy"),
        name="contract formal admission policy",
    )
    execution = _object(contract.get("execution_policy"), name="contract execution policy")
    if (
        contract.get("schema_version") != CONTRACT_SCHEMA_VERSION
        or contract.get("contract_id") != CONTRACT_SCHEMA_VERSION
        or contract.get("domain_scope") != DOMAIN_SCOPE
        or contract.get("status") != "DRAFT_NOT_RUN"
        or type(gates) is not list
        or [row.get("gate_id") for row in gates if type(row) is dict]
        != [f"DB-SV{index:02d}" for index in range(7, 13)]
        or any(type(row) is not dict or row.get("status") != "NOT_RUN" for row in gates)
        or current.get("status") != "NOT_RUN"
        or current.get("role_archives") != []
        or current.get("cross_environment_verdict") is not None
        or current.get("fixed_false_blockers") != list(FORMAL_BLOCKERS)
        or formal.get("formal_DB_SV07_through_DB_SV12_admission_passed") is not False
        or formal.get("diagnostic_raw_replay_can_lift_formal_gate") is not False
        or formal.get("machine_effect_claim_authorized") is not False
        or formal.get("gate_decision") != "HOLD"
        or execution.get("research_execution_authorized") is not False
        or execution.get("local_simulationStep_calls") != "FORBIDDEN"
        or execution.get("local_sumo_traffic_runs") != "FORBIDDEN"
        or contract.get("micro_sessions_per_role") != list(SESSION_IDS)
        or contract.get("frozen_edges_lexicographic") != list(FROZEN_EDGES)
    ):
        raise VerificationError("DB-SV07--12 contract fixed-false semantics differ")
    production = _object(
        contract.get("production_controller_integration"),
        name="contract production integration",
    )
    if (
        production.get("fixture_profile_id") != "NOMINAL"
        or production.get("fixture_seed") != 26_082_814
        or production.get("planned_1560000_ms_vehicle_id") != CANARY_ID
        or production.get("planned_1560500_ms_deferred_vehicle_id") != PENDING_ID
        or production.get("planned_initial_route_id") != "UU_DIRECT"
        or production.get("planned_deferred_initial_route_id") != "LU_VIA_X1"
        or production.get("production_artifact_exact_byte_replay_required") is not True
        or production.get("self_declared_controller_markers_are_sufficient") is not False
    ):
        raise VerificationError("contract production-controller integration differs")
    sampling = _object(contract.get("sampling_semantics"), name="sampling semantics")
    vectors = sampling.get("empty_edge_free_flow_time_test_vectors")
    if (
        sampling.get("empty_edge_raw_mean_speed_consumed") is not False
        or sampling.get("empty_edge_free_flow_speed_um_per_s") != 13_890_000
        or sampling.get("subscription_free_simulationStep_return") != "EXACT_EMPTY_LIST"
        or sampling.get("lane_length_authority") != LANE_LENGTH_AUTHORITY
        or sampling.get("isolated_route_max_speed_um_per_s") != 13_890_000
        or sampling.get("isolated_route_max_step_displacement_um") != 6_945_000
        or sampling.get("internal_road_observation_rule")
        != (
            "every_adjacent_external_edge_pair_requires_the_unique_compiled_network_internal_road_"
            "and_authoritative_internal_lane_in_the_active_state_history"
        )
        or sampling.get("internal_road_minimum_length_rule")
        != "every_required_internal_lane_length_um_strictly_exceeds_6945000"
        or sampling.get("isolated_route_progress_rule")
        != (
            "compiled_segment_lengths_define_global_progress_which_starts_within_one_speed_bounded_step_"
            "is_nondecreasing_and_moves_at_most_6945000_um_per_500_ms_then_finishes_within_one_such_step"
        )
        or sampling.get("movement_lane_binding_rule")
        != (
            "the_last_observed_lane_on_each_incoming_external_edge_and_first_observed_lane_on_each_"
            "outgoing_external_edge_equal_the_frozen_from_lane_and_to_lane_for_the_intervening_internal_road"
        )
        or vectors
        != [
            {"edge_length_um": 300_000_000, "expected_travel_time_us": 21_598_272},
            {"edge_length_um": 500_000_000, "expected_travel_time_us": 35_997_120},
        ]
    ):
        raise VerificationError("contract empty-edge sampling semantics differ")
    roles = contract.get("roles")
    if type(roles) is not list or [row.get("role_id") for row in roles if type(row) is dict] != [
        REFERENCE_ROLE,
        COMPATIBILITY_ROLE,
        "GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE",
    ]:
        raise VerificationError("contract role universe differs")
    route_rows = contract.get("routes")
    if (
        type(route_rows) is not list
        or {
            row.get("route_id"): tuple(row.get("edge_ids", ()))
            for row in route_rows
            if type(row) is dict
        }
        != ROUTES
    ):
        raise VerificationError("contract route universe differs")
    for row in route_rows:
        route_id = row["route_id"]
        expected_roads = list(_route_road_sequence(route_id))
        if row.get("road_sequence") != expected_roads or row.get("internal_road_ids") != [
            road_id for road_id in expected_roads if road_id.startswith(":")
        ]:
            raise VerificationError("contract internal-road route authority differs")
    same_time = _object(contract.get("same_time_order"), name="contract same-time order")
    if same_time.get("pending_session_epochs_ms") != {
        "departure_state_and_mutation": 1_560_500,
        "initial_loaded_snapshot": 0,
        "issue_snapshot": ISSUE_MS,
    }:
        raise VerificationError("contract DB-SV10 exact epochs differ")
    ledger = _object(
        contract.get("vehicle_ledger_semantics"),
        name="contract vehicle-ledger semantics",
    )
    if ledger != {
        "active_identity_equation": (
            "active_ids_equals_cumulative_departed_ids_minus_cumulative_arrived_ids"
        ),
        "arrival_must_follow_departure": True,
        "arrival_requires_prior_departure_receipt": True,
        "arrived_identity_unique_per_session": True,
        "departed_identity_unique_per_session": True,
        "exact_session_vehicle_universe": {
            "SV07_08_PREVIOUS_STEP_EMPTY_EDGE": [PREVIOUS_STEP_ID],
            "SV09_12_EVENT_AND_GOLDEN_ORDER": [CANARY_ID],
            "SV10_PENDING_MUTATION": [PENDING_ID],
            "SV11_ROUTE_star": "exactly_dbsv_route_{route_id}",
        },
        "raw_getter_arguments": [],
    }:
        raise VerificationError("contract vehicle-ledger state machine differs")
    trace_contract = _object(
        contract.get("trace_and_archive"),
        name="contract trace/archive semantics",
    )
    if trace_contract.get("route_terminal_required_derived_field") != (
        "collapsed_internal_road_ids"
    ):
        raise VerificationError("contract route-terminal internal-road binding differs")


def _verify_local_bindings(
    contract: Mapping[str, Any],
    *,
    root: Path,
    contract_raw: bytes,
    collector_raw: bytes,
) -> None:
    authorities = _object(contract.get("authority_bindings"), name="authority bindings")
    for label, value in authorities.items():
        record = _keys(value, {"byte_count", "path", "sha256"}, name=label)
        relative = record["path"]
        if (
            type(relative) is not str
            or relative.startswith(("/", "\\"))
            or "\\" in relative
            or any(part in (".", "..") for part in PurePosixPath(relative).parts)
        ):
            raise VerificationError(f"authority path is unsafe: {label}")
        raw = (root / relative).read_bytes()
        if record["byte_count"] != len(raw) or record["sha256"] != _sha256(raw):
            raise VerificationError(f"authority bytes differ: {label}")
    implementation = _object(
        contract.get("implementation_bindings"),
        name="implementation bindings",
    )
    expected = {
        "collector": (COLLECTOR_RELATIVE_PATH, collector_raw),
        "independent_verifier": (
            "scripts/sumo/verify_server_db_sv07_12_v01.py",
            (root / "scripts/sumo/verify_server_db_sv07_12_v01.py").read_bytes(),
        ),
    }
    if set(implementation) != set(expected):
        raise VerificationError("implementation binding universe differs")
    for label, (path, raw) in expected.items():
        record = _keys(
            implementation[label],
            {"byte_count", "path", "sha256"},
            name=f"implementation {label}",
        )
        if record != {"byte_count": len(raw), "path": path, "sha256": _sha256(raw)}:
            raise VerificationError(f"implementation bytes differ: {label}")


def _tls_expected_source_sha256(root: Path, source_paths: Sequence[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for archive_path in source_paths:
        if not archive_path.startswith("source/"):
            raise VerificationError("TLS source path escapes the source namespace")
        result[archive_path] = _sha256((root / archive_path.removeprefix("source/")).read_bytes())
    return result


def _load_production_modules(root: Path) -> tuple[object, object, object, object, object, object]:
    src = str(root / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from cascade_pinn.sumo import (
        behaviour_controller_v05,
        demand_v05,
        event_adapter,
        event_schedule,
        server_runtime_attestation_v05,
        tls_sv01_server_v05,
    )

    return (
        behaviour_controller_v05,
        demand_v05,
        event_adapter,
        event_schedule,
        server_runtime_attestation_v05,
        tls_sv01_server_v05,
    )


def _marker_sha(trace: ParsedTrace, operation: str) -> str:
    matches = [call.receipt_sha256 for call in trace.calls if call.operation == operation]
    if len(matches) != 1:
        raise VerificationError(f"expected exactly one marker: {operation}")
    return matches[0]


def _render_binary64(value: float) -> str:
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "+inf" if value > 0 else "-inf"
    return value.hex()


def _expected_session_summary(trace: ParsedTrace, session_id: str) -> dict[str, object]:
    if session_id == "SV07_08_PREVIOUS_STEP_EMPTY_EDGE":
        value = trace.calls[2].result
        if type(value) is not float:
            raise VerificationError("pre-step speed summary source is not binary64")
        return {
            "empty_fallback_receipt_sha256": _marker_sha(
                trace, "controller.production.empty_edge_fallback.flush"
            ),
            "pre_step_mean_speed_binary64": _render_binary64(value),
            "previous_step_receipt_sha256": _marker_sha(
                trace, "controller.previous_step_sample.flush"
            ),
        }
    if session_id == "SV10_PENDING_MUTATION":
        return {
            "production_post_departure_mutation_receipt_sha256": _marker_sha(
                trace, "controller.production.post_departure_mutation.flush"
            )
        }
    if session_id.startswith("SV11_ROUTE_"):
        route_id = session_id.removeprefix("SV11_ROUTE_")
        terminal = [
            call for call in trace.calls if call.operation == "controller.route_terminal.flush"
        ]
        if len(terminal) != 1:
            raise VerificationError("route terminal summary source differs")
        result = _result_object(terminal[0], operation=terminal[0].operation)
        return {
            "route_id": route_id,
            "route_terminal_receipt_sha256": terminal[0].receipt_sha256,
            "terminal_time_ms": result["terminal_time_ms"],
        }
    if session_id == "SV09_12_EVENT_AND_GOLDEN_ORDER":
        return {
            "b1_production_receipt_sha256": _marker_sha(
                trace, "controller.production.b1_issue.flush"
            ),
            "b2_production_receipt_sha256": _marker_sha(
                trace, "controller.production.b2_active_decisions.flush"
            ),
            "boundary_sample_receipt_sha256": _marker_sha(trace, "controller.edge_samples.flush"),
            "event_adapter_receipt_sha256": _marker_sha(
                trace, "controller.production.event_adapter.flush"
            ),
            "lane_state_receipt_sha256": _marker_sha(
                trace, "controller.production.lane_state.flush"
            ),
            "production_availability_receipt_sha256": _marker_sha(
                trace, "controller.production.b2_epoch.flush"
            ),
        }
    raise VerificationError("unknown session summary")


@dataclass(frozen=True, slots=True)
class VerifiedServerRoleDiagnostic:
    archive_sha256: str
    collector_sha256: str
    contract_sha256: str
    network_sha256: str
    production_bundle_sha256: str
    program_id: str
    role_id: str
    run_id: str
    source_commit: str
    upstream_tls_run_id: str
    session_trace_sha256: tuple[tuple[str, str], ...]
    _validation_seal: InitVar[object] = None

    def __post_init__(self, _validation_seal: object) -> None:
        if _validation_seal is not _SEAL:
            raise TypeError("server role diagnostics are verifier-issued only")
        if self.role_id not in REQUIRED_ROLES or self.program_id not in PROGRAM_IDS:
            raise TypeError("verified diagnostic identity is outside the frozen role matrix")
        object.__setattr__(self, "session_trace_sha256", tuple(self.session_trace_sha256))

    @property
    def status(self) -> str:
        return "DIAGNOSTIC_REPLAY_COMPLETE"

    @property
    def diagnostic_raw_replay_passed(self) -> bool:
        return True

    @property
    def formal_gate_statuses(self) -> tuple[tuple[str, str], ...]:
        return tuple((f"DB-SV{index:02d}", "NOT_RUN") for index in range(7, 13))

    @property
    def formal_admission_passed(self) -> bool:
        return False

    @property
    def research_execution_authorized(self) -> bool:
        return False

    @property
    def first_step_action(self) -> str:
        return "HOLD"

    @property
    def blockers(self) -> tuple[str, ...]:
        return FORMAL_BLOCKERS


@dataclass(frozen=True, slots=True)
class VerifiedCrossEnvironmentDiagnostic:
    reference_archive_sha256: str
    compatibility_archive_sha256: str
    run_id: str
    source_commit: str
    program_id: str
    _validation_seal: InitVar[object] = None

    def __post_init__(self, _validation_seal: object) -> None:
        if _validation_seal is not _SEAL:
            raise TypeError("cross-environment diagnostics are verifier-issued only")

    @property
    def status(self) -> str:
        return "COMPATIBILITY_DIAGNOSTIC_COMPLETE"

    @property
    def formal_gate_statuses(self) -> tuple[tuple[str, str], ...]:
        return tuple((f"DB-SV{index:02d}", "NOT_RUN") for index in range(7, 13))

    @property
    def formal_admission_passed(self) -> bool:
        return False

    @property
    def machine_effect_identifiable(self) -> bool:
        return False

    @property
    def scientific_replicate_count(self) -> int:
        return 0

    @property
    def research_execution_authorized(self) -> bool:
        return False

    @property
    def first_step_action(self) -> str:
        return "HOLD"

    @property
    def blockers(self) -> tuple[str, ...]:
        return FORMAL_BLOCKERS


@dataclass(frozen=True, slots=True)
class VerifiedFailureDiagnostic:
    archive_sha256: str
    completed_session_ids: tuple[str, ...]
    remaining_unobserved_session_ids: tuple[str, ...]
    _validation_seal: InitVar[object] = None

    def __post_init__(self, _validation_seal: object) -> None:
        if _validation_seal is not _SEAL:
            raise TypeError("failure diagnostics are verifier-issued only")
        object.__setattr__(self, "completed_session_ids", tuple(self.completed_session_ids))
        object.__setattr__(
            self,
            "remaining_unobserved_session_ids",
            tuple(self.remaining_unobserved_session_ids),
        )

    @property
    def status(self) -> str:
        return "FAIL_HOLD"

    @property
    def formal_gate_statuses(self) -> tuple[tuple[str, str], ...]:
        return tuple((f"DB-SV{index:02d}", "NOT_RUN") for index in range(7, 13))

    @property
    def formal_admission_passed(self) -> bool:
        return False

    @property
    def research_execution_authorized(self) -> bool:
        return False

    @property
    def first_step_action(self) -> str:
        return "HOLD"


def _role_manifest(files: Mapping[str, bytes]) -> dict[str, Any]:
    manifest = _keys(
        _parse_canonical_object(
            files["evidence_manifest.json"],
            name="role evidence manifest",
            maximum=MAX_JSON_BYTES,
        ),
        {
            "collector_sha256",
            "contract_sha256",
            "domain_scope",
            "file_records",
            "first_step_action",
            "manifest_payload_sha256",
            "network_sha256",
            "program_id",
            "research_execution_authorized",
            "role_id",
            "run_id",
            "schema_version",
            "session_ids",
            "source_commit",
            "status",
        },
        name="role evidence manifest",
    )
    payload = dict(manifest)
    supplied = _sha(
        payload.pop("manifest_payload_sha256"),
        name="role manifest payload SHA-256",
    )
    if _sha256(_canonical_json(payload)) != supplied:
        raise VerificationError("role manifest payload digest differs")
    payload_files = {path: raw for path, raw in files.items() if path != "evidence_manifest.json"}
    if manifest["file_records"] != _records(payload_files):
        raise VerificationError("role manifest file records differ")
    return manifest


def _role_receipt(files: Mapping[str, bytes]) -> dict[str, Any]:
    return _keys(
        _parse_canonical_object(
            files["role_receipt.json"],
            name="role receipt",
            maximum=MAX_JSON_BYTES,
        ),
        {
            "collector_observation_status",
            "contract_sha256",
            "domain_scope",
            "first_step_action",
            "gate_observations",
            "network_sha256",
            "program_id",
            "research_execution_authorized",
            "role_id",
            "run_id",
            "schema_version",
            "session_ids",
            "session_summaries",
            "source_commit",
            "upstream_runtime_attestation_sha256",
            "upstream_tls_evidence_sha256",
            "upstream_tls_input_sha256",
            "upstream_tls_run_id",
        },
        name="role receipt",
    )


def _server_spec(files: Mapping[str, bytes]) -> dict[str, Any]:
    return _keys(
        _parse_canonical_object(
            files["inputs/server_run_spec.json"],
            name="server run spec",
            maximum=64_000,
        ),
        {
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
        },
        name="server run spec",
    )


def _validate_server_paths(spec: Mapping[str, Any]) -> None:
    for key in (
        "compiled_network",
        "runtime_attestation",
        "runtime_lock",
        "sumo_binary",
        "tls_evidence_archive",
        "tls_input_archive",
    ):
        value = spec[key]
        if (
            type(value) is not str
            or not value.startswith("/")
            or "\\" in value
            or "\x00" in value
            or any(part in (".", "..") for part in PurePosixPath(value).parts)
        ):
            raise VerificationError(f"server spec path is not absolute safe POSIX: {key}")


def _validate_runtime_and_tls(
    *,
    files: Mapping[str, bytes],
    root: Path,
    role_id: str,
    source_commit: str,
    tls_run_id: str,
    program_id: str,
    network_sha256: str,
    runtime_module: object,
    tls_module: object,
) -> tuple[object, object, object]:
    runtime_lock_raw = files["inputs/runtime_lock.json"]
    runtime_raw = files["inputs/runtime_attestation.json"]
    verified_runtime = runtime_module.verify_server_runtime_attestation_bytes(
        runtime_lock_raw,
        runtime_raw,
    )
    if (
        verified_runtime.is_server_capture is not True
        or verified_runtime.role_id != role_id
        or verified_runtime.gate_statuses != tuple((gate_id, "PASS") for gate_id in RUNTIME_GATES)
    ):
        raise VerificationError("upstream runtime evidence is not a same-role SV01--04 PASS")
    tls_input_raw = files["inputs/tls_input_archive.tar"]
    tls_evidence_raw = files["inputs/tls_evidence_archive.tar"]
    tls_collector_sha = _sha256((root / TLS_COLLECTOR_RELATIVE_PATH).read_bytes())
    verified_input = tls_module.verify_tls_sv01_input_bundle_bytes(
        tls_input_raw,
        expected_collector_sha256=tls_collector_sha,
        expected_role_id=role_id,
        expected_run_id=tls_run_id,
        expected_source_commit=source_commit,
        expected_source_sha256=_tls_expected_source_sha256(root, tls_module.SOURCE_PATHS),
    )
    verified_tls = tls_module.verify_tls_sv01_role_evidence_bytes(
        tls_evidence_raw,
        verified_input,
    )
    if (
        verified_tls.status != "PASS"
        or verified_tls.role_id != role_id
        or dict(verified_tls.compiled_network_sha256_by_program).get(program_id) != network_sha256
        or verified_input.files["runtime/runtime_lock.json"] != runtime_lock_raw
        or verified_input.files["runtime/runtime_attestation.json"] != runtime_raw
    ):
        raise VerificationError("upstream TLS-SV01 evidence/network/runtime binding differs")
    return verified_runtime, verified_input, verified_tls


def _validate_sumo_attestation_command_identity(
    runtime_raw: bytes,
    *,
    expected_sumo_binary: str,
) -> None:
    attestation = _parse_json_object(
        runtime_raw,
        name="runtime attestation",
        maximum=MAX_JSON_BYTES,
    )
    rows = attestation.get("artifact_evidence")
    matches = (
        [row for row in rows if type(row) is dict and row.get("component_id") == "SUMO"]
        if type(rows) is list
        else []
    )
    if len(matches) != 1 or matches[0].get("realpath") != expected_sumo_binary:
        raise VerificationError("SUMO command path differs from the runtime attestation")
    _sha(matches[0].get("final_sha256"), name="attested SUMO SHA-256")
    _integer(matches[0].get("final_byte_count"), name="attested SUMO byte count", minimum=1)


def verify_server_role_archive_bytes(
    archive_raw: bytes,
    *,
    expected_role_id: str,
    expected_run_id: str,
    expected_source_commit: str,
    repo_root: Path | None = None,
) -> VerifiedServerRoleDiagnostic:
    """Independently replay a complete role archive without running SUMO."""

    if expected_role_id not in REQUIRED_ROLES:
        raise VerificationError("expected role is outside the frozen formal pair")
    _identifier(expected_run_id, name="expected run_id")
    _commit(expected_source_commit)
    root = _repo_root() if repo_root is None else Path(repo_root).resolve()
    files = _read_archive(archive_raw, name="DB-SV07--12 role archive")
    if set(files) != _expected_member_paths():
        raise VerificationError("role archive exact member universe differs")
    if archive_raw != _deterministic_tar_bytes(files):
        raise VerificationError("role archive bytes are not canonical deterministic USTAR")
    manifest = _role_manifest(files)
    receipt = _role_receipt(files)
    spec = _server_spec(files)
    _validate_server_paths(spec)

    contract_raw = files["inputs/contract.json"]
    local_contract_raw = (root / CONTRACT_RELATIVE_PATH).read_bytes()
    collector_raw = files["inputs/collector_source.py"]
    local_collector_raw = (root / COLLECTOR_RELATIVE_PATH).read_bytes()
    if contract_raw != local_contract_raw or collector_raw != local_collector_raw:
        raise VerificationError("archived contract/collector bytes differ from local authority")
    contract = _parse_canonical_object(
        contract_raw,
        name="DB-SV07--12 contract",
        maximum=MAX_JSON_BYTES,
    )
    _validate_contract(contract)
    _verify_local_bindings(
        contract,
        root=root,
        contract_raw=contract_raw,
        collector_raw=collector_raw,
    )

    collector_sha = _sha256(collector_raw)
    contract_sha = _sha256(contract_raw)
    network_sha = _sha256(files["inputs/compiled_network.net.xml"])
    expected_lane_lengths = _compiled_lane_lengths(files["inputs/compiled_network.net.xml"])
    expected_manifest_scalars = {
        "collector_sha256": collector_sha,
        "contract_sha256": contract_sha,
        "domain_scope": DOMAIN_SCOPE,
        "first_step_action": "HOLD",
        "network_sha256": network_sha,
        "program_id": spec["program_id"],
        "research_execution_authorized": False,
        "role_id": expected_role_id,
        "run_id": expected_run_id,
        "schema_version": SCHEMA_VERSION,
        "session_ids": list(SESSION_IDS),
        "source_commit": expected_source_commit,
        "status": "SERVER_CAPTURE_PENDING_INDEPENDENT_REPLAY",
    }
    for key, expected in expected_manifest_scalars.items():
        if manifest.get(key) != expected:
            raise VerificationError(f"role manifest {key} differs")
    if (
        spec["schema_version"] != SPEC_SCHEMA_VERSION
        or spec["role_id"] != expected_role_id
        or spec["run_id"] != expected_run_id
        or spec["source_commit"] != expected_source_commit
        or spec["program_id"] not in PROGRAM_IDS
        or spec["upstream_tls_run_id"] != receipt["upstream_tls_run_id"]
    ):
        raise VerificationError("server run spec identity differs")
    expected_observations = [
        {"gate_id": f"DB-SV{index:02d}", "status": "OBSERVED_NOT_VERIFIED"}
        for index in range(7, 13)
    ]
    expected_receipt_scalars = {
        "collector_observation_status": "SERVER_CAPTURE_PENDING_INDEPENDENT_REPLAY",
        "contract_sha256": contract_sha,
        "domain_scope": DOMAIN_SCOPE,
        "first_step_action": "HOLD",
        "gate_observations": expected_observations,
        "network_sha256": network_sha,
        "program_id": spec["program_id"],
        "research_execution_authorized": False,
        "role_id": expected_role_id,
        "run_id": expected_run_id,
        "schema_version": SCHEMA_VERSION,
        "session_ids": list(SESSION_IDS),
        "source_commit": expected_source_commit,
        "upstream_runtime_attestation_sha256": _sha256(files["inputs/runtime_attestation.json"]),
        "upstream_tls_evidence_sha256": _sha256(files["inputs/tls_evidence_archive.tar"]),
        "upstream_tls_input_sha256": _sha256(files["inputs/tls_input_archive.tar"]),
    }
    for key, expected in expected_receipt_scalars.items():
        if receipt.get(key) != expected:
            raise VerificationError(f"role receipt {key} differs")
    tls_run_id = _identifier(receipt["upstream_tls_run_id"], name="upstream TLS run_id")

    (
        production_controller,
        demand_module,
        event_adapter,
        event_schedule,
        runtime_module,
        tls_module,
    ) = _load_production_modules(root)
    behaviour_contract_raw = (
        root / "configs/physics/t2_demand_behaviour_contract_v0.5.yaml"
    ).read_bytes()
    bundle_raw = demand_module.generate_demand_route_bundle(
        "NOMINAL",
        26_082_814,
        expected_contract_artifact_sha256=demand_module.FROZEN_CONTRACT_ARTIFACT_SHA256,
    ).artifact_bytes
    if files["inputs/production_demand_bundle.json"] != bundle_raw:
        raise VerificationError("production demand bundle exact bytes differ")
    production_controller.verify_behaviour_inputs(behaviour_contract_raw, bundle_raw)
    _validate_runtime_and_tls(
        files=files,
        root=root,
        role_id=expected_role_id,
        source_commit=expected_source_commit,
        tls_run_id=tls_run_id,
        program_id=spec["program_id"],
        network_sha256=network_sha,
        runtime_module=runtime_module,
        tls_module=tls_module,
    )
    _validate_sumo_attestation_command_identity(
        files["inputs/runtime_attestation.json"],
        expected_sumo_binary=spec["sumo_binary"],
    )

    summaries = _object(receipt["session_summaries"], name="session summaries")
    if set(summaries) != set(SESSION_IDS):
        raise VerificationError("role receipt session-summary universe differs")
    process_identities: set[tuple[int, int]] = set()
    ports: set[int] = set()
    trace_digests: list[tuple[str, str]] = []
    expected_context_base = {
        "collector_sha256": collector_sha,
        "contract_sha256": contract_sha,
        "domain_scope": DOMAIN_SCOPE,
        "network_sha256": network_sha,
        "role_id": expected_role_id,
        "run_id": expected_run_id,
        "runtime_attestation_sha256": _sha256(files["inputs/runtime_attestation.json"]),
        "schema_version": CONTEXT_SCHEMA_VERSION,
        "source_commit": expected_source_commit,
        "tls_evidence_sha256": _sha256(files["inputs/tls_evidence_archive.tar"]),
    }
    for session_id in SESSION_IDS:
        base = f"sessions/{session_id}"
        context_raw = files[f"{base}/context.json"]
        trace_raw = files[f"{base}/logical_trace.jsonl"]
        trace = parse_logical_trace_bytes(context_raw, trace_raw)
        expected_context = dict(expected_context_base)
        expected_context["session_id"] = session_id
        if dict(trace.context) != expected_context:
            raise VerificationError(f"trace context differs: {session_id}")
        production_files: dict[str, bytes] = {}
        production_prefix = f"{base}/production/"
        for path, raw in files.items():
            if path.startswith(production_prefix):
                production_files[path.removeprefix(production_prefix)] = raw
        if session_id == "SV07_08_PREVIOUS_STEP_EMPTY_EDGE":
            audit_previous_step_and_empty_edge(trace, production_controller)
        elif session_id == "SV10_PENDING_MUTATION":
            audit_pending_mutation(
                trace,
                production_files=production_files,
                production_controller=production_controller,
                behaviour_contract_raw=behaviour_contract_raw,
                bundle_raw=bundle_raw,
            )
        elif session_id.startswith("SV11_ROUTE_"):
            audit_route_completion(
                trace,
                session_id.removeprefix("SV11_ROUTE_"),
                expected_lane_lengths=expected_lane_lengths,
            )
        else:
            audit_event_and_golden_order(
                trace,
                production_files=production_files,
                production_controller=production_controller,
                event_adapter=event_adapter,
                event_schedule=event_schedule,
                behaviour_contract_raw=behaviour_contract_raw,
                bundle_raw=bundle_raw,
            )
        summary = _expected_session_summary(trace, session_id)
        if summaries[session_id] != summary:
            raise VerificationError(f"role receipt summary differs: {session_id}")
        pid, ticks, port = _verify_process_receipt(
            files,
            base=base,
            session_id=session_id,
            trace=trace,
            network_sha256=network_sha,
            expected_network_path=spec["compiled_network"],
            expected_sumo_binary=spec["sumo_binary"],
            expected_summary=summary,
        )
        identity = (pid, ticks)
        if identity in process_identities or port in ports:
            raise VerificationError("SUMO process identity or remote port was reused")
        process_identities.add(identity)
        ports.add(port)
        trace_digests.append((session_id, _sha256(trace_raw)))
    return VerifiedServerRoleDiagnostic(
        archive_sha256=_sha256(archive_raw),
        collector_sha256=collector_sha,
        contract_sha256=contract_sha,
        network_sha256=network_sha,
        production_bundle_sha256=_sha256(bundle_raw),
        program_id=spec["program_id"],
        role_id=expected_role_id,
        run_id=expected_run_id,
        source_commit=expected_source_commit,
        upstream_tls_run_id=tls_run_id,
        session_trace_sha256=tuple(trace_digests),
        _validation_seal=_SEAL,
    )


def aggregate_server_cross_environment(
    reference: VerifiedServerRoleDiagnostic,
    compatibility: VerifiedServerRoleDiagnostic,
) -> VerifiedCrossEnvironmentDiagnostic:
    """Bind two compatibility diagnostics without treating them as replicates."""

    if not isinstance(reference, VerifiedServerRoleDiagnostic) or not isinstance(
        compatibility, VerifiedServerRoleDiagnostic
    ):
        raise TypeError("cross-environment inputs must be verifier-issued diagnostics")
    if reference.role_id != REFERENCE_ROLE or compatibility.role_id != COMPATIBILITY_ROLE:
        raise VerificationError("cross-environment role order/universe differs")
    for attribute in (
        "collector_sha256",
        "contract_sha256",
        "production_bundle_sha256",
        "program_id",
        "run_id",
        "source_commit",
        "upstream_tls_run_id",
    ):
        if getattr(reference, attribute) != getattr(compatibility, attribute):
            raise VerificationError(f"cross-environment {attribute} differs")
    return VerifiedCrossEnvironmentDiagnostic(
        reference_archive_sha256=reference.archive_sha256,
        compatibility_archive_sha256=compatibility.archive_sha256,
        run_id=reference.run_id,
        source_commit=reference.source_commit,
        program_id=reference.program_id,
        _validation_seal=_SEAL,
    )


def verify_failure_archive_bytes(archive_raw: bytes) -> VerifiedFailureDiagnostic:
    """Verify a bounded collector failure archive; it can only preserve HOLD."""

    files = _read_archive(archive_raw, name="DB-SV07--12 failure archive")
    if (
        "failure_manifest.json" not in files
        or "failure_receipt.json" not in files
        or "evidence_manifest.json" in files
        or archive_raw != _deterministic_tar_bytes(files)
    ):
        raise VerificationError("failure archive envelope differs")
    manifest = _keys(
        _parse_canonical_object(
            files["failure_manifest.json"],
            name="failure manifest",
            maximum=MAX_JSON_BYTES,
        ),
        {
            "domain_scope",
            "file_records",
            "first_step_action",
            "manifest_payload_sha256",
            "research_execution_authorized",
            "schema_version",
            "status",
        },
        name="failure manifest",
    )
    manifest_payload = dict(manifest)
    supplied_manifest_sha = _sha(
        manifest_payload.pop("manifest_payload_sha256"),
        name="failure manifest payload SHA-256",
    )
    payload_files = {path: raw for path, raw in files.items() if path != "failure_manifest.json"}
    if (
        _sha256(_canonical_json(manifest_payload)) != supplied_manifest_sha
        or manifest["file_records"] != _records(payload_files)
        or manifest_payload
        != {
            "domain_scope": DOMAIN_SCOPE,
            "file_records": _records(payload_files),
            "first_step_action": "HOLD",
            "research_execution_authorized": False,
            "schema_version": FAILURE_SCHEMA_VERSION,
            "status": "FAIL_HOLD",
        }
    ):
        raise VerificationError("failure manifest fixed-HOLD semantics differ")
    failure = _keys(
        _parse_canonical_object(
            files["failure_receipt.json"],
            name="failure receipt",
            maximum=MAX_JSON_BYTES,
        ),
        {
            "completed_session_ids",
            "domain_scope",
            "error_class",
            "error_message",
            "first_step_action",
            "gate_results",
            "receipt_sha256",
            "remaining_unobserved_session_ids",
            "research_execution_authorized",
            "schema_version",
            "status",
        },
        name="failure receipt",
    )
    failure_payload = dict(failure)
    supplied_failure_sha = _sha(
        failure_payload.pop("receipt_sha256"),
        name="failure receipt SHA-256",
    )
    completed = _string_list(
        failure["completed_session_ids"],
        name="completed failure sessions",
        sorted_unique=False,
    )
    remaining = _string_list(
        failure["remaining_unobserved_session_ids"],
        name="remaining failure sessions",
        sorted_unique=False,
    )
    expected_completed = [
        session_id
        for session_id in SESSION_IDS
        if f"sessions/{session_id}/process_receipt.json" in files
    ]
    expected_remaining = [
        session_id for session_id in SESSION_IDS if session_id not in expected_completed
    ]
    expected_gate_results = [
        {
            "gate_id": f"DB-SV{index:02d}",
            "missing_reason": "SERVER_CAPTURE_ABORTED_BEFORE_INDEPENDENT_REPLAY",
            "status": "NOT_RUN",
        }
        for index in range(7, 13)
    ]
    if (
        _sha256(_canonical_json(failure_payload)) != supplied_failure_sha
        or completed != expected_completed
        or remaining != expected_remaining
        or failure["domain_scope"] != DOMAIN_SCOPE
        or failure["first_step_action"] != "HOLD"
        or failure["gate_results"] != expected_gate_results
        or failure["research_execution_authorized"] is not False
        or failure["schema_version"] != FAILURE_SCHEMA_VERSION
        or failure["status"] != "FAIL_HOLD"
        or type(failure["error_class"]) is not str
        or not failure["error_class"]
        or type(failure["error_message"]) is not str
        or len(failure["error_message"]) > 4096
    ):
        raise VerificationError("failure receipt fixed-HOLD semantics differ")
    return VerifiedFailureDiagnostic(
        archive_sha256=_sha256(archive_raw),
        completed_session_ids=tuple(completed),
        remaining_unobserved_session_ids=tuple(remaining),
        _validation_seal=_SEAL,
    )


def _diagnostic_payload(value: object) -> dict[str, object]:
    if isinstance(value, VerifiedServerRoleDiagnostic):
        return {
            "blockers": list(value.blockers),
            "diagnostic_raw_replay_passed": value.diagnostic_raw_replay_passed,
            "first_step_action": value.first_step_action,
            "formal_admission_passed": value.formal_admission_passed,
            "formal_gate_statuses": [list(row) for row in value.formal_gate_statuses],
            "research_execution_authorized": value.research_execution_authorized,
            "role_id": value.role_id,
            "run_id": value.run_id,
            "status": value.status,
        }
    if isinstance(value, VerifiedCrossEnvironmentDiagnostic):
        return {
            "blockers": list(value.blockers),
            "first_step_action": value.first_step_action,
            "formal_admission_passed": value.formal_admission_passed,
            "formal_gate_statuses": [list(row) for row in value.formal_gate_statuses],
            "machine_effect_identifiable": value.machine_effect_identifiable,
            "research_execution_authorized": value.research_execution_authorized,
            "scientific_replicate_count": value.scientific_replicate_count,
            "status": value.status,
        }
    if isinstance(value, VerifiedFailureDiagnostic):
        return {
            "completed_session_ids": list(value.completed_session_ids),
            "first_step_action": value.first_step_action,
            "formal_admission_passed": value.formal_admission_passed,
            "formal_gate_statuses": [list(row) for row in value.formal_gate_statuses],
            "remaining_unobserved_session_ids": list(value.remaining_unobserved_session_ids),
            "research_execution_authorized": value.research_execution_authorized,
            "status": value.status,
        }
    raise TypeError("unknown diagnostic result")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Independently replay DB-SV07--12 raw server evidence without SUMO."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    role = subparsers.add_parser("role")
    role.add_argument("--archive", required=True)
    role.add_argument("--expected-role", required=True, choices=REQUIRED_ROLES)
    role.add_argument("--expected-run-id", required=True)
    role.add_argument("--expected-source-commit", required=True)
    cross = subparsers.add_parser("cross")
    cross.add_argument("--reference-archive", required=True)
    cross.add_argument("--compatibility-archive", required=True)
    cross.add_argument("--expected-run-id", required=True)
    cross.add_argument("--expected-source-commit", required=True)
    failure = subparsers.add_parser("failure")
    failure.add_argument("--archive", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    if arguments.command == "role":
        result: object = verify_server_role_archive_bytes(
            Path(arguments.archive).read_bytes(),
            expected_role_id=arguments.expected_role,
            expected_run_id=arguments.expected_run_id,
            expected_source_commit=arguments.expected_source_commit,
        )
    elif arguments.command == "cross":
        reference = verify_server_role_archive_bytes(
            Path(arguments.reference_archive).read_bytes(),
            expected_role_id=REFERENCE_ROLE,
            expected_run_id=arguments.expected_run_id,
            expected_source_commit=arguments.expected_source_commit,
        )
        compatibility = verify_server_role_archive_bytes(
            Path(arguments.compatibility_archive).read_bytes(),
            expected_role_id=COMPATIBILITY_ROLE,
            expected_run_id=arguments.expected_run_id,
            expected_source_commit=arguments.expected_source_commit,
        )
        result = aggregate_server_cross_environment(reference, compatibility)
    else:
        result = verify_failure_archive_bytes(Path(arguments.archive).read_bytes())
    sys.stdout.buffer.write(_canonical_json(_diagnostic_payload(result)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
