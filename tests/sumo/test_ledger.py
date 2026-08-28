from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from cascade_pinn.sumo import (
    SimulationClock,
    SimulatorSafetyCounters,
    StepKey,
    VehicleLedger,
    VehicleStepRecord,
)


CLOCK = SimulationClock(step_length_ms=1000)


class TextSubclass(str):
    pass


class SafetyCountersSubclass(SimulatorSafetyCounters):
    pass


class VehicleStepSubclass(VehicleStepRecord):
    pass


def _step(
    index: int,
    *,
    time_ms: int | None = None,
    before: tuple[str, ...],
    buffer_before: tuple[str, ...] = (),
    departed: tuple[str, ...] = (),
    arrived: tuple[str, ...] = (),
    removed: tuple[str, ...] = (),
    after: tuple[str, ...],
    buffer_after: tuple[str, ...] = (),
    safety: SimulatorSafetyCounters = SimulatorSafetyCounters(),
) -> VehicleStepRecord:
    return VehicleStepRecord(
        key=StepKey(index, index * 1000 if time_ms is None else time_ms),
        active_before=before,
        teleport_buffer_before=buffer_before,
        departed=departed,
        arrived=arrived,
        removed=removed,
        active_after=after,
        teleport_buffer_after=buffer_after,
        safety=safety,
    )


def _ledger(
    *,
    planned: tuple[str, ...],
    initial: tuple[str, ...],
    steps: tuple[VehicleStepRecord, ...],
    pending: tuple[str, ...],
    final: tuple[str, ...],
    initial_buffer: tuple[str, ...] = (),
    final_buffer: tuple[str, ...] = (),
    clock: SimulationClock = CLOCK,
) -> VehicleLedger:
    return VehicleLedger(
        clock=clock,
        planned_vehicle_ids=planned,
        initial_active=initial,
        initial_teleport_buffer=initial_buffer,
        steps=steps,
        final_pending=pending,
        final_active=final,
        final_teleport_buffer=final_buffer,
    )


def test_valid_vehicle_ledger_proves_clock_step_run_and_terminal_identities() -> None:
    first = _step(
        0,
        before=("v0",),
        departed=("v1",),
        after=("v1", "v0"),
    )
    second = _step(
        1,
        before=("v0", "v1"),
        departed=("v2",),
        arrived=("v0",),
        removed=("v1",),
        after=("v2",),
    )
    ledger = _ledger(
        planned=("v0", "v1", "v2", "v3"),
        initial=("v0",),
        steps=(first, second),
        pending=("v3",),
        final=("v2",),
    )

    assert first.active_after == ("v0", "v1")
    assert first.registered_after == ("v0", "v1")
    assert ledger.total_departed == 2
    assert ledger.total_arrived == 1
    assert ledger.total_removed == 1
    assert ledger.arrived_vehicle_ids == ("v0",)
    assert ledger.removed_vehicle_ids == ("v1",)
    assert ledger.final_registered_active == ("v2",)
    assert ledger.primary_keys == ((0, 0), (1, 1000))
    ledger.assert_hard_gates()
    with pytest.raises(FrozenInstanceError):
        ledger.steps[0].safety.teleport_count = 1  # type: ignore[misc]


def test_same_step_departure_and_arrival_is_valid_last_step_semantics() -> None:
    step = _step(
        0,
        before=(),
        departed=("short_trip",),
        arrived=("short_trip",),
        after=(),
    )
    ledger = _ledger(
        planned=("short_trip",),
        initial=(),
        steps=(step,),
        pending=(),
        final=(),
    )

    assert ledger.total_departed == 1
    assert ledger.total_arrived == 1


