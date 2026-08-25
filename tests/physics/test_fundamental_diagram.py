import numpy as np
import pytest

from cascade_pinn.physics import (
    GodunovCTM,
    TriangularFundamentalDiagram,
    cfl_number,
    riemann_flux,
    validate_cfl,
)


@pytest.fixture
def fd() -> TriangularFundamentalDiagram:
    return TriangularFundamentalDiagram(
        free_flow_speed=1.0,
        congestion_wave_speed=0.5,
        jam_density=1.0,
    )


def test_triangular_fd_demand_supply_and_capacity(fd: TriangularFundamentalDiagram) -> None:
    assert fd.critical_density == pytest.approx(1.0 / 3.0)
    assert fd.capacity == pytest.approx(1.0 / 3.0)

    density = np.array([0.0, 0.2, fd.critical_density, 0.8, 1.0])
    np.testing.assert_allclose(fd.demand(density), [0.0, 0.2, 1 / 3, 1 / 3, 1 / 3])
    np.testing.assert_allclose(fd.supply(density), [1 / 3, 1 / 3, 1 / 3, 0.1, 0.0])
    np.testing.assert_allclose(fd.flux(density), [0.0, 0.2, 1 / 3, 0.1, 0.0])


@pytest.mark.parametrize(
    ("left", "right", "multiplier", "expected"),
    [
        (0.2, 0.1, 1.0, 0.2),  # upstream demand limits
        (0.8, 0.8, 1.0, 0.1),  # downstream supply limits
        (0.8, 0.1, 1.0, 1.0 / 3.0),  # nominal capacity limits
        (0.8, 0.1, 0.3, 0.1),  # incident interface capacity limits
        (0.8, 0.1, 0.0, 0.0),  # complete closure
    ],
)
def test_riemann_flux_respects_demand_supply_and_interface_capacity(
    fd: TriangularFundamentalDiagram,
    left: float,
    right: float,
    multiplier: float,
    expected: float,
) -> None:
    assert riemann_flux(fd, left, right, capacity_multiplier=multiplier) == pytest.approx(
        expected
    )


def test_cfl_is_reported_and_violation_is_rejected(fd: TriangularFundamentalDiagram) -> None:
    assert cfl_number(fd, dt=0.01, dx=0.02) == pytest.approx(0.5)
    assert validate_cfl(fd, dt=0.02, dx=0.02) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="CFL condition violated"):
        GodunovCTM(fd=fd, length=1.0, n_cells=10, dt=0.11)


@pytest.mark.parametrize("density", [-1e-3, 1.001, np.inf, np.nan])
def test_fd_rejects_nonphysical_density(
    fd: TriangularFundamentalDiagram, density: float
) -> None:
    with pytest.raises(ValueError):
        fd.flux(density)
