from __future__ import annotations

import numpy as np
import pytest

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.network import DAGNetworkCTM, NetworkJunction, NetworkLink


def make_fd() -> TriangularFundamentalDiagram:
    return TriangularFundamentalDiagram(1.0, 0.5, 1.0)


def make_link(
    link_id: str,
    upstream: str | None,
    downstream: str | None,
    *,
    length: float = 1.0,
    n_cells: int = 4,
) -> NetworkLink:
    return NetworkLink(
        link_id=link_id,
        fd=make_fd(),
        length=length,
        n_cells=n_cells,
        upstream_node=upstream,
        downstream_node=downstream,
    )


def make_one_to_one(
    *,
    factor: object = 1.0,
    source_demand: object = 0.0,
    sink_supply: object = 0.0,
    dt: float = 0.2,
) -> DAGNetworkCTM:
    links = (
        make_link("up", None, "j"),
        make_link("down", "j", None),
    )
    node = NetworkJunction(
        node_id="j",
        node_type="one_to_one",
        incoming_links=("up",),
        outgoing_links=("down",),
        movement_capacity_factors=(factor,),
    )
    return DAGNetworkCTM(
        links=links,
        junctions=(node,),
        dt=dt,
        source_demands={"up": source_demand},
        sink_supplies={"down": sink_supply},
    )


def test_one_to_one_fixed_signal_factor_caps_the_movement() -> None:
    network = make_one_to_one(factor=0.5)
    state = {"up": np.full(4, 0.6), "down": np.full(4, 0.1)}

    result = network.compute_flows(state)
    flow = result.node_flows["j"].result.incoming_flows[0]

    assert flow == pytest.approx(0.5 * make_fd().capacity)
    assert result.link_fluxes["up"][-1] == pytest.approx(flow)
    assert result.link_fluxes["down"][0] == pytest.approx(flow)


def test_signal_shutdown_and_recovery_are_evaluated_on_the_time_grid() -> None:
    def signal_factor(time: float) -> float:
        return 0.0 if time < 0.4 else 1.0

    network = make_one_to_one(factor=signal_factor)
    result = network.run(
        {"up": np.full(4, 0.2), "down": np.full(4, 0.05)},
        steps=4,
    )
    node_flows = [
        float(step["j"].result.incoming_flows[0]) for step in result.node_flow_history
    ]

    assert node_flows[:2] == [0.0, 0.0]
    assert node_flows[2] > 0.0
    np.testing.assert_allclose(
        result.node_flow_history[2]["j"].movement_capacity_factors,
        [1.0],
    )


def test_full_fifo_diverge_propagates_a_blocked_used_exit_to_all_movements() -> None:
    links = (
        make_link("in", None, "d"),
        make_link("left", "d", None),
        make_link("right", "d", None),
    )
    node = NetworkJunction(
        node_id="d",
        node_type="full_fifo_diverge",
        incoming_links=("in",),
        outgoing_links=("left", "right"),
        turning_ratios=(0.5, 0.5),
    )
    network = DAGNetworkCTM(
        links=links,
        junctions=(node,),
        dt=0.2,
        source_demands={"in": 0.0},
        sink_supplies={"left": 0.0, "right": 0.0},
    )
    state = {
        "in": np.full(4, 0.3),
        "left": np.full(4, 0.1),
        "right": np.ones(4),
    }

    flow = network.compute_flows(state).node_flows["d"].result

    np.testing.assert_array_equal(flow.incoming_flows, 0.0)
    np.testing.assert_array_equal(flow.outgoing_flows, 0.0)
    assert flow.conservation_residual == 0.0


def test_priority_merge_respects_priorities_and_receiving_supply() -> None:
    links = (
        make_link("a", None, "m"),
        make_link("b", None, "m"),
        make_link("out", "m", None),
    )
    node = NetworkJunction(
        node_id="m",
        node_type="priority_merge",
        incoming_links=("a", "b"),
        outgoing_links=("out",),
        priorities=(1.0, 3.0),
    )
    network = DAGNetworkCTM(
        links=links,
        junctions=(node,),
        dt=0.2,
        source_demands={"a": 0.0, "b": 0.0},
        sink_supplies={"out": 0.0},
    )
    state = {
        "a": np.full(4, 0.6),
        "b": np.full(4, 0.6),
        "out": np.full(4, 0.6),
    }

    result = network.compute_flows(state).node_flows["m"].result

    np.testing.assert_allclose(result.incoming_flows, [0.05, 0.15], atol=2e-15)
    np.testing.assert_allclose(result.outgoing_flows, [0.2], atol=2e-15)
    assert result.conservation_residual == 0.0


