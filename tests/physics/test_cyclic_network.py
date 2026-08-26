from __future__ import annotations

import numpy as np
import pytest

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.network import (
    DAGNetworkCTM,
    NetworkJunction,
    NetworkLink,
    SynchronousNetworkCTM,
)


def _link(link_id: str, upstream: str | None, downstream: str | None) -> NetworkLink:
    return NetworkLink(
        link_id=link_id,
        fd=TriangularFundamentalDiagram(1.0, 0.5, 1.0),
        length=1.0,
        n_cells=4,
        upstream_node=upstream,
        downstream_node=downstream,
    )


def _loop_network() -> SynchronousNetworkCTM:
    links = (
        _link("source", None, "a"),
        _link("ab", "a", "b"),
        _link("ba", "b", "a"),
        _link("sink", "b", None),
    )
    junctions = (
        NetworkJunction(
            node_id="a",
            node_type="priority_merge",
            incoming_links=("source", "ba"),
            outgoing_links=("ab",),
            priorities=(2.0, 1.0),
        ),
        NetworkJunction(
            node_id="b",
            node_type="full_fifo_diverge",
            incoming_links=("ab",),
            outgoing_links=("ba", "sink"),
            turning_ratios=(0.25, 0.75),
        ),
    )
    return SynchronousNetworkCTM(
        links=links,
        junctions=junctions,
        dt=0.2,
        source_demands={"source": 0.25},
        sink_supplies={"sink": 1.0},
    )


def test_synchronous_network_accepts_a_reachable_directed_cycle() -> None:
    network = _loop_network()
    assert network.require_acyclic is False
    state = {
        "source": np.full(4, 0.35),
        "ab": np.full(4, 0.10),
        "ba": np.full(4, 0.05),
        "sink": np.full(4, 0.05),
    }
    result = network.run(state, steps=300)
    assert len(result.node_flow_history) == 300
    assert result.ledger.relative_balance_error <= 1.0e-12
    assert abs(result.ledger.cumulative_balance_residual) <= 1.0e-12
    for history in result.link_densities.values():
        assert np.all(history >= 0.0)
        assert np.all(history <= 1.0)


def test_cycle_interfaces_use_one_pre_step_state_and_conserve_mass() -> None:
    network = _loop_network()
    state = {
        "source": np.full(4, 0.20),
        "ab": np.array([0.10, 0.10, 0.10, 0.40]),
        "ba": np.array([0.30, 0.30, 0.30, 0.20]),
        "sink": np.full(4, 0.05),
    }
    flow = network.compute_flows(state)
    fd = network.links[0].fd
    expected_ab_demand = float(fd.demand(state["ab"][-1]))
    expected_ba_supply = float(fd.supply(state["ba"][0]))
    node_b = flow.node_flows["b"]
    assert node_b.raw_incoming_demands[0] == pytest.approx(expected_ab_demand)
    assert node_b.raw_outgoing_supplies[0] == pytest.approx(expected_ba_supply)

    step = network.step(state)
    assert abs(step.balance_residual) <= 1.0e-12
    internal_out = float(flow.link_fluxes["ab"][-1])
    internal_in = float(flow.link_fluxes["ba"][0])
    assert internal_out == pytest.approx(node_b.result.incoming_flows[0])
    assert internal_in == pytest.approx(node_b.result.outgoing_flows[0])


def test_dag_compatibility_class_still_rejects_the_same_cycle() -> None:
    network = _loop_network()
    with pytest.raises(ValueError, match="directed and acyclic"):
        DAGNetworkCTM(
            links=network.links,
            junctions=network.junctions,
            dt=network.dt,
            source_demands=network.source_demands,
            sink_supplies=network.sink_supplies,
        )


def test_topology_mode_must_be_boolean() -> None:
    network = _loop_network()
    with pytest.raises(TypeError, match="require_acyclic must be boolean"):
        SynchronousNetworkCTM(
            links=network.links,
            junctions=network.junctions,
            dt=network.dt,
            source_demands=network.source_demands,
            sink_supplies=network.sink_supplies,
            require_acyclic=1,
        )
