from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from cascade_pinn.physics.general_junction import (
    GeneralJunctionFlowResult,
    general_full_fifo_junction,
)
from cascade_pinn.physics.junctions import full_fifo_diverge, priority_merge


_EVENT_ULP_OFFSETS = (-65, -63, -8, -1, 0, 1, 8, 63, 65)


def _at_ulp_offset(value: float, offset: int) -> float:
    result = float(value)
    direction = np.inf if offset > 0 else -np.inf
    for _ in range(abs(offset)):
        result = float(np.nextafter(result, direction))
    return result


def test_published_four_by_four_full_fifo_reference_table() -> None:
    """Reproduce Wright et al. (2017), Example 1, Table 2."""

    result = general_full_fifo_junction(
        incoming_demands=np.array([500.0, 2000.0, 800.0, 1700.0]),
        turning_ratios=np.array(
            [
                [0.0, 0.1, 0.3, 0.6],
                [0.05, 0.0, 0.15, 0.8],
                [0.125, 0.125, 0.0, 0.75],
                [1.0 / 17.0, 8.0 / 17.0, 8.0 / 17.0, 0.0],
            ]
        ),
        priorities=np.array([1000.0, 2000.0, 1000.0, 2000.0]),
        outgoing_supplies=np.array([1000.0, 2000.0, 1000.0, 2000.0]),
    )
    published = np.array(
        [
            [0.0, 50.0, 150.0, 300.0],
            [68.5, 0.0, 205.5, 1096.0],
            [100.0, 100.0, 0.0, 600.0],
            [80.6, 644.5, 644.5, 0.0],
        ]
    )
    rounding_tolerances = np.array(
        [
            [1.0e-12, 0.5, 0.5, 0.5],
            [0.05, 1.0e-12, 0.05, 0.5],
            [0.5, 0.5, 1.0e-12, 0.5],
            [0.05, 0.05, 0.05, 1.0e-12],
        ]
    )
    deviation = np.abs(result.movement_flows - published)
    assert np.all(deviation <= rounding_tolerances)
    assert result.outgoing_flows[2] == pytest.approx(1000.0)
    assert result.conservation_residual == pytest.approx(0.0, abs=1.0e-12)


def test_general_solver_reduces_to_full_fifo_diverge() -> None:
    result = general_full_fifo_junction(
        incoming_demands=[100.0],
        turning_ratios=[[0.25, 0.75]],
        priorities=[7.0],
        outgoing_supplies=[100.0, 30.0],
    )
    assert np.allclose(result.incoming_flows, [40.0])
    assert np.allclose(result.outgoing_flows, [10.0, 30.0])
    assert np.allclose(result.movement_flows, [[10.0, 30.0]])
    assert result.active_constraints == ("outgoing_supply[1]",)


def test_general_solver_reduces_to_priority_merge_with_redistribution() -> None:
    result = general_full_fifo_junction(
        incoming_demands=[10.0, 100.0],
        turning_ratios=[[1.0], [1.0]],
        priorities=[1.0, 1.0],
        outgoing_supplies=[60.0],
    )
    assert np.allclose(result.incoming_flows, [10.0, 50.0])
    assert np.allclose(result.outgoing_flows, [60.0])
    assert result.active_constraints == (
        "incoming_demand[0]",
        "outgoing_supply[0]",
    )

def test_reductions_match_elementary_solvers_over_random_cases() -> None:
    rng = np.random.default_rng(11873)
    for trial in range(120):
        outgoing_count = int(rng.integers(1, 7))
        demand = float(rng.uniform(0.0, 2500.0))
        ratios = rng.dirichlet(np.ones(outgoing_count))
        supplies = rng.uniform(0.0, 2500.0, size=outgoing_count)
        if trial % 12 == 0:
            supplies[trial % outgoing_count] = 0.0
        reference = full_fifo_diverge(demand, ratios, supplies)
        general = general_full_fifo_junction(
            [demand],
            ratios[None, :],
            [float(rng.uniform(0.1, 10.0))],
            supplies,
        )
        np.testing.assert_allclose(
            general.incoming_flows,
            reference.incoming_flows,
            rtol=1.0e-12,
            atol=1.0e-10,
        )
        np.testing.assert_allclose(
            general.outgoing_flows,
            reference.outgoing_flows,
            rtol=1.0e-12,
            atol=1.0e-10,
        )

    for trial in range(120):
        incoming_count = int(rng.integers(1, 8))
        demands = rng.uniform(0.0, 2500.0, size=incoming_count)
        priorities = np.exp(rng.uniform(-4.0, 4.0, size=incoming_count))
        supply = 0.0 if trial % 12 == 0 else float(rng.uniform(0.0, 3500.0))
        reference = priority_merge(demands, priorities, supply)
        general = general_full_fifo_junction(
            demands,
            np.ones((incoming_count, 1)),
            priorities,
            [supply],
        )
        np.testing.assert_allclose(
            general.incoming_flows,
            reference.incoming_flows,
            rtol=1.0e-12,
            atol=1.0e-10,
        )
        np.testing.assert_allclose(
            general.outgoing_flows,
            reference.outgoing_flows,
            rtol=1.0e-12,
            atol=1.0e-10,
        )


