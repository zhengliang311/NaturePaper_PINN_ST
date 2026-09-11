from __future__ import annotations

import ast
import hashlib
import json
from dataclasses import FrozenInstanceError, fields, replace
from pathlib import Path
from types import MappingProxyType, SimpleNamespace

import pytest

from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound
from cascade_pinn.mechanisms import m_core_v02_execution_lifecycle as subject


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _canonical_sha(value: object) -> str:
    raw = (
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _admission_and_identity(
    tag: str,
    *,
    semantic_sha256: str | None = None,
    scheduled_repeat_id: str = "SCHEDULED_REPEAT_0001",
    host_role: str = "CPU_WORKER",
) -> tuple[subject.AdmissionReceipt, bound.ExecutionAttemptIdentity]:
    semantic = semantic_sha256 or _digest("shared-scientific-semantic")
    admission = subject.construct_m_core_v02_admission_receipt(
        execution_scope=bound.SOFTWARE_VERIFICATION_FIXTURE,
        semantic_sha256=semantic,
        implementation_id="M_CORE_V02_IMPLEMENTATION",
        source_snapshot_id="SOURCE_SNAPSHOT_COMMITTED",
        source_archive_sha256=_digest("source-archive"),
        host_role=host_role,
        runtime_stack_id="CPYTHON_3_11_STACK",
        runtime_stack_sha256=_digest("runtime-stack"),
        dependency_closure_manifest_sha256=_digest("dependency-closure"),
        host_identity_receipt_sha256=_digest(f"host-identity:{tag}:{host_role}"),
        thread_environment_id=f"THREAD_ENV_{tag}",
        shard_id="LOGICAL_SHARD_0001",
        scheduled_repeat_id=scheduled_repeat_id,
        admission_id=f"ADMISSION_{tag}",
        admission_request_sha256=_digest(f"admission-request:{tag}"),
    )
    attempt_fields = {
        "execution_scope": admission.execution_scope,
        "semantic_sha256": admission.semantic_sha256,
        "implementation_id": admission.implementation_id,
        "source_snapshot_id": admission.source_snapshot_id,
        "source_archive_sha256": admission.source_archive_sha256,
        "host_role": admission.host_role,
        "runtime_stack_id": admission.runtime_stack_id,
        "runtime_stack_sha256": admission.runtime_stack_sha256,
        "dependency_closure_manifest_sha256": (admission.dependency_closure_manifest_sha256),
        "host_identity_receipt_sha256": admission.host_identity_receipt_sha256,
        "admission_receipt_sha256": admission.content_sha256,
        "thread_environment_id": admission.thread_environment_id,
        "shard_id": admission.shard_id,
        "scheduled_repeat_id": admission.scheduled_repeat_id,
        "attempt_id": f"ATTEMPT_{tag}",
    }
    identity = bound.ExecutionAttemptIdentity(
        **attempt_fields,
        content_sha256=_canonical_sha(attempt_fields),
    )
    return admission, identity


def _events_through(
    identity: bound.ExecutionAttemptIdentity,
    admission: subject.AdmissionReceipt,
    through: subject.LifecycleState,
    *,
    model_status: subject.ModelRecordStatus | None = None,
    tag: str = "event",
) -> tuple[subject.LifecycleEvent, ...]:
    events: list[subject.LifecycleEvent] = []
    for state in subject.LifecycleState:
        evidence = (
            admission.content_sha256
            if state is subject.LifecycleState.ADMITTED
            else _digest(f"{tag}:{state.value}")
        )
        event = subject.construct_m_core_v02_lifecycle_event(
            identity,
            state=state,
            evidence_sha256=evidence,
            previous_event=None if not events else events[-1],
            model_record_status=(
                model_status if state is subject.LifecycleState.MODEL_RECORD_READY else None
            ),
        )
        events.append(event)
        if state is through:
            return tuple(events)
    raise AssertionError("requested lifecycle state is unavailable")


def _unresolved_record(
    tag: str,
    *,
    failure_stage: subject.OuterFailureStage = subject.OuterFailureStage.LAUNCHER,
    failure_category: subject.FailureCategory = (subject.FailureCategory.TRANSIENT_INFRASTRUCTURE),
    retry_ancestor_records: tuple[subject.MCoreV02ExecutionLifecycleRecord, ...] = (),
    semantic_sha256: str | None = None,
    scheduled_repeat_id: str = "SCHEDULED_REPEAT_0001",
    model_status: subject.ModelRecordStatus = subject.ModelRecordStatus.SUCCESS,
    model_failure_category: subject.FailureCategory | None = None,
    quarantine_state: subject.QuarantineState = subject.QuarantineState.NOT_APPLICABLE,
    reported_failure_receipt_sha256: str | None = None,
) -> subject.MCoreV02ExecutionLifecycleRecord:
    admission, identity = _admission_and_identity(
        tag,
        semantic_sha256=semantic_sha256,
        scheduled_repeat_id=scheduled_repeat_id,
    )
    through = {
        subject.OuterFailureStage.LAUNCHER: subject.LifecycleState.ADMITTED,
        subject.OuterFailureStage.BOOTSTRAP: subject.LifecycleState.DISPATCHED,
        subject.OuterFailureStage.TRANSPORT: subject.LifecycleState.WORKER_STARTED,
        subject.OuterFailureStage.RECEIVER: subject.LifecycleState.MODEL_RECORD_READY,
    }[failure_stage]
    events = _events_through(
        identity,
        admission,
        through,
        model_status=model_status if through is subject.LifecycleState.MODEL_RECORD_READY else None,
        tag=tag,
    )
    unresolved = subject.construct_m_core_v02_outer_unresolved_evidence(
        identity,
        events[-1],
        event_predecessor_chain=events[:-1],
        failure_stage=failure_stage,
        failure_category=failure_category,
        failure_evidence_sha256=_digest(f"outer-failure:{tag}"),
        reported_failure_receipt_sha256=(
            reported_failure_receipt_sha256 or _digest(f"reported-failure:{tag}")
        ),
    )
    partial = (
        _digest(f"receiver-partial:{tag}")
        if failure_stage is subject.OuterFailureStage.RECEIVER
        else None
    )
    persistence = (
        subject.ReceiverPersistenceState.PARTIAL
        if failure_stage is subject.OuterFailureStage.RECEIVER
        else subject.ReceiverPersistenceState.NOT_STARTED
    )
    return subject.construct_m_core_v02_execution_lifecycle_record(
        admission_receipt=admission,
        attempt_identity=identity,
        events=events,
        disposition=subject.LifecycleDisposition.UNRESOLVED,
        model_failure_category=model_failure_category,
        quarantine_state=quarantine_state,
        outer_failure_evidence=unresolved,
        receiver_persistence_state=persistence,
        receiver_partial_evidence_sha256=partial,
        retry_ancestor_records=retry_ancestor_records,
    )


def _model_record(
    tag: str,
    *,
    status: subject.ModelRecordStatus,
    failure_category: subject.FailureCategory | None = None,
    complete: bool = False,
) -> subject.MCoreV02ExecutionLifecycleRecord:
    admission, identity = _admission_and_identity(tag)
    events = _events_through(
        identity,
        admission,
        subject.LifecycleState.MODEL_RECORD_READY,
        model_status=status,
        tag=tag,
    )
    quarantine = (
        subject.QuarantineState.QUARANTINED
        if failure_category is subject.FailureCategory.NUMERICAL
        else subject.QuarantineState.NOT_APPLICABLE
    )
    completion = None
    disposition = subject.LifecycleDisposition.MODEL_RECORD_READY
    persistence = subject.ReceiverPersistenceState.PENDING
    if complete:
        completion = subject.construct_m_core_v02_post_result_completion_evidence(
            identity,
            events[-1],
            event_predecessor_chain=events[:-1],
            host_completion_receipt_sha256=_digest(f"host-completion:{tag}"),
            runtime_completion_receipt_sha256=_digest(f"runtime-completion:{tag}"),
            receiver_validation_receipt_sha256=_digest(f"receiver-validation:{tag}"),
        )
        receiver_event = subject.construct_m_core_v02_lifecycle_event(
            identity,
            state=subject.LifecycleState.RECEIVER_COMPLETE,
            evidence_sha256=completion.content_sha256,
            previous_event=events[-1],
        )
        events = (*events, receiver_event)
        disposition = subject.LifecycleDisposition.RECEIVER_COMPLETE
        persistence = subject.ReceiverPersistenceState.COMPLETE
    return subject.construct_m_core_v02_execution_lifecycle_record(
        admission_receipt=admission,
        attempt_identity=identity,
        events=events,
        disposition=disposition,
        model_failure_category=failure_category,
        quarantine_state=quarantine,
        completion_evidence=completion,
        receiver_persistence_state=persistence,
    )


def _resign_event(
    event: subject.LifecycleEvent,
    **changes: object,
) -> subject.LifecycleEvent:
    values = {
        "state": event.state,
        "event_index": event.event_index,
        "attempt_identity_sha256": event.attempt_identity_sha256,
        "previous_event_sha256": event.previous_event_sha256,
        "evidence_sha256": event.evidence_sha256,
        "model_record_status": event.model_record_status,
    }
    values.update(changes)
    state = values["state"]
    status = values["model_record_status"]
    assert type(state) is subject.LifecycleState
    assert status is None or type(status) is subject.ModelRecordStatus
    payload = {
        "attempt_identity_sha256": values["attempt_identity_sha256"],
        "event_index": values["event_index"],
        "evidence_sha256": values["evidence_sha256"],
        "model_record_status": None if status is None else status.value,
        "previous_event_sha256": values["previous_event_sha256"],
        "state": state.value,
    }
    return subject.LifecycleEvent(**values, content_sha256=_canonical_sha(payload))  # type: ignore[arg-type]


def test_contract_is_canonical_byte_locked_closed_and_binds_pre_result_upstream() -> None:
    contract = subject.load_m_core_v02_execution_lifecycle_contract()
    raw = contract.path.read_bytes()
    decoded = json.loads(raw)
    canonical = (
        json.dumps(
            decoded,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
    assert raw == canonical
    assert hashlib.sha256(raw).hexdigest() == subject.M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256
    assert contract.document["formal_execution_authorized"] is False
    assert contract.document["identity_contract"]["pre_result_identity_phase"] == "PRE_RESULT"
    assert tuple(contract.document["identity_contract"]["pre_result_identity_digest_fields"]) == (
        bound.PRE_RESULT_ATTEMPT_DIGEST_FIELDS
    )
    assert tuple(contract.upstream_sha256.items()) == subject._UPSTREAM_BINDINGS
    with pytest.raises(TypeError):
        contract.document["unknown"] = True  # type: ignore[index]


def test_contract_rejects_alternate_path_runtime_digest_and_unknown_document_field(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alternate = tmp_path / "lifecycle.json"
    alternate.write_bytes(subject.M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_PATH.read_bytes())
    with pytest.raises(subject.MCoreV02ExecutionLifecycleConfigurationError, match="canonical"):
        subject.load_m_core_v02_execution_lifecycle_contract(alternate)

    document = json.loads(subject.M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_PATH.read_bytes())
    document["unknown"] = False
    frozen = subject._deep_freeze_json(document, name="test")
    with pytest.raises(subject.MCoreV02ExecutionLifecycleConfigurationError, match="content"):
        subject._validate_document(frozen)

    monkeypatch.setattr(subject, "M_CORE_V02_EXECUTION_LIFECYCLE_CONFIG_SHA256", "0" * 64)
    with pytest.raises(subject.MCoreV02ExecutionLifecycleConfigurationError, match="runtime"):
        subject.load_m_core_v02_execution_lifecycle_contract()


def test_configuration_decoder_rejects_duplicate_keys_and_noncanonical_json() -> None:
    with pytest.raises(subject.MCoreV02ExecutionLifecycleConfigurationError, match="duplicate"):
        subject._decode_canonical_json(b'{"a":1,"a":2}\n')
    with pytest.raises(subject.MCoreV02ExecutionLifecycleConfigurationError, match="canonical"):
        subject._decode_canonical_json(b'{"b": 2, "a": 1}\n')
    with pytest.raises(subject.MCoreV02ExecutionLifecycleConfigurationError, match="terminal LF"):
        subject._decode_canonical_json(b'{"a":1}')


def test_module_is_data_only_and_formal_execution_remains_held() -> None:
    source = Path(subject.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported_roots = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        (node.module or "").split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert not imported_roots & {"socket", "subprocess", "requests", "paramiko", "asyncssh"}
    assert subject.FORMAL_EXECUTION_AUTHORIZED is False
    assert not any(
        name.startswith("run_") or name.startswith("dispatch_") for name in subject.__all__
    )

    with pytest.raises(bound.MCoreV02FormalExecutionHeld, match="held"):
        subject.construct_m_core_v02_admission_receipt(
            execution_scope="FORMAL_RESEARCH_EXECUTION",
            semantic_sha256=_digest("semantic"),
            implementation_id="IMPLEMENTATION",
            source_snapshot_id="SOURCE",
            source_archive_sha256=_digest("archive"),
            host_role="CPU",
            runtime_stack_id="RUNTIME",
            runtime_stack_sha256=_digest("runtime"),
            dependency_closure_manifest_sha256=_digest("closure"),
            host_identity_receipt_sha256=_digest("host"),
            thread_environment_id="THREAD",
            shard_id="SHARD",
            scheduled_repeat_id="REPEAT",
            admission_id="ADMISSION",
            admission_request_sha256=_digest("request"),
        )


def test_machine_and_seed_are_not_scientific_samples() -> None:
    contract = subject.load_m_core_v02_execution_lifecycle_contract()
    replication = contract.document["replication_semantics"]
    assert subject.MACHINES_ARE_SCIENTIFIC_SAMPLES is False
    assert subject.RANDOM_SEEDS_ARE_SCIENTIFIC_SAMPLES is False
    assert replication["machines_are_scientific_samples"] is False
    assert replication["random_seeds_are_scientific_samples"] is False
    assert replication["scientific_sample_unit"] == subject.SCIENTIFIC_SAMPLE_UNIT

    _admission_a, identity_a = _admission_and_identity("HOST_A", host_role="CPU_HOST_A")
    _admission_b, identity_b = _admission_and_identity("HOST_B", host_role="CPU_HOST_B")
    assert identity_a.semantic_sha256 == identity_b.semantic_sha256
    assert identity_a.content_sha256 != identity_b.content_sha256


def test_admission_schema_precedes_identity_and_forbids_future_or_completion_fields() -> None:
    admission, identity = _admission_and_identity("PRE_IDENTITY")
    assert tuple(field.name for field in fields(subject.AdmissionReceipt)) == (
        *subject.ADMISSION_RECEIPT_DIGEST_FIELDS,
        "content_sha256",
    )
    assert not set(subject.ADMISSION_RECEIPT_DIGEST_FIELDS) & set(
        subject.ADMISSION_RECEIPT_FORBIDDEN_FIELDS
    )
    assert identity.admission_receipt_sha256 == admission.content_sha256
    assert not hasattr(admission, "attempt_id")
    assert not hasattr(admission, "pre_result_attempt_identity_sha256")
    assert not hasattr(identity, "host_completion_receipt_sha256")
    assert not hasattr(identity, "runtime_completion_receipt_sha256")

    with pytest.raises(TypeError, match="unexpected keyword"):
        bound.ExecutionAttemptIdentity(
            **{field.name: getattr(identity, field.name) for field in fields(identity)},
            host_completion_receipt_sha256=_digest("old-host-completion"),
        )
    with pytest.raises(TypeError, match="unexpected keyword"):
        subject.construct_m_core_v02_admission_receipt(  # type: ignore[call-arg]
            execution_scope=admission.execution_scope,
            semantic_sha256=admission.semantic_sha256,
            implementation_id=admission.implementation_id,
            source_snapshot_id=admission.source_snapshot_id,
            source_archive_sha256=admission.source_archive_sha256,
            host_role=admission.host_role,
            runtime_stack_id=admission.runtime_stack_id,
            runtime_stack_sha256=admission.runtime_stack_sha256,
            dependency_closure_manifest_sha256=(admission.dependency_closure_manifest_sha256),
            host_identity_receipt_sha256=admission.host_identity_receipt_sha256,
            thread_environment_id=admission.thread_environment_id,
            shard_id=admission.shard_id,
            scheduled_repeat_id=admission.scheduled_repeat_id,
            admission_id=admission.admission_id,
            admission_request_sha256=admission.admission_request_sha256,
            attempt_id="FUTURE_ATTEMPT",
        )


def test_admission_and_pre_result_identity_must_match_exactly() -> None:
    admission_a, identity_a = _admission_and_identity("ADMISSION_A")
    admission_b, _identity_b = _admission_and_identity("ADMISSION_B")
    events = _events_through(identity_a, admission_a, subject.LifecycleState.ADMITTED)
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="disagrees"):
        subject.construct_m_core_v02_execution_lifecycle_record(
            admission_receipt=admission_b,
            attempt_identity=identity_a,
            events=events,
            disposition=subject.LifecycleDisposition.OPEN,
            receiver_persistence_state=subject.ReceiverPersistenceState.NOT_STARTED,
        )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="content digest"):
        replace(admission_a, admission_request_sha256=_digest("changed-request"))


@pytest.mark.parametrize(
    ("status", "failure_category"),
    [
        (subject.ModelRecordStatus.SUCCESS, None),
        (subject.ModelRecordStatus.FAILED, subject.FailureCategory.CONFIGURATION),
        (subject.ModelRecordStatus.FAILED, subject.FailureCategory.VALIDATION),
        (subject.ModelRecordStatus.FAILED, subject.FailureCategory.INTERNAL),
        (subject.ModelRecordStatus.FAILED, subject.FailureCategory.SCIENTIFIC),
        (subject.ModelRecordStatus.FAILED, subject.FailureCategory.NUMERICAL),
    ],
)
def test_model_record_ready_carries_only_success_or_failed_and_can_be_durably_received(
    status: subject.ModelRecordStatus,
    failure_category: subject.FailureCategory | None,
) -> None:
    ready = _model_record(
        f"READY_{status.value}_{failure_category}",
        status=status,
        failure_category=failure_category,
    )
    complete = _model_record(
        f"COMPLETE_{status.value}_{failure_category}",
        status=status,
        failure_category=failure_category,
        complete=True,
    )
    assert ready.disposition is subject.LifecycleDisposition.MODEL_RECORD_READY
    assert ready.receiver_persistence_state is subject.ReceiverPersistenceState.PENDING
    assert complete.disposition is subject.LifecycleDisposition.RECEIVER_COMPLETE
    assert complete.receiver_persistence_state is subject.ReceiverPersistenceState.COMPLETE
    subject.validate_m_core_v02_execution_lifecycle_record(ready)
    subject.validate_m_core_v02_execution_lifecycle_record(complete)
    if failure_category is subject.FailureCategory.NUMERICAL:
        assert complete.quarantine_state is subject.QuarantineState.QUARANTINED
    assert subject.automatic_retry_is_eligible(complete) is False


def test_transition_constructor_rejects_skip_repeat_and_cross_attempt_predecessor() -> None:
    admission_a, identity_a = _admission_and_identity("TRANSITION_A")
    admission_b, identity_b = _admission_and_identity("TRANSITION_B")
    planned_a = _events_through(identity_a, admission_a, subject.LifecycleState.PLANNED)[0]
    planned_b = _events_through(identity_b, admission_b, subject.LifecycleState.PLANNED)[0]
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="first"):
        subject.construct_m_core_v02_lifecycle_event(
            identity_a,
            state=subject.LifecycleState.ADMITTED,
            evidence_sha256=admission_a.content_sha256,
        )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="exactly one"):
        subject.construct_m_core_v02_lifecycle_event(
            identity_a,
            state=subject.LifecycleState.DISPATCHED,
            evidence_sha256=_digest("skip"),
            previous_event=planned_a,
        )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="another attempt"):
        subject.construct_m_core_v02_lifecycle_event(
            identity_a,
            state=subject.LifecycleState.ADMITTED,
            evidence_sha256=admission_a.content_sha256,
            previous_event=planned_b,
        )


