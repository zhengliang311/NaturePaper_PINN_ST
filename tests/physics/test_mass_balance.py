from dataclasses import replace
import math

import numpy as np
import pytest

from cascade_pinn.physics import (
    ClosedBoundary,
    GodunovCTM,
    MassLedger,
    OpenBoundary,
    StepResult,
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


def test_run_for_rejects_large_fractional_steps_with_bounded_ulp_tolerance() -> None:
    solver = GodunovCTM(fd=make_fd(), length=4.0, n_cells=2, dt=1.0)

    assert solver.run_for(0.1, duration=0.0).times.tolist() == [0.0]
    with pytest.raises(ValueError, match="integer multiple"):
        solver.run_for(0.1, duration=1.0e14 + 0.5)


def test_run_time_grid_fails_closed_on_nonfinite_or_collapsed_timestamps() -> None:
    solver = GodunovCTM(fd=make_fd(), length=4.0, n_cells=2, dt=1.0)
    large_start = float(2**53)

    np.testing.assert_array_equal(
        solver.run(0.1, steps=0, start_time=large_start).times,
        [large_start],
    )
    with pytest.raises(ValueError, match="strictly increasing"):
        solver.run(0.1, steps=1, start_time=large_start)

    tiny_speed_fd = TriangularFundamentalDiagram(1.0e-308, 1.0e-308, 1.0)
    overflow_solver = GodunovCTM(
        fd=tiny_speed_fd,
        length=1.0e308,
        n_cells=2,
        dt=1.0e308,
    )
    with pytest.raises(ValueError, match="only finite"):
        overflow_solver.run(0.0, steps=1, start_time=1.0e308)


def test_step_result_rejects_nonfinite_shapes_and_inconsistent_mass() -> None:
    solver = GodunovCTM(fd=make_fd(), length=1.0, n_cells=10, dt=0.05)
    result = solver.step(0.1)

    assert not result.density.flags.writeable
    assert not result.fluxes.flags.writeable
    assert not result.capacity_multipliers.flags.writeable
    with pytest.raises(ValueError):
        result.density[0] = 0.2
    with pytest.raises(ValueError, match="density.*finite"):
        replace(result, density=np.full(result.density.shape, np.nan))
    with pytest.raises(ValueError, match="fluxes shape"):
        replace(result, fluxes=result.fluxes[:-1])
    with pytest.raises(ValueError, match="mass_after.*inconsistent"):
        replace(result, mass_after=result.mass_after + 0.1)

    with pytest.raises(ValueError, match="balance_residual.*inconsistent"):
        StepResult(
            density=[1.0],
            fluxes=[0.0, 0.0],
            capacity_multipliers=[1.0, 1.0],
            dt=1.0,
            dx=1.0e14,
            mass_before=1.0e14,
            inflow_mass=0.0,
            outflow_mass=0.0,
            source_mass=0.0,
            mass_after=1.0e14,
            balance_residual=0.5,
        )


def test_mass_ledger_rejects_nonfinite_and_forged_recursions() -> None:
    solver = GodunovCTM(
        fd=make_fd(),
        length=1.0,
        n_cells=10,
        dt=0.05,
        boundary=OpenBoundary(upstream_demand=0.2, downstream_supply=0.2),
    )
    result = solver.run(0.1, steps=2)
    first, second = result.ledger.steps

    with pytest.raises(ValueError, match=r"ledger\.initial_mass.*finite"):
        MassLedger(initial_mass=np.inf, steps=())
    with pytest.raises(ValueError, match="balance_residual.*inconsistent"):
        replace(first, balance_residual=first.balance_residual + 0.01)
    with pytest.raises(ValueError, match="strictly increasing"):
        replace(first, time_end=first.time_start)

    forged_cumulative = replace(
        first,
        cumulative_inflow_mass=first.cumulative_inflow_mass + 0.01,
    )
    with pytest.raises(ValueError, match="cumulative_inflow_mass.*inconsistent"):
        MassLedger(
            initial_mass=result.ledger.initial_mass,
            steps=(forged_cumulative,),
        )

    forged_continuation = replace(
        second,
        mass_before=second.mass_before + 0.01,
        mass_after=second.mass_after + 0.01,
    )
    with pytest.raises(ValueError, match=r"steps\[1\]\.mass_before.*inconsistent"):
        MassLedger(
            initial_mass=result.ledger.initial_mass,
            steps=(first, forged_continuation),
        )


def test_simulation_result_rejects_nonfinite_shapes_and_horizon_mismatch() -> None:
    solver = GodunovCTM(fd=make_fd(), length=1.0, n_cells=10, dt=0.05)
    result = solver.run(0.1, steps=2)

    for values in (
        result.times,
        result.densities,
        result.fluxes,
        result.capacity_multipliers,
    ):
        assert not values.flags.writeable

    invalid_times = result.times.copy()
    invalid_times[-1] = np.nan
    with pytest.raises(ValueError, match="times.*finite"):
        replace(result, times=invalid_times)
    with pytest.raises(ValueError, match="fluxes shape"):
        replace(result, fluxes=result.fluxes[:, :-1])
    with pytest.raises(ValueError, match="ledger length"):
        replace(
            result,
            ledger=MassLedger(
                initial_mass=result.ledger.initial_mass,
                steps=result.ledger.steps[:1],
            ),
        )
    with pytest.raises(ValueError, match="exactly match"):
        replace(result, times=result.times + 1.0)


def test_runtime_mass_sums_fail_closed_before_nonfinite_values_reach_results() -> None:
    large_fd = TriangularFundamentalDiagram(
        free_flow_speed=1.0e-100,
        congestion_wave_speed=1.0e-100,
        jam_density=1.0e308,
    )
    solver = GodunovCTM(
        fd=large_fd,
        length=1.0e100,
        n_cells=2,
        dt=1.0,
    )

    with pytest.raises(ValueError, match="mass before density sum.*finite"):
        solver.step(1.0e308)

class _FixedBoundary:
    def __init__(self, inflow: object, outflow: object) -> None:
        self.inflow = inflow
        self.outflow = outflow

    def fluxes(self, **_: object) -> tuple[object, object]:
        return self.inflow, self.outflow


@pytest.mark.parametrize("boolean", [True, np.bool_(False)])
def test_ctm_scalar_parameters_times_and_boundary_signals_reject_booleans(
    boolean: object,
) -> None:
    fd = make_fd()
    with pytest.raises(TypeError, match=r"length.*boolean"):
        GodunovCTM(fd=fd, length=boolean, n_cells=2, dt=0.1)
    with pytest.raises(TypeError, match=r"dt.*boolean"):
        GodunovCTM(fd=fd, length=1.0, n_cells=2, dt=boolean)
    with pytest.raises(TypeError, match="n_cells"):
        GodunovCTM(fd=fd, length=1.0, n_cells=boolean, dt=0.1)
    with pytest.raises(TypeError, match=r"upstream_demand.*boolean"):
        OpenBoundary(upstream_demand=boolean, downstream_supply=0.0)

    solver = GodunovCTM(fd=fd, length=1.0, n_cells=2, dt=0.1)
    with pytest.raises(TypeError, match=r"time.*boolean"):
        solver.interface_capacity_multipliers(boolean)
    with pytest.raises(TypeError, match=r"time.*boolean"):
        solver.step(0.1, time=boolean)
    with pytest.raises(TypeError, match="steps"):
        solver.run(0.1, steps=boolean)
    with pytest.raises(TypeError, match=r"start_time.*boolean"):
        solver.run(0.1, steps=0, start_time=boolean)
    with pytest.raises(TypeError, match=r"duration.*boolean"):
        solver.run_for(0.1, duration=boolean)

    callable_boundary = OpenBoundary(
        upstream_demand=lambda _: boolean,
        downstream_supply=0.0,
    )
    callable_solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=2,
        dt=0.1,
        boundary=callable_boundary,
    )
    with pytest.raises(TypeError, match=r"upstream_demand.*boolean"):
        callable_solver.interface_fluxes(0.1)