def test_unequal_priorities_control_an_overlapping_multioutput_bottleneck() -> None:
    result = general_full_fifo_junction(
        incoming_demands=[100.0, 100.0],
        turning_ratios=[[0.5, 0.5], [0.25, 0.75]],
        priorities=[1.0, 3.0],
        outgoing_supplies=[30.0, 60.0],
    )
    expected_movement = np.array(
        [[120.0 / 11.0, 120.0 / 11.0], [180.0 / 11.0, 540.0 / 11.0]]
    )
    np.testing.assert_allclose(result.movement_flows, expected_movement, atol=1.0e-12)
    np.testing.assert_allclose(
        result.incoming_flows, [240.0 / 11.0, 720.0 / 11.0], atol=1.0e-12
    )
    np.testing.assert_allclose(result.outgoing_flows, [300.0 / 11.0, 60.0])
    assert result.active_constraints == ("outgoing_supply[1]",)


def test_full_fifo_freezes_only_inputs_using_a_saturated_output() -> None:
    result = general_full_fifo_junction(
        incoming_demands=[100.0, 100.0],
        turning_ratios=[[1.0, 0.0], [0.0, 1.0]],
        priorities=[1.0, 1.0],
        outgoing_supplies=[0.0, 100.0],
    )
    assert np.allclose(result.incoming_flows, [0.0, 100.0])
    assert np.allclose(result.outgoing_flows, [0.0, 100.0])
def test_zero_time_event_does_not_erase_an_unrelated_tiny_demand() -> None:
    result = general_full_fifo_junction(
        incoming_demands=[1.0, 1.0e-14],
        turning_ratios=[[1.0, 0.0], [0.0, 1.0]],
        priorities=[1.0, 1.0],
        outgoing_supplies=[0.0, 1.0],
    )
    np.testing.assert_allclose(result.incoming_flows, [0.0, 1.0e-14], atol=0.0)
    np.testing.assert_allclose(result.outgoing_flows, [0.0, 1.0e-14], atol=0.0)


def test_tiny_turning_fraction_is_not_marked_saturated_before_its_event() -> None:
    result = general_full_fifo_junction(
        incoming_demands=[0.1, 100.0],
        turning_ratios=[[1.0, 0.0], [1.0 - 1.0e-16, 1.0e-16]],
        priorities=[1.0, 1.0],
        outgoing_supplies=[1.0e6, 1.0e-14],
    )
    np.testing.assert_allclose(result.incoming_flows, [0.1, 100.0], rtol=1.0e-13)
    assert result.outgoing_flows[1] == pytest.approx(1.0e-14, rel=1.0e-13)


@pytest.mark.parametrize("supply_offset", _EVENT_ULP_OFFSETS)
def test_exact_ratio_ordering_preserves_only_true_atomic_events(
    supply_offset: int,
) -> None:
    demands = np.array([0.9, 0.9, *([10.0] * 8)])
    ratios = np.zeros((10, 2), dtype=np.float64)
    ratios[:2, 0] = 1.0
    ratios[2:, 1] = 1.0
    priorities = np.ones(10, dtype=np.float64)
    supplies = np.array([_at_ulp_offset(1.8, supply_offset), 100.0])

    # At offset zero, 0.9/0.1 and 1.8/0.2 are the same exact represented
    # rational even though their numerator/denominator pairs differ.  At +1
    # ULP, ordinary binary64 division still rounds both candidates to 9.0,
    # despite the receiving event being strictly later.
    if supply_offset == 1:
        assert demands[0] / 0.1 == supplies[0] / 0.2 == 9.0

    result = general_full_fifo_junction(demands, ratios, priorities, supplies)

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


