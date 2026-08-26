from __future__ import annotations

import copy
from dataclasses import asdict, replace

import numpy as np
import pytest

from cascade_pinn.physics.signals import (
    SignalControllerState,
    SignalConfiguration,
    SignalPhase,
    SignalStepResult,
    _grid_time_interval,
    compose_capacity_factors,
)


def _configuration(*, yellow_factor: float = 0.25) -> SignalConfiguration:
    return SignalConfiguration(
        movements=("north_through", "south_through", "east_through"),
        phases=(
            SignalPhase("NS", ("north_through", "south_through")),
            SignalPhase("E", ("east_through",)),
        ),
        conflicts=(
            ("north_through", "east_through"),
            ("south_through", "east_through"),
        ),
        dt=1.0,
        minimum_green=2.0,
        yellow=2.0,
        all_red=1.0,
        yellow_factor=yellow_factor,
    )


def test_golden_green_yellow_all_red_timeline_is_left_closed() -> None:
    state = _configuration().initial_state("NS")
    requests = ["E", None, None, None, None, None]
    results = []
    for request in requests:
        result = state.step(request)
        results.append(result)
        state = result.next_state

    assert [result.mode for result in results] == [
        "GREEN",
        "GREEN",
        "YELLOW",
        "YELLOW",
        "ALL_RED",
        "GREEN",
    ]
    np.testing.assert_allclose(results[0].movement_factors, [1.0, 1.0, 0.0])
    np.testing.assert_allclose(results[2].movement_factors, [0.25, 0.25, 0.0])
    np.testing.assert_allclose(results[4].movement_factors, [0.0, 0.0, 0.0])
    np.testing.assert_allclose(results[5].movement_factors, [0.0, 0.0, 1.0])
    assert [(item.time_start, item.time_end) for item in results] == [
        (0.0, 1.0),
        (1.0, 2.0),
        (2.0, 3.0),
        (3.0, 4.0),
        (4.0, 5.0),
        (5.0, 6.0),
    ]


def test_first_pending_request_cannot_be_rewritten() -> None:
    config = SignalConfiguration(
        movements=("a", "b", "c"),
        phases=(
            SignalPhase("A", ("a",)),
            SignalPhase("B", ("b",)),
            SignalPhase("C", ("c",)),
        ),
        conflicts=(("a", "b"), ("a", "c"), ("b", "c")),
        dt=1.0,
        minimum_green=2.0,
        yellow=1.0,
        all_red=1.0,
    )
    state = config.initial_state("A")
    state = state.step("B").next_state
    state = state.step("C").next_state
    assert state.pending_phase == "B"
    yellow = state.step("C")
    assert yellow.mode == "YELLOW"
    assert yellow.target_phase == "B"
    state = yellow.next_state.step().next_state
    assert state.mode == "GREEN"
    assert state.active_phase == "B"


def test_no_interval_grants_capacity_to_conflicting_movements() -> None:
    config = _configuration(yellow_factor=1.0)
    conflicts = [
        (config.movements.index(left), config.movements.index(right))
        for left, right in config.conflicts
    ]
    state = config.initial_state("NS")
    for step in range(30):
        request = "E" if step in {0, 12, 24} else "NS" if step == 6 else None
        result = state.step(request)
        for left, right in conflicts:
            assert not (
                result.movement_factors[left] > 0.0
                and result.movement_factors[right] > 0.0
            )
        state = result.next_state


def test_incident_and_signal_factors_multiply_and_are_immutable() -> None:
    result = compose_capacity_factors([1.0, 0.25, 0.0], [0.5, 0.4, 1.0])
    np.testing.assert_allclose(result, [0.5, 0.1, 0.0])
    with pytest.raises(ValueError, match="read-only"):
        result[0] = 0.0


