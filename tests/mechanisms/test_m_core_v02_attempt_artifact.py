from __future__ import annotations

import hashlib
import json
import struct
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest

from cascade_pinn.mechanisms import m_core_v02_attempt_artifact as subject
from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound
from cascade_pinn.mechanisms import m_core_v02_execution_attempt as attempt

ZERO_ON = "EXECUTION::G0::CANONICAL::EVENT::ZERO::MATCHED_RETURN_ON::FREE"


def _attempt_fields(*, suffix: str) -> dict[str, str]:
    return {
        "implementation_id": f"IMPLEMENTATION_{suffix}",
        "source_snapshot_id": f"SOURCE_SNAPSHOT_{suffix}",
        "source_archive_sha256": "1" * 64,
        "host_role": f"LOCAL_SOFTWARE_FIXTURE_{suffix}",
        "runtime_stack_id": f"RUNTIME_STACK_{suffix}",
        "runtime_stack_sha256": "2" * 64,
        "dependency_closure_manifest_sha256": "3" * 64,
        "host_identity_receipt_sha256": "4" * 64,
        "admission_receipt_sha256": "5" * 64,
        "thread_environment_id": f"THREAD_ENVIRONMENT_{suffix}",
        "shard_id": f"SHARD_{suffix}",
        "scheduled_repeat_id": f"REPEAT_{suffix}",
        "attempt_id": f"ATTEMPT_{suffix}",
    }


@pytest.fixture(scope="module")
def execution() -> bound.BoundQueuedMatchedExecution:
    return bound.construct_m_core_v02_bound_execution(
        ZERO_ON,
        restriction_structure_id="PF0_CROSS_FIFO_NONE",
        operating_point_id="U_ON_0_800_DEMAND",
        **_attempt_fields(suffix="CODEC"),
    )


@pytest.fixture(scope="module")
def successful_record(
    execution: bound.BoundQueuedMatchedExecution,
) -> attempt.BoundExecutionAttemptRecord:
    record = attempt.run_m_core_v02_execution_attempt(execution)
    assert record.status is attempt.ExecutionAttemptStatus.SUCCESS
    return record


@pytest.fixture(scope="module")
def success_artifact(
    execution: bound.BoundQueuedMatchedExecution,
    successful_record: attempt.BoundExecutionAttemptRecord,
) -> subject.MCoreV02AttemptArtifact:
    return subject.encode_m_core_v02_attempt_artifact(
        execution,
        successful_record,
        stdout=b"\x00arbitrary stdout\xff",
        stderr=b"\xffarbitrary stderr\x00",
        failure_traceback_utf8=None,
        failure_traceback_na_reason="ATTEMPT_STATUS_SUCCESS",
    )


def _successful_stage_values(
    execution: bound.BoundQueuedMatchedExecution,
    record: attempt.BoundExecutionAttemptRecord,
) -> dict[str, object]:
    outcome = record.successful_outcome
    assert outcome is not None
    return {
        attempt.STAGE_ORDER[0]: execution,
        attempt.STAGE_ORDER[1]: outcome.pre_event_result,
        attempt.STAGE_ORDER[2]: outcome.analysis_initial_state,
        attempt.STAGE_ORDER[3]: outcome.analysis_result,
        attempt.STAGE_ORDER[4]: outcome.analysis_cumulative_flow,
        attempt.STAGE_ORDER[5]: outcome.analysis_boundary_diagnostics[:-1],
        attempt.STAGE_ORDER[6]: outcome.terminal_boundary,
        attempt.STAGE_ORDER[7]: outcome,
    }


