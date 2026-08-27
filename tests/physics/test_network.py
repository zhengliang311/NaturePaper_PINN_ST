from __future__ import annotations

import math

import numpy as np
import pytest

from cascade_pinn.physics.ctm import MassLedger
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.network import (
    DAGNetworkCTM,
    NetworkFluxResult,
    NetworkJunction,
    NetworkLink,
    NetworkNodeFlow,
    NetworkReplaySpec,
    NetworkSimulationResult,
    NetworkStepResult,
    SynchronousNetworkCTM,
)


def make_fd() -> TriangularFundamentalDiagram:
    return TriangularFundamentalDiagram(1.0, 0.5, 1.0)


def _at_ulp_offset(value: float, offset: int) -> float:
    result = float(value)
    direction = np.inf if offset > 0 else -np.inf
    for _ in range(abs(offset)):
        result = float(np.nextafter(result, direction))
    return result


def _unchecked_dataclass_copy(instance: object, **changes: object) -> object:
    '''Forge a frozen record so outer defensive validation is exercised.'''

    clone = object.__new__(type(instance))
    field_names = getattr(instance, '__dataclass_fields__')
    for name in field_names:
        object.__setattr__(
            clone,
            name,
            changes[name] if name in changes else getattr(instance, name),
        )
    return clone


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


def make_cycle() -> SynchronousNetworkCTM:
    links = (
        make_link('source', None, 'n1'),
        make_link('forward', 'n1', 'n2'),
        make_link('back', 'n2', 'n1'),
        make_link('sink', 'n2', None),
    )
    junctions = (
        NetworkJunction(
            node_id='n1',
            node_type='priority_merge',
            incoming_links=('source', 'back'),
            outgoing_links=('forward',),
            priorities=(1.0, 1.0),
        ),
        NetworkJunction(
            node_id='n2',
            node_type='full_fifo_diverge',
            incoming_links=('forward',),
            outgoing_links=('back', 'sink'),
            turning_ratios=(0.5, 0.5),
        ),
    )
    return SynchronousNetworkCTM(
        links=links,
        junctions=junctions,
        dt=0.2,
        source_demands={'source': 0.2},
        sink_supplies={'sink': 0.3},
    )


def _rebuild_simulation(
    result: NetworkSimulationResult,
    **changes: object,
) -> NetworkSimulationResult:
    values = {
        'times': result.times,
        'link_densities': result.link_densities,
        'link_fluxes': result.link_fluxes,
        'node_flow_history': result.node_flow_history,
        'source_inflows': result.source_inflows,
        'sink_outflows': result.sink_outflows,
        'source_demand_history': result.source_demand_history,
        'sink_supply_history': result.sink_supply_history,
        'ledger': result.ledger,
        'network_spec': result.network_spec,
        'dt': result.dt,
        'link_cell_counts': result.link_cell_counts,
        'link_cell_widths': result.link_cell_widths,
        'link_endpoints': result.link_endpoints,
        'node_topology': result.node_topology,
        'source_link_ids': result.source_link_ids,
        'sink_link_ids': result.sink_link_ids,
    }
    values.update(changes)
    return NetworkSimulationResult(**values)  # type: ignore[arg-type]


def _rebuild_flux(
    result: NetworkFluxResult,
    **changes: object,
) -> NetworkFluxResult:
    values = {
        'link_fluxes': result.link_fluxes,
        'node_flows': result.node_flows,
        'source_inflows': result.source_inflows,
        'sink_outflows': result.sink_outflows,
        'time': result.time,
        'raw_source_demands': result.raw_source_demands,
        'raw_sink_supplies': result.raw_sink_supplies,
        'link_endpoints': result.link_endpoints,
        'node_topology': result.node_topology,
        'source_link_ids': result.source_link_ids,
        'sink_link_ids': result.sink_link_ids,
    }
    values.update(changes)
    return NetworkFluxResult(**values)  # type: ignore[arg-type]


def _rebuild_step(
    result: NetworkStepResult,
    **changes: object,
) -> NetworkStepResult:
    values = {
        'pre_densities': result.pre_densities,
        'densities': result.densities,
        'flows': result.flows,
        'network_spec': result.network_spec,
        'time': result.time,
        'dt': result.dt,
        'link_cell_counts': result.link_cell_counts,
        'link_cell_widths': result.link_cell_widths,
        'mass_before': result.mass_before,
        'inflow_mass': result.inflow_mass,
        'outflow_mass': result.outflow_mass,
        'source_mass': result.source_mass,
        'mass_after': result.mass_after,
        'balance_residual': result.balance_residual,
    }
    values.update(changes)
    return NetworkStepResult(**values)  # type: ignore[arg-type]


