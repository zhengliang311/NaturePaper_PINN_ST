from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "compare_m_core_recirculation_fifo_hosts_v01.py"
)
SPEC = importlib.util.spec_from_file_location(
    "compare_m_core_recirculation_fifo_hosts_v01", SCRIPT
)
assert SPEC is not None and SPEC.loader is not None
subject = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(subject)

GRIDS = ("G2", "G3")
TOPOLOGIES = ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
STRUCTURES = (
    "PF0_CROSS_FIFO_NONE",
    "PF1_NESTED_TWO_STRIP",
    "PF2_ACTIVE_PAIR_FULL_FIFO",
)
DOSES = (0.0, 0.8)


def _activation() -> dict:
    return {
        "first_time": None,
        "total_duration": 0.0,
        "maximum_continuous_duration": 0.0,
        "first_persistent_start_time": None,
        "first_persistent_time": None,
        "persistent": False,
    }


def _case_row(grid: str, topology: str, structure: str, epsilon: float) -> dict:
    case_id = f"{grid}_{topology}_{structure.split('_')[0]}_E{int(epsilon * 1000):04d}"
    outputs = {
        name: {
            "turning_ratio": 0.5 if name == "PRIMARY_EXIT" else 0.0,
            "raw_physical_supply_range": [0.4, 0.5],
            "effective_supply_range": [0.05, 0.25],
            "actual_flow_range": [0.05, 0.2],
            "blocker": _activation(),
            "event_capacity_blocker": _activation(),
            "physical_receiving_blocker": _activation(),
            "joint_event_physical_blocker": _activation(),
        }
        for name in ("FEEDBACK_RETURN", "MATCHED_BYPASS", "PRIMARY_EXIT")
    }
    return {
        "case_id": case_id,
        "case": {
            "solver_grid_id": grid,
            "topology_id": topology,
            "restriction_structure_id": structure,
            "epsilon": epsilon,
        },
        "status": "COMPLETE",
        "classification": "K0",
        "qualified_ordered_prefix": [],
        "single_blocker_interpretable": False,
        "boundaries": {
            node: {
                "rate_ranges": {
                    "unconstrained_incoming_demand": [0.2, 0.5],
                    "physical_receiving_supply": [0.1, 0.5],
                },
                "receiving_reduction": _activation(),
                "physical_receiving_constraint": _activation(),
            }
            for node in ("A", "B")
        },
        "partial_fifo_node_C": {
            "maximum_simultaneous_blocker_count": 1,
            "first_multi_blocker_time": None,
            "multi_blocker": _activation(),
            "outputs": outputs,
            "initial_event_platform_algebra": {
                "expected_primary_flow": 0.05,
                "expected_active_branch_flow": 0.05,
                "expected_total_flow": 0.1,
                "observed_primary_flow": 0.05,
                "observed_active_branch_flow": 0.05,
                "observed_total_flow": 0.1,
            },
        },
        "numerical_checks": {
            "maximum_across_segments": {
                name: 1e-15 for name in subject.RESIDUAL_NAMES
            }
        },
        "traffic_metrics": {
            window: {
                "values": {"network_time_spent": 10.0},
                "reference_values": {"network_time_spent": 9.0},
                "case_minus_reference": {"network_time_spent": 1.0},
            }
            for window in ("2_to_20", "2_to_32")
        },
        "terminal_state_difference_at_32": {
            "maximum_absolute_density_difference": 0.01,
            "total_mass_difference": 0.02,
        },
    }


def _summary() -> dict:
    cases = [
        _case_row(grid, topology, structure, epsilon)
        for grid in GRIDS
        for topology in TOPOLOGIES
        for structure in STRUCTURES
        for epsilon in DOSES
    ]
    return {
        "status": "COMPLETE",
        "source_commit": "fixed-source-commit",
        "cases": cases,
        "numerical_checks": {
            "maximum_across_cases_and_segments": {
                name: 1e-15 for name in subject.RESIDUAL_NAMES
            }
        },
        "grid_comparisons": [
            {
                "status": "COMPLETE",
                "topology_id": topology,
                "restriction_structure_id": structure,
                "epsilon": epsilon,
                "first_persistent_time_absolute_difference": {"A": 0.0, "B": 0.0},
            }
            for topology in TOPOLOGIES
            for structure in STRUCTURES
            for epsilon in DOSES
        ],
        "zero_dose_cross_partial_fifo_consistency": [
            {
                "status": "COMPLETE",
                "solver_grid_id": grid,
                "topology_id": topology,
                "maximum_absolute_trajectory_difference": 0.0,
                "consistent": True,
            }
            for grid in GRIDS
            for topology in TOPOLOGIES
        ],
        "partial_fifo_event_effect_contrasts": [
            {
                "status": "COMPLETE",
                "solver_grid_id": grid,
                "topology_id": topology,
                "contrasts": {"PF1_minus_PF0": {"2_to_20": {"delay": 0.5}}},
            }
            for grid in GRIDS
            for topology in TOPOLOGIES
        ],
        "return_on_minus_off_event_effect_contrasts": [
            {
                "status": "COMPLETE",
                "solver_grid_id": grid,
                "restriction_structure_id": structure,
                "on_minus_off": {"2_to_20": {"delay": 0.25}},
            }
            for grid in GRIDS
            for structure in STRUCTURES
        ],
    }


