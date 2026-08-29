from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.remote import verify_pinn_gpu_runtime_lock_v01 as verifier

ROOT = Path(__file__).resolve().parents[2]
LOCK_PATH = ROOT / "configs/environments/pinn_gpu_runtime_lock_v0.1.json"
HISTORICAL_PYPROJECT_PATH = ROOT / verifier.HISTORICAL_PYPROJECT_RELATIVE_PATH
SUPERSESSION_PATH = ROOT / verifier.SUPERSESSION_RELATIVE_PATH
SCRIPT_PATH = ROOT / "scripts/remote/verify_pinn_gpu_runtime_lock_v01.py"


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _lock() -> tuple[dict[str, Any], bytes]:
    raw = LOCK_PATH.read_bytes()
    value = verifier.validate_historical_lock_bytes(
        raw,
        historical_pyproject_raw=HISTORICAL_PYPROJECT_PATH.read_bytes(),
    )
    return dict(value), raw


def _observation(role: str, lock: dict[str, Any]) -> dict[str, Any]:
    static = lock["process_environment_policy"]["exact_static_values"]
    wheel = lock["wheel_closure"]
    return {
        "role": role,
        "operating_system_runtime": {
            "operating_system": "Linux",
            "machine_architecture": "x86_64",
            "kernel_release": "5.15.0-reference",
            "glibc_version": "2.35",
            "glibc_library_sha256": _sha("glibc"),
            "dynamic_loader_sha256": _sha("dynamic-loader"),
        },
        "python_runtime": {
            "implementation": "CPython",
            "semver": "3.11.15",
            "abi": "cp311",
            "distribution_artifact_sha256": _sha("python-distribution"),
            "executable_sha256": _sha("python-executable"),
            "elf_dependency_set_sha256": _sha("python-elf-dependencies"),
            "sysconfig_sha256": _sha("python-sysconfig"),
        },
        "software_runtime": {
            "wheel_identity_set_sha256": wheel["locked_wheel_identity_set_sha256"],
            "wheelhouse_filename_size_hash_manifest_sha256": _sha("wheelhouse-size-manifest"),
            "installed_distribution_set_sha256": wheel[
                "locked_distribution_name_version_set_sha256"
            ],
            "installed_record_hash_manifest_sha256": _sha("installed-record-manifest"),
            "import_origin_set_sha256": _sha("import-origin-set"),
            "native_extension_module_set_sha256": _sha("native-extension-module-set"),
            "loaded_shared_object_set_sha256": _sha("loaded-shared-object-set"),
        },
        "driver_runtime": {
            "version": "550.54.15",
            "library_sha256": _sha("libcuda"),
            "cuda_driver_api_version": 12040,
            "cuda_driver_api_canary_passed": True,
        },
        "gpu_runtime": {
            "gpu_model": "REFERENCE_GPU_MODEL",
            "pci_device_id": "10de:2504",
            "compute_capability": "8.6",
            "sm_count": 64,
            "total_memory_bytes": 12_884_901_888,
            "vbios_version": "REFERENCE_VBIOS_VERSION",
            "ecc_mode": "DISABLED",
            "mig_mode": "NOT_SUPPORTED",
            "locked_clock_policy": "DEFAULT_UNCHANGED",
            "power_limit_policy": "DEFAULT_UNCHANGED",
            "visible_device_count": 1,
            "selected_device_index": 0,
            "selected_device_binding": {
                "scheduler_assignment_digest": _sha(f"{role}-scheduler-assignment"),
                "cuda_visible_devices_digest": _sha(f"{role}-cuda-visible-devices"),
                "runtime_selected_device_digest": _sha(f"{role}-runtime-device"),
                "pci_device_digest": _sha(f"{role}-pci-device"),
                "compute_capability": "8.6",
                "binding_consistent": True,
                "capture_pid_matches_workload_pid": True,
            },
        },
        "thread_environment": {
            **static,
            "CUDA_VISIBLE_DEVICES": "0",
            "LD_LIBRARY_PATH": "EMPTY_OR_LOCKED_RUNTIME_LIBRARY_ROOTS_VERIFIED",
            "LD_PRELOAD": "",
            "PATH": "LOCKED_EXECUTABLE_ROOTS_VERIFIED",
            "PYTHONHASHSEED": "246813579",
            "PYTHONPATH": "REPO_SRC_ONLY_VERIFIED",
        },
        "process_runtime": {
            "prelaunch_environment_attested": True,
            "data_loader_num_workers": 0,
            "distributed_training_enabled": False,
            "sys_path_set_sha256": _sha("sys-path-set"),
            "working_directory_logical_binding": "DEPLOYED_COMMIT_ROOT_VERIFIED",
            "environment_allowlist_sha256": _sha("environment-allowlist"),
        },
        "native_runtime": {
            "blas_probe_passed": True,
            "all_threadpools_single_thread": True,
            "threadpool_record_set_sha256": _sha("threadpool-record-set"),
            "loaded_blas_library_set_sha256": _sha("loaded-blas-library-set"),
            "cpu_affinity_set_sha256": _sha("cpu-affinity-set"),
            "numa_topology_sha256": _sha("numa-topology"),
            "cpu_numeric_execution_class_sha256": _sha("cpu-numeric-execution-class"),
            "numpy_cpu_dispatch_sha256": _sha("numpy-cpu-dispatch"),
            "blas_runtime_dispatch_sha256": _sha("blas-runtime-dispatch"),
        },
        "torch_runtime": {
            "torch_version": "2.6.0+cu118",
            "torch_version_cuda": "11.8",
            "default_dtype": "torch.float64",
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
            "cudnn_version": 90100,
            "cuda_available": True,
            "compiled_arch_list": ["sm_75", "sm_80", "sm_86"],
        },
        "source_runtime": {
            "commit": "a" * 40,
            "tree_sha256": _sha("source-tree"),
            "clean": True,
            "pyproject_sha256": verifier.EXPECTED_PYPROJECT_SHA256,
        },
        "canary": {
            "same_host_repeat_bitwise_checkpoint_equal": True,
            "same_host_repeat_bitwise_prediction_equal": True,
            "checkpoint_sha256": _sha("checkpoint"),
            "prediction_sha256": _sha("prediction"),
            "canary_spec_sha256": _sha("canary-spec"),
            "seed_assignment_sha256": _sha("seed-assignment"),
        },
    }


