from __future__ import annotations

import copy
import importlib.util
import inspect
import json
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest

from scripts.remote import verify_sumo_method_pair_bridge_v02 as module
from scripts.remote.compute_audit_common import ComputeAuditError, canonical_json_bytes

ROOT = Path(__file__).resolve().parents[2]


def _load_test_module(name: str, relative_path: str) -> Any:
    path = ROOT / relative_path
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"cannot load test helper {relative_path}")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


V03_HELPERS = _load_test_module(
    "sumo_bridge_v02_v03_helpers",
    "tests/workflows/test_result_sensitivity_v03.py",
)
METHOD_PAIR_HELPERS = _load_test_module(
    "sumo_bridge_v02_method_pair_helpers",
    "tests/workflows/test_result_sensitivity_method_pair_v04.py",
)
NATIVE_HELPERS = _load_test_module(
    "sumo_bridge_v02_native_helpers",
    "tests/sumo/test_native_result_adapter.py",
)
V03_CONTRACT_RAW = (
    ROOT / "configs/environments/result_sensitivity_contract_v0.3.json"
).read_bytes()


def _bind_native_to_v03(
    native: Any,
    *,
    scientific_workload_raw: bytes,
    source_commit: str,
    sumo_binary_sha256: str,
    sumo_semantic_version: str,
) -> Any:
    """Repair authority/trace/manifest after binding exact v0.3 input bytes."""

    authority = json.loads(native.run_authority_raw)
    authority["scientific_input_manifest_sha256"] = module.sha256_bytes(scientific_workload_raw)
    authority["source_commit"] = source_commit
    authority["sumo_binary_sha256"] = sumo_binary_sha256
    authority["sumo_semantic_version"] = sumo_semantic_version
    authority_raw = canonical_json_bytes(authority)
    authority_sha256 = module.sha256_bytes(authority_raw)

    records = NATIVE_HELPERS._records(native.execution_trace_raw)
    for index in (0, len(records) - 1):
        payload = NATIVE_HELPERS._trace_payload(records[index])
        payload["run_authority_raw_sha256"] = authority_sha256
        records[index]["canonical_payload_json"] = NATIVE_HELPERS._canonical_text(payload)
    trace_raw = NATIVE_HELPERS._rehash_records(
        records,
        genesis=authority["prelaunch_execution_trace_head_sha256"],
    )

    manifest = json.loads(native.source_output_manifest_raw)
    manifest["run_authority_raw_sha256"] = authority_sha256
    manifest["scientific_input_manifest_sha256"] = authority["scientific_input_manifest_sha256"]
    manifest["source_commit"] = source_commit
    manifest["sumo_binary_sha256"] = sumo_binary_sha256
    manifest["sumo_semantic_version"] = sumo_semantic_version
    trace_row = next(
        row for row in manifest["artifacts"] if row["artifact_id"] == "execution_trace"
    )
    trace_row["byte_length"] = len(trace_raw)
    trace_row["raw_sha256"] = module.sha256_bytes(trace_raw)
    manifest["execution_trace_head_sha256"] = records[-1]["record_sha256"]
    manifest["execution_trace_record_count"] = len(records)
    return replace(
        native,
        execution_trace_raw=trace_raw,
        run_authority_raw=authority_raw,
        source_output_manifest_raw=canonical_json_bytes(manifest),
    )


def _bundle(fixture: dict[str, Any]) -> module.V03RawBundle:
    return module.V03RawBundle(
        analysis_plan_raw=canonical_json_bytes(fixture["plan"]),
        evidence_by_execution=fixture["evidence"],
        execution_order_receipt_raw=fixture["order_raw"],
        environment_contract_raw=fixture["environment_contract_raw"],
        sensitivity_contract_raw=V03_CONTRACT_RAW,
    )


