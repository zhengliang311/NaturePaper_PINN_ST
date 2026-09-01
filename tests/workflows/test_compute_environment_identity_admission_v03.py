from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import collect_compute_environment_v03 as collector
from scripts.remote import verify_compute_environment_v03 as verifier
from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    sha256_bytes,
    sha256_value,
)

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "configs/environments/compute_environment_identity_contract_v0.3.json"


def _sha(label: str) -> str:
    return sha256_bytes(label.encode("utf-8"))


def _contract() -> tuple[dict[str, Any], bytes]:
    return collector.load_authoritative_contract(CONTRACT_PATH)


def _import_record(name: str, *, available: bool = True) -> dict[str, Any]:
    return {
        "available": available,
        "error_message_sha256": None if available else _sha(f"{name}-missing"),
        "error_type": None if available else "ModuleNotFoundError",
        "module": name,
        "origin_file_name": f"{name}.py" if available else None,
        "origin_file_sha256": _sha(f"{name}-file") if available else None,
        "origin_path_sha256": _sha(f"{name}-path") if available else None,
        "package_version": "1.0" if available else None,
    }


def _path_record(position: int, label: str) -> dict[str, Any]:
    return {
        "exists": True,
        "kind": "directory",
        "position": position,
        "resolved_path_sha256": _sha(label),
    }


def _interpreter() -> dict[str, Any]:
    sys_path = [_path_record(0, "sys-path")]
    empty_environment = {
        "component_count": 0,
        "ordered_components": [],
        "value_present": False,
        "value_sha256": None,
    }
    return {
        "abi_tag": "cpython-311|cpython-311-x86_64-linux-gnu",
        "base_prefix_sha256": _sha("base-prefix"),
        "byte_order": "little",
        "executable_sha256": _sha("python-executable"),
        "implementation": "CPython",
        "major_minor": "3.11",
        "path_environment": {
            "environment": {
                "LD_LIBRARY_PATH": copy.deepcopy(empty_environment),
                "PYTHONPATH": copy.deepcopy(empty_environment),
            },
            "raw_paths_retained": False,
            "sys_path": sys_path,
            "sys_path_sha256": sha256_value(sys_path),
        },
        "pointer_bits": 64,
        "prefix_sha256": _sha("prefix"),
        "version": "3.11.15",
    }


def _sumo_traci() -> dict[str, Any]:
    sumolib = _import_record("sumolib")
    traci = _import_record("traci")
    return {
        "sumo": {
            "binary_path_sha256": _sha("sumo-path"),
            "binary_sha256": _sha("sumo-binary"),
            "exit_code": 0,
            "failure_type": None,
            "first_line_sha256": _sha("sumo-first-line"),
            "header_count": 1,
            "semantic_version": "1.25.0",
            "stderr_empty": True,
            "stderr_sha256": _sha(""),
            "stdout_sha256": _sha("sumo-output"),
            "sumolib": copy.deepcopy(sumolib),
            "traci": copy.deepcopy(traci),
        },
        "sumolib": sumolib,
        "traci": traci,
    }


def _numeric_environment_record() -> dict[str, Any]:
    return {
        "explicit_empty": False,
        "integer_value": None,
        "present": False,
        "safe_exact_value": None,
        "value_sha256": None,
    }


def _numerical_policy() -> dict[str, Any]:
    cuda_visibility = {
        "explicit_empty": True,
        "instance_token_hashes_retained": False,
        "ordered_token_semantics": [],
        "present": True,
        "selection_policy": "EXPLICIT_EMPTY",
        "token_count": 0,
    }
    return {
        "cuda_visible_devices_semantics": {
            **cuda_visibility,
            "semantics_sha256": sha256_value(cuda_visibility),
        },
        "numpy": {"available": True, "error_policy": {}, "version": "2.2.0"},
        "python_hash_seed": _numeric_environment_record(),
        "seed_application_attestation_implemented": False,
        "seed_registry_sha256": _sha("seed-registry"),
        "thread_environment": {
            name: _numeric_environment_record() for name in collector.THREAD_ENVIRONMENT
        },
        "torch": {
            "available": False,
            "build": None,
            "compile_policy": None,
            "determinism": None,
            "dtype_policy": None,
            "thread_policy": None,
        },
    }


def _loaded_library_record(category: str) -> dict[str, Any]:
    file_names = {
        "cublas": "libcublas.so.12",
        "cuda_driver": "libcuda.so.1",
        "cuda_runtime": "libcudart.so.12",
        "elf_or_pe_loader": "ld-linux-x86-64.so.2",
        "glibc_or_ucrt": "libc.so.6",
        "libstdcxx_or_msvc_runtime": "libstdc++.so.6",
        "nccl": "libnccl.so.2",
        "python_runtime": "libpython3.11.so.1.0",
        "torch": "libtorch.so",
    }
    return {
        "categories": [category],
        "file_name": file_names[category],
        "file_sha256": _sha(f"{category}-file"),
        "resolved_path_sha256": _sha(f"{category}-path"),
    }


def _scientific_libraries(*, platform_family: str = "LINUX") -> dict[str, Any]:
    categories = (
        "elf_or_pe_loader",
        "glibc_or_ucrt",
        "libstdcxx_or_msvc_runtime",
        "python_runtime",
    )
    records = sorted(
        [_loaded_library_record(category) for category in categories],
        key=canonical_json_bytes,
    )
    category_counts = {
        category: sum(category in record["categories"] for record in records)
        for category in collector.LOADED_LIBRARY_CATEGORIES
    }
    return {
        "actual_loaded_dynamic_libraries": {
            "category_counts": category_counts,
            "probe_method": (
                "WINDOWS_ENUM_PROCESS_MODULES" if platform_family == "WINDOWS" else "PROC_SELF_MAPS"
            ),
            "probe_ok": True,
            "records": records,
            "records_sha256": sha256_value(records),
            "unhashed_mapping_count": 0,
        },
        "blas_dispatch": {
            "error_message_sha256": None,
            "error_type": None,
            "numpy_available": True,
            "probe_completed": True,
            "show_config_sha256": _sha("numpy-config"),
            "show_runtime_sha256": _sha("numpy-runtime"),
        },
        "packages": [
            _import_record("numpy"),
            _import_record("pandas"),
            _import_record("scipy"),
            _import_record("torch", available=False),
        ],
        "threadpool_runtime": {
            "error_message_sha256": None,
            "error_type": None,
            "probe_ok": True,
            "records": [],
            "records_sha256": sha256_value([]),
        },
    }