def test_exact_historical_draft_passes_only_against_immutable_bound_project_bytes() -> None:
    lock, raw = _lock()
    current_pyproject_raw = (ROOT / "pyproject.toml").read_bytes()
    assert verifier.sha256_bytes(raw) == verifier.EXPECTED_LOCK_SHA256
    assert (
        verifier.sha256_bytes(HISTORICAL_PYPROJECT_PATH.read_bytes())
        == verifier.EXPECTED_HISTORICAL_PYPROJECT_SHA256
    )
    assert len(current_pyproject_raw) == verifier.EXPECTED_CURRENT_PYPROJECT_BYTE_COUNT
    assert (
        verifier.sha256_bytes(current_pyproject_raw)
        == verifier.EXPECTED_CURRENT_PYPROJECT_SHA256
    )
    assert lock["status"] == "DRAFT_NOT_PROVISIONED"
    assert lock["formal_eligible"] is False
    assert lock["research_execution_authorized"] is False
    assert lock["scope"]["remote_provisioning_performed_for_this_lock"] is False
    assert lock["admission"]["decision"] == "HOLD"
    assert lock["admission"]["formal_eligible"] is False


def test_candidate_wheel_closure_is_complete_unique_and_hash_pinned() -> None:
    lock, _ = _lock()
    closure = lock["wheel_closure"]
    records = closure["wheel_records"]
    assert len(records) == closure["record_count"] == 34
    assert [record["name"] for record in records] == sorted(verifier.EXPECTED_VERSIONS)
    assert len({record["filename"] for record in records}) == 34
    assert all(record["filename"].endswith(".whl") for record in records)
    assert all(verifier.SHA256_RE.fullmatch(record["sha256"]) for record in records)
    assert {"ruamel-yaml", "ruamel-yaml-clib"}.isdisjoint(record["name"] for record in records)
    torch = next(record for record in records if record["name"] == "torch")
    assert torch == {
        "name": "torch",
        "version": "2.6.0+cu118",
        "filename": "torch-2.6.0+cu118-cp311-cp311-linux_x86_64.whl",
        "sha256": "3e73419aab6dbcd888a3cc6a00d1f52f5950d918d7289ea6aeae751346613edc",
        "source_registry": "PYTORCH_CU118",
    }


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        (None, "status", "FINAL"),
        (None, "formal_eligible", True),
        (None, "research_execution_authorized", True),
        ("admission", "decision", "PASS"),
        ("admission", "formal_eligible", True),
        ("wheel_closure", "dependency_resolution_host_verified", True),
        ("project_binding", "implementation_source_commit", "a" * 40),
        ("driver_and_gpu_policy", "expected_exact_driver_version", "550.54.15"),
    ],
)
def test_draft_semantics_cannot_be_promoted_or_backfilled_in_place(
    section: str | None, field: str, value: Any
) -> None:
    lock, _ = _lock()
    candidate = copy.deepcopy(lock)
    target = candidate if section is None else candidate[section]
    target[field] = value
    with pytest.raises(verifier.PinnGpuLockError):
        verifier.validate_lock_object(candidate)