def test_valid_multinode_merge_then_diverge_dag_updates_synchronously() -> None:
    links = (
        make_link("source_a", None, "merge"),
        make_link("source_b", None, "merge"),
        make_link("trunk", "merge", "diverge"),
        make_link("sink_a", "diverge", None),
        make_link("sink_b", "diverge", None),
    )
    merge = NetworkJunction(
        node_id="merge",
        node_type="priority_merge",
        incoming_links=("source_a", "source_b"),
        outgoing_links=("trunk",),
        priorities=(1.0, 1.0),
    )
    diverge = NetworkJunction(
        node_id="diverge",
        node_type="full_fifo_diverge",
        incoming_links=("trunk",),
        outgoing_links=("sink_a", "sink_b"),
        turning_ratios=(0.4, 0.6),
    )
    network = DAGNetworkCTM(
        links=links,
        junctions=(merge, diverge),
        dt=0.2,
        source_demands={"source_a": 0.0, "source_b": 0.0},
        sink_supplies={"sink_a": 0.0, "sink_b": 0.0},
    )
    initial = {
        "source_a": np.full(4, 0.2),
        "source_b": np.full(4, 0.2),
        "trunk": np.full(4, 0.2),
        "sink_a": np.full(4, 0.1),
        "sink_b": np.full(4, 0.1),
    }

    result = network.run(initial, steps=40)

    assert set(result.node_flow_history[0]) == {"merge", "diverge"}
    first_merge = result.node_flow_history[0]["merge"].result
    first_diverge = result.node_flow_history[0]["diverge"].result
    assert float(np.sum(first_merge.incoming_flows)) == pytest.approx(
        first_merge.outgoing_flows[0]
    )
    assert first_diverge.incoming_flows[0] == pytest.approx(
        float(np.sum(first_diverge.outgoing_flows))
    )
    assert result.ledger.final_mass == pytest.approx(
        result.ledger.initial_mass,
        abs=2e-12,
    )


def test_finite_receiving_storage_creates_spillback_into_the_upstream_link() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.0)
    initial = {"up": np.full(4, 0.05), "down": np.full(4, 0.05)}

    result = network.run(initial, steps=80)
    junction_flows = np.asarray(
        [step["j"].result.incoming_flows[0] for step in result.node_flow_history]
    )

    assert result.link_densities["down"][-1, 0] > make_fd().critical_density
    assert result.link_densities["up"][-1, 0] > initial["up"][0]
    assert junction_flows[-1] < junction_flows[0]
    assert np.min(result.link_densities["up"]) >= 0.0
    assert np.max(result.link_densities["down"]) <= make_fd().jam_density


def test_heterogeneous_link_lengths_preserve_whole_network_mass_ledger() -> None:
    links = (
        make_link("up", None, "j", length=1.0, n_cells=4),
        make_link("down", "j", None, length=2.0, n_cells=4),
    )
    node = NetworkJunction(
        node_id="j",
        node_type="one_to_one",
        incoming_links=("up",),
        outgoing_links=("down",),
    )
    network = DAGNetworkCTM(
        links=links,
        junctions=(node,),
        dt=0.2,
        source_demands={"up": 0.25},
        sink_supplies={"down": 0.15},
    )

    result = network.run({"up": 0.1, "down": 0.2}, steps=120)
    ledger = result.ledger

    assert ledger.final_mass == pytest.approx(
        ledger.initial_mass + ledger.cumulative_inflow_mass - ledger.cumulative_outflow_mass,
        abs=2e-12,
    )
    assert ledger.cumulative_source_mass == 0.0
    assert ledger.relative_balance_error < 1e-11
    assert max(abs(step.balance_residual) for step in ledger.steps) < 2e-15


