"""Conservative NumPy Godunov CTM solver for a single multi-cell link."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol, Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .fundamental_diagram import TriangularFundamentalDiagram, validate_cfl
from .scenarios import InterfaceIncident

ScalarSignal = float | Callable[[float], float]


def _evaluate_nonnegative_signal(signal: ScalarSignal, time: float, *, name: str) -> float:
    value = signal(time) if callable(signal) else signal
    value = float(value)
    if not np.isfinite(value) or value < 0.0:
        raise ValueError(f"{name} must evaluate to a finite non-negative flow; got {value!r}")
    return value


class BoundaryCondition(Protocol):
    """Boundary protocol returning upstream inflow and downstream outflow."""

    def fluxes(
        self,
        *,
        time: float,
        fd: TriangularFundamentalDiagram,
        first_density: float,
        last_density: float,
    ) -> tuple[float, float]: ...


@dataclass(frozen=True, slots=True)
class ClosedBoundary:
    """No-flow link boundaries; useful for exact mass-conservation tests."""

    def fluxes(
        self,
        *,
        time: float,
        fd: TriangularFundamentalDiagram,
        first_density: float,
        last_density: float,
    ) -> tuple[float, float]:
        del time, fd, first_density, last_density
        return 0.0, 0.0


@dataclass(frozen=True, slots=True)
class OpenBoundary:
    """Demand/supply boundary reservoirs.

    ``upstream_demand`` is limited by the first cell's receiving supply;
    ``downstream_supply`` is limited by the last cell's sending demand.  Both
    arguments may be constants or deterministic functions of simulation time.
    """

    upstream_demand: ScalarSignal
    downstream_supply: ScalarSignal

    def __post_init__(self) -> None:
        if not callable(self.upstream_demand):
            _evaluate_nonnegative_signal(self.upstream_demand, 0.0, name="upstream_demand")
        if not callable(self.downstream_supply):
            _evaluate_nonnegative_signal(self.downstream_supply, 0.0, name="downstream_supply")

    @classmethod
    def from_reservoir_densities(
        cls,
        fd: TriangularFundamentalDiagram,
        *,
        upstream_density: float,
        downstream_density: float,
    ) -> OpenBoundary:
        """Create constant boundary demand/supply from two ghost reservoirs."""

        return cls(
            upstream_demand=float(fd.demand(upstream_density)),
            downstream_supply=float(fd.supply(downstream_density)),
        )

    def fluxes(
        self,
        *,
        time: float,
        fd: TriangularFundamentalDiagram,
        first_density: float,
        last_density: float,
    ) -> tuple[float, float]:
        upstream = _evaluate_nonnegative_signal(
            self.upstream_demand, time, name="upstream_demand"
        )
        downstream = _evaluate_nonnegative_signal(
            self.downstream_supply, time, name="downstream_supply"
        )
        inflow = min(upstream, float(fd.supply(first_density)))
        outflow = min(float(fd.demand(last_density)), downstream)
        return inflow, outflow


@dataclass(frozen=True, slots=True)
class StepResult:
    """One conservative update and its uncumulated boundary mass account."""

    density: NDArray[np.float64]
    fluxes: NDArray[np.float64]
    capacity_multipliers: NDArray[np.float64]
    mass_before: float
    inflow_mass: float
    outflow_mass: float
    source_mass: float
    mass_after: float
    balance_residual: float


@dataclass(frozen=True, slots=True)
class MassBalanceStep:
    """Per-step and cumulative vehicle balance."""

    step: int
    time_start: float
    time_end: float
    mass_before: float
    inflow_mass: float
    outflow_mass: float
    source_mass: float
    mass_after: float
    balance_residual: float
    cumulative_inflow_mass: float
    cumulative_outflow_mass: float
    cumulative_source_mass: float
    cumulative_balance_residual: float

    @property
    def expected_mass_after(self) -> float:
        return self.mass_before + self.inflow_mass - self.outflow_mass + self.source_mass


@dataclass(frozen=True, slots=True)
class MassLedger:
    """Immutable full-run mass ledger."""

    initial_mass: float
    steps: tuple[MassBalanceStep, ...]

    @property
    def final_mass(self) -> float:
        return self.steps[-1].mass_after if self.steps else self.initial_mass

    @property
    def cumulative_inflow_mass(self) -> float:
        return self.steps[-1].cumulative_inflow_mass if self.steps else 0.0

    @property
    def cumulative_outflow_mass(self) -> float:
        return self.steps[-1].cumulative_outflow_mass if self.steps else 0.0

    @property
    def cumulative_source_mass(self) -> float:
        return self.steps[-1].cumulative_source_mass if self.steps else 0.0

    @property
    def cumulative_balance_residual(self) -> float:
        if not self.steps:
            return 0.0
        return self.steps[-1].cumulative_balance_residual

    @property
    def relative_balance_error(self) -> float:
        scale = max(
            abs(self.initial_mass) + self.cumulative_inflow_mass + self.cumulative_source_mass,
            np.finfo(np.float64).eps,
        )
        return abs(self.cumulative_balance_residual) / scale


@dataclass(frozen=True, slots=True)
class SimulationResult:
    """Time history, interface fluxes, incident factors, and mass ledger."""

    times: NDArray[np.float64]
    densities: NDArray[np.float64]
    fluxes: NDArray[np.float64]
    capacity_multipliers: NDArray[np.float64]
    ledger: MassLedger

    @property
    def final_density(self) -> NDArray[np.float64]:
        return self.densities[-1]


@dataclass(frozen=True, slots=True)
class GodunovCTM:
    """First-order finite-volume solver on one uniform, multi-cell road link.

    Incidents restrict only named *internal interfaces*.  They never enter the
    conservation update as a source/sink and therefore cannot create or delete
    vehicles.
    """

    fd: TriangularFundamentalDiagram
    length: float
    n_cells: int
    dt: float
    boundary: BoundaryCondition = ClosedBoundary()
    incidents: tuple[InterfaceIncident, ...] = ()

    def __post_init__(self) -> None:
        length = float(self.length)
        dt = float(self.dt)
        if not np.isfinite(length) or length <= 0.0:
            raise ValueError("length must be finite and strictly positive")
        if isinstance(self.n_cells, bool) or not isinstance(self.n_cells, (int, np.integer)):
            raise TypeError("n_cells must be an integer")
        n_cells = int(self.n_cells)
        if n_cells < 2:
            raise ValueError("n_cells must be at least 2 so internal interfaces exist")
        if not np.isfinite(dt) or dt <= 0.0:
            raise ValueError("dt must be finite and strictly positive")
        incidents = tuple(self.incidents)
        for incident in incidents:
            if not isinstance(incident, InterfaceIncident):
                raise TypeError("incidents must contain InterfaceIncident objects")
            if incident.interface <= 0 or incident.interface >= n_cells:
                raise ValueError(
                    f"incident interface must be in [1, {n_cells - 1}]; "
                    f"got {incident.interface}"
                )
        if not hasattr(self.boundary, "fluxes"):
            raise TypeError("boundary must implement fluxes(...)")
        object.__setattr__(self, "length", length)
        object.__setattr__(self, "n_cells", n_cells)
        object.__setattr__(self, "dt", dt)
        object.__setattr__(self, "incidents", incidents)
        validate_cfl(self.fd, dt=dt, dx=length / n_cells)

    @property
    def dx(self) -> float:
        return self.length / self.n_cells

    @property
    def cfl(self) -> float:
        return validate_cfl(self.fd, dt=self.dt, dx=self.dx)

    @property
    def cell_edges(self) -> NDArray[np.float64]:
        return np.linspace(0.0, self.length, self.n_cells + 1, dtype=np.float64)

    @property
    def cell_centers(self) -> NDArray[np.float64]:
        return (np.arange(self.n_cells, dtype=np.float64) + 0.5) * self.dx

    def _state(self, density: ArrayLike) -> NDArray[np.float64]:
        state = np.asarray(density, dtype=np.float64)
        if state.shape == ():
            state = np.full(self.n_cells, float(state), dtype=np.float64)
        if state.shape != (self.n_cells,):
            raise ValueError(f"density must have shape ({self.n_cells},); got {state.shape}")
        return np.asarray(self.fd._density_array(state), dtype=np.float64)

    def interface_capacity_multipliers(self, time: float) -> NDArray[np.float64]:
        """Return one factor for every boundary/internal interface.

        Boundary entries are always one.  If independent restrictions overlap
        at one internal interface, the most restrictive multiplier applies.
        """

        time = float(time)
        if not np.isfinite(time):
            raise ValueError("time must be finite")
        multipliers = np.ones(self.n_cells + 1, dtype=np.float64)
        for incident in self.incidents:
            multipliers[incident.interface] = min(
                multipliers[incident.interface], incident.multiplier_at(time)
            )
        return multipliers

    def interface_fluxes(
        self, density: ArrayLike, *, time: float = 0.0
    ) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
        """Compute Godunov fluxes and interface capacity multipliers."""

        state = self._state(density)
        multipliers = self.interface_capacity_multipliers(time)
        fluxes = np.empty(self.n_cells + 1, dtype=np.float64)
        internal_demand = np.asarray(self.fd.demand(state[:-1]), dtype=np.float64)
        internal_supply = np.asarray(self.fd.supply(state[1:]), dtype=np.float64)
        fluxes[1:-1] = np.minimum.reduce(
            (
                internal_demand,
                internal_supply,
                self.fd.capacity * multipliers[1:-1],
            )
        )
        inflow, outflow = self.boundary.fluxes(
            time=float(time),
            fd=self.fd,
            first_density=float(state[0]),
            last_density=float(state[-1]),
        )
        inflow = float(inflow)
        outflow = float(outflow)
        if not np.isfinite(inflow) or not np.isfinite(outflow) or inflow < 0.0 or outflow < 0.0:
            raise ValueError("boundary fluxes must be finite and non-negative")
        tolerance = 64.0 * np.finfo(np.float64).eps * max(1.0, self.fd.capacity)
        if inflow > float(self.fd.supply(state[0])) + tolerance:
            raise ValueError("boundary inflow exceeds first-cell supply")
        if outflow > float(self.fd.demand(state[-1])) + tolerance:
            raise ValueError("boundary outflow exceeds last-cell demand")
        fluxes[0] = inflow
        fluxes[-1] = outflow
        return fluxes, multipliers

    def step(self, density: ArrayLike, *, time: float = 0.0) -> StepResult:
        """Advance one explicit conservative Godunov step."""

        state = self._state(density)
        fluxes, multipliers = self.interface_fluxes(state, time=time)
        updated = state + (self.dt / self.dx) * (fluxes[:-1] - fluxes[1:])

        tolerance = 256.0 * np.finfo(np.float64).eps * max(1.0, self.fd.jam_density)
        if np.any(updated < -tolerance) or np.any(updated > self.fd.jam_density + tolerance):
            raise RuntimeError("Godunov update left the invariant density domain despite valid CFL")
        updated = np.clip(updated, 0.0, self.fd.jam_density)

        mass_before = float(np.sum(state, dtype=np.float64) * self.dx)
        mass_after = float(np.sum(updated, dtype=np.float64) * self.dx)
        inflow_mass = float(self.dt * fluxes[0])
        outflow_mass = float(self.dt * fluxes[-1])
        source_mass = 0.0
        residual = mass_after - mass_before - inflow_mass + outflow_mass - source_mass
        return StepResult(
            density=updated,
            fluxes=fluxes,
            capacity_multipliers=multipliers,
            mass_before=mass_before,
            inflow_mass=inflow_mass,
            outflow_mass=outflow_mass,
            source_mass=source_mass,
            mass_after=mass_after,
            balance_residual=float(residual),
        )

    def run(
        self,
        initial_density: ArrayLike,
        *,
        steps: int,
        start_time: float = 0.0,
    ) -> SimulationResult:
        """Run an integer number of steps and return the full auditable history."""

        if isinstance(steps, bool) or not isinstance(steps, (int, np.integer)):
            raise TypeError("steps must be an integer")
        steps = int(steps)
        if steps < 0:
            raise ValueError("steps must be non-negative")
        start_time = float(start_time)
        if not np.isfinite(start_time):
            raise ValueError("start_time must be finite")

        state = self._state(initial_density)
        times = start_time + self.dt * np.arange(steps + 1, dtype=np.float64)
        densities = np.empty((steps + 1, self.n_cells), dtype=np.float64)
        flux_history = np.empty((steps, self.n_cells + 1), dtype=np.float64)
        multiplier_history = np.empty((steps, self.n_cells + 1), dtype=np.float64)
        densities[0] = state

        initial_mass = float(np.sum(state, dtype=np.float64) * self.dx)
        cumulative_inflow = 0.0
        cumulative_outflow = 0.0
        cumulative_source = 0.0
        records: list[MassBalanceStep] = []

        for index in range(steps):
            result = self.step(state, time=float(times[index]))
            state = result.density
            densities[index + 1] = state
            flux_history[index] = result.fluxes
            multiplier_history[index] = result.capacity_multipliers
            cumulative_inflow += result.inflow_mass
            cumulative_outflow += result.outflow_mass
            cumulative_source += result.source_mass
            cumulative_residual = (
                result.mass_after
                - initial_mass
                - cumulative_inflow
                + cumulative_outflow
                - cumulative_source
            )
            records.append(
                MassBalanceStep(
                    step=index,
                    time_start=float(times[index]),
                    time_end=float(times[index + 1]),
                    mass_before=result.mass_before,
                    inflow_mass=result.inflow_mass,
                    outflow_mass=result.outflow_mass,
                    source_mass=result.source_mass,
                    mass_after=result.mass_after,
                    balance_residual=result.balance_residual,
                    cumulative_inflow_mass=cumulative_inflow,
                    cumulative_outflow_mass=cumulative_outflow,
                    cumulative_source_mass=cumulative_source,
                    cumulative_balance_residual=float(cumulative_residual),
                )
            )

        return SimulationResult(
            times=times,
            densities=densities,
            fluxes=flux_history,
            capacity_multipliers=multiplier_history,
            ledger=MassLedger(initial_mass=initial_mass, steps=tuple(records)),
        )

    def run_for(
        self,
        initial_density: ArrayLike,
        *,
        duration: float,
        start_time: float = 0.0,
    ) -> SimulationResult:
        """Run for a duration that is an integer multiple of ``dt``."""

        duration = float(duration)
        if not np.isfinite(duration) or duration < 0.0:
            raise ValueError("duration must be finite and non-negative")
        raw_steps = duration / self.dt
        steps = int(round(raw_steps))
        tolerance = 64.0 * np.finfo(np.float64).eps * max(1.0, abs(raw_steps))
        if abs(raw_steps - steps) > tolerance:
            raise ValueError("duration must be an integer multiple of dt")
        return self.run(initial_density, steps=steps, start_time=start_time)
