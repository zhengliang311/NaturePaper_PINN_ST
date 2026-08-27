import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import scripts.run_t0_t1_verification as runner_module
import scripts.verify_t0_t1_evidence as evidence_module
import cascade_pinn.verification.t1_urban_junction as urban_verification
from scripts.run_t0_t1_verification import (
    _evidence_execution_snapshot,
    _evidence_preconditions,
    _execute_check,
    build_verification_report,
)


ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "scripts" / "run_t0_t1_verification.py"


@pytest.fixture(scope="module")
def report() -> dict:
    return build_verification_report(generated_at_utc="2026-08-25T00:00:00Z")


def checks_by_id(report: dict) -> dict[str, dict]:
    return {check["check_id"]: check for check in report["checks"]}


def test_report_covers_required_t0_t1_contracts(report: dict) -> None:
    checks = checks_by_id(report)
    assert set(checks) == {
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
        "T1_URBAN_JUNCTION_INTEGRATED_FALSIFICATION",
    }
    required = [check for check in checks.values() if check["required_for_implemented_scope"]]
    assert len(required) == 17
    assert all(check["implemented"] is True for check in required)
    assert all(check["status"] == "PASS" for check in required)
    assert report["summary"]["implemented_scope_passed"] is True
    assert report["summary"]["verification_status"] == "PASSED_WITH_BLOCKED_SCOPE"
    assert report["summary"]["exit_code"] == 0
    assert report["schema_version"] == "1.8.0"
    assert report["runner_version"] == "1.8.0"
    assert report["report_id"] == "T0-T1-SOFTWARE-VERIFICATION-v8"
    assert runner_module.DEFAULT_OUTPUT == (
        ROOT
        / "reports"
        / "verification"
        / "t0_t1_software_verification_v8.json"
    )