def test_ctm_density_and_published_result_arrays_reject_mixed_booleans() -> None:
    solver = GodunovCTM(fd=make_fd(), length=1.0, n_cells=2, dt=0.1)
    with pytest.raises(TypeError, match=r"density.*boolean"):
        solver.step([0.1, True])

    step = solver.step(0.1)
    mixed_step_density = step.density.astype(object)
    mixed_step_density[0] = True
    with pytest.raises(TypeError, match=r"density.*boolean"):
        replace(step, density=mixed_step_density)
    with pytest.raises(TypeError, match=r"mass_after.*boolean"):
        replace(step, mass_after=True)

    simulation = solver.run(0.1, steps=1)
    mixed_history = simulation.densities.astype(object)
    mixed_history[0, 0] = np.bool_(False)
    with pytest.raises(TypeError, match=r"densities.*boolean"):
        replace(simulation, densities=mixed_history)


@pytest.mark.parametrize(
    ("density", "inflow", "outflow", "message"),
    [
        ([1.0, 0.2], 1.0e-15, 0.0, "inflow"),
        ([0.2, 0.0], 0.0, 1.0e-15, "outflow"),
    ],
)
def test_custom_boundary_fails_closed_at_zero_represented_cell_bound(
    density: list[float],
    inflow: float,
    outflow: float,
    message: str,
) -> None:
    solver = GodunovCTM(
        fd=make_fd(),
        length=1.0,
        n_cells=2,
        dt=0.1,
        boundary=_FixedBoundary(inflow, outflow),
    )

    with pytest.raises(ValueError, match=rf"boundary {message} exceeds"):
        solver.interface_fluxes(density)


