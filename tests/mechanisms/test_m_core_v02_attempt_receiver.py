from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from test_m_core_v02_attempt_artifact import _attempt_fields
from test_m_core_v02_attempt_artifact import failed_artifact as failed_artifact
from test_m_core_v02_attempt_artifact import (
    failed_record_and_traceback as failed_record_and_traceback,
)
from test_m_core_v02_attempt_artifact import success_artifact as success_artifact
from test_m_core_v02_attempt_artifact import successful_record as successful_record

from cascade_pinn.mechanisms import m_core_v02_attempt_artifact as codec
from cascade_pinn.mechanisms import m_core_v02_attempt_receiver as subject
from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound
from cascade_pinn.mechanisms import m_core_v02_execution_attempt as attempt
from cascade_pinn.mechanisms import m_core_v02_execution_lifecycle as lifecycle
from scripts import inspect_m_core_attempt_artifact_v02 as inspector

ZERO_ON = "EXECUTION::G0::CANONICAL::EVENT::ZERO::MATCHED_RETURN_ON::FREE"
COMPLETION_RECEIPTS = {
    "host_completion_receipt_sha256": "a" * 64,
    "runtime_completion_receipt_sha256": "b" * 64,
}


@pytest.fixture(scope="module")
def execution_and_admission() -> tuple[
    bound.BoundQueuedMatchedExecution, lifecycle.AdmissionReceipt
]:
    fields = _attempt_fields(suffix="RECEIVER")
    parameters = {
        "restriction_structure_id": "PF0_CROSS_FIFO_NONE",
        "operating_point_id": "U_ON_0_800_DEMAND",
    }
    template = bound.construct_m_core_v02_bound_execution(ZERO_ON, **parameters, **fields)
    admission = lifecycle.construct_m_core_v02_admission_receipt(
        execution_scope=bound.SOFTWARE_VERIFICATION_FIXTURE,
        semantic_sha256=template.semantic_identity.content_sha256,
        admission_id="ADMISSION_RECEIVER",
        admission_request_sha256="c" * 64,
        **{
            name: value
            for name, value in fields.items()
            if name not in ("admission_receipt_sha256", "attempt_id")
        },
    )
    fields["admission_receipt_sha256"] = admission.content_sha256
    execution = bound.construct_m_core_v02_bound_execution(ZERO_ON, **parameters, **fields)
    return execution, admission


@pytest.fixture(scope="module")
def execution(
    execution_and_admission: tuple[bound.BoundQueuedMatchedExecution, lifecycle.AdmissionReceipt],
) -> bound.BoundQueuedMatchedExecution:
    return execution_and_admission[0]


@pytest.fixture(scope="module")
def admission(
    execution_and_admission: tuple[bound.BoundQueuedMatchedExecution, lifecycle.AdmissionReceipt],
) -> lifecycle.AdmissionReceipt:
    return execution_and_admission[1]


def _pending_lifecycle(
    execution: bound.BoundQueuedMatchedExecution,
    admission: lifecycle.AdmissionReceipt,
    record: attempt.BoundExecutionAttemptRecord,
    *,
    identity: bound.ExecutionAttemptIdentity | None = None,
    status: lifecycle.ModelRecordStatus | None = None,
    model_record_sha256: str | None = None,
    failure_category: lifecycle.FailureCategory | None = None,
) -> lifecycle.MCoreV02ExecutionLifecycleRecord:
    identity = execution.attempt_identity if identity is None else identity
    status = lifecycle.ModelRecordStatus(record.status.value) if status is None else status
    if status is lifecycle.ModelRecordStatus.FAILED and failure_category is None:
        failure_category = lifecycle.FailureCategory.NUMERICAL
    events = []
    for state in lifecycle.LifecycleState:
        evidence = "d" * 64
        if state is lifecycle.LifecycleState.ADMITTED:
            evidence = admission.content_sha256
        elif state is lifecycle.LifecycleState.MODEL_RECORD_READY:
            evidence = model_record_sha256 or record.attempt_artifact_sha256
        events.append(
            lifecycle.construct_m_core_v02_lifecycle_event(
                identity,
                state=state,
                evidence_sha256=evidence,
                previous_event=events[-1] if events else None,
                model_record_status=(
                    status if state is lifecycle.LifecycleState.MODEL_RECORD_READY else None
                ),
            )
        )
        if state is lifecycle.LifecycleState.MODEL_RECORD_READY:
            break
    return lifecycle.construct_m_core_v02_execution_lifecycle_record(
        admission_receipt=admission,
        attempt_identity=identity,
        events=tuple(events),
        disposition=lifecycle.LifecycleDisposition.MODEL_RECORD_READY,
        model_failure_category=failure_category,
        quarantine_state=(
            lifecycle.QuarantineState.QUARANTINED
            if failure_category is lifecycle.FailureCategory.NUMERICAL
            else lifecycle.QuarantineState.NOT_APPLICABLE
        ),
        receiver_persistence_state=lifecycle.ReceiverPersistenceState.PENDING,
    )