def test_record_rejects_resigned_state_rollback_duplicate_and_broken_predecessor() -> None:
    admission, identity = _admission_and_identity("STATE_ATTACK")
    events = _events_through(identity, admission, subject.LifecycleState.DISPATCHED)
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="index"):
        _resign_event(events[-1], state=subject.LifecycleState.ADMITTED)
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="index"):
        _resign_event(events[-1], event_index=1)
    broken = _resign_event(events[-1], previous_event_sha256=_digest("wrong-parent"))
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="predecessor"):
        subject.construct_m_core_v02_execution_lifecycle_record(
            admission_receipt=admission,
            attempt_identity=identity,
            events=(*events[:-1], broken),
            disposition=subject.LifecycleDisposition.OPEN,
            receiver_persistence_state=subject.ReceiverPersistenceState.NOT_STARTED,
        )


def test_standalone_event_validator_requires_complete_strict_predecessor_chain() -> None:
    admission, identity = _admission_and_identity("STANDALONE_PREFIX")
    events = _events_through(identity, admission, subject.LifecycleState.DISPATCHED)
    subject.validate_m_core_v02_lifecycle_event(events[0])
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="complete"):
        subject.validate_m_core_v02_lifecycle_event(events[1])
    subject.validate_m_core_v02_lifecycle_event(
        events[1],
        predecessor_chain=(events[0],),
    )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="complete"):
        subject.validate_m_core_v02_lifecycle_event(
            events[2],
            predecessor_chain=(events[1],),
        )
    broken = _resign_event(events[2], previous_event_sha256=_digest("unrelated-fragment"))
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="digest chain"):
        subject.validate_m_core_v02_lifecycle_event(
            broken,
            predecessor_chain=events[:2],
        )


