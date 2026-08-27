from __future__ import annotations

import numpy as np
import pytest

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.network import (
    NetworkFluxResult,
    NetworkJunction,
    NetworkLink,
    NetworkNodeFlow,
    SynchronousNetworkCTM,
)
from cascade_pinn.physics.partial_fifo import PartialFIFOFlowResult


def _fd() -> TriangularFundamentalDiagram:
    # Capacity is exactly 100 flow units and dt/dx = 0.4 satisfies CFL.
    return TriangularFundamentalDiagram(1.0, 1.0, 200.0)


def _link(link_id: str, upstream: str | None, downstream: str | None) -> NetworkLink:
    return NetworkLink(link_id, _fd(), 1.0, 4, upstream, downstream)


def _exclusive_intervals(*, full_cross_fifo: bool = False) -> np.ndarray:
    intervals = np.zeros((1, 2, 2, 2), dtype=np.float64)
    intervals[0, 0, 0] = (0.0, 1.0)
    intervals[0, 1, 1] = (0.0, 1.0)
    if full_cross_fifo:
        intervals[0, 0, 1] = (0.0, 1.0)
        intervals[0, 1, 0] = (0.0, 1.0)
    return intervals


def _exclusive_network(*, partial: bool, factors: tuple[float, ...] = ()) -> SynchronousNetworkCTM:
    links = (
        _link("in", None, "b"),
        _link("blocked", "b", None),
        _link("free", "b", None),
    )
    if partial:
        node = NetworkJunction(
            node_id="b",
            node_type="mutual_restriction_partial_fifo",
            incoming_links=("in",),
            outgoing_links=("blocked", "free"),
            turning_ratios=((0.5, 0.5),),
            priorities=(1.0,),
            movement_capacity_factors=factors,
            mutual_restriction_intervals=_exclusive_intervals(),
        )
    else:
        node = NetworkJunction(
            node_id="b",
            node_type="full_fifo_diverge",
            incoming_links=("in",),
            outgoing_links=("blocked", "free"),
            turning_ratios=(0.5, 0.5),
            movement_capacity_factors=factors,
        )
    return SynchronousNetworkCTM(
        links=links,
        junctions=(node,),
        dt=0.1,
        source_demands={"in": 0.0},
        sink_supplies={"blocked": 100.0, "free": 100.0},
    )


def _exclusive_state() -> dict[str, np.ndarray]:
    return {
        "in": np.full(4, 100.0),
        "blocked": np.full(4, 200.0),
        "free": np.zeros(4),
    }


def _cycle_network(*, partial: bool) -> SynchronousNetworkCTM:
    links = (
        _link("source", None, "a"),
        _link("ab", "a", "b"),
        _link("ba", "b", "a"),
        _link("sink", "b", None),
    )
    merge = NetworkJunction(
        node_id="a",
        node_type="priority_merge",
        incoming_links=("source", "ba"),
        outgoing_links=("ab",),
        priorities=(1.0, 1.0),
    )
    if partial:
        split = NetworkJunction(
            node_id="b",
            node_type="mutual_restriction_partial_fifo",
            incoming_links=("ab",),
            outgoing_links=("ba", "sink"),
            turning_ratios=((0.5, 0.5),),
            priorities=(1.0,),
            mutual_restriction_intervals=_exclusive_intervals(),
        )
    else:
        split = NetworkJunction(
            node_id="b",
            node_type="full_fifo_diverge",
            incoming_links=("ab",),
            outgoing_links=("ba", "sink"),
            turning_ratios=(0.5, 0.5),
        )
    return SynchronousNetworkCTM(
        links=links,
        junctions=(merge, split),
        dt=0.1,
        source_demands={"source": 0.0},
        sink_supplies={"sink": 100.0},
    )


def test_exclusive_turn_is_zero_under_full_fifo_but_50_under_partial_fifo() -> None:
    state = _exclusive_state()
    full = _exclusive_network(partial=False).compute_flows(state)
    partial_network = _exclusive_network(partial=True)
    partial = partial_network.compute_flows(state)

    np.testing.assert_array_equal(
        full.node_flows["b"].result.outgoing_flows,
        [0.0, 0.0],
    )
    record = partial.node_flows["b"]
    assert isinstance(record.result, PartialFIFOFlowResult)
    np.testing.assert_array_equal(record.result.movement_flows, [[0.0, 50.0]])
    np.testing.assert_array_equal(record.result.outgoing_flows, [0.0, 50.0])
    assert partial.link_fluxes["in"][-1] == 50.0
    assert partial.link_fluxes["blocked"][0] == 0.0
    assert partial.link_fluxes["free"][0] == 50.0
    assert partial.node_topology["b"] == (
        "mutual_restriction_partial_fifo",
        ("in",),
        ("blocked", "free"),
    )
    assert record.mutual_restriction_intervals is not None
    assert record.mutual_restriction_intervals.flags.writeable is False

    step = partial_network.step(state)
    assert abs(step.balance_residual) <= 1.0e-12


