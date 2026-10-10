"""Artificial neural representation fixtures; no optimization or traffic run."""
import math

import pytest

torch = pytest.importorskip("torch")

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.neural_moving_front import NeuralMovingFront


FD = TriangularFundamentalDiagram(125.0 / 9.0, 25.0 / 6.0, 3.0 / 20.0)
DEMAND = 75.0 / 416.0
FREE = DEMAND / FD.free_flow_speed


@pytest.fixture
def model():
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(23)
        return NeuralMovingFront(fd=FD, horizon_s=12.0, left_density=FREE,
                                 right_density=FREE, point_capacity=DEMAND / 2.0)


def set_constant_field(model, side, raw):
    """Only an artificial finite parameter assignment, not a fit."""
    with torch.no_grad():
        for parameter in model.fields[side].parameters():
            parameter.zero_()
        model.fields[side][-1].bias.fill_(raw)


def test_fixed_independent_two_by_sixteen_networks(model):
    ids = []
    for network in model.fields.values():
        assert [type(layer) for layer in network] == [
            torch.nn.Linear, torch.nn.Tanh, torch.nn.Linear, torch.nn.Tanh, torch.nn.Linear,
        ]
        assert [tuple(network[index].weight.shape) for index in (0, 2, 4)] == [
            (16, 2), (16, 16), (1, 16),
        ]
        ids.extend(id(parameter) for parameter in network.parameters())
    assert len(ids) == len(set(ids))
    assert model.raw_left_speed.item() == 0.0


@pytest.mark.parametrize("side", ["left", "right"])
def test_wedge_broadcast_bounds_and_initial_state(model, side):
    # A time amplitude ramp would exclude the required immediate boundary trace.
    time = torch.tensor([[0.0], [1e-4], [12.0]], dtype=torch.float64)
    r = torch.tensor([[0.0, 0.25, 1.0]], dtype=torch.float64)
    rho = model.wedge_density(side, time, r)
    assert rho.shape == (3, 3)
    assert torch.isfinite(rho).all()
    assert torch.all((rho >= 0.0) & (rho <= FD.jam_density))
    torch.testing.assert_close(rho[0], torch.full((3,), FREE, dtype=torch.float64),
                               atol=0.0, rtol=0.0)


def test_exact_initial_far_states_and_finite_propagation(model):
    # A global field or phase mask would alter far states before a wave arrives.
    x = torch.tensor([-100.0, -2.0, 2.0, 100.0], dtype=torch.float64)
    torch.testing.assert_close(model.predict(x, 0.0), torch.full_like(x, FREE), atol=0.0, rtol=0.0)
    time = torch.tensor(3.0, dtype=torch.float64)
    left = model.front_speed("left") * time - 1.0
    right = model.front_speed("right") * time + 1.0
    torch.testing.assert_close(model.predict(torch.stack((left, right)), time),
                               torch.full((2,), FREE, dtype=torch.float64), atol=0.0, rtol=0.0)


def test_front_speeds_and_coefficients_are_physical_and_connected(model):
    speed = model.front_speed("left")
    assert -FD.congestion_wave_speed < speed < 0.0
    torch.testing.assert_close(speed, torch.tensor(-FD.congestion_wave_speed / 2.0, dtype=torch.float64))
    assert model.front_speed("right").item() == FD.free_flow_speed
    a, b = model.coefficients("left")
    torch.testing.assert_close(a + b, torch.zeros((), dtype=torch.float64), atol=0.0, rtol=0.0)
    assert a.requires_grad and b.requires_grad
    right_a, right_b = model.coefficients("right")
    assert right_a.item() == 0.0 and right_b.item() == FD.free_flow_speed


@pytest.mark.parametrize("side", ["left", "right"])
def test_network_and_coordinate_autograd_without_detached_training_path(model, side):
    time = torch.tensor([1.0, 7.0], dtype=torch.float64, requires_grad=True)
    r = torch.tensor([0.2, 0.8], dtype=torch.float64, requires_grad=True)
    model.wedge_density(side, time, r).sum().backward()
    for coordinate in (time, r):
        assert coordinate.grad is not None and torch.isfinite(coordinate.grad).all()
        assert torch.any(coordinate.grad != 0.0)
    for parameter in model.fields[side].parameters():
        assert parameter.grad is not None and torch.isfinite(parameter.grad).all()


@pytest.mark.parametrize("raw,expected", [(0.0, 0.0), (math.pi / 2.0, FD.jam_density)])
def test_sine_squared_can_express_both_physical_endpoints(model, raw, expected):
    # Sigmoid with finite parameters cannot attain these two density endpoints.
    set_constant_field(model, "left", raw)
    rho = model.wedge_density("left", torch.tensor([1e-6, 12.0]), torch.tensor([0.0, 1.0]))
    torch.testing.assert_close(rho, torch.full_like(rho, expected), atol=1e-16, rtol=0.0)


@pytest.mark.parametrize("side,interface_r", [("left", 1.0), ("right", 0.0)])
def test_interface_value_comes_from_actual_wedge_limit(model, side, interface_r):
    # A separate endpoint assignment could hide a mismatching interior trace.
    time = torch.tensor(4.0, dtype=torch.float64)
    endpoint = model.predict(0.0, time, interface_side=side)
    torch.testing.assert_close(endpoint, model.wedge_density(side, time, interface_r), atol=0.0, rtol=0.0)
    a, b = model.coefficients(side)
    near_r = interface_r + (1e-8 if side == "right" else -1e-8)
    near_x = time * (a + b * near_r)
    near = model.predict(near_x, time)
    torch.testing.assert_close(near, endpoint, atol=1e-8, rtol=0.0)


def test_moving_wedge_inventory_has_nonzero_front_parameter_gradient(model):
    # Differentiating only a hard region mask loses this shape derivative.
    set_constant_field(model, "left", math.pi / 4.0)
    time = torch.tensor(5.0, dtype=torch.float64)
    nodes = torch.tensor([0.21132486540518713, 0.7886751345948129], dtype=torch.float64)
    _, b = model.coefficients("left")
    inventory = b * time * 0.5 * model.wedge_density("left", time, nodes).sum()
    gradient, = torch.autograd.grad(inventory, model.raw_left_speed)
    expected = FD.congestion_wave_speed * 0.25 * time * (FD.jam_density / 2.0)
    torch.testing.assert_close(gradient, expected, atol=1e-15, rtol=0.0)
    assert gradient > 0.0


def test_origin_requires_explicit_side(model):
    with pytest.raises(ValueError, match="interface_side"):
        model.predict(0.0, 1.0)


def test_noncongesting_case_is_outside_this_representation():
    with pytest.raises(ValueError, match="strict capacity reduction"):
        NeuralMovingFront(fd=FD, horizon_s=12.0, left_density=FREE,
                          right_density=FREE, point_capacity=DEMAND)
