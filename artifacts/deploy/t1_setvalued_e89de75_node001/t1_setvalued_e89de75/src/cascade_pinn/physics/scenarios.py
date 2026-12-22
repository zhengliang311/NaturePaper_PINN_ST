"""Deterministic Riemann and incident/bottleneck helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .fundamental_diagram import TriangularFundamentalDiagram


class CapacityMultiplier(Protocol):
    """Time-dependent multiplier applied to one internal interface capacity."""

    def __call__(self, time: float) -> float: ...


def _validate_multiplier(value: float, *, name: str = "capacity multiplier") -> float:
    value = float(value)
    if not np.isfinite(value) or value < 0.0 or value > 1.0:
        raise ValueError(f"{name} must be finite and in [0, 1]; got {value!r}")
    return value


@dataclass(frozen=True, slots=True)
class ConstantCapacityProfile:
    """Constant interface-capacity factor, useful for a fixed bottleneck."""

    multiplier: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "multiplier", _validate_multiplier(self.multiplier))

    def __call__(self, time: float) -> float:
        if not np.isfinite(float(time)):
            raise ValueError("time must be finite")
        return self.multiplier


@dataclass(frozen=True, slots=True)
class IncidentCapacityProfile:
    """Abrupt incident followed by constant impairment and linear recovery.

    The multiplier is one before ``onset``, equals ``reduced_multiplier`` from
    onset through the start of clearance, recovers linearly during
    ``[clearance, recovery_end)``, and is one thereafter.  A value of zero
    models complete closure without deleting vehicles or adding a mass sink.
    """

    onset: float
    clearance: float
    recovery_end: float
    reduced_multiplier: float

    def __post_init__(self) -> None:
        onset = float(self.onset)
        clearance = float(self.clearance)
        recovery_end = float(self.recovery_end)
        if not all(np.isfinite(value) for value in (onset, clearance, recovery_end)):
            raise ValueError("incident phase times must be finite")
        if not onset <= clearance <= recovery_end:
            raise ValueError("incident times must satisfy onset <= clearance <= recovery_end")
        object.__setattr__(self, "onset", onset)
        object.__setattr__(self, "clearance", clearance)
        object.__setattr__(self, "recovery_end", recovery_end)
        object.__setattr__(
            self, "reduced_multiplier", _validate_multiplier(self.reduced_multiplier)
        )

    def __call__(self, time: float) -> float:
        time = float(time)
        if not np.isfinite(time):
            raise ValueError("time must be finite")
        if time < self.onset:
            return 1.0
        if time < self.clearance:
            return self.reduced_multiplier
        if time < self.recovery_end:
            duration = self.recovery_end - self.clearance
            if duration == 0.0:
                return 1.0
            fraction = (time - self.clearance) / duration
            return self.reduced_multiplier + fraction * (1.0 - self.reduced_multiplier)
        return 1.0


@dataclass(frozen=True, slots=True)
class InterfaceIncident:
    """Capacity restriction located between cells ``interface-1`` and ``interface``."""

    interface: int
    profile: CapacityMultiplier
    name: str = "incident"

    def __post_init__(self) -> None:
        if isinstance(self.interface, bool) or not isinstance(self.interface, (int, np.integer)):
            raise TypeError("interface must be an integer")
        object.__setattr__(self, "interface", int(self.interface))
        if not callable(self.profile):
            raise TypeError("profile must be callable")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name must be a non-empty string")

    def multiplier_at(self, time: float) -> float:
        return _validate_multiplier(self.profile(float(time)), name=f"{self.name} multiplier")


def fixed_bottleneck(
    *, interface: int, multiplier: float, name: str = "fixed_bottleneck"
) -> InterfaceIncident:
    """Construct a deterministic fixed internal capacity bottleneck."""

    return InterfaceIncident(
        interface=interface,
        profile=ConstantCapacityProfile(multiplier),
        name=name,
    )


def incident_with_recovery(
    *,
    interface: int,
    onset: float,
    clearance: float,
    recovery_end: float,
    reduced_multiplier: float,
    name: str = "incident_with_recovery",
) -> InterfaceIncident:
    """Construct an abrupt incident with a deterministic linear recovery phase."""

    return InterfaceIncident(
        interface=interface,
        profile=IncidentCapacityProfile(
            onset=onset,
            clearance=clearance,
            recovery_end=recovery_end,
            reduced_multiplier=reduced_multiplier,
        ),
        name=name,
    )


def riemann_flux(
    fd: TriangularFundamentalDiagram,
    left_density: float,
    right_density: float,
    *,
    capacity_multiplier: float = 1.0,
) -> float:
    """Godunov flux for a triangular-FD Riemann interface."""

    multiplier = _validate_multiplier(capacity_multiplier)
    return min(
        float(fd.demand(left_density)),
        float(fd.supply(right_density)),
        multiplier * fd.capacity,
    )


@dataclass(frozen=True, slots=True)
class RiemannProblem:
    """Deterministic two-state scalar LWR initial-value problem."""

    fd: TriangularFundamentalDiagram
    left_density: float
    right_density: float
    discontinuity: float

    def __post_init__(self) -> None:
        left = float(self.left_density)
        right = float(self.right_density)
        discontinuity = float(self.discontinuity)
        self.fd._density_array(left)
        self.fd._density_array(right)
        if not np.isfinite(discontinuity):
            raise ValueError("discontinuity must be finite")
        object.__setattr__(self, "left_density", left)
        object.__setattr__(self, "right_density", right)
        object.__setattr__(self, "discontinuity", discontinuity)

    @property
    def wave_type(self) -> str:
        if self.left_density < self.right_density:
            return "shock"
        if self.left_density > self.right_density:
            return "rarefaction"
        return "constant"

    @property
    def shock_speed(self) -> float:
        """Rankine-Hugoniot speed (defined for unequal states)."""

        difference = self.right_density - self.left_density
        if difference == 0.0:
            raise ValueError("shock speed is undefined for identical states")
        flux_difference = float(self.fd.flux(self.right_density)) - float(
            self.fd.flux(self.left_density)
        )
        return flux_difference / difference

    def shock_position(self, time: float) -> float:
        if self.wave_type != "shock":
            raise ValueError("shock_position is only defined when left_density < right_density")
        time = float(time)
        if not np.isfinite(time) or time < 0.0:
            raise ValueError("time must be finite and non-negative")
        return self.discontinuity + self.shock_speed * time

    def initial_density(self, locations: ArrayLike) -> NDArray[np.float64]:
        """Sample the initial data; the discontinuity itself takes the right state."""

        x = np.asarray(locations, dtype=np.float64)
        if not np.all(np.isfinite(x)):
            raise ValueError("locations must be finite")
        return np.where(x < self.discontinuity, self.left_density, self.right_density)

    def exact_shock_cell_averages(
        self, cell_edges: ArrayLike, *, time: float
    ) -> NDArray[np.float64]:
        """Exact finite-volume cell averages for the two-state shock solution."""

        if self.wave_type != "shock":
            raise ValueError("exact_shock_cell_averages requires a shock Riemann problem")
        edges = np.asarray(cell_edges, dtype=np.float64)
        if edges.ndim != 1 or edges.size < 2 or not np.all(np.isfinite(edges)):
            raise ValueError("cell_edges must be a finite one-dimensional array")
        widths = np.diff(edges)
        if np.any(widths <= 0.0):
            raise ValueError("cell_edges must be strictly increasing")
        position = self.shock_position(time)
        left_lengths = np.clip(position - edges[:-1], 0.0, widths)
        fractions = left_lengths / widths
        return fractions * self.left_density + (1.0 - fractions) * self.right_density

    def exact_rarefaction_cell_averages(
        self, cell_edges: ArrayLike, *, time: float
    ) -> NDArray[np.float64]:
        """Exact cell averages for a triangular-flux rarefaction entropy solution.

        When the states straddle the critical density, the two affine flux
        branches produce a critical-density plateau bounded by characteristics
        moving at ``-w`` and ``v``.  If both states lie on one affine branch,
        the rarefaction degenerates to a contact discontinuity.
        """

        if self.wave_type != "rarefaction":
            raise ValueError(
                "exact_rarefaction_cell_averages requires a rarefaction Riemann problem"
            )
        edges = np.asarray(cell_edges, dtype=np.float64)
        if edges.ndim != 1 or edges.size < 2 or not np.all(np.isfinite(edges)):
            raise ValueError("cell_edges must be a finite one-dimensional array")
        widths = np.diff(edges)
        if np.any(widths <= 0.0):
            raise ValueError("cell_edges must be strictly increasing")
        time = float(time)
        if not np.isfinite(time) or time < 0.0:
            raise ValueError("time must be finite and non-negative")

        critical = self.fd.critical_density
        if self.left_density >= critical >= self.right_density:
            left_front = self.discontinuity - self.fd.congestion_wave_speed * time
            right_front = self.discontinuity + self.fd.free_flow_speed * time
            left_lengths = np.clip(left_front - edges[:-1], 0.0, widths)
            right_lengths = np.clip(edges[1:] - right_front, 0.0, widths)
            critical_lengths = widths - left_lengths - right_lengths
            return (
                left_lengths * self.left_density
                + critical_lengths * critical
                + right_lengths * self.right_density
            ) / widths

        speed = (
            -self.fd.congestion_wave_speed
            if self.right_density >= critical
            else self.fd.free_flow_speed
        )
        position = self.discontinuity + speed * time
        left_lengths = np.clip(position - edges[:-1], 0.0, widths)
        fractions = left_lengths / widths
        return fractions * self.left_density + (1.0 - fractions) * self.right_density