@pytest.fixture(scope="module")
def failed_record_and_traceback(
    execution: bound.BoundQueuedMatchedExecution,
    successful_record: attempt.BoundExecutionAttemptRecord,
) -> tuple[attempt.BoundExecutionAttemptRecord, bytes]:
    stage_values = _successful_stage_values(execution, successful_record)
    failed_stage = attempt.STAGE_ORDER[3]
    original_execute = attempt._execute_stage
    original_build_failure = attempt._build_failure_evidence
    captured: dict[str, bytes] = {}

    def injected(stage_id: str, operation: object) -> object:
        assert callable(operation)
        if stage_id == failed_stage:
            raise FloatingPointError("codec deterministic failure")
        return stage_values[stage_id]

    def capture_failure(**kwargs: object) -> attempt.ExecutionAttemptFailureEvidence:
        traceback_text = attempt._safe_text(
            attempt.traceback.format_exc(),
            fallback="<traceback unavailable>",
        )
        captured["traceback"] = traceback_text.encode("utf-8")
        return original_build_failure(**kwargs)  # type: ignore[arg-type]

    attempt._execute_stage = injected
    attempt._build_failure_evidence = capture_failure
    try:
        record = attempt.run_m_core_v02_execution_attempt(execution)
    finally:
        attempt._execute_stage = original_execute
        attempt._build_failure_evidence = original_build_failure
    assert record.status is attempt.ExecutionAttemptStatus.FAILED
    assert record.completed_stage_ids == attempt.STAGE_ORDER[:3]
    assert record.failure_evidence is not None
    assert hashlib.sha256(captured["traceback"]).hexdigest() == (
        record.failure_evidence.traceback_sha256
    )
    return record, captured["traceback"]


@pytest.fixture(scope="module")
def failed_artifact(
    execution: bound.BoundQueuedMatchedExecution,
    failed_record_and_traceback: tuple[attempt.BoundExecutionAttemptRecord, bytes],
) -> subject.MCoreV02AttemptArtifact:
    record, traceback_bytes = failed_record_and_traceback
    return subject.encode_m_core_v02_attempt_artifact(
        execution,
        record,
        stdout=b"failed stdout",
        stderr=b"failed stderr",
        failure_traceback_utf8=traceback_bytes,
        failure_traceback_na_reason=None,
    )


def _mutable_files(artifact: subject.MCoreV02AttemptArtifact) -> dict[str, bytes]:
    return dict(artifact.files)


def _json_document(payload: bytes) -> dict[str, object]:
    document = json.loads(payload.decode("utf-8"))
    assert type(document) is dict
    return document


def _replace_payload(files: dict[str, bytes], name: str, payload: bytes) -> None:
    files[name] = payload
    if name == subject.WORKER_MANIFEST_FILE:
        return
    manifest = _json_document(files[subject.WORKER_MANIFEST_FILE])
    entries = manifest["files"]
    assert type(entries) is list
    entry = next(item for item in entries if item["name"] == name)
    entry["byte_length"] = len(payload)
    entry["sha256"] = hashlib.sha256(payload).hexdigest()
    files[subject.WORKER_MANIFEST_FILE] = subject._canonical_json_bytes(manifest)


def _replace_metadata(files: dict[str, bytes], metadata: dict[str, object]) -> None:
    _replace_payload(
        files,
        subject.ATTEMPT_METADATA_FILE,
        subject._canonical_json_bytes(metadata),
    )


def _record_node(metadata: dict[str, object]) -> dict[str, object]:
    graph = metadata["graph"]
    assert type(graph) is dict
    nodes = graph["nodes"]
    assert type(nodes) is list
    return next(
        node
        for node in nodes
        if node.get("type")
        == "cascade_pinn.mechanisms.m_core_v02_execution_attempt:BoundExecutionAttemptRecord"
    )


def _array_descriptors(metadata: dict[str, object]) -> list[dict[str, object]]:
    graph = metadata["graph"]
    assert type(graph) is dict
    descriptors = graph["arrays"]
    assert type(descriptors) is list
    return descriptors


def test_contract_is_exact_byte_bound_and_formal_execution_is_held(tmp_path: Path) -> None:
    contract = subject.load_m_core_v02_attempt_artifact_contract()
    assert contract.path == subject.M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_PATH
    assert contract.sha256 == hashlib.sha256(contract.path.read_bytes()).hexdigest()
    assert isinstance(contract.document, MappingProxyType)
    assert contract.document["execution_authorized"] is False
    assert contract.document["formal_execution_authorized"] is False
    assert contract.document["execution_scope"] == bound.SOFTWARE_VERIFICATION_FIXTURE
    persistence = contract.document["persistence_boundary"]
    assert isinstance(persistence, Mapping)
    assert persistence["security_scope"] == subject.SOFTWARE_FIXTURE_NONAUTHORITATIVE
    assert persistence["completion_last_receiver_implemented"] is False
    assert persistence["formal_durable_receiver_closed"] is False
    codec = contract.document["codec"]
    assert isinstance(codec, Mapping)
    assert codec["canonical_json"]["json_boolean_substitution_allowed"] is False
    assert tuple(codec["exact_integer_fields"]) == subject._EXACT_JSON_INTEGER_FIELDS
    subject.validate_m_core_v02_attempt_artifact_contract(contract)

    copied = tmp_path / "copied.json"
    copied.write_bytes(contract.path.read_bytes())
    with pytest.raises(subject.MCoreV02AttemptArtifactConfigurationError):
        subject.load_m_core_v02_attempt_artifact_contract(copied)