def test_v8_development_integration_exists_but_calibrated_campaign_is_blocked(
    report: dict,
) -> None:
    partial = checks_by_id(report)["T1_STANDALONE_PARTIAL_FIFO_SEMANTICS"]
    assert partial["status"] == "PASS"
    assert partial["implemented"] is True
    assert partial["required_for_implemented_scope"] is True
    assert partial["network_integration"] == (
        "IMPLEMENTED_DEVELOPMENT_V8_AWAITING_FORMAL_REPLAY"
    )
    signals = checks_by_id(report)["T1_STANDALONE_SIGNAL_STATE_MACHINE"]
    assert signals["status"] == "PASS"
    assert signals["implemented"] is True
    assert signals["required_for_implemented_scope"] is True
    assert signals["network_control_integration"] == (
        "IMPLEMENTED_DEVELOPMENT_V8_AWAITING_FORMAL_REPLAY"
    )
    integrated = checks_by_id(report)[
        "T1_URBAN_JUNCTION_INTEGRATED_SOFTWARE_FALSIFICATION_V8"
    ]
    assert integrated["status"] == "PASS"
    assert integrated["implemented"] is True
    assert integrated["required_for_implemented_scope"] is True
    assert integrated["failed_criteria"] == []
    assert all(integrated["criterion_results"].values())
    assert integrated["evidence_identity"] == {
        "nested_report_self_claims_formal_replay": False,
        "formal_identity_source": (
            "outer_repository_two_commit_evidence_protocol"
        ),
    }
    nested = integrated["integrated_report"]
    assert nested["report_schema_version"] == "0.8.1"
    assert nested["formal_replay_claimed"] is False
    assert nested["specification_sha256"] == runner_module.FROZEN_V8_SPEC_SHA256
    assert nested["analysis_contract_sha256"] == (
        runner_module.FROZEN_V8_ANALYSIS_CONTRACT_SHA256
    )
    assert nested["arm_definition_manifest_sha256"] == (
        runner_module.INTEGRATED_V8_ARM_DEFINITION_MANIFEST_SHA256
    )
    content_without_digest = {
        key: value
        for key, value in nested.items()
        if key != "report_content_sha256"
    }
    assert nested["report_content_sha256"] == hashlib.sha256(
        json.dumps(
            content_without_digest,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()
    assert nested["scheduled_arm_count"] == 28
    assert nested["retained_arm_count"] == 28
    assert nested["error_arm_count"] == 0
    assert nested["failed_arm_count"] == 0
    assert nested["execution_integrity_status"] == "PASS"
    assert nested["scientific_falsification_status"] == "PASS"
    assert len(nested["arms"]) == 28
    assert all(arm["execution_status"] == "PASS" for arm in nested["arms"])
    assert all(
        arm["specification_sha256"] == runner_module.FROZEN_V8_SPEC_SHA256
        and arm["analysis_contract_sha256"]
        == runner_module.FROZEN_V8_ANALYSIS_CONTRACT_SHA256
        and arm["positive_movement_cycle_definition"]
        == runner_module.INTEGRATED_V8_CYCLE_DEFINITION
        for arm in nested["arms"]
    )
    assert all(
        "positive_movement_graph_has_cycle" not in arm
        for arm in nested["arms"]
    )
    for arm in nested["arms"]:
        steps = arm["coordinates"]["steps"]
        event_steps = arm["positive_capacity_cycle_event_steps"]
        assert event_steps == sorted(set(event_steps))
        assert all(0 <= step < steps for step in event_steps)
        if event_steps:
            assert (
                arm["horizon_union_positive_movement_graph_has_cycle"]
                is True
            )
    assert sum(
        len(arm["full_boundary_records"]) for arm in nested["arms"]
    ) == 2814
    assert integrated["metrics"]["analysis_contract_sha256"] == (
        nested["analysis_contract_sha256"]
    )
    assert integrated["metrics"]["arm_definition_manifest_sha256"] == (
        nested["arm_definition_manifest_sha256"]
    )
    assert [item["status"] for item in nested["case_assessments"]] == [
        "PASS",
        "PASS",
        "PASS",
    ]
    assert nested["network_domain"] == "road_transportation_network_only"
    assert nested["time_basis"] == "model_time_units"
    assert nested["seconds_per_model_time_unit"] is None
    assert nested["duration_minutes"] is None
    assert nested["physical_calibration_status"] == "BLOCKED"
    assert nested["empirical_cascade_claim_supported"] is False
    assert nested["causal_intervention_claim_supported"] is False
    assert nested["field_control_claim_supported"] is False
    assert nested["nature_or_subjournal_readiness_claim_supported"] is False

    blocked = checks_by_id(report)["T1_URBAN_JUNCTION_INTEGRATED_FALSIFICATION"]
    assert blocked["status"] == "BLOCKED"
    assert blocked["implemented"] is False
    assert blocked["required_for_implemented_scope"] is False
    assert blocked["requirement"] == (
        "calibrated physical and empirical urban-road-network campaign"
    )
    assert set(blocked) == {
        "check_id",
        "required_for_implemented_scope",
        "status",
        "requirement",
        "contract_source",
        "implemented",
        "reason",
        "gate_effect",
        "unblock_requires",
    }
    assert "not yet connected" not in blocked["reason"]
    assert "formal repository replay" not in blocked["reason"]
    assert "separate required PASS check" in blocked["reason"]
    assert "integrated_software_model_falsification_v8" not in blocked
    assert len(blocked["unblock_requires"]) == 3
    assert all(
        "formal repository replay" not in requirement
        for requirement in blocked["unblock_requires"]
    )
    assert "Do not claim" in blocked["gate_effect"]
    assert report["coverage"]["t1_not_implemented"] == {
        "calibrated_empirical_real_city_campaign": {
            "status": "BLOCKED",
            "claim_allowed": False,
        }
    }
    assert report["coverage"]["t1_implemented"][-1] == (
        "integrated_road_network_software_model_falsification_v8"
    )
    assert report["summary"]["status_counts"] == {
        "PASS": 17,
        "FAIL": 0,
        "ERROR": 0,
        "BLOCKED": 1,
    }


def test_resealed_nested_mass_mutation_fails_before_formal_replay(
    report: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integrated = copy.deepcopy(
        checks_by_id(report)[
            "T1_URBAN_JUNCTION_INTEGRATED_SOFTWARE_FALSIFICATION_V8"
        ]
    )
    nested = integrated["integrated_report"]
    nested["arms"][0]["mass_closure"]["final_mass"] = 999.0
    content = {
        key: value
        for key, value in nested.items()
        if key != "report_content_sha256"
    }
    nested["report_content_sha256"] = hashlib.sha256(
        json.dumps(
            content,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()

    with pytest.raises(
        evidence_module.EvidenceVerificationError,
        match="public semantic validator rejected",
    ):
        evidence_module._verify_integrated_v8_check(integrated)

    monkeypatch.setattr(
        runner_module,
        "run_t1_integrated_v8_falsification",
        lambda: nested,
    )
    runner_result = _execute_check(
        runner_module.INTEGRATED_V8_CHECK_ID,
        runner_module._integrated_v8_falsification_check,
    )
    assert runner_result["status"] == "ERROR"
    assert runner_result["error_type"] == "RuntimeError"
    assert "public semantic validator rejected" in runner_result["error_message"]


def test_v8_development_record_is_frozen_but_not_formal_or_physical() -> None:
    record = urban_verification.integrated_software_model_falsification_v8_record()

    assert record["status"] == (
        "IMPLEMENTED_DEVELOPMENT_AWAITING_FORMAL_REPLAY"
    )
    assert record["implemented"] is True
    assert record["domain"] == "road_transportation_network_only"
    assert record["evidence_scope"] == "software_model_falsification_only"
    assert record["freeze_provenance"] == (
        "source_commit_development_freeze_before_outer_v8_evidence_commit"
    )
    assert record["evidence_identity_timepoint"] == (
        "source_commit_before_outer_v8_evidence_report_and_commit"
    )
    assert record["formal_result_source"] == (
        "outer_v8_evidence_report_and_commit_only"
    )
    assert record["arm_counts"] == {
        "scheduled": 28,
        "retained": 28,
        "passing_in_development": 28,
        "primary": 8,
        "cf3_robustness": 20,
    }
    assert record["boundary_record_count"] == 2814
    assert [item["case_id"] for item in record["counterexamples"]] == [
        "CF1_EXCLUSIVE_TURN_FALSE_FULL_FIFO_CASCADE",
        "CF2_UNSAFE_CONFLICT_EDGE_OMISSION_FALSE_IMPROVEMENT",
        "CF3_CYCLE_FEEDBACK_REVERSES_DAG_POLICY_CONCLUSION",
    ]
    assert record["time_basis"] == "model_time_units"
    assert record["seconds_per_model_time_unit"] is None
    assert record["duration_minutes"] is None
    assert record["physical_calibration_status"] == "BLOCKED"
    assert record["formal_replay"] == {
        "status": "NOT_RUN",
        "status_timepoint": "source_commit_freeze",
        "claimed": False,
        "formal_result_source": (
            "outer_v8_evidence_report_and_commit_only"
        ),
    }
    assert record["external_preregistration"] is False
    assert not any(record["claim_support"].values())

    specification = ROOT / record["specification"]["path"]
    assert hashlib.sha256(specification.read_bytes()).hexdigest() == (
        record["specification"]["sha256"]
    )
    assert record["specification"]["sha256"] == (
        runner_module.FROZEN_V8_SPEC_SHA256
    )
    assert record["analysis_contract_sha256"] == (
        runner_module.FROZEN_V8_ANALYSIS_CONTRACT_SHA256
    )
    assert record["arm_definition_manifest_sha256"] == (
        runner_module.INTEGRATED_V8_ARM_DEFINITION_MANIFEST_SHA256
    )
    observations = record["development_integrity_observations"]
    assert observations["analysis_contract_sha256"] == (
        record["analysis_contract_sha256"]
    )
    assert observations["arm_definition_manifest_sha256"] == (
        record["arm_definition_manifest_sha256"]
    )
    assert observations["development_report_content_sha256"] == (
        "b3be14e13a7aa43162185296b71dee31f2ad053c988f1b5052be3d6f91438ed8"
    )
    assert observations["development_report_content_role"] == (
        "current_development_observation_only_not_formal_freeze_or_"
        "acceptance_anchor"
    )
    contract_consistency = urban_verification.audit_contract_scalars(
        urban_verification.URBAN_JUNCTION_CONTRACT_PATH,
        {
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.status"
            ): "IMPLEMENTED_DEVELOPMENT_AWAITING_FORMAL_REPLAY",
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.domain"
            ): "road_transportation_network_only",
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.evidence_identity_timepoint"
            ): "source_commit_before_outer_v8_evidence_report_and_commit",
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.formal_result_source"
            ): "outer_v8_evidence_report_and_commit_only",
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.frozen_specification_sha256"
            ): record["specification"]["sha256"],
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.frozen_analysis_contract_sha256"
            ): record["analysis_contract_sha256"],
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.frozen_arm_definition_manifest_sha256"
            ): record["arm_definition_manifest_sha256"],
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.arm_count"
            ): 28,
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.formal_replay_status"
            ): "NOT_RUN",
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.formal_replay_status_timepoint"
            ): "source_commit_freeze",
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.development_observation_only."
                "development_report_content_sha256"
            ): (
                "b3be14e13a7aa43162185296b71dee31f2ad053c988f1b5052be3d6f91438ed8"
            ),
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.development_observation_only."
                "development_report_content_role"
            ): (
                "current_development_observation_only_not_formal_freeze_or_"
                "acceptance_anchor"
            ),
            (
                "verification_design.integrated_software_model_"
                "falsification_v8.physical_calibration_status"
            ): "BLOCKED",
            (
                "verification_design.integrated_calibrated_campaign.status"
            ): "BLOCKED_NOT_IMPLEMENTED",
            (
                "verification_design.integrated_calibrated_campaign."
                "time_basis"
            ): "physical_minutes",
            (
                "verification_design.integrated_calibrated_campaign."
                "minimum_count"
            ): 100,
            (
                "verification_design.integrated_calibrated_campaign."
                "duration_minutes_min"
            ): 60,
            (
                "verification_design.integrated_calibrated_campaign."
                "duration_minutes_max"
            ): 90,
            (
                "verification_design.integrated_calibrated_campaign."
                "integrated_software_formal_evidence_is_separate_from_"
                "calibration_unblock"
            ): True,
            (
                "verification_design.integrated_calibrated_campaign."
                "requires_real_data_calibration"
            ): True,
            (
                "verification_design.integrated_calibrated_campaign."
                "requires_real_road_topology_demand_signal_timing_and_"
                "event_data"
            ): True,
            (
                "verification_design.integrated_calibrated_campaign."
                "requires_physical_time_calibration"
            ): True,
        },
    )
    assert contract_consistency["passed"] is True

    blocked = urban_verification.remaining_urban_junction_scope_record()
    assert blocked == runner_module._calibrated_empirical_real_city_blocked_record()
    unblock_text = " ".join(blocked["unblock_requires"])
    assert "network node integration" not in unblock_text
    assert "movement-level signal-factor integration" not in unblock_text
    assert "formal repository replay" not in unblock_text
    assert "real road-network" in unblock_text
    assert "100 independent frozen physical 60--90-minute" in unblock_text
    assert "PHY/MATH/STAT/PI" in unblock_text


