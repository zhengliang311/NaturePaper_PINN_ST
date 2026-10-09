"""Instantaneous constrained Riemann solver for one triangular LWR diagram.

The point capacity changes admissible passage, not either fundamental diagram.
Classical entropy waves connect far-field states to the one-sided traces. An
active bottleneck additionally admits a stationary congested-to-free jump at
the constraint; homogeneous Kruzkov entropy is not imposed across that jump.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

from .fundamental_diagram import TriangularFundamentalDiagram


@dataclass(frozen=True, slots=True)
class OutgoingWave:
    kind: str
    left_density: float
    right_density: float
    minimum_speed: float | None
    maximum_speed: float | None


@dataclass(frozen=True, slots=True)
class PointCapacityRiemannSolution:
    flux: float
    unconstrained_flux: float
    left_trace: float
    right_trace: float
    active_limiters: tuple[str, ...]
    point_constraint_active: bool
    interface_jump_kind: str
    left_wave: OutgoingWave
    right_wave: OutgoingWave


def _wave(fd: TriangularFundamentalDiagram, left: float, right: float) -> OutgoingWave:
    if left == right:
        return OutgoingWave("NONE", left, right, None, None)
    critical = fd.critical_density
    if max(left, right) <= critical:
        speed = fd.free_flow_speed
        return OutgoingWave("CONTACT", left, right, speed, speed)
    if min(left, right) >= critical:
        speed = -fd.congestion_wave_speed
        return OutgoingWave("CONTACT", left, right, speed, speed)
    if left < right:
        speed = (float(fd.flux(right)) - float(fd.flux(left))) / (right - left)
        return OutgoingWave("SHOCK", left, right, speed, speed)
    return OutgoingWave(
        "RAREFACTION", left, right, -fd.congestion_wave_speed, fd.free_flow_speed
    )


def solve_point_capacity_riemann(
    fd: TriangularFundamentalDiagram,
    left_density: float,
    right_density: float,
    point_capacity: float,
) -> PointCapacityRiemannSolution:
    """Select shared passage and canonical admissible one-sided traces.

    At an exact demand tie, retain a free upstream state. At an exact supply
    tie, retain a congested downstream state. Thus a stationary classical
    shock already at the interface is not reported as an outgoing wave.
    Ties are exact comparisons, not tolerance-based changes to the model.
    Call at each declared capacity stage; this function performs no evolution.
    """
    if isinstance(left_density, bool) or isinstance(right_density, bool):
        raise TypeError("densities must be real scalars")
    left, right = float(left_density), float(right_density)
    demand, supply = float(fd.demand(left)), float(fd.supply(right))
    if isinstance(point_capacity, bool):
        raise TypeError("point_capacity must be a real scalar")
    capacity = float(point_capacity)
    if not math.isfinite(capacity) or not 0.0 <= capacity <= fd.capacity:
        raise ValueError("point_capacity must lie in [0, fundamental-diagram capacity]")
    unconstrained = min(demand, supply)
    flux = min(unconstrained, capacity)
    critical = fd.critical_density
    if flux == fd.capacity:
        free_root = congested_root = critical
    else:
        free_root = flux / fd.free_flow_speed
        congested_root = fd.jam_density - flux / fd.congestion_wave_speed
    left_trace = left if left <= critical and flux == demand else congested_root
    right_trace = right if right >= critical and flux == supply else free_root
    active = flux < unconstrained
    jump = "NONE" if left_trace == right_trace else (
        "CONSTRAINED_STATIONARY" if active else "CLASSICAL_STATIONARY"
    )
    limiters = tuple(
        name for name, value in (("DEMAND", demand), ("SUPPLY", supply),
                                 ("POINT_CAPACITY", capacity)) if value == flux
    )
    return PointCapacityRiemannSolution(
        flux, unconstrained, left_trace, right_trace, limiters, active, jump,
        _wave(fd, left, left_trace), _wave(fd, right_trace, right),
    )