def _rebuild_node_flow(
    record: NetworkNodeFlow,
    **changes: object,
) -> NetworkNodeFlow:
    values = {
        'node_id': record.node_id,
        'node_type': record.node_type,
        'incoming_links': record.incoming_links,
        'outgoing_links': record.outgoing_links,
        'raw_incoming_demands': record.raw_incoming_demands,
        'raw_outgoing_supplies': record.raw_outgoing_supplies,
        'effective_incoming_demands': record.effective_incoming_demands,
        'effective_outgoing_supplies': record.effective_outgoing_supplies,
        'movement_capacity_factors': record.movement_capacity_factors,
        'result': record.result,
        'turning_ratios': record.turning_ratios,
        'priorities': record.priorities,
        'mutual_restriction_intervals': record.mutual_restriction_intervals,
    }
    values.update(changes)
    return NetworkNodeFlow(**values)  # type: ignore[arg-type]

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


@pytest.mark.parametrize("density_offset", [-65, -8, -1, 0, 1, 8, 65])
def test_one_to_one_active_labels_follow_exact_scalar_minimum(
    density_offset: int,
) -> None:
    network = make_one_to_one()
    downstream_density = _at_ulp_offset(0.75, density_offset)
    state = {
        "up": np.full(4, 0.125),
        "down": np.full(4, downstream_density),
    }
    raw_supply = float(make_fd().supply(downstream_density))

    result = network.compute_flows(state).node_flows["j"].result

    if density_offset < 0:
        assert raw_supply > 0.125
        assert result.active_constraints == ("incoming_demand[0]",)
    elif density_offset == 0:
        assert raw_supply == 0.125
        assert result.active_constraints == (
            "incoming_demand[0]",
            "outgoing_supply[0]",
        )
    else:
        assert raw_supply < 0.125
        assert result.active_constraints == ("outgoing_supply[0]",)
    assert np.all(np.isfinite(result.incoming_flows))
    assert np.all(np.isfinite(result.outgoing_flows))


def test_one_to_one_does_not_report_small_nonbinding_constraints() -> None:
    network = make_one_to_one(factor=9.0e-14)
    downstream_density = 1.0 - 4.0e-14
    state = {
        "up": np.full(4, 1.0e-14),
        "down": np.full(4, downstream_density),
    }
    raw_supply = float(make_fd().supply(downstream_density))
    movement_capacity = 9.0e-14 * make_fd().capacity

    result = network.compute_flows(state).node_flows["j"].result

    assert 1.0e-14 < raw_supply < movement_capacity
    np.testing.assert_array_equal(result.incoming_flows, [1.0e-14])
    assert result.active_constraints == ("incoming_demand[0]",)
    assert np.all(np.isfinite(result.incoming_flows))
    assert np.all(np.isfinite(result.outgoing_flows))


def test_one_to_one_fixed_signal_factor_caps_the_movement() -> None:
    network = make_one_to_one(factor=0.5)
    state = {"up": np.full(4, 0.6), "down": np.full(4, 0.1)}

    result = network.compute_flows(state)
    flow = result.node_flows["j"].result.incoming_flows[0]

    assert flow == pytest.approx(0.5 * make_fd().capacity)
    assert result.link_fluxes["up"][-1] == pytest.approx(flow)
    assert result.link_fluxes["down"][0] == pytest.approx(flow)
    assert result.node_flows["j"].result.active_constraints == ("movement_capacity[0]",)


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


def test_link_rejects_cell_width_underflow() -> None:
    with pytest.raises(ValueError, match=r"\.dx"):
        NetworkLink(
            link_id="tiny",
            fd=make_fd(),
            length=float(np.nextafter(0.0, 1.0)),
            n_cells=2,
            upstream_node=None,
            downstream_node="j",
        )


def test_network_step_rejects_unrepresentable_whole_network_mass() -> None:
    large_fd = TriangularFundamentalDiagram(
        free_flow_speed=1.0e-100,
        congestion_wave_speed=1.0e-100,
        jam_density=1.0e308,
    )
    links = (
        NetworkLink(
            link_id="up",
            fd=large_fd,
            length=1.0e100,
            n_cells=2,
            upstream_node=None,
            downstream_node="j",
        ),
        NetworkLink(
            link_id="down",
            fd=large_fd,
            length=1.0e100,
            n_cells=2,
            upstream_node="j",
            downstream_node=None,
        ),
    )
    network = DAGNetworkCTM(
        links=links,
        junctions=(
            NetworkJunction(
                node_id="j",
                node_type="one_to_one",
                incoming_links=("up",),
                outgoing_links=("down",),
            ),
        ),
        dt=1.0,
        source_demands={"up": 0.0},
        sink_supplies={"down": 0.0},
    )

    with pytest.raises(RuntimeError, match="cell mass before"):
        network.step({"up": 1.0e308, "down": 1.0e308})


def test_network_result_records_reject_nonfinite_values() -> None:
    network = make_one_to_one()
    state = {"up": np.full(4, 0.1), "down": np.full(4, 0.2)}
    valid_step = network.step(state)

    with pytest.raises(ValueError, match="densities.*finite"):
        _rebuild_step(
            valid_step,
            densities={"up": np.array([np.nan]), "down": np.array([0.2])},
        )
    with pytest.raises(ValueError, match="balance_residual.*finite"):
        _rebuild_step(valid_step, balance_residual=np.nan)

    valid = network.run(state, steps=0)
    with pytest.raises(ValueError, match=r"ledger\.initial_mass.*finite"):
        _rebuild_simulation(
            valid,
            ledger=MassLedger(initial_mass=np.nan, steps=()),
        )


