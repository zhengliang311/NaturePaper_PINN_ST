"""Conflict-safe, step-synchronous traffic-signal state machine.

This module is a narrow T1 software reference.  It validates an undirected
movement-conflict graph and executes GREEN-YELLOW-ALL_RED transitions on CTM
step boundaries.  Topology-bound configurations use immutable
``SignalMovement(incoming_link_id, outgoing_link_id)`` values; legacy opaque
strings remain supported only for reproducibility of the v2.1 component
oracle.  The two identifier modes cannot be mixed.  This component does not
bind those link ids to a network object, optimize phases, actuate on detector
data, model permissive turns, or authorize deployment to a real controller.

State and result construction uses a process-local guard that binds the exact
'SignalConfiguration' object identity.  The guard prevents accidental public
constructor misuse; it is not a serialization format or a security boundary
against hostile Python reflection.  Value-equal reconstructed configurations
therefore cannot continue an existing guarded state by design.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping

import numpy as np
from numpy.typing import ArrayLike, NDArray


_MODES = frozenset({"GREEN", "YELLOW", "ALL_RED"})
_DURATION_ULPS = 2.0
_MAX_DURATION_STEP_ERROR = 0.125


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact built-in string")
    if not value.strip() or value != value.strip():
        raise ValueError(f"{name} must be a non-empty, whitespace-trimmed string")
    return value


def _real_scalar(value: object, *, name: str) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be a real scalar, not boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a real scalar") from exc
    if not np.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _duration_steps(value: object, *, dt: float, name: str) -> int:
    duration = _real_scalar(value, name=name)
    if duration <= 0.0:
        raise ValueError(f"{name} must be strictly positive")
    raw_steps = duration / dt
    if not np.isfinite(raw_steps):
        raise ValueError(f"{name}/dt ratio must be finite")
    steps = int(round(raw_steps))
    # Division can put an exact grid duration a few representable floats away
    # from its integer quotient. Express that allowance in ULPs and cap it
    # well below the half-step rounding boundary: an unbounded relative
    # tolerance eventually accepts genuinely fractional durations.
    tolerance = min(
        _DURATION_ULPS * abs(float(np.spacing(raw_steps))),
        _MAX_DURATION_STEP_ERROR,
    )
    if steps < 1 or abs(raw_steps - steps) > tolerance:
        raise ValueError(f"{name} must be a positive integer multiple of dt")
    try:
        canonical_duration = steps * dt
    except OverflowError as exc:
        raise ValueError(f"{name} grid duration must be finite") from exc
    if not np.isfinite(canonical_duration):
        raise ValueError(f"{name} grid duration must be finite")
    return steps


def _validate_time_interval(
    *,
    time_start: float,
    time_end: float,
    dt: float,
    step_index: int,
) -> None:
    """Require exact endpoints derived from one integer signal step."""

    if isinstance(step_index, (bool, np.bool_)) or not isinstance(
        step_index,
        (int, np.integer),
    ):
        raise TypeError("signal interval step_index must be an integer")
    step = int(step_index)
    if step < 0:
        raise ValueError("signal interval step_index must be non-negative")
    if not np.isfinite(time_start) or not np.isfinite(time_end):
        raise ValueError("signal step times must be finite")
    try:
        expected_start = step * dt
        expected_end = (step + 1) * dt
    except OverflowError as exc:
        raise ValueError("signal step times must be finite") from exc
    if not np.isfinite(expected_start) or not np.isfinite(expected_end):
        raise ValueError("signal step times must be finite")
    if expected_end <= expected_start:
        raise ValueError("signal step time must be strictly increasing")
    if time_start != expected_start or time_end != expected_end:
        raise ValueError("signal step endpoints must match the exact integer grid")


def _grid_time_interval(*, step_index: int, dt: float) -> tuple[float, float]:
    """Return one validated interval from its zero-based grid index."""

    try:
        time_start = step_index * dt
        time_end = (step_index + 1) * dt
    except OverflowError as exc:
        raise ValueError("signal step times must be finite") from exc
    _validate_time_interval(
        time_start=time_start,
        time_end=time_end,
        dt=dt,
        step_index=step_index,
    )
    return time_start, time_end


def _contains_boolean(values: object) -> bool:
    try:
        objects = np.asarray(values, dtype=object)
    except (TypeError, ValueError):
        return isinstance(values, (bool, np.bool_))
    return any(isinstance(value, (bool, np.bool_)) for value in objects.flat)


def _readonly(values: ArrayLike) -> NDArray[np.float64]:
    contiguous = np.ascontiguousarray(values, dtype=np.float64)
    result = np.frombuffer(contiguous.tobytes(), dtype=np.float64).reshape(
        contiguous.shape
    )
    result.setflags(write=False)
    return result


@dataclass(frozen=True, slots=True, order=True)
class SignalMovement:
    """Immutable directed movement from one declared link id to another.

    The value is intentionally structural rather than a display label, so a
    capacity factor cannot silently migrate to a different turn when callers
    preserve this value alongside the factor. Link existence and adjacency
    remain integration-layer responsibilities until a network object is bound.
    """

    incoming_link_id: str
    outgoing_link_id: str

    def __post_init__(self) -> None:
        if type(self.incoming_link_id) is not str:
            raise TypeError("incoming_link_id must be a string, not boolean or proxy")
        if type(self.outgoing_link_id) is not str:
            raise TypeError("outgoing_link_id must be a string, not boolean or proxy")
        incoming = _identifier(self.incoming_link_id, name="incoming_link_id")
        outgoing = _identifier(self.outgoing_link_id, name="outgoing_link_id")
        if incoming == outgoing:
            raise ValueError(
                "incoming_link_id and outgoing_link_id must identify different links"
            )
        object.__setattr__(self, "incoming_link_id", incoming)
        object.__setattr__(self, "outgoing_link_id", outgoing)

    def __copy__(self) -> SignalMovement:
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> SignalMovement:
        memo[id(self)] = self
        return self


MovementId = SignalMovement | str


def _movement_id(value: object, *, name: str) -> MovementId:
    if type(value) is SignalMovement:
        return value
    if type(value) is str:
        return _identifier(value, name=name)
    raise TypeError(
        f"{name} must be a SignalMovement or a legacy opaque string identifier"
    )


def _movement_mode(movements: tuple[MovementId, ...], *, name: str) -> str:
    """Return one homogeneous identifier mode and reject ambiguous mixtures."""

    topology_flags = tuple(type(item) is SignalMovement for item in movements)
    if all(topology_flags):
        return "topology"
    if not any(topology_flags):
        return "legacy"
    raise TypeError(
        f"{name} cannot mix SignalMovement values and legacy string identifiers"
    )


@dataclass(frozen=True, slots=True)
class _TransitionSpec:
    """Complete deterministic outcome of one guard-validated controller step."""

    requested_phase: str | None
    time_start: float
    time_end: float
    interval_mode: str
    interval_active_phase: str
    interval_target_phase: str | None
    movement_factors: tuple[float, ...]
    next_mode: str
    next_active_phase: str
    next_target_phase: str | None
    next_pending_phase: str | None
    next_elapsed_steps: int
    next_step_index: int


@dataclass(frozen=True, slots=True)
class SignalPhase:
    """One conflict-independent set of topology or legacy movements."""

    phase_id: str
    movements: tuple[MovementId, ...]

    def __post_init__(self) -> None:
        phase_id = _identifier(self.phase_id, name="phase_id")
        if not isinstance(self.movements, tuple):
            raise TypeError(f"phase[{phase_id}].movements must be a tuple")
        movements = tuple(
            _movement_id(item, name=f"phase[{phase_id}].movement")
            for item in self.movements
        )
        if not movements:
            raise ValueError(f"phase[{phase_id}] must contain at least one movement")
        _movement_mode(movements, name=f"phase[{phase_id}].movements")
        if len(set(movements)) != len(movements):
            raise ValueError(f"phase[{phase_id}] movements must be unique")
        object.__setattr__(self, "phase_id", phase_id)
        object.__setattr__(self, "movements", movements)

    @property
    def topology_keyed(self) -> bool:
        """Whether movements use structural keys; no network is bound here."""

        return type(self.movements[0]) is SignalMovement

    @property
    def topology_bound(self) -> bool:
        """Compatibility alias; this does not verify a network topology."""

        return self.topology_keyed

    def __copy__(self) -> SignalPhase:
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> SignalPhase:
        memo[id(self)] = self
        return self


@dataclass(frozen=True, slots=True)
class SignalConfiguration:
    """Immutable conflict graph, complete movement set, and timing contract.

    A topology-bound configuration consists entirely of ``SignalMovement``
    values. Legacy strings remain available as a homogeneous compatibility
    mode, but a configuration, phase, or conflict edge may never mix modes.
    Every declared movement must be covered by at least one phase.
    """

    movements: tuple[MovementId, ...]
    phases: tuple[SignalPhase, ...]
    conflicts: tuple[tuple[MovementId, MovementId], ...]
    dt: float
    minimum_green: float
    yellow: float
    all_red: float
    yellow_factor: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.movements, tuple):
            raise TypeError("movements must be a tuple")
        movements = tuple(
            _movement_id(item, name="movement") for item in self.movements
        )
        if not movements or len(set(movements)) != len(movements):
            raise ValueError("movements must be non-empty and unique")
        identifier_mode = _movement_mode(movements, name="movements")
        movement_lookup = {movement: movement for movement in movements}

        if not isinstance(self.phases, tuple):
            raise TypeError("phases must be a tuple")
        phases = tuple(self.phases)
        if not phases or any(not isinstance(phase, SignalPhase) for phase in phases):
            raise TypeError("phases must contain at least one SignalPhase")
        phase_ids = [phase.phase_id for phase in phases]
        if len(set(phase_ids)) != len(phase_ids):
            raise ValueError("phase_id values must be unique")

        movement_set = set(movements)
        conflict_set: set[frozenset[MovementId]] = set()
        canonical_conflicts: list[tuple[MovementId, MovementId]] = []
        if not isinstance(self.conflicts, tuple):
            raise TypeError("conflicts must be a tuple")
        for index, pair in enumerate(self.conflicts):
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise TypeError(f"conflicts[{index}] must be a pair of movements")
            left = _movement_id(pair[0], name=f"conflicts[{index}][0]")
            right = _movement_id(pair[1], name=f"conflicts[{index}][1]")
            pair_mode = _movement_mode((left, right), name=f"conflicts[{index}]")
            if pair_mode != identifier_mode:
                raise TypeError(
                    f"conflicts[{index}] identifier mode must match movements"
                )
            if left == right:
                raise ValueError("the conflict graph must be irreflexive")
            if left not in movement_set or right not in movement_set:
                raise ValueError("conflict endpoints must be declared movements")
            edge = frozenset((left, right))
            if edge in conflict_set:
                raise ValueError("the conflict graph must not contain duplicate edges")
            conflict_set.add(edge)
            canonical_conflicts.append(
                tuple(sorted((movement_lookup[left], movement_lookup[right])))
            )

        covered_movements: set[MovementId] = set()
        canonical_phases: list[SignalPhase] = []
        for phase in phases:
            phase_mode = "topology" if phase.topology_bound else "legacy"
            if phase_mode != identifier_mode:
                raise TypeError(
                    f"phase[{phase.phase_id}] identifier mode must match movements"
                )
            unknown = set(phase.movements) - movement_set
            if unknown:
                raise ValueError(
                    f"phase[{phase.phase_id}] references unknown movements "
                    f"{sorted(unknown)!r}"
                )
            phase_movements = set(phase.movements)
            if any(edge <= phase_movements for edge in conflict_set):
                raise ValueError(
                    f"phase[{phase.phase_id}] contains conflicting movements"
                )
            covered_movements.update(phase_movements)
            canonical_phases.append(
                SignalPhase(
                    phase.phase_id,
                    tuple(movement_lookup[item] for item in phase.movements),
                )
            )
        missing = movement_set - covered_movements
        if missing:
            raise ValueError(
                "phases must cover every declared movement; missing "
                f"{sorted(missing)!r}"
            )

        dt = _real_scalar(self.dt, name="dt")
        if dt <= 0.0:
            raise ValueError("dt must be strictly positive")
        minimum_green_steps = _duration_steps(
            self.minimum_green, dt=dt, name="minimum_green"
        )
        yellow_steps = _duration_steps(self.yellow, dt=dt, name="yellow")
        all_red_steps = _duration_steps(self.all_red, dt=dt, name="all_red")
        yellow_factor = _real_scalar(self.yellow_factor, name="yellow_factor")
        if yellow_factor < 0.0 or yellow_factor > 1.0:
            raise ValueError("yellow_factor must be in [0, 1]")

        object.__setattr__(self, "movements", movements)
        object.__setattr__(self, "phases", tuple(canonical_phases))
        object.__setattr__(self, "conflicts", tuple(sorted(canonical_conflicts)))
        object.__setattr__(self, "dt", dt)
        object.__setattr__(self, "minimum_green", minimum_green_steps * dt)
        object.__setattr__(self, "yellow", yellow_steps * dt)
        object.__setattr__(self, "all_red", all_red_steps * dt)
        object.__setattr__(self, "yellow_factor", yellow_factor)

    @property
    def topology_keyed(self) -> bool:
        """Whether movements use structural keys; no network is bound here."""

        return type(self.movements[0]) is SignalMovement

    @property
    def topology_bound(self) -> bool:
        """Compatibility alias; this does not verify a network topology."""

        return self.topology_keyed

    @property
    def phase_by_id(self) -> Mapping[str, SignalPhase]:
        return MappingProxyType({phase.phase_id: phase for phase in self.phases})

    @property
    def movement_index(self) -> Mapping[MovementId, int]:
        return MappingProxyType(
            {movement: index for index, movement in enumerate(self.movements)}
        )

    @property
    def conflict_edges(self) -> frozenset[frozenset[MovementId]]:
        return frozenset(frozenset(pair) for pair in self.conflicts)

    @property
    def minimum_green_steps(self) -> int:
        return int(round(self.minimum_green / self.dt))

    @property
    def yellow_steps(self) -> int:
        return int(round(self.yellow / self.dt))

    @property
    def all_red_steps(self) -> int:
        return int(round(self.all_red / self.dt))

    def initial_state(self, phase_id: str) -> SignalControllerState:
        phase_id = _identifier(phase_id, name="initial_phase_id")
        if phase_id not in self.phase_by_id:
            raise ValueError(f"unknown initial phase {phase_id!r}")
        return _build_initial_state(self, phase_id)

    def __copy__(self) -> SignalConfiguration:
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> SignalConfiguration:
        memo[id(self)] = self
        return self

@dataclass(frozen=True, slots=True)
class SignalStepResult:
    """One immutable, process-locally guarded controller transition interval.

    Shallow and deep copies return this immutable instance.  Generic
    'dataclasses.asdict' traversal is intentionally unsupported because it
    would expose the internal process-local guard; extract documented public
    fields explicitly when a plain-data snapshot is needed.
    """

    time_start: float
    time_end: float
    mode: str
    active_phase: str
    target_phase: str | None
    movement_factors: NDArray[np.float64]
    next_state: SignalControllerState
    _construction_witness: object | None = field(
        default=None,
        repr=False,
        compare=False,
        kw_only=True,
    )

    def __post_init__(self) -> None:
        if type(self) is not SignalStepResult:
            raise TypeError("result must be an exact SignalStepResult")
        mode = _identifier(self.mode, name="mode")
        active_phase = _identifier(self.active_phase, name="active_phase")
        target_phase = (
            None
            if self.target_phase is None
            else _identifier(self.target_phase, name="target_phase")
        )
        if mode not in _MODES:
            raise ValueError("mode is invalid")
        if type(self.next_state) is not SignalControllerState:
            raise TypeError("next_state must be an exact SignalControllerState")
        SignalControllerState.__post_init__(self.next_state)
        provenance = _result_witness_provenance(self._construction_witness)
        if provenance is None:
            raise ValueError(
                "SignalStepResult must be created by SignalControllerState.step"
            )
        previous_state, requested_phase = provenance
        SignalControllerState.__post_init__(previous_state)
        if not _state_has_valid_witness(previous_state) or not _state_has_valid_witness(
            self.next_state
        ):
            raise ValueError("signal transition state witness is invalid")
        spec = _transition_spec(previous_state, requested_phase)

        time_start = _real_scalar(self.time_start, name="time_start")
        time_end = _real_scalar(self.time_end, name="time_end")

        if _contains_boolean(self.movement_factors):
            raise TypeError("movement_factors must contain real values, not booleans")
        factors = np.asarray(self.movement_factors, dtype=np.float64)
        expected_shape = (len(previous_state.configuration.movements),)
        if factors.shape != expected_shape:
            raise ValueError(f"movement_factors must have shape {expected_shape}")
        if (
            not np.all(np.isfinite(factors))
            or np.any(factors < 0.0)
            or np.any(factors > 1.0)
        ):
            raise ValueError("movement_factors must be finite and in [0, 1]")
        factor_by_movement = dict(
            zip(previous_state.configuration.movements, factors, strict=True)
        )
        if any(
            factor_by_movement[left] > 0.0
            and factor_by_movement[right] > 0.0
            for left, right in previous_state.configuration.conflicts
        ):
            raise ValueError(
                "movement_factors must not grant capacity to conflicting movements"
            )

        transition_matches = (
            self.next_state.configuration is previous_state.configuration
            and time_start == spec.time_start
            and time_end == spec.time_end
            and mode == spec.interval_mode
            and active_phase == spec.interval_active_phase
            and target_phase == spec.interval_target_phase
            and np.array_equal(
                factors,
                np.asarray(spec.movement_factors, dtype=np.float64),
            )
            and self.next_state.mode == spec.next_mode
            and self.next_state.active_phase == spec.next_active_phase
            and self.next_state.target_phase == spec.next_target_phase
            and self.next_state.pending_phase == spec.next_pending_phase
            and self.next_state.elapsed_steps == spec.next_elapsed_steps
            and self.next_state.step_index == spec.next_step_index
        )
        if not transition_matches:
            raise ValueError(
                "SignalStepResult fields do not match the witnessed legal transition"
            )
        object.__setattr__(self, "mode", mode)
        object.__setattr__(self, "active_phase", active_phase)
        object.__setattr__(self, "target_phase", target_phase)
        object.__setattr__(self, "time_start", time_start)
        object.__setattr__(self, "time_end", time_end)
        object.__setattr__(self, "movement_factors", _readonly(factors))

    @property
    def movement_order(self) -> tuple[MovementId, ...]:
        """Exact configuration order represented by ``movement_factors``."""

        return self.next_state.configuration.movements

    @property
    def factor_by_movement(self) -> Mapping[MovementId, float]:
        """Immutable identity-bearing view of this interval's capacity factors."""

        return MappingProxyType(
            {
                movement: float(self.movement_factors[index])
                for movement, index in (
                    self.next_state.configuration.movement_index.items()
                )
            }
        )

    @property
    def conflict_edges(self) -> frozenset[frozenset[MovementId]]:
        return self.next_state.configuration.conflict_edges

    def __copy__(self) -> SignalStepResult:
        """Return this instance because every public field is immutable."""

        return self

    def __deepcopy__(self, memo: dict[int, object]) -> SignalStepResult:
        """Return this instance without traversing its process-local guard."""

        memo[id(self)] = self
        return self