@pytest.mark.parametrize("terminal_lf_count", [False, True, 2])
def test_contract_terminal_lf_count_requires_exact_integer_one(
    terminal_lf_count: bool | int,
) -> None:
    document = _json_document(subject.M_CORE_V02_ATTEMPT_ARTIFACT_CONFIG_PATH.read_bytes())
    codec = document["codec"]
    assert type(codec) is dict
    canonical_json = codec["canonical_json"]
    assert type(canonical_json) is dict
    canonical_json["terminal_lf_count"] = terminal_lf_count

    with pytest.raises(subject.MCoreV02AttemptArtifactConfigurationError):
        subject._validate_contract_document(document)


def test_success_round_trip_is_lossless_alias_preserving_and_validator_backed(
    execution: bound.BoundQueuedMatchedExecution,
    successful_record: attempt.BoundExecutionAttemptRecord,
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    decoded = subject.decode_m_core_v02_attempt_artifact(success_artifact.files)
    assert decoded.record.status is attempt.ExecutionAttemptStatus.SUCCESS
    assert decoded.record.attempt_artifact_sha256 == successful_record.attempt_artifact_sha256
    assert decoded.record.scientific_result_payload_sha256 == (
        successful_record.scientific_result_payload_sha256
    )
    assert decoded.record.completed_stage_ids == attempt.STAGE_ORDER
    assert (
        decoded.record.successful_outcome is decoded.record.completed_stage_evidence[-1].component
    )
    assert tuple(decoded.record.completed_stage_artifact_sha256_by_id) == attempt.STAGE_ORDER
    assert decoded.stdout == b"\x00arbitrary stdout\xff"
    assert decoded.stderr == b"\xffarbitrary stderr\x00"
    assert decoded.failure_traceback_utf8 is None
    assert decoded.failure_traceback_na_reason == "ATTEMPT_STATUS_SUCCESS"
    bound.validate_m_core_v02_bound_execution(decoded.execution)
    attempt.validate_m_core_v02_execution_attempt_record(decoded.execution, decoded.record)
    assert decoded.execution.semantic_identity.content_sha256 == (
        execution.semantic_identity.content_sha256
    )


def test_artifact_uses_one_gapless_little_endian_binary64_blob(
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    metadata = _json_document(success_artifact.files[subject.ATTEMPT_METADATA_FILE])
    descriptors = _array_descriptors(metadata)
    blob = success_artifact.files[subject.ARRAY_BLOB_FILE]
    assert descriptors
    assert all(descriptor["dtype"] == "<f8" for descriptor in descriptors)
    assert all(descriptor["id"] == f"a{index:06d}" for index, descriptor in enumerate(descriptors))
    assert all(
        descriptor["blob_sha256"] == hashlib.sha256(blob).hexdigest() for descriptor in descriptors
    )
    offset = 0
    for descriptor in descriptors:
        assert descriptor["byte_offset"] == offset
        assert descriptor["byte_length"] == descriptor["element_count"] * 8
        assert descriptor["rank"] == len(descriptor["shape"])
        offset += descriptor["byte_length"]
    assert offset == len(blob)
    values = np.frombuffer(blob, dtype="<f8")
    assert np.all(np.isfinite(values))
    assert not np.any((values == 0.0) & np.signbit(values))


def test_worker_manifest_binds_pre_result_record_and_every_payload_without_post_receipts(
    successful_record: attempt.BoundExecutionAttemptRecord,
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    raw = success_artifact.files[subject.WORKER_MANIFEST_FILE]
    manifest = _json_document(raw)
    assert manifest["identity_phase"] == bound.PRE_RESULT_IDENTITY_PHASE
    assert manifest["attempt_identity_sha256"] == successful_record.attempt_identity.content_sha256
    assert manifest["attempt_record_artifact_sha256"] == successful_record.attempt_artifact_sha256
    assert manifest["security_scope"] == subject.SOFTWARE_FIXTURE_NONAUTHORITATIVE
    assert manifest["execution_authorized"] is False
    for forbidden in (
        b"host_completion_receipt_sha256",
        b"runtime_receipt_sha256",
        b"receiver_completion",
    ):
        assert forbidden not in raw
    for entry in manifest["files"]:
        payload = success_artifact.files[entry["name"]]
        assert entry["byte_length"] == len(payload)
        assert entry["sha256"] == hashlib.sha256(payload).hexdigest()


@pytest.mark.parametrize(
    ("payload", "declared_length"),
    [(b"", False), (b"x", True)],
)
def test_manifest_payload_length_rejects_resigned_boolean_zero_and_one(
    success_artifact: subject.MCoreV02AttemptArtifact,
    payload: bytes,
    declared_length: bool,
) -> None:
    files = _mutable_files(success_artifact)
    _replace_payload(files, subject.STDOUT_FILE, payload)
    manifest = _json_document(files[subject.WORKER_MANIFEST_FILE])
    entries = manifest["files"]
    assert type(entries) is list
    entry = next(item for item in entries if item["name"] == subject.STDOUT_FILE)
    assert len(payload) == int(declared_length)
    entry["byte_length"] = declared_length
    files[subject.WORKER_MANIFEST_FILE] = subject._canonical_json_bytes(manifest)

    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="exact int"):
        subject.decode_m_core_v02_attempt_artifact(files)


@pytest.mark.parametrize("integer_field", ["element_count", "byte_length"])
def test_empty_array_descriptor_rejects_resigned_boolean_zero(
    success_artifact: subject.MCoreV02AttemptArtifact,
    integer_field: str,
) -> None:
    files = _mutable_files(success_artifact)
    metadata = _json_document(files[subject.ATTEMPT_METADATA_FILE])
    descriptors = _array_descriptors(metadata)
    descriptors.append(
        {
            "blob_sha256": hashlib.sha256(files[subject.ARRAY_BLOB_FILE]).hexdigest(),
            "byte_length": 0,
            "byte_offset": len(files[subject.ARRAY_BLOB_FILE]),
            "dtype": "<f8",
            "element_count": 0,
            "id": f"a{len(descriptors):06d}",
            "rank": 1,
            "shape": [0],
        }
    )
    descriptors[-1][integer_field] = False
    _replace_metadata(files, metadata)

    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="exact int"):
        subject.decode_m_core_v02_attempt_artifact(files)


def test_single_element_array_descriptor_rejects_resigned_boolean_one(
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    files = _mutable_files(success_artifact)
    metadata = _json_document(files[subject.ATTEMPT_METADATA_FILE])
    descriptor = next(item for item in _array_descriptors(metadata) if item["element_count"] == 1)
    descriptor["element_count"] = True
    _replace_metadata(files, metadata)

    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="exact int"):
        subject.decode_m_core_v02_attempt_artifact(files)


@pytest.mark.parametrize("mutation", ["byte_offset_false", "rank_true", "shape_true"])
def test_all_other_array_descriptor_integer_fields_reject_boolean_aliases(
    success_artifact: subject.MCoreV02AttemptArtifact,
    mutation: str,
) -> None:
    files = _mutable_files(success_artifact)
    metadata = _json_document(files[subject.ATTEMPT_METADATA_FILE])
    descriptors = _array_descriptors(metadata)
    if mutation == "byte_offset_false":
        descriptor = descriptors[0]
        assert descriptor["byte_offset"] == 0
        descriptor["byte_offset"] = False
    else:
        descriptor = next(
            item for item in descriptors if item["rank"] == 1 and item["shape"] == [1]
        )
        if mutation == "rank_true":
            descriptor["rank"] = True
        else:
            descriptor["shape"] = [True]
    _replace_metadata(files, metadata)

    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="exact int"):
        subject.decode_m_core_v02_attempt_artifact(files)


