from __future__ import annotations

import copy
import hashlib
import importlib.util
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import verify_result_sensitivity_method_pair_v04 as module
from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    load_json_bytes,
    sha256_bytes,
    sha256_value,
)

ROOT = Path(__file__).resolve().parents[2]
V03_CONTRACT_RAW = (
    ROOT / "configs/environments/result_sensitivity_contract_v0.3.json"
).read_bytes()
V04_CONTRACT_RAW = (
    ROOT / "configs/environments/result_sensitivity_method_pair_contract_v0.4.json"
).read_bytes()
SUMO_NATIVE_ADAPTER_CONTRACT_RAW = (
    ROOT / "configs/physics/sumo_native_result_adapter_contract_v0.1.json"
).read_bytes()


def _load_test_module(name: str, relative_path: str) -> Any:
    path = ROOT / relative_path
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise AssertionError(f"cannot load test helper {relative_path}")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


V03_HELPERS = _load_test_module(
    "result_sensitivity_v03_method_pair_helpers",
    "tests/workflows/test_result_sensitivity_v03.py",
)
COMPUTE_HELPERS = V03_HELPERS._compute_v03_test_helpers()


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("ascii")).hexdigest()


def _comparator_dependency_locks() -> dict[str, bytes]:
    return {
        "alternate_baseline": b"alternate-baseline-dependencies",
        "strongest_baseline_method": b"strongest-baseline-dependencies",
    }


def _comparator_implementation_artifacts() -> dict[str, bytes]:
    return {
        "alternate_baseline": b"alternate-baseline-implementation",
        "strongest_baseline_method": b"strongest-baseline-implementation",
    }


def _calibration_score_evidence(
    *, method_id: str, case_id: str, split_role: str, score: float
) -> tuple[dict[str, str], bytes, bytes]:
    score_hex = score.hex()
    record_id = f"{method_id}_{case_id}_{split_role.lower()}"
    output_raw = canonical_json_bytes(
        {
            "calibration_case_id": case_id,
            "method_id": method_id,
            "retained_output_value_hex": score_hex,
            "schema_version": "TEST-RAW-CALIBRATION-OUTPUT-v0.1",
            "split_role": split_role,
        }
    )
    derivation_raw = canonical_json_bytes(
        {
            "calibration_case_id": case_id,
            "method_id": method_id,
            "raw_calibration_output_sha256": sha256_bytes(output_raw),
            "schema_version": module.BASELINE_METRIC_DERIVATION_REPORT_SCHEMA_VERSION,
            "score_hex": score_hex,
            "score_record_id": record_id,
            "selection_metric_id": "total_time_loss_s",
            "split_role": split_role,
        }
    )
    return (
        {
            "calibration_case_id": case_id,
            "method_id": method_id,
            "metric_derivation_report_raw_sha256": sha256_bytes(derivation_raw),
            "raw_calibration_output_sha256": sha256_bytes(output_raw),
            "score_hex": score_hex,
            "score_record_id": record_id,
            "split_role": split_role,
        },
        output_raw,
        derivation_raw,
    )


def _budget_specification(*, count: int, unit: str, **extra: object) -> bytes:
    value: dict[str, object] = {
        "fixed_work_count": count,
        "schema_version": module.BUDGET_SPECIFICATION_SCHEMA_VERSION,
        "work_budget_kind": "FIXED_WORK",
        "work_count_unit": unit,
    }
    value.update(extra)
    return canonical_json_bytes(value)


def _shift_utc(value: str, seconds: int) -> str:
    parsed = module._utc(value, name="test timestamp") + timedelta(seconds=seconds)
    return parsed.isoformat().replace("+00:00", "Z")