def test_empty_ledger_partitions_planned_pending_active_and_buffer() -> None:
    ledger = _ledger(
        planned=("active", "buffered", "pending"),
        initial=("active",),
        initial_buffer=("buffered",),
        steps=(),
        pending=("pending",),
        final=("active",),
        final_buffer=("buffered",),
    )

    assert ledger.total_departed == 0
    assert ledger.final_registered_active == ("active", "buffered")


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"after": ("v0", "ghost")}, "ghost_registered"),
        ({"after": ()}, "unregistered_disappearances"),
        ({"arrived": ("ghost",), "after": ("v0",)}, "never registered"),
        ({"removed": ("ghost",), "after": ("v0",)}, "never registered"),
        ({"departed": ("v0",), "after": ("v0",)}, "already registered"),
        (
            {"arrived": ("v0",), "removed": ("v0",), "after": ()},
            "must be disjoint",
        ),
        ({"arrived": ("v0",), "after": ("v0",)}, "remain registered"),
        ({"removed": ("v0",), "after": ("v0",)}, "remain registered"),
    ],
)
def test_step_rejects_ghosts_disappearances_and_invalid_terminal_overlap(
    overrides: dict[str, tuple[str, ...]], message: str
) -> None:
    values = {
        "before": ("v0",),
        "departed": (),
        "arrived": (),
        "removed": (),
        "after": ("v0",),
    }
    values.update(overrides)
    with pytest.raises(ValueError, match=message):
        _step(0, **values)


@pytest.mark.parametrize(
    "field",
    ["before", "buffer_before", "departed", "arrived", "removed", "after", "buffer_after"],
)
def test_step_rejects_duplicate_vehicle_ids(field: str) -> None:
    values = {
        "before": (),
        "buffer_before": (),
        "departed": (),
        "arrived": (),
        "removed": (),
        "after": (),
        "buffer_after": (),
    }
    values[field] = ("v", "v")
    with pytest.raises(ValueError, match="duplicate"):
        _step(0, **values)


def test_teleport_start_persistence_and_reinsertion_are_explicit_and_conservative() -> None:
    teleport = SimulatorSafetyCounters(
        teleport_count=1,
        teleported_vehicle_ids=("v0",),
    )
    start = _step(
        0,
        before=("v0",),
        after=(),
        buffer_after=("v0",),
        safety=teleport,
    )
    persist = _step(
        1,
        before=(),
        buffer_before=("v0",),
        after=(),
        buffer_after=("v0",),
    )
    reinsert = _step(
        2,
        before=(),
        buffer_before=("v0",),
        after=("v0",),
        safety=SimulatorSafetyCounters(teleport_ended_vehicle_ids=("v0",)),
    )
    ledger = _ledger(
        planned=("v0",),
        initial=("v0",),
        steps=(start, persist, reinsert),
        pending=(),
        final=("v0",),
    )

    assert start.registered_before == ("v0",)
    assert start.registered_after == ("v0",)
    assert persist.registered_after == ("v0",)
    assert reinsert.registered_after == ("v0",)
    assert ledger.total_arrived == 0
    assert ledger.total_removed == 0
    with pytest.raises(ValueError, match="teleport hard gate"):
        ledger.assert_hard_gates()


@pytest.mark.parametrize("terminal_field", ["arrived", "removed"])
def test_teleport_entry_cannot_be_misclassified_as_terminal(terminal_field: str) -> None:
    safety = SimulatorSafetyCounters(
        teleport_count=1,
        teleported_vehicle_ids=("v0",),
    )
    values = {
        "before": ("v0",),
        "arrived": (),
        "removed": (),
        "after": (),
        "buffer_after": ("v0",),
        "safety": safety,
    }
    values[terminal_field] = ("v0",)

    with pytest.raises(ValueError, match="must not terminate"):
        _step(0, **values)


@pytest.mark.parametrize("terminal_field", ["arrived", "removed"])
def test_buffer_vehicle_terminal_without_same_step_end_evidence_is_rejected(
    terminal_field: str,
) -> None:
    values = {
        "before": (),
        "buffer_before": ("v0",),
        "arrived": (),
        "removed": (),
        "after": (),
    }
    values[terminal_field] = ("v0",)

    with pytest.raises(ValueError, match="same-step teleport-ended evidence"):
        _step(0, **values)


