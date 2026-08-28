from __future__ import annotations

import hashlib
import json
from dataclasses import FrozenInstanceError

import pytest

from cascade_pinn.sumo.run_manifest import (
    COMPLETION_ARTIFACT_NAME,
    EXECUTION_TRACE_SCHEMA_VERSION,
    LAUNCH_ARTIFACT_NAME,
    PASS_CRITICAL_OUTPUT_PATHS,
    PLAN_TEMPLATE_SCHEMA_VERSION,
    ArtifactAvailability,
    CompletionManifest,
    CompletionStatus,
    HardGateResult,
    HardGateStatus,
    LaunchManifest,
    ManifestArtifactReceipt,
    ManifestError,
    MissingArtifactReason,
    OutputFileHash,
    VerifiedCompletionManifest,
    VerifiedLaunchManifest,
    verify_completion_manifest_bytes,
    verify_launch_manifest_bytes,
)


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("ascii")).hexdigest()


def _canonical(payload: object) -> bytes:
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


def _launch(**overrides: object) -> LaunchManifest:
    values = {
        "run_id": "t2-run-001",
        "source_commit": "a" * 40,
        "contract_sha256": _sha("contract"),
        "config_sha256": _sha("config"),
        "compiled_network_sha256": _sha("network"),
        "route_sha256": _sha("route"),
        "environment_sha256": _sha("environment"),
        "runtime_option_lock_sha256": _sha("option-lock"),
        "runtime_option_readback_sha256": _sha("option-readback"),
        "prelaunch_traci_trace_record_count": 24,
        "prelaunch_traci_trace_head_sha256": _sha("prelaunch-trace"),
        "mapping_bundle_sha256": _sha("mapping"),
        "baseline_state_sha256": _sha("baseline"),
        "expected_lane_states_sha256": _sha("expected"),
        "plan_template_schema": PLAN_TEMPLATE_SCHEMA_VERSION,
        "execution_trace_schema": EXECUTION_TRACE_SCHEMA_VERSION,
        "adapter_plan_template_sha256": _sha("adapter-plan"),
        "seed": 26082701,
        "scenario_pair_id": "smoke-pair-001",
        "arm_id": "EVENT",
        "severity_id": "PARTIAL_ONE_OF_TWO_LANES",
        "started_at_utc": "2026-08-27T01:02:03Z",
    }
    values.update(overrides)
    return LaunchManifest(**values)


def _receipt(
    raw: bytes,
    *,
    artifact_name: str,
    **overrides: object,
) -> ManifestArtifactReceipt:
    values = {
        "artifact_name": artifact_name,
        "byte_count": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "flush_sequence": 9,
        "acknowledged": True,
        "closed": True,
    }
    values.update(overrides)
    return ManifestArtifactReceipt(**values)


def _verified_launch(**overrides: object) -> VerifiedLaunchManifest:
    manifest = _launch(**overrides)
    raw = manifest.canonical_json_bytes()
    return verify_launch_manifest_bytes(
        raw,
        durable_receipt=_receipt(raw, artifact_name=LAUNCH_ARTIFACT_NAME),
    )


def _pass_outputs(
    launch: VerifiedLaunchManifest,
    *,
    terminal_sha256: str,
    statistic_sha256: str,
) -> tuple[OutputFileHash, ...]:
    records = []
    for path in PASS_CRITICAL_OUTPUT_PATHS:
        digest = _sha(path)
        if path == LAUNCH_ARTIFACT_NAME:
            digest = launch.artifact_sha256
        elif path == "terminal_state_audit.json":
            digest = terminal_sha256
        elif path == "statistic-output.xml":
            digest = statistic_sha256
        records.append(OutputFileHash(path, digest))
    return tuple(sorted(records, key=lambda item: item.relative_path))