def _axes(
    *,
    logical_cpu_count: int = 4,
    allocation: dict[str, Any] | None = None,
    profile: str = "STRICT_CPU_REF",
) -> dict[str, Any]:
    allocation = allocation or _allocation(logical_cpu_count=logical_cpu_count)
    numa_body = {
        "logical_processor_count": logical_cpu_count,
        "logical_processors_per_core_counts": [2] * (logical_cpu_count // 2),
        "logical_processors_per_node_counts": [logical_cpu_count],
        "logical_processors_per_socket_counts": [logical_cpu_count],
        "numa_node_count": 1,
        "physical_core_count": logical_cpu_count // 2,
        "probe_ok": True,
        "socket_count": 1,
    }
    evidence = {
        "physical_hardware": {
            "cpu": {
                "architecture": "x86_64",
                "family": "6",
                "flags": ["avx2"],
                "logical_cpu_count": logical_cpu_count,
                "model": "1",
                "model_name": "synthetic-cpu",
                "sockets": "1",
                "stepping": "1",
                "threads_per_core": "2",
                "vendor": "GenuineIntel",
            },
            "gpu": {"count": 0, "device_classes": [], "probe_ok": False},
            "numa": {
                **numa_body,
                "topology_class_sha256": sha256_value(numa_body),
            },
            "workload_exposed_resources": collector.workload_exposed_resource_hardware_class(
                allocation, profile=profile
            ),
        },
        "firmware_driver": {
            "bios_date_sha256": _sha("bios-date"),
            "bios_vendor_sha256": _sha("bios-vendor"),
            "bios_version_sha256": _sha("bios-version"),
            "cpu_microcode": "0x1",
            "gpu_driver_and_vbios": [],
            "nvidia_probe_ok": False,
            "workload_exposed_firmware": collector.workload_exposed_firmware_class(
                allocation, profile=profile
            ),
        },
        "os_kernel": {
            "architecture": "x86_64",
            "deployment_boundary": {
                "container_image_digest": None,
                "container_image_digest_trusted": False,
                "deployment_class": "NON_CONTAINERIZED_OR_UNOBSERVED_VM_BOUNDARY",
            },
            "libc_name": ("ucrt" if allocation["platform_family"] == "WINDOWS" else "glibc"),
            "libc_version": "10" if allocation["platform_family"] == "WINDOWS" else "2.39",
            "linux_os_release_sha256": (
                None if allocation["platform_family"] == "WINDOWS" else _sha("os-release")
            ),
            "linux_proc_version_sha256": (
                None if allocation["platform_family"] == "WINDOWS" else _sha("proc-version")
            ),
            "platform_release": "synthetic",
            "platform_system": (
                "Windows" if allocation["platform_family"] == "WINDOWS" else "Linux"
            ),
            "platform_version_sha256": _sha("platform-version"),
            "python_platform_sha256": _sha("python-platform"),
        },
        "interpreter_runtime": _interpreter(),
        "sumo_traci_runtime": _sumo_traci(),
        "scientific_libraries": _scientific_libraries(
            platform_family=allocation["platform_family"]
        ),
        "numerical_policy": _numerical_policy(),
    }
    return {
        name: {"evidence": evidence[name], "identity_sha256": sha256_value(evidence[name])}
        for name in collector.FACTOR_AXES
    }


def _physical(platform_family: str = "LINUX", *, suffix: str = "a") -> dict[str, Any]:
    if platform_family == "WINDOWS":
        pairs = (
            ("WINDOWS_MACHINE_GUID", "OS_INSTALLATION"),
            ("WINDOWS_SMBIOS_UUID", "SMBIOS"),
        )
    else:
        pairs = (
            ("LINUX_MACHINE_ID", "OS_INSTALLATION"),
            ("DMI_PRODUCT_UUID", "SMBIOS"),
        )
    anchors = [
        {
            "anchor_group": group,
            "kind": kind,
            "probe_ok": True,
            "value_sha256": _sha(f"{kind}-{suffix}"),
        }
        for kind, group in pairs
    ]
    successful = [
        {
            "anchor_group": record["anchor_group"],
            "kind": record["kind"],
            "value_sha256": record["value_sha256"],
        }
        for record in anchors
    ]
    successful.sort(key=lambda record: record["kind"])
    groups = sorted({record["anchor_group"] for record in successful})
    material = {"anchors": successful, "platform_family": platform_family}
    return {
        "anchors": anchors,
        "identity_material": material,
        "independent_anchor_group_count": len(groups),
        "independent_anchor_groups": groups,
        "physical_host_verifiable": True,
        "physical_instance_identity_sha256": sha256_value(material),
        "platform_family": platform_family,
    }


def _windows_groups(*, logical_cpu_count: int, complete: bool) -> dict[str, Any]:
    if complete:
        return {
            "active_processor_counts": [64, logical_cpu_count - 64],
            "active_processor_group_count": 2,
            "cpu_set_ids": [0, 64],
            "cpu_set_probe_complete": True,
            "group_aware_evidence_complete": True,
            "group_probe_ok": True,
            "legacy_process_affinity": {"logical_cpu_ids": None, "probe_ok": False},
            "observed_thread_count": 2,
            "process_thread_count": 2,
            "process_group_ids": [0, 1],
            "required": True,
            "thread_enumeration_complete": True,
            "thread_group_affinities": [
                {
                    "group_id": 0,
                    "mask_hex": "1",
                    "thread_id_sha256": _sha("thread-0"),
                },
                {
                    "group_id": 1,
                    "mask_hex": "1",
                    "thread_id_sha256": _sha("thread-1"),
                },
            ],
        }
    return {
        "active_processor_counts": [64, logical_cpu_count - 64],
        "active_processor_group_count": 2,
        "cpu_set_ids": None,
        "cpu_set_probe_complete": False,
        "group_aware_evidence_complete": False,
        "group_probe_ok": True,
        "legacy_process_affinity": {"logical_cpu_ids": None, "probe_ok": False},
        "observed_thread_count": 0,
        "process_thread_count": None,
        "process_group_ids": [0, 1],
        "required": True,
        "thread_enumeration_complete": False,
        "thread_group_affinities": [],
    }


def _allocation(
    *, platform_family: str = "LINUX", logical_cpu_count: int = 4, groups_complete: bool = False
) -> dict[str, Any]:
    topology_records = [
        {
            "core_id": cpu // 2,
            "logical_cpu_id": cpu,
            "numa_node_id": 0,
            "socket_id": 0,
        }
        for cpu in range(logical_cpu_count)
    ]
    topology_records.sort(key=canonical_json_bytes)
    memory_records = [{"memory_total_bytes": 32 * 1024**3, "numa_node_id": 0}]
    windows = (
        _windows_groups(logical_cpu_count=logical_cpu_count, complete=groups_complete)
        if platform_family == "WINDOWS"
        else {
            "active_processor_counts": [],
            "active_processor_group_count": None,
            "cpu_set_ids": None,
            "cpu_set_probe_complete": False,
            "group_aware_evidence_complete": False,
            "group_probe_ok": False,
            "legacy_process_affinity": {"logical_cpu_ids": None, "probe_ok": False},
            "observed_thread_count": 0,
            "process_thread_count": None,
            "process_group_ids": [],
            "required": False,
            "thread_enumeration_complete": False,
            "thread_group_affinities": [],
        }
    )
    return {
        "execution_boundary": {
            "attestation_implemented": False,
            "container_environment_sha256": None,
            "docker_marker_present": False,
            "kubernetes_service_environment_present": False,
            "mountinfo_sha256": _sha("mountinfo"),
            "namespaces": {
                name: {
                    "probe_ok": True,
                    "target_sha256": _sha(f"namespace-{name}"),
                }
                for name in ("cgroup", "ipc", "mnt", "net", "pid", "time", "user", "uts")
            },
            "proc_1_cgroup_sha256": _sha("proc-1-cgroup"),
            "proc_self_cgroup_sha256": _sha("proc-self-cgroup"),
            "wsl_distribution_name_sha256": None,
            "wsl_interop_sha256": None,
            "wsl_kernel_detected": False,
        },
        "linux": (
            {
                "cgroup": {
                    "controllers": "UNIFIED",
                    "cpus_effective": f"0-{logical_cpu_count - 1}",
                    "mems_effective": "0",
                    "path_sha256": _sha("cgroup-path"),
                    "probe_ok": True,
                    "version": 2,
                },
                "process_affinity": {
                    "logical_cpu_ids": list(range(logical_cpu_count)),
                    "probe_ok": True,
                },
                "proc_status": {
                    "cpus_allowed_list": f"0-{logical_cpu_count - 1}",
                    "mems_allowed_list": "0",
                },
                "resource_topology": {
                    "cgroup_memory_policy": {
                        "memory_high": {"bytes": None, "kind": "UNLIMITED"},
                        "memory_max": {"bytes": 16 * 1024**3, "kind": "FINITE"},
                        "memory_swap_max": {"bytes": 8 * 1024**3, "kind": "FINITE"},
                    },
                    "cpu_topology_probe_ok": True,
                    "cpu_topology_records": topology_records,
                    "cpu_topology_records_sha256": sha256_value(topology_records),
                    "memory_node_probe_ok": True,
                    "memory_node_records": memory_records,
                    "memory_node_records_sha256": sha256_value(memory_records),
                    "smt_active": 1,
                    "smt_control": "on",
                    "static_policy_probe_complete": True,
                },
            }
            if platform_family == "LINUX"
            else None
        ),
        "logical_cpu_count": logical_cpu_count,
        "nvidia_device_inventory": {
            "devices": [],
            "exit_code": None,
            "failure_type": "COMMAND_NOT_FOUND",
            "probe_ok": False,
            "stderr_sha256": _sha(""),
            "stdout_sha256": _sha(""),
        },
        "platform_family": platform_family,
        "scheduler_environment": {
            name: {"present": False, "value_sha256": None}
            for name in collector.SCHEDULER_ENVIRONMENT
        },
        "scheduler_job_id_sha256": None,
        "selected_accelerator": {
            "binding_complete": True,
            "cuda_visible_devices_present": True,
            "cuda_visible_devices_sha256": _sha(""),
            "cuda_visible_token_count": 0,
            "cuda_visible_token_kind": None,
            "cuda_visible_token_sha256": [],
            "cuda_visible_value_is_single_trimmed_token": False,
            "error_message_sha256": None,
            "error_type": None,
            "inventory_match": False,
            "requested_device_ordinal": None,
            "runtime_current_device_ordinal": None,
            "runtime_properties": None,
            "selected_inventory_binding": None,
        },
        "windows_processor_groups": windows,
    }


def _phase_state(phase: str) -> dict[str, Any]:
    checkpoint = {
        "checkpoint_input_manifest_sha256": _sha("checkpoint-input"),
        "checkpoint_output_manifest_sha256": (
            _sha("checkpoint-output") if phase == "ENV_POST" else None
        ),
        "observation_semantics": "CALLER_DECLARATION_NOT_ARTIFACT_REPLAY",
    }
    rng = {
        "numpy_legacy_global_state_sha256": _sha(f"numpy-rng-{phase}"),
        "python_random_state_sha256": _sha(f"python-rng-{phase}"),
        "torch_cpu_rng_state_sha256": None,
        "torch_cuda_probe_error_message_sha256": None,
        "torch_cuda_probe_error_type": None,
        "torch_cuda_rng_state_sha256": [],
    }
    return {
        "checkpoint_identity": checkpoint,
        "checkpoint_identity_sha256": sha256_value(checkpoint),
        "rng_state": rng,
        "rng_state_sha256": sha256_value(rng),
    }


def _receipt(
    *,
    phase: str,
    monotonic_ns: int,
    axes: dict[str, Any] | None = None,
    physical: dict[str, Any] | None = None,
    allocation: dict[str, Any] | None = None,
    profile: str = "STRICT_CPU_REF",
) -> dict[str, Any]:
    _, contract_raw = _contract()
    physical = copy.deepcopy(physical or _physical())
    allocation = copy.deepcopy(allocation or _allocation())
    axes = copy.deepcopy(
        axes
        or _axes(
            logical_cpu_count=allocation["logical_cpu_count"],
            allocation=allocation,
            profile=profile,
        )
    )
    process = {
        "boot_id_sha256": _sha("boot"),
        "executable_sha256": _sha("python"),
        "parent_process_id": 11,
        "process_id": 22,
        "process_start_ticks": 33,
    }
    equivalence = {name: axes[name]["identity_sha256"] for name in collector.FACTOR_AXES}
    receipt = {
        "allocation_identity": allocation,
        "allocation_identity_sha256": sha256_value(allocation),
        "collection_time_utc": "2026-08-29T00:00:00Z",
        "contract_sha256": sha256_bytes(contract_raw),
        "evidence_mode": collector.EVIDENCE_MODE,
        "factor_axes": axes,
        "formal_admission": False,
        "formal_admission_blockers": list(collector.HARD_BLOCKERS),
        "monotonic_ns": monotonic_ns,
        "phase": phase,
        "phase_state": _phase_state(phase),
        "physical_instance_identity": physical,
        "physical_instance_identity_sha256": physical["physical_instance_identity_sha256"],
        "process_identity": process,
        "process_identity_sha256": sha256_value(process),
        "process_nonce": _sha("process-nonce"),
        "profile": profile,
        "receipt_schema_version": collector.RECEIPT_SCHEMA,
        "receipt_self_hash_semantics": collector.SELF_HASH_SEMANTICS,
        "run_id": "run_01",
        "scientific_input_manifest_sha256": _sha("scientific-inputs"),
        "runtime_equivalence_identity_material": equivalence,
        "runtime_equivalence_identity_sha256": sha256_value(equivalence),
        "workload_id": "workload_01",
        "workload_spec_sha256": _sha("workload-spec"),
    }
    receipt["receipt_sha256"] = sha256_value(receipt)
    return receipt


def _refresh_receipt(receipt: dict[str, Any]) -> None:
    for name in collector.FACTOR_AXES:
        receipt["factor_axes"][name]["identity_sha256"] = sha256_value(
            receipt["factor_axes"][name]["evidence"]
        )
    equivalence = {
        name: receipt["factor_axes"][name]["identity_sha256"] for name in collector.FACTOR_AXES
    }
    receipt["runtime_equivalence_identity_material"] = equivalence
    receipt["runtime_equivalence_identity_sha256"] = sha256_value(equivalence)
    receipt["allocation_identity_sha256"] = sha256_value(receipt["allocation_identity"])
    receipt["process_identity_sha256"] = sha256_value(receipt["process_identity"])
    receipt["receipt_sha256"] = sha256_value(
        {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    )


def _workload(pre_raw: bytes, post_raw: bytes) -> dict[str, Any]:
    pre = json.loads(pre_raw)
    post = json.loads(post_raw)
    workload = {
        "checkpoint_input_manifest_sha256": _sha("checkpoint-input"),
        "checkpoint_output_manifest_sha256": _sha("checkpoint-output"),
        "contract_sha256": pre["contract_sha256"],
        "exit_code": 0,
        "formal_admission": False,
        "formal_admission_blockers": list(collector.HARD_BLOCKERS),
        "observation_semantics": "CALLER_OBSERVED_NOT_TRUSTED_LAUNCHER_ATTESTED",
        "post_receipt_sha256": sha256_bytes(post_raw),
        "pre_receipt_sha256": sha256_bytes(pre_raw),
        "process_identity_sha256": pre["process_identity_sha256"],
        "process_nonce": pre["process_nonce"],
        "result_manifest_sha256": _sha("result-manifest"),
        "required_post_loaded_library_categories": _contract()[0]["profiles"][pre["profile"]][
            "default_required_post_loaded_library_categories"
        ],
        "rng_post_sha256": post["phase_state"]["rng_state_sha256"],
        "rng_pre_sha256": pre["phase_state"]["rng_state_sha256"],
        "run_id": pre["run_id"],
        "scientific_input_manifest_sha256": _sha("scientific-inputs"),
        "workload_command_manifest_sha256": _sha("workload-command"),
        "workload_end_monotonic_ns": 300,
        "workload_id": pre["workload_id"],
        "workload_schema_version": collector.WORKLOAD_SCHEMA,
        "workload_spec_sha256": pre["workload_spec_sha256"],
        "workload_start_monotonic_ns": 200,
    }
    workload["workload_receipt_sha256"] = sha256_value(workload)
    return workload


def _raw_triplet() -> tuple[bytes, bytes, bytes]:
    pre_raw = canonical_json_bytes(_receipt(phase="ENV_PRE", monotonic_ns=100))
    post_raw = canonical_json_bytes(_receipt(phase="ENV_POST", monotonic_ns=400))
    workload_raw = canonical_json_bytes(_workload(pre_raw, post_raw))
    return pre_raw, workload_raw, post_raw


def _add_post_library(receipt: dict[str, Any], category: str | None) -> None:
    loaded = receipt["factor_axes"]["scientific_libraries"]["evidence"][
        "actual_loaded_dynamic_libraries"
    ]
    label = category or "unclassified"
    record = (
        {
            "categories": [],
            "file_name": "opaque_lazy_mapping.so",
            "file_sha256": _sha(f"{label}-lazy-file"),
            "resolved_path_sha256": _sha(f"{label}-lazy-path"),
        }
        if category is None
        else _loaded_library_record(category)
    )
    loaded["records"].append(record)
    loaded["records"].sort(key=canonical_json_bytes)
    if category is not None:
        loaded["category_counts"][category] += 1
    loaded["records_sha256"] = sha256_value(loaded["records"])
    _refresh_receipt(receipt)


def test_authoritative_contract_has_seven_independent_factor_axes() -> None:
    contract, raw = _contract()
    assert sha256_bytes(raw) == collector.EXPECTED_CONTRACT_SHA256
    assert contract["factor_axes"] == list(collector.FACTOR_AXES)
    assert len(contract["factor_axes"]) == 7
    assert contract["formal_admission_policy"]["formal_admission"] is False
    pytorch_policy = contract["pytorch_identity_policy"]
    assert pytorch_policy["cuda_visible_device_hardware_class_excluded_from_numerical_axis"]
    assert pytorch_policy["cuda_visible_device_instance_tokens_excluded_from_numerical_axis"]
    assert pytorch_policy["cuda_visible_device_semantics_required_in_numerical_axis"]


def test_complete_raw_triplet_is_internally_consistent_but_never_formal() -> None:
    pre_raw, workload_raw, post_raw = _raw_triplet()
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=workload_raw,
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert pair["internal_consistency"] is True
    assert pair["raw_replay_complete"] is True
    assert pair["formal_admission"] is False
    assert pair["eligible"] is False
    assert set(collector.HARD_BLOCKERS) <= set(pair["reason_codes"])
    assert pair["evidence_completeness_reason_codes"] == ["WALL_CLOCK_RESOURCE_POLICY_INCOMPLETE"]


@pytest.mark.parametrize("field", ["cpu_microcode", "bios_version_sha256"])
def test_equal_missing_firmware_fields_are_not_treated_as_complete_identity(
    field: str,
) -> None:
    pre = _receipt(phase="ENV_PRE", monotonic_ns=100)
    post = _receipt(phase="ENV_POST", monotonic_ns=400)
    for receipt in (pre, post):
        receipt["factor_axes"]["firmware_driver"]["evidence"][field] = None
        _refresh_receipt(receipt)
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=canonical_json_bytes(_workload(pre_raw, post_raw)),
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert pair["internal_consistency"] is True
    assert "FIRMWARE_IDENTITY_INCOMPLETE" in pair["evidence_completeness_reason_codes"]


def test_pair_exposes_all_seven_axis_digests_and_three_aggregate_identities() -> None:
    pre_raw, workload_raw, post_raw = _raw_triplet()
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=workload_raw,
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    fields = {
        "physical_hardware_identity_sha256",
        "firmware_driver_identity_sha256",
        "os_kernel_identity_sha256",
        "interpreter_runtime_identity_sha256",
        "sumo_traci_runtime_identity_sha256",
        "scientific_libraries_identity_sha256",
        "numerical_policy_identity_sha256",
        "physical_instance_identity_sha256",
        "runtime_equivalence_identity_sha256",
        "allocation_identity_sha256",
    }
    assert fields <= set(pair)
    assert all(len(pair[field]) == 64 for field in fields)
    assert pair["workload_start_monotonic_ns"] == 200
    assert pair["workload_end_monotonic_ns"] == 300
    assert pair["scientific_input_manifest_sha256"] == _sha("scientific-inputs")
    assert pair["workload_exposed_resource_class_identity_sha256"] == sha256_value(
        pair["comparison_values"]["factor_axes"]["physical_hardware"]["evidence"][
            "workload_exposed_resources"
        ]
    )
    assert pair["workload_exposed_firmware_class_identity_sha256"] == sha256_value(
        pair["comparison_values"]["factor_axes"]["firmware_driver"]["evidence"][
            "workload_exposed_firmware"
        ]
    )


def test_recognized_post_lazy_library_load_is_monotonic_and_uses_post_closure_identity() -> None:
    pre = _receipt(phase="ENV_PRE", monotonic_ns=100)
    post = _receipt(phase="ENV_POST", monotonic_ns=400)
    _add_post_library(post, "cublas")
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=canonical_json_bytes(_workload(pre_raw, post_raw)),
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert pair["internal_consistency"] is True
    assert (
        pair["scientific_libraries_identity_sha256"]
        == post["factor_axes"]["scientific_libraries"]["identity_sha256"]
    )
    assert pair["runtime_equivalence_identity_sha256"] != pre["runtime_equivalence_identity_sha256"]
    assert pair["comparison_values"]["loaded_library_transition"][
        "added_loaded_library_record_sha256"
    ]


def test_unclassified_post_lazy_library_is_rejected_as_unknown_drift() -> None:
    pre = _receipt(phase="ENV_PRE", monotonic_ns=100)
    post = _receipt(phase="ENV_POST", monotonic_ns=400)
    _add_post_library(post, None)
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=canonical_json_bytes(_workload(pre_raw, post_raw)),
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert pair["internal_consistency"] is False
    assert "UNCLASSIFIED_DYNAMIC_LIBRARY_ADDED" in pair["internal_consistency_reason_codes"]


def test_pre_loaded_library_removal_is_rejected() -> None:
    pre = _receipt(phase="ENV_PRE", monotonic_ns=100)
    post = _receipt(phase="ENV_POST", monotonic_ns=400)
    loaded = post["factor_axes"]["scientific_libraries"]["evidence"][
        "actual_loaded_dynamic_libraries"
    ]
    removed = loaded["records"].pop()
    loaded["category_counts"][removed["categories"][0]] -= 1
    loaded["records_sha256"] = sha256_value(loaded["records"])
    _refresh_receipt(post)
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=canonical_json_bytes(_workload(pre_raw, post_raw)),
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert "LOADED_LIBRARY_MAPPING_REMOVED_OR_CHANGED" in pair["internal_consistency_reason_codes"]


def test_single_device_gpu_profile_does_not_unconditionally_require_nccl() -> None:
    profile = _contract()[0]["profiles"]["STRICT_GPU_REF"]
    assert "nccl" not in profile["required_pre_loaded_library_categories"]
    assert "nccl" not in profile["default_required_post_loaded_library_categories"]
    assert profile["nccl_policy"].startswith("REQUIRED_ONLY_WHEN_EXPLICITLY_BOUND")


def test_two_receipt_adapter_fails_closed_without_raw_workload_receipt() -> None:
    pre_raw, _, post_raw = _raw_triplet()
    pair = verifier.verify(
        pre_raw=pre_raw,
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert pair["raw_replay_complete"] is False
    assert pair["internal_consistency"] is False
    assert "WORKLOAD_RECEIPT_RAW_REQUIRED" in pair["reason_codes"]
    assert pair["workload_receipt_sha256"] is None


def test_physical_instance_is_independent_from_runtime_equivalence_and_allocation() -> None:
    first = _receipt(phase="ENV_PRE", monotonic_ns=100, physical=_physical(suffix="a"))
    second = _receipt(phase="ENV_PRE", monotonic_ns=100, physical=_physical(suffix="b"))
    first_verified = verifier.verify_receipt(
        canonical_json_bytes(first), expected_phase="ENV_PRE", contract_path=CONTRACT_PATH
    )
    second_verified = verifier.verify_receipt(
        canonical_json_bytes(second), expected_phase="ENV_PRE", contract_path=CONTRACT_PATH
    )
    assert (
        first_verified["physical_instance_identity_sha256"]
        != second_verified["physical_instance_identity_sha256"]
    )
    assert (
        first_verified["runtime_equivalence_identity_sha256"]
        == second_verified["runtime_equivalence_identity_sha256"]
    )
    assert (
        first_verified["allocation_identity_sha256"]
        == second_verified["allocation_identity_sha256"]
    )


def test_exact_cpu_ids_can_change_when_exposed_resource_class_is_equal() -> None:
    first_allocation = _allocation(logical_cpu_count=8)
    first_allocation["linux"]["cgroup"]["cpus_effective"] = "0-3"
    first_allocation["linux"]["process_affinity"]["logical_cpu_ids"] = [0, 1, 2, 3]
    first_allocation["linux"]["proc_status"]["cpus_allowed_list"] = "0-3"
    axes = _axes(logical_cpu_count=8, allocation=first_allocation)
    first = _receipt(phase="ENV_PRE", monotonic_ns=100, axes=axes, allocation=first_allocation)
    second_allocation = copy.deepcopy(first_allocation)
    second_allocation["linux"]["cgroup"]["cpus_effective"] = "4-7"
    second_allocation["linux"]["process_affinity"]["logical_cpu_ids"] = [4, 5, 6, 7]
    second_allocation["linux"]["proc_status"]["cpus_allowed_list"] = "4-7"
    first_class = collector.workload_exposed_resource_hardware_class(
        first_allocation, profile="STRICT_CPU_REF"
    )
    second_class = collector.workload_exposed_resource_hardware_class(
        second_allocation, profile="STRICT_CPU_REF"
    )
    assert first_class == second_class
    second = _receipt(phase="ENV_PRE", monotonic_ns=100, axes=axes, allocation=second_allocation)
    first_verified = verifier.verify_receipt(
        canonical_json_bytes(first), expected_phase="ENV_PRE", contract_path=CONTRACT_PATH
    )
    second_verified = verifier.verify_receipt(
        canonical_json_bytes(second), expected_phase="ENV_PRE", contract_path=CONTRACT_PATH
    )
    assert (
        first_verified["allocation_identity_sha256"]
        != second_verified["allocation_identity_sha256"]
    )
    assert (
        first_verified["physical_instance_identity_sha256"]
        == second_verified["physical_instance_identity_sha256"]
    )
    assert (
        first_verified["runtime_equivalence_identity_sha256"]
        == second_verified["runtime_equivalence_identity_sha256"]
    )


def test_different_slurm_cgroup_instance_does_not_change_os_axis() -> None:
    first = _receipt(phase="ENV_PRE", monotonic_ns=100)
    second = copy.deepcopy(first)
    second["allocation_identity"]["linux"]["cgroup"]["path_sha256"] = _sha("other-slurm-cgroup")
    second["allocation_identity"]["scheduler_job_id_sha256"] = _sha("other-job")
    second["allocation_identity"]["scheduler_environment"]["SLURM_JOB_ID"] = {
        "present": True,
        "value_sha256": _sha("other-job"),
    }
    _refresh_receipt(second)
    first_verified = verifier.verify_receipt(
        canonical_json_bytes(first),
        expected_phase="ENV_PRE",
        contract_path=CONTRACT_PATH,
    )
    second_verified = verifier.verify_receipt(
        canonical_json_bytes(second),
        expected_phase="ENV_PRE",
        contract_path=CONTRACT_PATH,
    )
    assert first_verified["factor_axes"]["os_kernel"] == second_verified["factor_axes"]["os_kernel"]
    assert (
        first_verified["runtime_equivalence_identity_sha256"]
        == second_verified["runtime_equivalence_identity_sha256"]
    )
    assert (
        first_verified["allocation_identity_sha256"]
        != second_verified["allocation_identity_sha256"]
    )


def test_pre_post_namespace_instance_drift_fails_allocation_binding() -> None:
    pre = _receipt(phase="ENV_PRE", monotonic_ns=100)
    post = _receipt(phase="ENV_POST", monotonic_ns=400)
    post["allocation_identity"]["execution_boundary"]["namespaces"]["mnt"]["target_sha256"] = _sha(
        "other-namespace-mnt"
    )
    _refresh_receipt(post)
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=canonical_json_bytes(_workload(pre_raw, post_raw)),
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert "ALLOCATION_IDENTITY_CHANGED" in pair["internal_consistency_reason_codes"]
    assert pair["internal_consistency"] is False


def test_real_kernel_release_change_changes_only_os_axis_and_runtime_composite() -> None:
    first = _receipt(phase="ENV_PRE", monotonic_ns=100)
    second = copy.deepcopy(first)
    second["factor_axes"]["os_kernel"]["evidence"]["platform_release"] = "other-kernel"
    _refresh_receipt(second)
    assert (
        first["factor_axes"]["os_kernel"]["identity_sha256"]
        != second["factor_axes"]["os_kernel"]["identity_sha256"]
    )
    assert (
        first["runtime_equivalence_identity_sha256"]
        != second["runtime_equivalence_identity_sha256"]
    )
    assert first["allocation_identity_sha256"] == second["allocation_identity_sha256"]


def test_hardware_axis_change_changes_runtime_equivalence_but_not_host_anchor() -> None:
    first = _receipt(phase="ENV_PRE", monotonic_ns=100)
    second = copy.deepcopy(first)
    second["factor_axes"]["physical_hardware"]["evidence"]["cpu"]["flags"].append("avx512f")
    _refresh_receipt(second)
    assert first["physical_instance_identity_sha256"] == second["physical_instance_identity_sha256"]
    assert (
        first["runtime_equivalence_identity_sha256"]
        != second["runtime_equivalence_identity_sha256"]
    )
    assert (
        first["factor_axes"]["physical_hardware"]["identity_sha256"]
        != second["factor_axes"]["physical_hardware"]["identity_sha256"]
    )


def test_windows_above_64_processors_is_fail_closed_when_group_evidence_incomplete() -> None:
    physical = _physical("WINDOWS")
    allocation = _allocation(
        platform_family="WINDOWS", logical_cpu_count=128, groups_complete=False
    )
    axes = _axes(logical_cpu_count=128, allocation=allocation)
    pre = _receipt(
        phase="ENV_PRE",
        monotonic_ns=100,
        axes=axes,
        physical=physical,
        allocation=allocation,
    )
    post = _receipt(
        phase="ENV_POST",
        monotonic_ns=400,
        axes=axes,
        physical=physical,
        allocation=allocation,
    )
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=canonical_json_bytes(_workload(pre_raw, post_raw)),
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert (
        "WINDOWS_PROCESSOR_GROUP_EVIDENCE_INCOMPLETE" in pair["evidence_completeness_reason_codes"]
    )
    assert pair["formal_admission"] is False


def test_windows_group_completeness_cannot_be_self_asserted() -> None:
    allocation = _allocation(
        platform_family="WINDOWS", logical_cpu_count=128, groups_complete=False
    )
    axes = _axes(logical_cpu_count=128, allocation=allocation)
    allocation["windows_processor_groups"]["group_aware_evidence_complete"] = True
    receipt = _receipt(
        phase="ENV_PRE",
        monotonic_ns=100,
        axes=axes,
        physical=_physical("WINDOWS"),
        allocation=allocation,
    )
    with pytest.raises(ComputeAuditError, match="completeness claim"):
        verifier._receipt_evidence_reason_codes(receipt, _contract()[0])


def test_complete_windows_group_evidence_is_structurally_replayed_but_not_formal() -> None:
    physical = _physical("WINDOWS")
    allocation = _allocation(platform_family="WINDOWS", logical_cpu_count=128, groups_complete=True)
    axes = _axes(logical_cpu_count=128, allocation=allocation)
    pre = _receipt(
        phase="ENV_PRE", monotonic_ns=100, axes=axes, physical=physical, allocation=allocation
    )
    post = _receipt(
        phase="ENV_POST", monotonic_ns=400, axes=axes, physical=physical, allocation=allocation
    )
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=canonical_json_bytes(_workload(pre_raw, post_raw)),
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert (
        "WINDOWS_PROCESSOR_GROUP_EVIDENCE_INCOMPLETE"
        not in pair["evidence_completeness_reason_codes"]
    )
    assert pair["formal_admission"] is False


@pytest.mark.parametrize(
    ("field", "reason"),
    [
        ("process_nonce", "PROCESS_NONCE_CHANGED"),
        ("process_identity", "PROCESS_IDENTITY_CHANGED"),
        ("allocation_identity", "ALLOCATION_IDENTITY_CHANGED"),
    ],
)
def test_pre_post_same_process_and_allocation_splicing_is_detected(field: str, reason: str) -> None:
    pre = _receipt(phase="ENV_PRE", monotonic_ns=100)
    post = _receipt(phase="ENV_POST", monotonic_ns=400)
    if field == "process_nonce":
        post[field] = _sha("other-nonce")
    elif field == "process_identity":
        post[field]["process_id"] = 99
    else:
        post[field]["linux"]["cgroup"]["path_sha256"] = _sha("other-allocation")
    _refresh_receipt(post)
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=canonical_json_bytes(_workload(pre_raw, post_raw)),
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert reason in pair["internal_consistency_reason_codes"]
    assert pair["internal_consistency"] is False


def test_workload_must_bind_exact_raw_pre_and_post_bytes() -> None:
    pre_raw, workload_raw, post_raw = _raw_triplet()
    workload = json.loads(workload_raw)
    workload["pre_receipt_sha256"] = _sha("forged-pre")
    workload["workload_receipt_sha256"] = sha256_value(
        {key: value for key, value in workload.items() if key != "workload_receipt_sha256"}
    )
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=canonical_json_bytes(workload),
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert "WORKLOAD_PRE_RAW_SHA256_MISMATCH" in pair["internal_consistency_reason_codes"]


def test_standalone_pair_self_hash_cannot_replace_raw_triplet_replay() -> None:
    pre_raw, workload_raw, post_raw = _raw_triplet()
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=workload_raw,
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    forged = copy.deepcopy(pair)
    forged["formal_admission"] = True
    forged["eligible"] = True
    forged["pair_sha256"] = sha256_value(
        {key: value for key, value in forged.items() if key != "pair_sha256"}
    )
    with pytest.raises(ComputeAuditError, match="raw PRE/workload/POST replay"):
        verifier.verify_pair_artifact(
            canonical_json_bytes(forged),
            pre_raw=pre_raw,
            workload_raw=workload_raw,
            post_raw=post_raw,
            expected_workload_spec_raw_sha256=_sha("workload-spec"),
            expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
            contract_path=CONTRACT_PATH,
        )


def test_numeric_environment_closure_contains_cuda_tf32_inductor_triton_and_nccl() -> None:
    required = {
        "CUBLAS_WORKSPACE_CONFIG",
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "NVIDIA_TF32_OVERRIDE",
        "TORCHINDUCTOR_CACHE_DIR",
        "TRITON_CACHE_DIR",
        "NCCL_ALGO",
        "NCCL_PROTO",
    }
    assert required <= set(collector.THREAD_ENVIRONMENT)
    assert "CUDA_VISIBLE_DEVICES" not in collector.THREAD_ENVIRONMENT
    cuda_semantics = _numerical_policy()["cuda_visible_devices_semantics"]
    assert cuda_semantics["selection_policy"] == "EXPLICIT_EMPTY"
    assert cuda_semantics["instance_token_hashes_retained"] is False
    assert {
        "cuda_driver",
        "cuda_runtime",
        "cublas",
        "cudnn",
        "nccl",
        "elf_or_pe_loader",
        "glibc_or_ucrt",
        "libstdcxx_or_msvc_runtime",
    } <= set(_contract()[0]["loaded_library_policy"]["recognized_categories"])


def _synthetic_nvidia_device(
    *,
    index: int,
    uuid_token: str,
    name: str = "Synthetic GPU",
    compute_capability: str = "8.6",
    memory_total_mib: int = 12288,
) -> dict[str, Any]:
    return {
        "compute_capability": compute_capability,
        "driver_version": "555.42",
        "index": index,
        "memory_total_mib": memory_total_mib,
        "name": name,
        "pci_bus_id_sha256": _sha(f"pci-{index}"),
        "pci_bus_id_format": "CANONICAL_DOMAIN_BUS_DEVICE_FUNCTION",
        "total_memory_bytes": memory_total_mib * 1024 * 1024,
        "uuid_sha256": collector._hash_text(uuid_token.upper()),
        "uuid_format": "NVIDIA_GPU_UUID",
        "vbios_version_sha256": _sha("vbios"),
    }


def _gpu_allocation(
    *,
    uuid_token: str,
    pci_label: str,
    name: str = "Synthetic GPU",
    compute_capability: str = "8.6",
    memory_total_mib: int = 12288,
    driver_version: str = "555.42",
    vbios_label: str = "vbios-a",
) -> dict[str, Any]:
    allocation = _allocation()
    uuid_sha256 = collector._hash_text(uuid_token.upper())
    total_memory_bytes = memory_total_mib * 1024 * 1024
    allocation["selected_accelerator"] = {
        "binding_complete": True,
        "cuda_visible_devices_present": True,
        "cuda_visible_devices_sha256": collector._hash_text(uuid_token),
        "cuda_visible_token_count": 1,
        "cuda_visible_token_kind": "GPU_UUID",
        "cuda_visible_token_sha256": [collector._hash_text(uuid_token)],
        "cuda_visible_value_is_single_trimmed_token": True,
        "error_message_sha256": None,
        "error_type": None,
        "inventory_match": True,
        "requested_device_ordinal": 0,
        "runtime_current_device_ordinal": 0,
        "runtime_properties": {
            "compute_capability": compute_capability,
            "name": name,
            "total_memory_bytes": total_memory_bytes,
            "uuid_format": "NVIDIA_GPU_UUID",
            "uuid_sha256": uuid_sha256,
        },
        "selected_inventory_binding": {
            "compute_capability": compute_capability,
            "driver_version": driver_version,
            "memory_total_mib": memory_total_mib,
            "name": name,
            "pci_bus_id_format": "CANONICAL_DOMAIN_BUS_DEVICE_FUNCTION",
            "pci_bus_id_sha256": _sha(pci_label),
            "total_memory_bytes": total_memory_bytes,
            "uuid_format": "NVIDIA_GPU_UUID",
            "uuid_sha256": uuid_sha256,
            "vbios_version_sha256": _sha(vbios_label),
        },
    }
    allocation["nvidia_device_inventory"] = {
        "devices": [
            {
                "compute_capability": compute_capability,
                "driver_version": driver_version,
                "index": 0,
                "memory_total_mib": memory_total_mib,
                "name": name,
                "pci_bus_id_format": "CANONICAL_DOMAIN_BUS_DEVICE_FUNCTION",
                "pci_bus_id_sha256": _sha(pci_label),
                "total_memory_bytes": total_memory_bytes,
                "uuid_format": "NVIDIA_GPU_UUID",
                "uuid_sha256": uuid_sha256,
                "vbios_version_sha256": _sha(vbios_label),
            }
        ],
        "exit_code": 0,
        "failure_type": None,
        "probe_ok": True,
        "stderr_sha256": _sha(""),
        "stdout_sha256": _sha("nvidia-inventory"),
    }
    return allocation


def _gpu_axes(
    allocation: dict[str, Any],
    *,
    inventory_classes: list[dict[str, Any]] | None = None,
    firmware_classes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    axes = _axes(allocation=allocation, profile="STRICT_GPU_REF")
    selected = allocation["selected_accelerator"]["selected_inventory_binding"]
    if inventory_classes is None:
        inventory_classes = [
            {
                "compute_capability": selected["compute_capability"],
                "memory_total_mib": selected["memory_total_mib"],
                "multiplicity": 1,
                "name": selected["name"],
            }
        ]
    if firmware_classes is None:
        firmware_classes = [
            {
                "driver_version": selected["driver_version"],
                "multiplicity": 1,
                "vbios_version_sha256": selected["vbios_version_sha256"],
            }
        ]
    hardware = axes["physical_hardware"]["evidence"]
    hardware["gpu"] = {
        "count": sum(record["multiplicity"] for record in inventory_classes),
        "device_classes": sorted(copy.deepcopy(inventory_classes), key=canonical_json_bytes),
        "probe_ok": True,
    }
    hardware["workload_exposed_resources"] = collector.workload_exposed_resource_hardware_class(
        allocation, profile="STRICT_GPU_REF"
    )
    firmware = axes["firmware_driver"]["evidence"]
    firmware["gpu_driver_and_vbios"] = sorted(
        copy.deepcopy(firmware_classes), key=canonical_json_bytes
    )
    firmware["nvidia_probe_ok"] = True
    firmware["workload_exposed_firmware"] = collector.workload_exposed_firmware_class(
        allocation, profile="STRICT_GPU_REF"
    )
    cuda_body = {
        "explicit_empty": False,
        "instance_token_hashes_retained": False,
        "ordered_token_semantics": [
            {
                "inventory_match": True,
                "kind": "GPU_UUID",
                "ordinal_value": None,
                "position": 0,
            }
        ],
        "present": True,
        "selection_policy": "ORDERED_GPU_UUID",
        "token_count": 1,
    }
    axes["numerical_policy"]["evidence"]["cuda_visible_devices_semantics"] = {
        **cuda_body,
        "semantics_sha256": sha256_value(cuda_body),
    }
    loaded = axes["scientific_libraries"]["evidence"]["actual_loaded_dynamic_libraries"]
    for category in ("cublas", "cuda_driver", "cuda_runtime", "torch"):
        record = _loaded_library_record(category)
        loaded["records"].append(record)
        loaded["category_counts"][category] += 1
    loaded["records"].sort(key=canonical_json_bytes)
    loaded["records_sha256"] = sha256_value(loaded["records"])
    for axis in collector.FACTOR_AXES:
        axes[axis]["identity_sha256"] = sha256_value(axes[axis]["evidence"])
    return axes


def test_different_gpu_uuid_instances_share_numerical_visibility_semantics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uuid_a = "GPU-00000000-0000-0000-0000-00000000000A"
    uuid_b = "GPU-00000000-0000-0000-0000-00000000000B"
    nvidia_a = {"devices": [_synthetic_nvidia_device(index=0, uuid_token=uuid_a)]}
    nvidia_b = {"devices": [_synthetic_nvidia_device(index=0, uuid_token=uuid_b)]}

    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", uuid_a)
    semantics_a = collector._cuda_visible_devices_semantics(nvidia_a)
    allocation_a = collector._selected_device_binding("STRICT_GPU_REF", None, nvidia_a, None)
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", uuid_b)
    semantics_b = collector._cuda_visible_devices_semantics(nvidia_b)
    allocation_b = collector._selected_device_binding("STRICT_GPU_REF", None, nvidia_b, None)

    assert semantics_a == semantics_b
    policy_a = _numerical_policy()
    policy_b = _numerical_policy()
    policy_a["cuda_visible_devices_semantics"] = semantics_a
    policy_b["cuda_visible_devices_semantics"] = semantics_b
    assert sha256_value(policy_a) == sha256_value(policy_b)
    assert (
        allocation_a["cuda_visible_devices_sha256"] != allocation_b["cuda_visible_devices_sha256"]
    )
    assert allocation_a["cuda_visible_token_sha256"] != allocation_b["cuda_visible_token_sha256"]
    encoded_semantics = canonical_json_bytes(semantics_a)
    assert uuid_a.encode() not in encoded_semantics
    assert collector._hash_text(uuid_a.upper()).encode() not in encoded_semantics
    assert b"Synthetic GPU" not in encoded_semantics


def test_gpu_model_change_is_physical_hardware_not_numerical_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uuid_a = "GPU-00000000-0000-0000-0000-00000000000A"
    uuid_b = "GPU-00000000-0000-0000-0000-00000000000B"
    device_a = _synthetic_nvidia_device(index=0, uuid_token=uuid_a)
    device_b = _synthetic_nvidia_device(
        index=0,
        uuid_token=uuid_b,
        name="Different Synthetic GPU",
        compute_capability="9.0",
        memory_total_mib=24576,
    )
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", uuid_a)
    semantics_a = collector._cuda_visible_devices_semantics({"devices": [device_a]})
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", uuid_b)
    semantics_b = collector._cuda_visible_devices_semantics({"devices": [device_b]})
    assert semantics_a == semantics_b

    policy_a = _numerical_policy()
    policy_b = _numerical_policy()
    policy_a["cuda_visible_devices_semantics"] = semantics_a
    policy_b["cuda_visible_devices_semantics"] = semantics_b
    assert sha256_value(policy_a) == sha256_value(policy_b)
    physical_gpu_a = {
        "count": 1,
        "devices": [
            {
                key: device_a[key]
                for key in ("compute_capability", "index", "memory_total_mib", "name")
            }
        ],
        "probe_ok": True,
    }
    physical_gpu_b = {
        "count": 1,
        "devices": [
            {
                key: device_b[key]
                for key in ("compute_capability", "index", "memory_total_mib", "name")
            }
        ],
        "probe_ok": True,
    }
    assert sha256_value(physical_gpu_a) != sha256_value(physical_gpu_b)


def test_visible_device_count_order_and_selection_strategy_change_numerical_semantics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uuid_a = "GPU-00000000-0000-0000-0000-00000000000A"
    uuid_b = "GPU-00000000-0000-0000-0000-00000000000B"
    nvidia = {
        "devices": [
            _synthetic_nvidia_device(index=0, uuid_token=uuid_a),
            _synthetic_nvidia_device(index=1, uuid_token=uuid_b),
        ]
    }
    values = ("0", "0,1", "1,0", uuid_a)
    identities = []
    for value in values:
        monkeypatch.setenv("CUDA_VISIBLE_DEVICES", value)
        identities.append(collector._cuda_visible_devices_semantics(nvidia)["semantics_sha256"])
    assert len(set(identities)) == len(values)


def test_torch_configuration_side_effects_are_stabilized_before_environment_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TORCHINDUCTOR_CACHE_DIR", raising=False)

    def torch_identity_with_cache_initialization(_torch: object) -> dict[str, Any]:
        monkeypatch.setenv("TORCHINDUCTOR_CACHE_DIR", "synthetic-cache")
        return {
            "available": False,
            "build": None,
            "compile_policy": None,
            "determinism": None,
            "dtype_policy": None,
            "thread_policy": None,
        }

    monkeypatch.setattr(collector, "_torch_identity", torch_identity_with_cache_initialization)
    policy = collector._numerical_policy(
        {"torch": object()},
        _sha("seed-registry"),
        {"devices": []},
    )
    cache = policy["thread_environment"]["TORCHINDUCTOR_CACHE_DIR"]
    assert cache["present"] is True
    assert cache["value_sha256"] == collector._hash_text("synthetic-cache")


def test_cpuset_cardinality_change_changes_physical_hardware_factor() -> None:
    allocation_four = _allocation(logical_cpu_count=8)
    allocation_four["linux"]["cgroup"]["cpus_effective"] = "0-3"
    allocation_four["linux"]["process_affinity"]["logical_cpu_ids"] = [0, 1, 2, 3]
    allocation_four["linux"]["proc_status"]["cpus_allowed_list"] = "0-3"
    allocation_two = copy.deepcopy(allocation_four)
    allocation_two["linux"]["cgroup"]["cpus_effective"] = "0-1"
    allocation_two["linux"]["process_affinity"]["logical_cpu_ids"] = [0, 1]
    allocation_two["linux"]["proc_status"]["cpus_allowed_list"] = "0-1"
    axes_four = _axes(logical_cpu_count=8, allocation=allocation_four)
    axes_two = _axes(logical_cpu_count=8, allocation=allocation_two)
    assert (
        axes_four["physical_hardware"]["identity_sha256"]
        != axes_two["physical_hardware"]["identity_sha256"]
    )
    assert axes_four["os_kernel"] == axes_two["os_kernel"]


def test_selected_cpu_topology_distinguishes_smt_physical_socket_and_numa_classes() -> None:
    base = _allocation(logical_cpu_count=8)
    for allocation in (base,):
        allocation["linux"]["cgroup"]["cpus_effective"] = "0-3"
        allocation["linux"]["process_affinity"]["logical_cpu_ids"] = [0, 1, 2, 3]
        allocation["linux"]["proc_status"]["cpus_allowed_list"] = "0-3"
    smt_class = collector.workload_exposed_resource_hardware_class(base, profile="STRICT_CPU_REF")[
        "cpu_topology_class"
    ]

    physical = copy.deepcopy(base)
    for record in physical["linux"]["resource_topology"]["cpu_topology_records"]:
        if record["logical_cpu_id"] < 4:
            record["core_id"] = record["logical_cpu_id"]
    physical_records = physical["linux"]["resource_topology"]["cpu_topology_records"]
    physical_records.sort(key=canonical_json_bytes)
    physical["linux"]["resource_topology"]["cpu_topology_records_sha256"] = sha256_value(
        physical_records
    )
    physical_class = collector.workload_exposed_resource_hardware_class(
        physical, profile="STRICT_CPU_REF"
    )["cpu_topology_class"]
    assert smt_class["selected_physical_core_count"] == 2
    assert physical_class["selected_physical_core_count"] == 4
    assert smt_class != physical_class

    cross_socket = copy.deepcopy(base)
    for record in cross_socket["linux"]["resource_topology"]["cpu_topology_records"]:
        if record["logical_cpu_id"] in {2, 3}:
            record["socket_id"] = 1
    socket_records = cross_socket["linux"]["resource_topology"]["cpu_topology_records"]
    socket_records.sort(key=canonical_json_bytes)
    cross_socket["linux"]["resource_topology"]["cpu_topology_records_sha256"] = sha256_value(
        socket_records
    )
    socket_class = collector.workload_exposed_resource_hardware_class(
        cross_socket, profile="STRICT_CPU_REF"
    )["cpu_topology_class"]
    assert socket_class["selected_socket_count"] == 2
    assert socket_class != smt_class

    cross_numa = copy.deepcopy(base)
    for record in cross_numa["linux"]["resource_topology"]["cpu_topology_records"]:
        if record["logical_cpu_id"] in {2, 3}:
            record["numa_node_id"] = 1
    numa_records = cross_numa["linux"]["resource_topology"]["cpu_topology_records"]
    numa_records.sort(key=canonical_json_bytes)
    topology = cross_numa["linux"]["resource_topology"]
    topology["cpu_topology_records_sha256"] = sha256_value(numa_records)
    topology["memory_node_records"] = [
        {"memory_total_bytes": 16 * 1024**3, "numa_node_id": 0},
        {"memory_total_bytes": 16 * 1024**3, "numa_node_id": 1},
    ]
    topology["memory_node_records"].sort(key=canonical_json_bytes)
    topology["memory_node_records_sha256"] = sha256_value(topology["memory_node_records"])
    cross_numa["linux"]["cgroup"]["mems_effective"] = "0-1"
    cross_numa["linux"]["proc_status"]["mems_allowed_list"] = "0-1"
    numa_class = collector.workload_exposed_resource_hardware_class(
        cross_numa, profile="STRICT_CPU_REF"
    )["cpu_topology_class"]
    assert numa_class["selected_numa_node_count"] == 2
    assert numa_class != smt_class


def test_memory_capacity_and_cgroup_limit_change_resource_class() -> None:
    first = _allocation()
    second = copy.deepcopy(first)
    topology = second["linux"]["resource_topology"]
    topology["memory_node_records"][0]["memory_total_bytes"] *= 2
    topology["memory_node_records_sha256"] = sha256_value(topology["memory_node_records"])
    topology["cgroup_memory_policy"]["memory_max"]["bytes"] //= 2
    first_class = collector.workload_exposed_resource_hardware_class(
        first, profile="STRICT_CPU_REF"
    )["memory_capacity_class"]
    second_class = collector.workload_exposed_resource_hardware_class(
        second, profile="STRICT_CPU_REF"
    )["memory_capacity_class"]
    assert first_class != second_class


def test_heterogeneous_selected_gpu_changes_physical_hardware_factor() -> None:
    uuid_a = "GPU-00000000-0000-0000-0000-00000000000A"
    uuid_b = "GPU-00000000-0000-0000-0000-00000000000B"
    allocation_a = _gpu_allocation(uuid_token=uuid_a, pci_label="pci-a")
    allocation_b = _gpu_allocation(
        uuid_token=uuid_b,
        pci_label="pci-b",
        name="Different Synthetic GPU",
        compute_capability="9.0",
        memory_total_mib=24576,
        vbios_label="vbios-b",
    )
    inventory_classes = [
        {
            "compute_capability": "8.6",
            "memory_total_mib": 12288,
            "multiplicity": 1,
            "name": "Synthetic GPU",
        },
        {
            "compute_capability": "9.0",
            "memory_total_mib": 24576,
            "multiplicity": 1,
            "name": "Different Synthetic GPU",
        },
    ]
    firmware_classes = [
        {
            "driver_version": "555.42",
            "multiplicity": 1,
            "vbios_version_sha256": _sha("vbios-a"),
        },
        {
            "driver_version": "555.42",
            "multiplicity": 1,
            "vbios_version_sha256": _sha("vbios-b"),
        },
    ]
    axes_a = _gpu_axes(
        allocation_a,
        inventory_classes=inventory_classes,
        firmware_classes=firmware_classes,
    )
    axes_b = _gpu_axes(
        allocation_b,
        inventory_classes=inventory_classes,
        firmware_classes=firmware_classes,
    )
    assert axes_a["numerical_policy"] == axes_b["numerical_policy"]
    assert axes_a["physical_hardware"] != axes_b["physical_hardware"]
    assert axes_a["firmware_driver"] != axes_b["firmware_driver"]


def test_gpu_model_change_with_same_driver_vbios_changes_only_hardware_axis() -> None:
    allocation_a = _gpu_allocation(
        uuid_token="GPU-00000000-0000-0000-0000-00000000000A",
        pci_label="pci-a",
        vbios_label="same-vbios",
    )
    allocation_b = _gpu_allocation(
        uuid_token="GPU-00000000-0000-0000-0000-00000000000B",
        pci_label="pci-b",
        name="Different Synthetic GPU",
        compute_capability="9.0",
        memory_total_mib=24576,
        vbios_label="same-vbios",
    )
    axes_a = _gpu_axes(allocation_a)
    axes_b = _gpu_axes(allocation_b)
    assert axes_a["physical_hardware"] != axes_b["physical_hardware"]
    assert axes_a["firmware_driver"] == axes_b["firmware_driver"]
    assert axes_a["numerical_policy"] == axes_b["numerical_policy"]


def test_same_selected_resource_class_different_uuid_does_not_change_factor_axes() -> None:
    allocation_a = _gpu_allocation(
        uuid_token="GPU-00000000-0000-0000-0000-00000000000A", pci_label="pci-a"
    )
    allocation_b = _gpu_allocation(
        uuid_token="GPU-00000000-0000-0000-0000-00000000000B", pci_label="pci-b"
    )
    axes_a = _gpu_axes(allocation_a)
    axes_b = _gpu_axes(allocation_b)
    assert axes_a["physical_hardware"] == axes_b["physical_hardware"]
    assert axes_a["firmware_driver"] == axes_b["firmware_driver"]
    assert axes_a["numerical_policy"] == axes_b["numerical_policy"]
    assert sha256_value(allocation_a) != sha256_value(allocation_b)
    for allocation, axes in ((allocation_a, axes_a), (allocation_b, axes_b)):
        receipt = _receipt(
            phase="ENV_PRE",
            monotonic_ns=100,
            axes=axes,
            allocation=allocation,
            profile="STRICT_GPU_REF",
        )
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


def test_cpu_binding_rejects_nonempty_cuda_visibility_digest_with_zero_tokens() -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100)
    selected = receipt["allocation_identity"]["selected_accelerator"]
    selected["cuda_visible_devices_sha256"] = _sha("GPU-pretend")
    selected["binding_complete"] = False
    _refresh_receipt(receipt)
    with pytest.raises(ComputeAuditError, match="strict selected-accelerator"):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


@pytest.mark.parametrize("mutation", ["memory", "inventory_match", "probe_error", "invalid_pci"])
def test_gpu_binding_rejects_inexact_runtime_inventory_or_probe(
    mutation: str,
) -> None:
    allocation = _gpu_allocation(
        uuid_token="GPU-00000000-0000-0000-0000-00000000000A", pci_label="pci-a"
    )
    axes = _gpu_axes(allocation)
    selected = allocation["selected_accelerator"]
    if mutation == "memory":
        selected["runtime_properties"]["total_memory_bytes"] += 1
    elif mutation == "inventory_match":
        selected["inventory_match"] = False
    elif mutation == "probe_error":
        selected["error_type"] = "RuntimeError"
        selected["error_message_sha256"] = _sha("probe-error")
    else:
        selected["selected_inventory_binding"]["pci_bus_id_format"] = "INVALID_OR_UNAVAILABLE"
        selected["selected_inventory_binding"]["pci_bus_id_sha256"] = None
    selected["binding_complete"] = False
    receipt = _receipt(
        phase="ENV_PRE",
        monotonic_ns=100,
        axes=axes,
        allocation=allocation,
        profile="STRICT_GPU_REF",
    )
    with pytest.raises(ComputeAuditError):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


@pytest.mark.parametrize("identifier", ["uuid", "pci"])
def test_gpu_joint_inventory_rejects_known_placeholder_identifier_digests(
    identifier: str,
) -> None:
    allocation = _gpu_allocation(
        uuid_token="GPU-00000000-0000-0000-0000-00000000000A", pci_label="pci-a"
    )
    placeholder = collector._hash_text("N/A")
    selected = allocation["selected_accelerator"]
    device = allocation["nvidia_device_inventory"]["devices"][0]
    if identifier == "uuid":
        device["uuid_sha256"] = placeholder
        selected["selected_inventory_binding"]["uuid_sha256"] = placeholder
        selected["runtime_properties"]["uuid_sha256"] = placeholder
        selected["cuda_visible_devices_sha256"] = placeholder
        selected["cuda_visible_token_sha256"] = [placeholder]
    else:
        device["pci_bus_id_sha256"] = placeholder
        selected["selected_inventory_binding"]["pci_bus_id_sha256"] = placeholder
    axes = _gpu_axes(allocation)
    receipt = _receipt(
        phase="ENV_PRE",
        monotonic_ns=100,
        axes=axes,
        allocation=allocation,
        profile="STRICT_GPU_REF",
    )
    with pytest.raises(ComputeAuditError, match="known placeholder"):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


def test_gpu_binding_rejects_visible_value_digest_different_from_sole_token() -> None:
    allocation = _gpu_allocation(
        uuid_token="GPU-00000000-0000-0000-0000-00000000000A", pci_label="pci-a"
    )
    allocation["selected_accelerator"]["cuda_visible_devices_sha256"] = _sha(
        "different-whole-value"
    )
    axes = _gpu_axes(allocation)
    receipt = _receipt(
        phase="ENV_PRE",
        monotonic_ns=100,
        axes=axes,
        allocation=allocation,
        profile="STRICT_GPU_REF",
    )
    with pytest.raises(ComputeAuditError, match="selected-accelerator"):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


def test_strict_gpu_profile_rejects_ordinal_cuda_visibility() -> None:
    allocation = _gpu_allocation(
        uuid_token="GPU-00000000-0000-0000-0000-00000000000A", pci_label="pci-a"
    )
    selected = allocation["selected_accelerator"]
    selected["cuda_visible_devices_sha256"] = collector._hash_text("0")
    selected["cuda_visible_token_kind"] = "ORDINAL"
    selected["cuda_visible_token_sha256"] = [collector._hash_text("0")]
    axes = _gpu_axes(allocation)
    body = {
        "explicit_empty": False,
        "instance_token_hashes_retained": False,
        "ordered_token_semantics": [
            {
                "inventory_match": True,
                "kind": "ORDINAL",
                "ordinal_value": 0,
                "position": 0,
            }
        ],
        "present": True,
        "selection_policy": "ORDERED_ORDINAL",
        "token_count": 1,
    }
    axes["numerical_policy"]["evidence"]["cuda_visible_devices_semantics"] = {
        **body,
        "semantics_sha256": sha256_value(body),
    }
    axes["numerical_policy"]["identity_sha256"] = sha256_value(axes["numerical_policy"]["evidence"])
    receipt = _receipt(
        phase="ENV_PRE",
        monotonic_ns=100,
        axes=axes,
        allocation=allocation,
        profile="STRICT_GPU_REF",
    )
    with pytest.raises(ComputeAuditError, match="selected-accelerator"):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


def test_selected_gpu_hardware_and_firmware_must_come_from_same_joint_record() -> None:
    allocation = _gpu_allocation(
        uuid_token="GPU-00000000-0000-0000-0000-00000000000A",
        pci_label="pci-a",
        vbios_label="vbios-a",
    )
    second = _synthetic_nvidia_device(
        index=1,
        uuid_token="GPU-00000000-0000-0000-0000-00000000000B",
        name="Second Synthetic GPU",
        compute_capability="9.0",
        memory_total_mib=24576,
    )
    second["driver_version"] = "600.00"
    second["vbios_version_sha256"] = _sha("vbios-b")
    allocation["nvidia_device_inventory"]["devices"].append(second)
    selected = allocation["selected_accelerator"]["selected_inventory_binding"]
    selected["driver_version"] = second["driver_version"]
    selected["vbios_version_sha256"] = second["vbios_version_sha256"]
    nvidia = allocation["nvidia_device_inventory"]
    hardware_classes = collector._gpu_inventory_hardware_class(nvidia)["device_classes"]
    firmware_classes = collector._gpu_inventory_firmware_class(nvidia)
    axes = _gpu_axes(
        allocation,
        inventory_classes=hardware_classes,
        firmware_classes=firmware_classes,
    )
    receipt = _receipt(
        phase="ENV_PRE",
        monotonic_ns=100,
        axes=axes,
        allocation=allocation,
        profile="STRICT_GPU_REF",
    )
    with pytest.raises(ComputeAuditError, match="selected-accelerator"):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


def test_cuda_instance_token_hash_cannot_be_injected_into_numerical_axis() -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100)
    visibility = receipt["factor_axes"]["numerical_policy"]["evidence"][
        "cuda_visible_devices_semantics"
    ]
    visibility["cuda_visible_devices_sha256"] = _sha("GPU-instance")
    _refresh_receipt(receipt)
    with pytest.raises(ComputeAuditError, match="CUDA-visible-device numerical semantics"):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


def test_execution_boundary_cannot_be_shrunk_to_empty_namespaces() -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100)
    receipt["allocation_identity"]["execution_boundary"] = {
        "attestation_implemented": False,
        "namespaces": {},
    }
    _refresh_receipt(receipt)
    with pytest.raises(ComputeAuditError, match="execution namespace boundary"):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


@pytest.mark.parametrize(
    "mutation", ["cpu_out_of_range", "memory_nodes_disagree", "memory_out_of_topology"]
)
def test_linux_cpu_and_memory_allocation_cross_constraints_reject_forgery(
    mutation: str,
) -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100)
    linux = receipt["allocation_identity"]["linux"]
    if mutation == "cpu_out_of_range":
        linux["cgroup"]["cpus_effective"] = "999"
        linux["process_affinity"]["logical_cpu_ids"] = [999]
        linux["proc_status"]["cpus_allowed_list"] = "999"
    elif mutation == "memory_nodes_disagree":
        linux["proc_status"]["mems_allowed_list"] = "1"
    else:
        linux["cgroup"]["mems_effective"] = "999"
        linux["proc_status"]["mems_allowed_list"] = "999"
    _refresh_receipt(receipt)
    with pytest.raises(ComputeAuditError):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