@pytest.fixture(scope="module")
def pending_success(
    execution: bound.BoundQueuedMatchedExecution,
    admission: lifecycle.AdmissionReceipt,
    successful_record: attempt.BoundExecutionAttemptRecord,
) -> lifecycle.MCoreV02ExecutionLifecycleRecord:
    return _pending_lifecycle(execution, admission, successful_record)


@pytest.fixture(scope="module")
def completed_success(
    tmp_path_factory: pytest.TempPathFactory,
    success_artifact: codec.MCoreV02AttemptArtifact,
    pending_success: lifecycle.MCoreV02ExecutionLifecycleRecord,
) -> subject.ReceivedMCoreV02Attempt:
    return subject.receive_m_core_v02_attempt_artifact(
        tmp_path_factory.mktemp("completed_receiver"),
        success_artifact.files,
        expected_lifecycle=pending_success,
        **COMPLETION_RECEIPTS,
    )


def test_success_persists_logs_and_reads_a_complete_lifecycle(
    completed_success: subject.ReceivedMCoreV02Attempt,
    pending_success: lifecycle.MCoreV02ExecutionLifecycleRecord,
    success_artifact: codec.MCoreV02AttemptArtifact,
    successful_record: attempt.BoundExecutionAttemptRecord,
) -> None:
    reopened = subject.read_completed_m_core_v02_attempt(
        completed_success.directory.parent,
        expected_lifecycle=pending_success,
    )
    assert reopened.artifact.record.status is attempt.ExecutionAttemptStatus.SUCCESS
    assert reopened.artifact.record.attempt_artifact_sha256 == (
        successful_record.attempt_artifact_sha256
    )
    assert reopened.artifact.stdout == success_artifact.files[codec.STDOUT_FILE]
    assert reopened.artifact.stderr == success_artifact.files[codec.STDERR_FILE]
    assert reopened.artifact.failure_traceback_utf8 is None
    assert reopened.lifecycle.disposition is lifecycle.LifecycleDisposition.RECEIVER_COMPLETE
    assert (
        reopened.lifecycle.receiver_persistence_state is lifecycle.ReceiverPersistenceState.COMPLETE
    )
    assert reopened.lifecycle.content_sha256 == completed_success.lifecycle.content_sha256
    assert reopened.lifecycle.events[:-1] == pending_success.events
    assert reopened.marker["formal_execution_authorized"] is False
    lifecycle.validate_m_core_v02_execution_lifecycle_record(reopened.lifecycle)


def test_numerical_failure_persists_traceback_prefix_and_quarantine(
    tmp_path: Path,
    execution: bound.BoundQueuedMatchedExecution,
    admission: lifecycle.AdmissionReceipt,
    failed_artifact: codec.MCoreV02AttemptArtifact,
    failed_record_and_traceback: tuple[attempt.BoundExecutionAttemptRecord, bytes],
) -> None:
    failed_record, traceback_bytes = failed_record_and_traceback
    pending = _pending_lifecycle(execution, admission, failed_record)
    subject.receive_m_core_v02_attempt_artifact(
        tmp_path, failed_artifact.files, expected_lifecycle=pending, **COMPLETION_RECEIPTS
    )
    reopened = subject.read_completed_m_core_v02_attempt(tmp_path, expected_lifecycle=pending)
    assert reopened.artifact.record.status is attempt.ExecutionAttemptStatus.FAILED
    assert reopened.artifact.record.completed_stage_ids == failed_record.completed_stage_ids
    assert reopened.artifact.record.successful_outcome is None
    assert reopened.artifact.record.scientific_result_payload_sha256 is None
    assert reopened.artifact.failure_traceback_utf8 == traceback_bytes
    assert reopened.artifact.stdout == failed_artifact.files[codec.STDOUT_FILE]
    assert reopened.artifact.stderr == failed_artifact.files[codec.STDERR_FILE]
    assert reopened.lifecycle.model_failure_category is lifecycle.FailureCategory.NUMERICAL
    assert reopened.lifecycle.quarantine_state is lifecycle.QuarantineState.QUARANTINED
    assert reopened.marker["original_failure_class"] == "NUMERICAL_FAILURE"


