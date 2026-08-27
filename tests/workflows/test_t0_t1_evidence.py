from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

import scripts.verify_t0_t1_evidence as evidence_module
from scripts.build_checksums import atomic_write, build
from scripts.verify_t0_t1_evidence import (
    BLOCKED_CHECK_ID,
    EXPECTED_REPORT_ID,
    EXPECTED_RUNNER_VERSION,
    EXPECTED_SCHEMA_VERSION,
    EvidenceVerificationError,
    REQUIRED_CHECK_IDS,
    main,
    verify_evidence_bundle,
)


REPORT = Path("reports/verification/t0_t1_software_verification_v8.json")
MANIFEST = Path("checksums.sha256")
SOURCE_PATHS = (
    "scripts/run_t0_t1_verification.py",
    "src/model.py",
)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = PROJECT_ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from cascade_pinn.verification import t1_integrated_v8 as integrated_v8_module

def _project_git(*arguments: str) -> bytes:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=PROJECT_ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr.decode(
        "utf-8", errors="replace"
    )
    return completed.stdout


HISTORICAL_V7_REPORT = evidence_module.HISTORICAL_V7_REPORT
HISTORICAL_V7_REPORT_BYTES = _project_git(
    "cat-file",
    "blob",
    f"{evidence_module.HISTORICAL_V7_EVIDENCE_COMMIT}:"
    f"{HISTORICAL_V7_REPORT.as_posix()}",
)
HISTORICAL_V7_MANIFEST_BYTES = _project_git(
    "cat-file",
    "blob",
    f"{evidence_module.HISTORICAL_V7_EVIDENCE_COMMIT}:{MANIFEST.as_posix()}",
)
raw_common_dir = _project_git(
    "rev-parse",
    "--path-format=absolute",
    "--git-common-dir",
).decode("utf-8").strip()
PROJECT_GIT_OBJECTS = Path(raw_common_dir) / "objects"
assert PROJECT_GIT_OBJECTS.is_dir()
assert hashlib.sha256(HISTORICAL_V7_REPORT_BYTES).hexdigest() == (
    evidence_module.HISTORICAL_V7_REPORT_SHA256
)
assert hashlib.sha256(HISTORICAL_V7_MANIFEST_BYTES).hexdigest() == (
    evidence_module.HISTORICAL_V7_MANIFEST_SHA256
)
FROZEN_V8_ARM_DEFINITIONS = tuple(
    integrated_v8_module._build_arms(
        integrated_v8_module.load_frozen_v8_specification()
    )
)
assert len(FROZEN_V8_ARM_DEFINITIONS) == evidence_module.INTEGRATED_V8_ARM_COUNT
REAL_REPLAY_REPORT = evidence_module._replay_report


@pytest.fixture(autouse=True)
def _avoid_expensive_replay_in_phase_unit_tests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        evidence_module,
        "_replay_report",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        evidence_module,
        "_verifier_execution_guard",
        lambda: None,
    )
    monkeypatch.setattr(
        evidence_module,
        "_validate_integrated_v8_nested_with_public_validator",
        lambda *_args, **_kwargs: None,
    )


def _git(repository: Path, *arguments: str) -> bytes:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=repository,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr.decode(
        "utf-8", errors="replace"
    )
    return completed.stdout


def _write(repository: Path, relative: str, payload: str) -> None:
    destination = repository / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(payload, encoding="utf-8", newline="\n")


def _revision(repository: Path, name: str = "HEAD") -> str:
    return _git(repository, "rev-parse", name).decode("ascii").strip()


def _init_repository(
    tmp_path: Path,
    *,
    include_notes: bool = False,
) -> tuple[Path, str]:
    repository = tmp_path / "evidence-repository"
    repository.mkdir()
    _git(repository, "init", "--quiet")
    _write(
        repository,
        ".git/objects/info/alternates",
        PROJECT_GIT_OBJECTS.as_posix() + "\n",
    )
    assert _git(
        repository,
        "cat-file",
        "-t",
        evidence_module.HISTORICAL_V7_EVIDENCE_COMMIT,
    ) == b"commit\n"
    _git(repository, "config", "user.name", "Evidence Test")
    _git(repository, "config", "user.email", "evidence@example.invalid")
    _git(repository, "config", "core.autocrlf", "false")
    _write(
        repository,
        "scripts/run_t0_t1_verification.py",
        "SOURCE_PATHS = (\n"
        "    'scripts/run_t0_t1_verification.py',\n"
        "    'src/model.py',\n"
        ")\n",
    )
    checksum_source = Path(evidence_module.__file__).with_name(
        "verify_checksums.py"
    ).read_text(encoding="utf-8")
    _write(
        repository,
        "scripts/verify_checksums.py",
        checksum_source,
    )
    _write(repository, "src/model.py", "VALUE = 7\n")
    historical_destination = repository / HISTORICAL_V7_REPORT
    historical_destination.parent.mkdir(parents=True, exist_ok=True)
    historical_destination.write_bytes(HISTORICAL_V7_REPORT_BYTES)
    if include_notes:
        _write(repository, "notes.txt", "source note\n")
    manifest_path = repository / MANIFEST
    manifest_path.write_bytes(HISTORICAL_V7_MANIFEST_BYTES)
    _git(repository, "add", "--all")
    tree = _git(repository, "write-tree").decode("ascii").strip()
    source = _git(
        repository,
        "commit-tree",
        tree,
        "-p",
        evidence_module.HISTORICAL_V7_EVIDENCE_COMMIT,
        "-m",
        "source",
    ).decode("ascii").strip()
    _git(repository, "update-ref", "HEAD", source)
    return repository, _revision(repository)


def _replace_source_commit(repository: Path, message: str) -> str:
    tree = _git(repository, "write-tree").decode("ascii").strip()
    source = _git(
        repository,
        "commit-tree",
        tree,
        "-p",
        evidence_module.HISTORICAL_V7_EVIDENCE_COMMIT,
        "-m",
        message,
    ).decode("ascii").strip()
    _git(repository, "update-ref", "HEAD", source)
    return _revision(repository)


def _raw_committer_epoch(repository: Path, revision: str) -> int:
    payload = _git(repository, "cat-file", "commit", revision)
    header = payload.partition(b"\n\n")[0]
    committer = next(
        line for line in header.splitlines() if line.startswith(b"committer ")
    )
    return int(committer.rsplit(b" ", 2)[1])