@pytest.mark.parametrize("mutation", ["aggregate_mismatch", "core_crosses_numa"])
def test_exact_allocation_topology_must_match_physical_numa_class(mutation: str) -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100)
    allocation = receipt["allocation_identity"]
    topology = allocation["linux"]["resource_topology"]
    records = topology["cpu_topology_records"]
    if mutation == "aggregate_mismatch":
        for record in records:
            if record["logical_cpu_id"] >= 2:
                record["socket_id"] = 1
                record["numa_node_id"] = 1
    else:
        next(record for record in records if record["logical_cpu_id"] == 1)["numa_node_id"] = 1
    records.sort(key=canonical_json_bytes)
    topology["cpu_topology_records_sha256"] = sha256_value(records)
    topology["memory_node_records"] = [
        {"memory_total_bytes": 16 * 1024**3, "numa_node_id": 0},
        {"memory_total_bytes": 16 * 1024**3, "numa_node_id": 1},
    ]
    topology["memory_node_records"].sort(key=canonical_json_bytes)
    topology["memory_node_records_sha256"] = sha256_value(topology["memory_node_records"])
    allocation["linux"]["cgroup"]["mems_effective"] = "0-1"
    allocation["linux"]["proc_status"]["mems_allowed_list"] = "0-1"
    receipt["factor_axes"]["physical_hardware"]["evidence"]["workload_exposed_resources"] = (
        collector.workload_exposed_resource_hardware_class(allocation, profile="STRICT_CPU_REF")
    )
    _refresh_receipt(receipt)
    expected = "multiple NUMA" if mutation == "core_crosses_numa" else "physical NUMA"
    with pytest.raises(ComputeAuditError, match=expected):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


