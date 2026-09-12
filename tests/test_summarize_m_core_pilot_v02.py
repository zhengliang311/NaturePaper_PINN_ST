"""Array-only checks for the retained-trajectory summarizer; no simulator calls."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from scripts.summarize_m_core_pilot_v02 import ACTIVE_SETS, GRIDS, TOPOLOGIES, main, summarize


def _write_pilot(root: Path, amplitudes: tuple[float, float, float]) -> list[dict]:
    cases = []
    for topology_index, topology in enumerate(TOPOLOGIES):
        for grid_index, grid in enumerate(GRIDS):
            for epsilon in (0.0, 0.5):
                case = {
                    "topology_id": topology,
                    "solver_grid_id": grid,
                    "epsilon": epsilon,
                    "operating_point_id": "U_ON_0_800_DEMAND",
                    "event_location_id": "PRIMARY_EXIT",
                    "recovery_id": "SHORT_LINEAR",
                }
                case_id = f"case-{topology_index}-{grid}-{epsilon}"
                cases.append({"case_id": case_id, "case": case})
                directory = root / case_id
                directory.mkdir()
                (directory / "case.json").write_text(json.dumps(case), encoding="utf-8")
                (directory / "summary.json").write_text('{"status":"SUCCESS"}', encoding="utf-8")
                dt = 0.1 / 2**grid_index
                times = 2.0 + dt * np.arange(80 * 2**grid_index + 1, dtype=np.float64)
                cells = 4 * 2**grid_index
                density = np.zeros((times.size, 5, cells), dtype=np.float64)
                density[:, (0, 1, 4), :] = 0.2
                if epsilon:
                    density[:, 0, :] += amplitudes[grid_index] * (topology_index + 1)
                np.savez(
                    directory / "trajectories.npz",
                    analysis_times=times,
                    analysis_density=density,
                    analysis_queue=np.zeros(times.size),
                    analysis_network_mass=density.sum(axis=(1, 2)) / cells,
                    analysis_admitted=np.full(times.size - 1, 0.2),
                    analysis_sink_discharge=np.full((times.size - 1, 2), 0.1),
                )
    (root / "plan.json").write_text(json.dumps({"cases": cases}), encoding="utf-8")
    return cases


def test_physical_capacity_denominator_and_signed_topology_grid_differences(tmp_path: Path) -> None:
    _write_pilot(tmp_path, (0.1, 0.08, 0.07))
    report = summarize(tmp_path)
    assert report["status"] == "COMPLETE"
    assert report["case_status_counts"] == {"READABLE": 12}
    denominator = 0.25 * 0.5 * math.sqrt(7.0 / 12.0)
    first = report["paired_responses"][0]
    for active_set in ACTIVE_SETS:
        result = first["directional_responses"][active_set]
        assert result["numerator"] == pytest.approx(0.1)
        assert result["denominator"] == pytest.approx(denominator)
        assert result["value"] == pytest.approx(0.1 / denominator)
    contrast = report["topology_contrasts"][0]["directional_response_differences"][ACTIVE_SETS[0]]
    assert contrast["second_minus_first"] == pytest.approx(0.1 / denominator)
    grid = report["grid_comparisons"][0]["directional_response_differences"][ACTIVE_SETS[0]]
    assert grid["second_minus_first"] == pytest.approx(-0.02 / denominator)
    assert grid["absolute_difference"] == pytest.approx(0.02 / denominator)
    assert grid["relative_absolute_difference_to_first"] == pytest.approx(0.2)


def test_missing_failed_and_invalid_cases_remain_visible(tmp_path: Path) -> None:
    cases = _write_pilot(tmp_path, (0.1, 0.08, 0.07))
    (tmp_path / cases[0]["case_id"] / "trajectories.npz").unlink()
    (tmp_path / cases[2]["case_id"] / "summary.json").write_text(
        '{"status":"FAILED","error_type":"RuntimeError","message":"solver failed"}',
        encoding="utf-8",
    )
    (tmp_path / cases[4]["case_id"] / "case.json").write_text("{}", encoding="utf-8")
    report = summarize(tmp_path)
    assert report["status"] == "INCOMPLETE"
    assert len(report["cases"]) == 12
    assert report["case_status_counts"] == {
        "MISSING": 1,
        "READABLE": 9,
        "NOT_SUCCESSFUL": 1,
        "INVALID": 1,
    }
    assert [row["status"] for row in report["paired_responses"][:3]] == ["UNAVAILABLE"] * 3
    assert report["cases"][2]["source_status"] == "FAILED"
    assert report["cases"][2]["failure"] == {
        "error_type": "RuntimeError",
        "message": "solver failed",
    }


def test_zero_coarse_response_has_no_relative_ratio_and_output_is_exclusive(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_pilot(tmp_path, (0.0, 0.08, 0.07))
    report = summarize(tmp_path)
    difference = report["grid_comparisons"][0]["directional_response_differences"][ACTIVE_SETS[0]]
    assert difference["first_value"] == 0.0
    assert difference["relative_absolute_difference_to_first"] is None
    assert difference["relative_difference_status"] == "ZERO_REFERENCE"
    destination = tmp_path / "paired-summary.json"
    assert main([str(tmp_path), "--output", str(destination)]) == 0
    capsys.readouterr()
    with pytest.raises(FileExistsError):
        main([str(tmp_path), "--output", str(destination)])
    assert json.loads(destination.read_text(encoding="utf-8"))["status"] == "COMPLETE"
