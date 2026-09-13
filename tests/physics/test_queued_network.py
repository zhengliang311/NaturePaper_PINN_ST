from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import replace
from types import MappingProxyType

import numpy as np
import pytest

from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.network import (
    NetworkJunction,
    NetworkLink,
    SynchronousNetworkCTM,
)
from cascade_pinn.physics.queued_network import (
    QueuedNetworkSimulationResult,
    run_queued_synchronous_network,
)


def _fd() -> TriangularFundamentalDiagram:
    return TriangularFundamentalDiagram(1.0, 1.0, 10.0)


def _link(
    link_id: str,
    upstream: str | None,
    downstream: str | None,
) -> NetworkLink:
    return NetworkLink(
        link_id=link_id,
        fd=_fd(),
        length=2.0,
        n_cells=2,
        upstream_node=upstream,
        downstream_node=downstream,
    )


def _line_network(
    *,
    source_demand: object = 0.0,
    sink_supply: object = 10.0,
) -> SynchronousNetworkCTM:
    return SynchronousNetworkCTM(
        links=(
            _link("source", None, "junction"),
            _link("sink", "junction", None),
        ),
        junctions=(
            NetworkJunction(
                node_id="junction",
                node_type="one_to_one",
                incoming_links=("source",),
                outgoing_links=("sink",),
            ),
        ),
        dt=0.1,
        source_demands={"source": source_demand},
        sink_supplies={"sink": sink_supply},
    )


def _cycle_network() -> SynchronousNetworkCTM:
    return SynchronousNetworkCTM(
        links=(
            _link("source", None, "n1"),
            _link("forward", "n1", "n2"),
            _link("return", "n2", "n1"),
            _link("sink", "n2", None),
        ),
        junctions=(
            NetworkJunction(
                node_id="n1",
                node_type="priority_merge",
                incoming_links=("source", "return"),
                outgoing_links=("forward",),
                priorities=(1.0, 1.0),
            ),
            NetworkJunction(
                node_id="n2",
                node_type="full_fifo_diverge",
                incoming_links=("forward",),
                outgoing_links=("return", "sink"),
                turning_ratios=(0.25, 0.75),
            ),
        ),
        dt=0.1,
        source_demands={"source": 0.0},
        sink_supplies={"sink": 10.0},
        require_acyclic=False,
    )


def _two_sink_network() -> SynchronousNetworkCTM:
    return SynchronousNetworkCTM(
        links=(
            _link("source", None, "split"),
            _link("sink_a", "split", None),
            _link("sink_b", "split", None),
        ),
        junctions=(
            NetworkJunction(
                node_id="split",
                node_type="full_fifo_diverge",
                incoming_links=("source",),
                outgoing_links=("sink_a", "sink_b"),
                turning_ratios=(0.5, 0.5),
            ),
        ),
        dt=0.1,
        source_demands={"source": 0.0},
        sink_supplies={"sink_a": 10.0, "sink_b": 10.0},
    )


def _two_source_network() -> SynchronousNetworkCTM:
    return SynchronousNetworkCTM(
        links=(
            _link("source_a", None, "merge"),
            _link("source_b", None, "merge"),
            _link("sink", "merge", None),
        ),
        junctions=(
            NetworkJunction(
                node_id="merge",
                node_type="priority_merge",
                incoming_links=("source_a", "source_b"),
                outgoing_links=("sink",),
                priorities=(1.0, 1.0),
            ),
        ),
        dt=0.1,
        source_demands={"source_a": 0.0, "source_b": 0.0},
        sink_supplies={"sink": 10.0},
    )


def _general_internal_network() -> SynchronousNetworkCTM:
    return SynchronousNetworkCTM(
        links=(
            _link("source", None, "split"),
            _link("branch_a", "split", "general"),
            _link("branch_b", "split", "general"),
            _link("sink_a", "general", None),
            _link("sink_b", "general", None),
        ),
        junctions=(
            NetworkJunction(
                node_id="split",
                node_type="full_fifo_diverge",
                incoming_links=("source",),
                outgoing_links=("branch_a", "branch_b"),
                turning_ratios=(0.5, 0.5),
            ),
            NetworkJunction(
                node_id="general",
                node_type="general_full_fifo",
                incoming_links=("branch_a", "branch_b"),
                outgoing_links=("sink_a", "sink_b"),
                turning_ratios=((0.8, 0.2), (0.2, 0.8)),
                priorities=(1.0, 1.0),
            ),
        ),
        dt=0.1,
        source_demands={"source": 0.0},
        sink_supplies={"sink_a": 10.0, "sink_b": 10.0},
    )