@pytest.mark.parametrize("terminal_field", ["arrived", "removed"])
def test_buffer_vehicle_may_end_and_terminate_in_same_step_with_exact_evidence(
    terminal_field: str,
) -> None:
    safety = SimulatorSafetyCounters(teleport_ended_vehicle_ids=("v0",))
    values = {
        "before": (),
        "buffer_before": ("v0",),
        "arrived": (),
        "removed": (),
        "after": (),
        "safety": safety,
    }
    values[terminal_field] = ("v0",)
    step = _step(0, **values)
    ledger = _ledger(
        planned=("v0",),
        initial=(),
        initial_buffer=("v0",),
        steps=(step,),
        pending=(),
        final=(),
    )

    assert ledger.total_arrived == int(terminal_field == "arrived")
    assert ledger.total_removed == int(terminal_field == "removed")
    assert ledger.final_registered_active == ()
    with pytest.raises(ValueError, match="hard gate"):
        ledger.assert_hard_gates()


def test_teleport_transition_cannot_disappear_or_enter_without_matching_id_evidence() -> None:
    safety = SimulatorSafetyCounters(
        teleport_count=1,
        teleported_vehicle_ids=("v0",),
    )
    with pytest.raises(ValueError, match="exactly equal"):
        _step(0, before=("v0",), after=(), safety=safety)
    with pytest.raises(ValueError, match="exactly equal"):
        _step(
            0,
            before=("v0",),
            after=(),
            buffer_after=("v0",),
            safety=SimulatorSafetyCounters(teleport_count=1),
        )


def test_teleport_buffer_exit_requires_matching_end_evidence_and_reinsertion() -> None:
    with pytest.raises(ValueError, match="exits must exactly equal"):
        _step(
            0,
            before=(),
            buffer_before=("v0",),
            after=("v0",),
        )

    end_without_exit = SimulatorSafetyCounters(
        teleport_ended_vehicle_ids=("v0",),
    )
    with pytest.raises(ValueError, match="exits must exactly equal"):
        _step(
            0,
            before=("v0",),
            after=("v0",),
            safety=end_without_exit,
        )


def test_active_and_teleport_buffer_are_disjoint_at_each_boundary() -> None:
    with pytest.raises(ValueError, match="before must be disjoint"):
        _step(
            0,
            before=("v0",),
            buffer_before=("v0",),
            after=("v0",),
        )
    safety = SimulatorSafetyCounters(
        teleport_count=1,
        teleported_vehicle_ids=("v0",),
    )
    with pytest.raises(ValueError, match="after must be disjoint"):
        _step(
            0,
            before=("v0",),
            after=("v0",),
            buffer_after=("v0",),
            safety=safety,
        )


def test_nonzero_safety_observations_are_retained_until_explicit_hard_gate() -> None:
    collision = SimulatorSafetyCounters(
        collision_count=1,
        collision_vehicle_ids=("v0", "v1"),
    )
    teleport_without_ids = SimulatorSafetyCounters(teleport_count=1)
    step = _step(
        0,
        before=("v0",),
        after=("v0",),
        safety=teleport_without_ids,
    )
    ledger = _ledger(
        planned=("v0",),
        initial=("v0",),
        steps=(step,),
        pending=(),
        final=("v0",),
    )

    assert collision.collision_count == 1
    assert teleport_without_ids.teleported_vehicle_ids == ()
    assert ledger.steps[0].safety.teleport_count == 1
    with pytest.raises(ValueError, match="collision hard gate"):
        collision.assert_hard_gates()
    with pytest.raises(ValueError, match="teleport hard gate"):
        ledger.assert_hard_gates()


def test_emergency_braking_delta_is_separate_retained_evidence() -> None:
    braking = SimulatorSafetyCounters(emergency_braking_delta_count=1)
    step = _step(0, before=("v0",), after=("v0",), safety=braking)
    ledger = _ledger(
        planned=("v0",),
        initial=("v0",),
        steps=(step,),
        pending=(),
        final=("v0",),
    )

    assert ledger.steps[0].safety.emergency_braking_delta_count == 1
    assert ledger.steps[0].safety.emergency_stop_vehicle_ids == ()
    with pytest.raises(ValueError, match="emergency-braking hard gate"):
        ledger.assert_hard_gates()


