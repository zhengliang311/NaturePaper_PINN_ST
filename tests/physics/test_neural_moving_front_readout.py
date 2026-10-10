"""Finite artificial Riemann fields; no optimization or observed traffic data."""
import json

import numpy as np
import pytest

from cascade_pinn.physics.neural_moving_front_readout import (
    FAR_DENSITY, POINT_CAPACITY, REFERENCE_LEFT_INNER, REFERENCE_LEFT_SPEED,
    REFERENCE_RIGHT_INNER, analyze, analytic_reference_cell_mass,
)


def manual_predict(left_speed=REFERENCE_LEFT_SPEED, left_inner=REFERENCE_LEFT_INNER,
                   right_inner=REFERENCE_RIGHT_INNER):
    def predict(x, t, side):
        x, t = np.broadcast_arrays(np.asarray(x, float), np.asarray(t, float))
        if side == "left":
            if left_speed == 0:
                return np.full_like(x, FAR_DENSITY)
            return np.where((t > 0) & (x >= left_speed * t), left_inner, FAR_DENSITY)
        return np.where((t > 0) & (x <= (125 / 9) * t), right_inner, FAR_DENSITY)
    return predict


@pytest.fixture(scope="module")
def exact():
    return analyze(manual_predict(), REFERENCE_LEFT_SPEED, {})


def test_reference_mass_and_uniform_initial_state():
    assert analytic_reference_cell_mass(0., -250., 250.) == pytest.approx(500 * FAR_DENSITY)
    assert analytic_reference_cell_mass(12., -250., 250.) == pytest.approx(500 * FAR_DENSITY)
    assert analytic_reference_cell_mass(12., -250., 0.) == pytest.approx(250 * FAR_DENSITY + 12 * POINT_CAPACITY)
    assert analytic_reference_cell_mass(12., 0., 250.) == pytest.approx(250 * FAR_DENSITY - 12 * POINT_CAPACITY)


@pytest.mark.parametrize("order", [6, 8])
def test_exact_manual_field_closes_mass_and_actual_traces(exact, order):
    result = exact["quadrature"][f"GL{order}"]
    assert result["initial_density_maximum_absolute_error_veh_per_m"] == 0.
    assert result["maximum_absolute_ledger_residual_veh"] < 2e-14
    assert max(result["maximum_absolute_half_road_ledger_residual_veh"].values()) < 2e-14
    assert max(result["maximum_cellmean_density_error_veh_per_m"].values()) < 2e-16
    for side in ("left", "right"):
        assert result["fixed_control_volume_mass"][side]["maximum_absolute_residual_veh"] < 2e-14
        assert max(result["cellmean_l1_error_veh"][side]) < 2e-14
        assert result["fronts"][side]["maximum_absolute_rh_residual_veh_per_s"] < 2e-15
        assert result["fronts"][side]["minimum_signed_entropy_jump_veh_per_s"] > -2e-15
        assert result["road_interior_compact_entropy"][side]["minimum_signed_integral_veh"] > -2e-14
    point = result["point_constraint"]
    assert point["minimum_shared_flow_veh_per_s"] == pytest.approx(POINT_CAPACITY)
    assert point["maximum_shared_flow_veh_per_s"] == pytest.approx(POINT_CAPACITY)
    assert point["left_actual_flux_maximum_defect_veh_per_s"] < 2e-15
    assert point["right_actual_flux_maximum_defect_veh_per_s"] < 2e-15
    assert point["left_canonical_trace_maximum_defect_veh_per_m"] < 2e-15
    assert point["right_canonical_trace_maximum_defect_veh_per_m"] < 2e-15


def test_correct_quadrature_splits_crossings_and_is_small(exact):
    assert exact["time_s"] == list(np.arange(13.))
    assert exact["left_front_speed_reference_error_m_per_s"] == 0.
    assert max(exact["quadrature_difference"]["maximum_control_volume_difference_veh"].values()) < 2e-14
    assert max(exact["quadrature_difference"]["maximum_compact_entropy_difference_veh"].values()) < 2e-14
    assert len(json.dumps(exact)) < 20000
    assert "pass" not in exact


def test_distorted_front_is_detected_without_changing_trace():
    speed = REFERENCE_LEFT_SPEED / 2
    result = analyze(manual_predict(left_speed=speed), speed, {})["quadrature"]["GL8"]
    assert result["fronts"]["left"]["maximum_absolute_rh_residual_veh_per_s"] > .04
    assert result["fixed_control_volume_mass"]["left"]["maximum_absolute_residual_veh"] > .04
    assert result["maximum_absolute_ledger_residual_veh"] > .5
    assert result["point_constraint"]["left_actual_flux_maximum_defect_veh_per_s"] < 2e-15


def test_distorted_actual_node_trace_is_not_hidden_by_admissible_shared_flow():
    result = analyze(manual_predict(left_inner=.1), REFERENCE_LEFT_SPEED, {})["quadrature"]["GL8"]
    assert result["point_constraint"]["maximum_shared_flow_veh_per_s"] <= POINT_CAPACITY
    assert result["point_constraint"]["left_actual_flux_maximum_defect_veh_per_s"] > .1
    assert result["point_constraint"]["left_canonical_trace_maximum_defect_veh_per_m"] > .02
    assert result["fixed_control_volume_mass"]["left"]["maximum_absolute_residual_veh"] > .01


def test_explicit_actual_front_limits_can_avoid_rounding_ambiguity():
    def limits(side, t):
        if side == "left":
            return np.full_like(t, FAR_DENSITY), np.full_like(t, REFERENCE_LEFT_INNER)
        return np.full_like(t, REFERENCE_RIGHT_INNER), np.full_like(t, FAR_DENSITY)
    result = analyze(manual_predict(), REFERENCE_LEFT_SPEED, {}, front_traces=limits)
    assert result["quadrature"]["GL8"]["fronts"]["left"]["maximum_absolute_rh_residual_veh_per_s"] < 2e-15


def test_zero_speed_front_is_reported_as_node_degeneracy_not_homogeneous_entropy():
    result = analyze(manual_predict(left_speed=0.), 0., {})
    front = result["quadrature"]["GL8"]["fronts"]["left"]
    assert front == {"degenerate_at_point_constraint": True}
    assert result["quadrature"]["GL8"]["point_constraint"]["left_actual_flux_maximum_defect_veh_per_s"] > .08


def test_declared_configuration_is_not_silently_changed():
    with pytest.raises(ValueError, match="declared local"):
        analyze(manual_predict(), REFERENCE_LEFT_SPEED, {"horizon_s": 24})
    with pytest.raises(ValueError, match="learned left speed"):
        analyze(manual_predict(), .1, {})
