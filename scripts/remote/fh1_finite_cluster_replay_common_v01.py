"""Strict, standard-library contracts for fixed F-H1 server replay v0.1."""

from __future__ import annotations

import json
import os
import re
import stat
import sys
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

if __package__:
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        require_exact_keys,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        write_exclusive,
    )
else:  # pragma: no cover - direct CLI import path
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        require_exact_keys,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        write_exclusive,
    )


REPLAY_PLAN_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-SERVER-REPLAY-PLAN-v0.1"
SCIENTIFIC_MANIFEST_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-SCIENTIFIC-MANIFEST-v0.1"
BUNDLE_MANIFEST_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-SERVER-BUNDLE-MANIFEST-v0.1"
REPLAY_ARTIFACT_PURPOSE = "ZERO_OUTCOME_NON_AUTHORIZING_FINITE_CLUSTER_SERVER_REPLAY"

REPLAY_PLAN_FILE_NAME = "replay_plan.json"
REFERENCE_PROJECTION_FILE_NAME = "reference_projection.json"
COMPUTE_ENVIRONMENT_FILE_NAME = "compute_environment_record.json"
ENVIRONMENT_PRE_FILE_NAME = COMPUTE_ENVIRONMENT_FILE_NAME
ENVIRONMENT_POST_FILE_NAME = "environment_post.json"
ENVIRONMENT_WORKLOAD_FILE_NAME = "environment_workload.json"
ENVIRONMENT_PAIR_FILE_NAME = "environment_pair.json"
WORKLOAD_COMMAND_FILE_NAME = "workload_command.json"
SCENARIO_FILE_NAME = "scenario.json"
RESULT_FILE_NAME = "result.json"
SEMANTIC_PROJECTION_FILE_NAME = "semantic_projection.json"
SEMANTIC_COMPARISON_FILE_NAME = "semantic_comparison.json"
SCIENTIFIC_MANIFEST_FILE_NAME = "scientific_artifact_manifest.json"
RUNNER_RECEIPT_FILE_NAME = "runner_receipt.json"
BUNDLE_MANIFEST_FILE_NAME = "bundle_manifest.json"
RUNNER_RECEIPT_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-SERVER-RUNNER-RECEIPT-v0.1"
WORKLOAD_COMMAND_SCHEMA_VERSION = "FH1-FINITE-CLUSTER-FIXED-WORKLOAD-COMMAND-v0.1"
WORKLOAD_COMMAND_OPERATION = "MATERIALIZE_AND_RUN_FH1_FINITE_CLUSTER_POWER_V01"
WORKLOAD_COMMAND_ENTRYPOINT = "scripts/remote/run_fh1_finite_cluster_power_v01.py"
ENVIRONMENT_CONTRACT_RELATIVE_PATH = (
    "configs/environments/compute_environment_identity_contract_v0.3.json"
)
TRACKED_RUNTIME_RELATIVE_PATHS = (
    "src/cascade_pinn/evaluation/fh1_finite_cluster_power_lab.py",
    "src/cascade_pinn/evaluation/fh1_finite_cluster_server_bundle.py",
    "src/cascade_pinn/evaluation/fh1_finite_cluster_inference.py",
    "scripts/remote/fh1_finite_cluster_replay_common_v01.py",
    WORKLOAD_COMMAND_ENTRYPOINT,
    "scripts/remote/compute_audit_common.py",
    "scripts/remote/compute_trusted_run_common_v03.py",
    "scripts/remote/collect_compute_environment_v01.py",
    "scripts/remote/collect_compute_environment_v03.py",
    "scripts/remote/verify_compute_environment_v03.py",
    ENVIRONMENT_CONTRACT_RELATIVE_PATH,
)

SOURCE_MATERIAL_FILE_NAMES = (
    "commit.raw",
    "object_format.raw",
    "status.raw",
    "tree.raw",
    "top_level.raw",
)
SOURCE_PRE_RELATIVE_PATHS = tuple(f"source_pre/{name}" for name in SOURCE_MATERIAL_FILE_NAMES)
SOURCE_POST_RELATIVE_PATHS = tuple(f"source_post/{name}" for name in SOURCE_MATERIAL_FILE_NAMES)

SCIENTIFIC_ARTIFACT_RELATIVE_PATHS = (
    COMPUTE_ENVIRONMENT_FILE_NAME,
    REFERENCE_PROJECTION_FILE_NAME,
    REPLAY_PLAN_FILE_NAME,
    RESULT_FILE_NAME,
    SCENARIO_FILE_NAME,
    SEMANTIC_COMPARISON_FILE_NAME,
    SEMANTIC_PROJECTION_FILE_NAME,
)
PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS = tuple(
    sorted(
        (
            *SCIENTIFIC_ARTIFACT_RELATIVE_PATHS,
            *SOURCE_PRE_RELATIVE_PATHS,
            *SOURCE_POST_RELATIVE_PATHS,
            ENVIRONMENT_PAIR_FILE_NAME,
            ENVIRONMENT_POST_FILE_NAME,
            ENVIRONMENT_WORKLOAD_FILE_NAME,
            RUNNER_RECEIPT_FILE_NAME,
            SCIENTIFIC_MANIFEST_FILE_NAME,
            WORKLOAD_COMMAND_FILE_NAME,
        )
    )
)
REQUIRED_OUTPUT_RELATIVE_PATHS = tuple(
    sorted((*PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS, BUNDLE_MANIFEST_FILE_NAME))
)
RUNNER_RECEIPT_BOUND_RELATIVE_PATHS = tuple(
    path for path in PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS if path != RUNNER_RECEIPT_FILE_NAME
)

AUTHORITY_FLAGS: Final = MappingProxyType(
    {
        "automatic_method_selection_authorized": False,
        "automatic_sample_size_freeze_authorized": False,
        "confirmatory_inference_authorized": False,
        "finite_cluster_method_validated": False,
        "locked_outcomes_accessed": False,
        "production_workflow_operating_characteristics_established": False,
        "publication_claim_authorized": False,
        "scientific_claim_established": False,
        "scientific_design_passed": False,
        "scientific_repeatability_assessment_available": False,
    }
)
POOLING_FLAGS: Final = MappingProxyType(
    {
        "cross_machine_replicate_pooling_allowed": False,
        "duplicate_seed_replicate_pooling_allowed": False,
        "machine_count_contributes_to_scientific_n": False,
        "semantic_comparison_is_aggregation": False,
        "semantic_comparison_authorizes_pooling": False,
    }
)
FIXED_CPU_ENVIRONMENT: Final = MappingProxyType(
    {
        "BLIS_NUM_THREADS": "1",
        "CUBLAS_WORKSPACE_CONFIG": ":4096:8",
        "CUDA_VISIBLE_DEVICES": "",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "MKL_DYNAMIC": "FALSE",
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
        "OMP_DYNAMIC": "FALSE",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
        "PYTHONINTMAXSTRDIGITS": "4300",
        "PYTHONNOUSERSITE": "1",
        "PYTHONPATH": "",
        "TZ": "UTC",
        "VECLIB_MAXIMUM_THREADS": "1",
    }
)

_MAX_PLAN_BYTES = 1_000_000
_MAX_MANIFEST_BYTES = 16_000_000
_MAX_PROJECTION_BYTES = 16_000_000
_MAX_ARTIFACT_BYTES = 16_000_000
_MAX_JSON_DEPTH = 128
_MAX_JSON_NODES = 2_000_000
_SOURCE_COMMIT_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
_COMPARISON_KEY_FIELDS = {
    "design_plan_sha256",
    "monte_carlo_seed",
    "scenario_configuration_sha256",
    "scenario_source_sha256",
    "simulation_code_sha256",
}


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ComputeAuditError("duplicate JSON object key is forbidden")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise ComputeAuditError(f"non-finite JSON constant is forbidden: {value}")


def _assert_json_limits(value: object, *, name: str) -> None:
    pending = [(value, 0)]
    nodes = 0
    while pending:
        current, depth = pending.pop()
        nodes += 1
        if nodes > _MAX_JSON_NODES:
            raise ComputeAuditError(f"{name} exceeds the JSON node cap")
        if type(current) is dict:
            if depth >= _MAX_JSON_DEPTH:
                raise ComputeAuditError(f"{name} exceeds the JSON depth cap")
            pending.extend((child, depth + 1) for child in current.values())
        elif type(current) is list:
            if depth >= _MAX_JSON_DEPTH:
                raise ComputeAuditError(f"{name} exceeds the JSON depth cap")
            pending.extend((child, depth + 1) for child in current)