def test_report_is_only_software_verification_not_paper_evidence(report: dict) -> None:
    assert report["report_type"] == "SOFTWARE_VERIFICATION_ONLY"
    assert report["evidence_use"]["scientific_evidence"] is False
    assert report["evidence_use"]["paper_evidence"] is False
    assert report["evidence_use"]["causal_evidence"] is False
    assert report["evidence_use"]["field_validation"] is False
    assert report["gate_mapping"]["gp2_decision"] == "NOT_ASSESSED"
    assert report["gate_mapping"]["gate_decision"] == "NOT_ASSESSED"
    assert report["gate_mapping"]["automatic_gate_transition_allowed"] is False


def test_provenance_uses_portable_relative_paths(report: dict) -> None:
    assert report["provenance"]["repository_root"] == "."
    assert str(ROOT) not in json.dumps(report, ensure_ascii=False)
    assert "src/cascade_pinn/physics/network.py" in report["provenance"]["source_sha256"]
    assert (
        "configs/physics/t1_small_network.yaml" in report["provenance"]["source_sha256"]
    )
    assert (
        "src/cascade_pinn/physics/general_junction.py"
        in report["provenance"]["source_sha256"]
    )
    assert (
        "src/cascade_pinn/reference/weighted_leximin.py"
        in report["provenance"]["source_sha256"]
    )
    assert (
        "configs/physics/t1_urban_junction_contract.yaml"
        in report["provenance"]["source_sha256"]
    )
    assert (
        "src/cascade_pinn/reference/partial_fifo_fraction.py"
        in report["provenance"]["source_sha256"]
    )
    assert (
        "src/cascade_pinn/verification/partial_fifo_exact.py"
        in report["provenance"]["source_sha256"]
    )
    assert (
        "src/cascade_pinn/verification/source_independence.py"
        in report["provenance"]["source_sha256"]
    )
    assert all(
        not Path(path).is_absolute()
        for path in report["provenance"]["source_sha256"]
    )
    snapshot = report["provenance"]["execution_snapshot"]
    assert snapshot["pre"]["source_sha256"] == report["provenance"][
        "source_sha256"
    ]
    assert snapshot["criteria"]["source_hashes_stable"] is True


def test_default_report_does_not_claim_formal_evidence_mode(report: dict) -> None:
    preconditions = report["provenance"]["evidence_preconditions"]
    assert preconditions["required"] is False
    assert isinstance(preconditions["passed"], bool)
    assert preconditions["passed"] is False
    determinism = report["provenance"]["determinism"]
    assert determinism["scope"] == (
        "NUMERICALLY_DETERMINISTIC_UNDER_RECORDED_ENVIRONMENT"
    )
    assert determinism["artifact_bytes_deterministic"] is False
    assert set(determinism["random_seeds"]) == {
        "T1_GENERAL_MXN_WEIGHTED_LEXIMIN_ORACLE",
        "T1_STANDALONE_PARTIAL_FIFO_SEMANTICS",
        "T1_STANDALONE_PARTIAL_FIFO_EXACT_REFERENCE",
        "T1_CYCLIC_NETWORK_MASS",
    }


def test_formal_evidence_preconditions_fail_closed() -> None:
    incomplete = _evidence_preconditions(
        {"revision": None, "working_tree_dirty": None},
        {"source.py": None},
        required=True,
    )
    assert incomplete["required"] is True
    assert incomplete["passed"] is False
    assert not any(incomplete["criteria"].values())

    complete = _evidence_preconditions(
        {
            "revision": "a" * 40,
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
                    "filesystem_file_count": 1,
                    "forbidden_or_untracked_paths": [],
                    "errors": [],
                },
            },
        },
        {"source.py": "b" * 64},
        required=True,
    )
    assert complete["passed"] is True
    assert all(complete["criteria"].values())


def test_git_provenance_flags_redirecting_environment_without_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marker = "do-not-record-this-path"
    monkeypatch.setenv("GIT_INDEX_FILE", marker)

    provenance = runner_module._git_provenance()
    preconditions = _evidence_preconditions(
        provenance,
        {"source.py": "b" * 64},
        required=True,
    )

    assert provenance["unsupported_git_environment_overrides"] == ["GIT_INDEX_FILE"]
    assert marker not in json.dumps(provenance, sort_keys=True)
    assert preconditions["criteria"]["git_environment_safe"] is False
    assert preconditions["passed"] is False


def test_execution_snapshot_accepts_stable_clean_linked_worktree() -> None:
    git_state = {
        "revision": "a" * 40,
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
                "head_revision": "a" * 40,
                "head_tree_file_count": 1,
                "filesystem_file_count": 1,
                "worktree_bytes_match_head": True,
                "forbidden_or_untracked_paths": [],
                "errors": [],
            },
        },
    }
    source_hashes = {"source.py": "b" * 64}

    snapshot = _evidence_execution_snapshot(
        dict(git_state),
        dict(source_hashes),
        dict(git_state),
        dict(source_hashes),
        required=True,
    )

    assert snapshot["required"] is True
    assert snapshot["passed"] is True
    assert all(snapshot["criteria"].values())
    assert snapshot["pre"]["source_sha256"] == source_hashes
    assert snapshot["post"]["source_sha256"] == source_hashes


@pytest.mark.parametrize(
    ("mutation", "failed_criterion"),
    [
        ("revision", "git_revision_stable"),
        ("source_hash", "source_hashes_stable"),
    ],
)
def test_execution_snapshot_rejects_revision_or_source_drift(
    mutation: str,
    failed_criterion: str,
) -> None:
    pre_git = {
        "revision": "a" * 40,
        "unsupported_git_environment_overrides": [],
        "working_tree_dirty": False,
        "isolated_linked_worktree": True,
        "detached_head": True,
    }
    post_git = dict(pre_git)
    pre_hashes = {"source.py": "b" * 64}
    post_hashes = dict(pre_hashes)
    if mutation == "revision":
        post_git["revision"] = "c" * 40
    else:
        post_hashes["source.py"] = "d" * 64

    snapshot = _evidence_execution_snapshot(
        pre_git,
        pre_hashes,
        post_git,
        post_hashes,
        required=True,
    )

    assert snapshot["passed"] is False
    assert snapshot["criteria"][failed_criterion] is False


def test_execute_check_rejects_reserved_payload_keys() -> None:
    result = _execute_check(
        "RESERVED",
        lambda: {
            "status": "PASS",
            "criterion_results": {"actual": True},
        },
    )

    assert result["status"] == "ERROR"
    assert result["error_type"] == "ValueError"


def test_execute_check_emits_canonical_implemented_flag() -> None:
    result = _execute_check(
        "IMPLEMENTED",
        lambda: {
            "criterion_results": {"passes": True},
        },
    )
    assert result["implemented"] is True
    assert result["status"] == "PASS"

    forged = _execute_check(
        "FORGED_UNIMPLEMENTED",
        lambda: {
            "implemented": False,
            "criterion_results": {"passes": True},
        },
    )
    assert forged["implemented"] is True
    assert forged["status"] == "ERROR"
    assert forged["error_type"] == "TypeError"