def test_custom_boundary_fails_closed_one_ulp_above_nonzero_cell_bounds() -> None:
    fd = make_fd()
    density = np.array([0.8, 0.2])
    first_supply = float(fd.supply(density[0]))
    last_demand = float(fd.demand(density[-1]))

    inflow_solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=2,
        dt=0.1,
        boundary=_FixedBoundary(
            float(np.nextafter(first_supply, np.inf)),
            0.0,
        ),
    )
    with pytest.raises(ValueError, match="boundary inflow exceeds"):
        inflow_solver.interface_fluxes(density)

    outflow_solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=2,
        dt=0.1,
        boundary=_FixedBoundary(
            0.0,
            float(np.nextafter(last_demand, np.inf)),
        ),
    )
    with pytest.raises(ValueError, match="boundary outflow exceeds"):
        outflow_solver.interface_fluxes(density)


@pytest.mark.parametrize(
    ("inflow", "outflow", "message"),
    [
        (True, 0.0, "inflow"),
        (0.0, np.bool_(False), "outflow"),
    ],
)
def test_custom_boundary_outputs_reject_booleans(
    inflow: object,
    outflow: object,
    message: str,
) -> None:
    solver = GodunovCTM(
        fd=make_fd(),
        length=1.0,
        n_cells=2,
        dt=0.1,
        boundary=_FixedBoundary(inflow, outflow),
    )
    with pytest.raises(TypeError, match=rf"boundary {message}.*boolean"):
        solver.interface_fluxes(0.1)


def test_ctm_public_arrays_have_irreversible_readonly_backing() -> None:
    solver = GodunovCTM(fd=make_fd(), length=1.0, n_cells=2, dt=0.1)
    fluxes, multipliers = solver.interface_fluxes(0.1)
    step = solver.step(0.1)
    simulation = solver.run(0.1, steps=1)

    arrays = (
        solver.cell_edges,
        solver.cell_centers,
        fluxes,
        multipliers,
        step.density,
        step.fluxes,
        step.capacity_multipliers,
        simulation.times,
        simulation.densities,
        simulation.fluxes,
        simulation.capacity_multipliers,
        simulation.final_density,
    )
    for values in arrays:
        assert not values.flags.writeable
        with pytest.raises(ValueError):
            values.setflags(write=True)


def test_ctm_rejects_one_ulp_density_excursions_without_projection() -> None:
    solver = GodunovCTM(fd=make_fd(), length=1.0, n_cells=2, dt=0.1)
    for invalid_density in (
        [float(np.nextafter(0.0, -np.inf)), 0.1],
        [0.1, float(np.nextafter(1.0, np.inf))],
    ):
        with pytest.raises(ValueError, match="density must lie"):
            solver.step(invalid_density)

class _NonCallableBoundary:
    fluxes = 0.0


def test_boundary_contract_requires_a_callable_flux_method() -> None:
    with pytest.raises(TypeError, match="callable fluxes"):
        GodunovCTM(
            fd=make_fd(),
            length=1.0,
            n_cells=2,
            dt=0.1,
            boundary=_NonCallableBoundary(),
        )


