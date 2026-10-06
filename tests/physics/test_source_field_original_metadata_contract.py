"""Artificial metadata only: the original curve file has no source commit."""

from copy import deepcopy
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_t1_continuous_source_field_coverage as independent  # noqa: E402


def metadata_fixture():
    path = ROOT / "artificial-metadata-only" / "boundary-evidence.json"
    arms = ["NO_EVENT", "EVENT_RECOVERY"]
    config = {"arms": arms, "origin_source_commit": "original-boundary",
              "origin_geometry_source_commit": "original-geometry",
              "origin_jump_source_commit": "original-jump",
              "origin_bands_source_commit": "original-bands",
              "origin_evidence_filename": "boundary-evidence.json"}
    raw = {"scope": "original-boundary-scope", "arms": {
        arm: {"entering_segments": [{}], "exiting_segments": [{}]} for arm in arms}}
    summary = {"scope": raw["scope"], "source_commit": config["origin_source_commit"],
               "scientific_status": "BOUNDARIES_CLOSED_FRONT_LINEAGE_PARTIAL",
               "arms": {arm: {"boundary_status": "BOUNDARIES_CLOSED",
                              "boundary_segment_counts": {"entering": 1, "exiting": 1}}
                        for arm in arms}}
    inputs = {"evidence": raw, "coverage": {"source_evidence": str(path)}}
    for key, value in (("graph", "original-geometry"), ("lineage", "original-jump"),
                       ("bands", "original-bands")):
        inputs[key] = {"source_commit": value, "source_evidence": str(path)}
    return inputs, config, summary, path


def test_original_curve_contract_uses_summary_commit_without_altering_raw():
    inputs, config, summary, path = metadata_fixture()
    original = deepcopy(inputs)
    assert "source_commit" not in inputs["evidence"]
    verifier = independent.CoverageReadout()
    independent.check_registered_sources(inputs, config, summary, path, verifier)
    assert all(verifier.checks.values())
    assert inputs == original


@pytest.mark.parametrize("mutation,condition", [
    ("commit", "registered_boundary_summary_commit_and_completion"),
    ("completion", "registered_boundary_summary_commit_and_completion"),
    ("scope", "registered_boundary_summary_commit_and_completion"),
    ("arms", "boundary_summary_matches_original_arms"),
    ("segments", "boundary_summary_matches_original_segments"),
    ("arm_status", "boundary_summary_matches_original_segments"),
    ("geometry_commit", "registered_original_sources"),
    ("boundary_reference", "existing_sources_reference_same_boundary"),
])
def test_changed_or_incomplete_original_metadata_is_rejected(mutation, condition):
    inputs, config, summary, path = metadata_fixture()
    if mutation == "commit":
        summary["source_commit"] = "different-source"
    elif mutation == "completion":
        summary["scientific_status"] = "BOUNDARY_OR_READOUT_UNRESOLVED"
    elif mutation == "scope":
        summary["scope"] = "different-scope"
    elif mutation == "arms":
        summary["arms"].pop("EVENT_RECOVERY")
    elif mutation == "segments":
        summary["arms"]["NO_EVENT"]["boundary_segment_counts"]["entering"] = 2
    elif mutation == "arm_status":
        summary["arms"]["NO_EVENT"]["boundary_status"] = "UNRESOLVED"
    elif mutation == "geometry_commit":
        inputs["graph"]["source_commit"] = "different-geometry"
    else:
        inputs["coverage"]["source_evidence"] = str(path.with_name("other-boundary.json"))
    with pytest.raises(ValueError, match=condition):
        independent.check_registered_sources(inputs, config, summary, path,
                                             independent.CoverageReadout())


def test_missing_summary_commit_is_not_defaulted_to_a_success():
    inputs, config, summary, path = metadata_fixture()
    del summary["source_commit"]
    with pytest.raises(KeyError, match="source_commit"):
        independent.check_registered_sources(inputs, config, summary, path,
                                             independent.CoverageReadout())
