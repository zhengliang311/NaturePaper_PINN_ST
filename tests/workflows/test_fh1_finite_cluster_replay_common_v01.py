from __future__ import annotations

import importlib
import json
import os
from pathlib import Path

import pytest

from scripts.remote import fh1_finite_cluster_replay_common_v01 as common
from scripts.remote.compute_audit_common import (
    ComputeAuditError,
    canonical_json_bytes,
    sha256_bytes,
)


def _plan() -> dict[str, object]:
    return {
        "artifact_purpose": common.REPLAY_ARTIFACT_PURPOSE,
        "authority": dict(common.AUTHORITY_FLAGS),
        "comparison_policy": {
            "comparable_difference_recorded_not_pooled": True,
            "incomparable_result_is_technical_failure": True,
            "numerical_inadequacy_is_technical_failure": False,
            "scientific_repeatability_assessment_available": False,
        },
        "environment_profile": "STRICT_CPU_REF",
        "execution_policy": {
            "arbitrary_command_surface_present": False,
            "fixed_environment": dict(common.FIXED_CPU_ENVIRONMENT),
            "fresh_process_required": True,
            "linux_only": True,
            "output_directory_must_be_new_and_outside_repository": True,
            "pycache_prefix_policy": "DERIVED_NEW_OUTSIDE_REPO_SIBLING_OF_OUTPUT_DIR",
            "source_clean_exact_head_pre_post_required": True,
        },
        "expected_comparison_key": {
            "design_plan_sha256": "1" * 64,
            "monte_carlo_seed": 1729,
            "scenario_configuration_sha256": "2" * 64,
            "scenario_source_sha256": "3" * 64,
            "simulation_code_sha256": "4" * 64,
        },
        "formal_admission": False,
        "pooling": dict(common.POOLING_FLAGS),
        "reference_projection": {
            "file_name": common.REFERENCE_PROJECTION_FILE_NAME,
            "sha256": "5" * 64,
        },
        "required_output_relative_paths": list(common.REQUIRED_OUTPUT_RELATIVE_PATHS),
        "run_id": "fh1-replay-test",
        "schema_version": common.REPLAY_PLAN_SCHEMA_VERSION,
        "source_commit": "6" * 40,
        "workload_id": "fh1-fixed-power",
    }


def _plan_raw(plan: dict[str, object] | None = None) -> bytes:
    return canonical_json_bytes(_plan() if plan is None else plan)


def _pair_raw() -> bytes:
    pair = {
        "formal_admission": False,
        "internal_consistency": True,
        "raw_replay_complete": True,
        "reason_codes": ["GENERAL_V03_BLOCKER_RETAINED"],
    }
    pair["pair_sha256"] = sha256_bytes(canonical_json_bytes(pair))
    return canonical_json_bytes(pair)


def _scientific_artifacts(plan_raw: bytes) -> dict[str, bytes]:
    return {
        common.COMPUTE_ENVIRONMENT_FILE_NAME: b'{"phase":"ENV_PRE"}\n',
        common.REFERENCE_PROJECTION_FILE_NAME: b'{"reference":true}\n',
        common.REPLAY_PLAN_FILE_NAME: plan_raw,
        common.RESULT_FILE_NAME: b'{"result":true}\n',
        common.SCENARIO_FILE_NAME: b'{"scenario":true}\n',
        common.SEMANTIC_COMPARISON_FILE_NAME: b'{"comparison":true}\n',
        common.SEMANTIC_PROJECTION_FILE_NAME: b'{"projection":true}\n',
    }