def test_execute_check_rejects_truthy_non_boolean_criterion() -> None:
    result = _execute_check(
        "NON_BOOLEAN",
        lambda: {
            "criterion_results": {"not_a_boolean": 1},
        },
    )

    assert result["status"] == "ERROR"
    assert result["error_type"] == "TypeError"


def test_numerical_metrics_demonstrate_the_declared_contracts(report: dict) -> None:
    checks = checks_by_id(report)
    closed = checks["T0_CLOSED_BOUNDARY_MASS"]
    opened = checks["T0_OPEN_BOUNDARY_LEDGER"]
    direction = checks["T0_RIEMANN_SHOCK_DIRECTION"]
    convergence = checks["T0_RIEMANN_GRID_CONVERGENCE"]
    incident = checks["T0_INCIDENT_INTERFACE"]

    assert closed["metrics"]["relative_balance_error"] <= 1.0e-6
    assert closed["metrics"]["hard_density_violations"] == 0
    assert closed["metrics"]["hard_capacity_violations"] == 0
    assert opened["metrics"]["cumulative_inflow_mass"] > 0.0
    assert opened["metrics"]["cumulative_outflow_mass"] > 0.0
    assert opened["metrics"]["absolute_ledger_closure_error"] <= 1.0e-12
    assert direction["metrics"]["rankine_hugoniot_speed"] < 0.0
    assert all(
        run["numerical_shock_position"] < direction["configuration"][
            "initial_discontinuity"
        ]
        for run in direction["metrics"]["runs"]
    )
    errors = convergence["metrics"]["l1_errors"]
    assert errors[2] < errors[1] < errors[0]
    assert convergence["metrics"]["fine_to_coarse_l1_error_ratio"] < 0.8
    assert incident["metrics"]["phase_samples"]["closed"]["flux"] == 0.0
    assert incident["metrics"]["cumulative_source_mass"] == 0.0


def test_junction_metrics_satisfy_conservation_and_hard_constraints(report: dict) -> None:
    checks = checks_by_id(report)
    diverge = checks["T1_FULL_FIFO_DIVERGE"]
    merge = checks["T1_PRIORITY_MERGE"]
    general = checks["T1_GENERAL_MXN_FULL_FIFO"]

    assert abs(diverge["metrics"]["main_conservation_residual"]) <= 1.0e-12
    assert diverge["metrics"]["main_outgoing_flows"] == pytest.approx(
        [0.075, 0.15, 0.075]
    )
    assert diverge["metrics"]["zero_turning_outgoing_flows"] == pytest.approx(
        [0.24, 0.0, 0.16]
    )
    assert abs(merge["metrics"]["conservation_residual"]) <= 1.0e-12
    assert merge["metrics"]["incoming_flows"] == pytest.approx(
        [0.05, 0.23333333333333334, 0.11666666666666667]
    )
    assert merge["metrics"]["incoming_flows"] == pytest.approx(
        merge["metrics"]["scaled_priority_incoming_flows"]
    )
    assert general["status"] == "PASS"
    assert general["implemented"] is True
    assert general["criterion_results"][
        "published_four_by_four_table_reproduced_within_rounding"
    ] is True
    assert general["metrics"]["maximum_rounding_interval_fraction"] <= 1.0
    assert general["metrics"]["published_conservation_residual"] == pytest.approx(
        0.0,
        abs=1.0e-9,
    )
    integrated_movement = general["metrics"]["integrated_first_movement_flows"]
    assert integrated_movement[0] == pytest.approx(
        [0.08, 0.02], abs=2.0e-12
    )
    assert integrated_movement[1] == pytest.approx(
        [0.02, 0.08], abs=2.0e-12
    )
    assert general["metrics"]["absolute_ledger_closure_error"] <= 2.0e-12
    assert general["metrics"]["cumulative_inflow_mass"] > 0.0
    assert general["metrics"]["cumulative_outflow_mass"] > 0.0
    assert general["metrics"]["hard_density_violations"] == 0
    assert general["criterion_results"][
        "analytical_first_step_mass_delta_matches"
    ] is True
    assert general["criterion_results"][
        "boundary_flow_histories_reconcile_to_ledger"
    ] is True
    oracle = checks["T1_GENERAL_MXN_WEIGHTED_LEXIMIN_ORACLE"]
    assert oracle["status"] == "PASS"
    assert oracle["configuration"]["trials"] == 1000
    assert oracle["metrics"]["maximum_normalized_flow_difference"] <= 5.0e-8
    assert oracle["metrics"]["hard_flow_constraint_violations"] == 0
    assert oracle["independence"]["independent_human_replication"] is False
    assert oracle["independence"]["static_dependency_audit"]["passed"] is True
    assert oracle["independence"]["production_reverse_dependency_audit"][
        "passed"
    ] is True
    assert oracle["independence"]["runtime_callables_match_audited_source_files"] is True
    assert oracle["contract_consistency"]["passed"] is True
    assert oracle["contract_consistency"]["mismatches"] == []
    partial = checks["T1_STANDALONE_PARTIAL_FIFO_SEMANTICS"]
    assert partial["metrics"]["exclusive_partial_fifo_movement_flows"] == [
        [0.0, 50.0]
    ]
    assert partial["metrics"]["same_case_full_fifo_movement_flows"] == [
        [0.0, 0.0]
    ]
    assert partial["metrics"]["hard_flow_constraint_violations"] == 0
    assert partial["contract_consistency"]["passed"] is True
    assert partial["contract_consistency"]["complete_yaml_validation"] is False
    exact = checks["T1_STANDALONE_PARTIAL_FIFO_EXACT_REFERENCE"]
    assert exact["status"] == "PASS"
    assert exact["configuration"]["trials"] == 240
    assert exact["metrics"]["unique_canonical_case_count"] == 240
    assert exact["metrics"]["maximum_normalized_flow_difference"] <= 5.0e-12
    assert exact["metrics"]["hard_flow_constraint_violations"] == 0
    assert all(count > 0 for count in exact["metrics"]["family_counts"].values())
    assert exact["independence"]["exact_arithmetic_code_path"] is True
    assert exact["independence"]["independent_human_replication"] is False
    assert exact["network_integration"] == "BLOCKED_SEPARATE_SCOPE"
    signal = checks["T1_STANDALONE_SIGNAL_STATE_MACHINE"]
    assert signal["metrics"]["conflicting_positive_capacity_events"] == 0
    assert signal["contract_consistency"]["passed"] is True
    assert signal["contract_consistency"]["matched_path_count"] == 15
    assert signal["topology_binding"] == (
        "IMPLEMENTED_IN_SEPARATE_V8_DEVELOPMENT_SCOPE_AWAITING_FORMAL_REPLAY"
    )
    assert signal["configuration"]["frozen_fail_closed_case_count"] == 8
    assert signal["configuration"]["duration_integer_multiple_semantics"] == (
        "positive_integer_multiple_of_dt_with_2_ulp_tolerance_capped_at_0.125_step"
    )
    assert signal["configuration"]["state_reachability_semantics"] == (
        "elapsed_steps_must_not_exceed_step_index_and_step_zero_must_be_initial_"
        "green_without_pending_phase"
    )
    assert signal["configuration"]["exact_next_state_time_grid_semantics"] == (
        "time_bounds_must_exactly_equal_[(k-1)*dt,k*dt]_for_next_state_step_"
        "index_k_with_a_finite_strict_grid"
    )
    assert signal["configuration"]["controlled_state_construction_semantics"] == (
        "state_instances_require_a_payload_bound_internal_witness_issued_only_by_"
        "initial_state_or_step"
    )
    assert signal["configuration"]["result_transition_witness_semantics"] == (
        "step_results_require_a_predecessor_request_witness_and_exact_"
        "configuration_mode_phase_factor_and_next_state_match"
    )
    assert signal["metrics"]["frozen_fail_closed_case_count"] == 8
    assert signal["metrics"]["observed_fail_closed_rejection_count"] == 8
    assert signal["metrics"]["large_half_step_duration_rejected"] is True
    assert signal["metrics"]["forged_initial_green_state_rejected"] is True
    assert signal["metrics"]["collapsed_time_grid_rejected"] is True
    assert signal["metrics"]["forged_transition_state_rejected"] is True
    assert signal["metrics"]["tampered_step_result_factors_rejected"] is True
    assert signal["metrics"]["tampered_step_result_mode_rejected"] is True
    assert signal["metrics"]["tampered_step_result_phase_rejected"] is True
    assert signal["metrics"]["tampered_step_result_configuration_rejected"] is True
    assert signal["criterion_results"][
        "large_half_step_duration_fails_closed"
    ] is True
    assert signal["criterion_results"][
        "forged_initial_green_state_fails_closed"
    ] is True
    assert signal["criterion_results"][
        "unrepresentable_time_grid_fails_closed"
    ] is True
    assert signal["criterion_results"][
        "forged_transition_state_fails_closed"
    ] is True
    assert signal["criterion_results"][
        "tampered_step_result_factors_fail_closed"
    ] is True
    assert signal["criterion_results"][
        "tampered_step_result_mode_fails_closed"
    ] is True
    assert signal["criterion_results"][
        "tampered_step_result_phase_fails_closed"
    ] is True
    assert signal["criterion_results"][
        "tampered_step_result_configuration_fails_closed"
    ] is True
    assert signal["criterion_results"][
        "frozen_fail_closed_case_count_matches_contract"
    ] is True
    assert signal["metrics"]["case_contract_sha256"] == (
        "f0a1f87f6a038125f21b202129db07247fbbd96130e9e2f8c04fedb103884b6c"
    )
    assert signal["metrics"]["observed_modes"] == [
        "GREEN",
        "GREEN",
        "YELLOW",
        "YELLOW",
        "ALL_RED",
        "GREEN",
    ]