def _completion(
    launch: VerifiedLaunchManifest,
    **overrides: object,
) -> CompletionManifest:
    terminal_sha256 = _sha("terminal")
    statistic_sha256 = _sha("statistic")
    values = {
        "launch": launch,
        "ended_at_utc": "2026-08-27T03:00:00Z",
        "exit_code": 0,
        "completion_status": CompletionStatus.COMPLETED_PASS,
        "execution_trace_schema": EXECUTION_TRACE_SCHEMA_VERSION,
        "adapter_execution_trace_record_count": 50000,
        "adapter_execution_trace_head_sha256": _sha("trace-head"),
        "terminal_state_audit": ArtifactAvailability.available(terminal_sha256),
        "statistic_output": ArtifactAvailability.available(statistic_sha256),
        "output_file_hashes": _pass_outputs(
            launch,
            terminal_sha256=terminal_sha256,
            statistic_sha256=statistic_sha256,
        ),
        "hard_gate_summary": (
            HardGateResult("adapter_integrity", HardGateStatus.PASS),
            HardGateResult("native_safety", HardGateStatus.PASS),
        ),
    }
    values.update(overrides)
    return CompletionManifest(**values)


def _failure_completion(
    launch: VerifiedLaunchManifest,
) -> CompletionManifest:
    return _completion(
        launch,
        exit_code=0,
        completion_status=CompletionStatus.COMPLETED_HARD_FAILURE,
        terminal_state_audit=ArtifactAvailability.missing(
            MissingArtifactReason.ARTIFACT_VALIDATION_FAILED
        ),
        statistic_output=ArtifactAvailability.missing(
            MissingArtifactReason.NATIVE_OUTPUT_NOT_CLOSED
        ),
        output_file_hashes=(
            OutputFileHash(LAUNCH_ARTIFACT_NAME, launch.artifact_sha256),
        ),
        hard_gate_summary=(
            HardGateResult(
                "adapter_integrity",
                HardGateStatus.FAIL,
                "TRACE_CHAIN_FAILURE",
            ),
        ),
    )


def _aborted_completion(
    launch: VerifiedLaunchManifest,
) -> CompletionManifest:
    return _completion(
        launch,
        exit_code=-9,
        completion_status=CompletionStatus.PROCESS_ABORTED_WITH_PARTIAL_EVIDENCE,
        adapter_execution_trace_record_count=0,
        adapter_execution_trace_head_sha256=(
            launch.manifest.adapter_plan_template_sha256
        ),
        terminal_state_audit=ArtifactAvailability.missing(
            MissingArtifactReason.NOT_PRODUCED_BEFORE_PROCESS_ABORT
        ),
        statistic_output=ArtifactAvailability.missing(
            MissingArtifactReason.NOT_PRODUCED_BEFORE_PROCESS_ABORT
        ),
        output_file_hashes=(
            OutputFileHash(LAUNCH_ARTIFACT_NAME, launch.artifact_sha256),
        ),
        hard_gate_summary=(
            HardGateResult(
                "terminal_audit",
                HardGateStatus.NOT_EVALUATED,
                "PROCESS_ABORTED",
            ),
        ),
    )


def _rehash_launch_payload(payload: dict[str, object]) -> bytes:
    preimage = dict(payload)
    preimage.pop("launch_manifest_sha256", None)
    payload["launch_manifest_sha256"] = hashlib.sha256(
        _canonical(preimage)
    ).hexdigest()
    return _canonical(payload)


def _rehash_completion_payload(payload: dict[str, object]) -> bytes:
    preimage = dict(payload)
    preimage.pop("completion_manifest_sha256", None)
    payload["completion_manifest_sha256"] = hashlib.sha256(
        _canonical(preimage)
    ).hexdigest()
    return _canonical(payload)


def test_launch_is_deterministic_frozen_and_self_hash_excludes_itself() -> None:
    launch = _launch()
    preimage = launch.payload_without_self_hash()

    assert "launch_manifest_sha256" not in preimage
    assert launch.launch_manifest_sha256 == hashlib.sha256(_canonical(preimage)).hexdigest()
    assert launch.canonical_json_bytes() == launch.canonical_json_bytes()
    assert launch.canonical_json_bytes().endswith(b"\n")
    assert b"\r" not in launch.canonical_json_bytes()
    with pytest.raises(FrozenInstanceError):
        launch.run_id = "changed"


