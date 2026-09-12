"""Algebraic and array-only constraint diagnostics; no traffic simulation."""

from __future__ import annotations

import numpy as np
import pytest

from cascade_pinn.physics import queued_network
from scripts import summarize_m_core_constraints_v02 as subject


@pytest.fixture(autouse=True)
def no_local_simulation(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject_simulation(*args: object, **kwargs: object) -> None:
        raise AssertionError("constraint tests must not advance the traffic model")

    monkeypatch.setattr(queued_network, "run_queued_synchronous_network", reject_simulation)


def _assert_activation(value: dict, first: float | None, duration: float, count: int) -> None:
    assert value["first_time"] == (None if first is None else pytest.approx(first))
    assert value["duration"] == pytest.approx(duration)
    assert value["interval_count"] == count


def _steady_arrays(topology: str, times: np.ndarray, *, cells: int = 8) -> dict[str, np.ndarray]:
    return_on = topology == "MATCHED_RETURN_ON"
    flows = {
        "SOURCE": 0.2 if return_on else 0.4,
        "TRUNK": 0.4,
        "FEEDBACK_RETURN": 0.2 if return_on else 0.0,
        "MATCHED_BYPASS": 0.0 if return_on else 0.2,
        "PRIMARY_EXIT": 0.2,
    }
    intervals = len(times) - 1
    density = np.empty((len(times), len(subject.LINK_ORDER), cells), dtype=np.float64)
    arrays = {"analysis_times": times, "analysis_density": density}
    for index, link in enumerate(subject.LINK_ORDER):
        density[:, index, :] = flows[link]
        arrays[f"analysis_flux_{link}"] = np.full((intervals, cells + 1), flows[link])
    arrays["analysis_sink_discharge"] = np.tile(
        (flows["MATCHED_BYPASS"], flows["PRIMARY_EXIT"]), (intervals, 1)
    )
    return arrays


def _case(topology: str, epsilon: float = 0.18) -> dict:
    return {
        "comparison_id": "MATCHED_UTILIZATION_DOSE",
        "topology_id": topology,
        "solver_grid_id": "G1",
        "epsilon": epsilon,
    }


def test_activation_uses_left_endpoints_and_full_interval_durations() -> None:
    times = np.array([2.0, 2.05, 2.1, 2.15, 2.2])
    active = np.array([False, True, False, True])
    _assert_activation(subject.activation_summary(times, active), 2.05, 0.1, 2)
    _assert_activation(subject.activation_summary(times, np.zeros(4, dtype=bool)), None, 0.0, 0)


def test_receiving_capacity_and_joint_limits_partition_effective_supply() -> None:
    result = subject.constraint_summary(
        np.array([2.0, 2.05, 2.1, 2.15, 2.2]),
        np.array([0.2, 0.2, 0.2, 0.1]),
        np.array([0.5, 0.1, 0.125, 0.5]),
        np.full(4, 0.125),
        np.array([0.125, 0.1, 0.125, 0.1]),
        nominal_receiving_capacity=0.5,
        tolerance=1e-10,
    )
    _assert_activation(result["physical_receiving_only"], 2.05, 0.05, 1)
    _assert_activation(result["event_capacity_only"], 2.0, 0.05, 1)
    _assert_activation(result["joint_receiving_and_capacity"], 2.1, 0.05, 1)
    _assert_activation(result["effective_supply"], 2.0, 0.15, 3)
    _assert_activation(result["receiving_binding"], 2.05, 0.1, 2)
    _assert_activation(result["congested_receiving_reduction"], 2.05, 0.1, 2)


def test_nominal_merge_saturation_is_distinct_from_congested_receiving_reduction() -> None:
    result = subject.constraint_summary(
        np.array([2.0, 2.05, 2.1, 2.15]),
        np.array([0.6, 0.6, 0.4]),
        np.array([0.5, 0.1, 0.5]),
        None,
        np.array([0.5, 0.1, 0.4]),
        nominal_receiving_capacity=0.5,
        tolerance=1e-10,
    )
    _assert_activation(result["physical_receiving_only"], 2.0, 0.1, 2)
    _assert_activation(result["effective_supply"], 2.0, 0.1, 2)
    _assert_activation(result["congested_receiving_reduction"], 2.05, 0.05, 1)
    _assert_activation(result["event_capacity_only"], None, 0.0, 0)
    _assert_activation(result["joint_receiving_and_capacity"], None, 0.0, 0)
    assert result["rate_ranges"]["event_capacity"] is None


@pytest.mark.parametrize("topology", ["MATCHED_RETURN_OFF", "MATCHED_RETURN_ON"])
def test_pair_excludes_dormant_branch_and_preserves_zero_reference_difference(
    topology: str,
) -> None:
    times = np.array([2.0, 2.05, 2.1])
    reference = _steady_arrays(topology, times)
    arrays = _steady_arrays(topology, times)
    # The terminal snapshot supplies no evolution interval and must not be integrated.
    active_branch = "FEEDBACK_RETURN" if topology == "MATCHED_RETURN_ON" else "MATCHED_BYPASS"
    for link in ("SOURCE", "TRUNK", "PRIMARY_EXIT", active_branch):
        arrays["analysis_density"][-1, subject.LINK_ORDER.index(link), :] = 1.0
    result = subject.summarize_pair(_case(topology), arrays, reference)
    assert set(result["constraints"]) == {"PRIMARY_EXIT", "TRUNK", active_branch}
    for link, constraint in result["constraints"].items():
        _assert_activation(constraint["effective_supply"], None, 0.0, 0)
        expected_inlet = 0.04 if link == "TRUNK" else 0.02
        assert constraint["cumulative_inlet_flow"] == pytest.approx(expected_inlet)
        assert constraint["reference_cumulative_inlet_flow"] == pytest.approx(expected_inlet)
        assert constraint["paired_cumulative_inlet_difference"] == 0.0
        assert constraint["maximum_absolute_cumulative_inlet_difference"] == 0.0
    for outflow in result["sink_outflows"].values():
        assert outflow["paired_cumulative_difference"] == 0.0
        assert outflow["maximum_absolute_cumulative_difference"] == 0.0
    assert result["sink_outflows"]["PRIMARY_EXIT"]["cumulative_outflow"] == pytest.approx(0.02)


def test_event_recovery_uses_interval_start_factor_and_rectangular_sink_difference() -> None:
    topology = "MATCHED_RETURN_ON"
    times = np.array([4.95, 5.0, 5.05])
    reference = _steady_arrays(topology, times)
    arrays = _steady_arrays(topology, times)
    arrays["analysis_density"][:-1, subject.LINK_ORDER.index("TRUNK"), -1] = 0.5
    arrays["analysis_density"][:-1, subject.LINK_ORDER.index("FEEDBACK_RETURN"), 0] = 0.75
    primary_flow = np.array([0.24375, 0.25])
    arrays["analysis_flux_PRIMARY_EXIT"][:, 0] = primary_flow
    arrays["analysis_flux_PRIMARY_EXIT"][:, -1] = primary_flow
    arrays["analysis_density"][:-1, subject.LINK_ORDER.index("PRIMARY_EXIT"), -1] = primary_flow
    arrays["analysis_flux_FEEDBACK_RETURN"][:, 0] = 0.25
    arrays["analysis_flux_TRUNK"][:, -1] = primary_flow + 0.25
    reference["analysis_flux_PRIMARY_EXIT"][:, -1] = 0.25
    reference["analysis_density"][:-1, subject.LINK_ORDER.index("PRIMARY_EXIT"), -1] = 0.25
    arrays["analysis_sink_discharge"][:, 1] = primary_flow
    reference["analysis_sink_discharge"][:, 1] = 0.25
    result = subject.summarize_pair(_case(topology, 0.5), arrays, reference)
    primary = result["constraints"]["PRIMARY_EXIT"]
    _assert_activation(primary["event_capacity_only"], 4.95, 0.05, 1)
    _assert_activation(primary["effective_supply"], 4.95, 0.05, 1)
    for link, perturbed_inlet, reference_inlet, difference in (
        ("PRIMARY_EXIT", 0.0246875, 0.02, 0.0046875),
        ("FEEDBACK_RETURN", 0.025, 0.02, 0.005),
        ("TRUNK", 0.04, 0.04, 0.0),
    ):
        constraint = result["constraints"][link]
        assert constraint["cumulative_inlet_flow"] == pytest.approx(perturbed_inlet)
        assert constraint["reference_cumulative_inlet_flow"] == pytest.approx(reference_inlet)
        assert constraint["paired_cumulative_inlet_difference"] == pytest.approx(difference)
        assert constraint["maximum_absolute_cumulative_inlet_difference"] == pytest.approx(
            difference
        )
    outflow = result["sink_outflows"]["PRIMARY_EXIT"]
    assert outflow["cumulative_outflow"] == pytest.approx(0.0246875)
    assert outflow["reference_cumulative_outflow"] == pytest.approx(0.025)
    assert outflow["paired_cumulative_difference"] == pytest.approx(-0.0003125)
    assert outflow["maximum_absolute_cumulative_difference"] == pytest.approx(0.0003125)


def test_inconsistent_retained_flow_is_not_reported_as_a_valid_constraint() -> None:
    with pytest.raises(ValueError, match="retained inlet flow"):
        subject.constraint_summary(
            np.array([2.0, 2.05]),
            np.array([0.2]),
            np.array([0.5]),
            np.array([0.125]),
            np.array([0.12]),
            nominal_receiving_capacity=0.5,
            tolerance=1e-10,
        )


def test_long_recovery_constraints_use_remaining_loss_after_short_recovery_has_ended() -> None:
    topology = "MATCHED_RETURN_ON"
    times = np.array([5.975, 6.0, 6.025])
    reference = _steady_arrays(topology, times, cells=16)
    arrays = _steady_arrays(topology, times, cells=16)
    primary_inlet = np.array([0.18671875, 0.1875])
    arrays["analysis_flux_PRIMARY_EXIT"][:, 0] = primary_inlet
    case = {
        **_case(topology, 0.5),
        "comparison_id": "MATCHED_UTILIZATION_LONG_RECOVERY",
        "solver_grid_id": "G2",
        "recovery_id": "LONG_LINEAR",
    }
    result = subject.summarize_pair(case, arrays, reference)
    assert set(result["constraints"]) == {"PRIMARY_EXIT", "FEEDBACK_RETURN", "TRUNK"}
    primary = result["constraints"]["PRIMARY_EXIT"]
    _assert_activation(primary["event_capacity_only"], 5.975, 0.05, 2)
    _assert_activation(primary["physical_receiving_only"], None, 0.0, 0)
    assert primary["rate_ranges"]["event_capacity"] == pytest.approx([0.18671875, 0.1875])
    assert primary["cumulative_inlet_flow"] == pytest.approx(0.00935546875)
    assert primary["reference_cumulative_inlet_flow"] == pytest.approx(0.01)
    assert primary["paired_cumulative_inlet_difference"] == pytest.approx(-0.00064453125)
