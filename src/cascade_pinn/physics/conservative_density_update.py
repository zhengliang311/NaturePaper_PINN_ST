"""Finite-volume density-field prerequisites for four serial control volumes.

For a triangular diagram, a cell's own density affects outgoing demand only
below critical density and incoming supply only above it. The diagonal slope
of this Euler map is therefore at least 1-dt*max(v,w)/dx; off-diagonal slopes
are nonnegative. Continuity extends monotonicity through exact branch ties.
Its zero-state image is nonnegative and its jam-state image is at most jam,
so CFL<=1 gives an invariant density interval without clipping.

For ordered a<=b, telescoping shared flows gives weighted mass difference
M(Tb)-M(Ta)<=M(b)-M(a): entering flow decreases with the first density and
exiting flow increases with the last. Apply this to min(u,z) and max(u,z),
then monotonicity gives ||Tu-Tz||_dx<=||u-z||_dx. For any candidate cell means
h and candidate next means y, r=y-T(h); the triangle inequality yields
||y-T(z)||_dx<=||h-z||_dx+||r||_dx. This statement is a discrete residual
bound, not a continuous neural-field entropy or posterior error guarantee.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from .fundamental_diagram import TriangularFundamentalDiagram


@dataclass(frozen=True, slots=True)
class ConservativeDensityStep:
    densities: tuple[float, ...]
    shared_fluxes: tuple[float, ...]
    cell_cfl: tuple[float, ...]
    mass_balance_residual_veh: float


def weighted_l1(values, widths) -> float:
    """Vehicle-scaled L1 norm of the four cell-average density differences."""
    if len(values) != 4 or len(widths) != 4:
        raise ValueError("four computational control volumes required")
    return math.fsum(float(dx) * abs(float(value)) for dx, value in zip(widths, values))


def conservative_density_step(
    fd: TriangularFundamentalDiagram, densities, widths, dt: float,
    signal_gates, point_capacity_fraction: float,
    *, source_demand: float, sink_supply: float,
) -> ConservativeDensityStep:
    """One shared-flow conservative Euler map; never a complete trajectory."""
    if len(densities) != 4 or len(widths) != 4 or len(signal_gates) != 2:
        raise ValueError("four control volumes and two signal permissions required")
    rho, dx = tuple(map(float, densities)), tuple(map(float, widths))
    gates = tuple(map(float, signal_gates)) + (float(point_capacity_fraction),)
    dt, demand, supply = float(dt), float(source_demand), float(sink_supply)
    if not all(math.isfinite(value) and value > 0 for value in (*dx, dt)):
        raise ValueError("positive finite widths and time step required")
    if not all(math.isfinite(value) and 0 <= value <= 1 for value in gates):
        raise ValueError("signal and point capacity fractions must lie in [0,1]")
    if not all(math.isfinite(value) and 0 <= value <= fd.capacity for value in (demand, supply)):
        raise ValueError("boundary demand and supply must lie in [0,C]")
    sending = tuple(float(fd.demand(value)) for value in rho)
    receiving = tuple(float(fd.supply(value)) for value in rho)
    cfl = tuple(dt * fd.maximum_wave_speed / width for width in dx)
    if max(cfl) > 1.0:
        raise ValueError("CFL condition max(v,w)*dt/dx<=1 required")
    flux = (min(demand, receiving[0]),
            *(min(sending[i], receiving[i+1], fd.capacity * gates[i]) for i in range(3)),
            min(sending[-1], supply))
    updated = tuple(rho[i] + dt / dx[i] * (flux[i] - flux[i+1]) for i in range(4))
    mass_difference = math.fsum(dx[i] * (updated[i] - rho[i]) for i in range(4))
    residual = mass_difference - dt * (flux[0] - flux[-1])
    return ConservativeDensityStep(updated, tuple(flux), cfl, residual)
