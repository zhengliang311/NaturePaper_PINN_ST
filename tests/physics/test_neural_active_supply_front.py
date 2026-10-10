"""Finite known-branch neural fixtures; no optimization or traffic evolution."""
import importlib.util
import json
import math
from pathlib import Path
import sys

import pytest

torch = pytest.importorskip("torch")

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.neural_moving_front import (
    NeuralActiveSupplyFront,
    NeuralMovingFront,
    build_model,
)


FD = TriangularFundamentalDiagram(125.0 / 9.0, 25.0 / 6.0, 3.0 / 20.0)
FREE = 27.0 / 2080.0
CAPACITY = 75.0 / 832.0
OLD_OUTPUT = "jam_density*sin(raw)^2"
ACTIVE_OUTPUT = ("left:critical_density+(jam_density-critical_density)*sin(raw)^2;"
                 "right:critical_density*sin(raw)^2")
ROOT = Path(__file__).resolve().parents[2]


def config(output):
    return {
        "fundamental_diagram": {
            "free_flow_speed_m_per_s": "125/9",
            "backward_wave_speed_m_per_s": "25/6",
            "jam_density_veh_per_m": "3/20",
        },
        "horizon_s": 12,
        "left_density_veh_per_m": "27/2080",
        "right_density_veh_per_m": "27/2080",
        "point_capacity_veh_per_s": "75/832",
        "architecture": {"output": output},
    }


@pytest.fixture
def model():
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(23)
        return NeuralActiveSupplyFront(fd=FD, horizon_s=12.0, left_density=FREE,
                                       right_density=FREE, point_capacity=CAPACITY)


def set_constant_field(model, side, raw):
    """A finite artificial weight assignment, not optimization or a reference fit."""
    with torch.no_grad():
        for parameter in model.fields[side].parameters():
            parameter.zero_()
        model.fields[side][-1].bias.fill_(raw)


@pytest.mark.parametrize("side", ["left", "right"])
def test_positive_time_branch_bounds_and_exact_nonempty_initial_state(model, side):
    # The active shock's upstream wedge must not collapse onto its free far state.
    time = torch.tensor([[0.0], [1e-5], [12.0]], dtype=torch.float64)
    r = torch.tensor([[0.0, 0.3, 1.0]], dtype=torch.float64)
    rho = model.wedge_density(side, time, r)
    assert rho.shape == (3, 3) and torch.isfinite(rho).all()
    torch.testing.assert_close(rho[0], torch.full((3,), FREE, dtype=torch.float64),
                               atol=0.0, rtol=0.0)
    lower, upper = ((FD.critical_density, FD.jam_density) if side == "left"
                    else (0.0, FD.critical_density))
    assert torch.all((rho[1:] >= lower) & (rho[1:] <= upper))
    if side == "left":
        assert torch.all(rho[1:] > FREE)


@pytest.mark.parametrize("side,raw,expected", [
    ("left", 0.0, FD.critical_density),
    ("left", math.pi / 2.0, FD.jam_density),
    ("right", 0.0, 0.0),
    ("right", math.pi / 2.0, FD.critical_density),
])
def test_finite_neural_parameters_express_both_branch_endpoints(model, side, raw, expected):
    set_constant_field(model, side, raw)
    rho = model.wedge_density(side, torch.tensor([1e-6, 12.0]), torch.tensor([0.0, 1.0]))
    torch.testing.assert_close(rho, torch.full_like(rho, expected), atol=1e-16, rtol=0.0)


@pytest.mark.parametrize("side,interface_r", [("left", 1.0), ("right", 0.0)])
def test_actual_interface_trace_uses_the_same_branch_field_nearby(model, side, interface_r):
    time = torch.tensor(4.0, dtype=torch.float64)
    endpoint = model.predict(0.0, time, interface_side=side)
    torch.testing.assert_close(endpoint, model.wedge_density(side, time, interface_r), atol=0.0, rtol=0.0)
    a, b = model.coefficients(side)
    near_r = interface_r + (1e-8 if side == "right" else -1e-8)
    torch.testing.assert_close(model.predict(time * (a + b * near_r), time), endpoint,
                               atol=1e-8, rtol=0.0)


def test_initial_state_farfield_and_front_geometry_remain_unchanged(model):
    x = torch.tensor([-100.0, -1.0, 1.0, 100.0], dtype=torch.float64)
    torch.testing.assert_close(model.predict(x, 0.0), torch.full_like(x, FREE), atol=0.0, rtol=0.0)
    time = torch.tensor(3.0, dtype=torch.float64)
    far = torch.stack((time * model.front_speed("left") - 1.0,
                       time * model.front_speed("right") + 1.0))
    torch.testing.assert_close(model.predict(far, time), torch.full_like(far, FREE), atol=0.0, rtol=0.0)
    assert model.raw_left_speed.item() == 0.0
    assert model.front_speed("right").item() == FD.free_flow_speed


