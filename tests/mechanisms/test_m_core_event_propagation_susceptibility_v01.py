"""Focused checks for the fixed event-propagation susceptibility core."""

from __future__ import annotations

import json
from fractions import Fraction
from typing import Any

import numpy as np
import pytest

from cascade_pinn.mechanisms import m_core_event_propagation_susceptibility_v01 as subject


def _condition(condition_id: str) -> subject.SusceptibilityCondition:
    return next(
        condition
        for condition in subject.load_fixed_conditions()
        if condition.condition_id == condition_id
    )


def test_fixed_matrix_chi_and_budget_are_exact() -> None:
    conditions = subject.load_fixed_conditions()
    runs = subject.fixed_runs()

    assert len(conditions) == 12
    assert len(runs) == 24
    assert len({condition.condition_id for condition in conditions}) == 12
    assert tuple(run.solver_grid_id for run in runs[:12]) == ("G2",) * 12
    assert tuple(run.solver_grid_id for run in runs[12:]) == ("G3",) * 12

    expected_chi = {
        "PHI000_D030_PARTIAL": Fraction(9, 7),
        "PHI000_D040_PARTIAL": Fraction(2, 1),
        "PHI050_D030_PARTIAL": Fraction(9, 14),
        "PHI050_D030_FULL": Fraction(9, 7),
        "PHI050_D040_PARTIAL": Fraction(1, 1),
        "PHI050_D040_FULL": Fraction(2, 1),
    }
    for condition in conditions:
        observed = Fraction(condition.chi_numerator, condition.chi_denominator)
        if condition.condition_id in expected_chi:
            assert observed == expected_chi[condition.condition_id]
        if condition.event_id == "NO_EVENT":
            assert observed == 0
        assert subject.nominal_primary_service_deficit(condition) == pytest.approx(
            condition.chi * (1.0 - condition.density_fraction)
        )

    matched_primary = {
        condition.condition_id: condition for condition in conditions
    }
    low_feedback = matched_primary["PHI000_D030_PARTIAL"]
    high_feedback = matched_primary["PHI050_D030_FULL"]
    assert low_feedback.chi == pytest.approx(high_feedback.chi)
    assert low_feedback.shared_lane_forcing == Fraction(9, 7)
    assert high_feedback.shared_lane_forcing == Fraction(18, 7)

    document = json.loads(subject.CONFIG_PATH.read_text(encoding="utf-8"))
    assert document["budget"] == {
        "scientific_condition_count": 12,
        "grid_count": 2,
        "ctm_execution_count": 24,
        "network_steps": 86400,
        "cell_updates": 11520000,
        "statistical_replicate_count": 0,
    }
    assert document["network"]["A_junction"] == (
        "TWO_INPUT_ONE_OUTPUT_EQUAL_PRIORITY_MERGE_OF_SOURCE_AND_FEEDBACK_RETURN_INTO_UPSTREAM"
    )
    assert document["network"]["A_priorities"] == [1.0, 1.0]