def test_step_result_metadata_and_physics_identities_reject_correlated_forgery() -> None:
    solver = GodunovCTM(
        fd=make_fd(),
        length=1.0,
        n_cells=2,
        dt=0.1,
        boundary=OpenBoundary(upstream_demand=0.2, downstream_supply=0.2),
    )
    result = solver.step([0.8, 0.1])

    assert result.dt == solver.dt
    assert result.dx == solver.dx
    assert result.capacity_multipliers[0] == 1.0
    assert result.capacity_multipliers[-1] == 1.0

    forged_multipliers = result.capacity_multipliers.copy()
    forged_multipliers[0] = 0.9
    with pytest.raises(ValueError, match="boundary capacity_multipliers"):
        replace(result, capacity_multipliers=forged_multipliers)

    mass_shift = 0.01
    with pytest.raises(ValueError, match="mass_after.*identity"):
        replace(
            result,
            mass_after=result.mass_after + mass_shift,
            balance_residual=result.balance_residual + mass_shift,
        )
    with pytest.raises(ValueError, match="inflow_mass.*identity"):
        replace(
            result,
            inflow_mass=result.inflow_mass + mass_shift,
            balance_residual=result.balance_residual - mass_shift,
        )
    with pytest.raises(ValueError, match="source_mass must equal zero"):
        replace(
            result,
            source_mass=mass_shift,
            balance_residual=result.balance_residual - mass_shift,
        )
    with pytest.raises(ValueError, match="deterministic identity"):
        replace(result, dt=result.dt * 1.5)
    with pytest.raises(ValueError, match="deterministic identity"):
        replace(result, dx=result.dx * 1.5)


def test_simulation_result_rejects_forged_trajectory_fields_and_metadata() -> None:
    fd = make_fd()
    solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=2,
        dt=0.1,
        boundary=OpenBoundary(upstream_demand=0.2, downstream_supply=0.2),
    )
    result = solver.run([0.8, 0.1], steps=1)

    assert result.fd is fd
    assert result.dt == solver.dt
    assert result.dx == solver.dx

    forged_densities = result.densities.copy()
    forged_densities[1, 0] += 0.01
    with pytest.raises(ValueError, match="next densities.*identity"):
        replace(result, densities=forged_densities)

    forged_fluxes = result.fluxes.copy()
    forged_fluxes[0, 1] *= 0.9
    with pytest.raises(ValueError, match="internal fluxes.*identity"):
        replace(result, fluxes=forged_fluxes)

    forged_multipliers = result.capacity_multipliers.copy()
    forged_multipliers[0, 1] = 0.5
    with pytest.raises(ValueError, match="internal fluxes.*identity"):
        replace(result, capacity_multipliers=forged_multipliers)

    record = result.ledger.steps[0]
    mass_shift = 0.05
    shifted_initial_mass = result.ledger.initial_mass + mass_shift
    shifted_mass_before = record.mass_before + mass_shift
    shifted_mass_after = record.mass_after + mass_shift
    shifted_residual = math.fsum(
        (
            shifted_mass_after,
            -shifted_mass_before,
            -record.inflow_mass,
            record.outflow_mass,
            -record.source_mass,
        )
    )
    shifted_record = replace(
        record,
        mass_before=shifted_mass_before,
        mass_after=shifted_mass_after,
        balance_residual=shifted_residual,
        cumulative_balance_residual=shifted_residual,
    )
    shifted_ledger = MassLedger(
        initial_mass=shifted_initial_mass,
        steps=(shifted_record,),
    )
    with pytest.raises(ValueError, match=r"ledger\.initial_mass.*identity"):
        replace(result, ledger=shifted_ledger)

    source_shift = 0.01
    source_mass_after = record.mass_after + source_shift
    source_residual = math.fsum(
        (
            source_mass_after,
            -record.mass_before,
            -record.inflow_mass,
            record.outflow_mass,
            -source_shift,
        )
    )
    source_record = replace(
        record,
        source_mass=source_shift,
        mass_after=source_mass_after,
        balance_residual=source_residual,
        cumulative_source_mass=source_shift,
        cumulative_balance_residual=source_residual,
    )
    source_ledger = MassLedger(
        initial_mass=result.ledger.initial_mass,
        steps=(source_record,),
    )
    with pytest.raises(ValueError, match="ledger source_mass must equal zero"):
        replace(result, ledger=source_ledger)

    alternative_fd = TriangularFundamentalDiagram(0.8, 0.4, 1.0)
    with pytest.raises(ValueError, match="internal fluxes.*identity"):
        replace(result, fd=alternative_fd)
    with pytest.raises(ValueError, match="identity"):
        replace(result, dt=float(np.nextafter(result.dt, np.inf)))
    with pytest.raises(ValueError, match="identity"):
        replace(result, dx=float(np.nextafter(result.dx, np.inf)))


