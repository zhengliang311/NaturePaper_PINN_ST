"""Finite artificial Torch quadratures; no real traffic or neural training."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.neural_density_losses import (
    canonical_interface_traces,
    control_volume_mass_integral,
    interior_kruzkov_entropy_integral_torch,
    shared_interface_flow,
    triangular_demand,
    triangular_flux,
    triangular_supply,
)
from cascade_pinn.physics.point_capacity_interface import solve_point_capacity_riemann

FD = TriangularFundamentalDiagram(2., 1., 1.)


def tensor(values, *, grad=False):
    return torch.tensor(values, dtype=torch.float64, requires_grad=grad)


def test_original_flux_demand_supply_and_fixed_branch_gradients():
    # Wrong branches or a NumPy detour would change these values or erase gradients.
    rho = tensor([.1, .5], grad=True)
    torch.testing.assert_close(triangular_flux(FD, rho), tensor([.2, .5]))
    torch.testing.assert_close(triangular_demand(FD, rho), tensor([.2, 2 / 3]))
    torch.testing.assert_close(triangular_supply(FD, rho), tensor([2 / 3, .5]))
    triangular_flux(FD, rho).sum().backward()
    torch.testing.assert_close(rho.grad, tensor([2., -1.]))


def test_shared_signal_or_point_capacity_flow_retains_capacity_gradient():
    # Shared passage must be the active cap, without changing either diagram.
    left, right, cap = tensor([.5], grad=True), tensor([.1], grad=True), tensor([.3], grad=True)
    flow = shared_interface_flow(FD, left, right, cap)
    torch.testing.assert_close(flow, tensor([.3]))
    flow.sum().backward()
    torch.testing.assert_close(cap.grad, tensor([1.]))
    torch.testing.assert_close(left.grad, tensor([0.]))
    torch.testing.assert_close(right.grad, tensor([0.]))


@pytest.mark.parametrize("left,right,cap", [
    (.75, .125, .25),  # Active constrained congested-to-free stationary jump.
    (.125, .75, .25),  # Legal homogeneous classical stationary shock.
    (.75, .125, 2 / 3),  # Reverse homogeneous jump must not be a fixed point.
    (FD.critical_density, FD.critical_density, FD.capacity),
    (0., .3, 0.),  # Exact zero demand tie keeps the upstream free state.
])
def test_canonical_map_uses_existing_numpy_exact_tie_rules(left, right, cap):
    # A mismatched branch would wrongly accept or reject the project's supported traces.
    expected = solve_point_capacity_riemann(FD, left, right, cap)
    actual = canonical_interface_traces(FD, tensor(left), tensor(right), cap)
    torch.testing.assert_close(torch.stack(actual), tensor([
        expected.flux, expected.left_trace, expected.right_trace,
    ]), atol=1e-15, rtol=0.)
    if (left, right, cap) in ((.75, .125, .25), (.125, .75, .25)):
        torch.testing.assert_close(torch.stack(actual[1:]), tensor([left, right]), atol=0., rtol=0.)
    if (left, right, cap) == (.75, .125, 2 / 3):
        assert actual[1] != left and actual[2] != right


def test_canonical_active_trace_gradients_follow_the_fixed_capacity_branch():
    # Both roots must remain connected to cap; checking flux alone would miss detached traces.
    cap = tensor(.3, grad=True)
    q, left, right = canonical_interface_traces(FD, tensor(.5), tensor(.1), cap)
    gradient = torch.autograd.grad(q + left + right, cap)[0]
    torch.testing.assert_close(gradient, tensor(1. - 1 / FD.congestion_wave_speed + 1 / FD.free_flow_speed))


def test_mass_integral_has_vehicle_units_and_all_four_face_gradients():
    # Physical dx=5m and dt=7s must each appear once, with top-bottom/right-left signs.
    bottom, top = tensor([.1, .1], grad=True), tensor([.2, .2], grad=True)
    left, right = tensor([.1, .1, .1], grad=True), tensor([.15, .15, .15], grad=True)
    residual = control_volume_mass_integral(FD, rho_bottom=bottom, rho_top=top,
        rho_left=left, rho_right=right, space_weights=tensor([2., 3.]),
        time_weights=tensor([1., 2., 4.]))
    torch.testing.assert_close(residual, tensor(1.2))
    residual.backward()
    torch.testing.assert_close(bottom.grad, tensor([-2., -3.]))
    torch.testing.assert_close(top.grad, tensor([2., 3.]))
    torch.testing.assert_close(left.grad, tensor([-2., -4., -8.]))
    torch.testing.assert_close(right.grad, tensor([2., 4., 8.]))


def test_shared_flow_cancels_between_rectangles_but_local_errors_remain():
    # Direct boundary overrides must stay differentiable and count a shared passage once per side.
    shared = tensor([.3, .3], grad=True)
    one_face = tensor([.1, .1])
    args = dict(rho_bottom=one_face, rho_top=one_face, rho_left=one_face,
        rho_right=one_face, space_weights=tensor([1., 1.]), time_weights=tensor([1., 2.]))
    a = control_volume_mass_integral(FD, **args, left_flow=tensor([.1, .1]), right_flow=shared)
    b = control_volume_mass_integral(FD, **args, left_flow=shared, right_flow=tensor([.1, .1]))
    torch.testing.assert_close(torch.stack([a, b]), tensor([.6, -.6]))
    (a + b).backward()
    torch.testing.assert_close(shared.grad, tensor([0., 0.]))


def entropy_samples():
    nodes, weights = np.polynomial.legendre.leggauss(4)
    t, wt = (nodes + 1) / 2, weights / 2
    x = np.concatenate(((nodes - 1) / 2, (nodes + 1) / 2))
    wx = np.concatenate((weights / 2, weights / 2))
    tt, xx = np.meshgrid(t, x, indexing="ij")
    temporal, spatial = tt ** 2 * (1 - tt) ** 2, (1 - xx ** 2) ** 2
    return tt, xx, dict(test_function=tensor(temporal * spatial),
        test_time_derivative=tensor(2 * tt * (1 - tt) * (1 - 2 * tt) * spatial),
        test_space_derivative=tensor(temporal * (-4 * xx * (1 - xx ** 2))),
        area_weights=tensor(np.outer(wt, wx)), boundary_test_values=tensor([0., 0.]))


@pytest.mark.parametrize("reverse,expected", [(False, 1 / 45), (True, -1 / 45)])
def test_entropy_sign_physical_measure_and_connected_gradient(reverse, expected):
    # Homogeneous compressive and expansive stationary jumps have opposite signed weak entropy.
    _tt, xx, args = entropy_samples()
    low, high = (2 / 3, 1 / 6) if reverse else (1 / 6, 2 / 3)
    rho = tensor(np.where(xx < 0, low, high), grad=True)
    value = interior_kruzkov_entropy_integral_torch(FD, density=rho, k=FD.critical_density, **args)
    torch.testing.assert_close(value, tensor(expected), atol=1e-15, rtol=0.)
    value.backward()
    assert torch.isfinite(rho.grad).all() and torch.any(rho.grad != 0)


def test_constant_and_linear_free_flow_compact_entropy_integrals_cancel():
    # A time/space sign error would reject constant or exact free-flow advection fixtures.
    tt, xx, args = entropy_samples()
    for density in (np.full_like(tt, .2), .15 + .025 * (xx - FD.free_flow_speed * tt)):
        value = interior_kruzkov_entropy_integral_torch(FD, density=tensor(density), k=.05, **args)
        torch.testing.assert_close(value, tensor(0.), atol=1e-15, rtol=0.)


def test_batched_entropy_preserves_each_signed_rectangle_without_cancellation():
    # Summing unlike rectangles before applying the defect would hide a nonentropy jump.
    _tt, xx, args = entropy_samples()
    args = {key: torch.stack((value, value)) for key, value in args.items()}
    rho = tensor(np.stack((np.where(xx < 0, 1 / 6, 2 / 3), np.where(xx < 0, 2 / 3, 1 / 6))))
    values = interior_kruzkov_entropy_integral_torch(FD, density=rho, k=FD.critical_density, **args)
    torch.testing.assert_close(values, tensor([1 / 45, -1 / 45]), atol=1e-15, rtol=0.)
    torch.testing.assert_close(torch.relu(-values).sum(), tensor(1 / 45), atol=1e-15, rtol=0.)


@pytest.mark.parametrize("name,replacement,message", [
    ("test_function", -1., "nonnegative"),
    ("area_weights", -1., "area weights"),
    ("boundary_test_values", .1, "vanish"),
])
def test_invalid_entropy_inputs_do_not_produce_physical_verdicts(name, replacement, message):
    # An inadmissible test or signed integration measure cannot act as a physical loss.
    tt, _xx, args = entropy_samples()
    args[name] = torch.full_like(args[name], replacement)
    with pytest.raises(ValueError, match=message):
        interior_kruzkov_entropy_integral_torch(FD, density=tensor(np.full_like(tt, .2)), k=.1, **args)
