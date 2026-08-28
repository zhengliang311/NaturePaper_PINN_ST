"""Replay result-sensitivity engineering-QC evidence (v0.3).

The verifier is intentionally diagnostic.  It validates preregistered contrast
semantics and raw byte bindings, but never grants formal scientific inference
or formal result-sensitivity admission.
"""

from __future__ import annotations

import argparse
import importlib
import math
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_bool,
        require_exact_keys,
        require_hex_float,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - direct-path CLI
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_bool,
        require_exact_keys,
        require_hex_float,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )


DEFAULT_CONTRACT = Path("configs/environments/result_sensitivity_contract_v0.3.json")
EXPECTED_CONTRACT_SHA256 = "a3738193c2ae05c3ac1ced92c17e843deb6cb38fb8c42b306f8493d102f6307e"
CONTRAST_TYPES = {
    "SAME_HOST_REPEAT",
    "SAME_HOST_SUMO_VERSION",
    "CROSS_HOST_COMMON_RUNTIME",
    "CROSS_HOST_HARDWARE_STACK_BUNDLE",
    "MULTI_AXIS_ROBUSTNESS",
}
AXES = (
    "PHYSICAL_HARDWARE",
    "FIRMWARE_DRIVER",
    "OS_KERNEL",
    "INTERPRETER_RUNTIME",
    "SUMO_TRACI_RUNTIME",
    "SCIENTIFIC_LIBRARIES",
    "NUMERICAL_POLICY",
)
AXIS_REPORT_FIELDS = {
    "PHYSICAL_HARDWARE": "physical_hardware_identity_sha256",
    "FIRMWARE_DRIVER": "firmware_driver_identity_sha256",
    "OS_KERNEL": "os_kernel_identity_sha256",
    "INTERPRETER_RUNTIME": "interpreter_runtime_identity_sha256",
    "SUMO_TRACI_RUNTIME": "sumo_traci_runtime_identity_sha256",
    "SCIENTIFIC_LIBRARIES": "scientific_libraries_identity_sha256",
    "NUMERICAL_POLICY": "numerical_policy_identity_sha256",
}
NUMERICAL_RUNTIME_AXES = AXES[1:]
WORKLOAD_KINDS = {"PINN_TRAINING", "SUMO_TRAFFIC_SIMULATION"}
SCIENTIFIC_WORK_BUDGET_KIND = "FIXED_WORK"
SEMANTIC_ROLES = {
    "BUDGET_SPECIFICATION",
    "EXTREME_EVENT_SPECIFICATION",
    "METHOD_CONFIGURATION",
    "MODEL_INITIALIZATION",
    "SEED_ASSIGNMENT",
    "SIGNAL_CONTROL_SPECIFICATION",
    "TRAFFIC_DEMAND",
    "TRAFFIC_NETWORK",
}
REQUIRED_SEMANTIC_ROLES = {
    "BUDGET_SPECIFICATION",
    "METHOD_CONFIGURATION",
    "SEED_ASSIGNMENT",
    "TRAFFIC_NETWORK",
}
WALL_CLOCK_UNCLOSED_CONTROLS = (
    "CGROUP_MEMORY_MAX_HIGH_SWAP",
    "CO_TENANCY_CLOSURE",
    "CPU_FREQUENCY_GOVERNOR",
    "CPU_SMT_STATE",
    "CPU_TURBO_STATE",
    "GPU_COMPUTE_MODE",
    "GPU_ECC_MODE",
    "GPU_MIG_MODE",
    "GPU_PCIE_LINK_STATE",
    "GPU_POWER_AND_CLOCK_LIMITS",
    "HOST_RAM_CLASS",
    "THERMAL_AND_WARMUP_TELEMETRY",
)
REQUIRED_UPSTREAM_COMPUTE_REASON_CODES = {
    "GPU_IDENTIFIER_PREIMAGE_FORMAT_ATTESTATION_UNIMPLEMENTED",
    "WALL_CLOCK_RESOURCE_POLICY_INCOMPLETE",
}

EnvironmentVerifier = Callable[..., dict[str, Any]]


@dataclass(frozen=True)
class ExecutionEvidence:
    """Raw evidence for exactly one preregistered execution."""

    pre_raw: bytes
    workload_raw: bytes
    post_raw: bytes
    scientific_workload_raw: bytes
    semantic_payload_manifest_raw: bytes
    semantic_payload_raw_by_id: Mapping[str, bytes]
    launcher_placement_raw: bytes
    work_count_receipt_raw: bytes
    work_count_trace_raw: bytes
    scientific_result_raw: bytes
    semantic_result_manifest_raw: bytes
    wall_clock_sampler_raw: bytes | None = None
    wall_clock_sampler_source_raw: bytes | None = None
    wall_clock_sampler_executable_raw: bytes | None = None


