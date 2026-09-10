"""Identity-safe signal projection for a matched union road network.

This module is a software-development helper for the M-Core matched
return/bypass construction.  It freezes one union movement order, static
phase-membership roster, and signal-action coordinate roster, then projects
one action-grant vector onto the movements that have both a strictly positive
turning ratio and a strictly positive *nominal alpha-conditioned* movement
capacity.

Nominal capacity is deliberately distinct from a later time-varying incident
or event factor.  An event may reduce an already-active movement's effective
capacity to zero without changing the nominal active projection or the
nominal topology.  Event composition therefore belongs downstream of this
helper.

The helper does not run a traffic simulation, calibrate a city, estimate a
causal effect, or authorize field signal control.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .signals import SignalMovement, SignalPhase

_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)
_EXACT_NUMPY_REAL_TYPES = frozenset(
    {
        np.dtype(code).type
        for code in (
            "i1",
            "i2",
            "i4",
            "i8",
            "u1",
            "u2",
            "u4",
            "u8",
            "f2",
            "f4",
            "f8",
            np.dtype(np.longdouble).str,
        )
    }
)


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact built-in string")
    if not value or value != value.strip():
        raise ValueError(f"{name} must be a non-empty, whitespace-trimmed string")
    return value


def _revalidate_movement(value: object, *, name: str) -> SignalMovement:
    if type(value) is not SignalMovement:
        raise TypeError(f"{name} must be an exact SignalMovement")
    SignalMovement.__post_init__(value)
    return value


def _strict_real(value: object, *, name: str) -> float:
    """Accept only explicit Python/NumPy real scalar types.

    In particular, do not invoke an arbitrary ``__float__`` implementation or
    parse text/bytes at a scientific-input boundary.
    """

    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be real, not booleans")
    if type(value) not in (int, float) and type(value) not in _EXACT_NUMPY_REAL_TYPES:
        raise TypeError(f"{name} must be a built-in int/float or NumPy integer/floating scalar")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be finite") from exc
    if not np.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _readonly_vector(
    values: object,
    *,
    name: str,
    length: int,
    upper_bound: float | None,
) -> NDArray[np.float64]:
    try:
        objects = np.asarray(values, dtype=object)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a real-valued vector") from exc
    if objects.ndim != 1 or objects.shape != (length,):
        raise ValueError(f"{name} must have shape ({length},)")
    array = np.fromiter(
        (_strict_real(value, name=f"{name}[{index}]") for index, value in enumerate(objects.flat)),
        dtype=np.float64,
        count=length,
    )
    if np.any(array < 0.0):
        raise ValueError(f"{name} must contain only non-negative values")
    if upper_bound is not None and np.any(array > upper_bound):
        raise ValueError(f"{name} must be in [0, {upper_bound:g}]")
    contiguous = np.ascontiguousarray(array, dtype=np.float64)
    result = np.frombuffer(contiguous.tobytes(), dtype=np.float64)
    result.setflags(write=False)
    return result


def _grant_snapshot(
    values: object,
    *,
    coordinates: tuple[str, ...],
) -> Mapping[str, float]:
    if type(values) not in _EXACT_MAPPING_TYPES:
        raise TypeError("signal_grant_by_action must be an exact dict or mappingproxy")
    snapshot = dict(values)  # type: ignore[arg-type]
    if any(type(key) is not str for key in snapshot):
        raise TypeError("signal_grant_by_action keys must be exact built-in strings")
    expected = set(coordinates)
    if set(snapshot) != expected:
        missing = tuple(item for item in coordinates if item not in snapshot)
        extra = tuple(sorted(set(snapshot) - expected))
        raise ValueError(
            "signal_grant_by_action keys must exactly match action_coordinate_order; "
            f"missing={missing!r}, extra={extra!r}"
        )
    canonical: dict[str, float] = {}
    for coordinate in coordinates:
        grant = _strict_real(
            snapshot[coordinate],
            name=f"signal_grant_by_action[{coordinate!r}]",
        )
        if grant == 0.0 and np.signbit(grant):
            raise ValueError(
                f"signal_grant_by_action[{coordinate!r}] must use canonical positive zero"
            )
        if grant < 0.0 or grant > 1.0:
            raise ValueError(f"signal_grant_by_action[{coordinate!r}] must be finite and in [0, 1]")
        canonical[coordinate] = grant
    return MappingProxyType(canonical)


@dataclass(frozen=True, slots=True)
class MatchedUnionSignalIdentity:
    """Frozen signal identity for the matched return/bypass union graph.

    ``action_coordinate_by_movement`` is positional in ``movement_order``.
    The return and bypass movements must be outgoing alternatives of the same
    incoming road link, have identical phase-membership signatures, and be the
    only two movements assigned to ``branch_action_coordinate``.
    """

    movement_order: tuple[SignalMovement, ...]
    phases: tuple[SignalPhase, ...]
    action_coordinate_order: tuple[str, ...]
    action_coordinate_by_movement: tuple[str, ...]
    return_movement: SignalMovement
    bypass_movement: SignalMovement
    branch_action_coordinate: str

    def __post_init__(self) -> None:
        if type(self.movement_order) is not tuple:
            raise TypeError("movement_order must be an exact tuple")
        movements = tuple(
            _revalidate_movement(value, name=f"movement_order[{index}]")
            for index, value in enumerate(self.movement_order)
        )
        if not movements:
            raise ValueError("movement_order must be non-empty")
        if len(set(movements)) != len(movements):
            raise ValueError("movement_order must not contain duplicate movements")
        movement_lookup = {movement: movement for movement in movements}

        if type(self.phases) is not tuple:
            raise TypeError("phases must be an exact tuple")
        if not self.phases:
            raise ValueError("phases must be non-empty")
        canonical_phases: list[SignalPhase] = []
        phase_ids: list[str] = []
        covered: set[SignalMovement] = set()
        for phase_index, phase in enumerate(self.phases):
            if type(phase) is not SignalPhase:
                raise TypeError(f"phases[{phase_index}] must be an exact SignalPhase")
            SignalPhase.__post_init__(phase)
            if not phase.topology_keyed:
                raise TypeError("all phases must use SignalMovement identifiers")
            unknown = set(phase.movements) - set(movements)
            if unknown:
                raise ValueError(
                    f"phase[{phase.phase_id}] references movements outside movement_order"
                )
            phase_ids.append(phase.phase_id)
            covered.update(phase.movements)  # type: ignore[arg-type]
            canonical_phases.append(
                SignalPhase(
                    phase.phase_id,
                    tuple(movement_lookup[value] for value in phase.movements),
                )
            )
        if len(set(phase_ids)) != len(phase_ids):
            raise ValueError("phase_id values must be unique")
        missing_phase_membership = set(movements) - covered
        if missing_phase_membership:
            raise ValueError(
                "phases must cover every union movement; missing "
                f"{sorted(missing_phase_membership)!r}"
            )

        if type(self.action_coordinate_order) is not tuple:
            raise TypeError("action_coordinate_order must be an exact tuple")
        action_coordinates = tuple(
            _identifier(value, name=f"action_coordinate_order[{index}]")
            for index, value in enumerate(self.action_coordinate_order)
        )
        if not action_coordinates:
            raise ValueError("action_coordinate_order must be non-empty")
        if len(set(action_coordinates)) != len(action_coordinates):
            raise ValueError("action_coordinate_order must not contain duplicate coordinates")
        if type(self.action_coordinate_by_movement) is not tuple:
            raise TypeError("action_coordinate_by_movement must be an exact tuple")
        if len(self.action_coordinate_by_movement) != len(movements):
            raise ValueError("action_coordinate_by_movement length must match movement_order")
        coordinate_by_movement = tuple(
            _identifier(value, name=f"action_coordinate_by_movement[{index}]")
            for index, value in enumerate(self.action_coordinate_by_movement)
        )
        unknown_coordinates = set(coordinate_by_movement) - set(action_coordinates)
        if unknown_coordinates:
            raise ValueError("action_coordinate_by_movement references undeclared coordinates")
        unused_coordinates = set(action_coordinates) - set(coordinate_by_movement)
        if unused_coordinates:
            raise ValueError("every declared action coordinate must be assigned to a movement")

        return_movement = _revalidate_movement(
            self.return_movement,
            name="return_movement",
        )
        bypass_movement = _revalidate_movement(
            self.bypass_movement,
            name="bypass_movement",
        )
        if return_movement not in movement_lookup:
            raise ValueError("return_movement must occur in movement_order")
        if bypass_movement not in movement_lookup:
            raise ValueError("bypass_movement must occur in movement_order")
        return_movement = movement_lookup[return_movement]
        bypass_movement = movement_lookup[bypass_movement]
        if return_movement == bypass_movement:
            raise ValueError("return_movement and bypass_movement must differ")
        if return_movement.incoming_link_id != bypass_movement.incoming_link_id:
            raise ValueError(
                "return_movement and bypass_movement must share one incoming road link"
            )
        branch_action_coordinate = _identifier(
            self.branch_action_coordinate,
            name="branch_action_coordinate",
        )
        if branch_action_coordinate not in action_coordinates:
            raise ValueError("branch_action_coordinate must occur in action_coordinate_order")

        movement_index = {movement: index for index, movement in enumerate(movements)}
        return_index = movement_index[return_movement]
        bypass_index = movement_index[bypass_movement]
        if coordinate_by_movement[return_index] != branch_action_coordinate:
            raise ValueError("return_movement must use the shared branch action coordinate")
        if coordinate_by_movement[bypass_index] != branch_action_coordinate:
            raise ValueError("bypass_movement must use the shared branch action coordinate")
        branch_members = {
            movement
            for movement, coordinate in zip(
                movements,
                coordinate_by_movement,
                strict=True,
            )
            if coordinate == branch_action_coordinate
        }
        if branch_members != {return_movement, bypass_movement}:
            raise ValueError(
                "the shared branch action coordinate must identify exactly the return/bypass pair"
            )

        signatures = {
            movement: tuple(movement in phase.movements for phase in canonical_phases)
            for movement in movements
        }
        if signatures[return_movement] != signatures[bypass_movement]:
            raise ValueError(
                "return_movement and bypass_movement must have the same phase-membership signature"
            )
        for coordinate in action_coordinates:
            members = tuple(
                movement
                for movement, assigned in zip(
                    movements,
                    coordinate_by_movement,
                    strict=True,
                )
                if assigned == coordinate
            )
            if any(signatures[item] != signatures[members[0]] for item in members[1:]):
                raise ValueError(
                    f"movements sharing action coordinate {coordinate!r} must have "
                    "the same phase-membership signature"
                )

        object.__setattr__(self, "movement_order", movements)
        object.__setattr__(self, "phases", tuple(canonical_phases))
        object.__setattr__(self, "action_coordinate_order", action_coordinates)
        object.__setattr__(
            self,
            "action_coordinate_by_movement",
            coordinate_by_movement,
        )
        object.__setattr__(self, "return_movement", return_movement)
        object.__setattr__(self, "bypass_movement", bypass_movement)
        object.__setattr__(
            self,
            "branch_action_coordinate",
            branch_action_coordinate,
        )

    @property
    def movement_index(self) -> Mapping[SignalMovement, int]:
        return MappingProxyType(
            {movement: index for index, movement in enumerate(self.movement_order)}
        )

    @property
    def action_coordinate_map(self) -> Mapping[SignalMovement, str]:
        return MappingProxyType(
            dict(
                zip(
                    self.movement_order,
                    self.action_coordinate_by_movement,
                    strict=True,
                )
            )
        )

    @property
    def phase_membership_signature(self) -> Mapping[SignalMovement, tuple[bool, ...]]:
        return MappingProxyType(
            {
                movement: tuple(movement in phase.movements for phase in self.phases)
                for movement in self.movement_order
            }
        )


@dataclass(frozen=True, slots=True)
class UnionActiveSignalProjection:
    """One immutable nominal union-to-active signal-factor projection."""

    identity: MatchedUnionSignalIdentity
    turning_ratios: ArrayLike
    nominal_capacities: ArrayLike
    signal_grant_by_action: Mapping[str, float]
    union_factors: NDArray[np.float64] = field(init=False, repr=False)
    active_movement_order: tuple[SignalMovement, ...] = field(init=False)
    active_union_indices: tuple[int, ...] = field(init=False)
    union_to_active_index: tuple[int | None, ...] = field(init=False)
    active_factors: NDArray[np.float64] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if type(self.identity) is not MatchedUnionSignalIdentity:
            raise TypeError("identity must be an exact MatchedUnionSignalIdentity")
        MatchedUnionSignalIdentity.__post_init__(self.identity)
        size = len(self.identity.movement_order)
        turning_ratios = _readonly_vector(
            self.turning_ratios,
            name="turning_ratios",
            length=size,
            upper_bound=1.0,
        )
        nominal_capacities = _readonly_vector(
            self.nominal_capacities,
            name="nominal_capacities",
            length=size,
            upper_bound=None,
        )
        grants = _grant_snapshot(
            self.signal_grant_by_action,
            coordinates=self.identity.action_coordinate_order,
        )
        invalid = np.flatnonzero((turning_ratios > 0.0) & (nominal_capacities == 0.0))
        if invalid.size:
            movements = tuple(self.identity.movement_order[int(index)] for index in invalid)
            raise ValueError(
                "positive turning ratio to zero nominal alpha-conditioned capacity "
                f"is forbidden; movements={movements!r}"
            )

        active_mask = (turning_ratios > 0.0) & (nominal_capacities > 0.0)
        active_union_indices = tuple(int(index) for index in np.flatnonzero(active_mask))
        active_movement_order = tuple(
            self.identity.movement_order[index] for index in active_union_indices
        )
        union_factors_buffer = np.zeros(size, dtype=np.float64)
        for index in active_union_indices:
            coordinate = self.identity.action_coordinate_by_movement[index]
            union_factors_buffer[index] = grants[coordinate]
        # This exact-zero assertion catches any future positional/broadcast
        # implementation that leaks a grant into a dormant union slot.
        if np.any(union_factors_buffer[~active_mask] != 0.0):
            raise RuntimeError("a signal grant was broadcast into a dormant movement")
        union_factors = _readonly_vector(
            union_factors_buffer,
            name="union_factors",
            length=size,
            upper_bound=1.0,
        )
        active_factors = _readonly_vector(
            union_factors[np.asarray(active_union_indices, dtype=np.intp)],
            name="active_factors",
            length=len(active_union_indices),
            upper_bound=1.0,
        )
        union_to_active: list[int | None] = [None] * size
        for active_index, union_index in enumerate(active_union_indices):
            union_to_active[union_index] = active_index

        object.__setattr__(self, "turning_ratios", turning_ratios)
        object.__setattr__(self, "nominal_capacities", nominal_capacities)
        object.__setattr__(self, "signal_grant_by_action", grants)
        object.__setattr__(self, "union_factors", union_factors)
        object.__setattr__(self, "active_movement_order", active_movement_order)
        object.__setattr__(self, "active_union_indices", active_union_indices)
        object.__setattr__(self, "union_to_active_index", tuple(union_to_active))
        object.__setattr__(self, "active_factors", active_factors)

    @property
    def active_index_by_movement(self) -> Mapping[SignalMovement, int]:
        """Immutable active-coordinate map in projected union order."""

        return MappingProxyType(
            {movement: index for index, movement in enumerate(self.active_movement_order)}
        )

    @property
    def active_factor_by_movement(self) -> Mapping[SignalMovement, float]:
        """Immutable identity-keyed view of the projected active factors."""

        return MappingProxyType(
            {
                movement: float(self.active_factors[index])
                for index, movement in enumerate(self.active_movement_order)
            }
        )


@dataclass(frozen=True, slots=True)
class MatchedEndpointSignalProjection:
    """A pair whose alpha=0 OFF and alpha=1 ON identities self-validate."""

    return_off: UnionActiveSignalProjection
    return_on: UnionActiveSignalProjection

    def __post_init__(self) -> None:
        for value, name in (
            (self.return_off, "return_off"),
            (self.return_on, "return_on"),
        ):
            if type(value) is not UnionActiveSignalProjection:
                raise TypeError(f"{name} must be an exact UnionActiveSignalProjection")
            UnionActiveSignalProjection.__post_init__(value)
        if self.return_off.identity is not self.return_on.identity:
            raise ValueError("OFF and ON must share the exact frozen union identity")
        identity = self.return_off.identity
        if dict(self.return_off.signal_grant_by_action) != dict(
            self.return_on.signal_grant_by_action
        ):
            raise ValueError("OFF and ON must share the same action-grant vector")

        return_index = identity.movement_index[identity.return_movement]
        bypass_index = identity.movement_index[identity.bypass_movement]
        off_turning = self.return_off.turning_ratios
        on_turning = self.return_on.turning_ratios
        off_capacity = self.return_off.nominal_capacities
        on_capacity = self.return_on.nominal_capacities

        other_indices = tuple(
            index
            for index in range(len(identity.movement_order))
            if index not in (return_index, bypass_index)
        )
        if not np.array_equal(off_turning[list(other_indices)], on_turning[list(other_indices)]):
            raise ValueError("non-branch turning ratios must be identical in OFF and ON")
        if not np.array_equal(off_capacity[list(other_indices)], on_capacity[list(other_indices)]):
            raise ValueError("non-branch nominal capacities must be identical in OFF and ON")

        if not (
            off_turning[return_index] == 0.0
            and off_capacity[return_index] == 0.0
            and off_turning[bypass_index] > 0.0
            and off_capacity[bypass_index] > 0.0
        ):
            raise ValueError(
                "OFF must have dormant return and positive-turning, positive-capacity bypass"
            )
        if not (
            on_turning[return_index] > 0.0
            and on_capacity[return_index] > 0.0
            and on_turning[bypass_index] == 0.0
            and on_capacity[bypass_index] == 0.0
        ):
            raise ValueError("ON must have active return and dormant bypass")
        if off_turning[bypass_index] != on_turning[return_index]:
            raise ValueError(
                "OFF bypass and ON return must conserve the frozen branch turning ratio"
            )
        if off_capacity[bypass_index] != on_capacity[return_index]:
            raise ValueError(
                "OFF bypass and ON return must conserve the frozen branch nominal capacity"
            )

        branch_grant = self.return_off.signal_grant_by_action[identity.branch_action_coordinate]
        if self.return_off.union_factors[return_index] != 0.0:
            raise RuntimeError("OFF dormant return factor must be exactly zero")
        if self.return_off.union_factors[bypass_index] != branch_grant:
            raise RuntimeError("OFF bypass lost the shared branch action coordinate")
        if self.return_on.union_factors[return_index] != branch_grant:
            raise RuntimeError("ON return lost the shared branch action coordinate")
        if self.return_on.union_factors[bypass_index] != 0.0:
            raise RuntimeError("ON dormant bypass factor must be exactly zero")

    @property
    def endpoint_identity_verified(self) -> bool:
        """True only after the constructor's complete endpoint proof."""

        return True


