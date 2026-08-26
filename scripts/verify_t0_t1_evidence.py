#!/usr/bin/env python3
"""Fail-closed verification for the two-phase T0/T1 evidence bundle.

The evidence report and checksum manifest are intentionally committed after
the source revision that they attest.  This verifier enforces that protocol in
both supported phases:

``index``
    ``HEAD`` is the attested source revision.  Exactly the report and manifest
    must differ in the stage-zero index, with no unstaged or untracked files.

``committed``
    ``HEAD`` is a single-parent evidence commit and ``HEAD^`` is the attested
    source revision.  The evidence commit must change exactly the report and
    manifest, and the worktree/index must be clean.

In either phase, the portable checksum verifier is run against the matching
Git snapshot.  The JSON report is parsed strictly (duplicate keys and non-
finite constants are rejected), its formal preconditions must all be true,
and every declared source digest is recomputed from the attested Git tree.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import types
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Literal, Sequence


SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
DEFAULT_REPORT = Path("reports/verification/t0_t1_software_verification.json")
DEFAULT_MANIFEST = Path("checksums.sha256")
RUNNER_PATH = "scripts/run_t0_t1_verification.py"
_OBJECT_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", re.ASCII)
_SAFE_GIT_ENVIRONMENT = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_TERMINAL_PROMPT": "0",
}
_GIT_HARDENING_ARGUMENTS = (
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.untrackedCache=false",
    "-c",
    "advice.graftFileDeprecated=false",
)
_GIT_EXECUTABLE: Path | None = None
_FORBIDDEN_IMPORT_SUFFIXES = frozenset(
    {".dll", ".pth", ".pyc", ".pyd", ".pyo", ".so"}
)
_REGULAR_CODE_MODES = frozenset({"100644", "100755"})
_EVIDENCE_BASE_CRITERIA = (
    "git_revision_recorded",
    "git_environment_safe",
    "working_tree_status_observed",
    "working_tree_clean",
    "isolated_linked_worktree",
    "detached_head",
    "all_declared_source_hashes_present",
    "isolated_python_execution",
)
_EXECUTION_STABILITY_CRITERIA = (
    "git_revision_stable",
    "working_tree_remained_clean",
    "source_hashes_stable",
)
_EXPECTED_EXECUTION_CRITERIA = frozenset(
    tuple(f"pre_{name}" for name in _EVIDENCE_BASE_CRITERIA)
    + tuple(f"post_{name}" for name in _EVIDENCE_BASE_CRITERIA)
    + _EXECUTION_STABILITY_CRITERIA
)
_EXPECTED_IMPORT_SCAN_KEYS = frozenset(
    {
        "passed",
        "roots",
        "head_revision",
        "head_tree_file_count",
        "filesystem_file_count",
        "worktree_bytes_match_head",
        "forbidden_or_untracked_paths",
        "errors",
    }
)
_EXPECTED_EXECUTION_GUARD_KEYS = frozenset(
    {"passed", "isolated", "dont_write_bytecode", "safe_path", "import_artifact_scan"}
)
_EXPECTED_GIT_PROVENANCE_KEYS = frozenset(
    {
        "revision",
        "unsupported_git_environment_overrides",
        "working_tree_dirty",
        "isolated_linked_worktree",
        "detached_head",
        "python_execution_guard",
        "provenance_is_a_numerical_check_criterion",
    }
)
_EXPECTED_PROVENANCE_KEYS = frozenset(
    {
        "repository_root",
        "python_version",
        "platform",
        "numpy_version",
        "scipy_version",
        "floating_dtype",
        "determinism",
        "git",
        "source_sha256",
        "evidence_preconditions",
        "execution_snapshot",
    }
)
_STABLE_PROVENANCE_KEYS = (
    "repository_root",
    "python_version",
    "platform",
    "numpy_version",
    "scipy_version",
    "floating_dtype",
    "determinism",
)
_EXPECTED_DETERMINISM_KEYS = frozenset(
    {"scope", "artifact_bytes_deterministic", "random_seeds"}
)
_EXPECTED_RANDOM_SEED_KEYS = frozenset(
    {
        "T1_GENERAL_MXN_WEIGHTED_LEXIMIN_ORACLE",
        "T1_STANDALONE_PARTIAL_FIFO_SEMANTICS",
        "T1_STANDALONE_PARTIAL_FIFO_EXACT_REFERENCE",
        "T1_CYCLIC_NETWORK_MASS",
    }
)
EXPECTED_SCHEMA_VERSION = "1.7.0"
EXPECTED_REPORT_ID = "T0-T1-SOFTWARE-VERIFICATION-v7"
EXPECTED_RUNNER_VERSION = "1.7.0"
REQUIRED_CHECK_IDS = (
    "T0_CLOSED_BOUNDARY_MASS",
    "T0_OPEN_BOUNDARY_LEDGER",
    "T0_RIEMANN_SHOCK_DIRECTION",
    "T0_RIEMANN_GRID_CONVERGENCE",
    "T0_INCIDENT_INTERFACE",
    "T1_FULL_FIFO_DIVERGE",
    "T1_PRIORITY_MERGE",
    "T1_SMALL_NETWORK_MASS",
    "T1_FINITE_STORAGE_SPILLBACK",
    "T1_TIME_VARYING_MOVEMENT_CAPACITY",
    "T1_GENERAL_MXN_FULL_FIFO",
    "T1_GENERAL_MXN_WEIGHTED_LEXIMIN_ORACLE",
    "T1_STANDALONE_PARTIAL_FIFO_SEMANTICS",
    "T1_STANDALONE_PARTIAL_FIFO_EXACT_REFERENCE",
    "T1_STANDALONE_SIGNAL_STATE_MACHINE",
    "T1_CYCLIC_NETWORK_MASS",
)
BLOCKED_CHECK_ID = "T1_URBAN_JUNCTION_INTEGRATED_FALSIFICATION"
_EXPECTED_TOP_LEVEL_KEYS = frozenset(
    {
        "schema_version",
        "report_id",
        "report_type",
        "runner_version",
        "generated_at_utc",
        "evidence_use",
        "gate_mapping",
        "provenance",
        "coverage",
        "checks",
        "summary",
    }
)
Phase = Literal["index", "committed"]


class EvidenceVerificationError(ValueError):
    """Raised when the bundle cannot be trusted as formal evidence."""


@dataclass(frozen=True, slots=True)
class _EvidenceArtifact:
    relative_path: str
    mode: str
    object_id: str
    payload: bytes


@dataclass(frozen=True, slots=True)
class _PhaseSnapshot:
    phase: Phase
    evidence_revision: str
    source_revision: str
    changed_paths: tuple[str, ...]
    artifacts: tuple[_EvidenceArtifact, ...]
    tracked_snapshot_sha256: str


@dataclass(frozen=True, slots=True)
class EvidenceVerificationResult:
    """Machine-readable summary of a successful evidence verification."""

    phase: Phase
    evidence_revision: str
    source_revision: str
    report: str
    manifest: str
    checksum_files_verified: int
    source_files_verified: int


def _git_environment() -> dict[str, str]:
    overrides = sorted(
        name
        for name, value in os.environ.items()
        if name.startswith("GIT_")
        and (
            name not in _SAFE_GIT_ENVIRONMENT
            or value != _SAFE_GIT_ENVIRONMENT[name]
        )
    )
    if overrides:
        raise EvidenceVerificationError(
            f"unsupported Git environment overrides: {overrides!r}"
        )
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("GIT_")
    }
    environment.update(_SAFE_GIT_ENVIRONMENT)
    return environment

def _resolved_git_executable() -> Path:
    """Resolve and pin the Git executable before repository inspection."""

    global _GIT_EXECUTABLE
    if _GIT_EXECUTABLE is not None:
        return _GIT_EXECUTABLE
    discovered = shutil.which("git")
    if discovered is None:
        raise EvidenceVerificationError("cannot resolve an absolute Git executable")
    try:
        resolved = Path(discovered).resolve(strict=True)
    except OSError as exc:
        raise EvidenceVerificationError(
            "cannot resolve an absolute Git executable"
        ) from exc
    if not resolved.is_absolute() or not resolved.is_file():
        raise EvidenceVerificationError(
            "resolved Git executable is not an absolute regular file"
        )
    _GIT_EXECUTABLE = resolved
    return resolved


def _git_command(*arguments: str) -> list[str]:
    return [os.fspath(_resolved_git_executable()), *_GIT_HARDENING_ARGUMENTS, *arguments]



def _verifier_execution_guard() -> None:
    isolated = bool(sys.flags.isolated)
    dont_write_bytecode = bool(sys.flags.dont_write_bytecode)
    safe_path = bool(getattr(sys.flags, "safe_path", False))
    if not (isolated and dont_write_bytecode and safe_path):
        raise EvidenceVerificationError(
            "formal verifier requires isolated Python with -I -B"
        )
    _git_environment()
    _resolved_git_executable()


def _is_reparse_point(path: Path) -> bool:
    try:
        metadata = path.lstat()
    except OSError:
        return True
    if stat.S_ISLNK(metadata.st_mode):
        return True
    is_junction = getattr(path, "is_junction", None)
    if is_junction is not None and is_junction():
        return True
    attributes = getattr(metadata, "st_file_attributes", 0)
    return bool(
        attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def _git(root: Path, *arguments: str) -> bytes:
    try:
        completed = subprocess.run(
            _git_command(*arguments),
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=30.0,
            env=_git_environment(),
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        raise EvidenceVerificationError("cannot execute Git safely") from exc
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        command = arguments[0] if arguments else "command"
        raise EvidenceVerificationError(
            f"Git {command!r} inspection failed: {detail or 'unknown error'}"
        )
    if completed.stderr:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()
        command = arguments[0] if arguments else "command"
        raise EvidenceVerificationError(
            f"Git {command!r} inspection emitted unexpected stderr: "
            f"{detail or '<non-text stderr>'}"
        )
    return completed.stdout


def _strict_utf8(payload: bytes, *, description: str) -> str:
    try:
        return payload.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise EvidenceVerificationError(f"{description} is not valid UTF-8") from exc


def _canonical_relative(raw: str, *, description: str) -> str:
    if (
        not raw
        or raw != raw.strip()
        or "\\" in raw
        or raw.startswith("/")
        or any(ord(character) < 32 or ord(character) == 127 for character in raw)
    ):
        raise EvidenceVerificationError(
            f"{description} is not a canonical repository-relative POSIX path"
        )
    parts = raw.split("/")
    if any(part in {"", ".", ".."} or ":" in part for part in parts):
        raise EvidenceVerificationError(
            f"{description} is not a canonical repository-relative POSIX path"
        )
    parsed = PurePosixPath(raw)
    if parsed.is_absolute() or parsed.as_posix() != raw:
        raise EvidenceVerificationError(
            f"{description} is not a canonical repository-relative POSIX path"
        )
    return raw


def _git_paths(payload: bytes, *, description: str) -> tuple[str, ...]:
    records = payload.split(b"\0")
    if records[-1] == b"":
        records.pop()
    decoded: list[str] = []
    seen: set[str] = set()
    for record in records:
        path = _canonical_relative(
            _strict_utf8(record, description=description),
            description=description,
        )
        if path in seen:
            raise EvidenceVerificationError(f"{description} contains a duplicate path")
        seen.add(path)
        decoded.append(path)
    return tuple(sorted(decoded))


def _object_id(root: Path, revision: str) -> str:
    value = _strict_utf8(
        _git(root, "rev-parse", "--verify", f"{revision}^{{commit}}"),
        description="Git object identifier",
    ).strip()
    if _OBJECT_ID.fullmatch(value) is None:
        raise EvidenceVerificationError("Git returned a non-canonical object identifier")
    return value


def _require_git_root(root: Path) -> None:
    reported_text = _strict_utf8(
        _git(root, "rev-parse", "--show-toplevel"),
        description="Git repository root",
    ).strip()
    try:
        reported = Path(reported_text).resolve(strict=True)
    except OSError as exc:
        raise EvidenceVerificationError("Git repository root cannot be resolved") from exc
    if reported != root:
        raise EvidenceVerificationError("selected root is not the Git repository root")


def _validated_object_id(raw: bytes, *, description: str) -> str:
    try:
        value = raw.decode("ascii", errors="strict")
    except UnicodeDecodeError as exc:
        raise EvidenceVerificationError(f"{description} is not ASCII") from exc
    if _OBJECT_ID.fullmatch(value) is None:
        raise EvidenceVerificationError(f"{description} is not a canonical object ID")
    return value


def _tree_entry(
    root: Path,
    revision: str,
    relative: str,
) -> tuple[str, str] | None:
    payload = _git(
        root,
        "ls-tree",
        "-z",
        "--full-tree",
        revision,
        "--",
        relative,
    )
    records = [item for item in payload.split(b"\0") if item]
    if not records:
        return None
    if len(records) != 1:
        raise EvidenceVerificationError(
            f"Git tree contains ambiguous evidence path {relative!r}"
        )
    metadata, separator, raw_path = records[0].partition(b"\t")
    fields = metadata.split(b" ")
    if not separator or len(fields) != 3:
        raise EvidenceVerificationError("cannot parse Git tree evidence metadata")
    path = _canonical_relative(
        _strict_utf8(raw_path, description="Git tree evidence path"),
        description="Git tree evidence path",
    )
    if path != relative:
        raise EvidenceVerificationError("Git tree returned an unexpected evidence path")
    try:
        mode = fields[0].decode("ascii", errors="strict")
        object_type = fields[1].decode("ascii", errors="strict")
    except UnicodeDecodeError as exc:
        raise EvidenceVerificationError("Git tree metadata is not ASCII") from exc
    object_id = _validated_object_id(
        fields[2],
        description="Git tree evidence object ID",
    )
    if object_type != "blob":
        raise EvidenceVerificationError(
            f"Git tree evidence path {relative!r} is not a blob"
        )
    return mode, object_id


def _index_entry(root: Path, relative: str) -> tuple[str, str] | None:
    payload = _git(root, "ls-files", "--stage", "-z", "--", relative)
    records = [item for item in payload.split(b"\0") if item]
    if not records:
        return None
    if len(records) != 1:
        raise EvidenceVerificationError(
            f"Git index contains ambiguous evidence path {relative!r}"
        )
    metadata, separator, raw_path = records[0].partition(b"\t")
    fields = metadata.split(b" ")
    if not separator or len(fields) != 3:
        raise EvidenceVerificationError("cannot parse Git index evidence metadata")
    path = _canonical_relative(
        _strict_utf8(raw_path, description="Git index evidence path"),
        description="Git index evidence path",
    )
    if path != relative:
        raise EvidenceVerificationError("Git index returned an unexpected evidence path")
    try:
        mode = fields[0].decode("ascii", errors="strict")
        stage = fields[2].decode("ascii", errors="strict")
    except UnicodeDecodeError as exc:
        raise EvidenceVerificationError("Git index metadata is not ASCII") from exc
    if stage != "0":
        raise EvidenceVerificationError(
            f"Git index evidence path {relative!r} is unmerged"
        )
    object_id = _validated_object_id(
        fields[1],
        description="Git index evidence object ID",
    )
    kind = _strict_utf8(
        _git(root, "cat-file", "-t", object_id),
        description="Git index evidence object type",
    ).strip()
    if kind != "blob":
        raise EvidenceVerificationError(
            f"Git index evidence path {relative!r} is not a blob"
        )
    return mode, object_id


def _raw_commit_parent(root: Path, commit: str) -> str:
    payload = _git(root, "cat-file", "commit", commit)
    header, separator, _ = payload.partition(b"\n\n")
    if not separator:
        raise EvidenceVerificationError("evidence commit object has no header terminator")
    tree_headers = [line[5:] for line in header.splitlines() if line.startswith(b"tree ")]
    parent_headers = [
        line[7:] for line in header.splitlines() if line.startswith(b"parent ")
    ]
    if len(tree_headers) != 1:
        raise EvidenceVerificationError("evidence commit must have exactly one tree")
    _validated_object_id(tree_headers[0], description="evidence commit tree ID")
    if len(parent_headers) != 1:
        raise EvidenceVerificationError(
            "committed evidence HEAD must have exactly one raw parent"
        )
    parent = _validated_object_id(
        parent_headers[0],
        description="evidence commit parent ID",
    )
    parent_type = _strict_utf8(
        _git(root, "cat-file", "-t", parent),
        description="evidence parent object type",
    ).strip()
    if parent_type != "commit":
        raise EvidenceVerificationError("evidence commit parent is not a commit")
    return parent


def _bundle_path(root: Path, selected: Path, *, description: str) -> tuple[Path, str]:
    candidate = selected if selected.is_absolute() else root / selected
    candidate = Path(os.path.abspath(os.fspath(candidate)))
    try:
        relative_path = candidate.relative_to(root)
    except ValueError as exc:
        raise EvidenceVerificationError(f"{description} is outside the repository") from exc
    relative = _canonical_relative(
        relative_path.as_posix(),
        description=f"{description} path",
    )
    cursor = root
    for part in relative_path.parts:
        cursor = cursor / part
        if _is_reparse_point(cursor):
            raise EvidenceVerificationError(f"{description} traverses a symbolic link")
    return candidate, relative


def _require_regular_file(path: Path, *, description: str) -> None:
    try:
        metadata = path.stat(follow_symlinks=False)
    except (FileNotFoundError, OSError) as exc:
        raise EvidenceVerificationError(f"{description} is missing or unreadable") from exc
    if not stat.S_ISREG(metadata.st_mode) or _is_reparse_point(path):
        raise EvidenceVerificationError(f"{description} is not a regular file")
    if getattr(metadata, "st_nlink", 1) != 1:
        raise EvidenceVerificationError(f"{description} must not be a hard link")


def _worktree_residue(root: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    unstaged = _git_paths(
        _git(root, "diff", "--no-ext-diff", "--name-only", "--no-renames", "-z", "--"),
        description="unstaged path",
    )
    untracked = _git_paths(
        _git(root, "ls-files", "--others", "--exclude-standard", "-z"),
        description="untracked path",
    )
    return unstaged, untracked


def _require_exact_paths(
    actual: tuple[str, ...],
    expected: tuple[str, ...],
    *,
    description: str,
) -> None:
    if set(actual) != set(expected) or len(actual) != len(expected):
        raise EvidenceVerificationError(
            f"{description} must contain exactly {list(expected)!r}; found {list(actual)!r}"
        )


def _tracked_snapshot_payload(
    root: Path,
    phase: Phase,
    head: str,
) -> bytes:
    if phase == "index":
        return _git(root, "ls-files", "--stage", "-z")
    if phase == "committed":
        return _git(
            root,
            "ls-tree",
            "-r",
            "-z",
            "--full-tree",
            head,
        )
    raise EvidenceVerificationError(f"unsupported evidence phase: {phase!r}")


def _phase_snapshot(
    root: Path,
    phase: Phase,
    *,
    evidence_paths: tuple[str, str],
) -> _PhaseSnapshot:
    head = _object_id(root, "HEAD")
    tracked_snapshot = _tracked_snapshot_payload(root, phase, head)
    if phase == "index":
        changed = _git_paths(
            _git(
                root,
                "diff",
                "--no-ext-diff",
                "--cached",
                "--name-only",
                "--no-renames",
                "-z",
                head,
                "--",
            ),
            description="staged path",
        )
        _require_exact_paths(
            changed,
            tuple(sorted(evidence_paths)),
            description="staged evidence diff",
        )
        source = head
    elif phase == "committed":
        source = _raw_commit_parent(root, head)
        changed = _git_paths(
            _git(
                root,
                "diff-tree",
                "--no-ext-diff",
                "--no-commit-id",
                "--name-only",
                "--no-renames",
                "-r",
                "-z",
                source,
                head,
                "--",
            ),
            description="evidence commit path",
        )
        _require_exact_paths(
            changed,
            tuple(sorted(evidence_paths)),
            description="evidence commit diff",
        )
    else:
        raise EvidenceVerificationError(f"unsupported evidence phase: {phase!r}")

    artifacts: list[_EvidenceArtifact] = []
    for relative in sorted(evidence_paths):
        if _tree_entry(root, source, relative) is not None:
            raise EvidenceVerificationError(
                f"evidence path {relative!r} already exists in the source revision"
            )
        target = (
            _index_entry(root, relative)
            if phase == "index"
            else _tree_entry(root, head, relative)
        )
        if target is None:
            raise EvidenceVerificationError(
                f"evidence path {relative!r} is absent from the target snapshot"
            )
        mode, object_id = target
        if mode != "100644":
            raise EvidenceVerificationError(
                f"evidence path {relative!r} must be added as mode 100644"
            )
        artifacts.append(
            _EvidenceArtifact(
                relative_path=relative,
                mode=mode,
                object_id=object_id,
                payload=_git(root, "cat-file", "blob", object_id),
            )
        )

    unstaged, untracked = _worktree_residue(root)
    if unstaged or untracked:
        raise EvidenceVerificationError(
            "evidence verification requires no unstaged or untracked paths; "
            f"unstaged={list(unstaged)!r}, untracked={list(untracked)!r}"
        )
    if phase == "committed":
        staged = _git_paths(
            _git(
                root,
                "diff",
                "--no-ext-diff",
                "--cached",
                "--name-only",
                "--no-renames",
                "-z",
                head,
                "--",
            ),
            description="staged path",
        )
        if staged:
            raise EvidenceVerificationError(
                f"committed evidence verification requires a clean index; found {list(staged)!r}"
            )
    if _object_id(root, "HEAD") != head:
        raise EvidenceVerificationError("Git HEAD changed while capturing evidence state")
    if _tracked_snapshot_payload(root, phase, head) != tracked_snapshot:
        raise EvidenceVerificationError(
            f"Git {phase} metadata changed while capturing evidence state"
        )
    return _PhaseSnapshot(
        phase=phase,
        evidence_revision=head,
        source_revision=source,
        changed_paths=changed,
        artifacts=tuple(artifacts),
        tracked_snapshot_sha256=hashlib.sha256(tracked_snapshot).hexdigest(),
    )


def _reject_json_constant(value: str) -> None:
    raise EvidenceVerificationError(f"report contains non-finite JSON constant {value!r}")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EvidenceVerificationError(f"report contains duplicate JSON key {key!r}")
        result[key] = value
    return result


def _parse_report(payload: bytes) -> dict[str, Any]:
    text = _strict_utf8(payload, description="evidence report")
    try:
        value = json.loads(
            text,
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
        )
    except EvidenceVerificationError:
        raise
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise EvidenceVerificationError("evidence report is not strict JSON") from exc
    if not isinstance(value, dict):
        raise EvidenceVerificationError("evidence report root must be a JSON object")
    _reject_nonfinite_values(value)
    return value


def _reject_nonfinite_values(value: Any, *, path: str = "$") -> None:
    if isinstance(value, float):
        if not math.isfinite(value):
            raise EvidenceVerificationError(
                f"report contains a non-finite number at {path}"
            )
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _reject_nonfinite_values(item, path=f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _reject_nonfinite_values(item, path=f"{path}.{key}")


def _verify_report_structure(report: dict[str, Any]) -> None:
    if set(report) != _EXPECTED_TOP_LEVEL_KEYS:
        missing = sorted(_EXPECTED_TOP_LEVEL_KEYS - set(report))
        extra = sorted(set(report) - _EXPECTED_TOP_LEVEL_KEYS)
        raise EvidenceVerificationError(
            f"report top-level schema mismatch; missing={missing!r}, extra={extra!r}"
        )
    expected_scalars = {
        "schema_version": EXPECTED_SCHEMA_VERSION,
        "report_id": EXPECTED_REPORT_ID,
        "report_type": "SOFTWARE_VERIFICATION_ONLY",
        "runner_version": EXPECTED_RUNNER_VERSION,
    }
    for key, expected in expected_scalars.items():
        if report.get(key) != expected:
            raise EvidenceVerificationError(
                f"report {key} does not equal the frozen evidence contract"
            )
    generated_at = report.get("generated_at_utc")
    if not isinstance(generated_at, str) or not generated_at.endswith("Z"):
        raise EvidenceVerificationError(
            "report generated_at_utc must be a canonical UTC timestamp"
        )
    try:
        parsed_generated_at = datetime.fromisoformat(
            generated_at[:-1] + "+00:00"
        )
    except ValueError as exc:
        raise EvidenceVerificationError(
            "report generated_at_utc must be a canonical UTC timestamp"
        ) from exc
    canonical_generated_at = parsed_generated_at.astimezone(timezone.utc).isoformat()
    canonical_generated_at = canonical_generated_at.replace("+00:00", "Z")
    if (
        parsed_generated_at.utcoffset() != timezone.utc.utcoffset(None)
        or canonical_generated_at != generated_at
    ):
        raise EvidenceVerificationError(
            "report generated_at_utc must be a canonical UTC timestamp"
        )

    evidence_use = _mapping(
        report.get("evidence_use"),
        description="report evidence_use",
    )
    for key in (
        "scientific_evidence",
        "paper_evidence",
        "causal_evidence",
        "field_validation",
    ):
        if evidence_use.get(key) is not False:
            raise EvidenceVerificationError(
                f"software report must record evidence_use.{key}=false"
            )
    if not isinstance(evidence_use.get("statement"), str):
        raise EvidenceVerificationError("report evidence boundary statement is missing")

    gate_mapping = _mapping(
        report.get("gate_mapping"),
        description="report gate_mapping",
    )
    if (
        gate_mapping.get("candidate_gate") != "G3"
        or gate_mapping.get("gate_decision") != "NOT_ASSESSED"
        or gate_mapping.get("gp2_decision") != "NOT_ASSESSED"
        or gate_mapping.get("automatic_gate_transition_allowed") is not False
    ):
        raise EvidenceVerificationError(
            "software report gate boundary is not fail-closed"
        )

    raw_checks = report.get("checks")
    if not isinstance(raw_checks, list):
        raise EvidenceVerificationError("report checks must be a JSON array")
    expected_order = (*REQUIRED_CHECK_IDS, BLOCKED_CHECK_ID)
    check_ids: list[str] = []
    checks: dict[str, dict[str, Any]] = {}
    for index, raw_check in enumerate(raw_checks):
        check = _mapping(raw_check, description=f"report check {index}")
        check_id = check.get("check_id")
        if not isinstance(check_id, str) or not check_id:
            raise EvidenceVerificationError("every report check needs a non-empty ID")
        if check_id in checks:
            raise EvidenceVerificationError(f"duplicate report check ID {check_id!r}")
        check_ids.append(check_id)
        checks[check_id] = check
    if tuple(check_ids) != expected_order:
        raise EvidenceVerificationError(
            "report check registry or order does not equal the frozen runner contract"
        )

    for check_id in REQUIRED_CHECK_IDS:
        check = checks[check_id]
        if check.get("required_for_implemented_scope") is not True:
            raise EvidenceVerificationError(
                f"required check {check_id!r} is not marked required"
            )
        if check.get("status") != "PASS" or check.get("implemented") is not True:
            raise EvidenceVerificationError(
                f"required check {check_id!r} did not pass as implemented"
            )
        if check.get("failed_criteria") != []:
            raise EvidenceVerificationError(
                f"required check {check_id!r} reports failed criteria"
            )
        criterion_results = _mapping(
            check.get("criterion_results"),
            description=f"criterion_results for {check_id!r}",
        )
        if not criterion_results or any(
            value is not True for value in criterion_results.values()
        ):
            raise EvidenceVerificationError(
                f"every criterion for required check {check_id!r} must be boolean true"
            )
        metrics = _mapping(
            check.get("metrics"),
            description=f"metrics for {check_id!r}",
        )
        if not metrics:
            raise EvidenceVerificationError(
                f"required check {check_id!r} has no auditable metrics"
            )
        if not isinstance(check.get("requirement"), str) or not check["requirement"]:
            raise EvidenceVerificationError(
                f"required check {check_id!r} has no requirement statement"
            )

    blocked = checks[BLOCKED_CHECK_ID]
    if (
        blocked.get("required_for_implemented_scope") is not False
        or blocked.get("status") != "BLOCKED"
        or blocked.get("implemented") is not False
    ):
        raise EvidenceVerificationError(
            "integrated falsification scope must remain explicitly blocked"
        )

    expected_summary = {
        "verification_status": "PASSED_WITH_BLOCKED_SCOPE",
        "implemented_scope_passed": True,
        "required_checks_total": len(REQUIRED_CHECK_IDS),
        "required_checks_passed": len(REQUIRED_CHECK_IDS),
        "status_counts": {
            "PASS": len(REQUIRED_CHECK_IDS),
            "FAIL": 0,
            "ERROR": 0,
            "BLOCKED": 1,
        },
        "exit_code": 0,
    }
    if report.get("summary") != expected_summary:
        raise EvidenceVerificationError(
            "report summary does not equal the recomputed frozen check result"
        )

    coverage = _mapping(report.get("coverage"), description="report coverage")
    not_implemented = _mapping(
        coverage.get("t1_not_implemented"),
        description="report blocked T1 coverage",
    )
    expected_blocked = {
        "partial_fifo_network_integration",
        "movement_signal_network_integration",
        "calibrated_integrated_falsification_campaign",
    }
    if set(not_implemented) != expected_blocked:
        raise EvidenceVerificationError("report blocked coverage registry changed")
    for name, record in not_implemented.items():
        record = _mapping(record, description=f"blocked coverage {name!r}")
        if record.get("status") != "BLOCKED" or record.get("claim_allowed") is not False:
            raise EvidenceVerificationError(
                f"blocked coverage {name!r} is not fail-closed"
            )


def _mapping(value: Any, *, description: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise EvidenceVerificationError(f"{description} must be a JSON object")
    return value


def _require_exact_keys(
    value: dict[str, Any],
    expected: frozenset[str],
    *,
    description: str,
) -> None:
    if set(value) != expected:
        missing = sorted(expected - set(value))
        extra = sorted(set(value) - expected)
        raise EvidenceVerificationError(
            f"{description} key registry mismatch; missing={missing!r}, extra={extra!r}"
        )


def _runner_source_paths(root: Path, source_revision: str) -> tuple[str, ...]:
    specification = f"{source_revision}:{RUNNER_PATH}"
    kind = _strict_utf8(
        _git(root, "cat-file", "-t", specification),
        description="runner Git object type",
    ).strip()
    if kind != "blob":
        raise EvidenceVerificationError("attested runner path is not a Git blob")
    runner_bytes = _git(root, "cat-file", "blob", specification)
    runner_text = _strict_utf8(runner_bytes, description="attested runner source")
    try:
        tree = ast.parse(runner_text, filename=RUNNER_PATH)
    except SyntaxError as exc:
        raise EvidenceVerificationError("attested runner is not valid Python") from exc

    bindings = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Name)
        and node.id == "SOURCE_PATHS"
        and isinstance(node.ctx, (ast.Store, ast.Del))
    ]
    if len(bindings) != 1:
        raise EvidenceVerificationError(
            "attested runner must not rebind or delete SOURCE_PATHS"
        )
    assignments: list[ast.AST] = []
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "SOURCE_PATHS"
            for target in statement.targets
        ):
            assignments.append(statement.value)
        elif (
            isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
            and statement.target.id == "SOURCE_PATHS"
            and statement.value is not None
        ):
            assignments.append(statement.value)
    if len(assignments) != 1:
        raise EvidenceVerificationError(
            "attested runner must define SOURCE_PATHS exactly once at module scope"
        )
    try:
        literal = ast.literal_eval(assignments[0])
    except (ValueError, TypeError, SyntaxError) as exc:
        raise EvidenceVerificationError("runner SOURCE_PATHS must be a literal sequence") from exc
    if not isinstance(literal, tuple) or not literal:
        raise EvidenceVerificationError("runner SOURCE_PATHS must be a non-empty tuple")

    paths: list[str] = []
    for item in literal:
        if not isinstance(item, str):
            raise EvidenceVerificationError("runner SOURCE_PATHS entries must be strings")
        paths.append(
            _canonical_relative(item, description="runner SOURCE_PATHS entry")
        )
    if len(paths) != len(set(paths)):
        raise EvidenceVerificationError("runner SOURCE_PATHS contains duplicates")
    if RUNNER_PATH not in paths:
        raise EvidenceVerificationError(
            "runner SOURCE_PATHS must include the runner itself"
        )
    return tuple(paths)


def _git_blob(root: Path, revision: str, relative: str) -> bytes:
    specification = f"{revision}:{relative}"
    kind = _strict_utf8(
        _git(root, "cat-file", "-t", specification),
        description=f"source object type for {relative!r}",
    ).strip()
    if kind != "blob":
        raise EvidenceVerificationError(
            f"declared source path {relative!r} is not a Git blob at the source revision"
        )
    return _git(root, "cat-file", "blob", specification)


def _load_checksum_verifier(
    root: Path,
    source_revision: str,
) -> tuple[Any, type[BaseException]]:
    relative = "scripts/verify_checksums.py"
    payload = _git_blob(root, source_revision, relative)
    source = _strict_utf8(payload, description="attested checksum verifier")
    module_name = f"_attested_verify_checksums_{source_revision}"
    module = types.ModuleType(module_name)
    module.__file__ = os.fspath(root / relative)
    module.__package__ = ""
    if module_name in sys.modules:
        raise EvidenceVerificationError(
            "attested checksum verifier module name is already loaded"
        )
    try:
        code = compile(
            source,
            module.__file__,
            "exec",
            dont_inherit=True,
            optimize=0,
        )
        sys.modules[module_name] = module
        exec(code, module.__dict__)
    except Exception as exc:
        raise EvidenceVerificationError(
            "cannot load checksum verifier from the attested source blob"
        ) from exc
    finally:
        sys.modules.pop(module_name, None)
    verifier = getattr(module, "verify_checksums", None)
    error_type = getattr(module, "ChecksumVerificationError", None)
    if not callable(verifier) or not isinstance(error_type, type):
        raise EvidenceVerificationError(
            "attested checksum verifier does not expose its frozen API"
        )
    if not issubclass(error_type, BaseException):
        raise EvidenceVerificationError(
            "attested checksum verifier error type is invalid"
        )
    return verifier, error_type


def _verify_checksums_for_evidence(
    *,
    root: Path,
    source_revision: str,
    manifest: Path,
    policy: str,
    expected_head_commit: str,
    expected_snapshot_sha256: str,
    expected_manifest_object_id: str,
) -> Any:
    verifier, checksum_error = _load_checksum_verifier(root, source_revision)
    try:
        return verifier(
            root=root,
            manifest=manifest,
            tracked_policy=policy,
            expected_head_commit=expected_head_commit,
            expected_snapshot_sha256=expected_snapshot_sha256,
            expected_manifest_object_id=expected_manifest_object_id,
        )
    except checksum_error as exc:
        raise EvidenceVerificationError(
            f"checksum verification failed: {exc}"
        ) from exc
    except Exception as exc:
        raise EvidenceVerificationError(
            "checksum verification failed unexpectedly"
        ) from exc


def _source_code_tree(
    root: Path,
    source_revision: str,
) -> dict[str, tuple[str, str]]:
    records = [
        record
        for record in _git(
            root,
            "ls-tree",
            "-r",
            "-z",
            "--full-tree",
            source_revision,
            "--",
            "scripts",
            "src",
        ).split(b"\0")
        if record
    ]
    tracked: dict[str, tuple[str, str]] = {}
    for record in records:
        metadata, separator, raw_path = record.partition(b"\t")
        fields = metadata.split(b" ")
        if not separator or len(fields) != 3:
            raise EvidenceVerificationError(
                "cannot parse source-revision code-root metadata"
            )
        try:
            mode = fields[0].decode("ascii", errors="strict")
            object_type = fields[1].decode("ascii", errors="strict")
        except UnicodeDecodeError as exc:
            raise EvidenceVerificationError(
                "source-revision code metadata is not ASCII"
            ) from exc
        object_id = _validated_object_id(
            fields[2],
            description="source-revision code object ID",
        )
        relative = _canonical_relative(
            _strict_utf8(raw_path, description="source-revision code path"),
            description="source-revision code path",
        )
        if relative in tracked:
            raise EvidenceVerificationError(
                "source-revision code tree contains a duplicate path"
            )
        if object_type != "blob" or mode not in _REGULAR_CODE_MODES:
            raise EvidenceVerificationError(
                f"source-revision code path {relative!r} is not a regular blob"
            )
        tracked[relative] = (mode, object_id)
    if RUNNER_PATH not in tracked or not any(
        relative.startswith("src/") for relative in tracked
    ):
        raise EvidenceVerificationError(
            "source revision does not contain the required code roots"
        )
    return tracked


def _code_roots_are_pristine(root: Path, source_revision: str) -> None:
    tracked = _source_code_tree(root, source_revision)
    allowed_directories = {"scripts", "src"}
    for relative in tracked:
        for parent in PurePosixPath(relative).parents:
            if parent.as_posix() != ".":
                allowed_directories.add(parent.as_posix())

    findings: set[str] = set()
    errors: set[str] = set()
    observed: set[str] = set()

    def on_walk_error(_: OSError) -> None:
        errors.add("code_root_unreadable")

    for name in ("scripts", "src"):
        code_root = root / name
        if _is_reparse_point(code_root) or not code_root.is_dir():
            errors.add(f"{name}_missing_or_reparse")
            continue
        for current, directories, files in os.walk(
            code_root,
            topdown=True,
            followlinks=False,
            onerror=on_walk_error,
        ):
            current_path = Path(current)
            retained: list[str] = []
            for directory in directories:
                candidate = current_path / directory
                relative = candidate.relative_to(root).as_posix()
                if (
                    directory.casefold() == "__pycache__"
                    or _is_reparse_point(candidate)
                    or relative not in allowed_directories
                ):
                    findings.add(relative)
                else:
                    retained.append(directory)
            directories[:] = retained
            for filename in files:
                candidate = current_path / filename
                relative = candidate.relative_to(root).as_posix()
                if (
                    _is_reparse_point(candidate)
                    or candidate.suffix.casefold() in _FORBIDDEN_IMPORT_SUFFIXES
                    or relative not in tracked
                ):
                    findings.add(relative)
                    continue
                observed.add(relative)
                try:
                    metadata = candidate.lstat()
                    payload = candidate.read_bytes()
                except OSError:
                    errors.add("code_file_unreadable")
                    findings.add(relative)
                    continue
                if not stat.S_ISREG(metadata.st_mode):
                    findings.add(relative)
                    continue
                expected = _git(root, "cat-file", "blob", tracked[relative][1])
                if payload != expected:
                    findings.add(relative)

    findings.update(set(tracked) - observed)
    if findings or errors:
        raise EvidenceVerificationError(
            "formal replay code roots differ from the attested source tree; "
            f"paths={sorted(findings)!r}, errors={sorted(errors)!r}"
        )


def _declared_sources_are_pristine(
    root: Path,
    source_revision: str,
    source_paths: tuple[str, ...],
) -> None:
    mismatches: list[str] = []
    for relative in source_paths:
        candidate, observed_relative = _bundle_path(
            root,
            Path(relative),
            description=f"declared source {relative!r}",
        )
        if observed_relative != relative:
            mismatches.append(relative)
            continue
        _require_regular_file(
            candidate,
            description=f"declared source {relative!r}",
        )
        try:
            payload = candidate.read_bytes()
        except OSError as exc:
            raise EvidenceVerificationError(
                f"cannot read declared source {relative!r}"
            ) from exc
        if payload != _git_blob(root, source_revision, relative):
            mismatches.append(relative)
    if mismatches:
        raise EvidenceVerificationError(
            "formal replay declared sources differ from the attested source tree: "
            f"{sorted(mismatches)!r}"
        )


def _canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _replay_report(
    root: Path,
    report: dict[str, Any],
    *,
    source_revision: str,
) -> None:
    source_paths = _runner_source_paths(root, source_revision)
    _code_roots_are_pristine(root, source_revision)
    _declared_sources_are_pristine(root, source_revision, source_paths)

    environment = _git_environment()
    environment = {
        name: value
        for name, value in environment.items()
        if not name.startswith("PYTHON")
    }
    try:
        with tempfile.TemporaryDirectory(
            prefix=".t0_t1_replay_",
            dir=root,
        ) as temporary_name:
            replay_root = Path(temporary_name)
            try:
                replay_root.chmod(0o700)
            except OSError:
                pass
            for relative in source_paths:
                destination = replay_root.joinpath(*relative.split("/"))
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(
                    _git_blob(root, source_revision, relative)
                )
            completed = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    "-X",
                    "utf8",
                    os.fspath(replay_root / RUNNER_PATH),
                    "--output",
                    "-",
                ],
                cwd=replay_root,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
                timeout=300.0,
                env=environment,
            )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        raise EvidenceVerificationError(
            "cannot materialize or replay the attested runner"
        ) from exc
    if completed.returncode != 0:
        raise EvidenceVerificationError("attested runner replay did not pass")
    if completed.stderr:
        raise EvidenceVerificationError(
            "attested runner replay emitted unexpected stderr"
        )
    replay = _parse_report(completed.stdout)
    _verify_report_structure(replay)
    for key in (
        "schema_version",
        "report_id",
        "report_type",
        "runner_version",
        "evidence_use",
        "gate_mapping",
        "coverage",
        "checks",
        "summary",
    ):
        if _canonical_json_bytes(replay.get(key)) != _canonical_json_bytes(
            report.get(key)
        ):
            raise EvidenceVerificationError(
                f"attested runner replay differs in report field {key!r}"
            )
    recorded_provenance = _mapping(
        report.get("provenance"),
        description="recorded report provenance",
    )
    replay_provenance = _mapping(
        replay.get("provenance"),
        description="replayed report provenance",
    )
    recorded_stable_provenance = {
        key: recorded_provenance.get(key) for key in _STABLE_PROVENANCE_KEYS
    }
    replayed_stable_provenance = {
        key: replay_provenance.get(key) for key in _STABLE_PROVENANCE_KEYS
    }
    if _canonical_json_bytes(recorded_stable_provenance) != _canonical_json_bytes(
        replayed_stable_provenance
    ):
        raise EvidenceVerificationError(
            "attested runner replay differs in stable provenance"
        )
    _code_roots_are_pristine(root, source_revision)
    _declared_sources_are_pristine(root, source_revision, source_paths)


def _verify_report(
    report: dict[str, Any],
    *,
    root: Path,
    source_revision: str,
) -> int:
    _verify_report_structure(report)
    provenance = _mapping(report.get("provenance"), description="report provenance")
    _require_exact_keys(
        provenance,
        _EXPECTED_PROVENANCE_KEYS,
        description="report provenance",
    )
    if provenance.get("repository_root") != ".":
        raise EvidenceVerificationError("report repository_root must be portable '.'")
    for key in ("python_version", "platform", "numpy_version", "scipy_version"):
        value = provenance.get(key)
        if not isinstance(value, str) or not value:
            raise EvidenceVerificationError(
                f"report provenance {key!r} must be a non-empty string"
            )
    if provenance.get("floating_dtype") != "float64":
        raise EvidenceVerificationError(
            "report floating_dtype must equal the frozen float64 contract"
        )
    determinism = _mapping(
        provenance.get("determinism"),
        description="report determinism provenance",
    )
    _require_exact_keys(
        determinism,
        _EXPECTED_DETERMINISM_KEYS,
        description="report determinism provenance",
    )
    if (
        determinism.get("scope")
        != "NUMERICALLY_DETERMINISTIC_UNDER_RECORDED_ENVIRONMENT"
        or determinism.get("artifact_bytes_deterministic") is not False
    ):
        raise EvidenceVerificationError(
            "report determinism boundary does not equal the frozen contract"
        )
    random_seeds = _mapping(
        determinism.get("random_seeds"),
        description="report determinism random seeds",
    )
    _require_exact_keys(
        random_seeds,
        _EXPECTED_RANDOM_SEED_KEYS,
        description="report determinism random-seed registry",
    )
    if any(
        isinstance(value, bool) or not isinstance(value, int)
        for value in random_seeds.values()
    ):
        raise EvidenceVerificationError(
            "every report determinism random seed must be an integer"
        )
    preconditions = _mapping(
        provenance.get("evidence_preconditions"),
        description="evidence preconditions",
    )
    _require_exact_keys(
        preconditions,
        frozenset({"required", "passed", "criteria"}),
        description="evidence preconditions",
    )
    if preconditions.get("required") is not True:
        raise EvidenceVerificationError("formal evidence preconditions were not required")
    if preconditions.get("passed") is not True:
        raise EvidenceVerificationError("formal evidence preconditions did not pass")
    criteria = _mapping(
        preconditions.get("criteria"),
        description="evidence precondition criteria",
    )
    _require_exact_keys(
        criteria,
        _EXPECTED_EXECUTION_CRITERIA,
        description="evidence precondition criterion registry",
    )
    if not criteria or any(value is not True for value in criteria.values()):
        raise EvidenceVerificationError(
            "every formal evidence precondition criterion must be boolean true"
        )


    execution_snapshot = _mapping(
        provenance.get("execution_snapshot"),
        description="execution snapshot",
    )
    _require_exact_keys(
        execution_snapshot,
        frozenset({"required", "passed", "criteria", "pre", "post"}),
        description="execution snapshot",
    )
    if execution_snapshot.get("required") is not True:
        raise EvidenceVerificationError(
            "formal execution snapshot preconditions were not required"
        )
    if execution_snapshot.get("passed") is not True:
        raise EvidenceVerificationError(
            "formal execution snapshot preconditions did not pass"
        )
    execution_criteria = _mapping(
        execution_snapshot.get("criteria"),
        description="execution snapshot criteria",
    )
    _require_exact_keys(
        execution_criteria,
        _EXPECTED_EXECUTION_CRITERIA,
        description="execution snapshot criterion registry",
    )
    if not execution_criteria or any(
        value is not True for value in execution_criteria.values()
    ):
        raise EvidenceVerificationError(
            "every execution snapshot criterion must be boolean true"
        )
    if preconditions != {
        key: execution_snapshot.get(key) for key in ("required", "passed", "criteria")
    }:
        raise EvidenceVerificationError(
            "top-level evidence preconditions do not equal the execution snapshot"
        )
    git_provenance = _mapping(provenance.get("git"), description="Git provenance")
    _require_exact_keys(
        git_provenance,
        _EXPECTED_GIT_PROVENANCE_KEYS,
        description="Git provenance",
    )
    if git_provenance.get("provenance_is_a_numerical_check_criterion") is not False:
        raise EvidenceVerificationError(
            "Git provenance must not be represented as a numerical check criterion"
        )
    if git_provenance.get("working_tree_dirty") is not False:
        raise EvidenceVerificationError(
            "report Git provenance must record a clean working tree"
        )
    if git_provenance.get("revision") != source_revision:
        raise EvidenceVerificationError(
            "report Git revision does not equal the attested source revision"
        )
    if git_provenance.get("isolated_linked_worktree") is not True:
        raise EvidenceVerificationError(
            "report Git provenance must record an isolated linked worktree"
        )

    if git_provenance.get("detached_head") is not True:
        raise EvidenceVerificationError(
            "report Git provenance must record a detached HEAD"
        )
    declared = _mapping(
        provenance.get("source_sha256"),
        description="report source_sha256",
    )
    pre_snapshot = _mapping(
        execution_snapshot.get("pre"),
        description="execution snapshot pre state",
    )
    post_snapshot = _mapping(
        execution_snapshot.get("post"),
        description="execution snapshot post state",
    )
    for label, snapshot in (("pre", pre_snapshot), ("post", post_snapshot)):
        _require_exact_keys(
            snapshot,
            frozenset({"git", "source_sha256"}),
            description=f"execution snapshot {label} state",
        )
    pre_git = _mapping(
        pre_snapshot.get("git"),
        description="execution snapshot pre Git provenance",
    )
    post_git = _mapping(
        post_snapshot.get("git"),
        description="execution snapshot post Git provenance",
    )
    pre_hashes = _mapping(
        pre_snapshot.get("source_sha256"),
        description="execution snapshot pre source_sha256",
    )
    post_hashes = _mapping(
        post_snapshot.get("source_sha256"),
        description="execution snapshot post source_sha256",
    )
    if git_provenance != pre_git:
        raise EvidenceVerificationError(
            "top-level Git provenance does not equal the pre-execution snapshot"
        )
    if declared != pre_hashes or pre_hashes != post_hashes:
        raise EvidenceVerificationError(
            "source hashes are not identical across top-level, pre, and post snapshots"
        )
    expected_code_file_count = len(_source_code_tree(root, source_revision))
    for label, snapshot_git in (("pre", pre_git), ("post", post_git)):
        _require_exact_keys(
            snapshot_git,
            _EXPECTED_GIT_PROVENANCE_KEYS,
            description=f"execution snapshot {label} Git provenance",
        )
        if (
            snapshot_git.get("provenance_is_a_numerical_check_criterion")
            is not False
        ):
            raise EvidenceVerificationError(
                f"execution snapshot {label} Git provenance must not be a "
                "numerical check criterion"
            )
        if snapshot_git.get("revision") != source_revision:
            raise EvidenceVerificationError(
                f"execution snapshot {label} Git revision does not equal "
                "the attested source revision"
            )
        if snapshot_git.get("working_tree_dirty") is not False:
            raise EvidenceVerificationError(
                f"execution snapshot {label} must record a clean working tree"
            )
        if snapshot_git.get("detached_head") is not True:
            raise EvidenceVerificationError(
                f"execution snapshot {label} must record a detached HEAD"
            )
        overrides = snapshot_git.get("unsupported_git_environment_overrides")
        if not isinstance(overrides, list) or overrides:
            raise EvidenceVerificationError(
                f"execution snapshot {label} must record no unsupported "
                "Git environment overrides"
            )
        execution_guard = _mapping(
            snapshot_git.get("python_execution_guard"),
            description=f"execution snapshot {label} Python guard",
        )
        import_scan = _mapping(
            execution_guard.get("import_artifact_scan"),
            description=f"execution snapshot {label} import scan",
        )
        _require_exact_keys(
            execution_guard,
            _EXPECTED_EXECUTION_GUARD_KEYS,
            description=f"execution snapshot {label} Python guard",
        )
        _require_exact_keys(
            import_scan,
            _EXPECTED_IMPORT_SCAN_KEYS,
            description=f"execution snapshot {label} import scan",
        )
        head_tree_count = import_scan.get("head_tree_file_count")
        filesystem_count = import_scan.get("filesystem_file_count")
        if (
            import_scan.get("roots") != ["scripts", "src"]
            or import_scan.get("head_revision") != source_revision
            or isinstance(head_tree_count, bool)
            or not isinstance(head_tree_count, int)
            or head_tree_count != expected_code_file_count
            or isinstance(filesystem_count, bool)
            or not isinstance(filesystem_count, int)
            or filesystem_count != expected_code_file_count
            or import_scan.get("worktree_bytes_match_head") is not True
        ):
            raise EvidenceVerificationError(
                f"execution snapshot {label} import scan does not equal "
                "the attested source tree contract"
            )
        if (
            execution_guard.get("passed") is not True
            or execution_guard.get("isolated") is not True
            or execution_guard.get("dont_write_bytecode") is not True
            or execution_guard.get("safe_path") is not True
            or import_scan.get("passed") is not True
            or import_scan.get("forbidden_or_untracked_paths") != []
            or import_scan.get("errors") != []
        ):
            raise EvidenceVerificationError(
                f"execution snapshot {label} Python/import guard did not pass"
            )
        if snapshot_git.get("isolated_linked_worktree") is not True:
            raise EvidenceVerificationError(
                f"execution snapshot {label} must record an isolated linked worktree"
            )
    source_paths = _runner_source_paths(root, source_revision)
    if set(declared) != set(source_paths) or len(declared) != len(source_paths):
        missing = sorted(set(source_paths) - set(declared))
        extra = sorted(set(declared) - set(source_paths))
        raise EvidenceVerificationError(
            "report source_sha256 key set does not equal runner SOURCE_PATHS; "
            f"missing={missing!r}, extra={extra!r}"
        )
    for relative in source_paths:
        digest = declared[relative]
        expected = hashlib.sha256(_git_blob(root, source_revision, relative)).hexdigest()
        if digest != expected:
            raise EvidenceVerificationError(
                f"report source digest does not match the source-revision blob for {relative!r}"
            )
    return len(source_paths)


def verify_evidence_bundle(
    *,
    root: Path = ROOT,
    phase: Phase,
    report: Path = DEFAULT_REPORT,
    manifest: Path = DEFAULT_MANIFEST,
) -> EvidenceVerificationResult:
    """Verify one evidence-bundle phase without modifying repository state."""

    _verifier_execution_guard()
    lexical_root = Path(os.path.abspath(os.fspath(root)))
    if _is_reparse_point(lexical_root) or not lexical_root.is_dir():
        raise EvidenceVerificationError("repository root must be an existing real directory")
    try:
        resolved_root = lexical_root.resolve(strict=True)
    except OSError as exc:
        raise EvidenceVerificationError("repository root cannot be resolved") from exc
    _require_git_root(resolved_root)

    report_path, report_relative = _bundle_path(
        resolved_root, report, description="evidence report"
    )
    manifest_path, manifest_relative = _bundle_path(
        resolved_root, manifest, description="checksum manifest"
    )
    if report_relative == manifest_relative:
        raise EvidenceVerificationError("report and manifest must be different files")
    if report_relative != DEFAULT_REPORT.as_posix():
        raise EvidenceVerificationError("formal evidence report path is not canonical")
    if manifest_relative != DEFAULT_MANIFEST.as_posix():
        raise EvidenceVerificationError("formal checksum manifest path is not canonical")
    evidence_paths = (report_relative, manifest_relative)

    initial = _phase_snapshot(
        resolved_root,
        phase,
        evidence_paths=evidence_paths,
    )
    _code_roots_are_pristine(resolved_root, initial.source_revision)
    _require_regular_file(report_path, description="evidence report")
    _require_regular_file(manifest_path, description="checksum manifest")
    artifacts = {item.relative_path: item for item in initial.artifacts}
    report_payload = artifacts[report_relative].payload
    manifest_artifact = artifacts[manifest_relative]
    manifest_payload = manifest_artifact.payload
    try:
        if report_path.read_bytes() != report_payload:
            raise EvidenceVerificationError(
                "worktree report bytes do not match the immutable Git snapshot"
            )
        if manifest_path.read_bytes() != manifest_payload:
            raise EvidenceVerificationError(
                "worktree manifest bytes do not match the immutable Git snapshot"
            )
    except OSError as exc:
        raise EvidenceVerificationError("cannot read evidence bundle") from exc

    policy = "index" if phase == "index" else "head"
    checksum_result = _verify_checksums_for_evidence(
        root=resolved_root,
        source_revision=initial.source_revision,
        manifest=manifest_path,
        policy=policy,
        expected_head_commit=initial.evidence_revision,
        expected_snapshot_sha256=initial.tracked_snapshot_sha256,
        expected_manifest_object_id=manifest_artifact.object_id,
    )

    parsed_report = _parse_report(report_payload)
    source_count = _verify_report(
        parsed_report,
        root=resolved_root,
        source_revision=initial.source_revision,
    )
    _replay_report(
        resolved_root,
        parsed_report,
        source_revision=initial.source_revision,
    )

    final = _phase_snapshot(
        resolved_root,
        phase,
        evidence_paths=evidence_paths,
    )
    if final != initial:
        raise EvidenceVerificationError("Git evidence state changed during verification")
    try:
        if report_path.read_bytes() != report_payload:
            raise EvidenceVerificationError("evidence report changed during verification")
        if manifest_path.read_bytes() != manifest_payload:
            raise EvidenceVerificationError(
                "checksum manifest changed during verification"
            )
    except OSError as exc:
        raise EvidenceVerificationError("cannot re-read evidence bundle") from exc

    return EvidenceVerificationResult(
        phase=phase,
        evidence_revision=initial.evidence_revision,
        source_revision=initial.source_revision,
        report=report_relative,
        manifest=manifest_relative,
        checksum_files_verified=checksum_result.files_verified,
        source_files_verified=source_count,
    )


class _MachineArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise EvidenceVerificationError(f"argument error: {message}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = _MachineArgumentParser(
        description="Verify the index or committed T0/T1 evidence bundle.",
        allow_abbrev=False,
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--phase", choices=("index", "committed"), required=True)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    phase: str | None = None
    try:
        args = parser.parse_args(argv)
        phase = args.phase
        result = verify_evidence_bundle(
            root=args.root,
            phase=args.phase,
            report=args.report,
            manifest=args.manifest,
        )
        payload: dict[str, Any] = {"ok": True, **asdict(result)}
        return_code = 0
    except EvidenceVerificationError as exc:
        payload = {
            "ok": False,
            "phase": phase,
            "error": {
                "code": "evidence_verification_failed",
                "message": str(exc),
            },
        }
        return_code = 1
    except Exception:
        payload = {
            "ok": False,
            "phase": phase,
            "error": {
                "code": "unexpected_verification_failure",
                "message": "unexpected evidence verification failure",
            },
        }
        return_code = 1
    print(json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False))
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
