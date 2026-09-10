from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from types import MappingProxyType

import numpy as np
import pytest

from cascade_pinn.physics.matched_signal_projection import (
    MatchedEndpointSignalProjection,
    MatchedUnionSignalIdentity,
    UnionActiveSignalProjection,
    project_matched_off_on_signal_grants,
    project_union_signal_grants,
)
from cascade_pinn.physics.signals import SignalMovement, SignalPhase


class _FloatCoercible:
    def __init__(self) -> None:
        self.called = False

    def __float__(self) -> float:
        self.called = True
        return 0.4


def _movements() -> tuple[SignalMovement, ...]:
    return (
        SignalMovement("source", "branch_in"),
        SignalMovement("branch_in", "return_link"),
        SignalMovement("branch_in", "bypass_sink"),
        SignalMovement("cross_in", "cross_out"),
    )


def _identity() -> MatchedUnionSignalIdentity:
    movements = _movements()
    return MatchedUnionSignalIdentity(
        movement_order=movements,
        phases=(
            SignalPhase("MAIN", (movements[0],)),
            SignalPhase("BRANCH", (movements[1], movements[2])),
            SignalPhase("CROSS", (movements[3],)),
        ),
        action_coordinate_order=("main_green", "branch_green", "cross_green"),
        action_coordinate_by_movement=(
            "main_green",
            "branch_green",
            "branch_green",
            "cross_green",
        ),
        return_movement=movements[1],
        bypass_movement=movements[2],
        branch_action_coordinate="branch_green",
    )


def _grants() -> dict[str, float]:
    return {"main_green": 0.8, "branch_green": 0.35, "cross_green": 0.0}


class _HostileNumpyFloat(np.float64):
    calls = 0

    def __float__(self) -> float:
        type(self).calls += 1
        raise AssertionError("hostile NumPy scalar conversion must not be invoked")


def _endpoints() -> MatchedEndpointSignalProjection:
    return project_matched_off_on_signal_grants(
        _identity(),
        off_turning_ratios=(1.0, 0.0, 0.4, 0.5),
        off_nominal_capacities=(100.0, 0.0, 40.0, 50.0),
        on_turning_ratios=(1.0, 0.4, 0.0, 0.5),
        on_nominal_capacities=(100.0, 40.0, 0.0, 50.0),
        signal_grant_by_action=_grants(),
    )


def test_off_on_endpoints_project_only_nominally_active_movements() -> None:
    result = _endpoints()
    movements = result.return_off.identity.movement_order

    assert result.endpoint_identity_verified is True
    np.testing.assert_array_equal(result.return_off.union_factors, [0.8, 0.0, 0.35, 0.0])
    np.testing.assert_array_equal(result.return_on.union_factors, [0.8, 0.35, 0.0, 0.0])
    assert result.return_off.active_movement_order == (
        movements[0],
        movements[2],
        movements[3],
    )
    assert result.return_on.active_movement_order == (
        movements[0],
        movements[1],
        movements[3],
    )
    assert result.return_off.active_union_indices == (0, 2, 3)
    assert result.return_off.union_to_active_index == (0, None, 1, 2)
    assert result.return_off.active_index_by_movement == {
        movements[0]: 0,
        movements[2]: 1,
        movements[3]: 2,
    }
    assert result.return_off.active_factor_by_movement == {
        movements[0]: 0.8,
        movements[2]: 0.35,
        movements[3]: 0.0,
    }


def test_dormant_factor_is_exact_zero_and_is_not_broadcast() -> None:
    identity = _identity()
    projection = project_union_signal_grants(
        identity,
        turning_ratios=(1.0, 0.0, 0.4, 0.5),
        nominal_capacities=(100.0, 80.0, 40.0, 50.0),
        signal_grant_by_action=_grants(),
    )
    return_index = identity.movement_index[identity.return_movement]
    bypass_index = identity.movement_index[identity.bypass_movement]

    assert projection.union_factors[return_index] == 0.0
    assert np.signbit(projection.union_factors[return_index]) is np.False_
    assert projection.union_factors[bypass_index] == 0.35
    assert identity.return_movement not in projection.active_index_by_movement
    assert identity.bypass_movement in projection.active_index_by_movement


def test_nominal_projection_does_not_accept_an_event_factor_argument() -> None:
    import inspect

    parameters = inspect.signature(project_union_signal_grants).parameters
    assert "event_factor" not in parameters
    assert "incident_factor" not in parameters
    assert "effective_capacity" not in parameters