def test_launch_verifier_binds_self_hash_and_full_artifact_hash_separately() -> None:
    verified = _verified_launch()

    assert verified.manifest.launch_manifest_sha256 != verified.artifact_sha256
    assert verified.artifact_sha256 == hashlib.sha256(verified.artifact_bytes).hexdigest()
    assert verified.artifact_bytes == verified.manifest.canonical_json_bytes()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_commit", "A" * 40),
        ("contract_sha256", "A" * 64),
        ("prelaunch_traci_trace_record_count", 0),
        ("prelaunch_traci_trace_record_count", True),
        ("plan_template_schema", "1.0.0"),
        ("execution_trace_schema", "2.0.0"),
        ("seed", 0),
        ("seed", True),
        ("arm_id", "event"),
        ("severity_id", "HALF"),
        ("started_at_utc", "2026-08-27T01:02:03+00:00"),
        ("started_at_utc", "2026-02-30T01:02:03Z"),
    ],
)
def test_launch_rejects_nonfrozen_values_and_inexact_types(
    field: str,
    value: object,
) -> None:
    with pytest.raises((TypeError, ValueError)):
        _launch(**{field: value})


def test_launch_tamper_without_rehash_is_rejected() -> None:
    launch = _launch()
    payload = launch.artifact_payload()
    payload["run_id"] = "t2-run-tampered"
    raw = _canonical(payload)

    with pytest.raises(ManifestError, match="self-hash mismatch"):
        verify_launch_manifest_bytes(
            raw,
            durable_receipt=_receipt(raw, artifact_name=LAUNCH_ARTIFACT_NAME),
        )


def test_launch_rehash_forgery_fails_the_original_durable_receipt() -> None:
    launch = _launch()
    original = launch.canonical_json_bytes()
    payload = launch.artifact_payload()
    payload["run_id"] = "t2-run-rehashed"
    forged = _rehash_launch_payload(payload)

    with pytest.raises(ManifestError, match="durable validation"):
        verify_launch_manifest_bytes(
            forged,
            durable_receipt=_receipt(original, artifact_name=LAUNCH_ARTIFACT_NAME),
        )


@pytest.mark.parametrize("variant", ["bom", "crlf", "pretty", "missing_lf"])
def test_launch_noncanonical_byte_forms_are_rejected(variant: str) -> None:
    raw = _launch().canonical_json_bytes()
    variants = {
        "bom": b"\xef\xbb\xbf" + raw,
        "crlf": raw.replace(b"\n", b"\r\n"),
        "pretty": json.dumps(json.loads(raw), indent=2).encode("utf-8") + b"\n",
        "missing_lf": raw[:-1],
    }
    changed = variants[variant]

    with pytest.raises(ManifestError):
        verify_launch_manifest_bytes(
            changed,
            durable_receipt=_receipt(changed, artifact_name=LAUNCH_ARTIFACT_NAME),
        )


@pytest.mark.parametrize("mutation", ["missing", "extra", "dynamic_vehicle"])
def test_launch_exact_top_level_schema_rejects_key_drift(mutation: str) -> None:
    payload = _launch().artifact_payload()
    if mutation == "missing":
        payload.pop("route_sha256")
    elif mutation == "extra":
        payload["extra"] = "forbidden"
    else:
        payload["runtime_vehicle_ids"] = ["veh-1"]
    raw = _rehash_launch_payload(payload)

    with pytest.raises(ManifestError, match="keys differ"):
        verify_launch_manifest_bytes(
            raw,
            durable_receipt=_receipt(raw, artifact_name=LAUNCH_ARTIFACT_NAME),
        )


def test_launch_duplicate_json_key_is_rejected_before_hash_validation() -> None:
    raw = _launch().canonical_json_bytes()
    duplicate = raw.replace(b'"arm_id":', b'"arm_id":"EVENT","arm_id":', 1)

    with pytest.raises(ManifestError, match="duplicate JSON object key"):
        verify_launch_manifest_bytes(
            duplicate,
            durable_receipt=_receipt(duplicate, artifact_name=LAUNCH_ARTIFACT_NAME),
        )


