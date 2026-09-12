"""Receive validated M-Core attempt files in a cooperating operator's directory.

Each attempt owns an exclusively created directory. Files are checked against
the expected model record, written and read back before an atomic completion
marker is published. Interrupted writes remain partial and are never returned
by the completed-attempt reader.

Limitations: this is a software fixture; formal research execution and
power-loss durability qualification remain pending.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from cascade_pinn.mechanisms import m_core_v02_attempt_artifact as codec
from cascade_pinn.mechanisms import m_core_v02_execution_attempt as attempt
from cascade_pinn.mechanisms import m_core_v02_execution_lifecycle as lifecycle

COMPLETION_MARKER_FILE = "receiver.complete.json"
FORMAL_EXECUTION_AUTHORIZED = False
_TEMP_MARKER_FILE = COMPLETION_MARKER_FILE + ".tmp"
_PAYLOAD_FILES = (
    codec.ATTEMPT_METADATA_FILE,
    codec.ARRAY_BLOB_FILE,
    codec.STDOUT_FILE,
    codec.STDERR_FILE,
    codec.WORKER_MANIFEST_FILE,
)
_FAILURE_CATEGORY = {
    attempt.ExecutionAttemptFailureClass.CONFIGURATION_FAILURE: (
        lifecycle.FailureCategory.CONFIGURATION
    ),
    attempt.ExecutionAttemptFailureClass.VALIDATION_FAILURE: lifecycle.FailureCategory.VALIDATION,
    attempt.ExecutionAttemptFailureClass.NUMERICAL_FAILURE: lifecycle.FailureCategory.NUMERICAL,
    attempt.ExecutionAttemptFailureClass.RESOURCE_FAILURE: lifecycle.FailureCategory.INTERNAL,
    attempt.ExecutionAttemptFailureClass.INTERNAL_FAILURE: lifecycle.FailureCategory.INTERNAL,
}


class MCoreV02AttemptReceiverValidationError(ValueError):
    """The artifact or completion marker disagrees with the expected attempt."""


class MCoreV02AttemptReceiverPersistenceError(OSError):
    """The attempt could not be saved; any created directory remains partial."""


@dataclass(frozen=True, slots=True)
class ReceivedMCoreV02Attempt:
    directory: Path
    artifact: codec.DecodedMCoreV02AttemptArtifact
    lifecycle: lifecycle.MCoreV02ExecutionLifecycleRecord
    marker: Mapping[str, object]


def _json_bytes(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode("utf-8")


def _validate_expected(expected: lifecycle.MCoreV02ExecutionLifecycleRecord) -> None:
    lifecycle.validate_m_core_v02_execution_lifecycle_record(expected)
    if expected.disposition is not lifecycle.LifecycleDisposition.MODEL_RECORD_READY:
        raise MCoreV02AttemptReceiverValidationError(
            "expected lifecycle must be MODEL_RECORD_READY"
        )


def _check_binding(
    decoded: codec.DecodedMCoreV02AttemptArtifact,
    expected: lifecycle.MCoreV02ExecutionLifecycleRecord,
) -> None:
    record = decoded.record
    event = expected.events[-1]
    if (
        record.attempt_identity.content_sha256 != expected.attempt_identity.content_sha256
        or record.semantic_identity.content_sha256 != expected.attempt_identity.semantic_sha256
        or record.attempt_artifact_sha256 != event.evidence_sha256
        or record.status.value != event.model_record_status.value
    ):
        raise MCoreV02AttemptReceiverValidationError(
            "worker artifact does not match expected attempt, semantic identity, "
            "model record or status"
        )
    failure = record.failure_evidence
    category = None if failure is None else _FAILURE_CATEGORY[failure.failure_class]
    if category is not expected.model_failure_category:
        raise MCoreV02AttemptReceiverValidationError(
            "worker failure class does not match expected lifecycle category"
        )


def _complete(
    decoded: codec.DecodedMCoreV02AttemptArtifact,
    expected: lifecycle.MCoreV02ExecutionLifecycleRecord,
    *,
    host_completion_receipt_sha256: str,
    runtime_completion_receipt_sha256: str,
) -> tuple[lifecycle.MCoreV02ExecutionLifecycleRecord, dict[str, object]]:
    record = decoded.record
    # This single new digest is required by the existing lifecycle interface.
    # Payload-file digests are reused from the already validated worker manifest.
    receipt = {
        "model_record_ready_lifecycle_sha256": expected.content_sha256,
        "worker_files": [dict(item) for item in decoded.worker_manifest["files"]],
        "formal_execution_authorized": FORMAL_EXECUTION_AUTHORIZED,
    }
    receipt_sha = hashlib.sha256(_json_bytes(receipt)).hexdigest()
    completion = lifecycle.construct_m_core_v02_post_result_completion_evidence(
        expected.attempt_identity,
        expected.events[-1],
        event_predecessor_chain=expected.events[:-1],
        host_completion_receipt_sha256=host_completion_receipt_sha256,
        runtime_completion_receipt_sha256=runtime_completion_receipt_sha256,
        receiver_validation_receipt_sha256=receipt_sha,
    )
    event = lifecycle.construct_m_core_v02_lifecycle_event(
        expected.attempt_identity,
        state=lifecycle.LifecycleState.RECEIVER_COMPLETE,
        evidence_sha256=completion.content_sha256,
        previous_event=expected.events[-1],
    )
    completed = lifecycle.construct_m_core_v02_execution_lifecycle_record(
        admission_receipt=expected.admission_receipt,
        attempt_identity=expected.attempt_identity,
        events=(*expected.events, event),
        disposition=lifecycle.LifecycleDisposition.RECEIVER_COMPLETE,
        model_failure_category=expected.model_failure_category,
        quarantine_state=expected.quarantine_state,
        completion_evidence=completion,
        receiver_persistence_state=lifecycle.ReceiverPersistenceState.COMPLETE,
    )
    failure = record.failure_evidence
    marker = {
        "attempt_identity_sha256": record.attempt_identity.content_sha256,
        "semantic_sha256": record.semantic_identity.content_sha256,
        "model_record_artifact_sha256": record.attempt_artifact_sha256,
        "model_record_status": record.status.value,
        "original_failure_class": None if failure is None else failure.failure_class.value,
        "model_failure_category": (
            None
            if expected.model_failure_category is None
            else expected.model_failure_category.value
        ),
        "quarantine_state": expected.quarantine_state.value,
        "host_completion_receipt_sha256": host_completion_receipt_sha256,
        "runtime_completion_receipt_sha256": runtime_completion_receipt_sha256,
        "receiver_validation_receipt": receipt,
        "receiver_validation_receipt_sha256": receipt_sha,
        "post_result_completion_evidence_sha256": completion.content_sha256,
        "receiver_complete_event_sha256": event.content_sha256,
        "complete_lifecycle_record_sha256": completed.content_sha256,
        "formal_execution_authorized": FORMAL_EXECUTION_AUTHORIZED,
    }
    return completed, marker


def _write_file(path: Path, payload: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def receive_m_core_v02_attempt_artifact(
    receiver_root: str | Path,
    files: Mapping[str, bytes],
    *,
    expected_lifecycle: lifecycle.MCoreV02ExecutionLifecycleRecord,
    host_completion_receipt_sha256: str,
    runtime_completion_receipt_sha256: str,
) -> ReceivedMCoreV02Attempt:
    """Save one attempt without overwrite and publish completion after readback.

    ``expected_lifecycle`` is the scheduler's MODEL_RECORD_READY record. An I/O
    error leaves its new directory in place for inspection; another receive at
    that attempt identity is rejected rather than replacing the partial files.
    """

    try:
        _validate_expected(expected_lifecycle)
        decoded = codec.decode_m_core_v02_attempt_artifact(files)
        _check_binding(decoded, expected_lifecycle)
        completed, marker = _complete(
            decoded,
            expected_lifecycle,
            host_completion_receipt_sha256=host_completion_receipt_sha256,
            runtime_completion_receipt_sha256=runtime_completion_receipt_sha256,
        )
    except (ValueError, TypeError) as exc:
        raise MCoreV02AttemptReceiverValidationError(str(exc)) from exc

    directory = Path(receiver_root).resolve() / decoded.record.attempt_identity.content_sha256
    try:
        directory.parent.mkdir(parents=True, exist_ok=True)
        directory.mkdir()  # Exclusive ownership is also the no-overwrite rule.
        for name, payload in files.items():
            _write_file(directory / name, payload)
        for name, payload in files.items():
            if (directory / name).read_bytes() != payload:
                raise OSError(f"persisted bytes differ from validated input: {name}")
        temporary_marker = directory / _TEMP_MARKER_FILE
        _write_file(temporary_marker, _json_bytes(marker))
        os.rename(temporary_marker, directory / COMPLETION_MARKER_FILE)
    except OSError as exc:
        raise MCoreV02AttemptReceiverPersistenceError(
            f"attempt was not published by this receive; files retained at {directory}: {exc}"
        ) from exc
    return ReceivedMCoreV02Attempt(directory, decoded, completed, MappingProxyType(marker))


def read_completed_m_core_v02_attempt(
    receiver_root: str | Path,
    *,
    expected_lifecycle: lifecycle.MCoreV02ExecutionLifecycleRecord,
) -> ReceivedMCoreV02Attempt:
    """Read only an attempt whose persisted bytes reproduce its completion marker."""

    try:
        _validate_expected(expected_lifecycle)
        directory = (
            Path(receiver_root).resolve() / expected_lifecycle.attempt_identity.content_sha256
        )
        marker_bytes = (directory / COMPLETION_MARKER_FILE).read_bytes()
        marker = json.loads(marker_bytes)
        if type(marker) is not dict:
            raise ValueError("completion marker must be a JSON object")
        names = _PAYLOAD_FILES
        if expected_lifecycle.events[-1].model_record_status is lifecycle.ModelRecordStatus.FAILED:
            names = (*names, codec.FAILURE_TRACEBACK_FILE)
        files = {name: (directory / name).read_bytes() for name in names}
        decoded = codec.decode_m_core_v02_attempt_artifact(files)
        _check_binding(decoded, expected_lifecycle)
        completed, reconstructed = _complete(
            decoded,
            expected_lifecycle,
            host_completion_receipt_sha256=marker["host_completion_receipt_sha256"],
            runtime_completion_receipt_sha256=marker["runtime_completion_receipt_sha256"],
        )
        if marker_bytes != _json_bytes(reconstructed):
            raise ValueError(
                "completion marker differs from the reconstructed artifact and lifecycle"
            )
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise MCoreV02AttemptReceiverValidationError(
            f"attempt is not a readable completed record: {exc}"
        ) from exc
    return ReceivedMCoreV02Attempt(directory, decoded, completed, MappingProxyType(reconstructed))