def test_conflicting_phase_and_invalid_graph_fail_closed() -> None:
    with pytest.raises(ValueError, match="contains conflicting"):
        SignalConfiguration(
            movements=("a", "b"),
            phases=(SignalPhase("unsafe", ("a", "b")),),
            conflicts=(("a", "b"),),
            dt=1.0,
            minimum_green=1.0,
            yellow=1.0,
            all_red=1.0,
        )
    with pytest.raises(ValueError, match="irreflexive"):
        SignalConfiguration(
            movements=("a",),
            phases=(SignalPhase("A", ("a",)),),
            conflicts=(("a", "a"),),
            dt=1.0,
            minimum_green=1.0,
            yellow=1.0,
            all_red=1.0,
        )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("dt", True, "not boolean"),
        ("minimum_green", 0.0, "strictly positive"),
        ("yellow", 1.5, "integer multiple"),
        ("all_red", -1.0, "strictly positive"),
        ("yellow_factor", 1.01, "in \\[0, 1\\]"),
    ],
)
def test_invalid_timing_contracts_fail_closed(
    field: str, value: object, message: str
) -> None:
    kwargs = {
        "movements": ("a", "b"),
        "phases": (SignalPhase("A", ("a",)), SignalPhase("B", ("b",))),
        "conflicts": (("a", "b"),),
        "dt": 1.0,
        "minimum_green": 1.0,
        "yellow": 1.0,
        "all_red": 1.0,
        "yellow_factor": 0.0,
    }
    kwargs[field] = value
    with pytest.raises((TypeError, ValueError), match=message):
        SignalConfiguration(**kwargs)


def test_transition_requests_and_unreachable_states_fail_closed() -> None:
    config = _configuration()
    state = config.initial_state("NS")
    state = state.step("E").next_state
    state = state.step().next_state
    yellow = state.step().next_state
    assert yellow.mode == "YELLOW"
    with pytest.raises(ValueError, match="requests during YELLOW or ALL_RED"):
        yellow.step("E")

    with pytest.raises(ValueError, match="pending_phase must differ"):
        SignalControllerState(
            configuration=config,
            mode="GREEN",
            active_phase="NS",
            target_phase=None,
            pending_phase="NS",
            elapsed_steps=0,
            step_index=0,
        )
    with pytest.raises(ValueError, match="target_phase must differ"):
        SignalControllerState(
            configuration=config,
            mode="YELLOW",
            active_phase="NS",
            target_phase="NS",
            pending_phase=None,
            elapsed_steps=0,
            step_index=0,
        )
    with pytest.raises(ValueError, match="below yellow_steps"):
        SignalControllerState(
            configuration=config,
            mode="YELLOW",
            active_phase="NS",
            target_phase="E",
            pending_phase=None,
            elapsed_steps=config.yellow_steps,
            step_index=0,
        )


def test_extreme_duration_ratio_fails_with_controlled_contract_error() -> None:
    with pytest.raises(ValueError, match="ratio must be finite"):
        SignalConfiguration(
            movements=("a", "b"),
            phases=(SignalPhase("A", ("a",)), SignalPhase("B", ("b",))),
            conflicts=(("a", "b"),),
            dt=np.nextafter(0.0, 1.0),
            minimum_green=1.0,
            yellow=1.0,
            all_red=1.0,
        )


def test_large_half_step_duration_is_not_hidden_by_relative_tolerance() -> None:
    with pytest.raises(ValueError, match="integer multiple"):
        SignalConfiguration(
            movements=("a", "b"),
            phases=(SignalPhase("A", ("a",)), SignalPhase("B", ("b",))),
            conflicts=(("a", "b"),),
            dt=1.0,
            minimum_green=100_000_000_000_000.5,
            yellow=1.0,
            all_red=1.0,
        )


def test_forged_initial_state_cannot_skip_minimum_green() -> None:
    config = _configuration()
    with pytest.raises(ValueError, match="cannot exceed step_index"):
        SignalControllerState(
            configuration=config,
            mode="GREEN",
            active_phase="NS",
            target_phase=None,
            pending_phase=None,
            elapsed_steps=config.minimum_green_steps,
            step_index=0,
        )
    with pytest.raises(ValueError, match="initial GREEN"):
        SignalControllerState(
            configuration=config,
            mode="GREEN",
            active_phase="NS",
            target_phase=None,
            pending_phase="E",
            elapsed_steps=0,
            step_index=0,
        )