def _assemble_evidence(
    pristine: dict[str, Any],
    *,
    fixed_work_count: int = 2,
    candidate_budget_raw: bytes | None = None,
    baseline_budget_raw: bytes | None = None,
) -> module.SumoMethodPairRawReplayEvidence:
    candidate = copy.deepcopy(pristine)
    baseline = copy.deepcopy(pristine)
    cell_ids = [row["scientific_cell_id"] for row in pristine["plan"]["design"]["unit_seed_cells"]]
    METHOD_PAIR_HELPERS._retarget_fixture(
        candidate,
        role="candidate",
        default_method_raw=b"candidate-method-v02",
        reference_value=90.0,
        target_value=90.2,
        time_shift_seconds=0,
        fixed_work_count=fixed_work_count,
        fixed_work_count_unit="simulation_steps",
        budget_raw_by_cell=(
            {cell_id: candidate_budget_raw for cell_id in cell_ids}
            if candidate_budget_raw is not None
            else None
        ),
    )
    METHOD_PAIR_HELPERS._retarget_fixture(
        baseline,
        role="baseline",
        default_method_raw=b"strongest-baseline-method-v02",
        reference_value=100.0,
        target_value=100.5,
        time_shift_seconds=60,
        fixed_work_count=fixed_work_count,
        fixed_work_count_unit="simulation_steps",
        budget_raw_by_cell=(
            {cell_id: baseline_budget_raw for cell_id in cell_ids}
            if baseline_budget_raw is not None
            else None
        ),
    )
    native_by_role: dict[str, dict[str, Any]] = {}
    for role, fixture in (
        ("CANDIDATE", candidate),
        ("STRONGEST_BASELINE", baseline),
    ):
        native_by_role[role] = {}
        for execution_id, raw in fixture["evidence"].items():
            pre = json.loads(raw.pre_raw)
            verified_sumo = pre["factor_axes"]["sumo_traci_runtime"]["evidence"]["sumo"]
            native = NATIVE_HELPERS._fixture(
                run_id=pre["run_id"],
                runtime_receipt_raw=raw.workload_raw,
            )
            native_by_role[role][execution_id] = _bind_native_to_v03(
                native,
                scientific_workload_raw=raw.scientific_workload_raw,
                source_commit=fixture["plan"]["source_commit"],
                sumo_binary_sha256=verified_sumo["binary_sha256"],
                sumo_semantic_version=verified_sumo["semantic_version"],
            )
    return module.SumoMethodPairRawReplayEvidence(
        candidate=_bundle(candidate),
        strongest_baseline=_bundle(baseline),
        native_evidence_by_method_role=native_by_role,
    )


@pytest.fixture(scope="module")
def pristine_v03() -> dict[str, Any]:
    return V03_HELPERS._fixture_with_real_compute_v03_environment()


@pytest.fixture(scope="module")
def valid_evidence(pristine_v03: dict[str, Any]) -> module.SumoMethodPairRawReplayEvidence:
    return _assemble_evidence(pristine_v03)


@pytest.fixture(scope="module")
def valid_report(
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
) -> dict[str, Any]:
    return module.verify_sumo_method_pair_bridge(
        method_pair_analysis_id="sumo_method_pair_raw_replay_v02_test",
        evidence=valid_evidence,
    )


def test_production_v03_and_native_raw_replay_remain_diagnostic(
    valid_report: dict[str, Any],
) -> None:
    assert valid_report["schema_version"] == module.SCHEMA_VERSION
    assert valid_report["bridge_contract_raw_sha256"] == module.EXPECTED_BRIDGE_CONTRACT_SHA256
    assert valid_report["raw_replay_complete"] is True
    assert valid_report["diagnostic_v03_compute_raw_replay_passed"] is True
    assert valid_report["diagnostic_native_sumo_raw_replay_passed"] is True
    assert valid_report["upstream_v03_compute_raw_replay_performed_by_bridge"] is True
    assert valid_report["work_count_raw_binding_replay_passed"] is True
    assert valid_report["four_run_block_count"] == 6
    assert valid_report["work_count_semantic_replay_implemented"] is False
    assert valid_report["actual_sumo_subprocess_execution_verified"] is False
    assert valid_report["trusted_launcher_issuance_verified"] is False
    assert valid_report["trusted_preexecution_authority_chronology_established"] is False
    assert valid_report["formal_admission"] is False
    assert valid_report["scientific_inference_supported"] is False
    assert valid_report["native_metric_selection_eligible"] is False
    assert valid_report["shared_fixed_simulation_step_signature"] == {
        "fixed_work_count": 2,
        "work_count_unit": "simulation_steps",
    }
    assert all(
        block["method_effect_derived"] is False
        and block["method_selection_eligible"] is False
        and len(block["executions"]) == 4
        and all(
            set(execution["actual_compute_placement"])
            == {
                "actual_cpuset_identity_sha256",
                "actual_gpu_visible_set_identity_sha256",
                "actual_selected_device_identity_sha256",
            }
            for execution in block["executions"]
        )
        and block["shared_simulation_time_grid"]
        == {
            "start_time_ms": 0,
            "step_length_ms": 500,
            "terminal_time_ms": 1000,
        }
        and block["shared_expected_simulation_step_count"] == 2
        and block["shared_successful_simulation_step_count"] == 2
        for block in valid_report["four_run_blocks"]
    )