def test_strictly_later_receiving_event_cannot_trigger_full_fifo() -> None:
    demands = np.array([1.0, 1.0])
    ratios = np.array([[1.0, 0.0], [1.0e-15, 1.0 - 1.0e-15]])
    priorities = np.array([1.0, 1.0e-8])
    supplies = np.array([
        (1.0 + 1.0e-23) * (1.0 + 1.0e-14),
        10.0,
    ])

    result = general_full_fifo_junction(demands, ratios, priorities, supplies)

    expected = demands[:, None] * ratios
    np.testing.assert_allclose(result.movement_flows, expected, rtol=4.0e-15, atol=0.0)
    assert result.outgoing_flows[0] < supplies[0]
    assert "outgoing_supply[0]" not in result.active_constraints

def test_inactive_extreme_priority_does_not_rescale_the_active_problem() -> None:
    result = general_full_fifo_junction(
        incoming_demands=[0.0, 1.0e20],
        turning_ratios=[[1.0], [1.0]],
        priorities=[1.0e300, 1.0],
        outgoing_supplies=[1.0e20],
    )
    np.testing.assert_allclose(result.incoming_flows, [0.0, 1.0e20])
    np.testing.assert_allclose(result.outgoing_flows, [1.0e20])


def test_flow_scale_equivariance_spans_twenty_eight_orders_of_magnitude() -> None:
    demands = np.array([0.3, 1.7, 0.9])
    ratios = np.array([[0.8, 0.2], [0.25, 0.75], [0.6, 0.4]])
    priorities = np.array([1.0, 5.0, 2.0])
    supplies = np.array([0.8, 1.1])
    reference = general_full_fifo_junction(
        demands, ratios, priorities, supplies
    )
    for scale in (1.0e-14, 1.0e-7, 1.0e7, 1.0e14):
        scaled = general_full_fifo_junction(
            scale * demands,
            ratios,
            priorities,
            scale * supplies,
        )
        np.testing.assert_allclose(
            scaled.movement_flows / scale,
            reference.movement_flows,
            rtol=2.0e-13,
            atol=2.0e-15,
        )


def test_priority_common_scale_and_link_permutations_do_not_change_physics() -> None:
    demands = np.array([80.0, 120.0, 60.0])
    ratios = np.array([[0.7, 0.3], [0.2, 0.8], [0.5, 0.5]])
    priorities = np.array([2.0, 5.0, 3.0])
    supplies = np.array([75.0, 90.0])
    reference = general_full_fifo_junction(demands, ratios, priorities, supplies)
    scaled = general_full_fifo_junction(demands, ratios, 1.0e9 * priorities, supplies)
    assert np.allclose(scaled.movement_flows, reference.movement_flows)

    input_order = np.array([2, 0, 1])
    output_order = np.array([1, 0])
    permuted = general_full_fifo_junction(
        demands[input_order],
        ratios[input_order][:, output_order],
        priorities[input_order],
        supplies[output_order],
    )
    restored_inputs = np.empty_like(permuted.movement_flows)
    restored_inputs[input_order] = permuted.movement_flows
    restored = np.empty_like(restored_inputs)
    restored[:, output_order] = restored_inputs
    assert np.allclose(restored, reference.movement_flows)


def test_random_stress_preserves_turning_fractions_constraints_and_maximality() -> None:
    rng = np.random.default_rng(20260825)
    for _ in range(250):
        incoming_count = int(rng.integers(1, 7))
        outgoing_count = int(rng.integers(1, 6))
        scale = 10.0 ** rng.uniform(-14.0, 14.0)
        demands = scale * rng.uniform(0.0, 2.5, size=incoming_count)
        ratios = rng.dirichlet(np.ones(outgoing_count), size=incoming_count)
        priorities = np.exp(rng.uniform(-4.0, 4.0, size=incoming_count))
        supplies = scale * rng.uniform(0.0, 3.0, size=outgoing_count)
        result = general_full_fifo_junction(
            demands,
            ratios,
            priorities,
            supplies,
        )
        tolerance = 2.0e-12 * scale
        assert np.all(result.incoming_flows >= 0.0)
        assert np.all(result.incoming_flows <= demands + tolerance)
        assert np.all(result.outgoing_flows <= supplies + tolerance)
        assert np.allclose(
            result.movement_flows,
            result.incoming_flows[:, None] * ratios,
            rtol=1.0e-13,
            atol=tolerance,
        )
        assert abs(result.conservation_residual) <= tolerance
        saturated_outputs = np.isclose(
            result.outgoing_flows,
            supplies,
            rtol=1.0e-11,
            atol=tolerance,
        )
        unsatisfied_inputs = result.incoming_flows < demands - tolerance
        for index in np.flatnonzero(unsatisfied_inputs):
            assert np.any((ratios[index] > 0.0) & saturated_outputs)
        assert result.iterations <= incoming_count + outgoing_count


