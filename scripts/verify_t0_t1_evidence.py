#!/usr/bin/env python3
"""Fail-closed verification for the two-phase T0/T1 evidence bundle.

The v8 evidence report is intentionally committed after the source revision
that it attests, while the historical manifest is updated in that same
evidence commit. This verifier enforces that two-commit protocol in both
supported phases:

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
import importlib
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
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Literal, Mapping, Sequence


SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
DEFAULT_REPORT = Path("reports/verification/t0_t1_software_verification_v8.json")
DEFAULT_MANIFEST = Path("checksums.sha256")
HISTORICAL_V7_REPORT = Path(
    "reports/verification/t0_t1_software_verification.json"
)
HISTORICAL_V7_REPORT_SHA256 = (
    "9e9b9c97bd37df04765a38a30316d3393ef99eb1f8a15ba6aee613e1a8701e80"
)
HISTORICAL_V7_MANIFEST_SHA256 = (
    "61a8742262b34859f53c610e909957c7ed4a0e5ed1b72bb637760bdfdfa07d4b"
)
HISTORICAL_V7_EVIDENCE_COMMIT = (
    "8ef56c4ac5f62b18f64f998d23d601fe028fa01c"
)
HISTORICAL_V7_REPORT_TREE_ENTRY = (
    "100644",
    "b4646b0201e94b0a2de17c8f504d50501e986e8d",
)
HISTORICAL_V7_MANIFEST_TREE_ENTRY = (
    "100644",
    "bb32c34f375a4b6d9df1cf895cd57ba7fe4ce17c",
)
_TIMESTAMP_GRANULARITY_TOLERANCE = timedelta(seconds=2)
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
EXPECTED_SCHEMA_VERSION = "1.8.0"
EXPECTED_REPORT_ID = "T0-T1-SOFTWARE-VERIFICATION-v8"
EXPECTED_RUNNER_VERSION = "1.8.0"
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
    "T1_URBAN_JUNCTION_INTEGRATED_SOFTWARE_FALSIFICATION_V8",
)
INTEGRATED_V8_CHECK_ID = (
    "T1_URBAN_JUNCTION_INTEGRATED_SOFTWARE_FALSIFICATION_V8"
)
BLOCKED_CHECK_ID = "T1_URBAN_JUNCTION_INTEGRATED_FALSIFICATION"
INTEGRATED_V8_SPECIFICATION_SHA256 = (
    "499de9e682fc337f7a4baa0a9677d3627605e460ba214e1c2b185f809513f126"
)
INTEGRATED_V8_ANALYSIS_CONTRACT_SHA256 = (
    "8a886752d8373579d6bb0f8a0b1311ba40983cb4504e7ab3dd253781f06d5269"
)
INTEGRATED_V8_ARM_DEFINITION_MANIFEST_SHA256 = (
    "b91d13520a3be025d9fe87531f83130d7d9d3bd03988195d38e31af12fb3e9a1"
)
INTEGRATED_V8_CYCLE_DEFINITION = (
    "horizon_union_of_positive_beta_movements_with_effective_factor_"
    "positive_in_at_least_one_step"
)
INTEGRATED_V8_CASE_IDS = (
    "CF1_EXCLUSIVE_TURN_FALSE_FULL_FIFO_CASCADE",
    "CF2_UNSAFE_CONFLICT_EDGE_OMISSION_FALSE_IMPROVEMENT",
    "CF3_CYCLE_FEEDBACK_REVERSES_DAG_POLICY_CONCLUSION",
)
INTEGRATED_V8_EXPECTED_ARM_CASE_COUNTS = {
    INTEGRATED_V8_CASE_IDS[0]: 2,
    INTEGRATED_V8_CASE_IDS[1]: 2,
    INTEGRATED_V8_CASE_IDS[2]: 24,
}
INTEGRATED_V8_ARM_COUNT = 28
INTEGRATED_V8_BOUNDARY_RECORD_COUNT = 2_814
_EXPECTED_CALIBRATED_EMPIRICAL_BLOCKED_CHECK = {
    "check_id": BLOCKED_CHECK_ID,
    "required_for_implemented_scope": False,
    "status": "BLOCKED",
    "requirement": (
        "calibrated physical and empirical urban-road-network campaign"
    ),
    "contract_source": "configs/physics/t1_urban_junction_contract.yaml",
    "implemented": False,
    "reason": (
        "The integrated road-network software-model falsification v8 is "
        "the separate required PASS check and is not blocked by this "
        "record. This record covers only the absent real road topology, "
        "demand, signal timing, incident/event, and physical-time "
        "calibration campaign, together with external validation."
    ),
    "gate_effect": (
        "Do not claim empirical or causal evidence, G3 or GP2 passage, "
        "field-control validity, or Nature-level publication readiness."
    ),
    "unblock_requires": [
        (
            "real road-network topology, demand, signal-timing, "
            "incident/event, and physical-time calibration data"
        ),
        (
            "at least 100 independent frozen physical 60--90-minute "
            "scenarios with the registered endpoints and event contracts"
        ),
        (
            "independent external validation and genuine PHY/MATH/STAT/PI "
            "content-hash signoff after G2"
        ),
    ],
}
_EXPECTED_T0_COVERAGE = (
    "closed_boundary_mass_conservation",
    "open_boundary_mass_ledger",
    "riemann_shock_direction",
    "riemann_grid_convergence",
    "localized_incident_interface",
)
_EXPECTED_T1_IMPLEMENTED_COVERAGE = (
    "full_fifo_diverge",
    "priority_merge",
    "small_dag_whole_network_mass_conservation",
    "finite_storage_spillback",
    "deterministic_time_varying_movement_capacity_factor",
    "single_commodity_fixed_turning_positive_priority_general_mxn_full_fifo",
    "weighted_leximin_algorithmic_executable_oracle",
    "mutual_restriction_partial_fifo_standalone_node",
    "exact_rational_partial_fifo_executable_reference",
    "conflict_safe_green_yellow_all_red_state_machine",
    "synchronous_directed_cycle_mass_conservation",
    "integrated_road_network_software_model_falsification_v8",
)
_INTEGRATED_V8_CHECK_KEYS = frozenset(
    {
        "check_id",
        "required_for_implemented_scope",
        "implemented",
        "status",
        "failed_criteria",
        "requirement",
        "criterion_results",
        "metrics",
        "evidence_identity",
        "integrated_report",
    }
)
_INTEGRATED_V8_CRITERION_KEYS = frozenset(
    {
        "frozen_specification_sha256_matches",
        "frozen_analysis_contract_sha256_matches",
        "frozen_arm_definition_manifest_sha256_matches",
        "canonical_nested_report_content_sha256_matches",
        "all_28_scheduled_arms_are_retained",
        "no_arm_has_error_status",
        "execution_is_complete_and_passes",
        "cf1_cf2_cf3_all_pass",
        "every_arm_passes_boundary_mass_and_hard_constraints",
        "road_network_and_model_time_scope_is_preserved",
        "physical_calibration_remains_blocked",
        "empirical_causal_field_and_nature_claims_remain_false",
        "nested_report_does_not_self_claim_formal_replay",
    }
)
_INTEGRATED_V8_METRIC_KEYS = frozenset(
    {
        "specification_sha256",
        "analysis_contract_sha256",
        "arm_definition_manifest_sha256",
        "scheduled_arm_count",
        "retained_arm_count",
        "passing_arm_count",
        "error_arm_count",
        "case_statuses",
        "full_boundary_record_count",
        "arms_passing_boundary_quality",
        "maximum_hard_constraint_count",
    }
)
_INTEGRATED_V8_REPORT_KEYS = frozenset(
    {
        "report_schema_version",
        "document_id",
        "status",
        "execution_phase",
        "formal_replay_claimed",
        "specification_path",
        "specification_sha256",
        "analysis_contract_sha256",
        "arm_definition_manifest_sha256",
        "report_content_sha256",
        "network_domain",
        "terminology",
        "scientific_scope",
        "time_basis",
        "seconds_per_model_time_unit",
        "duration_minutes",
        "physical_calibration_status",
        "external_preregistration",
        "gate_status",
        "execution_integrity_status",
        "scientific_falsification_status",
        "empirical_cascade_claim_supported",
        "causal_intervention_claim_supported",
        "field_control_claim_supported",
        "nature_or_subjournal_readiness_claim_supported",
        "scheduled_arm_count",
        "retained_arm_count",
        "error_arm_count",
        "failed_arm_count",
        "null_nonreversal_and_threshold_failures_retained",
        "case_assessments",
        "arms",
    }
)
_INTEGRATED_V8_PASS_ARM_KEYS = frozenset(
    {
        "case_id",
        "arm_id",
        "execution_status",
        "definition_sha256",
        "analysis_contract_sha256",
        "specification_sha256",
        "coordinates",
        "scientific_scope",
        "network_domain",
        "time_basis",
        "start_time_model_time_units",
        "duration_model_time_units",
        "seconds_per_model_time_unit",
        "duration_minutes",
        "endpoint",
        "unified_topology_signal_incident_partial_fifo_same_run",
        "positive_movement_cycle_definition",
        "horizon_union_positive_movement_graph_has_cycle",
        "positive_capacity_cycle_event_steps",
        "canonical_conflict_audit",
        "hard_constraint_counts",
        "mass_closure",
        "full_boundary_records",
        "link_density_history",
        "link_interface_flow_history",
        "node_movement_flow_history",
        "signal_transition_and_factor_history",
    }
)
_INTEGRATED_V8_HARD_CONSTRAINT_KEYS = frozenset(
    {
        "negative_flow_count",
        "nonfinite_state_or_flow_count",
        "density_below_zero_count",
        "density_above_jam_count",
        "factor_out_of_range_count",
        "demand_excess_count",
        "supply_excess_count",
    }
)
_INTEGRATED_V8_MASS_KEYS = frozenset(
    {
        "equation",
        "initial_mass",
        "final_mass",
        "cumulative_external_inflow_mass",
        "cumulative_external_outflow_mass",
        "cumulative_balance_residual",
        "relative_balance_error",
        "maximum_absolute_step_residual",
        "maximum_absolute_cumulative_residual",
        "configured_absolute_relative_tolerance",
        "stepwise_pass",
        "cumulative_pass",
        "status",
        "steps",
    }
)
_INTEGRATED_V8_BOUNDARY_COMMON_KEYS = frozenset(
    {
        "boundary_kind",
        "link_id",
        "step_index",
        "time_start_model_time_units",
        "time_end_model_time_units",
    }
)
_INTEGRATED_V8_SOURCE_BOUNDARY_KEYS = (
    _INTEGRATED_V8_BOUNDARY_COMMON_KEYS
    | frozenset(
        {
            "configured_source_demand_rate",
            "source_link_receiving_rate",
            "realized_admitted_rate",
            "realized_admitted_mass",
            "cumulative_admitted_mass",
        }
    )
)
_INTEGRATED_V8_SINK_BOUNDARY_KEYS = (
    _INTEGRATED_V8_BOUNDARY_COMMON_KEYS
    | frozenset(
        {
            "configured_sink_supply_rate",
            "sink_link_sending_rate",
            "realized_discharged_rate",
            "realized_discharged_mass",
            "cumulative_discharged_mass",
        }
    )
)
_HEX_SHA256 = re.compile(r"[0-9a-f]{64}", re.ASCII)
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


def _raw_commit_parent_and_committer_epoch(
    root: Path,
    commit: str,
    *,
    description: str,
) -> tuple[str, int]:
    payload = _git(root, "cat-file", "commit", commit)
    header, separator, _ = payload.partition(b"\n\n")
    if not separator:
        raise EvidenceVerificationError(
            f"{description} object has no header terminator"
        )
    tree_headers = [
        line[5:] for line in header.splitlines() if line.startswith(b"tree ")
    ]
    parent_headers = [
        line[7:] for line in header.splitlines() if line.startswith(b"parent ")
    ]
    committer_headers = [
        line[10:]
        for line in header.splitlines()
        if line.startswith(b"committer ")
    ]
    if len(tree_headers) != 1:
        raise EvidenceVerificationError(
            f"{description} must have exactly one tree"
        )
    _validated_object_id(
        tree_headers[0],
        description=f"{description} tree ID",
    )
    if len(parent_headers) != 1:
        raise EvidenceVerificationError(
            f"{description} must have exactly one raw parent"
        )
    parent = _validated_object_id(
        parent_headers[0],
        description=f"{description} parent ID",
    )
    parent_type = _strict_utf8(
        _git(root, "cat-file", "-t", parent),
        description=f"{description} parent object type",
    ).strip()
    if parent_type != "commit":
        raise EvidenceVerificationError(
            f"{description} parent is not a commit"
        )
    if len(committer_headers) != 1:
        raise EvidenceVerificationError(
            f"{description} must have exactly one raw committer header"
        )
    committer_fields = committer_headers[0].rsplit(b" ", 2)
    if len(committer_fields) != 3 or not committer_fields[0]:
        raise EvidenceVerificationError(
            f"{description} has an invalid raw committer header"
        )
    try:
        epoch_text = committer_fields[1].decode("ascii", errors="strict")
        offset_text = committer_fields[2].decode("ascii", errors="strict")
    except UnicodeDecodeError as exc:
        raise EvidenceVerificationError(
            f"{description} raw committer time is not ASCII"
        ) from exc
    if (
        re.fullmatch(r"[0-9]+", epoch_text, re.ASCII) is None
        or re.fullmatch(r"[+-][0-9]{4}", offset_text, re.ASCII) is None
    ):
        raise EvidenceVerificationError(
            f"{description} has an invalid raw committer time"
        )
    return parent, int(epoch_text)


def _raw_commit_parent(
    root: Path,
    commit: str,
    *,
    description: str,
) -> str:
    return _raw_commit_parent_and_committer_epoch(
        root,
        commit,
        description=description,
    )[0]


def _raw_commit_committer_epoch(
    root: Path,
    commit: str,
    *,
    description: str,
) -> int:
    return _raw_commit_parent_and_committer_epoch(
        root,
        commit,
        description=description,
    )[1]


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
        source = _raw_commit_parent(
            root,
            head,
            description="evidence commit",
        )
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

    report_relative, manifest_relative = evidence_paths
    source_parent = _raw_commit_parent(
        root,
        source,
        description="v8 source commit",
    )
    if source_parent != HISTORICAL_V7_EVIDENCE_COMMIT:
        raise EvidenceVerificationError(
            "v8 source commit must directly descend from the accepted v7 "
            "evidence commit"
        )

    historical_relative = HISTORICAL_V7_REPORT.as_posix()
    accepted_historical = _tree_entry(
        root,
        HISTORICAL_V7_EVIDENCE_COMMIT,
        historical_relative,
    )
    accepted_manifest = _tree_entry(
        root,
        HISTORICAL_V7_EVIDENCE_COMMIT,
        manifest_relative,
    )
    if (
        accepted_historical != HISTORICAL_V7_REPORT_TREE_ENTRY
        or accepted_manifest != HISTORICAL_V7_MANIFEST_TREE_ENTRY
    ):
        raise EvidenceVerificationError(
            "accepted v7 evidence commit tree entries do not match the "
            "frozen protocol"
        )
    historical_source = _tree_entry(root, source, historical_relative)
    manifest_source = _tree_entry(root, source, manifest_relative)
    if (
        historical_source != accepted_historical
        or manifest_source != accepted_manifest
    ):
        raise EvidenceVerificationError(
            "v8 source commit must preserve the accepted v7 report and "
            "checksum-manifest tree entries exactly"
        )
    historical_payload = _git(
        root,
        "cat-file",
        "blob",
        accepted_historical[1],
    )
    manifest_source_payload = _git(
        root,
        "cat-file",
        "blob",
        accepted_manifest[1],
    )
    if hashlib.sha256(historical_payload).hexdigest() != (
        HISTORICAL_V7_REPORT_SHA256
    ):
        raise EvidenceVerificationError(
            "historical v7 report digest does not match the accepted artifact"
        )
    if hashlib.sha256(manifest_source_payload).hexdigest() != (
        HISTORICAL_V7_MANIFEST_SHA256
    ):
        raise EvidenceVerificationError(
            "historical checksum-manifest digest does not match the accepted "
            "v7 artifact"
        )
    historical_target = (
        _index_entry(root, historical_relative)
        if phase == "index"
        else _tree_entry(root, head, historical_relative)
    )
    if historical_target != historical_source:
        raise EvidenceVerificationError(
            "historical v7 report must be preserved unchanged as mode 100644"
        )

    artifacts: list[_EvidenceArtifact] = []
    for relative in sorted(evidence_paths):
        source_entry = _tree_entry(root, source, relative)
        if relative == report_relative:
            if source_entry is not None:
                raise EvidenceVerificationError(
                    f"evidence report {relative!r} already exists in the "
                    "source revision"
                )
        elif relative == manifest_relative:
            if source_entry is None or source_entry[0] != "100644":
                raise EvidenceVerificationError(
                    "historical checksum manifest must exist as mode 100644 "
                    "in the source revision"
                )
        else:  # pragma: no cover - evidence_paths is fixed above
            raise EvidenceVerificationError("unexpected evidence path")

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
                f"evidence path {relative!r} must use mode 100644"
            )
        if (
            relative == manifest_relative
            and source_entry is not None
            and object_id == source_entry[1]
        ):
            raise EvidenceVerificationError(
                "checksum manifest must change in the evidence commit"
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


def _strict_nonnegative_integer(value: Any, *, description: str) -> int:
    if type(value) is not int or value < 0:
        raise EvidenceVerificationError(
            f"{description} must be a non-negative integer"
        )
    return value


def _require_sha256(value: Any, *, description: str) -> str:
    if not isinstance(value, str) or _HEX_SHA256.fullmatch(value) is None:
        raise EvidenceVerificationError(
            f"{description} must be a lowercase SHA-256 digest"
        )
    return value


def _require_finite_number(value: Any, *, description: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise EvidenceVerificationError(
            f"{description} must be a finite JSON number"
        )
    return float(value)


def _verify_integrated_v8_boundary_record(
    value: Any,
    *,
    step_count: int,
    arm_id: str,
) -> tuple[int, str, str]:
    record = _mapping(
        value,
        description=f"integrated v8 arm {arm_id!r} boundary record",
    )
    kind = record.get("boundary_kind")
    expected_keys = (
        _INTEGRATED_V8_SOURCE_BOUNDARY_KEYS
        if kind == "external_source"
        else _INTEGRATED_V8_SINK_BOUNDARY_KEYS
        if kind == "external_sink"
        else None
    )
    if expected_keys is None:
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} has an unknown boundary kind"
        )
    _require_exact_keys(
        record,
        expected_keys,
        description=f"integrated v8 arm {arm_id!r} boundary record",
    )
    link_id = record.get("link_id")
    if not isinstance(link_id, str) or not link_id:
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} boundary link ID is invalid"
        )
    step_index = _strict_nonnegative_integer(
        record.get("step_index"),
        description=f"integrated v8 arm {arm_id!r} boundary step",
    )
    if step_index >= step_count:
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} boundary step exceeds its horizon"
        )
    numeric_keys = expected_keys - {
        "boundary_kind",
        "link_id",
        "step_index",
    }
    for key in numeric_keys:
        _require_finite_number(
            record.get(key),
            description=(
                f"integrated v8 arm {arm_id!r} boundary field {key!r}"
            ),
        )
    if (
        record["time_end_model_time_units"]
        <= record["time_start_model_time_units"]
    ):
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} boundary time interval is invalid"
        )
    return step_index, kind, link_id


def _verify_integrated_v8_arm(value: Any) -> tuple[str, str, int, int]:
    arm = _mapping(value, description="integrated v8 arm")
    _require_exact_keys(
        arm,
        _INTEGRATED_V8_PASS_ARM_KEYS,
        description="integrated v8 PASS arm",
    )
    case_id = arm.get("case_id")
    if case_id not in INTEGRATED_V8_CASE_IDS:
        raise EvidenceVerificationError(
            "integrated v8 arm has an unknown counterexample case ID"
        )
    arm_id = arm.get("arm_id")
    if not isinstance(arm_id, str) or not arm_id:
        raise EvidenceVerificationError("integrated v8 arm ID is invalid")
    if arm.get("execution_status") != "PASS":
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} did not pass execution"
        )
    _require_sha256(
        arm.get("definition_sha256"),
        description=f"integrated v8 arm {arm_id!r} definition digest",
    )
    analysis_digest = _require_sha256(
        arm.get("analysis_contract_sha256"),
        description=f"integrated v8 arm {arm_id!r} analysis-contract digest",
    )
    if analysis_digest != INTEGRATED_V8_ANALYSIS_CONTRACT_SHA256:
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} analysis contract drifted"
        )
    if arm.get("specification_sha256") != INTEGRATED_V8_SPECIFICATION_SHA256:
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} specification digest drifted"
        )
    if (
        arm.get("network_domain") != "road_transportation_network_only"
        or arm.get("scientific_scope")
        != "software_model_falsification_only"
        or arm.get("time_basis") != "model_time_units"
        or arm.get("seconds_per_model_time_unit") is not None
        or arm.get("duration_minutes") is not None
    ):
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} scope or time basis drifted"
        )
    _require_finite_number(
        arm.get("start_time_model_time_units"),
        description=f"integrated v8 arm {arm_id!r} start time",
    )
    duration = _require_finite_number(
        arm.get("duration_model_time_units"),
        description=f"integrated v8 arm {arm_id!r} duration",
    )
    if duration <= 0.0:
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} duration must be positive"
        )
    if (
        arm.get("unified_topology_signal_incident_partial_fifo_same_run")
        is not True
    ):
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} lost unified model binding"
        )
    if (
        arm.get("positive_movement_cycle_definition")
        != INTEGRATED_V8_CYCLE_DEFINITION
    ):
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} cycle definition drifted"
        )
    horizon_union_has_cycle = arm.get(
        "horizon_union_positive_movement_graph_has_cycle"
    )
    event_steps = arm.get("positive_capacity_cycle_event_steps")
    if not isinstance(horizon_union_has_cycle, bool):
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} horizon-union cycle audit "
            "is not boolean"
        )
    if (
        not isinstance(event_steps, list)
        or any(
            isinstance(step, bool)
            or not isinstance(step, int)
            or step < 0
            for step in event_steps
        )
        or len(event_steps) != len(set(event_steps))
        or event_steps != sorted(event_steps)
        or (event_steps and not horizon_union_has_cycle)
    ):
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} per-step cycle witnesses drifted"
        )
    endpoint = _mapping(
        arm.get("endpoint"),
        description=f"integrated v8 arm {arm_id!r} endpoint",
    )
    _require_exact_keys(
        endpoint,
        frozenset({"kind", "value_model_mass_units"}),
        description=f"integrated v8 arm {arm_id!r} endpoint",
    )
    if not isinstance(endpoint.get("kind"), str) or not endpoint["kind"]:
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} endpoint kind is invalid"
        )
    _require_finite_number(
        endpoint.get("value_model_mass_units"),
        description=f"integrated v8 arm {arm_id!r} endpoint value",
    )
    _mapping(
        arm.get("canonical_conflict_audit"),
        description=f"integrated v8 arm {arm_id!r} conflict audit",
    )

    coordinates = _mapping(
        arm.get("coordinates"),
        description=f"integrated v8 arm {arm_id!r} coordinates",
    )
    step_count = _strict_nonnegative_integer(
        coordinates.get("steps"),
        description=f"integrated v8 arm {arm_id!r} step count",
    )
    if step_count == 0:
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} has an empty horizon"
        )
    if any(step >= step_count for step in event_steps):
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} cycle step is outside its horizon"
        )

    hard_counts = _mapping(
        arm.get("hard_constraint_counts"),
        description=f"integrated v8 arm {arm_id!r} hard constraints",
    )
    _require_exact_keys(
        hard_counts,
        _INTEGRATED_V8_HARD_CONSTRAINT_KEYS,
        description=f"integrated v8 arm {arm_id!r} hard constraints",
    )
    for name, count in hard_counts.items():
        if _strict_nonnegative_integer(
            count,
            description=(
                f"integrated v8 arm {arm_id!r} hard constraint {name!r}"
            ),
        ) != 0:
            raise EvidenceVerificationError(
                f"integrated v8 arm {arm_id!r} has a hard-constraint violation"
            )

    mass = _mapping(
        arm.get("mass_closure"),
        description=f"integrated v8 arm {arm_id!r} mass closure",
    )
    _require_exact_keys(
        mass,
        _INTEGRATED_V8_MASS_KEYS,
        description=f"integrated v8 arm {arm_id!r} mass closure",
    )
    if (
        mass.get("status") != "PASS"
        or mass.get("stepwise_pass") is not True
        or mass.get("cumulative_pass") is not True
    ):
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} mass closure did not pass"
        )
    mass_steps = mass.get("steps")
    if not isinstance(mass_steps, list) or len(mass_steps) != step_count:
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} mass history is incomplete"
        )
    for expected_step, raw_step in enumerate(mass_steps):
        step = _mapping(
            raw_step,
            description=f"integrated v8 arm {arm_id!r} mass step",
        )
        if step.get("step_index") != expected_step:
            raise EvidenceVerificationError(
                f"integrated v8 arm {arm_id!r} mass step order drifted"
            )

    raw_boundaries = arm.get("full_boundary_records")
    if not isinstance(raw_boundaries, list) or not raw_boundaries:
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} has no boundary records"
        )
    identities_by_step: dict[int, set[tuple[str, str]]] = {
        step: set() for step in range(step_count)
    }
    for raw_record in raw_boundaries:
        step_index, kind, link_id = _verify_integrated_v8_boundary_record(
            raw_record,
            step_count=step_count,
            arm_id=arm_id,
        )
        identity = (kind, link_id)
        if identity in identities_by_step[step_index]:
            raise EvidenceVerificationError(
                f"integrated v8 arm {arm_id!r} duplicates a boundary record"
            )
        identities_by_step[step_index].add(identity)
    first_identities = identities_by_step[0]
    if (
        not any(kind == "external_source" for kind, _ in first_identities)
        or not any(kind == "external_sink" for kind, _ in first_identities)
        or any(
            identities != first_identities
            for identities in identities_by_step.values()
        )
    ):
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} boundary coverage is incomplete"
        )

    for name in (
        "link_density_history",
        "link_interface_flow_history",
        "signal_transition_and_factor_history",
    ):
        history = _mapping(
            arm.get(name),
            description=f"integrated v8 arm {arm_id!r} {name}",
        )
        if not history:
            raise EvidenceVerificationError(
                f"integrated v8 arm {arm_id!r} {name} is empty"
            )
    node_history = arm.get("node_movement_flow_history")
    if not isinstance(node_history, list) or len(node_history) < step_count:
        raise EvidenceVerificationError(
            f"integrated v8 arm {arm_id!r} node-flow history is incomplete"
        )
    signal_history = arm["signal_transition_and_factor_history"]
    for node_id, raw_node in signal_history.items():
        if not isinstance(node_id, str) or not node_id:
            raise EvidenceVerificationError(
                f"integrated v8 arm {arm_id!r} signal node ID is invalid"
            )
        node = _mapping(
            raw_node,
            description=f"integrated v8 arm {arm_id!r} signal history",
        )
        if (
            node.get("effective_equals_signal_times_incident_exactly")
            is not True
            or not isinstance(node.get("steps"), list)
            or len(node["steps"]) != step_count
        ):
            raise EvidenceVerificationError(
                f"integrated v8 arm {arm_id!r} signal history is incomplete"
            )
    return case_id, analysis_digest, len(raw_boundaries), step_count


def _validate_integrated_v8_nested_with_public_validator(
    nested: dict[str, Any],
    *,
    root: Path,
) -> None:
    source_root = (root / "src").resolve(strict=True)
    expected_module = (
        source_root
        / "cascade_pinn"
        / "verification"
        / "t1_integrated_v8.py"
    ).resolve(strict=True)
    inserted = False
    if os.fspath(source_root) not in sys.path:
        sys.path.insert(0, os.fspath(source_root))
        inserted = True
    try:
        module = importlib.import_module(
            "cascade_pinn.verification.t1_integrated_v8"
        )
        module_path = Path(getattr(module, "__file__", "")).resolve(strict=True)
        if module_path != expected_module:
            raise EvidenceVerificationError(
                "integrated v8 public validator was imported outside the "
                "attested source root"
            )
        validator = getattr(module, "validate_t1_integrated_v8_report", None)
        if not callable(validator):
            raise EvidenceVerificationError(
                "integrated v8 public semantic validator is unavailable"
            )
        validator(
            nested,
            specification_path=(
                root / "configs" / "physics" / "t1_integrated_falsification_v8.yaml"
            ),
        )
    except EvidenceVerificationError:
        raise
    except Exception as exc:
        raise EvidenceVerificationError(
            "integrated v8 public semantic validator rejected the nested report"
        ) from exc
    finally:
        if inserted:
            sys.path.remove(os.fspath(source_root))


def _verify_integrated_v8_check(
    check: dict[str, Any],
    *,
    validator_root: Path = ROOT,
) -> None:
    _require_exact_keys(
        check,
        _INTEGRATED_V8_CHECK_KEYS,
        description="integrated v8 outer check",
    )
    criteria = _mapping(
        check.get("criterion_results"),
        description="integrated v8 criterion results",
    )
    _require_exact_keys(
        criteria,
        _INTEGRATED_V8_CRITERION_KEYS,
        description="integrated v8 criterion results",
    )
    if any(value is not True for value in criteria.values()):
        raise EvidenceVerificationError(
            "integrated v8 outer criteria must all be boolean true"
        )
    identity = _mapping(
        check.get("evidence_identity"),
        description="integrated v8 evidence identity",
    )
    _require_exact_keys(
        identity,
        frozenset(
            {
                "nested_report_self_claims_formal_replay",
                "formal_identity_source",
            }
        ),
        description="integrated v8 evidence identity",
    )
    if (
        identity.get("nested_report_self_claims_formal_replay") is not False
        or identity.get("formal_identity_source")
        != "outer_repository_two_commit_evidence_protocol"
    ):
        raise EvidenceVerificationError(
            "integrated v8 formal evidence identity is invalid"
        )

    nested = _mapping(
        check.get("integrated_report"),
        description="integrated v8 nested report",
    )
    _require_exact_keys(
        nested,
        _INTEGRATED_V8_REPORT_KEYS,
        description="integrated v8 nested report",
    )
    _validate_integrated_v8_nested_with_public_validator(
        nested,
        root=validator_root,
    )
    expected_scalars = {
        "report_schema_version": "0.8.1",
        "document_id": "T1-INTEGRATED-FALSIFICATION-v8",
        "status": "PASS",
        "execution_phase": (
            "development_validation_not_formal_repository_evidence_replay"
        ),
        "specification_path": (
            "configs/physics/t1_integrated_falsification_v8.yaml"
        ),
        "specification_sha256": INTEGRATED_V8_SPECIFICATION_SHA256,
        "network_domain": "road_transportation_network_only",
        "terminology": (
            "scientific_falsification_and_numerical_integrity_only"
        ),
        "scientific_scope": "software_model_falsification_only",
        "time_basis": "model_time_units",
        "physical_calibration_status": "BLOCKED",
        "gate_status": "NOT_ASSESSED",
        "execution_integrity_status": "PASS",
        "scientific_falsification_status": "PASS",
    }
    for key, expected in expected_scalars.items():
        if nested.get(key) != expected:
            raise EvidenceVerificationError(
                f"integrated v8 nested report field {key!r} drifted"
            )
    for key in (
        "formal_replay_claimed",
        "external_preregistration",
        "empirical_cascade_claim_supported",
        "causal_intervention_claim_supported",
        "field_control_claim_supported",
        "nature_or_subjournal_readiness_claim_supported",
    ):
        if nested.get(key) is not False:
            raise EvidenceVerificationError(
                f"integrated v8 nested claim boundary {key!r} must be false"
            )
    if (
        nested.get("seconds_per_model_time_unit") is not None
        or nested.get("duration_minutes") is not None
        or nested.get("null_nonreversal_and_threshold_failures_retained")
        is not True
    ):
        raise EvidenceVerificationError(
            "integrated v8 nested time or retention boundary drifted"
        )
    for name in (
        "analysis_contract_sha256",
        "arm_definition_manifest_sha256",
        "report_content_sha256",
    ):
        _require_sha256(
            nested.get(name),
            description=f"integrated v8 nested {name}",
        )
    if (
        nested["analysis_contract_sha256"]
        != INTEGRATED_V8_ANALYSIS_CONTRACT_SHA256
    ):
        raise EvidenceVerificationError(
            "integrated v8 nested analysis contract drifted"
        )
    if (
        nested["arm_definition_manifest_sha256"]
        != INTEGRATED_V8_ARM_DEFINITION_MANIFEST_SHA256
    ):
        raise EvidenceVerificationError(
            "integrated v8 frozen arm-definition manifest drifted"
        )
    content_without_digest = {
        key: value
        for key, value in nested.items()
        if key != "report_content_sha256"
    }
    recomputed_content_digest = hashlib.sha256(
        _canonical_json_bytes(content_without_digest)
    ).hexdigest()
    if nested["report_content_sha256"] != recomputed_content_digest:
        raise EvidenceVerificationError(
            "integrated v8 nested report-content digest does not match its "
            "canonical payload"
        )
    if _strict_nonnegative_integer(
        nested.get("scheduled_arm_count"),
        description="integrated v8 scheduled arm count",
    ) != INTEGRATED_V8_ARM_COUNT:
        raise EvidenceVerificationError(
            "integrated v8 scheduled arm count drifted"
        )
    if _strict_nonnegative_integer(
        nested.get("retained_arm_count"),
        description="integrated v8 retained arm count",
    ) != INTEGRATED_V8_ARM_COUNT:
        raise EvidenceVerificationError(
            "integrated v8 retained arm count drifted"
        )
    if (
        _strict_nonnegative_integer(
            nested.get("error_arm_count"),
            description="integrated v8 ERROR arm count",
        )
        != 0
        or _strict_nonnegative_integer(
            nested.get("failed_arm_count"),
            description="integrated v8 failed arm count",
        )
        != 0
    ):
        raise EvidenceVerificationError(
            "integrated v8 nested arm outcome counts did not fully pass"
        )

    raw_assessments = nested.get("case_assessments")
    if not isinstance(raw_assessments, list) or len(raw_assessments) != 3:
        raise EvidenceVerificationError(
            "integrated v8 case-assessment registry is incomplete"
        )
    case_statuses: dict[str, str] = {}
    for raw_assessment in raw_assessments:
        assessment = _mapping(
            raw_assessment,
            description="integrated v8 case assessment",
        )
        case_id = assessment.get("case_id")
        if (
            case_id not in INTEGRATED_V8_CASE_IDS
            or case_id in case_statuses
            or assessment.get("status") != "PASS"
        ):
            raise EvidenceVerificationError(
                "integrated v8 CF1--CF3 assessment did not pass exactly once"
            )
        case_statuses[case_id] = "PASS"
    if tuple(case_statuses) != INTEGRATED_V8_CASE_IDS:
        raise EvidenceVerificationError(
            "integrated v8 case-assessment order drifted"
        )

    raw_arms = nested.get("arms")
    if not isinstance(raw_arms, list) or len(raw_arms) != INTEGRATED_V8_ARM_COUNT:
        raise EvidenceVerificationError(
            "integrated v8 nested arm registry is incomplete"
        )
    arm_ids: set[str] = set()
    arm_case_counts = {case_id: 0 for case_id in INTEGRATED_V8_CASE_IDS}
    analysis_digests: set[str] = set()
    full_boundary_record_count = 0
    for raw_arm in raw_arms:
        case_id, analysis_digest, boundary_count, _ = (
            _verify_integrated_v8_arm(raw_arm)
        )
        arm_id = raw_arm["arm_id"]
        if arm_id in arm_ids:
            raise EvidenceVerificationError(
                "integrated v8 nested arm registry contains a duplicate ID"
            )
        arm_ids.add(arm_id)
        arm_case_counts[case_id] += 1
        analysis_digests.add(analysis_digest)
        full_boundary_record_count += boundary_count
    if arm_case_counts != INTEGRATED_V8_EXPECTED_ARM_CASE_COUNTS:
        raise EvidenceVerificationError(
            "integrated v8 arm-to-counterexample counts drifted"
        )
    if analysis_digests != {INTEGRATED_V8_ANALYSIS_CONTRACT_SHA256}:
        raise EvidenceVerificationError(
            "integrated v8 arm analysis-contract digests drifted"
        )
    manifest_payload = {
        "arms": [
            {
                "arm_id": arm["arm_id"],
                "definition_sha256": arm["definition_sha256"],
            }
            for arm in raw_arms
        ]
    }
    recomputed_manifest_digest = hashlib.sha256(
        _canonical_json_bytes(manifest_payload)
    ).hexdigest()
    if (
        recomputed_manifest_digest
        != INTEGRATED_V8_ARM_DEFINITION_MANIFEST_SHA256
        or nested["arm_definition_manifest_sha256"]
        != recomputed_manifest_digest
    ):
        raise EvidenceVerificationError(
            "integrated v8 arm-definition manifest does not match retained arms"
        )
    if full_boundary_record_count != INTEGRATED_V8_BOUNDARY_RECORD_COUNT:
        raise EvidenceVerificationError(
            "integrated v8 full boundary-record count drifted"
        )

    metrics = _mapping(
        check.get("metrics"),
        description="integrated v8 outer metrics",
    )
    _require_exact_keys(
        metrics,
        _INTEGRATED_V8_METRIC_KEYS,
        description="integrated v8 outer metrics",
    )
    expected_metric_counts = {
        "scheduled_arm_count": INTEGRATED_V8_ARM_COUNT,
        "retained_arm_count": INTEGRATED_V8_ARM_COUNT,
        "passing_arm_count": INTEGRATED_V8_ARM_COUNT,
        "error_arm_count": 0,
        "full_boundary_record_count": INTEGRATED_V8_BOUNDARY_RECORD_COUNT,
        "arms_passing_boundary_quality": INTEGRATED_V8_ARM_COUNT,
        "maximum_hard_constraint_count": 0,
    }
    for name, expected in expected_metric_counts.items():
        if _strict_nonnegative_integer(
            metrics.get(name),
            description=f"integrated v8 outer metric {name!r}",
        ) != expected:
            raise EvidenceVerificationError(
                "integrated v8 outer count metrics do not match nested evidence"
            )
    expected_metrics = {
        "specification_sha256": INTEGRATED_V8_SPECIFICATION_SHA256,
        "analysis_contract_sha256": INTEGRATED_V8_ANALYSIS_CONTRACT_SHA256,
        "arm_definition_manifest_sha256": (
            INTEGRATED_V8_ARM_DEFINITION_MANIFEST_SHA256
        ),
        "scheduled_arm_count": INTEGRATED_V8_ARM_COUNT,
        "retained_arm_count": INTEGRATED_V8_ARM_COUNT,
        "passing_arm_count": INTEGRATED_V8_ARM_COUNT,
        "error_arm_count": 0,
        "case_statuses": {
            case_id: "PASS" for case_id in INTEGRATED_V8_CASE_IDS
        },
        "full_boundary_record_count": INTEGRATED_V8_BOUNDARY_RECORD_COUNT,
        "arms_passing_boundary_quality": INTEGRATED_V8_ARM_COUNT,
        "maximum_hard_constraint_count": 0,
    }
    if metrics != expected_metrics:
        raise EvidenceVerificationError(
            "integrated v8 outer metrics do not match nested evidence"
        )

def _canonical_report_generated_at(report: Mapping[str, Any]) -> datetime:
    generated_at = report.get("generated_at_utc")
    if type(generated_at) is not str or not generated_at.endswith("Z"):
        raise EvidenceVerificationError(
            "report generated_at_utc must be a canonical UTC timestamp"
        )
    try:
        parsed = datetime.fromisoformat(generated_at[:-1] + "+00:00")
    except ValueError as exc:
        raise EvidenceVerificationError(
            "report generated_at_utc must be a canonical UTC timestamp"
        ) from exc
    canonical = parsed.astimezone(timezone.utc).isoformat().replace(
        "+00:00",
        "Z",
    )
    if parsed.utcoffset() != timezone.utc.utcoffset(None) or canonical != generated_at:
        raise EvidenceVerificationError(
            "report generated_at_utc must be a canonical UTC timestamp"
        )
    return parsed


def _verify_report_timeline(
    report: Mapping[str, Any],
    *,
    root: Path,
    phase: Phase,
    source_revision: str,
    evidence_revision: str,
    verification_now: datetime,
) -> None:
    generated_at = _canonical_report_generated_at(report)
    source_epoch = _raw_commit_committer_epoch(
        root,
        source_revision,
        description="v8 source commit",
    )
    source_time = datetime.fromtimestamp(source_epoch, tz=timezone.utc)
    if generated_at < source_time:
        raise EvidenceVerificationError(
            "report generation chronology predates the raw source-commit time"
        )
    if phase == "index":
        upper_bound = verification_now + _TIMESTAMP_GRANULARITY_TOLERANCE
        upper_description = "verifier clock"
    elif phase == "committed":
        evidence_epoch = _raw_commit_committer_epoch(
            root,
            evidence_revision,
            description="evidence commit",
        )
        upper_bound = (
            datetime.fromtimestamp(evidence_epoch, tz=timezone.utc)
            + _TIMESTAMP_GRANULARITY_TOLERANCE
        )
        upper_description = "raw evidence-commit time"
    else:  # pragma: no cover - Phase is validated by _phase_snapshot
        raise EvidenceVerificationError(f"unsupported evidence phase: {phase!r}")
    if generated_at > upper_bound:
        raise EvidenceVerificationError(
            "report generation chronology exceeds the " + upper_description
        )


def _verify_report_structure(
    report: dict[str, Any],
    *,
    validator_root: Path = ROOT,
) -> None:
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
    _canonical_report_generated_at(report)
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

    _verify_integrated_v8_check(
        checks[INTEGRATED_V8_CHECK_ID],
        validator_root=validator_root,
    )

    blocked = checks[BLOCKED_CHECK_ID]
    if blocked != _EXPECTED_CALIBRATED_EMPIRICAL_BLOCKED_CHECK:
        raise EvidenceVerificationError(
            "the sole nonrequired BLOCKED check must describe only the "
            "calibrated empirical real-city campaign"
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
    summary = _mapping(report.get("summary"), description="report summary")
    _require_exact_keys(
        summary,
        frozenset(expected_summary),
        description="report summary",
    )
    status_counts = _mapping(
        summary.get("status_counts"),
        description="report summary status counts",
    )
    _require_exact_keys(
        status_counts,
        frozenset(expected_summary["status_counts"]),
        description="report summary status counts",
    )
    for name in ("required_checks_total", "required_checks_passed", "exit_code"):
        _strict_nonnegative_integer(
            summary.get(name),
            description=f"report summary {name}",
        )
    for name, count in status_counts.items():
        _strict_nonnegative_integer(
            count,
            description=f"report summary status count {name}",
        )
    if summary.get("implemented_scope_passed") is not True:
        raise EvidenceVerificationError(
            "report summary implemented-scope flag must be boolean true"
        )
    if summary != expected_summary:
        raise EvidenceVerificationError(
            "report summary does not equal the recomputed frozen check result"
        )

    coverage = _mapping(report.get("coverage"), description="report coverage")
    _require_exact_keys(
        coverage,
        frozenset({"t0", "t1_implemented", "t1_not_implemented"}),
        description="report coverage",
    )
    if coverage.get("t0") != list(_EXPECTED_T0_COVERAGE):
        raise EvidenceVerificationError("report T0 coverage registry changed")
    if coverage.get("t1_implemented") != list(
        _EXPECTED_T1_IMPLEMENTED_COVERAGE
    ):
        raise EvidenceVerificationError(
            "report implemented T1 coverage registry changed"
        )
    not_implemented = _mapping(
        coverage.get("t1_not_implemented"),
        description="report blocked T1 coverage",
    )
    expected_blocked = {"calibrated_empirical_real_city_campaign"}
    if set(not_implemented) != expected_blocked:
        raise EvidenceVerificationError("report blocked coverage registry changed")
    for name, record in not_implemented.items():
        record = _mapping(record, description=f"blocked coverage {name!r}")
        _require_exact_keys(
            record,
            frozenset({"status", "claim_allowed"}),
            description=f"blocked coverage {name!r}",
        )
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
                timeout=600.0,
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
    _verify_report_structure(replay, validator_root=root)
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
    phase: Phase,
    source_revision: str,
    evidence_revision: str,
    verification_now: datetime,
) -> int:
    _verify_report_structure(report, validator_root=root)
    _verify_report_timeline(
        report,
        root=root,
        phase=phase,
        source_revision=source_revision,
        evidence_revision=evidence_revision,
        verification_now=verification_now,
    )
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
        phase=phase,
        source_revision=initial.source_revision,
        evidence_revision=initial.evidence_revision,
        verification_now=datetime.now(timezone.utc),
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