def test_public_api_has_no_projection_or_verifier_injection_parameter() -> None:
    parameters = inspect.signature(module.verify_sumo_method_pair_bridge).parameters
    assert set(parameters) == {"method_pair_analysis_id", "evidence"}
    evidence_fields = {
        field.name for field in module.fields(module.SumoMethodPairRawReplayEvidence)
    }
    assert evidence_fields == {
        "candidate",
        "strongest_baseline",
        "native_evidence_by_method_role",
    }
    assert not any(
        token in field
        for field in evidence_fields
        for token in ("compute_projection", "workload_receipt", "work_count", "verifier")
    )


def test_aggregate_limit_fails_before_any_production_verifier(
    monkeypatch: pytest.MonkeyPatch,
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
) -> None:
    called = False

    def forbidden(**_: object) -> dict[str, Any]:
        nonlocal called
        called = True
        raise AssertionError("verify_analysis must not run after preflight failure")

    monkeypatch.setattr(module, "_MAX_ALL_INPUT_RAW_BYTES", 1)
    monkeypatch.setattr(module.v03, "verify_analysis", forbidden)
    with pytest.raises(ComputeAuditError, match="aggregate raw-byte limit"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="preflight_limit_test",
            evidence=valid_evidence,
        )
    assert called is False


def test_native_authority_cannot_bind_a_detached_workload_receipt(
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
) -> None:
    native_by_role = {
        role: dict(rows) for role, rows in valid_evidence.native_evidence_by_method_role.items()
    }
    execution_id = sorted(native_by_role["CANDIDATE"])[0]
    raw = valid_evidence.candidate.evidence_by_execution[execution_id]
    original = native_by_role["CANDIDATE"][execution_id]
    authority = json.loads(original.run_authority_raw)
    detached = NATIVE_HELPERS._fixture(
        run_id=authority["run_id"],
        runtime_receipt_raw=b"detached-workload-receipt",
    )
    verified_sumo = json.loads(raw.pre_raw)["factor_axes"]["sumo_traci_runtime"]["evidence"]["sumo"]
    native_by_role["CANDIDATE"][execution_id] = _bind_native_to_v03(
        detached,
        scientific_workload_raw=raw.scientific_workload_raw,
        source_commit="1" * 40,
        sumo_binary_sha256=verified_sumo["binary_sha256"],
        sumo_semantic_version=verified_sumo["semantic_version"],
    )
    changed = replace(
        valid_evidence,
        native_evidence_by_method_role=native_by_role,
    )
    with pytest.raises(ComputeAuditError, match="does not bind the v0.3 workload receipt"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="detached_runtime_test",
            evidence=changed,
        )


def test_native_step_count_must_equal_v03_plan_and_work_count(
    pristine_v03: dict[str, Any],
) -> None:
    evidence = _assemble_evidence(pristine_v03, fixed_work_count=3)
    with pytest.raises(ComputeAuditError, match="planned and native SUMO simulation-step counts"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="work_count_three_way_test",
            evidence=evidence,
        )


def test_method_pair_and_v03_analysis_ids_cannot_be_conflated(
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
) -> None:
    plan = json.loads(valid_evidence.candidate.analysis_plan_raw)
    with pytest.raises(ComputeAuditError, match="must remain distinct"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id=plan["analysis_id"],
            evidence=valid_evidence,
        )


def test_native_binary_and_version_mismatch_fails_even_when_change_boolean_matches(
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
) -> None:
    native_by_role = {
        role: dict(rows) for role, rows in valid_evidence.native_evidence_by_method_role.items()
    }
    candidate_plan = json.loads(valid_evidence.candidate.analysis_plan_raw)
    member_ids = candidate_plan["contrasts"][0]["member_execution_ids"]
    for role, bundle in (
        ("CANDIDATE", valid_evidence.candidate),
        ("STRONGEST_BASELINE", valid_evidence.strongest_baseline),
    ):
        source_commit = json.loads(bundle.analysis_plan_raw)["source_commit"]
        for execution_id in member_ids:
            raw = bundle.evidence_by_execution[execution_id]
            native_by_role[role][execution_id] = _bind_native_to_v03(
                native_by_role[role][execution_id],
                scientific_workload_raw=raw.scientific_workload_raw,
                source_commit=source_commit,
                sumo_binary_sha256="f" * 64,
                sumo_semantic_version="9.9.9",
            )
        identities = {
            (
                json.loads(native_by_role[role][execution_id].run_authority_raw)[
                    "sumo_binary_sha256"
                ],
                json.loads(native_by_role[role][execution_id].run_authority_raw)[
                    "sumo_semantic_version"
                ],
            )
            for execution_id in member_ids
        }
        assert len(identities) == 1
    changed = replace(valid_evidence, native_evidence_by_method_role=native_by_role)
    with pytest.raises(ComputeAuditError, match="binary/version differs"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="native_exact_identity_negative",
            evidence=changed,
        )