def _real_scientific_artifacts() -> tuple[dict[str, bytes], str]:
    power = importlib.import_module("cascade_pinn.evaluation.fh1_finite_cluster_power_lab")
    server = importlib.import_module("cascade_pinn.evaluation.fh1_finite_cluster_server_bundle")
    environment_raw = b'{"environment":"fh1-common-real-test"}\n'
    scenario = power.build_fh1_finite_cluster_power_scenario_v01(
        scenario_id="fh1-common-real-test",
        scenario_source_sha256="3" * 64,
        simulation_code_sha256="4" * 64,
        design_plan_sha256="1" * 64,
        compute_environment_record_raw=environment_raw,
        city_parent_cluster_counts=(("city-a", 2), ("city-b", 2)),
        city_failure_probability_multipliers=(("city-a", 1.0), ("city-b", 1.0)),
        city_unknown_probability_multipliers=(("city-a", 1.0), ("city-b", 1.0)),
        inference_cluster_level="PARENT_CLUSTER",
        dependence_analysis_mode="MATCHED_REFERENCE_STRUCTURE",
        successful_pair_brier_midpoint=0.5,
        city_beta_shape_a=2.0,
        city_beta_shape_b=2.0,
        city_shared_improvement_scale=0.0,
        parent_beta_shape_a=2.0,
        parent_beta_shape_b=2.0,
        parent_cluster_improvement_scale=0.1,
        structural_tie_probability=0.1,
        candidate_only_failure_probability=0.01,
        comparator_only_failure_probability=0.02,
        joint_failure_probability=0.01,
        unknown_endpoint_base_probability=0.0,
        unknown_endpoint_mnar_slope=0.0,
        unknown_endpoint_handling_rule="CURRENT_SCORE_BRIDGE_BLOCK_ANY_UNKNOWN",
        minimum_brier_reduction=0.05,
        target_brier_reduction=0.15,
        alpha=0.1,
        minimum_inference_clusters=4,
        maximum_candidate_failure_rate=0.5,
        monte_carlo_replicates=1,
        monte_carlo_seed=1729,
        monte_carlo_confidence_level=0.99,
        maximum_monte_carlo_error=0.99,
        minimum_evaluable_replicate_fraction=0.1,
        wcr_exact_rademacher_max_clusters=12,
        wcr_monte_carlo_draws=999,
    )
    result = power.run_fh1_finite_cluster_power_lab_v01(scenario)
    projection = server.build_fh1_finite_cluster_transport_projection_from_factory_result_v01(
        scenario=scenario,
        result=result,
    )
    projection_raw = projection.canonical_json_bytes()
    plan = _plan()
    plan["expected_comparison_key"] = json.loads(projection_raw)["comparison_key"]
    plan["reference_projection"] = {
        "file_name": common.REFERENCE_PROJECTION_FILE_NAME,
        "sha256": projection.semantic_projection_sha256,
    }
    plan_raw = _plan_raw(plan)
    comparison = server.compare_fh1_finite_cluster_server_semantic_projections_v01(
        projection,
        projection,
    )
    artifacts = {
        common.COMPUTE_ENVIRONMENT_FILE_NAME: environment_raw,
        common.REFERENCE_PROJECTION_FILE_NAME: projection_raw,
        common.REPLAY_PLAN_FILE_NAME: plan_raw,
        common.RESULT_FILE_NAME: result.canonical_json_bytes(),
        common.SCENARIO_FILE_NAME: scenario.canonical_json_bytes(),
        common.SEMANTIC_COMPARISON_FILE_NAME: comparison.canonical_json_bytes(),
        common.SEMANTIC_PROJECTION_FILE_NAME: projection_raw,
    }
    assert set(artifacts) == set(common.SCIENTIFIC_ARTIFACT_RELATIVE_PATHS)
    return artifacts, sha256_bytes(plan_raw)


def _receipt_bound_artifacts(plan_raw: bytes) -> dict[str, bytes]:
    scientific = _scientific_artifacts(plan_raw)
    scientific_manifest = common.build_fh1_scientific_artifact_manifest_v01(
        scientific,
        replay_plan_sha256=sha256_bytes(plan_raw),
    )
    artifacts = {
        **scientific,
        common.ENVIRONMENT_PAIR_FILE_NAME: _pair_raw(),
        common.ENVIRONMENT_POST_FILE_NAME: b'{"phase":"ENV_POST"}\n',
        common.ENVIRONMENT_WORKLOAD_FILE_NAME: b'{"workload":true}\n',
        common.SCIENTIFIC_MANIFEST_FILE_NAME: scientific_manifest,
        common.WORKLOAD_COMMAND_FILE_NAME: b'{"command":"fixed"}\n',
    }
    source_raws = {
        "commit.raw": b"6" * 40 + b"\n",
        "object_format.raw": b"sha1\n",
        "status.raw": b"",
        "tree.raw": b"tree\0",
        "top_level.raw": b"/repo\n",
    }
    artifacts.update(common.source_material_to_artifacts_v01(source_raws, phase="source_pre"))
    artifacts.update(common.source_material_to_artifacts_v01(source_raws, phase="source_post"))
    assert set(artifacts) == set(common.RUNNER_RECEIPT_BOUND_RELATIVE_PATHS)
    return artifacts


