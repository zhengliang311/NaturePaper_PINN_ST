from __future__ import annotations

import copy
import hashlib
import inspect
import json
import os
from collections.abc import Mapping
from pathlib import Path

import pytest

from cascade_pinn.evaluation import (
    fh1_external_anchor_rfc3161_runtime_identity_v02 as runtime_v02,
)

_EXPECTED_SOURCE_REGISTRY = (
    (
        "runtime_identity_bracket_v02",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_runtime_identity_v02.py",
    ),
    (
        "dual_role_plan_v02",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_plan_v02.py",
    ),
    (
        "r45_provider_material_v01",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_r45_provider_material_v01.py",
    ),
    (
        "r45_configured_profile_v03",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_r45_configured_profile_v03.py",
    ),
    (
        "r45_configured_profile_v04",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_r45_configured_profile_v04.py",
    ),
    (
        "bounded_rfc3161_der_reader_v01",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_response_v01.py",
    ),
    (
        "r45_response_semantic_v03",
        "src/cascade_pinn/evaluation/fh1_external_anchor_rfc3161_r45_response_semantic_v03.py",
    ),
)

# Test-owned oracle: intentionally do not import the implementation's private
# collection, so an omitted or silently renamed denial state fails this suite.
_EXPECTED_FALSE_STATES = frozenset(
    {
        "artifact_self_hash_authenticates_origin",
        "authorization_issued",
        "base_validator_runtime_closure_completeness_established",
        "base_validator_runtime_matches_executing_runtime_established",
        "base_validator_source_closure_completeness_established",
        "base_validator_source_matches_executing_source_established",
        "caller_supplied_execution_inputs_accepted",
        "complete_native_library_closure_established",
        "complete_python_import_closure_established",
        "complete_validator_source_established",
        "configured_project_request_preimage_used",
        "crl_acquisition_allowed",
        "crl_currentness_evaluated",
        "cross_machine_pooling_allowed",
        "dynamic_response_profile_empirically_confirmed",
        "dynamic_signer_status_evaluated",
        "executing_source_and_runtime_identity_established",
        "external_anchor_validated",
        "initial_validation_at_captured",
        "loaded_memory_attested",
        "local_wall_clock_is_external_time_authority",
        "machine_equivalence_established",
        "network_acquisition_allowed",
        "network_activity",
        "network_submission_allowed",
        "present_crl_freshness_established",
        "process_image_matches_reported_python_executable_established",
        "process_termination_artifact_guaranteed",
        "production_qualified",
        "project_artifact_eligible",
        "project_request_preimage_bound",
        "prospective_plan_bound",
        "provider_profile_authorized",
        "registered_operation_is_validation",
        "report_issuance_allowed",
        "report_issued",
        "research_execution_allowed",
        "rfc3161_transaction_observed",
        "runtime_identity_bracket_closed",
        "scientific_claim_authorized",
        "system_clock_trust_established",
        "timestamp_request_generated",
        "timestamp_response_observed",
        "timestamp_token_validated",
        "transaction_artifact_schemas_bound",
        "validation_performed",
    }
)

_EXPECTED_SCOPES = {
    "artifact_persistence_scope": "IN_MEMORY_RETURN_ONLY_NO_DURABLE_WRITE",
    "diagnostic_scope": (
        "ENUMERATED_FILES_AND_LOCAL_RUNTIME_DIAGNOSTICS_ONLY_NOT_EXECUTING_IDENTITY"
    ),
    "network_activity_scope": (
        "NO_EXPLICIT_SOCKET_OR_HTTP_NETWORK_BACKED_STORAGE_AND_PROCESS_ACTIVITY_NOT_MONITORED"
    ),
    "source_observation_scope": "SEVEN_LISTED_FILES_SEQUENTIAL_NOT_COMPLETE_OR_ATOMIC",
    "wall_clock_scope": "LOCAL_DIAGNOSTIC_STRINGS_ONLY_NOT_ORDERING_OR_AUTHORITY",
}

