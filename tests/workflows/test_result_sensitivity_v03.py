from __future__ import annotations

import copy
import hashlib
import importlib.util
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import verify_result_sensitivity_v03 as module
from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    load_json_bytes,
    sha256_bytes,
    sha256_value,
)

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_RAW = (ROOT / "configs/environments/result_sensitivity_contract_v0.3.json").read_bytes()


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("ascii")).hexdigest()


def _compute_v03_test_helpers() -> Any:
    path = ROOT / "tests/workflows/test_compute_environment_identity_admission_v03.py"
    spec = importlib.util.spec_from_file_location("compute_v03_integration_helpers", path)
    if spec is None or spec.loader is None:
        raise AssertionError("cannot load compute v0.3 integration helpers")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def _factor_identities(label: str) -> dict[str, str]:
    return {axis: _sha(f"{label}-{axis}") for axis in module.AXES}


def _fixture(
    *,
    result_delta: float = 0.5,
    wall_clock: bool = False,
    share_within_block_allocation: bool = True,
    reuse_allocation_across_blocks: bool = False,
    contrast_spec: tuple[str, list[str], str] | None = None,
) -> dict[str, Any]:
    analysis_id = "analysis_v03_test"
    environment_contract_raw = canonical_json_bytes(
        {"schema_version": "SYNTHETIC_COMPUTE_ENVIRONMENT_CONTRACT-v0.3"}
    )
    units = ["unit_1", "unit_2", "unit_3"]
    seeds = ["seed_1", "seed_2"]
    cells: list[dict[str, Any]] = []
    for unit in units:
        for seed in seeds:
            cells.append(
                {
                    "declared_scientific_unit_id": unit,
                    "scientific_cell_id": f"cell_{unit[-1]}_{seed[-1]}",
                    "seed_assignment_sha256": sha256_bytes(f"seed-{seed}".encode()),
                    "seed_id": seed,
                }
            )
    cells.sort(key=lambda row: row["scientific_cell_id"])
    if contrast_spec is None:
        contrast_spec = ("SAME_HOST_REPEAT", [], "NO_FACTOR_AXIS_CHANGE")
    contrast_specs = [contrast_spec for _ in cells]
    metrics = [
        {
            "absolute_equivalence_tolerance_hex": (1.0).hex(),
            "direction": "LOWER_IS_BETTER",
            "estimand": "network_total_time_loss",
            "metric_id": "total_time_loss_s",
            "missing_value_policy": "FAIL_CLOSED",
            "relative_equivalence_tolerance_hex": (0.0).hex(),
            "transformation": "IDENTITY",
        }
    ]
    evidence: dict[str, module.ExecutionEvidence] = {}
    reports: dict[bytes, dict[str, Any]] = {}
    executions: list[dict[str, Any]] = []
    contrasts: list[dict[str, Any]] = []
    ordered_execution_ids: list[str] = []
    block_assignments: list[dict[str, str]] = []

    for cell_index, (cell, contrast_spec) in enumerate(zip(cells, contrast_specs, strict=True)):
        contrast_type, changed_axes, category = contrast_spec
        contrast_id = f"contrast_{cell_index:02d}"
        execution_ids = [f"exec_{cell_index:02d}_a", f"exec_{cell_index:02d}_b"]
        contrasts.append(
            {
                "contrast_family_id": f"family_{contrast_type.lower()}",
                "contrast_id": contrast_id,
                "contrast_type": contrast_type,
                "member_execution_ids": execution_ids,
                "preregistered_axis_category": category,
                "preregistered_changed_axes": changed_axes,
                "preregistered_host_instance_relationship": (
                    "SAME_PHYSICAL_INSTANCE"
                    if contrast_type in {"SAME_HOST_REPEAT", "SAME_HOST_SUMO_VERSION"}
                    else "DIFFERENT_PHYSICAL_INSTANCE"
                ),
            }
        )
        payloads = {
            "budget": f"budget-{cell['scientific_cell_id']}".encode(),
            "method": b"method-configuration-v1",
            "network": f"network-{cell['declared_scientific_unit_id']}".encode(),
            "seed": f"seed-{cell['seed_id']}".encode(),
        }
        roles = {
            "budget": "BUDGET_SPECIFICATION",
            "method": "METHOD_CONFIGURATION",
            "network": "TRAFFIC_NETWORK",
            "seed": "SEED_ASSIGNMENT",
        }
        semantic_manifest_raw = canonical_json_bytes(
            {
                "declared_scientific_unit_id": cell["declared_scientific_unit_id"],
                "payloads": [
                    {
                        "byte_length": len(payloads[payload_id]),
                        "payload_id": payload_id,
                        "raw_sha256": sha256_bytes(payloads[payload_id]),
                        "semantic_role": roles[payload_id],
                    }
                    for payload_id in sorted(payloads)
                ],
                "schema_version": "SCIENTIFIC_SEMANTIC_PAYLOAD_MANIFEST-v0.3",
                "scientific_cell_id": cell["scientific_cell_id"],
                "seed_assignment_sha256": cell["seed_assignment_sha256"],
                "seed_id": cell["seed_id"],
            }
        )
        scientific_workload_raw = canonical_json_bytes(
            {
                "budget_artifact_sha256": sha256_bytes(payloads["budget"]),
                "declared_scientific_unit_id": cell["declared_scientific_unit_id"],
                "method_artifact_sha256": sha256_bytes(payloads["method"]),
                "schema_version": "SCIENTIFIC_WORKLOAD-v0.3",
                "scientific_cell_id": cell["scientific_cell_id"],
                "scientific_work_budget_kind": "FIXED_WORK",
                "seed_assignment_sha256": cell["seed_assignment_sha256"],
                "seed_id": cell["seed_id"],
                "semantic_payload_manifest_raw_sha256": sha256_bytes(semantic_manifest_raw),
                "work_count_unit": "simulation_steps",
                "workload_kind": "SUMO_TRAFFIC_SIMULATION",
            }
        )

        base_factors = _factor_identities(f"base-{cell_index}")
        second_factors = dict(base_factors)
        for axis in changed_axes:
            second_factors[axis] = _sha(f"changed-{cell_index}-{axis}")
        same_host = contrast_type in {"SAME_HOST_REPEAT", "SAME_HOST_SUMO_VERSION"}
        physical_instances = [
            _sha(f"host-{cell_index}-a"),
            _sha(f"host-{cell_index}-a" if same_host else f"host-{cell_index}-b"),
        ]

        for member_index, execution_id in enumerate(execution_ids):
            pre_raw = f"PRE-{execution_id}".encode()
            workload_raw = f"WORKLOAD-{execution_id}".encode()
            post_raw = f"POST-{execution_id}".encode()
            environment_id = f"environment_{cell_index}_{member_index}"
            allocation_block = (
                0 if reuse_allocation_across_blocks and cell_index < 2 else cell_index
            )
            allocation_scope = (
                f"block-{allocation_block}" if share_within_block_allocation else execution_id
            )
            cpuset = _sha(f"cpuset-{allocation_scope}")
            device = _sha(f"device-{allocation_scope}")
            gpu_visible_set = _sha(f"gpu-visible-set-{allocation_scope}")
            allocation = _sha(f"allocation-{allocation_scope}")
            process = _sha(f"process-{execution_id}")
            process_nonce = _sha(f"process-nonce-{execution_id}")
            run_id = f"run_{execution_id}"
            factors = base_factors if member_index == 0 else second_factors
            runtime_composite = sha256_value(
                [{"axis": axis, "identity": factors[axis]} for axis in module.AXES]
            )
            value = 100.0 + (result_delta if member_index else 0.0)
            scientific_result_raw = canonical_json_bytes(
                {
                    "analysis_id": analysis_id,
                    "execution_id": execution_id,
                    "metrics": [{"metric_id": "total_time_loss_s", "value_hex": value.hex()}],
                    "schema_version": "SCIENTIFIC_RESULT_ARTIFACT-v0.3",
                    "scientific_cell_id": cell["scientific_cell_id"],
                }
            )
            semantic_result_manifest_raw = canonical_json_bytes(
                {
                    "analysis_id": analysis_id,
                    "execution_id": execution_id,
                    "metric_ids": ["total_time_loss_s"],
                    "schema_version": "SCIENTIFIC_RESULT_MANIFEST-v0.3",
                    "scientific_cell_id": cell["scientific_cell_id"],
                    "scientific_result_raw_sha256": sha256_bytes(scientific_result_raw),
                }
            )
            placement_raw = canonical_json_bytes(
                {
                    "analysis_id": analysis_id,
                    "environment_id": environment_id,
                    "execution_id": execution_id,
                    "placement_token_sha256": _sha(f"placement-{execution_id}"),
                    "requested_cpuset_identity_sha256": cpuset,
                    "requested_device_identity_sha256": device,
                    "requested_gpu_visible_set_identity_sha256": gpu_visible_set,
                    "requested_resource_class": "synthetic_resource",
                    "schema_version": "LAUNCHER_PLACEMENT-v0.3",
                    "scientific_workload_raw_sha256": sha256_bytes(scientific_workload_raw),
                }
            )
            work_count_trace_raw = f"TRACE-{execution_id}".encode()
            work_count_receipt_raw = canonical_json_bytes(
                {
                    "allocation_identity_sha256": allocation,
                    "analysis_id": analysis_id,
                    "declared_work_count": 100,
                    "execution_id": execution_id,
                    "gpu_visible_set_identity_sha256": gpu_visible_set,
                    "process_identity_sha256": process,
                    "raw_trace_sha256": sha256_bytes(work_count_trace_raw),
                    "run_id": run_id,
                    "schema_version": "WORK_COUNT_RECEIPT-v0.3",
                    "work_count_unit": "simulation_steps",
                    "workload_kind": "SUMO_TRAFFIC_SIMULATION",
                    "workload_receipt_sha256": sha256_bytes(workload_raw),
                }
            )
            wall_receipt_raw = None
            sampler_source_raw = None
            sampler_executable_raw = None
            if wall_clock:
                sampler_source_raw = b"synthetic sampler source v1"
                sampler_executable_raw = b"synthetic sampler executable v1"
                samples = [index * 100 for index in range(30)]
                wall_receipt_raw = canonical_json_bytes(
                    {
                        "allocation_identity_sha256": allocation,
                        "analysis_id": analysis_id,
                        "concurrent_scientific_workload_count_max": 1,
                        "cpuset_identity_sha256": cpuset,
                        "exclusive_allocation_observed": True,
                        "execution_id": execution_id,
                        "fixed_sampling_interval_ns": 100,
                        "gpu_visible_set_identity_sha256": gpu_visible_set,
                        "maximum_gap_ns": 100,
                        "maximum_interval_deviation_ppm": 0,
                        "observed_maximum_gap_ns": 100,
                        "process_identity_sha256": process,
                        "sample_monotonic_ns": samples,
                        "sampler_executable_raw_sha256": sha256_bytes(sampler_executable_raw),
                        "sampler_source_raw_sha256": sha256_bytes(sampler_source_raw),
                        "schema_version": "WALL_CLOCK_SAMPLER-v0.3",
                        "selected_device_identity_sha256": device,
                        "workload_end_monotonic_ns": samples[-1],
                        "workload_receipt_sha256": sha256_bytes(workload_raw),
                        "workload_start_monotonic_ns": samples[0],
                    }
                )
            evidence[execution_id] = module.ExecutionEvidence(
                pre_raw=pre_raw,
                workload_raw=workload_raw,
                post_raw=post_raw,
                scientific_workload_raw=scientific_workload_raw,
                semantic_payload_manifest_raw=semantic_manifest_raw,
                semantic_payload_raw_by_id=payloads,
                launcher_placement_raw=placement_raw,
                work_count_receipt_raw=work_count_receipt_raw,
                work_count_trace_raw=work_count_trace_raw,
                scientific_result_raw=scientific_result_raw,
                semantic_result_manifest_raw=semantic_result_manifest_raw,
                wall_clock_sampler_raw=wall_receipt_raw,
                wall_clock_sampler_source_raw=sampler_source_raw,
                wall_clock_sampler_executable_raw=sampler_executable_raw,
            )
            report = {
                "allocation_identity_sha256": allocation,
                "cpuset_identity_sha256": cpuset,
                "workload_exposed_firmware_class_identity_sha256": _sha(
                    "execution-resource-firmware-class"
                ),
                "workload_exposed_resource_class_identity_sha256": _sha(
                    "execution-resource-hardware-class"
                ),
                "firmware_driver_identity_sha256": factors["FIRMWARE_DRIVER"],
                "formal_admission": False,
                "gpu_visible_set_identity_sha256": gpu_visible_set,
                "interpreter_runtime_identity_sha256": factors["INTERPRETER_RUNTIME"],
                "numerical_policy_identity_sha256": factors["NUMERICAL_POLICY"],
                "os_kernel_identity_sha256": factors["OS_KERNEL"],
                "physical_hardware_identity_sha256": factors["PHYSICAL_HARDWARE"],
                "physical_instance_identity_sha256": physical_instances[member_index],
                "post_collected_at_utc": (
                    f"2026-01-01T00:00:{3 + 2 * (2 * cell_index + member_index):02d}Z"
                ),
                "post_raw_sha256": sha256_bytes(post_raw),
                "pre_collected_at_utc": (
                    f"2026-01-01T00:00:{2 + 2 * (2 * cell_index + member_index):02d}Z"
                ),
                "pre_raw_sha256": sha256_bytes(pre_raw),
                "process_identity_sha256": process,
                "process_nonce_sha256": process_nonce,
                "result_manifest_sha256": sha256_bytes(semantic_result_manifest_raw),
                "run_id": run_id,
                "runtime_equivalence_identity_sha256": runtime_composite,
                "schema_version": "COMPUTE_ENVIRONMENT_PAIR-v0.3",
                "scientific_input_manifest_sha256": sha256_bytes(scientific_workload_raw),
                "scientific_libraries_identity_sha256": factors["SCIENTIFIC_LIBRARIES"],
                "selected_device_identity_sha256": device,
                "sumo_traci_runtime_identity_sha256": factors["SUMO_TRACI_RUNTIME"],
                "upstream_pair_sha256": _sha(f"upstream-pair-{execution_id}"),
                "upstream_reason_codes": sorted(module.REQUIRED_UPSTREAM_COMPUTE_REASON_CODES),
                "workload_receipt_sha256": sha256_bytes(workload_raw),
                "workload_end_monotonic_ns": 2900 if wall_clock else 300,
                "workload_spec_raw_sha256": _sha(f"workload-spec-{execution_id}"),
                "workload_start_monotonic_ns": 0 if wall_clock else 200,
                "wall_clock_performance_controls_closed": False,
                "wall_clock_unclosed_performance_controls": list(
                    module.WALL_CLOCK_UNCLOSED_CONTROLS
                ),
            }
            reports[pre_raw] = report
            executions.append(
                {
                    "compute_workload_spec_raw_sha256": report["workload_spec_raw_sha256"],
                    "contrast_id": contrast_id,
                    "environment_id": environment_id,
                    "execution_id": execution_id,
                    "expected_cpuset_identity_sha256": cpuset,
                    "expected_gpu_visible_set_identity_sha256": gpu_visible_set,
                    "expected_post_raw_sha256": sha256_bytes(post_raw),
                    "expected_pre_raw_sha256": sha256_bytes(pre_raw),
                    "expected_selected_device_identity_sha256": device,
                    "expected_work_count": 100,
                    "expected_work_count_unit": "simulation_steps",
                    "expected_workload_receipt_sha256": sha256_bytes(workload_raw),
                    "launcher_placement_raw_sha256": sha256_bytes(placement_raw),
                    "scientific_cell_id": cell["scientific_cell_id"],
                    "scientific_result_raw_sha256": sha256_bytes(scientific_result_raw),
                    "scientific_work_budget_kind": "FIXED_WORK",
                    "scientific_workload_raw_sha256": sha256_bytes(scientific_workload_raw),
                    "semantic_payload_manifest_raw_sha256": sha256_bytes(semantic_manifest_raw),
                    "semantic_result_manifest_raw_sha256": sha256_bytes(
                        semantic_result_manifest_raw
                    ),
                    "wall_clock_max_gap_ns": 100 if wall_clock else None,
                    "wall_clock_max_interval_deviation_ppm": 0 if wall_clock else None,
                    "wall_clock_sampler_executable_raw_sha256": (
                        sha256_bytes(sampler_executable_raw) if wall_clock else None
                    ),
                    "wall_clock_sampler_raw_sha256": (
                        sha256_bytes(wall_receipt_raw) if wall_clock else None
                    ),
                    "wall_clock_sampler_source_raw_sha256": (
                        sha256_bytes(sampler_source_raw) if wall_clock else None
                    ),
                    "wall_clock_sampling_interval_ns": 100 if wall_clock else None,
                    "wall_clock_telemetry_enabled": wall_clock,
                    "work_count_receipt_raw_sha256": sha256_bytes(work_count_receipt_raw),
                    "work_count_trace_raw_sha256": sha256_bytes(work_count_trace_raw),
                    "workload_kind": "SUMO_TRAFFIC_SIMULATION",
                }
            )
            ordered_execution_ids.append(execution_id)
            block_assignments.append(
                {
                    "block_id": f"block_{cell_index:02d}",
                    "contrast_id": contrast_id,
                    "execution_id": execution_id,
                    "scientific_cell_id": cell["scientific_cell_id"],
                }
            )

    executions.sort(key=lambda row: row["execution_id"])
    contrasts.sort(key=lambda row: row["contrast_id"])
    block_assignments.sort(key=lambda row: row["execution_id"])
    order_raw = canonical_json_bytes(
        {
            "analysis_id": analysis_id,
            "block_assignments": block_assignments,
            "first_environment_pre_not_before_utc": "2026-01-01T00:00:01Z",
            "generated_at_utc": "2026-01-01T00:00:00Z",
            "ordered_execution_ids": ordered_execution_ids,
            "randomization_seed_commitment_sha256": _sha("randomization-seed"),
            "receipt_nonce_sha256": _sha("order-receipt-nonce"),
            "schema_version": "RESULT_SENSITIVITY_EXECUTION_ORDER-v0.3",
            "strategy": "BLOCK_RANDOMIZED_WITHIN_SCIENTIFIC_UNIT_SEED",
        }
    )
    plan = {
        "analysis_id": analysis_id,
        "allocation_reuse_policy": {
            "cross_block_reuse": "FORBIDDEN",
            "within_block_shared_allocation": "ALLOWED_PREFERRED",
        },
        "contrasts": contrasts,
        "design": {
            "declared_scientific_units": [
                {
                    "declared_scientific_unit_id": unit,
                    "sampling_hierarchy_status": "DECLARED_NOT_PROVEN_INDEPENDENT",
                }
                for unit in units
            ],
            "full_seed_by_declared_unit_crossing_required": True,
            "scientific_independence_claimed": False,
            "seeds": seeds,
            "seeds_counted_as_scientific_replicates": False,
            "unit_seed_cells": cells,
        },
        "environment_contract_sha256": sha256_bytes(environment_contract_raw),
        "execution_order_receipt_sha256": sha256_bytes(order_raw),
        "executions": executions,
        "method_comparison_policy": {
            "candidate_vs_strongest_baseline_difference_in_differences_implemented": False,
            "method_pair_blocking_implemented": False,
        },
        "metrics": metrics,
        "preregistration_report_sha256": _sha("preregistration-report"),
        "schema_version": "RESULT_SENSITIVITY_ANALYSIS_PLAN-v0.3",
        "source_commit": "1" * 40,
        "status": "FROZEN_FOR_EXECUTION",
    }

    def verifier(**kwargs: Any) -> dict[str, Any]:
        assert set(kwargs) == {
            "pre_raw",
            "workload_raw",
            "post_raw",
            "expected_workload_spec_raw_sha256",
            "scientific_workload_raw",
            "contract",
            "contract_raw",
        }
        report = reports[kwargs["pre_raw"]]
        assert report["workload_receipt_sha256"] == sha256_bytes(kwargs["workload_raw"])
        assert report["post_raw_sha256"] == sha256_bytes(kwargs["post_raw"])
        assert report["workload_spec_raw_sha256"] == kwargs["expected_workload_spec_raw_sha256"]
        assert report["scientific_input_manifest_sha256"] == sha256_bytes(
            kwargs["scientific_workload_raw"]
        )
        assert kwargs["contract_raw"] == environment_contract_raw
        return copy.deepcopy(report)

    return {
        "environment_contract_raw": environment_contract_raw,
        "evidence": evidence,
        "order_raw": order_raw,
        "plan": plan,
        "reports": reports,
        "verifier": verifier,
    }