def test_self_signed_dispatched_index_zero_fragment_is_rejected() -> None:
    _admission, identity = _admission_and_identity("SELF_SIGNED_FRAGMENT")
    values = {
        "attempt_identity_sha256": identity.content_sha256,
        "event_index": 0,
        "evidence_sha256": _digest("self-signed-dispatch"),
        "model_record_status": None,
        "previous_event_sha256": None,
        "state": subject.LifecycleState.DISPATCHED.value,
    }
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="index"):
        subject.LifecycleEvent(
            state=subject.LifecycleState.DISPATCHED,
            event_index=0,
            attempt_identity_sha256=identity.content_sha256,
            previous_event_sha256=None,
            evidence_sha256=values["evidence_sha256"],  # type: ignore[arg-type]
            model_record_status=None,
            content_sha256=_canonical_sha(values),
        )


def test_terminal_evidence_constructors_require_the_complete_validated_event_prefix() -> None:
    admission, identity = _admission_and_identity("EVIDENCE_EVENT_PREFIX")
    events = _events_through(
        identity,
        admission,
        subject.LifecycleState.MODEL_RECORD_READY,
        model_status=subject.ModelRecordStatus.SUCCESS,
    )
    completion_kwargs = {
        "host_completion_receipt_sha256": _digest("event-prefix-host"),
        "runtime_completion_receipt_sha256": _digest("event-prefix-runtime"),
        "receiver_validation_receipt_sha256": _digest("event-prefix-receiver"),
    }
    with pytest.raises(TypeError, match="event_predecessor_chain"):
        subject.construct_m_core_v02_post_result_completion_evidence(  # type: ignore[call-arg]
            identity,
            events[-1],
            **completion_kwargs,
        )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="complete"):
        subject.construct_m_core_v02_post_result_completion_evidence(
            identity,
            events[-1],
            event_predecessor_chain=(),
            **completion_kwargs,
        )
    forged_model_event = _resign_event(
        events[-1],
        previous_event_sha256=_digest("self-signed-wrong-model-parent"),
    )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="digest chain"):
        subject.construct_m_core_v02_post_result_completion_evidence(
            identity,
            forged_model_event,
            event_predecessor_chain=events[:-1],
            **completion_kwargs,
        )

    outer_events = events[:3]
    outer_kwargs = {
        "failure_stage": subject.OuterFailureStage.BOOTSTRAP,
        "failure_category": subject.FailureCategory.TRANSIENT_INFRASTRUCTURE,
        "failure_evidence_sha256": _digest("event-prefix-outer-failure"),
        "reported_failure_receipt_sha256": _digest("event-prefix-outer-report"),
    }
    with pytest.raises(TypeError, match="event_predecessor_chain"):
        subject.construct_m_core_v02_outer_unresolved_evidence(  # type: ignore[call-arg]
            identity,
            outer_events[-1],
            **outer_kwargs,
        )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="complete"):
        subject.construct_m_core_v02_outer_unresolved_evidence(
            identity,
            outer_events[-1],
            event_predecessor_chain=(outer_events[-2],),
            **outer_kwargs,
        )
    forged_outer_event = _resign_event(
        outer_events[-1],
        previous_event_sha256=_digest("self-signed-wrong-outer-parent"),
    )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="digest chain"):
        subject.construct_m_core_v02_outer_unresolved_evidence(
            identity,
            forged_outer_event,
            event_predecessor_chain=outer_events[:-1],
            **outer_kwargs,
        )