def test_network_time_grid_fails_closed_when_float_steps_collapse() -> None:
    network = make_one_to_one()
    state = {"up": np.full(4, 0.1), "down": np.full(4, 0.2)}
    large_start = float(2**53)

    single_time = network.run(
        state,
        steps=0,
        start_time=large_start,
    )
    np.testing.assert_array_equal(single_time.times, [large_start])

    with pytest.raises(ValueError, match="strictly increasing"):
        network.run(
            state,
            steps=1,
            start_time=large_start,
        )

    valid = network.run(state, steps=1)
    with pytest.raises(ValueError, match="strictly increasing"):
        _rebuild_simulation(
            valid,
            times=np.array([large_start, large_start]),
        )


def test_run_for_uses_two_ulp_tolerance_capped_below_half_step() -> None:
    network = make_one_to_one()
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}

    near_grid_duration = float(np.nextafter(1.0, np.inf))
    accepted = network.run_for(state, duration=near_grid_duration)
    assert len(accepted.ledger.steps) == 5

    two_ulp_duration = _at_ulp_offset(1.0, 2)
    accepted_at_limit = network.run_for(state, duration=two_ulp_duration)
    assert len(accepted_at_limit.ledger.steps) == 5

    half_step_ratio = 100_000_000_000_000.5
    half_step_duration = half_step_ratio * network.dt
    assert half_step_duration / network.dt == half_step_ratio
    with pytest.raises(ValueError, match='integer multiple'):
        network.run_for(state, duration=half_step_duration)


def test_network_step_result_rejects_forged_balance_identity() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}
    valid = network.step(state)

    with pytest.raises(ValueError, match='balance_residual.*defining identity'):
        _rebuild_step(valid, balance_residual=valid.balance_residual + 0.01)


def test_network_step_result_rejects_booleans_and_forged_link_shapes() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}
    valid = network.step(state)

    with pytest.raises(TypeError, match='mass_before.*boolean'):
        _rebuild_step(valid, mass_before=True)

    mixed_density = dict(valid.densities)
    mixed_density['up'] = [True, *valid.densities['up'][1:]]
    with pytest.raises(TypeError, match='densities.*booleans'):
        _rebuild_step(valid, densities=mixed_density)

    mixed_fluxes = dict(valid.flows.link_fluxes)
    mixed_up_flux = mixed_fluxes['up'].astype(object)
    mixed_up_flux[0] = np.bool_(False)
    mixed_fluxes['up'] = mixed_up_flux
    with pytest.raises(TypeError, match='link_fluxes.*booleans'):
        _rebuild_flux(valid.flows, link_fluxes=mixed_fluxes)

    for replacement in (np.empty(0), np.zeros((1, 4))):
        malformed_densities = dict(valid.densities)
        malformed_densities['up'] = replacement
        with pytest.raises(ValueError, match='non-empty one-dimensional'):
            _rebuild_step(valid, densities=malformed_densities)

    malformed_fluxes = dict(valid.flows.link_fluxes)
    malformed_fluxes['up'] = malformed_fluxes['up'][:-1]
    malformed_flows = _rebuild_flux(valid.flows, link_fluxes=malformed_fluxes)
    with pytest.raises(ValueError, match='density size plus one'):
        _rebuild_step(valid, flows=malformed_flows)


def test_network_step_result_binds_boundary_values_to_link_fluxes() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}
    valid = network.step(state)

    forged_source = dict(valid.flows.source_inflows)
    forged_source['up'] += 0.01
    with pytest.raises(ValueError, match='source_inflows.*upstream boundary'):
        _rebuild_step(
            valid,
            flows=_rebuild_flux(valid.flows, source_inflows=forged_source),
        )

    forged_sink = dict(valid.flows.sink_outflows)
    forged_sink['down'] += 0.01
    with pytest.raises(ValueError, match='sink_outflows.*downstream boundary'):
        _rebuild_step(
            valid,
            flows=_rebuild_flux(valid.flows, sink_outflows=forged_sink),
        )


def test_run_rejects_boolean_step_time_and_duration_inputs() -> None:
    network = make_one_to_one()
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}

    for boolean in (True, np.bool_(False)):
        with pytest.raises(TypeError, match='time.*boolean'):
            network.compute_flows(state, time=boolean)
        with pytest.raises(TypeError, match='time.*boolean'):
            network.step(state, time=boolean)
        with pytest.raises(TypeError, match='steps.*integer'):
            network.run(state, steps=boolean)
        with pytest.raises(TypeError, match='start_time.*boolean'):
            network.run(state, steps=0, start_time=boolean)
        with pytest.raises(TypeError, match='duration.*boolean'):
            network.run_for(state, duration=boolean)