@pytest.mark.parametrize("grid_id", subject.GRID_IDS)
@pytest.mark.parametrize(
    "condition_id",
    [
        "PHI000_D030_NO_EVENT",
        "PHI000_D040_PARTIAL",
        "PHI050_D030_FULL",
        "PHI050_D040_NO_EVENT",
    ],
)
def test_builds_five_link_shared_approach_and_stationary_reference_flow(
    grid_id: str,
    condition_id: str,
) -> None:
    condition = _condition(condition_id)
    inputs = subject.build_susceptibility_inputs(
        subject.SusceptibilityRun(grid_id, condition)
    )
    expected_cells = 16 if grid_id == "G2" else 32
    expected_steps = 2400 if grid_id == "G2" else 4800

    assert inputs.network.link_ids == subject.LINK_ORDER == (
        "SOURCE",
        "UPSTREAM",
        "DOWNSTREAM",
        "FEEDBACK_RETURN",
        "PRIMARY_EXIT",
    )
    assert inputs.network.node_ids == ("A", "B", "C")
    assert inputs.arrival_rates.shape == (expected_steps, 1, 1)
    assert inputs.planned_source_volume == pytest.approx(
        condition.source_arrival_rate * subject.ANALYSIS_END
    )
    assert all(link.n_cells == expected_cells for link in inputs.network.links)

    node_c = inputs.network.junctions[-1]
    assert node_c.node_type == "full_fifo_diverge"
    assert node_c.incoming_links == ("DOWNSTREAM",)
    assert node_c.outgoing_links == ("FEEDBACK_RETURN", "PRIMARY_EXIT")
    assert node_c.turning_ratios == (
        condition.planned_feedback_passage_share,
        1.0 - condition.planned_feedback_passage_share,
    )
    assert node_c.priorities is None

    if condition.event_id == "NO_EVENT":
        flows = inputs.network.compute_flows(inputs.initial_densities, time=0.0)
        assert flows.source_inflows == {"SOURCE": condition.source_arrival_rate}
        assert flows.sink_outflows == {"PRIMARY_EXIT": condition.source_arrival_rate}
        assert float(flows.node_flows["B"].result.outgoing_flows[0]) == pytest.approx(
            condition.density_fraction
        )
        np.testing.assert_allclose(
            flows.node_flows["C"].result.outgoing_flows,
            [
                condition.planned_feedback_passage_share * condition.density_fraction,
                condition.source_arrival_rate,
            ],
        )


def test_primary_capacity_schedule_is_relative_to_stationary_primary_flow() -> None:
    partial = _condition("PHI050_D030_PARTIAL")
    inputs = subject.build_susceptibility_inputs(subject.SusceptibilityRun("G2", partial))
    node_c = inputs.network.junctions[-1]

    for time, service_ratio in (
        (0.0, 1.0),
        (29.975, 1.0),
        (30.0, 0.5),
        (34.0, 0.5 + 0.5 * 0.025 / 8.0),
        (36.0, 0.75 + 0.5 * 0.025 / 8.0),
        (38.0, 1.0),
    ):
        factors = node_c.factors_at(time)
        np.testing.assert_allclose(factors, [1.0, 2.0 * 0.3 * service_ratio])

    stationary_primary_flow = partial.source_arrival_rate
    assert subject.nominal_primary_service_deficit(partial) == pytest.approx(
        stationary_primary_flow * (4.0 * 0.5 + 4.0 * 0.25)
    )


@pytest.mark.parametrize("grid_id", subject.GRID_IDS)
@pytest.mark.parametrize("event_id", ("PARTIAL", "FULL"))
def test_interval_mean_profile_has_exact_full_axis_service_loss(
    grid_id: str,
    event_id: str,
) -> None:
    condition = _condition(f"PHI050_D030_{event_id}")
    inputs = subject.build_susceptibility_inputs(
        subject.SusceptibilityRun(grid_id, condition)
    )
    node_c = inputs.network.junctions[-1]
    dt = inputs.network.dt
    starts = dt * np.arange(inputs.arrival_rates.shape[0], dtype=np.float64)
    baseline_factor = 2.0 * condition.density_fraction
    interval_service = np.asarray(
        [node_c.factors_at(float(time))[1] / baseline_factor for time in starts]
    )
    integrated_relative_loss = float(np.sum((1.0 - interval_service) * dt))

    assert integrated_relative_loss == pytest.approx(
        6.0 * (1.0 - condition.remaining_service_ratio), abs=1.0e-12
    )
    assert condition.source_arrival_rate * integrated_relative_loss == pytest.approx(
        subject.nominal_primary_service_deficit(condition), abs=1.0e-12
    )


@pytest.mark.parametrize(
    "condition_id",
    [condition.condition_id for condition in subject.load_fixed_conditions()],
)
def test_event_onset_node_flow_matches_relative_service_algebra(
    condition_id: str,
) -> None:
    condition = _condition(condition_id)
    inputs = subject.build_susceptibility_inputs(
        subject.SusceptibilityRun("G2", condition)
    )
    flows = inputs.network.compute_flows(inputs.initial_densities, time=subject.EVENT_ONSET)
    service = condition.remaining_service_ratio
    np.testing.assert_allclose(
        flows.node_flows["C"].result.outgoing_flows,
        [
            condition.planned_feedback_passage_share
            * condition.density_fraction
            * service,
            condition.source_arrival_rate * service,
        ],
    )
    assert float(flows.node_flows["C"].result.incoming_flows[0]) == pytest.approx(
        condition.density_fraction * service
    )