def test_raw_byte_tampering_and_current_project_use_fail_closed() -> None:
    _, raw = _lock()
    changed = raw.replace(b'"HOLD"', b'"PASS"', 1)
    with pytest.raises(verifier.PinnGpuLockError, match="raw-byte SHA-256"):
        verifier.validate_historical_lock_bytes(
            changed,
            historical_pyproject_raw=HISTORICAL_PYPROJECT_PATH.read_bytes(),
        )
    with pytest.raises(verifier.PinnGpuLockSupersededError) as captured:
        verifier.validate_lock_bytes(raw, pyproject_raw=(ROOT / "pyproject.toml").read_bytes())
    assert list(captured.value.reason_codes) == verifier.SUPERSESSION_REASON_CODES
    with pytest.raises(verifier.PinnGpuLockError, match="not covered"):
        verifier.validate_lock_bytes(raw, pyproject_raw=b"different project dependencies\n")


def test_supersession_record_is_canonical_and_fails_closed_on_tampering() -> None:
    raw = SUPERSESSION_PATH.read_bytes()
    record = verifier.validate_supersession_bytes(raw)
    assert verifier.sha256_bytes(raw) == verifier.EXPECTED_SUPERSESSION_SHA256
    assert record["supersession_effect"] == {
        "current_project_applicable": False,
        "historical_bytes_remain_verifiable": True,
        "in_place_upgrade_allowed": False,
        "successor_candidate_formally_admitted": False,
    }
    assert record["reason_codes"] == verifier.SUPERSESSION_REASON_CODES
    assert record["prior_supersession_record"] == {
        "byte_count": verifier.EXPECTED_PRIOR_SUPERSESSION_BYTE_COUNT,
        "raw_sha256": verifier.EXPECTED_PRIOR_SUPERSESSION_SHA256,
        "record_id": "pinn-gpu-runtime-v0.1-supersession-2026-08-29",
        "schema_version": "PINN_GPU_RUNTIME_LOCK_SUPERSESSION-v0.1",
        "source_git_blob": "ea4a7ce281dade49bf3e5485ecbe566052d4b358",
        "source_git_commit": "aeb28bf50ef9442f23ef61bc23b295fc2d3cc88b",
    }
    assert record["prior_current_project_transition"] == {
        "change_type": "MOVED_RUAMEL_YAML_FROM_DEV_EXTRA_TO_BASE_RUNTIME_DEPENDENCIES",
        "changed_dependency": "ruamel.yaml>=0.18.16,<0.19",
        "current_pyproject_raw_sha256": verifier.EXPECTED_PRIOR_CURRENT_PYPROJECT_SHA256,
        "current_pyproject_relative_path": "pyproject.toml",
        "current_pyproject_size_bytes": verifier.EXPECTED_PRIOR_CURRENT_PYPROJECT_BYTE_COUNT,
    }
    assert record["current_project_transition"] == {
        "change_type": (
            "ADDED_CRYPTOGRAPHY_BASE_RUNTIME_DEPENDENCY_AND_UPDATED_PROJECT_DESCRIPTION"
        ),
        "changed_dependency": "cryptography>=46.0,<47",
        "current_pyproject_raw_sha256": verifier.EXPECTED_CURRENT_PYPROJECT_SHA256,
        "current_pyproject_relative_path": "pyproject.toml",
        "current_pyproject_size_bytes": verifier.EXPECTED_CURRENT_PYPROJECT_BYTE_COUNT,
        "prior_current_pyproject_raw_sha256": (
            verifier.EXPECTED_PRIOR_CURRENT_PYPROJECT_SHA256
        ),
        "prior_current_pyproject_size_bytes": (
            verifier.EXPECTED_PRIOR_CURRENT_PYPROJECT_BYTE_COUNT
        ),
    }
    assert record["successor_candidate"] == {
        "artifact_count": verifier.EXPECTED_SUCCESSOR_ARTIFACT_COUNT,
        "byte_count": verifier.EXPECTED_SUCCESSOR_BYTE_COUNT,
        "distribution_count": verifier.EXPECTED_SUCCESSOR_DISTRIBUTION_COUNT,
        "formal_eligible": False,
        "lock_id": verifier.EXPECTED_SUCCESSOR_LOCK_ID,
        "raw_sha256": verifier.EXPECTED_SUCCESSOR_SHA256,
        "relative_path": verifier.SUCCESSOR_RELATIVE_PATH.as_posix(),
        "research_execution_authorized": False,
        "schema_version": verifier.EXPECTED_SUCCESSOR_SCHEMA_VERSION,
        "status": "DRAFT_BYTES_FROZEN_NOT_STAGED",
    }
    with pytest.raises(verifier.PinnGpuLockError, match="supersession raw-byte SHA-256"):
        verifier.validate_supersession_bytes(raw.replace(b"ACTIVE", b"INACTV", 1))