def test_exclusive_turn_counterexample_persists_in_a_synchronous_cycle() -> None:
    state = {
        "source": np.zeros(4),
        "ab": np.full(4, 100.0),
        "ba": np.full(4, 200.0),
        "sink": np.zeros(4),
    }
    full = _cycle_network(partial=False).run(state, steps=8)
    partial = _cycle_network(partial=True).run(state, steps=8)

    full_first_four = np.asarray(
        [step["b"].result.outgoing_flows for step in full.node_flow_history[:4]]
    )
    partial_first_four = np.asarray(
        [step["b"].result.outgoing_flows for step in partial.node_flow_history[:4]]
    )
    np.testing.assert_array_equal(full_first_four, np.zeros((4, 2)))
    np.testing.assert_array_equal(
        partial_first_four,
        np.tile(np.array([0.0, 50.0]), (4, 1)),
    )
    assert full.ledger.relative_balance_error <= 1.0e-12
    assert partial.ledger.relative_balance_error <= 1.0e-12
    assert partial.link_endpoints["ba"] == ("b", "a")
    assert partial.node_topology["b"][0] == "mutual_restriction_partial_fifo"


def test_partial_fifo_factors_are_output_caps_without_changing_turning_ratios() -> None:
    network = _exclusive_network(partial=True, factors=(1.0, 0.5))
    record = network.compute_flows(_exclusive_state()).node_flows["b"]
    np.testing.assert_array_equal(record.result.outgoing_flows, [0.0, 25.0])
    np.testing.assert_array_equal(record.turning_ratios, [[0.5, 0.5]])
    np.testing.assert_array_equal(record.movement_capacity_factors, [1.0, 0.5])

    intervals = _exclusive_intervals()
    common = NetworkJunction(
        node_id="common",
        node_type="mutual_restriction_partial_fifo",
        incoming_links=("i0", "i1"),
        outgoing_links=("o0", "o1"),
        turning_ratios=((0.5, 0.5), (0.5, 0.5)),
        priorities=(1.0, 1.0),
        # Row-major (i0,o0),(i0,o1),(i1,o0),(i1,o1).
        movement_capacity_factors=(0.5, 1.0, 0.5, 1.0),
        mutual_restriction_intervals=np.repeat(intervals, 2, axis=0),
    )
    np.testing.assert_array_equal(
        common.factors_at(0.0).reshape(2, 2),
        [[0.5, 1.0], [0.5, 1.0]],
    )
    mxn = SynchronousNetworkCTM(
        links=(
            _link("i0", None, "common"),
            _link("i1", None, "common"),
            _link("o0", "common", None),
            _link("o1", "common", None),
        ),
        junctions=(common,),
        dt=0.1,
        source_demands={"i0": 0.0, "i1": 0.0},
        sink_supplies={"o0": 100.0, "o1": 100.0},
    )
    mxn_record = mxn.compute_flows(
        {
            "i0": np.full(4, 100.0),
            "i1": np.full(4, 100.0),
            "o0": np.zeros(4),
            "o1": np.zeros(4),
        }
    ).node_flows["common"]
    np.testing.assert_array_equal(
        mxn_record.effective_outgoing_supplies,
        [50.0, 100.0],
    )
    np.testing.assert_array_equal(
        mxn_record.result.movement_flows,
        [[25.0, 50.0], [25.0, 50.0]],
    )
    with pytest.raises(ValueError, match="must agree across inputs"):
        NetworkJunction(
            node_id="constant_mismatch",
            node_type="mutual_restriction_partial_fifo",
            incoming_links=("i0", "i1"),
            outgoing_links=("o0", "o1"),
            turning_ratios=((0.5, 0.5), (0.5, 0.5)),
            priorities=(1.0, 1.0),
            movement_capacity_factors=(1.0, 1.0, 0.5, 1.0),
            mutual_restriction_intervals=np.repeat(intervals, 2, axis=0),
        )
    dynamic_mismatch = NetworkJunction(
        node_id="dynamic_mismatch",
        node_type="mutual_restriction_partial_fifo",
        incoming_links=("i0", "i1"),
        outgoing_links=("o0", "o1"),
        turning_ratios=((0.5, 0.5), (0.5, 0.5)),
        priorities=(1.0, 1.0),
        movement_capacity_factors=(
            lambda _: 1.0,
            1.0,
            lambda _: 0.5,
            1.0,
        ),
        mutual_restriction_intervals=np.repeat(intervals, 2, axis=0),
    )
    with pytest.raises(ValueError, match="must agree across inputs"):
        dynamic_mismatch.factors_at(0.0)