def _run(fixture: dict[str, Any]) -> dict[str, Any]:
    return module.verify_analysis(
        analysis_plan_raw=canonical_json_bytes(fixture["plan"]),
        evidence_by_execution=fixture["evidence"],
        execution_order_receipt_raw=fixture["order_raw"],
        environment_contract_raw=fixture["environment_contract_raw"],
        environment_verifier=fixture["verifier"],
        test_only_allow_environment_verifier=True,
        sensitivity_contract_raw=CONTRACT_RAW,
    )


def _fixture_with_real_compute_v03_environment() -> dict[str, Any]:
    """Replace every injected environment report with a real v0.3 raw triple."""

    fixture = _fixture(share_within_block_allocation=False)
    helpers = _compute_v03_test_helpers()
    _, environment_contract_raw = helpers._contract()
    fixture["environment_contract_raw"] = environment_contract_raw
    fixture["plan"]["environment_contract_sha256"] = sha256_bytes(environment_contract_raw)
    fixture["reports"] = {}
    execution_by_id = {
        execution["execution_id"]: execution for execution in fixture["plan"]["executions"]
    }

    def changed_axes(
        base_axes: dict[str, Any], axes_to_change: list[str], *, label: str
    ) -> dict[str, Any]:
        axes = copy.deepcopy(base_axes)
        for axis in axes_to_change:
            compute_axis = axis.lower()
            evidence = axes[compute_axis]["evidence"]
            if axis == "PHYSICAL_HARDWARE":
                evidence["cpu"]["model_name"] = f"synthetic-cpu-{label}"
            elif axis == "FIRMWARE_DRIVER":
                evidence["cpu_microcode"] = f"0x{1000 + len(label):x}"
            elif axis == "OS_KERNEL":
                evidence["platform_release"] = f"synthetic-{label}"
            elif axis == "SUMO_TRACI_RUNTIME":
                evidence["sumo"]["binary_sha256"] = _sha(f"sumo-binary-{label}")
            else:  # pragma: no cover - current integration matrix changes only these axes
                raise AssertionError(f"no real-compute fixture mutation for {axis}")
            axes[compute_axis]["identity_sha256"] = sha256_value(evidence)
        return axes

    adapter = module._default_environment_verifier()
    for contrast_index, contrast in enumerate(fixture["plan"]["contrasts"]):
        same_host = contrast["preregistered_host_instance_relationship"] == "SAME_PHYSICAL_INSTANCE"
        for member_index, execution_id in enumerate(contrast["member_execution_ids"]):
            old_evidence = fixture["evidence"][execution_id]
            execution = execution_by_id[execution_id]
            host_suffix = (
                f"integration-{contrast_index}-a"
                if same_host or member_index == 0
                else f"integration-{contrast_index}-b"
            )
            physical = helpers._physical(suffix=host_suffix)
            allocation = helpers._allocation()
            allocation["execution_boundary"]["mountinfo_sha256"] = _sha(
                f"allocation-boundary-{execution_id}"
            )
            axes = changed_axes(
                helpers._axes(allocation=allocation),
                contrast["preregistered_changed_axes"] if member_index else [],
                label=execution_id,
            )
            process = {
                "boot_id_sha256": _sha("integration-boot"),
                "executable_sha256": _sha("integration-python"),
                "parent_process_id": 900,
                "process_id": 1000 + 2 * contrast_index + member_index,
                "process_start_ticks": 10000 + 2 * contrast_index + member_index,
            }
            receipt_common = {
                "axes": axes,
                "physical": physical,
                "allocation": allocation,
            }
            pre = helpers._receipt(phase="ENV_PRE", monotonic_ns=100, **receipt_common)
            post = helpers._receipt(phase="ENV_POST", monotonic_ns=400, **receipt_common)
            execution_sequence_index = 2 * contrast_index + member_index
            for receipt, timestamp in (
                (
                    pre,
                    f"2026-08-29T00:00:{2 + 2 * execution_sequence_index:02d}Z",
                ),
                (
                    post,
                    f"2026-08-29T00:00:{3 + 2 * execution_sequence_index:02d}Z",
                ),
            ):
                receipt["collection_time_utc"] = timestamp
                receipt["process_identity"] = copy.deepcopy(process)
                receipt["process_nonce"] = _sha(f"process-nonce-{execution_id}")
                receipt["run_id"] = f"run_{execution_id}"
                receipt["scientific_input_manifest_sha256"] = sha256_bytes(
                    old_evidence.scientific_workload_raw
                )
                receipt["workload_id"] = f"workload_{execution_id}"
                receipt["workload_spec_sha256"] = _sha(f"workload-spec-{execution_id}")
                helpers._refresh_receipt(receipt)
            pre_raw = canonical_json_bytes(pre)
            post_raw = canonical_json_bytes(post)
            workload = helpers._workload(pre_raw, post_raw)
            workload["result_manifest_sha256"] = sha256_bytes(
                old_evidence.semantic_result_manifest_raw
            )
            workload["scientific_input_manifest_sha256"] = sha256_bytes(
                old_evidence.scientific_workload_raw
            )
            workload["workload_receipt_sha256"] = sha256_value(
                {key: value for key, value in workload.items() if key != "workload_receipt_sha256"}
            )
            workload_raw = canonical_json_bytes(workload)
            environment_report = adapter(
                pre_raw=pre_raw,
                workload_raw=workload_raw,
                post_raw=post_raw,
                expected_workload_spec_raw_sha256=pre["workload_spec_sha256"],
                scientific_workload_raw=old_evidence.scientific_workload_raw,
                contract=helpers._contract()[0],
                contract_raw=environment_contract_raw,
            )

            launcher = load_json_bytes(
                old_evidence.launcher_placement_raw,
                name="integration launcher placement",
                require_canonical=True,
            )
            launcher["requested_cpuset_identity_sha256"] = environment_report[
                "cpuset_identity_sha256"
            ]
            launcher["requested_device_identity_sha256"] = environment_report[
                "selected_device_identity_sha256"
            ]
            launcher["requested_gpu_visible_set_identity_sha256"] = environment_report[
                "gpu_visible_set_identity_sha256"
            ]
            launcher_raw = canonical_json_bytes(launcher)

            work_count = load_json_bytes(
                old_evidence.work_count_receipt_raw,
                name="integration work-count receipt",
                require_canonical=True,
            )
            work_count["allocation_identity_sha256"] = environment_report[
                "allocation_identity_sha256"
            ]
            work_count["gpu_visible_set_identity_sha256"] = environment_report[
                "gpu_visible_set_identity_sha256"
            ]
            work_count["process_identity_sha256"] = environment_report["process_identity_sha256"]
            work_count["run_id"] = environment_report["run_id"]
            work_count["workload_receipt_sha256"] = sha256_bytes(workload_raw)
            work_count_raw = canonical_json_bytes(work_count)

            fixture["evidence"][execution_id] = module.ExecutionEvidence(
                pre_raw=pre_raw,
                workload_raw=workload_raw,
                post_raw=post_raw,
                scientific_workload_raw=old_evidence.scientific_workload_raw,
                semantic_payload_manifest_raw=old_evidence.semantic_payload_manifest_raw,
                semantic_payload_raw_by_id=old_evidence.semantic_payload_raw_by_id,
                launcher_placement_raw=launcher_raw,
                work_count_receipt_raw=work_count_raw,
                work_count_trace_raw=old_evidence.work_count_trace_raw,
                scientific_result_raw=old_evidence.scientific_result_raw,
                semantic_result_manifest_raw=old_evidence.semantic_result_manifest_raw,
            )
            execution.update(
                {
                    "compute_workload_spec_raw_sha256": environment_report[
                        "workload_spec_raw_sha256"
                    ],
                    "expected_cpuset_identity_sha256": environment_report["cpuset_identity_sha256"],
                    "expected_gpu_visible_set_identity_sha256": environment_report[
                        "gpu_visible_set_identity_sha256"
                    ],
                    "expected_post_raw_sha256": sha256_bytes(post_raw),
                    "expected_pre_raw_sha256": sha256_bytes(pre_raw),
                    "expected_selected_device_identity_sha256": environment_report[
                        "selected_device_identity_sha256"
                    ],
                    "expected_workload_receipt_sha256": sha256_bytes(workload_raw),
                    "launcher_placement_raw_sha256": sha256_bytes(launcher_raw),
                    "work_count_receipt_raw_sha256": sha256_bytes(work_count_raw),
                }
            )
    return fixture


