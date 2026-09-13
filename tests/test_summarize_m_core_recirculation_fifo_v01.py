from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "summarize_m_core_recirculation_fifo_v01.py"
)
SPEC = importlib.util.spec_from_file_location(
    "summarize_m_core_recirculation_fifo_v01", SCRIPT
)
assert SPEC is not None and SPEC.loader is not None
subject = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(subject)

def _times(grid: str) -> np.ndarray:
    return 2.0 + subject.GRID_TIME_STEPS[grid] * np.arange(
        subject.GRID_ANALYSIS_STEPS[grid] + 1, dtype=np.float64
    )


def _ordered_qualification_intervals(
    grid: str,
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    duration_steps = int(
        round(subject.MINIMUM_DURATION / subject.GRID_TIME_STEPS[grid])
    )
    return (
        tuple(range(duration_steps)),
        tuple(range(duration_steps, 2 * duration_steps)),
    )


def _case(
    *,
    grid: str = "G2",
    topology: str = "MATCHED_RETURN_ON",
    structure: str = "PF1_NESTED_TWO_STRIP",
    epsilon: float = 0.8,
) -> dict:
    return {
        "solver_grid_id": grid,
        "topology_id": topology,
        "restriction_structure_id": structure,
        "epsilon": epsilon,
    }


def _arrays(
    case: dict,
    *,
    a_active: tuple[int, ...] = (),
    b_active: tuple[int, ...] = (),
    c_branch_blocker: tuple[int, ...] = (),
) -> dict[str, np.ndarray]:
    cells = subject.GRID_CELL_COUNTS[case["solver_grid_id"]]
    times = _times(case["solver_grid_id"])
    topology = case["topology_id"]
    steady = {
        "SOURCE": 0.2 if topology == "MATCHED_RETURN_ON" else 0.4,
        "UPSTREAM": 0.4,
        "DOWNSTREAM": 0.4,
        "FEEDBACK_RETURN": 0.2 if topology == "MATCHED_RETURN_ON" else 0.0,
        "MATCHED_BYPASS": 0.0 if topology == "MATCHED_RETURN_ON" else 0.2,
        "PRIMARY_EXIT": 0.2,
    }
    density = np.stack(
        [
            np.full((len(times), cells), steady[link], dtype=np.float64)
            for link in subject.LINK_ORDER
        ],
        axis=1,
    )
    link_index = {name: subject.LINK_ORDER.index(name) for name in subject.LINK_ORDER}
    for interval in a_active:
        density[interval, link_index["UPSTREAM"], 0] = 0.8
    for interval in b_active:
        density[interval, link_index["UPSTREAM"], -1] = 0.8
        density[interval, link_index["DOWNSTREAM"], 0] = 0.8
    active_branch = (
        "FEEDBACK_RETURN" if topology == "MATCHED_RETURN_ON" else "MATCHED_BYPASS"
    )
    for interval in c_branch_blocker:
        density[interval, link_index[active_branch], 0] = 0.97

    steps = len(times) - 1
    flux = {
        link: np.zeros((steps, cells + 1), dtype=np.float64)
        for link in subject.LINK_ORDER
    }
    turning = subject.TOPOLOGY_TURNING[topology]
    event_factor = subject._event_factor(float(case["epsilon"]), times[:-1])
    tensor = subject._restriction_tensor(case["restriction_structure_id"], topology)
    for step in range(steps):
        source_demand = min(density[step, link_index["SOURCE"], -1], 0.5)
        return_demand = min(
            density[step, link_index["FEEDBACK_RETURN"], -1], 0.5
        )
        upstream_supply = min(1.0 - density[step, link_index["UPSTREAM"], 0], 0.5)
        node_a = subject.priority_merge(
            (source_demand, return_demand), (1.0, 1.0), upstream_supply
        )
        flux["SOURCE"][step, -1] = node_a.incoming_flows[0]
        flux["FEEDBACK_RETURN"][step, -1] = node_a.incoming_flows[1]
        flux["UPSTREAM"][step, 0] = node_a.outgoing_flows[0]

        upstream_demand = min(density[step, link_index["UPSTREAM"], -1], 0.5)
        downstream_supply = min(
            1.0 - density[step, link_index["DOWNSTREAM"], 0], 0.5
        )
        node_b = min(upstream_demand, downstream_supply)
        flux["UPSTREAM"][step, -1] = node_b
        flux["DOWNSTREAM"][step, 0] = node_b

        downstream_demand = min(
            density[step, link_index["DOWNSTREAM"], -1], 0.5
        )
        raw_supplies = np.asarray(
            [
                min(1.0 - density[step, link_index[name], 0], 0.5)
                for name in subject.OUTPUT_ORDER
            ],
            dtype=np.float64,
        )
        capacities = 0.5 * turning.copy()
        capacities[2] *= event_factor[step]
        node_c = subject.mutual_restriction_partial_fifo_junction(
            (downstream_demand,),
            turning[None, :],
            (1.0,),
            np.minimum(raw_supplies, capacities),
            tensor,
        )
        flux["DOWNSTREAM"][step, -1] = node_c.incoming_flows[0]
        for output_index, name in enumerate(subject.OUTPUT_ORDER):
            flux[name][step, 0] = node_c.outgoing_flows[output_index]

        flux["SOURCE"][step, 0] = steady["SOURCE"]
        flux["MATCHED_BYPASS"][step, -1] = flux["MATCHED_BYPASS"][step, 0]
        flux["PRIMARY_EXIT"][step, -1] = flux["PRIMARY_EXIT"][step, 0]

    network_mass = 0.5 * np.sum(density, axis=(1, 2))
    return {
        "analysis_times": times,
        "analysis_density": density,
        "analysis_queue": np.zeros(len(times), dtype=np.float64),
        "analysis_network_mass": network_mass.astype(np.float64),
        "analysis_admitted": flux["SOURCE"][:, 0].copy(),
        "analysis_sink_discharge": np.column_stack(
            (flux["MATCHED_BYPASS"][:, -1], flux["PRIMARY_EXIT"][:, -1])
        ),
        "pre_augmented_step_residual": np.zeros(
            subject.GRID_PRE_EVENT_STEPS[case["solver_grid_id"]], dtype=np.float64
        ),
        "pre_augmented_cumulative_residual": np.zeros(
            subject.GRID_PRE_EVENT_STEPS[case["solver_grid_id"]], dtype=np.float64
        ),
        "pre_independent_mass_difference": np.zeros(
            subject.GRID_PRE_EVENT_STEPS[case["solver_grid_id"]] + 1,
            dtype=np.float64,
        ),
        "analysis_augmented_step_residual": np.zeros(steps, dtype=np.float64),
        "analysis_augmented_cumulative_residual": np.zeros(steps, dtype=np.float64),
        "analysis_independent_mass_difference": np.zeros(steps + 1, dtype=np.float64),
        **{f"analysis_flux_{link}": values for link, values in flux.items()},
    }


def test_k2_requires_order_and_finishes_before_multi_blocker() -> None:
    case = _case()
    reference = _arrays(_case(epsilon=0.0))
    b_active, a_active = _ordered_qualification_intervals(case["solver_grid_id"])
    clean = subject._complete_case(
        case,
        _arrays(case, b_active=b_active, a_active=a_active),
        reference,
    )
    assert clean["classification"] == "K2"
    assert clean["qualified_ordered_prefix"] == ["B", "A"]
    assert clean["single_blocker_interpretable"] is True

    multi = subject._complete_case(
        case,
        _arrays(
            case,
            b_active=b_active,
            a_active=a_active,
            c_branch_blocker=a_active,
        ),
        reference,
    )
    assert multi["classification"] == "K2"
    assert multi["single_blocker_interpretable"] is False
    node_c = multi["partial_fifo_node_C"]
    assert node_c["first_multi_blocker_time"] == 2.25
    assert node_c["maximum_simultaneous_blocker_count"] == 2
    assert node_c["outputs"]["PRIMARY_EXIT"]["event_capacity_blocker"]["persistent"]
    assert node_c["outputs"]["FEEDBACK_RETURN"]["physical_receiving_blocker"][
        "persistent"
    ]


def test_pf0_and_pf1_pf2_initial_platform_algebra() -> None:
    expected = {
        "PF0_CROSS_FIFO_NONE": (0.20, 0.05, 0.25),
        "PF1_NESTED_TWO_STRIP": (0.05, 0.05, 0.10),
        "PF2_ACTIVE_PAIR_FULL_FIFO": (0.05, 0.05, 0.10),
    }
    for topology in subject.TOPOLOGY_TURNING:
        dormant = (
            "MATCHED_BYPASS"
            if topology == "MATCHED_RETURN_ON"
            else "FEEDBACK_RETURN"
        )
        for structure, values in expected.items():
            case = _case(topology=topology, structure=structure)
            node_c = subject._c_partial_fifo_summary(case, _arrays(case))
            summary = node_c["initial_event_platform_algebra"]
            assert summary["passed"] is True
            assert (
                summary["observed_active_branch_flow"],
                summary["observed_primary_flow"],
                summary["observed_total_flow"],
            ) == pytest.approx(values)
            assert node_c["outputs"][dormant]["positive_turning_ratio"] is False
            assert node_c["outputs"][dormant]["effective_supply_range"] == [0.0, 0.0]


def _write_case(root: Path, item: dict, arrays: dict[str, np.ndarray]) -> None:
    directory = root / item["case_id"]
    directory.mkdir()
    (directory / "case.json").write_text(json.dumps(item["case"]), encoding="utf-8")
    (directory / "summary.json").write_text(
        json.dumps({"status": "SUCCESS"}), encoding="utf-8"
    )
    np.savez_compressed(directory / "trajectories.npz", **arrays)


def _write_run(root: Path) -> list[dict]:
    cases = []
    for grid in ("G2", "G3"):
        for topology in subject.TOPOLOGY_TURNING:
            for structure in subject.RESTRICTION_IDS:
                for epsilon in subject.EVENT_DOSES:
                    case = _case(
                        grid=grid,
                        topology=topology,
                        structure=structure,
                        epsilon=epsilon,
                    )
                    case_id = (
                        f"{grid}_{topology}_{structure.split('_')[0]}_"
                        f"E{int(epsilon * 1000):04d}"
                    )
                    item = {"case_id": case_id, "case": case}
                    cases.append(item)
                    arrays = (
                        _arrays(case)
                        if epsilon == 0.0
                        else _arrays(
                            case,
                            b_active=_ordered_qualification_intervals(grid)[0],
                            a_active=_ordered_qualification_intervals(grid)[1],
                        )
                    )
                    _write_case(root, item, arrays)
    plan = {
        "execution_scope": "DEVELOPMENT_PILOT",
        "source_commit": "source",
        "endpoint_interval": [2.0, 20.0],
        "analysis_interval": [2.0, 32.0],
        "minimum_persistent_receiving_duration": 0.25,
        "topology_ids": list(subject.TOPOLOGY_TURNING),
        "restriction_structure_ids": list(subject.RESTRICTION_IDS),
        "event_doses": list(subject.EVENT_DOSES),
        "budget": dict(subject.EXPECTED_BUDGET),
        "cases": cases,
    }
    (root / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return cases


def test_full_artifact_summary_and_unavailable_classification(tmp_path: Path) -> None:
    cases = _write_run(tmp_path)
    report = subject.summarize_run(tmp_path)
    assert report["status"] == "COMPLETE"
    assert report["classification_counts"] == {"K0": 12, "K2": 12}
    assert report["numerical_checks"]["maximum_across_cases_and_segments"] == {
        "augmented_step_residual_max_abs": 0.0,
        "augmented_cumulative_residual_max_abs": 0.0,
        "independent_mass_difference_max_abs": 0.0,
    }
    assert all(item["classification_agreement"] for item in report["grid_comparisons"])
    assert all(
        item["consistent"]
        for item in report["zero_dose_cross_partial_fifo_consistency"]
    )
    assert len(report["partial_fifo_event_effect_contrasts"]) == 4
    assert len(report["return_on_minus_off_event_effect_contrasts"]) == 6
    high = next(row for row in report["cases"] if row["case"]["epsilon"] == 0.8)
    assert high["traffic_metrics"]["2_to_20"]["case_minus_reference"]
    assert high["traffic_metrics"]["2_to_32"]["case_minus_reference"]
    assert "maximum_absolute_density_difference" in high["terminal_state_difference_at_32"]

    missing = cases[-1]
    (tmp_path / missing["case_id"] / "trajectories.npz").unlink()
    incomplete = subject.summarize_run(tmp_path)
    assert incomplete["status"] == "INCOMPLETE"
    assert incomplete["unavailable_case_count"] == 1
    unavailable = next(row for row in incomplete["cases"] if row["case_id"] == missing["case_id"])
    assert unavailable["status"] == "UNAVAILABLE"


def test_grid_cell_axis_and_fixed_plan_budget_are_enforced(tmp_path: Path) -> None:
    case = _case(grid="G2")
    arrays = _arrays(case)
    arrays["analysis_density"] = arrays["analysis_density"][:, :, :-1]
    with pytest.raises(ValueError, match="G2 trajectories require 16 cells"):
        subject._validate_arrays(arrays, case)

    _write_run(tmp_path)
    plan_path = tmp_path / "plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["budget"]["network_steps"] -= 1
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    with pytest.raises(ValueError, match="fixed 24-case"):
        subject.summarize_run(tmp_path)


def test_fixed_grid_time_step_and_residual_horizons_are_enforced() -> None:
    case = _case(grid="G2")
    wrong_time = _arrays(case)
    wrong_time["analysis_times"][1] += 0.001
    with pytest.raises(ValueError, match="fixed G2.*time grid"):
        subject._validate_arrays(wrong_time, case)

    truncated_residual = _arrays(case)
    truncated_residual["analysis_augmented_cumulative_residual"] = truncated_residual[
        "analysis_augmented_cumulative_residual"
    ][:-1]
    with pytest.raises(ValueError, match="unexpected axes"):
        subject._validate_arrays(truncated_residual, case)