@pytest.mark.parametrize("mismatch", ["attempt", "status", "model_record"])
def test_wrong_expected_attempt_status_or_model_record_is_rejected(
    tmp_path: Path,
    mismatch: str,
    execution: bound.BoundQueuedMatchedExecution,
    admission: lifecycle.AdmissionReceipt,
    successful_record: attempt.BoundExecutionAttemptRecord,
    success_artifact: codec.MCoreV02AttemptArtifact,
) -> None:
    overrides = {}
    if mismatch == "attempt":
        fields = _attempt_fields(suffix="RECEIVER")
        fields["admission_receipt_sha256"] = admission.content_sha256
        fields["attempt_id"] = "ATTEMPT_DIFFERENT_RECEIVER"
        overrides["identity"] = bound.construct_m_core_v02_software_verification_attempt_identity(
            execution.semantic_identity, **fields
        )
    elif mismatch == "status":
        overrides["status"] = lifecycle.ModelRecordStatus.FAILED
    else:
        overrides["model_record_sha256"] = "e" * 64
    pending = _pending_lifecycle(execution, admission, successful_record, **overrides)
    with pytest.raises(subject.MCoreV02AttemptReceiverValidationError):
        subject.receive_m_core_v02_attempt_artifact(
            tmp_path, success_artifact.files, expected_lifecycle=pending, **COMPLETION_RECEIPTS
        )
    assert not tuple(tmp_path.rglob(subject.COMPLETION_MARKER_FILE))


@pytest.mark.parametrize("interrupted_file", [codec.ARRAY_BLOB_FILE, "receiver.complete.json.tmp"])
def test_interrupted_write_leaves_no_readable_completion_and_never_overwrites_partial(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    interrupted_file: str,
    success_artifact: codec.MCoreV02AttemptArtifact,
    pending_success: lifecycle.MCoreV02ExecutionLifecycleRecord,
) -> None:
    original_write = subject._write_file

    def interrupted_write(path: Path, payload: bytes) -> None:
        if path.name == interrupted_file:
            with path.open("xb") as stream:
                stream.write(payload[:7])
            raise OSError("software fixture: interrupted disk write")
        original_write(path, payload)

    with monkeypatch.context() as context:
        context.setattr(subject, "_write_file", interrupted_write)
        with pytest.raises(subject.MCoreV02AttemptReceiverPersistenceError):
            subject.receive_m_core_v02_attempt_artifact(
                tmp_path,
                success_artifact.files,
                expected_lifecycle=pending_success,
                **COMPLETION_RECEIPTS,
            )
    directory = tmp_path / pending_success.attempt_identity.content_sha256
    assert not (directory / subject.COMPLETION_MARKER_FILE).exists()
    partial_bytes = (directory / interrupted_file).read_bytes()
    with pytest.raises(subject.MCoreV02AttemptReceiverValidationError):
        subject.read_completed_m_core_v02_attempt(tmp_path, expected_lifecycle=pending_success)
    with pytest.raises(subject.MCoreV02AttemptReceiverPersistenceError):
        subject.receive_m_core_v02_attempt_artifact(
            tmp_path,
            success_artifact.files,
            expected_lifecycle=pending_success,
            **COMPLETION_RECEIPTS,
        )
    assert (directory / interrupted_file).read_bytes() == partial_bytes


def test_existing_completion_is_not_overwritten(
    completed_success: subject.ReceivedMCoreV02Attempt,
    success_artifact: codec.MCoreV02AttemptArtifact,
    pending_success: lifecycle.MCoreV02ExecutionLifecycleRecord,
) -> None:
    marker_path = completed_success.directory / subject.COMPLETION_MARKER_FILE
    previous = marker_path.read_bytes()
    with pytest.raises(subject.MCoreV02AttemptReceiverPersistenceError):
        subject.receive_m_core_v02_attempt_artifact(
            completed_success.directory.parent,
            success_artifact.files,
            expected_lifecycle=pending_success,
            **COMPLETION_RECEIPTS,
        )
    assert marker_path.read_bytes() == previous