def _initial(network: SynchronousNetworkCTM, value: float = 0.0) -> dict[str, np.ndarray]:
    return {link.link_id: np.full(link.n_cells, value, dtype=np.float64) for link in network.links}


def _run(
    *,
    network: SynchronousNetworkCTM | None = None,
    initial: dict[str, np.ndarray] | None = None,
    initial_queue: float = 0.0,
    arrivals: tuple[float, ...] = (1.0, 1.0, 0.0),
) -> QueuedNetworkSimulationResult:
    model = _line_network() if network is None else network
    link_ids = tuple(link.link_id for link in model.links)
    source_ids = tuple(link.link_id for link in model.links if link.upstream_node is None)
    sink_ids = tuple(link.link_id for link in model.links if link.downstream_node is None)
    return run_queued_synchronous_network(
        model,
        _initial(model) if initial is None else initial,
        source_link_ids=source_ids,
        sink_link_ids=sink_ids,
        class_ids=("aggregate_vehicle",),
        lane_counts={link_id: 1 for link_id in link_ids},
        initial_queues=np.array([[initial_queue]], dtype=np.float64),
        arrival_rates=np.asarray(arrivals, dtype=np.float64)[:, None, None],
        start_time=0.0,
    )


def test_step_coupling_uses_availability_admission_and_canonical_full_drain() -> None:
    result = _run(initial_queue=0.1, arrivals=(1.2,))

    assert result.step_start_available_rates[0, 0, 0] == 2.2
    assert result.network_result.source_demand_history["source"][0] == 2.2
    assert result.admitted_rates[0, 0, 0] == 2.2
    assert result.queues[1, 0, 0] == 0.0
    assert result.external_queues.queue_recurrence_roundoff[0, 0, 0] != 0.0


def test_backlog_is_released_when_contemporaneous_arrival_falls() -> None:
    network = _line_network()
    initial = _initial(network)
    initial["source"][0] = network.links[0].fd.jam_density
    result = _run(network=network, initial=initial, arrivals=(2.0, 0.0, 0.0, 0.0))

    assert result.admitted_rates[0, 0, 0] == 0.0
    assert result.queues[1, 0, 0] == pytest.approx(0.2)
    assert result.admitted_rates[1, 0, 0] > result.arrival_rates[1, 0, 0]
    assert result.queues[2, 0, 0] < result.queues[1, 0, 0]


def test_independent_augmented_mass_closes_without_copying_solver_ledger() -> None:
    result = _run(arrivals=(1.0, 2.0, 0.5, 0.0, 0.0))

    independently_recomputed = np.array(
        [
            sum(
                float(np.sum(result.link_densities[link.link_id][boundary]))
                * link.dx
                * result.lane_counts[link.link_id]
                for link in result.network_result.network_spec.links
            )
            for boundary in range(result.times.size)
        ],
        dtype=np.float64,
    )
    np.testing.assert_array_equal(result.reconstructed_network_mass, independently_recomputed)
    np.testing.assert_array_equal(result.solver_independent_mass_difference, 0.0)
    np.testing.assert_allclose(
        result.augmented_mass_ledger.step_residuals,
        0.0,
        atol=1e-14,
    )
    np.testing.assert_allclose(
        result.augmented_mass_ledger.cumulative_residuals,
        0.0,
        atol=1e-14,
    )
    assert result.solver_mass_ledger is result.network_result.ledger
    assert result.augmented_mass_ledger is not result.solver_mass_ledger


def test_cyclic_network_uses_synchronous_pre_step_states_and_passes_replay() -> None:
    result = _run(
        network=_cycle_network(),
        arrivals=(1.0, 1.0, 1.0, 0.0, 0.0, 0.0),
    )

    assert result.network_result.network_spec.source_link_ids == frozenset({"source"})
    assert result.network_result.network_spec.sink_link_ids == frozenset({"sink"})
    assert tuple(result.network_result.node_topology) == ("n1", "n2")
    np.testing.assert_allclose(
        result.network_result.source_demand_history["source"],
        result.step_start_available_rates[:, 0, 0],
    )
    NetworkSimulationResult = type(result.network_result)
    NetworkSimulationResult.__post_init__(result.network_result)


