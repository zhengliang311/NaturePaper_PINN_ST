from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import scripts.run_pinn_moving_shock_phase_matched_fv_continuum_comparator_v01 as comparator


ROOT = Path(__file__).resolve().parents[2]
CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "pinn_moving_shock_phase_matched_fv_continuum_comparator_v0.1.json"
)


def test_direct_script_entry_reaches_help_without_package_import_failure() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            str(
                ROOT
                / "scripts"
                / "run_pinn_moving_shock_phase_matched_fv_continuum_comparator_v01.py"
            ),
            "--help",
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert "--server-execution-ack" in completed.stdout


@pytest.fixture(autouse=True)
def forbid_local_godunov(monkeypatch: pytest.MonkeyPatch) -> None:
    class ForbiddenGodunov:
        def __init__(self, *_: object, **__: object) -> None:
            raise AssertionError("local tests must not construct the Godunov solver")

    monkeypatch.setattr(comparator.base, "GodunovCTM", ForbiddenGodunov)


def test_frozen_design_and_derived_budget_are_exact() -> None:
    frozen = comparator.load_frozen_comparator(CONFIG)

    assert tuple(item.scenario_id for item in frozen.scenarios) == tuple(
        f"MS{index:02d}" for index in range(1, 17)
    )
    assert frozen.cells == (400, 800, 1600)
    assert frozen.phases == tuple((index + 0.5) / 16.0 for index in range(16))
    assert frozen.order_minimum == 0.5
    assert comparator._derived_budget(frozen.qualification) == {
        "training_runs": 0,
        "optimizer_steps": 0,
        "backward_passes": 0,
        "godunov_runs": 768,
        "godunov_total_time_steps": 215_040,
        "godunov_cell_updates": 258_048_000,
        "terminal_error_evaluations": 768,
    }


def test_phase_construction_matches_all_frozen_midpoints_with_half_cell_bound() -> None:
    frozen = comparator.load_frozen_comparator(CONFIG)
    maximum_shift_cells = 0.0
    minimum_boundary_margin = 1.0

    for scenario in frozen.scenarios:
        speed = scenario.problem(frozen.qualification.fd).shock_speed
        for cells in frozen.cells:
            dx = frozen.qualification.domain_length / cells
            for phase_index, phase in enumerate(frozen.phases):
                match = comparator.construct_phase_match(
                    frozen.qualification,
                    scenario,
                    cells=cells,
                    phase_index=phase_index,
                    target_phase=phase,
                )
                maximum_shift_cells = max(
                    maximum_shift_cells, abs(match.initial_shift_cells)
                )
                minimum_boundary_margin = min(
                    minimum_boundary_margin,
                    match.shifted_discontinuity,
                    frozen.qualification.domain_length
                    - match.shifted_discontinuity,
                    match.target_final_position,
                    frozen.qualification.domain_length
                    - match.target_final_position,
                )
                assert abs(match.initial_shift) <= 0.5 * dx + 1e-15
                assert match.phase_residual_cells <= 1e-10
                assert math.isclose(
                    match.target_final_position / dx
                    - match.target_final_cell_index,
                    phase,
                    rel_tol=0.0,
                    abs_tol=1e-12,
                )
                assert math.isclose(
                    match.shifted_discontinuity
                    + speed * frozen.qualification.final_time,
                    match.target_final_position,
                    rel_tol=0.0,
                    abs_tol=1e-14,
                )

    assert maximum_shift_cells < 0.5
    assert minimum_boundary_margin > 0.16


def test_phase_case_uses_exact_shifted_cell_average_initialization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frozen = comparator.load_frozen_comparator(CONFIG)
    spec = frozen.qualification
    scenario = frozen.scenarios[0]
    cells = 400
    phase_index = 3
    phase = frozen.phases[phase_index]
    match = comparator.construct_phase_match(
        spec,
        scenario,
        cells=cells,
        phase_index=phase_index,
        target_phase=phase,
    )
    shifted = comparator.base.Scenario(
        scenario_id=scenario.scenario_id,
        left_density=scenario.left_density,
        right_density=scenario.right_density,
        discontinuity=match.shifted_discontinuity,
    )
    problem = shifted.problem(spec.fd)
    observed_initial: list[np.ndarray] = []

    class FakeGodunov:
        def __init__(
            self,
            *,
            fd: object,
            length: float,
            n_cells: int,
            dt: float,
            boundary: object,
        ) -> None:
            del fd, dt, boundary
            assert length == spec.domain_length
            assert n_cells == cells
            self.cell_edges = np.linspace(0.0, length, n_cells + 1)

        def run(self, initial: np.ndarray, *, steps: int) -> SimpleNamespace:
            assert steps == 120
            expected_initial = problem.exact_shock_cell_averages(
                self.cell_edges, time=0.0
            )
            np.testing.assert_allclose(initial, expected_initial, rtol=0.0, atol=0.0)
            observed_initial.append(np.asarray(initial))
            exact_final = problem.exact_shock_cell_averages(
                self.cell_edges, time=spec.final_time
            )
            return SimpleNamespace(
                times=np.array([0.0, spec.final_time]),
                densities=np.stack((initial, exact_final)),
            )

    monkeypatch.setattr(comparator.base, "GodunovCTM", FakeGodunov)
    row = comparator.run_phase_case(
        spec,
        scenario,
        cells=cells,
        phase_index=phase_index,
        target_phase=phase,
    )

    assert len(observed_initial) == 1
    assert row["l1_error"] == 0.0
    assert row["normalized_l1_error"] == 0.0
    assert row["steps"] == 120
    assert row["cell_updates"] == 48_000


