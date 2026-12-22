"""Fail-closed v0.5 pre-first-step evidence for a road traffic network.

The module executes the frozen four-TLS setter/getter setup itself, binds it
causally to prelaunch, compiled-network, server-process, session, connection,
and launch identities, then performs the exact time-zero read-only capture.
It cannot advance traffic simulation or authorize research execution while
the real server gates remain NOT_RUN/HOLD.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import struct
import threading
import unicodedata
from dataclasses import InitVar, dataclass, field
from decimal import Decimal, InvalidOperation
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Callable, Protocol
from xml.etree import ElementTree

from .event_adapter import (
    DurableTraceSink,
    ExecutionTraceJournal,
    ExecutionTraceRecord,
    TraceFlushAck,
    TraceRecordType,
    TraciCallKind,
    TraciTransactionExecutor,
    exact_milliseconds_from_seconds,
)
from .prelaunch import ValidatedPrelaunchAuthority
from .server_runtime_v05 import verify_server_runtime_lock_bytes


ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME = "arm_initial_state_evidence.json"
PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME = "pre_first_step_capture_trace.jsonl"
TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME = "tls_setup_readback_evidence.json"
TLS_SETUP_TRACE_ARTIFACT_NAME = "tls_setup_trace.jsonl"
# Backward-compatible symbol, but the heterogeneous legacy filename is gone.
INITIAL_STATE_ARTIFACT_NAME = ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME

INITIAL_STATE_SCHEMA_VERSION = "T2-ARM-INITIAL-STATE-EVIDENCE-v0.5.1"
INITIAL_STATE_RECORD_SCHEMA_VERSION = "T2-PAIR-INITIAL-STATE-RECORD-v0.5.1"
TLS_PLAN_SCHEMA_VERSION = "T2-COMPLETE-4TLS-PLAN-v0.5.1"
TLS_SETUP_EVIDENCE_SCHEMA_VERSION = "T2-TLS-SETUP-READBACK-v0.5.1"
TLS_INITIAL_STATE_PREIMAGE_SCHEMA_VERSION = "T2-TLS-INITIAL-STATE-PREIMAGE-v0.5.1"
CAPTURE_GENESIS_SCHEMA_VERSION = "T2-PRE-FIRST-STEP-GENESIS-v0.5.1"
TLS_SETUP_GENESIS_SCHEMA_VERSION = "T2-TLS-SETUP-GENESIS-v0.5.1"
T2_TLS_SERVER_GATE_ID = "T2-TLS-SV01"
_VALIDATION_SEAL = object()

DEVELOPMENT_EVIDENCE_ROLE = "NON_AUTHORITATIVE_DEVELOPMENT_NOT_RUN"
REAL_SERVER_RECEIPT_CHAIN_STATUS = "NOT_IMPLEMENTED_FAIL_CLOSED"
DEVELOPMENT_EXECUTION_CHAIN_SCHEMA_VERSION = (
    "T2-DEVELOPMENT-EXECUTION-RECEIPT-CHAIN-v0.5.3"
)
DEVELOPMENT_RECEIPT_SCHEMA_VERSION = "T2-DEVELOPMENT-RECEIPT-v0.5.3"
DEVELOPMENT_INITIAL_STATE_BUNDLE_SCHEMA_VERSION = (
    "T2-DEVELOPMENT-INITIAL-STATE-RAW-BUNDLE-v0.5.3"
)
APPEND_ONLY_LEDGER_SCHEMA_VERSION = "T2-APPEND-ONLY-LEDGER-v0.5.3"
MAX_INITIAL_STATE_RAW_BYTES = 16 * 1024 * 1024
MAX_INITIAL_STATE_LEDGER_BYTES = 64 * 1024 * 1024
MAX_INITIAL_STATE_LEDGER_ENTRIES = 4096
MAX_INITIAL_STATE_JSON_DEPTH = 64
MAX_INITIAL_STATE_JSON_NODES = 4_000_000
MAX_INITIAL_STATE_JSON_STRING_UTF8_BYTES = 1 * 1024 * 1024
MAX_INITIAL_STATE_JSON_INTEGER_DIGITS = 128
MAX_INITIAL_STATE_JSON_CONTAINER_ITEMS = 2_000_000
MAX_INITIAL_STATE_TRACE_LINE_BYTES = 1 * 1024 * 1024

FROZEN_TLS_IDS = ("U1", "L1", "U2", "L2")
FROZEN_PROGRAM_IDS = ("OFFSET_0", "OFFSET_STAGGERED")
FROZEN_TLS_PLAN_IDS = frozenset(FROZEN_PROGRAM_IDS)
FROZEN_TLS_PHASE_STATES = ("GGr", "yyr", "rrr", "rrG", "rry", "rrr")
FROZEN_TLS_PHASE_DURATIONS_MS = (28_000, 3_000, 2_000, 22_000, 3_000, 2_000)
FROZEN_TLS_PHASE_NAMES = (
    "CORRIDOR_GREEN",
    "CORRIDOR_YELLOW",
    "ALL_RED_1",
    "CONNECTOR_GREEN",
    "CONNECTOR_YELLOW",
    "ALL_RED_2",
)
FROZEN_TLS_OFFSETS_MS = MappingProxyType(
    {
        "OFFSET_0": MappingProxyType(
            {"U1": 0, "L1": 0, "U2": 0, "L2": 0}
        ),
        "OFFSET_STAGGERED": MappingProxyType(
            {"U1": 0, "L1": 15_000, "U2": 30_000, "L2": 45_000}
        ),
    }
)
FROZEN_TLS_LITERAL_SHA256 = (
    "91cfb25c031d3abd675cdf9de82c4ed0e60b536a204fade33082fa10b8d91724"
)
TLS_CYCLE_MS = sum(FROZEN_TLS_PHASE_DURATIONS_MS)
INITIAL_STATE_GETTER_CALL_COUNT = 20
INITIAL_STATE_GETTER_TRACE_RECORD_COUNT = 40
TLS_SETUP_TRACE_CALL_COUNT = 20
TLS_SETUP_TRACE_RECORD_COUNT = 40

_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
_SHA_RE = re.compile(r"[0-9a-f]{64}\Z")


class InitialStateEvidenceError(ValueError):
    """Evidence is incomplete, noncanonical, forged, or does not bind authority."""


class InitialStateArtifactDurabilityError(RuntimeError):
    """An artifact write was attempted but durable exact readback was not proven."""

    def __init__(self, message: str, *, failure_stage: str) -> None:
        super().__init__(message)
        self.write_attempted = True
        self.failure_stage = failure_stage


class TLSSetupGateStatus(str, Enum):
    NOT_RUN = "NOT_RUN"
    FAIL = "FAIL"


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact bool")
    return value


def _exact_int(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact int")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value


def _exact_str(
    value: object,
    *,
    name: str,
    allow_empty: bool = False,
    maximum_length: int = 4096,
) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact str")
    if unicodedata.normalize("NFC", value) != value:
        raise ValueError(f"{name} must be NFC-normalized")
    if not allow_empty and not value:
        raise ValueError(f"{name} must be nonempty")
    if len(value) > maximum_length:
        raise ValueError(f"{name} exceeds its maximum length")
    if any(
        unicodedata.category(character) in {"Cc", "Cf"}
        for character in value
    ):
        raise ValueError(f"{name} must not contain Cc/Cf characters")
    return value


def _identifier(value: object, *, name: str) -> str:
    result = _exact_str(value, name=name, maximum_length=128)
    if not _ID_RE.fullmatch(result) or result in {".", ".."}:
        raise ValueError(f"{name} is not a safe ASCII identifier")
    return result


def _sha256(value: object, *, name: str) -> str:
    if type(value) is not str or not _SHA_RE.fullmatch(value):
        raise ValueError(f"{name} must be lowercase SHA-256 hexadecimal")
    return value


def _exact_enum(value: object, enum_type: type[Enum], *, name: str) -> Enum:
    if type(value) is not enum_type:
        raise TypeError(f"{name} must be an exact {enum_type.__name__}")
    return value


def _float_hex(value: object, *, name: str, positive_zero_only: bool = False) -> str:
    if type(value) is not float:
        raise TypeError(f"{name} must be an exact float")
    if not math.isfinite(value) or value < 0.0:
        raise ValueError(f"{name} must be finite and nonnegative")
    result = struct.pack(">d", value).hex()
    if positive_zero_only and result != "0000000000000000":
        raise ValueError(f"{name} must be exact IEEE-754 +0.0")
    return result


def _assert_nfc_tree(
    value: object,
    *,
    name: str = "JSON",
    depth: int = 0,
    budget: list[int] | None = None,
) -> None:
    if budget is None:
        budget = [0]
    if depth > MAX_INITIAL_STATE_JSON_DEPTH:
        raise ValueError(f"{name} exceeds the JSON depth cap")
    budget[0] += 1
    if budget[0] > MAX_INITIAL_STATE_JSON_NODES:
        raise ValueError(f"{name} exceeds the JSON node cap")
    if type(value) is str:
        encoded = value.encode("utf-8", errors="strict")
        if len(encoded) > MAX_INITIAL_STATE_JSON_STRING_UTF8_BYTES:
            raise ValueError(f"{name} exceeds the JSON string byte cap")
        _exact_str(
            value,
            name=name,
            allow_empty=True,
            maximum_length=MAX_INITIAL_STATE_JSON_STRING_UTF8_BYTES,
        )
        return
    if type(value) is list:
        if len(value) > MAX_INITIAL_STATE_JSON_CONTAINER_ITEMS:
            raise ValueError(f"{name} exceeds the JSON list cardinality cap")
        for index, item in enumerate(value):
            _assert_nfc_tree(
                item,
                name=f"{name}[{index}]",
                depth=depth + 1,
                budget=budget,
            )
        return
    if type(value) is dict:
        if len(value) > MAX_INITIAL_STATE_JSON_CONTAINER_ITEMS:
            raise ValueError(f"{name} exceeds the JSON object cardinality cap")
        for key, item in value.items():
            _exact_str(
                key,
                name=f"{name} key",
                maximum_length=MAX_INITIAL_STATE_JSON_STRING_UTF8_BYTES,
            )
            _assert_nfc_tree(
                item,
                name=f"{name}.{key}",
                depth=depth + 1,
                budget=budget,
            )
        return
    if value is None or type(value) is bool:
        return
    if type(value) is int:
        if value.bit_length() > MAX_INITIAL_STATE_JSON_INTEGER_DIGITS * 4:
            raise ValueError(f"{name} exceeds the JSON integer digit cap")
        if len(str(abs(value))) > MAX_INITIAL_STATE_JSON_INTEGER_DIGITS:
            raise ValueError(f"{name} exceeds the JSON integer digit cap")
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError(f"{name} must not contain non-finite floats")
        return
    raise TypeError(f"{name} contains non-JSON value {type(value).__name__}")


def _canonical_json_bytes(payload: object) -> bytes:
    try:
        _assert_nfc_tree(payload)
        return (
            json.dumps(
                payload,
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("utf-8", errors="strict")
    except InitialStateEvidenceError:
        raise
    except (
        MemoryError,
        OverflowError,
        RecursionError,
        TypeError,
        UnicodeError,
        ValueError,
    ) as error:
        raise InitialStateEvidenceError(
            "value cannot be serialized as bounded canonical JSON"
        ) from error

def _canonical_digest(payload: object) -> str:
    return hashlib.sha256(_canonical_json_bytes(payload)).hexdigest()


def frozen_tls_literal_payload() -> dict[str, object]:
    return {
        "cycle_ms": TLS_CYCLE_MS,
        "offset_rows": [
            {
                "program_id": program_id,
                "tls_offsets_ms": [
                    {
                        "offset_ms": FROZEN_TLS_OFFSETS_MS[program_id][tls_id],
                        "tls_id": tls_id,
                    }
                    for tls_id in FROZEN_TLS_IDS
                ],
            }
            for program_id in FROZEN_PROGRAM_IDS
        ],
        "phase_durations_ms": list(FROZEN_TLS_PHASE_DURATIONS_MS),
        "phase_names": list(FROZEN_TLS_PHASE_NAMES),
        "phase_states": list(FROZEN_TLS_PHASE_STATES),
        "program_ids": list(FROZEN_PROGRAM_IDS),
        "tls_ids": list(FROZEN_TLS_IDS),
    }


def frozen_tls_literal_sha256() -> str:
    digest = _canonical_digest(frozen_tls_literal_payload())
    if digest != FROZEN_TLS_LITERAL_SHA256:
        raise RuntimeError("frozen TLS literal digest drifted")
    return digest


frozen_tls_literal_sha256()

def _reject_constant(value: str) -> object:
    raise InitialStateEvidenceError(f"non-finite JSON constant is forbidden: {value}")


def _pairs_no_duplicates(
    pairs: list[tuple[str, object]],
) -> dict[str, object]:
    if len(pairs) > MAX_INITIAL_STATE_JSON_CONTAINER_ITEMS:
        raise InitialStateEvidenceError("JSON object cardinality cap exceeded")
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise InitialStateEvidenceError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _parse_bounded_json_int(value: str) -> int:
    digits = value[1:] if value.startswith("-") else value
    if not digits or len(digits) > MAX_INITIAL_STATE_JSON_INTEGER_DIGITS:
        raise InitialStateEvidenceError("JSON integer digit cap exceeded")
    try:
        return int(value, 10)
    except (MemoryError, OverflowError, ValueError) as error:
        raise InitialStateEvidenceError("JSON integer is invalid") from error


def _parse_canonical_json(raw: object, *, name: str) -> dict[str, object]:
    if type(raw) is not bytes or not raw:
        raise InitialStateEvidenceError(f"{name} must be nonempty exact bytes")
    if len(raw) > MAX_INITIAL_STATE_RAW_BYTES:
        raise InitialStateEvidenceError(f"{name} exceeds its raw byte cap")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise InitialStateEvidenceError(f"{name} must not have a BOM")
    if b"\r" in raw or not raw.endswith(b"\n") or raw.endswith(b"\n\n"):
        raise InitialStateEvidenceError(f"{name} must use one terminal LF and no CR")
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_pairs_no_duplicates,
            parse_constant=_reject_constant,
            parse_int=_parse_bounded_json_int,
        )
        if type(value) is not dict:
            raise InitialStateEvidenceError(
                f"{name} root must be an exact object"
            )
        _assert_nfc_tree(value, name=name)
        if _canonical_json_bytes(value) != raw:
            raise InitialStateEvidenceError(f"{name} is not canonical JSON")
        return value
    except InitialStateEvidenceError:
        raise
    except (
        json.JSONDecodeError,
        MemoryError,
        OverflowError,
        RecursionError,
        TypeError,
        UnicodeError,
        ValueError,
    ) as error:
        raise InitialStateEvidenceError(
            f"{name} is not bounded strict canonical JSON: {error}"
        ) from error

def _exact_keys(value: object, expected: frozenset[str], *, name: str) -> dict[str, object]:
    if type(value) is not dict:
        raise InitialStateEvidenceError(f"{name} must be an exact object")
    actual = frozenset(value)
    if actual != expected:
        raise InitialStateEvidenceError(
            f"{name} keys differ; missing={sorted(expected-actual)!r}; "
            f"extra={sorted(actual-expected)!r}"
        )
    return value


def _relative_path(value: object, *, name: str) -> str:
    result = _exact_str(value, name=name)
    if "\\" in result or result.startswith("/") or ":" in result:
        raise ValueError(f"{name} must be a safe POSIX relative path")
    parts = result.split("/")
    if any(not part or part in {".", ".."} or not _ID_RE.fullmatch(part) for part in parts):
        raise ValueError(f"{name} must be a safe POSIX relative path")
    return result


def _scoped_path(scenario_pair_id: str, arm_id: str, run_id: str, name: str) -> str:
    return "runs/{}/{}/{}/{}".format(
        _identifier(scenario_pair_id, name="scenario_pair_id"),
        _identifier(arm_id, name="arm_id"),
        _identifier(run_id, name="run_id"),
        _identifier(name, name="artifact_name"),
    )


@dataclass(frozen=True, slots=True)
class DurableArtifactReceipt:
    """Receipt bytes are development only through exact causal-ledger membership."""

    artifact_name: str
    relative_path: str
    byte_count: int
    record_count: int
    sha256: str
    readback_sha256: str
    acknowledged: bool
    closed: bool
    fsync_acknowledged: bool
    ledger_id: str = "NO_LEDGER"
    ledger_sequence: int = 0
    parent_receipt_sha256: str = "0000000000000000000000000000000000000000000000000000000000000000"
    ledger_entry_sha256: str = "0000000000000000000000000000000000000000000000000000000000000000"

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "artifact_name",
            _identifier(self.artifact_name, name="artifact_name"),
        )
        object.__setattr__(
            self,
            "relative_path",
            _relative_path(self.relative_path, name="relative_path"),
        )
        object.__setattr__(
            self,
            "byte_count",
            _exact_int(self.byte_count, name="byte_count"),
        )
        object.__setattr__(
            self,
            "record_count",
            _exact_int(self.record_count, name="record_count"),
        )
        object.__setattr__(
            self,
            "sha256",
            _sha256(self.sha256, name="sha256"),
        )
        object.__setattr__(
            self,
            "readback_sha256",
            _sha256(self.readback_sha256, name="readback_sha256"),
        )
        _exact_bool(self.acknowledged, name="acknowledged")
        _exact_bool(self.closed, name="closed")
        _exact_bool(self.fsync_acknowledged, name="fsync_acknowledged")
        object.__setattr__(
            self,
            "ledger_id",
            _identifier(self.ledger_id, name="ledger_id"),
        )
        object.__setattr__(
            self,
            "ledger_sequence",
            _exact_int(self.ledger_sequence, name="ledger_sequence"),
        )
        object.__setattr__(
            self,
            "parent_receipt_sha256",
            _sha256(
                self.parent_receipt_sha256,
                name="parent_receipt_sha256",
            ),
        )
        object.__setattr__(
            self,
            "ledger_entry_sha256",
            _sha256(self.ledger_entry_sha256, name="ledger_entry_sha256"),
        )
        if self.ledger_sequence == 0:
            if (
                self.ledger_id != "NO_LEDGER"
                or self.parent_receipt_sha256 != "0" * 64
                or self.ledger_entry_sha256 != "0" * 64
            ):
                raise ValueError("unverified receipt cannot claim ledger ancestry")
        elif self.ledger_entry_sha256 != _canonical_digest(
            self.ledger_preimage_payload()
        ):
            raise ValueError("ledger entry digest differs from receipt preimage")

    def ledger_preimage_payload(self) -> dict[str, object]:
        return {
            "acknowledged": self.acknowledged,
            "artifact_name": self.artifact_name,
            "byte_count": self.byte_count,
            "closed": self.closed,
            "fsync_acknowledged": self.fsync_acknowledged,
            "ledger_id": self.ledger_id,
            "ledger_sequence": self.ledger_sequence,
            "parent_receipt_sha256": self.parent_receipt_sha256,
            "readback_sha256": self.readback_sha256,
            "record_count": self.record_count,
            "relative_path": self.relative_path,
            "sha256": self.sha256,
        }

    def payload(self) -> dict[str, object]:
        return {
            **self.ledger_preimage_payload(),
            "ledger_entry_sha256": self.ledger_entry_sha256,
        }

    def assert_binds(
        self,
        raw: bytes,
        *,
        artifact_name: str,
        relative_path: str,
        record_count: int,
    ) -> None:
        if type(raw) is not bytes:
            raise InitialStateEvidenceError("artifact must be exact bytes")
        if self.artifact_name != artifact_name:
            raise InitialStateEvidenceError("artifact receipt name differs")
        if self.relative_path != relative_path:
            raise InitialStateEvidenceError("artifact run-scoped path differs")
        if self.record_count != record_count or self.byte_count != len(raw):
            raise InitialStateEvidenceError("artifact receipt count differs")
        digest = hashlib.sha256(raw).hexdigest()
        if self.sha256 != digest or self.readback_sha256 != digest:
            raise InitialStateEvidenceError("artifact receipt/readback hash differs")
        if not self.acknowledged or not self.closed:
            raise InitialStateEvidenceError("artifact write/close was not acknowledged")
        if not self.fsync_acknowledged:
            raise InitialStateEvidenceError("artifact fsync was not acknowledged")


def durable_artifact_receipt_raw_bytes(
    receipt: DurableArtifactReceipt,
) -> bytes:
    """Serialize a development receipt for cross-process byte verification."""

    if type(receipt) is not DurableArtifactReceipt:
        raise TypeError("receipt must be exact DurableArtifactReceipt")
    return _canonical_json_bytes(
        {
            "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
            "receipt": receipt.payload(),
            "schema_version": "T2-DEVELOPMENT-ARTIFACT-RECEIPT-v0.5.3",
        }
    )


def reverify_durable_artifact_receipt_raw_bytes(
    raw: bytes,
) -> DurableArtifactReceipt:
    """Rebuild a receipt exclusively from canonical raw bytes."""

    _bounded_raw(
        raw,
        name="durable artifact receipt",
        maximum=MAX_INITIAL_STATE_RAW_BYTES,
    )
    payload = _parse_canonical_json(raw, name="durable artifact receipt")
    _exact_keys(
        payload,
        frozenset({"evidence_role", "receipt", "schema_version"}),
        name="durable artifact receipt",
    )
    if (
        payload["evidence_role"] != DEVELOPMENT_EVIDENCE_ROLE
        or payload["schema_version"]
        != "T2-DEVELOPMENT-ARTIFACT-RECEIPT-v0.5.3"
    ):
        raise InitialStateEvidenceError("artifact receipt role/schema differs")
    values = _exact_keys(
        payload["receipt"],
        frozenset(
            {
                "acknowledged",
                "artifact_name",
                "byte_count",
                "closed",
                "fsync_acknowledged",
                "ledger_entry_sha256",
                "ledger_id",
                "ledger_sequence",
                "parent_receipt_sha256",
                "readback_sha256",
                "record_count",
                "relative_path",
                "sha256",
            }
        ),
        name="durable artifact receipt payload",
    )
    try:
        return DurableArtifactReceipt(**values)
    except Exception as error:
        raise InitialStateEvidenceError(
            "durable artifact receipt fields failed verification"
        ) from error

# Compatibility name now has stronger write/readback semantics.
InitialStateArtifactReceipt = DurableArtifactReceipt


@dataclass(frozen=True, slots=True)
class ArtifactWriteReadback:
    receipt: DurableArtifactReceipt
    readback_bytes: bytes

    def __post_init__(self) -> None:
        if type(self.receipt) is not DurableArtifactReceipt:
            raise TypeError("receipt must be exact DurableArtifactReceipt")
        if type(self.readback_bytes) is not bytes:
            raise TypeError("readback_bytes must be exact bytes")


class DurableInitialStateArtifactWriter(Protocol):
    def write_close_fsync_readback(
        self,
        *,
        artifact_name: str,
        relative_path: str,
        artifact: bytes,
        record_count: int,
    ) -> ArtifactWriteReadback: ...


def _write_artifact(
    writer: DurableInitialStateArtifactWriter,
    *,
    artifact_name: str,
    relative_path: str,
    artifact: bytes,
    record_count: int,
) -> DurableArtifactReceipt:
    method = getattr(writer, "write_close_fsync_readback", None)
    if not callable(method):
        raise TypeError("artifact_writer must provide write_close_fsync_readback")
    try:
        result = method(
            artifact_name=artifact_name,
            relative_path=relative_path,
            artifact=artifact,
            record_count=record_count,
        )
    except Exception as error:
        raise InitialStateArtifactDurabilityError(
            "artifact writer raised after write attempt",
            failure_stage="writer_exception",
        ) from error
    if type(result) is not ArtifactWriteReadback:
        raise InitialStateArtifactDurabilityError(
            "writer returned a non-exact write/readback result",
            failure_stage="result_type",
        )
    try:
        result.receipt.assert_binds(
            artifact,
            artifact_name=artifact_name,
            relative_path=relative_path,
            record_count=record_count,
        )
    except Exception as error:
        raise InitialStateArtifactDurabilityError(
            "writer receipt does not prove durability",
            failure_stage="receipt_validation",
        ) from error
    if result.readback_bytes != artifact:
        raise InitialStateArtifactDurabilityError(
            "post-close readback bytes differ from attempted bytes",
            failure_stage="readback_mismatch",
        )
    return result.receipt

@dataclass(frozen=True, slots=True)
class ReverifiedServerRuntimeLockRaw:
    """A live raw-byte verification result, never an authorization token."""

    raw_bytes: bytes
    artifact_sha256: str
    payload_sha256: str
    evidence_role: str

    @property
    def research_execution_authorized(self) -> bool:
        return False


def reverify_server_runtime_lock_raw_bytes(
    raw: bytes,
) -> ReverifiedServerRuntimeLockRaw:
    """Run the frozen runtime verifier every time raw bytes cross a boundary."""

    try:
        verified = verify_server_runtime_lock_bytes(raw)
    except Exception as error:
        raise InitialStateEvidenceError(
            "server runtime lock raw bytes failed live verification"
        ) from error
    return ReverifiedServerRuntimeLockRaw(
        bytes(raw),
        verified.artifact_sha256,
        verified.payload_sha256,
        DEVELOPMENT_EVIDENCE_ROLE,
    )


def _bounded_raw(value: object, *, name: str, maximum: int) -> bytes:
    if type(value) is not bytes or not value:
        raise InitialStateEvidenceError(f"{name} must be nonempty exact bytes")
    if len(value) > maximum:
        raise InitialStateEvidenceError(f"{name} exceeds its byte cap")
    return value


def _raw_octets(raw: bytes) -> list[int]:
    bounded = _bounded_raw(
        raw,
        name="embedded raw bytes",
        maximum=MAX_INITIAL_STATE_RAW_BYTES,
    )
    try:
        return list(bounded)
    except (MemoryError, OverflowError, RecursionError) as error:
        raise InitialStateEvidenceError(
            "embedded raw bytes could not be materialized"
        ) from error


def _raw_from_octets(value: object, *, name: str) -> bytes:
    if type(value) is not list or not value:
        raise InitialStateEvidenceError(f"{name} must be a nonempty exact list")
    if len(value) > MAX_INITIAL_STATE_RAW_BYTES:
        raise InitialStateEvidenceError(f"{name} exceeds its byte cap")
    if any(type(item) is not int or not 0 <= item <= 255 for item in value):
        raise InitialStateEvidenceError(f"{name} contains a non-octet")
    try:
        return bytes(value)
    except (MemoryError, OverflowError, RecursionError, ValueError) as error:
        raise InitialStateEvidenceError(
            f"{name} could not be materialized as bytes"
        ) from error

def _with_self_hash(
    payload: dict[str, object],
    *,
    field: str,
) -> dict[str, object]:
    if field in payload:
        raise ValueError("self-hash field already exists")
    return {**payload, field: _canonical_digest(payload)}


def _verify_self_hash(
    payload: dict[str, object],
    *,
    field: str,
    name: str,
) -> None:
    digest = _sha256(payload[field], name=f"{name}.{field}")
    preimage = dict(payload)
    del preimage[field]
    if digest != _canonical_digest(preimage):
        raise InitialStateEvidenceError(f"{name} self-hash differs")


def _development_receipt_payload(
    *,
    receipt_kind: str,
    subject_artifact_sha256: str,
    parent_artifact_sha256: str,
    runtime: ReverifiedServerRuntimeLockRaw,
    server_id: str,
    process_id: int,
    process_start_time_ns: int,
    session_id: str,
    connection_id: str,
    launch_id: str,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
) -> dict[str, object]:
    return {
        "arm_id": arm_id,
        "connection_id": connection_id,
        "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
        "launch_id": launch_id,
        "parent_artifact_sha256": parent_artifact_sha256,
        "process_id": process_id,
        "process_start_time_ns": process_start_time_ns,
        "receipt_kind": receipt_kind,
        "run_id": run_id,
        "runtime_lock_artifact_sha256": runtime.artifact_sha256,
        "runtime_lock_payload_sha256": runtime.payload_sha256,
        "scenario_pair_id": scenario_pair_id,
        "schema_version": DEVELOPMENT_RECEIPT_SCHEMA_VERSION,
        "server_id": server_id,
        "session_id": session_id,
        "subject_artifact_sha256": subject_artifact_sha256,
    }


def build_development_execution_receipt_chain_bytes(
    *,
    server_runtime_lock_raw_bytes: bytes,
    server_id: str,
    process_id: int,
    process_start_time_ns: int,
    session_id: str,
    connection_id: str,
    launch_id: str,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
) -> bytes:
    """Build explicit development-only bytes; this cannot attest a server run."""

    runtime = reverify_server_runtime_lock_raw_bytes(
        server_runtime_lock_raw_bytes
    )
    server = _identifier(server_id, name="server_id")
    process = _exact_int(process_id, name="process_id", minimum=1)
    started = _exact_int(
        process_start_time_ns,
        name="process_start_time_ns",
        minimum=1,
    )
    session = _identifier(session_id, name="session_id")
    connection = _identifier(connection_id, name="connection_id")
    launch = _identifier(launch_id, name="launch_id")
    run = _identifier(run_id, name="run_id")
    pair = _identifier(scenario_pair_id, name="scenario_pair_id")
    arm = _identifier(arm_id, name="arm_id")
    common = {
        "arm_id": arm,
        "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
        "launch_id": launch,
        "run_id": run,
        "runtime_lock_artifact_sha256": runtime.artifact_sha256,
        "runtime_lock_payload_sha256": runtime.payload_sha256,
        "scenario_pair_id": pair,
        "schema_version": "T2-DEVELOPMENT-LAUNCH-MANIFEST-v0.5.3",
    }
    launch_manifest = _canonical_json_bytes(
        _with_self_hash(common, field="launch_manifest_sha256")
    )
    manifest_artifact_sha = hashlib.sha256(launch_manifest).hexdigest()
    receipt_common = {
        "runtime": runtime,
        "server_id": server,
        "process_id": process,
        "process_start_time_ns": started,
        "session_id": session,
        "connection_id": connection,
        "launch_id": launch,
        "run_id": run,
        "scenario_pair_id": pair,
        "arm_id": arm,
    }
    process_payload = _development_receipt_payload(
        receipt_kind="PROCESS_START",
        subject_artifact_sha256=runtime.artifact_sha256,
        parent_artifact_sha256=runtime.artifact_sha256,
        **receipt_common,
    )
    process_receipt = _canonical_json_bytes(
        _with_self_hash(process_payload, field="receipt_sha256")
    )
    process_receipt_sha = hashlib.sha256(process_receipt).hexdigest()
    session_payload = _development_receipt_payload(
        receipt_kind="SESSION_OPEN",
        subject_artifact_sha256=process_receipt_sha,
        parent_artifact_sha256=process_receipt_sha,
        **receipt_common,
    )
    session_receipt = _canonical_json_bytes(
        _with_self_hash(session_payload, field="receipt_sha256")
    )
    session_receipt_sha = hashlib.sha256(session_receipt).hexdigest()
    connection_payload = _development_receipt_payload(
        receipt_kind="CONNECTION_OPEN",
        subject_artifact_sha256=session_receipt_sha,
        parent_artifact_sha256=session_receipt_sha,
        **receipt_common,
    )
    connection_receipt = _canonical_json_bytes(
        _with_self_hash(connection_payload, field="receipt_sha256")
    )
    connection_receipt_sha = hashlib.sha256(connection_receipt).hexdigest()
    launch_payload = _development_receipt_payload(
        receipt_kind="LAUNCH_MANIFEST_WRITE",
        subject_artifact_sha256=manifest_artifact_sha,
        parent_artifact_sha256=connection_receipt_sha,
        **receipt_common,
    )
    launch_receipt = _canonical_json_bytes(
        _with_self_hash(launch_payload, field="receipt_sha256")
    )
    chain = {
        "connection_receipt_raw_bytes": _raw_octets(connection_receipt),
        "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
        "launch_manifest_raw_bytes": _raw_octets(launch_manifest),
        "launch_receipt_raw_bytes": _raw_octets(launch_receipt),
        "process_receipt_raw_bytes": _raw_octets(process_receipt),
        "runtime_lock_artifact_sha256": runtime.artifact_sha256,
        "runtime_lock_payload_sha256": runtime.payload_sha256,
        "schema_version": DEVELOPMENT_EXECUTION_CHAIN_SCHEMA_VERSION,
        "session_receipt_raw_bytes": _raw_octets(session_receipt),
    }
    return _canonical_json_bytes(
        _with_self_hash(chain, field="execution_receipt_chain_sha256")
    )


@dataclass(frozen=True, slots=True)
class DevelopmentExecutionReceiptChain:
    raw_bytes: bytes
    runtime_lock_artifact_sha256: str
    runtime_lock_payload_sha256: str
    launch_manifest_raw_bytes: bytes
    launch_receipt_raw_bytes: bytes
    process_receipt_raw_bytes: bytes
    session_receipt_raw_bytes: bytes
    connection_receipt_raw_bytes: bytes
    server_id: str
    process_id: int
    process_start_time_ns: int
    session_id: str
    connection_id: str
    launch_id: str
    run_id: str
    scenario_pair_id: str
    arm_id: str

    @property
    def evidence_role(self) -> str:
        return DEVELOPMENT_EVIDENCE_ROLE

    @property
    def chain_sha256(self) -> str:
        return hashlib.sha256(self.raw_bytes).hexdigest()

    @property
    def research_execution_authorized(self) -> bool:
        return False


def _parse_development_receipt(
    raw: bytes,
    *,
    receipt_kind: str,
) -> dict[str, object]:
    payload = _parse_canonical_json(raw, name=f"{receipt_kind} receipt")
    expected = frozenset(
        {
            "arm_id",
            "connection_id",
            "evidence_role",
            "launch_id",
            "parent_artifact_sha256",
            "process_id",
            "process_start_time_ns",
            "receipt_kind",
            "receipt_sha256",
            "run_id",
            "runtime_lock_artifact_sha256",
            "runtime_lock_payload_sha256",
            "scenario_pair_id",
            "schema_version",
            "server_id",
            "session_id",
            "subject_artifact_sha256",
        }
    )
    _exact_keys(payload, expected, name=f"{receipt_kind} receipt")
    _verify_self_hash(
        payload,
        field="receipt_sha256",
        name=f"{receipt_kind} receipt",
    )
    if (
        payload["schema_version"] != DEVELOPMENT_RECEIPT_SCHEMA_VERSION
        or payload["evidence_role"] != DEVELOPMENT_EVIDENCE_ROLE
        or payload["receipt_kind"] != receipt_kind
    ):
        raise InitialStateEvidenceError("development receipt role/schema differs")
    return payload


def reverify_development_execution_receipt_chain_bytes(
    raw: bytes,
    *,
    server_runtime_lock_raw_bytes: bytes,
) -> DevelopmentExecutionReceiptChain:
    """Reparse every nested raw artifact and verify every chain link."""

    chain_raw = _bounded_raw(
        raw,
        name="development execution receipt chain",
        maximum=MAX_INITIAL_STATE_RAW_BYTES,
    )
    runtime = reverify_server_runtime_lock_raw_bytes(
        server_runtime_lock_raw_bytes
    )
    payload = _parse_canonical_json(
        chain_raw,
        name="development execution receipt chain",
    )
    expected = frozenset(
        {
            "connection_receipt_raw_bytes",
            "evidence_role",
            "execution_receipt_chain_sha256",
            "launch_manifest_raw_bytes",
            "launch_receipt_raw_bytes",
            "process_receipt_raw_bytes",
            "runtime_lock_artifact_sha256",
            "runtime_lock_payload_sha256",
            "schema_version",
            "session_receipt_raw_bytes",
        }
    )
    _exact_keys(payload, expected, name="development execution receipt chain")
    _verify_self_hash(
        payload,
        field="execution_receipt_chain_sha256",
        name="development execution receipt chain",
    )
    if (
        payload["schema_version"]
        != DEVELOPMENT_EXECUTION_CHAIN_SCHEMA_VERSION
        or payload["evidence_role"] != DEVELOPMENT_EVIDENCE_ROLE
        or payload["runtime_lock_artifact_sha256"] != runtime.artifact_sha256
        or payload["runtime_lock_payload_sha256"] != runtime.payload_sha256
    ):
        raise InitialStateEvidenceError("execution chain runtime/role differs")
    launch_manifest = _raw_from_octets(
        payload["launch_manifest_raw_bytes"],
        name="launch_manifest_raw_bytes",
    )
    process_raw = _raw_from_octets(
        payload["process_receipt_raw_bytes"],
        name="process_receipt_raw_bytes",
    )
    session_raw = _raw_from_octets(
        payload["session_receipt_raw_bytes"],
        name="session_receipt_raw_bytes",
    )
    connection_raw = _raw_from_octets(
        payload["connection_receipt_raw_bytes"],
        name="connection_receipt_raw_bytes",
    )
    launch_raw = _raw_from_octets(
        payload["launch_receipt_raw_bytes"],
        name="launch_receipt_raw_bytes",
    )
    manifest = _parse_canonical_json(
        launch_manifest,
        name="development launch manifest",
    )
    manifest_keys = frozenset(
        {
            "arm_id",
            "evidence_role",
            "launch_id",
            "launch_manifest_sha256",
            "run_id",
            "runtime_lock_artifact_sha256",
            "runtime_lock_payload_sha256",
            "scenario_pair_id",
            "schema_version",
        }
    )
    _exact_keys(manifest, manifest_keys, name="development launch manifest")
    _verify_self_hash(
        manifest,
        field="launch_manifest_sha256",
        name="development launch manifest",
    )
    if (
        manifest["schema_version"]
        != "T2-DEVELOPMENT-LAUNCH-MANIFEST-v0.5.3"
        or manifest["evidence_role"] != DEVELOPMENT_EVIDENCE_ROLE
        or manifest["runtime_lock_artifact_sha256"] != runtime.artifact_sha256
        or manifest["runtime_lock_payload_sha256"] != runtime.payload_sha256
    ):
        raise InitialStateEvidenceError("development launch manifest differs")
    process = _parse_development_receipt(
        process_raw,
        receipt_kind="PROCESS_START",
    )
    session = _parse_development_receipt(
        session_raw,
        receipt_kind="SESSION_OPEN",
    )
    connection = _parse_development_receipt(
        connection_raw,
        receipt_kind="CONNECTION_OPEN",
    )
    launch = _parse_development_receipt(
        launch_raw,
        receipt_kind="LAUNCH_MANIFEST_WRITE",
    )
    receipts = (process, session, connection, launch)
    common_fields = (
        "arm_id",
        "connection_id",
        "launch_id",
        "process_id",
        "process_start_time_ns",
        "run_id",
        "runtime_lock_artifact_sha256",
        "runtime_lock_payload_sha256",
        "scenario_pair_id",
        "server_id",
        "session_id",
    )
    if any(
        receipt[field] != process[field]
        for receipt in receipts[1:]
        for field in common_fields
    ):
        raise InitialStateEvidenceError("execution receipt identities differ")
    if any(
        receipt["runtime_lock_artifact_sha256"] != runtime.artifact_sha256
        or receipt["runtime_lock_payload_sha256"] != runtime.payload_sha256
        for receipt in receipts
    ):
        raise InitialStateEvidenceError("receipt runtime binding differs")
    process_sha = hashlib.sha256(process_raw).hexdigest()
    session_sha = hashlib.sha256(session_raw).hexdigest()
    connection_sha = hashlib.sha256(connection_raw).hexdigest()
    manifest_sha = hashlib.sha256(launch_manifest).hexdigest()
    if (
        process["subject_artifact_sha256"] != runtime.artifact_sha256
        or process["parent_artifact_sha256"] != runtime.artifact_sha256
        or session["subject_artifact_sha256"] != process_sha
        or session["parent_artifact_sha256"] != process_sha
        or connection["subject_artifact_sha256"] != session_sha
        or connection["parent_artifact_sha256"] != session_sha
        or launch["subject_artifact_sha256"] != manifest_sha
        or launch["parent_artifact_sha256"] != connection_sha
    ):
        raise InitialStateEvidenceError("execution receipt chain is discontinuous")
    manifest_common = (
        "arm_id",
        "launch_id",
        "run_id",
        "scenario_pair_id",
    )
    if any(manifest[field] != process[field] for field in manifest_common):
        raise InitialStateEvidenceError("launch manifest identity differs")
    return DevelopmentExecutionReceiptChain(
        chain_raw,
        runtime.artifact_sha256,
        runtime.payload_sha256,
        launch_manifest,
        launch_raw,
        process_raw,
        session_raw,
        connection_raw,
        _identifier(process["server_id"], name="server_id"),
        _exact_int(process["process_id"], name="process_id", minimum=1),
        _exact_int(
            process["process_start_time_ns"],
            name="process_start_time_ns",
            minimum=1,
        ),
        _identifier(process["session_id"], name="session_id"),
        _identifier(process["connection_id"], name="connection_id"),
        _identifier(process["launch_id"], name="launch_id"),
        _identifier(process["run_id"], name="run_id"),
        _identifier(process["scenario_pair_id"], name="scenario_pair_id"),
        _identifier(process["arm_id"], name="arm_id"),
    )


@dataclass(frozen=True, slots=True)
class ServerExecutionIdentity:
    """Development identity rebuilt from raw bytes at every use boundary."""

    server_runtime_lock_raw_bytes: bytes
    execution_receipt_chain_raw_bytes: bytes
    _chain_snapshot: DevelopmentExecutionReceiptChain = field(
        init=False,
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        runtime_raw = _bounded_raw(
            self.server_runtime_lock_raw_bytes,
            name="server_runtime_lock_raw_bytes",
            maximum=MAX_INITIAL_STATE_RAW_BYTES,
        )
        chain_raw = _bounded_raw(
            self.execution_receipt_chain_raw_bytes,
            name="execution_receipt_chain_raw_bytes",
            maximum=MAX_INITIAL_STATE_RAW_BYTES,
        )
        chain = reverify_development_execution_receipt_chain_bytes(
            chain_raw,
            server_runtime_lock_raw_bytes=runtime_raw,
        )
        object.__setattr__(self, "_chain_snapshot", chain)
        object.__setattr__(self, "server_runtime_lock_raw_bytes", bytes(runtime_raw))
        object.__setattr__(self, "execution_receipt_chain_raw_bytes", bytes(chain_raw))

    @property
    def _chain(self) -> DevelopmentExecutionReceiptChain:
        return self._chain_snapshot

    @property
    def server_id(self) -> str:
        return self._chain.server_id

    @property
    def server_runtime_sha256(self) -> str:
        return self._chain.runtime_lock_artifact_sha256

    @property
    def server_runtime_payload_sha256(self) -> str:
        return self._chain.runtime_lock_payload_sha256

    @property
    def process_id(self) -> int:
        return self._chain.process_id

    @property
    def process_start_time_ns(self) -> int:
        return self._chain.process_start_time_ns

    @property
    def session_id(self) -> str:
        return self._chain.session_id

    @property
    def connection_id(self) -> str:
        return self._chain.connection_id

    @property
    def launch_id(self) -> str:
        return self._chain.launch_id

    @property
    def run_id(self) -> str:
        return self._chain.run_id

    @property
    def scenario_pair_id(self) -> str:
        return self._chain.scenario_pair_id

    @property
    def arm_id(self) -> str:
        return self._chain.arm_id

    @property
    def launch_manifest_sha256(self) -> str:
        return hashlib.sha256(self._chain.launch_manifest_raw_bytes).hexdigest()

    @property
    def launch_receipt_sha256(self) -> str:
        return hashlib.sha256(self._chain.launch_receipt_raw_bytes).hexdigest()

    @property
    def connection_receipt_raw_bytes(self) -> bytes:
        return self._chain.connection_receipt_raw_bytes

    def payload(self) -> dict[str, object]:
        chain = self._chain
        return {
            "arm_id": chain.arm_id,
            "connection_id": chain.connection_id,
            "connection_receipt_artifact_sha256": hashlib.sha256(
                chain.connection_receipt_raw_bytes
            ).hexdigest(),
            "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
            "execution_receipt_chain_artifact_sha256": chain.chain_sha256,
            "launch_id": chain.launch_id,
            "launch_manifest_sha256": self.launch_manifest_sha256,
            "launch_receipt_sha256": self.launch_receipt_sha256,
            "process_id": chain.process_id,
            "process_start_time_ns": chain.process_start_time_ns,
            "run_id": chain.run_id,
            "scenario_pair_id": chain.scenario_pair_id,
            "server_id": chain.server_id,
            "server_runtime_payload_sha256": chain.runtime_lock_payload_sha256,
            "server_runtime_sha256": chain.runtime_lock_artifact_sha256,
            "session_id": chain.session_id,
        }

    @property
    def identity_sha256(self) -> str:
        return _canonical_digest(self.payload())

    @property
    def research_execution_authorized(self) -> bool:
        return False

@dataclass(frozen=True, slots=True)
class LedgerWriteCloseFsyncAck:
    artifact_name: str
    relative_path: str
    byte_count: int
    sha256: str
    write_closed: bool
    fsync_completed: bool

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "artifact_name",
            _identifier(self.artifact_name, name="artifact_name"),
        )
        object.__setattr__(
            self,
            "relative_path",
            _relative_path(self.relative_path, name="relative_path"),
        )
        object.__setattr__(
            self,
            "byte_count",
            _exact_int(self.byte_count, name="byte_count", minimum=1),
        )
        object.__setattr__(
            self,
            "sha256",
            _sha256(self.sha256, name="sha256"),
        )
        _exact_bool(self.write_closed, name="write_closed")
        _exact_bool(self.fsync_completed, name="fsync_completed")


@dataclass(frozen=True, slots=True)
class LedgerReopenReadback:
    artifact_name: str
    relative_path: str
    readback_bytes: bytes
    readback_sha256: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "artifact_name",
            _identifier(self.artifact_name, name="artifact_name"),
        )
        object.__setattr__(
            self,
            "relative_path",
            _relative_path(self.relative_path, name="relative_path"),
        )
        if type(self.readback_bytes) is not bytes:
            raise TypeError("readback_bytes must be exact bytes")
        digest = _sha256(self.readback_sha256, name="readback_sha256")
        if digest != hashlib.sha256(self.readback_bytes).hexdigest():
            raise ValueError("readback_sha256 does not bind reopened bytes")


@dataclass(frozen=True, slots=True)
class LedgerArtifactWriteResult:
    write_close_fsync: LedgerWriteCloseFsyncAck
    reopen_readback: LedgerReopenReadback

    def __post_init__(self) -> None:
        if type(self.write_close_fsync) is not LedgerWriteCloseFsyncAck:
            raise TypeError("write_close_fsync has the wrong exact type")
        if type(self.reopen_readback) is not LedgerReopenReadback:
            raise TypeError("reopen_readback has the wrong exact type")


class CausalArtifactWriter(Protocol):
    def write_close_fsync_reopen_readback(
        self,
        *,
        artifact_name: str,
        relative_path: str,
        artifact: bytes,
        record_count: int,
    ) -> LedgerArtifactWriteResult: ...


class CausalArtifactLedger:
    """Process-local verifier for monotone durable artifact ancestry."""

    def __init__(
        self,
        *,
        ledger_id: str,
        genesis_sha256: str,
        server_identity: ServerExecutionIdentity,
    ) -> None:
        if type(server_identity) is not ServerExecutionIdentity:
            raise TypeError("server_identity must be exact ServerExecutionIdentity")
        self._ledger_id = _identifier(ledger_id, name="ledger_id")
        self._genesis_sha256 = _sha256(
            genesis_sha256,
            name="genesis_sha256",
        )
        self._server_identity = ServerExecutionIdentity(
            server_identity.server_runtime_lock_raw_bytes,
            server_identity.execution_receipt_chain_raw_bytes,
        )
        self._head_sha256 = self._genesis_sha256
        self._entries: list[
            tuple[DurableArtifactReceipt, str]
        ] = []
        self._lock = threading.Lock()

    @property
    def ledger_id(self) -> str:
        return self._ledger_id

    @property
    def genesis_sha256(self) -> str:
        return self._genesis_sha256

    @property
    def head_sha256(self) -> str:
        return self._head_sha256

    @property
    def entry_count(self) -> int:
        return len(self._entries)

    @property
    def server_identity_sha256(self) -> str:
        return self._server_identity.identity_sha256

    def commit(
        self,
        writer: CausalArtifactWriter,
        *,
        artifact_name: str,
        relative_path: str,
        artifact: bytes,
        record_count: int,
    ) -> DurableArtifactReceipt:
        method = getattr(
            writer,
            "write_close_fsync_reopen_readback",
            None,
        )
        if not callable(method):
            raise TypeError(
                "development writer must provide "
                "write_close_fsync_reopen_readback"
            )
        if type(artifact) is not bytes or not artifact:
            raise TypeError("artifact must be nonempty exact bytes")
        count = _exact_int(record_count, name="record_count", minimum=1)
        try:
            result = method(
                artifact_name=artifact_name,
                relative_path=relative_path,
                artifact=artifact,
                record_count=count,
            )
        except Exception as error:
            raise InitialStateArtifactDurabilityError(
                "causal writer raised",
                failure_stage="writer_exception",
            ) from error
        if type(result) is not LedgerArtifactWriteResult:
            raise InitialStateArtifactDurabilityError(
                "causal writer returned a non-exact result type",
                failure_stage="result_type",
            )
        write = result.write_close_fsync
        readback = result.reopen_readback
        digest = hashlib.sha256(artifact).hexdigest()
        if (
            write.artifact_name != artifact_name
            or write.relative_path != relative_path
            or write.byte_count != len(artifact)
            or write.sha256 != digest
            or not write.write_closed
            or not write.fsync_completed
        ):
            raise InitialStateArtifactDurabilityError(
                "write/close/fsync acknowledgement differs",
                failure_stage="write_close_fsync",
            )
        if (
            readback.artifact_name != artifact_name
            or readback.relative_path != relative_path
            or readback.readback_bytes != artifact
            or readback.readback_sha256 != digest
        ):
            raise InitialStateArtifactDurabilityError(
                "reopen/readback evidence differs",
                failure_stage="reopen_readback",
            )
        with self._lock:
            sequence = len(self._entries) + 1
            parent = self._head_sha256
            preimage = {
                "acknowledged": True,
                "artifact_name": artifact_name,
                "byte_count": len(artifact),
                "closed": True,
                "fsync_acknowledged": True,
                "ledger_id": self._ledger_id,
                "ledger_sequence": sequence,
                "parent_receipt_sha256": parent,
                "readback_sha256": digest,
                "record_count": count,
                "relative_path": relative_path,
                "sha256": digest,
            }
            entry_hash = _canonical_digest(preimage)
            receipt = DurableArtifactReceipt(
                artifact_name,
                relative_path,
                len(artifact),
                count,
                digest,
                digest,
                True,
                True,
                True,
                self._ledger_id,
                sequence,
                parent,
                entry_hash,
            )
            self._entries.append((receipt, digest))
            self._head_sha256 = entry_hash
            return receipt

    @property
    def raw_bytes(self) -> bytes:
        header = {
            "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
            "genesis_sha256": self._genesis_sha256,
            "ledger_id": self._ledger_id,
            "record_type": "GENESIS",
            "schema_version": APPEND_ONLY_LEDGER_SCHEMA_VERSION,
            "server_execution_identity_sha256": (
                self._server_identity.identity_sha256
            ),
        }
        raw = _canonical_json_bytes(
            _with_self_hash(header, field="header_sha256")
        )
        for receipt, _digest in self._entries:
            raw += _canonical_json_bytes(
                {
                    "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
                    "receipt": receipt.payload(),
                    "record_type": "ARTIFACT",
                    "schema_version": APPEND_ONLY_LEDGER_SCHEMA_VERSION,
                }
            )
        return raw
    @classmethod
    def rebuild_from_raw_bytes(
        cls,
        raw: bytes,
        *,
        server_identity: ServerExecutionIdentity,
    ) -> "CausalArtifactLedger":
        rebuilt = reverify_append_only_ledger_bytes(raw)
        if type(server_identity) is not ServerExecutionIdentity:
            raise TypeError("server_identity must be exact ServerExecutionIdentity")
        if (
            rebuilt.server_execution_identity_sha256
            != server_identity.identity_sha256
        ):
            raise InitialStateEvidenceError("ledger raw identity differs")
        ledger = cls(
            ledger_id=rebuilt.ledger_id,
            genesis_sha256=rebuilt.genesis_sha256,
            server_identity=server_identity,
        )
        ledger._entries = [
            (receipt, receipt.sha256) for receipt in rebuilt.receipts
        ]
        ledger._head_sha256 = rebuilt.head_sha256
        return ledger
    def assert_development_member(
        self,
        receipt: object,
        raw: bytes,
        *,
        expected_parent_sha256: str,
    ) -> DurableArtifactReceipt:
        if type(receipt) is not DurableArtifactReceipt:
            raise TypeError("receipt must be exact DurableArtifactReceipt")
        parent = _sha256(
            expected_parent_sha256,
            name="expected_parent_sha256",
        )
        if receipt.ledger_sequence <= 0:
            raise InitialStateEvidenceError(
                "self-constructed/unverified receipt is forbidden"
            )
        index = receipt.ledger_sequence - 1
        rebuilt = reverify_append_only_ledger_bytes(self.raw_bytes)
        if rebuilt.server_execution_identity_sha256 != self.server_identity_sha256:
            raise InitialStateEvidenceError("ledger identity binding differs")
        if index >= rebuilt.entry_count:
            raise InitialStateEvidenceError("receipt is absent from ledger bytes")
        development = rebuilt.receipts[index]
        digest = development.sha256
        if development.payload() != receipt.payload():
            raise InitialStateEvidenceError("receipt differs from ledger bytes")
        if receipt.parent_receipt_sha256 != parent:
            raise InitialStateEvidenceError("receipt parent is not causal")
        if digest != hashlib.sha256(raw).hexdigest():
            raise InitialStateEvidenceError("ledger digest differs from bytes")
        return receipt


@dataclass(frozen=True, slots=True)
class ReverifiedAppendOnlyLedger:
    raw_bytes: bytes
    ledger_id: str
    genesis_sha256: str
    server_execution_identity_sha256: str
    receipts: tuple[DurableArtifactReceipt, ...]

    @property
    def head_sha256(self) -> str:
        if not self.receipts:
            return self.genesis_sha256
        return self.receipts[-1].ledger_entry_sha256

    @property
    def entry_count(self) -> int:
        return len(self.receipts)

    @property
    def evidence_role(self) -> str:
        return DEVELOPMENT_EVIDENCE_ROLE

    @property
    def research_execution_authorized(self) -> bool:
        return False


def reverify_append_only_ledger_bytes(
    raw: bytes,
) -> ReverifiedAppendOnlyLedger:
    """Rebuild ledger ancestry from bytes, without process-local membership."""

    ledger_raw = _bounded_raw(
        raw,
        name="append-only ledger",
        maximum=MAX_INITIAL_STATE_LEDGER_BYTES,
    )
    if b"\r" in ledger_raw or not ledger_raw.endswith(b"\n"):
        raise InitialStateEvidenceError("append-only ledger framing differs")
    line_count = ledger_raw.count(b"\n")
    if line_count - 1 > MAX_INITIAL_STATE_LEDGER_ENTRIES:
        raise InitialStateEvidenceError("append-only ledger entry cap exceeded")
    try:
        lines = ledger_raw.splitlines(keepends=True)
    except (MemoryError, OverflowError, RecursionError) as error:
        raise InitialStateEvidenceError(
            "append-only ledger could not be split within resource limits"
        ) from error
    header = _parse_canonical_json(lines[0], name="append-only ledger header")
    header_keys = frozenset(
        {
            "evidence_role",
            "genesis_sha256",
            "header_sha256",
            "ledger_id",
            "record_type",
            "schema_version",
            "server_execution_identity_sha256",
        }
    )
    _exact_keys(header, header_keys, name="append-only ledger header")
    _verify_self_hash(
        header,
        field="header_sha256",
        name="append-only ledger header",
    )
    if (
        header["schema_version"] != APPEND_ONLY_LEDGER_SCHEMA_VERSION
        or header["evidence_role"] != DEVELOPMENT_EVIDENCE_ROLE
        or header["record_type"] != "GENESIS"
    ):
        raise InitialStateEvidenceError("append-only ledger header differs")
    ledger_id = _identifier(header["ledger_id"], name="ledger_id")
    genesis = _sha256(header["genesis_sha256"], name="genesis_sha256")
    identity_sha = _sha256(
        header["server_execution_identity_sha256"],
        name="server_execution_identity_sha256",
    )
    receipts: list[DurableArtifactReceipt] = []
    parent = genesis
    entry_keys = frozenset(
        {"evidence_role", "receipt", "record_type", "schema_version"}
    )
    for sequence, line in enumerate(lines[1:], start=1):
        entry = _parse_canonical_json(
            line,
            name=f"append-only ledger entry {sequence}",
        )
        _exact_keys(
            entry,
            entry_keys,
            name=f"append-only ledger entry {sequence}",
        )
        if (
            entry["schema_version"] != APPEND_ONLY_LEDGER_SCHEMA_VERSION
            or entry["evidence_role"] != DEVELOPMENT_EVIDENCE_ROLE
            or entry["record_type"] != "ARTIFACT"
        ):
            raise InitialStateEvidenceError("append-only ledger entry differs")
        wrapper = _canonical_json_bytes(
            {
                "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
                "receipt": entry["receipt"],
                "schema_version": (
                    "T2-DEVELOPMENT-ARTIFACT-RECEIPT-v0.5.3"
                ),
            }
        )
        receipt = reverify_durable_artifact_receipt_raw_bytes(wrapper)
        if (
            receipt.ledger_id != ledger_id
            or receipt.ledger_sequence != sequence
            or receipt.parent_receipt_sha256 != parent
        ):
            raise InitialStateEvidenceError(
                "append-only ledger sequence/parent differs"
            )
        receipts.append(receipt)
        parent = receipt.ledger_entry_sha256
    return ReverifiedAppendOnlyLedger(
        ledger_raw,
        ledger_id,
        genesis,
        identity_sha,
        tuple(receipts),
    )

class OSInitialStateArtifactStore:
    """Concrete create-once writer with close, fsync, reopen, and readback."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def _target(self, relative_path: str) -> Path:
        safe = _relative_path(relative_path, name="relative_path")
        target = (self._root / Path(*safe.split("/"))).resolve()
        try:
            target.relative_to(self._root)
        except ValueError as error:
            raise InitialStateArtifactDurabilityError(
                "artifact path escapes the store root",
                failure_stage="path_resolution",
            ) from error
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    @staticmethod
    def _write_all(fd: int, raw: bytes) -> None:
        view = memoryview(raw)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise OSError("short OS write")
            view = view[written:]

    @staticmethod
    def _flags(*, append: bool, exclusive: bool) -> int:
        flags = os.O_WRONLY | os.O_CREAT
        if append:
            flags |= os.O_APPEND
        if exclusive:
            flags |= os.O_EXCL
        flags |= getattr(os, "O_BINARY", 0)
        return flags

    def _reopen(self, target: Path, *, maximum: int) -> bytes:
        try:
            with target.open("rb") as handle:
                raw = handle.read(maximum + 1)
        except Exception as error:
            raise InitialStateArtifactDurabilityError(
                "artifact reopen/readback failed",
                failure_stage="reopen_readback",
            ) from error
        if len(raw) > maximum:
            raise InitialStateArtifactDurabilityError(
                "artifact readback exceeds byte cap",
                failure_stage="readback_cap",
            )
        return raw

    def _write_close_fsync(
        self,
        target: Path,
        raw: bytes,
        *,
        append: bool,
        exclusive: bool,
    ) -> None:
        fd: int | None = None
        try:
            fd = os.open(
                str(target),
                self._flags(append=append, exclusive=exclusive),
                0o600,
            )
            self._write_all(fd, raw)
            os.fsync(fd)
        except Exception as error:
            raise InitialStateArtifactDurabilityError(
                "OS write/close/fsync failed",
                failure_stage="os_write_close_fsync",
            ) from error
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass

    def write_close_fsync_reopen_readback(
        self,
        *,
        artifact_name: str,
        relative_path: str,
        artifact: bytes,
        record_count: int,
    ) -> LedgerArtifactWriteResult:
        name = _identifier(artifact_name, name="artifact_name")
        raw = _bounded_raw(
            artifact,
            name="artifact",
            maximum=MAX_INITIAL_STATE_RAW_BYTES,
        )
        _exact_int(record_count, name="record_count", minimum=1)
        target = self._target(relative_path)
        self._write_close_fsync(
            target,
            raw,
            append=False,
            exclusive=True,
        )
        readback = self._reopen(target, maximum=MAX_INITIAL_STATE_RAW_BYTES)
        digest = hashlib.sha256(raw).hexdigest()
        return LedgerArtifactWriteResult(
            LedgerWriteCloseFsyncAck(
                name,
                _relative_path(relative_path, name="relative_path"),
                len(raw),
                digest,
                True,
                True,
            ),
            LedgerReopenReadback(
                name,
                _relative_path(relative_path, name="relative_path"),
                readback,
                hashlib.sha256(readback).hexdigest(),
            ),
        )

    def create_append_only_ledger(
        self,
        *,
        relative_path: str,
        header_bytes: bytes,
    ) -> bytes:
        raw = _bounded_raw(
            header_bytes,
            name="ledger header",
            maximum=MAX_INITIAL_STATE_LEDGER_BYTES,
        )
        target = self._target(relative_path)
        self._write_close_fsync(
            target,
            raw,
            append=False,
            exclusive=True,
        )
        readback = self._reopen(
            target,
            maximum=MAX_INITIAL_STATE_LEDGER_BYTES,
        )
        if readback != raw:
            raise InitialStateArtifactDurabilityError(
                "ledger header readback differs",
                failure_stage="ledger_header_readback",
            )
        return readback

    def append_ledger_line(
        self,
        *,
        relative_path: str,
        expected_prefix: bytes,
        line_bytes: bytes,
    ) -> bytes:
        prefix = _bounded_raw(
            expected_prefix,
            name="ledger expected prefix",
            maximum=MAX_INITIAL_STATE_LEDGER_BYTES,
        )
        line = _bounded_raw(
            line_bytes,
            name="ledger append line",
            maximum=MAX_INITIAL_STATE_RAW_BYTES,
        )
        if b"\r" in line or not line.endswith(b"\n") or line.count(b"\n") != 1:
            raise InitialStateArtifactDurabilityError(
                "ledger append must be one canonical line",
                failure_stage="ledger_line_framing",
            )
        target = self._target(relative_path)
        before = self._reopen(
            target,
            maximum=MAX_INITIAL_STATE_LEDGER_BYTES,
        )
        if before != prefix:
            raise InitialStateArtifactDurabilityError(
                "ledger prefix differs before append",
                failure_stage="ledger_prefix",
            )
        self._write_close_fsync(
            target,
            line,
            append=True,
            exclusive=False,
        )
        readback = self._reopen(
            target,
            maximum=MAX_INITIAL_STATE_LEDGER_BYTES,
        )
        if readback != prefix + line:
            raise InitialStateArtifactDurabilityError(
                "ledger append readback differs",
                failure_stage="ledger_append_readback",
            )
        return readback

    def read_ledger_bytes(self, *, relative_path: str) -> bytes:
        return self._reopen(
            self._target(relative_path),
            maximum=MAX_INITIAL_STATE_LEDGER_BYTES,
        )


