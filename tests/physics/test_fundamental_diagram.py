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


def test_fd_rejects_unrepresentable_derived_capacity() -> None:
    smallest_positive = float(np.nextafter(0.0, 1.0))

    with pytest.raises(ValueError, match="capacity"):
        TriangularFundamentalDiagram(
            free_flow_speed=smallest_positive,
            congestion_wave_speed=smallest_positive,
            jam_density=1.0,
        )


def test_fd_rejects_unrepresentable_derived_critical_density() -> None:
    with pytest.raises(ValueError, match="critical_density"):
        TriangularFundamentalDiagram(
            free_flow_speed=np.finfo(np.float64).max,
            congestion_wave_speed=float(np.nextafter(0.0, 1.0)),
            jam_density=1.0,
        )


def test_cfl_rejects_an_unrepresentable_time_space_ratio(
    fd: TriangularFundamentalDiagram,
) -> None:
    with pytest.raises(ValueError, match="dt / dx"):
        cfl_number(fd, dt=1.0, dx=float(np.nextafter(0.0, 1.0)))


def test_cfl_rejects_an_unrepresentable_positive_number() -> None:
    smallest_positive = float(np.nextafter(0.0, 1.0))
    tiny_speed_fd = TriangularFundamentalDiagram(
        free_flow_speed=smallest_positive,
        congestion_wave_speed=smallest_positive,
        jam_density=np.finfo(np.float64).max,
    )

    with pytest.raises(ValueError, match="CFL number"):
        cfl_number(tiny_speed_fd, dt=smallest_positive, dx=1.0)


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

@pytest.mark.parametrize("boolean", [True, np.bool_(False)])
def test_fd_and_cfl_scalar_parameters_reject_booleans(boolean: object) -> None:
    base = {
        "free_flow_speed": 1.0,
        "congestion_wave_speed": 0.5,
        "jam_density": 1.0,
    }
    for name in base:
        arguments = dict(base)
        arguments[name] = boolean
        with pytest.raises(TypeError, match=rf"{name}.*boolean"):
            TriangularFundamentalDiagram(**arguments)

    diagram = TriangularFundamentalDiagram(**base)
    with pytest.raises(TypeError, match=r"dt.*boolean"):
        cfl_number(diagram, dt=boolean, dx=1.0)
    with pytest.raises(TypeError, match=r"dx.*boolean"):
        cfl_number(diagram, dt=1.0, dx=boolean)
    with pytest.raises(TypeError, match=r"limit.*boolean"):
        validate_cfl(diagram, dt=0.1, dx=1.0, limit=boolean)


@pytest.mark.parametrize(
    "density",
    [
        True,
        np.bool_(False),
        np.array([True, False]),
        [0.1, True],
        np.array([0.1, np.bool_(False)], dtype=object),
    ],
)
def test_fd_density_rejects_scalar_and_mixed_booleans(
    fd: TriangularFundamentalDiagram,
    density: object,
) -> None:
    with pytest.raises(TypeError, match="density.*boolean"):
        fd.flux(density)


def test_fd_density_domain_is_strict_at_represented_endpoints(
    fd: TriangularFundamentalDiagram,
) -> None:
    for density in (
        float(np.nextafter(0.0, -np.inf)),
        float(np.nextafter(fd.jam_density, np.inf)),
    ):
        with pytest.raises(ValueError, match="density must lie"):
            fd.demand(density)


def test_fd_array_results_have_irreversible_readonly_backing(
    fd: TriangularFundamentalDiagram,
) -> None:
    density = np.array([0.0, 0.2, 0.8, 1.0])
    for evaluator in (fd.demand, fd.supply, fd.flux):
        values = evaluator(density)
        assert isinstance(values, np.ndarray)
        assert not values.flags.writeable
        with pytest.raises(ValueError):
            values.setflags(write=True)


@pytest.mark.parametrize(
    ("free_flow_speed", "congestion_wave_speed"),
    [
        (np.finfo(np.float64).max, 1.0),
        (1.0, np.finfo(np.float64).max),
    ],
)
def test_fd_extreme_valid_parameters_avoid_inactive_branch_overflow(
    free_flow_speed: float,
    congestion_wave_speed: float,
) -> None:
    maximum = np.finfo(np.float64).max
    diagram = TriangularFundamentalDiagram(
        free_flow_speed=free_flow_speed,
        congestion_wave_speed=congestion_wave_speed,
        jam_density=maximum,
    )
    density = np.array([0.0, maximum / 2.0, maximum])

    with np.errstate(over="raise", invalid="raise"):
        demand = diagram.demand(density)
        supply = diagram.supply(density)
        flux = diagram.flux(density)

    assert np.all(np.isfinite(demand))
    assert np.all(np.isfinite(supply))
    assert np.all(np.isfinite(flux))
    assert demand[-1] == diagram.capacity
    assert supply[0] == diagram.capacity
    assert flux[0] == 0.0
    assert flux[-1] == 0.0


def test_fd_rescales_an_underflowed_speed_ratio_when_the_result_is_representable() -> None:
    smallest_positive = float(np.nextafter(0.0, 1.0))
    maximum = np.finfo(np.float64).max
    diagram = TriangularFundamentalDiagram(
        free_flow_speed=maximum,
        congestion_wave_speed=smallest_positive,
        jam_density=maximum,
    )

    assert diagram.critical_density == smallest_positive
    assert np.isfinite(diagram.capacity)
    assert diagram.capacity > 0.0
