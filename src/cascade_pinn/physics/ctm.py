"""Conservative NumPy Godunov CTM solver for a single multi-cell link."""

from __future__ import annotations

import math

from dataclasses import dataclass
from typing import Callable, Iterable, Protocol, Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .fundamental_diagram import TriangularFundamentalDiagram, validate_cfl
from .scenarios import InterfaceIncident

ScalarSignal = float | Callable[[float], float]

_DURATION_ULPS = 2.0
_MAX_DURATION_STEP_ERROR = 0.125
_ACCOUNT_ROUNDOFF_ULPS = 64.0


def _reject_boolean_values(value: object, *, name: str) -> None:
    """Reject scalar and nested booleans before float coercion can hide them."""

    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be a real scalar, not boolean")
    try:
        objects = np.asarray(value, dtype=object)
    except (TypeError, ValueError):
        return
    if any(isinstance(item, (bool, np.bool_)) for item in objects.flat):
        raise TypeError(f"{name} must not contain boolean values")


def _finite_scalar(
    value: object,
    *,
    name: str,
    nonnegative: bool = False,
) -> float:
    _reject_boolean_values(value, name=name)
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise TypeError(f"{name} must be a real scalar") from exc
    if not np.isfinite(result):
        raise ValueError(f"{name} must be finite")
    if nonnegative and result < 0.0:
        raise ValueError(f"{name} must be non-negative")
    return result


def _readonly_array(
    values: ArrayLike,
    *,
    name: str,
    nonnegative: bool = False,
) -> NDArray[np.float64]:
    _reject_boolean_values(values, name=name)
    try:
        result = np.array(values, dtype=np.float64, copy=True)
    except (TypeError, ValueError, OverflowError) as exc:
        raise TypeError(f"{name} must be a rectangular real-valued array") from exc
    if not np.all(np.isfinite(result)):
        raise ValueError(f"{name} must contain only finite values")
    if nonnegative and np.any(result < 0.0):
        raise ValueError(f"{name} must contain only non-negative values")

    contiguous = np.ascontiguousarray(result, dtype=np.float64)
    payload = contiguous.tobytes(order="C")
    return np.frombuffer(payload, dtype=np.float64, count=contiguous.size).reshape(
        contiguous.shape
    )


def _finite_sum(values: Iterable[float], *, name: str) -> float:
    try:
        result = math.fsum(float(value) for value in values)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{name} must remain finite") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must remain finite")
    return result


def _finite_product(left: float, right: float, *, name: str) -> float:
    try:
        result = float(left) * float(right)
    except OverflowError as exc:
        raise ValueError(f"{name} must remain finite") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must remain finite")
    return result


def _require_identity(
    actual: float,
    expected: float,
    *,
    name: str,
) -> None:
    """Require an exactly reproducible scalar identity."""

    if actual != expected:
        raise ValueError(f"{name} is inconsistent with its deterministic identity")


def _require_array_identity(
    actual: NDArray[np.float64],
    expected: NDArray[np.float64],
    *,
    name: str,
) -> None:
    """Require an exactly reproducible array identity."""

    if actual.shape != expected.shape:
        raise ValueError(f"{name} identity shape mismatch")
    if not np.all(np.isfinite(expected)):
        raise ValueError(f"{name} deterministic identity must remain finite")
    if not np.array_equal(actual, expected):
        raise ValueError(f"{name} is inconsistent with its deterministic identity")


def _balance_residual(
    *,
    mass_before: float,
    inflow_mass: float,
    outflow_mass: float,
    source_mass: float,
    mass_after: float,
    name: str,
) -> float:
    return _finite_sum(
        (mass_after, -mass_before, -inflow_mass, outflow_mass, -source_mass),
        name=name,
    )


