from __future__ import annotations

import copy
import hashlib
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
            "monte_carlo_seed": 0,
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
        "run_id": "fh1-security-test",
        "schema_version": common.REPLAY_PLAN_SCHEMA_VERSION,
        "source_commit": "6" * 40,
        "workload_id": "fh1-security-workload",
    }


def _load_plan(plan: dict[str, object]) -> dict[str, object]:
    raw = canonical_json_bytes(plan)
    return common.load_fh1_finite_cluster_replay_plan_v01(
        raw,
        expected_plan_sha256=sha256_bytes(raw),
    )


def _bundle_artifacts() -> dict[str, bytes]:
    artifacts = {
        path: b"synthetic-artifact\n" for path in common.PRE_BUNDLE_ARTIFACT_RELATIVE_PATHS
    }
    artifacts[common.REPLAY_PLAN_FILE_NAME] = canonical_json_bytes(_plan())
    artifacts["source_pre/status.raw"] = b""
    artifacts["source_post/status.raw"] = b""
    artifacts[common.SCIENTIFIC_MANIFEST_FILE_NAME] = b'{"synthetic":true}\n'
    return artifacts


def _source_material(commit: str = "6" * 40) -> dict[str, bytes]:
    blob = b"x"
    blob_id = hashlib.sha1(b"blob 1\0" + blob).hexdigest()
    return {
        "commit.raw": f"{commit}\n".encode("ascii"),
        "object_format.raw": b"sha1\n",
        "status.raw": b"",
        "tree.raw": f"100644 blob {blob_id}\tsrc/synthetic.py\0".encode("ascii"),
        "top_level.raw": b"/synthetic/repository\n",
    }


def test_plan_loader_requires_independent_digest_and_canonical_unique_json() -> None:
    raw = canonical_json_bytes(_plan())
    assert (
        common.load_fh1_finite_cluster_replay_plan_v01(
            raw,
            expected_plan_sha256=sha256_bytes(raw),
        )["formal_admission"]
        is False
    )

    with pytest.raises(ComputeAuditError, match="independent expected digest"):
        common.load_fh1_finite_cluster_replay_plan_v01(
            raw,
            expected_plan_sha256="f" * 64,
        )

    duplicate = raw.replace(
        b"{",
        b'{"schema_version":"duplicate",',
        1,
    )
    with pytest.raises(ComputeAuditError, match="duplicate JSON"):
        common.load_fh1_finite_cluster_replay_plan_v01(
            duplicate,
            expected_plan_sha256=sha256_bytes(duplicate),
        )

    pretty = json.dumps(_plan(), indent=2, sort_keys=True).encode("utf-8")
    with pytest.raises(ComputeAuditError, match="canonical JSON"):
        common.load_fh1_finite_cluster_replay_plan_v01(
            pretty,
            expected_plan_sha256=sha256_bytes(pretty),
        )


@pytest.mark.parametrize(
    ("mutator", "message"),
    [
        (
            lambda plan: plan["expected_comparison_key"].__setitem__("monte_carlo_seed", False),
            "exact integer",
        ),
        (
            lambda plan: plan["expected_comparison_key"].__setitem__("monte_carlo_seed", -1),
            "at least 0",
        ),
        (
            lambda plan: plan["reference_projection"].__setitem__("file_name", "other.json"),
            "fixed contract",
        ),
        (
            lambda plan: plan["execution_policy"].__setitem__(
                "pycache_prefix_policy", "USE_REPOSITORY_PYCACHE"
            ),
            "execution policy",
        ),
        (
            lambda plan: plan["authority"].__setitem__("publication_claim_authorized", True),
            "exact false",
        ),
        (
            lambda plan: plan["pooling"].__setitem__("semantic_comparison_is_aggregation", True),
            "exact false",
        ),
    ],
)
def test_plan_loader_rejects_type_aliases_and_weakened_safety_semantics(
    mutator: object,
    message: str,
) -> None:
    plan = copy.deepcopy(_plan())
    mutator(plan)  # type: ignore[operator]
    with pytest.raises(ComputeAuditError, match=message):
        _load_plan(plan)


def test_plan_output_inventory_is_exact_and_cannot_be_self_selected() -> None:
    missing = copy.deepcopy(_plan())
    missing["required_output_relative_paths"].pop()  # type: ignore[union-attr]
    with pytest.raises(ComputeAuditError, match="inventory"):
        _load_plan(missing)

    extra = copy.deepcopy(_plan())
    extra["required_output_relative_paths"].append("extra.json")  # type: ignore[union-attr]
    with pytest.raises(ComputeAuditError, match="inventory"):
        _load_plan(extra)