@pytest.mark.parametrize(
    ("stage", "last_state"),
    [
        (subject.OuterFailureStage.LAUNCHER, subject.LifecycleState.ADMITTED),
        (subject.OuterFailureStage.BOOTSTRAP, subject.LifecycleState.DISPATCHED),
        (subject.OuterFailureStage.TRANSPORT, subject.LifecycleState.WORKER_STARTED),
        (subject.OuterFailureStage.RECEIVER, subject.LifecycleState.MODEL_RECORD_READY),
    ],
)
def test_outer_boundary_failures_are_unresolved_not_model_failed(
    stage: subject.OuterFailureStage,
    last_state: subject.LifecycleState,
) -> None:
    record = _unresolved_record(f"OUTER_{stage.value}", failure_stage=stage)
    assert record.disposition is subject.LifecycleDisposition.UNRESOLVED
    assert record.events[-1].state is last_state
    if last_state is not subject.LifecycleState.MODEL_RECORD_READY:
        assert all(event.model_record_status is None for event in record.events)
        assert record.model_failure_category is None
    if stage is subject.OuterFailureStage.RECEIVER:
        assert record.receiver_persistence_state is subject.ReceiverPersistenceState.PARTIAL
        assert record.receiver_partial_evidence_sha256 is not None
        assert subject.automatic_retry_is_eligible(record) is False