def test_projection_arrays_and_grant_snapshot_are_immutable() -> None:
    grants = _grants()
    projection = project_union_signal_grants(
        _identity(),
        turning_ratios=(1.0, 0.0, 0.4, 0.5),
        nominal_capacities=(100.0, 0.0, 40.0, 50.0),
        signal_grant_by_action=grants,
    )
    grants["branch_green"] = 1.0
    assert projection.signal_grant_by_action["branch_green"] == 0.35
    with pytest.raises(ValueError, match="read-only"):
        projection.union_factors[0] = 0.0
    with pytest.raises(ValueError, match="read-only"):
        projection.turning_ratios[0] = 0.0
    with pytest.raises(TypeError):
        projection.signal_grant_by_action["branch_green"] = 1.0  # type: ignore[index]


@pytest.mark.parametrize(
    ("turning_ratios", "nominal_capacities", "match"),
    [
        ((1.0, True, 0.0, 0.5), (100.0, 40.0, 0.0, 50.0), "not booleans"),
        ((1.0, 0.4, 0.0, 0.5), (100.0, True, 0.0, 50.0), "not booleans"),
        ((1.0, np.nan, 0.0, 0.5), (100.0, 40.0, 0.0, 50.0), "finite"),
        ((1.0, 0.4, 0.0, 0.5), (100.0, np.inf, 0.0, 50.0), "finite"),
        ((1.0, 0.4, 0.0), (100.0, 40.0, 0.0, 50.0), "shape"),
        ((1.0, 0.4, 0.0, 0.5), (100.0, 40.0, 0.0), "shape"),
        ((1.0, -0.4, 0.0, 0.5), (100.0, 40.0, 0.0, 50.0), "non-negative"),
        ((1.0, 1.1, 0.0, 0.5), (100.0, 40.0, 0.0, 50.0), r"\[0, 1\]"),
        ((1.0, 0.4, 0.0, 0.5), (100.0, -40.0, 0.0, 50.0), "non-negative"),
    ],
)
def test_projection_rejects_invalid_numeric_vectors(
    turning_ratios: object,
    nominal_capacities: object,
    match: str,
) -> None:
    with pytest.raises((TypeError, ValueError), match=match):
        project_union_signal_grants(
            _identity(),
            turning_ratios=turning_ratios,  # type: ignore[arg-type]
            nominal_capacities=nominal_capacities,  # type: ignore[arg-type]
            signal_grant_by_action=_grants(),
        )


@pytest.mark.parametrize("field", ["turning_ratios", "nominal_capacities", "grant"])
@pytest.mark.parametrize(
    "bad_value",
    [
        "0.4",
        b"0.4",
        Decimal("0.4"),
        pytest.param(_FloatCoercible(), id="__float__"),
        pytest.param(_HostileNumpyFloat(0.4), id="numpy-subclass-__float__"),
    ],
)
def test_scientific_numeric_inputs_reject_implicit_coercion(
    field: str,
    bad_value: object,
) -> None:
    turning: list[object] = [1.0, 0.4, 0.0, 0.5]
    capacities: list[object] = [100.0, 40.0, 0.0, 50.0]
    grants: dict[str, object] = dict(_grants())
    if field == "turning_ratios":
        turning[1] = bad_value
    elif field == "nominal_capacities":
        capacities[1] = bad_value
    else:
        grants["branch_green"] = bad_value

    with pytest.raises(TypeError, match="built-in int/float or NumPy"):
        project_union_signal_grants(
            _identity(),
            turning_ratios=turning,  # type: ignore[arg-type]
            nominal_capacities=capacities,  # type: ignore[arg-type]
            signal_grant_by_action=grants,  # type: ignore[arg-type]
        )
    if isinstance(bad_value, _FloatCoercible):
        assert bad_value.called is False
    if isinstance(bad_value, _HostileNumpyFloat):
        assert _HostileNumpyFloat.calls == 0


@pytest.mark.parametrize("field", ["turning_ratios", "nominal_capacities", "grant"])
def test_scientific_numeric_inputs_reject_unrepresentable_python_integer(field: str) -> None:
    turning: list[object] = [1.0, 0.4, 0.0, 0.5]
    capacities: list[object] = [100.0, 40.0, 0.0, 50.0]
    grants: dict[str, object] = dict(_grants())
    if field == "turning_ratios":
        turning[1] = 10**10000
    elif field == "nominal_capacities":
        capacities[1] = 10**10000
    else:
        grants["branch_green"] = 10**10000

    with pytest.raises(ValueError, match="finite"):
        project_union_signal_grants(
            _identity(),
            turning_ratios=turning,  # type: ignore[arg-type]
            nominal_capacities=capacities,  # type: ignore[arg-type]
            signal_grant_by_action=grants,  # type: ignore[arg-type]
        )