class _OSLedgerSingleWriterLock:
    """One local OS-file writer lease; it has no provenance meaning."""

    def __init__(
        self,
        store: OSInitialStateArtifactStore,
        *,
        relative_path: str,
    ) -> None:
        self._fd: int | None = None
        lock_path = store._target(f"{relative_path}.writer.lock")
        fd: int | None = None
        try:
            flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)
            fd = os.open(lock_path, flags, 0o600)
            if os.fstat(fd).st_size == 0:
                OSInitialStateArtifactStore._write_all(fd, b"\0")
                os.fsync(fd)
            os.lseek(fd, 0, os.SEEK_SET)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._fd = fd
        except Exception as error:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            raise InitialStateArtifactDurabilityError(
                "append-only ledger already has a live writer",
                failure_stage="ledger_single_writer_lock",
            ) from error

    def close(self) -> None:
        fd = self._fd
        if fd is None:
            return
        self._fd = None
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            try:
                os.close(fd)
            except OSError:
                pass


class OSAppendOnlyArtifactLedger:
    """Reopenable local single-writer ledger; unsigned hashes prove no origin."""

    def __init__(
        self,
        store: OSInitialStateArtifactStore,
        *,
        ledger_id: str,
        genesis_sha256: str,
        server_identity: ServerExecutionIdentity,
        relative_path: str,
    ) -> None:
        if type(store) is not OSInitialStateArtifactStore:
            raise TypeError("store must be exact OSInitialStateArtifactStore")
        if type(server_identity) is not ServerExecutionIdentity:
            raise TypeError("server_identity must be exact ServerExecutionIdentity")
        self._store = store
        self._relative_path = _relative_path(
            relative_path,
            name="ledger_relative_path",
        )
        self._closed = False
        self._poisoned = False
        self._writer_lock = _OSLedgerSingleWriterLock(
            store,
            relative_path=self._relative_path,
        )
        try:
            self._memory = CausalArtifactLedger(
                ledger_id=ledger_id,
                genesis_sha256=genesis_sha256,
                server_identity=server_identity,
            )
            raw = store.create_append_only_ledger(
                relative_path=self._relative_path,
                header_bytes=self._memory.raw_bytes,
            )
            rebuilt = reverify_append_only_ledger_bytes(raw)
            if (
                rebuilt.server_execution_identity_sha256
                != server_identity.identity_sha256
            ):
                raise InitialStateArtifactDurabilityError(
                    "ledger header identity differs",
                    failure_stage="ledger_header_identity",
                )
        except Exception:
            self._writer_lock.close()
            self._closed = True
            raise

    @classmethod
    def open_existing(
        cls,
        store: OSInitialStateArtifactStore,
        *,
        server_identity: ServerExecutionIdentity,
        relative_path: str,
    ) -> "OSAppendOnlyArtifactLedger":
        """Acquire the writer lease, reverify persisted bytes, and resume."""

        if type(store) is not OSInitialStateArtifactStore:
            raise TypeError("store must be exact OSInitialStateArtifactStore")
        if type(server_identity) is not ServerExecutionIdentity:
            raise TypeError("server_identity must be exact ServerExecutionIdentity")
        selected_path = _relative_path(
            relative_path,
            name="ledger_relative_path",
        )
        instance = cls.__new__(cls)
        instance._store = store
        instance._relative_path = selected_path
        instance._closed = False
        instance._poisoned = False
        instance._writer_lock = _OSLedgerSingleWriterLock(
            store,
            relative_path=selected_path,
        )
        try:
            raw = store.read_ledger_bytes(relative_path=selected_path)
            rebuilt = reverify_append_only_ledger_bytes(raw)
            if (
                rebuilt.server_execution_identity_sha256
                != server_identity.identity_sha256
            ):
                raise InitialStateArtifactDurabilityError(
                    "existing ledger identity differs",
                    failure_stage="ledger_reopen_identity",
                )
            instance._memory = CausalArtifactLedger.rebuild_from_raw_bytes(
                raw,
                server_identity=server_identity,
            )
        except Exception:
            instance._writer_lock.close()
            instance._closed = True
            raise
        return instance

    @property
    def evidence_role(self) -> str:
        return DEVELOPMENT_EVIDENCE_ROLE

    @property
    def provenance_status(self) -> str:
        return "UNSIGNED_HASH_LEDGER_DOES_NOT_PROVE_SERVER_ORIGIN_P1_HOLD"

    @property
    def server_origin_proven(self) -> bool:
        return False

    @property
    def research_execution_authorized(self) -> bool:
        return False

    @property
    def first_step_action(self) -> str:
        return "HOLD"

    def _require_live_writer(self) -> None:
        if self._closed:
            raise RuntimeError("append-only ledger writer is closed")
        if self._poisoned:
            raise RuntimeError("append-only ledger writer is fail-closed")

    @property
    def raw_bytes(self) -> bytes:
        self._require_live_writer()
        raw = self._store.read_ledger_bytes(
            relative_path=self._relative_path
        )
        rebuilt = reverify_append_only_ledger_bytes(raw)
        if (
            rebuilt.server_execution_identity_sha256
            != self._memory.server_identity_sha256
            or raw != self._memory.raw_bytes
        ):
            self._poisoned = True
            raise InitialStateArtifactDurabilityError(
                "persisted ledger differs from reconstructed writer state",
                failure_stage="ledger_live_state",
            )
        return raw

    def commit(
        self,
        *,
        artifact_name: str,
        relative_path: str,
        artifact: bytes,
        record_count: int,
    ) -> DurableArtifactReceipt:
        self._require_live_writer()
        before = self.raw_bytes
        receipt = self._memory.commit(
            self._store,
            artifact_name=artifact_name,
            relative_path=relative_path,
            artifact=artifact,
            record_count=record_count,
        )
        after = self._memory.raw_bytes
        if not after.startswith(before):
            self._poisoned = True
            raise InitialStateArtifactDurabilityError(
                "ledger process state lost its prefix",
                failure_stage="ledger_process_prefix",
            )
        try:
            persisted = self._store.append_ledger_line(
                relative_path=self._relative_path,
                expected_prefix=before,
                line_bytes=after[len(before):],
            )
            rebuilt = reverify_append_only_ledger_bytes(persisted)
            if (
                rebuilt.head_sha256 != receipt.ledger_entry_sha256
                or rebuilt.receipts[-1].payload() != receipt.payload()
            ):
                raise InitialStateArtifactDurabilityError(
                    "persisted ledger does not bind committed receipt",
                    failure_stage="ledger_rebuild",
                )
        except Exception:
            self._poisoned = True
            raise
        return receipt

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._writer_lock.close()

    def __enter__(self) -> "OSAppendOnlyArtifactLedger":
        self._require_live_writer()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

