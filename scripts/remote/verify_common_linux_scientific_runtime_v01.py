#!/usr/bin/env python3
"""Fail-closed validation for a superseded common Linux scientific runtime.

The validator is standard-library only and read-only.  It validates frozen
repository bytes; it does not connect to a host, install a package, import a
scientific library, initialize CUDA, start SUMO, or authorize research.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import unicodedata
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

CONTRACT_RELATIVE_PATH = Path("configs/environments/common_linux_scientific_runtime_lock_v0.1.json")
EXPECTED_CONTRACT_BYTE_COUNT = 16473
EXPECTED_CONTRACT_SHA256 = "1a408d476438e447f71ee37e1ad652152f339486ef22e1b60e174fa2a5202eb6"
EXPECTED_CANONICAL_OBJECT_SHA256 = (
    "b9cc2e5e9a3dcd46cd34b315c6a76360d5e20d81ab4d9cedcaad7a9a729e878f"
)
SUPERSESSION_RELATIVE_PATH = Path(
    "configs/environments/pinn_gpu_runtime_lock_v0.1_supersession_v0.1.json"
)
EXPECTED_PRIOR_SUPERSESSION_BYTE_COUNT = 2285
EXPECTED_PRIOR_SUPERSESSION_SHA256 = (
    "890638ec5a07b484522d50ba38ee35899b5d15da6dce1636b7cd32ded5b26132"
)
EXPECTED_SUPERSESSION_BYTE_COUNT = 3351
EXPECTED_SUPERSESSION_SHA256 = "c46ab5c2658ebb34ef51065ba99eaf1c632a7c606a74c77021b23f6711a3960e"
HISTORICAL_PYPROJECT_RELATIVE_PATH = Path(
    "configs/environments/history/pinn_gpu_runtime_v0.1/pyproject.bound.toml"
)
EXPECTED_HISTORICAL_PYPROJECT_BYTE_COUNT = 903
EXPECTED_HISTORICAL_PYPROJECT_SHA256 = (
    "9834bc63c8cb77c26791132baeead7efafd66341138dbe0adb43821d45f8a793"
)
CURRENT_PYPROJECT_RELATIVE_PATH = Path("pyproject.toml")
EXPECTED_PRIOR_CURRENT_PYPROJECT_BYTE_COUNT = 903
EXPECTED_PRIOR_CURRENT_PYPROJECT_SHA256 = (
    "dda199ab5e5a6e9276b8543fe066fa87ddfb34eb04f0c3a12e12739034cd31ac"
)
EXPECTED_CURRENT_PYPROJECT_BYTE_COUNT = 953
EXPECTED_CURRENT_PYPROJECT_SHA256 = (
    "78fe161af28bcbe9c7ed1cdcd4f92942e0854ef6f39ba09166585d29da87448a"
)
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
    "DERIVED_COMMON_RUNTIME_BINDS_SUPERSEDED_PINN_GPU_LOCK",
    "CURRENT_BASE_DEPENDENCY_RUAMEL_YAML_ABSENT_FROM_HISTORICAL_CLOSURE",
    "CPYTHON311_REQUIRED_RUAMEL_YAML_CLIB_ABSENT_FROM_HISTORICAL_CLOSURE",
    "CURRENT_BASE_DEPENDENCY_CRYPTOGRAPHY_ABSENT_FROM_HISTORICAL_CLOSURE",
    "CPYTHON311_REQUIRED_CFFI_ABSENT_FROM_HISTORICAL_CLOSURE",
    "CFFI_REQUIRED_PYCPARSER_ABSENT_FROM_HISTORICAL_CLOSURE",
    "CURRENT_PYPROJECT_RAW_SHA_DIFFERS_FROM_HISTORICAL_BINDING",
]
MAX_JSON_BYTES = 131_072
MAX_FILE_BYTES = 262_144

EXPECTED_TOP_LEVEL_KEYS = {
    "admission",
    "equivalence_and_claim_boundary",
    "formal_eligible",
    "future_canary_boundary",
    "future_portable_successor_diagnostic",
    "gpu_launch_and_numeric_policy",
    "host_compatibility_diagnostic",
    "installed_closure_contract",
    "lock_id",
    "path_environment_policy",
    "research_execution_authorized",
    "schema_version",
    "scope",
    "scientific_environment_policy",
    "source_lock_bindings",
    "status",
    "target_platform",
    "wheel_artifact_additions",
    "zero_traffic_zero_training_probe",
}

EXPECTED_SOURCE_LOCKS = {
    "cpython": {
        "relative_path": "configs/environments/cpython_31115_linux_artifact_lock_v0.1.json",
        "byte_count": 17240,
        "raw_sha256": "edc57dfee16fc2ecc63a7ae66ac789b54484cd73c244d9dd0351006841e1dac7",
    },
    "pinn": {
        "relative_path": "configs/environments/pinn_gpu_runtime_lock_v0.1.json",
        "byte_count": 18639,
        "raw_sha256": "b4ebbca055c2413d670b040010617dd5c4cc6853a8ade8ed49ff9955cd822ac2",
    },
    "sumo": {
        "relative_path": "configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml",
        "byte_count": 15089,
        "raw_sha256": "ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb",
    },
}

EXPECTED_BLOCKERS = [
    "THREADPOOLCTL_ADDITION_NOT_IN_SOURCE_PINN_LOCK_REQUIRES_NEW_INTEGRATED_PROVISIONING_RECEIPT",
    "PORTABLE_CROSS_HOST_SUCCESSOR_EXACT_WHEEL_ARTIFACT_SET_NOT_FROZEN",
    "OFFLINE_ARTIFACT_BUNDLE_NOT_MATERIALIZED",
    "GPU2_FULL_INSTALL_RECORD_ELF_AND_LOADED_MAPPING_RECEIPTS_UNOBSERVED",
    "GPU1_GLIBC_2_25_BELOW_PROJECT_REQUIRED_2_28",
    "GPU1_FULL_INSTALL_RECORD_ELF_AND_LOADED_MAPPING_RECEIPTS_UNOBSERVED",
    "GPU2_ZERO_TRAFFIC_ZERO_TRAINING_PROBE_NOT_RUN",
    "GPU1_PROBE_FORBIDDEN_UNDER_SELECTED_GLIBC_2_28_LOCK",
    "CROSS_ROLE_COMMON_USERSPACE_COMPARISON_FORBIDDEN_UNTIL_GPU1_NEW_VERSIONED_ADMISSION",
    "SOURCE_COMMIT_TREE_AND_SEED_BINDING_UNOBSERVED",
    "TRUSTED_LAUNCHER_AND_SCHEDULER_ALLOCATION_ATTESTATION_UNAVAILABLE",
    "SEVEN_AXIS_RUNTIME_EQUIVALENCE_NOT_ESTABLISHED",
    "REMOTE_PROVISIONING_NOT_PERFORMED",
]


class CommonRuntimeLockError(ValueError):
    """The integrated draft lock or a bound source lock is invalid."""


class CommonRuntimeSupersededError(CommonRuntimeLockError):
    """The historical common runtime is valid but not applicable to current sources."""

    def __init__(self) -> None:
        super().__init__("common Linux runtime v0.1 is superseded for the current project")
        self.reason_codes = tuple(SUPERSESSION_REASON_CODES)


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise CommonRuntimeLockError(message)


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise CommonRuntimeLockError("duplicate JSON object key")
        value[key] = item
    return value


def _reject_nonfinite(value: str) -> Any:
    raise CommonRuntimeLockError(f"non-finite JSON number is forbidden: {value}")


def _walk(value: Any, *, depth: int = 0) -> Iterator[Any]:
    if depth > 40:
        raise CommonRuntimeLockError("JSON nesting exceeds limit")
    yield value
    if isinstance(value, Mapping):
        if len(value) > 512:
            raise CommonRuntimeLockError("JSON object exceeds member limit")
        for key, item in value.items():
            if type(key) is not str:
                raise CommonRuntimeLockError("JSON object keys must be strings")
            yield from _walk(key, depth=depth + 1)
            yield from _walk(item, depth=depth + 1)
    elif type(value) is list:
        if len(value) > 512:
            raise CommonRuntimeLockError("JSON array exceeds member limit")
        for item in value:
            yield from _walk(item, depth=depth + 1)


def _validate_json_types(value: Any) -> None:
    node_count = 0
    for item in _walk(value):
        node_count += 1
        if node_count > 20_000:
            raise CommonRuntimeLockError("JSON node budget exceeded")
        if type(item) is float:
            raise CommonRuntimeLockError("floating-point values are forbidden")
        if item is not None and type(item) not in {dict, list, str, int, bool}:
            raise CommonRuntimeLockError("unsupported JSON value type")
        if type(item) is str:
            if unicodedata.normalize("NFC", item) != item:
                raise CommonRuntimeLockError("strings must be NFC normalized")
            if any(ord(char) < 0x20 for char in item):
                raise CommonRuntimeLockError("control characters are forbidden")


def _parse_strict_json(raw: bytes, *, label: str) -> Mapping[str, Any]:
    _require(0 < len(raw) <= MAX_JSON_BYTES, f"{label} byte count outside limit")
    _require(not raw.startswith(b"\xef\xbb\xbf"), f"{label} BOM is forbidden")
    _require(b"\r" not in raw and b"\x00" not in raw, f"{label} encoding is unsafe")
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_nonfinite,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CommonRuntimeLockError(f"{label} is not strict UTF-8 JSON") from error
    _require(type(value) is dict, f"{label} root must be an object")
    _validate_json_types(value)
    return value


def _canonical_object_sha256(value: Mapping[str, Any]) -> str:
    try:
        raw = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as error:
        raise CommonRuntimeLockError("contract object cannot be canonicalized") from error
    return sha256_bytes(raw)


def _canonical_json_bytes(value: Mapping[str, Any]) -> bytes:
    try:
        return (
            json.dumps(
                value,
                ensure_ascii=True,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
        ).encode("ascii", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as error:
        raise CommonRuntimeLockError("supersession object cannot be canonicalized") from error


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    _require(type(value) is dict, f"{label} must be an object")
    return value


def _exact_keys(value: Mapping[str, Any], keys: set[str], label: str) -> None:
    _require(set(value) == keys, f"{label} keys differ")


def _version_tuple(value: str) -> tuple[int, ...]:
    try:
        parts = tuple(int(part) for part in value.split("."))
    except ValueError as error:
        raise CommonRuntimeLockError("invalid dotted version") from error
    _require(parts and all(part >= 0 for part in parts), "invalid dotted version")
    return parts


def validate_contract_object(contract: Mapping[str, Any]) -> Mapping[str, Any]:
    """Validate the exact semantic object; never promote or backfill it."""

    _require(type(contract) is dict, "contract must be a plain object")
    _validate_json_types(contract)
    _exact_keys(contract, EXPECTED_TOP_LEVEL_KEYS, "contract")
    _require(
        _canonical_object_sha256(contract) == EXPECTED_CANONICAL_OBJECT_SHA256,
        "contract semantic object differs from authority",
    )
    _require(
        contract["schema_version"] == "COMMON_LINUX_SCIENTIFIC_RUNTIME_LOCK-v0.1",
        "bad schema",
    )
    _require(contract["status"] == "DRAFT_NOT_PROVISIONED", "draft status changed")
    _require(contract["formal_eligible"] is False, "draft cannot be formally eligible")
    _require(
        contract["research_execution_authorized"] is False,
        "draft cannot authorize research execution",
    )

    scope = _mapping(contract["scope"], "scope")
    _require(scope["remote_connection_or_provisioning_performed"] is False, "bad remote claim")
    _require(scope["supersedes_or_rewrites_source_locks"] is False, "source lock rewrite")

    platform = _mapping(contract["target_platform"], "target_platform")
    _require(platform["operating_system"] == "Linux", "only Linux is selected")
    _require(platform["machine_architecture"] == "x86_64", "architecture differs")
    _require(platform["minimum_glibc"] == "2.28", "glibc floor differs")
    _require(platform["python_semver_exact"] == "3.11.15", "Python differs")
    _require(platform["torch_version_exact"] == "2.6.0+cu118", "PyTorch differs")
    _require(platform["sumo_version_exact"] == "1.25.0", "SUMO differs")
    _require(platform["pandas_major_version_max_exclusive"] == 3, "Pandas bound differs")

    diagnostic = _mapping(contract["host_compatibility_diagnostic"], "host diagnostic")
    gpu2 = _mapping(diagnostic["gpu2"], "GPU2 diagnostic")
    gpu1 = _mapping(diagnostic["gpu1"], "GPU1 diagnostic")
    _require(_version_tuple(gpu2["glibc_version"]) >= (2, 28), "GPU2 glibc below floor")
    _require(gpu2["meets_selected_lock_glibc_floor"] is True, "GPU2 disposition differs")
    _require(_version_tuple(gpu1["glibc_version"]) < (2, 28), "GPU1 incompatibility missing")
    _require(gpu1["meets_selected_lock_glibc_floor"] is False, "GPU1 must remain held")
    _require(
        diagnostic["selected_artifact_two_role_deployment_claim_allowed"] is False,
        "two-role deployment claim is forbidden",
    )

    portable = _mapping(contract["future_portable_successor_diagnostic"], "portable successor")
    _require(
        portable["status"] == "DISCOVERED_NOT_ARTIFACT_LOCKED_NOT_SELECTED_BY_V0_1",
        "portable successor status differs",
    )
    _require(portable["target_platform"] == "x86_64-manylinux_2_17", "portable target differs")
    _require(
        portable["all_exact_wheel_filenames_sizes_and_sha256_frozen"] is False,
        "unfrozen portable wheels cannot be promoted",
    )
    _require(
        portable["selected_cross_host_runtime_claim_allowed"] is False,
        "portable successor cannot be selected by this draft",
    )
    _require(portable["promotion_inside_v0_1_allowed"] is False, "in-place promotion forbidden")

    bindings = _mapping(contract["source_lock_bindings"], "source lock bindings")
    _exact_keys(bindings, set(EXPECTED_SOURCE_LOCKS), "source lock bindings")
    for role, expected in EXPECTED_SOURCE_LOCKS.items():
        record = _mapping(bindings[role], f"{role} binding")
        for name, expected_value in expected.items():
            _require(record.get(name) == expected_value, f"{role} {name} differs")

    additions = _mapping(contract["wheel_artifact_additions"], "wheel additions")
    _exact_keys(additions, {"eclipse_sumo", "threadpoolctl"}, "wheel additions")
    threadpoolctl = _mapping(additions["threadpoolctl"], "threadpoolctl")
    _require(threadpoolctl["filename"] == "threadpoolctl-3.6.0-py3-none-any.whl", "bad audit wheel")
    _require(threadpoolctl["size_bytes"] == 18638, "threadpoolctl size differs")
    _require(
        threadpoolctl["sha256"]
        == "43a0b8fd5a2928500110039e43a5eed8480b918967083ea48dc3ab9f13c4a7fb",
        "threadpoolctl hash differs",
    )
    _require(threadpoolctl["packagetype"] == "bdist_wheel", "sdist is forbidden")
    _require(threadpoolctl["yanked"] is False, "yanked threadpoolctl artifact")
    sumo = _mapping(additions["eclipse_sumo"], "eclipse_sumo")
    _require(
        sumo["filename"]
        == "eclipse_sumo-1.25.0-py2.py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
        "SUMO wheel filename differs",
    )
    _require(sumo["size_bytes"] == 105816894, "SUMO wheel size differs")
    _require(
        sumo["sha256"] == "57bee7cd36f9859e20e2143ca67163f7aa4e8fd36f73b078af8a3b443d4845b3",
        "SUMO wheel hash differs",
    )
    _require(sumo["packagetype"] == "bdist_wheel", "SUMO sdist is forbidden")
    _require(sumo["yanked"] is False, "yanked SUMO artifact")

    scientific = _mapping(contract["scientific_environment_policy"], "environment policy")
    _require(scientific["inherited_pinn_wheel_count"] == 34, "inherited wheel count differs")
    _require(scientific["added_runtime_audit_wheel_count"] == 1, "audit wheel count differs")
    _require(scientific["exact_venv_distribution_count"] == 35, "venv count differs")
    _require(scientific["offline_install_required"] is True, "offline install required")
    _require(scientific["sdists_allowed"] is False, "sdists are forbidden")
    _require(scientific["sumo_counted_in_venv_distribution_count"] is False, "SUMO count drift")

    paths = _mapping(contract["path_environment_policy"], "path environment policy")
    _require(
        paths["pythonpath_exact_logical_components"]
        == ["SUMO_TOOLS_ROOT", "DEPLOYED_REPOSITORY_SRC_ROOT"],
        "PYTHONPATH component order differs",
    )
    _require(
        paths["pythonpath_exact_logical_rendering"]
        == "SUMO_TOOLS_ROOT:DEPLOYED_REPOSITORY_SRC_ROOT",
        "PYTHONPATH rendering differs",
    )
    static = _mapping(paths["exact_static_environment"], "static environment")
    _require(static["PATH"] == "/usr/bin:/bin", "PATH differs")
    _require(static["LD_LIBRARY_PATH"] == "", "LD_LIBRARY_PATH must be empty")
    _require(static["LD_PRELOAD"] == "", "LD_PRELOAD must be empty")

    closure = _mapping(contract["installed_closure_contract"], "installed closure")
    trees = _mapping(closure["complete_installed_trees"], "complete trees")
    _require(trees["cpython_full_tree_required"] is True, "CPython tree closure missing")
    _require(trees["venv_full_tree_required"] is True, "venv tree closure missing")
    _require(trees["sumo_full_tree_required"] is True, "SUMO tree closure missing")
    records = _mapping(closure["wheel_record_replay"], "wheel RECORD replay")
    _require(records["all_dist_info_record_entries_replayed"] is True, "RECORD replay missing")
    elf = _mapping(closure["static_elf_closure"], "ELF closure")
    _require(elf["recursive_resolution_required"] is True, "recursive ELF closure missing")
    loaded = _mapping(closure["dynamic_loaded_mapping_closure"], "loaded mappings")
    _require(loaded["same_process_proc_self_maps_required"] is True, "loaded maps missing")
    _require(loaded["pre_and_post_mapping_sets_required"] is True, "PRE/POST maps missing")

    gpu = _mapping(contract["gpu_launch_and_numeric_policy"], "GPU policy")
    _require(gpu["visible_device_count"] == 1, "one visible GPU required")
    _require(gpu["ordinal_visibility_token_allowed"] is False, "GPU ordinals forbidden")
    _require(gpu["automatic_mixed_precision_allowed"] is False, "AMP forbidden")
    _require(gpu["tf32_allowed"] is False, "TF32 forbidden")
    _require(gpu["torch_compile_allowed"] is False, "torch.compile forbidden")
    _require(gpu["default_dtype"] == "torch.float64", "default dtype differs")

    probe = _mapping(contract["zero_traffic_zero_training_probe"], "probe")
    _require(probe["role_evaluation_order"] == ["GPU2", "GPU1"], "role order differs")
    _require(
        probe["initial_provisioning_roles_under_this_lock"] == ["GPU2"],
        "GPU2-only scope differs",
    )
    _require(probe["gpu1_provisioning_under_this_lock_allowed"] is False, "GPU1 must be held")
    _require(probe["status"] == "NOT_RUN", "probe status was backfilled")
    forbidden = set(probe["forbidden_operations"])
    _require(
        {"SIMULATION_STEP", "PINN_TRAINING", "TRACI_CONNECTION_OPEN"} <= forbidden,
        "probe forbidden operations are incomplete",
    )
    for field in (
        "gpu2_probe_receipt_sha256",
        "gpu1_probe_receipt_sha256",
        "cross_role_userspace_comparison_sha256",
    ):
        _require(probe[field] is None, f"draft probe field {field} must be null")

    claim = _mapping(contract["equivalence_and_claim_boundary"], "claim boundary")
    _require(
        claim["common_userspace_implies_seven_axis_runtime_equivalence"] is False,
        "common userspace cannot imply seven-axis equivalence",
    )
    _require(claim["pool_as_interchangeable_replicates_allowed"] is False, "pooling forbidden")
    _require(claim["historically_observed_driver_versions_differ"] is True, "driver drift missing")
    _require(
        claim["historically_observed_cpu_microcode_versions_differ"] is True,
        "microcode drift missing",
    )

    canary = _mapping(contract["future_canary_boundary"], "canary boundary")
    _require(canary["canary_execution_authorized_by_this_lock"] is False, "canary unauthorized")
    _require(canary["separate_canary_only_authority_required"] is True, "canary authority missing")

    admission = _mapping(contract["admission"], "admission")
    _require(admission["decision"] == "HOLD", "admission must remain HOLD")
    _require(admission["formal_eligible"] is False, "admission cannot be formal")
    _require(admission["research_execution_authorized"] is False, "research unauthorized")
    _require(admission["fail_closed"] is True, "admission must fail closed")
    _require(admission["blockers"] == EXPECTED_BLOCKERS, "admission blockers differ")
    return contract


def _safe_relative_path(value: str) -> PurePosixPath:
    _require(type(value) is str and value != "", "source-lock path must be text")
    _require("\\" not in value and not value.startswith("/"), "unsafe source-lock path")
    path = PurePosixPath(value)
    _require(all(part not in {"", ".", ".."} for part in path.parts), "unsafe path component")
    return path


def _read_bound_file(repo: Path, relative: str, expected_size: int) -> bytes:
    pure = _safe_relative_path(relative)
    current = repo
    for index, part in enumerate(pure.parts):
        current = current / part
        try:
            metadata = os.lstat(current)
        except OSError as error:
            raise CommonRuntimeLockError("bound source-lock file is unavailable") from error
        _require(not stat.S_ISLNK(metadata.st_mode), "symlink in bound source-lock path")
        if index < len(pure.parts) - 1:
            _require(stat.S_ISDIR(metadata.st_mode), "bound source-lock parent is not directory")
        else:
            _require(stat.S_ISREG(metadata.st_mode), "bound source lock is not a regular file")
            _require(metadata.st_size == expected_size, "bound source-lock byte count differs")
    try:
        raw = current.read_bytes()
    except OSError as error:
        raise CommonRuntimeLockError("cannot read bound source-lock file") from error
    _require(len(raw) == expected_size <= MAX_FILE_BYTES, "bound source-lock size differs")
    return raw


def validate_supersession_evidence(*, repo: Path, current: bool) -> Mapping[str, Any]:
    """Validate canonical supersession bytes and the appropriate project boundary."""

    repo = repo.resolve(strict=True)
    raw = _read_bound_file(
        repo,
        SUPERSESSION_RELATIVE_PATH.as_posix(),
        EXPECTED_SUPERSESSION_BYTE_COUNT,
    )
    _require(
        sha256_bytes(raw) == EXPECTED_SUPERSESSION_SHA256,
        "supersession raw SHA-256 differs",
    )
    record = _parse_strict_json(raw, label="supersession record")
    _require(raw == _canonical_json_bytes(record), "supersession record is not canonical")
    _exact_keys(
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
        record.get("schema_version") == "PINN_GPU_RUNTIME_LOCK_SUPERSESSION-v0.1",
        "supersession schema differs",
    )
    _require(record.get("status") == "ACTIVE_SUPERSESSION_RECORD", "supersession is inactive")
    _require(
        record.get("record_id") == "pinn-gpu-runtime-v0.1-supersession-r2-2026-08-29",
        "supersession record id differs",
    )
    _require(
        record.get("reason_codes") == SUPERSESSION_REASON_CODES[1:],
        "supersession reason codes differ",
    )
    prior_record = _mapping(record.get("prior_supersession_record"), "prior supersession record")
    _exact_keys(
        prior_record,
        {
            "byte_count",
            "raw_sha256",
            "record_id",
            "schema_version",
            "source_git_blob",
            "source_git_commit",
        },
        "prior supersession record",
    )
    _require(
        prior_record.get("byte_count") == EXPECTED_PRIOR_SUPERSESSION_BYTE_COUNT
        and prior_record.get("raw_sha256") == EXPECTED_PRIOR_SUPERSESSION_SHA256,
        "prior supersession raw binding differs",
    )
    transition = _mapping(record.get("current_project_transition"), "current transition")
    _exact_keys(
        transition,
        {
            "change_type",
            "changed_dependency",
            "current_pyproject_raw_sha256",
            "current_pyproject_relative_path",
            "current_pyproject_size_bytes",
            "prior_current_pyproject_raw_sha256",
            "prior_current_pyproject_size_bytes",
        },
        "current transition",
    )
    _require(
        transition.get("current_pyproject_raw_sha256") == EXPECTED_CURRENT_PYPROJECT_SHA256
        and transition.get("current_pyproject_size_bytes") == EXPECTED_CURRENT_PYPROJECT_BYTE_COUNT
        and transition.get("current_pyproject_relative_path")
        == CURRENT_PYPROJECT_RELATIVE_PATH.as_posix(),
        "current pyproject transition binding differs",
    )
    _require(
        transition.get("prior_current_pyproject_raw_sha256")
        == EXPECTED_PRIOR_CURRENT_PYPROJECT_SHA256
        and transition.get("prior_current_pyproject_size_bytes")
        == EXPECTED_PRIOR_CURRENT_PYPROJECT_BYTE_COUNT,
        "prior-current pyproject transition binding differs",
    )
    prior_transition = _mapping(
        record.get("prior_current_project_transition"),
        "prior current transition",
    )
    _require(
        prior_transition.get("current_pyproject_raw_sha256")
        == EXPECTED_PRIOR_CURRENT_PYPROJECT_SHA256
        and prior_transition.get("current_pyproject_size_bytes")
        == EXPECTED_PRIOR_CURRENT_PYPROJECT_BYTE_COUNT,
        "prior current transition differs",
    )
    effect = _mapping(record.get("supersession_effect"), "supersession effect")
    _require(effect.get("current_project_applicable") is False, "current use was enabled")
    _require(
        effect.get("historical_bytes_remain_verifiable") is True,
        "historical verification was disabled",
    )
    _require(effect.get("in_place_upgrade_allowed") is False, "in-place upgrade was enabled")
    _require(
        effect.get("successor_candidate_formally_admitted") is False,
        "draft successor was admitted",
    )
    derived = record.get("derived_historical_locks")
    _require(type(derived) is list and len(derived) == 1, "derived lock list differs")
    _require(
        derived[0]
        == {
            "byte_count": EXPECTED_CONTRACT_BYTE_COUNT,
            "raw_sha256": EXPECTED_CONTRACT_SHA256,
            "relative_path": CONTRACT_RELATIVE_PATH.as_posix(),
        },
        "derived common runtime binding differs",
    )
    successor_record = _mapping(record.get("successor_candidate"), "successor candidate")
    _require(
        successor_record.get("byte_count") == EXPECTED_SUCCESSOR_BYTE_COUNT
        and successor_record.get("raw_sha256") == EXPECTED_SUCCESSOR_SHA256
        and successor_record.get("relative_path") == SUCCESSOR_RELATIVE_PATH.as_posix(),
        "successor candidate raw binding differs",
    )
    _require(
        successor_record.get("schema_version") == EXPECTED_SUCCESSOR_SCHEMA_VERSION
        and successor_record.get("lock_id") == EXPECTED_SUCCESSOR_LOCK_ID
        and successor_record.get("distribution_count")
        == EXPECTED_SUCCESSOR_DISTRIBUTION_COUNT
        and successor_record.get("artifact_count") == EXPECTED_SUCCESSOR_ARTIFACT_COUNT,
        "successor candidate identity differs",
    )
    _require(
        successor_record.get("status") == "DRAFT_BYTES_FROZEN_NOT_STAGED"
        and successor_record.get("formal_eligible") is False
        and successor_record.get("research_execution_authorized") is False,
        "successor candidate authority boundary differs",
    )

    historical_project = _read_bound_file(
        repo,
        HISTORICAL_PYPROJECT_RELATIVE_PATH.as_posix(),
        EXPECTED_HISTORICAL_PYPROJECT_BYTE_COUNT,
    )
    _require(
        sha256_bytes(historical_project) == EXPECTED_HISTORICAL_PYPROJECT_SHA256,
        "historical pyproject SHA-256 differs",
    )
    if current:
        current_project = _read_bound_file(
            repo,
            CURRENT_PYPROJECT_RELATIVE_PATH.as_posix(),
            EXPECTED_CURRENT_PYPROJECT_BYTE_COUNT,
        )
        _require(
            sha256_bytes(current_project) == EXPECTED_CURRENT_PYPROJECT_SHA256,
            "current pyproject SHA-256 is not covered by supersession",
        )
        successor = _read_bound_file(
            repo,
            SUCCESSOR_RELATIVE_PATH.as_posix(),
            EXPECTED_SUCCESSOR_BYTE_COUNT,
        )
        _require(
            sha256_bytes(successor) == EXPECTED_SUCCESSOR_SHA256,
            "successor candidate raw SHA-256 differs",
        )
    return record


def _validate_cpython_source_lock(value: Mapping[str, Any]) -> None:
    _require(
        value.get("schema_version") == "CPYTHON_LINUX_ARTIFACT_LOCK-v0.1",
        "CPython schema differs",
    )
    _require(value.get("status") == "DRAFT_NOT_PROVISIONED", "CPython status differs")
    _require(value.get("formal_eligible") is False, "CPython draft was promoted")
    candidate = _mapping(value.get("selected_candidate"), "CPython candidate")
    _require(
        candidate.get("sha256")
        == "69dfac9d0f15a0b9281a38486f212cbf76421609228c184dc0d34a0533d57ba6",
        "CPython archive differs",
    )
    target = _mapping(value.get("research_target"), "CPython target")
    _require(target.get("project_minimum_glibc") == "2.28", "CPython glibc floor differs")


def _validate_pinn_source_lock(value: Mapping[str, Any]) -> None:
    _require(value.get("schema_version") == "PINN_GPU_RUNTIME_LOCK-v0.1", "PINN schema differs")
    _require(value.get("status") == "DRAFT_NOT_PROVISIONED", "PINN status differs")
    _require(value.get("formal_eligible") is False, "PINN draft was promoted")
    closure = _mapping(value.get("wheel_closure"), "PINN wheel closure")
    records = closure.get("wheel_records")
    _require(type(records) is list and len(records) == 34, "PINN wheel record count differs")
    _require(closure.get("record_count") == 34, "PINN declared wheel count differs")
    by_name: dict[str, Mapping[str, Any]] = {}
    for item in records:
        record = _mapping(item, "PINN wheel record")
        name = record.get("name")
        _require(type(name) is str and name not in by_name, "duplicate PINN wheel")
        _require(
            type(record.get("filename")) is str and record["filename"].endswith(".whl"),
            "sdist in PINN lock",
        )
        _require(
            type(record.get("sha256")) is str and len(record["sha256"]) == 64,
            "bad PINN wheel hash",
        )
        by_name[name] = record
    _require("threadpoolctl" not in by_name, "source PINN lock was rewritten")
    _require(by_name["pandas"].get("version") == "2.3.3", "Pandas lock differs")
    _require(by_name["torch"].get("version") == "2.6.0+cu118", "Torch lock differs")
    _require(
        by_name["torch"].get("sha256")
        == "3e73419aab6dbcd888a3cc6a00d1f52f5950d918d7289ea6aeae751346613edc",
        "Torch wheel differs",
    )


def _validate_sumo_source_lock(value: Mapping[str, Any]) -> None:
    _require(
        value.get("schema_version") == "T2-SUMO-SERVER-RUNTIME-LOCK-v0.1.1",
        "SUMO schema differs",
    )
    _require(value.get("status") == "DRAFT_NOT_RUN", "SUMO status differs")
    _require(value.get("research_authorized") is False, "SUMO draft was authorized")
    records = value.get("artifact_records")
    _require(type(records) is list, "SUMO artifact records missing")
    observed = {
        item.get("artifact_id"): item.get("sha256") for item in records if type(item) is dict
    }
    expected = {
        "SUMO_125_SUMO_ELF": "19a464e239897f301436ede0a8a26ce5b84b6445d1fefb416625cf2f7d3adb85",
        "SUMO_125_NETCONVERT_ELF": (
            "a2a34bf584871b2128424130f14aa466b251cd6bd6e7efaeed44cd75e5358fa9"
        ),
        "SUMO_125_DUAROUTER_ELF": (
            "6159b1b9cc5333e362ea01b9b3d79c4d6f32a88ac9d4b720f55adffcdaafa7ec"
        ),
    }
    _require(
        all(observed.get(key) == digest for key, digest in expected.items()),
        "SUMO artifact differs",
    )


def validate_contract_bytes(raw: bytes, *, repo: Path) -> Mapping[str, Any]:
    """Validate exact historical contract bytes and all three historical sources."""

    _require(len(raw) == EXPECTED_CONTRACT_BYTE_COUNT, "contract byte count differs")
    _require(sha256_bytes(raw) == EXPECTED_CONTRACT_SHA256, "contract raw SHA-256 differs")
    contract = _parse_strict_json(raw, label="integrated contract")
    validate_contract_object(contract)
    repo = repo.resolve(strict=True)
    _require(repo.is_dir(), "repository root is not a directory")
    parsed: dict[str, Mapping[str, Any]] = {}
    bindings = contract["source_lock_bindings"]
    for role, expected in EXPECTED_SOURCE_LOCKS.items():
        record = bindings[role]
        raw_source = _read_bound_file(repo, record["relative_path"], record["byte_count"])
        _require(sha256_bytes(raw_source) == record["raw_sha256"], f"{role} raw SHA-256 differs")
        _require(record["raw_sha256"] == expected["raw_sha256"], f"{role} authority differs")
        parsed[role] = _parse_strict_json(raw_source, label=f"{role} source lock")
    _validate_cpython_source_lock(parsed["cpython"])
    _validate_pinn_source_lock(parsed["pinn"])
    _validate_sumo_source_lock(parsed["sumo"])
    return contract


def validate_historical_contract_file(*, repo: Path) -> Mapping[str, Any]:
    repo = repo.resolve(strict=True)
    raw = _read_bound_file(repo, CONTRACT_RELATIVE_PATH.as_posix(), EXPECTED_CONTRACT_BYTE_COUNT)
    return validate_contract_bytes(raw, repo=repo)


def validate_contract_file(*, repo: Path) -> Mapping[str, Any]:
    """Validate current transition evidence, then reject superseded v0.1."""

    validate_historical_contract_file(repo=repo)
    validate_supersession_evidence(repo=repo, current=True)
    raise CommonRuntimeSupersededError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument(
        "--historical-bytes-only",
        action="store_true",
        help="verify immutable v0.1 bytes without claiming current-project applicability",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.historical_bytes_only:
            contract = validate_historical_contract_file(repo=args.repo)
            validate_supersession_evidence(repo=args.repo, current=False)
        else:
            contract = validate_contract_file(repo=args.repo)
    except CommonRuntimeSupersededError as error:
        print(
            json.dumps(
                {
                    "contract_raw_sha256": EXPECTED_CONTRACT_SHA256,
                    "current_project_applicable": False,
                    "formal_eligible": False,
                    "historical_bytes_remain_verifiable": True,
                    "reason_codes": list(error.reason_codes),
                    "research_execution_authorized": False,
                    "status": "SUPERSEDED_HISTORICAL_COMMON_RUNTIME",
                    "successor_candidate_formally_admitted": False,
                    "supersession_sha256": EXPECTED_SUPERSESSION_SHA256,
                    "validation": "REJECT_CURRENT_SUPERSEDED",
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )
        return 3
    except (CommonRuntimeLockError, OSError) as error:
        print(
            json.dumps(
                {
                    "current_project_applicable": False,
                    "formal_eligible": False,
                    "status": "FAIL_CLOSED",
                    "error": str(error),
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
                "contract_raw_sha256": EXPECTED_CONTRACT_SHA256,
                "current_project_applicable": False,
                "formal_eligible": False,
                "gpu1_compatible_with_selected_glibc_floor": False,
                "historical_bytes_only": True,
                "initial_diagnostic_role": "GPU2",
                "probe_status": contract["zero_traffic_zero_training_probe"]["status"],
                "research_execution_authorized": False,
                "source_lock_raw_bytes_verified": True,
                "status": "HISTORICAL_BYTES_VERIFIED_SUPERSEDED",
                "supersession_sha256": EXPECTED_SUPERSESSION_SHA256,
                "validation": "PASS_HISTORICAL_BYTES_ONLY",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