def test_simulation_result_accepts_dag_and_synchronous_cycle_histories() -> None:
    dag = make_one_to_one(source_demand=0.2, sink_supply=0.3)
    cycle = make_cycle()
    cases = (
        (dag, {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}),
        (
            cycle,
            {
                link_id: np.full(4, 0.1)
                for link_id in ('source', 'forward', 'back', 'sink')
            },
        ),
    )

    for network, state in cases:
        result = network.run(state, steps=3)
        rebuilt = _rebuild_simulation(result)
        assert rebuilt.times.size == 4
        assert len(rebuilt.ledger.steps) == 3
        assert len(rebuilt.node_flow_history) == 3


def test_simulation_result_rejects_inconsistent_horizon_and_key_sets() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}
    valid = network.run(state, steps=2)

    short_ledger = _unchecked_dataclass_copy(
        valid.ledger,
        steps=valid.ledger.steps[:-1],
    )
    with pytest.raises(ValueError, match=r'ledger\.steps length'):
        _rebuild_simulation(valid, ledger=short_ledger)

    short_density = dict(valid.link_densities)
    short_density['up'] = short_density['up'][:-1]
    with pytest.raises(ValueError, match='link_densities.*first dimension'):
        _rebuild_simulation(valid, link_densities=short_density)

    empty_density = dict(valid.link_densities)
    empty_density['up'] = empty_density['up'][:, :0]
    with pytest.raises(ValueError, match='at least one cell'):
        _rebuild_simulation(valid, link_densities=empty_density)

    short_flux = dict(valid.link_fluxes)
    short_flux['up'] = short_flux['up'][:-1]
    with pytest.raises(ValueError, match='link_fluxes.*first dimension'):
        _rebuild_simulation(valid, link_fluxes=short_flux)

    narrow_flux = dict(valid.link_fluxes)
    narrow_flux['up'] = narrow_flux['up'][:, :-1]
    with pytest.raises(ValueError, match='second dimension.*plus one'):
        _rebuild_simulation(valid, link_fluxes=narrow_flux)

    short_source = dict(valid.source_inflows)
    short_source['up'] = short_source['up'][:-1]
    with pytest.raises(ValueError, match='source_inflows.*horizon'):
        _rebuild_simulation(valid, source_inflows=short_source)

    with pytest.raises(ValueError, match='node_flow_history length'):
        _rebuild_simulation(
            valid,
            node_flow_history=valid.node_flow_history[:-1],
        )

    missing_flux = dict(valid.link_fluxes)
    del missing_flux['down']
    with pytest.raises(ValueError, match='keys must exactly match'):
        _rebuild_simulation(valid, link_fluxes=missing_flux)

    unknown_source = {'ghost': valid.source_inflows['up']}
    with pytest.raises(ValueError, match='source_inflows keys'):
        _rebuild_simulation(valid, source_inflows=unknown_source)

    inconsistent_nodes = (
        valid.node_flow_history[0],
        {'other': valid.node_flow_history[1]['j']},
    )
    with pytest.raises(ValueError, match='mapping keys must be identical'):
        _rebuild_simulation(valid, node_flow_history=inconsistent_nodes)


def test_simulation_result_rejects_forged_ledger_time_and_recurrences() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}
    valid = network.run(state, steps=3)

    def forged_ledger(index: int, **changes: object) -> object:
        records = list(valid.ledger.steps)
        records[index] = _unchecked_dataclass_copy(records[index], **changes)
        return _unchecked_dataclass_copy(valid.ledger, steps=tuple(records))

    cases = (
        (
            1,
            {'step': 7},
            'step indices',
        ),
        (
            1,
            {'time_start': float(np.nextafter(valid.times[1], np.inf))},
            'step times',
        ),
        (
            1,
            {'mass_before': valid.ledger.steps[1].mass_before + 1.0e-6},
            'preceding mass_after',
        ),
        (
            1,
            {
                'balance_residual': (
                    valid.ledger.steps[1].balance_residual + 0.01
                )
            },
            'balance_residual.*defining identity',
        ),
        (
            1,
            {
                'cumulative_inflow_mass': (
                    valid.ledger.steps[1].cumulative_inflow_mass + 1.0e-6
                )
            },
            'cumulative_inflow_mass.*defining identity',
        ),
        (
            1,
            {
                'cumulative_balance_residual': (
                    valid.ledger.steps[1].cumulative_balance_residual + 0.01
                )
            },
            'cumulative_balance_residual.*defining identity',
        ),
    )
    for index, changes, message in cases:
        with pytest.raises((TypeError, ValueError), match=message):
            _rebuild_simulation(
                valid,
                ledger=forged_ledger(index, **changes),
            )


def test_simulation_result_rejects_boolean_arrays_and_forged_boundaries() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}
    valid = network.run(state, steps=2)

    mixed_times = valid.times.astype(object)
    mixed_times[0] = False
    with pytest.raises(TypeError, match='times.*booleans'):
        _rebuild_simulation(valid, times=mixed_times)

    mixed_densities = dict(valid.link_densities)
    mixed_up = mixed_densities['up'].astype(object)
    mixed_up[0, 0] = True
    mixed_densities['up'] = mixed_up
    with pytest.raises(TypeError, match='link_densities.*booleans'):
        _rebuild_simulation(valid, link_densities=mixed_densities)

    forged_source = dict(valid.source_inflows)
    forged_source['up'] = forged_source['up'].copy()
    forged_source['up'][0] += 0.01
    with pytest.raises(ValueError, match='source_inflows.*upstream link flux'):
        _rebuild_simulation(valid, source_inflows=forged_source)

    forged_sink = dict(valid.sink_outflows)
    forged_sink['down'] = forged_sink['down'].copy()
    forged_sink['down'][0] += 0.01
    with pytest.raises(ValueError, match='sink_outflows.*downstream link flux'):
        _rebuild_simulation(valid, sink_outflows=forged_sink)