def process_nonce_commitment(value: object) -> str:
    """Commit a raw 256-bit lowercase-hex process nonce without mislabelling it."""

    if (
        type(value) is not str
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ComputeAuditError("compute process nonce must be 256-bit lowercase hex")
    return sha256_bytes(value.encode("ascii"))


def _default_environment_verifier() -> EnvironmentVerifier:
    """Load only the intended PRE/workload/POST v0.3 verifier API."""

    module_name = "scripts.remote.verify_compute_environment_v03"
    if not __package__:  # pragma: no cover - direct-path CLI after deployment
        module_name = "verify_compute_environment_v03"
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        raise ComputeAuditError(
            "compute-environment v0.3 triple verifier is unavailable; "
            "PRE/POST compatibility evidence is not authoritative"
        ) from exc
    verify_run = getattr(module, "verify_run", None)
    verify_receipt = getattr(module, "verify_receipt", None)
    verify_workload_receipt = getattr(module, "verify_workload_receipt", None)
    if not all(callable(value) for value in (verify_run, verify_receipt, verify_workload_receipt)):
        raise ComputeAuditError("compute-environment v0.3 lacks callable verify_run")

    def adapter(
        *,
        pre_raw: bytes,
        workload_raw: bytes,
        post_raw: bytes,
        expected_workload_spec_raw_sha256: str,
        scientific_workload_raw: bytes,
        contract: dict[str, Any],
        contract_raw: bytes,
    ) -> dict[str, Any]:
        if type(scientific_workload_raw) is not bytes:
            raise ComputeAuditError("scientific workload evidence must be exact bytes")
        expected_scientific_input_manifest_sha256 = sha256_bytes(scientific_workload_raw)
        pair = verify_run(
            pre_raw=pre_raw,
            workload_raw=workload_raw,
            post_raw=post_raw,
            expected_workload_spec_raw_sha256=expected_workload_spec_raw_sha256,
            expected_scientific_input_manifest_sha256=(expected_scientific_input_manifest_sha256),
            contract=contract,
            contract_raw=contract_raw,
        )
        if pair.get("pair_schema_version") != "COMPUTE_ENVIRONMENT_PAIR-v0.3":
            raise ComputeAuditError("compute-environment pair schema differs")
        if (
            pair.get("raw_replay_complete") is not True
            or pair.get("internal_consistency") is not True
        ):
            reason_codes = pair.get("internal_consistency_reason_codes", [])
            if not isinstance(reason_codes, list):
                reason_codes = []
            reason_text = ",".join(str(reason) for reason in reason_codes) or "UNSPECIFIED"
            raise ComputeAuditError(
                "compute-environment raw triple is internally inconsistent; "
                f"reason_codes={reason_text}"
            )
        if (
            pair.get("scientific_input_manifest_sha256")
            != expected_scientific_input_manifest_sha256
        ):
            raise ComputeAuditError(
                "compute-environment pair does not bind exact scientific-workload bytes"
            )
        upstream_reason_codes = pair.get("reason_codes")
        if (
            type(upstream_reason_codes) is not list
            or any(type(reason) is not str for reason in upstream_reason_codes)
            or upstream_reason_codes != sorted(set(upstream_reason_codes))
        ):
            raise ComputeAuditError(
                "compute-environment pair reason codes must be sorted unique text"
            )
        if not REQUIRED_UPSTREAM_COMPUTE_REASON_CODES.issubset(upstream_reason_codes):
            raise ComputeAuditError(
                "compute-environment pair omits mandatory global evidence blockers"
            )
        pre = verify_receipt(
            pre_raw,
            expected_phase="ENV_PRE",
            contract=contract,
            contract_raw=contract_raw,
        )
        post = verify_receipt(
            post_raw,
            expected_phase="ENV_POST",
            contract=contract,
            contract_raw=contract_raw,
        )
        workload = verify_workload_receipt(
            workload_raw,
            contract=contract,
            contract_raw=contract_raw,
        )
        allocation = pre["allocation_identity"]
        physical_hardware_evidence = pre["factor_axes"]["physical_hardware"]["evidence"]
        firmware_driver_evidence = pre["factor_axes"]["firmware_driver"]["evidence"]
        execution_resource_hardware_class = physical_hardware_evidence.get(
            "workload_exposed_resources"
        )
        execution_resource_firmware_class = firmware_driver_evidence.get(
            "workload_exposed_firmware"
        )
        if (
            type(execution_resource_hardware_class) is not dict
            or type(execution_resource_firmware_class) is not dict
        ):
            raise ComputeAuditError(
                "compute environment lacks de-instantiated execution resource classes"
            )
        derived_resource_class_sha256 = sha256_value(execution_resource_hardware_class)
        derived_firmware_class_sha256 = sha256_value(execution_resource_firmware_class)
        if (
            pair.get("workload_exposed_resource_class_identity_sha256")
            != derived_resource_class_sha256
            or pair.get("workload_exposed_firmware_class_identity_sha256")
            != derived_firmware_class_sha256
        ):
            raise ComputeAuditError(
                "compute pair resource-class hashes differ from verified raw receipts"
            )
        if (
            pair.get("workload_start_monotonic_ns") != workload["workload_start_monotonic_ns"]
            or pair.get("workload_end_monotonic_ns") != workload["workload_end_monotonic_ns"]
        ):
            raise ComputeAuditError(
                "compute pair workload bounds differ from verified workload receipt"
            )
        selected = allocation["selected_accelerator"]
        cpuset_material = {
            "linux": allocation["linux"],
            "logical_cpu_count": allocation["logical_cpu_count"],
            "platform_family": allocation["platform_family"],
            "windows_processor_groups": allocation["windows_processor_groups"],
        }
        visible_set_material = {
            "cuda_visible_devices_present": selected["cuda_visible_devices_present"],
            "cuda_visible_devices_sha256": selected["cuda_visible_devices_sha256"],
            "cuda_visible_token_count": selected["cuda_visible_token_count"],
            "cuda_visible_token_sha256": selected["cuda_visible_token_sha256"],
        }
        selected_device_material = {
            "requested_device_ordinal": selected["requested_device_ordinal"],
            "runtime_current_device_ordinal": selected["runtime_current_device_ordinal"],
            "runtime_properties": selected["runtime_properties"],
            "selected_inventory_binding": selected["selected_inventory_binding"],
        }
        process_nonce = pair["process_nonce"]
        normalized = {
            "allocation_identity_sha256": pair["allocation_identity_sha256"],
            "cpuset_identity_sha256": sha256_value(cpuset_material),
            "workload_exposed_firmware_class_identity_sha256": pair[
                "workload_exposed_firmware_class_identity_sha256"
            ],
            "workload_exposed_resource_class_identity_sha256": pair[
                "workload_exposed_resource_class_identity_sha256"
            ],
            "firmware_driver_identity_sha256": pair["firmware_driver_identity_sha256"],
            "formal_admission": pair["formal_admission"],
            "gpu_visible_set_identity_sha256": sha256_value(visible_set_material),
            "interpreter_runtime_identity_sha256": pair["interpreter_runtime_identity_sha256"],
            "numerical_policy_identity_sha256": pair["numerical_policy_identity_sha256"],
            "os_kernel_identity_sha256": pair["os_kernel_identity_sha256"],
            "physical_hardware_identity_sha256": pair["physical_hardware_identity_sha256"],
            "physical_instance_identity_sha256": pair["physical_instance_identity_sha256"],
            "post_collected_at_utc": post["collection_time_utc"],
            "post_raw_sha256": pair["post_receipt_sha256"],
            "pre_collected_at_utc": pre["collection_time_utc"],
            "pre_raw_sha256": pair["pre_receipt_sha256"],
            "process_identity_sha256": pair["process_identity_sha256"],
            "process_nonce_sha256": process_nonce_commitment(process_nonce),
            "result_manifest_sha256": workload["result_manifest_sha256"],
            "run_id": pair["run_id"],
            "runtime_equivalence_identity_sha256": pair["runtime_equivalence_identity_sha256"],
            "schema_version": pair["pair_schema_version"],
            "scientific_input_manifest_sha256": pair["scientific_input_manifest_sha256"],
            "scientific_libraries_identity_sha256": pair["scientific_libraries_identity_sha256"],
            "selected_device_identity_sha256": sha256_value(selected_device_material),
            "sumo_traci_runtime_identity_sha256": pair["sumo_traci_runtime_identity_sha256"],
            "upstream_pair_sha256": pair["pair_sha256"],
            "upstream_reason_codes": list(upstream_reason_codes),
            "workload_receipt_sha256": pair["workload_receipt_sha256"],
            "workload_end_monotonic_ns": pair["workload_end_monotonic_ns"],
            "workload_spec_raw_sha256": pair["workload_spec_sha256"],
            "workload_start_monotonic_ns": pair["workload_start_monotonic_ns"],
            "wall_clock_performance_controls_closed": False,
            "wall_clock_unclosed_performance_controls": list(WALL_CLOCK_UNCLOSED_CONTROLS),
        }
        return normalized

    return adapter


def _utc(value: object, *, name: str) -> datetime:
    if type(value) is not str or not value.endswith("Z"):
        raise ComputeAuditError(f"{name} must be canonical whole-second UTC ending in Z")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ComputeAuditError(f"{name} is not ISO-8601 UTC") from exc
    if parsed.tzinfo != UTC or parsed.microsecond:
        raise ComputeAuditError(f"{name} must be canonical whole-second UTC")
    if parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise ComputeAuditError(f"{name} is not canonical UTC")
    return parsed


def _git_oid(value: object, *, name: str) -> str:
    if (
        type(value) is not str
        or len(value) not in {40, 64}
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ComputeAuditError(f"{name} must be a lowercase SHA-1 or SHA-256 Git OID")
    return value


def _reject_json_floats(value: object, *, path: str) -> None:
    if type(value) is float:
        raise ComputeAuditError(f"{path} contains a JSON float")
    if type(value) is dict:
        for key, item in value.items():
            _reject_json_floats(item, path=f"{path}.{key}")
    elif type(value) is list:
        for index, item in enumerate(value):
            _reject_json_floats(item, path=f"{path}[{index}]")


def _validate_contract(contract: dict[str, Any], contract_raw: bytes) -> None:
    if sha256_bytes(contract_raw) != EXPECTED_CONTRACT_SHA256:
        raise ComputeAuditError("result-sensitivity v0.3 contract differs from authority hash")
    require_exact_keys(
        contract,
        {
            "admission_policy",
            "axis_policy",
            "contrast_family_policy",
            "contrast_types",
            "contract_id",
            "environment_verifier_adapter",
            "execution_identity_policy",
            "execution_order_policy",
            "formal_blockers",
            "method_comparison_policy",
            "minimums",
            "payload_policy",
            "result_policy",
            "resource_attribution_policy",
            "schema_version",
            "seed_scientific_unit_policy",
            "test_injection_policy",
            "upstream_compute_policy",
            "wall_clock_policy",
            "work_count_policy",
        },
        name="result-sensitivity contract",
    )
    if contract["schema_version"] != "RESULT_SENSITIVITY_CONTRACT-v0.3":
        raise ComputeAuditError("unsupported result-sensitivity contract")
    if contract["contract_id"] != "urban-traffic-result-sensitivity-engineering-qc-v0.3":
        raise ComputeAuditError("result-sensitivity contract id differs")
    admission = require_exact_keys(
        contract["admission_policy"],
        {
            "diagnostic_engineering_qc_can_pass",
            "diagnostic_design_environment_result_byte_replay_can_pass",
            "formal_engineering_qc_implemented",
            "formal_result_sensitivity_admission_implemented",
            "scientific_independence_established",
            "scientific_inference_supported",
        },
        name="admission policy",
    )
    if admission != {
        "diagnostic_design_environment_result_byte_replay_can_pass": True,
        "diagnostic_engineering_qc_can_pass": False,
        "formal_engineering_qc_implemented": False,
        "formal_result_sensitivity_admission_implemented": False,
        "scientific_independence_established": False,
        "scientific_inference_supported": False,
    }:
        raise ComputeAuditError("v0.3 admission policy must remain fail closed")
    if set(contract["contrast_types"]) != CONTRAST_TYPES:
        raise ComputeAuditError("contrast-type authority differs")
    if contract["contrast_family_policy"] != {
        "each_family_covers_full_seed_by_declared_unit_crossing": True,
        "environment_executions_per_family_minimum": 12,
        "method_pair_family_crossing_implemented": False,
    }:
        raise ComputeAuditError("contrast-family authority differs")
    if contract["axis_policy"]["axes"] != list(AXES):
        raise ComputeAuditError("contrast-axis authority differs")
    adapter = contract["environment_verifier_adapter"]
    require_exact_keys(
        adapter,
        {
            "authoritative_input_sequence",
            "callable",
            "compatibility_pre_post_only_is_authoritative",
            "keyword_arguments",
            "module",
            "report_schema_version",
            "required_report_fields",
        },
        name="compute-environment adapter contract",
    )
    if adapter["authoritative_input_sequence"] != [
        "SCIENTIFIC_WORKLOAD_RAW",
        "ENV_PRE_RAW",
        "WORKLOAD_RECEIPT_RAW",
        "ENV_POST_RAW",
    ]:
        raise ComputeAuditError("compute-environment adapter must replay PRE/workload/POST")
    if (
        adapter["callable"] != "verify_run"
        or adapter["compatibility_pre_post_only_is_authoritative"] is not False
    ):
        raise ComputeAuditError("PRE/POST-only compatibility cannot be authoritative")
    if adapter["keyword_arguments"] != [
        "pre_raw",
        "workload_raw",
        "post_raw",
        "expected_workload_spec_raw_sha256",
        "scientific_workload_raw",
        "contract",
        "contract_raw",
    ]:
        raise ComputeAuditError("compute-environment adapter keyword API differs")
    if adapter["report_schema_version"] != "COMPUTE_ENVIRONMENT_PAIR-v0.3":
        raise ComputeAuditError("compute-environment report schema differs")
    if contract["method_comparison_policy"] != {
        "candidate_vs_strongest_baseline_difference_in_differences_implemented": False,
        "method_pair_blocking_implemented": False,
    }:
        raise ComputeAuditError("v0.3 method-comparison policy must remain unimplemented")
    if contract["test_injection_policy"] != {
        "injected_environment_verifier_allowed_only_with_explicit_test_flag": True,
        "injected_environment_verifier_forces_all_diagnostics_false": True,
        "production_environment_verifier_injection_forbidden": True,
    }:
        raise ComputeAuditError("test-injection authority differs")
    if contract["upstream_compute_policy"] != {
        "exact_sorted_pair_reason_codes_required": True,
        "mandatory_global_reason_codes": sorted(REQUIRED_UPSTREAM_COMPUTE_REASON_CODES),
        "nonformal_evidence_reasons_block_equivalence_interpretation": True,
        "per_execution_pair_hash_and_reason_codes_reported": True,
        "top_level_sorted_reason_code_union_reported": True,
    }:
        raise ComputeAuditError("upstream compute-reason propagation authority differs")
    if contract["wall_clock_policy"]["performance_controls_unclosed"] != list(
        WALL_CLOCK_UNCLOSED_CONTROLS
    ):
        raise ComputeAuditError("wall-clock performance-control blocker set differs")
    minimums = contract["minimums"]
    if minimums != {
        "distinct_declared_scientific_units": 3,
        "seeds_per_declared_scientific_unit": 2,
        "wall_clock_samples": 30,
    }:
        raise ComputeAuditError("result-sensitivity minimums differ")
    if contract["work_count_policy"]["supported_formal_replay_adapters"] != []:
        raise ComputeAuditError("v0.3 cannot claim a formal work-count replay adapter")
    if set(contract["work_count_policy"]["workload_kinds"]) != WORKLOAD_KINDS:
        raise ComputeAuditError("workload-kind authority differs")


def _validate_design(
    value: object, *, contract: Mapping[str, Any]
) -> tuple[dict[str, dict[str, Any]], set[str], set[str]]:
    design = require_exact_keys(
        value,
        {
            "declared_scientific_units",
            "full_seed_by_declared_unit_crossing_required",
            "scientific_independence_claimed",
            "seeds",
            "seeds_counted_as_scientific_replicates",
            "unit_seed_cells",
        },
        name="seed by declared-scientific-unit design",
    )
    if design["full_seed_by_declared_unit_crossing_required"] is not True:
        raise ComputeAuditError("full seed by declared-unit crossing must be required")
    if design["scientific_independence_claimed"] is not False:
        raise ComputeAuditError("declared units do not establish scientific independence")
    if design["seeds_counted_as_scientific_replicates"] is not False:
        raise ComputeAuditError("seeds cannot be counted as scientific replicates")
    units_raw = design["declared_scientific_units"]
    if type(units_raw) is not list:
        raise ComputeAuditError("declared scientific units must be a list")
    unit_ids: list[str] = []
    for index, raw in enumerate(units_raw):
        unit = require_exact_keys(
            raw,
            {"declared_scientific_unit_id", "sampling_hierarchy_status"},
            name=f"declared scientific unit {index}",
        )
        unit_id = require_identifier(
            unit["declared_scientific_unit_id"], name="declared scientific unit id"
        )
        if unit["sampling_hierarchy_status"] != "DECLARED_NOT_PROVEN_INDEPENDENT":
            raise ComputeAuditError("scientific-unit sampling hierarchy must remain unclosed")
        unit_ids.append(unit_id)
    if unit_ids != sorted(set(unit_ids)):
        raise ComputeAuditError("declared scientific-unit ids must be sorted and unique")
    if len(unit_ids) < contract["minimums"]["distinct_declared_scientific_units"]:
        raise ComputeAuditError("too few distinct declared scientific units")
    seeds_raw = design["seeds"]
    if type(seeds_raw) is not list:
        raise ComputeAuditError("seeds must be a list")
    seed_ids = [require_identifier(seed, name="seed id") for seed in seeds_raw]
    if seed_ids != sorted(set(seed_ids)):
        raise ComputeAuditError("seed ids must be sorted and unique")
    if len(seed_ids) < contract["minimums"]["seeds_per_declared_scientific_unit"]:
        raise ComputeAuditError("too few seeds per declared scientific unit")
    cells_raw = design["unit_seed_cells"]
    if type(cells_raw) is not list:
        raise ComputeAuditError("unit-seed cells must be a list")
    cells: dict[str, dict[str, Any]] = {}
    cell_pairs: set[tuple[str, str]] = set()
    ordered_cells: list[str] = []
    for index, raw in enumerate(cells_raw):
        cell = require_exact_keys(
            raw,
            {
                "declared_scientific_unit_id",
                "scientific_cell_id",
                "seed_assignment_sha256",
                "seed_id",
            },
            name=f"unit-seed cell {index}",
        )
        cell_id = require_identifier(cell["scientific_cell_id"], name="scientific cell id")
        unit_id = require_identifier(
            cell["declared_scientific_unit_id"], name="cell declared-unit id"
        )
        seed_id = require_identifier(cell["seed_id"], name="cell seed id")
        require_sha256(cell["seed_assignment_sha256"], name="seed-assignment hash")
        if unit_id not in unit_ids or seed_id not in seed_ids:
            raise ComputeAuditError("unit-seed cell names an undeclared unit or seed")
        pair = (unit_id, seed_id)
        if cell_id in cells or pair in cell_pairs:
            raise ComputeAuditError("duplicate unit-seed cell")
        cells[cell_id] = dict(cell)
        cell_pairs.add(pair)
        ordered_cells.append(cell_id)
    expected_pairs = {(unit, seed) for unit in unit_ids for seed in seed_ids}
    if cell_pairs != expected_pairs:
        raise ComputeAuditError("unit-seed cells do not form the full preregistered crossing")
    if ordered_cells != sorted(ordered_cells):
        raise ComputeAuditError("unit-seed cells must be sorted by scientific cell id")
    return cells, set(unit_ids), set(seed_ids)


def _validate_metrics(value: object) -> dict[str, dict[str, Any]]:
    if type(value) is not list or not value:
        raise ComputeAuditError("analysis plan must preregister at least one metric")
    metrics: dict[str, dict[str, Any]] = {}
    ordered_ids: list[str] = []
    for index, raw in enumerate(value):
        metric = require_exact_keys(
            raw,
            {
                "absolute_equivalence_tolerance_hex",
                "direction",
                "estimand",
                "metric_id",
                "missing_value_policy",
                "relative_equivalence_tolerance_hex",
                "transformation",
            },
            name=f"metric {index}",
        )
        metric_id = require_identifier(metric["metric_id"], name="metric id")
        require_identifier(metric["estimand"], name="metric estimand")
        if metric["transformation"] != "IDENTITY":
            raise ComputeAuditError("v0.3 implements only identity metric transformation")
        if metric["direction"] not in {"HIGHER_IS_BETTER", "LOWER_IS_BETTER"}:
            raise ComputeAuditError("metric direction is unsupported")
        if metric["missing_value_policy"] != "FAIL_CLOSED":
            raise ComputeAuditError("metric missing values must fail closed")
        if any(
            type(metric[field]) is str and metric[field].startswith("-")
            for field in (
                "absolute_equivalence_tolerance_hex",
                "relative_equivalence_tolerance_hex",
            )
        ):
            raise ComputeAuditError(
                "equivalence tolerances cannot be negative, including negative zero"
            )
        require_hex_float(
            metric["absolute_equivalence_tolerance_hex"],
            name="absolute equivalence tolerance",
            non_negative=True,
        )
        require_hex_float(
            metric["relative_equivalence_tolerance_hex"],
            name="relative equivalence tolerance",
            non_negative=True,
        )
        if metric_id in metrics:
            raise ComputeAuditError("duplicate metric id")
        metrics[metric_id] = dict(metric)
        ordered_ids.append(metric_id)
    if ordered_ids != sorted(ordered_ids):
        raise ComputeAuditError("metrics must be sorted by metric id")
    return metrics


def _validate_plan(
    plan: dict[str, Any], *, plan_raw: bytes, contract: Mapping[str, Any], env_contract_raw: bytes
) -> dict[str, Any]:
    require_exact_keys(
        plan,
        {
            "analysis_id",
            "allocation_reuse_policy",
            "contrasts",
            "design",
            "environment_contract_sha256",
            "execution_order_receipt_sha256",
            "executions",
            "method_comparison_policy",
            "metrics",
            "preregistration_report_sha256",
            "schema_version",
            "source_commit",
            "status",
        },
        name="result-sensitivity analysis plan",
    )
    _reject_json_floats(plan, path="analysis_plan")
    if plan_raw != canonical_json_bytes(plan):
        raise ComputeAuditError("analysis plan is not canonical JSON")
    if plan["schema_version"] != "RESULT_SENSITIVITY_ANALYSIS_PLAN-v0.3":
        raise ComputeAuditError("unsupported analysis-plan schema")
    if plan["status"] != "FROZEN_FOR_EXECUTION":
        raise ComputeAuditError("only a frozen analysis plan can be replayed")
    analysis_id = require_identifier(plan["analysis_id"], name="analysis id")
    method_comparison_policy = require_exact_keys(
        plan["method_comparison_policy"],
        {
            "candidate_vs_strongest_baseline_difference_in_differences_implemented",
            "method_pair_blocking_implemented",
        },
        name="method-comparison policy",
    )
    if method_comparison_policy != {
        "candidate_vs_strongest_baseline_difference_in_differences_implemented": False,
        "method_pair_blocking_implemented": False,
    }:
        raise ComputeAuditError(
            "v0.3 cannot claim candidate-baseline difference-in-differences closure"
        )
    allocation_reuse_policy = require_exact_keys(
        plan["allocation_reuse_policy"],
        {"cross_block_reuse", "within_block_shared_allocation"},
        name="allocation-reuse policy",
    )
    if allocation_reuse_policy["within_block_shared_allocation"] != "ALLOWED_PREFERRED":
        raise ComputeAuditError("within-block allocation-sharing policy differs")
    if allocation_reuse_policy["cross_block_reuse"] not in {
        "FORBIDDEN",
        "ALLOWED_WHEN_EXPLICITLY_GROUPED",
    }:
        raise ComputeAuditError("cross-block allocation-reuse policy is unknown")
    if allocation_reuse_policy["cross_block_reuse"] != "FORBIDDEN":
        raise ComputeAuditError(
            "v0.3 has no explicit cross-block allocation-group schema; policy must be FORBIDDEN"
        )
    _git_oid(plan["source_commit"], name="source commit")
    require_sha256(plan["preregistration_report_sha256"], name="preregistration report hash")
    require_sha256(plan["execution_order_receipt_sha256"], name="execution-order hash")
    require_sha256(plan["environment_contract_sha256"], name="environment contract hash")
    if plan["environment_contract_sha256"] != sha256_bytes(env_contract_raw):
        raise ComputeAuditError("analysis plan binds another compute-environment contract")
    cells, unit_ids, seed_ids = _validate_design(plan["design"], contract=contract)
    metrics = _validate_metrics(plan["metrics"])

    executions_raw = plan["executions"]
    if type(executions_raw) is not list or not executions_raw:
        raise ComputeAuditError("analysis plan must contain executions")
    executions: dict[str, dict[str, Any]] = {}
    ordered_execution_ids: list[str] = []
    for index, raw in enumerate(executions_raw):
        execution = require_exact_keys(
            raw,
            {
                "compute_workload_spec_raw_sha256",
                "contrast_id",
                "environment_id",
                "execution_id",
                "expected_cpuset_identity_sha256",
                "expected_gpu_visible_set_identity_sha256",
                "expected_post_raw_sha256",
                "expected_pre_raw_sha256",
                "expected_selected_device_identity_sha256",
                "expected_work_count",
                "expected_work_count_unit",
                "expected_workload_receipt_sha256",
                "launcher_placement_raw_sha256",
                "scientific_cell_id",
                "scientific_result_raw_sha256",
                "scientific_work_budget_kind",
                "scientific_workload_raw_sha256",
                "semantic_result_manifest_raw_sha256",
                "semantic_payload_manifest_raw_sha256",
                "wall_clock_max_gap_ns",
                "wall_clock_max_interval_deviation_ppm",
                "wall_clock_sampler_executable_raw_sha256",
                "wall_clock_sampler_raw_sha256",
                "wall_clock_sampler_source_raw_sha256",
                "wall_clock_sampling_interval_ns",
                "wall_clock_telemetry_enabled",
                "work_count_receipt_raw_sha256",
                "work_count_trace_raw_sha256",
                "workload_kind",
            },
            name=f"execution {index}",
        )
        execution_id = require_identifier(execution["execution_id"], name="execution id")
        require_identifier(execution["environment_id"], name="environment id")
        require_identifier(execution["contrast_id"], name="execution contrast id")
        cell_id = require_identifier(execution["scientific_cell_id"], name="scientific cell id")
        if cell_id not in cells:
            raise ComputeAuditError("execution names an undeclared scientific cell")
        if execution["workload_kind"] not in WORKLOAD_KINDS:
            raise ComputeAuditError("execution workload kind is unsupported")
        if execution["scientific_work_budget_kind"] != SCIENTIFIC_WORK_BUDGET_KIND:
            raise ComputeAuditError("scientific work budget must be fixed work in v0.3")
        require_bool(
            execution["wall_clock_telemetry_enabled"],
            name="wall-clock telemetry enabled",
        )
        sha_fields = {
            "compute_workload_spec_raw_sha256",
            "expected_cpuset_identity_sha256",
            "expected_gpu_visible_set_identity_sha256",
            "expected_post_raw_sha256",
            "expected_pre_raw_sha256",
            "expected_selected_device_identity_sha256",
            "expected_workload_receipt_sha256",
            "launcher_placement_raw_sha256",
            "scientific_workload_raw_sha256",
            "scientific_result_raw_sha256",
            "semantic_result_manifest_raw_sha256",
            "semantic_payload_manifest_raw_sha256",
            "work_count_receipt_raw_sha256",
            "work_count_trace_raw_sha256",
        }
        for field in sha_fields:
            require_sha256(execution[field], name=f"execution {field}")
        require_int(
            execution["expected_work_count"],
            name="expected fixed work count",
            minimum=1,
        )
        require_identifier(
            execution["expected_work_count_unit"],
            name="expected fixed work-count unit",
        )
        wall_hash = execution["wall_clock_sampler_raw_sha256"]
        if execution["wall_clock_telemetry_enabled"]:
            require_sha256(wall_hash, name="wall-clock sampler hash")
            require_sha256(
                execution["wall_clock_sampler_source_raw_sha256"],
                name="wall-clock sampler source hash",
            )
            require_sha256(
                execution["wall_clock_sampler_executable_raw_sha256"],
                name="wall-clock sampler executable hash",
            )
            interval = require_int(
                execution["wall_clock_sampling_interval_ns"],
                name="wall-clock sampling interval",
                minimum=1,
            )
            maximum_gap = require_int(
                execution["wall_clock_max_gap_ns"],
                name="wall-clock maximum gap",
                minimum=interval,
            )
            deviation_ppm = require_int(
                execution["wall_clock_max_interval_deviation_ppm"],
                name="wall-clock interval deviation ppm",
                minimum=0,
            )
            if deviation_ppm > 1_000_000:
                raise ComputeAuditError("wall-clock interval deviation exceeds 100 percent")
            ceiling = interval + (interval * deviation_ppm + 999_999) // 1_000_000
            if maximum_gap != ceiling:
                raise ComputeAuditError(
                    "wall-clock maximum gap must equal interval plus preregistered deviation"
                )
        else:
            if wall_hash is not None:
                raise ComputeAuditError(
                    "execution without wall-clock telemetry cannot bind a sampler"
                )
            if any(
                execution[field] is not None
                for field in (
                    "wall_clock_sampler_source_raw_sha256",
                    "wall_clock_sampler_executable_raw_sha256",
                    "wall_clock_sampling_interval_ns",
                    "wall_clock_max_gap_ns",
                    "wall_clock_max_interval_deviation_ppm",
                )
            ):
                raise ComputeAuditError(
                    "execution without wall-clock telemetry has telemetry-only plan fields"
                )
        if execution_id in executions:
            raise ComputeAuditError("duplicate execution id")
        executions[execution_id] = dict(execution)
        ordered_execution_ids.append(execution_id)
    if ordered_execution_ids != sorted(ordered_execution_ids):
        raise ComputeAuditError("executions must be sorted by execution id")

    contrasts_raw = plan["contrasts"]
    if type(contrasts_raw) is not list or not contrasts_raw:
        raise ComputeAuditError("analysis plan must contain contrasts")
    contrasts: dict[str, dict[str, Any]] = {}
    ordered_contrast_ids: list[str] = []
    assigned_executions: set[str] = set()
    family_cells: dict[str, set[str]] = {}
    family_signatures: dict[str, tuple[object, ...]] = {}
    for index, raw in enumerate(contrasts_raw):
        contrast = require_exact_keys(
            raw,
            {
                "contrast_family_id",
                "contrast_id",
                "contrast_type",
                "member_execution_ids",
                "preregistered_axis_category",
                "preregistered_changed_axes",
                "preregistered_host_instance_relationship",
            },
            name=f"contrast {index}",
        )
        contrast_id = require_identifier(contrast["contrast_id"], name="contrast id")
        family_id = require_identifier(contrast["contrast_family_id"], name="contrast family id")
        if contrast["contrast_type"] not in CONTRAST_TYPES:
            raise ComputeAuditError("unknown contrast type")
        members = contrast["member_execution_ids"]
        if type(members) is not list or len(members) != 2:
            raise ComputeAuditError("each contrast must contain exactly two executions")
        member_ids = [require_identifier(item, name="contrast member id") for item in members]
        if member_ids != sorted(set(member_ids)):
            raise ComputeAuditError("contrast member ids must be sorted and unique")
        if any(member not in executions for member in member_ids):
            raise ComputeAuditError("contrast names an unknown execution")
        if any(member in assigned_executions for member in member_ids):
            raise ComputeAuditError("one execution cannot be assigned to multiple contrasts")
        if any(executions[member]["contrast_id"] != contrast_id for member in member_ids):
            raise ComputeAuditError("execution and contrast ids disagree")
        member_cells = {executions[member]["scientific_cell_id"] for member in member_ids}
        if len(member_cells) != 1:
            raise ComputeAuditError("contrast members must share one unit-seed cell")
        cell_id_for_contrast = next(iter(member_cells))
        if cell_id_for_contrast in family_cells.setdefault(family_id, set()):
            raise ComputeAuditError("contrast family repeats a unit-seed cell")
        family_cells[family_id].add(cell_id_for_contrast)
        axes = contrast["preregistered_changed_axes"]
        if type(axes) is not list or axes != sorted(set(axes), key=AXES.index):
            raise ComputeAuditError("preregistered changed axes must be canonical and unique")
        if any(axis not in AXES for axis in axes):
            raise ComputeAuditError("preregistered contrast contains an unknown axis")
        if type(contrast["preregistered_axis_category"]) is not str:
            raise ComputeAuditError("preregistered axis category must be text")
        if contrast["preregistered_host_instance_relationship"] not in {
            "SAME_PHYSICAL_INSTANCE",
            "DIFFERENT_PHYSICAL_INSTANCE",
        }:
            raise ComputeAuditError("preregistered host-instance relationship is unknown")
        family_signature = (
            contrast["contrast_type"],
            tuple(axes),
            contrast["preregistered_axis_category"],
            contrast["preregistered_host_instance_relationship"],
        )
        if family_id in family_signatures and family_signatures[family_id] != family_signature:
            raise ComputeAuditError("contrast family changed its preregistered semantics")
        family_signatures[family_id] = family_signature
        contrasts[contrast_id] = dict(contrast)
        assigned_executions.update(member_ids)
        ordered_contrast_ids.append(contrast_id)
    if ordered_contrast_ids != sorted(set(ordered_contrast_ids)):
        raise ComputeAuditError("contrast ids must be sorted and unique")
    if assigned_executions != set(executions):
        raise ComputeAuditError("contrasts must exactly partition all executions")
    if not family_cells or any(covered != set(cells) for covered in family_cells.values()):
        raise ComputeAuditError(
            "every contrast family must cover the full seed by declared-unit crossing"
        )
    minimum_family_executions = contract["contrast_family_policy"][
        "environment_executions_per_family_minimum"
    ]
    if any(2 * len(covered) < minimum_family_executions for covered in family_cells.values()):
        raise ComputeAuditError("contrast family has fewer than twelve environment executions")
    return {
        "analysis_id": analysis_id,
        "allocation_reuse_policy": dict(allocation_reuse_policy),
        "cells": cells,
        "contrasts": contrasts,
        "contrast_family_ids": set(family_cells),
        "distinct_unit_ids": unit_ids,
        "executions": executions,
        "metrics": metrics,
        "method_comparison_policy": dict(method_comparison_policy),
        "plan_sha256": sha256_bytes(plan_raw),
        "seed_ids": seed_ids,
    }


def _validate_semantic_manifest(
    raw: bytes,
    payloads: Mapping[str, bytes],
    *,
    execution: Mapping[str, Any],
    cell: Mapping[str, Any],
) -> dict[str, Any]:
    manifest = load_json_bytes(raw, name="semantic payload manifest", require_canonical=True)
    require_exact_keys(
        manifest,
        {
            "declared_scientific_unit_id",
            "payloads",
            "schema_version",
            "scientific_cell_id",
            "seed_assignment_sha256",
            "seed_id",
        },
        name="semantic payload manifest",
    )
    if manifest["schema_version"] != "SCIENTIFIC_SEMANTIC_PAYLOAD_MANIFEST-v0.3":
        raise ComputeAuditError("semantic payload manifest schema differs")
    mirrored = {
        "scientific_cell_id": execution["scientific_cell_id"],
        "declared_scientific_unit_id": cell["declared_scientific_unit_id"],
        "seed_id": cell["seed_id"],
        "seed_assignment_sha256": cell["seed_assignment_sha256"],
    }
    if any(manifest[field] != expected for field, expected in mirrored.items()):
        raise ComputeAuditError("semantic payload manifest binds another scientific cell")
    entries_raw = manifest["payloads"]
    if type(entries_raw) is not list or not entries_raw:
        raise ComputeAuditError("semantic payload manifest must contain raw payloads")
    entries: dict[str, dict[str, Any]] = {}
    ordered_ids: list[str] = []
    roles: set[str] = set()
    role_rows: dict[str, list[dict[str, Any]]] = {}
    for index, value in enumerate(entries_raw):
        entry = require_exact_keys(
            value,
            {"byte_length", "payload_id", "raw_sha256", "semantic_role"},
            name=f"semantic payload {index}",
        )
        payload_id = require_identifier(entry["payload_id"], name="payload id")
        require_sha256(entry["raw_sha256"], name="semantic payload hash")
        require_int(entry["byte_length"], name="semantic payload byte length", minimum=1)
        if entry["semantic_role"] not in SEMANTIC_ROLES:
            raise ComputeAuditError("semantic payload role is unsupported")
        if payload_id in entries:
            raise ComputeAuditError("duplicate semantic payload id")
        entries[payload_id] = dict(entry)
        roles.add(entry["semantic_role"])
        role_rows.setdefault(entry["semantic_role"], []).append(dict(entry))
        ordered_ids.append(payload_id)
    if ordered_ids != sorted(ordered_ids):
        raise ComputeAuditError("semantic payloads must be sorted by payload id")
    if not REQUIRED_SEMANTIC_ROLES.issubset(roles):
        raise ComputeAuditError("semantic payload manifest omits a required scientific role")
    if any(len(role_rows[role]) != 1 for role in REQUIRED_SEMANTIC_ROLES):
        raise ComputeAuditError("each required semantic payload role must occur exactly once")
    if role_rows["SEED_ASSIGNMENT"][0]["raw_sha256"] != cell["seed_assignment_sha256"]:
        raise ComputeAuditError("seed-assignment payload bytes differ from the declared cell")
    if set(payloads) != set(entries):
        raise ComputeAuditError("raw semantic payload set differs from its manifest")
    for payload_id, entry in entries.items():
        payload_raw = payloads[payload_id]
        if type(payload_raw) is not bytes:
            raise ComputeAuditError("semantic payload evidence must be exact bytes")
        if len(payload_raw) != entry["byte_length"]:
            raise ComputeAuditError("semantic payload byte length differs from manifest")
        if sha256_bytes(payload_raw) != entry["raw_sha256"]:
            raise ComputeAuditError("semantic payload raw hash differs from manifest")
    return manifest


def _validate_scientific_workload(
    raw: bytes,
    *,
    execution: Mapping[str, Any],
    cell: Mapping[str, Any],
    manifest_raw: bytes,
) -> dict[str, Any]:
    workload = load_json_bytes(raw, name="scientific workload", require_canonical=True)
    require_exact_keys(
        workload,
        {
            "budget_artifact_sha256",
            "scientific_work_budget_kind",
            "declared_scientific_unit_id",
            "method_artifact_sha256",
            "schema_version",
            "scientific_cell_id",
            "seed_assignment_sha256",
            "seed_id",
            "semantic_payload_manifest_raw_sha256",
            "work_count_unit",
            "workload_kind",
        },
        name="scientific workload",
    )
    if workload["schema_version"] != "SCIENTIFIC_WORKLOAD-v0.3":
        raise ComputeAuditError("scientific workload schema differs")
    mirrored = {
        "scientific_cell_id": execution["scientific_cell_id"],
        "declared_scientific_unit_id": cell["declared_scientific_unit_id"],
        "seed_id": cell["seed_id"],
        "seed_assignment_sha256": cell["seed_assignment_sha256"],
        "workload_kind": execution["workload_kind"],
        "scientific_work_budget_kind": execution["scientific_work_budget_kind"],
        "semantic_payload_manifest_raw_sha256": sha256_bytes(manifest_raw),
    }
    if any(workload[field] != expected for field, expected in mirrored.items()):
        raise ComputeAuditError("scientific workload binding differs from its plan or payloads")
    require_sha256(workload["method_artifact_sha256"], name="method artifact hash")
    require_sha256(workload["budget_artifact_sha256"], name="budget artifact hash")
    manifest = load_json_bytes(
        manifest_raw, name="scientific workload payload manifest", require_canonical=True
    )
    role_hashes = {row["semantic_role"]: row["raw_sha256"] for row in manifest["payloads"]}
    if workload["method_artifact_sha256"] != role_hashes["METHOD_CONFIGURATION"]:
        raise ComputeAuditError("method payload bytes differ from scientific workload")
    if workload["budget_artifact_sha256"] != role_hashes["BUDGET_SPECIFICATION"]:
        raise ComputeAuditError("budget payload bytes differ from scientific workload")
    require_identifier(workload["work_count_unit"], name="work-count unit")
    return workload


def _validate_scientific_result(
    result_raw: bytes,
    manifest_raw: bytes,
    *,
    analysis_id: str,
    execution: Mapping[str, Any],
    metrics: Mapping[str, Mapping[str, Any]],
    environment: Mapping[str, Any],
) -> dict[str, float]:
    result = load_json_bytes(result_raw, name="scientific result", require_canonical=True)
    require_exact_keys(
        result,
        {
            "analysis_id",
            "execution_id",
            "metrics",
            "schema_version",
            "scientific_cell_id",
        },
        name="scientific result",
    )
    if result["schema_version"] != "SCIENTIFIC_RESULT_ARTIFACT-v0.3":
        raise ComputeAuditError("scientific-result schema differs")
    if (
        result["analysis_id"] != analysis_id
        or result["execution_id"] != execution["execution_id"]
        or result["scientific_cell_id"] != execution["scientific_cell_id"]
    ):
        raise ComputeAuditError("scientific result binds another execution")
    rows = result["metrics"]
    if type(rows) is not list:
        raise ComputeAuditError("scientific-result metrics must be a list")
    values: dict[str, float] = {}
    ordered_ids: list[str] = []
    for index, raw in enumerate(rows):
        row = require_exact_keys(
            raw,
            {"metric_id", "value_hex"},
            name=f"scientific-result metric {index}",
        )
        metric_id = require_identifier(row["metric_id"], name="result metric id")
        if metric_id not in metrics or metric_id in values:
            raise ComputeAuditError("scientific result has an unknown or duplicate metric")
        value = require_hex_float(row["value_hex"], name=f"result value {metric_id}")
        if not math.isfinite(value):  # defensive; require_hex_float already enforces this
            raise ComputeAuditError("scientific result metric is non-finite")
        values[metric_id] = value
        ordered_ids.append(metric_id)
    if ordered_ids != sorted(ordered_ids) or set(values) != set(metrics):
        raise ComputeAuditError("scientific result does not exactly cover preregistered metrics")

    manifest = load_json_bytes(
        manifest_raw, name="semantic result manifest", require_canonical=True
    )
    require_exact_keys(
        manifest,
        {
            "analysis_id",
            "execution_id",
            "metric_ids",
            "schema_version",
            "scientific_cell_id",
            "scientific_result_raw_sha256",
        },
        name="semantic result manifest",
    )
    if manifest["schema_version"] != "SCIENTIFIC_RESULT_MANIFEST-v0.3":
        raise ComputeAuditError("semantic-result manifest schema differs")
    expected = {
        "analysis_id": analysis_id,
        "execution_id": execution["execution_id"],
        "scientific_cell_id": execution["scientific_cell_id"],
        "scientific_result_raw_sha256": sha256_bytes(result_raw),
        "metric_ids": sorted(metrics),
    }
    if any(manifest[field] != value for field, value in expected.items()):
        raise ComputeAuditError("semantic result manifest does not bind result bytes")
    if environment["result_manifest_sha256"] != sha256_bytes(manifest_raw):
        raise ComputeAuditError("workload receipt result manifest differs from scientific result")
    return values


def _validate_launcher_placement(
    raw: bytes, *, analysis_id: str, execution: Mapping[str, Any]
) -> None:
    placement = load_json_bytes(raw, name="launcher placement", require_canonical=True)
    require_exact_keys(
        placement,
        {
            "analysis_id",
            "environment_id",
            "execution_id",
            "requested_cpuset_identity_sha256",
            "requested_device_identity_sha256",
            "requested_gpu_visible_set_identity_sha256",
            "placement_token_sha256",
            "requested_resource_class",
            "schema_version",
            "scientific_workload_raw_sha256",
        },
        name="launcher placement",
    )
    if placement["schema_version"] != "LAUNCHER_PLACEMENT-v0.3":
        raise ComputeAuditError("launcher-placement schema differs")
    if (
        placement["analysis_id"] != analysis_id
        or placement["execution_id"] != execution["execution_id"]
        or placement["environment_id"] != execution["environment_id"]
        or placement["scientific_workload_raw_sha256"]
        != execution["scientific_workload_raw_sha256"]
        or placement["requested_cpuset_identity_sha256"]
        != execution["expected_cpuset_identity_sha256"]
        or placement["requested_device_identity_sha256"]
        != execution["expected_selected_device_identity_sha256"]
        or placement["requested_gpu_visible_set_identity_sha256"]
        != execution["expected_gpu_visible_set_identity_sha256"]
    ):
        raise ComputeAuditError("launcher placement binds another execution")
    require_identifier(placement["requested_resource_class"], name="resource class")
    require_sha256(placement["placement_token_sha256"], name="placement token")
    require_sha256(placement["requested_cpuset_identity_sha256"], name="requested cpuset")
    require_sha256(placement["requested_device_identity_sha256"], name="requested device")
    require_sha256(
        placement["requested_gpu_visible_set_identity_sha256"],
        name="requested GPU-visible set",
    )


def _validate_environment_report(
    report: object,
    *,
    contract: Mapping[str, Any],
    evidence: ExecutionEvidence,
    execution: Mapping[str, Any],
) -> dict[str, Any]:
    if type(report) is not dict:
        raise ComputeAuditError("compute-environment verifier did not return a JSON object")
    required = contract["environment_verifier_adapter"]["required_report_fields"]
    missing = sorted(set(required) - set(report))
    if missing:
        raise ComputeAuditError(f"compute-environment v0.3 report lacks fields: {missing}")
    if (
        report["schema_version"]
        != contract["environment_verifier_adapter"]["report_schema_version"]
    ):
        raise ComputeAuditError("compute-environment report schema differs")
    require_bool(report["formal_admission"], name="environment formal admission")
    if require_bool(
        report.get("wall_clock_performance_controls_closed"),
        name="wall-clock performance-control closure",
    ) is not False or report.get("wall_clock_unclosed_performance_controls") != list(
        WALL_CLOCK_UNCLOSED_CONTROLS
    ):
        raise ComputeAuditError(
            "v0.3 must preserve explicit unclosed wall-clock performance controls"
        )
    require_identifier(report["run_id"], name="environment run id")
    sha_fields = {
        "allocation_identity_sha256",
        "cpuset_identity_sha256",
        "workload_exposed_firmware_class_identity_sha256",
        "workload_exposed_resource_class_identity_sha256",
        "firmware_driver_identity_sha256",
        "gpu_visible_set_identity_sha256",
        "interpreter_runtime_identity_sha256",
        "numerical_policy_identity_sha256",
        "os_kernel_identity_sha256",
        "physical_hardware_identity_sha256",
        "physical_instance_identity_sha256",
        "post_raw_sha256",
        "pre_raw_sha256",
        "process_identity_sha256",
        "process_nonce_sha256",
        "result_manifest_sha256",
        "runtime_equivalence_identity_sha256",
        "scientific_input_manifest_sha256",
        "scientific_libraries_identity_sha256",
        "selected_device_identity_sha256",
        "sumo_traci_runtime_identity_sha256",
        "upstream_pair_sha256",
        "workload_receipt_sha256",
        "workload_spec_raw_sha256",
    }
    for field in sha_fields:
        require_sha256(report[field], name=f"environment report {field}")
    upstream_reason_codes = report["upstream_reason_codes"]
    if type(upstream_reason_codes) is not list:
        raise ComputeAuditError("upstream compute reason codes must be a list")
    parsed_reason_codes = [
        require_identifier(reason, name="upstream compute reason code")
        for reason in upstream_reason_codes
    ]
    if parsed_reason_codes != sorted(set(parsed_reason_codes)):
        raise ComputeAuditError("upstream compute reason codes must be sorted and unique")
    if not REQUIRED_UPSTREAM_COMPUTE_REASON_CODES.issubset(parsed_reason_codes):
        raise ComputeAuditError("upstream compute report omits mandatory global blockers")
    pre_time = _utc(report["pre_collected_at_utc"], name="environment PRE time")
    post_time = _utc(report["post_collected_at_utc"], name="environment POST time")
    if post_time <= pre_time:
        raise ComputeAuditError("environment POST must be strictly later than PRE in UTC")
    expected = {
        "pre_raw_sha256": sha256_bytes(evidence.pre_raw),
        "workload_receipt_sha256": sha256_bytes(evidence.workload_raw),
        "post_raw_sha256": sha256_bytes(evidence.post_raw),
        "workload_spec_raw_sha256": execution["compute_workload_spec_raw_sha256"],
        "cpuset_identity_sha256": execution["expected_cpuset_identity_sha256"],
        "selected_device_identity_sha256": execution["expected_selected_device_identity_sha256"],
        "gpu_visible_set_identity_sha256": execution["expected_gpu_visible_set_identity_sha256"],
        "result_manifest_sha256": sha256_bytes(evidence.semantic_result_manifest_raw),
        "scientific_input_manifest_sha256": sha256_bytes(evidence.scientific_workload_raw),
    }
    if any(report[field] != value for field, value in expected.items()):
        raise ComputeAuditError("compute-environment report does not bind the supplied triple")
    start = require_int(
        report.get("workload_start_monotonic_ns"),
        name="environment workload start monotonic ns",
        minimum=0,
    )
    end = require_int(
        report.get("workload_end_monotonic_ns"),
        name="environment workload end monotonic ns",
        minimum=0,
    )
    if end < start:
        raise ComputeAuditError("environment workload monotonic bounds are reversed")
    return dict(report)


def _validate_work_count(
    raw: bytes,
    trace_raw: bytes,
    *,
    analysis_id: str,
    execution: Mapping[str, Any],
    workload: Mapping[str, Any],
    environment: Mapping[str, Any],
) -> dict[str, Any]:
    receipt = load_json_bytes(raw, name="work-count receipt", require_canonical=True)
    require_exact_keys(
        receipt,
        {
            "allocation_identity_sha256",
            "analysis_id",
            "declared_work_count",
            "execution_id",
            "gpu_visible_set_identity_sha256",
            "process_identity_sha256",
            "raw_trace_sha256",
            "run_id",
            "schema_version",
            "work_count_unit",
            "workload_kind",
            "workload_receipt_sha256",
        },
        name="work-count receipt",
    )
    if receipt["schema_version"] != "WORK_COUNT_RECEIPT-v0.3":
        raise ComputeAuditError("work-count receipt schema differs")
    mirrored = {
        "analysis_id": analysis_id,
        "execution_id": execution["execution_id"],
        "workload_kind": execution["workload_kind"],
        "work_count_unit": workload["work_count_unit"],
        "run_id": environment["run_id"],
        "allocation_identity_sha256": environment["allocation_identity_sha256"],
        "gpu_visible_set_identity_sha256": environment["gpu_visible_set_identity_sha256"],
        "process_identity_sha256": environment["process_identity_sha256"],
        "workload_receipt_sha256": environment["workload_receipt_sha256"],
        "raw_trace_sha256": sha256_bytes(trace_raw),
    }
    if any(receipt[field] != expected for field, expected in mirrored.items()):
        raise ComputeAuditError("work-count receipt does not bind raw execution evidence")
    declared_work_count = require_int(
        receipt["declared_work_count"], name="declared work count", minimum=1
    )
    if (
        declared_work_count != execution["expected_work_count"]
        or receipt["work_count_unit"] != execution["expected_work_count_unit"]
    ):
        raise ComputeAuditError("fixed-work receipt differs from preregistered work count or unit")
    return receipt


def _validate_wall_clock(
    raw: bytes,
    sampler_source_raw: bytes,
    sampler_executable_raw: bytes,
    *,
    analysis_id: str,
    execution: Mapping[str, Any],
    environment: Mapping[str, Any],
    minimum_samples: int,
) -> dict[str, Any]:
    receipt = load_json_bytes(raw, name="wall-clock sampler", require_canonical=True)
    require_exact_keys(
        receipt,
        {
            "allocation_identity_sha256",
            "analysis_id",
            "concurrent_scientific_workload_count_max",
            "cpuset_identity_sha256",
            "exclusive_allocation_observed",
            "execution_id",
            "fixed_sampling_interval_ns",
            "gpu_visible_set_identity_sha256",
            "maximum_gap_ns",
            "maximum_interval_deviation_ppm",
            "observed_maximum_gap_ns",
            "process_identity_sha256",
            "sampler_executable_raw_sha256",
            "sampler_source_raw_sha256",
            "sample_monotonic_ns",
            "schema_version",
            "selected_device_identity_sha256",
            "workload_end_monotonic_ns",
            "workload_receipt_sha256",
            "workload_start_monotonic_ns",
        },
        name="wall-clock sampler",
    )
    if receipt["schema_version"] != "WALL_CLOCK_SAMPLER-v0.3":
        raise ComputeAuditError("wall-clock sampler schema differs")
    if (
        receipt["analysis_id"] != analysis_id
        or receipt["execution_id"] != execution["execution_id"]
        or receipt["allocation_identity_sha256"] != environment["allocation_identity_sha256"]
        or receipt["process_identity_sha256"] != environment["process_identity_sha256"]
        or receipt["gpu_visible_set_identity_sha256"]
        != environment["gpu_visible_set_identity_sha256"]
        or receipt["cpuset_identity_sha256"] != environment["cpuset_identity_sha256"]
        or receipt["selected_device_identity_sha256"]
        != environment["selected_device_identity_sha256"]
        or receipt["workload_receipt_sha256"] != environment["workload_receipt_sha256"]
    ):
        raise ComputeAuditError("wall-clock sampler binds another execution")
    if receipt["sampler_source_raw_sha256"] != sha256_bytes(sampler_source_raw):
        raise ComputeAuditError("wall-clock sampler source bytes differ")
    if receipt["sampler_executable_raw_sha256"] != sha256_bytes(sampler_executable_raw):
        raise ComputeAuditError("wall-clock sampler executable bytes differ")
    if receipt["sampler_source_raw_sha256"] != execution["wall_clock_sampler_source_raw_sha256"]:
        raise ComputeAuditError("wall-clock sampler source was not preregistered")
    if (
        receipt["sampler_executable_raw_sha256"]
        != execution["wall_clock_sampler_executable_raw_sha256"]
    ):
        raise ComputeAuditError("wall-clock sampler executable was not preregistered")
    require_sha256(receipt["cpuset_identity_sha256"], name="sampler cpuset identity")
    require_sha256(
        receipt["selected_device_identity_sha256"], name="sampler selected-device identity"
    )
    require_sha256(receipt["sampler_source_raw_sha256"], name="sampler source identity")
    require_sha256(receipt["sampler_executable_raw_sha256"], name="sampler executable identity")
    if (
        require_bool(
            receipt["exclusive_allocation_observed"], name="exclusive-allocation observation"
        )
        is not True
    ):
        raise ComputeAuditError("wall-clock execution lacks observed exclusive allocation")
    if (
        require_int(
            receipt["concurrent_scientific_workload_count_max"],
            name="maximum concurrent scientific workloads",
            minimum=0,
        )
        != 1
    ):
        raise ComputeAuditError("wall-clock execution was not exclusive")
    start = require_int(
        receipt["workload_start_monotonic_ns"], name="workload start monotonic ns", minimum=0
    )
    end = require_int(
        receipt["workload_end_monotonic_ns"], name="workload end monotonic ns", minimum=1
    )
    if end <= start:
        raise ComputeAuditError("wall-clock workload interval is not positive")
    if (
        start != environment["workload_start_monotonic_ns"]
        or end != environment["workload_end_monotonic_ns"]
    ):
        raise ComputeAuditError(
            "wall-clock sampler bounds differ from verified compute workload receipt"
        )
    interval = require_int(
        receipt["fixed_sampling_interval_ns"], name="fixed sampling interval", minimum=1
    )
    maximum_gap = require_int(
        receipt["maximum_gap_ns"], name="maximum sampling gap", minimum=interval
    )
    deviation_ppm = require_int(
        receipt["maximum_interval_deviation_ppm"],
        name="maximum interval deviation ppm",
        minimum=0,
    )
    if (
        interval != execution["wall_clock_sampling_interval_ns"]
        or maximum_gap != execution["wall_clock_max_gap_ns"]
        or deviation_ppm != execution["wall_clock_max_interval_deviation_ppm"]
    ):
        raise ComputeAuditError("wall-clock interval policy differs from preregistration")
    samples = receipt["sample_monotonic_ns"]
    if type(samples) is not list or len(samples) < minimum_samples:
        raise ComputeAuditError("wall-clock sampler has too few samples")
    parsed = [
        require_int(value, name=f"wall-clock sample {index}", minimum=0)
        for index, value in enumerate(samples)
    ]
    if parsed != sorted(set(parsed)):
        raise ComputeAuditError("wall-clock sample times must be strictly increasing")
    if parsed[0] != start or parsed[-1] != end:
        raise ComputeAuditError("wall-clock samples do not equal workload window endpoints")
    gaps = [second - first for first, second in zip(parsed[:-1], parsed[1:], strict=True)]
    observed_maximum = max(gaps)
    if (
        require_int(receipt["observed_maximum_gap_ns"], name="observed maximum gap", minimum=1)
        != observed_maximum
    ):
        raise ComputeAuditError("wall-clock observed maximum gap was not replayed")
    if observed_maximum > maximum_gap:
        raise ComputeAuditError("wall-clock sampler exceeded its maximum gap")
    if any(abs(gap - interval) * 1_000_000 > interval * deviation_ppm for gap in gaps):
        raise ComputeAuditError("wall-clock sampler exceeded its interval-deviation fraction")
    return receipt


def _axis_category(changed_axes: Sequence[str], *, same_physical_instance: bool) -> str:
    if not changed_axes:
        return (
            "NO_FACTOR_AXIS_CHANGE"
            if same_physical_instance
            else "HOST_INSTANCE_CHANGE_WITH_COMMON_RUNTIME"
        )
    if len(changed_axes) == 1:
        return f"{changed_axes[0]}_ONLY"
    return "JOINT__" + "__".join(changed_axes)


def _validate_contrast_type(
    contrast_type: str, changed_axes: list[str], *, same_physical_instance: bool
) -> None:
    changed = set(changed_axes)
    if contrast_type == "SAME_HOST_REPEAT":
        if not same_physical_instance or changed:
            raise ComputeAuditError(
                "SAME_HOST_REPEAT requires one physical instance and no factor-axis change"
            )
    if contrast_type == "SAME_HOST_SUMO_VERSION":
        if not same_physical_instance or changed != {"SUMO_TRACI_RUNTIME"}:
            raise ComputeAuditError(
                "SAME_HOST_SUMO_VERSION requires one instance and only SUMO/TraCI change"
            )
    if contrast_type == "CROSS_HOST_COMMON_RUNTIME":
        if same_physical_instance or changed:
            raise ComputeAuditError(
                "CROSS_HOST_COMMON_RUNTIME requires distinct instances and all factor axes equal"
            )
    if contrast_type == "CROSS_HOST_HARDWARE_STACK_BUNDLE":
        if (
            same_physical_instance
            or "PHYSICAL_HARDWARE" not in changed
            or not changed.issubset({"PHYSICAL_HARDWARE", "FIRMWARE_DRIVER"})
        ):
            raise ComputeAuditError(
                "CROSS_HOST_HARDWARE_STACK_BUNDLE requires distinct instances, "
                "hardware change, optional firmware change, and five equal runtime axes"
            )
    if contrast_type == "MULTI_AXIS_ROBUSTNESS" and len(changed_axes) < 2:
        raise ComputeAuditError("MULTI_AXIS_ROBUSTNESS requires at least two changed axes")


def _validate_order_receipt(
    raw: bytes,
    *,
    plan: Mapping[str, Any],
    validated_plan: Mapping[str, Any],
    environment_reports: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    if sha256_bytes(raw) != plan["execution_order_receipt_sha256"]:
        raise ComputeAuditError("execution-order receipt differs from preregistered bytes")
    receipt = load_json_bytes(raw, name="execution-order receipt", require_canonical=True)
    require_exact_keys(
        receipt,
        {
            "analysis_id",
            "block_assignments",
            "first_environment_pre_not_before_utc",
            "generated_at_utc",
            "ordered_execution_ids",
            "randomization_seed_commitment_sha256",
            "receipt_nonce_sha256",
            "schema_version",
            "strategy",
        },
        name="execution-order receipt",
    )
    if receipt["schema_version"] != "RESULT_SENSITIVITY_EXECUTION_ORDER-v0.3":
        raise ComputeAuditError("execution-order receipt schema differs")
    if receipt["analysis_id"] != validated_plan["analysis_id"]:
        raise ComputeAuditError("execution-order receipt binds another analysis")
    if receipt["strategy"] != "BLOCK_RANDOMIZED_WITHIN_SCIENTIFIC_UNIT_SEED":
        raise ComputeAuditError("execution-order strategy differs")
    require_sha256(receipt["randomization_seed_commitment_sha256"], name="randomization commitment")
    require_sha256(receipt["receipt_nonce_sha256"], name="order-receipt nonce")
    generated = _utc(receipt["generated_at_utc"], name="execution-order generation time")
    not_before = _utc(
        receipt["first_environment_pre_not_before_utc"], name="first PRE not-before time"
    )
    if generated >= not_before:
        raise ComputeAuditError("execution order was not declared before its PRE boundary")
    ordered = receipt["ordered_execution_ids"]
    if type(ordered) is not list:
        raise ComputeAuditError("ordered execution ids must be a list")
    ordered_ids = [require_identifier(value, name="ordered execution id") for value in ordered]
    if len(ordered_ids) != len(set(ordered_ids)) or set(ordered_ids) != set(
        validated_plan["executions"]
    ):
        raise ComputeAuditError("execution-order receipt does not exactly cover executions")
    assignments_raw = receipt["block_assignments"]
    if type(assignments_raw) is not list:
        raise ComputeAuditError("block assignments must be a list")
    assignments: dict[str, str] = {}
    assignment_order: list[str] = []
    block_members: dict[str, set[str]] = {}
    block_semantics: dict[str, tuple[str, str]] = {}
    for index, value in enumerate(assignments_raw):
        assignment = require_exact_keys(
            value,
            {"block_id", "contrast_id", "execution_id", "scientific_cell_id"},
            name=f"block assignment {index}",
        )
        execution_id = require_identifier(assignment["execution_id"], name="block execution id")
        block_id = require_identifier(assignment["block_id"], name="block id")
        contrast_id = require_identifier(assignment["contrast_id"], name="block contrast id")
        scientific_cell_id = require_identifier(
            assignment["scientific_cell_id"], name="block scientific-cell id"
        )
        if execution_id in assignments:
            raise ComputeAuditError("duplicate execution block assignment")
        execution = validated_plan["executions"].get(execution_id)
        if execution is None or (
            contrast_id != execution["contrast_id"]
            or scientific_cell_id != execution["scientific_cell_id"]
        ):
            raise ComputeAuditError(
                "order block does not bind its preregistered contrast and scientific cell"
            )
        semantic_key = (contrast_id, scientific_cell_id)
        if block_id in block_semantics and block_semantics[block_id] != semantic_key:
            raise ComputeAuditError("one order-block label aliases multiple contrasts or cells")
        block_semantics[block_id] = semantic_key
        block_members.setdefault(block_id, set()).add(execution_id)
        assignments[execution_id] = block_id
        assignment_order.append(execution_id)
    if assignment_order != sorted(assignment_order) or set(assignments) != set(ordered_ids):
        raise ComputeAuditError("block assignments must be sorted and complete")
    positions = {execution_id: index for index, execution_id in enumerate(ordered_ids)}
    for contrast in validated_plan["contrasts"].values():
        first, second = contrast["member_execution_ids"]
        if assignments[first] != assignments[second]:
            raise ComputeAuditError("contrast members do not share one order block")
        if block_members[assignments[first]] != {first, second}:
            raise ComputeAuditError(
                "order block must contain exactly one contrast in one scientific cell"
            )
        if abs(positions[first] - positions[second]) != 1:
            raise ComputeAuditError("contrast block members are not contiguous")
    previous_post: datetime | None = None
    for execution_id in ordered_ids:
        report = environment_reports[execution_id]
        pre_time = _utc(report["pre_collected_at_utc"], name=f"{execution_id} PRE time")
        post_time = _utc(report["post_collected_at_utc"], name=f"{execution_id} POST time")
        if pre_time < not_before or pre_time <= generated:
            raise ComputeAuditError("an environment PRE event predates the order receipt")
        if previous_post is not None and pre_time <= previous_post:
            raise ComputeAuditError(
                "declared execution order disagrees with strict PRE/POST chronology"
            )
        previous_post = post_time
    return receipt


def verify_analysis(
    *,
    analysis_plan_raw: bytes,
    evidence_by_execution: Mapping[str, ExecutionEvidence],
    execution_order_receipt_raw: bytes,
    environment_contract_raw: bytes,
    environment_verifier: EnvironmentVerifier | None = None,
    test_only_allow_environment_verifier: bool = False,
    sensitivity_contract_raw: bytes | None = None,
) -> dict[str, Any]:
    """Replay one complete v0.3 sensitivity matrix from raw evidence."""

    if type(test_only_allow_environment_verifier) is not bool:
        raise ComputeAuditError("test-only environment-verifier flag must be boolean")
    test_only_injected_verifier = environment_verifier is not None
    if test_only_injected_verifier and not test_only_allow_environment_verifier:
        raise ComputeAuditError(
            "production result-sensitivity replay forbids environment-verifier injection"
        )
    if not test_only_injected_verifier and test_only_allow_environment_verifier:
        raise ComputeAuditError("test-only environment-verifier flag requires an injected verifier")
    if sensitivity_contract_raw is None:
        try:
            sensitivity_contract_raw = DEFAULT_CONTRACT.read_bytes()
        except OSError as exc:
            raise ComputeAuditError("cannot read authoritative sensitivity contract") from exc
    contract = load_json_bytes(
        sensitivity_contract_raw, name="result-sensitivity contract", require_canonical=False
    )
    _validate_contract(contract, sensitivity_contract_raw)
    environment_contract = load_json_bytes(
        environment_contract_raw, name="compute-environment contract", require_canonical=False
    )
    plan = load_json_bytes(analysis_plan_raw, name="analysis plan", require_canonical=True)
    validated = _validate_plan(
        plan,
        plan_raw=analysis_plan_raw,
        contract=contract,
        env_contract_raw=environment_contract_raw,
    )
    if set(evidence_by_execution) != set(validated["executions"]):
        raise ComputeAuditError("execution evidence set differs from the preregistered matrix")
    verifier = environment_verifier or _default_environment_verifier()

    environment_reports: dict[str, dict[str, Any]] = {}
    scientific_results: dict[str, dict[str, float]] = {}
    replayed: dict[str, dict[str, Any]] = {}
    identity_sets = {
        "run_id": set(),
        "process_nonce_sha256": set(),
        "process_identity_sha256": set(),
    }
    allocation_bindings: dict[str, tuple[str, str, str]] = {}
    logical_environment_identities: dict[str, tuple[str, str, str]] = {}
    any_environment_not_formal = False
    any_wall_clock = False
    upstream_compute_reason_codes: set[str] = set()
    for execution_id in sorted(validated["executions"]):
        execution = validated["executions"][execution_id]
        evidence = evidence_by_execution[execution_id]
        if not isinstance(evidence, ExecutionEvidence):
            raise ComputeAuditError("execution evidence must use the strict ExecutionEvidence type")
        expected_raw_hashes = {
            "expected_pre_raw_sha256": sha256_bytes(evidence.pre_raw),
            "expected_workload_receipt_sha256": sha256_bytes(evidence.workload_raw),
            "expected_post_raw_sha256": sha256_bytes(evidence.post_raw),
            "scientific_workload_raw_sha256": sha256_bytes(evidence.scientific_workload_raw),
            "semantic_payload_manifest_raw_sha256": sha256_bytes(
                evidence.semantic_payload_manifest_raw
            ),
            "scientific_result_raw_sha256": sha256_bytes(evidence.scientific_result_raw),
            "semantic_result_manifest_raw_sha256": sha256_bytes(
                evidence.semantic_result_manifest_raw
            ),
            "launcher_placement_raw_sha256": sha256_bytes(evidence.launcher_placement_raw),
            "work_count_receipt_raw_sha256": sha256_bytes(evidence.work_count_receipt_raw),
            "work_count_trace_raw_sha256": sha256_bytes(evidence.work_count_trace_raw),
        }
        if any(execution[field] != digest for field, digest in expected_raw_hashes.items()):
            raise ComputeAuditError("execution raw evidence differs from preregistered hashes")
        if execution["wall_clock_telemetry_enabled"]:
            if (
                evidence.wall_clock_sampler_raw is None
                or evidence.wall_clock_sampler_source_raw is None
                or evidence.wall_clock_sampler_executable_raw is None
            ):
                raise ComputeAuditError(
                    "wall-clock execution lacks sampler receipt/source/executable bytes"
                )
            if (
                sha256_bytes(evidence.wall_clock_sampler_raw)
                != execution["wall_clock_sampler_raw_sha256"]
            ):
                raise ComputeAuditError("wall-clock sampler differs from preregistered bytes")
            if (
                sha256_bytes(evidence.wall_clock_sampler_source_raw)
                != execution["wall_clock_sampler_source_raw_sha256"]
            ):
                raise ComputeAuditError("wall-clock sampler source differs from preregistration")
            if (
                sha256_bytes(evidence.wall_clock_sampler_executable_raw)
                != execution["wall_clock_sampler_executable_raw_sha256"]
            ):
                raise ComputeAuditError(
                    "wall-clock sampler executable differs from preregistration"
                )
            any_wall_clock = True
        elif any(
            raw is not None
            for raw in (
                evidence.wall_clock_sampler_raw,
                evidence.wall_clock_sampler_source_raw,
                evidence.wall_clock_sampler_executable_raw,
            )
        ):
            raise ComputeAuditError(
                "fixed-work execution supplied unplanned wall-clock sampler evidence"
            )

        cell = validated["cells"][execution["scientific_cell_id"]]
        semantic_manifest = _validate_semantic_manifest(
            evidence.semantic_payload_manifest_raw,
            evidence.semantic_payload_raw_by_id,
            execution=execution,
            cell=cell,
        )
        workload = _validate_scientific_workload(
            evidence.scientific_workload_raw,
            execution=execution,
            cell=cell,
            manifest_raw=evidence.semantic_payload_manifest_raw,
        )
        _validate_launcher_placement(
            evidence.launcher_placement_raw,
            analysis_id=validated["analysis_id"],
            execution=execution,
        )
        try:
            report_raw = verifier(
                pre_raw=evidence.pre_raw,
                workload_raw=evidence.workload_raw,
                post_raw=evidence.post_raw,
                expected_workload_spec_raw_sha256=execution["compute_workload_spec_raw_sha256"],
                scientific_workload_raw=evidence.scientific_workload_raw,
                contract=environment_contract,
                contract_raw=environment_contract_raw,
            )
        except TypeError as exc:
            raise ComputeAuditError(
                "compute-environment verifier does not implement the exact v0.3 triple API"
            ) from exc
        report = _validate_environment_report(
            report_raw,
            contract=contract,
            evidence=evidence,
            execution=execution,
        )
        upstream_compute_reason_codes.update(report["upstream_reason_codes"])
        scientific_results[execution_id] = _validate_scientific_result(
            evidence.scientific_result_raw,
            evidence.semantic_result_manifest_raw,
            analysis_id=validated["analysis_id"],
            execution=execution,
            metrics=validated["metrics"],
            environment=report,
        )
        for field, seen in identity_sets.items():
            if report[field] in seen:
                raise ComputeAuditError(f"execution {field} is not globally unique")
            seen.add(report[field])
        allocation_binding = (
            report["cpuset_identity_sha256"],
            report["gpu_visible_set_identity_sha256"],
            report["selected_device_identity_sha256"],
        )
        allocation_id = report["allocation_identity_sha256"]
        if allocation_id in allocation_bindings:
            if allocation_bindings[allocation_id] != allocation_binding:
                raise ComputeAuditError(
                    "shared allocation changed cpuset, visible-device set, or selected device"
                )
        else:
            allocation_bindings[allocation_id] = allocation_binding
        stable_tuple = (
            report["physical_instance_identity_sha256"],
            report["runtime_equivalence_identity_sha256"],
            *(report[AXIS_REPORT_FIELDS[axis]] for axis in AXES),
        )
        environment_id = execution["environment_id"]
        if environment_id in logical_environment_identities:
            if logical_environment_identities[environment_id] != stable_tuple:
                raise ComputeAuditError("one logical environment id changed stable identity")
        else:
            logical_environment_identities[environment_id] = stable_tuple
        work_count = _validate_work_count(
            evidence.work_count_receipt_raw,
            evidence.work_count_trace_raw,
            analysis_id=validated["analysis_id"],
            execution=execution,
            workload=workload,
            environment=report,
        )
        wall_clock = None
        if evidence.wall_clock_sampler_raw is not None:
            assert evidence.wall_clock_sampler_source_raw is not None
            assert evidence.wall_clock_sampler_executable_raw is not None
            wall_clock = _validate_wall_clock(
                evidence.wall_clock_sampler_raw,
                evidence.wall_clock_sampler_source_raw,
                evidence.wall_clock_sampler_executable_raw,
                analysis_id=validated["analysis_id"],
                execution=execution,
                environment=report,
                minimum_samples=contract["minimums"]["wall_clock_samples"],
            )
        environment_reports[execution_id] = report
        any_environment_not_formal |= report["formal_admission"] is not True
        replayed[execution_id] = {
            "allocation_identity_sha256": report["allocation_identity_sha256"],
            "environment_formal_admission": report["formal_admission"],
            "environment_id": environment_id,
            "environment_post_raw_sha256": report["post_raw_sha256"],
            "environment_pre_raw_sha256": report["pre_raw_sha256"],
            "workload_exposed_firmware_class_identity_sha256": report[
                "workload_exposed_firmware_class_identity_sha256"
            ],
            "workload_exposed_resource_class_identity_sha256": report[
                "workload_exposed_resource_class_identity_sha256"
            ],
            "factor_axis_identity_sha256": {
                axis: report[AXIS_REPORT_FIELDS[axis]] for axis in AXES
            },
            "gpu_visible_set_identity_sha256": report["gpu_visible_set_identity_sha256"],
            "launcher_placement_raw_sha256": execution["launcher_placement_raw_sha256"],
            "physical_instance_identity_sha256": report["physical_instance_identity_sha256"],
            "process_identity_sha256": report["process_identity_sha256"],
            "process_nonce_sha256": report["process_nonce_sha256"],
            "run_id": report["run_id"],
            "runtime_equivalence_identity_sha256": report["runtime_equivalence_identity_sha256"],
            "scientific_input_manifest_sha256": report["scientific_input_manifest_sha256"],
            "scientific_cell_id": execution["scientific_cell_id"],
            "scientific_result_raw_sha256": execution["scientific_result_raw_sha256"],
            "scientific_workload_raw_sha256": execution["scientific_workload_raw_sha256"],
            "semantic_payload_manifest_raw_sha256": execution[
                "semantic_payload_manifest_raw_sha256"
            ],
            "semantic_payload_set_sha256": sha256_value(semantic_manifest["payloads"]),
            "semantic_result_manifest_raw_sha256": execution["semantic_result_manifest_raw_sha256"],
            "upstream_compute_pair_sha256": report["upstream_pair_sha256"],
            "upstream_compute_reason_codes": list(report["upstream_reason_codes"]),
            "wall_clock_sampler_raw_sha256": (
                sha256_bytes(evidence.wall_clock_sampler_raw)
                if evidence.wall_clock_sampler_raw is not None
                else None
            ),
            "wall_clock_performance_controls_closed": report[
                "wall_clock_performance_controls_closed"
            ],
            "wall_clock_unclosed_performance_controls": report[
                "wall_clock_unclosed_performance_controls"
            ],
            "work_count_declared": work_count["declared_work_count"],
            "work_count_preregistered": execution["expected_work_count"],
            "work_count_unit_preregistered": execution["expected_work_count_unit"],
            "work_count_raw_binding_passed": True,
            "work_count_semantic_replay_passed": False,
            "workload_receipt_sha256": report["workload_receipt_sha256"],
        }
        if wall_clock is not None:
            replayed[execution_id]["wall_clock_exclusivity_observed"] = wall_clock[
                "exclusive_allocation_observed"
            ]

    order_receipt = _validate_order_receipt(
        execution_order_receipt_raw,
        plan=plan,
        validated_plan=validated,
        environment_reports=environment_reports,
    )
    allocation_blocks: dict[str, set[tuple[str, str]]] = {}
    for execution_id, report in environment_reports.items():
        execution = validated["executions"][execution_id]
        allocation_blocks.setdefault(report["allocation_identity_sha256"], set()).add(
            (execution["contrast_id"], execution["scientific_cell_id"])
        )
    if validated["allocation_reuse_policy"]["cross_block_reuse"] == "FORBIDDEN" and any(
        len(blocks) > 1 for blocks in allocation_blocks.values()
    ):
        raise ComputeAuditError("allocation identity was reused across unapproved blocks")

    contrast_rows: list[dict[str, Any]] = []
    result_sensitivity_reasons: list[str] = []
    compute_formal_policy = environment_contract.get("formal_admission_policy")
    if (
        type(compute_formal_policy) is not dict
        or type(compute_formal_policy.get("hard_blockers")) is not list
    ):
        if not test_only_injected_verifier:
            raise ComputeAuditError("compute-environment formal-blocker policy is incomplete")
        compute_formal_blockers = sorted(
            REQUIRED_UPSTREAM_COMPUTE_REASON_CODES - {"WALL_CLOCK_RESOURCE_POLICY_INCOMPLETE"}
        )
    else:
        compute_formal_blockers = compute_formal_policy["hard_blockers"]
    if any(
        type(reason) is not str for reason in compute_formal_blockers
    ) or compute_formal_blockers != sorted(set(compute_formal_blockers)):
        raise ComputeAuditError("compute-environment formal blockers must be sorted and unique")
    fixed_work_nonblocking_upstream_reasons = set(compute_formal_blockers) | {
        "WALL_CLOCK_RESOURCE_POLICY_INCOMPLETE"
    }
    upstream_evidence_reasons = sorted(
        upstream_compute_reason_codes - fixed_work_nonblocking_upstream_reasons
    )
    result_sensitivity_reasons.extend(
        f"UPSTREAM_COMPUTE_EVIDENCE_INCOMPLETE:{reason}" for reason in upstream_evidence_reasons
    )
    for contrast_id in sorted(validated["contrasts"]):
        contrast = validated["contrasts"][contrast_id]
        first_id, second_id = contrast["member_execution_ids"]
        first_env = environment_reports[first_id]
        second_env = environment_reports[second_id]
        first_evidence = evidence_by_execution[first_id]
        second_evidence = evidence_by_execution[second_id]
        first_execution = validated["executions"][first_id]
        second_execution = validated["executions"][second_id]
        if (
            first_execution["scientific_work_budget_kind"]
            != second_execution["scientific_work_budget_kind"]
        ):
            raise ComputeAuditError("contrast members changed scientific work budget kind")
        if (
            first_execution["expected_work_count"],
            first_execution["expected_work_count_unit"],
        ) != (
            second_execution["expected_work_count"],
            second_execution["expected_work_count_unit"],
        ):
            raise ComputeAuditError(
                "fixed-work contrast members changed preregistered work count or unit"
            )
        if first_evidence.scientific_workload_raw != second_evidence.scientific_workload_raw:
            raise ComputeAuditError("contrast members changed scientific-workload bytes")
        if (
            first_evidence.semantic_payload_manifest_raw
            != second_evidence.semantic_payload_manifest_raw
        ):
            raise ComputeAuditError("contrast members changed semantic-payload manifest bytes")
        if set(first_evidence.semantic_payload_raw_by_id) != set(
            second_evidence.semantic_payload_raw_by_id
        ) or any(
            first_evidence.semantic_payload_raw_by_id[payload_id]
            != second_evidence.semantic_payload_raw_by_id[payload_id]
            for payload_id in first_evidence.semantic_payload_raw_by_id
        ):
            raise ComputeAuditError("contrast members changed scientific payload bytes")
        axes = []
        for axis in AXES:
            field = AXIS_REPORT_FIELDS[axis]
            if first_env[field] != second_env[field]:
                axes.append(axis)
        resource_hardware_class_equal = (
            first_env["workload_exposed_resource_class_identity_sha256"]
            == second_env["workload_exposed_resource_class_identity_sha256"]
        )
        resource_firmware_class_equal = (
            first_env["workload_exposed_firmware_class_identity_sha256"]
            == second_env["workload_exposed_firmware_class_identity_sha256"]
        )
        if not resource_hardware_class_equal and "PHYSICAL_HARDWARE" not in axes:
            raise ComputeAuditError(
                "resource hardware class changed without PHYSICAL_HARDWARE axis change"
            )
        if not resource_firmware_class_equal and "FIRMWARE_DRIVER" not in axes:
            raise ComputeAuditError(
                "resource firmware class changed without FIRMWARE_DRIVER axis change"
            )
        if contrast["contrast_type"] in {
            "SAME_HOST_REPEAT",
            "SAME_HOST_SUMO_VERSION",
            "CROSS_HOST_COMMON_RUNTIME",
        } and not (resource_hardware_class_equal and resource_firmware_class_equal):
            raise ComputeAuditError(
                "common-resource contrast changed its de-instantiated execution resource class"
            )
        exact_placement_equal = all(
            first_env[field] == second_env[field]
            for field in (
                "cpuset_identity_sha256",
                "gpu_visible_set_identity_sha256",
                "selected_device_identity_sha256",
            )
        )
        if (
            contrast["contrast_type"]
            in {
                "SAME_HOST_REPEAT",
                "SAME_HOST_SUMO_VERSION",
            }
            and not exact_placement_equal
        ):
            raise ComputeAuditError(
                "same-host single-factor contrast changed exact compute placement"
            )
        same_physical_instance = (
            first_env["physical_instance_identity_sha256"]
            == second_env["physical_instance_identity_sha256"]
        )
        observed_host_relationship = (
            "SAME_PHYSICAL_INSTANCE" if same_physical_instance else "DIFFERENT_PHYSICAL_INSTANCE"
        )
        if observed_host_relationship != contrast["preregistered_host_instance_relationship"]:
            raise ComputeAuditError(
                "observed host-instance relationship differs from preregistration"
            )
        category = _axis_category(axes, same_physical_instance=same_physical_instance)
        if axes != contrast["preregistered_changed_axes"]:
            raise ComputeAuditError("observed changed axes differ from preregistered axes")
        if category != contrast["preregistered_axis_category"]:
            raise ComputeAuditError("observed axis category differs from preregistration")
        _validate_contrast_type(
            contrast["contrast_type"],
            axes,
            same_physical_instance=same_physical_instance,
        )
        factor_axes_equal = not axes
        composite_equal = (
            first_env["runtime_equivalence_identity_sha256"]
            == second_env["runtime_equivalence_identity_sha256"]
        )
        if composite_equal != factor_axes_equal:
            raise ComputeAuditError(
                "runtime-equivalence composite disagrees with the seven factor axes"
            )
        metric_rows: list[dict[str, Any]] = []
        for metric_id in sorted(validated["metrics"]):
            metric = validated["metrics"][metric_id]
            first_value = scientific_results[first_id][metric_id]
            second_value = scientific_results[second_id][metric_id]
            absolute_difference = abs(second_value - first_value)
            absolute_tolerance = float.fromhex(metric["absolute_equivalence_tolerance_hex"])
            relative_tolerance = float.fromhex(metric["relative_equivalence_tolerance_hex"])
            tolerance = absolute_tolerance + relative_tolerance * max(
                abs(first_value), abs(second_value)
            )
            if not all(math.isfinite(value) for value in (absolute_difference, tolerance)):
                raise ComputeAuditError("metric sensitivity calculation became non-finite")
            equivalent = absolute_difference <= tolerance
            if metric["direction"] == "HIGHER_IS_BETTER":
                directional_shift = second_value - first_value
            else:
                directional_shift = first_value - second_value
            if not math.isfinite(directional_shift):
                raise ComputeAuditError("directional metric shift became non-finite")
            if equivalent:
                verdict = "EQUIVALENT"
            elif directional_shift > 0.0:
                verdict = "SECOND_MEMBER_FAVORED"
            elif directional_shift < 0.0:
                verdict = "FIRST_MEMBER_FAVORED"
            else:
                verdict = "NON_EQUIVALENT_NO_DIRECTION"
            if not equivalent:
                result_sensitivity_reasons.append(
                    f"RESULT_SENSITIVITY_TOLERANCE_EXCEEDED:{contrast_id}:{metric_id}"
                )
            metric_rows.append(
                {
                    "absolute_difference_hex": absolute_difference.hex(),
                    "direction": metric["direction"],
                    "directional_second_member_shift_hex": directional_shift.hex(),
                    "equivalence_tolerance_hex": tolerance.hex(),
                    "estimand": metric["estimand"],
                    "first_value_hex": first_value.hex(),
                    "metric_id": metric_id,
                    "second_value_hex": second_value.hex(),
                    "transformation": metric["transformation"],
                    "verdict": verdict,
                }
            )
        if len(axes) > 1 and not category.startswith("JOINT__"):
            raise ComputeAuditError("multi-axis contrast received a single-factor label")
        contrast_rows.append(
            {
                "changed_axes": axes,
                "contrast_family_id": contrast["contrast_family_id"],
                "contrast_id": contrast_id,
                "contrast_type": contrast["contrast_type"],
                "derived_axis_category": category,
                "host_instance_relationship": observed_host_relationship,
                "exact_compute_placement_equal": exact_placement_equal,
                "interpretation_scope": (
                    "HARDWARE_STACK_BUNDLE_ASSOCIATION_NOT_PURE_HARDWARE_CAUSAL_EFFECT"
                    if contrast["contrast_type"] == "CROSS_HOST_HARDWARE_STACK_BUNDLE"
                    else "ENGINEERING_ROBUSTNESS_ASSOCIATION"
                ),
                "launcher_placement_bytes_identical": (
                    first_evidence.launcher_placement_raw == second_evidence.launcher_placement_raw
                ),
                "member_execution_ids": [first_id, second_id],
                "metric_sensitivity": metric_rows,
                "scientific_payload_bytes_identical": True,
                "scientific_workload_bytes_identical": True,
                "execution_resource_firmware_class_equal": resource_firmware_class_equal,
                "execution_resource_hardware_class_equal": resource_hardware_class_equal,
            }
        )

    blockers = list(contract["formal_blockers"])
    if test_only_injected_verifier:
        blockers.append("TEST_ONLY_ENVIRONMENT_VERIFIER_INJECTION")
    if any_environment_not_formal:
        blockers.append("COMPUTE_ENVIRONMENT_RUNTIME_FORMAL_ADMISSION_UNAVAILABLE")
    if any_wall_clock:
        blockers.append("WALL_CLOCK_OS_EXCLUSIVITY_AUTHORITY_UNIMPLEMENTED")
        blockers.append("WALL_CLOCK_PERFORMANCE_CONTROLS_UNCLOSED")
    blockers = sorted(set(blockers))
    reason_codes = sorted(set(blockers + result_sensitivity_reasons))
    diagnostic_replay_authoritative = not test_only_injected_verifier
    report = {
        "analysis_id": validated["analysis_id"],
        "analysis_plan_sha256": validated["plan_sha256"],
        "compute_environment_contract_sha256": sha256_bytes(environment_contract_raw),
        "contrast_family_count": len(validated["contrast_family_ids"]),
        "contrast_classification": contrast_rows,
        "diagnostic_all_preregistered_equivalence_checks_passed": (
            diagnostic_replay_authoritative
            and not any_wall_clock
            and not bool(result_sensitivity_reasons)
        ),
        "diagnostic_design_and_environment_replay_pass": diagnostic_replay_authoritative,
        "diagnostic_engineering_qc_pass": False,
        "diagnostic_equal_work_performance_comparison_pass": False,
        "diagnostic_method_pair_environment_difference_in_differences_pass": False,
        "diagnostic_result_byte_sensitivity_replay_pass": diagnostic_replay_authoritative,
        "diagnostic_scientific_input_raw_binding_replay_pass": (diagnostic_replay_authoritative),
        "diagnostic_scope": (
            "DESIGN_ENVIRONMENT_AND_RESULT_BYTE_REPLAY"
            if diagnostic_replay_authoritative
            else "TEST_ONLY_NON_AUTHORITATIVE_INJECTED_ENVIRONMENT_VERIFIER"
        ),
        "diagnostic_wall_clock_performance_comparability_pass": False,
        "distinct_declared_scientific_unit_count": len(validated["distinct_unit_ids"]),
        "execution_count": len(validated["executions"]),
        "execution_order_receipt_sha256": sha256_bytes(execution_order_receipt_raw),
        "formal_engineering_qc_pass": False,
        "formal_result_sensitivity_admission": False,
        "order_receipt_declared_chronology_passed": True,
        "randomization_order_semantic_replay_passed": False,
        "preregistration_report_sha256": plan["preregistration_report_sha256"],
        "reason_codes": reason_codes,
        "replayed_executions": replayed,
        "result_sensitivity_contract_sha256": sha256_bytes(sensitivity_contract_raw),
        "schema_version": "RESULT_SENSITIVITY_REPORT-v0.3",
        "scientific_independence_established": False,
        "scientific_inference_supported": False,
        "seed_by_declared_unit_cell_count": len(validated["cells"]),
        "seed_count": len(validated["seed_ids"]),
        "seeds_counted_as_scientific_replicates": False,
        "upstream_compute_reason_codes": sorted(upstream_compute_reason_codes),
        "upstream_compute_evidence_reason_codes": upstream_evidence_reasons,
        "work_count_semantic_replay_implemented": False,
        "wall_clock_performance_comparability_evaluated": any_wall_clock,
        "execution_order_strategy": order_receipt["strategy"],
        "environment_verifier_mode": (
            "TEST_ONLY_INJECTED" if test_only_injected_verifier else "PRODUCTION_DEFAULT"
        ),
    }
    return report


def _read_evidence_catalog(path: Path) -> tuple[dict[str, ExecutionEvidence], bytes]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ComputeAuditError("cannot read evidence catalog") from exc
    catalog = load_json_bytes(raw, name="evidence catalog", require_canonical=True)
    require_exact_keys(catalog, {"executions", "schema_version"}, name="evidence catalog")
    if catalog["schema_version"] != "RESULT_SENSITIVITY_EVIDENCE_CATALOG-v0.3":
        raise ComputeAuditError("evidence-catalog schema differs")
    if type(catalog["executions"]) is not list:
        raise ComputeAuditError("evidence catalog executions must be a list")
    base = path.resolve().parent

    def read_relative(value: object, *, name: str) -> bytes:
        if type(value) is not str or not value or Path(value).is_absolute():
            raise ComputeAuditError(f"{name} must be a relative path")
        candidate = (base / value).resolve()
        try:
            candidate.relative_to(base)
        except ValueError as exc:
            raise ComputeAuditError(f"{name} escapes the evidence-catalog directory") from exc
        try:
            return candidate.read_bytes()
        except OSError as exc:
            raise ComputeAuditError(f"cannot read {name}") from exc

    evidence: dict[str, ExecutionEvidence] = {}
    for index, raw_entry in enumerate(catalog["executions"]):
        entry = require_exact_keys(
            raw_entry,
            {
                "execution_id",
                "launcher_placement_path",
                "post_path",
                "pre_path",
                "scientific_result_path",
                "scientific_workload_path",
                "semantic_result_manifest_path",
                "semantic_payload_manifest_path",
                "semantic_payload_paths",
                "wall_clock_sampler_executable_path",
                "wall_clock_sampler_path",
                "wall_clock_sampler_source_path",
                "work_count_receipt_path",
                "work_count_trace_path",
                "workload_path",
            },
            name=f"evidence catalog execution {index}",
        )
        execution_id = require_identifier(entry["execution_id"], name="catalog execution id")
        payload_paths = entry["semantic_payload_paths"]
        if type(payload_paths) is not dict or not payload_paths:
            raise ComputeAuditError("semantic payload paths must be a non-empty object")
        raw_payloads: dict[str, bytes] = {}
        for payload_id, payload_path in sorted(payload_paths.items()):
            require_identifier(payload_id, name="catalog payload id")
            raw_payloads[payload_id] = read_relative(
                payload_path, name=f"semantic payload {payload_id}"
            )
        wall_path = entry["wall_clock_sampler_path"]
        wall_source_path = entry["wall_clock_sampler_source_path"]
        wall_executable_path = entry["wall_clock_sampler_executable_path"]
        if any(
            value is not None and type(value) is not str
            for value in (wall_path, wall_source_path, wall_executable_path)
        ):
            raise ComputeAuditError("wall-clock evidence paths must be null or relative text")
        if (wall_path is None) != (wall_source_path is None) or (wall_path is None) != (
            wall_executable_path is None
        ):
            raise ComputeAuditError(
                "wall-clock sampler receipt/source/executable paths must be supplied together"
            )
        if execution_id in evidence:
            raise ComputeAuditError("duplicate catalog execution id")
        evidence[execution_id] = ExecutionEvidence(
            pre_raw=read_relative(entry["pre_path"], name="ENV_PRE receipt"),
            workload_raw=read_relative(entry["workload_path"], name="workload receipt"),
            post_raw=read_relative(entry["post_path"], name="ENV_POST receipt"),
            scientific_result_raw=read_relative(
                entry["scientific_result_path"], name="scientific result"
            ),
            semantic_result_manifest_raw=read_relative(
                entry["semantic_result_manifest_path"], name="semantic result manifest"
            ),
            scientific_workload_raw=read_relative(
                entry["scientific_workload_path"], name="scientific workload"
            ),
            semantic_payload_manifest_raw=read_relative(
                entry["semantic_payload_manifest_path"], name="semantic payload manifest"
            ),
            semantic_payload_raw_by_id=raw_payloads,
            launcher_placement_raw=read_relative(
                entry["launcher_placement_path"], name="launcher placement"
            ),
            work_count_receipt_raw=read_relative(
                entry["work_count_receipt_path"], name="work-count receipt"
            ),
            work_count_trace_raw=read_relative(
                entry["work_count_trace_path"], name="work-count trace"
            ),
            wall_clock_sampler_raw=(
                read_relative(wall_path, name="wall-clock sampler")
                if wall_path is not None
                else None
            ),
            wall_clock_sampler_source_raw=(
                read_relative(wall_source_path, name="wall-clock sampler source")
                if wall_source_path is not None
                else None
            ),
            wall_clock_sampler_executable_raw=(
                read_relative(wall_executable_path, name="wall-clock sampler executable")
                if wall_executable_path is not None
                else None
            ),
        )
    return evidence, raw


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Replay result-sensitivity engineering-QC v0.3 evidence"
    )
    parser.add_argument("--analysis-plan", type=Path, required=True)
    parser.add_argument("--evidence-catalog", type=Path, required=True)
    parser.add_argument("--execution-order-receipt", type=Path, required=True)
    parser.add_argument("--environment-contract", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        evidence, _ = _read_evidence_catalog(args.evidence_catalog)
        report = verify_analysis(
            analysis_plan_raw=args.analysis_plan.read_bytes(),
            evidence_by_execution=evidence,
            execution_order_receipt_raw=args.execution_order_receipt.read_bytes(),
            environment_contract_raw=args.environment_contract.read_bytes(),
        )
        write_exclusive(args.output, canonical_json_bytes(report))
    except (ComputeAuditError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0 if report["formal_result_sensitivity_admission"] else 3


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
