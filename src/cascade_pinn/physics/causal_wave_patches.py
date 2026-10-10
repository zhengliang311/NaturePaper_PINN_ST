"""Finite analytical LWR patches for artificial representation checks.

The local point constraint is x=0, with upstream x<0 and downstream x>0.
Time is measured from one declared switch. Constant initial states and one
constant post-switch point capacity give a self-similar constrained Riemann
solution. No time stepping, wave interaction or multi-switch evolution occurs.

For a triangular diagram every classical wave has a piecewise constant
profile; a rarefaction has a critical-density plateau between its two contact
fronts. Inventory is integrated analytically from those pieces, without
quadrature. Arithmetic has the precision of the supplied floating-point FD.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math

from .fundamental_diagram import TriangularFundamentalDiagram
from .point_capacity_interface import (
    OutgoingWave,
    PointCapacityRiemannSolution,
    solve_point_capacity_riemann,
)


@dataclass(frozen=True, slots=True)
class WaveFront:
    """One front, with physical left/right states in increasing x order.

    ``side`` is left, right or interface. The interface front may be a
    constrained stationary jump; homogeneous entropy is not imposed across
    that jump. Classical contacts and shocks on either road retain their
    usual LWR entropy interpretation.
    """

    side: str
    kind: str
    speed_m_per_s: float
    position_m: float
    left_density: float
    right_density: float


def _finite_scalar(value: float, name: str) -> float:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a real scalar")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _time(value: float) -> float:
    time = _finite_scalar(value, "time_s")
    if time < 0.0:
        raise ValueError("time_s must be nonnegative")
    return time


def _pieces(
    wave: OutgoingWave, time_s: float, fd: TriangularFundamentalDiagram,
) -> tuple[tuple[float, float, float], ...]:
    """Half-open whole-line pieces for a classical wave."""
    if wave.kind == "NONE":
        return ((-math.inf, math.inf, wave.left_density),)
    if wave.kind == "RAREFACTION":
        return (
            (-math.inf, -fd.congestion_wave_speed * time_s, wave.left_density),
            (-fd.congestion_wave_speed * time_s, fd.free_flow_speed * time_s,
             fd.critical_density),
            (fd.free_flow_speed * time_s, math.inf, wave.right_density),
        )
    front = float(wave.minimum_speed) * time_s
    return ((-math.inf, front, wave.left_density),
            (front, math.inf, wave.right_density))


@dataclass(frozen=True, slots=True)
class ConstrainedRiemannPatch:
    """One constant-capacity patch with genuine spatial one-sided traces.

    Use ``(k_c,k_c,0)`` for closing a fully supplied signal,
    ``(k_j,0,C)`` for opening a queued signal, and ``(0,0,0)`` for a red
    signal on empty roads. A free upstream state ``d/v`` with right state
    zero and capacity zero produces the cross-branch closure shock. Legal
    intermediate densities and point capacities use the existing canonical
    solver, without changing its exact tie selection.
    """

    fd: TriangularFundamentalDiagram
    left_density: float
    right_density: float
    point_capacity: float
    solution: PointCapacityRiemannSolution = field(init=False)

    def __post_init__(self) -> None:
        solution = solve_point_capacity_riemann(
            self.fd, self.left_density, self.right_density, self.point_capacity,
        )
        object.__setattr__(self, "left_density", solution.left_wave.left_density)
        object.__setattr__(self, "right_density", solution.right_wave.right_density)
        object.__setattr__(self, "point_capacity", float(self.point_capacity))
        object.__setattr__(self, "solution", solution)

    def density(
        self, x_m: float, time_s: float, *, interface_side: str | None = None,
    ) -> float:
        """Evaluate density at a finite coordinate; x=0 requires a side.

        Away from x=0 a front itself takes its right-hand value. At x=0 the
        value is the actual half-road limit, not a separately overwritten
        endpoint. At t=0 these are the initial far-field limits; at every
        t>0 they are the post-switch traces.
        """
        x, time = _finite_scalar(x_m, "x_m"), _time(time_s)
        if x == 0.0:
            if interface_side not in ("left", "right"):
                raise ValueError("x=0 requires interface_side='left' or 'right'")
            wave = self.solution.left_wave if interface_side == "left" else self.solution.right_wave
            for lower, upper, density in _pieces(wave, time, self.fd):
                if ((interface_side == "left" and lower < 0.0 <= upper)
                        or (interface_side == "right" and lower <= 0.0 < upper)):
                    return density
        else:
            wave = self.solution.left_wave if x < 0.0 else self.solution.right_wave
            for lower, upper, density in _pieces(wave, time, self.fd):
                if lower <= x < upper:
                    return density
        raise RuntimeError("analytical profile does not cover the requested coordinate")

    def traces(self, time_s: float) -> tuple[float, float]:
        """Return actual x=0- and x=0+ limits, including initial limits at t=0."""
        return (self.density(0.0, time_s, interface_side="left"),
                self.density(0.0, time_s, interface_side="right"))

    def inventory(self, left_m: float, right_m: float, time_s: float) -> float:
        """Return integral of density over any finite [left_m,right_m], in veh.

        The interval may cross the constraint or outgoing fronts. Its
        endpoints have zero measure; a zero-width interval has zero stock.
        """
        left = _finite_scalar(left_m, "left_m")
        right = _finite_scalar(right_m, "right_m")
        time = _time(time_s)
        if right < left:
            raise ValueError("right_m must not precede left_m")
        terms = []
        for wave, side_lower, side_upper in (
            (self.solution.left_wave, -math.inf, 0.0),
            (self.solution.right_wave, 0.0, math.inf),
        ):
            for lower, upper, density in _pieces(wave, time, self.fd):
                width = max(0.0, min(right, upper, side_upper)
                            - max(left, lower, side_lower))
                terms.append(width * density)
        return math.fsum(terms)

    def wave_fronts(self, time_s: float) -> tuple[WaveFront, ...]:
        """Return outgoing classical fronts and any stationary interface jump.

        At t=0 all front locations coincide, but their stated speeds describe
        the post-switch solution. A triangular rarefaction is listed as its
        two contacts. No zero-strength front is listed.
        """
        time = _time(time_s)
        fronts = []
        for side, wave in (("left", self.solution.left_wave),
                           ("right", self.solution.right_wave)):
            if wave.kind == "NONE":
                continue
            transitions = (
                ((-self.fd.congestion_wave_speed, wave.left_density,
                  self.fd.critical_density, "CONTACT"),
                 (self.fd.free_flow_speed, self.fd.critical_density,
                  wave.right_density, "CONTACT"))
                if wave.kind == "RAREFACTION" else
                ((float(wave.minimum_speed), wave.left_density, wave.right_density, wave.kind),)
            )
            for speed, left, right, kind in transitions:
                if left != right and ((side == "left" and speed < 0.0)
                                      or (side == "right" and speed > 0.0)):
                    fronts.append(WaveFront(side, kind, speed, speed * time, left, right))
        if self.solution.interface_jump_kind != "NONE":
            # Front descriptors refer to the post-switch Riemann solution,
            # including at their common t=0 origin. Density/traces at t=0
            # continue to return the initial half-road limits instead.
            left, right = self.solution.left_trace, self.solution.right_trace
            fronts.append(WaveFront("interface", self.solution.interface_jump_kind,
                                    0.0, 0.0, left, right))
        return tuple(sorted(fronts, key=lambda front: front.speed_m_per_s))


def free_flow_source_patch(
    fd: TriangularFundamentalDiagram, demand: float,
) -> ConstrainedRiemannPatch:
    """Free reservoir feeding an initially empty downstream half-road.

    For 0<=demand<=C the right road is empty for x>v*t and has density
    demand/v behind that source front. Its t>0 source trace is demand/v.
    """
    flow = _finite_scalar(demand, "demand")
    if not 0.0 <= flow <= fd.capacity:
        raise ValueError("demand must lie in [0, fundamental-diagram capacity]")
    return ConstrainedRiemannPatch(fd, flow / fd.free_flow_speed, 0.0, fd.capacity)