def test_two_sink_order_is_retained_without_axis_broadcasting() -> None:
    result = _run(network=_two_sink_network(), arrivals=(1.0, 1.0, 0.0))

    assert result.sink_link_ids == ("sink_a", "sink_b")
    assert result.sink_discharge_rates.shape == (3, 2, 1)
    np.testing.assert_allclose(
        result.sink_discharge_rates[:, 0, 0],
        result.network_result.sink_outflows["sink_a"],
    )
    np.testing.assert_array_equal(
        result.sink_discharge_rates[:, 1, 0],
        result.network_result.sink_outflows["sink_b"],
    )


def test_internal_general_full_fifo_result_and_iterations_are_supported() -> None:
    result = _run(
        network=_general_internal_network(),
        arrivals=(1.0, 1.0, 1.0, 0.0),
    )

    general_records = [
        records["general"].result for records in result.network_result.node_flow_history
    ]
    assert all(hasattr(record, "movement_flows") for record in general_records)
    assert all(record.iterations >= 0 for record in general_records)
    assert len(result.ordered_identity_binding_sha256) == 64


@pytest.mark.parametrize(
    "field",
    ["source_link_ids", "sink_link_ids", "class_ids"],
)
def test_identity_axes_require_exact_tuples(field: str) -> None:
    network = _line_network()
    kwargs: dict[str, object] = {
        "source_link_ids": ("source",),
        "sink_link_ids": ("sink",),
        "class_ids": ("aggregate_vehicle",),
    }
    kwargs[field] = list(kwargs[field])  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=rf"{field}.*exact tuple"):
        run_queued_synchronous_network(
            network,
            _initial(network),
            **kwargs,
            lane_counts={"source": 1, "sink": 1},
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.zeros((1, 1, 1), dtype=np.float64),
        )


def test_two_asymmetric_sources_retain_axis_order_and_close_mass_ledger() -> None:
    network = _two_source_network()
    initial = _initial(network)
    initial["source_a"][:] = network.links[0].fd.jam_density
    arrivals = np.array(
        [
            [[2.0], [0.5]],
            [[0.0], [0.25]],
            [[0.0], [0.0]],
        ],
        dtype=np.float64,
    )

    result = run_queued_synchronous_network(
        network,
        initial,
        source_link_ids=("source_a", "source_b"),
        sink_link_ids=("sink",),
        class_ids=("aggregate_vehicle",),
        lane_counts={"source_a": 1, "source_b": 1, "sink": 1},
        initial_queues=np.array([[0.1], [0.0]], dtype=np.float64),
        arrival_rates=arrivals,
    )

    assert result.source_link_ids == ("source_a", "source_b")
    assert result.arrival_rates.shape == (3, 2, 1)
    assert result.queues.shape == (4, 2, 1)
    assert result.step_start_available_rates[0, 0, 0] == 3.0
    assert result.step_start_available_rates[0, 1, 0] == 0.5
    assert result.admitted_rates[0, 0, 0] == 0.0
    assert result.admitted_rates[0, 1, 0] == 0.5
    assert result.queues[1, 0, 0] == pytest.approx(0.3)
    assert result.queues[1, 1, 0] == 0.0
    for source_index, source_id in enumerate(result.source_link_ids):
        np.testing.assert_array_equal(
            result.network_result.source_demand_history[source_id],
            result.step_start_available_rates[:, source_index, 0],
        )
        np.testing.assert_array_equal(
            result.network_result.source_inflows[source_id],
            result.admitted_rates[:, source_index, 0],
        )
    np.testing.assert_allclose(result.augmented_mass_ledger.step_residuals, 0.0, atol=1e-14)
    np.testing.assert_allclose(
        result.augmented_mass_ledger.cumulative_residuals,
        0.0,
        atol=1e-14,
    )