def test_simulation_result_binds_ledger_boundary_mass_to_histories() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}
    valid = network.run(state, steps=3)

    delta = 0.01
    cumulative_inflow = 0.0
    cumulative_outflow = 0.0
    forged_records = []
    for index, record in enumerate(valid.ledger.steps):
        inflow_mass = record.inflow_mass + (delta if index == 0 else 0.0)
        outflow_mass = record.outflow_mass + (delta if index == 0 else 0.0)
        cumulative_inflow = math.fsum((cumulative_inflow, inflow_mass))
        cumulative_outflow = math.fsum((cumulative_outflow, outflow_mass))
        balance_residual = math.fsum(
            (
                record.mass_after,
                -record.mass_before,
                -inflow_mass,
                outflow_mass,
                -record.source_mass,
            )
        )
        cumulative_residual = math.fsum(
            (
                record.mass_after,
                -valid.ledger.initial_mass,
                -cumulative_inflow,
                cumulative_outflow,
                -record.cumulative_source_mass,
            )
        )
        forged_records.append(
            _unchecked_dataclass_copy(
                record,
                inflow_mass=inflow_mass,
                outflow_mass=outflow_mass,
                balance_residual=balance_residual,
                cumulative_inflow_mass=cumulative_inflow,
                cumulative_outflow_mass=cumulative_outflow,
                cumulative_balance_residual=cumulative_residual,
            )
        )
    forged_ledger = _unchecked_dataclass_copy(
        valid.ledger,
        steps=tuple(forged_records),
    )

    with pytest.raises(ValueError, match='inflow_mass.*boundary flow history'):
        _rebuild_simulation(valid, ledger=forged_ledger)

    cumulative_outflow = 0.0
    cumulative_source = 0.0
    forged_outflow_records = []
    for index, record in enumerate(valid.ledger.steps):
        outflow_mass = record.outflow_mass + (delta if index == 0 else 0.0)
        source_mass = record.source_mass + (delta if index == 0 else 0.0)
        cumulative_outflow = math.fsum((cumulative_outflow, outflow_mass))
        cumulative_source = math.fsum((cumulative_source, source_mass))
        balance_residual = math.fsum(
            (
                record.mass_after,
                -record.mass_before,
                -record.inflow_mass,
                outflow_mass,
                -source_mass,
            )
        )
        cumulative_residual = math.fsum(
            (
                record.mass_after,
                -valid.ledger.initial_mass,
                -record.cumulative_inflow_mass,
                cumulative_outflow,
                -cumulative_source,
            )
        )
        forged_outflow_records.append(
            _unchecked_dataclass_copy(
                record,
                outflow_mass=outflow_mass,
                source_mass=source_mass,
                balance_residual=balance_residual,
                cumulative_outflow_mass=cumulative_outflow,
                cumulative_source_mass=cumulative_source,
                cumulative_balance_residual=cumulative_residual,
            )
        )
    forged_outflow_ledger = _unchecked_dataclass_copy(
        valid.ledger,
        steps=tuple(forged_outflow_records),
    )

    with pytest.raises(ValueError, match='outflow_mass.*boundary flow history'):
        _rebuild_simulation(valid, ledger=forged_outflow_ledger)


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


def test_result_arrays_have_irreversible_readonly_backing() -> None:
    network = make_one_to_one()
    step_result = network.step({'up': 0.1, 'down': 0.2})
    result = network.run({'up': 0.1, 'down': 0.2}, steps=1)

    arrays = (
        step_result.densities['up'],
        step_result.flows.link_fluxes['up'],
        step_result.flows.node_flows['j'].raw_incoming_demands,
        result.times,
        result.link_densities['up'],
        result.link_fluxes['up'],
        result.source_inflows['up'],
        result.sink_outflows['down'],
        result.final_density['up'],
    )
    for array in arrays:
        assert not array.flags.writeable
        with pytest.raises(ValueError):
            array.setflags(write=True)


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


def test_zero_horizon_result_carries_exact_external_and_node_id_sets() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}
    valid = network.run(state, steps=0)

    assert valid.source_link_ids == frozenset({'up'})
    assert valid.sink_link_ids == frozenset({'down'})
    assert set(valid.node_topology) == {'j'}
    assert _rebuild_simulation(valid).times.size == 1

    with pytest.raises(ValueError, match='source_inflows keys.*source_link_ids'):
        _rebuild_simulation(valid, source_inflows={})
    with pytest.raises(ValueError, match='source_link_ids.*external upstream'):
        _rebuild_simulation(valid, source_link_ids=frozenset())
    with pytest.raises(ValueError, match='topology mappings must not be empty'):
        _rebuild_simulation(valid, node_topology={})