def _bind_connection_receipt_to_arm(
    port: object,
    *,
    identity: ServerExecutionIdentity,
    scenario_pair_id: str,
    arm_id: str,
    run_id: str,
) -> str:
    """Bind logical connection bytes; Python object identity is irrelevant."""

    if port is None:
        raise TypeError("port must be a concrete object")
    if type(identity) is not ServerExecutionIdentity:
        raise TypeError("identity must be exact ServerExecutionIdentity")
    chain = reverify_development_execution_receipt_chain_bytes(
        identity.execution_receipt_chain_raw_bytes,
        server_runtime_lock_raw_bytes=identity.server_runtime_lock_raw_bytes,
    )
    expected = (
        _identifier(scenario_pair_id, name="scenario_pair_id"),
        _identifier(arm_id, name="arm_id"),
        _identifier(run_id, name="run_id"),
    )
    if (chain.scenario_pair_id, chain.arm_id, chain.run_id) != expected:
        raise InitialStateEvidenceError(
            "connection receipt run/pair/arm binding differs"
        )
    return _canonical_digest(
        {
            "arm_id": chain.arm_id,
            "connection_id": chain.connection_id,
            "connection_receipt_artifact_sha256": hashlib.sha256(
                chain.connection_receipt_raw_bytes
            ).hexdigest(),
            "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
            "execution_receipt_chain_artifact_sha256": chain.chain_sha256,
            "run_id": chain.run_id,
            "scenario_pair_id": chain.scenario_pair_id,
        }
    )

@dataclass(frozen=True, slots=True)
class TLSPhaseRecord:
    phase_index: int
    duration_ms: int
    red_yellow_green_state: str
    phase_name: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "phase_index", _exact_int(self.phase_index, name="phase_index"))
        object.__setattr__(
            self,
            "duration_ms",
            _exact_int(self.duration_ms, name="duration_ms", minimum=1),
        )
        object.__setattr__(
            self,
            "red_yellow_green_state",
            _exact_str(self.red_yellow_green_state, name="red_yellow_green_state"),
        )
        object.__setattr__(self, "phase_name", _identifier(self.phase_name, name="phase_name"))

    def payload(self) -> dict[str, object]:
        return {
            "duration_ms": self.duration_ms,
            "phase_index": self.phase_index,
            "phase_name": self.phase_name,
            "red_yellow_green_state": self.red_yellow_green_state,
        }