def test_rejects_multiple_classes() -> None:
    network = _line_network()
    with pytest.raises(ValueError, match="exactly one aggregate"):
        run_queued_synchronous_network(
            network,
            _initial(network),
            source_link_ids=("source",),
            sink_link_ids=("sink",),
            class_ids=("car", "truck"),
            lane_counts={"source": 1, "sink": 1},
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.zeros((1, 1, 1), dtype=np.float64),
        )



def test_rejects_two_source_axis_order_and_missing_dimensions() -> None:
    network = _two_source_network()
    common = {
        "network": network,
        "initial_densities": _initial(network),
        "sink_link_ids": ("sink",),
        "class_ids": ("aggregate_vehicle",),
        "lane_counts": {"source_a": 1, "source_b": 1, "sink": 1},
    }
    with pytest.raises(ValueError, match="source_link_ids.*network link order"):
        run_queued_synchronous_network(
            common["network"],
            common["initial_densities"],
            source_link_ids=("source_b", "source_a"),
            sink_link_ids=common["sink_link_ids"],
            class_ids=common["class_ids"],
            lane_counts=common["lane_counts"],
            initial_queues=np.zeros((2, 1), dtype=np.float64),
            arrival_rates=np.zeros((1, 2, 1), dtype=np.float64),
        )
    with pytest.raises(ValueError, match="initial_queues must be 2-dimensional"):
        run_queued_synchronous_network(
            common["network"],
            common["initial_densities"],
            source_link_ids=("source_a", "source_b"),
            sink_link_ids=common["sink_link_ids"],
            class_ids=common["class_ids"],
            lane_counts=common["lane_counts"],
            initial_queues=np.zeros(2, dtype=np.float64),
            arrival_rates=np.zeros((1, 2, 1), dtype=np.float64),
        )
    with pytest.raises(ValueError, match="arrival_rates must be 3-dimensional"):
        run_queued_synchronous_network(
            common["network"],
            common["initial_densities"],
            source_link_ids=("source_a", "source_b"),
            sink_link_ids=common["sink_link_ids"],
            class_ids=common["class_ids"],
            lane_counts=common["lane_counts"],
            initial_queues=np.zeros((2, 1), dtype=np.float64),
            arrival_rates=np.zeros((1, 2), dtype=np.float64),
        )


def test_rejects_source_sink_and_link_order_mismatches() -> None:
    two_sink = _two_sink_network()
    with pytest.raises(ValueError, match="sink_link_ids.*network link order"):
        run_queued_synchronous_network(
            two_sink,
            _initial(two_sink),
            source_link_ids=("source",),
            sink_link_ids=("sink_b", "sink_a"),
            class_ids=("aggregate_vehicle",),
            lane_counts={"source": 1, "sink_a": 1, "sink_b": 1},
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.zeros((1, 1, 1), dtype=np.float64),
        )
    line = _line_network()
    with pytest.raises(ValueError, match="lane_counts keys and order"):
        run_queued_synchronous_network(
            line,
            _initial(line),
            source_link_ids=("source",),
            sink_link_ids=("sink",),
            class_ids=("aggregate_vehicle",),
            lane_counts={"sink": 1, "source": 1},
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.zeros((1, 1, 1), dtype=np.float64),
        )
    reversed_initial = dict(reversed(tuple(_initial(line).items())))
    with pytest.raises(ValueError, match="initial_densities keys and order"):
        run_queued_synchronous_network(
            line,
            reversed_initial,
            source_link_ids=("source",),
            sink_link_ids=("sink",),
            class_ids=("aggregate_vehicle",),
            lane_counts={"source": 1, "sink": 1},
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.zeros((1, 1, 1), dtype=np.float64),
        )


class _HostileIdentifier(str):
    """A visibly different key that lies about equality with a target string."""

    def __new__(cls, displayed: str, alias: str) -> _HostileIdentifier:
        value = super().__new__(cls, displayed)
        value._alias = alias
        return value

    def __hash__(self) -> int:
        return hash(self._alias)

    def __eq__(self, other: object) -> bool:
        return other == self._alias

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)


