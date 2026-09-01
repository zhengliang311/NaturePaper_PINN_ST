"""Collect fail-closed compute-environment identity evidence (v0.3).

The collector is intentionally diagnostic.  It separates physical-instance,
numerical-runtime-equivalence, and scheduler-allocation identities, but it
cannot attest the process that invokes it.  Consequently every artifact
records the fixed v0.3 execution-closure blockers and ``formal_admission`` is
always false.

No traffic simulation or model training is performed.  SUMO is queried only
with ``--version``; optional scientific packages are imported for same-process
runtime and loaded-library readback.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib
import importlib.metadata
import io
import os
import platform
import random
import re
import secrets
import shutil
import subprocess
import sys
import sysconfig
import time
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote import collect_compute_environment_v01 as inventory
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        file_sha256,
        load_json_bytes,
        load_json_file,
        require_exact_keys,
        require_identifier,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - direct CLI path
    import collect_compute_environment_v01 as inventory
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        file_sha256,
        load_json_bytes,
        load_json_file,
        require_exact_keys,
        require_identifier,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )


DEFAULT_CONTRACT = Path("configs/environments/compute_environment_identity_contract_v0.3.json")
EXPECTED_CONTRACT_SHA256 = "a209971e70ebf763a0a7767fca451f355d7c1d04f0cfbcfe40ab12f297c17a0f"
RECEIPT_SCHEMA = "COMPUTE_ENVIRONMENT_RECEIPT-v0.3"
WORKLOAD_SCHEMA = "COMPUTE_ENVIRONMENT_WORKLOAD-v0.3"
PAIR_SCHEMA = "COMPUTE_ENVIRONMENT_PAIR-v0.3"
SELF_HASH_SEMANTICS = "INTEGRITY_CHECK_NOT_SIGNATURE_OR_ATTESTATION"
EVIDENCE_MODE = "IN_PROCESS_DIAGNOSTIC_V03"
CLI_EVIDENCE_MODE = "STANDALONE_DIAGNOSTIC_V03"
FACTOR_AXES = (
    "physical_hardware",
    "firmware_driver",
    "os_kernel",
    "interpreter_runtime",
    "sumo_traci_runtime",
    "scientific_libraries",
    "numerical_policy",
)
RUNTIME_EQUIVALENCE_AXES = FACTOR_AXES
HARD_BLOCKERS = (
    "CHECKPOINT_ARTIFACT_REPLAY_UNIMPLEMENTED",
    "CONTAINER_NAMESPACE_BOUNDARY_ATTESTATION_UNIMPLEMENTED",
    "DESCENDANT_PROCESS_OS_CLOSURE_UNIMPLEMENTED",
    "DYNAMIC_LOADER_WORKLOAD_BOUNDARY_ATTESTATION_UNIMPLEMENTED",
    "GPU_IDENTIFIER_PREIMAGE_FORMAT_ATTESTATION_UNIMPLEMENTED",
    "PYTORCH_COMPILE_EXECUTION_BINDING_UNIMPLEMENTED",
    "RNG_SEED_APPLICATION_ATTESTATION_UNIMPLEMENTED",
    "SCIENTIFIC_INPUT_CONSUMPTION_BINDING_UNIMPLEMENTED",
    "TRUSTED_SCHEDULER_ALLOCATION_ATTESTATION_UNIMPLEMENTED",
    "WORKLOAD_EXECUTION_BINDING_UNIMPLEMENTED",
)
SCIENTIFIC_IMPORTS = ("numpy", "pandas", "scipy", "torch")
SUMO_IMPORTS = ("sumolib", "traci")
THREAD_ENVIRONMENT = (
    "BLIS_NUM_THREADS",
    "CUBLAS_WORKSPACE_CONFIG",
    "MKL_DYNAMIC",
    "MKL_NUM_THREADS",
    "NCCL_ALGO",
    "NCCL_CUDA_EVENT_BLOCKING_WAIT",
    "NCCL_IB_DISABLE",
    "NCCL_P2P_DISABLE",
    "NCCL_PROTO",
    "NCCL_SOCKET_IFNAME",
    "NVIDIA_TF32_OVERRIDE",
    "NUMEXPR_NUM_THREADS",
    "OMP_DYNAMIC",
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "PYTHONHASHSEED",
    "TORCHINDUCTOR_AUTOTUNE_REMOTE_CACHE",
    "TORCHINDUCTOR_CACHE_DIR",
    "TORCHINDUCTOR_FX_GRAPH_CACHE",
    "TORCH_COMPILE_DEBUG",
    "TORCH_LOGS",
    "TRITON_CACHE_DIR",
    "VECLIB_MAXIMUM_THREADS",
)
SCHEDULER_ENVIRONMENT = (
    "LSB_JOBID",
    "PBS_JOBID",
    "PBS_NP",
    "SLURM_CPUS_ON_NODE",
    "SLURM_CPU_BIND_LIST",
    "SLURM_JOB_ID",
    "SLURM_JOB_NODELIST",
    "SLURM_LOCALID",
    "SLURM_NODEID",
    "SLURM_NTASKS",
    "SLURM_PROCID",
)
TORCH_ENVIRONMENT = (
    "NCCL_ALGO",
    "NCCL_CUDA_EVENT_BLOCKING_WAIT",
    "NCCL_IB_DISABLE",
    "NCCL_P2P_DISABLE",
    "NCCL_PROTO",
    "NCCL_SOCKET_IFNAME",
    "NVIDIA_TF32_OVERRIDE",
    "TORCHINDUCTOR_AUTOTUNE_REMOTE_CACHE",
    "TORCHINDUCTOR_CACHE_DIR",
    "TORCHINDUCTOR_FX_GRAPH_CACHE",
    "TORCH_LOGS",
    "TORCH_COMPILE_DEBUG",
    "TRITON_CACHE_DIR",
)
LOADED_LIBRARY_CATEGORIES = (
    "blas",
    "cuda_compiler_runtime",
    "cuda_driver",
    "cuda_fft",
    "cuda_jit_linker",
    "cuda_profiler_runtime",
    "cuda_random",
    "cuda_runtime",
    "cuda_solver",
    "cuda_sparse",
    "cublas",
    "cudnn",
    "elf_or_pe_loader",
    "glibc_or_ucrt",
    "libstdcxx_or_msvc_runtime",
    "nccl",
    "openmp_runtime",
    "python_runtime",
    "torch",
)
SUMO_HEADER_RE = re.compile(r"Eclipse SUMO sumo(?: Version)? ([0-9]+\.[0-9]+\.[0-9]+)\Z")
GPU_IDENTIFIER_SENTINELS = (
    "",
    "[N/A]",
    "0",
    "N/A",
    "NONE",
    "NULL",
    "UNKNOWN",
)


@dataclass(frozen=True)
class EvidenceContext:
    """Opaque diagnostic binding created in the observed process."""

    repo: Path
    contract_path: Path
    contract_sha256: str
    profile: str
    run_id: str
    workload_id: str
    workload_spec_sha256: str
    scientific_input_manifest_sha256: str
    seed_registry_sha256: str
    checkpoint_input_manifest_sha256: str
    scheduler_job_id_sha256: str | None
    selected_device_ordinal: int | None
    required_post_loaded_library_categories: tuple[str, ...]
    process_nonce: str
    context_pid: int
    created_monotonic_ns: int
    evidence_mode: str


def _validate_contract(contract: dict[str, Any], raw: bytes) -> None:
    if sha256_bytes(raw) != EXPECTED_CONTRACT_SHA256:
        raise ComputeAuditError("compute identity contract raw-byte hash is not v0.3")
    require_exact_keys(
        contract,
        {
            "allocation_policy",
            "contract_id",
            "factor_axes",
            "formal_admission_policy",
            "identity_policy",
            "loaded_library_policy",
            "pair_schema_version",
            "path_environment_policy",
            "phases",
            "profiles",
            "pytorch_identity_policy",
            "raw_replay_policy",
            "receipt_schema_version",
            "schema_version",
            "workload_schema_version",
        },
        name="compute environment identity contract v0.3",
    )
    expected_scalars = {
        "contract_id": "urban-traffic-compute-environment-identity-admission-v0.3",
        "pair_schema_version": PAIR_SCHEMA,
        "receipt_schema_version": RECEIPT_SCHEMA,
        "schema_version": "COMPUTE_ENVIRONMENT_IDENTITY_CONTRACT-v0.3",
        "workload_schema_version": WORKLOAD_SCHEMA,
    }
    for name, expected in expected_scalars.items():
        if contract[name] != expected:
            raise ComputeAuditError(f"contract field {name} differs from v0.3")
    if tuple(contract["factor_axes"]) != FACTOR_AXES:
        raise ComputeAuditError("factor-axis authority differs from v0.3")
    if tuple(contract["identity_policy"]["runtime_equivalence_member_axes"]) != FACTOR_AXES:
        raise ComputeAuditError("runtime-equivalence factor authority differs from v0.3")
    identity_policy = contract["identity_policy"]
    if not all(
        identity_policy[field]
        for field in (
            "firmware_completeness_required_for_common_runtime_interpretation",
            "workload_exposed_resource_class_excludes_exact_cpu_ids",
            "workload_exposed_resource_class_excludes_gpu_instance_identifiers",
            "workload_exposed_resource_class_includes_deinstanced_selected_cpu_topology",
            "workload_exposed_resource_class_includes_memory_capacity_and_cgroup_limits",
            "workload_exposed_resource_class_required_in_physical_hardware_axis",
            "workload_exposed_selected_gpu_firmware_required_in_firmware_driver_axis",
        )
    ):
        raise ComputeAuditError("workload-exposed resource identity authority differs from v0.3")
    allocation_policy = contract["allocation_policy"]
    if not all(
        allocation_policy[field]
        for field in (
            "linux_cgroup_memory_high_max_and_swap_readback_required_for_wall_clock",
            "linux_exact_topology_must_reproduce_physical_numa_class",
            "linux_selected_cpu_socket_core_numa_topology_readback_required",
            "nvidia_joint_instance_inventory_hardware_firmware_pairing_required",
            "nvidia_probe_status_exit_failure_consistency_required",
            "selected_accelerator_uuid_and_pci_known_placeholder_digests_forbidden",
            "selected_accelerator_uuid_and_pci_raw_values_forbidden",
            "strict_gpu_profile_requires_single_canonical_gpu_uuid_visibility_token",
        )
    ):
        raise ComputeAuditError("allocation topology/joint-inventory authority differs from v0.3")
    if contract["phases"] != ["ENV_PRE", "WORKLOAD", "ENV_POST"]:
        raise ComputeAuditError("phase authority differs from v0.3")
    policy = contract["formal_admission_policy"]
    if (
        policy["formal_admission"] is not False
        or policy["implementation_status"] != "UNIMPLEMENTED_FAIL_CLOSED"
        or tuple(policy["hard_blockers"]) != HARD_BLOCKERS
    ):
        raise ComputeAuditError("formal-admission hard blockers differ from v0.3")
    if set(contract["profiles"]) != {"STRICT_CPU_REF", "STRICT_GPU_REF"}:
        raise ComputeAuditError("profile authority differs from v0.3")
    if (
        contract["profiles"]["STRICT_GPU_REF"]["accelerator_policy"]
        != "EXACTLY_ONE_CANONICAL_GPU_UUID_SELECTED_CUDA_DEVICE"
    ):
        raise ComputeAuditError("strict GPU visibility authority differs from v0.3")
    pytorch_policy = contract["pytorch_identity_policy"]
    if not (
        pytorch_policy["cuda_visible_device_hardware_class_excluded_from_numerical_axis"]
        and pytorch_policy["cuda_visible_device_instance_tokens_excluded_from_numerical_axis"]
        and pytorch_policy["cuda_visible_device_semantics_required_in_numerical_axis"]
    ):
        raise ComputeAuditError("CUDA visibility identity separation differs from v0.3")
    if (
        tuple(contract["loaded_library_policy"]["recognized_categories"])
        != LOADED_LIBRARY_CATEGORIES
    ):
        raise ComputeAuditError("loaded-library category authority differs from v0.3")
    if contract["loaded_library_policy"]["implemented_probe_methods"] != [
        "PROC_SELF_MAPS",
        "WINDOWS_ENUM_PROCESS_MODULES",
    ]:
        raise ComputeAuditError("loaded-library probe authority differs from v0.3")
    if (
        contract["loaded_library_policy"]["classification_uses_anchored_basename_patterns_only"]
        is not True
    ):
        raise ComputeAuditError("loaded-library classifier authority differs from v0.3")
    for profile in contract["profiles"].values():
        pre = profile["required_pre_loaded_library_categories"]
        post = profile["default_required_post_loaded_library_categories"]
        if (
            pre != sorted(set(pre))
            or post != sorted(set(post))
            or not set(pre) <= set(post) <= set(LOADED_LIBRARY_CATEGORIES)
        ):
            raise ComputeAuditError("profile loaded-library closure differs from v0.3")
    replay = contract["raw_replay_policy"]
    if not (
        replay["canonical_json_required"]
        and replay["pre_workload_post_raw_replay_required"]
        and replay["workload_must_bind_exact_pre_and_post_raw_sha256"]
        and replay["standalone_pair_artifact_sufficient"] is False
        and replay["receipt_self_hash_semantics"] == SELF_HASH_SEMANTICS
        and replay["scientific_input_manifest_must_match_verifier_expected_raw_sha256"]
    ):
        raise ComputeAuditError("raw-replay authority differs from v0.3")


def load_authoritative_contract(
    path: Path = DEFAULT_CONTRACT,
) -> tuple[dict[str, Any], bytes]:
    contract, raw = load_json_file(
        path, name="compute environment identity contract v0.3", require_canonical=False
    )
    _validate_contract(contract, raw)
    return contract, raw


def _hash_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="surrogatepass")).hexdigest()


def _optional_text_hash(value: str | None) -> str | None:
    return None if value is None else _hash_text(value)


def _read_identifier_hash(path: Path, *, uppercase: bool = False) -> str | None:
    try:
        value = path.read_text(encoding="utf-8", errors="strict").strip()
    except (OSError, UnicodeError):
        return None
    if not value:
        return None
    normalized = value.upper() if uppercase else value
    return _hash_text(normalized)


def _run_bytes(command: Sequence[str], *, cwd: Path, timeout: int = 20) -> dict[str, Any]:
    try:
        completed = subprocess.run(
            list(command),
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        return {
            "available": False,
            "exit_code": None,
            "failure_type": type(exc).__name__,
            "stderr": b"",
            "stdout": b"",
        }
    return {
        "available": completed.returncode == 0,
        "exit_code": completed.returncode,
        "failure_type": None,
        "stderr": completed.stderr,
        "stdout": completed.stdout,
    }


def _windows_machine_guid_hash() -> str | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
            value, _ = winreg.QueryValueEx(key, "MachineGuid")
    except (ImportError, OSError, TypeError):
        return None
    return _hash_text(str(value).strip().upper()) if str(value).strip() else None


def _windows_smbios_uuid_hash(repo: Path) -> str | None:
    if sys.platform != "win32":
        return None
    probe = _run_bytes(
        (
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "(Get-CimInstance Win32_ComputerSystemProduct -ErrorAction Stop).UUID",
        ),
        cwd=repo,
    )
    if not probe["available"]:
        return None
    try:
        value = probe["stdout"].decode("utf-8", errors="strict").strip().upper()
    except UnicodeError:
        return None
    if not value or value == "FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF":
        return None
    return _hash_text(value)


def _physical_instance(repo: Path, contract: Mapping[str, Any]) -> dict[str, Any]:
    platform_family = (
        "WINDOWS"
        if sys.platform == "win32"
        else "LINUX"
        if sys.platform.startswith("linux")
        else "OTHER"
    )
    candidates: list[tuple[str, str | None]]
    if platform_family == "LINUX":
        candidates = [
            ("LINUX_MACHINE_ID", _read_identifier_hash(Path("/etc/machine-id"))),
            (
                "DMI_PRODUCT_UUID",
                _read_identifier_hash(Path("/sys/class/dmi/id/product_uuid"), uppercase=True),
            ),
            (
                "DMI_BOARD_SERIAL",
                _read_identifier_hash(Path("/sys/class/dmi/id/board_serial"), uppercase=True),
            ),
        ]
    elif platform_family == "WINDOWS":
        candidates = [
            ("WINDOWS_MACHINE_GUID", _windows_machine_guid_hash()),
            ("WINDOWS_SMBIOS_UUID", _windows_smbios_uuid_hash(repo)),
        ]
    else:
        candidates = []
    group_by_kind = contract["identity_policy"]["physical_anchor_group_by_kind"]
    anchors = [
        {
            "anchor_group": group_by_kind[kind],
            "kind": kind,
            "probe_ok": value is not None,
            "value_sha256": value,
        }
        for kind, value in candidates
    ]
    successful = [
        {
            "anchor_group": record["anchor_group"],
            "kind": record["kind"],
            "value_sha256": record["value_sha256"],
        }
        for record in anchors
        if record["probe_ok"]
    ]
    successful.sort(key=lambda record: record["kind"])
    groups = sorted({str(record["anchor_group"]) for record in successful})
    minimum = int(contract["identity_policy"]["minimum_independent_physical_anchor_groups"])
    identity_material = {"anchors": successful, "platform_family": platform_family}
    return {
        "anchors": anchors,
        "independent_anchor_groups": groups,
        "independent_anchor_group_count": len(groups),
        "physical_host_verifiable": len(groups) >= minimum,
        "platform_family": platform_family,
        "identity_material": identity_material,
        "physical_instance_identity_sha256": sha256_value(identity_material),
    }


def _valid_gpu_uuid(value: str) -> bool:
    return bool(
        value not in {"", "N/A", "[N/A]"}
        and re.fullmatch(
            r"GPU-[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}",
            value,
        )
        is not None
    )


def _valid_pci_bus_id(value: str) -> bool:
    return bool(
        value not in {"", "N/A", "[N/A]"}
        and re.fullmatch(r"[0-9A-Fa-f]{4,8}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}\.[0-7]", value)
        is not None
    )


def _known_placeholder_identifier_sha256(value: object) -> bool:
    """Recognize digests of common unavailable-identifier sentinels.

    Raw GPU UUID/PCI values are intentionally not persisted.  This deny-list
    therefore closes known placeholder substitutions while the artifact keeps
    the residual inability to attest arbitrary digest preimages fail-closed.
    """

    return type(value) is str and value in {
        _hash_text(candidate) for candidate in GPU_IDENTIFIER_SENTINELS
    } | {_hash_text(candidate.casefold()) for candidate in GPU_IDENTIFIER_SENTINELS}


def _nvidia_inventory(repo: Path) -> dict[str, Any]:
    fields = (
        "index",
        "uuid",
        "name",
        "pci.bus_id",
        "compute_cap",
        "memory.total",
        "driver_version",
        "vbios_version",
    )
    probe = _run_bytes(
        (
            "nvidia-smi",
            f"--query-gpu={','.join(fields)}",
            "--format=csv,noheader,nounits",
        ),
        cwd=repo,
    )
    devices: list[dict[str, Any]] = []
    if probe["available"]:
        text = probe["stdout"].decode("utf-8", errors="replace")
        for line in text.splitlines():
            values = [value.strip() for value in line.split(",", len(fields) - 1)]
            if len(values) != len(fields):
                continue
            record = dict(zip(fields, values, strict=True))
            try:
                index = int(record["index"])
                memory_mib = int(record["memory.total"])
            except ValueError:
                continue
            uuid_text = record["uuid"].upper()
            pci_text = record["pci.bus_id"].upper()
            uuid_valid = _valid_gpu_uuid(uuid_text)
            pci_valid = _valid_pci_bus_id(pci_text)
            devices.append(
                {
                    "compute_capability": record["compute_cap"],
                    "driver_version": record["driver_version"],
                    "index": index,
                    "memory_total_mib": memory_mib,
                    "name": record["name"][:500],
                    "pci_bus_id_sha256": _hash_text(pci_text) if pci_valid else None,
                    "pci_bus_id_format": (
                        "CANONICAL_DOMAIN_BUS_DEVICE_FUNCTION"
                        if pci_valid
                        else "INVALID_OR_UNAVAILABLE"
                    ),
                    "total_memory_bytes": memory_mib * 1024 * 1024,
                    "uuid_sha256": _hash_text(uuid_text) if uuid_valid else None,
                    "uuid_format": ("NVIDIA_GPU_UUID" if uuid_valid else "INVALID_OR_UNAVAILABLE"),
                    "vbios_version_sha256": _hash_text(record["vbios_version"]),
                }
            )
    devices.sort(key=lambda record: int(record["index"]))
    return {
        "devices": devices,
        "exit_code": probe["exit_code"],
        "failure_type": probe["failure_type"],
        "probe_ok": bool(probe["available"]),
        "stderr_sha256": sha256_bytes(probe["stderr"]),
        "stdout_sha256": sha256_bytes(probe["stdout"]),
    }


def _cardinality_from_linux_id_list(value: object) -> int | None:
    if type(value) is not str or not value:
        return None
    identifiers: set[int] = set()
    try:
        for part in value.split(","):
            if re.fullmatch(r"[0-9]+", part):
                identifiers.add(int(part))
                continue
            match = re.fullmatch(r"([0-9]+)-([0-9]+)", part)
            if match is None:
                return None
            start, end = (int(item) for item in match.groups())
            if end < start:
                return None
            identifiers.update(range(start, end + 1))
    except (TypeError, ValueError):
        return None
    return len(identifiers) if identifiers else None


def _linux_id_set(value: object) -> set[int] | None:
    if type(value) is not str or not value:
        return None
    identifiers: set[int] = set()
    for part in value.split(","):
        if re.fullmatch(r"[0-9]+", part):
            values = {int(part)}
        else:
            match = re.fullmatch(r"([0-9]+)-([0-9]+)", part)
            if match is None:
                return None
            start, end = (int(item) for item in match.groups())
            if end < start:
                return None
            values = set(range(start, end + 1))
        if identifiers & values:
            return None
        identifiers.update(values)
    return identifiers or None


def _numa_hardware_class(raw: Mapping[str, Any]) -> dict[str, Any]:
    topology = raw.get("topology")
    valid = bool(
        raw.get("probe_ok")
        and type(topology) is list
        and topology
        and all(
            type(record) is list
            and len(record) == 4
            and all(type(value) is int and value >= 0 for value in record)
            for record in topology
        )
    )
    if not valid:
        body = {
            "logical_processor_count": None,
            "logical_processors_per_core_counts": [],
            "logical_processors_per_node_counts": [],
            "logical_processors_per_socket_counts": [],
            "numa_node_count": None,
            "physical_core_count": None,
            "probe_ok": False,
            "socket_count": None,
        }
        return {**body, "topology_class_sha256": sha256_value(body)}
    node_counts: dict[int, int] = {}
    socket_counts: dict[int, int] = {}
    core_counts: dict[tuple[int, int], int] = {}
    for _, node, socket, core in topology:
        node_counts[node] = node_counts.get(node, 0) + 1
        socket_counts[socket] = socket_counts.get(socket, 0) + 1
        core_key = (socket, core)
        core_counts[core_key] = core_counts.get(core_key, 0) + 1
    body = {
        "logical_processor_count": len(topology),
        "logical_processors_per_core_counts": sorted(core_counts.values()),
        "logical_processors_per_node_counts": sorted(node_counts.values()),
        "logical_processors_per_socket_counts": sorted(socket_counts.values()),
        "numa_node_count": len(node_counts),
        "physical_core_count": len(core_counts),
        "probe_ok": True,
        "socket_count": len(socket_counts),
    }
    return {**body, "topology_class_sha256": sha256_value(body)}


def _gpu_inventory_hardware_class(nvidia: Mapping[str, Any]) -> dict[str, Any]:
    counts: dict[bytes, tuple[dict[str, Any], int]] = {}
    for record in nvidia["devices"]:
        hardware_class = {
            "compute_capability": record["compute_capability"],
            "memory_total_mib": record["memory_total_mib"],
            "name": record["name"],
        }
        key = canonical_json_bytes(hardware_class)
        previous = counts.get(key)
        counts[key] = (hardware_class, 1 if previous is None else previous[1] + 1)
    classes = [
        {**hardware_class, "multiplicity": multiplicity}
        for hardware_class, multiplicity in counts.values()
    ]
    classes.sort(key=canonical_json_bytes)
    return {
        "count": len(nvidia["devices"]),
        "device_classes": classes,
        "probe_ok": nvidia["probe_ok"],
    }


def _gpu_inventory_firmware_class(nvidia: Mapping[str, Any]) -> list[dict[str, Any]]:
    class_counts: dict[bytes, tuple[dict[str, Any], int]] = {}
    for record in nvidia["devices"]:
        firmware_class = {
            "driver_version": record["driver_version"],
            "vbios_version_sha256": record["vbios_version_sha256"],
        }
        key = canonical_json_bytes(firmware_class)
        previous = class_counts.get(key)
        class_counts[key] = (firmware_class, 1 if previous is None else previous[1] + 1)
    classes = [
        {**firmware_class, "multiplicity": multiplicity}
        for firmware_class, multiplicity in class_counts.values()
    ]
    return sorted(classes, key=canonical_json_bytes)


def workload_exposed_resource_hardware_class(
    allocation: Mapping[str, Any], *, profile: str
) -> dict[str, Any]:
    linux = allocation.get("linux")
    windows = allocation.get("windows_processor_groups")
    platform_family = allocation.get("platform_family")
    cpu_class: dict[str, Any]
    if platform_family == "LINUX" and type(linux) is dict:
        cgroup = linux.get("cgroup") if type(linux.get("cgroup")) is dict else {}
        affinity = (
            linux.get("process_affinity") if type(linux.get("process_affinity")) is dict else {}
        )
        status = linux.get("proc_status") if type(linux.get("proc_status")) is dict else {}
        affinity_ids = affinity.get("logical_cpu_ids")
        cpu_class = {
            "cgroup_cpuset_logical_cpu_count": _cardinality_from_linux_id_list(
                cgroup.get("cpus_effective")
            ),
            "cgroup_memory_node_count": _cardinality_from_linux_id_list(
                cgroup.get("mems_effective")
            ),
            "platform_family": "LINUX",
            "process_affinity_logical_cpu_count": (
                len(affinity_ids) if type(affinity_ids) is list else None
            ),
            "status_allowed_logical_cpu_count": _cardinality_from_linux_id_list(
                status.get("cpus_allowed_list")
            ),
            "status_allowed_memory_node_count": _cardinality_from_linux_id_list(
                status.get("mems_allowed_list")
            ),
            "windows_cpu_set_count": None,
            "windows_process_group_count": None,
        }
    elif platform_family == "WINDOWS" and type(windows) is dict:
        legacy = (
            windows.get("legacy_process_affinity")
            if type(windows.get("legacy_process_affinity")) is dict
            else {}
        )
        legacy_ids = legacy.get("logical_cpu_ids")
        cpu_sets = windows.get("cpu_set_ids")
        process_groups = windows.get("process_group_ids")
        cpu_class = {
            "cgroup_cpuset_logical_cpu_count": None,
            "cgroup_memory_node_count": None,
            "platform_family": "WINDOWS",
            "process_affinity_logical_cpu_count": (
                len(legacy_ids) if type(legacy_ids) is list else None
            ),
            "status_allowed_logical_cpu_count": None,
            "status_allowed_memory_node_count": None,
            "windows_cpu_set_count": len(cpu_sets) if type(cpu_sets) is list else None,
            "windows_process_group_count": (
                len(process_groups) if type(process_groups) is list else None
            ),
        }
    else:
        cpu_class = {
            "cgroup_cpuset_logical_cpu_count": None,
            "cgroup_memory_node_count": None,
            "platform_family": platform_family,
            "process_affinity_logical_cpu_count": None,
            "status_allowed_logical_cpu_count": None,
            "status_allowed_memory_node_count": None,
            "windows_cpu_set_count": None,
            "windows_process_group_count": None,
        }
    empty_topology_class = {
        "complete": False,
        "logical_processors_per_core_counts": [],
        "per_numa_logical_and_core_counts": [],
        "per_socket_logical_and_core_counts": [],
        "selected_logical_processor_count": None,
        "selected_numa_node_count": None,
        "selected_physical_core_count": None,
        "selected_socket_count": None,
        "smt_active": None,
        "smt_control": None,
    }
    empty_memory_class = {
        "allowed_memory_node_capacity_bytes": [],
        "allowed_memory_node_count": None,
        "allowed_memory_node_total_bytes": None,
        "complete": False,
        "memory_high": {"bytes": None, "kind": "UNAVAILABLE"},
        "memory_max": {"bytes": None, "kind": "UNAVAILABLE"},
        "memory_swap_max": {"bytes": None, "kind": "UNAVAILABLE"},
    }
    topology_class = empty_topology_class
    memory_class = empty_memory_class
    if platform_family == "LINUX" and type(linux) is dict:
        topology = linux.get("resource_topology")
        affinity = linux.get("process_affinity")
        status = linux.get("proc_status")
        if (
            type(topology) is dict
            and type(affinity) is dict
            and type(status) is dict
            and type(topology.get("cpu_topology_records")) is list
        ):
            affinity_ids = affinity.get("logical_cpu_ids")
            selected_ids = (
                set(affinity_ids)
                if type(affinity_ids) is list
                and affinity_ids
                and all(type(value) is int for value in affinity_ids)
                else None
            )
            records_by_cpu = {
                record.get("logical_cpu_id"): record
                for record in topology["cpu_topology_records"]
                if type(record) is dict and type(record.get("logical_cpu_id")) is int
            }
            selected_records = (
                [records_by_cpu[cpu] for cpu in sorted(selected_ids)]
                if selected_ids is not None and selected_ids <= set(records_by_cpu)
                else []
            )
            topology_complete = bool(
                topology.get("cpu_topology_probe_ok")
                and selected_ids
                and len(selected_records) == len(selected_ids)
            )
            if topology_complete:
                core_counts: dict[tuple[int, int], int] = {}
                socket_records: dict[int, list[Mapping[str, Any]]] = {}
                node_records: dict[int, list[Mapping[str, Any]]] = {}
                for record in selected_records:
                    socket_id = int(record["socket_id"])
                    core_id = int(record["core_id"])
                    node_id = int(record["numa_node_id"])
                    core = (socket_id, core_id)
                    core_counts[core] = core_counts.get(core, 0) + 1
                    socket_records.setdefault(socket_id, []).append(record)
                    node_records.setdefault(node_id, []).append(record)

                def placement_class(
                    grouped: Mapping[int, Sequence[Mapping[str, Any]]],
                ) -> list[dict[str, int]]:
                    classes = []
                    for records in grouped.values():
                        classes.append(
                            {
                                "logical_processor_count": len(records),
                                "physical_core_count": len(
                                    {
                                        (int(record["socket_id"]), int(record["core_id"]))
                                        for record in records
                                    }
                                ),
                            }
                        )
                    return sorted(classes, key=canonical_json_bytes)

                topology_class = {
                    "complete": True,
                    "logical_processors_per_core_counts": sorted(core_counts.values()),
                    "per_numa_logical_and_core_counts": placement_class(node_records),
                    "per_socket_logical_and_core_counts": placement_class(socket_records),
                    "selected_logical_processor_count": len(selected_records),
                    "selected_numa_node_count": len(node_records),
                    "selected_physical_core_count": len(core_counts),
                    "selected_socket_count": len(socket_records),
                    "smt_active": topology.get("smt_active"),
                    "smt_control": topology.get("smt_control"),
                }
                if (
                    topology_class["smt_active"] not in {0, 1}
                    or type(topology_class["smt_control"]) is not str
                ):
                    topology_class["complete"] = False
            allowed_memory_ids = _linux_id_set(status.get("mems_allowed_list"))
            memory_records = topology.get("memory_node_records")
            memory_by_node = (
                {
                    record.get("numa_node_id"): record.get("memory_total_bytes")
                    for record in memory_records
                    if type(record) is dict
                    and type(record.get("numa_node_id")) is int
                    and type(record.get("memory_total_bytes")) is int
                }
                if type(memory_records) is list
                else {}
            )
            memory_policy = topology.get("cgroup_memory_policy")
            if type(memory_policy) is not dict:
                memory_policy = {}
            capacities = (
                sorted(int(memory_by_node[node]) for node in allowed_memory_ids)
                if allowed_memory_ids and allowed_memory_ids <= set(memory_by_node)
                else []
            )
            policy_values = {
                name: memory_policy.get(name, {"bytes": None, "kind": "UNAVAILABLE"})
                for name in ("memory_high", "memory_max", "memory_swap_max")
            }
            memory_complete = bool(
                topology.get("memory_node_probe_ok")
                and allowed_memory_ids
                and len(capacities) == len(allowed_memory_ids)
                and all(
                    type(policy_values[name]) is dict
                    and policy_values[name].get("kind") in {"FINITE", "UNLIMITED"}
                    for name in policy_values
                )
            )
            memory_class = {
                "allowed_memory_node_capacity_bytes": capacities,
                "allowed_memory_node_count": (
                    len(allowed_memory_ids) if allowed_memory_ids else None
                ),
                "allowed_memory_node_total_bytes": sum(capacities) if capacities else None,
                "complete": memory_complete,
                **policy_values,
            }
    selected = allocation.get("selected_accelerator")
    inventory_binding = (
        selected.get("selected_inventory_binding") if type(selected) is dict else None
    )
    selected_gpu = None
    if profile == "STRICT_GPU_REF" and type(inventory_binding) is dict:
        selected_gpu = {
            "compute_capability": inventory_binding.get("compute_capability"),
            "name": inventory_binding.get("name"),
            "total_memory_bytes": inventory_binding.get("total_memory_bytes"),
        }
    return {
        "cpu_allocation_class": cpu_class,
        "cpu_topology_class": topology_class,
        "memory_capacity_class": memory_class,
        "profile": profile,
        "selected_gpu": selected_gpu,
    }


def workload_exposed_firmware_class(
    allocation: Mapping[str, Any], *, profile: str
) -> dict[str, Any]:
    selected = allocation.get("selected_accelerator")
    inventory_binding = (
        selected.get("selected_inventory_binding") if type(selected) is dict else None
    )
    selected_gpu = None
    if profile == "STRICT_GPU_REF" and type(inventory_binding) is dict:
        selected_gpu = {
            "driver_version": inventory_binding.get("driver_version"),
            "vbios_version_sha256": inventory_binding.get("vbios_version_sha256"),
        }
    return {"profile": profile, "selected_gpu": selected_gpu}


def _physical_hardware(
    repo: Path,
    nvidia: Mapping[str, Any],
    raw_numa: Mapping[str, Any],
    allocation: Mapping[str, Any],
    *,
    profile: str,
) -> dict[str, Any]:
    cpu = dict(inventory._cpu_identity(repo))
    cpu.pop("identity_sha256", None)
    cpu.pop("microcode", None)
    return {
        "cpu": cpu,
        "gpu": _gpu_inventory_hardware_class(nvidia),
        "numa": _numa_hardware_class(raw_numa),
        "workload_exposed_resources": workload_exposed_resource_hardware_class(
            allocation, profile=profile
        ),
    }


def _firmware_driver(
    repo: Path, nvidia: Mapping[str, Any], allocation: Mapping[str, Any], *, profile: str
) -> dict[str, Any]:
    cpu_full = inventory._cpu_identity(repo)
    return {
        "bios_date_sha256": _read_identifier_hash(Path("/sys/class/dmi/id/bios_date")),
        "bios_vendor_sha256": _read_identifier_hash(Path("/sys/class/dmi/id/bios_vendor")),
        "bios_version_sha256": _read_identifier_hash(Path("/sys/class/dmi/id/bios_version")),
        "cpu_microcode": cpu_full.get("microcode"),
        "gpu_driver_and_vbios": _gpu_inventory_firmware_class(nvidia),
        "nvidia_probe_ok": nvidia["probe_ok"],
        "workload_exposed_firmware": workload_exposed_firmware_class(allocation, profile=profile),
    }


def _os_kernel() -> dict[str, Any]:
    libc_name, libc_version = platform.libc_ver()
    return {
        "architecture": platform.machine(),
        "deployment_boundary": _deployment_boundary_class(),
        "libc_name": libc_name or None,
        "libc_version": libc_version or None,
        "linux_os_release_sha256": file_sha256(Path("/etc/os-release")),
        "linux_proc_version_sha256": file_sha256(Path("/proc/version")),
        "platform_release": platform.release(),
        "platform_system": platform.system(),
        "platform_version_sha256": _hash_text(platform.version()),
        "python_platform_sha256": _hash_text(platform.platform()),
    }


def _deployment_boundary_class() -> dict[str, Any]:
    release = platform.release().casefold()
    wsl = "microsoft" in release or "wsl" in release
    container = bool(
        Path("/.dockerenv").exists()
        or os.environ.get("container") is not None
        or os.environ.get("KUBERNETES_SERVICE_HOST") is not None
    )
    deployment_class = (
        "WSL"
        if wsl
        else "CONTAINERIZED_UNATTESTED_IMAGE"
        if container
        else "NON_CONTAINERIZED_OR_UNOBSERVED_VM_BOUNDARY"
    )
    return {
        "container_image_digest": None,
        "container_image_digest_trusted": False,
        "deployment_class": deployment_class,
    }


def _container_namespace_boundary() -> dict[str, Any]:
    namespaces: dict[str, Any] = {}
    for name in ("cgroup", "ipc", "mnt", "net", "pid", "time", "user", "uts"):
        path = Path("/proc/self/ns") / name
        try:
            target = os.readlink(path)
        except OSError:
            target = None
        namespaces[name] = {
            "probe_ok": target is not None,
            "target_sha256": _optional_text_hash(target),
        }
    release = platform.release().casefold()
    return {
        "attestation_implemented": False,
        "container_environment_sha256": _optional_text_hash(os.environ.get("container")),
        "docker_marker_present": Path("/.dockerenv").exists(),
        "kubernetes_service_environment_present": os.environ.get("KUBERNETES_SERVICE_HOST")
        is not None,
        "mountinfo_sha256": file_sha256(Path("/proc/self/mountinfo")),
        "namespaces": namespaces,
        "proc_1_cgroup_sha256": file_sha256(Path("/proc/1/cgroup")),
        "proc_self_cgroup_sha256": file_sha256(Path("/proc/self/cgroup")),
        "wsl_distribution_name_sha256": _optional_text_hash(os.environ.get("WSL_DISTRO_NAME")),
        "wsl_interop_sha256": _optional_text_hash(os.environ.get("WSL_INTEROP")),
        "wsl_kernel_detected": "microsoft" in release or "wsl" in release,
    }


def _path_component_records(values: Sequence[str], *, base: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for position, value in enumerate(values):
        candidate = Path(value) if value else base
        try:
            resolved = candidate.resolve(strict=False)
            exists = resolved.exists()
            kind = "directory" if resolved.is_dir() else "file" if resolved.is_file() else "missing"
            digest = _hash_text(str(resolved))
        except (OSError, RuntimeError, ValueError):
            exists = False
            kind = "unresolvable"
            digest = _hash_text(value)
        records.append(
            {
                "exists": exists,
                "kind": kind,
                "position": position,
                "resolved_path_sha256": digest,
            }
        )
    return records


def _path_environment(repo: Path) -> dict[str, Any]:
    environment: dict[str, Any] = {}
    for name in ("LD_LIBRARY_PATH", "PYTHONPATH"):
        value = os.environ.get(name)
        components = [] if value is None else value.split(os.pathsep)
        records = _path_component_records(components, base=repo)
        environment[name] = {
            "component_count": len(records),
            "ordered_components": records,
            "value_present": value is not None,
            "value_sha256": _optional_text_hash(value),
        }
    sys_path = _path_component_records(list(sys.path), base=repo)
    return {
        "environment": environment,
        "raw_paths_retained": False,
        "sys_path": sys_path,
        "sys_path_sha256": sha256_value(sys_path),
    }


def _import_record(name: str) -> tuple[dict[str, Any], Any | None]:
    captured_stdout = io.StringIO()
    captured_stderr = io.StringIO()
    module = None
    error_type = None
    error_message_sha256 = None
    try:
        with (
            contextlib.redirect_stdout(captured_stdout),
            contextlib.redirect_stderr(captured_stderr),
        ):
            module = importlib.import_module(name)
    except (ImportError, OSError, RuntimeError, TypeError, ValueError, AttributeError) as exc:
        error_type = type(exc).__name__
        error_message_sha256 = _hash_text(str(exc))
    side_output = captured_stdout.getvalue() + captured_stderr.getvalue()
    if side_output:
        error_type = error_type or "UnexpectedImportSideOutput"
        error_message_sha256 = _hash_text((error_message_sha256 or "") + "\0" + side_output)
    origin_raw = getattr(module, "__file__", None) if module is not None else None
    origin = Path(origin_raw).resolve() if type(origin_raw) is str and origin_raw else None
    try:
        package_version = importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        package_version = getattr(module, "__version__", None) if module is not None else None
    record = {
        "available": module is not None and error_type is None,
        "error_message_sha256": error_message_sha256,
        "error_type": error_type,
        "module": name,
        "origin_file_name": origin.name if origin is not None else None,
        "origin_file_sha256": file_sha256(origin) if origin is not None else None,
        "origin_path_sha256": _hash_text(str(origin)) if origin is not None else None,
        "package_version": str(package_version) if package_version is not None else None,
    }
    return record, module


def _collect_imports() -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    modules: dict[str, Any] = {}
    for name in (*SUMO_IMPORTS, *SCIENTIFIC_IMPORTS):
        record, module = _import_record(name)
        records[name] = record
        if module is not None:
            modules[name] = module
    return records, modules


def _sumo_runtime(repo: Path, imports: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    executable_text = shutil.which("sumo")
    executable = Path(executable_text).resolve() if executable_text else None
    probe = (
        _run_bytes((str(executable), "--version"), cwd=repo)
        if executable is not None
        else {
            "available": False,
            "exit_code": None,
            "failure_type": "FileNotFoundError",
            "stderr": b"",
            "stdout": b"",
        }
    )
    first_line = None
    semantic_version = None
    header_count = 0
    try:
        lines = [
            line.strip()
            for line in probe["stdout"].decode("utf-8", errors="strict").splitlines()
            if line.strip()
        ]
    except UnicodeError:
        lines = []
    if lines:
        first_line = lines[0]
        header_count = sum(line.startswith("Eclipse SUMO sumo") for line in lines)
        match = SUMO_HEADER_RE.fullmatch(first_line)
        if match is not None and header_count == 1:
            semantic_version = match.group(1)
    return {
        "binary_path_sha256": _hash_text(str(executable)) if executable is not None else None,
        "binary_sha256": file_sha256(executable) if executable is not None else None,
        "exit_code": probe["exit_code"],
        "failure_type": probe["failure_type"],
        "first_line_sha256": _optional_text_hash(first_line),
        "header_count": header_count,
        "semantic_version": semantic_version,
        "stderr_empty": not probe["stderr"],
        "stderr_sha256": sha256_bytes(probe["stderr"]),
        "stdout_sha256": sha256_bytes(probe["stdout"]),
        "sumolib": dict(imports["sumolib"]),
        "traci": dict(imports["traci"]),
    }


def _interpreter_runtime(path_environment: Mapping[str, Any]) -> dict[str, Any]:
    executable = Path(sys.executable).resolve()
    abi_tag = f"{sys.implementation.cache_tag}|{sysconfig.get_config_var('SOABI') or 'UNKNOWN'}"
    return {
        "abi_tag": abi_tag,
        "base_prefix_sha256": _hash_text(str(Path(sys.base_prefix).resolve())),
        "byte_order": sys.byteorder,
        "executable_sha256": file_sha256(executable),
        "implementation": platform.python_implementation(),
        "major_minor": f"{sys.version_info.major}.{sys.version_info.minor}",
        "path_environment": dict(path_environment),
        "pointer_bits": 64 if sys.maxsize > 2**32 else 32,
        "prefix_sha256": _hash_text(str(Path(sys.prefix).resolve())),
        "version": platform.python_version(),
    }


def _library_categories(file_name: str) -> list[str]:
    name = file_name.casefold()
    categories: set[str] = set()

    def matches(*patterns: str) -> bool:
        return any(re.fullmatch(pattern, name) is not None for pattern in patterns)

    if name == "nvcuda.dll" or matches(r"libcuda\.so(?:\.[0-9]+)*"):
        categories.add("cuda_driver")
    if matches(r"libcudart\.so(?:\.[0-9]+)*", r"cudart64_[0-9]+\.dll"):
        categories.add("cuda_runtime")
    if matches(
        r"libnvrtc(?:-builtins)?\.so(?:\.[0-9]+)*",
        r"nvrtc(?:64|builtins64)_[0-9]+\.dll",
    ):
        categories.add("cuda_compiler_runtime")
    if matches(r"libcufft\.so(?:\.[0-9]+)*", r"cufft64_[0-9]+\.dll"):
        categories.add("cuda_fft")
    if matches(r"libnvjitlink\.so(?:\.[0-9]+)*", r"nvjitlink_[0-9]+\.dll"):
        categories.add("cuda_jit_linker")
    if matches(
        r"libnvtoolsext\.so(?:\.[0-9]+)*",
        r"libcupti\.so(?:\.[0-9]+)*",
        r"nvtoolsext64_1\.dll",
        r"cupti64_[0-9]+\.dll",
    ):
        categories.add("cuda_profiler_runtime")
    if matches(r"libcurand\.so(?:\.[0-9]+)*", r"curand64_[0-9]+\.dll"):
        categories.add("cuda_random")
    if matches(r"libcusolver\.so(?:\.[0-9]+)*", r"cusolver64_[0-9]+\.dll"):
        categories.add("cuda_solver")
    if matches(r"libcusparse\.so(?:\.[0-9]+)*", r"cusparse64_[0-9]+\.dll"):
        categories.add("cuda_sparse")
    if matches(r"libcublas(?:lt)?\.so(?:\.[0-9]+)*", r"cublas(?:lt)?64_[0-9]+\.dll"):
        categories.add("cublas")
    if matches(r"libcudnn(?:_[a-z0-9]+)?\.so(?:\.[0-9]+)*", r"cudnn(?:_[a-z0-9]+)?64_[0-9]+\.dll"):
        categories.add("cudnn")
    if matches(r"libnccl\.so(?:\.[0-9]+)*", r"nccl(?:64)?_[0-9]+\.dll"):
        categories.add("nccl")
    if (
        matches(
            r"ld-linux(?:-[a-z0-9_-]+)?\.so(?:\.[0-9]+)*",
            r"ld-musl-[a-z0-9_-]+\.so(?:\.[0-9]+)*",
        )
        or name == "ntdll.dll"
    ):
        categories.add("elf_or_pe_loader")
    if (
        matches(r"libc\.so(?:\.[0-9]+)*", r"libc\.musl-[a-z0-9_]+\.so(?:\.[0-9]+)*")
        or name == "ucrtbase.dll"
    ):
        categories.add("glibc_or_ucrt")
    if matches(
        r"libstdc\+\+\.so(?:\.[0-9]+)*",
        r"libstdc\+\+\.[0-9]+\.dylib",
        r"msvcp[0-9]+(?:_[0-9]+)?\.dll",
        r"vcruntime[0-9]+(?:_[0-9]+)?\.dll",
    ):
        categories.add("libstdcxx_or_msvc_runtime")
    if matches(
        r"libgomp\.so(?:\.[0-9]+)*",
        r"libomp\.so(?:\.[0-9]+)*",
        r"libiomp[0-9]*\.so(?:\.[0-9]+)*",
        r"libomp\.dylib",
        r"libiomp[0-9]*md\.dll",
        r"vcomp[0-9]+\.dll",
    ):
        categories.add("openmp_runtime")
    if matches(
        r"libpython[0-9]+\.[0-9]+\.so(?:\.[0-9]+)*",
        r"libpython[0-9]+\.[0-9]+\.dylib",
        r"python3[0-9]+\.dll",
        r"python(?:[0-9]+(?:\.[0-9]+)?(?:[dmt]{1,3})?)?",
        r"pythonw?(?:[0-9]+(?:\.[0-9]+)?(?:[dmt]{1,3})?)?\.exe",
    ):
        categories.add("python_runtime")
    if matches(
        r"libtorch(?:[_a-z0-9.-]*)\.so(?:\.[0-9]+)*",
        r"libtorch(?:[_a-z0-9.-]*)\.dylib",
        r"torch(?:[_a-z0-9.-]*)\.dll",
    ):
        categories.add("torch")
    if matches(
        r"libopenblas(?:[_a-z0-9.-]*)\.so(?:\.[0-9]+)*",
        r"libblas\.so(?:\.[0-9]+)*",
        r"libmkl(?:[_a-z0-9.-]*)\.so(?:\.[0-9]+)*",
        r"mkl(?:[_a-z0-9.-]*)\.dll",
        r"libblis(?:[_a-z0-9.-]*)\.so(?:\.[0-9]+)*",
        r"blis(?:[_a-z0-9.-]*)\.dll",
    ):
        categories.add("blas")
    return sorted(categories)


def _loaded_dynamic_libraries() -> dict[str, Any]:
    paths = inventory._loaded_library_paths()
    records = []
    for path in paths:
        resolved = path.resolve()
        records.append(
            {
                "categories": _library_categories(resolved.name),
                "file_name": resolved.name,
                "file_sha256": file_sha256(resolved),
                "resolved_path_sha256": _hash_text(str(resolved)),
            }
        )
    records.sort(key=canonical_json_bytes)
    category_counts = {
        category: sum(category in record["categories"] for record in records)
        for category in LOADED_LIBRARY_CATEGORIES
    }
    supported = Path("/proc/self/maps").is_file() or sys.platform == "win32"
    return {
        "category_counts": category_counts,
        "probe_method": "PROC_SELF_MAPS"
        if Path("/proc/self/maps").is_file()
        else "WINDOWS_ENUM_PROCESS_MODULES"
        if sys.platform == "win32"
        else "UNAVAILABLE",
        "probe_ok": supported and bool(records),
        "records": records,
        "records_sha256": sha256_value(records),
        "unhashed_mapping_count": sum(record["file_sha256"] is None for record in records),
    }


def _threadpool_runtime(modules: Mapping[str, Any]) -> dict[str, Any]:
    try:
        threadpoolctl = importlib.import_module("threadpoolctl")
        information = threadpoolctl.threadpool_info()
    except (ImportError, OSError, RuntimeError, TypeError, ValueError, AttributeError) as exc:
        return {
            "error_message_sha256": _hash_text(str(exc)),
            "error_type": type(exc).__name__,
            "probe_ok": False,
            "records": [],
            "records_sha256": sha256_value([]),
        }
    records = []
    malformed = type(information) is not list
    if type(information) is list:
        for value in information:
            if type(value) is not dict:
                malformed = True
                continue
            raw_path = value.get("filepath")
            path = Path(raw_path).resolve() if type(raw_path) is str and raw_path else None
            count = value.get("num_threads")
            records.append(
                {
                    "file_name": path.name if path is not None else None,
                    "file_sha256": file_sha256(path) if path is not None else None,
                    "internal_api": str(value.get("internal_api"))
                    if value.get("internal_api") is not None
                    else None,
                    "num_threads": count if type(count) is int and count > 0 else None,
                    "resolved_path_sha256": _hash_text(str(path)) if path is not None else None,
                    "threading_layer": str(value.get("threading_layer"))
                    if value.get("threading_layer") is not None
                    else None,
                    "user_api": str(value.get("user_api"))
                    if value.get("user_api") is not None
                    else None,
                    "version": str(value.get("version"))
                    if value.get("version") is not None
                    else None,
                }
            )
    records.sort(key=canonical_json_bytes)
    return {
        "error_message_sha256": None if not malformed else _hash_text("malformed threadpool_info"),
        "error_type": None if not malformed else "MalformedThreadpoolReadback",
        "probe_ok": not malformed,
        "records": records,
        "records_sha256": sha256_value(records),
    }


def _safe_call(callable_object: Any) -> Any:
    try:
        return callable_object()
    except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
        return None


def _torch_identity(torch: Any | None) -> dict[str, Any]:
    if torch is None:
        return {
            "available": False,
            "build": None,
            "compile_policy": None,
            "determinism": None,
            "dtype_policy": None,
            "thread_policy": None,
        }
    cuda = getattr(torch, "cuda", None)
    cudnn = getattr(getattr(torch, "backends", None), "cudnn", None)
    cuda_backend = getattr(getattr(torch, "backends", None), "cuda", None)
    matmul = getattr(cuda_backend, "matmul", None)
    build = {
        "cuda_version": getattr(getattr(torch, "version", None), "cuda", None),
        "cudnn_version": _safe_call(cudnn.version) if cudnn is not None else None,
        "git_version": getattr(getattr(torch, "version", None), "git_version", None),
        "nccl_version": _safe_call(getattr(cuda, "nccl", None).version)
        if getattr(cuda, "nccl", None) is not None
        else None,
        "torch_version": getattr(torch, "__version__", None),
    }
    dynamo_config = getattr(getattr(torch, "_dynamo", None), "config", None)
    inductor_config = getattr(getattr(torch, "_inductor", None), "config", None)
    compile_configuration = {
        "dynamo_assume_static_by_default": getattr(dynamo_config, "assume_static_by_default", None),
        "dynamo_dynamic_shapes": getattr(dynamo_config, "dynamic_shapes", None),
        "dynamo_suppress_errors": getattr(dynamo_config, "suppress_errors", None),
        "inductor_max_autotune": getattr(inductor_config, "max_autotune", None),
        "inductor_triton_cudagraphs": getattr(
            getattr(inductor_config, "triton", None), "cudagraphs", None
        ),
        "torch_environment": {
            name: _numeric_environment_record(name) for name in TORCH_ENVIRONMENT
        },
    }
    compile_configuration["torch_environment_sha256"] = sha256_value(
        compile_configuration["torch_environment"]
    )
    compile_policy = {
        "actual_workload_compile_invocations_observed": False,
        "backend": None,
        "configuration": compile_configuration,
        "configuration_sha256": sha256_value(compile_configuration),
        "dynamic": None,
        "execution_binding_implemented": False,
        "fullgraph": None,
        "options_sha256": None,
    }
    default_device = (
        _safe_call(torch.get_default_device) if hasattr(torch, "get_default_device") else None
    )
    float32_precision = (
        _safe_call(torch.get_float32_matmul_precision)
        if hasattr(torch, "get_float32_matmul_precision")
        else None
    )
    warn_only = (
        _safe_call(torch.is_deterministic_algorithms_warn_only_enabled)
        if hasattr(torch, "is_deterministic_algorithms_warn_only_enabled")
        else None
    )
    return {
        "available": True,
        "build": build,
        "compile_policy": compile_policy,
        "determinism": {
            "algorithms_enabled": bool(_safe_call(torch.are_deterministic_algorithms_enabled)),
            "algorithms_warn_only": warn_only,
            "cudnn_benchmark": getattr(cudnn, "benchmark", None),
            "cudnn_deterministic": getattr(cudnn, "deterministic", None),
            "debug_mode": _safe_call(torch.get_deterministic_debug_mode),
        },
        "dtype_policy": {
            "amp_active": bool(_safe_call(torch.is_autocast_enabled)),
            "cudnn_allow_tf32": getattr(cudnn, "allow_tf32", None),
            "default_device": str(default_device) if default_device is not None else None,
            "default_dtype": str(_safe_call(torch.get_default_dtype)),
            "float32_matmul_precision": float32_precision,
            "matmul_allow_tf32": getattr(matmul, "allow_tf32", None),
        },
        "thread_policy": {
            "inter_op_threads": _safe_call(torch.get_num_interop_threads),
            "intra_op_threads": _safe_call(torch.get_num_threads),
        },
    }


def _numpy_policy(numpy: Any | None) -> dict[str, Any]:
    if numpy is None:
        return {"available": False, "error_policy": None, "version": None}
    return {
        "available": True,
        "error_policy": dict(_safe_call(numpy.geterr) or {}),
        "version": getattr(numpy, "__version__", None),
    }


def _cuda_visible_devices_semantics(nvidia: Mapping[str, Any]) -> dict[str, Any]:
    value = os.environ.get("CUDA_VISIBLE_DEVICES")
    tokens = (
        [] if value is None or not value.strip() else [token.strip() for token in value.split(",")]
    )
    devices_by_index = {record["index"]: record for record in nvidia["devices"]}
    devices_by_uuid = {record["uuid_sha256"]: record for record in nvidia["devices"]}
    records = []
    for position, token in enumerate(tokens):
        kind = "OTHER"
        ordinal_value = None
        device = None
        if re.fullmatch(r"[0-9]+", token):
            kind = "ORDINAL"
            ordinal_value = int(token)
            device = devices_by_index.get(ordinal_value)
        elif token.upper().startswith("GPU-"):
            kind = "GPU_UUID"
            device = devices_by_uuid.get(_hash_text(token.upper()))
        elif token.upper().startswith("MIG-"):
            kind = "MIG_UUID"
        records.append(
            {
                "inventory_match": device is not None,
                "kind": kind,
                "ordinal_value": ordinal_value,
                "position": position,
            }
        )
    if value is None:
        policy = "UNSET"
    elif value == "":
        policy = "EXPLICIT_EMPTY"
    else:
        policy = "ORDERED_" + "_".join(record["kind"] for record in records)
    body = {
        "explicit_empty": value == "",
        "instance_token_hashes_retained": False,
        "ordered_token_semantics": records,
        "present": value is not None,
        "selection_policy": policy,
        "token_count": len(records),
    }
    return {**body, "semantics_sha256": sha256_value(body)}


def _numeric_environment_record(name: str) -> dict[str, Any]:
    value = os.environ.get(name)
    integer_value = None
    if value is not None and re.fullmatch(r"[0-9]+", value):
        try:
            integer_value = int(value)
        except ValueError:  # pragma: no cover - guarded by the regular expression
            integer_value = None
    safe_exact_value = None
    if value is not None and re.fullmatch(r"(?i)(?:0|1|false|true|:[0-9]+:[0-9]+)", value):
        safe_exact_value = value.upper()
    return {
        "explicit_empty": value == "",
        "integer_value": integer_value,
        "present": value is not None,
        "safe_exact_value": safe_exact_value,
        "value_sha256": _optional_text_hash(value),
    }


def _rng_state(modules: Mapping[str, Any]) -> dict[str, Any]:
    python_state_sha256 = _hash_text(repr(random.getstate()))
    numpy_state_sha256 = None
    numpy = modules.get("numpy")
    if numpy is not None:
        state = _safe_call(numpy.random.get_state)
        if type(state) is tuple and len(state) == 5:
            algorithm, keys, position, has_gauss, cached_gaussian = state
            key_bytes = _safe_call(keys.tobytes) if hasattr(keys, "tobytes") else None
            if type(key_bytes) is bytes:
                numpy_state_sha256 = sha256_value(
                    {
                        "algorithm": str(algorithm),
                        "cached_gaussian_hex": float(cached_gaussian).hex(),
                        "has_gauss": int(has_gauss),
                        "keys_sha256": sha256_bytes(key_bytes),
                        "position": int(position),
                    }
                )
    torch = modules.get("torch")
    torch_cpu_sha256 = None
    torch_cuda_sha256: list[str] = []
    cuda_probe_error_type = None
    cuda_probe_error_message_sha256 = None
    if torch is not None:
        cpu_state = _safe_call(torch.get_rng_state)
        if cpu_state is not None:
            raw = _safe_call(lambda: cpu_state.cpu().numpy().tobytes())
            if type(raw) is bytes:
                torch_cpu_sha256 = sha256_bytes(raw)
        try:
            if bool(torch.cuda.is_available()):
                for state in torch.cuda.get_rng_state_all():
                    raw = state.cpu().numpy().tobytes()
                    torch_cuda_sha256.append(sha256_bytes(raw))
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as exc:
            cuda_probe_error_type = type(exc).__name__
            cuda_probe_error_message_sha256 = _hash_text(str(exc))
    body = {
        "numpy_legacy_global_state_sha256": numpy_state_sha256,
        "python_random_state_sha256": python_state_sha256,
        "torch_cpu_rng_state_sha256": torch_cpu_sha256,
        "torch_cuda_probe_error_message_sha256": cuda_probe_error_message_sha256,
        "torch_cuda_probe_error_type": cuda_probe_error_type,
        "torch_cuda_rng_state_sha256": torch_cuda_sha256,
    }
    return {"state": body, "rng_state_sha256": sha256_value(body)}


def _numerical_policy(
    modules: Mapping[str, Any],
    seed_registry_sha256: str,
    nvidia: Mapping[str, Any],
) -> dict[str, Any]:
    # Reading TorchInductor configuration may initialize its cache environment.
    # Stabilize that readback before freezing the generic numerical environment.
    torch_identity = _torch_identity(modules.get("torch"))
    thread_environment = {name: _numeric_environment_record(name) for name in THREAD_ENVIRONMENT}
    body = {
        "cuda_visible_devices_semantics": _cuda_visible_devices_semantics(nvidia),
        "numpy": _numpy_policy(modules.get("numpy")),
        "python_hash_seed": _numeric_environment_record("PYTHONHASHSEED"),
        "seed_application_attestation_implemented": False,
        "seed_registry_sha256": seed_registry_sha256,
        "thread_environment": thread_environment,
        "torch": torch_identity,
    }
    return body


def _scientific_libraries(
    imports: Mapping[str, Mapping[str, Any]], modules: Mapping[str, Any]
) -> dict[str, Any]:
    blas = _blas_dispatch(modules.get("numpy"))
    threadpool = _threadpool_runtime(modules)
    # Snapshot mappings after every diagnostic probe so collector-induced lazy
    # imports cannot appear as a spurious workload transition at ENV_POST.
    loaded = _loaded_dynamic_libraries()
    return {
        "actual_loaded_dynamic_libraries": loaded,
        "blas_dispatch": blas,
        "packages": [dict(imports[name]) for name in SCIENTIFIC_IMPORTS],
        "threadpool_runtime": threadpool,
    }


def _blas_dispatch(numpy: Any | None) -> dict[str, Any]:
    if numpy is None:
        return {
            "numpy_available": False,
            "probe_completed": False,
            "show_config_sha256": None,
            "show_runtime_sha256": None,
        }
    config_output = io.StringIO()
    runtime_output = io.StringIO()
    error_type = None
    error_message_sha256 = None
    multiplication_completed = False
    try:
        left = numpy.asarray([[1.0, 2.0], [3.0, 4.0]], dtype=numpy.float64)
        right = numpy.asarray([[5.0, 6.0], [7.0, 8.0]], dtype=numpy.float64)
        multiplication_completed = bool((left @ right).shape == (2, 2))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with (
                contextlib.redirect_stdout(config_output),
                contextlib.redirect_stderr(config_output),
            ):
                numpy.show_config()
        if hasattr(numpy, "show_runtime"):
            with (
                contextlib.redirect_stdout(runtime_output),
                contextlib.redirect_stderr(runtime_output),
            ):
                numpy.show_runtime()
    except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as exc:
        error_type = type(exc).__name__
        error_message_sha256 = _hash_text(str(exc))
    return {
        "error_message_sha256": error_message_sha256,
        "error_type": error_type,
        "numpy_available": True,
        "probe_completed": multiplication_completed and error_type is None,
        "show_config_sha256": _hash_text(config_output.getvalue()),
        "show_runtime_sha256": (
            _hash_text(runtime_output.getvalue()) if runtime_output.getvalue() else None
        ),
    }


def _read_linux_memory_limit(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {"bytes": None, "kind": "UNAVAILABLE"}
    try:
        value = path.read_text(encoding="ascii", errors="strict").strip()
    except (OSError, UnicodeError):
        return {"bytes": None, "kind": "UNAVAILABLE"}
    if value == "max":
        return {"bytes": None, "kind": "UNLIMITED"}
    if re.fullmatch(r"[0-9]+", value):
        return {"bytes": int(value), "kind": "FINITE"}
    return {"bytes": None, "kind": "UNAVAILABLE"}


def _linux_resource_topology(
    raw_numa: Mapping[str, Any], *, cgroup_target: Path | None, cgroup_version: int | None
) -> dict[str, Any]:
    raw_topology = raw_numa.get("topology")
    cpu_records = []
    if raw_numa.get("probe_ok") and type(raw_topology) is list:
        for raw_record in raw_topology:
            if (
                type(raw_record) is not list
                or len(raw_record) != 4
                or not all(type(value) is int and value >= 0 for value in raw_record)
            ):
                cpu_records = []
                break
            cpu, node, socket_id, core = raw_record
            cpu_records.append(
                {
                    "core_id": core,
                    "logical_cpu_id": cpu,
                    "numa_node_id": node,
                    "socket_id": socket_id,
                }
            )
    cpu_records.sort(key=canonical_json_bytes)
    cpu_probe_ok = bool(
        cpu_records
        and len({record["logical_cpu_id"] for record in cpu_records}) == len(cpu_records)
    )
    if not cpu_probe_ok:
        cpu_records = []

    memory_records = []
    for path in sorted(Path("/sys/devices/system/node").glob("node[0-9]*/meminfo")):
        match = re.fullmatch(r"node([0-9]+)", path.parent.name)
        if match is None:
            continue
        try:
            lines = path.read_text(encoding="ascii", errors="strict").splitlines()
        except (OSError, UnicodeError):
            continue
        memory_kib = None
        for line in lines:
            total_match = re.fullmatch(r"Node [0-9]+ MemTotal:\s*([0-9]+) kB", line.strip())
            if total_match is not None:
                memory_kib = int(total_match.group(1))
                break
        if memory_kib is not None and memory_kib > 0:
            memory_records.append(
                {
                    "memory_total_bytes": memory_kib * 1024,
                    "numa_node_id": int(match.group(1)),
                }
            )
    memory_records.sort(key=canonical_json_bytes)
    topology_nodes = {record["numa_node_id"] for record in cpu_records}
    memory_nodes = {record["numa_node_id"] for record in memory_records}
    memory_probe_ok = bool(memory_records and topology_nodes == memory_nodes)
    if not memory_probe_ok:
        memory_records = []

    policy = {
        "memory_high": _read_linux_memory_limit(
            cgroup_target / "memory.high"
            if cgroup_target is not None and cgroup_version == 2
            else None
        ),
        "memory_max": _read_linux_memory_limit(
            cgroup_target / "memory.max"
            if cgroup_target is not None and cgroup_version == 2
            else None
        ),
        "memory_swap_max": _read_linux_memory_limit(
            cgroup_target / "memory.swap.max"
            if cgroup_target is not None and cgroup_version == 2
            else None
        ),
    }
    try:
        smt_control = (
            Path("/sys/devices/system/cpu/smt/control")
            .read_text(encoding="ascii", errors="strict")
            .strip()
        )
    except (OSError, UnicodeError):
        smt_control = None
    try:
        smt_text = (
            Path("/sys/devices/system/cpu/smt/active")
            .read_text(encoding="ascii", errors="strict")
            .strip()
        )
        smt_active = int(smt_text) if smt_text in {"0", "1"} else None
    except (OSError, UnicodeError):
        smt_active = None
    static_complete = bool(
        cpu_probe_ok
        and memory_probe_ok
        and smt_control
        and smt_active in {0, 1}
        and all(record["kind"] in {"FINITE", "UNLIMITED"} for record in policy.values())
    )
    return {
        "cgroup_memory_policy": policy,
        "cpu_topology_probe_ok": cpu_probe_ok,
        "cpu_topology_records": cpu_records,
        "cpu_topology_records_sha256": sha256_value(cpu_records),
        "memory_node_probe_ok": memory_probe_ok,
        "memory_node_records": memory_records,
        "memory_node_records_sha256": sha256_value(memory_records),
        "smt_active": smt_active,
        "smt_control": smt_control,
        "static_policy_probe_complete": static_complete,
    }


def _read_inherited_cpuset_pair(
    *,
    target: Path,
    base: Path,
    cpu_name: str,
    mem_name: str,
    allow_missing_ancestor: bool,
) -> tuple[str | None, str | None]:
    """Read the nearest observed cpuset effective pair without escaping its mount."""

    try:
        resolved_base = base.resolve()
        current = target.resolve()
        current.relative_to(resolved_base)
    except (OSError, RuntimeError, ValueError):
        return None, None

    while True:
        values: list[str | None] = []
        missing = 0
        for file_name in (cpu_name, mem_name):
            candidate = current / file_name
            try:
                resolved_candidate = candidate.resolve()
                resolved_candidate.relative_to(resolved_base)
                value = resolved_candidate.read_text(encoding="ascii").strip()
            except FileNotFoundError:
                missing += 1
                value = None
            except (OSError, RuntimeError, UnicodeError, ValueError):
                value = None
            values.append(value)

        if missing != 2 or not allow_missing_ancestor:
            return values[0], values[1]
        if current == resolved_base:
            return None, None
        parent = current.parent
        try:
            parent.relative_to(resolved_base)
        except ValueError:
            return None, None
        if parent == current:
            return None, None
        current = parent


def _linux_allocation(raw_numa: Mapping[str, Any]) -> dict[str, Any]:
    affinity: list[int] | None = None
    if hasattr(os, "sched_getaffinity"):
        try:
            affinity = sorted(os.sched_getaffinity(0))
        except OSError:
            affinity = None
    status_values: dict[str, str | None] = {
        "cpus_allowed_list": None,
        "mems_allowed_list": None,
    }
    try:
        for line in (
            Path("/proc/self/status").read_text(encoding="utf-8", errors="replace").splitlines()
        ):
            if line.startswith("Cpus_allowed_list:"):
                status_values["cpus_allowed_list"] = line.split(":", 1)[1].strip()
            elif line.startswith("Mems_allowed_list:"):
                status_values["mems_allowed_list"] = line.split(":", 1)[1].strip()
    except OSError:
        pass
    cgroup_path = None
    cgroup_version = None
    controllers = None
    try:
        lines = Path("/proc/self/cgroup").read_text(encoding="utf-8", errors="strict").splitlines()
    except (OSError, UnicodeError):
        lines = []
    for line in lines:
        parts = line.split(":", 2)
        if len(parts) != 3:
            continue
        hierarchy, controller_text, relative = parts
        if hierarchy == "0" and not controller_text:
            cgroup_version = 2
            cgroup_path = relative
            controllers = "UNIFIED"
            break
        if "cpuset" in controller_text.split(","):
            cgroup_version = 1
            cgroup_path = relative
            controllers = "CPUSET"
            break
    cpus_effective = None
    mems_effective = None
    target: Path | None = None
    if cgroup_path is not None:
        relative = cgroup_path.lstrip("/")
        base = Path("/sys/fs/cgroup") if cgroup_version == 2 else Path("/sys/fs/cgroup/cpuset")
        try:
            target = (base / relative).resolve()
            target.relative_to(base.resolve())
        except (OSError, RuntimeError, ValueError):
            target = None
        if target is not None:
            cpu_name = "cpuset.cpus.effective" if cgroup_version == 2 else "cpuset.effective_cpus"
            mem_name = "cpuset.mems.effective" if cgroup_version == 2 else "cpuset.effective_mems"
            cpus_effective, mems_effective = _read_inherited_cpuset_pair(
                target=target,
                base=base,
                cpu_name=cpu_name,
                mem_name=mem_name,
                allow_missing_ancestor=cgroup_version == 2,
            )
    return {
        "cgroup": {
            "controllers": controllers,
            "cpus_effective": cpus_effective,
            "mems_effective": mems_effective,
            "path_sha256": _optional_text_hash(cgroup_path),
            "probe_ok": bool(cgroup_path and cpus_effective and mems_effective),
            "version": cgroup_version,
        },
        "process_affinity": {"logical_cpu_ids": affinity, "probe_ok": affinity is not None},
        "proc_status": status_values,
        "resource_topology": _linux_resource_topology(
            raw_numa, cgroup_target=target, cgroup_version=cgroup_version
        ),
    }


def _windows_processor_groups(logical_cpu_count: int | None) -> dict[str, Any]:
    active_counts: list[int] = []
    process_groups: list[int] = []
    group_probe_ok = False
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetCurrentProcess.argtypes = []
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            kernel32.GetActiveProcessorGroupCount.argtypes = []
            kernel32.GetActiveProcessorGroupCount.restype = wintypes.WORD
            kernel32.GetActiveProcessorCount.argtypes = [wintypes.WORD]
            kernel32.GetActiveProcessorCount.restype = wintypes.DWORD
            kernel32.GetProcessGroupAffinity.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(wintypes.USHORT),
                ctypes.POINTER(wintypes.USHORT),
            ]
            kernel32.GetProcessGroupAffinity.restype = wintypes.BOOL
            group_count = int(kernel32.GetActiveProcessorGroupCount())
            active_counts = [
                int(kernel32.GetActiveProcessorCount(index)) for index in range(group_count)
            ]
            count = wintypes.USHORT(0)
            kernel32.GetProcessGroupAffinity(
                kernel32.GetCurrentProcess(), ctypes.byref(count), None
            )
            if count.value:
                groups = (wintypes.USHORT * count.value)()
                if kernel32.GetProcessGroupAffinity(
                    kernel32.GetCurrentProcess(), ctypes.byref(count), groups
                ):
                    process_groups = sorted(int(groups[index]) for index in range(count.value))
                    group_probe_ok = True
        except (AttributeError, OSError, TypeError, ValueError):
            pass
    required = bool((logical_cpu_count or 0) > 64)
    legacy_affinity = (
        inventory._process_affinity()
        if sys.platform == "win32"
        else {"logical_cpu_ids": None, "probe_ok": False}
    )
    # Thread-by-thread group affinity and CPU Set enumeration are not yet
    # implemented.  The verifier can validate future complete evidence, but
    # this collector never promotes the partial process-level readback.
    return {
        "active_processor_counts": active_counts,
        "active_processor_group_count": len(active_counts) if active_counts else None,
        "cpu_set_ids": None,
        "cpu_set_probe_complete": False,
        "group_aware_evidence_complete": False,
        "group_probe_ok": group_probe_ok,
        "legacy_process_affinity": legacy_affinity,
        "observed_thread_count": 0,
        "process_thread_count": None,
        "process_group_ids": process_groups,
        "required": required,
        "thread_enumeration_complete": False,
        "thread_group_affinities": [],
    }


def _selected_device_binding(
    profile: str,
    selected_device_ordinal: int | None,
    nvidia: Mapping[str, Any],
    torch: Any | None,
) -> dict[str, Any]:
    visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    tokens = (
        []
        if visible is None or not visible.strip()
        else [token.strip() for token in visible.split(",")]
    )
    token_kind = None
    if len(tokens) == 1:
        token = tokens[0]
        token_kind = (
            "ORDINAL"
            if re.fullmatch(r"[0-9]+", token)
            else "GPU_UUID"
            if token.upper().startswith("GPU-")
            else "MIG_UUID"
            if token.upper().startswith("MIG-")
            else "OTHER"
        )
    current_ordinal = None
    properties: dict[str, Any] | None = None
    error_type = None
    error_message_sha256 = None
    if torch is not None:
        try:
            if bool(torch.cuda.is_available()):
                current_ordinal = int(torch.cuda.current_device())
                observed = torch.cuda.get_device_properties(current_ordinal)
                raw_uuid = getattr(observed, "uuid", None)
                uuid_text = str(raw_uuid).upper() if raw_uuid is not None else ""
                uuid_valid = _valid_gpu_uuid(uuid_text)
                properties = {
                    "compute_capability": f"{int(observed.major)}.{int(observed.minor)}",
                    "name": str(observed.name),
                    "total_memory_bytes": int(observed.total_memory),
                    "uuid_sha256": _hash_text(uuid_text) if uuid_valid else None,
                    "uuid_format": ("NVIDIA_GPU_UUID" if uuid_valid else "INVALID_OR_UNAVAILABLE"),
                }
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as exc:
            error_type = type(exc).__name__
            error_message_sha256 = _hash_text(str(exc))
    selected_inventory = None
    candidate = None
    if len(tokens) == 1:
        token = tokens[0]
        if re.fullmatch(r"[0-9]+", token):
            physical_index = int(token)
            candidate = next(
                (record for record in nvidia["devices"] if record["index"] == physical_index),
                None,
            )
        else:
            token_sha256 = _hash_text(token.upper())
            candidate = next(
                (record for record in nvidia["devices"] if record["uuid_sha256"] == token_sha256),
                None,
            )
    elif visible is None and type(current_ordinal) is int:
        candidate = next(
            (record for record in nvidia["devices"] if record["index"] == current_ordinal),
            None,
        )
    if candidate is not None:
        selected_inventory = {
            "compute_capability": candidate["compute_capability"],
            "driver_version": candidate["driver_version"],
            "memory_total_mib": candidate["memory_total_mib"],
            "name": candidate["name"],
            "pci_bus_id_sha256": candidate["pci_bus_id_sha256"],
            "pci_bus_id_format": candidate["pci_bus_id_format"],
            "total_memory_bytes": candidate["total_memory_bytes"],
            "uuid_sha256": candidate["uuid_sha256"],
            "uuid_format": candidate["uuid_format"],
            "vbios_version_sha256": candidate["vbios_version_sha256"],
        }
    inventory_match = bool(
        properties is not None
        and selected_inventory is not None
        and properties["name"] == selected_inventory["name"]
        and properties["compute_capability"] == selected_inventory["compute_capability"]
        and properties["total_memory_bytes"] == selected_inventory["total_memory_bytes"]
        and properties["uuid_format"] == "NVIDIA_GPU_UUID"
        and selected_inventory["uuid_format"] == "NVIDIA_GPU_UUID"
        and selected_inventory["pci_bus_id_format"] == "CANONICAL_DOMAIN_BUS_DEVICE_FUNCTION"
        and not _known_placeholder_identifier_sha256(properties["uuid_sha256"])
        and not _known_placeholder_identifier_sha256(selected_inventory["pci_bus_id_sha256"])
        and properties["uuid_sha256"] == selected_inventory["uuid_sha256"]
    )
    requested_matches_runtime = bool(
        selected_device_ordinal is None or selected_device_ordinal == current_ordinal
    )
    binding_complete = bool(
        (
            profile == "STRICT_CPU_REF"
            and visible == ""
            and not tokens
            and selected_device_ordinal is None
            and current_ordinal is None
            and properties is None
            and selected_inventory is None
            and error_type is None
            and error_message_sha256 is None
        )
        or (
            profile == "STRICT_GPU_REF"
            and len(tokens) == 1
            and visible == tokens[0]
            and _hash_text(visible) == _hash_text(tokens[0])
            and token_kind == "GPU_UUID"
            and _valid_gpu_uuid(tokens[0])
            and tokens[0] == tokens[0].upper()
            and _hash_text(tokens[0]) == selected_inventory["uuid_sha256"]
            and current_ordinal == 0
            and inventory_match
            and requested_matches_runtime
            and error_type is None
            and error_message_sha256 is None
        )
    )
    return {
        "binding_complete": binding_complete,
        "cuda_visible_devices_present": visible is not None,
        "cuda_visible_devices_sha256": _optional_text_hash(visible),
        "cuda_visible_token_count": len(tokens),
        "cuda_visible_token_kind": token_kind,
        "cuda_visible_token_sha256": [_hash_text(token) for token in tokens],
        "cuda_visible_value_is_single_trimmed_token": bool(
            visible is not None and len(tokens) == 1 and visible == tokens[0]
        ),
        "error_message_sha256": error_message_sha256,
        "error_type": error_type,
        "inventory_match": inventory_match,
        "requested_device_ordinal": selected_device_ordinal,
        "runtime_current_device_ordinal": current_ordinal,
        "runtime_properties": properties,
        "selected_inventory_binding": selected_inventory,
    }


def _allocation_identity(
    *,
    profile: str,
    scheduler_job_id_sha256: str | None,
    selected_device_ordinal: int | None,
    nvidia: Mapping[str, Any],
    raw_numa: Mapping[str, Any],
    torch: Any | None,
) -> dict[str, Any]:
    logical_cpu_count = os.cpu_count()
    scheduler = {
        name: {
            "present": os.environ.get(name) is not None,
            "value_sha256": _optional_text_hash(os.environ.get(name)),
        }
        for name in SCHEDULER_ENVIRONMENT
    }
    return {
        "execution_boundary": _container_namespace_boundary(),
        "linux": _linux_allocation(raw_numa) if sys.platform.startswith("linux") else None,
        "logical_cpu_count": logical_cpu_count,
        "nvidia_device_inventory": {
            "devices": [dict(record) for record in nvidia["devices"]],
            "exit_code": nvidia["exit_code"],
            "failure_type": nvidia["failure_type"],
            "probe_ok": nvidia["probe_ok"],
            "stderr_sha256": nvidia["stderr_sha256"],
            "stdout_sha256": nvidia["stdout_sha256"],
        },
        "platform_family": "WINDOWS"
        if sys.platform == "win32"
        else "LINUX"
        if sys.platform.startswith("linux")
        else "OTHER",
        "scheduler_environment": scheduler,
        "scheduler_job_id_sha256": scheduler_job_id_sha256,
        "selected_accelerator": _selected_device_binding(
            profile, selected_device_ordinal, nvidia, torch
        ),
        "windows_processor_groups": _windows_processor_groups(logical_cpu_count),
    }


def _process_identity() -> dict[str, Any]:
    start_ticks = None
    try:
        stat = Path("/proc/self/stat").read_text(encoding="ascii", errors="strict")
        right = stat.rfind(")")
        fields = stat[right + 2 :].split()
        start_ticks = int(fields[19])
    except (OSError, UnicodeError, ValueError, IndexError):
        start_ticks = None
    executable = Path(sys.executable).resolve()
    return {
        "boot_id_sha256": _read_identifier_hash(
            Path("/proc/sys/kernel/random/boot_id"), uppercase=True
        ),
        "executable_sha256": file_sha256(executable),
        "parent_process_id": os.getppid(),
        "process_id": os.getpid(),
        "process_start_ticks": start_ticks,
    }


def _axis(evidence: Mapping[str, Any]) -> dict[str, Any]:
    material = dict(evidence)
    return {"evidence": material, "identity_sha256": sha256_value(material)}


def _collect_factor_axes(
    *,
    repo: Path,
    seed_registry_sha256: str,
    profile: str,
    scheduler_job_id_sha256: str | None,
    selected_device_ordinal: int | None,
) -> tuple[
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
]:
    imports, modules = _collect_imports()
    # Force only readback-level CUDA initialization, never a model operation.
    torch = modules.get("torch")
    if torch is not None:
        _safe_call(torch.cuda.is_available)
    nvidia = _nvidia_inventory(repo)
    raw_numa = inventory._numa_identity(repo)
    allocation = _allocation_identity(
        profile=profile,
        scheduler_job_id_sha256=scheduler_job_id_sha256,
        selected_device_ordinal=selected_device_ordinal,
        nvidia=nvidia,
        raw_numa=raw_numa,
        torch=modules.get("torch"),
    )
    sumo_traci = {
        "sumo": _sumo_runtime(repo, imports),
        "sumolib": dict(imports["sumolib"]),
        "traci": dict(imports["traci"]),
    }
    numerical_policy = _numerical_policy(modules, seed_registry_sha256, nvidia)
    _rng_state(modules)
    scientific_libraries = _scientific_libraries(imports, modules)
    # Freeze interpreter-path evidence only after probes that may lazily import
    # modules or load native libraries have completed.
    path_environment = _path_environment(repo)
    interpreter = _interpreter_runtime(path_environment)
    axes = {
        "physical_hardware": _axis(
            _physical_hardware(repo, nvidia, raw_numa, allocation, profile=profile)
        ),
        "firmware_driver": _axis(_firmware_driver(repo, nvidia, allocation, profile=profile)),
        "os_kernel": _axis(_os_kernel()),
        "interpreter_runtime": _axis(interpreter),
        "sumo_traci_runtime": _axis(sumo_traci),
        "scientific_libraries": _axis(scientific_libraries),
        "numerical_policy": _axis(numerical_policy),
    }
    if tuple(axes) != FACTOR_AXES:
        raise ComputeAuditError("collector factor-axis order differs from v0.3")
    return axes, modules, nvidia, imports, allocation


def _phase_state(
    *,
    modules: Mapping[str, Any],
    checkpoint_input_manifest_sha256: str,
    checkpoint_output_manifest_sha256: str | None,
) -> dict[str, Any]:
    rng = _rng_state(modules)
    checkpoint = {
        "checkpoint_input_manifest_sha256": checkpoint_input_manifest_sha256,
        "checkpoint_output_manifest_sha256": checkpoint_output_manifest_sha256,
        "observation_semantics": "CALLER_DECLARATION_NOT_ARTIFACT_REPLAY",
    }
    return {
        "checkpoint_identity": checkpoint,
        "checkpoint_identity_sha256": sha256_value(checkpoint),
        "rng_state": rng["state"],
        "rng_state_sha256": rng["rng_state_sha256"],
    }


def begin_evidence(
    *,
    repo: Path,
    profile: str,
    run_id: str,
    workload_id: str,
    workload_spec_sha256: str,
    scientific_input_manifest_sha256: str,
    seed_registry_sha256: str,
    checkpoint_input_manifest_sha256: str,
    scheduler_job_id: str | None = None,
    selected_device_ordinal: int | None = None,
    required_post_loaded_library_categories: Sequence[str] | None = None,
    contract_path: Path = DEFAULT_CONTRACT,
    evidence_mode: str = EVIDENCE_MODE,
) -> EvidenceContext:
    repo = repo.resolve()
    if not repo.is_dir():
        raise ComputeAuditError("repository path is not a directory")
    contract_path = contract_path if contract_path.is_absolute() else repo / contract_path
    contract, raw = load_authoritative_contract(contract_path)
    if profile not in contract["profiles"]:
        raise ComputeAuditError("profile is not declared by v0.3")
    require_identifier(run_id, name="run id")
    require_identifier(workload_id, name="workload id")
    require_sha256(workload_spec_sha256, name="workload specification SHA-256")
    require_sha256(
        scientific_input_manifest_sha256,
        name="scientific input manifest raw SHA-256",
    )
    require_sha256(seed_registry_sha256, name="seed registry SHA-256")
    require_sha256(checkpoint_input_manifest_sha256, name="checkpoint input manifest SHA-256")
    if selected_device_ordinal is not None and (
        type(selected_device_ordinal) is not int or selected_device_ordinal < 0
    ):
        raise ComputeAuditError("selected device ordinal must be a non-negative integer")
    if scheduler_job_id is not None and not scheduler_job_id:
        raise ComputeAuditError("scheduler job id cannot be empty")
    if evidence_mode not in {EVIDENCE_MODE, CLI_EVIDENCE_MODE}:
        raise ComputeAuditError("unsupported v0.3 evidence mode")
    defaults = tuple(
        contract["profiles"][profile]["default_required_post_loaded_library_categories"]
    )
    required_categories = (
        defaults
        if required_post_loaded_library_categories is None
        else tuple(required_post_loaded_library_categories)
    )
    if (
        required_categories != tuple(sorted(set(required_categories)))
        or not set(defaults) <= set(required_categories)
        or not set(required_categories) <= set(LOADED_LIBRARY_CATEGORIES)
    ):
        raise ComputeAuditError(
            "required POST loaded-library categories must be sorted, unique, "
            "recognized, and include profile defaults"
        )
    return EvidenceContext(
        repo=repo,
        contract_path=contract_path.resolve(),
        contract_sha256=sha256_bytes(raw),
        profile=profile,
        run_id=run_id,
        workload_id=workload_id,
        workload_spec_sha256=workload_spec_sha256,
        scientific_input_manifest_sha256=scientific_input_manifest_sha256,
        seed_registry_sha256=seed_registry_sha256,
        checkpoint_input_manifest_sha256=checkpoint_input_manifest_sha256,
        scheduler_job_id_sha256=_optional_text_hash(scheduler_job_id),
        selected_device_ordinal=selected_device_ordinal,
        required_post_loaded_library_categories=required_categories,
        process_nonce=secrets.token_hex(32),
        context_pid=os.getpid(),
        created_monotonic_ns=time.monotonic_ns(),
        evidence_mode=evidence_mode,
    )


def collect_receipt(
    context: EvidenceContext,
    *,
    phase: str,
    checkpoint_output_manifest_sha256: str | None = None,
) -> dict[str, Any]:
    if type(context) is not EvidenceContext:
        raise TypeError("context must be an EvidenceContext")
    if os.getpid() != context.context_pid:
        raise ComputeAuditError("evidence context PID differs from collector PID")
    if phase not in {"ENV_PRE", "ENV_POST"}:
        raise ComputeAuditError("environment receipt phase must be ENV_PRE or ENV_POST")
    if phase == "ENV_PRE" and checkpoint_output_manifest_sha256 is not None:
        raise ComputeAuditError("ENV_PRE cannot declare an output checkpoint")
    if phase == "ENV_POST":
        if checkpoint_output_manifest_sha256 is None:
            raise ComputeAuditError("ENV_POST requires checkpoint output manifest SHA-256")
        require_sha256(
            checkpoint_output_manifest_sha256,
            name="checkpoint output manifest SHA-256",
        )
    contract, raw = load_authoritative_contract(context.contract_path)
    if sha256_bytes(raw) != context.contract_sha256:
        raise ComputeAuditError("evidence context contract changed")
    axes, modules, _, _, allocation = _collect_factor_axes(
        repo=context.repo,
        seed_registry_sha256=context.seed_registry_sha256,
        profile=context.profile,
        scheduler_job_id_sha256=context.scheduler_job_id_sha256,
        selected_device_ordinal=context.selected_device_ordinal,
    )
    physical = _physical_instance(context.repo, contract)
    process = _process_identity()
    equivalence_material = {
        name: axes[name]["identity_sha256"] for name in RUNTIME_EQUIVALENCE_AXES
    }
    phase_state = _phase_state(
        modules=modules,
        checkpoint_input_manifest_sha256=context.checkpoint_input_manifest_sha256,
        checkpoint_output_manifest_sha256=checkpoint_output_manifest_sha256,
    )
    receipt = {
        "allocation_identity": allocation,
        "allocation_identity_sha256": sha256_value(allocation),
        "collection_time_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "contract_sha256": context.contract_sha256,
        "evidence_mode": context.evidence_mode,
        "factor_axes": axes,
        "formal_admission": False,
        "formal_admission_blockers": list(HARD_BLOCKERS),
        "monotonic_ns": time.monotonic_ns(),
        "phase": phase,
        "phase_state": phase_state,
        "physical_instance_identity": physical,
        "physical_instance_identity_sha256": physical["physical_instance_identity_sha256"],
        "process_identity": process,
        "process_identity_sha256": sha256_value(process),
        "process_nonce": context.process_nonce,
        "profile": context.profile,
        "receipt_schema_version": RECEIPT_SCHEMA,
        "receipt_self_hash_semantics": SELF_HASH_SEMANTICS,
        "run_id": context.run_id,
        "scientific_input_manifest_sha256": context.scientific_input_manifest_sha256,
        "runtime_equivalence_identity_material": equivalence_material,
        "runtime_equivalence_identity_sha256": sha256_value(equivalence_material),
        "workload_id": context.workload_id,
        "workload_spec_sha256": context.workload_spec_sha256,
    }
    receipt["receipt_sha256"] = sha256_value(receipt)
    return receipt


def _read_minimal_receipt(raw: bytes, *, expected_phase: str) -> dict[str, Any]:
    receipt = load_json_bytes(raw, name=f"{expected_phase} receipt", require_canonical=True)
    if receipt.get("receipt_schema_version") != RECEIPT_SCHEMA:
        raise ComputeAuditError("workload binding received a non-v0.3 receipt")
    if receipt.get("phase") != expected_phase:
        raise ComputeAuditError(f"workload binding requires {expected_phase}")
    claimed = receipt.get("receipt_sha256")
    if type(claimed) is not str:
        raise ComputeAuditError("receipt self-hash is missing")
    material = dict(receipt)
    material.pop("receipt_sha256")
    if sha256_value(material) != claimed:
        raise ComputeAuditError("receipt self-hash mismatch")
    return receipt


def build_workload_receipt(
    context: EvidenceContext,
    *,
    pre_raw: bytes,
    post_raw: bytes,
    workload_start_monotonic_ns: int,
    workload_end_monotonic_ns: int,
    workload_command_manifest_sha256: str,
    scientific_input_manifest_sha256: str,
    result_manifest_sha256: str,
    exit_code: int,
) -> dict[str, Any]:
    """Bind raw PRE/POST bytes to a caller-observed workload record.

    This preserves complete triplet replay but is not an execution
    attestation.  A trusted launcher must replace the observation semantics in
    a later contract before formal admission can become possible.
    """

    if os.getpid() != context.context_pid:
        raise ComputeAuditError("evidence context PID differs from workload collector PID")
    for name, value in (
        ("workload command manifest SHA-256", workload_command_manifest_sha256),
        ("scientific input manifest SHA-256", scientific_input_manifest_sha256),
        ("result manifest SHA-256", result_manifest_sha256),
    ):
        require_sha256(value, name=name)
    if scientific_input_manifest_sha256 != context.scientific_input_manifest_sha256:
        raise ComputeAuditError(
            "scientific input manifest differs from evidence-context preregistration"
        )
    if type(exit_code) is not int:
        raise ComputeAuditError("workload exit code must be an integer")
    if type(workload_start_monotonic_ns) is not int or type(workload_end_monotonic_ns) is not int:
        raise ComputeAuditError("workload monotonic bounds must be integers")
    pre = _read_minimal_receipt(pre_raw, expected_phase="ENV_PRE")
    post = _read_minimal_receipt(post_raw, expected_phase="ENV_POST")
    for name, expected in (
        ("run_id", context.run_id),
        ("workload_id", context.workload_id),
        ("workload_spec_sha256", context.workload_spec_sha256),
        (
            "scientific_input_manifest_sha256",
            context.scientific_input_manifest_sha256,
        ),
        ("process_nonce", context.process_nonce),
    ):
        if pre.get(name) != expected or post.get(name) != expected:
            raise ComputeAuditError(f"workload receipt {name} binding changed")
    if not (
        pre["monotonic_ns"]
        < workload_start_monotonic_ns
        <= workload_end_monotonic_ns
        < post["monotonic_ns"]
    ):
        raise ComputeAuditError("workload bounds are outside strict PRE/POST order")
    workload = {
        "checkpoint_input_manifest_sha256": pre["phase_state"]["checkpoint_identity"][
            "checkpoint_input_manifest_sha256"
        ],
        "checkpoint_output_manifest_sha256": post["phase_state"]["checkpoint_identity"][
            "checkpoint_output_manifest_sha256"
        ],
        "contract_sha256": context.contract_sha256,
        "exit_code": exit_code,
        "formal_admission": False,
        "formal_admission_blockers": list(HARD_BLOCKERS),
        "observation_semantics": "CALLER_OBSERVED_NOT_TRUSTED_LAUNCHER_ATTESTED",
        "post_receipt_sha256": sha256_bytes(post_raw),
        "pre_receipt_sha256": sha256_bytes(pre_raw),
        "process_identity_sha256": pre["process_identity_sha256"],
        "process_nonce": context.process_nonce,
        "result_manifest_sha256": result_manifest_sha256,
        "required_post_loaded_library_categories": list(
            context.required_post_loaded_library_categories
        ),
        "rng_post_sha256": post["phase_state"]["rng_state_sha256"],
        "rng_pre_sha256": pre["phase_state"]["rng_state_sha256"],
        "run_id": context.run_id,
        "scientific_input_manifest_sha256": scientific_input_manifest_sha256,
        "workload_command_manifest_sha256": workload_command_manifest_sha256,
        "workload_end_monotonic_ns": workload_end_monotonic_ns,
        "workload_id": context.workload_id,
        "workload_schema_version": WORKLOAD_SCHEMA,
        "workload_spec_sha256": context.workload_spec_sha256,
        "workload_start_monotonic_ns": workload_start_monotonic_ns,
    }
    workload["workload_receipt_sha256"] = sha256_value(workload)
    return workload


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--phase", required=True, choices=("ENV_PRE", "ENV_POST"))
    parser.add_argument("--profile", required=True, choices=("STRICT_CPU_REF", "STRICT_GPU_REF"))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--workload-id", required=True)
    parser.add_argument("--workload-spec-sha256", required=True)
    parser.add_argument("--scientific-input-manifest-sha256", required=True)
    parser.add_argument("--seed-registry-sha256", required=True)
    parser.add_argument("--checkpoint-input-manifest-sha256", required=True)
    parser.add_argument("--checkpoint-output-manifest-sha256")
    parser.add_argument("--scheduler-job-id")
    parser.add_argument("--selected-device-ordinal", type=int)
    parser.add_argument("--required-post-loaded-library-category", action="append", default=None)
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        context = begin_evidence(
            repo=args.repo,
            contract_path=args.contract,
            profile=args.profile,
            run_id=args.run_id,
            workload_id=args.workload_id,
            workload_spec_sha256=args.workload_spec_sha256,
            scientific_input_manifest_sha256=args.scientific_input_manifest_sha256,
            seed_registry_sha256=args.seed_registry_sha256,
            checkpoint_input_manifest_sha256=args.checkpoint_input_manifest_sha256,
            scheduler_job_id=args.scheduler_job_id,
            selected_device_ordinal=args.selected_device_ordinal,
            required_post_loaded_library_categories=(
                sorted(args.required_post_loaded_library_category)
                if args.required_post_loaded_library_category is not None
                else None
            ),
            evidence_mode=CLI_EVIDENCE_MODE,
        )
        receipt = collect_receipt(
            context,
            phase=args.phase,
            checkpoint_output_manifest_sha256=args.checkpoint_output_manifest_sha256,
        )
        write_exclusive(args.output, canonical_json_bytes(receipt))
    except (ComputeAuditError, OSError) as exc:
        print(f"compute-environment v0.3 collection failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