def test_integrated_network_metrics_satisfy_the_declared_scope(report: dict) -> None:
    checks = checks_by_id(report)
    network = checks["T1_SMALL_NETWORK_MASS"]
    spillback = checks["T1_FINITE_STORAGE_SPILLBACK"]
    movement = checks["T1_TIME_VARYING_MOVEMENT_CAPACITY"]

    assert network["metrics"]["absolute_ledger_closure_error"] <= 1.0e-12
    assert network["metrics"]["relative_balance_error"] <= 1.0e-12
    assert network["metrics"]["max_step_abs_balance_residual"] <= 1.0e-12
    assert network["metrics"]["max_node_abs_conservation_residual"] <= 1.0e-12
    assert network["metrics"]["cumulative_inflow_mass"] > 0.0
    assert network["metrics"]["cumulative_outflow_mass"] > 0.0
    assert network["metrics"]["hard_density_violations"] == 0
    assert "priority_merge" in network["configuration"]["topology"]
    assert "full_fifo_diverge" in network["configuration"]["topology"]

    assert spillback["metrics"]["junction_flow_final"] < spillback["metrics"][
        "junction_flow_initial"
    ]
    assert spillback["metrics"]["receiving_supply_final"] < spillback["metrics"][
        "receiving_supply_initial"
    ]
    assert spillback["metrics"]["absolute_ledger_closure_error"] <= 1.0e-12
    assert spillback["metrics"]["hard_density_violations"] == 0

    assert movement["metrics"]["runtime_factors"] == [0.0, 0.0, 0.5, 0.5, 1.0, 1.0]
    assert movement["metrics"]["hard_capacity_violations"] == 0
    assert movement["metrics"]["relative_balance_error"] <= 1.0e-12
    assert movement["metrics"]["hard_density_violations"] == 0
    assert "movement-capacity-factor" in movement["requirement"]
    cyclic = checks["T1_CYCLIC_NETWORK_MASS"]
    assert cyclic["configuration"]["scenario_count"] == 100
    assert cyclic["metrics"]["maximum_relative_balance_error"] <= 1.0e-12
    assert cyclic["contract_consistency"]["passed"] is True
    assert cyclic["contract_consistency"]["mismatches"] == []
    assert cyclic["metrics"]["hard_density_violations"] == 0
    assert cyclic["configuration"]["duration_units"] == (
        "model_time_units_not_minutes"
    )
    assert cyclic["calibrated_60_to_90_minute_campaign"] is False
    assert cyclic["configuration"]["shock_semantics"] == (
        "schedule_and_control_factor_propagation_only_not_binding_effect"
    )
    assert cyclic["metrics"]["shock_window_scheduled_scenarios"] == 100
    assert cyclic["metrics"]["shock_window_completed_scenarios"] == 100
    assert cyclic["metrics"]["shock_factor_propagated_scenarios"] == 100
    assert cyclic["metrics"]["shock_target_positive_turning_scenarios"] == 100
    assert cyclic["metrics"]["positive_turning_cycle_scenarios"] == 100
    assert cyclic["metrics"]["topology_fingerprint_match_scenarios"] == 100
    assert cyclic["metrics"]["topology_fingerprint_count"] == 1
    assert cyclic["metrics"]["feedback_movement_positive_scenarios"] == 100
    assert cyclic["metrics"]["feedback_movement_positive_steps"] > 0
    assert cyclic["metrics"]["nonfinite_state_count"] == 0
    assert cyclic["metrics"]["nonfinite_ledger_count"] == 0
    assert cyclic["metrics"]["nonfinite_flow_count"] == 0
    assert cyclic["metrics"]["nonfinite_node_flow_count"] == 0
    assert cyclic["metrics"]["minimum_active_shock_steps"] >= 5
    assert cyclic["metrics"]["minimum_post_shock_steps"] >= 5
    assert cyclic["metrics"]["observed_step_count_range"] == [60, 90]
    assert cyclic["metrics"]["observed_duration_model_time_range"] == [
        12.0,
        18.0,
    ]
    assert cyclic["contract_consistency"]["matched_path_count"] == 42
    assert all(cyclic["criterion_results"].values())
    assert "synchronous_directed_cycle_mass_conservation" in report[
        "coverage"
    ]["t1_implemented"]
    assert report["coverage"]["t1_implemented"][-1] == (
        "integrated_road_network_software_model_falsification_v8"
    )


