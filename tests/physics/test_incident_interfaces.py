import numpy as np
import pytest

from cascade_pinn.physics import (
    ClosedBoundary,
    GodunovCTM,
    IncidentCapacityProfile,
    OpenBoundary,
    TriangularFundamentalDiagram,
    fixed_bottleneck,
    incident_with_recovery,
)


def make_fd() -> TriangularFundamentalDiagram:
    return TriangularFundamentalDiagram(1.0, 0.5, 1.0)


def test_complete_internal_closure_has_zero_flux_and_is_not_a_mass_sink() -> None:
    fd = make_fd()
    interface = 10
    closure = incident_with_recovery(
        interface=interface,
        onset=0.0,
        clearance=100.0,
        recovery_end=100.0,
        reduced_multiplier=0.0,
        name="full_closure",
    )
    solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=20,
        dt=0.04,
        boundary=ClosedBoundary(),
        incidents=(closure,),
    )
    initial = np.full(solver.n_cells, 0.2)
    result = solver.run(initial, steps=100)

    np.testing.assert_array_equal(result.capacity_multipliers[:, interface], 0.0)
    np.testing.assert_array_equal(result.fluxes[:, interface], 0.0)
    assert result.ledger.cumulative_source_mass == 0.0
    assert result.ledger.final_mass == pytest.approx(result.ledger.initial_mass, abs=1e-13)
    # With closed outer boundaries and a sealed internal interface, each side
    # has its own exact vehicle account.
    left_mass = np.sum(result.densities[:, :interface], axis=1) * solver.dx
    right_mass = np.sum(result.densities[:, interface:], axis=1) * solver.dx
    np.testing.assert_allclose(left_mass, left_mass[0], rtol=0.0, atol=1e-13)
    np.testing.assert_allclose(right_mass, right_mass[0], rtol=0.0, atol=1e-13)


def test_fixed_bottleneck_applies_only_to_named_internal_interface() -> None:
    fd = make_fd()
    bottleneck = fixed_bottleneck(interface=4, multiplier=0.4)
    solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=8,
        dt=0.1,
        boundary=OpenBoundary(fd.capacity, fd.capacity),
        incidents=(bottleneck,),
    )
    state = np.full(solver.n_cells, fd.critical_density)
    fluxes, multipliers = solver.interface_fluxes(state, time=7.0)

    assert multipliers[4] == pytest.approx(0.4)
    np.testing.assert_allclose(np.delete(multipliers, 4), 1.0)
    assert fluxes[4] == pytest.approx(0.4 * fd.capacity)
    np.testing.assert_allclose(np.delete(fluxes, 4), fd.capacity)


def test_abrupt_closure_and_linear_recovery_are_time_deterministic() -> None:
    profile = IncidentCapacityProfile(
        onset=1.0,
        clearance=2.0,
        recovery_end=4.0,
        reduced_multiplier=0.0,
    )
    assert profile(0.999) == 1.0
    assert profile(1.0) == 0.0
    assert profile(1.999) == 0.0
    assert profile(2.0) == 0.0
    assert profile(3.0) == pytest.approx(0.5)
    assert profile(4.0) == 1.0


def test_flow_resumes_during_recovery_without_source_mass() -> None:
    fd = make_fd()
    interface = 5
    incident = incident_with_recovery(
        interface=interface,
        onset=0.0,
        clearance=0.2,
        recovery_end=0.4,
        reduced_multiplier=0.0,
    )
    solver = GodunovCTM(
        fd=fd,
        length=1.0,
        n_cells=10,
        dt=0.05,
        boundary=OpenBoundary.from_reservoir_densities(
            fd, upstream_density=0.2, downstream_density=0.2
        ),
        incidents=(incident,),
    )
    state = np.full(solver.n_cells, 0.2)

    closed_flux, _ = solver.interface_fluxes(state, time=0.1)
    recovering_flux, recovering_multiplier = solver.interface_fluxes(state, time=0.3)
    recovered_flux, recovered_multiplier = solver.interface_fluxes(state, time=0.5)
    assert closed_flux[interface] == 0.0
    assert recovering_multiplier[interface] == pytest.approx(0.5)
    assert recovering_flux[interface] == pytest.approx(0.5 * fd.capacity)
    assert recovered_multiplier[interface] == 1.0
    assert recovered_flux[interface] == pytest.approx(0.2)

    result = solver.run(state, steps=12)
    assert all(record.source_mass == 0.0 for record in result.ledger.steps)
    assert result.ledger.relative_balance_error < 1e-12


def test_incident_must_be_on_an_internal_interface() -> None:
    fd = make_fd()
    incident = fixed_bottleneck(interface=0, multiplier=0.5)
    with pytest.raises(ValueError, match="incident interface"):
        GodunovCTM(fd=fd, length=1.0, n_cells=10, dt=0.05, incidents=(incident,))