def _retarget_fixture(
    fixture: dict[str, Any],
    *,
    role: str,
    default_method_raw: bytes,
    reference_value: float,
    target_value: float,
    time_shift_seconds: int,
    method_raw_by_cell: dict[str, bytes] | None = None,
    network_raw_by_unit: dict[str, bytes] | None = None,
    fixed_work_count: int | None = None,
    fixed_work_count_unit: str | None = None,
    budget_raw_by_cell: dict[str, bytes] | None = None,
) -> None:
    """Repair all dependent bytes after making a distinct real v0.3 method run."""

    method_raw_by_cell = method_raw_by_cell or {}
    network_raw_by_unit = network_raw_by_unit or {}
    budget_raw_by_cell = budget_raw_by_cell or {}
    member_index_by_execution = {
        execution_id: member_index
        for contrast in fixture["plan"]["contrasts"]
        for member_index, execution_id in enumerate(contrast["member_execution_ids"])
    }
    execution_by_id = {
        execution["execution_id"]: execution for execution in fixture["plan"]["executions"]
    }
    role_offset = 10_000 if role == "candidate" else 20_000
    for execution_id in sorted(fixture["evidence"]):
        old = fixture["evidence"][execution_id]
        execution = execution_by_id[execution_id]
        manifest = load_json_bytes(
            old.semantic_payload_manifest_raw,
            name="test semantic manifest",
            require_canonical=True,
        )
        cell_id = manifest["scientific_cell_id"]
        unit_id = manifest["declared_scientific_unit_id"]
        payloads = dict(old.semantic_payload_raw_by_id)
        payloads["method"] = method_raw_by_cell.get(cell_id, default_method_raw)
        effective_work_count = (
            fixed_work_count if fixed_work_count is not None else execution["expected_work_count"]
        )
        effective_work_count_unit = (
            fixed_work_count_unit
            if fixed_work_count_unit is not None
            else execution["expected_work_count_unit"]
        )
        payloads["budget"] = budget_raw_by_cell.get(
            cell_id,
            _budget_specification(
                count=effective_work_count,
                unit=effective_work_count_unit,
            ),
        )
        if unit_id in network_raw_by_unit:
            payloads["network"] = network_raw_by_unit[unit_id]
        for row in manifest["payloads"]:
            raw = payloads[row["payload_id"]]
            row["byte_length"] = len(raw)
            row["raw_sha256"] = sha256_bytes(raw)
        manifest_raw = canonical_json_bytes(manifest)

        scientific_workload = load_json_bytes(
            old.scientific_workload_raw,
            name="test scientific workload",
            require_canonical=True,
        )
        scientific_workload["budget_artifact_sha256"] = sha256_bytes(payloads["budget"])
        scientific_workload["method_artifact_sha256"] = sha256_bytes(payloads["method"])
        scientific_workload["semantic_payload_manifest_raw_sha256"] = sha256_bytes(manifest_raw)
        if fixed_work_count_unit is not None:
            scientific_workload["work_count_unit"] = fixed_work_count_unit
        scientific_workload_raw = canonical_json_bytes(scientific_workload)

        result = load_json_bytes(
            old.scientific_result_raw, name="test result", require_canonical=True
        )
        result_value = (
            reference_value if member_index_by_execution[execution_id] == 0 else target_value
        )
        result["metrics"][0]["value_hex"] = result_value.hex()
        result_raw = canonical_json_bytes(result)
        result_manifest = load_json_bytes(
            old.semantic_result_manifest_raw,
            name="test result manifest",
            require_canonical=True,
        )
        result_manifest["scientific_result_raw_sha256"] = sha256_bytes(result_raw)
        result_manifest_raw = canonical_json_bytes(result_manifest)

        repaired_receipts = []
        for phase_raw in (old.pre_raw, old.post_raw):
            receipt = load_json_bytes(
                phase_raw, name="test compute receipt", require_canonical=True
            )
            receipt["collection_time_utc"] = _shift_utc(
                receipt["collection_time_utc"], time_shift_seconds
            )
            receipt["process_identity"]["process_id"] += role_offset
            receipt["process_identity"]["parent_process_id"] += role_offset
            receipt["process_identity"]["process_start_ticks"] += role_offset
            receipt["process_nonce"] = _sha(f"{role}-nonce-{execution_id}")
            receipt["run_id"] = f"{role}_{execution_id}"
            receipt["scientific_input_manifest_sha256"] = sha256_bytes(scientific_workload_raw)
            COMPUTE_HELPERS._refresh_receipt(receipt)
            repaired_receipts.append(canonical_json_bytes(receipt))
        pre_raw, post_raw = repaired_receipts

        workload = COMPUTE_HELPERS._workload(pre_raw, post_raw)
        workload["result_manifest_sha256"] = sha256_bytes(result_manifest_raw)
        workload["scientific_input_manifest_sha256"] = sha256_bytes(scientific_workload_raw)
        workload["workload_receipt_sha256"] = sha256_value(
            {key: value for key, value in workload.items() if key != "workload_receipt_sha256"}
        )
        workload_raw = canonical_json_bytes(workload)

        launcher = load_json_bytes(
            old.launcher_placement_raw, name="test launcher", require_canonical=True
        )
        launcher["placement_token_sha256"] = _sha(f"{role}-placement-{execution_id}")
        launcher["scientific_workload_raw_sha256"] = sha256_bytes(scientific_workload_raw)
        launcher_raw = canonical_json_bytes(launcher)
        work_count = load_json_bytes(
            old.work_count_receipt_raw, name="test work count", require_canonical=True
        )
        pre = load_json_bytes(pre_raw, name="test PRE", require_canonical=True)
        work_count["process_identity_sha256"] = pre["process_identity_sha256"]
        work_count["run_id"] = pre["run_id"]
        work_count["workload_receipt_sha256"] = sha256_bytes(workload_raw)
        if fixed_work_count is not None:
            work_count["declared_work_count"] = fixed_work_count
        if fixed_work_count_unit is not None:
            work_count["work_count_unit"] = fixed_work_count_unit
        work_count_raw = canonical_json_bytes(work_count)

        fixture["evidence"][execution_id] = replace(
            old,
            pre_raw=pre_raw,
            workload_raw=workload_raw,
            post_raw=post_raw,
            scientific_workload_raw=scientific_workload_raw,
            semantic_payload_manifest_raw=manifest_raw,
            semantic_payload_raw_by_id=payloads,
            launcher_placement_raw=launcher_raw,
            work_count_receipt_raw=work_count_raw,
            scientific_result_raw=result_raw,
            semantic_result_manifest_raw=result_manifest_raw,
        )
        execution.update(
            {
                "expected_post_raw_sha256": sha256_bytes(post_raw),
                "expected_pre_raw_sha256": sha256_bytes(pre_raw),
                "expected_workload_receipt_sha256": sha256_bytes(workload_raw),
                "launcher_placement_raw_sha256": sha256_bytes(launcher_raw),
                "scientific_result_raw_sha256": sha256_bytes(result_raw),
                "scientific_workload_raw_sha256": sha256_bytes(scientific_workload_raw),
                "semantic_payload_manifest_raw_sha256": sha256_bytes(manifest_raw),
                "semantic_result_manifest_raw_sha256": sha256_bytes(result_manifest_raw),
                "work_count_receipt_raw_sha256": sha256_bytes(work_count_raw),
            }
        )
        if fixed_work_count is not None:
            execution["expected_work_count"] = fixed_work_count
        if fixed_work_count_unit is not None:
            execution["expected_work_count_unit"] = fixed_work_count_unit


def _bundle(fixture: dict[str, Any]) -> module.V03RawBundle:
    return module.V03RawBundle(
        analysis_plan_raw=canonical_json_bytes(fixture["plan"]),
        evidence_by_execution=fixture["evidence"],
        execution_order_receipt_raw=fixture["order_raw"],
        environment_contract_raw=fixture["environment_contract_raw"],
        sensitivity_contract_raw=V03_CONTRACT_RAW,
    )


