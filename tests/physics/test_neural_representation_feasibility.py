"""Finite representation fixtures, not trained fields or research trajectories.

These artificial coordinates distinguish an earliest causal cutoff from
conservation and distinguish endpoint assignment from a physical one-sided
trace. They supply no optimization result or complete trace theorem.
"""
from fractions import Fraction as Q

import pytest

torch = pytest.importorskip("torch")

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.neural_density_losses import (
    canonical_interface_traces,
    triangular_flux,
)

V, W, KJ = Q(125, 9), Q(25, 6), Q(3, 20)
DEMAND = Q(75, 416)
FREE_DENSITY = DEMAND / V
FD = TriangularFundamentalDiagram(float(V), float(W), float(KJ))
OFFSETS = (Q(0), Q(250), Q(500), Q(625))
LENGTHS = (Q(250), Q(250), Q(125), Q(125))


def artificial_cut_density(offset, local_x, time, density=FREE_DENSITY):
    """A rational artificial step, not a proposed production architecture."""
    return Q(0) if time < (offset + local_x) / V else density


def rational_flux(density):
    return min(V * density, W * (KJ - density))


@pytest.mark.parametrize("offset", OFFSETS)
def test_earliest_serial_causal_cut_is_exactly_zero_before_global_distance_over_v(offset):
    # Omitting an earlier road's distance would activate a downstream field too early.
    local_x = Q(17, 3)
    arrival = (offset + local_x) / V
    assert artificial_cut_density(offset, local_x, arrival / 2) == 0
    assert artificial_cut_density(offset, local_x, arrival) == FREE_DENSITY
    assert artificial_cut_density(offset, local_x, arrival + Q(1, 7)) == FREE_DENSITY
    # Actual passage can be later because of signals; this is only a causal lower bound.
    assert arrival == (offset + local_x) * Q(9, 125)


def test_initial_interior_is_empty_on_every_serial_segment():
    # A nonzero initial neural interior cannot be concealed by its boundary value.
    for offset, length in zip(OFFSETS, LENGTHS):
        for local_x in (Q(1, 10), length / 2, length):
            assert artificial_cut_density(offset, local_x, Q(0)) == 0


def test_positive_time_source_cut_does_not_suppress_the_prescribed_free_trace():
    # A global time-ramp would rule out this immediate admissible entrance trace.
    assert FREE_DENSITY == Q(27, 2080)
    for time in (Q(1, 100), Q(1), Q(5)):
        assert artificial_cut_density(Q(0), Q(0), time) == FREE_DENSITY
    assert rational_flux(FREE_DENSITY) == DEMAND
    assert FD.flux(float(FREE_DENSITY)) == pytest.approx(float(DEMAND), abs=1e-15)


def test_free_flow_vacuum_step_on_the_v_cut_satisfies_rankine_hugoniot():
    # A jump's movement must match its flux/density ratio, not merely its support.
    left, right = FREE_DENSITY, Q(0)
    flux_jump, density_jump = rational_flux(left) - rational_flux(right), left - right
    assert flux_jump - V * density_jump == 0
    assert flux_jump / density_jump == V
    assert FD.flux(float(left)) - FD.flux(float(right)) == pytest.approx(float(V * density_jump))


def test_congested_density_on_the_same_v_cut_is_not_automatically_conservative():
    # This reachable artificial amplitude refutes a blanket conservation claim for masks.
    left, right = KJ / 2, Q(0)
    assert left > Q(9, 260)  # It is on the congested branch of the unchanged diagram.
    flux_jump, density_jump = rational_flux(left) - rational_flux(right), left - right
    assert flux_jump - V * density_jump == Q(-35, 48)
    assert flux_jump / density_jump == W
    assert FD.flux(float(left)) == pytest.approx(float(Q(5, 16)))


@pytest.mark.parametrize("green", [True, False])
def test_full_demand_and_receiving_have_the_declared_signal_canonical_traces(green):
    # Full upstream demand and downstream receiving select different legal trace roots.
    tensor = lambda value: torch.tensor(value, dtype=torch.float64)
    cap = FD.capacity if green else 0.0
    q, left, right = canonical_interface_traces(FD, tensor(FD.jam_density), tensor(0.0), cap)
    expected = ((FD.critical_density, FD.critical_density) if green else (FD.jam_density, 0.0))
    torch.testing.assert_close(torch.stack((left, right)), tensor(expected), atol=1e-15, rtol=0.0)
    torch.testing.assert_close(q, tensor(cap), atol=1e-15, rtol=0.0)
    torch.testing.assert_close(triangular_flux(FD, left), q, atol=1e-15, rtol=0.0)
    torch.testing.assert_close(triangular_flux(FD, right), q, atol=1e-15, rtol=0.0)


def test_empty_road_red_does_not_force_upstream_jam():
    # A red signal has zero capacity, but an empty upstream road has zero sending demand.
    zero = torch.tensor(0.0, dtype=torch.float64)
    q, left, right = canonical_interface_traces(FD, zero, zero, zero)
    torch.testing.assert_close(torch.stack((q, left, right)), torch.zeros(3, dtype=torch.float64),
                               atol=0.0, rtol=0.0)


@pytest.mark.parametrize("side", ["left", "right"])
def test_endpoint_overwrite_does_not_change_finite_neighbourhood_values(side):
    # Constant artificial interior values illustrate why endpoint assignment alone
    # does not impose the one-sided physical trace; finite samples are not a general proof.
    length = Q(125)
    endpoint = Q(0) if side == "left" else length
    interior = KJ if side == "left" else FREE_DENSITY
    overwritten = FREE_DENSITY if side == "left" else KJ

    def assigned_density(position):
        return overwritten if position == endpoint else interior

    samples = [Q(1, 2 ** power) for power in (1, 4, 8, 16)]
    positions = samples if side == "left" else [length - value for value in samples]
    assert assigned_density(endpoint) == overwritten
    assert all(assigned_density(position) == interior for position in positions)
    assert all(abs(assigned_density(position) - assigned_density(endpoint))
               == abs(interior - overwritten) > 0 for position in positions)
