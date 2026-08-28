"""Strict raw replay for compute-environment identity evidence v0.3."""

from __future__ import annotations

import argparse
import copy
import re
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote import collect_compute_environment_v03 as collector
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_bool,
        require_exact_keys,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - direct CLI path
    import collect_compute_environment_v03 as collector
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_bool,
        require_exact_keys,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )


RECEIPT_KEYS = {
    "allocation_identity",
    "allocation_identity_sha256",
    "collection_time_utc",
    "contract_sha256",
    "evidence_mode",
    "factor_axes",
    "formal_admission",
    "formal_admission_blockers",
    "monotonic_ns",
    "phase",
    "phase_state",
    "physical_instance_identity",
    "physical_instance_identity_sha256",
    "process_identity",
    "process_identity_sha256",
    "process_nonce",
    "profile",
    "receipt_schema_version",
    "receipt_self_hash_semantics",
    "receipt_sha256",
    "run_id",
    "scientific_input_manifest_sha256",
    "runtime_equivalence_identity_material",
    "runtime_equivalence_identity_sha256",
    "workload_id",
    "workload_spec_sha256",
}
WORKLOAD_KEYS = {
    "checkpoint_input_manifest_sha256",
    "checkpoint_output_manifest_sha256",
    "contract_sha256",
    "exit_code",
    "formal_admission",
    "formal_admission_blockers",
    "observation_semantics",
    "post_receipt_sha256",
    "pre_receipt_sha256",
    "process_identity_sha256",
    "process_nonce",
    "result_manifest_sha256",
    "required_post_loaded_library_categories",
    "rng_post_sha256",
    "rng_pre_sha256",
    "run_id",
    "scientific_input_manifest_sha256",
    "workload_command_manifest_sha256",
    "workload_end_monotonic_ns",
    "workload_id",
    "workload_receipt_sha256",
    "workload_schema_version",
    "workload_spec_sha256",
    "workload_start_monotonic_ns",
}
PAIR_KEYS = {
    "allocation_identity_sha256",
    "comparison_values",
    "contract_sha256",
    "eligible",
    "evidence_completeness_reason_codes",
    "firmware_driver_identity_sha256",
    "formal_admission",
    "internal_consistency",
    "internal_consistency_reason_codes",
    "interpreter_runtime_identity_sha256",
    "numerical_policy_identity_sha256",
    "os_kernel_identity_sha256",
    "pair_schema_version",
    "pair_self_hash_semantics",
    "pair_sha256",
    "physical_hardware_identity_sha256",
    "physical_instance_identity_sha256",
    "post_receipt_sha256",
    "pre_receipt_sha256",
    "process_identity_sha256",
    "process_nonce",
    "raw_replay_complete",
    "reason_codes",
    "run_id",
    "scientific_input_manifest_sha256",
    "runtime_equivalence_identity_sha256",
    "scientific_libraries_identity_sha256",
    "sumo_traci_runtime_identity_sha256",
    "workload_end_monotonic_ns",
    "workload_exposed_firmware_class_identity_sha256",
    "workload_exposed_resource_class_identity_sha256",
    "workload_id",
    "workload_receipt_sha256",
    "workload_start_monotonic_ns",
    "workload_spec_sha256",
}


def _load_contract(
    *,
    contract: dict[str, Any] | None,
    contract_raw: bytes | None,
    contract_path: Path,
) -> tuple[dict[str, Any], bytes]:
    if (contract is None) != (contract_raw is None):
        raise TypeError("contract and contract_raw must be supplied together")
    if contract is None or contract_raw is None:
        return collector.load_authoritative_contract(contract_path)
    collector._validate_contract(contract, contract_raw)
    return contract, contract_raw


def _require_nullable_sha256(value: object, *, name: str) -> str | None:
    if value is None:
        return None
    return require_sha256(value, name=name)


def _validate_self_hash(value: dict[str, Any], field: str, *, name: str) -> None:
    claimed = require_sha256(value[field], name=f"{name} {field}")
    material = dict(value)
    material.pop(field)
    if sha256_value(material) != claimed:
        raise ComputeAuditError(f"{name} self-hash mismatch")


