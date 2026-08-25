"""First-order traffic-flow constitutive relations.

The reference solver deliberately keeps the constitutive model small and
explicit.  Densities are measured in vehicles per unit distance and flows in
vehicles per unit time; callers are responsible for using a consistent unit
system.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray


def _positive_finite(name: str, value: float) -> float:
    value = float(value)
    if not np.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be finite and strictly positive; got {value!r}")
    return value


@dataclass(frozen=True, slots=True)
class TriangularFundamentalDiagram:
    """Triangular LWR fundamental diagram.

    Parameters
    ----------
    free_flow_speed:
        Positive free-flow characteristic speed ``v``.
    congestion_wave_speed:
        Positive magnitude ``w`` of the backward congested characteristic.
    jam_density:
        Maximum admissible density ``rho_j``.
    """

    free_flow_speed: float
    congestion_wave_speed: float
    jam_density: float

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "free_flow_speed", _positive_finite("free_flow_speed", self.free_flow_speed)
        )
        object.__setattr__(
            self,
            "congestion_wave_speed",
            _positive_finite("congestion_wave_speed", self.congestion_wave_speed),
        )
        object.__setattr__(self, "jam_density", _positive_finite("jam_density", self.jam_density))

    @property
    def critical_density(self) -> float:
        """Density at which the two linear branches meet."""

        v = self.free_flow_speed
        w = self.congestion_wave_speed
        return w * self.jam_density / (v + w)

    @property
    def capacity(self) -> float:
        """Maximum equilibrium flow."""

        return self.free_flow_speed * self.critical_density

    @property
    def maximum_wave_speed(self) -> float:
        """Largest characteristic-speed magnitude."""

        return max(self.free_flow_speed, self.congestion_wave_speed)

    def _density_array(self, density: ArrayLike) -> NDArray[np.float64]:
        values = np.asarray(density, dtype=np.float64)
        if not np.all(np.isfinite(values)):
            raise ValueError("density must contain only finite values")
        tolerance = 64.0 * np.finfo(np.float64).eps * max(1.0, self.jam_density)
        if np.any(values < -tolerance) or np.any(values > self.jam_density + tolerance):
            raise ValueError(f"density must lie in [0, {self.jam_density}]")
        return np.clip(values, 0.0, self.jam_density)

    @staticmethod
    def _scalar_or_array(
        original: ArrayLike, values: NDArray[np.float64]
    ) -> float | NDArray[np.float64]:
        if np.asarray(original).ndim == 0:
            return float(values)
        return values

    def flux(self, density: ArrayLike) -> float | NDArray[np.float64]:
        """Evaluate ``min(v*rho, w*(rho_j-rho))``."""

        rho = self._density_array(density)
        values = np.minimum(
            self.free_flow_speed * rho,
            self.congestion_wave_speed * (self.jam_density - rho),
        )
        return self._scalar_or_array(density, values)

    def demand(self, density: ArrayLike) -> float | NDArray[np.float64]:
        """Sending flow ``min(v*rho, C)``."""

        rho = self._density_array(density)
        values = np.minimum(self.free_flow_speed * rho, self.capacity)
        return self._scalar_or_array(density, values)

    def supply(self, density: ArrayLike) -> float | NDArray[np.float64]:
        """Receiving flow ``min(C, w*(rho_j-rho))``."""

        rho = self._density_array(density)
        values = np.minimum(
            self.capacity,
            self.congestion_wave_speed * (self.jam_density - rho),
        )
        return self._scalar_or_array(density, values)


def cfl_number(fd: TriangularFundamentalDiagram, *, dt: float, dx: float) -> float:
    """Return the dimensionless CFL number for an explicit Godunov step."""

    dt = _positive_finite("dt", dt)
    dx = _positive_finite("dx", dx)
    return fd.maximum_wave_speed * dt / dx


def validate_cfl(
    fd: TriangularFundamentalDiagram,
    *,
    dt: float,
    dx: float,
    limit: float = 1.0,
) -> float:
    """Validate the monotone Godunov CFL condition and return its value."""

    limit = _positive_finite("limit", limit)
    number = cfl_number(fd, dt=dt, dx=dx)
    tolerance = 32.0 * np.finfo(np.float64).eps * max(1.0, limit)
    if number > limit + tolerance:
        raise ValueError(
            f"CFL condition violated: max(v, w) * dt / dx = {number:.12g} > {limit:.12g}"
        )
    return number