@pytest.mark.parametrize("field", ["initial_densities", "lane_counts"])
def test_hostile_string_subclass_cannot_alias_ordered_link_keys(field: str) -> None:
    network = _line_network()
    forged_source = _HostileIdentifier("NOT_SOURCE", "source")
    forged_sink = _HostileIdentifier("NOT_SINK", "sink")
    initial: object = {
        forged_source: np.zeros(2, dtype=np.float64),
        forged_sink: np.zeros(2, dtype=np.float64),
    }
    lanes: object = {forged_source: 1, forged_sink: 1}
    if field == "initial_densities":
        lanes = {"source": 1, "sink": 1}
    else:
        initial = _initial(network)

    with pytest.raises(TypeError, match=rf"{field} key\[0\].*exact built-in string"):
        run_queued_synchronous_network(
            network,
            initial,
            source_link_ids=("source",),
            sink_link_ids=("sink",),
            class_ids=("aggregate_vehicle",),
            lane_counts=lanes,
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.ones((1, 1, 1), dtype=np.float64),
        )


@pytest.mark.parametrize("boundary", ["source_demands", "sink_supplies"])
def test_hostile_string_subclass_cannot_alias_network_boundary_keys(boundary: str) -> None:
    source_key: str = "source"
    sink_key: str = "sink"
    if boundary == "source_demands":
        source_key = _HostileIdentifier("NOT_SOURCE", "source")
    else:
        sink_key = _HostileIdentifier("NOT_SINK", "sink")
    network = SynchronousNetworkCTM(
        links=(
            _link("source", None, "junction"),
            _link("sink", "junction", None),
        ),
        junctions=(
            NetworkJunction(
                node_id="junction",
                node_type="one_to_one",
                incoming_links=("source",),
                outgoing_links=("sink",),
            ),
        ),
        dt=0.1,
        source_demands={source_key: 0.0},
        sink_supplies={sink_key: 10.0},
    )

    with pytest.raises(TypeError, match=rf"{boundary} key\[0\].*exact built-in string"):
        _run(network=network, arrivals=(1.0,))


def test_unicode_road_identities_are_supported_by_evidence_digest() -> None:
    network = SynchronousNetworkCTM(
        links=(
            _link("源", None, "节点"),
            _link("汇", "节点", None),
        ),
        junctions=(
            NetworkJunction(
                node_id="节点",
                node_type="one_to_one",
                incoming_links=("源",),
                outgoing_links=("汇",),
            ),
        ),
        dt=0.1,
        source_demands={"源": 0.0},
        sink_supplies={"汇": 10.0},
    )
    result = run_queued_synchronous_network(
        network,
        _initial(network),
        source_link_ids=("源",),
        sink_link_ids=("汇",),
        class_ids=("车辆",),
        lane_counts={"源": 1, "汇": 1},
        initial_queues=np.zeros((1, 1), dtype=np.float64),
        arrival_rates=np.ones((2, 1, 1), dtype=np.float64),
    )

    assert len(result.ordered_identity_binding_sha256) == 64
    assert result.source_link_ids == ("源",)
    assert result.sink_link_ids == ("汇",)
    assert result.class_ids == ("车辆",)


def test_non_utf8_identifier_is_rejected_before_network_stepping() -> None:
    network = _line_network()
    with pytest.raises(ValueError, match=r"class_ids\[0\].*strict UTF-8"):
        run_queued_synchronous_network(
            network,
            _initial(network),
            source_link_ids=("source",),
            sink_link_ids=("sink",),
            class_ids=("bad\ud800",),
            lane_counts={"source": 1, "sink": 1},
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.ones((1, 1, 1), dtype=np.float64),
        )


@pytest.mark.parametrize("lane_value", [0, -1, 1.0, "1", True])
def test_lane_counts_are_exact_positive_integers(lane_value: object) -> None:
    network = _line_network()
    error = ValueError if type(lane_value) is int and lane_value <= 0 else TypeError
    with pytest.raises(error, match="lane_counts"):
        run_queued_synchronous_network(
            network,
            _initial(network),
            source_link_ids=("source",),
            sink_link_ids=("sink",),
            class_ids=("aggregate_vehicle",),
            lane_counts={"source": lane_value, "sink": 1},
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.ones((1, 1, 1), dtype=np.float64),
        )


def test_nonunit_lane_accounting_fails_against_single_lane_solver_units() -> None:
    network = _line_network()
    with pytest.raises(ValueError, match="must equal one"):
        run_queued_synchronous_network(
            network,
            _initial(network),
            source_link_ids=("source",),
            sink_link_ids=("sink",),
            class_ids=("aggregate_vehicle",),
            lane_counts={"source": 2, "sink": 1},
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.ones((2, 1, 1), dtype=np.float64),
        )