def _load_canonical_object(raw: bytes, *, name: str, maximum_bytes: int) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError(f"{name} raw value must be exact bytes")
    if not raw or len(raw) > maximum_bytes:
        raise ComputeAuditError(f"{name} is empty or exceeds its byte cap")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise ComputeAuditError(f"{name} contains a BOM or CR byte")
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except ComputeAuditError:
        raise
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ComputeAuditError(f"{name} is not strict UTF-8 JSON") from exc
    _assert_json_limits(value, name=name)
    if type(value) is not dict:
        raise ComputeAuditError(f"{name} must be a JSON object")
    if canonical_json_bytes(value) != raw:
        raise ComputeAuditError(f"{name} is not canonical JSON with one terminal LF")
    return value


def _require_exact_false_flags(
    value: object, expected: Mapping[str, bool], *, name: str
) -> dict[str, Any]:
    flags = require_exact_keys(value, expected, name=name)
    if any(flags[key] is not False for key in expected):
        raise ComputeAuditError(f"{name} must remain exact false")
    return flags


def load_fh1_finite_cluster_replay_plan_v01(
    raw: bytes,
    *,
    expected_plan_sha256: str,
) -> dict[str, Any]:
    """Load an independently digest-bound, fixed-purpose replay plan."""

    require_sha256(expected_plan_sha256, name="expected replay-plan SHA-256")
    if sha256_bytes(raw) != expected_plan_sha256:
        raise ComputeAuditError("replay-plan bytes differ from the independent expected digest")
    plan = _load_canonical_object(raw, name="F-H1 replay plan", maximum_bytes=_MAX_PLAN_BYTES)
    require_exact_keys(
        plan,
        {
            "artifact_purpose",
            "authority",
            "comparison_policy",
            "environment_profile",
            "execution_policy",
            "expected_comparison_key",
            "formal_admission",
            "pooling",
            "reference_projection",
            "required_output_relative_paths",
            "run_id",
            "schema_version",
            "source_commit",
            "workload_id",
        },
        name="F-H1 replay plan",
    )
    if (
        plan["schema_version"] != REPLAY_PLAN_SCHEMA_VERSION
        or plan["artifact_purpose"] != REPLAY_ARTIFACT_PURPOSE
        or plan["environment_profile"] != "STRICT_CPU_REF"
        or plan["formal_admission"] is not False
    ):
        raise ComputeAuditError("F-H1 replay-plan identity or formal status drifted")
    _require_exact_false_flags(plan["authority"], AUTHORITY_FLAGS, name="plan authority")
    _require_exact_false_flags(plan["pooling"], POOLING_FLAGS, name="plan pooling")
    require_identifier(plan["run_id"], name="run id")
    require_identifier(plan["workload_id"], name="workload id")
    source_commit = plan["source_commit"]
    if type(source_commit) is not str or _SOURCE_COMMIT_RE.fullmatch(source_commit) is None:
        raise ComputeAuditError("source commit must be a full lowercase Git object ID")

    reference = require_exact_keys(
        plan["reference_projection"],
        {"file_name", "sha256"},
        name="reference projection binding",
    )
    require_identifier(reference["file_name"], name="reference projection file name")
    if reference["file_name"] != REFERENCE_PROJECTION_FILE_NAME:
        raise ComputeAuditError("reference projection file name differs from the fixed contract")
    require_sha256(reference["sha256"], name="reference projection SHA-256")

    comparison_key = require_exact_keys(
        plan["expected_comparison_key"],
        _COMPARISON_KEY_FIELDS,
        name="expected semantic comparison key",
    )
    for field in _COMPARISON_KEY_FIELDS - {"monte_carlo_seed"}:
        require_sha256(comparison_key[field], name=f"expected {field}")
    seed = require_int(
        comparison_key["monte_carlo_seed"],
        name="expected Monte Carlo seed",
        minimum=0,
    )
    if seed > 2**63 - 1:
        raise ComputeAuditError("expected Monte Carlo seed exceeds the registered range")

    policy = require_exact_keys(
        plan["execution_policy"],
        {
            "arbitrary_command_surface_present",
            "fixed_environment",
            "fresh_process_required",
            "linux_only",
            "output_directory_must_be_new_and_outside_repository",
            "pycache_prefix_policy",
            "source_clean_exact_head_pre_post_required",
        },
        name="fixed execution policy",
    )
    if (
        policy["arbitrary_command_surface_present"] is not False
        or policy["fresh_process_required"] is not True
        or policy["linux_only"] is not True
        or policy["output_directory_must_be_new_and_outside_repository"] is not True
        or policy["pycache_prefix_policy"] != "DERIVED_NEW_OUTSIDE_REPO_SIBLING_OF_OUTPUT_DIR"
        or policy["source_clean_exact_head_pre_post_required"] is not True
        or type(policy["fixed_environment"]) is not dict
        or policy["fixed_environment"] != dict(FIXED_CPU_ENVIRONMENT)
        or any(type(value) is not str for value in policy["fixed_environment"].values())
    ):
        raise ComputeAuditError("fixed execution policy drifted")
    comparison_policy = require_exact_keys(
        plan["comparison_policy"],
        {
            "comparable_difference_recorded_not_pooled",
            "scientific_repeatability_assessment_available",
            "incomparable_result_is_technical_failure",
            "numerical_inadequacy_is_technical_failure",
        },
        name="comparison policy",
    )
    if (
        comparison_policy["comparable_difference_recorded_not_pooled"] is not True
        or comparison_policy["incomparable_result_is_technical_failure"] is not True
        or comparison_policy["numerical_inadequacy_is_technical_failure"] is not False
        or comparison_policy["scientific_repeatability_assessment_available"] is not False
    ):
        raise ComputeAuditError("comparison policy drifted")
    if plan["required_output_relative_paths"] != list(REQUIRED_OUTPUT_RELATIVE_PATHS):
        raise ComputeAuditError("required F-H1 output inventory drifted")
    return plan


def build_fh1_workload_command_v01(
    *,
    plan: Mapping[str, Any],
    replay_plan_sha256: str,
) -> bytes:
    """Build the only workload-command record accepted by the fixed runner."""

    require_sha256(replay_plan_sha256, name="replay-plan SHA-256")
    if type(plan) is not dict:
        raise TypeError("plan must be the exact object returned by the plan loader")
    reference_sha256 = require_sha256(
        plan["reference_projection"]["sha256"],
        name="reference projection SHA-256",
    )
    source_commit = plan["source_commit"]
    if type(source_commit) is not str or _SOURCE_COMMIT_RE.fullmatch(source_commit) is None:
        raise ComputeAuditError("workload-command source commit is invalid")
    require_identifier(plan["run_id"], name="run id")
    require_identifier(plan["workload_id"], name="workload id")
    return canonical_json_bytes(
        {
            "arbitrary_command_surface_present": False,
            "artifact_purpose": REPLAY_ARTIFACT_PURPOSE,
            "authority": dict(AUTHORITY_FLAGS),
            "fixed_entrypoint": WORKLOAD_COMMAND_ENTRYPOINT,
            "formal_admission": False,
            "operation": WORKLOAD_COMMAND_OPERATION,
            "pooling": dict(POOLING_FLAGS),
            "reference_projection_sha256": reference_sha256,
            "replay_plan_sha256": replay_plan_sha256,
            "run_id": plan["run_id"],
            "schema_version": WORKLOAD_COMMAND_SCHEMA_VERSION,
            "shell": False,
            "source_commit": source_commit,
            "workload_id": plan["workload_id"],
        }
    )


def load_fh1_workload_command_v01(
    raw: bytes,
    *,
    plan: Mapping[str, Any],
    expected_replay_plan_sha256: str,
) -> dict[str, Any]:
    """Rebuild and exactly compare the fixed workload-command record."""

    command = _load_canonical_object(
        raw,
        name="F-H1 fixed workload command",
        maximum_bytes=_MAX_PLAN_BYTES,
    )
    expected_raw = build_fh1_workload_command_v01(
        plan=plan,
        replay_plan_sha256=expected_replay_plan_sha256,
    )
    if raw != expected_raw:
        raise ComputeAuditError("workload command differs from the fixed rebuilt payload")
    return command