def test_emergency_stop_evidence_is_retained_until_independent_hard_gate() -> None:
    emergency = SimulatorSafetyCounters(
        emergency_stop_count=1,
        emergency_stop_vehicle_ids=("v0",),
    )
    step = _step(0, before=("v0",), after=("v0",), safety=emergency)
    ledger = _ledger(
        planned=("v0",),
        initial=("v0",),
        steps=(step,),
        pending=(),
        final=("v0",),
    )

    assert ledger.steps[0].safety.emergency_stop_count == 1
    assert ledger.steps[0].safety.emergency_stop_vehicle_ids == ("v0",)
    with pytest.raises(ValueError, match="emergency-stop hard gate"):
        ledger.assert_hard_gates()


@pytest.mark.parametrize(
    "field",
    [
        "collision_count",
        "emergency_braking_delta_count",
        "emergency_stop_count",
        "teleport_count",
    ],
)
@pytest.mark.parametrize("value", [True, -1, 0.5, float("nan"), float("inf")])
def test_safety_counts_reject_boolean_negative_noninteger_or_nonfinite(
    field: str,
    value: object,
) -> None:
    with pytest.raises((TypeError, ValueError)):
        SimulatorSafetyCounters(**{field: value})  # type: ignore[arg-type]


def test_safety_ids_require_nonzero_count_and_are_unique() -> None:
    with pytest.raises(ValueError, match="nonzero"):
        SimulatorSafetyCounters(collision_vehicle_ids=("v0",))
    with pytest.raises(ValueError, match="nonzero"):
        SimulatorSafetyCounters(emergency_stop_vehicle_ids=("v0",))
    with pytest.raises(ValueError, match="duplicate"):
        SimulatorSafetyCounters(
            emergency_stop_count=1,
            emergency_stop_vehicle_ids=("v0", "v0"),
        )
    with pytest.raises(ValueError, match="duplicate"):
        SimulatorSafetyCounters(
            teleport_count=1,
            teleported_vehicle_ids=("v0", "v0"),
        )
    with pytest.raises(ValueError, match="duplicate"):
        SimulatorSafetyCounters(teleport_ended_vehicle_ids=("v0", "v0"))


def test_ledger_calls_clock_assert_key_for_every_step() -> None:
    clock = SimulationClock(step_length_ms=500, start_time_ms=500)
    first = _step(0, time_ms=500, before=(), after=())
    bad_second = _step(1, time_ms=999999, before=(), after=())

    with pytest.raises(ValueError, match="inconsistent"):
        _ledger(
            clock=clock,
            planned=(),
            initial=(),
            steps=(first, bad_second),
            pending=(),
            final=(),
        )


def test_ledger_rejects_missing_step_index_even_when_clock_keys_are_valid() -> None:
    first = _step(2, before=(), after=())
    missing = _step(4, before=(), after=())
    with pytest.raises(ValueError, match="consecutive"):
        _ledger(
            planned=(),
            initial=(),
            steps=(first, missing),
            pending=(),
            final=(),
        )


def test_every_lifecycle_safety_and_buffer_id_must_be_planned() -> None:
    unplanned_departure = _step(0, before=(), departed=("ghost",), after=("ghost",))
    with pytest.raises(ValueError, match="outside planned"):
        _ledger(
            planned=(),
            initial=(),
            steps=(unplanned_departure,),
            pending=(),
            final=("ghost",),
        )

    safety = SimulatorSafetyCounters(
        collision_count=1,
        collision_vehicle_ids=("unplanned",),
    )
    diagnostic = _step(0, before=(), after=(), safety=safety)
    with pytest.raises(ValueError, match="outside planned"):
        _ledger(
            planned=(),
            initial=(),
            steps=(diagnostic,),
            pending=(),
            final=(),
        )

    emergency = SimulatorSafetyCounters(
        emergency_stop_count=1,
        emergency_stop_vehicle_ids=("unplanned",),
    )
    emergency_diagnostic = _step(0, before=(), after=(), safety=emergency)
    with pytest.raises(ValueError, match="outside planned"):
        _ledger(
            planned=(),
            initial=(),
            steps=(emergency_diagnostic,),
            pending=(),
            final=(),
        )

    with pytest.raises(ValueError, match="outside planned"):
        _ledger(
            planned=(),
            initial=(),
            initial_buffer=("unplanned",),
            steps=(),
            pending=(),
            final=(),
            final_buffer=("unplanned",),
        )