def test_nonunit_lane_count_is_rejected_even_for_an_all_zero_horizon() -> None:
    network = _line_network()
    with pytest.raises(ValueError, match="must equal one"):
        run_queued_synchronous_network(
            network,
            _initial(network),
            source_link_ids=("source",),
            sink_link_ids=("sink",),
            class_ids=("aggregate_vehicle",),
            lane_counts={"source": 1, "sink": 2},
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=np.zeros((1, 1, 1), dtype=np.float64),
        )


@pytest.mark.parametrize(
    "invalid_arrivals",
    [
        [1.0],
        np.ones(1, dtype=np.float64),
        np.ones((1, 1), dtype=np.float64),
        np.ones((1, 1, 1), dtype=np.float32),
        np.array([[["1.0"]]], dtype=object),
    ],
)
def test_arrival_axis_and_dtype_are_not_broadcast_or_coerced(
    invalid_arrivals: object,
) -> None:
    network = _line_network()
    with pytest.raises((TypeError, ValueError), match="arrival_rates"):
        run_queued_synchronous_network(
            network,
            _initial(network),
            source_link_ids=("source",),
            sink_link_ids=("sink",),
            class_ids=("aggregate_vehicle",),
            lane_counts={"source": 1, "sink": 1},
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=invalid_arrivals,
        )


class _HostileFloat:
    def __float__(self) -> float:
        raise AssertionError("hostile conversion must not execute")


def test_text_and_hostile_numeric_conversion_are_rejected_before_conversion() -> None:
    network = _line_network(sink_supply="10.0")
    with pytest.raises(TypeError, match="sink_supplies"):
        _run(network=network, arrivals=(1.0,))

    hostile_signal_network = _line_network(sink_supply=lambda _time: _HostileFloat())
    with pytest.raises(TypeError, match="sink_supplies"):
        _run(network=hostile_signal_network, arrivals=(1.0,))

    valid = _line_network()
    hostile_array = np.array([[[_HostileFloat()]]], dtype=object)
    with pytest.raises(TypeError, match="arrival_rates.*float64"):
        run_queued_synchronous_network(
            valid,
            _initial(valid),
            source_link_ids=("source",),
            sink_link_ids=("sink",),
            class_ids=("aggregate_vehicle",),
            lane_counts={"source": 1, "sink": 1},
            initial_queues=np.zeros((1, 1), dtype=np.float64),
            arrival_rates=hostile_array,
        )


def test_public_histories_are_irreversibly_readonly() -> None:
    result = _run()
    arrays = (
        result.times,
        *result.link_densities.values(),
        result.arrival_rates,
        result.step_start_available_rates,
        result.admitted_rates,
        result.queues,
        result.sink_discharge_rates,
        result.reconstructed_network_mass,
        result.solver_independent_mass_difference,
    )
    for values in arrays:
        assert not values.flags.writeable
        with pytest.raises(ValueError):
            values.setflags(write=True)
    with pytest.raises(TypeError):
        result.lane_counts["source"] = 2  # type: ignore[index]


def test_public_result_rejects_digest_mass_lane_and_identity_tampering() -> None:
    result = _run(network=_two_sink_network())
    with pytest.raises(ValueError, match="binding.*identities and evidence"):
        replace(result, ordered_identity_binding_sha256="0" * 64)

    forged_mass = result.reconstructed_network_mass.copy()
    forged_mass[1] = np.nextafter(forged_mass[1], np.inf)
    with pytest.raises(ValueError, match=r"density\*dx\*lane_count"):
        replace(result, reconstructed_network_mass=forged_mass)

    with pytest.raises(ValueError, match="sink_link_ids.*replay-spec order"):
        replace(result, sink_link_ids=("sink_b", "sink_a"))

    with pytest.raises(ValueError, match="must equal one"):
        replace(
            result,
            lane_counts=MappingProxyType({"source": 2, "sink_a": 1, "sink_b": 1}),
        )


