from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "summarize_m_core_recirculation_cut_v01.py"
)
SPEC = importlib.util.spec_from_file_location("summarize_m_core_recirculation_cut_v01", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
subject = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(subject)


def _case(
    grid: str = "G2", structure: str = "PF1_NESTED_TWO_STRIP", epsilon: float = 0.8
) -> dict:
    return {
        "solver_grid_id": grid,
        "topology_id": subject.TOPOLOGY_ID,
        "restriction_structure_id": structure,
        "epsilon": epsilon,
    }


def _qualification_intervals(grid: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
    count = int(round(subject.MINIMUM_DURATION / subject.GRID_TIME_STEPS[grid]))
    return tuple(range(count)), tuple(range(count, 2 * count))


def _arrays(
    case: dict,
    *,
    b_active: tuple[int, ...] = (),
    a_active: tuple[int, ...] = (),
    feedback_blocker: tuple[int, ...] = (),
) -> dict[str, np.ndarray]:
    grid = case["solver_grid_id"]
    times = 2.0 + subject.GRID_TIME_STEPS[grid] * np.arange(
        subject.GRID_ANALYSIS_STEPS[grid] + 1, dtype=np.float64
    )
    steady = {
        "SOURCE": 0.2,
        "INDEPENDENT_FEED": 0.2,
        "UPSTREAM": 0.4,
        "DOWNSTREAM": 0.4,
        "FEEDBACK_RETURN": 0.2,
        "MATCHED_BYPASS": 0.0,
        "PRIMARY_EXIT": 0.2,
    }
    densities = {
        link: np.full(
            (len(times), subject.GRID_LINK_CELL_COUNTS[grid][link]),
            steady[link],
            dtype=np.float64,
        )
        for link in subject.LINK_ORDER
    }
    for interval in a_active:
        densities["UPSTREAM"][interval, 0] = 0.8
    for interval in b_active:
        densities["UPSTREAM"][interval, -1] = 0.8
        densities["DOWNSTREAM"][interval, 0] = 0.8
    for interval in feedback_blocker:
        densities["FEEDBACK_RETURN"][interval, 0] = 0.97

    steps = len(times) - 1
    fluxes = {
        link: np.zeros(
            (steps, subject.GRID_LINK_CELL_COUNTS[grid][link] + 1), dtype=np.float64
        )
        for link in subject.LINK_ORDER
    }
    event_factor = subject._event_factor(float(case["epsilon"]), times[:-1])
    tensor = subject._restriction_tensor(case["restriction_structure_id"])
    for step in range(steps):
        source_demand = min(densities["SOURCE"][step, -1], 0.5)
        feed_demand = min(densities["INDEPENDENT_FEED"][step, -1], 0.5)
        upstream_supply = min(1.0 - densities["UPSTREAM"][step, 0], 0.5)
        node_a = subject.priority_merge(
            (source_demand, feed_demand), (1.0, 1.0), upstream_supply
        )
        fluxes["SOURCE"][step, -1] = node_a.incoming_flows[0]
        fluxes["INDEPENDENT_FEED"][step, -1] = node_a.incoming_flows[1]
        fluxes["UPSTREAM"][step, 0] = node_a.outgoing_flows[0]

        b_flow = min(
            min(densities["UPSTREAM"][step, -1], 0.5),
            min(1.0 - densities["DOWNSTREAM"][step, 0], 0.5),
        )
        fluxes["UPSTREAM"][step, -1] = b_flow
        fluxes["DOWNSTREAM"][step, 0] = b_flow

        demand = min(densities["DOWNSTREAM"][step, -1], 0.5)
        raw_supply = np.asarray(
            [
                min(1.0 - densities[name][step, 0], 0.5)
                for name in subject.OUTPUT_ORDER
            ]
        )
        capacities = 0.5 * subject.TURNING.copy()
        capacities[2] *= event_factor[step]
        node_c = subject.mutual_restriction_partial_fifo_junction(
            (demand,),
            subject.TURNING[None, :],
            (1.0,),
            np.minimum(raw_supply, capacities),
            tensor,
        )
        fluxes["DOWNSTREAM"][step, -1] = node_c.incoming_flows[0]
        for index, name in enumerate(subject.OUTPUT_ORDER):
            fluxes[name][step, 0] = node_c.outgoing_flows[index]

    queues = np.zeros((len(times), 2), dtype=np.float64)
    if case["epsilon"] > 0.0:
        queues[:, 0] = np.linspace(0.0, 0.2, len(times))
        queues[:, 1] = np.linspace(0.0, 0.1, len(times))
    network_mass = np.zeros(len(times), dtype=np.float64)
    for link in subject.LINK_ORDER:
        length = 0.5 if link in ("INDEPENDENT_FEED", "FEEDBACK_RETURN") else 1.0
        network_mass += length * np.mean(densities[link], axis=1)
    pre_steps = subject.GRID_PRE_EVENT_STEPS[grid]
    return {
        "analysis_times": times,
        "analysis_queues": queues,
        "analysis_network_mass": network_mass,
        "analysis_admitted": np.full((steps, 2), 0.2, dtype=np.float64),
        "analysis_sink_discharge": np.zeros((steps, 3), dtype=np.float64),
        "pre_augmented_step_residual": np.zeros(pre_steps, dtype=np.float64),
        "pre_augmented_cumulative_residual": np.zeros(pre_steps, dtype=np.float64),
        "pre_independent_mass_difference": np.zeros(pre_steps + 1, dtype=np.float64),
        "analysis_augmented_step_residual": np.zeros(steps, dtype=np.float64),
        "analysis_augmented_cumulative_residual": np.zeros(steps, dtype=np.float64),
        "analysis_independent_mass_difference": np.zeros(steps + 1, dtype=np.float64),
        **{f"analysis_density_{link}": values for link, values in densities.items()},
        **{f"analysis_flux_{link}": values for link, values in fluxes.items()},
    }


def test_k2_and_two_source_traffic_metrics_are_reported() -> None:
    case = _case()
    reference = _arrays(_case(epsilon=0.0))
    b_active, a_active = _qualification_intervals("G2")
    report = subject._complete_case(
        case, _arrays(case, b_active=b_active, a_active=a_active), reference
    )
    assert report["classification"] == "K2"
    assert report["qualified_ordered_prefix"] == ["B", "A"]
    assert report["single_blocker_interpretable"] is True
    metrics = report["traffic_metrics"]["2_to_20"]["values"]
    assert set(metrics["queue_time_spent_by_source"]) == set(subject.SOURCE_IDS)
    assert set(metrics["terminal_queue_by_source"]) == set(subject.SOURCE_IDS)
    assert metrics["total_time_spent"] == pytest.approx(
        metrics["network_time_spent"] + metrics["queue_time_spent_total"]
    )


def test_multi_blocker_invalidates_single_blocker_interpretation() -> None:
    case = _case()
    b_active, a_active = _qualification_intervals("G2")
    report = subject._complete_case(
        case,
        _arrays(
            case,
            b_active=b_active,
            a_active=a_active,
            feedback_blocker=a_active,
        ),
        _arrays(_case(epsilon=0.0)),
    )
    assert report["classification"] == "K2"
    assert report["partial_fifo_node_C"]["maximum_simultaneous_blocker_count"] == 2
    assert report["single_blocker_interpretable"] is False


def test_half_length_cell_axes_and_fixed_time_grid_are_enforced() -> None:
    case = _case()
    wrong_cells = _arrays(case)
    wrong_cells["analysis_density_INDEPENDENT_FEED"] = wrong_cells[
        "analysis_density_INDEPENDENT_FEED"
    ][:, :-1]
    with pytest.raises(ValueError, match="unexpected axes"):
        subject._validate_arrays(wrong_cells, case)

    wrong_time = _arrays(case)
    wrong_time["analysis_times"][1] += 0.001
    with pytest.raises(ValueError, match="fixed G2"):
        subject._validate_arrays(wrong_time, case)


def test_cli_is_nonzero_when_scientific_checks_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        subject,
        "summarize_run",
        lambda path: {
            "status": "SCIENTIFIC_CHECKS_FAILED",
            "execution_complete": True,
            "scientific_checks_passed": False,
        },
    )
    assert subject.main([str(tmp_path)]) == 2


def test_fixed_plan_and_regression_match_are_required(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cases = []
    arrays_by_id = {}
    for grid in ("G2", "G3"):
        for structure in subject.RESTRICTION_IDS:
            for epsilon in subject.EVENT_DOSES:
                case = _case(grid, structure, epsilon)
                case_id = f"{grid}_{structure.split('_')[0]}_E{int(epsilon * 1000):04d}"
                cases.append({"case_id": case_id, "case": case})
                if epsilon == 0.0:
                    arrays_by_id[case_id] = _arrays(case)
                else:
                    b_active, a_active = _qualification_intervals(grid)
                    arrays_by_id[case_id] = _arrays(
                        case, b_active=b_active, a_active=a_active
                    )
    plan = {
        "execution_scope": "DEVELOPMENT_PILOT",
        "source_commit": "source",
        "endpoint_interval": list(subject.ENDPOINT_INTERVAL),
        "analysis_interval": list(subject.ANALYSIS_INTERVAL),
        "minimum_persistent_receiving_duration": subject.MINIMUM_DURATION,
        "topology_id": subject.TOPOLOGY_ID,
        "restriction_structure_ids": list(subject.RESTRICTION_IDS),
        "event_doses": list(subject.EVENT_DOSES),
        "budget": subject.EXPECTED_BUDGET,
        "regression_sentinel_budget": subject.EXPECTED_REGRESSION_BUDGET,
        "total_execution_budget": subject.EXPECTED_TOTAL_BUDGET,
        "cases": cases,
    }
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    regression = tmp_path / "regression_sentinels"
    regression.mkdir()
    (regression / "regression_summary.json").write_text(
        json.dumps({"status": "MATCH"}), encoding="utf-8"
    )
    monkeypatch.setattr(
        subject,
        "_load_case",
        lambda root, item: ({"status": "READABLE"}, arrays_by_id[item["case_id"]]),
    )
    report = subject.summarize_run(tmp_path)
    assert report["status"] == "COMPLETE"
    assert report["execution_complete"] is True
    assert report["scientific_checks_passed"] is True
    assert report["scientific_check_failures"] == []
    assert report["classification_counts"] == {"K0": 6, "K2": 6}
    assert all(item["classification_agreement"] for item in report["grid_comparisons"])
    assert all(item["consistent"] for item in report["zero_dose_cross_partial_fifo_consistency"])
    assert report["g4_trigger_assessment"]["small_positive_gap_at_or_below_0_25"] is True
    assert report["g4_trigger_assessment"]["triggered"] is True

    last_id = cases[-1]["case_id"]
    arrays_by_id[last_id]["analysis_augmented_step_residual"][0] = 2e-12
    failed_checks = subject.summarize_run(tmp_path)
    assert failed_checks["execution_complete"] is True
    assert failed_checks["scientific_checks_passed"] is False
    assert failed_checks["status"] == "SCIENTIFIC_CHECKS_FAILED"
    assert failed_checks["scientific_check_failures"] == [
        "NUMERICAL_RESIDUAL_LIMIT_EXCEEDED_OR_UNAVAILABLE"
    ]
    arrays_by_id[last_id]["analysis_augmented_step_residual"][0] = 0.0

    (regression / "regression_summary.json").write_text(
        json.dumps({"status": "FAILED"}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="sentinels did not match"):
        subject.summarize_run(tmp_path)