def test_partial_fifo_contract_is_frozen_and_nested_results_are_revalidated() -> None:
    intervals = _exclusive_intervals()
    node = NetworkJunction(
        node_id="b",
        node_type="mutual_restriction_partial_fifo",
        incoming_links=("in",),
        outgoing_links=("blocked", "free"),
        turning_ratios=((0.5, 0.5),),
        priorities=(1.0,),
        mutual_restriction_intervals=intervals,
    )
    intervals[...] = 1.0
    np.testing.assert_array_equal(
        node.mutual_restriction_intervals,
        _exclusive_intervals(),
    )
    with pytest.raises(ValueError, match="diagonal intervals"):
        NetworkJunction(
            node_id="bad",
            node_type="mutual_restriction_partial_fifo",
            incoming_links=("in",),
            outgoing_links=("blocked", "free"),
            turning_ratios=((0.5, 0.5),),
            priorities=(1.0,),
            mutual_restriction_intervals=np.zeros((1, 2, 2, 2)),
        )

    flow = _exclusive_network(partial=True).compute_flows(_exclusive_state())
    record = flow.node_flows["b"]
    with pytest.raises(ValueError, match="frozen node inputs"):
        NetworkNodeFlow(
            node_id=record.node_id,
            node_type=record.node_type,
            incoming_links=record.incoming_links,
            outgoing_links=record.outgoing_links,
            raw_incoming_demands=record.raw_incoming_demands,
            raw_outgoing_supplies=record.raw_outgoing_supplies,
            effective_incoming_demands=record.effective_incoming_demands,
            effective_outgoing_supplies=record.effective_outgoing_supplies,
            movement_capacity_factors=record.movement_capacity_factors,
            result=record.result,
            turning_ratios=record.turning_ratios,
            priorities=record.priorities,
            mutual_restriction_intervals=_exclusive_intervals(
                full_cross_fifo=True
            ),
        )

    forged_topology = dict(flow.node_topology)
    forged_topology["b"] = (
        "full_fifo_diverge",
        ("in",),
        ("blocked", "free"),
    )
    with pytest.raises(ValueError, match="disagrees with node_topology"):
        NetworkFluxResult(
            link_fluxes=flow.link_fluxes,
            node_flows=flow.node_flows,
            source_inflows=flow.source_inflows,
            sink_outflows=flow.sink_outflows,
            time=flow.time,
            raw_source_demands=flow.raw_source_demands,
            raw_sink_supplies=flow.raw_sink_supplies,
            link_endpoints=flow.link_endpoints,
            node_topology=forged_topology,
            source_link_ids=flow.source_link_ids,
            sink_link_ids=flow.sink_link_ids,
        )

def _unchecked_dataclass_copy(instance: object, **changes: object) -> object:
    clone = object.__new__(type(instance))
    for name in getattr(instance, "__dataclass_fields__"):
        object.__setattr__(
            clone,
            name,
            changes[name] if name in changes else getattr(instance, name),
        )
    return clone


def test_outer_simulation_replay_rejects_partial_fifo_factor_forgery() -> None:
    network = _exclusive_network(partial=True)
    state = _exclusive_state()
    flow = network.compute_flows(state)
    record = flow.node_flows["b"]

    # This intentionally demonstrates the documented nesting boundary: without
    # link FD capacities a node/flux witness cannot infer the nominal 50-unit
    # oriented capacity, so it accepts the internally consistent but false pair
    # factor=0.5, effective supply=50.  The parent simulation must reject it.
    nested = NetworkNodeFlow(
        node_id=record.node_id,
        node_type=record.node_type,
        incoming_links=record.incoming_links,
        outgoing_links=record.outgoing_links,
        raw_incoming_demands=record.raw_incoming_demands,
        raw_outgoing_supplies=record.raw_outgoing_supplies,
        effective_incoming_demands=record.effective_incoming_demands,
        effective_outgoing_supplies=record.effective_outgoing_supplies,
        movement_capacity_factors=np.array([1.0, 0.5]),
        result=record.result,
        turning_ratios=record.turning_ratios,
        priorities=record.priorities,
        mutual_restriction_intervals=record.mutual_restriction_intervals,
    )
    NetworkFluxResult(
        link_fluxes=flow.link_fluxes,
        node_flows={"b": nested},
        source_inflows=flow.source_inflows,
        sink_outflows=flow.sink_outflows,
        time=flow.time,
        raw_source_demands=flow.raw_source_demands,
        raw_sink_supplies=flow.raw_sink_supplies,
        link_endpoints=flow.link_endpoints,
        node_topology=flow.node_topology,
        source_link_ids=flow.source_link_ids,
        sink_link_ids=flow.sink_link_ids,
    )

    valid = network.run(state, steps=1)
    forged = _unchecked_dataclass_copy(
        valid,
        node_flow_history=({"b": nested},),
    )
    with pytest.raises(
        ValueError,
        match="effective_outgoing_supplies disagrees with physics replay",
    ):
        forged.__post_init__()