@dataclass(frozen=True, slots=True)
class SignalControllerState:
    """Immutable, process-locally guarded state at a CTM step boundary.

    The guard binds the exact configuration identity for this process and is
    only an API misuse check, not a hostile-reflection security boundary.
    Shallow and deep copies return this immutable instance.  Generic
    'dataclasses.asdict' traversal is intentionally unsupported; extract
    documented public fields explicitly when a plain-data snapshot is needed.
    """

    configuration: SignalConfiguration
    mode: str
    active_phase: str
    target_phase: str | None
    pending_phase: str | None
    elapsed_steps: int
    step_index: int
    _construction_witness: object | None = field(
        default=None,
        repr=False,
        compare=False,
        kw_only=True,
    )

    def __post_init__(self) -> None:
        if type(self) is not SignalControllerState:
            raise TypeError("state must be an exact SignalControllerState")
        if type(self.configuration) is not SignalConfiguration:
            raise TypeError("configuration must be an exact SignalConfiguration")
        SignalConfiguration.__post_init__(self.configuration)
        mode = _identifier(self.mode, name="mode")
        active_phase = _identifier(self.active_phase, name="active_phase")
        target_phase = (
            None
            if self.target_phase is None
            else _identifier(self.target_phase, name="target_phase")
        )
        pending_phase = (
            None
            if self.pending_phase is None
            else _identifier(self.pending_phase, name="pending_phase")
        )
        if mode not in _MODES:
            raise ValueError(f"unsupported signal mode {mode!r}")
        phase_ids = set(self.configuration.phase_by_id)
        if active_phase not in phase_ids:
            raise ValueError("active_phase is unknown")
        if target_phase is not None and target_phase not in phase_ids:
            raise ValueError("target_phase is unknown")
        if pending_phase is not None and pending_phase not in phase_ids:
            raise ValueError("pending_phase is unknown")
        for value, name in (
            (self.elapsed_steps, "elapsed_steps"),
            (self.step_index, "step_index"),
        ):
            if isinstance(value, (bool, np.bool_)) or not isinstance(
                value, (int, np.integer)
            ):
                raise TypeError(f"{name} must be an integer")
            if int(value) < 0:
                raise ValueError(f"{name} must be non-negative")
        elapsed_steps = int(self.elapsed_steps)
        step_index = int(self.step_index)
        if mode == "GREEN" and target_phase is not None:
            raise ValueError("GREEN cannot have a target_phase in progress")
        if mode != "GREEN" and target_phase is None:
            raise ValueError("transition modes require a target_phase")
        if mode != "GREEN" and pending_phase is not None:
            raise ValueError("a transition cannot retain a pending_phase")
        if pending_phase == active_phase:
            raise ValueError("pending_phase must differ from active_phase")
        if target_phase == active_phase:
            raise ValueError("target_phase must differ from active_phase")
        if (
            mode == "YELLOW"
            and elapsed_steps >= self.configuration.yellow_steps
        ):
            raise ValueError("YELLOW elapsed_steps must be below yellow_steps")
        if (
            mode == "ALL_RED"
            and elapsed_steps >= self.configuration.all_red_steps
        ):
            raise ValueError("ALL_RED elapsed_steps must be below all_red_steps")
        if elapsed_steps > step_index:
            raise ValueError("elapsed_steps cannot exceed step_index")
        if step_index == 0 and (
            mode != "GREEN"
            or elapsed_steps != 0
            or pending_phase is not None
        ):
            raise ValueError("step_index zero must be an initial GREEN state")
        object.__setattr__(self, "mode", mode)
        object.__setattr__(self, "active_phase", active_phase)
        object.__setattr__(self, "target_phase", target_phase)
        object.__setattr__(self, "pending_phase", pending_phase)
        object.__setattr__(self, "elapsed_steps", elapsed_steps)
        object.__setattr__(self, "step_index", step_index)
        if not _state_has_valid_witness(self):
            raise ValueError(
                "SignalControllerState must be created by "
                "SignalConfiguration.initial_state or SignalControllerState.step"
            )

    def __copy__(self) -> SignalControllerState:
        """Return this instance because every public field is immutable."""

        return self

    def __deepcopy__(self, memo: dict[int, object]) -> SignalControllerState:
        """Return this instance without traversing its process-local guard."""

        memo[id(self)] = self
        return self

    def _factors(self, *, mode: str, active_phase: str) -> NDArray[np.float64]:
        values = np.zeros(len(self.configuration.movements), dtype=np.float64)
        if mode == "ALL_RED":
            return values
        factor = 1.0 if mode == "GREEN" else self.configuration.yellow_factor
        allowed = set(self.configuration.phase_by_id[active_phase].movements)
        for index, movement in enumerate(self.configuration.movements):
            if movement in allowed:
                values[index] = factor
        return values

    def step(self, requested_phase: str | None = None) -> SignalStepResult:
        """Apply one guard-validated boundary request and expose interval factors."""

        return _build_step_result(self, requested_phase)