def _stub_receipt_raw_replay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        common,
        "_validated_environment_pair_summary",
        lambda *args, **kwargs: {
            "evidence_incompleteness_preserved": True,
            "formal_admission": False,
            "internal_consistency": True,
            "pair_sha256": "7" * 64,
            "raw_replay_complete": True,
            "reason_codes": ["GENERAL_V03_BLOCKER_RETAINED"],
        },
    )
    monkeypatch.setattr(
        common,
        "_validated_scientific_replay_summary",
        lambda *args, **kwargs: {
            "comparison_summary": {
                "comparability_mismatch_count": 0,
                "recursive_leaf_difference_count": 0,
                "semantic_difference_recorded": False,
                "status": "UNVERIFIED_TRANSPORT_ONLY",
            },
            "local_result_source_replay_verified": True,
            "numerical_adequacy": False,
            "reference_projection_manifest_verified": True,
            "scenario_materialization_verified": True,
        },
    )
    monkeypatch.setattr(
        common,
        "_validated_source_summary",
        lambda *args, **kwargs: {
            "clean_exact_head_pre_post_verified": True,
            "source_commit": "6" * 40,
            "source_pre_post_equal": True,
            "source_tree_sha256": "8" * 64,
        },
    )


def test_scientific_replay_evidence_is_bound_and_receipt_bytes_are_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub_receipt_raw_replay(monkeypatch)
    plan_raw = _plan_raw()
    plan_sha256 = sha256_bytes(plan_raw)
    bound = _receipt_bound_artifacts(plan_raw)
    scientific = {path: bound[path] for path in common.SCIENTIFIC_ARTIFACT_RELATIVE_PATHS}
    manifest_raw = bound[common.SCIENTIFIC_MANIFEST_FILE_NAME]
    manifest_sha256 = sha256_bytes(manifest_raw)
    evidence = common.replay_fh1_finite_cluster_scientific_artifacts_v01(
        scientific,
        replay_plan_sha256=plan_sha256,
    )
    from_evidence = common.build_fh1_runner_receipt_from_scientific_replay_v01(
        bound,
        replay_plan_sha256=plan_sha256,
        scientific_manifest_sha256=manifest_sha256,
        scientific_replay_evidence=evidence,
    )
    raw_only = common.build_fh1_runner_receipt_v01(
        bound,
        replay_plan_sha256=plan_sha256,
        scientific_manifest_sha256=manifest_sha256,
    )
    assert from_evidence == raw_only

    tampered = dict(bound)
    tampered[common.RESULT_FILE_NAME] += b" "
    tampered_scientific = {
        path: tampered[path] for path in common.SCIENTIFIC_ARTIFACT_RELATIVE_PATHS
    }
    tampered_manifest = common.build_fh1_scientific_artifact_manifest_v01(
        tampered_scientific,
        replay_plan_sha256=plan_sha256,
    )
    tampered[common.SCIENTIFIC_MANIFEST_FILE_NAME] = tampered_manifest
    with pytest.raises(ComputeAuditError, match="evidence binding differs"):
        common.build_fh1_runner_receipt_from_scientific_replay_v01(
            tampered,
            replay_plan_sha256=plan_sha256,
            scientific_manifest_sha256=sha256_bytes(tampered_manifest),
            scientific_replay_evidence=evidence,
        )


def test_raw_receipt_rejects_manifest_binding_before_numerical_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan_raw = _plan_raw()
    bound = _receipt_bound_artifacts(plan_raw)
    called = False

    def unexpected_replay(*_args: object, **_kwargs: object) -> object:
        nonlocal called
        called = True
        raise AssertionError("numerical replay must not run before manifest preflight")

    monkeypatch.setattr(
        common,
        "replay_fh1_finite_cluster_scientific_artifacts_v01",
        unexpected_replay,
    )
    with pytest.raises(ComputeAuditError, match="scientific-manifest binding mismatch"):
        common.build_fh1_runner_receipt_v01(
            bound,
            replay_plan_sha256=sha256_bytes(plan_raw),
            scientific_manifest_sha256="f" * 64,
        )
    assert called is False