@pytest.mark.parametrize("mutation", ["probe_flag", "exit_code", "failure_type"])
def test_nvidia_joint_inventory_probe_status_is_cross_validated(mutation: str) -> None:
    allocation = _gpu_allocation(
        uuid_token="GPU-00000000-0000-0000-0000-00000000000A", pci_label="pci-a"
    )
    inventory = allocation["nvidia_device_inventory"]
    if mutation == "probe_flag":
        inventory["probe_ok"] = False
    elif mutation == "exit_code":
        inventory["exit_code"] = 7
    else:
        inventory["failure_type"] = "TimeoutExpired"
    axes = _gpu_axes(allocation)
    receipt = _receipt(
        phase="ENV_PRE",
        monotonic_ns=100,
        axes=axes,
        allocation=allocation,
        profile="STRICT_GPU_REF",
    )
    with pytest.raises(ComputeAuditError, match="NVIDIA probe"):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


@pytest.mark.parametrize("multiple_families", [False, True])
def test_scheduler_job_id_must_match_exactly_one_scheduler_environment(
    multiple_families: bool,
) -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100)
    allocation = receipt["allocation_identity"]
    allocation["scheduler_job_id_sha256"] = _sha("job-a")
    allocation["scheduler_environment"]["SLURM_JOB_ID"] = {
        "present": True,
        "value_sha256": _sha("job-b"),
    }
    if multiple_families:
        allocation["scheduler_environment"]["PBS_JOBID"] = {
            "present": True,
            "value_sha256": _sha("job-a"),
        }
    _refresh_receipt(receipt)
    with pytest.raises(ComputeAuditError, match="scheduler"):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