_SEAL_DOMAIN = b"FH1-RFC3161-NONAUTH-RUNTIME-IDENTITY-BRACKET-v0.2\x00"
_OPERATION_DOMAIN = b"FH1-RFC3161-SHA256-PRE-OBSERVATION-DIAGNOSTIC-v0.2\x00"


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def _resign(record: dict[str, object]) -> bytes:
    body = copy.deepcopy(record)
    body.pop("seal", None)
    body_sha256 = hashlib.sha256(_SEAL_DOMAIN + _canonical(body)).hexdigest()
    body["seal"] = {
        "algorithm": "SHA-256",
        "body_sha256": body_sha256,
        "domain": runtime_v02.SCHEMA_VERSION,
    }
    return _canonical(body)


@pytest.fixture(scope="module")
def baseline_bytes() -> bytes:
    artifact = runtime_v02.execute_fh1_rfc3161_non_authorizing_runtime_bracket_v02()
    return runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02(artifact)


@pytest.fixture()
def baseline_record(baseline_bytes: bytes) -> dict[str, object]:
    return json.loads(baseline_bytes)


@pytest.fixture()
def stable_observation(baseline_record: dict[str, object]) -> dict[str, object]:
    pre = baseline_record["pre"]
    assert isinstance(pre, dict)
    assert pre["status"] == "SUCCEEDED"
    observation = pre["observation"]
    assert isinstance(observation, dict)
    return copy.deepcopy(observation)


def _record(artifact: runtime_v02.FH1RFC3161NonAuthorizingRuntimeBracketV02) -> dict[str, object]:
    raw = runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02(artifact)
    replayed = runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(raw)
    assert runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02(replayed) == raw
    return json.loads(raw)


def test_public_executor_is_zero_argument_and_rejects_caller_controlled_inputs() -> None:
    executor = runtime_v02.execute_fh1_rfc3161_non_authorizing_runtime_bracket_v02
    assert inspect.signature(executor).parameters == {}
    for name, value in {
        "root": ".",
        "path": "candidate",
        "expected_sha256": "0" * 64,
        "profile": object(),
        "environment": {},
        "argv": (),
        "callback": lambda: None,
        "receipt": b"{}\n",
    }.items():
        with pytest.raises(TypeError):
            executor(**{name: value})  # type: ignore[call-arg]


