from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

import cascade_pinn.sumo as sumo
from cascade_pinn.sumo import SimulationClock, StepKey


class StepKeySubclass(StepKey):
    pass


def test_step_key_is_left_closed_interval_start_and_derives_seconds() -> None:
    key = StepKey(step_index=3, time_ms=1250)

    assert key.primary_key == (3, 1250)
    assert key.interval_start_ms == 1250
    assert key.time_seconds == 1.25
    assert "left-closed start" in (StepKey.__doc__ or "")
    with pytest.raises(FrozenInstanceError):
        key.time_ms = 2000  # type: ignore[misc]


@pytest.mark.parametrize("value", [True, False, 1.0, float("nan"), float("inf"), "1"])
def test_step_key_rejects_boolean_noninteger_and_nonfinite_values(value: object) -> None:
    with pytest.raises(TypeError):
        StepKey(step_index=value, time_ms=0)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        StepKey(step_index=0, time_ms=value)  # type: ignore[arg-type]


def test_step_key_rejects_negative_and_out_of_range_values() -> None:
    with pytest.raises(ValueError):
        StepKey(step_index=-1, time_ms=0)
    with pytest.raises(ValueError):
        StepKey(step_index=0, time_ms=2**63)


def test_clock_constructs_and_checks_exact_keys() -> None:
    clock = SimulationClock(step_length_ms=500, start_time_ms=1000)

    assert clock.key(4) == StepKey(step_index=4, time_ms=3000)
    clock.assert_key(StepKey(step_index=4, time_ms=3000))
    with pytest.raises(ValueError, match="inconsistent"):
        clock.assert_key(StepKey(step_index=4, time_ms=3001))
    with pytest.raises(TypeError, match="exact StepKey"):
        clock.assert_key(StepKeySubclass(step_index=4, time_ms=3000))


def test_clock_revalidates_a_forged_exact_step_key() -> None:
    forged = object.__new__(StepKey)
    object.__setattr__(forged, "step_index", True)
    object.__setattr__(forged, "time_ms", 0)

    with pytest.raises(TypeError, match="step_index"):
        SimulationClock(step_length_ms=500).assert_key(forged)


@pytest.mark.parametrize("value", [True, 0, -1, 0.5, float("inf")])
def test_clock_rejects_invalid_step_lengths(value: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        SimulationClock(step_length_ms=value)  # type: ignore[arg-type]


def test_clock_detects_millisecond_overflow() -> None:
    clock = SimulationClock(step_length_ms=2**62)
    with pytest.raises(OverflowError):
        clock.key(3)

def test_public_sumo_core_api_is_explicit_and_resolvable() -> None:
    expected = {
        "ControlledLink",
        "EntityIdMap",
        "EntityKind",
        "IdBinding",
        "MappingMode",
        "RoadNetworkMapping",
        "SimulationClock",
        "SimulatorSafetyCounters",
        "StepKey",
        "TlsControlledLinkGroup",
        "TlsMovementBinding",
        "TlsMovementMap",
        "TlsMovementRef",
        "VehicleLedger",
        "VehicleStepRecord",
    }

    assert set(sumo.__all__) == expected
    assert all(getattr(sumo, name) is not None for name in expected)
