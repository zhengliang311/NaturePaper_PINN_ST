from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from cascade_pinn.physics.general_junction import general_full_fifo_junction
from cascade_pinn.physics.partial_fifo import (
    PartialFIFOFlowResult,
    mutual_restriction_partial_fifo_junction,
)


_EVENT_ULP_OFFSETS = (-65, -63, -8, -1, 0, 1, 8, 63, 65)


def _at_ulp_offset(value: float, offset: int) -> float:
    result = float(value)
    direction = np.inf if offset > 0 else -np.inf
    for _ in range(abs(offset)):
        result = float(np.nextafter(result, direction))
    return result


def restriction_intervals(
    incoming_count: int,
    outgoing_count: int,
    *,
    off_diagonal: tuple[float, float] = (0.0, 0.0),
) -> np.ndarray:
    intervals = np.empty(
        (incoming_count, outgoing_count, outgoing_count, 2), dtype=np.float64
    )
    intervals[...] = off_diagonal
    for input_index in range(incoming_count):
        for output_index in range(outgoing_count):
            intervals[input_index, output_index, output_index] = (0.0, 1.0)
    return intervals


def solve(
    demands: object,
    ratios: object,
    priorities: object,
    supplies: object,
    intervals: object,
) -> PartialFIFOFlowResult:
    return mutual_restriction_partial_fifo_junction(
        demands,
        ratios,
        priorities,
        supplies,
        intervals,
    )


def test_exclusive_movement_closure_does_not_freeze_unrelated_movement() -> None:
    intervals = restriction_intervals(1, 2)

    result = solve(
        [100.0],
        [[0.5, 0.5]],
        [1.0],
        [0.0, 100.0],
        intervals,
    )

    np.testing.assert_allclose(result.movement_flows, [[0.0, 50.0]])
    np.testing.assert_allclose(result.incoming_flows, [50.0])
    np.testing.assert_allclose(result.outgoing_flows, [0.0, 50.0])


def test_overlapping_restrictions_use_union_length_instead_of_sum() -> None:
    intervals = restriction_intervals(1, 3)
    intervals[0, 0, 2] = (0.0, 0.5)
    intervals[0, 1, 2] = (0.25, 0.75)

    result = solve(
        [100.0],
        [[0.25, 0.25, 0.5]],
        [1.0],
        [0.0, 0.0, 100.0],
        intervals,
    )

    # The blockers cover [0, 0.75], so movement 2 retains 25% of its
    # oriented service rate.  Adding interval lengths would incorrectly give 0.
    np.testing.assert_allclose(result.movement_flows, [[0.0, 0.0, 12.5]])


def test_output_saturation_changes_rate_until_fixed_input_horizon() -> None:
    intervals = restriction_intervals(1, 2)
    intervals[0, 0, 1] = (0.0, 0.5)

    result = solve(
        [100.0],
        [[0.5, 0.5]],
        [1.0],
        [25.0, 100.0],
        intervals,
    )

    # Both movements send at 0.5 until t=50.  Output 0 then saturates and
    # halves movement 1's rate for the remaining 50 units of service time.
    np.testing.assert_allclose(result.movement_flows, [[25.0, 37.5]])
    assert result.iterations == 2


def test_simultaneous_output_events_are_permutation_equivariant() -> None:
    intervals = restriction_intervals(1, 3)
    intervals[0, 0, 2] = (0.0, 0.4)
    intervals[0, 1, 2] = (0.6, 1.0)
    demands = np.array([100.0])
    ratios = np.array([[0.25, 0.25, 0.5]])
    supplies = np.array([10.0, 10.0, 100.0])
    priorities = np.array([1.0])

    baseline = solve(demands, ratios, priorities, supplies, intervals)
    permutation = np.array([1, 0, 2])
    permuted_intervals = np.take(
        np.take(intervals, permutation, axis=1), permutation, axis=2
    )
    permuted = solve(
        demands,
        ratios[:, permutation],
        priorities,
        supplies[permutation],
        permuted_intervals,
    )

    np.testing.assert_allclose(
        permuted.movement_flows[:, np.argsort(permutation)],
        baseline.movement_flows,
        rtol=1.0e-13,
        atol=0.0,
    )
    np.testing.assert_allclose(baseline.movement_flows, [[10.0, 10.0, 26.0]])


