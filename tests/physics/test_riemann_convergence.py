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