def test_runner_scientific_core_executes_exactly_two_full_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected_artifacts, replay_plan_sha256 = _real_scientific_artifacts()
    power = importlib.import_module("cascade_pinn.evaluation.fh1_finite_cluster_power_lab")
    server = importlib.import_module("cascade_pinn.evaluation.fh1_finite_cluster_server_bundle")
    original_run = power.run_fh1_finite_cluster_power_lab_v01
    original_run_arm = power._run_arm
    run_calls: list[str] = []
    arm_calls: list[str] = []

    def counted_run(scenario: object) -> object:
        run_calls.append(scenario.scenario_sha256)
        return original_run(scenario)

    def counted_run_arm(*args: object, **kwargs: object) -> object:
        arm_calls.append(str(kwargs["arm"]))
        return original_run_arm(*args, **kwargs)

    monkeypatch.setattr(
        power,
        "run_fh1_finite_cluster_power_lab_v01",
        counted_run,
    )
    monkeypatch.setattr(power, "_run_arm", counted_run_arm)

    plan = common.load_fh1_finite_cluster_replay_plan_v01(
        expected_artifacts[common.REPLAY_PLAN_FILE_NAME],
        expected_plan_sha256=replay_plan_sha256,
    )
    reference = common.load_manifest_bound_reference_projection_v01(
        expected_artifacts[common.REFERENCE_PROJECTION_FILE_NAME],
        plan=plan,
    )
    key = plan["expected_comparison_key"]
    scenario = server.materialize_fh1_finite_cluster_power_scenario_from_server_projection_v01(
        reference,
        compute_environment_record_raw=expected_artifacts[common.COMPUTE_ENVIRONMENT_FILE_NAME],
        expected_design_plan_sha256=key["design_plan_sha256"],
        expected_scenario_source_sha256=key["scenario_source_sha256"],
        expected_simulation_code_sha256=key["simulation_code_sha256"],
        expected_monte_carlo_seed=key["monte_carlo_seed"],
        expected_scenario_configuration_sha256=key["scenario_configuration_sha256"],
    )
    result = power.run_fh1_finite_cluster_power_lab_v01(scenario)
    projection = server.build_fh1_finite_cluster_transport_projection_from_factory_result_v01(
        scenario=scenario,
        result=result,
    )
    comparison = server.compare_fh1_finite_cluster_server_semantic_projections_v01(
        reference,
        projection,
    )
    observed_artifacts = {
        common.COMPUTE_ENVIRONMENT_FILE_NAME: expected_artifacts[
            common.COMPUTE_ENVIRONMENT_FILE_NAME
        ],
        common.REFERENCE_PROJECTION_FILE_NAME: expected_artifacts[
            common.REFERENCE_PROJECTION_FILE_NAME
        ],
        common.REPLAY_PLAN_FILE_NAME: expected_artifacts[common.REPLAY_PLAN_FILE_NAME],
        common.RESULT_FILE_NAME: result.canonical_json_bytes(),
        common.SCENARIO_FILE_NAME: scenario.canonical_json_bytes(),
        common.SEMANTIC_COMPARISON_FILE_NAME: comparison.canonical_json_bytes(),
        common.SEMANTIC_PROJECTION_FILE_NAME: projection.canonical_json_bytes(),
    }
    assert observed_artifacts == expected_artifacts
    evidence = common.replay_fh1_finite_cluster_scientific_artifacts_v01(
        observed_artifacts,
        replay_plan_sha256=replay_plan_sha256,
    )
    summary = common._validate_scientific_replay_evidence_v01(
        evidence,
        artifacts=observed_artifacts,
        replay_plan_sha256=replay_plan_sha256,
    )

    assert len(run_calls) == 2
    assert arm_calls == [
        "boundary_null",
        "target_alternative",
        "boundary_null",
        "target_alternative",
    ]
    assert summary["local_result_source_replay_verified"] is True