def test_full_fifo_intervals_reduce_to_general_full_fifo_solver() -> None:
    rng = np.random.default_rng(20260826)
    for _ in range(250):
        incoming_count = int(rng.integers(1, 6))
        outgoing_count = int(rng.integers(1, 6))
        demands = 10.0 ** rng.uniform(-10.0, 10.0, size=incoming_count)
        demands *= rng.random(incoming_count)
        priorities = 10.0 ** rng.uniform(-5.0, 5.0, size=incoming_count)
        ratios = rng.random((incoming_count, outgoing_count))
        ratios[rng.random(ratios.shape) < 0.3] = 0.0
        for row in np.flatnonzero(np.sum(ratios, axis=1) == 0.0):
            ratios[row, int(rng.integers(outgoing_count))] = 1.0
        ratios /= np.sum(ratios, axis=1, keepdims=True)
        supplies = 10.0 ** rng.uniform(-10.0, 10.0, size=outgoing_count)
        supplies *= rng.random(outgoing_count)
        full_fifo = restriction_intervals(
            incoming_count,
            outgoing_count,
            off_diagonal=(0.0, 1.0),
        )

        partial_result = solve(
            demands,
            ratios,
            priorities,
            supplies,
            full_fifo,
        )
        reference = general_full_fifo_junction(
            demands,
            ratios,
            priorities,
            supplies,
        )

        np.testing.assert_allclose(
            partial_result.movement_flows,
            reference.movement_flows,
            rtol=5.0e-11,
            atol=0.0,
        )


def test_no_cross_fifo_keeps_each_movement_independent_after_saturation() -> None:
    intervals = restriction_intervals(2, 2)
    result = solve(
        [100.0, 40.0],
        [[0.5, 0.5], [0.25, 0.75]],
        [2.0, 1.0],
        [10.0, 100.0],
        intervals,
    )

    # Output 0 saturates, but its diagonal restrictions cannot block output 1.
    np.testing.assert_allclose(result.movement_flows[:, 1], [50.0, 30.0])
    np.testing.assert_allclose(result.outgoing_flows, [10.0, 80.0])
    assert result.residual == pytest.approx(0.0, abs=1.0e-13)


def test_joint_input_and_output_permutation_equivariance() -> None:
    demands = np.array([60.0, 90.0])
    ratios = np.array([[0.2, 0.5, 0.3], [0.4, 0.1, 0.5]])
    priorities = np.array([1.0, 3.0])
    supplies = np.array([20.0, 50.0, 25.0])
    intervals = restriction_intervals(2, 3)
    intervals[0, 0, 1] = (0.0, 0.4)
    intervals[0, 2, 1] = (0.5, 1.0)
    intervals[1, 1, 2] = (0.2, 0.8)
    baseline = solve(demands, ratios, priorities, supplies, intervals)

    input_permutation = np.array([1, 0])
    output_permutation = np.array([2, 0, 1])
    permuted_intervals = intervals[input_permutation]
    permuted_intervals = np.take(
        np.take(permuted_intervals, output_permutation, axis=1),
        output_permutation,
        axis=2,
    )
    permuted = solve(
        demands[input_permutation],
        ratios[input_permutation][:, output_permutation],
        priorities[input_permutation],
        supplies[output_permutation],
        permuted_intervals,
    )
    restored = permuted.movement_flows[np.argsort(input_permutation)]
    restored = restored[:, np.argsort(output_permutation)]

    np.testing.assert_allclose(
        restored,
        baseline.movement_flows,
        rtol=1.0e-13,
        atol=0.0,
    )


