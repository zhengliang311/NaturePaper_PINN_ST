from __future__ import annotations

import copy
from dataclasses import asdict, replace

import numpy as np
import pytest

from cascade_pinn.physics.signals import (
    SignalControllerState,
    SignalConfiguration,
    SignalMovement,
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
    with pytest.raises(ValueError, match="witnessed legal transition"):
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


def test_signal_state_subclass_constructor_is_rejected() -> None:
    state = _configuration().initial_state("NS").step().next_state

    class StateSubclass(SignalControllerState):
        pass

    constructor_fields = {
        name: getattr(state, name)
        for name, definition in state.__dataclass_fields__.items()
        if definition.init
    }
    with pytest.raises(TypeError, match="exact SignalControllerState"):
        StateSubclass(**constructor_fields)


def test_signal_step_result_subclass_constructor_is_rejected() -> None:
    result = _configuration().initial_state("NS").step()

    class ResultSubclass(SignalStepResult):
        pass

    constructor_fields = {
        name: getattr(result, name)
        for name, definition in result.__dataclass_fields__.items()
        if definition.init
    }
    with pytest.raises(TypeError, match="exact SignalStepResult"):
        ResultSubclass(**constructor_fields)


def test_step_result_rejects_nested_state_subclass() -> None:
    result = _configuration().initial_state("NS").step()

    class StateSubclass(SignalControllerState):
        pass

    forged = object.__new__(StateSubclass)
    for name in result.next_state.__dataclass_fields__:
        object.__setattr__(forged, name, getattr(result.next_state, name))
    with pytest.raises(TypeError, match="next_state.*exact SignalControllerState"):
        replace(result, next_state=forged)


def test_configuration_subclass_cannot_issue_a_guarded_state() -> None:
    seed = _configuration()

    class ConfigurationSubclass(SignalConfiguration):
        pass

    configuration = ConfigurationSubclass(
        seed.movements,
        seed.phases,
        seed.conflicts,
        seed.dt,
        seed.minimum_green,
        seed.yellow,
        seed.all_red,
        seed.yellow_factor,
    )
    with pytest.raises(TypeError, match="exact SignalConfiguration"):
        configuration.initial_state("NS")


class _AdversarialString(str):
    """A string subclass whose equality previously confused witness checks."""

    def __eq__(self, _other: object) -> bool:
        return True

    __hash__ = str.__hash__


def test_string_subclass_cannot_relabel_a_witnessed_state() -> None:
    initial = _configuration().initial_state("NS")
    with pytest.raises(TypeError, match="exact built-in string"):
        replace(initial, active_phase=_AdversarialString("E"))


def test_string_subclass_cannot_relabel_a_witnessed_result() -> None:
    valid = _configuration().initial_state("NS").step()
    with pytest.raises(TypeError, match="exact built-in string"):
        replace(
            valid,
            mode=_AdversarialString("YELLOW"),
            active_phase=_AdversarialString("E"),
        )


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


def _topology_configuration(*, yellow_factor: float = 0.25) -> SignalConfiguration:
    north = SignalMovement("north_in", "south_out")
    south = SignalMovement("south_in", "north_out")
    east = SignalMovement("east_in", "west_out")
    return SignalConfiguration(
        movements=(north, south, east),
        phases=(
            SignalPhase(
                "NS",
                (
                    SignalMovement("north_in", "south_out"),
                    SignalMovement("south_in", "north_out"),
                ),
            ),
            SignalPhase("E", (SignalMovement("east_in", "west_out"),)),
        ),
        conflicts=((north, east), (south, east)),
        dt=1.0,
        minimum_green=2.0,
        yellow=2.0,
        all_red=1.0,
        yellow_factor=yellow_factor,
    )


@pytest.mark.parametrize(
    ("incoming", "outgoing", "message"),
    [
        (True, "out", "not boolean or proxy"),
        ("in", False, "not boolean or proxy"),
        ("", "out", "non-empty"),
        (" in", "out", "whitespace-trimmed"),
        ("same", "same", "different links"),
    ],
)
def test_topology_movement_rejects_ambiguous_or_invalid_endpoints(
    incoming: object,
    outgoing: object,
    message: str,
) -> None:
    with pytest.raises((TypeError, ValueError), match=message):
        SignalMovement(incoming, outgoing)  # type: ignore[arg-type]


def test_topology_movement_is_hashable_frozen_and_copy_stable() -> None:
    movement = SignalMovement("in", "out")
    reverse = SignalMovement("out", "in")
    assert movement != reverse
    assert len({movement, reverse}) == 2
    assert copy.copy(movement) is movement
    assert copy.deepcopy(movement) is movement
    with pytest.raises((AttributeError, TypeError)):
        movement.incoming_link_id = "forged"  # type: ignore[misc]
    with pytest.raises(ValueError, match="different links"):
        replace(movement, outgoing_link_id="in")


def test_topology_configuration_canonicalizes_and_binds_complete_movement_set() -> None:
    config = _topology_configuration()
    assert config.topology_bound
    assert all(phase.topology_bound for phase in config.phases)
    assert set(config.movement_index) == set(config.movements)
    assert set().union(*(set(phase.movements) for phase in config.phases)) == set(
        config.movements
    )
    canonical_ids = {id(movement) for movement in config.movements}
    assert all(
        id(movement) in canonical_ids
        for phase in config.phases
        for movement in phase.movements
    )
    assert all(
        id(endpoint) in canonical_ids
        for pair in config.conflicts
        for endpoint in pair
    )
    with pytest.raises(TypeError):
        config.movement_index[config.movements[0]] = 99  # type: ignore[index]
    assert isinstance(config.conflict_edges, frozenset)
    assert copy.copy(config) is config
    assert copy.deepcopy(config) is config


def test_topology_configuration_rejects_missing_duplicate_and_forged_movements(
) -> None:
    a = SignalMovement("a_in", "a_out")
    b = SignalMovement("b_in", "b_out")
    with pytest.raises(ValueError, match="cover every declared movement"):
        SignalConfiguration(
            movements=(a, b),
            phases=(SignalPhase("A", (a,)),),
            conflicts=((a, b),),
            dt=1.0,
            minimum_green=1.0,
            yellow=1.0,
            all_red=1.0,
        )
    with pytest.raises(ValueError, match="non-empty and unique"):
        SignalConfiguration(
            movements=(a, SignalMovement("a_in", "a_out")),
            phases=(SignalPhase("A", (a,)),),
            conflicts=(),
            dt=1.0,
            minimum_green=1.0,
            yellow=1.0,
            all_red=1.0,
        )
    with pytest.raises(ValueError, match="references unknown"):
        SignalConfiguration(
            movements=(a,),
            phases=(SignalPhase("A", (b,)),),
            conflicts=(),
            dt=1.0,
            minimum_green=1.0,
            yellow=1.0,
            all_red=1.0,
        )
    with pytest.raises(TypeError, match="SignalMovement or a legacy"):
        SignalConfiguration(
            movements=(("a_in", "a_out"),),  # type: ignore[arg-type]
            phases=(SignalPhase("A", (a,)),),
            conflicts=(),
            dt=1.0,
            minimum_green=1.0,
            yellow=1.0,
            all_red=1.0,
        )


def test_topology_configuration_rejects_identifier_mode_confusion() -> None:
    movement = SignalMovement("in", "out")
    with pytest.raises(TypeError, match="cannot mix"):
        SignalPhase("mixed", (movement, "opaque"))
    with pytest.raises(TypeError, match="cannot mix"):
        SignalConfiguration(
            movements=(movement, "opaque"),
            phases=(SignalPhase("M", (movement,)),),
            conflicts=(),
            dt=1.0,
            minimum_green=1.0,
            yellow=1.0,
            all_red=1.0,
        )
    with pytest.raises(TypeError, match="mode must match"):
        SignalConfiguration(
            movements=(movement,),
            phases=(SignalPhase("M", (movement,)),),
            conflicts=(("opaque-left", "opaque-right"),),
            dt=1.0,
            minimum_green=1.0,
            yellow=1.0,
            all_red=1.0,
        )


def test_topology_conflicts_are_irreflexive_unique_and_never_coactivated() -> None:
    config = _topology_configuration(yellow_factor=1.0)
    assert config.topology_keyed
    assert config.topology_bound
    left, right = config.conflicts[0]
    with pytest.raises(ValueError, match="duplicate edges"):
        replace(config, conflicts=((left, right), (right, left)))
    with pytest.raises(ValueError, match="contains conflicting"):
        replace(
            config,
            phases=(SignalPhase("unsafe", (left, right)),),
        )

    state = config.initial_state("NS")
    for step in range(20):
        request = "E" if step == 0 else "NS" if step == 10 else None
        result = state.step(request)
        factors = result.factor_by_movement
        assert result.movement_order == config.movements
        assert result.conflict_edges == config.conflict_edges
        for conflict_left, conflict_right in config.conflicts:
            assert not (
                factors[conflict_left] > 0.0
                and factors[conflict_right] > 0.0
            )
        with pytest.raises(TypeError):
            factors[config.movements[0]] = 0.0  # type: ignore[index]
        state = result.next_state


def test_topology_result_rejects_factor_and_configuration_rebinding_attacks() -> None:
    config = _topology_configuration()
    state = config.initial_state("E")
    result = state.step()
    assert tuple(result.factor_by_movement.values()) == (0.0, 0.0, 1.0)

    with pytest.raises(TypeError, match="not booleans"):
        replace(result, movement_factors=[False, False, True])
    with pytest.raises(ValueError, match="witnessed legal transition"):
        replace(result, movement_factors=[1.0, 0.0, 0.0])

    equal_configuration = replace(config)
    assert equal_configuration == config
    assert equal_configuration is not config
    with pytest.raises(ValueError, match="must be created by"):
        replace(state, configuration=equal_configuration)


def test_legacy_identifier_mode_remains_explicitly_compatible() -> None:
    config = _configuration()
    assert not config.topology_keyed
    assert not config.topology_bound
    assert all(not phase.topology_bound for phase in config.phases)
    result = config.initial_state("NS").step()
    assert result.movement_order == config.movements
    assert result.factor_by_movement == {
        "north_through": 1.0,
        "south_through": 1.0,
        "east_through": 0.0,
    }

def test_signal_integer_grid_remains_exact_beyond_nine_hundred_steps() -> None:
    configuration = _configuration()
    state = configuration.initial_state("NS")
    result = None
    for _ in range(1_001):
        result = state.step()
        state = result.next_state

    assert result is not None
    assert result.time_start == 1_000 * configuration.dt
    assert result.time_end == 1_001 * configuration.dt
    assert state.step_index == 1_001