def test_big_endian_array_is_upstream_unreachable_or_rejected_by_codec(
    successful_record: attempt.BoundExecutionAttemptRecord,
) -> None:
    outcome = successful_record.successful_outcome
    assert outcome is not None
    evidence = outcome.analysis_cumulative_flow
    big_endian = np.asarray(evidence.cumulative_admitted, dtype=np.dtype(">f8"))
    assert big_endian.dtype == np.dtype(">f8")

    with pytest.raises(subject.MCoreV02AttemptArtifactEncodingError, match="little-endian"):
        subject._GraphEncoder().encode(big_endian, path="adversarial.big_endian")

    if big_endian.dtype != np.dtype(np.float64):
        with pytest.raises(TypeError, match="float64 evidence"):
            replace(evidence, cumulative_admitted=big_endian)


def test_failed_round_trip_preserves_exact_prefix_traceback_and_no_scientific_result(
    failed_record_and_traceback: tuple[attempt.BoundExecutionAttemptRecord, bytes],
    failed_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    original_record, original_traceback = failed_record_and_traceback
    decoded = subject.decode_m_core_v02_attempt_artifact(failed_artifact.files)
    assert decoded.record.status is attempt.ExecutionAttemptStatus.FAILED
    assert decoded.record.completed_stage_ids == attempt.STAGE_ORDER[:3]
    assert decoded.record.completed_stage_ids == original_record.completed_stage_ids
    assert decoded.record.successful_outcome is None
    assert decoded.record.scientific_result_payload_sha256 is None
    assert decoded.record.failure_evidence is not None
    assert decoded.record.failure_evidence.content_sha256 == (
        original_record.failure_evidence.content_sha256  # type: ignore[union-attr]
    )
    assert decoded.failure_traceback_utf8 == original_traceback
    assert decoded.failure_traceback_na_reason is None
    assert subject.FAILURE_TRACEBACK_FILE in failed_artifact.files


def test_traceback_presence_and_na_states_fail_closed(
    execution: bound.BoundQueuedMatchedExecution,
    successful_record: attempt.BoundExecutionAttemptRecord,
    failed_record_and_traceback: tuple[attempt.BoundExecutionAttemptRecord, bytes],
) -> None:
    with pytest.raises(subject.MCoreV02AttemptArtifactEncodingError):
        subject.encode_m_core_v02_attempt_artifact(
            execution,
            successful_record,
            stdout=b"",
            stderr=b"",
            failure_traceback_utf8=None,
            failure_traceback_na_reason=None,
        )
    failed_record, traceback_bytes = failed_record_and_traceback
    with pytest.raises(subject.MCoreV02AttemptArtifactEncodingError):
        subject.encode_m_core_v02_attempt_artifact(
            execution,
            failed_record,
            stdout=b"",
            stderr=b"",
            failure_traceback_utf8=traceback_bytes + b"tamper",
            failure_traceback_na_reason=None,
        )
    with pytest.raises(subject.MCoreV02AttemptArtifactEncodingError):
        subject.encode_m_core_v02_attempt_artifact(
            execution,
            failed_record,
            stdout=b"",
            stderr=b"",
            failure_traceback_utf8=traceback_bytes,
            failure_traceback_na_reason="FALSE_NA",
        )


@pytest.mark.parametrize(
    "raw",
    [
        b'{"x":-0.0}\n',
        b'{"x":NaN}\n',
        b'{"x":Infinity}\n',
        b'{"x":null}\n',
    ],
)
def test_json_float_nonfinite_negative_zero_and_null_tokens_are_rejected(raw: bytes) -> None:
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError):
        subject._decode_canonical_json(raw, name="adversarial")