def _baseline_selection(
    *,
    source_commit: str,
    selected_method_id: str = "strongest_baseline_method",
    calibration_scores: dict[str, float] | None = None,
) -> tuple[bytes, bytes, bytes, dict[str, bytes], dict[str, bytes]]:
    calibration_scores = calibration_scores or {
        "alternate_baseline": 110.0,
        "strongest_baseline_method": 100.0,
    }
    dependency_locks = _comparator_dependency_locks()
    implementation_artifacts = _comparator_implementation_artifacts()
    registry_raw = canonical_json_bytes(
        {
            "comparators": [
                {
                    "configuration_raw_sha256": sha256_bytes(b"alternate-baseline-method-v1"),
                    "dependency_lock_raw_sha256": sha256_bytes(
                        dependency_locks["alternate_baseline"]
                    ),
                    "implementation_artifact_raw_sha256": sha256_bytes(
                        implementation_artifacts["alternate_baseline"]
                    ),
                    "method_id": "alternate_baseline",
                    "source_commit": source_commit,
                },
                {
                    "configuration_raw_sha256": sha256_bytes(b"strongest-baseline-method-v1"),
                    "dependency_lock_raw_sha256": sha256_bytes(
                        dependency_locks["strongest_baseline_method"]
                    ),
                    "implementation_artifact_raw_sha256": sha256_bytes(
                        implementation_artifacts["strongest_baseline_method"]
                    ),
                    "method_id": "strongest_baseline_method",
                    "source_commit": source_commit,
                },
            ],
            "frozen_source_commit": source_commit,
            "schema_version": "BASELINE_COMPARATOR_REGISTRY-v0.4",
        }
    )
    protocol_raw = canonical_json_bytes(
        {
            "locked_test_access_allowed": False,
            "schema_version": "BASELINE_SELECTION_PROTOCOL-v0.4",
            "score_aggregation_rule": module.BASELINE_SCORE_AGGREGATION_RULE,
            "selection_metric_id": "total_time_loss_s",
            "selection_metric_direction": "LOWER_IS_BETTER",
            "selection_split_roles": ["CALIBRATION", "TRAIN", "TUNE"],
            "tie_break_rule": module.BASELINE_TIE_BREAK_RULE,
        }
    )
    calibration_output_raw_by_record: dict[str, bytes] = {}
    derivation_report_raw_by_record: dict[str, bytes] = {}
    score_records = []
    for method_id in sorted(calibration_scores):
        case_id = "calibration_case_001"
        split_role = "TUNE"
        row, output_raw, derivation_raw = _calibration_score_evidence(
            method_id=method_id,
            case_id=case_id,
            split_role=split_role,
            score=calibration_scores[method_id],
        )
        record_id = row["score_record_id"]
        calibration_output_raw_by_record[record_id] = output_raw
        derivation_report_raw_by_record[record_id] = derivation_raw
        score_records.append(row)
    report_raw = canonical_json_bytes(
        {
            "calibration_score_records": score_records,
            "comparator_registry_raw_sha256": sha256_bytes(registry_raw),
            "evaluated_method_ids": ["alternate_baseline", "strongest_baseline_method"],
            "schema_version": "BASELINE_SELECTION_REPORT-v0.4",
            "selected_method_id": selected_method_id,
            "selection_protocol_raw_sha256": sha256_bytes(protocol_raw),
            "selection_status": "FROZEN_BEFORE_LOCKED_RESULT",
        }
    )
    return (
        registry_raw,
        protocol_raw,
        report_raw,
        calibration_output_raw_by_record,
        derivation_report_raw_by_record,
    )


def _all_candidate_first_seed(*, analysis_id: str, family_id: str, cells: list[str]) -> str:
    for index in range(100_000):
        seed = _sha(f"method-order-{index}")
        if all(
            module.expected_first_method_role(
                seed_hex=seed,
                analysis_id=analysis_id,
                family_id=family_id,
                cell_id=cell_id,
                environment_member=environment_member,
            )
            == "CANDIDATE"
            for cell_id in cells
            for environment_member in module.ENVIRONMENT_MEMBERS
        ):
            return seed
    raise AssertionError("could not find deterministic all-candidate-first test seed")