def test_completion_pass_is_deterministic_and_round_trips_strictly() -> None:
    launch = _verified_launch()
    completion = _completion(launch)
    raw = completion.canonical_json_bytes()
    verified = verify_completion_manifest_bytes(
        raw,
        launch=launch,
        durable_receipt=_receipt(raw, artifact_name=COMPLETION_ARTIFACT_NAME),
    )

    assert isinstance(verified, VerifiedCompletionManifest)
    assert verified.manifest == completion
    assert "completion_manifest_sha256" not in completion.payload_without_self_hash()
    assert completion.completion_manifest_sha256 == hashlib.sha256(
        _canonical(completion.payload_without_self_hash())
    ).hexdigest()
    assert completion.run_id == launch.manifest.run_id
    assert completion.launch_manifest_sha256 == launch.manifest.launch_manifest_sha256


def test_all_three_completion_statuses_have_consistent_valid_forms() -> None:
    launch = _verified_launch()

    for completion in (
        _completion(launch),
        _failure_completion(launch),
        _aborted_completion(launch),
    ):
        raw = completion.canonical_json_bytes()
        verified = verify_completion_manifest_bytes(
            raw,
            launch=launch,
            durable_receipt=_receipt(raw, artifact_name=COMPLETION_ARTIFACT_NAME),
        )
        assert verified.manifest.completion_status is completion.completion_status


def test_completed_pass_requires_zero_exit_nonempty_trace_and_all_gates_pass() -> None:
    launch = _verified_launch()
    with pytest.raises(ValueError, match="exit_code zero"):
        _completion(launch, exit_code=1)
    with pytest.raises(ValueError, match="non-empty execution trace"):
        _completion(
            launch,
            adapter_execution_trace_record_count=0,
            adapter_execution_trace_head_sha256=(
                launch.manifest.adapter_plan_template_sha256
            ),
        )
    with pytest.raises(ValueError, match="every hard gate"):
        _completion(
            launch,
            hard_gate_summary=(
                HardGateResult("gate", HardGateStatus.FAIL, "GATE_FAILED"),
            ),
        )


def test_completed_pass_requires_terminal_statistic_and_critical_artifacts() -> None:
    launch = _verified_launch()
    terminal_missing = ArtifactAvailability.missing(
        MissingArtifactReason.ARTIFACT_VALIDATION_FAILED
    )
    outputs_without_terminal = tuple(
        item
        for item in _completion(launch).output_file_hashes
        if item.relative_path != "terminal_state_audit.json"
    )
    with pytest.raises(ValueError, match="terminal-state evidence"):
        _completion(
            launch,
            terminal_state_audit=terminal_missing,
            output_file_hashes=outputs_without_terminal,
        )

    outputs_without_readback = tuple(
        item
        for item in _completion(launch).output_file_hashes
        if item.relative_path != "runtime_option_readback.json"
    )
    with pytest.raises(ValueError, match="missing critical artifacts"):
        _completion(launch, output_file_hashes=outputs_without_readback)


def test_failure_and_abort_statuses_enforce_their_distinguishing_evidence() -> None:
    launch = _verified_launch()
    with pytest.raises(ValueError, match="failed hard gate"):
        _completion(
            launch,
            completion_status=CompletionStatus.COMPLETED_HARD_FAILURE,
        )
    with pytest.raises(ValueError, match="nonzero exit code"):
        _completion(
            launch,
            completion_status=(
                CompletionStatus.PROCESS_ABORTED_WITH_PARTIAL_EVIDENCE
            ),
        )
    with pytest.raises(ValueError, match="not-evaluated hard gate"):
        _completion(
            launch,
            exit_code=5,
            completion_status=(
                CompletionStatus.PROCESS_ABORTED_WITH_PARTIAL_EVIDENCE
            ),
        )


def test_zero_record_trace_head_is_exactly_the_plan_template_genesis() -> None:
    launch = _verified_launch()
    with pytest.raises(ValueError, match="plan-template genesis"):
        _completion(
            launch,
            exit_code=-1,
            completion_status=(
                CompletionStatus.PROCESS_ABORTED_WITH_PARTIAL_EVIDENCE
            ),
            adapter_execution_trace_record_count=0,
            adapter_execution_trace_head_sha256=_sha("wrong-genesis"),
            hard_gate_summary=(
                HardGateResult(
                    "trace",
                    HardGateStatus.NOT_EVALUATED,
                    "PROCESS_ABORTED",
                ),
            ),
        )