def _partial_fifo_positive_support_network(
    *,
    feedback_beta: float,
    permuted: bool = False,
) -> urban_verification.SynchronousNetworkCTM:
    """Build one physical cycle whose positive movement support is optional."""

    if feedback_beta not in {0.0, 1.0}:
        raise ValueError("this frozen test fixture accepts beta in {0, 1}")

    fd = urban_verification.TriangularFundamentalDiagram(1.0, 0.5, 1.0)
    link_specs = (
        ("main", None, "partial"),
        ("return", "relay", "partial"),
        ("loop", "partial", "relay"),
        ("sink", "partial", None),
    )
    if permuted:
        link_specs = tuple(reversed(link_specs))
    links = tuple(
        urban_verification.NetworkLink(
            link_id,
            fd,
            1.0,
            4,
            upstream,
            downstream,
        )
        for link_id, upstream, downstream in link_specs
    )

    incoming = ("return", "main") if permuted else ("main", "return")
    outgoing = ("sink", "loop") if permuted else ("loop", "sink")
    semantic_beta = {
        ("main", "loop"): 0.0,
        ("main", "sink"): 1.0,
        ("return", "loop"): feedback_beta,
        ("return", "sink"): 1.0 - feedback_beta,
    }
    turning_ratios = tuple(
        tuple(
            semantic_beta[(incoming_link, outgoing_link)]
            for outgoing_link in outgoing
        )
        for incoming_link in incoming
    )
    priorities_by_incoming = {"main": 1.0, "return": 2.0}
    priorities = tuple(priorities_by_incoming[link_id] for link_id in incoming)
    exclusive_intervals = (
        (
            ((0.0, 1.0), (0.0, 0.0)),
            ((0.0, 0.0), (0.0, 1.0)),
        ),
        (
            ((0.0, 1.0), (0.0, 0.0)),
            ((0.0, 0.0), (0.0, 1.0)),
        ),
    )
    partial = urban_verification.NetworkJunction(
        node_id="partial",
        node_type="mutual_restriction_partial_fifo",
        incoming_links=incoming,
        outgoing_links=outgoing,
        turning_ratios=turning_ratios,
        priorities=priorities,
        mutual_restriction_intervals=exclusive_intervals,
    )
    relay = urban_verification.NetworkJunction(
        node_id="relay",
        node_type="one_to_one",
        incoming_links=("loop",),
        outgoing_links=("return",),
    )
    junctions = (relay, partial) if permuted else (partial, relay)
    return urban_verification.SynchronousNetworkCTM(
        links=links,
        junctions=junctions,
        dt=0.1,
        source_demands={"main": 0.0},
        sink_supplies={"sink": 1.0},
    )


def test_partial_fifo_positive_beta_feedback_is_a_movement_cycle() -> None:
    network = _partial_fifo_positive_support_network(feedback_beta=1.0)

    assert urban_verification._positive_movement_graph_has_cycle(network) is True


def test_partial_fifo_zero_beta_feedback_is_not_a_movement_cycle() -> None:
    network = _partial_fifo_positive_support_network(feedback_beta=0.0)

    # The physical links still form partial -> relay -> partial, but beta=0
    # removes return -> loop from the positive movement-support graph.
    assert urban_verification._positive_movement_graph_has_cycle(network) is False


def test_positive_movement_cycle_verifier_rejects_unknown_node_type() -> None:
    unknown_network = SimpleNamespace(
        links=(SimpleNamespace(link_id="only"),),
        junctions=(
            SimpleNamespace(
                node_id="unknown",
                node_type="mystery_node",
            ),
        ),
    )

    with pytest.raises(RuntimeError, match="unsupported node type.*mystery_node"):
        urban_verification._positive_movement_graph_has_cycle(unknown_network)


@pytest.mark.parametrize(
    ("feedback_beta", "expected"),
    [(1.0, True), (0.0, False)],
)
def test_partial_fifo_cycle_detection_is_permutation_invariant(
    feedback_beta: float,
    expected: bool,
) -> None:
    baseline = _partial_fifo_positive_support_network(
        feedback_beta=feedback_beta,
        permuted=False,
    )
    permuted = _partial_fifo_positive_support_network(
        feedback_beta=feedback_beta,
        permuted=True,
    )
    baseline_partial = next(
        node for node in baseline.junctions if node.node_id == "partial"
    )
    permuted_partial = next(
        node for node in permuted.junctions if node.node_id == "partial"
    )

    assert baseline_partial.incoming_links == tuple(
        reversed(permuted_partial.incoming_links)
    )
    assert baseline_partial.outgoing_links == tuple(
        reversed(permuted_partial.outgoing_links)
    )
    assert (
        urban_verification._positive_movement_graph_has_cycle(baseline)
        is expected
    )
    assert (
        urban_verification._positive_movement_graph_has_cycle(permuted)
        is expected
    )


def test_cyclic_network_redteam_zero_turning_removes_feedback_cycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    baseline_spec = urban_verification._payload_sha256(
        urban_verification._cyclic_network_spec_payload()
    )
    assert baseline_spec == urban_verification.CYCLIC_NETWORK_FROZEN_SPEC_SHA256
    monkeypatch.setattr(
        urban_verification,
        "CYCLIC_NETWORK_DIVERGE_TURNING_RATIOS",
        (1.0, 0.0),
    )
    network = urban_verification._cyclic_network(
        source_demand=0.2,
        sink_supply=0.3,
        shock_start=1.0,
        shock_end=2.0,
        shock_factor=0.2,
    )
    assert urban_verification._shock_target_has_positive_turning_support(
        network
    ) is False
    assert urban_verification._positive_movement_graph_has_cycle(network) is True
    assert urban_verification._payload_sha256(
        urban_verification._cyclic_network_spec_payload()
    ) != urban_verification.CYCLIC_NETWORK_FROZEN_SPEC_SHA256

    monkeypatch.setattr(
        urban_verification,
        "CYCLIC_NETWORK_DIVERGE_TURNING_RATIOS",
        (0.0, 1.0),
    )
    no_feedback_network = urban_verification._cyclic_network(
        source_demand=0.2,
        sink_supply=0.3,
        shock_start=1.0,
        shock_end=2.0,
        shock_factor=0.2,
    )
    assert urban_verification._shock_target_has_positive_turning_support(
        no_feedback_network
    ) is True
    assert urban_verification._positive_movement_graph_has_cycle(
        no_feedback_network
    ) is False