def load_manifest_bound_reference_projection_v01(
    raw: bytes,
    *,
    plan: Mapping[str, Any],
) -> Any:
    """Load transport projection bytes using only the plan's independent digest."""

    if type(raw) is not bytes or not raw or len(raw) > _MAX_PROJECTION_BYTES:
        raise ComputeAuditError("reference projection is empty or exceeds its byte cap")
    if type(plan) is not dict:
        raise TypeError("plan must be the exact object returned by the plan loader")
    expected = require_sha256(
        plan["reference_projection"]["sha256"],
        name="reference projection SHA-256",
    )
    if sha256_bytes(raw) != expected:
        raise ComputeAuditError("reference projection differs from the replay plan")
    module = __import__(
        "cascade_pinn.evaluation.fh1_finite_cluster_server_bundle",
        fromlist=["load_fh1_finite_cluster_server_semantic_projection_v01"],
    )
    return module.load_fh1_finite_cluster_server_semantic_projection_v01(
        raw,
        expected_projection_sha256=expected,
    )


def _artifact_entries(
    artifacts: Mapping[str, bytes], expected_paths: tuple[str, ...]
) -> list[dict[str, Any]]:
    if type(artifacts) is not dict or set(artifacts) != set(expected_paths):
        raise ComputeAuditError("artifact inventory differs from the fixed F-H1 contract")
    entries: list[dict[str, Any]] = []
    for path in sorted(artifacts):
        raw = artifacts[path]
        empty_allowed = path in {"source_pre/status.raw", "source_post/status.raw"}
        if (
            type(raw) is not bytes
            or len(raw) > _MAX_ARTIFACT_BYTES
            or (not raw and not empty_allowed)
        ):
            raise ComputeAuditError(f"artifact {path!r} is empty or exceeds its byte cap")
        entries.append(
            {
                "byte_length": len(raw),
                "relative_path": path,
                "sha256": sha256_bytes(raw),
            }
        )
    return entries


def _validate_artifact_entries(
    entries: object,
    *,
    artifacts: Mapping[str, bytes],
    expected_paths: tuple[str, ...],
) -> None:
    expected = _artifact_entries(artifacts, expected_paths)
    if type(entries) is not list or entries != expected:
        raise ComputeAuditError("manifest entries differ from exact artifact bytes")


def build_fh1_scientific_artifact_manifest_v01(
    artifacts: Mapping[str, bytes],
    *,
    replay_plan_sha256: str,
) -> bytes:
    require_sha256(replay_plan_sha256, name="replay-plan SHA-256")
    return canonical_json_bytes(
        {
            "artifact_purpose": REPLAY_ARTIFACT_PURPOSE,
            "artifacts": _artifact_entries(artifacts, SCIENTIFIC_ARTIFACT_RELATIVE_PATHS),
            "authority": dict(AUTHORITY_FLAGS),
            "complete_recursive_enumeration": True,
            "formal_admission": False,
            "pooling": dict(POOLING_FLAGS),
            "replay_plan_sha256": replay_plan_sha256,
            "schema_version": SCIENTIFIC_MANIFEST_SCHEMA_VERSION,
        }
    )


def replay_fh1_scientific_artifact_manifest_v01(
    raw: bytes,
    *,
    expected_manifest_sha256: str,
    artifacts: Mapping[str, bytes],
    expected_replay_plan_sha256: str,
) -> dict[str, Any]:
    require_sha256(expected_manifest_sha256, name="expected scientific-manifest SHA-256")
    require_sha256(expected_replay_plan_sha256, name="expected replay-plan SHA-256")
    if sha256_bytes(raw) != expected_manifest_sha256:
        raise ComputeAuditError("scientific manifest differs from its independent digest")
    manifest = _load_canonical_object(
        raw,
        name="F-H1 scientific artifact manifest",
        maximum_bytes=_MAX_MANIFEST_BYTES,
    )
    require_exact_keys(
        manifest,
        {
            "artifact_purpose",
            "artifacts",
            "authority",
            "complete_recursive_enumeration",
            "formal_admission",
            "pooling",
            "replay_plan_sha256",
            "schema_version",
        },
        name="F-H1 scientific artifact manifest",
    )
    if (
        manifest["schema_version"] != SCIENTIFIC_MANIFEST_SCHEMA_VERSION
        or manifest["artifact_purpose"] != REPLAY_ARTIFACT_PURPOSE
        or manifest["complete_recursive_enumeration"] is not True
        or manifest["formal_admission"] is not False
        or manifest["replay_plan_sha256"] != expected_replay_plan_sha256
    ):
        raise ComputeAuditError("scientific-manifest identity or binding drifted")
    _require_exact_false_flags(manifest["authority"], AUTHORITY_FLAGS, name="manifest authority")
    _require_exact_false_flags(manifest["pooling"], POOLING_FLAGS, name="manifest pooling")
    _validate_artifact_entries(
        manifest["artifacts"],
        artifacts=artifacts,
        expected_paths=SCIENTIFIC_ARTIFACT_RELATIVE_PATHS,
    )
    return manifest


def build_fh1_bundle_manifest_v01(
    artifacts: Mapping[str, bytes],
    *,
    replay_plan_sha256: str,
    scientific_manifest_sha256: str,
) -> bytes:
    require_sha256(replay_plan_sha256, name="replay-plan SHA-256")
    require_sha256(scientific_manifest_sha256, name="scientific-manifest SHA-256")
    return canonical_json_bytes(
        {
            "artifact_purpose": REPLAY_ARTIFACT_PURPOSE,
            "artifacts": _artifact_entries(artifacts, PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS),
            "authority": dict(AUTHORITY_FLAGS),
            "complete": True,
            "formal_admission": False,
            "pooling": dict(POOLING_FLAGS),
            "replay_plan_sha256": replay_plan_sha256,
            "required_output_relative_paths": list(REQUIRED_OUTPUT_RELATIVE_PATHS),
            "schema_version": BUNDLE_MANIFEST_SCHEMA_VERSION,
            "scientific_manifest_sha256": scientific_manifest_sha256,
        }
    )


def replay_fh1_bundle_manifest_v01(
    raw: bytes,
    *,
    expected_bundle_manifest_sha256: str,
    artifacts: Mapping[str, bytes],
    expected_replay_plan_sha256: str,
    expected_scientific_manifest_sha256: str,
) -> dict[str, Any]:
    require_sha256(expected_bundle_manifest_sha256, name="expected bundle-manifest SHA-256")
    require_sha256(expected_replay_plan_sha256, name="expected replay-plan SHA-256")
    require_sha256(expected_scientific_manifest_sha256, name="expected scientific SHA-256")
    if sha256_bytes(raw) != expected_bundle_manifest_sha256:
        raise ComputeAuditError("bundle manifest differs from its independent digest")
    manifest = _load_canonical_object(
        raw,
        name="F-H1 bundle manifest",
        maximum_bytes=_MAX_MANIFEST_BYTES,
    )
    require_exact_keys(
        manifest,
        {
            "artifact_purpose",
            "artifacts",
            "authority",
            "complete",
            "formal_admission",
            "pooling",
            "replay_plan_sha256",
            "required_output_relative_paths",
            "schema_version",
            "scientific_manifest_sha256",
        },
        name="F-H1 bundle manifest",
    )
    if (
        manifest["schema_version"] != BUNDLE_MANIFEST_SCHEMA_VERSION
        or manifest["artifact_purpose"] != REPLAY_ARTIFACT_PURPOSE
        or manifest["complete"] is not True
        or manifest["formal_admission"] is not False
        or manifest["replay_plan_sha256"] != expected_replay_plan_sha256
        or manifest["scientific_manifest_sha256"] != expected_scientific_manifest_sha256
        or manifest["required_output_relative_paths"] != list(REQUIRED_OUTPUT_RELATIVE_PATHS)
    ):
        raise ComputeAuditError("bundle-manifest identity or binding drifted")
    _require_exact_false_flags(manifest["authority"], AUTHORITY_FLAGS, name="bundle authority")
    _require_exact_false_flags(manifest["pooling"], POOLING_FLAGS, name="bundle pooling")
    _validate_artifact_entries(
        manifest["artifacts"],
        artifacts=artifacts,
        expected_paths=PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS,
    )
    return manifest