def test_nested_network_mapping_order_and_hostile_alias_tampering_are_rejected() -> None:
    result = _run()
    reordered = replace(
        result.network_result,
        link_densities=dict(reversed(tuple(result.network_result.link_densities.items()))),
    )
    with pytest.raises(ValueError, match="link_densities keys and order"):
        replace(result, network_result=reordered)

    forged_source = _HostileIdentifier("BOGUS_LINK_KEY", "source")
    forged_densities = {
        forged_source: result.network_result.link_densities["source"],
        "sink": result.network_result.link_densities["sink"],
    }
    aliased = replace(result.network_result, link_densities=forged_densities)
    with pytest.raises(TypeError, match=r"link_densities keys.*exact built-in strings"):
        replace(result, network_result=aliased)

    forged_node = _HostileIdentifier("BOGUS_NODE_KEY", "junction")
    forged_steps = tuple(
        {forged_node: step["junction"]} for step in result.network_result.node_flow_history
    )
    aliased_nodes = replace(result.network_result, node_flow_history=forged_steps)
    with pytest.raises(TypeError, match=r"node_flow_history\[0\] keys.*exact built-in"):
        replace(result, network_result=aliased_nodes)


def test_nested_network_hostile_numeric_array_is_rejected_before_conversion() -> None:
    result = _run(arrivals=(1.0,))
    forged_network_result = object.__new__(type(result.network_result))
    for field_name in result.network_result.__dataclass_fields__:
        object.__setattr__(
            forged_network_result,
            field_name,
            getattr(result.network_result, field_name),
        )
    hostile = np.array(
        [[_HostileFloat(), _HostileFloat()], [_HostileFloat(), _HostileFloat()]],
        dtype=object,
    )
    forged_densities = dict(result.network_result.link_densities)
    forged_densities["source"] = hostile
    object.__setattr__(
        forged_network_result,
        "link_densities",
        MappingProxyType(forged_densities),
    )

    with pytest.raises(TypeError, match="immutable exact C-contiguous float64 evidence"):
        replace(result, network_result=forged_network_result)


def test_nested_network_mapping_is_snapshotted_once_before_revalidation() -> None:
    result = _run(arrivals=(1.0,))
    canonical = result.network_result.link_densities
    hostile_source = np.array(
        [[_HostileFloat(), _HostileFloat()], [_HostileFloat(), _HostileFloat()]],
        dtype=object,
    )

    class SwitchingMapping(Mapping[str, np.ndarray]):
        def __init__(self) -> None:
            self.reads = 0

        def __getitem__(self, key: str) -> np.ndarray:
            self.reads += 1
            if self.reads <= len(canonical):
                return canonical[key]
            return hostile_source if key == "source" else canonical[key]

        def __iter__(self) -> Iterator[str]:
            return iter(canonical)

        def __len__(self) -> int:
            return len(canonical)

    switching = SwitchingMapping()
    forged_network_result = object.__new__(type(result.network_result))
    for field_name in result.network_result.__dataclass_fields__:
        object.__setattr__(
            forged_network_result,
            field_name,
            getattr(result.network_result, field_name),
        )
    object.__setattr__(
        forged_network_result,
        "link_densities",
        MappingProxyType(switching),
    )

    isolated = replace(result, network_result=forged_network_result)

    assert switching.reads == len(canonical)
    _ = switching["source"]
    assert isolated.network_result.link_densities["source"].dtype == np.dtype(np.float64)


def test_nested_network_mapping_duplicate_iteration_keys_fail_before_value_reads() -> None:
    result = _run(arrivals=(1.0,))
    canonical = result.network_result.link_densities

    class DuplicateKeyMapping(Mapping[str, np.ndarray]):
        def __init__(self) -> None:
            self.reads: list[str] = []

        def __getitem__(self, key: str) -> np.ndarray:
            self.reads.append(key)
            return canonical[key]

        def __iter__(self) -> Iterator[str]:
            return iter(("source", "source", "sink"))

        def __len__(self) -> int:
            return 3

    duplicate = DuplicateKeyMapping()
    forged_network_result = object.__new__(type(result.network_result))
    for field_name in result.network_result.__dataclass_fields__:
        object.__setattr__(
            forged_network_result,
            field_name,
            getattr(result.network_result, field_name),
        )
    object.__setattr__(
        forged_network_result,
        "link_densities",
        MappingProxyType(duplicate),
    )

    with pytest.raises(TypeError, match="keys must be unique"):
        replace(result, network_result=forged_network_result)
    assert duplicate.reads == []