@pytest.mark.parametrize(
    ("demands", "ratios", "priorities", "supplies", "message"),
    [
        ([1.0], [[0.2, 0.2]], [1.0], [1.0, 1.0], "sum to one"),
        ([1.0], [[1.0]], [0.0], [1.0], "strictly positive"),
        ([1.0], [[1.0, 0.0]], [1.0], [1.0], "shape"),
        ([1.0], [[1.0]], [1.0, 2.0], [1.0], "identical shape"),
        ([1.0], [[1.0]], [1.0], [-1.0], "non-negative"),
        ([True], [[1.0]], [1.0], [1.0], "booleans"),
        ([True, 1.0], [[1.0], [1.0]], [1.0, 1.0], [1.0], "booleans"),
        ([1.0], [[True, 0.0]], [1.0], [1.0, 1.0], "booleans"),
        ([1.0, 1.0], [[1.0], [1.0]], [True, 1.0], [1.0], "booleans"),
    ],
)
def test_general_solver_rejects_invalid_contracts(
    demands: list[float],
    ratios: list[list[float]],
    priorities: list[float],
    supplies: list[float],
    message: str,
) -> None:
    with pytest.raises((TypeError, ValueError), match=message):
        general_full_fifo_junction(demands, ratios, priorities, supplies)


def test_results_are_immutable() -> None:
    result = general_full_fifo_junction(
        [10.0, 20.0],
        [[0.5, 0.5], [0.25, 0.75]],
        [1.0, 2.0],
        [100.0, 100.0],
    )
    with pytest.raises(ValueError, match="read-only"):
        result.movement_flows[0, 0] = 99.0
    with pytest.raises(ValueError):
        result.movement_flows.setflags(write=True)

def test_result_rejects_small_scale_aggregate_mismatch() -> None:
    result = general_full_fifo_junction(
        [1.0e-14],
        [[0.5, 0.5]],
        [1.0],
        [1.0, 1.0],
    )
    forged_incoming = np.array(result.incoming_flows, copy=True)
    forged_incoming[0] += 1.0e-13

    with pytest.raises(ValueError, match="row sums"):
        replace(result, incoming_flows=forged_incoming)


def test_result_rejects_residual_inconsistent_with_aggregate_flows() -> None:
    result = general_full_fifo_junction(
        [1.0e-14],
        [[1.0]],
        [1.0],
        [1.0],
    )

    with pytest.raises(ValueError, match="residual.*inconsistent"):
        replace(result, residual=1.0e-13)

def test_general_result_rejects_nonfinite_aggregate_sums() -> None:
    with pytest.raises(ValueError, match="aggregate sums.*finite"):
        GeneralJunctionFlowResult(
            movement_flows=np.array([[1.0e308], [1.0e308]]),
            incoming_flows=np.array([1.0e308, 1.0e308]),
            outgoing_flows=np.array([1.0e308]),
            residual=0.0,
            active_constraints=(),
            iterations=0,
        )

def test_general_result_rejects_sub_absolute_floor_row_forgery() -> None:
    incoming = _at_ulp_offset(1.0, 18)
    with pytest.raises(ValueError, match="row sums"):
        GeneralJunctionFlowResult(
            movement_flows=np.array([[1.0]]),
            incoming_flows=np.array([incoming]),
            outgoing_flows=np.array([1.0]),
            residual=incoming - 1.0,
            active_constraints=(),
            iterations=0,
        )

def test_general_solver_fails_closed_when_positive_turning_flow_underflows() -> None:
    with pytest.raises(
        FloatingPointError,
        match="positive general-junction movement underflows",
    ):
        general_full_fifo_junction(
            incoming_demands=[1.0e-300],
            turning_ratios=[[1.0e-100, 1.0]],
            priorities=[1.0],
            outgoing_supplies=[1.0, 1.0],
        )

def test_general_result_rejects_impossible_metadata() -> None:
    result = general_full_fifo_junction([1.0], [[1.0]], [1.0], [1.0])

    for changes, message in (
        ({"active_constraints": ("unknown[0]",)}, "valid constraint labels"),
        ({"active_constraints": ("incoming_demand[1]",)}, "out-of-range"),
        (
            {
                "active_constraints": (
                    "incoming_demand[0]",
                    "incoming_demand[0]",
                )
            },
            "duplicate",
        ),
        ({"iterations": 3}, "feasible range"),
    ):
        with pytest.raises(ValueError, match=message):
            replace(result, **changes)
