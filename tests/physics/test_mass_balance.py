import numpy as np
import pytest

from cascade_pinn.physics import (
    ClosedBoundary,
    GodunovCTM,
    OpenBoundary,
    TriangularFundamentalDiagram,
)


def make_fd() -> TriangularFundamentalDiagram:
    return TriangularFundamentalDiagram(1.0, 0.5, 1.0)


def test_uniform_open_reservoir_is_an_exact_equilibrium() -> None:
    fd = make_fd()
    density = 0.2
    solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=40,
        dt=0.02,
        boundary=OpenBoundary.from_reservoir_densities(
            fd,
            upstream_density=density,
            downstream_density=density,
        ),
    )
    result = solver.run(density, steps=150)

    np.testing.assert_allclose(result.densities, density, rtol=0.0, atol=2e-15)
    np.testing.assert_allclose(result.fluxes, fd.flux(density), rtol=0.0, atol=2e-15)
    assert result.ledger.relative_balance_error < 1e-14


def test_closed_link_conserves_mass_for_nonuniform_state() -> None:
    fd = make_fd()
    solver = GodunovCTM(
        fd=fd,
        length=2.0,
        n_cells=50,
        dt=0.032,
        boundary=ClosedBoundary(),
    )
    initial = np.linspace(0.04, 0.91, solver.n_cells)
    result = solver.run(initial, steps=300)

    assert result.ledger.final_mass == pytest.approx(result.ledger.initial_mass, abs=2e-13)
    assert result.ledger.cumulative_inflow_mass == 0.0
    assert result.ledger.cumulative_outflow_mass == 0.0
    assert result.ledger.cumulative_source_mass == 0.0
    assert result.ledger.relative_balance_error < 1e-12
    assert np.min(result.densities) >= 0.0
    assert np.max(result.densities) <= fd.jam_density


def test_open_boundary_has_stepwise_and_cumulative_mass_accounting() -> None:
    fd = make_fd()
    solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=25,
        dt=0.032,
        boundary=OpenBoundary(upstream_demand=0.24, downstream_supply=0.28),
    )
    result = solver.run(0.05, steps=120)
    ledger = result.ledger

    assert len(ledger.steps) == 120
    assert ledger.cumulative_inflow_mass > 0.0
    assert ledger.cumulative_outflow_mass > 0.0
    assert ledger.cumulative_source_mass == 0.0
    assert ledger.final_mass == pytest.approx(
        ledger.initial_mass + ledger.cumulative_inflow_mass - ledger.cumulative_outflow_mass,
        abs=2e-13,
    )
    assert ledger.relative_balance_error < 1e-12
    for record in ledger.steps:
        assert record.source_mass == 0.0
        assert record.mass_after == pytest.approx(record.expected_mass_after, abs=2e-15)
        assert abs(record.balance_residual) < 2e-15


def test_run_for_requires_exact_time_grid() -> None:
    solver = GodunovCTM(fd=make_fd(), length=1.0, n_cells=10, dt=0.05)
    assert solver.run_for(0.1, duration=0.5).times[-1] == pytest.approx(0.5)
    with pytest.raises(ValueError, match="integer multiple"):
        solver.run_for(0.1, duration=0.51)