def test_identical_and_within_tolerance_summaries_match() -> None:
    cpu1 = _summary()
    cpu2 = copy.deepcopy(cpu1)
    cpu2["cases"][0]["traffic_metrics"]["2_to_20"]["values"][
        "network_time_spent"
    ] += 5e-10
    result = subject.compare_summaries(cpu1, cpu2)
    assert result["status"] == "MATCH"
    assert result["discrete"]["difference_count"] == 0
    assert result["continuous"]["difference_count"] == 0
    assert result["continuous"]["maximum_absolute_difference"] == pytest.approx(5e-10)


def test_discrete_difference_is_reported_exactly() -> None:
    cpu1 = _summary()
    cpu2 = copy.deepcopy(cpu1)
    cpu2["cases"][0]["classification"] = "K1"
    result = subject.compare_summaries(cpu1, cpu2)
    assert result["status"] == "MISMATCH"
    assert result["discrete"]["difference_count"] == 1
    assert result["discrete"]["differences"][0]["path"].endswith(".classification")


def test_top_level_scientific_boolean_difference_is_reported() -> None:
    cpu1 = _summary()
    cpu2 = copy.deepcopy(cpu1)
    cpu2["zero_dose_cross_partial_fifo_consistency"][0]["consistent"] = False
    result = subject.compare_summaries(cpu1, cpu2)
    assert result["status"] == "MISMATCH"
    assert result["discrete"]["difference_count"] == 1
    assert result["discrete"]["differences"][0]["path"].endswith(".consistent")


def test_continuous_difference_beyond_mixed_tolerance_is_reported() -> None:
    cpu1 = _summary()
    cpu2 = copy.deepcopy(cpu1)
    cpu2["cases"][0]["boundaries"]["A"]["rate_ranges"][
        "physical_receiving_supply"
    ][0] += 1e-5
    result = subject.compare_summaries(cpu1, cpu2)
    assert result["status"] == "MISMATCH"
    assert result["continuous"]["difference_count"] == 1
    difference = result["continuous"]["differences"][0]
    assert "boundaries.A.rate_ranges.physical_receiving_supply.0" in difference["path"]
    assert difference["normalized_exceedance"] > 0.0


def test_missing_case_is_rejected() -> None:
    cpu1 = _summary()
    cpu2 = copy.deepcopy(cpu1)
    cpu2["cases"].pop()
    with pytest.raises(ValueError, match="exactly 24 cases"):
        subject.compare_summaries(cpu1, cpu2)


def test_aggregate_residual_above_limit_is_rejected() -> None:
    cpu1 = _summary()
    cpu2 = copy.deepcopy(cpu1)
    cpu2["numerical_checks"]["maximum_across_cases_and_segments"][
        "augmented_cumulative_residual_max_abs"
    ] = 1.01e-12
    with pytest.raises(ValueError, match="CPU2 aggregate residual.*exceeds"):
        subject.compare_summaries(cpu1, cpu2)


def test_cli_writes_json_report(tmp_path: Path) -> None:
    cpu1_path = tmp_path / "cpu1.json"
    cpu2_path = tmp_path / "cpu2.json"
    output_path = tmp_path / "comparison.json"
    payload = _summary()
    cpu1_path.write_text(json.dumps(payload), encoding="utf-8")
    cpu2_path.write_text(json.dumps(payload), encoding="utf-8")
    assert subject.main(
        [str(cpu1_path), str(cpu2_path), "--output", str(output_path)]
    ) == 0
    assert json.loads(output_path.read_text(encoding="utf-8"))["status"] == "MATCH"