@pytest.mark.parametrize("priority_scale", [1.0e-14, 1.0e14])
def test_common_priority_scale_invariance(priority_scale: float) -> None:
    intervals = restriction_intervals(2, 3)
    intervals[0, 0, 2] = (0.0, 0.3)
    intervals[1, 1, 2] = (0.4, 0.9)
    demands = np.array([100.0, 80.0])
    ratios = np.array([[0.2, 0.3, 0.5], [0.4, 0.2, 0.4]])
    priorities = np.array([2.0, 1.0])
    supplies = np.array([25.0, 20.0, 100.0])

    baseline = solve(demands, ratios, priorities, supplies, intervals)
    scaled = solve(
        demands,
        ratios,
        priorities * priority_scale,
        supplies,
        intervals,
    )

    np.testing.assert_allclose(
        scaled.movement_flows,
        baseline.movement_flows,
        rtol=2.0e-13,
        atol=0.0,
    )


@pytest.mark.parametrize("flow_scale", [1.0e-14, 1.0e14])
def test_common_flow_scale_equivariance(flow_scale: float) -> None:
    intervals = restriction_intervals(2, 2)
    intervals[0, 0, 1] = (0.0, 0.6)
    intervals[1, 1, 0] = (0.3, 0.8)
    demands = np.array([100.0, 80.0])
    ratios = np.array([[0.4, 0.6], [0.7, 0.3]])
    priorities = np.array([3.0, 1.0])
    supplies = np.array([35.0, 30.0])

    baseline = solve(demands, ratios, priorities, supplies, intervals)
    scaled = solve(
        demands * flow_scale,
        ratios,
        priorities,
        supplies * flow_scale,
        intervals,
    )

    np.testing.assert_allclose(
        scaled.movement_flows / flow_scale,
        baseline.movement_flows,
        rtol=5.0e-13,
        atol=0.0,
    )


def test_zero_time_tiny_demand_and_inactive_extreme_priority_are_isolated() -> None:
    identity_intervals = restriction_intervals(2, 2)
    tiny = solve(
        [1.0, 1.0e-14],
        [[1.0, 0.0], [0.0, 1.0]],
        [1.0, 1.0],
        [0.0, 1.0],
        identity_intervals,
    )
    np.testing.assert_allclose(tiny.incoming_flows, [0.0, 1.0e-14], atol=0.0)

    single_output = restriction_intervals(2, 1)
    inactive = solve(
        [0.0, 1.0],
        [[1.0], [1.0]],
        [1.0e300, 1.0e-300],
        [1.0],
        single_output,
    )
    np.testing.assert_allclose(inactive.incoming_flows, [0.0, 1.0])

    with pytest.raises(ValueError, match="oriented priority underflows"):
        solve(
            [1.0, 1.0],
            [[1.0e-308, 1.0 - 1.0e-308], [0.0, 1.0]],
            [1.0e-16, 1.0],
            [10.0, 10.0],
            identity_intervals,
        )


