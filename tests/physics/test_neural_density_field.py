"""Artificial network interface fixtures; no traffic case or optimization."""
import pytest

torch = pytest.importorskip("torch")

from cascade_pinn.physics.neural_density_field import NeuralDensityField


@pytest.fixture
def field():
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(23)
        return NeuralDensityField(
            lengths_m={"A": 250.0, "B": 250.0, "C_UP": 125.0, "C_DOWN": 125.0},
            horizon_s=5400.0, jam_density=0.15,
        )


def test_fixed_architecture_and_independent_parameters(field):
    assert tuple(field.fields) == ("A", "B", "C_UP", "C_DOWN")
    parameter_ids = []
    for network in field.fields.values():
        assert [type(layer) for layer in network] == [
            torch.nn.Linear, torch.nn.Tanh, torch.nn.Linear,
            torch.nn.Tanh, torch.nn.Linear,
        ]
        assert [tuple(network[i].weight.shape) for i in (0, 2, 4)] == [
            (32, 4), (32, 32), (1, 32),
        ]
        for parameter in network.parameters():
            assert parameter.dtype == torch.float64
            parameter_ids.append(id(parameter))
    assert len(set(parameter_ids)) == len(parameter_ids)


@pytest.mark.parametrize("field_id", NeuralDensityField.field_ids)
def test_shape_and_physical_bounds_without_restricting_entrance_initial_transient(field, field_id):
    time = torch.tensor([[0.0], [30.0], [5400.0]], dtype=torch.float64)
    position = torch.tensor(
        [[0.0, field.lengths_m[field_id] / 2, field.lengths_m[field_id]]],
        dtype=torch.float64,
    )
    density = field(field_id, time, position)
    assert density.shape == (3, 3)
    assert density.dtype == torch.float64
    assert torch.all(density[0] > 0.)  # Empty initial state requires its explicit loss.
    assert torch.all(torch.isfinite(density))
    assert torch.all(density >= 0.0)
    assert torch.all(density <= field.jam_density)


def test_physical_normalization_clock_and_bounded_output(field):
    seen = []
    handle = field.fields["C_UP"][0].register_forward_pre_hook(
        lambda _module, args: seen.append(args[0].detach().clone()),
    )
    time = torch.tensor([15.0], dtype=torch.float64)
    position = torch.tensor([62.5], dtype=torch.float64)
    density = field("C_UP", time, position)
    handle.remove()
    expected = torch.tensor([[15.0 / 5400.0, 0.5, 1.0, 0.0]], dtype=torch.float64)
    torch.testing.assert_close(seen[0], expected, atol=1e-15, rtol=0.0)
    raw = field.fields["C_UP"](expected).squeeze(-1)
    torch.testing.assert_close(
        density, 0.15 * torch.sigmoid(raw),
    )


def test_autograd_connects_coordinates_and_each_distinct_field(field):
    time = torch.tensor([11.0, 31.0], dtype=torch.float64, requires_grad=True)
    position = torch.tensor([17.0, 71.0], dtype=torch.float64, requires_grad=True)
    loss = sum(field(name, time, position).sum() for name in field.field_ids)
    loss.backward()
    for coordinate in (time, position):
        assert coordinate.grad is not None
        assert torch.all(torch.isfinite(coordinate.grad))
        assert torch.any(coordinate.grad != 0)
    for parameter in field.parameters():
        assert parameter.grad is not None
        assert torch.all(torch.isfinite(parameter.grad))


def test_changing_one_field_does_not_change_another(field):
    time = torch.tensor([30.0], dtype=torch.float64)
    position = torch.tensor([10.0], dtype=torch.float64)
    before_a = field("A", time, position).detach().clone()
    before_b = field("B", time, position).detach().clone()
    with torch.no_grad():
        field.fields["A"][-1].bias.add_(1.0)
    assert not torch.equal(before_a, field("A", time, position))
    assert torch.equal(before_b, field("B", time, position))
