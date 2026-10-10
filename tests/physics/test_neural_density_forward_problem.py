"""Artificial problem interfaces, with no optimization or traffic evolution."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")

from cascade_pinn.physics.neural_density_field import NeuralDensityField
from cascade_pinn.physics.neural_density_forward_problem import (
    FACE_IDS,
    LENGTHS_M,
    NeuralDensityForwardProblem,
    build_time_knots,
)


def stages(horizon=5400):
    return [{"start_s": 0, "end_s": horizon, "capacity_fraction": 1}]


class ConstantFields(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.values = torch.nn.Parameter(torch.tensor(
            [0.14, 0.10, 0.03, 0.02], dtype=torch.float64,
        ))

    def forward(self, field_id, time, position):
        shape = torch.broadcast_shapes(time.shape, position.shape)
        index = ("A", "B", "C_UP", "C_DOWN").index(field_id)
        return self.values[index].expand(shape)


def test_partition_contains_all_switches_without_crossing():
    capacity = [
        {"start_s": 0, "end_s": "105/2", "capacity_fraction": 1},
        {"start_s": "105/2", "end_s": "365/4", "capacity_fraction": 0},
        {"start_s": "365/4", "end_s": 120, "capacity_fraction": "1/4"},
    ]
    knots = build_time_knots(capacity, horizon=120)
    switches = [0, 18, 26, 44, 52.5, 60, 78, 86, 91.25, 104, 120]
    assert np.all(np.diff(knots) > 0)
    assert np.max(np.diff(knots)) <= 10
    for switch in switches:
        assert switch in knots
        assert not np.any((knots[:-1] < switch) & (knots[1:] > switch))
    assert all(t in knots for t in range(0, 121, 10))


def test_source_and_sink_flow_use_reservoir_ghosts_without_penalizing_them():
    problem, model = NeuralDensityForwardProblem(stages()), ConstantFields()
    result = problem.boundary_flows(model, torch.tensor([20., 30.], dtype=torch.float64))
    assert result["face_ids"] == FACE_IDS
    assert result["flux_residuals"].shape == (2, 8)
    source = (problem.fd.jam_density - model.values[0]) * problem.fd.congestion_wave_speed
    sink = model.values[3] * problem.fd.free_flow_speed
    torch.testing.assert_close(result["flows"]["SOURCE"], source.expand(2))
    torch.testing.assert_close(result["flows"]["SINK"], sink.expand(2))
    assert torch.all(result["flows"]["SOURCE"] < problem.source_demand)
    torch.testing.assert_close(result["flux_residuals"][:, 0], torch.zeros(2, dtype=torch.float64))
    torch.testing.assert_close(result["flux_residuals"][:, -1], torch.zeros(2, dtype=torch.float64))
    assert result["flows"]["J1"][1] == 0  # 30 s is red, irrespective of traffic.
    assert torch.all(result["flows"]["J2"] > 0)


def test_initial_condition_is_explicit_connected_loss():
    problem, model = NeuralDensityForwardProblem(stages()), ConstantFields()
    loss = problem.initial_loss(model)
    loss.backward()
    torch.testing.assert_close(loss, (model.values / problem.fd.jam_density).square().mean())
    assert torch.all(model.values.grad > 0)


def test_objective_keeps_finite_autograd_for_every_field():
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(31)
        model = NeuralDensityField(lengths_m=LENGTHS_M, horizon_s=5400., jam_density=.15)
    problem = NeuralDensityForwardProblem(stages())
    loss, metrics = problem.objective(model, np.random.default_rng(92), batch_per_field=2)
    assert tuple(metrics) == ("mass", "entropy", "initial", "trace_flux", "trace_density")
    torch.testing.assert_close(loss, torch.stack(tuple(metrics.values())).sum())
    assert all(term.ndim == 0 and torch.isfinite(term) and term.requires_grad
               for term in metrics.values())
    loss.backward()
    for parameter in model.parameters():
        assert parameter.grad is not None
        assert torch.all(torch.isfinite(parameter.grad))