def test_outer_stage_cannot_be_moved_across_state_boundary_even_when_resigned() -> None:
    admission, identity = _admission_and_identity("STAGE_ATTACK")
    events = _events_through(identity, admission, subject.LifecycleState.DISPATCHED)
    wrong = subject.construct_m_core_v02_outer_unresolved_evidence(
        identity,
        events[-1],
        event_predecessor_chain=events[:-1],
        failure_stage=subject.OuterFailureStage.LAUNCHER,
        failure_category=subject.FailureCategory.TRANSIENT_INFRASTRUCTURE,
        failure_evidence_sha256=_digest("stage-attack"),
        reported_failure_receipt_sha256=_digest("stage-report"),
    )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="stage"):
        subject.construct_m_core_v02_execution_lifecycle_record(
            admission_receipt=admission,
            attempt_identity=identity,
            events=events,
            disposition=subject.LifecycleDisposition.UNRESOLVED,
            outer_failure_evidence=wrong,
            receiver_persistence_state=subject.ReceiverPersistenceState.NOT_STARTED,
        )


def test_partial_receiver_artifact_can_never_claim_completion() -> None:
    partial = _unresolved_record(
        "PARTIAL_RECEIVER",
        failure_stage=subject.OuterFailureStage.RECEIVER,
    )
    assert partial.receiver_persistence_state is subject.ReceiverPersistenceState.PARTIAL
    assert partial.completion_evidence is None
    assert partial.events[-1].state is subject.LifecycleState.MODEL_RECORD_READY
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="full strict"):
        replace(
            partial,
            disposition=subject.LifecycleDisposition.RECEIVER_COMPLETE,
            receiver_persistence_state=subject.ReceiverPersistenceState.COMPLETE,
            outer_failure_evidence=None,
            receiver_partial_evidence_sha256=None,
        )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="PARTIAL"):
        replace(partial, receiver_partial_evidence_sha256=None)


def test_fake_complete_without_completion_event_or_post_result_evidence_is_rejected() -> None:
    ready = _model_record("FAKE_COMPLETE", status=subject.ModelRecordStatus.SUCCESS)
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="full strict"):
        replace(
            ready,
            disposition=subject.LifecycleDisposition.RECEIVER_COMPLETE,
            receiver_persistence_state=subject.ReceiverPersistenceState.COMPLETE,
        )
    complete = _model_record(
        "REAL_COMPLETE",
        status=subject.ModelRecordStatus.SUCCESS,
        complete=True,
    )
    with pytest.raises(
        subject.MCoreV02ExecutionLifecycleValidationError, match="cannot be PARTIAL"
    ):
        replace(
            complete,
            receiver_persistence_state=subject.ReceiverPersistenceState.PARTIAL,
            receiver_partial_evidence_sha256=_digest("partial-after-complete"),
        )


def test_completion_receipts_are_post_result_and_do_not_change_pre_result_identity() -> None:
    admission, identity = _admission_and_identity("POST_RESULT")
    events = _events_through(
        identity,
        admission,
        subject.LifecycleState.MODEL_RECORD_READY,
        model_status=subject.ModelRecordStatus.SUCCESS,
    )
    completion_a = subject.construct_m_core_v02_post_result_completion_evidence(
        identity,
        events[-1],
        event_predecessor_chain=events[:-1],
        host_completion_receipt_sha256=_digest("host-completion-a"),
        runtime_completion_receipt_sha256=_digest("runtime-completion-a"),
        receiver_validation_receipt_sha256=_digest("receiver-validation-a"),
    )
    completion_b = subject.construct_m_core_v02_post_result_completion_evidence(
        identity,
        events[-1],
        event_predecessor_chain=events[:-1],
        host_completion_receipt_sha256=_digest("host-completion-b"),
        runtime_completion_receipt_sha256=_digest("runtime-completion-b"),
        receiver_validation_receipt_sha256=_digest("receiver-validation-b"),
    )
    assert completion_a.phase == "POST_RESULT_PRE_FINAL_MARKER"
    assert completion_a.content_sha256 != completion_b.content_sha256
    assert identity.content_sha256 == bound._attempt_digest(identity)