def test_success_orders_pre_one_registered_operation_then_post(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    capture_calls = 0
    original_capture = runtime_v02._capture_observation
    original_operation = runtime_v02._run_registered_operation

    def capture() -> dict[str, object]:
        nonlocal capture_calls
        capture_calls += 1
        events.append("PRE" if capture_calls == 1 else "POST")
        return original_capture()

    def operation(pre_sha256: str) -> dict[str, object]:
        events.append("OPERATION")
        return original_operation(pre_sha256)

    monkeypatch.setattr(runtime_v02, "_capture_observation", capture)
    monkeypatch.setattr(runtime_v02, "_run_registered_operation", operation)
    record = _record(runtime_v02.execute_fh1_rfc3161_non_authorizing_runtime_bracket_v02())

    assert events == ["PRE", "OPERATION", "POST"]
    assert record["attempt_state"] == runtime_v02.OBSERVED_STATE
    assert record["failure_codes"] == []
    assert record["pre_post_listed_observation_equal"] is True
    assert record["pre"]["status"] == "SUCCEEDED"  # type: ignore[index]
    assert record["operation"]["status"] == "SUCCEEDED"  # type: ignore[index]
    assert record["post"]["status"] == "SUCCEEDED"  # type: ignore[index]
    result = record["operation"]["result"]  # type: ignore[index]
    pre_digest = record["pre"]["observation"]["observation_identity_sha256"]  # type: ignore[index]
    assert result["operation_id"] == runtime_v02.REGISTERED_OPERATION_ID
    assert result["input_pre_observation_sha256"] == pre_digest
    assert (
        result["output_sha256"]
        == hashlib.sha256(_OPERATION_DOMAIN + bytes.fromhex(pre_digest)).hexdigest()
    )


def test_pre_exception_records_failed_closed_attempt_skips_operation_and_runs_post_once(
    monkeypatch: pytest.MonkeyPatch, stable_observation: dict[str, object]
) -> None:
    captures = 0
    operations = 0

    def capture() -> dict[str, object]:
        nonlocal captures
        captures += 1
        if captures == 1:
            raise RuntimeError("sensitive PRE detail must not be serialized")
        return copy.deepcopy(stable_observation)

    def forbidden_operation(_pre_sha256: str) -> dict[str, object]:
        nonlocal operations
        operations += 1
        raise AssertionError("operation must not run after PRE failure")

    monkeypatch.setattr(runtime_v02, "_capture_observation", capture)
    monkeypatch.setattr(runtime_v02, "_run_registered_operation", forbidden_operation)
    artifact = runtime_v02.execute_fh1_rfc3161_non_authorizing_runtime_bracket_v02()
    raw = runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02(artifact)
    record = _record(artifact)

    assert captures == 2
    assert operations == 0
    assert record["attempt_state"] == runtime_v02.FAILED_STATE
    assert record["failure_codes"] == [
        "PRE_UNEXPECTED_EXCEPTION",
        "OPERATION_NOT_RUN_AFTER_PRE_FAILURE",
    ]
    assert record["pre"]["status"] == "FAILED"  # type: ignore[index]
    assert record["operation"]["status"] == "NOT_RUN"  # type: ignore[index]
    assert record["post"]["status"] == "SUCCEEDED"  # type: ignore[index]
    assert b"sensitive PRE detail" not in raw


def test_operation_exception_records_failed_closed_attempt_and_runs_post_once(
    monkeypatch: pytest.MonkeyPatch, stable_observation: dict[str, object]
) -> None:
    captures = 0
    operations = 0

    def capture() -> dict[str, object]:
        nonlocal captures
        captures += 1
        return copy.deepcopy(stable_observation)

    def operation(_pre_sha256: str) -> dict[str, object]:
        nonlocal operations
        operations += 1
        raise runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error(
            "SYNTHETIC", "private operation detail"
        )

    monkeypatch.setattr(runtime_v02, "_capture_observation", capture)
    monkeypatch.setattr(runtime_v02, "_run_registered_operation", operation)
    artifact = runtime_v02.execute_fh1_rfc3161_non_authorizing_runtime_bracket_v02()
    raw = runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02(artifact)
    record = _record(artifact)

    assert captures == 2
    assert operations == 1
    assert record["attempt_state"] == runtime_v02.FAILED_STATE
    assert record["failure_codes"] == ["OPERATION_SYNTHETIC"]
    assert record["operation"]["status"] == "FAILED"  # type: ignore[index]
    assert record["post"]["status"] == "SUCCEEDED"  # type: ignore[index]
    assert b"private operation detail" not in raw


def test_post_exception_returns_replayable_failed_closed_attempt(
    monkeypatch: pytest.MonkeyPatch, stable_observation: dict[str, object]
) -> None:
    captures = 0
    operations = 0

    def capture() -> dict[str, object]:
        nonlocal captures
        captures += 1
        if captures == 2:
            raise OSError("private POST detail")
        return copy.deepcopy(stable_observation)

    original_operation = runtime_v02._run_registered_operation

    def operation(pre_sha256: str) -> dict[str, object]:
        nonlocal operations
        operations += 1
        return original_operation(pre_sha256)

    monkeypatch.setattr(runtime_v02, "_capture_observation", capture)
    monkeypatch.setattr(runtime_v02, "_run_registered_operation", operation)
    artifact = runtime_v02.execute_fh1_rfc3161_non_authorizing_runtime_bracket_v02()
    raw = runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02(artifact)
    record = _record(artifact)

    assert captures == 2
    assert operations == 1
    assert record["attempt_state"] == runtime_v02.FAILED_STATE
    assert record["failure_codes"] == ["POST_UNEXPECTED_EXCEPTION"]
    assert record["operation"]["status"] == "SUCCEEDED"  # type: ignore[index]
    assert record["post"]["status"] == "FAILED"  # type: ignore[index]
    assert b"private POST detail" not in raw


def test_load_and_getters_are_pure_in_memory(
    baseline_bytes: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("pure replay must not capture, operate, or access a file")

    monkeypatch.setattr(runtime_v02, "_capture_observation", forbidden)
    monkeypatch.setattr(runtime_v02, "_run_registered_operation", forbidden)
    monkeypatch.setattr(runtime_v02.os, "open", forbidden)
    monkeypatch.setattr(runtime_v02.os, "lstat", forbidden)
    artifact = runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(baseline_bytes)

    assert (
        runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02(artifact)
        == baseline_bytes
    )
    record = runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_record_v02(artifact)
    assert record["schema_version"] == runtime_v02.SCHEMA_VERSION


def test_schema_uses_test_owned_source_registry_false_states_and_scopes(
    baseline_record: dict[str, object],
) -> None:
    expected_registry = [
        {"member_id": member_id, "relative_path": relative_path}
        for member_id, relative_path in _EXPECTED_SOURCE_REGISTRY
    ]
    assert baseline_record["source_registry"] == expected_registry
    assert baseline_record["source_registry_fixed_by_module"] is True
    assert baseline_record["registered_operation_fixed_by_module"] is True
    assert baseline_record["registered_operation_id"] == runtime_v02.REGISTERED_OPERATION_ID
    assert {key for key, value in baseline_record.items() if value is False} == (
        _EXPECTED_FALSE_STATES
    )
    assert {key: baseline_record[key] for key in _EXPECTED_SCOPES} == _EXPECTED_SCOPES

    for phase_name in ("pre", "post"):
        phase = baseline_record[phase_name]
        assert isinstance(phase, dict)
        observation = phase["observation"]
        assert isinstance(observation, dict)
        assert [
            (item["member_id"], item["relative_path"])
            for item in observation["listed_source_members"]
        ] == list(_EXPECTED_SOURCE_REGISTRY)


@pytest.mark.parametrize(("phase", "bad_status"), (("pre", []), ("operation", {})))
def test_nonhashable_status_is_a_domain_schema_error(
    baseline_record: dict[str, object], phase: str, bad_status: object
) -> None:
    mutated = copy.deepcopy(baseline_record)
    mutated[phase]["status"] = bad_status  # type: ignore[index]
    raw = _resign(mutated)
    with pytest.raises(
        runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error,
        match="SCHEMA",
    ) as captured:
        runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(raw)
    assert captured.value.code == "SCHEMA"


def test_aggregate_source_budget_rejects_next_file_before_open_or_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = tmp_path / "one.bin"
    second = tmp_path / "two.bin"
    first.write_bytes(b"abc")
    second.write_bytes(b"defg")
    opened: list[str] = []
    original_open = runtime_v02.os.open

    def observed_open(path: str, flags: int) -> int:
        opened.append(os.path.normcase(os.path.abspath(path)))
        return original_open(path, flags)

    monkeypatch.setattr(runtime_v02, "_release_root", lambda: str(tmp_path))
    monkeypatch.setattr(runtime_v02, "_SOURCE_MEMBERS", (("one", "one.bin"), ("two", "two.bin")))
    monkeypatch.setattr(runtime_v02, "MAX_SOURCE_FILE_BYTES", 100)
    monkeypatch.setattr(runtime_v02, "MAX_SOURCE_TOTAL_BYTES", 5)
    monkeypatch.setattr(runtime_v02.os, "open", observed_open)

    with pytest.raises(
        runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error,
        match="RESOURCE_LIMIT",
    ) as captured:
        runtime_v02._source_records()
    assert captured.value.code == "RESOURCE_LIMIT"
    assert opened == [os.path.normcase(os.path.abspath(first))]
    assert os.path.normcase(os.path.abspath(second)) not in opened


def test_transient_file_drift_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    candidate = tmp_path / "candidate.bin"
    candidate.write_bytes(b"stable-at-start")
    original_lstat = runtime_v02.os.lstat
    calls = 0

    def drifting_lstat(path: str) -> os.stat_result:
        nonlocal calls
        calls += 1
        if calls == 2:
            candidate.write_bytes(b"changed-after-descriptor-observation")
        return original_lstat(path)

    monkeypatch.setattr(runtime_v02.os, "lstat", drifting_lstat)
    with pytest.raises(
        runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error,
        match="FILE_DRIFT",
    ) as captured:
        runtime_v02._read_stable_regular_file(
            str(candidate), label="transient source or executable", maximum=1024
        )
    assert calls == 2
    assert captured.value.code == "FILE_DRIFT"


def test_loader_rejects_noncanonical_duplicate_and_oversized_json(baseline_bytes: bytes) -> None:
    with pytest.raises(TypeError):
        runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(
            bytearray(baseline_bytes)  # type: ignore[arg-type]
        )

    duplicate = b'{"attempt_state":null,' + baseline_bytes[1:]
    with pytest.raises(
        runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error,
        match="CANONICAL_JSON",
    ):
        runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(duplicate)

    pretty = json.dumps(json.loads(baseline_bytes), sort_keys=True).encode("utf-8") + b"\n"
    with pytest.raises(
        runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error,
        match="ARTIFACT_ENCODING",
    ):
        runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(pretty)

    oversized = b" " * runtime_v02.MAX_ARTIFACT_BYTES + b"{}\n"
    with pytest.raises(
        runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error,
        match="ARTIFACT_ENCODING",
    ):
        runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(oversized)


def test_stale_seal_and_resigned_authority_or_scope_tampering_fail_closed(
    baseline_record: dict[str, object],
) -> None:
    stale = copy.deepcopy(baseline_record)
    stale["pre"]["observation"]["capture_started_utc"] = "2000-01-01T00:00:00.000000Z"  # type: ignore[index]
    with pytest.raises(
        runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error,
        match="SEAL",
    ) as captured:
        runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(_canonical(stale))
    assert captured.value.code == "SEAL"

    for field in sorted(_EXPECTED_FALSE_STATES):
        promoted = copy.deepcopy(baseline_record)
        promoted[field] = True
        with pytest.raises(
            runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error,
            match="AUTHORITY_STATE",
        ):
            runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(_resign(promoted))

    for field in sorted(_EXPECTED_SCOPES):
        widened = copy.deepcopy(baseline_record)
        widened[field] = "COMPLETE_OR_AUTHORIZING"
        with pytest.raises(
            runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error,
            match="SCHEMA",
        ):
            runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(_resign(widened))


def test_valid_self_reseal_is_not_origin_authentication(
    baseline_record: dict[str, object],
) -> None:
    forged = copy.deepcopy(baseline_record)
    forged["pre"]["observation"]["capture_started_utc"] = "2000-01-01T00:00:00.000000Z"  # type: ignore[index]
    raw = _resign(forged)
    artifact = runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(raw)
    record = runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_record_v02(artifact)
    assert record["artifact_self_hash_authenticates_origin"] is False
    assert record["wall_clock_scope"] == _EXPECTED_SCOPES["wall_clock_scope"]


def test_returned_record_is_recursively_immutable(baseline_bytes: bytes) -> None:
    artifact = runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(baseline_bytes)
    record = runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_record_v02(artifact)
    assert isinstance(record, Mapping)
    with pytest.raises(TypeError):
        record["schema_version"] = "changed"  # type: ignore[index]
    pre = record["pre"]
    assert isinstance(pre, Mapping)
    with pytest.raises(TypeError):
        pre["status"] = "FAILED"  # type: ignore[index]
    source_members = pre["observation"]["listed_source_members"]  # type: ignore[index]
    assert isinstance(source_members, tuple)
    with pytest.raises(TypeError):
        source_members[0]["sha256"] = "0" * 64  # type: ignore[index]


def test_exact_carrier_type_provenance_and_tamper_are_replayed(baseline_bytes: bytes) -> None:
    forged = runtime_v02.FH1RFC3161NonAuthorizingRuntimeBracketV02(baseline_bytes, object())
    with pytest.raises(
        runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error,
        match="PROVENANCE",
    ):
        runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02(forged)

    class CarrierSubclass(runtime_v02.FH1RFC3161NonAuthorizingRuntimeBracketV02):
        pass

    subclass = CarrierSubclass(baseline_bytes, object())
    with pytest.raises(TypeError):
        runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02(subclass)

    valid = runtime_v02.load_fh1_rfc3161_non_authorizing_runtime_bracket_v02(baseline_bytes)
    with pytest.raises(AttributeError):
        valid._exact_bytes = b"{}\n"  # type: ignore[misc]
    object.__setattr__(valid, "_exact_bytes", b"{}\n")
    with pytest.raises(runtime_v02.FH1ExternalAnchorRFC3161RuntimeIdentityV02Error):
        runtime_v02.get_fh1_rfc3161_non_authorizing_runtime_bracket_bytes_v02(valid)