def test_unrepresentable_large_step_time_fails_closed() -> None:
    config = _configuration()
    with pytest.raises(ValueError, match="strictly increasing"):
        _grid_time_interval(step_index=2**53, dt=config.dt)

    valid = config.initial_state("NS").step()
    with pytest.raises(ValueError, match="finite"):
        replace(valid, time_start=np.nan)
    with pytest.raises(ValueError, match="span must equal dt"):
        replace(valid, time_end=2.0)


def test_step_result_times_are_bound_to_witnessed_transition() -> None:
    valid = _configuration().initial_state("NS").step()
    with pytest.raises(ValueError, match="witnessed legal transition"):
        replace(valid, time_start=1.0, time_end=2.0)


@pytest.mark.parametrize(
    "fields",
    [
        {
            "mode": "GREEN",
            "target_phase": None,
            "pending_phase": "E",
            "elapsed_steps": 2,
            "step_index": 2,
        },
        {
            "mode": "YELLOW",
            "target_phase": "E",
            "pending_phase": None,
            "elapsed_steps": 1,
            "step_index": 3,
        },
        {
            "mode": "ALL_RED",
            "target_phase": "E",
            "pending_phase": None,
            "elapsed_steps": 0,
            "step_index": 4,
        },
    ],
    ids=("accrued-green", "yellow", "all-red"),
)
def test_public_state_cannot_forge_a_phase_skipping_transition(
    fields: dict[str, object],
) -> None:
    with pytest.raises(ValueError, match="must be created by"):
        SignalControllerState(
            configuration=_configuration(),
            active_phase="NS",
            **fields,
        )


def test_state_witness_cannot_be_replayed_for_different_fields() -> None:
    initial = _configuration().initial_state("NS")
    with pytest.raises(ValueError, match="must be created by"):
        replace(initial, active_phase="E")


def test_step_result_witness_rejects_tampered_transition_fields() -> None:
    config = _configuration()
    valid = config.initial_state("NS").step()
    other_configuration = _configuration()
    assert other_configuration == config
    assert other_configuration is not config
    other_next_state = other_configuration.initial_state("NS").step().next_state
    mutations = {
        "movement_factors": {"movement_factors": [0.0, 0.0, 0.0]},
        "mode": {"mode": "YELLOW"},
        "phase": {"active_phase": "E"},
        "configuration": {"next_state": other_next_state},
    }
    for mutation in mutations.values():
        with pytest.raises(ValueError, match="witnessed legal transition"):
            replace(valid, **mutation)


def test_immutable_signal_artifacts_copy_by_identity() -> None:
    state = _configuration().initial_state("NS")
    result = state.step()
    for artifact in (state, result):
        assert copy.copy(artifact) is artifact
        assert copy.deepcopy(artifact) is artifact


def test_dataclasses_asdict_is_explicitly_unsupported() -> None:
    state = _configuration().initial_state("NS")
    result = state.step()
    for artifact in (state, result):
        with pytest.raises(TypeError, match=r"dataclasses\.asdict is unsupported"):
            asdict(artifact)


def test_public_step_result_requires_a_transition_witness() -> None:
    valid = _configuration().initial_state("NS").step()
    with pytest.raises(ValueError, match="must be created by"):
        SignalStepResult(
            time_start=valid.time_start,
            time_end=valid.time_end,
            mode=valid.mode,
            active_phase=valid.active_phase,
            target_phase=valid.target_phase,
            movement_factors=valid.movement_factors,
            next_state=valid.next_state,
        )

def test_unknown_request_and_boolean_composition_fail_closed() -> None:
    state = _configuration().initial_state("NS")
    with pytest.raises(ValueError, match="unknown requested"):
        state.step("missing")
    with pytest.raises(TypeError, match="booleans"):
        compose_capacity_factors([True, 0.0], [1.0, 1.0])
    with pytest.raises(ValueError, match="in \\[0, 1\\]"):
        compose_capacity_factors([1.0], [1.2])


def test_step_result_factors_are_immutable() -> None:
    result = _configuration().initial_state("NS").step()
    with pytest.raises(ValueError, match="read-only"):
        result.movement_factors[0] = 0.0
    with pytest.raises(ValueError):
        result.movement_factors.setflags(write=True)