def test_completion_time_cannot_precede_immutable_launch_time() -> None:
    with pytest.raises(ValueError, match="must not precede"):
        _completion(_verified_launch(), ended_at_utc="2026-08-27T01:02:02Z")


def test_artifact_availability_is_exact_hash_or_null_with_reason() -> None:
    assert ArtifactAvailability.available(_sha("available")).payload() == {
        "reason": None,
        "sha256": _sha("available"),
    }
    assert ArtifactAvailability.missing(
        MissingArtifactReason.HASH_UNAVAILABLE
    ).payload() == {"reason": "HASH_UNAVAILABLE", "sha256": None}
    with pytest.raises(TypeError, match="exact missing reason"):
        ArtifactAvailability(None, "HASH_UNAVAILABLE")
    with pytest.raises(ValueError, match="null missing reason"):
        ArtifactAvailability(
            _sha("available"),
            MissingArtifactReason.HASH_UNAVAILABLE,
        )


@pytest.mark.parametrize(
    "path",
    [
        "/absolute.json",
        "../escape.json",
        "nested/../escape.json",
        r"windows\path.json",
        "C:/drive.json",
        "space name.json",
        "nested//double.json",
        ".",
        COMPLETION_ARTIFACT_NAME,
    ],
)
def test_output_file_hash_rejects_unsafe_or_circular_paths(path: str) -> None:
    with pytest.raises(ValueError):
        OutputFileHash(path, _sha("file"))


def test_output_file_hashes_reject_unsorted_duplicate_and_case_aliases() -> None:
    launch = _verified_launch()
    launch_hash = OutputFileHash(LAUNCH_ARTIFACT_NAME, launch.artifact_sha256)
    alpha = OutputFileHash("alpha.json", _sha("alpha"))
    with pytest.raises(ValueError, match="sorted"):
        _failure_completion(launch).__class__(
            **{
                **{
                    field: getattr(_failure_completion(launch), field)
                    for field in (
                        "launch",
                        "ended_at_utc",
                        "exit_code",
                        "completion_status",
                        "execution_trace_schema",
                        "adapter_execution_trace_record_count",
                        "adapter_execution_trace_head_sha256",
                        "terminal_state_audit",
                        "statistic_output",
                        "hard_gate_summary",
                    )
                },
                "output_file_hashes": (launch_hash, alpha),
            }
        )
    with pytest.raises(ValueError, match="duplicate paths"):
        _failure_completion(launch).__class__(
            **{
                **{
                    field: getattr(_failure_completion(launch), field)
                    for field in (
                        "launch",
                        "ended_at_utc",
                        "exit_code",
                        "completion_status",
                        "execution_trace_schema",
                        "adapter_execution_trace_record_count",
                        "adapter_execution_trace_head_sha256",
                        "terminal_state_audit",
                        "statistic_output",
                        "hard_gate_summary",
                    )
                },
                "output_file_hashes": (
                    OutputFileHash("Launch_Manifest.json", launch.artifact_sha256),
                    launch_hash,
                ),
            }
        )


def test_gate_summary_rejects_unsorted_duplicates_and_inconsistent_reason() -> None:
    with pytest.raises(ValueError, match="null reason_code"):
        HardGateResult("gate", HardGateStatus.PASS, "NOT_NULL")
    with pytest.raises(ValueError, match="reason code"):
        HardGateResult("gate", HardGateStatus.FAIL, "free text")

    launch = _verified_launch()
    with pytest.raises(ValueError, match="sorted"):
        _completion(
            launch,
            hard_gate_summary=(
                HardGateResult("z_gate", HardGateStatus.PASS),
                HardGateResult("a_gate", HardGateStatus.PASS),
            ),
        )
    with pytest.raises(ValueError, match="duplicate gate ids"):
        _completion(
            launch,
            hard_gate_summary=(
                HardGateResult("Gate", HardGateStatus.PASS),
                HardGateResult("gate", HardGateStatus.PASS),
            ),
        )