def test_general_full_fifo_mxn_is_integrated_and_conservative() -> None:
    links = (
        make_link("in_a", None, "x"),
        make_link("in_b", None, "x"),
        make_link("out_a", "x", None),
        make_link("out_b", "x", None),
    )
    node = NetworkJunction(
        node_id="x",
        node_type="general_full_fifo",
        incoming_links=("in_a", "in_b"),
        outgoing_links=("out_a", "out_b"),
        turning_ratios=((0.8, 0.2), (0.2, 0.8)),
        priorities=(1.0, 1.0),
    )
    network = DAGNetworkCTM(
        links=links,
        junctions=(node,),
        dt=0.2,
        source_demands={"in_a": 0.12, "in_b": 0.18},
        sink_supplies={"out_a": 0.11, "out_b": 0.17},
    )
    initial = {
        "in_a": np.full(4, 0.6),
        "in_b": np.full(4, 0.6),
        "out_a": np.full(4, 0.8),
        "out_b": np.full(4, 0.1),
    }

    first = network.compute_flows(initial).node_flows["x"].result
    np.testing.assert_allclose(first.incoming_flows, [0.1, 0.1], atol=2e-15)
    np.testing.assert_allclose(first.outgoing_flows, [0.1, 0.1], atol=2e-15)
    np.testing.assert_allclose(
        first.movement_flows,
        [[0.08, 0.02], [0.02, 0.08]],
        atol=2e-15,
    )
    result = network.run(initial, steps=30)
    analytical_step = network.step(initial)
    assert analytical_step.flows.source_inflows == pytest.approx(
        {"in_a": 0.12, "in_b": 0.18}, abs=1.0e-12
    )
    assert analytical_step.flows.sink_outflows == pytest.approx(
        {"out_a": 0.11, "out_b": 0.10}, abs=1.0e-12
    )
    assert analytical_step.mass_after - analytical_step.mass_before == pytest.approx(
        0.018, abs=1.0e-12
    )
    ledger = result.ledger
    expected_final_mass = (
        ledger.initial_mass
        + ledger.cumulative_inflow_mass
        - ledger.cumulative_outflow_mass
        + ledger.cumulative_source_mass
    )
    assert ledger.final_mass == pytest.approx(
        expected_final_mass,
        abs=2e-12,
    )
    assert ledger.cumulative_inflow_mass > 0.0
    assert result.source_inflows["in_a"][0] == pytest.approx(0.12)
    assert result.source_inflows["in_b"][0] == pytest.approx(0.18)
    assert result.sink_outflows["out_a"][0] == pytest.approx(0.11)
    assert result.sink_outflows["out_b"][0] == pytest.approx(0.10)
    history_inflow_mass = network.dt * sum(
        float(np.sum(values)) for values in result.source_inflows.values()
    )
    history_outflow_mass = network.dt * sum(
        float(np.sum(values)) for values in result.sink_outflows.values()
    )
    assert history_inflow_mass == pytest.approx(ledger.cumulative_inflow_mass)
    assert history_outflow_mass == pytest.approx(ledger.cumulative_outflow_mass)
    assert ledger.cumulative_outflow_mass > 0.0
    assert max(
        abs(flow["x"].result.conservation_residual)
        for flow in result.node_flow_history
    ) < 2e-15


def test_partial_fifo_and_uncontracted_general_nodes_are_explicitly_rejected() -> None:
    with pytest.raises(NotImplementedError, match="general_full_fifo"):
        NetworkJunction(
            node_id="x",
            node_type="general_mxn",
            incoming_links=("a", "b"),
            outgoing_links=("c", "d"),
            turning_ratios=((0.5, 0.5), (0.5, 0.5)),
            priorities=(1.0, 1.0),
        )

    with pytest.raises(NotImplementedError, match="partial FIFO"):
        NetworkJunction(
            node_id="x",
            node_type="full_fifo_diverge",
            incoming_links=("a",),
            outgoing_links=("b", "c"),
            turning_ratios=(0.5, 0.5),
            fifo_mode="partial",
        )

    with pytest.raises(NotImplementedError, match="phase-conflict signal contract"):
        NetworkJunction(
            node_id="x",
            node_type="general_full_fifo",
            incoming_links=("a", "b"),
            outgoing_links=("c", "d"),
            turning_ratios=((0.5, 0.5), (0.5, 0.5)),
            priorities=(1.0, 1.0),
            movement_capacity_factors=(1.0, 1.0, 1.0, 1.0),
        )

    with pytest.raises(TypeError, match="booleans"):
        NetworkJunction(
            node_id="mixed_bool_priority",
            node_type="general_full_fifo",
            incoming_links=("a", "b"),
            outgoing_links=("c", "d"),
            turning_ratios=((0.5, 0.5), (0.5, 0.5)),
            priorities=(True, 1.0),
        )

    with pytest.raises(TypeError, match="booleans"):
        NetworkJunction(
            node_id="mixed_bool_ratio",
            node_type="general_full_fifo",
            incoming_links=("a", "b"),
            outgoing_links=("c", "d"),
            turning_ratios=((True, 0.0), (0.5, 0.5)),
            priorities=(1.0, 1.0),
        )


