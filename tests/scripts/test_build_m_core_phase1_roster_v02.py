from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Any

import pytest

import scripts.build_m_core_phase1_roster_v02 as runner
from cascade_pinn.mechanisms import m_core_phase1_roster_v02 as roster


@pytest.fixture
def local_tmp_path() -> Path:
    path = Path.cwd() / f".test-mcore-phase1-roster-{uuid.uuid4().hex}"
    try:
        yield path
    finally:
        if path.exists():
            shutil.rmtree(path)


def _reseal_row(row: dict[str, Any]) -> None:
    row.pop("row_content_sha256", None)
    row["row_content_sha256"] = roster._sha256(roster._canonical_bytes(row))


def _rewrite_and_reseal_manifest(bundle: Path, filename: str, rows: list[dict[str, Any]]) -> None:
    payload = roster._jsonl_bytes(rows)
    (bundle / filename).write_bytes(payload)
    manifest = json.loads((bundle / "manifest.json").read_bytes())
    artifact = next(row for row in manifest["artifacts"] if row["filename"] == filename)
    artifact["row_count"] = len(rows)
    artifact["byte_count"] = len(payload)
    artifact["sha256"] = roster._sha256(payload)
    manifest["bundle_content_sha256"] = roster._sha256(
        roster._canonical_bytes(manifest["artifacts"])
    )
    manifest.pop("manifest_content_sha256")
    manifest["manifest_content_sha256"] = roster._sha256(roster._canonical_bytes(manifest))
    (bundle / "manifest.json").write_bytes(roster._canonical_bytes(manifest))


def test_runner_builds_and_validates_strict_six_file_bundle(local_tmp_path: Path) -> None:
    manifest = runner.execute(output_directory=local_tmp_path)

    assert manifest["status"] == roster.ROSTER_STATUS
    assert manifest["execution_authorized"] is False
    assert manifest["expected_counts"]["execution_rows"] == 2983
    assert manifest["expected_counts"]["maximum_full_sensitivity_keys"] == 572736
    assert manifest["g3_selection"]["selection_count"] == 95
    assert set(path.name for path in local_tmp_path.iterdir()) == {
        "manifest.json",
        "logical_rows.jsonl",
        "canonical_scenarios.jsonl",
        "execution_rows.jsonl",
        "measurement_definitions.jsonl",
        "primary_template.jsonl",
    }
    for path in local_tmp_path.iterdir():
        raw = path.read_bytes()
        assert raw.endswith(b"\n")
        assert not raw.endswith(b"\n\n")
        assert b"\r" not in raw
        assert not raw.startswith(b"\xef\xbb\xbf")
    assert runner.execute(output_directory=local_tmp_path, validate_only=True) == manifest


def test_validator_rejects_semantic_tamper_even_after_all_hashes_are_recomputed(
    local_tmp_path: Path,
) -> None:
    runner.execute(output_directory=local_tmp_path)
    path = local_tmp_path / "logical_rows.jsonl"
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    target = next(row for row in rows if row["retained_state"] == "UNRESOLVED")
    target["retained_state"] = "NOT_APPLICABLE"
    target["classification_reason"] = "FORGED_STRUCTURAL_REASON"
    target["canonical_scenario_id"] = None
    _reseal_row(target)
    _rewrite_and_reseal_manifest(local_tmp_path, path.name, rows)

    with pytest.raises(
        roster.MCorePhase1RosterValidationError,
        match="independently reconstructed roster",
    ):
        roster.validate_m_core_phase1_roster_bundle_v02(local_tmp_path)


def test_validator_rejects_rehashed_g3_rank_boundary_tamper(local_tmp_path: Path) -> None:
    runner.execute(output_directory=local_tmp_path)
    path = local_tmp_path / "execution_rows.jsonl"
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    target = next(row for row in rows if row["solver_grid_id"] == "G3")
    target["g3_candidate_rank"] = 96
    _reseal_row(target)
    _rewrite_and_reseal_manifest(local_tmp_path, path.name, rows)

    with pytest.raises(roster.MCorePhase1RosterValidationError):
        roster.validate_m_core_phase1_roster_bundle_v02(local_tmp_path)


def test_validator_rejects_duplicate_manifest_keys(local_tmp_path: Path) -> None:
    runner.execute(output_directory=local_tmp_path)
    (local_tmp_path / "manifest.json").write_bytes(b'{"status":"x","status":"y"}\n')

    with pytest.raises(roster.MCorePhase1RosterValidationError, match="duplicate JSON"):
        roster.validate_m_core_phase1_roster_bundle_v02(local_tmp_path)


def test_validator_rejects_noncanonical_jsonl_and_extra_files(local_tmp_path: Path) -> None:
    runner.execute(output_directory=local_tmp_path)
    path = local_tmp_path / "measurement_definitions.jsonl"
    first, *remaining = path.read_bytes().splitlines()
    parsed = json.loads(first)
    pretty = json.dumps(parsed, indent=2).encode("utf-8")
    path.write_bytes(pretty + b"\n" + b"\n".join(remaining) + b"\n")
    with pytest.raises(roster.MCorePhase1RosterValidationError):
        roster.validate_m_core_phase1_roster_bundle_v02(local_tmp_path)


def test_builder_refuses_overwrite_and_validate_only_requires_exact_boolean(
    local_tmp_path: Path,
) -> None:
    runner.execute(output_directory=local_tmp_path)
    with pytest.raises(roster.MCorePhase1RosterWriteError):
        roster.build_m_core_phase1_roster_bundle_v02(local_tmp_path)
    with pytest.raises(TypeError, match="exact boolean"):
        runner.execute(output_directory=local_tmp_path, validate_only=1)  # type: ignore[arg-type]