@dataclass(frozen=True, slots=True)
class TLSProgramRecord:
    tls_id: str
    program_id: str
    offset_ms: int
    phases: tuple[TLSPhaseRecord, ...]

    def __post_init__(self) -> None:
        tls_id = _identifier(self.tls_id, name="tls_id")
        program_id = _identifier(self.program_id, name="program_id")
        offset_ms = _exact_int(self.offset_ms, name="offset_ms")
        if type(self.phases) is not tuple:
            raise TypeError("phases must be an exact tuple")
        if any(type(row) is not TLSPhaseRecord for row in self.phases):
            raise TypeError("phases must contain exact TLSPhaseRecord values")
        phases = tuple(
            TLSPhaseRecord(
                row.phase_index,
                row.duration_ms,
                row.red_yellow_green_state,
                row.phase_name,
            )
            for row in self.phases
        )
        object.__setattr__(self, "tls_id", tls_id)
        object.__setattr__(self, "program_id", program_id)
        object.__setattr__(self, "offset_ms", offset_ms)
        object.__setattr__(self, "phases", phases)

    def payload(self) -> dict[str, object]:
        return {
            "offset_ms": self.offset_ms,
            "phases": [row.payload() for row in self.phases],
            "program_id": self.program_id,
            "tls_id": self.tls_id,
        }


def _frozen_phase_records() -> tuple[TLSPhaseRecord, ...]:
    return tuple(
        TLSPhaseRecord(index, duration, state, name)
        for index, (duration, state, name) in enumerate(
            zip(
                FROZEN_TLS_PHASE_DURATIONS_MS,
                FROZEN_TLS_PHASE_STATES,
                FROZEN_TLS_PHASE_NAMES,
                strict=True,
            )
        )
    )


def _frozen_program_records() -> tuple[TLSProgramRecord, ...]:
    return tuple(
        TLSProgramRecord(
            tls_id,
            program_id,
            FROZEN_TLS_OFFSETS_MS[program_id][tls_id],
            _frozen_phase_records(),
        )
        for tls_id in FROZEN_TLS_IDS
        for program_id in FROZEN_PROGRAM_IDS
    )


@dataclass(frozen=True, slots=True)
class ExpectedTLSInitialState:
    """The frozen theoretical clock state, never caller authority."""

    tls_id: str
    program_id: str
    phase_index: int
    red_yellow_green_state: str
    next_switch_ms: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "tls_id", _identifier(self.tls_id, name="tls_id"))
        object.__setattr__(self, "program_id", _identifier(self.program_id, name="program_id"))
        object.__setattr__(self, "phase_index", _exact_int(self.phase_index, name="phase_index"))
        object.__setattr__(
            self,
            "red_yellow_green_state",
            _exact_str(self.red_yellow_green_state, name="red_yellow_green_state"),
        )
        object.__setattr__(
            self,
            "next_switch_ms",
            _exact_int(self.next_switch_ms, name="next_switch_ms", minimum=1),
        )

    def payload(self) -> dict[str, object]:
        return {
            "next_switch_ms": self.next_switch_ms,
            "phase_index": self.phase_index,
            "program_id": self.program_id,
            "red_yellow_green_state": self.red_yellow_green_state,
            "tls_id": self.tls_id,
        }


TheoreticalTLSInitialState = ExpectedTLSInitialState


@dataclass(frozen=True, slots=True)
class FrozenTLSPlanAuthority:
    """Complete immutable 4-TLS x 2-program authority and selected program."""

    selected_program_id: str
    program_records: tuple[TLSProgramRecord, ...]

    def __post_init__(self) -> None:
        selected = _identifier(self.selected_program_id, name="selected_program_id")
        if selected not in FROZEN_PROGRAM_IDS:
            raise ValueError("selected_program_id is not one of the two frozen programs")
        if type(self.program_records) is not tuple:
            raise TypeError("program_records must be an exact tuple")
        if any(type(row) is not TLSProgramRecord for row in self.program_records):
            raise TypeError("program_records must contain exact TLSProgramRecord values")
        rebuilt = tuple(
            TLSProgramRecord(row.tls_id, row.program_id, row.offset_ms, row.phases)
            for row in self.program_records
        )
        expected = _frozen_program_records()
        if [row.payload() for row in rebuilt] != [row.payload() for row in expected]:
            raise ValueError(
                "program_records must equal the frozen complete 4-TLS x 2-program plan"
            )
        object.__setattr__(self, "selected_program_id", selected)
        object.__setattr__(self, "program_records", rebuilt)

    @classmethod
    def frozen(cls, selected_program_id: str) -> FrozenTLSPlanAuthority:
        return cls(selected_program_id, _frozen_program_records())

    @classmethod
    def from_complete_plan(
        cls,
        selected_program_id: str,
        program_records: tuple[TLSProgramRecord, ...] | None = None,
    ) -> FrozenTLSPlanAuthority:
        return cls(
            selected_program_id,
            _frozen_program_records() if program_records is None else program_records,
        )

    @property
    def tls_plan_id(self) -> str:
        return self.selected_program_id

    @property
    def payload(self) -> dict[str, object]:
        return {
            "clock_formula": "cycle_position_ms=(time_ms-offset_ms) mod 60000",
            "program_records": [row.payload() for row in self.program_records],
            "selected_program_id": self.selected_program_id,
            "tls_ids": list(FROZEN_TLS_IDS),
            "tls_plan_schema_version": TLS_PLAN_SCHEMA_VERSION,
        }

    @property
    def canonical_plan_bytes(self) -> bytes:
        return _canonical_json_bytes(self.payload)

    @property
    def tls_plan_sha256(self) -> str:
        return hashlib.sha256(self.canonical_plan_bytes).hexdigest()

    @property
    def expected_initial_states(self) -> tuple[ExpectedTLSInitialState, ...]:
        return derive_theoretical_tls_states(self, time_ms=0)


def _rebuild_tls_authority(authority: object) -> FrozenTLSPlanAuthority:
    if type(authority) is not FrozenTLSPlanAuthority:
        raise TypeError("tls_plan_authority must be exact FrozenTLSPlanAuthority")
    return FrozenTLSPlanAuthority(authority.selected_program_id, authority.program_records)


COMPILED_TLS_REPORT_SCHEMA_VERSION = "T2-COMPILED-TLS-REPORT-v0.5.2"


def _decimal_seconds_to_ms(value: object, *, name: str) -> int:
    if type(value) is not str or not value:
        raise InitialStateEvidenceError(f"{name} must be an exact decimal str")
    try:
        decimal = Decimal(value)
    except InvalidOperation as error:
        raise InitialStateEvidenceError(f"{name} is not decimal") from error
    milliseconds = decimal * 1000
    if not milliseconds.is_finite() or milliseconds != milliseconds.to_integral():
        raise InitialStateEvidenceError(f"{name} is not exact milliseconds")
    return _exact_int(int(milliseconds), name=name)


@dataclass(frozen=True, slots=True)
class CompiledTLSPlanBinding:
    compiled_network_sha256: str
    mapping_bundle_sha256: str
    frozen_tls_literal_sha256: str
    static_tls_plan_sha256: str
    compiled_tls_report_bytes: bytes
    compiled_tls_report_sha256: str

    def __post_init__(self) -> None:
        for name in (
            "compiled_network_sha256",
            "mapping_bundle_sha256",
            "frozen_tls_literal_sha256",
            "static_tls_plan_sha256",
            "compiled_tls_report_sha256",
        ):
            object.__setattr__(
                self,
                name,
                _sha256(getattr(self, name), name=name),
            )
        if self.frozen_tls_literal_sha256 != frozen_tls_literal_sha256():
            raise ValueError("compiled TLS binding literal digest differs")
        if type(self.compiled_tls_report_bytes) is not bytes:
            raise TypeError("compiled_tls_report_bytes must be exact bytes")
        _parse_canonical_json(
            self.compiled_tls_report_bytes,
            name="compiled TLS report",
        )
        if hashlib.sha256(
            self.compiled_tls_report_bytes
        ).hexdigest() != self.compiled_tls_report_sha256:
            raise ValueError("compiled TLS report digest differs")


def _compiled_tls_report_payload(
    prelaunch: ValidatedPrelaunchAuthority,
    plan: FrozenTLSPlanAuthority,
) -> dict[str, object]:
    prelaunch_value = _rebuild_prelaunch(prelaunch)
    plan_value = _rebuild_tls_authority(plan)
    network_xml = prelaunch_value.mapping_bundle._compiled_network_xml
    try:
        root = ElementTree.fromstring(network_xml)
    except ElementTree.ParseError as error:
        raise InitialStateEvidenceError(
            "compiled network cannot bind TLS literals"
        ) from error
    by_key: dict[tuple[str, str], object] = {}
    for logic in root.findall("tlLogic"):
        tls_id = logic.attrib.get("id")
        program_id = logic.attrib.get("programID")
        key = (tls_id, program_id)
        if key in by_key:
            raise InitialStateEvidenceError("compiled TLS program is duplicated")
        by_key[key] = logic
    expected_keys = {
        (tls_id, program_id)
        for tls_id in FROZEN_TLS_IDS
        for program_id in FROZEN_PROGRAM_IDS
    }
    if set(by_key) != expected_keys:
        raise InitialStateEvidenceError(
            "compiled network TLS ID/program universe differs"
        )
    report_rows: list[dict[str, object]] = []
    frozen_by_key = {
        (row.tls_id, row.program_id): row
        for row in plan_value.program_records
    }
    for tls_id in FROZEN_TLS_IDS:
        for program_id in FROZEN_PROGRAM_IDS:
            logic = by_key[(tls_id, program_id)]
            if logic.attrib.get("type") != "static":
                raise InitialStateEvidenceError(
                    "compiled TLS program must be static"
                )
            offset_ms = _decimal_seconds_to_ms(
                logic.attrib.get("offset"),
                name="compiled TLS offset",
            )
            phases = []
            for index, phase in enumerate(logic.findall("phase")):
                phases.append(
                    {
                        "duration_ms": _decimal_seconds_to_ms(
                            phase.attrib.get("duration"),
                            name="compiled TLS phase duration",
                        ),
                        "phase_index": index,
                        "phase_name": phase.attrib.get("name"),
                        "red_yellow_green_state": phase.attrib.get("state"),
                    }
                )
            frozen = frozen_by_key[(tls_id, program_id)]
            compiled = {
                "offset_ms": offset_ms,
                "phases": phases,
                "program_id": program_id,
                "tls_id": tls_id,
            }
            if compiled != frozen.payload():
                raise InitialStateEvidenceError(
                    "compiled TLS logic differs from frozen literal plan"
                )
            report_rows.append(compiled)
    return {
        "compiled_network_sha256": (
            prelaunch_value.mapping_bundle.compiled_network_sha256
        ),
        "compiled_tls_program_records": report_rows,
        "compiled_tls_report_schema_version": (
            COMPILED_TLS_REPORT_SCHEMA_VERSION
        ),
        "frozen_tls_literal_sha256": frozen_tls_literal_sha256(),
        "mapping_bundle_sha256": (
            prelaunch_value.mapping_bundle.mapping_bundle_sha256
        ),
        "static_tls_plan_sha256": plan_value.tls_plan_sha256,
    }


def build_compiled_tls_plan_binding(
    prelaunch_authority: ValidatedPrelaunchAuthority,
    tls_plan_authority: FrozenTLSPlanAuthority,
) -> CompiledTLSPlanBinding:
    payload = _compiled_tls_report_payload(
        prelaunch_authority,
        tls_plan_authority,
    )
    raw = _canonical_json_bytes(payload)
    return CompiledTLSPlanBinding(
        payload["compiled_network_sha256"],
        payload["mapping_bundle_sha256"],
        payload["frozen_tls_literal_sha256"],
        payload["static_tls_plan_sha256"],
        raw,
        hashlib.sha256(raw).hexdigest(),
    )


def _verify_compiled_tls_binding(
    value: object,
    *,
    prelaunch: ValidatedPrelaunchAuthority,
    plan: FrozenTLSPlanAuthority,
) -> CompiledTLSPlanBinding:
    if type(value) is not CompiledTLSPlanBinding:
        raise TypeError("compiled_tls_binding has the wrong exact type")
    expected = build_compiled_tls_plan_binding(prelaunch, plan)
    if value != expected:
        raise InitialStateEvidenceError(
            "compiled TLS report binding differs from concrete network"
        )
    return expected


def derive_theoretical_tls_states(
    authority: FrozenTLSPlanAuthority,
    *,
    time_ms: int,
) -> tuple[ExpectedTLSInitialState, ...]:
    """Apply SUMO's frozen static-program clock formula without server claims."""

    plan = _rebuild_tls_authority(authority)
    now = _exact_int(time_ms, name="time_ms")
    records = {
        row.tls_id: row
        for row in plan.program_records
        if row.program_id == plan.selected_program_id
    }
    result: list[ExpectedTLSInitialState] = []
    for tls_id in FROZEN_TLS_IDS:
        program = records[tls_id]
        position = (now - program.offset_ms) % TLS_CYCLE_MS
        cumulative = 0
        selected_phase: TLSPhaseRecord | None = None
        phase_end = 0
        for phase in program.phases:
            phase_end = cumulative + phase.duration_ms
            if cumulative <= position < phase_end:
                selected_phase = phase
                break
            cumulative = phase_end
        if selected_phase is None:
            raise AssertionError("frozen phase durations do not cover the cycle")
        next_switch = now + (phase_end - position)
        result.append(
            ExpectedTLSInitialState(
                tls_id,
                program.program_id,
                selected_phase.phase_index,
                selected_phase.red_yellow_green_state,
                next_switch,
            )
        )
    return tuple(result)


@dataclass(frozen=True, slots=True)
class ObservedTLSSetupState:
    tls_id: str
    observed_program_id: str
    observed_phase_index: int
    observed_red_yellow_green_state: str
    observed_next_switch_ms: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "tls_id", _identifier(self.tls_id, name="tls_id"))
        object.__setattr__(
            self,
            "observed_program_id",
            _identifier(self.observed_program_id, name="observed_program_id"),
        )
        object.__setattr__(
            self,
            "observed_phase_index",
            _exact_int(self.observed_phase_index, name="observed_phase_index"),
        )
        object.__setattr__(
            self,
            "observed_red_yellow_green_state",
            _exact_str(
                self.observed_red_yellow_green_state,
                name="observed_red_yellow_green_state",
            ),
        )
        object.__setattr__(
            self,
            "observed_next_switch_ms",
            _exact_int(
                self.observed_next_switch_ms,
                name="observed_next_switch_ms",
                minimum=1,
            ),
        )

    @classmethod
    def from_theoretical(cls, row: ExpectedTLSInitialState) -> ObservedTLSSetupState:
        if type(row) is not ExpectedTLSInitialState:
            raise TypeError("row must be exact ExpectedTLSInitialState")
        return cls(
            row.tls_id,
            row.program_id,
            row.phase_index,
            row.red_yellow_green_state,
            row.next_switch_ms,
        )

    def payload(self) -> dict[str, object]:
        return {
            "observed_next_switch_ms": self.observed_next_switch_ms,
            "observed_phase_index": self.observed_phase_index,
            "observed_program_id": self.observed_program_id,
            "observed_red_yellow_green_state": self.observed_red_yellow_green_state,
            "tls_id": self.tls_id,
        }


def _validate_observed_states(
    value: object,
    *,
    authority: FrozenTLSPlanAuthority,
) -> tuple[ObservedTLSSetupState, ...]:
    if type(value) is not tuple:
        raise TypeError("observed TLS states must be an exact tuple")
    if any(type(row) is not ObservedTLSSetupState for row in value):
        raise TypeError("observed TLS states must contain exact records")
    rows = tuple(
        ObservedTLSSetupState(
            row.tls_id,
            row.observed_program_id,
            row.observed_phase_index,
            row.observed_red_yellow_green_state,
            row.observed_next_switch_ms,
        )
        for row in value
    )
    if tuple(row.tls_id for row in rows) != FROZEN_TLS_IDS:
        raise InitialStateEvidenceError("observed TLS states must cover four IDs in order")
    theoretical = derive_theoretical_tls_states(authority, time_ms=0)
    expected_payload = [
        ObservedTLSSetupState.from_theoretical(row).payload()
        for row in theoretical
    ]
    if [row.payload() for row in rows] != expected_payload:
        raise InitialStateEvidenceError(
            "observed setup states differ from the frozen theoretical clock states"
        )
    if authority.selected_program_id == "OFFSET_STAGGERED":
        if all(row.observed_phase_index == 0 for row in rows):
            raise InitialStateEvidenceError(
                "OFFSET_STAGGERED cannot have all four TLS controllers in phase 0"
            )
        if len({(row.observed_phase_index, row.observed_next_switch_ms) for row in rows}) < 3:
            raise InitialStateEvidenceError(
                "OFFSET_STAGGERED observed setup lacks staggered phase/nextSwitch diversity"
            )
    return rows


@dataclass(frozen=True, slots=True)
class GetterSpec:
    operation_id: str
    method: str
    argument_items: tuple[tuple[str, str], ...]
    port_method: str
    kind: TraciCallKind = TraciCallKind.GETTER

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "operation_id",
            _identifier(self.operation_id, name="operation_id"),
        )
        object.__setattr__(self, "method", _exact_str(self.method, name="method"))
        object.__setattr__(self, "port_method", _identifier(self.port_method, name="port_method"))
        _exact_enum(self.kind, TraciCallKind, name="kind")
        if type(self.argument_items) is not tuple:
            raise TypeError("argument_items must be an exact tuple")
        rebuilt: list[tuple[str, str]] = []
        for item in self.argument_items:
            if type(item) is not tuple or len(item) != 2:
                raise TypeError("each argument item must be an exact pair tuple")
            key = _identifier(item[0], name="argument key")
            value = _identifier(item[1], name="argument value")
            rebuilt.append((key, value))
        if len({key for key, _ in rebuilt}) != len(rebuilt):
            raise ValueError("argument_items contains duplicate keys")
        object.__setattr__(self, "argument_items", tuple(rebuilt))

    def resolved_arguments(self) -> dict[str, object]:
        return {key: value for key, value in self.argument_items}

    def payload(self) -> dict[str, object]:
        return {
            "argument_items": [list(item) for item in self.argument_items],
            "kind": self.kind.value,
            "method": self.method,
            "operation_id": self.operation_id,
            "port_method": self.port_method,
        }

def _make_getter_specs() -> tuple[GetterSpec, ...]:
    rows = [
        GetterSpec(
            "T2V05_CAPTURE_START_TIME",
            "traci.simulation.getTime",
            (),
            "get_time",
        ),
        GetterSpec(
            "T2V05_CAPTURE_DEPARTED_IDS",
            "traci.simulation.getDepartedIDList",
            (),
            "get_departed_vehicle_ids",
        ),
        GetterSpec(
            "T2V05_CAPTURE_ACTIVE_VEHICLE_IDS",
            "traci.vehicle.getIDList",
            (),
            "get_vehicle_ids",
        ),
    ]
    methods = (
        ("PROGRAM", "traci.trafficlight.getProgram", "get_tls_program"),
        ("PHASE", "traci.trafficlight.getPhase", "get_tls_phase"),
        ("STATE", "traci.trafficlight.getRedYellowGreenState", "get_tls_state"),
        ("NEXT_SWITCH", "traci.trafficlight.getNextSwitch", "get_tls_next_switch"),
    )
    for tls_id in FROZEN_TLS_IDS:
        for suffix, method, port_method in methods:
            rows.append(
                GetterSpec(
                    f"T2V05_CAPTURE_TLS_{tls_id}_{suffix}",
                    method,
                    (("tls_id", tls_id),),
                    port_method,
                )
            )
    rows.append(
        GetterSpec(
            "T2V05_CAPTURE_END_TIME",
            "traci.simulation.getTime",
            (),
            "get_time",
        )
    )
    result = tuple(rows)
    if len(result) != INITIAL_STATE_GETTER_CALL_COUNT:
        raise AssertionError("capture getter count drifted")
    return result


def _make_tls_setup_specs(selected_program_id: str) -> tuple[GetterSpec, ...]:
    program_id = _identifier(selected_program_id, name="selected_program_id")
    rows: list[GetterSpec] = []
    for tls_id in FROZEN_TLS_IDS:
        rows.append(
            GetterSpec(
                f"T2V05_TLS_SETUP_{tls_id}_SET_PROGRAM",
                "traci.trafficlight.setProgram",
                (("tls_id", tls_id), ("program_id", program_id)),
                "set_tls_program",
                TraciCallKind.SETTER,
            )
        )
    methods = (
        ("PROGRAM", "traci.trafficlight.getProgram", "get_tls_program"),
        ("PHASE", "traci.trafficlight.getPhase", "get_tls_phase"),
        ("STATE", "traci.trafficlight.getRedYellowGreenState", "get_tls_state"),
        ("NEXT_SWITCH", "traci.trafficlight.getNextSwitch", "get_tls_next_switch"),
    )
    for tls_id in FROZEN_TLS_IDS:
        for suffix, method, port_method in methods:
            rows.append(
                GetterSpec(
                    f"T2V05_TLS_SETUP_{tls_id}_{suffix}",
                    method,
                    (("tls_id", tls_id),),
                    port_method,
                )
            )
    result = tuple(rows)
    if len(result) != TLS_SETUP_TRACE_CALL_COUNT:
        raise AssertionError("TLS setup transaction call count drifted")
    return result


GETTER_SPECS = _make_getter_specs()
_GETTER_SPECS_SHA256 = _canonical_digest([row.payload() for row in GETTER_SPECS])


def tls_setup_trace_specs(selected_program_id: str) -> tuple[GetterSpec, ...]:
    return _make_tls_setup_specs(selected_program_id)


def _validated_getter_specs() -> tuple[GetterSpec, ...]:
    rebuilt = _make_getter_specs()
    if type(GETTER_SPECS) is not tuple:
        raise InitialStateEvidenceError("GETTER_SPECS has been mutated")
    if any(type(row) is not GetterSpec for row in GETTER_SPECS):
        raise InitialStateEvidenceError("GETTER_SPECS contains a mutable/foreign value")
    current_digest = _canonical_digest([row.payload() for row in GETTER_SPECS])
    rebuilt_digest = _canonical_digest([row.payload() for row in rebuilt])
    if current_digest != _GETTER_SPECS_SHA256 or rebuilt_digest != _GETTER_SPECS_SHA256:
        raise InitialStateEvidenceError("GETTER_SPECS immutable specification drifted")
    return rebuilt


class InitialStatePort(Protocol):
    def set_tls_program(self, tls_id: str, program_id: str) -> None: ...

    def get_time(self) -> float: ...

    def get_departed_vehicle_ids(self) -> tuple[str, ...]: ...

    def get_vehicle_ids(self) -> tuple[str, ...]: ...

    def get_tls_program(self, tls_id: str) -> str: ...

    def get_tls_phase(self, tls_id: str) -> int: ...

    def get_tls_state(self, tls_id: str) -> str: ...

    def get_tls_next_switch(self, tls_id: str) -> float: ...


class _RetainingTraceSink:
    def __init__(self, downstream: DurableTraceSink) -> None:
        if not callable(getattr(downstream, "append_and_flush", None)):
            raise TypeError("trace_sink must provide append_and_flush")
        self._downstream = downstream
        self.records: list[ExecutionTraceRecord] = []

    def append_and_flush(self, record: ExecutionTraceRecord) -> TraceFlushAck:
        ack = self._downstream.append_and_flush(record)
        if (
            type(ack) is TraceFlushAck
            and ack.acknowledged
            and ack.trace_sequence == record.trace_sequence
            and ack.record_sha256 == record.record_sha256
        ):
            self.records.append(record)
        return ack


def _trace_payload(value: str, *, name: str) -> dict[str, object]:
    try:
        if type(value) is not str:
            raise InitialStateEvidenceError(f"{name} payload must be exact str")
        if len(value.encode("utf-8", errors="strict")) > MAX_INITIAL_STATE_TRACE_LINE_BYTES:
            raise InitialStateEvidenceError(f"{name} payload exceeds its byte cap")
        payload = json.loads(
            value,
            object_pairs_hook=_pairs_no_duplicates,
            parse_constant=_reject_constant,
            parse_int=_parse_bounded_json_int,
        )
        if type(payload) is not dict:
            raise InitialStateEvidenceError(f"{name} payload must be an object")
        _assert_nfc_tree(payload, name=name)
        return payload
    except InitialStateEvidenceError:
        raise
    except (
        json.JSONDecodeError,
        MemoryError,
        OverflowError,
        RecursionError,
        TypeError,
        UnicodeError,
        ValueError,
    ) as error:
        raise InitialStateEvidenceError(
            f"{name} payload is not bounded JSON"
        ) from error