def _assemble(
    candidate_fixture: dict[str, Any],
    baseline_fixture: dict[str, Any],
    *,
    budget_comparison_mode: str = "BEST_PRACTICE_METHOD_SPECIFIC_FIXED_WORK",
) -> tuple[bytes, module.MethodPairEvidence]:
    candidate = _bundle(candidate_fixture)
    baseline = _bundle(baseline_fixture)
    source_commit = candidate_fixture["plan"]["source_commit"]
    (
        registry_raw,
        protocol_raw,
        selection_raw,
        calibration_outputs,
        derivation_reports,
    ) = _baseline_selection(source_commit=source_commit)
    evidence = module.MethodPairEvidence(
        candidate=candidate,
        strongest_baseline=baseline,
        baseline_calibration_output_raw_by_score_record_id=calibration_outputs,
        baseline_comparator_registry_raw=registry_raw,
        baseline_comparator_dependency_lock_raw_by_method=_comparator_dependency_locks(),
        baseline_comparator_implementation_artifact_raw_by_method=(
            _comparator_implementation_artifacts()
        ),
        baseline_metric_derivation_report_raw_by_score_record_id=derivation_reports,
        baseline_selection_protocol_raw=protocol_raw,
        baseline_selection_report_raw=selection_raw,
        sumo_native_adapter_contract_raw=SUMO_NATIVE_ADAPTER_CONTRACT_RAW,
    )
    candidate_family = candidate_fixture["plan"]["contrasts"][0]["contrast_family_id"]
    baseline_family = baseline_fixture["plan"]["contrasts"][0]["contrast_family_id"]
    cells = [
        row["scientific_cell_id"] for row in candidate_fixture["plan"]["design"]["unit_seed_cells"]
    ]
    analysis_id = "method_pair_analysis_v04_test"
    family_id = "method_pair_same_host_repeat"
    order_seed = _all_candidate_first_seed(
        analysis_id=analysis_id, family_id=family_id, cells=cells
    )
    unit_identities = module.derive_unit_raw_payload_identities(candidate)
    candidate_budget_raw = module._budget_raw(
        candidate.evidence_by_execution[sorted(candidate.evidence_by_execution)[0]]
    )
    baseline_budget_raw = module._budget_raw(
        baseline.evidence_by_execution[sorted(baseline.evidence_by_execution)[0]]
    )
    contract = load_json_bytes(V04_CONTRACT_RAW, name="v0.4 contract", require_canonical=False)
    plan = {
        "analysis_id": analysis_id,
        "baseline_selection": {
            "comparator_registry_raw_sha256": sha256_bytes(registry_raw),
            "selected_before_any_locked_result": True,
            "selection_protocol_raw_sha256": sha256_bytes(protocol_raw),
            "selection_report_raw_sha256": sha256_bytes(selection_raw),
            "status": "FROZEN_STRONGEST_BASELINE",
        },
        "budget_comparison_mode": budget_comparison_mode,
        "candidate_v03": {
            "analysis_plan_raw_sha256": sha256_bytes(candidate.analysis_plan_raw),
            "environment_contract_raw_sha256": sha256_bytes(candidate.environment_contract_raw),
            "evidence_set_sha256": module.evidence_set_sha256(candidate.evidence_by_execution),
            "execution_order_receipt_raw_sha256": sha256_bytes(
                candidate.execution_order_receipt_raw
            ),
            "sensitivity_contract_raw_sha256": sha256_bytes(candidate.sensitivity_contract_raw),
        },
        "cross_method_randomization": {
            "actual_pre_post_chronology_must_match": True,
            "algorithm_id": "SHA256_ASCII_METHOD_ORDER-v1",
            "method_order_randomized_within_environment_cell": True,
            "seed_hex": order_seed,
        },
        "execution_roster_commitment": {
            "declared_execution_roster_sha256": module.execution_roster_sha256(
                candidate_fixture["plan"], baseline_fixture["plan"]
            ),
            "external_immutable_roster_receipt_present": False,
            "trusted_external_chronology_established": False,
            "trusted_launcher_execution_issuance_established": False,
        },
        "failure_policy": {
            "complete_case_deletion_allowed": False,
            "failed_execution_policy": "RETAIN_AND_FAIL_CLOSED",
        },
        "family_mappings": [
            {
                "candidate_v03_family_id": candidate_family,
                "family_id": family_id,
                "reference_member_index": 0,
                "strongest_baseline_v03_family_id": baseline_family,
                "target_member_index": 1,
            }
        ],
        "method_pair": {
            "candidate_budget_specification_raw_sha256": sha256_bytes(candidate_budget_raw),
            "candidate_method_configuration_raw_sha256": sha256_bytes(b"candidate-method-v1"),
            "candidate_method_id": "candidate_method",
            "strongest_baseline_budget_specification_raw_sha256": sha256_bytes(baseline_budget_raw),
            "strongest_baseline_method_configuration_raw_sha256": sha256_bytes(
                b"strongest-baseline-method-v1"
            ),
            "strongest_baseline_method_id": "strongest_baseline_method",
        },
        "method_pair_contract_raw_sha256": module.EXPECTED_CONTRACT_SHA256,
        "metrics": [
            {
                "candidate_metric_id": "total_time_loss_s",
                "direction": "LOWER_IS_BETTER",
                "environment_equivalence_margin_hex": (1.0).hex(),
                "equivalence_claim_rule": "PREDECLARED_INTERVAL_WITHIN_MARGIN_REQUIRED",
                "estimand": "network_total_time_loss",
                "metric_id": "total_time_loss_s",
                "p_value_nonsignificance_is_equivalence": False,
                "primary_status": "PRIMARY",
                "strongest_baseline_metric_id": "total_time_loss_s",
            }
        ],
        "native_adapter_bindings": [
            {
                "adapter_contract_sha256": sha256_value(
                    contract["native_adapter_contracts"]["PINN_TRAINING"]
                ),
                "adapter_id": "PINN-OPTIMIZER-CHECKPOINT-PREDICTION-v0.1",
                "implementation_status": "REQUIRED_NOT_IMPLEMENTED",
                "workload_kind": "PINN_TRAINING",
            },
            {
                "adapter_id": "SUMO-SIMULATION-STEP-TRAJECTORY-v0.1",
                "implementation_status": "IMPLEMENTED_DIAGNOSTIC_NOT_INTEGRATED",
                "standalone_contract_raw_sha256": (
                    module.EXPECTED_SUMO_NATIVE_ADAPTER_CONTRACT_SHA256
                ),
                "standalone_contract_relative_path": (
                    module.SUMO_NATIVE_ADAPTER_CONTRACT.as_posix()
                ),
                "workload_kind": "SUMO_TRAFFIC_SIMULATION",
            },
        ],
        "sampling_hierarchy": {
            "domain_semantic_unit_fingerprint_implemented": False,
            "parent_clusters": [
                {
                    "parent_cluster_id": f"parent_{unit_id[-1]}",
                    "sampling_independence_status": "DECLARED_NOT_PROVEN_INDEPENDENT",
                }
                for unit_id in sorted(unit_identities)
            ],
            "raw_byte_identity_establishes_domain_semantic_independence": False,
            "scientific_independence_established": False,
            "scientific_units": [
                {
                    "parent_cluster_id": f"parent_{unit_id[-1]}",
                    "scientific_unit_id": unit_id,
                    "unit_raw_payload_identity_sha256": unit_identities[unit_id],
                }
                for unit_id in sorted(unit_identities)
            ],
            "seeds": candidate_fixture["plan"]["design"]["seeds"],
            "seeds_counted_as_scientific_replicates": False,
        },
        "schema_version": module.SCHEMA_VERSION,
        "scientific_inference_policy": {
            "formal_result_sensitivity_admission": False,
            "scientific_inference_supported": False,
        },
        "source_commit": source_commit,
        "status": "FROZEN_FOR_EXECUTION",
        "strongest_baseline_v03": {
            "analysis_plan_raw_sha256": sha256_bytes(baseline.analysis_plan_raw),
            "environment_contract_raw_sha256": sha256_bytes(baseline.environment_contract_raw),
            "evidence_set_sha256": module.evidence_set_sha256(baseline.evidence_by_execution),
            "execution_order_receipt_raw_sha256": sha256_bytes(
                baseline.execution_order_receipt_raw
            ),
            "sensitivity_contract_raw_sha256": sha256_bytes(baseline.sensitivity_contract_raw),
        },
    }
    return canonical_json_bytes(plan), evidence


@pytest.fixture(scope="module")
def pristine_fixtures() -> tuple[dict[str, Any], dict[str, Any]]:
    candidate = V03_HELPERS._fixture_with_real_compute_v03_environment()
    baseline = V03_HELPERS._fixture_with_real_compute_v03_environment()
    return candidate, baseline


