"""Artificial one/two-step and static service-contract tests; no real traffic run."""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.signalized_link_ctm import (
    ArmBudget, CTMParameters, exact_service_average, godunov_step, run_grid,
)

sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("ctm_comparison_script", ROOT / "scripts/run_t1_signalized_link_ctm_comparison.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def artificial_parameters() -> CTMParameters:
    return CTMParameters(2.0, 1.0, 1.0, 1.0, 0.5, 0.25)


def budget() -> ArmBudget:
    return ArmBudget(10.0, 512.0, lambda: 1.0)


def test_empty_first_step_has_no_instantaneous_internal_or_exit_flow():
    result, flux = godunov_step(np.zeros(2), artificial_parameters(), 1.0, 0.5, 0.25, 0.5)
    np.testing.assert_allclose(flux, [0.25, 0.0, 0.0], atol=0.0)
    np.testing.assert_allclose(result, [0.125, 0.0], atol=0.0)


def test_godunov_step_uses_actual_downstream_cell_supply_and_red_service():
    density = np.array([0.2, 0.9])
    result, flux = godunov_step(density, artificial_parameters(), 1.0, 0.5, 0.25, 0.0)
    np.testing.assert_allclose(flux, [0.25, 0.1, 0.0], atol=1e-15)
    np.testing.assert_allclose(result, [0.275, 0.95], atol=1e-15)
    assert result.sum() - density.sum() == pytest.approx(0.5 * (flux[0] - flux[-1]))


def test_service_integrates_permission_instead_of_sampling_left_edge():
    assert exact_service_average(25.0, 27.0, 1.0, "NO_EVENT") == 0.5
    assert exact_service_average(26.0, 30.0, 1.0, "NO_EVENT") == 0.0
    assert exact_service_average(59.0, 61.0, 1.0, "NO_EVENT") == 0.5


def test_recovery_service_is_analytic_interval_mean():
    expected = 0.25 + (0.75 / 600.0) * 0.25
    assert exact_service_average(2100.0, 2100.5, 1.0, "EVENT_RECOVERY") == pytest.approx(expected, abs=1e-15)
    assert exact_service_average(2100.0, 2100.5, 1.0, "EVENT_RECOVERY") > 0.25


def test_integrated_recovery_service_is_additive_under_interval_subdivision():
    whole = 26.0 * exact_service_average(2100.0, 2126.0, 1.0, "EVENT_RECOVERY")
    parts = sum(0.5 * exact_service_average(2100.0 + j * 0.5, 2100.5 + j * 0.5, 1.0, "EVENT_RECOVERY")
                for j in range(52))
    assert whole == pytest.approx(parts, abs=1e-13)


def test_two_artificial_steps_save_real_densities_and_conservation():
    result = run_grid(artificial_parameters(), "NO_EVENT", 1.0, 0.5, 1.0,
                      np.array([0.0, 0.5, 1.0]), budget(), 1e-10)
    assert result.complete
    assert all(result.physical_checks.values())
    np.testing.assert_allclose(result.arrays["density_veh_per_m"],
                               [[0.0, 0.0], [0.125, 0.0], [0.1875, 0.0625]], atol=0.0)
    np.testing.assert_allclose(result.arrays["inventory_veh"], [0.0, 0.125, 0.25], atol=0.0)
    assert result.arrays["entered_veh"][-1] == 0.25
    assert result.arrays["unadmitted_veh"][-1] == 0.0
    assert result.arrays["exited_veh"][-1] == 0.0
    assert result.status == "EVOLUTION_COMPLETED_PENDING_INDEPENDENT_READOUT"


def test_artificial_single_step_summary_is_json_serializable():
    parameters = CTMParameters(1.4, 1.0, 1.0, 1.0, 0.5, 0.2)
    result = run_grid(parameters, "NO_EVENT", 0.7, 0.3, 0.3,
                      np.array([0.0, 0.3]), budget(), 1e-10)
    assert result.complete
    # Non-binary cell widths expose the scalar type of the floating mass residual.
    assert result.diagnostics["maximum_conservation_error_veh"] > 0.0
    assert all(type(value) in (float, int, bool) for value in result.diagnostics.values())
    assert all(type(value) is bool for value in result.physical_checks.values())
    metadata = {"complete": result.complete, "status": result.status,
                "error": result.error, "diagnostics": result.diagnostics,
                "physical_checks": result.physical_checks}
    assert json.loads(json.dumps(metadata, allow_nan=False)) == metadata


def test_same_arm_budget_is_not_reset_by_grid():
    shared = ArmBudget(0.01, 512.0, lambda: 1.0, started=time.monotonic() - 1.0)
    start = shared.started
    result = run_grid(artificial_parameters(), "NO_EVENT", 1.0, 0.5, 1.0,
                      np.array([0.0, 1.0]), shared, 1e-10)
    assert not result.complete
    assert result.arrays["time_s"].tolist() == [0.0]
    assert "shared arm wall-clock" in result.error
    assert shared.started == start


def test_memory_budget_stops_before_any_artificial_step():
    result = run_grid(artificial_parameters(), "NO_EVENT", 1.0, 0.5, 1.0,
                      np.array([0.0, 1.0]), ArmBudget(10.0, 512.0, lambda: 513.0 * 1024), 1e-10)
    assert not result.complete
    assert "peak-RSS" in result.error
    assert result.arrays["step_time_start_s"].size == 0


def test_nonfinite_step_preserves_actual_terminal_state(monkeypatch):
    def invalid_step(*args):
        return np.array([float("nan"), 0.0]), np.array([0.25, 0.0, 0.0])

    monkeypatch.setattr("cascade_pinn.physics.signalized_link_ctm.godunov_step", invalid_step)
    result = run_grid(artificial_parameters(), "NO_EVENT", 1.0, 0.5, 1.0,
                      np.array([0.0, 1.0]), budget(), 1e-10)
    assert not result.complete
    assert result.diagnostics["nonfinite_state_seen"]
    assert np.isnan(result.arrays["final_density_veh_per_m"][0])
    assert result.arrays["snapshot_time_s"].tolist() == [0.0, 0.5]


def test_non_linux_rejection_precedes_real_configuration_access(monkeypatch):
    monkeypatch.setattr(script.platform, "system", lambda: "Windows")
    monkeypatch.setattr(script, "load_design", lambda *_: pytest.fail("must not read real design"))
    monkeypatch.setattr(Path, "mkdir", lambda *_args, **_kwargs: pytest.fail("must not create output"))
    with pytest.raises(RuntimeError, match="server allocation"):
        script.run(ROOT / "not-read.json", ROOT / "not-created", "source", script.ACK,
                   ROOT / "origin", ROOT / "geometry", ROOT / "construction", ROOT / "readout")


def test_registered_design_static_parameters_and_fixed_cfl():
    design, parameters = script.load_design(
        ROOT / "configs/physics/t1_signalized_link_ctm_comparison_development_design.json")
    assert parameters.capacity == pytest.approx(25 / 52)
    for grid in design["grids"]:
        dx, dt = float(script.Q(grid["dx_m"])), float(script.Q(grid["dt_s"]))
        assert parameters.v * dt / dx == pytest.approx(5 / 9)
        assert parameters.w * dt / dx == pytest.approx(1 / 6)