def _run_with_default_environment_verifier(fixture: dict[str, Any]) -> dict[str, Any]:
    return module.verify_analysis(
        analysis_plan_raw=canonical_json_bytes(fixture["plan"]),
        evidence_by_execution=fixture["evidence"],
        execution_order_receipt_raw=fixture["order_raw"],
        environment_contract_raw=fixture["environment_contract_raw"],
        environment_verifier=None,
        sensitivity_contract_raw=CONTRACT_RAW,
    )


def test_injected_environment_verifier_is_explicitly_test_only_and_non_diagnostic() -> None:
    report = _run(_fixture())
    assert report["diagnostic_design_and_environment_replay_pass"] is False
    assert report["diagnostic_result_byte_sensitivity_replay_pass"] is False
    assert report["diagnostic_scientific_input_raw_binding_replay_pass"] is False
    assert report["diagnostic_all_preregistered_equivalence_checks_passed"] is False
    assert report["diagnostic_engineering_qc_pass"] is False
    assert report["formal_engineering_qc_pass"] is False
    assert report["formal_result_sensitivity_admission"] is False
    assert report["distinct_declared_scientific_unit_count"] == 3
    assert "independent_scientific_unit_count" not in report
    assert report["seed_count"] == 2
    assert report["seeds_counted_as_scientific_replicates"] is False
    assert report["scientific_independence_established"] is False
    assert report["scientific_inference_supported"] is False
    assert report["environment_verifier_mode"] == "TEST_ONLY_INJECTED"
    assert report["upstream_compute_reason_codes"] == sorted(
        module.REQUIRED_UPSTREAM_COMPUTE_REASON_CODES
    )
    assert all(
        execution["upstream_compute_reason_codes"]
        == sorted(module.REQUIRED_UPSTREAM_COMPUTE_REASON_CODES)
        for execution in report["replayed_executions"].values()
    )
    assert "TEST_ONLY_ENVIRONMENT_VERIFIER_INJECTION" in report["reason_codes"]
    assert "SCIENTIFIC_RESULT_ESTIMAND_SEMANTIC_REPLAY_UNIMPLEMENTED" in report["reason_codes"]
    assert "RANDOMIZATION_SEED_REVEAL_AND_ORDER_REPLAY_UNIMPLEMENTED" in report["reason_codes"]
    assert report["diagnostic_method_pair_environment_difference_in_differences_pass"] is False
    assert (
        "CANDIDATE_STRONGEST_BASELINE_DIFFERENCE_IN_DIFFERENCES_UNIMPLEMENTED"
        in report["reason_codes"]
    )