def _constraint(persistent: bool, start: float | None) -> dict[str, float | bool | None]:
    return {
        "first_onset_after_event_tf": start,
        "first_persistent_onset_after_event_tf": start,
        "longest_continuous_duration_tf": 1.0 if persistent else 0.0,
        "total_duration_tf": 1.0 if persistent else 0.0,
        "persistent": persistent,
    }


@pytest.mark.parametrize(
    ("b", "a", "expected"),
    [
        (_constraint(False, None), _constraint(False, None), "K0"),
        (_constraint(True, 2.0), _constraint(False, None), "K1"),
        (_constraint(False, None), _constraint(True, 3.0), "UNORDERED_A_ONLY"),
        (_constraint(True, 2.0), _constraint(True, 3.0), "K2"),
        (
            _constraint(True, 2.0),
            _constraint(True, 2.0),
            "UNORDERED_SIMULTANEOUS",
        ),
        (
            _constraint(True, 3.0),
            _constraint(True, 2.0),
            "UNORDERED_A_BEFORE_B",
        ),
    ],
)
def test_classification_preserves_unordered_propagation(
    b: dict[str, float | bool | None],
    a: dict[str, float | bool | None],
    expected: str,
) -> None:
    assert subject._cascade_classification({"B": b, "A": a}) == expected


def _unrun_result(condition_id: str, grid_id: str = "G2") -> subject.SusceptibilityRunResult:
    inputs = subject.build_susceptibility_inputs(
        subject.SusceptibilityRun(grid_id, _condition(condition_id))
    )
    return subject.SusceptibilityRunResult(
        inputs=inputs,
        simulation=object(),  # type: ignore[arg-type]
    )


