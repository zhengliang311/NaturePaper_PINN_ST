"""Fail-closed prelaunch evidence for the T2 road-traffic SUMO study.

This module only reads frozen SUMO runtime options and two road-lane baselines.
It never starts SUMO, advances simulation time, or mutates road-traffic state.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Protocol

from .event_adapter import (
    DurableTraceSink,
    ExecutionTraceJournal,
    ExecutionTraceRecord,
    TraceFlushAck,
    TraceRecordType,
    TraciCallKind,
    TraciTransactionExecutor,
)
from .mapping_bundle import (
    EVENT_LANE_IDS,
    EventLaneBaselineRecord,
    MappingBaselineBundle,
    build_mapping_baseline_bundle,
)
from .runtime_options import (
    FROZEN_RUNTIME_OPTIONS,
    RuntimeOptionEvidence,
    RuntimeOptionFlushReceipt,
    RuntimeOptionReadback,
    ValidatedRuntimeOptionEvidence,
    option_lock_sha256,
    validate_durable_runtime_option_evidence,
)


RUNTIME_OPTION_ARTIFACT_NAME = "runtime_option_readback.json"
BASELINE_ARTIFACT_NAME = "baseline_state_binding.json"
TRACE_ARTIFACT_NAME = "prelaunch_traci_trace.jsonl"
PRELAUNCH_CALL_COUNT = 15
PRELAUNCH_TRACE_RECORD_COUNT = 30

_ARTIFACT_NAMES = frozenset(
    {
        RUNTIME_OPTION_ARTIFACT_NAME,
        BASELINE_ARTIFACT_NAME,
        TRACE_ARTIFACT_NAME,
    }
)


def _sha256(value: object, *, name: str) -> str:
    if type(value) is not str or len(value) != 64:
        raise ValueError(f"{name} must be lowercase SHA-256 hexadecimal")
    if any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"{name} must be lowercase SHA-256 hexadecimal")
    return value


def _positive_int(value: object, *, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact int")
    if value <= 0:
        raise ValueError(f"{name} must be strictly positive")
    return value


def _canonical_json(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("ascii")


def _runtime_artifact(evidence: RuntimeOptionEvidence) -> bytes:
    payload = {
        "records": [record.payload() for record in evidence.records],
        "runtime_option_lock_sha256": option_lock_sha256(),
    }
    artifact = _canonical_json(payload)
    if hashlib.sha256(artifact).hexdigest() != evidence.readback_sha256:
        raise AssertionError("runtime-option artifact semantics drifted")
    return artifact


@dataclass(frozen=True, slots=True)
class PrelaunchArtifactReceipt:
    """Exact acknowledgement for one closed, durably retained artifact."""

    artifact_name: str
    relative_path: str
    byte_count: int
    record_count: int
    sha256: str
    acknowledged: bool
    closed: bool

    def __post_init__(self) -> None:
        if type(self.artifact_name) is not str:
            raise TypeError("artifact_name must be an exact str")
        if self.artifact_name not in _ARTIFACT_NAMES:
            raise ValueError("artifact_name is not a frozen prelaunch artifact")
        if type(self.relative_path) is not str:
            raise TypeError("relative_path must be an exact str")
        if self.relative_path != self.artifact_name:
            raise ValueError("relative_path must equal the frozen artifact name")
        _positive_int(self.byte_count, name="byte_count")
        _positive_int(self.record_count, name="record_count")
        _sha256(self.sha256, name="sha256")
        if type(self.acknowledged) is not bool or type(self.closed) is not bool:
            raise TypeError("acknowledged and closed must be exact bool values")


class DurablePrelaunchArtifactWriter(Protocol):
    def write_and_close(
        self,
        *,
        artifact_name: str,
        relative_path: str,
        artifact: bytes,
        record_count: int,
    ) -> PrelaunchArtifactReceipt: ...


class PrelaunchTraciPort(Protocol):
    def get_option(self, option_name: str) -> str: ...

    def get_allowed(self, lane_id: str) -> tuple[str, ...]: ...

    def get_disallowed(self, lane_id: str) -> tuple[str, ...]: ...

    def get_max_speed(self, lane_id: str) -> float: ...


class PrelaunchEvidenceError(RuntimeError):
    """Raised when prelaunch authority cannot be established fail-closed."""


class _RetainingTraceSink:
    def __init__(self, downstream: DurableTraceSink) -> None:
        if not callable(getattr(downstream, "append_and_flush", None)):
            raise TypeError("trace_sink must provide append_and_flush")
        self._downstream = downstream
        self.records: list[ExecutionTraceRecord] = []

    def append_and_flush(self, record: ExecutionTraceRecord) -> TraceFlushAck:
        ack = self._downstream.append_and_flush(record)
        self.records.append(record)
        return ack

    @property
    def artifact(self) -> bytes:
        return b"".join(record.canonical_line_bytes for record in self.records)


def _validate_artifact_receipt(
    receipt: object,
    *,
    artifact_name: str,
    artifact: bytes,
    record_count: int,
) -> PrelaunchArtifactReceipt:
    if type(receipt) is not PrelaunchArtifactReceipt:
        raise PrelaunchEvidenceError("writer returned a non-exact artifact receipt")
    expected_sha = hashlib.sha256(artifact).hexdigest()
    if (
        receipt.artifact_name != artifact_name
        or receipt.relative_path != artifact_name
        or receipt.byte_count != len(artifact)
        or receipt.record_count != record_count
        or receipt.sha256 != expected_sha
        or not receipt.acknowledged
        or not receipt.closed
    ):
        raise PrelaunchEvidenceError("artifact receipt does not bind exact closed bytes")
    return receipt


def _write_artifact(
    writer: DurablePrelaunchArtifactWriter,
    *,
    artifact_name: str,
    artifact: bytes,
    record_count: int,
) -> PrelaunchArtifactReceipt:
    if not callable(getattr(writer, "write_and_close", None)):
        raise TypeError("artifact_writer must provide write_and_close")
    try:
        receipt = writer.write_and_close(
            artifact_name=artifact_name,
            relative_path=artifact_name,
            artifact=artifact,
            record_count=record_count,
        )
    except Exception as error:
        raise PrelaunchEvidenceError("artifact write/close raised") from error
    return _validate_artifact_receipt(
        receipt,
        artifact_name=artifact_name,
        artifact=artifact,
        record_count=record_count,
    )


def _validate_trace(
    artifact: bytes,
    *,
    contract_sha256: str,
    record_count: int,
    head_sha256: str,
) -> None:
    if artifact.startswith(b"\xef\xbb\xbf") or b"\r" in artifact:
        raise ValueError("trace must be UTF-8/LF without BOM or CR")
    lines = artifact.splitlines(keepends=True)
    if len(lines) != record_count or not lines or any(
        not line.endswith(b"\n") for line in lines
    ):
        raise ValueError("trace line count or LF framing is invalid")
    previous = contract_sha256
    operation_ids: list[str] = []
    for sequence, line in enumerate(lines):
        try:
            payload = json.loads(line.decode("ascii"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("trace line is not canonical ASCII JSON") from error
        if type(payload) is not dict:
            raise ValueError("trace line must encode an object")
        expected_keys = {
            "canonical_payload_json",
            "execution_trace_schema",
            "normalized_time_ms",
            "previous_record_sha256",
            "record_sha256",
            "record_type",
            "template_operation_id",
            "trace_sequence",
        }
        if set(payload) != expected_keys:
            raise ValueError("trace line has missing or extra fields")
        try:
            record_type = TraceRecordType(payload["record_type"])
        except (TypeError, ValueError) as error:
            raise ValueError("trace record type is invalid") from error
        if record_type not in {
            TraceRecordType.CALL_INTENT,
            TraceRecordType.CALL_RECEIPT,
        }:
            raise ValueError("prelaunch trace contains a non-call record")
        record = ExecutionTraceRecord(
            trace_sequence=payload["trace_sequence"],
            previous_record_sha256=payload["previous_record_sha256"],
            record_type=record_type,
            normalized_time_ms=payload["normalized_time_ms"],
            template_operation_id=payload["template_operation_id"],
            canonical_payload_json=payload["canonical_payload_json"],
        )
        if record.trace_sequence != sequence:
            raise ValueError("trace sequence is not contiguous")
        if record.previous_record_sha256 != previous:
            raise ValueError("trace hash chain is discontinuous")
        if record.canonical_line_bytes != line:
            raise ValueError("trace line is noncanonical or has a forged hash")
        expected_type = (
            TraceRecordType.CALL_INTENT
            if sequence % 2 == 0
            else TraceRecordType.CALL_RECEIPT
        )
        if record.record_type is not expected_type:
            raise ValueError("trace call records do not alternate intent/receipt")
        operation_ids.append(record.template_operation_id)
        previous = record.record_sha256
    if any(
        operation_ids[index] != operation_ids[index + 1]
        for index in range(0, record_count, 2)
    ):
        raise ValueError("each receipt must share its intent operation id")
    if previous != head_sha256:
        raise ValueError("trace head does not match exact retained records")


@dataclass(frozen=True, slots=True)
class ValidatedPrelaunchAuthority:
    """Immutable authority consumed directly by adapter-plan construction."""

    contract_sha256: str
    runtime_option_evidence: ValidatedRuntimeOptionEvidence
    mapping_bundle: MappingBaselineBundle
    runtime_option_artifact: bytes
    runtime_option_artifact_receipt: PrelaunchArtifactReceipt
    baseline_artifact: bytes
    baseline_artifact_receipt: PrelaunchArtifactReceipt
    trace_record_count: int
    trace_head_sha256: str
    trace_artifact: bytes
    trace_artifact_receipt: PrelaunchArtifactReceipt

    def __post_init__(self) -> None:
        contract = _sha256(self.contract_sha256, name="contract_sha256")
        if type(self.runtime_option_evidence) is not ValidatedRuntimeOptionEvidence:
            raise TypeError("runtime_option_evidence has the wrong exact type")
        if type(self.mapping_bundle) is not MappingBaselineBundle:
            raise TypeError("mapping_bundle has the wrong exact type")
        if type(self.runtime_option_artifact) is not bytes:
            raise TypeError("runtime_option_artifact must be exact bytes")
        expected_runtime = _runtime_artifact(
            self.runtime_option_evidence.evidence
        )
        if self.runtime_option_artifact != expected_runtime:
            raise ValueError("runtime-option artifact differs from evidence")
        _validate_artifact_receipt(
            self.runtime_option_artifact_receipt,
            artifact_name=RUNTIME_OPTION_ARTIFACT_NAME,
            artifact=self.runtime_option_artifact,
            record_count=len(self.runtime_option_evidence.evidence.records),
        )
        if type(self.baseline_artifact) is not bytes:
            raise TypeError("baseline_artifact must be exact bytes")
        if self.baseline_artifact != self.mapping_bundle.canonical_json_bytes():
            raise ValueError("baseline artifact differs from the mapping bundle")
        _validate_artifact_receipt(
            self.baseline_artifact_receipt,
            artifact_name=BASELINE_ARTIFACT_NAME,
            artifact=self.baseline_artifact,
            record_count=len(self.mapping_bundle.event_lane_baseline_records),
        )
        count = _positive_int(self.trace_record_count, name="trace_record_count")
        if count != PRELAUNCH_TRACE_RECORD_COUNT:
            raise ValueError("prelaunch trace must contain exactly 30 records")
        head = _sha256(self.trace_head_sha256, name="trace_head_sha256")
        if type(self.trace_artifact) is not bytes:
            raise TypeError("trace_artifact must be exact bytes")
        _validate_trace(
            self.trace_artifact,
            contract_sha256=contract,
            record_count=count,
            head_sha256=head,
        )
        _validate_artifact_receipt(
            self.trace_artifact_receipt,
            artifact_name=TRACE_ARTIFACT_NAME,
            artifact=self.trace_artifact,
            record_count=count,
        )


    @property
    def prelaunch_traci_trace_record_count(self) -> int:
        return self.trace_record_count

    @property
    def prelaunch_traci_trace_head_sha256(self) -> str:
        return self.trace_head_sha256


def _strict_string_tuple(value: object, *, name: str) -> tuple[str, ...]:
    if type(value) is not tuple:
        raise TypeError(f"{name} must be an exact tuple")
    if any(type(item) is not str for item in value):
        raise TypeError(f"{name} must contain exact strings")
    return value


def capture_prelaunch_authority(
    port: PrelaunchTraciPort,
    *,
    trace_sink: DurableTraceSink,
    artifact_writer: DurablePrelaunchArtifactWriter,
    contract_sha256: str,
    compiled_network_xml: bytes,
    netconvert_version: str,
) -> ValidatedPrelaunchAuthority:
    """Capture the frozen 15-call prelaunch sequence with no call retry."""

    contract = _sha256(contract_sha256, name="contract_sha256")
    retaining_sink = _RetainingTraceSink(trace_sink)
    journal = ExecutionTraceJournal(retaining_sink, genesis_sha256=contract)
    executor = TraciTransactionExecutor(journal)

    option_records = []
    for index, spec in enumerate(FROZEN_RUNTIME_OPTIONS, start=1):
        receipt = executor.invoke(
            kind=TraciCallKind.GETTER,
            normalized_time_ms=0,
            template_operation_id=f"PRELAUNCH_OPTION_{index:02d}",
            fully_resolved_method="traci.simulation.getOption",
            resolved_arguments={"option_name": spec.option_name},
            call=lambda spec=spec: port.get_option(spec.option_name),
        )
        if type(receipt.raw_return) is not str:
            executor.mark_indeterminate()
            raise PrelaunchEvidenceError(
                "runtime option readback must be an exact str"
            )
        option_records.append(RuntimeOptionReadback(spec, receipt.raw_return))

    raw_evidence = RuntimeOptionEvidence(tuple(option_records))
    runtime_artifact = _runtime_artifact(raw_evidence)
    runtime_ack = _write_artifact(
        artifact_writer,
        artifact_name=RUNTIME_OPTION_ARTIFACT_NAME,
        artifact=runtime_artifact,
        record_count=len(raw_evidence.records),
    )
    runtime_receipt = RuntimeOptionFlushReceipt(
        artifact_name=RUNTIME_OPTION_ARTIFACT_NAME,
        record_count=len(raw_evidence.records),
        option_lock_sha256=option_lock_sha256(),
        readback_sha256=raw_evidence.readback_sha256,
        flush_sequence=1,
        acknowledged=runtime_ack.acknowledged,
        closed=runtime_ack.closed,
    )
    runtime_evidence = validate_durable_runtime_option_evidence(
        raw_evidence,
        runtime_receipt,
    )

    baselines = []
    operation_index = len(FROZEN_RUNTIME_OPTIONS)
    for lane_id in EVENT_LANE_IDS:
        operation_index += 1
        allowed = executor.invoke(
            kind=TraciCallKind.GETTER,
            normalized_time_ms=0,
            template_operation_id=f"PRELAUNCH_LANE_{operation_index:02d}",
            fully_resolved_method="traci.lane.getAllowed",
            resolved_arguments={"lane_id": lane_id},
            call=lambda lane_id=lane_id: port.get_allowed(lane_id),
        ).raw_return
        try:
            allowed_tuple = _strict_string_tuple(allowed, name="allowed")
        except (TypeError, ValueError):
            executor.mark_indeterminate()
            raise

        operation_index += 1
        disallowed = executor.invoke(
            kind=TraciCallKind.GETTER,
            normalized_time_ms=0,
            template_operation_id=f"PRELAUNCH_LANE_{operation_index:02d}",
            fully_resolved_method="traci.lane.getDisallowed",
            resolved_arguments={"lane_id": lane_id},
            call=lambda lane_id=lane_id: port.get_disallowed(lane_id),
        ).raw_return
        try:
            disallowed_tuple = _strict_string_tuple(
                disallowed,
                name="disallowed",
            )
        except (TypeError, ValueError):
            executor.mark_indeterminate()
            raise

        operation_index += 1
        max_speed = executor.invoke(
            kind=TraciCallKind.GETTER,
            normalized_time_ms=0,
            template_operation_id=f"PRELAUNCH_LANE_{operation_index:02d}",
            fully_resolved_method="traci.lane.getMaxSpeed",
            resolved_arguments={"lane_id": lane_id},
            call=lambda lane_id=lane_id: port.get_max_speed(lane_id),
        ).raw_return
        if type(max_speed) is not float:
            executor.mark_indeterminate()
            raise TypeError("max speed readback must be an exact float")
        if not math.isfinite(max_speed) or max_speed <= 0.0:
            executor.mark_indeterminate()
            raise ValueError("max speed readback must be finite and positive")
        baselines.append(
            EventLaneBaselineRecord(
                lane_id,
                allowed_tuple,
                disallowed_tuple,
                max_speed,
            )
        )

    if journal.record_count != PRELAUNCH_TRACE_RECORD_COUNT:
        raise AssertionError("frozen prelaunch call count drifted")
    mapping_bundle = build_mapping_baseline_bundle(
        compiled_network_xml=compiled_network_xml,
        netconvert_version=netconvert_version,
        event_lane_baseline_records=tuple(baselines),
    )
    baseline_artifact = mapping_bundle.canonical_json_bytes()
    baseline_ack = _write_artifact(
        artifact_writer,
        artifact_name=BASELINE_ARTIFACT_NAME,
        artifact=baseline_artifact,
        record_count=len(baselines),
    )
    trace_artifact = retaining_sink.artifact
    _validate_trace(
        trace_artifact,
        contract_sha256=contract,
        record_count=journal.record_count,
        head_sha256=journal.head_sha256,
    )
    trace_ack = _write_artifact(
        artifact_writer,
        artifact_name=TRACE_ARTIFACT_NAME,
        artifact=trace_artifact,
        record_count=journal.record_count,
    )
    return ValidatedPrelaunchAuthority(
        contract,
        runtime_evidence,
        mapping_bundle,
        runtime_artifact,
        runtime_ack,
        baseline_artifact,
        baseline_ack,
        journal.record_count,
        journal.head_sha256,
        trace_artifact,
        trace_ack,
    )
