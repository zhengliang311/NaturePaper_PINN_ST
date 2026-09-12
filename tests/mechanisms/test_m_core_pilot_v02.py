"""Check pilot inputs and segment handoff without running traffic simulations."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from cascade_pinn.mechanisms import m_core_pilot_v02 as subject


@pytest.fixture(autouse=True)
def no_local_simulation(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject_simulation(*args: object, **kwargs: object) -> None:
        raise AssertionError("these tests must not run numerical traffic simulations")

    monkeypatch.setattr(subject.queued_network, "run_queued_synchronous_network", reject_simulation)


@pytest.fixture(scope="module")
def matched_inputs() -> tuple[subject.PilotInputs, subject.PilotInputs]:
    return tuple(
        subject.build_pilot_inputs(subject.PilotCase(topology_id=topology, epsilon=0.5))
        for topology in ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
    )


def _factors(node: object, time: float) -> tuple[float, ...]:
    return tuple(
        factor(time) if callable(factor) else factor for factor in node.movement_capacity_factors
    )


def test_off_on_share_geometry_demand_signal_and_pf0_with_matched_return_routing(
    matched_inputs: tuple[subject.PilotInputs, subject.PilotInputs],
) -> None:
    off, on = matched_inputs
    assert off.network.links == on.network.links
    assert len(off.network.links) == 5
    assert off.network.dt == on.network.dt == 0.1
    assert off.lane_counts == on.lane_counts
    assert off.source_arrival_rate == on.source_arrival_rate == 0.2
    assert off.network.source_demands == on.network.source_demands == {"SOURCE": 0.2}
    assert off.network.sink_supplies == on.network.sink_supplies
    for link_id in off.initial_densities:
        np.testing.assert_array_equal(off.initial_densities[link_id], on.initial_densities[link_id])
    off_a, off_b = off.network.junctions
    on_a, on_b = on.network.junctions
    assert off_a.incoming_links == on_a.incoming_links == ("SOURCE", "FEEDBACK_RETURN")
    assert off_a.outgoing_links == on_a.outgoing_links == ("TRUNK",)
    assert off_a.priorities == on_a.priorities
    assert (
        off_b.outgoing_links
        == on_b.outgoing_links
        == ("FEEDBACK_RETURN", "MATCHED_BYPASS", "PRIMARY_EXIT")
    )
    np.testing.assert_array_equal(off_b.turning_ratios, ((0.0, 0.5, 0.5),))
    np.testing.assert_array_equal(on_b.turning_ratios, ((0.5, 0.0, 0.5),))
    expected_pf0 = np.zeros((1, 3, 3, 2), dtype=np.float64)
    for index in range(3):
        expected_pf0[0, index, index] = (0.0, 1.0)
    np.testing.assert_array_equal(off_b.mutual_restriction_intervals, expected_pf0)
    np.testing.assert_array_equal(on_b.mutual_restriction_intervals, expected_pf0)
    for segment in ("pre_event_signal_plan", "analysis_signal_plan"):
        off_plan, on_plan = getattr(off, segment), getattr(on, segment)
        assert off_plan.action_grants == on_plan.action_grants
        assert off_plan.pass_through_union_grants == on_plan.pass_through_union_grants
        assert set(off_plan.pass_through_union_grants) == {(1.0, 1.0, 1.0)}
        assert off_plan.phase_ids == on_plan.phase_ids
        assert off_plan.requests == on_plan.requests
        assert not any(off_plan.switch_completed_counts)
        assert not any(on_plan.switch_completed_counts)


def test_capacity_loss_is_absent_before_onset_and_recovers_without_changing_other_movements(
    matched_inputs: tuple[subject.PilotInputs, subject.PilotInputs],
) -> None:
    for inputs in matched_inputs:
        node_a, node_b = inputs.network.junctions
        branch = (0.0, 1.0) if inputs.case.topology_id == "MATCHED_RETURN_OFF" else (1.0, 0.0)
        for time, exit_factor in (
            (0.0, 1.0),
            (1.9, 1.0),
            (2.0, 0.5),
            (4.0, 0.5),
            (4.5, 0.75),
            (5.0, 1.0),
            (10.0, 1.0),
        ):
            assert _factors(node_a, time) == (1.0, 1.0)
            assert _factors(node_b, time) == (*branch, exit_factor)
    zero = subject.build_pilot_inputs(subject.PilotCase(epsilon=0.0))
    assert all(
        _factors(zero.network.junctions[1], time) == (0.0, 1.0, 1.0)
        for time in (0.0, 2.0, 4.5, 10.0)
    )


@pytest.mark.parametrize(
    ("grid", "cells", "dt", "pre_steps", "analysis_steps"),
    [("G0", 4, 0.1, 20, 80), ("G1", 8, 0.05, 40, 160), ("G2", 16, 0.025, 80, 320)],
)
def test_grid_refinement_preserves_clock_demand_and_free_initial_state(
    grid: str,
    cells: int,
    dt: float,
    pre_steps: int,
    analysis_steps: int,
) -> None:
    inputs = subject.build_pilot_inputs(subject.PilotCase(solver_grid_id=grid))
    assert inputs.network.dt == dt
    assert all(link.n_cells == cells and link.length == 1.0 for link in inputs.network.links)
    assert all(
        link.fd.free_flow_speed * dt / link.dx == pytest.approx(0.4)
        for link in inputs.network.links
    )
    assert inputs.pre_event_arrival_rates.shape == (pre_steps, 1, 1)
    assert inputs.analysis_arrival_rates.shape == (analysis_steps, 1, 1)
    assert np.all(inputs.pre_event_arrival_rates == 0.2)
    assert np.all(inputs.analysis_arrival_rates == 0.2)
    pre, analysis = inputs.pre_event_signal_plan, inputs.analysis_signal_plan
    assert (pre.boundary_times[0], pre.boundary_times[-1]) == (0.0, 2.0)
    assert (analysis.boundary_times[0], analysis.boundary_times[-1]) == (2.0, 10.0)
    assert len(pre.boundary_times) == pre_steps + 1
    assert len(analysis.boundary_times) == analysis_steps + 1
    for link_id, density in inputs.initial_densities.items():
        assert density.shape == (cells,)
        expected = 0.0 if link_id in ("FEEDBACK_RETURN", "MATCHED_BYPASS") else 0.2
        assert np.all(density == expected)


@pytest.mark.parametrize(
    "changes",
    [
        {"topology_id": "DAG"},
        {"solver_grid_id": "G3"},
        {"epsilon": 0.25},
        {"event_location_id": "UPSTREAM"},
        {"recovery_id": "LONG_LINEAR"},
    ],
)
def test_case_rejects_scenarios_outside_the_initial_pilot(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        subject.PilotCase(**changes)


def test_critical_boundary_is_not_a_supported_pilot_operating_point() -> None:
    with pytest.raises(ValueError, match="strictly subcritical"):
        subject.build_pilot_inputs(subject.PilotCase(operating_point_id="U_ON_1_000_BOUNDARY"))


@pytest.mark.parametrize(
    ("comparison_id", "grid", "epsilon", "recovery"),
    [
        ("MATCHED_UTILIZATION_STEADY", "G0", 0.5, "SHORT_LINEAR"),
        ("MATCHED_UTILIZATION_DOSE", "G1", 0.25, "SHORT_LINEAR"),
        ("MATCHED_UTILIZATION_DOSE", "G2", 0.25, "SHORT_LINEAR"),
        ("MATCHED_UTILIZATION_DOSE", "G3", 0.25, "SHORT_LINEAR"),
        ("MATCHED_UTILIZATION_LONG_RECOVERY", "G2", 0.5, "LONG_LINEAR"),
        ("MATCHED_UTILIZATION_LONG_RECOVERY", "G3", 0.5, "LONG_LINEAR"),
    ],
)
def test_matched_utilization_inputs_are_analytic_free_steady_states(
    comparison_id: str,
    grid: str,
    epsilon: float,
    recovery: str,
) -> None:
    for topology, arrival, return_flow, bypass_flow in (
        ("MATCHED_RETURN_OFF", 0.4, 0.0, 0.2),
        ("MATCHED_RETURN_ON", 0.2, 0.2, 0.0),
    ):
        inputs = subject.build_pilot_inputs(
            subject.PilotCase(
                topology_id=topology,
                solver_grid_id=grid,
                epsilon=epsilon,
                comparison_id=comparison_id,
                recovery_id=recovery,
            )
        )
        expected_flow = {
            "SOURCE": arrival,
            "TRUNK": 0.4,
            "FEEDBACK_RETURN": return_flow,
            "MATCHED_BYPASS": bypass_flow,
            "PRIMARY_EXIT": 0.2,
        }
        assert inputs.source_arrival_rate == arrival
        assert inputs.network.source_demands == {"SOURCE": arrival}
        assert np.all(inputs.pre_event_arrival_rates == arrival)
        assert np.all(inputs.analysis_arrival_rates == arrival)
        branch = (0.0, 1.0) if topology == "MATCHED_RETURN_OFF" else (1.0, 0.0)
        assert _factors(inputs.network.junctions[1], 2.0) == (*branch, 1.0 - epsilon)
        # This evaluates one algebraic flux map before the event; no CTM step runs.
        flows = inputs.network.compute_flows(inputs.initial_densities, time=0.0)
        assert flows.source_inflows["SOURCE"] == pytest.approx(arrival)
        assert flows.sink_outflows["PRIMARY_EXIT"] == pytest.approx(0.2)
        for link in inputs.network.links:
            density = inputs.initial_densities[link.link_id]
            target_flow = expected_flow[link.link_id]
            assert np.all(density < link.fd.critical_density)
            np.testing.assert_allclose(density, target_flow / link.fd.free_flow_speed)
            np.testing.assert_allclose(link.fd.flux(density), target_flow)
            np.testing.assert_allclose(flows.link_fluxes[link.link_id], target_flow)
            np.testing.assert_allclose(np.diff(flows.link_fluxes[link.link_id]), 0.0, atol=1e-15)


def test_dose_comparison_accepts_the_full_twenty_four_case_design() -> None:
    cases = [
        subject.PilotCase(
            topology_id=topology,
            solver_grid_id=grid,
            epsilon=epsilon,
            comparison_id="MATCHED_UTILIZATION_DOSE",
        )
        for topology in ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
        for grid in ("G1", "G2", "G3")
        for epsilon in (0.0, 0.18, 0.25, 0.5)
    ]
    assert len(cases) == 24
    assert sum(case.epsilon == 0.0 for case in cases) == 6


@pytest.mark.parametrize(
    "changes",
    [
        {"solver_grid_id": "G0"},
        {"solver_grid_id": "G4"},
        {"epsilon": 0.125},
        {"epsilon": 0.35},
        {"epsilon": 1.0},
        {"operating_point_id": "U_ON_0_900_DEMAND"},
    ],
)
def test_dose_comparison_rejects_cases_outside_its_selected_design(
    changes: dict[str, object],
) -> None:
    fields = {
        "comparison_id": "MATCHED_UTILIZATION_DOSE",
        "solver_grid_id": "G1",
        "epsilon": 0.18,
    }
    fields.update(changes)
    with pytest.raises(ValueError):
        subject.PilotCase(**fields)


def test_existing_comparisons_retain_the_original_grid_and_dose_ranges() -> None:
    for comparison in ("COMMON_DEMAND_FREE", "MATCHED_UTILIZATION_STEADY"):
        for grid in ("G0", "G1", "G2"):
            for epsilon in (0.0, 0.5):
                subject.PilotCase(comparison_id=comparison, solver_grid_id=grid, epsilon=epsilon)
        for changes in (
            {"solver_grid_id": "G3"},
            {"epsilon": 0.18},
            {"epsilon": 0.25},
            {"recovery_id": "LONG_LINEAR"},
        ):
            with pytest.raises(ValueError):
                subject.PilotCase(comparison_id=comparison, **changes)
    for changes in ({"epsilon": 0.8}, {"recovery_id": "LONG_LINEAR"}):
        with pytest.raises(ValueError):
            subject.PilotCase(
                comparison_id="MATCHED_UTILIZATION_DOSE", solver_grid_id="G2", **changes
            )


def test_long_recovery_accepts_the_selected_sixteen_cases_and_preserves_event_timing() -> None:
    cases = [
        subject.PilotCase(
            topology_id=topology,
            solver_grid_id=grid,
            epsilon=epsilon,
            comparison_id="MATCHED_UTILIZATION_LONG_RECOVERY",
            recovery_id="LONG_LINEAR",
        )
        for topology in ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
        for grid in ("G2", "G3")
        for epsilon in (0.0, 0.25, 0.5, 0.8)
    ]
    assert len(set(cases)) == 16
    assert sum(case.epsilon == 0.0 for case in cases) == 4
    inputs = subject.build_pilot_inputs(
        next(
            case
            for case in cases
            if case.topology_id == "MATCHED_RETURN_ON"
            and case.solver_grid_id == "G2"
            and case.epsilon == 0.5
        )
    )
    for time, exit_factor in (
        (1.9, 1.0),
        (2.0, 0.5),
        (4.0, 0.5),
        (5.0, 0.625),
        (6.0, 0.75),
        (8.0, 1.0),
        (10.0, 1.0),
    ):
        assert _factors(inputs.network.junctions[0], time) == (1.0, 1.0)
        assert _factors(inputs.network.junctions[1], time) == (1.0, 0.0, exit_factor)
    assert inputs.analysis_signal_plan.boundary_times[-1] == 10.0


@pytest.mark.parametrize(
    "changes",
    [
        {"solver_grid_id": "G0"},
        {"solver_grid_id": "G1"},
        {"epsilon": 0.18},
        {"epsilon": 0.75},
        {"recovery_id": "SHORT_LINEAR"},
        {"recovery_id": "ABRUPT"},
        {"operating_point_id": "U_ON_0_900_DEMAND"},
    ],
)
def test_long_recovery_rejects_cases_outside_its_selected_design(
    changes: dict[str, object],
) -> None:
    fields = {
        "comparison_id": "MATCHED_UTILIZATION_LONG_RECOVERY",
        "solver_grid_id": "G2",
        "epsilon": 0.5,
        "recovery_id": "LONG_LINEAR",
    }
    fields.update(changes)
    with pytest.raises(ValueError):
        subject.PilotCase(**fields)


def test_matched_utilization_rejects_unknown_comparison_and_other_operating_levels() -> None:
    with pytest.raises(ValueError):
        subject.PilotCase(comparison_id="UNKNOWN")
    for operating_point_id in ("U_ON_0_600_DEMAND", "U_ON_0_900_DEMAND"):
        with pytest.raises(ValueError):
            subject.build_pilot_inputs(
                subject.PilotCase(
                    comparison_id="MATCHED_UTILIZATION_STEADY",
                    operating_point_id=operating_point_id,
                )
            )


def test_two_segments_preserve_terminal_density_and_nonzero_external_queue(
    monkeypatch: pytest.MonkeyPatch,
    matched_inputs: tuple[subject.PilotInputs, subject.PilotInputs],
) -> None:
    inputs = matched_inputs[1]
    calls = []
    pre_event = SimpleNamespace(
        link_densities={
            link_id: np.stack((density, density + (0.0 if link_id == "MATCHED_BYPASS" else 0.05)))
            for link_id, density in inputs.initial_densities.items()
        },
        queues=np.array([[[0.0]], [[0.375]]], dtype=np.float64),
    )
    analysis = object()

    def spy(network: object, density: object, **kwargs: object) -> object:
        calls.append((network, density, kwargs))
        return pre_event if len(calls) == 1 else analysis

    monkeypatch.setattr(subject, "build_pilot_inputs", lambda case: inputs)
    monkeypatch.setattr(subject.queued_network, "run_queued_synchronous_network", spy)
    result = subject.run_pilot_case(inputs.case)
    assert len(calls) == 2
    assert result.inputs is inputs
    assert result.pre_event is pre_event
    assert result.analysis is analysis
    first_network, first_density, first = calls[0]
    second_network, second_density, second = calls[1]
    assert first_network is second_network is inputs.network
    assert first_density is inputs.initial_densities
    for call in (first, second):
        assert call["source_link_ids"] == ("SOURCE",)
        assert call["sink_link_ids"] == ("MATCHED_BYPASS", "PRIMARY_EXIT")
        assert call["class_ids"] == ("AGGREGATE_VEHICLE_CLASS",)
        assert call["lane_counts"] is inputs.lane_counts
    assert first["start_time"] == 0.0
    assert second["start_time"] == 2.0
    assert first["arrival_rates"] is inputs.pre_event_arrival_rates
    assert second["arrival_rates"] is inputs.analysis_arrival_rates
    np.testing.assert_array_equal(first["initial_queues"], np.zeros((1, 1)))
    np.testing.assert_array_equal(second["initial_queues"], [[0.375]])
    assert tuple(second_density) == tuple(inputs.initial_densities)
    for link_id, density in second_density.items():
        np.testing.assert_array_equal(density, pre_event.link_densities[link_id][-1])
        assert not np.shares_memory(density, pre_event.link_densities[link_id])
    assert not np.shares_memory(second["initial_queues"], pre_event.queues)