def test_replay_plan_requires_independent_digest_and_exact_fixed_semantics() -> None:
    raw = _plan_raw()
    plan = common.load_fh1_finite_cluster_replay_plan_v01(
        raw,
        expected_plan_sha256=sha256_bytes(raw),
    )
    assert plan["formal_admission"] is False
    assert set(plan["authority"].values()) == {False}
    assert set(plan["pooling"].values()) == {False}

    with pytest.raises(ComputeAuditError, match="independent expected digest"):
        common.load_fh1_finite_cluster_replay_plan_v01(
            raw,
            expected_plan_sha256="f" * 64,
        )
    duplicate = raw.replace(b"{", b'{"schema_version":"duplicate",', 1)
    with pytest.raises(ComputeAuditError, match="duplicate JSON"):
        common.load_fh1_finite_cluster_replay_plan_v01(
            duplicate,
            expected_plan_sha256=sha256_bytes(duplicate),
        )


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (("reference_projection", "file_name", "other.json"), "file name differs"),
        (("expected_comparison_key", "monte_carlo_seed", -1), "at least 0"),
        (("authority", "scientific_claim_established", 0), "exact false"),
        (
            (
                "comparison_policy",
                "scientific_repeatability_assessment_available",
                True,
            ),
            "comparison policy drifted",
        ),
    ],
)
def test_replay_plan_rejects_aliases_and_identity_drift(
    mutation: tuple[str, str, object], message: str
) -> None:
    plan = _plan()
    section, field, value = mutation
    plan[section][field] = value  # type: ignore[index]
    raw = _plan_raw(plan)
    with pytest.raises(ComputeAuditError, match=message):
        common.load_fh1_finite_cluster_replay_plan_v01(
            raw,
            expected_plan_sha256=sha256_bytes(raw),
        )


def test_replay_plan_rejects_excessive_depth_before_schema_interpretation() -> None:
    raw = b'{"x":' + b"[" * 130 + b"0" + b"]" * 130 + b"}\n"
    with pytest.raises(ComputeAuditError, match="depth cap"):
        common.load_fh1_finite_cluster_replay_plan_v01(
            raw,
            expected_plan_sha256=sha256_bytes(raw),
        )


def test_manifests_and_runner_receipt_replay_all_exact_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _stub_receipt_raw_replay(monkeypatch)
    plan_raw = _plan_raw()
    bound = _receipt_bound_artifacts(plan_raw)
    scientific = {path: bound[path] for path in common.SCIENTIFIC_ARTIFACT_RELATIVE_PATHS}
    scientific_raw = bound[common.SCIENTIFIC_MANIFEST_FILE_NAME]
    common.replay_fh1_scientific_artifact_manifest_v01(
        scientific_raw,
        expected_manifest_sha256=sha256_bytes(scientific_raw),
        artifacts=scientific,
        expected_replay_plan_sha256=sha256_bytes(plan_raw),
    )
    receipt_raw = common.build_fh1_runner_receipt_v01(
        bound,
        replay_plan_sha256=sha256_bytes(plan_raw),
        scientific_manifest_sha256=sha256_bytes(scientific_raw),
    )
    receipt = common.load_fh1_runner_receipt_v01(
        receipt_raw,
        expected_receipt_sha256=sha256_bytes(receipt_raw),
        artifacts=bound,
        expected_replay_plan_sha256=sha256_bytes(plan_raw),
        expected_scientific_manifest_sha256=sha256_bytes(scientific_raw),
    )
    assert receipt["formal_admission"] is False
    assert receipt["replay"]["numerical_adequacy"] is False
    assert receipt["environment_evidence"]["raw_replay_complete"] is True

    pre_bundle = {**bound, common.RUNNER_RECEIPT_FILE_NAME: receipt_raw}
    bundle_raw = common.build_fh1_bundle_manifest_v01(
        pre_bundle,
        replay_plan_sha256=sha256_bytes(plan_raw),
        scientific_manifest_sha256=sha256_bytes(scientific_raw),
    )
    common.replay_fh1_bundle_manifest_v01(
        bundle_raw,
        expected_bundle_manifest_sha256=sha256_bytes(bundle_raw),
        artifacts=pre_bundle,
        expected_replay_plan_sha256=sha256_bytes(plan_raw),
        expected_scientific_manifest_sha256=sha256_bytes(scientific_raw),
    )

    changed = dict(pre_bundle)
    changed["source_pre/status.raw"] = b"dirty"
    with pytest.raises(ComputeAuditError, match="exact artifact bytes"):
        common.replay_fh1_bundle_manifest_v01(
            bundle_raw,
            expected_bundle_manifest_sha256=sha256_bytes(bundle_raw),
            artifacts=changed,
            expected_replay_plan_sha256=sha256_bytes(plan_raw),
            expected_scientific_manifest_sha256=sha256_bytes(scientific_raw),
        )


