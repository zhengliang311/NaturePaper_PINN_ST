"""Exact vehicle-identity ledger for fail-closed SUMO run accounting.

The active fields contain vehicles physically represented on the road network.
The teleport-buffer fields separately contain vehicles temporarily held by
SUMO's teleport mechanism.  Their union is the registered live set.  A
teleport is a diagnostic transition between these sets, never an arrival,
removal, or unexplained disappearance.
"""

from __future__ import annotations

from dataclasses import dataclass

from .model import (
    SimulationClock,
    StepKey,
    _identifier_tuple,
    _strict_nonnegative_int,
    _strict_positive_int,
)


@dataclass(frozen=True, slots=True)
class SimulatorSafetyCounters:
    """Retained safety observations with independent explicit hard gates.

    emergency_braking_delta_count is the increment in SUMO's cumulative
    stats.safety.emergencyBraking counter.  Emergency-stop fields are
    separate last-step TraCI observations and may carry vehicle ids.
    Teleport start/end ids describe transfers into and out of the buffer.
    """

    collision_count: int = 0
    emergency_braking_delta_count: int = 0
    emergency_stop_count: int = 0
    teleport_count: int = 0
    collision_vehicle_ids: tuple[str, ...] = ()
    emergency_stop_vehicle_ids: tuple[str, ...] = ()
    teleported_vehicle_ids: tuple[str, ...] = ()
    teleport_ended_vehicle_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        collision_count = _strict_nonnegative_int(
            self.collision_count,
            name="collision_count",
        )
        emergency_braking_delta_count = _strict_nonnegative_int(
            self.emergency_braking_delta_count,
            name="emergency_braking_delta_count",
        )
        emergency_stop_count = _strict_nonnegative_int(
            self.emergency_stop_count,
            name="emergency_stop_count",
        )
        teleport_count = _strict_nonnegative_int(
            self.teleport_count,
            name="teleport_count",
        )
        collision_ids = _identifier_tuple(
            self.collision_vehicle_ids,
            name="collision_vehicle_ids",
            allow_empty=True,
        )
        emergency_stop_ids = _identifier_tuple(
            self.emergency_stop_vehicle_ids,
            name="emergency_stop_vehicle_ids",
            allow_empty=True,
        )
        teleported_ids = _identifier_tuple(
            self.teleported_vehicle_ids,
            name="teleported_vehicle_ids",
            allow_empty=True,
        )
        teleport_ended_ids = _identifier_tuple(
            self.teleport_ended_vehicle_ids,
            name="teleport_ended_vehicle_ids",
            allow_empty=True,
        )
        if collision_count == 0 and collision_ids:
            raise ValueError("collision_vehicle_ids require a nonzero collision_count")
        if emergency_stop_count == 0 and emergency_stop_ids:
            raise ValueError(
                "emergency_stop_vehicle_ids require a nonzero emergency_stop_count"
            )
        if teleport_count == 0 and teleported_ids:
            raise ValueError("teleported_vehicle_ids require a nonzero teleport_count")
        object.__setattr__(self, "collision_count", collision_count)
        object.__setattr__(
            self,
            "emergency_braking_delta_count",
            emergency_braking_delta_count,
        )
        object.__setattr__(self, "emergency_stop_count", emergency_stop_count)
        object.__setattr__(self, "teleport_count", teleport_count)
        object.__setattr__(self, "collision_vehicle_ids", collision_ids)
        object.__setattr__(
            self,
            "emergency_stop_vehicle_ids",
            emergency_stop_ids,
        )
        object.__setattr__(self, "teleported_vehicle_ids", teleported_ids)
        object.__setattr__(self, "teleport_ended_vehicle_ids", teleport_ended_ids)

    def assert_hard_gates(self) -> None:
        if self.collision_count != 0 or self.collision_vehicle_ids:
            raise ValueError(
                "collision hard gate failed: "
                f"count={self.collision_count}, vehicles={self.collision_vehicle_ids!r}"
            )
        if self.emergency_braking_delta_count != 0:
            raise ValueError(
                "emergency-braking hard gate failed: "
                f"delta={self.emergency_braking_delta_count}"
            )
        if self.emergency_stop_count != 0 or self.emergency_stop_vehicle_ids:
            raise ValueError(
                "emergency-stop hard gate failed: "
                f"count={self.emergency_stop_count}, "
                f"vehicles={self.emergency_stop_vehicle_ids!r}"
            )
        if (
            self.teleport_count != 0
            or self.teleported_vehicle_ids
            or self.teleport_ended_vehicle_ids
        ):
            raise ValueError(
                "teleport hard gate failed: "
                f"count={self.teleport_count}, starts={self.teleported_vehicle_ids!r}, "
                f"ends={self.teleport_ended_vehicle_ids!r}"
            )