def _parse_trace_artifact(
    raw: object,
    *,
    genesis_sha256: str,
    specs: tuple[GetterSpec, ...],
    name: str,
) -> tuple[tuple[ExecutionTraceRecord, ...], tuple[object, ...]]:
    genesis = _sha256(genesis_sha256, name="trace genesis")
    trace_raw = _bounded_raw(
        raw,
        name=name,
        maximum=MAX_INITIAL_STATE_RAW_BYTES,
    )
    if (
        trace_raw.startswith(b"\xef\xbb\xbf")
        or b"\r" in trace_raw
        or not trace_raw.endswith(b"\n")
    ):
        raise InitialStateEvidenceError(f"{name} must be BOM-free canonical LF JSONL")
    expected_line_count = len(specs) * 2
    if trace_raw.count(b"\n") != expected_line_count:
        raise InitialStateEvidenceError(f"{name} record count differs")
    try:
        lines = trace_raw.splitlines(keepends=True)
    except (MemoryError, OverflowError, RecursionError) as error:
        raise InitialStateEvidenceError(
            f"{name} could not be split within resource limits"
        ) from error
    if len(lines) != expected_line_count:
        raise InitialStateEvidenceError(f"{name} record count differs")
    previous = genesis
    records: list[ExecutionTraceRecord] = []
    raw_returns: list[object] = []
    intent_hash = ""
    for sequence, line in enumerate(lines):
        try:
            if len(line) > MAX_INITIAL_STATE_TRACE_LINE_BYTES:
                raise InitialStateEvidenceError(
                    f"{name} JSONL line exceeds its byte cap"
                )
            decoded = json.loads(
                line.decode("ascii", errors="strict"),
                object_pairs_hook=_pairs_no_duplicates,
                parse_constant=_reject_constant,
                parse_int=_parse_bounded_json_int,
            )
            _assert_nfc_tree(decoded, name=f"{name} record")
        except InitialStateEvidenceError:
            raise
        except (
            json.JSONDecodeError,
            MemoryError,
            OverflowError,
            RecursionError,
            TypeError,
            UnicodeError,
            ValueError,
        ) as error:
            raise InitialStateEvidenceError(
                f"{name} has an invalid bounded JSONL line"
            ) from error
        row = _exact_keys(
            decoded,
            frozenset(
                {
                    "canonical_payload_json",
                    "execution_trace_schema",
                    "normalized_time_ms",
                    "previous_record_sha256",
                    "record_sha256",
                    "record_type",
                    "template_operation_id",
                    "trace_sequence",
                }
            ),
            name=f"{name} record",
        )
        expected_spec = specs[sequence // 2]
        try:
            record = ExecutionTraceRecord(
                trace_sequence=row["trace_sequence"],
                previous_record_sha256=row["previous_record_sha256"],
                record_type=TraceRecordType(row["record_type"]),
                normalized_time_ms=row["normalized_time_ms"],
                template_operation_id=row["template_operation_id"],
                canonical_payload_json=row["canonical_payload_json"],
            )
        except (
            MemoryError,
            OverflowError,
            RecursionError,
            TypeError,
            UnicodeError,
            ValueError,
        ) as error:
            raise InitialStateEvidenceError(
                f"{name} record type/value is invalid"
            ) from error
        expected_type = (
            TraceRecordType.CALL_INTENT
            if sequence % 2 == 0
            else TraceRecordType.CALL_RECEIPT
        )
        if (
            record.trace_sequence != sequence
            or record.previous_record_sha256 != previous
            or record.record_type is not expected_type
            or record.normalized_time_ms != 0
            or record.template_operation_id != expected_spec.operation_id
            or row["record_sha256"] != record.record_sha256
            or record.canonical_line_bytes != line
        ):
            raise InitialStateEvidenceError(f"{name} hash chain/order/canonical line differs")
        payload = _trace_payload(record.canonical_payload_json, name=name)
        if expected_type is TraceRecordType.CALL_INTENT:
            expected_intent = {
                "canonical_resolved_arguments": expected_spec.resolved_arguments(),
                "fully_resolved_method": expected_spec.method,
                "kind": expected_spec.kind.value,
            }
            if payload != expected_intent:
                raise InitialStateEvidenceError(f"{name} immutable call target/arguments differ")
            intent_hash = record.record_sha256
        else:
            _exact_keys(
                payload,
                frozenset(
                    {
                        "call_status",
                        "exception_message",
                        "exception_type",
                        "linked_intent_record_sha256",
                        "raw_return",
                    }
                ),
                name=f"{name} receipt payload",
            )
            if (
                payload["call_status"] != "SUCCEEDED"
                or payload["exception_message"] is not None
                or payload["exception_type"] is not None
                or payload["linked_intent_record_sha256"] != intent_hash
            ):
                raise InitialStateEvidenceError(f"{name} contains a raised/incomplete receipt")
            raw_returns.append(payload["raw_return"])
        records.append(record)
        previous = record.record_sha256
    return tuple(records), tuple(raw_returns)


def _prelaunch_payload(authority: ValidatedPrelaunchAuthority) -> dict[str, object]:
    payload = {
        "baseline_artifact_sha256": authority.baseline_artifact_receipt.sha256,
        "baseline_state_sha256": authority.mapping_bundle.baseline_state_sha256,
        "compiled_network_sha256": authority.mapping_bundle.compiled_network_sha256,
        "contract_sha256": authority.contract_sha256,
        "mapping_bundle_sha256": authority.mapping_bundle.mapping_bundle_sha256,
        "prelaunch_traci_trace_artifact_sha256": authority.trace_artifact_receipt.sha256,
        "prelaunch_traci_trace_head_sha256": authority.trace_head_sha256,
        "prelaunch_traci_trace_record_count": authority.trace_record_count,
        "runtime_option_artifact_sha256": authority.runtime_option_artifact_receipt.sha256,
        "runtime_option_lock_sha256": authority.runtime_option_evidence.option_lock_sha256,
        "runtime_option_readback_sha256": authority.runtime_option_evidence.readback_sha256,
    }
    return {**payload, "prelaunch_authority_sha256": _canonical_digest(payload)}


def _rebuild_prelaunch(authority: object) -> ValidatedPrelaunchAuthority:
    if type(authority) is not ValidatedPrelaunchAuthority:
        raise TypeError("prelaunch_authority must be exact ValidatedPrelaunchAuthority")
    return ValidatedPrelaunchAuthority(
        authority.contract_sha256,
        authority.runtime_option_evidence,
        authority.mapping_bundle,
        authority.runtime_option_artifact,
        authority.runtime_option_artifact_receipt,
        authority.baseline_artifact,
        authority.baseline_artifact_receipt,
        authority.trace_record_count,
        authority.trace_head_sha256,
        authority.trace_artifact,
        authority.trace_artifact_receipt,
    )


def tls_setup_trace_genesis_sha256(
    authority: FrozenTLSPlanAuthority,
    *,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
) -> str:
    plan = _rebuild_tls_authority(authority)
    payload = {
        "arm_id": _identifier(arm_id, name="arm_id"),
        "run_id": _identifier(run_id, name="run_id"),
        "scenario_pair_id": _identifier(scenario_pair_id, name="scenario_pair_id"),
        "selected_program_id": plan.selected_program_id,
        "static_tls_plan_sha256": plan.tls_plan_sha256,
        "tls_setup_genesis_schema_version": TLS_SETUP_GENESIS_SCHEMA_VERSION,
    }
    return _canonical_digest(payload)


def pre_first_step_capture_trace_genesis_sha256(
    prelaunch_authority: ValidatedPrelaunchAuthority,
    tls_plan_authority: FrozenTLSPlanAuthority,
    *,
    tls_setup_evidence_sha256: str,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
) -> str:
    prelaunch = _rebuild_prelaunch(prelaunch_authority)
    plan = _rebuild_tls_authority(tls_plan_authority)
    payload = {
        "arm_id": _identifier(arm_id, name="arm_id"),
        "capture_genesis_schema_version": CAPTURE_GENESIS_SCHEMA_VERSION,
        "prelaunch_trace_head_sha256": prelaunch.trace_head_sha256,
        "prelaunch_trace_record_count": prelaunch.trace_record_count,
        "run_id": _identifier(run_id, name="run_id"),
        "scenario_pair_id": _identifier(scenario_pair_id, name="scenario_pair_id"),
        "static_tls_plan_sha256": plan.tls_plan_sha256,
        "tls_setup_evidence_sha256": _sha256(
            tls_setup_evidence_sha256,
            name="tls_setup_evidence_sha256",
        ),
    }
    return _canonical_digest(payload)

def _milliseconds_from_seconds(value: object, *, name: str, allow_zero: bool) -> int:
    if type(value) is not float:
        raise TypeError(f"{name} must be an exact float")
    _float_hex(value, name=name)
    milliseconds = exact_milliseconds_from_seconds(value)
    if not allow_zero and milliseconds == 0:
        raise ValueError(f"{name} must be positive")
    return milliseconds


def _states_from_setup_trace_returns(
    raw_returns: tuple[object, ...],
    *,
    authority: FrozenTLSPlanAuthority,
) -> tuple[ObservedTLSSetupState, ...]:
    if len(raw_returns) != TLS_SETUP_TRACE_CALL_COUNT:
        raise InitialStateEvidenceError("TLS setup raw-return count differs")
    if any(value is not None for value in raw_returns[: len(FROZEN_TLS_IDS)]):
        raise InitialStateEvidenceError("setProgram setup receipts must return JSON null")
    observed: list[ObservedTLSSetupState] = []
    index = len(FROZEN_TLS_IDS)
    for tls_id in FROZEN_TLS_IDS:
        program = raw_returns[index]
        phase = raw_returns[index + 1]
        state = raw_returns[index + 2]
        next_switch = raw_returns[index + 3]
        index += 4
        if type(program) is not str or type(state) is not str:
            raise InitialStateEvidenceError("TLS setup program/state returns must be exact strings")
        if type(phase) is not int:
            raise InitialStateEvidenceError("TLS setup phase return must be an exact int")
        try:
            next_switch_ms = _milliseconds_from_seconds(
                next_switch,
                name="TLS setup nextSwitch",
                allow_zero=False,
            )
            row = ObservedTLSSetupState(
                tls_id,
                program,
                phase,
                state,
                next_switch_ms,
            )
        except (TypeError, ValueError) as error:
            raise InitialStateEvidenceError(
            "TLS setup raw readback type/value is invalid"
        ) from error
        observed.append(row)
    return _validate_observed_states(tuple(observed), authority=authority)


def _tls_plan_identity_payload(authority: FrozenTLSPlanAuthority) -> dict[str, object]:
    return {
        "complete_program_record_count": len(authority.program_records),
        "selected_program_id": authority.selected_program_id,
        "static_tls_plan_canonical_json_bytes": list(authority.canonical_plan_bytes),
        "static_tls_plan_payload": authority.payload,
        "static_tls_plan_sha256": authority.tls_plan_sha256,
    }


def _setup_gate_payload(status: TLSSetupGateStatus) -> dict[str, object]:
    _exact_enum(status, TLSSetupGateStatus, name="gate_status")
    return {
        "gate_id": T2_TLS_SERVER_GATE_ID,
        "offset_semantics_authority": "https://sumo.dlr.de/docs/Simulation/Traffic_Lights.html",
        "research_execution_authorized": False,
        "server_gate_satisfied": False,
        "server_gate_status": status.value,
        "server_validation_scope": "SUMO_SERVER_ONLY",
    }


def _nested_hashes(payload: dict[str, object], keys: tuple[str, ...]) -> dict[str, str]:
    return {key: _canonical_digest(payload[key]) for key in keys}


def _setup_evidence_payload(
    *,
    authority: FrozenTLSPlanAuthority,
    observed_states: tuple[ObservedTLSSetupState, ...],
    trace_bytes: bytes,
    trace_receipt: DurableArtifactReceipt,
    trace_genesis: str,
    trace_head: str,
    gate_status: TLSSetupGateStatus,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
) -> dict[str, object]:
    theoretical = derive_theoretical_tls_states(authority, time_ms=0)
    payload: dict[str, object] = {
        "evidence_role": "DURABLE_TLS_SETUP_AND_READBACK_OBSERVATION",
        "gate_status": _setup_gate_payload(gate_status),
        "observed_setup_states": [row.payload() for row in observed_states],
        "run_identity": {
            "arm_id": arm_id,
            "run_id": run_id,
            "scenario_pair_id": scenario_pair_id,
        },
        "theoretical_clock_states": [row.payload() for row in theoretical],
        "tls_plan_authority": _tls_plan_identity_payload(authority),
        "tls_setup_evidence_schema_version": TLS_SETUP_EVIDENCE_SCHEMA_VERSION,
        "tls_setup_trace": {
            "artifact_name": TLS_SETUP_TRACE_ARTIFACT_NAME,
            "artifact_sha256": hashlib.sha256(trace_bytes).hexdigest(),
            "genesis_sha256": trace_genesis,
            "head_sha256": trace_head,
            "record_count": TLS_SETUP_TRACE_RECORD_COUNT,
            "receipt": trace_receipt.payload(),
        },
    }
    payload["subrecord_sha256"] = _nested_hashes(
        payload,
        (
            "gate_status",
            "observed_setup_states",
            "run_identity",
            "theoretical_clock_states",
            "tls_plan_authority",
            "tls_setup_trace",
        ),
    )
    payload["tls_setup_evidence_sha256"] = _canonical_digest(payload)
    return payload


@dataclass(frozen=True, slots=True)
class TLSSetupReadbackEvidence:
    artifact_bytes: bytes
    setup_trace_bytes: bytes
    setup_trace_receipt: DurableArtifactReceipt
    durable_receipt: DurableArtifactReceipt
    tls_plan_authority: FrozenTLSPlanAuthority
    observed_setup_states: tuple[ObservedTLSSetupState, ...]
    gate_status: TLSSetupGateStatus
    run_id: str
    scenario_pair_id: str
    arm_id: str
    setup_trace_head_sha256: str
    setup_trace_genesis_sha256: str
    prelaunch_authority: ValidatedPrelaunchAuthority | None = None
    compiled_tls_binding: CompiledTLSPlanBinding | None = None
    server_identity: ServerExecutionIdentity | None = None
    port_binding_sha256: str | None = None
    artifact_ledger: CausalArtifactLedger | None = field(
        default=None,
        repr=False,
        compare=False,
    )
    development_sequence_executed: bool = False
    _validation_seal: InitVar[object] = None

    def __post_init__(self, _validation_seal: object) -> None:
        if _validation_seal is not _VALIDATION_SEAL:
            raise TypeError(
                "TLSSetupReadbackEvidence must come from full byte verification"
            )
        if type(self.artifact_bytes) is not bytes or type(self.setup_trace_bytes) is not bytes:
            raise TypeError("setup evidence and trace artifacts must be exact bytes")
        if type(self.setup_trace_receipt) is not DurableArtifactReceipt:
            raise TypeError("setup_trace_receipt has the wrong exact type")
        if type(self.durable_receipt) is not DurableArtifactReceipt:
            raise TypeError("durable_receipt has the wrong exact type")
        _rebuild_tls_authority(self.tls_plan_authority)
        _validate_observed_states(self.observed_setup_states, authority=self.tls_plan_authority)
        _exact_enum(self.gate_status, TLSSetupGateStatus, name="gate_status")
        object.__setattr__(self, "run_id", _identifier(self.run_id, name="run_id"))
        object.__setattr__(
            self,
            "scenario_pair_id",
            _identifier(self.scenario_pair_id, name="scenario_pair_id"),
        )
        object.__setattr__(self, "arm_id", _identifier(self.arm_id, name="arm_id"))
        object.__setattr__(
            self,
            "setup_trace_head_sha256",
            _sha256(self.setup_trace_head_sha256, name="setup_trace_head_sha256"),
        )
        object.__setattr__(
            self,
            "setup_trace_genesis_sha256",
            _sha256(
                self.setup_trace_genesis_sha256,
                name="setup_trace_genesis_sha256",
            ),
        )
        _exact_bool(self.development_sequence_executed, name="development_sequence_executed")
        if self.development_sequence_executed:
            if type(self.prelaunch_authority) is not ValidatedPrelaunchAuthority:
                raise TypeError("secure setup lacks exact prelaunch authority")
            if type(self.compiled_tls_binding) is not CompiledTLSPlanBinding:
                raise TypeError("secure setup lacks compiled TLS binding")
            if type(self.server_identity) is not ServerExecutionIdentity:
                raise TypeError("secure setup lacks server identity")
            if type(self.artifact_ledger) is not CausalArtifactLedger:
                raise TypeError("secure setup lacks causal artifact ledger")
            object.__setattr__(
                self,
                "port_binding_sha256",
                _sha256(self.port_binding_sha256, name="port_binding_sha256"),
            )

    @property
    def evidence_role(self) -> str:
        return DEVELOPMENT_EVIDENCE_ROLE

    @property
    def artifact_ledger_raw_bytes(self) -> bytes:
        if type(self.artifact_ledger) is not CausalArtifactLedger:
            raise InitialStateEvidenceError("development ledger is absent")
        raw = self.artifact_ledger.raw_bytes
        reverify_append_only_ledger_bytes(raw)
        return raw

    @property
    def setup_trace_receipt_raw_bytes(self) -> bytes:
        return durable_artifact_receipt_raw_bytes(self.setup_trace_receipt)

    @property
    def durable_receipt_raw_bytes(self) -> bytes:
        return durable_artifact_receipt_raw_bytes(self.durable_receipt)
    @property
    def tls_setup_evidence_sha256(self) -> str:
        return hashlib.sha256(self.artifact_bytes).hexdigest()

    @property
    def server_gate_satisfied(self) -> bool:
        return False

    @property
    def research_execution_authorized(self) -> bool:
        return False


def verify_tls_setup_readback_evidence_bytes(
    raw: bytes,
    *,
    setup_trace_bytes: bytes,
    setup_trace_receipt: DurableArtifactReceipt,
    durable_receipt: DurableArtifactReceipt,
    tls_plan_authority: FrozenTLSPlanAuthority,
    expected_run_id: str,
    expected_scenario_pair_id: str,
    expected_arm_id: str,
    expected_gate_status: TLSSetupGateStatus,
) -> TLSSetupReadbackEvidence:
    """Reject object-only/offline setup evidence at the public boundary."""

    raise InitialStateEvidenceError(
        "offline TLS setup evidence is non-authoritative; use raw development "
        "evidence or a future real-server receipt verifier"
    )


def build_tls_setup_readback_evidence(
    *,
    setup_trace_bytes: bytes,
    setup_trace_receipt: DurableArtifactReceipt,
    artifact_writer: CausalArtifactWriter,
    tls_plan_authority: FrozenTLSPlanAuthority,
    gate_status: TLSSetupGateStatus,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
) -> TLSSetupReadbackEvidence:
    """Reject caller-built setup traces; only the fixed sequence may run."""

    raise InitialStateEvidenceError(
        "caller-supplied/offline TLS setup trace cannot become authority"
    )

DEVELOPMENT_SETUP_ORIGIN = DEVELOPMENT_EVIDENCE_ROLE
DEVELOPMENT_SETUP_SCHEMA_VERSION = "T2-DEVELOPMENT-TLS-SETUP-v0.5.3"
DEVELOPMENT_SETUP_TRACE_GENESIS_SCHEMA_VERSION = (
    "T2-DEVELOPMENT-TLS-SETUP-GENESIS-v0.5.3"
)
INITIAL_STATE_LEDGER_GENESIS_SCHEMA_VERSION = (
    "T2-INITIAL-STATE-LEDGER-GENESIS-v0.5.2"
)


def _compiled_binding_payload(
    binding: CompiledTLSPlanBinding,
) -> dict[str, object]:
    return {
        "compiled_network_sha256": binding.compiled_network_sha256,
        "compiled_tls_report_canonical_json_bytes": list(
            binding.compiled_tls_report_bytes
        ),
        "compiled_tls_report_sha256": binding.compiled_tls_report_sha256,
        "frozen_tls_literal_sha256": binding.frozen_tls_literal_sha256,
        "mapping_bundle_sha256": binding.mapping_bundle_sha256,
        "static_tls_plan_sha256": binding.static_tls_plan_sha256,
    }


def initial_state_ledger_genesis_sha256(
    prelaunch_authority: ValidatedPrelaunchAuthority,
    tls_plan_authority: FrozenTLSPlanAuthority,
    compiled_tls_binding: CompiledTLSPlanBinding,
    server_identity: ServerExecutionIdentity,
    *,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
    port_binding_sha256: str,
) -> str:
    prelaunch = _rebuild_prelaunch(prelaunch_authority)
    plan = _rebuild_tls_authority(tls_plan_authority)
    binding = _verify_compiled_tls_binding(
        compiled_tls_binding,
        prelaunch=prelaunch,
        plan=plan,
    )
    if type(server_identity) is not ServerExecutionIdentity:
        raise TypeError("server_identity must be exact ServerExecutionIdentity")
    payload = {
        "arm_id": _identifier(arm_id, name="arm_id"),
        "compiled_tls_binding": _compiled_binding_payload(binding),
        "initial_state_ledger_genesis_schema_version": (
            INITIAL_STATE_LEDGER_GENESIS_SCHEMA_VERSION
        ),
        "port_binding_sha256": _sha256(
            port_binding_sha256,
            name="port_binding_sha256",
        ),
        "prelaunch_authority": _prelaunch_payload(prelaunch),
        "run_id": _identifier(run_id, name="run_id"),
        "scenario_pair_id": _identifier(
            scenario_pair_id,
            name="scenario_pair_id",
        ),
        "server_execution_identity": server_identity.payload(),
        "server_execution_identity_sha256": (
            server_identity.identity_sha256
        ),
        "static_tls_plan_sha256": plan.tls_plan_sha256,
    }
    return _canonical_digest(payload)


def development_tls_setup_trace_genesis_sha256(
    *,
    ledger_genesis_sha256: str,
    server_identity: ServerExecutionIdentity,
    port_binding_sha256: str,
) -> str:
    if type(server_identity) is not ServerExecutionIdentity:
        raise TypeError("server_identity must be exact ServerExecutionIdentity")
    return _canonical_digest(
        {
            "ledger_genesis_sha256": _sha256(
                ledger_genesis_sha256,
                name="ledger_genesis_sha256",
            ),
            "port_binding_sha256": _sha256(
                port_binding_sha256,
                name="port_binding_sha256",
            ),
            "server_execution_identity_sha256": (
                server_identity.identity_sha256
            ),
            "development_setup_trace_genesis_schema_version": (
                DEVELOPMENT_SETUP_TRACE_GENESIS_SCHEMA_VERSION
            ),
        }
    )


def _development_setup_evidence_chain(
    *,
    prelaunch: ValidatedPrelaunchAuthority,
    binding: CompiledTLSPlanBinding,
    identity: ServerExecutionIdentity,
    port_binding_sha256: str,
    ledger: CausalArtifactLedger,
) -> dict[str, object]:
    return {
        "compiled_tls_binding": _compiled_binding_payload(binding),
        "ledger_genesis_sha256": ledger.genesis_sha256,
        "ledger_id": ledger.ledger_id,
        "port_binding_sha256": port_binding_sha256,
        "prelaunch_authority": _prelaunch_payload(prelaunch),
        "server_execution_identity": identity.payload(),
        "server_execution_identity_sha256": identity.identity_sha256,
    }


def _development_setup_payload(
    *,
    authority: FrozenTLSPlanAuthority,
    observed_states: tuple[ObservedTLSSetupState, ...],
    trace_bytes: bytes,
    trace_receipt: DurableArtifactReceipt,
    trace_genesis: str,
    trace_head: str,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
    prelaunch: ValidatedPrelaunchAuthority,
    binding: CompiledTLSPlanBinding,
    identity: ServerExecutionIdentity,
    port_binding_sha256: str,
    ledger: CausalArtifactLedger,
) -> dict[str, object]:
    payload = _setup_evidence_payload(
        authority=authority,
        observed_states=observed_states,
        trace_bytes=trace_bytes,
        trace_receipt=trace_receipt,
        trace_genesis=trace_genesis,
        trace_head=trace_head,
        gate_status=TLSSetupGateStatus.NOT_RUN,
        run_id=run_id,
        scenario_pair_id=scenario_pair_id,
        arm_id=arm_id,
    )
    payload.pop("tls_setup_evidence_sha256")
    payload["development_evidence_chain"] = _development_setup_evidence_chain(
        prelaunch=prelaunch,
        binding=binding,
        identity=identity,
        port_binding_sha256=port_binding_sha256,
        ledger=ledger,
    )
    payload["evidence_role"] = DEVELOPMENT_SETUP_ORIGIN
    payload["tls_setup_evidence_schema_version"] = (
        DEVELOPMENT_SETUP_SCHEMA_VERSION
    )
    payload["subrecord_sha256"] = _nested_hashes(
        payload,
        (
            "development_evidence_chain",
            "gate_status",
            "observed_setup_states",
            "run_identity",
            "theoretical_clock_states",
            "tls_plan_authority",
            "tls_setup_trace",
        ),
    )
    payload["tls_setup_evidence_sha256"] = _canonical_digest(payload)
    return payload


def _require_tls_setup_port(port: object) -> None:
    names = (
        "set_tls_program",
        "get_tls_program",
        "get_tls_phase",
        "get_tls_state",
        "get_tls_next_switch",
    )
    missing = tuple(
        name for name in names
        if not callable(getattr(port, name, None))
    )
    if missing:
        raise TypeError(f"TLS setup port is missing callables: {missing!r}")


def _invoke_setup_spec(
    port: object,
    executor: TraciTransactionExecutor,
    spec: GetterSpec,
) -> object:
    if type(spec) is not GetterSpec:
        raise TypeError("setup spec must be exact GetterSpec")
    target = getattr(port, spec.port_method, None)
    if not callable(target):
        raise TypeError(f"port lacks setup target {spec.port_method!r}")
    positional = tuple(value for _, value in spec.argument_items)
    return executor.invoke(
        kind=spec.kind,
        normalized_time_ms=0,
        template_operation_id=spec.operation_id,
        fully_resolved_method=spec.method,
        resolved_arguments=spec.resolved_arguments(),
        call=lambda: target(*positional),
    ).raw_return


def _validate_setup_return_prefix(
    raw_returns: tuple[object, ...],
    *,
    authority: FrozenTLSPlanAuthority,
) -> None:
    index = len(raw_returns) - 1
    value = raw_returns[-1]
    specs = _make_tls_setup_specs(authority.selected_program_id)
    spec = specs[index]
    if spec.kind is TraciCallKind.SETTER:
        if value is not None:
            raise InitialStateEvidenceError(
                "setProgram must return exact None"
            )
        return
    getter_index = index - len(FROZEN_TLS_IDS)
    tls_index = getter_index // 4
    field_index = getter_index % 4
    expected = derive_theoretical_tls_states(
        authority,
        time_ms=0,
    )[tls_index]
    valid = False
    if field_index == 0:
        valid = type(value) is str and value == expected.program_id
    elif field_index == 1:
        valid = type(value) is int and value == expected.phase_index
    elif field_index == 2:
        valid = (
            type(value) is str
            and value == expected.red_yellow_green_state
        )
    else:
        try:
            valid = (
                _milliseconds_from_seconds(
                    value,
                    name="setup nextSwitch",
                    allow_zero=False,
                )
                == expected.next_switch_ms
            )
        except (TypeError, ValueError):
            valid = False
    if not valid:
        raise InitialStateEvidenceError(
            "live setup getter differs from compiled/frozen TLS authority"
        )


def create_initial_state_artifact_ledger(
    port: object,
    *,
    ledger_id: str,
    prelaunch_authority: ValidatedPrelaunchAuthority,
    tls_plan_authority: FrozenTLSPlanAuthority,
    server_identity: ServerExecutionIdentity,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
) -> CausalArtifactLedger:
    prelaunch = _rebuild_prelaunch(prelaunch_authority)
    plan = _rebuild_tls_authority(tls_plan_authority)
    binding = build_compiled_tls_plan_binding(prelaunch, plan)
    port_binding = _bind_connection_receipt_to_arm(
        port,
        identity=server_identity,
        scenario_pair_id=scenario_pair_id,
        arm_id=arm_id,
        run_id=run_id,
    )
    genesis = initial_state_ledger_genesis_sha256(
        prelaunch,
        plan,
        binding,
        server_identity,
        run_id=run_id,
        scenario_pair_id=scenario_pair_id,
        arm_id=arm_id,
        port_binding_sha256=port_binding,
    )
    return CausalArtifactLedger(
        ledger_id=ledger_id,
        genesis_sha256=genesis,
        server_identity=server_identity,
    )


def execute_tls_setup_readback_v05(
    port: object,
    *,
    trace_sink: DurableTraceSink,
    artifact_writer: CausalArtifactWriter,
    artifact_ledger: CausalArtifactLedger,
    prelaunch_authority: ValidatedPrelaunchAuthority,
    tls_plan_authority: FrozenTLSPlanAuthority,
    server_identity: ServerExecutionIdentity,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
) -> TLSSetupReadbackEvidence:
    """Execute the fixed setter/getter sequence; no caller trace is accepted."""

    _require_tls_setup_port(port)
    run = _identifier(run_id, name="run_id")
    pair = _identifier(scenario_pair_id, name="scenario_pair_id")
    arm = _identifier(arm_id, name="arm_id")
    prelaunch = _rebuild_prelaunch(prelaunch_authority)
    plan = _rebuild_tls_authority(tls_plan_authority)
    binding = build_compiled_tls_plan_binding(prelaunch, plan)
    if type(server_identity) is not ServerExecutionIdentity:
        raise TypeError("server_identity must be exact ServerExecutionIdentity")
    if type(artifact_ledger) is not CausalArtifactLedger:
        raise TypeError("artifact_ledger must be exact CausalArtifactLedger")
    if (
        artifact_ledger.server_identity_sha256
        != server_identity.identity_sha256
    ):
        raise InitialStateEvidenceError(
            "artifact ledger server identity differs"
        )
    port_binding = _bind_connection_receipt_to_arm(
        port,
        identity=server_identity,
        scenario_pair_id=pair,
        arm_id=arm,
        run_id=run,
    )
    ledger_genesis = initial_state_ledger_genesis_sha256(
        prelaunch,
        plan,
        binding,
        server_identity,
        run_id=run,
        scenario_pair_id=pair,
        arm_id=arm,
        port_binding_sha256=port_binding,
    )
    if (
        artifact_ledger.genesis_sha256 != ledger_genesis
        or artifact_ledger.entry_count != 0
    ):
        raise InitialStateEvidenceError(
            "artifact ledger genesis/state is not the arm setup genesis"
        )
    trace_genesis = development_tls_setup_trace_genesis_sha256(
        ledger_genesis_sha256=ledger_genesis,
        server_identity=server_identity,
        port_binding_sha256=port_binding,
    )
    retaining = _RetainingTraceSink(trace_sink)
    journal = ExecutionTraceJournal(
        retaining,
        genesis_sha256=trace_genesis,
    )
    executor = TraciTransactionExecutor(journal)
    raw_returns: list[object] = []
    for spec in _make_tls_setup_specs(plan.selected_program_id):
        raw_returns.append(_invoke_setup_spec(port, executor, spec))
        try:
            _validate_setup_return_prefix(
                tuple(raw_returns),
                authority=plan,
            )
        except InitialStateEvidenceError:
            executor.mark_indeterminate()
            raise
    if (
        journal.indeterminate
        or executor.indeterminate
        or journal.record_count != TLS_SETUP_TRACE_RECORD_COUNT
        or len(retaining.records) != TLS_SETUP_TRACE_RECORD_COUNT
    ):
        raise InitialStateEvidenceError("TLS setup trace is indeterminate")
    observed = _states_from_setup_trace_returns(
        tuple(raw_returns),
        authority=plan,
    )
    trace_bytes = b"".join(
        record.canonical_line_bytes for record in retaining.records
    )
    trace_receipt = artifact_ledger.commit(
        artifact_writer,
        artifact_name=TLS_SETUP_TRACE_ARTIFACT_NAME,
        relative_path=_scoped_path(
            pair,
            arm,
            run,
            TLS_SETUP_TRACE_ARTIFACT_NAME,
        ),
        artifact=trace_bytes,
        record_count=TLS_SETUP_TRACE_RECORD_COUNT,
    )
    artifact = _canonical_json_bytes(
        _development_setup_payload(
            authority=plan,
            observed_states=observed,
            trace_bytes=trace_bytes,
            trace_receipt=trace_receipt,
            trace_genesis=trace_genesis,
            trace_head=journal.head_sha256,
            run_id=run,
            scenario_pair_id=pair,
            arm_id=arm,
            prelaunch=prelaunch,
            binding=binding,
            identity=server_identity,
            port_binding_sha256=port_binding,
            ledger=artifact_ledger,
        )
    )
    evidence_receipt = artifact_ledger.commit(
        artifact_writer,
        artifact_name=TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME,
        relative_path=_scoped_path(
            pair,
            arm,
            run,
            TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME,
        ),
        artifact=artifact,
        record_count=1,
    )
    return verify_development_tls_setup_readback_evidence_bytes(
        artifact,
        setup_trace_bytes=trace_bytes,
        setup_trace_receipt=trace_receipt,
        durable_receipt=evidence_receipt,
        artifact_ledger=artifact_ledger,
        prelaunch_authority=prelaunch,
        tls_plan_authority=plan,
        compiled_tls_binding=binding,
        server_identity=server_identity,
        port_binding_sha256=port_binding,
        expected_run_id=run,
        expected_scenario_pair_id=pair,
        expected_arm_id=arm,
    )


def verify_development_tls_setup_readback_evidence_bytes(
    raw: bytes,
    *,
    setup_trace_bytes: bytes,
    setup_trace_receipt: DurableArtifactReceipt,
    durable_receipt: DurableArtifactReceipt,
    artifact_ledger: CausalArtifactLedger,
    prelaunch_authority: ValidatedPrelaunchAuthority,
    tls_plan_authority: FrozenTLSPlanAuthority,
    compiled_tls_binding: CompiledTLSPlanBinding,
    server_identity: ServerExecutionIdentity,
    port_binding_sha256: str,
    expected_run_id: str,
    expected_scenario_pair_id: str,
    expected_arm_id: str,
) -> TLSSetupReadbackEvidence:
    run = _identifier(expected_run_id, name="expected_run_id")
    pair = _identifier(
        expected_scenario_pair_id,
        name="expected_scenario_pair_id",
    )
    arm = _identifier(expected_arm_id, name="expected_arm_id")
    prelaunch = _rebuild_prelaunch(prelaunch_authority)
    plan = _rebuild_tls_authority(tls_plan_authority)
    binding = _verify_compiled_tls_binding(
        compiled_tls_binding,
        prelaunch=prelaunch,
        plan=plan,
    )
    if type(server_identity) is not ServerExecutionIdentity:
        raise TypeError("server_identity has the wrong exact type")
    if type(artifact_ledger) is not CausalArtifactLedger:
        raise TypeError("artifact_ledger has the wrong exact type")
    chain = reverify_development_execution_receipt_chain_bytes(
        server_identity.execution_receipt_chain_raw_bytes,
        server_runtime_lock_raw_bytes=(
            server_identity.server_runtime_lock_raw_bytes
        ),
    )
    if (chain.run_id, chain.scenario_pair_id, chain.arm_id) != (run, pair, arm):
        raise InitialStateEvidenceError("setup execution receipt identity differs")
    rebuilt_ledger = reverify_append_only_ledger_bytes(
        artifact_ledger.raw_bytes
    )
    if (
        rebuilt_ledger.server_execution_identity_sha256
        != server_identity.identity_sha256
    ):
        raise InitialStateEvidenceError("setup ledger identity differs")
    for receipt in (setup_trace_receipt, durable_receipt):
        rebuilt_receipt = reverify_durable_artifact_receipt_raw_bytes(
            durable_artifact_receipt_raw_bytes(receipt)
        )
        if rebuilt_receipt.payload() != receipt.payload():
            raise InitialStateEvidenceError("setup receipt raw bytes differ")
    port_binding = _sha256(
        port_binding_sha256,
        name="port_binding_sha256",
    )
    ledger_genesis = initial_state_ledger_genesis_sha256(
        prelaunch,
        plan,
        binding,
        server_identity,
        run_id=run,
        scenario_pair_id=pair,
        arm_id=arm,
        port_binding_sha256=port_binding,
    )
    if artifact_ledger.genesis_sha256 != ledger_genesis:
        raise InitialStateEvidenceError("development setup ledger genesis differs")
    trace_path = _scoped_path(
        pair,
        arm,
        run,
        TLS_SETUP_TRACE_ARTIFACT_NAME,
    )
    setup_trace_receipt.assert_binds(
        setup_trace_bytes,
        artifact_name=TLS_SETUP_TRACE_ARTIFACT_NAME,
        relative_path=trace_path,
        record_count=TLS_SETUP_TRACE_RECORD_COUNT,
    )
    artifact_ledger.assert_development_member(
        setup_trace_receipt,
        setup_trace_bytes,
        expected_parent_sha256=ledger_genesis,
    )
    trace_genesis = development_tls_setup_trace_genesis_sha256(
        ledger_genesis_sha256=ledger_genesis,
        server_identity=server_identity,
        port_binding_sha256=port_binding,
    )
    records, raw_returns = _parse_trace_artifact(
        setup_trace_bytes,
        genesis_sha256=trace_genesis,
        specs=_make_tls_setup_specs(plan.selected_program_id),
        name="development TLS setup trace",
    )
    observed = _states_from_setup_trace_returns(
        raw_returns,
        authority=plan,
    )
    expected = _canonical_json_bytes(
        _development_setup_payload(
            authority=plan,
            observed_states=observed,
            trace_bytes=setup_trace_bytes,
            trace_receipt=setup_trace_receipt,
            trace_genesis=trace_genesis,
            trace_head=records[-1].record_sha256,
            run_id=run,
            scenario_pair_id=pair,
            arm_id=arm,
            prelaunch=prelaunch,
            binding=binding,
            identity=server_identity,
            port_binding_sha256=port_binding,
            ledger=artifact_ledger,
        )
    )
    _parse_canonical_json(raw, name="development TLS setup evidence")
    if raw != expected:
        raise InitialStateEvidenceError(
            "development TLS setup evidence differs from executed trace/identity"
        )
    evidence_path = _scoped_path(
        pair,
        arm,
        run,
        TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME,
    )
    durable_receipt.assert_binds(
        raw,
        artifact_name=TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME,
        relative_path=evidence_path,
        record_count=1,
    )
    artifact_ledger.assert_development_member(
        durable_receipt,
        raw,
        expected_parent_sha256=setup_trace_receipt.ledger_entry_sha256,
    )
    return TLSSetupReadbackEvidence(
        raw,
        setup_trace_bytes,
        setup_trace_receipt,
        durable_receipt,
        plan,
        observed,
        TLSSetupGateStatus.NOT_RUN,
        run,
        pair,
        arm,
        records[-1].record_sha256,
        trace_genesis,
        prelaunch,
        binding,
        server_identity,
        port_binding,
        artifact_ledger,
        True,
        _validation_seal=_VALIDATION_SEAL,
    )


def _rebuild_setup_evidence(
    value: object,
) -> TLSSetupReadbackEvidence:
    if type(value) is not TLSSetupReadbackEvidence:
        raise TypeError("tls_setup_evidence has the wrong exact type")
    if not value.development_sequence_executed:
        raise InitialStateEvidenceError(
            "caller-supplied/offline TLS setup evidence is non-authorizing"
        )
    return verify_development_tls_setup_readback_evidence_bytes(
        value.artifact_bytes,
        setup_trace_bytes=value.setup_trace_bytes,
        setup_trace_receipt=value.setup_trace_receipt,
        durable_receipt=value.durable_receipt,
        artifact_ledger=value.artifact_ledger,
        prelaunch_authority=value.prelaunch_authority,
        tls_plan_authority=value.tls_plan_authority,
        compiled_tls_binding=value.compiled_tls_binding,
        server_identity=value.server_identity,
        port_binding_sha256=value.port_binding_sha256,
        expected_run_id=value.run_id,
        expected_scenario_pair_id=value.scenario_pair_id,
        expected_arm_id=value.arm_id,
    )


def development_pre_first_step_capture_trace_genesis_sha256(
    prelaunch_authority: ValidatedPrelaunchAuthority,
    tls_plan_authority: FrozenTLSPlanAuthority,
    tls_setup_evidence: TLSSetupReadbackEvidence,
) -> str:
    prelaunch = _rebuild_prelaunch(prelaunch_authority)
    plan = _rebuild_tls_authority(tls_plan_authority)
    setup = _rebuild_setup_evidence(tls_setup_evidence)
    binding = _verify_compiled_tls_binding(
        setup.compiled_tls_binding,
        prelaunch=prelaunch,
        plan=plan,
    )
    return _canonical_digest(
        {
            "arm_id": setup.arm_id,
            "compiled_tls_report_sha256": (
                binding.compiled_tls_report_sha256
            ),
            "ledger_head_after_setup_sha256": (
                setup.durable_receipt.ledger_entry_sha256
            ),
            "port_binding_sha256": setup.port_binding_sha256,
            "prelaunch_authority": _prelaunch_payload(prelaunch),
            "run_id": setup.run_id,
            "scenario_pair_id": setup.scenario_pair_id,
            "server_execution_identity_sha256": (
                setup.server_identity.identity_sha256
            ),
            "static_tls_plan_sha256": plan.tls_plan_sha256,
            "tls_setup_evidence_sha256": (
                setup.tls_setup_evidence_sha256
            ),
            "development_capture_genesis_schema_version": (
                "T2-DEVELOPMENT-CAPTURE-GENESIS-v0.5.2"
            ),
        }
    )


_INITIAL_STATE_RECORD_KEYS = frozenset(
    {
        "lane_baseline_state_sha256",
        "registered_vehicle_ids",
        "simulation_time_ms",
        "tls_initial_state_sha256",
    }
)


@dataclass(frozen=True, slots=True)
class InitialStateRecord:
    simulation_time_ms: int
    registered_vehicle_ids: tuple[str, ...]
    lane_baseline_state_sha256: str
    tls_initial_state_sha256: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "simulation_time_ms",
            _exact_int(self.simulation_time_ms, name="simulation_time_ms"),
        )
        if type(self.registered_vehicle_ids) is not tuple:
            raise TypeError("registered_vehicle_ids must be an exact tuple")
        normalized = tuple(
            _identifier(value, name="registered_vehicle_id")
            for value in self.registered_vehicle_ids
        )
        if len(set(normalized)) != len(normalized) or normalized != tuple(sorted(normalized)):
            raise ValueError("registered_vehicle_ids must be unique and sorted")
        object.__setattr__(self, "registered_vehicle_ids", normalized)
        object.__setattr__(
            self,
            "lane_baseline_state_sha256",
            _sha256(self.lane_baseline_state_sha256, name="lane_baseline_state_sha256"),
        )
        object.__setattr__(
            self,
            "tls_initial_state_sha256",
            _sha256(self.tls_initial_state_sha256, name="tls_initial_state_sha256"),
        )

    def payload(self) -> dict[str, object]:
        return {
            "lane_baseline_state_sha256": self.lane_baseline_state_sha256,
            "registered_vehicle_ids": list(self.registered_vehicle_ids),
            "simulation_time_ms": self.simulation_time_ms,
            "tls_initial_state_sha256": self.tls_initial_state_sha256,
        }

    @property
    def canonical_json_bytes(self) -> bytes:
        return canonical_initial_state_record_bytes(self)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_json_bytes).hexdigest()