def test_cycles_and_endpoint_incidence_mismatches_fail_closed() -> None:
    cycle_links = (
        make_link("source", None, "n1"),
        make_link("forward", "n1", "n2"),
        make_link("back", "n2", "n1"),
        make_link("sink", "n2", None),
    )
    n1 = NetworkJunction(
        node_id="n1",
        node_type="priority_merge",
        incoming_links=("source", "back"),
        outgoing_links=("forward",),
        priorities=(1.0, 1.0),
    )
    n2 = NetworkJunction(
        node_id="n2",
        node_type="full_fifo_diverge",
        incoming_links=("forward",),
        outgoing_links=("back", "sink"),
        turning_ratios=(0.5, 0.5),
    )
    with pytest.raises(ValueError, match="acyclic"):
        DAGNetworkCTM(
            links=cycle_links,
            junctions=(n1, n2),
            dt=0.2,
            source_demands={"source": 0.0},
            sink_supplies={"sink": 0.0},
        )

    bad_node = NetworkJunction(
        node_id="j",
        node_type="one_to_one",
        incoming_links=("down",),
        outgoing_links=("up",),
    )
    with pytest.raises(ValueError, match="incidence"):
        DAGNetworkCTM(
            links=(make_link("up", None, "j"), make_link("down", "j", None)),
            junctions=(bad_node,),
            dt=0.2,
            source_demands={"up": 0.0},
            sink_supplies={"down": 0.0},
        )


def test_cfl_boundary_contract_and_runtime_factor_violations_fail_closed() -> None:
    with pytest.raises(ValueError, match="CFL condition violated"):
        make_one_to_one(dt=0.6)

    links = (make_link("up", None, "j"), make_link("down", "j", None))
    node = NetworkJunction(
        node_id="j",
        node_type="one_to_one",
        incoming_links=("up",),
        outgoing_links=("down",),
    )
    with pytest.raises(ValueError, match="exactly match"):
        DAGNetworkCTM(
            links=links,
            junctions=(node,),
            dt=0.2,
            source_demands={},
            sink_supplies={"down": 0.0},
        )

    invalid_runtime = make_one_to_one(factor=lambda _: 1.01)
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        invalid_runtime.compute_flows({"up": 0.2, "down": 0.1})


def test_state_contract_and_result_arrays_are_immutable() -> None:
    network = make_one_to_one()
    with pytest.raises(ValueError, match="keys must exactly match"):
        network.step({"up": 0.1})
    with pytest.raises(ValueError, match="shape"):
        network.step({"up": np.zeros(3), "down": np.zeros(4)})
    with pytest.raises(TypeError, match="booleans"):
        network.step({"up": np.zeros(4, dtype=bool), "down": np.zeros(4)})
    with pytest.raises(TypeError, match="booleans"):
        network.step(
            {"up": [True, 0.1, 0.1, 0.1], "down": np.zeros(4)}
        )

    result = network.run({"up": 0.1, "down": 0.2}, steps=1)
    with pytest.raises(ValueError):
        result.link_densities["up"][0, 0] = 99.0
    with pytest.raises(TypeError):
        result.link_densities["new"] = np.zeros((2, 4))


def test_fixed_rng_network_updates_have_zero_hard_constraint_violations() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    rng = np.random.default_rng(20260825)
    state = {"up": rng.uniform(0.0, 1.0, 4), "down": rng.uniform(0.0, 1.0, 4)}

    for step in range(250):
        result = network.step(state, time=step * network.dt)
        node = result.flows.node_flows["j"]
        assert node.result.incoming_flows[0] <= node.raw_incoming_demands[0] + 2e-12
        assert node.result.outgoing_flows[0] <= node.raw_outgoing_supplies[0] + 2e-12
        assert node.result.conservation_residual == pytest.approx(0.0, abs=2e-15)
        assert abs(result.balance_residual) < 2e-15
        state = {link_id: density.copy() for link_id, density in result.densities.items()}