def _fresh_pair(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    candidate, baseline = copy.deepcopy(pristine_fixtures)
    _retarget_fixture(
        candidate,
        role="candidate",
        default_method_raw=b"candidate-method-v1",
        reference_value=90.0,
        target_value=90.2,
        time_shift_seconds=0,
        fixed_work_count=100,
        fixed_work_count_unit="simulation_steps",
    )
    _retarget_fixture(
        baseline,
        role="baseline",
        default_method_raw=b"strongest-baseline-method-v1",
        reference_value=100.0,
        target_value=100.5,
        time_shift_seconds=60,
        fixed_work_count=120,
        fixed_work_count_unit="simulation_steps",
    )
    return candidate, baseline


def _verify(plan_raw: bytes, evidence: module.MethodPairEvidence) -> dict[str, Any]:
    return module.verify_method_pair(
        method_pair_plan_raw=plan_raw,
        evidence=evidence,
        method_pair_contract_raw=V04_CONTRACT_RAW,
    )


def test_real_production_v03_pair_replays_descriptive_effects_only(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    report = _verify(plan_raw, evidence)

    assert report["diagnostic_method_pair_replay_pass"] is True
    assert report["baseline_selection_trusted_chronology_established"] is False
    assert report["cross_method_trusted_external_chronology_established"] is False
    assert report["four_run_block_count"] == 6
    assert report["formal_engineering_qc_pass"] is False
    assert report["formal_result_sensitivity_admission"] is False
    assert report["scientific_inference_supported"] is False
    assert report["scientific_effect_equivalence_evaluated"] is False
    assert report["seeds_counted_as_scientific_replicates"] is False
    assert report["diagnostic_native_adapter_replay_pass"] is False
    assert report["native_adapter_status"] == {
        "PINN_TRAINING": "REQUIRED_NOT_IMPLEMENTED",
        "SUMO_TRAFFIC_SIMULATION": "IMPLEMENTED_DIAGNOSTIC_NOT_INTEGRATED",
    }
    assert report["declared_execution_roster_byte_commitment_replay_pass"] is True
    assert report["external_immutable_execution_roster_established"] is False
    assert report["failed_run_omission_prevention_established"] is False
    assert report["trusted_launcher_execution_issuance_established"] is False
    assert report["diagnostic_raw_unit_payload_identity_replay_pass"] is True
    assert report["domain_semantic_unit_fingerprint_replay_pass"] is False
    assert report["raw_byte_identity_establishes_domain_semantic_independence"] is False
    assert report["budget_comparison_mode"] == "BEST_PRACTICE_METHOD_SPECIFIC_FIXED_WORK"
    assert {
        (
            row["candidate_fixed_work_count"],
            row["strongest_baseline_fixed_work_count"],
        )
        for row in report["four_run_blocks"]
    } == {(100, 120)}
    assert all(
        row["direction_normalized_candidate_effect_hex"] == (10.0).hex()
        for row in report["paired_method_effects"]
        if row["environment_member"] == "REFERENCE"
    )
    assert all(
        float.fromhex(row["method_by_environment_interaction_hex"]) == pytest.approx(0.3)
        for row in report["method_by_environment_interactions"]
    )
    assert "NOT_REAL_WORLD_CAUSAL_DID" in report["interpretation_scope"]
    assert "NATIVE_SUMO_METHOD_PAIR_INTEGRATION_UNIMPLEMENTED" in report["reason_codes"]
    assert "BASELINE_CALIBRATION_NATIVE_METRIC_DERIVATION_UNIMPLEMENTED" in report["reason_codes"]
    assert "EXTERNAL_IMMUTABLE_EXECUTION_ROSTER_UNIMPLEMENTED" in report["reason_codes"]
    assert "DOMAIN_SEMANTIC_UNIT_FINGERPRINT_UNIMPLEMENTED" in report["reason_codes"]
    assert report["supplied_score_baseline_selection_replay_pass"] is True
    assert report["baseline_calibration_native_metric_derivation_replay_pass"] is False
    assert report["baseline_comparator_reproducible_build_proven"] is False
    assert report["baseline_selection_summary"]["calibration_case_role_count"] == 1
    assert (
        report["baseline_selection_summary"][
            "calibration_raw_output_and_derivation_report_binding_replay_pass"
        ]
        is True
    )
    assert (
        report["baseline_selection_summary"][
            "comparator_registry_dependency_and_implementation_raw_binding_replay_pass"
        ]
        is True
    )
    assert report["baseline_selection_summary"]["replayed_selected_method_id"] == (
        "strongest_baseline_method"
    )


def test_equalized_work_mode_passes_only_when_both_method_budgets_are_equal(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    _retarget_fixture(
        baseline,
        role="baseline",
        default_method_raw=b"strongest-baseline-method-v1",
        reference_value=100.0,
        target_value=100.5,
        time_shift_seconds=0,
        fixed_work_count=100,
        fixed_work_count_unit="simulation_steps",
    )
    plan_raw, evidence = _assemble(
        candidate,
        baseline,
        budget_comparison_mode="EQUALIZED_WORK",
    )
    report = _verify(plan_raw, evidence)

    assert report["budget_comparison_mode"] == "EQUALIZED_WORK"
    assert report["budget_specification_replay"]["complete_bytes_equal_across_methods"] is True
    assert {
        (
            row["candidate_fixed_work_count"],
            row["strongest_baseline_fixed_work_count"],
        )
        for row in report["four_run_blocks"]
    } == {(100, 100)}


def test_equalized_work_mode_rejects_method_specific_count_difference(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(
        candidate,
        baseline,
        budget_comparison_mode="EQUALIZED_WORK",
    )

    with pytest.raises(ComputeAuditError, match="EQUALIZED_WORK requires identical"):
        _verify(plan_raw, evidence)


def test_rejects_budget_semantic_smuggling_outside_canonical_schema(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    bad = _budget_specification(
        count=100,
        unit="simulation_steps",
        early_stopping_policy="CELL_DEPENDENT",
    )
    cell_ids = [row["scientific_cell_id"] for row in candidate["plan"]["design"]["unit_seed_cells"]]
    _retarget_fixture(
        candidate,
        role="candidate",
        default_method_raw=b"candidate-method-v1",
        reference_value=90.0,
        target_value=90.2,
        time_shift_seconds=0,
        budget_raw_by_cell={cell_id: bad for cell_id in cell_ids},
    )
    plan_raw, evidence = _assemble(candidate, baseline)
    with pytest.raises(ComputeAuditError, match="budget specification keys differ"):
        _verify(plan_raw, evidence)


def test_rejects_complete_budget_specification_byte_drift_across_cells(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    _retarget_fixture(
        candidate,
        role="candidate",
        default_method_raw=b"candidate-method-v1",
        reference_value=90.0,
        target_value=90.2,
        time_shift_seconds=0,
        budget_raw_by_cell={"cell_1_1": _budget_specification(count=101, unit="simulation_steps")},
    )
    plan_raw, evidence = _assemble(candidate, baseline)
    with pytest.raises(ComputeAuditError, match="complete budget-specification bytes drifted"):
        _verify(plan_raw, evidence)


@pytest.mark.parametrize("mutation", ["missing", "unknown"])
def test_rejects_undeclared_or_unknown_budget_comparison_mode(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
    mutation: str,
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    plan = load_json_bytes(plan_raw, name="test method-pair plan", require_canonical=True)
    if mutation == "missing":
        del plan["budget_comparison_mode"]
        expected = "keys differ"
    else:
        plan["budget_comparison_mode"] = "UNDECLARED_MODE"
        expected = "budget comparison mode"
    with pytest.raises(ComputeAuditError, match=expected):
        _verify(canonical_json_bytes(plan), evidence)


def test_rejects_caller_objects_instead_of_strict_raw_evidence() -> None:
    with pytest.raises(ComputeAuditError, match="exact MethodPairEvidence"):
        module.verify_method_pair(  # type: ignore[arg-type]
            method_pair_plan_raw=b"{}\n",
            evidence={},
            method_pair_contract_raw=V04_CONTRACT_RAW,
        )


def test_rejects_missing_four_run_evidence(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    missing = dict(evidence.strongest_baseline.evidence_by_execution)
    missing.pop(sorted(missing)[0])
    changed = replace(
        evidence,
        strongest_baseline=replace(evidence.strongest_baseline, evidence_by_execution=missing),
    )
    with pytest.raises(ComputeAuditError, match="evidence set differs"):
        _verify(plan_raw, changed)


def test_rejects_declared_execution_roster_commitment_drift(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    plan = load_json_bytes(plan_raw, name="test method-pair plan", require_canonical=True)
    plan["execution_roster_commitment"]["declared_execution_roster_sha256"] = "0" * 64
    with pytest.raises(ComputeAuditError, match="execution-roster byte commitment drifted"):
        _verify(canonical_json_bytes(plan), evidence)


@pytest.mark.parametrize(
    "field",
    [
        "external_immutable_roster_receipt_present",
        "trusted_external_chronology_established",
        "trusted_launcher_execution_issuance_established",
    ],
)
def test_cannot_self_assert_execution_roster_or_launcher_trust(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
    field: str,
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    plan = load_json_bytes(plan_raw, name="test method-pair plan", require_canonical=True)
    plan["execution_roster_commitment"][field] = True
    with pytest.raises(ComputeAuditError, match="not implemented|not established"):
        _verify(canonical_json_bytes(plan), evidence)


def test_rejects_method_configuration_drift_across_cells(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    _retarget_fixture(
        baseline,
        role="baseline",
        default_method_raw=b"strongest-baseline-method-v1",
        reference_value=100.0,
        target_value=100.5,
        time_shift_seconds=0,
        method_raw_by_cell={"cell_1_1": b"drifted-baseline-method"},
    )
    plan_raw, evidence = _assemble(candidate, baseline)
    with pytest.raises(ComputeAuditError, match="method configuration drifted"):
        _verify(plan_raw, evidence)


def test_rejects_non_method_scientific_input_drift(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    _retarget_fixture(
        baseline,
        role="baseline",
        default_method_raw=b"strongest-baseline-method-v1",
        reference_value=100.0,
        target_value=100.5,
        time_shift_seconds=0,
        network_raw_by_unit={"unit_1": b"changed-network"},
    )
    plan_raw, evidence = _assemble(candidate, baseline)
    with pytest.raises(ComputeAuditError, match="raw payload identities drifted"):
        _verify(plan_raw, evidence)


def test_rejects_duplicate_unit_payload_identity_as_seed_pseudoreplication(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    duplicated_networks = {"unit_1": b"same-network", "unit_2": b"same-network"}
    for fixture, role, method, reference, target, shift in (
        (candidate, "candidate", b"candidate-method-v1", 90.0, 90.2, 0),
        (
            baseline,
            "baseline",
            b"strongest-baseline-method-v1",
            100.0,
            100.5,
            0,
        ),
    ):
        _retarget_fixture(
            fixture,
            role=role,
            default_method_raw=method,
            reference_value=reference,
            target_value=target,
            time_shift_seconds=shift,
            network_raw_by_unit=duplicated_networks,
        )
    with pytest.raises(ComputeAuditError, match="byte-exact pseudoreplication"):
        _assemble(candidate, baseline)


def test_raw_byte_identity_does_not_claim_domain_semantic_independence(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    for fixture, role, method, reference, target in (
        (candidate, "candidate", b"candidate-method-v1", 90.0, 90.2),
        (
            baseline,
            "baseline",
            b"strongest-baseline-method-v1",
            100.0,
            100.5,
        ),
    ):
        _retarget_fixture(
            fixture,
            role=role,
            default_method_raw=method,
            reference_value=reference,
            target_value=target,
            time_shift_seconds=0,
            network_raw_by_unit={"unit_2": b"network-unit_1\n"},
        )
    plan_raw, evidence = _assemble(candidate, baseline)
    report = _verify(plan_raw, evidence)
    assert report["diagnostic_method_pair_replay_pass"] is True
    assert report["diagnostic_raw_unit_payload_identity_replay_pass"] is True
    assert report["domain_semantic_unit_fingerprint_replay_pass"] is False
    assert report["raw_byte_identity_establishes_domain_semantic_independence"] is False
    assert "DOMAIN_SEMANTIC_UNIT_FINGERPRINT_UNIMPLEMENTED" in report["reason_codes"]


def test_rejects_p_value_nonsignificance_as_equivalence(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    plan = load_json_bytes(plan_raw, name="test method-pair plan", require_canonical=True)
    plan["metrics"][0]["p_value_nonsignificance_is_equivalence"] = True
    with pytest.raises(ComputeAuditError, match="p > 0.05"):
        _verify(canonical_json_bytes(plan), evidence)


def test_rejects_baseline_selection_drift(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    registry, protocol, selection, calibration_outputs, derivation_reports = _baseline_selection(
        source_commit=candidate["plan"]["source_commit"],
        selected_method_id="alternate_baseline",
    )
    changed = replace(
        evidence,
        baseline_calibration_output_raw_by_score_record_id=calibration_outputs,
        baseline_comparator_registry_raw=registry,
        baseline_metric_derivation_report_raw_by_score_record_id=derivation_reports,
        baseline_selection_protocol_raw=protocol,
        baseline_selection_report_raw=selection,
    )
    plan = load_json_bytes(plan_raw, name="test method-pair plan", require_canonical=True)
    plan["baseline_selection"].update(
        {
            "comparator_registry_raw_sha256": sha256_bytes(registry),
            "selection_protocol_raw_sha256": sha256_bytes(protocol),
            "selection_report_raw_sha256": sha256_bytes(selection),
        }
    )
    with pytest.raises(ComputeAuditError, match="supplied-score replay"):
        _verify(canonical_json_bytes(plan), changed)


def test_rejects_cherry_picked_calibration_case_roster_attack(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    selection = load_json_bytes(
        evidence.baseline_selection_report_raw,
        name="test baseline selection",
        require_canonical=True,
    )
    rows: list[dict[str, str]] = []
    outputs: dict[str, bytes] = {}
    derivations: dict[str, bytes] = {}
    for method_id, case_id, score in (
        ("alternate_baseline", "calibration_case_001", 0.0),
        ("strongest_baseline_method", "calibration_case_001", 100.0),
        ("strongest_baseline_method", "selected_only_easy_case", -1000.0),
    ):
        row, output_raw, derivation_raw = _calibration_score_evidence(
            method_id=method_id,
            case_id=case_id,
            split_role="TUNE",
            score=score,
        )
        rows.append(row)
        outputs[row["score_record_id"]] = output_raw
        derivations[row["score_record_id"]] = derivation_raw
    selection["calibration_score_records"] = sorted(
        rows,
        key=lambda row: (row["method_id"], row["calibration_case_id"], row["split_role"]),
    )
    selection_raw = canonical_json_bytes(selection)
    changed = replace(
        evidence,
        baseline_calibration_output_raw_by_score_record_id=outputs,
        baseline_metric_derivation_report_raw_by_score_record_id=derivations,
        baseline_selection_report_raw=selection_raw,
    )
    plan = load_json_bytes(plan_raw, name="test method-pair plan", require_canonical=True)
    plan["baseline_selection"]["selection_report_raw_sha256"] = sha256_bytes(selection_raw)
    with pytest.raises(ComputeAuditError, match="identical calibration case/split roster"):
        _verify(canonical_json_bytes(plan), changed)


def test_rejects_registry_source_commit_detached_from_replayed_v03_plans(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    forged_source_commit = "b" * 40
    registry, protocol, selection, outputs, derivations = _baseline_selection(
        source_commit=forged_source_commit
    )
    changed = replace(
        evidence,
        baseline_calibration_output_raw_by_score_record_id=outputs,
        baseline_comparator_registry_raw=registry,
        baseline_metric_derivation_report_raw_by_score_record_id=derivations,
        baseline_selection_protocol_raw=protocol,
        baseline_selection_report_raw=selection,
    )
    plan = load_json_bytes(plan_raw, name="test method-pair plan", require_canonical=True)
    plan["source_commit"] = forged_source_commit
    plan["baseline_selection"].update(
        {
            "comparator_registry_raw_sha256": sha256_bytes(registry),
            "selection_protocol_raw_sha256": sha256_bytes(protocol),
            "selection_report_raw_sha256": sha256_bytes(selection),
        }
    )
    with pytest.raises(ComputeAuditError, match="source commit differs from replayed"):
        _verify(canonical_json_bytes(plan), changed)


@pytest.mark.parametrize(
    "field",
    [
        "baseline_comparator_dependency_lock_raw_by_method",
        "baseline_comparator_implementation_artifact_raw_by_method",
    ],
)
def test_rejects_unreplayed_registry_artifact_bytes(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
    field: str,
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    changed_mapping = dict(getattr(evidence, field))
    changed_mapping["alternate_baseline"] += b"-tampered"
    changed = replace(evidence, **{field: changed_mapping})
    with pytest.raises(ComputeAuditError, match="raw bytes differ"):
        _verify(plan_raw, changed)


def test_rejects_unbound_calibration_output_bytes(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    outputs = dict(evidence.baseline_calibration_output_raw_by_score_record_id)
    record_id = sorted(outputs)[0]
    outputs[record_id] += b"tampered"
    changed = replace(evidence, baseline_calibration_output_raw_by_score_record_id=outputs)
    with pytest.raises(ComputeAuditError, match="raw calibration-output bytes differ"):
        _verify(plan_raw, changed)


def test_rejects_relabeling_same_baseline_bytes_as_another_registered_method(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    registry, protocol, selection, calibration_outputs, derivation_reports = _baseline_selection(
        source_commit=candidate["plan"]["source_commit"],
        selected_method_id="alternate_baseline",
        calibration_scores={
            "alternate_baseline": 90.0,
            "strongest_baseline_method": 100.0,
        },
    )
    changed = replace(
        evidence,
        baseline_calibration_output_raw_by_score_record_id=calibration_outputs,
        baseline_comparator_registry_raw=registry,
        baseline_metric_derivation_report_raw_by_score_record_id=derivation_reports,
        baseline_selection_protocol_raw=protocol,
        baseline_selection_report_raw=selection,
    )
    plan = load_json_bytes(plan_raw, name="test method-pair plan", require_canonical=True)
    plan["baseline_selection"].update(
        {
            "comparator_registry_raw_sha256": sha256_bytes(registry),
            "selection_protocol_raw_sha256": sha256_bytes(protocol),
            "selection_report_raw_sha256": sha256_bytes(selection),
        }
    )
    plan["method_pair"]["strongest_baseline_method_id"] = "alternate_baseline"
    with pytest.raises(ComputeAuditError, match="registry configuration differs"):
        _verify(canonical_json_bytes(plan), changed)


def test_rejects_baseline_score_direction_tamper(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    protocol = load_json_bytes(
        evidence.baseline_selection_protocol_raw,
        name="test baseline protocol",
        require_canonical=True,
    )
    protocol["selection_metric_direction"] = "HIGHER_IS_BETTER"
    protocol_raw = canonical_json_bytes(protocol)
    selection = load_json_bytes(
        evidence.baseline_selection_report_raw,
        name="test baseline selection",
        require_canonical=True,
    )
    selection["selection_protocol_raw_sha256"] = sha256_bytes(protocol_raw)
    selection_raw = canonical_json_bytes(selection)
    changed = replace(
        evidence,
        baseline_selection_protocol_raw=protocol_raw,
        baseline_selection_report_raw=selection_raw,
    )
    plan = load_json_bytes(plan_raw, name="test method-pair plan", require_canonical=True)
    plan["baseline_selection"]["selection_protocol_raw_sha256"] = sha256_bytes(protocol_raw)
    plan["baseline_selection"]["selection_report_raw_sha256"] = sha256_bytes(selection_raw)
    with pytest.raises(ComputeAuditError, match="direction drifted from the baseline plan"):
        _verify(canonical_json_bytes(plan), changed)


def test_rejects_cross_method_order_mismatch(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    plan = load_json_bytes(plan_raw, name="test method-pair plan", require_canonical=True)
    family_id = plan["family_mappings"][0]["family_id"]
    cell_id = candidate["plan"]["design"]["unit_seed_cells"][0]["scientific_cell_id"]
    for index in range(1000):
        seed = _sha(f"known-order-mismatch-{index}")
        if (
            module.expected_first_method_role(
                seed_hex=seed,
                analysis_id=plan["analysis_id"],
                family_id=family_id,
                cell_id=cell_id,
                environment_member="REFERENCE",
            )
            == "STRONGEST_BASELINE"
        ):
            plan["cross_method_randomization"]["seed_hex"] = seed
            break
    with pytest.raises(ComputeAuditError, match="randomized order"):
        _verify(canonical_json_bytes(plan), evidence)


def test_rejects_fixed_work_drift_within_one_method_across_environments(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    first_contrast = baseline["plan"]["contrasts"][0]
    execution_by_id = {row["execution_id"]: row for row in baseline["plan"]["executions"]}
    for execution_id in first_contrast["member_execution_ids"][:1]:
        execution_by_id[execution_id]["expected_work_count"] = 101
        old = baseline["evidence"][execution_id]
        receipt = load_json_bytes(
            old.work_count_receipt_raw, name="test work count", require_canonical=True
        )
        receipt["declared_work_count"] = 101
        raw = canonical_json_bytes(receipt)
        baseline["evidence"][execution_id] = replace(old, work_count_receipt_raw=raw)
        execution_by_id[execution_id]["work_count_receipt_raw_sha256"] = sha256_bytes(raw)
    plan_raw, evidence = _assemble(candidate, baseline)
    with pytest.raises(
        ComputeAuditError,
        match="fixed-work contrast members changed preregistered work count or unit",
    ):
        _verify(plan_raw, evidence)


def test_rejects_fixed_work_drift_within_one_method_across_scientific_units(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    first_contrast = baseline["plan"]["contrasts"][0]
    execution_by_id = {row["execution_id"]: row for row in baseline["plan"]["executions"]}
    for execution_id in first_contrast["member_execution_ids"]:
        execution_by_id[execution_id]["expected_work_count"] = 101
        old = baseline["evidence"][execution_id]
        receipt = load_json_bytes(
            old.work_count_receipt_raw,
            name="test work count",
            require_canonical=True,
        )
        receipt["declared_work_count"] = 101
        raw = canonical_json_bytes(receipt)
        baseline["evidence"][execution_id] = replace(old, work_count_receipt_raw=raw)
        execution_by_id[execution_id]["work_count_receipt_raw_sha256"] = sha256_bytes(raw)
    plan_raw, evidence = _assemble(candidate, baseline)
    with pytest.raises(
        ComputeAuditError,
        match="STRONGEST_BASELINE execution .* differs from the canonical budget specification",
    ):
        _verify(plan_raw, evidence)


def test_rejects_tampered_standalone_sumo_native_adapter_contract(
    pristine_fixtures: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    candidate, baseline = _fresh_pair(pristine_fixtures)
    plan_raw, evidence = _assemble(candidate, baseline)
    changed = replace(
        evidence,
        sumo_native_adapter_contract_raw=evidence.sumo_native_adapter_contract_raw + b"\n",
    )
    with pytest.raises(ComputeAuditError, match="standalone contract raw bytes differ"):
        _verify(plan_raw, changed)


def test_contract_distinguishes_native_adapter_implementation_from_integration() -> None:
    contract = load_json_bytes(V04_CONTRACT_RAW, name="v0.4 contract", require_canonical=False)
    assert sha256_bytes(V04_CONTRACT_RAW) == module.EXPECTED_CONTRACT_SHA256
    assert set(contract["native_adapter_contracts"]) == {
        "PINN_TRAINING",
        "SUMO_TRAFFIC_SIMULATION",
    }
    assert contract["native_adapter_contracts"]["PINN_TRAINING"]["implementation_status"] == (
        "REQUIRED_NOT_IMPLEMENTED"
    )
    sumo = contract["native_adapter_contracts"]["SUMO_TRAFFIC_SIMULATION"]
    assert sumo["implementation_status"] == "IMPLEMENTED_DIAGNOSTIC_NOT_INTEGRATED"
    assert sumo["standalone_contract_raw_sha256"] == (
        module.EXPECTED_SUMO_NATIVE_ADAPTER_CONTRACT_SHA256
    )
    assert sha256_bytes(SUMO_NATIVE_ADAPTER_CONTRACT_RAW) == (
        module.EXPECTED_SUMO_NATIVE_ADAPTER_CONTRACT_SHA256
    )
    assert "NATIVE_SUMO_METHOD_PAIR_INTEGRATION_UNIMPLEMENTED" in contract["formal_blockers"]
    assert (
        "BASELINE_CALIBRATION_NATIVE_METRIC_DERIVATION_UNIMPLEMENTED" in contract["formal_blockers"]
    )
    assert (
        contract["baseline_selection_policy"][
            "native_calibration_metric_derivation_replay_implemented"
        ]
        is False
    )
    assert contract["baseline_selection_policy"]["comparator_reproducible_build_proven"] is False
    assert contract["admission_policy"]["scientific_inference_can_pass"] is False