def test_source_material_round_trip_retains_empty_clean_status() -> None:
    source = _source_material()
    artifacts = common.source_material_to_artifacts_v01(source, phase="source_pre")
    assert artifacts["source_pre/status.raw"] == b""
    assert (
        common.source_material_from_artifacts_v01(
            artifacts,
            phase="source_pre",
        )
        == source
    )

    incomplete = dict(source)
    incomplete.pop("tree.raw")
    with pytest.raises(ComputeAuditError, match="file set"):
        common.source_material_to_artifacts_v01(incomplete, phase="source_pre")


def test_bundle_manifest_is_acyclic_and_replays_nested_exact_bytes() -> None:
    artifacts = _bundle_artifacts()
    plan_sha256 = sha256_bytes(artifacts[common.REPLAY_PLAN_FILE_NAME])
    scientific_sha256 = sha256_bytes(artifacts[common.SCIENTIFIC_MANIFEST_FILE_NAME])
    manifest_raw = common.build_fh1_bundle_manifest_v01(
        artifacts,
        replay_plan_sha256=plan_sha256,
        scientific_manifest_sha256=scientific_sha256,
    )
    replay = common.replay_fh1_bundle_manifest_v01(
        manifest_raw,
        expected_bundle_manifest_sha256=sha256_bytes(manifest_raw),
        artifacts=artifacts,
        expected_replay_plan_sha256=plan_sha256,
        expected_scientific_manifest_sha256=scientific_sha256,
    )
    assert replay["complete"] is True
    assert common.BUNDLE_MANIFEST_FILE_NAME not in {
        entry["relative_path"] for entry in replay["artifacts"]
    }
    assert "source_pre/status.raw" in {entry["relative_path"] for entry in replay["artifacts"]}

    tampered = dict(artifacts)
    tampered[common.RESULT_FILE_NAME] += b"tampered"
    with pytest.raises(ComputeAuditError, match="artifact bytes"):
        common.replay_fh1_bundle_manifest_v01(
            manifest_raw,
            expected_bundle_manifest_sha256=sha256_bytes(manifest_raw),
            artifacts=tampered,
            expected_replay_plan_sha256=plan_sha256,
            expected_scientific_manifest_sha256=scientific_sha256,
        )


@pytest.mark.skipif(os.name == "nt", reason="formal bundle publication is Linux-only")
def test_bundle_publication_creates_nested_sources_and_completion_marker_last(
    tmp_path: Path,
) -> None:
    artifacts = _bundle_artifacts()
    plan_sha256 = sha256_bytes(artifacts[common.REPLAY_PLAN_FILE_NAME])
    scientific_sha256 = sha256_bytes(artifacts[common.SCIENTIFIC_MANIFEST_FILE_NAME])
    manifest_raw = common.build_fh1_bundle_manifest_v01(
        artifacts,
        replay_plan_sha256=plan_sha256,
        scientific_manifest_sha256=scientific_sha256,
    )
    output = tmp_path / "bundle"
    common.write_fh1_bundle_exclusive_v01(
        output,
        artifacts=artifacts,
        bundle_manifest_raw=manifest_raw,
    )
    assert (output / "source_pre" / "status.raw").read_bytes() == b""
    assert (output / common.BUNDLE_MANIFEST_FILE_NAME).read_bytes() == manifest_raw
    with pytest.raises(ComputeAuditError, match="exclusively"):
        common.write_fh1_bundle_exclusive_v01(
            output,
            artifacts=artifacts,
            bundle_manifest_raw=manifest_raw,
        )


def test_stable_reader_accepts_concrete_platform_path_subclass() -> None:
    source = Path(__file__).resolve()
    raw, signature = common.read_stable_regular_file_v01(source, name="test input")
    assert raw == source.read_bytes()
    common.require_stable_regular_file_v01(
        source,
        name="test input",
        expected_raw=raw,
        expected_signature=signature,
    )


@pytest.mark.skipif(os.name == "nt", reason="formal hard-link rejection is Linux-only")
def test_stable_reader_rejects_hard_links(tmp_path: Path) -> None:
    source = tmp_path / "input.json"
    source.write_bytes(b"{}\n")
    linked = tmp_path / "linked.json"
    try:
        os.link(source, linked)
    except OSError:
        pytest.skip("hard links are unavailable on this test host")
    with pytest.raises(ComputeAuditError, match="hard links"):
        common.read_stable_regular_file_v01(source, name="hard-linked input")