def test_completion_artifact_hashes_must_bind_launch_terminal_and_statistic() -> None:
    launch = _verified_launch()
    completion = _completion(launch)
    outputs = list(completion.output_file_hashes)
    index = next(
        index
        for index, record in enumerate(outputs)
        if record.relative_path == LAUNCH_ARTIFACT_NAME
    )
    outputs[index] = OutputFileHash(LAUNCH_ARTIFACT_NAME, _sha("wrong-launch"))
    with pytest.raises(ValueError, match="immutable launch bytes"):
        _completion(
            launch,
            output_file_hashes=tuple(
                sorted(outputs, key=lambda item: item.relative_path)
            ),
        )

    outputs = list(completion.output_file_hashes)
    index = next(
        index
        for index, record in enumerate(outputs)
        if record.relative_path == "statistic-output.xml"
    )
    outputs[index] = OutputFileHash("statistic-output.xml", _sha("wrong-stat"))
    with pytest.raises(ValueError, match="availability and output hash disagree"):
        _completion(
            launch,
            output_file_hashes=tuple(
                sorted(outputs, key=lambda item: item.relative_path)
            ),
        )


def test_completion_cannot_bind_a_different_launch() -> None:
    first = _verified_launch()
    second = _verified_launch(run_id="t2-run-002")
    completion = _completion(first)
    raw = completion.canonical_json_bytes()

    with pytest.raises(ManifestError, match="does not match immutable launch"):
        verify_completion_manifest_bytes(
            raw,
            launch=second,
            durable_receipt=_receipt(raw, artifact_name=COMPLETION_ARTIFACT_NAME),
        )


def test_completion_tamper_without_rehash_is_rejected() -> None:
    launch = _verified_launch()
    payload = _completion(launch).artifact_payload()
    payload["ended_at_utc"] = "2026-08-27T03:00:01Z"
    raw = _canonical(payload)

    with pytest.raises(ManifestError, match="self-hash mismatch"):
        verify_completion_manifest_bytes(
            raw,
            launch=launch,
            durable_receipt=_receipt(raw, artifact_name=COMPLETION_ARTIFACT_NAME),
        )


def test_completion_rehash_forgery_fails_original_durable_receipt() -> None:
    launch = _verified_launch()
    completion = _completion(launch)
    original = completion.canonical_json_bytes()
    payload = completion.artifact_payload()
    payload["ended_at_utc"] = "2026-08-27T03:00:01Z"
    forged = _rehash_completion_payload(payload)

    with pytest.raises(ManifestError, match="durable validation"):
        verify_completion_manifest_bytes(
            forged,
            launch=launch,
            durable_receipt=_receipt(original, artifact_name=COMPLETION_ARTIFACT_NAME),
        )


@pytest.mark.parametrize("variant", ["bom", "crlf", "pretty", "missing_lf"])
def test_completion_noncanonical_byte_forms_are_rejected(variant: str) -> None:
    launch = _verified_launch()
    raw = _completion(launch).canonical_json_bytes()
    variants = {
        "bom": b"\xef\xbb\xbf" + raw,
        "crlf": raw.replace(b"\n", b"\r\n"),
        "pretty": json.dumps(json.loads(raw), indent=2).encode("utf-8") + b"\n",
        "missing_lf": raw[:-1],
    }
    changed = variants[variant]

    with pytest.raises(ManifestError):
        verify_completion_manifest_bytes(
            changed,
            launch=launch,
            durable_receipt=_receipt(changed, artifact_name=COMPLETION_ARTIFACT_NAME),
        )


@pytest.mark.parametrize("mutation", ["extra", "dynamic_vehicle", "nested_extra"])
def test_completion_rejects_top_level_and_nested_schema_drift(mutation: str) -> None:
    launch = _verified_launch()
    payload = _completion(launch).artifact_payload()
    if mutation == "extra":
        payload["extra"] = "forbidden"
    elif mutation == "dynamic_vehicle":
        payload["runtime_vehicle_ids"] = ["veh-1"]
    else:
        payload["output_file_hashes"][0]["vehicle_id"] = "veh-1"
    raw = _rehash_completion_payload(payload)

    with pytest.raises(ManifestError, match="keys differ"):
        verify_completion_manifest_bytes(
            raw,
            launch=launch,
            durable_receipt=_receipt(raw, artifact_name=COMPLETION_ARTIFACT_NAME),
        )