def test_duplicate_json_key_is_rejected(
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    files = _mutable_files(success_artifact)
    manifest = files[subject.WORKER_MANIFEST_FILE]
    files[subject.WORKER_MANIFEST_FILE] = b'{"schema_id":"DUPLICATE",' + manifest[1:]
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="duplicate"):
        subject.decode_m_core_v02_attempt_artifact(files)


def test_truncation_and_unresigned_bit_flip_are_rejected(
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    truncated = _mutable_files(success_artifact)
    blob = truncated[subject.ARRAY_BLOB_FILE]
    _replace_payload(truncated, subject.ARRAY_BLOB_FILE, blob[:-1])
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError):
        subject.decode_m_core_v02_attempt_artifact(truncated)

    flipped = _mutable_files(success_artifact)
    corrupted = bytearray(flipped[subject.ARRAY_BLOB_FILE])
    corrupted[len(corrupted) // 2] ^= 0x01
    flipped[subject.ARRAY_BLOB_FILE] = bytes(corrupted)
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="SHA-256"):
        subject.decode_m_core_v02_attempt_artifact(flipped)


def test_swapped_descriptors_and_unknown_node_tag_are_rejected(
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    swapped = _mutable_files(success_artifact)
    metadata = _json_document(swapped[subject.ATTEMPT_METADATA_FILE])
    descriptors = _array_descriptors(metadata)
    descriptors[0], descriptors[1] = descriptors[1], descriptors[0]
    _replace_metadata(swapped, metadata)
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="ids or order"):
        subject.decode_m_core_v02_attempt_artifact(swapped)

    unknown = _mutable_files(success_artifact)
    metadata = _json_document(unknown[subject.ATTEMPT_METADATA_FILE])
    _record_node(metadata)["tag"] = "PICKLE_OBJECT"
    _replace_metadata(unknown, metadata)
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="unknown"):
        subject.decode_m_core_v02_attempt_artifact(unknown)