def project_union_signal_grants(
    identity: MatchedUnionSignalIdentity,
    *,
    turning_ratios: ArrayLike,
    nominal_capacities: ArrayLike,
    signal_grant_by_action: Mapping[str, float],
) -> UnionActiveSignalProjection:
    """Project action grants without broadcasting into dormant movements."""

    return UnionActiveSignalProjection(
        identity=identity,
        turning_ratios=turning_ratios,
        nominal_capacities=nominal_capacities,
        signal_grant_by_action=signal_grant_by_action,
    )


def project_matched_off_on_signal_grants(
    identity: MatchedUnionSignalIdentity,
    *,
    off_turning_ratios: ArrayLike,
    off_nominal_capacities: ArrayLike,
    on_turning_ratios: ArrayLike,
    on_nominal_capacities: ArrayLike,
    signal_grant_by_action: Mapping[str, float],
) -> MatchedEndpointSignalProjection:
    """Construct and prove the matched alpha=0 OFF / alpha=1 ON endpoints."""

    return MatchedEndpointSignalProjection(
        return_off=project_union_signal_grants(
            identity,
            turning_ratios=off_turning_ratios,
            nominal_capacities=off_nominal_capacities,
            signal_grant_by_action=signal_grant_by_action,
        ),
        return_on=project_union_signal_grants(
            identity,
            turning_ratios=on_turning_ratios,
            nominal_capacities=on_nominal_capacities,
            signal_grant_by_action=signal_grant_by_action,
        ),
    )


__all__ = [
    "MatchedEndpointSignalProjection",
    "MatchedUnionSignalIdentity",
    "UnionActiveSignalProjection",
    "project_matched_off_on_signal_grants",
    "project_union_signal_grants",
]
