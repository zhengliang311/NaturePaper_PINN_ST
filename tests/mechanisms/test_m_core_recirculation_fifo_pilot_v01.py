"""Check the fixed recirculation/partial-FIFO mechanism construction."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from cascade_pinn.mechanisms import m_core_recirculation_fifo_pilot_v01 as subject


def _case(
    *,
    grid: str = "G2",
    topology: str = "MATCHED_RETURN_OFF",
    structure: str = "PF0_CROSS_FIFO_NONE",
    epsilon: float = 0.0,
) -> subject.RecirculationFIFOCascadeCase:
    return subject.RecirculationFIFOCascadeCase(grid, topology, structure, epsilon)


@pytest.mark.parametrize(
    ("grid", "cells", "dt", "pre_steps", "analysis_steps"),
    [("G2", 16, 0.025, 80, 1200), ("G3", 32, 0.0125, 160, 2400)],
)
@pytest.mark.parametrize(
    ("topology", "arrival", "densities"),
    [
        (
            "MATCHED_RETURN_OFF",
            0.4,
            (0.4, 0.4, 0.4, 0.0, 0.2, 0.2),
        ),
        (
            "MATCHED_RETURN_ON",
            0.2,
            (0.2, 0.4, 0.4, 0.2, 0.0, 0.2),
        ),
    ],
)
def test_builds_fixed_six_link_recirculation_network_and_steady_state(
    grid: str,
    cells: int,
    dt: float,
    pre_steps: int,
    analysis_steps: int,
    topology: str,
    arrival: float,
    densities: tuple[float, ...],
) -> None:
    inputs = subject.build_recirculation_fifo_inputs(
        _case(grid=grid, topology=topology)
    )
    assert subject.LINK_ORDER == (
        "SOURCE",
        "UPSTREAM",
        "DOWNSTREAM",
        "FEEDBACK_RETURN",
        "MATCHED_BYPASS",
        "PRIMARY_EXIT",
    )
    assert subject.NODE_ORDER == ("A", "B", "C")
    assert subject.ENDPOINT_WINDOW == (2.0, 20.0)
    assert subject.ANALYSIS_END == 32.0
    assert subject.MINIMUM_BLOCKING_DURATION == 0.25
    assert inputs.network.link_ids == subject.LINK_ORDER
    assert inputs.network.node_ids == subject.NODE_ORDER
    assert inputs.network.dt == dt
    assert not inputs.network.require_acyclic
    assert inputs.network.source_demands == {"SOURCE": arrival}
    assert inputs.network.sink_supplies == {
        "MATCHED_BYPASS": 0.5,
        "PRIMARY_EXIT": 0.5,
    }
    assert inputs.source_arrival_rate == arrival
    assert inputs.lane_counts == {link_id: 1 for link_id in subject.LINK_ORDER}
    assert inputs.pre_event_arrival_rates.shape == (pre_steps, 1, 1)
    assert inputs.analysis_arrival_rates.shape == (analysis_steps, 1, 1)
    assert np.all(inputs.pre_event_arrival_rates == arrival)
    assert np.all(inputs.analysis_arrival_rates == arrival)

    expected_endpoints = (
        (None, "A"),
        ("A", "B"),
        ("B", "C"),
        ("C", "A"),
        ("C", None),
        ("C", None),
    )
    for link, endpoints, density in zip(
        inputs.network.links, expected_endpoints, densities, strict=True
    ):
        assert (link.upstream_node, link.downstream_node) == endpoints
        assert link.length == 1.0
        assert link.n_cells == cells
        assert link.fd.free_flow_speed == 1.0
        assert link.fd.congestion_wave_speed == 1.0
        assert link.fd.jam_density == 1.0
        assert link.fd.capacity == 0.5
        np.testing.assert_array_equal(inputs.initial_densities[link.link_id], density)

    node_a, node_b, node_c = inputs.network.junctions
    assert node_a.node_type == "priority_merge"
    assert node_a.incoming_links == ("SOURCE", "FEEDBACK_RETURN")
    assert node_a.outgoing_links == ("UPSTREAM",)
    assert node_a.priorities == (1.0, 1.0)
    assert node_b.node_type == "one_to_one"
    assert node_b.incoming_links == ("UPSTREAM",)
    assert node_b.outgoing_links == ("DOWNSTREAM",)
    assert node_c.node_type == "mutual_restriction_partial_fifo"
    assert node_c.incoming_links == ("DOWNSTREAM",)
    assert node_c.outgoing_links == (
        "FEEDBACK_RETURN",
        "MATCHED_BYPASS",
        "PRIMARY_EXIT",
    )


@pytest.mark.parametrize("topology", subject.TOPOLOGY_ORDER)
@pytest.mark.parametrize("structure", subject.RESTRICTION_STRUCTURE_IDS)
def test_zero_event_is_the_same_analytic_steady_flow_for_every_fifo_structure(
    topology: str,
    structure: str,
) -> None:
    inputs = subject.build_recirculation_fifo_inputs(
        _case(topology=topology, structure=structure)
    )
    flows = inputs.network.compute_flows(inputs.initial_densities, time=2.0)
    expected_c = (
        [0.0, 0.2, 0.2]
        if topology == "MATCHED_RETURN_OFF"
        else [0.2, 0.0, 0.2]
    )
    assert flows.source_inflows == {"SOURCE": inputs.source_arrival_rate}
    assert flows.sink_outflows == {
        "MATCHED_BYPASS": expected_c[1],
        "PRIMARY_EXIT": 0.2,
    }
    np.testing.assert_allclose(flows.node_flows["A"].result.outgoing_flows, [0.4])
    np.testing.assert_allclose(flows.node_flows["B"].result.outgoing_flows, [0.4])
    np.testing.assert_allclose(flows.node_flows["C"].result.movement_flows, [expected_c])
    assert float(np.sum(flows.node_flows["C"].result.outgoing_flows)) == pytest.approx(0.4)


@pytest.mark.parametrize("topology", subject.TOPOLOGY_ORDER)
@pytest.mark.parametrize(
    ("structure", "active_branch_flow", "total_flow"),
    [
        ("PF0_CROSS_FIFO_NONE", 0.2, 0.25),
        ("PF1_NESTED_TWO_STRIP", 0.05, 0.10),
        ("PF2_ACTIVE_PAIR_FULL_FIFO", 0.05, 0.10),
    ],
)
def test_strong_event_platform_matches_partial_fifo_node_algebra(
    topology: str,
    structure: str,
    active_branch_flow: float,
    total_flow: float,
) -> None:
    inputs = subject.build_recirculation_fifo_inputs(
        _case(topology=topology, structure=structure, epsilon=0.8)
    )
    node_c = inputs.network.compute_flows(
        inputs.initial_densities, time=2.0
    ).node_flows["C"]
    branch_index = 1 if topology == "MATCHED_RETURN_OFF" else 0
    dormant_index = 0 if topology == "MATCHED_RETURN_OFF" else 1
    expected = np.zeros((1, 3), dtype=np.float64)
    expected[0, branch_index] = active_branch_flow
    expected[0, 2] = 0.05
    np.testing.assert_allclose(node_c.effective_outgoing_supplies[2], 0.05)
    np.testing.assert_allclose(node_c.result.movement_flows, expected)
    assert node_c.result.movement_flows[0, dormant_index] == 0.0
    assert float(np.sum(node_c.result.outgoing_flows)) == pytest.approx(total_flow)


def test_event_profile_changes_only_the_c_primary_exit_movement() -> None:
    inputs = subject.build_recirculation_fifo_inputs(_case(epsilon=0.8))
    node_a, node_b, node_c = inputs.network.junctions
    for time, expected in (
        (0.0, 1.0),
        (1.999, 1.0),
        (2.0, 0.2),
        (4.0, 0.2),
        (5.0, 0.4),
        (6.0, 0.6),
        (8.0, 1.0),
        (32.0, 1.0),
    ):
        np.testing.assert_array_equal(node_a.factors_at(time), [1.0, 1.0])
        np.testing.assert_array_equal(node_b.factors_at(time), [1.0])
        factors = node_c.factors_at(time)
        np.testing.assert_array_equal(factors[:2], [1.0, 1.0])
        assert factors[2] == pytest.approx(expected)


@pytest.mark.parametrize(
    "fields",
    [
        {"solver_grid_id": "G1"},
        {"topology_id": "UNKNOWN"},
        {"restriction_structure_id": "PF0"},
        {"epsilon": 0.5},
        {"epsilon": 0},
    ],
)
def test_rejects_cases_outside_the_fixed_design(fields: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        subject.RecirculationFIFOCascadeCase(**fields)


def test_build_rejects_non_case_input() -> None:
    with pytest.raises(TypeError, match="RecirculationFIFOCascadeCase"):
        subject.build_recirculation_fifo_inputs(object())  # type: ignore[arg-type]


def test_run_hands_terminal_density_and_queue_to_the_analysis_segment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = subject.build_recirculation_fifo_inputs(_case(epsilon=0.8))
    calls: list[tuple[object, object, dict[str, object]]] = []
    pre_event = SimpleNamespace(
        link_densities={
            link_id: np.stack((density, density + 0.01))
            for link_id, density in inputs.initial_densities.items()
        },
        queues=np.array([[[0.0]], [[0.125]]], dtype=np.float64),
    )
    analysis = object()

    def spy(network: object, density: object, **kwargs: object) -> object:
        calls.append((network, density, kwargs))
        return pre_event if len(calls) == 1 else analysis

    monkeypatch.setattr(subject, "build_recirculation_fifo_inputs", lambda case: inputs)
    monkeypatch.setattr(subject.queued_network, "run_queued_synchronous_network", spy)
    result = subject.run_recirculation_fifo_case(inputs.case)
    assert result.inputs is inputs
    assert result.pre_event is pre_event
    assert result.analysis is analysis
    assert len(calls) == 2
    first_network, first_density, first = calls[0]
    second_network, second_density, second = calls[1]
    assert first_network is second_network is inputs.network
    assert first_density is inputs.initial_densities
    assert first["start_time"] == 0.0
    assert second["start_time"] == 2.0
    assert first["source_link_ids"] == second["source_link_ids"] == subject.SOURCE_IDS
    assert first["sink_link_ids"] == second["sink_link_ids"] == subject.SINK_IDS
    assert first["class_ids"] == second["class_ids"] == subject.CLASS_IDS
    assert first["arrival_rates"] is inputs.pre_event_arrival_rates
    assert second["arrival_rates"] is inputs.analysis_arrival_rates
    np.testing.assert_array_equal(first["initial_queues"], np.zeros((1, 1)))
    np.testing.assert_array_equal(second["initial_queues"], [[0.125]])
    for link_id, density in second_density.items():
        np.testing.assert_array_equal(density, pre_event.link_densities[link_id][-1])
        assert not np.shares_memory(density, pre_event.link_densities[link_id])
    assert not np.shares_memory(second["initial_queues"], pre_event.queues)