def test_terminal_partition_and_buffer_declarations_are_exact() -> None:
    with pytest.raises(ValueError, match="final_pending"):
        _ledger(
            planned=("pending",),
            initial=(),
            steps=(),
            pending=(),
            final=(),
        )
    with pytest.raises(ValueError, match="final_teleport_buffer"):
        _ledger(
            planned=("buffered",),
            initial=(),
            initial_buffer=("buffered",),
            steps=(),
            pending=(),
            final=(),
            final_buffer=(),
        )
    with pytest.raises(ValueError, match="final active"):
        _ledger(
            planned=("v0",),
            initial=("v0",),
            steps=(),
            pending=(),
            final=("v0",),
            final_buffer=("v0",),
        )


def test_vehicle_id_cannot_depart_twice_across_run() -> None:
    first = _step(0, before=(), departed=("v",), after=("v",))
    second = _step(1, before=("v",), arrived=("v",), after=())
    third = _step(2, before=(), departed=("v",), after=("v",))

    with pytest.raises(ValueError, match="departed more than once"):
        _ledger(
            planned=("v",),
            initial=(),
            steps=(first, second, third),
            pending=(),
            final=("v",),
        )


def test_step_rejects_safety_subclass_and_deeply_revalidates_forged_safety() -> None:
    with pytest.raises(TypeError, match="exact SimulatorSafetyCounters"):
        _step(0, before=(), after=(), safety=SafetyCountersSubclass())

    forged = object.__new__(SimulatorSafetyCounters)
    object.__setattr__(forged, "collision_count", 0)
    object.__setattr__(forged, "emergency_braking_delta_count", 0)
    object.__setattr__(forged, "emergency_stop_count", True)
    object.__setattr__(forged, "teleport_count", 0)
    object.__setattr__(forged, "collision_vehicle_ids", ())
    object.__setattr__(forged, "emergency_stop_vehicle_ids", ())
    object.__setattr__(forged, "teleported_vehicle_ids", ())
    object.__setattr__(forged, "teleport_ended_vehicle_ids", ())
    with pytest.raises(TypeError, match="emergency_stop_count"):
        _step(0, before=(), after=(), safety=forged)


def test_outer_ledger_rejects_step_subclass_and_revalidates_forged_exact_step() -> None:
    subclass = VehicleStepSubclass(
        key=StepKey(0, 0),
        active_before=(),
        teleport_buffer_before=(),
        departed=(),
        arrived=(),
        removed=(),
        active_after=(),
        teleport_buffer_after=(),
    )
    with pytest.raises(TypeError, match="exact VehicleStepRecord"):
        _ledger(
            planned=(),
            initial=(),
            steps=(subclass,),
            pending=(),
            final=(),
        )

    forged = object.__new__(VehicleStepRecord)
    object.__setattr__(forged, "key", StepKey(0, 0))
    object.__setattr__(forged, "active_before", ())
    object.__setattr__(forged, "teleport_buffer_before", ())
    object.__setattr__(forged, "departed", ())
    object.__setattr__(forged, "arrived", ())
    object.__setattr__(forged, "removed", ())
    object.__setattr__(forged, "active_after", ("ghost",))
    object.__setattr__(forged, "teleport_buffer_after", ())
    object.__setattr__(forged, "safety", SimulatorSafetyCounters())
    with pytest.raises(ValueError, match="ghost_registered"):
        _ledger(
            planned=("ghost",),
            initial=(),
            steps=(forged,),
            pending=(),
            final=("ghost",),
        )


