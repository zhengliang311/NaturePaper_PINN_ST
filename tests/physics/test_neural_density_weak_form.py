"""Finite polynomial quadratures only; no neural training or traffic solving."""
import numpy as np
import pytest

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.neural_density_weak_form import interior_kruzkov_entropy_integral
from cascade_pinn.pinn_moving_shock_vertical_slice_v01 import control_volume_mass_residuals_from_faces


FD = TriangularFundamentalDiagram(2., 1., 1.)


def rectangle_samples(split_x=False):
    nodes, weights = np.polynomial.legendre.leggauss(4)
    t, wt = (nodes + 1) / 2, weights / 2
    x = np.concatenate(((nodes - 1) / 2, (nodes + 1) / 2)) if split_x else nodes
    wx = np.concatenate((weights / 2, weights / 2)) if split_x else weights
    tt, xx = np.meshgrid(t, x, indexing="ij")
    temporal = tt ** 2 * (1 - tt) ** 2
    spatial = (1 - xx ** 2) ** 2
    args = {"test_function": temporal * spatial,
        "test_time_derivative": 2 * tt * (1 - tt) * (1 - 2 * tt) * spatial,
        "test_space_derivative": temporal * (-4 * xx * (1 - xx ** 2)),
        "area_weights": np.outer(wt, wx), "boundary_test_values": np.zeros((4, 4))}
    return tt, xx, args


def test_constant_interior_field_has_zero_compact_entropy_integral():
    # Detect inconsistent derivative quadrature that would reject a legal constant field.
    tt, _xx, args = rectangle_samples()
    value = interior_kruzkov_entropy_integral(FD, density=np.full_like(tt, .2), k=.1, **args)
    assert value == pytest.approx(0., abs=1e-15)


def test_linear_free_flow_advection_cancels_time_and_space_terms():
    # rho_t+v*rho_x=0; a reversed spatial sign would reject a legal free-flow field.
    tt, xx, args = rectangle_samples()
    rho = .15 + .025 * (xx - FD.free_flow_speed * tt)
    assert interior_kruzkov_entropy_integral(FD, density=rho, k=.05, **args) == pytest.approx(0., abs=1e-15)


@pytest.mark.parametrize("reverse,expected", [(False, 1 / 45), (True, -1 / 45)])
def test_stationary_compressive_and_nonentropy_jumps_have_opposite_signs(reverse, expected):
    # f(1/6)=f(2/3)=1/3. These nonzero values check sign and physical area scaling.
    _tt, xx, args = rectangle_samples(split_x=True)
    low, high = (2 / 3, 1 / 6) if reverse else (1 / 6, 2 / 3)
    rho = np.where(xx < 0, low, high)
    value = interior_kruzkov_entropy_integral(FD, density=rho, k=FD.critical_density, **args)
    assert value == pytest.approx(expected, abs=1e-15)


def test_shared_boundary_face_cancels_globally_but_not_local_mass_errors():
    # Detect counting one shared internal passage twice; global cancellation alone is insufficient.
    _nodes, weights = np.polynomial.legendre.leggauss(4)
    moment = np.full((2, 4), .1)
    residual = control_volume_mass_residuals_from_faces(rho_bottom=moment, rho_top=moment,
        rho_left=np.array([[.1] * 4, [.2] * 4]), rho_right=np.array([[.2] * 4, [.1] * 4]),
        quadrature_weights=weights, widths=1., heights=1., fd=FD)
    assert residual == pytest.approx([.2, -.2])
    assert np.sum(residual) == pytest.approx(0., abs=1e-15)
    tt, _xx, args = rectangle_samples()
    assert interior_kruzkov_entropy_integral(FD, density=np.full_like(tt, .1), k=.05, **args) == pytest.approx(0., abs=1e-15)


@pytest.mark.parametrize("field,value,message", [
    ("test_function", -1., "nonnegative"),
    ("boundary_test_values", .1, "vanish"),
    ("area_weights", -1., "quadrature weights"),
])
def test_invalid_test_or_quadrature_is_not_an_entropy_verdict(field, value, message):
    # A wrong test family or integration measure cannot certify or reject a physical field.
    tt, _xx, args = rectangle_samples()
    args[field] = np.full_like(args[field], value)
    with pytest.raises(ValueError, match=message):
        interior_kruzkov_entropy_integral(FD, density=np.full_like(tt, .2), k=.1, **args)
