from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs/physics/t1_ctm_grid_refinement_diagnostic_v0.1.json"
RUNNER_PATH = ROOT / "scripts/experiments/run_t1_ctm_grid_refinement_diagnostic_v01.py"
SPEC = importlib.util.spec_from_file_location("t1_grid_diagnostic_v01", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _forbid_unstubbed_local_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("focused tests must not evolve local traffic")

    monkeypatch.setattr(runner.QUAL.BASE, "_execute_ltm", forbidden)
    monkeypatch.setattr(
        runner.QUAL.BASE.DOWNSTREAM_RUNNER, "_run_ctm_reference", forbidden
    )


def test_frozen_profiles_masks_and_exact_budget_validate_without_evolution() -> None:
    config = _config()
    context = runner._validate_contract(config)
    assert [row["profile_id"] for row in context["diagnostic_profiles"]] == [
        "XG01", "XG06", "XG02"
    ]
    assert config["execution_budget"] == runner._expected_budget(config)
    assert config["execution_budget"] == {
        "ctm_run_count": 6,
        "ltm_run_count": 3,
        "total_run_count": 9,
        "ctm_solver_steps": 64800,
        "ltm_solver_steps": 10800,
        "total_solver_steps": 75600,
        "ctm_cell_updates": 21600000,
        "ltm_link_steps": 54000,
        "residual_row_count": 24,
    }
    assert {
        key: int(np.count_nonzero(mask))
        for key, mask in context["diagnostic_masks"].items()
    } == {
        ("sparse_async", 1500): 2,
        ("sparse_async", 3600): 26,
        ("full_zero_delay_reference", 1500): 15,
        ("full_zero_delay_reference", 3600): 120,
    }


@pytest.mark.parametrize("field,new_value", [
    ("cell_width_m", 12.0),
    ("time_step_seconds", 1.0),
    ("solver_steps_per_run", 7199),
])
def test_refinement_misalignment_is_rejected_before_evolution(
    field: str, new_value: float
) -> None:
    config = _config()
    config["grid_refinements"][0][field] = new_value
    with pytest.raises(ValueError):
        runner._validate_contract(config)


def test_post_result_cases_cannot_be_silently_reselected() -> None:
    config = _config()
    config["reuse_contract"]["selected_supply_loss_profiles"] = [
        "XG01", "XG03", "XG02"
    ]
    with pytest.raises(ValueError, match="profile selection"):
        runner._validate_contract(config)


def test_local_evolution_is_forbidden_before_output_creation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    output = tmp_path / "no-local-evolution"
    with pytest.raises(RuntimeError, match="server OS"):
        runner.run_experiment(
            _config(), output_dir=output, source_commit="test",
            server_execution_ack=_config()["execution_policy"]["required_server_acknowledgement"],
        )
    assert not output.exists()


def test_residual_location_uses_only_available_observations() -> None:
    config = _config()
    ctm = np.zeros((40, 3))
    ltm = np.zeros((40, 3))
    ctm[0, 0] = 100.0
    ctm[4, 2] = 0.75
    ctm[8, 1] = 0.25
    mask = np.zeros((40, 3), dtype=bool)
    mask[4, 2] = True
    mask[8, 1] = True
    row = runner._residual_row(
        config, "XG01", config["grid_refinements"][0],
        "sparse_async", 1500, ctm, ltm, mask,
    )
    assert row["maximum_absolute_residual_vehicles"] == 0.75
    assert row["mean_absolute_residual_vehicles"] == 0.5
    assert row["maximum_residual_location"] == {
        "minute_bin_index_zero_based": 4,
        "minute_end_seconds": 1500.0,
        "sensor_index_zero_based": 2,
        "sensor": "DIVERGE_PRIMARY_MOVEMENT",
    }


def test_stubbed_orchestration_produces_only_nine_runs_and_compact_outputs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = _config()
    calls = {"ltm": 0, "ctm": 0}
    monkeypatch.setattr(runner, "_require_server_execution", lambda *_: None)

    def fake_ltm(_: dict, __: dict) -> tuple[np.ndarray, dict, dict]:
        calls["ltm"] += 1
        return np.zeros((40, 3)), {
            "hard_violation_count": 0,
            "maximum_relative_ledger_error": 0.0,
        }, {"solver_steps": 3600, "link_steps": 18000}

    def fake_ctm(
        parent: dict, _: dict, mechanism: str, __: dict, ___: tuple
    ) -> tuple[np.ndarray, dict]:
        calls["ctm"] += 1
        assert mechanism == "SUPPLY_LOSS"
        dt = float(parent["simulation"]["time_step_seconds"])
        dx = float(parent["generators"]["stage_b_external_references"]["cell_width_m"])
        steps = int(3600 / dt)
        cells = int(5 * 500 / dx)
        return np.ones((40, 3)) * 0.25, {
            "method": "GODUNOV_CTM",
            "cell_width_m": dx,
            "cfl": 0.5555555555555556,
            "hard_violation_count": 0,
            "maximum_relative_ledger_error": 0.0,
            "budget": {"solver_steps": steps, "ctm_cell_updates": steps * cells},
        }

    monkeypatch.setattr(runner.QUAL.BASE, "_execute_ltm", fake_ltm)
    monkeypatch.setattr(runner.QUAL.BASE.DOWNSTREAM_RUNNER, "_run_ctm_reference", fake_ctm)
    output = tmp_path / "stubbed-grid-diagnosis"
    summary = runner.run_experiment(
        copy.deepcopy(config), output_dir=output, source_commit="stubbed-test",
        server_execution_ack=config["execution_policy"]["required_server_acknowledgement"],
    )
    assert summary["status"] == "EXPLORATORY_DIAGNOSTIC_COMPLETED"
    assert calls == {"ltm": 3, "ctm": 6}
    assert summary["realized_budget"] == config["execution_budget"]
    assert len(summary["rows"]) == 24
    assert all(row["maximum_absolute_residual_vehicles"] == 0.25 for row in summary["rows"])
    assert {path.name for path in output.iterdir()} == {"run.log", "run-summary.json"}
    disk_summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert disk_summary["existing_25m_summary_recomputed"] is False
    assert "observations" not in disk_summary


def test_reachable_ltm_physical_value_error_keeps_its_physical_status(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = _config()
    monkeypatch.setattr(runner, "_require_server_execution", lambda *_: None)

    def physical_failure(*_: object) -> object:
        raise ValueError("a candidate LTM run exceeds the mass-ledger tolerance")

    monkeypatch.setattr(runner.QUAL.BASE, "_execute_ltm", physical_failure)
    result = runner.run_experiment(
        config,
        output_dir=tmp_path / "physical-failure",
        source_commit="stubbed-test",
        server_execution_ack=config["execution_policy"][
            "required_server_acknowledgement"
        ],
    )
    assert result["status"] == "PHYSICAL_INVALIDITY"
