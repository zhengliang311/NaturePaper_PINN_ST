"""Array-only checks for the retained-trajectory summarizer; no simulator calls."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from scripts.summarize_m_core_pilot_v02 import ACTIVE_SETS, GRIDS, TOPOLOGIES, main, summarize


def _write_pilot(
    root: Path,
    amplitudes: tuple[float, ...],
    *,
    grids: tuple[str, ...] = GRIDS[:3],
    doses: tuple[float, ...] = (0.0, 0.5),
    comparison_id: str | None = None,
    recovery_id: str = "SHORT_LINEAR",
) -> list[dict]:
    cases = []
    for topology_index, topology in enumerate(TOPOLOGIES):
        for grid_index, grid in enumerate(grids):
            for epsilon in doses:
                case = {
                    "topology_id": topology,
                    "solver_grid_id": grid,
                    "epsilon": epsilon,
                    "operating_point_id": "U_ON_0_800_DEMAND",
                    "event_location_id": "PRIMARY_EXIT",
                    "recovery_id": recovery_id,
                }
                if comparison_id is not None:
                    case["comparison_id"] = comparison_id
                case_id = f"case-{topology_index}-{grid}-{epsilon}"
                cases.append({"case_id": case_id, "case": case})
                directory = root / case_id
                directory.mkdir()
                (directory / "case.json").write_text(json.dumps(case), encoding="utf-8")
                (directory / "summary.json").write_text('{"status":"SUCCESS"}', encoding="utf-8")
                refinement = 2 ** int(grid[1:])
                dt = 0.1 / refinement
                times = 2.0 + dt * np.arange(80 * refinement + 1, dtype=np.float64)
                cells = 4 * refinement
                density = np.zeros((times.size, 5, cells), dtype=np.float64)
                density[:, (0, 1, 4), :] = 0.2
                if epsilon:
                    density[:, 0, :] += (
                        amplitudes[grid_index] * (epsilon / 0.5) * (topology_index + 1)
                    )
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


def test_g3_multidose_summary_retains_all_pairs_and_successive_differences(
    tmp_path: Path,
) -> None:
    _write_pilot(
        tmp_path,
        (0.08, 0.07, 0.065),
        grids=("G1", "G2", "G3"),
        doses=(0.0, 0.18, 0.25, 0.5),
        comparison_id="MATCHED_UTILIZATION_DOSE",
    )
    report = summarize(tmp_path)
    assert report["status"] == "COMPLETE"
    assert report["case_status_counts"] == {"READABLE": 24}
    assert len(report["paired_responses"]) == 18
    assert len(report["dose_responses"]) == 6
    for response in report["dose_responses"]:
        assert response["doses"] == [0.0, 0.18, 0.25, 0.5]
        assert response["all_road_density_response_norm"]["observed_non_decreasing"] is True
        assert response["extra_total_time_spent"]["observed_non_decreasing"] is True
    finest = [
        row for row in report["grid_comparisons"] if row["first"] == "G2" and row["second"] == "G3"
    ]
    assert len(finest) == 6
    assert all(row["status"] == "COMPLETE" for row in finest)


def test_capacity_balance_reference_has_the_preselected_topology_thresholds() -> None:
    from scripts.summarize_m_core_pilot_v02 import _capacity_balance_reference

    common = {
        "comparison_id": "MATCHED_UTILIZATION_DOSE",
        "event_location_id": "PRIMARY_EXIT",
        "recovery_id": "SHORT_LINEAR",
    }
    off_quarter = _capacity_balance_reference(
        {**common, "topology_id": "MATCHED_RETURN_OFF", "epsilon": 0.25}
    )
    on_quarter = _capacity_balance_reference(
        {**common, "topology_id": "MATCHED_RETURN_ON", "epsilon": 0.25}
    )
    off_half = _capacity_balance_reference(
        {**common, "topology_id": "MATCHED_RETURN_OFF", "epsilon": 0.5}
    )
    on_half = _capacity_balance_reference(
        {**common, "topology_id": "MATCHED_RETURN_ON", "epsilon": 0.5}
    )
    assert off_quarter["capacity_loss_threshold"] == 0.4
    assert off_quarter["positive_capacity_deficit_mass"] == 0.0
    assert on_quarter["positive_capacity_deficit_mass"] == pytest.approx(0.02625)
    assert on_quarter["queue_time_integral"] == pytest.approx(0.04622395833333333)
    assert off_half["positive_capacity_deficit_mass"] == pytest.approx(0.0525)
    assert off_half["queue_time_integral"] == pytest.approx(0.09244791666666666)
    assert on_half["positive_capacity_deficit_mass"] == pytest.approx(0.1725)
    assert on_half["queue_time_integral"] == pytest.approx(0.5807291666666667)


@pytest.mark.parametrize(
    ("topology", "epsilon", "peak", "deficit_end", "clear_time"),
    [
        ("MATCHED_RETURN_OFF", 0.0, 0.0, None, 2.0),
        ("MATCHED_RETURN_ON", 0.0, 0.0, None, 2.0),
        ("MATCHED_RETURN_OFF", 0.25, 0.0, None, 2.0),
        ("MATCHED_RETURN_ON", 0.25, 0.03, 4.8, 6.759591794226542),
        ("MATCHED_RETURN_OFF", 0.5, 0.06, 4.8, 6.759591794226542),
        ("MATCHED_RETURN_ON", 0.5, 0.24, 6.4, 12.0),
        ("MATCHED_RETURN_OFF", 0.8, 0.30, 6.0, 10.0),
        ("MATCHED_RETURN_ON", 0.8, 0.525, 7.0, 18.0),
    ],
)
def test_long_recovery_reference_distinguishes_deficit_end_from_queue_clearance(
    topology: str, epsilon: float, peak: float, deficit_end: float | None, clear_time: float
) -> None:
    from scripts.summarize_m_core_pilot_v02 import _capacity_balance_reference

    result = _capacity_balance_reference(
        {
            "comparison_id": "MATCHED_UTILIZATION_LONG_RECOVERY",
            "topology_id": topology,
            "epsilon": epsilon,
            "event_location_id": "PRIMARY_EXIT",
            "recovery_id": "LONG_LINEAR",
        }
    )
    assert result["queue_peak"] == pytest.approx(peak)
    assert result["positive_capacity_deficit_mass"] == pytest.approx(peak)
    assert result["clear_time"] == pytest.approx(clear_time)
    if deficit_end is None:
        assert result["status"] == "NO_AGGREGATE_CAPACITY_DEFICIT"
        assert result["queue_time_integral"] == 0.0
        assert "positive_deficit_end_time" not in result
    else:
        assert result["status"] == "POSITIVE_AGGREGATE_CAPACITY_DEFICIT"
        assert result["positive_deficit_end_time"] == pytest.approx(deficit_end)
        assert deficit_end < 8.0 and deficit_end < clear_time
    if topology == "MATCHED_RETURN_ON" and epsilon == 0.8:
        # The analytic area includes clearance at t=18, not just retained t<=10.
        assert result["queue_time_integral"] == pytest.approx(14.0 / 3.0)


def test_long_recovery_summary_pairs_all_doses_and_uses_its_own_capacity_norm(
    tmp_path: Path,
) -> None:
    _write_pilot(
        tmp_path,
        (0.04, 0.035),
        grids=("G2", "G3"),
        doses=(0.0, 0.25, 0.5, 0.8),
        comparison_id="MATCHED_UTILIZATION_LONG_RECOVERY",
        recovery_id="LONG_LINEAR",
    )
    report = summarize(tmp_path)
    assert report["status"] == "COMPLETE"
    assert report["case_status_counts"] == {"READABLE": 16}
    assert len(report["paired_responses"]) == 12
    assert len(report["dose_responses"]) == 4
    for response in report["dose_responses"]:
        assert response["doses"] == [0.0, 0.25, 0.5, 0.8]
    for pair in report["paired_responses"]:
        expected = 0.25 * pair["case"]["epsilon"] * math.sqrt(19.0 / 24.0)
        for response in pair["directional_responses"].values():
            assert response["denominator"] == pytest.approx(expected)
    finest = [
        row for row in report["grid_comparisons"] if row["first"] == "G2" and row["second"] == "G3"
    ]
    assert len(finest) == 6
    assert all(row["status"] == "COMPLETE" for row in finest)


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