def test_lock_contains_no_private_endpoint_or_concrete_machine_identifier() -> None:
    raw = LOCK_PATH.read_text(encoding="utf-8").lower()
    forbidden = (
        "ssh ",
        "password",
        "known_hosts",
        "strict-host-key",
        "http://",
        "https://",
        "@",
    )
    assert all(token not in raw for token in forbidden)
    lock, _ = _lock()
    driver = lock["driver_and_gpu_policy"]
    assert driver["gpu1_observation"] is None
    assert driver["gpu2_observation"] is None


def test_validator_is_standard_library_read_only_and_has_no_runtime_probe_imports() -> None:
    tree = ast.parse(SCRIPT_PATH.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported.isdisjoint({"torch", "numpy", "subprocess", "socket", "requests", "urllib"})
    source = SCRIPT_PATH.read_text(encoding="utf-8")
    assert "write_bytes(" not in source
    assert "write_text(" not in source


def test_cli_rejects_superseded_lock_for_current_project_by_default() -> None:
    completed = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--repo", str(ROOT)],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert completed.returncode == 3
    result = json.loads(completed.stdout)
    assert result == {
        "current_project_applicable": False,
        "formal_eligible": False,
        "historical_bytes_remain_verifiable": True,
        "lock_sha256": verifier.EXPECTED_LOCK_SHA256,
        "reason_codes": verifier.SUPERSESSION_REASON_CODES,
        "research_execution_authorized": False,
        "status": "SUPERSEDED_HISTORICAL_LOCK",
        "successor_candidate_formally_admitted": False,
        "supersession_sha256": verifier.EXPECTED_SUPERSESSION_SHA256,
        "validation": "REJECT_CURRENT_SUPERSEDED",
    }
    assert completed.stderr == ""


def test_cli_explicit_historical_bytes_only_mode_passes_without_current_claim() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--repo",
            str(ROOT),
            "--historical-bytes-only",
        ],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert json.loads(completed.stdout) == {
        "current_project_applicable": False,
        "formal_eligible": False,
        "historical_project_sha256": verifier.EXPECTED_HISTORICAL_PYPROJECT_SHA256,
        "lock_sha256": verifier.EXPECTED_LOCK_SHA256,
        "record_count": 34,
        "research_execution_authorized": False,
        "status": "HISTORICAL_BYTES_VERIFIED_SUPERSEDED",
        "supersession_sha256": verifier.EXPECTED_SUPERSESSION_SHA256,
        "validation": "PASS_HISTORICAL_BYTES_ONLY",
    }


