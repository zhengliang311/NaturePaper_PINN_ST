from __future__ import annotations

import inspect

import numpy as np
import pytest

import cascade_pinn.reference.weighted_leximin as oracle_module
from cascade_pinn.physics.general_junction import general_full_fifo_junction
from cascade_pinn.reference.weighted_leximin import (
    ORACLE_COMPARISON_TOLERANCE,
    ORACLE_FORCED_FLOW_TOLERANCE,
    ORACLE_FREE_FLOW_TOLERANCE,
    weighted_leximin_full_fifo_oracle,
)


def _sparse_turning_matrix(
    rng: np.random.Generator,
    incoming_count: int,
    outgoing_count: int,
) -> np.ndarray:
    ratios = np.zeros((incoming_count, outgoing_count), dtype=np.float64)
    for incoming in range(incoming_count):
        support_size = int(rng.integers(1, outgoing_count + 1))
        support = rng.choice(outgoing_count, size=support_size, replace=False)
        ratios[incoming, support] = rng.dirichlet(np.ones(support_size))
    return ratios


def _normalized_error(left: np.ndarray, right: np.ndarray, scale: float) -> float:
    if scale == 0.0:
        return float(np.max(np.abs(left - right)))
    return float(np.max(np.abs(left - right)) / scale)


def test_oracle_source_has_no_production_physics_import_or_call() -> None:
    source = inspect.getsource(oracle_module)
    assert "cascade_pinn.physics" not in source
    assert "general_full_fifo_junction" not in source


def test_hierarchical_lp_matches_exact_demand_redistribution() -> None:
    result = weighted_leximin_full_fifo_oracle(
        incoming_demands=[10.0, 100.0],
        turning_ratios=[[1.0], [1.0]],
        priorities=[1.0, 1.0],
        outgoing_supplies=[60.0],
    )
    np.testing.assert_allclose(result.incoming_flows, [10.0, 50.0], atol=1.0e-8)
    assert result.level_members == ((0,), (1,))
    assert result.independence_scope == "ALGORITHMIC_CODE_PATH_ONLY"
    assert result.independent_human_replication is False


def test_hierarchical_lp_matches_unequal_priority_multioutput_solution() -> None:
    result = weighted_leximin_full_fifo_oracle(
        incoming_demands=[100.0, 100.0],
        turning_ratios=[[0.5, 0.5], [0.25, 0.75]],
        priorities=[1.0, 3.0],
        outgoing_supplies=[30.0, 60.0],
    )
    expected = np.array(
        [[120.0 / 11.0, 120.0 / 11.0], [180.0 / 11.0, 540.0 / 11.0]]
    )
    np.testing.assert_allclose(result.movement_flows, expected, atol=1.0e-8)


def test_zero_supply_and_simultaneous_events_are_not_ordered_arbitrarily() -> None:
    isolated = weighted_leximin_full_fifo_oracle(
        incoming_demands=[100.0, 100.0],
        turning_ratios=[[1.0, 0.0], [0.0, 1.0]],
        priorities=[1.0, 1.0],
        outgoing_supplies=[0.0, 100.0],
    )
    np.testing.assert_allclose(isolated.incoming_flows, [0.0, 100.0], atol=1.0e-8)

    simultaneous = weighted_leximin_full_fifo_oracle(
        incoming_demands=[2.0, 4.0],
        turning_ratios=[[1.0, 0.0], [0.0, 1.0]],
        priorities=[1.0, 3.0],
        outgoing_supplies=[0.25, 0.75],
    )
    np.testing.assert_allclose(simultaneous.incoming_flows, [0.25, 0.75], atol=1.0e-8)
    assert simultaneous.level_members == ((0, 1),)


def test_forced_flow_tolerance_is_strictly_inside_comparison_budget() -> None:
    assert ORACLE_FORCED_FLOW_TOLERANCE < ORACLE_COMPARISON_TOLERANCE
    assert ORACLE_FREE_FLOW_TOLERANCE == ORACLE_COMPARISON_TOLERANCE


def test_near_tie_above_comparison_tolerance_is_not_frozen_as_one_level() -> None:
    result = weighted_leximin_full_fifo_oracle(
        [1.0, 1.0 + 8.0e-8],
        np.eye(2),
        [1.0, 1.0],
        [2.0, 2.0],
    )
    np.testing.assert_allclose(
        result.incoming_flows,
        [1.0, 1.0 + 8.0e-8],
        rtol=0.0,
        atol=1.0e-12,
    )
    assert result.level_members == ((0,), (1,))