@pytest.mark.parametrize(
    ("axis", "container", "field"),
    [
        ("physical_hardware", "cpu", "vendor"),
        ("physical_hardware", "numa", "socket_count"),
        ("firmware_driver", None, "nvidia_probe_ok"),
        ("os_kernel", None, "architecture"),
        ("interpreter_runtime", None, "abi_tag"),
    ],
)
def test_core_factor_axis_fields_cannot_be_deleted(
    axis: str,
    container: str | None,
    field: str,
) -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100)
    evidence = receipt["factor_axes"][axis]["evidence"]
    target = evidence if container is None else evidence[container]
    target.pop(field)
    _refresh_receipt(receipt)
    with pytest.raises(ComputeAuditError):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


@pytest.mark.parametrize("mutation", ["fake_probe", "self_reported_category"])
def test_loaded_library_probe_and_categories_cannot_be_self_reported(mutation: str) -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100)
    loaded = receipt["factor_axes"]["scientific_libraries"]["evidence"][
        "actual_loaded_dynamic_libraries"
    ]
    if mutation == "fake_probe":
        loaded["probe_method"] = "FAKE_PROBE"
    else:
        loaded["records"][0]["file_name"] = "opaque_binary.so"
        loaded["records"].sort(key=canonical_json_bytes)
        loaded["records_sha256"] = sha256_value(loaded["records"])
    _refresh_receipt(receipt)
    with pytest.raises(ComputeAuditError, match="loaded-library"):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