def read_stable_regular_file_v01(
    path: Path,
    *,
    name: str,
    maximum_bytes: int = _MAX_ARTIFACT_BYTES,
) -> tuple[bytes, tuple[int, ...]]:
    """Read one bounded no-follow regular file and retain a replay signature."""

    if not isinstance(path, Path):
        raise TypeError(f"{name} path must have exact type pathlib.Path")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ComputeAuditError(f"cannot open {name} as a no-follow regular file") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ComputeAuditError(f"{name} must be a regular file")
        if not 0 < before.st_size <= maximum_bytes:
            raise ComputeAuditError(f"{name} is empty or exceeds its byte cap")
        chunks: list[bytes] = []
        remaining = maximum_bytes + 1
        while remaining:
            chunk = os.read(descriptor, min(1_048_576, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    raw = b"".join(chunks)
    signature = (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
        before.st_mode,
        before.st_nlink,
    )
    after_signature = (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
        after.st_mode,
        after.st_nlink,
    )
    if before.st_nlink != 1:
        raise ComputeAuditError(f"{name} must not have multiple hard links")
    if signature != after_signature or len(raw) != before.st_size:
        raise ComputeAuditError(f"{name} changed while it was read")
    return raw, signature


def require_stable_regular_file_v01(
    path: Path,
    *,
    name: str,
    expected_raw: bytes,
    expected_signature: tuple[int, ...],
    maximum_bytes: int = _MAX_ARTIFACT_BYTES,
) -> None:
    raw, signature = read_stable_regular_file_v01(
        path,
        name=name,
        maximum_bytes=maximum_bytes,
    )
    if raw != expected_raw or signature != expected_signature:
        raise ComputeAuditError(f"{name} changed during the replay run")


_RUNNER_FIXED_FORMAL_BLOCKERS = (
    "GENERAL_V03_FORMAL_ADMISSION_NOT_CLAIMED",
    "INDEPENDENT_CLEAN_PROCESS_REPLAY_RECEIPT_NOT_VERIFIED",
)


def source_material_to_artifacts_v01(
    raws: Mapping[str, bytes],
    *,
    phase: str,
) -> dict[str, bytes]:
    """Map the complete trusted-run Git snapshot into fixed bundle paths."""

    if phase not in {"source_pre", "source_post"}:
        raise ComputeAuditError("source material phase must be source_pre or source_post")
    if type(raws) is not dict or set(raws) != set(SOURCE_MATERIAL_FILE_NAMES):
        raise ComputeAuditError("source material file set differs from the fixed Git snapshot")
    artifacts: dict[str, bytes] = {}
    for name in SOURCE_MATERIAL_FILE_NAMES:
        raw = raws[name]
        if type(raw) is not bytes or (not raw and name != "status.raw"):
            raise ComputeAuditError("source material contains invalid raw bytes")
        artifacts[f"{phase}/{name}"] = raw
    return artifacts


def source_material_from_artifacts_v01(
    artifacts: Mapping[str, bytes],
    *,
    phase: str,
) -> dict[str, bytes]:
    """Recover the complete raw Git snapshot from a fixed bundle mapping."""

    if phase not in {"source_pre", "source_post"}:
        raise ComputeAuditError("source material phase must be source_pre or source_post")
    expected = {f"{phase}/{name}" for name in SOURCE_MATERIAL_FILE_NAMES}
    selected = {key: value for key, value in artifacts.items() if key.startswith(f"{phase}/")}
    if set(selected) != expected:
        raise ComputeAuditError("bundle source material file set is incomplete")
    return {name: selected[f"{phase}/{name}"] for name in SOURCE_MATERIAL_FILE_NAMES}


def _trusted_source_module() -> Any:
    if __package__:
        return __import__(
            "scripts.remote.compute_trusted_run_common_v03",
            fromlist=["replay_source_material"],
        )
    return __import__("compute_trusted_run_common_v03", fromlist=["replay_source_material"])


def _environment_verifier_module() -> Any:
    if __package__:
        return __import__(
            "scripts.remote.verify_compute_environment_v03",
            fromlist=["verify_pair_artifact", "verify_workload_receipt"],
        )
    return __import__(
        "verify_compute_environment_v03",
        fromlist=["verify_pair_artifact", "verify_workload_receipt"],
    )


def _validated_source_context(
    artifacts: Mapping[str, bytes],
    *,
    replay_plan_sha256: str,
) -> tuple[dict[str, Any], Path, dict[str, dict[str, str]], Any]:
    plan = load_fh1_finite_cluster_replay_plan_v01(
        artifacts[REPLAY_PLAN_FILE_NAME],
        expected_plan_sha256=replay_plan_sha256,
    )
    expected_commit = plan["source_commit"]
    pre_raws = source_material_from_artifacts_v01(artifacts, phase="source_pre")
    post_raws = source_material_from_artifacts_v01(artifacts, phase="source_post")
    if pre_raws != post_raws:
        raise ComputeAuditError("source PRE and POST raw snapshots differ")
    source_module = _trusted_source_module()
    pre = source_module.replay_source_material(pre_raws, expected_commit=expected_commit)
    post = source_module.replay_source_material(post_raws, expected_commit=expected_commit)
    if pre != post:
        raise ComputeAuditError("source PRE and POST replay identities differ")
    repo = Path(pre["top_level"]).resolve()
    live, live_raws = source_module.collect_source_material(repo, expected_commit)
    if live != pre or live_raws != pre_raws:
        raise ComputeAuditError("live clean exact-HEAD source differs from raw PRE/POST evidence")
    tree = source_module.parse_git_tree(
        pre_raws["tree.raw"],
        object_format=pre["object_format"],
    )
    return pre, repo, tree, source_module


def _tracked_file_identity(
    *,
    repo: Path,
    tree: Mapping[str, Mapping[str, str]],
    source_module: Any,
    object_format: str,
    relative_path: str,
) -> tuple[Path, bytes, tuple[int, ...], dict[str, str]]:
    record = tree.get(relative_path)
    if (
        type(record) is not dict
        or record.get("type") != "blob"
        or record.get("mode") not in {"100644", "100755"}
    ):
        raise ComputeAuditError(
            f"required runtime source is not a tracked regular blob: {relative_path}"
        )
    path = (repo / Path(*relative_path.split("/"))).resolve()
    try:
        path.relative_to(repo)
    except ValueError as exc:
        raise ComputeAuditError("tracked runtime path escaped the admitted repository") from exc
    raw, signature = read_stable_regular_file_v01(path, name=f"tracked source {relative_path}")
    object_id = source_module.git_blob_id(raw, object_format=object_format)
    if object_id != record["object_id"]:
        raise ComputeAuditError(f"tracked runtime file differs from Git blob: {relative_path}")
    return (
        path,
        raw,
        signature,
        {
            "git_object_id": object_id,
            "sha256": sha256_bytes(raw),
        },
    )


def _require_module_origin(module: Any, *, expected_path: Path, name: str) -> None:
    spec = getattr(module, "__spec__", None)
    origin = getattr(spec, "origin", None)
    if type(origin) is not str or Path(origin).resolve() != expected_path.resolve():
        raise ComputeAuditError(f"{name} module origin differs from the tracked repository file")


def _validated_source_summary(
    artifacts: Mapping[str, bytes],
    *,
    replay_plan_sha256: str,
) -> dict[str, Any]:
    pre, repo, tree, source_module = _validated_source_context(
        artifacts,
        replay_plan_sha256=replay_plan_sha256,
    )
    identities: dict[str, dict[str, str]] = {}
    paths: dict[str, Path] = {}
    for relative_path in TRACKED_RUNTIME_RELATIVE_PATHS:
        path, _raw, _signature, identity = _tracked_file_identity(
            repo=repo,
            tree=tree,
            source_module=source_module,
            object_format=pre["object_format"],
            relative_path=relative_path,
        )
        identities[relative_path] = identity
        paths[relative_path] = path
    power, server = _scientific_modules()
    inference = __import__(
        "cascade_pinn.evaluation.fh1_finite_cluster_inference",
        fromlist=["__name__"],
    )
    verifier = _environment_verifier_module()
    collector = getattr(verifier, "collector", None)
    inventory = getattr(collector, "inventory", None)
    if __package__:
        audit_common = __import__(
            "scripts.remote.compute_audit_common",
            fromlist=["canonical_json_bytes"],
        )
    else:  # pragma: no cover - direct CLI import path
        audit_common = __import__("compute_audit_common", fromlist=["canonical_json_bytes"])
    module_bindings = {
        "src/cascade_pinn/evaluation/fh1_finite_cluster_power_lab.py": power,
        "src/cascade_pinn/evaluation/fh1_finite_cluster_server_bundle.py": server,
        "src/cascade_pinn/evaluation/fh1_finite_cluster_inference.py": inference,
        "scripts/remote/compute_audit_common.py": audit_common,
        "scripts/remote/compute_trusted_run_common_v03.py": source_module,
        "scripts/remote/collect_compute_environment_v01.py": inventory,
        "scripts/remote/collect_compute_environment_v03.py": collector,
        "scripts/remote/verify_compute_environment_v03.py": verifier,
    }
    for relative_path, module in module_bindings.items():
        _require_module_origin(
            module,
            expected_path=paths[relative_path],
            name=relative_path,
        )
    if Path(__file__).resolve() != paths["scripts/remote/fh1_finite_cluster_replay_common_v01.py"]:
        raise ComputeAuditError("F-H1 replay common module origin differs from tracked source")
    loaded_common = sys.modules.get(__name__)
    if loaded_common is None or getattr(loaded_common, "__file__", None) is None:
        raise ComputeAuditError("F-H1 replay common module identity is unavailable")
    return {
        "clean_exact_head_pre_post_verified": True,
        "source_commit": pre["commit"],
        "source_pre_post_equal": True,
        "source_tree_sha256": pre["tree_sha256"],
        "tracked_runtime_sources": identities,
    }


def _validated_environment_contract(
    artifacts: Mapping[str, bytes],
    *,
    replay_plan_sha256: str,
) -> tuple[Path, bytes, tuple[int, ...]]:
    pre, repo, tree, source_module = _validated_source_context(
        artifacts,
        replay_plan_sha256=replay_plan_sha256,
    )
    path, raw, signature, _identity = _tracked_file_identity(
        repo=repo,
        tree=tree,
        source_module=source_module,
        object_format=pre["object_format"],
        relative_path=ENVIRONMENT_CONTRACT_RELATIVE_PATH,
    )
    return path, raw, signature


def _validated_environment_pair_summary(
    artifacts: Mapping[str, bytes],
    *,
    expected_replay_plan_sha256: str,
    expected_scientific_manifest_sha256: str,
) -> dict[str, Any]:
    environment_contract_path, contract_raw, contract_signature = _validated_environment_contract(
        artifacts,
        replay_plan_sha256=expected_replay_plan_sha256,
    )
    plan = load_fh1_finite_cluster_replay_plan_v01(
        artifacts[REPLAY_PLAN_FILE_NAME],
        expected_plan_sha256=expected_replay_plan_sha256,
    )
    load_fh1_workload_command_v01(
        artifacts[WORKLOAD_COMMAND_FILE_NAME],
        plan=plan,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
    )
    verifier = _environment_verifier_module()
    pair = verifier.verify_pair_artifact(
        artifacts[ENVIRONMENT_PAIR_FILE_NAME],
        pre_raw=artifacts[COMPUTE_ENVIRONMENT_FILE_NAME],
        workload_raw=artifacts[ENVIRONMENT_WORKLOAD_FILE_NAME],
        post_raw=artifacts[ENVIRONMENT_POST_FILE_NAME],
        expected_workload_spec_raw_sha256=expected_replay_plan_sha256,
        expected_scientific_input_manifest_sha256=expected_replay_plan_sha256,
        contract_path=environment_contract_path,
    )
    if (
        pair.get("formal_admission") is not False
        or pair.get("internal_consistency") is not True
        or pair.get("raw_replay_complete") is not True
    ):
        raise ComputeAuditError(
            "v0.3 pair must have complete raw replay and internal consistency without admission"
        )
    reason_codes = pair.get("reason_codes")
    if type(reason_codes) is not list or not all(type(value) is str for value in reason_codes):
        raise ComputeAuditError("v0.3 pair reason codes must be retained exactly")
    pair_sha256 = require_sha256(pair.get("pair_sha256"), name="v0.3 pair self-hash")
    workload = verifier.verify_workload_receipt(
        artifacts[ENVIRONMENT_WORKLOAD_FILE_NAME],
        contract_path=environment_contract_path,
    )
    expected_bindings = {
        "checkpoint_input_manifest_sha256": sha256_bytes(artifacts[REFERENCE_PROJECTION_FILE_NAME]),
        "checkpoint_output_manifest_sha256": expected_scientific_manifest_sha256,
        "result_manifest_sha256": expected_scientific_manifest_sha256,
        "scientific_input_manifest_sha256": expected_replay_plan_sha256,
        "workload_command_manifest_sha256": sha256_bytes(artifacts[WORKLOAD_COMMAND_FILE_NAME]),
        "workload_spec_sha256": expected_replay_plan_sha256,
    }
    for field, expected in expected_bindings.items():
        if workload[field] != expected:
            raise ComputeAuditError(f"v0.3 workload binding {field} differs")
    if type(workload["exit_code"]) is not int or workload["exit_code"] != 0:
        raise ComputeAuditError("v0.3 workload did not complete successfully")
    require_stable_regular_file_v01(
        environment_contract_path,
        name="tracked v0.3 environment contract",
        expected_raw=contract_raw,
        expected_signature=contract_signature,
    )
    return {
        "evidence_incompleteness_preserved": True,
        "formal_admission": False,
        "internal_consistency": True,
        "pair_sha256": pair_sha256,
        "raw_replay_complete": True,
        "reason_codes": list(reason_codes),
    }


def _scientific_modules() -> tuple[Any, Any]:
    if __package__:
        power_name = "cascade_pinn.evaluation.fh1_finite_cluster_power_lab"
        server_name = "cascade_pinn.evaluation.fh1_finite_cluster_server_bundle"
    else:  # pragma: no cover - imports remain absolute after repo pinning
        power_name = "cascade_pinn.evaluation.fh1_finite_cluster_power_lab"
        server_name = "cascade_pinn.evaluation.fh1_finite_cluster_server_bundle"
    power = __import__(power_name, fromlist=["load_fh1_finite_cluster_power_result_v01"])
    server = __import__(
        server_name,
        fromlist=["compare_fh1_finite_cluster_server_semantic_projections_v01"],
    )
    return power, server


def _validated_scientific_replay_summary(
    artifacts: Mapping[str, bytes],
    *,
    replay_plan_sha256: str,
) -> dict[str, Any]:
    """Rebuild every scientific artifact and derive receipt claims from raw bytes."""

    plan = load_fh1_finite_cluster_replay_plan_v01(
        artifacts[REPLAY_PLAN_FILE_NAME],
        expected_plan_sha256=replay_plan_sha256,
    )
    power, server = _scientific_modules()
    try:
        reference = server.load_fh1_finite_cluster_server_semantic_projection_v01(
            artifacts[REFERENCE_PROJECTION_FILE_NAME],
            expected_projection_sha256=plan["reference_projection"]["sha256"],
        )
        reference_payload = _load_canonical_object(
            artifacts[REFERENCE_PROJECTION_FILE_NAME],
            name="F-H1 reference projection",
            maximum_bytes=_MAX_PROJECTION_BYTES,
        )
        if reference_payload.get("comparison_key") != plan["expected_comparison_key"]:
            raise ComputeAuditError(
                "reference projection comparison key differs from the replay plan"
            )
        key = plan["expected_comparison_key"]
        scenario = server.materialize_fh1_finite_cluster_power_scenario_from_server_projection_v01(
            reference,
            compute_environment_record_raw=artifacts[COMPUTE_ENVIRONMENT_FILE_NAME],
            expected_design_plan_sha256=key["design_plan_sha256"],
            expected_scenario_source_sha256=key["scenario_source_sha256"],
            expected_simulation_code_sha256=key["simulation_code_sha256"],
            expected_monte_carlo_seed=key["monte_carlo_seed"],
            expected_scenario_configuration_sha256=key["scenario_configuration_sha256"],
        )
        if scenario.canonical_json_bytes() != artifacts[SCENARIO_FILE_NAME]:
            raise ComputeAuditError("scenario raw bytes differ from reference materialization")
        result = power.load_fh1_finite_cluster_power_result_v01(
            artifacts[RESULT_FILE_NAME],
            scenario=scenario,
            expected_result_sha256=sha256_bytes(artifacts[RESULT_FILE_NAME]),
        )
        projection = server.build_fh1_finite_cluster_transport_projection_from_factory_result_v01(
            scenario=scenario,
            result=result,
        )
        if projection.canonical_json_bytes() != artifacts[SEMANTIC_PROJECTION_FILE_NAME]:
            raise ComputeAuditError("semantic projection differs from source replay")
        comparison = server.compare_fh1_finite_cluster_server_semantic_projections_v01(
            reference,
            projection,
        )
        if comparison.canonical_json_bytes() != artifacts[SEMANTIC_COMPARISON_FILE_NAME]:
            raise ComputeAuditError("semantic comparison differs from rebuilt projections")
        summary = comparison.comparison
        differences = comparison.differences
        numerical = result.numerical_adequacy
    except ComputeAuditError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ComputeAuditError("scientific artifact source replay failed") from exc
    mismatch_records = summary.get("comparability_mismatches")
    leaf_count = summary.get("recursive_leaf_difference_count")
    if type(mismatch_records) is not list or type(leaf_count) is not int:
        raise ComputeAuditError("scientific comparison summary has invalid exact types")
    if leaf_count != len(differences):
        raise ComputeAuditError("scientific comparison leaf count differs from raw differences")
    numerical_adequacy = numerical.get("simulation_numerically_adequate")
    if type(numerical_adequacy) is not bool:
        raise ComputeAuditError("result numerical adequacy is not an exact boolean")
    return {
        "comparison_summary": {
            "comparability_mismatch_count": len(mismatch_records),
            "recursive_leaf_difference_count": leaf_count,
            "semantic_difference_recorded": leaf_count > 0,
            "status": summary.get("status"),
        },
        "local_result_source_replay_verified": True,
        "numerical_adequacy": numerical_adequacy,
        "reference_projection_manifest_verified": True,
        "scenario_materialization_verified": True,
    }


_SCIENTIFIC_REPLAY_EVIDENCE_PROVENANCE = object()


class FH1FiniteClusterScientificReplayEvidenceV01:
    """In-memory capability proving one complete raw scientific-artifact replay."""

    __slots__ = (
        "_artifact_sha256_items",
        "_provenance",
        "_replay_plan_sha256",
        "_summary_raw",
    )

    def __new__(
        cls,
        *_args: object,
        **_kwargs: object,
    ) -> FH1FiniteClusterScientificReplayEvidenceV01:
        raise TypeError("scientific replay evidence is factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("scientific replay evidence is immutable")


def _validated_scientific_replay_summary_v01(value: object) -> dict[str, Any]:
    summary = require_exact_keys(
        value,
        {
            "comparison_summary",
            "local_result_source_replay_verified",
            "numerical_adequacy",
            "reference_projection_manifest_verified",
            "scenario_materialization_verified",
        },
        name="scientific replay evidence summary",
    )
    comparison = _require_comparable_summary(
        summary["comparison_summary"],
        name="scientific replay evidence comparison",
    )
    if (
        summary["local_result_source_replay_verified"] is not True
        or type(summary["numerical_adequacy"]) is not bool
        or summary["reference_projection_manifest_verified"] is not True
        or summary["scenario_materialization_verified"] is not True
    ):
        raise ComputeAuditError("scientific replay evidence summary semantics differ")
    return {
        "comparison_summary": dict(comparison),
        "local_result_source_replay_verified": True,
        "numerical_adequacy": summary["numerical_adequacy"],
        "reference_projection_manifest_verified": True,
        "scenario_materialization_verified": True,
    }


def replay_fh1_finite_cluster_scientific_artifacts_v01(
    artifacts: Mapping[str, bytes],
    *,
    replay_plan_sha256: str,
) -> FH1FiniteClusterScientificReplayEvidenceV01:
    """Fully replay the seven raw scientific artifacts and mint an in-memory capability."""

    require_sha256(replay_plan_sha256, name="replay-plan SHA-256")
    if type(artifacts) is not dict or set(artifacts) != set(SCIENTIFIC_ARTIFACT_RELATIVE_PATHS):
        raise ComputeAuditError("scientific replay artifact inventory differs from v0.1")
    artifact_sha256_items = tuple(
        (path, sha256_bytes(artifacts[path])) for path in sorted(SCIENTIFIC_ARTIFACT_RELATIVE_PATHS)
    )
    summary = _validated_scientific_replay_summary(
        artifacts,
        replay_plan_sha256=replay_plan_sha256,
    )
    validated_summary = _validated_scientific_replay_summary_v01(summary)
    evidence = object.__new__(FH1FiniteClusterScientificReplayEvidenceV01)
    object.__setattr__(evidence, "_artifact_sha256_items", artifact_sha256_items)
    object.__setattr__(evidence, "_provenance", _SCIENTIFIC_REPLAY_EVIDENCE_PROVENANCE)
    object.__setattr__(evidence, "_replay_plan_sha256", replay_plan_sha256)
    object.__setattr__(evidence, "_summary_raw", canonical_json_bytes(validated_summary))
    return evidence


def _validate_scientific_replay_evidence_v01(
    evidence: FH1FiniteClusterScientificReplayEvidenceV01,
    *,
    artifacts: Mapping[str, bytes],
    replay_plan_sha256: str,
) -> dict[str, Any]:
    require_sha256(replay_plan_sha256, name="replay-plan SHA-256")
    if type(evidence) is not FH1FiniteClusterScientificReplayEvidenceV01:
        raise TypeError("scientific_replay_evidence has an invalid exact type")
    if type(artifacts) is not dict or set(artifacts) != set(SCIENTIFIC_ARTIFACT_RELATIVE_PATHS):
        raise ComputeAuditError("scientific replay evidence artifact inventory differs")
    try:
        provenance = evidence._provenance
        bound_plan = evidence._replay_plan_sha256
        bound_items = evidence._artifact_sha256_items
        summary_raw = evidence._summary_raw
    except AttributeError as exc:
        raise ComputeAuditError("scientific replay evidence is incomplete") from exc
    expected_items = tuple(
        (path, sha256_bytes(artifacts[path])) for path in sorted(SCIENTIFIC_ARTIFACT_RELATIVE_PATHS)
    )
    if (
        provenance is not _SCIENTIFIC_REPLAY_EVIDENCE_PROVENANCE
        or bound_plan != replay_plan_sha256
        or type(bound_items) is not tuple
        or bound_items != expected_items
        or type(summary_raw) is not bytes
    ):
        raise ComputeAuditError("scientific replay evidence binding differs")
    summary = _load_canonical_object(
        summary_raw,
        name="scientific replay evidence summary",
        maximum_bytes=_MAX_MANIFEST_BYTES,
    )
    return _validated_scientific_replay_summary_v01(summary)


def _require_comparable_summary(value: Mapping[str, Any], *, name: str) -> dict[str, Any]:
    comparison = require_exact_keys(
        value,
        {
            "comparability_mismatch_count",
            "recursive_leaf_difference_count",
            "semantic_difference_recorded",
            "status",
        },
        name=name,
    )
    mismatch_count = comparison["comparability_mismatch_count"]
    leaf_count = comparison["recursive_leaf_difference_count"]
    difference_recorded = comparison["semantic_difference_recorded"]
    if (
        comparison["status"] != "UNVERIFIED_TRANSPORT_ONLY"
        or type(mismatch_count) is not int
        or mismatch_count != 0
        or type(leaf_count) is not int
        or leaf_count < 0
        or type(difference_recorded) is not bool
        or difference_recorded is not (leaf_count > 0)
    ):
        raise ComputeAuditError(f"{name} is not a valid comparable summary")
    return comparison


def build_fh1_runner_receipt_v01(
    artifacts: Mapping[str, bytes],
    *,
    replay_plan_sha256: str,
    scientific_manifest_sha256: str,
) -> bytes:
    """Replay raw scientific bytes and build the non-authorizing runner receipt."""

    if type(artifacts) is not dict or set(artifacts) != set(RUNNER_RECEIPT_BOUND_RELATIVE_PATHS):
        raise ComputeAuditError("runner-receipt artifact inventory differs from v0.1")
    require_sha256(replay_plan_sha256, name="replay-plan SHA-256")
    require_sha256(scientific_manifest_sha256, name="scientific-manifest SHA-256")
    scientific_artifacts = {path: artifacts[path] for path in SCIENTIFIC_ARTIFACT_RELATIVE_PATHS}
    if sha256_bytes(artifacts[REPLAY_PLAN_FILE_NAME]) != replay_plan_sha256:
        raise ComputeAuditError("runner receipt replay-plan binding mismatch")
    if sha256_bytes(artifacts[SCIENTIFIC_MANIFEST_FILE_NAME]) != scientific_manifest_sha256:
        raise ComputeAuditError("runner receipt scientific-manifest binding mismatch")
    replay_fh1_scientific_artifact_manifest_v01(
        artifacts[SCIENTIFIC_MANIFEST_FILE_NAME],
        expected_manifest_sha256=scientific_manifest_sha256,
        artifacts=scientific_artifacts,
        expected_replay_plan_sha256=replay_plan_sha256,
    )
    evidence = replay_fh1_finite_cluster_scientific_artifacts_v01(
        scientific_artifacts,
        replay_plan_sha256=replay_plan_sha256,
    )
    return build_fh1_runner_receipt_from_scientific_replay_v01(
        artifacts,
        replay_plan_sha256=replay_plan_sha256,
        scientific_manifest_sha256=scientific_manifest_sha256,
        scientific_replay_evidence=evidence,
    )


def build_fh1_runner_receipt_from_scientific_replay_v01(
    artifacts: Mapping[str, bytes],
    *,
    replay_plan_sha256: str,
    scientific_manifest_sha256: str,
    scientific_replay_evidence: FH1FiniteClusterScientificReplayEvidenceV01,
) -> bytes:
    """Build a receipt from an exact in-memory scientific replay capability."""

    require_sha256(replay_plan_sha256, name="replay-plan SHA-256")
    require_sha256(scientific_manifest_sha256, name="scientific-manifest SHA-256")
    if type(artifacts) is not dict or set(artifacts) != set(RUNNER_RECEIPT_BOUND_RELATIVE_PATHS):
        raise ComputeAuditError("runner-receipt artifact inventory differs from v0.1")
    if sha256_bytes(artifacts[REPLAY_PLAN_FILE_NAME]) != replay_plan_sha256:
        raise ComputeAuditError("runner receipt replay-plan binding mismatch")
    if sha256_bytes(artifacts[SCIENTIFIC_MANIFEST_FILE_NAME]) != scientific_manifest_sha256:
        raise ComputeAuditError("runner receipt scientific-manifest binding mismatch")
    replay_fh1_scientific_artifact_manifest_v01(
        artifacts[SCIENTIFIC_MANIFEST_FILE_NAME],
        expected_manifest_sha256=scientific_manifest_sha256,
        artifacts={path: artifacts[path] for path in SCIENTIFIC_ARTIFACT_RELATIVE_PATHS},
        expected_replay_plan_sha256=replay_plan_sha256,
    )
    source = _validated_source_summary(
        artifacts,
        replay_plan_sha256=replay_plan_sha256,
    )
    scientific_replay = _validate_scientific_replay_evidence_v01(
        scientific_replay_evidence,
        artifacts={path: artifacts[path] for path in SCIENTIFIC_ARTIFACT_RELATIVE_PATHS},
        replay_plan_sha256=replay_plan_sha256,
    )
    comparison = _require_comparable_summary(
        scientific_replay["comparison_summary"],
        name="runner semantic-comparison summary",
    )
    environment = _validated_environment_pair_summary(
        artifacts,
        expected_replay_plan_sha256=replay_plan_sha256,
        expected_scientific_manifest_sha256=scientific_manifest_sha256,
    )
    blockers = sorted(set((*_RUNNER_FIXED_FORMAL_BLOCKERS, *environment["reason_codes"])))

    payload = {
        "artifact_purpose": REPLAY_ARTIFACT_PURPOSE,
        "artifact_sha256": {path: sha256_bytes(artifacts[path]) for path in sorted(artifacts)},
        "authority": dict(AUTHORITY_FLAGS),
        "comparison": {
            **dict(comparison),
            "scientific_repeatability_assessment_available": False,
        },
        "environment_evidence": environment,
        "formal_admission": False,
        "formal_admission_blockers": blockers,
        "pooling": dict(POOLING_FLAGS),
        "receipt_self_hash_semantics": "SHA256_CANONICAL_JSON_WITH_RECEIPT_SHA256_FIELD_OMITTED",
        "replay": {
            "independent_clean_process_replay_verified": False,
            "local_result_source_replay_verified": scientific_replay[
                "local_result_source_replay_verified"
            ],
            "numerical_adequacy": scientific_replay["numerical_adequacy"],
            "numerical_inadequacy_is_technical_failure": False,
            "reference_projection_manifest_verified": scientific_replay[
                "reference_projection_manifest_verified"
            ],
            "scenario_materialization_verified": scientific_replay[
                "scenario_materialization_verified"
            ],
        },
        "replay_plan_sha256": replay_plan_sha256,
        "schema_version": RUNNER_RECEIPT_SCHEMA_VERSION,
        "scientific_manifest_sha256": scientific_manifest_sha256,
        "source": source,
    }
    payload["receipt_sha256"] = sha256_bytes(canonical_json_bytes(payload))
    return canonical_json_bytes(payload)


def load_fh1_runner_receipt_v01(
    raw: bytes,
    *,
    expected_receipt_sha256: str,
    artifacts: Mapping[str, bytes],
    expected_replay_plan_sha256: str,
    expected_scientific_manifest_sha256: str,
) -> dict[str, Any]:
    """Replay a runner receipt against every exact byte it claims to bind."""

    require_sha256(expected_receipt_sha256, name="expected runner-receipt SHA-256")
    require_sha256(expected_replay_plan_sha256, name="expected replay-plan SHA-256")
    require_sha256(
        expected_scientific_manifest_sha256,
        name="expected scientific-manifest SHA-256",
    )
    if sha256_bytes(raw) != expected_receipt_sha256:
        raise ComputeAuditError("runner receipt differs from its expected digest")
    receipt = _load_canonical_object(
        raw,
        name="F-H1 runner receipt",
        maximum_bytes=_MAX_MANIFEST_BYTES,
    )
    require_exact_keys(
        receipt,
        {
            "artifact_purpose",
            "artifact_sha256",
            "authority",
            "comparison",
            "environment_evidence",
            "formal_admission",
            "formal_admission_blockers",
            "pooling",
            "receipt_self_hash_semantics",
            "receipt_sha256",
            "replay",
            "replay_plan_sha256",
            "schema_version",
            "scientific_manifest_sha256",
            "source",
        },
        name="F-H1 runner receipt",
    )
    if (
        receipt["schema_version"] != RUNNER_RECEIPT_SCHEMA_VERSION
        or receipt["artifact_purpose"] != REPLAY_ARTIFACT_PURPOSE
        or receipt["formal_admission"] is not False
        or receipt["replay_plan_sha256"] != expected_replay_plan_sha256
        or receipt["scientific_manifest_sha256"] != expected_scientific_manifest_sha256
        or receipt["receipt_self_hash_semantics"]
        != "SHA256_CANONICAL_JSON_WITH_RECEIPT_SHA256_FIELD_OMITTED"
    ):
        raise ComputeAuditError("runner-receipt identity or formal status drifted")
    _require_exact_false_flags(receipt["authority"], AUTHORITY_FLAGS, name="receipt authority")
    _require_exact_false_flags(receipt["pooling"], POOLING_FLAGS, name="receipt pooling")
    claimed = require_sha256(receipt["receipt_sha256"], name="runner receipt self-hash")
    material = dict(receipt)
    material.pop("receipt_sha256")
    if sha256_bytes(canonical_json_bytes(material)) != claimed:
        raise ComputeAuditError("runner receipt self-hash mismatch")
    if type(artifacts) is not dict or set(artifacts) != set(RUNNER_RECEIPT_BOUND_RELATIVE_PATHS):
        raise ComputeAuditError("runner receipt replay artifact set differs from v0.1")
    expected_artifact_sha256 = {path: sha256_bytes(artifacts[path]) for path in sorted(artifacts)}
    if receipt["artifact_sha256"] != expected_artifact_sha256:
        raise ComputeAuditError("runner receipt artifact-byte bindings differ")
    if sha256_bytes(artifacts[REPLAY_PLAN_FILE_NAME]) != expected_replay_plan_sha256:
        raise ComputeAuditError("runner receipt replay-plan artifact binding differs")
    if (
        sha256_bytes(artifacts[SCIENTIFIC_MANIFEST_FILE_NAME])
        != expected_scientific_manifest_sha256
    ):
        raise ComputeAuditError("runner receipt scientific-manifest artifact binding differs")
    replay_fh1_scientific_artifact_manifest_v01(
        artifacts[SCIENTIFIC_MANIFEST_FILE_NAME],
        expected_manifest_sha256=expected_scientific_manifest_sha256,
        artifacts={path: artifacts[path] for path in SCIENTIFIC_ARTIFACT_RELATIVE_PATHS},
        expected_replay_plan_sha256=expected_replay_plan_sha256,
    )
    expected_source = _validated_source_summary(
        artifacts,
        replay_plan_sha256=expected_replay_plan_sha256,
    )
    scientific_replay = _validated_scientific_replay_summary(
        artifacts,
        replay_plan_sha256=expected_replay_plan_sha256,
    )
    expected_environment = _validated_environment_pair_summary(
        artifacts,
        expected_replay_plan_sha256=expected_replay_plan_sha256,
        expected_scientific_manifest_sha256=expected_scientific_manifest_sha256,
    )
    if receipt["environment_evidence"] != expected_environment:
        raise ComputeAuditError("runner receipt environment summary differs from raw replay")
    expected_blockers = sorted(
        set((*_RUNNER_FIXED_FORMAL_BLOCKERS, *expected_environment["reason_codes"]))
    )
    if receipt["formal_admission_blockers"] != expected_blockers:
        raise ComputeAuditError("runner receipt formal blockers were dropped or changed")
    comparison_with_repeatability = require_exact_keys(
        receipt["comparison"],
        {
            "comparability_mismatch_count",
            "recursive_leaf_difference_count",
            "scientific_repeatability_assessment_available",
            "semantic_difference_recorded",
            "status",
        },
        name="runner receipt comparison",
    )
    expected_comparison_core = _require_comparable_summary(
        scientific_replay["comparison_summary"],
        name="raw-derived runner receipt comparison",
    )
    expected_comparison = {
        **dict(expected_comparison_core),
        "scientific_repeatability_assessment_available": False,
    }
    if canonical_json_bytes(comparison_with_repeatability) != canonical_json_bytes(
        expected_comparison
    ):
        raise ComputeAuditError("runner receipt comparison differs from raw source replay")
    replay = require_exact_keys(
        receipt["replay"],
        {
            "independent_clean_process_replay_verified",
            "local_result_source_replay_verified",
            "numerical_adequacy",
            "numerical_inadequacy_is_technical_failure",
            "reference_projection_manifest_verified",
            "scenario_materialization_verified",
        },
        name="runner receipt replay",
    )
    expected_replay = {
        "independent_clean_process_replay_verified": False,
        "local_result_source_replay_verified": scientific_replay[
            "local_result_source_replay_verified"
        ],
        "numerical_adequacy": scientific_replay["numerical_adequacy"],
        "numerical_inadequacy_is_technical_failure": False,
        "reference_projection_manifest_verified": scientific_replay[
            "reference_projection_manifest_verified"
        ],
        "scenario_materialization_verified": scientific_replay["scenario_materialization_verified"],
    }
    if canonical_json_bytes(replay) != canonical_json_bytes(expected_replay):
        raise ComputeAuditError("runner receipt replay claims differ from raw source replay")
    if receipt["source"] != expected_source:
        raise ComputeAuditError("runner receipt source summary differs from raw Git snapshots")
    return receipt


def _validate_fh1_bundle_publication_v01(
    output_dir: Path,
    *,
    artifacts: Mapping[str, bytes],
    bundle_manifest_raw: bytes,
) -> None:
    """Validate the exact payload and its acyclic completion manifest."""

    if not isinstance(output_dir, Path):
        raise TypeError("output_dir must have exact type pathlib.Path")
    if type(artifacts) is not dict or set(artifacts) != set(PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS):
        raise ComputeAuditError("bundle publication artifact set differs from v0.1")
    replay_fh1_bundle_manifest_v01(
        bundle_manifest_raw,
        expected_bundle_manifest_sha256=sha256_bytes(bundle_manifest_raw),
        artifacts=artifacts,
        expected_replay_plan_sha256=sha256_bytes(artifacts[REPLAY_PLAN_FILE_NAME]),
        expected_scientific_manifest_sha256=sha256_bytes(artifacts[SCIENTIFIC_MANIFEST_FILE_NAME]),
    )


def _fsync_directory_v01(path: Path) -> None:
    """Durably publish one directory entry on the Linux execution platform."""

    if not sys.platform.startswith("linux"):
        return
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ComputeAuditError("bundle publication directory cannot be opened") from exc
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISDIR(metadata.st_mode):
            raise ComputeAuditError("bundle publication path is not a real directory")
        os.fsync(descriptor)
    except OSError as exc:
        raise ComputeAuditError("bundle publication directory cannot be synchronized") from exc
    finally:
        os.close(descriptor)


def write_fh1_bundle_payload_exclusive_v01(
    output_dir: Path,
    *,
    artifacts: Mapping[str, bytes],
    bundle_manifest_raw: bytes,
) -> None:
    """Publish and fsync every payload member without a completion marker."""

    _validate_fh1_bundle_publication_v01(
        output_dir,
        artifacts=artifacts,
        bundle_manifest_raw=bundle_manifest_raw,
    )
    try:
        output_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
    except (FileExistsError, OSError) as exc:
        raise ComputeAuditError("output directory must be created exclusively") from exc
    try:
        os.chmod(output_dir, 0o700)
    except OSError:
        pass
    for relative_path in sorted(artifacts):
        write_exclusive(output_dir / relative_path, artifacts[relative_path])
    nested_directories = {
        (output_dir / Path(*relative_path.split("/")[:-1])).resolve(strict=True)
        for relative_path in artifacts
        if "/" in relative_path
    }
    for directory in sorted(
        nested_directories,
        key=lambda value: len(value.parts),
        reverse=True,
    ):
        _fsync_directory_v01(directory)
    _fsync_directory_v01(output_dir)
    _fsync_directory_v01(output_dir.parent)


def write_fh1_bundle_exclusive_v01(
    output_dir: Path,
    *,
    artifacts: Mapping[str, bytes],
    bundle_manifest_raw: bytes,
) -> None:
    """Compatibility publisher that writes the validated completion manifest last."""

    write_fh1_bundle_payload_exclusive_v01(
        output_dir,
        artifacts=artifacts,
        bundle_manifest_raw=bundle_manifest_raw,
    )
    write_exclusive(output_dir / BUNDLE_MANIFEST_FILE_NAME, bundle_manifest_raw)
    _fsync_directory_v01(output_dir)


__all__ = [
    "AUTHORITY_FLAGS",
    "BUNDLE_MANIFEST_FILE_NAME",
    "BUNDLE_MANIFEST_SCHEMA_VERSION",
    "COMPUTE_ENVIRONMENT_FILE_NAME",
    "FH1FiniteClusterScientificReplayEvidenceV01",
    "FIXED_CPU_ENVIRONMENT",
    "POOLING_FLAGS",
    "PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS",
    "REFERENCE_PROJECTION_FILE_NAME",
    "REPLAY_ARTIFACT_PURPOSE",
    "REPLAY_PLAN_FILE_NAME",
    "REPLAY_PLAN_SCHEMA_VERSION",
    "REQUIRED_OUTPUT_RELATIVE_PATHS",
    "RESULT_FILE_NAME",
    "RUNNER_RECEIPT_FILE_NAME",
    "RUNNER_RECEIPT_SCHEMA_VERSION",
    "RUNNER_RECEIPT_BOUND_RELATIVE_PATHS",
    "SCENARIO_FILE_NAME",
    "SCIENTIFIC_ARTIFACT_RELATIVE_PATHS",
    "SCIENTIFIC_MANIFEST_FILE_NAME",
    "SCIENTIFIC_MANIFEST_SCHEMA_VERSION",
    "SEMANTIC_COMPARISON_FILE_NAME",
    "SEMANTIC_PROJECTION_FILE_NAME",
    "WORKLOAD_COMMAND_ENTRYPOINT",
    "WORKLOAD_COMMAND_FILE_NAME",
    "WORKLOAD_COMMAND_OPERATION",
    "WORKLOAD_COMMAND_SCHEMA_VERSION",
    "build_fh1_bundle_manifest_v01",
    "build_fh1_scientific_artifact_manifest_v01",
    "build_fh1_workload_command_v01",
    "build_fh1_runner_receipt_from_scientific_replay_v01",
    "build_fh1_runner_receipt_v01",
    "load_fh1_finite_cluster_replay_plan_v01",
    "load_fh1_runner_receipt_v01",
    "load_fh1_workload_command_v01",
    "load_manifest_bound_reference_projection_v01",
    "read_stable_regular_file_v01",
    "replay_fh1_bundle_manifest_v01",
    "replay_fh1_finite_cluster_scientific_artifacts_v01",
    "replay_fh1_scientific_artifact_manifest_v01",
    "require_stable_regular_file_v01",
    "write_fh1_bundle_exclusive_v01",
    "write_fh1_bundle_payload_exclusive_v01",
]