def test_matching_mock_observations_are_only_diagnostic_candidates() -> None:
    lock, _ = _lock()
    result = verifier.evaluate_observation_pair(
        lock,
        [_observation("GPU1", lock), _observation("GPU2", lock)],
    )
    assert result["receipt_structurally_equivalent"] is True
    assert result["diagnostic_equivalent"] is False
    assert result["classification"] == "STRUCTURAL_RECEIPT_EQUIVALENT_CANDIDATE_NOT_ATTESTED"
    assert result["structural_reason_codes"] == []
    assert result["diagnostic_reason_codes"] == [
        "TRUSTED_COLLECTOR_RAW_MANIFEST_REPLAY_NOT_IMPLEMENTED"
    ]
    assert result["current_project_applicable"] is False
    assert result["historical_bytes_only"] is True
    assert result["superseded_reason_codes"] == verifier.SUPERSESSION_REASON_CODES
    assert result["formal_eligible"] is False
    assert "HISTORICAL_LOCK_SUPERSEDED_FOR_CURRENT_PROJECT" in result["formal_blockers"]
    assert "DRAFT_LOCK_CANNOT_BE_PROMOTED_BY_DIAGNOSTIC_EVIDENCE" in result["formal_blockers"]


@pytest.mark.parametrize(
    ("path", "value", "reason"),
    [
        (("gpu_runtime", "sm_count"), 72, "CROSS_HOST_GPU_HARDWARE_CLASS_MISMATCH"),
        (("driver_runtime", "version"), "535.104.05", "CROSS_HOST_DRIVER_RUNTIME_MISMATCH"),
        (
            ("software_runtime", "loaded_shared_object_set_sha256"),
            _sha("other-loaded-set"),
            "CROSS_HOST_SOFTWARE_RUNTIME_MISMATCH",
        ),
        (
            ("canary", "prediction_sha256"),
            _sha("other-prediction"),
            "CROSS_HOST_SAME_SEED_CANARY_MISMATCH",
        ),
    ],
)
def test_machine_runtime_or_output_difference_forbids_identical_replicate_label(
    path: tuple[str, str], value: Any, reason: str
) -> None:
    lock, _ = _lock()
    gpu1 = _observation("GPU1", lock)
    gpu2 = _observation("GPU2", lock)
    gpu2[path[0]][path[1]] = value
    result = verifier.evaluate_observation_pair(lock, [gpu1, gpu2])
    assert result["receipt_structurally_equivalent"] is False
    assert result["diagnostic_equivalent"] is False
    assert result["classification"] == "NOT_IDENTICAL_REPLICATE_REQUIRES_SENSITIVITY_ANALYSIS"
    assert reason in result["diagnostic_reason_codes"]
    assert result["formal_eligible"] is False


def test_local_policy_and_same_host_canary_failures_are_explicit() -> None:
    lock, _ = _lock()
    gpu1 = _observation("GPU1", lock)
    gpu2 = _observation("GPU2", lock)
    gpu1["thread_environment"]["OMP_NUM_THREADS"] = "8"
    gpu2["canary"]["same_host_repeat_bitwise_checkpoint_equal"] = False
    result = verifier.evaluate_observation_pair(lock, [gpu1, gpu2])
    assert "GPU1_THREAD_ENVIRONMENT_OMP_NUM_THREADS_MISMATCH" in result["diagnostic_reason_codes"]
    assert "GPU2_SAME_HOST_CHECKPOINT_CANARY_FAILED" in result["diagnostic_reason_codes"]
    assert result["formal_eligible"] is False


def test_observation_values_are_not_echoed_by_pair_evaluator() -> None:
    lock, _ = _lock()
    gpu1 = _observation("GPU1", lock)
    gpu2 = _observation("GPU2", lock)
    private_marker = "PRIVATE_DEVICE_MARKER_MUST_NOT_BE_RETAINED"
    gpu2["gpu_runtime"]["selected_device_binding"]["pci_device_digest"] = _sha(private_marker)
    rendered = json.dumps(verifier.evaluate_observation_pair(lock, [gpu1, gpu2]))
    assert private_marker not in rendered
    assert gpu2["gpu_runtime"]["selected_device_binding"]["pci_device_digest"] not in rendered


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("scope", "submission_material", True),
        ("candidate_resolution", "project_extra", "dev"),
        ("target_platform", "interpreter_observation_status", "OBSERVED"),
        ("driver_and_gpu_policy", "cuda_driver_api_canary_success_required", False),
        ("process_environment_policy", "prelaunch_environment_attestation_required", False),
        ("canary_policy", "same_host_repeats_per_role", True),
    ],
)
def test_direct_object_api_rejects_unfrozen_or_type_confused_lock_fields(
    section: str, field: str, value: Any
) -> None:
    lock, _ = _lock()
    candidate = copy.deepcopy(lock)
    candidate[section][field] = value
    with pytest.raises(verifier.PinnGpuLockError):
        verifier.validate_lock_object(candidate)