def _rebuild_safety(value: object) -> SimulatorSafetyCounters:
    if type(value) is not SimulatorSafetyCounters:
        raise TypeError("safety must be an exact SimulatorSafetyCounters")
    try:
        return SimulatorSafetyCounters(
            collision_count=value.collision_count,
            emergency_braking_delta_count=value.emergency_braking_delta_count,
            emergency_stop_count=value.emergency_stop_count,
            teleport_count=value.teleport_count,
            collision_vehicle_ids=value.collision_vehicle_ids,
            emergency_stop_vehicle_ids=value.emergency_stop_vehicle_ids,
            teleported_vehicle_ids=value.teleported_vehicle_ids,
            teleport_ended_vehicle_ids=value.teleport_ended_vehicle_ids,
        )
    except AttributeError as exc:
        raise ValueError("malformed SimulatorSafetyCounters") from exc


def _rebuild_key(value: object) -> StepKey:
    if type(value) is not StepKey:
        raise TypeError("key must be an exact StepKey")
    try:
        return StepKey(step_index=value.step_index, time_ms=value.time_ms)
    except AttributeError as exc:
        raise ValueError("malformed StepKey") from exc


@dataclass(frozen=True, slots=True)
class VehicleStepRecord:
    """Vehicle sets across the interval beginning at key.

    A buffer entry must exactly match safety.teleported_vehicle_ids.  Buffer
    persistence and reinsertion are explicit boundary-to-boundary transitions.
    Buffer vehicles may terminate only with same-interval teleport-ended evidence.
    """

    key: StepKey
    active_before: tuple[str, ...]
    teleport_buffer_before: tuple[str, ...]
    departed: tuple[str, ...]
    arrived: tuple[str, ...]
    removed: tuple[str, ...]
    active_after: tuple[str, ...]
    teleport_buffer_after: tuple[str, ...]
    safety: SimulatorSafetyCounters = SimulatorSafetyCounters()

    def __post_init__(self) -> None:
        object.__setattr__(self, "key", _rebuild_key(self.key))
        object.__setattr__(self, "safety", _rebuild_safety(self.safety))
        for field_name in (
            "active_before",
            "teleport_buffer_before",
            "departed",
            "arrived",
            "removed",
            "active_after",
            "teleport_buffer_after",
        ):
            object.__setattr__(
                self,
                field_name,
                _identifier_tuple(
                    getattr(self, field_name),
                    name=field_name,
                    allow_empty=True,
                ),
            )

        active_before = set(self.active_before)
        buffer_before = set(self.teleport_buffer_before)
        departed = set(self.departed)
        arrived = set(self.arrived)
        removed = set(self.removed)
        active_after = set(self.active_after)
        buffer_after = set(self.teleport_buffer_after)
        if active_before.intersection(buffer_before):
            raise ValueError("active_before and teleport_buffer_before must be disjoint")
        if active_after.intersection(buffer_after):
            raise ValueError("active_after and teleport_buffer_after must be disjoint")

        registered_before = active_before.union(buffer_before)
        already_registered = registered_before.intersection(departed)
        if already_registered:
            raise ValueError(
                f"departed vehicles were already registered: {sorted(already_registered)!r}"
            )
        terminal_overlap = arrived.intersection(removed)
        if terminal_overlap:
            raise ValueError(
                "arrived and removed must be disjoint: "
                f"{sorted(terminal_overlap)!r}"
            )

        terminal = arrived.union(removed)
        still_buffered_terminal = buffer_after.intersection(terminal)
        if still_buffered_terminal:
            raise ValueError(
                "vehicles still in teleport_buffer_after must not terminate: "
                f"{sorted(still_buffered_terminal)!r}"
            )
        entered_buffer = buffer_after.difference(buffer_before)
        exited_buffer = buffer_before.difference(buffer_after)
        teleported_ids = set(self.safety.teleported_vehicle_ids)
        teleport_ended_ids = set(self.safety.teleport_ended_vehicle_ids)
        unended_buffer_terminal = buffer_before.intersection(terminal).difference(
            teleport_ended_ids
        )
        if unended_buffer_terminal:
            raise ValueError(
                "teleport-buffer vehicles require same-step teleport-ended evidence "
                f"before arrival/removal: {sorted(unended_buffer_terminal)!r}"
            )
        if entered_buffer != teleported_ids:
            raise ValueError(
                "new teleport_buffer entries must exactly equal "
                "safety.teleported_vehicle_ids"
            )
        if exited_buffer != teleport_ended_ids:
            raise ValueError(
                "teleport_buffer exits must exactly equal "
                "safety.teleport_ended_vehicle_ids"
            )

        registered_this_interval = registered_before.union(departed)
        ghost_terminal = terminal.difference(registered_this_interval)
        if ghost_terminal:
            raise ValueError(
                f"arrived/removed vehicles were never registered: {sorted(ghost_terminal)!r}"
            )
        registered_after = active_after.union(buffer_after)
        terminal_still_registered = terminal.intersection(registered_after)
        if terminal_still_registered:
            raise ValueError(
                "arrived/removed vehicles remain registered after the interval: "
                f"{sorted(terminal_still_registered)!r}"
            )
        expected_after = registered_this_interval.difference(arrived).difference(removed)
        if registered_after != expected_after:
            missing = sorted(expected_after.difference(registered_after))
            ghosts = sorted(registered_after.difference(expected_after))
            raise ValueError(
                "registered_after must equal (active_before union teleport_buffer_before "
                "union departed) minus arrived minus removed; "
                f"unregistered_disappearances={missing!r}, ghost_registered={ghosts!r}"
            )

    @property
    def registered_before(self) -> tuple[str, ...]:
        return tuple(sorted(set(self.active_before).union(self.teleport_buffer_before)))

    @property
    def registered_after(self) -> tuple[str, ...]:
        return tuple(sorted(set(self.active_after).union(self.teleport_buffer_after)))

    def assert_hard_gates(self) -> None:
        self.safety.assert_hard_gates()
        if self.teleport_buffer_before or self.teleport_buffer_after:
            raise ValueError("teleport-buffer hard gate failed: buffer must remain empty")


