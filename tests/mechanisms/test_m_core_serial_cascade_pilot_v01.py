"""Check the serial-cascade construction without running its full experiment."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from cascade_pinn.mechanisms import m_core_serial_cascade_pilot_v01 as subject


def _factors(inputs: subject.SerialCascadeInputs, time: float) -> tuple[float, ...]:
    return tuple(float(node.factors_at(time)[0]) for node in inputs.network.junctions)


@pytest.mark.parametrize(
    ("grid", "cells", "dt", "pre_steps", "analysis_steps"),
    [("G2", 16, 0.025, 80, 720), ("G3", 32, 0.0125, 160, 1440)],
)
def test_builds_fixed_four_link_three_junction_serial_network(
    grid: str,
    cells: int,
    dt: float,
    pre_steps: int,
    analysis_steps: int,
) -> None:
    inputs = subject.build_serial_cascade_inputs(
        subject.SerialCascadeCase(grid, "DOWNSTREAM_EXIT", 0.5)
    )
    assert subject.LINK_ORDER == ("SOURCE", "UPSTREAM", "DOWNSTREAM", "EXIT")
    assert subject.NODE_ORDER == ("A", "B", "C")
    assert subject.MINIMUM_BLOCKING_DURATION == 0.25
    assert inputs.network.link_ids == subject.LINK_ORDER
    assert inputs.network.node_ids == subject.NODE_ORDER
    assert inputs.network.dt == dt
    assert inputs.network.require_acyclic
    assert inputs.network.source_demands == {"SOURCE": 0.4}
    assert inputs.network.sink_supplies == {"EXIT": 0.5}
    assert inputs.lane_counts == {link_id: 1 for link_id in subject.LINK_ORDER}
    assert inputs.source_arrival_rate == 0.4
    assert inputs.pre_event_arrival_rates.shape == (pre_steps, 1, 1)
    assert inputs.analysis_arrival_rates.shape == (analysis_steps, 1, 1)
    assert np.all(inputs.pre_event_arrival_rates == 0.4)
    assert np.all(inputs.analysis_arrival_rates == 0.4)
    expected_endpoints = (
        (None, "A"),
        ("A", "B"),
        ("B", "C"),
        ("C", None),
    )
    for link, endpoints in zip(inputs.network.links, expected_endpoints, strict=True):
        assert (link.upstream_node, link.downstream_node) == endpoints
        assert link.length == 1.0
        assert link.n_cells == cells
        assert link.fd.free_flow_speed == 1.0
        assert link.fd.congestion_wave_speed == 1.0
        assert link.fd.jam_density == 1.0
        assert link.fd.capacity == 0.5
        np.testing.assert_array_equal(inputs.initial_densities[link.link_id], 0.4)
    for node, incoming, outgoing in zip(
        inputs.network.junctions,
        subject.LINK_ORDER[:-1],
        subject.LINK_ORDER[1:],
        strict=True,
    ):
        assert node.node_type == "one_to_one"
        assert node.incoming_links == (incoming,)
        assert node.outgoing_links == (outgoing,)


@pytest.mark.parametrize(
    ("site", "expected_event_node"),
    [
        ("UPSTREAM_ENTRY", "A"),
        ("MIDDLE_TRANSFER", "B"),
        ("DOWNSTREAM_EXIT", "C"),
    ],
)
def test_event_profile_is_applied_only_at_the_selected_movement(
    site: str, expected_event_node: str
) -> None:
    inputs = subject.build_serial_cascade_inputs(subject.SerialCascadeCase("G2", site, 0.8))
    event_index = subject.NODE_ORDER.index(expected_event_node)
    for time, expected in (
        (0.0, 1.0),
        (1.999, 1.0),
        (2.0, 0.2),
        (4.0, 0.2),
        (5.0, 0.4),
        (6.0, 0.6),
        (8.0, 1.0),
        (20.0, 1.0),
    ):
        factors = _factors(inputs, time)
        assert factors[event_index] == pytest.approx(expected)
        assert factors[:event_index] + factors[event_index + 1 :] == (1.0, 1.0)


def test_uniform_initial_state_has_constant_point_four_flow() -> None:
    inputs = subject.build_serial_cascade_inputs(
        subject.SerialCascadeCase("G3", "DOWNSTREAM_EXIT", 0.8)
    )
    flows = inputs.network.compute_flows(inputs.initial_densities, time=0.0)
    assert flows.source_inflows == {"SOURCE": 0.4}
    assert flows.sink_outflows == {"EXIT": 0.4}
    for link_id in subject.LINK_ORDER:
        np.testing.assert_allclose(flows.link_fluxes[link_id], 0.4)
    for node_id in subject.NODE_ORDER:
        node_flow = flows.node_flows[node_id]
        np.testing.assert_allclose(node_flow.result.incoming_flows, [0.4])
        np.testing.assert_allclose(node_flow.result.outgoing_flows, [0.4])
        np.testing.assert_allclose(node_flow.raw_incoming_demands, [0.4])
        np.testing.assert_allclose(node_flow.raw_outgoing_supplies, [0.5])


def test_downstream_zero_dose_stays_unrestricted() -> None:
    inputs = subject.build_serial_cascade_inputs(
        subject.SerialCascadeCase("G2", "DOWNSTREAM_EXIT", 0.0)
    )
    assert all(_factors(inputs, time) == (1.0, 1.0, 1.0) for time in (0.0, 2.0, 5.0, 8.0))


@pytest.mark.parametrize(
    "case",
    [
        subject.SerialCascadeCase(grid, "DOWNSTREAM_EXIT", dose)
        for grid in ("G2", "G3")
        for dose in (0.0, 0.25, 0.5, 0.8)
    ]
    + [
        subject.SerialCascadeCase(grid, site, 0.8)
        for grid in ("G2", "G3")
        for site in ("MIDDLE_TRANSFER", "UPSTREAM_ENTRY")
    ],
)
def test_accepts_the_fixed_twelve_case_design(case: subject.SerialCascadeCase) -> None:
    assert isinstance(case, subject.SerialCascadeCase)


@pytest.mark.parametrize(
    "fields",
    [
        {"solver_grid_id": "G1", "event_site_id": "DOWNSTREAM_EXIT", "epsilon": 0.8},
        {"solver_grid_id": "G4", "event_site_id": "DOWNSTREAM_EXIT", "epsilon": 0.8},
        {"solver_grid_id": "G2", "event_site_id": "UNKNOWN", "epsilon": 0.8},
        {"solver_grid_id": "G2", "event_site_id": "MIDDLE_TRANSFER", "epsilon": 0.5},
        {"solver_grid_id": "G2", "event_site_id": "UPSTREAM_ENTRY", "epsilon": 0.0},
        {"solver_grid_id": "G2", "event_site_id": "DOWNSTREAM_EXIT", "epsilon": 0.75},
        {"solver_grid_id": "G2", "event_site_id": "DOWNSTREAM_EXIT", "epsilon": 0},
    ],
)
def test_rejects_cases_outside_the_fixed_design(fields: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        subject.SerialCascadeCase(**fields)


def test_build_rejects_non_case_input() -> None:
    with pytest.raises(TypeError, match="SerialCascadeCase"):
        subject.build_serial_cascade_inputs(object())  # type: ignore[arg-type]


def test_run_hands_terminal_density_and_queue_to_the_analysis_segment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = subject.build_serial_cascade_inputs(
        subject.SerialCascadeCase("G2", "DOWNSTREAM_EXIT", 0.5)
    )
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

    monkeypatch.setattr(subject, "build_serial_cascade_inputs", lambda case: inputs)
    monkeypatch.setattr(subject.queued_network, "run_queued_synchronous_network", spy)
    result = subject.run_serial_cascade_case(inputs.case)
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