@pytest.mark.parametrize(
    "summary",
    [
        {
            "comparability_mismatch_count": False,
            "recursive_leaf_difference_count": 0,
            "semantic_difference_recorded": False,
            "status": "UNVERIFIED_TRANSPORT_ONLY",
        },
        {
            "comparability_mismatch_count": 0,
            "recursive_leaf_difference_count": True,
            "semantic_difference_recorded": True,
            "status": "UNVERIFIED_TRANSPORT_ONLY",
        },
        {
            "comparability_mismatch_count": 0,
            "recursive_leaf_difference_count": 1,
            "semantic_difference_recorded": False,
            "status": "UNVERIFIED_TRANSPORT_ONLY",
        },
    ],
)
def test_comparison_summary_rejects_bool_integer_aliases_and_false_leaf_claims(
    summary: dict[str, object],
) -> None:
    with pytest.raises(ComputeAuditError, match="valid comparable summary"):
        common._require_comparable_summary(summary, name="test comparison")


@pytest.mark.skipif(os.name == "nt", reason="filesystem mutation is Linux-only")
def test_stable_file_helpers_accept_real_path_subclass_and_detect_change(tmp_path: Path) -> None:
    path = tmp_path / "plan.json"
    path.write_bytes(_plan_raw())
    raw, signature = common.read_stable_regular_file_v01(path, name="plan")
    assert raw == path.read_bytes()
    common.require_stable_regular_file_v01(
        path,
        name="plan",
        expected_raw=raw,
        expected_signature=signature,
    )
    path.write_bytes(raw + b" ")
    with pytest.raises(ComputeAuditError, match="changed during"):
        common.require_stable_regular_file_v01(
            path,
            name="plan",
            expected_raw=raw,
            expected_signature=signature,
        )


@pytest.mark.skipif(os.name == "nt", reason="formal bundle publication is Linux-only")
def test_bundle_publication_writes_completion_last_and_never_overwrites(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_receipt_raw_replay(monkeypatch)
    plan_raw = _plan_raw()
    bound = _receipt_bound_artifacts(plan_raw)
    scientific_raw = bound[common.SCIENTIFIC_MANIFEST_FILE_NAME]
    receipt_raw = common.build_fh1_runner_receipt_v01(
        bound,
        replay_plan_sha256=sha256_bytes(plan_raw),
        scientific_manifest_sha256=sha256_bytes(scientific_raw),
    )
    artifacts = {**bound, common.RUNNER_RECEIPT_FILE_NAME: receipt_raw}
    bundle_raw = common.build_fh1_bundle_manifest_v01(
        artifacts,
        replay_plan_sha256=sha256_bytes(plan_raw),
        scientific_manifest_sha256=sha256_bytes(scientific_raw),
    )
    original = common.write_exclusive

    def fail_before_completion(path: Path, raw: bytes) -> None:
        if path.name == common.RUNNER_RECEIPT_FILE_NAME:
            raise ComputeAuditError("synthetic write failure")
        original(path, raw)

    monkeypatch.setattr(common, "write_exclusive", fail_before_completion)
    output = tmp_path / "bundle"
    with pytest.raises(ComputeAuditError, match="synthetic"):
        common.write_fh1_bundle_exclusive_v01(
            output,
            artifacts=artifacts,
            bundle_manifest_raw=bundle_raw,
        )
    assert output.is_dir()
    assert not (output / common.BUNDLE_MANIFEST_FILE_NAME).exists()
    with pytest.raises(ComputeAuditError, match="created exclusively"):
        common.write_fh1_bundle_exclusive_v01(
            output,
            artifacts=artifacts,
            bundle_manifest_raw=bundle_raw,
        )
