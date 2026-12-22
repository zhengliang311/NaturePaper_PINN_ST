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


def _reject_boolean_values(value: object, *, name: str) -> None:
    """Reject scalar and nested booleans before float coercion can hide them."""

    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be real-valued, not boolean")
    try:
        objects = np.asarray(value, dtype=object)
    except (TypeError, ValueError):
        return
    if any(isinstance(item, (bool, np.bool_)) for item in objects.flat):
        raise TypeError(f"{name} must not contain boolean values")


def _positive_finite(name: str, value: float) -> float:
    _reject_boolean_values(value, name=name)
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise TypeError(f"{name} must be a real scalar") from exc
    if not np.isfinite(result) or result <= 0.0:
        raise ValueError(f"{name} must be finite and strictly positive; got {result!r}")
    return result


def _immutable_float_array(values: NDArray[np.float64]) -> NDArray[np.float64]:
    """Return a C-order float64 array whose ultimate backing object is ``bytes``."""

    contiguous = np.ascontiguousarray(values, dtype=np.float64)
    payload = contiguous.tobytes(order="C")
    return np.frombuffer(payload, dtype=np.float64, count=contiguous.size).reshape(
        contiguous.shape
    )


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
        _positive_finite("critical_density", self.critical_density)
        _positive_finite("capacity", self.capacity)

    @property
    def critical_density(self) -> float:
        """Density at which the two linear branches meet."""

        v = self.free_flow_speed
        w = self.congestion_wave_speed
        if v <= w:
            return self.jam_density / (1.0 + v / w)

        speed_ratio = w / v
        if speed_ratio > 0.0:
            return self.jam_density * (speed_ratio / (1.0 + speed_ratio))

        # ``w / v`` can underflow even when ``rho_j * w / v`` is representable.
        return (self.jam_density / v) * w

    @property
    def capacity(self) -> float:
        """Maximum equilibrium flow, evaluated without summing extreme speeds."""

        v = self.free_flow_speed
        w = self.congestion_wave_speed
        if v <= w:
            return v * self.critical_density

        speed_ratio = w / v
        return w * (self.jam_density / (1.0 + speed_ratio))

    @property
    def maximum_wave_speed(self) -> float:
        """Largest characteristic-speed magnitude."""

        return max(self.free_flow_speed, self.congestion_wave_speed)

    def _density_array(self, density: ArrayLike) -> NDArray[np.float64]:
        _reject_boolean_values(density, name="density")
        try:
            values = np.array(density, dtype=np.float64, copy=True)
        except (TypeError, ValueError, OverflowError) as exc:
            raise TypeError("density must be a rectangular real-valued array") from exc
        if not np.all(np.isfinite(values)):
            raise ValueError("density must contain only finite values")
        if np.any(values < 0.0) or np.any(values > self.jam_density):
            raise ValueError(f"density must lie in [0, {self.jam_density}]")
        return values

    @staticmethod
    def _scalar_or_array(
        values: NDArray[np.float64],
    ) -> float | NDArray[np.float64]:
        if values.ndim == 0:
            return float(values)
        return _immutable_float_array(values)

    def _demand_values(self, rho: NDArray[np.float64]) -> NDArray[np.float64]:
        capacity = self.capacity
        values = np.full(rho.shape, capacity, dtype=np.float64)
        free_branch_limit = capacity / self.free_flow_speed
        free_branch = rho <= free_branch_limit
        np.multiply(
            self.free_flow_speed,
            rho,
            out=values,
            where=free_branch,
        )
        np.minimum(values, capacity, out=values)
        if not np.all(np.isfinite(values)):
            raise RuntimeError("demand evaluation produced a non-finite flow")
        return values

    def _supply_values(self, rho: NDArray[np.float64]) -> NDArray[np.float64]:
        capacity = self.capacity
        values = np.full(rho.shape, capacity, dtype=np.float64)
        density_gap = self.jam_density - rho
        congested_branch_limit = capacity / self.congestion_wave_speed
        congested_branch = density_gap <= congested_branch_limit
        np.multiply(
            self.congestion_wave_speed,
            density_gap,
            out=values,
            where=congested_branch,
        )
        np.minimum(values, capacity, out=values)
        if not np.all(np.isfinite(values)):
            raise RuntimeError("supply evaluation produced a non-finite flow")
        return values

    def flux(self, density: ArrayLike) -> float | NDArray[np.float64]:
        """Evaluate ``min(v*rho, w*(rho_j-rho))`` without inactive-branch overflow."""

        rho = self._density_array(density)
        values = np.minimum(self._demand_values(rho), self._supply_values(rho))
        return self._scalar_or_array(values)

    def demand(self, density: ArrayLike) -> float | NDArray[np.float64]:
        """Sending flow ``min(v*rho, C)``."""

        rho = self._density_array(density)
        return self._scalar_or_array(self._demand_values(rho))

    def supply(self, density: ArrayLike) -> float | NDArray[np.float64]:
        """Receiving flow ``min(C, w*(rho_j-rho))``."""

        rho = self._density_array(density)
        return self._scalar_or_array(self._supply_values(rho))


def cfl_number(fd: TriangularFundamentalDiagram, *, dt: float, dx: float) -> float:
    """Return the dimensionless CFL number for an explicit Godunov step."""

    dt = _positive_finite("dt", dt)
    dx = _positive_finite("dx", dx)
    time_space_ratio = dt / dx
    if not np.isfinite(time_space_ratio) or time_space_ratio <= 0.0:
        raise ValueError(
            "dt / dx must be representable as a finite, strictly positive float"
        )
    number = fd.maximum_wave_speed * time_space_ratio
    if not np.isfinite(number) or number <= 0.0:
        raise ValueError("CFL number must be finite and strictly positive")
    return number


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