def test_receiver_validation_receipt_precedes_unimplemented_final_marker_without_cycle() -> None:
    contract = subject.load_m_core_v02_execution_lifecycle_contract()
    receiver = contract.document["receiver_persistence"]
    assert receiver["digest_cycle_forbidden"] is True
    assert receiver["receiver_validation_receipt_precedes_final_marker"] is True
    assert receiver["receiver_validation_receipt_is_final_marker"] is False
    assert receiver["final_marker_binds_complete_lifecycle"] is True
    assert receiver["final_marker_digest_is_absent_from_lifecycle_record"] is True
    assert tuple(receiver["final_marker_binding_fields"]) == subject.FINAL_MARKER_BINDING_FIELDS

    complete = _model_record(
        "ACYCLIC_COMPLETION",
        status=subject.ModelRecordStatus.SUCCESS,
        complete=True,
    )
    completion = complete.completion_evidence
    assert completion is not None
    assert hasattr(completion, "receiver_validation_receipt_sha256")
    assert not hasattr(completion, "receiver_completion_receipt_sha256")
    assert complete.events[-1].evidence_sha256 == completion.content_sha256
    record_fields = tuple(field.name for field in fields(complete))
    assert not any("final_marker" in field_name for field_name in record_fields)
    assert not any("final_marker" in key for key in subject._record_payload(complete))


def test_legacy_receiver_completion_receipt_keyword_is_rejected() -> None:
    admission, identity = _admission_and_identity("LEGACY_COMPLETION_RECEIPT")
    events = _events_through(
        identity,
        admission,
        subject.LifecycleState.MODEL_RECORD_READY,
        model_status=subject.ModelRecordStatus.SUCCESS,
    )
    with pytest.raises(TypeError, match="unexpected keyword"):
        subject.construct_m_core_v02_post_result_completion_evidence(  # type: ignore[call-arg]
            identity,
            events[-1],
            event_predecessor_chain=events[:-1],
            host_completion_receipt_sha256=_digest("host-completion"),
            runtime_completion_receipt_sha256=_digest("runtime-completion"),
            receiver_completion_receipt_sha256=_digest("legacy-final-marker-cycle"),
        )
    assert "receiver_completion_receipt_sha256" in subject.ADMISSION_RECEIPT_FORBIDDEN_FIELDS
    assert "receiver_validation_receipt_sha256" in subject.ADMISSION_RECEIPT_FORBIDDEN_FIELDS
    assert not hasattr(identity, "receiver_completion_receipt_sha256")
    assert not hasattr(identity, "receiver_validation_receipt_sha256")


def test_numerical_failure_requires_model_record_and_quarantine() -> None:
    admission, identity = _admission_and_identity("NUMERICAL_OUTER")
    events = _events_through(identity, admission, subject.LifecycleState.ADMITTED)
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="model record"):
        subject.construct_m_core_v02_outer_unresolved_evidence(
            identity,
            events[-1],
            event_predecessor_chain=events[:-1],
            failure_stage=subject.OuterFailureStage.LAUNCHER,
            failure_category=subject.FailureCategory.NUMERICAL,
            failure_evidence_sha256=_digest("numerical-outer"),
            reported_failure_receipt_sha256=_digest("numerical-report"),
        )

    numerical = _model_record(
        "NUMERICAL_MODEL",
        status=subject.ModelRecordStatus.FAILED,
        failure_category=subject.FailureCategory.NUMERICAL,
    )
    assert numerical.quarantine_state is subject.QuarantineState.QUARANTINED
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="quarantined"):
        replace(numerical, quarantine_state=subject.QuarantineState.NOT_APPLICABLE)
    assert subject.automatic_retry_is_eligible(numerical) is False


def test_transient_infrastructure_cannot_be_forged_as_failed_model_record() -> None:
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="UNRESOLVED"):
        _model_record(
            "TRANSIENT_AS_MODEL",
            status=subject.ModelRecordStatus.FAILED,
            failure_category=subject.FailureCategory.TRANSIENT_INFRASTRUCTURE,
        )


@pytest.mark.parametrize(
    "category",
    [
        subject.FailureCategory.CONFIGURATION,
        subject.FailureCategory.VALIDATION,
        subject.FailureCategory.INTERNAL,
    ],
)
def test_nontransient_outer_failure_cannot_auto_retry_to_pass(
    category: subject.FailureCategory,
) -> None:
    record = _unresolved_record(
        f"NONRETRY_{category.value}",
        failure_category=category,
    )
    assert subject.automatic_retry_is_eligible(record) is False
    assert subject.automatic_retry_is_structural_candidate(record) is False
    admission, identity = _admission_and_identity(f"CHILD_{category.value}")
    events = _events_through(identity, admission, subject.LifecycleState.ADMITTED)
    with pytest.raises(
        subject.MCoreV02ExecutionLifecycleValidationError,
        match="PENDING_EXTERNAL_AUTHENTICATION",
    ):
        subject.construct_m_core_v02_execution_lifecycle_record(
            admission_receipt=admission,
            attempt_identity=identity,
            events=events,
            disposition=subject.LifecycleDisposition.OPEN,
            receiver_persistence_state=subject.ReceiverPersistenceState.NOT_STARTED,
            retry_ancestor_records=(record,),
        )


def test_retry_authorization_is_closed_without_a_fixed_external_trust_anchor() -> None:
    contract = subject.load_m_core_v02_execution_lifecycle_contract()
    policy = contract.document["retry_policy"]
    assert subject.AUTOMATIC_RETRY_AUTHORIZATION_STATE == "PENDING_EXTERNAL_AUTHENTICATION"
    assert subject.AUTOMATIC_RETRY_AUTHORIZED is False
    assert subject.TRUSTED_AUTHENTICATION_RECEIPT_SCHEMA_AVAILABLE is False
    assert policy["automatic_retry_authorization_state"] == (
        subject.AUTOMATIC_RETRY_AUTHORIZATION_STATE
    )
    assert policy["automatic_retry_authorized"] is False
    assert policy["external_trust_anchor_required"] is True
    assert policy["reported_failure_receipt_is_authentication"] is False
    assert policy["trusted_authentication_receipt_schema_available"] is False