def test_configured_dt_rejects_long_timestamp_boundary_mass_forgery() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}
    valid = network.run(state, steps=1, start_time=1.0e14)
    assert _rebuild_simulation(valid).dt == network.dt

    record = valid.ledger.steps[0]
    delta = 0.01
    forged_inflow_mass = record.inflow_mass + delta
    forged_outflow_mass = record.outflow_mass + delta
    forged_cumulative_inflow = record.cumulative_inflow_mass + delta
    forged_cumulative_outflow = record.cumulative_outflow_mass + delta
    forged_record = _unchecked_dataclass_copy(
        record,
        inflow_mass=forged_inflow_mass,
        outflow_mass=forged_outflow_mass,
        balance_residual=math.fsum(
            (
                record.mass_after,
                -record.mass_before,
                -forged_inflow_mass,
                forged_outflow_mass,
                -record.source_mass,
            )
        ),
        cumulative_inflow_mass=forged_cumulative_inflow,
        cumulative_outflow_mass=forged_cumulative_outflow,
        cumulative_balance_residual=math.fsum(
            (
                record.mass_after,
                -valid.ledger.initial_mass,
                -forged_cumulative_inflow,
                forged_cumulative_outflow,
                -record.cumulative_source_mass,
            )
        ),
    )
    forged_ledger = _unchecked_dataclass_copy(
        valid.ledger,
        steps=(forged_record,),
    )

    with pytest.raises(ValueError, match='inflow_mass.*boundary flow history'):
        _rebuild_simulation(valid, ledger=forged_ledger)


def test_node_flow_records_bind_metadata_shapes_bounds_and_flux_endpoints() -> None:
    network = make_one_to_one(factor=0.5, source_demand=0.3, sink_supply=0.27)
    state = {'up': np.full(4, 0.3), 'down': np.full(4, 0.1)}
    step = network.step(state)
    record = step.flows.node_flows['j']

    assert 'movement_capacity[0]' in record.result.active_constraints
    with pytest.raises(ValueError, match='raw_incoming_demands shape'):
        _rebuild_node_flow(record, raw_incoming_demands=np.empty(0))
    with pytest.raises(ValueError, match='effective incoming demands.*raw'):
        _rebuild_node_flow(record, raw_incoming_demands=np.array([0.0]))
    with pytest.raises(ValueError, match='zero one_to_one capacity factor'):
        _rebuild_node_flow(record, movement_capacity_factors=np.array([0.0]))

    forged_identity = _unchecked_dataclass_copy(record, node_id='other')
    with pytest.raises(ValueError, match='mapping key.*record.node_id'):
        _rebuild_flux(step.flows, node_flows={'j': forged_identity})

    zero_result = _unchecked_dataclass_copy(
        record.result,
        incoming_flows=np.array([0.0]),
        outgoing_flows=np.array([0.0]),
        residual=0.0,
        active_constraints=(),
    )
    endpoint_mismatch = _unchecked_dataclass_copy(record, result=zero_result)
    forged_flows = _unchecked_dataclass_copy(
        step.flows,
        node_flows={'j': endpoint_mismatch},
    )
    with pytest.raises(ValueError, match='result disagrees with.*endpoint'):
        _rebuild_step(step, flows=forged_flows)

    simulation = network.run(state, steps=1)
    simulation_record = simulation.node_flow_history[0]['j']
    simulation_zero_result = _unchecked_dataclass_copy(
        simulation_record.result,
        incoming_flows=np.array([0.0]),
        outgoing_flows=np.array([0.0]),
        residual=0.0,
        active_constraints=(),
    )
    forged_history_record = _unchecked_dataclass_copy(
        simulation_record,
        result=simulation_zero_result,
    )
    with pytest.raises(ValueError, match='result disagrees with.*endpoint'):
        _rebuild_simulation(
            simulation,
            node_flow_history=({'j': forged_history_record},),
        )


def test_cell_topology_binds_step_and_simulation_density_mass() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {'up': np.full(4, 0.1), 'down': np.full(4, 0.2)}
    step = network.step(state)

    forged_step_density = dict(step.densities)
    forged_step_density['up'] = forged_step_density['up'].copy()
    forged_step_density['up'][0] += 0.01
    with pytest.raises(ValueError, match='synchronous CTM replay'):
        _rebuild_step(step, densities=forged_step_density)

    forged_counts = dict(step.link_cell_counts)
    forged_counts['up'] += 1
    with pytest.raises(ValueError, match='size must equal.*link_cell_counts'):
        _rebuild_step(step, link_cell_counts=forged_counts)

    simulation = network.run(state, steps=1)
    forged_history = dict(simulation.link_densities)
    forged_history['up'] = forged_history['up'].copy()
    forged_history['up'][1, 0] += 0.01
    with pytest.raises(ValueError, match='synchronous CTM replay'):
        _rebuild_simulation(simulation, link_densities=forged_history)

    forged_widths = dict(simulation.link_cell_widths)
    forged_widths['up'] *= 1.1
    with pytest.raises(ValueError, match='link_cell_widths disagree with network_spec'):
        _rebuild_simulation(simulation, link_cell_widths=forged_widths)