def _transition_spec(
    state: SignalControllerState,
    requested_phase: str | None,
) -> _TransitionSpec:
    """Compute one legal transition without constructing public artifacts."""

    time_start, time_end = _grid_time_interval(
        step_index=state.step_index,
        dt=state.configuration.dt,
    )
    if requested_phase is not None:
        requested_phase = _identifier(requested_phase, name="requested_phase")
        if requested_phase not in state.configuration.phase_by_id:
            raise ValueError(f"unknown requested phase {requested_phase!r}")
        if state.mode != "GREEN":
            raise ValueError(
                "requests during YELLOW or ALL_RED are rejected by contract"
            )

    mode = state.mode
    active_phase = state.active_phase
    target_phase = state.target_phase
    pending_phase = state.pending_phase
    elapsed_steps = state.elapsed_steps

    if mode == "GREEN" and requested_phase not in (None, active_phase):
        if pending_phase is None:
            pending_phase = requested_phase
    if (
        mode == "GREEN"
        and pending_phase is not None
        and elapsed_steps >= state.configuration.minimum_green_steps
    ):
        mode = "YELLOW"
        target_phase = pending_phase
        pending_phase = None
        elapsed_steps = 0

    interval_mode = mode
    interval_target_phase = target_phase
    movement_factors = tuple(
        float(value)
        for value in state._factors(
            mode=interval_mode,
            active_phase=active_phase,
        )
    )
    elapsed_steps += 1

    if mode == "YELLOW" and elapsed_steps >= state.configuration.yellow_steps:
        mode = "ALL_RED"
        elapsed_steps = 0
    elif mode == "ALL_RED" and elapsed_steps >= state.configuration.all_red_steps:
        if target_phase is None:
            raise RuntimeError("ALL_RED transition lost its target phase")
        active_phase = target_phase
        target_phase = None
        mode = "GREEN"
        elapsed_steps = 0

    return _TransitionSpec(
        requested_phase=requested_phase,
        time_start=time_start,
        time_end=time_end,
        interval_mode=interval_mode,
        interval_active_phase=state.active_phase,
        interval_target_phase=interval_target_phase,
        movement_factors=movement_factors,
        next_mode=mode,
        next_active_phase=active_phase,
        next_target_phase=target_phase,
        next_pending_phase=pending_phase,
        next_elapsed_steps=elapsed_steps,
        next_step_index=state.step_index + 1,
    )