@pytest.mark.parametrize(
    "bad_id",
    ["", " ", "with space", "tab\tid", "nul\x00id", 1, True],
)
def test_vehicle_ids_reject_empty_whitespace_control_or_nonstr_values(
    bad_id: object,
) -> None:
    with pytest.raises(ValueError):
        _ledger(
            planned=(bad_id,),  # type: ignore[arg-type]
            initial=(),
            steps=(),
            pending=(bad_id,),  # type: ignore[arg-type]
            final=(),
        )


def test_vehicle_ids_reject_str_subclass() -> None:
    bad = TextSubclass("vehicle")
    with pytest.raises(ValueError, match="exact str"):
        _ledger(
            planned=(bad,),
            initial=(),
            steps=(),
            pending=(bad,),
            final=(),
        )

def test_preexisting_or_persistent_teleport_buffer_fails_explicit_hard_gate() -> None:
    ledger = _ledger(
        planned=("buffered",),
        initial=(),
        initial_buffer=("buffered",),
        steps=(),
        pending=(),
        final=(),
        final_buffer=("buffered",),
    )
    persistent = _step(
        0,
        before=(),
        buffer_before=("buffered",),
        after=(),
        buffer_after=("buffered",),
    )

    with pytest.raises(ValueError, match="teleport-buffer hard gate"):
        ledger.assert_hard_gates()
    with pytest.raises(ValueError, match="teleport-buffer hard gate"):
        persistent.assert_hard_gates()


def _one_step_completed_ledger() -> VehicleLedger:
    step = _step(
        0,
        before=(),
        departed=("v0",),
        arrived=("v0",),
        after=(),
    )
    return _ledger(
        planned=("v0",),
        initial=(),
        steps=(step,),
        pending=(),
        final=(),
    )


def test_completion_hard_gates_accept_exact_complete_grid() -> None:
    ledger = _one_step_completed_ledger()
    ledger.assert_completion_hard_gates(expected_step_count=1)


def test_completion_hard_gates_reject_wrong_count_or_nonzero_first_index() -> None:
    ledger = _one_step_completed_ledger()
    with pytest.raises(ValueError, match="expected=2"):
        ledger.assert_completion_hard_gates(expected_step_count=2)
    with pytest.raises(TypeError, match="not a boolean"):
        ledger.assert_completion_hard_gates(expected_step_count=True)

    late_step = _step(
        2,
        before=(),
        departed=("v0",),
        arrived=("v0",),
        after=(),
    )
    late = _ledger(
        planned=("v0",),
        initial=(),
        steps=(late_step,),
        pending=(),
        final=(),
    )
    with pytest.raises(ValueError, match="first step_index"):
        late.assert_completion_hard_gates(expected_step_count=1)


def test_completion_hard_gates_retain_then_reject_removed_pending_or_active() -> None:
    removed_step = _step(
        0,
        before=(),
        departed=("removed",),
        removed=("removed",),
        after=(),
    )
    removed = _ledger(
        planned=("removed",),
        initial=(),
        steps=(removed_step,),
        pending=(),
        final=(),
    )
    assert removed.total_removed == 1
    with pytest.raises(ValueError, match="removed-vehicle hard gate"):
        removed.assert_completion_hard_gates(expected_step_count=1)

    arrived_step = _step(
        0,
        before=(),
        departed=("arrived",),
        arrived=("arrived",),
        after=(),
    )
    pending = _ledger(
        planned=("arrived", "pending"),
        initial=(),
        steps=(arrived_step,),
        pending=("pending",),
        final=(),
    )
    with pytest.raises(ValueError, match="final-pending hard gate"):
        pending.assert_completion_hard_gates(expected_step_count=1)

    active_step = _step(
        0,
        before=(),
        departed=("active",),
        after=("active",),
    )
    active = _ledger(
        planned=("active",),
        initial=(),
        steps=(active_step,),
        pending=(),
        final=("active",),
    )
    with pytest.raises(ValueError, match="final-active hard gate"):
        active.assert_completion_hard_gates(expected_step_count=1)