def test_forged_alias_unknown_key_and_path_traversal_are_rejected(
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    forged_alias = _mutable_files(success_artifact)
    metadata = _json_document(forged_alias[subject.ATTEMPT_METADATA_FILE])
    graph = metadata["graph"]
    assert type(graph) is dict
    roots = graph["roots"]
    assert type(roots) is dict
    roots["attempt_record"] = {"ref": "n999999"}
    _replace_metadata(forged_alias, metadata)
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="unknown graph"):
        subject.decode_m_core_v02_attempt_artifact(forged_alias)

    unknown_key = _mutable_files(success_artifact)
    metadata = _json_document(unknown_key[subject.ATTEMPT_METADATA_FILE])
    _record_node(metadata)["dynamic_import"] = "os.system"
    _replace_metadata(unknown_key, metadata)
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="keys"):
        subject.decode_m_core_v02_attempt_artifact(unknown_key)

    traversal = _mutable_files(success_artifact)
    manifest = _json_document(traversal[subject.WORKER_MANIFEST_FILE])
    manifest["files"][0]["name"] = "../attempt.meta.json"
    traversal[subject.WORKER_MANIFEST_FILE] = subject._canonical_json_bytes(manifest)
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="order or name"):
        subject.decode_m_core_v02_attempt_artifact(traversal)


def test_two_array_nodes_cannot_forge_aliasing_through_one_descriptor(
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    files = _mutable_files(success_artifact)
    metadata = _json_document(files[subject.ATTEMPT_METADATA_FILE])
    graph = metadata["graph"]
    assert type(graph) is dict
    array_nodes = [node for node in graph["nodes"] if node["tag"] == "NDARRAY"]
    assert len(array_nodes) > 1
    array_nodes[1]["descriptor_id"] = array_nodes[0]["descriptor_id"]
    _replace_metadata(files, metadata)
    with pytest.raises(
        subject.MCoreV02AttemptArtifactValidationError, match="impersonate an alias"
    ):
        subject.decode_m_core_v02_attempt_artifact(files)


def test_tail_bytes_and_offset_overflow_are_rejected_after_digest_resigning(
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    tail = _mutable_files(success_artifact)
    blob = tail[subject.ARRAY_BLOB_FILE] + b"TAILTAIL"
    metadata = _json_document(tail[subject.ATTEMPT_METADATA_FILE])
    for descriptor in _array_descriptors(metadata):
        descriptor["blob_sha256"] = hashlib.sha256(blob).hexdigest()
    _replace_metadata(tail, metadata)
    _replace_payload(tail, subject.ARRAY_BLOB_FILE, blob)
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="tail"):
        subject.decode_m_core_v02_attempt_artifact(tail)

    overflow = _mutable_files(success_artifact)
    metadata = _json_document(overflow[subject.ATTEMPT_METADATA_FILE])
    descriptor = _array_descriptors(metadata)[0]
    descriptor["rank"] = 2
    descriptor["shape"] = [2**62, 8]
    descriptor["element_count"] = 0
    _replace_metadata(overflow, metadata)
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="overflow"):
        subject.decode_m_core_v02_attempt_artifact(overflow)


