"""Pure validation for a superseded CPython/PyTorch CUDA runtime design.

This module performs no network access, subprocess launch, package installation,
environment mutation, or GPU call.  It validates frozen bytes and can compare two
already-collected, redacted host observations without echoing their values.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

EXPECTED_LOCK_SHA256 = "b4ebbca055c2413d670b040010617dd5c4cc6853a8ade8ed49ff9955cd822ac2"
EXPECTED_HISTORICAL_PYPROJECT_SHA256 = (
    "9834bc63c8cb77c26791132baeead7efafd66341138dbe0adb43821d45f8a793"
)
# Kept as a compatibility name for the immutable project binding inside the v0.1 lock.
EXPECTED_PYPROJECT_SHA256 = EXPECTED_HISTORICAL_PYPROJECT_SHA256
EXPECTED_PRIOR_CURRENT_PYPROJECT_SHA256 = (
    "dda199ab5e5a6e9276b8543fe066fa87ddfb34eb04f0c3a12e12739034cd31ac"
)
EXPECTED_PRIOR_CURRENT_PYPROJECT_BYTE_COUNT = 903
EXPECTED_CURRENT_PYPROJECT_SHA256 = (
    "78fe161af28bcbe9c7ed1cdcd4f92942e0854ef6f39ba09166585d29da87448a"
)
EXPECTED_CURRENT_PYPROJECT_BYTE_COUNT = 953
EXPECTED_PRIOR_SUPERSESSION_SHA256 = (
    "890638ec5a07b484522d50ba38ee35899b5d15da6dce1636b7cd32ded5b26132"
)
EXPECTED_PRIOR_SUPERSESSION_BYTE_COUNT = 2285
EXPECTED_SUPERSESSION_SHA256 = "c46ab5c2658ebb34ef51065ba99eaf1c632a7c606a74c77021b23f6711a3960e"
EXPECTED_SUPERSESSION_BYTE_COUNT = 3351
LOCK_RELATIVE_PATH = Path("configs/environments/pinn_gpu_runtime_lock_v0.1.json")
HISTORICAL_PYPROJECT_RELATIVE_PATH = Path(
    "configs/environments/history/pinn_gpu_runtime_v0.1/pyproject.bound.toml"
)
SUPERSESSION_RELATIVE_PATH = Path(
    "configs/environments/pinn_gpu_runtime_lock_v0.1_supersession_v0.1.json"
)
CURRENT_PYPROJECT_RELATIVE_PATH = Path("pyproject.toml")
SUCCESSOR_RELATIVE_PATH = Path("configs/environments/common_linux_portable_runtime_lock_v0.2.json")
EXPECTED_SUCCESSOR_BYTE_COUNT = 46993
EXPECTED_SUCCESSOR_SHA256 = "164f6ccbe231ae82a56ee37a3ae0ac1d19536b5d94ea462913aa4b6cb59f5786"
EXPECTED_SUCCESSOR_SCHEMA_VERSION = "COMMON_LINUX_PORTABLE_RUNTIME_LOCK-v0.2.1"
EXPECTED_SUCCESSOR_LOCK_ID = (
    "urban-road-traffic-common-linux-cp311-manylinux217-torch260-cu118-sumo125-v0.2.1"
)
EXPECTED_SUCCESSOR_DISTRIBUTION_COUNT = 39
EXPECTED_SUCCESSOR_ARTIFACT_COUNT = 42

SUPERSESSION_REASON_CODES = [
    "CURRENT_BASE_DEPENDENCY_RUAMEL_YAML_ABSENT_FROM_HISTORICAL_CLOSURE",
    "CPYTHON311_REQUIRED_RUAMEL_YAML_CLIB_ABSENT_FROM_HISTORICAL_CLOSURE",
    "CURRENT_BASE_DEPENDENCY_CRYPTOGRAPHY_ABSENT_FROM_HISTORICAL_CLOSURE",
    "CPYTHON311_REQUIRED_CFFI_ABSENT_FROM_HISTORICAL_CLOSURE",
    "CFFI_REQUIRED_PYCPARSER_ABSENT_FROM_HISTORICAL_CLOSURE",
    "CURRENT_PYPROJECT_RAW_SHA_DIFFERS_FROM_HISTORICAL_BINDING",
]

SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
COMMIT_RE = re.compile(r"[0-9a-f]{40}\Z")
UINT32_DECIMAL_RE = re.compile(r"(?:0|[1-9][0-9]{0,9})\Z")
GPU_TOKEN_RE = re.compile(r"(?:[0-9]+|GPU-[A-Za-z0-9-]+|MIG-[A-Za-z0-9-]+)\Z")
COMPUTE_CAPABILITY_RE = re.compile(r"([1-9][0-9]*)\.([0-9]+)\Z")
PCI_DEVICE_ID_RE = re.compile(r"[0-9a-f]{4}:[0-9a-f]{4}\Z")
COMPILED_ARCH_RE = re.compile(r"sm_[1-9][0-9]+\Z")
KERNEL_RELEASE_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+[-+._A-Za-z0-9]*\Z")

EXPECTED_VERSIONS = {
    "annotated-types": "0.8.0",
    "filelock": "3.32.3",
    "fsspec": "2026.7.0",
    "jinja2": "3.1.6",
    "markupsafe": "3.0.3",
    "mpmath": "1.3.0",
    "networkx": "3.6.1",
    "numpy": "2.4.6",
    "nvidia-cublas-cu11": "11.11.3.6",
    "nvidia-cuda-cupti-cu11": "11.8.87",
    "nvidia-cuda-nvrtc-cu11": "11.8.89",
    "nvidia-cuda-runtime-cu11": "11.8.89",
    "nvidia-cudnn-cu11": "9.1.0.70",
    "nvidia-cufft-cu11": "10.9.0.58",
    "nvidia-curand-cu11": "10.3.0.86",
    "nvidia-cusolver-cu11": "11.4.1.48",
    "nvidia-cusparse-cu11": "11.7.5.86",
    "nvidia-nccl-cu11": "2.21.5",
    "nvidia-nvtx-cu11": "11.8.86",
    "pandas": "2.3.3",
    "pyarrow": "23.0.1",
    "pydantic": "2.13.5",
    "pydantic-core": "2.46.5",
    "python-dateutil": "2.9.0.post0",
    "pytz": "2026.3.post1",
    "pyyaml": "6.0.3",
    "scipy": "1.17.1",
    "six": "1.17.0",
    "sympy": "1.13.1",
    "torch": "2.6.0+cu118",
    "triton": "3.2.0",
    "typing-extensions": "4.16.0",
    "typing-inspection": "0.4.4",
    "tzdata": "2026.3",
}

EXPECTED_STATIC_ENVIRONMENT = {
    "BLIS_NUM_THREADS": "1",
    "CUBLAS_WORKSPACE_CONFIG": ":4096:8",
    "CUDA_DEVICE_ORDER": "PCI_BUS_ID",
    "MKL_DYNAMIC": "FALSE",
    "MKL_NUM_THREADS": "1",
    "NVIDIA_TF32_OVERRIDE": "0",
    "NUMEXPR_NUM_THREADS": "1",
    "OMP_DYNAMIC": "FALSE",
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONNOUSERSITE": "1",
    "PYTHONSAFEPATH": "1",
    "TORCH_ALLOW_TF32_CUBLAS_OVERRIDE": "0",
    "VECLIB_MAXIMUM_THREADS": "1",
}

EXPECTED_BLOCKERS = [
    "INTERPRETER_ARTIFACT_AND_RUNTIME_HASHES_UNOBSERVED",
    "PROVISIONING_TOOL_BINARY_AND_VERSION_UNBOUND",
    "GPU1_WHEELHOUSE_AND_INSTALLED_CLOSURE_UNOBSERVED",
    "GPU2_WHEELHOUSE_AND_INSTALLED_CLOSURE_UNOBSERVED",
    "DRIVER_VERSION_AND_LIBRARY_UNOBSERVED",
    "GPU_HARDWARE_EQUIVALENCE_UNOBSERVED",
    "SAME_PROCESS_SELECTED_GPU_BINDING_UNOBSERVED",
    "THREADPOOL_AND_LOADED_LIBRARY_READBACK_UNOBSERVED",
    "IMPLEMENTATION_SOURCE_COMMIT_AND_TREE_UNBOUND",
    "PINN_CANARY_SPEC_UNBOUND",
    "SAME_HOST_REPEAT_CANARIES_NOT_RUN",
    "CROSS_HOST_SAME_SEED_CANARY_NOT_RUN",
    "TRUSTED_COLLECTOR_RAW_MANIFEST_REPLAY_NOT_IMPLEMENTED",
    "REMOTE_PROVISIONING_NOT_PERFORMED",
]

EXPECTED_RUNTIME_RECEIPTS = [
    "python_executable_and_elf_dependency_hashes",
    "provisioning_tool_binary_and_version_receipt",
    "operating_system_glibc_dynamic_loader_readback",
    "wheelhouse_filename_size_sha256_manifest",
    "installed_distribution_name_version_record_hash_manifest",
    "import_origin_and_extension_module_hash_manifest",
    "post_cuda_canary_loaded_shared_object_hash_manifest",
    "driver_version_and_driver_library_hash",
    "same_process_selected_gpu_binding",
    "thread_environment_and_actual_threadpool_readback",
    "native_threadpool_blas_affinity_numa_receipt",
    "cpu_numeric_execution_class_and_runtime_dispatch_receipt",
    "sys_path_working_directory_and_library_path_receipt",
    "pytorch_numeric_policy_readback",
    "clean_source_commit_and_tree_manifest",
    "same_host_repeat_canary",
    "cross_host_same_seed_canary",
]


class PinnGpuLockError(ValueError):
    """The draft lock or a diagnostic observation is invalid."""


class PinnGpuLockSupersededError(PinnGpuLockError):
    """The historical lock is valid but is not applicable to the current project."""

    def __init__(self) -> None:
        super().__init__("historical PINN GPU lock is superseded for the current project")
        self.reason_codes = tuple(SUPERSESSION_REASON_CODES)


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PinnGpuLockError(message)


def _require_exact_keys(value: Any, keys: set[str], label: str) -> Mapping[str, Any]:
    _require(isinstance(value, dict), f"{label} must be an object")
    actual = set(value)
    _require(actual == keys, f"{label} keys differ from the frozen schema")
    return value


def _reject_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PinnGpuLockError("duplicate JSON object key")
        result[key] = value
    return result


def _parse_strict_json(raw: bytes) -> Mapping[str, Any]:
    _require(raw.startswith(b"{") and raw.endswith(b"}\n"), "lock framing is not frozen")
    _require(not raw.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM is forbidden")
    _require(b"\r" not in raw and b"\t" not in raw, "CR and tab bytes are forbidden")
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(text, object_pairs_hook=_reject_duplicate_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PinnGpuLockError("lock is not strict UTF-8 JSON") from error
    _require(isinstance(value, dict), "lock root must be an object")
    return value


def _canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def validate_supersession_bytes(raw: bytes) -> Mapping[str, Any]:
    """Validate the canonical record that removes v0.1 from current-project use."""

    _require(len(raw) == EXPECTED_SUPERSESSION_BYTE_COUNT, "supersession byte count differs")
    _require(
        sha256_bytes(raw) == EXPECTED_SUPERSESSION_SHA256,
        "supersession raw-byte SHA-256 differs",
    )
    record = _parse_strict_json(raw)
    _require(raw == _canonical_json_bytes(record) + b"\n", "supersession JSON is not canonical")
    record = _require_exact_keys(
        record,
        {
            "current_project_transition",
            "derived_historical_locks",
            "historical_lock",
            "historical_project_binding",
            "prior_current_project_transition",
            "prior_supersession_record",
            "reason_codes",
            "record_id",
            "schema_version",
            "status",
            "successor_candidate",
            "supersession_effect",
        },
        "supersession record",
    )
    _require(
        record["schema_version"] == "PINN_GPU_RUNTIME_LOCK_SUPERSESSION-v0.1",
        "supersession schema differs",
    )
    _require(record["status"] == "ACTIVE_SUPERSESSION_RECORD", "supersession is inactive")
    _require(
        record["record_id"] == "pinn-gpu-runtime-v0.1-supersession-r2-2026-08-29",
        "supersession record id differs",
    )
    _require(record["reason_codes"] == SUPERSESSION_REASON_CODES, "reason codes differ")

    prior_record = _require_exact_keys(
        record["prior_supersession_record"],
        {
            "byte_count",
            "raw_sha256",
            "record_id",
            "schema_version",
            "source_git_blob",
            "source_git_commit",
        },
        "prior_supersession_record",
    )
    _require(
        prior_record
        == {
            "byte_count": EXPECTED_PRIOR_SUPERSESSION_BYTE_COUNT,
            "raw_sha256": EXPECTED_PRIOR_SUPERSESSION_SHA256,
            "record_id": "pinn-gpu-runtime-v0.1-supersession-2026-08-29",
            "schema_version": "PINN_GPU_RUNTIME_LOCK_SUPERSESSION-v0.1",
            "source_git_blob": "ea4a7ce281dade49bf3e5485ecbe566052d4b358",
            "source_git_commit": "aeb28bf50ef9442f23ef61bc23b295fc2d3cc88b",
        },
        "prior supersession record binding differs",
    )

    historical = _require_exact_keys(
        record["historical_lock"],
        {
            "byte_count",
            "lock_id",
            "raw_sha256",
            "relative_path",
            "schema_version",
            "status",
        },
        "historical_lock",
    )
    _require(historical["byte_count"] == 18639, "historical lock byte count differs")
    _require(historical["raw_sha256"] == EXPECTED_LOCK_SHA256, "historical lock hash differs")
    _require(
        historical["relative_path"] == LOCK_RELATIVE_PATH.as_posix(),
        "historical lock path differs",
    )
    _require(historical["lock_id"] == "pinn-gpu-cp311-torch260-cu118-v0.1", "lock id differs")
    _require(historical["schema_version"] == "PINN_GPU_RUNTIME_LOCK-v0.1", "schema differs")
    _require(historical["status"] == "DRAFT_NOT_PROVISIONED", "lock status differs")

    binding = _require_exact_keys(
        record["historical_project_binding"],
        {
            "byte_count",
            "raw_sha256",
            "snapshot_relative_path",
            "source_git_blob",
            "source_git_commit",
        },
        "historical_project_binding",
    )
    _require(binding["byte_count"] == 903, "historical pyproject byte count differs")
    _require(
        binding["raw_sha256"] == EXPECTED_HISTORICAL_PYPROJECT_SHA256,
        "historical pyproject hash differs",
    )
    _require(
        binding["snapshot_relative_path"] == HISTORICAL_PYPROJECT_RELATIVE_PATH.as_posix(),
        "historical pyproject path differs",
    )
    _require(
        binding["source_git_commit"] == "904ef92ed5a6f5d8f669bbc1c3a1fbc8c13cdc85",
        "historical source commit differs",
    )
    _require(
        binding["source_git_blob"] == "59033c0c9762aec3bcc3f2e62e11a8043a4378da",
        "historical source blob differs",
    )

    transition = _require_exact_keys(
        record["current_project_transition"],
        {
            "change_type",
            "changed_dependency",
            "current_pyproject_raw_sha256",
            "current_pyproject_relative_path",
            "current_pyproject_size_bytes",
            "prior_current_pyproject_raw_sha256",
            "prior_current_pyproject_size_bytes",
        },
        "current_project_transition",
    )
    _require(
        transition["current_pyproject_raw_sha256"] == EXPECTED_CURRENT_PYPROJECT_SHA256,
        "current pyproject transition hash differs",
    )
    _require(
        transition["current_pyproject_size_bytes"] == EXPECTED_CURRENT_PYPROJECT_BYTE_COUNT,
        "current pyproject size differs",
    )
    _require(
        transition["current_pyproject_relative_path"] == CURRENT_PYPROJECT_RELATIVE_PATH.as_posix(),
        "current pyproject path differs",
    )
    _require(
        transition["changed_dependency"] == "cryptography>=46.0,<47",
        "changed dependency differs",
    )
    _require(
        transition["change_type"]
        == "ADDED_CRYPTOGRAPHY_BASE_RUNTIME_DEPENDENCY_AND_UPDATED_PROJECT_DESCRIPTION",
        "current change type differs",
    )
    _require(
        transition["prior_current_pyproject_raw_sha256"]
        == EXPECTED_PRIOR_CURRENT_PYPROJECT_SHA256,
        "prior-current pyproject transition hash differs",
    )
    _require(
        transition["prior_current_pyproject_size_bytes"]
        == EXPECTED_PRIOR_CURRENT_PYPROJECT_BYTE_COUNT,
        "prior-current pyproject size differs",
    )

    prior_transition = _require_exact_keys(
        record["prior_current_project_transition"],
        {
            "change_type",
            "changed_dependency",
            "current_pyproject_raw_sha256",
            "current_pyproject_relative_path",
            "current_pyproject_size_bytes",
        },
        "prior_current_project_transition",
    )
    _require(
        prior_transition
        == {
            "change_type": "MOVED_RUAMEL_YAML_FROM_DEV_EXTRA_TO_BASE_RUNTIME_DEPENDENCIES",
            "changed_dependency": "ruamel.yaml>=0.18.16,<0.19",
            "current_pyproject_raw_sha256": EXPECTED_PRIOR_CURRENT_PYPROJECT_SHA256,
            "current_pyproject_relative_path": CURRENT_PYPROJECT_RELATIVE_PATH.as_posix(),
            "current_pyproject_size_bytes": EXPECTED_PRIOR_CURRENT_PYPROJECT_BYTE_COUNT,
        },
        "prior-current transition differs",
    )

    derived = record["derived_historical_locks"]
    _require(isinstance(derived, list) and len(derived) == 1, "derived lock list differs")
    _require(
        derived[0]
        == {
            "byte_count": 16473,
            "raw_sha256": "1a408d476438e447f71ee37e1ad652152f339486ef22e1b60e174fa2a5202eb6",
            "relative_path": (
                "configs/environments/common_linux_scientific_runtime_lock_v0.1.json"
            ),
        },
        "derived historical lock differs",
    )

    successor = _require_exact_keys(
        record["successor_candidate"],
        {
            "artifact_count",
            "byte_count",
            "distribution_count",
            "formal_eligible",
            "lock_id",
            "raw_sha256",
            "relative_path",
            "research_execution_authorized",
            "schema_version",
            "status",
        },
        "successor_candidate",
    )
    _require(
        successor["raw_sha256"] == EXPECTED_SUCCESSOR_SHA256,
        "successor candidate hash differs",
    )
    _require(
        successor["byte_count"] == EXPECTED_SUCCESSOR_BYTE_COUNT,
        "successor byte count differs",
    )
    _require(
        successor["distribution_count"] == EXPECTED_SUCCESSOR_DISTRIBUTION_COUNT,
        "successor distribution count differs",
    )
    _require(
        successor["artifact_count"] == EXPECTED_SUCCESSOR_ARTIFACT_COUNT,
        "successor artifact count differs",
    )
    _require(
        successor["relative_path"] == SUCCESSOR_RELATIVE_PATH.as_posix(),
        "successor path differs",
    )
    _require(
        successor["status"] == "DRAFT_BYTES_FROZEN_NOT_STAGED",
        "successor status differs",
    )
    _require(
        successor["schema_version"] == EXPECTED_SUCCESSOR_SCHEMA_VERSION,
        "successor schema version differs",
    )
    _require(successor["lock_id"] == EXPECTED_SUCCESSOR_LOCK_ID, "successor lock id differs")
    _require(successor["formal_eligible"] is False, "successor cannot be formal")
    _require(
        successor["research_execution_authorized"] is False,
        "successor cannot authorize research",
    )

    effect = _require_exact_keys(
        record["supersession_effect"],
        {
            "current_project_applicable",
            "historical_bytes_remain_verifiable",
            "in_place_upgrade_allowed",
            "successor_candidate_formally_admitted",
        },
        "supersession_effect",
    )
    _require(effect["current_project_applicable"] is False, "current use must be rejected")
    _require(effect["historical_bytes_remain_verifiable"] is True, "history was disabled")
    _require(effect["in_place_upgrade_allowed"] is False, "in-place upgrade was enabled")
    _require(
        effect["successor_candidate_formally_admitted"] is False,
        "draft successor was admitted",
    )
    return record


def _require_sha256(value: Any, label: str) -> str:
    _require(isinstance(value, str) and SHA256_RE.fullmatch(value) is not None, label)
    _require(value != "0" * 64, f"{label}; all-zero placeholder forbidden")
    return value


def _validate_wheel_closure(section: Any) -> None:
    wheel_closure = _require_exact_keys(
        section,
        {
            "record_count",
            "locked_wheel_identity_set_sha256",
            "locked_distribution_name_version_set_sha256",
            "all_artifacts_sha256_pinned",
            "sdists_allowed",
            "dependency_resolution_complete_for_target",
            "dependency_resolution_host_verified",
            "installation_requires_hashes",
            "offline_wheelhouse_required_for_formal_provisioning",
            "wheelhouse_manifest_sha256_gpu1",
            "wheelhouse_manifest_sha256_gpu2",
            "installed_distribution_set_sha256_gpu1",
            "installed_distribution_set_sha256_gpu2",
            "wheel_records",
        },
        "wheel_closure",
    )
    records = wheel_closure["wheel_records"]
    _require(isinstance(records, list), "wheel_records must be an array")
    _require(wheel_closure["record_count"] == 34 == len(records), "wheel count differs")
    _require(wheel_closure["all_artifacts_sha256_pinned"] is True, "hash pinning disabled")
    _require(wheel_closure["sdists_allowed"] is False, "sdists must be forbidden")
    _require(
        wheel_closure["dependency_resolution_complete_for_target"] is True,
        "candidate dependency resolution is not complete",
    )
    _require(
        wheel_closure["dependency_resolution_host_verified"] is False,
        "draft must not claim host verification",
    )
    _require(wheel_closure["installation_requires_hashes"] is True, "hash install required")
    _require(
        wheel_closure["offline_wheelhouse_required_for_formal_provisioning"] is True,
        "offline wheelhouse required",
    )
    for field in (
        "wheelhouse_manifest_sha256_gpu1",
        "wheelhouse_manifest_sha256_gpu2",
        "installed_distribution_set_sha256_gpu1",
        "installed_distribution_set_sha256_gpu2",
    ):
        _require(wheel_closure[field] is None, f"draft field {field} must remain unobserved")

    names: list[str] = []
    versions: dict[str, str] = {}
    wheel_projection: list[dict[str, str]] = []
    distribution_projection: list[dict[str, str]] = []
    for index, record_value in enumerate(records):
        record = _require_exact_keys(
            record_value,
            {"name", "version", "filename", "sha256", "source_registry"},
            f"wheel_records[{index}]",
        )
        name = record["name"]
        version = record["version"]
        filename = record["filename"]
        _require(isinstance(name, str) and name in EXPECTED_VERSIONS, "unexpected package")
        _require(version == EXPECTED_VERSIONS[name], f"unexpected version for {name}")
        _require(isinstance(filename, str) and filename.endswith(".whl"), "wheel required")
        _require("/" not in filename and "\\" not in filename, "wheel filename must be basename")
        _require_sha256(record["sha256"], "wheel SHA-256 is invalid")
        _require(record["source_registry"] in {"PYPI", "PYTORCH_CU118"}, "bad registry")
        names.append(name)
        versions[name] = version
        wheel_projection.append(
            {
                "name": name,
                "version": version,
                "filename": filename,
                "sha256": record["sha256"],
            }
        )
        distribution_projection.append({"name": name, "version": version})

    _require(names == sorted(names), "wheel records must be sorted by normalized name")
    _require(len(names) == len(set(names)), "duplicate wheel package")
    _require(versions == EXPECTED_VERSIONS, "wheel closure is incomplete")
    wheel_digest = sha256_bytes(_canonical_json_bytes(wheel_projection))
    distribution_digest = sha256_bytes(_canonical_json_bytes(distribution_projection))
    _require(
        wheel_digest == wheel_closure["locked_wheel_identity_set_sha256"],
        "wheel identity-set digest differs",
    )
    _require(
        distribution_digest == wheel_closure["locked_distribution_name_version_set_sha256"],
        "distribution name/version digest differs",
    )

    torch = records[names.index("torch")]
    _require(torch["source_registry"] == "PYTORCH_CU118", "torch registry differs")
    _require(
        torch["filename"] == "torch-2.6.0+cu118-cp311-cp311-linux_x86_64.whl",
        "torch wheel filename differs",
    )
    _require(
        torch["sha256"] == "3e73419aab6dbcd888a3cc6a00d1f52f5950d918d7289ea6aeae751346613edc",
        "torch wheel digest differs",
    )


def validate_lock_object(lock: Mapping[str, Any]) -> None:
    """Validate all security- and scientific-relevant draft semantics."""

    _require_exact_keys(
        lock,
        {
            "schema_version",
            "lock_id",
            "status",
            "formal_eligible",
            "research_execution_authorized",
            "scope",
            "candidate_resolution",
            "target_platform",
            "project_binding",
            "wheel_closure",
            "driver_and_gpu_policy",
            "process_environment_policy",
            "pytorch_numeric_policy",
            "runtime_closure_receipts_required",
            "canary_policy",
            "admission",
        },
        "lock",
    )
    _require(lock["schema_version"] == "PINN_GPU_RUNTIME_LOCK-v0.1", "schema differs")
    _require(lock["lock_id"] == "pinn-gpu-cp311-torch260-cu118-v0.1", "lock ID differs")
    _require(lock["status"] == "DRAFT_NOT_PROVISIONED", "draft status differs")
    _require(lock["formal_eligible"] is False, "draft cannot be formally eligible")
    _require(
        lock["research_execution_authorized"] is False,
        "draft cannot authorize research execution",
    )

    scope = _require_exact_keys(
        lock["scope"],
        {
            "domain",
            "host_roles",
            "intended_use",
            "submission_material",
            "remote_provisioning_performed_for_this_lock",
        },
        "scope",
    )
    _require(scope["domain"] == "urban_road_traffic_network_pinn", "domain differs")
    _require(scope["host_roles"] == ["GPU1", "GPU2"], "host roles differ")
    _require(
        scope["intended_use"] == "candidate_environment_design_and_read_only_validation_only",
        "intended use differs",
    )
    _require(scope["submission_material"] is False, "draft cannot be submission material")
    _require(scope["remote_provisioning_performed_for_this_lock"] is False, "bad claim")

    resolution = _require_exact_keys(
        lock["candidate_resolution"],
        {
            "generated_at_utc",
            "resolver",
            "resolver_execution_platform",
            "target_platform",
            "target_python",
            "torch_backend",
            "torch_constraint",
            "project_extra",
            "resolution_class",
        },
        "candidate_resolution",
    )
    _require(resolution["generated_at_utc"] == "2026-08-28T17:12:06Z", "time differs")
    _require(resolution["resolver"] == "uv 0.11.7", "resolver differs")
    _require(
        resolution["resolver_execution_platform"] == "x86_64-pc-windows-msvc",
        "resolver platform differs",
    )
    _require(resolution["target_platform"] == "x86_64-manylinux_2_28", "target differs")
    _require(resolution["target_python"] == "3.11", "target Python differs")
    _require(resolution["torch_backend"] == "cu118", "torch backend differs")
    _require(resolution["torch_constraint"] == "torch==2.6.0+cu118", "constraint differs")
    _require(resolution["project_extra"] == "pinn", "project extra differs")
    _require(
        resolution["resolution_class"]
        == "LOCAL_CANDIDATE_RESOLUTION_NOT_HOST_INSTALLATION_EVIDENCE",
        "candidate resolution overclaims evidence",
    )

    platform = _require_exact_keys(
        lock["target_platform"],
        {
            "operating_system",
            "machine_architecture",
            "minimum_glibc",
            "python_implementation",
            "python_semver_exact",
            "python_abi",
            "interpreter_distribution_artifact_sha256",
            "interpreter_executable_sha256",
            "interpreter_elf_dependency_set_sha256",
            "interpreter_sysconfig_sha256",
            "interpreter_observation_status",
            "same_interpreter_bytes_required_across_hosts",
        },
        "target_platform",
    )
    _require(platform["operating_system"] == "Linux", "OS differs")
    _require(platform["machine_architecture"] == "x86_64", "architecture differs")
    _require(platform["minimum_glibc"] == "2.28", "glibc floor differs")
    _require(platform["python_implementation"] == "CPython", "Python differs")
    _require(platform["python_semver_exact"] == "3.11.15", "Python version differs")
    _require(platform["python_abi"] == "cp311", "Python ABI differs")
    for field in (
        "interpreter_distribution_artifact_sha256",
        "interpreter_executable_sha256",
        "interpreter_elf_dependency_set_sha256",
        "interpreter_sysconfig_sha256",
    ):
        _require(platform[field] is None, f"draft field {field} must remain unobserved")
    _require(
        platform["interpreter_observation_status"] == "UNOBSERVED_ON_GPU1_AND_GPU2",
        "interpreter status differs",
    )
    _require(platform["same_interpreter_bytes_required_across_hosts"] is True, "bad policy")

    project = lock["project_binding"]
    _require_exact_keys(
        project,
        {
            "pyproject_relative_path",
            "pyproject_sha256",
            "project_distribution_mode",
            "source_import_root_relative_path",
            "source_import_root_tree_sha256",
            "source_import_origin_set_sha256",
            "implementation_source_commit",
            "implementation_source_tree_sha256",
            "clean_worktree_required",
            "exact_preregistered_commit_required",
            "source_observation_status",
        },
        "project_binding",
    )
    _require(project["pyproject_relative_path"] == "pyproject.toml", "project path differs")
    _require(project["pyproject_sha256"] == EXPECTED_PYPROJECT_SHA256, "project hash differs")
    _require(
        project["project_distribution_mode"]
        == "SOURCE_TREE_IMPORT_FROM_CLEAN_GIT_COMMIT_NO_EDITABLE_INSTALL",
        "project distribution mode differs",
    )
    _require(project["source_import_root_relative_path"] == "src", "source root differs")
    _require(project["source_import_root_tree_sha256"] is None, "draft source root must be unbound")
    _require(
        project["source_import_origin_set_sha256"] is None,
        "draft import origins must be unbound",
    )
    _require(project["implementation_source_commit"] is None, "draft commit must be unbound")
    _require(project["implementation_source_tree_sha256"] is None, "draft tree must be unbound")
    _require(project["clean_worktree_required"] is True, "clean source must be required")
    _require(project["exact_preregistered_commit_required"] is True, "commit must be exact")
    _require(project["source_observation_status"] == "UNBOUND", "source status differs")
    _validate_wheel_closure(lock["wheel_closure"])

    driver = _require_exact_keys(
        lock["driver_and_gpu_policy"],
        {
            "wheel_cuda_runtime",
            "minimum_linux_driver_for_cuda_11_x_minor_compatibility",
            "minimum_driver_is_necessary_not_sufficient",
            "exact_driver_version_required_across_equivalent_hosts",
            "expected_exact_driver_version",
            "driver_library_sha256",
            "cuda_driver_api_canary_required",
            "cuda_driver_api_canary_success_required",
            "compiled_architecture_support_required",
            "visible_cuda_device_count",
            "selected_process_device_index",
            "same_process_selected_device_binding_required",
            "selected_device_binding_fields",
            "hardware_equivalence_fields",
            "expected_hardware_equivalence_record",
            "gpu1_observation",
            "gpu2_observation",
            "mismatched_hardware_classification",
        },
        "driver_and_gpu_policy",
    )
    _require(driver["wheel_cuda_runtime"] == "11.8", "CUDA runtime differs")
    _require(
        driver["minimum_linux_driver_for_cuda_11_x_minor_compatibility"] == "450.80.02",
        "driver floor differs",
    )
    _require(driver["minimum_driver_is_necessary_not_sufficient"] is True, "bad claim")
    _require(driver["exact_driver_version_required_across_equivalent_hosts"] is True, "bad policy")
    _require(driver["cuda_driver_api_canary_required"] is True, "driver canary required")
    _require(
        driver["cuda_driver_api_canary_success_required"] is True,
        "driver canary success required",
    )
    _require(driver["compiled_architecture_support_required"] is True, "arch support required")
    for field in (
        "expected_exact_driver_version",
        "driver_library_sha256",
        "expected_hardware_equivalence_record",
        "gpu1_observation",
        "gpu2_observation",
    ):
        _require(driver[field] is None, f"draft field {field} must remain unobserved")
    _require(
        type(driver["visible_cuda_device_count"]) is int
        and driver["visible_cuda_device_count"] == 1,
        "exactly one GPU must be visible",
    )
    _require(
        type(driver["selected_process_device_index"]) is int
        and driver["selected_process_device_index"] == 0,
        "selected GPU index differs",
    )
    _require(driver["same_process_selected_device_binding_required"] is True, "binding missing")
    _require(
        driver["selected_device_binding_fields"]
        == [
            "scheduler_assignment_digest",
            "cuda_visible_devices_digest",
            "runtime_selected_device_digest",
            "pci_device_digest",
            "compute_capability",
        ],
        "selected-device fields differ",
    )
    _require(
        driver["hardware_equivalence_fields"]
        == [
            "gpu_model",
            "pci_device_id",
            "compute_capability",
            "sm_count",
            "total_memory_bytes",
            "vbios_version",
            "ecc_mode",
            "mig_mode",
            "locked_clock_policy",
            "power_limit_policy",
        ],
        "hardware-equivalence fields differ",
    )
    _require(
        driver["mismatched_hardware_classification"]
        == "REQUIRES_CROSS_MACHINE_SENSITIVITY_NOT_IDENTICAL_REPLICATE",
        "mismatch handling differs",
    )

    process = _require_exact_keys(
        lock["process_environment_policy"],
        {
            "must_be_set_before_python_start",
            "prelaunch_environment_attestation_required",
            "exact_static_values",
            "run_bound_values",
            "data_loader_num_workers",
            "distributed_training_allowed",
            "actual_threadpool_readback_required",
            "actual_loaded_blas_library_set_sha256_required",
            "cpu_affinity_and_numa_readback_required",
            "cpu_numeric_execution_class_and_dispatch_readback_required",
            "sys_path_working_directory_and_library_path_readback_required",
            "trusted_collector_raw_manifest_replay_required_for_diagnostic_equivalence",
            "trusted_collector_raw_manifest_replay_implemented",
        },
        "process_environment_policy",
    )
    _require(process["must_be_set_before_python_start"] is True, "prelaunch policy differs")
    _require(
        process["prelaunch_environment_attestation_required"] is True,
        "prelaunch attestation required",
    )
    _require(process["exact_static_values"] == EXPECTED_STATIC_ENVIRONMENT, "environment differs")
    _require(
        process["run_bound_values"]
        == {
            "CUDA_VISIBLE_DEVICES": "EXACTLY_ONE_SCHEDULER_ASSIGNED_DEVICE_TOKEN",
            "LD_LIBRARY_PATH": ("EMPTY_OR_VERIFIED_LOCKED_RUNTIME_LIBRARY_ROOTS_RETAIN_AS_DIGEST"),
            "LD_PRELOAD": "EXPLICITLY_EMPTY",
            "PATH": "VERIFIED_LOCKED_EXECUTABLE_ROOTS_RETAIN_AS_DIGEST",
            "PYTHONHASHSEED": "REGISTERED_UINT32_DECIMAL_SEED",
            "PYTHONPATH": "EXACT_DEPLOYED_REPOSITORY_SRC_ROOT_ONLY_RETAIN_AS_LOGICAL_LABEL",
        },
        "run-bound environment differs",
    )
    _require(
        type(process["data_loader_num_workers"]) is int and process["data_loader_num_workers"] == 0,
        "data-loader worker policy differs",
    )
    _require(process["distributed_training_allowed"] is False, "distributed run forbidden")
    _require(process["actual_threadpool_readback_required"] is True, "readback required")
    _require(
        process["actual_loaded_blas_library_set_sha256_required"] is True,
        "BLAS library hash required",
    )
    _require(
        process["cpu_affinity_and_numa_readback_required"] is True,
        "affinity and NUMA readback required",
    )
    _require(
        process["cpu_numeric_execution_class_and_dispatch_readback_required"] is True,
        "CPU numeric execution class and dispatch readback required",
    )
    _require(
        process["sys_path_working_directory_and_library_path_readback_required"] is True,
        "path and working-directory readback required",
    )
    _require(
        process["trusted_collector_raw_manifest_replay_required_for_diagnostic_equivalence"]
        is True,
        "trusted collector replay must be required",
    )
    _require(
        process["trusted_collector_raw_manifest_replay_implemented"] is False,
        "draft cannot claim trusted collector replay implementation",
    )

    numeric = lock["pytorch_numeric_policy"]
    expected_numeric = {
        "torch_version": "2.6.0+cu118",
        "torch_version_cuda": "11.8",
        "default_dtype": "torch.float64",
        "automatic_mixed_precision_allowed": False,
        "torch_compile_allowed": False,
        "deterministic_algorithms_enabled": True,
        "deterministic_algorithms_warn_only": False,
        "deterministic_debug_mode": "error",
        "cudnn_benchmark": False,
        "cudnn_deterministic": True,
        "cuda_matmul_allow_tf32": False,
        "cudnn_allow_tf32": False,
        "float32_matmul_precision": "highest",
        "torch_num_threads": 1,
        "torch_num_interop_threads": 1,
        "seed_calls_required": [
            "random.seed",
            "numpy.random.Generator_from_registered_seed_sequence",
            "torch.manual_seed",
            "torch.cuda.manual_seed_all",
        ],
        "unsupported_nondeterministic_operation_action": "HARD_FAILURE",
        "release_or_platform_independent_bitwise_reproducibility_claim_allowed": False,
    }
    _require(numeric == expected_numeric, "PyTorch numeric policy differs")
    _require(type(numeric["torch_num_threads"]) is int, "torch threads must be integer")
    _require(
        type(numeric["torch_num_interop_threads"]) is int,
        "torch interop threads must be integer",
    )

    _require(
        lock["runtime_closure_receipts_required"] == EXPECTED_RUNTIME_RECEIPTS,
        "runtime receipt closure differs",
    )

    canary = _require_exact_keys(
        lock["canary_policy"],
        {
            "same_host_repeats_per_role",
            "same_host_bitwise_checkpoint_equality_required",
            "same_host_bitwise_prediction_equality_required",
            "cross_host_bitwise_equality_required_for_identical_environment_classification",
            "cross_host_non_bitwise_result_action",
            "pinn_canary_spec_sha256",
            "registered_seed_assignment_sha256",
            "gpu1_receipt_sha256",
            "gpu2_receipt_sha256",
            "cross_host_pair_receipt_sha256",
            "status",
        },
        "canary_policy",
    )
    _require(
        type(canary["same_host_repeats_per_role"]) is int
        and canary["same_host_repeats_per_role"] == 2,
        "same-host repeat count differs",
    )
    _require(
        canary["same_host_bitwise_checkpoint_equality_required"] is True,
        "checkpoint equality required",
    )
    _require(
        canary["same_host_bitwise_prediction_equality_required"] is True,
        "prediction equality required",
    )
    _require(
        canary["cross_host_bitwise_equality_required_for_identical_environment_classification"]
        is True,
        "cross-host equality required",
    )
    _require(
        canary["cross_host_non_bitwise_result_action"]
        == "PREDECLARED_SENSITIVITY_ANALYSIS_AND_NO_REPLICATE_POOLING",
        "cross-host mismatch action differs",
    )
    _require(canary["status"] == "NOT_RUN", "draft canary status differs")
    for field in (
        "pinn_canary_spec_sha256",
        "registered_seed_assignment_sha256",
        "gpu1_receipt_sha256",
        "gpu2_receipt_sha256",
        "cross_host_pair_receipt_sha256",
    ):
        _require(canary[field] is None, f"draft field {field} must remain unobserved")

    admission = _require_exact_keys(
        lock["admission"],
        {
            "decision",
            "formal_eligible",
            "fail_closed",
            "future_promotion_requires_new_versioned_final_lock",
            "blockers",
        },
        "admission",
    )
    _require(admission["decision"] == "HOLD", "draft admission must remain HOLD")
    _require(admission["formal_eligible"] is False, "draft admission cannot be formal")
    _require(admission["fail_closed"] is True, "admission must fail closed")
    _require(admission["future_promotion_requires_new_versioned_final_lock"] is True, "bad policy")
    _require(admission["blockers"] == EXPECTED_BLOCKERS, "draft blockers differ")


def _validate_exact_lock_bytes(raw: bytes) -> Mapping[str, Any]:
    _require(sha256_bytes(raw) == EXPECTED_LOCK_SHA256, "lock raw-byte SHA-256 differs")
    lock = _parse_strict_json(raw)
    validate_lock_object(lock)
    return lock


def validate_historical_lock_bytes(
    raw: bytes, *, historical_pyproject_raw: bytes
) -> Mapping[str, Any]:
    """Validate v0.1 only against the immutable project bytes it originally bound."""

    lock = _validate_exact_lock_bytes(raw)
    _require(
        sha256_bytes(historical_pyproject_raw) == EXPECTED_HISTORICAL_PYPROJECT_SHA256,
        "historical pyproject.toml raw-byte SHA-256 differs",
    )
    return lock


def validate_lock_bytes(raw: bytes, *, pyproject_raw: bytes) -> Mapping[str, Any]:
    """Reject v0.1 for current-project use; use the historical API for archaeology."""

    _validate_exact_lock_bytes(raw)
    project_digest = sha256_bytes(pyproject_raw)
    if project_digest in {
        EXPECTED_CURRENT_PYPROJECT_SHA256,
        EXPECTED_PRIOR_CURRENT_PYPROJECT_SHA256,
    }:
        raise PinnGpuLockSupersededError
    if project_digest == EXPECTED_HISTORICAL_PYPROJECT_SHA256:
        raise PinnGpuLockError(
            "historical project bytes require validate_historical_lock_bytes explicitly"
        )
    raise PinnGpuLockError("current pyproject.toml is not covered by the supersession record")


def validate_historical_lock_file(lock_path: Path, *, repo: Path) -> Mapping[str, Any]:
    """Read-only historical-bytes wrapper with no current-applicability claim."""

    return validate_historical_lock_bytes(
        lock_path.read_bytes(),
        historical_pyproject_raw=(repo / HISTORICAL_PYPROJECT_RELATIVE_PATH).read_bytes(),
    )


def validate_current_applicability(lock_path: Path, *, repo: Path) -> Mapping[str, Any]:
    """Validate all transition evidence, then reject the superseded lock."""

    repo = repo.resolve(strict=True)
    validate_supersession_bytes((repo / SUPERSESSION_RELATIVE_PATH).read_bytes())
    successor_raw = (repo / SUCCESSOR_RELATIVE_PATH).read_bytes()
    _require(len(successor_raw) == EXPECTED_SUCCESSOR_BYTE_COUNT, "successor byte count differs")
    _require(
        sha256_bytes(successor_raw) == EXPECTED_SUCCESSOR_SHA256,
        "successor candidate raw-byte SHA-256 differs",
    )
    validate_historical_lock_file(lock_path, repo=repo)
    return validate_lock_bytes(
        lock_path.read_bytes(),
        pyproject_raw=(repo / CURRENT_PYPROJECT_RELATIVE_PATH).read_bytes(),
    )


def validate_lock_file(lock_path: Path, *, repo: Path) -> Mapping[str, Any]:
    """Compatibility wrapper whose default meaning is current-project applicability."""

    return validate_current_applicability(lock_path, repo=repo)


def _version_tuple(value: str) -> tuple[int, ...]:
    _require(re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", value) is not None, "bad version")
    return tuple(int(part) for part in value.split("."))


def _validate_host_observation(lock: Mapping[str, Any], value: Any, role: str) -> list[str]:
    observation = _require_exact_keys(
        value,
        {
            "role",
            "operating_system_runtime",
            "python_runtime",
            "software_runtime",
            "driver_runtime",
            "gpu_runtime",
            "thread_environment",
            "process_runtime",
            "native_runtime",
            "torch_runtime",
            "source_runtime",
            "canary",
        },
        f"{role} observation",
    )
    _require(observation["role"] == role, "observation role differs")
    reasons: list[str] = []

    operating_system = _require_exact_keys(
        observation["operating_system_runtime"],
        {
            "operating_system",
            "machine_architecture",
            "kernel_release",
            "glibc_version",
            "glibc_library_sha256",
            "dynamic_loader_sha256",
        },
        "operating_system_runtime",
    )
    for field in ("operating_system", "machine_architecture", "kernel_release", "glibc_version"):
        _require(
            isinstance(operating_system[field], str) and bool(operating_system[field]),
            f"operating_system_runtime.{field} must be non-empty text",
        )
    _require(
        KERNEL_RELEASE_RE.fullmatch(operating_system["kernel_release"]) is not None,
        "kernel release must be a structured release string",
    )
    _require_sha256(
        operating_system["glibc_library_sha256"],
        "operating_system_runtime.glibc_library_sha256 must be SHA-256",
    )
    _require_sha256(
        operating_system["dynamic_loader_sha256"],
        "operating_system_runtime.dynamic_loader_sha256 must be SHA-256",
    )
    platform = lock["target_platform"]
    if (
        operating_system["operating_system"] != platform["operating_system"]
        or operating_system["machine_architecture"] != platform["machine_architecture"]
    ):
        reasons.append(f"{role}_OPERATING_SYSTEM_TARGET_MISMATCH")
    if _version_tuple(operating_system["glibc_version"]) < _version_tuple(
        platform["minimum_glibc"]
    ):
        reasons.append(f"{role}_GLIBC_BELOW_TARGET_FLOOR")

    python_runtime = _require_exact_keys(
        observation["python_runtime"],
        {
            "implementation",
            "semver",
            "abi",
            "distribution_artifact_sha256",
            "executable_sha256",
            "elf_dependency_set_sha256",
            "sysconfig_sha256",
        },
        "python_runtime",
    )
    for field in (
        "distribution_artifact_sha256",
        "executable_sha256",
        "elf_dependency_set_sha256",
        "sysconfig_sha256",
    ):
        _require_sha256(python_runtime[field], f"python_runtime.{field} must be SHA-256")
    if (
        python_runtime["implementation"] != platform["python_implementation"]
        or python_runtime["semver"] != platform["python_semver_exact"]
        or python_runtime["abi"] != platform["python_abi"]
    ):
        reasons.append(f"{role}_PYTHON_TARGET_MISMATCH")

    software = _require_exact_keys(
        observation["software_runtime"],
        {
            "wheel_identity_set_sha256",
            "wheelhouse_filename_size_hash_manifest_sha256",
            "installed_distribution_set_sha256",
            "installed_record_hash_manifest_sha256",
            "import_origin_set_sha256",
            "native_extension_module_set_sha256",
            "loaded_shared_object_set_sha256",
        },
        "software_runtime",
    )
    for field, item in software.items():
        _require_sha256(item, f"software_runtime.{field} must be SHA-256")
    wheel_closure = lock["wheel_closure"]
    if software["wheel_identity_set_sha256"] != wheel_closure["locked_wheel_identity_set_sha256"]:
        reasons.append(f"{role}_WHEEL_IDENTITY_SET_MISMATCH")
    if (
        software["installed_distribution_set_sha256"]
        != wheel_closure["locked_distribution_name_version_set_sha256"]
    ):
        reasons.append(f"{role}_INSTALLED_DISTRIBUTION_SET_MISMATCH")

    driver = _require_exact_keys(
        observation["driver_runtime"],
        {
            "version",
            "library_sha256",
            "cuda_driver_api_version",
            "cuda_driver_api_canary_passed",
        },
        "driver_runtime",
    )
    _require(isinstance(driver["version"], str) and bool(driver["version"]), "bad driver version")
    _require_sha256(driver["library_sha256"], "driver library hash must be SHA-256")
    _require(
        type(driver["cuda_driver_api_version"]) is int
        and driver["cuda_driver_api_version"] >= 11000,
        "driver API must encode CUDA 11 or newer",
    )
    if driver["cuda_driver_api_canary_passed"] is not True:
        reasons.append(f"{role}_CUDA_DRIVER_API_CANARY_FAILED")
    minimum = lock["driver_and_gpu_policy"][
        "minimum_linux_driver_for_cuda_11_x_minor_compatibility"
    ]
    if _version_tuple(driver["version"]) < _version_tuple(minimum):
        reasons.append(f"{role}_DRIVER_BELOW_CUDA11_COMPATIBILITY_FLOOR")

    hardware_fields = set(lock["driver_and_gpu_policy"]["hardware_equivalence_fields"])
    gpu = _require_exact_keys(
        observation["gpu_runtime"],
        hardware_fields
        | {"visible_device_count", "selected_device_index", "selected_device_binding"},
        "gpu_runtime",
    )
    selected_binding = _require_exact_keys(
        gpu["selected_device_binding"],
        {
            "scheduler_assignment_digest",
            "cuda_visible_devices_digest",
            "runtime_selected_device_digest",
            "pci_device_digest",
            "compute_capability",
            "binding_consistent",
            "capture_pid_matches_workload_pid",
        },
        "selected_device_binding",
    )
    for field in (
        "scheduler_assignment_digest",
        "cuda_visible_devices_digest",
        "runtime_selected_device_digest",
        "pci_device_digest",
    ):
        _require_sha256(selected_binding[field], f"selected_device_binding.{field} invalid")
    capability = gpu["compute_capability"]
    _require(
        isinstance(capability, str) and COMPUTE_CAPABILITY_RE.fullmatch(capability) is not None,
        "compute capability must be major.minor",
    )
    _require(
        selected_binding["compute_capability"] == capability,
        "selected-device compute capability differs",
    )
    if (
        selected_binding["binding_consistent"] is not True
        or selected_binding["capture_pid_matches_workload_pid"] is not True
    ):
        reasons.append(f"{role}_SELECTED_GPU_BINDING_MISMATCH")
    _require(
        isinstance(gpu["gpu_model"], str) and len(gpu["gpu_model"]) >= 3,
        "GPU model must be non-empty text",
    )
    _require(
        isinstance(gpu["pci_device_id"], str)
        and PCI_DEVICE_ID_RE.fullmatch(gpu["pci_device_id"]) is not None,
        "PCI device ID must be vendor:device lowercase hex",
    )
    _require(
        type(gpu["sm_count"]) is int and gpu["sm_count"] > 0,
        "SM count must be a positive integer",
    )
    _require(
        type(gpu["total_memory_bytes"]) is int and gpu["total_memory_bytes"] >= 1_073_741_824,
        "GPU memory must be an integer of at least one GiB",
    )
    _require(
        isinstance(gpu["vbios_version"], str) and len(gpu["vbios_version"]) >= 3,
        "VBIOS version must be non-empty text",
    )
    _require(gpu["ecc_mode"] in {"ENABLED", "DISABLED", "NOT_SUPPORTED"}, "bad ECC mode")
    _require(gpu["mig_mode"] in {"ENABLED", "DISABLED", "NOT_SUPPORTED"}, "bad MIG mode")
    for field in ("locked_clock_policy", "power_limit_policy"):
        _require(isinstance(gpu[field], str) and bool(gpu[field]), f"{field} must be text")
    if (
        type(gpu["visible_device_count"]) is not int
        or gpu["visible_device_count"] != 1
        or type(gpu["selected_device_index"]) is not int
        or gpu["selected_device_index"] != 0
    ):
        reasons.append(f"{role}_SELECTED_GPU_BINDING_MISMATCH")

    environment = _require_exact_keys(
        observation["thread_environment"],
        set(EXPECTED_STATIC_ENVIRONMENT)
        | {
            "CUDA_VISIBLE_DEVICES",
            "LD_LIBRARY_PATH",
            "LD_PRELOAD",
            "PATH",
            "PYTHONHASHSEED",
            "PYTHONPATH",
        },
        "thread_environment",
    )
    for field, expected in EXPECTED_STATIC_ENVIRONMENT.items():
        if environment[field] != expected:
            reasons.append(f"{role}_THREAD_ENVIRONMENT_{field}_MISMATCH")
    visible = environment["CUDA_VISIBLE_DEVICES"]
    if not isinstance(visible, str) or GPU_TOKEN_RE.fullmatch(visible) is None:
        reasons.append(f"{role}_CUDA_VISIBLE_DEVICES_NOT_SINGLE_TOKEN")
    elif visible.isdecimal() and int(visible) > 1023:
        reasons.append(f"{role}_CUDA_VISIBLE_DEVICES_NOT_SINGLE_TOKEN")
    seed = environment["PYTHONHASHSEED"]
    if not isinstance(seed, str) or UINT32_DECIMAL_RE.fullmatch(seed) is None:
        reasons.append(f"{role}_PYTHONHASHSEED_INVALID")
    elif int(seed) > 4_294_967_295:
        reasons.append(f"{role}_PYTHONHASHSEED_INVALID")
    if environment["PYTHONPATH"] != "REPO_SRC_ONLY_VERIFIED":
        reasons.append(f"{role}_PYTHONPATH_SOURCE_BINDING_MISMATCH")
    if environment["PATH"] != "LOCKED_EXECUTABLE_ROOTS_VERIFIED":
        reasons.append(f"{role}_PATH_BINDING_MISMATCH")
    if environment["LD_LIBRARY_PATH"] != "EMPTY_OR_LOCKED_RUNTIME_LIBRARY_ROOTS_VERIFIED":
        reasons.append(f"{role}_LD_LIBRARY_PATH_BINDING_MISMATCH")
    if environment["LD_PRELOAD"] != "":
        reasons.append(f"{role}_LD_PRELOAD_NOT_EMPTY")

    process_runtime = _require_exact_keys(
        observation["process_runtime"],
        {
            "prelaunch_environment_attested",
            "data_loader_num_workers",
            "distributed_training_enabled",
            "sys_path_set_sha256",
            "working_directory_logical_binding",
            "environment_allowlist_sha256",
        },
        "process_runtime",
    )
    _require_sha256(
        process_runtime["sys_path_set_sha256"],
        "process_runtime.sys_path_set_sha256 must be SHA-256",
    )
    _require_sha256(
        process_runtime["environment_allowlist_sha256"],
        "process_runtime.environment_allowlist_sha256 must be SHA-256",
    )
    if process_runtime["prelaunch_environment_attested"] is not True:
        reasons.append(f"{role}_PRELAUNCH_ENVIRONMENT_NOT_ATTESTED")
    if (
        type(process_runtime["data_loader_num_workers"]) is not int
        or process_runtime["data_loader_num_workers"] != 0
    ):
        reasons.append(f"{role}_DATA_LOADER_WORKER_POLICY_MISMATCH")
    if process_runtime["distributed_training_enabled"] is not False:
        reasons.append(f"{role}_DISTRIBUTED_TRAINING_FORBIDDEN")
    if process_runtime["working_directory_logical_binding"] != "DEPLOYED_COMMIT_ROOT_VERIFIED":
        reasons.append(f"{role}_WORKING_DIRECTORY_BINDING_MISMATCH")

    native_runtime = _require_exact_keys(
        observation["native_runtime"],
        {
            "blas_probe_passed",
            "all_threadpools_single_thread",
            "threadpool_record_set_sha256",
            "loaded_blas_library_set_sha256",
            "cpu_affinity_set_sha256",
            "numa_topology_sha256",
            "cpu_numeric_execution_class_sha256",
            "numpy_cpu_dispatch_sha256",
            "blas_runtime_dispatch_sha256",
        },
        "native_runtime",
    )
    for field in (
        "threadpool_record_set_sha256",
        "loaded_blas_library_set_sha256",
        "cpu_affinity_set_sha256",
        "numa_topology_sha256",
        "cpu_numeric_execution_class_sha256",
        "numpy_cpu_dispatch_sha256",
        "blas_runtime_dispatch_sha256",
    ):
        _require_sha256(native_runtime[field], f"native_runtime.{field} must be SHA-256")
    if native_runtime["blas_probe_passed"] is not True:
        reasons.append(f"{role}_BLAS_PROBE_FAILED")
    if native_runtime["all_threadpools_single_thread"] is not True:
        reasons.append(f"{role}_ACTUAL_THREADPOOL_POLICY_MISMATCH")

    torch_runtime = _require_exact_keys(
        observation["torch_runtime"],
        {
            "torch_version",
            "torch_version_cuda",
            "default_dtype",
            "automatic_mixed_precision_enabled",
            "torch_compile_enabled",
            "deterministic_algorithms_enabled",
            "deterministic_algorithms_warn_only",
            "deterministic_debug_mode",
            "cudnn_benchmark",
            "cudnn_deterministic",
            "cuda_matmul_allow_tf32",
            "cudnn_allow_tf32",
            "float32_matmul_precision",
            "torch_num_threads",
            "torch_num_interop_threads",
            "cudnn_version",
            "cuda_available",
            "compiled_arch_list",
        },
        "torch_runtime",
    )
    numeric = lock["pytorch_numeric_policy"]
    expected_torch = {
        "torch_version": numeric["torch_version"],
        "torch_version_cuda": numeric["torch_version_cuda"],
        "default_dtype": numeric["default_dtype"],
        "automatic_mixed_precision_enabled": False,
        "torch_compile_enabled": False,
        "deterministic_algorithms_enabled": True,
        "deterministic_algorithms_warn_only": False,
        "deterministic_debug_mode": "error",
        "cudnn_benchmark": False,
        "cudnn_deterministic": True,
        "cuda_matmul_allow_tf32": False,
        "cudnn_allow_tf32": False,
        "float32_matmul_precision": "highest",
        "torch_num_threads": 1,
        "torch_num_interop_threads": 1,
        "cuda_available": True,
    }
    for field, expected in expected_torch.items():
        if (
            isinstance(expected, bool)
            and torch_runtime[field] is not expected
            or not isinstance(expected, bool)
            and torch_runtime[field] != expected
        ):
            reasons.append(f"{role}_TORCH_POLICY_{field.upper()}_MISMATCH")
    if type(torch_runtime["cudnn_version"]) is not int or torch_runtime["cudnn_version"] != 90100:
        reasons.append(f"{role}_CUDNN_VERSION_UNOBSERVED")
    for field in ("torch_num_threads", "torch_num_interop_threads"):
        if type(torch_runtime[field]) is not int:
            reasons.append(f"{role}_TORCH_POLICY_{field.upper()}_TYPE_MISMATCH")
    compiled_arches = torch_runtime["compiled_arch_list"]
    _require(
        isinstance(compiled_arches, list)
        and bool(compiled_arches)
        and all(
            isinstance(item, str) and COMPILED_ARCH_RE.fullmatch(item) is not None
            for item in compiled_arches
        ),
        "compiled architecture list is invalid",
    )
    _require(len(compiled_arches) == len(set(compiled_arches)), "compiled architectures duplicate")
    capability_match = COMPUTE_CAPABILITY_RE.fullmatch(capability)
    assert capability_match is not None
    required_arch = f"sm_{capability_match.group(1)}{capability_match.group(2)}"
    if required_arch not in compiled_arches:
        reasons.append(f"{role}_TORCH_COMPILED_ARCHITECTURE_UNSUPPORTED")

    source = _require_exact_keys(
        observation["source_runtime"],
        {"commit", "tree_sha256", "clean", "pyproject_sha256"},
        "source_runtime",
    )
    _require(
        isinstance(source["commit"], str) and COMMIT_RE.fullmatch(source["commit"]) is not None,
        "source commit must be 40 lowercase hex characters",
    )
    _require_sha256(source["tree_sha256"], "source tree must be SHA-256")
    _require_sha256(source["pyproject_sha256"], "source pyproject must be SHA-256")
    if source["clean"] is not True:
        reasons.append(f"{role}_SOURCE_WORKTREE_NOT_CLEAN")
    if source["pyproject_sha256"] != EXPECTED_PYPROJECT_SHA256:
        reasons.append(f"{role}_PYPROJECT_HASH_MISMATCH")

    canary = _require_exact_keys(
        observation["canary"],
        {
            "same_host_repeat_bitwise_checkpoint_equal",
            "same_host_repeat_bitwise_prediction_equal",
            "checkpoint_sha256",
            "prediction_sha256",
            "canary_spec_sha256",
            "seed_assignment_sha256",
        },
        "canary",
    )
    for field in (
        "checkpoint_sha256",
        "prediction_sha256",
        "canary_spec_sha256",
        "seed_assignment_sha256",
    ):
        _require_sha256(canary[field], f"canary.{field} must be SHA-256")
    if canary["same_host_repeat_bitwise_checkpoint_equal"] is not True:
        reasons.append(f"{role}_SAME_HOST_CHECKPOINT_CANARY_FAILED")
    if canary["same_host_repeat_bitwise_prediction_equal"] is not True:
        reasons.append(f"{role}_SAME_HOST_PREDICTION_CANARY_FAILED")
    return reasons


def evaluate_observation_pair(
    lock: Mapping[str, Any], observations: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Compare redacted GPU1/GPU2 observations without returning observed values.

    Structural agreement never becomes diagnostic equivalence without a trusted
    collector and raw-manifest replay, neither of which exists in this draft.
    Promotion also requires a separate, versioned final lock.
    """

    validate_lock_object(lock)
    _require(len(observations) == 2, "exactly two host observations are required")
    by_role = {item.get("role"): item for item in observations}
    _require(set(by_role) == {"GPU1", "GPU2"}, "GPU1 and GPU2 observations are required")
    gpu1 = by_role["GPU1"]
    gpu2 = by_role["GPU2"]
    reasons = _validate_host_observation(lock, gpu1, "GPU1")
    reasons.extend(_validate_host_observation(lock, gpu2, "GPU2"))

    equal_sections = (
        "operating_system_runtime",
        "python_runtime",
        "software_runtime",
        "driver_runtime",
        "process_runtime",
        "native_runtime",
        "torch_runtime",
        "source_runtime",
    )
    for section in equal_sections:
        if gpu1[section] != gpu2[section]:
            reasons.append(f"CROSS_HOST_{section.upper()}_MISMATCH")

    hardware_fields = lock["driver_and_gpu_policy"]["hardware_equivalence_fields"]
    if any(gpu1["gpu_runtime"][field] != gpu2["gpu_runtime"][field] for field in hardware_fields):
        reasons.append("CROSS_HOST_GPU_HARDWARE_CLASS_MISMATCH")

    env1 = dict(gpu1["thread_environment"])
    env2 = dict(gpu2["thread_environment"])
    env1.pop("CUDA_VISIBLE_DEVICES")
    env2.pop("CUDA_VISIBLE_DEVICES")
    if env1 != env2:
        reasons.append("CROSS_HOST_THREAD_ENVIRONMENT_MISMATCH")

    comparable_canary_fields = (
        "checkpoint_sha256",
        "prediction_sha256",
        "canary_spec_sha256",
        "seed_assignment_sha256",
    )
    if any(gpu1["canary"][field] != gpu2["canary"][field] for field in comparable_canary_fields):
        reasons.append("CROSS_HOST_SAME_SEED_CANARY_MISMATCH")

    structural_reasons = sorted(set(reasons))
    structurally_equivalent = not structural_reasons
    return {
        "schema_version": "PINN_GPU_PAIR_DIAGNOSTIC-v0.1",
        "lock_status": lock["status"],
        "current_project_applicable": False,
        "historical_bytes_only": True,
        "superseded_reason_codes": list(SUPERSESSION_REASON_CODES),
        "receipt_structurally_equivalent": structurally_equivalent,
        "diagnostic_equivalent": False,
        "classification": (
            "STRUCTURAL_RECEIPT_EQUIVALENT_CANDIDATE_NOT_ATTESTED"
            if structurally_equivalent
            else "NOT_IDENTICAL_REPLICATE_REQUIRES_SENSITIVITY_ANALYSIS"
        ),
        "structural_reason_codes": structural_reasons,
        "diagnostic_reason_codes": [
            *structural_reasons,
            "TRUSTED_COLLECTOR_RAW_MANIFEST_REPLAY_NOT_IMPLEMENTED",
        ],
        "formal_eligible": False,
        "formal_blockers": [
            *lock["admission"]["blockers"],
            "HISTORICAL_LOCK_SUPERSEDED_FOR_CURRENT_PROJECT",
            "DRAFT_LOCK_CANNOT_BE_PROMOTED_BY_DIAGNOSTIC_EVIDENCE",
        ],
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--lock", type=Path)
    parser.add_argument(
        "--historical-bytes-only",
        action="store_true",
        help="verify immutable v0.1 bytes without claiming current-project applicability",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    repo = args.repo.resolve()
    lock_path = args.lock.resolve() if args.lock else repo / LOCK_RELATIVE_PATH
    try:
        if args.historical_bytes_only:
            validate_supersession_bytes((repo / SUPERSESSION_RELATIVE_PATH).read_bytes())
            lock = validate_historical_lock_file(lock_path, repo=repo)
        else:
            lock = validate_current_applicability(lock_path, repo=repo)
    except PinnGpuLockSupersededError as error:
        print(
            json.dumps(
                {
                    "current_project_applicable": False,
                    "formal_eligible": False,
                    "historical_bytes_remain_verifiable": True,
                    "lock_sha256": EXPECTED_LOCK_SHA256,
                    "reason_codes": list(error.reason_codes),
                    "research_execution_authorized": False,
                    "status": "SUPERSEDED_HISTORICAL_LOCK",
                    "successor_candidate_formally_admitted": False,
                    "supersession_sha256": EXPECTED_SUPERSESSION_SHA256,
                    "validation": "REJECT_CURRENT_SUPERSEDED",
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )
        return 3
    except (OSError, PinnGpuLockError) as error:
        print(
            json.dumps(
                {
                    "current_project_applicable": False,
                    "formal_eligible": False,
                    "status": "INVALID_OR_UNRECORDED_HISTORICAL_LOCK",
                    "validation": "FAIL",
                    "error_type": type(error).__name__,
                },
                sort_keys=True,
                separators=(",", ":"),
            ),
            file=sys.stderr,
        )
        return 2
    print(
        json.dumps(
            {
                "current_project_applicable": False,
                "formal_eligible": False,
                "historical_project_sha256": EXPECTED_HISTORICAL_PYPROJECT_SHA256,
                "lock_sha256": EXPECTED_LOCK_SHA256,
                "record_count": lock["wheel_closure"]["record_count"],
                "research_execution_authorized": False,
                "status": "HISTORICAL_BYTES_VERIFIED_SUPERSEDED",
                "supersession_sha256": EXPECTED_SUPERSESSION_SHA256,
                "validation": "PASS_HISTORICAL_BYTES_ONLY",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