@pytest.mark.parametrize("file_name", ["totally_not_cudart_fake.so", "darktorchmalware.dll"])
def test_loaded_library_classifier_rejects_substring_masquerading(file_name: str) -> None:
    assert collector._library_categories(file_name) == []


@pytest.mark.parametrize(
    "file_name",
    [
        "python",
        "python3",
        "python3.11",
        "python3.11d",
        "python3.13t",
        "python.exe",
        "python3.exe",
        "python311.exe",
        "python3.11.exe",
        "pythonw.exe",
        "pythonw3.exe",
        "pythonw311.exe",
        "pythonw3.11.exe",
        "libpython3.11.so.1.0",
        "python311.dll",
    ],
)
def test_loaded_library_classifier_recognizes_python_runtime_basenames(file_name: str) -> None:
    assert "python_runtime" in collector._library_categories(file_name)


@pytest.mark.parametrize(
    "file_name",
    [
        "python_helper.so",
        "python3.11-helper",
        "python.exe.bak",
        "mypython",
        "notpython",
        "libtorch_python.so",
        "/usr/bin/python3.11",
        r"C:\Python311\python.exe",
    ],
)
def test_loaded_library_classifier_does_not_promote_python_substrings(file_name: str) -> None:
    assert "python_runtime" not in collector._library_categories(file_name)