def test_python_and_numpy_real_scalar_types_remain_accepted() -> None:
    projection = project_union_signal_grants(
        _identity(),
        turning_ratios=(1, np.float32(0.4), np.int64(0), np.float64(0.5)),
        nominal_capacities=(100, np.int32(40), np.float32(0.0), np.float64(50.0)),
        signal_grant_by_action={
            "main_green": np.float32(0.8),
            "branch_green": np.float64(0.35),
            "cross_green": np.int64(0),
        },
    )

    np.testing.assert_allclose(projection.turning_ratios, [1.0, 0.4, 0.0, 0.5])
    np.testing.assert_allclose(projection.nominal_capacities, [100.0, 40.0, 0.0, 50.0])
    np.testing.assert_allclose(projection.union_factors, [0.8, 0.35, 0.0, 0.0])


def test_signal_grants_reject_negative_zero() -> None:
    grants = _grants()
    grants["branch_green"] = -0.0

    with pytest.raises(ValueError, match="canonical positive zero"):
        project_union_signal_grants(
            _identity(),
            turning_ratios=(1.0, 0.4, 0.0, 0.5),
            nominal_capacities=(100.0, 40.0, 0.0, 50.0),
            signal_grant_by_action=grants,
        )


def test_positive_turning_to_zero_nominal_capacity_fails_closed() -> None:
    with pytest.raises(ValueError, match="positive turning ratio to zero nominal"):
        project_union_signal_grants(
            _identity(),
            turning_ratios=(1.0, 0.4, 0.0, 0.5),
            nominal_capacities=(100.0, 0.0, 0.0, 50.0),
            signal_grant_by_action=_grants(),
        )


@pytest.mark.parametrize(
    ("grants", "error", "match"),
    [
        (
            {"main_green": 0.8, "branch_green": 0.35},
            ValueError,
            "keys must exactly match",
        ),
        (
            {
                "main_green": 0.8,
                "branch_green": 0.35,
                "cross_green": 0.0,
                "extra": 0.0,
            },
            ValueError,
            "keys must exactly match",
        ),
        (
            {"main_green": 0.8, "branch_green": True, "cross_green": 0.0},
            TypeError,
            "not boolean",
        ),
        (
            {"main_green": 0.8, "branch_green": np.nan, "cross_green": 0.0},
            ValueError,
            "finite",
        ),
        (
            {"main_green": 0.8, "branch_green": 1.1, "cross_green": 0.0},
            ValueError,
            r"\[0, 1\]",
        ),
    ],
)
def test_signal_grants_fail_closed(
    grants: dict[str, object],
    error: type[Exception],
    match: str,
) -> None:
    with pytest.raises(error, match=match):
        project_union_signal_grants(
            _identity(),
            turning_ratios=(1.0, 0.4, 0.0, 0.5),
            nominal_capacities=(100.0, 40.0, 0.0, 50.0),
            signal_grant_by_action=grants,  # type: ignore[arg-type]
        )


def test_signal_grants_reject_mapping_subclasses_but_accept_mappingproxy() -> None:
    class DictSubclass(dict):
        pass

    kwargs = {
        "identity": _identity(),
        "turning_ratios": (1.0, 0.4, 0.0, 0.5),
        "nominal_capacities": (100.0, 40.0, 0.0, 50.0),
    }
    with pytest.raises(TypeError, match="exact dict or mappingproxy"):
        project_union_signal_grants(
            **kwargs,
            signal_grant_by_action=DictSubclass(_grants()),
        )
    accepted = project_union_signal_grants(
        **kwargs,
        signal_grant_by_action=MappingProxyType(_grants()),
    )
    assert accepted.signal_grant_by_action == _grants()


def test_union_identity_rejects_duplicate_or_misaligned_rosters() -> None:
    seed = _identity()
    with pytest.raises(ValueError, match="duplicate movements"):
        replace(seed, movement_order=(*seed.movement_order[:-1], seed.movement_order[0]))
    with pytest.raises(ValueError, match="duplicate coordinates"):
        replace(
            seed,
            action_coordinate_order=("main_green", "branch_green", "branch_green"),
        )
    with pytest.raises(ValueError, match="length must match"):
        replace(seed, action_coordinate_by_movement=("main_green",))
    with pytest.raises(ValueError, match="phase_id values must be unique"):
        replace(seed, phases=(seed.phases[0], seed.phases[0], *seed.phases[1:]))