def _require_account_roundoff_consistent(
    actual: float,
    expected: float,
    *,
    scale_values: Sequence[float],
    name: str,
) -> None:
    """Allow only the algebraic-reassociation error of a full mass account."""

    scale = max((abs(float(value)) for value in scale_values), default=0.0)
    if scale == 0.0:
        account_ulp = float(np.nextafter(0.0, np.inf))
    else:
        account_ulp = scale - float(np.nextafter(scale, 0.0))
    tolerance = _ACCOUNT_ROUNDOFF_ULPS * account_ulp
    if not np.isfinite(tolerance):
        raise ValueError(f"{name} roundoff tolerance must remain finite")
    if abs(actual - expected) > tolerance:
        raise ValueError(f"{name} is inconsistent with the mass account")


def _nonnegative_duration_steps(
    value: object,
    *,
    dt: float,
    name: str = "duration",
) -> int:
    """Return a non-negative grid count using a bounded ULP allowance."""

    duration = _finite_scalar(value, name=name, nonnegative=True)
    dt = _finite_scalar(dt, name="dt")
    if dt <= 0.0:
        raise ValueError("dt must be strictly positive")
    with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
        raw_steps = float(np.divide(duration, dt))
    if not np.isfinite(raw_steps):
        raise ValueError(f"{name}/dt ratio must be finite")
    steps = int(round(raw_steps))
    tolerance = min(
        _DURATION_ULPS * abs(float(np.spacing(raw_steps))),
        _MAX_DURATION_STEP_ERROR,
    )
    if (
        steps < 0
        or (steps == 0 and duration != 0.0)
        or abs(raw_steps - steps) > tolerance
    ):
        raise ValueError(f"{name} must be an integer multiple of dt")
    try:
        canonical_duration = steps * dt
    except OverflowError as exc:
        raise ValueError(f"{name} grid duration must be finite") from exc
    if not np.isfinite(canonical_duration):
        raise ValueError(f"{name} grid duration must be finite")
    return steps