@pytest.mark.parametrize("damage", ["missing_payload", "changed_payload", "broken_marker"])
def test_completed_reader_detects_incomplete_or_damaged_storage(
    tmp_path: Path,
    damage: str,
    completed_success: subject.ReceivedMCoreV02Attempt,
    pending_success: lifecycle.MCoreV02ExecutionLifecycleRecord,
) -> None:
    directory = tmp_path / completed_success.directory.name
    shutil.copytree(completed_success.directory, directory)
    stdout_path = directory / codec.STDOUT_FILE
    if damage == "missing_payload":
        stdout_path.unlink()
    elif damage == "changed_payload":
        stdout_path.write_bytes(b"incomplete copied output")
    else:
        (directory / subject.COMPLETION_MARKER_FILE).write_bytes(b'{"incomplete":')
    with pytest.raises(
        (
            subject.MCoreV02AttemptReceiverValidationError,
            subject.MCoreV02AttemptReceiverPersistenceError,
        )
    ):
        subject.read_completed_m_core_v02_attempt(tmp_path, expected_lifecycle=pending_success)


def test_resource_failure_is_preserved_as_internal_without_numerical_quarantine(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    execution: bound.BoundQueuedMatchedExecution,
    admission: lifecycle.AdmissionReceipt,
) -> None:
    captured = {}

    def resource_failure(stage_id: str, operation: object) -> object:
        assert stage_id == attempt.STAGE_ORDER[0]
        raise OSError("software fixture: insufficient worker memory")

    with monkeypatch.context() as context:
        context.setattr(attempt, "_execute_stage", resource_failure)
        record = attempt.run_m_core_v02_execution_attempt(
            execution,
            failure_traceback_sink=lambda raw: captured.__setitem__("traceback", raw),
        )
    assert record.failure_evidence is not None
    assert (
        record.failure_evidence.failure_class
        is attempt.ExecutionAttemptFailureClass.RESOURCE_FAILURE
    )
    artifact = codec.encode_m_core_v02_attempt_artifact(
        execution,
        record,
        stdout=b"resource stdout",
        stderr=b"resource stderr",
        failure_traceback_utf8=captured["traceback"],
        failure_traceback_na_reason=None,
    )
    pending = _pending_lifecycle(
        execution, admission, record, failure_category=lifecycle.FailureCategory.INTERNAL
    )
    received = subject.receive_m_core_v02_attempt_artifact(
        tmp_path, artifact.files, expected_lifecycle=pending, **COMPLETION_RECEIPTS
    )
    assert received.marker["original_failure_class"] == "RESOURCE_FAILURE"
    assert received.lifecycle.model_failure_category is lifecycle.FailureCategory.INTERNAL
    assert received.lifecycle.quarantine_state is lifecycle.QuarantineState.NOT_APPLICABLE
    assert received.artifact.failure_traceback_utf8 == captured["traceback"]


def test_receiver_configuration_keeps_formal_research_execution_held(
    completed_success: subject.ReceivedMCoreV02Attempt,
) -> None:
    config_path = (
        Path(__file__).resolve().parents[2] / "configs/mechanisms/m_core_v02_attempt_receiver.json"
    )
    configuration = json.loads(config_path.read_text(encoding="utf-8"))
    assert configuration["formal_execution_authorized"] is False
    assert completed_success.marker["formal_execution_authorized"] is False
    assert (
        completed_success.artifact.execution.execution_scope == bound.SOFTWARE_VERIFICATION_FIXTURE
    )


def test_server_inspector_reads_real_worker_artifact_and_returns_only_small_metadata(
    tmp_path: Path,
    failed_artifact: codec.MCoreV02AttemptArtifact,
    failed_record_and_traceback: tuple[attempt.BoundExecutionAttemptRecord, bytes],
) -> None:
    record, traceback_bytes = failed_record_and_traceback
    worker_directory = tmp_path / "worker"
    codec.write_m_core_v02_attempt_artifact(worker_directory, failed_artifact)
    summary = inspector.inspect_attempt(
        worker_directory, expected_attempt_identity=record.attempt_identity.content_sha256
    )
    assert summary["artifact_validation"] == "PASS"
    assert summary["model_status"] == "FAILED"
    assert summary["stdout_bytes"] == len(failed_artifact.files[codec.STDOUT_FILE])
    assert summary["stderr_bytes"] == len(failed_artifact.files[codec.STDERR_FILE])
    assert summary["traceback_bytes"] == len(traceback_bytes)
    assert summary["failure"]["failure_class"] == "NUMERICAL_FAILURE"
    compact = json.dumps(summary, separators=(",", ":"))
    assert len(compact.encode("utf-8")) < 4096
    assert "arrays" not in compact
    assert "densities" not in compact
    assert "failed stdout" not in compact
    assert "failed stderr" not in compact