def test_cyclic_network_spec_digest_changes_under_static_spec_tampering(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    baseline = urban_verification._payload_sha256(
        urban_verification._cyclic_network_spec_payload()
    )
    monkeypatch.setattr(urban_verification, "CYCLIC_NETWORK_LINK_LENGTH", 1.25)
    tampered = urban_verification._payload_sha256(
        urban_verification._cyclic_network_spec_payload()
    )
    assert baseline == urban_verification.CYCLIC_NETWORK_FROZEN_SPEC_SHA256
    assert tampered != baseline


def test_cyclic_network_requires_cycle_detection_in_all_100_scenarios(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def only_final_scenario_has_cycle(network: object) -> bool:
        nonlocal calls
        calls += 1
        return calls == urban_verification.CYCLIC_NETWORK_SCENARIOS

    monkeypatch.setattr(
        urban_verification,
        "_positive_movement_graph_has_cycle",
        only_final_scenario_has_cycle,
    )
    check = urban_verification.cyclic_network_check()
    assert calls == 100
    assert check["metrics"]["positive_turning_cycle_scenarios"] == 1
    assert check["criterion_results"][
        "every_scenario_has_positive_turning_movement_cycle"
    ] is False

def test_report_is_strict_json_without_nan(report: dict) -> None:
    encoded = json.dumps(report, allow_nan=False)
    decoded = json.loads(encoded)
    assert decoded["summary"] == report["summary"]


def test_cli_writes_machine_readable_json_and_returns_success(tmp_path: Path) -> None:
    output = tmp_path / "t0_t1.json"
    completed = subprocess.run(
        [sys.executable, str(RUNNER), "--output", str(output)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="strict",
        timeout=420.0,
    )

    assert completed.returncode == 0, completed.stderr
    summary = json.loads(completed.stdout)
    artifact = json.loads(output.read_text(encoding="utf-8"))
    assert summary["verification_status"] == "PASSED_WITH_BLOCKED_SCOPE"
    assert summary["gate_decision"] == "NOT_ASSESSED"
    assert artifact["summary"]["implemented_scope_passed"] is True
    assert checks_by_id(artifact)[
        "T1_STANDALONE_PARTIAL_FIFO_SEMANTICS"
    ]["status"] == "PASS"
    assert checks_by_id(artifact)["T1_GENERAL_MXN_FULL_FIFO"]["status"] == "PASS"
    assert checks_by_id(artifact)["T1_CYCLIC_NETWORK_MASS"]["status"] == "PASS"
    assert checks_by_id(artifact)["T1_STANDALONE_SIGNAL_STATE_MACHINE"]["status"] == "PASS"
    assert checks_by_id(artifact)[
        "T1_STANDALONE_PARTIAL_FIFO_EXACT_REFERENCE"
    ]["status"] == "PASS"
    assert (
        checks_by_id(artifact)["T1_URBAN_JUNCTION_INTEGRATED_FALSIFICATION"][
            "status"
        ] == "BLOCKED"
    )


def test_cli_evidence_mode_refuses_to_write_when_preconditions_fail(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "must_not_exist.json"
    fake_report = {
        "provenance": {
            "evidence_preconditions": {
                "required": True,
                "passed": False,
                "criteria": {"working_tree_clean": False},
            }
        }
    }
    monkeypatch.setattr(
        runner_module,
        "build_verification_report",
        lambda **_: fake_report,
    )
    monkeypatch.setattr(runner_module, "_FORMAL_IMPORT_GUARD_PASSED", True)

    exit_code = runner_module.main(["--evidence-mode", "--output", str(output)])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert not output.exists()
    assert json.loads(captured.err)["report_written"] is False
    assert captured.out == ""


def test_evidence_mode_rejects_repository_output_before_running(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        runner_module,
        "build_verification_report",
        lambda **_: pytest.fail("runner must reject the path before checks"),
    )
    monkeypatch.setattr(runner_module, "_FORMAL_IMPORT_GUARD_PASSED", True)

    exit_code = runner_module.main(["--evidence-mode"])

    assert exit_code == 2
    assert json.loads(capsys.readouterr().err)["report_written"] is False


def test_evidence_option_abbreviation_is_rejected_before_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        runner_module,
        "build_verification_report",
        lambda **_: pytest.fail("abbreviated option must not run checks"),
    )

    with pytest.raises(SystemExit) as exc_info:
        runner_module.main(["--evidence-m"])

    assert exc_info.value.code == 2


def test_programmatic_evidence_mode_requires_preimport_guard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "must_not_exist.json"
    monkeypatch.setattr(runner_module, "_FORMAL_IMPORT_GUARD_PASSED", False)
    monkeypatch.setattr(
        runner_module,
        "build_verification_report",
        lambda **_: pytest.fail("unguarded formal call must not run checks"),
    )

    exit_code = runner_module.main(["--evidence-mode", "--output", str(output)])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert not output.exists()
    assert json.loads(captured.err)["report_written"] is False
    assert captured.out == ""


def test_exact_isolated_cli_rejects_assume_unchanged_import_byte_drift(
    tmp_path: Path,
) -> None:
    repository = tmp_path / "repository"
    scripts = repository / "scripts"
    package = repository / "src" / "cascade_pinn"
    scripts.mkdir(parents=True)
    package.mkdir(parents=True)
    copied_runner = scripts / RUNNER.name
    copied_runner.write_bytes(RUNNER.read_bytes())
    tracked_module = package / "__init__.py"
    tracked_module.write_text("# committed source\n", encoding="utf-8")

    def git(*arguments: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            ["git", *arguments],
            cwd=repository,
            check=True,
            capture_output=True,
        )

    git("init")
    git("add", "scripts/run_t0_t1_verification.py", "src/cascade_pinn/__init__.py")
    git(
        "-c",
        "user.name=Verification Test",
        "-c",
        "user.email=verification@example.invalid",
        "commit",
        "-m",
        "source",
    )

    marker = tmp_path / "attacker_imported.txt"
    tracked_module.write_text(
        "from pathlib import Path\n"
        f"Path({str(marker)!r}).write_text('imported', encoding='utf-8')\n",
        encoding="utf-8",
    )
    git("update-index", "--assume-unchanged", "src/cascade_pinn/__init__.py")
    output = tmp_path / "formal-report.json"

    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            str(copied_runner),
            "--evidence-mode",
            "--output",
            str(output),
        ],
        cwd=repository,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="strict",
        timeout=30.0,
    )

    assert completed.returncode == 2
    assert not marker.exists()
    assert not output.exists()
    failure = json.loads(completed.stderr)
    assert failure["report_written"] is False
    assert failure["guard"]["import_artifact_scan"]["worktree_bytes_match_head"] is False
    assert (
        "src/cascade_pinn/__init__.py"
        in failure["guard"]["import_artifact_scan"]["forbidden_or_untracked_paths"]
    )


def test_postwrite_state_drift_removes_formal_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "formal-report.json"
    fake_report = {
        "provenance": {
            "evidence_preconditions": {
                "required": True,
                "passed": True,
                "criteria": {},
            },
            "execution_snapshot": {
                "post": {
                    "git": {"revision": "a" * 40},
                    "source_sha256": {"source.py": "b" * 64},
                }
            },
        },
        "summary": {
            "exit_code": 0,
            "verification_status": "PASSED_WITH_BLOCKED_SCOPE",
            "implemented_scope_passed": True,
            "status_counts": {"PASS": 17, "BLOCKED": 1},
        },
    }
    monkeypatch.setattr(runner_module, "_FORMAL_IMPORT_GUARD_PASSED", True)
    monkeypatch.setattr(
        runner_module,
        "build_verification_report",
        lambda **_: fake_report,
    )
    monkeypatch.setattr(
        runner_module,
        "_git_provenance",
        lambda: {"revision": "c" * 40},
    )
    monkeypatch.setattr(
        runner_module,
        "_source_hashes",
        lambda: {"source.py": "d" * 64},
    )
    monkeypatch.setattr(
        runner_module,
        "_evidence_execution_snapshot",
        lambda *_args, **_kwargs: {
            "passed": False,
            "criteria": {"source_hashes_stable": False},
        },
    )

    exit_code = runner_module.main(["--evidence-mode", "--output", str(output)])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert not output.exists()
    assert json.loads(captured.err)["report_written"] is False
    assert captured.out == ""


@pytest.mark.parametrize("detached_head", [False, None])
def test_formal_evidence_preconditions_require_detached_head(
    detached_head: bool | None,
) -> None:
    git_provenance = {
        "revision": "a" * 40,
        "unsupported_git_environment_overrides": [],
        "working_tree_dirty": False,
        "isolated_linked_worktree": True,
        "detached_head": detached_head,
        "python_execution_guard": {
            "passed": True,
            "isolated": True,
            "dont_write_bytecode": True,
            "safe_path": True,
            "import_artifact_scan": {"passed": True},
        },
    }

    result = _evidence_preconditions(
        git_provenance,
        {"source.py": "b" * 64},
        required=True,
    )

    assert result["required"] is True
    assert result["passed"] is False
    assert result["criteria"]["detached_head"] is False
    assert {
        name for name, passed in result["criteria"].items() if not passed
    } == {"detached_head"}


def test_final_source_hash_oserror_removes_formal_output_and_pending_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "formal-report.json"
    fake_report = {
        "provenance": {
            "evidence_preconditions": {
                "required": True,
                "passed": True,
                "criteria": {},
            },
            "execution_snapshot": {
                "post": {
                    "git": {"revision": "a" * 40},
                    "source_sha256": {"source.py": "b" * 64},
                }
            },
        },
        "summary": {
            "exit_code": 0,
            "verification_status": "PASSED_WITH_BLOCKED_SCOPE",
            "implemented_scope_passed": True,
            "status_counts": {"PASS": 17, "BLOCKED": 1},
        },
    }
    monkeypatch.setattr(runner_module, "_FORMAL_IMPORT_GUARD_PASSED", True)
    monkeypatch.setattr(
        runner_module,
        "build_verification_report",
        lambda **_: fake_report,
    )
    monkeypatch.setattr(
        runner_module,
        "_git_provenance",
        lambda: {"revision": "a" * 40},
    )

    def fail_final_source_hashes() -> dict[str, str | None]:
        raise OSError("simulated final source-hash failure")

    monkeypatch.setattr(
        runner_module,
        "_source_hashes",
        fail_final_source_hashes,
    )

    exit_code = runner_module.main(["--evidence-mode", "--output", str(output)])

    captured = capsys.readouterr()
    failure = json.loads(captured.err)
    assert exit_code == 1
    assert not output.exists()
    assert list(tmp_path.glob(f".{output.name}.*.formal-pending")) == []
    assert failure["report_written"] is False
    assert "OSError" in failure["error"]
    assert captured.out == ""


def test_evidence_mode_rejects_preexisting_external_target_before_checks_without_overwrite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "formal-report.json"
    original = b"pre-existing formal report"
    output.write_bytes(original)
    monkeypatch.setattr(runner_module, "_FORMAL_IMPORT_GUARD_PASSED", True)
    monkeypatch.setattr(
        runner_module,
        "build_verification_report",
        lambda **_: pytest.fail("pre-existing target must be rejected before checks"),
    )

    exit_code = runner_module.main(["--evidence-mode", "--output", str(output)])

    captured = capsys.readouterr()
    failure = json.loads(captured.err)
    assert exit_code == 2
    assert output.read_bytes() == original
    assert list(tmp_path.glob(f".{output.name}.*.formal-pending")) == []
    assert failure["report_written"] is False
    assert "must not already exist" in failure["error"]
    assert captured.out == ""


def test_formal_publication_atomically_creates_complete_target(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "formal-report.json"
    fake_report = {
        "provenance": {
            "execution_snapshot": {
                "post": {
                    "git": {"revision": "a" * 40},
                    "source_sha256": {"source.py": "b" * 64},
                }
            }
        },
        "payload": {"complete": True},
    }
    monkeypatch.setattr(
        runner_module,
        "_git_provenance",
        lambda: {"revision": "a" * 40},
    )
    monkeypatch.setattr(
        runner_module,
        "_source_hashes",
        lambda: {"source.py": "b" * 64},
    )
    monkeypatch.setattr(
        runner_module,
        "_evidence_execution_snapshot",
        lambda *_args, **_kwargs: {"passed": True, "criteria": {}},
    )

    final_snapshot = runner_module._publish_formal_report(fake_report, output)

    assert final_snapshot["passed"] is True
    assert json.loads(output.read_text(encoding="utf-8")) == fake_report
    assert list(tmp_path.glob(f".{output.name}.*.formal-pending")) == []


def test_formal_publication_race_cannot_overwrite_new_target(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "formal-report.json"
    fake_report = {
        "provenance": {
            "execution_snapshot": {
                "post": {
                    "git": {"revision": "a" * 40},
                    "source_sha256": {"source.py": "b" * 64},
                }
            }
        }
    }
    monkeypatch.setattr(
        runner_module,
        "_git_provenance",
        lambda: {"revision": "a" * 40},
    )
    monkeypatch.setattr(
        runner_module,
        "_source_hashes",
        lambda: {"source.py": "b" * 64},
    )
    monkeypatch.setattr(
        runner_module,
        "_evidence_execution_snapshot",
        lambda *_args, **_kwargs: {"passed": True, "criteria": {}},
    )

    def racing_link(
        _source: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        destination: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        follow_symlinks: bool,
    ) -> None:
        assert follow_symlinks is False
        Path(destination).write_bytes(b"racer-owned target")
        raise FileExistsError("simulated publication race")

    monkeypatch.setattr(runner_module.os, "link", racing_link)

    with pytest.raises(ValueError, match="appeared before publication"):
        runner_module._publish_formal_report(fake_report, output)

    assert output.read_bytes() == b"racer-owned target"
    assert list(tmp_path.glob(f".{output.name}.*.formal-pending")) == []


def test_formal_publication_cleanup_failure_rolls_back_and_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "formal-report.json"
    fake_report = {
        "provenance": {
            "execution_snapshot": {
                "post": {
                    "git": {"revision": "a" * 40},
                    "source_sha256": {"source.py": "b" * 64},
                }
            }
        }
    }
    monkeypatch.setattr(
        runner_module,
        "_git_provenance",
        lambda: {"revision": "a" * 40},
    )
    monkeypatch.setattr(
        runner_module,
        "_source_hashes",
        lambda: {"source.py": "b" * 64},
    )
    monkeypatch.setattr(
        runner_module,
        "_evidence_execution_snapshot",
        lambda *_args, **_kwargs: {"passed": True, "criteria": {}},
    )
    real_unlink = Path.unlink
    failed_once = False

    def fail_first_pending_unlink(
        path: Path,
        *args: object,
        **kwargs: object,
    ) -> None:
        nonlocal failed_once
        if path.name.endswith(".formal-pending") and not failed_once:
            failed_once = True
            raise OSError("simulated pending cleanup failure")
        real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_first_pending_unlink)

    with pytest.raises(OSError, match="publication rolled back"):
        runner_module._publish_formal_report(fake_report, output)

    assert failed_once is True
    assert not output.exists()
    assert list(tmp_path.glob(f".{output.name}.*.formal-pending")) == []


@pytest.mark.parametrize("successful_stderr", ["unexpected Git warning", " \n"])
def test_git_provenance_rejects_successful_results_with_stderr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    successful_stderr: str,
) -> None:
    fake_git = (tmp_path / "git.exe").resolve()
    observed_commands: list[list[str]] = []

    def fake_run(
        command: list[str],
        **_kwargs: object,
    ) -> subprocess.CompletedProcess[str]:
        observed_commands.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout="plausible but untrusted output",
            stderr=successful_stderr,
        )

    monkeypatch.setattr(runner_module, "_GIT_EXECUTABLE", str(fake_git))
    monkeypatch.setattr(runner_module.subprocess, "run", fake_run)
    monkeypatch.setattr(
        runner_module,
        "_python_execution_guard",
        lambda: {"passed": True},
    )

    provenance = runner_module._git_provenance()

    assert provenance["revision"] is None
    assert provenance["working_tree_dirty"] is None
    assert provenance["isolated_linked_worktree"] is None
    assert provenance["detached_head"] is None
    assert len(observed_commands) == 5
    for command in observed_commands:
        assert Path(command[0]).is_absolute()
        assert command[0] == str(fake_git)
        assert command[1:5] == [
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.untrackedCache=false",
        ]