@pytest.mark.parametrize("delta", [1.0e-8, 2.0e-8, 4.0e-8])
@pytest.mark.parametrize("larger_index", [0, 1])
def test_near_tie_grey_band_fails_closed(delta: float, larger_index: int) -> None:
    demands = [1.0, 1.0]
    demands[larger_index] += delta
    with pytest.raises(FloatingPointError, match="normalized-flow classification"):
        weighted_leximin_full_fifo_oracle(
            demands,
            np.eye(2),
            [1.0, 1.0],
            [2.0, 2.0],
        )


def test_fixed_seed_dense_sparse_cross_scale_smoke_against_production() -> None:
    rng = np.random.default_rng(926_081)
    scales = (1.0e-14, 1.0e-7, 1.0, 1.0e7, 1.0e14)
    maximum_error = 0.0
    for trial in range(128):
        incoming_count = int(rng.integers(2, 4))
        outgoing_count = int(rng.integers(2, 4))
        scale = scales[trial % len(scales)]
        demands = scale * rng.uniform(0.1, 2.5, size=incoming_count)
        priorities = np.exp(rng.uniform(-2.0, 2.0, size=incoming_count))
        if trial % 2 == 0:
            ratios = rng.dirichlet(np.ones(outgoing_count), size=incoming_count)
        else:
            ratios = _sparse_turning_matrix(rng, incoming_count, outgoing_count)
        supplies = scale * rng.uniform(0.1, 3.0, size=outgoing_count)
        if trial % 8 == 2:
            demands[0] = 0.0
        if trial % 8 == 3:
            supplies[0] = 0.0
        if trial % 16 == 4:
            demands = scale * np.array([2.0, 4.0])
            priorities = np.array([1.0, 3.0])
            ratios = np.eye(2)
            supplies = scale * np.array([0.25, 0.75])

        reference = weighted_leximin_full_fifo_oracle(
            demands,
            ratios,
            priorities,
            supplies,
        )
        production = general_full_fifo_junction(
            demands,
            ratios,
            priorities,
            supplies,
        )
        maximum_error = max(
            maximum_error,
            _normalized_error(
                production.movement_flows,
                reference.movement_flows,
                reference.normalized_flow_scale,
            ),
        )
        assert reference.max_normalized_primal_residual <= 1.0e-9

    assert maximum_error <= ORACLE_COMPARISON_TOLERANCE


def test_active_priority_range_outside_frozen_oracle_contract_fails_closed() -> None:
    with pytest.raises(ValueError, match="priority dynamic range"):
        weighted_leximin_full_fifo_oracle(
            [1.0, 1.0],
            [[1.0], [1.0]],
            [1.0, 1.0e-13],
            [1.0],
        )


def test_inactive_extreme_priority_cannot_overflow_active_normalization() -> None:
    result = weighted_leximin_full_fifo_oracle(
        [0.0, 1.0],
        [[1.0], [1.0]],
        [1.0e300, 1.0e-300],
        [1.0],
    )
    np.testing.assert_allclose(result.incoming_flows, [0.0, 1.0])


def test_result_arrays_are_immutable() -> None:
    result = weighted_leximin_full_fifo_oracle(
        [1.0, 2.0],
        [[0.5, 0.5], [0.25, 0.75]],
        [1.0, 2.0],
        [2.0, 2.0],
    )
    with pytest.raises(ValueError, match="read-only"):
        result.movement_flows[0, 0] = 0.0
    with pytest.raises(ValueError, match="read-only"):
        result.incoming_flows[0] = 0.0
    with pytest.raises(ValueError, match="read-only"):
        result.outgoing_flows[0] = 0.0


@pytest.mark.parametrize(
    ("demands", "ratios", "priorities", "supplies", "error", "message"),
    [
        ([True], [[1.0]], [1.0], [1.0], TypeError, "booleans"),
        ([1.0], [[True]], [1.0], [1.0], TypeError, "booleans"),
        ([1.0], [[1.0]], [0.0], [1.0], ValueError, "strictly positive"),
        ([1.0], [[0.9]], [1.0], [1.0], ValueError, "sum to one"),
    ],
)
def test_invalid_oracle_inputs_fail_closed(
    demands: object,
    ratios: object,
    priorities: object,
    supplies: object,
    error: type[Exception],
    message: str,
) -> None:
    with pytest.raises(error, match=message):
        weighted_leximin_full_fifo_oracle(demands, ratios, priorities, supplies)