def test_network_step_result_requires_the_exact_flux_evidence_type() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {"up": np.full(4, 0.1), "down": np.full(4, 0.2)}
    valid = network.step(state)

    class FluxSubclass(NetworkFluxResult):
        pass

    constructor_fields = {
        name: getattr(valid.flows, name)
        for name, definition in valid.flows.__dataclass_fields__.items()
        if definition.init
    }
    subclass_flow = FluxSubclass(**constructor_fields)
    with pytest.raises(TypeError, match="exact NetworkFluxResult"):
        _rebuild_step(valid, flows=subclass_flow)


def test_network_node_flow_requires_the_exact_evidence_type() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {"up": np.full(4, 0.1), "down": np.full(4, 0.2)}
    valid = network.run(state, steps=1)
    record = valid.node_flow_history[0]["j"]
    constructor_fields = {
        name: getattr(record, name)
        for name, definition in record.__dataclass_fields__.items()
        if definition.init
    }

    class NodeFlowSubclass(NetworkNodeFlow):
        pass

    with pytest.raises(TypeError, match="exact NetworkNodeFlow"):
        NodeFlowSubclass(**constructor_fields)

    class DispatchSuppressingSubclass(NetworkNodeFlow):
        def __post_init__(self) -> None:
            pass

    forged = DispatchSuppressingSubclass(**constructor_fields)
    with pytest.raises(TypeError, match="exact NetworkNodeFlow"):
        _rebuild_simulation(
            valid,
            node_flow_history=({"j": forged},),
        )


def test_all_three_node_solver_result_subclasses_are_rejected() -> None:
    one_to_one = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    one_state = {"up": np.full(4, 0.1), "down": np.full(4, 0.2)}
    records = [one_to_one.compute_flows(one_state).node_flows["j"]]

    general_links = (
        make_link("in_a", None, "x"),
        make_link("in_b", None, "x"),
        make_link("out_a", "x", None),
        make_link("out_b", "x", None),
    )
    general_node = NetworkJunction(
        node_id="x",
        node_type="general_full_fifo",
        incoming_links=("in_a", "in_b"),
        outgoing_links=("out_a", "out_b"),
        turning_ratios=((0.8, 0.2), (0.2, 0.8)),
        priorities=(1.0, 1.0),
    )
    general = DAGNetworkCTM(
        general_links,
        (general_node,),
        0.2,
        {"in_a": 0.12, "in_b": 0.18},
        {"out_a": 0.11, "out_b": 0.17},
    )
    general_state = {
        "in_a": np.full(4, 0.6),
        "in_b": np.full(4, 0.6),
        "out_a": np.full(4, 0.8),
        "out_b": np.full(4, 0.1),
    }
    records.append(general.compute_flows(general_state).node_flows["x"])

    intervals = np.zeros((1, 2, 2, 2), dtype=np.float64)
    intervals[0, 0, 0] = (0.0, 1.0)
    intervals[0, 1, 1] = (0.0, 1.0)
    partial_links = (
        make_link("in", None, "p"),
        make_link("left", "p", None),
        make_link("right", "p", None),
    )
    partial_node = NetworkJunction(
        node_id="p",
        node_type="mutual_restriction_partial_fifo",
        incoming_links=("in",),
        outgoing_links=("left", "right"),
        turning_ratios=((0.5, 0.5),),
        priorities=(1.0,),
        mutual_restriction_intervals=intervals,
    )
    partial = SynchronousNetworkCTM(
        partial_links,
        (partial_node,),
        0.2,
        {"in": 0.2},
        {"left": 0.2, "right": 0.2},
    )
    partial_state = {
        "in": np.full(4, 0.5),
        "left": np.full(4, 0.1),
        "right": np.full(4, 0.1),
    }
    records.append(partial.compute_flows(partial_state).node_flows["p"])

    for record in records:
        result_type = type(record.result)
        result_subclass = type(f"{result_type.__name__}Subclass", (result_type,), {})
        result_fields = {
            name: getattr(record.result, name)
            for name, definition in record.result.__dataclass_fields__.items()
            if definition.init
        }
        subclass_result = result_subclass(**result_fields)
        with pytest.raises(TypeError, match="exact junction-flow result"):
            _rebuild_node_flow(record, result=subclass_result)