def _validate_utc(value: object, *, name: str) -> None:
    if type(value) is not str or not value.endswith("Z"):
        raise ComputeAuditError(f"{name} must be canonical whole-second UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ComputeAuditError(f"{name} is not ISO-8601 UTC") from exc
    if parsed.tzinfo != UTC or parsed.microsecond or parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise ComputeAuditError(f"{name} must be canonical whole-second UTC")


def _validate_axis(value: object, *, name: str) -> dict[str, Any]:
    axis = require_exact_keys(value, {"evidence", "identity_sha256"}, name=name)
    if type(axis["evidence"]) is not dict:
        raise ComputeAuditError(f"{name}.evidence must be an object")
    require_sha256(axis["identity_sha256"], name=f"{name} identity SHA-256")
    if sha256_value(axis["evidence"]) != axis["identity_sha256"]:
        raise ComputeAuditError(f"{name} identity hash mismatch")
    return axis


def _validate_path_record(value: object, *, name: str) -> None:
    record = require_exact_keys(
        value,
        {"exists", "kind", "position", "resolved_path_sha256"},
        name=name,
    )
    require_bool(record["exists"], name=f"{name}.exists")
    require_int(record["position"], name=f"{name}.position", minimum=0)
    require_sha256(record["resolved_path_sha256"], name=f"{name}.resolved_path_sha256")
    if record["kind"] not in {"directory", "file", "missing", "unresolvable"}:
        raise ComputeAuditError(f"{name}.kind is unsupported")


def _validate_path_environment(value: object) -> None:
    environment = require_exact_keys(
        value,
        {"environment", "raw_paths_retained", "sys_path", "sys_path_sha256"},
        name="interpreter path environment",
    )
    if environment["raw_paths_retained"] is not False:
        raise ComputeAuditError("raw interpreter paths are forbidden")
    if set(environment["environment"]) != {"LD_LIBRARY_PATH", "PYTHONPATH"}:
        raise ComputeAuditError("path-environment variables differ from v0.3")
    for variable, item in environment["environment"].items():
        item = require_exact_keys(
            item,
            {
                "component_count",
                "ordered_components",
                "value_present",
                "value_sha256",
            },
            name=f"{variable} path identity",
        )
        require_bool(item["value_present"], name=f"{variable}.value_present")
        _require_nullable_sha256(item["value_sha256"], name=f"{variable}.value_sha256")
        if type(item["ordered_components"]) is not list:
            raise ComputeAuditError(f"{variable}.ordered_components must be a list")
        if item["component_count"] != len(item["ordered_components"]):
            raise ComputeAuditError(f"{variable} component count mismatch")
        for position, record in enumerate(item["ordered_components"]):
            _validate_path_record(record, name=f"{variable} component {position}")
            if record["position"] != position:
                raise ComputeAuditError(f"{variable} component positions are not ordered")
    if type(environment["sys_path"]) is not list:
        raise ComputeAuditError("sys.path identity must be a list")
    for position, record in enumerate(environment["sys_path"]):
        _validate_path_record(record, name=f"sys.path component {position}")
        if record["position"] != position:
            raise ComputeAuditError("sys.path component positions are not ordered")
    require_sha256(environment["sys_path_sha256"], name="sys.path SHA-256")
    if sha256_value(environment["sys_path"]) != environment["sys_path_sha256"]:
        raise ComputeAuditError("sys.path identity hash mismatch")


def _validate_import_record(value: object, *, expected_module: str) -> None:
    record = require_exact_keys(
        value,
        {
            "available",
            "error_message_sha256",
            "error_type",
            "module",
            "origin_file_name",
            "origin_file_sha256",
            "origin_path_sha256",
            "package_version",
        },
        name=f"{expected_module} import record",
    )
    if record["module"] != expected_module:
        raise ComputeAuditError("import record module changed")
    require_bool(record["available"], name=f"{expected_module}.available")
    for field in (
        "error_message_sha256",
        "origin_file_sha256",
        "origin_path_sha256",
    ):
        _require_nullable_sha256(record[field], name=f"{expected_module}.{field}")
    if record["available"] and record["error_type"] is not None:
        raise ComputeAuditError("available import cannot retain an error type")
    if not record["available"] and record["error_type"] is None:
        raise ComputeAuditError("unavailable import requires a sanitized error type")


def _validate_interpreter_axis(axis: Mapping[str, Any]) -> None:
    interpreter = require_exact_keys(
        axis["evidence"],
        {
            "abi_tag",
            "base_prefix_sha256",
            "byte_order",
            "executable_sha256",
            "implementation",
            "major_minor",
            "path_environment",
            "pointer_bits",
            "prefix_sha256",
            "version",
        },
        name="interpreter runtime identity",
    )
    for field in ("base_prefix_sha256", "executable_sha256", "prefix_sha256"):
        require_sha256(interpreter[field], name=f"interpreter {field}")
    if interpreter["byte_order"] not in {"big", "little"}:
        raise ComputeAuditError("interpreter byte order is unsupported")
    if interpreter["implementation"] != "CPython":
        raise ComputeAuditError("v0.3 interpreter runtime must be CPython")
    if interpreter["pointer_bits"] not in {32, 64}:
        raise ComputeAuditError("interpreter pointer width is unsupported")
    for field in ("abi_tag", "major_minor", "version"):
        if type(interpreter[field]) is not str or not interpreter[field]:
            raise ComputeAuditError("interpreter version/ABI identity is incomplete")
    _validate_path_environment(interpreter["path_environment"])


def _validate_sumo_traci_axis(axis: Mapping[str, Any]) -> None:
    sumo_traci = require_exact_keys(
        axis["evidence"],
        {"sumo", "sumolib", "traci"},
        name="SUMO/TraCI runtime",
    )
    _validate_import_record(sumo_traci["sumolib"], expected_module="sumolib")
    _validate_import_record(sumo_traci["traci"], expected_module="traci")
    sumo = sumo_traci["sumo"]
    if type(sumo) is not dict:
        raise ComputeAuditError("SUMO runtime must be an object")
    require_exact_keys(
        sumo,
        {
            "binary_path_sha256",
            "binary_sha256",
            "exit_code",
            "failure_type",
            "first_line_sha256",
            "header_count",
            "semantic_version",
            "stderr_empty",
            "stderr_sha256",
            "stdout_sha256",
            "sumolib",
            "traci",
        },
        name="SUMO runtime",
    )
    for field in (
        "binary_path_sha256",
        "binary_sha256",
        "first_line_sha256",
    ):
        _require_nullable_sha256(sumo[field], name=f"SUMO {field}")
    require_sha256(sumo["stderr_sha256"], name="SUMO stderr SHA-256")
    require_sha256(sumo["stdout_sha256"], name="SUMO stdout SHA-256")
    require_bool(sumo["stderr_empty"], name="SUMO stderr-empty flag")
    require_int(sumo["header_count"], name="SUMO header count", minimum=0)
    if sumo["semantic_version"] is not None and (
        type(sumo["semantic_version"]) is not str
        or re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", sumo["semantic_version"]) is None
    ):
        raise ComputeAuditError("SUMO semantic version is malformed")
    if sumo["semantic_version"] is not None and not (
        sumo["exit_code"] == 0
        and sumo["header_count"] == 1
        and sumo["stderr_empty"]
        and sumo["binary_sha256"] is not None
        and sumo["binary_path_sha256"] is not None
    ):
        raise ComputeAuditError("SUMO semantic version lacks complete probe evidence")
    if sumo.get("sumolib") != sumo_traci["sumolib"] or sumo.get("traci") != sumo_traci["traci"]:
        raise ComputeAuditError("SUMO runtime import bindings differ from axis imports")


def _validate_loaded_libraries(
    axis: Mapping[str, Any],
    *,
    profile: str,
    phase: str,
    contract: Mapping[str, Any],
    platform_family: str,
    required_post_categories: Sequence[str] | None = None,
) -> list[str]:
    evidence = axis["evidence"]
    if type(evidence) is not dict:
        raise ComputeAuditError("scientific-library axis evidence must be an object")
    required_top = {
        "actual_loaded_dynamic_libraries",
        "blas_dispatch",
        "packages",
        "threadpool_runtime",
    }
    require_exact_keys(evidence, required_top, name="scientific-library axis evidence")
    blas = require_exact_keys(
        evidence["blas_dispatch"],
        {
            "error_message_sha256",
            "error_type",
            "numpy_available",
            "probe_completed",
            "show_config_sha256",
            "show_runtime_sha256",
        },
        name="BLAS dispatch evidence",
    )
    require_bool(blas["numpy_available"], name="BLAS NumPy availability")
    require_bool(blas["probe_completed"], name="BLAS dispatch probe completion")
    for field in (
        "error_message_sha256",
        "show_config_sha256",
        "show_runtime_sha256",
    ):
        _require_nullable_sha256(blas[field], name=f"BLAS {field}")
    packages = evidence["packages"]
    if type(packages) is not list or len(packages) != len(collector.SCIENTIFIC_IMPORTS):
        raise ComputeAuditError("scientific package record count differs from v0.3")
    for expected, record in zip(collector.SCIENTIFIC_IMPORTS, packages, strict=True):
        _validate_import_record(record, expected_module=expected)
    loaded = require_exact_keys(
        evidence["actual_loaded_dynamic_libraries"],
        {
            "category_counts",
            "probe_method",
            "probe_ok",
            "records",
            "records_sha256",
            "unhashed_mapping_count",
        },
        name="actual loaded dynamic libraries",
    )
    require_bool(loaded["probe_ok"], name="loaded-library probe_ok")
    expected_probe_method = {
        "LINUX": "PROC_SELF_MAPS",
        "WINDOWS": "WINDOWS_ENUM_PROCESS_MODULES",
        "OTHER": "UNAVAILABLE",
    }.get(platform_family)
    if expected_probe_method is None or loaded["probe_method"] != expected_probe_method:
        raise ComputeAuditError(
            "loaded-library probe method differs from implemented platform probe"
        )
    if type(loaded["records"]) is not list:
        raise ComputeAuditError("loaded-library records must be a list")
    if loaded["records"] != sorted(loaded["records"], key=canonical_json_bytes):
        raise ComputeAuditError("loaded-library records are not canonical-order sorted")
    counts: dict[str, int] = {name: 0 for name in loaded["category_counts"]}
    if set(counts) != set(collector.LOADED_LIBRARY_CATEGORIES):
        raise ComputeAuditError("loaded-library category closure differs from v0.3")
    for index, record in enumerate(loaded["records"]):
        require_exact_keys(
            record,
            {"categories", "file_name", "file_sha256", "resolved_path_sha256"},
            name=f"loaded-library record {index}",
        )
        if type(record["file_name"]) is not str or not record["file_name"]:
            raise ComputeAuditError("loaded-library file name is missing")
        _require_nullable_sha256(record["file_sha256"], name="loaded-library file SHA-256")
        require_sha256(record["resolved_path_sha256"], name="loaded-library path SHA-256")
        if type(record["categories"]) is not list or record["categories"] != sorted(
            set(record["categories"])
        ):
            raise ComputeAuditError("loaded-library categories must be sorted and unique")
        derived_categories = collector._library_categories(record["file_name"])
        if record["categories"] != derived_categories:
            raise ComputeAuditError("loaded-library categories differ from file-name derivation")
        for category in record["categories"]:
            if category not in counts:
                raise ComputeAuditError("loaded-library category is not declared")
            counts[category] += 1
    if counts != loaded["category_counts"]:
        raise ComputeAuditError("loaded-library category counts mismatch")
    require_sha256(loaded["records_sha256"], name="loaded-library records SHA-256")
    if sha256_value(loaded["records"]) != loaded["records_sha256"]:
        raise ComputeAuditError("loaded-library record-set hash mismatch")
    unhashed = sum(record["file_sha256"] is None for record in loaded["records"])
    if loaded["unhashed_mapping_count"] != unhashed:
        raise ComputeAuditError("unhashed loaded-library count mismatch")
    reasons = []
    expected_probe_ok = bool(expected_probe_method != "UNAVAILABLE" and loaded["records"])
    if loaded["probe_ok"] is not expected_probe_ok:
        raise ComputeAuditError("loaded-library probe completeness claim is inconsistent")
    if not loaded["probe_ok"]:
        reasons.append("ACTUAL_LOADED_LIBRARY_MAPPING_UNAVAILABLE")
    if unhashed:
        reasons.append("LOADED_LIBRARY_FILE_HASH_INCOMPLETE")
    threadpool = require_exact_keys(
        evidence["threadpool_runtime"],
        {
            "error_message_sha256",
            "error_type",
            "probe_ok",
            "records",
            "records_sha256",
        },
        name="threadpool runtime evidence",
    )
    require_bool(threadpool["probe_ok"], name="threadpool probe_ok")
    _require_nullable_sha256(threadpool["error_message_sha256"], name="threadpool error SHA-256")
    if type(threadpool["records"]) is not list:
        raise ComputeAuditError("threadpool runtime records must be a list")
    require_sha256(threadpool["records_sha256"], name="threadpool records SHA-256")
    if sha256_value(threadpool["records"]) != threadpool["records_sha256"]:
        raise ComputeAuditError("threadpool record-set hash mismatch")
    if not threadpool["probe_ok"]:
        reasons.append("THREADPOOL_RUNTIME_PROBE_INCOMPLETE")
    profile_contract = contract["profiles"][profile]
    if phase == "ENV_PRE":
        required_categories = profile_contract["required_pre_loaded_library_categories"]
    elif phase == "ENV_POST":
        required_categories = list(
            required_post_categories
            if required_post_categories is not None
            else profile_contract["default_required_post_loaded_library_categories"]
        )
    else:
        raise ComputeAuditError("loaded-library validation phase is unsupported")
    for category in required_categories:
        if counts.get(category, 0) < 1:
            reasons.append(f"REQUIRED_LOADED_LIBRARY_CATEGORY_MISSING_{category.upper()}")
    torch_record = packages[collector.SCIENTIFIC_IMPORTS.index("torch")]
    if contract["profiles"][profile]["torch_required"] and not torch_record["available"]:
        reasons.append("TORCH_RUNTIME_UNAVAILABLE")
    return reasons


def _validate_numeric_environment_record(value: object, *, name: str) -> None:
    record = require_exact_keys(
        value,
        {
            "explicit_empty",
            "integer_value",
            "present",
            "safe_exact_value",
            "value_sha256",
        },
        name=name,
    )
    require_bool(record["explicit_empty"], name=f"{name}.explicit_empty")
    require_bool(record["present"], name=f"{name}.present")
    _require_nullable_sha256(record["value_sha256"], name=f"{name}.value_sha256")
    if record["integer_value"] is not None:
        require_int(record["integer_value"], name=f"{name}.integer_value", minimum=0)
    if record["safe_exact_value"] is not None and (
        type(record["safe_exact_value"]) is not str
        or re.fullmatch(r"(?:0|1|FALSE|TRUE|:[0-9]+:[0-9]+)", record["safe_exact_value"]) is None
    ):
        raise ComputeAuditError(f"{name}.safe_exact_value is unsafe")
    if not record["present"] and any(
        record[field] is not None for field in ("integer_value", "safe_exact_value", "value_sha256")
    ):
        raise ComputeAuditError(f"{name} absent value has retained content")
    if record["explicit_empty"] and not record["present"]:
        raise ComputeAuditError(f"{name} empty value must be present")


def _validate_cuda_visible_devices_semantics(value: object) -> dict[str, Any]:
    semantics = require_exact_keys(
        value,
        {
            "explicit_empty",
            "instance_token_hashes_retained",
            "ordered_token_semantics",
            "present",
            "selection_policy",
            "semantics_sha256",
            "token_count",
        },
        name="CUDA-visible-device numerical semantics",
    )
    require_bool(semantics["explicit_empty"], name="CUDA visibility explicit_empty")
    require_bool(semantics["present"], name="CUDA visibility present")
    if semantics["instance_token_hashes_retained"] is not False:
        raise ComputeAuditError("CUDA instance token hashes must not enter numerical identity")
    require_int(semantics["token_count"], name="CUDA visible token count", minimum=0)
    records = semantics["ordered_token_semantics"]
    if type(records) is not list or len(records) != semantics["token_count"]:
        raise ComputeAuditError("CUDA visible token semantic count mismatch")
    kinds = []
    for position, raw_record in enumerate(records):
        record = require_exact_keys(
            raw_record,
            {
                "inventory_match",
                "kind",
                "ordinal_value",
                "position",
            },
            name=f"CUDA visible token semantic {position}",
        )
        if record["position"] != position:
            raise ComputeAuditError("CUDA visible token semantic positions are not contiguous")
        if record["kind"] not in {"GPU_UUID", "MIG_UUID", "ORDINAL", "OTHER"}:
            raise ComputeAuditError("CUDA visible token kind is unsupported")
        kinds.append(record["kind"])
        require_bool(record["inventory_match"], name="CUDA token inventory_match")
        if record["kind"] == "ORDINAL":
            require_int(record["ordinal_value"], name="CUDA ordinal token", minimum=0)
        elif record["ordinal_value"] is not None:
            raise ComputeAuditError("non-ordinal CUDA token retained an ordinal value")
    if not semantics["present"]:
        expected_policy = "UNSET"
        if semantics["explicit_empty"] or records:
            raise ComputeAuditError("absent CUDA visibility retained token semantics")
    elif semantics["explicit_empty"]:
        expected_policy = "EXPLICIT_EMPTY"
        if records:
            raise ComputeAuditError("explicit-empty CUDA visibility retained token semantics")
    else:
        if not records:
            raise ComputeAuditError("present CUDA visibility lacks a token semantic")
        expected_policy = "ORDERED_" + "_".join(kinds)
    if semantics["selection_policy"] != expected_policy:
        raise ComputeAuditError("CUDA visibility selection policy is inconsistent")
    require_sha256(semantics["semantics_sha256"], name="CUDA visibility semantics SHA-256")
    body = {key: item for key, item in semantics.items() if key != "semantics_sha256"}
    if sha256_value(body) != semantics["semantics_sha256"]:
        raise ComputeAuditError("CUDA visibility semantic hash mismatch")
    return semantics


def _validate_numerical_axis(axis: Mapping[str, Any]) -> None:
    evidence = axis["evidence"]
    require_exact_keys(
        evidence,
        {
            "cuda_visible_devices_semantics",
            "numpy",
            "python_hash_seed",
            "seed_application_attestation_implemented",
            "seed_registry_sha256",
            "thread_environment",
            "torch",
        },
        name="numerical-policy axis evidence",
    )
    if evidence["seed_application_attestation_implemented"] is not False:
        raise ComputeAuditError("v0.3 cannot claim seed-application attestation")
    _validate_cuda_visible_devices_semantics(evidence["cuda_visible_devices_semantics"])
    require_sha256(evidence["seed_registry_sha256"], name="seed registry SHA-256")
    _validate_numeric_environment_record(evidence["python_hash_seed"], name="PYTHONHASHSEED")
    if set(evidence["thread_environment"]) != set(collector.THREAD_ENVIRONMENT):
        raise ComputeAuditError("numeric environment closure differs from v0.3")
    for name, record in evidence["thread_environment"].items():
        _validate_numeric_environment_record(record, name=name)
    torch = evidence["torch"]
    require_exact_keys(
        torch,
        {
            "available",
            "build",
            "compile_policy",
            "determinism",
            "dtype_policy",
            "thread_policy",
        },
        name="PyTorch numerical identity",
    )
    require_bool(torch["available"], name="torch.available")
    if torch["available"]:
        require_exact_keys(
            torch["build"],
            {
                "cuda_version",
                "cudnn_version",
                "git_version",
                "nccl_version",
                "torch_version",
            },
            name="PyTorch build identity",
        )
        compile_policy = torch.get("compile_policy")
        require_exact_keys(
            compile_policy,
            {
                "actual_workload_compile_invocations_observed",
                "backend",
                "configuration",
                "configuration_sha256",
                "dynamic",
                "execution_binding_implemented",
                "fullgraph",
                "options_sha256",
            },
            name="PyTorch compile policy",
        )
        if compile_policy["actual_workload_compile_invocations_observed"] is not False:
            raise ComputeAuditError("v0.3 cannot claim observed workload compilation")
        if compile_policy.get("execution_binding_implemented") is not False:
            raise ComputeAuditError("v0.3 cannot claim PyTorch compile execution binding")
        configuration = compile_policy.get("configuration")
        require_exact_keys(
            configuration,
            {
                "dynamo_assume_static_by_default",
                "dynamo_dynamic_shapes",
                "dynamo_suppress_errors",
                "inductor_max_autotune",
                "inductor_triton_cudagraphs",
                "torch_environment",
                "torch_environment_sha256",
            },
            name="PyTorch compile configuration",
        )
        if set(configuration.get("torch_environment", {})) != set(collector.TORCH_ENVIRONMENT):
            raise ComputeAuditError("PyTorch/NCCL environment closure differs from v0.3")
        for name, record in configuration["torch_environment"].items():
            _validate_numeric_environment_record(record, name=name)
        require_sha256(
            configuration.get("torch_environment_sha256"),
            name="PyTorch environment SHA-256",
        )
        if (
            sha256_value(configuration["torch_environment"])
            != configuration["torch_environment_sha256"]
        ):
            raise ComputeAuditError("PyTorch environment hash mismatch")
        require_sha256(
            compile_policy.get("configuration_sha256"),
            name="PyTorch compile configuration SHA-256",
        )
        if sha256_value(configuration) != compile_policy["configuration_sha256"]:
            raise ComputeAuditError("PyTorch compile configuration hash mismatch")
        determinism = require_exact_keys(
            torch["determinism"],
            {
                "algorithms_enabled",
                "algorithms_warn_only",
                "cudnn_benchmark",
                "cudnn_deterministic",
                "debug_mode",
            },
            name="PyTorch determinism identity",
        )
        require_bool(
            determinism["algorithms_enabled"],
            name="PyTorch deterministic algorithms state",
        )
        dtype = require_exact_keys(
            torch["dtype_policy"],
            {
                "amp_active",
                "cudnn_allow_tf32",
                "default_device",
                "default_dtype",
                "float32_matmul_precision",
                "matmul_allow_tf32",
            },
            name="PyTorch dtype policy",
        )
        require_bool(dtype["amp_active"], name="PyTorch AMP state")
        if dtype["default_device"] is None or dtype["default_dtype"] is None:
            raise ComputeAuditError("PyTorch default device/dtype readback is incomplete")
        threads = require_exact_keys(
            torch["thread_policy"],
            {"inter_op_threads", "intra_op_threads"},
            name="PyTorch thread policy",
        )
        require_int(threads["inter_op_threads"], name="PyTorch inter-op threads", minimum=1)
        require_int(threads["intra_op_threads"], name="PyTorch intra-op threads", minimum=1)
    elif any(
        torch[field] is not None
        for field in (
            "build",
            "compile_policy",
            "determinism",
            "dtype_policy",
            "thread_policy",
        )
    ):
        raise ComputeAuditError("unavailable PyTorch runtime retained partial identity")


def _validate_hardware_firmware_os_axes(axes: Mapping[str, Mapping[str, Any]]) -> None:
    hardware = require_exact_keys(
        axes["physical_hardware"]["evidence"],
        {"cpu", "gpu", "numa", "workload_exposed_resources"},
        name="physical-hardware axis evidence",
    )
    cpu = require_exact_keys(
        hardware["cpu"],
        {
            "architecture",
            "family",
            "flags",
            "logical_cpu_count",
            "model",
            "model_name",
            "sockets",
            "stepping",
            "threads_per_core",
            "vendor",
        },
        name="CPU hardware identity",
    )
    if not all(type(cpu[field]) is str and cpu[field] for field in ("architecture", "model_name")):
        raise ComputeAuditError("CPU architecture/model identity is incomplete")
    if type(cpu["flags"]) is not list or cpu["flags"] != sorted(set(cpu["flags"])):
        raise ComputeAuditError("CPU flags must be sorted and unique")
    if not all(type(flag) is str and flag for flag in cpu["flags"]):
        raise ComputeAuditError("CPU flag identity is malformed")
    if cpu["logical_cpu_count"] is not None:
        require_int(cpu["logical_cpu_count"], name="hardware logical CPU count", minimum=1)
    for field in ("family", "model", "sockets", "stepping", "threads_per_core", "vendor"):
        if cpu[field] is not None and type(cpu[field]) is not str:
            raise ComputeAuditError("CPU hardware metadata has an unsupported type")
    gpu = require_exact_keys(
        hardware["gpu"],
        {"count", "device_classes", "probe_ok"},
        name="GPU hardware identity",
    )
    require_int(gpu["count"], name="GPU hardware count", minimum=0)
    require_bool(gpu["probe_ok"], name="GPU hardware probe_ok")
    if not gpu["probe_ok"] and gpu["count"]:
        raise ComputeAuditError("failed GPU probe retained hardware classes")
    if type(gpu["device_classes"]) is not list or gpu["device_classes"] != sorted(
        gpu["device_classes"], key=canonical_json_bytes
    ):
        raise ComputeAuditError("GPU hardware classes must be canonical-order sorted")
    multiplicity = 0
    for position, raw_device_class in enumerate(gpu["device_classes"]):
        device_class = require_exact_keys(
            raw_device_class,
            {"compute_capability", "memory_total_mib", "multiplicity", "name"},
            name=f"GPU hardware class {position}",
        )
        require_int(
            device_class["memory_total_mib"],
            name=f"GPU hardware class {position} memory",
            minimum=1,
        )
        require_int(
            device_class["multiplicity"],
            name=f"GPU hardware class {position} multiplicity",
            minimum=1,
        )
        if not all(
            type(device_class[field]) is str and bool(device_class[field])
            for field in ("compute_capability", "name")
        ):
            raise ComputeAuditError("GPU hardware class identity is incomplete")
        multiplicity += device_class["multiplicity"]
    if multiplicity != gpu["count"]:
        raise ComputeAuditError("GPU hardware class multiplicity/count mismatch")
    numa = require_exact_keys(
        hardware["numa"],
        {
            "logical_processor_count",
            "logical_processors_per_core_counts",
            "logical_processors_per_node_counts",
            "logical_processors_per_socket_counts",
            "numa_node_count",
            "physical_core_count",
            "probe_ok",
            "socket_count",
            "topology_class_sha256",
        },
        name="NUMA hardware class",
    )
    require_bool(numa["probe_ok"], name="NUMA class probe_ok")
    for field in (
        "logical_processors_per_core_counts",
        "logical_processors_per_node_counts",
        "logical_processors_per_socket_counts",
    ):
        values = numa[field]
        if type(values) is not list or values != sorted(values):
            raise ComputeAuditError("NUMA cardinality class must be sorted")
        for count in values:
            require_int(count, name=f"NUMA {field} value", minimum=1)
    for field in (
        "logical_processor_count",
        "numa_node_count",
        "physical_core_count",
        "socket_count",
    ):
        if numa[field] is not None:
            require_int(numa[field], name=f"NUMA {field}", minimum=1)
    numa_body = {key: value for key, value in numa.items() if key != "topology_class_sha256"}
    require_sha256(numa["topology_class_sha256"], name="NUMA topology-class SHA-256")
    if sha256_value(numa_body) != numa["topology_class_sha256"]:
        raise ComputeAuditError("NUMA topology-class hash mismatch")
    if numa["probe_ok"] and numa["logical_processor_count"] != cpu["logical_cpu_count"]:
        raise ComputeAuditError("NUMA and CPU logical-processor counts differ")
    if not numa["probe_ok"] and any(
        numa[field] is not None
        for field in (
            "logical_processor_count",
            "numa_node_count",
            "physical_core_count",
            "socket_count",
        )
    ):
        raise ComputeAuditError("failed NUMA probe retained topology counts")
    exposed = require_exact_keys(
        hardware["workload_exposed_resources"],
        {
            "cpu_allocation_class",
            "cpu_topology_class",
            "memory_capacity_class",
            "profile",
            "selected_gpu",
        },
        name="workload-exposed hardware class",
    )
    cpu_allocation = require_exact_keys(
        exposed["cpu_allocation_class"],
        {
            "cgroup_cpuset_logical_cpu_count",
            "cgroup_memory_node_count",
            "platform_family",
            "process_affinity_logical_cpu_count",
            "status_allowed_logical_cpu_count",
            "status_allowed_memory_node_count",
            "windows_cpu_set_count",
            "windows_process_group_count",
        },
        name="workload-exposed CPU/NUMA class",
    )
    for field, value in cpu_allocation.items():
        if field == "platform_family":
            if value not in {"LINUX", "WINDOWS", "OTHER"}:
                raise ComputeAuditError("workload-exposed CPU platform is unsupported")
        elif value is not None:
            require_int(value, name=f"workload-exposed CPU {field}", minimum=1)
    cpu_topology_class = require_exact_keys(
        exposed["cpu_topology_class"],
        {
            "complete",
            "logical_processors_per_core_counts",
            "per_numa_logical_and_core_counts",
            "per_socket_logical_and_core_counts",
            "selected_logical_processor_count",
            "selected_numa_node_count",
            "selected_physical_core_count",
            "selected_socket_count",
            "smt_active",
            "smt_control",
        },
        name="workload-exposed CPU topology class",
    )
    require_bool(cpu_topology_class["complete"], name="CPU topology class completeness")
    for field in (
        "selected_logical_processor_count",
        "selected_numa_node_count",
        "selected_physical_core_count",
        "selected_socket_count",
    ):
        if cpu_topology_class[field] is not None:
            require_int(cpu_topology_class[field], name=f"CPU topology {field}", minimum=1)
    if cpu_topology_class["smt_active"] is not None:
        require_int(cpu_topology_class["smt_active"], name="CPU SMT active", minimum=0)
        if cpu_topology_class["smt_active"] not in {0, 1}:
            raise ComputeAuditError("CPU SMT active must be zero or one")
    if cpu_topology_class["smt_control"] is not None and (
        type(cpu_topology_class["smt_control"]) is not str or not cpu_topology_class["smt_control"]
    ):
        raise ComputeAuditError("CPU SMT control class is malformed")
    core_counts = cpu_topology_class["logical_processors_per_core_counts"]
    if type(core_counts) is not list or core_counts != sorted(core_counts):
        raise ComputeAuditError("per-core logical-processor counts must be sorted")
    for count in core_counts:
        require_int(count, name="per-core logical-processor count", minimum=1)
    for field in (
        "per_numa_logical_and_core_counts",
        "per_socket_logical_and_core_counts",
    ):
        placements = cpu_topology_class[field]
        if type(placements) is not list or placements != sorted(
            placements, key=canonical_json_bytes
        ):
            raise ComputeAuditError("CPU placement classes must be canonical-order sorted")
        for position, placement in enumerate(placements):
            placement = require_exact_keys(
                placement,
                {"logical_processor_count", "physical_core_count"},
                name=f"CPU {field} class {position}",
            )
            require_int(
                placement["logical_processor_count"],
                name=f"CPU {field} logical count",
                minimum=1,
            )
            require_int(
                placement["physical_core_count"],
                name=f"CPU {field} core count",
                minimum=1,
            )
    memory_class = require_exact_keys(
        exposed["memory_capacity_class"],
        {
            "allowed_memory_node_capacity_bytes",
            "allowed_memory_node_count",
            "allowed_memory_node_total_bytes",
            "complete",
            "memory_high",
            "memory_max",
            "memory_swap_max",
        },
        name="workload-exposed memory capacity class",
    )
    require_bool(memory_class["complete"], name="memory capacity class completeness")
    capacities = memory_class["allowed_memory_node_capacity_bytes"]
    if type(capacities) is not list or capacities != sorted(capacities):
        raise ComputeAuditError("memory-node capacity class must be sorted")
    for capacity in capacities:
        require_int(capacity, name="memory-node capacity", minimum=1)
    for field in ("allowed_memory_node_count", "allowed_memory_node_total_bytes"):
        if memory_class[field] is not None:
            require_int(memory_class[field], name=f"memory capacity {field}", minimum=1)
    for field in ("memory_high", "memory_max", "memory_swap_max"):
        limit = require_exact_keys(
            memory_class[field], {"bytes", "kind"}, name=f"cgroup {field} class"
        )
        if limit["kind"] not in {"FINITE", "UNAVAILABLE", "UNLIMITED"}:
            raise ComputeAuditError("cgroup memory-limit class is unsupported")
        if limit["kind"] == "FINITE":
            require_int(limit["bytes"], name=f"cgroup {field} bytes", minimum=0)
        elif limit["bytes"] is not None:
            raise ComputeAuditError("non-finite cgroup memory limit retained byte value")
    if exposed["profile"] not in {"STRICT_CPU_REF", "STRICT_GPU_REF"}:
        raise ComputeAuditError("workload-exposed hardware profile is unsupported")
    if exposed["selected_gpu"] is not None:
        selected_class = require_exact_keys(
            exposed["selected_gpu"],
            {"compute_capability", "name", "total_memory_bytes"},
            name="workload-exposed selected GPU class",
        )
        if not all(
            type(selected_class[field]) is str and selected_class[field]
            for field in ("compute_capability", "name")
        ):
            raise ComputeAuditError("selected GPU hardware class is incomplete")
        require_int(
            selected_class["total_memory_bytes"],
            name="selected GPU total memory bytes",
            minimum=1,
        )
    firmware = require_exact_keys(
        axes["firmware_driver"]["evidence"],
        {
            "bios_date_sha256",
            "bios_vendor_sha256",
            "bios_version_sha256",
            "cpu_microcode",
            "gpu_driver_and_vbios",
            "nvidia_probe_ok",
            "workload_exposed_firmware",
        },
        name="firmware/driver identity",
    )
    for field in ("bios_date_sha256", "bios_vendor_sha256", "bios_version_sha256"):
        _require_nullable_sha256(firmware[field], name=f"firmware {field}")
    require_bool(firmware["nvidia_probe_ok"], name="NVIDIA firmware probe_ok")
    if firmware["cpu_microcode"] is not None and type(firmware["cpu_microcode"]) is not str:
        raise ComputeAuditError("CPU microcode identity has an unsupported type")
    if type(firmware["gpu_driver_and_vbios"]) is not list:
        raise ComputeAuditError("GPU firmware/driver identity must be a list")
    if firmware["gpu_driver_and_vbios"] != sorted(
        firmware["gpu_driver_and_vbios"], key=canonical_json_bytes
    ):
        raise ComputeAuditError("GPU firmware classes must be canonical-order sorted")
    firmware_multiplicity = 0
    for position, raw_class in enumerate(firmware["gpu_driver_and_vbios"]):
        firmware_class = require_exact_keys(
            raw_class,
            {"driver_version", "multiplicity", "vbios_version_sha256"},
            name=f"GPU firmware class {position}",
        )
        if (
            type(firmware_class["driver_version"]) is not str
            or not firmware_class["driver_version"]
        ):
            raise ComputeAuditError("GPU driver version identity is incomplete")
        require_sha256(firmware_class["vbios_version_sha256"], name="GPU vBIOS version SHA-256")
        require_int(firmware_class["multiplicity"], name="GPU firmware multiplicity", minimum=1)
        firmware_multiplicity += firmware_class["multiplicity"]
    if firmware_multiplicity != gpu["count"]:
        raise ComputeAuditError("GPU firmware/hardware multiplicity mismatch")
    if firmware["nvidia_probe_ok"] is not gpu["probe_ok"]:
        raise ComputeAuditError("NVIDIA hardware and firmware probe states differ")
    exposed_firmware = require_exact_keys(
        firmware["workload_exposed_firmware"],
        {"profile", "selected_gpu"},
        name="workload-exposed firmware class",
    )
    if exposed_firmware["profile"] not in {"STRICT_CPU_REF", "STRICT_GPU_REF"}:
        raise ComputeAuditError("workload-exposed firmware profile is unsupported")
    if exposed_firmware["selected_gpu"] is not None:
        selected_firmware = require_exact_keys(
            exposed_firmware["selected_gpu"],
            {"driver_version", "vbios_version_sha256"},
            name="selected GPU firmware class",
        )
        if (
            type(selected_firmware["driver_version"]) is not str
            or not selected_firmware["driver_version"]
        ):
            raise ComputeAuditError("selected GPU driver version is incomplete")
        require_sha256(
            selected_firmware["vbios_version_sha256"],
            name="selected GPU vBIOS SHA-256",
        )
    operating_system = require_exact_keys(
        axes["os_kernel"]["evidence"],
        {
            "architecture",
            "deployment_boundary",
            "libc_name",
            "libc_version",
            "linux_os_release_sha256",
            "linux_proc_version_sha256",
            "platform_release",
            "platform_system",
            "platform_version_sha256",
            "python_platform_sha256",
        },
        name="OS/kernel identity",
    )
    for field in (
        "linux_os_release_sha256",
        "linux_proc_version_sha256",
        "platform_version_sha256",
        "python_platform_sha256",
    ):
        _require_nullable_sha256(operating_system[field], name=f"OS {field}")
    for field in ("architecture", "platform_release", "platform_system"):
        if type(operating_system[field]) is not str or not operating_system[field]:
            raise ComputeAuditError("OS/kernel core identity is incomplete")
    for field in ("libc_name", "libc_version"):
        if operating_system[field] is not None and type(operating_system[field]) is not str:
            raise ComputeAuditError("OS libc identity has an unsupported type")
    deployment = require_exact_keys(
        operating_system.get("deployment_boundary"),
        {
            "container_image_digest",
            "container_image_digest_trusted",
            "deployment_class",
        },
        name="OS deployment-boundary class",
    )
    if deployment["container_image_digest_trusted"] is not False:
        raise ComputeAuditError("v0.3 cannot claim a trusted container image digest")
    if deployment["container_image_digest"] is not None:
        raise ComputeAuditError("untrusted container digest must not enter the OS axis")
    if deployment["deployment_class"] not in {
        "WSL",
        "CONTAINERIZED_UNATTESTED_IMAGE",
        "NON_CONTAINERIZED_OR_UNOBSERVED_VM_BOUNDARY",
    }:
        raise ComputeAuditError("OS deployment-boundary class is unsupported")


def _validate_physical_instance(value: object, contract: Mapping[str, Any]) -> dict[str, Any]:
    physical = require_exact_keys(
        value,
        {
            "anchors",
            "identity_material",
            "independent_anchor_group_count",
            "independent_anchor_groups",
            "physical_host_verifiable",
            "physical_instance_identity_sha256",
            "platform_family",
        },
        name="physical-instance identity",
    )
    if physical["platform_family"] not in {"LINUX", "WINDOWS", "OTHER"}:
        raise ComputeAuditError("physical-instance platform family is unsupported")
    if type(physical["anchors"]) is not list:
        raise ComputeAuditError("physical anchors must be a list")
    group_by_kind = contract["identity_policy"]["physical_anchor_group_by_kind"]
    successful = []
    observed_kinds: set[str] = set()
    for index, record in enumerate(physical["anchors"]):
        require_exact_keys(
            record,
            {"anchor_group", "kind", "probe_ok", "value_sha256"},
            name=f"physical anchor {index}",
        )
        kind = record["kind"]
        if kind not in group_by_kind or kind in observed_kinds:
            raise ComputeAuditError("physical anchor kind is unknown or duplicated")
        observed_kinds.add(kind)
        if record["anchor_group"] != group_by_kind[kind]:
            raise ComputeAuditError("physical anchor group differs from contract")
        require_bool(record["probe_ok"], name=f"physical anchor {index}.probe_ok")
        _require_nullable_sha256(
            record["value_sha256"], name=f"physical anchor {index}.value_sha256"
        )
        if record["probe_ok"] != (record["value_sha256"] is not None):
            raise ComputeAuditError("physical anchor probe state is inconsistent")
        if record["probe_ok"]:
            successful.append(
                {
                    "anchor_group": record["anchor_group"],
                    "kind": kind,
                    "value_sha256": record["value_sha256"],
                }
            )
    successful.sort(key=lambda record: record["kind"])
    groups = sorted({record["anchor_group"] for record in successful})
    expected_material = {
        "anchors": successful,
        "platform_family": physical["platform_family"],
    }
    if physical["identity_material"] != expected_material:
        raise ComputeAuditError("physical-instance identity material mismatch")
    if physical["independent_anchor_groups"] != groups:
        raise ComputeAuditError("physical anchor-group list mismatch")
    if physical["independent_anchor_group_count"] != len(groups):
        raise ComputeAuditError("physical anchor-group count mismatch")
    minimum = contract["identity_policy"]["minimum_independent_physical_anchor_groups"]
    if physical["physical_host_verifiable"] is not (len(groups) >= minimum):
        raise ComputeAuditError("physical-host verifiability flag is inconsistent")
    require_sha256(
        physical["physical_instance_identity_sha256"],
        name="physical-instance identity SHA-256",
    )
    if sha256_value(expected_material) != physical["physical_instance_identity_sha256"]:
        raise ComputeAuditError("physical-instance identity hash mismatch")
    return physical


def _validate_windows_groups(
    allocation: Mapping[str, Any], *, logical_cpu_count: int | None
) -> bool:
    value = require_exact_keys(
        allocation["windows_processor_groups"],
        {
            "active_processor_counts",
            "active_processor_group_count",
            "cpu_set_ids",
            "cpu_set_probe_complete",
            "group_aware_evidence_complete",
            "group_probe_ok",
            "legacy_process_affinity",
            "observed_thread_count",
            "process_thread_count",
            "process_group_ids",
            "required",
            "thread_enumeration_complete",
            "thread_group_affinities",
        },
        name="Windows processor-group evidence",
    )
    for field in (
        "cpu_set_probe_complete",
        "group_aware_evidence_complete",
        "group_probe_ok",
        "required",
        "thread_enumeration_complete",
    ):
        require_bool(value[field], name=f"Windows processor groups {field}")
    expected_required = bool((logical_cpu_count or 0) > 64)
    if value["required"] is not expected_required:
        raise ComputeAuditError("Windows processor-group requirement flag mismatch")
    counts = value["active_processor_counts"]
    groups = value["process_group_ids"]
    threads = value["thread_group_affinities"]
    cpu_sets = value["cpu_set_ids"]
    legacy = require_exact_keys(
        value["legacy_process_affinity"],
        {"logical_cpu_ids", "probe_ok"},
        name="Windows legacy process affinity",
    )
    require_bool(legacy["probe_ok"], name="Windows legacy affinity probe_ok")
    require_int(
        value["observed_thread_count"],
        name="Windows observed thread count",
        minimum=0,
    )
    if value["process_thread_count"] is not None:
        require_int(
            value["process_thread_count"],
            name="Windows process thread count",
            minimum=1,
        )
    structurally_complete = bool(
        type(counts) is list
        and len(counts) >= 2
        and all(type(count) is int and 1 <= count <= 64 for count in counts)
        and value["active_processor_group_count"] == len(counts)
        and (logical_cpu_count is None or sum(counts) == logical_cpu_count)
        and type(groups) is list
        and bool(groups)
        and groups == sorted(set(groups))
        and all(type(group) is int and 0 <= group < len(counts) for group in groups)
        and type(threads) is list
        and bool(threads)
        and type(value["process_thread_count"]) is int
        and value["process_thread_count"] >= 1
        and value["observed_thread_count"] == len(threads)
        and value["process_thread_count"] == len(threads)
        and value["thread_enumeration_complete"]
        and type(cpu_sets) is list
        and bool(cpu_sets)
        and cpu_sets == sorted(set(cpu_sets))
        and all(type(cpu_set) is int and cpu_set >= 0 for cpu_set in cpu_sets)
        and value["cpu_set_probe_complete"]
        and value["group_probe_ok"]
    )
    if structurally_complete:
        seen_thread_ids: set[str] = set()
        for record in threads:
            if type(record) is not dict or set(record) != {
                "group_id",
                "mask_hex",
                "thread_id_sha256",
            }:
                structurally_complete = False
                break
            group = record["group_id"]
            mask = record["mask_hex"]
            try:
                mask_value = int(mask, 16) if type(mask) is str else 0
            except ValueError:
                mask_value = 0
            if (
                type(group) is not int
                or group not in groups
                or mask_value <= 0
                or mask_value >= (1 << counts[group])
            ):
                structurally_complete = False
                break
            try:
                require_sha256(record["thread_id_sha256"], name="Windows thread id SHA-256")
            except ComputeAuditError:
                structurally_complete = False
                break
            if record["thread_id_sha256"] in seen_thread_ids:
                structurally_complete = False
                break
            seen_thread_ids.add(record["thread_id_sha256"])
    if value["group_aware_evidence_complete"] is not structurally_complete:
        raise ComputeAuditError("Windows group-aware completeness claim is inconsistent")
    if not expected_required:
        legacy_ids = legacy["logical_cpu_ids"]
        legacy_complete = bool(
            type(legacy_ids) is list
            and legacy_ids
            and legacy_ids == sorted(set(legacy_ids))
            and all(
                type(cpu) is int
                and cpu >= 0
                and (logical_cpu_count is None or cpu < logical_cpu_count)
                for cpu in legacy_ids
            )
        )
        if legacy["probe_ok"] is not legacy_complete:
            raise ComputeAuditError("Windows legacy affinity claim is inconsistent")
        return legacy_complete
    return structurally_complete


def _parse_cpu_list(value: object, *, name: str) -> set[int]:
    if type(value) is not str or not value:
        raise ComputeAuditError(f"{name} must be a non-empty CPU-list string")
    result: set[int] = set()
    for component in value.split(","):
        if re.fullmatch(r"[0-9]+", component):
            start = end = int(component)
        else:
            match = re.fullmatch(r"([0-9]+)-([0-9]+)", component)
            if match is None:
                raise ComputeAuditError(f"{name} has invalid CPU-list syntax")
            start, end = (int(match.group(1)), int(match.group(2)))
            if start >= end:
                raise ComputeAuditError(f"{name} has a reversed or singleton range")
        values = set(range(start, end + 1))
        if result & values:
            raise ComputeAuditError(f"{name} contains duplicate CPU identifiers")
        result.update(values)
    return result


def _validate_memory_limit(value: object, *, name: str) -> dict[str, Any]:
    limit = require_exact_keys(value, {"bytes", "kind"}, name=name)
    if limit["kind"] not in {"FINITE", "UNAVAILABLE", "UNLIMITED"}:
        raise ComputeAuditError(f"{name} kind is unsupported")
    if limit["kind"] == "FINITE":
        require_int(limit["bytes"], name=f"{name} bytes", minimum=0)
    elif limit["bytes"] is not None:
        raise ComputeAuditError(f"{name} non-finite value retained bytes")
    return limit


def _validate_linux_resource_topology(
    value: object, *, logical_cpu_count: int | None
) -> tuple[set[int], set[int], bool]:
    topology = require_exact_keys(
        value,
        {
            "cgroup_memory_policy",
            "cpu_topology_probe_ok",
            "cpu_topology_records",
            "cpu_topology_records_sha256",
            "memory_node_probe_ok",
            "memory_node_records",
            "memory_node_records_sha256",
            "smt_active",
            "smt_control",
            "static_policy_probe_complete",
        },
        name="Linux workload resource topology",
    )
    require_bool(topology["cpu_topology_probe_ok"], name="CPU topology probe_ok")
    require_bool(topology["memory_node_probe_ok"], name="memory-node probe_ok")
    require_bool(
        topology["static_policy_probe_complete"], name="static resource policy completeness"
    )
    cpu_records = topology["cpu_topology_records"]
    if type(cpu_records) is not list or cpu_records != sorted(
        cpu_records, key=canonical_json_bytes
    ):
        raise ComputeAuditError("CPU topology records must be canonical-order sorted")
    require_sha256(topology["cpu_topology_records_sha256"], name="CPU topology records SHA-256")
    if sha256_value(cpu_records) != topology["cpu_topology_records_sha256"]:
        raise ComputeAuditError("CPU topology records hash mismatch")
    cpu_ids: set[int] = set()
    topology_node_ids: set[int] = set()
    node_by_physical_core: dict[tuple[int, int], int] = {}
    for position, raw_record in enumerate(cpu_records):
        record = require_exact_keys(
            raw_record,
            {"core_id", "logical_cpu_id", "numa_node_id", "socket_id"},
            name=f"CPU topology record {position}",
        )
        for field in ("core_id", "logical_cpu_id", "numa_node_id", "socket_id"):
            require_int(record[field], name=f"CPU topology {field}", minimum=0)
        cpu_id = record["logical_cpu_id"]
        if cpu_id in cpu_ids:
            raise ComputeAuditError("CPU topology repeats a logical CPU identifier")
        if logical_cpu_count is not None and cpu_id >= logical_cpu_count:
            raise ComputeAuditError("CPU topology identifier exceeds hardware range")
        cpu_ids.add(cpu_id)
        topology_node_ids.add(record["numa_node_id"])
        core_key = (record["socket_id"], record["core_id"])
        previous_node = node_by_physical_core.setdefault(core_key, record["numa_node_id"])
        if previous_node != record["numa_node_id"]:
            raise ComputeAuditError("one physical core is assigned to multiple NUMA nodes")
    cpu_complete = bool(cpu_records and cpu_ids and topology_node_ids)
    if topology["cpu_topology_probe_ok"] is not cpu_complete:
        raise ComputeAuditError("CPU topology probe claim is inconsistent")

    memory_records = topology["memory_node_records"]
    if type(memory_records) is not list or memory_records != sorted(
        memory_records, key=canonical_json_bytes
    ):
        raise ComputeAuditError("memory-node records must be canonical-order sorted")
    require_sha256(topology["memory_node_records_sha256"], name="memory-node records SHA-256")
    if sha256_value(memory_records) != topology["memory_node_records_sha256"]:
        raise ComputeAuditError("memory-node records hash mismatch")
    memory_node_ids: set[int] = set()
    for position, raw_record in enumerate(memory_records):
        record = require_exact_keys(
            raw_record,
            {"memory_total_bytes", "numa_node_id"},
            name=f"memory-node record {position}",
        )
        node_id = require_int(record["numa_node_id"], name="memory-node identifier", minimum=0)
        require_int(record["memory_total_bytes"], name="memory-node total bytes", minimum=1)
        if node_id in memory_node_ids:
            raise ComputeAuditError("memory-node topology repeats an identifier")
        memory_node_ids.add(node_id)
    memory_complete = bool(memory_records and memory_node_ids == topology_node_ids)
    if topology["memory_node_probe_ok"] is not memory_complete:
        raise ComputeAuditError("memory-node topology probe claim is inconsistent")
    policy = require_exact_keys(
        topology["cgroup_memory_policy"],
        {"memory_high", "memory_max", "memory_swap_max"},
        name="cgroup memory policy",
    )
    limits = [
        _validate_memory_limit(policy[name], name=f"cgroup {name}")
        for name in ("memory_high", "memory_max", "memory_swap_max")
    ]
    if topology["smt_active"] is not None:
        require_int(topology["smt_active"], name="Linux SMT active", minimum=0)
        if topology["smt_active"] not in {0, 1}:
            raise ComputeAuditError("Linux SMT active must be zero or one")
    if topology["smt_control"] is not None and (
        type(topology["smt_control"]) is not str or not topology["smt_control"]
    ):
        raise ComputeAuditError("Linux SMT control is malformed")
    static_complete = bool(
        cpu_complete
        and memory_complete
        and topology["smt_active"] in {0, 1}
        and type(topology["smt_control"]) is str
        and bool(topology["smt_control"])
        and all(limit["kind"] in {"FINITE", "UNLIMITED"} for limit in limits)
    )
    if topology["static_policy_probe_complete"] is not static_complete:
        raise ComputeAuditError("static resource policy completeness claim is inconsistent")
    return cpu_ids, memory_node_ids, static_complete


def _validate_linux_topology_against_hardware(
    linux: Mapping[str, Any], *, physical_axis: Mapping[str, Any]
) -> None:
    topology = linux["resource_topology"]
    raw_topology = [
        [
            record["logical_cpu_id"],
            record["numa_node_id"],
            record["socket_id"],
            record["core_id"],
        ]
        for record in topology["cpu_topology_records"]
    ]
    raw_topology.sort()
    derived_numa = collector._numa_hardware_class(
        {
            "probe_ok": topology["cpu_topology_probe_ok"],
            "topology": raw_topology,
        }
    )
    physical = physical_axis["evidence"]
    if physical["numa"] != derived_numa:
        raise ComputeAuditError("allocation exact topology differs from physical NUMA class")
    if not derived_numa["probe_ok"]:
        return
    cpu = physical["cpu"]
    if cpu["sockets"] is not None:
        if not re.fullmatch(r"[0-9]+", cpu["sockets"]):
            raise ComputeAuditError("CPU socket count is not canonical decimal evidence")
        if int(cpu["sockets"]) != derived_numa["socket_count"]:
            raise ComputeAuditError("CPU socket count differs from exact topology")
    if cpu["threads_per_core"] is not None:
        if not re.fullmatch(r"[0-9]+", cpu["threads_per_core"]):
            raise ComputeAuditError("CPU threads-per-core is not canonical decimal evidence")
        expected_threads = int(cpu["threads_per_core"])
        if any(
            count != expected_threads
            for count in derived_numa["logical_processors_per_core_counts"]
        ):
            raise ComputeAuditError("CPU threads-per-core differs from exact topology")


def _validate_linux_allocation(value: object, *, logical_cpu_count: int | None) -> bool:
    linux = require_exact_keys(
        value,
        {"cgroup", "process_affinity", "proc_status", "resource_topology"},
        name="Linux allocation evidence",
    )
    cgroup = require_exact_keys(
        linux["cgroup"],
        {
            "controllers",
            "cpus_effective",
            "mems_effective",
            "path_sha256",
            "probe_ok",
            "version",
        },
        name="Linux cgroup cpuset evidence",
    )
    affinity = require_exact_keys(
        linux["process_affinity"],
        {"logical_cpu_ids", "probe_ok"},
        name="Linux process affinity evidence",
    )
    status = require_exact_keys(
        linux["proc_status"],
        {"cpus_allowed_list", "mems_allowed_list"},
        name="Linux /proc/self/status allocation evidence",
    )
    require_bool(cgroup["probe_ok"], name="Linux cgroup probe_ok")
    require_bool(affinity["probe_ok"], name="Linux affinity probe_ok")
    _require_nullable_sha256(cgroup["path_sha256"], name="Linux cgroup path SHA-256")
    affinity_ids = affinity["logical_cpu_ids"]
    affinity_complete = bool(
        type(affinity_ids) is list
        and affinity_ids
        and affinity_ids == sorted(set(affinity_ids))
        and all(type(cpu) is int and cpu >= 0 for cpu in affinity_ids)
    )
    if affinity["probe_ok"] is not affinity_complete:
        raise ComputeAuditError("Linux affinity completeness claim is inconsistent")
    if not affinity_complete:
        raise ComputeAuditError("Linux process affinity readback is incomplete")
    cgroup_cpus = _parse_cpu_list(cgroup["cpus_effective"], name="Linux cgroup effective CPUs")
    cgroup_mems = _parse_cpu_list(
        cgroup["mems_effective"], name="Linux cgroup effective memory nodes"
    )
    status_cpus = _parse_cpu_list(status["cpus_allowed_list"], name="Linux status allowed CPUs")
    status_mems = _parse_cpu_list(
        status["mems_allowed_list"], name="Linux status allowed memory nodes"
    )
    topology_cpu_ids, topology_memory_ids, _ = _validate_linux_resource_topology(
        linux["resource_topology"], logical_cpu_count=logical_cpu_count
    )
    if logical_cpu_count is not None and any(
        cpu >= logical_cpu_count for cpu in set(affinity_ids or []) | cgroup_cpus | status_cpus
    ):
        raise ComputeAuditError("Linux allocation CPU identifier exceeds hardware range")
    if set(affinity_ids or []) != status_cpus:
        raise ComputeAuditError("Linux affinity and /proc status CPU sets differ")
    if not set(affinity_ids or []) <= cgroup_cpus:
        raise ComputeAuditError("Linux process CPU set is outside the cgroup cpuset")
    if topology_cpu_ids and not set(affinity_ids or []) <= topology_cpu_ids:
        raise ComputeAuditError("Linux process CPU set is absent from exact topology readback")
    if status_mems != cgroup_mems:
        raise ComputeAuditError("Linux cgroup and /proc status memory-node sets differ")
    if topology_memory_ids and not status_mems <= topology_memory_ids:
        raise ComputeAuditError("Linux memory-node set is absent from topology readback")
    cgroup_complete = bool(
        cgroup["version"] in {1, 2}
        and cgroup["controllers"] in {"CPUSET", "UNIFIED"}
        and cgroup["path_sha256"] is not None
        and affinity_complete
    )
    if cgroup["probe_ok"] is not cgroup_complete:
        raise ComputeAuditError("Linux cgroup completeness claim is inconsistent")
    return cgroup_complete and affinity_complete


def _validate_scheduler_environment(value: object, *, scheduler_job_id_sha256: object) -> None:
    if type(value) is not dict or set(value) != set(collector.SCHEDULER_ENVIRONMENT):
        raise ComputeAuditError("scheduler environment closure differs from v0.3")
    for name, record in value.items():
        record = require_exact_keys(
            record,
            {"present", "value_sha256"},
            name=f"scheduler environment {name}",
        )
        require_bool(record["present"], name=f"scheduler environment {name}.present")
        _require_nullable_sha256(
            record["value_sha256"], name=f"scheduler environment {name}.value_sha256"
        )
        if record["present"] is not (record["value_sha256"] is not None):
            raise ComputeAuditError("scheduler environment presence/hash mismatch")
    _require_nullable_sha256(scheduler_job_id_sha256, name="scheduler job id SHA-256")
    job_fields = ("LSB_JOBID", "PBS_JOBID", "SLURM_JOB_ID")
    present_jobs = [name for name in job_fields if value[name]["present"]]
    if len(present_jobs) > 1:
        raise ComputeAuditError("multiple scheduler job families are simultaneously present")
    if scheduler_job_id_sha256 is None:
        if present_jobs:
            raise ComputeAuditError("scheduler job environment lacks top-level job binding")
    elif len(present_jobs) != 1:
        raise ComputeAuditError("top-level scheduler job id lacks exactly one environment binding")
    elif value[present_jobs[0]]["value_sha256"] != scheduler_job_id_sha256:
        raise ComputeAuditError("scheduler job id differs from scheduler environment")
    if (
        any(value[name]["present"] for name in value if name.startswith("SLURM_"))
        and not value["SLURM_JOB_ID"]["present"]
    ):
        raise ComputeAuditError("Slurm environment lacks SLURM_JOB_ID")
    if value["PBS_NP"]["present"] and not value["PBS_JOBID"]["present"]:
        raise ComputeAuditError("PBS environment lacks PBS_JOBID")


def _validate_nvidia_device_inventory(value: object) -> dict[str, Any]:
    inventory = require_exact_keys(
        value,
        {
            "devices",
            "exit_code",
            "failure_type",
            "probe_ok",
            "stderr_sha256",
            "stdout_sha256",
        },
        name="allocation NVIDIA joint inventory",
    )
    require_bool(inventory["probe_ok"], name="NVIDIA joint inventory probe_ok")
    require_sha256(inventory["stderr_sha256"], name="NVIDIA stderr SHA-256")
    require_sha256(inventory["stdout_sha256"], name="NVIDIA stdout SHA-256")
    if inventory["exit_code"] is not None:
        require_int(inventory["exit_code"], name="NVIDIA probe exit code")
    if inventory["failure_type"] is not None and (
        type(inventory["failure_type"]) is not str or not inventory["failure_type"]
    ):
        raise ComputeAuditError("NVIDIA probe failure type is malformed")
    devices = inventory["devices"]
    if type(devices) is not list or devices != sorted(
        devices, key=lambda record: record.get("index", -1) if type(record) is dict else -1
    ):
        raise ComputeAuditError("NVIDIA joint inventory must be sorted by device index")
    seen_indices: set[int] = set()
    seen_uuids: set[str] = set()
    seen_pci: set[str] = set()
    for position, raw_record in enumerate(devices):
        record = require_exact_keys(
            raw_record,
            {
                "compute_capability",
                "driver_version",
                "index",
                "memory_total_mib",
                "name",
                "pci_bus_id_format",
                "pci_bus_id_sha256",
                "total_memory_bytes",
                "uuid_format",
                "uuid_sha256",
                "vbios_version_sha256",
            },
            name=f"NVIDIA joint device {position}",
        )
        index = require_int(record["index"], name="NVIDIA device index", minimum=0)
        if index in seen_indices:
            raise ComputeAuditError("NVIDIA joint inventory repeats a device index")
        seen_indices.add(index)
        for field in ("compute_capability", "driver_version", "name"):
            if type(record[field]) is not str or not record[field]:
                raise ComputeAuditError("NVIDIA joint device class is incomplete")
        memory_mib = require_int(
            record["memory_total_mib"], name="NVIDIA device memory MiB", minimum=1
        )
        total_bytes = require_int(
            record["total_memory_bytes"], name="NVIDIA device memory bytes", minimum=1
        )
        if total_bytes != memory_mib * 1024 * 1024:
            raise ComputeAuditError("NVIDIA joint inventory memory units disagree")
        if record["uuid_format"] != "NVIDIA_GPU_UUID":
            raise ComputeAuditError("NVIDIA joint inventory UUID format is not canonical")
        if record["pci_bus_id_format"] != "CANONICAL_DOMAIN_BUS_DEVICE_FUNCTION":
            raise ComputeAuditError("NVIDIA joint inventory PCI format is not canonical")
        uuid_digest = require_sha256(record["uuid_sha256"], name="NVIDIA UUID SHA-256")
        pci_digest = require_sha256(record["pci_bus_id_sha256"], name="NVIDIA PCI SHA-256")
        require_sha256(record["vbios_version_sha256"], name="NVIDIA vBIOS SHA-256")
        if collector._known_placeholder_identifier_sha256(uuid_digest):
            raise ComputeAuditError("NVIDIA UUID digest is a known placeholder")
        if collector._known_placeholder_identifier_sha256(pci_digest):
            raise ComputeAuditError("NVIDIA PCI digest is a known placeholder")
        if uuid_digest in seen_uuids or pci_digest in seen_pci:
            raise ComputeAuditError("NVIDIA joint inventory repeats an instance identifier")
        seen_uuids.add(uuid_digest)
        seen_pci.add(pci_digest)
    successful_probe = bool(
        inventory["exit_code"] == 0 and inventory["failure_type"] is None and devices
    )
    if inventory["probe_ok"] is not successful_probe:
        raise ComputeAuditError("NVIDIA probe status/exit/device evidence is inconsistent")
    if inventory["exit_code"] == 0 and not devices:
        raise ComputeAuditError("successful NVIDIA probe returned no validated device records")
    if inventory["exit_code"] is None:
        if inventory["failure_type"] is None:
            raise ComputeAuditError("unstarted NVIDIA probe lacks failure type")
    elif inventory["failure_type"] is not None:
        raise ComputeAuditError("completed NVIDIA probe retained exception failure type")
    if not inventory["probe_ok"] and devices:
        raise ComputeAuditError("failed NVIDIA probe retained joint device records")
    return inventory


def _validate_selected_accelerator(
    value: object, *, profile: str, nvidia_inventory: Mapping[str, Any]
) -> bool:
    selected = require_exact_keys(
        value,
        {
            "binding_complete",
            "cuda_visible_devices_present",
            "cuda_visible_devices_sha256",
            "cuda_visible_token_count",
            "cuda_visible_token_kind",
            "cuda_visible_token_sha256",
            "cuda_visible_value_is_single_trimmed_token",
            "error_message_sha256",
            "error_type",
            "inventory_match",
            "requested_device_ordinal",
            "runtime_current_device_ordinal",
            "runtime_properties",
            "selected_inventory_binding",
        },
        name="selected-accelerator binding",
    )
    require_bool(selected["binding_complete"], name="selected accelerator binding_complete")
    require_bool(selected["inventory_match"], name="selected accelerator inventory_match")
    require_bool(
        selected["cuda_visible_value_is_single_trimmed_token"],
        name="CUDA visible single-trimmed-token flag",
    )
    require_bool(
        selected["cuda_visible_devices_present"],
        name="CUDA_VISIBLE_DEVICES presence",
    )
    _require_nullable_sha256(
        selected["cuda_visible_devices_sha256"],
        name="CUDA_VISIBLE_DEVICES SHA-256",
    )
    _require_nullable_sha256(selected["error_message_sha256"], name="selected-device error SHA-256")
    require_int(
        selected["cuda_visible_token_count"],
        name="CUDA visible token count",
        minimum=0,
    )
    if (
        type(selected["cuda_visible_token_sha256"]) is not list
        or len(selected["cuda_visible_token_sha256"]) != selected["cuda_visible_token_count"]
    ):
        raise ComputeAuditError("CUDA visible token hashes/count mismatch")
    for digest in selected["cuda_visible_token_sha256"]:
        require_sha256(digest, name="CUDA visible token SHA-256")
    for field in ("requested_device_ordinal", "runtime_current_device_ordinal"):
        if selected[field] is not None:
            require_int(selected[field], name=field, minimum=0)
    if selected["cuda_visible_devices_present"] is not (
        selected["cuda_visible_devices_sha256"] is not None
    ):
        raise ComputeAuditError("CUDA_VISIBLE_DEVICES presence/hash mismatch")
    if selected["error_type"] is not None and (
        type(selected["error_type"]) is not str or not selected["error_type"]
    ):
        raise ComputeAuditError("selected-device error type is malformed")
    if (selected["error_type"] is None) is not (selected["error_message_sha256"] is None):
        raise ComputeAuditError("selected-device error type/message mismatch")
    if profile == "STRICT_CPU_REF":
        derived = bool(
            selected["cuda_visible_devices_present"]
            and selected["cuda_visible_devices_sha256"] == collector._hash_text("")
            and selected["cuda_visible_token_count"] == 0
            and selected["cuda_visible_token_sha256"] == []
            and selected["cuda_visible_token_kind"] is None
            and selected["cuda_visible_value_is_single_trimmed_token"] is False
            and selected["requested_device_ordinal"] is None
            and selected["runtime_current_device_ordinal"] is None
            and selected["runtime_properties"] is None
            and selected["selected_inventory_binding"] is None
            and selected["inventory_match"] is False
            and selected["error_type"] is None
            and selected["error_message_sha256"] is None
        )
    else:
        inventory_binding = require_exact_keys(
            selected["selected_inventory_binding"],
            {
                "compute_capability",
                "driver_version",
                "memory_total_mib",
                "name",
                "pci_bus_id_format",
                "pci_bus_id_sha256",
                "total_memory_bytes",
                "uuid_format",
                "uuid_sha256",
                "vbios_version_sha256",
            },
            name="selected GPU inventory binding",
        )
        properties = require_exact_keys(
            selected["runtime_properties"],
            {
                "compute_capability",
                "name",
                "total_memory_bytes",
                "uuid_format",
                "uuid_sha256",
            },
            name="selected GPU runtime properties",
        )
        if inventory_binding["uuid_format"] != "NVIDIA_GPU_UUID":
            raise ComputeAuditError("selected inventory UUID format is not canonical")
        if properties["uuid_format"] != "NVIDIA_GPU_UUID":
            raise ComputeAuditError("selected runtime UUID format is not canonical")
        if inventory_binding["pci_bus_id_format"] != "CANONICAL_DOMAIN_BUS_DEVICE_FUNCTION":
            raise ComputeAuditError("selected inventory PCI format is not canonical")
        for field in ("uuid_sha256", "pci_bus_id_sha256", "vbios_version_sha256"):
            require_sha256(inventory_binding[field], name=f"selected inventory {field}")
        require_sha256(properties["uuid_sha256"], name="selected runtime UUID SHA-256")
        for digest in (
            inventory_binding["uuid_sha256"],
            inventory_binding["pci_bus_id_sha256"],
            properties["uuid_sha256"],
        ):
            if collector._known_placeholder_identifier_sha256(digest):
                raise ComputeAuditError("selected GPU instance digest is a known placeholder")
        for field in ("compute_capability", "driver_version", "name"):
            if type(inventory_binding[field]) is not str or not inventory_binding[field]:
                raise ComputeAuditError("selected GPU inventory class is incomplete")
        for field in ("compute_capability", "name"):
            if type(properties[field]) is not str or not properties[field]:
                raise ComputeAuditError("selected GPU runtime class is incomplete")
        require_int(
            inventory_binding["memory_total_mib"],
            name="selected inventory memory MiB",
            minimum=1,
        )
        require_int(
            inventory_binding["total_memory_bytes"],
            name="selected inventory memory bytes",
            minimum=1,
        )
        require_int(
            properties["total_memory_bytes"],
            name="selected runtime memory bytes",
            minimum=1,
        )
        exact_runtime_match = bool(
            properties["name"] == inventory_binding["name"]
            and properties["compute_capability"] == inventory_binding["compute_capability"]
            and properties["total_memory_bytes"] == inventory_binding["total_memory_bytes"]
            and properties["uuid_sha256"] == inventory_binding["uuid_sha256"]
            and inventory_binding["total_memory_bytes"]
            == inventory_binding["memory_total_mib"] * 1024 * 1024
        )
        same_joint_record = any(
            all(record[field] == inventory_binding[field] for field in inventory_binding)
            for record in nvidia_inventory["devices"]
        )
        derived = bool(
            selected["cuda_visible_devices_present"]
            and selected["cuda_visible_token_count"] == 1
            and selected["cuda_visible_token_kind"] == "GPU_UUID"
            and selected["cuda_visible_value_is_single_trimmed_token"]
            and selected["cuda_visible_devices_sha256"] == selected["cuda_visible_token_sha256"][0]
            and selected["cuda_visible_token_sha256"][0] == inventory_binding["uuid_sha256"]
            and selected["runtime_current_device_ordinal"] == 0
            and selected["inventory_match"]
            and exact_runtime_match
            and same_joint_record
            and selected["error_type"] is None
            and selected["error_message_sha256"] is None
            and (
                selected["requested_device_ordinal"] is None
                or selected["requested_device_ordinal"]
                == selected["runtime_current_device_ordinal"]
            )
        )
    if selected["binding_complete"] is not derived:
        raise ComputeAuditError("selected-accelerator completeness claim is inconsistent")
    if not derived:
        raise ComputeAuditError("strict selected-accelerator binding requirements are not met")
    return True


def _validate_execution_boundary(value: object, *, platform_family: str) -> bool:
    boundary = require_exact_keys(
        value,
        {
            "attestation_implemented",
            "container_environment_sha256",
            "docker_marker_present",
            "kubernetes_service_environment_present",
            "mountinfo_sha256",
            "namespaces",
            "proc_1_cgroup_sha256",
            "proc_self_cgroup_sha256",
            "wsl_distribution_name_sha256",
            "wsl_interop_sha256",
            "wsl_kernel_detected",
        },
        name="execution namespace boundary",
    )
    if boundary["attestation_implemented"] is not False:
        raise ComputeAuditError("v0.3 cannot claim execution-boundary attestation")
    for field in (
        "docker_marker_present",
        "kubernetes_service_environment_present",
        "wsl_kernel_detected",
    ):
        require_bool(boundary[field], name=f"execution boundary {field}")
    for field in (
        "container_environment_sha256",
        "mountinfo_sha256",
        "proc_1_cgroup_sha256",
        "proc_self_cgroup_sha256",
        "wsl_distribution_name_sha256",
        "wsl_interop_sha256",
    ):
        _require_nullable_sha256(boundary[field], name=f"execution boundary {field}")
    namespaces = require_exact_keys(
        boundary["namespaces"],
        {"cgroup", "ipc", "mnt", "net", "pid", "time", "user", "uts"},
        name="execution namespace set",
    )
    namespace_complete = True
    for name, raw_record in namespaces.items():
        record = require_exact_keys(
            raw_record,
            {"probe_ok", "target_sha256"},
            name=f"{name} namespace evidence",
        )
        require_bool(record["probe_ok"], name=f"{name} namespace probe_ok")
        _require_nullable_sha256(record["target_sha256"], name=f"{name} namespace SHA-256")
        if record["probe_ok"] is not (record["target_sha256"] is not None):
            raise ComputeAuditError("namespace probe/hash consistency mismatch")
        namespace_complete = namespace_complete and record["probe_ok"]
    if platform_family == "LINUX":
        return bool(
            namespace_complete
            and boundary["mountinfo_sha256"] is not None
            and boundary["proc_1_cgroup_sha256"] is not None
            and boundary["proc_self_cgroup_sha256"] is not None
        )
    if platform_family == "WINDOWS":
        return True
    return False


def _allocation_reason_codes(
    allocation: Mapping[str, Any],
    *,
    profile: str,
    physical_axis: Mapping[str, Any],
    firmware_axis: Mapping[str, Any],
) -> list[str]:
    reasons = []
    require_exact_keys(
        allocation,
        {
            "linux",
            "execution_boundary",
            "logical_cpu_count",
            "nvidia_device_inventory",
            "platform_family",
            "scheduler_environment",
            "scheduler_job_id_sha256",
            "selected_accelerator",
            "windows_processor_groups",
        },
        name="allocation identity",
    )
    logical = allocation["logical_cpu_count"]
    if logical is not None:
        require_int(logical, name="allocation logical CPU count", minimum=1)
    hardware_logical = physical_axis["evidence"]["cpu"].get("logical_cpu_count")
    if logical != hardware_logical:
        raise ComputeAuditError("allocation and hardware logical CPU counts differ")
    _validate_scheduler_environment(
        allocation["scheduler_environment"],
        scheduler_job_id_sha256=allocation["scheduler_job_id_sha256"],
    )
    nvidia_inventory = _validate_nvidia_device_inventory(allocation["nvidia_device_inventory"])
    expected_gpu_class = collector._gpu_inventory_hardware_class(nvidia_inventory)
    if physical_axis["evidence"]["gpu"] != expected_gpu_class:
        raise ComputeAuditError("physical GPU classes differ from allocation joint inventory")
    expected_gpu_firmware = collector._gpu_inventory_firmware_class(nvidia_inventory)
    if firmware_axis["evidence"]["gpu_driver_and_vbios"] != expected_gpu_firmware:
        raise ComputeAuditError("GPU firmware classes differ from allocation joint inventory")
    if not _validate_execution_boundary(
        allocation["execution_boundary"], platform_family=allocation["platform_family"]
    ):
        reasons.append("EXECUTION_BOUNDARY_READBACK_INCOMPLETE")
    if allocation["platform_family"] == "WINDOWS":
        if allocation["linux"] is not None:
            raise ComputeAuditError("Windows allocation retained Linux cpuset evidence")
        if not _validate_windows_groups(allocation, logical_cpu_count=logical):
            reasons.append("WINDOWS_PROCESSOR_GROUP_EVIDENCE_INCOMPLETE")
    elif allocation["platform_family"] == "LINUX":
        if allocation["linux"] is None:
            raise ComputeAuditError("Linux allocation lacks cpuset evidence")
        if not _validate_linux_allocation(allocation["linux"], logical_cpu_count=logical):
            reasons.append("LINUX_ALLOCATION_CPUSET_EVIDENCE_INCOMPLETE")
        _validate_linux_topology_against_hardware(allocation["linux"], physical_axis=physical_axis)
    elif allocation["platform_family"] == "OTHER":
        reasons.append("UNSUPPORTED_ALLOCATION_PLATFORM")
    else:
        raise ComputeAuditError("allocation platform family is unsupported")
    selected_complete = _validate_selected_accelerator(
        allocation["selected_accelerator"],
        profile=profile,
        nvidia_inventory=nvidia_inventory,
    )
    if not selected_complete:
        reasons.append("SELECTED_ACCELERATOR_BINDING_INCOMPLETE")
    expected_hardware_class = collector.workload_exposed_resource_hardware_class(
        allocation, profile=profile
    )
    observed_hardware_class = physical_axis["evidence"]["workload_exposed_resources"]
    if observed_hardware_class != expected_hardware_class:
        raise ComputeAuditError("workload-exposed hardware class differs from allocation")
    expected_firmware_class = collector.workload_exposed_firmware_class(allocation, profile=profile)
    observed_firmware_class = firmware_axis["evidence"]["workload_exposed_firmware"]
    if observed_firmware_class != expected_firmware_class:
        raise ComputeAuditError("workload-exposed firmware class differs from allocation")
    firmware_evidence = firmware_axis["evidence"]
    firmware_complete = bool(
        firmware_evidence["cpu_microcode"] is not None
        and all(
            firmware_evidence[field] is not None
            for field in (
                "bios_date_sha256",
                "bios_vendor_sha256",
                "bios_version_sha256",
            )
        )
    )
    if profile == "STRICT_GPU_REF":
        selected_firmware = observed_firmware_class["selected_gpu"]
        firmware_complete = bool(
            firmware_complete
            and type(selected_firmware) is dict
            and type(selected_firmware.get("driver_version")) is str
            and bool(selected_firmware["driver_version"])
            and type(selected_firmware.get("vbios_version_sha256")) is str
        )
    if not firmware_complete:
        reasons.append("FIRMWARE_IDENTITY_INCOMPLETE")
    if not observed_hardware_class["cpu_topology_class"]["complete"]:
        reasons.append("WORKLOAD_RESOURCE_TOPOLOGY_CLASS_INCOMPLETE")
    if not observed_hardware_class["memory_capacity_class"]["complete"]:
        reasons.append("WORKLOAD_MEMORY_CAPACITY_CLASS_INCOMPLETE")
    # Stable CPU/GPU limits alone do not close frequency, thermal, power,
    # accelerator application-clock/MIG/ECC mode, or co-tenant load.  Wall-clock
    # comparisons therefore remain explicitly out of scope for v0.3.
    reasons.append("WALL_CLOCK_RESOURCE_POLICY_INCOMPLETE")
    if profile == "STRICT_CPU_REF":
        if (
            observed_hardware_class["selected_gpu"] is not None
            or observed_firmware_class["selected_gpu"] is not None
        ):
            raise ComputeAuditError("CPU profile retained a selected GPU class")
    elif selected_complete:
        selected_class = observed_hardware_class["selected_gpu"]
        inventory_classes = physical_axis["evidence"]["gpu"]["device_classes"]
        if not any(
            record["compute_capability"] == selected_class["compute_capability"]
            and record["name"] == selected_class["name"]
            and record["memory_total_mib"] * 1024 * 1024 == selected_class["total_memory_bytes"]
            for record in inventory_classes
        ):
            raise ComputeAuditError("selected GPU class is absent from physical inventory")
        selected_firmware = observed_firmware_class["selected_gpu"]
        if not any(
            record["driver_version"] == selected_firmware["driver_version"]
            and record["vbios_version_sha256"] == selected_firmware["vbios_version_sha256"]
            for record in firmware_axis["evidence"]["gpu_driver_and_vbios"]
        ):
            raise ComputeAuditError("selected GPU firmware is absent from firmware inventory")
    return reasons


def _validate_phase_state(value: object, *, phase: str) -> None:
    state = require_exact_keys(
        value,
        {
            "checkpoint_identity",
            "checkpoint_identity_sha256",
            "rng_state",
            "rng_state_sha256",
        },
        name=f"{phase} phase state",
    )
    require_sha256(state["checkpoint_identity_sha256"], name="checkpoint identity SHA-256")
    if sha256_value(state["checkpoint_identity"]) != state["checkpoint_identity_sha256"]:
        raise ComputeAuditError("checkpoint identity hash mismatch")
    checkpoint = require_exact_keys(
        state["checkpoint_identity"],
        {
            "checkpoint_input_manifest_sha256",
            "checkpoint_output_manifest_sha256",
            "observation_semantics",
        },
        name="checkpoint identity",
    )
    require_sha256(
        checkpoint["checkpoint_input_manifest_sha256"],
        name="checkpoint input manifest SHA-256",
    )
    _require_nullable_sha256(
        checkpoint["checkpoint_output_manifest_sha256"],
        name="checkpoint output manifest SHA-256",
    )
    if checkpoint["observation_semantics"] != "CALLER_DECLARATION_NOT_ARTIFACT_REPLAY":
        raise ComputeAuditError("checkpoint observation semantics changed")
    if phase == "ENV_PRE" and checkpoint["checkpoint_output_manifest_sha256"] is not None:
        raise ComputeAuditError("ENV_PRE cannot have an output checkpoint")
    if phase == "ENV_POST" and checkpoint["checkpoint_output_manifest_sha256"] is None:
        raise ComputeAuditError("ENV_POST requires an output checkpoint")
    require_sha256(state["rng_state_sha256"], name="RNG state SHA-256")
    if sha256_value(state["rng_state"]) != state["rng_state_sha256"]:
        raise ComputeAuditError("RNG state hash mismatch")
    rng = state["rng_state"]
    require_exact_keys(
        rng,
        {
            "numpy_legacy_global_state_sha256",
            "python_random_state_sha256",
            "torch_cpu_rng_state_sha256",
            "torch_cuda_probe_error_message_sha256",
            "torch_cuda_probe_error_type",
            "torch_cuda_rng_state_sha256",
        },
        name="RNG state",
    )
    require_sha256(rng["python_random_state_sha256"], name="Python RNG state SHA-256")
    for field in (
        "numpy_legacy_global_state_sha256",
        "torch_cpu_rng_state_sha256",
        "torch_cuda_probe_error_message_sha256",
    ):
        _require_nullable_sha256(rng[field], name=field)
    if type(rng["torch_cuda_rng_state_sha256"]) is not list:
        raise ComputeAuditError("CUDA RNG state identity must be a list")
    for digest in rng["torch_cuda_rng_state_sha256"]:
        require_sha256(digest, name="CUDA RNG state SHA-256")


def verify_receipt(
    raw: bytes,
    *,
    expected_phase: str,
    contract: dict[str, Any] | None = None,
    contract_raw: bytes | None = None,
    contract_path: Path = collector.DEFAULT_CONTRACT,
) -> dict[str, Any]:
    contract, contract_raw = _load_contract(
        contract=contract, contract_raw=contract_raw, contract_path=contract_path
    )
    receipt = load_json_bytes(
        raw, name=f"compute environment {expected_phase} receipt v0.3", require_canonical=True
    )
    require_exact_keys(receipt, RECEIPT_KEYS, name="compute environment receipt v0.3")
    if receipt["receipt_schema_version"] != collector.RECEIPT_SCHEMA:
        raise ComputeAuditError("receipt schema differs from v0.3")
    if receipt["phase"] != expected_phase or expected_phase not in {"ENV_PRE", "ENV_POST"}:
        raise ComputeAuditError("receipt phase differs from expected phase")
    if receipt["contract_sha256"] != sha256_bytes(contract_raw):
        raise ComputeAuditError("receipt contract hash differs from authoritative v0.3")
    if receipt["receipt_self_hash_semantics"] != collector.SELF_HASH_SEMANTICS:
        raise ComputeAuditError("receipt self-hash semantics changed")
    if receipt["evidence_mode"] not in {collector.EVIDENCE_MODE, collector.CLI_EVIDENCE_MODE}:
        raise ComputeAuditError("receipt evidence mode is unsupported")
    if receipt["formal_admission"] is not False:
        raise ComputeAuditError("v0.3 receipt cannot claim formal admission")
    if receipt["formal_admission_blockers"] != list(collector.HARD_BLOCKERS):
        raise ComputeAuditError("receipt formal blockers differ from v0.3")
    require_identifier(receipt["run_id"], name="run id")
    require_identifier(receipt["workload_id"], name="workload id")
    require_sha256(receipt["workload_spec_sha256"], name="workload spec SHA-256")
    require_sha256(
        receipt["scientific_input_manifest_sha256"],
        name="scientific input manifest raw SHA-256",
    )
    require_sha256(receipt["process_nonce"], name="process nonce")
    require_int(receipt["monotonic_ns"], name="monotonic timestamp", minimum=1)
    _validate_utc(receipt["collection_time_utc"], name="receipt collection time")
    if receipt["profile"] not in contract["profiles"]:
        raise ComputeAuditError("receipt profile differs from v0.3")
    _validate_self_hash(receipt, "receipt_sha256", name="environment receipt")
    if type(receipt["factor_axes"]) is not dict or set(receipt["factor_axes"]) != set(
        collector.FACTOR_AXES
    ):
        raise ComputeAuditError("receipt factor axes differ from v0.3")
    axes = {
        name: _validate_axis(receipt["factor_axes"][name], name=f"{name} factor axis")
        for name in collector.FACTOR_AXES
    }
    _validate_hardware_firmware_os_axes(axes)
    _validate_interpreter_axis(axes["interpreter_runtime"])
    _validate_sumo_traci_axis(axes["sumo_traci_runtime"])
    _validate_loaded_libraries(
        axes["scientific_libraries"],
        profile=receipt["profile"],
        phase=expected_phase,
        contract=contract,
        platform_family=receipt["allocation_identity"].get("platform_family"),
    )
    _validate_numerical_axis(axes["numerical_policy"])
    visible_semantics = axes["numerical_policy"]["evidence"]["cuda_visible_devices_semantics"]
    physical = _validate_physical_instance(receipt["physical_instance_identity"], contract)
    if (
        receipt["physical_instance_identity_sha256"]
        != physical["physical_instance_identity_sha256"]
    ):
        raise ComputeAuditError("top-level physical-instance identity mismatch")
    expected_equivalence = {
        name: axes[name]["identity_sha256"] for name in collector.RUNTIME_EQUIVALENCE_AXES
    }
    if receipt["runtime_equivalence_identity_material"] != expected_equivalence:
        raise ComputeAuditError("runtime-equivalence identity material mismatch")
    require_sha256(
        receipt["runtime_equivalence_identity_sha256"],
        name="runtime-equivalence identity SHA-256",
    )
    if sha256_value(expected_equivalence) != receipt["runtime_equivalence_identity_sha256"]:
        raise ComputeAuditError("runtime-equivalence identity hash mismatch")
    if type(receipt["allocation_identity"]) is not dict:
        raise ComputeAuditError("allocation identity must be an object")
    require_sha256(receipt["allocation_identity_sha256"], name="allocation identity SHA-256")
    if sha256_value(receipt["allocation_identity"]) != receipt["allocation_identity_sha256"]:
        raise ComputeAuditError("allocation identity hash mismatch")
    if receipt["allocation_identity"].get("platform_family") != physical["platform_family"]:
        raise ComputeAuditError("allocation and physical-instance platform families differ")
    expected_platform_system = {
        "LINUX": "Linux",
        "WINDOWS": "Windows",
    }.get(physical["platform_family"])
    if (
        expected_platform_system is not None
        and axes["os_kernel"]["evidence"]["platform_system"] != expected_platform_system
    ):
        raise ComputeAuditError("OS axis and physical-instance platform families differ")
    _allocation_reason_codes(
        receipt["allocation_identity"],
        profile=receipt["profile"],
        physical_axis=axes["physical_hardware"],
        firmware_axis=axes["firmware_driver"],
    )
    visibility = visible_semantics
    selected = receipt["allocation_identity"]["selected_accelerator"]
    if (
        visibility["present"] is not selected["cuda_visible_devices_present"]
        or visibility["token_count"] != selected["cuda_visible_token_count"]
    ):
        raise ComputeAuditError("numerical and allocation CUDA visibility evidence differs")
    token_semantics = visibility["ordered_token_semantics"]
    if token_semantics:
        if (
            len(token_semantics) != 1
            or token_semantics[0]["kind"] != selected["cuda_visible_token_kind"]
            or token_semantics[0]["inventory_match"] is not selected["inventory_match"]
        ):
            raise ComputeAuditError("CUDA token semantics differ from selected-device binding")
    elif selected["cuda_visible_token_kind"] is not None or selected["inventory_match"]:
        raise ComputeAuditError("empty CUDA semantics retained an accelerator binding")
    if type(receipt["process_identity"]) is not dict:
        raise ComputeAuditError("process identity must be an object")
    require_sha256(receipt["process_identity_sha256"], name="process identity SHA-256")
    if sha256_value(receipt["process_identity"]) != receipt["process_identity_sha256"]:
        raise ComputeAuditError("process identity hash mismatch")
    process = require_exact_keys(
        receipt["process_identity"],
        {
            "boot_id_sha256",
            "executable_sha256",
            "parent_process_id",
            "process_id",
            "process_start_ticks",
        },
        name="process identity",
    )
    require_int(process["process_id"], name="process id", minimum=1)
    require_int(process["parent_process_id"], name="parent process id", minimum=0)
    _require_nullable_sha256(process["boot_id_sha256"], name="boot id SHA-256")
    _require_nullable_sha256(process["executable_sha256"], name="executable SHA-256")
    _validate_phase_state(receipt["phase_state"], phase=expected_phase)
    return receipt


def _receipt_evidence_reason_codes(
    receipt: Mapping[str, Any], contract: Mapping[str, Any]
) -> list[str]:
    reasons = []
    physical = receipt["physical_instance_identity"]
    if not physical["physical_host_verifiable"]:
        reasons.append("PHYSICAL_INSTANCE_ANCHOR_EVIDENCE_INCOMPLETE")
    axes = receipt["factor_axes"]
    reasons.extend(
        _validate_loaded_libraries(
            axes["scientific_libraries"],
            profile=receipt["profile"],
            phase=receipt["phase"],
            contract=contract,
            platform_family=receipt["allocation_identity"]["platform_family"],
        )
    )
    reasons.extend(
        _allocation_reason_codes(
            receipt["allocation_identity"],
            profile=receipt["profile"],
            physical_axis=axes["physical_hardware"],
            firmware_axis=axes["firmware_driver"],
        )
    )
    return sorted(set(reasons))


def verify_workload_receipt(
    raw: bytes,
    *,
    contract: dict[str, Any] | None = None,
    contract_raw: bytes | None = None,
    contract_path: Path = collector.DEFAULT_CONTRACT,
) -> dict[str, Any]:
    _, contract_raw = _load_contract(
        contract=contract, contract_raw=contract_raw, contract_path=contract_path
    )
    workload = load_json_bytes(
        raw, name="compute environment workload receipt v0.3", require_canonical=True
    )
    require_exact_keys(workload, WORKLOAD_KEYS, name="workload receipt v0.3")
    if workload["workload_schema_version"] != collector.WORKLOAD_SCHEMA:
        raise ComputeAuditError("workload receipt schema differs from v0.3")
    if workload["contract_sha256"] != sha256_bytes(contract_raw):
        raise ComputeAuditError("workload receipt contract hash differs from v0.3")
    if workload["formal_admission"] is not False:
        raise ComputeAuditError("v0.3 workload receipt cannot claim formal admission")
    if workload["formal_admission_blockers"] != list(collector.HARD_BLOCKERS):
        raise ComputeAuditError("workload receipt blockers differ from v0.3")
    if workload["observation_semantics"] != "CALLER_OBSERVED_NOT_TRUSTED_LAUNCHER_ATTESTED":
        raise ComputeAuditError("workload observation semantics changed")
    for name in ("run_id", "workload_id"):
        require_identifier(workload[name], name=name)
    for field in (
        "checkpoint_input_manifest_sha256",
        "checkpoint_output_manifest_sha256",
        "post_receipt_sha256",
        "pre_receipt_sha256",
        "process_identity_sha256",
        "process_nonce",
        "result_manifest_sha256",
        "rng_post_sha256",
        "rng_pre_sha256",
        "scientific_input_manifest_sha256",
        "workload_command_manifest_sha256",
        "workload_spec_sha256",
    ):
        require_sha256(workload[field], name=field)
    categories = workload["required_post_loaded_library_categories"]
    if (
        type(categories) is not list
        or categories != sorted(set(categories))
        or not set(categories) <= set(collector.LOADED_LIBRARY_CATEGORIES)
    ):
        raise ComputeAuditError(
            "workload-required loaded-library categories are not sorted recognized values"
        )
    require_int(workload["exit_code"], name="workload exit code")
    require_int(
        workload["workload_start_monotonic_ns"],
        name="workload start monotonic timestamp",
        minimum=1,
    )
    require_int(
        workload["workload_end_monotonic_ns"],
        name="workload end monotonic timestamp",
        minimum=1,
    )
    if workload["workload_end_monotonic_ns"] < workload["workload_start_monotonic_ns"]:
        raise ComputeAuditError("workload monotonic bounds are reversed")
    _validate_self_hash(workload, "workload_receipt_sha256", name="workload receipt")
    return workload


def _workload_specific_axes(pre: Mapping[str, Any], post: Mapping[str, Any]) -> dict[str, Any]:
    axes = copy.deepcopy(pre["factor_axes"])
    axes["scientific_libraries"] = copy.deepcopy(post["factor_axes"]["scientific_libraries"])
    return axes


def _scientific_library_transition(
    pre: Mapping[str, Any],
    post: Mapping[str, Any],
    *,
    required_post_categories: Sequence[str],
) -> tuple[dict[str, Any], list[str]]:
    pre_evidence = pre["factor_axes"]["scientific_libraries"]["evidence"]
    post_evidence = post["factor_axes"]["scientific_libraries"]["evidence"]
    reasons: list[str] = []
    for field in ("blas_dispatch", "packages"):
        if pre_evidence[field] != post_evidence[field]:
            reasons.append(f"SCIENTIFIC_RUNTIME_CORE_CHANGED_{field.upper()}")
    pre_loaded = pre_evidence["actual_loaded_dynamic_libraries"]
    post_loaded = post_evidence["actual_loaded_dynamic_libraries"]
    pre_records = {canonical_json_bytes(record): record for record in pre_loaded["records"]}
    post_records = {canonical_json_bytes(record): record for record in post_loaded["records"]}
    removed = sorted(set(pre_records) - set(post_records))
    added = sorted(set(post_records) - set(pre_records))
    if removed:
        reasons.append("LOADED_LIBRARY_MAPPING_REMOVED_OR_CHANGED")
    if any(not post_records[key]["categories"] for key in added):
        reasons.append("UNCLASSIFIED_DYNAMIC_LIBRARY_ADDED")
    pre_threadpool = pre_evidence["threadpool_runtime"]
    post_threadpool = post_evidence["threadpool_runtime"]
    pre_thread_records = {
        canonical_json_bytes(record) for record in pre_threadpool.get("records", [])
    }
    post_thread_records = {
        canonical_json_bytes(record) for record in post_threadpool.get("records", [])
    }
    if not pre_thread_records <= post_thread_records:
        reasons.append("THREADPOOL_RUNTIME_RECORD_REMOVED_OR_CHANGED")
    if pre_threadpool.get("probe_ok") is True and post_threadpool.get("probe_ok") is not True:
        reasons.append("THREADPOOL_RUNTIME_PROBE_REGRESSED")
    for category in required_post_categories:
        if post_loaded["category_counts"].get(category, 0) < 1:
            reasons.append(f"WORKLOAD_REQUIRED_LOADED_LIBRARY_CATEGORY_MISSING_{category.upper()}")
    transition = {
        "added_loaded_library_record_sha256": [sha256_bytes(key) for key in added],
        "added_threadpool_record_sha256": [
            sha256_bytes(key) for key in sorted(post_thread_records - pre_thread_records)
        ],
        "post_loaded_library_records_sha256": post_loaded["records_sha256"],
        "pre_loaded_library_records_sha256": pre_loaded["records_sha256"],
        "removed_loaded_library_record_sha256": [sha256_bytes(key) for key in removed],
        "required_post_loaded_library_categories": list(required_post_categories),
    }
    return transition, sorted(set(reasons))


def _pair_identity_fields(pre: Mapping[str, Any], post: Mapping[str, Any]) -> dict[str, Any]:
    axes = _workload_specific_axes(pre, post)
    runtime_material = {name: axes[name]["identity_sha256"] for name in collector.FACTOR_AXES}
    return {
        "allocation_identity_sha256": pre["allocation_identity_sha256"],
        "firmware_driver_identity_sha256": axes["firmware_driver"]["identity_sha256"],
        "interpreter_runtime_identity_sha256": axes["interpreter_runtime"]["identity_sha256"],
        "numerical_policy_identity_sha256": axes["numerical_policy"]["identity_sha256"],
        "os_kernel_identity_sha256": axes["os_kernel"]["identity_sha256"],
        "physical_hardware_identity_sha256": axes["physical_hardware"]["identity_sha256"],
        "physical_instance_identity_sha256": pre["physical_instance_identity_sha256"],
        "runtime_equivalence_identity_sha256": sha256_value(runtime_material),
        "scientific_libraries_identity_sha256": axes["scientific_libraries"]["identity_sha256"],
        "sumo_traci_runtime_identity_sha256": axes["sumo_traci_runtime"]["identity_sha256"],
        "workload_exposed_firmware_class_identity_sha256": sha256_value(
            axes["firmware_driver"]["evidence"]["workload_exposed_firmware"]
        ),
        "workload_exposed_resource_class_identity_sha256": sha256_value(
            axes["physical_hardware"]["evidence"]["workload_exposed_resources"]
        ),
    }


def _comparison_values(
    pre: Mapping[str, Any],
    post: Mapping[str, Any],
    transition: Mapping[str, Any],
) -> dict[str, Any]:
    axes = _workload_specific_axes(pre, post)
    runtime_material = {name: axes[name]["identity_sha256"] for name in collector.FACTOR_AXES}
    return {
        "allocation_identity": copy.deepcopy(pre["allocation_identity"]),
        "factor_axes": axes,
        "loaded_library_transition": copy.deepcopy(transition),
        "physical_instance_identity": copy.deepcopy(pre["physical_instance_identity"]),
        "runtime_equivalence_identity_material": runtime_material,
    }


def _build_pair(
    *,
    pre: Mapping[str, Any],
    pre_raw: bytes,
    post: Mapping[str, Any],
    post_raw: bytes,
    workload: Mapping[str, Any] | None,
    workload_raw: bytes | None,
    expected_workload_spec_raw_sha256: str,
    expected_scientific_input_manifest_sha256: str,
    contract: Mapping[str, Any],
    contract_raw: bytes,
) -> dict[str, Any]:
    internal_reasons: list[str] = []
    equal_bindings = (
        ("contract_sha256", "CONTRACT_CHANGED"),
        ("run_id", "RUN_ID_CHANGED"),
        ("workload_id", "WORKLOAD_ID_CHANGED"),
        ("workload_spec_sha256", "WORKLOAD_SPEC_CHANGED"),
        (
            "scientific_input_manifest_sha256",
            "SCIENTIFIC_INPUT_MANIFEST_CHANGED",
        ),
        ("process_nonce", "PROCESS_NONCE_CHANGED"),
        ("process_identity", "PROCESS_IDENTITY_CHANGED"),
        ("process_identity_sha256", "PROCESS_IDENTITY_HASH_CHANGED"),
        ("profile", "PROFILE_CHANGED"),
        ("physical_instance_identity", "PHYSICAL_INSTANCE_CHANGED"),
        ("physical_instance_identity_sha256", "PHYSICAL_INSTANCE_HASH_CHANGED"),
        ("allocation_identity", "ALLOCATION_IDENTITY_CHANGED"),
        ("allocation_identity_sha256", "ALLOCATION_IDENTITY_HASH_CHANGED"),
    )
    for field, reason in equal_bindings:
        if pre[field] != post[field]:
            internal_reasons.append(reason)
    for axis in collector.FACTOR_AXES:
        if axis == "scientific_libraries":
            continue
        if pre["factor_axes"][axis] != post["factor_axes"][axis]:
            internal_reasons.append(f"FACTOR_AXIS_CHANGED_{axis.upper()}")
    if pre["workload_spec_sha256"] != expected_workload_spec_raw_sha256:
        internal_reasons.append("EXPECTED_WORKLOAD_SPEC_SHA256_MISMATCH")
    if pre["scientific_input_manifest_sha256"] != expected_scientific_input_manifest_sha256:
        internal_reasons.append("EXPECTED_SCIENTIFIC_INPUT_MANIFEST_SHA256_MISMATCH")
    if pre["monotonic_ns"] >= post["monotonic_ns"]:
        internal_reasons.append("ENV_POST_NOT_STRICTLY_AFTER_ENV_PRE")
    if workload is None or workload_raw is None:
        internal_reasons.append("WORKLOAD_RECEIPT_RAW_REQUIRED")
        required_post_categories = contract["profiles"][pre["profile"]][
            "default_required_post_loaded_library_categories"
        ]
    else:
        required_post_categories = workload["required_post_loaded_library_categories"]
        defaults = contract["profiles"][pre["profile"]][
            "default_required_post_loaded_library_categories"
        ]
        if not set(defaults) <= set(required_post_categories):
            internal_reasons.append("WORKLOAD_REQUIRED_LIBRARY_CATEGORIES_OMIT_PROFILE_DEFAULT")
        for field in (
            "contract_sha256",
            "run_id",
            "workload_id",
            "workload_spec_sha256",
            "scientific_input_manifest_sha256",
            "process_nonce",
            "process_identity_sha256",
        ):
            if workload[field] != pre[field]:
                internal_reasons.append(f"WORKLOAD_{field.upper()}_BINDING_MISMATCH")
        if workload["pre_receipt_sha256"] != sha256_bytes(pre_raw):
            internal_reasons.append("WORKLOAD_PRE_RAW_SHA256_MISMATCH")
        if workload["post_receipt_sha256"] != sha256_bytes(post_raw):
            internal_reasons.append("WORKLOAD_POST_RAW_SHA256_MISMATCH")
        if not (
            pre["monotonic_ns"]
            < workload["workload_start_monotonic_ns"]
            <= workload["workload_end_monotonic_ns"]
            < post["monotonic_ns"]
        ):
            internal_reasons.append("PRE_WORKLOAD_POST_MONOTONIC_ORDER_INVALID")
        pre_checkpoint = pre["phase_state"]["checkpoint_identity"]
        post_checkpoint = post["phase_state"]["checkpoint_identity"]
        if (
            workload["checkpoint_input_manifest_sha256"]
            != pre_checkpoint["checkpoint_input_manifest_sha256"]
        ):
            internal_reasons.append("WORKLOAD_INPUT_CHECKPOINT_BINDING_MISMATCH")
        if (
            workload["checkpoint_output_manifest_sha256"]
            != post_checkpoint["checkpoint_output_manifest_sha256"]
        ):
            internal_reasons.append("WORKLOAD_OUTPUT_CHECKPOINT_BINDING_MISMATCH")
        if workload["rng_pre_sha256"] != pre["phase_state"]["rng_state_sha256"]:
            internal_reasons.append("WORKLOAD_PRE_RNG_BINDING_MISMATCH")
        if workload["rng_post_sha256"] != post["phase_state"]["rng_state_sha256"]:
            internal_reasons.append("WORKLOAD_POST_RNG_BINDING_MISMATCH")
        if workload["exit_code"] != 0:
            internal_reasons.append("WORKLOAD_EXIT_CODE_NOT_ZERO")
    transition, transition_reasons = _scientific_library_transition(
        pre,
        post,
        required_post_categories=required_post_categories,
    )
    internal_reasons.extend(transition_reasons)
    evidence_reasons = sorted(
        set(
            _receipt_evidence_reason_codes(pre, contract)
            + _receipt_evidence_reason_codes(post, contract)
        )
    )
    internal_reasons = sorted(set(internal_reasons))
    identity_fields = _pair_identity_fields(pre, post)
    pair = {
        **identity_fields,
        "comparison_values": _comparison_values(pre, post, transition),
        "contract_sha256": sha256_bytes(contract_raw),
        "eligible": False,
        "evidence_completeness_reason_codes": evidence_reasons,
        "formal_admission": False,
        "internal_consistency": not internal_reasons,
        "internal_consistency_reason_codes": internal_reasons,
        "pair_schema_version": collector.PAIR_SCHEMA,
        "pair_self_hash_semantics": collector.SELF_HASH_SEMANTICS,
        "physical_instance_identity_sha256": pre["physical_instance_identity_sha256"],
        "post_receipt_sha256": sha256_bytes(post_raw),
        "pre_receipt_sha256": sha256_bytes(pre_raw),
        "process_identity_sha256": pre["process_identity_sha256"],
        "process_nonce": pre["process_nonce"],
        "raw_replay_complete": workload is not None and workload_raw is not None,
        "reason_codes": sorted(
            set(collector.HARD_BLOCKERS) | set(evidence_reasons) | set(internal_reasons)
        ),
        "run_id": pre["run_id"],
        "scientific_input_manifest_sha256": pre["scientific_input_manifest_sha256"],
        "workload_id": pre["workload_id"],
        "workload_end_monotonic_ns": (
            workload["workload_end_monotonic_ns"] if workload is not None else None
        ),
        "workload_receipt_sha256": (
            sha256_bytes(workload_raw) if workload_raw is not None else None
        ),
        "workload_start_monotonic_ns": (
            workload["workload_start_monotonic_ns"] if workload is not None else None
        ),
        "workload_spec_sha256": pre["workload_spec_sha256"],
    }
    require_exact_keys(pair, PAIR_KEYS - {"pair_sha256"}, name="provisional v0.3 pair")
    pair["pair_sha256"] = sha256_value(pair)
    return pair


def verify_run(
    *,
    pre_raw: bytes,
    workload_raw: bytes,
    post_raw: bytes,
    expected_workload_spec_raw_sha256: str,
    expected_scientific_input_manifest_sha256: str,
    contract: dict[str, Any] | None = None,
    contract_raw: bytes | None = None,
    contract_path: Path = collector.DEFAULT_CONTRACT,
) -> dict[str, Any]:
    """Replay the exact PRE/workload/POST byte triplet.

    A consistent triplet can establish internal consistency only.  Formal
    admission is fixed false by the authoritative contract.
    """

    require_sha256(
        expected_workload_spec_raw_sha256,
        name="expected workload specification raw SHA-256",
    )
    require_sha256(
        expected_scientific_input_manifest_sha256,
        name="expected scientific input manifest raw SHA-256",
    )
    contract, contract_raw = _load_contract(
        contract=contract, contract_raw=contract_raw, contract_path=contract_path
    )
    pre = verify_receipt(
        pre_raw,
        expected_phase="ENV_PRE",
        contract=contract,
        contract_raw=contract_raw,
    )
    workload = verify_workload_receipt(workload_raw, contract=contract, contract_raw=contract_raw)
    post = verify_receipt(
        post_raw,
        expected_phase="ENV_POST",
        contract=contract,
        contract_raw=contract_raw,
    )
    return _build_pair(
        pre=pre,
        pre_raw=pre_raw,
        post=post,
        post_raw=post_raw,
        workload=workload,
        workload_raw=workload_raw,
        expected_workload_spec_raw_sha256=expected_workload_spec_raw_sha256,
        expected_scientific_input_manifest_sha256=(expected_scientific_input_manifest_sha256),
        contract=contract,
        contract_raw=contract_raw,
    )


def verify(
    *,
    pre_raw: bytes,
    post_raw: bytes,
    expected_workload_spec_raw_sha256: str,
    expected_scientific_input_manifest_sha256: str,
    contract_path: Path = collector.DEFAULT_CONTRACT,
) -> dict[str, Any]:
    """Fail-closed two-receipt adapter for result-sensitivity v0.3.

    It intentionally reports ``WORKLOAD_RECEIPT_RAW_REQUIRED``.  Call
    :func:`verify_run` when the independently retained workload bytes are
    available.
    """

    require_sha256(
        expected_workload_spec_raw_sha256,
        name="expected workload specification raw SHA-256",
    )
    require_sha256(
        expected_scientific_input_manifest_sha256,
        name="expected scientific input manifest raw SHA-256",
    )
    contract, contract_raw = collector.load_authoritative_contract(contract_path)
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
    return _build_pair(
        pre=pre,
        pre_raw=pre_raw,
        post=post,
        post_raw=post_raw,
        workload=None,
        workload_raw=None,
        expected_workload_spec_raw_sha256=expected_workload_spec_raw_sha256,
        expected_scientific_input_manifest_sha256=(expected_scientific_input_manifest_sha256),
        contract=contract,
        contract_raw=contract_raw,
    )


def verify_pair_artifact(
    raw: bytes,
    *,
    pre_raw: bytes,
    workload_raw: bytes,
    post_raw: bytes,
    expected_workload_spec_raw_sha256: str,
    expected_scientific_input_manifest_sha256: str,
    contract_path: Path = collector.DEFAULT_CONTRACT,
) -> dict[str, Any]:
    artifact = load_json_bytes(raw, name="compute environment pair v0.3", require_canonical=True)
    require_exact_keys(artifact, PAIR_KEYS, name="compute environment pair v0.3")
    _validate_self_hash(artifact, "pair_sha256", name="compute environment pair")
    replay = verify_run(
        pre_raw=pre_raw,
        workload_raw=workload_raw,
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=expected_workload_spec_raw_sha256,
        expected_scientific_input_manifest_sha256=(expected_scientific_input_manifest_sha256),
        contract_path=contract_path,
    )
    if canonical_json_bytes(artifact) != canonical_json_bytes(replay):
        raise ComputeAuditError("pair artifact differs from raw PRE/workload/POST replay")
    return artifact


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pre", type=Path, required=True)
    parser.add_argument("--workload", type=Path, required=True)
    parser.add_argument("--post", type=Path, required=True)
    parser.add_argument("--expected-workload-spec-raw-sha256", required=True)
    parser.add_argument("--expected-scientific-input-manifest-sha256", required=True)
    parser.add_argument("--contract", type=Path, default=collector.DEFAULT_CONTRACT)
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        pair = verify_run(
            pre_raw=args.pre.read_bytes(),
            workload_raw=args.workload.read_bytes(),
            post_raw=args.post.read_bytes(),
            expected_workload_spec_raw_sha256=args.expected_workload_spec_raw_sha256,
            expected_scientific_input_manifest_sha256=(
                args.expected_scientific_input_manifest_sha256
            ),
            contract_path=args.contract,
        )
        write_exclusive(args.output, canonical_json_bytes(pair))
    except (ComputeAuditError, OSError) as exc:
        print(f"compute-environment v0.3 verification failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
