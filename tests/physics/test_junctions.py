from __future__ import annotations

import numpy as np
import pytest

from cascade_pinn.physics.junctions import full_fifo_diverge, priority_merge


def assert_conservative(result: object, *, atol: float = 2e-12) -> None:
    incoming = np.asarray(result.incoming_flows)
    outgoing = np.asarray(result.outgoing_flows)
    assert float(np.sum(incoming) - np.sum(outgoing)) == pytest.approx(0.0, abs=atol)
    assert result.residual == pytest.approx(0.0, abs=atol)


def test_full_fifo_diverge_analytic_receiving_limited_case() -> None:
    result = full_fifo_diverge(100.0, [0.6, 0.4], [30.0, 100.0])

    np.testing.assert_allclose(result.incoming_flows, [50.0])
    np.testing.assert_allclose(result.outgoing_flows, [30.0, 20.0])
    assert result.active_constraints == ("outgoing_supply[0]",)
    assert_conservative(result)


def test_full_fifo_diverge_under_saturated_and_zero_turning_cases() -> None:
    under = full_fifo_diverge(20.0, [0.6, 0.4], [100.0, 100.0])
    np.testing.assert_allclose(under.outgoing_flows, [12.0, 8.0])
    assert under.active_constraints == ("incoming_demand[0]",)

    zero_turn = full_fifo_diverge(100.0, [1.0, 0.0], [80.0, 0.0])
    np.testing.assert_allclose(zero_turn.incoming_flows, [80.0])
    np.testing.assert_allclose(zero_turn.outgoing_flows, [80.0, 0.0])
    assert zero_turn.active_constraints == ("outgoing_supply[0]",)
    assert_conservative(under)
    assert_conservative(zero_turn)


def test_full_fifo_diverge_complete_blockage() -> None:
    result = full_fifo_diverge(90.0, [0.25, 0.75], [50.0, 0.0])
    np.testing.assert_array_equal(result.incoming_flows, 0.0)
    np.testing.assert_array_equal(result.outgoing_flows, 0.0)
    assert "outgoing_supply[1]" in result.active_constraints
    assert_conservative(result)


def test_priority_merge_analytic_under_and_over_saturated_cases() -> None:
    under = priority_merge([10.0, 20.0], [1.0, 3.0], 50.0)
    np.testing.assert_allclose(under.incoming_flows, [10.0, 20.0])
    np.testing.assert_allclose(under.outgoing_flows, [30.0])
    assert under.active_constraints == ("incoming_demand[0]", "incoming_demand[1]")

    over = priority_merge([100.0, 100.0], [1.0, 3.0], 80.0)
    np.testing.assert_allclose(over.incoming_flows, [20.0, 60.0])
    np.testing.assert_allclose(over.outgoing_flows, [80.0])
    assert over.active_constraints == ("outgoing_supply[0]",)
    assert_conservative(under)
    assert_conservative(over)


def test_priority_merge_redistributes_unused_share() -> None:
    result = priority_merge([10.0, 100.0], [1.0, 1.0], 80.0)

    np.testing.assert_allclose(result.incoming_flows, [10.0, 70.0])
    np.testing.assert_allclose(result.outgoing_flows, [80.0])
    assert result.active_constraints == ("incoming_demand[0]", "outgoing_supply[0]")
    assert_conservative(result)

def test_priority_merge_respects_supply_at_sub_tolerance_flows() -> None:
    result = priority_merge([1.0e-13, 1.0e-13], [1.0, 1.0], 1.0e-14)

    np.testing.assert_allclose(result.incoming_flows, [5.0e-15, 5.0e-15], rtol=1e-14)
    np.testing.assert_allclose(result.outgoing_flows, [1.0e-14], rtol=1e-14)
    assert float(np.sum(result.incoming_flows)) <= 1.0e-14
    assert_conservative(result, atol=1.0e-28)



def test_priority_merge_complete_blockage_and_zero_demand() -> None:
    result = priority_merge([0.0, 30.0, 70.0], [2.0, 1.0, 3.0], 0.0)

    np.testing.assert_array_equal(result.incoming_flows, 0.0)
    np.testing.assert_array_equal(result.outgoing_flows, 0.0)
    assert "incoming_demand[0]" in result.active_constraints
    assert "outgoing_supply[0]" in result.active_constraints
    assert_conservative(result)


