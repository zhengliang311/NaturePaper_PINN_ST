"""Artificial four-cell conservation and permission fixtures; no real traffic run."""
import json
from fractions import Fraction as Q
import importlib.util
from pathlib import Path
import sys

import numpy as np
import pytest

from cascade_pinn.physics.serial_signal_ctm import SerialArmBudget, SerialParameters, godunov_step, nominal_node_services, run_grid


def parameters():
    return SerialParameters((1., 1., 1., 1.), 1., 1., 2., 1., .5)


def test_one_shared_flux_conserves_every_segment_without_density_clipping():
    initial = tuple(np.asarray([x]) for x in (.4, .8, 1.2, .2))
    result = godunov_step(initial, parameters(), 1., .5, np.asarray([.5, 1., 1., 1., 1.]))
    for j, updated in enumerate(result.densities):
        assert updated[0] - initial[j][0] == pytest.approx(.5 * (result.node_flux[j] - result.node_flux[j + 1]))
    assert sum(rho.sum() for rho in result.densities) - sum(rho.sum() for rho in initial) == pytest.approx(
        .5 * (result.node_flux[0] - result.node_flux[-1]))
    assert np.array_equal(result.segment_fluxes[0][-1:], result.segment_fluxes[1][:1])
    assert np.array_equal(result.segment_fluxes[1][-1:], result.segment_fluxes[2][:1])


def test_red_permission_and_green_receiving_limit_are_distinct():
    initial = tuple(np.asarray([x]) for x in (1., 2., 0., 0.))
    green = godunov_step(initial, parameters(), 1., .25, np.asarray([.5, 1., 1., 1., 1.]))
    red = godunov_step(initial, parameters(), 1., .25, np.asarray([.5, 0., 1., 1., 1.]))
    assert green.node_nominal_permitted_sending[1] == 1.
    assert green.node_flux[1] == 0.
    assert red.node_nominal_permitted_sending[1] == red.node_flux[1] == 0.
    assert green.node_receiving[1] == red.node_receiving[1] == 0.


def test_internal_closure_has_its_own_shared_flux_and_is_not_a_signal():
    initial = tuple(np.asarray([1.]) for _ in range(4))
    result = godunov_step(initial, parameters(), 1., .25, np.asarray([.5, 1., 1., 0., 1.]))
    assert result.node_flux[1] == result.node_flux[2] == 1.
    assert result.node_flux[3] == 0.
    assert result.segment_fluxes[2][-1] == result.segment_fluxes[3][0] == 0.
    assert result.densities[2][0] == 1.25
    assert result.densities[3][0] == .75


def test_interior_godunov_flux_is_distinct_from_boundary_flow():
    density = (np.asarray([1., 2.]), np.zeros(2), np.zeros(2), np.zeros(2))
    result = godunov_step(density, parameters(), 1., .25, np.ones(5))
    assert result.segment_fluxes[0][1] == 0.
    assert result.node_flux[1] == 1.


@pytest.mark.parametrize("start,end,j1,j2,point", [(0., 1., 1., 0., 1.), (18., 19., 1., 1., 1.),
    (26., 27., 0., 1., 1.), (44., 45., 0., 0., 1.), (1200., 1201., 1., 0., 0.),
    (2100., 2101., 1., 0., .25), (2400., 2401., 1., 0., 1.)])
def test_fixed_services_keep_signal_offsets_separate_from_internal_supply(start, end, j1, j2, point):
    assert nominal_node_services(start, end, parameters(), "EVENT_INTERNAL_CLOSURE").tolist() == [.5, j1, j2, point, 1.]


def test_exact_permission_measure_at_a_split_interval():
    assert nominal_node_services(25.5, 26.5, parameters(), "NO_EVENT")[1] == .5
    assert nominal_node_services(17.5, 18.5, parameters(), "NO_EVENT")[2] == .5
    assert nominal_node_services(2099.5, 2100.5, parameters(), "EVENT_INTERNAL_CLOSURE")[3] == .125