@pytest.mark.parametrize(
    ("section", "field", "value", "reason"),
    [
        (
            "driver_runtime",
            "cuda_driver_api_canary_passed",
            False,
            "GPU2_CUDA_DRIVER_API_CANARY_FAILED",
        ),
        (
            "gpu_runtime",
            "visible_device_count",
            True,
            "GPU2_SELECTED_GPU_BINDING_MISMATCH",
        ),
        (
            "gpu_runtime",
            "selected_device_index",
            False,
            "GPU2_SELECTED_GPU_BINDING_MISMATCH",
        ),
        (
            "thread_environment",
            "CUDA_VISIBLE_DEVICES",
            "-1",
            "GPU2_CUDA_VISIBLE_DEVICES_NOT_SINGLE_TOKEN",
        ),
        (
            "thread_environment",
            "CUDA_VISIBLE_DEVICES",
            "99999",
            "GPU2_CUDA_VISIBLE_DEVICES_NOT_SINGLE_TOKEN",
        ),
        (
            "torch_runtime",
            "cudnn_version",
            True,
            "GPU2_CUDNN_VERSION_UNOBSERVED",
        ),
        (
            "native_runtime",
            "all_threadpools_single_thread",
            False,
            "GPU2_ACTUAL_THREADPOOL_POLICY_MISMATCH",
        ),
        (
            "process_runtime",
            "prelaunch_environment_attested",
            False,
            "GPU2_PRELAUNCH_ENVIRONMENT_NOT_ATTESTED",
        ),
    ],
)
def test_false_success_flags_and_bool_as_int_values_cannot_pass_diagnostic_equivalence(
    section: str, field: str, value: Any, reason: str
) -> None:
    lock, _ = _lock()
    gpu1 = _observation("GPU1", lock)
    gpu2 = _observation("GPU2", lock)
    gpu2[section][field] = value
    result = verifier.evaluate_observation_pair(lock, [gpu1, gpu2])
    assert result["receipt_structurally_equivalent"] is False
    assert result["diagnostic_equivalent"] is False
    assert reason in result["diagnostic_reason_codes"]
    assert result["formal_eligible"] is False


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("driver_runtime", "cuda_driver_api_version", -1),
        ("driver_runtime", "cuda_driver_api_version", 1),
        ("gpu_runtime", "gpu_model", None),
        ("gpu_runtime", "gpu_model", "x"),
        ("gpu_runtime", "pci_device_id", None),
        ("gpu_runtime", "compute_capability", None),
        ("gpu_runtime", "sm_count", None),
        ("gpu_runtime", "total_memory_bytes", None),
        ("operating_system_runtime", "kernel_release", "x"),
        ("software_runtime", "loaded_shared_object_set_sha256", "0" * 64),
    ],
)
def test_impossible_or_placeholder_runtime_values_are_schema_errors(
    section: str, field: str, value: Any
) -> None:
    lock, _ = _lock()
    gpu1 = _observation("GPU1", lock)
    gpu2 = _observation("GPU2", lock)
    gpu2[section][field] = value
    with pytest.raises(verifier.PinnGpuLockError):
        verifier.evaluate_observation_pair(lock, [gpu1, gpu2])


def test_selected_device_components_and_compiled_architecture_are_required() -> None:
    lock, _ = _lock()
    gpu1 = _observation("GPU1", lock)
    gpu2 = _observation("GPU2", lock)
    gpu2["gpu_runtime"]["selected_device_binding"]["binding_consistent"] = False
    gpu2["torch_runtime"]["compiled_arch_list"] = ["sm_75", "sm_80"]
    result = verifier.evaluate_observation_pair(lock, [gpu1, gpu2])
    assert "GPU2_SELECTED_GPU_BINDING_MISMATCH" in result["diagnostic_reason_codes"]
    assert "GPU2_TORCH_COMPILED_ARCHITECTURE_UNSUPPORTED" in result["diagnostic_reason_codes"]