def test_upstream_compute_reason_codes_are_preserved_per_execution_and_unioned() -> None:
    fixture = _fixture()
    first_report = next(iter(fixture["reports"].values()))
    extra_reason = "WORKLOAD_CPU_TOPOLOGY_CLASS_INCOMPLETE"
    first_report["upstream_reason_codes"] = sorted(
        [*first_report["upstream_reason_codes"], extra_reason]
    )
    report = _run(fixture)
    assert extra_reason in report["upstream_compute_reason_codes"]
    exact_lists = [
        execution["upstream_compute_reason_codes"]
        for execution in report["replayed_executions"].values()
    ]
    assert sum(extra_reason in reasons for reasons in exact_lists) == 1
    assert report["upstream_compute_reason_codes"] == sorted(
        {reason for reasons in exact_lists for reason in reasons}
    )
    assert report["upstream_compute_evidence_reason_codes"] == [extra_reason]
    assert report["diagnostic_all_preregistered_equivalence_checks_passed"] is False
    assert f"UPSTREAM_COMPUTE_EVIDENCE_INCOMPLETE:{extra_reason}" in report["reason_codes"]


def test_incomplete_firmware_identity_cannot_support_common_runtime_equivalence() -> None:
    fixture = _fixture(
        share_within_block_allocation=False,
        contrast_spec=(
            "CROSS_HOST_COMMON_RUNTIME",
            [],
            "HOST_INSTANCE_CHANGE_WITH_COMMON_RUNTIME",
        ),
    )
    reason = "FIRMWARE_IDENTITY_INCOMPLETE"
    for report in fixture["reports"].values():
        report["upstream_reason_codes"] = sorted([*report["upstream_reason_codes"], reason])
    result = _run(fixture)
    assert result["diagnostic_design_and_environment_replay_pass"] is False
    assert result["diagnostic_result_byte_sensitivity_replay_pass"] is False
    assert result["diagnostic_all_preregistered_equivalence_checks_passed"] is False
    assert result["upstream_compute_evidence_reason_codes"] == [reason]
    assert f"UPSTREAM_COMPUTE_EVIDENCE_INCOMPLETE:{reason}" in result["reason_codes"]