def test_loaded_library_category_counts_include_only_main_python_mapping(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    executable = tmp_path / "python3.11"
    executable.write_bytes(b"synthetic-python-main")
    monkeypatch.setattr(collector.inventory, "_loaded_library_paths", lambda: [executable])

    loaded = collector._loaded_dynamic_libraries()

    assert loaded["records"][0]["categories"] == ["python_runtime"]
    assert loaded["category_counts"]["python_runtime"] == 1
    assert sum(loaded["category_counts"].values()) == 1


def test_factor_axis_probes_complete_before_path_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def probe(name: str, result: Any) -> Any:
        def invoke(*args: Any, **kwargs: Any) -> Any:
            del args, kwargs
            calls.append(name)
            return copy.deepcopy(result)

        return invoke

    imports = {name: {} for name in (*collector.SCIENTIFIC_IMPORTS, *collector.SUMO_IMPORTS)}
    monkeypatch.setattr(collector, "_collect_imports", probe("collect_imports", (imports, {})))
    monkeypatch.setattr(collector, "_nvidia_inventory", probe("nvidia_inventory", {}))
    monkeypatch.setattr(collector.inventory, "_numa_identity", probe("numa_identity", {}))
    monkeypatch.setattr(collector, "_allocation_identity", probe("allocation_identity", {}))
    monkeypatch.setattr(collector, "_sumo_runtime", probe("sumo_runtime", {}))
    monkeypatch.setattr(collector, "_numerical_policy", probe("numerical_policy", {}))
    monkeypatch.setattr(collector, "_rng_state", probe("rng_state", {}))
    monkeypatch.setattr(
        collector,
        "_scientific_libraries",
        probe("scientific_libraries", {}),
    )
    monkeypatch.setattr(collector, "_path_environment", probe("path_environment", {}))
    monkeypatch.setattr(
        collector,
        "_interpreter_runtime",
        probe("interpreter_runtime", {}),
    )
    monkeypatch.setattr(collector, "_physical_hardware", probe("physical_hardware", {}))
    monkeypatch.setattr(collector, "_firmware_driver", probe("firmware_driver", {}))
    monkeypatch.setattr(collector, "_os_kernel", probe("os_kernel", {}))

    collector._collect_factor_axes(
        repo=ROOT,
        seed_registry_sha256=_sha("seed-registry"),
        profile="STRICT_CPU_REF",
        scheduler_job_id_sha256=None,
        selected_device_ordinal=None,
    )

    assert calls.index("numerical_policy") < calls.index("rng_state")
    assert calls.index("rng_state") < calls.index("scientific_libraries")
    assert calls.index("scientific_libraries") < calls.index("path_environment")
    assert calls.index("path_environment") < calls.index("interpreter_runtime")
    assert calls.index("interpreter_runtime") < calls.index("physical_hardware")


def test_probe_induced_lazy_path_change_is_stable_across_consecutive_collections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path_state = ["base-path"]
    imports = {name: {} for name in (*collector.SCIENTIFIC_IMPORTS, *collector.SUMO_IMPORTS)}

    def constant(result: Any) -> Any:
        def invoke(*args: Any, **kwargs: Any) -> Any:
            del args, kwargs
            return copy.deepcopy(result)

        return invoke

    def load_scientific_libraries(*args: Any, **kwargs: Any) -> dict[str, Any]:
        del args, kwargs
        if "lazy-probe-path" not in path_state:
            path_state.append("lazy-probe-path")
        return {}

    def path_environment(*args: Any, **kwargs: Any) -> dict[str, Any]:
        del args, kwargs
        return {"synthetic_sys_path": list(path_state)}

    def interpreter_runtime(path: dict[str, Any]) -> dict[str, Any]:
        return {"path_environment": copy.deepcopy(path)}

    monkeypatch.setattr(collector, "_collect_imports", constant((imports, {})))
    monkeypatch.setattr(collector, "_nvidia_inventory", constant({}))
    monkeypatch.setattr(collector.inventory, "_numa_identity", constant({}))
    monkeypatch.setattr(collector, "_allocation_identity", constant({}))
    monkeypatch.setattr(collector, "_sumo_runtime", constant({}))
    monkeypatch.setattr(collector, "_numerical_policy", constant({}))
    monkeypatch.setattr(collector, "_rng_state", constant({}))
    monkeypatch.setattr(collector, "_scientific_libraries", load_scientific_libraries)
    monkeypatch.setattr(collector, "_path_environment", path_environment)
    monkeypatch.setattr(collector, "_interpreter_runtime", interpreter_runtime)
    monkeypatch.setattr(collector, "_physical_hardware", constant({}))
    monkeypatch.setattr(collector, "_firmware_driver", constant({}))
    monkeypatch.setattr(collector, "_os_kernel", constant({}))

    def collect() -> dict[str, Any]:
        axes, _, _, _, _ = collector._collect_factor_axes(
            repo=ROOT,
            seed_registry_sha256=_sha("seed-registry"),
            profile="STRICT_CPU_REF",
            scheduler_job_id_sha256=None,
            selected_device_ordinal=None,
        )
        return axes

    first = collect()
    second = collect()

    assert path_state == ["base-path", "lazy-probe-path"]
    assert first["interpreter_runtime"] == second["interpreter_runtime"]


def test_scientific_library_mapping_snapshot_runs_after_native_probes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def record(name: str) -> Any:
        def invoke(*args: Any, **kwargs: Any) -> dict[str, Any]:
            del args, kwargs
            calls.append(name)
            return {}

        return invoke

    monkeypatch.setattr(collector, "_blas_dispatch", record("blas_dispatch"))
    monkeypatch.setattr(collector, "_threadpool_runtime", record("threadpool_runtime"))
    monkeypatch.setattr(
        collector,
        "_loaded_dynamic_libraries",
        record("loaded_dynamic_libraries"),
    )

    collector._scientific_libraries(
        {name: {} for name in collector.SCIENTIFIC_IMPORTS},
        {},
    )

    assert calls == ["blas_dispatch", "threadpool_runtime", "loaded_dynamic_libraries"]


def test_pre_post_sys_path_drift_remains_fail_closed() -> None:
    pre = _receipt(phase="ENV_PRE", monotonic_ns=100)
    post = _receipt(phase="ENV_POST", monotonic_ns=400)
    path_environment = post["factor_axes"]["interpreter_runtime"]["evidence"]["path_environment"]
    path_environment["sys_path"].append(_path_record(1, "workload-injected-path"))
    path_environment["sys_path_sha256"] = sha256_value(path_environment["sys_path"])
    _refresh_receipt(post)
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)

    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=canonical_json_bytes(_workload(pre_raw, post_raw)),
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )

    assert pair["internal_consistency"] is False
    assert "FACTOR_AXIS_CHANGED_INTERPRETER_RUNTIME" in pair["internal_consistency_reason_codes"]