@pytest.mark.parametrize("supply_offset", _EVENT_ULP_OFFSETS)
def test_exact_ratio_ordering_preserves_only_true_partial_fifo_events(
    supply_offset: int,
) -> None:
    demands = np.array([0.9, 0.9, 10.0])
    ratios = np.array([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    priorities = np.array([0.1, 0.1, 1.0])
    supplies = np.array([_at_ulp_offset(1.8, supply_offset), 100.0])
    intervals = restriction_intervals(3, 2)

    # The zero-offset demand and receiving ratios are exactly equal after a
    # power-of-two scaling.  At +1 ULP, pre-dividing both pairs nevertheless
    # rounds them to the same float and would create a false atomic event.
    if supply_offset == 1:
        assert demands[0] / priorities[0] == supplies[0] / 0.2 == 9.0

    result = solve(demands, ratios, priorities, supplies, intervals)

    labels = set(result.active_constraints)
    demand_labels = {"incoming_demand[0]", "incoming_demand[1]"}
    supply_label = "outgoing_supply[0]"
    if supply_offset < 0:
        assert labels.isdisjoint(demand_labels)
        assert supply_label in labels
    elif supply_offset == 0:
        assert demand_labels <= labels
        assert supply_label in labels
    else:
        assert demand_labels <= labels
        assert supply_label not in labels
    assert result.outgoing_flows[0] <= supplies[0]


def test_strictly_later_receiving_event_cannot_create_partial_fifo_blocker() -> None:
    demands = np.array([1.0, 1.0])
    ratios = np.array([[1.0, 0.0], [1.0e-15, 1.0 - 1.0e-15]])
    priorities = np.array([1.0, 1.0e-8])
    supplies = np.array([
        (1.0 + 1.0e-23) * (1.0 + 1.0e-14),
        10.0,
    ])
    intervals = restriction_intervals(2, 2)
    intervals[1, 0, 1] = (0.0, 1.0)

    result = solve(demands, ratios, priorities, supplies, intervals)

    expected = demands[:, None] * ratios
    np.testing.assert_allclose(result.movement_flows, expected, rtol=4.0e-15, atol=0.0)
    assert result.outgoing_flows[0] < supplies[0]
    assert "outgoing_supply[0]" not in result.active_constraints

def test_service_horizon_does_not_mislabel_blocked_demand_as_binding() -> None:
    intervals = restriction_intervals(1, 2)

    result = solve(
        [100.0],
        [[0.5, 0.5]],
        [1.0],
        [0.0, 100.0],
        intervals,
    )

    np.testing.assert_allclose(result.incoming_flows, [50.0])
    assert result.active_constraints == ("outgoing_supply[0]",)


def test_result_arrays_are_immutable_and_inputs_are_copied() -> None:
    demands = np.array([20.0])
    ratios = np.array([[0.4, 0.6]])
    priorities = np.array([1.0])
    supplies = np.array([100.0, 100.0])
    intervals = restriction_intervals(1, 2)
    result = solve(demands, ratios, priorities, supplies, intervals)
    expected = result.movement_flows.copy()

    demands[:] = 0.0
    ratios[:] = [[1.0, 0.0]]
    intervals[:] = 0.0
    np.testing.assert_array_equal(result.movement_flows, expected)
    with pytest.raises(ValueError):
        result.movement_flows[0, 0] = 0.0
    with pytest.raises(ValueError):
        result.incoming_flows[0] = 0.0
    with pytest.raises(ValueError):
        result.outgoing_flows[0] = 0.0


@pytest.mark.parametrize(
    "mutator,match",
    [
        (
            lambda values: values.__setitem__((0, 0, 1, 0), -0.1),
            "0 <= left <= right <= 1",
        ),
        (
            lambda values: values.__setitem__((0, 0, 1, 1), 1.1),
            "0 <= left <= right <= 1",
        ),
        (
            lambda values: values.__setitem__((0, 0, 1), (0.8, 0.2)),
            "0 <= left <= right <= 1",
        ),
        (
            lambda values: values.__setitem__((0, 0, 0), (0.0, 0.9)),
            r"diagonal.*\[0, 1\]",
        ),
        (
            lambda values: values.__setitem__((0, 0, 1, 0), np.nan),
            "endpoints must be finite",
        ),
    ],
)
def test_invalid_interval_contracts_fail_closed(mutator: object, match: str) -> None:
    intervals = restriction_intervals(1, 2)
    mutator(intervals)  # type: ignore[operator]
    with pytest.raises(ValueError, match=match):
        solve([1.0], [[0.5, 0.5]], [1.0], [1.0, 1.0], intervals)


def test_unrepresentable_positive_event_advance_fails_closed() -> None:
    minimum_positive = float(np.nextafter(0.0, np.inf))

    with pytest.raises(FloatingPointError, match="positive event ratio underflows"):
        solve(
            [1.0, 1.0],
            [[1.0], [1.0]],
            [1.0, 1.0],
            [minimum_positive],
            restriction_intervals(2, 1),
        )


def test_wrong_interval_shape_and_boolean_intervals_fail_closed() -> None:
    with pytest.raises(ValueError, match="must have shape"):
        solve(
            [1.0],
            [[0.5, 0.5]],
            [1.0],
            [1.0, 1.0],
            np.zeros((1, 2, 2)),
        )
    boolean_intervals = np.zeros((1, 2, 2, 2), dtype=object)
    boolean_intervals[0, 0, 0] = (0.0, 1.0)
    boolean_intervals[0, 1, 1] = (0.0, 1.0)
    boolean_intervals[0, 0, 1, 0] = True
    with pytest.raises(TypeError, match="booleans"):
        solve(
            [1.0],
            [[0.5, 0.5]],
            [1.0],
            [1.0, 1.0],
            boolean_intervals,
        )


@pytest.mark.parametrize(
    "demands,ratios,priorities,supplies,exception,match",
    [
        ([True], [[1.0]], [1.0], [1.0], TypeError, "booleans"),
        ([1.0], [[True]], [1.0], [1.0], TypeError, "booleans"),
        ([1.0], [[1.0]], [True], [1.0], TypeError, "booleans"),
        ([1.0], [[1.0]], [1.0], [True], TypeError, "booleans"),
        ([1.0], [[1.0]], [0.0], [1.0], ValueError, "strictly positive"),
        ([1.0], [[0.9]], [1.0], [1.0], ValueError, "sum to one"),
        ([1.0], [[1.0]], [1.0], [-1.0], ValueError, "non-negative"),
    ],
)
def test_invalid_numeric_contracts_fail_closed(
    demands: object,
    ratios: object,
    priorities: object,
    supplies: object,
    exception: type[Exception],
    match: str,
) -> None:
    with pytest.raises(exception, match=match):
        solve(
            demands,
            ratios,
            priorities,
            supplies,
            restriction_intervals(1, 1),
        )


def test_zero_demands_and_supplies_produce_conservative_zero_result() -> None:
    result = solve(
        [0.0, 0.0],
        [[1.0, 0.0], [0.25, 0.75]],
        [1.0, 2.0],
        [0.0, 0.0],
        restriction_intervals(2, 2),
    )

    np.testing.assert_array_equal(result.movement_flows, np.zeros((2, 2)))
    np.testing.assert_array_equal(result.incoming_flows, np.zeros(2))
    np.testing.assert_array_equal(result.outgoing_flows, np.zeros(2))
    assert result.residual == 0.0
    assert result.iterations == 0

def test_partial_fifo_result_rejects_nonfinite_aggregate_sums() -> None:
    with pytest.raises(ValueError, match="aggregate sums.*finite"):
        PartialFIFOFlowResult(
            movement_flows=np.array([[1.0e308], [1.0e308]]),
            incoming_flows=np.array([1.0e308, 1.0e308]),
            outgoing_flows=np.array([1.0e308]),
            residual=0.0,
            active_constraints=(),
            iterations=0,
        )

def test_partial_fifo_result_rejects_sub_absolute_floor_row_forgery() -> None:
    incoming = _at_ulp_offset(1.0, 18)
    with pytest.raises(ValueError, match="row sums"):
        PartialFIFOFlowResult(
            movement_flows=np.array([[1.0]]),
            incoming_flows=np.array([incoming]),
            outgoing_flows=np.array([1.0]),
            residual=incoming - 1.0,
            active_constraints=(),
            iterations=0,
        )


def test_partial_fifo_result_buffer_cannot_be_made_writeable() -> None:
    result = PartialFIFOFlowResult(
        movement_flows=np.array([[1.0]]),
        incoming_flows=np.array([1.0]),
        outgoing_flows=np.array([1.0]),
        residual=0.0,
        active_constraints=(),
        iterations=0,
    )

    with pytest.raises(ValueError):
        result.movement_flows.setflags(write=True)

def test_partial_fifo_result_rejects_impossible_metadata() -> None:
    result = solve(
        [1.0],
        [[1.0]],
        [1.0],
        [1.0],
        restriction_intervals(1, 1),
    )

    for changes, message in (
        ({"active_constraints": ("unknown[0]",)}, "valid constraint labels"),
        ({"active_constraints": ("outgoing_supply[1]",)}, "out-of-range"),
        (
            {
                "active_constraints": (
                    "outgoing_supply[0]",
                    "outgoing_supply[0]",
                )
            },
            "duplicate",
        ),
        ({"iterations": 3}, "feasible range"),
    ):
        with pytest.raises(ValueError, match=message):
            replace(result, **changes)