def test_completion_duplicate_nested_json_key_is_rejected() -> None:
    launch = _verified_launch()
    raw = _completion(launch).canonical_json_bytes()
    duplicate = raw.replace(
        b'"relative_path":',
        b'"relative_path":"forged.json","relative_path":',
        1,
    )

    with pytest.raises(ManifestError, match="duplicate JSON object key"):
        verify_completion_manifest_bytes(
            duplicate,
            launch=launch,
            durable_receipt=_receipt(duplicate, artifact_name=COMPLETION_ARTIFACT_NAME),
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("exit_code", True),
        ("execution_trace_schema", "2.0.0"),
        ("adapter_execution_trace_record_count", True),
        ("adapter_execution_trace_head_sha256", "A" * 64),
        ("ended_at_utc", "2026-08-27T03:00:00.000Z"),
        ("completion_status", "COMPLETED_PASS"),
    ],
)
def test_completion_constructor_rejects_inexact_types_and_values(
    field: str,
    value: object,
) -> None:
    with pytest.raises((TypeError, ValueError)):
        _completion(_verified_launch(), **{field: value})


def test_completion_parser_rejects_malformed_null_reason_pair() -> None:
    launch = _verified_launch()
    payload = _failure_completion(launch).artifact_payload()
    payload["terminal_state_audit_sha256_or_null"] = {
        "reason": None,
        "sha256": None,
    }
    raw = _rehash_completion_payload(payload)

    with pytest.raises(ManifestError, match="field validation failed"):
        verify_completion_manifest_bytes(
            raw,
            launch=launch,
            durable_receipt=_receipt(raw, artifact_name=COMPLETION_ARTIFACT_NAME),
        )


def test_manifest_receipt_rejects_wrong_types_and_non_durable_state() -> None:
    raw = _launch().canonical_json_bytes()
    with pytest.raises(TypeError, match="exact bool"):
        _receipt(raw, artifact_name=LAUNCH_ARTIFACT_NAME, acknowledged=1)
    with pytest.raises(ValueError, match="closed and durably acknowledged"):
        _receipt(raw, artifact_name=LAUNCH_ARTIFACT_NAME, acknowledged=False)
    with pytest.raises(ValueError, match="closed and durably acknowledged"):
        _receipt(raw, artifact_name=LAUNCH_ARTIFACT_NAME, closed=False)
    with pytest.raises(ValueError, match="not a frozen manifest"):
        _receipt(raw, artifact_name="other.json")


@pytest.mark.parametrize("field", ["byte_count", "sha256", "artifact_name"])
def test_launch_verifier_rejects_receipt_that_does_not_bind_exact_bytes(
    field: str,
) -> None:
    raw = _launch().canonical_json_bytes()
    overrides: dict[str, object] = {}
    artifact_name = LAUNCH_ARTIFACT_NAME
    if field == "byte_count":
        overrides["byte_count"] = len(raw) + 1
    elif field == "sha256":
        overrides["sha256"] = _sha("wrong")
    else:
        artifact_name = COMPLETION_ARTIFACT_NAME

    with pytest.raises(ManifestError, match="durable validation"):
        verify_launch_manifest_bytes(
            raw,
            durable_receipt=_receipt(
                raw,
                artifact_name=artifact_name,
                **overrides,
            ),
        )


def test_artifact_verifiers_require_exact_wrapper_and_byte_types() -> None:
    launch = _verified_launch()
    with pytest.raises(ManifestError, match="exact bytes"):
        verify_launch_manifest_bytes(
            launch.artifact_bytes.decode("utf-8"),
            durable_receipt=launch.durable_receipt,
        )
    raw = _completion(launch).canonical_json_bytes()
    with pytest.raises(TypeError, match="exact VerifiedLaunchManifest"):
        verify_completion_manifest_bytes(
            raw,
            launch=object(),
            durable_receipt=_receipt(raw, artifact_name=COMPLETION_ARTIFACT_NAME),
        )