def test_compact_result_reports_continuous_observables_without_trajectories(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    event = _unrun_result("PHI050_D040_FULL")
    reference = _unrun_result("PHI050_D040_NO_EVENT")
    inactive = {
        "first_onset_after_event_tf": None,
        "first_persistent_onset_after_event_tf": None,
        "longest_continuous_duration_tf": 0.0,
        "total_duration_tf": 0.0,
        "persistent": False,
    }
    event_constraints = {
        "B": {
            "first_onset_after_event_tf": 2.0,
            "first_persistent_onset_after_event_tf": 2.0,
            "longest_continuous_duration_tf": 4.0,
            "total_duration_tf": 4.0,
            "persistent": True,
        },
        "A": dict(inactive),
    }
    monkeypatch.setattr(subject, "_mass_residual_maximum", lambda _: 0.0)
    monkeypatch.setattr(subject, "_pre_event_state_equal", lambda *_: True)
    monkeypatch.setattr(
        subject,
        "_constraint_summaries",
        lambda result: event_constraints
        if result is event
        else {"B": dict(inactive), "A": dict(inactive)},
    )
    monkeypatch.setattr(subject, "_source_backlog_summary", lambda _: dict(inactive))
    monkeypatch.setattr(subject, "_remaining_storage_at_onset", lambda *_: 0.6)
    monkeypatch.setattr(
        subject,
        "_cumulative_primary_exit",
        lambda result, _endpoint: 1.0 if result is event else 3.0,
    )
    monkeypatch.setattr(
        subject,
        "_minimum_remaining_storage_fraction",
        lambda _result, link_id, _endpoint: 0.4 if link_id == "DOWNSTREAM" else 0.5,
    )
    monkeypatch.setattr(
        subject,
        "_system_vehicle_time",
        lambda result, _endpoint: 14.0 if result is event else 10.0,
    )
    compact = subject.build_compact_result(event, reference)

    assert compact["technical_validity"]["status"] == "VALID"
    assert compact["technical_validity"]["pre_event_state_equal"] is True
    assert compact["baseline"]["status"] == "STABLE"
    assert compact["event_increment_interpretable"] is True
    assert compact["budget"] == {"network_steps": 2400, "cell_updates": 192000}
    observables = compact["observables"]
    assert set(observables) == {
        "primary_exit_deficit",
        "minimum_remaining_storage_fraction",
        "receiving_constraints",
        "source_backlog",
        "system_vehicle_time_increment",
        "secondary_cascade_classification",
    }
    for endpoint in ("48_tf", "60_tf"):
        deficit = observables["primary_exit_deficit"][endpoint]
        assert deficit["normalized_by_downstream_onset_storage"] == pytest.approx(
            deficit["raw_vehicle_units"] / 0.6
        )
        assert set(observables["minimum_remaining_storage_fraction"][endpoint]) == {
            "DOWNSTREAM",
            "UPSTREAM",
        }
        assert np.isfinite(
            observables["system_vehicle_time_increment"][endpoint][
                "normalized_by_planned_source_volume_tf"
            ]
        )
    for node in ("B", "A"):
        assert set(observables["receiving_constraints"][node]) == {
            "first_onset_after_event_tf",
            "first_persistent_onset_after_event_tf",
            "longest_continuous_duration_tf",
            "total_duration_tf",
            "persistent",
        }
    assert observables["source_backlog"] == inactive

    encoded = json.dumps(compact, allow_nan=False)
    assert "link_densities" not in encoded
    assert "trajectory" not in encoded


def test_coordinate_mismatch_is_flagged_and_stops_observable_construction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    event = _unrun_result("PHI050_D040_FULL")
    mismatched_reference = _unrun_result("PHI000_D040_NO_EVENT")
    monkeypatch.setattr(subject, "_mass_residual_maximum", lambda _: 0.0)
    compact = subject.build_compact_result(event, mismatched_reference)

    assert compact["technical_validity"]["status"] == "TECHNICALLY_INVALID"
    assert compact["technical_validity"]["reasons"] == ["PHYSICAL_COORDINATE_MISMATCH"]
    assert compact["baseline"] is None
    assert compact["observables"] is None
    assert compact["event_increment_interpretable"] is False


def test_grid_comparison_reports_invalid_input_without_indexing_absent_baseline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    invalid = {
        "solver_grid_id": "G2",
        "condition": {"condition_id": "PHI000_D030_FULL"},
        "technical_validity": {"status": "TECHNICALLY_INVALID"},
        "baseline": None,
        "observables": None,
    }
    valid = {
        "solver_grid_id": "G3",
        "condition": {"condition_id": "PHI000_D030_FULL"},
        "technical_validity": {"status": "VALID"},
        "baseline": {"status": "STABLE"},
        "observables": {},
    }
    responses = iter((invalid, valid))
    monkeypatch.setattr(subject, "build_compact_result", lambda *_: next(responses))

    comparison = subject.compare_grid_results(
        *([object()] * 4)  # type: ignore[arg-type]
    )
    assert comparison["status"] == "TECHNICALLY_INVALID"
    assert comparison["qualitative_checks"] == {}
    assert comparison["numerical_convergence_claimed"] is False
    assert comparison["extra_grid_authorized"] is False


def test_grid_comparison_names_only_qualitative_consistency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def compact(grid_id: str, magnitude: float) -> dict[str, Any]:
        return {
            "solver_grid_id": grid_id,
            "condition": {"condition_id": "PHI050_D040_FULL"},
            "technical_validity": {"status": "VALID"},
            "baseline": {"status": "STABLE"},
            "observables": {
                "secondary_cascade_classification": "K1",
                "primary_exit_deficit": {
                    endpoint: {"normalized_by_downstream_onset_storage": magnitude}
                    for endpoint in ("48_tf", "60_tf")
                },
                "system_vehicle_time_increment": {
                    endpoint: {"normalized_by_planned_source_volume_tf": magnitude}
                    for endpoint in ("48_tf", "60_tf")
                },
            },
        }

    responses = iter((compact("G2", 0.1), compact("G3", 10.0)))
    monkeypatch.setattr(subject, "build_compact_result", lambda *_: next(responses))
    comparison = subject.compare_grid_results(
        *([object()] * 4)  # type: ignore[arg-type]
    )

    assert comparison["status"] == "QUALITATIVELY_CONSISTENT"
    assert comparison["numerical_convergence_claimed"] is False
    assert all(comparison["qualitative_checks"].values())
