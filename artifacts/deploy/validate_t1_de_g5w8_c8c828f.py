from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "artifacts/remote_evidence/t1_de_g5w8_c8c828f_gpu2"
SUMMARY = json.loads((EVIDENCE / "run-summary.json").read_text(encoding="utf-8"))
EVENTS = [
    json.loads(line)
    for line in (EVIDENCE / "run.log").read_text(encoding="utf-8").splitlines()
    if line.strip()
]
MECHANISMS = ("SUPPLY_LOSS", "FLOW_EQUIVALENT_DEMAND_CONTRACTION")
CONDITIONS = (
    ("sparse_async", 3600, 26),
    ("sparse_async", 1500, 2),
    ("full_zero_delay_reference", 1500, 15),
    ("full_zero_delay_reference", 3600, 120),
)


def assert_finite(value: object) -> None:
    if isinstance(value, float):
        assert math.isfinite(value)
    elif isinstance(value, dict):
        for item in value.values():
            assert_finite(item)
    elif isinstance(value, list):
        for item in value:
            assert_finite(item)


def check_section(
    section: dict, cohort: str, profile_prefix: str, profile_count: int, cache_count: int
) -> dict:
    references = section["references"]
    rows = section["rows"]
    assert len(references) == 2 * profile_count
    assert len(rows) == 2 * profile_count * len(CONDITIONS)
    assert len({row["reference_id"] for row in references}) == len(references)
    expected_profiles = {f"{profile_prefix}{index:02d}" for index in range(1, profile_count + 1)}
    assert {
        (row["profile"]["profile_id"], row["truth_mechanism"])
        for row in references
    } == {(profile, mechanism) for profile in expected_profiles for mechanism in MECHANISMS}
    assert all(row["cohort"] == cohort for row in references)

    reference_by_id = {row["reference_id"]: row for row in references}
    expected_order = [
        (reference["reference_id"], design, issue_time)
        for reference in references
        for design, issue_time, _ in CONDITIONS
    ]
    assert [
        (row["reference_id"], row["information_design"], row["issue_time_seconds"])
        for row in rows
    ] == expected_order

    correct_minima = []
    incorrect_minima = []
    truth_residuals = []
    unique_coordinates = []
    for reference in references:
        ctm = reference["physical_diagnostics"]
        truth = reference["post_search_truth_physical_diagnostics"]
        assert reference["reference_generator"] == "GODUNOV_CTM_6P25m"
        assert ctm["hard_violation_count"] == ctm["nonfinite_value_count"] == 0
        assert ctm["cell_width_m"] == 6.25 and ctm["time_step_seconds"] == 0.25
        assert ctm["solver_steps"] == 14400 and ctm["ctm_cell_updates"] == 5_760_000
        assert 0.0 < ctm["cfl"] <= 1.0
        assert truth["hard_violation_count"] == truth["nonfinite_value_count"] == 0

    observation_count = {(design, issue_time): count for design, issue_time, count in CONDITIONS}
    for row in rows:
        reference = reference_by_id[row["reference_id"]]
        condition = (row["information_design"], row["issue_time_seconds"])
        assert row["cohort"] == cohort
        assert row["profile_id"] == reference["profile"]["profile_id"]
        assert row["truth_mechanism"] == reference["truth_mechanism"]
        assert row["available_observation_count"] == observation_count[condition]
        assert row["status"] == "FINITE_MECHANISM_SEPARATED"
        assert set(row["mechanism_searches"]) == set(MECHANISMS)
        for mechanism in MECHANISMS:
            search = row["mechanism_searches"][mechanism]
            assert search["candidate_mechanism"] == mechanism
            assert search["objective_evaluation_count"] == 4096
            assert 64 <= search["unique_normalized_coordinate_count"] <= 4096
            assert 1 <= search["final_population_unique_coordinate_count"] <= 64
            assert search["finite_feasible_set_nonempty"] is (
                search["feasible_objective_evaluation_count"] > 0
            )
            assert search["finite_feasible_set_nonempty"] is (
                search["minimum_residual_vehicles"] <= 0.5
            )
            assert search["minimum_residual_vehicles"] <= search["initial_best_residual_vehicles"] + 1e-12
            assert all(0.0 <= value <= 1.0 for value in search["minimum_normalized"])
            unique_coordinates.append(search["unique_normalized_coordinate_count"])
        correct = row["mechanism_searches"][row["truth_mechanism"]]["minimum_residual_vehicles"]
        wrong = min(
            row["mechanism_searches"][mechanism]["minimum_residual_vehicles"]
            for mechanism in MECHANISMS
            if mechanism != row["truth_mechanism"]
        )
        truth_residual = row["post_search_exact_ltm_truth_residual_vehicles"]
        assert correct <= 0.5 < wrong
        assert truth_residual <= 0.5
        correct_minima.append(correct)
        incorrect_minima.append(wrong)
        truth_residuals.append(truth_residual)

    budget = section["realized_budget"]
    cache = section["cache"]
    expected_references = len(references)
    expected_rows = len(rows)
    expected_searches = 2 * expected_rows
    expected_objectives = 4096 * expected_searches
    expected_components = expected_references * 2 * 4096 * sum(item[2] for item in CONDITIONS)
    assert budget["ctm_run_count"] == expected_references
    assert budget["ctm_solver_steps"] == expected_references * 14400
    assert budget["ctm_cell_updates"] == expected_references * 5_760_000
    assert budget["search_count"] == expected_searches
    assert budget["global_candidate_request_count"] == expected_objectives
    assert budget["global_exact_objective_evaluation_count"] == expected_objectives
    assert budget["search_available_component_comparison_count"] == expected_components
    assert budget["reference_request_count"] == expected_references
    assert budget["post_search_truth_residual_evaluation_count"] == expected_rows
    assert budget["post_search_truth_component_comparison_count"] == (
        expected_references * sum(item[2] for item in CONDITIONS)
    )
    assert cache["reference_stage_cache_count"] == cache_count
    assert cache["requests"] == budget["global_candidate_request_count"] + budget["reference_request_count"]
    assert cache["hits"] + cache["misses"] == cache["requests"]
    assert cache["misses"] == cache["stage_scoped_unique_ltm_trajectory_count"]
    assert cache["misses"] == budget["ltm_run_count"]
    assert budget["total_run_count"] == budget["ctm_run_count"] + budget["ltm_run_count"]
    assert budget["ltm_solver_steps"] == budget["ltm_run_count"] * 3600
    assert budget["ltm_link_steps"] == budget["ltm_solver_steps"] * 5
    assert budget["total_solver_steps"] == budget["ctm_solver_steps"] + budget["ltm_solver_steps"]
    return {
        "row_status_counts": dict(Counter(row["status"] for row in rows)),
        "maximum_correct_mechanism_minimum_residual_vehicles": max(correct_minima),
        "minimum_incorrect_mechanism_minimum_residual_vehicles": min(incorrect_minima),
        "maximum_truth_residual_vehicles": max(truth_residuals),
        "minimum_unique_coordinate_count_per_search": min(unique_coordinates),
        "maximum_unique_coordinate_count_per_search": max(unique_coordinates),
        "cache": cache,
    }