def _evaluate_nonnegative_signal(signal: ScalarSignal, time: float, *, name: str) -> float:
    value = signal(time) if callable(signal) else signal
    return _finite_scalar(value, name=name, nonnegative=True)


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
    dt: float
    dx: float
    mass_before: float
    inflow_mass: float
    outflow_mass: float
    source_mass: float
    mass_after: float
    balance_residual: float

    def __post_init__(self) -> None:
        density = _readonly_array(self.density, name="density", nonnegative=True)
        fluxes = _readonly_array(self.fluxes, name="fluxes", nonnegative=True)
        multipliers = _readonly_array(
            self.capacity_multipliers,
            name="capacity_multipliers",
            nonnegative=True,
        )
        dt = _finite_scalar(self.dt, name="dt")
        dx = _finite_scalar(self.dx, name="dx")
        if dt <= 0.0:
            raise ValueError("dt must be strictly positive")
        if dx <= 0.0:
            raise ValueError("dx must be strictly positive")
        if density.ndim != 1 or density.size == 0:
            raise ValueError("density must be a non-empty one-dimensional array")
        expected_interface_shape = (density.size + 1,)
        if fluxes.shape != expected_interface_shape:
            raise ValueError(
                "fluxes shape must be one larger than the one-dimensional density shape"
            )
        if multipliers.shape != expected_interface_shape:
            raise ValueError("capacity_multipliers shape must match fluxes")
        if np.any(multipliers > 1.0):
            raise ValueError("capacity_multipliers must lie in [0, 1]")
        if multipliers[0] != 1.0 or multipliers[-1] != 1.0:
            raise ValueError("boundary capacity_multipliers must equal one")

        scalar_names = (
            "mass_before",
            "inflow_mass",
            "outflow_mass",
            "source_mass",
            "mass_after",
        )
        scalars = {
            name: _finite_scalar(getattr(self, name), name=name, nonnegative=True)
            for name in scalar_names
        }
        if scalars["source_mass"] != 0.0:
            raise ValueError("source_mass must equal zero for conservative CTM steps")

        expected_mass_after = _finite_product(
            _finite_sum(density, name="result density mass sum"),
            dx,
            name="result density mass",
        )
        expected_inflow_mass = _finite_product(
            dt,
            float(fluxes[0]),
            name="result boundary inflow mass",
        )
        expected_outflow_mass = _finite_product(
            dt,
            float(fluxes[-1]),
            name="result boundary outflow mass",
        )
        for field_name, expected in (
            ("mass_after", expected_mass_after),
            ("inflow_mass", expected_inflow_mass),
            ("outflow_mass", expected_outflow_mass),
        ):
            _require_identity(
                scalars[field_name],
                expected,
                name=field_name,
            )

        residual = _finite_scalar(self.balance_residual, name="balance_residual")
        expected_residual = _balance_residual(
            **scalars,
            name="step mass-balance expression",
        )
        _require_identity(
            residual,
            expected_residual,
            name="balance_residual",
        )

        object.__setattr__(self, "density", density)
        object.__setattr__(self, "fluxes", fluxes)
        object.__setattr__(self, "capacity_multipliers", multipliers)
        object.__setattr__(self, "dt", dt)
        object.__setattr__(self, "dx", dx)
        for name, value in scalars.items():
            object.__setattr__(self, name, value)
        object.__setattr__(self, "balance_residual", residual)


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

    def __post_init__(self) -> None:
        if isinstance(self.step, (bool, np.bool_)) or not isinstance(
            self.step, (int, np.integer)
        ):
            raise TypeError("step must be an integer")
        step = int(self.step)
        if step < 0:
            raise ValueError("step must be non-negative")
        time_start = _finite_scalar(self.time_start, name="time_start")
        time_end = _finite_scalar(self.time_end, name="time_end")
        if time_end <= time_start:
            raise ValueError("mass-ledger step time must be strictly increasing")

        nonnegative_names = (
            "mass_before",
            "inflow_mass",
            "outflow_mass",
            "source_mass",
            "mass_after",
            "cumulative_inflow_mass",
            "cumulative_outflow_mass",
            "cumulative_source_mass",
        )
        scalars = {
            name: _finite_scalar(getattr(self, name), name=name, nonnegative=True)
            for name in nonnegative_names
        }
        residual = _finite_scalar(self.balance_residual, name="balance_residual")
        cumulative_residual = _finite_scalar(
            self.cumulative_balance_residual,
            name="cumulative_balance_residual",
        )
        expected_residual = _balance_residual(
            mass_before=scalars["mass_before"],
            inflow_mass=scalars["inflow_mass"],
            outflow_mass=scalars["outflow_mass"],
            source_mass=scalars["source_mass"],
            mass_after=scalars["mass_after"],
            name="per-step mass-balance expression",
        )
        _require_identity(
            residual,
            expected_residual,
            name="balance_residual",
        )

        object.__setattr__(self, "step", step)
        object.__setattr__(self, "time_start", time_start)
        object.__setattr__(self, "time_end", time_end)
        for name, value in scalars.items():
            object.__setattr__(self, name, value)
        object.__setattr__(self, "balance_residual", residual)
        object.__setattr__(self, "cumulative_balance_residual", cumulative_residual)

    @property
    def expected_mass_after(self) -> float:
        return _finite_sum(
            (self.mass_before, self.inflow_mass, -self.outflow_mass, self.source_mass),
            name="expected mass after",
        )