@pytest.mark.parametrize(
    "binary64",
    [
        struct.pack("<Q", 0x8000000000000000),
        struct.pack("<Q", 0x7FF8000000000000),
        struct.pack("<Q", 0x7FF0000000000000),
    ],
)
def test_negative_zero_nan_and_infinity_array_payloads_are_rejected_after_resigning(
    success_artifact: subject.MCoreV02AttemptArtifact,
    binary64: bytes,
) -> None:
    files = _mutable_files(success_artifact)
    blob = bytearray(files[subject.ARRAY_BLOB_FILE])
    blob[:8] = binary64
    changed_blob = bytes(blob)
    metadata = _json_document(files[subject.ATTEMPT_METADATA_FILE])
    for descriptor in _array_descriptors(metadata):
        descriptor["blob_sha256"] = hashlib.sha256(changed_blob).hexdigest()
    _replace_metadata(files, metadata)
    _replace_payload(files, subject.ARRAY_BLOB_FILE, changed_blob)
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError):
        subject.decode_m_core_v02_attempt_artifact(files)


def test_failed_scientific_summary_and_success_missing_stage_are_rejected(
    failed_artifact: subject.MCoreV02AttemptArtifact,
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    failed = _mutable_files(failed_artifact)
    manifest = _json_document(failed[subject.WORKER_MANIFEST_FILE])
    manifest["scientific_result"] = {"availability": "PRESENT", "sha256": "0" * 64}
    failed[subject.WORKER_MANIFEST_FILE] = subject._canonical_json_bytes(manifest)
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError):
        subject.decode_m_core_v02_attempt_artifact(failed)

    success = _mutable_files(success_artifact)
    metadata = _json_document(success[subject.ATTEMPT_METADATA_FILE])
    record_node = _record_node(metadata)
    raw_fields = record_node["fields"]
    assert type(raw_fields) is list
    completed_ref = next(pair[1]["ref"] for pair in raw_fields if pair[0] == "completed_stage_ids")
    graph = metadata["graph"]
    assert type(graph) is dict
    nodes = graph["nodes"]
    completed_node = next(node for node in nodes if node["id"] == completed_ref)
    completed_node["items"].pop()
    _replace_metadata(success, metadata)
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError):
        subject.decode_m_core_v02_attempt_artifact(success)


def test_unknown_extra_file_and_path_shaped_file_name_are_rejected(
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    files = _mutable_files(success_artifact)
    files["../escape"] = b"forbidden"
    with pytest.raises(subject.MCoreV02AttemptArtifactValidationError, match="invalid file name"):
        subject.decode_m_core_v02_attempt_artifact(files)


def test_exclusive_write_never_overwrites_and_directory_round_trip_is_valid(
    tmp_path: Path,
    success_artifact: subject.MCoreV02AttemptArtifact,
) -> None:
    target = tmp_path.resolve() / "attempt-artifact"
    subject.write_m_core_v02_attempt_artifact(target, success_artifact)
    before = {path.name: path.read_bytes() for path in target.iterdir()}
    with pytest.raises(subject.MCoreV02AttemptArtifactPersistenceError):
        subject.write_m_core_v02_attempt_artifact(target, success_artifact)
    after = {path.name: path.read_bytes() for path in target.iterdir()}
    assert after == before
    decoded = subject.read_m_core_v02_attempt_artifact_directory(target)
    assert decoded.record.status is attempt.ExecutionAttemptStatus.SUCCESS


def test_symlink_or_reparse_parent_is_rejected_when_platform_can_create_one(
    tmp_path: Path,
) -> None:
    real_parent = tmp_path / "real"
    real_parent.mkdir()
    linked_parent = tmp_path / "linked"
    try:
        linked_parent.symlink_to(real_parent, target_is_directory=True)
    except OSError:
        pytest.skip(
            "platform policy does not permit this test process to create a directory symlink"
        )
    with pytest.raises(subject.MCoreV02AttemptArtifactPersistenceError, match="symlink or reparse"):
        subject.read_m_core_v02_attempt_artifact_directory(
            linked_parent.resolve().parent / "linked"
        )


def test_codec_source_has_no_pickle_dynamic_import_or_receiver_completion_claim() -> None:
    source = Path(subject.__file__).read_text(encoding="utf-8")
    assert "import pickle" not in source
    assert "importlib" not in source
    assert "formal urban-road-traffic research execution remains held" in source
    assert "emits no receiver-completion marker" in source
