"""Artificial moving quadratures and jumps; no optimization or traffic data."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.neural_moving_front import NeuralMovingFront
from cascade_pinn.physics.neural_moving_front_losses import (
    NeuralMovingFrontProblem,
    front_entropy_production,
    front_rankine_hugoniot_residual,
    reynolds_mass_integral,
)

FD = TriangularFundamentalDiagram(2., 1., 3.)


def tensor(value, grad=False):
    return torch.tensor(value, dtype=torch.float64, requires_grad=grad)


def test_constant_expanding_rectangle_reynolds_balance_and_collapsed_initial_face():
    # Omitting moving-face subtraction would falsely create the newly enclosed inventory.
    width = tensor(.75, grad=True)
    density = tensor([.5, .5])
    residual = reynolds_mass_integral(FD, rho_bottom=density, rho_top=density,
        rho_left=density, rho_right=density, bottom_space_weights=tensor([0., 0.]),
        top_space_weights=width.expand(2), time_weights=tensor([1., 1.]),
        left_velocity=-width, right_velocity=tensor(0.))
    torch.testing.assert_close(residual, tensor(0.), atol=1e-15, rtol=0.)
    residual.backward()
    torch.testing.assert_close(width.grad, tensor(0.), atol=1e-15, rtol=0.)


def test_moving_geometry_keeps_shape_gradient_and_physical_units():
    # rho rises linearly from .5 to .6 on [2,5]; integral rho_t*width*t is .35*width.
    width = tensor(1.0, grad=True)
    residual = reynolds_mass_integral(FD, rho_bottom=tensor([.5, .5]), rho_top=tensor([.6, .6]),
        rho_left=tensor([.55, .55]), rho_right=tensor([.55, .55]),
        bottom_space_weights=width.expand(2), top_space_weights=(2.5 * width).expand(2),
        time_weights=tensor([1.5, 1.5]), left_velocity=-width, right_velocity=tensor(0.))
    torch.testing.assert_close(residual, tensor(.35), atol=1e-15, rtol=0.)
    residual.backward()
    torch.testing.assert_close(width.grad, tensor(.35), atol=1e-15, rtol=0.)


def test_front_rh_and_entropy_distinguish_contact_compression_and_expansion():
    # Contact entropy is zero; a stationary compressive jump dissipates, its reverse violates entropy.
    levels = tensor([0., .5, 1., 2., 3.])
    torch.testing.assert_close(front_rankine_hugoniot_residual(FD, tensor(.5), tensor(0.), tensor(2.)), tensor(0.))
    torch.testing.assert_close(front_entropy_production(FD, tensor(.5), tensor(0.), tensor(2.), levels), torch.zeros_like(levels))
    production = front_entropy_production(FD, tensor(.5), tensor(2.), tensor(0.), levels)
    assert torch.all(production <= 0)
    torch.testing.assert_close(production[2], tensor(-2.))
    reverse = front_entropy_production(FD, tensor(2.), tensor(.5), tensor(0.), levels)
    torch.testing.assert_close(reverse, -production)
    speed = tensor(0., grad=True)
    front_rankine_hugoniot_residual(FD, tensor(.5), tensor(2.), speed).backward()
    torch.testing.assert_close(speed.grad, tensor(-1.5))


class ArtificialConstantWedges(torch.nn.Module):
    """Hand-computable legal states for integral tests, never training labels."""
    def __init__(self):
        super().__init__()
        self.fd, self.horizon_s = FD, 12.
        self.left_density = self.right_density = .5
        self.point_capacity = .5
        self.values = torch.nn.Parameter(tensor([2.5, .25]))
        self.speed = torch.nn.Parameter(tensor(-.25))

    def front_speed(self, side):
        return self.speed if side == "left" else self.speed.new_tensor(2.)

    def coefficients(self, side):
        speed = self.front_speed(side)
        return (speed, -speed) if side == "left" else (torch.zeros_like(speed), speed)

    def wedge_density(self, side, time, r):
        shape = torch.broadcast_tensors(time, r)[0].shape
        return self.values[0 if side == "left" else 1].expand(shape)


def test_legal_constant_wedges_have_zero_six_component_objective():
    # Missing ALE phi_t, wrong Reynolds signs or using homogeneous entropy across the node fails this case.
    total, metrics = NeuralMovingFrontProblem().objective(
        ArtificialConstantWedges(), np.random.default_rng(23), batch_per_field=8,
    )
    assert tuple(metrics) == ("mass", "interior_entropy", "front_rh", "front_entropy", "trace_flux", "trace_density")
    torch.testing.assert_close(total, tensor(0.), atol=1e-28, rtol=0.)
    assert all(value >= 0 for value in metrics.values())


def test_neural_objective_shape_components_and_front_geometry_gradients():
    # A hard-mask or detached geometry would erase this upstream speed gradient.
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(23)
        model = NeuralMovingFront(fd=FD, horizon_s=12., left_density=.5,
                                  right_density=.5, point_capacity=.5)
    total, metrics = NeuralMovingFrontProblem().objective(
        model, np.random.default_rng(23), batch_per_field=4,
    )
    assert total.shape == torch.Size([])
    torch.testing.assert_close(total, torch.stack(tuple(metrics.values())).sum())
    assert all(value.shape == torch.Size([]) and torch.isfinite(value) and value >= 0
               for value in metrics.values())
    total.backward()
    assert torch.isfinite(model.raw_left_speed.grad) and model.raw_left_speed.grad != 0
    for side in ("left", "right"):
        assert all(p.grad is not None and torch.isfinite(p.grad).all()
                   for p in model.fields[side].parameters())
