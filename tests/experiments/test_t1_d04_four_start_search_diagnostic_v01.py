from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "scripts/experiments/run_t1_d04_four_start_search_diagnostic_v01.py"
CONFIG = ROOT / "configs/physics/t1_d04_four_start_search_diagnostic_v0.1.json"


def _load_runner():
    specification = importlib.util.spec_from_file_location("d04_four_start_runner", RUNNER)
    assert specification is not None and specification.loader is not None
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def _row(index: int, residual: float, coordinates: tuple[float, float, float]):
    return {
        "sequence_index": index,
        "normalized": coordinates,
        "profile": {
            "plateau_supply_fraction_descriptor": 0.2,
            "recovery_start_seconds": 1800.0,
            "recovery_duration_seconds": 600.0,
        },
        "exact_residual": residual,
    }


def test_contract_resolves_consumed_d04_without_traffic_evolution():
    runner = _load_runner()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    validated = runner._validate_contract(config)
    assert validated["reference_definition"]["reference_id"].endswith(
        "D04::SUPPLY_LOSS"
    )
    assert int(validated["available"].sum()) == 26


def test_selector_uses_residual_then_sequence_index():
    runner = _load_runner()
    rows = [
        _row(9, 0.1, (0.0, 0.0, 0.0)),
        _row(2, 0.1, (0.3, 0.0, 0.0)),
        _row(4, 0.2, (0.0, 0.3, 0.0)),
        _row(5, 0.3, (0.0, 0.0, 0.3)),
    ]
    selected = runner._select_starts(rows, count=4, strict_radius=0.1)
    assert [row["sequence_index"] for row in selected] == [2, 9, 4, 5]


def test_selector_rejects_distance_equal_to_strict_radius():
    runner = _load_runner()
    rows = [
        _row(1, 0.1, (0.0, 0.0, 0.0)),
        _row(2, 0.2, (0.1, 0.0, 0.0)),
        _row(3, 0.3, (0.1000001, 0.0, 0.0)),
        _row(4, 0.4, (0.0, 0.3, 0.0)),
        _row(5, 0.5, (0.0, 0.0, 0.3)),
    ]
    selected = runner._select_starts(rows, count=4, strict_radius=0.1)
    assert [row["sequence_index"] for row in selected] == [1, 3, 4, 5]


def test_selector_fails_instead_of_relaxing_radius():
    runner = _load_runner()
    rows = [
        _row(1, 0.1, (0.0, 0.0, 0.0)),
        _row(2, 0.2, (0.01, 0.0, 0.0)),
        _row(3, 0.3, (0.02, 0.0, 0.0)),
        _row(4, 0.4, (0.03, 0.0, 0.0)),
    ]
    with pytest.raises(ValueError, match="cannot supply four"):
        runner._select_starts(rows, count=4, strict_radius=0.1)


def test_reproduction_contract_rejects_first_path_drift():
    runner = _load_runner()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    expected = config["reproduction_contract"]
    first = _row(
        expected["first_start_sequence_index"],
        expected["first_start_residual_vehicles"],
        tuple(expected["first_start_normalized"]),
    )
    best = {**first, "exact_residual": expected["first_path_best_residual_vehicles"] + 1e-5}
    with pytest.raises(ValueError, match="not reproduced"):
        runner._assert_reproduction(config, first, best)


def test_search_context_and_reference_exclude_unavailable_truth_material():
    runner = _load_runner()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    validated = runner._validate_contract(config)
    search_context = runner._make_search_context(validated["context"])
    assert "development_references" not in search_context
    assert "validation_references" not in search_context
    assert "development_profiles" not in search_context["public_config"]
    assert "development_truth_profiles" not in search_context["config"]
    observations = np.arange(
        validated["available"].size, dtype=np.float64
    ).reshape(validated["available"].shape)
    masked = runner._masked_reference(observations, validated["available"])
    assert np.all(np.isfinite(masked[validated["available"]]))
    assert np.all(np.isnan(masked[~validated["available"]]))


def test_budget_check_accepts_cache_deduplication():
    runner = _load_runner()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    budget = runner.D4._empty_budget()
    budget.update(
        {
            "ctm_run_count": 1,
            "ctm_solver_steps": 14400,
            "ctm_cell_updates": 5760000,
            "global_candidate_request_count": 4096,
            "local_neighbor_request_count": 144,
            "boundary_neighbor_request_count": 416,
            "reference_request_count": 1,
            "search_count": 4,
            "global_exact_objective_evaluation_count": 4096,
            "local_exact_objective_evaluation_count": 144,
            "boundary_exact_objective_evaluation_count": 416,
            "post_search_truth_residual_evaluation_count": 1,
            "ltm_run_count": 4500,
            "ltm_solver_steps": 16200000,
            "ltm_link_steps": 81000000,
            "total_run_count": 4501,
            "total_solver_steps": 16214400,
        }
    )
    runner._assert_budget(
        config,
        budget,
        {"requests": 4657, "hits": 157, "misses": 4500},
        4500,
    )


def test_budget_check_rejects_missing_axis_request():
    runner = _load_runner()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    budget = runner.D4._empty_budget()
    budget.update(
        {
            "ctm_run_count": 1,
            "ctm_solver_steps": 14400,
            "ctm_cell_updates": 5760000,
            "global_candidate_request_count": 4096,
            "local_neighbor_request_count": 143,
            "boundary_neighbor_request_count": 416,
            "reference_request_count": 1,
            "search_count": 4,
            "global_exact_objective_evaluation_count": 4096,
            "local_exact_objective_evaluation_count": 143,
            "boundary_exact_objective_evaluation_count": 416,
            "post_search_truth_residual_evaluation_count": 1,
        }
    )
    with pytest.raises(ValueError, match="exact four-start budget"):
        runner._assert_budget(
            config,
            budget,
            {"requests": 4657, "hits": 4657, "misses": 0},
            0,
        )


def test_budget_check_rejects_internal_solver_count_drift():
    runner = _load_runner()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    budget = runner.D4._empty_budget()
    budget.update(
        {
            "ctm_run_count": 1,
            "ctm_solver_steps": 14400,
            "ctm_cell_updates": 5760000,
            "global_candidate_request_count": 4096,
            "local_neighbor_request_count": 144,
            "boundary_neighbor_request_count": 416,
            "reference_request_count": 1,
            "search_count": 4,
            "global_exact_objective_evaluation_count": 4096,
            "local_exact_objective_evaluation_count": 144,
            "boundary_exact_objective_evaluation_count": 416,
            "post_search_truth_residual_evaluation_count": 1,
            "ltm_run_count": 4500,
            "ltm_solver_steps": 16199999,
            "ltm_link_steps": 80999995,
            "total_run_count": 4501,
            "total_solver_steps": 16214399,
        }
    )
    with pytest.raises(ValueError, match="internally inconsistent"):
        runner._assert_budget(
            config,
            budget,
            {"requests": 4657, "hits": 157, "misses": 4500},
            4500,
        )