def _initial_state_record_from_payload(value: object) -> InitialStateRecord:
    row = _exact_keys(value, _INITIAL_STATE_RECORD_KEYS, name="initial_state_record")
    registered = row["registered_vehicle_ids"]
    if type(registered) is not list:
        raise InitialStateEvidenceError("registered_vehicle_ids must be an exact array")
    try:
        return InitialStateRecord(
            row["simulation_time_ms"],
            tuple(registered),
            row["lane_baseline_state_sha256"],
            row["tls_initial_state_sha256"],
        )
    except (TypeError, ValueError) as error:
        raise InitialStateEvidenceError("initial_state_record is invalid") from error


def canonical_initial_state_record_bytes(
    record_or_payload: InitialStateRecord | dict[str, object],
) -> bytes:
    """Return the public bare exact-four-key pair-record serialization."""

    if type(record_or_payload) is InitialStateRecord:
        record = InitialStateRecord(
            record_or_payload.simulation_time_ms,
            record_or_payload.registered_vehicle_ids,
            record_or_payload.lane_baseline_state_sha256,
            record_or_payload.tls_initial_state_sha256,
        )
    elif type(record_or_payload) is dict:
        record = _initial_state_record_from_payload(record_or_payload)
    else:
        raise TypeError("record_or_payload must be an exact InitialStateRecord or dict")
    if frozenset(record.payload()) != _INITIAL_STATE_RECORD_KEYS:
        raise AssertionError("bare pair record key set drifted")
    return _canonical_json_bytes(record.payload())


def canonical_tls_initial_state_preimage_bytes(
    tls_plan_authority: FrozenTLSPlanAuthority,
    observed_tls_states: tuple[ObservedTLSSetupState, ...],
) -> bytes:
    """Public arm-independent TLS semantic hash preimage for pair verification."""

    plan = _rebuild_tls_authority(tls_plan_authority)
    if type(observed_tls_states) is not tuple or any(
        type(row) is not ObservedTLSSetupState for row in observed_tls_states
    ):
        raise TypeError("observed_tls_states must contain exact records in a tuple")
    by_id = {row.tls_id: row for row in observed_tls_states}
    if len(by_id) != len(FROZEN_TLS_IDS) or frozenset(by_id) != frozenset(FROZEN_TLS_IDS):
        raise InitialStateEvidenceError("TLS preimage must cover each frozen TLS exactly once")
    operational = tuple(by_id[tls_id] for tls_id in FROZEN_TLS_IDS)
    states = _validate_observed_states(operational, authority=plan)
    # Canonical semantic order is lexical, independent of operational call order.
    ordered = tuple(sorted(states, key=lambda row: row.tls_id))
    payload = {
        "clock_formula": "cycle_position_ms=(time_ms-offset_ms) mod 60000",
        "observed_time_ms": 0,
        "selected_program_id": plan.selected_program_id,
        "static_tls_plan_sha256": plan.tls_plan_sha256,
        "tls_initial_state_preimage_schema_version": (
            TLS_INITIAL_STATE_PREIMAGE_SCHEMA_VERSION
        ),
        "tls_states_canonical_by_tls_id": [row.payload() for row in ordered],
    }
    return _canonical_json_bytes(payload)


def _normalize_ids(value: object, *, name: str, json_container: bool) -> tuple[str, ...]:
    expected_type = list if json_container else tuple
    if type(value) is not expected_type:
        raise InitialStateEvidenceError(
            f"{name} must be an exact {'array' if json_container else 'tuple'}"
        )
    try:
        result = tuple(_identifier(item, name=f"{name} item") for item in value)
    except (TypeError, ValueError) as error:
        raise InitialStateEvidenceError(f"{name} contains an invalid identifier") from error
    if len(set(result)) != len(result):
        raise InitialStateEvidenceError(f"{name} contains duplicate IDs")
    return tuple(sorted(result))


@dataclass(frozen=True, slots=True)
class _CaptureObservation:
    start_time_hex: str
    end_time_hex: str
    simulation_time_ms: int
    departed_vehicle_ids: tuple[str, ...]
    active_vehicle_ids: tuple[str, ...]
    tls_states: tuple[ObservedTLSSetupState, ...]
    tls_capture_records: tuple[dict[str, object], ...]


