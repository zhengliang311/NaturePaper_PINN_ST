"""Replay two-stage result-sensitivity preregistration from immutable Git objects.

This verifier is deliberately read-only.  It resolves exact commit and blob objects,
checks the preregistration/execution ancestry relation, and never consults the worktree.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

if __package__:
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
    )
else:  # pragma: no cover - direct-path CLI smoke tests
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
    )


CONTRACT_PATH = "configs/environments/result_sensitivity_preregistration_contract_v0.3.json"
EXPECTED_CONTRACT_SHA256 = "301d29f94976919a273e93e783966d81f24c65bd637100edb71b3dec0517767f"
PLAN_COMMITMENT_ALGORITHM = "SHA256_CANONICAL_JSON_PLAN_ENVELOPE-v1"
ARTIFACT_GROUPS = ("budgets", "inputs", "methods", "metrics")
OBJECT_FORMAT_LENGTHS = {"sha1": 40, "sha256": 64}
SAFE_PATH_COMPONENT = re.compile(r"[A-Za-z0-9_.@+-]+\Z")
GIT_TIMEZONE = re.compile(r"[+-][0-9]{4}\Z")


@dataclass(frozen=True)
class Blob:
    mode: str
    oid: str
    raw: bytes


class GitObjects:
    """Minimal plumbing-only reader with replacement objects disabled."""

    def __init__(self, repository: Path) -> None:
        self.repository = repository.resolve()
        if not self.repository.is_dir():
            raise ComputeAuditError("repository path is not a directory")
        self._environment = {
            key: value for key, value in os.environ.items() if not key.startswith("GIT_")
        }
        self._environment.update(
            {
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_NO_LAZY_FETCH": "1",
                "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_TERMINAL_PROMPT": "0",
                "LC_ALL": "C",
            }
        )
        if self._text("rev-parse", "--is-inside-work-tree") != "true":
            raise ComputeAuditError("repository is not a Git worktree")
        self.object_format = self._text("rev-parse", "--show-object-format")
        if self.object_format not in OBJECT_FORMAT_LENGTHS:
            raise ComputeAuditError("unsupported Git object format")
        if self._text("rev-parse", "--is-shallow-repository") != "false":
            raise ComputeAuditError("Git-object integrity replay requires a non-shallow repository")
        partial_clone = self._run(
            "config",
            "--get-regexp",
            r"^(extensions\.partialClone|remote\..*\.promisor)$",
            accepted=(0, 1),
        )
        if partial_clone.strip():
            raise ComputeAuditError("Git-object integrity replay requires a non-promisor store")
        common_dir_raw = self._text("rev-parse", "--path-format=absolute", "--git-common-dir")
        common_dir = Path(common_dir_raw)
        alternates = common_dir / "objects" / "info" / "alternates"
        try:
            if alternates.is_file() and alternates.read_bytes().strip():
                raise ComputeAuditError(
                    "Git-object integrity replay requires a self-contained object store"
                )
        except OSError as exc:
            raise ComputeAuditError("cannot inspect Git alternate-object configuration") from exc

    def _run(self, *arguments: str, accepted: tuple[int, ...] = (0,)) -> bytes:
        command = [
            "git",
            "--no-replace-objects",
            "-C",
            str(self.repository),
            *arguments,
        ]
        try:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                env=self._environment,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ComputeAuditError("Git object replay command failed to execute") from exc
        if completed.returncode not in accepted:
            raise ComputeAuditError(
                f"Git object replay failed for {arguments[0]!r} (exit {completed.returncode})"
            )
        if completed.stderr:
            raise ComputeAuditError("Git object replay emitted unexpected stderr")
        return completed.stdout

    def _text(self, *arguments: str) -> str:
        try:
            return self._run(*arguments).decode("ascii").strip()
        except UnicodeDecodeError as exc:
            raise ComputeAuditError("Git plumbing output was not ASCII") from exc

    def require_commit(self, oid: object, *, name: str) -> str:
        length = OBJECT_FORMAT_LENGTHS[self.object_format]
        if (
            type(oid) is not str
            or len(oid) != length
            or any(character not in "0123456789abcdef" for character in oid)
        ):
            raise ComputeAuditError(
                f"{name} must be a full lowercase {self.object_format} Git object id"
            )
        if self._text("cat-file", "-t", oid) != "commit":
            raise ComputeAuditError(f"{name} does not identify a commit object")
        return oid

    def require_strict_ancestor(self, ancestor: str, descendant: str) -> None:
        if ancestor == descendant:
            raise ComputeAuditError(
                "execution commit must be a strict descendant of preregistration"
            )
        try:
            completed = subprocess.run(
                [
                    "git",
                    "--no-replace-objects",
                    "-C",
                    str(self.repository),
                    "merge-base",
                    "--is-ancestor",
                    ancestor,
                    descendant,
                ],
                check=False,
                capture_output=True,
                env=self._environment,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ComputeAuditError("Git ancestry query failed to execute") from exc
        if completed.stderr or completed.returncode != 0:
            raise ComputeAuditError("execution commit is not descended from preregistration commit")

    def blob(self, commit: str, path: str) -> Blob:
        require_repository_path(path, name="Git blob path")
        listing = self._run("ls-tree", "-z", "--full-tree", commit, "--", path)
        records = [record for record in listing.split(b"\0") if record]
        if len(records) != 1:
            raise ComputeAuditError(f"required Git blob path is absent or ambiguous: {path}")
        try:
            metadata, raw_path = records[0].split(b"\t", 1)
            mode_raw, object_type, oid_raw = metadata.split(b" ", 2)
            listed_path = raw_path.decode("ascii")
            mode = mode_raw.decode("ascii")
            oid = oid_raw.decode("ascii")
        except (UnicodeDecodeError, ValueError) as exc:
            raise ComputeAuditError("malformed Git tree entry") from exc
        if listed_path != path or object_type != b"blob" or mode not in {"100644", "100755"}:
            raise ComputeAuditError(f"Git path is not a regular file blob: {path}")
        expected_length = OBJECT_FORMAT_LENGTHS[self.object_format]
        if len(oid) != expected_length or any(
            character not in "0123456789abcdef" for character in oid
        ):
            raise ComputeAuditError("Git tree returned an invalid blob object id")
        return Blob(mode=mode, oid=oid, raw=self._run("cat-file", "blob", oid))

    def commit_time(self, commit: str) -> datetime:
        raw = self._run("cat-file", "commit", commit)
        header = raw.split(b"\n\n", 1)[0]
        committer_lines = [line for line in header.splitlines() if line.startswith(b"committer ")]
        if len(committer_lines) != 1:
            raise ComputeAuditError("commit object lacks one unambiguous committer header")
        try:
            timestamp_raw, timezone_raw = committer_lines[0].rsplit(b" ", 2)[-2:]
            timestamp_text = timestamp_raw.decode("ascii")
            timezone_text = timezone_raw.decode("ascii")
            timestamp = int(timestamp_text)
        except (UnicodeDecodeError, ValueError) as exc:
            raise ComputeAuditError("commit object has a malformed committer timestamp") from exc
        if str(timestamp) != timestamp_text or GIT_TIMEZONE.fullmatch(timezone_text) is None:
            raise ComputeAuditError("commit object has a non-canonical committer timestamp")
        try:
            return datetime.fromtimestamp(timestamp, tz=UTC)
        except (OverflowError, OSError, ValueError) as exc:
            raise ComputeAuditError("commit timestamp is outside the supported UTC range") from exc


def require_repository_path(value: object, *, name: str) -> str:
    if type(value) is not str or not value or len(value) > 240 or "\\" in value:
        raise ComputeAuditError(f"{name} must be a bounded repository-relative POSIX path")
    path = PurePosixPath(value)
    components = path.parts
    if (
        path.is_absolute()
        or value != path.as_posix()
        or not components
        or any(
            component in {"", ".", "..", ".git"} or SAFE_PATH_COMPONENT.fullmatch(component) is None
            for component in components
        )
    ):
        raise ComputeAuditError(f"{name} is not a safe repository-relative POSIX path")
    return value


def require_utc(value: object, *, name: str) -> datetime:
    if type(value) is not str or not value.endswith("Z"):
        raise ComputeAuditError(f"{name} must be canonical whole-second UTC ending in Z")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ComputeAuditError(f"{name} is not an ISO-8601 UTC timestamp") from exc
    if parsed.tzinfo != UTC or parsed.microsecond or parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise ComputeAuditError(f"{name} is not canonical whole-second UTC")
    return parsed


def utc_text(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical_plan_commitment(plan: dict[str, Any]) -> str:
    envelope = {
        "algorithm": PLAN_COMMITMENT_ALGORITHM,
        "plan": plan,
    }
    return sha256_value(envelope)


def _validate_contract(contract: dict[str, Any], raw: bytes) -> dict[str, Any]:
    if sha256_bytes(raw) != EXPECTED_CONTRACT_SHA256:
        raise ComputeAuditError("v0.3 preregistration contract differs from authority hash")
    require_exact_keys(
        contract,
        {
            "allowed_artifact_groups",
            "allowed_blob_modes",
            "contract_id",
            "execution_boundary_schemas",
            "formal_policy",
            "git_object_formats",
            "plan_commitment_algorithm",
            "plan_schema_version",
            "registry_relative_path",
            "registry_schema_version",
            "schema_catalog_relative_path",
            "schema_catalog_sha256",
            "schema_version",
        },
        name="v0.3 preregistration contract",
    )
    expected = {
        "allowed_artifact_groups": list(ARTIFACT_GROUPS),
        "allowed_blob_modes": ["100644", "100755"],
        "contract_id": "urban-traffic-result-sensitivity-git-preregistration-v0.3",
        "execution_boundary_schemas": {
            "environment_pre": "PREREGISTRATION_ENV_PRE_BOUNDARY-v0.3",
            "first_result": "PREREGISTRATION_FIRST_RESULT_BOUNDARY-v0.3",
        },
        "formal_policy": {
            "complete_result_sensitivity_semantic_replay_implemented": False,
            "execution_commit_must_be_strict_descendant": True,
            "first_events_must_not_precede_registration": True,
            "formal_preregistration_admission_enabled": False,
            "independent_trusted_timestamp_verification_implemented": False,
            "locked_blobs_must_match_at_preregistration_and_execution_commits": True,
            "preregistration_commit_is_external_input": True,
            "registry_and_plan_must_be_canonical_json": True,
            "worktree_is_not_evidence": True,
        },
        "git_object_formats": {"sha1": 40, "sha256": 64},
        "plan_commitment_algorithm": PLAN_COMMITMENT_ALGORITHM,
        "plan_schema_version": "RESULT_SENSITIVITY_PREREGISTRATION_PLAN-v0.3",
        "registry_relative_path": (
            "configs/environments/result_sensitivity_preregistration_registry_v0.3.json"
        ),
        "registry_schema_version": "RESULT_SENSITIVITY_PREREGISTRATION_REGISTRY-v0.3",
        "schema_catalog_relative_path": (
            "configs/environments/result_sensitivity_preregistration_schema_v0.3.json"
        ),
        "schema_catalog_sha256": (
            "36884f62c41f60496e43665b5c6d52a0510486205f0d7a8d7774c43c5f4b95c4"
        ),
        "schema_version": "RESULT_SENSITIVITY_PREREGISTRATION_CONTRACT-v0.3",
    }
    if contract != expected:
        raise ComputeAuditError("v0.3 preregistration contract semantics differ from authority")
    return contract


def _validate_artifacts(value: object) -> tuple[dict[str, list[dict[str, str]]], list[str]]:
    groups = require_exact_keys(value, ARTIFACT_GROUPS, name="frozen artifact groups")
    normalized: dict[str, list[dict[str, str]]] = {}
    all_paths: list[str] = []
    all_ids: set[str] = set()
    for group in ARTIFACT_GROUPS:
        rows = groups[group]
        if type(rows) is not list or not rows:
            raise ComputeAuditError(f"frozen artifact group {group!r} must be non-empty")
        normalized_rows: list[dict[str, str]] = []
        ordered_ids: list[str] = []
        for index, item in enumerate(rows):
            row = require_exact_keys(
                item,
                {"artifact_id", "blob_sha256", "path"},
                name=f"{group} artifact {index}",
            )
            artifact_id = require_identifier(row["artifact_id"], name=f"{group} artifact id")
            if artifact_id in all_ids:
                raise ComputeAuditError("frozen artifact ids must be globally unique")
            all_ids.add(artifact_id)
            require_sha256(row["blob_sha256"], name=f"{group} blob SHA-256")
            path = require_repository_path(row["path"], name=f"{group} artifact path")
            ordered_ids.append(artifact_id)
            all_paths.append(path)
            normalized_rows.append(dict(row))
        if ordered_ids != sorted(ordered_ids):
            raise ComputeAuditError(f"{group} artifacts must be sorted by artifact id")
        normalized[group] = normalized_rows
    if len(all_paths) != len(set(all_paths)):
        raise ComputeAuditError("one frozen path cannot represent multiple artifacts")
    return normalized, all_paths


def _validate_plan(plan: dict[str, Any], contract: dict[str, Any]) -> dict[str, Any]:
    require_exact_keys(
        plan,
        {
            "analysis_id",
            "first_environment_pre_not_before_utc",
            "first_result_not_before_utc",
            "frozen_artifacts",
            "planned_at_utc",
            "schema_version",
            "status",
        },
        name="v0.3 preregistration plan",
    )
    if plan["schema_version"] != contract["plan_schema_version"]:
        raise ComputeAuditError("preregistration plan schema differs")
    if plan["status"] != "FROZEN_FOR_PREREGISTRATION":
        raise ComputeAuditError("registered-plan object integrity replay requires a frozen plan")
    require_identifier(plan["analysis_id"], name="analysis id")
    planned = require_utc(plan["planned_at_utc"], name="planned time")
    env_not_before = require_utc(
        plan["first_environment_pre_not_before_utc"], name="ENV_PRE not-before time"
    )
    result_not_before = require_utc(
        plan["first_result_not_before_utc"], name="first-result not-before time"
    )
    if env_not_before < planned or result_not_before < env_not_before:
        raise ComputeAuditError("plan event times are not monotonically ordered")
    _validate_artifacts(plan["frozen_artifacts"])
    return plan


def _validate_registry(registry: dict[str, Any], contract: dict[str, Any]) -> list[dict[str, Any]]:
    require_exact_keys(
        registry,
        {"entries", "policy", "registry_id", "schema_version", "status"},
        name="v0.3 preregistration registry",
    )
    if registry["schema_version"] != contract["registry_schema_version"]:
        raise ComputeAuditError("preregistration registry schema differs")
    if registry["registry_id"] != "urban-traffic-result-sensitivity-preregistration-v0.3":
        raise ComputeAuditError("preregistration registry id differs")
    expected_policy = {
        "commit_oid_is_external_not_self_embedded": True,
        "execution_commit_is_strict_descendant": True,
        "raw_git_blob_replay_required": True,
        "temporal_boundary_evidence_required_for_formal_post_execution_admission": True,
    }
    if (
        require_exact_keys(registry["policy"], expected_policy, name="v0.3 registry policy")
        != expected_policy
    ):
        raise ComputeAuditError("preregistration registry policy differs")
    if type(registry["entries"]) is not list:
        raise ComputeAuditError("preregistration registry entries must be a list")
    if registry["status"] == "DRAFT_NO_REGISTERED_ANALYSIS":
        if registry["entries"]:
            raise ComputeAuditError("draft registry cannot contain registered analyses")
        return []
    if registry["status"] != "ACTIVE":
        raise ComputeAuditError("unknown preregistration registry status")
    entries: list[dict[str, Any]] = []
    ordered_ids: list[str] = []
    for index, item in enumerate(registry["entries"]):
        entry = require_exact_keys(
            item,
            {
                "analysis_id",
                "analysis_plan_blob_sha256",
                "analysis_plan_path",
                "canonical_plan_commitment_sha256",
                "entry_id",
                "first_environment_pre_not_before_utc",
                "first_result_not_before_utc",
                "frozen_artifacts",
                "planned_at_utc",
                "registered_at_utc",
                "status",
            },
            name=f"v0.3 registry entry {index}",
        )
        entry_id = require_identifier(entry["entry_id"], name="registry entry id")
        require_identifier(entry["analysis_id"], name="registered analysis id")
        if entry["status"] != "REGISTERED":
            raise ComputeAuditError("active registry entries must be registered")
        require_repository_path(entry["analysis_plan_path"], name="analysis plan path")
        require_sha256(entry["analysis_plan_blob_sha256"], name="analysis plan blob SHA-256")
        require_sha256(
            entry["canonical_plan_commitment_sha256"],
            name="canonical analysis-plan commitment",
        )
        planned = require_utc(entry["planned_at_utc"], name="registered planned time")
        registered = require_utc(entry["registered_at_utc"], name="registration time")
        env_not_before = require_utc(
            entry["first_environment_pre_not_before_utc"],
            name="registered ENV_PRE not-before time",
        )
        result_not_before = require_utc(
            entry["first_result_not_before_utc"],
            name="registered result not-before time",
        )
        if not planned <= registered <= env_not_before <= result_not_before:
            raise ComputeAuditError("registry entry times are not monotonically ordered")
        _validate_artifacts(entry["frozen_artifacts"])
        ordered_ids.append(entry_id)
        entries.append(entry)
    if ordered_ids != sorted(ordered_ids) or len(ordered_ids) != len(set(ordered_ids)):
        raise ComputeAuditError("registry entries must have unique sorted entry ids")
    return entries


def _validate_boundary(
    raw: bytes,
    *,
    name: str,
    schema_version: str,
    event_kind: str,
    analysis_id: str,
    entry_id: str,
    preregistration_commit: str,
    execution_commit: str,
) -> tuple[dict[str, Any], datetime]:
    receipt = load_json_bytes(raw, name=name, require_canonical=True)
    require_exact_keys(
        receipt,
        {
            "analysis_id",
            "entry_id",
            "event_at_utc",
            "event_kind",
            "event_sequence_index",
            "execution_commit",
            "preregistration_commit",
            "process_nonce_sha256",
            "schema_version",
        },
        name=name,
    )
    if receipt["schema_version"] != schema_version or receipt["event_kind"] != event_kind:
        raise ComputeAuditError(f"{name} schema or event kind differs")
    if receipt["analysis_id"] != analysis_id or receipt["entry_id"] != entry_id:
        raise ComputeAuditError(f"{name} is bound to another analysis or registry entry")
    if (
        receipt["preregistration_commit"] != preregistration_commit
        or receipt["execution_commit"] != execution_commit
    ):
        raise ComputeAuditError(f"{name} is bound to another Git commit pair")
    if require_int(receipt["event_sequence_index"], name=f"{name} sequence", minimum=0) != 0:
        raise ComputeAuditError(f"{name} must identify the declared first event")
    require_sha256(receipt["process_nonce_sha256"], name=f"{name} process nonce")
    return receipt, require_utc(receipt["event_at_utc"], name=f"{name} event time")


def _replay_declared_blob(
    git: GitObjects,
    *,
    preregistration_commit: str,
    execution_commit: str,
    path: str,
    declared_sha256: str,
) -> dict[str, str]:
    preregistered = git.blob(preregistration_commit, path)
    execution = git.blob(execution_commit, path)
    preregistered_sha256 = sha256_bytes(preregistered.raw)
    execution_sha256 = sha256_bytes(execution.raw)
    if preregistered.mode != execution.mode:
        raise ComputeAuditError(f"locked blob mode changed after preregistration: {path}")
    if preregistered_sha256 != declared_sha256 or execution_sha256 != declared_sha256:
        raise ComputeAuditError(f"locked blob differs from its preregistered SHA-256: {path}")
    if preregistered.raw != execution.raw:
        raise ComputeAuditError(f"locked blob bytes changed after preregistration: {path}")
    return {
        "blob_sha256": declared_sha256,
        "git_blob_oid": preregistered.oid,
        "mode": preregistered.mode,
        "path": path,
    }


def verify_preregistration(
    *,
    repository: Path,
    preregistration_commit: str,
    execution_commit: str,
    entry_id: str,
    environment_pre_boundary_raw: bytes | None = None,
    first_result_boundary_raw: bytes | None = None,
) -> dict[str, Any]:
    """Replay immutable preregistration state and optional post-execution boundaries."""

    git = GitObjects(repository)
    preregistration_commit = git.require_commit(
        preregistration_commit, name="preregistration commit"
    )
    execution_commit = git.require_commit(execution_commit, name="execution commit")
    git.require_strict_ancestor(preregistration_commit, execution_commit)
    entry_id = require_identifier(entry_id, name="requested registry entry id")

    preregistration_time = git.commit_time(preregistration_commit)
    execution_commit_time = git.commit_time(execution_commit)
    if execution_commit_time < preregistration_time:
        raise ComputeAuditError("execution commit time predates the preregistration commit")

    contract_blob_p = git.blob(preregistration_commit, CONTRACT_PATH)
    contract_blob_e = git.blob(execution_commit, CONTRACT_PATH)
    if contract_blob_p.raw != contract_blob_e.raw or contract_blob_p.mode != contract_blob_e.mode:
        raise ComputeAuditError("v0.3 authority contract changed after preregistration")
    contract = load_json_bytes(
        contract_blob_p.raw, name="v0.3 preregistration contract", require_canonical=True
    )
    _validate_contract(contract, contract_blob_p.raw)

    schema_path = contract["schema_catalog_relative_path"]
    schema_blob_p = git.blob(preregistration_commit, schema_path)
    schema_blob_e = git.blob(execution_commit, schema_path)
    if schema_blob_p.raw != schema_blob_e.raw or schema_blob_p.mode != schema_blob_e.mode:
        raise ComputeAuditError("v0.3 schema catalog changed after preregistration")
    if sha256_bytes(schema_blob_p.raw) != contract["schema_catalog_sha256"]:
        raise ComputeAuditError("v0.3 schema catalog differs from its authority hash")

    registry_path = contract["registry_relative_path"]
    registry_blob_p = git.blob(preregistration_commit, registry_path)
    registry_blob_e = git.blob(execution_commit, registry_path)
    if registry_blob_p.raw != registry_blob_e.raw or registry_blob_p.mode != registry_blob_e.mode:
        raise ComputeAuditError("preregistration registry changed at the execution commit")
    registry = load_json_bytes(
        registry_blob_p.raw, name="v0.3 preregistration registry", require_canonical=True
    )
    entries = _validate_registry(registry, contract)
    matching = [entry for entry in entries if entry["entry_id"] == entry_id]
    if len(matching) != 1:
        raise ComputeAuditError("requested analysis has no unique registered Git-object entry")
    entry = matching[0]
    registered_at = require_utc(entry["registered_at_utc"], name="registration time")
    if preregistration_time != registered_at:
        raise ComputeAuditError(
            "registry registration time must equal the immutable commit committer timestamp"
        )

    plan_path = entry["analysis_plan_path"]
    reserved_paths = {CONTRACT_PATH, registry_path, schema_path, plan_path}
    plan_blob_p = git.blob(preregistration_commit, plan_path)
    plan_blob_e = git.blob(execution_commit, plan_path)
    if plan_blob_p.raw != plan_blob_e.raw or plan_blob_p.mode != plan_blob_e.mode:
        raise ComputeAuditError("analysis plan changed after preregistration")
    if sha256_bytes(plan_blob_p.raw) != entry["analysis_plan_blob_sha256"]:
        raise ComputeAuditError("analysis plan bytes differ from the registry blob hash")
    plan = load_json_bytes(plan_blob_p.raw, name="v0.3 analysis plan", require_canonical=True)
    _validate_plan(plan, contract)
    if canonical_plan_commitment(plan) != entry["canonical_plan_commitment_sha256"]:
        raise ComputeAuditError("canonical analysis-plan commitment differs from registry")
    mirrored_fields = {
        "analysis_id",
        "first_environment_pre_not_before_utc",
        "first_result_not_before_utc",
        "frozen_artifacts",
        "planned_at_utc",
    }
    if any(entry[field] != plan[field] for field in mirrored_fields):
        raise ComputeAuditError("registry entry does not exactly mirror the frozen analysis plan")
    if require_utc(plan["planned_at_utc"], name="planned time") > registered_at:
        raise ComputeAuditError("analysis plan was timestamped after registration")

    artifacts, paths = _validate_artifacts(plan["frozen_artifacts"])
    if any(path in reserved_paths for path in paths):
        raise ComputeAuditError(
            "frozen artifacts cannot create plan/registry/contract self-reference"
        )
    replayed: list[dict[str, str]] = []
    for group in ARTIFACT_GROUPS:
        for artifact in artifacts[group]:
            replayed.append(
                {
                    "artifact_group": group,
                    "artifact_id": artifact["artifact_id"],
                    **_replay_declared_blob(
                        git,
                        preregistration_commit=preregistration_commit,
                        execution_commit=execution_commit,
                        path=artifact["path"],
                        declared_sha256=artifact["blob_sha256"],
                    ),
                }
            )
    replayed.sort(key=lambda row: (row["artifact_group"], row["artifact_id"]))

    if (environment_pre_boundary_raw is None) != (first_result_boundary_raw is None):
        raise ComputeAuditError(
            "ENV_PRE and first-result boundary receipts must be supplied together"
        )
    temporal_replay = environment_pre_boundary_raw is not None
    boundary_hashes: dict[str, str] | None = None
    if temporal_replay:
        assert environment_pre_boundary_raw is not None
        assert first_result_boundary_raw is not None
        _, env_time = _validate_boundary(
            environment_pre_boundary_raw,
            name="first ENV_PRE boundary receipt",
            schema_version=contract["execution_boundary_schemas"]["environment_pre"],
            event_kind="ENV_PRE",
            analysis_id=entry["analysis_id"],
            entry_id=entry_id,
            preregistration_commit=preregistration_commit,
            execution_commit=execution_commit,
        )
        _, result_time = _validate_boundary(
            first_result_boundary_raw,
            name="first result boundary receipt",
            schema_version=contract["execution_boundary_schemas"]["first_result"],
            event_kind="FIRST_RESULT",
            analysis_id=entry["analysis_id"],
            entry_id=entry_id,
            preregistration_commit=preregistration_commit,
            execution_commit=execution_commit,
        )
        env_not_before = require_utc(
            plan["first_environment_pre_not_before_utc"], name="ENV_PRE not-before time"
        )
        result_not_before = require_utc(
            plan["first_result_not_before_utc"], name="result not-before time"
        )
        if env_time < registered_at or env_time < env_not_before:
            raise ComputeAuditError(
                "first ENV_PRE event predates preregistration or its plan boundary"
            )
        if result_time < registered_at or result_time < result_not_before:
            raise ComputeAuditError("first result predates preregistration or its plan boundary")
        if env_time < execution_commit_time or result_time < execution_commit_time:
            raise ComputeAuditError("execution boundary event predates its bound execution commit")
        if result_time < env_time:
            raise ComputeAuditError("first result predates the first ENV_PRE event")
        boundary_hashes = {
            "first_environment_pre_boundary_sha256": sha256_bytes(environment_pre_boundary_raw),
            "first_result_boundary_sha256": sha256_bytes(first_result_boundary_raw),
        }

    chronology_consistent = bool(temporal_replay)
    reason_codes = [
        "COMPLETE_RESULT_SENSITIVITY_PLAN_SEMANTIC_REPLAY_NOT_IMPLEMENTED",
        "INDEPENDENT_TRUSTED_TIMESTAMP_NOT_IMPLEMENTED",
    ]
    if not chronology_consistent:
        reason_codes.append("POST_EXECUTION_BOUNDARY_EVIDENCE_NOT_SUPPLIED")
    reason_codes.sort()
    report: dict[str, Any] = {
        "analysis_id": entry["analysis_id"],
        "canonical_plan_commitment_sha256": entry["canonical_plan_commitment_sha256"],
        "contract_sha256": EXPECTED_CONTRACT_SHA256,
        "entry_id": entry_id,
        "execution_commit": execution_commit,
        "execution_commit_time_utc": utc_text(execution_commit_time),
        "declared_chronology_consistency_passed": chronology_consistent,
        "formal_post_execution_preregistration_admission": False,
        "formal_preregistration_admission": False,
        "frozen_artifact_count": len(replayed),
        "frozen_artifact_replay_set_sha256": sha256_value(replayed),
        "git_object_format": git.object_format,
        "git_object_integrity_replay_passed": True,
        "mode": (
            "POST_EXECUTION_OBJECT_INTEGRITY_AND_DECLARED_CHRONOLOGY_AUDIT"
            if chronology_consistent
            else "REGISTERED_PLAN_OBJECT_INTEGRITY_PREFLIGHT"
        ),
        "preregistration_commit": preregistration_commit,
        "preregistration_commit_time_utc": utc_text(preregistration_time),
        "reason_codes": reason_codes,
        "registry_blob_sha256": sha256_bytes(registry_blob_p.raw),
        "schema_catalog_sha256": sha256_bytes(schema_blob_p.raw),
        "schema_version": "RESULT_SENSITIVITY_PREREGISTRATION_REPORT-v0.3",
    }
    if boundary_hashes is not None:
        report["boundary_receipts"] = boundary_hashes
    return report


def _read_optional(path: Path | None, *, name: str) -> bytes | None:
    if path is None:
        return None
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ComputeAuditError(f"cannot read {name}") from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only Git-object replay for two-stage preregistration v0.3"
    )
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--preregistration-commit", required=True)
    parser.add_argument("--execution-commit", required=True)
    parser.add_argument("--entry-id", required=True)
    parser.add_argument("--environment-pre-boundary", type=Path)
    parser.add_argument("--first-result-boundary", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        report = verify_preregistration(
            repository=arguments.repository,
            preregistration_commit=arguments.preregistration_commit,
            execution_commit=arguments.execution_commit,
            entry_id=arguments.entry_id,
            environment_pre_boundary_raw=_read_optional(
                arguments.environment_pre_boundary, name="ENV_PRE boundary receipt"
            ),
            first_result_boundary_raw=_read_optional(
                arguments.first_result_boundary, name="first-result boundary receipt"
            ),
        )
    except ComputeAuditError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(canonical_json_bytes(report))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