def test_one_cell_finite_state_result_is_native_json_serializable():
    result = godunov_step(tuple(np.zeros(1) for _ in range(4)), parameters(), 1., .25,
                          np.asarray([.5, 0., 0., 0., 1.]))
    diagnostic = {"balance_error": float(sum(a.sum() for a in result.densities) - .25 * result.node_flux[0]),
                  "nonnegative": bool(all(np.all(a >= 0) for a in result.densities))}
    assert json.loads(json.dumps(diagnostic))["nonnegative"] is True


def test_artificial_one_step_grid_preserves_serial_schema_and_native_summary():
    result = run_grid(parameters(), "NO_EVENT", 1., .25, .25, np.asarray([0., .25]),
                      SerialArmBudget(60., 512., lambda: 0.), 1e-10)
    assert result.complete is True
    assert result.arrays["node_cumulative_veh"].shape == (2, 5)
    assert result.arrays["segment_inventory_veh"].shape == (2, 4)
    assert result.arrays["road_inventory_veh"].shape == (2, 3)
    assert result.arrays["density_veh_per_m"].shape == (2, 4)
    assert result.arrays["segment_cell_offsets"].tolist() == [0, 1, 2, 3, 4]
    assert result.arrays["segment_inventory_veh"][-1].tolist() == [.125, 0., 0., 0.]
    assert result.arrays["node_nominal_permitted_sending_veh_per_s"].shape == (1, 5)
    assert all(json.loads(json.dumps(result.physical_checks)).values())
    json.dumps(result.diagnostics)


def test_artificial_budget_stop_retains_zero_step_prefix_not_completion():
    result = run_grid(parameters(), "NO_EVENT", 1., .25, .25, np.asarray([0., .25]),
                      SerialArmBudget(0., 512., lambda: 0.), 1e-10)
    assert result.complete is False
    assert "budget exhausted" in result.error
    assert result.arrays["node_flux_veh_per_s"].shape == (0, 5)
    assert result.arrays["time_s"].tolist() == [0.]
    assert result.arrays["snapshot_time_s"].tolist() == [0.]


def test_artificial_nondividing_phase_grid_is_rejected_before_evolution():
    with pytest.raises(ValueError, match="service switch"):
        run_grid(parameters(), "NO_EVENT", 1., .3, .3, np.asarray([0., .3]),
                 SerialArmBudget(60., 512., lambda: 0.), 1e-10)


def test_artificial_all_step_density_keeps_initial_and_actual_one_step_values():
    result = run_grid(parameters(), "NO_EVENT", 1., .25, .25, np.asarray([0., .25]),
                      SerialArmBudget(60., 512., lambda: 0.), 1e-10)
    assert result.arrays["step_density_veh_per_m"].shape == (2, 4)
    assert result.arrays["step_density_veh_per_m"].tolist() == [[0., 0., 0., 0.], [.125, 0., 0., 0.]]
    assert np.array_equal(result.arrays["step_density_veh_per_m"], result.arrays["density_veh_per_m"])


def runner_module():
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "scripts"))
    spec = importlib.util.spec_from_file_location("serial_runner", root / "scripts/run_t1_two_signal_supply_loss_reference.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, root


def test_runner_prepares_fixed_fraction_profiles_without_solving_traffic():
    runner, root = runner_module()
    design, params, references = runner.load_design(root / "configs/physics/t1_two_signal_internal_supply_loss_development_design.json")
    assert params.segment_lengths_m == (250., 250., 125., 125.)
    assert references["EVENT_INTERNAL_CLOSURE"].node_caps[3].rate_at(Q(1200)) == 0
    assert references["EVENT_INTERNAL_CLOSURE"].node_caps[3].rate_at(Q(2100)) == Q(25, 208)
    assert references["EVENT_INTERNAL_CLOSURE"].node_caps[3].rate_at(Q(2400)) == Q(25, 52)
    assert references["NO_EVENT"].node_caps[2].rate_at(Q(18)) == Q(25, 52)
    assert design["budget"]["maximum_wall_seconds_per_arm_reference_and_all_three_ctm_grids_shared"] == 60


def test_runner_server_guard_precedes_actual_evidence_or_solve(monkeypatch, tmp_path):
    runner, root = runner_module()
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="declared server allocation"):
        runner.run(root / "configs/physics/t1_two_signal_internal_supply_loss_development_design.json",
                   tmp_path / "not-created", "prepared-source", runner.ACK)
    assert not (tmp_path / "not-created").exists()