def _capture_observation_from_returns(
    raw_returns: tuple[object, ...],
    *,
    authority: FrozenTLSPlanAuthority,
    setup_evidence: TLSSetupReadbackEvidence,
    json_container: bool,
) -> _CaptureObservation:
    if len(raw_returns) != INITIAL_STATE_GETTER_CALL_COUNT:
        raise InitialStateEvidenceError("capture raw-return count differs")
    first = raw_returns[0]
    last = raw_returns[-1]
    try:
        first_hex = _float_hex(first, name="first simulation.getTime", positive_zero_only=True)
        last_hex = _float_hex(last, name="last simulation.getTime", positive_zero_only=True)
        first_ms = exact_milliseconds_from_seconds(first)
        last_ms = exact_milliseconds_from_seconds(last)
    except (TypeError, ValueError) as error:
        raise InitialStateEvidenceError(
            "first and last simulation.getTime must both be exact IEEE-754 +0.0"
        ) from error
    if first_ms != 0 or last_ms != 0 or first_hex != last_hex:
        raise InitialStateEvidenceError("capture time changed within the read-only transaction")
    departed = _normalize_ids(
        raw_returns[1],
        name="simulation.getDepartedIDList return",
        json_container=json_container,
    )
    active = _normalize_ids(
        raw_returns[2],
        name="vehicle.getIDList return",
        json_container=json_container,
    )
    if departed:
        raise InitialStateEvidenceError("no vehicle may have departed before the first step")
    if active:
        raise InitialStateEvidenceError("no active vehicle object may exist before the first step")
    observed: list[ObservedTLSSetupState] = []
    capture_rows: list[dict[str, object]] = []
    index = 3
    for tls_id in FROZEN_TLS_IDS:
        program = raw_returns[index]
        phase = raw_returns[index + 1]
        state = raw_returns[index + 2]
        next_switch = raw_returns[index + 3]
        index += 4
        if type(program) is not str or type(state) is not str:
            raise InitialStateEvidenceError(
                "TLS program/state capture returns must be exact strings"
            )
        if type(phase) is not int:
            raise InitialStateEvidenceError("TLS phase capture return must be an exact int")
        try:
            next_switch_hex = _float_hex(next_switch, name="TLS nextSwitch capture")
            next_switch_ms = _milliseconds_from_seconds(
                next_switch,
                name="TLS nextSwitch capture",
                allow_zero=False,
            )
            observed_row = ObservedTLSSetupState(
                tls_id,
                program,
                phase,
                state,
                next_switch_ms,
            )
        except (TypeError, ValueError) as error:
            raise InitialStateEvidenceError("TLS capture raw return is invalid") from error
        observed.append(observed_row)
        row: dict[str, object] = {
            **observed_row.payload(),
            "raw_next_switch_seconds_ieee754_binary64_hex": next_switch_hex,
            "raw_phase_index": phase,
            "raw_program_id": program,
            "raw_red_yellow_green_state": state,
            "setup_readback_match": True,
        }
        row["tls_capture_record_sha256"] = _canonical_digest(row)
        capture_rows.append(row)
    observed_tuple = _validate_observed_states(tuple(observed), authority=authority)
    if [row.payload() for row in observed_tuple] != [
        row.payload() for row in setup_evidence.observed_setup_states
    ]:
        raise InitialStateEvidenceError("capture TLS state differs from durable setup readback")
    return _CaptureObservation(
        first_hex,
        last_hex,
        first_ms,
        departed,
        active,
        observed_tuple,
        tuple(capture_rows),
    )


def _capture_time_payload(observation: _CaptureObservation) -> dict[str, object]:
    return {
        "end_normalized_time_ms": observation.simulation_time_ms,
        "end_raw_seconds_ieee754_binary64_hex": observation.end_time_hex,
        "first_and_last_getTime_same_positive_zero": True,
        "start_normalized_time_ms": observation.simulation_time_ms,
        "start_raw_seconds_ieee754_binary64_hex": observation.start_time_hex,
    }


def _vehicle_payload(observation: _CaptureObservation) -> dict[str, object]:
    return {
        "active_vehicle_ids_at_time_zero": list(observation.active_vehicle_ids),
        "departed_last_step_vehicle_ids": list(observation.departed_vehicle_ids),
        "departed_id_list_semantics": "DEPARTED_DURING_PREVIOUS_SIMULATION_STEP_ONLY",
        "pending_or_planned_vehicle_authority": "SEPARATE_DEMAND_AND_ROUTE_ARTIFACT",
        "vehicle_get_id_list_semantics": "ACTIVE_TIME_ZERO_VEHICLE_OBJECTS_ONLY",
        "vehicle_get_id_list_is_route_registration_evidence": False,
    }


def _execution_hold_payload(setup: TLSSetupReadbackEvidence) -> dict[str, object]:
    return {
        "contract_status": "DRAFT_NOT_RUN",
        "db_sv_status": "DB-SV01_THROUGH_DB-SV13_NOT_RUN",
        "first_step_action": "HOLD",
        "initial_state_role": "PAIRED_INPUT_GATE_ONLY",
        "research_execution_authorized": False,
        "t2_tls_sv01_scope": "SUMO_SERVER_ONLY",
        "t2_tls_sv01_status": setup.gate_status.value,
    }


def _trace_summary_payload(
    *,
    trace_bytes: bytes,
    receipt: DurableArtifactReceipt,
    genesis: str,
    head: str,
) -> dict[str, object]:
    return {
        "artifact_name": PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME,
        "artifact_sha256": hashlib.sha256(trace_bytes).hexdigest(),
        "call_count": INITIAL_STATE_GETTER_CALL_COUNT,
        "genesis_sha256": genesis,
        "head_sha256": head,
        "receipt": receipt.payload(),
        "record_count": INITIAL_STATE_GETTER_TRACE_RECORD_COUNT,
        "scope": "RUN_AND_ARM_SCOPED_INDEPENDENT_TRACE",
    }

def _arm_evidence_payload(
    *,
    prelaunch: ValidatedPrelaunchAuthority,
    plan: FrozenTLSPlanAuthority,
    setup: TLSSetupReadbackEvidence,
    observation: _CaptureObservation,
    trace_bytes: bytes,
    trace_receipt: DurableArtifactReceipt,
    trace_genesis: str,
    trace_head: str,
    initial_record: InitialStateRecord,
    tls_preimage_bytes: bytes,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
) -> dict[str, object]:
    bare_bytes = canonical_initial_state_record_bytes(initial_record)
    payload: dict[str, object] = {
        "arm_initial_state_evidence_schema_version": INITIAL_STATE_SCHEMA_VERSION,
        "artifact_identity": {
            "artifact_name": ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
            "artifact_role": "ARM_SCOPED_RICH_CAPTURE_EVIDENCE",
            "must_not_be_shared_between_pair_arms": True,
        },
        "development_evidence_chain": {
            "compiled_tls_binding": _compiled_binding_payload(
                setup.compiled_tls_binding
            ),
            "ledger_genesis_sha256": setup.artifact_ledger.genesis_sha256,
            "ledger_id": setup.artifact_ledger.ledger_id,
            "port_binding_sha256": setup.port_binding_sha256,
            "server_execution_identity": setup.server_identity.payload(),
            "server_execution_identity_sha256": (
                setup.server_identity.identity_sha256
            ),
            "setup_evidence_ledger_entry_sha256": (
                setup.durable_receipt.ledger_entry_sha256
            ),
        },
        "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
        "execution_hold": _execution_hold_payload(setup),
        "initial_state_record": initial_record.payload(),
        "initial_state_record_canonical_json_bytes": list(bare_bytes),
        "initial_state_record_sha256": hashlib.sha256(bare_bytes).hexdigest(),
        "pre_first_step_capture_trace": _trace_summary_payload(
            trace_bytes=trace_bytes,
            receipt=trace_receipt,
            genesis=trace_genesis,
            head=trace_head,
        ),
        "prelaunch_authority": _prelaunch_payload(prelaunch),
        "run_identity": {
            "arm_id": arm_id,
            "run_id": run_id,
            "scenario_pair_id": scenario_pair_id,
        },
        "simulation_time_observation": _capture_time_payload(observation),
        "tls_initial_state_preimage_canonical_json_bytes": list(tls_preimage_bytes),
        "tls_initial_state_preimage_sha256": hashlib.sha256(tls_preimage_bytes).hexdigest(),
        "tls_observed_capture_records": list(observation.tls_capture_records),
        "tls_plan_authority": _tls_plan_identity_payload(plan),
        "tls_setup_evidence": {
            "artifact_name": TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME,
            "artifact_sha256": setup.tls_setup_evidence_sha256,
            "gate_status": setup.gate_status.value,
            "receipt": setup.durable_receipt.payload(),
            "setup_trace_artifact_sha256": hashlib.sha256(setup.setup_trace_bytes).hexdigest(),
            "setup_trace_head_sha256": setup.setup_trace_head_sha256,
            "setup_trace_record_count": TLS_SETUP_TRACE_RECORD_COUNT,
        },
        "vehicle_state_observation": _vehicle_payload(observation),
    }
    nested_keys = (
        "artifact_identity",
        "development_evidence_chain",
        "execution_hold",
        "initial_state_record",
        "pre_first_step_capture_trace",
        "prelaunch_authority",
        "run_identity",
        "simulation_time_observation",
        "tls_observed_capture_records",
        "tls_plan_authority",
        "tls_setup_evidence",
        "vehicle_state_observation",
    )
    payload["subrecord_sha256"] = _nested_hashes(payload, nested_keys)
    payload["arm_initial_state_evidence_sha256"] = _canonical_digest(payload)
    return payload


@dataclass(frozen=True, slots=True)
class ValidatedInitialStateEvidence:
    artifact_bytes: bytes
    pre_first_step_capture_trace_bytes: bytes
    durable_receipt: DurableArtifactReceipt
    pre_first_step_capture_trace_receipt: DurableArtifactReceipt
    initial_state_record: InitialStateRecord
    initial_state_record_canonical_json_bytes: bytes
    tls_initial_state_preimage_canonical_json_bytes: bytes
    tls_plan_authority: FrozenTLSPlanAuthority
    tls_setup_evidence: TLSSetupReadbackEvidence
    run_id: str
    scenario_pair_id: str
    arm_id: str
    getter_execution_genesis_sha256: str
    getter_execution_head_sha256: str
    _validation_seal: InitVar[object] = None

    def __post_init__(self, _validation_seal: object) -> None:
        if _validation_seal is not _VALIDATION_SEAL:
            raise TypeError(
                "ValidatedInitialStateEvidence requires full byte verification"
            )
        for field_name in (
            "artifact_bytes",
            "pre_first_step_capture_trace_bytes",
            "initial_state_record_canonical_json_bytes",
            "tls_initial_state_preimage_canonical_json_bytes",
        ):
            if type(getattr(self, field_name)) is not bytes:
                raise TypeError(f"{field_name} must be exact bytes")
        if type(self.durable_receipt) is not DurableArtifactReceipt:
            raise TypeError("durable_receipt has the wrong exact type")
        if type(self.pre_first_step_capture_trace_receipt) is not DurableArtifactReceipt:
            raise TypeError("capture trace receipt has the wrong exact type")
        if type(self.initial_state_record) is not InitialStateRecord:
            raise TypeError("initial_state_record has the wrong exact type")
        _rebuild_tls_authority(self.tls_plan_authority)
        _rebuild_setup_evidence(self.tls_setup_evidence)
        object.__setattr__(self, "run_id", _identifier(self.run_id, name="run_id"))
        object.__setattr__(
            self,
            "scenario_pair_id",
            _identifier(self.scenario_pair_id, name="scenario_pair_id"),
        )
        object.__setattr__(self, "arm_id", _identifier(self.arm_id, name="arm_id"))
        object.__setattr__(
            self,
            "getter_execution_genesis_sha256",
            _sha256(
                self.getter_execution_genesis_sha256,
                name="getter_execution_genesis_sha256",
            ),
        )
        object.__setattr__(
            self,
            "getter_execution_head_sha256",
            _sha256(self.getter_execution_head_sha256, name="getter_execution_head_sha256"),
        )
        if self.initial_state_record_canonical_json_bytes != canonical_initial_state_record_bytes(
            self.initial_state_record
        ):
            raise ValueError("exposed bare canonical bytes differ from exact-four record")

    @property
    def evidence_role(self) -> str:
        return DEVELOPMENT_EVIDENCE_ROLE

    @property
    def research_execution_authorized(self) -> bool:
        return False

    @property
    def initial_state_record_sha256(self) -> str:
        return hashlib.sha256(self.initial_state_record_canonical_json_bytes).hexdigest()

    @property
    def initial_state_evidence_sha256(self) -> str:
        return hashlib.sha256(self.artifact_bytes).hexdigest()

    @property
    def pre_first_step_capture_trace_sha256(self) -> str:
        return hashlib.sha256(self.pre_first_step_capture_trace_bytes).hexdigest()


def _expected_setup_for_capture(
    value: object,
    *,
    prelaunch: ValidatedPrelaunchAuthority,
    plan: FrozenTLSPlanAuthority,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
) -> TLSSetupReadbackEvidence:
    setup = _rebuild_setup_evidence(value)
    if setup.tls_plan_authority.canonical_plan_bytes != plan.canonical_plan_bytes:
        raise InitialStateEvidenceError(
            "TLS setup evidence uses a different complete plan"
        )
    if (setup.run_id, setup.scenario_pair_id, setup.arm_id) != (
        run_id,
        scenario_pair_id,
        arm_id,
    ):
        raise InitialStateEvidenceError(
            "TLS setup evidence run/pair/arm identity differs"
        )
    if (
        _prelaunch_payload(setup.prelaunch_authority)
        != _prelaunch_payload(prelaunch)
    ):
        raise InitialStateEvidenceError(
            "TLS setup and capture prelaunch authority differs"
        )
    _verify_compiled_tls_binding(
        setup.compiled_tls_binding,
        prelaunch=prelaunch,
        plan=plan,
    )
    if setup.gate_status is not TLSSetupGateStatus.NOT_RUN:
        raise InitialStateEvidenceError(
            "only NOT_RUN server-gate evidence exists before real server SV01"
        )
    return setup


def verify_initial_state_record_bytes(
    raw: bytes,
    *,
    pre_first_step_capture_trace_bytes: bytes,
    pre_first_step_capture_trace_receipt: DurableArtifactReceipt,
    prelaunch_authority: ValidatedPrelaunchAuthority,
    tls_plan_authority: FrozenTLSPlanAuthority,
    tls_setup_evidence: TLSSetupReadbackEvidence,
    durable_receipt: DurableArtifactReceipt,
    expected_run_id: str,
    expected_scenario_pair_id: str,
    expected_arm_id: str,
) -> ValidatedInitialStateEvidence:
    """Verify rich arm evidence plus its separate trace and expose bare bytes."""

    run_id = _identifier(expected_run_id, name="expected_run_id")
    pair_id = _identifier(expected_scenario_pair_id, name="expected_scenario_pair_id")
    arm_id = _identifier(expected_arm_id, name="expected_arm_id")
    prelaunch = _rebuild_prelaunch(prelaunch_authority)
    plan = _rebuild_tls_authority(tls_plan_authority)
    setup = _expected_setup_for_capture(
        tls_setup_evidence,
        prelaunch=prelaunch,
        plan=plan,
        run_id=run_id,
        scenario_pair_id=pair_id,
        arm_id=arm_id,
    )
    if type(pre_first_step_capture_trace_receipt) is not DurableArtifactReceipt:
        raise TypeError("capture trace receipt must be exact DurableArtifactReceipt")
    if type(durable_receipt) is not DurableArtifactReceipt:
        raise TypeError("durable_receipt must be exact DurableArtifactReceipt")
    trace_path = _scoped_path(
        pair_id,
        arm_id,
        run_id,
        PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME,
    )
    pre_first_step_capture_trace_receipt.assert_binds(
        pre_first_step_capture_trace_bytes,
        artifact_name=PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME,
        relative_path=trace_path,
        record_count=INITIAL_STATE_GETTER_TRACE_RECORD_COUNT,
    )
    setup.artifact_ledger.assert_development_member(
        pre_first_step_capture_trace_receipt,
        pre_first_step_capture_trace_bytes,
        expected_parent_sha256=(
            setup.durable_receipt.ledger_entry_sha256
        ),
    )
    genesis = development_pre_first_step_capture_trace_genesis_sha256(
        prelaunch,
        plan,
        setup,
    )
    specs = _validated_getter_specs()
    records, raw_returns = _parse_trace_artifact(
        pre_first_step_capture_trace_bytes,
        genesis_sha256=genesis,
        specs=specs,
        name="pre-first-step capture trace",
    )
    observation = _capture_observation_from_returns(
        raw_returns,
        authority=plan,
        setup_evidence=setup,
        json_container=True,
    )
    tls_preimage = canonical_tls_initial_state_preimage_bytes(
        plan,
        observation.tls_states,
    )
    initial_record = InitialStateRecord(
        observation.simulation_time_ms,
        observation.active_vehicle_ids,
        prelaunch.mapping_bundle.baseline_state_sha256,
        hashlib.sha256(tls_preimage).hexdigest(),
    )
    expected_payload = _arm_evidence_payload(
        prelaunch=prelaunch,
        plan=plan,
        setup=setup,
        observation=observation,
        trace_bytes=pre_first_step_capture_trace_bytes,
        trace_receipt=pre_first_step_capture_trace_receipt,
        trace_genesis=genesis,
        trace_head=records[-1].record_sha256,
        initial_record=initial_record,
        tls_preimage_bytes=tls_preimage,
        run_id=run_id,
        scenario_pair_id=pair_id,
        arm_id=arm_id,
    )
    payload = _parse_canonical_json(raw, name="arm initial-state evidence")
    expected_raw = _canonical_json_bytes(expected_payload)
    if raw != expected_raw or payload != expected_payload:
        raise InitialStateEvidenceError(
            "arm initial-state evidence differs from actual trace/authority or nested hashes"
        )
    evidence_path = _scoped_path(
        pair_id,
        arm_id,
        run_id,
        ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
    )
    durable_receipt.assert_binds(
        raw,
        artifact_name=ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
        relative_path=evidence_path,
        record_count=1,
    )
    setup.artifact_ledger.assert_development_member(
        durable_receipt,
        raw,
        expected_parent_sha256=(
            pre_first_step_capture_trace_receipt.ledger_entry_sha256
        ),
    )
    bare_bytes = bytes(payload["initial_state_record_canonical_json_bytes"])
    if bare_bytes != canonical_initial_state_record_bytes(initial_record):
        raise InitialStateEvidenceError("exposed bare canonical bytes/hash differ")
    if payload["initial_state_record_sha256"] != hashlib.sha256(bare_bytes).hexdigest():
        raise InitialStateEvidenceError("exposed bare record hash differs")
    tls_preimage_exposed = bytes(
        payload["tls_initial_state_preimage_canonical_json_bytes"]
    )
    if tls_preimage_exposed != tls_preimage:
        raise InitialStateEvidenceError("exposed TLS initial-state preimage differs")
    return ValidatedInitialStateEvidence(
        raw,
        pre_first_step_capture_trace_bytes,
        durable_receipt,
        pre_first_step_capture_trace_receipt,
        initial_record,
        bare_bytes,
        tls_preimage_exposed,
        plan,
        setup,
        run_id,
        pair_id,
        arm_id,
        genesis,
        records[-1].record_sha256,
        _validation_seal=_VALIDATION_SEAL,
    )


verify_arm_initial_state_evidence_bytes = verify_initial_state_record_bytes

def _require_port(port: InitialStatePort) -> None:
    names = (
        "get_time",
        "get_departed_vehicle_ids",
        "get_vehicle_ids",
        "get_tls_program",
        "get_tls_phase",
        "get_tls_state",
        "get_tls_next_switch",
    )
    missing = tuple(name for name in names if not callable(getattr(port, name, None)))
    if missing:
        raise TypeError(f"initial-state port is missing callables: {missing!r}")


def _invoke_from_immutable_spec(
    port: InitialStatePort,
    transactions: TraciTransactionExecutor,
    spec: GetterSpec,
) -> object:
    if type(spec) is not GetterSpec or spec.kind is not TraciCallKind.GETTER:
        raise InitialStateEvidenceError("capture call spec is not an immutable getter")
    resolved_arguments = spec.resolved_arguments()
    positional_arguments = tuple(value for _, value in spec.argument_items)
    target = getattr(port, spec.port_method, None)
    if not callable(target):
        raise TypeError(f"port lacks immutable target {spec.port_method!r}")
    return transactions.invoke(
        kind=spec.kind,
        normalized_time_ms=0,
        template_operation_id=spec.operation_id,
        fully_resolved_method=spec.method,
        resolved_arguments=resolved_arguments,
        call=lambda: target(*positional_arguments),
    ).raw_return


def _validate_live_return(
    value: object,
    *,
    index: int,
    setup: TLSSetupReadbackEvidence,
) -> None:
    try:
        if index in {0, INITIAL_STATE_GETTER_CALL_COUNT - 1}:
            _float_hex(value, name="simulation.getTime", positive_zero_only=True)
            if exact_milliseconds_from_seconds(value) != 0:
                raise ValueError("simulation time must be zero")
            return
        if index == 1:
            if _normalize_ids(
                value,
                name="simulation.getDepartedIDList return",
                json_container=False,
            ):
                raise ValueError("departed list must be empty")
            return
        if index == 2:
            if _normalize_ids(
                value,
                name="vehicle.getIDList return",
                json_container=False,
            ):
                raise ValueError("active vehicle list must be empty")
            return
        group_index = (index - 3) // 4
        field_index = (index - 3) % 4
        expected = setup.observed_setup_states[group_index]
        if field_index == 0:
            if type(value) is not str or value != expected.observed_program_id:
                raise ValueError("program differs")
        elif field_index == 1:
            if type(value) is not int or value != expected.observed_phase_index:
                raise ValueError("phase differs")
        elif field_index == 2:
            if type(value) is not str or value != expected.observed_red_yellow_green_state:
                raise ValueError("state differs")
        else:
            milliseconds = _milliseconds_from_seconds(
                value,
                name="TLS nextSwitch",
                allow_zero=False,
            )
            if milliseconds != expected.observed_next_switch_ms:
                raise ValueError("nextSwitch differs")
    except (TypeError, ValueError, InitialStateEvidenceError) as error:
        raise InitialStateEvidenceError(
            f"capture getter return {index} violates the frozen setup/readback authority"
        ) from error