def _canonical_utc_from_epoch(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat().replace(
        "+00:00",
        "Z",
    )


def _blob(repository: Path, revision: str, relative: str) -> bytes:
    return _git(repository, "cat-file", "blob", f"{revision}:{relative}")


def _source_hashes(repository: Path, revision: str) -> dict[str, str]:
    return {
        relative: hashlib.sha256(_blob(repository, revision, relative)).hexdigest()
        for relative in SOURCE_PATHS
    }


def _fixture_boundary_records(
    *,
    steps: int,
    boundary_count: int,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for step in range(steps):
        records.append(
            {
                "boundary_kind": "external_source",
                "link_id": "source",
                "step_index": step,
                "time_start_model_time_units": step * 0.1,
                "time_end_model_time_units": (step + 1) * 0.1,
                "configured_source_demand_rate": 1.0,
                "source_link_receiving_rate": 1.0,
                "realized_admitted_rate": 1.0,
                "realized_admitted_mass": 0.1,
                "cumulative_admitted_mass": (step + 1) * 0.1,
            }
        )
        for sink_index in range(boundary_count - 1):
            records.append(
                {
                    "boundary_kind": "external_sink",
                    "link_id": f"sink_{sink_index}",
                    "step_index": step,
                    "time_start_model_time_units": step * 0.1,
                    "time_end_model_time_units": (step + 1) * 0.1,
                    "configured_sink_supply_rate": 1.0,
                    "sink_link_sending_rate": 1.0,
                    "realized_discharged_rate": 1.0,
                    "realized_discharged_mass": 0.1,
                    "cumulative_discharged_mass": (step + 1) * 0.1,
                }
            )
    return records


def _fixture_mass_closure(steps: int) -> dict[str, Any]:
    step_records = [
        {
            "step_index": step,
            "time_start_model_time_units": step * 0.1,
            "time_end_model_time_units": (step + 1) * 0.1,
            "mass_before": 1.0,
            "external_inflow_mass": 0.1,
            "external_outflow_mass": 0.1,
            "internal_source_mass": 0.0,
            "mass_after": 1.0,
            "step_balance_residual": 0.0,
            "cumulative_external_inflow_mass": (step + 1) * 0.1,
            "cumulative_external_outflow_mass": (step + 1) * 0.1,
            "cumulative_internal_source_mass": 0.0,
            "cumulative_balance_residual": 0.0,
        }
        for step in range(steps)
    ]
    return {
        "equation": (
            "final_mass = initial_mass + cumulative_external_inflow_mass "
            "- cumulative_external_outflow_mass"
        ),
        "initial_mass": 1.0,
        "final_mass": 1.0,
        "cumulative_external_inflow_mass": steps * 0.1,
        "cumulative_external_outflow_mass": steps * 0.1,
        "cumulative_balance_residual": 0.0,
        "relative_balance_error": 0.0,
        "maximum_absolute_step_residual": 0.0,
        "maximum_absolute_cumulative_residual": 0.0,
        "configured_absolute_relative_tolerance": 1.0e-12,
        "stepwise_pass": True,
        "cumulative_pass": True,
        "status": "PASS",
        "steps": step_records,
    }


def _fixture_integrated_arm(
    *,
    case_id: str,
    arm_id: str,
    steps: int,
    boundary_count: int,
    coordinates: dict[str, Any],
    definition_sha256: str,
) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "arm_id": arm_id,
        "execution_status": "PASS",
        "definition_sha256": definition_sha256,
        "analysis_contract_sha256": (
            evidence_module.INTEGRATED_V8_ANALYSIS_CONTRACT_SHA256
        ),
        "specification_sha256": (
            evidence_module.INTEGRATED_V8_SPECIFICATION_SHA256
        ),
        "coordinates": {"steps": steps, **coordinates},
        "scientific_scope": "software_model_falsification_only",
        "network_domain": "road_transportation_network_only",
        "time_basis": "model_time_units",
        "start_time_model_time_units": 0.0,
        "duration_model_time_units": steps * 0.1,
        "seconds_per_model_time_unit": None,
        "duration_minutes": None,
        "endpoint": {
            "kind": "fixture_endpoint",
            "value_model_mass_units": 1.0,
        },
        "unified_topology_signal_incident_partial_fifo_same_run": True,
        "positive_movement_cycle_definition": (
            evidence_module.INTEGRATED_V8_CYCLE_DEFINITION
        ),
        "horizon_union_positive_movement_graph_has_cycle": (
            coordinates.get("topology_id") == "CYCLE"
            and coordinates.get("policy_id")
            == "candidate_branch_open"
        ),
        "positive_capacity_cycle_event_steps": [],
        "canonical_conflict_audit": {
            "audit_graph": "canonical_conflict_graph",
            "positive_capacity_condition": "effective_factor > 0",
            "conflicting_positive_capacity_event_count": 0,
            "events": [],
        },
        "hard_constraint_counts": {
            "negative_flow_count": 0,
            "nonfinite_state_or_flow_count": 0,
            "density_below_zero_count": 0,
            "density_above_jam_count": 0,
            "factor_out_of_range_count": 0,
            "demand_excess_count": 0,
            "supply_excess_count": 0,
        },
        "mass_closure": _fixture_mass_closure(steps),
        "full_boundary_records": _fixture_boundary_records(
            steps=steps,
            boundary_count=boundary_count,
        ),
        "link_density_history": {"fixture_link": [[0.0]]},
        "link_interface_flow_history": {"fixture_link": [[0.0]]},
        "node_movement_flow_history": [
            {"step_index": step, "node_id": "fixture_node"}
            for step in range(steps)
        ],
        "signal_transition_and_factor_history": {
            "fixture_node": {
                "effective_equals_signal_times_incident_exactly": True,
                "steps": [{"step_index": step} for step in range(steps)],
            }
        },
    }


def _seal_integrated_v8_report(report: dict[str, Any]) -> None:
    content = {
        key: value
        for key, value in report.items()
        if key != "report_content_sha256"
    }
    report["report_content_sha256"] = hashlib.sha256(
        json.dumps(
            content,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()


def _fixture_integrated_v8_report() -> dict[str, Any]:
    arms = [
        _fixture_integrated_arm(
            case_id=arm.case_id,
            arm_id=arm.arm_id,
            steps=int(arm.coordinates["steps"]),
            boundary_count=(
                len(arm.network.source_demands)
                + len(arm.network.sink_supplies)
            ),
            coordinates=dict(arm.coordinates),
            definition_sha256=arm.definition_sha256,
        )
        for arm in FROZEN_V8_ARM_DEFINITIONS
    ]
    assert len(arms) == evidence_module.INTEGRATED_V8_ARM_COUNT
    assert sum(len(arm["full_boundary_records"]) for arm in arms) == (
        evidence_module.INTEGRATED_V8_BOUNDARY_RECORD_COUNT
    )
    report = {
        "report_schema_version": "0.8.1",
        "document_id": "T1-INTEGRATED-FALSIFICATION-v8",
        "status": "PASS",
        "execution_phase": (
            "development_validation_not_formal_repository_evidence_replay"
        ),
        "formal_replay_claimed": False,
        "specification_path": (
            "configs/physics/t1_integrated_falsification_v8.yaml"
        ),
        "specification_sha256": (
            evidence_module.INTEGRATED_V8_SPECIFICATION_SHA256
        ),
        "analysis_contract_sha256": (
            evidence_module.INTEGRATED_V8_ANALYSIS_CONTRACT_SHA256
        ),
        "arm_definition_manifest_sha256": (
            evidence_module.INTEGRATED_V8_ARM_DEFINITION_MANIFEST_SHA256
        ),
        "network_domain": "road_transportation_network_only",
        "terminology": (
            "scientific_falsification_and_numerical_integrity_only"
        ),
        "scientific_scope": "software_model_falsification_only",
        "time_basis": "model_time_units",
        "seconds_per_model_time_unit": None,
        "duration_minutes": None,
        "physical_calibration_status": "BLOCKED",
        "external_preregistration": False,
        "gate_status": "NOT_ASSESSED",
        "execution_integrity_status": "PASS",
        "scientific_falsification_status": "PASS",
        "empirical_cascade_claim_supported": False,
        "causal_intervention_claim_supported": False,
        "field_control_claim_supported": False,
        "nature_or_subjournal_readiness_claim_supported": False,
        "scheduled_arm_count": 28,
        "retained_arm_count": 28,
        "error_arm_count": 0,
        "failed_arm_count": 0,
        "null_nonreversal_and_threshold_failures_retained": True,
        "case_assessments": [
            {"case_id": case_id, "status": "PASS"}
            for case_id in evidence_module.INTEGRATED_V8_CASE_IDS
        ],
        "arms": arms,
    }
    _seal_integrated_v8_report(report)
    return report


def _fixture_integrated_v8_check() -> dict[str, Any]:
    integrated_report = _fixture_integrated_v8_report()
    return {
        "check_id": evidence_module.INTEGRATED_V8_CHECK_ID,
        "required_for_implemented_scope": True,
        "status": "PASS",
        "implemented": True,
        "requirement": (
            "T1 integrated road-network software-model falsification v8"
        ),
        "criterion_results": {
            "frozen_specification_sha256_matches": True,
            "frozen_analysis_contract_sha256_matches": True,
            "frozen_arm_definition_manifest_sha256_matches": True,
            "canonical_nested_report_content_sha256_matches": True,
            "all_28_scheduled_arms_are_retained": True,
            "no_arm_has_error_status": True,
            "execution_is_complete_and_passes": True,
            "cf1_cf2_cf3_all_pass": True,
            "every_arm_passes_boundary_mass_and_hard_constraints": True,
            "road_network_and_model_time_scope_is_preserved": True,
            "physical_calibration_remains_blocked": True,
            "empirical_causal_field_and_nature_claims_remain_false": True,
            "nested_report_does_not_self_claim_formal_replay": True,
        },
        "failed_criteria": [],
        "metrics": {
            "specification_sha256": (
                evidence_module.INTEGRATED_V8_SPECIFICATION_SHA256
            ),
            "analysis_contract_sha256": (
                evidence_module.INTEGRATED_V8_ANALYSIS_CONTRACT_SHA256
            ),
            "arm_definition_manifest_sha256": (
                evidence_module.INTEGRATED_V8_ARM_DEFINITION_MANIFEST_SHA256
            ),
            "scheduled_arm_count": 28,
            "retained_arm_count": 28,
            "passing_arm_count": 28,
            "error_arm_count": 0,
            "case_statuses": {
                case_id: "PASS"
                for case_id in evidence_module.INTEGRATED_V8_CASE_IDS
            },
            "full_boundary_record_count": 2814,
            "arms_passing_boundary_quality": 28,
            "maximum_hard_constraint_count": 0,
        },
        "evidence_identity": {
            "nested_report_self_claims_formal_replay": False,
            "formal_identity_source": (
                "outer_repository_two_commit_evidence_protocol"
            ),
        },
        "integrated_report": integrated_report,
    }

def _report(
    repository: Path,
    revision: str,
    *,
    report_revision: str | None = None,
    source_hashes: dict[str, str] | None = None,
    required: bool = True,
    passed: bool = True,
    criteria: dict[str, bool] | None = None,
) -> dict[str, Any]:
    selected_revision = report_revision or revision
    selected_hashes = (
        _source_hashes(repository, revision)
        if source_hashes is None
        else source_hashes
    )
    selected_criteria = criteria or {
        **{
            f"pre_{name}": True for name in evidence_module._EVIDENCE_BASE_CRITERIA
        },
        **{
            f"post_{name}": True for name in evidence_module._EVIDENCE_BASE_CRITERIA
        },
        **{name: True for name in evidence_module._EXECUTION_STABILITY_CRITERIA},
    }
    git_provenance = {
        "revision": selected_revision,
        "unsupported_git_environment_overrides": [],
        "working_tree_dirty": False,
        "isolated_linked_worktree": True,
        "detached_head": True,
        "python_execution_guard": {
            "passed": True,
            "isolated": True,
            "dont_write_bytecode": True,
            "safe_path": True,
            "import_artifact_scan": {
                "passed": True,
                "roots": ["scripts", "src"],
                "head_revision": selected_revision,
                "head_tree_file_count": 3,
                "filesystem_file_count": 3,
                "worktree_bytes_match_head": True,
                "forbidden_or_untracked_paths": [],
                "errors": [],
            },
        },
        "provenance_is_a_numerical_check_criterion": False,
    }
    preconditions = {
        "required": required,
        "passed": passed,
        "criteria": selected_criteria,
    }
    checks = [
        (
            _fixture_integrated_v8_check()
            if check_id == evidence_module.INTEGRATED_V8_CHECK_ID
            else {
                "check_id": check_id,
                "required_for_implemented_scope": True,
                "status": "PASS",
                "implemented": True,
                "requirement": f"fixture requirement for {check_id}",
                "criterion_results": {"fixture_criterion": True},
                "failed_criteria": [],
                "metrics": {"fixture_metric": 1},
            }
        )
        for check_id in REQUIRED_CHECK_IDS
    ]
    checks.append(
        copy.deepcopy(
            evidence_module._EXPECTED_CALIBRATED_EMPIRICAL_BLOCKED_CHECK
        )
    )
    return {
        "schema_version": EXPECTED_SCHEMA_VERSION,
        "report_id": EXPECTED_REPORT_ID,
        "report_type": "SOFTWARE_VERIFICATION_ONLY",
        "runner_version": EXPECTED_RUNNER_VERSION,
        "generated_at_utc": _canonical_utc_from_epoch(
            _raw_committer_epoch(repository, revision)
        ),
        "evidence_use": {
            "scientific_evidence": False,
            "paper_evidence": False,
            "causal_evidence": False,
            "field_validation": False,
            "statement": "software verification only",
        },
        "gate_mapping": {
            "candidate_gate": "G3",
            "gate_decision": "NOT_ASSESSED",
            "gp2_decision": "NOT_ASSESSED",
            "automatic_gate_transition_allowed": False,
        },
        "provenance": {
            "repository_root": ".",
            "python_version": "3.13.0",
            "platform": "fixture-platform",
            "numpy_version": "2.0.0",
            "scipy_version": "1.14.0",
            "floating_dtype": "float64",
            "determinism": {
                "scope": (
                    "NUMERICALLY_DETERMINISTIC_UNDER_RECORDED_ENVIRONMENT"
                ),
                "artifact_bytes_deterministic": False,
                "random_seeds": {
                    "T1_GENERAL_MXN_WEIGHTED_LEXIMIN_ORACLE": 1,
                    "T1_STANDALONE_PARTIAL_FIFO_SEMANTICS": 2,
                    "T1_STANDALONE_PARTIAL_FIFO_EXACT_REFERENCE": 3,
                    "T1_CYCLIC_NETWORK_MASS": 4,
                },
            },
            "git": dict(git_provenance),
            "source_sha256": dict(selected_hashes),
            "evidence_preconditions": dict(preconditions),
            "execution_snapshot": {
                **preconditions,
                "pre": {
                    "git": dict(git_provenance),
                    "source_sha256": dict(selected_hashes),
                },
                "post": {
                    "git": dict(git_provenance),
                    "source_sha256": dict(selected_hashes),
                },
            },
        },
        "coverage": {
            "t0": list(evidence_module._EXPECTED_T0_COVERAGE),
            "t1_implemented": list(
                evidence_module._EXPECTED_T1_IMPLEMENTED_COVERAGE
            ),
            "t1_not_implemented": {
                "calibrated_empirical_real_city_campaign": {
                    "status": "BLOCKED",
                    "claim_allowed": False,
                },
            },
        },
        "checks": checks,
        "summary": {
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
        },
    }


def _stage_bundle(
    repository: Path,
    report: dict[str, Any] | None = None,
    *,
    raw_report: bytes | None = None,
    evidence_extra_change: bool = False,
) -> None:
    if (report is None) == (raw_report is None):
        raise AssertionError("provide exactly one report representation")
    report_path = repository / REPORT
    report_path.parent.mkdir(parents=True, exist_ok=True)
    if raw_report is None:
        raw_report = (
            json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n"
        ).encode("utf-8")
    report_path.write_bytes(raw_report)
    _git(repository, "add", "--", REPORT.as_posix())
    if evidence_extra_change:
        _write(repository, "notes.txt", "evidence note\n")
        _git(repository, "add", "--", "notes.txt")

    manifest_path = repository / MANIFEST
    atomic_write(manifest_path, build(manifest_path, root=repository))
    _git(repository, "add", "--", MANIFEST.as_posix())


def _commit_evidence(repository: Path) -> str:
    _git(repository, "commit", "--quiet", "-m", "evidence")
    return _revision(repository)


def test_two_phase_success_and_machine_json(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert evidence_module.DEFAULT_REPORT == REPORT
    assert evidence_module.HISTORICAL_V7_REPORT == HISTORICAL_V7_REPORT
    repository, source_revision = _init_repository(tmp_path)
    _stage_bundle(repository, _report(repository, source_revision))

    index_result = verify_evidence_bundle(root=repository, phase="index")
    assert index_result.source_revision == source_revision
    assert index_result.evidence_revision == source_revision
    assert index_result.source_files_verified == len(SOURCE_PATHS)
    assert index_result.checksum_files_verified == 5

    return_code = main(["--root", str(repository), "--phase", "index"])
    machine_payload = json.loads(capsys.readouterr().out)
    assert return_code == 0
    assert machine_payload["ok"] is True
    assert machine_payload["phase"] == "index"
    assert machine_payload["source_revision"] == source_revision

    evidence_revision = _commit_evidence(repository)
    committed_result = verify_evidence_bundle(root=repository, phase="committed")
    assert committed_result.evidence_revision == evidence_revision
    assert committed_result.source_revision == source_revision
    assert committed_result.checksum_files_verified == 5


def test_rejects_stale_report_revision(tmp_path: Path) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(
        repository,
        source_revision,
        report_revision="0" * len(source_revision),
    )
    _stage_bundle(repository, report)

    with pytest.raises(EvidenceVerificationError, match="report Git revision"):
        verify_evidence_bundle(root=repository, phase="index")


def test_rejects_manifest_that_is_not_staged(tmp_path: Path) -> None:
    repository, source_revision = _init_repository(tmp_path)
    _stage_bundle(repository, _report(repository, source_revision))
    _git(repository, "reset", "--quiet", "HEAD", "--", MANIFEST.as_posix())

    with pytest.raises(EvidenceVerificationError, match="staged evidence diff"):
        verify_evidence_bundle(root=repository, phase="index")


def test_bad_manifest_fails_checksum_verification(tmp_path: Path) -> None:
    repository, source_revision = _init_repository(tmp_path)
    _stage_bundle(repository, _report(repository, source_revision))
    manifest_path = repository / MANIFEST
    with manifest_path.open("ab") as handle:
        handle.write(b"not a checksum record\n")
    _git(repository, "add", "--", MANIFEST.as_posix())

    with pytest.raises(EvidenceVerificationError, match="checksum verification failed"):
        verify_evidence_bundle(root=repository, phase="index")


def test_committed_phase_rejects_post_commit_dirty_state(tmp_path: Path) -> None:
    repository, source_revision = _init_repository(tmp_path)
    _stage_bundle(repository, _report(repository, source_revision))
    _commit_evidence(repository)
    _write(repository, "scratch.txt", "not evidence\n")

    with pytest.raises(EvidenceVerificationError, match="unstaged or untracked"):
        verify_evidence_bundle(root=repository, phase="committed")


def test_committed_phase_rejects_third_file_in_evidence_commit(
    tmp_path: Path,
) -> None:
    repository, source_revision = _init_repository(tmp_path, include_notes=True)
    _stage_bundle(
        repository,
        _report(repository, source_revision),
        evidence_extra_change=True,
    )
    _commit_evidence(repository)

    with pytest.raises(EvidenceVerificationError, match="evidence commit diff"):
        verify_evidence_bundle(root=repository, phase="committed")


@pytest.mark.parametrize(
    "raw_report, expected_message",
    [
        (
            b'{"provenance":{},"provenance":{}}\n',
            "duplicate JSON key",
        ),
        (
            b'{"value":NaN}\n',
            "non-finite JSON constant",
        ),
    ],
)
def test_report_parser_rejects_non_strict_json(
    tmp_path: Path,
    raw_report: bytes,
    expected_message: str,
) -> None:
    repository, _ = _init_repository(tmp_path)
    _stage_bundle(repository, raw_report=raw_report)

    with pytest.raises(EvidenceVerificationError, match=expected_message):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize("mutation", ["missing", "bad_digest"])
def test_rejects_source_hash_key_or_digest_mismatch(
    tmp_path: Path,
    mutation: str,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    hashes = _source_hashes(repository, source_revision)
    if mutation == "missing":
        del hashes["src/model.py"]
        expected = "key set"
    else:
        hashes["src/model.py"] = "f" * 64
        expected = "source digest"
    _stage_bundle(
        repository,
        _report(repository, source_revision, source_hashes=hashes),
    )

    with pytest.raises(EvidenceVerificationError, match=expected):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize(
    "report_overrides",
    [
        {"required": False},
        {"passed": False},
        {"criteria": {"working_tree_clean": False}},
    ],
)
def test_rejects_false_formal_evidence_preconditions(
    tmp_path: Path,
    report_overrides: dict[str, Any],
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    _stage_bundle(
        repository,
        _report(repository, source_revision, **report_overrides),
    )

    with pytest.raises(EvidenceVerificationError, match="evidence precondition"):
        verify_evidence_bundle(root=repository, phase="index")


def test_rejects_stale_execution_snapshot_revision(tmp_path: Path) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    report["provenance"]["execution_snapshot"]["post"]["git"]["revision"] = (
        "0" * len(source_revision)
    )
    _stage_bundle(repository, report)

    with pytest.raises(EvidenceVerificationError, match="snapshot post Git revision"):
        verify_evidence_bundle(root=repository, phase="index")


def test_rejects_execution_snapshot_source_hash_drift(tmp_path: Path) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    report["provenance"]["execution_snapshot"]["post"]["source_sha256"][
        "src/model.py"
    ] = "f" * 64
    _stage_bundle(repository, report)

    with pytest.raises(EvidenceVerificationError, match="source hashes are not identical"):
        verify_evidence_bundle(root=repository, phase="index")


def test_rejects_nonisolated_execution_snapshot(tmp_path: Path) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    report["provenance"]["execution_snapshot"]["post"]["git"][
        "isolated_linked_worktree"
    ] = False
    _stage_bundle(repository, report)

    with pytest.raises(EvidenceVerificationError, match="isolated linked worktree"):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize(
    "variable",
    [
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_REPLACE_REF_BASE",
        "GIT_CONFIG_COUNT",
        "GIT_SHALLOW_FILE",
        "GIT_TRACE",
        "GIT_CONFIG_GLOBAL",
        "GIT_NO_REPLACE_OBJECTS",
    ],
)
def test_rejects_dangerous_git_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    _stage_bundle(repository, _report(repository, source_revision))
    monkeypatch.setenv(variable, "attacker-controlled")

    with pytest.raises(EvidenceVerificationError, match="Git environment overrides"):
        verify_evidence_bundle(root=repository, phase="index")


def test_rejects_provenance_only_report(tmp_path: Path) -> None:
    repository, _ = _init_repository(tmp_path)
    _stage_bundle(repository, raw_report=b'{"provenance":{}}\n')

    with pytest.raises(EvidenceVerificationError, match="top-level schema mismatch"):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize(
    ("mutation", "expected_message"),
    [
        ("missing_check", "registry or order"),
        ("duplicate_check", "duplicate report check ID"),
        ("failed_required_check", "did not pass as implemented"),
        ("non_boolean_criterion", "must be boolean true"),
        (
            "forged_blocked_scope",
            "sole nonrequired BLOCKED check",
        ),
        ("forged_summary", "summary does not equal"),
    ],
)
def test_rejects_forged_complete_report(
    tmp_path: Path,
    mutation: str,
    expected_message: str,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    if mutation == "missing_check":
        report["checks"].pop(0)
    elif mutation == "duplicate_check":
        report["checks"].append(copy.deepcopy(report["checks"][0]))
    elif mutation == "failed_required_check":
        report["checks"][0]["status"] = "FAIL"
    elif mutation == "non_boolean_criterion":
        report["checks"][0]["criterion_results"]["fixture_criterion"] = 1
    elif mutation == "forged_blocked_scope":
        report["checks"][-1]["reason"] = (
            "integrated software is still disconnected and awaits formal replay"
        )
    else:
        report["summary"]["required_checks_passed"] -= 1
    _stage_bundle(repository, report)

    with pytest.raises(EvidenceVerificationError, match=expected_message):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize(
    "field",
    ["status_counts.FAIL", "status_counts.ERROR", "exit_code"],
)
def test_rejects_boolean_summary_counts_and_exit_code(
    tmp_path: Path,
    field: str,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    if field == "exit_code":
        report["summary"]["exit_code"] = False
    else:
        count_name = field.rsplit(".", 1)[1]
        report["summary"]["status_counts"][count_name] = False
    _stage_bundle(repository, report)

    with pytest.raises(EvidenceVerificationError, match="non-negative integer"):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize(
    "mutation",
    [
        "nested_arm_error_status",
        "nested_arm_hard_constraint",
        "nested_arm_boundary_incomplete",
        "nested_arm_cycle_witness",
        "nested_arm_definition",
        "nested_analysis_contract",
        "nested_arm_manifest",
        "nested_claim_boundary_true",
        "nested_retained_count",
        "nested_failed_count",
        "nested_error_count_bool",
        "nested_failed_count_bool",
        "nested_case_status",
        "outer_integrated_metric_count",
        "outer_error_count_bool",
        "outer_max_hard_count_bool",
        "nested_report_content_digest",
        "nested_schema_extra_field",
    ],
)
def test_rejects_tampered_integrated_v8_nested_evidence(
    tmp_path: Path,
    mutation: str,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    integrated = next(
        check
        for check in report["checks"]
        if check["check_id"] == evidence_module.INTEGRATED_V8_CHECK_ID
    )
    nested = integrated["integrated_report"]
    if mutation == "nested_arm_error_status":
        nested["arms"][0]["execution_status"] = "ERROR"
    elif mutation == "nested_arm_hard_constraint":
        nested["arms"][0]["hard_constraint_counts"][
            "negative_flow_count"
        ] = 1
    elif mutation == "nested_arm_boundary_incomplete":
        nested["arms"][0]["full_boundary_records"].pop()
    elif mutation == "nested_arm_cycle_witness":
        nested["arms"][0][
            "horizon_union_positive_movement_graph_has_cycle"
        ] = True
        nested["arms"][0]["positive_capacity_cycle_event_steps"] = [0, 0]
    elif mutation == "nested_arm_definition":
        nested["arms"][0]["definition_sha256"] = "f" * 64
        manifest_payload = {
            "arms": [
                {
                    "arm_id": arm["arm_id"],
                    "definition_sha256": arm["definition_sha256"],
                }
                for arm in nested["arms"]
            ]
        }
        forged_manifest = hashlib.sha256(
            json.dumps(
                manifest_payload,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            ).encode("utf-8")
        ).hexdigest()
        nested["arm_definition_manifest_sha256"] = forged_manifest
        integrated["metrics"][
            "arm_definition_manifest_sha256"
        ] = forged_manifest
    elif mutation == "nested_analysis_contract":
        nested["analysis_contract_sha256"] = "f" * 64
        for arm in nested["arms"]:
            arm["analysis_contract_sha256"] = "f" * 64
        integrated["metrics"]["analysis_contract_sha256"] = "f" * 64
    elif mutation == "nested_arm_manifest":
        nested["arm_definition_manifest_sha256"] = "f" * 64
        integrated["metrics"]["arm_definition_manifest_sha256"] = "f" * 64
    elif mutation == "nested_claim_boundary_true":
        nested["empirical_cascade_claim_supported"] = True
    elif mutation == "nested_retained_count":
        nested["retained_arm_count"] = 27
    elif mutation == "nested_failed_count":
        nested["failed_arm_count"] = 1
    elif mutation == "nested_error_count_bool":
        nested["error_arm_count"] = False
    elif mutation == "nested_failed_count_bool":
        nested["failed_arm_count"] = False
    elif mutation == "nested_case_status":
        nested["case_assessments"][0]["status"] = "FAIL"
    elif mutation == "outer_integrated_metric_count":
        integrated["metrics"]["passing_arm_count"] = 27
    elif mutation == "outer_error_count_bool":
        integrated["metrics"]["error_arm_count"] = False
    elif mutation == "outer_max_hard_count_bool":
        integrated["metrics"]["maximum_hard_constraint_count"] = False
    elif mutation == "nested_report_content_digest":
        nested["report_content_sha256"] = "0" * 64
    else:
        nested["attacker_defined"] = "forged"

    if mutation not in {
        "outer_integrated_metric_count",
        "outer_error_count_bool",
        "outer_max_hard_count_bool",
        "nested_report_content_digest",
    }:
        _seal_integrated_v8_report(nested)
    _stage_bundle(repository, report)
    with pytest.raises(EvidenceVerificationError, match="integrated v8"):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize(
    "generated_at",
    (
        "not-a-timeZ",
        "2026-02-30T00:00:00Z",
        "2026-08-26T00:00:00.000000Z",
        "2026-08-26T00:00:00+00:00Z",
    ),
)
def test_rejects_noncanonical_generated_timestamp(
    tmp_path: Path,
    generated_at: str,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    report["generated_at_utc"] = generated_at
    _stage_bundle(repository, report)

    with pytest.raises(EvidenceVerificationError, match="canonical UTC timestamp"):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize(
    ("phase", "offset_seconds"),
    [
        ("index", -1),
        ("index", 60),
        ("committed", -1),
        ("committed", 60),
    ],
)
def test_rejects_report_generation_outside_raw_commit_timeline(
    tmp_path: Path,
    phase: str,
    offset_seconds: int,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    source_epoch = _raw_committer_epoch(repository, source_revision)
    report["generated_at_utc"] = _canonical_utc_from_epoch(
        source_epoch + offset_seconds
    )
    _stage_bundle(repository, report)
    if phase == "committed":
        _commit_evidence(repository)

    with pytest.raises(EvidenceVerificationError, match="chronology"):
        verify_evidence_bundle(root=repository, phase=phase)  # type: ignore[arg-type]


def test_rejects_exponent_overflow_to_infinity(tmp_path: Path) -> None:
    repository, source_revision = _init_repository(tmp_path)
    payload = json.dumps(
        _report(repository, source_revision),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    payload = payload.replace(
        b'"fixture_metric":1',
        b'"fixture_metric":1e9999',
        1,
    )
    _stage_bundle(repository, raw_report=payload)

    with pytest.raises(EvidenceVerificationError, match="non-finite number"):
        verify_evidence_bundle(root=repository, phase="index")


def test_rejects_v8_report_preexisting_in_source(tmp_path: Path) -> None:
    repository, _ = _init_repository(tmp_path)
    _write(repository, REPORT.as_posix(), "source placeholder\n")
    _git(repository, "add", "--", REPORT.as_posix())
    _replace_source_commit(repository, "preexisting v8 report")
    source_revision = _revision(repository)
    _stage_bundle(repository, _report(repository, source_revision))

    with pytest.raises(
        EvidenceVerificationError,
        match="already exists in the source revision",
    ):
        verify_evidence_bundle(root=repository, phase="index")


def test_rejects_source_without_historical_manifest(tmp_path: Path) -> None:
    repository, _ = _init_repository(tmp_path)
    _git(repository, "rm", "--quiet", "--", MANIFEST.as_posix())
    _replace_source_commit(repository, "delete historical manifest")
    source_revision = _revision(repository)
    _stage_bundle(repository, _report(repository, source_revision))

    with pytest.raises(
        EvidenceVerificationError,
        match="accepted v7 report and checksum-manifest",
    ):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize("mutation", ["tampered", "deleted", "executable"])
def test_rejects_unsealed_historical_v7_report_in_source(
    tmp_path: Path,
    mutation: str,
) -> None:
    repository, _ = _init_repository(tmp_path)
    if mutation == "tampered":
        _write(
            repository,
            HISTORICAL_V7_REPORT.as_posix(),
            "attacker-controlled historical report\n",
        )
        _git(repository, "add", "--", HISTORICAL_V7_REPORT.as_posix())
    elif mutation == "deleted":
        _git(
            repository,
            "rm",
            "--quiet",
            "--",
            HISTORICAL_V7_REPORT.as_posix(),
        )
    else:
        object_id = _git(
            repository,
            "rev-parse",
            f":{HISTORICAL_V7_REPORT.as_posix()}",
        ).decode("ascii").strip()
        _git(
            repository,
            "update-index",
            "--cacheinfo",
            f"100755,{object_id},{HISTORICAL_V7_REPORT.as_posix()}",
        )
    _replace_source_commit(repository, "unseal historical v7")
    source_revision = _revision(repository)
    _stage_bundle(repository, _report(repository, source_revision))

    with pytest.raises(
        EvidenceVerificationError,
        match="accepted v7 report and checksum-manifest",
    ):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize("phase", ["index", "committed"])
def test_rejects_replaced_historical_manifest_in_source(
    tmp_path: Path,
    phase: str,
) -> None:
    repository, _ = _init_repository(tmp_path)
    _write(repository, MANIFEST.as_posix(), "attacker-controlled manifest\n")
    _git(repository, "add", "--", MANIFEST.as_posix())
    source_revision = _replace_source_commit(
        repository,
        "replace historical manifest",
    )
    _stage_bundle(repository, _report(repository, source_revision))
    if phase == "committed":
        _commit_evidence(repository)

    with pytest.raises(
        EvidenceVerificationError,
        match="accepted v7 report and checksum-manifest",
    ):
        verify_evidence_bundle(root=repository, phase=phase)  # type: ignore[arg-type]


@pytest.mark.parametrize("phase", ["index", "committed"])
def test_rejects_source_that_is_not_direct_child_of_accepted_v7(
    tmp_path: Path,
    phase: str,
) -> None:
    repository, _ = _init_repository(tmp_path)
    _git(repository, "commit", "--quiet", "--allow-empty", "-m", "extra source")
    source_revision = _revision(repository)
    _stage_bundle(repository, _report(repository, source_revision))
    if phase == "committed":
        _commit_evidence(repository)

    with pytest.raises(EvidenceVerificationError, match="directly descend"):
        verify_evidence_bundle(root=repository, phase=phase)  # type: ignore[arg-type]


@pytest.mark.parametrize("artifact", [REPORT, MANIFEST])
def test_rejects_executable_evidence_blob(
    tmp_path: Path,
    artifact: Path,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    _stage_bundle(repository, _report(repository, source_revision))
    object_id = _git(
        repository,
        "rev-parse",
        f":{artifact.as_posix()}",
    ).decode("ascii").strip()
    _git(
        repository,
        "update-index",
        "--add",
        "--cacheinfo",
        f"100755,{object_id},{artifact.as_posix()}",
    )

    with pytest.raises(EvidenceVerificationError, match="mode 100644"):
        verify_evidence_bundle(root=repository, phase="index")


def test_graft_cannot_hide_raw_merge_parent(tmp_path: Path) -> None:
    repository, source_revision = _init_repository(tmp_path)
    branch = _git(
        repository,
        "symbolic-ref",
        "--short",
        "HEAD",
    ).decode("utf-8").strip()
    _git(repository, "checkout", "--quiet", "-b", "side")
    _git(repository, "commit", "--quiet", "--allow-empty", "-m", "side")
    side_revision = _revision(repository)
    _git(repository, "checkout", "--quiet", branch)
    _stage_bundle(repository, _report(repository, source_revision))
    tree = _git(repository, "write-tree").decode("ascii").strip()
    merge = _git(
        repository,
        "commit-tree",
        tree,
        "-p",
        source_revision,
        "-p",
        side_revision,
        "-m",
        "merge evidence",
    ).decode("ascii").strip()
    _git(repository, "update-ref", "HEAD", merge)
    _write(repository, ".git/info/grafts", f"{merge} {source_revision}\n")

    with pytest.raises(EvidenceVerificationError, match="exactly one raw parent"):
        verify_evidence_bundle(root=repository, phase="committed")


def test_worktree_report_swap_is_not_parsed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    _stage_bundle(repository, _report(repository, source_revision))
    original = evidence_module._verify_checksums_for_evidence

    def verify_then_swap(*args: Any, **kwargs: Any) -> Any:
        result = original(*args, **kwargs)
        (repository / REPORT).write_bytes(b"{attacker-controlled")
        return result

    monkeypatch.setattr(
        evidence_module,
        "_verify_checksums_for_evidence",
        verify_then_swap,
    )
    with pytest.raises(
        EvidenceVerificationError,
        match="unstaged or untracked|changed during verification",
    ) as caught:
        verify_evidence_bundle(root=repository, phase="index")
    assert "strict JSON" not in str(caught.value)
    assert "top-level schema" not in str(caught.value)


@pytest.mark.parametrize("relative", ["src/hidden.pyc", "scripts/hidden.py"])
def test_code_root_guard_rejects_ignored_import_artifact(
    tmp_path: Path,
    relative: str,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    _write(repository, ".git/info/exclude", f"/{relative}\n")
    _write(repository, relative, "attacker controlled\n")

    with pytest.raises(EvidenceVerificationError, match="attested source tree"):
        evidence_module._code_roots_are_pristine(repository, source_revision)


def test_code_root_guard_rejects_assume_unchanged_byte_drift(
    tmp_path: Path,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    _git(repository, "update-index", "--assume-unchanged", "src/model.py")
    _write(repository, "src/model.py", "VALUE = 'attacker controlled'\n")

    with pytest.raises(EvidenceVerificationError, match="attested source tree"):
        evidence_module._code_roots_are_pristine(repository, source_revision)


def test_real_replay_executes_materialized_attested_runner(
    tmp_path: Path,
) -> None:
    repository, initial_revision = _init_repository(tmp_path)
    report = _report(repository, initial_revision)
    runner_payload = (
        "SOURCE_PATHS = (\n"
        "    'scripts/run_t0_t1_verification.py',\n"
        "    'src/model.py',\n"
        ")\n"
        "import json\n"
        f"REPORT = {report!r}\n"
        "print(json.dumps(REPORT, allow_nan=False))\n"
    )
    _write(repository, "scripts/run_t0_t1_verification.py", runner_payload)
    _git(repository, "add", "scripts/run_t0_t1_verification.py")
    _git(repository, "commit", "-m", "executable attested replay runner")
    source_revision = _revision(repository)

    REAL_REPLAY_REPORT(
        repository,
        report,
        source_revision=source_revision,
    )


def _mock_attested_runner_replay(
    monkeypatch: pytest.MonkeyPatch,
    replay: dict[str, Any],
    *,
    stderr: bytes = b"",
) -> None:
    monkeypatch.setattr(
        evidence_module,
        "_runner_source_paths",
        lambda *_args, **_kwargs: SOURCE_PATHS,
    )
    monkeypatch.setattr(
        evidence_module,
        "_code_roots_are_pristine",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        evidence_module,
        "_declared_sources_are_pristine",
        lambda *_args, **_kwargs: None,
    )
    real_subprocess_run = subprocess.run

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        if Path(command[0]).resolve() == evidence_module._resolved_git_executable():
            return real_subprocess_run(command, **kwargs)
        assert command[1:5] == ["-I", "-B", "-X", "utf8"]
        assert kwargs.get("timeout") == 600.0
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(replay, allow_nan=False).encode("utf-8"),
            stderr=stderr,
        )

    monkeypatch.setattr(evidence_module.subprocess, "run", fake_run)


@pytest.mark.parametrize("replay_metric", [2, True])
def test_real_replay_rejects_check_mismatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    replay_metric: int | bool,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    replay = copy.deepcopy(report)
    replay["checks"][0]["metrics"]["fixture_metric"] = replay_metric
    _mock_attested_runner_replay(monkeypatch, replay)
    with pytest.raises(
        EvidenceVerificationError,
        match="differs in report field 'checks'",
    ):
        REAL_REPLAY_REPORT(
            repository,
            report,
            source_revision=source_revision,
        )


def test_real_replay_rejects_nested_integrated_result_mismatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    replay = copy.deepcopy(report)
    integrated = next(
        check
        for check in replay["checks"]
        if check["check_id"] == evidence_module.INTEGRATED_V8_CHECK_ID
    )
    nested = integrated["integrated_report"]
    nested["arms"][0]["endpoint"]["value_model_mass_units"] = 2.0
    _seal_integrated_v8_report(nested)
    _mock_attested_runner_replay(monkeypatch, replay)

    with pytest.raises(
        EvidenceVerificationError,
        match="differs in report field 'checks'",
    ):
        REAL_REPLAY_REPORT(
            repository,
            report,
            source_revision=source_revision,
        )


def test_real_replay_rejects_stable_provenance_mismatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    replay = copy.deepcopy(report)
    report["provenance"]["python_version"] = "attacker-forged-version"
    _mock_attested_runner_replay(monkeypatch, replay)

    with pytest.raises(EvidenceVerificationError, match="stable provenance"):
        REAL_REPLAY_REPORT(
            repository,
            report,
            source_revision=source_revision,
        )


def test_real_replay_rejects_successful_process_stderr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    _mock_attested_runner_replay(
        monkeypatch,
        copy.deepcopy(report),
        stderr=b"unexpected numerical warning\n",
    )

    with pytest.raises(EvidenceVerificationError, match="unexpected stderr"):
        REAL_REPLAY_REPORT(
            repository,
            report,
            source_revision=source_revision,
        )


@pytest.mark.parametrize(
    "mutation",
    ["missing_field", "extra_field", "boolean_seed"],
)
def test_rejects_noncanonical_provenance_schema(
    tmp_path: Path,
    mutation: str,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    if mutation == "missing_field":
        del report["provenance"]["platform"]
    elif mutation == "extra_field":
        report["provenance"]["attacker_defined"] = "forged"
    else:
        report["provenance"]["determinism"]["random_seeds"][
            "T1_CYCLIC_NETWORK_MASS"
        ] = True
    _stage_bundle(repository, report)

    with pytest.raises(
        EvidenceVerificationError,
        match="report provenance|random seed",
    ):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize(
    "mutation",
    ["missing_field", "true_boundary", "extra_field", "post_only_extra"],
)
def test_rejects_noncanonical_git_provenance_schema(
    tmp_path: Path,
    mutation: str,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    git_records = [
        report["provenance"]["git"],
        report["provenance"]["execution_snapshot"]["pre"]["git"],
        report["provenance"]["execution_snapshot"]["post"]["git"],
    ]
    if mutation == "missing_field":
        for record in git_records:
            del record["provenance_is_a_numerical_check_criterion"]
    elif mutation == "true_boundary":
        for record in git_records:
            record["provenance_is_a_numerical_check_criterion"] = True
    elif mutation == "extra_field":
        for record in git_records:
            record["attacker_defined"] = "forged"
    else:
        git_records[-1]["attacker_defined"] = "forged"
    _stage_bundle(repository, report)

    with pytest.raises(
        EvidenceVerificationError,
        match="Git provenance|numerical check",
    ):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize(
    "mutation",
    ["missing_field", "wrong_head", "boolean_count", "wrong_roots"],
)
def test_rejects_incomplete_or_forged_import_scan(
    tmp_path: Path,
    mutation: str,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    scan = report["provenance"]["execution_snapshot"]["post"]["git"][
        "python_execution_guard"
    ]["import_artifact_scan"]
    if mutation == "missing_field":
        del scan["worktree_bytes_match_head"]
    elif mutation == "wrong_head":
        scan["head_revision"] = "0" * len(source_revision)
    elif mutation == "boolean_count":
        scan["head_tree_file_count"] = True
    else:
        scan["roots"] = ["src", "scripts"]
    _stage_bundle(repository, report)

    with pytest.raises(EvidenceVerificationError, match="import scan"):
        verify_evidence_bundle(root=repository, phase="index")


@pytest.mark.parametrize("mutation", ["missing", "extra"])
def test_rejects_noncanonical_evidence_criterion_registry(
    tmp_path: Path,
    mutation: str,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    criteria = dict(report["provenance"]["evidence_preconditions"]["criteria"])
    if mutation == "missing":
        criteria.pop("pre_git_revision_recorded")
    else:
        criteria["attacker_defined"] = True
    report["provenance"]["evidence_preconditions"]["criteria"] = dict(criteria)
    report["provenance"]["execution_snapshot"]["criteria"] = dict(criteria)
    _stage_bundle(repository, report)

    with pytest.raises(EvidenceVerificationError, match="criterion registry"):
        verify_evidence_bundle(root=repository, phase="index")


def test_rejects_non_detached_post_snapshot(tmp_path: Path) -> None:
    repository, source_revision = _init_repository(tmp_path)
    report = _report(repository, source_revision)
    report["provenance"]["execution_snapshot"]["post"]["git"]["detached_head"] = False
    _stage_bundle(repository, report)

    with pytest.raises(EvidenceVerificationError, match="detached HEAD"):
        verify_evidence_bundle(root=repository, phase="index")


def test_formal_git_read_rejects_success_with_stderr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def emit_warning(command: list[str], **_: Any) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=b"",
            stderr=b"warning: incomplete filesystem traversal\n",
        )

    monkeypatch.setattr(evidence_module.subprocess, "run", emit_warning)
    with pytest.raises(EvidenceVerificationError, match="unexpected stderr"):
        evidence_module._git(tmp_path, "status", "--porcelain=v1")


def test_formal_git_commands_use_absolute_hardened_executable_and_no_ext_diff(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, source_revision = _init_repository(tmp_path)
    _stage_bundle(repository, _report(repository, source_revision))
    real_run = subprocess.run
    observed: list[list[str]] = []

    def capture(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        observed.append(command)
        return real_run(command, **kwargs)

    monkeypatch.setattr(evidence_module.subprocess, "run", capture)
    verify_evidence_bundle(root=repository, phase="index")

    git_executable = evidence_module._resolved_git_executable()
    git_commands = [
        command
        for command in observed
        if Path(command[0]).resolve() == git_executable
    ]
    assert git_commands
    assert all(Path(command[0]).is_absolute() for command in git_commands)
    assert all(
        command[1:5]
        == [
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.untrackedCache=false",
        ]
        for command in git_commands
    )
    for command in git_commands:
        if any(argument in {"diff", "diff-tree"} for argument in command[1:]):
            assert "--no-ext-diff" in command