def test_scientific_input_manifest_must_match_external_raw_payload_digest() -> None:
    pre = _receipt(phase="ENV_PRE", monotonic_ns=100)
    post = _receipt(phase="ENV_POST", monotonic_ns=400)
    forged_digest = _sha("different-scientific-payload")
    pre["scientific_input_manifest_sha256"] = forged_digest
    post["scientific_input_manifest_sha256"] = forged_digest
    _refresh_receipt(pre)
    _refresh_receipt(post)
    pre_raw = canonical_json_bytes(pre)
    post_raw = canonical_json_bytes(post)
    workload = _workload(pre_raw, post_raw)
    workload["scientific_input_manifest_sha256"] = forged_digest
    workload["workload_receipt_sha256"] = sha256_value(
        {key: value for key, value in workload.items() if key != "workload_receipt_sha256"}
    )
    pair = verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=canonical_json_bytes(workload),
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=_sha("workload-spec"),
        expected_scientific_input_manifest_sha256=_sha("scientific-inputs"),
        contract_path=CONTRACT_PATH,
    )
    assert pair["internal_consistency"] is False
    assert (
        "EXPECTED_SCIENTIFIC_INPUT_MANIFEST_SHA256_MISMATCH"
        in pair["internal_consistency_reason_codes"]
    )


@pytest.mark.skipif(sys.platform != "win32", reason="Windows WinAPI regression")
def test_windows_dependency_probes_use_pointer_width_safe_process_handles() -> None:
    affinity = collector.inventory._process_affinity()
    modules = collector.inventory._loaded_library_paths()
    assert affinity["probe_ok"] is True
    assert affinity["logical_cpu_ids"]
    assert modules
    assert any(path.name.casefold().startswith("python") for path in modules)


def test_raw_paths_are_rejected_from_interpreter_path_identity() -> None:
    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100)
    path_environment = receipt["factor_axes"]["interpreter_runtime"]["evidence"]["path_environment"]
    path_environment["raw_paths_retained"] = True
    _refresh_receipt(receipt)
    with pytest.raises(ComputeAuditError, match="raw interpreter paths"):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


def test_contract_byte_change_is_rejected_even_if_json_semantics_remain_valid() -> None:
    contract, raw = _contract()
    changed = raw.replace(b'  "allocation_policy"', b'   "allocation_policy"', 1)
    assert json.loads(changed) == contract
    with pytest.raises(ComputeAuditError, match="raw-byte hash"):
        collector._validate_contract(contract, changed)


def _write_cpuset_pair(path: Path, *, cpus: str, mems: str) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "cpuset.cpus.effective").write_text(cpus, encoding="ascii")
    (path / "cpuset.mems.effective").write_text(mems, encoding="ascii")


def test_cpuset_effective_pair_inherits_across_missing_leaf_and_parent(tmp_path: Path) -> None:
    base = tmp_path / "cgroup"
    ancestor = base / "enabled"
    target = ancestor / "slice" / "task"
    target.mkdir(parents=True)
    _write_cpuset_pair(ancestor, cpus="0-7\n", mems="0-1\n")

    assert collector._read_inherited_cpuset_pair(
        target=target,
        base=base,
        cpu_name="cpuset.cpus.effective",
        mem_name="cpuset.mems.effective",
        allow_missing_ancestor=True,
    ) == ("0-7", "0-1")


def test_cpuset_present_empty_pair_blocks_ancestor_inheritance(tmp_path: Path) -> None:
    base = tmp_path / "cgroup"
    parent = base / "parent"
    target = parent / "task"
    _write_cpuset_pair(parent, cpus="0-7", mems="0-1")
    _write_cpuset_pair(target, cpus="", mems="\n")

    assert collector._read_inherited_cpuset_pair(
        target=target,
        base=base,
        cpu_name="cpuset.cpus.effective",
        mem_name="cpuset.mems.effective",
        allow_missing_ancestor=True,
    ) == ("", "")


@pytest.mark.parametrize("present_file", ["cpuset.cpus.effective", "cpuset.mems.effective"])
def test_cpuset_partial_pair_does_not_mix_ancestor_values(
    tmp_path: Path, present_file: str
) -> None:
    base = tmp_path / "cgroup"
    target = base / "parent" / "task"
    _write_cpuset_pair(base / "parent", cpus="0-7", mems="0-1")
    target.mkdir()
    (target / present_file).write_text("3", encoding="ascii")

    cpus, mems = collector._read_inherited_cpuset_pair(
        target=target,
        base=base,
        cpu_name="cpuset.cpus.effective",
        mem_name="cpuset.mems.effective",
        allow_missing_ancestor=True,
    )

    expected = ("3", None) if present_file.endswith("cpus.effective") else (None, "3")
    assert (cpus, mems) == expected


def test_cpuset_full_missing_chain_returns_none_pair(tmp_path: Path) -> None:
    base = tmp_path / "cgroup"
    target = base / "parent" / "task"
    target.mkdir(parents=True)

    assert collector._read_inherited_cpuset_pair(
        target=target,
        base=base,
        cpu_name="cpuset.cpus.effective",
        mem_name="cpuset.mems.effective",
        allow_missing_ancestor=True,
    ) == (None, None)


def test_cpuset_inheritance_never_reads_above_mount_base(tmp_path: Path) -> None:
    base = tmp_path / "cgroup"
    target = base / "task"
    target.mkdir(parents=True)
    _write_cpuset_pair(tmp_path, cpus="0-99", mems="0-9")

    assert collector._read_inherited_cpuset_pair(
        target=target,
        base=base,
        cpu_name="cpuset.cpus.effective",
        mem_name="cpuset.mems.effective",
        allow_missing_ancestor=True,
    ) == (None, None)


def test_cpuset_malformed_nonempty_pair_is_preserved_for_verifier(tmp_path: Path) -> None:
    base = tmp_path / "cgroup"
    target = base / "task"
    _write_cpuset_pair(base, cpus="0-7", mems="0-1")
    _write_cpuset_pair(target, cpus="0-3,evil", mems="not-a-node")

    cpus, mems = collector._read_inherited_cpuset_pair(
        target=target,
        base=base,
        cpu_name="cpuset.cpus.effective",
        mem_name="cpuset.mems.effective",
        allow_missing_ancestor=True,
    )
    assert (cpus, mems) == ("0-3,evil", "not-a-node")

    receipt = _receipt(phase="ENV_PRE", monotonic_ns=100)
    receipt["allocation_identity"]["linux"]["cgroup"]["cpus_effective"] = cpus
    receipt["allocation_identity"]["linux"]["cgroup"]["mems_effective"] = mems
    _refresh_receipt(receipt)
    with pytest.raises(ComputeAuditError):
        verifier.verify_receipt(
            canonical_json_bytes(receipt),
            expected_phase="ENV_PRE",
            contract_path=CONTRACT_PATH,
        )


def test_cgroup_v1_missing_effective_pair_does_not_inherit(tmp_path: Path) -> None:
    base = tmp_path / "cpuset"
    parent = base / "parent"
    target = parent / "task"
    target.mkdir(parents=True)
    (parent / "cpuset.effective_cpus").write_text("0-7", encoding="ascii")
    (parent / "cpuset.effective_mems").write_text("0-1", encoding="ascii")

    assert collector._read_inherited_cpuset_pair(
        target=target,
        base=base,
        cpu_name="cpuset.effective_cpus",
        mem_name="cpuset.effective_mems",
        allow_missing_ancestor=False,
    ) == (None, None)