def test_nonbinding_capacity_factor_still_changes_evidence_binding() -> None:
    def network_with_factor(
        factor: float | object,
        *,
        sink_supply: object = 10.0,
    ) -> SynchronousNetworkCTM:
        return SynchronousNetworkCTM(
            links=(
                _link("source", None, "junction"),
                _link("sink", "junction", None),
            ),
            junctions=(
                NetworkJunction(
                    node_id="junction",
                    node_type="one_to_one",
                    incoming_links=("source",),
                    outgoing_links=("sink",),
                    movement_capacity_factors=(factor,),
                ),
            ),
            dt=0.1,
            source_demands={"source": 0.0},
            sink_supplies={"sink": sink_supply},
        )

    lower = _run(network=network_with_factor(0.8), arrivals=(0.1, 0.1))
    higher = _run(network=network_with_factor(0.9), arrivals=(0.1, 0.1))
    for link_id in lower.link_ids:
        np.testing.assert_array_equal(lower.link_densities[link_id], higher.link_densities[link_id])
    assert lower.ordered_identity_binding_sha256 != higher.ordered_identity_binding_sha256
    with pytest.raises(ValueError, match="binding.*identities and evidence"):
        replace(
            higher,
            ordered_identity_binding_sha256=lower.ordered_identity_binding_sha256,
        )

    timed = _run(
        network=network_with_factor(
            lambda time: 0.8 + 0.1 * time,
            sink_supply=lambda time: 9.0 - time,
        ),
        arrivals=(0.1, 0.1, 0.1),
    )
    np.testing.assert_allclose(
        np.array(
            [
                step["junction"].movement_capacity_factors[0]
                for step in timed.network_result.node_flow_history
            ]
        ),
        np.array([0.8, 0.81, 0.82]),
    )
    np.testing.assert_allclose(
        timed.network_result.sink_supply_history["sink"],
        np.array([9.0, 8.9, 8.8]),
    )


def test_acyclicity_precondition_is_retained_in_result_binding() -> None:
    unchecked_network = _line_network()
    checked_network = replace(unchecked_network, require_acyclic=True)
    unchecked = _run(network=unchecked_network, arrivals=(0.1, 0.1))
    checked = _run(network=checked_network, arrivals=(0.1, 0.1))

    for link_id in unchecked.link_ids:
        np.testing.assert_array_equal(
            unchecked.link_densities[link_id],
            checked.link_densities[link_id],
        )
    assert unchecked.require_acyclic is False
    assert checked.require_acyclic is True
    assert unchecked.ordered_identity_binding_sha256 != checked.ordered_identity_binding_sha256
    with pytest.raises(ValueError, match="binding.*identities and evidence"):
        replace(checked, ordered_identity_binding_sha256=unchecked.ordered_identity_binding_sha256)

    cyclic = _run(network=_cycle_network(), arrivals=(0.1, 0.1))
    with pytest.raises(ValueError, match="retained cyclic road network"):
        replace(cyclic, require_acyclic=True)


def test_direct_result_construction_revalidates_nested_queue_binding() -> None:
    result = _run()
    forged_queue = object.__new__(type(result.external_queues))
    for field_name in result.external_queues.__dataclass_fields__:
        object.__setattr__(
            forged_queue,
            field_name,
            getattr(result.external_queues, field_name),
        )
    object.__setattr__(forged_queue, "source_ids", ("other_source",))

    with pytest.raises(ValueError, match="binding.*ordered identities"):
        QueuedNetworkSimulationResult(
            source_link_ids=result.source_link_ids,
            sink_link_ids=result.sink_link_ids,
            class_ids=result.class_ids,
            link_ids=result.link_ids,
            lane_counts=result.lane_counts,
            mass_balance_tolerance=result.mass_balance_tolerance,
            require_acyclic=result.require_acyclic,
            network_result=result.network_result,
            external_queues=forged_queue,
            reconstructed_network_mass=result.reconstructed_network_mass,
            augmented_mass_ledger=result.augmented_mass_ledger,
            solver_independent_mass_difference=result.solver_independent_mass_difference,
            ordered_identity_binding_sha256=result.ordered_identity_binding_sha256,
        )
