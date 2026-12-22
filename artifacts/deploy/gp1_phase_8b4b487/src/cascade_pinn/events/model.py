"""Immutable contracts for localized road-supply-loss events.

These objects describe synthetic inputs for software and physics verification.
They are not observations and, by themselves, provide no scientific evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Mapping

import numpy as np

from cascade_pinn.physics import InterfaceIncident, incident_with_recovery


def _nonempty_text(value: str, *, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _finite(value: float, *, name: str) -> float:
    value = float(value)
    if not np.isfinite(value):
        raise ValueError(f"{name} must be finite")
    return value


def _seed(value: int, *, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must be an integer")
    value = int(value)
    if value < 0 or value > 2**64 - 1:
        raise ValueError(f"{name} must be in [0, 2**64 - 1]")
    return value


class AssignmentRole(str, Enum):
    """Role of one member of a matched synthetic-event bundle."""

    PRIMARY = "primary_event"
    NO_EVENT = "no_event"
    LOCATION_PERMUTATION = "location_permutation"
    TIME_PERMUTATION = "time_permutation"

    @property
    def supply_loss_assigned(self) -> bool:
        return self is not AssignmentRole.NO_EVENT


@dataclass(frozen=True, slots=True)
class PairingContext:
    """Inputs that must be identical across a matched event/control bundle."""

    demand_scenario_id: str
    initial_state_id: str
    control_context_id: str
    behavior_version: str
    simulation_seed: int

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "demand_scenario_id",
            _nonempty_text(self.demand_scenario_id, name="demand_scenario_id"),
        )
        object.__setattr__(
            self,
            "initial_state_id",
            _nonempty_text(self.initial_state_id, name="initial_state_id"),
        )
        object.__setattr__(
            self,
            "control_context_id",
            _nonempty_text(self.control_context_id, name="control_context_id"),
        )
        object.__setattr__(
            self,
            "behavior_version",
            _nonempty_text(self.behavior_version, name="behavior_version"),
        )
        object.__setattr__(
            self,
            "simulation_seed",
            _seed(self.simulation_seed, name="simulation_seed"),
        )

    def as_dict(self) -> dict[str, object]:
        return {
            "demand_scenario_id": self.demand_scenario_id,
            "initial_state_id": self.initial_state_id,
            "control_context_id": self.control_context_id,
            "behavior_version": self.behavior_version,
            "simulation_seed": self.simulation_seed,
        }


@dataclass(frozen=True, slots=True)
class SegmentTopology:
    """Minimal directed topology used to select connected event corridors.

    A corridor is a simple directed path in ``connections``.  Sorting and
    deduplication in this contract make corridor enumeration independent of
    caller insertion order.
    """

    segment_ids: tuple[str, ...]
    connections: tuple[tuple[str, str], ...]
    topology_id: str = "anonymous_topology"

    def __post_init__(self) -> None:
        topology_id = _nonempty_text(self.topology_id, name="topology_id")
        if not isinstance(self.segment_ids, tuple):
            raise TypeError("segment_ids must be a tuple")
        segments = tuple(_nonempty_text(item, name="segment id") for item in self.segment_ids)
        if not segments:
            raise ValueError("segment_ids must not be empty")
        if len(set(segments)) != len(segments):
            raise ValueError("segment_ids must be unique")
        segments = tuple(sorted(segments))

        if not isinstance(self.connections, tuple):
            raise TypeError("connections must be a tuple")
        normalized_connections: list[tuple[str, str]] = []
        for edge in self.connections:
            if not isinstance(edge, tuple) or len(edge) != 2:
                raise TypeError("each connection must be a (from_segment, to_segment) tuple")
            source = _nonempty_text(edge[0], name="connection source")
            target = _nonempty_text(edge[1], name="connection target")
            if source not in segments or target not in segments:
                raise ValueError("connection endpoints must be declared segment_ids")
            if source == target:
                raise ValueError("self-connections are not valid corridor transitions")
            normalized_connections.append((source, target))
        if len(set(normalized_connections)) != len(normalized_connections):
            raise ValueError("connections must be unique")

        object.__setattr__(self, "segment_ids", segments)
        object.__setattr__(self, "connections", tuple(sorted(normalized_connections)))
        object.__setattr__(self, "topology_id", topology_id)

    def successors(self, segment_id: str) -> tuple[str, ...]:
        segment_id = _nonempty_text(segment_id, name="segment_id")
        if segment_id not in self.segment_ids:
            raise KeyError(f"unknown segment_id: {segment_id}")
        return tuple(target for source, target in self.connections if source == segment_id)

    def is_connected_corridor(self, corridor: tuple[str, ...]) -> bool:
        if not corridor or len(set(corridor)) != len(corridor):
            return False
        if any(segment not in self.segment_ids for segment in corridor):
            return False
        edges = set(self.connections)
        return all((source, target) in edges for source, target in zip(corridor, corridor[1:]))

    def enumerate_corridors(
        self,
        *,
        min_segments: int,
        max_segments: int,
        eligible_segments: tuple[str, ...] | None = None,
    ) -> tuple[tuple[str, ...], ...]:
        """Enumerate sorted simple directed paths in the requested size range."""

        if isinstance(min_segments, bool) or not isinstance(min_segments, int):
            raise TypeError("min_segments must be an integer")
        if isinstance(max_segments, bool) or not isinstance(max_segments, int):
            raise TypeError("max_segments must be an integer")
        if min_segments < 1 or max_segments < min_segments:
            raise ValueError("corridor lengths must satisfy 1 <= min_segments <= max_segments")
        if max_segments > len(self.segment_ids):
            raise ValueError("max_segments cannot exceed the number of topology segments")

        if eligible_segments is None:
            eligible = frozenset(self.segment_ids)
        else:
            if not isinstance(eligible_segments, tuple):
                raise TypeError("eligible_segments must be a tuple or None")
            eligible = frozenset(eligible_segments)
            if not eligible:
                raise ValueError("eligible_segments must not be empty")
            unknown = eligible.difference(self.segment_ids)
            if unknown:
                raise ValueError(f"eligible_segments contains unknown ids: {sorted(unknown)!r}")

        corridors: list[tuple[str, ...]] = []

        def extend(path: tuple[str, ...]) -> None:
            if min_segments <= len(path) <= max_segments:
                corridors.append(path)
            if len(path) == max_segments:
                return
            for successor in self.successors(path[-1]):
                if successor in eligible and successor not in path:
                    extend((*path, successor))

        for start in sorted(eligible):
            extend((start,))
        return tuple(sorted(corridors))

    def as_dict(self) -> dict[str, object]:
        return {
            "topology_id": self.topology_id,
            "segment_ids": list(self.segment_ids),
            "connections": [list(edge) for edge in self.connections],
        }


@dataclass(frozen=True, slots=True)
class SupplyLossAssignment:
    """One localized supply-loss assignment or one matched negative control."""

    assignment_id: str
    pair_id: str
    role: AssignmentRole
    corridor: tuple[str, ...]
    capacity_loss_fraction: float
    onset: float
    impairment_end: float
    recovery_end: float
    pairing_context: PairingContext

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "assignment_id", _nonempty_text(self.assignment_id, name="assignment_id")
        )
        object.__setattr__(self, "pair_id", _nonempty_text(self.pair_id, name="pair_id"))
        if not isinstance(self.role, AssignmentRole):
            raise TypeError("role must be an AssignmentRole")
        if not isinstance(self.corridor, tuple) or not self.corridor:
            raise ValueError("corridor must be a non-empty tuple")
        corridor = tuple(_nonempty_text(item, name="corridor segment") for item in self.corridor)
        if len(set(corridor)) != len(corridor):
            raise ValueError("corridor must be a simple path without repeated segments")
        loss = _finite(self.capacity_loss_fraction, name="capacity_loss_fraction")
        if loss <= 0.0 or loss > 1.0:
            raise ValueError("capacity_loss_fraction must be in (0, 1]")
        onset = _finite(self.onset, name="onset")
        impairment_end = _finite(self.impairment_end, name="impairment_end")
        recovery_end = _finite(self.recovery_end, name="recovery_end")
        if onset < 0.0:
            raise ValueError("onset must be non-negative")
        if not onset < impairment_end <= recovery_end:
            raise ValueError("times must satisfy onset < impairment_end <= recovery_end")
        if not isinstance(self.pairing_context, PairingContext):
            raise TypeError("pairing_context must be a PairingContext")

        object.__setattr__(self, "corridor", corridor)
        object.__setattr__(self, "capacity_loss_fraction", loss)
        object.__setattr__(self, "onset", onset)
        object.__setattr__(self, "impairment_end", impairment_end)
        object.__setattr__(self, "recovery_end", recovery_end)

    @property
    def supply_loss_assigned(self) -> bool:
        return self.role.supply_loss_assigned

    @property
    def reduced_capacity_multiplier(self) -> float:
        return 1.0 - self.capacity_loss_fraction

    @property
    def impairment_duration(self) -> float:
        return self.impairment_end - self.onset

    @property
    def recovery_duration(self) -> float:
        return self.recovery_end - self.impairment_end

    def capacity_multiplier_at(self, time: float) -> float:
        """Evaluate the assigned capacity profile at one simulation time."""

        time = _finite(time, name="time")
        if not self.supply_loss_assigned:
            return 1.0
        if time < self.onset:
            return 1.0
        if time < self.impairment_end:
            return self.reduced_capacity_multiplier
        if time < self.recovery_end:
            duration = self.recovery_duration
            if duration == 0.0:
                return 1.0
            fraction = (time - self.impairment_end) / duration
            return self.reduced_capacity_multiplier + fraction * self.capacity_loss_fraction
        return 1.0

    def to_interface_incidents(
        self, segment_to_interface: Mapping[str, int]
    ) -> tuple[InterfaceIncident, ...]:
        """Map an assigned corridor to existing CTM internal interfaces.

        The no-event control returns no restrictions.  This adapter does not
        modify demand, initial state, controls, behavior, or random streams.
        """

        if not isinstance(segment_to_interface, Mapping):
            raise TypeError("segment_to_interface must be a mapping")
        if not self.supply_loss_assigned:
            return ()
        missing = [segment for segment in self.corridor if segment not in segment_to_interface]
        if missing:
            raise KeyError(f"missing interface mapping for corridor segments: {missing!r}")
        interfaces: list[int] = []
        for segment in self.corridor:
            interface = segment_to_interface[segment]
            if isinstance(interface, bool) or not isinstance(interface, (int, np.integer)):
                raise TypeError("mapped interfaces must be integers")
            interfaces.append(int(interface))
        if len(set(interfaces)) != len(interfaces):
            raise ValueError("corridor segments must map to distinct interfaces")
        return tuple(
            incident_with_recovery(
                interface=interface,
                onset=self.onset,
                clearance=self.impairment_end,
                recovery_end=self.recovery_end,
                reduced_multiplier=self.reduced_capacity_multiplier,
                name=f"{self.assignment_id}:{segment}",
            )
            for segment, interface in zip(self.corridor, interfaces)
        )

    def as_dict(self) -> dict[str, object]:
        return {
            "assignment_id": self.assignment_id,
            "pair_id": self.pair_id,
            "role": self.role.value,
            "supply_loss_assigned": self.supply_loss_assigned,
            "corridor": list(self.corridor),
            "capacity_loss_fraction": self.capacity_loss_fraction,
            "reduced_capacity_multiplier": self.reduced_capacity_multiplier,
            "onset": self.onset,
            "impairment_end": self.impairment_end,
            "recovery_end": self.recovery_end,
            "impairment_duration": self.impairment_duration,
            "recovery_duration": self.recovery_duration,
            "pairing_context": self.pairing_context.as_dict(),
        }