def test_return_bypass_phase_and_action_identity_fail_closed() -> None:
    seed = _identity()
    movements = seed.movement_order
    with pytest.raises(ValueError, match="same phase-membership signature"):
        replace(
            seed,
            phases=(
                SignalPhase("MAIN", (movements[0],)),
                SignalPhase("RETURN_ONLY", (movements[1],)),
                SignalPhase("BYPASS_ONLY", (movements[2],)),
                SignalPhase("CROSS", (movements[3],)),
            ),
        )
    with pytest.raises(ValueError, match="bypass_movement must use the shared"):
        replace(
            seed,
            action_coordinate_by_movement=(
                "main_green",
                "branch_green",
                "cross_green",
                "cross_green",
            ),
        )
    with pytest.raises(ValueError, match="identify exactly the return/bypass pair"):
        replace(
            seed,
            action_coordinate_order=("main_green", "branch_green"),
            action_coordinate_by_movement=(
                "branch_green",
                "branch_green",
                "branch_green",
                "main_green",
            ),
        )


def test_return_bypass_must_share_incoming_road_link() -> None:
    seed = _identity()
    with pytest.raises(ValueError, match="share one incoming road link"):
        replace(seed, bypass_movement=seed.movement_order[3])


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        (
            {"off_turning_ratios": (0.9, 0.0, 0.4, 0.5)},
            "non-branch turning ratios",
        ),
        (
            {"off_nominal_capacities": (90.0, 0.0, 40.0, 50.0)},
            "non-branch nominal capacities",
        ),
        (
            {
                "off_turning_ratios": (1.0, 0.1, 0.3, 0.5),
                "off_nominal_capacities": (100.0, 10.0, 30.0, 50.0),
            },
            "OFF must have dormant return",
        ),
        (
            {
                "on_turning_ratios": (1.0, 0.3, 0.1, 0.5),
                "on_nominal_capacities": (100.0, 30.0, 10.0, 50.0),
            },
            "ON must have active return and dormant bypass",
        ),
        (
            {"off_turning_ratios": (1.0, 0.0, 0.3, 0.5)},
            "conserve the frozen branch turning ratio",
        ),
        (
            {"off_nominal_capacities": (100.0, 0.0, 30.0, 50.0)},
            "conserve the frozen branch nominal capacity",
        ),
    ],
)
def test_endpoint_pair_rejects_identity_or_conservation_breaks(
    changes: dict[str, object],
    match: str,
) -> None:
    kwargs: dict[str, object] = {
        "identity": _identity(),
        "off_turning_ratios": (1.0, 0.0, 0.4, 0.5),
        "off_nominal_capacities": (100.0, 0.0, 40.0, 50.0),
        "on_turning_ratios": (1.0, 0.4, 0.0, 0.5),
        "on_nominal_capacities": (100.0, 40.0, 0.0, 50.0),
        "signal_grant_by_action": _grants(),
    }
    kwargs.update(changes)
    with pytest.raises(ValueError, match=match):
        project_matched_off_on_signal_grants(**kwargs)  # type: ignore[arg-type]


def test_endpoint_record_rejects_distinct_or_differently_granted_identities() -> None:
    valid = _endpoints()
    reconstructed_on = project_union_signal_grants(
        _identity(),
        turning_ratios=valid.return_on.turning_ratios,
        nominal_capacities=valid.return_on.nominal_capacities,
        signal_grant_by_action=valid.return_on.signal_grant_by_action,
    )
    with pytest.raises(ValueError, match="exact frozen union identity"):
        MatchedEndpointSignalProjection(valid.return_off, reconstructed_on)

    changed_grants = _grants()
    changed_grants["main_green"] = 0.7
    changed_on = project_union_signal_grants(
        valid.return_off.identity,
        turning_ratios=valid.return_on.turning_ratios,
        nominal_capacities=valid.return_on.nominal_capacities,
        signal_grant_by_action=changed_grants,
    )
    with pytest.raises(ValueError, match="same action-grant vector"):
        MatchedEndpointSignalProjection(valid.return_off, changed_on)


def test_projection_constructor_revalidates_nested_union_identity() -> None:
    identity = _identity()
    forged = object.__new__(MatchedUnionSignalIdentity)
    for field_name in identity.__dataclass_fields__:
        object.__setattr__(forged, field_name, getattr(identity, field_name))
    object.__setattr__(
        forged,
        "action_coordinate_by_movement",
        ("main_green", "branch_green", "cross_green", "cross_green"),
    )
    with pytest.raises(ValueError, match="bypass_movement must use the shared"):
        UnionActiveSignalProjection(
            identity=forged,
            turning_ratios=(1.0, 0.4, 0.0, 0.5),
            nominal_capacities=(100.0, 40.0, 0.0, 50.0),
            signal_grant_by_action=_grants(),
        )