def _create_construction_guard():
    """Create payload-bound, process-local API misuse guards.

    The closure discourages accidental direct construction and witness replay.
    It deliberately does not defend against hostile reflection,
    'object.__setattr__', or other code already executing in this process.
    """

    guard_key = object()

    class _Witness:
        __slots__ = ("_kind", "_payload")

        def __init__(
            self,
            capability: object,
            kind: str,
            payload: tuple[object, ...],
        ) -> None:
            if capability is not guard_key:
                raise TypeError(
                    "signal construction witness was not issued by this "
                    "process-local guard"
                )
            object.__setattr__(self, "_kind", kind)
            object.__setattr__(self, "_payload", payload)

        def __setattr__(self, _name: str, _value: object) -> None:
            raise AttributeError("signal construction witnesses are immutable")

        def __deepcopy__(self, _memo: dict[int, object]) -> object:
            raise TypeError(
                "dataclasses.asdict is unsupported for process-local signal "
                "state/result objects; extract documented public fields explicitly"
            )

    def state_has_valid_witness(state: object) -> bool:
        if type(state) is not SignalControllerState:
            return False
        witness = state._construction_witness
        if type(witness) is not _Witness or witness._kind != "state":
            return False
        payload = witness._payload
        return (
            len(payload) == 7
            and payload[0] is state.configuration
            and payload[1:]
            == (
                state.mode,
                state.active_phase,
                state.target_phase,
                state.pending_phase,
                state.elapsed_steps,
                state.step_index,
            )
        )

    def result_witness_provenance(
        witness: object,
    ) -> tuple[SignalControllerState, str | None] | None:
        if type(witness) is not _Witness or witness._kind != "result":
            return None
        payload = witness._payload
        if (
            len(payload) != 2
            or type(payload[0]) is not SignalControllerState
            or (payload[1] is not None and type(payload[1]) is not str)
        ):
            return None
        return payload[0], payload[1]

    def build_initial_state(
        configuration: SignalConfiguration,
        phase_id: str,
    ) -> SignalControllerState:
        if type(configuration) is not SignalConfiguration:
            raise TypeError("configuration must be an exact SignalConfiguration")
        SignalConfiguration.__post_init__(configuration)
        phase_id = _identifier(phase_id, name="initial_phase_id")
        if phase_id not in configuration.phase_by_id:
            raise ValueError(f"unknown initial phase {phase_id!r}")
        payload: tuple[object, ...] = (
            configuration,
            "GREEN",
            phase_id,
            None,
            None,
            0,
            0,
        )
        return SignalControllerState(
            configuration=configuration,
            mode="GREEN",
            active_phase=phase_id,
            target_phase=None,
            pending_phase=None,
            elapsed_steps=0,
            step_index=0,
            _construction_witness=_Witness(guard_key, "state", payload),
        )

    def build_step_result(
        previous_state: SignalControllerState,
        requested_phase: str | None,
    ) -> SignalStepResult:
        if type(previous_state) is not SignalControllerState:
            raise TypeError("previous_state must be an exact SignalControllerState")
        SignalControllerState.__post_init__(previous_state)
        if not state_has_valid_witness(previous_state):
            raise ValueError("cannot step a state without a valid construction witness")
        spec = _transition_spec(previous_state, requested_phase)
        next_payload: tuple[object, ...] = (
            previous_state.configuration,
            spec.next_mode,
            spec.next_active_phase,
            spec.next_target_phase,
            spec.next_pending_phase,
            spec.next_elapsed_steps,
            spec.next_step_index,
        )
        next_state = SignalControllerState(
            configuration=previous_state.configuration,
            mode=spec.next_mode,
            active_phase=spec.next_active_phase,
            target_phase=spec.next_target_phase,
            pending_phase=spec.next_pending_phase,
            elapsed_steps=spec.next_elapsed_steps,
            step_index=spec.next_step_index,
            _construction_witness=_Witness(guard_key, "state", next_payload),
        )
        result_witness = _Witness(
            guard_key,
            "result",
            (previous_state, spec.requested_phase),
        )
        return SignalStepResult(
            time_start=spec.time_start,
            time_end=spec.time_end,
            mode=spec.interval_mode,
            active_phase=spec.interval_active_phase,
            target_phase=spec.interval_target_phase,
            movement_factors=spec.movement_factors,
            next_state=next_state,
            _construction_witness=result_witness,
        )

    return (
        build_initial_state,
        build_step_result,
        state_has_valid_witness,
        result_witness_provenance,
    )


(
    _build_initial_state,
    _build_step_result,
    _state_has_valid_witness,
    _result_witness_provenance,
) = _create_construction_guard()


def compose_capacity_factors(
    signal_factors: ArrayLike, incident_factors: ArrayLike
) -> NDArray[np.float64]:
    """Multiply signal and incident factors without clipping invalid inputs."""

    if _contains_boolean(signal_factors) or _contains_boolean(incident_factors):
        raise TypeError("capacity factors must contain real values, not booleans")
    try:
        signal = np.asarray(signal_factors, dtype=np.float64)
        incident = np.asarray(incident_factors, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise TypeError("capacity factors must be real-valued arrays") from exc
    if signal.ndim != 1 or incident.shape != signal.shape or signal.size == 0:
        raise ValueError("signal and incident factors must be equal non-empty vectors")
    if (
        not np.all(np.isfinite(signal))
        or not np.all(np.isfinite(incident))
        or np.any(signal < 0.0)
        or np.any(signal > 1.0)
        or np.any(incident < 0.0)
        or np.any(incident > 1.0)
    ):
        raise ValueError("all capacity factors must be finite and in [0, 1]")
    return _readonly(signal * incident)