def _rebuild_step(value: object) -> VehicleStepRecord:
    if type(value) is not VehicleStepRecord:
        raise TypeError("every step must be an exact VehicleStepRecord")
    try:
        return VehicleStepRecord(
            key=value.key,
            active_before=value.active_before,
            teleport_buffer_before=value.teleport_buffer_before,
            departed=value.departed,
            arrived=value.arrived,
            removed=value.removed,
            active_after=value.active_after,
            teleport_buffer_after=value.teleport_buffer_after,
            safety=value.safety,
        )
    except AttributeError as exc:
        raise ValueError("malformed VehicleStepRecord") from exc


def _rebuild_clock(value: object) -> SimulationClock:
    if type(value) is not SimulationClock:
        raise TypeError("clock must be an exact SimulationClock")
    try:
        return SimulationClock(
            step_length_ms=value.step_length_ms,
            start_time_ms=value.start_time_ms,
        )
    except AttributeError as exc:
        raise ValueError("malformed SimulationClock") from exc


@dataclass(frozen=True, slots=True)
class VehicleLedger:
    """Run-level planned-vehicle partition and identity conservation proof.

    At each boundary the registered live set is the disjoint union of the
    on-network active set and the explicit teleport buffer.  The terminal
    active category in the planned partition is that same union.
    """

    clock: SimulationClock
    planned_vehicle_ids: tuple[str, ...]
    initial_active: tuple[str, ...]
    initial_teleport_buffer: tuple[str, ...]
    steps: tuple[VehicleStepRecord, ...]
    final_pending: tuple[str, ...]
    final_active: tuple[str, ...]
    final_teleport_buffer: tuple[str, ...]

    def __post_init__(self) -> None:
        clock = _rebuild_clock(self.clock)
        planned = _identifier_tuple(
            self.planned_vehicle_ids,
            name="planned_vehicle_ids",
            allow_empty=True,
        )
        initial_active = _identifier_tuple(
            self.initial_active,
            name="initial_active",
            allow_empty=True,
        )
        initial_buffer = _identifier_tuple(
            self.initial_teleport_buffer,
            name="initial_teleport_buffer",
            allow_empty=True,
        )
        pending = _identifier_tuple(
            self.final_pending,
            name="final_pending",
            allow_empty=True,
        )
        final_active = _identifier_tuple(
            self.final_active,
            name="final_active",
            allow_empty=True,
        )
        final_buffer = _identifier_tuple(
            self.final_teleport_buffer,
            name="final_teleport_buffer",
            allow_empty=True,
        )
        if not isinstance(self.steps, tuple):
            raise TypeError("steps must be a tuple")
        steps = tuple(_rebuild_step(step) for step in self.steps)
        if set(initial_active).intersection(initial_buffer):
            raise ValueError("initial active and teleport-buffer sets must be disjoint")
        if set(final_active).intersection(final_buffer):
            raise ValueError("final active and teleport-buffer sets must be disjoint")

        object.__setattr__(self, "clock", clock)
        object.__setattr__(self, "planned_vehicle_ids", planned)
        object.__setattr__(self, "initial_active", initial_active)
        object.__setattr__(self, "initial_teleport_buffer", initial_buffer)
        object.__setattr__(self, "steps", steps)
        object.__setattr__(self, "final_pending", pending)
        object.__setattr__(self, "final_active", final_active)
        object.__setattr__(self, "final_teleport_buffer", final_buffer)

        planned_set = set(planned)
        expected_active = set(initial_active)
        expected_buffer = set(initial_buffer)
        ever_registered = expected_active.union(expected_buffer)
        ever_arrived: set[str] = set()
        ever_removed: set[str] = set()
        previous_key: StepKey | None = None
        total_departed = 0
        total_arrived = 0
        total_removed = 0

        if ever_registered.difference(planned_set):
            raise ValueError(
                "initial active/teleport-buffer sets contain ids outside planned_vehicle_ids"
            )

        for step in steps:
            clock.assert_key(step.key)
            if previous_key is not None and step.key.step_index != previous_key.step_index + 1:
                raise ValueError("step_index must be exactly consecutive")
            lifecycle_ids = set(step.registered_before).union(
                step.departed,
                step.arrived,
                step.removed,
                step.registered_after,
                step.safety.collision_vehicle_ids,
                step.safety.emergency_stop_vehicle_ids,
                step.safety.teleported_vehicle_ids,
                step.safety.teleport_ended_vehicle_ids,
            )
            unknown = lifecycle_ids.difference(planned_set)
            if unknown:
                raise ValueError(
                    f"step contains ids outside planned_vehicle_ids: {sorted(unknown)!r}"
                )
            if set(step.active_before) != expected_active:
                raise ValueError(
                    "active_before does not match the preceding on-network active set"
                )
            if set(step.teleport_buffer_before) != expected_buffer:
                raise ValueError(
                    "teleport_buffer_before does not match the preceding buffer set"
                )

            departed = set(step.departed)
            arrived = set(step.arrived)
            removed = set(step.removed)
            repeated_departures = departed.intersection(ever_registered)
            if repeated_departures:
                raise ValueError(
                    f"vehicle ids departed more than once: {sorted(repeated_departures)!r}"
                )
            terminal = arrived.union(removed)
            repeated_terminal = terminal.intersection(ever_arrived.union(ever_removed))
            if repeated_terminal:
                raise ValueError(
                    f"vehicle ids terminated more than once: {sorted(repeated_terminal)!r}"
                )
            ever_registered.update(departed)
            ever_arrived.update(arrived)
            ever_removed.update(removed)
            expected_active = set(step.active_after)
            expected_buffer = set(step.teleport_buffer_after)
            total_departed += len(departed)
            total_arrived += len(arrived)
            total_removed += len(removed)
            previous_key = step.key

        if expected_active != set(final_active):
            raise ValueError("final_active does not match the final on-network active set")
        if expected_buffer != set(final_buffer):
            raise ValueError(
                "final_teleport_buffer does not match the final teleport-buffer set"
            )
        expected_final_live = ever_registered.difference(ever_arrived).difference(ever_removed)
        final_live = set(final_active).union(final_buffer)
        if final_live != expected_final_live:
            raise ValueError(
                "final live sets violate initial/departed/arrived/removed identity accounting"
            )
        initial_live_count = len(initial_active) + len(initial_buffer)
        final_live_count = len(final_active) + len(final_buffer)
        if (
            initial_live_count + total_departed - total_arrived - total_removed
            != final_live_count
        ):
            raise ValueError(
                "vehicle count identity initial + departed - arrived - removed = final failed"
            )

        pending_set = set(pending)
        expected_pending = planned_set.difference(ever_registered)
        if pending_set != expected_pending:
            raise ValueError("final_pending must equal planned vehicles never registered active")
        terminal_categories = (
            pending_set,
            ever_arrived,
            ever_removed,
            set(final_active),
            set(final_buffer),
        )
        for left_index, left in enumerate(terminal_categories):
            for right in terminal_categories[left_index + 1 :]:
                if left.intersection(right):
                    raise ValueError(
                        "pending, arrived, removed, on-network active, and teleport-buffer "
                        "terminal sets must partition planned"
                    )
        if set().union(*terminal_categories) != planned_set:
            raise ValueError(
                "planned must equal pending union arrived union removed union "
                "on-network active union teleport buffer"
            )

    @property
    def total_departed(self) -> int:
        return sum(len(step.departed) for step in self.steps)

    @property
    def total_arrived(self) -> int:
        return sum(len(step.arrived) for step in self.steps)

    @property
    def total_removed(self) -> int:
        return sum(len(step.removed) for step in self.steps)

    @property
    def arrived_vehicle_ids(self) -> tuple[str, ...]:
        return tuple(sorted({item for step in self.steps for item in step.arrived}))

    @property
    def removed_vehicle_ids(self) -> tuple[str, ...]:
        return tuple(sorted({item for step in self.steps for item in step.removed}))

    @property
    def final_registered_active(self) -> tuple[str, ...]:
        return tuple(sorted(set(self.final_active).union(self.final_teleport_buffer)))

    @property
    def primary_keys(self) -> tuple[tuple[int, int], ...]:
        return tuple(step.key.primary_key for step in self.steps)

    def assert_hard_gates(self) -> None:
        if self.initial_teleport_buffer or self.final_teleport_buffer:
            raise ValueError("teleport-buffer hard gate failed: boundary buffer must be empty")
        for step in self.steps:
            step.assert_hard_gates()

    def assert_completion_hard_gates(self, *, expected_step_count: int) -> None:
        """Apply T2 completion gates after the full failure record exists."""

        expected = _strict_positive_int(
            expected_step_count,
            name="expected_step_count",
        )
        self.assert_hard_gates()
        if len(self.steps) != expected:
            raise ValueError(
                "step-grid hard gate failed: "
                f"expected={expected}, observed={len(self.steps)}"
            )
        if self.steps[0].key.step_index != 0:
            raise ValueError("step-grid hard gate failed: first step_index must be zero")
        if self.steps[-1].key.step_index != expected - 1:
            raise ValueError("step-grid hard gate failed: final step_index is incomplete")
        if self.total_removed != 0:
            raise ValueError(
                f"removed-vehicle hard gate failed: total={self.total_removed}"
            )
        if self.final_pending:
            raise ValueError(
                f"final-pending hard gate failed: ids={self.final_pending!r}"
            )
        if self.final_active:
            raise ValueError(
                f"final-active hard gate failed: ids={self.final_active!r}"
            )
        if self.final_teleport_buffer:
            raise ValueError(
                "final teleport-buffer hard gate failed: "
                f"ids={self.final_teleport_buffer!r}"
            )