def test_simulation_result_rejects_a_forged_but_ledger_aligned_time_grid() -> None:
    solver = GodunovCTM(fd=make_fd(), length=1.0, n_cells=2, dt=0.1)
    result = solver.run([0.2, 0.3], steps=2)
    forged_times = result.times.copy()
    forged_times[1] = float(np.nextafter(forged_times[1], np.inf))

    first = replace(result.ledger.steps[0], time_end=float(forged_times[1]))
    second = replace(result.ledger.steps[1], time_start=float(forged_times[1]))
    forged_ledger = MassLedger(
        initial_mass=result.ledger.initial_mass,
        steps=(first, second),
    )
    with pytest.raises(ValueError, match="times.*identity"):
        replace(
            result,
            times=forged_times,
            ledger=forged_ledger,
        )


def test_simulation_result_rejects_strict_fd_domain_and_boundary_evidence_forgery() -> None:
    solver = GodunovCTM(fd=make_fd(), length=1.0, n_cells=2, dt=0.1)
    result = solver.run([1.0, 0.0], steps=1)

    forged_densities = result.densities.copy()
    forged_densities[0, 0] = float(np.nextafter(1.0, np.inf))
    with pytest.raises(ValueError, match="densities must lie"):
        replace(result, densities=forged_densities)

    forged_multipliers = result.capacity_multipliers.copy()
    forged_multipliers[0, -1] = 0.9
    with pytest.raises(ValueError, match="boundary capacity_multipliers"):
        replace(result, capacity_multipliers=forged_multipliers)

    forged_fluxes = result.fluxes.copy()
    forged_fluxes[0, 0] = 1.0e-15
    with pytest.raises(ValueError, match="boundary inflow exceeds"):
        replace(result, fluxes=forged_fluxes)

def test_exact_direct_identities_reject_one_ulp_and_minimum_subnormal_attacks() -> None:
    smallest_positive = float(np.nextafter(0.0, np.inf))
    solver = GodunovCTM(fd=make_fd(), length=1.0, n_cells=2, dt=0.1)
    step = solver.step(0.1)
    assert step.balance_residual == 0.0

    with pytest.raises(ValueError, match="balance_residual.*identity"):
        replace(step, balance_residual=smallest_positive)

    simulation = solver.run([0.8, 0.1], steps=2)
    forged_fluxes = simulation.fluxes.copy()
    forged_fluxes[0, 1] = float(np.nextafter(forged_fluxes[0, 1], np.inf))
    with pytest.raises(ValueError, match="internal fluxes.*identity"):
        replace(simulation, fluxes=forged_fluxes)

    first, second = simulation.ledger.steps
    with pytest.raises(ValueError, match="balance_residual.*identity"):
        replace(
            first,
            balance_residual=float(
                np.nextafter(first.balance_residual, np.inf)
            ),
        )

    forged_cumulative_inflow = replace(
        first,
        cumulative_inflow_mass=float(
            np.nextafter(first.cumulative_inflow_mass, np.inf)
        ),
    )
    with pytest.raises(ValueError, match="cumulative_inflow_mass.*identity"):
        MassLedger(
            initial_mass=simulation.ledger.initial_mass,
            steps=(forged_cumulative_inflow,),
        )

    forged_cumulative_residual = replace(
        first,
        cumulative_balance_residual=float(
            np.nextafter(first.cumulative_balance_residual, np.inf)
        ),
    )
    with pytest.raises(
        ValueError,
        match="cumulative_balance_residual.*identity",
    ):
        MassLedger(
            initial_mass=simulation.ledger.initial_mass,
            steps=(forged_cumulative_residual,),
        )

    forged_mass_before = float(np.nextafter(second.mass_before, np.inf))
    forged_mass_after = float(np.nextafter(second.mass_after, np.inf))
    forged_step_residual = math.fsum(
        (
            forged_mass_after,
            -forged_mass_before,
            -second.inflow_mass,
            second.outflow_mass,
            -second.source_mass,
        )
    )
    forged_second = replace(
        second,
        mass_before=forged_mass_before,
        mass_after=forged_mass_after,
        balance_residual=forged_step_residual,
    )
    with pytest.raises(ValueError, match=r"steps\[1\]\.mass_before.*identity"):
        MassLedger(
            initial_mass=simulation.ledger.initial_mass,
            steps=(first, forged_second),
        )