@pytest.mark.parametrize("mutation", ["missing_global", "not_sorted"])
def test_upstream_compute_reason_codes_fail_closed(mutation: str) -> None:
    fixture = _fixture()
    report = next(iter(fixture["reports"].values()))
    if mutation == "missing_global":
        report["upstream_reason_codes"].remove(
            "GPU_IDENTIFIER_PREIMAGE_FORMAT_ATTESTATION_UNIMPLEMENTED"
        )
        expected = "mandatory global blockers"
    else:
        report["upstream_reason_codes"].reverse()
        expected = "sorted and unique"
    with pytest.raises(ComputeAuditError, match=expected):
        _run(fixture)


def test_cross_host_common_runtime_is_instance_relation_not_a_causal_axis() -> None:
    report = _run(
        _fixture(
            share_within_block_allocation=False,
            contrast_spec=(
                "CROSS_HOST_COMMON_RUNTIME",
                [],
                "HOST_INSTANCE_CHANGE_WITH_COMMON_RUNTIME",
            ),
        )
    )
    row = next(
        item
        for item in report["contrast_classification"]
        if item["contrast_type"] == "CROSS_HOST_COMMON_RUNTIME"
    )
    assert row["changed_axes"] == []
    assert row["derived_axis_category"] == "HOST_INSTANCE_CHANGE_WITH_COMMON_RUNTIME"
    assert row["host_instance_relationship"] == "DIFFERENT_PHYSICAL_INSTANCE"
    assert row["exact_compute_placement_equal"] is False
    assert row["execution_resource_hardware_class_equal"] is True


def test_same_host_single_factor_contrast_requires_exact_compute_placement() -> None:
    with pytest.raises(ComputeAuditError, match="changed exact compute placement"):
        _run(_fixture(share_within_block_allocation=False))


def test_resource_class_change_cannot_hide_outside_physical_hardware_axis() -> None:
    fixture = _fixture()
    second_id = fixture["plan"]["contrasts"][0]["member_execution_ids"][1]
    report = fixture["reports"][fixture["evidence"][second_id].pre_raw]
    report["workload_exposed_resource_class_identity_sha256"] = _sha(
        "changed-cpuset-cardinality-numa-or-selected-gpu-class"
    )
    with pytest.raises(ComputeAuditError, match="without PHYSICAL_HARDWARE axis change"):
        _run(fixture)


def test_cross_host_hardware_stack_bundle_isolated_from_five_runtime_axes() -> None:
    report = _run(
        _fixture(
            contrast_spec=(
                "CROSS_HOST_HARDWARE_STACK_BUNDLE",
                ["PHYSICAL_HARDWARE", "FIRMWARE_DRIVER"],
                "JOINT__PHYSICAL_HARDWARE__FIRMWARE_DRIVER",
            )
        )
    )
    row = next(
        item
        for item in report["contrast_classification"]
        if item["contrast_type"] == "CROSS_HOST_HARDWARE_STACK_BUNDLE"
    )
    assert row["changed_axes"] == ["PHYSICAL_HARDWARE", "FIRMWARE_DRIVER"]
    assert row["derived_axis_category"] == "JOINT__PHYSICAL_HARDWARE__FIRMWARE_DRIVER"
    assert row["interpretation_scope"].startswith("HARDWARE_STACK_BUNDLE_ASSOCIATION")


def test_multi_axis_change_receives_joint_not_single_factor_label() -> None:
    report = _run(
        _fixture(
            contrast_spec=(
                "MULTI_AXIS_ROBUSTNESS",
                ["FIRMWARE_DRIVER", "OS_KERNEL"],
                "JOINT__FIRMWARE_DRIVER__OS_KERNEL",
            )
        )
    )
    row = next(
        item
        for item in report["contrast_classification"]
        if item["contrast_type"] == "MULTI_AXIS_ROBUSTNESS"
    )
    assert row["changed_axes"] == ["FIRMWARE_DRIVER", "OS_KERNEL"]
    assert row["derived_axis_category"] == "JOINT__FIRMWARE_DRIVER__OS_KERNEL"


def test_hardware_stack_bundle_rejects_a_third_runtime_axis_drift() -> None:
    fixture = _fixture(
        contrast_spec=(
            "CROSS_HOST_HARDWARE_STACK_BUNDLE",
            ["PHYSICAL_HARDWARE", "FIRMWARE_DRIVER"],
            "JOINT__PHYSICAL_HARDWARE__FIRMWARE_DRIVER",
        )
    )
    contrast = next(
        item
        for item in fixture["plan"]["contrasts"]
        if item["contrast_type"] == "CROSS_HOST_HARDWARE_STACK_BUNDLE"
    )
    second_id = contrast["member_execution_ids"][1]
    report = fixture["reports"][fixture["evidence"][second_id].pre_raw]
    report["os_kernel_identity_sha256"] = _sha("unplanned-os-drift")
    factors = {axis: report[module.AXIS_REPORT_FIELDS[axis]] for axis in module.AXES}
    report["runtime_equivalence_identity_sha256"] = sha256_value(
        [{"axis": axis, "identity": factors[axis]} for axis in module.AXES]
    )
    with pytest.raises(ComputeAuditError, match="observed changed axes"):
        _run(fixture)