def test_priority_merge_is_permutation_and_common_scale_consistent() -> None:
    demands = np.array([5.0, 40.0, 70.0, 9.0])
    priorities = np.array([1.0, 2.0, 4.0, 1.5])
    permutation = np.array([2, 0, 3, 1])

    reference = priority_merge(demands, priorities, 77.0)
    permuted = priority_merge(demands[permutation], priorities[permutation], 77.0)
    scaled = priority_merge(demands, 17.0 * priorities, 77.0)
    restored = np.empty_like(permuted.incoming_flows)
    restored[permutation] = permuted.incoming_flows

    np.testing.assert_allclose(restored, reference.incoming_flows, rtol=1e-14, atol=1e-14)
    np.testing.assert_allclose(scaled.incoming_flows, reference.incoming_flows, atol=1e-14)
    assert_conservative(reference)
    assert_conservative(permuted)


@pytest.mark.parametrize(
    ("demand", "ratios", "supplies", "error"),
    [
        (-1.0, [0.5, 0.5], [1.0, 1.0], ValueError),
        (1.0, [0.2, 0.2], [1.0, 1.0], ValueError),
        (1.0, [0.5, 0.5], [1.0], ValueError),
        (1.0, [0.5, -0.5], [1.0, 1.0], ValueError),
        (1.0, [0.5, 0.5], [1.0, np.nan], ValueError),
        (True, [0.5, 0.5], [1.0, 1.0], TypeError),
    ],
)
def test_full_fifo_diverge_rejects_invalid_inputs(
    demand: float,
    ratios: list[float],
    supplies: list[float],
    error: type[Exception],
) -> None:
    with pytest.raises(error):
        full_fifo_diverge(demand, ratios, supplies)


@pytest.mark.parametrize(
    ("demands", "priorities", "supply", "error"),
    [
        ([-1.0, 1.0], [1.0, 1.0], 1.0, ValueError),
        ([1.0, 2.0], [1.0], 1.0, ValueError),
        ([1.0, 2.0], [0.0, 1.0], 1.0, ValueError),
        ([1.0, 2.0], [1.0, np.inf], 1.0, ValueError),
        ([1.0, 2.0], [1.0, 1.0], -1.0, ValueError),
        ([[1.0, 2.0]], [1.0, 1.0], 1.0, ValueError),
        ([True, False], [1.0, 1.0], 1.0, TypeError),
    ],
)
def test_priority_merge_rejects_invalid_inputs(
    demands: list[float],
    priorities: list[float],
    supply: float,
    error: type[Exception],
) -> None:
    with pytest.raises(error):
        priority_merge(demands, priorities, supply)


def test_result_arrays_are_immutable() -> None:
    result = priority_merge([10.0, 20.0], [1.0, 1.0], 20.0)
    with pytest.raises(ValueError):
        result.incoming_flows[0] = 99.0
    with pytest.raises(ValueError):
        result.outgoing_flows[0] = 99.0


def test_fixed_rng_property_loop_has_zero_hard_violations() -> None:
    rng = np.random.default_rng(20260825)
    for _ in range(500):
        n_out = int(rng.integers(1, 8))
        ratios = rng.dirichlet(np.ones(n_out))
        if n_out > 1 and rng.random() < 0.4:
            ratios[int(rng.integers(n_out))] = 0.0
            ratios /= np.sum(ratios)
        supplies = rng.uniform(0.0, 150.0, size=n_out)
        demand = float(rng.uniform(0.0, 250.0))
        diverge = full_fifo_diverge(demand, ratios, supplies)
        q_in = float(diverge.incoming_flows[0])
        assert q_in <= demand + 2e-12
        assert np.all(diverge.outgoing_flows <= supplies + 2e-12)
        np.testing.assert_allclose(diverge.outgoing_flows, ratios * q_in, atol=2e-12)
        assert_conservative(diverge)

        n_in = int(rng.integers(1, 8))
        demands = rng.uniform(0.0, 150.0, size=n_in)
        priorities = rng.lognormal(0.0, 1.5, size=n_in)
        receiving = float(rng.uniform(0.0, 300.0))
        merge = priority_merge(demands, priorities, receiving)
        assert np.all(merge.incoming_flows <= demands + 2e-12)
        assert float(merge.outgoing_flows[0]) <= receiving + 2e-12
        assert float(merge.outgoing_flows[0]) == pytest.approx(
            min(float(np.sum(demands)), receiving), abs=2e-11
        )
        assert_conservative(merge)