def test_direct_pair_cpuset_must_match_report_bound_launcher_and_plan(
    monkeypatch: pytest.MonkeyPatch,
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
) -> None:
    bundle = valid_evidence.candidate
    report = module._replay_bundle(bundle, name="candidate")
    plan = json.loads(bundle.analysis_plan_raw)
    plan_row = plan["executions"][0]
    raw = bundle.evidence_by_execution[plan_row["execution_id"]]
    original = module.compute_v03.verify_run

    def drifted_pair(**kwargs: object) -> dict[str, Any]:
        pair = copy.deepcopy(original(**kwargs))
        allocation = pair["comparison_values"]["allocation_identity"]
        allocation["logical_cpu_count"] += 1
        return pair

    monkeypatch.setattr(module.compute_v03, "verify_run", drifted_pair)
    with pytest.raises(ComputeAuditError, match="direct-pair actual placement differs"):
        module._compute_projection(
            bundle=bundle,
            report=report,
            plan_row=plan_row,
            execution_id=plan_row["execution_id"],
            evidence=raw,
        )


def test_v03_per_execution_aggregate_limit_precedes_snapshot(
    monkeypatch: pytest.MonkeyPatch,
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
) -> None:
    monkeypatch.setattr(module, "_MAX_V03_EXECUTION_RAW_BYTES", 1)

    def forbidden(_: object) -> module.V03RawBundle:
        raise AssertionError("snapshot must not run after first-preflight failure")

    monkeypatch.setattr(module, "_snapshot_bundle", forbidden)
    with pytest.raises(ComputeAuditError, match="per-execution aggregate raw-byte limit"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="v03_per_execution_limit",
            evidence=valid_evidence,
        )


def test_total_candidate_baseline_execution_count_4097_is_rejected(
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
) -> None:
    candidate_raw = next(iter(valid_evidence.candidate.evidence_by_execution.values()))
    baseline_raw = next(iter(valid_evidence.strongest_baseline.evidence_by_execution.values()))
    candidate = replace(
        valid_evidence.candidate,
        evidence_by_execution={
            f"candidate_limit_{index:04d}": candidate_raw for index in range(4096)
        },
    )
    baseline = replace(
        valid_evidence.strongest_baseline,
        evidence_by_execution={"baseline_limit_0000": baseline_raw},
    )
    changed = replace(valid_evidence, candidate=candidate, strongest_baseline=baseline)
    with pytest.raises(ComputeAuditError, match="executions exceed the total limit"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="total_execution_limit_4097",
            evidence=changed,
        )


def test_candidate_baseline_environment_contract_bytes_must_be_identical(
    monkeypatch: pytest.MonkeyPatch,
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
) -> None:
    baseline = replace(
        valid_evidence.strongest_baseline,
        environment_contract_raw=(
            valid_evidence.strongest_baseline.environment_contract_raw + b" "
        ),
    )
    monkeypatch.setattr(
        module,
        "_load_bridge_contract",
        lambda: (_ for _ in ()).throw(
            AssertionError("contract hashing must follow exact-byte environment comparison")
        ),
    )
    with pytest.raises(ComputeAuditError, match="environment contract bytes differ"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="environment_contract_exact_bytes",
            evidence=replace(valid_evidence, strongest_baseline=baseline),
        )


def test_second_preflight_detects_snapshot_roster_mutation(
    monkeypatch: pytest.MonkeyPatch,
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
) -> None:
    original = module._snapshot_bundle
    calls = 0

    def mutate_first_snapshot(bundle: module.V03RawBundle) -> module.V03RawBundle:
        nonlocal calls
        calls += 1
        snapshot = original(bundle)
        if calls == 1:
            rows = dict(snapshot.evidence_by_execution)
            rows.pop(sorted(rows)[0])
            return replace(snapshot, evidence_by_execution=MappingProxyType(rows))
        return snapshot

    monkeypatch.setattr(module, "_snapshot_bundle", mutate_first_snapshot)
    with pytest.raises(ComputeAuditError, match="changed during snapshot"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="snapshot_second_preflight",
            evidence=valid_evidence,
        )