@pytest.mark.parametrize("side", ["left", "right"])
def test_field_and_coordinate_gradients_stay_connected(model, side):
    time = torch.tensor([1.0, 7.0], dtype=torch.float64, requires_grad=True)
    r = torch.tensor([0.2, 0.8], dtype=torch.float64, requires_grad=True)
    model.wedge_density(side, time, r).sum().backward()
    for coordinate in (time, r):
        assert coordinate.grad is not None and torch.isfinite(coordinate.grad).all()
        assert torch.any(coordinate.grad != 0.0)
    for parameter in model.fields[side].parameters():
        assert parameter.grad is not None and torch.isfinite(parameter.grad).all()


def test_upstream_branch_inventory_keeps_front_shape_gradient(model):
    set_constant_field(model, "left", math.pi / 4.0)
    time = torch.tensor(5.0, dtype=torch.float64)
    r = torch.tensor([0.21132486540518713, 0.7886751345948129], dtype=torch.float64)
    _, width = model.coefficients("left")
    inventory = time * width * 0.5 * model.wedge_density("left", time, r).sum()
    gradient, = torch.autograd.grad(inventory, model.raw_left_speed)
    amplitude = FD.critical_density + (FD.jam_density - FD.critical_density) / 2.0
    expected = time * FD.congestion_wave_speed * 0.25 * amplitude
    torch.testing.assert_close(gradient, expected, atol=1e-15, rtol=0.0)
    assert gradient > 0.0


def test_factory_old_output_preserves_exact_old_class_parameters_and_values():
    # New dispatch must not silently change a completed old representation.
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(41)
        old = NeuralMovingFront(fd=FD, horizon_s=12.0, left_density=FREE,
                                right_density=FREE, point_capacity=CAPACITY)
        torch.manual_seed(41)
        constructed = build_model(config(OLD_OUTPUT))
    assert type(constructed) is NeuralMovingFront
    for name, value in old.state_dict().items():
        torch.testing.assert_close(constructed.state_dict()[name], value, atol=0.0, rtol=0.0)
    for side in old.sides:
        torch.testing.assert_close(constructed.wedge_density(side, 2.0, 0.4),
                                   old.wedge_density(side, 2.0, 0.4), atol=0.0, rtol=0.0)


def test_factory_exact_active_output_selects_new_class():
    with torch.random.fork_rng(devices=[]):
        active = build_model(config(ACTIVE_OUTPUT))
    assert type(active) is NeuralActiveSupplyFront
    assert active.left_density == active.right_density == FREE
    assert active.point_capacity == CAPACITY and active.horizon_s == 12.0


def test_factory_does_not_guess_an_unknown_architecture_output():
    with pytest.raises(ValueError, match="architecture output"):
        build_model(config("unknown_output"))


def test_new_declared_parent_pair_retains_old_physics_training_and_runtime(monkeypatch):
    # A mispaired profile or changed old input would invalidate the intended
    # structural comparison before any new server training is started.
    path = ROOT / "scripts/remote/run_t1_neural_moving_front.py"
    spec = importlib.util.spec_from_file_location("active_front_parent_fixture", path)
    parent = importlib.util.module_from_spec(spec)
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec.loader.exec_module(parent)
    old = json.loads(parent.DESIGN.read_text(encoding="utf-8"))
    active = json.loads(parent.ACTIVE_DESIGN.read_text(encoding="utf-8"))
    old_profile = json.loads(parent.PROFILE.read_text(encoding="utf-8"))
    active_profile = json.loads(parent.ACTIVE_PROFILE.read_text(encoding="utf-8"))
    assert ROOT / active["runtime_profile_path"] == parent.ACTIVE_PROFILE
    assert ROOT / active_profile["design_path"] == parent.ACTIVE_DESIGN
    assert active_profile["expected_runtime"] == old_profile["expected_runtime"]
    excluded = {"scope", "runtime_profile_path", "theory_path", "architecture"}
    assert {key: value for key, value in active.items() if key not in excluded} == {
        key: value for key, value in old.items() if key not in excluded}
    assert active["architecture"]["output"] == ACTIVE_OUTPUT
    assert active["architecture"]["analytical_density_decoder"] is False
    with torch.random.fork_rng(devices=[]):
        assert type(build_model(active)) is NeuralActiveSupplyFront