def test_hardware_stack_bundle_rejects_firmware_only_change() -> None:
    fixture = _fixture(
        contrast_spec=(
            "CROSS_HOST_HARDWARE_STACK_BUNDLE",
            ["PHYSICAL_HARDWARE", "FIRMWARE_DRIVER"],
            "JOINT__PHYSICAL_HARDWARE__FIRMWARE_DRIVER",
        )
    )
    contrast = next(
        item
        for item in fixture["plan"]["contrasts"]
        if item["contrast_type"] == "CROSS_HOST_HARDWARE_STACK_BUNDLE"
    )
    first_id, second_id = contrast["member_execution_ids"]
    first_report = fixture["reports"][fixture["evidence"][first_id].pre_raw]
    second_report = fixture["reports"][fixture["evidence"][second_id].pre_raw]
    second_report["physical_hardware_identity_sha256"] = first_report[
        "physical_hardware_identity_sha256"
    ]
    factors = {axis: second_report[module.AXIS_REPORT_FIELDS[axis]] for axis in module.AXES}
    second_report["runtime_equivalence_identity_sha256"] = sha256_value(
        [{"axis": axis, "identity": factors[axis]} for axis in module.AXES]
    )
    for row in fixture["plan"]["contrasts"]:
        row["preregistered_changed_axes"] = ["FIRMWARE_DRIVER"]
        row["preregistered_axis_category"] = "FIRMWARE_DRIVER_ONLY"
    with pytest.raises(ComputeAuditError, match="requires distinct instances, hardware change"):
        _run(fixture)


def test_relabelled_multi_axis_change_as_single_factor_is_rejected() -> None:
    fixture = _fixture(
        contrast_spec=(
            "MULTI_AXIS_ROBUSTNESS",
            ["FIRMWARE_DRIVER", "OS_KERNEL"],
            "JOINT__FIRMWARE_DRIVER__OS_KERNEL",
        )
    )
    for row in fixture["plan"]["contrasts"]:
        row["preregistered_changed_axes"] = ["FIRMWARE_DRIVER"]
        row["preregistered_axis_category"] = "FIRMWARE_DRIVER_ONLY"
    with pytest.raises(ComputeAuditError, match="observed changed axes"):
        _run(fixture)


def test_cross_host_common_runtime_rejects_hidden_driver_change() -> None:
    fixture = _fixture(
        contrast_spec=(
            "CROSS_HOST_COMMON_RUNTIME",
            [],
            "HOST_INSTANCE_CHANGE_WITH_COMMON_RUNTIME",
        )
    )
    contrast = next(
        item
        for item in fixture["plan"]["contrasts"]
        if item["contrast_type"] == "CROSS_HOST_COMMON_RUNTIME"
    )
    second_id = contrast["member_execution_ids"][1]
    pre_raw = fixture["evidence"][second_id].pre_raw
    report = fixture["reports"][pre_raw]
    report["firmware_driver_identity_sha256"] = _sha("hidden-driver-change")
    factors = {axis: report[module.AXIS_REPORT_FIELDS[axis]] for axis in module.AXES}
    report["runtime_equivalence_identity_sha256"] = sha256_value(
        [{"axis": axis, "identity": factors[axis]} for axis in module.AXES]
    )
    with pytest.raises(ComputeAuditError, match="observed changed axes"):
        _run(fixture)


def test_observed_host_instance_relationship_must_match_preregistration() -> None:
    fixture = _fixture()
    for contrast in fixture["plan"]["contrasts"]:
        contrast["preregistered_host_instance_relationship"] = "DIFFERENT_PHYSICAL_INSTANCE"
    with pytest.raises(ComputeAuditError, match="host-instance relationship differs"):
        _run(fixture)


def test_scientific_workload_bytes_must_be_identical_within_contrast() -> None:
    fixture = _fixture()
    contrast = fixture["plan"]["contrasts"][0]
    second_id = contrast["member_execution_ids"][1]
    evidence = fixture["evidence"][second_id]
    workload = load_json_bytes(
        evidence.scientific_workload_raw,
        name="scientific workload",
        require_canonical=True,
    )
    changed_method_raw = b"different-method-configuration"
    payloads = dict(evidence.semantic_payload_raw_by_id)
    payloads["method"] = changed_method_raw
    manifest = load_json_bytes(
        evidence.semantic_payload_manifest_raw,
        name="semantic manifest",
        require_canonical=True,
    )
    method_row = next(row for row in manifest["payloads"] if row["payload_id"] == "method")
    method_row["byte_length"] = len(changed_method_raw)
    method_row["raw_sha256"] = sha256_bytes(changed_method_raw)
    changed_manifest_raw = canonical_json_bytes(manifest)
    workload["method_artifact_sha256"] = sha256_bytes(changed_method_raw)
    workload["semantic_payload_manifest_raw_sha256"] = sha256_bytes(changed_manifest_raw)
    changed_raw = canonical_json_bytes(workload)
    fixture["evidence"][second_id] = copy.copy(evidence)
    object.__setattr__(fixture["evidence"][second_id], "scientific_workload_raw", changed_raw)
    object.__setattr__(
        fixture["evidence"][second_id],
        "semantic_payload_manifest_raw",
        changed_manifest_raw,
    )
    object.__setattr__(fixture["evidence"][second_id], "semantic_payload_raw_by_id", payloads)
    execution = next(
        item for item in fixture["plan"]["executions"] if item["execution_id"] == second_id
    )
    execution["scientific_workload_raw_sha256"] = sha256_bytes(changed_raw)
    execution["semantic_payload_manifest_raw_sha256"] = sha256_bytes(changed_manifest_raw)
    placement = load_json_bytes(
        evidence.launcher_placement_raw, name="placement", require_canonical=True
    )
    placement["scientific_workload_raw_sha256"] = sha256_bytes(changed_raw)
    changed_placement = canonical_json_bytes(placement)
    object.__setattr__(fixture["evidence"][second_id], "launcher_placement_raw", changed_placement)
    execution["launcher_placement_raw_sha256"] = sha256_bytes(changed_placement)
    fixture["reports"][evidence.pre_raw]["scientific_input_manifest_sha256"] = sha256_bytes(
        changed_raw
    )
    with pytest.raises(ComputeAuditError, match="changed scientific-workload bytes"):
        _run(fixture)


def test_same_block_may_share_one_preregistered_allocation() -> None:
    report = _run(_fixture(share_within_block_allocation=True))
    first_contrast = report["contrast_classification"][0]
    first, second = first_contrast["member_execution_ids"]
    assert (
        report["replayed_executions"][first]["allocation_identity_sha256"]
        == report["replayed_executions"][second]["allocation_identity_sha256"]
    )


def test_cross_block_allocation_reuse_is_rejected_when_plan_forbids_it() -> None:
    with pytest.raises(ComputeAuditError, match="reused across unapproved blocks"):
        _run(_fixture(reuse_allocation_across_blocks=True))


def test_one_block_label_cannot_hide_cross_contrast_allocation_reuse() -> None:
    fixture = _fixture(reuse_allocation_across_blocks=True)
    order = load_json_bytes(fixture["order_raw"], name="order", require_canonical=True)
    for assignment in order["block_assignments"]:
        assignment["block_id"] = "one_block"
    changed_raw = canonical_json_bytes(order)
    fixture["order_raw"] = changed_raw
    fixture["plan"]["execution_order_receipt_sha256"] = sha256_bytes(changed_raw)
    with pytest.raises(ComputeAuditError, match="aliases multiple contrasts or cells"):
        _run(fixture)


def test_fixed_work_count_and_unit_are_frozen_in_analysis_plan() -> None:
    fixture = _fixture()
    first_contrast = fixture["plan"]["contrasts"][0]
    for execution_id in first_contrast["member_execution_ids"]:
        evidence = fixture["evidence"][execution_id]
        receipt = load_json_bytes(
            evidence.work_count_receipt_raw,
            name="work-count receipt",
            require_canonical=True,
        )
        receipt["declared_work_count"] = 1
        changed_raw = canonical_json_bytes(receipt)
        object.__setattr__(evidence, "work_count_receipt_raw", changed_raw)
        execution = next(
            row for row in fixture["plan"]["executions"] if row["execution_id"] == execution_id
        )
        execution["work_count_receipt_raw_sha256"] = sha256_bytes(changed_raw)
    with pytest.raises(ComputeAuditError, match="preregistered work count or unit"):
        _run(fixture)