def test_four_run_time_grid_drift_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
) -> None:
    original = module._native_projection
    changed_once = False

    def drifted_time_grid(**kwargs: object) -> dict[str, Any]:
        nonlocal changed_once
        projection = original(**kwargs)
        if not changed_once:
            changed_once = True
            projection = copy.deepcopy(projection)
            projection["simulation_time_grid"]["terminal_time_ms"] += 500
        return projection

    monkeypatch.setattr(module, "_native_projection", drifted_time_grid)
    with pytest.raises(ComputeAuditError, match="four-run SUMO time grid"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="four_run_time_grid_drift",
            evidence=valid_evidence,
        )


def test_candidate_baseline_fixed_simulation_step_signatures_must_match() -> None:
    with pytest.raises(ComputeAuditError, match="fixed simulation-step signatures differ"):
        module._require_equal_fixed_simulation_steps(
            {
                "CANDIDATE": (2, "simulation_steps"),
                "STRONGEST_BASELINE": (3, "simulation_steps"),
            }
        )


def test_unknown_budget_schema_is_rejected_after_upstream_raw_binding(
    pristine_v03: dict[str, Any],
) -> None:
    invalid_budget = canonical_json_bytes(
        {
            "fixed_work_count": 2,
            "schema_version": "UNVALIDATED-BUDGET-v999",
            "work_budget_kind": "FIXED_WORK",
            "work_count_unit": "simulation_steps",
        }
    )
    evidence = _assemble_evidence(
        pristine_v03,
        candidate_budget_raw=invalid_budget,
        baseline_budget_raw=invalid_budget,
    )
    with pytest.raises(ComputeAuditError, match="fixed-work budget schema differs"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="unknown_budget_schema",
            evidence=evidence,
        )


def test_budget_extra_key_is_rejected(
    pristine_v03: dict[str, Any],
) -> None:
    invalid_budget = canonical_json_bytes(
        {
            "fixed_work_count": 2,
            "schema_version": module.BUDGET_SCHEMA_VERSION,
            "unregistered_budget_field": "forbidden",
            "work_budget_kind": "FIXED_WORK",
            "work_count_unit": "simulation_steps",
        }
    )
    evidence = _assemble_evidence(
        pristine_v03,
        candidate_budget_raw=invalid_budget,
        baseline_budget_raw=invalid_budget,
    )
    with pytest.raises(ComputeAuditError, match="keys differ"):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="budget_extra_key",
            evidence=evidence,
        )


def test_cross_method_canonical_budget_byte_drift_is_rejected() -> None:
    with pytest.raises(ComputeAuditError, match="canonical budget bytes differ"):
        module._require_equal_canonical_budget_bytes(
            {
                "CANDIDATE": b"canonical-budget-a",
                "STRONGEST_BASELINE": b"canonical-budget-b",
            }
        )


@pytest.mark.parametrize(
    ("limit_name", "message"),
    [
        ("_MAX_TOTAL_SEMANTIC_PAYLOAD_ENTRIES", "semantic-payload entry limit"),
        ("_MAX_TOTAL_IDENTIFIER_UTF8_BYTES", "identifier UTF-8 byte limit"),
    ],
)
def test_global_object_limits_fail_before_snapshot_or_verifier(
    monkeypatch: pytest.MonkeyPatch,
    valid_evidence: module.SumoMethodPairRawReplayEvidence,
    limit_name: str,
    message: str,
) -> None:
    monkeypatch.setattr(module, limit_name, 1)

    def forbidden_snapshot(_: object) -> module.V03RawBundle:
        raise AssertionError("snapshot must not run after global-object preflight failure")

    def forbidden_verifier(**_: object) -> dict[str, Any]:
        raise AssertionError("production verifier must not run after preflight failure")

    monkeypatch.setattr(module, "_snapshot_bundle", forbidden_snapshot)
    monkeypatch.setattr(module.v03, "verify_analysis", forbidden_verifier)
    with pytest.raises(ComputeAuditError, match=message):
        module.verify_sumo_method_pair_bridge(
            method_pair_analysis_id="global_object_limit",
            evidence=valid_evidence,
        )