def test_qualification_formula_uses_only_400_and_1600_phase_means() -> None:
    frozen = comparator.load_frozen_comparator(CONFIG)
    scenario = frozen.scenarios[0]
    grids = [
        {
            "cells": 400,
            "phase_mean_normalized_l1_error": 0.04,
            "phase_rows": [],
        },
        {
            "cells": 800,
            "phase_mean_normalized_l1_error": 0.039,
            "phase_rows": [],
        },
        {
            "cells": 1600,
            "phase_mean_normalized_l1_error": 0.01,
            "phase_rows": [],
        },
    ]

    row = comparator.summarize_scenario(
        scenario, grids, order_minimum=frozen.order_minimum
    )

    assert row["qualification_order_400_to_1600"] == pytest.approx(1.0)
    assert row["continuum_comparator_qualified"] is True
    assert row["reported_local_orders"]["400_to_800"] < 0.1
    assert row["reported_local_orders"]["800_to_1600"] > 1.9


@pytest.mark.parametrize(
    ("rejected", "expected_status"),
    [
        (False, comparator.STATUS_QUALIFIED),
        (True, comparator.STATUS_REJECTED),
    ],
)
def test_mocked_orchestration_status_budget_environment_and_outputs(
    monkeypatch: pytest.MonkeyPatch,
    rejected: bool,
    expected_status: str,
) -> None:
    suffix = "rejected" if rejected else "qualified"
    output = ROOT / "artifacts" / "runs" / f"_test_phase_matched_fv_{suffix}"
    assert not output.exists()

    def fake_case(
        spec: comparator.base.FrozenQualification,
        scenario: comparator.base.Scenario,
        *,
        cells: int,
        phase_index: int,
        target_phase: float,
    ) -> dict[str, int | float]:
        del phase_index, target_phase
        steps = {400: 120, 800: 240, 1600: 480}[cells]
        normalized_error = 1.0 / cells
        if rejected and scenario.scenario_id == "MS01":
            normalized_error = 0.01
        return {
            "steps": steps,
            "cell_updates": cells * steps,
            "l1_error": normalized_error
            * (scenario.right_density - scenario.left_density),
            "normalized_l1_error": normalized_error,
        }

    monkeypatch.setattr(comparator, "run_phase_case", fake_case)
    try:
        summary = comparator.run_comparator(
            CONFIG,
            output_dir=output,
            source_revision="test-revision",
        )

        assert summary["status"] == expected_status
        assert summary["planned_budget"] == summary["observed_budget"]
        assert summary["decision"]["gp1_decision_authorized"] is False
        assert summary["decision"]["pinn_training_authorized"] is False
        assert summary["decision"]["publication_claim_authorized"] is False
        assert summary["decision"]["qualification_status_changed"] is False
        assert summary["decision"]["combined_gp1_qualification_evaluated"] is False
        assert summary["environment"]["python_version"]
        assert summary["environment"]["numpy_version"] == np.__version__
        assert {item.name for item in output.iterdir()} == {
            "run.log",
            "run-summary.json",
        }
        written = json.loads(
            (output / "run-summary.json").read_text(encoding="utf-8")
        )
        assert written["status"] == expected_status
        if rejected:
            assert written["decision"]["rejected_scenarios"] == ["MS01"]
        else:
            assert written["decision"]["rejected_scenarios"] == []
    finally:
        for name in ("run.log", "run-summary.json"):
            (output / name).unlink(missing_ok=True)
        if output.exists():
            output.rmdir()


@pytest.mark.parametrize(
    ("platform_name", "ack"),
    [
        ("Windows", comparator.SERVER_ACK),
        ("Linux", "WRONG_ACK"),
    ],
)
def test_main_rejects_before_config_output_or_traffic(
    monkeypatch: pytest.MonkeyPatch,
    platform_name: str,
    ack: str,
) -> None:
    output = ROOT / "artifacts" / "runs" / "_guard_phase_matched_fv_v01"
    assert not output.exists()
    config_calls: list[Path] = []
    monkeypatch.setattr(comparator.platform, "system", lambda: platform_name)
    monkeypatch.setattr(
        comparator,
        "load_frozen_comparator",
        lambda path: config_calls.append(Path(path)),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "comparator",
            "--config",
            str(CONFIG),
            "--output-dir",
            str(output),
            "--source-revision",
            "test",
            "--server-execution-ack",
            ack,
        ],
    )

    with pytest.raises(RuntimeError):
        comparator.main()

    assert config_calls == []
    assert not output.exists()