@pytest.mark.parametrize(
    "untrusted_reported_receipt_sha256",
    ["0" * 64, _digest("attacker-selected-random-looking-receipt")],
)
def test_arbitrary_or_resigned_reported_receipt_never_unlocks_automatic_retry(
    untrusted_reported_receipt_sha256: str,
) -> None:
    root = _unresolved_record(
        f"UNTRUSTED_{untrusted_reported_receipt_sha256[:8]}",
        reported_failure_receipt_sha256=untrusted_reported_receipt_sha256,
    )
    evidence = root.outer_failure_evidence
    assert evidence is not None
    assert evidence.reported_failure_receipt_sha256 == untrusted_reported_receipt_sha256
    # Structural classification is useful for external adjudication, but it is
    # deliberately not authorization in this trust-anchor-free version.
    assert subject.automatic_retry_is_structural_candidate(root) is True
    assert subject.automatic_retry_is_eligible(root) is False

    admission, identity = _admission_and_identity(f"CHILD_{untrusted_reported_receipt_sha256[:8]}")
    events = _events_through(
        identity,
        admission,
        subject.LifecycleState.ADMITTED,
    )
    with pytest.raises(
        subject.MCoreV02ExecutionLifecycleValidationError,
        match="PENDING_EXTERNAL_AUTHENTICATION",
    ):
        subject.construct_m_core_v02_execution_lifecycle_record(
            admission_receipt=admission,
            attempt_identity=identity,
            events=events,
            disposition=subject.LifecycleDisposition.OPEN,
            receiver_persistence_state=subject.ReceiverPersistenceState.NOT_STARTED,
            retry_ancestor_records=(root,),
        )


def test_retry_limit_remains_frozen_but_no_retry_is_authorized_in_this_version() -> None:
    contract = subject.load_m_core_v02_execution_lifecycle_contract()
    policy = contract.document["retry_policy"]
    assert subject.MAXIMUM_AUTOMATIC_RETRIES == 2
    assert subject.MAXIMUM_ATTEMPTS_PER_CHAIN == 3
    assert policy["maximum_automatic_retries"] == 2
    assert policy["maximum_attempts_per_chain"] == 3
    root = _unresolved_record("LIMIT_ROOT")
    with pytest.raises(ValueError, match="at most 2"):
        replace(root, retry_index=3)


def test_dormant_retry_binding_still_binds_parent_artifacts_and_is_immutable() -> None:
    root = _unresolved_record("CHAIN_ROOT")
    binding = subject._retry_binding_from_record(root)
    assert binding.retry_index == 0
    assert binding.attempt_identity_sha256 == root.attempt_identity.content_sha256
    assert binding.lifecycle_record_sha256 == root.content_sha256
    assert binding.unresolved_failure_evidence_sha256 == (
        root.outer_failure_evidence.content_sha256  # type: ignore[union-attr]
    )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="content digest"):
        replace(
            binding,
            lifecycle_record_sha256=_digest("forged-parent-record"),
        )
    with pytest.raises(FrozenInstanceError):
        binding.retry_index = 1  # type: ignore[misc]


def test_retry_shaped_child_identity_is_unique_but_still_not_authorized() -> None:
    root = _unresolved_record("UNIQUE_ROOT")
    admission, identity = _admission_and_identity("UNIQUE_CHILD")
    assert identity.content_sha256 != root.attempt_identity.content_sha256
    assert identity.semantic_sha256 == root.attempt_identity.semantic_sha256
    assert identity.scheduled_repeat_id == root.attempt_identity.scheduled_repeat_id
    events = _events_through(identity, admission, subject.LifecycleState.ADMITTED)
    with pytest.raises(
        subject.MCoreV02ExecutionLifecycleValidationError,
        match="PENDING_EXTERNAL_AUTHENTICATION",
    ):
        subject.construct_m_core_v02_execution_lifecycle_record(
            admission_receipt=admission,
            attempt_identity=identity,
            events=events,
            disposition=subject.LifecycleDisposition.OPEN,
            receiver_persistence_state=subject.ReceiverPersistenceState.NOT_STARTED,
            retry_ancestor_records=(root,),
        )


def test_resigned_direct_retry_record_cannot_bypass_local_authorization_lock() -> None:
    root = _unresolved_record("DIRECT_RESIGNED_RETRY")
    binding = subject._retry_binding_from_record(root)
    payload = subject._record_payload(root)
    payload["retry_ancestor_binding_sha256"] = [binding.content_sha256]
    payload["retry_index"] = 1
    with pytest.raises(
        subject.MCoreV02ExecutionLifecycleValidationError,
        match="PENDING_EXTERNAL_AUTHENTICATION",
    ):
        subject.MCoreV02ExecutionLifecycleRecord(
            configuration_sha256=root.configuration_sha256,
            admission_receipt=root.admission_receipt,
            attempt_identity=root.attempt_identity,
            events=root.events,
            disposition=root.disposition,
            model_failure_category=root.model_failure_category,
            quarantine_state=root.quarantine_state,
            completion_evidence=root.completion_evidence,
            outer_failure_evidence=root.outer_failure_evidence,
            receiver_persistence_state=root.receiver_persistence_state,
            receiver_partial_evidence_sha256=root.receiver_partial_evidence_sha256,
            retry_index=1,
            retry_ancestor_chain=(binding,),
            content_sha256=_canonical_sha(payload),
        )

    payload["retry_index"] = 0
    with pytest.raises(
        subject.MCoreV02ExecutionLifecycleValidationError,
        match="PENDING_EXTERNAL_AUTHENTICATION",
    ):
        subject.MCoreV02ExecutionLifecycleRecord(
            configuration_sha256=root.configuration_sha256,
            admission_receipt=root.admission_receipt,
            attempt_identity=root.attempt_identity,
            events=root.events,
            disposition=root.disposition,
            model_failure_category=root.model_failure_category,
            quarantine_state=root.quarantine_state,
            completion_evidence=root.completion_evidence,
            outer_failure_evidence=root.outer_failure_evidence,
            receiver_persistence_state=root.receiver_persistence_state,
            receiver_partial_evidence_sha256=root.receiver_partial_evidence_sha256,
            retry_index=0,
            retry_ancestor_chain=(binding,),
            content_sha256=_canonical_sha(payload),
        )