@pytest.mark.parametrize(
    "field",
    ["run_id", "process_identity_sha256", "process_nonce_sha256"],
)
def test_run_process_and_nonce_identities_remain_unique(field: str) -> None:
    fixture = _fixture()
    first, second = list(fixture["evidence"])[:2]
    first_report = fixture["reports"][fixture["evidence"][first].pre_raw]
    second_report = fixture["reports"][fixture["evidence"][second].pre_raw]
    second_report[field] = first_report[field]
    with pytest.raises(ComputeAuditError, match=f"{field}.*not globally unique"):
        _run(fixture)


def test_result_manifest_must_be_bound_by_compute_workload_receipt() -> None:
    fixture = _fixture()
    execution_id = next(iter(fixture["evidence"]))
    report = fixture["reports"][fixture["evidence"][execution_id].pre_raw]
    report["result_manifest_sha256"] = _sha("forged-result-manifest")
    with pytest.raises(ComputeAuditError, match="supplied triple"):
        _run(fixture)


def test_result_difference_exceeding_preregistered_tolerance_is_reported() -> None:
    report = _run(_fixture(result_delta=5.0))
    assert report["diagnostic_all_preregistered_equivalence_checks_passed"] is False
    assert any(
        reason.startswith("RESULT_SENSITIVITY_TOLERANCE_EXCEEDED:")
        for reason in report["reason_codes"]
    )
    assert all(
        row["metric_sensitivity"][0]["verdict"] == "FIRST_MEMBER_FAVORED"
        for row in report["contrast_classification"]
    )


def test_negative_zero_equivalence_tolerance_is_rejected() -> None:
    fixture = _fixture()
    fixture["plan"]["metrics"][0]["absolute_equivalence_tolerance_hex"] = "-0x0.0p+0"
    with pytest.raises(ComputeAuditError, match="negative zero"):
        _run(fixture)


def test_contrast_family_must_cover_every_declared_unit_seed_cell() -> None:
    fixture = _fixture()
    fixture["plan"]["contrasts"][0]["contrast_family_id"] = "incomplete_family"
    with pytest.raises(ComputeAuditError, match="full seed by declared-unit crossing"):
        _run(fixture)


def test_order_ids_must_follow_strict_nonoverlapping_pre_post_times() -> None:
    fixture = _fixture()
    first_id, second_id = list(fixture["evidence"])[:2]
    first_report = fixture["reports"][fixture["evidence"][first_id].pre_raw]
    second_report = fixture["reports"][fixture["evidence"][second_id].pre_raw]
    second_report["pre_collected_at_utc"] = first_report["post_collected_at_utc"]
    second_report["post_collected_at_utc"] = "2026-01-01T00:00:04Z"
    with pytest.raises(ComputeAuditError, match="strict PRE/POST chronology"):
        _run(fixture)


def test_missing_preregistered_metric_fails_closed() -> None:
    fixture = _fixture()
    execution_id = next(iter(fixture["evidence"]))
    evidence = fixture["evidence"][execution_id]
    result = load_json_bytes(evidence.scientific_result_raw, name="result", require_canonical=True)
    result["metrics"] = []
    changed_result_raw = canonical_json_bytes(result)
    object.__setattr__(evidence, "scientific_result_raw", changed_result_raw)
    execution = next(
        item for item in fixture["plan"]["executions"] if item["execution_id"] == execution_id
    )
    execution["scientific_result_raw_sha256"] = sha256_bytes(changed_result_raw)
    manifest = load_json_bytes(
        evidence.semantic_result_manifest_raw,
        name="result manifest",
        require_canonical=True,
    )
    manifest["scientific_result_raw_sha256"] = sha256_bytes(changed_result_raw)
    changed_manifest_raw = canonical_json_bytes(manifest)
    object.__setattr__(evidence, "semantic_result_manifest_raw", changed_manifest_raw)
    execution["semantic_result_manifest_raw_sha256"] = sha256_bytes(changed_manifest_raw)
    fixture["reports"][evidence.pre_raw]["result_manifest_sha256"] = sha256_bytes(
        changed_manifest_raw
    )
    with pytest.raises(ComputeAuditError, match="exactly cover preregistered metrics"):
        _run(fixture)


def test_wall_clock_requires_at_least_thirty_fixed_interval_samples() -> None:
    fixture = _fixture(wall_clock=True)
    report = _run(fixture)
    assert "WALL_CLOCK_OS_EXCLUSIVITY_AUTHORITY_UNIMPLEMENTED" in report["reason_codes"]
    assert "WALL_CLOCK_PERFORMANCE_CONTROLS_UNCLOSED" in report["reason_codes"]
    assert report["diagnostic_wall_clock_performance_comparability_pass"] is False
    assert report["diagnostic_equal_work_performance_comparison_pass"] is False
    assert report["diagnostic_engineering_qc_pass"] is False
    assert "WALL_CLOCK_RESOURCE_POLICY_INCOMPLETE" in report["upstream_compute_reason_codes"]
    assert all(
        row["work_count_raw_binding_passed"] is True
        for row in report["replayed_executions"].values()
    )
    execution_id = next(iter(fixture["evidence"]))
    evidence = fixture["evidence"][execution_id]
    receipt = load_json_bytes(
        evidence.wall_clock_sampler_raw,
        name="wall-clock sampler",
        require_canonical=True,
    )
    receipt["sample_monotonic_ns"] = receipt["sample_monotonic_ns"][:-1]
    changed_raw = canonical_json_bytes(receipt)
    object.__setattr__(evidence, "wall_clock_sampler_raw", changed_raw)
    execution = next(
        item for item in fixture["plan"]["executions"] if item["execution_id"] == execution_id
    )
    execution["wall_clock_sampler_raw_sha256"] = sha256_bytes(changed_raw)
    with pytest.raises(ComputeAuditError, match="too few samples"):
        _run(fixture)


def test_wall_clock_bounds_must_equal_verified_compute_workload_bounds() -> None:
    fixture = _fixture(wall_clock=True)
    execution_id = next(iter(fixture["evidence"]))
    evidence = fixture["evidence"][execution_id]
    receipt = load_json_bytes(
        evidence.wall_clock_sampler_raw,
        name="wall-clock sampler",
        require_canonical=True,
    )
    receipt["sample_monotonic_ns"] = [value + 100 for value in receipt["sample_monotonic_ns"]]
    receipt["workload_start_monotonic_ns"] += 100
    receipt["workload_end_monotonic_ns"] += 100
    changed_raw = canonical_json_bytes(receipt)
    object.__setattr__(evidence, "wall_clock_sampler_raw", changed_raw)
    execution = next(
        row for row in fixture["plan"]["executions"] if row["execution_id"] == execution_id
    )
    execution["wall_clock_sampler_raw_sha256"] = sha256_bytes(changed_raw)
    with pytest.raises(ComputeAuditError, match="verified compute workload receipt"):
        _run(fixture)


def test_wall_clock_sampler_source_bytes_are_preregistered() -> None:
    fixture = _fixture(wall_clock=True)
    execution_id = next(iter(fixture["evidence"]))
    evidence = fixture["evidence"][execution_id]
    object.__setattr__(evidence, "wall_clock_sampler_source_raw", b"changed source")
    with pytest.raises(ComputeAuditError, match="source differs from preregistration"):
        _run(fixture)


def test_compute_verifier_must_accept_exact_pre_workload_post_api() -> None:
    fixture = _fixture()

    def incompatible(*, pre_raw: bytes, post_raw: bytes) -> dict[str, Any]:
        raise AssertionError((pre_raw, post_raw))

    fixture["verifier"] = incompatible
    with pytest.raises(ComputeAuditError, match="exact v0.3 triple API"):
        _run(fixture)