def capture_initial_state_v05(
    port: InitialStatePort,
    *,
    trace_sink: DurableTraceSink,
    artifact_writer: CausalArtifactWriter,
    prelaunch_authority: ValidatedPrelaunchAuthority,
    tls_plan_authority: FrozenTLSPlanAuthority,
    tls_setup_evidence: TLSSetupReadbackEvidence,
    run_id: str,
    scenario_pair_id: str,
    arm_id: str,
) -> ValidatedInitialStateEvidence:
    """Capture the exact 20-call time-zero read-only transaction and artifacts."""

    _require_port(port)
    run = _identifier(run_id, name="run_id")
    pair = _identifier(scenario_pair_id, name="scenario_pair_id")
    arm = _identifier(arm_id, name="arm_id")
    prelaunch = _rebuild_prelaunch(prelaunch_authority)
    plan = _rebuild_tls_authority(tls_plan_authority)
    setup = _expected_setup_for_capture(
        tls_setup_evidence,
        prelaunch=prelaunch,
        plan=plan,
        run_id=run,
        scenario_pair_id=pair,
        arm_id=arm,
    )
    port_binding = _bind_connection_receipt_to_arm(
        port,
        identity=setup.server_identity,
        scenario_pair_id=pair,
        arm_id=arm,
        run_id=run,
    )
    if port_binding != setup.port_binding_sha256:
        raise InitialStateEvidenceError(
            "capture port differs from the development-sequence setup port"
        )
    if (
        setup.artifact_ledger.entry_count != 2
        or setup.artifact_ledger.head_sha256
        != setup.durable_receipt.ledger_entry_sha256
    ):
        raise InitialStateEvidenceError(
            "capture must causally follow exactly the two setup artifacts"
        )
    specs = _validated_getter_specs()
    genesis = development_pre_first_step_capture_trace_genesis_sha256(
        prelaunch,
        plan,
        setup,
    )
    retaining_sink = _RetainingTraceSink(trace_sink)
    journal = ExecutionTraceJournal(retaining_sink, genesis_sha256=genesis)
    transactions = TraciTransactionExecutor(journal)
    raw_returns: list[object] = []
    for index, spec in enumerate(specs):
        raw_return = _invoke_from_immutable_spec(port, transactions, spec)
        try:
            _validate_live_return(raw_return, index=index, setup=setup)
        except InitialStateEvidenceError:
            transactions.mark_indeterminate()
            raise
        raw_returns.append(raw_return)
    if journal.indeterminate or transactions.indeterminate:
        raise InitialStateEvidenceError("capture trace is indeterminate")
    if journal.record_count != INITIAL_STATE_GETTER_TRACE_RECORD_COUNT:
        raise InitialStateEvidenceError("capture trace record count drifted")
    if len(retaining_sink.records) != INITIAL_STATE_GETTER_TRACE_RECORD_COUNT:
        raise InitialStateEvidenceError("capture sink retention differs from durable trace")
    observation = _capture_observation_from_returns(
        tuple(raw_returns),
        authority=plan,
        setup_evidence=setup,
        json_container=False,
    )
    trace_bytes = b"".join(record.canonical_line_bytes for record in retaining_sink.records)
    trace_path = _scoped_path(
        pair,
        arm,
        run,
        PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME,
    )
    trace_receipt = setup.artifact_ledger.commit(
        artifact_writer,
        artifact_name=PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME,
        relative_path=trace_path,
        artifact=trace_bytes,
        record_count=INITIAL_STATE_GETTER_TRACE_RECORD_COUNT,
    )
    tls_preimage = canonical_tls_initial_state_preimage_bytes(
        plan,
        observation.tls_states,
    )
    initial_record = InitialStateRecord(
        observation.simulation_time_ms,
        observation.active_vehicle_ids,
        prelaunch.mapping_bundle.baseline_state_sha256,
        hashlib.sha256(tls_preimage).hexdigest(),
    )
    payload = _arm_evidence_payload(
        prelaunch=prelaunch,
        plan=plan,
        setup=setup,
        observation=observation,
        trace_bytes=trace_bytes,
        trace_receipt=trace_receipt,
        trace_genesis=genesis,
        trace_head=journal.head_sha256,
        initial_record=initial_record,
        tls_preimage_bytes=tls_preimage,
        run_id=run,
        scenario_pair_id=pair,
        arm_id=arm,
    )
    artifact = _canonical_json_bytes(payload)
    artifact_receipt = setup.artifact_ledger.commit(
        artifact_writer,
        artifact_name=ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
        relative_path=_scoped_path(
            pair,
            arm,
            run,
            ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME,
        ),
        artifact=artifact,
        record_count=1,
    )
    return verify_initial_state_record_bytes(
        artifact,
        pre_first_step_capture_trace_bytes=trace_bytes,
        pre_first_step_capture_trace_receipt=trace_receipt,
        prelaunch_authority=prelaunch,
        tls_plan_authority=plan,
        tls_setup_evidence=setup,
        durable_receipt=artifact_receipt,
        expected_run_id=run,
        expected_scenario_pair_id=pair,
        expected_arm_id=arm,
    )


def full_reverify_initial_state_evidence(
    value: object,
    *,
    prelaunch_authority: ValidatedPrelaunchAuthority,
) -> ValidatedInitialStateEvidence:
    if type(value) is not ValidatedInitialStateEvidence:
        raise TypeError("evidence must be exact ValidatedInitialStateEvidence")
    return verify_initial_state_record_bytes(
        value.artifact_bytes,
        pre_first_step_capture_trace_bytes=(
            value.pre_first_step_capture_trace_bytes
        ),
        pre_first_step_capture_trace_receipt=(
            value.pre_first_step_capture_trace_receipt
        ),
        prelaunch_authority=prelaunch_authority,
        tls_plan_authority=value.tls_plan_authority,
        tls_setup_evidence=value.tls_setup_evidence,
        durable_receipt=value.durable_receipt,
        expected_run_id=value.run_id,
        expected_scenario_pair_id=value.scenario_pair_id,
        expected_arm_id=value.arm_id,
    )


def development_initial_state_raw_bundle_bytes(
    value: ValidatedInitialStateEvidence,
) -> bytes:
    """Expose every locally consumed artifact, receipt, ledger, and chain byte."""

    if type(value) is not ValidatedInitialStateEvidence:
        raise TypeError("value must be exact ValidatedInitialStateEvidence")
    candidate_setup = value.tls_setup_evidence
    if type(candidate_setup) is not TLSSetupReadbackEvidence:
        raise InitialStateEvidenceError("raw bundle setup evidence is absent")
    prelaunch = candidate_setup.prelaunch_authority
    if type(prelaunch) is not ValidatedPrelaunchAuthority:
        raise InitialStateEvidenceError(
            "raw bundle requires exact development prelaunch evidence"
        )
    value = full_reverify_initial_state_evidence(
        value,
        prelaunch_authority=prelaunch,
    )
    setup = value.tls_setup_evidence
    ledger_raw = setup.artifact_ledger_raw_bytes
    rebuilt_ledger = reverify_append_only_ledger_bytes(ledger_raw)
    if rebuilt_ledger.entry_count != 4:
        raise InitialStateEvidenceError(
            "complete development arm requires exactly four ledger entries"
        )
    payload = {
        "arm_evidence_raw_bytes": _raw_octets(value.artifact_bytes),
        "arm_evidence_receipt_raw_bytes": _raw_octets(
            durable_artifact_receipt_raw_bytes(value.durable_receipt)
        ),
        "capture_trace_raw_bytes": _raw_octets(
            value.pre_first_step_capture_trace_bytes
        ),
        "capture_trace_receipt_raw_bytes": _raw_octets(
            durable_artifact_receipt_raw_bytes(
                value.pre_first_step_capture_trace_receipt
            )
        ),
        "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
        "execution_receipt_chain_raw_bytes": _raw_octets(
            setup.server_identity.execution_receipt_chain_raw_bytes
        ),
        "ledger_raw_bytes": _raw_octets(ledger_raw),
        "runtime_lock_raw_bytes": _raw_octets(
            setup.server_identity.server_runtime_lock_raw_bytes
        ),
        "schema_version": DEVELOPMENT_INITIAL_STATE_BUNDLE_SCHEMA_VERSION,
        "setup_evidence_raw_bytes": _raw_octets(setup.artifact_bytes),
        "setup_evidence_receipt_raw_bytes": _raw_octets(
            durable_artifact_receipt_raw_bytes(setup.durable_receipt)
        ),
        "setup_trace_raw_bytes": _raw_octets(setup.setup_trace_bytes),
        "setup_trace_receipt_raw_bytes": _raw_octets(
            durable_artifact_receipt_raw_bytes(setup.setup_trace_receipt)
        ),
    }
    return _canonical_json_bytes(
        _with_self_hash(payload, field="raw_bundle_sha256")
    )


def reverify_development_initial_state_raw_bundle_bytes(
    raw: bytes,
    *,
    prelaunch_authority: ValidatedPrelaunchAuthority,
    tls_plan_authority: FrozenTLSPlanAuthority,
) -> ValidatedInitialStateEvidence:
    """Perform complete local re-verification from bundle raw bytes."""

    bundle_raw = _bounded_raw(
        raw,
        name="development initial-state raw bundle",
        maximum=MAX_INITIAL_STATE_LEDGER_BYTES,
    )
    payload = _parse_canonical_json(
        bundle_raw,
        name="development initial-state raw bundle",
    )
    expected = frozenset(
        {
            "arm_evidence_raw_bytes",
            "arm_evidence_receipt_raw_bytes",
            "capture_trace_raw_bytes",
            "capture_trace_receipt_raw_bytes",
            "evidence_role",
            "execution_receipt_chain_raw_bytes",
            "ledger_raw_bytes",
            "raw_bundle_sha256",
            "runtime_lock_raw_bytes",
            "schema_version",
            "setup_evidence_raw_bytes",
            "setup_evidence_receipt_raw_bytes",
            "setup_trace_raw_bytes",
            "setup_trace_receipt_raw_bytes",
        }
    )
    _exact_keys(
        payload,
        expected,
        name="development initial-state raw bundle",
    )
    _verify_self_hash(
        payload,
        field="raw_bundle_sha256",
        name="development initial-state raw bundle",
    )
    if (
        payload["schema_version"]
        != DEVELOPMENT_INITIAL_STATE_BUNDLE_SCHEMA_VERSION
        or payload["evidence_role"] != DEVELOPMENT_EVIDENCE_ROLE
    ):
        raise InitialStateEvidenceError("initial-state raw bundle role differs")
    runtime_raw = _raw_from_octets(
        payload["runtime_lock_raw_bytes"],
        name="runtime_lock_raw_bytes",
    )
    chain_raw = _raw_from_octets(
        payload["execution_receipt_chain_raw_bytes"],
        name="execution_receipt_chain_raw_bytes",
    )
    chain = reverify_development_execution_receipt_chain_bytes(
        chain_raw,
        server_runtime_lock_raw_bytes=runtime_raw,
    )
    identity = ServerExecutionIdentity(runtime_raw, chain_raw)
    ledger_raw = _raw_from_octets(
        payload["ledger_raw_bytes"],
        name="ledger_raw_bytes",
    )
    rebuilt_ledger = reverify_append_only_ledger_bytes(ledger_raw)
    if rebuilt_ledger.entry_count != 4:
        raise InitialStateEvidenceError(
            "complete development arm requires exactly four ledger entries"
        )
    ledger = CausalArtifactLedger.rebuild_from_raw_bytes(
        ledger_raw,
        server_identity=identity,
    )
    prelaunch = _rebuild_prelaunch(prelaunch_authority)
    plan = _rebuild_tls_authority(tls_plan_authority)
    binding = build_compiled_tls_plan_binding(prelaunch, plan)
    connection_binding = _bind_connection_receipt_to_arm(
        object(),
        identity=identity,
        scenario_pair_id=chain.scenario_pair_id,
        arm_id=chain.arm_id,
        run_id=chain.run_id,
    )
    names = (
        "setup_trace_receipt_raw_bytes",
        "setup_evidence_receipt_raw_bytes",
        "capture_trace_receipt_raw_bytes",
        "arm_evidence_receipt_raw_bytes",
    )
    receipts = tuple(
        reverify_durable_artifact_receipt_raw_bytes(
            _raw_from_octets(payload[name], name=name)
        )
        for name in names
    )
    if any(
        receipt.payload() != rebuilt_ledger.receipts[index].payload()
        for index, receipt in enumerate(receipts)
    ):
        raise InitialStateEvidenceError(
            "bundle receipt bytes differ from rebuilt ledger bytes"
        )
    setup_trace = _raw_from_octets(
        payload["setup_trace_raw_bytes"],
        name="setup_trace_raw_bytes",
    )
    setup_artifact = _raw_from_octets(
        payload["setup_evidence_raw_bytes"],
        name="setup_evidence_raw_bytes",
    )
    setup = verify_development_tls_setup_readback_evidence_bytes(
        setup_artifact,
        setup_trace_bytes=setup_trace,
        setup_trace_receipt=receipts[0],
        durable_receipt=receipts[1],
        artifact_ledger=ledger,
        prelaunch_authority=prelaunch,
        tls_plan_authority=plan,
        compiled_tls_binding=binding,
        server_identity=identity,
        port_binding_sha256=connection_binding,
        expected_run_id=chain.run_id,
        expected_scenario_pair_id=chain.scenario_pair_id,
        expected_arm_id=chain.arm_id,
    )
    capture_trace = _raw_from_octets(
        payload["capture_trace_raw_bytes"],
        name="capture_trace_raw_bytes",
    )
    arm_artifact = _raw_from_octets(
        payload["arm_evidence_raw_bytes"],
        name="arm_evidence_raw_bytes",
    )
    return verify_initial_state_record_bytes(
        arm_artifact,
        pre_first_step_capture_trace_bytes=capture_trace,
        pre_first_step_capture_trace_receipt=receipts[2],
        prelaunch_authority=prelaunch,
        tls_plan_authority=plan,
        tls_setup_evidence=setup,
        durable_receipt=receipts[3],
        expected_run_id=chain.run_id,
        expected_scenario_pair_id=chain.scenario_pair_id,
        expected_arm_id=chain.arm_id,
    )

@dataclass(frozen=True, slots=True)
class InitialStatePairFailClosedDecision:
    """A non-authorizing comparison result; real server provenance is absent."""

    event_evidence_sha256: str
    no_event_evidence_sha256: str
    bare_initial_state_record_bytes: bytes
    runtime_lock_artifact_sha256: str
    runtime_lock_payload_sha256: str
    event_execution_chain_sha256: str
    no_event_execution_chain_sha256: str
    missing_raw_obligations: tuple[str, ...]
    development_comparison_sha256: str
    status: str = REAL_SERVER_RECEIPT_CHAIN_STATUS
    evidence_role: str = DEVELOPMENT_EVIDENCE_ROLE

    def __post_init__(self) -> None:
        for name in (
            "event_evidence_sha256",
            "no_event_evidence_sha256",
            "runtime_lock_artifact_sha256",
            "runtime_lock_payload_sha256",
            "event_execution_chain_sha256",
            "no_event_execution_chain_sha256",
            "development_comparison_sha256",
        ):
            object.__setattr__(
                self,
                name,
                _sha256(getattr(self, name), name=name),
            )
        if type(self.bare_initial_state_record_bytes) is not bytes:
            raise TypeError("bare record must be exact bytes")
        if (
            type(self.missing_raw_obligations) is not tuple
            or not self.missing_raw_obligations
            or any(type(item) is not str for item in self.missing_raw_obligations)
        ):
            raise TypeError("missing_raw_obligations must be a nonempty tuple")
        if self.status != REAL_SERVER_RECEIPT_CHAIN_STATUS:
            raise ValueError("pair decision status must remain fail-closed")
        if self.evidence_role != DEVELOPMENT_EVIDENCE_ROLE:
            raise ValueError("pair evidence role must remain development-only")

    @property
    def first_step_action(self) -> str:
        return "HOLD"

    @property
    def research_execution_authorized(self) -> bool:
        return False


def verify_independent_initial_state_pair(
    event_evidence: object,
    no_event_evidence: object,
    *,
    event_prelaunch_authority: ValidatedPrelaunchAuthority,
    no_event_prelaunch_authority: ValidatedPrelaunchAuthority,
) -> InitialStatePairFailClosedDecision:
    """Reverify available bytes, then close because the full raw pair is absent."""

    event = full_reverify_initial_state_evidence(
        event_evidence,
        prelaunch_authority=event_prelaunch_authority,
    )
    no_event = full_reverify_initial_state_evidence(
        no_event_evidence,
        prelaunch_authority=no_event_prelaunch_authority,
    )
    if event.arm_id != "EVENT" or no_event.arm_id != "NO_EVENT":
        raise InitialStateEvidenceError(
            "pair arms must be exact EVENT and NO_EVENT"
        )
    if event.scenario_pair_id != no_event.scenario_pair_id:
        raise InitialStateEvidenceError("pair scenario IDs differ")
    if event.run_id == no_event.run_id:
        raise InitialStateEvidenceError("pair run IDs must be distinct")
    event_identity = event.tls_setup_evidence.server_identity
    no_event_identity = no_event.tls_setup_evidence.server_identity
    event_runtime_raw = event_identity.server_runtime_lock_raw_bytes
    no_event_runtime_raw = no_event_identity.server_runtime_lock_raw_bytes
    event_runtime = reverify_server_runtime_lock_raw_bytes(event_runtime_raw)
    no_event_runtime = reverify_server_runtime_lock_raw_bytes(no_event_runtime_raw)
    if event_runtime_raw != no_event_runtime_raw:
        raise InitialStateEvidenceError(
            "pair runtime lock raw bytes are not byte-identical"
        )
    if (
        event_runtime.artifact_sha256 != no_event_runtime.artifact_sha256
        or event_runtime.payload_sha256 != no_event_runtime.payload_sha256
    ):
        raise InitialStateEvidenceError("pair runtime lock digests differ")
    event_chain = reverify_development_execution_receipt_chain_bytes(
        event_identity.execution_receipt_chain_raw_bytes,
        server_runtime_lock_raw_bytes=event_runtime_raw,
    )
    no_event_chain = reverify_development_execution_receipt_chain_bytes(
        no_event_identity.execution_receipt_chain_raw_bytes,
        server_runtime_lock_raw_bytes=no_event_runtime_raw,
    )
    if (
        event_chain.raw_bytes == no_event_chain.raw_bytes
        or event_chain.launch_receipt_raw_bytes
        == no_event_chain.launch_receipt_raw_bytes
        or event_chain.connection_receipt_raw_bytes
        == no_event_chain.connection_receipt_raw_bytes
    ):
        raise InitialStateEvidenceError(
            "pair arms require distinct launch and connection receipt bytes"
        )
    if (
        event.initial_state_record_canonical_json_bytes
        != no_event.initial_state_record_canonical_json_bytes
    ):
        raise InitialStateEvidenceError("pair bare initial-state records differ")
    bare = event.initial_state_record_canonical_json_bytes
    missing = (
        "REAL_SERVER_SIGNED_PROCESS_SESSION_CONNECTION_RECEIPTS_RAW",
        "FULL_PRELAUNCH_AUTHORITY_ARTIFACT_AND_RECEIPT_RAW",
        "FULL_RUNTIME_OPTION_LOCK_AND_READBACK_ARTIFACT_RECEIPT_RAW",
        "FULL_COMPILED_NETWORK_ARTIFACT_AND_RECEIPT_RAW",
        "FULL_DEMAND_BEHAVIOUR_ARTIFACT_AND_RECEIPT_RAW",
        "FULL_DEMAND_ROUTE_ARTIFACT_AND_RECEIPT_RAW",
        "CROSS_ARM_DURABLE_LEDGER_RAW_FROM_REAL_SERVER",
    )
    payload = {
        "bare_initial_state_record_sha256": hashlib.sha256(bare).hexdigest(),
        "event_evidence_sha256": event.initial_state_evidence_sha256,
        "event_execution_chain_sha256": event_chain.chain_sha256,
        "evidence_role": DEVELOPMENT_EVIDENCE_ROLE,
        "missing_raw_obligations": list(missing),
        "no_event_evidence_sha256": no_event.initial_state_evidence_sha256,
        "no_event_execution_chain_sha256": no_event_chain.chain_sha256,
        "runtime_lock_artifact_sha256": event_runtime.artifact_sha256,
        "runtime_lock_payload_sha256": event_runtime.payload_sha256,
        "status": REAL_SERVER_RECEIPT_CHAIN_STATUS,
    }
    return InitialStatePairFailClosedDecision(
        event.initial_state_evidence_sha256,
        no_event.initial_state_evidence_sha256,
        bare,
        event_runtime.artifact_sha256,
        event_runtime.payload_sha256,
        event_chain.chain_sha256,
        no_event_chain.chain_sha256,
        missing,
        _canonical_digest(payload),
    )

def verify_independent_initial_state_pair_raw_bundles(
    event_bundle_raw: bytes,
    no_event_bundle_raw: bytes,
    *,
    event_prelaunch_authority: ValidatedPrelaunchAuthority,
    no_event_prelaunch_authority: ValidatedPrelaunchAuthority,
    event_tls_plan_authority: FrozenTLSPlanAuthority,
    no_event_tls_plan_authority: FrozenTLSPlanAuthority,
) -> InitialStatePairFailClosedDecision:
    """Consume both arms as raw bundles; completion still fails closed."""

    event = reverify_development_initial_state_raw_bundle_bytes(
        event_bundle_raw,
        prelaunch_authority=event_prelaunch_authority,
        tls_plan_authority=event_tls_plan_authority,
    )
    no_event = reverify_development_initial_state_raw_bundle_bytes(
        no_event_bundle_raw,
        prelaunch_authority=no_event_prelaunch_authority,
        tls_plan_authority=no_event_tls_plan_authority,
    )
    return verify_independent_initial_state_pair(
        event,
        no_event,
        event_prelaunch_authority=event_prelaunch_authority,
        no_event_prelaunch_authority=no_event_prelaunch_authority,
    )

__all__ = [
    "ARM_INITIAL_STATE_EVIDENCE_ARTIFACT_NAME",
    "ArtifactWriteReadback",
    "DurableArtifactReceipt",
    "DurableInitialStateArtifactWriter",
    "ExpectedTLSInitialState",
    "FROZEN_PROGRAM_IDS",
    "FROZEN_TLS_IDS",
    "FROZEN_TLS_OFFSETS_MS",
    "FROZEN_TLS_PHASE_DURATIONS_MS",
    "FROZEN_TLS_PHASE_STATES",
    "FrozenTLSPlanAuthority",
    "GETTER_SPECS",
    "GetterSpec",
    "INITIAL_STATE_ARTIFACT_NAME",
    "INITIAL_STATE_GETTER_CALL_COUNT",
    "INITIAL_STATE_GETTER_TRACE_RECORD_COUNT",
    "InitialStateArtifactDurabilityError",
    "InitialStateArtifactReceipt",
    "InitialStateEvidenceError",
    "InitialStatePort",
    "InitialStateRecord",
    "ObservedTLSSetupState",
    "PRE_FIRST_STEP_CAPTURE_TRACE_ARTIFACT_NAME",
    "TLSPhaseRecord",
    "TLSProgramRecord",
    "TLSSetupGateStatus",
    "TLSSetupReadbackEvidence",
    "TLS_SETUP_READBACK_EVIDENCE_ARTIFACT_NAME",
    "TLS_SETUP_TRACE_ARTIFACT_NAME",
    "TLS_SETUP_TRACE_CALL_COUNT",
    "TLS_SETUP_TRACE_RECORD_COUNT",
    "TheoreticalTLSInitialState",
    "ValidatedInitialStateEvidence",
    "build_tls_setup_readback_evidence",
    "canonical_initial_state_record_bytes",
    "canonical_tls_initial_state_preimage_bytes",
    "capture_initial_state_v05",
    "derive_theoretical_tls_states",
    "pre_first_step_capture_trace_genesis_sha256",
    "tls_setup_trace_genesis_sha256",
    "tls_setup_trace_specs",
    "verify_arm_initial_state_evidence_bytes",
    "verify_initial_state_record_bytes",
    "verify_tls_setup_readback_evidence_bytes",
    "CausalArtifactLedger",
    "CausalArtifactWriter",
    "CompiledTLSPlanBinding",
    "FROZEN_TLS_LITERAL_SHA256",
    "LedgerArtifactWriteResult",
    "LedgerReopenReadback",
    "LedgerWriteCloseFsyncAck",
    "ServerExecutionIdentity",
    "InitialStatePairFailClosedDecision",
    "build_compiled_tls_plan_binding",
    "create_initial_state_artifact_ledger",
    "execute_tls_setup_readback_v05",
    "frozen_tls_literal_payload",
    "frozen_tls_literal_sha256",
    "full_reverify_initial_state_evidence",
    "initial_state_ledger_genesis_sha256",
    "development_pre_first_step_capture_trace_genesis_sha256",
    "development_tls_setup_trace_genesis_sha256",
    "verify_independent_initial_state_pair",
    "verify_development_tls_setup_readback_evidence_bytes",
    "APPEND_ONLY_LEDGER_SCHEMA_VERSION",
    "DEVELOPMENT_EVIDENCE_ROLE",
    "DevelopmentExecutionReceiptChain",
    "OSAppendOnlyArtifactLedger",
    "OSInitialStateArtifactStore",
    "REAL_SERVER_RECEIPT_CHAIN_STATUS",
    "ReverifiedAppendOnlyLedger",
    "ReverifiedServerRuntimeLockRaw",
    "build_development_execution_receipt_chain_bytes",
    "development_initial_state_raw_bundle_bytes",
    "durable_artifact_receipt_raw_bytes",
    "reverify_append_only_ledger_bytes",
    "reverify_development_execution_receipt_chain_bytes",
    "reverify_development_initial_state_raw_bundle_bytes",
    "reverify_durable_artifact_receipt_raw_bytes",
    "reverify_server_runtime_lock_raw_bytes",
    "verify_independent_initial_state_pair_raw_bundles",
]
