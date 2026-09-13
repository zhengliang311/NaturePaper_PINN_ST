from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cascade_pinn.mechanisms.m_core_recirculation_cut_pilot_v01 import (
    LINK_ORDER,
    RecirculationCutCase,
)

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "run_m_core_recirculation_cut_pilot_v01.py"
)
SPEC = importlib.util.spec_from_file_location("run_m_core_recirculation_cut_pilot_v01", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
subject = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(subject)


def test_plan_has_fixed_cut_matrix_and_exact_budgets() -> None:
    plan = subject.build_plan("source")
    cases = plan["cases"]
    expected = [
        (grid, structure, epsilon)
        for grid in ("G2", "G3")
        for structure in subject.RESTRICTION_STRUCTURE_IDS
        for epsilon in (0.0, 0.8)
    ]
    assert [
        (
            item["case"]["solver_grid_id"],
            item["case"]["restriction_structure_id"],
            item["case"]["epsilon"],
        )
        for item in cases
    ] == expected
    assert all(item["case"]["topology_id"] == subject.TOPOLOGY_ID for item in cases)
    assert all(
        isinstance(RecirculationCutCase(**item["case"]), RecirculationCutCase)
        for item in cases
    )
    assert len(cases) == len({item["case_id"] for item in cases}) == 12
    assert plan["budget"] == {
        "case_count": 12,
        "network_steps": 23040,
        "cell_updates": 3686400,
    }
    assert plan["regression_sentinel_budget"]["case_count"] == 2
    assert plan["total_execution_budget"] == {
        "case_count": 14,
        "network_steps": 26880,
        "cell_updates": 4300800,
    }


def _segment(start: float) -> SimpleNamespace:
    cells = {
        link: (1 if link in ("INDEPENDENT_FEED", "FEEDBACK_RETURN") else 2)
        for link in LINK_ORDER
    }
    return SimpleNamespace(
        times=np.asarray([start, start + 1.0, start + 2.0], dtype=np.float64),
        link_densities={
            link: np.full((3, count), 0.2, dtype=np.float64) for link, count in cells.items()
        },
        queues=np.asarray([[1.0, 2.0], [2.0, 1.0], [0.0, 0.0]], dtype=np.float64)[:, :, None],
        reconstructed_network_mass=np.asarray([1.0, 2.0, 3.0], dtype=np.float64),
        admitted_rates=np.asarray([[0.2, 0.3], [0.3, 0.2]], dtype=np.float64)[:, :, None],
        sink_discharge_rates=np.asarray(
            [[0.1, 0.0, 0.2], [0.2, 0.0, 0.3]], dtype=np.float64
        )[:, :, None],
        arrival_rates=np.asarray([[0.4, 0.4], [0.6, 0.6]], dtype=np.float64)[:, :, None],
        step_start_available_rates=np.asarray(
            [[0.8, 0.7], [0.9, 0.6]], dtype=np.float64
        )[:, :, None],
        augmented_mass_ledger=SimpleNamespace(
            step_residuals=np.asarray([0.0, 1e-12], dtype=np.float64),
            cumulative_residuals=np.asarray([0.0, 1e-12], dtype=np.float64),
        ),
        solver_independent_mass_difference=np.asarray([0.0, 1e-12, 0.0], dtype=np.float64),
        network_result=SimpleNamespace(
            link_fluxes={
                link: np.zeros((2, count + 1), dtype=np.float64)
                for link, count in cells.items()
            }
        ),
    )


def test_retention_preserves_variable_link_cells_and_both_source_queues(tmp_path: Path) -> None:
    links = tuple(
        SimpleNamespace(
            link_id=link,
            n_cells=(1 if link in ("INDEPENDENT_FEED", "FEEDBACK_RETURN") else 2),
            dx=0.5,
            fd=SimpleNamespace(jam_density=1.0),
        )
        for link in LINK_ORDER
    )
    result = SimpleNamespace(
        inputs=SimpleNamespace(
            network=SimpleNamespace(links=links),
            source_arrival_rates={"SOURCE": 0.2, "INDEPENDENT_FEED": 0.2},
            lane_counts={link: 1 for link in LINK_ORDER},
        ),
        pre_event=_segment(0.0),
        analysis=_segment(2.0),
    )
    retained = subject.retain_result(result, tmp_path)
    assert retained["budget"] == {
        "case_count": 1,
        "segment_count": 2,
        "network_steps": 4,
        "cell_updates": 48,
    }
    with np.load(tmp_path / "trajectories.npz", allow_pickle=False) as stored:
        assert stored["analysis_queues"].shape == (3, 2)
        assert stored["analysis_density_SOURCE"].shape == (3, 2)
        assert stored["analysis_density_FEEDBACK_RETURN"].shape == (3, 1)
    assert retained["metrics"]["analysis"]["queue_time_integral_by_source"] == {
        "SOURCE": pytest.approx(2.5),
        "INDEPENDENT_FEED": pytest.approx(2.0),
    }


def _write_regression_case(path: Path, *, changed: bool = False) -> None:
    path.mkdir(parents=True)
    (path / "case.json").write_text(json.dumps({"case": "sentinel"}), encoding="utf-8")
    (path / "summary.json").write_text(
        json.dumps(
            {
                "status": "SUCCESS",
                "source_arrival_rate": 0.2,
                "lane_counts": {"SOURCE": 1},
                "metrics": {"value": 1.0},
                "budget": {"network_steps": 1},
            }
        ),
        encoding="utf-8",
    )
    np.savez_compressed(path / "trajectories.npz", density=np.asarray([2.0 if changed else 1.0]))


def test_single_source_regression_detects_any_changed_trajectory(tmp_path: Path) -> None:
    reference = tmp_path / "reference"
    candidate = tmp_path / "candidate"
    _write_regression_case(reference)
    _write_regression_case(candidate)
    assert subject.compare_single_source_regression(candidate, reference)["status"] == "MATCH"
    (candidate / "trajectories.npz").unlink()
    np.savez_compressed(candidate / "trajectories.npz", density=np.asarray([2.0]))
    report = subject.compare_single_source_regression(candidate, reference)
    assert report["status"] == "MISMATCH"
    assert report["differing_array_names"] == ["density"]


def test_failed_regression_stops_before_cut_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        subject,
        "launch_regression_sentinel",
        lambda directory: {"case_id": directory.name, "status": "SUCCESS", "exit_code": 0},
    )
    monkeypatch.setattr(
        subject,
        "compare_single_source_regression",
        lambda candidate, reference: {"case_id": candidate.name, "status": "MISMATCH"},
    )
    monkeypatch.setattr(subject, "launch_case", lambda directory: pytest.fail("cut case launched"))
    output = tmp_path / "run"
    assert subject.run_pilot(output, "source", tmp_path / "references") == 1
    summary = json.loads((output / "run_summary.json").read_text())
    assert summary["regression_status"] == "FAILED"
    assert (summary["attempted"], summary["not_started"]) == (0, 12)