@dataclass(frozen=True, slots=True)
class MassLedger:
    """Immutable full-run mass ledger."""

    initial_mass: float
    steps: tuple[MassBalanceStep, ...]

    def __post_init__(self) -> None:
        initial_mass = _finite_scalar(
            self.initial_mass,
            name="ledger.initial_mass",
            nonnegative=True,
        )
        try:
            steps = tuple(self.steps)
        except TypeError as exc:
            raise TypeError(
                "ledger.steps must be an iterable of MassBalanceStep records"
            ) from exc

        previous_mass = initial_mass
        previous_time_end: float | None = None
        cumulative_inflow = 0.0
        cumulative_outflow = 0.0
        cumulative_source = 0.0
        previous_cumulative_residual = 0.0
        for index, record in enumerate(steps):
            if not isinstance(record, MassBalanceStep):
                raise TypeError(f"ledger.steps[{index}] must be a MassBalanceStep")
            if record.step != index:
                raise ValueError("ledger step indices must be contiguous and zero-based")
            if previous_time_end is not None and record.time_start != previous_time_end:
                raise ValueError("ledger step times must be contiguous")
            _require_identity(
                record.mass_before,
                previous_mass,
                name=f"ledger.steps[{index}].mass_before",
            )
            cumulative_inflow = _finite_sum(
                (cumulative_inflow, record.inflow_mass),
                name="ledger cumulative inflow mass",
            )
            cumulative_outflow = _finite_sum(
                (cumulative_outflow, record.outflow_mass),
                name="ledger cumulative outflow mass",
            )
            cumulative_source = _finite_sum(
                (cumulative_source, record.source_mass),
                name="ledger cumulative source mass",
            )
            for field_name, expected in (
                ("cumulative_inflow_mass", cumulative_inflow),
                ("cumulative_outflow_mass", cumulative_outflow),
                ("cumulative_source_mass", cumulative_source),
            ):
                actual = getattr(record, field_name)
                _require_identity(
                    actual,
                    expected,
                    name=f"ledger.steps[{index}].{field_name}",
                )
            expected_cumulative_residual = _balance_residual(
                mass_before=initial_mass,
                inflow_mass=cumulative_inflow,
                outflow_mass=cumulative_outflow,
                source_mass=cumulative_source,
                mass_after=record.mass_after,
                name="cumulative mass-balance expression",
            )
            _require_identity(
                record.cumulative_balance_residual,
                expected_cumulative_residual,
                name=f"ledger.steps[{index}].cumulative_balance_residual",
            )
            expected_residual_recursion = _finite_sum(
                (previous_cumulative_residual, record.balance_residual),
                name="cumulative residual recursion",
            )
            _require_account_roundoff_consistent(
                record.cumulative_balance_residual,
                expected_residual_recursion,
                scale_values=(
                    initial_mass,
                    record.mass_before,
                    record.mass_after,
                    cumulative_inflow,
                    cumulative_outflow,
                    cumulative_source,
                    record.cumulative_balance_residual,
                    expected_residual_recursion,
                ),
                name=(
                    f"ledger.steps[{index}].cumulative_balance_residual recursion"
                ),
            )
            previous_mass = record.mass_after
            previous_time_end = record.time_end
            previous_cumulative_residual = record.cumulative_balance_residual

        _finite_sum(
            (abs(initial_mass), cumulative_inflow, cumulative_source),
            name="ledger relative-balance scale",
        )
        object.__setattr__(self, "initial_mass", initial_mass)
        object.__setattr__(self, "steps", steps)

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
            _finite_sum(
                (
                    abs(self.initial_mass),
                    self.cumulative_inflow_mass,
                    self.cumulative_source_mass,
                ),
                name="ledger relative-balance scale",
            ),
            np.finfo(np.float64).eps,
        )
        return abs(self.cumulative_balance_residual) / scale


