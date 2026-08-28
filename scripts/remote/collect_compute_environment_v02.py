"""Fail-closed compute admission evidence for urban-traffic workloads.

Version 0.1 remains a diagnostic inventory.  This module adds a separate
in-process evidence path: only :func:`collect_in_process_receipt` can emit
``IN_PROCESS_FORMAL`` collection-mode evidence, and it verifies that
collection still occurs in the process that created the context.  This mode
is not a formal-admission decision.  The command line is always diagnostic.

Receipt self-hashes detect accidental or unsynchronised byte changes.  They
are explicitly not remote-host signatures or proof against a party able to
rewrite an entire receipt.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib
import io
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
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
        hash_records,
        load_json_bytes,
        load_json_file,
        nested_get,
        require_exact_keys,
        require_identifier,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - direct-path CLI smoke coverage
    import collect_compute_environment_v01 as inventory
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        file_sha256,
        hash_records,
        load_json_bytes,
        load_json_file,
        nested_get,
        require_exact_keys,
        require_identifier,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )


DEFAULT_CONTRACT = Path("configs/environments/compute_runtime_contract_v0.2.json")
EXPECTED_CONTRACT_SHA256 = "9176dcd36526e6a6193952e9754f4a6e8d1581374e3c04f07b57999fa90d3f24"
SELF_HASH_SEMANTICS = "INTEGRITY_CHECK_NOT_REMOTE_SIGNATURE"
DIAGNOSTIC_MODE = "OUT_OF_PROCESS_DIAGNOSTIC"
FORMAL_MODE = "IN_PROCESS_FORMAL"
DIAGNOSTIC_API = "STANDALONE_CLI_OR_DIAGNOSTIC_API"
FORMAL_API = "IMPORTABLE_IN_PROCESS_API"
GIT_COMMIT_RE = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?\Z")
NONCE_RE = re.compile(r"[0-9a-f]{64}\Z")

EXPECTED_EVIDENCE_POLICY = {
    "cli_evidence_mode": DIAGNOSTIC_MODE,
    "formal_collection_api": FORMAL_API,
    "formal_evidence_mode": FORMAL_MODE,
    "formal_requires_context_pid_equal_collector_pid": True,
    "out_of_process_formal_eligibility": False,
    "self_hash_semantics": SELF_HASH_SEMANTICS,
}
EXPECTED_SOURCE_POLICY = {
    "accepted_formal_source_mode": "CLEAN_GIT_EXACT_PREREGISTERED_COMMIT",
    "deployment_manifest_admission_implemented": False,
    "formal_requires_clean_worktree": True,
    "formal_requires_exact_preregistered_commit": True,
    "formal_requires_git_repository": True,
    "git_snapshot_before_after_required": True,
    "git_source_manifest_algorithm": "SHA256_GIT_LS_TREE_R_FULL_TREE_Z_V1",
    "git_tree_must_use_observed_commit_not_head_symbol": True,
}
EXPECTED_PAIR_POLICY = {
    "formal_admission_from_raw_replay": False,
    "internal_consistency_only": True,
    "post_exit_code_required": 0,
    "post_result_manifest_sha256_required": True,
    "raw_receipt_replay_required": True,
    "required_equal_bindings": [
        "run_id",
        "workload_id",
        "workload_spec_sha256",
        "source_identity",
        "process_nonce",
        "context_pid",
        "collector_pid",
        "profile",
        "host_identifier_sha256",
        "scheduler_job_id",
    ],
    "standalone_pair_artifact_sufficient": False,
    "strict_monotonic_order": True,
    "trusted_launcher_admission_implemented": False,
    "trusted_launcher_attestation_required": True,
}
EXPECTED_NUMERIC_ENVIRONMENT_POLICY = {
    "accepted_cublas_workspace_config": [":16:8", ":4096:8"],
    "accepted_dynamic_disabled_values": ["0", "FALSE"],
    "actual_threadpool_readback_required": True,
    "all_thread_environment_values_required": True,
    "blas_loaded_library_readback_required": True,
    "blas_probe_matrix_multiplication_required": True,
    "cpu_cuda_visible_devices_exact_value": "",
    "cpu_affinity_readback_required": True,
    "cpu_identity_readback_required": True,
    "dynamic_threading_environment_variables": ["MKL_DYNAMIC", "OMP_DYNAMIC"],
    "dynamic_threading_forbidden": True,
    "fixed_thread_count_environment_variables": [
        "BLIS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
    ],
    "gpu_cuda_visible_devices_pattern": "[A-Za-z0-9_.:-]+",
    "gpu_selected_device_runtime_binding_required": True,
    "numa_topology_readback_required": True,
    "omp_num_threads_required": True,
    "pythonhashseed_maximum": 4294967295,
    "pythonhashseed_prelaunch_attestation_implemented": False,
    "pythonhashseed_required_before_launch": True,
    "required_thread_count_value": "1",
}
EXPECTED_RUNTIME_IMPORT_FAILURE_POLICY = {
    "actual_import_readback_required": True,
    "error_message_sha256_only": True,
    "formal_ineligible_on_probe_exception": True,
    "raw_exception_message_forbidden": True,
}
EXPECTED_SOFTWARE_RUNTIME_SEMANTIC_BINDING_POLICY = {
    "formal_admission_implemented": False,
    "reason_code": "SOFTWARE_RUNTIME_SEMANTIC_BINDING_UNIMPLEMENTED",
    "required_bindings": [
        "DYNAMIC_DEPENDENCY_CLOSURE_TO_LOCK",
        "PYTHON_EXECUTABLE_TO_LOCK",
        "SUMOLIB_ACTUAL_IMPORT_TREE_TO_LOCK",
        "TRACI_ACTUAL_IMPORT_TREE_TO_LOCK",
    ],
    "single_read_lock_bytes_required": True,
}
EXPECTED_TRUSTED_LAUNCHER_POLICY = {
    "attestation_implemented": False,
    "formal_admission_without_attestation": False,
    "reason_code": "TRUSTED_LAUNCHER_ATTESTATION_UNAVAILABLE",
    "result_artifact_replay_required": True,
    "workload_process_start_binding_required": True,
}
EXPECTED_SUMO_RUNTIME_POLICY = {
    "accepted_binary_sha256": ["19a464e239897f301436ede0a8a26ce5b84b6445d1fefb416625cf2f7d3adb85"],
    "accepted_first_line_formats": [
        "Eclipse SUMO sumo {SEMVER}",
        "Eclipse SUMO sumo Version {SEMVER}",
    ],
    "accepted_full_output_sha256": [
        "797402cabec10cb7358bd9d97881e6ec86756757b11a8f81d02c1407af79ba1f"
    ],
    "accepted_versions": ["1.25.0"],
    "additional_sumo_headers_forbidden": True,
    "binary_sha256_required": True,
    "full_output_sha256_required": True,
    "traci_origin_sha256_required": True,
    "unambiguous_three_component_semver_required": True,
}
EXPECTED_CPU_PROFILE = {
    "accepted_complete_locks": [
        {
            "document_status_field": "status",
            "relative_path": "configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml",
            "required_document_status": "FINAL",
            "sha256": "ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb",
        }
    ],
    "accelerator_policy": "CPU_ONLY",
    "amp_allowed": False,
    "complete_lock_policy": (
        "EXACT_PATH_SHA_AND_FINAL_DOCUMENT_STATUS_OR_TRUSTED_RUNTIME_CONTAINER"
    ),
    "container_policy": "TRUSTED_RUNTIME_READBACK_ONLY_NO_CALLER_ASSERTION",
    "deterministic_algorithms_required": True,
    "required_capabilities": [
        "BLAS_RUNTIME",
        "PYTHON",
        "SOFTWARE_IDENTITY",
        "SUMO",
        "THREAD_CONTROL",
    ],
    "tf32_allowed": False,
}
EXPECTED_GPU_PROFILE = {
    "accepted_complete_locks": [],
    "accelerator_policy": "SINGLE_CUDA_DEVICE",
    "amp_allowed": False,
    "complete_lock_policy": (
        "EXACT_PATH_SHA_AND_FINAL_DOCUMENT_STATUS_OR_TRUSTED_RUNTIME_CONTAINER"
    ),
    "container_policy": "TRUSTED_RUNTIME_READBACK_ONLY_NO_CALLER_ASSERTION",
    "deterministic_algorithms_required": True,
    "required_capabilities": [
        "BLAS_RUNTIME",
        "CUDA_GPU",
        "PYTHON",
        "SELECTED_GPU_BINDING",
        "SOFTWARE_IDENTITY",
        "SUMO",
        "THREAD_CONTROL",
        "TORCH",
    ],
    "tf32_allowed": False,
}
EXPECTED_STABLE_SECTIONS = [
    "blas_runtime",
    "cpu",
    "gpu",
    "numa",
    "operating_system",
    "process_affinity",
    "python_runtime",
    "software_identity",
    "sumo_runtime",
    "thread_environment",
    "threadpool_runtime",
    "torch_runtime",
]
EXPECTED_VOLATILE_SECTIONS = ["cpu_load", "disk", "gpu_load", "memory"]
EXPECTED_THREAD_ALLOWLIST = [
    "BLIS_NUM_THREADS",
    "CUBLAS_WORKSPACE_CONFIG",
    "CUDA_VISIBLE_DEVICES",
    "MKL_DYNAMIC",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "OMP_DYNAMIC",
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "PYTHONHASHSEED",
    "VECLIB_MAXIMUM_THREADS",
]
EXPECTED_SENSITIVITY_RULES = {
    "full_runtime_fields": [
        "python_runtime.abi_tag",
        "python_runtime.implementation",
        "python_runtime.major_minor",
        "sumo_runtime.binary_sha256",
        "sumo_runtime.traci_origin_file_sha256",
        "sumo_runtime.version",
    ],
    "hardware_fields": [
        "cpu.identity_sha256",
        "gpu.identity_sha256",
        "numa.topology_sha256",
    ],
    "software_runtime_fields": [
        "blas_runtime.loaded_library_set_sha256",
        "python_runtime.executable_sha256",
        "software_identity.lock_set_sha256",
        "torch_runtime.build_fingerprint_sha256",
    ],
}


@dataclass(frozen=True)
class FormalEvidenceContext:
    """Opaque run binding created in the workload process before ``ENV_PRE``."""

    repo: Path
    contract_path: Path
    contract_sha256: str
    profile: str
    host_alias: str
    scheduler_job_id: str | None
    run_id: str
    workload_id: str
    workload_spec_sha256: str
    preregistered_source_commit: str
    process_nonce: str
    context_pid: int
    created_monotonic_ns: int
    numeric_configuration_failure: tuple[str, str] | None


def _validate_contract(contract: dict[str, Any], contract_raw: bytes) -> None:
    """Require the one authoritative v0.2 contract, including exact raw bytes."""

    if sha256_bytes(contract_raw) != EXPECTED_CONTRACT_SHA256:
        raise ComputeAuditError("compute runtime contract raw-byte hash is not authoritative v0.2")
    require_exact_keys(
        contract,
        {
            "contract_id",
            "evidence_policy",
            "numeric_environment_policy",
            "pair_policy",
            "pair_schema_version",
            "phases",
            "profiles",
            "receipt_schema_version",
            "required_stable_sections",
            "required_volatile_sections",
            "runtime_import_failure_policy",
            "runtime_sensitivity_rules",
            "schema_version",
            "software_runtime_semantic_binding_policy",
            "source_policy",
            "sumo_runtime_policy",
            "thread_environment_allowlist",
            "trusted_launcher_policy",
        },
        name="compute runtime contract v0.2",
    )
    scalar_expectations = {
        "contract_id": "urban-traffic-compute-runtime-formal-admission-v0.2",
        "pair_schema_version": "COMPUTE_ENVIRONMENT_PAIR-v0.2",
        "receipt_schema_version": "COMPUTE_ENVIRONMENT_RECEIPT-v0.2",
        "schema_version": "COMPUTE_RUNTIME_CONTRACT-v0.2",
    }
    for field, expected in scalar_expectations.items():
        if contract[field] != expected:
            raise ComputeAuditError(f"compute runtime contract field {field} was weakened")
    if contract["phases"] != ["ENV_PRE", "ENV_POST"]:
        raise ComputeAuditError("compute runtime phases differ from authoritative v0.2")
    if contract["evidence_policy"] != EXPECTED_EVIDENCE_POLICY:
        raise ComputeAuditError("formal/diagnostic evidence semantics differ from v0.2")
    if contract["source_policy"] != EXPECTED_SOURCE_POLICY:
        raise ComputeAuditError("formal source-admission semantics differ from v0.2")
    if contract["pair_policy"] != EXPECTED_PAIR_POLICY:
        raise ComputeAuditError("raw-replay pair semantics differ from v0.2")
    if contract["numeric_environment_policy"] != EXPECTED_NUMERIC_ENVIRONMENT_POLICY:
        raise ComputeAuditError("numeric runtime readback policy differs from v0.2")
    if contract["runtime_import_failure_policy"] != EXPECTED_RUNTIME_IMPORT_FAILURE_POLICY:
        raise ComputeAuditError("runtime import-failure policy differs from v0.2")
    if (
        contract["software_runtime_semantic_binding_policy"]
        != EXPECTED_SOFTWARE_RUNTIME_SEMANTIC_BINDING_POLICY
    ):
        raise ComputeAuditError("software runtime semantic-binding policy differs from v0.2")
    if contract["trusted_launcher_policy"] != EXPECTED_TRUSTED_LAUNCHER_POLICY:
        raise ComputeAuditError("trusted-launcher admission policy differs from v0.2")
    if contract["sumo_runtime_policy"] != EXPECTED_SUMO_RUNTIME_POLICY:
        raise ComputeAuditError("SUMO runtime identity policy differs from v0.2")
    if contract["profiles"] != {
        "STRICT_CPU_REF": EXPECTED_CPU_PROFILE,
        "STRICT_GPU_REF": EXPECTED_GPU_PROFILE,
    }:
        raise ComputeAuditError(
            "required capabilities, lock, determinism, TF32, or AMP policy differs from v0.2"
        )
    if contract["required_stable_sections"] != EXPECTED_STABLE_SECTIONS:
        raise ComputeAuditError("stable-section authority differs from v0.2")
    if contract["required_volatile_sections"] != EXPECTED_VOLATILE_SECTIONS:
        raise ComputeAuditError("volatile-section authority differs from v0.2")
    if contract["thread_environment_allowlist"] != EXPECTED_THREAD_ALLOWLIST:
        raise ComputeAuditError("thread-environment authority differs from v0.2")
    if contract["runtime_sensitivity_rules"] != EXPECTED_SENSITIVITY_RULES:
        raise ComputeAuditError("runtime-sensitivity authority differs from v0.2")


def load_authoritative_contract(path: Path = DEFAULT_CONTRACT) -> tuple[dict[str, Any], bytes]:
    contract, raw = load_json_file(
        path, name="compute runtime contract v0.2", require_canonical=False
    )
    _validate_contract(contract, raw)
    return contract, raw


def _git(command: Sequence[str], *, repo: Path) -> tuple[bool, bytes]:
    try:
        completed = subprocess.run(
            ["git", *command],
            cwd=repo,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=20,
            check=False,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return False, b""
    return completed.returncode == 0, completed.stdout


def _decode_git_commit(ok: bool, raw: bytes) -> str | None:
    value = raw.decode("ascii", errors="ignore").strip() if ok else None
    if type(value) is not str or GIT_COMMIT_RE.fullmatch(value) is None:
        return None
    return value


def _git_snapshot(repo: Path) -> dict[str, Any]:
    """Observe one internally sandwiched Git snapshot.

    The tree is addressed by the observed commit, never by the moving ``HEAD``
    symbol.  Re-reading HEAD and status closes the obvious mixed-snapshot path;
    a second snapshot around all runtime probes closes the wider collection
    interval.
    """

    head_before_ok, head_before_raw = _git(("rev-parse", "--verify", "HEAD"), repo=repo)
    commit_before = _decode_git_commit(head_before_ok, head_before_raw)
    status_before_ok, status_before_raw = _git(
        ("status", "--porcelain=v1", "--untracked-files=normal", "-z"), repo=repo
    )
    manifest_ok = False
    manifest_raw = b""
    if commit_before is not None:
        manifest_ok, manifest_raw = _git(
            ("ls-tree", "-r", "--full-tree", "-z", commit_before), repo=repo
        )
    head_after_ok, head_after_raw = _git(("rev-parse", "--verify", "HEAD"), repo=repo)
    commit_after = _decode_git_commit(head_after_ok, head_after_raw)
    status_after_ok, status_after_raw = _git(
        ("status", "--porcelain=v1", "--untracked-files=normal", "-z"), repo=repo
    )
    repository = commit_before is not None and commit_after is not None
    status_probe_ok = status_before_ok and status_after_ok
    probe_consistent = bool(
        repository
        and status_probe_ok
        and manifest_ok
        and commit_before == commit_after
        and status_before_raw == status_after_raw
    )
    return {
        "clean": bool(probe_consistent and not status_before_raw and not status_after_raw),
        "commit": commit_before,
        "probe_consistent": probe_consistent,
        "repository": repository,
        "status_porcelain_sha256": (sha256_bytes(status_before_raw) if status_before_ok else None),
        "status_probe_ok": status_probe_ok,
        "tree_manifest_sha256": sha256_bytes(manifest_raw) if manifest_ok else None,
    }


def _source_identity_from_snapshots(
    *,
    preregistered_source_commit: str,
    pre_snapshot: Mapping[str, Any],
    post_snapshot: Mapping[str, Any],
) -> dict[str, Any]:
    if GIT_COMMIT_RE.fullmatch(preregistered_source_commit) is None:
        raise ComputeAuditError("preregistered source commit must be lowercase full Git hex")
    snapshot_consistent = bool(
        pre_snapshot == post_snapshot
        and pre_snapshot["probe_consistent"]
        and post_snapshot["probe_consistent"]
    )
    return {
        "admission_kind": "CLEAN_GIT_EXACT_PREREGISTERED_COMMIT",
        "deployment_bundle_sha256": None,
        "git_clean": bool(snapshot_consistent and pre_snapshot["clean"] and post_snapshot["clean"]),
        "git_post_snapshot": dict(post_snapshot),
        "git_pre_snapshot": dict(pre_snapshot),
        "git_repository": bool(pre_snapshot["repository"] and post_snapshot["repository"]),
        "git_snapshot_consistent": snapshot_consistent,
        "git_status_probe_ok": bool(
            pre_snapshot["status_probe_ok"] and post_snapshot["status_probe_ok"]
        ),
        "git_tree_manifest_sha256": pre_snapshot["tree_manifest_sha256"],
        "preregistered_source_commit": preregistered_source_commit,
        "source_commit": pre_snapshot["commit"],
        "source_manifest_algorithm": "SHA256_GIT_LS_TREE_R_FULL_TREE_Z_V1",
    }


def _git_source_identity(repo: Path, preregistered_source_commit: str) -> dict[str, Any]:
    """Compatibility helper for one immediate sandwiched source observation."""

    pre = _git_snapshot(repo)
    post = _git_snapshot(repo)
    return _source_identity_from_snapshots(
        preregistered_source_commit=preregistered_source_commit,
        pre_snapshot=pre,
        post_snapshot=post,
    )


def _declared_lock_paths(contract: Mapping[str, Any]) -> list[str]:
    paths = {
        record["relative_path"]
        for profile in contract["profiles"].values()
        for record in profile["accepted_complete_locks"]
    }
    return sorted(paths)


def _read_declared_lock_once(repo: Path, relative_path: str) -> tuple[str | None, str | None, bool]:
    """Read declared lock bytes once and derive both digest and status from them."""

    current = repo
    for component in Path(relative_path).parts:
        current = current / component
        if current.is_symlink():
            return None, None, False
    try:
        resolved = current.resolve(strict=True)
        resolved.relative_to(repo.resolve(strict=True))
        raw = resolved.read_bytes()
    except (OSError, ValueError):
        return None, None, False
    digest = sha256_bytes(raw)
    try:
        document = load_json_bytes(
            raw,
            name=f"declared runtime lock {relative_path}",
            require_canonical=True,
        )
    except ComputeAuditError:
        return digest, None, False
    status = document.get("status")
    return digest, status if type(status) is str else None, type(status) is str


def _software_identity(
    source: Mapping[str, Any], lock_observations: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    records = [
        {"relative_path": record["relative_path"], "sha256": record["sha256"]}
        for record in lock_observations
        if record["sha256"] is not None
    ]
    git = {
        "clean": source["git_clean"],
        "commit": source["source_commit"],
        "repository": source["git_repository"],
        "status_probe_ok": source["git_status_probe_ok"],
    }
    return {
        "container_image_digest": "NOT_CALLER_DECLARABLE",
        "git": git,
        "lock_files": records,
        "lock_set_sha256": hash_records(records),
    }


def _lock_observations(repo: Path, contract: Mapping[str, Any]) -> list[dict[str, Any]]:
    observations = []
    for relative_path in _declared_lock_paths(contract):
        digest, status, parse_ok = _read_declared_lock_once(repo, relative_path)
        observations.append(
            {
                "document_status": status,
                "document_status_parse_ok": parse_ok,
                "relative_path": relative_path,
                "sha256": digest,
            }
        )
    return observations


def _trusted_container_observation() -> dict[str, Any]:
    # No portable trusted runtime API is implemented.  In particular, there is
    # deliberately no caller-provided digest option.
    return {"digest": None, "readback_method": "UNAVAILABLE", "trusted": False}


def _software_runtime_semantic_binding(contract: Mapping[str, Any]) -> dict[str, Any]:
    policy = contract["software_runtime_semantic_binding_policy"]
    return {
        "reason_codes": [policy["reason_code"]],
        "required_bindings": list(policy["required_bindings"]),
        "status": "UNIMPLEMENTED_FAIL_CLOSED",
    }


def _runtime_import_probes() -> tuple[dict[str, Any], dict[str, Any], list[dict[str, str]]]:
    failures: list[dict[str, str]] = []
    blas_stdout = io.StringIO()
    blas_stderr = io.StringIO()
    try:
        with contextlib.redirect_stdout(blas_stdout), contextlib.redirect_stderr(blas_stderr):
            blas = inventory._blas_runtime()
    except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        libraries: list[dict[str, Any]] = []
        blas = {
            "actual_loaded_library_probe_supported": False,
            "loaded_libraries": libraries,
            "loaded_library_set_sha256": hash_records(libraries),
            "numpy_available": False,
            "numpy_config_sha256": None,
            "probe_matrix_multiplication_completed": False,
        }
        failures.append(
            _sanitized_import_failure(
                "numpy", exc, side_output=blas_stdout.getvalue() + blas_stderr.getvalue()
            )
        )
    else:
        side_output = blas_stdout.getvalue() + blas_stderr.getvalue()
        if side_output:
            failures.append(_sanitized_side_output_failure("numpy", side_output))
    torch_stdout = io.StringIO()
    torch_stderr = io.StringIO()
    try:
        with contextlib.redirect_stdout(torch_stdout), contextlib.redirect_stderr(torch_stderr):
            torch = inventory._torch_runtime()
    except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        build = {
            "build_cuda_version": None,
            "cudnn_version": None,
            "nccl_version": None,
            "torch_git_version": None,
            "torch_version": None,
        }
        torch = {
            "amp_active": None,
            "available": False,
            **build,
            "build_fingerprint_sha256": sha256_value(build),
            "cuda_available": False,
            "cuda_device_count": 0,
            "cudnn_allow_tf32": None,
            "cudnn_benchmark": None,
            "cudnn_deterministic": None,
            "deterministic_algorithms": None,
            "deterministic_debug_mode": None,
            "matmul_allow_tf32": None,
        }
        failures.append(
            _sanitized_import_failure(
                "torch", exc, side_output=torch_stdout.getvalue() + torch_stderr.getvalue()
            )
        )
    else:
        side_output = torch_stdout.getvalue() + torch_stderr.getvalue()
        if side_output:
            failures.append(_sanitized_side_output_failure("torch", side_output))
    failures.sort(key=lambda record: record["module"])
    return blas, torch, failures


def _threadpool_runtime_v02() -> dict[str, Any]:
    """Read active native thread pools after the NumPy matrix probe.

    Environment variables are declarations, not runtime readback.  Formal
    evidence therefore also needs the active backend-reported thread counts.
    ``threadpoolctl`` absence or any incomplete library identity fails closed.
    """

    captured_stdout = io.StringIO()
    captured_stderr = io.StringIO()
    error_type = None
    error_message_sha256 = None
    module = None
    information: object = []
    try:
        with (
            contextlib.redirect_stdout(captured_stdout),
            contextlib.redirect_stderr(captured_stderr),
        ):
            module = importlib.import_module("threadpoolctl")
            information = module.threadpool_info()
    except (ImportError, OSError, RuntimeError, TypeError, ValueError, AttributeError) as exc:
        failure = _sanitized_import_failure(
            "threadpoolctl",
            exc,
            side_output=captured_stdout.getvalue() + captured_stderr.getvalue(),
        )
        error_type = failure["error_type"]
        error_message_sha256 = failure["error_message_sha256"]
    else:
        side_output = captured_stdout.getvalue() + captured_stderr.getvalue()
        if side_output:
            failure = _sanitized_side_output_failure("threadpoolctl", side_output)
            error_type = failure["error_type"]
            error_message_sha256 = failure["error_message_sha256"]

    module_path = None
    if module is not None:
        raw_module_path = getattr(module, "__file__", None)
        if type(raw_module_path) is str and raw_module_path:
            module_path = Path(raw_module_path).resolve()
    records: list[dict[str, Any]] = []
    malformed = type(information) is not list

    def optional_text(record: Mapping[str, Any], name: str) -> str | None:
        value = record.get(name)
        return None if value is None else str(value)[:1000]

    if type(information) is list:
        for item in information:
            if type(item) is not dict:
                malformed = True
                continue
            raw_path = item.get("filepath")
            library_path = Path(raw_path).resolve() if type(raw_path) is str and raw_path else None
            num_threads = item.get("num_threads")
            if type(num_threads) is not int or num_threads < 1:
                num_threads = None

            records.append(
                {
                    "architecture": optional_text(item, "architecture"),
                    "file_name": library_path.name if library_path is not None else None,
                    "file_sha256": (
                        file_sha256(library_path) if library_path is not None else None
                    ),
                    "internal_api": optional_text(item, "internal_api"),
                    "num_threads": num_threads,
                    "prefix": optional_text(item, "prefix"),
                    "threading_layer": optional_text(item, "threading_layer"),
                    "user_api": optional_text(item, "user_api"),
                    "version": optional_text(item, "version"),
                }
            )
    records.sort(key=canonical_json_bytes)
    if malformed and error_type is None:
        error_type = "MalformedThreadpoolReadback"
        error_message_sha256 = sha256_bytes(b"threadpool_info did not return a list of objects")
    probe_ok = bool(
        module is not None and error_type is None and type(information) is list and not malformed
    )
    return {
        "error_message_sha256": error_message_sha256,
        "error_type": error_type,
        "module_origin_file_sha256": (
            file_sha256(module_path) if module_path is not None else None
        ),
        "module_origin_path_sha256": (
            hashlib.sha256(str(module_path).encode("utf-8")).hexdigest()
            if module_path is not None
            else None
        ),
        "probe_ok": probe_ok,
        "records": records,
        "records_sha256": hash_records(records),
        "threadpoolctl_available": module is not None,
    }


SUMO_HEADER_RE = re.compile(r"Eclipse SUMO sumo(?: Version)? ([0-9]+\.[0-9]+\.[0-9]+)\Z")


def _parse_sumo_version_evidence(
    *,
    stdout: bytes,
    stderr: bytes,
    exit_code: int | None,
    binary_sha256: str | None,
    binary_path_sha256: str | None,
    failure_type: str | None,
) -> dict[str, Any]:
    reasons = []
    try:
        text = stdout.decode("utf-8")
    except UnicodeDecodeError:
        text = ""
        reasons.append("SUMO_VERSION_STDOUT_NOT_UTF8")
    nonempty_lines = [line.strip() for line in text.splitlines() if line.strip()]
    first_line = nonempty_lines[0] if nonempty_lines else None
    match = SUMO_HEADER_RE.fullmatch(first_line or "")
    header_count = sum(line.startswith("Eclipse SUMO sumo") for line in nonempty_lines)
    if exit_code != 0:
        reasons.append("SUMO_VERSION_EXIT_NONZERO_OR_UNOBSERVED")
    if stderr:
        reasons.append("SUMO_VERSION_STDERR_NONEMPTY")
    if match is None:
        reasons.append("SUMO_VERSION_FIRST_LINE_UNRECOGNIZED")
    if header_count != 1:
        reasons.append("SUMO_VERSION_HEADER_COUNT_NOT_ONE")
    if binary_sha256 is None:
        reasons.append("SUMO_BINARY_SHA256_UNOBSERVED")
    if binary_path_sha256 is None:
        reasons.append("SUMO_BINARY_PATH_HASH_UNOBSERVED")
    if failure_type is not None:
        reasons.append("SUMO_VERSION_PROBE_EXCEPTION")
    return {
        "binary_path_sha256": binary_path_sha256,
        "binary_sha256": binary_sha256,
        "exit_code": exit_code,
        "failure_type": failure_type,
        "first_line": first_line if match is not None else None,
        "parse_status": "OBSERVED_UNAMBIGUOUS" if not reasons else "UNOBSERVED_OR_AMBIGUOUS",
        "reason_codes": sorted(set(reasons)),
        "semantic_version": match.group(1) if match is not None else None,
        "stderr_empty": not stderr,
        "stderr_sha256": sha256_bytes(stderr),
        "stdout_sha256": sha256_bytes(stdout),
        "sumo_header_count": header_count,
    }


def _sumo_runtime_v02(
    repo: Path, python_runtime: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    executable_text = shutil.which("sumo")
    executable = Path(executable_text).resolve() if executable_text else None
    binary_sha256 = file_sha256(executable) if executable is not None else None
    binary_path_sha256 = (
        hashlib.sha256(str(executable).encode("utf-8")).hexdigest()
        if executable is not None
        else None
    )
    stdout = b""
    stderr = b""
    exit_code = None
    failure_type = None
    if executable is None:
        failure_type = "FileNotFoundError"
    else:
        try:
            completed = subprocess.run(
                [str(executable), "--version"],
                cwd=repo,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=20,
                check=False,
            )
            stdout = completed.stdout
            stderr = completed.stderr
            exit_code = completed.returncode
        except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
            failure_type = type(exc).__name__
    evidence = _parse_sumo_version_evidence(
        stdout=stdout,
        stderr=stderr,
        exit_code=exit_code,
        binary_sha256=binary_sha256,
        binary_path_sha256=binary_path_sha256,
        failure_type=failure_type,
    )
    imports = {record["module"]: record for record in python_runtime["imports"]}
    traci = imports["traci"]
    sumolib = imports["sumolib"]
    runtime = {
        "available": evidence["parse_status"] == "OBSERVED_UNAMBIGUOUS",
        "binary_sha256": binary_sha256,
        "sumolib_origin_file_sha256": sumolib["origin_file_sha256"],
        "sumolib_package_version": sumolib["package_version"],
        "traci_origin_file_sha256": traci["origin_file_sha256"],
        "traci_package_version": traci["package_version"],
        "version": evidence["semantic_version"],
    }
    return runtime, evidence


def _sanitized_import_failure(
    module: str, exc: BaseException, *, side_output: str = ""
) -> dict[str, str]:
    message = str(exc) if not side_output else f"{exc}\0{side_output}"
    return {
        "error_message_sha256": hashlib.sha256(
            message.encode("utf-8", errors="replace")
        ).hexdigest(),
        "error_type": type(exc).__name__,
        "module": module,
    }


def _sanitized_side_output_failure(module: str, side_output: str) -> dict[str, str]:
    return {
        "error_message_sha256": hashlib.sha256(
            side_output.encode("utf-8", errors="replace")
        ).hexdigest(),
        "error_type": "UnexpectedImportSideOutput",
        "module": module,
    }


def _collect_stable(
    repo: Path,
    contract: Mapping[str, Any],
    source: Mapping[str, Any],
    lock_observations: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, str]], dict[str, Any]]:
    python_runtime = inventory._python_runtime()
    blas_runtime, torch_runtime, import_failures = _runtime_import_probes()
    threadpool_runtime = _threadpool_runtime_v02()
    sumo_runtime, sumo_probe_evidence = _sumo_runtime_v02(repo, python_runtime)
    stable = {
        "blas_runtime": blas_runtime,
        "cpu": inventory._cpu_identity(repo),
        "gpu": inventory._gpu_identity(repo),
        "numa": inventory._numa_identity(repo),
        "operating_system": {
            "machine": platform.machine(),
            "release": platform.release(),
            "system": platform.system(),
            "version_sha256": hashlib.sha256(platform.version().encode("utf-8")).hexdigest(),
        },
        "process_affinity": inventory._process_affinity(),
        "python_runtime": python_runtime,
        "software_identity": _software_identity(source, lock_observations),
        "sumo_runtime": sumo_runtime,
        "thread_environment": inventory._thread_environment(
            contract["thread_environment_allowlist"]
        ),
        "threadpool_runtime": threadpool_runtime,
        "torch_runtime": torch_runtime,
    }
    if list(stable) != contract["required_stable_sections"]:
        raise ComputeAuditError("v0.2 stable inventory differs from the authoritative contract")
    return stable, import_failures, sumo_probe_evidence


def _accepted_lock_present(
    profile_contract: Mapping[str, Any], lock_observations: Sequence[Mapping[str, Any]]
) -> tuple[bool, list[str]]:
    by_path = {record["relative_path"]: record for record in lock_observations}
    reasons = []
    for accepted in profile_contract["accepted_complete_locks"]:
        observed = by_path.get(accepted["relative_path"])
        if observed is None or observed["sha256"] is None:
            reasons.append("ACCEPTED_COMPLETE_LOCK_MISSING")
            continue
        if observed["sha256"] != accepted["sha256"]:
            reasons.append("ACCEPTED_COMPLETE_LOCK_SHA256_MISMATCH")
            continue
        if not observed["document_status_parse_ok"]:
            reasons.append("COMPLETE_LOCK_DOCUMENT_STATUS_UNREADABLE")
            continue
        if observed["document_status"] != accepted["required_document_status"]:
            reasons.append("COMPLETE_LOCK_DOCUMENT_STATUS_MISMATCH")
            continue
        return True, []
    if not profile_contract["accepted_complete_locks"]:
        reasons.append("NO_ACCEPTED_COMPLETE_LOCK_DECLARED")
    return False, reasons


def _profile_assessment(
    *,
    profile: str,
    contract: Mapping[str, Any],
    stable: Mapping[str, Any],
    source_identity: Mapping[str, Any],
    lock_observations: Sequence[Mapping[str, Any]],
    runtime_import_failures: Sequence[Mapping[str, Any]],
    sumo_probe_evidence: Mapping[str, Any],
    trusted_container: Mapping[str, Any],
    software_semantic_binding: Mapping[str, Any],
    evidence_mode: str,
    collection_api: str,
    context_pid: int,
    collector_pid: int,
) -> dict[str, Any]:
    profile_contract = contract["profiles"][profile]
    reasons: list[str] = []
    for failure in runtime_import_failures:
        reasons.append(f"RUNTIME_IMPORT_PROBE_FAILED_{failure['module'].upper()}")
    if evidence_mode != FORMAL_MODE:
        reasons.append("OUT_OF_PROCESS_DIAGNOSTIC_NOT_FORMAL")
    if collection_api != FORMAL_API:
        reasons.append("FORMAL_COLLECTION_API_NOT_USED")
    if context_pid != collector_pid:
        reasons.append("CONTEXT_PID_DIFFERS_FROM_COLLECTOR_PID")

    if not source_identity["git_repository"]:
        reasons.append("FORMAL_SOURCE_NOT_GIT_REPOSITORY")
    if not source_identity["git_status_probe_ok"]:
        reasons.append("FORMAL_SOURCE_STATUS_UNOBSERVED")
    if not source_identity["git_clean"]:
        reasons.append("FORMAL_SOURCE_WORKTREE_DIRTY")
    if not source_identity["git_snapshot_consistent"]:
        reasons.append("FORMAL_SOURCE_SNAPSHOT_INCONSISTENT")
    if source_identity["source_commit"] != source_identity["preregistered_source_commit"]:
        reasons.append("FORMAL_SOURCE_COMMIT_MISMATCH")
    if source_identity["git_tree_manifest_sha256"] is None:
        reasons.append("FORMAL_SOURCE_MANIFEST_UNOBSERVED")

    required = profile_contract["required_capabilities"]
    cpu = stable["cpu"]
    if (
        type(cpu["logical_cpu_count"]) is not int
        or cpu["logical_cpu_count"] < 1
        or not cpu["flags"]
        or cpu["architecture"] == "UNKNOWN"
        or cpu["model_name"] == "UNKNOWN"
    ):
        reasons.append("CPU_IDENTITY_EVIDENCE_INCOMPLETE")
    numa = stable["numa"]
    if not numa["probe_ok"] or not numa["topology"]:
        reasons.append("NUMA_TOPOLOGY_EVIDENCE_INCOMPLETE")
    affinity = stable["process_affinity"]
    if not affinity["probe_ok"] or not affinity["logical_cpu_ids"]:
        reasons.append("CPU_AFFINITY_EVIDENCE_INCOMPLETE")

    python_runtime = stable["python_runtime"]
    if "PYTHON" in required and python_runtime["executable_sha256"] is None:
        reasons.append("PYTHON_RUNTIME_UNOBSERVED")
    if "SUMO" in required and not stable["sumo_runtime"]["available"]:
        reasons.append("SUMO_RUNTIME_UNAVAILABLE")
    sumo_policy = contract["sumo_runtime_policy"]
    if sumo_probe_evidence["parse_status"] != "OBSERVED_UNAMBIGUOUS":
        reasons.append("SUMO_VERSION_EVIDENCE_AMBIGUOUS_OR_INCOMPLETE")
    if sumo_probe_evidence["semantic_version"] not in sumo_policy["accepted_versions"]:
        reasons.append("SUMO_VERSION_NOT_ACCEPTED")
    if sumo_probe_evidence["binary_sha256"] not in sumo_policy["accepted_binary_sha256"]:
        reasons.append("SUMO_BINARY_SHA256_NOT_ACCEPTED")
    if sumo_probe_evidence["stdout_sha256"] not in sumo_policy["accepted_full_output_sha256"]:
        reasons.append("SUMO_VERSION_STDOUT_SHA256_NOT_ACCEPTED")
    if stable["sumo_runtime"]["traci_origin_file_sha256"] is None:
        reasons.append("TRACI_ORIGIN_SHA256_UNOBSERVED")
    if "CUDA_GPU" in required and stable["gpu"]["count"] < 1:
        reasons.append("CUDA_GPU_UNAVAILABLE")
    blas = stable["blas_runtime"]
    if "BLAS_RUNTIME" in required:
        if not blas["actual_loaded_library_probe_supported"]:
            reasons.append("BLAS_LOADED_LIBRARY_PROBE_UNSUPPORTED")
        if not blas["probe_matrix_multiplication_completed"]:
            reasons.append("BLAS_MATRIX_PROBE_INCOMPLETE")
        if not blas["loaded_libraries"] or any(
            record["sha256"] is None for record in blas["loaded_libraries"]
        ):
            reasons.append("BLAS_LOADED_LIBRARY_EVIDENCE_INCOMPLETE")

    thread = stable["thread_environment"]
    numeric_policy = contract["numeric_environment_policy"]
    for variable in numeric_policy["fixed_thread_count_environment_variables"]:
        if thread[variable] != numeric_policy["required_thread_count_value"]:
            reasons.append(f"THREAD_COUNT_ENVIRONMENT_UNACCEPTED_{variable}")
    for variable in numeric_policy["dynamic_threading_environment_variables"]:
        value = thread[variable]
        if (
            type(value) is not str
            or value.upper() not in numeric_policy["accepted_dynamic_disabled_values"]
        ):
            reasons.append(f"DYNAMIC_THREADING_NOT_EXPLICITLY_DISABLED_{variable}")
    python_hash_seed = thread["PYTHONHASHSEED"]
    if (
        type(python_hash_seed) is not str
        or re.fullmatch(r"(?:0|[1-9][0-9]{0,9})", python_hash_seed) is None
        or int(python_hash_seed) > numeric_policy["pythonhashseed_maximum"]
    ):
        reasons.append("PYTHONHASHSEED_PRELAUNCH_EVIDENCE_INCOMPLETE")
    if not numeric_policy["pythonhashseed_prelaunch_attestation_implemented"]:
        reasons.append("PYTHONHASHSEED_PRELAUNCH_ATTESTATION_UNAVAILABLE")
    if thread["CUBLAS_WORKSPACE_CONFIG"] not in numeric_policy["accepted_cublas_workspace_config"]:
        reasons.append("CUBLAS_WORKSPACE_CONFIG_UNACCEPTED")

    threadpool = stable["threadpool_runtime"]
    if not threadpool["probe_ok"]:
        reasons.append("ACTUAL_THREADPOOL_READBACK_UNAVAILABLE")
    if (
        threadpool["module_origin_file_sha256"] is None
        or threadpool["module_origin_path_sha256"] is None
    ):
        reasons.append("THREADPOOLCTL_RUNTIME_IDENTITY_INCOMPLETE")
    if not threadpool["records"]:
        reasons.append("ACTUAL_THREADPOOL_RECORDS_EMPTY")
    if any(
        record["file_sha256"] is None or record["num_threads"] is None
        for record in threadpool["records"]
    ):
        reasons.append("ACTUAL_THREADPOOL_RECORD_INCOMPLETE")
    if any(
        record["num_threads"] != int(numeric_policy["required_thread_count_value"])
        for record in threadpool["records"]
    ):
        reasons.append("ACTUAL_THREADPOOL_COUNT_UNACCEPTED")
    loaded_blas_hashes = {
        record["sha256"] for record in blas["loaded_libraries"] if record["sha256"] is not None
    }
    threadpool_hashes = {
        record["file_sha256"]
        for record in threadpool["records"]
        if record["file_sha256"] is not None
    }
    if not loaded_blas_hashes.issubset(threadpool_hashes):
        reasons.append("BLAS_TO_THREADPOOL_RUNTIME_BINDING_INCOMPLETE")

    torch = stable["torch_runtime"]
    if "TORCH" in required and not torch["available"]:
        reasons.append("TORCH_UNAVAILABLE")
    if profile_contract["accelerator_policy"] == "SINGLE_CUDA_DEVICE":
        if not torch["cuda_available"]:
            reasons.append("TORCH_CUDA_UNAVAILABLE")
        if torch["cuda_device_count"] != 1:
            reasons.append("CUDA_VISIBLE_DEVICE_COUNT_NOT_ONE")
        cuda_visible = thread["CUDA_VISIBLE_DEVICES"]
        if (
            type(cuda_visible) is not str
            or re.fullmatch(numeric_policy["gpu_cuda_visible_devices_pattern"], cuda_visible)
            is None
        ):
            reasons.append("CUDA_VISIBLE_DEVICES_SINGLE_BINDING_UNOBSERVED")
        # v0.1 inventory records the host GPU list but not a same-process
        # PyTorch-current-device UUID/PCI readback.  Until that is implemented,
        # GPU formal admission must remain closed.
        reasons.append("GPU_SELECTED_DEVICE_BINDING_EVIDENCE_INCOMPLETE")
    if profile_contract["accelerator_policy"] == "CPU_ONLY" and torch["available"]:
        if torch["cuda_available"]:
            reasons.append("CPU_PROFILE_CUDA_VISIBLE")
    if (
        profile_contract["accelerator_policy"] == "CPU_ONLY"
        and thread["CUDA_VISIBLE_DEVICES"] != numeric_policy["cpu_cuda_visible_devices_exact_value"]
    ):
        reasons.append("CPU_PROFILE_CUDA_VISIBLE_DEVICES_NOT_EXPLICITLY_EMPTY")
    if torch["available"]:
        if (
            profile_contract["deterministic_algorithms_required"]
            and torch["deterministic_algorithms"] is not True
        ):
            reasons.append("TORCH_DETERMINISM_DISABLED_OR_UNOBSERVED")
        if torch["cudnn_benchmark"] is True:
            reasons.append("CUDNN_BENCHMARK_ENABLED")
        if not profile_contract["tf32_allowed"] and (
            torch["matmul_allow_tf32"] is not False or torch["cudnn_allow_tf32"] is not False
        ):
            reasons.append("TF32_DISABLED_STATE_NOT_OBSERVED")
        if not profile_contract["amp_allowed"] and torch["amp_active"] is not False:
            reasons.append("AMP_DISABLED_STATE_NOT_OBSERVED")
        if torch["cuda_available"] and torch["cudnn_deterministic"] is not True:
            reasons.append("CUDNN_DETERMINISM_DISABLED_OR_UNOBSERVED")

    accepted_lock, lock_reasons = _accepted_lock_present(profile_contract, lock_observations)
    trusted_container_ok = (
        trusted_container == {"digest": None, "readback_method": "UNAVAILABLE", "trusted": False}
        and False
    )
    if not accepted_lock and not trusted_container_ok:
        reasons.extend(lock_reasons)
        reasons.append("TRUSTED_CONTAINER_IDENTITY_UNAVAILABLE")
        reasons.append("SOFTWARE_LOCK_INCOMPLETE")

    semantic_policy = contract["software_runtime_semantic_binding_policy"]
    expected_semantic = {
        "reason_codes": [semantic_policy["reason_code"]],
        "required_bindings": semantic_policy["required_bindings"],
        "status": "UNIMPLEMENTED_FAIL_CLOSED",
    }
    if software_semantic_binding != expected_semantic:
        reasons.append("SOFTWARE_RUNTIME_SEMANTIC_BINDING_EVIDENCE_INVALID")
    if not semantic_policy["formal_admission_implemented"]:
        reasons.append(semantic_policy["reason_code"])
    launcher_policy = contract["trusted_launcher_policy"]
    if not launcher_policy["attestation_implemented"]:
        reasons.append(launcher_policy["reason_code"])

    reason_codes = sorted(set(reasons))
    formal_eligible = not reason_codes
    return {
        "eligible": formal_eligible,
        "formal_eligible": formal_eligible,
        "reason_codes": reason_codes,
    }


def _collect_receipt(
    *,
    context: FormalEvidenceContext,
    phase: str,
    evidence_mode: str,
    collection_api: str,
    result_exit_code: int | None,
    result_manifest_sha256: str | None,
) -> dict[str, Any]:
    contract, contract_raw = load_authoritative_contract(context.contract_path)
    if sha256_bytes(contract_raw) != context.contract_sha256:
        raise ComputeAuditError("formal context contract changed after context creation")
    if phase not in contract["phases"]:
        raise ComputeAuditError("phase is not declared by authoritative v0.2")
    if phase == "ENV_PRE":
        if result_exit_code is not None or result_manifest_sha256 is not None:
            raise ComputeAuditError("ENV_PRE cannot claim a workload result")
    else:
        if type(result_exit_code) is not int:
            raise ComputeAuditError("ENV_POST requires an exact integer workload exit code")
        require_sha256(result_manifest_sha256, name="result manifest SHA-256")
    collector_pid = os.getpid()
    git_pre_snapshot = _git_snapshot(context.repo)
    provisional_source = _source_identity_from_snapshots(
        preregistered_source_commit=context.preregistered_source_commit,
        pre_snapshot=git_pre_snapshot,
        post_snapshot=git_pre_snapshot,
    )
    locks = _lock_observations(context.repo, contract)
    stable, import_failures, sumo_probe_evidence = _collect_stable(
        context.repo,
        contract,
        provisional_source,
        locks,
    )
    if context.numeric_configuration_failure is not None:
        error_type, error_message_sha256 = context.numeric_configuration_failure
        import_failures = [record for record in import_failures if record["module"] != "torch"]
        import_failures.append(
            {
                "error_message_sha256": error_message_sha256,
                "error_type": error_type,
                "module": "torch",
            }
        )
        import_failures.sort(key=lambda record: record["module"])
    volatile = inventory._volatile_state(context.repo)
    if list(volatile) != contract["required_volatile_sections"]:
        raise ComputeAuditError("v0.2 volatile inventory differs from the contract")
    git_post_snapshot = _git_snapshot(context.repo)
    source = _source_identity_from_snapshots(
        preregistered_source_commit=context.preregistered_source_commit,
        pre_snapshot=git_pre_snapshot,
        post_snapshot=git_post_snapshot,
    )
    stable["software_identity"] = _software_identity(source, locks)
    container = _trusted_container_observation()
    semantic_binding = _software_runtime_semantic_binding(contract)
    rules = contract["runtime_sensitivity_rules"]
    software = {
        path: nested_get(stable, path)
        for path in rules["full_runtime_fields"] + rules["software_runtime_fields"]
    }
    hardware = {path: nested_get(stable, path) for path in rules["hardware_fields"]}
    assessment = _profile_assessment(
        profile=context.profile,
        contract=contract,
        stable=stable,
        source_identity=source,
        lock_observations=locks,
        runtime_import_failures=import_failures,
        sumo_probe_evidence=sumo_probe_evidence,
        trusted_container=container,
        software_semantic_binding=semantic_binding,
        evidence_mode=evidence_mode,
        collection_api=collection_api,
        context_pid=context.context_pid,
        collector_pid=collector_pid,
    )
    payload: dict[str, Any] = {
        "collected_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "collection_api": collection_api,
        "contract_sha256": context.contract_sha256,
        "evidence_mode": evidence_mode,
        "hardware_identity_sha256": sha256_value(hardware),
        "host_alias": context.host_alias,
        "host_identifier_sha256": hashlib.sha256(socket.gethostname().encode()).hexdigest(),
        "lock_observations": locks,
        "phase": phase,
        "process_binding": {
            "collector_pid": collector_pid,
            "context_pid": context.context_pid,
            "monotonic_ns": time.monotonic_ns(),
            "process_nonce": context.process_nonce,
            "run_id": context.run_id,
            "workload_id": context.workload_id,
            "workload_spec_sha256": context.workload_spec_sha256,
        },
        "profile": context.profile,
        "profile_assessment": assessment,
        "receipt_self_hash_semantics": SELF_HASH_SEMANTICS,
        "runtime_import_failures": import_failures,
        "scheduler_job_id": context.scheduler_job_id,
        "schema_version": contract["receipt_schema_version"],
        "software_runtime_semantic_binding": semantic_binding,
        "software_runtime_sha256": sha256_value(software),
        "source_identity": source,
        "stable_identity": stable,
        "stable_identity_sha256": sha256_value(stable),
        "sumo_probe_evidence": sumo_probe_evidence,
        "trusted_container_identity": container,
        "volatile_state": volatile,
        "workload_result": {
            "exit_code": result_exit_code,
            "result_manifest_sha256": result_manifest_sha256,
        },
    }
    payload["receipt_sha256"] = sha256_value(payload)
    return payload


def begin_formal_evidence(
    *,
    repo: Path,
    profile: str,
    host_alias: str,
    run_id: str,
    workload_id: str,
    workload_spec_sha256: str,
    preregistered_source_commit: str,
    scheduler_job_id: str | None = None,
    contract_path: Path = DEFAULT_CONTRACT,
    configure_numeric_policy: bool = True,
) -> FormalEvidenceContext:
    """Create the process-bound context required by the formal collection API."""

    repo = repo.resolve()
    if not repo.is_dir():
        raise ComputeAuditError("repository path is not a directory")
    contract, raw = load_authoritative_contract(contract_path)
    if profile not in contract["profiles"]:
        raise ComputeAuditError("profile is not declared by authoritative v0.2")
    host_alias = require_identifier(host_alias, name="host alias")
    run_id = require_identifier(run_id, name="run id")
    workload_id = require_identifier(workload_id, name="workload id")
    require_sha256(workload_spec_sha256, name="workload specification SHA-256")
    if GIT_COMMIT_RE.fullmatch(preregistered_source_commit) is None:
        raise ComputeAuditError("preregistered source commit must be lowercase full Git hex")
    if scheduler_job_id is not None:
        scheduler_job_id = require_identifier(scheduler_job_id, name="scheduler job id")
    numeric_configuration_failure = None
    if configure_numeric_policy:
        configuration_stdout = io.StringIO()
        configuration_stderr = io.StringIO()
        try:
            with (
                contextlib.redirect_stdout(configuration_stdout),
                contextlib.redirect_stderr(configuration_stderr),
            ):
                inventory.configure_numeric_runtime(profile)
        except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
            failure = _sanitized_import_failure(
                "torch",
                exc,
                side_output=configuration_stdout.getvalue() + configuration_stderr.getvalue(),
            )
            numeric_configuration_failure = (
                failure["error_type"],
                failure["error_message_sha256"],
            )
        else:
            side_output = configuration_stdout.getvalue() + configuration_stderr.getvalue()
            if side_output:
                failure = _sanitized_side_output_failure("torch", side_output)
                numeric_configuration_failure = (
                    failure["error_type"],
                    failure["error_message_sha256"],
                )
    return FormalEvidenceContext(
        repo=repo,
        contract_path=contract_path.resolve(),
        contract_sha256=sha256_bytes(raw),
        profile=profile,
        host_alias=host_alias,
        scheduler_job_id=scheduler_job_id,
        run_id=run_id,
        workload_id=workload_id,
        workload_spec_sha256=workload_spec_sha256,
        preregistered_source_commit=preregistered_source_commit,
        process_nonce=secrets.token_hex(32),
        context_pid=os.getpid(),
        created_monotonic_ns=time.monotonic_ns(),
        numeric_configuration_failure=numeric_configuration_failure,
    )


def collect_in_process_receipt(
    context: FormalEvidenceContext,
    *,
    phase: str,
    result_exit_code: int | None = None,
    result_manifest_sha256: str | None = None,
) -> dict[str, Any]:
    """Collect a formal receipt, refusing use from any other process."""

    if type(context) is not FormalEvidenceContext:
        raise ComputeAuditError("formal evidence requires a FormalEvidenceContext")
    if os.getpid() != context.context_pid:
        raise ComputeAuditError("formal context PID differs from the collecting process")
    if time.monotonic_ns() < context.created_monotonic_ns:
        raise ComputeAuditError("process monotonic clock moved before context creation")
    return _collect_receipt(
        context=context,
        phase=phase,
        evidence_mode=FORMAL_MODE,
        collection_api=FORMAL_API,
        result_exit_code=result_exit_code,
        result_manifest_sha256=result_manifest_sha256,
    )


def collect_diagnostic_receipt(
    *,
    repo: Path,
    profile: str,
    host_alias: str,
    run_id: str,
    workload_id: str,
    workload_spec_sha256: str,
    preregistered_source_commit: str,
    phase: str,
    result_exit_code: int | None = None,
    result_manifest_sha256: str | None = None,
    scheduler_job_id: str | None = None,
    contract_path: Path = DEFAULT_CONTRACT,
    apply_numeric_policy: bool = False,
) -> dict[str, Any]:
    """Collect diagnostic evidence; this function cannot select formal mode."""

    context = begin_formal_evidence(
        repo=repo,
        profile=profile,
        host_alias=host_alias,
        run_id=run_id,
        workload_id=workload_id,
        workload_spec_sha256=workload_spec_sha256,
        preregistered_source_commit=preregistered_source_commit,
        scheduler_job_id=scheduler_job_id,
        contract_path=contract_path,
        configure_numeric_policy=apply_numeric_policy,
    )
    return _collect_receipt(
        context=context,
        phase=phase,
        evidence_mode=DIAGNOSTIC_MODE,
        collection_api=DIAGNOSTIC_API,
        result_exit_code=result_exit_code,
        result_manifest_sha256=result_manifest_sha256,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--phase", choices=("ENV_PRE", "ENV_POST"), required=True)
    parser.add_argument("--profile", choices=("STRICT_CPU_REF", "STRICT_GPU_REF"), required=True)
    parser.add_argument("--host-alias", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--workload-id", required=True)
    parser.add_argument("--workload-spec-sha256", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--scheduler-job-id")
    parser.add_argument("--result-exit-code", type=int)
    parser.add_argument("--result-manifest-sha256")
    parser.add_argument("--apply-numeric-policy", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    receipt = collect_diagnostic_receipt(
        repo=args.repo,
        contract_path=args.contract,
        phase=args.phase,
        profile=args.profile,
        host_alias=args.host_alias,
        run_id=args.run_id,
        workload_id=args.workload_id,
        workload_spec_sha256=args.workload_spec_sha256,
        preregistered_source_commit=args.source_commit,
        scheduler_job_id=args.scheduler_job_id,
        result_exit_code=args.result_exit_code,
        result_manifest_sha256=args.result_manifest_sha256,
        apply_numeric_policy=args.apply_numeric_policy,
    )
    raw = canonical_json_bytes(receipt)
    if args.output is None:
        sys.stdout.buffer.write(raw)
    else:
        write_exclusive(args.output, raw)
        sys.stdout.write(f"{receipt['receipt_sha256']}\n")
    # Diagnostic evidence never returns formal success, even if inventory is complete.
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
