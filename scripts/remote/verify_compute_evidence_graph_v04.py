"""Replay the structural compute-evidence graph v0.4.

This first v0.4 slice joins Git preregistration identity, an immutable
Git-object materialization manifest, the v0.3 seven-axis raw triplet, a
supervisor/process-tree declaration, and raw scientific input/result bytes.
It deliberately does not attest that any of those bytes were executed or
consumed.  No blocker can be reported PASS and formal admission is always
false.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import stat
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

if __package__:
    from scripts.remote import collect_compute_environment_v03 as environment_collector
    from scripts.remote import verify_compute_environment_v03 as environment_verifier
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
else:  # pragma: no cover - direct-path CLI imports
    import collect_compute_environment_v03 as environment_collector
    import verify_compute_environment_v03 as environment_verifier
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        require_exact_keys,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )


DEFAULT_CONTRACT = Path("configs/environments/compute_evidence_graph_contract_v0.4.json")
EXPECTED_CONTRACT_SHA256 = "74eac407eb8712b4af8eb641c30f74e98ffb9c314a4ce0bc004aa7b1e41e1135"
CONTRACT_SCHEMA = "COMPUTE_EVIDENCE_GRAPH_CONTRACT-v0.4"
GRAPH_SCHEMA = "COMPUTE_EVIDENCE_GRAPH-v0.4"
REPORT_SCHEMA = "COMPUTE_EVIDENCE_GRAPH_REPORT-v0.4"
STRUCTURAL_ONLY_NOT_FORMALLY_ADMITTED_EXIT_CODE = 3

FACTOR_AXES = (
    "physical_hardware",
    "firmware_driver",
    "os_kernel",
    "interpreter_runtime",
    "sumo_traci_runtime",
    "scientific_libraries",
    "numerical_policy",
)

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

ANALYSIS_FIELDS = (
    "analysis_id",
    "entry_id",
    "preregistration_commit",
    "execution_commit",
    "canonical_plan_commitment_sha256",
)

RAW_REFERENCE_KEYS = {"byte_length", "relative_path", "role", "sha256"}
RAW_ROLES = {
    "COMPUTE_ENV_POST_V03",
    "COMPUTE_ENV_PRE_V03",
    "COMPUTE_WORKLOAD_V03",
    "EXECUTION_BLOB",
    "EXECUTION_GIT_TREE",
    "EXECUTION_ROOT_MANIFEST",
    "INPUT_ARTIFACT",
    "PREREGISTRATION_REPORT",
    "PROCESS_CMDLINE",
    "PROCESS_ENVIRON",
    "PROCESS_EXECUTABLE",
    "PROCESS_TREE_MANIFEST",
    "RESULT_ARTIFACT",
    "RESULT_MANIFEST",
    "SCIENTIFIC_INPUT_MANIFEST",
    "TRUSTED_SUPERVISOR_RECEIPT",
    "WORKLOAD_COMMAND_MANIFEST",
    "WORKLOAD_SPEC",
}

PROFILE_RULES = {
    "SUMO_TRAFFIC_CPU": {
        "accelerator_mode": "CPU_ONLY",
        "checkpoint_mode": "NONE",
        "compile_mode": "NOT_APPLICABLE_NO_TORCH",
        "compute_profile": "STRICT_CPU_REF",
        "not_applicable_blockers": (
            "CHECKPOINT_ARTIFACT_REPLAY_UNIMPLEMENTED",
            "GPU_IDENTIFIER_PREIMAGE_FORMAT_ATTESTATION_UNIMPLEMENTED",
            "PYTORCH_COMPILE_EXECUTION_BINDING_UNIMPLEMENTED",
        ),
        "required_input_roles": (
            "EXTREME_EVENT_CONFIGURATION",
            "METHOD_CONFIGURATION",
            "ROAD_NETWORK",
            "SEED_REGISTRY",
            "SUMO_CONFIGURATION",
            "TRAFFIC_DEMAND",
        ),
        "required_result_roles": ("METRICS", "TRAFFIC_TRAJECTORY"),
    },
    "PINN_SINGLE_GPU_EAGER": {
        "accelerator_mode": "SINGLE_GPU",
        "checkpoint_mode": "REQUIRED",
        "compile_mode": "EAGER_ONLY",
        "compute_profile": "STRICT_GPU_REF",
        "not_applicable_blockers": (),
        "required_input_roles": (
            "CHECKPOINT_INPUT",
            "METHOD_CONFIGURATION",
            "PHYSICS_CONFIGURATION",
            "ROAD_NETWORK",
            "SEED_REGISTRY",
            "TRAINING_DATA",
        ),
        "required_result_roles": (
            "CHECKPOINT_OUTPUT",
            "METRICS",
            "MODEL_PREDICTIONS",
        ),
    },
}

GPU_UUID_RE = re.compile(r"GPU-[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\Z")


def _safe_relative_path(value: object, *, name: str) -> str:
    if type(value) is not str or not value or "\\" in value or "\x00" in value:
        raise ComputeAuditError(f"{name} must be a nonempty forward-slash relative path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ComputeAuditError(f"{name} is not a normalized relative path")
    return path.as_posix()


def _require_text(value: object, *, name: str, allow_empty: bool = False) -> str:
    if type(value) is not str or (not allow_empty and not value) or "\x00" in value:
        raise ComputeAuditError(f"{name} must be a string")
    return value


def _require_git_oid(value: object, *, object_format: str, name: str) -> str:
    length = 40 if object_format == "sha1" else 64 if object_format == "sha256" else 0
    if (
        not length
        or type(value) is not str
        or re.fullmatch(rf"[0-9a-f]{{{length}}}", value) is None
    ):
        raise ComputeAuditError(f"{name} must be a full lowercase {object_format} object id")
    return value


def _binding(value: Mapping[str, Any]) -> dict[str, str]:
    return {field: value[field] for field in ANALYSIS_FIELDS}


def _validate_binding(
    value: Mapping[str, Any],
    *,
    expected: Mapping[str, str],
    object_format: str,
    name: str,
) -> None:
    for field in ANALYSIS_FIELDS:
        if field not in value or value[field] != expected[field]:
            raise ComputeAuditError(f"{name} {field} binding mismatch")
    require_identifier(value["analysis_id"], name=f"{name} analysis id")
    require_identifier(value["entry_id"], name=f"{name} entry id")
    _require_git_oid(
        value["preregistration_commit"],
        object_format=object_format,
        name=f"{name} preregistration commit",
    )
    _require_git_oid(
        value["execution_commit"],
        object_format=object_format,
        name=f"{name} execution commit",
    )
    require_sha256(
        value["canonical_plan_commitment_sha256"],
        name=f"{name} plan commitment SHA-256",
    )


def _validate_contract(contract: dict[str, Any], raw: bytes) -> None:
    if sha256_bytes(raw) != EXPECTED_CONTRACT_SHA256:
        raise ComputeAuditError("compute evidence-graph contract raw bytes are not frozen v0.4")
    require_exact_keys(
        contract,
        {
            "binding_policy",
            "contract_id",
            "factor_axes",
            "formal_policy",
            "graph_schema_version",
            "hard_blockers",
            "raw_evidence_roles",
            "report_schema_version",
            "schema_version",
            "status_vocabulary",
            "workload_profiles",
        },
        name="compute evidence-graph contract v0.4",
    )
    if (
        contract["contract_id"] != "urban-traffic-compute-evidence-graph-v0.4"
        or contract["schema_version"] != CONTRACT_SCHEMA
        or contract["graph_schema_version"] != GRAPH_SCHEMA
        or contract["report_schema_version"] != REPORT_SCHEMA
        or tuple(contract["factor_axes"]) != FACTOR_AXES
        or tuple(contract["hard_blockers"]) != HARD_BLOCKERS
        or set(contract["raw_evidence_roles"]) != RAW_ROLES
        or contract["status_vocabulary"] != ["BLOCK", "N_A", "PASS"]
    ):
        raise ComputeAuditError("compute evidence-graph contract authority differs from v0.4")
    formal = contract["formal_policy"]
    if (
        formal.get("formal_admission") is not False
        or formal.get("implementation_status") != "STRUCTURAL_BINDING_ONLY_FAIL_CLOSED"
        or formal.get("no_blocker_pass_can_be_emitted") is not True
    ):
        raise ComputeAuditError("v0.4 structural slice formal policy was weakened")
    binding = contract["binding_policy"]
    expected_true = {
        "environment_v03_raw_triplet_required",
        "exact_raw_hash_and_byte_length_required",
        "git_preregistration_report_binding_required",
        "immutable_git_object_execution_root_required",
        "process_tree_and_supervisor_binding_required",
        "result_entries_require_raw_bytes",
        "scientific_input_entries_require_raw_bytes",
    }
    if tuple(binding.get("analysis_identity_fields", ())) != ANALYSIS_FIELDS:
        raise ComputeAuditError("analysis binding fields differ from v0.4")
    if set(binding.get("caller_status_fields_forbidden", ())) != {
        "blocker_statuses",
        "formal_admission",
        "formal_complete",
    } or any(binding.get(field) is not True for field in expected_true):
        raise ComputeAuditError("evidence-graph binding policy was weakened")
    if set(contract["workload_profiles"]) != set(PROFILE_RULES):
        raise ComputeAuditError("v0.4 workload-profile authority differs")
    for workload_kind, expected in PROFILE_RULES.items():
        observed = contract["workload_profiles"][workload_kind]
        normalized = {
            **observed,
            "not_applicable_blockers": tuple(observed["not_applicable_blockers"]),
            "required_input_roles": tuple(observed["required_input_roles"]),
            "required_result_roles": tuple(observed["required_result_roles"]),
        }
        if normalized != expected:
            raise ComputeAuditError(f"{workload_kind} applicability differs from v0.4")


def load_contract(path: Path = DEFAULT_CONTRACT) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    contract = load_json_bytes(raw, name="compute evidence-graph contract", require_canonical=False)
    _validate_contract(contract, raw)
    return contract, raw


class RawMaterialStore:
    """Read each private raw material exactly once from a no-symlink root."""

    def __init__(self, root: Path, *, allowed_roles: set[str]) -> None:
        if root.is_symlink() or not root.is_dir():
            raise ComputeAuditError("raw-material root must be a real directory")
        self.root = root.resolve(strict=True)
        self.allowed_roles = allowed_roles
        self.records: list[dict[str, Any]] = []
        self._used_paths: set[str] = set()

    def read(self, value: object, *, expected_role: str, name: str) -> bytes:
        reference = require_exact_keys(value, RAW_REFERENCE_KEYS, name=f"{name} raw reference")
        role = _require_text(reference["role"], name=f"{name} raw role")
        if role != expected_role or role not in self.allowed_roles:
            raise ComputeAuditError(f"{name} raw role mismatch")
        relative = _safe_relative_path(reference["relative_path"], name=f"{name} raw path")
        if relative in self._used_paths:
            raise ComputeAuditError(
                f"raw material path is reused across evidence roles: {relative}"
            )
        expected_length = require_int(
            reference["byte_length"], name=f"{name} byte length", minimum=1
        )
        expected_sha256 = require_sha256(reference["sha256"], name=f"{name} SHA-256")
        candidate = self.root.joinpath(*PurePosixPath(relative).parts)
        current = self.root
        for part in PurePosixPath(relative).parts:
            current = current / part
            try:
                metadata = current.lstat()
            except OSError as exc:
                raise ComputeAuditError(f"missing raw material: {relative}") from exc
            if stat.S_ISLNK(metadata.st_mode):
                raise ComputeAuditError(f"raw material path contains a symlink: {relative}")
        resolved = candidate.resolve(strict=True)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise ComputeAuditError("raw material escapes its private root") from exc
        metadata = resolved.stat()
        if not stat.S_ISREG(metadata.st_mode):
            raise ComputeAuditError(f"raw material is not a regular file: {relative}")
        raw = resolved.read_bytes()
        if len(raw) != expected_length or sha256_bytes(raw) != expected_sha256:
            raise ComputeAuditError(f"{name} raw bytes differ from their reference")
        self._used_paths.add(relative)
        self.records.append(
            {
                "byte_length": len(raw),
                "relative_path": relative,
                "role": role,
                "sha256": expected_sha256,
            }
        )
        return raw


def git_blob_id(raw: bytes, *, object_format: str) -> str:
    digest = hashlib.new(object_format)
    digest.update(f"blob {len(raw)}\0".encode("ascii"))
    digest.update(raw)
    return digest.hexdigest()


def _parse_git_tree(raw: bytes, *, object_format: str) -> dict[str, dict[str, str]]:
    length = 40 if object_format == "sha1" else 64 if object_format == "sha256" else 0
    if not length:
        raise ComputeAuditError("unsupported Git object format")
    records: dict[str, dict[str, str]] = {}
    for item in raw.split(b"\0"):
        if not item:
            continue
        try:
            header, path_raw = item.split(b"\t", 1)
            mode, kind, oid = header.decode("ascii").split(" ")
            path = path_raw.decode("utf-8")
        except (UnicodeDecodeError, ValueError) as exc:
            raise ComputeAuditError("malformed execution Git tree raw record") from exc
        path = _safe_relative_path(path, name="execution Git tree path")
        if kind not in {"blob", "commit"} or re.fullmatch(rf"[0-9a-f]{{{length}}}", oid) is None:
            raise ComputeAuditError("malformed execution Git tree object record")
        if path in records:
            raise ComputeAuditError("execution Git tree repeats a path")
        records[path] = {"kind": kind, "mode": mode, "object_id": oid}
    if not records:
        raise ComputeAuditError("execution Git tree is empty")
    return records


def _validate_preregistration_report(
    raw: bytes,
    *,
    binding: Mapping[str, str],
    object_format: str,
) -> dict[str, Any]:
    report = load_json_bytes(raw, name="preregistration report", require_canonical=True)
    required = {
        *ANALYSIS_FIELDS,
        "boundary_receipts",
        "declared_chronology_consistency_passed",
        "formal_post_execution_preregistration_admission",
        "formal_preregistration_admission",
        "git_object_format",
        "git_object_integrity_replay_passed",
        "mode",
        "reason_codes",
        "schema_version",
    }
    if type(report) is not dict or not required <= set(report):
        raise ComputeAuditError("preregistration report lacks required raw bindings")
    _validate_binding(report, expected=binding, object_format=object_format, name="preregistration")
    if (
        report["schema_version"] != "RESULT_SENSITIVITY_PREREGISTRATION_REPORT-v0.3"
        or report["git_object_format"] != object_format
        or report["git_object_integrity_replay_passed"] is not True
        or report["declared_chronology_consistency_passed"] is not True
        or report["mode"] != "POST_EXECUTION_OBJECT_INTEGRITY_AND_DECLARED_CHRONOLOGY_AUDIT"
        or report["formal_post_execution_preregistration_admission"] is not False
        or report["formal_preregistration_admission"] is not False
    ):
        raise ComputeAuditError("preregistration report is not a fail-closed post-execution replay")
    reasons = report["reason_codes"]
    if type(reasons) is not list or not {
        "COMPLETE_RESULT_SENSITIVITY_PLAN_SEMANTIC_REPLAY_NOT_IMPLEMENTED",
        "INDEPENDENT_TRUSTED_TIMESTAMP_NOT_IMPLEMENTED",
    } <= set(reasons):
        raise ComputeAuditError("preregistration report omitted fixed non-formal reasons")
    boundaries = require_exact_keys(
        report["boundary_receipts"],
        {"first_environment_pre_boundary_sha256", "first_result_boundary_sha256"},
        name="preregistration boundary hashes",
    )
    require_sha256(
        boundaries["first_environment_pre_boundary_sha256"], name="ENV_PRE boundary SHA-256"
    )
    require_sha256(boundaries["first_result_boundary_sha256"], name="first-result boundary SHA-256")
    return report


def _validate_workload_spec(
    raw: bytes,
    *,
    binding: Mapping[str, str],
    object_format: str,
    workload_binding: Mapping[str, Any],
) -> tuple[dict[str, Any], Mapping[str, Any]]:
    spec = load_json_bytes(raw, name="v0.4 workload specification", require_canonical=True)
    require_exact_keys(
        spec,
        {
            *ANALYSIS_FIELDS,
            "accelerator_mode",
            "checkpoint_mode",
            "compile_mode",
            "entrypoint_relative_path",
            "profile",
            "scientific_input_manifest_sha256",
            "schema_version",
            "trusted_supervisor_relative_path",
            "workload_id",
            "workload_kind",
            "run_id",
        },
        name="v0.4 workload specification",
    )
    _validate_binding(spec, expected=binding, object_format=object_format, name="workload spec")
    if spec["schema_version"] != "COMPUTE_TRUSTED_WORKLOAD_SPEC-v0.4":
        raise ComputeAuditError("unexpected v0.4 workload specification schema")
    kind = spec["workload_kind"]
    if kind not in PROFILE_RULES:
        raise ComputeAuditError("unsupported v0.4 workload kind")
    rules = PROFILE_RULES[kind]
    for field in (
        "accelerator_mode",
        "checkpoint_mode",
        "compile_mode",
    ):
        if spec[field] != rules[field]:
            raise ComputeAuditError(f"{kind} {field} differs from strict applicability")
    if spec["profile"] != rules["compute_profile"]:
        raise ComputeAuditError(f"{kind} compute profile differs from strict applicability")
    for field in ("run_id", "workload_id"):
        require_identifier(spec[field], name=f"workload spec {field}")
    require_sha256(
        spec["scientific_input_manifest_sha256"],
        name="workload spec scientific-input manifest SHA-256",
    )
    _safe_relative_path(spec["entrypoint_relative_path"], name="workload entrypoint")
    _safe_relative_path(spec["trusted_supervisor_relative_path"], name="trusted supervisor")
    for field in ("run_id", "workload_id", "workload_kind", "profile"):
        if workload_binding[field] != spec[field]:
            raise ComputeAuditError(f"graph workload {field} differs from raw specification")
    return spec, rules


def _validate_execution_root(
    raw: bytes,
    *,
    store: RawMaterialStore,
    binding: Mapping[str, str],
    object_format: str,
    spec: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, dict[str, str]]]:
    manifest = load_json_bytes(raw, name="execution-root manifest", require_canonical=True)
    require_exact_keys(
        manifest,
        {
            *ANALYSIS_FIELDS,
            "entries",
            "entrypoint_relative_path",
            "execution_commit_tree_raw",
            "materialization_mode",
            "observation_semantics",
            "read_only_observed",
            "schema_version",
            "trusted_supervisor_relative_path",
            "worktree_execution_used",
        },
        name="execution-root manifest",
    )
    _validate_binding(
        manifest, expected=binding, object_format=object_format, name="execution root"
    )
    if (
        manifest["schema_version"] != "IMMUTABLE_EXECUTION_ROOT_MANIFEST-v0.4"
        or manifest["materialization_mode"] != "IMMUTABLE_GIT_OBJECT_MATERIALIZATION"
        or manifest["observation_semantics"] != "STRUCTURAL_DECLARATION_NOT_KERNEL_ATTESTED"
        or manifest["read_only_observed"] is not True
        or manifest["worktree_execution_used"] is not False
    ):
        raise ComputeAuditError("mutable worktree execution is forbidden by v0.4")
    if (
        manifest["entrypoint_relative_path"] != spec["entrypoint_relative_path"]
        or manifest["trusted_supervisor_relative_path"] != spec["trusted_supervisor_relative_path"]
    ):
        raise ComputeAuditError("execution-root entrypoints differ from workload specification")
    tree_raw = store.read(
        manifest["execution_commit_tree_raw"],
        expected_role="EXECUTION_GIT_TREE",
        name="execution Git tree",
    )
    tree = _parse_git_tree(tree_raw, object_format=object_format)
    entries = manifest["entries"]
    if type(entries) is not list or not entries:
        raise ComputeAuditError("execution-root manifest entries must be nonempty")
    paths: list[str] = []
    for index, entry_value in enumerate(entries):
        entry = require_exact_keys(
            entry_value,
            {
                "byte_length",
                "git_blob_oid",
                "mode",
                "raw_material",
                "relative_path",
                "sha256",
            },
            name=f"execution-root entry {index}",
        )
        relative = _safe_relative_path(entry["relative_path"], name="execution-root path")
        paths.append(relative)
        if entry["mode"] not in {"100644", "100755"}:
            raise ComputeAuditError("execution-root entry mode is not a regular executable/file")
        oid = _require_git_oid(
            entry["git_blob_oid"], object_format=object_format, name="execution-root blob id"
        )
        require_sha256(entry["sha256"], name="execution-root entry SHA-256")
        require_int(entry["byte_length"], name="execution-root entry byte length", minimum=1)
        blob_raw = store.read(
            entry["raw_material"], expected_role="EXECUTION_BLOB", name=f"execution blob {relative}"
        )
        reference = entry["raw_material"]
        if (
            reference["sha256"] != entry["sha256"]
            or reference["byte_length"] != entry["byte_length"]
            or git_blob_id(blob_raw, object_format=object_format) != oid
        ):
            raise ComputeAuditError("execution-root entry differs from its raw Git blob")
        tree_record = tree.get(relative)
        if (
            tree_record is None
            or tree_record["kind"] != "blob"
            or tree_record["mode"] != entry["mode"]
            or tree_record["object_id"] != oid
        ):
            raise ComputeAuditError("execution-root entry differs from the execution Git tree")
    if paths != sorted(set(paths)):
        raise ComputeAuditError("execution-root paths must be sorted and unique")
    for required in (
        spec["entrypoint_relative_path"],
        spec["trusted_supervisor_relative_path"],
    ):
        if required not in paths:
            raise ComputeAuditError("execution-root manifest omits a required executable blob")
    return manifest, tree


def _validate_artifact_manifest(
    raw: bytes,
    *,
    store: RawMaterialStore,
    expected_schema: str,
    expected_semantics: str,
    expected_roles: Sequence[str],
    artifact_raw_role: str,
    binding: Mapping[str, str],
    object_format: str,
    spec: Mapping[str, Any],
    tree: Mapping[str, Mapping[str, str]] | None,
    name: str,
) -> dict[str, Any]:
    manifest = load_json_bytes(raw, name=name, require_canonical=True)
    require_exact_keys(
        manifest,
        {
            *ANALYSIS_FIELDS,
            "entries",
            "observation_semantics",
            "run_id",
            "schema_version",
            "workload_id",
            "workload_kind",
        },
        name=name,
    )
    _validate_binding(manifest, expected=binding, object_format=object_format, name=name)
    if (
        manifest["schema_version"] != expected_schema
        or manifest["observation_semantics"] != expected_semantics
        or manifest["run_id"] != spec["run_id"]
        or manifest["workload_id"] != spec["workload_id"]
        or manifest["workload_kind"] != spec["workload_kind"]
    ):
        raise ComputeAuditError(f"{name} workload binding mismatch")
    entries = manifest["entries"]
    if type(entries) is not list or not entries:
        raise ComputeAuditError(f"{name} entries must be nonempty")
    ids: list[str] = []
    logical_paths: set[str] = set()
    roles: set[str] = set()
    allowed_roles = set(expected_roles)
    for index, value in enumerate(entries):
        keys = {"artifact_id", "logical_path", "raw_material", "role"}
        if tree is not None:
            keys |= {"git_blob_oid", "mode"}
        entry = require_exact_keys(value, keys, name=f"{name} entry {index}")
        artifact_id = require_identifier(entry["artifact_id"], name=f"{name} artifact id")
        ids.append(artifact_id)
        logical_path = _safe_relative_path(entry["logical_path"], name=f"{name} logical path")
        if logical_path in logical_paths:
            raise ComputeAuditError(f"{name} repeats a logical path")
        logical_paths.add(logical_path)
        role = _require_text(entry["role"], name=f"{name} artifact role")
        if role not in allowed_roles:
            raise ComputeAuditError(f"{name} contains an undeclared artifact role")
        roles.add(role)
        artifact_raw = store.read(
            entry["raw_material"],
            expected_role=artifact_raw_role,
            name=f"{name} artifact {artifact_id}",
        )
        if tree is not None:
            oid = _require_git_oid(
                entry["git_blob_oid"], object_format=object_format, name=f"{name} Git blob id"
            )
            if entry["mode"] not in {"100644", "100755"}:
                raise ComputeAuditError(f"{name} input mode is not a regular Git blob")
            record = tree.get(logical_path)
            if (
                git_blob_id(artifact_raw, object_format=object_format) != oid
                or record is None
                or record["kind"] != "blob"
                or record["mode"] != entry["mode"]
                or record["object_id"] != oid
            ):
                raise ComputeAuditError(f"{name} raw input differs from the execution Git tree")
    if ids != sorted(set(ids)):
        raise ComputeAuditError(f"{name} artifact ids must be sorted and unique")
    if roles != allowed_roles:
        raise ComputeAuditError(f"{name} does not cover every required workload role")
    return manifest


def _validate_command_manifest(
    raw: bytes,
    *,
    binding: Mapping[str, str],
    object_format: str,
    spec: Mapping[str, Any],
    execution_root_sha256: str,
    scientific_input_sha256: str,
    workload_spec_sha256: str,
) -> dict[str, Any]:
    command = load_json_bytes(raw, name="workload command manifest", require_canonical=True)
    require_exact_keys(
        command,
        {
            *ANALYSIS_FIELDS,
            "argv",
            "cwd_relative_path",
            "entrypoint_relative_path",
            "environment",
            "environment_sha256",
            "execution_mode",
            "execution_root_manifest_sha256",
            "python_flags",
            "run_id",
            "schema_version",
            "scientific_input_manifest_sha256",
            "shell",
            "workload_id",
            "workload_kind",
            "workload_spec_sha256",
        },
        name="workload command manifest",
    )
    _validate_binding(command, expected=binding, object_format=object_format, name="command")
    if (
        command["schema_version"] != "WORKLOAD_COMMAND_MANIFEST-v0.4"
        or command["execution_mode"] != "IMMUTABLE_GIT_OBJECT_MATERIALIZATION"
        or command["shell"] is not False
        or command["python_flags"] != ["-I", "-B", "-X", "utf8"]
        or command["cwd_relative_path"] != "."
        or command["entrypoint_relative_path"] != spec["entrypoint_relative_path"]
        or command["run_id"] != spec["run_id"]
        or command["workload_id"] != spec["workload_id"]
        or command["workload_kind"] != spec["workload_kind"]
        or command["execution_root_manifest_sha256"] != execution_root_sha256
        or command["scientific_input_manifest_sha256"] != scientific_input_sha256
        or command["workload_spec_sha256"] != workload_spec_sha256
    ):
        raise ComputeAuditError("workload command is not bound to the immutable evidence graph")
    argv = command["argv"]
    if (
        type(argv) is not list
        or not argv
        or not all(type(item) is str and "\x00" not in item for item in argv)
        or argv[0] != spec["entrypoint_relative_path"]
    ):
        raise ComputeAuditError("workload command argv differs from the frozen entrypoint")
    environment = command["environment"]
    if type(environment) is not dict or not all(
        type(key) is str and type(value) is str and "\x00" not in key + value
        for key, value in environment.items()
    ):
        raise ComputeAuditError("workload command environment is malformed")
    require_sha256(command["environment_sha256"], name="command environment SHA-256")
    if sha256_value(environment) != command["environment_sha256"]:
        raise ComputeAuditError("workload command environment hash mismatch")
    seed = environment.get("PYTHONHASHSEED")
    if type(seed) is not str or re.fullmatch(r"(?:0|[1-9][0-9]{0,9})", seed) is None:
        raise ComputeAuditError("workload command lacks a canonical PYTHONHASHSEED")
    if int(seed) > 4294967295:
        raise ComputeAuditError("workload command PYTHONHASHSEED exceeds the CPython range")
    visible = environment.get("CUDA_VISIBLE_DEVICES")
    if spec["workload_kind"] == "SUMO_TRAFFIC_CPU":
        if visible != "":
            raise ComputeAuditError("SUMO CPU workload requires empty CUDA_VISIBLE_DEVICES")
    elif type(visible) is not str or GPU_UUID_RE.fullmatch(visible) is None:
        raise ComputeAuditError("PINN GPU workload requires one canonical raw GPU UUID token")
    return command


def _validate_process_tree(
    raw: bytes,
    *,
    store: RawMaterialStore,
    binding: Mapping[str, str],
    object_format: str,
    spec: Mapping[str, Any],
    command: Mapping[str, Any],
    process_nonce: str,
    process_identity_sha256: str,
    supervisor_executable_sha256: str,
    sumo_executable_sha256: str | None,
) -> dict[str, Any]:
    process_tree = load_json_bytes(raw, name="process-tree manifest", require_canonical=True)
    require_exact_keys(
        process_tree,
        {
            *ANALYSIS_FIELDS,
            "kernel_event_replay_implemented",
            "launcher_owned_cgroup_implemented",
            "observation_semantics",
            "processes",
            "run_id",
            "schema_version",
            "supervisor_process_identity_sha256",
            "supervisor_process_nonce",
            "terminal_cgroup_empty_attested",
            "workload_id",
            "workload_kind",
        },
        name="process-tree manifest",
    )
    _validate_binding(
        process_tree, expected=binding, object_format=object_format, name="process tree"
    )
    if (
        process_tree["schema_version"] != "TRUSTED_PROCESS_TREE_MANIFEST-v0.4"
        or process_tree["observation_semantics"] != "STRUCTURAL_DECLARATION_NOT_KERNEL_EVENT_REPLAY"
        or process_tree["kernel_event_replay_implemented"] is not False
        or process_tree["launcher_owned_cgroup_implemented"] is not False
        or process_tree["terminal_cgroup_empty_attested"] is not False
        or process_tree["run_id"] != spec["run_id"]
        or process_tree["workload_id"] != spec["workload_id"]
        or process_tree["workload_kind"] != spec["workload_kind"]
        or process_tree["supervisor_process_nonce"] != process_nonce
        or process_tree["supervisor_process_identity_sha256"] != process_identity_sha256
    ):
        raise ComputeAuditError("process-tree manifest is not bound to this v0.3 process")
    processes = process_tree["processes"]
    if type(processes) is not list or not processes:
        raise ComputeAuditError("process-tree manifest is empty")
    record_ids: list[str] = []
    records_by_id: dict[str, dict[str, Any]] = {}
    raw_by_id: dict[str, tuple[bytes, bytes, bytes]] = {}
    roles: list[str] = []
    for index, value in enumerate(processes):
        record = require_exact_keys(
            value,
            {
                "argv_raw",
                "environ_raw",
                "executable_raw",
                "parent_record_id",
                "process_record_id",
                "role",
            },
            name=f"process-tree record {index}",
        )
        record_id = require_identifier(record["process_record_id"], name="process record id")
        record_ids.append(record_id)
        records_by_id[record_id] = record
        role = _require_text(record["role"], name="process role")
        if role not in {
            "DECLARED_WORKER",
            "SUMO_TRAFFIC_SIMULATOR",
            "TRUSTED_SUPERVISOR",
        }:
            raise ComputeAuditError("process-tree record has an unsupported role")
        roles.append(role)
        executable_raw = store.read(
            record["executable_raw"],
            expected_role="PROCESS_EXECUTABLE",
            name=f"process {record_id} executable",
        )
        cmdline_raw = store.read(
            record["argv_raw"], expected_role="PROCESS_CMDLINE", name=f"process {record_id} argv"
        )
        environ_raw = store.read(
            record["environ_raw"],
            expected_role="PROCESS_ENVIRON",
            name=f"process {record_id} environment",
        )
        if not executable_raw or not cmdline_raw.endswith(b"\0") or not environ_raw.endswith(b"\0"):
            raise ComputeAuditError("process-tree raw executable/argv/environment is incomplete")
        raw_by_id[record_id] = (executable_raw, cmdline_raw, environ_raw)
    if record_ids != sorted(set(record_ids)):
        raise ComputeAuditError("process-tree record ids must be sorted and unique")
    supervisors = [record for record in processes if record["role"] == "TRUSTED_SUPERVISOR"]
    if len(supervisors) != 1 or supervisors[0]["parent_record_id"] is not None:
        raise ComputeAuditError("process tree requires one root trusted supervisor")
    supervisor = supervisors[0]
    supervisor_id = supervisor["process_record_id"]
    for record in processes:
        parent = record["parent_record_id"]
        if parent is not None and (
            type(parent) is not str
            or parent not in records_by_id
            or parent == record["process_record_id"]
        ):
            raise ComputeAuditError("process-tree parent reference is invalid")
        if record["process_record_id"] != supervisor_id and parent is None:
            raise ComputeAuditError("every declared child process must descend from the supervisor")

    for record in processes:
        cursor = record["process_record_id"]
        seen: set[str] = set()
        while cursor != supervisor_id:
            if cursor in seen:
                raise ComputeAuditError("process-tree ancestry contains a cycle")
            seen.add(cursor)
            parent = records_by_id[cursor]["parent_record_id"]
            if parent is None:
                raise ComputeAuditError(
                    "every declared process ancestry must terminate at the supervisor"
                )
            cursor = parent

    supervisor_executable, supervisor_cmdline, supervisor_environ = raw_by_id[supervisor_id]
    if sha256_bytes(supervisor_executable) != supervisor_executable_sha256:
        raise ComputeAuditError("raw supervisor executable differs from the v0.3 process identity")
    try:
        supervisor_argv = supervisor_cmdline[:-1].decode("utf-8").split("\0")
        supervisor_environment_fields = supervisor_environ[:-1].decode("utf-8").split("\0")
    except UnicodeDecodeError as exc:
        raise ComputeAuditError("raw supervisor argv/environment is not UTF-8") from exc
    if (
        not supervisor_argv
        or any(not item for item in supervisor_argv)
        or spec["trusted_supervisor_relative_path"] not in supervisor_argv
    ):
        raise ComputeAuditError("raw supervisor argv does not name the frozen supervisor")
    observed_environment: dict[str, str] = {}
    for field in supervisor_environment_fields:
        if not field or "=" not in field:
            raise ComputeAuditError("raw supervisor environment is malformed")
        key, value = field.split("=", 1)
        if not key or key in observed_environment:
            raise ComputeAuditError("raw supervisor environment has an ambiguous key")
        observed_environment[key] = value
    if any(observed_environment.get(key) != value for key, value in command["environment"].items()):
        raise ComputeAuditError("raw supervisor environment differs from the command manifest")

    if spec["workload_kind"] == "SUMO_TRAFFIC_CPU" and roles.count("SUMO_TRAFFIC_SIMULATOR") != 1:
        raise ComputeAuditError("SUMO workload requires one declared SUMO traffic process")
    if spec["workload_kind"] == "SUMO_TRAFFIC_CPU":
        sumo_record = next(
            record for record in processes if record["role"] == "SUMO_TRAFFIC_SIMULATOR"
        )
        sumo_executable = raw_by_id[sumo_record["process_record_id"]][0]
        if (
            sumo_executable_sha256 is None
            or sha256_bytes(sumo_executable) != sumo_executable_sha256
        ):
            raise ComputeAuditError(
                "raw SUMO executable differs from the v0.3 SUMO binary identity"
            )
    if spec["workload_kind"] == "PINN_SINGLE_GPU_EAGER" and "SUMO_TRAFFIC_SIMULATOR" in roles:
        raise ComputeAuditError("PINN-only workload retained an undeclared SUMO process")
    return process_tree


def _validate_supervisor_receipt(
    raw: bytes,
    *,
    binding: Mapping[str, str],
    object_format: str,
    spec: Mapping[str, Any],
    expected_hashes: Mapping[str, str],
    process_nonce: str,
    process_identity_sha256: str,
) -> dict[str, Any]:
    receipt = load_json_bytes(raw, name="trusted-supervisor receipt", require_canonical=True)
    require_exact_keys(
        receipt,
        {
            *ANALYSIS_FIELDS,
            "execution_root_manifest_sha256",
            "observation_semantics",
            "post_raw_sha256",
            "pre_raw_sha256",
            "process_identity_sha256",
            "process_nonce",
            "process_tree_manifest_sha256",
            "result_manifest_sha256",
            "run_id",
            "schema_version",
            "scientific_input_manifest_sha256",
            "workload_command_manifest_sha256",
            "workload_id",
            "workload_kind",
            "workload_raw_sha256",
            "workload_spec_sha256",
        },
        name="trusted-supervisor receipt",
    )
    _validate_binding(receipt, expected=binding, object_format=object_format, name="supervisor")
    if (
        receipt["schema_version"] != "TRUSTED_SUPERVISOR_RECEIPT-v0.4"
        or receipt["observation_semantics"] != "STRUCTURAL_BINDING_NOT_TRUSTED_ATTESTATION"
        or receipt["run_id"] != spec["run_id"]
        or receipt["workload_id"] != spec["workload_id"]
        or receipt["workload_kind"] != spec["workload_kind"]
        or receipt["process_nonce"] != process_nonce
        or receipt["process_identity_sha256"] != process_identity_sha256
    ):
        raise ComputeAuditError("supervisor receipt workload/process binding mismatch")
    for field, expected in expected_hashes.items():
        require_sha256(receipt[field], name=f"supervisor {field}")
        if receipt[field] != expected:
            raise ComputeAuditError(f"supervisor receipt {field} mismatch")
    return receipt


def _derive_blocker_statuses(workload_kind: str) -> dict[str, str]:
    if workload_kind not in PROFILE_RULES:
        raise ComputeAuditError("unsupported workload kind for blocker applicability")
    not_applicable = set(PROFILE_RULES[workload_kind]["not_applicable_blockers"])
    statuses = {
        blocker: "N_A" if blocker in not_applicable else "BLOCK" for blocker in HARD_BLOCKERS
    }
    if any(status == "PASS" for status in statuses.values()):  # defensive future guard
        raise ComputeAuditError("the v0.4 structural slice cannot emit PASS")
    return statuses


def verify_evidence_graph(
    *,
    graph_raw: bytes,
    raw_root: Path,
    contract_path: Path = DEFAULT_CONTRACT,
) -> dict[str, Any]:
    """Replay one complete private structural graph and return a non-formal report."""

    contract, contract_raw = load_contract(contract_path)
    graph = load_json_bytes(graph_raw, name="compute evidence graph v0.4", require_canonical=True)
    forbidden = set(contract["binding_policy"]["caller_status_fields_forbidden"])
    if type(graph) is dict and forbidden & set(graph):
        raise ComputeAuditError("caller-supplied formal/blocker status is forbidden")
    require_exact_keys(
        graph,
        {
            "analysis_binding",
            "compute_environment_v03",
            "contract_sha256",
            "execution_binding",
            "graph_id",
            "schema_version",
            "scientific_artifacts",
            "workload_binding",
        },
        name="compute evidence graph v0.4",
    )
    if graph["schema_version"] != GRAPH_SCHEMA:
        raise ComputeAuditError("compute evidence graph schema differs from v0.4")
    require_identifier(graph["graph_id"], name="evidence graph id")
    if graph["contract_sha256"] != sha256_bytes(contract_raw):
        raise ComputeAuditError("evidence graph contract hash mismatch")
    analysis = require_exact_keys(
        graph["analysis_binding"],
        {
            *ANALYSIS_FIELDS,
            "git_object_format",
            "preregistration_report_raw",
        },
        name="analysis binding",
    )
    object_format = analysis["git_object_format"]
    if object_format not in {"sha1", "sha256"}:
        raise ComputeAuditError("unsupported analysis Git object format")
    binding = _binding(analysis)
    _validate_binding(analysis, expected=binding, object_format=object_format, name="analysis")
    if binding["preregistration_commit"] == binding["execution_commit"]:
        raise ComputeAuditError("execution commit must differ from preregistration commit")

    store = RawMaterialStore(raw_root, allowed_roles=set(contract["raw_evidence_roles"]))
    prereg_raw = store.read(
        analysis["preregistration_report_raw"],
        expected_role="PREREGISTRATION_REPORT",
        name="preregistration report",
    )
    _validate_preregistration_report(prereg_raw, binding=binding, object_format=object_format)

    workload_binding = require_exact_keys(
        graph["workload_binding"],
        {"profile", "run_id", "workload_id", "workload_kind", "workload_spec_raw"},
        name="graph workload binding",
    )
    spec_raw = store.read(
        workload_binding["workload_spec_raw"],
        expected_role="WORKLOAD_SPEC",
        name="workload specification",
    )
    spec, rules = _validate_workload_spec(
        spec_raw,
        binding=binding,
        object_format=object_format,
        workload_binding=workload_binding,
    )

    execution = require_exact_keys(
        graph["execution_binding"],
        {
            "execution_root_manifest_raw",
            "process_tree_manifest_raw",
            "trusted_supervisor_receipt_raw",
            "workload_command_manifest_raw",
        },
        name="execution binding",
    )
    execution_root_raw = store.read(
        execution["execution_root_manifest_raw"],
        expected_role="EXECUTION_ROOT_MANIFEST",
        name="execution-root manifest",
    )
    _, execution_tree = _validate_execution_root(
        execution_root_raw,
        store=store,
        binding=binding,
        object_format=object_format,
        spec=spec,
    )

    scientific = require_exact_keys(
        graph["scientific_artifacts"],
        {"result_manifest_raw", "scientific_input_manifest_raw"},
        name="scientific artifact bindings",
    )
    scientific_input_raw = store.read(
        scientific["scientific_input_manifest_raw"],
        expected_role="SCIENTIFIC_INPUT_MANIFEST",
        name="scientific-input manifest",
    )
    if spec["scientific_input_manifest_sha256"] != sha256_bytes(scientific_input_raw):
        raise ComputeAuditError("workload specification does not bind the raw input manifest")
    _validate_artifact_manifest(
        scientific_input_raw,
        store=store,
        expected_schema="SCIENTIFIC_INPUT_MANIFEST-v0.4",
        expected_semantics="RAW_BYTES_PRESENT_NOT_CONSUMPTION_ATTESTED",
        expected_roles=rules["required_input_roles"],
        artifact_raw_role="INPUT_ARTIFACT",
        binding=binding,
        object_format=object_format,
        spec=spec,
        tree=execution_tree,
        name="scientific-input manifest",
    )
    result_raw = store.read(
        scientific["result_manifest_raw"],
        expected_role="RESULT_MANIFEST",
        name="result manifest",
    )
    _validate_artifact_manifest(
        result_raw,
        store=store,
        expected_schema="RESULT_ARTIFACT_MANIFEST-v0.4",
        expected_semantics="RAW_BYTES_COPIED_NOT_SCIENTIFIC_ESTIMAND_REPLAYED",
        expected_roles=rules["required_result_roles"],
        artifact_raw_role="RESULT_ARTIFACT",
        binding=binding,
        object_format=object_format,
        spec=spec,
        tree=None,
        name="result manifest",
    )

    command_raw = store.read(
        execution["workload_command_manifest_raw"],
        expected_role="WORKLOAD_COMMAND_MANIFEST",
        name="workload command manifest",
    )
    command = _validate_command_manifest(
        command_raw,
        binding=binding,
        object_format=object_format,
        spec=spec,
        execution_root_sha256=sha256_bytes(execution_root_raw),
        scientific_input_sha256=sha256_bytes(scientific_input_raw),
        workload_spec_sha256=sha256_bytes(spec_raw),
    )

    compute = require_exact_keys(
        graph["compute_environment_v03"],
        {"post_raw", "pre_raw", "workload_raw"},
        name="v0.3 compute raw triplet",
    )
    pre_raw = store.read(
        compute["pre_raw"], expected_role="COMPUTE_ENV_PRE_V03", name="v0.3 ENV_PRE"
    )
    workload_raw = store.read(
        compute["workload_raw"],
        expected_role="COMPUTE_WORKLOAD_V03",
        name="v0.3 workload receipt",
    )
    post_raw = store.read(
        compute["post_raw"], expected_role="COMPUTE_ENV_POST_V03", name="v0.3 ENV_POST"
    )
    pair = environment_verifier.verify_run(
        pre_raw=pre_raw,
        workload_raw=workload_raw,
        post_raw=post_raw,
        expected_workload_spec_raw_sha256=sha256_bytes(spec_raw),
        expected_scientific_input_manifest_sha256=sha256_bytes(scientific_input_raw),
    )
    if (
        pair.get("internal_consistency") is not True
        or pair.get("raw_replay_complete") is not True
        or pair.get("formal_admission") is not False
        or pair.get("eligible") is not False
        or not set(environment_collector.HARD_BLOCKERS) <= set(pair.get("reason_codes", []))
    ):
        raise ComputeAuditError(
            "v0.3 raw triplet did not remain an internally consistent diagnostic"
        )
    for field in ("run_id", "workload_id"):
        if pair[field] != spec[field]:
            raise ComputeAuditError(f"v0.3 triplet {field} differs from the evidence graph")
    if (
        pair["workload_spec_sha256"] != sha256_bytes(spec_raw)
        or pair["scientific_input_manifest_sha256"] != sha256_bytes(scientific_input_raw)
        or pair["pre_receipt_sha256"] != sha256_bytes(pre_raw)
        or pair["post_receipt_sha256"] != sha256_bytes(post_raw)
        or pair["workload_receipt_sha256"] != sha256_bytes(workload_raw)
    ):
        raise ComputeAuditError("v0.3 pair raw-byte bindings differ from the graph")
    pre = load_json_bytes(pre_raw, name="v0.3 ENV_PRE", require_canonical=True)
    workload = load_json_bytes(workload_raw, name="v0.3 workload", require_canonical=True)
    post = load_json_bytes(post_raw, name="v0.3 ENV_POST", require_canonical=True)
    if (
        pre.get("profile") != spec["profile"]
        or post.get("profile") != spec["profile"]
        or pre.get("process_nonce") != pair["process_nonce"]
        or post.get("process_nonce") != pair["process_nonce"]
        or pre.get("process_identity_sha256") != pair["process_identity_sha256"]
        or post.get("process_identity_sha256") != pair["process_identity_sha256"]
        or workload.get("result_manifest_sha256") != sha256_bytes(result_raw)
        or workload.get("workload_command_manifest_sha256") != sha256_bytes(command_raw)
    ):
        raise ComputeAuditError("v0.3 triplet process/profile/artifact binding mismatch")

    supervisor_executable_sha256 = require_sha256(
        pre["process_identity"]["executable_sha256"],
        name="v0.3 supervisor executable SHA-256",
    )
    sumo_executable_sha256 = None
    if spec["workload_kind"] == "SUMO_TRAFFIC_CPU":
        sumo_executable_sha256 = require_sha256(
            pre["factor_axes"]["sumo_traci_runtime"]["evidence"]["sumo"]["binary_sha256"],
            name="v0.3 SUMO executable SHA-256",
        )

    process_tree_raw = store.read(
        execution["process_tree_manifest_raw"],
        expected_role="PROCESS_TREE_MANIFEST",
        name="process-tree manifest",
    )
    _validate_process_tree(
        process_tree_raw,
        store=store,
        binding=binding,
        object_format=object_format,
        spec=spec,
        command=command,
        process_nonce=pair["process_nonce"],
        process_identity_sha256=pair["process_identity_sha256"],
        supervisor_executable_sha256=supervisor_executable_sha256,
        sumo_executable_sha256=sumo_executable_sha256,
    )
    supervisor_raw = store.read(
        execution["trusted_supervisor_receipt_raw"],
        expected_role="TRUSTED_SUPERVISOR_RECEIPT",
        name="trusted-supervisor receipt",
    )
    supervisor_hashes = {
        "execution_root_manifest_sha256": sha256_bytes(execution_root_raw),
        "post_raw_sha256": sha256_bytes(post_raw),
        "pre_raw_sha256": sha256_bytes(pre_raw),
        "process_tree_manifest_sha256": sha256_bytes(process_tree_raw),
        "result_manifest_sha256": sha256_bytes(result_raw),
        "scientific_input_manifest_sha256": sha256_bytes(scientific_input_raw),
        "workload_command_manifest_sha256": sha256_bytes(command_raw),
        "workload_raw_sha256": sha256_bytes(workload_raw),
        "workload_spec_sha256": sha256_bytes(spec_raw),
    }
    _validate_supervisor_receipt(
        supervisor_raw,
        binding=binding,
        object_format=object_format,
        spec=spec,
        expected_hashes=supervisor_hashes,
        process_nonce=pair["process_nonce"],
        process_identity_sha256=pair["process_identity_sha256"],
    )

    statuses = _derive_blocker_statuses(spec["workload_kind"])
    blocking = [blocker for blocker in HARD_BLOCKERS if statuses[blocker] == "BLOCK"]
    not_applicable = [blocker for blocker in HARD_BLOCKERS if statuses[blocker] == "N_A"]
    if not blocking or any(status == "PASS" for status in statuses.values()):
        raise ComputeAuditError("v0.4 structural slice blocker derivation was weakened")
    raw_records = sorted(store.records, key=canonical_json_bytes)
    report: dict[str, Any] = {
        **binding,
        "blocker_statuses": statuses,
        "blocking_reason_codes": blocking,
        "contract_sha256": sha256_bytes(contract_raw),
        "environment_v03_pair_sha256": pair["pair_sha256"],
        "formal_admission": False,
        "graph_id": graph["graph_id"],
        "graph_raw_sha256": sha256_bytes(graph_raw),
        "not_applicable_blockers": not_applicable,
        "pass_blockers": [],
        "raw_material_count": len(raw_records),
        "raw_material_replay_set_sha256": sha256_value(raw_records),
        "report_schema_version": REPORT_SCHEMA,
        "run_id": spec["run_id"],
        "structural_replay_complete": True,
        "workload_id": spec["workload_id"],
        "workload_kind": spec["workload_kind"],
    }
    report["report_sha256"] = sha256_value(report)
    return report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--output", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        report = verify_evidence_graph(
            graph_raw=arguments.graph.read_bytes(),
            raw_root=arguments.raw_root,
            contract_path=arguments.contract,
        )
        raw = canonical_json_bytes(report)
        if arguments.output is None:
            sys.stdout.buffer.write(raw)
        else:
            write_exclusive(arguments.output, raw)
            sys.stdout.write(f"{report['report_sha256']}\n")
    except (ComputeAuditError, OSError, ValueError) as exc:
        failure = {
            "error_message_sha256": sha256_bytes(str(exc).encode("utf-8", errors="replace")),
            "error_type": type(exc).__name__,
        }
        sys.stderr.buffer.write(canonical_json_bytes(failure))
        return 2
    return STRUCTURAL_ONLY_NOT_FORMALLY_ADMITTED_EXIT_CODE


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