def test_production_api_forbids_arbitrary_environment_verifier_injection() -> None:
    fixture = _fixture()
    with pytest.raises(ComputeAuditError, match="production.*forbids"):
        module.verify_analysis(
            analysis_plan_raw=canonical_json_bytes(fixture["plan"]),
            evidence_by_execution=fixture["evidence"],
            execution_order_receipt_raw=fixture["order_raw"],
            environment_contract_raw=fixture["environment_contract_raw"],
            environment_verifier=fixture["verifier"],
            sensitivity_contract_raw=CONTRACT_RAW,
        )


def test_fewer_than_three_declared_units_is_rejected_not_called_independent() -> None:
    fixture = _fixture()
    fixture["plan"]["design"]["declared_scientific_units"].pop()
    with pytest.raises(ComputeAuditError, match="too few distinct declared scientific units"):
        _run(fixture)


def test_process_nonce_commitment_hashes_ascii_nonce_bytes() -> None:
    nonce = "00" * 32
    assert (
        module.process_nonce_commitment(nonce) == hashlib.sha256(nonce.encode("ascii")).hexdigest()
    )
    with pytest.raises(ComputeAuditError, match="256-bit lowercase hex"):
        module.process_nonce_commitment("AA" * 32)


def test_draft_example_covers_schema_required_plan_and_execution_fields() -> None:
    schema = load_json_bytes(
        (ROOT / "configs/environments/result_sensitivity_schema_v0.3.json").read_bytes(),
        name="result-sensitivity schema",
        require_canonical=False,
    )
    example = load_json_bytes(
        (ROOT / "configs/environments/result_sensitivity_plan_example_v0.3.json").read_bytes(),
        name="result-sensitivity example",
        require_canonical=False,
    )
    assert example["status"] == "DRAFT_EXAMPLE_DO_NOT_EXECUTE"
    assert not (set(schema["$defs"]["analysis_plan"]["required"]) - set(example))
    execution_required = set(schema["$defs"]["execution"]["required"])
    assert all(not (execution_required - set(row)) for row in example["executions"])
    assert len(example["design"]["declared_scientific_units"]) == 3
    assert len(example["design"]["seeds"]) == 2
    assert {row["contrast_family_id"] for row in example["contrasts"]} == {
        "family_same_host_repeat"
    }
    assert all(row["scientific_work_budget_kind"] == "FIXED_WORK" for row in example["executions"])
    assert all(row["wall_clock_telemetry_enabled"] is False for row in example["executions"])
    assert example["method_comparison_policy"] == {
        "candidate_vs_strongest_baseline_difference_in_differences_implemented": False,
        "method_pair_blocking_implemented": False,
    }
    execution_by_id = {row["execution_id"]: row for row in example["executions"]}
    declared_cells = {row["scientific_cell_id"] for row in example["design"]["unit_seed_cells"]}
    family_cells: dict[str, set[str]] = {}
    family_execution_counts: dict[str, int] = {}
    for contrast in example["contrasts"]:
        member_cells = {
            execution_by_id[execution_id]["scientific_cell_id"]
            for execution_id in contrast["member_execution_ids"]
        }
        assert len(member_cells) == 1
        family_id = contrast["contrast_family_id"]
        family_cells.setdefault(family_id, set()).update(member_cells)
        family_execution_counts[family_id] = family_execution_counts.get(family_id, 0) + 2
    assert all(cells == declared_cells for cells in family_cells.values())
    assert all(count >= 12 for count in family_execution_counts.values())


def test_default_adapter_replays_real_compute_v03_triplet_without_injection() -> None:
    helpers = _compute_v03_test_helpers()
    pre_raw, workload_raw, post_raw = helpers._raw_triplet()
    contract, contract_raw = helpers._contract()
    adapter = module._default_environment_verifier()
    report = adapter(
        pre_raw=pre_raw,
        workload_raw=workload_raw,
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=helpers._sha("workload-spec"),
        scientific_workload_raw=b"scientific-inputs",
        contract=contract,
        contract_raw=contract_raw,
    )
    sensitivity_contract = load_json_bytes(
        CONTRACT_RAW, name="sensitivity contract", require_canonical=False
    )
    assert report["schema_version"] == "COMPUTE_ENVIRONMENT_PAIR-v0.3"
    assert not (
        set(sensitivity_contract["environment_verifier_adapter"]["required_report_fields"])
        - set(report)
    )
    pre = load_json_bytes(pre_raw, name="compute PRE", require_canonical=True)
    assert (
        report["process_nonce_sha256"]
        == hashlib.sha256(pre["process_nonce"].encode("ascii")).hexdigest()
    )
    assert report["formal_admission"] is False
    helpers_pair = helpers.verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=workload_raw,
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=helpers._sha("workload-spec"),
        expected_scientific_input_manifest_sha256=helpers._sha("scientific-inputs"),
        contract=contract,
        contract_raw=contract_raw,
    )
    assert report["upstream_pair_sha256"] == helpers_pair["pair_sha256"]
    assert report["upstream_reason_codes"] == helpers_pair["reason_codes"]
    assert module.REQUIRED_UPSTREAM_COMPUTE_REASON_CODES.issubset(report["upstream_reason_codes"])


def test_default_adapter_rejects_wrong_workload_spec_with_real_verifier() -> None:
    helpers = _compute_v03_test_helpers()
    pre_raw, workload_raw, post_raw = helpers._raw_triplet()
    contract, contract_raw = helpers._contract()
    adapter = module._default_environment_verifier()
    with pytest.raises(ComputeAuditError, match="internally inconsistent"):
        adapter(
            pre_raw=pre_raw,
            workload_raw=workload_raw,
            post_raw=post_raw,
            expected_workload_spec_raw_sha256=_sha("wrong-workload-spec"),
            scientific_workload_raw=b"scientific-inputs",
            contract=contract,
            contract_raw=contract_raw,
        )


def test_default_adapter_rejects_self_consistent_wrong_scientific_input_binding() -> None:
    helpers = _compute_v03_test_helpers()
    pre_raw, workload_raw, post_raw = helpers._raw_triplet()
    contract, contract_raw = helpers._contract()
    adapter = module._default_environment_verifier()
    with pytest.raises(ComputeAuditError, match="internally inconsistent"):
        adapter(
            pre_raw=pre_raw,
            workload_raw=workload_raw,
            post_raw=post_raw,
            expected_workload_spec_raw_sha256=helpers._sha("workload-spec"),
            scientific_workload_raw=b"different-scientific-workload-bytes",
            contract=contract,
            contract_raw=contract_raw,
        )


def test_verify_analysis_none_uses_real_compute_v03_for_full_matrix() -> None:
    report = _run_with_default_environment_verifier(_fixture_with_real_compute_v03_environment())
    assert report["execution_count"] == 12
    assert report["diagnostic_design_and_environment_replay_pass"] is True
    assert report["diagnostic_result_byte_sensitivity_replay_pass"] is True
    assert report["diagnostic_scientific_input_raw_binding_replay_pass"] is True
    assert report["diagnostic_engineering_qc_pass"] is False
    assert report["formal_result_sensitivity_admission"] is False
    assert report["scientific_inference_supported"] is False
    assert module.REQUIRED_UPSTREAM_COMPUTE_REASON_CODES.issubset(
        report["upstream_compute_reason_codes"]
    )
    assert all(
        execution["work_count_raw_binding_passed"] is True
        for execution in report["replayed_executions"].values()
    )


def test_verify_analysis_none_rejects_real_compute_workload_spec_mismatch() -> None:
    fixture = _fixture_with_real_compute_v03_environment()
    fixture["plan"]["executions"][0]["compute_workload_spec_raw_sha256"] = _sha(
        "wrong-workload-spec"
    )
    with pytest.raises(ComputeAuditError, match="internally inconsistent"):
        _run_with_default_environment_verifier(fixture)
