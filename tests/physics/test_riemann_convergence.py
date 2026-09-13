import numpy as np
import pytest

from cascade_pinn.physics import (
    GodunovCTM,
    OpenBoundary,
    RiemannProblem,
    TriangularFundamentalDiagram,
)


def solve_moving_shock(n_cells: int) -> tuple[float, float, float, float]:
    fd = TriangularFundamentalDiagram(1.0, 0.5, 1.0)
    problem = RiemannProblem(
        fd=fd,
        left_density=0.2,
        right_density=0.8,
        discontinuity=0.6,
    )
    dx = 1.0 / n_cells
    dt = 0.8 * dx / fd.maximum_wave_speed
    duration = 0.24
    solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=n_cells,
        dt=dt,
        boundary=OpenBoundary.from_reservoir_densities(
            fd,
            upstream_density=problem.left_density,
            downstream_density=problem.right_density,
        ),
    )
    initial = problem.exact_shock_cell_averages(solver.cell_edges, time=0.0)
    result = solver.run_for(initial, duration=duration)
    exact = problem.exact_shock_cell_averages(solver.cell_edges, time=duration)
    l1_error = float(np.sum(np.abs(result.final_density - exact)) * dx)

    jump_index = int(np.argmax(np.diff(result.final_density)))
    numerical_position = float(solver.cell_edges[jump_index + 1])
    exact_position = problem.shock_position(duration)
    total_variation = float(np.sum(np.abs(np.diff(result.final_density))))
    return l1_error, numerical_position, exact_position, total_variation


def solve_cross_critical_rarefaction(
    n_cells: int,
) -> tuple[float, float, float, float, float, float, float]:
    fd = TriangularFundamentalDiagram(1.0, 0.5, 1.0)
    problem = RiemannProblem(
        fd=fd,
        left_density=0.8,
        right_density=0.2,
        discontinuity=0.5,
    )
    dx = 1.0 / n_cells
    dt = 0.8 * dx / fd.maximum_wave_speed
    duration = 0.16
    solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=n_cells,
        dt=dt,
        boundary=OpenBoundary.from_reservoir_densities(
            fd,
            upstream_density=problem.left_density,
            downstream_density=problem.right_density,
        ),
    )
    initial = problem.exact_rarefaction_cell_averages(solver.cell_edges, time=0.0)
    result = solver.run_for(initial, duration=duration)
    exact = problem.exact_rarefaction_cell_averages(solver.cell_edges, time=duration)
    l1_error = float(np.sum(np.abs(result.final_density - exact)) * dx)
    exact_mass_error = abs(result.ledger.final_mass - float(np.sum(exact) * dx))
    return (
        l1_error,
        exact_mass_error,
        result.ledger.relative_balance_error,
        float(np.min(result.densities)),
        float(np.max(result.densities)),
        float(np.min(result.fluxes)),
        float(np.max(result.fluxes)),
    )


def test_rankine_hugoniot_shock_moves_in_expected_direction() -> None:
    fd = TriangularFundamentalDiagram(1.0, 0.5, 1.0)
    problem = RiemannProblem(fd, 0.2, 0.8, 0.6)

    assert problem.wave_type == "shock"
    assert problem.shock_speed == pytest.approx(-1.0 / 6.0)
    assert problem.shock_position(0.24) == pytest.approx(0.56)


def test_moving_shock_has_qualitative_accuracy_and_grid_convergence() -> None:
    resolutions = (50, 100, 200)
    results = [solve_moving_shock(n_cells) for n_cells in resolutions]
    errors = np.array([item[0] for item in results])

    # First-order Godunov smears a discontinuity, but refinement must reduce
    # its cell-integrated error and preserve the correct upstream propagation.
    assert errors[1] < errors[0]
    assert errors[2] < errors[1]
    assert errors[2] < 0.8 * errors[0]
    for n_cells, (_, numerical_position, exact_position, total_variation) in zip(
        resolutions, results, strict=True
    ):
        assert numerical_position < 0.6
        assert abs(numerical_position - exact_position) <= 2.0 / n_cells
        assert total_variation <= 0.6 + 2e-13


def test_cross_critical_rarefaction_exact_solution_has_critical_plateau() -> None:
    fd = TriangularFundamentalDiagram(1.0, 0.5, 1.0)
    problem = RiemannProblem(fd, 0.8, 0.2, 0.5)
    edges = np.array([0.0, 0.4, 0.5, 0.7, 1.0])

    exact = problem.exact_rarefaction_cell_averages(edges, time=0.2)

    np.testing.assert_allclose(
        exact,
        [0.8, fd.critical_density, fd.critical_density, 0.2],
        rtol=0.0,
        atol=2e-16,
    )


@pytest.mark.parametrize(
    ("left_density", "right_density", "contact_speed"),
    [(0.3, 0.1, 1.0), (0.8, 0.6, -0.5)],
)
def test_same_branch_rarefaction_degenerates_to_contact(
    left_density: float,
    right_density: float,
    contact_speed: float,
) -> None:
    fd = TriangularFundamentalDiagram(1.0, 0.5, 1.0)
    problem = RiemannProblem(fd, left_density, right_density, 0.5)
    position = 0.5 + 0.2 * contact_speed

    exact = problem.exact_rarefaction_cell_averages([0.0, position, 1.0], time=0.2)

    np.testing.assert_allclose(exact, [left_density, right_density], rtol=0.0, atol=2e-16)


def test_cross_critical_rarefaction_converges_and_preserves_hard_constraints() -> None:
    fd = TriangularFundamentalDiagram(1.0, 0.5, 1.0)
    resolutions = (50, 100, 200)
    results = [solve_cross_critical_rarefaction(n_cells) for n_cells in resolutions]
    errors = np.array([item[0] for item in results])

    assert errors[1] < errors[0]
    assert errors[2] < errors[1]
    assert errors[2] < 0.8 * errors[0]
    for (
        _,
        exact_mass_error,
        relative_balance_error,
        minimum_density,
        maximum_density,
        minimum_flux,
        maximum_flux,
    ) in results:
        assert exact_mass_error < 1e-12
        assert relative_balance_error < 1e-12
        assert minimum_density >= 0.0
        assert maximum_density <= fd.jam_density
        assert minimum_flux >= 0.0
        assert maximum_flux <= fd.capacity + 1e-14