def test_retry_never_reruns_a_completed_model_record_even_after_receiver_failure() -> None:
    receiver_failure = _unresolved_record(
        "RECEIVER_NO_RERUN",
        failure_stage=subject.OuterFailureStage.RECEIVER,
    )
    assert receiver_failure.events[-1].state is subject.LifecycleState.MODEL_RECORD_READY
    assert subject.automatic_retry_is_eligible(receiver_failure) is False
    admission, identity = _admission_and_identity("RECEIVER_CHILD")
    events = _events_through(identity, admission, subject.LifecycleState.ADMITTED)
    with pytest.raises(
        subject.MCoreV02ExecutionLifecycleValidationError,
        match="PENDING_EXTERNAL_AUTHENTICATION",
    ):
        subject.construct_m_core_v02_execution_lifecycle_record(
            admission_receipt=admission,
            attempt_identity=identity,
            events=events,
            disposition=subject.LifecycleDisposition.OPEN,
            receiver_persistence_state=subject.ReceiverPersistenceState.NOT_STARTED,
            retry_ancestor_records=(receiver_failure,),
        )


def test_failure_category_tampering_is_detected_and_cannot_unlock_retry() -> None:
    configuration_failure = _unresolved_record(
        "CATEGORY_TAMPER",
        failure_category=subject.FailureCategory.CONFIGURATION,
    )
    evidence = configuration_failure.outer_failure_evidence
    assert evidence is not None
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="content digest"):
        replace(evidence, failure_category=subject.FailureCategory.TRANSIENT_INFRASTRUCTURE)
    assert subject.automatic_retry_is_eligible(configuration_failure) is False


def test_bool_as_int_string_enums_unknown_fields_and_mutation_fail_closed() -> None:
    admission, identity = _admission_and_identity("EXACT_TYPES")
    events = _events_through(identity, admission, subject.LifecycleState.ADMITTED)
    with pytest.raises(TypeError, match="exact int"):
        _resign_event(events[0], event_index=True)
    root = _unresolved_record("BOOL_RETRY_INDEX")
    with pytest.raises(TypeError, match="exact int"):
        replace(root, retry_index=True)
    with pytest.raises(TypeError, match="exact LifecycleState"):
        subject.construct_m_core_v02_lifecycle_event(
            identity,
            state="DISPATCHED",  # type: ignore[arg-type]
            evidence_sha256=_digest("string-enum"),
            previous_event=events[-1],
        )
    with pytest.raises(TypeError, match="exact tuple"):
        subject.construct_m_core_v02_execution_lifecycle_record(
            admission_receipt=admission,
            attempt_identity=identity,
            events=list(events),  # type: ignore[arg-type]
            disposition=subject.LifecycleDisposition.OPEN,
            receiver_persistence_state=subject.ReceiverPersistenceState.NOT_STARTED,
        )
    with pytest.raises(TypeError, match="unexpected keyword"):
        subject.LifecycleEvent(  # type: ignore[call-arg]
            state=events[0].state,
            event_index=events[0].event_index,
            attempt_identity_sha256=events[0].attempt_identity_sha256,
            previous_event_sha256=events[0].previous_event_sha256,
            evidence_sha256=events[0].evidence_sha256,
            model_record_status=events[0].model_record_status,
            content_sha256=events[0].content_sha256,
            unknown_field="FORBIDDEN",
        )
    with pytest.raises(FrozenInstanceError):
        events[0].event_index = 1  # type: ignore[misc]


def test_record_digest_and_nested_evidence_are_recomputed_by_public_validator() -> None:
    record = _model_record(
        "RECOMPUTE",
        status=subject.ModelRecordStatus.SUCCESS,
        complete=True,
    )
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="content digest"):
        replace(record, content_sha256="0" * 64)
    completion = record.completion_evidence
    assert completion is not None
    with pytest.raises(subject.MCoreV02ExecutionLifecycleValidationError, match="content digest"):
        replace(completion, receiver_validation_receipt_sha256="0" * 64)
    subject.validate_m_core_v02_execution_lifecycle_record(record)


def test_core_evidence_runtime_field_schemas_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    root = _unresolved_record("FIELD_SCHEMA_ROOT")
    complete = _model_record(
        "FIELD_SCHEMA_COMPLETE",
        status=subject.ModelRecordStatus.SUCCESS,
        complete=True,
    )
    completion = complete.completion_evidence
    outer = root.outer_failure_evidence
    assert completion is not None
    assert outer is not None
    binding = subject._retry_binding_from_record(root)
    cases = (
        (
            root.events[0],
            lambda: subject.validate_m_core_v02_lifecycle_event(root.events[0]),
        ),
        (outer, lambda: subject.validate_m_core_v02_outer_unresolved_evidence(outer)),
        (binding, lambda: subject.RetryAncestorBinding.__post_init__(binding)),
        (
            completion,
            lambda: subject.validate_m_core_v02_post_result_completion_evidence(completion),
        ),
        (
            root.admission_receipt,
            lambda: subject.validate_m_core_v02_admission_receipt(root.admission_receipt),
        ),
        (
            root,
            lambda: subject.validate_m_core_v02_execution_lifecycle_record(root),
        ),
    )
    original_fields = subject.dataclass_fields
    for value, validate in cases:
        with monkeypatch.context() as context:
            expected_type = type(value)

            def drifted_fields(
                target: object,
                expected_type: type[object] = expected_type,
            ) -> tuple[object, ...]:
                observed = original_fields(target)
                if target is expected_type:
                    return (*observed, SimpleNamespace(name="future_field"))
                return observed

            context.setattr(subject, "dataclass_fields", drifted_fields)
            with pytest.raises(TypeError, match="field|schema|back-reference|future"):
                validate()


def test_retry_chain_collections_are_immutable_snapshots() -> None:
    root = _unresolved_record("IMMUTABLE_ROOT")
    binding = subject._retry_binding_from_record(root)
    backing = {"root": root.content_sha256}
    frozen = MappingProxyType(backing)
    assert binding.lifecycle_record_sha256 == frozen["root"]
    backing["root"] = "0" * 64
    assert binding.lifecycle_record_sha256 != frozen["root"]
    with pytest.raises(FrozenInstanceError):
        binding.retry_index = 2  # type: ignore[misc]