assert_finite(SUMMARY)
assert SUMMARY["status"] == "ONE_SHOT_NEW_VALIDATION_QUALIFIED"
assert SUMMARY["source_commit"] == "c8c828f"
assert SUMMARY["development"]["screen_passed"] is True
assert SUMMARY["development"]["complete_passed"] is True
assert SUMMARY["validation"]["started"] is True
assert SUMMARY["validation"]["profiles_consumed"] is True
assert SUMMARY["validation"]["passed"] is True
assert EVENTS[0]["event"] == "RUN_STARTED"
assert EVENTS[-1] == {"event": "FINAL", "status": SUMMARY["status"]}
assert sum(event["event"] == "VALIDATION_QUEUE_CONSUMED" for event in EVENTS) == 1
assert sum(event["event"] == "REFERENCE_STAGE_FAILED" for event in EVENTS) == 0
assert sum(event["event"] == "REFERENCE_STAGE_SUBMITTED" for event in EVENTS) == 62
assert sum(event["event"] == "REFERENCE_STAGE_COMPLETED" for event in EVENTS) == 62

development = check_section(SUMMARY["development"], "DE_GLOBAL_DEVELOPMENT", "G", 5, 30)
validation = check_section(SUMMARY["validation"], "DE_GLOBAL_VALIDATION", "W", 8, 32)
combined_budget = SUMMARY["complete_run_accounting"]["realized_budget"]
combined_cache = SUMMARY["complete_run_accounting"]["cache"]
for key in set(SUMMARY["development"]["realized_budget"]) | set(SUMMARY["validation"]["realized_budget"]):
    assert combined_budget[key] == (
        SUMMARY["development"]["realized_budget"].get(key, 0)
        + SUMMARY["validation"]["realized_budget"].get(key, 0)
    )
assert combined_cache["reference_stage_cache_count"] == 62
assert combined_cache["requests"] == combined_cache["hits"] + combined_cache["misses"]
assert combined_cache["misses"] == combined_budget["ltm_run_count"]

print(
    json.dumps(
        {
            "status": SUMMARY["status"],
            "elapsed_wall_seconds": SUMMARY["elapsed_wall_seconds"],
            "development": development,
            "validation": validation,
            "combined_realized_budget": combined_budget,
            "combined_cache": combined_cache,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
)
