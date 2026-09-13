"""Check the fixed midpoint-cut recirculation control construction."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from cascade_pinn.mechanisms import m_core_recirculation_cut_pilot_v01 as subject
from cascade_pinn.mechanisms import m_core_recirculation_fifo_pilot_v01 as loop_subject


def _case(
    *,
    grid: str = "G2",
    topology: str = subject.TOPOLOGY_ID,
    structure: str = "PF0_CROSS_FIFO_NONE",
    epsilon: float = 0.0,
) -> subject.RecirculationCutCase:
    return subject.RecirculationCutCase(grid, topology, structure, epsilon)


@pytest.mark.parametrize(
    ("grid", "cells", "half_cells", "dt", "pre_steps", "analysis_steps"),
    [
        ("G2", 16, 8, 0.025, 80, 1200),
        ("G3", 32, 16, 0.0125, 160, 2400),
    ],
)
def test_builds_fixed_seven_link_midpoint_cut_design(
    grid: str,
    cells: int,
    half_cells: int,
    dt: float,
    pre_steps: int,
    analysis_steps: int,
) -> None:
    inputs = subject.build_recirculation_cut_inputs(_case(grid=grid))

    assert subject.DESIGN_ID == "M_CORE_RECIRCULATION_CUT_PILOT_V01"
    assert subject.TOPOLOGY_ORDER == ("MATCHED_RETURN_CUT_INDEPENDENT",)
    assert subject.LINK_ORDER == (
        "SOURCE",
        "INDEPENDENT_FEED",
        "UPSTREAM",
        "DOWNSTREAM",
        "FEEDBACK_RETURN",
        "MATCHED_BYPASS",
        "PRIMARY_EXIT",
    )
    assert subject.SOURCE_IDS == ("SOURCE", "INDEPENDENT_FEED")
    assert subject.SINK_IDS == (
        "FEEDBACK_RETURN",
        "MATCHED_BYPASS",
        "PRIMARY_EXIT",
    )
    assert inputs.network.link_ids == subject.LINK_ORDER
    assert inputs.network.node_ids == ("A", "B", "C")
    assert inputs.network.dt == dt
    assert inputs.network.require_acyclic
    assert inputs.source_arrival_rates == {"SOURCE": 0.2, "INDEPENDENT_FEED": 0.2}
    assert inputs.network.source_demands == inputs.source_arrival_rates
    assert inputs.network.sink_supplies == {
        "FEEDBACK_RETURN": 0.5,
        "MATCHED_BYPASS": 0.5,
        "PRIMARY_EXIT": 0.5,
    }
    assert inputs.pre_event_arrival_rates.shape == (pre_steps, 2, 1)
    assert inputs.analysis_arrival_rates.shape == (analysis_steps, 2, 1)
    np.testing.assert_array_equal(inputs.pre_event_arrival_rates, 0.2)
    np.testing.assert_array_equal(inputs.analysis_arrival_rates, 0.2)

    expected_endpoints = (
        (None, "A"),
        (None, "A"),
        ("A", "B"),
        ("B", "C"),
        ("C", None),
        ("C", None),
        ("C", None),
    )
    expected_lengths = (1.0, 0.5, 1.0, 1.0, 0.5, 1.0, 1.0)
    expected_cells = (cells, half_cells, cells, cells, half_cells, cells, cells)
    expected_densities = (0.2, 0.2, 0.4, 0.4, 0.2, 0.0, 0.2)
    for link, endpoints, length, n_cells, density in zip(
        inputs.network.links,
        expected_endpoints,
        expected_lengths,
        expected_cells,
        expected_densities,
        strict=True,
    ):
        assert (link.upstream_node, link.downstream_node) == endpoints
        assert link.length == length
        assert link.n_cells == n_cells
        assert link.dx == pytest.approx(1.0 / cells)
        np.testing.assert_array_equal(inputs.initial_densities[link.link_id], density)

    assert sum(link.length for link in inputs.network.links) == 6.0
    assert sum(link.n_cells for link in inputs.network.links) == 6 * cells
    initial_mass = sum(
        float(np.sum(inputs.initial_densities[link.link_id])) * link.dx
        for link in inputs.network.links
    )
    assert initial_mass == pytest.approx(1.4)

    node_a, node_b, node_c = inputs.network.junctions
    assert node_a.node_type == "priority_merge"
    assert node_a.incoming_links == subject.SOURCE_IDS
    assert node_a.outgoing_links == ("UPSTREAM",)
    assert node_a.priorities == (1.0, 1.0)
    assert node_b.node_type == "one_to_one"
    assert node_b.incoming_links == ("UPSTREAM",)
    assert node_b.outgoing_links == ("DOWNSTREAM",)
    assert node_c.node_type == "mutual_restriction_partial_fifo"
    assert node_c.incoming_links == ("DOWNSTREAM",)
    assert node_c.outgoing_links == subject.SINK_IDS
    assert node_c.turning_ratios == ((0.5, 0.0, 0.5),)


@pytest.mark.parametrize("structure", subject.RESTRICTION_STRUCTURE_IDS)
def test_zero_event_is_the_same_analytic_steady_flow_for_every_fifo_structure(
    structure: str,
) -> None:
    inputs = subject.build_recirculation_cut_inputs(_case(structure=structure))
    flows = inputs.network.compute_flows(inputs.initial_densities, time=2.0)

    assert flows.source_inflows == {"SOURCE": 0.2, "INDEPENDENT_FEED": 0.2}
    assert flows.sink_outflows == {
        "FEEDBACK_RETURN": 0.2,
        "MATCHED_BYPASS": 0.0,
        "PRIMARY_EXIT": 0.2,
    }
    np.testing.assert_allclose(flows.node_flows["A"].result.incoming_flows, [0.2, 0.2])
    np.testing.assert_allclose(flows.node_flows["A"].result.outgoing_flows, [0.4])
    np.testing.assert_allclose(flows.node_flows["B"].result.outgoing_flows, [0.4])
    np.testing.assert_allclose(
        flows.node_flows["C"].result.movement_flows,
        [[0.2, 0.0, 0.2]],
    )


def test_midpoint_cut_preserves_on_steady_state_length_cells_mass_and_node_flows() -> None:
    cut = subject.build_recirculation_cut_inputs(_case(grid="G3"))
    loop = loop_subject.build_recirculation_fifo_inputs(
        loop_subject.RecirculationFIFOCascadeCase(
            "G3", "MATCHED_RETURN_ON", "PF0_CROSS_FIFO_NONE", 0.0
        )
    )

    assert sum(link.length for link in cut.network.links) == sum(
        link.length for link in loop.network.links
    )
    assert sum(link.n_cells for link in cut.network.links) == sum(
        link.n_cells for link in loop.network.links
    )
    cut_mass = sum(
        float(np.sum(cut.initial_densities[link.link_id])) * link.dx
        for link in cut.network.links
    )
    loop_mass = sum(
        float(np.sum(loop.initial_densities[link.link_id])) * link.dx
        for link in loop.network.links
    )
    assert cut_mass == pytest.approx(loop_mass)
    np.testing.assert_array_equal(
        np.concatenate(
            (
                cut.initial_densities["INDEPENDENT_FEED"],
                cut.initial_densities["FEEDBACK_RETURN"],
            )
        ),
        loop.initial_densities["FEEDBACK_RETURN"],
    )
    cut_flows = cut.network.compute_flows(cut.initial_densities, time=2.0)
    loop_flows = loop.network.compute_flows(loop.initial_densities, time=2.0)
    for node_id in ("A", "B", "C"):
        np.testing.assert_allclose(
            cut_flows.node_flows[node_id].result.outgoing_flows,
            loop_flows.node_flows[node_id].result.outgoing_flows,
        )


@pytest.mark.parametrize(
    ("structure", "feedback_flow", "total_flow"),
    [
        ("PF0_CROSS_FIFO_NONE", 0.2, 0.25),
        ("PF1_NESTED_TWO_STRIP", 0.05, 0.10),
        ("PF2_ACTIVE_PAIR_FULL_FIFO", 0.05, 0.10),
    ],
)
def test_strong_event_reuses_on_partial_fifo_node_algebra(
    structure: str,
    feedback_flow: float,
    total_flow: float,
) -> None:
    inputs = subject.build_recirculation_cut_inputs(
        _case(structure=structure, epsilon=0.8)
    )
    node_c = inputs.network.compute_flows(
        inputs.initial_densities, time=2.0
    ).node_flows["C"]
    np.testing.assert_allclose(node_c.effective_outgoing_supplies[2], 0.05)
    np.testing.assert_allclose(
        node_c.result.movement_flows,
        [[feedback_flow, 0.0, 0.05]],
    )
    assert float(np.sum(node_c.result.outgoing_flows)) == pytest.approx(total_flow)


def test_event_profile_changes_only_the_c_primary_exit_movement() -> None:
    inputs = subject.build_recirculation_cut_inputs(_case(epsilon=0.8))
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
        {"topology_id": "MATCHED_RETURN_ON"},
        {"restriction_structure_id": "PF0"},
        {"epsilon": 0.5},
        {"epsilon": 0},
    ],
)
def test_rejects_cases_outside_the_fixed_design(fields: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        subject.RecirculationCutCase(**fields)


def test_build_rejects_non_case_input() -> None:
    with pytest.raises(TypeError, match="RecirculationCutCase"):
        subject.build_recirculation_cut_inputs(object())  # type: ignore[arg-type]


def test_run_hands_both_terminal_queues_to_the_analysis_segment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = subject.build_recirculation_cut_inputs(_case(epsilon=0.8))
    calls: list[tuple[object, object, dict[str, object]]] = []
    pre_event = SimpleNamespace(
        link_densities={
            link_id: np.stack((density, density + 0.01))
            for link_id, density in inputs.initial_densities.items()
        },
        queues=np.array([[[0.0], [0.0]], [[0.125], [0.25]]], dtype=np.float64),
    )
    analysis = object()

    def spy(network: object, density: object, **kwargs: object) -> object:
        calls.append((network, density, kwargs))
        return pre_event if len(calls) == 1 else analysis

    monkeypatch.setattr(subject, "build_recirculation_cut_inputs", lambda case: inputs)
    monkeypatch.setattr(subject.queued_network, "run_queued_synchronous_network", spy)
    result = subject.run_recirculation_cut_case(inputs.case)

    assert result.inputs is inputs
    assert result.pre_event is pre_event
    assert result.analysis is analysis
    assert len(calls) == 2
    first_network, first_density, first = calls[0]
    second_network, second_density, second = calls[1]
    assert first_network is second_network is inputs.network
    assert first_density is inputs.initial_densities
    assert first["source_link_ids"] == second["source_link_ids"] == subject.SOURCE_IDS
    assert first["sink_link_ids"] == second["sink_link_ids"] == subject.SINK_IDS
    assert first["arrival_rates"] is inputs.pre_event_arrival_rates
    assert second["arrival_rates"] is inputs.analysis_arrival_rates
    assert first["start_time"] == 0.0
    assert second["start_time"] == 2.0
    np.testing.assert_array_equal(first["initial_queues"], np.zeros((2, 1)))
    np.testing.assert_array_equal(second["initial_queues"], [[0.125], [0.25]])
    for link_id, density in second_density.items():
        np.testing.assert_array_equal(density, pre_event.link_densities[link_id][-1])
        assert not np.shares_memory(density, pre_event.link_densities[link_id])
    assert not np.shares_memory(second["initial_queues"], pre_event.queues)


def test_strong_event_run_tracks_two_queues_and_closes_mass_balance() -> None:
    result = subject.run_recirculation_cut_case(
        _case(structure="PF1_NESTED_TWO_STRIP", epsilon=0.8)
    )

    assert result.pre_event.queues.shape == (81, 2, 1)
    assert result.analysis.queues.shape == (1201, 2, 1)
    np.testing.assert_array_equal(result.pre_event.queues, 0.0)
    assert np.all(result.analysis.queues >= 0.0)
    np.testing.assert_array_equal(
        result.analysis.queues[1:],
        result.inputs.network.dt
        * (
            result.analysis.step_start_available_rates
            - result.analysis.admitted_rates
        ),
    )
    for source_index, source_id in enumerate(subject.SOURCE_IDS):
        np.testing.assert_array_equal(
            result.analysis.network_result.source_demand_history[source_id],
            result.analysis.step_start_available_rates[:, source_index, 0],
        )
    for segment in (result.pre_event, result.analysis):
        assert np.max(np.abs(segment.solver_independent_mass_difference)) <= 1e-14
        assert np.max(np.abs(segment.augmented_mass_ledger.step_residuals)) <= 1e-14
        assert np.max(np.abs(segment.augmented_mass_ledger.cumulative_residuals)) <= 1e-12