def test_simulation_ledger_evidence_requires_exact_types_and_tuple_steps() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {"up": np.full(4, 0.1), "down": np.full(4, 0.2)}
    valid = network.run(state, steps=1)
    step = valid.ledger.steps[0]
    step_fields = {
        name: getattr(step, name)
        for name, definition in step.__dataclass_fields__.items()
        if definition.init
    }
    step_subclass = type("MassBalanceStepSubclass", (type(step),), {})
    subclass_step = step_subclass(**step_fields)
    ledger_with_subclass_step = MassLedger(
        valid.ledger.initial_mass,
        (subclass_step,),
    )
    with pytest.raises(TypeError, match="exact MassBalanceStep"):
        _rebuild_simulation(valid, ledger=ledger_with_subclass_step)

    class MassLedgerSubclass(MassLedger):
        pass

    subclass_ledger = MassLedgerSubclass(
        valid.ledger.initial_mass,
        valid.ledger.steps,
    )
    with pytest.raises(TypeError, match="exact MassLedger"):
        _rebuild_simulation(valid, ledger=subclass_ledger)

    forged_steps_container = _unchecked_dataclass_copy(
        valid.ledger,
        steps=list(valid.ledger.steps),
    )
    with pytest.raises(TypeError, match="steps must be an exact tuple"):
        _rebuild_simulation(valid, ledger=forged_steps_container)


def test_mass_ledger_normalizes_stateful_scalars_before_grid_comparison() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {"up": np.full(4, 0.1), "down": np.full(4, 0.2)}
    valid = network.run(state, steps=1)

    class FlipFloat(float):
        def __new__(
            cls,
            value: float,
            replacement: float,
        ) -> FlipFloat:
            instance = super().__new__(cls, value)
            instance.read_count = 0
            instance.replacement = replacement
            return instance

        def __float__(self) -> float:
            self.read_count += 1
            if self.read_count == 1:
                return super().__float__()
            return self.replacement

    step = _unchecked_dataclass_copy(
        valid.ledger.steps[0],
        time_start=FlipFloat(valid.ledger.steps[0].time_start, 10.0),
        time_end=FlipFloat(valid.ledger.steps[0].time_end, 11.0),
    )
    ledger = _unchecked_dataclass_copy(valid.ledger, steps=(step,))
    rebuilt = _rebuild_simulation(valid, ledger=ledger)

    assert type(rebuilt.ledger.steps[0].time_start) is float
    assert type(rebuilt.ledger.steps[0].time_end) is float
    assert rebuilt.ledger.steps[0].time_start == rebuilt.times[0]
    assert rebuilt.ledger.steps[0].time_end == rebuilt.times[1]


def test_identifier_subclasses_are_rejected_from_network_topology() -> None:
    class ConfusingIdentifier(str):
        pass

    with pytest.raises(ValueError, match="non-empty, whitespace-trimmed string"):
        NetworkLink(
            link_id=ConfusingIdentifier("subclass"),
            fd=make_fd(),
            length=1.0,
            n_cells=4,
            upstream_node=None,
            downstream_node="j",
        )


def test_simulation_rejects_same_mass_density_history_above_jam() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {"up": np.full(4, 0.25), "down": np.full(4, 0.25)}
    valid = network.run(state, steps=1)
    forged = {
        link_id: history.copy()
        for link_id, history in valid.link_densities.items()
    }
    # Add one unit to a cell, then remove four exact binary quarters elsewhere.
    forged["up"][0, 0] = 1.25
    forged["up"][0, 1:] = 0.0
    forged["down"][0, 0] = 0.0
    assert math.fsum(forged["up"][0]) + math.fsum(forged["down"][0]) == 2.0
    with pytest.raises(ValueError, match=r"density must lie in \[0, 1.0\]"):
        _rebuild_simulation(valid, link_densities=forged)


def test_simulation_rejects_internal_flux_and_density_transition_forgery() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {"up": np.full(4, 0.1), "down": np.full(4, 0.2)}
    valid = network.run(state, steps=1)

    forged_fluxes = {
        link_id: history.copy() for link_id, history in valid.link_fluxes.items()
    }
    forged_fluxes["up"][0, 1] += 0.01
    with pytest.raises(ValueError, match="Godunov/network replay"):
        _rebuild_simulation(valid, link_fluxes=forged_fluxes)

    forged_densities = {
        link_id: history.copy()
        for link_id, history in valid.link_densities.items()
    }
    forged_densities["up"][1, 1] += 0.01
    forged_densities["up"][1, 2] -= 0.01
    with pytest.raises(ValueError, match="synchronous CTM replay"):
        _rebuild_simulation(valid, link_densities=forged_densities)


def test_simulation_rejects_forged_fundamental_diagram_spec() -> None:
    network = make_one_to_one(source_demand=0.3, sink_supply=0.27)
    state = {"up": np.full(4, 0.1), "down": np.full(4, 0.2)}
    valid = network.run(state, steps=1)
    forged_links = tuple(
        NetworkLink(
            link_id=link.link_id,
            fd=(
                TriangularFundamentalDiagram(0.8, 0.5, 1.0)
                if link.link_id == "up"
                else link.fd
            ),
            length=link.length,
            n_cells=link.n_cells,
            upstream_node=link.upstream_node,
            downstream_node=link.downstream_node,
        )
        for link in valid.network_spec.links
    )
    forged_spec = NetworkReplaySpec(
        links=forged_links,
        junctions=valid.network_spec.junctions,
    )
    with pytest.raises(ValueError, match="physics replay|Godunov/network replay"):
        _rebuild_simulation(valid, network_spec=forged_spec)