@dataclass(frozen=True, slots=True)
class SimulationResult:
    """Physics-bound time history, interface evidence, and mass ledger."""

    times: NDArray[np.float64]
    densities: NDArray[np.float64]
    fluxes: NDArray[np.float64]
    capacity_multipliers: NDArray[np.float64]
    fd: TriangularFundamentalDiagram
    dt: float
    dx: float
    ledger: MassLedger

    def __post_init__(self) -> None:
        if not isinstance(self.fd, TriangularFundamentalDiagram):
            raise TypeError("fd must be a TriangularFundamentalDiagram")
        if not isinstance(self.ledger, MassLedger):
            raise TypeError("ledger must be a MassLedger")
        dt = _finite_scalar(self.dt, name="dt")
        dx = _finite_scalar(self.dx, name="dx")
        if dt <= 0.0:
            raise ValueError("dt must be strictly positive")
        if dx <= 0.0:
            raise ValueError("dx must be strictly positive")
        validate_cfl(self.fd, dt=dt, dx=dx)

        times = _readonly_array(self.times, name="times")
        densities = _readonly_array(
            self.densities,
            name="densities",
            nonnegative=True,
        )
        fluxes = _readonly_array(self.fluxes, name="fluxes", nonnegative=True)
        multipliers = _readonly_array(
            self.capacity_multipliers,
            name="capacity_multipliers",
            nonnegative=True,
        )
        if times.ndim != 1 or times.size == 0:
            raise ValueError("times must be a non-empty one-dimensional array")
        if times.size > 1 and np.any(times[1:] <= times[:-1]):
            raise ValueError("times must be strictly increasing")
        if (
            densities.ndim != 2
            or densities.shape[0] != times.size
            or densities.shape[1] == 0
        ):
            raise ValueError(
                "densities shape must be (len(times), n_cells) with n_cells > 0"
            )
        if np.any(densities > self.fd.jam_density):
            raise ValueError(
                f"densities must lie in [0, {self.fd.jam_density}]"
            )
        expected_flux_shape = (times.size - 1, densities.shape[1] + 1)
        if fluxes.shape != expected_flux_shape:
            raise ValueError("fluxes shape must be (len(times) - 1, n_cells + 1)")
        if multipliers.shape != expected_flux_shape:
            raise ValueError("capacity_multipliers shape must match fluxes")
        if np.any(multipliers > 1.0):
            raise ValueError("capacity_multipliers must lie in [0, 1]")
        if multipliers.shape[0] and (
            np.any(multipliers[:, 0] != 1.0)
            or np.any(multipliers[:, -1] != 1.0)
        ):
            raise ValueError("boundary capacity_multipliers must equal one")
        if len(self.ledger.steps) != times.size - 1:
            raise ValueError("ledger length must match the simulated step count")

        with np.errstate(over="ignore", invalid="ignore"):
            expected_times = times[0] + dt * np.arange(
                times.size,
                dtype=np.float64,
            )
        _require_array_identity(
            times,
            expected_times,
            name="times",
        )

        internal_demand = np.asarray(
            self.fd.demand(densities[:-1, :-1]),
            dtype=np.float64,
        )
        internal_supply = np.asarray(
            self.fd.supply(densities[:-1, 1:]),
            dtype=np.float64,
        )
        expected_internal_fluxes = np.minimum.reduce(
            (
                internal_demand,
                internal_supply,
                self.fd.capacity * multipliers[:, 1:-1],
            )
        )
        _require_array_identity(
            fluxes[:, 1:-1],
            expected_internal_fluxes,
            name="internal fluxes",
        )

        first_supplies = np.asarray(
            self.fd.supply(densities[:-1, 0]),
            dtype=np.float64,
        )
        last_demands = np.asarray(
            self.fd.demand(densities[:-1, -1]),
            dtype=np.float64,
        )
        if np.any(fluxes[:, 0] > first_supplies):
            raise ValueError("boundary inflow exceeds first-cell supply")
        if np.any(fluxes[:, -1] > last_demands):
            raise ValueError("boundary outflow exceeds last-cell demand")

        with np.errstate(over="ignore", invalid="ignore"):
            expected_next_densities = densities[:-1] + (dt / dx) * (
                fluxes[:, :-1] - fluxes[:, 1:]
            )
        if not np.all(np.isfinite(expected_next_densities)):
            raise ValueError("density update identity must remain finite")
        if np.any(expected_next_densities < 0.0) or np.any(
            expected_next_densities > self.fd.jam_density
        ):
            raise ValueError("density update identity leaves the strict FD domain")
        _require_array_identity(
            densities[1:],
            expected_next_densities,
            name="next densities",
        )

        density_masses: list[float] = []
        for index, density in enumerate(densities):
            density_masses.append(
                _finite_product(
                    _finite_sum(
                        density,
                        name=f"densities[{index}] mass sum",
                    ),
                    dx,
                    name=f"densities[{index}] mass",
                )
            )
        _require_identity(
            self.ledger.initial_mass,
            density_masses[0],
            name="ledger.initial_mass",
        )

        for index, record in enumerate(self.ledger.steps):
            if (
                record.time_start != float(times[index])
                or record.time_end != float(times[index + 1])
            ):
                raise ValueError(
                    "ledger step times must exactly match the simulation time grid"
                )
            if record.source_mass != 0.0:
                raise ValueError("ledger source_mass must equal zero")
            _require_identity(
                record.mass_before,
                density_masses[index],
                name=f"ledger.steps[{index}].mass_before",
            )
            _require_identity(
                record.mass_after,
                density_masses[index + 1],
                name=f"ledger.steps[{index}].mass_after",
            )
            _require_identity(
                record.inflow_mass,
                _finite_product(
                    dt,
                    float(fluxes[index, 0]),
                    name=f"ledger.steps[{index}] boundary inflow mass",
                ),
                name=f"ledger.steps[{index}].inflow_mass",
            )
            _require_identity(
                record.outflow_mass,
                _finite_product(
                    dt,
                    float(fluxes[index, -1]),
                    name=f"ledger.steps[{index}] boundary outflow mass",
                ),
                name=f"ledger.steps[{index}].outflow_mass",
            )

        object.__setattr__(self, "times", times)
        object.__setattr__(self, "densities", densities)
        object.__setattr__(self, "fluxes", fluxes)
        object.__setattr__(self, "capacity_multipliers", multipliers)
        object.__setattr__(self, "dt", dt)
        object.__setattr__(self, "dx", dx)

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
        length = _finite_scalar(self.length, name="length")
        dt = _finite_scalar(self.dt, name="dt")
        if length <= 0.0:
            raise ValueError("length must be finite and strictly positive")
        if isinstance(self.n_cells, (bool, np.bool_)) or not isinstance(
            self.n_cells, (int, np.integer)
        ):
            raise TypeError("n_cells must be an integer")
        n_cells = int(self.n_cells)
        if n_cells < 2:
            raise ValueError("n_cells must be at least 2 so internal interfaces exist")
        if dt <= 0.0:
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
        if not callable(getattr(self.boundary, "fluxes", None)):
            raise TypeError("boundary must implement callable fluxes(...)")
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
        return _readonly_array(
            np.linspace(0.0, self.length, self.n_cells + 1, dtype=np.float64),
            name="cell_edges",
        )

    @property
    def cell_centers(self) -> NDArray[np.float64]:
        return _readonly_array(
            (np.arange(self.n_cells, dtype=np.float64) + 0.5) * self.dx,
            name="cell_centers",
        )

    def _state(self, density: ArrayLike) -> NDArray[np.float64]:
        state = self.fd._density_array(density)
        if state.shape == ():
            state = np.full(self.n_cells, float(state), dtype=np.float64)
        if state.shape != (self.n_cells,):
            raise ValueError(f"density must have shape ({self.n_cells},); got {state.shape}")
        return np.array(state, dtype=np.float64, copy=True)

    def interface_capacity_multipliers(self, time: float) -> NDArray[np.float64]:
        """Return one factor for every boundary/internal interface.

        Boundary entries are always one.  If independent restrictions overlap
        at one internal interface, the most restrictive multiplier applies.
        """

        time = _finite_scalar(time, name="time")
        multipliers = np.ones(self.n_cells + 1, dtype=np.float64)
        for incident in self.incidents:
            multipliers[incident.interface] = min(
                multipliers[incident.interface], incident.multiplier_at(time)
            )
        return _readonly_array(
            multipliers,
            name="capacity_multipliers",
            nonnegative=True,
        )

    def interface_fluxes(
        self, density: ArrayLike, *, time: float = 0.0
    ) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
        """Compute Godunov fluxes and interface capacity multipliers."""

        time = _finite_scalar(time, name="time")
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
            time=time,
            fd=self.fd,
            first_density=float(state[0]),
            last_density=float(state[-1]),
        )
        inflow = _finite_scalar(inflow, name="boundary inflow", nonnegative=True)
        outflow = _finite_scalar(outflow, name="boundary outflow", nonnegative=True)
        first_supply = float(self.fd.supply(state[0]))
        last_demand = float(self.fd.demand(state[-1]))
        if inflow > first_supply:
            raise ValueError("boundary inflow exceeds first-cell supply")
        if outflow > last_demand:
            raise ValueError("boundary outflow exceeds last-cell demand")
        fluxes[0] = inflow
        fluxes[-1] = outflow
        return (
            _readonly_array(fluxes, name="fluxes", nonnegative=True),
            multipliers,
        )

    def step(self, density: ArrayLike, *, time: float = 0.0) -> StepResult:
        """Advance one explicit conservative Godunov step."""

        state = self._state(density)
        fluxes, multipliers = self.interface_fluxes(state, time=time)
        with np.errstate(over="ignore", invalid="ignore"):
            updated = state + (self.dt / self.dx) * (fluxes[:-1] - fluxes[1:])
        if not np.all(np.isfinite(updated)):
            raise RuntimeError("Godunov update produced non-finite density")
        if np.any(updated < 0.0) or np.any(updated > self.fd.jam_density):
            raise RuntimeError("Godunov update left the invariant density domain despite valid CFL")

        mass_before = _finite_product(
            _finite_sum(state, name="mass before density sum"),
            self.dx,
            name="mass before",
        )
        mass_after = _finite_product(
            _finite_sum(updated, name="mass after density sum"),
            self.dx,
            name="mass after",
        )
        inflow_mass = _finite_product(
            self.dt,
            float(fluxes[0]),
            name="inflow mass",
        )
        outflow_mass = _finite_product(
            self.dt,
            float(fluxes[-1]),
            name="outflow mass",
        )
        source_mass = 0.0
        residual = _balance_residual(
            mass_before=mass_before,
            inflow_mass=inflow_mass,
            outflow_mass=outflow_mass,
            source_mass=source_mass,
            mass_after=mass_after,
            name="step mass-balance residual",
        )
        return StepResult(
            density=updated,
            fluxes=fluxes,
            capacity_multipliers=multipliers,
            dt=self.dt,
            dx=self.dx,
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

        if isinstance(steps, (bool, np.bool_)) or not isinstance(
            steps, (int, np.integer)
        ):
            raise TypeError("steps must be an integer")
        steps = int(steps)
        if steps < 0:
            raise ValueError("steps must be non-negative")
        start_time = _finite_scalar(start_time, name="start_time")

        state = self._state(initial_density)
        with np.errstate(over="ignore", invalid="ignore"):
            times = start_time + self.dt * np.arange(
                steps + 1,
                dtype=np.float64,
            )
        if not np.all(np.isfinite(times)):
            raise ValueError("simulation time grid must contain only finite values")
        if times.size > 1 and np.any(times[1:] <= times[:-1]):
            raise ValueError("simulation time grid must be strictly increasing")
        densities = np.empty((steps + 1, self.n_cells), dtype=np.float64)
        flux_history = np.empty((steps, self.n_cells + 1), dtype=np.float64)
        multiplier_history = np.empty((steps, self.n_cells + 1), dtype=np.float64)
        densities[0] = state

        initial_mass = _finite_product(
            _finite_sum(state, name="initial density sum"),
            self.dx,
            name="initial mass",
        )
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
            cumulative_inflow = _finite_sum(
                (cumulative_inflow, result.inflow_mass),
                name="cumulative inflow mass",
            )
            cumulative_outflow = _finite_sum(
                (cumulative_outflow, result.outflow_mass),
                name="cumulative outflow mass",
            )
            cumulative_source = _finite_sum(
                (cumulative_source, result.source_mass),
                name="cumulative source mass",
            )
            cumulative_residual = _balance_residual(
                mass_before=initial_mass,
                inflow_mass=cumulative_inflow,
                outflow_mass=cumulative_outflow,
                source_mass=cumulative_source,
                mass_after=result.mass_after,
                name="cumulative mass-balance residual",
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
            fd=self.fd,
            dt=self.dt,
            dx=self.dx,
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

        steps = _nonnegative_duration_steps(duration, dt=self.dt)
        return self.run(initial_density, steps=steps, start_time=start_time)
